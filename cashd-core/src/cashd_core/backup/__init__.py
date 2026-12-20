from collections.abc import Callable
from pathlib import Path

from sqlalchemy import Engine, MetaData

from cashd_core.conf import ConfigRepo

from .base import BackupProtocol
from .create import create as create
from .exc import UnsupportedDatabaseError
from .io import logger
from .restore import load as load
from .sqlite import BackupSQLite

_IMPLEMENTATIONS: dict[str, Callable[..., BackupProtocol]] = {
    BackupSQLite.dialect: BackupSQLite,
}


def get_backup(
    engine: Engine,
    cfg: ConfigRepo,
    *,
    backup_dir: str | Path,
    metadata: MetaData,
    stash_dir: str | Path | None = None,
    timeout: float = 5.0,
) -> BackupProtocol:
    """Returns the backup implementation that matches `engine`'s database.

    :raises UnsupportedDatabaseError: If there is none.
    """
    name = engine.dialect.name
    try:
        factory = _IMPLEMENTATIONS[name]
    except KeyError:
        msg = f"No backup implementation for {name!r} databases."
        logger.error(msg)
        raise UnsupportedDatabaseError(msg) from None
    return factory(
        engine,
        cfg,
        backup_dir=backup_dir,
        metadata=metadata,
        stash_dir=stash_dir,
        timeout=timeout,
    )
