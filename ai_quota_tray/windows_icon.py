"""Transparent Windows tray icons at the taskbar's native pixel size."""

import ctypes as ct
import math
import struct
import sys
from contextlib import ExitStack
from functools import lru_cache

from .presentation import Column

if sys.platform == "win32":
    gdi = ct.WinDLL("gdi32", use_last_error=True)
    gdi.CreateCompatibleDC.restype = ct.c_void_p
    gdi.CreateDIBSection.restype = ct.c_void_p
    gdi.CreateFontW.restype = ct.c_void_p
    gdi.SelectObject.restype = ct.c_void_p


def _quota(values: tuple[str, ...]) -> tuple[str, float]:
    """Select the lowest percentage, preserving its display precision."""
    percentages = []
    for value in values:
        if value.endswith("%"):
            text = value[:-1]
            if text in ("<1", ">99"):
                percentages.append((0.5 if text == "<1" else 99.5, text))
            elif text.isdecimal() and len(text) <= 3 and int(text) <= 100:
                percentages.append((int(text), text))
    if percentages:
        percent, text = min(percentages)
        return text, percent / 100
    counts = [
        v for v in values if v.strip() and v != "—" and not v.endswith("%")
    ]
    text = counts[0] if len(counts) == 1 else "—"
    return ("…" if len(text) > 3 else text), 0


def _handle(value) -> ct.c_void_p:
    if not value:
        raise ct.WinError(ct.get_last_error())
    return ct.c_void_p(value)


def _mask(text: str, em: int) -> list[bytes]:
    """Render a large white-on-black glyph mask without ClearType fringes."""
    width, height = 3 * em, 2 * em
    header = struct.pack("<IiiHH24x", 40, width, -height, 1, 32)
    bits = ct.c_void_p()
    with ExitStack() as stack:
        dc = _handle(gdi.CreateCompatibleDC(None))
        stack.callback(gdi.DeleteDC, dc)
        bitmap = _handle(
            gdi.CreateDIBSection(dc, header, 0, ct.byref(bits), None, 0)
        )
        stack.callback(gdi.DeleteObject, bitmap)
        old = _handle(gdi.SelectObject(dc, bitmap))
        stack.callback(gdi.SelectObject, dc, old)
        font = _handle(
            gdi.CreateFontW(
                -em, 0, 0, 0, 700, 0, 0, 0, 1, 0, 0, 4, 0, "Segoe UI"
            )
        )
        stack.callback(gdi.DeleteObject, font)
        old = _handle(gdi.SelectObject(dc, font))
        stack.callback(gdi.SelectObject, dc, old)
        ct.memset(bits, 0, width * height * 4)
        gdi.SetBkColor(dc, 0)
        gdi.SetTextColor(dc, 0xFFFFFF)
        if not gdi.TextOutW(dc, 0, 0, text, len(text)):
            raise ct.WinError(ct.get_last_error())
        gdi.GdiFlush()
        alpha = ct.string_at(bits, width * height * 4)[::4]

    # Crop to ink so a lone digit, dash or ellipsis stays visually centered.
    rows = [alpha[i : i + width] for i in range(0, len(alpha), width)]
    ink = [i for i, row in enumerate(rows) if any(row)]
    rows = rows[ink[0] : ink[-1] + 1]
    left = width - max(len(row.lstrip(b"\0")) for row in rows)
    right = max(len(row.rstrip(b"\0")) for row in rows)
    return [row[left:right] for row in rows]


def _digits(
    pixels: list[int], size: int, top: int, text: str, color: int
) -> None:
    """Area-average the oversampled glyphs into the space above the bar."""
    em = max(64, size * 2)
    mask = _mask(text, em)
    w, h = len(mask[0]), len(mask)
    scale = size * 0.625 / max(h, em * 0.7)
    width = min(size - 2, max(1, round(w * scale)))
    height = max(1, round(min(h * scale, 1.3 * width * h / w)))
    x0, y0 = (size - width) // 2, (top - height) // 2
    for y in range(height):
        rows = mask[round(y * h / height) : round((y + 1) * h / height)]
        for x in range(width):
            lo, hi = round(x * w / width), round((x + 1) * w / width)
            total = sum(sum(row[lo:hi]) for row in rows)
            alpha = round(total / ((hi - lo) * len(rows)))
            if alpha:
                pixels[(size - 1 - y0 - y) * size + x0 + x] = (
                    alpha << 24 | color
                )


@lru_cache(maxsize=64)
def icon_resource(column: Column, size: int = 16, dark: bool = True) -> bytes:
    """Encode an RT_ICON with straight-alpha BGRA and a DWORD-aligned mask."""
    name, values = column
    text, fraction = _quota(values)
    if name == "Codex":
        accent = 0x70A8FF if dark else 0x2264D1
    else:
        accent = 0x48D6AD if dark else 0x007D60
    pixels = [0] * (size * size)
    margin = max(1, round(size / 16))
    width, height = size - 2 * margin, (size + 4) // 8
    top = size - margin - height
    _digits(pixels, size, top, text, 0xF7FAFF if dark else 0x152130)

    # The tinted track identifies the service even with zero or no quota.
    radius = height / 2
    length = width * fraction
    for y in range(height):
        inset = radius - math.sqrt(radius**2 - (y + 0.5 - radius) ** 2)
        # Compress the rounded ends together for a very small quota.
        end = length - inset
        if length < height:
            end = inset + length * (1 - 2 * inset / height)
        for x in range(width):
            start = max(x, inset)
            track = max(0, min(x + 1, width - inset) - start)
            fill = max(0, min(x + 1, end) - start)
            alpha = round(112 * track + 143 * fill)
            if alpha:
                index = (y + margin) * size + margin + x
                pixels[index] = alpha << 24 | accent

    stride = (size + 31) // 32 * 4
    mask = bytearray(stride * size)
    for i, pixel in enumerate(pixels):
        if not pixel:
            y, x = divmod(i, size)
            mask[y * stride + x // 8] |= 0x80 >> (x % 8)
    header = struct.pack("<IIIHH24x", 40, size, size * 2, 1, 32)
    return header + struct.pack(f"<{len(pixels)}I", *pixels) + mask


def tooltip(
    columns: list[Column], index: int, *, chinese: bool = False
) -> str:
    """Lead with the current service so the color is never the only cue."""
    lines = ["剩余额度" if chinese else "AI Quota Tray"]
    quick, weekly = ("5 小时", "每周") if chinese else ("5h", "Weekly")
    for name, values in columns[index:] + columns[:index]:
        if len(values) == 2:
            detail = f"{quick} {values[0]}  ·  {weekly} {values[1]}"
        else:
            detail = values[0]
        lines.append(f"{name}    {detail}")
    return "\n".join(lines)[:127]
