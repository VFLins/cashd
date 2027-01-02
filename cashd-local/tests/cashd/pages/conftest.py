"""Fixtures shared by the page tests.

Every test here runs against a :class:`cashd_core.CashdEnv` whose database lives in
memory and whose directories live under ``tmp_path``, so nothing in the real user
directories (database, configuration, logs, backups) is read or written.

All tests and fixtures that touch widgets are ``async``: the test runner executes
coroutines in the thread of the user interface, and GUI toolkits only accept calls
from that thread.
"""

import asyncio
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import pytest
import pytest_asyncio
import toga
from cashd_core import CashdEnv
from cashd_core.conf import ConfigRepo
from cashd_core.data.table import Customer, Transaction, get_default_customer

from cashd import pages

from ..probes import get_probe


@dataclass
class FakeWindow:
    """Stands in for the main window, so tests decide its size."""

    size: tuple[int, int] = (800, 640)
    min_size: tuple[int, int] = (420, 490)


@dataclass
class FakeApp:
    main_window: FakeWindow


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    """Redirect everything that would point to the real user directories."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(home / ".local" / "share"))
    monkeypatch.setenv("XDG_STATE_HOME", str(home / ".local" / "state"))
    monkeypatch.setattr(CashdEnv, "DEFAULT_HOME", home / "Cashd")


@pytest.fixture
def env(tmp_path) -> CashdEnv:
    env = CashdEnv(db_url="sqlite://", cashd_dir=tmp_path / "cashd")
    yield env
    env.db.engine.dispose()


@pytest.fixture
def window() -> FakeWindow:
    return FakeWindow()


@pytest.fixture
def fake_app(window) -> FakeApp:
    return FakeApp(main_window=window)


@pytest.fixture
def disk_cfg(env):
    """Returns a function that reads the configuration straight from disk, through
    a brand new :class:`ConfigRepo`, so values cached by ``env.cfg`` do not count.
    """

    def read(option):
        return ConfigRepo(env.config_dir, env.log_dir).get(option)

    return read


# ------------------------------------------------------------------------- data
def new_customer(env: CashdEnv, first="ana", last="lima", **fields) -> int:
    """Registers a customer in `env`, returns its id."""
    customer = get_default_customer(env.cfg)
    customer.PrimeiroNome, customer.Sobrenome = first, last
    customer.Cidade, customer.Estado = "Fortaleza", "CE"
    customer.Telefone = "(85) 91234-5678"
    for name, value in fields.items():
        setattr(customer, name, value)
    return env.customers.add(customer)


def new_transaction(
    env: CashdEnv, customer_id: int, cents: int, day: date | None = None
) -> int:
    return env.transactions.add(
        Transaction(
            IdCliente=customer_id,
            DataTransac=day or date.today(),
            CarimboTempo=datetime.now(),
            Valor=cents,
        )
    )


@pytest.fixture
def customers(env) -> dict[str, int]:
    """Three customers, ordered by id: Ana, Bruno and Carla."""
    return {
        "ana": new_customer(env, "ana", "lima", Apelido="aninha", Bairro="centro"),
        "bruno": new_customer(env, "bruno", "souza", Cidade="Sobral"),
        "carla": new_customer(env, "carla", "dias", Estado="PE", Cidade="Recife"),
    }


# --------------------------------------------------------------------- sections
async def _attach(mainwindow, section):
    """Shows `section` on the real window, so its native widgets exist."""
    previous = mainwindow.content
    mainwindow.content = section.full_contents
    return previous


@pytest_asyncio.fixture
async def transac(env, fake_app, mainwindow, customers):
    section = pages.TransacSection(app=fake_app, env=env)
    previous = await _attach(mainwindow, section)
    yield section
    mainwindow.content = previous


@pytest_asyncio.fixture
async def new_customer_section(env, fake_app, mainwindow):
    section = pages.CreateCustomerSection(app=fake_app, env=env)
    previous = await _attach(mainwindow, section)
    yield section
    mainwindow.content = previous


@pytest_asyncio.fixture
async def config(env, fake_app, mainwindow):
    section = pages.ConfigSection(app=fake_app, env=env)
    previous = await _attach(mainwindow, section)
    yield section
    mainwindow.content = previous


# ----------------------------------------------------------------------- probes
def list_probe(section) -> object:
    return get_probe("widget", "DetailedList")(section.customer_selector.data_widget)


def table_probe(table: toga.Table) -> object:
    return get_probe("widget", "Table")(table)


async def select_customer(section, index: int = 0):
    """Selects the `index`-th row of the customer list, as a user clicking it."""
    probe = list_probe(section)
    probe.select(index)
    await settle(0.05)


def field(form, name: str) -> toga.Widget:
    """Input widget of the form field called `name`."""
    return form.fields[name].input


async def settle(delay: float = 0.02):
    """Lets the event loop run pending callbacks."""
    await asyncio.sleep(delay)


async def lose_focus(widget: toga.Widget):
    """Runs the handler of the widget losing focus."""
    widget.on_lose_focus()
    await settle()


async def gain_focus(widget: toga.Widget):
    """Runs the handler of the widget gaining focus."""
    widget.on_gain_focus()
    await settle()
