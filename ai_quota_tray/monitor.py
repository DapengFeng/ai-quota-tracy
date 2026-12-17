"""Background quota queries shared by the GTK and Windows event loops."""

import os
import threading
import time
from queue import Empty, SimpleQueue

from . import cache, providers
from .models import Limit
from .presentation import SERVICES, Snapshot, build_view

REFRESH_SECONDS = 60
MIN_REFRESH_SECONDS = 10


class QuotaMonitor:
    def __init__(self):
        self.status: dict[str, Snapshot] = {
            service.name: cache.read(service.name) for service in SERVICES
        }
        self.errors: dict[str, str] = {}
        self.pending: set[str] = set()
        self.started = float("-inf")
        self.wall_start = 0.0
        self._results: SimpleQueue[tuple[str, list[Limit], str]] = (
            SimpleQueue()
        )

    def refresh(self, *, throttled: bool = False):
        now = time.monotonic()
        if self.pending or (
            throttled and now - self.started < MIN_REFRESH_SECONDS
        ):
            return
        self.started = now
        self.wall_start = time.time()
        self.pending = set(self.status)
        for name in self.status:
            # Let bounded Windows workers close their CLI process trees even
            # when the user quits while a refresh is still in flight.
            threading.Thread(
                target=self._query, args=(name,), daemon=os.name != "nt"
            ).start()

    def _query(self, name: str):
        rows: list[Limit] = []
        error = "Quota query failed"
        try:
            rows, error = providers.fetch(name)
            if rows:
                cache.save(name, rows)
        finally:
            self._results.put((name, rows, error))

    def tick(self):
        """Only the UI thread applies results and schedules new queries."""
        now = time.time()
        while True:
            try:
                name, rows, error = self._results.get_nowait()
            except Empty:
                break
            self.pending.discard(name)
            self.errors[name] = error
            if rows:
                self.status[name] = rows, now

        since = time.monotonic() - self.started
        expired = any(
            row.reset and self.wall_start < row.reset <= now
            for rows, _ in self.status.values()
            for row in rows
        )
        if since >= REFRESH_SECONDS or (
            expired and since >= MIN_REFRESH_SECONDS
        ):
            self.refresh()

    def view(self):
        return build_view(self.status, time.time())
