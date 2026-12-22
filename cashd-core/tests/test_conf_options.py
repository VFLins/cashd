"""Parsing and dumping of every `Option` type, and validation of option definitions."""

import pytest

from cashd_core.conf import BoolOption, IntOption, ListOption, TextOption
from cashd_core.conf.option import Option


class _Text(TextOption):
    key, default = "text", "abc"


class _Int(IntOption):
    key, default = "int", 7


class _Bool(BoolOption):
    key, default = "bool", True


class _List(ListOption):
    key, default = "list", []


# ------------------------------------------------------------------ definitions
def test_option_requires_a_name_and_not_a_path():
    with pytest.raises(ValueError, match="doesn't expects paths"):

        class _Bad(TextOption):
            file, key, default = "sub/dir", "k", ""


def test_default_must_survive_a_dump_parse_roundtrip():
    with pytest.raises((TypeError, ValueError)):

        class _Bad(IntOption):
            key, default = "k", "not an int"


def test_base_option_is_abstract():
    with pytest.raises(NotImplementedError):
        Option.parse("x")
    with pytest.raises(NotImplementedError):
        Option.dump("x")


def test_defaults_of_the_shipped_options_are_valid():
    """Every option declared in `cashd_core.conf` is validated when defined, importing
    the module is enough to check them. Here we also check they are reachable."""
    import cashd_core.conf as conf

    options = [
        v
        for v in vars(conf).values()
        if isinstance(v, type) and issubclass(v, Option) and "key" in vars(v)
    ]
    assert len(options) >= 10
    for opt in options:
        assert opt.parse(opt.dump(opt.default)) == opt.default


# ------------------------------------------------------------------ text
def test_text_roundtrip_keeps_special_characters():
    for value in ["", "ação 100%", "a=b", "linha com ; e # ", "  "]:
        assert _Text.parse(_Text.dump(value)) == value


@pytest.mark.parametrize("bad", [1, None, b"x", ["a"]])
def test_text_rejects_non_str(bad):
    with pytest.raises(TypeError):
        _Text.dump(bad)


# ------------------------------------------------------------------ int
def test_int_roundtrip():
    for value in [0, -5, 300, 10**12]:
        assert _Int.parse(_Int.dump(value)) == value


@pytest.mark.parametrize("bad", ["1", 1.5, None, True, False])
def test_int_rejects_non_int(bad):
    with pytest.raises(TypeError):
        _Int.dump(bad)


def test_int_parse_invalid_raises_value_error():
    with pytest.raises(ValueError):
        _Int.parse("abc")


# ------------------------------------------------------------------ bool
@pytest.mark.parametrize("raw", ["1", "yes", "true", "on", "TRUE", " True "])
def test_bool_parses_truthy(raw):
    assert _Bool.parse(raw) is True


@pytest.mark.parametrize("raw", ["0", "no", "false", "off", "False", " OFF"])
def test_bool_parses_falsy(raw):
    assert _Bool.parse(raw) is False


@pytest.mark.parametrize("raw", ["", "maybe", "2", "sim"])
def test_bool_parse_invalid(raw):
    with pytest.raises(ValueError):
        _Bool.parse(raw)


@pytest.mark.parametrize("bad", [1, 0, "true", None])
def test_bool_rejects_non_bool(bad):
    with pytest.raises(TypeError):
        _Bool.dump(bad)


# ------------------------------------------------------------------ list
@pytest.mark.parametrize(
    "value",
    [[], ["a"], ["a", "b", "c"], ["C:\\some path\\x", "/home/u/dir with space"]],
)
def test_list_roundtrip(value):
    assert _List.parse(_List.dump(value)) == value


def test_list_accepts_bracket_and_plain_formats():
    assert _List.parse("[a, b]") == ["a", "b"]
    assert _List.parse("a, b") == ["a", "b"]
    assert _List.parse("[\n\ta,\n\tb\n]") == ["a", "b"]


def test_list_ignores_empty_items():
    assert _List.parse("[a,, b, ]") == ["a", "b"]
    assert _List.parse("[]") == []
    assert _List.parse("") == []


def test_list_rejects_items_with_commas():
    with pytest.raises(ValueError, match="commas"):
        _List.dump(["ok", "not,ok"])


def test_list_dump_stringifies_items(tmp_path):
    assert _List.parse(_List.dump([tmp_path, 3])) == [str(tmp_path), "3"]
