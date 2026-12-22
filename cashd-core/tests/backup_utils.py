"""Helpers shared by the backup tests."""

import gzip
import sqlite3
from pathlib import Path

from sqlalchemy import Engine, text


def count(engine: Engine, table: str = "clientes") -> int:
    with engine.connect() as conn:
        return conn.execute(text(f"select count(*) from {table}")).scalar_one()


def count_file(file: Path, table: str = "clientes") -> int:
    con = sqlite3.connect(file)
    try:
        return con.execute(f"select count(*) from {table}").fetchone()[0]
    finally:
        con.close()


def backups(directory: Path) -> list[Path]:
    """Finished backups in `directory` (no `.part` files)."""
    return sorted(directory.glob("backup_sqlite_*.db"))


def stashes(directory: Path) -> list[Path]:
    return sorted(directory.glob("stashed_sqlite_*.db"))


def leftovers(directory: Path) -> list[Path]:
    return sorted(directory.glob("*.part"))


def delete_customers(engine: Engine, keep: int = 0) -> None:
    """Remove every customer with `Id > keep` (and nothing else)."""
    with engine.begin() as conn:
        conn.execute(text("delete from clientes where Id > :keep"), {"keep": keep})


def make_copy(env) -> Path:
    """A standalone sqlite copy of the env's database, in a new temporary directory."""
    return env.bkp.create_dump()


def write_foreign_dump(directory: Path, kind: str) -> Path:
    """Create a small file that looks like a dump of another database."""
    samples = {
        "mysql": b"-- MySQL dump 10.13  Distrib 8.0\nCREATE TABLE `clientes` (`Id` int);\n",
        "mariadb": b"-- MariaDB dump 10.19\nCREATE TABLE `clientes` (`Id` int);\n",
        "postgres_text": b"-- PostgreSQL database dump\nCREATE TABLE clientes (id int);\n",
        "postgres_custom": b"PGDMP\x01\x0e\x00" + b"\x00" * 64,
        "sqlite_sql": b"PRAGMA foreign_keys=OFF;\nBEGIN TRANSACTION;\nCOMMIT;\n",
        "unknown": b"just some text that is not a database dump\n",
    }
    file = directory / f"{kind}.dump"
    if kind == "gzip":
        file.write_bytes(gzip.compress(b"-- MySQL dump\n"))
    else:
        file.write_bytes(samples[kind])
    return file
