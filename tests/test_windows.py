"""Exercise tray behavior without adding icons or querying real accounts."""

import os
import sys
import time
import unittest
from unittest.mock import Mock, call, patch

from ai_quota_tray.models import FIVE_HOURS, WEEKLY, Limit
from ai_quota_tray.windows_icon import tooltip

if sys.platform == "win32":
    import tray
    from ai_quota_tray import win32, windows


class IconTests(unittest.TestCase):
    def test_tooltip_lists_active_service_first(self):
        items = [("Codex", ("<1%", ">99%")), ("AGY", ("12345",))]
        text = tooltip(items, 1)
        self.assertLess(text.index("AGY"), text.index("Codex"))
        self.assertIn("12345", text)
        self.assertIn("5h <1%", text)
        self.assertIn("Weekly >99%", text)
        self.assertLess(len(text), 128)
        translated = tooltip(items, 0, chinese=True)
        self.assertIn("5 小时 <1%", translated)
        self.assertIn("每周 >99%", translated)


@unittest.skipUnless(sys.platform == "win32", "Windows notification area")
class WindowsAppTests(unittest.TestCase):
    def setUp(self):
        self.assertIs(tray.QuotaApp, windows.WindowsApp)
        with patch("ai_quota_tray.cache.read", return_value=([], 0)):
            self.app = windows.WindowsApp()
        self.monitor = self.app.monitor
        rows = [
            Limit("Test", FIVE_HOURS, 62, None),
            Limit("", WEEKLY, 7, None),
        ]
        self.monitor.status["Codex"] = rows, time.time()
        self.monitor.errors["Antigravity"] = "CLI not found"
        self.monitor.refresh = Mock()

    def test_click_and_hover(self):
        self.app.tray = Mock()

        def show(hover):
            self.assertTrue(hover)
            self.assertTrue(self.app.carousel.menu)
            self.app._notify(win32.NIN_POPUPOPEN)
            self.app._notify(win32.NIN_SELECT)
            self.app._notify(win32.NIN_POPUPCLOSE)
            self.assertTrue(self.app.carousel.menu)
            return 0

        with patch.object(self.app, "_details", side_effect=show) as popup:
            self.app._notify(win32.NIN_POPUPOPEN)
            popup.assert_called_once_with(True)
        self.assertEqual(self.app.carousel.index, 1)
        self.assertFalse(self.app.carousel.menu)
        self.app._tick(True)
        self.monitor.refresh.assert_any_call()
        column, tip = self.app.tray.display.call_args.args
        self.assertEqual(column, ("AGY", ("—",)))
        self.assertIn("62%", tip)

    def test_right_click_promotes_the_open_preview(self):
        self.app.panel = Mock()
        self.app.carousel.menu = True
        with patch.object(self.app, "_details") as open_panel:
            self.app._notify(win32.WM_CONTEXTMENU)
            open_panel.assert_not_called()
        self.app.panel.activate.assert_called_once()

    def test_hover_without_tk_does_not_open_a_native_menu(self):
        self.app.tray = Mock()
        with patch.object(self.app, "_details", return_value=None):
            self.app._notify(win32.NIN_POPUPOPEN)
        self.app.tray.use_text_tip.assert_called_once()
        self.app.tray.popup.assert_not_called()
        self.assertFalse(self.app.carousel.menu)

    def test_hover_timer_rechecks_pointer_and_cancels_on_leave(self):
        window = self.app.tray
        window.hwnd = 1
        window._restart = 0xC001
        window._notify = Mock()
        # The mocked cursor stays at (0, 0).
        window.icon_rect = Mock(return_value=win32.w.RECT(-1, -1, 2, 2))
        with (
            patch.object(win32.user, "SetTimer", return_value=2) as timer,
            patch.object(win32.user, "KillTimer"),
            patch.object(win32.user, "GetCursorPos", return_value=1),
        ):
            for _ in range(2):
                window._procedure(1, win32.WM_TRAY, 0, win32.WM_MOUSEMOVE)
            timer.assert_called_once()
            window._procedure(1, win32.WM_TIMER, win32.HOVER_TIMER, 0)
            window._notify.assert_called_once_with(win32.NIN_POPUPOPEN)
            window.icon_rect.return_value = win32.w.RECT(4, 4, 10, 10)
            window._procedure(1, win32.WM_TRAY, 0, win32.WM_MOUSEMOVE)
            window._procedure(1, win32.WM_TIMER, win32.HOVER_TIMER, 0)
            self.assertEqual(window._notify.call_count, 1)
            window._procedure(1, win32.WM_TRAY, 0, win32.WM_MOUSEMOVE)
            window._procedure(1, win32.WM_TRAY, 0, win32.NIN_POPUPCLOSE)
            self.assertFalse(window._hover_pending)

    @patch("ai_quota_tray.windows.WindowsApp._details", return_value=None)
    def test_menu_errors_and_actions(self, show):
        self.app.tray = Mock()
        popup = self.app.tray.popup
        popup.side_effect = [windows.REFRESH, 1, windows.QUIT]
        self.app._notify(win32.WM_CONTEXTMENU)
        show.assert_called_once_with(False)
        self.assertFalse(self.app.carousel.menu)
        rows = popup.call_args.args[0]
        self.assertIn((0, "CLI not found"), rows)
        self.assertIn((0, "Test · 5h\t62% remaining"), rows)
        self.monitor.refresh.assert_has_calls([call(throttled=True), call()])
        with patch.object(os, "startfile") as start:
            self.app._notify(win32.NIN_KEYSELECT)
            start.assert_called_once_with("codex://")
            self.assertEqual(show.call_count, 1)
        with patch.object(win32.user, "PostQuitMessage") as quit_message:
            self.app._notify(win32.WM_CONTEXTMENU)
            quit_message.assert_called_once_with(0)

    def test_mouse_flyout(self):
        self.app.tray = Mock()
        with (
            patch.object(self.app, "_details", return_value=2),
            patch.object(windows, "launch") as launch,
        ):
            self.app._notify(win32.WM_CONTEXTMENU)
            launch.assert_called_once_with("Antigravity")
            self.app.tray.popup.assert_not_called()
            self.assertFalse(self.app.carousel.menu)

    def make_panel(self):
        try:
            from ai_quota_tray import windows_panel as panel
        except ImportError as exc:
            if exc.name not in ("tkinter", "_tkinter"):
                raise
            self.skipTest("Tk is optional")
        bounds = (
            win32.w.POINT(1900, 1070),
            win32.w.RECT(0, 0, 1920, 1020),
            1.25,
        )
        with (
            patch.object(win32, "popup_bounds", return_value=bounds),
            patch.object(win32, "CHINESE", True),
            patch.object(panel.tk, "Tk"),
            patch.object(panel.tk, "Canvas"),
        ):
            return panel.Panel(self.monitor, True)

    def test_hover_crossing_and_close_delay(self):
        view = self.make_panel()
        view._anchor = win32.w.RECT(1880, 1040, 1920, 1080)
        view.root.winfo_rootx.return_value = 1500
        view.root.winfo_rooty.return_value = 700
        view.root.winfo_width.return_value = 400
        view.root.winfo_height.return_value = 300
        view.root.winfo_pointerxy.side_effect = [
            (1900, 1060),
            (1880, 1020),
            (1800, 950),
            (40, 40),
            (40, 40),
            (40, 40),
        ]
        with patch("time.monotonic", side_effect=[0, 1, 1.15, 3, 3.2, 3.4]):
            for _ in range(5):
                view._watch_pointer()
                view.root.quit.assert_not_called()
            view._watch_pointer()
            view.root.quit.assert_called_once()

    def test_rounding_tracks_resizes_and_scaling(self):
        view = self.make_panel()
        event = Mock(widget=view.root, width=412, height=330)
        with (
            patch.object(win32.user, "GetAncestor", return_value=42),
            patch.object(win32, "round_window") as shape,
        ):
            view._round(event)
            view._round(event)
            self.assertEqual(shape.call_count, 2)
            shape.assert_any_call(42, 412, 330, 18)
            event.height = 396
            view._round(event)
            shape.assert_any_call(42, 412, 396, 18)

    def test_panel_live_refresh_and_text_actions(self):
        view = self.make_panel()
        from ai_quota_tray import windows_panel as panel

        with patch.object(panel.font, "Font") as font:
            font.return_value.measure.side_effect = lambda text: len(text) * 7
            view.canvas.find_all.return_value = []
            view.draw()
            labels = [
                item.kwargs["text"]
                for item in view.canvas.create_text.call_args_list
            ]
            for value in (
                "Codex",
                "62%",
                "7%",
                "每周",
                "\ue72c",
                "刷新",
                "退出",
            ):
                self.assertIn(value, labels)
            self.assertNotIn("\u2197", labels)
            self.assertIn("未找到命令行客户端", labels)
            self.monitor.pending = {"Codex"}
            view.select("refresh")
            self.monitor.refresh.assert_called_once()
            view.root.quit.assert_not_called()
            view.canvas.create_text.assert_any_call(
                view.px(panel.RIGHT),
                view.px(23),
                text="正在更新…",
                font=font.return_value,
                fill=view.muted,
                anchor="e",
            )
            view.select(windows.QUIT)
            view.root.quit.assert_called_once()

    def test_native_popup_construction(self):
        self.app.tray.hwnd = None
        with (
            patch.object(win32.user, "TrackPopupMenu", return_value=1),
            patch.object(win32.user, "GetCursorPos", return_value=1),
            patch.object(win32.user, "SetForegroundWindow"),
            patch.object(win32.user, "PostMessageW"),
        ):
            self.assertEqual(self.app.tray.popup(self.app._items()), 1)

    def test_native_icon_lifecycle(self):
        # Use real Win32 icon handles, but keep the desktop untouched.
        window = self.app.tray
        window._data = win32.NotifyIconData()
        window._displayed = None
        with patch.object(
            win32.shell, "Shell_NotifyIconW", return_value=1
        ) as notify:
            self.app._display()
            self.app._display()
            self.app._notify(win32.NIN_SELECT)
            self.assertEqual(
                [record.args[0] for record in notify.call_args_list],
                [win32.NIM_ADD, win32.NIM_SETVERSION, win32.NIM_MODIFY],
            )

    def test_icon_retries_after_partial_registration(self):
        window = self.app.tray
        window._data = win32.NotifyIconData()
        window._displayed = None
        with patch.object(
            win32.shell, "Shell_NotifyIconW", side_effect=[1, 0, 1, 1, 1]
        ) as notify:
            self.app._display()
            self.assertIsNone(window._displayed)
            self.app._display()
            self.assertIsNotNone(window._displayed)
            self.assertEqual(
                [record.args[0] for record in notify.call_args_list],
                [
                    win32.NIM_ADD,
                    win32.NIM_SETVERSION,
                    win32.NIM_DELETE,
                    win32.NIM_ADD,
                    win32.NIM_SETVERSION,
                ],
            )

    def test_explorer_restart_during_hover(self):
        window = self.app.tray
        window._tick = Mock()
        window._notify = self.app._notify
        window._restart = 0xC001
        window._displayed = ("Codex", "old")
        window._procedure(None, window._restart, 0, 0)
        self.assertIsNone(window._displayed)
        window._tick.assert_called_once_with(False)
