import unittest
from unittest.mock import patch

from ai_quota_tray.models import WEEKLY, Limit
from ai_quota_tray.monitor import QuotaMonitor


class RefreshTests(unittest.TestCase):
    def setUp(self):
        with patch("ai_quota_tray.monitor.cache.read", return_value=([], 0)):
            self.monitor = QuotaMonitor()
        self.week = Limit("", WEEKLY, 56, None)
        self.monitor.status["Codex"] = [self.week], 100
        self.monitor.started = 100
        self.monitor.wall_start = 100
        self.monitor.pending = {"Codex", "Antigravity"}

    @patch(
        "ai_quota_tray.monitor.providers.fetch", return_value=([], "Offline")
    )
    def test_failure_keeps_last_success_and_releases_worker(self, _fetch):
        self.monitor._query("Codex")
        self.monitor.tick()
        self.assertEqual(self.monitor.pending, {"Antigravity"})
        self.assertEqual(self.monitor.status["Codex"], ([self.week], 100))
        self.assertEqual(self.monitor.errors["Codex"], "Offline")

    @patch("ai_quota_tray.monitor.cache.save")
    @patch("ai_quota_tray.monitor.time.time", return_value=110)
    def test_success_updates_only_one_service(self, _time, save):
        new = Limit("", WEEKLY, 25, None)
        with patch(
            "ai_quota_tray.monitor.providers.fetch", return_value=([new], "")
        ):
            self.monitor._query("Antigravity")
        self.monitor.tick()
        save.assert_called_once_with("Antigravity", [new])
        self.assertEqual(self.monitor.pending, {"Codex"})
        self.assertEqual(self.monitor.status["Codex"], ([self.week], 100))
        self.assertEqual(
            self.monitor.view()[0], [("Codex", ("56%",)), ("AGY", ("25%",))]
        )

    @patch("ai_quota_tray.monitor.time.monotonic", return_value=120)
    @patch("ai_quota_tray.monitor.threading.Thread")
    def test_open_refresh_is_throttled(self, worker, _clock):
        self.monitor.pending.clear()
        self.monitor.started = 115
        self.monitor.refresh(throttled=True)
        worker.assert_not_called()
        self.monitor.started = 110
        self.monitor.refresh(throttled=True)
        self.assertEqual(worker.call_count, 2)

    def test_concurrent_refresh_is_ignored(self):
        with patch("ai_quota_tray.monitor.threading.Thread") as worker:
            self.monitor.refresh()
            worker.assert_not_called()

    @patch("ai_quota_tray.monitor.time.time", return_value=110)
    @patch("ai_quota_tray.monitor.time.monotonic", return_value=110)
    def test_reset_refresh_and_periodic_refresh(self, clock, _time):
        self.monitor.pending.clear()
        with patch.object(self.monitor, "refresh") as refresh:
            self.monitor.tick()
            refresh.assert_not_called()
            self.monitor.status["Codex"] = [Limit("", WEEKLY, 0, 110)], 100
            self.monitor.tick()
            refresh.assert_called_once()
            self.assertEqual(self.monitor.view()[0][0], ("Codex", ("—",)))
            self.monitor.wall_start = 110
            clock.return_value = 160
            self.monitor.tick()
            self.assertEqual(refresh.call_count, 2)
