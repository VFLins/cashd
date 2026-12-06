
from .base import _DataSource, FORMATTED_FULL_CUSTOMER_NAME,
from ..table import tbl_clientes, tbl_transacoes
from sqlalchemy import Engine, select, func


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
                func.max(tbl_transacoes.DataTransac).label("LastTransac"),
                query_currency(func.sum(tbl_transacoes.Valor), label="OwedAmount"),
            )
            .join(tbl_clientes, tbl_transacoes.IdCliente == tbl_clientes.Id)
            .group_by(tbl_clientes.Id)
            .order_by(func.max(tbl_transacoes.DataTransac))
        )
        super().__init__(
            select_stmt=select_stmt,
            paginated=True,
            searchable=False,
            search_colnames=[],
            engine=engine,
        )

