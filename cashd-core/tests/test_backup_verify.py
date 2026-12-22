"""`verify_dump`: what makes a file loadable by the live database."""

import shutil
import sqlite3

import pytest

from .backup_utils import make_copy


@pytest.fixture
def dump(filled_env, tmp_path):
    """A valid dumpfile copy, outside of the app's directories."""
    made = make_copy(filled_env)
    file = tmp_path / "valid.db"
    shutil.move(made, file)
    shutil.rmtree(made.parent, ignore_errors=True)
    return file


@pytest.fixture
def bkp(filled_env):
    return filled_env.bkp


def edit(file, *statements):
    con = sqlite3.connect(file)
    for sql in statements:
        con.execute(sql)
    con.commit()
    con.close()


def test_a_valid_dump_has_no_problems(bkp, dump):
    assert bkp.verify_dump(dump) == []


def test_str_paths_are_accepted(bkp, dump):
    assert bkp.verify_dump(str(dump)) == []


def test_text_file_is_not_a_database(bkp, tmp_path):
    file = tmp_path / "notes.db"
    file.write_text("this is not a database, but it is long enough to be read " * 20)
    problems = bkp.verify_dump(file)
    assert problems and "NOTADB" in problems[0].upper()


def test_truncated_dump_is_corrupt(bkp, dump):
    data = dump.read_bytes()
    dump.write_bytes(data[: len(data) // 2])
    assert bkp.verify_dump(dump)


def test_damaged_pages_are_reported(bkp, dump):
    data = bytearray(dump.read_bytes())
    for i in range(4096, min(len(data), 4096 * 6)):
        data[i] = 0xFF
    dump.write_bytes(bytes(data))
    assert bkp.verify_dump(dump)


def test_missing_table_is_not_a_problem(bkp, dump):
    """Older dumps lack tables, they are created after loading."""
    edit(dump, "drop table transacoes")
    assert bkp.verify_dump(dump) == []


def test_empty_database_is_not_a_problem(bkp, tmp_path):
    file = tmp_path / "empty.db"
    sqlite3.connect(file).close()
    assert bkp.verify_dump(file) == []


def test_missing_column_is_reported(bkp, dump):
    edit(dump, "alter table clientes drop column Bairro")
    assert bkp.verify_dump(dump) == ["missing column clientes.Bairro"]


def test_extra_columns_are_allowed(bkp, dump):
    edit(dump, "alter table clientes add column Novo text")
    assert bkp.verify_dump(dump) == []


def test_orphan_foreign_keys_are_reported(bkp, dump):
    edit(dump, "pragma foreign_keys=off", "update transacoes set IdCliente = 9999 where Id = 1")
    problems = bkp.verify_dump(dump)
    assert problems and problems[0].startswith("foreign key: transacoes")


def test_problems_are_capped(bkp, dump):
    edit(dump, "pragma foreign_keys=off", "update transacoes set IdCliente = 9999")
    assert len(bkp.verify_dump(dump)) <= 20


def test_verification_never_changes_the_file(bkp, dump):
    before = dump.read_bytes()
    bkp.verify_dump(dump)
    assert dump.read_bytes() == before


def test_verification_leaves_no_sidecar_files(bkp, dump):
    bkp.verify_dump(dump)
    assert sorted(p.name for p in dump.parent.glob("valid.db*")) == ["valid.db"]


def test_missing_file_is_not_created_by_the_verification(bkp, tmp_path):
    with pytest.raises(sqlite3.OperationalError):
        bkp.verify_dump(tmp_path / "ghost.db")
    assert not (tmp_path / "ghost.db").exists()
