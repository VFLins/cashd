import re
from typing import Any

from .base import Formatter

_NAME = re.compile(r"^[^\W\d_]+(?:[ '-][^\W\d_]+)*$", re.UNICODE)

IS_REQUIRED = "Nome não pode ficar vazio."
NOT_CORECIBLE = "Valor informado não pode ser um nome."


class FmtRequiredName(Formatter):
    """A capitalized, non-empty proper noun."""

    __slots__ = ("_parse_error", "_raw")

    def __init__(self, value: Any):
        """Creates a proper name based on ``value``, the result is capitalized and
        stripped from leading and trailing spaces. The resulting string should not be
        an empty string.

        :param value: String or coercible to string that will be formatted.
        """
        self._raw = ""
        self._parse_error = None
        try:
            self._raw = self._validate_name(value)
        except TypeError:
            self._parse_error = NOT_CORECIBLE
        else:
            if self._raw.strip() == "":
                self._parse_error = IS_REQUIRED

    @staticmethod
    def _validate_name(value: Any) -> str:
        if value is None:
            # Equivalent of NULL in database
            return ""
        string = str(value)
        if _NAME.fullmatch(string):
            return string
        return ""

    @property
    def parse_error(self) -> None:
        return self._parse_error

    @property
    def value(self) -> str | None:
        return self._raw.strip().title() or None

    @property
    def display_value(self) -> str:
        return self.value

    @property
    def invalid_reason(self) -> None:
        return self._parse_error


class FmtName(FmtRequiredName):
    """A capitalized, proper noun."""

    __slots__ = ("_parse_error", "_raw")

    def __init__(self, value: Any):
        """Creates a proper name based on ``value``, the result is capitalized and
        stripped from leading and trailing spaces. The resulting string may be an empty
        string.

        :param value: String or coercible to string that will be formatted.
        """
        self._raw = ""
        self._parse_error = None
        try:
            self._raw = self._validate_name(value)
        except TypeError:
            self._parse_error = NOT_CORECIBLE

    @property
    def value(self) -> str:
        return self._raw.strip().title() or ""
