"""Restoring backups: the happy path, the safety net and every rejected input."""

import shutil
import sqlite3
import time

import pytest
from sqlalchemy import create_engine, text

from cashd_core.backup import BackupSQLite
from cashd_core.backup.exc import (
    DatabaseBusyError,
    DumpfileDialectError,
    IncompatibleSchemaError,
    InvalidDumpFileError,
)
from cashd_core.data import DB

from . import mock_data
from .backup_utils import (
    backups,
    count,
    count_file,
    delete_customers,
    leftovers,
    stashes,
    write_foreign_dump,
)


@pytest.fixture
def fenv(filled_file_env):
    return filled_file_env


@pytest.fixture
def backup_file(fenv):
    """A backup of the full mock database, taken before the test changes anything."""
    fenv.bkp.create()
    (file,) = backups(fenv.bkp.backup_dir)
    return file


def snapshot(engine) -> tuple[int, int]:
    return count(engine), count(engine, "transacoes")


# ------------------------------------------------------------------ happy path
def test_restore_brings_back_the_backed_up_data(fenv, backup_file):
    delete_customers(fenv.db.engine, keep=5)
    assert fenv.customers.count() == 5
    fenv.bkp.restore(backup_file)
    assert snapshot(fenv.db.engine) == (40, 160)


def test_restore_accepts_str_paths(fenv, backup_file):
    delete_customers(fenv.db.engine, keep=5)
    fenv.bkp.restore(str(backup_file))
    assert fenv.customers.count() == 40


def test_the_open_app_connection_sees_the_restored_data(fenv, backup_file):
    repo = fenv.customers  # repos share the fenv engine
    delete_customers(fenv.db.engine, keep=5)
    assert repo.count() == 5
    fenv.bkp.restore(backup_file)
    assert repo.count() == 40
    assert repo.get(40).Id == 40
    assert fenv.customers.balance(1) == mock_data.balance_of(1)


def test_restore_keeps_the_app_working_afterwards(fenv, backup_file):
    from cashd_core.data.table import get_default_customer

    fenv.bkp.restore(backup_file)
    customer = get_default_customer(fenv.cfg)
    customer.PrimeiroNome, customer.Sobrenome, customer.Cidade = "a", "b", "Recife"
    assert fenv.customers.add(customer) == 41


def test_restore_from_a_file_in_another_directory(fenv, backup_file, tmp_path):
    elsewhere = tmp_path / "usb" / "my_backup.bak"
    elsewhere.parent.mkdir()
    shutil.copy(backup_file, elsewhere)
    delete_customers(fenv.db.engine, keep=5)
    fenv.bkp.restore(elsewhere)
    assert fenv.customers.count() == 40


def test_restore_into_a_memory_database(filled_env, tmp_path):
    filled_env.bkp.create()
    (file,) = backups(filled_env.bkp.backup_dir)
    delete_customers(filled_env.db.engine, keep=3)
    filled_env.bkp.restore(file)
    assert filled_env.customers.count() == 40


def test_the_original_dumpfile_is_never_modified(fenv, backup_file):
    before = backup_file.read_bytes(), backup_file.stat().st_mtime_ns
    fenv.bkp.restore(backup_file)
    assert (backup_file.read_bytes(), backup_file.stat().st_mtime_ns) == before
    assert sorted(p.name for p in backup_file.parent.glob("*-journal")) == []


def test_restore_from_a_read_only_file(fenv, backup_file):
    backup_file.chmod(0o444)
    try:
        delete_customers(fenv.db.engine, keep=5)
        fenv.bkp.restore(backup_file)
        assert fenv.customers.count() == 40
    finally:
        backup_file.chmod(0o644)


def test_restore_creates_missing_tables_of_older_dumps(fenv, backup_file):
    con = sqlite3.connect(backup_file)
    con.execute("drop table transacoes")
    con.commit()
    con.close()
    fenv.bkp.restore(backup_file)
    assert fenv.customers.count() == 40
    assert count(fenv.db.engine, "transacoes") == 0  # the table exists, empty


def test_restore_leaves_no_temporary_files(fenv, backup_file):
    fenv.bkp.restore(backup_file)
    assert leftovers(fenv.bkp.stash_dir) == []
    assert leftovers(fenv.bkp.backup_dir) == []


# ------------------------------------------------------------------ stash
def test_restore_stashes_the_previous_state(fenv, backup_file):
    delete_customers(fenv.db.engine, keep=5)
    fenv.bkp.restore(backup_file)
    (stash,) = stashes(fenv.bkp.stash_dir)
    assert count_file(stash) == 5  # what the database held before restoring


def test_stash_goes_to_the_stash_dir_not_to_the_backup_dir(fenv, backup_file):
    fenv.bkp.restore(backup_file)
    assert stashes(fenv.bkp.backup_dir) == []
    assert fenv.bkp.stash_dir == fenv.data_dir


def test_every_restore_adds_a_stash(fenv, backup_file):
    fenv.bkp.restore(backup_file)
    time.sleep(0.01)
    fenv.bkp.restore(backup_file)
    assert len(stashes(fenv.bkp.stash_dir)) == 2


def test_picking_the_live_database_only_stashes(fenv):
    live = fenv.db_file
    fenv.bkp.restore(live)
    assert snapshot(fenv.db.engine) == (40, 160)
    assert len(stashes(fenv.bkp.stash_dir)) == 1


# ------------------------------------------------------------------ rejected inputs
def assert_untouched(fenv):
    assert snapshot(fenv.db.engine) == (40, 160)
    assert stashes(fenv.bkp.stash_dir) == []  # nothing happened, nothing was stashed
    assert leftovers(fenv.bkp.stash_dir) == []


def test_missing_file(fenv, tmp_path):
    with pytest.raises(FileNotFoundError):
        fenv.bkp.restore(tmp_path / "missing.db")
    assert_untouched(fenv)


def test_directory_instead_of_file(fenv, tmp_path):
    with pytest.raises(FileNotFoundError):
        fenv.bkp.restore(tmp_path)
    assert_untouched(fenv)


def test_empty_file(fenv, tmp_path):
    file = tmp_path / "empty.db"
    file.write_bytes(b"")
    with pytest.raises(InvalidDumpFileError, match="empty"):
        fenv.bkp.restore(file)
    assert_untouched(fenv)


@pytest.mark.parametrize(
    "kind",
    ["mysql", "mariadb", "postgres_text", "postgres_custom", "sqlite_sql", "gzip", "unknown"],
)
def test_dumps_of_other_databases_are_rejected(fenv, tmp_path, kind):
    file = write_foreign_dump(tmp_path, kind)
    with pytest.raises(DumpfileDialectError):
        fenv.bkp.restore(file)
    assert_untouched(fenv)
    assert "cannot be loaded into a sqlite database" in fenv.bkp.log.file.read_text()


def test_dialect_error_is_an_invalid_dumpfile_error(fenv, tmp_path):
    with pytest.raises(InvalidDumpFileError):
        fenv.bkp.restore(write_foreign_dump(tmp_path, "mysql"))


def test_corrupt_sqlite_file(fenv, backup_file, tmp_path):
    broken = tmp_path / "broken.db"
    data = bytearray(backup_file.read_bytes())
    for i in range(4096, min(len(data), 4096 * 6)):
        data[i] = 0xFF
    broken.write_bytes(bytes(data))
    with pytest.raises(InvalidDumpFileError, match="not a valid backup"):
        fenv.bkp.restore(broken)
    assert_untouched(fenv)


def test_truncated_sqlite_file(fenv, backup_file, tmp_path):
    truncated = tmp_path / "cut.db"
    truncated.write_bytes(backup_file.read_bytes()[:6000])
    with pytest.raises(InvalidDumpFileError):
        fenv.bkp.restore(truncated)
    assert_untouched(fenv)


def test_sqlite_header_followed_by_garbage(fenv, tmp_path):
    fake = tmp_path / "fake.db"
    fake.write_bytes(b"SQLite format 3\x00" + b"\xab" * 8000)
    with pytest.raises(InvalidDumpFileError):
        fenv.bkp.restore(fake)
    assert_untouched(fenv)


def test_dump_without_required_columns(fenv, backup_file, tmp_path):
    old = tmp_path / "old.db"
    shutil.copy(backup_file, old)
    con = sqlite3.connect(old)
    con.execute("alter table clientes drop column Bairro")
    con.commit()
    con.close()
    with pytest.raises(IncompatibleSchemaError, match="Bairro"):
        fenv.bkp.restore(old)
    assert_untouched(fenv)


def test_dump_with_broken_foreign_keys(fenv, backup_file, tmp_path):
    bad = tmp_path / "bad.db"
    shutil.copy(backup_file, bad)
    con = sqlite3.connect(bad)
    con.execute("update transacoes set IdCliente = 9999 where Id = 1")
    con.commit()
    con.close()
    with pytest.raises(InvalidDumpFileError, match="foreign key"):
        fenv.bkp.restore(bad)
    assert_untouched(fenv)


# ------------------------------------------------------------------ safety net
def test_failed_integrity_check_after_loading_rolls_back(fenv, backup_file, monkeypatch):
    delete_customers(fenv.db.engine, keep=5)  # state to be preserved
    calls = []
    real = fenv.bkp._check_live

    def failing_once():
        calls.append(1)
        if len(calls) == 1:
            raise InvalidDumpFileError("simulated failure after loading")
        real()

    monkeypatch.setattr(fenv.bkp, "_check_live", failing_once)
    with pytest.raises(InvalidDumpFileError, match="simulated"):
        fenv.bkp.restore(backup_file)
    assert fenv.customers.count() == 5  # the stash was loaded back
    log = fenv.bkp.log.file.read_text()
    assert "loading the stash back" in log
    (stash,) = stashes(fenv.bkp.stash_dir)  # and the stash is kept
    assert count_file(stash) == 5


def test_failed_rollback_keeps_the_stash_and_reports_the_original_error(
    fenv, backup_file, monkeypatch
):
    delete_customers(fenv.db.engine, keep=5)
    monkeypatch.setattr(
        fenv.bkp, "_check_live", lambda: (_ for _ in ()).throw(InvalidDumpFileError("first"))
    )
    real_load = fenv.bkp._load_from
    loads = []

    def load(file):
        loads.append(file)
        if len(loads) == 2:
            raise OSError("cannot load the stash")
        real_load(file)

    monkeypatch.setattr(fenv.bkp, "_load_from", load)
    with pytest.raises(InvalidDumpFileError, match="first"):
        fenv.bkp.restore(backup_file)
    assert "Could not load the stash back" in fenv.bkp.log.file.read_text()
    assert len(stashes(fenv.bkp.stash_dir)) == 1


def test_error_while_loading_leaves_the_database_unchanged(fenv, backup_file, monkeypatch):
    delete_customers(fenv.db.engine, keep=5)

    def failing(file):
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(fenv.bkp, "_load_from", failing)
    with pytest.raises(sqlite3.OperationalError):
        fenv.bkp.restore(backup_file)
    assert fenv.customers.count() == 5


def test_busy_database_times_out_without_changes(tmp_path, cfg):
    """A writer holding the database makes the restore give up and change nothing."""
    from cashd_core.data.table import DecBase

    live = tmp_path / "live.db"
    engine = create_engine(f"sqlite:///{live}", connect_args={"timeout": 0.2})
    DecBase.metadata.create_all(engine)
    mock_data.populate(engine)
    bkp = BackupSQLite(
        engine,
        cfg,
        metadata=DecBase.metadata,
        backup_dir=tmp_path / "b",
        log_dir=tmp_path / "l",
        timeout=0.3,
    )
    backup_file = tmp_path / "backup.db"
    con = sqlite3.connect(live)
    con.execute("vacuum into ?", (str(backup_file),))
    con.close()
    delete_customers(engine, keep=5)

    blocker = sqlite3.connect(live, isolation_level=None)
    blocker.execute("BEGIN EXCLUSIVE")
    try:
        start = time.monotonic()
        with pytest.raises(DatabaseBusyError):
            bkp.restore(backup_file)
        assert time.monotonic() - start < 10
    finally:
        blocker.execute("ROLLBACK")
        blocker.close()
    assert count(engine) == 5
    assert leftovers(bkp.stash_dir) == []
    engine.dispose()


# ------------------------------------------------------------------ logging
def test_restore_is_logged_in_the_instance_log(fenv, backup_file):
    fenv.bkp.restore(backup_file)
    assert "Stash of the live database created" in fenv.bkp.log.file.read_text()
    assert fenv.bkp.log.file == fenv.log_dir / "backup.log"


def test_logs_of_different_envs_do_not_mix(tmp_path, backup_file=None):
    from cashd_core import CashdEnv

    a = CashdEnv(db_url="sqlite://", cashd_dir=tmp_path / "a")
    b = CashdEnv(db_url="sqlite://", cashd_dir=tmp_path / "b")
    with pytest.raises(DumpfileDialectError):
        a.bkp.restore(write_foreign_dump(tmp_path, "mysql"))
    assert (tmp_path / "a" / "logs" / "backup.log").is_file()
    assert not (tmp_path / "b" / "logs" / "backup.log").exists()
    a.db.engine.dispose()
    b.db.engine.dispose()
