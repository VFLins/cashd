"""Creating backups: destinations, size rule, failures and cleanup."""

import sqlite3
import tempfile
from pathlib import Path

import pytest

from cashd_core.backup.exc import InvalidDumpFileError
from cashd_core.conf import BackupPlaces, DBSize

from .backup_utils import backups, count_file, leftovers


@pytest.fixture
def bkp(filled_file_env):
    return filled_file_env.bkp


@pytest.fixture
def cfg(filled_file_env):
    return filled_file_env.cfg


def tmp_dirs() -> set[str]:
    return {p.name for p in Path(tempfile.gettempdir()).glob("cashd-dump-*")}


# ------------------------------------------------------------------ dumps
def test_create_dump_is_a_consistent_standalone_copy(bkp):
    dump = bkp.create_dump()
    try:
        assert dump.is_file()
        assert count_file(dump) == 40
        assert count_file(dump, "transacoes") == 160
    finally:
        import shutil

        shutil.rmtree(dump.parent)


def test_create_dump_uses_a_private_directory_each_time(bkp):
    import shutil

    a, b = bkp.create_dump(), bkp.create_dump()
    try:
        assert a.parent != b.parent
    finally:
        shutil.rmtree(a.parent)
        shutil.rmtree(b.parent)


def test_dump_of_an_in_memory_database(filled_env):
    import shutil

    dump = filled_env.bkp.create_dump()
    try:
        assert count_file(dump) == 40
    finally:
        shutil.rmtree(dump.parent)


# ------------------------------------------------------------------ create
def test_create_saves_into_the_backup_dir(bkp):
    assert bkp.create() == []
    files = backups(bkp.backup_dir)
    assert len(files) == 1
    assert count_file(files[0]) == 40


def test_create_does_not_touch_the_live_database_dir(filled_file_env):
    before = {p.name for p in filled_file_env.data_dir.iterdir()}
    filled_file_env.bkp.create()
    after = {p.name for p in filled_file_env.data_dir.iterdir()}
    assert after - before == set()  # only the backup dir content changed


def test_create_saves_into_every_backup_place(bkp, cfg, tmp_path):
    places = [tmp_path / "usb", tmp_path / "cloud"]
    for p in places:
        p.mkdir()
    cfg.set(BackupPlaces, [str(p) for p in places])
    assert bkp.create() == []
    for p in places:
        assert len(backups(p)) == 1
    assert len(backups(bkp.backup_dir)) == 1


def test_create_reports_places_that_failed_and_keeps_going(bkp, cfg, tmp_path):
    good = tmp_path / "good"
    good.mkdir()
    bad = tmp_path / "does_not_exist"
    cfg.set(BackupPlaces, [str(bad), str(good)])
    failed = bkp.create()
    assert failed == [str(bad)]
    assert len(backups(good)) == 1
    assert len(backups(bkp.backup_dir)) == 1
    log = bkp.log.file.read_text()
    assert "Could not save the backup" in log and "Failed to perform backup" in log


def test_a_place_that_is_a_file_fails(bkp, cfg, tmp_path):
    not_dir = tmp_path / "file.txt"
    not_dir.write_text("x")
    cfg.set(BackupPlaces, [str(not_dir)])
    assert bkp.create() == [str(not_dir)]


def test_repeated_places_receive_one_copy(bkp, cfg, tmp_path):
    place = tmp_path / "usb"
    place.mkdir()
    cfg.set(BackupPlaces, [str(place), str(place), str(bkp.backup_dir)])
    bkp.create()
    assert len(backups(place)) == 1
    assert len(backups(bkp.backup_dir)) == 1


def test_missing_backup_dir_is_recreated(bkp):
    import shutil

    shutil.rmtree(bkp.backup_dir)
    assert bkp.create() == []
    assert len(backups(bkp.backup_dir)) == 1


# ------------------------------------------------------------------ size rule
def test_create_records_the_size(bkp, cfg):
    assert cfg.get(DBSize) == 0
    bkp.create()
    assert cfg.get(DBSize) == backups(bkp.backup_dir)[0].stat().st_size


def test_create_skips_when_the_database_did_not_grow(bkp, cfg):
    bkp.create()
    bkp.create()
    assert len(backups(bkp.backup_dir)) == 1


def test_create_runs_when_the_database_grew(filled_file_env):
    from sqlalchemy import text

    env = filled_file_env
    env.bkp.create()
    with env.db.engine.begin() as conn:
        conn.execute(text("create table padding(x text)"))
        conn.execute(text("insert into padding values (:x)"), {"x": "x" * 200_000})
    env.bkp.create()
    assert len(backups(env.bkp.backup_dir)) == 2


def test_force_ignores_the_size_rule(bkp):
    bkp.create()
    bkp.create(force=True)
    assert len(backups(bkp.backup_dir)) == 2


def test_failed_run_does_not_record_the_size(bkp, cfg, monkeypatch):
    def failing(file, directory):
        raise OSError("disk full")

    monkeypatch.setattr(bkp, "_copy_atomic", failing)
    assert bkp.create() == [str(bkp.backup_dir)]
    assert cfg.get(DBSize) == 0


def test_size_is_recorded_if_at_least_one_place_worked(bkp, cfg, tmp_path):
    cfg.set(BackupPlaces, [str(tmp_path / "missing")])
    bkp.create()
    assert cfg.get(DBSize) > 0  # the default backup dir received it


# ------------------------------------------------------------------ cleanup
def test_create_leaves_no_temporary_files(bkp, cfg, tmp_path):
    before = tmp_dirs()
    cfg.set(BackupPlaces, [str(tmp_path / "missing")])
    bkp.create(force=True)
    assert tmp_dirs() == before
    assert leftovers(bkp.backup_dir) == []


def test_create_cleans_up_when_it_raises(bkp, monkeypatch):
    before = tmp_dirs()
    monkeypatch.setattr(bkp, "_inspect", lambda *a, **k: (["integrity: bad"], []))
    with pytest.raises(InvalidDumpFileError):
        bkp.create(force=True)
    assert tmp_dirs() == before


def test_failed_dump_cleans_its_directory(bkp, monkeypatch):
    before = tmp_dirs()

    def broken(dest):
        raise sqlite3.OperationalError("boom")

    monkeypatch.setattr(bkp, "_dump_to", broken)
    with pytest.raises(sqlite3.OperationalError):
        bkp.create_dump()
    assert tmp_dirs() == before


def test_integrity_failure_copies_nothing(bkp, cfg, monkeypatch, tmp_path):
    place = tmp_path / "usb"
    place.mkdir()
    cfg.set(BackupPlaces, [str(place)])
    monkeypatch.setattr(bkp, "_inspect", lambda *a, **k: (["integrity: bad"], []))
    with pytest.raises(InvalidDumpFileError, match="integrity"):
        bkp.create(force=True)
    assert backups(place) == [] and backups(bkp.backup_dir) == []
    assert cfg.get(DBSize) == 0
    assert "failed its integrity check" in bkp.log.file.read_text()


# ------------------------------------------------------------------ the app keeps working
def test_create_does_not_disturb_the_app_connection(filled_file_env):
    env = filled_file_env
    env.bkp.create()
    assert env.customers.count() == 40
    env.customers.delete(1)
    assert env.customers.count() == 39
