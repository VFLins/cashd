"""Settings: the widgets and the configuration files stay in sync."""

import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest
from cashd_core.conf import (
    AreaCodeNumber,
    BackupOnTransaction,
    BackupPlaces,
    CompanyAddress,
    CompanyContact,
    CompanyName,
    DefaultCity,
    DefaultState,
    ForceBackupOnClose,
    RowsPerPage,
    TransactionsPerBackup,
    TransactionsToBackup,
)

from cashd import pages

from .conftest import (
    field,
    lose_focus,
    new_customer,
    new_transaction,
    select_customer,
    settle,
    table_probe,
)

pytestmark = pytest.mark.asyncio


def read_files(env) -> str:
    """Text of every configuration file, exactly as written on disk."""
    return "\n".join(
        p.read_text() for p in sorted(env.config_dir.glob("*.ini"))
    )


async def set_value(widget, value):
    widget.value = value
    await settle()


# -------------------------------------------------------------- company info
@pytest.mark.parametrize(
    "label, option",
    [
        ("Nome da empresa", CompanyName),
        ("Local", CompanyAddress),
        ("Informação de contato", CompanyContact),
    ],
)
async def test_company_fields_are_written_to_the_files(
    config, env, disk_cfg, label, option
):
    await set_value(field(config.company_info, label), "Mercearia do Zé")

    assert env.cfg.get(option) == "Mercearia do Zé"
    assert disk_cfg(option) == "Mercearia do Zé"
    assert "Mercearia do Zé" in read_files(env)


async def test_company_fields_can_be_cleared(config, env, disk_cfg):
    await set_value(field(config.company_info, "Nome da empresa"), "X")
    await set_value(field(config.company_info, "Nome da empresa"), "")
    assert disk_cfg(CompanyName) == ""


# ------------------------------------------------------------- default values
async def test_default_state_is_written_to_the_files(config, disk_cfg):
    await set_value(field(config.default_values, "Estado"), "PE")
    assert disk_cfg(DefaultState) == "PE"


async def test_default_city_is_written_to_the_files(config, disk_cfg):
    await set_value(field(config.default_values, "Cidade"), "Sobral")
    assert disk_cfg(DefaultCity) == "Sobral"


async def test_default_city_is_title_cased_when_focus_is_lost(config, disk_cfg):
    city = field(config.default_values, "Cidade")
    await set_value(city, "são luís")
    await lose_focus(city)

    assert city.value == "São Luís"
    assert disk_cfg(DefaultCity) == "São Luís"


async def test_area_code_is_written_to_the_files(config, disk_cfg):
    await set_value(field(config.default_values, "Número de DDD"), 85)
    assert disk_cfg(AreaCodeNumber) == 85


async def test_rows_per_page_is_written_to_the_files(config, disk_cfg):
    await set_value(field(config.default_values, "Linhas por página"), 120)
    assert disk_cfg(RowsPerPage) == 120


async def test_rows_per_page_cleared_by_the_user_stays_within_the_limits(config, disk_cfg):
    rows = field(config.default_values, "Linhas por página")
    await set_value(rows, 120)
    await set_value(rows, None)
    assert 50 <= disk_cfg(RowsPerPage) <= 500


# --------------------------------------------------------------------- backups
async def test_backup_on_transaction_toggle_is_written_to_the_files(config, disk_cfg):
    assert config.backup_on_transac.value is True
    await set_value(config.backup_on_transac, False)
    assert disk_cfg(BackupOnTransaction) is False
    await set_value(config.backup_on_transac, True)
    assert disk_cfg(BackupOnTransaction) is True


async def test_transactions_per_backup_is_written_to_the_files(config, disk_cfg):
    await set_value(config.transac_to_backup_amount.input, 30)
    assert disk_cfg(TransactionsPerBackup) == 30
    assert disk_cfg(TransactionsToBackup) == 30  # the countdown restarts


async def test_amount_input_follows_the_backup_toggle(config):
    amount = config.transac_to_backup_amount.input
    await set_value(config.backup_on_transac, False)
    assert amount.readonly
    await set_value(config.backup_on_transac, True)
    assert not amount.readonly


async def test_force_backup_on_close_is_written_to_the_files(config, disk_cfg):
    checkbox = config.backup_on_close.children[0]
    await set_value(checkbox, True)
    assert disk_cfg(ForceBackupOnClose) is True
    await set_value(checkbox, False)
    assert disk_cfg(ForceBackupOnClose) is False


# ------------------------------------------------------------ loading the files
async def test_widgets_start_with_the_stored_values(env, fake_app, mainwindow):
    env.cfg.set(CompanyName, "Loja")
    env.cfg.set(DefaultState, "BA")
    env.cfg.set(DefaultCity, "Salvador")
    env.cfg.set(AreaCodeNumber, 71)
    env.cfg.set(RowsPerPage, 90)
    env.cfg.set(BackupOnTransaction, False)
    env.cfg.set(ForceBackupOnClose, True)
    section = pages.ConfigSection(app=fake_app, env=env)

    assert field(section.company_info, "Nome da empresa").value == "Loja"
    assert field(section.default_values, "Estado").value == "BA"
    assert field(section.default_values, "Cidade").value == "Salvador"
    assert field(section.default_values, "Número de DDD").value == 71
    assert field(section.default_values, "Linhas por página").value == 90
    assert section.backup_on_transac.value is False
    assert section.backup_on_close.children[0].value is True


async def test_amount_input_is_editable_when_backup_on_transaction_is_on(config):
    """Default is on, so the amount must be editable right after the app starts."""
    assert config.backup_on_transac.value is True
    assert not config.transac_to_backup_amount.input.readonly


async def test_amount_input_is_readonly_when_the_stored_toggle_is_off(
    env, fake_app, mainwindow
):
    env.cfg.set(BackupOnTransaction, False)
    section = pages.ConfigSection(app=fake_app, env=env)
    assert section.transac_to_backup_amount.input.readonly


async def test_opening_the_widgets_does_not_rewrite_the_configuration(
    env, fake_app, mainwindow
):
    env.cfg.set(TransactionsPerBackup, 33)
    env.cfg.set(TransactionsToBackup, 7)
    pages.ConfigSection(app=fake_app, env=env)
    assert env.cfg.get(TransactionsToBackup) == 7


# ---------------------------------------------------------------- backup places
class FakeFolderDialog:
    """Replaces the native dialog: answers with whatever `answer` is."""

    answer: Path | None = None

    def __init__(self, *args, **kwargs):
        pass

    async def _show(self, window=None):
        return self.answer


@pytest.fixture
def pick_folder(monkeypatch):
    monkeypatch.setattr(pages.config, "SelectFolderDialog", FakeFolderDialog)

    def choose(path: Path | None):
        FakeFolderDialog.answer = path

    yield choose
    FakeFolderDialog.answer = None


def place_rows(config) -> list[str]:
    return [str(row.local) for row in config.backup_places.data]


def buttons(config):
    add, remove = config.backup_places_actions.children
    return add, remove


async def test_backup_places_start_empty(config):
    assert place_rows(config) == []


async def test_adding_a_place_updates_the_file_and_the_widget(
    config, pick_folder, tmp_path, disk_cfg, env
):
    place = tmp_path / "backup_a"
    place.mkdir()
    pick_folder(place)
    add, _ = buttons(config)

    await config.add_backup_dir(add)
    await settle()

    assert [str(p) for p in disk_cfg(BackupPlaces)] == [str(place)]
    assert str(place) in read_files(env)
    assert place_rows(config) == [str(place)]


async def test_adding_places_keeps_the_previous_ones(config, pick_folder, tmp_path, disk_cfg):
    add, _ = buttons(config)
    places = []
    for name in ["a", "b", "c"]:
        place = tmp_path / name
        place.mkdir()
        places.append(str(place))
        pick_folder(place)
        await config.add_backup_dir(add)
        await settle()

    assert [str(p) for p in disk_cfg(BackupPlaces)] == places
    assert place_rows(config) == places


async def test_cancelling_the_dialog_changes_nothing(config, pick_folder, disk_cfg):
    pick_folder(None)
    add, _ = buttons(config)
    await config.add_backup_dir(add)
    await settle()

    assert disk_cfg(BackupPlaces) == []
    assert place_rows(config) == []


async def test_removing_the_selected_place_updates_the_file_and_the_widget(
    config, pick_folder, tmp_path, disk_cfg
):
    add, remove = buttons(config)
    for name in ["a", "b"]:
        (tmp_path / name).mkdir()
        pick_folder(tmp_path / name)
        await config.add_backup_dir(add)
        await settle()

    table_probe(config.backup_places).select(0)
    await settle()
    config.rm_backup_dir(remove)
    await settle()

    assert [str(p) for p in disk_cfg(BackupPlaces)] == [str(tmp_path / "b")]
    assert place_rows(config) == [str(tmp_path / "b")]


async def test_removing_the_last_place_leaves_the_list_empty(
    config, pick_folder, tmp_path, disk_cfg
):
    add, remove = buttons(config)
    (tmp_path / "a").mkdir()
    pick_folder(tmp_path / "a")
    await config.add_backup_dir(add)
    await settle()
    table_probe(config.backup_places).select(0)
    await settle()
    config.rm_backup_dir(remove)
    await settle()

    assert disk_cfg(BackupPlaces) == []
    assert place_rows(config) == []


async def test_removing_without_a_selection_changes_nothing(
    config, pick_folder, tmp_path, disk_cfg
):
    add, remove = buttons(config)
    (tmp_path / "a").mkdir()
    pick_folder(tmp_path / "a")
    await config.add_backup_dir(add)
    await settle()
    config.rm_backup_dir(remove)
    await settle()

    assert [str(p) for p in disk_cfg(BackupPlaces)] == [str(tmp_path / "a")]
    assert place_rows(config) == [str(tmp_path / "a")]


async def test_places_saved_before_are_listed_when_the_section_opens(
    env, fake_app, mainwindow, tmp_path
):
    env.cfg.set(BackupPlaces, [str(tmp_path / "x"), str(tmp_path / "y")])
    section = pages.ConfigSection(app=fake_app, env=env)
    assert place_rows(section) == [str(tmp_path / "x"), str(tmp_path / "y")]


class Shown:
    """Dialogs the section tried to show, in order."""

    kinds: list[str] = []
    file_answer: Path | None = None


def fake_dialog(kind: str):
    class Fake:
        def __init__(self, *args, **kwargs):
            self.kind = kind

        def _show(self, window=None):
            Shown.kinds.append(self.kind)

    return Fake


class FakeFileDialog:
    def __init__(self, *args, **kwargs):
        pass

    async def _show(self, window=None):
        return Shown.file_answer


@pytest.fixture
def dialogs(monkeypatch):
    """Replaces the message dialogs, so no real window opens during the tests."""
    Shown.kinds, Shown.file_answer = [], None
    monkeypatch.setattr(pages.config, "InfoDialog", fake_dialog("info"))
    monkeypatch.setattr(pages.config, "StackTraceDialog", fake_dialog("error"))
    monkeypatch.setattr(pages.config, "OpenFileDialog", FakeFileDialog)
    return Shown


def backup_buttons(config):
    load = config.backup_actions.fields["load_backup_button"].input
    run = config.backup_actions.fields["run_backup_button"].input
    return load, run


async def test_backup_button_writes_the_backup_to_every_place(
    config, pick_folder, dialogs, tmp_path, env
):
    add, _ = buttons(config)
    place = tmp_path / "bk"
    place.mkdir()
    pick_folder(place)
    await config.add_backup_dir(add)
    await settle()
    new_customer(env)

    _, run = backup_buttons(config)
    await config.run_backup(run)
    await settle()

    assert list(place.glob("backup_*"))
    assert list(env.backup_dir.glob("backup_*"))
    assert dialogs.kinds == ["info"]


async def test_backup_button_reports_a_place_that_failed(
    config, dialogs, tmp_path, env
):
    env.cfg.set(BackupPlaces, [str(tmp_path / "does_not_exist")])
    _, run = backup_buttons(config)
    await config.run_backup(run)
    await settle()

    assert dialogs.kinds == ["error"]
    assert list(env.backup_dir.glob("backup_*"))  # the default place still got it


async def test_load_backup_brings_the_old_data_back(config, dialogs, env, tmp_path):
    new_customer(env, "ana", "lima")
    assert env.bkp.create(force=True) == []
    (dump,) = env.backup_dir.glob("backup_*")
    new_customer(env, "bruno", "souza")
    assert env.customers.count() == 2

    dialogs.file_answer = dump
    load, _ = backup_buttons(config)
    await config.load_backup(load)
    await settle()

    assert env.customers.count() == 1
    assert dialogs.kinds == ["info"]


async def test_load_backup_refuses_a_file_that_is_not_a_backup(
    config, dialogs, env, tmp_path
):
    new_customer(env, "ana", "lima")
    garbage = tmp_path / "garbage.db"
    garbage.write_text("this is not a database")

    dialogs.file_answer = garbage
    load, _ = backup_buttons(config)
    await config.load_backup(load)
    await settle()

    assert env.customers.count() == 1
    assert dialogs.kinds == ["error"]


async def test_cancelling_the_load_dialog_changes_nothing(config, dialogs, env):
    new_customer(env, "ana", "lima")
    dialogs.file_answer = None
    load, _ = backup_buttons(config)
    await config.load_backup(load)
    await settle()

    assert env.customers.count() == 1
    assert dialogs.kinds == []


# ------------------------------------------------- RowsPerPage in other sections
@pytest.fixture
def many_customers(env):
    for i in range(120):
        new_customer(env, "ana", "lima")


async def test_customer_list_respects_rows_per_page(
    env, fake_app, mainwindow, many_customers
):
    env.cfg.set(RowsPerPage, 50)
    section = pages.TransacSection(app=fake_app, env=env)

    assert len(section.customer_selector.data_widget.data) == 50
    assert "120 itens" in section.customer_selector.page_label.text
    assert "até 50" in section.customer_selector.page_label.text


async def test_customer_list_next_page_respects_rows_per_page(
    env, fake_app, mainwindow, many_customers
):
    env.cfg.set(RowsPerPage, 50)
    section = pages.TransacSection(app=fake_app, env=env)
    section.customer_selector.next_page(None)
    section.customer_selector.next_page(None)

    assert len(section.customer_selector.data_widget.data) == 20  # 120 - 2 * 50
    assert "de 101 até 120" in section.customer_selector.page_label.text


async def test_transactions_section_uses_the_value_changed_in_settings(
    env, fake_app, mainwindow, many_customers, config
):
    section = pages.TransacSection(app=fake_app, env=env)
    assert len(section.customer_selector.data_widget.data) == 120  # default: 200 rows

    await set_value(field(config.default_values, "Linhas por página"), 50)
    section.update_data_widgets()  # what happens when the user opens the section

    assert len(section.customer_selector.data_widget.data) == 50
    assert "até 50" in section.customer_selector.page_label.text


@pytest.fixture
def many_transactions(env, customers):
    for _ in range(120):
        new_transaction(env, customers["ana"], 100)


async def test_statistics_respect_rows_per_page(
    env, fake_app, mainwindow, many_transactions
):
    env.cfg.set(RowsPerPage, 50)
    section = pages.StatisticsSection(app=fake_app, env=env)
    table = section.transaction_history_table

    assert len(table.data_widget.data) == 50
    assert "120 itens" in table.page_label.text
    assert "até 50" in table.page_label.text


async def test_statistics_use_the_value_changed_in_settings(
    env, fake_app, mainwindow, many_transactions, config
):
    section = pages.StatisticsSection(app=fake_app, env=env)
    await set_value(field(config.default_values, "Linhas por página"), 50)
    section.update_data_widgets()  # what happens when the user opens the section

    table = section.transaction_history_table
    assert len(table.data_widget.data) == 50
    assert "até 50" in table.page_label.text


# ------------------------------------------ defaults respected by "Novo cliente"
async def test_new_customer_form_starts_with_the_default_city_state_and_area_code(
    config, env, fake_app, mainwindow
):
    await set_value(field(config.default_values, "Estado"), "PE")
    await set_value(field(config.default_values, "Cidade"), "Recife")
    await set_value(field(config.default_values, "Número de DDD"), 81)

    section = pages.CreateCustomerSection(app=fake_app, env=env)
    form = section.customer_form

    assert field(form, "Estado").value == "PE"
    assert field(form, "Cidade").value == "Recife"
    assert field(form, "Telefone").value.startswith("(81)")


async def test_defaults_changed_while_the_form_exists_apply_when_it_is_opened(
    config, env, fake_app, mainwindow
):
    section = pages.CreateCustomerSection(app=fake_app, env=env)
    await set_value(field(config.default_values, "Estado"), "BA")
    await set_value(field(config.default_values, "Cidade"), "Salvador")
    await set_value(field(config.default_values, "Número de DDD"), 71)

    section.update_data_widgets()  # what happens when the user opens the section

    form = section.customer_form
    assert field(form, "Estado").value == "BA"
    assert field(form, "Cidade").value == "Salvador"
    assert field(form, "Telefone").value.startswith("(71)")


async def test_customer_created_with_the_defaults_keeps_them(
    config, env, fake_app, mainwindow
):
    await set_value(field(config.default_values, "Estado"), "PE")
    await set_value(field(config.default_values, "Cidade"), "Recife")
    await set_value(field(config.default_values, "Número de DDD"), 81)
    section = pages.CreateCustomerSection(app=fake_app, env=env)
    form = section.customer_form

    field(form, "PrimeiroNome").value = "Maria"
    field(form, "Sobrenome").value = "Silva"
    field(form, "Telefone").value = "(81) 98888-7777"
    await settle()
    section.confirm_button.on_press()
    await settle()

    customer = env.customers.get(1)
    assert (customer.Cidade, customer.Estado) == ("Recife", "PE")
    assert customer.Telefone == "(81) 98888-7777"


async def test_default_city_is_empty_when_never_configured(env, fake_app, mainwindow):
    section = pages.CreateCustomerSection(app=fake_app, env=env)
    assert field(section.customer_form, "Cidade").value == ""
    assert field(section.customer_form, "Estado").value == "AC"
    assert field(section.customer_form, "Telefone").value.startswith("(99)")
