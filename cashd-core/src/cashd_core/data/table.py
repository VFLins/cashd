from .type import (
    REQUIRED_TYPES,
    CurrencyAmount,
    NotRequiredText,
    PhoneNumberText,
    RequiredText,
    RequiredStateAcronym,
)
from cashd_core import const, backup, prefs
from collections.abc import Generator
from datetime import datetime
from decimal import Decimal
from typing import Any, List, Self
from sqlalchemy import (
    Column,
    Date,
    DateTime,
    Engine,
    ForeignKey,
    Integer,
    insert,
    select,
    update,
    delete,
    func,
)
from sqlalchemy.orm import (
    Mapped,
    DeclarativeBase,
    relationship,
    Session,
)


class DecBase(DeclarativeBase):
    Id = Column("Id", Integer, primary_key=True)

    @staticmethod
    def _display_name(name: str):
        """Wrapper to generate the *display name* of any data scalar in `self.data`."""
        return name

    @classmethod
    def table_is_empty(cls, engine: Engine):
        """Static method that returns a boolean value indicating if the current table
        is empty. Should only be used by classes that inherit from
        `cashd_core.data.dec_base`.
        """
        with Session(engine) as ses:
            stmt = select(func.count()).select_from(cls)
            return ses.execute(stmt).scalar() == 0

    @property
    def data(self) -> dict[str, Any]:
        return {
            str(colname): getattr(self, str(colname), None)
            for colname in self.__table__.c
            if str(colname) != "Id"
        }

    @property
    def display_names(self) -> dict[str, str]:
        return {
            str(colname): self._display_name(str(colname))
            for colname in self.__table__.c
            if str(colname) != "Id"
        }

    @property
    def types(self) -> dict[str, Any]:
        return {
            str(colname): type(self.__table__.c[str(colname)].type)
            for colname in self.__table__.c
            if str(colname) != "Id"
        }

    @property
    def required_fieldnames(self) -> list[str]:
        """Names of every required fields in this table."""
        return [
            colname for colname in self.data if self.types[colname] in REQUIRED_TYPES
        ]

    def required_fields_are_filled(self) -> bool:
        """Returns a boolean value indicating if all required fields for this table
        are filled.
        """
        return all(getattr(self, col) for col in self.required_fieldnames)

    def read(self, row_id: int, engine: Engine):
        """
        Fetches one row of data from the database and loads into this instance.

        :param row_id: Primary key integer value to look for in the table.
        :param engine: `sqlalchemy.Engine` reflecting the database that will be read.

        :raises ValueError: If `row_id` is not present in the table.
        """
        cls = type(self)
        stmt = select(cls).where(cls.Id == row_id)
        with Session(bind=engine) as ses:
            res = ses.execute(stmt).first()
            if res is None:
                raise ValueError(f"{row_id=} not present in '{self.__tablename__}.Id'.")
            row = res[0]
            for col in self.__table__.columns:
                value = getattr(row, col.name, None)
                setattr(self, col.name, value)

    def clear(self):
        """Returns all dataclass fields to their defaults, and `Id=None`."""
        self.Id = None
        for name in self.data:
            default_value = self.__table__.c[name].default
            setattr(self, name, default_value)

    def fill(self, tbl_obj: Self):
        """Fills own mapped columns with the custom values provided by `tbl_obj`."""
        self.Id = tbl_obj.Id
        for name, value in tbl_obj.data.items():
            setattr(self, name, value)

    def update(self, engine: Engine):
        """If `self.Id` is defined, validates and updates the corresponding row in the
        database with it's own values.

        :raises AttributeError: If `self.Id` is None or not defined.
        """
        if not self.Id:
            raise AttributeError(f"Expected `self.Id` to be integer, got {self.Id=}.")
        cls = type(self)
        with Session(bind=engine) as ses:
            stmt = update(cls).where(cls.Id == self.Id).values(**self.data)
            ses.execute(stmt)
            ses.commit()
        self.read(row_id=self.Id, engine=engine)

    def write(self, engine: Engine):
        """Validates and adds a new row in the database with it's own data."""
        cls = type(self)
        with Session(bind=engine) as ses:
            stmt = insert(cls).values(**self.data)
            ses.execute(stmt)
            ses.commit()

    def delete(self, engine: Engine):
        """If `self.Id` is present in the database, attempts to delete it.

        :raises AttributeError: If `self.Id` is None or not defined.
        :raises sqlalchemy.exc.IntegrityError: If this deletion would leave orphaned
          foreign keys.
        """
        cls = type(self)
        with Session(bind=engine) as ses:
            stmt = delete(cls).where(cls.Id == self.Id)
            ses.execute(stmt)
            ses.commit()


class Customer(DecBase):
    __tablename__ = "clientes"
    SaldoTransacoes: Mapped[List["Transaction"]] = relationship()

    PrimeiroNome = Column("PrimeiroNome", RequiredText, nullable=False)
    Sobrenome = Column("Sobrenome", RequiredText, nullable=False)
    Apelido = Column("Apelido", NotRequiredText)
    Telefone = Column(
        "Telefone", PhoneNumberText, nullable=False, default="(99) 90000-0000"
    )
    Endereco = Column("Endereco", NotRequiredText)
    Bairro = Column("Bairro", NotRequiredText)
    Cidade = Column("Cidade", RequiredText, nullable=False)
    Estado = Column("Estado", RequiredStateAcronym, nullable=False)

    def get_transactions(self, engine: Engine) -> Generator[dict]:
        """List with selected customer's transactions, most recent first."""
        customer_id = getattr(self, "Id", None)
        if not customer_id:
            return []
        stmt = (
            select(Transaction.Id, Transaction.DataTransac, Transaction.Valor)
            .where(Transaction.IdCliente == customer_id)
            .order_by(Transaction.Id.desc())
        )
        with Session(engine) as ses:
            res = ses.execute(stmt).all()
            return (
                {
                    "id": r.Id,
                    "data": r.DataTransac,
                    "valor": f"{r.Valor/100:.2f}".replace(".", ","),
                }
                for r in res
            )

    def get_fullname(self) -> str:
        if (self.PrimeiroNome is None) or (self.Sobrenome is None):
            return const.NA_VALUE
        nome_completo = f"{self.PrimeiroNome} {self.Sobrenome}"
        if (self.Apelido != "") and (self.Apelido is not None):
            nome_completo = nome_completo + f" ({self.Apelido})"
        return nome_completo.title()

    def get_place(self) -> str:
        if self.Id is None:
            return const.NA_VALUE
        local = f"{self.Cidade}/{self.Estado}"
        if self.Bairro not in ["", None]:
            local = f"{self.Bairro}, {local}"
        if self.Endereco not in ["", None]:
            local = f"{self.Endereco} - {local}"
        return local

    def get_balance(self, engine: Engine) -> str:
        customer_id = getattr(self, "Id", None)
        if customer_id is None:
            return const.NA_VALUE
        stmt = select(func.sum(Transaction.Valor)).where(
            Transaction.IdCliente == self.Id
        )
        with Session(engine) as ses:
            value = ses.execute(stmt).scalar_one()
            if value is None:
                return "0,00"
        return f"{value/100:.2f}".replace(".", ",")

    @staticmethod
    def _display_name(name):
        match name:
            case "PrimeiroNome":
                return "Primeiro Nome*"
            case "Sobrenome":
                return "Sobrenome*"
            case "Telefone":
                return "Telefone*"
            case "Cidade":
                return "Cidade*"
            case "Estado":
                return "Estado*"
            case "Endereco":
                return "Endereço"
            case _:
                return name

    def __repr__(self):
        Id, NomeCompleto = self.Id, self.get_fullname()
        return f"<cashd customer {Id=}, {NomeCompleto=}>"


class Transaction(DecBase):
    __tablename__ = "transacoes"
    NomeCliente: Mapped["Customer"] = relationship(back_populates="SaldoTransacoes")

    IdCliente = Column("IdCliente", Integer, ForeignKey("clientes.Id"))
    CarimboTempo = Column(DateTime(timezone=True))
    DataTransac = Column("DataTransac", Date)
    Valor = Column("Valor", CurrencyAmount)  # valor em centavos

    def write(self, engine: Engine):
        super().write(engine)
        if not prefs.BackupOnTransaction.get():
            return
        remaining = prefs.TransactionsToBackup.get()
        if remaining == 1:
            backup.run(force=True)
            default = prefs.TransactionsPerBackup.get()
            prefs.TransactionsToBackup.set(default)
        else:
            prefs.TransactionsToBackup.set(remaining - 1)

    def __repr__(self):
        Id, Valor, DataTransac, IdCliente = (
            self.Id,
            Decimal(self.Valor / 100),
            self.DataTransac,
            self.IdCliente,
        )
        return f"<cashd transaction {Id=}, {IdCliente}, {DataTransac=}, {Valor=}>"


def get_default_customer() -> Customer:
    """Returns a customer filled with all current default values."""
    customer = Customer()
    customer.Telefone = f"({prefs.settings.area_code_number}) 90000-0000"
    customer.Cidade = prefs.settings.default_city
    customer.Estado = prefs.settings.default_state
    return customer
