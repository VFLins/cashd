"""Transactions: what the user cannot type (or cannot register) in the value and
date fields.
"""

from datetime import date

import pytest
from sqlalchemy import text

from ..probes import get_probe
from .conftest import select_customer, settle

pytestmark = pytest.mark.asyncio

MAX_CENTS = 99_999_999


def total_rows(env) -> int:
    with env.db.engine.connect() as conn:
        return conn.execute(text("SELECT COUNT(*) FROM transacoes")).scalar_one()


def stored_values(env) -> list[int]:
    with env.db.engine.connect() as conn:
        return [r[0] for r in conn.execute(text('SELECT "Valor" FROM transacoes'))]


@pytest.fixture
async def add(transac, customers):
    await select_customer(transac, 0)
    return transac.subsection_add_transac


async def type_amount(add, value: str):
    add.amount_input.value = value
    await settle()


async def press_insert(add):
    """Both ways of asking for the insertion: the button and the Enter key."""
    add.confirm_button.on_press()
    add.amount_input.on_confirm()
    await settle()


# ----------------------------------------------------------------------- value
@pytest.mark.parametrize(
    "typed, kept",
    [
        ("abc", ""),
        ("12a,5b", "12,5"),
        ("R$ 12,50", "12,50"),
        ("1.234,56", "1234,56"),
        ("12.50", "1250"),
        ("  7 ", "7"),
        ("1e5", "15"),
        ("12,50;", "12,50"),
        ("'; DROP TABLE transacoes; --", "--"),
        ("+5", "5"),
        ("½", ""),
    ],
)
async def test_characters_that_are_not_digits_comma_or_minus_are_dropped(
    add, typed, kept
):
    await type_amount(add, typed)
    assert add.amount_input.value == kept


@pytest.mark.parametrize("typed", ["1,2,3", "--5", "5-5", "5-", ",", "-", "1,,5", ",,"])
async def test_nonsense_made_of_allowed_characters_cannot_be_registered(
    add, env, typed
):
    await type_amount(add, typed)
    assert not add.confirm_button.enabled

    await press_insert(add)
    assert total_rows(env) == 0


async def test_values_typed_with_characters_dropped_are_registered_sanitized(
    add, env
):
    await type_amount(add, "R$ 1.234,56")
    assert add.amount_input.value == "1234,56"
    await press_insert(add)
    assert stored_values(env)[0] == 123_456


# ---------------------------------------------------------- zero and too large
@pytest.mark.parametrize("typed", ["", "0", "00", "0,0", "0,00", ",0", ",00", "-0", "-0,00"])
async def test_blank_or_zero_cannot_be_registered(add, env, typed):
    await type_amount(add, typed)
    assert not add.confirm_button.enabled

    await press_insert(add)
    assert total_rows(env) == 0


@pytest.mark.parametrize(
    "typed", ["1000000", "-1000000", "1000000,00", "999999,99999", "123456789", "9" * 25]
)
async def test_values_above_the_limit_cannot_be_registered(add, env, typed):
    await type_amount(add, typed)
    assert not add.confirm_button.enabled

    await press_insert(add)
    assert total_rows(env) == 0


@pytest.mark.parametrize("typed", ["1,234", "0,001", "-2,555"])
async def test_more_than_two_decimal_places_cannot_be_registered(add, env, typed):
    await type_amount(add, typed)
    assert not add.confirm_button.enabled

    await press_insert(add)
    assert total_rows(env) == 0


@pytest.mark.parametrize(
    "typed, cents",
    [("999999,99", MAX_CENTS), ("-999999,99", -MAX_CENTS), ("0,01", 1), ("-0,01", -1)],
)
async def test_values_on_the_edge_of_the_limits_are_accepted(add, env, typed, cents):
    await type_amount(add, typed)
    assert add.confirm_button.enabled

    add.confirm_button.on_press()
    await settle()
    assert stored_values(env) == [cents]


async def test_a_rejected_value_does_not_block_the_next_valid_one(add, env):
    await type_amount(add, "0")
    await press_insert(add)
    await type_amount(add, "4,20")
    add.confirm_button.on_press()
    await settle()

    assert stored_values(env) == [420]


async def test_the_button_is_disabled_again_when_the_value_turns_invalid(add):
    await type_amount(add, "5")
    assert add.confirm_button.enabled
    await type_amount(add, "5,555")
    assert not add.confirm_button.enabled
    await type_amount(add, "")
    assert not add.confirm_button.enabled


async def test_label_does_not_show_an_invalid_value_as_valid(add):
    await type_amount(add, "0")
    assert add.amount_label.text == "Valor: R$ 0,00"
    await type_amount(add, "12,50")
    await type_amount(add, "")
    assert add.amount_label.text == "Valor: R$ 0,00"


# ------------------------------------------------------------------------ date
if __import__("toga").backend != "toga_gtk":
    pytest.skip("Date typing probes are GTK only", allow_module_level=True)


def date_probe(add):
    return get_probe("widget", "DateInput")(add.date.input)


@pytest.mark.parametrize(
    "typed",
    ["abc", "", "99/99/9999", "31/02/2026", "02/31/2026", "12/50", "//", "<script>", "🙂"],
)
async def test_invalid_text_does_not_change_the_date(add, typed):
    probe = date_probe(add)
    before = add.date.input.value
    probe.type_text(typed)
    await settle()

    assert add.date.input.value == before
    assert probe.text == probe.expected_text(before)  # field goes back to a date


async def test_valid_text_changes_the_date(add):
    probe = date_probe(add)
    probe.type_text(probe.expected_text(date(2026, 1, 15)))
    await settle()
    assert add.date.input.value == date(2026, 1, 15)


async def test_a_typed_date_is_the_one_registered(add, env):
    from .test_transac_insert import rows

    probe = date_probe(add)
    probe.type_text(probe.expected_text(date(2025, 12, 31)))
    await settle()
    await type_amount(add, "3")
    add.confirm_button.on_press()
    await settle()

    assert [r["DataTransac"] for r in rows(env, 1)] == ["2025-12-31"]


async def test_garbage_in_the_date_never_reaches_the_database(add, env):
    from .test_transac_insert import rows

    probe = date_probe(add)
    kept = add.date.input.value
    probe.type_text("not a date")
    await settle()
    await type_amount(add, "3")
    add.confirm_button.on_press()
    await settle()

    assert [r["DataTransac"] for r in rows(env, 1)] == [kept.isoformat()]
