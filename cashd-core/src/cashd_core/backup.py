import configparser
import logging
import sqlite3
from datetime import datetime
from pathlib import Path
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


def copy_file(current: str | Path, target: str | Path, _raise: bool = False):
    """Copies a file to `target` with name `backup_<timestamp>.db`.

    :param current: Full path to the file to be copied.
    :param target: Directory where the file will be copied into.
    :param _raise: Boolean indicating if errors should also be raised, if `False`,
      errors will only be silently logged to a log file.

    :raises NotADirectoryError: If `target` is not a valid directory and `_raise=True`.
    :raises FileNotFoundError: If `current` is not a valid file and `_raise=True`.
    """
    logger.debug("function call: copy_file")
    if not Path(target).exists():
        err_msg = f"'{target}' does not exist."
        logger.error(err_msg)
        if _raise:
            raise NotADirectoryError(err_msg)
    now = datetime.now().strftime("%Y-%m-%d_%H-%M-%S_%f")
    try:
        filename = f"backup_{now}.db"
        Path(current).copy(Path(target, filename))
        logger.info(f"Copia de {current!r} criada em {target!r}")
    except FileNotFoundError:
        logger.exception(f"Erro realizando copia para {target!r}.")
        if _raise:
            raise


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
        Path(current).copy(path_to_new)
    except Exception:
        logger.exception(f"Erro copiando {current}")
        if _raise:
            raise


def file_is_empty(file: str | Path) -> bool:
    path = Path(file)
    return path.is_file() and path.stat().st_size == 0


def check_sqlite(file: str, _raise: bool = False) -> bool | None:
    """Checks if `file` represents a sqlite database. All unexpected errors are only
    logged to `backup.log`, but can also be raised if  `_raise=True`.

    :param file: Path to the file to be checked.
    :param _raise: Boolean indicating if errors should also be raised, if false, errors
      will only be silently logged to a log file.

    :returns: A boolean value indicating if `file` is a SQLite database, or None if an
      unexpected error is catched.

    :raises FileNotFoundError: If `_raise==True` and `file` is does not exist.
    """
    logger.debug("function call: check_sqlite")
    if not Path(file).exists():
        msg = f"{file=} does not exist."
        logger.error(msg)
        if _raise:
            raise FileNotFoundError(msg)

    if file_is_empty(file):
        if _raise:
            raise OSError("File is empty.")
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
        logger.debug(f"Check if '{file}' is a SQLite3 DB returned {val}")
        return val
    except sqlite3.DatabaseError as err:
        logger.debug(
            f"Check if '{file}' is a SQLite3 DB returned False: [Err no. "
            f"{err.sqlite_errorcode}] {err.sqlite_errorname}"
        )
        return False
    except Exception as err:
        logger.critical(
            f"Unexpected error checking if '{file}' is SQLite3 DB: {err}",
            exc_info=True,
        )
        if _raise:
            raise
    finally:
        con.close()


def read_db_size(file_path: str | Path = DB_FILE) -> int:
    """Gives the size (kilobytes) of the provided file, 0 (zero) if it doesn't exist."""
    logger.debug("function call: read_db_size")
    try:
        return Path(file_path).stat().st_size
    except Exception:
        logger.exception("Erro lendo tamanho do arquivo.")
        return 0


def read_last_recorded_size(config_file: str | Path = CONFIG_FILE):
    """Reads last recorded DB file size from config file."""
    logger.debug("function call: read_last_recorded_size")
    config = configparser.ConfigParser()
    config.read(config_file)
    if "file_sizes" in config:
        return config["file_sizes"].getint("dbsize", fallback=None)
    return 0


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

    now = datetime.now()
    stashfilename = f"stashed{now}.db".replace(":", "-")

    if file == str(DB_FILE):
        # Just create stash file if user loaded current DB
        DB_FILE.copy(DB_DIR / stashfilename)
        return

    rename_file(DB_FILE.name, stashfilename, _raise=_raise)
    copy_file(current=file, target=DB_DIR, _raise=_raise)
    rename_file(DB_DIR / Path(file).name, DB_FILE.name, _raise=_raise)


def run(
    force: bool = False, cfg: ConfigRepo | None = None, _raise: bool = False
) -> None:
    """Copies the database file to the local backup folder and to the folders listed in
    the 'backup_places' option in `backup.ini`.

    :param force: `False`: perform backup only file size increased compared to what is
      in `settings[db_size]`. `True`: Run backup anyway.
    :param filepath: Path to the backup target.
    :param settings: Settings handler that will be used to read the database file's size.
    :param _raise: All unexpected errors are only logged to `backup.log`, but can also be
      raised if `_raise=True`.
    """
    if cfg is None:
        cfg = ConfigRepo(CONFIG_DIR, LOG_DIR)

    backup_places = cfg.get(BackupPlaces)
    error_was_raised = False

    current_size = read_db_size()
    previous_size = cfg.get(DBSize)

    if not force and (current_size <= previous_size):
        return
    cfg.set(DBSize, current_size)

    try:
        backup_places = [i for i in [BACKUP_PATH] + backup_places if i != ""]
        for place in backup_places:
            try:
                copy_file(DB_FILE, place, _raise=_raise)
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
