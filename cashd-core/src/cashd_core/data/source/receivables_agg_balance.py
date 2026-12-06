
from .base import _DataSource, FORMATTED_FULL_CUSTOMER_NAME, query_currency
from ..table import tbl_clientes, tbl_transacoes
from sqlalchemy import Engine, select, func, case
from sqlalchemy.sql.functions import coalesce
from typing import Literal


class AggregatedAmountSource(_DataSource):
    sums_col = coalesce(
        func.sum(case((tbl_transacoes.Valor > 0, tbl_transacoes.Valor))), 0
    )
    deductions_col = coalesce(
        func.sum(case((tbl_transacoes.Valor < 0, tbl_transacoes.Valor))), 0
    )

    def __init__(self, engine: Engine = DB_ENGINE):
        """Provider of a summary of payments and purchases by time interval, ordered
        from latest to earliest. This is set to monthly when created, but can be set
        to weekly or daily with ``update_date_format()``.

        Columns:
          :Date: Transaction date interval, might be a month, week or day.
          :Sums: Total amount of all purchases registered.
          :Deductions: Total amount of all payments registered.
          :AcumBalance: Sums + (-Deductions) accumulated over time.
        """
        date_col = func.strftime("%Y-%m", tbl_transacoes.DataTransac).label("Date")
        acum_balance_col = query_currency(
            func.sum(self.sums_col + self.deductions_col).over(order_by=date_col.asc()),
            label="AcumBalance",
        )
        select_stmt = (
            select(
                date_col,
                query_currency(self.sums_col, label="Sums"),
                query_currency(self.deductions_col, label="Deductions"),
                acum_balance_col,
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
        acum_balance_col = query_currency(
            func.sum(self.sums_col + self.deductions_col).over(order_by=date_col.asc()),
            label="AcumBalance",
        )
        self.SELECT_STMT = (
            select(
                date_col,
                query_currency(self.sums_col, label="Sums"),
                query_currency(self.deductions_col, label="Deductions"),
                acum_balance_col,
            )
            .group_by(date_col)
            .order_by(date_col.desc())
        )
