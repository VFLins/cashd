
from sqlalchemy import Engine, func, select

from ..table import Customer, Transaction
from .base import FORMATTED_FULL_CUSTOMER_NAME, _DataSource, query_currency


class InactiveCustomersSource(_DataSource):
    def __init__(self, engine: Engine):
        """Provider of a paginated list of customers,

        Columns:
          :Name: Customer full name.
          :LastTransac: Date of last transaction.
          :OwedAmount: Total amount currently owed.
        """
        select_stmt = (
            select(
                FORMATTED_FULL_CUSTOMER_NAME.label("Name"),
                func.max(Transaction.DataTransac).label("LastTransac"),
                query_currency(func.sum(Transaction.Valor), label="OwedAmount"),
            )
            .join(Customer, Transaction.IdCliente == Customer.Id)
            .group_by(Customer.Id)
            .order_by(func.max(Transaction.DataTransac))
        )
        super().__init__(
            select_stmt=select_stmt,
            paginated=True,
            searchable=False,
            search_colnames=[],
            engine=engine,
        )
