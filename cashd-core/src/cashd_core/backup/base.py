import os
from collections.abc import Generator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from typing import ClassVar, Protocol, runtime_checkable

from .exc import InvalidDumpFileError
from .io import logger

_BINARY_SIGNATURES = (
    (b"SQLite format 3\x00", "sqlite"),
    (b"PGDMP", "postgresql"),  # pg_dump custom format
    (b"\x1f\x8b", "gzip"),
)
_TEXT_MARKERS = (
    (b"-- MySQL dump", "mysql"),
    (b"-- MariaDB dump", "mysql"),
    (b"-- PostgreSQL database dump", "postgresql"),
    (b"PRAGMA foreign_keys=OFF", "sqlite-sql"),
    (b"BEGIN TRANSACTION;", "sqlite-sql"),
)


def _quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _timestamp() -> str:
    return datetime.now().strftime("%Y-%m-%d_%H-%M-%S_%f")


def identify_dumpfile(file: str | Path) -> str | None:
    """Guess which database produced `file`, reading only its first bytes.

    :returns: `"sqlite"`, `"mysql"`, `"postgresql"`, `"sqlite-sql"` (SQL text dump of
      SQLite), `"gzip"` (compressed, content unknown) or `None` if not identified.
    :raises FileNotFoundError: If `file` is not an existing file.
    """
    try:
        with open(file, "rb") as f:
            head = f.read(512)
    except (FileNotFoundError, IsADirectoryError) as err:
        raise FileNotFoundError(f"{str(file)!r} does not exist or is not a file.") from err
    for signature, name in _BINARY_SIGNATURES:
        if head.startswith(signature):
            return name
    for marker, name in _TEXT_MARKERS:
        if marker in head:
            return name
    return None


@runtime_checkable
class BackupProtocol(Protocol):
    """What every supported database must implement."""

    dialect: ClassVar[str]
    """Name of the database, as in `engine.dialect.name`."""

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

    def _copy_atomic(self, file: Path, directory: Path, *, create: bool) -> Path:
        """Copy through a `.part` file, so a failed copy never looks like a backup."""
        if create:
            directory.mkdir(parents=True, exist_ok=True)
        if not directory.is_dir():
            raise NotADirectoryError(f"{str(directory)!r} is not a directory.")
        final = directory.resolve() / f"backup_{self.dialect}_{_timestamp()}{self.extension}"
        part = final.with_name(final.name + ".part")
        try:
            copyfile(file, part)
            if part.stat().st_size != file.stat().st_size:
                raise OSError(f"Incomplete copy of {str(file)!r} to {str(directory)!r}.")
            os.replace(part, final)
        except BaseException:
            part.unlink(missing_ok=True)
            raise
        return final

    def _places(self) -> list[tuple[Path, bool]]:
        """Backup places without repeats, as `(path, may_be_created)`."""
        places, seen = [], set()
        candidates = [(self.backup_dir, True)]
        candidates += [(Path(p), False) for p in self.cfg.get(BackupPlaces) if str(p) != ""]
        for path, create in candidates:
            key = path.resolve()
            if key not in seen:
                seen.add(key)
                places.append((path, create))
        return places

    def _stash(self) -> Path:
        """Create a safety dump of the live database before replacing it."""
        self.stash_dir.mkdir(parents=True, exist_ok=True)
        final = self.stash_dir / f"stashed_{self.dialect}_{_timestamp()}{self.extension}"
        part = final.with_name(final.name + ".part")
        try:
            self._dump_to(part)
            os.replace(part, final)
        except BaseException:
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
    def _temporary_copy(
        self, file: Path, *, prefix: str, name: str
    ) -> Generator[Path]:
        """Yield a private temporary copy of a dumpfile and always clean it up."""
        with TemporaryDirectory(prefix=prefix) as tmp:
            copied = Path(tmp) / name
            copyfile(file, copied)
            yield copied
