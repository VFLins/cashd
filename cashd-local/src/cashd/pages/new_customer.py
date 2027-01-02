import toga
from toga.style import Pack
from toga.app import App

from cashd_core import CashdEnv
from cashd_core.data import table
from .base import BaseSection
from cashd import style, widget
from cashd.style.compose import ComposedBox, mod
from cashd.style.vars import (
    CONTEXT_BUTTON,
    FULL_CONTENTS,
)
from cashd.widget.form import FormHandler


class CreateCustomerSection(BaseSection):
    def __init__(self, app: App, env: CashdEnv):
        super().__init__(app, env)
        # Winforms erroes if this class is instantiated outside a class function
        self.customer_form = FormHandler(n_cols=2, on_change=self.change_fields)
        self.customer_form.add_table_fields(
            table=table.get_default_customer(cfg=self.env.cfg)
        )

        self.undo_button = toga.Button(
            "Desfazer",
            enabled=False,
            on_press=self.undo_changes,
            style=CONTEXT_BUTTON,
        )
        self.confirm_button = toga.Button(
            "Confirmar",
            enabled=False,
            on_press=self.confirm_changes,
            style=CONTEXT_BUTTON,
        )
        self.controls = ComposedBox(
            mod.H,
            mod.END_ALONG,
            mod.WIDTH(340),
            children=[self.undo_button, self.confirm_button],
        )
        self.full_contents = ComposedBox(
            mod.V,
            mod.CENTER_ACROSS,
            children=[self.customer_form.widget, self.controls],
        )

    def disable_buttons(self, widget: toga.Widget):
        self.undo_button.enabled = True
        self.confirm_button.enabled = True

    def undo_changes(self, widget: toga.Button):
        self.undo_button.enabled = False
        self.confirm_button.enabled = False
        self.update_data_widgets()

    def confirm_changes(self, widget: toga.Widget):
        new_data = self.customer_form.data
        customer = table.Customer(**new_data)
        try:
            self.env.customers.add(customer)
            print(f"Novo cliente adicionado: {new_data}")
        except ValueError as err:
            print(err)
        self.update_data_widgets()
        self.disable_buttons(widget=widget)

    def change_fields(self, widget: toga.Widget):
        """App's begaviour when any field of this form recieves user interaction."""
        if self.customer_form.required_fields_are_filled():
            self.confirm_button.enabled = True
        else:
            self.confirm_button.enabled = False
        self.undo_button.enabled = True

    def update_data_widgets(self):
        """Overrides inherited method, resets form to the default values."""
        self.customer_form.clear()
        self.customer_form.add_table_fields(
            table=table.get_default_customer(cfg=self.env.cfg)
        )

    async def rearrange_widgets(self):
        width, _ = self.window_size
        expected_n_cols = 3 if width > 530 else 2
        if self.customer_form.n_cols == expected_n_cols:
            return
        controls_width = 330 if expected_n_cols == 2 else 500
        self.controls.replace_modifiers(mod.H, mod.END_ALONG, mod.WIDTH(controls_width))
        self.customer_form.reshape(n_cols=expected_n_cols)
