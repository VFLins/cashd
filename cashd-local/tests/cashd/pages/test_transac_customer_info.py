"""Transactions: editing the data of the selected customer."""

import pytest

from .conftest import field, select_customer, settle

pytestmark = pytest.mark.asyncio

REQUIRED = ["PrimeiroNome", "Sobrenome", "Telefone", "Cidade"]


@pytest.fixture
async def info(transac, customers):
    await select_customer(transac, 0)
    return transac.subsection_customer_info


def stored(env, customer_id: int):
    return env.customers.get(customer_id)


async def edit(info, name: str, value: str):
    field(info.form, name).value = value
    await settle()


async def test_form_has_one_field_for_every_customer_column(info):
    assert list(info.form.fields) == [
        "PrimeiroNome",
        "Sobrenome",
        "Apelido",
        "Telefone",
        "Endereco",
        "Bairro",
        "Cidade",
        "Estado",
    ]


async def test_editing_enables_confirm_and_undo(info):
    await edit(info, "Apelido", "ani")
    assert info.confirm_button.enabled
    assert info.undo_button.enabled


async def test_confirm_writes_the_changes_to_the_database(info, env, customers):
    await edit(info, "Apelido", "Ani")
    await edit(info, "Bairro", "Aldeota")
    await edit(info, "Telefone", "(85) 98888-7777")
    field(info.form, "Estado").value = "PE"
    await settle()

    info.confirm_button.on_press()
    await settle()

    customer = stored(env, customers["ana"])
    assert customer.Apelido == "Ani"
    assert customer.Bairro == "Aldeota"
    assert customer.Telefone == "(85) 98888-7777"
    assert customer.Estado == "PE"
    # untouched columns are kept
    assert (customer.PrimeiroNome, customer.Sobrenome) == ("Ana", "Lima")
    assert customer.Cidade == "Fortaleza"


async def test_confirm_does_not_touch_other_customers(info, env, customers):
    await edit(info, "Apelido", "Ani")
    info.confirm_button.on_press()
    await settle()

    assert stored(env, customers["bruno"]).Apelido == ""
    assert stored(env, customers["carla"]).Apelido == ""
    assert env.customers.count() == 3


async def test_confirm_refreshes_the_rest_of_the_section(transac, info, env):
    await edit(info, "Apelido", "Ani")
    await edit(info, "Cidade", "Sobral")
    info.confirm_button.on_press()
    await settle()

    assert "Nome: Ana Lima (Ani)" in transac.help_msg.text
    assert "Sobral/CE" in transac.help_msg.text
    titles = [r.title for r in transac.customer_selector.data_widget.data]
    assert any("Ana Lima (Ani)" in t for t in titles)


async def test_confirm_disables_the_buttons_again(info):
    await edit(info, "Apelido", "Ani")
    info.confirm_button.on_press()
    await settle()

    assert not info.confirm_button.enabled
    assert not info.undo_button.enabled


async def test_undo_restores_the_form_and_keeps_the_database(info, env, customers):
    await edit(info, "Apelido", "Ani")
    await edit(info, "Cidade", "Sobral")
    info.undo_button.on_press()
    await settle()

    assert field(info.form, "Apelido").value == "Aninha"
    assert field(info.form, "Cidade").value == "Fortaleza"
    assert not info.confirm_button.enabled
    assert not info.undo_button.enabled
    assert stored(env, customers["ana"]).Apelido == "Aninha"


async def test_changes_can_be_made_again_after_an_undo(info, env, customers):
    await edit(info, "Apelido", "Ani")
    info.undo_button.on_press()
    await settle()
    await edit(info, "Apelido", "Nana")
    info.confirm_button.on_press()
    await settle()

    assert stored(env, customers["ana"]).Apelido == "Nana"


# --------------------------------------------------------------- required fields
@pytest.mark.parametrize("name", REQUIRED)
@pytest.mark.parametrize("blank", ["", "   "])
async def test_blank_required_field_disables_confirm(info, name, blank):
    await edit(info, name, blank)
    assert not info.confirm_button.enabled


@pytest.mark.parametrize("name", REQUIRED)
async def test_blank_required_field_is_never_saved(info, env, customers, name):
    before = stored(env, customers["ana"]).data
    await edit(info, name, "")

    # the button is disabled, but the handler must also refuse on its own
    info.confirm_changes(info.confirm_button)
    await settle()

    assert stored(env, customers["ana"]).data == before


@pytest.mark.parametrize("name", REQUIRED)
async def test_filling_the_field_again_enables_confirm(info, name):
    original = field(info.form, name).value
    await edit(info, name, "")
    await edit(info, name, original)
    assert info.confirm_button.enabled


async def test_blank_required_field_keeps_undo_available(info):
    await edit(info, "Sobrenome", "")
    assert info.undo_button.enabled
    info.undo_button.on_press()
    await settle()
    assert field(info.form, "Sobrenome").value == "Lima"


async def test_blank_optional_fields_are_allowed(info, env, customers):
    await edit(info, "Apelido", "")
    await edit(info, "Bairro", "")
    assert info.confirm_button.enabled

    info.confirm_button.on_press()
    await settle()
    customer = stored(env, customers["ana"])
    assert (customer.Apelido, customer.Bairro) == ("", "")


async def test_a_refused_change_leaves_the_app_usable(transac, info, env, customers):
    await edit(info, "PrimeiroNome", "")
    info.confirm_changes(info.confirm_button)
    await settle()
    info.undo_button.on_press()
    await settle()

    assert transac.SELECTED_CUSTOMER.Id == customers["ana"]
    assert field(info.form, "PrimeiroNome").value == "Ana"
