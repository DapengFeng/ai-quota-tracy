import json
import tempfile
import time
import unittest
from pathlib import Path

from ai_quota_tray import cache
from ai_quota_tray.models import WEEKLY, Limit


class CacheTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.file = self.folder / "Codex.json"

    def test_latest_private_snapshot(self):
        self.assertEqual(cache.read("Codex", self.folder), ([], 0))
        for percent in (98, 96):
            rows = [Limit("", WEEKLY, percent, int(time.time()) + 120)]
            cache.save("Codex", rows, self.folder)
            self.assertEqual(cache.read("Codex", self.folder)[0], rows)
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)
        self.assertEqual(
            set(json.loads(self.file.read_text())[0]),
            {"group", "window", "percent", "amount", "reset"},
        )
        cache.save("Codex", [Limit("", "", float("nan"), None)], self.folder)
        self.assertEqual(cache.read("Codex", self.folder)[0], rows)
        self.assertEqual(list(self.folder.iterdir()), [self.file])

    def test_expiry_with_and_without_reset(self):
        weekly = Limit("", WEEKLY, 30, 100000)
        unknown = Limit("A", "", None, None, 2)
        rows = [weekly, unknown]
        self.assertEqual(cache.available(rows, 100, 86499), rows)
        self.assertEqual(cache.available(rows, 100, 86500), [weekly])
        self.assertEqual(cache.available(rows, 100, 100000), [])
        self.assertEqual(cache.available([unknown], 100, 99), [])

    def test_bad_snapshots_and_links(self):
        for text in ("malformed", " " * 65536 + "[]", "null"):
            self.file.write_text(text)
            self.assertEqual(cache.read("Codex", self.folder), ([], 0))
        other = self.folder / "other"
        other.write_text("[]")
        self.file.unlink()
        self.file.symlink_to(other)
        self.assertEqual(cache.read("Codex", self.folder), ([], 0))
