from __future__ import annotations

import itertools
import logging
import os
from configparser import ConfigParser
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from threading import RLock

from .option import Option, OptionT


@contextmanager
def _file_lock(path: Path):
    """Use a helper file to lock access to another file."""
    lock_path = path.with_name(path.name + ".lock")
    with open(lock_path, "a+b") as lock:
        if os.name == "nt":
            import msvcrt

            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)


@dataclass
class _Entry:
    parser: ConfigParser
    mtime: int | None


def _read(path: Path) -> ConfigParser:
    parser = ConfigParser(interpolation=None)  # Accepts '%' in strigns
    parser.read(path, encoding="utf-8")
    return parser


def _mtime(path: Path) -> int | None:
    try:
        return path.stat().st_mtime_ns
    except FileNotFoundError:
        return None


class ConfigStore:
    LOG_NAME = "config.log"
    _ids = itertools.count()
    """Used to ensure unique names to loggers."""

    def __init__(self, config_dir: str | Path, log_dir: str | Path):
        self.config_dir, self.log_dir = Path(config_dir), Path(log_dir)
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self._cache: dict[Path, _Entry] = {}
        self._lock = RLock()

        self._logger = logging.getLogger(f"{__name__}.{next(self._ids)}")
        self._logger.setLevel(logging.DEBUG)
        self._logger.propagate = False
        self._handler = logging.FileHandler(
            self.log_dir / self.LOG_NAME, encoding="utf-8", delay=True
        )
        self._handler.setFormatter(
            logging.Formatter("%(asctime)s :: %(levelname)s %(message)s")
        )
        self._logger.addHandler(self._handler)

    def close(self) -> None:
        """Releases the log file (necessary on Windows to remove dirs)."""
        self._logger.removeHandler(self._handler)
        self._handler.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def get(self, option: type[Option[OptionT]]) -> OptionT:
        path = self._path(option)
        with self._lock:
            parser = self._parser(path)
            raw = parser.get(option.section, option.key, fallback=None)
        if raw is None:
            return option.default
        try:
            return option.parse(raw)
        except (ValueError, TypeError) as err:
            self._logger.warning(
                "Invalid value set in %s[%s].%s (%s); using default.",
                path.name,
                option.section,
                option.key,
                err,
            )
            return option.default

    def set(self, option: type[Option[OptionT]], value: OptionT) -> None:
        text = option.dump(value)
        path = self._path(option)
        with self._lock, _file_lock(path):
            parser = _read(path)  # relê sob o bloqueio: não perde mudanças de outros
            if not parser.has_section(option.section):
                parser.add_section(option.section)
            parser.set(option.section, option.key, text)
            tmp = path.with_name(path.name + ".tmp")
            with open(tmp, "w", encoding="utf-8") as buffer:
                parser.write(buffer)
            os.replace(tmp, path)
            self._cache[path] = _Entry(parser, _mtime(path))
        self._logger.info(f"Updating {path.name}[{option.section}].{option.key}")

    def _path(self, option: type[Option]) -> Path:
        return self.config_dir / f"{option.file}.ini"

    def _parser(self, path: Path) -> ConfigParser:
        mtime = _mtime(path)
        entry = self._cache.get(path)
        if entry is None or entry.mtime != mtime:  # primeira vez ou mudou por fora
            entry = self._cache[path] = _Entry(_read(path), mtime)
        return entry.parser
