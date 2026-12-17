#!/usr/bin/python3
"""Install AI Quota Tray and start it at the current user's next login."""

import argparse
import errno
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
NAME = "ai-quota-tray"
ENTRY = NAME + ".desktop"


def xdg(name: str, default: str) -> Path:
    return Path(os.environ.get(name) or Path.home() / default)


def desktop_entry(launcher: Path) -> str:
    """Quote Exec arguments according to desktop-entry escaping rules."""
    path = str(launcher)
    if any(char in path for char in "\n\r\0"):
        raise ValueError("Invalid launcher path")
    if not all(c.isalnum() or c in "/._-" for c in path):
        for char in ("\\", '"', "$", "`"):
            path = path.replace(char, "\\" + char)
        path = '"' + path.replace("\\", "\\\\").replace("%", "%%") + '"'
    template = (SOURCE / (ENTRY + ".in")).read_text(encoding="utf-8")
    return template.replace("@LAUNCHER@", path)


def stage_app(stage: Path) -> Path:
    app = stage / NAME
    package = app / "ai_quota_tray"
    package.mkdir(parents=True)
    for file in (SOURCE / "ai_quota_tray").glob("*.py"):
        shutil.copyfile(file, package / file.name)
    shutil.copyfile(SOURCE / "tray.py", app / "tray.py")
    python = sys.executable if sys.platform == "win32" else "/usr/bin/python3"
    subprocess.run(
        [python, "-E", "-s", "-B", "-c", "from tray import QuotaApp"],
        cwd=app,
        check=True,
    )
    return app


def move(src: Path, dest: Path) -> None:
    """Avoid a partial copy/delete if Windows has locked a directory."""
    try:
        src.rename(dest)
    except OSError as exc:
        if exc.errno != errno.EXDEV:
            raise
        shutil.move(src, dest)


def apply_updates(
    stage: Path, state: Path, updates: list[tuple[Path, Path]]
) -> None:
    """Keep replaced files and restore them if a later step fails."""
    backups = state / NAME / "backups"
    backups.mkdir(parents=True, exist_ok=True)
    backup = Path(tempfile.mkdtemp(prefix="previous-", dir=backups))
    replaced = []
    try:
        for src, dest in updates:
            dest.parent.mkdir(parents=True, exist_ok=True)
            old = None
            if dest.is_symlink() or dest.exists():
                # The menu and login entries have the same filename. Mirror
                # their distinct staging paths so both can be restored.
                old = backup / src.relative_to(stage)
                old.parent.mkdir(parents=True, exist_ok=True)
                move(dest, old)
            replaced.append((dest, old))
            move(src, dest)
    except Exception:
        for index, (dest, old) in enumerate(reversed(replaced)):
            if dest.is_symlink() or dest.exists():
                move(dest, stage / f"rollback-{index}")
            if old:
                move(old, dest)
        raise
    if any(backup.iterdir()):
        print(f"Previous files saved in {backup}")
    else:
        backup.rmdir()


def windows_shortcut(path: Path, runtime: Path) -> None:
    """Pass paths as environment data, including non-ASCII characters."""
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    if not pythonw.is_file():
        raise SystemExit(f"Missing Windows Python executable: {pythonw}")
    powershell = (
        Path(os.environ["SystemRoot"])
        / "System32/WindowsPowerShell/v1.0/powershell.exe"
    )
    script = """
        $ErrorActionPreference = 'Stop'
        $shell = New-Object -ComObject WScript.Shell
        $link = $shell.CreateShortcut($env:AQT_LINK)
        $link.TargetPath = $env:AQT_PYTHONW
        $link.Arguments = $env:AQT_ARGS
        $link.WorkingDirectory = $env:AQT_HOME
        $link.Save()
    """
    subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-Command", script],
        env=dict(
            os.environ,
            AQT_LINK=str(path),
            AQT_PYTHONW=str(pythonw),
            AQT_ARGS=f'-E -s -B "{runtime / "tray.py"}"',
            # Keep the install directory unlocked during an upgrade.
            AQT_HOME=str(runtime.parent),
        ),
        check=True,
    )


def check_targets(runtime: Path, *others: Path) -> None:
    for target in (runtime, *others):
        if target.is_symlink() or target.resolve() == SOURCE:
            raise SystemExit(f"Refusing to replace {target}")
        if sys.platform == "win32" and target.exists():
            attrs = target.lstat().st_file_attributes
            if attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise SystemExit(f"Refusing to replace {target}")
    if runtime.exists() and not (runtime / "tray.py").is_file():
        raise SystemExit(f"Unrecognized install directory: {runtime}")


def install_windows() -> None:
    local = Path(os.environ["LOCALAPPDATA"])
    runtime = local / "Programs" / NAME
    entry = (
        Path(os.environ["APPDATA"])
        / "Microsoft/Windows/Start Menu/Programs/AI Quota Tray.lnk"
    )
    startup = entry.parent / "Startup" / entry.name
    check_targets(runtime, entry, startup)
    for target in (entry, startup):
        if target.exists() and not target.is_file():
            raise SystemExit(f"Unrecognized shortcut: {target}")

    runtime.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix=".quota-install-", dir=runtime.parent
    ) as temp:
        stage = Path(temp)
        app = stage_app(stage)
        link = stage / entry.name
        windows_shortcut(link, runtime)
        login_link = stage / "Startup" / entry.name
        login_link.parent.mkdir()
        shutil.copyfile(link, login_link)
        apply_updates(
            stage,
            local,
            [(app, runtime), (link, entry), (login_link, startup)],
        )
    print(
        "Installed AI Quota Tray with automatic startup at sign-in. "
        "Launch it now from the Start menu."
    )


def install() -> None:
    if sys.platform == "win32":
        return install_windows()
    data = xdg("XDG_DATA_HOME", ".local/share")
    state = xdg("XDG_STATE_HOME", ".local/state")
    meta = json.loads((SOURCE / "extension/metadata.json").read_text())
    uuid = meta["uuid"]
    if Path(uuid).name != uuid or not uuid.endswith("@jarvis.local"):
        raise ValueError("Unexpected extension ID")

    runtime = data / NAME
    extension = data / "gnome-shell/extensions" / uuid
    entry = data / "applications" / ENTRY
    startup = xdg("XDG_CONFIG_HOME", ".config") / "autostart" / ENTRY
    check_targets(runtime, extension, entry)
    if startup.is_symlink():
        if startup.resolve() != entry.resolve():
            raise SystemExit(f"Unexpected autostart link: {startup}")
    elif startup.exists() and not startup.is_file():
        raise SystemExit(f"Unrecognized autostart entry: {startup}")
    if extension.exists() and not (extension / "metadata.json").is_file():
        raise SystemExit(f"Unrecognized extension: {extension}")

    data.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix=".quota-install-", dir=data
    ) as temp:
        stage = Path(temp)
        app = stage_app(stage)
        (stage / ENTRY).write_text(
            desktop_entry(runtime / "tray.py"), encoding="utf-8"
        )
        (stage / ENTRY).chmod(0o644)
        if shutil.which("desktop-file-validate"):
            subprocess.run(
                ["desktop-file-validate", str(stage / ENTRY)], check=True
            )

        updates = [(app, runtime)]
        for filename in ("extension.js", "metadata.json"):
            src, dest = SOURCE / "extension" / filename, extension / filename
            if dest.is_symlink():
                raise SystemExit(f"Unexpected symlink: {dest}")
            if not dest.is_file() or dest.read_bytes() != src.read_bytes():
                shutil.copyfile(src, stage / filename)
                updates.append((stage / filename, dest))
        if (
            not entry.is_file()
            or entry.read_bytes() != (stage / ENTRY).read_bytes()
        ):
            updates.append((stage / ENTRY, entry))

        # Reuse the application launcher so its quoted Exec path stays in
        # sync on upgrades. Preserve an existing link to the same launcher.
        if not startup.is_symlink():
            login_link = stage / "autostart" / ENTRY
            login_link.parent.mkdir()
            login_link.symlink_to(entry.absolute())
            updates.append((login_link, startup))

        apply_updates(stage, state, updates)

    if shutil.which("update-desktop-database"):
        subprocess.run(
            ["update-desktop-database", str(entry.parent)], check=False
        )
    print(
        f"Installed {runtime} with automatic startup at login. "
        "Restart only the indicator to load the new code."
    )


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    os.umask(0o077)
    install()
