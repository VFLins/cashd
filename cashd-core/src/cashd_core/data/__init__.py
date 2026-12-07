
from .table import Customer, Transaction
from cashd_core import const
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool


DB_URL = f"sqlite:///{Path(const.DATA_DIR, 'database.db')}"


class DB:
    def __init__(self, url: str = DB_URL):
        self.url = url
        options = {}
        if url in ("sqlite://", "sqlite:///:memory:"):
            # Persist in-memory databases
            options = {
                "poolclass": StaticPool,
                "connect_args": {"check_same_thread": False},
            }
        self.engine = create_engine(url, **options)

    def add_customer(self):
        pass
