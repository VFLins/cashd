
from typing import Any, List
from sqlalchemy import (
    Column,
    Engine,
    ForeignKey,
    Integer,
    select,
    func,
)
from sqlalchemy.orm import (
    Mapped,
    DeclarativeBase,
    relationship,
    Session,
)


class dec_base(DeclarativeBase):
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
            colname: getattr(self, colname, None)
            for colname in self.__table__.c.keys()
            if colname != "Id"
        }

    @property
    def display_names(self) -> dict[str, Any]:
        return {
            colname: self._display_name(colname)
            for colname in self.__table__.c.keys()
            if colname != "Id"
        }

    @property
    def types(self) -> dict[str, Any]:
        return {
            colname: type(self.__table__.c[colname].type)
            for colname in self.__table__.c.keys()
            if colname != "Id"
        }

    @property
    def required_fieldnames(self) -> List[str]:
        """Names of every required fields in this table."""
        return [
            colname
            for colname in self.data.keys()
            if self.types[colname] in REQUIRED_TYPES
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
                raise ValueError(
                    f"{row_id=} not present in '{self.__tablename__}.Id'."
                )
            row = res[0]
            for col in self.__table__.columns:
                value = getattr(row, col.name, None)
                setattr(self, col.name, value)

    def clear(self):
        """Returns all dataclass fields to their defaults, and `Id=None`."""
        self.Id = None
        for name in self.data.keys():
            default_value = self.__table__.c[name].default
            setattr(self, name, default_value)

    def fill(self, tbl_obj: Self):
        """Fills own mapped columns with the custom values provided by `tbl_obj`."""
        self.Id = tbl_obj.Id
        for name, value in tbl_obj.data.items():
            setattr(self, name, value)

    def update(self, engine: Engine = DB_ENGINE):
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

    def write(self, engine: Engine = DB_ENGINE):
        """Validates and adds a new row in the database with it's own data."""
        cls = type(self)
        with Session(bind=engine) as ses:
            stmt = insert(cls).values(**self.data)
            ses.execute(stmt)
            ses.commit()

    def delete(self, engine: Engine = DB_ENGINE):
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


class tbl_clientes(dec_base):
    __tablename__ = "clientes"
    SaldoTransacoes: Mapped[List["tbl_transacoes"]] = relationship()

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

    @property
    def Transacs(self) -> List[Dict]:
        """List with selected customer's transactions, most recent first."""
        customer_id = getattr(self, "Id", None)
        if not customer_id:
            return []
        stmt = (
            select(tbl_transacoes.Id, tbl_transacoes.DataTransac, tbl_transacoes.Valor)
            .where(tbl_transacoes.IdCliente == customer_id)
            .order_by(tbl_transacoes.Id.desc())
        )
        with Session(DB_ENGINE) as ses:
            res = ses.execute(stmt).all()
            return (
                {
                    "id": r.Id,
                    "data": r.DataTransac,
                    "valor": f"{r.Valor/100:.2f}".replace(".", ","),
                }
                for r in res
            )

    @property
    def NomeCompleto(self):
        if (self.PrimeiroNome is None) or (self.Sobrenome is None):
            return const.NA_VALUE
        nome_completo = f"{self.PrimeiroNome} {self.Sobrenome}"
        if (self.Apelido != "") and (self.Apelido is not None):
            nome_completo = nome_completo + f" ({self.Apelido})"
        return nome_completo.title()

    @property
    def Local(self):
        if self.Id is None:
            return const.NA_VALUE
        local = f"{self.Cidade}/{self.Estado}"
        if self.Bairro not in ["", None]:
            local = f"{self.Bairro}, {local}"
        if self.Endereco not in ["", None]:
            local = f"{self.Endereco} - {local}"
        return local

    @property
    def Saldo(self):
        customer_id = getattr(self, "Id", None)
        if customer_id is None:
            return const.NA_VALUE
        stmt = select(func.sum(tbl_transacoes.Valor)).where(
            tbl_transacoes.IdCliente == self.Id
        )
        with Session(DB_ENGINE) as ses:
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
        Id, NomeCompleto = self.Id, self.NomeCompleto
        return f"<cashd customer {Id=}, {NomeCompleto=}>"


class tbl_transacoes(dec_base):
    __tablename__ = "transacoes"
    NomeCliente: Mapped["tbl_clientes"] = relationship(back_populates="SaldoTransacoes")

    IdCliente: Mapped[int] = Column("IdCliente", ForeignKey("clientes.Id"))
    CarimboTempo: Mapped[datetime] = Column(DateTime(timezone=True))
    DataTransac = Column("DataTransac", Date)
    Valor = Column("Valor", CurrencyAmount)  # valor em centavos

    def write(self, engine: Engine = DB_ENGINE):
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


def get_default_customer() -> tbl_clientes:
    """Returns a customer filled with all current default values."""
    customer = tbl_clientes()
    customer.Telefone = f"({prefs.settings.area_code_number}) 90000-0000"
    customer.Cidade = prefs.settings.default_city
    customer.Estado = prefs.settings.default_state
    return customer


