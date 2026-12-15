import sqlite3
from enum import IntEnum
from pathlib import Path

from .create import DATA_DIR, DB_FILE, copy_file, file_is_empty, logger, rename_file
from .exc import InvalidDumpFileError, UnidentifiedDumpFileError


class DumpType(IntEnum):
    NOT_IDENTIFIED = 0
    SQLITE3 = 1


def check_dumpfile(file: str | Path) -> DumpType:
    """Checks if `file` is a possible database dumpfile.

    :param file: Full path to dumpfile.
    :raises FileNotFoundError: If `file` is invalid or does not exist.
    """
    path = Path(file)
    if file_is_empty(file):
        msg = f"An empty file is not a valid dumpfile: {file}."
        logger.error(msg)
        raise InvalidDumpFileError(msg)

    try:
        with open(path, "rb") as f:
            if f.read(16) == b"SQLite format 3\x00":
                dump_type = DumpType.SQLITE3
            else:
                dump_type = DumpType.NOT_IDENTIFIED
            logger.debug(f"Verified {file=} of {dump_type.name=}")
            return dump_type

    except (FileNotFoundError, IsADirectoryError) as err:
        raise FileNotFoundError(f"{path} does not exist or is not a file.") from err


def verify_sqlite(url: str) -> bool:
    """Checks if `file` represents a sqlite database. Expects `url` formatted as:
    `"sqlite:///<full/path/to/file.db>"`

    :param file: Path to the file to be checked.

    :returns: A boolean value telling if `file` is a SQLite database.

    :raises FileNotFoundError: If `file` does not exist.
    """
    file = url.lower().replace("sqlite:///", "")
    try:
        con = sqlite3.connect(file)
    except sqlite3.OperationalError as err:
        logger.debug(
            f"Check if '{file}' is a SQLite3 DB returned False: "
            f"[Err no. {err.sqlite_errorcode}] {err.sqlite_errorname}"
        )
        return False

    cursor = con.cursor()
    try:
        _ = cursor.execute("PRAGMA schema_version;").fetchone()[0]
        logger.debug(f"Checking {file!r} as SQLite3 returned a 'schema_version' number")
        return True
    except sqlite3.DatabaseError as err:
        logger.debug(
            f"Checking {file!r} as SQLite3 did not return a 'schema_version' number: "
            f"[Err no. {err.sqlite_errorcode}] {err.sqlite_errorname}"
        )
        return False
    except Exception:
        logger.exception(f"Unexpected error checking if {file!r} is SQLite3 database.")
        raise
    finally:
        con.close()


def verify_integrity(url: str, dump_type: DumpType) -> bool:
    """Checks if the database can be used for Cashd transactions. Should only be used
    internally.

    :param url: Url to connect to the database.
    :param dump_type: Identified type of database.

    :raises UnidentifiedDumpFileError: If the database is not identified.
    """
    if dump_type == DumpType.NOT_IDENTIFIED:
        raise UnidentifiedDumpFileError("Cannot verify integrity of unidentified databases.")
    elif dump_type == DumpType.SQLITE3:
        return verify_sqlite(url)


def load(file: str, local_url: str) -> None:
    """If `file` is a valid SQLite database, loads it as the current database in Cashd.
    If a database is already present, it will be renamed to a unique name and will be
    kept in the directory.

    :param file: Full path to the dumpfile to be loaded to the database.

    :raises InvalidDumpFileError: If the file cannot be loaded.
    :raises OSError: If unable to create stash file before loading.
    """
    logger.debug("function call: load")
    if str(file) == str(DB_FILE):
        return # Just create stash file if user loaded current DB

    # Load after checking
    dump_type = check_dumpfile(file)
    stashed = copy_file(DB_FILE, DATA_DIR, prefix="stashed")
    if stashed is None:
        logger.error(
            f"Could not load a database file safely, {stashed!r} stash file could not "
            "be created."
        )
        raise OSError("Unable to create stash file before loading.")

    # Load and verify
    loaded = copy_file(current=file, target=DATA_DIR, prefix="loaded")
    verify_integrity(local_url, dump_type)

    # Rollback if verification fails
    if loaded is not None:
        rename_file(loaded, DB_FILE.name)
    else:
        rename_file(stashed, DB_FILE.name)
