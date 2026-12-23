"""Taskbar progress for the desktop window (Windows ITaskbarList3).

While the engine runs, the taskbar button shows progress toward the daily tap
goal (or the max runtime when no goal is set). Paused runs show the paused
state; an idle engine clears the bar. Every COM call is wrapped: a failure
just leaves the taskbar alone.
"""
from __future__ import annotations

import os

TBPF_NOPROGRESS = 0
TBPF_INDETERMINATE = 1
TBPF_NORMAL = 2
TBPF_ERROR = 4
TBPF_PAUSED = 8

CLSID_TASKBAR_LIST = "{56FDF344-FD6D-11d0-958A-006097C9A090}"
IID_TASKBAR_LIST3 = "{EA1AFB91-9E28-4B86-90E9-9E9F8A5EEFAF}"
VTABLE_HR_INIT = 3
VTABLE_RELEASE = 2
VTABLE_SET_PROGRESS_VALUE = 9
VTABLE_SET_PROGRESS_STATE = 10


def supported() -> bool:
    return os.name == "nt"


def progress_state(running: bool, paused: bool, today: int, goal: int,
                   elapsed_s: float, max_runtime_s: int) -> tuple[int, int, int] | None:
    """(flag, value, total) for the taskbar button, or None when there is nothing to show."""
    if not running:
        return None
    goal = int(goal or 0)
    max_runtime_s = int(max_runtime_s or 0)
    if goal > 0:
        value = max(0, min(int(today or 0), goal))
        total = goal
    elif max_runtime_s > 0:
        value = max(0, min(int(elapsed_s or 0), max_runtime_s))
        total = max_runtime_s
    else:
        return None
    flag = TBPF_PAUSED if paused else TBPF_NORMAL
    return (flag, value, total)


def _guid(text: str):
    import ctypes
    from ctypes import wintypes

    class GUID(ctypes.Structure):
        _fields_ = [
            ("Data1", wintypes.DWORD),
            ("Data2", wintypes.WORD),
            ("Data3", wintypes.WORD),
            ("Data4", ctypes.c_ubyte * 8),
        ]

    raw = text.strip("{}").replace("-", "")
    guid = GUID()
    guid.Data1 = int(raw[0:8], 16)
    guid.Data2 = int(raw[8:12], 16)
    guid.Data3 = int(raw[12:16], 16)
    for i in range(8):
        guid.Data4[i] = int(raw[16 + 2 * i:18 + 2 * i], 16)
    return guid


class TaskbarProgress:
    """Thin COM wrapper: apply(hwnd, spec) sets or clears the taskbar progress bar."""

    def __init__(self) -> None:
        self._ptr = None
        self._release = None
        self._set_state = None
        self._set_value = None
        self._com = False
        self._failed = False

    def _ensure(self) -> bool:
        if self._ptr is not None:
            return True
        if self._failed or not supported():
            return False
        try:
            import ctypes
            from ctypes import wintypes

            ole32 = ctypes.windll.ole32
            self._com = ole32.CoInitializeEx(None, 2) in (0, 1)
            clsid = _guid(CLSID_TASKBAR_LIST)
            iid = _guid(IID_TASKBAR_LIST3)
            ptr = ctypes.c_void_p()
            hr = ole32.CoCreateInstance(ctypes.byref(clsid), None, 1, ctypes.byref(iid), ctypes.byref(ptr))
            if hr != 0 or not ptr.value:
                self._failed = True
                return False
            vtable = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            proto_init = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)
            proto_release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)
            proto_state = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, wintypes.HWND, ctypes.c_int)
            proto_value = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, wintypes.HWND,
                                             ctypes.c_ulonglong, ctypes.c_ulonglong)
            init = proto_init(vtable[VTABLE_HR_INIT])
            if init(ptr) != 0:
                self._failed = True
                return False
            self._release = proto_release(vtable[VTABLE_RELEASE])
            self._set_state = proto_state(vtable[VTABLE_SET_PROGRESS_STATE])
            self._set_value = proto_value(vtable[VTABLE_SET_PROGRESS_VALUE])
            self._ptr = ptr
            return True
        except Exception:
            self._failed = True
            return False

    def apply(self, hwnd: int, spec: tuple[int, int, int] | None) -> bool:
        if not hwnd:
            return False
        if not self._ensure():
            return False
        try:
            if spec is None:
                self._set_state(self._ptr, hwnd, TBPF_NOPROGRESS)
                return True
            flag, value, total = spec
            self._set_state(self._ptr, hwnd, int(flag))
            if int(total) > 0:
                self._set_value(self._ptr, hwnd, int(value), int(total))
            return True
        except Exception:
            return False

    def close(self) -> None:
        try:
            if self._ptr is not None and self._release is not None:
                self._release(self._ptr)
        except Exception:
            pass
        self._ptr = None
        if self._com:
            try:
                import ctypes
                ctypes.windll.ole32.CoUninitialize()
            except Exception:
                pass
            self._com = False
