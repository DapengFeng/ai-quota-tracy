"""A mouse-accessible quota flyout for the Windows notification area."""

import time
import tkinter as tk
from datetime import datetime
from tkinter import font

from . import win32
from .presentation import SERVICES, active_limits
from .windows import QUIT

WIDTH = 328
PAD = 20
RIGHT = WIDTH - PAD
CORNER_RADIUS = 14
LEAVE_DELAY = 0.30
PERIODS = {
    "5h": "5 小时",
    "Weekly": "每周",
    "Daily": "每日",
    "Monthly": "每月",
    "Current quota": "当前额度",
}
ERRORS = {
    "CLI not found": "未找到命令行客户端",
    "No quota available": "暂无可用额度",
    "Waiting for quota reset": "等待额度重置",
    "Quota query timed out": "查询超时，请稍后重试",
}


def sections(monitor):
    now = time.time()
    for service in SERVICES:
        name = service.name
        snapshot = monitor.status[name]
        yield (
            name,
            tuple(active_limits(snapshot, now)),
            snapshot[1],
            monitor.errors.get(name),
        )


def describe(row, chinese):
    period = PERIODS.get(row.window, row.window) if chinese else row.window
    label = " · ".join(filter(None, (row.group, period)))
    reset = ""
    if row.reset:
        stamp = datetime.fromtimestamp(row.reset).strftime("%m/%d %H:%M")
        reset = stamp + " 重置" if chinese else "Resets " + stamp
    return label, reset


class Panel:
    """Draw in logical pixels and keep the panel anchored as results arrive."""

    def __init__(self, monitor, dark):
        self.monitor = monitor
        self.zh = win32.CHINESE
        self.point, self.work, self.scale = win32.popup_bounds()
        if dark:
            self.bg, self.fg, self.muted = "#202227", "#F6F7FA", "#B0B5BF"
            self.rule, self.track, self.hover = "#37393F", "#3E434C", "#30333A"
            self.colors = ("#70A8FF", "#48D6AD")
        else:
            self.bg, self.fg, self.muted = "#FCFCFD", "#191D26", "#5E6673"
            self.rule, self.track, self.hover = "#DFE2E8", "#E2E6ED", "#EEF1F6"
            self.colors = ("#2264D1", "#007D60")
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.configure(bg=self.rule)
        self.canvas = tk.Canvas(self.root, bg=self.bg, highlightthickness=0)
        self.canvas.pack(padx=1, pady=1, fill="both", expand=True)
        self.fonts = {}
        self.last = None
        self.choice = 0
        self._shape = None
        self._anchor = None
        self._outside_since = None
        self._watch = None

    def px(self, value):
        return round(value * self.scale)

    def text(
        self,
        x,
        y,
        text,
        size=12,
        color=None,
        *,
        right=False,
        face="Segoe UI",
        limit=None,
    ):
        if self.zh and any("\u4e00" <= c <= "\u9fff" for c in text):
            face = "Microsoft YaHei UI"
        key = face, size
        if key not in self.fonts:
            self.fonts[key] = font.Font(
                root=self.root, family=face, size=-self.px(size)
            )
        f = self.fonts[key]
        if limit and f.measure(text) > self.px(limit):
            while text and f.measure(text + "…") > self.px(limit):
                text = text[:-1]
            text += "…"
        self.canvas.create_text(
            self.px(x),
            self.px(y),
            text=text,
            font=f,
            fill=color or self.fg,
            anchor="e" if right else "w",
        )
        return f.measure(text) / self.scale

    def rule_at(self, y):
        self.canvas.create_line(
            0, self.px(y), self.px(WIDTH), self.px(y), fill=self.rule
        )

    def bar(self, y, percent, color):
        if percent is None:
            return
        start, end = self.px(PAD + 2), self.px(RIGHT - 2)
        for value, fill in ((100, self.track), (percent, color)):
            if value > 0:
                self.canvas.create_line(
                    start,
                    self.px(y),
                    start + max(1, round((end - start) * value / 100)),
                    self.px(y),
                    width=self.px(4),
                    fill=fill,
                    capstyle="round",
                )

    def button(self, start, end, y, action, draw):
        c = self.canvas
        tag = f"action-{action}"
        bg = c.create_rectangle(
            self.px(start),
            self.px(y - 16),
            self.px(end),
            self.px(y + 16),
            fill=self.bg,
            outline="",
        )
        draw()
        for item in c.find_all():
            if item >= bg:
                c.addtag_withtag(tag, item)

        def hover(on):
            c.itemconfigure(bg, fill=self.hover if on else self.bg)
            c.configure(cursor="hand2" if on else "")

        c.tag_bind(tag, "<Enter>", lambda _: hover(True))
        c.tag_bind(tag, "<Leave>", lambda _: hover(False))
        c.tag_bind(tag, "<ButtonRelease-1>", lambda _: self.select(action))

    def service(self, index, section, top):
        name, rows, _, error = section
        color = self.colors[index]
        y = top + 26

        def title():
            self.text(PAD, y - 1, "●", 11, color, face="Segoe UI Symbol")
            self.text(PAD + 17, y, name, 16, face="Segoe UI Semibold")

        self.button(PAD - 7, PAD + 120, y, index + 1, title)
        if len(rows) == 1:
            row = rows[0]
            self.text(
                RIGHT,
                y,
                row.value(),
                21,
                right=True,
                face="Segoe UI Semibold",
                limit=128,
            )
            if row.percent is not None:
                self.bar(y + 22, row.percent, color)
                y += 14
            label, reset = describe(row, self.zh)
            y += 25
            used = self.text(RIGHT, y, reset, 12, self.muted, right=True)
            self.text(
                PAD, y, label, 12, self.muted, limit=RIGHT - PAD - used - 8
            )
        else:
            for row in rows:
                y += 29
                label, reset = describe(row, self.zh)
                used = self.text(
                    RIGHT,
                    y,
                    row.value(),
                    16,
                    right=True,
                    face="Segoe UI Semibold",
                    limit=94,
                )
                edge = RIGHT - max(62, used + 12)
                available = edge - PAD
                if reset:
                    available -= (
                        self.text(edge, y, reset, 12, self.muted, right=True)
                        + 10
                    )
                self.text(PAD, y, label, 13, limit=available)
                if row.percent is not None:
                    y += 17
                    self.bar(y, row.percent, color)
        if error or not rows:
            if error:
                msg = (
                    ERRORS.get(error, "查询失败，请检查登录和网络")
                    if self.zh
                    else error
                )
            elif name in self.monitor.pending:
                msg = "正在查询…" if self.zh else "Refreshing…"
            else:
                msg = "暂无可用额度" if self.zh else "No quota available"
            y += 25
            self.text(PAD, y, msg, 12, self.muted, limit=RIGHT - PAD)
        return y + 19

    def draw(self):
        groups = tuple(sections(self.monitor))
        busy = bool(self.monitor.pending)
        if self.last == (groups, busy):
            return
        self.last = groups, busy
        self.canvas.delete("all")
        self.canvas.configure(cursor="")
        self.text(
            PAD,
            23,
            "剩余额度" if self.zh else "Quota remaining",
            14,
            face="Segoe UI Semibold",
        )
        stamp = max((stamp for _, rows, stamp, _ in groups if rows), default=0)
        if busy:
            status = "正在更新…" if self.zh else "Refreshing…"
        elif stamp:
            when = datetime.fromtimestamp(stamp).strftime("%H:%M")
            status = when + " 更新" if self.zh else "Updated " + when
        else:
            status = ""
        self.text(RIGHT, 23, status, 12, self.muted, right=True)
        y = 46
        for index, section in enumerate(groups):
            self.rule_at(y)
            y = self.service(index, section, y)
        self.rule_at(y)
        y += 24

        def footer(x, action, icon, name, width):
            def draw():
                self.text(x, y, icon, 14, self.muted, face="Segoe MDL2 Assets")
                self.text(x + 22, y, name, 13)

            self.button(x - 8, x + width + 8, y, action, draw)

        footer(
            PAD,
            "refresh",
            "\ue72c",
            "刷新" if self.zh else "Refresh",
            50 if self.zh else 68,
        )
        footer(RIGHT - 50, QUIT, "\ue7e8", "退出" if self.zh else "Quit", 50)
        self.place(y + 24)

    def place(self, logical_height):
        work, point, pad = self.work, self.point, self.px(8)
        width = self.px(WIDTH) + 2
        total = self.px(logical_height)
        height = min(total + 2, work.bottom - work.top - 2 * pad)
        self.canvas.configure(scrollregion=(0, 0, width - 2, total))
        x = min(point.x - width // 2, work.right - width - pad)
        y = (
            point.y - height - pad
            if point.y - height - pad >= work.top
            else point.y + pad
        )
        x = max(work.left + pad, x)
        y = max(work.top + pad, min(work.bottom - height - pad, y))
        self.root.geometry(f"{width}x{height}+{x}+{y}")

    def _round(self, event):
        if event.widget is not self.root or min(event.width, event.height) < 4:
            return
        hwnd = win32.user.GetAncestor(self.root.winfo_id(), 2)
        shape = hwnd, event.width, event.height
        if not hwnd or shape == self._shape:
            return
        # SetWindowRgn can trigger another Configure synchronously.
        self._shape = shape
        radius = self.px(CORNER_RADIUS)
        win32.round_window(*shape, radius)
        win32.round_window(
            self.canvas.winfo_id(),
            event.width - 2,
            event.height - 2,
            radius - 1,
        )

    def _watch_pointer(self):
        """Crossing the gap between tray and panel shouldn't dismiss it."""
        self._watch = None
        if self._anchor is None:
            return
        x, y = self.root.winfo_pointerxy()
        inside = (
            0 <= x - self.root.winfo_rootx() < self.root.winfo_width()
            and 0 <= y - self.root.winfo_rooty() < self.root.winfo_height()
        )
        now = time.monotonic()
        if inside or win32.contains(self._anchor, x, y):
            self._outside_since = None
        elif self._outside_since is None:
            self._outside_since = now
        elif now - self._outside_since >= LEAVE_DELAY:
            self.select(0)
            return
        self._watch = self.root.after(60, self._watch_pointer)

    def activate(self):
        """Right-click pins the current preview until focus leaves it."""
        self._anchor = None
        hwnd = win32.user.GetAncestor(self.root.winfo_id(), 2)
        win32.no_activate(hwnd, False)
        win32.user.SetForegroundWindow(hwnd)
        self.root.focus_force()

    def select(self, action):
        if action == "refresh":
            self.monitor.refresh()
            self.draw()
        else:
            self.choice = action
            self.root.quit()

    def poll(self):
        self.monitor.tick()
        self.draw()
        self.timer = self.root.after(500, self.poll)

    def show(self, anchor=None):
        root = self.root
        self.timer = None
        try:
            self._anchor = anchor
            root.bind("<Configure>", self._round)
            self.poll()
            root.bind("<Escape>", lambda _: self.select(0))
            root.bind(
                "<FocusOut>",
                lambda _: self.select(0) if self._anchor is None else None,
            )
            root.bind("<Button-3>", lambda _: self.select(0))
            root.bind(
                "<MouseWheel>",
                lambda e: self.canvas.yview_scroll(
                    -1 if e.delta > 0 else 1, "units"
                ),
            )
            root.update_idletasks()
            if anchor is not None:
                if not win32.contains(anchor, self.point.x, self.point.y):
                    # Explorer may not expose an overflow icon's rectangle.
                    x, y, pad = self.point.x, self.point.y, self.px(12)
                    self._anchor = win32.w.RECT(
                        x - pad, y - pad, x + pad, y + pad
                    )
                hwnd = win32.user.GetAncestor(root.winfo_id(), 2)
                win32.no_activate(hwnd, True)
            root.deiconify()
            if anchor is None:
                self.activate()
            else:
                self._watch = root.after(60, self._watch_pointer)
            root.mainloop()
            return self.choice
        finally:
            if self._watch:
                root.after_cancel(self._watch)
            if self.timer:
                root.after_cancel(self.timer)
            root.destroy()
