"""Windows notification area, native context menu and desktop launchers."""

import os
import time
from pathlib import Path

from . import win32
from .carousel import Carousel
from .monitor import QuotaMonitor
from .presentation import SERVICES
from .windows_icon import tooltip

REFRESH, QUIT = 100, 101


def launch(name: str) -> None:
    if name == "Codex":
        os.startfile("codex://")
        return
    for root, relative in (
        ("APPDATA", "Microsoft/Windows/Start Menu/Programs/Antigravity.lnk"),
        ("LOCALAPPDATA", "Programs/Antigravity/Antigravity.exe"),
        ("ProgramFiles", "Antigravity/Antigravity.exe"),
    ):
        if directory := os.environ.get(root):
            path = Path(directory) / relative
            if path.is_file():
                os.startfile(path)
                return
    raise FileNotFoundError(name)


class WindowsApp:
    def __init__(self):
        self.monitor = QuotaMonitor()
        self.carousel = Carousel(time.monotonic())
        self.tray = win32.TrayWindow()
        self.panel = None

    def run(self) -> int:
        return self.tray.run(self._tick, self._notify)

    def _tick(self, activated: bool):
        if activated:
            self.monitor.refresh()
        self.monitor.tick()
        now = time.monotonic()
        if self.carousel.due(now):
            self.carousel.move(now)
        self._display()

    def _display(self):
        columns, _ = self.monitor.view()
        index = self.carousel.index
        tip = tooltip(columns, index, chinese=win32.CHINESE)
        self.tray.display(columns[index], tip)

    def _notify(self, event, pos=None):
        now = time.monotonic()
        if event == win32.NIN_POPUPOPEN:
            if not self.carousel.menu:
                self._menu(None, hover=True)
        elif event == win32.NIN_SELECT:
            if self.carousel.move(now, manual=True):
                self._display()
        elif event == win32.WM_CLOSE and self.panel:
            self.panel.select(0)
        elif event in (win32.WM_CONTEXTMENU, win32.NIN_KEYSELECT):
            if self.panel:
                self.panel.activate()
            elif not self.carousel.menu:
                self._menu(pos, keyboard=event == win32.NIN_KEYSELECT)

    def _items(self):
        _, groups = self.monitor.view()
        items = []
        for command, (service, lines) in enumerate(groups, start=1):
            name = service.name
            items.append((command, name))
            error = self.monitor.errors.get(name)
            if lines != ("—",):
                items.extend(
                    (0, line.replace("    ", "\t", 1)) for line in lines
                )
            elif not error:
                pending = name in self.monitor.pending
                items.append((0, "Refreshing…" if pending else "—"))
            if error:
                items.append((0, error))
            items.append(None)
        items.extend([(REFRESH, "Refresh"), (QUIT, "Quit")])
        return items

    def _details(self, hover):
        """Use the native menu on minimal Python installations without Tk."""
        try:
            import tkinter

            from .windows_panel import Panel
        except ImportError:
            return None
        try:
            self.panel = Panel(self.monitor, self.tray.dark)
            anchor = self.tray.icon_rect() if hover else None
            return self.panel.show(anchor)
        except (tkinter.TclError, OSError):
            return None
        finally:
            self.panel = None

    def _menu(self, pos, *, keyboard=False, hover=False):
        self.carousel.set_menu(True, time.monotonic())
        try:
            self.monitor.refresh(throttled=True)
            choice = None if keyboard else self._details(hover)
            if hover and choice is None:
                self.tray.use_text_tip()
                return
            if choice is None:
                choice = self.tray.popup(self._items(), pos)
        finally:
            self.carousel.set_menu(False, time.monotonic())
        if choice == QUIT:
            win32.user.PostQuitMessage(0)
        elif choice == REFRESH:
            self.monitor.refresh()
        elif 1 <= choice <= len(SERVICES):
            name = SERVICES[choice - 1].name
            try:
                launch(name)
            except OSError:
                message = (
                    f"无法打开 {name}，请检查是否已安装。"
                    if win32.CHINESE
                    else f"Could not launch {name}."
                )
                win32.user.MessageBoxW(None, message, "AI Quota Tray", 0x30)
