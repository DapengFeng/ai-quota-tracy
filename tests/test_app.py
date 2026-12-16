import unittest
from unittest.mock import Mock, patch

from ai_quota_tray.app import QuotaApp
from ai_quota_tray.models import WEEKLY, Limit


class RefreshTests(unittest.TestCase):
    def setUp(self):
        self.app = QuotaApp()
        self.app.indicator = Mock()
        self.app.menu = Mock()
        self.week = Limit("", WEEKLY, 56, None)
        self.app.status = {"Codex": ([self.week], 100), "Antigravity": ([], 0)}

    def test_failure_keeps_last_success_and_releases_worker(self):
        self.app.pending = {"Codex"}
        self.app._updated("Codex", [])
        self.assertFalse(self.app.pending)
        self.assertEqual(self.app.status["Codex"], ([self.week], 100))
        self.app.indicator.display.assert_not_called()

    @patch("ai_quota_tray.app.time.time", return_value=110)
    def test_success_updates_only_one_service(self, _time):
        self.app.pending = {"Codex", "Antigravity"}
        new = Limit("", WEEKLY, 25, None)
        self.app._updated("Antigravity", [new])
        self.assertEqual(self.app.pending, {"Codex"})
        self.assertEqual(self.app.status["Codex"], ([self.week], 100))
        self.app.indicator.display.assert_called_once_with(
            [("Codex", ("56%",)), ("AGY", ("25%",))]
        )

    @patch("ai_quota_tray.app.time.monotonic", return_value=120)
    def test_open_refresh_is_throttled(self, _clock):
        self.app.started = 115
        with patch.object(self.app, "_refresh") as refresh:
            self.app._menu_changed(True)
            refresh.assert_not_called()
            self.app.started = 100
            self.app._menu_changed(True)
            self.app._menu_changed(False)
            refresh.assert_called_once()

    def test_concurrent_refresh_is_ignored(self):
        self.app.pending = {"Codex"}
        with patch("ai_quota_tray.app.threading.Thread") as worker:
            self.app._refresh()
            worker.assert_not_called()
