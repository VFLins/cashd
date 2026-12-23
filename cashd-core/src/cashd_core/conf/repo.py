from __future__ import annotations

import itertools
import os
from configparser import ConfigParser
from contextlib import contextmanager
from dataclasses import dataclass
from logging import Formatter
from pathlib import Path
from threading import RLock

from cashd_core.log import FileLog

from .option import Option, OptionT

_LOG_FORMAT = Formatter("%(asctime)s :: %(levelname)s %(message)s")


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
class _CachedParser:
    """Saves in memory a parser and the last time it was read."""

    parser: ConfigParser
    mtime: int | None


def _read(path: Path) -> ConfigParser:
    """Reads the file in `path` and return an updated parser.

    :param: Path to the config file.
    """
    parser = ConfigParser(interpolation=None)  # Accepts '%' in strigns
    parser.read(path, encoding="utf-8")
    return parser


def _mtime(path: Path) -> int | None:
    try:
        return path.stat().st_mtime_ns
    except FileNotFoundError:
        return None


class ConfigRepo:
    _ids = itertools.count()
    """Used to ensure unique names to loggers."""

    def __init__(self, config_dir: str | Path, log_dir: str | Path):
        """Create a declarative configuration repository.

        :param config_dir: Path to directory where the config file should be stored.
        :param log_dir: Path to directory where the log file should be stored.

        .. code-block:: python

            from cashd_core.conf import IntOption, ConfigRepo

            # create a config option
            class WaitTime(IntOption):
                key, default = "wait_time", 20

            # use the repository to get or set the value
            cfg = ConfigRepo()
            cfg.get(WaitTime) -> 20
            cfg.set(WaitTime, 30)
            cfg.get(WaitTime) -> 30
        """
        self.config_dir, log_dir = Path(config_dir), Path(log_dir)
        for directory in [self.config_dir, log_dir]:
            directory.mkdir(parents=True, exist_ok=True)
        self._cache: dict[Path, _CachedParser] = {}
        self._lock = RLock()
        self.log = FileLog(log_dir / "config.log")

    @property
    def log_dir(self):
        return self.log.file.parent

    def set_dir(self, directory: Path):
        """Change the directory where this config repository writes, keeping the same
        file name. Also ensures ``directory`` exists."""
        directory.mkdir(parents=True, exist_ok=True)
        self.config_dir = directory

    def _path(self, option: type[Option]):
        return self.config_dir / f"{option.file}.ini"

    def _parser(self, path: Path) -> ConfigParser:
        """Checks if the file should be read again before returning a parser.

        :param: Path to the config file.
        """
        mtime = _mtime(path)
        entry = self._cache.get(path)
        if entry is None or entry.mtime != mtime:
            entry = self._cache[path] = _CachedParser(_read(path), mtime)
        return entry.parser

    def get(self, option: type[Option[OptionT]]) -> OptionT:
        """Get current value of an option"""
        path = self._path(option)
        with self._lock:
            parser = self._parser(path)
            raw = parser.get(option.section, option.key, fallback=None)
        if raw is None:
            return option.default
        try:
            return option.parse(raw)
        except (ValueError, TypeError) as err:
            self.log.warning(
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
            parser = _read(path)
            if not parser.has_section(option.section):
                parser.add_section(option.section)
            parser.set(option.section, option.key, text)
            tmp = path.with_name(path.name + ".tmp")
            with open(tmp, "w", encoding="utf-8") as buffer:
                parser.write(buffer)
            os.replace(tmp, path)
            self._cache[path] = _CachedParser(parser, _mtime(path))
        option.on_set(cfg=self)
        self.log.info(f"Updating {path.name}[{option.section}].{option.key}")
