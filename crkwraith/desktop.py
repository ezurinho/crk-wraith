"""Native desktop window for CRK Wraith.

The app is the same HTML the browser mode serves, but it runs inside a native
WebView2 window owned by this process. No browser opens, no tab is created and
no fixed port is published: the API listens on an ephemeral 127.0.0.1 port for
the lifetime of the window only.

``python -m crkwraith`` opens this window by default when pywebview is
installed; ``--web`` serves the browser dashboard instead. The packaged
``CRK Wraith.exe`` always uses it. User data (config, templates, reports) lives
in ``%LOCALAPPDATA%\\crk-wraith`` on a frozen install, outside the program
folder, so an update never touches it.

One window per PC: a second launch wakes the open window and exits. The window
size and position are saved in ``config/window.json`` and restored next time.
"""
from __future__ import annotations

import os
import shutil
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

from . import app_settings, taskbar, tray
from .app_settings import load_app_settings
from .single_instance import SingleInstance
from .window_state import DEFAULTS as WINDOW_DEFAULTS
from .window_state import load_window_state, save_window_state

APP_TITLE = "CRK Wraith"
TRAY_CLASS = "CRKWraithTray"
WINDOW_SIZE = (1360, 860)
MIN_SIZE = (960, 640)
BG = "#0b0e13"
FALLBACK_SCREEN = (1920, 1080)


def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def bundle_root() -> Path:
    """Folder holding the read-only files shipped with the app."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    if frozen():
        return Path(sys.executable).resolve().parent / "_internal"
    return Path(__file__).resolve().parent.parent


def data_home() -> Path:
    """Writable home: %LOCALAPPDATA%\\crk-wraith when packaged, repo root from source."""
    if not frozen():
        return Path(__file__).resolve().parent.parent
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(local) / "crk-wraith"


def seed_home(home: Path) -> list[str]:
    """Copy bundled default config and presets into a fresh user home.

    Only missing folders are filled: an existing user file is never overwritten,
    so an update keeps settings, templates and reports.
    """
    copied: list[str] = []
    src = bundle_root()
    for name in ("config", "presets"):
        source = src / name
        target = home / name
        if not source.is_dir():
            continue
        target.mkdir(parents=True, exist_ok=True)
        for item in source.rglob("*"):
            if not item.is_file() or item.name == "crk_config.json":
                continue
            rel = item.relative_to(source)
            dest = target / rel
            if dest.exists():
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, dest)
            copied.append(str(dest))
    return copied


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_for_port(port: int, timeout: float = 15.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                return True
        except OSError:
            time.sleep(0.05)
    return False


def screen_size() -> tuple[int, int]:
    """Primary screen size in pixels (1920x1080 when it cannot be read)."""
    try:
        import ctypes

        user32 = ctypes.windll.user32
        width = int(user32.GetSystemMetrics(0))
        height = int(user32.GetSystemMetrics(1))
        if width < 640 or height < 360:
            return FALLBACK_SCREEN
        try:
            shcore = ctypes.windll.shcore
            awareness = ctypes.c_int(0)
            shcore.GetProcessDpiAwareness(None, ctypes.byref(awareness))
            dpi = int(shcore.GetDpiForSystem())
            if awareness.value == 0 and dpi > 96:
                width = width * dpi // 96
                height = height * dpi // 96
        except Exception:
            pass
        return (width, height)
    except Exception:
        return FALLBACK_SCREEN


class LocalServer:
    """uvicorn on an ephemeral 127.0.0.1 port, stopped when the window closes."""

    def __init__(self, app) -> None:
        import uvicorn

        self.port = free_port()
        config = uvicorn.Config(app, host="127.0.0.1", port=self.port, log_level="error", access_log=False)
        self.server = uvicorn.Server(config)
        self.thread = threading.Thread(target=self.server.run, name="crkwraith-desktop", daemon=True)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/"

    def start(self) -> bool:
        self.thread.start()
        return wait_for_port(self.port)

    def stop(self) -> None:
        self.server.should_exit = True
        self.thread.join(timeout=5.0)


def window_matches(class_name: str, text: str, title: str = APP_TITLE) -> bool:
    """True for the app window: not the hidden tray window, and the title is
    the base title or the base title plus a state suffix.
    """
    if (class_name or "") == TRAY_CLASS:
        return False
    text = text or ""
    return text == title or text.startswith(f"{title} — ")


def window_title(running: bool, paused: bool, finishing: bool = False, title: str = APP_TITLE) -> str:
    """Window title with the engine state: CRK Wraith — running / paused / finishing."""
    if running and paused:
        return f"{title} — paused"
    if running and finishing:
        return f"{title} — finishing"
    if running:
        return f"{title} — running"
    return title


def _enum_windows() -> list[tuple[int, str, str]]:
    """Top-level windows as (hwnd, class name, text), top of the Z-order first."""
    if os.name != "nt":
        return []
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        rows: list[tuple[int, str, str]] = []
        callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        user32.EnumWindows.argtypes = [callback_type, wintypes.LPARAM]
        user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]

        def callback(hwnd, _lparam):
            cls = ctypes.create_unicode_buffer(256)
            text = ctypes.create_unicode_buffer(512)
            user32.GetClassNameW(hwnd, cls, 256)
            user32.GetWindowTextW(hwnd, text, 512)
            rows.append((int(hwnd), cls.value, text.value))
            return True

        user32.EnumWindows(callback_type(callback), 0)
        return rows
    except Exception:
        return []


def find_window(title: str = APP_TITLE) -> int:
    """HWND of the app window with this title (or a state suffix), or 0.

    The tray icon lives in a hidden window with the same title, so the class
    name is checked: only the real WebView window counts.
    """
    for hwnd, class_name, text in _enum_windows():
        if window_matches(class_name, text, title):
            return hwnd
    return 0


def wake_window(title: str = APP_TITLE) -> bool:
    """Bring an already running window back to the front, even when hidden to the tray."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        hwnd = find_window(title)
        if not hwnd:
            return False
        if not user32.IsWindowVisible(hwnd):
            user32.ShowWindow(hwnd, 5)   # SW_SHOW
        user32.ShowWindow(hwnd, 9)       # SW_RESTORE
        user32.SetForegroundWindow(hwnd)
        return True
    except Exception:
        return False


class WindowControl:
    """Show, hide, pin and close the native window from the tray or the API."""

    def __init__(self, window, home=None, saved=None) -> None:
        self.window = window
        self.home = home
        self.saved = saved or {}
        self.visible = True
        self.quitting = False
        self.on_top = False

    def show(self) -> None:
        try:
            self.window.show()
            self.window.restore()
        except Exception:
            pass
        self.visible = True

    def hide(self) -> None:
        try:
            self.window.hide()
        except Exception:
            pass
        self.visible = False

    def set_on_top(self, value) -> None:
        self.on_top = bool(value)
        try:
            self.window.on_top = self.on_top
        except Exception:
            pass

    def minimized(self) -> bool:
        try:
            return bool(getattr(self.window, "minimized", False))
        except Exception:
            return False

    def quit(self) -> None:
        self.quitting = True
        try:
            self.window.destroy()
        except Exception:
            pass


def show_error_box(message: str, title: str = APP_TITLE) -> bool:
    """Native message box for a windowed build with no console (Windows only)."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, message, title, 0x10)
        return True
    except Exception:
        return False


def report_startup_error(exc: BaseException, home=None) -> str:
    """Write startup-error.log and, on a frozen build, show the reason in a box."""
    import traceback

    text = traceback.format_exc()
    if not text.strip() or text.strip() == "NoneType: None":
        text = f"{type(exc).__name__}: {exc}"
    folder = Path(home) if home is not None else (data_home() if frozen() else Path(tempfile.gettempdir()))
    path = folder / "startup-error.log"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    except OSError:
        path = Path("")
    last = text.strip().splitlines()[-1] if text.strip() else repr(exc)
    message = f"CRK Wraith could not open.\n\n{last}\n\nLog: {path or 'not written'}"
    if frozen():
        show_error_box(message)
    return str(path)


def _engine_flags(state) -> tuple[bool, bool, bool]:
    """(running, paused, finishing) for the tray, the taskbar and the window title."""
    engine = getattr(state, "engine", None)
    if engine is None:
        return False, False, False
    stats = engine.stats
    return bool(stats.running), bool(stats.paused), bool(getattr(engine, "finishing", False))


def _taskbar_spec(state):
    """Taskbar progress for the current run: daily goal first, else max runtime."""
    engine = getattr(state, "engine", None)
    if engine is None:
        return None
    stats = engine.stats
    cfg = getattr(state, "config", None)
    goal = int(getattr(cfg, "daily_tap_goal", 0) or 0)
    max_runtime_s = int(getattr(cfg, "max_runtime_s", 0) or 0)
    today = 0
    if goal > 0:
        try:
            today = int(state._taps_today())
        except Exception:
            today = 0
    elapsed = float(getattr(stats, "uptime", 0.0) or 0.0)
    return taskbar.progress_state(bool(stats.running), bool(stats.paused), today, goal, elapsed, max_runtime_s)


def _taskbar_loop(state, stop_event, bar, title: str = APP_TITLE, hwnd_fn=None, interval: float = 1.0) -> None:
    """Keep the taskbar progress in step with the engine; clears it when the window closes."""
    find = hwnd_fn or (lambda: find_window(title))
    hwnd = 0
    last = "unset"
    try:
        while not stop_event.is_set():
            if not hwnd:
                hwnd = int(find() or 0)
                last = "unset"
            if hwnd:
                spec = _taskbar_spec(state)
                if spec != last:
                    bar.apply(hwnd, spec)
                    last = spec
            stop_event.wait(interval)
    except Exception:
        pass
    finally:
        if hwnd:
            try:
                bar.apply(hwnd, None)
            except Exception:
                pass


def _set_window_text(hwnd: int, text: str) -> bool:
    """Set the native window title; never raises."""
    if os.name != "nt" or not hwnd:
        return False
    try:
        import ctypes
        return bool(ctypes.windll.user32.SetWindowTextW(int(hwnd), str(text)))
    except Exception:
        return False


def _title_loop(state, stop_event, title: str = APP_TITLE, hwnd_fn=None, set_title=None,
                interval: float = 1.0) -> None:
    """Keep the window title in step with the engine: CRK Wraith — running / paused / finishing."""
    find = hwnd_fn or (lambda: find_window(title))
    apply = set_title or _set_window_text
    hwnd = 0
    last = ""
    try:
        while not stop_event.is_set():
            if not hwnd:
                hwnd = int(find() or 0)
                last = ""
            if hwnd:
                want = window_title(*_engine_flags(state), title=title)
                if want != last:
                    apply(hwnd, want)
                    last = want
            stop_event.wait(interval)
    except Exception:
        pass


def beep() -> bool:
    """Short Windows chime for a run end; never raises and does nothing off Windows."""
    if os.name != "nt":
        return False
    try:
        import winsound
        winsound.MessageBeep(winsound.MB_ICONASTERISK)
        return True
    except Exception:
        return False


def run_desktop(state, title: str = APP_TITLE, tray_factory=None, taskbar_factory=None) -> int:
    """Open the native window; return when it closes.

    The tray icon, the global hotkeys and the run end balloon are wired here.
    tray_factory is a test hook: tests pass a fake tray so no real icon shows.
    """
    try:
        import webview
    except ImportError as exc:  # pragma: no cover - depends on the machine
        raise RuntimeError(
            "desktop mode needs pywebview (pip install pywebview); use --web for the browser dashboard "
            "or install the CRK Wraith Setup for the packaged window"
        ) from exc
    from .server import create_app

    home = getattr(state, "home", None)
    background = bool(getattr(state, "background", False))
    instance = SingleInstance(home) if home is not None else None
    if instance is not None and not instance.acquire():
        if not background:
            wake_window(title)
        log = getattr(state, "log", None)
        if log is not None:
            try:
                log.info("CRK Wraith is already running — showing the open window")
            except Exception:
                pass
        return 0
    app = create_app(state)
    server = LocalServer(app)
    if not server.start():
        if instance is not None:
            instance.release()
        raise RuntimeError("the local API did not start")
    tray_ctl = None
    on_run_end = None
    taskbar_stop = None
    taskbar_bar = None
    taskbar_thread = None
    title_stop = None
    title_thread = None
    try:
        saved = load_window_state(home) if home is not None else dict(WINDOW_DEFAULTS)
        settings = load_app_settings(home) if home is not None else dict(app_settings.DEFAULTS)
        win_state = {"maximized": bool(saved.get("maximized")) and not background}
        window = webview.create_window(
            title, server.url,
            width=saved["width"], height=saved["height"], x=saved["x"], y=saved["y"],
            min_size=MIN_SIZE, background_color=BG,
            minimized=background, maximized=win_state["maximized"],
        )
        ctl = WindowControl(window, home, saved)
        ctl.set_on_top(settings["on_top"])
        state.window_ctl = ctl

        def snapshot_window(*_args):
            if home is None:
                return
            try:
                data = {"maximized": bool(win_state["maximized"])}
                if win_state["maximized"]:
                    data.update({"width": saved["width"], "height": saved["height"],
                                 "x": saved["x"], "y": saved["y"]})
                else:
                    data.update({"width": window.width, "height": window.height,
                                 "x": window.x, "y": window.y})
                save_window_state(home, data)
            except Exception:
                pass

        def on_maximized(*_args):
            win_state["maximized"] = True
            snapshot_window()

        def on_restored(*_args):
            win_state["maximized"] = False
            snapshot_window()

        def engine_state():
            today = 0
            goal = 0
            next_run = 0
            try:
                summary = state._today_summary() or {}
                today = int(summary.get("taps") or 0)
                goal = int(getattr(state.config, "daily_tap_goal", 0) or 0)
            except Exception:
                pass
            try:
                sched = state._schedule_json() or {}
                if sched.get("enabled") and sched.get("next_run_in_s") is not None:
                    next_run = max(0, int(sched["next_run_in_s"]))
            except Exception:
                pass
            engine = getattr(state, "engine", None)
            if engine is None:
                return {"running": False, "paused": False, "finishing": False, "taps": 0,
                        "today": today, "goal": goal, "next_run_s": next_run}
            stats = engine.stats
            return {"running": bool(stats.running), "paused": bool(stats.paused),
                    "finishing": bool(getattr(engine, "finishing", False)), "taps": int(stats.taps),
                    "today": today, "goal": goal, "next_run_s": next_run}

        def toggle_engine():
            info = engine_state()
            try:
                if info["running"]:
                    state.engine_stop()
                else:
                    state.engine_start()
            except Exception as exc:
                log = getattr(state, "log", None)
                if log is not None:
                    log.warn(f"tray start/stop failed: {exc}")

        def pause_engine():
            info = engine_state()
            if not info["running"]:
                return
            try:
                state.engine_pause(not info["paused"])
            except Exception as exc:
                log = getattr(state, "log", None)
                if log is not None:
                    log.warn(f"tray pause failed: {exc}")

        def run_routine_once():
            try:
                state.engine_run_routine()
            except Exception as exc:
                log = getattr(state, "log", None)
                if log is not None:
                    log.warn(f"tray run routine failed: {exc}")

        def finish_run():
            info = engine_state()
            if not info["running"]:
                return
            try:
                state.engine_finish(not info.get("finishing"))
            except Exception as exc:
                log = getattr(state, "log", None)
                if log is not None:
                    log.warn(f"tray finish failed: {exc}")

        factory = tray_factory
        if factory is None and tray.supported() and not getattr(state, "demo", False) \
                and not getattr(state, "no_tray", False):
            factory = tray.TrayIcon
        if factory is not None:
            try:
                candidate = factory(title=title, tooltip=tray.tooltip_text(False, False, 0))
                candidate.set_handlers(on_open=ctl.show, on_toggle=toggle_engine,
                                       on_pause=pause_engine, on_quit=ctl.quit,
                                       on_routine=run_routine_once, on_finish=finish_run)
                candidate.set_state_fn(engine_state)
                candidate.hotkeys_enabled = bool(settings.get("hotkeys", True))
                if candidate.start():
                    tray_ctl = candidate
                    state.tray_ctl = tray_ctl
                    state.tray_active = True
                    state.hotkeys_failed = list(getattr(tray_ctl, "hotkeys_failed", []) or [])
                    log = getattr(state, "log", None)
                    if log is not None:
                        log.info("tray icon on — right click for the menu, Ctrl+Alt+S start / stop")
                else:
                    log = getattr(state, "log", None)
                    if log is not None:
                        log.warn("tray icon not available — the window stays as it is")
            except Exception as exc:
                tray_ctl = None
                log = getattr(state, "log", None)
                if log is not None:
                    log.warn(f"tray icon failed: {type(exc).__name__}: {exc}")

        def on_run_end(event, reason, taps, runtime_s, dry):
            if event not in ("stopped", "failure_limit", "daily_goal"):
                return
            if ctl.visible and not ctl.minimized():
                return
            if tray_ctl is not None and state.app_settings.get("notify_run_end", True):
                heading, body = tray.notify_text(event, reason, taps, runtime_s)
                tray_ctl.notify(heading, body)
            if state.app_settings.get("notify_sound", False) and not getattr(state, "demo", False):
                beep()

        state.add_run_end_listener(on_run_end)

        taskbar_stop = threading.Event()
        taskbar_bar = None
        taskbar_thread = None
        if os.name == "nt" and not getattr(state, "demo", False):
            try:
                make_bar = taskbar_factory or taskbar.TaskbarProgress
                taskbar_bar = make_bar()
                taskbar_thread = threading.Thread(
                    target=_taskbar_loop, args=(state, taskbar_stop, taskbar_bar, title),
                    name="crk-taskbar", daemon=True)
                taskbar_thread.start()
            except Exception:
                taskbar_bar = None
                taskbar_thread = None
        title_stop = threading.Event()
        title_thread = None
        if os.name == "nt" and not getattr(state, "demo", False):
            try:
                title_thread = threading.Thread(
                    target=_title_loop, args=(state, title_stop, title),
                    name="crk-title", daemon=True)
                title_thread.start()
            except Exception:
                title_thread = None

        def on_closing(*_args):
            snapshot_window()
            if ctl.quitting:
                return None
            if tray_ctl is not None and state.app_settings.get("close_to_tray", True):
                ctl.hide()
                return False
            return None

        def hide_on_shown(*_args):
            # start with Windows opens in the tray, not as a minimized taskbar button
            ctl.hide()

        handlers = [("resized", snapshot_window), ("moved", snapshot_window),
                    ("closed", snapshot_window), ("maximized", on_maximized),
                    ("restored", on_restored), ("closing", on_closing)]
        if background and tray_ctl is not None:
            handlers.append(("shown", hide_on_shown))
        events = getattr(window, "events", None)
        if events is not None:
            for name, handler in handlers:
                event = getattr(events, name, None)
                if event is not None:
                    try:
                        event += handler
                    except Exception:
                        pass
        updater = getattr(state, "updater", None)
        if updater is not None:
            updater.set_exit_hook(ctl.quit, hard_exit=True)
        try:
            webview.start()
        except Exception as exc:
            # A second WebView2 process can run while this one is alive; report the real failure.
            ctl.quit()
            log = getattr(state, "log", None)
            if log is not None:
                try:
                    log.error(f"desktop window failed: {type(exc).__name__}: {exc}")
                except Exception:
                    pass
            print(f"desktop window failed: {type(exc).__name__}: {exc}", file=sys.stderr)
            if frozen():
                report_startup_error(exc, home)
            return 1
        return 0
    finally:
        if title_thread is not None:
            title_stop.set()
            title_thread.join(timeout=2.0)
        if taskbar_thread is not None:
            taskbar_stop.set()
            taskbar_thread.join(timeout=2.0)
        if taskbar_bar is not None:
            taskbar_bar.close()
        if on_run_end is not None:
            try:
                state.remove_run_end_listener(on_run_end)
            except Exception:
                pass
        if tray_ctl is not None:
            try:
                tray_ctl.stop()
            except Exception:
                pass
        state.tray_ctl = None
        state.tray_active = False
        state.window_ctl = None
        server.stop()
        if instance is not None:
            instance.release()
        state.shutdown()


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - window entry point
    from .cli import main as cli_main

    args = list(sys.argv[1:] if argv is None else argv)
    if not any(flag in args for flag in ("--desktop", "--web", "--no-browser")):
        args.append("--desktop")
    try:
        return cli_main(args)
    except SystemExit:
        raise
    except Exception as exc:
        report_startup_error(exc)
        print(f"CRK Wraith could not open: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
