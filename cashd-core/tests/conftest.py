"""Fixtures shared by every core test.

Nothing here may touch the production directories or database: every test runs with
a fake home directory, and every `CashdEnv` receives temporary paths.
"""

from collections.abc import Generator
from pathlib import Path

import pytest
from sqlalchemy import Engine, event

from cashd_core import CashdEnv
from cashd_core.conf import ConfigRepo

from . import mock_data


@pytest.fixture(autouse=True)
def isolated_home(tmp_path_factory, monkeypatch) -> Path:
    """Point the user's home and `CashdEnv.DEFAULT_HOME` to a temporary directory, so
    code that falls back to default locations cannot reach the real ones."""
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setattr(CashdEnv, "DEFAULT_HOME", home / ".local" / "share" / "Cashd")
    return home


@pytest.fixture(autouse=True)
def dispose_engines() -> Generator[None]:
    """Dispose every engine used by a test, so no database connection outlives it."""
    engines: dict[int, Engine] = {}

    def remember(conn):
        engines[id(conn.engine)] = conn.engine

    event.listen(Engine, "engine_connect", remember)
    yield
    event.remove(Engine, "engine_connect", remember)
    for engine in engines.values():
        engine.dispose()


@pytest.fixture
def cfg(tmp_path) -> ConfigRepo:
    """Config repository writing to temporary directories."""
    return ConfigRepo(tmp_path / "configs", tmp_path / "logs")


@pytest.fixture
def env(tmp_path) -> Generator[CashdEnv]:
    """Environment with an in-memory database and temporary directories."""
    env = CashdEnv(db_url="sqlite://", cashd_dir=tmp_path / "cashd")
    yield env
    env.db.engine.dispose()


@pytest.fixture
def file_env(tmp_path) -> Generator[CashdEnv]:
    """Environment with a database file (inside a temporary directory)."""
    env = CashdEnv(cashd_dir=tmp_path / "cashd")
    yield env
    env.db.engine.dispose()


@pytest.fixture
def filled_env(env) -> CashdEnv:
    """In-memory environment with the mock customers and transactions."""
    mock_data.populate(env.db.engine)
    return env


@pytest.fixture
def filled_file_env(file_env) -> CashdEnv:
    """File based environment with the mock customers and transactions."""
    mock_data.populate(file_env.db.engine)
    return file_env


@pytest.fixture
def rows_per_page(monkeypatch):
    """Sets the page size used by paginated data sources.

    Data sources still read this from the legacy ``prefs`` module, this fixture is the
    only place that knows about it.
    """
    from types import SimpleNamespace

    def set_(n: int):
        fake = SimpleNamespace(settings=SimpleNamespace(data_tables_rows_per_page=n))
        monkeypatch.setattr("cashd_core.data.source.base.prefs", fake, raising=False)

    set_(10)
    return set_
