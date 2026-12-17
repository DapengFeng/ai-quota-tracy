import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import install

PROJECT = Path(__file__).resolve().parents[1]


def run_installer(env):
    python = sys.executable if sys.platform == "win32" else "/usr/bin/python3"
    subprocess.run(
        [python, "-E", "-s", "-B", "install.py"],
        cwd=PROJECT,
        env=env,
        check=True,
        stdout=subprocess.PIPE,
    )


class InstallTests(unittest.TestCase):
    def test_unrecognized_folder_is_not_replaced(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(SystemExit, "Unrecognized"):
                install.check_targets(Path(folder))

    def test_update_failure_restores_previous_install(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            stage = root / "stage"
            stage.mkdir()
            runtime = root / "app"
            runtime.mkdir()
            (runtime / "tray.py").write_text("# old")
            (stage / "app").mkdir()
            entry = root / "entry"
            entry.write_text("old shortcut")
            with self.assertRaises(FileNotFoundError):
                install.apply_updates(
                    stage,
                    root,
                    [(stage / "app", runtime), (stage / "missing", entry)],
                )
            self.assertEqual((runtime / "tray.py").read_text(), "# old")
            self.assertEqual(entry.read_text(), "old shortcut")

    def test_rollback_restores_both_same_named_shortcuts(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            stage = root / "stage"
            entries = []
            for role in ("menu", "startup"):
                dest = root / role / "tray.lnk"
                src = stage / role / dest.name
                dest.parent.mkdir()
                src.parent.mkdir(parents=True)
                dest.write_text("old " + role)
                src.write_text("new " + role)
                entries.append((src, dest))
            with self.assertRaises(FileNotFoundError):
                install.apply_updates(
                    stage, root, entries + [(stage / "missing", root / "last")]
                )
            for _, dest in entries:
                self.assertEqual(dest.read_text(), "old " + dest.parent.name)

    @unittest.skipUnless(sys.platform == "win32", "Windows installer")
    def test_windows_upgrade_and_shortcut(self):
        with tempfile.TemporaryDirectory(prefix="quota & test ") as folder:
            local = Path(folder) / "Local"
            roaming = Path(folder) / "Roaming"
            app = local / "Programs/ai-quota-tray"
            app.mkdir(parents=True)
            (app / "tray.py").write_text("# old")
            env = dict(
                os.environ, LOCALAPPDATA=str(local), APPDATA=str(roaming)
            )
            run_installer(env)
            self.assertEqual(
                (app / "tray.py").read_bytes(),
                (PROJECT / "tray.py").read_bytes(),
            )
            self.assertTrue((app / "ai_quota_tray/windows.py").is_file())
            self.assertFalse((app / "extension").exists())
            backups = local / "ai-quota-tray/backups"
            self.assertEqual(
                next(backups.rglob("tray.py")).read_text(), "# old"
            )
            programs = roaming / "Microsoft/Windows/Start Menu/Programs"
            link = programs / "AI Quota Tray.lnk"
            startup = programs / "Startup" / link.name
            shortcut = link.read_bytes()
            self.assertEqual(startup.read_bytes(), shortcut)
            self.assertIn(b"pythonw.exe", shortcut.lower())
            self.assertIn(
                f'-E -s -B "{app / "tray.py"}"'.encode("utf-16-le"),
                shortcut,
            )
            link.write_bytes(b"old menu")
            startup.write_bytes(b"old startup")
            run_installer(env)
            self.assertEqual(list(startup.parent.iterdir()), [startup])
            self.assertEqual(startup.read_bytes(), link.read_bytes())
            self.assertIn(b"pythonw.exe", startup.read_bytes().lower())
            saved = {p.read_bytes() for p in backups.rglob("*.lnk")}
            self.assertEqual(saved, {b"old menu", b"old startup"})

    @unittest.skipUnless(sys.platform == "linux", "GNOME installer")
    def test_linux_first_install_and_reinstall(self):
        with tempfile.TemporaryDirectory(prefix="quota test ") as folder:
            root = Path(folder)
            env = dict(
                os.environ,
                HOME=folder,
                XDG_CONFIG_HOME="",
                XDG_DATA_HOME=str(root / "data"),
                XDG_STATE_HOME=str(root / "state"),
            )
            startup = root / ".config/autostart" / install.ENTRY
            launcher = root / "data/applications" / install.ENTRY
            run_installer(env)
            self.assertTrue(startup.is_symlink())
            self.assertTrue(startup.samefile(launcher))
            self.assertIn(
                "X-GNOME-Autostart-enabled=true", startup.read_text()
            )
            inode = startup.lstat().st_ino
            run_installer(env)
            self.assertEqual(startup.lstat().st_ino, inode)
            self.assertEqual(list(startup.parent.iterdir()), [startup])
            self.assertTrue(startup.samefile(launcher))

    @unittest.skipUnless(sys.platform == "linux", "GNOME installer")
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
            config = root / "custom config"
            link = config / "autostart" / install.ENTRY
            link.parent.mkdir(parents=True)
            link.symlink_to(entry)
            inode = link.lstat().st_ino
            env = dict(
                os.environ,
                HOME=folder,
                XDG_CONFIG_HOME=str(config),
                XDG_DATA_HOME=str(data),
                XDG_STATE_HOME=str(state),
            )
            run_installer(env)
            self.assertEqual(link.lstat().st_ino, inode)
            self.assertTrue(link.samefile(entry))
            self.assertFalse((root / ".config/autostart").exists())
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
