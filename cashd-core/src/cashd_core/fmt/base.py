from typing import Any, ClassVar, Protocol, runtime_checkable


@runtime_checkable
class Formatter(Protocol):

    __slots__ = ("_parse_error", "_raw")

    parse_error: ClassVar[str | None]
    value: Any | None
    display_value: ClassVar[str]
    invalid_reason: ClassVar[str | None]
    is_valid: bool
