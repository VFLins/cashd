from sys import platform
from copy import copy
from typing import Type, Literal, NewType
import subprocess

if platform == "win32":
    import clr

    clr.AddReference("System.Windows.Forms")
    from System.Windows.Forms import HorizontalAlignment as h_align

from toga import backend
from toga.colors import TRANSPARENT
from toga.style import Pack
from toga.style.pack import COLUMN, ROW
from toga.widgets.base import Widget
from toga.widgets.table import Table
from toga import (
    TextInput,
    Selection,
    NumberInput,
    Button,
    Box,
)

from cashd import const


def set_col_alignments(table: Table, alignments: list[Literal["l", "c", "r"]]):
    """Set alignment for columns of `table`, the first item in `alignments` will
    apply alignment to the first column, and so on.

    On windows, the first column will always align to the left.
    """
    native_table = table._impl.native
    match backend:
        case "toga_winforms":
            winforms_align_cols(native_table, alignments)
        case "toga_gtk":
            gtk_align_cols(native_table, alignments)
        case "toga_qt":
            qt_align_cols(native_table, alignments)
        case _:
            print(f"Cannot set table alignment on {platform=}")


def winforms_align_cols(native_table, alignments: list[Literal["l", "c", "r"]]):
    if backend != "toga_winforms":
        raise ImportError("This must be called under toga.backend='toga_winforms'")

    align_map = {"l": h_align.Left, "c": h_align.Center, "r": h_align.Right}
    for i, al in enumerate(alignments):
        native_table.Columns[i].TextAlign = align_map[al]


def gtk_align_cols(native_table, alignments: list[Literal["l", "c", "r"]]):
    if backend != "toga_gtk":
        raise ImportError("This must be called under toga.backend='toga_gtk'")

    native_table = native_table.get_child()
    align_map = {"l": 0.0, "c": 0.5, "r": 1.0}
    for i, al in enumerate(alignments):
        # Align heading
        column = native_table.get_column(i)
        column.set_alignment(align_map[al])
        # Toga-GTK cells include [Gtk.CellRendererPixbuf, Gtk.CellRendererText]
        # Setting alignment only to the text renderer
        cell_text = column.get_cells()[1]
        cell_text.set_property("xalign", align_map[al])
    # Redraw table with new alignment
    native_table.queue_draw()


def qt_align_cols(native_table, alignments: list[Literal["l", "c", "r"]]):
    if backend != "toga_qt":
        raise ImportError("This must be called under toga.backend='toga_qt'")

    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QStyledItemDelegate

    class AlignDelegate(QStyledItemDelegate):
        def __init__(self, alignment, parent):
            super().__init__(parent)
            self.alignment = alignment

        def initStyleOption(self, option, index):
            super().initStyleOption(option, index)
            option.displayAlignment = self.alignment | Qt.AlignmentFlag.AlignVCenter

    flags = {
        "l": Qt.AlignmentFlag.AlignLeft,
        "c": Qt.AlignmentFlag.AlignHCenter,
        "r": Qt.AlignmentFlag.AlignRight,
    }
    for i, al in enumerate(alignments):
        native_table.setItemDelegateForColumn(i, AlignDelegate(flags[al], native_table))


def user_input(widget_type: Type[Widget]) -> Pack:
    """Returns the default style for the user input's form element."""
    if widget_type in [TextInput, Button]:
        out = Pack(margin=(0, 5), width=160)
    elif widget_type is NumberInput:
        out = _system_based_number_input_style()
    elif widget_type is Selection:
        out = Pack(margin=(0, 5), width=110)
    else:
        out = Pack()
    return out


def selection_width():
    if platform == "linux":
        return const.FONT_SIZE * 14
    return const.FONT_SIZE * 12


BUTTON_STYLE = Pack(width=120, margin=(30, 20))
SMALL_BUTTON = Pack(
    font_size=const.FONT_SIZE - 2, margin=(5, 5, 5, 0), width=68, height=24
)
ROW_OF_BUTTONS = Pack(
    direction=ROW,
    align_items="center",
)
VERTICAL_BOX = Pack(
    direction=COLUMN,
    align_items="center",
)
FILLING_VERTICAL_BOX = Pack(
    direction=COLUMN,
    align_items="center",
    flex=1,
)
HORIZONTAL_BOX = Pack(
    direction=ROW,
    width=const.CONTENT_WIDTH,
    align_items="center",
    flex=1,
    margin=(10, 0),
    background_color=TRANSPARENT,
)
FULL_CONTENTS = Pack(
    direction=COLUMN,
    align_items="center",
    margin=(0, 0, 20, 0),
)
PAGE_BODY = Pack(
    flex=1,
    width=const.CONTENT_WIDTH + 10,
    direction=COLUMN,
    align_items="center",
)
TABLE_OF_DATA = Pack(
    flex=1, font_size=const.FONT_SIZE, width=const.FORM_WIDTH, align_items="start"
)
INLINE_LABEL = Pack(margin=15)
GENERIC_LABEL = Pack(
    width=const.CONTENT_WIDTH,
    align_items="start",
    margin=(0, 0, 22, 0),
)
SHORT_FIELD = Pack(margin=8, width=180, font_size=const.FONT_SIZE)
VERTICAL_ALIGNED_BUTTON = Pack(font_size=const.FONT_SIZE, flex=1, margin=(5, 10))
HORIZONTAL_ALIGNED_BUTTON = Pack(
    margin=(5, 10, 10, 0), width=120, font_size=const.FONT_SIZE
)
BIG_BUTTON = Pack(
    margin=10,
    width=const.FONT_SIZE * 3,
    height=const.FONT_SIZE * 3,
    font_size=const.FONT_SIZE,
)
CONTEXT_BUTTON = Pack(
    font_size=const.FONT_SIZE,
    margin=(20, 0, 10, 5),
    width=90,
)
HEADING = Pack(
    font_size=const.BIG_FONT_SIZE,
    font_weight="bold",
    width=const.CONTENT_WIDTH,
    margin=(20, 5, 5, 0),
)
WIDE_SELECTION = Pack(margin=(0, 5), width=210, font_size=const.FONT_SIZE)


def _system_based_number_input_style() -> Pack:
    """OS based style for a `toga.NumberInput` element used as form input field."""
    if backend == "toga_gtk":
        # GTK Number input takes more space than registered to the right,
        # the margin is added to provide clearance for other widgets inline,
        # and also to adjust alignment.
        out = Pack(margin=(0, 15, 0, 5), font_size=const.FONT_SIZE)
    else:
        out = Pack(margin=(0, 5), font_size=const.FONT_SIZE)
    return out
