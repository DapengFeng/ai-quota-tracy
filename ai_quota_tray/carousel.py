"""Timing and interaction state for the two quota pages."""

DWELL = 4.0
SCROLL_HOLD = 9.0
SCROLL_DEBOUNCE = 0.22


class Carousel:
    """Use the caller's monotonic clock for UI and test timing."""

    def __init__(self, now: float) -> None:
        self.index = 0
        self.hover = False
        self.menu = False
        self.next_slide = now + DWELL
        self.last_scroll = float("-inf")

    def set_hover(self, active: bool, now: float) -> None:
        if self.hover and not active:
            self.next_slide = now + DWELL
        self.hover = active

    def set_menu(self, active: bool, now: float) -> None:
        if self.menu and not active:
            self.next_slide = now + DWELL
        self.menu = active

    def due(self, now: float) -> bool:
        return not self.hover and not self.menu and now >= self.next_slide

    def move(self, now: float, manual: bool = False) -> bool:
        """Switch pages once per scroll wheel step."""
        if manual:
            if now - self.last_scroll < SCROLL_DEBOUNCE:
                return False
            self.last_scroll = now
        self.index = 1 - self.index
        self.next_slide = now + (
            SCROLL_HOLD if manual and not self.hover else DWELL
        )
        return True
