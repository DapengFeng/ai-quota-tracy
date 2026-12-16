"""Keep menu items stable while quota values change in the background."""

import gi

from .presentation import Group, Service

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402


class QuotaMenu:
    def __init__(self, stop):
        self.widget = Gtk.Menu()
        self._stop = stop
        self._shape = ()
        self._details = []
        self._error = None

    def update(self, groups: list[Group]) -> None:
        shape = tuple((service, len(lines)) for service, lines in groups)
        if shape == self._shape:
            values = (line for _, lines in groups for line in lines)
            for item, text in zip(self._details, values, strict=True):
                if item.get_label() != text:
                    item.set_label(text)
            return

        self._shape = shape
        self._details.clear()
        self._error = None
        for child in self.widget.get_children():
            child.destroy()
        for service, lines in groups:
            self._item(service.name, self._launch, service)
            self._details.extend(self._item(text) for text in lines)
            self.widget.append(Gtk.SeparatorMenuItem())
        self._item("Quit", self._stop)
        self.widget.show_all()

    def _item(self, label: str, callback=None, *args) -> Gtk.MenuItem:
        item = Gtk.MenuItem.new_with_label(label)
        if callback:
            item.connect("activate", callback, *args)
        else:
            item.set_sensitive(False)
        self.widget.append(item)
        return item

    def _launch(self, _item, service: Service) -> None:
        if self._error:
            self._error.destroy()
            self._error = None
        try:
            app = Gio.DesktopAppInfo.new(service.desktop_file)
            if app and app.launch([], None):
                return
        except GLib.Error:
            pass
        self._error = Gtk.MenuItem.new_with_label(
            f"Could not launch {service.name}"
        )
        self._error.set_sensitive(False)
        self.widget.insert(self._error, len(self.widget.get_children()) - 1)
        self._error.show()
