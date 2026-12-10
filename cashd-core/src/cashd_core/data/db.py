from collections.abc import Callable
from inspect import isroutine
from pathlib import Path
from typing import Concatenate, ParamSpec, TypeVar, overload

from sqlalchemy import Engine, create_engine
from sqlalchemy.pool import StaticPool

from cashd_core import const

from .repo import TableRepo
from .source.base import _DataSource
from .table import DecBase

DB_URL = f"sqlite:///{Path(const.DATA_DIR, 'database.db')}"

EngineObj = TypeVar("EngineObj", bound=type[TableRepo] | type[_DataSource])
"""Generic object type that uses a ``sqlalchemy.Engine`` as first init param."""

EngineObjParams = ParamSpec("EngineObjParams")
"""Other params necessary to initiate an ``EngineObj``."""


class DB:
    def __init__(self, url: str = DB_URL):
        self.url = url
        if url.lower().startswith("sqlite"):
            self.engine = self.get_sqlite_engine(url)
        else:
            raise NotImplementedError(f"No handler available for database {url=}")
        DecBase.metadata.create_all(self.engine)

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
        """Create or reinitiate an engine object, passing this ``DB`` engine as first
        argument.
        """
        if isinstance(object, type) or isroutine(object):
            return object(self.engine, *args, **kwargs)
        return object.__init__(self.engine, *args, **kwargs)
