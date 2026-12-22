from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from sqlalchemy import case, func, select

from cashd_core.conf import ConfigRepo
from cashd_core.data.table import Transaction

from .base import _DataSource, query_currency

if TYPE_CHECKING:
    from ..db import DB


class ReceivablesBalanceSource(_DataSource):
    sums_col = func.sum(case((Transaction.Valor > 0, Transaction.Valor)))
    deductions_col = func.sum(case((Transaction.Valor < 0, Transaction.Valor)))
    balance_col = func.sum(Transaction.Valor)

    def __init__(self, db: DB, cfg: ConfigRepo):
        """Provider of a summary of payments and purchases by time interval. This is
        set to monthly when created, but can be set to weekly or daily with
        ``update_date_format()``.

        Columns:
          :Date: Transaction date interval, might be a month, week or day.
          :Sums: Total amount of all purchases registered.
          :Deductions: Total amount of all payments registered.
          :Balance: Sums + (-Deductions).
        """
        # initial date frequency is monthlhy
        date_col = func.strftime("%Y-%m", Transaction.DataTransac).label("Date")
        select_stmt = (
            select(
                date_col,
                query_currency(self.sums_col, label="Sums"),
                query_currency(self.deductions_col, label="Deductions"),
                query_currency(self.balance_col, label="Balance"),
            )
            .group_by(date_col)
            .order_by(date_col.desc())
        )
        super().__init__(
            db=db,
            cfg=cfg,
            select_stmt=select_stmt,
            paginated=True,
            searchable=False,
            search_colnames=[],
        )

    def update_date_format(self, date_freq: Literal["m", "w", "d"]):
        date_format = "%Y-%m"
        if date_freq == "w":
            date_format = "%Y-%W"
        if date_freq == "d":
            date_format = "%Y-%m-%d"
        date_col = func.strftime(date_format, Transaction.DataTransac).label("Date")
        self._current_page = 1
        self._fetch_metadata()
        self.SELECT_STMT = (
            select(
                date_col,
                query_currency(self.sums_col, label="Sums"),
                query_currency(self.deductions_col, label="Deductions"),
                query_currency(self.balance_col, label="Balance"),
            )
            .group_by(date_col)
            .order_by(date_col.desc())
        )
