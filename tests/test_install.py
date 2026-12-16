import os
import subprocess
import tempfile
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]


class InstallTests(unittest.TestCase):
    def test_upgrade_preserves_legacy_files_and_login_link(self):
        with tempfile.TemporaryDirectory(prefix="quota test ") as folder:
            root = Path(folder)
            data = root / "data"
            state = root / "state"
            app = data / "ai-quota-tray"
            app.mkdir(parents=True)
            (app / "tray.py").write_text("# old")
            (app / "extra").write_text("retained")
            entry = data / "applications/ai-quota-tray.desktop"
            link = root / "autostart.desktop"
            link.symlink_to(entry)
            env = dict(
                os.environ,
                HOME=folder,
                XDG_DATA_HOME=str(data),
                XDG_STATE_HOME=str(state),
            )
            subprocess.run(
                ["/usr/bin/python3", "-E", "-s", "-B", "install.py"],
                cwd=PROJECT,
                env=env,
                check=True,
                stdout=subprocess.PIPE,
            )
            self.assertEqual(
                (app / "tray.py").read_bytes(),
                (PROJECT / "tray.py").read_bytes(),
            )
            self.assertIn(f'"{app}/tray.py"', link.read_text())
            self.assertTrue((app / "ai_quota_tray/app.py").is_file())
            self.assertFalse((app / "tests").exists())
            self.assertEqual(
                next(state.rglob("extra")).read_text(), "retained"
            )
            self.assertEqual(
                next(data.rglob("extension.js")).read_bytes(),
                (PROJECT / "extension/extension.js").read_bytes(),
            )
