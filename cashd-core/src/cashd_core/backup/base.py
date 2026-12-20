import logging
from collections.abc import Generator
from contextlib import contextmanager
from datetime import datetime
from enum import StrEnum, auto
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from typing import ClassVar, Protocol, runtime_checkable

from sqlalchemy import Engine, MetaData

from cashd_core.conf import ConfigRepo
from cashd_core.log import FileLog

from .exc import InvalidDumpFileError, UnsupportedDatabaseError

logger = logging.getLogger(__name__)


class DumpType(StrEnum):
    UNKNOWN = auto()
    SQLITE = auto()
    SQLITE_SQL = auto()
    MYSQL = auto()
    POSTGRESQL = auto()
    GZIP = auto()


_DUMP_SIGNATURES: tuple[tuple[bytes, DumpType], ...] = (
    # binary
    (b"SQLite format 3\x00", DumpType.SQLITE),
    (b"PGDMP", DumpType.POSTGRESQL),
    (b"\x1f\x8b", DumpType.GZIP),
    # text
    (b"-- MySQL dump", DumpType.MYSQL),
    (b"-- MariaDB dump", DumpType.MYSQL),
    (b"-- PostgreSQL database dump", DumpType.POSTGRESQL),
    (b"PRAGMA foreign_keys=OFF", DumpType.SQLITE_SQL),
    (b"BEGIN TRANSACTION;", DumpType.SQLITE_SQL),
)


def _quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _timestamp() -> str:
    return datetime.now().strftime("%Y-%m-%d_%H-%M-%S_%f")


def get_logger(log_file: Path):
    logger = logging.getLogger(__name__)
    logger.setLevel(logging.DEBUG)
    logger.propagate = False

    log_fmt = logging.Formatter("%(asctime)s :: %(levelname)s %(message)s")
    log_handler = logging.FileHandler(log_file)
    log_handler.setLevel(logging.DEBUG)
    log_handler.setFormatter(log_fmt)

    logger.addHandler(log_handler)
    return logger


def identify_dumpfile(file: str | Path) -> DumpType:
    """Guess which database produced `file`, reading only its first bytes.

    :returns: A `DumpType` enum.
    :raises FileNotFoundError: If `file` is not an existing file.
    """
    try:
        with open(file, "rb") as f:
            head = f.read(512)
    except (FileNotFoundError, IsADirectoryError) as err:
        msg = f"{str(file)!r} does not exist or is not a file."
        logger.exception(msg)
        raise FileNotFoundError(msg) from err
    for signature, name in _DUMP_SIGNATURES:
        if signature in head:
            return name
    return DumpType.UNKNOWN


@runtime_checkable
class BackupProtocol(Protocol):
    """What every supported database must implement."""

    dialect: ClassVar[str]
    """Name of the database, as in `engine.dialect.name`."""

    engine: Engine

    cfg: ConfigRepo

    backup_dir: Path
    """Default place where all backups are made, not user-defined."""

    stash_dir: Path
    """Place where safety copies are stored, not user-defined."""

    metadata: MetaData

    timeout: float
    """Seconds to wait for a locked database before giving up."""

    log: FileLog
    """Logger owned by this instance."""


    def __init__(
        self,
        engine: Engine,
        cfg: ConfigRepo,
        *,
        metadata: MetaData,
        backup_dir: Path,
        log_dir: Path,
        stash_dir: Path | None = None,
        timeout: float = 5.0,
    ):
        """
        :param engine: Engine of the live database.
        :param cfg: Config handler (reads `BackupPlaces` and `DBSize`).
        :param backup_dir: Default backup place. Created if it does not exist.
        :param metadata: Expected schema, to check dumpfiles against.
        :param stash_dir: Where the safety copy made before restoring is kept.
          Defaults to `backup_dir`.
        :param timeout: Seconds to wait for a locked database before giving up.
        """
        if engine.dialect.name != self.dialect:
            raise UnsupportedDatabaseError(
                f"{type(self).__name__} cannot handle {engine.dialect.name!r} databases."
            )
        self.engine = engine
        self.cfg = cfg
        self.backup_dir = Path(backup_dir)
        self.stash_dir = Path(stash_dir) if stash_dir is not None else self.backup_dir
        self.metadata = metadata
        self.timeout = timeout
        self.log = FileLog(log_dir / "backup.log")

    def create_dump(self) -> Path:
        """Write a consistent dumpfile of the live database in a new temporary
        directory. The caller owns (and must remove) `dumpfile.parent`."""
        ...

    def create(self, force: bool = False) -> list[str]:
        """Create a dumpfile and copy it to every backup place.

        :returns: The places that failed to receive the backup."""
        ...

    def verify_dump(self, file: str | Path) -> list[str]:
        """List the problems found in `file`. An empty list means it is loadable."""
        ...

    def restore(self, file: str | Path) -> None:
        """Replace the live database with the contents of `file`.

        :raises DumpfileDialectError: If `file` was made by another database."""
        ...


class BackupIOMixin:
    """Shared filesystem operations for database backup implementations.

    Backends provide ``dialect``, ``extension``, the configured directories, and
    ``_dump_to(dest)``. Database-specific dump creation, inspection and loading
    remain in the concrete backend.
    """

    dialect: ClassVar[str]
    extension: ClassVar[str]

    def _dump_to(self, directory: Path): ...

    """Create a dumpfile in `directory`."""

    def _copy_atomic(self, file: Path, directory: Path) -> Path:
        """Copy through a `.part` file, so a failed copy never looks like a backup.

        :param file: File to be copied.
        :param directory: Place where the copy will be created.

        :raises OSError: If the copy is not completed.
        :raises NotADirectoryError: If `directory` is not an existing directory.
        :raises FileNotFoundError: If `file` is not an existing file.
        :return: `Path` object pointing to the copy.
        """
        if not directory.is_dir():
            msg = f"Attempted copy to {directory} failed, not a directory."
            logger.error(msg)
            raise NotADirectoryError(msg)
        if not file.is_file():
            msg = f"Attempted copy of {file} failed, not a file."
            logger.error(msg)
            raise FileNotFoundError(msg)
        final = (
            directory.resolve()
            / f"backup_{self.dialect}_{_timestamp()}{self.extension}"
        )
        part = final.with_name(final.name + ".part")
        try:
            copyfile(file, part)
            if part.stat().st_size != file.stat().st_size:
                raise OSError(
                    f"Incomplete copy of {str(file)!r} to {str(directory)!r}."
                )
            part.replace(final)
        except BaseException:
            part.unlink(missing_ok=True)  # unlink only if failed
            raise
        return final

    def _stash(self, stash_dir: Path) -> Path:
        """Create a safety dump of the live database before replacing it."""
        stash_dir.mkdir(parents=True, exist_ok=True)
        final = stash_dir / f"stashed_{self.dialect}_{_timestamp()}{self.extension}"
        part = final.with_name(final.name + ".part")
        try:
            self._dump_to(part)
            part.replace(final)
        except BaseException:
            logger.exception(f"Could not create stash file {str(final)!r}")
            part.unlink(missing_ok=True)
            raise
        logger.info(f"Stash of the live database created at {str(final)!r}")
        return final

    @staticmethod
    def _validate_dumpfile(file: str | Path) -> Path:
        """Return a dumpfile path after checking that it exists and is non-empty."""
        path = Path(file)
        if not path.is_file():
            raise FileNotFoundError(f"{str(path)!r} does not exist or is not a file.")
        if path.stat().st_size == 0:
            raise InvalidDumpFileError(
                f"An empty file is not a valid dumpfile: {str(path)!r}."
            )
        return path

    @contextmanager
    def _temporary_copy(self, file: Path, *, prefix: str, name: str) -> Generator[Path]:
        """Yield a private temporary copy of a dumpfile and always clean it up."""
        with TemporaryDirectory(prefix=prefix) as tmp:
            copied = Path(tmp) / name
            copyfile(file, copied)
            yield copied
