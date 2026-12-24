"""crk-wraith 1.100.0: window title state, tray state icons, command palette, MuMu tips, sixteen dailies."""

from __future__ import annotations

import ctypes
import os
import struct
import sys
import threading
import time
import types
from pathlib import Path
from typing import ClassVar

import pytest

from crkwraith import __version__, desktop, tray
from crkwraith.changelog import BUNDLED
from crkwraith.state import AppState

ROOT = Path(__file__).resolve().parent.parent


def _js() -> str:
    return (ROOT / "web" / "app.js").read_text(encoding="utf-8")


def _html() -> str:
    return (ROOT / "web" / "index.html").read_text(encoding="utf-8")


def _css() -> str:
    return (ROOT / "web" / "style.css").read_text(encoding="utf-8")


def _ui() -> str:
    return (ROOT / "tools" / "ui_check.py").read_text(encoding="utf-8")


# -- window title and find_window ------------------------------------------


def test_window_title_and_matches():
    assert desktop.window_title(False, False) == "CRK Wraith"
    assert desktop.window_title(True, False) == "CRK Wraith — running"
    assert desktop.window_title(True, True) == "CRK Wraith — paused"
    assert desktop.window_title(True, False, True) == "CRK Wraith — finishing"
    assert desktop.window_title(True, True, True) == "CRK Wraith — paused"
    assert desktop.window_title(False, False, title="Other") == "Other"
    assert desktop.window_matches("CRKWraithTray", "CRK Wraith") is False
    assert desktop.window_matches("CRKWraithTray", "CRK Wraith — running") is False
    assert desktop.window_matches("WindowsForms10.Window", "CRK Wraith") is True
    assert desktop.window_matches("WindowsForms10.Window", "CRK Wraith — running") is True
    assert desktop.window_matches("WindowsForms10.Window", "CRK Wraith — paused") is True
    assert desktop.window_matches("Notepad", "notes.txt") is False
    assert desktop.window_matches("Notepad", "CRK Wraith notes") is False


def test_find_window_skips_the_tray_class(monkeypatch):
    rows = [
        (101, "CRKWraithTray", "CRK Wraith"),
        (202, "WindowsForms10.Window", "CRK Wraith — running"),
        (303, "Notepad", "notes.txt"),
    ]
    monkeypatch.setattr(desktop, "_enum_windows", lambda: rows)
    assert desktop.find_window() == 202
    monkeypatch.setattr(desktop, "_enum_windows", lambda: [(101, "CRKWraithTray", "CRK Wraith")])
    assert desktop.find_window() == 0
    monkeypatch.setattr(desktop, "_enum_windows", lambda: [(404, "WindowsForms10.Window", "Other")])
    assert desktop.find_window() == 0


def test_wake_window_returns_false_without_the_window(monkeypatch):
    monkeypatch.setattr(desktop, "find_window", lambda title=desktop.APP_TITLE: 0)
    assert desktop.wake_window() is False


def test_engine_flags_and_title_loop(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        assert desktop._engine_flags(state) == (False, False, False)
        state.engine.stats.running = True
        assert desktop._engine_flags(state) == (True, False, False)
        state.engine.stats.paused = True
        assert desktop._engine_flags(state) == (True, True, False)
        state.engine.stats.paused = False
        state.engine._finish.set()
        assert desktop._engine_flags(state) == (True, False, True)
        state.engine._finish.clear()
        state.engine.stats.running = False
        calls = []
        stop = threading.Event()
        thread = threading.Thread(target=desktop._title_loop, args=(state, stop),
                                  kwargs={"hwnd_fn": lambda: 42, "set_title": lambda h, t: calls.append((h, t)),
                                          "interval": 0.01})
        thread.start()
        try:
            deadline = time.time() + 2
            while time.time() < deadline and not calls:
                time.sleep(0.01)
            state.engine.stats.running = True
            deadline = time.time() + 2
            while time.time() < deadline and len(calls) < 2:
                time.sleep(0.01)
            state.engine.stats.paused = True
            deadline = time.time() + 2
            while time.time() < deadline and len(calls) < 3:
                time.sleep(0.01)
        finally:
            stop.set()
            thread.join(timeout=2)
        assert calls[:3] == [(42, "CRK Wraith"), (42, "CRK Wraith — running"), (42, "CRK Wraith — paused")]
    finally:
        state.shutdown()


def test_title_loop_waits_for_the_window(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        calls = []
        stop = threading.Event()
        thread = threading.Thread(target=desktop._title_loop, args=(state, stop),
                                  kwargs={"hwnd_fn": lambda: 0, "set_title": lambda h, t: calls.append((h, t)),
                                          "interval": 0.01})
        thread.start()
        time.sleep(0.05)
        stop.set()
        thread.join(timeout=2)
        assert calls == []
    finally:
        state.shutdown()


@pytest.mark.skipif(os.name != "nt", reason="Windows only")
def test_find_window_skips_the_tray_window_on_windows():
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    wndproc_type = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_void_p, ctypes.c_uint,
                                      ctypes.c_size_t, ctypes.c_ssize_t)

    class WNDCLASSEXW(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("style", ctypes.c_uint), ("lpfnWndProc", wndproc_type),
                    ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int), ("hInstance", ctypes.c_void_p),
                    ("hIcon", ctypes.c_void_p), ("hCursor", ctypes.c_void_p), ("hbrBackground", ctypes.c_void_p),
                    ("lpszMenuName", ctypes.c_wchar_p), ("lpszClassName", ctypes.c_wchar_p),
                    ("hIconSm", ctypes.c_void_p)]

    user32.DefWindowProcW.restype = ctypes.c_ssize_t
    user32.DefWindowProcW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
    user32.CreateWindowExW.restype = ctypes.c_void_p
    user32.CreateWindowExW.argtypes = [ctypes.c_uint, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint,
                                       ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                       ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    user32.RegisterClassExW.argtypes = [ctypes.c_void_p]
    user32.DestroyWindow.argtypes = [ctypes.c_void_p]
    kernel32.GetModuleHandleW.restype = ctypes.c_void_p
    proc = wndproc_type(lambda hwnd, msg, wparam, lparam: user32.DefWindowProcW(hwnd, msg, wparam, lparam))
    hinst = kernel32.GetModuleHandleW(None)

    def make(cls: str, title: str):
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = proc
        wc.hInstance = hinst
        wc.lpszClassName = cls
        user32.RegisterClassExW(ctypes.byref(wc))
        return user32.CreateWindowExW(0, cls, title, 0, 0, 0, 0, 0, None, None, hinst, None)

    tray_hwnd = make("CRKWraithTray", "CRK Wraith")
    main_hwnd = make("CRKWraithMainTest", "CRK Wraith — running")
    try:
        assert tray_hwnd and main_hwnd
        assert desktop.find_window() == main_hwnd
        assert desktop.find_window() != tray_hwnd
    finally:
        user32.DestroyWindow(tray_hwnd)
        user32.DestroyWindow(main_hwnd)


# -- tray state icons ------------------------------------------------------


def test_tray_state_icon_name_and_paths():
    assert tray.state_icon_name(False, False) == "icon"
    assert tray.state_icon_name(True, False) == "icon-running"
    assert tray.state_icon_name(True, True) == "icon-paused"
    assert tray.state_icon_name(False, True) == "icon"
    plain = tray.icon_path()
    assert plain is not None and plain.name == "icon.ico"
    running = tray.icon_path("icon-running")
    paused = tray.icon_path("icon-paused")
    assert running is not None and running.name == "icon-running.ico" and running.is_file()
    assert paused is not None and paused.name == "icon-paused.ico" and paused.is_file()
    fallback = tray.icon_path("no-such-icon")
    assert fallback is not None and fallback.name == "icon.ico"


def test_tray_icon_assets_are_valid_ico():
    for name in ("icon.ico", "icon-running.ico", "icon-paused.ico"):
        data = (ROOT / "assets" / name).read_bytes()
        reserved, kind, count = struct.unpack("<HHH", data[:6])
        assert reserved == 0 and kind == 1 and count == 7, name
        sizes = []
        for i in range(count):
            entry = data[6 + i * 16: 6 + (i + 1) * 16]
            width, height = entry[0] or 256, entry[1] or 256
            sizes.append((width, height))
        assert (16, 16) in sizes and (256, 256) in sizes, name


def test_make_icon_script_draws_state_badges():
    script = (ROOT / "scripts" / "make_icon.py").read_text(encoding="utf-8")
    for hook in ("BADGES", '"running"', '"paused"', 'icon-{name}.ico', "draw_icon(size, name)"):
        assert hook in script, hook


class _FakeNid(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("hWnd", ctypes.c_void_p), ("uID", ctypes.c_uint),
                ("uFlags", ctypes.c_uint), ("hIcon", ctypes.c_void_p), ("szTip", ctypes.c_wchar * 128)]


class _FakeUser32:
    def __init__(self):
        self.loaded = []
        self.destroyed = []
        self.handle = 500

    def LoadImageW(self, inst, path, kind, w, h, flags):
        self.loaded.append(str(path))
        self.handle += 1
        return self.handle

    def DestroyIcon(self, handle):
        self.destroyed.append(handle)


class _FakeShell32:
    def __init__(self, ok=True):
        self.ok = ok
        self.calls = []

    def Shell_NotifyIconW(self, cmd, ptr):
        nid = ctypes.cast(ptr, ctypes.POINTER(_FakeNid)).contents
        self.calls.append((cmd, nid.uFlags, nid.hIcon, nid.szTip))
        return 1 if self.ok else 0


def _fake_tray_globals(monkeypatch, shell_ok=True):
    u = _FakeUser32()
    sh = _FakeShell32(ok=shell_ok)
    monkeypatch.setattr(tray, "user32", u)
    monkeypatch.setattr(tray, "shell32", sh)
    monkeypatch.setattr(tray, "NOTIFYICONDATAW", _FakeNid)
    monkeypatch.setattr(tray, "supported", lambda: True)
    return u, sh


def test_tray_sync_icon_swaps_and_destroys(monkeypatch):
    u, sh = _fake_tray_globals(monkeypatch)
    icon = tray.TrayIcon()
    icon._hwnd = 77
    icon._hicon = 111
    icon._own_icon = True
    icon._icon_name = "icon"
    assert icon._sync_icon({"running": False}) is False
    assert u.loaded == [] and sh.calls == []
    assert icon._sync_icon({"running": True}) is True
    assert u.loaded[-1].endswith("icon-running.ico")
    assert sh.calls[-1][0] == tray.NIM_MODIFY and sh.calls[-1][1] == tray.NIF_ICON
    assert icon._hicon == 501 and icon._icon_name == "icon-running"
    assert u.destroyed == [111]
    assert icon._sync_icon({"running": True}) is False
    assert len(u.loaded) == 1
    assert icon._sync_icon({"running": True, "paused": True}) is True
    assert u.loaded[-1].endswith("icon-paused.ico")
    assert icon._icon_name == "icon-paused" and u.destroyed[-1] == 501
    assert icon._sync_icon({"running": False}) is True
    assert u.loaded[-1].endswith("icon.ico") and icon._icon_name == "icon"
    custom = tray.TrayIcon(icon="C:/custom.ico")
    custom._hwnd = 77
    assert custom._sync_icon({"running": True}) is False


def test_tray_sync_icon_keeps_the_old_icon_on_failure(monkeypatch):
    u, sh = _fake_tray_globals(monkeypatch, shell_ok=False)
    icon = tray.TrayIcon()
    icon._hwnd = 77
    icon._hicon = 111
    icon._own_icon = True
    icon._icon_name = "icon"
    assert icon._sync_icon({"running": True}) is False
    assert icon._icon_name == "icon" and icon._hicon == 111
    assert u.destroyed == [501]


def test_tray_refresh_tooltip_syncs_the_icon(monkeypatch):
    u, sh = _fake_tray_globals(monkeypatch)
    icon = tray.TrayIcon()
    icon._hwnd = 77
    icon._hicon = 111
    icon._own_icon = True
    icon.state_fn = lambda: {"running": True, "paused": False, "taps": 5}
    icon.refresh_tooltip()
    assert icon._icon_name == "icon-running"
    assert any(c[1] & tray.NIF_TIP for c in sh.calls) and any(c[1] & tray.NIF_ICON for c in sh.calls)
    icon.refresh_tooltip()
    assert len(u.loaded) == 1


# -- desktop wiring --------------------------------------------------------


class _FakeEvent:
    def __init__(self):
        self.handlers = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self


class _FakeEvents:
    def __init__(self):
        for name in ("resized", "moved", "closed", "maximized", "restored", "closing", "shown"):
            setattr(self, name, _FakeEvent())


class _FakeWindow:
    def __init__(self):
        self.width = 1300
        self.height = 750
        self.x = 30
        self.y = 40
        self.events = _FakeEvents()
        self.destroyed = False
        self.minimized = False
        self.on_top = False

    def show(self):
        pass

    def hide(self):
        pass

    def restore(self):
        pass

    def destroy(self):
        self.destroyed = True


class _FakeTray:
    instances: ClassVar[list] = []

    def __init__(self, title="CRK Wraith", icon=None, tooltip=None):
        self.title = title
        self.tooltip = tooltip
        self.handlers = {}
        self.state_fn = None
        self.hotkeys_enabled = True
        self.hotkeys_failed = []
        self.started = False
        self.stopped = False
        _FakeTray.instances.append(self)

    def set_handlers(self, **kwargs):
        self.handlers = kwargs

    def set_state_fn(self, fn):
        self.state_fn = fn

    def apply(self, settings):
        pass

    def start(self):
        self.started = True
        return True

    def stop(self):
        self.stopped = True

    def notify(self, title, body):
        return True


class _FakeBar:
    def __init__(self):
        self.calls = []
        self.closed = False

    def apply(self, hwnd, spec):
        self.calls.append((hwnd, spec))
        return True

    def close(self):
        self.closed = True


class _FakeServer:
    url = "http://127.0.0.1:1/"

    def __init__(self, app):
        pass

    def start(self):
        return True

    def stop(self):
        pass


def test_desktop_wires_the_title_thread(monkeypatch, tmp_path):
    _FakeTray.instances.clear()
    window = _FakeWindow()
    calls = []

    def fake_title_loop(state, stop_event, title=desktop.APP_TITLE):
        calls.append((title, stop_event))
        stop_event.wait(5.0)

    monkeypatch.setattr(desktop, "_title_loop", fake_title_loop)
    monkeypatch.setitem(sys.modules, "webview", types.SimpleNamespace(
        create_window=lambda *a, **k: window, start=lambda *a, **k: None))
    monkeypatch.setattr(desktop, "LocalServer", _FakeServer)
    state = AppState(tmp_path)
    try:
        code = desktop.run_desktop(state, tray_factory=_FakeTray, taskbar_factory=_FakeBar)
        assert code == 0
        if os.name == "nt":
            assert len(calls) == 1 and calls[0][0] == desktop.APP_TITLE and calls[0][1].is_set()
        else:
            assert calls == []
    finally:
        state.shutdown()


# -- web UI hooks ----------------------------------------------------------


def test_ui_hooks_for_round_1100():
    html = _html()
    for hook in ('id="palette"', 'id="paletteInput"', 'id="paletteList"', 'id="mumuTips"',
                 'id="appTrayHint"', 'id="dailyPill">0/18<', "MuMu tips for low CPU",
                 "green dot running", "amber dot paused"):
        assert hook in html, hook
    js = _js()
    for hook in (
        "function paletteCommands()",
        "function renderPalette(query)",
        "function openPalette()",
        "function closePalette()",
        "function runPalette(index)",
        "String(ev.key).toLowerCase() === 'k'",
        "['ctrl + k', 'open the command palette']",
        "['wafflephone', 'wafflephone daily gifts']",
        "['workshop', 'gift workshop crafts']",
        "palette-row",
        "no command matches",
        "open the command palette",
    ):
        assert hook in js, hook
    assert chr(0) not in js
    css = _css()
    for hook in (".palette {", ".palette-box {", ".palette-row", ".palette-hint", ".mumu-tips {",
                 ".mumu-tips-list {", "@keyframes palette-in"):
        assert hook in css, hook


def test_daily_checklist_has_sixteen_items_with_wafflephone_and_workshop():
    js = _js()
    start = js.index("const DAILY_ITEMS = [")
    end = js.index("];", start)
    block = js[start:end]
    items = [line.strip() for line in block.splitlines() if line.strip().startswith("['")]
    assert len(items) == 18, items
    order = [item.split("'")[1] for item in items]
    assert order == ["login", "energy", "quests", "pass", "shop", "gifts", "wafflephone", "workshop", "guild", "arena",
                     "battle", "alliance", "event", "fountain", "balloon", "bounties", "super", "wishes"]
    assert "['wafflephone', 'wafflephone daily gifts']," in block
    assert "['workshop', 'gift workshop crafts']," in block


def test_ui_check_covers_round_1100():
    ui = _ui()
    for hook in (
        "ctrl + k opens the command palette with every command",
        "the command palette filters commands as you type",
        "enter runs the command and closes the palette",
        "esc closes the command palette",
        "device card lists MuMu low CPU tips",
        "app card explains the tray icon dots",
        '"ctrl + enter", "ctrl + s", "ctrl + k", "r", "p", "f", "s", "u", "/", "?", "esc"',
        "all eighteen ticked",
        "0/18",
        "2 of 18 done · 16 left",
        "wafflephone daily gifts",
        "gift workshop crafts",
    ):
        assert hook in ui, hook


def test_render_script_has_palette_and_tips():
    script = (ROOT / "tools" / "render_dashboard.py").read_text(encoding="utf-8")
    for hook in ("palette-{tag}.png", "#mumuTips summary", "Control+k", ", palette"):
        assert hook in script, hook


def test_research_note_and_docs_for_1_100_0():
    assert __version__ == "1.109.0"
    assert 'version = "1.109.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.100.0" in changelog and "Command palette" in changelog
    assert "Tray icon" in changelog and "Window title" in changelog
    assert BUNDLED[0]["version"] == "1.109.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.109.0", "1.108.0", "1.107.0", "1.106.0"]
    assert len(BUNDLED) == 12
    assert not any(e["version"] == "1.94.0" for e in BUNDLED)
    assert any(e["version"] == "1.74.0" for e in BUNDLED)
    note = ROOT / "docs" / "research" / "round-1.100.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for source in ("mumuplayer.com", "learn.microsoft.com", "cookierun.wiki", "pywebview"):
        assert source in text, source
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "CRK-Wraith-Setup-1.109.0.exe" in readme
    assert "What 1.100.0 changes" in readme
    assert "docs/research/round-1.100.0.md" in readme
    assert "1.109.0" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "1.109.0" in agents
