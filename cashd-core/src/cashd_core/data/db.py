from collections.abc import Callable
from inspect import isroutine
from typing import Concatenate, ParamSpec, TypeVar, overload

from sqlalchemy import Engine, MetaData, create_engine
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
        self._url = url
        self._engine = self.get_sqlite_engine(url)
        self._metadata = DecBase.metadata
        self._metadata.create_all(self.engine)

    @property
    def url(self) -> str:
        return self._url

    @url.setter
    def url(self, value: str):
        self._url = value
        self._engine.dispose()
        self._engine = self.get_sqlite_engine(value)
        self.metadata.create_all(self.engine)

    @property
    def engine(self) -> Engine:
        return self._engine

    @property
    def metadata(self) -> MetaData:
        return self._metadata

    @staticmethod
    def get_sqlite_engine(url: str) -> Engine:
        """Creates an engine for a sqlite Database."""
        options = {}
        if url in ("sqlite://", "sqlite:///:memory:"):
            # Persist in-memory databases
            options["poolclass"] = StaticPool
            options["connect_args"] = {"check_same_thread": False}
        return create_engine(url, **options)

    @overload
    def use(
        self,
        object: Callable[Concatenate[Engine, EngineObjParams], EngineObj],
        *args: EngineObjParams.args,
        **kwargs: EngineObjParams.kwargs,
    ) -> EngineObj: ...
    @overload
    def use(self, object: EngineObj) -> EngineObj: ...
    def use(self, object, *args, **kwargs):
        """Create or reinitiate an engine object, passing this `DB` engine as first
        argument.
        """
        if isinstance(object, type) or isroutine(object):
            return object(self.engine, *args, **kwargs)
        object.__init__(self.engine, *args, **kwargs)
        return object
