
from .base import _DataSource, FORMATTED_FULL_CUSTOMER_NAME, query_currency
from ..table import tbl_clientes, tbl_transacoes
from sqlalchemy import Engine, select, func, case
from typing import Literal


class ReceivablesBalanceSource(_DataSource):
    sums_col = func.sum(case((tbl_transacoes.Valor > 0, tbl_transacoes.Valor)))
    deductions_col = func.sum(case((tbl_transacoes.Valor < 0, tbl_transacoes.Valor)))
    balance_col = func.sum(tbl_transacoes.Valor)

    def __init__(self, engine: Engine):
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
        date_col = func.strftime("%Y-%m", tbl_transacoes.DataTransac).label("Date")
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
            select_stmt=select_stmt,
            paginated=True,
            searchable=False,
            search_colnames=[],
            engine=engine,
        )

    def update_date_format(self, date_freq: Literal["m", "w", "d"]):
        date_format = "%Y-%m"
        if date_freq == "w":
            date_format = "%Y-%W"
        if date_freq == "d":
            date_format = "%Y-%m-%d"
        date_col = func.strftime(date_format, tbl_transacoes.DataTransac).label("Date")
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


