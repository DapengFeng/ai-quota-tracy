"""Interaction tests use simulated monotonic times."""

import unittest

from ai_quota_tray.carousel import Carousel


class CarouselTests(unittest.TestCase):
    def test_hover_and_manual_navigation(self) -> None:
        slider = Carousel(0)
        self.assertFalse(slider.due(3))
        self.assertTrue(slider.due(4))
        slider.move(4)
        self.assertEqual(slider.index, 1)
        slider.set_hover(True, 5)
        self.assertFalse(slider.due(100))
        self.assertTrue(slider.move(102, manual=True))
        self.assertFalse(slider.move(102.04, manual=True))
        self.assertEqual(slider.index, 0)
        self.assertFalse(slider.due(130))
        slider.set_hover(False, 131)
        self.assertFalse(slider.due(133))
        self.assertTrue(slider.due(135))

    def test_menu_and_scroll_hold(self) -> None:
        slider = Carousel(0)
        slider.set_menu(True, 136)
        self.assertFalse(slider.due(161))
        slider.set_menu(False, 163)
        self.assertTrue(slider.due(167))
        slider.move(168, manual=True)
        self.assertFalse(slider.due(176.99))
        self.assertTrue(slider.due(177))

    def test_overlapping_pauses_resume_after_both_end(self) -> None:
        slider = Carousel(0)
        slider.set_menu(True, 1)
        slider.set_hover(True, 2)
        slider.set_menu(False, 3)
        self.assertFalse(slider.due(10))
        slider.set_hover(False, 11)
        slider.set_hover(False, 12)
        self.assertFalse(slider.due(14.99))
        self.assertTrue(slider.due(15))

    def test_scroll_debounce(self) -> None:
        slider = Carousel(0)
        self.assertTrue(slider.move(0, manual=True))
        self.assertFalse(slider.move(0.21, manual=True))
        self.assertTrue(slider.move(0.22, manual=True))
        self.assertEqual(slider.index, 0)
