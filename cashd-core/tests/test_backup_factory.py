"""Backup implementation selection and construction."""

from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine

from cashd_core.backup import BackupProtocol, BackupSQLite, get_backup
from cashd_core.backup.exc import (
    InvalidDumpFileError,
    DumpfileDialectError,
    UnsupportedDatabaseError,
)
from cashd_core.data import DB


def fake_engine(dialect: str):
    return SimpleNamespace(dialect=SimpleNamespace(name=dialect))


def build(tmp_path, engine, cfg, **kw):
    kw = dict(
        metadata=DB("sqlite://").metadata,
        backup_dir=tmp_path / "backups",
        log_dir=tmp_path / "logs",
    ) | kw
    return get_backup(engine, cfg, **kw)


def test_sqlite_engine_gets_the_sqlite_implementation(tmp_path, cfg):
    engine = create_engine("sqlite://")
    bkp = build(tmp_path, engine, cfg)
    assert isinstance(bkp, BackupSQLite)
    assert isinstance(bkp, BackupProtocol)
    assert bkp.dialect == "sqlite"


@pytest.mark.parametrize("dialect", ["mysql", "mariadb", "postgresql", "oracle", ""])
def test_other_databases_are_refused(tmp_path, cfg, dialect):
    with pytest.raises(UnsupportedDatabaseError, match=dialect or "''"):
        build(tmp_path, fake_engine(dialect), cfg)


def test_refusal_is_logged_in_the_given_log_dir(tmp_path, cfg):
    with pytest.raises(UnsupportedDatabaseError):
        build(tmp_path, fake_engine("mysql"), cfg)
    assert "mysql" in (tmp_path / "logs" / "backup.log").read_text()


def test_unsupported_error_is_a_not_implemented_error():
    assert issubclass(UnsupportedDatabaseError, NotImplementedError)


def test_implementation_refuses_a_foreign_engine_directly(tmp_path, cfg):
    with pytest.raises(UnsupportedDatabaseError):
        BackupSQLite(
            fake_engine("mysql"),
            cfg,
            metadata=DB("sqlite://").metadata,
            backup_dir=tmp_path / "b",
            log_dir=tmp_path / "l",
        )


def test_directories_are_created(tmp_path, cfg):
    bkp = build(
        tmp_path,
        create_engine("sqlite://"),
        cfg,
        stash_dir=tmp_path / "stash",
    )
    assert (tmp_path / "backups").is_dir()
    assert (tmp_path / "logs").is_dir()
    assert (tmp_path / "stash").is_dir()
    assert bkp.stash_dir == tmp_path / "stash"


def test_stash_dir_defaults_to_the_backup_dir(tmp_path, cfg):
    bkp = build(tmp_path, create_engine("sqlite://"), cfg)
    assert bkp.stash_dir == bkp.backup_dir


def test_accepts_str_paths(tmp_path, cfg):
    bkp = build(
        tmp_path,
        create_engine("sqlite://"),
        cfg,
        backup_dir=str(tmp_path / "b"),
        log_dir=str(tmp_path / "l"),
        stash_dir=str(tmp_path / "s"),
    )
    assert (tmp_path / "b").is_dir() and (tmp_path / "s").is_dir()
    assert bkp.backup_dir == tmp_path / "b"


def test_timeout_is_kept(tmp_path, cfg):
    assert build(tmp_path, create_engine("sqlite://"), cfg, timeout=1.5).timeout == 1.5


def test_construction_does_not_write_backups_or_log_entries(tmp_path, cfg):
    build(tmp_path, create_engine("sqlite://"), cfg)
    assert list((tmp_path / "backups").iterdir()) == []
    assert not (tmp_path / "logs" / "backup.log").exists()


def test_each_instance_has_its_own_log(tmp_path, cfg):
    a = build(tmp_path / "a", create_engine("sqlite://"), cfg)
    b = build(tmp_path / "b", create_engine("sqlite://"), cfg)
    a.log.info("only a")
    assert "only a" in (tmp_path / "a" / "logs" / "backup.log").read_text()
    assert not (tmp_path / "b" / "logs" / "backup.log").exists()
    assert a.log is not b.log


def test_exceptions_form_the_documented_hierarchy():
    assert issubclass(DumpfileDialectError, InvalidDumpFileError)
    assert issubclass(InvalidDumpFileError, FileNotFoundError)
