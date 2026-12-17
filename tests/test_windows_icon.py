"""Decode scaled icons and exercise native handles without a taskbar."""

import struct
import sys
import unittest

from ai_quota_tray.windows_icon import _quota, icon_resource, tooltip

if sys.platform == "win32":
    from ai_quota_tray import win32


@unittest.skipUnless(sys.platform == "win32", "Windows notification area")
class WindowsIconTests(unittest.TestCase):
    def test_tightest_percentage_and_counts(self):
        for values, label in (
            (("42%", "7%"), "7"),
            (("100%", ">99%"), ">99"),
            (("1%", "<1%"), "<1"),
            (("<1%", "0%"), "0"),
            (("—", "100%"), "100"),
            (("12", "—"), "12"),
            (("12345",), "…"),
            (("—",), "—"),
        ):
            with self.subTest(values=values):
                self.assertEqual(_quota(values)[0], label)
                unit = "%" if any(v.endswith("%") for v in values) else ""
                self.assertEqual(
                    icon_resource(("Codex", values)),
                    icon_resource(("Codex", (label + unit,))),
                )

    def test_scaled_alpha_masks_and_native_handles(self):
        for size in (16, 20, 24, 32, 40):
            with self.subTest(size=size):
                bits = icon_resource(("Codex", ("72%",)), size)
                self.assertEqual(
                    struct.unpack_from("<IIIHH", bits),
                    (40, size, size * 2, 1, 32),
                )
                end = 40 + size * size * 4
                alpha = bits[43:end:4]
                mask = bits[end:]
                stride = (size + 31) // 32 * 4
                self.assertEqual(len(mask), size * stride)
                self.assertEqual(alpha[0], 0)
                self.assertIn(255, alpha)
                glyph = alpha[len(alpha) // 2 :]
                self.assertTrue(any(0 < a < 255 for a in glyph))
                for i, opacity in enumerate(alpha):
                    y, x = divmod(i, size)
                    bit = mask[y * stride + x // 8] & (128 >> (x % 8))
                    self.assertEqual(bool(bit), not opacity)
                icon = win32.user.CreateIconFromResourceEx(
                    bits, len(bits), True, 0x30000, size, size, 0
                )
                self.assertTrue(icon)
                self.assertTrue(win32.user.DestroyIcon(icon))

    def test_theme_and_empty_track(self):
        for name, dark, accent in (
            ("Codex", True, 0x70A8FF),
            ("Codex", False, 0x2264D1),
            ("AGY", True, 0x48D6AD),
            ("AGY", False, 0x007D60),
        ):
            with self.subTest(service=name, dark=dark):
                for value in ("0%", "—", "53", "100%"):
                    bits = icon_resource((name, (value,)), 20, dark)
                    pixels = struct.unpack_from("<400I", bits, 40)
                    track = [p >> 24 for p in pixels if p & 0xFFFFFF == accent]
                    self.assertTrue(track)
                    self.assertEqual(max(track) == 255, value == "100%")
                    glyph = 0xF7FAFF if dark else 0x152130
                    self.assertIn(glyph, [p & 0xFFFFFF for p in pixels[100:]])

    def test_chinese_tooltip(self):
        tip = tooltip([("Codex", ("20%", "90%"))], 0, chinese=True)
        self.assertTrue(tip.startswith("剩余额度"))
        self.assertIn("5 小时 20%", tip)
        self.assertIn("每周 90%", tip)
