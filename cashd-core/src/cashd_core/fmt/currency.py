import re
from decimal import ROUND_HALF_UP, Decimal
from typing import Self

from cashd_core import const

from .base import Formatter

_ONLY_SEPARATORS = re.compile(r"[.,]?")
_THOUSANDS = re.compile(r"[+-]?[1-9]\d{0,2}(\.\d{3})+(,\d*)?")
_NUMBER = re.compile(r"[+-]?(\d+([.,]\d*)?|[.,]\d+)")

BLANK = "Informe um valor"
INVALID = "Valor inválido"
TOO_PRECISE = "Use no máximo duas casas decimais"
ZERO = "Valor não pode ser zero"
TOO_LARGE = "Valor acima do permitido"


class FmtCurrency(Formatter):
    """A monetary amount, kept in cents. Build it with exactly one of
    ``cents`` or ``text`` (or via :meth:`from_cents` / :meth:`from_text`):

        - ``FmtCurrency(cents=1250)`` / :meth:`from_cents`: an amount already in cents
          (``1250``), as stored in the db.
        - ``FmtCurrency(text="12,50")`` / :meth:`from_text`: what the user typed, in
          currency units.
    """

    __slots__ = ("_parse_error", "_raw")

    def __init__(
        self,
        *,
        cents: int | None = None,
        text: str | None = None,
    ) -> None:
        """Creates a monetary amount from exactly one of ``cents`` or ``text``.

        ``cents`` and ``text`` are mutually exclusive: pass one or the other,
        never both and never neither. Note that passing ``text=None`` counts as
        providing ``text`` (treated as blank).

        :param cents: Amount already in cents (``1250`` for 12.50). Mutually
          exclusive with ``text``.
        :param text: Amount as user-typed text in currency units (``"12,50"``).
          Mutually exclusive with ``cents``.
        :raises TypeError: If both ``cents`` and ``text`` are provided, if
          neither is provided, or if the supplied argument has the wrong type.
        """
        has_cents = cents is not None
        has_text = text is not None

        if has_cents and has_text:
            raise TypeError("Provide only one of 'cents' or 'text', not both.")
        if not has_cents and not has_text:
            raise TypeError("Provide either 'cents' or 'text'.")

        if has_text:
            parsed = type(self).from_text(text)
        else:
            parsed = type(self).from_cents(cents if cents else 0)

        self._raw = parsed._raw
        self._parse_error = parsed._parse_error

    @staticmethod
    def _validate_cents(cents: int) -> int:
        if isinstance(cents, bool) or not isinstance(cents, int):
            raise TypeError(f"Expected int cents, got {type(cents).__name__}.")
        return cents

    @classmethod
    def _from_state(cls, cents: int, parse_error: str | None) -> Self:
        obj = cls.__new__(cls)
        obj._raw = cents
        obj._parse_error = parse_error
        return obj

    @classmethod
    def from_text(cls, text: str | None) -> Self:
        """Reads text typed by the user, in currency units.

        The comma is the decimal separator (``"12,5"``). A dot is also accepted as
        decimal separator (``"12.5"``) and, when followed by exactly three digits, as
        thousands separator (``"1.234,56"``, ``"1.234"``). Spaces are ignored. Bad
        content never raises: see `parse_error`.

        :param text: The input. `None` is read as blank.
        :raises TypeError: If `text` is not a `str` or `None` (a bug of the caller).
        """
        if text is None:
            return cls._from_state(0, BLANK)
        if not isinstance(text, str):
            raise TypeError(f"from_text() expects str, got {type(text).__name__}.")
        clean = re.sub(r"\s", "", text)  # also drops non-breaking spaces
        if _ONLY_SEPARATORS.fullmatch(clean):
            return cls._from_state(0, BLANK)
        if _THOUSANDS.fullmatch(clean):
            clean = clean.replace(".", "")
        if not _NUMBER.fullmatch(clean):
            return cls._from_state(0, INVALID)
        cents = Decimal(clean.replace(",", ".")) * 100
        if cents != cents.to_integral_value():
            return cls._from_state(0, TOO_PRECISE)  # never round silently
        return cls._from_state(int(cents), None)

    @classmethod
    def from_cents(cls, cents: int) -> Self:
        """Wraps an amount already in cents (``100`` is 1.00).

        :raises TypeError: If `cents` is not an `int` (`bool` included). Floats,
          decimals and text are refused, so a unit mix-up fails loudly instead of
          storing an amount a hundred times off.
        """
        return cls._from_state(cls._validate_cents(cents), None)

    @property
    def value(self) -> int:
        """Amount in cents, or 0 if the text could not be read. Check `parse_error`
        before trusting a 0."""
        return self._raw

    @property
    def parse_error(self) -> str | None:
        """Why the text is not an amount, `None` if it is. Zero and large amounts are
        readable; :attr:`invalid_reason` rejects them."""
        return self._parse_error

    def to_cents(self) -> int:
        """Like `value`, but raises on unreadable text. Accepts zero.

        :raises ValueError: If the text was blank or not an amount."""
        if self._parse_error is not None:
            raise ValueError(self._parse_error)
        return self._raw

    @property
    def display_value(self) -> str:
        """Amount formatted for the UI (``"1 234,50"``), `""` if unreadable."""
        if self._parse_error is not None:
            return ""
        units = Decimal(self._raw).scaleb(-2).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        return f"{units:,.2f}".replace(",", " ").replace(".", ",")

    @property
    def invalid_reason(self) -> str | None:
        """Why this cannot be the value of a transaction, `None` if it can."""
        if self._parse_error is not None:
            return self._parse_error
        if self._raw == 0:
            return ZERO
        if abs(self._raw) > const.MAX_ALLOWED_VALUE:
            return TOO_LARGE
        return None

    def is_valid(self) -> bool:
        return self.invalid_reason is None

    def __repr__(self) -> str:
        if self._parse_error is not None:
            return f"FmtCurrency(<{self._parse_error}>)"
        return f"FmtCurrency({self._raw} cents)"
