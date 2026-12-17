"""Minimal Unicode Win32 bindings for a notification-area application."""

import ctypes as ct
import winreg
from ctypes import wintypes as w

from .windows_icon import icon_resource

user = ct.WinDLL("user32", use_last_error=True)
kernel = ct.WinDLL("kernel32", use_last_error=True)
shell = ct.WinDLL("shell32", use_last_error=True)
gdi = ct.WinDLL("gdi32", use_last_error=True)

APP_ID = "io.local.AiQuotaTray"
WM_CLOSE, WM_TIMER, WM_TRAY = 0x10, 0x113, 0x8001
WM_CONTEXTMENU = 0x7B
WM_MOUSEMOVE = 0x200
HOVER_TIMER = 2
GWL_EXSTYLE, WS_EX_NOACTIVATE = -20, 0x08000000
WM_SETTINGCHANGE, WM_DISPLAYCHANGE, WM_DPICHANGED = 0x1A, 0x7E, 0x2E0
SM_CXSMICON = 49
NIN_SELECT, NIN_KEYSELECT = 0x400, 0x401
NIN_POPUPOPEN, NIN_POPUPCLOSE = 0x406, 0x407
NIM_ADD, NIM_MODIFY, NIM_DELETE, NIM_SETFOCUS, NIM_SETVERSION = range(5)
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_SHOWTIP = 1, 2, 4, 0x80
MF_GRAYED, MF_SEPARATOR = 1, 0x800
TPM_RETURNCMD, TPM_RIGHTBUTTON = 0x100, 2
WNDPROC = ct.WINFUNCTYPE(ct.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)


class WindowClass(ct.Structure):
    _fields_ = [
        ("style", w.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ct.c_int),
        ("cbWndExtra", ct.c_int),
        ("hInstance", w.HINSTANCE),
        ("hIcon", w.HICON),
        ("hCursor", w.HANDLE),
        ("hbrBackground", w.HBRUSH),
        ("lpszMenuName", w.LPCWSTR),
        ("lpszClassName", w.LPCWSTR),
    ]


class NotifyIconData(ct.Structure):
    _fields_ = [
        ("cbSize", w.DWORD),
        ("hWnd", w.HWND),
        ("uID", w.UINT),
        ("uFlags", w.UINT),
        ("uCallbackMessage", w.UINT),
        ("hIcon", w.HICON),
        ("szTip", w.WCHAR * 128),
        ("dwState", w.DWORD),
        ("dwStateMask", w.DWORD),
        ("szInfo", w.WCHAR * 256),
        ("uVersion", w.UINT),
        ("szInfoTitle", w.WCHAR * 64),
        ("dwInfoFlags", w.DWORD),
        ("guidItem", w.BYTE * 16),
        ("hBalloonIcon", w.HICON),
    ]


class MonitorInfo(ct.Structure):
    _fields_ = [
        ("cbSize", w.DWORD),
        ("rcMonitor", w.RECT),
        ("rcWork", w.RECT),
        ("dwFlags", w.DWORD),
    ]


class IconId(ct.Structure):
    _fields_ = [
        ("cbSize", w.DWORD),
        ("hWnd", w.HWND),
        ("uID", w.UINT),
        ("guidItem", w.BYTE * 16),
    ]


def _bind(func, result, *args):
    # Handles and message parameters are pointer-sized on 64-bit Windows.
    func.restype = result
    func.argtypes = args


_bind(kernel.CreateEventW, w.HANDLE, w.LPVOID, w.BOOL, w.BOOL, w.LPCWSTR)
_bind(kernel.SetEvent, w.BOOL, w.HANDLE)
_bind(kernel.WaitForSingleObject, w.DWORD, w.HANDLE, w.DWORD)
_bind(kernel.CloseHandle, w.BOOL, w.HANDLE)
_bind(kernel.GetModuleHandleW, w.HMODULE, w.LPCWSTR)
_bind(user.RegisterClassW, w.ATOM, ct.POINTER(WindowClass))
_bind(user.UnregisterClassW, w.BOOL, w.LPCWSTR, w.HINSTANCE)
_bind(user.RegisterWindowMessageW, w.UINT, w.LPCWSTR)
_bind(
    user.CreateWindowExW,
    w.HWND,
    w.DWORD,
    w.LPCWSTR,
    w.LPCWSTR,
    w.DWORD,
    w.INT,
    w.INT,
    w.INT,
    w.INT,
    w.HWND,
    w.HMENU,
    w.HINSTANCE,
    w.LPVOID,
)
_bind(user.DefWindowProcW, ct.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
_bind(user.DestroyWindow, w.BOOL, w.HWND)
_bind(user.SetTimer, w.WPARAM, w.HWND, w.WPARAM, w.UINT, w.LPVOID)
_bind(user.KillTimer, w.BOOL, w.HWND, w.WPARAM)
_bind(user.GetMessageW, w.BOOL, w.LPMSG, w.HWND, w.UINT, w.UINT)
_bind(user.DispatchMessageW, ct.c_ssize_t, w.LPMSG)
_bind(user.PostQuitMessage, None, w.INT)
_bind(user.PostMessageW, w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
_bind(
    user.CreateIconFromResourceEx,
    w.HICON,
    w.LPCVOID,
    w.DWORD,
    w.BOOL,
    w.DWORD,
    w.INT,
    w.INT,
    w.UINT,
)
_bind(user.DestroyIcon, w.BOOL, w.HICON)
_bind(shell.Shell_NotifyIconW, w.BOOL, w.DWORD, ct.POINTER(NotifyIconData))
_bind(shell.Shell_NotifyIconGetRect, w.LONG, ct.POINTER(IconId), w.LPRECT)
_bind(user.CreatePopupMenu, w.HMENU)
_bind(user.AppendMenuW, w.BOOL, w.HMENU, w.UINT, w.WPARAM, w.LPCWSTR)
_bind(user.GetCursorPos, w.BOOL, w.LPPOINT)
_bind(user.SetForegroundWindow, w.BOOL, w.HWND)
_bind(
    user.TrackPopupMenu,
    w.UINT,
    w.HMENU,
    w.UINT,
    w.INT,
    w.INT,
    w.INT,
    w.HWND,
    w.LPRECT,
)
_bind(user.DestroyMenu, w.BOOL, w.HMENU)
_bind(user.MessageBoxW, w.INT, w.HWND, w.LPCWSTR, w.LPCWSTR, w.UINT)
_bind(user.GetSystemMetrics, w.INT, w.INT)
_bind(user.MonitorFromPoint, w.HMONITOR, w.POINT, w.DWORD)
_bind(user.GetMonitorInfoW, w.BOOL, w.HMONITOR, ct.POINTER(MonitorInfo))
_bind(user.GetAncestor, w.HWND, w.HWND, w.UINT)
_bind(user.GetWindowLongW, w.LONG, w.HWND, w.INT)
_bind(user.SetWindowLongW, w.LONG, w.HWND, w.INT, w.LONG)
_bind(user.SetWindowRgn, w.INT, w.HWND, w.HRGN, w.BOOL)
_bind(gdi.CreateRoundRectRgn, w.HRGN, *([w.INT] * 6))
_bind(gdi.DeleteObject, w.BOOL, w.HGDIOBJ)
CHINESE = (kernel.GetUserDefaultUILanguage() & 0x3FF) == 4


def enable_dpi_awareness():
    try:
        # Per-monitor v2 needs a signed pointer-sized context, including on x64.
        if user.SetProcessDpiAwarenessContext(ct.c_void_p(-4)):
            return
    except AttributeError:
        pass
    user.SetProcessDPIAware()


def dark_taskbar() -> bool:
    key = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as settings:
            return not winreg.QueryValueEx(settings, "SystemUsesLightTheme")[0]
    except OSError:
        return True


def popup_bounds():
    """Use the taskbar's monitor even if the primary display is elsewhere."""
    point = w.POINT()
    _check(user.GetCursorPos(ct.byref(point)))
    monitor = user.MonitorFromPoint(point, 2)  # MONITOR_DEFAULTTONEAREST
    info = MonitorInfo(cbSize=ct.sizeof(MonitorInfo))
    _check(user.GetMonitorInfoW(monitor, ct.byref(info)))
    x, y = w.UINT(96), w.UINT(96)
    ct.windll.shcore.GetDpiForMonitor(
        w.HMONITOR(monitor), 0, ct.byref(x), ct.byref(y)
    )
    return point, info.rcWork, x.value / 96


def round_window(hwnd, width, height, radius):
    """Clip borderless windows even when DWM ignores corner preferences."""
    region = _check(
        gdi.CreateRoundRectRgn(
            0, 0, width + 1, height + 1, radius * 2, radius * 2
        )
    )
    # Windows takes ownership of the region only on success.
    if not user.SetWindowRgn(hwnd, region, True):
        error = ct.WinError(ct.get_last_error())
        gdi.DeleteObject(region)
        raise error


def no_activate(hwnd, enabled):
    flags = user.GetWindowLongW(hwnd, GWL_EXSTYLE)
    if enabled:
        flags |= WS_EX_NOACTIVATE
    else:
        flags &= ~WS_EX_NOACTIVATE
    user.SetWindowLongW(hwnd, GWL_EXSTYLE, flags)


def contains(rect, x, y):
    return rect.left <= x < rect.right and rect.top <= y < rect.bottom


def _check(result):
    if not result:
        raise ct.WinError(ct.get_last_error())
    return result


class TrayWindow:
    """Own a hidden top-level window so Explorer can notify us on restart."""

    dark = True
    size = 16
    _hover_pending = False
    _text_tip = False

    def _appearance(self):
        self.dark = dark_taskbar()
        self.size = user.GetSystemMetrics(SM_CXSMICON) or 16

    def run(self, tick, notify) -> int:
        # An auto-reset event also lets subsequent launches request a refresh.
        ct.set_last_error(0)
        event = _check(
            kernel.CreateEventW(None, False, False, "Local\\" + APP_ID)
        )
        try:
            if ct.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
                _check(kernel.SetEvent(event))
                return 0
            enable_dpi_awareness()
            self._appearance()
            self._event = event
            self._tick = tick
            self._notify = notify
            self._error = None
            self._restart = _check(
                user.RegisterWindowMessageW("TaskbarCreated")
            )
            instance = kernel.GetModuleHandleW(None)
            cls = WindowClass(
                lpfnWndProc=WNDPROC(self._procedure),
                hInstance=instance,
                lpszClassName=APP_ID,
            )
            _check(user.RegisterClassW(ct.byref(cls)))
            try:
                return self._loop(instance)
            finally:
                user.UnregisterClassW(APP_ID, instance)
        finally:
            kernel.CloseHandle(event)

    def _loop(self, instance):
        self.hwnd = _check(
            user.CreateWindowExW(
                0,
                APP_ID,
                "AI Quota Tray",
                0,
                0,
                0,
                0,
                0,
                None,
                None,
                instance,
                None,
            )
        )
        self._data = NotifyIconData(
            cbSize=ct.sizeof(NotifyIconData),
            hWnd=self.hwnd,
            uID=1,
            uFlags=NIF_MESSAGE | NIF_ICON | NIF_TIP,
            uCallbackMessage=WM_TRAY,
            uVersion=4,
        )
        self._displayed = None
        try:
            _check(user.SetTimer(self.hwnd, 1, 500, None))
            self._tick(False)
            msg = w.MSG()
            while result := user.GetMessageW(ct.byref(msg), None, 0, 0):
                if result == -1:
                    raise ct.WinError(ct.get_last_error())
                user.DispatchMessageW(ct.byref(msg))
            if self._error:
                raise self._error
            return int(msg.wParam)
        finally:
            shell.Shell_NotifyIconW(NIM_DELETE, ct.byref(self._data))
            user.DestroyWindow(self.hwnd)

    def _procedure(self, hwnd, message, wparam, lparam):
        try:
            if message == WM_TIMER and wparam == HOVER_TIMER:
                if not self._hover_pending:
                    return 0
                self._cancel_hover()
                point = w.POINT()
                if user.GetCursorPos(ct.byref(point)) and contains(
                    self.icon_rect(), point.x, point.y
                ):
                    self._notify(NIN_POPUPOPEN)
            elif message == WM_TIMER:
                self._tick(kernel.WaitForSingleObject(self._event, 0) == 0)
            elif message in (
                WM_SETTINGCHANGE,
                WM_DISPLAYCHANGE,
                WM_DPICHANGED,
            ):
                self._appearance()
            elif message == self._restart:
                self._cancel_hover()
                self._appearance()
                self._displayed = None
                self._notify(NIN_POPUPCLOSE)
                self._tick(False)
            elif message == WM_TRAY:
                event = lparam & 0xFFFF
                if event == WM_MOUSEMOVE:
                    # Some shell hosts send mouse moves without NIN_POPUPOPEN.
                    if not self._hover_pending and not self._text_tip:
                        self._hover_pending = bool(
                            user.SetTimer(hwnd, HOVER_TIMER, 140, None)
                        )
                elif event == NIN_KEYSELECT:
                    # Signed coordinates also work on monitors left of primary.
                    x = ct.c_short(wparam).value
                    y = ct.c_short(wparam >> 16).value
                    self._notify(event, w.POINT(x, y))
                else:
                    if event in (
                        NIN_POPUPOPEN,
                        NIN_POPUPCLOSE,
                        WM_CONTEXTMENU,
                    ):
                        self._cancel_hover()
                    if event != NIN_POPUPOPEN or not self._text_tip:
                        self._notify(event)
            elif message == WM_CLOSE:
                self._notify(WM_CLOSE)
                user.PostQuitMessage(0)
            else:
                return user.DefWindowProcW(hwnd, message, wparam, lparam)
        except BaseException as error:
            # Exceptions cannot escape a ctypes window procedure.
            self._error = error
            user.PostQuitMessage(1)
        return 0

    def _cancel_hover(self):
        if self._hover_pending:
            user.KillTimer(self.hwnd, HOVER_TIMER)
            self._hover_pending = False

    def icon_rect(self):
        key = IconId(ct.sizeof(IconId), self.hwnd, self._data.uID)
        rect = w.RECT()
        status = shell.Shell_NotifyIconGetRect(ct.byref(key), ct.byref(rect))
        return rect if status == 0 else w.RECT()

    def use_text_tip(self):
        self._text_tip = True
        self._data.uFlags |= NIF_SHOWTIP

    def display(self, column, tip):
        state = (column, tip, self.size, self.dark, self._text_tip)
        if self._displayed == state:
            return
        bits = icon_resource(column, self.size, self.dark)
        icon = _check(
            user.CreateIconFromResourceEx(
                bits, len(bits), True, 0x30000, 0, 0, 0
            )
        )
        data = self._data
        try:
            data.hIcon, data.szTip = icon, tip
            action = NIM_MODIFY if self._displayed else NIM_ADD
            if not shell.Shell_NotifyIconW(action, ct.byref(data)) or (
                action == NIM_ADD
                and not shell.Shell_NotifyIconW(NIM_SETVERSION, ct.byref(data))
            ):
                # Explorer may still be starting. Try again on the next tick.
                shell.Shell_NotifyIconW(NIM_DELETE, ct.byref(data))
                self._displayed = None
                return
            self._displayed = state
        finally:
            user.DestroyIcon(icon)
            data.hIcon = None

    def popup(self, items: list[tuple[int, str] | None], pos=None) -> int:
        menu = _check(user.CreatePopupMenu())
        try:
            for item in items:
                if item is None:
                    _check(user.AppendMenuW(menu, MF_SEPARATOR, 0, None))
                else:
                    command, label = item
                    flags = 0 if command else MF_GRAYED
                    _check(
                        user.AppendMenuW(
                            menu, flags, command, label.replace("&", "&&")
                        )
                    )
            if pos is None:
                pos = w.POINT()
                _check(user.GetCursorPos(ct.byref(pos)))
            user.SetForegroundWindow(self.hwnd)
            choice = user.TrackPopupMenu(
                menu,
                TPM_RETURNCMD | TPM_RIGHTBUTTON,
                pos.x,
                pos.y,
                0,
                self.hwnd,
                None,
            )
            user.PostMessageW(self.hwnd, 0, 0, 0)
            if not choice:
                shell.Shell_NotifyIconW(NIM_SETFOCUS, ct.byref(self._data))
            return choice
        finally:
            user.DestroyMenu(menu)
