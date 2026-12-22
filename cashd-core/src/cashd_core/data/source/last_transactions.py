from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import select

from cashd_core.conf import ConfigRepo
from cashd_core.data.table import Customer, Transaction

from .base import FORMATTED_FULL_CUSTOMER_NAME, _DataSource, query_currency

if TYPE_CHECKING:
    from ..db import DB


class LastTransactionsSource(_DataSource):
    def __init__(self, db: DB, cfg: ConfigRepo):
        """Provider of a paginated list of transactions, ordered from last to first.

        Columns:
          :Data: Transaction date
          :Cliente: Customer full name
          :Valor: Transaction amount
        """
        select_stmt = (
            select(
                Transaction.DataTransac.label("Data"),
                FORMATTED_FULL_CUSTOMER_NAME.label("Nome"),
                query_currency(Transaction.Valor, label="Valor"),
            )
            .join(Customer, Transaction.IdCliente == Customer.Id)
            .order_by(Transaction.Id.desc())
        )
        super().__init__(
            db=db,
            cfg=cfg,
            select_stmt=select_stmt,
            paginated=True,
            searchable=False,
            search_colnames=[],
        )
