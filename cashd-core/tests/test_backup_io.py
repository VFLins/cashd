"""File level helpers shared by every backup implementation."""

import gzip
import shutil
import sqlite3

import pytest

from cashd_core.backup import base
from cashd_core.backup.base import DumpType, identify_dumpfile
from cashd_core.log import FileLog

from .backup_utils import backups, leftovers, stashes, write_foreign_dump


@pytest.fixture
def log(tmp_path) -> FileLog:
    return FileLog(tmp_path / "logs" / "test.log")


# ------------------------------------------------------------------ identify_dumpfile
def test_identifies_sqlite_files(tmp_path, log):
    file = tmp_path / "x.db"
    sqlite3.connect(file).execute("create table t(a)").connection.close()
    assert identify_dumpfile(file, log) is DumpType.SQLITE


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        ("mysql", DumpType.MYSQL),
        ("mariadb", DumpType.MYSQL),
        ("postgres_text", DumpType.POSTGRESQL),
        ("postgres_custom", DumpType.POSTGRESQL),
        ("sqlite_sql", DumpType.SQLITE_SQL),
        ("gzip", DumpType.GZIP),
        ("unknown", DumpType.UNKNOWN),
    ],
)
def test_identifies_foreign_dumps(tmp_path, log, kind, expected):
    assert identify_dumpfile(write_foreign_dump(tmp_path, kind), log) is expected


def test_empty_file_is_unknown(tmp_path, log):
    file = tmp_path / "empty"
    file.write_bytes(b"")
    assert identify_dumpfile(file, log) is DumpType.UNKNOWN


def test_signature_must_be_at_the_start_of_the_file(tmp_path, log):
    """A text that only mentions a signature is not a dump of that database."""
    file = tmp_path / "notes.txt"
    file.write_bytes(b"notes about SQLite format 3\x00 and PGDMP and \x1f\x8b files")
    assert identify_dumpfile(file, log) is DumpType.UNKNOWN


def test_text_dumps_may_start_with_comments(tmp_path, log):
    file = tmp_path / "pg.sql"
    file.write_bytes(b"--\n-- PostgreSQL database dump\n--\n\nSET statement_timeout = 0;\n")
    assert identify_dumpfile(file, log) is DumpType.POSTGRESQL


def test_identification_does_not_modify_the_file(tmp_path, log):
    file = write_foreign_dump(tmp_path, "mysql")
    before = file.read_bytes(), file.stat().st_mtime_ns
    identify_dumpfile(file, log)
    assert (file.read_bytes(), file.stat().st_mtime_ns) == before


def test_missing_file_raises_and_is_logged(tmp_path, log):
    with pytest.raises(FileNotFoundError):
        identify_dumpfile(tmp_path / "missing", log)
    assert "missing" in log.file.read_text()


def test_directory_raises_file_not_found(tmp_path, log):
    with pytest.raises(FileNotFoundError):
        identify_dumpfile(tmp_path, log)


def test_dumptype_names_are_lowercase_dialect_names():
    assert DumpType.SQLITE == "sqlite"
    assert DumpType.MYSQL == "mysql"
    assert DumpType.POSTGRESQL == "postgresql"


# ------------------------------------------------------------------ _copy_atomic
@pytest.fixture
def mixin(file_env):
    return file_env.bkp  # BackupSQLite, which uses the mixin


def test_copy_atomic_creates_a_complete_named_copy(mixin, tmp_path):
    src = tmp_path / "src.bin"
    src.write_bytes(b"x" * 5000)
    dest = tmp_path / "dest"
    dest.mkdir()
    copy = mixin._copy_atomic(src, dest)
    assert copy.parent == dest.resolve()
    assert copy.name.startswith("backup_sqlite_") and copy.suffix == ".db"
    assert copy.read_bytes() == src.read_bytes()
    assert leftovers(dest) == []


def test_copy_atomic_names_do_not_collide(mixin, tmp_path):
    src = tmp_path / "src.bin"
    src.write_bytes(b"x")
    dest = tmp_path / "dest"
    dest.mkdir()
    names = {mixin._copy_atomic(src, dest).name for _ in range(5)}
    assert len(names) == 5


def test_copy_atomic_requires_a_directory(mixin, tmp_path):
    src = tmp_path / "src.bin"
    src.write_bytes(b"x")
    with pytest.raises(NotADirectoryError):
        mixin._copy_atomic(src, tmp_path / "nope")
    assert "not a directory" in mixin.log.file.read_text()


def test_copy_atomic_requires_a_file(mixin, tmp_path):
    with pytest.raises(FileNotFoundError):
        mixin._copy_atomic(tmp_path / "nope.bin", tmp_path)
    assert "not a file" in mixin.log.file.read_text()


def test_failed_copy_leaves_nothing_behind(mixin, tmp_path, monkeypatch):
    src = tmp_path / "src.bin"
    src.write_bytes(b"x" * 100)
    dest = tmp_path / "dest"
    dest.mkdir()

    def broken(file, part):
        part.write_bytes(b"x" * 10)
        raise OSError("disk full")

    monkeypatch.setattr(base, "copyfile", broken)
    with pytest.raises(OSError, match="disk full"):
        mixin._copy_atomic(src, dest)
    assert list(dest.iterdir()) == []


def test_incomplete_copy_is_detected(mixin, tmp_path, monkeypatch):
    src = tmp_path / "src.bin"
    src.write_bytes(b"x" * 100)
    dest = tmp_path / "dest"
    dest.mkdir()
    monkeypatch.setattr(base, "copyfile", lambda s, p: p.write_bytes(b"x" * 10))
    with pytest.raises(OSError, match="Incomplete copy"):
        mixin._copy_atomic(src, dest)
    assert list(dest.iterdir()) == []


# ------------------------------------------------------------------ _stash
def test_stash_creates_a_loadable_copy(filled_file_env, tmp_path):
    bkp = filled_file_env.bkp
    stash = bkp._stash(tmp_path / "stashes")
    assert stash.parent == tmp_path / "stashes"
    assert stash.name.startswith("stashed_sqlite_")
    assert stashes(tmp_path / "stashes") == [stash]
    assert leftovers(tmp_path / "stashes") == []
    con = sqlite3.connect(stash)
    assert con.execute("select count(*) from clientes").fetchone()[0] > 0
    con.close()
    assert "Stash of the live database created" in bkp.log.file.read_text()


def test_stash_creates_its_directory(filled_file_env, tmp_path):
    stash = filled_file_env.bkp._stash(tmp_path / "a" / "b")
    assert stash.is_file()


def test_failed_stash_leaves_nothing_behind(filled_file_env, tmp_path, monkeypatch):
    bkp = filled_file_env.bkp

    def broken(dest):
        dest.write_bytes(b"partial")
        raise OSError("boom")

    monkeypatch.setattr(bkp, "_dump_to", broken)
    with pytest.raises(OSError, match="boom"):
        bkp._stash(tmp_path / "stashes")
    assert list((tmp_path / "stashes").iterdir()) == []
    assert "Could not create stash file" in bkp.log.file.read_text()


# ------------------------------------------------------------------ _validate_dumpfile
def test_validate_dumpfile(tmp_path):
    from cashd_core.backup.base import BackupIOMixin
    from cashd_core.backup.exc import InvalidDumpFileError

    ok = tmp_path / "ok"
    ok.write_bytes(b"x")
    empty = tmp_path / "empty"
    empty.write_bytes(b"")
    assert BackupIOMixin._validate_dumpfile(str(ok)) == ok
    with pytest.raises(FileNotFoundError):
        BackupIOMixin._validate_dumpfile(tmp_path / "missing")
    with pytest.raises(FileNotFoundError):
        BackupIOMixin._validate_dumpfile(tmp_path)
    with pytest.raises(InvalidDumpFileError, match="empty"):
        BackupIOMixin._validate_dumpfile(empty)


def test_temporary_copy_is_removed_afterwards(mixin, tmp_path):
    src = tmp_path / "src.bin"
    src.write_bytes(b"abc")
    with mixin._temporary_copy(src, prefix="cashd-test-", name="copy.bin") as copy:
        assert copy.read_bytes() == b"abc"
        assert copy != src
        folder = copy.parent
    assert not folder.exists()
    assert src.read_bytes() == b"abc"  # the original is untouched


def test_temporary_copy_is_removed_on_error(mixin, tmp_path):
    src = tmp_path / "src.bin"
    src.write_bytes(b"abc")
    with pytest.raises(RuntimeError):
        with mixin._temporary_copy(src, prefix="cashd-test-", name="c.bin") as copy:
            folder = copy.parent
            raise RuntimeError("fail")
    assert not folder.exists()
