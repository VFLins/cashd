"""Table repositories: generic CRUD plus customer and transaction specific features."""

from datetime import date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import exc

from cashd_core.conf import ConfigRepo
from cashd_core.fmt.currency import ZERO
from cashd_core.data import CustomerRepo, TransactionRepo
from cashd_core.data.repo import TableRepo
from cashd_core.data.table import Customer, Transaction, get_default_customer

from . import mock_data


def new_customer(cfg: ConfigRepo, **kw) -> Customer:
    customer = get_default_customer(cfg)
    customer.PrimeiroNome = kw.pop("PrimeiroNome", "novo")
    customer.Sobrenome = kw.pop("Sobrenome", "cliente")
    customer.Cidade = kw.pop("Cidade", "Recife")  # the default city is empty
    for k, v in kw.items():
        setattr(customer, k, v)
    return customer


@pytest.fixture
def customers(env) -> CustomerRepo:
    return env.customers


@pytest.fixture
def filled_customers(filled_env) -> CustomerRepo:
    return filled_env.customers


# ------------------------------------------------------------------ construction
def test_repos_need_a_table(env):
    with pytest.raises(TypeError):
        TableRepo(env.db.engine)


def test_generic_repo_accepts_any_table(env):
    repo = TableRepo(env.db.engine, table=Customer)
    assert repo.is_empty()


def test_specific_repos_know_their_tables(env):
    assert env.customers.table is Customer
    assert env.transactions.table is Transaction


def test_repos_share_the_env_database(filled_env):
    assert filled_env.customers.count() == mock_data.N_CUSTOMERS
    assert filled_env.transactions.count() == len(mock_data.transactions)


# ------------------------------------------------------------------ read
def test_empty_table(customers):
    assert customers.is_empty()
    assert customers.count() == 0


def test_get_returns_the_row(filled_customers):
    c = filled_customers.get(1)
    assert isinstance(c, Customer)
    assert c.Id == 1
    assert c.PrimeiroNome == mock_data.customers[0]["PrimeiroNome"].title()


def test_get_returns_a_detached_object(filled_customers):
    c = filled_customers.get(1)
    # no session is open: reading and changing attributes must not need the database
    assert c.Cidade
    c.Cidade = "Outra"
    assert filled_customers.get(1).Cidade != "Outra"


def test_get_missing_row_raises(filled_customers):
    with pytest.raises(ValueError, match="clientes"):
        filled_customers.get(99999)


def test_find_missing_row_returns_none(filled_customers):
    assert filled_customers.find(99999) is None
    assert filled_customers.find(1).Id == 1


def test_count_and_is_empty(filled_customers):
    assert filled_customers.count() == mock_data.N_CUSTOMERS
    assert not filled_customers.is_empty()


# ------------------------------------------------------------------ add
def test_add_returns_the_new_id(env, customers):
    first = customers.add(new_customer(env.cfg))
    second = customers.add(new_customer(env.cfg, PrimeiroNome="outro"))
    assert (first, second) == (1, 2)
    assert customers.count() == 2


def test_add_persists_formatted_values(env, customers):
    row_id = customers.add(
        new_customer(env.cfg, PrimeiroNome="joão", Sobrenome="da silva")
    )
    saved = customers.get(row_id)
    assert (saved.PrimeiroNome, saved.Sobrenome) == ("João", "Da Silva")


def test_add_rejects_missing_required_fields(env, customers):
    customer = get_default_customer(env.cfg)  # names are empty
    with pytest.raises(exc.StatementError):
        customers.add(customer)
    assert customers.is_empty()


def test_add_rejects_invalid_phone(env, customers):
    with pytest.raises(exc.StatementError):
        customers.add(new_customer(env.cfg, Telefone="not a phone"))
    assert customers.is_empty()


def test_add_ignores_the_object_id(env, customers):
    customer = new_customer(env.cfg)
    customer.Id = 500
    assert customers.add(customer) == 1


def test_add_transaction(filled_env):
    repo: TransactionRepo = filled_env.transactions
    tr = Transaction(IdCliente=1, DataTransac=date(1999, 12, 31), Valor=123123)
    before = repo.count()
    row_id = repo.add(tr)
    assert repo.count() == before + 1
    saved = repo.get(row_id)
    assert saved.DataTransac == date(1999, 12, 31)
    assert saved.Valor == 123123


def test_add_transaction_requires_a_value(filled_env):
    # Missing value treated as zero
    with pytest.raises(ValueError, match=ZERO):
        filled_env.transactions.add(Transaction(DataTransac=date(2000, 1, 1)))


def test_transaction_value_zero_raises(filled_env):
    with pytest.raises(ValueError, match=ZERO):
        filled_env.transactions.add(Transaction(DataTransac=date(2000, 1, 1), Valor=0))


# ------------------------------------------------------------------ update
def test_update_returns_the_formatted_row(filled_customers):
    customer = filled_customers.get(1)
    customer.PrimeiroNome = "john"
    customer.Sobrenome = "doe wilson"
    updated = filled_customers.update(customer)
    assert (updated.PrimeiroNome, updated.Sobrenome) == ("John", "Doe Wilson")
    assert filled_customers.get(1).Sobrenome == "Doe Wilson"


def test_update_touches_only_the_given_row(filled_customers):
    other_before = filled_customers.get(2).PrimeiroNome
    customer = filled_customers.get(1)
    customer.PrimeiroNome = "zzz"
    filled_customers.update(customer)
    assert filled_customers.get(2).PrimeiroNome == other_before


def test_update_without_id_raises(env, customers):
    # Id is None when not set, raises TypeError because expects integer
    with pytest.raises(TypeError):
        customers.update(new_customer(env.cfg))


def test_update_rejects_invalid_data_and_keeps_the_row(filled_customers):
    customer = filled_customers.get(1)
    previous = customer.PrimeiroNome
    customer.PrimeiroNome = ""
    with pytest.raises(exc.StatementError):
        filled_customers.update(customer)
    assert filled_customers.get(1).PrimeiroNome == previous


def test_update_of_a_missing_row_raises(env, customers):
    customer = new_customer(env.cfg)
    customer.Id = 12345
    with pytest.raises(ValueError):
        customers.update(customer)


# ------------------------------------------------------------------ delete
def test_delete(filled_customers):
    filled_customers.delete(1)
    assert filled_customers.find(1) is None
    assert filled_customers.count() == mock_data.N_CUSTOMERS - 1


def test_delete_missing_row_is_a_noop(filled_customers):
    filled_customers.delete(99999)
    assert filled_customers.count() == mock_data.N_CUSTOMERS


# ------------------------------------------------------------------ customers
def test_balance_is_the_sum_of_transactions(filled_customers):
    for customer_id in (1, 2, 17, mock_data.N_CUSTOMERS):
        assert filled_customers.balance(customer_id) == mock_data.balance_of(
            customer_id
        )


def test_balance_of_customer_without_transactions_is_zero(env, customers):
    row_id = customers.add(new_customer(env.cfg))
    assert customers.balance(row_id) == 0


def test_balance_follows_new_transactions(filled_env):
    customers, transactions = filled_env.customers, filled_env.transactions
    before = customers.balance(1)
    transactions.add(Transaction(IdCliente=1, DataTransac=date.today(), Valor=-500))
    assert customers.balance(1) == before - 500


def test_customer_transactions_are_listed_latest_first(filled_customers):
    rows = filled_customers.transactions(1)
    assert len(rows) == mock_data.TRANSACTIONS_PER_CUSTOMER
    assert [r["Id"] for r in rows] == sorted((r["Id"] for r in rows), reverse=True)
    assert set(rows[0]) == {"Id", "DataTransac", "Valor"}


def test_transactions_of_unknown_customer_is_empty(filled_customers):
    assert filled_customers.transactions(99999) == []


# ------------------------------------------------------------------ on_add callback
def test_before_add_is_called_with_the_added_object(env):
    seen = []
    repo = TransactionRepo(env.db.engine, before_add=seen.append)
    tr = Transaction(IdCliente=1, DataTransac=date.today(), Valor=100)
    repo.add(tr)
    assert seen == [tr]


def test_before_add_runs_before_the_commit(env):
    repo_ref = {}
    visible = []

    def check(_):
        visible.append(repo_ref["repo"].count())

    repo = repo_ref["repo"] = TransactionRepo(env.db.engine, before_add=check)
    repo.add(Transaction(IdCliente=1, DataTransac=date.today(), Valor=100))
    assert visible == [0]
    check(None)
    assert visible == [0, 1]


def test_after_add_is_called_with_the_added_object(env):
    seen = []
    repo = TransactionRepo(env.db.engine, after_add=seen.append)
    tr = Transaction(IdCliente=1, DataTransac=date.today(), Valor=100)
    repo.add(tr)
    assert seen == [tr]


def test_after_add_runs_after_the_commit(env):
    repo_ref = {}
    visible = []

    def check(_):
        visible.append(repo_ref["repo"].count())

    repo = repo_ref["repo"] = TransactionRepo(env.db.engine, after_add=check)
    repo.add(Transaction(IdCliente=1, DataTransac=date.today(), Valor=100))
    assert visible == [1]


def test_after_add_is_not_called_when_the_insert_fails(env):
    seen = []
    repo = TransactionRepo(env.db.engine, after_add=seen.append)
    with pytest.raises(exc.StatementError):
        repo.add(Transaction(DataTransac=date.today()))  # no value
    assert seen == []


def test_transaction_repo_works_without_callback(env):
    repo = TransactionRepo(env.db.engine)
    assert repo.add(Transaction(IdCliente=1, DataTransac=date.today(), Valor=1)) == 1


def test_error_in_after_add_propagates_but_the_row_is_kept(env):
    def boom(_):
        raise RuntimeError("callback failed")

    repo = TransactionRepo(env.db.engine, after_add=boom)
    with pytest.raises(RuntimeError):
        repo.add(Transaction(IdCliente=1, DataTransac=date.today(), Valor=1))
    assert repo.count() == 1  # the commit already happened
