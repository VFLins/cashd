import toga

if toga.backend == "toga_qt":
    from .qt import font, theme
else:
    from .base import font, theme
