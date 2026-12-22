"""Input formatters and the SQLAlchemy types that apply them."""

from decimal import Decimal

import pytest

from cashd_core.data.fmt import fmt_currency, fmt_phonenumber, fmt_text
from cashd_core.data.type import (
    CurrencyAmount,
    NotRequiredText,
    PhoneNumberText,
    RequiredStateAcronym,
    RequiredText,
)


# ------------------------------------------------------------------ fmt_text
def test_fmt_text_title_cases():
    assert fmt_text("joão da silva") == "João Da Silva"
    assert fmt_text("MARIA") == "Maria"


def test_fmt_text_none_becomes_empty_when_not_required():
    assert fmt_text(None) == ""
    assert fmt_text("") == ""


@pytest.mark.parametrize("empty", [None, ""])
def test_fmt_text_required_rejects_empty(empty):
    with pytest.raises(ValueError):
        fmt_text(empty, required=True)


# ------------------------------------------------------------------ fmt_phonenumber
@pytest.mark.parametrize(
    "raw", ["(81) 99999-8888", "81999998888", "81 99999 8888", "+55 81 99999-8888"]
)
def test_fmt_phonenumber_normalizes_to_national_format(raw):
    assert fmt_phonenumber(raw) == "(81) 99999-8888"


@pytest.mark.parametrize("raw", ["abc", ""])
def test_fmt_phonenumber_rejects_invalid(raw):
    with pytest.raises(ValueError):
        fmt_phonenumber(raw)


# ------------------------------------------------------------------ fmt_currency
@pytest.mark.parametrize(
    ("raw", "cents"),
    [
        ("12,34", 1234),
        ("1.234,56", 123456),
        ("-5,00", -500),
        (1234, 1234),  # ints are already cents
        (Decimal("12.34"), 1234),
        (Decimal("0.29"), 29),
        (12.5, 1250),
    ],
)
def test_fmt_currency_returns_cents(raw, cents):
    assert fmt_currency(raw) == cents


@pytest.mark.parametrize("value", [0.29, 0.57, 1.15, 4.35, 19.99])
def test_fmt_currency_floats_are_not_truncated(value):
    """`0.29 * 100 == 28.999999999999996`, converting that with `int()` loses a cent."""
    assert fmt_currency(value) == round(value * 100)


def test_fmt_currency_rejects_garbage():
    with pytest.raises((ValueError, TypeError)):
        fmt_currency("abc")


# ------------------------------------------------------------------ sqlalchemy types
def test_required_text_binds_formatted_value():
    assert RequiredText().process_bind_param("ana maria", None) == "Ana Maria"
    with pytest.raises(ValueError):
        RequiredText().process_bind_param("", None)


def test_not_required_text_allows_empty():
    assert NotRequiredText().process_bind_param(None, None) == ""
    assert NotRequiredText().process_bind_param("centro", None) == "Centro"


def test_state_acronym_is_upper_cased_and_required():
    assert RequiredStateAcronym().process_bind_param("pe", None) == "PE"
    with pytest.raises(ValueError):
        RequiredStateAcronym().process_bind_param("", None)


def test_phone_type_formats_and_validates():
    assert PhoneNumberText().process_bind_param("81999998888", None) == "(81) 99999-8888"
    with pytest.raises(ValueError):
        PhoneNumberText().process_bind_param("nope", None)


def test_currency_type_results_have_two_decimal_places():
    value = CurrencyAmount().process_result_value(1234, None)
    assert value == Decimal("1234.00")


def test_currency_type_zero_is_not_lost():
    """A stored zero must come back as zero, not as `None`."""
    assert CurrencyAmount().process_result_value(0, None) == 0


def test_currency_type_null_stays_null():
    assert CurrencyAmount().process_result_value(None, None) is None
