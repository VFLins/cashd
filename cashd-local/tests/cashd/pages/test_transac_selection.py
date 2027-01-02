"""Transactions: what selecting (or unselecting) a customer does to the widgets."""

import pytest

from .conftest import (
    field,
    list_probe,
    new_customer,
    new_transaction,
    select_customer,
    settle,
)

pytestmark = pytest.mark.asyncio


async def test_nothing_is_enabled_without_a_selection(transac):
    assert transac.SELECTED_CUSTOMER.Id is None
    assert not transac.actions_button.enabled
    assert not transac.subsection_add_transac.amount_input.enabled
    assert not transac.subsection_add_transac.confirm_button.enabled
    assert not transac.subsection_history.export_button.enabled
    assert not transac.subsection_history.remove_button.enabled
    assert transac.help_msg.text == transac.HELP_MSG


async def test_customer_list_is_shown_in_id_order(transac):
    titles = [r.title.split(", ", 1)[1] for r in transac.customer_selector.data_widget.data]
    assert titles == ["Ana Lima (Aninha)", "Bruno Souza", "Carla Dias"]


async def test_selecting_enables_the_widgets(transac, customers):
    await select_customer(transac, 1)

    assert transac.SELECTED_CUSTOMER.Id == customers["bruno"]
    assert transac.actions_button.enabled
    assert transac.subsection_add_transac.amount_input.enabled
    assert transac.subsection_history.export_button.enabled


async def test_selecting_writes_the_customer_on_the_help_message(transac, env, customers):
    new_transaction(env, customers["ana"], 1250)
    new_transaction(env, customers["ana"], -250)
    await select_customer(transac, 0)

    text = transac.help_msg.text
    assert "Nome: Ana Lima (Aninha)" in text
    assert "Local: Centro, Fortaleza/CE" in text
    assert "Saldo devedor: R$ 10,00" in text


async def test_customer_without_transactions_owes_nothing(transac):
    await select_customer(transac, 1)
    assert "Saldo devedor: R$ 0,00" in transac.help_msg.text


async def test_selecting_loads_the_history(transac, env, customers):
    new_transaction(env, customers["ana"], 1250)
    new_transaction(env, customers["ana"], -250)
    new_transaction(env, customers["bruno"], 999)
    await select_customer(transac, 0)

    table = transac.subsection_history.table
    assert [row.FmtValor for row in table.data] == ["-2,50", "12,50"]  # last first


async def test_history_only_has_transactions_of_the_selected_customer(
    transac, env, customers
):
    new_transaction(env, customers["ana"], 100)
    new_transaction(env, customers["bruno"], 200)
    await select_customer(transac, 1)

    assert [row.FmtValor for row in transac.subsection_history.table.data] == ["2,00"]


async def test_selecting_fills_the_customer_info_form(transac):
    await select_customer(transac, 0)
    form = transac.subsection_customer_info.form

    assert field(form, "PrimeiroNome").value == "Ana"
    assert field(form, "Sobrenome").value == "Lima"
    assert field(form, "Apelido").value == "Aninha"
    assert field(form, "Telefone").value == "(85) 91234-5678"
    assert field(form, "Bairro").value == "Centro"
    assert field(form, "Cidade").value == "Fortaleza"
    assert field(form, "Estado").value == "CE"


async def test_selecting_does_not_enable_the_info_buttons(transac):
    """Nothing was changed by the user yet."""
    await select_customer(transac, 0)
    info = transac.subsection_customer_info
    assert not info.confirm_button.enabled
    assert not info.undo_button.enabled


async def test_selecting_goes_back_to_the_first_tab(transac):
    await select_customer(transac, 0)
    transac.actions_section.current_tab = 2
    await select_customer(transac, 1)
    assert transac.actions_section.current_tab.text == "Nova transação"


async def test_selecting_another_customer_replaces_every_widget(transac, env, customers):
    new_transaction(env, customers["ana"], 100)
    new_transaction(env, customers["carla"], 700)
    await select_customer(transac, 0)
    await select_customer(transac, 2)

    assert transac.SELECTED_CUSTOMER.Id == customers["carla"]
    assert "Carla Dias" in transac.help_msg.text
    assert "R$ 7,00" in transac.help_msg.text
    assert [r.FmtValor for r in transac.subsection_history.table.data] == ["7,00"]
    assert field(transac.subsection_customer_info.form, "Estado").value == "PE"


async def test_unselecting_disables_and_clears_the_widgets(transac, env, customers):
    new_transaction(env, customers["ana"], 100)
    await select_customer(transac, 0)
    list_probe(transac).unselect()
    await settle(0.05)

    assert not transac.actions_button.enabled
    assert not transac.subsection_add_transac.amount_input.enabled
    assert not transac.subsection_history.export_button.enabled


async def test_selecting_after_a_new_customer_is_registered(transac, env):
    new_customer(env, "dani", "reis")
    transac.update_data_widgets()  # what happens when the user opens the section
    assert len(transac.customer_selector.data_widget.data) == 4
    await select_customer(transac, 3)
    assert "Dani Reis" in transac.help_msg.text
