import configparser
import logging
import shutil
import sqlite3
from datetime import datetime
from os import makedirs, path, rename
from pathlib import Path
from sys import platform

from cashd_core.prefs import BackupPrefsHandler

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

CONFIG_FILE = Path(CONFIG_PATH, "backup.ini")
LOG_FILE = path.join(LOG_PATH, "backup.log")
DB_DIR = Path(CASHD_FILES_PATH, "data")
DB_FILE = Path(DB_DIR, "database.db")
BACKUP_PATH = path.join(CASHD_FILES_PATH, "data", "backup")

for dirpath in [CASHD_FILES_PATH, CONFIG_PATH, LOG_PATH, BACKUP_PATH]:
    makedirs(dirpath, exist_ok=True)

settings = BackupPrefsHandler()

logger = logging.getLogger("cashd.backup")
logger.setLevel(logging.DEBUG)
logger.propagate = False

log_fmt = logging.Formatter("%(asctime)s :: %(levelname)s %(message)s")
log_handler = logging.FileHandler(LOG_FILE)
log_handler.setLevel(logging.DEBUG)
log_handler.setFormatter(log_fmt)

logger.addHandler(log_handler)


####################
# UTILS
####################


class BackupPlacesSource:
    def __init__(self):
        """Mimics `cashd_core.data._DataSource` behavior providing interaction to the
        list of backup places.
        """

    @property
    def current_data(self) -> list[str]:
        return settings.read_backup_places()


def copy_file(source_path: str | Path, target_dir: str | Path, _raise: bool = False):
    """Copies a file to `target_dir`.

    :param source_path: Full path to the file to be copied.
    :param target_dir: Directory where the file will be copied into.
    :param _raise: Boolean indicating if errors should also be raised, if false, errors
      will only be silently logged to a log file.

    :raises NotADirectoryError: If `target_dir` is not a valid directory and `_raise=True`.
    :raises FileNotFoundError: If `source_path` is not a valid file and `_raise=True`.
    """
    logger.debug("function call: copy_file")
    if not path.exists(target_dir):
        err_msg = f"'{target_dir}' does not exist."
        logger.error(err_msg)
        if _raise:
            raise NotADirectoryError(err_msg)
    now = datetime.now().strftime("%Y-%m-%d_%H-%M-%S_%f")
    try:
        filename = f"backup_{now}.db"
        shutil.copyfile(source_path, path.join(target_dir, filename))
        logger.info(f"Copia de '{source_path}' criada em '{target_dir}'")
    except FileNotFoundError:
        logger.exception("Erro realizando copia.")
        if _raise:
            raise


def rename_on_db_folder(current: str, new: str, _raise: bool = False):
    """Renames a file in the same folder where `DB_FILE` is located. If the renaming
    operation fails because the file is in use, it makes a copy with the new name instead
    of renaming.

    :param current: Current name of the file.
    :param new: Name that the file will be renamed into.
    :param _raise: Boolean indicating if errors should also be raised, if false, errors
      will only be silently logged to a log file.

    :raises: The last error received if both operations fail and `_raise=True`.
    """
    logger.debug("function call: rename_on_db_folder")
    current, new = str(current), str(new)

    db_folder = path.split(DB_FILE)[0]
    path_to_current = path.join(db_folder, current)
    path_to_new = path.join(db_folder, new)

    try:
        rename(path_to_current, path_to_new)
        logger.info(f"{path_to_current} renomeado como {path_to_new}")
    except OSError:
        shutil.copy(path_to_current, path_to_new)
    except Exception:
        logger.exception(f"Erro renomeando {path_to_current}")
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
    if not path.exists(file):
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
        return path.getsize(file_path)
    except Exception:
        logger.exception("Erro lendo tamanho do arquivo")
        return 0


####################
# LEITURAS
####################


def read_last_recorded_size(config_file: str | Path = CONFIG_FILE):
    """Reads last recorded DB file size from config file."""
    logger.debug("function call: read_last_recorded_size")
    config = configparser.ConfigParser()
    config.read(config_file)
    if "file_sizes" in config:
        return config["file_sizes"].getint("dbsize", fallback=None)
    return 0


####################
# ESCRITAS
####################


def write_current_size(
    current_size: int | None = read_db_size(), settings: BackupPrefsHandler = settings
) -> None:
    """Writes current database size to `backup.ini`."""
    logger.debug("function call: write_current_size")
    settings.write_dbsize(current_size)


def write_add_backup_place(path: str, settings: BackupPrefsHandler = settings) -> None:
    """Includes the input `path` in the 'backup_places' option in `backup.ini`."""
    logger.debug("function call: write_add_backup_place")
    settings.add_backup_place(path)


def write_rm_backup_place(idx: int, settings: BackupPrefsHandler = settings) -> None:
    """Removes the `idx`-th item from the 'backup_places' list in `backup.ini`."""
    logger.debug("function call: write_rm_backup_place")
    settings.rm_backup_place(idx)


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
        shutil.copy(DB_FILE, DB_DIR / stashfilename)
        return

    rename_on_db_folder(DB_FILE.name, stashfilename)
    copy_file(source_path=file, target_dir=str(DB_DIR), _raise=_raise)
    filename = path.split(file)[1]
    rename_on_db_folder(current=filename, new=DB_FILE.name)


def run(
    force: bool = False,
    filepath: str | Path = DB_FILE,
    settings: BackupPrefsHandler = settings,
    _raise: bool = False,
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
    backup_places: list = settings.read_backup_places()
    error_was_raised = False

    current_size = read_db_size()
    previous_size = settings.read_dbsize()

    if not force and (current_size <= previous_size):
        return
    settings.write_dbsize(current_size)

    try:
        backup_places = [i for i in [BACKUP_PATH] + backup_places if i != ""]
        for place in backup_places:
            try:
                copy_file(filepath, place, _raise=_raise)
            except Exception:
                logger.exception(f"Nao foi possivel salvar em {place!r}")
                if _raise:
                    error_was_raised = True
    except Exception:
        logger.exception("Erro inesperado durante o backup")
    finally:
        if error_was_raised:
            raise NotADirectoryError(
                f"Erro em alguma etapa do backup, verifique o log: {LOG_FILE}"
            )
