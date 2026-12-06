
from .base import _DataSource, FORMATTED_FULL_CUSTOMER_NAME, query_currency
from ..table import tbl_transacoes, tbl_clientes
from sqlalchemy import Engine, select


class LastTransactionsSource(_DataSource):
    def __init__(self, engine: Engine):
        """Provider of a paginated list of transactions, ordered from last to first.

        Columns:
          :Data: Transaction date
          :Cliente: Customer full name
          :Valor: Transaction amount
        """
        select_stmt = (
            select(
                tbl_transacoes.DataTransac.label("Data"),
                FORMATTED_FULL_CUSTOMER_NAME.label("Nome"),
                query_currency(tbl_transacoes.Valor, label="Valor"),
            )
            .join(tbl_clientes, tbl_transacoes.IdCliente == tbl_clientes.Id)
            .order_by(tbl_transacoes.Id.desc())
        )
        super().__init__(
            select_stmt,
            paginated=True,
            searchable=False,
            search_colnames=[],
            engine=engine,
        )
