"""Single-instance GTK application.

Only workers call the two quota clients.
"""

import signal
import time

import gi

from .indicator import Indicator
from .menu import QuotaMenu
from .monitor import QuotaMonitor

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

APP_ID = "io.local.AiQuotaTray"
OBJECT_PATH = "/io/local/AiQuotaTray"
ITEM_PATH = "/org/ayatana/NotificationItem/ai_quota_tray"


class QuotaApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)
        self.indicator = None
        self._sources = []
        for name, handler in (
            ("hover", self._hover),
            ("native-mode", self._native),
        ):
            action = Gio.SimpleAction.new(name, GLib.VariantType.new("b"))
            action.connect("activate", handler)
            self.add_action(action)

    def do_activate(self):
        if self.indicator is None:
            self.hold()
            self.monitor = QuotaMonitor()
            columns, groups = self.monitor.view()
            self.menu = QuotaMenu(self._stop)
            self.menu.update(groups)
            self.indicator = Indicator(
                self.menu.widget, columns, self._send_page
            )
            self._filter_id = self.get_dbus_connection().add_filter(
                self._event, None
            )
            self._sources.append(GLib.timeout_add_seconds(1, self._tick))
            for sig in (signal.SIGTERM, signal.SIGINT):
                self._sources.append(
                    GLib.unix_signal_add(
                        GLib.PRIORITY_DEFAULT, sig, self._stop
                    )
                )
        self.monitor.refresh()

    def _stop(self, *_):
        self.quit()
        return (
            GLib.SOURCE_CONTINUE
        )  # do_shutdown removes both Unix signal sources

    def do_shutdown(self):
        if self.indicator is not None:
            self.get_dbus_connection().remove_filter(self._filter_id)
            for source in self._sources:
                GLib.source_remove(source)
            self.indicator.close()
            self.indicator = None
        Gtk.Application.do_shutdown(self)

    def _send_page(
        self, name: str, values: tuple[str, ...], direction: int, manual: bool
    ):
        body = GLib.Variant("(sasib)", (name, list(values), direction, manual))
        self.get_dbus_connection().emit_signal(
            "org.gnome.Shell",
            OBJECT_PATH,
            APP_ID + ".Display",
            "PageChanged",
            body,
        )

    def _native(self, _action, value):
        if self.indicator:
            self.indicator.set_native(value.get_boolean())

    def _hover(self, _action, value):
        if self.indicator:
            self.indicator.carousel.set_hover(
                value.get_boolean(), time.monotonic()
            )

    def _event(self, _connection, message, incoming, _data):
        """Watch our calls without interrupting Ayatana's handlers."""
        if (
            not incoming
            or message.get_message_type() != Gio.DBusMessageType.METHOD_CALL
        ):
            return message
        path = message.get_path()
        method = (
            message.get_interface(),
            message.get_member(),
            message.get_signature(),
        )
        if path == ITEM_PATH and method == (
            "org.kde.StatusNotifierItem",
            "Scroll",
            "is",
        ):
            delta, _ = message.get_body().unpack()
            if delta:
                GLib.idle_add(self._scroll, 1 if delta > 0 else -1)
        elif path == ITEM_PATH + "/Menu" and method == (
            "com.canonical.dbusmenu",
            "Event",
            "isvu",
        ):
            item, event, _, _ = message.get_body().unpack()
            if item == 0 and event in ("opened", "closed"):
                GLib.idle_add(self._menu_changed, event == "opened")
        return message

    def _scroll(self, direction: int):
        if self.indicator:
            self.indicator.switch(direction, manual=True)
        return GLib.SOURCE_REMOVE

    def _menu_changed(self, opened: bool):
        if self.indicator:
            now = time.monotonic()
            self.indicator.carousel.set_menu(opened, now)
            if opened:
                self.monitor.refresh(throttled=True)
        return GLib.SOURCE_REMOVE

    def _tick(self):
        self.monitor.tick()
        columns, groups = self.monitor.view()
        self.indicator.display(columns)
        self.menu.update(groups)
        return GLib.SOURCE_CONTINUE
