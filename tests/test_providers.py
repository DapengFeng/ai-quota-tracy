import io
import json
import os
import subprocess
import unittest
from unittest.mock import patch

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
    @patch.object(subprocess, "run")
    def test_ag_cli(self, run, _executable, _env):
        run.return_value.stdout = json.dumps(
            ag_response([{"window": "5h", "remaining_fraction": 0.5}])
        )
        self.assertEqual(
            providers.fetch("Antigravity"),
            ([Limit("Gemini", FIVE_HOURS, 50, None)], ""),
        )
        self.assertEqual(run.call_args.args[0], ["agy", "usage", "--json"])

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
        self.assertEqual(
            providers.child_env()["https_proxy"], "http://localhost:8080"
        )
