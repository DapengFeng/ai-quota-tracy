"""Ayatana bindings and fallback animation for GNOME without the extension."""

import ctypes as ct
import time
from collections.abc import Callable

import gi

from .carousel import Carousel
from .presentation import Column
from .rendering import PanelIcons

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

# The Ubuntu indicator host batches icon changes. Use fewer frames for wheel input.
FRAME_MS = 68
AUTO_OFFSETS = (1, 4, 9, 15, 23, 31, 39, 48, 57, 65, 73, 81, 87, 92, 95)
WHEEL_OFFSETS = (10, 34, 62, 86)
SendPage = Callable[[str, tuple[str, ...], int, bool], None]


class Ayatana:
    """Bind the installed GTK3 library even when its optional GIR is absent."""

    def __init__(self, menu: Gtk.Menu, icon: bytes):
        lib = ct.CDLL("libayatana-appindicator3.so.1")
        ptr, string = ct.c_void_p, ct.c_char_p

        def bind(name, result, *args):
            method = getattr(lib, "app_indicator_" + name)
            method.restype, method.argtypes = result, list(args)
            return method

        new = bind("new", ptr, string, string, ct.c_int)
        set_title = bind("set_title", None, ptr, string)
        set_menu = bind("set_menu", None, ptr, ptr)
        self._set_icon = bind("set_icon_full", None, ptr, string, string)
        self._set_status = bind("set_status", None, ptr, ct.c_int)
        self._obj = new(b"ai-quota-tray", icon, 0)
        if not self._obj:
            raise RuntimeError("AppIndicator unavailable")

        capsule = ct.pythonapi.PyCapsule_GetPointer
        capsule.restype = ptr
        capsule.argtypes = [ct.py_object, string]
        set_title(self._obj, b"AI Quota Tray")
        set_menu(self._obj, capsule(menu.__gpointer__, None))

    def set_icon(self, path: bytes, description: str) -> None:
        self._set_icon(self._obj, path, description.encode())

    def set_active(self, active: bool) -> None:
        self._set_status(self._obj, int(active))


class Indicator:
    def __init__(
        self, menu: Gtk.Menu, columns: list[Column], send_page: SendPage
    ):
        self.carousel = Carousel(time.monotonic())
        self._send_page = send_page
        self._native = False
        self._frame_source = 0
        self._icons = PanelIcons()
        self._icons.update(columns)
        self._host = Ayatana(menu, bytes(self._icons.image(0)))
        self._paint(0)
        self._host.set_active(True)
        self._timer = GLib.timeout_add(200, self._advance)

    def _paint(
        self, index: int, dx: int = 0, direction: int = 0, manual: bool = False
    ):
        self._host.set_icon(
            bytes(self._icons.image(index, dx)), self._icons.description(index)
        )
        if self._native and not dx:
            name, values = self._icons.columns[index]
            self._send_page(name, values, direction, manual)

    def _cancel_animation(self) -> None:
        if self._frame_source:
            GLib.source_remove(self._frame_source)
            self._frame_source = 0

    def set_native(self, active: bool) -> None:
        self._native = active
        self._cancel_animation()
        self._paint(self.carousel.index)

    def display(self, columns: list[Column]) -> None:
        if self._icons.columns == columns:
            return
        self._icons.update(columns)
        if not self._frame_source:
            self._paint(self.carousel.index)

    def _advance(self) -> bool:
        if not self._frame_source and self.carousel.due(time.monotonic()):
            self.switch(1)
        return GLib.SOURCE_CONTINUE

    def switch(self, direction: int, manual: bool = False) -> None:
        previous = self.carousel.index
        if not self.carousel.move(time.monotonic(), manual):
            return
        self._cancel_animation()
        if self._native:
            self._paint(
                self.carousel.index, direction=direction, manual=manual
            )
        elif Gtk.Settings.get_default().get_property("gtk-enable-animations"):
            self._slide(previous, direction, manual)
        else:
            self._paint(self.carousel.index)

    def _slide(self, previous: int, direction: int, manual: bool) -> None:
        offsets = iter(WHEEL_OFFSETS if manual else AUTO_OFFSETS)

        def step() -> bool:
            offset = next(offsets, None)
            if offset is None:
                self._frame_source = 0
                self._paint(self.carousel.index)
                return GLib.SOURCE_REMOVE
            self._paint(previous, -direction * offset)
            return GLib.SOURCE_CONTINUE

        step()
        self._frame_source = GLib.timeout_add(FRAME_MS, step)

    def close(self) -> None:
        GLib.source_remove(self._timer)
        self._cancel_animation()
        self._host.set_active(False)
        self._icons.close()
