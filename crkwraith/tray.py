"""Native Windows tray icon and global hotkeys, with no extra packages.

The tray icon is a hidden Win32 window on its own thread with a message loop.
It shows a menu (open, start or stop, pause or resume, quit), a tooltip with
the engine state and a balloon message when a run ends. The same window
registers the global hotkeys: Ctrl+Alt+S start or stop, Ctrl+Alt+P pause or
resume and Ctrl+Alt+O show the window.

Everything fails closed: when Windows refuses the icon or a hotkey, the app
keeps running without it and the App card says what is missing.
"""
from __future__ import annotations

import ctypes
import os
import sys
import threading
import time
from pathlib import Path

WM_APP = 0x8000
WM_TRAY = WM_APP + 1
WM_SYNC_HOTKEYS = WM_APP + 3
WM_HOTKEY = 0x0312
WM_TIMER = 0x0113
WM_CLOSE = 0x0010
WM_DESTROY = 0x0002
WM_NULL = 0x0000
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205
WM_CONTEXTMENU = 0x007B

NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO = 0x1, 0x2, 0x4, 0x10
NIIF_INFO = 0x1
IMAGE_ICON = 1
LR_LOADFROMFILE, LR_DEFAULTSIZE = 0x10, 0x40
IDI_APPLICATION = 32512
MF_STRING, MF_SEPARATOR, MF_GRAYED = 0x0, 0x800, 0x1
TPM_RETURNCMD, TPM_RIGHTBUTTON, TPM_NONOTIFY = 0x100, 0x2, 0x80
MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x1, 0x2, 0x4000
ERROR_CLASS_ALREADY_EXISTS = 1410
TRAY_UID = 1
TIMER_ID = 1
TIMER_MS = 2000

MENU_OPEN, MENU_TOGGLE, MENU_PAUSE, MENU_QUIT, MENU_ROUTINE, MENU_FINISH = 1, 2, 3, 4, 5, 6

HOTKEYS = (
    {"id": 1, "name": "start_stop", "label": "Ctrl+Alt+S", "vk": 0x53},
    {"id": 2, "name": "pause", "label": "Ctrl+Alt+P", "vk": 0x50},
    {"id": 3, "name": "show", "label": "Ctrl+Alt+O", "vk": 0x4F},
    {"id": 4, "name": "routine", "label": "Ctrl+Alt+R", "vk": 0x52},
    {"id": 5, "name": "finish", "label": "Ctrl+Alt+F", "vk": 0x46},
)
HOTKEY_MODS = MOD_CONTROL | MOD_ALT | MOD_NOREPEAT


def supported() -> bool:
    """True when the native tray icon and hotkeys can run (Windows only)."""
    return os.name == "nt"


def hotkey_text() -> str:
    """One line for the App card: what each global hotkey does."""
    return ("Ctrl+Alt+S start / stop · Ctrl+Alt+P pause · Ctrl+Alt+F finish · "
            "Ctrl+Alt+R run routine · Ctrl+Alt+O show window")


def menu_items(running: bool, paused: bool, finishing: bool = False) -> list[dict]:
    """Tray menu rows: id 0 is a separator, enabled False draws the row gray."""
    return [
        {"id": MENU_OPEN, "label": "open CRK Wraith", "enabled": True},
        {"id": 0, "label": "", "enabled": False},
        {"id": MENU_ROUTINE, "label": "run routine once", "enabled": not running},
        {"id": MENU_TOGGLE, "label": "stop engine" if running else "start engine", "enabled": True},
        {"id": MENU_PAUSE, "label": "resume" if paused else "pause", "enabled": bool(running)},
        {"id": MENU_FINISH, "label": "cancel finish" if finishing else "finish run", "enabled": bool(running)},
        {"id": 0, "label": "", "enabled": False},
        {"id": MENU_QUIT, "label": "quit", "enabled": True},
    ]


def next_run_text(seconds: int) -> str:
    """Short countdown for the tray tooltip: 45s, 12m, 1h, 1h 5m."""
    total = max(0, int(seconds or 0))
    if total < 60:
        return f"{total}s"
    minutes = total // 60
    if minutes < 60:
        return f"{minutes}m"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes}m" if minutes else f"{hours}h"


def tooltip_text(running: bool, paused: bool, taps: int = 0, today: int | None = None,
                 goal: int | None = None, finishing: bool = False, next_run_s: int = 0) -> str:
    """Tray tooltip: the app name, the engine state and today's taps in a few words."""
    if running and paused:
        state = "paused"
    elif running and finishing:
        state = f"finishing · {int(taps)} taps"
    elif running:
        state = f"running · {int(taps)} taps"
    elif int(next_run_s or 0) > 0:
        state = f"idle · next run in {next_run_text(next_run_s)}"
    else:
        state = "idle"
    if today is not None:
        progress = f"{int(today)}/{int(goal)}" if goal else f"{int(today)}"
        state += f" · today {progress}"
    return f"CRK Wraith — {state}"


def notify_text(event: str, reason: str, taps: int, runtime_s: float = 0.0) -> tuple[str, str]:
    """Title and body for the balloon shown when a run ends while hidden."""
    reason = (reason or "").strip()
    if event == "daily_goal":
        return "daily goal reached", reason or f"{int(taps)} taps today"
    title = "run stopped — too many failures" if event == "failure_limit" else "run finished"
    bits = [reason] if reason else []
    bits.append(f"{int(taps)} taps")
    if runtime_s:
        bits.append(f"{round(runtime_s)} s")
    return title, " · ".join(bits)


def state_icon_name(running: bool, paused: bool) -> str:
    """Tray icon file stem for the engine state: icon-paused, icon-running or icon."""
    if running and paused:
        return "icon-paused"
    if running:
        return "icon-running"
    return "icon"


def icon_path(name: str = "icon") -> Path | None:
    """The app icon shipped beside the package or inside the frozen bundle."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        root = Path(meipass)
    elif getattr(sys, "frozen", False):
        root = Path(sys.executable).resolve().parent / "_internal"
    else:
        root = Path(__file__).resolve().parent.parent
    path = root / "assets" / f"{name}.ico"
    if path.is_file():
        return path
    plain = root / "assets" / "icon.ico"
    return plain if plain.is_file() else None


if os.name == "nt":
    from ctypes import wintypes

    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

    class GUID(ctypes.Structure):
        _fields_ = [
            ("Data1", wintypes.DWORD),
            ("Data2", wintypes.WORD),
            ("Data3", wintypes.WORD),
            ("Data4", ctypes.c_ubyte * 8),
        ]

    class NOTIFYICONDATAW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("hWnd", wintypes.HWND),
            ("uID", wintypes.UINT),
            ("uFlags", wintypes.UINT),
            ("uCallbackMessage", wintypes.UINT),
            ("hIcon", wintypes.HICON),
            ("szTip", wintypes.WCHAR * 128),
            ("dwState", wintypes.DWORD),
            ("dwStateMask", wintypes.DWORD),
            ("szInfo", wintypes.WCHAR * 256),
            ("uVersion", wintypes.UINT),
            ("szInfoTitle", wintypes.WCHAR * 64),
            ("dwInfoFlags", wintypes.DWORD),
            ("guidItem", GUID),
            ("hBalloonIcon", wintypes.HICON),
        ]

    class WNDCLASSEXW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.UINT),
            ("style", wintypes.UINT),
            ("lpfnWndProc", WNDPROC),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", wintypes.HINSTANCE),
            ("hIcon", wintypes.HICON),
            ("hCursor", wintypes.HANDLE),
            ("hbrBackground", wintypes.HBRUSH),
            ("lpszMenuName", wintypes.LPCWSTR),
            ("lpszClassName", wintypes.LPCWSTR),
            ("hIconSm", wintypes.HICON),
        ]

    class POINT(ctypes.Structure):
        _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]

    class MSG(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("message", wintypes.UINT),
            ("wParam", wintypes.WPARAM),
            ("lParam", wintypes.LPARAM),
            ("time", wintypes.DWORD),
            ("pt", POINT),
        ]

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.DefWindowProcW.restype = LRESULT
    user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
    user32.RegisterClassExW.restype = wintypes.ATOM
    user32.CreateWindowExW.argtypes = [
        wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
    ]
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.DestroyWindow.argtypes = [wintypes.HWND]
    user32.GetMessageW.argtypes = [ctypes.POINTER(MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
    user32.GetMessageW.restype = ctypes.c_int
    user32.TranslateMessage.argtypes = [ctypes.POINTER(MSG)]
    user32.DispatchMessageW.argtypes = [ctypes.POINTER(MSG)]
    user32.DispatchMessageW.restype = LRESULT
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.PostQuitMessage.argtypes = [ctypes.c_int]
    user32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
    user32.RegisterWindowMessageW.restype = wintypes.UINT
    user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
                                  ctypes.c_int, ctypes.c_int, wintypes.UINT]
    user32.LoadImageW.restype = wintypes.HANDLE
    user32.LoadIconW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
    user32.LoadIconW.restype = wintypes.HICON
    user32.DestroyIcon.argtypes = [wintypes.HICON]
    user32.CreatePopupMenu.restype = wintypes.HMENU
    user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
    user32.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int,
                                      ctypes.c_int, wintypes.HWND, wintypes.LPVOID]
    user32.TrackPopupMenu.restype = ctypes.c_int
    user32.DestroyMenu.argtypes = [wintypes.HMENU]
    user32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
    user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.SetTimer.argtypes = [wintypes.HWND, ctypes.c_size_t, wintypes.UINT, wintypes.LPVOID]
    user32.KillTimer.argtypes = [wintypes.HWND, ctypes.c_size_t]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
    shell32.Shell_NotifyIconW.restype = wintypes.BOOL
    kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetModuleHandleW.restype = wintypes.HMODULE
else:  # pragma: no cover - the tray only runs on Windows
    user32 = shell32 = kernel32 = None
    NOTIFYICONDATAW = None
    WNDCLASSEXW = None
    POINT = None
    MSG = None
    WNDPROC = None


class TrayIcon:
    """Hidden Win32 window with a tray icon, a menu, a tooltip and the global hotkeys."""

    def __init__(self, title: str = "CRK Wraith", icon: str | None = None, tooltip: str | None = None) -> None:
        self.title = title
        self.icon = icon
        self.tooltip = tooltip or tooltip_text(False, False, 0)
        self.on_open = None
        self.on_toggle = None
        self.on_pause = None
        self.on_quit = None
        self.on_routine = None
        self.on_finish = None
        self.state_fn = None
        self.hotkeys_enabled = True
        self.hotkeys_failed: list[str] = []
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._hwnd = None
        self._hicon = None
        self._own_icon = False
        self._icon_name = "icon"
        self._wndproc = None
        self._taskbar_msg = 0
        self._last_tip = ""
        self._lock = threading.Lock()
        self._hotkeys_done = threading.Event()

    # -- public API ----------------------------------------------------
    def set_handlers(self, on_open=None, on_toggle=None, on_pause=None, on_quit=None, on_routine=None,
                     on_finish=None) -> None:
        self.on_open = on_open
        self.on_toggle = on_toggle
        self.on_pause = on_pause
        self.on_quit = on_quit
        self.on_routine = on_routine
        self.on_finish = on_finish

    def set_state_fn(self, fn) -> None:
        """fn() -> {"running": bool, "paused": bool, "taps": int} for the menu and tooltip."""
        self.state_fn = fn

    def apply(self, settings: dict) -> None:
        """Apply the saved app settings: the hotkeys toggle takes effect right away."""
        self.hotkeys_enabled = bool(settings.get("hotkeys", True))
        hwnd = self._hwnd
        if hwnd and supported():
            try:
                self._hotkeys_done.clear()
                user32.PostMessageW(hwnd, WM_SYNC_HOTKEYS, 0, 0)
                self._hotkeys_done.wait(0.5)
            except Exception:
                pass

    def start(self) -> bool:
        """Start the tray thread and wait until the icon is up; False when Windows refuses it."""
        if not supported():
            return False
        self._ready.clear()
        self._thread = threading.Thread(target=self._run, name="crkwraith-tray", daemon=True)
        self._thread.start()
        self._ready.wait(3.0)
        return bool(self._hwnd)

    def stop(self) -> None:
        """Close the tray window and wait for the thread to end."""
        hwnd = self._hwnd
        if hwnd and supported():
            try:
                user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
            except Exception:
                pass
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    def notify(self, title: str, body: str) -> bool:
        """Show a balloon message from the tray icon; False when the tray is not running."""
        hwnd = self._hwnd
        if not hwnd or not supported():
            return False
        try:
            with self._lock:
                nid = self._nid(hwnd, NIF_INFO)
                nid.szInfoTitle = (title or self.title)[:63]
                nid.szInfo = (body or "")[:255]
                nid.dwInfoFlags = NIIF_INFO
                return bool(shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid)))
        except Exception:
            return False

    def refresh_tooltip(self) -> None:
        """Update the tooltip text and the state icon from the engine state when they changed."""
        hwnd = self._hwnd
        if not hwnd or not supported():
            return
        state = self._state()
        self._sync_icon(state)
        today = state.get("today")
        goal = state.get("goal")
        tip = tooltip_text(bool(state.get("running")), bool(state.get("paused")), int(state.get("taps") or 0),
                           None if today is None else int(today), None if goal is None else int(goal),
                           bool(state.get("finishing")), int(state.get("next_run_s") or 0))
        if tip == self._last_tip:
            return
        self._last_tip = tip
        try:
            with self._lock:
                nid = self._nid(hwnd, NIF_TIP)
                nid.szTip = tip[:127]
                shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))
        except Exception:
            pass

    def _sync_icon(self, state: dict | None = None) -> bool:
        """Swap the tray icon for the engine state: green dot running, amber dot paused."""
        if self.icon:
            return False
        state = state if state is not None else self._state()
        name = state_icon_name(bool(state.get("running")), bool(state.get("paused")))
        if name == self._icon_name:
            return False
        hwnd = self._hwnd
        path = icon_path(name)
        if not hwnd or not path or not supported():
            return False
        try:
            handle = user32.LoadImageW(None, str(path), IMAGE_ICON, 0, 0, LR_LOADFROMFILE | LR_DEFAULTSIZE)
            if not handle:
                return False
            with self._lock:
                nid = self._nid(hwnd, NIF_ICON)
                nid.hIcon = handle
                ok = bool(shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid)))
            if not ok:
                try:
                    user32.DestroyIcon(handle)
                except Exception:
                    pass
                return False
            old = self._hicon
            was_own = self._own_icon
            self._hicon = handle
            self._icon_name = name
            self._own_icon = True
            if was_own and old and old != handle:
                try:
                    user32.DestroyIcon(old)
                except Exception:
                    pass
            return True
        except Exception:
            return False

    # -- internals -----------------------------------------------------
    def _nid(self, hwnd, flags: int):
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = hwnd
        nid.uID = TRAY_UID
        nid.uFlags = flags
        return nid

    def _state(self) -> dict:
        fn = self.state_fn
        if fn is None:
            return {}
        try:
            return fn() or {}
        except Exception:
            return {}

    def _call(self, fn) -> None:
        if fn is None:
            return
        try:
            fn()
        except Exception:
            pass

    def _load_icon(self):
        path = self.icon or icon_path()
        if path:
            handle = user32.LoadImageW(None, str(path), IMAGE_ICON, 0, 0, LR_LOADFROMFILE | LR_DEFAULTSIZE)
            if handle:
                self._own_icon = True
                return handle
        return user32.LoadIconW(None, ctypes.c_void_p(IDI_APPLICATION))

    def _add_icon(self) -> bool:
        hwnd = self._hwnd
        if not hwnd:
            return False
        try:
            with self._lock:
                nid = self._nid(hwnd, NIF_MESSAGE | NIF_ICON | NIF_TIP)
                nid.uCallbackMessage = WM_TRAY
                nid.hIcon = self._hicon
                nid.szTip = self.tooltip[:127]
                return bool(shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid)))
        except Exception:
            return False

    def _remove_icon(self) -> None:
        hwnd = self._hwnd
        if not hwnd:
            return
        try:
            with self._lock:
                nid = self._nid(hwnd, 0)
                shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
        except Exception:
            pass

    def _sync_hotkeys(self) -> None:
        hwnd = self._hwnd
        if not hwnd:
            return
        for item in HOTKEYS:
            try:
                user32.UnregisterHotKey(hwnd, item["id"])
            except Exception:
                pass
        self.hotkeys_failed = []
        if not self.hotkeys_enabled:
            self._hotkeys_done.set()
            return
        for item in HOTKEYS:
            try:
                if not user32.RegisterHotKey(hwnd, item["id"], HOTKEY_MODS, item["vk"]):
                    self.hotkeys_failed.append(item["label"])
            except Exception:
                self.hotkeys_failed.append(item["label"])
        self._hotkeys_done.set()

    def _show_menu(self, hwnd) -> None:
        state = self._state()
        items = menu_items(bool(state.get("running")), bool(state.get("paused")),
                           bool(state.get("finishing")))
        menu = user32.CreatePopupMenu()
        if not menu:
            return
        cmd = 0
        try:
            for item in items:
                if not item["label"]:
                    user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
                else:
                    flags = MF_STRING | (0 if item["enabled"] else MF_GRAYED)
                    user32.AppendMenuW(menu, flags, item["id"], item["label"])
            point = POINT()
            user32.GetCursorPos(ctypes.byref(point))
            user32.SetForegroundWindow(hwnd)
            cmd = user32.TrackPopupMenu(menu, TPM_RETURNCMD | TPM_RIGHTBUTTON | TPM_NONOTIFY,
                                        point.x, point.y, 0, hwnd, None)
            user32.PostMessageW(hwnd, WM_NULL, 0, 0)
        finally:
            user32.DestroyMenu(menu)
        if cmd == MENU_OPEN:
            self._call(self.on_open)
        elif cmd == MENU_ROUTINE:
            self._call(self.on_routine)
        elif cmd == MENU_TOGGLE:
            self._call(self.on_toggle)
        elif cmd == MENU_PAUSE:
            self._call(self.on_pause)
        elif cmd == MENU_FINISH:
            self._call(self.on_finish)
        elif cmd == MENU_QUIT:
            self._call(self.on_quit)

    def _hotkey(self, hotkey_id: int) -> None:
        for item in HOTKEYS:
            if item["id"] != hotkey_id:
                continue
            if item["name"] == "start_stop":
                self._call(self.on_toggle)
            elif item["name"] == "pause":
                self._call(self.on_pause)
            elif item["name"] == "show":
                self._call(self.on_open)
            elif item["name"] == "routine":
                self._call(self.on_routine)
            elif item["name"] == "finish":
                self._call(self.on_finish)
            return

    def _wndproc_impl(self, hwnd, msg, wparam, lparam):
        try:
            if msg == WM_TRAY:
                event = int(lparam) & 0xFFFF
                if event in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                    self._call(self.on_open)
                elif event in (WM_RBUTTONUP, WM_CONTEXTMENU):
                    self._show_menu(hwnd)
                return 0
            if msg == WM_HOTKEY:
                self._hotkey(int(wparam))
                return 0
            if msg == WM_TIMER:
                self.refresh_tooltip()
                return 0
            if msg == WM_SYNC_HOTKEYS:
                self._sync_hotkeys()
                return 0
            if self._taskbar_msg and msg == self._taskbar_msg:
                self._add_icon()
                return 0
            if msg == WM_CLOSE:
                user32.DestroyWindow(hwnd)
                return 0
            if msg == WM_DESTROY:
                self._remove_icon()
                user32.KillTimer(hwnd, TIMER_ID)
                user32.PostQuitMessage(0)
                return 0
        except Exception:
            pass
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _run(self) -> None:
        try:
            hinstance = kernel32.GetModuleHandleW(None)
            self._wndproc = WNDPROC(self._wndproc_impl)
            wc = WNDCLASSEXW()
            wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
            wc.lpfnWndProc = self._wndproc
            wc.hInstance = hinstance
            wc.lpszClassName = "CRKWraithTray"
            atom = user32.RegisterClassExW(ctypes.byref(wc))
            if not atom and ctypes.get_last_error() != ERROR_CLASS_ALREADY_EXISTS:
                return
            hwnd = user32.CreateWindowExW(0, "CRKWraithTray", self.title, 0, 0, 0, 0, 0,
                                          None, None, hinstance, None)
            if not hwnd:
                return
            self._hwnd = hwnd
            self._taskbar_msg = user32.RegisterWindowMessageW("TaskbarCreated")
            self._hicon = self._load_icon()
            self._icon_name = "icon"
            added = False
            for _ in range(4):
                if self._add_icon():
                    added = True
                    break
                time.sleep(0.25)   # the taskbar may still be starting at sign-in
            if not added:
                return
            self._sync_hotkeys()
            user32.SetTimer(hwnd, TIMER_ID, TIMER_MS, None)
            self.refresh_tooltip()
            self._ready.set()
            msg = MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        except Exception:
            pass
        finally:
            self._hwnd = None
            self._ready.set()
            if self._own_icon and self._hicon and supported():
                try:
                    user32.DestroyIcon(self._hicon)
                except Exception:
                    pass
            self._hicon = None
            self._own_icon = False
            self._icon_name = "icon"

