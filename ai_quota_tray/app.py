"""Single-instance GTK application.

Only workers call the two quota clients.
"""

import signal
import threading
import time

import gi

from . import cache, providers
from .indicator import Indicator
from .menu import QuotaMenu
from .models import Limit
from .presentation import SERVICES, Snapshot, build_view

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

APP_ID = "io.local.AiQuotaTray"
OBJECT_PATH = "/io/local/AiQuotaTray"
ITEM_PATH = "/org/ayatana/NotificationItem/ai_quota_tray"
REFRESH_SECONDS = 60
MIN_REFRESH_SECONDS = 10


class QuotaApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)
        self.indicator = None
        self.status: dict[str, Snapshot] = {}
        self.pending: set[str] = set()
        self.started = self.wall_start = 0.0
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
            self.status = {s.name: cache.read(s.name) for s in SERVICES}
            columns, groups = build_view(self.status, time.time())
            self.menu = QuotaMenu(self._stop)
            self.menu.update(groups)
            self.indicator = Indicator(
                self.menu.widget, columns, self._send_page
            )
            self._filter_id = self.get_dbus_connection().add_filter(
                self._event, None
            )
            self._sources.append(GLib.timeout_add_seconds(2, self._tick))
            for sig in (signal.SIGTERM, signal.SIGINT):
                self._sources.append(
                    GLib.unix_signal_add(
                        GLib.PRIORITY_DEFAULT, sig, self._stop
                    )
                )
        self._refresh()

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
            if opened and now - self.started >= MIN_REFRESH_SECONDS:
                self._refresh()
        return GLib.SOURCE_REMOVE

    def _refresh(self):
        if self.pending:
            return
        self.started = time.monotonic()
        self.wall_start = time.time()
        self.pending = set(self.status)
        for name in self.status:
            threading.Thread(
                target=self._query, args=(name,), daemon=True
            ).start()

    def _query(self, name: str):
        rows: list[Limit] = []
        try:
            rows, _ = providers.fetch(name)
            if rows:
                cache.save(name, rows)
        finally:
            # Release the in-flight guard even if a worker encounters an unexpected error.
            GLib.idle_add(self._updated, name, rows)

    def _updated(self, name: str, rows: list[Limit]):
        self.pending.discard(name)
        if rows and self.indicator:
            self.status[name] = rows, time.time()
            self._render()
        return GLib.SOURCE_REMOVE

    def _tick(self):
        now = time.time()
        since = time.monotonic() - self.started
        expired = any(
            row.reset and self.wall_start < row.reset <= now
            for rows, _ in self.status.values()
            for row in rows
        )
        if since >= REFRESH_SECONDS or (
            expired and since >= MIN_REFRESH_SECONDS
        ):
            self._refresh()
        self._render()
        return GLib.SOURCE_CONTINUE

    def _render(self):
        columns, groups = build_view(self.status, time.time())
        self.indicator.display(columns)
        self.menu.update(groups)
