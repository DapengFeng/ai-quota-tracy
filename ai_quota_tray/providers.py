"""Query the CLIs for quotas without reading credentials or history."""

import json
import os
import selectors
import shutil
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO

from .models import FIVE_HOURS, WEEKLY, Limit, number, reset_time, title

PERIODS = {
    "weekly": WEEKLY,
    "5h": FIVE_HOURS,
    "daily": "Daily",
    "monthly": "Monthly",
}


def _duration(minutes: float | None) -> str:
    if not number(minutes) or minutes <= 0:
        return "Current quota"
    if minutes == 10080:
        return WEEKLY
    if minutes % 1440 == 0:
        return f"{minutes / 1440:g}d"
    if minutes % 60 == 0:
        return f"{minutes / 60:g}h"
    return f"{minutes:g}min"


def parse_codex(data: dict) -> list[Limit]:
    """Prefer the named Codex bucket over the legacy single-bucket response."""
    buckets = data.get("rateLimitsByLimitId") or {}
    selected = buckets.get("codex") or data.get("rateLimits") or {}
    if selected.get("limitId") not in ("codex", None):
        return []
    rows = []
    for key in ("primary", "secondary"):
        window = selected.get(key) or {}
        used = window.get("usedPercent")
        if number(used):
            label = _duration(window.get("windowDurationMins"))
            rows.append(
                Limit(
                    "",
                    label,
                    max(0, min(100, 100 - used)),
                    reset_time(window.get("resetsAt")),
                )
            )
    return rows


def parse_ag(data: dict) -> list[Limit]:
    """Antigravity reports remaining fractions or, for some buckets, counts."""
    if data.get("status") != "SUCCESS":
        return []
    rows = []
    for group in data.get("command", {}).get("data", {}).get("groups", []):
        name = title(group.get("name")).removesuffix(" Models")
        for bucket in group.get("buckets", []):
            if bucket.get("disabled"):
                continue
            fraction = bucket.get("remaining_fraction")
            count = bucket.get("remaining_amount")
            percent = None
            if number(fraction) and 0 <= fraction <= 1:
                percent, count = fraction * 100, None
            elif not number(count) or count < 0:
                continue
            window = title(bucket.get("window"))
            label = PERIODS.get(window, window or title(bucket.get("name")))
            rows.append(
                Limit(
                    name,
                    label,
                    percent,
                    reset_time(bucket.get("reset_time")),
                    count,
                )
            )
    return rows


def executable(name: str) -> str:
    local = Path.home() / ".local/bin" / name
    if os.access(local, os.X_OK):
        return str(local)
    if found := shutil.which(name):
        return found
    bundled = "/usr/lib/chatgpt/resources/codex"
    if name == "codex" and os.access(bundled, os.X_OK):
        return bundled
    raise FileNotFoundError(name)


def child_env() -> dict[str, str]:
    """Use the desktop HTTPS proxy unless the environment overrides it."""
    env = os.environ.copy()
    if env.get("HTTPS_PROXY") or env.get("https_proxy"):
        return env
    from gi.repository import Gio

    proxy = Gio.Settings.new("org.gnome.system.proxy")
    if proxy.get_string("mode") != "manual":
        return env
    https = proxy.get_child("https")
    host, port = https.get_string("host"), https.get_int("port")
    if host and 0 < port < 65536 and not any(c in host for c in "/@ "):
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        env["HTTPS_PROXY"] = env["https_proxy"] = f"http://{host}:{port}"
        ignore = list(proxy.get_strv("ignore-hosts")) + [
            "localhost",
            "127.0.0.1",
            "::1",
        ]
        ignore.append(env.get("NO_PROXY") or env.get("no_proxy") or "")
        env["NO_PROXY"] = env["no_proxy"] = ",".join(ignore)
    return env


def _messages(stream: BinaryIO) -> Iterator[dict]:
    """Read complete response lines under a single deadline."""
    deadline = time.monotonic() + 20
    pending = b""
    with selectors.DefaultSelector() as selector:
        selector.register(stream, selectors.EVENT_READ)
        while time.monotonic() < deadline:
            if not selector.select(max(0, deadline - time.monotonic())):
                break
            chunk = os.read(stream.fileno(), 65536)
            if not chunk or len(pending) + len(chunk) > 2_000_000:
                raise ValueError("Invalid CLI response")
            *lines, pending = (pending + chunk).split(b"\n")
            for line in lines:
                yield json.loads(line)
    raise TimeoutError()


def _codex_query(stdin: BinaryIO, stdout: BinaryIO) -> list[Limit]:
    messages = _messages(stdout)

    def send(method: str, **fields) -> None:
        stdin.write((json.dumps({"method": method, **fields}) + "\n").encode())

    def result(request_id: int) -> dict:
        for msg in messages:
            if msg.get("id") == request_id and "method" not in msg:
                if "error" in msg:
                    raise ValueError("Account query failed")
                return msg["result"]
        raise ValueError("Missing CLI response")

    client = {"name": "quota_tray", "title": "Quota Tray", "version": "1.0.0"}
    send("initialize", id=1, params={"clientInfo": client})
    result(1)
    send("initialized")
    send("account/rateLimits/read", id=2, params={})
    return parse_codex(result(2))


def codex() -> list[Limit]:
    with subprocess.Popen(
        [executable("codex"), "app-server", "--listen", "stdio://"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        cwd="/",
        env=child_env(),
        bufsize=0,
    ) as process:
        try:
            return _codex_query(process.stdin, process.stdout)
        finally:
            process.stdin.close()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.terminate()
                try:
                    process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    process.kill()


def antigravity() -> list[Limit]:
    response = subprocess.run(
        [executable("agy"), "usage", "--json"],
        cwd="/",
        env=child_env(),
        timeout=25,
        check=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    return parse_ag(json.loads(response.stdout))


def fetch(provider: str) -> tuple[list[Limit], str]:
    """Never expose CLI error text, which may contain account details."""
    try:
        rows = {"Codex": codex, "Antigravity": antigravity}[provider]()
        now = time.time()
        active = [row for row in rows if row.valid(now)]
        if active:
            return active, ""
        return [], "Waiting for quota reset" if rows else "No quota available"
    except FileNotFoundError:
        return [], "CLI not found"
    except (TimeoutError, subprocess.TimeoutExpired):
        return [], "Quota query timed out"
    except Exception:
        return (
            [],
            "Quota query failed. Check your connection and sign-in status.",
        )
