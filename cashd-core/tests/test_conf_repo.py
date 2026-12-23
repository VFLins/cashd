"""`ConfigRepo`: reading, writing, caching, locking and logging of configurations."""

import os
import threading
from pathlib import Path

import pytest

from cashd_core.conf import (
    BackupOnTransaction,
    BackupPlaces,
    ConfigRepo,
    DBSize,
    DefaultCity,
    IntOption,
    ListOption,
    RowsPerPage,
    TextOption,
    TransactionsPerBackup,
    TransactionsToBackup,
)


class _Wait(IntOption):
    key, default = "wait", 20


class _Name(TextOption):
    file, section, key, default = "custom", "main", "name", "none"


class _Hooked(IntOption):
    key, default = "hooked", 0
    calls: list = []

    @classmethod
    def on_set(cls, cfg):
        cls.calls.append(cfg.get(cls))


# ------------------------------------------------------------------ construction
def test_creates_directories(tmp_path):
    ConfigRepo(tmp_path / "a" / "cfg", tmp_path / "b" / "logs")
    assert (tmp_path / "a" / "cfg").is_dir()
    assert (tmp_path / "b" / "logs").is_dir()


def test_accepts_str_paths(tmp_path):
    cfg = ConfigRepo(str(tmp_path / "cfg"), str(tmp_path / "logs"))
    cfg.set(_Wait, 5)
    assert cfg.get(_Wait) == 5
    assert isinstance(cfg.config_dir, Path) and isinstance(cfg.log_dir, Path)


def test_construction_writes_nothing_but_directories(tmp_path):
    ConfigRepo(tmp_path / "cfg", tmp_path / "logs")
    assert list((tmp_path / "cfg").iterdir()) == []
    assert list((tmp_path / "logs").iterdir()) == []


# ------------------------------------------------------------------ get / set
def test_get_returns_default_when_nothing_was_set(cfg):
    assert cfg.get(_Wait) == 20
    assert cfg.get(RowsPerPage) == RowsPerPage.default
    assert cfg.get(BackupPlaces) == []


def test_get_does_not_create_files(cfg):
    cfg.get(_Wait)
    assert list(cfg.config_dir.iterdir()) == []


def test_set_then_get(cfg):
    cfg.set(_Wait, 99)
    assert cfg.get(_Wait) == 99
    cfg.set(_Wait, 0)
    assert cfg.get(_Wait) == 0


def test_set_validates_type_before_touching_the_file(cfg):
    cfg.set(_Wait, 1)
    with pytest.raises(TypeError):
        cfg.set(_Wait, "2")  # type: ignore[arg-type]
    assert cfg.get(_Wait) == 1


def test_set_leaves_no_temporary_files(cfg):
    cfg.set(_Wait, 1)
    cfg.set(_Wait, 2)
    names = {p.name for p in cfg.config_dir.iterdir()}
    assert "prefs.ini" in names
    assert not any(n.endswith(".tmp") for n in names)


def test_options_are_written_to_their_own_file_and_section(cfg):
    cfg.set(_Wait, 3)
    cfg.set(_Name, "Maria")
    cfg.set(DBSize, 10)
    assert (cfg.config_dir / "prefs.ini").is_file()
    assert (cfg.config_dir / "custom.ini").is_file()
    assert (cfg.config_dir / "backup.ini").is_file()
    assert "[main]" in (cfg.config_dir / "custom.ini").read_text()
    assert "[scheduling]" in (cfg.config_dir / "backup.ini").read_text()
    assert "wait" not in (cfg.config_dir / "custom.ini").read_text()


def test_setting_one_option_keeps_the_others(cfg):
    cfg.set(_Wait, 3)
    cfg.set(DefaultCity, "Recife")
    cfg.set(_Wait, 4)
    assert cfg.get(DefaultCity) == "Recife"
    assert cfg.get(_Wait) == 4


def test_percent_signs_are_not_interpolated(cfg):
    cfg.set(DefaultCity, "100% %(x)s")
    assert cfg.get(DefaultCity) == "100% %(x)s"


def test_unicode_values(cfg):
    cfg.set(DefaultCity, "São Lourenço da Mata")
    assert cfg.get(DefaultCity) == "São Lourenço da Mata"


def test_list_option_roundtrip_through_the_file(cfg, tmp_path):
    places = [str(tmp_path / "one"), str(tmp_path / "two dir")]
    cfg.set(BackupPlaces, places)
    assert cfg.get(BackupPlaces) == places
    cfg.set(BackupPlaces, [])
    assert cfg.get(BackupPlaces) == []


def test_on_set_hook_runs_after_the_value_is_stored(cfg):
    _Hooked.calls.clear()
    cfg.set(_Hooked, 5)
    assert _Hooked.calls == [5]


def test_transactions_per_backup_resets_the_countdown(cfg):
    cfg.set(TransactionsToBackup, 3)
    cfg.set(TransactionsPerBackup, 50)
    assert cfg.get(TransactionsToBackup) == 50
    assert cfg.get(TransactionsPerBackup) == 50


def test_backup_option_defaults(cfg):
    assert cfg.get(BackupOnTransaction) is True
    assert cfg.get(TransactionsPerBackup) == 20
    assert cfg.get(TransactionsToBackup) == 20
    assert cfg.get(DBSize) == 0


# ------------------------------------------------------------------ invalid files
def test_invalid_stored_value_falls_back_to_default_and_is_logged(cfg):
    (cfg.config_dir / "prefs.ini").write_text("[default]\nwait = abc\n")
    assert cfg.get(_Wait) == 20
    log = (cfg.log_dir / "config.log").read_text()
    assert "WARNING" in log and "prefs.ini" in log and "wait" in log


def test_set_repairs_an_invalid_value(cfg):
    (cfg.config_dir / "prefs.ini").write_text("[default]\nwait = abc\n")
    cfg.set(_Wait, 8)
    assert cfg.get(_Wait) == 8


def test_missing_section_or_key_returns_default(cfg):
    (cfg.config_dir / "prefs.ini").write_text("[other]\nwait = 1\n")
    assert cfg.get(_Wait) == 20


def test_set_is_logged(cfg):
    cfg.set(_Wait, 1)
    assert "Updating prefs.ini[default].wait" in (cfg.log_dir / "config.log").read_text()


# ------------------------------------------------------------------ caching
def _bump_mtime(path: Path):
    st = path.stat()
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))


def test_external_edit_is_seen_after_the_file_changes(cfg):
    cfg.set(_Wait, 1)
    assert cfg.get(_Wait) == 1
    file = cfg.config_dir / "prefs.ini"
    file.write_text("[default]\nwait = 2\n")
    _bump_mtime(file)
    assert cfg.get(_Wait) == 2


def test_two_repos_on_the_same_directory_see_each_other(tmp_path):
    a = ConfigRepo(tmp_path / "cfg", tmp_path / "logs")
    b = ConfigRepo(tmp_path / "cfg", tmp_path / "logs")
    a.set(_Wait, 11)
    assert b.get(_Wait) == 11
    b.set(_Wait, 12)
    assert a.get(_Wait) == 12


def test_file_removed_after_being_cached_returns_default(cfg):
    cfg.set(_Wait, 5)
    assert cfg.get(_Wait) == 5
    (cfg.config_dir / "prefs.ini").unlink()
    assert cfg.get(_Wait) == 20


# ------------------------------------------------------------------ isolation
def test_repos_with_different_directories_do_not_share_values(tmp_path):
    a = ConfigRepo(tmp_path / "a" / "cfg", tmp_path / "a" / "logs")
    b = ConfigRepo(tmp_path / "b" / "cfg", tmp_path / "b" / "logs")
    a.set(_Wait, 1)
    assert b.get(_Wait) == 20
    assert not (tmp_path / "b" / "logs" / "config.log").exists()


def test_logs_go_to_the_log_dir_only(cfg):
    cfg.set(_Wait, 1)
    assert (cfg.log_dir / "config.log").is_file()
    assert not list(cfg.config_dir.glob("*.log"))


def test_set_dir_of_the_log_moves_future_entries(cfg, tmp_path):
    cfg.set(_Wait, 1)
    cfg.log.set_dir(tmp_path / "other_logs")
    cfg.set(_Wait, 2)
    assert (tmp_path / "other_logs" / "config.log").is_file()
    assert len((cfg.log_dir / "config.log").read_text().splitlines()) == 1


# ------------------------------------------------------------------ concurrency
class _A(IntOption):
    file, key, default = "race", "a", 0


class _B(IntOption):
    file, key, default = "race", "b", 0


class _C(IntOption):
    file, key, default = "race", "c", 0


def test_concurrent_writers_do_not_lose_updates(tmp_path):
    """Separate `ConfigRepo` objects (as separate processes would have) writing different
    keys of the same file must all be preserved."""
    repos = [ConfigRepo(tmp_path / "cfg", tmp_path / "logs") for _ in range(3)]
    errors = []

    def work(repo, option):
        try:
            for i in range(1, 31):
                repo.set(option, i)
        except Exception as err:  # pragma: no cover - only on failure
            errors.append(err)

    threads = [threading.Thread(target=work, args=(r, o)) for r, o in zip(repos, (_A, _B, _C))]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert errors == []
    final = ConfigRepo(tmp_path / "cfg", tmp_path / "logs")
    assert (final.get(_A), final.get(_B), final.get(_C)) == (30, 30, 30)


def test_concurrent_readers_and_writers_never_see_a_broken_file(tmp_path):
    cfg = ConfigRepo(tmp_path / "cfg", tmp_path / "logs")
    cfg.set(_Wait, 0)
    stop = threading.Event()
    seen = set()

    def reader():
        while not stop.is_set():
            seen.add(cfg.get(_Wait))

    t = threading.Thread(target=reader)
    t.start()
    for i in range(1, 60):
        cfg.set(_Wait, i)
    stop.set()
    t.join()
    assert seen <= set(range(0, 60))  # only values that were really written
    assert not (tmp_path / "logs" / "config.log").read_text().count("WARNING")
