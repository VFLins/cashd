"""Transactions: the button that switches between the customer selector and the
subsections (single column layout only).
"""

import pytest

from .conftest import field, list_probe, select_customer, settle

pytestmark = pytest.mark.asyncio


def children(box):
    return list(box.children)


async def test_actions_button_is_disabled_until_a_customer_is_selected(transac):
    assert not transac.actions_button.enabled
    await select_customer(transac, 0)
    assert transac.actions_button.enabled


async def test_actions_button_shows_the_subsections(transac):
    await select_customer(transac, 0)
    transac.actions_button.on_press()
    await settle()

    assert transac.actions_section in children(transac.body)
    assert transac.customer_selector.widget not in children(transac.body)
    # the button that brought us here becomes the one that takes us back
    assert transac.return_button in children(transac.head)
    assert transac.actions_button not in children(transac.head)
    assert transac.help_msg_block in children(transac.head)


async def test_subsections_keep_the_selected_customer(transac, customers):
    await select_customer(transac, 0)
    transac.actions_button.on_press()
    await settle()

    assert transac.SELECTED_CUSTOMER.Id == customers["ana"]
    assert transac.actions_section.current_tab.text == "Nova transação"
    assert transac.subsection_add_transac.amount_input.enabled
    assert transac.subsection_history.export_button.enabled
    assert field(transac.subsection_customer_info.form, "PrimeiroNome").value == "Ana"


async def test_return_button_brings_back_the_customer_selector(transac):
    await select_customer(transac, 0)
    transac.actions_button.on_press()
    await settle()
    transac.return_button.on_press()
    await settle()

    assert transac.customer_selector.widget in children(transac.body)
    assert transac.actions_section not in children(transac.body)
    assert transac.actions_button in children(transac.head)
    assert transac.return_button not in children(transac.head)


async def test_return_button_clears_the_customer_selection(transac):
    await select_customer(transac, 1)
    transac.customer_selector.search_field.value = "bru"
    transac.actions_button.on_press()
    await settle()
    transac.return_button.on_press()
    await settle()

    assert transac.SELECTED_CUSTOMER.Id is None
    assert transac.customer_selector.data_widget.selection is None
    assert transac.customer_selector.search_field.value == ""
    assert not transac.actions_button.enabled
    assert transac.help_msg.text == transac.HELP_MSG


async def test_return_button_resets_every_subsection(transac):
    await select_customer(transac, 0)
    add, history, info = (
        transac.subsection_add_transac,
        transac.subsection_history,
        transac.subsection_customer_info,
    )
    add.amount_input.value = "12,50"
    transac.actions_button.on_press()
    await settle()
    transac.return_button.on_press()
    await settle()

    assert not add.amount_input.enabled
    assert not add.confirm_button.enabled
    assert len(history.table.data) == 0
    assert info.form.fields == {}
    assert not info.confirm_button.enabled


async def test_selecting_another_customer_after_returning(transac, customers):
    await select_customer(transac, 0)
    transac.actions_button.on_press()
    await settle()
    transac.return_button.on_press()
    await settle()
    await select_customer(transac, 2)

    assert transac.SELECTED_CUSTOMER.Id == customers["carla"]
    assert "Carla Dias" in transac.help_msg.text
    assert transac.actions_button.enabled
    assert field(transac.subsection_customer_info.form, "Cidade").value == "Recife"


async def test_search_clears_the_selection_and_the_subsections(transac):
    await select_customer(transac, 0)
    transac.customer_selector.search_field.value = "bruno"
    await settle()

    assert transac.SELECTED_CUSTOMER.Id is None
    assert not transac.actions_button.enabled
    assert not transac.subsection_add_transac.amount_input.enabled
    assert [r.id for r in transac.customer_selector.data_widget.data] != []
    assert len(transac.customer_selector.data_widget.data) == 1


async def test_two_column_layout_has_no_switcher(transac, window):
    window.size = (900, 640)
    await transac.rearrange_widgets()
    await select_customer(transac, 0)

    assert transac.actions_section in children(transac.body)
    assert transac.customer_selector.widget in children(transac.body)
    assert transac.actions_button not in children(transac.head)
    assert transac.return_button not in children(transac.head)
