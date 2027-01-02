"""Transactions: registering a transaction, and what ends up in the database."""

from datetime import date, datetime, timedelta

import pytest
from cashd_core.fmt import FmtCurrency
from sqlalchemy import text

from .conftest import select_customer, settle

pytestmark = pytest.mark.asyncio


def rows(env, customer_id: int) -> list[dict]:
    """Every transaction of a customer, straight from the database."""
    with env.db.engine.connect() as conn:
        result = conn.execute(
            text(
                'SELECT "Id", "IdCliente", "CarimboTempo", "DataTransac", "Valor" '
                'FROM transacoes WHERE "IdCliente" = :id ORDER BY "Id"'
            ),
            {"id": customer_id},
        )
        return [dict(r._mapping) for r in result]


def total_rows(env) -> int:
    with env.db.engine.connect() as conn:
        return conn.execute(text("SELECT COUNT(*) FROM transacoes")).scalar_one()


@pytest.fixture
async def selected(transac, customers):
    await select_customer(transac, 0)
    return transac.subsection_add_transac


async def type_amount(add, value: str):
    add.amount_input.value = value
    await settle()


async def test_form_starts_ready_for_a_value(selected):
    assert selected.amount_input.enabled
    assert selected.amount_input.value == ""
    assert selected.amount_label.text == "Valor: R$ 0,00"
    assert not selected.confirm_button.enabled


async def test_date_starts_on_today(selected):
    assert selected.date.input.value == date.today()


async def test_typing_a_value_updates_the_label_and_enables_the_button(selected):
    await type_amount(selected, "12,50")
    assert selected.amount_label.text == "Valor: R$ 12,50"
    assert selected.confirm_button.enabled


@pytest.mark.parametrize(
    "typed, cents", [("5", 500), ("5,5", 550), ("1234,56", 123_456), ("-5", -500)]
)
async def test_label_shows_the_value_as_it_will_be_registered(selected, typed, cents):
    await type_amount(selected, typed)
    shown = FmtCurrency(cents=cents).display_value
    assert selected.amount_label.text == f"Valor: R$ {shown}"


async def test_inserting_writes_the_transaction_to_the_database(
    transac, selected, env, customers
):
    selected.date.input.value = date(2026, 3, 5)
    await type_amount(selected, "12,50")
    before = datetime.now()

    selected.confirm_button.on_press()
    await settle()

    (row,) = rows(env, customers["ana"])
    assert row["IdCliente"] == customers["ana"]
    assert row["DataTransac"] == "2026-03-05"
    assert row["Valor"] == 1250  # cents
    stamp = datetime.fromisoformat(row["CarimboTempo"]).replace(tzinfo=None)
    assert before - timedelta(seconds=2) <= stamp <= datetime.now() + timedelta(seconds=2)


async def test_inserting_a_negative_value_registers_a_payment(
    selected, env, customers
):
    await type_amount(selected, "-3,40")
    selected.confirm_button.on_press()
    await settle()

    assert [r["Valor"] for r in rows(env, customers["ana"])] == [-340]


async def test_enter_key_also_inserts(selected, env, customers):
    await type_amount(selected, "7,00")
    selected.amount_input.on_confirm()
    await settle()

    assert [r["Valor"] for r in rows(env, customers["ana"])] == [700]


async def test_transaction_belongs_to_the_selected_customer_only(
    transac, selected, env, customers
):
    await type_amount(selected, "1")
    selected.confirm_button.on_press()
    await settle()

    assert len(rows(env, customers["ana"])) == 1
    assert rows(env, customers["bruno"]) == []
    assert rows(env, customers["carla"]) == []


async def test_form_resets_after_inserting(selected):
    await type_amount(selected, "12,50")
    selected.confirm_button.on_press()
    await settle()

    assert selected.amount_input.value == ""
    assert selected.amount_label.text == "Valor: R$ 0,00"
    assert not selected.confirm_button.enabled


async def test_inserting_updates_balance_and_history(transac, selected, env):
    await type_amount(selected, "12,50")
    selected.confirm_button.on_press()
    await settle()
    await type_amount(selected, "-2,50")
    selected.confirm_button.on_press()
    await settle()

    assert "Saldo devedor: R$ 10,00" in transac.help_msg.text
    assert [r.FmtValor for r in transac.subsection_history.table.data] == [
        "-2,50",
        "12,50",
    ]


async def test_several_transactions_are_all_stored(selected, env, customers):
    for value in ["1", "2", "3"]:
        await type_amount(selected, value)
        selected.confirm_button.on_press()
        await settle()

    assert [r["Valor"] for r in rows(env, customers["ana"])] == [100, 200, 300]


async def test_inserting_keeps_the_customer_selected(transac, selected, customers):
    await type_amount(selected, "1")
    selected.confirm_button.on_press()
    await settle()

    assert transac.SELECTED_CUSTOMER.Id == customers["ana"]
    assert selected.amount_input.enabled


async def test_cannot_insert_without_a_selected_customer(transac, env):
    add = transac.subsection_add_transac
    add.amount_input.value = "5"
    await settle()

    add.insert_transaction(add.confirm_button)
    await settle()

    assert total_rows(env) == 0
    assert not add.confirm_button.enabled
