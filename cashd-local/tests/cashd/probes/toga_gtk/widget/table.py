from toga_gtk.libs import Gtk

from tests.cashd.probes.base import SimpleProbe


class Table(SimpleProbe):
    """Selects rows of a `toga.Table` the way a user would (GTK)."""

    def select(self, index: int):
        self.impl.selection.select_path(Gtk.TreePath.new_from_string(str(index)))

    def unselect(self):
        self.impl.selection.unselect_all()
