from typing import Any

from sqlalchemy import (
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    mapped_column,
    relationship,
)

from cashd_core import const
from cashd_core.conf import AreaCodeNumber, ConfigRepo, DefaultCity, DefaultState

from .type import (
    REQUIRED_TYPES,
    CurrencyAmount,
    NotRequiredText,
    PhoneNumberText,
    RequiredStateAcronym,
    RequiredText,
)


class DecBase(DeclarativeBase):
    Id: Mapped[int] = mapped_column("Id", Integer, primary_key=True)

    @staticmethod
    def _display_name(name: str):
        """Wrapper to generate the *display name* of any data scalar in `self.data`."""
        return name

    @property
    def _data_columns(self):
        """Columns of this table, excluding ``Id``."""
        return {col.name: col for col in self.__table__.c if col.name != "Id"}

    @property
    def data(self) -> dict[str, Any]:
        return {
            col.name: getattr(self, col.name, None)
            for col in self._data_columns
        }

    @property
    def display_names(self) -> dict[str, str]:
        return {
            col.name: self._display_name(col.name)
            for col in self._data_columns
        }

    @property
    def types(self) -> dict[str, Any]:
        return {
            col.name: type(self._data_columns[col.name].type)
            for col in self._data_columns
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


class Customer(DecBase):
    __tablename__ = "clientes"
    SaldoTransacoes: Mapped[list["Transaction"]] = relationship()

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

    def __repr__(self):
        Id = self.Id
        Valor = f"{self.Valor / 100:.2f}"
        DataTransac = self.DataTransac
        return f"<cashd transaction {Id=}, {DataTransac=}, {Valor=}>"


def get_default_customer(cfg: ConfigRepo) -> Customer:
    """Returns a customer filled with all current default values."""
    customer = Customer(
        Telefone=f"({cfg.get(AreaCodeNumber)}) 90000-0000",
        Cidade=cfg.get(DefaultCity),
        Estado=cfg.get(DefaultState),
    )
    return customer
