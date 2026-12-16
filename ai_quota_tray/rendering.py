"""Generate wide PNG frames for the Ubuntu AppIndicator fallback."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from tempfile import TemporaryDirectory

import cairo
import gi

from .presentation import Column

gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import GLib, Pango, PangoCairo  # noqa: E402

WIDTH, HEIGHT = 96, 24
GAP = 8
PADDING = 2
FONT = "Ubuntu Sans Semi-Bold"
TITLE_SIZE = 15
STACKED_SIZE = 11


def draw_page(name: str, values: Sequence[str]) -> cairo.ImageSurface:
    """Center the name beside one large value or two stacked values."""
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, WIDTH, HEIGHT)
    ctx = cairo.Context(surface)
    options = cairo.FontOptions()
    options.set_antialias(cairo.ANTIALIAS_GRAY)
    options.set_hint_style(cairo.HINT_STYLE_FULL)
    ctx.set_font_options(options)

    def typeset(text: str, size: int) -> tuple[Pango.Layout, Pango.Rectangle]:
        layout = PangoCairo.create_layout(ctx)
        font = Pango.FontDescription.from_string(FONT)
        font.set_absolute_size(size * Pango.SCALE)
        layout.set_font_description(font)
        layout.set_text(text, -1)
        return layout, layout.get_pixel_extents()[0]

    def put(
        layout: Pango.Layout, ink: Pango.Rectangle, x: int, y: int
    ) -> None:
        ctx.move_to(x - ink.x, y - ink.y - (ink.height + 1) // 2)
        PangoCairo.show_layout(ctx, layout)

    ctx.set_source_rgb(1, 1, 1)
    title, box = typeset(name, TITLE_SIZE)
    stacked = len(values) == 2
    size = STACKED_SIZE if stacked else TITLE_SIZE
    numbers = [typeset(value, size) for value in values]
    value_width = max(ink.width for _, ink in numbers)
    full_width = box.width + GAP + value_width
    available = WIDTH - 2 * PADDING
    if full_width > available:
        ctx.translate(PADDING, 0)
        ctx.scale(available / full_width, 1)
        x = 0
    else:
        x = (WIDTH - full_width) // 2
    put(title, box, x, HEIGHT // 2)
    x += box.width + GAP
    centers = (HEIGHT // 4, 3 * HEIGHT // 4) if stacked else (HEIGHT // 2,)
    for (layout, ink), middle in zip(numbers, centers):
        put(layout, ink, x + (value_width - ink.width) // 2, middle)
    return surface


def slide(
    first: cairo.ImageSurface, second: cairo.ImageSurface, dx: int
) -> cairo.ImageSurface:
    """Clip two adjacent pages to the width of the indicator."""
    result = cairo.ImageSurface(cairo.FORMAT_ARGB32, WIDTH, HEIGHT)
    ctx = cairo.Context(result)
    ctx.set_source_surface(first, dx, 0)
    ctx.paint()
    ctx.set_source_surface(second, dx + (WIDTH if dx < 0 else -WIDTH), 0)
    ctx.paint()
    return result


class PanelIcons:
    """Cache each distinct frame until the quota display changes."""

    def __init__(self) -> None:
        self.folder = TemporaryDirectory(
            prefix="ai-quota-", dir=GLib.get_user_runtime_dir()
        )
        self.icons: dict[tuple[int, int], Path] = {}
        self.pages: list[cairo.ImageSurface] = []
        self.columns: Sequence[Column] = ()
        self.generation = 0

    def update(self, columns: Sequence[Column]) -> None:
        if columns == self.columns:
            return
        self.pages = [draw_page(name, values) for name, values in columns]
        self.columns = columns
        self.generation += 1
        self.icons.clear()
        # GNOME may still be loading the previous generation asynchronously.
        for old in Path(self.folder.name).glob(f"{self.generation - 2}-*.png"):
            old.unlink(missing_ok=True)

    def image(self, index: int, dx: int = 0) -> Path:
        key = (index, dx)
        if key not in self.icons:
            path = (
                Path(self.folder.name) / f"{self.generation}-{index}-{dx}.png"
            )
            image = self.pages[index]
            if dx:
                image = slide(image, self.pages[1 - index], dx)
            image.write_to_png(str(path))
            self.icons[key] = path
        return self.icons[key]

    def description(self, index: int) -> str:
        name, values = self.columns[index]
        return name + " " + " / ".join(values)

    def close(self) -> None:
        """Remove every cached generation when the indicator exits."""
        self.folder.cleanup()
        self.icons.clear()
        self.pages.clear()
