import sqlite3
from enum import IntEnum
from pathlib import Path

from sqlalchemy import Engine, MetaData, text
from sqlalchemy.exc import DatabaseError

from cashd_core.const import DATA_DIR, DB_FILE

from .exc import (
    IncompatibleSchemaError,
    InvalidDumpFileError,
    UnidentifiedDumpFileError,
)
from .io import copy_file, file_is_empty, logger, rename_file


class DBType(IntEnum):
    NOT_IDENTIFIED = 0
    SQLITE = 1


def compatible_schema(engine: Engine, expected: MetaData):
    """Create all missing tables in `engine` database after checking for schema
    compatibility.

    :param engine: Engine to the database.
    :param expected: MetaData object containing expected schema.

    :raises IncompatibleSchemaError: If schema is incompatible.
    """
    reflected = MetaData()
    reflected.reflect(bind=engine)

    for name, table in expected.tables.items():
        if name not in reflected.tables:
            continue
        cols = set(reflected.tables[name].columns)
        for col in table.columns:
            if col.name not in cols:
                raise IncompatibleSchemaError(f"Missing {col.name=} in table {name!r}")

    expected.create_all(bind=engine)


def is_sqlite_dumpfile(file: str | Path) -> bool:
    """Check if `file` is a sqlite dump file.

    :param file: Full path to dumpfile.
    """
    path = Path(file)
    with open(path, "rb") as f:
        return f.read(16) == b"SQLite format 3\x00"


def is_dumpfile(file: str | Path) -> bool:
    """Checks if `dumpfile` is a possible database dumpfile.

    :param file: Full path to dumpfile.

    :raises FileNotFoundError: If `file` is not an existing file.
    :raises InvalidDumpFileError: If `file` is not a dumpfile.
    """
    if file_is_empty(file):
        msg = f"An empty file is not a valid dumpfile: {file!r}."
        logger.error(msg)
        raise InvalidDumpFileError(msg)

    try:
        dbtype = "Unknown"
        if is_sqlite_dumpfile(file):
            dbtype = "SQLite"
        logger.debug(f"Verified dumpfile {file!r} of {dbtype=}")
        return dbtype != "Unknown"
    except (FileNotFoundError, IsADirectoryError) as err:
        raise FileNotFoundError(f"{file!r} does not exist or is not a file.") from err


def verify_sqlite(engine: Engine) -> bool:
    """Checks integrity of a sqlite database.

    :param file: Path to the file to be checked.
    :param engine: Engine to the database.

    :returns: A boolean value telling if passed the integrity check.

    :raises FileNotFoundError: If `file` does not exist.
    """
    try:
        with engine.connect() as c:
            result = c.execute(text("PRAGMA quick_check(1)")).scalar_one_or_none()
            return result == "ok"
    except DatabaseError:
        return False


def verify_db(engine: Engine, metadata: MetaData) -> bool:
    """Checks if the database can be used for Cashd transactions. Should only be used
    internally.

    :param engine: Engine to the live database.
    :param dump_type: Identified type of database.

    :raises UnidentifiedDumpFileError: If the database is not identified.
    :raises IncompatibleSchemaError: If schema is incompatible.
    """
    _ = compatible_schema(engine, metadata)  # raise IncompatibleSchemaError
    name = engine.dialect.name
    if name == "sqlite":
        return verify_sqlite(engine)
    else:
        raise UnidentifiedDumpFileError(
            "Cannot verify integrity of unidentified databases."
        )


def load_sqlite_dumpfile(file: str | Path, engine: Engine):
    """Loads a sqlite dumpfile into the database.

    :param file: Full path to the dumpfile.
    :param engine: Engine to the live database.
    """
    with engine.connect() as conn:
        src = sqlite3.connect(file)
        dst = conn.connection.driver_connection
        with src:
            src.backup(dst)


def load_dumpfile(file: str | Path, engine: Engine):
    """Loads a dumpfile into the database.

    :param file: Full path to the dumpfile.
    :param engine: Engine to the live database.

    :raises UnidentifiedDumpFileError: If the database is not identified.
    """
    name = engine.dialect.name
    if name == "sqlite":
        return load_sqlite_dumpfile(file, engine)
    else:
        raise UnidentifiedDumpFileError("Cannot load unidentified databases.")


def load(file: str | Path, engine: Engine, metadata: MetaData) -> None:
    """If `file` is a valid dumpfile, loads it as the current database in Cashd.
    If a database is already present, it will be renamed to a unique name and will be
    kept in the directory.

    :param file: Full path to the dumpfile to be loaded to the database.

    :raises InvalidDumpFileError: If the file cannot be loaded.
    :raises OSError: If unable to create stash file before loading.
    """
    logger.debug("function call: load")
    try:
        stashed = copy_file(DB_FILE, DATA_DIR, prefix="stashed")
    except (NotADirectoryError, FileNotFoundError):
        logger.exception("Unable to create stash file before loading a backup.")
        raise
    name = engine.dialect.name
    database = engine.url.database
    if (name == "sqlite") and (database == file):
        return  # Just create stash file if user loaded current DB

    # Load after checking, raises if check fails
    if is_dumpfile(file):
        loaded = None
        try:
            loaded = copy_file(file=file, target=DATA_DIR, prefix="loaded")
        except (NotADirectoryError, FileNotFoundError):
            logger.exception("Could not copy the dumpfile before loading.")
            raise
        else:
            load_dumpfile(file=loaded, engine=engine)
        finally:
            if loaded is not None:
                loaded.unlink(missing_ok=True)

    # Rollback if integrity check fails
    if not verify_db(engine, metadata):
        logger.error(
            "Database integrity compromised while loading backup, restoring from "
            "stash..."
        )
        rename_file(stashed, DB_FILE.name)
