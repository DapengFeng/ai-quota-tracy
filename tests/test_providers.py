import io
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from ai_quota_tray import providers
from ai_quota_tray.models import FIVE_HOURS, WEEKLY, Limit


def ag_response(buckets):
    groups = [{"name": "Gemini Models", "buckets": buckets}]
    return {"status": "SUCCESS", "command": {"data": {"groups": groups}}}


class ParsingTests(unittest.TestCase):
    def test_codex_buckets_and_window_labels(self):
        named = {
            "primary": {
                "usedPercent": 10,
                "windowDurationMins": 10080,
                "resetsAt": 100,
            },
            "secondary": {
                "usedPercent": 60,
                "windowDurationMins": 300,
                "resetsAt": 50,
            },
        }
        data = {
            "rateLimits": {"primary": {"usedPercent": 99}},
            "rateLimitsByLimitId": {"codex": named},
        }
        self.assertEqual(
            providers.parse_codex(data),
            [Limit("", WEEKLY, 90, 100), Limit("", FIVE_HOURS, 40, 50)],
        )

    def test_codex_unrelated_and_unknown(self):
        for primary in (
            None,
            {"usedPercent": True},
            {"usedPercent": float("inf")},
        ):
            self.assertEqual(
                providers.parse_codex({"rateLimits": {"primary": primary}}), []
            )
        other = {"limitId": "other", "primary": {"usedPercent": 42}}
        self.assertEqual(providers.parse_codex({"rateLimits": other}), [])

    def test_ag_mixed_windows(self):
        data = ag_response(
            [
                {
                    "window": "weekly",
                    "remaining_fraction": 1,
                    "reset_time": "2030-01-01T00:00:00Z",
                },
                {
                    "window": "5h",
                    "remaining_fraction": 0,
                    "remaining_amount": 3,
                },
                {
                    "window": "daily",
                    "remaining_fraction": 0.5,
                    "disabled": True,
                },
                {"window": "daily", "remaining_amount": 0},
                {"window": "monthly", "remaining_fraction": 2},
            ]
        )
        self.assertEqual(
            providers.parse_ag(data),
            [
                Limit("Gemini", WEEKLY, 100, 1893456000),
                Limit("Gemini", FIVE_HOURS, 0, None),
                Limit("Gemini", "Daily", None, None, 0),
            ],
        )


class OfflineTests(unittest.TestCase):
    def test_stdio_protocol_with_notifications(self):
        request = io.BytesIO()
        replies = iter(
            [
                {"id": 1, "result": {}},
                {"method": "notification"},
                {
                    "id": 2,
                    "result": {"rateLimits": {"primary": {"usedPercent": 20}}},
                },
            ]
        )
        with patch.object(providers, "_messages", return_value=replies):
            rows = providers._codex_query(request, io.BytesIO())
        methods = [
            json.loads(row)["method"]
            for row in request.getvalue().splitlines()
        ]
        self.assertEqual(
            methods, ["initialize", "initialized", "account/rateLimits/read"]
        )
        self.assertEqual(rows, [Limit("", "Current quota", 80, None)])

    @patch.object(providers, "child_env", return_value={})
    @patch.object(providers, "executable", return_value="agy")
    @patch.object(subprocess, "Popen")
    def test_ag_cli(self, popen, _executable, _env):
        process = popen.return_value.__enter__.return_value
        process.returncode = 0
        output = json.dumps(
            ag_response([{"window": "5h", "remaining_fraction": 0.5}])
        )
        process.communicate.return_value = (output.encode(), None)
        self.assertEqual(
            providers.fetch("Antigravity"),
            ([Limit("Gemini", FIVE_HOURS, 50, None)], ""),
        )
        self.assertEqual(popen.call_args.args[0], ["agy", "usage", "--json"])
        process.communicate.assert_called_once_with(timeout=25)
        env = popen.call_args.kwargs["env"]
        self.assertEqual(
            env.get("AGY_CLI_DISABLE_AUTO_UPDATE"),
            "true" if os.name == "nt" else None,
        )
        if os.name != "nt":
            self.assertNotIn("startupinfo", popen.call_args.kwargs)
            self.assertNotIn("creationflags", popen.call_args.kwargs)

    @patch.object(providers, "CODEX_TIMEOUT", 0.1)
    def test_pipe_partial_line_times_out(self):
        read_fd, write_fd = os.pipe()
        with os.fdopen(read_fd, "rb") as reader, os.fdopen(
            write_fd, "wb", buffering=0
        ) as writer:
            writer.write(b'{"id":1}\r\n{"id":')
            messages = providers._messages(reader)
            self.assertEqual(next(messages), {"id": 1})
            with self.assertRaises(TimeoutError):
                next(messages)

    @patch.object(providers, "codex")
    def test_expired_and_private_errors(self, codex):
        codex.return_value = [Limit("", WEEKLY, 90, 1)]
        self.assertEqual(
            providers.fetch("Codex"), ([], "Waiting for quota reset")
        )
        codex.side_effect = [
            TimeoutError(),
            FileNotFoundError(),
            ValueError("sensitive"),
        ]
        self.assertEqual(providers.fetch("Codex")[1], "Quota query timed out")
        self.assertEqual(providers.fetch("Codex")[1], "CLI not found")
        self.assertEqual(
            providers.fetch("Codex"),
            (
                [],
                "Quota query failed. Check your connection and sign-in status.",
            ),
        )

    @patch.dict(
        os.environ, {"https_proxy": "http://localhost:8080"}, clear=True
    )
    def test_proxy_override(self):
        # Windows normalizes environment keys to upper case.
        key = "HTTPS_PROXY" if os.name == "nt" else "https_proxy"
        self.assertEqual(providers.child_env()[key], "http://localhost:8080")


@unittest.skipUnless(os.name == "nt", "Windows CLI discovery and pipes")
class WindowsTests(unittest.TestCase):
    @patch.dict(os.environ, {"AGY_CLI_DISABLE_AUTO_UPDATE": "false"})
    @patch.object(subprocess, "Popen")
    @patch.object(providers, "executable", return_value="fake.exe")
    def test_only_ag_usage_skips_self_update(self, _executable, popen):
        flag = "AGY_CLI_DISABLE_AUTO_UPDATE"
        for name, action, expected in (
            ("agy", "usage", "true"),
            ("codex", "app-server", "false"),
            ("agy", "update", "false"),
        ):
            with providers._cli(name, action):
                self.assertEqual(popen.call_args.kwargs["env"][flag], expected)
                self.assertEqual(os.environ[flag], "false")

    def assert_hidden(self, options):
        self.assertEqual(options["creationflags"], subprocess.CREATE_NO_WINDOW)
        startup = options["startupinfo"]
        self.assertTrue(startup.dwFlags & subprocess.STARTF_USESHOWWINDOW)
        self.assertEqual(startup.wShowWindow, subprocess.SW_HIDE)

    @patch.object(subprocess, "run")
    @patch.object(subprocess, "Popen")
    @patch.object(providers, "executable", return_value="fake.exe")
    def test_queries_and_timeout_cleanup_are_hidden(
        self, _executable, popen, run
    ):
        for name in ("codex", "agy"):
            with providers._cli(name, interactive=name == "codex"):
                self.assert_hidden(popen.call_args.kwargs)

        providers._terminate(Mock(pid=123, poll=Mock(return_value=0)))
        self.assert_hidden(run.call_args.kwargs)

    def test_install_paths_and_npm_shim(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(
            os.environ,
            {
                "PATH": "",
                "LOCALAPPDATA": tmp,
                "APPDATA": tmp,
                "USERPROFILE": tmp,
            },
        ):
            root = Path(tmp)
            for name, relative in (
                ("codex", "Programs/OpenAI/Codex/bin/codex.exe"),
                ("agy", "agy/bin/agy.exe"),
            ):
                cli = root / relative
                cli.parent.mkdir(parents=True)
                cli.touch()
                self.assertEqual(providers.executable(name), str(cli))
            shim = root / "npm/codex.cmd"
            shim.parent.mkdir()
            shim.touch()
            os.environ["PATH"] = str(shim.parent)
            self.assertEqual(providers.executable("codex"), str(shim))

    def test_codex_cmd_and_stdio(self):
        # Launch a local shim and fake server, with no accounts or network.
        with tempfile.TemporaryDirectory(prefix="quota test ") as tmp:
            env = {"PATH": tmp, "TEST_PYTHON": sys.executable}
            root = Path(tmp)
            (root / "codex.cmd").write_text(
                '@"%TEST_PYTHON%" -E -s -B "%~dp0fake.py" %*\n',
                encoding="ascii",
            )
            (root / "fake.py").write_text(
                textwrap.dedent("""
                    import ctypes, json, sys
                    # This process is a child of the cmd.exe launcher.
                    get_console = ctypes.windll.kernel32.GetConsoleWindow
                    get_console.restype = ctypes.c_void_p
                    hwnd = ctypes.c_void_p(get_console())
                    assert not ctypes.windll.user32.IsWindowVisible(hwnd)
                    args = ['app-server', '--listen', 'stdio://']
                    assert sys.argv[1:] == args
                    assert json.loads(input())['method'] == 'initialize'
                    print('{"id":1,"result":{}}', flush=True)
                    assert json.loads(input())['method'] == 'initialized'
                    method = json.loads(input())['method']
                    assert method == 'account/rateLimits/read'
                    limits = {'primary': {'usedPercent': 12}}
                    reply = {'id': 2, 'result': {'rateLimits': limits}}
                    print(json.dumps(reply), flush=True)
                    """),
                encoding="ascii",
            )
            with patch.dict(os.environ, env):
                self.assertEqual(
                    providers.executable("codex"), str(root / "codex.cmd")
                )
                self.assertEqual(
                    providers.codex(), [Limit("", "Current quota", 88, None)]
                )
