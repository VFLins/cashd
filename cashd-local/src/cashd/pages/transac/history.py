import toga

from toga.sources import AccessorColumn
from toga.style import Pack
from typing import TYPE_CHECKING

from cashd_core import pdf
from cashd_core.fmt import FmtCurrency
from cashd.style.compose import mod, ComposedBox
from cashd.style.vars import set_col_alignments


if TYPE_CHECKING:
    from . import TransacSection


class Subsection:
    def __init__(self, parent: "TransacSection"):
        self.parent = parent
        customer = parent.SELECTED_CUSTOMER

        self.table = toga.Table(
            style=Pack(flex=1, width=300, margin=(8, 0)),
            data=parent.env.customers.transactions(customer.Id),
            columns=[
                AccessorColumn(heading="Data", accessor="DataTransac"),
                AccessorColumn(heading="Valor (R$)", accessor="FmtValor"),
            ],
            on_select=self.select_transac,
        )
        """Table containing all transactions of the currently selected customer."""
        set_col_alignments(self.table, ["l", "r"])

        self.remove_button = toga.Button(
            "Remover selecionado", enabled=False, on_press=self.remove_transac
        )
        """Button to remove the selected transaction on `transaction_history_table`."""

        self.export_button = toga.Button(
            "Exportar",
            style=Pack(margin_left=10),
            enabled=False,
            on_press=self.export_transac,
        )
        """Button to open the dialog for printing the last few transactions registered
        and current owed amount. This feature is aimed for thermal printers.
        """

        self.options_container = ComposedBox(
            mod.H,
            mod.MARGIN(r=16, t=8, b=4),
            mod.GAP(8),
            children=[self.export_button, self.remove_button],
        )
        self.table_container = ComposedBox(
            mod.COLUMNS(1, mod.STRETCH, mod.CENTER_ACROSS),
            mod.STRETCH,
            children=[self.table],
        )

        self.full_contents = ComposedBox(
            mod.V,
            mod.END_ACROSS,
            children=[self.table_container, self.options_container],
        )
        if toga.backend == "toga_winforms":
            self.table_container.style.background_color = "#F9F9F9"

    def select_transac(self, widget):
        self.remove_button.enabled = True
        if widget.selection is None:
            self.remove_button.enabled = False

    async def export_transac(self, widget: toga.Button):
        customer = self.parent.SELECTED_CUSTOMER
        try:
            doc = pdf.model.invoice.CustomerTransactions(
                customer_id=customer.Id,
                document_dir=self.parent.env.documents_dir,
                db=self.parent.env.db,
                cfg=self.parent.env.cfg,
            )
            doc.render()
        except ValueError:
            error = toga.ErrorDialog(
                title="Erro processando conteúdo do documento",
                message="Um conjunto de caractéres inválidos foram encontrados nas "
                "informações da empresa, corrija os dados inseridos em:\n\n"
                "Configurações > Informações da empresa\n\ne tente novamente.",
            )
            await widget.app.dialog(error)
        else:
            info = toga.InfoDialog(
                "Documento criado com sucesso",
                "O documento será aberto em outro aplicativo.",
            )
            await widget.app.dialog(info)
            doc.launch_file()

    async def remove_transac(self, widget: toga.Button):
        try:
            transac_id = self.table.selection.Id
        except AttributeError:
            # Will raise this if somehow there aren't any rows
            # selected but the button is enabled and clicked.
            # Doing this, since there is no 'on_unselect' or
            # 'on_lose_focus' trigger.
            widget.enabled = False
        else:
            transac = self.parent.env.transactions.get(transac_id)
            value = FmtCurrency(cents=transac.Valor)
            confirm = toga.ConfirmDialog(
                title="Remover transação?",
                message=f"Data: {transac.DataTransac}\nValor: {value.display_value}",
            )
            if await widget.app.dialog(confirm):
                self.parent.env.transactions.delete(transac_id)
                self.parent._upd_selected_info()
                customer = self.parent.SELECTED_CUSTOMER
                self.table.data = self.parent.env.customers.transactions(customer.Id)
                print(f"Removed {transac_id=} from {customer.get_fullname()}")
