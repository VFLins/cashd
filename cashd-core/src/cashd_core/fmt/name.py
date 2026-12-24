from typing import Any

from .base import Formatter


class FmtName(Formatter):

    __slots__ = ("_parse_error", "_raw")

    def __init__(self, value: Any):
        self._raw = str(value)
        self._parse_error = None

    @property
    def parse_error(self) -> None:
       return

    @property
    def value(self) -> str:
        return self._raw.title() or ""

    @property
    def display_value(self) -> str:
        return self.value

    @property
    def invalid_reason(self) -> None:
        return self._parse_error

    @property
    def is_valid(self) -> bool:
        return self.invalid_reason is None
