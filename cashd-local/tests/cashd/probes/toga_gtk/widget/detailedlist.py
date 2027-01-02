from tests.cashd.probes.base import SimpleProbe


class DetailedList(SimpleProbe):
    """Selects rows of a `toga.DetailedList` the way a user would (GTK)."""

    @property
    def listbox(self):
        return self.impl.native_detailedlist

    def select(self, index: int):
        row = self.listbox.get_row_at_index(index)
        assert row is not None, f"No row at {index=}"
        self.listbox.select_row(row)

    def unselect(self):
        self.listbox.unselect_all()
