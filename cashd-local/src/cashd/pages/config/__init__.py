from sys import platform
from traceback import format_exc

import toga
from toga.app import App
from toga.style import Pack
from toga.dialogs import (
    SelectFolderDialog,
    OpenFileDialog,
    InfoDialog,
    StackTraceDialog,
)

from cashd_core import CashdEnv, const
from cashd_core.conf import (
    AreaCodeNumber,
    BackupPlaces,
    BackupOnTransaction,
    CompanyName,
    CompanyAddress,
    CompanyContact,
    DefaultState,
    DefaultCity,
    ForceBackupOnClose,
    RowsPerPage,
    TransactionsPerBackup,
    TransactionsToBackup,
)
from cashd import widget
from cashd.style.vars import (
    user_input,
    HEADING,
    FULL_CONTENTS,
    PAGE_BODY,
)
from cashd.pages.base import BaseSection
from cashd.style.compose import ComposedBox, mod


class ConfigSection(BaseSection):
    def __init__(self, app: App, env: CashdEnv):
        super().__init__(app, env)

        self.company_info = widget.form.FormHandler(n_cols=1)
        self.company_info.add_fields(
            fields=[
                widget.form.FormField(
                    label="Nome da empresa",
                    input_widget=toga.TextInput(
                        value=self.env.cfg.get(CompanyName),
                        on_change=lambda w: self.env.cfg.set(CompanyName, w.value),
                    ),
                ),
                widget.form.FormField(
                    label="Local",
                    input_widget=toga.TextInput(
                        value=self.env.cfg.get(CompanyAddress),
                        on_change=lambda w: self.env.cfg.set(CompanyAddress, w.value),
                    ),
                ),
                widget.form.FormField(
                    label="Informação de contato",
                    input_widget=toga.TextInput(
                        value=self.env.cfg.get(CompanyContact),
                        on_change=lambda w: self.env.cfg.set(CompanyContact, w.value),
                    ),
                ),
            ],
        )
        for field in self.company_info.fields.values():
            field.input.width = const.FORM_WIDTH - 5

        self.default_values = widget.form.FormHandler(n_cols=2)
        self.default_values.add_fields(
            fields=[
                widget.form.FormField(
                    label="Estado",
                    input_widget=toga.Selection(
                        items=const.ESTADOS,
                        value=self.env.cfg.get(DefaultState),
                        on_change=lambda w: self.env.cfg.set(DefaultState, w.value),
                    ),
                ),
                widget.form.FormField(
                    label="Cidade",
                    input_widget=toga.TextInput(
                        value=self.env.cfg.get(DefaultCity),
                        on_change=lambda w: self.env.cfg.set(DefaultCity, w.value),
                        on_lose_focus=self.set_title_case,
                    ),
                ),
                widget.form.FormField(
                    label="Número de DDD",
                    input_widget=toga.Selection(
                        items=const.DDD,
                        value=self.env.cfg.get(AreaCodeNumber),
                        on_change=lambda w: self.env.cfg.set(AreaCodeNumber, w.value),
                    ),
                ),
                widget.form.FormField(
                    label="Linhas por página",
                    input_widget=toga.NumberInput(
                        value=self.env.cfg.get(RowsPerPage),
                        on_change=lambda w: self.env.cfg.set(RowsPerPage, int(w.value)),
                        max=500,
                        min=50,
                        step=10,
                    ),
                ),
            ]
        )

        self.backup_places = toga.Table(
            columns=["Local"], show_headings=False, data=self.env.cfg.get(BackupPlaces)
        )
        self.backup_places_actions = ComposedBox(
            mod.FONT_SIZE(9),
            mod.END_ACROSS,
            children=[
                toga.Button("Adicionar", on_press=self.add_backup_dir),
                toga.Button("Remover", on_press=self.rm_backup_dir),
            ],
        )

        self.transac_to_backup_amount = widget.form.FormField(
            label="Qtd. de transações",
            input_widget=toga.NumberInput(
                min=5,
                max=60,
                value=self.env.cfg.get(TransactionsPerBackup),
                on_change=self.upd_transactions_per_backup,
            ),
            id="transac_to_backup_input",
            stretch=False,
        )
        self.transac_to_backup_amount.input.style.width = 120

        self.backup_on_transac = widget.GroupBox(
            title="Backup ao registrar transações",
            on_change=self.upd_backup_on_transaction,
            style=Pack(
                direction="column",
                width=const.FORM_WIDTH,
                margin_top=40 if toga.backend == "toga_qt" else 15,
                margin_bottom=4,
            ),
            children=[
                toga.Column(
                    style=Pack(margin_top=25 if toga.backend == "toga_gtk" else 0),
                    children=[
                        self.transac_to_backup_amount,
                        toga.Label(
                            "Realiza um backup silenciosamente depois que uma "
                            "quantidade de\ntransações é registrada.",
                            style=Pack(margin=(6, 0, 10, 5), font_size=9, color="gray"),
                        ),
                    ],
                )
            ],
        )
        self.transac_to_backup_amount.input.readonly = self.env.cfg.get(
            BackupOnTransaction
        )
        self.backup_on_transac.value = self.env.cfg.get(BackupOnTransaction)

        self.backup_on_close = ComposedBox(
            mod.ROW,
            mod.CENTER_ACROSS,
            mod.MARGIN(t=25),
            children=[
                widget.Checkbox(
                    text="Forçar backup ao fechar",
                    value=self.env.cfg.get(ForceBackupOnClose),
                    on_change=lambda w: self.env.cfg.set(ForceBackupOnClose, w.value),
                    style=Pack(margin=(0, 0, 0, 10), font_size=10),
                ),
                toga.Label(
                    "Se desativado, isto só acontecerá se o banco de dados tiver "
                    "aumentado de\ntamanho desde o último backup.",
                    style=Pack(font_size=9, margin=(6, 0, 10, 5), color="gray"),
                ),
            ],
        )

        self.backup_actions = widget.form.FormHandler(n_cols=2)
        self.backup_actions.add_fields(
            fields=[
                widget.form.FormField(
                    label="Ações",
                    input_widget=toga.Button(
                        "Carregar backup", on_press=self.load_backup
                    ),
                    description="Esta operação é reversível, consulte\na documentação.",
                    id="load_backup_button",
                ),
                widget.form.FormField(
                    label="",
                    input_widget=toga.Button("Fazer backup", on_press=self.run_backup),
                    description="Backups serão salvos nos\n'Locais de backup'.",
                    id="run_backup_button",
                ),
            ],
        )

        self.company_info_section = toga.Box(
            style=Pack(direction="column", width=const.FORM_WIDTH),
            children=[
                toga.Label("Informações da empresa", style=HEADING),
                toga.Divider(),
                self.company_info.widget,
            ],
        )

        self.default_values_section = toga.Box(
            style=Pack(direction="column", width=const.FORM_WIDTH),
            children=[
                toga.Label("Valores padrão", style=HEADING),
                toga.Divider(),
                self.default_values.widget,
            ],
        )

        self.backup_section = toga.Box(
            style=Pack(direction="column", width=const.FORM_WIDTH),
            children=[
                toga.Label("Backup", style=HEADING),
                toga.Divider(),
                self.backup_places,
                self.backup_places_actions,
                self.backup_on_close,
                self.backup_on_transac,
                self.backup_actions.widget,
            ],
        )

        self.sections = ComposedBox(
            mod.STRETCH,
            mod.V,
            mod.CENTER_ACROSS,
            children=[
                self.company_info_section,
                self.default_values_section,
                self.backup_section,
            ],
        )
        self.full_contents = toga.ScrollContainer(content=self.sections)

    def upd_backup_on_transaction(self, widget: widget.GroupBox):
        self.env.cfg.set(BackupOnTransaction, widget.value)
        self.transac_to_backup_amount.input.readonly = not widget.value
        widget.refresh()

    def upd_transactions_per_backup(self, widget: toga.NumberInput):
        value = int(widget.value)
        self.env.cfg.set(TransactionsPerBackup, value)
        self.env.cfg.set(TransactionsToBackup, value)

    def set_title_case(self, widget: toga.TextInput):
        """Runs upon losing focus, set the text field value to title case."""
        value = widget.value.title()
        widget.value = value

    async def add_backup_dir(self, widget: toga.Button):
        """Prompts the user to add a new directory where the backups will be stored."""
        dialog = SelectFolderDialog(title="Adicionar um local de backup")
        directory = await dialog._show(widget.window)
        if not directory:
            return
        places = self.env.cfg.get(BackupPlaces)
        self.env.cfg.set(BackupPlaces, places + [directory])
        print(f"Added backup place: {directory}")

    def rm_backup_dir(self, widget: toga.Button):
        """Removes the selected item from the 'backup places' list."""
        selected_item = self.backup_places.selection
        if not selected_item:
            return
        places = self.env.cfg.get(BackupPlaces)
        if selected_item in places:
            places.remove(selected_item)
        self.env.cfg.set(BackupPlaces, places)
        widget.refresh()

    async def run_backup(self, widget: toga.Button):
        """Performs a backup of the database to cashd's data dir and to the backup places."""
        try:
            self.env.bkp.create(force=True)
            backup.run(force=True)
        except Exception:
            dialog = StackTraceDialog(
                title="Erro no backup de dados",
                message="Erro inesperado ao realizar backup.",
                content=format_exc(),
                retry=False,
            )
            dialog._show(window=widget.window)
        else:
            dialog = InfoDialog(
                "Sucesso no backup de dados",
                "Backup de dados realizado com sucesso para os locais de backup.",
            )
            dialog._show(window=widget.window)

    async def load_backup(self, widget: toga.Button):
        """Prompts the user to select a backup file to be loaded as current database."""
        dialog = OpenFileDialog(
            "Escolha um arquivo de backup", file_types=["db", "sqlite"]
        )
        file_path = await dialog._show(window=widget.window)
        if not file_path:
            return
        backup.load(file=file_path)
