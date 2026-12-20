from collections.abc import Callable
from pathlib import Path

from sqlalchemy import Engine, MetaData

from cashd_core.conf import ConfigRepo
from cashd_core.log import FileLog

from .base import BackupProtocol
from .exc import UnsupportedDatabaseError
from .sqlite import BackupSQLite

_IMPLEMENTATIONS: dict[str, Callable[..., BackupProtocol]] = {
    BackupSQLite.dialect: BackupSQLite,
}


def get_backup(
    engine: Engine,
    cfg: ConfigRepo,
    *,
    metadata: MetaData,
    backup_dir: str | Path,
    log_dir: str | Path,
    stash_dir: str | Path | None = None,
    timeout: float = 5.0,
) -> BackupProtocol:
    """Returns the backup implementation that matches `engine`'s database.

    :raises UnsupportedDatabaseError: If there is none.
    """
    backup_dir, log_dir = Path(backup_dir), Path(log_dir)
    name = engine.dialect.name
    logger = FileLog(log_dir / "backup.log")
    try:
        factory = _IMPLEMENTATIONS[name]
    except KeyError:
        msg = f"No backup implementation for {name!r} databases."
        logger.error(msg)
        raise UnsupportedDatabaseError(msg) from None
    return factory(
        engine,
        cfg,
        metadata=metadata,
        backup_dir=backup_dir,
        log_dir=log_dir,
        stash_dir=stash_dir,
        timeout=timeout,
    )

