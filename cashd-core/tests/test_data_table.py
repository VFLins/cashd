"""Table models: derived data, display names, required fields and defaults."""

from datetime import date

import pytest

from cashd_core import const
from cashd_core.conf import AreaCodeNumber, DefaultCity, DefaultState
from cashd_core.data.table import (
    Customer,
    DecBase,
    Transaction,
    get_default_customer,
)
from cashd_core.data.type import (
    CurrencyAmount,
    NotRequiredText,
    PhoneNumberText,
    RequiredStateAcronym,
    RequiredText,
)


def make_customer(**kw) -> Customer:
    base = dict(
        Id=1,
        PrimeiroNome="Maria",
        Sobrenome="Silva",
        Apelido="",
        Endereco="",
        Bairro="",
        Cidade="Recife",
        Estado="PE",
        Telefone="(81) 99999-8888",
    )
    return Customer(**(base | kw))


# ------------------------------------------------------------------ data / metadata
def test_data_has_every_column_but_id():
    cols = list(Customer.__table__.c.keys())
    cols.remove("Id")
    assert list(make_customer().data) == cols
    assert "Id" not in Transaction(Valor=1).data


def test_data_returns_the_current_values():
    c = make_customer(PrimeiroNome="Ana")
    assert c.data["PrimeiroNome"] == "Ana"
    assert c.data["Apelido"] == ""


def test_data_of_an_empty_object_is_all_none():
    assert set(Customer().data.values()) == {None}


def test_types_match_the_table_columns():
    types = Customer().types
    assert types["PrimeiroNome"] is RequiredText
    assert types["Apelido"] is NotRequiredText
    assert types["Telefone"] is PhoneNumberText
    assert types["Estado"] is RequiredStateAcronym
    assert Transaction().types["Valor"] is CurrencyAmount


def test_display_names_mark_required_fields():
    names = Customer().display_names
    assert names["PrimeiroNome"] == "Primeiro Nome*"
    assert names["Endereco"] == "Endereço"
    assert names["Bairro"] == "Bairro"
    assert set(names) == set(Customer().data)


def test_transactions_use_plain_display_names():
    t = Transaction()
    assert t.display_names == {k: k for k in t.data}


def test_every_table_inherits_the_primary_key():
    for table in (Customer, Transaction):
        assert issubclass(table, DecBase)
        assert "Id" in table.__table__.primary_key.columns


# ------------------------------------------------------------------ required fields
def test_required_fieldnames():
    assert set(Customer().required_fieldnames) == {
        "PrimeiroNome",
        "Sobrenome",
        "Telefone",
        "Cidade",
        "Estado",
    }
    assert Transaction().required_fieldnames == []


def test_required_fields_are_filled():
    assert make_customer().required_fields_are_filled()
    assert not make_customer(PrimeiroNome="").required_fields_are_filled()
    assert not make_customer(Cidade=None).required_fields_are_filled()
    assert Transaction().required_fields_are_filled()  # nothing required


# ------------------------------------------------------------------ derived text
def test_fullname_without_nickname():
    assert make_customer().get_fullname() == "Maria Silva"


def test_fullname_with_nickname():
    assert make_customer(Apelido="nem").get_fullname() == "Maria Silva (Nem)"


def test_fullname_is_title_cased():
    assert make_customer(PrimeiroNome="maria", Sobrenome="da silva").get_fullname() == (
        "Maria Da Silva"
    )


def test_fullname_of_unfilled_customer_is_na():
    assert Customer().get_fullname() == const.NA_VALUE


@pytest.mark.parametrize(
    ("kw", "expected"),
    [
        ({}, "Recife/PE"),
        ({"Bairro": "Centro"}, "Centro, Recife/PE"),
        ({"Endereco": "Rua A"}, "Rua A - Recife/PE"),
        ({"Endereco": "Rua A", "Bairro": "Centro"}, "Rua A - Centro, Recife/PE"),
        ({"Bairro": None, "Endereco": None}, "Recife/PE"),
    ],
)
def test_place(kw, expected):
    assert make_customer(**kw).get_place() == expected


def test_place_of_unsaved_customer_is_na():
    assert make_customer(Id=None).get_place() == const.NA_VALUE


def test_repr_mentions_id_and_name():
    text = repr(make_customer())
    assert "Id=1" in text and "Maria Silva" in text


def test_transaction_repr_shows_value_in_currency_units():
    t = Transaction(Id=3, Valor=1234, DataTransac=date(2024, 1, 2))
    assert "12.34" in repr(t) and "Id=3" in repr(t)


# ------------------------------------------------------------------ defaults
def test_default_customer_uses_the_config(cfg):
    cfg.set(AreaCodeNumber, 81)
    cfg.set(DefaultCity, "Olinda")
    cfg.set(DefaultState, "PE")
    c = get_default_customer(cfg)
    assert (c.Cidade, c.Estado) == ("Olinda", "PE")
    assert c.Telefone == "(81) 90000-0000"
    assert c.Id is None


def test_default_customer_with_untouched_config(cfg):
    c = get_default_customer(cfg)
    assert c.Cidade == DefaultCity.default
    assert c.Estado == DefaultState.default
    assert c.Telefone.startswith(f"({AreaCodeNumber.default})")
    assert not c.required_fields_are_filled()  # names still empty


def test_default_customers_of_different_configs_are_independent(tmp_path):
    from cashd_core.conf import ConfigRepo

    a = ConfigRepo(tmp_path / "a" / "c", tmp_path / "a" / "l")
    b = ConfigRepo(tmp_path / "b" / "c", tmp_path / "b" / "l")
    a.set(DefaultCity, "Recife")
    assert get_default_customer(a).Cidade == "Recife"
    assert get_default_customer(b).Cidade == DefaultCity.default
