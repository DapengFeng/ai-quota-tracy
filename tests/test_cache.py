import json
import os
import stat
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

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
        if os.name != "nt":
            self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)
        self.assertEqual(
            set(json.loads(self.file.read_text(encoding="utf-8"))[0]),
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

    def test_bad_snapshots(self):
        for text in ("malformed", " " * 65536 + "[]", "null"):
            self.file.write_text(text)
            self.assertEqual(cache.read("Codex", self.folder), ([], 0))

    def test_symlink(self):
        other = self.folder / "other"
        other.write_text("[]")
        try:
            self.file.symlink_to(other)
        except OSError as exc:
            if getattr(exc, "winerror", None) == 1314:
                self.skipTest("No permission to create Windows symlinks")
            raise
        self.assertEqual(cache.read("Codex", self.folder), ([], 0))

    @unittest.skipUnless(os.name == "nt", "Windows reparse points")
    def test_windows_reparse_points(self):
        # Simulate junctions without developer mode or administrator rights.
        folder = self.folder / "ai-quota-tray/cache"
        rows = [Limit("测试", WEEKLY, 91, None)]
        with patch.object(cache, "FOLDER", folder):
            info = Mock(st_mode=stat.S_IFDIR)
            info.st_file_attributes = stat.FILE_ATTRIBUTE_REPARSE_POINT
            with patch.object(Path, "lstat", return_value=info):
                cache.save("Codex", rows, folder)
            self.assertFalse(folder.exists())
            cache.save("Codex", rows, folder)
            self.assertEqual(cache.read("Codex", folder)[0], rows)
            info.st_mode = stat.S_IFREG
            info.st_size = (folder / "Codex.json").stat().st_size
            info.st_mtime = time.time()
            stats = [folder.parent.lstat(), folder.lstat(), info]
            with patch.object(Path, "lstat", side_effect=stats):
                self.assertEqual(cache.read("Codex", folder), ([], 0))
