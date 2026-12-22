"""`CashdEnv`: the injectable environment. Every test here runs with temporary paths."""

import subprocess
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from cashd_core import CashdEnv
from cashd_core.backup import BackupSQLite
from cashd_core.conf import (
    BackupOnTransaction,
    ConfigRepo,
    RowsPerPage,
    TransactionsPerBackup,
    TransactionsToBackup,
)
from cashd_core.data.table import Transaction

from . import mock_data
from .backup_utils import backups, count


def tree(path: Path) -> list[Path]:
    return sorted(path.rglob("*"))


def add_transaction(env: CashdEnv, value: int = 100) -> int:
    return env.transactions.add(
        Transaction(IdCliente=1, DataTransac=date.today(), Valor=value)
    )


# ------------------------------------------------------------------ layout
def test_directories_live_inside_the_given_cashd_dir(tmp_path):
    root = tmp_path / "cashd"
    env = CashdEnv(cashd_dir=root)
    assert env.cashd_dir == root
    assert env.config_dir == root / "configs"
    assert env.log_dir == root / "logs"
    assert env.data_dir == root / "data"
    assert env.documents_dir == root / "documents"
    assert env.backup_dir == root / "data" / "backup"
    assert env.db_file == root / "data" / "database.db"
    for directory in (
        env.cashd_dir,
        env.config_dir,
        env.log_dir,
        env.data_dir,
        env.documents_dir,
        env.backup_dir,
    ):
        assert directory.is_dir()
    env.db.engine.dispose()


def test_explicit_config_and_log_dirs_win(tmp_path):
    env = CashdEnv(
        cashd_dir=tmp_path / "cashd",
        config_dir=tmp_path / "my_cfg",
        log_dir=tmp_path / "my_logs",
    )
    assert env.config_dir == tmp_path / "my_cfg"
    assert env.log_dir == tmp_path / "my_logs"
    env.cfg.set(RowsPerPage, 5)
    assert (tmp_path / "my_cfg" / "prefs.ini").is_file()
    assert (tmp_path / "my_logs" / "config.log").is_file()
    assert not (tmp_path / "cashd" / "configs" / "prefs.ini").exists()
    env.db.engine.dispose()


def test_default_database_is_a_file_in_the_data_dir(file_env):
    assert str(file_env.db.url).endswith("data/database.db")
    assert file_env.db_file.is_file()


def test_memory_database_creates_no_database_file(env):
    assert not env.db_file.exists()
    assert env.db_url == "sqlite://"


def test_everything_stays_inside_the_temporary_directory(tmp_path, isolated_home):
    env = CashdEnv(db_url="sqlite://", cashd_dir=tmp_path / "cashd")
    env.cfg.set(RowsPerPage, 7)
    env.bkp.create(force=True)
    env.bkp.log.info("x")
    assert tree(isolated_home) == []  # the (fake) home was never touched
    env.db.engine.dispose()


def test_default_locations_resolve_to_the_fake_home(isolated_home):
    """Without arguments the env falls back to default paths, in tests that is the
    temporary home from `conftest.isolated_home`, never the real one."""
    env = CashdEnv(db_url="sqlite://")
    for directory in (env.cashd_dir, env.config_dir, env.log_dir, env.data_dir):
        assert isolated_home in directory.parents
    env.db.engine.dispose()


def test_creating_the_env_twice_on_the_same_dir_is_fine(tmp_path):
    a = CashdEnv(cashd_dir=tmp_path / "c")
    b = CashdEnv(cashd_dir=tmp_path / "c")
    assert a.db_file == b.db_file
    a.db.engine.dispose()
    b.db.engine.dispose()


# ------------------------------------------------------------------ wiring
def test_components_share_config_engine_and_directories(env):
    assert isinstance(env.cfg, ConfigRepo)
    assert isinstance(env.bkp, BackupSQLite)
    assert env.bkp.cfg is env.cfg
    assert env.bkp.engine is env.db.engine
    assert env.bkp.metadata is env.db.metadata
    assert env.bkp.backup_dir == env.backup_dir
    assert env.bkp.stash_dir == env.data_dir
    assert env.cfg.config_dir == env.config_dir
    assert env.cfg.log_dir == env.log_dir
    assert env.bkp.log.file == env.log_dir / "backup.log"
    assert env.cfg.log.file == env.log_dir / "config.log"


def test_repos_use_the_current_engine(env):
    assert env.customers.engine is env.db.engine
    assert env.transactions.engine is env.db.engine


def test_envs_are_independent(tmp_path):
    a = CashdEnv(db_url="sqlite://", cashd_dir=tmp_path / "a")
    b = CashdEnv(db_url="sqlite://", cashd_dir=tmp_path / "b")
    mock_data.populate(a.db.engine)
    a.cfg.set(RowsPerPage, 3)
    assert a.customers.count() == 40
    assert b.customers.count() == 0
    assert b.cfg.get(RowsPerPage) == RowsPerPage.default
    a.db.engine.dispose()
    b.db.engine.dispose()


# ------------------------------------------------------------------ change_db
def test_change_db_replaces_the_engine_and_the_backup(env, tmp_path):
    mock_data.populate(env.db.engine)
    old_engine, old_bkp = env.db.engine, env.bkp
    url = f"sqlite:///{tmp_path / 'other.db'}"
    env.change_db(url)
    assert env.db_url == url
    assert env.db.engine is not old_engine
    assert env.bkp is not old_bkp
    assert env.bkp.engine is env.db.engine
    assert env.customers.count() == 0  # a different database
    assert (tmp_path / "other.db").is_file()


def test_change_db_keeps_the_directories_and_logs(env, tmp_path):
    env.change_db(f"sqlite:///{tmp_path / 'other.db'}")
    assert env.bkp.log.file == env.log_dir / "backup.log"
    assert env.bkp.backup_dir == env.backup_dir
    assert env.bkp.stash_dir == env.data_dir


def test_backup_after_change_db_uses_the_new_database(file_env, tmp_path):
    mock_data.populate(file_env.db.engine)
    file_env.change_db("sqlite://")
    file_env.bkp.create(force=True)
    (file,) = backups(file_env.backup_dir)
    from .backup_utils import count_file

    assert count_file(file) == 0  # the new (empty) database was copied


def test_change_db_to_an_unsupported_database_changes_nothing(env):
    mock_data.populate(env.db.engine)
    url, bkp = env.db_url, env.bkp
    with pytest.raises(NotImplementedError):
        env.change_db("postgresql://user:pw@localhost/db")
    assert env.db_url == url
    assert env.bkp is bkp
    assert env.customers.count() == 40


# ------------------------------------------------------------------ directory setters
def test_setting_the_log_dir_moves_every_log(env, tmp_path):
    env.log_dir = tmp_path / "new_logs"
    env.cfg.set(RowsPerPage, 1)
    env.bkp.log.info("hello")
    assert (tmp_path / "new_logs" / "config.log").is_file()
    assert (tmp_path / "new_logs" / "backup.log").is_file()
    assert env.log_dir == tmp_path / "new_logs"


def test_setting_the_config_dir_moves_the_configuration(env, tmp_path):
    env.cfg.set(RowsPerPage, 11)
    env.config_dir = tmp_path / "new_cfg"
    assert env.cfg.get(RowsPerPage) == RowsPerPage.default  # nothing there yet
    env.cfg.set(RowsPerPage, 22)  # the new directory must be usable
    assert (tmp_path / "new_cfg" / "prefs.ini").is_file()
    assert env.cfg.get(RowsPerPage) == 22


def test_dir_setters_accept_none_to_go_back_to_the_default(env, tmp_path):
    default = env.log_dir
    env.log_dir = tmp_path / "elsewhere"
    env.log_dir = None
    assert env.log_dir == default


# ------------------------------------------------------------------ backup on transaction
@pytest.fixture
def counting(file_env):
    """Environment where a backup is made every 3 transactions."""
    mock_data.populate(file_env.db.engine)
    file_env.cfg.set(TransactionsPerBackup, 3)
    return file_env


def test_a_transaction_does_not_back_up_before_the_limit(counting):
    add_transaction(counting)
    add_transaction(counting)
    assert backups(counting.backup_dir) == []


def test_backup_is_made_on_every_nth_transaction(counting):
    for _ in range(3):
        add_transaction(counting)
    assert len(backups(counting.backup_dir)) == 1
    for _ in range(3):
        add_transaction(counting)
    assert len(backups(counting.backup_dir)) == 2


def test_countdown_is_restarted_after_a_backup(counting):
    for _ in range(3):
        add_transaction(counting)
    assert counting.cfg.get(TransactionsToBackup) == 3


def test_countdown_decreases_with_every_transaction(counting):
    add_transaction(counting)
    assert counting.cfg.get(TransactionsToBackup) == 2
    add_transaction(counting)
    assert counting.cfg.get(TransactionsToBackup) == 1


def test_backup_made_by_a_transaction_contains_it(counting):
    from .backup_utils import count_file

    for _ in range(3):
        add_transaction(counting)
    (file,) = backups(counting.backup_dir)
    assert count_file(file, "transacoes") == 160 + 3


def test_disabled_backup_on_transaction(counting):
    counting.cfg.set(BackupOnTransaction, False)
    for _ in range(10):
        add_transaction(counting)
    assert backups(counting.backup_dir) == []
    assert counting.cfg.get(TransactionsToBackup) == 3  # untouched


def test_every_transaction_is_stored_even_if_the_backup_fails(counting, monkeypatch):
    def failing(force=False):
        raise OSError("backup disk is gone")

    monkeypatch.setattr(counting.bkp, "create", failing)
    for _ in range(3):
        add_transaction(counting)  # must not raise: the row is already committed
    assert counting.transactions.count() == 160 + 3


def test_backup_failure_is_logged_and_the_countdown_restarts(counting, monkeypatch):
    def failing(force=False):
        raise OSError("backup disk is gone")

    monkeypatch.setattr(counting.bkp, "create", failing)
    for _ in range(3):
        add_transaction(counting)
    assert "backup disk is gone" in counting.bkp.log.file.read_text()
    assert counting.cfg.get(TransactionsToBackup) == 3


def test_negative_countdown_does_not_block_backups(counting):
    counting.cfg.set(TransactionsToBackup, -4)
    add_transaction(counting)
    assert len(backups(counting.backup_dir)) == 1


def test_changing_the_period_restarts_the_countdown(counting):
    add_transaction(counting)
    counting.cfg.set(TransactionsPerBackup, 5)
    assert counting.cfg.get(TransactionsToBackup) == 5


def test_period_of_one_backs_up_every_transaction(file_env):
    mock_data.populate(file_env.db.engine)
    file_env.cfg.set(TransactionsPerBackup, 1)
    add_transaction(file_env)
    add_transaction(file_env)
    assert len(backups(file_env.backup_dir)) == 2


# ------------------------------------------------------------------ dark mode
def fake_run(stdout: str):
    return lambda *a, **k: SimpleNamespace(stdout=stdout, returncode=0)


def test_linux_dark_mode_detection(env, monkeypatch):
    monkeypatch.setattr("cashd_core.env.platform", "linux")
    monkeypatch.setattr(subprocess, "run", fake_run("'Adwaita-dark'\n"))
    assert env.sys_dark_mode() is True
    monkeypatch.setattr(subprocess, "run", fake_run("'Adwaita'\n"))
    assert env.sys_dark_mode() is False


def test_linux_without_gsettings_is_not_dark(env, monkeypatch):
    monkeypatch.setattr("cashd_core.env.platform", "linux")

    def missing(*a, **k):
        raise FileNotFoundError("gsettings")

    monkeypatch.setattr(subprocess, "run", missing)
    assert env.sys_dark_mode() is False


def test_windows_detection_without_the_registry_module(env):
    assert CashdEnv._windows_dark_mode() is False  # `winreg` does not exist on linux


def test_unknown_platforms_are_not_dark(env, monkeypatch):
    monkeypatch.setattr("cashd_core.env.platform", "darwin")
    assert env.sys_dark_mode() is False
