from sqlalchemy import Engine, func, select

from ..table import Customer, Transaction
from .base import FORMATTED_FULL_CUSTOMER_NAME, _DataSource, query_currency


class LargestDebtorsSource(_DataSource):
    def __init__(self, engine: Engine):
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
            select_stmt=select_stmt,
            paginated=True,
            searchable=False,
            search_colnames=[],
            engine=engine,
        )
