"""Atomic user-only snapshots containing display values and reset times."""

import json
import os
import stat
import tempfile
import time
from collections.abc import Iterable
from contextlib import suppress
from dataclasses import asdict
from pathlib import Path

from .models import Limit, number, reset_time, title

if os.name == "nt":
    FOLDER = (
        Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local")
        / "ai-quota-tray/cache"
    )
else:
    FOLDER = (
        Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
        / "ai-quota-tray"
    )
MAX_BYTES = 65536
DAY = 86400


def available(rows: Iterable[Limit], stamp: float, now: float) -> list[Limit]:
    """An explicit reset wins.

    Keep other cached windows for at most one day.
    """
    recent = 0 <= now - stamp < DAY
    return [
        row
        for row in rows
        if row.valid(now) and (row.reset is not None or recent)
    ]


def _trusted(info: os.stat_result) -> bool:
    if os.name == "nt":
        # Inherit the user's LocalAppData ACLs. Reject junctions and links.
        attributes = info.st_file_attributes
        return not (attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    return info.st_uid == os.getuid()


def _check_directory(directory: Path, *, create: bool = False) -> bool:
    paths = (directory,)
    if os.name == "nt" and directory == FOLDER:
        # Check the app directory before creating or reading its cache.
        paths = (directory.parent, directory)
    for path in paths:
        if create:
            path.mkdir(exist_ok=True, mode=0o700, parents=True)
        info = path.lstat()
        if not stat.S_ISDIR(info.st_mode) or not _trusted(info):
            return False
    return True


def save(app: str, rows: Iterable[Limit], directory: Path = FOLDER) -> None:
    temporary = None
    try:
        if not _check_directory(directory, create=True):
            return
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=directory, delete=False
        ) as out:
            temporary = Path(out.name)
            json.dump(
                [asdict(row) for row in rows],
                out,
                ensure_ascii=False,
                allow_nan=False,
            )
        temporary.replace(directory / f"{app}.json")
    except (OSError, ValueError, TypeError):
        if temporary:
            with suppress(OSError):
                temporary.unlink(missing_ok=True)


def read(app: str, directory: Path = FOLDER) -> tuple[list[Limit], float]:
    """Treat corrupt, oversized or untrusted snapshots as cache misses."""
    path = directory / f"{app}.json"
    try:
        if not _check_directory(directory):
            return [], 0
        info = path.lstat()
        if (
            not stat.S_ISREG(info.st_mode)
            or not _trusted(info)
            or info.st_size > MAX_BYTES
        ):
            return [], 0
        rows = []
        for entry in json.loads(path.read_text(encoding="utf-8")):
            percent, amount = entry.get("percent"), entry.get("amount")
            if percent is None:
                if not number(amount) or amount < 0:
                    continue
            elif not number(percent) or not 0 <= percent <= 100:
                continue
            rows.append(
                Limit(
                    title(entry["group"]),
                    title(entry["window"]),
                    percent,
                    reset_time(entry["reset"]),
                    amount,
                )
            )
        return available(rows, info.st_mtime, time.time()), info.st_mtime
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        OverflowError,
        RecursionError,
    ):
        return [], 0
