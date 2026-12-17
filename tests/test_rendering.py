"""Offline checks for Cairo rendering and the AppIndicator PNG cache."""

import sys
import unittest

if sys.platform != "win32":
    from ai_quota_tray.rendering import PanelIcons, draw_page, slide


@unittest.skipIf(sys.platform == "win32", "GTK rendering is specific to GNOME")
class RenderingTests(unittest.TestCase):
    def test_panel_drawing(self) -> None:
        cases = [
            (("99%",), ("5%", "100%")),
            (("80%", "97%"), ("100%",)),
            (("100%", "0%"), ("<1%", ">99%")),
        ]
        for a, b in cases:
            with self.subTest(codex=a, agy=b):
                first = draw_page("Codex", a)
                second = draw_page("AGY", b)
                for image in (
                    first,
                    second,
                    slide(first, second, -45),
                    slide(second, first, 45),
                ):
                    self.assertEqual(
                        (image.get_width(), image.get_height()), (96, 24)
                    )
                    pixels = bytes(image.get_data())
                    stride = image.get_stride()
                    self.assertFalse(any(pixels[:stride] + pixels[-stride:]))
                    self.assertTrue(any(pixels))

    def test_cache_generations_and_cleanup(self) -> None:
        icons = PanelIcons()
        self.addCleanup(icons.close)
        columns = [("Codex", ("52%", "77%")), ("AGY", ("90%",))]
        icons.update(columns)
        self.assertEqual(icons.columns, columns)
        self.assertEqual(icons.description(0), "Codex 52% / 77%")
        self.assertEqual(icons.description(1), "AGY 90%")
        first = icons.image(0)
        transition = icons.image(0, -45)
        self.assertNotEqual(first.read_bytes(), transition.read_bytes())
        self.assertTrue(first.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))
        icons.update(columns)
        self.assertEqual(icons.image(0), first)
        icons.update([("Codex", ("51%",)), columns[1]])
        second = icons.image(0)
        self.assertNotEqual(first, second)
        self.assertTrue(first.exists())
        icons.update(columns)
        self.assertFalse(first.exists())
        self.assertFalse(transition.exists())
        self.assertTrue(second.exists())
        icons.close()
        self.assertFalse(second.parent.exists())
