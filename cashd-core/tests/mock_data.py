"""Deterministic mock data used to populate test databases."""

from datetime import date, datetime, timedelta
from random import Random

from sqlalchemy import Engine, insert
from sqlalchemy.orm import Session

from cashd_core.data.table import Customer, Transaction

N_CUSTOMERS = 40
TRANSACTIONS_PER_CUSTOMER = 4

_rng = Random(20240229)  # fixed seed: the same data in every run

nomes = ["José", "Maria", "João", "Ana", "Pedro", "Luiza", "Carlos", "Julia"]
apelidos = [None, None, None, None, None, None, "Nem", "Tim", "Pepeta", "Zé"]
sobrenomes = [
    "Silva",
    "Oliveira",
    "Santos",
    "Almeida",
    "Ferreira",
    "Ribeiro",
    "Pereira",
    "Costa",
]
cidades = ["Palmares", "Recife", "Olinda", "Jaboatão", "Paulista", "Ipojuca"]
bairros = ["Centro", "Engenho Tambor", "São José", "Nova Descoberta", "Pedreiras"]

customers = [
    dict(
        PrimeiroNome=_rng.choice(nomes),
        Sobrenome=_rng.choice(sobrenomes),
        Apelido=_rng.choice(apelidos) or "",
        Endereco="",
        Bairro=_rng.choice(bairros),
        Cidade=_rng.choice(cidades),
        Estado="PE",
    )
    for _ in range(N_CUSTOMERS)
]

_today = date.today()
transactions = [
    dict(
        IdCliente=i // TRANSACTIONS_PER_CUSTOMER + 1,
        CarimboTempo=datetime.combine(_today, datetime.min.time())
        - timedelta(days=N_CUSTOMERS * TRANSACTIONS_PER_CUSTOMER - i),
        DataTransac=_today
        - timedelta(days=N_CUSTOMERS * TRANSACTIONS_PER_CUSTOMER - i),
        # in cents; one in every four is a payment (negative)
        Valor=_rng.randint(100, 20000) * (-1 if i % 4 == 3 else 1),
    )
    for i in range(N_CUSTOMERS * TRANSACTIONS_PER_CUSTOMER)
]


def populate(engine: Engine) -> None:
    """Fill `engine`'s database with the mock customers and transactions."""
    with Session(engine) as ses:
        ses.execute(insert(Customer), customers)
        ses.execute(insert(Transaction), transactions)
        ses.commit()


def balance_of(customer_id: int) -> int:
    """Expected balance (in cents) of a mock customer."""
    return sum(t["Valor"] for t in transactions if t["IdCliente"] == customer_id)
