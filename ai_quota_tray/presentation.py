"""Format a snapshot for both the scrolling panel and its detail menu."""

from dataclasses import dataclass

from . import cache
from .models import FIVE_HOURS, WEEKLY, Limit, summary


@dataclass(frozen=True)
class Service:
    name: str
    label: str
    desktop_file: str


SERVICES = (
    Service("Codex", "Codex", "chatgpt.desktop"),
    Service("Antigravity", "AGY", "antigravity.desktop"),
)

Snapshot = tuple[list[Limit], float]
Column = tuple[str, tuple[str, ...]]
Group = tuple[Service, tuple[str, ...]]
WINDOW_ORDER = {FIVE_HOURS: 0, WEEKLY: 1}


def panel_values(rows: list[Limit], now: float) -> tuple[str, ...]:
    """Show the five-hour quota above the weekly quota when available."""
    quick = [
        row for row in rows if row.window == FIVE_HOURS and row.valid(now)
    ]
    if not quick:
        return (summary(rows, now),)
    weekly = [row for row in rows if row.window == WEEKLY]
    return summary(quick, now), summary(weekly, now)


def active_limits(snapshot: Snapshot, now: float) -> list[Limit]:
    rows, timestamp = snapshot
    return sorted(
        cache.available(rows, timestamp, now),
        key=lambda row: WINDOW_ORDER.get(row.window, 2),
    )


def build_view(
    status: dict[str, Snapshot], now: float
) -> tuple[list[Column], list[Group]]:
    columns, groups = [], []
    for service in SERVICES:
        current = active_limits(status[service.name], now)
        columns.append((service.label, panel_values(current, now)))
        groups.append(
            (service, tuple(row.describe() for row in current) or ("—",))
        )
    return columns, groups
