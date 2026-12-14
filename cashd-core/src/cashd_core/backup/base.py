import logging
import sqlite3
from datetime import datetime
from pathlib import Path
from shutil import copyfile
from tempfile import mkdtemp

from cashd_core.conf import BackupPlaces, ConfigRepo, DBSize
from cashd_core.const import CASHD_FILES_DIR, CONFIG_DIR, DATA_DIR, LOG_DIR

from .exc import InvalidBackupPlaceError, NotImplementedDumpfileCreationError

CONFIG_FILE = CONFIG_DIR / "backup.ini"
LOG_FILE = LOG_DIR / "backup.log"
DB_FILE = DATA_DIR / "database.db"
BACKUP_PATH = CASHD_FILES_DIR / "data" / "backup"

for dirpath in [CASHD_FILES_DIR, CONFIG_DIR, LOG_DIR, BACKUP_PATH]:
    Path(dirpath).mkdir(parents=True, exist_ok=True)


logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)
logger.propagate = False

log_fmt = logging.Formatter("%(asctime)s :: %(levelname)s %(message)s")
log_handler = logging.FileHandler(LOG_FILE)
log_handler.setLevel(logging.DEBUG)
log_handler.setFormatter(log_fmt)

logger.addHandler(log_handler)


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
