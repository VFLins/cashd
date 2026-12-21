from typing import ParamSpec, TypeVar

from sqlalchemy import URL, Engine, create_engine, make_url
from sqlalchemy.pool import StaticPool

from .repo import TableRepo
from .source.base import _DataSource
from .table import DecBase

EngineObj = TypeVar("EngineObj", bound=type[TableRepo] | type[_DataSource])
"""Generic object type that uses a ``sqlalchemy.Engine`` as first init param."""

EngineObjParams = ParamSpec("EngineObjParams")
"""Other params necessary to initiate an ``EngineObj``."""


class DB:
    def __init__(self, url: str):
        self._url = make_url(url)
        self.backend = self._url.get_backend_name()
        self._engine = self.get_engine(self._url)
        self._metadata = DecBase.metadata
        self._metadata.create_all(self.engine)

    @property
    def url(self) -> URL:
        return self._url

    @url.setter
    def url(self, value: str):
        self._url = make_url(value)
        self.backend = self._url.get_backend_name()
        self._engine.dispose()
        self._engine = self.get_engine(self._url)
        self.metadata.create_all(self.engine)

    @property
    def engine(self) -> Engine:
        return self._engine

    def get_engine(self, url: URL) -> Engine:
        """Disposes and updates this instance's `Engine`, returning it."""
        if isinstance(self._engine, Engine):
            self._engine.dispose()
        if self.backend == "sqlite":
            self._engine = self.get_sqlite_engine(url)
        else:
            msg = f"Handling of {self.backend} databases not implemented."
            raise NotImplementedError(msg)
        return self._engine

    @staticmethod
    def get_sqlite_engine(url: URL) -> Engine:
        """Creates an engine for a sqlite Database."""
        options = {}
        if url in ("sqlite://", "sqlite:///:memory:", ":memory:", "", None):
            # Persist in-memory databases
            options["poolclass"] = StaticPool
            options["connect_args"] = {"check_same_thread": False}
        return create_engine(url, **options)
