import sqlite3
from pathlib import Path
from shutil import rmtree
from tempfile import mkdtemp

from sqlalchemy import Engine

from cashd_core.conf import BackupPlaces, ConfigRepo, DBSize
from cashd_core.const import CASHD_FILES_DIR, CONFIG_DIR, DATA_DIR, LOG_DIR

from .exc import NotImplementedDumpfileCreationError
from .io import copy_file, logger, read_file_size

CONFIG_FILE = CONFIG_DIR / "backup.ini"
DB_FILE = DATA_DIR / "database.db"
BACKUP_PATH = CASHD_FILES_DIR / "data" / "backup"

for dirpath in [CASHD_FILES_DIR, CONFIG_DIR, BACKUP_PATH]:
    Path(dirpath).mkdir(parents=True, exist_ok=True)


def backup_sqlite(engine: Engine) -> Path:
    """Safely create a backup file of a sqlite database in a temporary directory.

    :param url: The url to connect to the database.

    :returns: A Path object pointing to the backup dump file.
    """
    dst_path = Path(mkdtemp()) / "backup.db"
    try:
        with engine.connect() as conn:
            src = conn.connection.driver_connection  # sqlite3.Connection
            dst = sqlite3.connect(dst_path)
            try:
                with dst:
                    src.backup(dst)
            finally:
                dst.close()
    except BaseException:
        rmtree(dst_path.parent, ignore_errors=True)
        raise
    return dst_path


def backup_database(engine: Engine) -> Path:
    """Safely create a backup file of a database in a temporary directory.

    :param engine: `sqlalchemy.Engine` object.

    :returns: A Path object pointing to the backup dump file.

    :raises: NotImplementedError if not implemented for the database url provided.
    """
    if "sqlite" in engine.url.drivername:
        return backup_sqlite(engine)
    msg = f"Unable to backup databases of {engine.url=}"
    logger.error(msg)
    raise NotImplementedDumpfileCreationError(msg)

def create(
    engine: Engine,
    force: bool = False,
    cfg: ConfigRepo | None = None,
) -> list[str]:
    """Creates a dumpfile of the database's current state, and copies it into the
    'backup_places' listed in `backup.ini`.

    :param engine: `sqlalchemy.Engine` object.
    :param force: `False`: perform backup only file size increased compared to what is
      in `cfg[db_size]`. `True`: Run backup anyway.
    :param cfg: Settings handler that will be used to read the database file's size.

    :returns: A list of places that failed to receive a backup.
    """
    erroed = []
    if cfg is None:
        cfg = ConfigRepo(CONFIG_DIR, LOG_DIR)
    dumpfile = backup_database(engine)
    backup_places = [i for i in [BACKUP_PATH] + cfg.get(BackupPlaces) if i != ""]

    current_size = read_file_size(dumpfile)
    previous_size = cfg.get(DBSize)
    if not force and (current_size <= previous_size):
        return erroed

    try:
        for place in backup_places:
            try:
                copy_file(dumpfile, place, prefix=f"backup_{engine.url.drivername}")
            except (NotADirectoryError, FileNotFoundError):
                erroed.append(place)
        cfg.set(DBSize, current_size)
        return erroed
    finally:
        dumpfile.unlink(missing_ok=True)
        dumpfile.parent.rmdir()
        if erroed:
           logger.error(f"Failed to perform backup to some destinations: {erroed}")
