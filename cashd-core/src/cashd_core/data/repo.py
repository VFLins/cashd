from collections.abc import Callable
from typing import ClassVar, Generic, TypeVar

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.orm import Session

from .table import Customer, DecBase, Transaction

TableT = TypeVar("TableT", bound=DecBase)


class TableRepo(Generic[TableT]):
    table: ClassVar[type[DecBase]]  # default value in subclasses

    def __init__(self, db: "DB", table: type[TableT] | None = None):
        self.db = db
        self.table = table or type(self).table
        if not hasattr(self, "table"):
            raise TypeError("Could not define a `table` for this repository.")

    def get(self, row_id: int) -> TableT:
        """Fetch one row of data from the table.

        :param row_id: Primary key integer value to look for in the table.

        :returns: An object descendant from ``cashd_core.data.table.DecBase`` with row
          data from the PK ``row_id``.
        :raises ValueError: If `row_id` is not present in the table.
        """
        with Session(self.db.engine) as ses:
            row = ses.get(self.table, id)
            if row is None:
                raise ValueError(f"{row_id=} not in '{self.table.__tablename__}.Id'.")
            ses.expunge(row)  # stop tracking the object
            return row

    def find(self, row_id: int) -> TableT | None:
        """Fetch one row of data from the table without raising.

        :param row_id: Primary key integer value to look for in the table.

        :returns: A table object with row data from the PK ``row_id``.
        """
        try:
            return self.get(row_id)
        except ValueError:
            return None

    def count(self) -> int:
        """Amount of rows in the table."""
        with Session(self.db.engine) as ses:
            stmt = select(func.count()).select_from(self.table)
            return ses.execute(stmt).scalar_one()

    def is_empty(self) -> bool:
        """Tests wether the table is empty."""
        return self.count() == 0

    def add(self, obj: TableT) -> int:
        """Add a row of data to the table.

        :param obj: A corresponding Table object containing the data.
        """
        self._before_add(obj)
        with Session(self.db.engine) as ses:
            row_id = ses.execute(insert(self.table).values(**obj.data).returning(self.table.Id))
            ses.commit()
            self._after_add(obj)
            return row_id

    def update(self, obj: TableT) -> TableT:
        """Update a table object in the database.

        :param obj: A corresponding Table object containing the data.

        :returns: A table object formatted by the database.
        :raises AttributeError: If `obj.Id` is not valid.
        """
        if not obj.Id:
            raise AttributeError(f"Esperado `obj.Id` inteiro, recebido {obj.Id=}.")
        with Session(self.db.engine) as ses:
            ses.execute(
                update(self.table).where(self.table.Id == obj.Id).values(**obj.data)
            )
            ses.commit()
        return self.get(obj.Id)

    def delete(self, row_id: int):
        """Delete a row in the table.

        :param row_id: Primary key integer value to look for in the table.
        """
        with Session(self.db.engine) as ses:
            ses.execute(delete(self.table).where(self.table.Id == row_id))
            ses.commit()

    def _before_add(self, obj: TableT) -> None: ...
    """Code run before a row is added to the table."""

    def _after_add(self, obj: TableT) -> None: ...
    """Code run after a row is added to the table."""


_REGISTRY: dict[type[DecBase], type[TableRepo]] = {}


def repository_for(table: type[DecBase]):
    def deco(repo_cls):
        _REGISTRY[table] = repo_cls
        return repo_cls

    return deco


@repository_for(Customer)
class CustomerRepo(TableRepo[Customer]):
    """Create a repository of Customer data handlers."""
    table = Customer

    def balance(self, row_id: int) -> int:
        """Get the amount owed by a customer."""
        stmt = (
            select(func.coalesce(func.sum(Transaction.Valor), 0))
            .where(Transaction.IdCliente == row_id)
        )
        with Session(self.db.engine) as ses:
            return ses.execute(stmt).scalar_one()

    def transactions(self, customer_id: int) -> list[dict]:
        """Get a list of all transactions performed by this customer."""
        stmt = (
            select(Transaction.Id, Transaction.DataTransac, Transaction.Valor)
            .where(Transaction.IdCliente == customer_id)
            .order_by(Transaction.Id.desc())
        )
        with Session(self.db.engine) as ses:
            return [r._asdict() for r in ses.execute(stmt)]


@repository_for(Transaction)
class TransactionRepo(TableRepo[Transaction]):
    """Create a repository of Transaction data handlers."""
    table = Transaction

    def __init__(
        self, db, table=None, on_added: Callable[[Transaction], None] | None = None
    ):
        super().__init__(db, table)
        self._on_added = on_added

    def _after_add(self, obj: Transaction) -> None:
        if self._on_added:
            self._on_added(obj)
