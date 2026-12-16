import unittest

from ai_quota_tray.models import FIVE_HOURS, WEEKLY, Limit, summary


class ModelTests(unittest.TestCase):
    def test_expiry_boundary_and_lowest_remaining(self):
        rows = [Limit("", WEEKLY, 90, 100), Limit("", FIVE_HOURS, 40, 50)]
        self.assertEqual(summary(rows, 49), "40%")
        self.assertEqual(summary(rows, 50), "90%")
        self.assertEqual(summary(rows, 100), "—")

    def test_values_near_zero_and_full(self):
        for percent, label in [
            (0, "0%"),
            (0.1, "<1%"),
            (99.9, ">99%"),
            (100, "100%"),
        ]:
            with self.subTest(percent=percent):
                self.assertEqual(Limit("", "", percent, None).value(), label)

    def test_no_comparison_of_unrelated_counts(self):
        count = Limit("Gemini", "Daily", None, None, 3)
        self.assertEqual(count.describe(), "Gemini · Daily    3 remaining")
        self.assertEqual(summary([count], 42), "3")
        self.assertEqual(
            summary([count, Limit("Other", "", None, None, 1)], 42), "—"
        )
