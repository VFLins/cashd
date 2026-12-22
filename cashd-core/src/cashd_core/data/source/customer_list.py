from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import select

from cashd_core.conf import ConfigRepo

from ..table import Customer
from .base import (
    FORMATTED_FULL_CUSTOMER_LOCATION,
    FORMATTED_FULL_CUSTOMER_NAME,
    _DataSource,
)

if TYPE_CHECKING:
    from ..db import DB


class CustomerListSource(_DataSource):
    def __init__(self, db: DB, cfg: ConfigRepo):
        """Provider of a list of searchable and paginated list of customers, ordered
        by customer ID.

        Columns:
          :Id: Customer Id
          :Name: Customer full name
          :Place: Customer full location info
        """
        select_stmt = select(
            Customer.Id.label("Id"),
            FORMATTED_FULL_CUSTOMER_NAME.label("Name"),
            FORMATTED_FULL_CUSTOMER_LOCATION.label("Place"),
        )
        super().__init__(
            db=db,
            cfg=cfg,
            select_stmt=select_stmt,
            paginated=True,
            searchable=True,
            search_colnames=["Name", "Place"],
        )
