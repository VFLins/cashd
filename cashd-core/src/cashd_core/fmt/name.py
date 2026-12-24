from typing import Any

from .base import Formatter

IS_REQUIRED = "Nome não pode ficar vazio."
NOT_CORECIBLE = "Valor informado não pode ser um nome."


class FmtRequiredName(Formatter):
    """A capitalized, non-empty proper noun."""

    __slots__ = ("_parse_error", "_raw")

    def __init__(self, value: str):
        """Creates a proper name based on ``value``, the result is capitalized and
        stripped from leading and trailing spaces. The resulting string should not be
        an empty string.

        :param value: String or coercible to string that will be formatted.
        """
        try:
            self._raw = str(value)
        except TypeError:
            self._raw = ""
            self._parse_error = NOT_CORECIBLE
        else:
            if self._raw.strip() == "":
                self._parse_error = IS_REQUIRED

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
        try:
            self._raw = str(value)
        except TypeError:
            self._raw = ""
            self._parse_error = NOT_CORECIBLE
