#!/usr/bin/python3
"""Install the tray and GNOME extension in the user's XDG directories."""

import argparse
import json
import os
import shutil
import subprocess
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


def install() -> None:
    data = xdg("XDG_DATA_HOME", ".local/share")
    state = xdg("XDG_STATE_HOME", ".local/state")
    meta = json.loads((SOURCE / "extension/metadata.json").read_text())
    uuid = meta["uuid"]
    if Path(uuid).name != uuid or not uuid.endswith("@jarvis.local"):
        raise ValueError("Unexpected extension ID")

    runtime = data / NAME
    extension = data / "gnome-shell/extensions" / uuid
    entry = data / "applications" / ENTRY
    for target in (runtime, extension, entry):
        if target.is_symlink() or target.resolve() == SOURCE:
            raise SystemExit(f"Refusing to replace {target}")
    if runtime.exists() and not (runtime / "tray.py").is_file():
        raise SystemExit(f"Unrecognized install directory: {runtime}")
    if extension.exists() and not (extension / "metadata.json").is_file():
        raise SystemExit(f"Unrecognized extension: {extension}")

    data.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix=".quota-install-", dir=data
    ) as temp:
        stage = Path(temp)
        app = stage / NAME
        package = app / "ai_quota_tray"
        package.mkdir(parents=True)
        for file in (SOURCE / "ai_quota_tray").glob("*.py"):
            shutil.copyfile(file, package / file.name)
        shutil.copyfile(SOURCE / "tray.py", app / "tray.py")
        subprocess.run(
            [
                "/usr/bin/python3",
                "-E",
                "-s",
                "-B",
                "-c",
                "from ai_quota_tray.app import QuotaApp",
            ],
            cwd=app,
            check=True,
        )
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

        # Preserve the old files, including the previous flat Python layout.
        backups = state / NAME / "backups"
        backups.mkdir(parents=True, exist_ok=True)
        backup = Path(tempfile.mkdtemp(prefix="previous-", dir=backups))
        replaced = []
        try:
            for src, dest in updates:
                dest.parent.mkdir(parents=True, exist_ok=True)
                old = backup / dest.name if dest.exists() else None
                if old:
                    shutil.move(dest, old)
                replaced.append((dest, old))
                src.rename(dest)
        except Exception:
            for dest, old in reversed(replaced):
                if dest.exists():
                    dest.rename(stage / dest.name)
                if old:
                    shutil.move(old, dest)
            raise
        if any(backup.iterdir()):
            print(f"Previous files saved in {backup}")
        else:
            backup.rmdir()

    if shutil.which("update-desktop-database"):
        subprocess.run(
            ["update-desktop-database", str(entry.parent)], check=False
        )
    print(
        f"Installed {runtime}. Restart only the indicator to load the new code."
    )


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    os.umask(0o077)
    install()
