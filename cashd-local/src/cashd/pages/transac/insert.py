from typing import TYPE_CHECKING
from toga.style import Pack
import datetime as dt
import toga
import sys
import re

from cashd_core.fmt import FmtCurrency
from cashd_core.data import table
from cashd import const, widget
from cashd.style.compose import ComposedBox, mod


if TYPE_CHECKING:
    from . import TransacSection


class Subsection:
    FIELD_WIDTH = 190

    def __init__(self, parent: "TransacSection"):
        self.parent = parent

        self.date = widget.form.FormField(
            label="Data",
            input_widget=widget.DateInput(style=Pack(width=self.FIELD_WIDTH)),
        )
        """Custom date input form from 'Inserir transação' context."""

        self.amount_label = toga.Label(
            "Valor: R$ 0,00",
            style=Pack(margin=(20, 5, 9, 5)),
        )
        """Label that dynamically displays the currency amount that will be
        inserted by the user.
        """

        self.amount_input = toga.TextInput(
            style=Pack(width=self.FIELD_WIDTH),
            placeholder="0,00",
            on_change=self.update_amount_label,
            on_confirm=self.insert_transaction,
        )
        """Text input that only allows integer and decimal numbers. Receives the
        currency amount of the transaction.
        """
        # This input shall be enabled after checking if there are any
        # customers registered
        self.amount_input.enabled = False

        self.confirm_button = toga.Button(
            "Inserir",
            enabled=False,
            on_press=self.insert_transaction,
            style=Pack(margin_top=25, width=100),
        )
        """Button to write the transaction with date and currency amount inserted
        by the user to the database.
        """

        self.full_contents = ComposedBox(
            mod.COLUMNS(1, mod.START_ACROSS, mod.WIDTH(self.FIELD_WIDTH)),
            mod.V,
            mod.CENTER_ACROSS,
            children=[
                self.date,
                self.amount_label,
                self.amount_input,
                self.confirm_button,
            ],
        )
        if sys.platform == "win32":
            self.full_contents.style.background_color = "#F9F9F9"

    def insert_transaction(self, widget: toga.Button):
        """Register transaction data to the database."""
        customer = self.parent.SELECTED_CUSTOMER
        amount_input = FmtCurrency(text=self.amount_input.value)
        if not amount_input.is_valid():
            return
        transac = table.Transaction(
            IdCliente=customer.Id,
            CarimboTempo=dt.datetime.now(),
            DataTransac=self.date.input.value,
            Valor=amount_input.value,
        )
        self.parent.env.transactions.add(transac)
        self.confirm_button.enabled = False
        self.amount_input.value = ""
        self.parent._upd_selected_info()
        widget.refresh()

    def update_amount_label(self, widget: toga.TextInput):
        """Updates the `SubsectionAddTransac.amount_label` to reflect the amount
        typed by the user.
        """
        customer = self.parent.SELECTED_CUSTOMER
        constrained_value = re.sub(r"[^\d,-]", "", widget.value)
        widget.value = constrained_value
        amount_input = FmtCurrency(text=widget.value)
        self.amount_label.text = f"Valor: R$ {amount_input.display_value or '0,00'}"
        self.confirm_button.enabled = False
        if amount_input.is_valid() and customer.required_fields_are_filled():
            # Enables button if a valid customer is selected
            self.confirm_button.enabled = True
