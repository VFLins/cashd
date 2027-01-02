import toga
from PySide6.QtCore import Qt

def set_theme(app: toga.App):
    app._impl.native.styleHints().setColorScheme(Qt.ColorScheme.Light)
        app._impl.native.setStyle("fusion")
