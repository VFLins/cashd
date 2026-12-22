"""Log file owned by an instance: no logging handlers, no global state, nothing to close."""

from __future__ import annotations

import sys
from logging import DEBUG, ERROR, INFO, WARNING, Formatter, LogRecord
from pathlib import Path
from threading import Lock

_FORMAT = Formatter("%(asctime)s :: %(levelname)s %(message)s")


class FileLog:
    """Appends log entries to a file. The file is opened and closed on every entry, so
    there is no handle to release, and each instance writes only to its own file.

    :param file: Log file. Its directory is created on the first entry. If `None`,
      entries are discarded.
    :param level: Entries below this level are ignored.
    """

    def __init__(self, file: Path, *, level: int = DEBUG):
        self.file = file
        self.level = level
        self._lock = Lock()  # one entry at a time among this instance's threads

    def log(self, level: int, msg: str, *args, exc_info=None):
        """Add an entry. Never raises: if the file cannot be written, warns in stderr."""
        if level < self.level:
            return
        record = LogRecord(__name__, level, __file__, 0, msg, args, exc_info)
        try:
            text = _FORMAT.format(record) + "\n"  # includes the traceback, if any
            with self._lock:
                self.file.parent.mkdir(parents=True, exist_ok=True)
                with open(self.file, "a", encoding="utf-8") as f:
                    f.write(text)  # single write: whole entries even among processes
        except OSError as err:
            print(f"{__name__}: could not write to the log ({err})", file=sys.stderr)

    def debug(self, msg: str, *args):
        self.log(DEBUG, msg, *args)

    def info(self, msg: str, *args):
        self.log(INFO, msg, *args)

    def warning(self, msg: str, *args):
        self.log(WARNING, msg, *args)

    def error(self, msg: str, *args):
        self.log(ERROR, msg, *args)

    def exception(self, msg: str, *args):
        """Like `error`, adding the exception being handled."""
        self.log(ERROR, msg, *args, exc_info=sys.exc_info())

    def set_dir(self, directory: Path):
        """Change the directory where this logger writes, keeping the same file name.
        Also ensures ``directory`` exists."""
        directory.mkdir(parents=True, exist_ok=True)
        self.file = Path(directory, self.file.name)
