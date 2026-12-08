from pathlib import Path

from sqlalchemy import Engine, create_engine
from sqlalchemy.pool import StaticPool

from cashd_core import const

from .repo import CustomerRepo, TransactionRepo
from .table import DecBase

DB_URL = f"sqlite:///{Path(const.DATA_DIR, 'database.db')}"


class DB:
    def __init__(self, url: str = DB_URL):
        self.url = url
        self.customers = CustomerRepo(db=self)
        """Repository of handlers for the Customer table."""

        self.transactions = TransactionRepo(db=self)
        """Repository of handlers for the Transactions table."""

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
