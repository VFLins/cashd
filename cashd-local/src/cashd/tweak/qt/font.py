"""Change the base font size of a toga-qt app."""

from PySide6.QtWidgets import QApplication
from toga.fonts import SYSTEM_DEFAULT_FONT_SIZE
from toga_qt.fonts import Font

_original_assign = Font._assign_native


def set_base_font_size(size: int):
    """Call at the start of startup(), before creating any widget."""

    def assign(self, font):
        _original_assign(self, font)
        # Fonts with an explicit size in the app's code are left alone.
        if self.interface.size == SYSTEM_DEFAULT_FONT_SIZE:
            self.native.setPointSizeF(size)

    Font._assign_native = assign

    # Menus, tabs, dialogs and other parts that have no Toga style.
    font = QApplication.font()
    font.setPointSizeF(size)
    QApplication.setFont(font)
