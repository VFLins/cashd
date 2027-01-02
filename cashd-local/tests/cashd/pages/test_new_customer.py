"""New customer: formatting on focus, validation and creation."""

import pytest

from .conftest import field, gain_focus, lose_focus, settle

pytestmark = pytest.mark.asyncio

NAME_FIELDS = ["PrimeiroNome", "Sobrenome", "Apelido", "Bairro", "Cidade"]


@pytest.fixture
def form(new_customer_section):
    return new_customer_section.customer_form


async def fill(form, **values):
    for name, value in values.items():
        field(form, name).value = value
    await settle()


async def fill_valid(form, **overrides):
    values = dict(
        PrimeiroNome="Maria", Sobrenome="Silva", Telefone="(85) 91234-5678", Cidade="Sobral"
    )
    await fill(form, **{**values, **overrides})


def stored(env):
    return [env.customers.get(i) for i in range(1, env.customers.count() + 1)]


# ---------------------------------------------------------------------- phone
@pytest.mark.parametrize("event", [lose_focus, gain_focus])
@pytest.mark.parametrize(
    "typed, shown",
    [
        ("85912345678", "(85) 91234-5678"),
        ("85 9 1234 5678", "(85) 91234-5678"),
        ("+55 85 91234-5678", "(85) 91234-5678"),
        ("(85) 91234-5678", "(85) 91234-5678"),
        ("8532345678", "(85) 3234-5678"),
    ],
)
async def test_phone_is_formatted_when_focus_changes(form, event, typed, shown):
    phone = field(form, "Telefone")
    phone.value = typed
    await event(phone)
    assert phone.value == shown


@pytest.mark.parametrize("event", [lose_focus, gain_focus])
@pytest.mark.parametrize("typed", ["abc", "123", "", "   "])
async def test_unformattable_phone_is_left_as_typed(form, event, typed):
    phone = field(form, "Telefone")
    phone.value = typed
    await event(phone)
    assert phone.value == typed.strip()  # nothing to format, nothing erased


async def test_formatting_the_phone_twice_changes_nothing(form):
    phone = field(form, "Telefone")
    phone.value = "85912345678"
    await lose_focus(phone)
    await gain_focus(phone)
    await lose_focus(phone)
    assert phone.value == "(85) 91234-5678"


# ------------------------------------------------------------ malformed phone
@pytest.mark.parametrize("phone", ["abc", "123", "12345", "8591234", "(85) 9123", ""])
async def test_malformed_phone_blocks_the_creation(
    new_customer_section, form, env, phone
):
    await fill_valid(form, Telefone=phone)
    assert not new_customer_section.confirm_button.enabled

    # the button is disabled, but the handler must also refuse on its own
    new_customer_section.confirm_changes(new_customer_section.confirm_button)
    await settle()
    assert env.customers.count() == 0


async def test_phone_typed_without_formatting_is_accepted(new_customer_section, form, env):
    await fill_valid(form, Telefone="85912345678")
    assert new_customer_section.confirm_button.enabled

    new_customer_section.confirm_button.on_press()
    await settle()
    assert stored(env)[0].Telefone == "(85) 91234-5678"


# ----------------------------------------------------------------------- names
@pytest.mark.parametrize("event", [lose_focus, gain_focus])
@pytest.mark.parametrize("name", NAME_FIELDS)
async def test_every_name_and_place_field_is_formatted_when_focus_changes(
    form, event, name
):
    widget = field(form, name)
    widget.value = "  maria   da  silva  "
    await event(widget)
    assert widget.value == "Maria Da Silva"


@pytest.mark.parametrize(
    "typed, shown",
    [
        ("maria", "Maria"),
        ("MARIA DA SILVA", "Maria Da Silva"),
        ("joão", "João"),
        ("são luís", "São Luís"),
        ("d'avila", "D'Avila"),
        ("ana-clara", "Ana-Clara"),
        ("Maria", "Maria"),
    ],
)
async def test_name_formatting_cases(form, typed, shown):
    widget = field(form, "PrimeiroNome")
    widget.value = typed
    await lose_focus(widget)
    assert widget.value == shown


async def test_address_is_formatted_but_keeps_numbers_and_punctuation(form):
    address = field(form, "Endereco")
    address.value = "  rua   das flores, 123 "
    await lose_focus(address)
    assert address.value.lower() == "rua das flores, 123"
    assert address.value.startswith("Rua Das Flores")


@pytest.mark.parametrize("name", NAME_FIELDS)
async def test_empty_field_stays_empty_after_focus(form, name):
    widget = field(form, name)
    widget.value = ""
    await lose_focus(widget)
    await gain_focus(widget)
    assert widget.value == ""


@pytest.mark.parametrize("name", NAME_FIELDS)
async def test_formatting_names_twice_changes_nothing(form, name):
    widget = field(form, name)
    widget.value = "maria da silva"
    await lose_focus(widget)
    await gain_focus(widget)
    assert widget.value == "Maria Da Silva"


async def test_focus_does_not_enable_the_buttons(new_customer_section, form):
    phone = field(form, "Telefone")
    await gain_focus(phone)
    await lose_focus(phone)
    assert not new_customer_section.confirm_button.enabled
    assert not new_customer_section.undo_button.enabled


# --------------------------------------------------------------------- creating
async def test_confirm_needs_every_required_field(new_customer_section, form):
    for blank in ["PrimeiroNome", "Sobrenome", "Cidade"]:
        await fill_valid(form, **{blank: ""})
        assert not new_customer_section.confirm_button.enabled, blank
    await fill_valid(form)
    assert new_customer_section.confirm_button.enabled


async def test_customer_is_written_to_the_database(new_customer_section, form, env):
    await fill_valid(form, Apelido="mari", Bairro="centro", Endereco="rua das flores")
    field(form, "Estado").value = "CE"
    new_customer_section.confirm_button.on_press()
    await settle()

    (customer,) = stored(env)
    assert customer.PrimeiroNome == "Maria"
    assert customer.Sobrenome == "Silva"
    assert customer.Apelido == "Mari"
    assert customer.Bairro == "Centro"
    assert customer.Endereco == "Rua Das Flores"
    assert customer.Telefone == "(85) 91234-5678"
    assert customer.Cidade == "Sobral"
    assert customer.Estado == "CE"


async def test_names_typed_sloppily_are_stored_formatted(new_customer_section, form, env):
    """Even when the user never left the field, so no focus event happened."""
    await fill_valid(form, PrimeiroNome="  maria  ", Sobrenome="DA   silva ")
    new_customer_section.confirm_button.on_press()
    await settle()

    (customer,) = stored(env)
    assert (customer.PrimeiroNome, customer.Sobrenome) == ("Maria", "Da Silva")


@pytest.mark.xfail(
    strict=True,
    reason="cashd-core: FmtName rejeita números, vírgulas e pontos e o Endereco "
    "(NotRequiredText) é gravado como vazio.",
)
async def test_address_with_number_is_stored(new_customer_section, form, env):
    await fill_valid(form, Endereco="rua 7, 120")
    new_customer_section.confirm_button.on_press()
    await settle()

    assert stored(env)[0].Endereco.lower() == "rua 7, 120"


async def test_form_goes_back_to_the_defaults_after_creating(new_customer_section, form):
    await fill_valid(form, Apelido="mari")
    new_customer_section.confirm_button.on_press()
    await settle()

    assert field(form, "PrimeiroNome").value == ""
    assert field(form, "Apelido").value == ""
    assert field(form, "Cidade").value == ""


async def test_buttons_are_disabled_after_creating(new_customer_section, form):
    await fill_valid(form)
    new_customer_section.confirm_button.on_press()
    await settle()

    assert not new_customer_section.confirm_button.enabled
    assert not new_customer_section.undo_button.enabled


async def test_two_customers_in_a_row(new_customer_section, form, env):
    await fill_valid(form, PrimeiroNome="maria")
    new_customer_section.confirm_button.on_press()
    await settle()
    await fill_valid(form, PrimeiroNome="joana")
    new_customer_section.confirm_button.on_press()
    await settle()

    assert [c.PrimeiroNome for c in stored(env)] == ["Maria", "Joana"]


async def test_undo_restores_the_defaults_and_writes_nothing(
    new_customer_section, form, env
):
    await fill_valid(form, Apelido="mari")
    new_customer_section.undo_button.on_press()
    await settle()

    assert field(form, "PrimeiroNome").value == ""
    assert not new_customer_section.confirm_button.enabled
    assert not new_customer_section.undo_button.enabled
    assert env.customers.count() == 0


async def test_a_refused_creation_does_not_break_the_form(
    new_customer_section, form, env
):
    await fill_valid(form, Telefone="abc")
    new_customer_section.confirm_changes(new_customer_section.confirm_button)
    await settle()
    await fill_valid(form)
    new_customer_section.confirm_button.on_press()
    await settle()

    assert env.customers.count() == 1


# ----------------------------------------------------------------------- layout
@pytest.mark.parametrize("width, columns", [(420, 2), (530, 2), (531, 3), (900, 3)])
async def test_form_has_more_columns_on_wider_windows(
    new_customer_section, window, width, columns
):
    window.size = (width, 640)
    await new_customer_section.rearrange_widgets()
    assert new_customer_section.customer_form.n_cols == columns
