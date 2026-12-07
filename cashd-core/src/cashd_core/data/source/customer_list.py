from .base import (
    _DataSource,
    FORMATTED_FULL_CUSTOMER_NAME,
    FORMATTED_FULL_CUSTOMER_LOCATION,
)
from ..table import tbl_clientes
from sqlalchemy import Engine, select


class CustomerListSource(_DataSource):
    def __init__(self, engine: Engine):
        """Provider of a list of searchable and paginated list of customers, ordered
        by customer ID.

        Columns:
          :Id: Customer Id
          :Name: Customer full name
          :Place: Customer full location info
        """
        select_stmt = select(
            tbl_clientes.Id.label("Id"),
            FORMATTED_FULL_CUSTOMER_NAME.label("Name"),
            FORMATTED_FULL_CUSTOMER_LOCATION.label("Place"),
        )
        super().__init__(
            select_stmt=select_stmt,
            paginated=True,
            searchable=True,
            search_colnames=["Name", "Place"],
            engine=engine,
        )
