"""
Local-first application that helps you handle cash flow records quickly!
"""

import asyncio
import traceback
import webbrowser
from typing import Type
from importlib.metadata import version
import toga
from toga.command import Command
from toga.style import Pack
from toga.style.pack import ROW

from cashd_core import CashdEnv
from cashd_core.conf import ForceBackupOnClose
from cashd import pages, const, style


if toga.platform.backend == "toga_qt":
    from PySide6.QtCore import Qt
    from cashd.tweak import qt as tweak


ENV = CashdEnv()


class Cashd(toga.App):
    def __init__(self, env: CashdEnv, *args, **kwargs):
        """Instantiating this class will Start the Cashd app.

        :param env: A cashd_core.CashEnv object.
        :param args: Positional arguments passed to ``toga.App``.
        :param kwargs: Keyword arguments passed to ``toga.App``.
        """
        self.env = env
        super().__init__(*args, **kwargs)

    def startup(self):
        """Construct and show the Toga application."""

        if toga.platform.backend == "toga_qt":
            tweak.font.set_base_font_size(10)
            self._impl.native.styleHints().setColorScheme(Qt.ColorScheme.Light)
            self._impl.native.setStyle("fusion")

        self.main_section = pages.TransacSection(app=self, env=self.env)
        self.stats_section = pages.StatisticsSection(app=self, env=self.env)
        self.new_customer_section = pages.CreateCustomerSection(app=self, env=self.env)
        self.conf_section = pages.ConfigSection(app=self, env=self.env)

        self.responsive_layout_task = self.loop.create_task(
            coro=self.main_section.responsive_layout_listener()
        )
        self.responsive_layout_task.add_done_callback(self._listener_finished)

        self.main_box = toga.ScrollContainer(
            style=Pack(direction=ROW, flex=1),
            content=self.main_section.full_contents,
        )

        ###############
        # MAIN WINDOW #
        ###############

        self.main_window = toga.MainWindow(
            title=self.formal_name,
            size=(800, 640),
            resizable=True,
            on_close=self.on_close,
        )
        self.main_window.min_size = (420, 490)
        self.main_window.content = self.main_box
        group_main = toga.command.Group("Cashd", order=10)
        group_navigate = toga.command.Group("Navegar", order=20)
        group_help = toga.command.Group("Ajuda", order=30)
        self.main_window.toolbar.add(
            Command(
                order=3,
                text="Configurações",
                action=self.set_context_content,
                icon=const.ICON_CONFIG,
                group=group_navigate,
            ),
            Command(
                order=2,
                text="Estatísticas",
                action=self.set_context_content,
                icon=const.ICON_STATS,
                group=group_navigate,
            ),
            Command(
                order=1,
                text="Novo Cliente",
                action=self.set_context_content,
                icon=const.ICON_CONTAS,
                group=group_navigate,
            ),
            Command(
                order=0,
                text="Transações",
                action=self.set_context_content,
                icon=const.ICON_TRANSAC,
                enabled=False,
                group=group_navigate,
            ),
        )
        self.commands[Command.EXIT].text = "Encerrar"
        self.commands[Command.EXIT].group = group_main
        self.commands[Command.ABOUT].text = "Sobre"
        self.commands[Command.ABOUT].group = group_help
        if toga.backend != "toga_qt":
            self.commands[Command.VISIT_HOMEPAGE].text = "Documentação"
            self.commands[Command.VISIT_HOMEPAGE].group = group_help
        self.main_window.show()

    # Methods
    def _listener_finished(self, task):
        if task.cancelled():
            print("Layout listener cancelled")
        elif task.exception() is not None:
            print("Layout listener erroed, traceback:")
            traceback.print_exception(task.exception())
        else:
            print("Layout listener ended without exceptions")

    async def set_context_content(self, command: Command):
        contents = {
            "Transações": self.main_section,
            "Novo Cliente": self.new_customer_section,
            "Estatísticas": self.stats_section,
            "Configurações": self.conf_section,
        }
        # disable clicked command, enable all others
        for toolbar_command in self.main_window.toolbar:
            if toolbar_command.id == command.id:
                toolbar_command.enabled = False
            else:
                toolbar_command.enabled = True
        # set main_box's contents
        current_section: Type[pages.BaseSection] = contents.get(command.text)
        current_section.update_data_widgets()
        self.main_box.content = current_section.full_contents
        # wait all coroutines to complete
        # https://stackoverflow.com/a/68629884
        self.loop.create_task(self.handle_layout_listener(command=command))
        await asyncio.gather(*asyncio.all_tasks() - {asyncio.current_task()})

    async def handle_layout_listener(self, command: Command):
        coroutines = {
            "Transações": self.main_section.responsive_layout_listener(),
            "Novo Cliente": self.new_customer_section.responsive_layout_listener(),
            "Estatísticas": self.stats_section.responsive_layout_listener(),
            "Configurações": self.conf_section.responsive_layout_listener(),
        }
        try:
            cancelled = self.responsive_layout_task.cancel()
            await self.responsive_layout_task
            if not cancelled:
                print(
                    f"Layout listener de {command.text} concluído: ",
                    self.responsive_layout_task.done(),
                )
        except asyncio.CancelledError:
            print(f"Layout listener de '{command.text}' interrompido.")
        finally:
            coro = coroutines.get(command.text)
            print(f"Iniciando layout listener de '{command.text}'.")
            self.responsive_layout_task = self.loop.create_task(coro)
            await asyncio.gather(*asyncio.all_tasks() - {asyncio.current_task()})

    def about(self):
        """Overrides the default 'About' dialog, displaying a custom message."""
        content_width = 320
        self.about_window = toga.Window(
            title="Sobre o Cashd",
            resizable=False,
            minimizable=False,
            size=(360, 190),
        )

        desc_title = toga.Label("Descrição", style=style.vars.HEADING)
        desc_label = toga.Label(
            "Um aplicativo local-first, que te ajuda a controlar \nsuas vendas no "
            "fiado sem deixar de respeitar a\nprivacidade dos seus dados.",
        )
        desc_block = toga.Column(
            style=Pack(width=content_width), children=[desc_title, desc_label]
        )

        version_title = toga.Label("Versão", style=style.vars.HEADING)
        version_label = toga.Label(
            f"Cashd v{version('cashd')} | Toga v{version('toga')}"
        )
        version_block = toga.Column(
            style=Pack(width=content_width), children=[version_title, version_label]
        )

        madeby_title = toga.Label("Desenvolvido por", style=style.vars.HEADING)
        madeby_label = toga.ImageView(const.VITORLINS_LOGO, style=Pack(margin=(20, 0)))
        madeby_block = toga.Column(
            style=Pack(width=content_width), children=[madeby_title, madeby_label]
        )

        close_button = toga.Button(
            "OK",
            style=Pack(width=80, margin=(20, 0)),
            on_press=lambda w: self.about_window.close(),
        )
        contact_button = toga.Button(
            "Entre em contato",
            style=Pack(width=140, margin=(20, 5, 0)),
            on_press=lambda w: webbrowser.open("https://vitorlins.com.br/contato/"),
        )
        actions_block = toga.Column(
            style=Pack(width=content_width, align_items="end"),
            children=[toga.Row(children=[contact_button, close_button])],
        )

        full_contents = toga.Column(
            style=Pack(align_items="center"),
            children=[desc_block, version_block, madeby_block, actions_block],
        )

        self.about_window.content = full_contents
        self.about_window.show()

    def on_close(self, window):
        force_backup = self.env.cfg.get(ForceBackupOnClose)
        if force_backup:
            self.env.bkp.create(force=True)
        print(f"Backup on close routine finished with {force_backup=}")
        return True


def main():
    return Cashd(
        env=ENV,
        formal_name="Cashd",
        app_id="br.com.vitorlins.cashd",
        home_page="https://vitorlins.com.br/software/cashd",
    )
