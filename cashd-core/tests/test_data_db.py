"""`DB`: engine creation from urls, in-memory databases and url changes."""

import threading

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from cashd_core.data import DB
from cashd_core.data.table import Customer, DecBase

from . import mock_data

TABLES = {"clientes", "transacoes"}


def tables(engine) -> set[str]:
    return set(inspect(engine).get_table_names())


# ------------------------------------------------------------------ creation
def test_in_memory_database_has_the_schema():
    db = DB("sqlite://")
    assert db.backend == "sqlite"
    assert tables(db.engine) == TABLES
    assert db.metadata is DecBase.metadata


def test_explicit_memory_url():
    assert tables(DB("sqlite:///:memory:").engine) == TABLES


def test_file_database_is_created(tmp_path):
    file = tmp_path / "sub.db"
    db = DB(f"sqlite:///{file}")
    assert file.is_file()
    assert tables(db.engine) == TABLES
    assert str(db.url).endswith("sub.db")


def test_file_database_keeps_its_data(tmp_path):
    url = f"sqlite:///{tmp_path / 'keep.db'}"
    first = DB(url)
    mock_data.populate(first.engine)
    first.engine.dispose()
    second = DB(url)
    with Session(second.engine) as ses:
        assert ses.query(Customer).count() == mock_data.N_CUSTOMERS


def test_unsupported_backend_is_refused():
    with pytest.raises(NotImplementedError, match="postgresql"):
        DB("postgresql://user:pw@localhost/db")
    with pytest.raises(NotImplementedError, match="mysql"):
        DB("mysql://user:pw@localhost/db")


def test_get_engine_is_usable_without_an_instance():
    from sqlalchemy import make_url

    engine = DB.get_engine(make_url("sqlite://"))
    assert engine.dialect.name == "sqlite"


# ------------------------------------------------------------------ in memory
def test_memory_database_survives_across_sessions():
    db = DB("sqlite://")
    mock_data.populate(db.engine)
    with Session(db.engine) as ses:
        assert ses.query(Customer).count() == mock_data.N_CUSTOMERS
    with Session(db.engine) as ses:  # a new session sees the same database
        assert ses.query(Customer).count() == mock_data.N_CUSTOMERS


def test_memory_database_is_shared_between_threads():
    db = DB("sqlite://")
    mock_data.populate(db.engine)
    counts = []

    def read():
        with Session(db.engine) as ses:
            counts.append(ses.query(Customer).count())

    threads = [threading.Thread(target=read) for _ in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert counts == [mock_data.N_CUSTOMERS] * 4


def test_memory_databases_are_independent():
    a, b = DB("sqlite://"), DB("sqlite://")
    mock_data.populate(a.engine)
    with Session(b.engine) as ses:
        assert ses.query(Customer).count() == 0


# ------------------------------------------------------------------ changing the url
def test_changing_url_replaces_the_engine(tmp_path):
    db = DB("sqlite://")
    mock_data.populate(db.engine)
    old_engine = db.engine
    db.url = f"sqlite:///{tmp_path / 'other.db'}"
    assert db.engine is not old_engine
    assert str(db.url).endswith("other.db")
    assert tables(db.engine) == TABLES  # schema created in the new database
    with Session(db.engine) as ses:
        assert ses.query(Customer).count() == 0  # and the data stayed behind


def test_changing_url_to_unsupported_keeps_the_database_usable():
    db = DB("sqlite://")
    mock_data.populate(db.engine)
    old_url = str(db.url)
    with pytest.raises(NotImplementedError):
        db.url = "postgresql://user:pw@localhost/db"
    assert str(db.url) == old_url
    assert db.backend == "sqlite"
    with Session(db.engine) as ses:  # the old engine was not disposed
        assert ses.query(Customer).count() == mock_data.N_CUSTOMERS


def test_url_setter_accepts_only_strings_that_make_a_url():
    db = DB("sqlite://")
    with pytest.raises(Exception):
        db.url = "not a url"


def test_queries_work_after_the_url_changes(tmp_path):
    db = DB("sqlite://")
    db.url = f"sqlite:///{tmp_path / 'x.db'}"
    with db.engine.connect() as conn:
        assert conn.execute(text("select 1")).scalar() == 1
