import unittest

from ai_quota_tray.models import FIVE_HOURS, WEEKLY, Limit
from ai_quota_tray.presentation import build_view, panel_values


class LayoutTests(unittest.TestCase):
    def test_single_and_dual_windows(self):
        week = Limit("", WEEKLY, 89, 100)
        fast = Limit("", FIVE_HOURS, 73, 50)
        self.assertEqual(panel_values([week], 5), ("89%",))
        self.assertEqual(panel_values([week, fast], 5), ("73%", "89%"))
        self.assertEqual(panel_values([fast, week], 50), ("89%",))
        self.assertEqual(panel_values([fast], 5), ("73%", "—"))
        self.assertEqual(panel_values([week, fast], 101), ("—",))

    def test_multiple_groups_and_missing_provider(self):
        rows = [
            Limit("Gemini", WEEKLY, 100, None),
            Limit("Gemini", FIVE_HOURS, 60, None),
            Limit("Other", FIVE_HOURS, 0, None),
            Limit("Other", WEEKLY, 80, None),
        ]
        state = {"Codex": ([], 0), "Antigravity": (rows, 0)}
        columns, groups = build_view(state, 10)
        self.assertEqual(columns, [("Codex", ("—",)), ("AGY", ("0%", "80%"))])
        self.assertEqual(groups[0][1], ("—",))
        self.assertIn("Gemini · 5h", groups[1][1][0])
        self.assertIn("Other · Weekly", groups[1][1][-1])
        self.assertEqual(build_view(state, 86401)[0][-1], ("AGY", ("—",)))
