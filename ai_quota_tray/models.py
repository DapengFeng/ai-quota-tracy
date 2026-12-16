"""Shared display values for the tray menu, panel and cached snapshots."""

import math
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

FIVE_HOURS = "5h"
WEEKLY = "Weekly"


@dataclass(frozen=True)
class Limit:
    group: str
    window: str
    percent: float | None
    reset: int | None
    amount: float | None = None

    def valid(self, now: float) -> bool:
        return self.reset is None or self.reset > now

    def value(self) -> str:
        if self.percent is not None:
            return format_percent(self.percent)
        return f"{self.amount:g}" if self.amount is not None else "—"

    def describe(self) -> str:
        label = " · ".join(filter(None, (self.group, self.window)))
        reset = (
            datetime.fromtimestamp(self.reset).strftime("Resets %m/%d %H:%M")
            if self.reset
            else ""
        )
        return "    ".join(
            filter(None, (label, f"{self.value()} remaining", reset))
        )


def format_percent(value: float) -> str:
    if 0 < value < 1:
        return "<1%"
    if 99 < value < 100:
        return ">99%"
    return f"{value:.0f}%"


def summary(rows: Iterable[Limit], now: float) -> str:
    """Show the tightest active percentage, or a single unambiguous count."""
    active = [row for row in rows if row.valid(now)]
    percentages = [row.percent for row in active if row.percent is not None]
    if percentages:
        return format_percent(min(percentages))
    return active[0].value() if len(active) == 1 else "—"


def number(value: object) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def reset_time(value: object) -> int | None:
    """Convert CLI timestamps to epoch seconds.

    A missing reset remains unknown.
    """
    if value is None or value == "" or value == 0:
        return None
    if isinstance(value, str):
        value = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        ).timestamp()
    if not number(value) or not 0 <= value <= 32503680000:
        raise ValueError("Invalid reset time")
    return int(value)


def title(value: object) -> str:
    return " ".join(str(value or "").split()).replace("_", " ")[:42]
