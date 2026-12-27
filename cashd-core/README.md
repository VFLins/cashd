Cashd Core <img src="https://raw.githubusercontent.com/VFLins/cashd/refs/heads/refactor/injectable-database/cashd-server/src/cashd/assets/PNG_LogoIcone_cinza.png" width="100" align="left" />
=================

![Versão do python: >= 3.11](https://img.shields.io/badge/pythonversion-%3E=3.11-blue?logo=python&logoColor=white&label=Vers%C3%A3o%20do%20Python)
[![Estilo de código: black](https://img.shields.io/badge/Estilo%20de%20código-Black-000000.svg)](https://github.com/psf/black)

Esta é a biblioteca que contém tudo o que as edições do **Cashd** têm em comum: banco de dados,
validação e formatação, configurações, logs e backups. Ela não tem interface, quem a usa são os
aplicativos [Cashd Local](https://github.com/VFLins/cashd/tree/main/cashd-local) e
[Cashd Server](https://github.com/VFLins/cashd/tree/main/cashd-server).

Todo o acesso passa por um único objeto, o `CashdEnv`. Ele sabe onde ficam os arquivos, qual é o
banco de dados em uso e entrega os repositórios, as configurações e o backup já conectados entre si.
Como nada depende de variáveis globais, é possível criar quantos ambientes você quiser, inclusive
ambientes isolados da produção para testes.

---


# 1 Instalação

Antes de instalar, verifique que você tem todos os requisitos de instalação:

1. Python com `pip` e `venv`;
2. Git, se for instalar para desenvolvimento do Cashd Core.

Existem dois possíveis motivos você querer instalar o `Cashd Core`:

## 1.1 Para participar do desenvolvimento

Faça o clone do repositório do Cashd e depois entre no diretório de desenvolvimento do Cashd Core.

```bash
git clone https://github.com/VFLins/cashd.git
cd cashd/cashd-core
```

Depois crie um ambiente virtual e instale com pacotes de desenvolvimento e em modo de edição.

```bash
python -m venv --prompt cashd-core venv
source venv/bin/activate # no Windows, apenas: ./venv/Scripts/activate
pip install -e .[dev]
```

## 1.2 Para desenvolver algo com a API do Cashd Core

Apenas instale a versão desejada direto do PyPI com `pip`:

```bash
pip install cashd-core==0.5.0
```

# 2 Detalhes da API

A partir da versão 0.6.0, o Cashd Core passa a ser construído com uma arquitetura orientada a objetos,
sendo o principal deles, o `CashdEnv`:

## 2.1 Ambiente do Cashd

```python
from pathlib import Path
from cashd_core import CashdEnv

env = CashdEnv()  # usa os diretórios padrão do sistema e um banco de dados em arquivo
```

Todos os argumentos são opcionais, o que não for informado é derivado dos outros:

| Argumento    | O que define                                                          |
|--------------|-----------------------------------------------------------------------|
| `db_url`     | URL do banco de dados. Padrão: `sqlite:///<cashd_dir>/data/database.db` |
| `cashd_dir`  | Diretório raiz do Cashd (dados, configurações, logs, backups, documentos) |
| `config_dir` | Onde ficam os arquivos de configuração                                |
| `log_dir`    | Onde ficam os logs                                                    |

O objeto expõe `env.db`, `env.cfg` (configurações), `env.bkp` (backup), `env.customers` e
`env.transactions` (repositórios), além dos caminhos `env.data_dir`, `env.backup_dir`,
`env.documents_dir`, `env.config_dir` e `env.log_dir`. Os diretórios são criados quando o ambiente
é criado.

Ao encerrar, é recomendado que se libere as conexões com `env.db.engine.dispose()`.

## 2.2 Clientes e transações

As tabelas de clientes e transações possuem uma interface CRUD comum, com alguns métodos extras
exclusivos de cada um. Estas interfaces são chamadas de repositórios, implementadas no `CashdEnv`
através dos parâmetros `transactions` e `customers`:

```python
from datetime import date, datetime
from cashd_core.data.table import Customer, Transaction, get_default_customer

# um cliente já preenchido com os padrões das configurações (telefone, cidade, estado)
customer = get_default_customer(env.cfg)
customer.PrimeiroNome, customer.Sobrenome, customer.Cidade = "maria", "silva", "Fortaleza"

customer_id = env.customers.add(customer)       # devolve o Id gerado
customer = env.customers.get(customer_id)       # ValueError se não existir
customer = env.customers.find(customer_id)      # None se não existir
customer.Apelido = "mari"
customer = env.customers.update(customer)
env.customers.count(), env.customers.is_empty()
env.customers.delete(customer_id)

env.transactions.add(
    Transaction(
        IdCliente=customer_id,
        DataTransac=date.today(),
        CarimboTempo=datetime.now(),
        Valor=1250,  # sempre em centavos: 12,50
    )
)
```

Alguns métodos únicas de `CustomerRepo` são:

```python
env.customers.balance(customer_id)       # quanto o cliente deve, em centavos
env.customers.transactions(customer_id)  # lista de dicts: Id, DataTransac, Valor
```

Valores positivos são compras (aumentam a dívida) e negativos são pagamentos.

Nomes, estado e telefone são validados e formatados ao gravar (`"maria"` vira `"Maria"`,
`"ce"` vira `"CE"`). `PrimeiroNome`, `Sobrenome`, `Telefone`, `Cidade` e `Estado` são obrigatórios.

### 2.2.1 Regras de `env.transactions`

Esse repositório é criado pelo `CashdEnv` com dois comportamentos já ligados:

- **Rejeita valores inválidos** antes de gravar: em branco, zero ou com módulo acima de `99999999`
  centavos levantam `ValueError` com a mensagem para o usuário.
- **Faz o backup automático** a cada `TransactionsPerBackup` transações (veja [Backup](#backup)).

Um `TransactionRepo(engine)` criado sozinho, fora do `CashdEnv`, não faz nenhuma das duas coisas.

## 2.3 Formatação e validação

As classes de `cashd_core.fmt` convertem o que o usuário digitou e dizem se é válido, sem tocar no
banco de dados:

```python
from cashd_core.fmt import FmtCurrency, FmtPhone, FmtName, FmtRequiredName

money = FmtCurrency(text="1.234,5")  # o que o usuário digitou, em reais
money.value          # 123450 (centavos)
money.is_valid()     # True
money.invalid_reason # None, ou a mensagem para mostrar ao usuário

FmtCurrency(cents=1250).display_value   # "12,50"
FmtCurrency(text="0").invalid_reason    # "Valor não pode ser zero"

FmtPhone("85912345678").value           # "(85) 91234-5678"
FmtRequiredName("ana maria").value      # "Ana Maria"
```

`FmtCurrency` exige exatamente um dos argumentos: `text=` para o que foi digitado (em reais) ou
`cents=` para um inteiro que já está em centavos. Passar os dois, ou nenhum, levanta `TypeError`.

## 2.4 Listas para a interface

As fontes de dados entregam as linhas prontas para exibir, com paginação e busca. Todas são criadas
com `db` e `cfg`:

```python
from cashd_core.data.source import CustomerListSource

source = CustomerListSource(db=env.db, cfg=env.cfg)
source.nrows               # total de linhas (considera a busca)
source.current_data        # linhas da página atual
source.fetch_next_page()   # source.fetch_previous_page()
source.search_text = "mari"  # filtra; volta para a primeira página
```

O tamanho da página vem da configuração `RowsPerPage`.

| Fonte                         | Colunas                                     |
|-------------------------------|---------------------------------------------|
| `CustomerListSource`          | `Id`, `Name`, `Place` (busca por nome e local) |
| `InactiveCustomersSource`     | `Name`, `LastTransac`, `OwedAmount`         |
| `LargestDebtorsSource`        | `Name`, `OwedAmount`                        |
| `LastTransactionsSource`      | `Data`, `Nome`, `Valor`                     |
| `ReceivablesBalanceSource`    | `Date`, `Sums`, `Deductions`, `Balance`     |
| `ReceivablesAggBalanceSource` | `Date`, `Sums`, `Deductions`, `AcumBalance` |

As duas últimas agrupam por período, mensal por padrão: use
`source.update_date_format("w")` para semanal ou `"d"` para diário. Valores monetários chegam como
texto já formatado (`"12,50"`). Use `source.is_paginated()` e `source.is_searchable()` para saber o
que cada fonte aceita.

## Configurações

```python
from cashd_core.conf import RowsPerPage, DefaultCity

env.cfg.get(RowsPerPage)        # 200, o padrão, se nunca foi alterado
env.cfg.set(RowsPerPage, 50)
```

Cada configuração é uma classe com chave, tipo e valor padrão, então `get` sempre devolve o tipo
certo. As disponíveis em `cashd_core.conf`:

| Configuração                                                    | Tipo   | Padrão |
|-----------------------------------------------------------------|--------|--------|
| `RowsPerPage`                                                   | int    | `200`  |
| `DefaultState`, `DefaultCity`                                   | texto  | `"AC"`, `""` |
| `AreaCodeNumber`                                                | int    | `99`   |
| `CompanyName`, `CompanyAddress`, `CompanyContact`               | texto  | `""`   |
| `BackupPlaces`                                                  | lista  | `[]`   |
| `BackupOnTransaction`                                           | bool   | `True` |
| `TransactionsPerBackup`                                         | int    | `20`   |
| `TransactionsToBackup`                                          | int    | `20`   |
| `ForceBackupOnClose`                                            | bool   | `False` |
| `DBSize`                                                        | int    | `0`    |

Para criar uma nova, herde de `TextOption`, `IntOption`, `BoolOption` ou `ListOption` e defina
`key` e `default`.

## 2.5 Backup

```python
from cashd_core.conf import BackupPlaces

env.cfg.set(BackupPlaces, ["/mnt/disco_externo/cashd"])  # as pastas precisam existir

failed = env.bkp.create(force=True)  # lista dos destinos que não receberam a cópia
problems = env.bkp.verify_dump(file) # lista de problemas, vazia se pode ser restaurado
env.bkp.restore(file)                # substitui o banco atual pelo conteúdo de `file`
```

- `create` grava em `env.backup_dir` e em cada pasta de `BackupPlaces`. Sem `force=True`, ele só
  faz o backup se o banco ficou maior (em bytes) do que no último backup, valor guardado em `DBSize`.
- `restore` verifica o arquivo antes de usar e guarda uma cópia de segurança do banco atual em
  `env.data_dir`. Arquivos feitos por outro tipo de banco são recusados
  (`DumpfileDialectError`).
- Com `BackupOnTransaction` ligado, `env.transactions.add` faz o backup a cada
  `TransactionsPerBackup` transações. Falhas nesse backup vão para o log e não interrompem o
  registro da transação.

Só há implementação de backup para **SQLite**. Cada tipo de banco tem seu próprio fluxo e não há
importação entre eles.

## 2.6 Trocar de banco de dados

```python
env.change_db("sqlite:///outro_banco.db")
```

Reconecta `env.db` e recria `env.bkp` para o novo banco. URLs de bancos sem suporte levantam
`NotImplementedError`. Os repositórios devem ser pedidos de novo ao `env` depois da troca
(`env.customers` e `env.transactions` já fazem isso a cada acesso).

## 2.7 Testes

Para testar sem tocar nos arquivos de produção, crie o ambiente com banco em memória e diretórios
temporários:

```python
import pytest
from cashd_core import CashdEnv

@pytest.fixture
def env(tmp_path):
    env = CashdEnv(db_url="sqlite://", cashd_dir=tmp_path / "cashd")
    yield env
    env.db.engine.dispose()
```

Evite `CashdEnv()` sem argumentos nos testes, ele usa os diretórios reais do usuário.

O banco em memória usa **uma única conexão**, então só serve para acesso de uma thread por vez. Para
testar acessos simultâneos, use um arquivo temporário:
`CashdEnv(db_url=f"sqlite:///{tmp_path / 'db.sqlite'}", cashd_dir=tmp_path / "cashd")`.
