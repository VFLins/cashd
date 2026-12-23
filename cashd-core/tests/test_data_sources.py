"""Data sources: pagination, search and the content of every shipped source.

Page size is set through the `rows_per_page` fixture, see `conftest.py`.
"""

from datetime import datetime
from decimal import Decimal

import pytest

from cashd_core import CashdEnv
from cashd_core.conf import RowsPerPage
from cashd_core.data.source import (
    CustomerListSource,
    InactiveCustomersSource,
    LargestDebtorsSource,
    LastTransactionsSource,
    ReceivablesAggBalanceSource,
    ReceivablesBalanceSource,
)
from cashd_core.data.source.base import _DataSource, query_currency

from . import mock_data

N = mock_data.N_CUSTOMERS


def to_cents(text: str) -> int:
    """'1.234,56' style text (here '1234,56') to cents."""
    return int(Decimal(text.replace(",", ".")) * 100)


TOTAL = sum(t["Valor"] for t in mock_data.transactions)
SUMS = sum(t["Valor"] for t in mock_data.transactions if t["Valor"] > 0)
DEDUCTIONS = sum(t["Valor"] for t in mock_data.transactions if t["Valor"] < 0)


@pytest.fixture
def db_cfg(filled_env: CashdEnv):
    return filled_env.db, filled_env.cfg


# ------------------------------------------------------------------ customer list
def test_customer_list_columns_and_size(db_cfg, rows_per_page):
    db, cfg = db_cfg
    source = CustomerListSource(db=db, cfg=cfg)
    assert source.nrows == N
    assert source.current_data[0]._fields == ("Id", "Name", "Place")
    assert len(source.current_data) == 10


def test_customer_list_is_ordered_by_id(db_cfg, rows_per_page):
    db, cfg = db_cfg
    rows = CustomerListSource(db=db, cfg=cfg).get_data_slice()
    assert [r.Id for r in rows] == list(range(1, N + 1))


def test_customer_name_and_place_format(db_cfg, rows_per_page):
    db, cfg = db_cfg
    first = CustomerListSource(db=db, cfg=cfg).current_data[0]
    c = mock_data.customers[0]
    assert first.Name.startswith(f"1, {c['PrimeiroNome']} {c['Sobrenome']}")
    assert first.Place == f"{c['Bairro']}, {c['Cidade']}/PE"


def test_customer_name_includes_nickname(db_cfg, rows_per_page):
    db, cfg = db_cfg
    nicknamed = [i for i, c in enumerate(mock_data.customers, 1) if c["Apelido"]]
    assert nicknamed, "mock data should have at least one nickname"
    rows = {r.Id: r for r in CustomerListSource(db=db, cfg=cfg).get_data_slice()}
    nick = mock_data.customers[nicknamed[0] - 1]["Apelido"]
    assert f"({nick})" in rows[nicknamed[0]].Name


def test_flags(db_cfg, rows_per_page):
    db, cfg = db_cfg
    source = CustomerListSource(db=db, cfg=cfg)
    assert source.is_paginated() and source.is_searchable()


# ------------------------------------------------------------------ pagination
def test_page_indexes_on_the_first_page(db_cfg, rows_per_page):
    db, cfg = db_cfg
    source = CustomerListSource(db=db, cfg=cfg)
    assert source.current_page == 1
    assert (source.min_idx, source.max_idx) == (0, 10)


def test_next_and_previous_page(db_cfg, rows_per_page):
    db, cfg = db_cfg
    source = CustomerListSource(db=db, cfg=cfg)
    first_page = source.current_data
    source.fetch_next_page()
    assert source.current_page == 2
    assert (source.min_idx, source.max_idx) == (10, 20)
    assert source.current_data[0].Id == 11
    source.fetch_previous_page()
    assert source.current_page == 1
    assert source.current_data == first_page


def test_previous_page_on_the_first_page_is_a_noop(db_cfg, rows_per_page):
    db, cfg = db_cfg
    source = CustomerListSource(db=db, cfg=cfg)
    source.fetch_previous_page()
    assert source.current_page == 1


def test_next_page_on_the_last_page_is_a_noop(db_cfg, rows_per_page):
    db, cfg = db_cfg
    source = CustomerListSource(db=db, cfg=cfg)
    for _ in range(20):
        source.fetch_next_page()
    assert source.current_page == N // 10
    assert source.max_idx == source.nrows == N
    assert len(source.current_data) == 10


def test_last_partial_page(db_cfg, rows_per_page):
    db, cfg = db_cfg
    rows_per_page(15)  # 40 rows: 15 + 15 + 10
    source = CustomerListSource(db=db, cfg=cfg)
    source.fetch_next_page()
    source.fetch_next_page()
    assert source.current_page == 3
    assert (source.min_idx, source.max_idx) == (30, N)
    assert len(source.current_data) == 10


def test_page_larger_than_data(db_cfg, rows_per_page):
    db, cfg = db_cfg
    rows_per_page(1000)
    source = CustomerListSource(db=db, cfg=cfg)
    assert len(source.current_data) == N
    source.fetch_next_page()
    assert source.current_page == 1


def test_rows_per_page_is_read_when_needed(db_cfg, rows_per_page):
    db, cfg = db_cfg
    source = CustomerListSource(db=db, cfg=cfg)
    rows_per_page(5)
    assert source.rows_per_page == 5
    assert len(source.current_data) == 5


def test_pages_cover_every_row_exactly_once(db_cfg, rows_per_page):
    db, cfg = db_cfg
    source = CustomerListSource(db=db, cfg=cfg)
    ids = []
    for _ in range(N // 10):
        ids += [r.Id for r in source.current_data]
        source.fetch_next_page()
    assert ids == list(range(1, N + 1))


# ------------------------------------------------------------------ search
def test_search_filters_rows(db_cfg, rows_per_page):
    db, cfg = db_cfg
    source = CustomerListSource(db=db, cfg=cfg)
    name = mock_data.customers[0]["PrimeiroNome"]
    source.search_text = name
    assert 0 < source.nrows <= N
    assert all(name.lower() in (r.Name + r.Place).lower() for r in source.current_data)
    assert source.search_text == name


def test_search_with_several_keywords_requires_all(db_cfg, rows_per_page):
    db, cfg = db_cfg
    source = CustomerListSource(db=db, cfg=cfg)
    c = mock_data.customers[0]
    source.search_text = c["PrimeiroNome"]
    one_word = source.nrows
    source.search_text = f"{c['PrimeiroNome']} {c['Sobrenome']}"
    assert 0 < source.nrows <= one_word


def test_search_without_matches(db_cfg, rows_per_page):
    db, cfg = db_cfg
    source = CustomerListSource(db=db, cfg=cfg)
    source.search_text = "zzzzzz"
    assert source.nrows == 0
    assert source.current_data == []


def test_clearing_the_search_restores_all_rows(db_cfg, rows_per_page):
    db, cfg = db_cfg
    source = CustomerListSource(db=db, cfg=cfg)
    source.search_text = "zzzzzz"
    source.search_text = ""
    assert source.nrows == N


def test_search_is_case_insensitive(db_cfg, rows_per_page):
    db, cfg = db_cfg
    source = CustomerListSource(db=db, cfg=cfg)
    name = mock_data.customers[0]["PrimeiroNome"]
    source.search_text = name.upper()
    upper = source.nrows
    source.search_text = name.lower()
    assert source.nrows == upper > 0


def test_search_text_with_sql_wildcards_and_quotes_is_safe(db_cfg, rows_per_page):
    db, cfg = db_cfg
    source = CustomerListSource(db=db, cfg=cfg)
    for text in ["'; drop table clientes; --", '"', "%", "_"]:
        source.search_text = text
    assert source.nrows >= 0
    source.search_text = ""
    assert source.nrows == N


def test_search_resets_to_the_first_page(db_cfg, rows_per_page):
    db, cfg = db_cfg
    """Searching from a later page must not leave the source on a page that no longer
    exists."""
    source = CustomerListSource(db=db, cfg=cfg)
    source.fetch_next_page()
    source.fetch_next_page()
    source.search_text = mock_data.customers[0]["PrimeiroNome"]
    assert source.current_page == 1
    assert source.min_idx == 0
    assert len(source.current_data) == min(source.nrows, 10) > 0


# ------------------------------------------------------------------ data slices
def test_data_slice_full_and_range(db_cfg, rows_per_page):
    db, cfg = db_cfg
    source = CustomerListSource(db=db, cfg=cfg)
    assert len(source.get_data_slice()) == N
    assert [r.Id for r in source.get_data_slice((2, 5))] == [3, 4, 5]


def test_data_slice_reversed_range(db_cfg, rows_per_page):
    db, cfg = db_cfg
    source = CustomerListSource(db=db, cfg=cfg)
    forward = [r.Id for r in source.get_data_slice((2, 5))]
    backward = [r.Id for r in source.get_data_slice((5, 2))]
    assert backward == forward[::-1]


# ------------------------------------------------------------------ not searchable
def test_not_searchable_source_ignores_search(db_cfg, rows_per_page):
    db, cfg = db_cfg
    source = ReceivablesBalanceSource(db=db, cfg=cfg)
    assert not source.is_searchable()
    with pytest.raises(AttributeError):
        source._search_text
    assert source.search_text == ""
    source.search_text = "something"
    assert source.search_text == ""


# ------------------------------------------------------------------ base class rules
def test_searchable_source_needs_search_columns(db_cfg, rows_per_page):
    db, cfg = db_cfg
    from sqlalchemy import select

    from cashd_core.data.table import Customer

    stmt = select(Customer.Id.label("Id"))
    with pytest.raises(ValueError, match="at least one"):
        _DataSource(
            db=db,
            cfg=cfg,
            select_stmt=stmt,
            searchable=True,
            search_colnames=[]
        )
    with pytest.raises(ValueError, match="present in"):
        _DataSource(
            db=db,
            cfg=cfg,
            select_stmt=stmt,
            searchable=True,
            search_colnames=["Other"]
        )


def test_source_without_pagination(db_cfg, rows_per_page):
    db, cfg = db_cfg
    from sqlalchemy import select

    from cashd_core.data.table import Customer

    source = _DataSource(
        db=db,
        cfg=cfg,
        select_stmt=select(Customer.Id.label("Id")),
        paginated=False
    )
    assert not source.is_paginated()
    assert source.nrows == N
    assert len(source.current_data) == N  # no limit applied
    with pytest.raises(AttributeError):
        _ = source.current_page


def test_query_currency_formats_cents():
    from sqlalchemy import create_engine, literal, select

    engine = create_engine("sqlite://")
    with engine.connect() as conn:
        value = lambda *a, **k: conn.execute(select(query_currency(*a, **k))).scalar()
        assert value(literal(123456)) == "1234,56"
        assert value(literal(5)) == "0,05"
        assert value(literal(-250)) == "-2,50"
        assert value(literal(123456), decimal_sep=".") == "1234.56"
        assert value(literal(7), convert_decimal=False) == "7,00"


# ------------------------------------------------------------------ receivables
def test_receivables_balance_totals(db_cfg, rows_per_page):
    db, cfg = db_cfg
    rows = ReceivablesBalanceSource(db=db, cfg=cfg).get_data_slice()
    assert rows[0]._fields == ("Date", "Sums", "Deductions", "Balance")
    assert sum(to_cents(r.Sums) for r in rows) == SUMS
    assert sum(to_cents(r.Deductions) for r in rows) == DEDUCTIONS
    assert sum(to_cents(r.Balance) for r in rows) == TOTAL


def test_receivables_are_ordered_from_latest_to_earliest(db_cfg, rows_per_page):
    db, cfg = db_cfg
    dates = [r.Date for r in ReceivablesBalanceSource(db=db, cfg=cfg).get_data_slice()]
    assert dates == sorted(dates, reverse=True)


@pytest.mark.parametrize(
    ("freq", "fmt"), [("m", "%Y-%m"), ("w", "%Y-%W"), ("d", "%Y-%m-%d")]
)
@pytest.mark.parametrize("source_cls", [ReceivablesBalanceSource, ReceivablesAggBalanceSource])
def test_date_format_of_each_frequency(db_cfg, rows_per_page, source_cls, freq, fmt):
    db, cfg = db_cfg
    source = source_cls(db=db, cfg=cfg)
    source.update_date_format(freq)
    datetime.strptime(source.current_data[0].Date, fmt)


@pytest.mark.parametrize("source_cls", [ReceivablesBalanceSource, ReceivablesAggBalanceSource])
def test_higher_frequency_means_more_rows(db_cfg, rows_per_page, source_cls):
    db, cfg = db_cfg
    source = source_cls(db=db, cfg=cfg)
    n_m = source.nrows
    source.update_date_format("w")
    n_w = source.nrows
    source.update_date_format("d")
    n_d = source.nrows
    assert n_m < n_w <= n_d


def test_changing_frequency_resets_the_page(filled_env, rows_per_page):
    source = CustomerListSource(db=filled_env.db, cfg=filled_env.cfg)
    source.update_date_format("d")
    source.fetch_next_page()
    assert source.current_page == 2
    source.update_date_format("m")
    assert source.current_page == 1
    assert source.nrows == len(source.get_data_slice())


def test_aggregated_balance_accumulates_over_time(db_cfg, rows_per_page):
    db, cfg = db_cfg
    source = ReceivablesAggBalanceSource(db=db, cfg=cfg)
    rows = source.get_data_slice()
    assert rows[0]._fields == ("Date", "Sums", "Deductions", "AcumBalance")
    assert to_cents(rows[0].AcumBalance) == TOTAL  # latest date holds everything
    running = 0
    for row in reversed(rows):  # earliest first
        running += to_cents(row.Sums) + to_cents(row.Deductions)
        assert to_cents(row.AcumBalance) == running


def test_base_sources_ignore_date_format_updates(db_cfg, rows_per_page):
    db, cfg = db_cfg
    source = CustomerListSource(db=db, cfg=cfg)
    source.update_date_format("d")  # no-op
    assert source.nrows == N


# ------------------------------------------------------------------ rankings
def test_largest_debtors_are_ordered_by_owed_amount(db_cfg, rows_per_page):
    db, cfg = db_cfg
    rows = LargestDebtorsSource(db=db, cfg=cfg).get_data_slice()
    assert rows[0]._fields == ("Name", "OwedAmount")
    owed = [to_cents(r.OwedAmount) for r in rows]
    assert owed == sorted(owed, reverse=True)
    expected = sorted((mock_data.balance_of(i) for i in range(1, N + 1)), reverse=True)
    assert owed == expected


def test_inactive_customers_are_ordered_by_last_transaction(db_cfg, rows_per_page):
    db, cfg = db_cfg
    rows = InactiveCustomersSource(db=db, cfg=cfg).get_data_slice()
    assert rows[0]._fields == ("Name", "LastTransac", "OwedAmount")
    dates = [r.LastTransac for r in rows]
    assert dates == sorted(dates)
    assert len(rows) == N


def test_last_transactions(db_cfg, rows_per_page):
    db, cfg = db_cfg
    source = LastTransactionsSource(db=db, cfg=cfg)
    rows = source.get_data_slice()
    assert rows[0]._fields == ("Data", "Nome", "Valor")
    assert len(rows) == len(mock_data.transactions)
    assert to_cents(rows[0].Valor) == mock_data.transactions[-1]["Valor"]  # latest first


def test_sources_of_an_empty_database(env, rows_per_page):
    for cls in (
        CustomerListSource,
        InactiveCustomersSource,
        LargestDebtorsSource,
        LastTransactionsSource,
        ReceivablesBalanceSource,
        ReceivablesAggBalanceSource,
    ):
        source = cls(db=env.db, cfg=env.cfg)
        assert source.nrows == 0
        assert source.current_data == []
        source.fetch_next_page()
        assert source.current_page == 1
