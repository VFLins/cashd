import sqlite3
from pathlib import Path
from tempfile import mkdtemp
from sqlalchemy import Engine

from cashd_core.conf import BackupPlaces, ConfigRepo, DBSize
from cashd_core.const import CASHD_FILES_DIR, CONFIG_DIR, DATA_DIR

from .exc import InvalidBackupPlaceError, NotImplementedDumpfileCreationError
from .io import logger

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
    src_path = str(engine.url)
    dst_path = Path(mkdtemp()) / "backup.db"
    src = sqlite3.connect(src_path)
    dst = sqlite3.connect(dst_path)
    with dst:
        src.backup(dst)
    dst.close()
    src.close()
    return dst_path


def backup_database(engine: Engine) -> Path:
    """Safely create a backup file of a database in a temporary repository.

    :param url: The url to connect to the database.

    :raises: NotImplementedError if not implemented for the database url provided.

    :returns: A Path object pointing to the backup dump file.
    """
    if engine.url.drivername == "sqlite":
        return backup_sqlite(engine)
    msg = f"Unable to backup databases of {engine.url=}"
    logger.error(msg)
    raise NotImplementedDumpfileCreationError(msg)

def create(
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
