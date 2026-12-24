from typing import Any, ClassVar, Protocol, runtime_checkable


@runtime_checkable
class Formatter(Protocol):
    __slots__ = ("_parse_error", "_raw")

    parse_error: ClassVar[str | None]
    """Last error catched while parsing this instance's input. Might differ from
    :attr:`invalid_reason` when invalid for other reason.
    """

    value: Any | None
    """The formatted form of this instance's input. Appropriate for internal
    operations.
    """

    display_value: ClassVar[str]
    """The formatted form of this instance's input. Appropriate for user-facing
    interfaces.
    """

    invalid_reason: ClassVar[str | None]
    """Reason for this instance's input to be marked as invalid. `None` if is valid."""

    def is_valid(self) -> bool:
        """Check if this instance's input is valid."""
        return self.invalid_reason is None
