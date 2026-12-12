import logging
import sqlite3
from datetime import datetime
from pathlib import Path
from shutil import copyfile
from sys import platform
from tempfile import mkdtemp

from cashd_core.conf import BackupPlaces, ConfigRepo, DBSize
from src.cashd_core.const import CONFIG_DIR, LOG_DIR

####################
# GLOBAL VARS
####################

if platform == "win32":
    CASHD_FILES_PATH = Path.home().joinpath("AppData", "Local", "Cashd")
    CONFIG_PATH = Path(CASHD_FILES_PATH, "configs")
    LOG_PATH = Path(CASHD_FILES_PATH, "logs")
else:
    CASHD_FILES_PATH = Path.home().joinpath(".local", "share", "Cashd")
    CONFIG_PATH = Path.home().joinpath(".config", "Cashd")
    LOG_PATH = Path.home().joinpath(".local", "state", "Cashd", "logs")

CONFIG_FILE = CONFIG_PATH / "backup.ini"
LOG_FILE = LOG_PATH / "backup.log"
DB_DIR = CASHD_FILES_PATH / "data"
DB_FILE = DB_DIR / "database.db"
BACKUP_PATH = CASHD_FILES_PATH / "data" / "backup"

for dirpath in [CASHD_FILES_PATH, CONFIG_PATH, LOG_PATH, BACKUP_PATH]:
    Path(dirpath).mkdir(parents=True, exist_ok=True)


logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)
logger.propagate = False

log_fmt = logging.Formatter("%(asctime)s :: %(levelname)s %(message)s")
log_handler = logging.FileHandler(LOG_FILE)
log_handler.setLevel(logging.DEBUG)
log_handler.setFormatter(log_fmt)

logger.addHandler(log_handler)


class NotImplementedDumpfileCreationError(NotImplementedError):
    """Raised when a dumpfile cannot be created due to a lack of implementation
    coverage.
    """


class InvalidBackupPlaceError(NotADirectoryError):
    """Raised after failing to perform backup to at least one of the backup places."""


class InvalidDumpFileError(FileNotFoundError):
    """Raised when a tryng to load an invalid database backup file."""


def copy_file(
    current: str | Path,
    target: str | Path,
    prefix: str,
) -> Path:
    """Copies a file to `target` with name `<prefix>_<timestamp>.db`.

    :param current: Full path to the file to be copied.
    :param target: Directory where the file will be copied into.
    :param prefix: First part of the file name.

    :returns: `Path` to new file if the operation was successful, or `None` otherwise.

    :raises NotADirectoryError: If `_raise is True` and `target` is not a valid dir.
    :raises FileNotFoundError: If `_raise is True` and `current` is not a valid file.
    """
    logger.debug("function call: copy_file")
    if not Path(target).exists():
        err_msg = f"{target!r} does not exist."
        logger.error(err_msg)
        raise NotADirectoryError(err_msg)
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S_%f")
    new = Path(target).resolve() / f"{prefix}_{timestamp}.db"
    try:
        copyfile(current, new)
    except FileNotFoundError:
        logger.exception(f"Erro realizando copia para {target!r}.")
        raise
    else:
        logger.info(f"Copia de {current!r} criada em {target!r}")
        return new


def rename_file(current: str | Path, new: str):
    """Renames a file in the specified directory. If the renaming operation fails
    because the file is in use, it makes a copy with the new name instead.

    :param current: Full path to current file.
    :param new: New name of the file, expects extension included.

    :raises OSError: Or any of it's variants if copying the file fails.
    """
    logger.debug("function call: rename_on_db_folder")
    directory = Path(current).resolve().parent
    path_to_new = Path(directory, new)

    try:
        Path(current).rename(path_to_new)
        logger.info(f"{current!r} renomeado com novo nome {new!r}")
    except OSError:
        copyfile(current, path_to_new)
    except Exception:
        logger.exception(f"Erro copiando {current!r}")
        raise


def check_sqlite(file: str) -> bool:
    """Checks if `file` represents a sqlite database.

    :param file: Path to the file to be checked.

    :returns: A boolean value telling if `file` is a SQLite database, or None if unsure.

    :raises FileNotFoundError: If `file` is does not exist.
    """
    logger.debug("function call: check_sqlite")
    if not Path(file).exists():
        msg = f"{file=} does not exist."
        logger.error(msg)
        raise FileNotFoundError(msg)

    if file_is_empty(file):
        return False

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
        res = cursor.execute("PRAGMA schema_version;").fetchone()[0]
        val = type(res) is int
        logger.debug(f"Check if {file!r} is a SQLite3 DB returned {val}")
        return val
    except sqlite3.DatabaseError as err:
        logger.debug(
            f"Check if {file!r} is a SQLite3 DB returned False: [Err no. "
            f"{err.sqlite_errorcode}] {err.sqlite_errorname}"
        )
        return False
    except Exception:
        logger.exception(f"Unexpected error checking if {file!r} is SQLite3 database.")
        raise
    finally:
        con.close()


def read_file_size(file_path: str | Path = DB_FILE) -> int:
    """Gives the size (kilobytes) of the provided file, 0 (zero) if it doesn't exist."""
    logger.debug("function call: read_db_size")
    path = Path(file_path)
    try:
        return path.is_file() and path.stat().st_size
    except Exception:
        logger.exception("Error reading file size.")
        return 0


def file_is_empty(file: str | Path) -> bool:
    return read_file_size == 0


def load(file: str) -> None:
    """If `file` is a valid SQLite database, loads it as the current database in Cashd.
    If a database is already present, it will be renamed to a unique name and will be
    kept in the directory.

    :param file: Full path to the file that be loaded as the new database.

    :raises InvalidDumpFileError: If the file cannot be loaded.
    :raises OSError: If unable to create stash file before loading.
    """
    logger.debug("function call: load")
    if str(file) == str(DB_FILE):
        return # Just create stash file if user loaded current DB

    if not check_sqlite(file) or file_is_empty(file):
        if file_is_empty(file):
            msg = f"Cannot load empty file: {file!r}."
        else:
            msg = f"Cannot load non-SQLite file: {file!r}."
        logger.error(msg)
        raise InvalidDumpFileError(msg)

    stashed = copy_file(DB_FILE, DB_DIR, prefix="stashed")
    if stashed is None:
        logger.error(
            f"Could not load a database file safely, {stashed!r} stash file could not "
            "be created."
        )
        raise OSError("Unable to create stash file before loading.")

    loaded = copy_file(current=file, target=DB_DIR, prefix="loaded")
    if loaded is not None:
        rename_file(loaded, DB_FILE.name)
    else:
        rename_file(stashed, DB_FILE.name)


def backup_sqlite(url: str) -> Path:
    """Safely create a backup file of a sqlite database in a temporary repository.

    :param url: The url to connect to the database.

    :returns: A Path object pointing to the backup dump file.
    """
    src_path = url.replace("sqlite:///", "") or ":memory:"
    dst_path = Path(mkdtemp()) / "backup.db"
    src = sqlite3.connect(src_path)
    dst = sqlite3.connect(dst_path)
    with dst:
        src.backup(dst)
    dst.close()
    src.close()
    return dst_path


def backup_database(url: str) -> Path:
    """Safely create a backup file of a database in a temporary repository.

    :param url: The url to connect to the database.

    :raises: NotImplementedError if not implemented for the database url provided.

    :returns: A Path object pointing to the backup dump file.
    """
    if url.lower().startswith("sqlite"):
        return backup_sqlite(url)
    msg = f"Unable to backup databases of {url=}"
    logger.error(msg)
    raise NotImplementedDumpfileCreationError(msg)

def run(
    url: str,
    force: bool = False,
    cfg: ConfigRepo | None = None,
) -> list[str]:
    """Copies the database file to the local backup folder and to the folders listed in
    the 'backup_places' option in `backup.ini`.

    :param file: Full path to the file th
    :param force: `False`: perform backup only file size increased compared to what is
      in `cfg[db_size]`. `True`: Run backup anyway.
    :param filepath: Path to the backup target.
    :param settings: Settings handler that will be used to read the database file's size.

    :raises InvalidBackupPlaceError: If at least one of the backups fails.

    :returns: A list of places that failed to receive a backup.
    """
    erroed = []
    if cfg is None:
        cfg = ConfigRepo(CONFIG_DIR, LOG_DIR)
    dumpfile = backup_database(url)
    backup_places = [i for i in [BACKUP_PATH] + cfg.get(BackupPlaces) if i != ""]

    current_size = read_file_size(dumpfile)
    previous_size = cfg.get(DBSize)
    if not force and (current_size <= previous_size):
        return erroed
    cfg.set(DBSize, current_size)

    try:
        for place in backup_places:
            try:
                copy_file(dumpfile, place, prefix="backup")
            except Exception:
                logger.exception(f"Não foi possivel salvar em {place!r}")
                erroed.append(place)
        return erroed
    finally:
        dumpfile.unlink(missing_ok=True)
        dumpfile.parent.rmdir()
        if erroed:
            msg = f"Failed to perform backup to some destinations: {erroed}"
            raise InvalidBackupPlaceError(msg)
