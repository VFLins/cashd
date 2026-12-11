import logging
import sqlite3
from datetime import datetime
from pathlib import Path
from shutil import copyfile
from sys import platform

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


def copy_file(
    current: str | Path,
    target: str | Path,
    prefix: str,
    _raise: bool = False,
) -> Path | None:
    """Copies a file to `target` with name `<prefix>_<timestamp>.db`.

    :param current: Full path to the file to be copied.
    :param target: Directory where the file will be copied into.
    :param prefix: First part of the file name.
    :param _raise: Boolean indicating if errors should also be raised, if `False`,
      errors will only be silently logged to a log file.

    :returns: `Path` to new file if the operation was successful, or `None` otherwise.

    :raises NotADirectoryError: If `_raise is True` and `target` is not a valid dir.
    :raises FileNotFoundError: If `_raise is True` and `current` is not a valid file.
    """
    logger.debug("function call: copy_file")
    if not Path(target).exists():
        err_msg = f"'{target}' does not exist."
        logger.error(err_msg)
        if _raise:
            raise NotADirectoryError(err_msg)
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S_%f")
    new = Path(target).resolve() / f"{prefix}_{timestamp}.db"
    try:
        copyfile(current, new)
    except FileNotFoundError:
        logger.exception(f"Erro realizando copia para {target!r}.")
        if _raise:
            raise
        return None
    else:
        logger.info(f"Copia de {current!r} criada em {target!r}")
        return new


def rename_file(current: str | Path, new: str, _raise: bool = False):
    """Renames a file in the specified directory. If the renaming operation fails
    because the file is in use, it makes a copy with the new name instead.

    :param current: Full path to current file.
    :param new: New name of the file, expects extension included.
    :param _raise: Boolean indicating if errors should also be raised, if false, errors
      will only be silently logged to a log file.

    :raises: The last error received if both operations fail and `_raise=True`.
    """
    logger.debug("function call: rename_on_db_folder")
    directory = Path(current).resolve().parent
    path_to_new = Path(directory, new)

    try:
        Path(current).rename(path_to_new)
        logger.info(f"{current} renomeado com novo nome {new}")
    except OSError:
        copyfile(current, path_to_new)
    except Exception:
        logger.exception(f"Erro copiando {current}")
        if _raise:
            raise


def check_sqlite(file: str, _raise: bool = False) -> bool | None:
    """Checks if `file` represents a sqlite database. All unexpected errors are only
    logged to `backup.log`, but can also be raised if  `_raise=True`.

    :param file: Path to the file to be checked.
    :param _raise: Boolean indicating if errors should also be raised, if false, errors
      will only be silently logged to a log file.

    :returns: A boolean value telling if `file` is a SQLite database, or None if unsure.

    :raises FileNotFoundError: If `_raise is True` and `file` is does not exist.
    """
    logger.debug("function call: check_sqlite")
    if not Path(file).exists():
        msg = f"{file=} does not exist."
        logger.error(msg)
        if _raise:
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
        if _raise:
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


def load(file: str, _raise: bool = False) -> None:
    """If `file` is a valid SQLite database, loads it as the current database in Cashd.
    If a database is already present, it will be renamed to a unique name and will be
    kept in the directory.

    :param file: Full path to the file that be loaded as the new database.
    :param _raise: All unexpected errors are only logged to `backup.log`, but can also
      be raised if `_raise=True`.

    :raises OSError: If the file cannot be loaded.
    """
    logger.debug("function call: load")

    if not check_sqlite(file):
        msg = f"Cannot load non-SQLite file: '{file}'."
        logger.error(msg)
        if _raise:
            raise OSError(msg)
        return

    if file_is_empty(DB_FILE):
        msg = f"Cannot load empty file: '{file}'."
        logger.error(msg)
        if _raise:
            raise OSError(msg)
        return

    stashed = copy_file(DB_FILE, DB_DIR, prefix="stashed", _raise=_raise)
    if stashed is None:
        logger.error(
            f"Could not load a database file safely, {stashed!r} stash file could not "
            "be created."
        )
        if _raise:
            raise OSError("Unable to create stash file before loading.")
    if str(file) == str(DB_FILE):
        return # Just create stash file if user loaded current DB

    loaded = copy_file(current=file, target=DB_DIR, prefix="loaded", _raise=_raise)
    if loaded is not None:
        rename_file(loaded, DB_FILE.name, _raise=_raise)
    else:
        rename_file(stashed, DB_FILE.name, _raise=_raise)  # pyright: ignore[reportArgumentType]



def run(
    file: str | Path,
    force: bool = False,
    cfg: ConfigRepo | None = None,
    _raise: bool = False,
) -> None:
    """Copies the database file to the local backup folder and to the folders listed in
    the 'backup_places' option in `backup.ini`.

    :param file: Full path to the file th
    :param force: `False`: perform backup only file size increased compared to what is
      in `settings[db_size]`. `True`: Run backup anyway.
    :param filepath: Path to the backup target.
    :param settings: Settings handler that will be used to read the database file's size.
    :param _raise: All unexpected errors are only logged to `backup.log`, but can also be
      raised if `_raise=True`.

    :raises NotADirectoryError: If `_raise is True` and failed to copy the file to at
      least one of the backup places.
    """
    if cfg is None:
        cfg = ConfigRepo(CONFIG_DIR, LOG_DIR)

    backup_places = cfg.get(BackupPlaces)
    error_was_raised = False

    current_size = read_file_size(file)
    previous_size = cfg.get(DBSize)

    if not force and (current_size <= previous_size):
        return
    cfg.set(DBSize, current_size)

    try:
        backup_places = [i for i in [BACKUP_PATH] + backup_places if i != ""]
        for place in backup_places:
            try:
                copy_file(file, place, prefix="backup", _raise=_raise)
            except Exception:
                logger.exception(f"Nao foi possivel salvar em {place!r}")
                if _raise:
                    error_was_raised = True
    except Exception:
        logger.exception("Erro inesperado durante o backup.")
    finally:
        if error_was_raised:
            raise NotADirectoryError(
                f"Erro em alguma etapa do backup, verifique o log: {LOG_FILE}"
            )
