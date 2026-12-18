import sqlite3
import time
from collections.abc import Callable
from pathlib import Path
from shutil import rmtree
from tempfile import mkdtemp
from typing import ClassVar

from sqlalchemy import Connection, Engine, MetaData

from cashd_core.conf import ConfigRepo, DBSize

from .base import BackupIOMixin, BackupProtocol, _quote, identify_dumpfile
from .exc import (
    DatabaseBusyError,
    DumpfileDialectError,
    IncompatibleSchemaError,
    InvalidDumpFileError,
    UnidentifiedDumpFileError,
    UnsupportedDatabaseError,
)
from .io import logger

_INVALID_CODES = {sqlite3.SQLITE_NOTADB, sqlite3.SQLITE_CORRUPT}


class BackupSQLite(BackupProtocol, BackupIOMixin):
    """Backup pipelines for SQLite, built on `sqlite3.Connection.backup`, which is
    consistent with concurrent use, works for in-memory databases, and is
    transactional when used to restore: if it fails, the live database is unchanged.
    """

    dialect: ClassVar[str] = "sqlite"
    extension: ClassVar[str] = ".db"

    def __init__(
        self,
        engine: Engine,
        cfg: ConfigRepo,
        *,
        backup_dir: str | Path,
        metadata: MetaData,
        stash_dir: str | Path | None = None,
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

    @staticmethod
    def _raw(conn: Connection) -> sqlite3.Connection:
        raw = conn.connection.driver_connection
        if not isinstance(raw, sqlite3.Connection):
            msg = "Could not get a sqlite3 connection from the engine."
            logger.error(msg)
            raise TypeError(msg)
        return raw

    def _progress(self) -> Callable[[int, int, int], None]:
        """`Connection.backup` retries forever while a database is locked, unless this
        callback raises."""
        deadline = time.monotonic() + self.timeout

        def progress(status: int, remaining: int, total: int) -> None:
            busy = status in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)
            if busy and time.monotonic() > deadline:
                raise DatabaseBusyError("The database stayed locked, giving up.")

        return progress

    def _dump_to(self, dest: Path) -> None:
        with self.engine.connect() as conn:
            src = self._raw(conn)
            dst = sqlite3.connect(dest)
            try:
                src.backup(dst, progress=self._progress(), sleep=0.05)
            finally:
                dst.close()

    def _load_from(self, file: Path) -> None:
        src = sqlite3.connect(f"{file.resolve().as_uri()}?mode=ro", uri=True)
        try:
            with self.engine.connect() as conn:
                src.backup(self._raw(conn), progress=self._progress(), sleep=0.05)
        finally:
            src.close()

    def _is_live_file(self, file: Path) -> bool:
        database = self.engine.url.database
        if not database or database == ":memory:":
            return False
        try:
            return Path(database).samefile(file)
        except OSError:
            return False

    def _check_dialect(self, file: Path) -> None:
        kind = identify_dumpfile(file)
        if kind == self.dialect:
            return
        if kind is None:
            raise UnidentifiedDumpFileError(f"Cannot identify the type of {str(file)!r}.")
        if kind == "gzip":
            raise UnidentifiedDumpFileError("Compressed dumpfiles are not supported.")
        if kind == "sqlite-sql":
            raise InvalidDumpFileError("SQL text dumps are not supported, expected a SQLite database file.")
        msg = f"{str(file)!r} is a {kind} dumpfile, it cannot be loaded into a {self.dialect} database."
        logger.error(msg)
        raise DumpfileDialectError(msg)

    def _inspect(self, file: Path, *, schema: bool = True) -> tuple[list[str], list[str]]:
        """Open `file` (a copy, never the original) and return `(integrity, schema)`
        problems. Tables that are missing are not a problem, they are created after
        loading; missing columns are."""
        con = None
        try:
            con = sqlite3.connect(f"{file.resolve().as_uri()}?mode=rw", uri=True, timeout=1.0)
            rows = [r[0] for r in con.execute("PRAGMA quick_check(20)")]
            if rows != ["ok"]:
                return [f"integrity: {r}" for r in rows], []
            integrity = [
                f"foreign key: {r[0]}#{r[1]} -> {r[2]}"
                for r in con.execute("PRAGMA foreign_key_check").fetchmany(20)
            ]
            if not schema:
                return integrity, []
            have = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            problems = []
            for table in self.metadata.sorted_tables:
                if table.name not in have:
                    continue
                cols = {r[1] for r in con.execute(f"PRAGMA table_info({_quote(table.name)})")}
                problems += [f"missing column {table.name}.{c.name}" for c in table.columns if c.name not in cols]
            return integrity, problems
        except sqlite3.DatabaseError as err:
            if (err.sqlite_errorcode & 0xFF) in _INVALID_CODES:
                return [f"{err.sqlite_errorname}: {err}"], []
            raise
        finally:
            if con is not None:
                con.close()

    def _check_live(self) -> None:
        with self.engine.connect() as conn:
            result = self._raw(conn).execute("PRAGMA quick_check(1)").fetchone()
        if result is None or result[0] != "ok":
            raise InvalidDumpFileError("The database failed its integrity check after loading.")

    # -- public API --

    def create_dump(self) -> Path:
        workdir = Path(mkdtemp(prefix="cashd-dump-"))
        dest = workdir / "backup.db"
        try:
            self._dump_to(dest)
        except BaseException:
            rmtree(workdir, ignore_errors=True)
            raise
        return dest

    def verify_dump(self, file: str | Path) -> list[str]:
        integrity, schema = self._inspect(Path(file))
        return integrity + schema

    def create(self, force: bool = False) -> list[str]:
        """Creates a dumpfile of the database's current state and copies it into the
        backup directory and the places listed in `BackupPlaces`.

        :param force: `False`: only when the dumpfile is bigger (bytes) than `DBSize`.
        :returns: A list of the places that failed to receive a backup. `DBSize` is
          updated only if at least one place received it.
        :raises InvalidDumpFileError: If the live database fails its integrity check,
          nothing is copied in that case.
        """
        failed: list[str] = []
        dump = self.create_dump()
        try:
            integrity, _ = self._inspect(dump, schema=False)
            if integrity:
                msg = f"The live database failed its integrity check: {integrity[:3]}"
                logger.error(msg)
                raise InvalidDumpFileError(msg)
            size = dump.stat().st_size
            if not force and size <= self.cfg.get(DBSize):
                return failed
            copied = 0
            for place, create in self._places():
                try:
                    self._copy_atomic(dump, place, create=create)
                except OSError:
                    logger.exception(f"Could not save the backup in {str(place)!r}")
                    failed.append(str(place))
                else:
                    copied += 1
            if copied:
                self.cfg.set(DBSize, size)
            if failed:
                logger.error(f"Failed to perform backup to some destinations: {failed}")
            return failed
        finally:
            rmtree(dump.parent, ignore_errors=True)

    def restore(self, file: str | Path) -> None:
        """Loads `file` as the live database, after checking it. A stash copy of the
        current database is kept in `stash_dir`.

        :raises FileNotFoundError: If `file` is not an existing file.
        :raises InvalidDumpFileError: If `file` is empty, corrupt, or fails the
          integrity check (also raised if the check fails after loading, in which
          case the stash is loaded back).
        :raises DumpfileDialectError: If `file` was made by another database.
        :raises UnidentifiedDumpFileError: If the type of `file` is unknown.
        :raises IncompatibleSchemaError: If `file` lacks columns the app needs.
        :raises DatabaseBusyError: If the database stays locked. Nothing is changed.
        """
        path = self._validate_dumpfile(file)
        self._check_dialect(path)

        if self._is_live_file(path):
            self._stash()  # nothing to load, the user picked the live database itself
            return

        with self._temporary_copy(
            path, prefix="cashd-load-", name=f"loaded{self.extension}"
        ) as loaded:
            integrity, schema = self._inspect(loaded)
            if integrity:
                raise InvalidDumpFileError(f"{str(path)!r} is not a valid backup: {integrity[:3]}")
            if schema:
                raise IncompatibleSchemaError(f"{str(path)!r} is incompatible: {schema[:3]}")

            stash = self._stash()
            self._load_from(loaded)  # transactional: if it raises, nothing changed
            try:
                self.metadata.create_all(self.engine)  # tables missing in older dumps
                self._check_live()
            except BaseException:
                logger.error("Integrity compromised while loading a backup, loading the stash back...")
                try:
                    self._load_from(stash)
                except Exception:
                    logger.exception(f"Could not load the stash back, it is kept at {str(stash)!r}")
                raise
