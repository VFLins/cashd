from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import func, select

from cashd_core.conf import ConfigRepo
from cashd_core.data.table import Customer, Transaction

from .base import FORMATTED_FULL_CUSTOMER_NAME, _DataSource, query_currency

if TYPE_CHECKING:
    from ..db import DB


class LargestDebtorsSource(_DataSource):
    def __init__(self, db: DB, cfg: ConfigRepo):
        """Provider of a paginated list of customers, ordered from highest owed amount
        to lowest.

        Columns:
          :Name: Customer full name.
          :LastTransac: Date of last transaction performed by the customer.
          :OwedAmount: Total amount owed by the customer.
        """
        select_stmt = (
            select(
                FORMATTED_FULL_CUSTOMER_NAME.label("Name"),
                query_currency(func.sum(Transaction.Valor), label="OwedAmount"),
            )
            .join(Customer, Transaction.IdCliente == Customer.Id)
            .group_by(Customer.Id)
            .order_by(func.sum(Transaction.Valor).desc())
        )
        super().__init__(
            db=db,
            cfg=cfg,
            select_stmt=select_stmt,
            paginated=True,
            searchable=False,
            search_colnames=[],
        )
