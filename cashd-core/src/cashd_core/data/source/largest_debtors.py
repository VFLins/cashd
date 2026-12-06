
from .base import _DataSource, FORMATTED_FULL_CUSTOMER_NAME, query_currency
from ..table import tbl_transacoes, tbl_clientes
from sqlalchemy import Engine, select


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
                query_currency(func.sum(tbl_transacoes.Valor), label="OwedAmount"),
            )
            .join(tbl_clientes, tbl_transacoes.IdCliente == tbl_clientes.Id)
            .group_by(tbl_clientes.Id)
            .order_by(func.sum(tbl_transacoes.Valor).desc())
        )
        super().__init__(
            select_stmt=select_stmt,
            paginated=True,
            searchable=False,
            search_colnames=[],
            engine=engine,
        )

