"""Query the CLIs for quotas without reading credentials or history."""

import json
import os
import selectors
import shutil
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO

from .models import FIVE_HOURS, WEEKLY, Limit, number, reset_time, title

PERIODS = {
    "weekly": WEEKLY,
    "5h": FIVE_HOURS,
    "daily": "Daily",
    "monthly": "Monthly",
}
CODEX_TIMEOUT = 20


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
    if os.name == "nt":
        # Search explicit PATH entries only. Older shutil.which versions
        # implicitly search the launch directory first on Windows.
        dirs = [Path(entry.strip('"')) for entry in os.get_exec_path()]
        dirs.append(Path.home() / ".local/bin")
        if appdata := os.environ.get("LOCALAPPDATA"):
            if name == "codex":
                dirs.append(Path(appdata) / "Programs/OpenAI/Codex/bin")
            elif name == "agy":
                dirs.append(Path(appdata) / "agy/bin")
        if roaming := os.environ.get("APPDATA"):
            dirs.append(Path(roaming) / "npm")
        for directory in dirs:
            if not directory.is_absolute():
                continue
            for suffix in (".exe", ".cmd", ".bat"):
                candidate = directory / (name + suffix)
                if os.path.isfile(candidate):
                    return str(candidate)
        raise FileNotFoundError(name)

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
    """Use the GNOME HTTPS proxy unless the environment overrides it."""
    env = os.environ.copy()
    if os.name == "nt" or env.get("HTTPS_PROXY") or env.get("https_proxy"):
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


def _chunks(stream: BinaryIO, deadline: float) -> Iterator[bytes]:
    fd = stream.fileno()
    if os.name == "nt":
        # Windows selectors only support sockets. Peek before reading so
        # that even a partial line from a stalled CLI respects the deadline.
        import ctypes
        import msvcrt

        peek = ctypes.windll.kernel32.PeekNamedPipe
        handle = ctypes.c_void_p(msvcrt.get_osfhandle(fd))
        available = ctypes.c_ulong()
        while time.monotonic() < deadline:
            if not peek(handle, None, 0, None, ctypes.byref(available), None):
                raise ValueError("Closed CLI pipe")
            if available.value:
                yield os.read(fd, min(65536, available.value))
            else:
                time.sleep(0.02)
    else:
        with selectors.DefaultSelector() as selector:
            selector.register(stream, selectors.EVENT_READ)
            while time.monotonic() < deadline:
                if not selector.select(max(0, deadline - time.monotonic())):
                    break
                yield os.read(fd, 65536)
    raise TimeoutError()


def _messages(stream: BinaryIO) -> Iterator[dict]:
    """Read complete response lines under a single deadline."""
    pending = b""
    for chunk in _chunks(stream, time.monotonic() + CODEX_TIMEOUT):
        if not chunk or len(pending) + len(chunk) > 2_000_000:
            raise ValueError("Invalid CLI response")
        *lines, pending = (pending + chunk).split(b"\n")
        for line in lines:
            yield json.loads(line)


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


def _background_options() -> dict:
    if os.name != "nt":
        return {}
    # Suppress the console and request a hidden first window from launchers
    # that create their own. Each concurrent query gets its own STARTUPINFO.
    return {
        "creationflags": subprocess.CREATE_NO_WINDOW,
        "startupinfo": subprocess.STARTUPINFO(
            dwFlags=subprocess.STARTF_USESHOWWINDOW,
            wShowWindow=subprocess.SW_HIDE,
        ),
    }


def _terminate(process: subprocess.Popen) -> None:
    if os.name == "nt":
        # An npm .cmd shim may have started both node and the real CLI.
        # Terminating just cmd.exe would leave them holding the pipes open.
        try:
            root = Path(os.environ["SystemRoot"])
            subprocess.run(
                [
                    str(root / "System32/taskkill.exe"),
                    "/PID",
                    str(process.pid),
                    "/T",
                    "/F",
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=3,
                check=False,
                **_background_options(),
            )
        except (KeyError, OSError, subprocess.TimeoutExpired):
            pass
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            process.kill()


@contextmanager
def _cli(name: str, *args: str, interactive: bool = False):
    program = executable(name)
    env = child_env()
    if os.name == "nt" and name == "agy" and args[:1] == ("usage",):
        # The periodic self-updater can open a separate Windows Terminal.
        # Limit the opt-out to this background quota query.
        env["AGY_CLI_DISABLE_AUTO_UPDATE"] = "true"
    with subprocess.Popen(
        [program, *args],
        stdin=subprocess.PIPE if interactive else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        cwd=Path.home().anchor if os.name == "nt" else "/",
        env=env,
        bufsize=0,
        **_background_options(),
    ) as process:
        try:
            yield process
        finally:
            if process.stdin:
                process.stdin.close()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    pass
            if process.poll() is None:
                _terminate(process)


def codex() -> list[Limit]:
    with _cli(
        "codex", "app-server", "--listen", "stdio://", interactive=True
    ) as process:
        return _codex_query(process.stdin, process.stdout)


def antigravity() -> list[Limit]:
    with _cli("agy", "usage", "--json") as process:
        stdout, _ = process.communicate(timeout=25)
        if process.returncode:
            raise ValueError("Account query failed")
        return parse_ag(json.loads(stdout))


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
