import logging
from datetime import datetime
from pathlib import Path
from shutil import copyfile

from cashd_core.const import LOG_DIR

LOG_FILE = LOG_DIR / "backup.log"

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


def read_file_size(file_path: str | Path) -> int:
    """Gives the size (kilobytes) of the provided file, 0 (zero) if it doesn't exist."""
    logger.debug("function call: read_db_size")
    path = Path(file_path)
    try:
        return path.is_file() and path.stat().st_size
    except Exception:
        logger.exception("Error reading file size.")
        return 0


def file_is_empty(file_path: str | Path) -> bool:
    return read_file_size(file_path) == 0
