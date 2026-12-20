from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar, Generic, TypeVar

if TYPE_CHECKING:
    from .repo import ConfigRepo

OptionT = TypeVar("OptionT")


class Option(Generic[OptionT]):
    """Descreve uma configuração. Subclasses concretas definem `key` e `default`."""

    file: ClassVar[str] = "prefs"  # File name without extension
    section: ClassVar[str] = "default"
    key: ClassVar[str]
    default: ClassVar[Any]

    @classmethod
    def parse(cls, raw: str) -> OptionT:
        """Get config file value from `raw`. Should raise `ValueError` or `TypeError` on
        invalid `raw` values.
        """
        raise NotImplementedError(
            f"Do not try to parse with {cls.__name__}, use another implementation."
        )

    @classmethod
    def dump(cls, value: OptionT) -> str:
        """Write `value` to the config file."""
        raise NotImplementedError(
            f"Do not try to dump with {cls.__name__}, use another implementation."
        )

    @classmethod
    def on_set(cls, cfg: ConfigRepo): ...

    """Callback when the value of this option is set."""

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        if "key" not in cls.__dict__:
            return
        if Path(cls.file).name != cls.file:
            raise ValueError(f"{cls.__name__}.file doesn't expects paths.")
        cls.parse(cls.dump(cls.default))


class TextOption(Option[str]):
    @classmethod
    def parse(cls, raw: str) -> str:
        return raw

    @classmethod
    def dump(cls, value: str) -> str:
        if not isinstance(value, str):
            raise TypeError(f"{cls.__name__} expects str, got {type(value).__name__}")
        return value


class IntOption(Option[int]):
    @classmethod
    def parse(cls, raw: str) -> int:
        return int(raw)

    @classmethod
    def dump(cls, value: int) -> str:
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{cls.__name__} expects int, got {type(value).__name__}")
        return str(value)


class BoolOption(Option[bool]):
    _TRUE, _FALSE = {"1", "yes", "true", "on"}, {"0", "no", "false", "off"}

    @classmethod
    def parse(cls, raw: str) -> bool:
        text = raw.strip().lower()
        if text in cls._TRUE:
            return True
        if text in cls._FALSE:
            return False
        raise ValueError(f"invalid boolean: {raw!r}")

    @classmethod
    def dump(cls, value: bool) -> str:
        if not isinstance(value, bool):
            raise TypeError(f"{cls.__name__} expects bool, got {type(value).__name__}")
        return "true" if value else "false"


class ListOption(Option[list]):
    """List of comma separated strings."""

    @classmethod
    def parse(cls, raw: str) -> list[str]:
        text = raw.strip().removeprefix("[").removesuffix("]")
        return [i.strip() for i in text.split(",") if i.strip()]

    @classmethod
    def dump(cls, value: list[str]) -> str:
        items = [str(i) for i in value]
        if any("," in i for i in items):
            raise ValueError("list items should not have commas.")
        return "[\n\t" + ",\n\t".join(items) + "\n]"
