from typing import ParamSpec, TypeVar

from sqlalchemy import URL, Engine, MetaData, create_engine, make_url
from sqlalchemy.pool import StaticPool

from .repo import TableRepo
from .source.base import _DataSource
from .table import DecBase

EngineObj = TypeVar("EngineObj", bound=type[TableRepo] | type[_DataSource])
"""Generic object type that uses a ``sqlalchemy.Engine`` as first init param."""

EngineObjParams = ParamSpec("EngineObjParams")
"""Other params necessary to initiate an ``EngineObj``."""


class DB:
    _SUPPORTED_BACKENDS = ("sqlite")

    def __init__(self, url: str | URL):
        self._check_database(url)
        self.url = make_url(url)
        self.backend = self.url.get_backend_name()
        self._dispose_engine()
        self.engine = self._get_engine(self.url)
        self.metadata.create_all(bind=self.engine)

    def change_database(self, url: str | URL):
        """Updates this instance to reflect the database."""
        self.__init__(url)

    @property
    def metadata(self) -> MetaData:
        """Cashd database metadata."""
        return DecBase.metadata

    def _check_database(self, url: str | URL):
        """No-op, might raise if this instance cannot reflect the database."""
        _url = make_url(url)
        backend = _url.get_backend_name()
        if backend not in self._SUPPORTED_BACKENDS:
            raise NotImplementedError(f"{backend=} not supported.")
        _engine = create_engine(_url)
        self.metadata.create_all(bind=_engine)

    def _get_engine(self, url: URL):
        """Returns an engine reflecting `url`."""
        backend = url.get_backend_name()
        if backend == "sqlite":
            engine = self._get_sqlite_engine(url)
        else:
            msg = f"{backend=} not supported."
            raise NotImplementedError(msg)
        return engine

    def _dispose_engine(self):
        """Safely disposes this instance's :attr:`engine` if it's set."""
        if isinstance(getattr(self, "engine", None), Engine):
            self.engine.dispose()

    @staticmethod
    def _get_sqlite_engine(url: URL) -> Engine:
        """Creates an engine for a sqlite Database."""
        options = {}
        if url.database in (None, "", ":memory:"):
            # Persist in-memory databases
            options["poolclass"] = StaticPool
            options["connect_args"] = {"check_same_thread": False}
        return create_engine(url, **options)
