from typing import Any

import phonenumbers

from .base import Formatter


class FmtPhone(Formatter):
    __slots__ = ("_parse_error", "_raw")

    def __init__(self, value: Any):
        """Coerces input into a formatted phone number.

        :param inp: Input value
        :raises ValueError: If it cannot be coerced to expected format.
        """
        self._raw = str(value)
        try:
            _ = self._validate_phone(self._raw)
        except phonenumbers.NumberParseException:
            self._parse_error = "Não é um número válido."
        else:
            self._parse_error = None

    @staticmethod
    def _parse_phone(value: str):
        return phonenumbers.format_number(
            numobj=phonenumbers.parse(value, "BR"),
            num_format=phonenumbers.PhoneNumberFormat.NATIONAL,
        )

    @property
    def parse_error(self) -> str | None:
        return self._parse_error

    @property
    def value(self) -> str | None:
        if self.is_valid:
            return self._parse_phone(self._raw)

    @property
    def display_value(self) -> str:
        if self._parse_error is not None:
            return self._parse_phone(self._raw)
        else:
            return ""

    @property
    def invalid_reason(self) -> str | None:
        return self._parse_error or None

    @property
    def is_valid(self) -> bool:
        return self.invalid_reason is None
