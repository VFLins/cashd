from __future__ import annotations

from PySide6.QtCore import QRect
from PySide6.QtWidgets import QGroupBox, QStyle, QStyleOptionGroupBox
from toga_qt.widgets.base import Widget
from travertino.size import at_least

# Places the title (and checkbox) over the top border, as in GTK.
STYLE = """
QGroupBox {
    border: 1px solid #b4b4b4;
    border-radius: 4px;
    margin-top: 0.65em;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 8px;
    padding: 0 4px;
}
"""


class GroupBox(Widget):
    """GroupBox implementation in Qt."""

    def create(self):
        self.native = QGroupBox()
        self.native.setStyleSheet(STYLE)
        self.native.toggled.connect(self.checked_changed)
        # Kept while the checkbox is hidden, as in the GTK implementation.
        self._checked = False

    def set_title(self, title: str | None):
        # "&" marks a keyboard shortcut in Qt, so it has to be doubled.
        self.native.setTitle((title or "").replace("&", "&&"))
        self.interface.refresh()

    def set_checkbox_visible(self, visible: bool):
        if visible == self.native.isCheckable():
            return
        # Showing or hiding the checkbox must not fire on_change.
        self.native.blockSignals(True)
        self.native.setCheckable(visible)
        if visible:
            # Qt checks the box by default.
            self.native.setChecked(self._checked)
        self.native.blockSignals(False)
        self.interface.refresh()

    def get_value(self) -> bool | None:
        if not self.native.isCheckable():
            return None
        return self.native.isChecked()

    def set_value(self, value: bool):
        if self.native.isCheckable():
            self.native.setChecked(value)

    def checked_changed(self, checked: bool):
        self._checked = checked
        self.interface.on_change()

    def set_bounds(self, x, y, width, height):
        # Draw the frame around the area occupied by the children.
        top, right, bottom, left = self.insets
        super().set_bounds(
            x - left, y - top, width + left + right, height + top + bottom
        )

    def rehint(self):
        self.interface.intrinsic.width = at_least(0)
        self.interface.intrinsic.height = at_least(0)

    @property
    def insets(self) -> tuple[int, int, int, int]:
        """Space taken by the title and frame, which varies between Qt styles."""
        option = QStyleOptionGroupBox()
        self.native.initStyleOption(option)
        option.rect = QRect(0, 0, 200, 200)
        contents = self.native.style().subControlRect(
            QStyle.CC_GroupBox, option, QStyle.SC_GroupBoxContents, self.native
        )
        extra = 8 if self.native.isCheckable() else 4
        return contents.top() + extra, 6, 6, 6
