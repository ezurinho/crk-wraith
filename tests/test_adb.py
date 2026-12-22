"""Raw `screencap` decoder: header layouts, size guards and the RGBA -> BGR swap."""
import struct

import cv2
import numpy as np

from crkwraith.adb import MAX_DIM, decode_raw_screencap

# distinct RGBA pixels so a channel swap cannot hide
PIXELS = bytes([
    10, 20, 30, 255,      # r=10 g=20 b=30 a=255
    200, 150, 100, 128,   # r=200 g=150 b=100 a=128
    0, 0, 0, 0,
    255, 255, 255, 255,
])


def raw(width: int, height: int, pixels: bytes, colorspace: bytes = b"") -> bytes:
    return struct.pack("<III", width, height, 1) + colorspace + pixels


def test_12_byte_header_decodes_rgba_to_bgr():
    image = decode_raw_screencap(raw(2, 2, PIXELS))
    assert image is not None
    assert image.shape == (2, 2, 3)
    assert image.dtype == np.uint8
    # BGR order: the template handed to OpenCV is blue-first
    assert list(image[0, 0]) == [30, 20, 10]
    assert list(image[0, 1]) == [100, 150, 200]
    assert list(image[1, 0]) == [0, 0, 0]
    assert list(image[1, 1]) == [255, 255, 255]


def test_16_byte_header_with_colorspace_decodes_the_same():
    plain = decode_raw_screencap(raw(2, 2, PIXELS))
    with_cs = decode_raw_screencap(raw(2, 2, PIXELS, colorspace=b"\x00\x00\x00\x00"))
    assert with_cs is not None
    assert with_cs.shape == plain.shape
    assert np.array_equal(with_cs, plain)


def test_full_device_resolution_buffer_decodes():
    width, height = 1280, 720
    pixels = bytes([7, 8, 9, 255]) * (width * height)
    image = decode_raw_screencap(raw(width, height, pixels))
    assert image is not None
    assert image.shape == (height, width, 3)
    assert list(image[0, 0]) == [9, 8, 7]
    assert list(image[height - 1, width - 1]) == [9, 8, 7]


def test_truncated_and_overlong_payloads_return_none():
    assert decode_raw_screencap(raw(2, 2, PIXELS[:-1])) is None
    assert decode_raw_screencap(raw(2, 2, PIXELS + b"\x00")) is None
    # 20-byte header (8 bytes before pixels) is neither 12 nor 16
    assert decode_raw_screencap(raw(2, 2, PIXELS, colorspace=b"\x00" * 8)) is None


def test_short_buffer_returns_none():
    assert decode_raw_screencap(b"") is None
    assert decode_raw_screencap(b"\x00" * 11) is None


def test_zero_and_oversized_dimensions_return_none():
    assert decode_raw_screencap(struct.pack("<III", 0, 2, 1) + b"\x00" * 32) is None
    assert decode_raw_screencap(struct.pack("<III", 2, 0, 1) + b"\x00" * 32) is None
    assert decode_raw_screencap(struct.pack("<III", MAX_DIM + 1, 1, 1) + b"\x00" * 16) is None
    assert decode_raw_screencap(struct.pack("<III", 1, MAX_DIM + 1, 1) + b"\x00" * 16) is None


# -- Device: connect, capture, tap error paths and recovery --------------------

import pytest  # noqa: E402

from crkwraith.adb import AdbError, Device  # noqa: E402


class ScriptedAdb(Device):
    """Device with scripted adb replies; no subprocess is started."""

    def __init__(self, exec_out="connected to 127.0.0.1:16384\n", state="device", size="Physical size: 1280x720\n"):
        super().__init__("adb", 16384)
        self.exec_out = exec_out
        self.state = state
        self.size_text = size
        self.exec_calls = []
        self.shell_calls = []
        self.connect_calls = 0
        self.fail_get_state = False

    def _exec(self, *args, timeout=15.0):
        self.exec_calls.append(args)
        if isinstance(self.exec_out, Exception):
            raise self.exec_out
        return self.exec_out.encode()

    def _adb(self, *args, timeout=15.0):
        if args[:1] == ("get-state",):
            if self.fail_get_state:
                raise AdbError("device offline")
            return (self.state + "\n").encode()
        raise AssertionError(f"unexpected adb call {args}")

    def shell(self, *args, timeout=15.0):
        self.shell_calls.append(args)
        return self.size_text


def test_connect_explains_a_refused_port():
    device = ScriptedAdb(exec_out="failed to connect to '127.0.0.1:16384': Connection refused\n")
    with pytest.raises(AdbError) as err:
        device.connect()
    text = str(err.value)
    assert "emulator not listening on 127.0.0.1:16384" in text
    assert "16384 + 32" in text
    assert device.connected is False


def test_connect_explains_missing_adb_binary():
    device = ScriptedAdb(exec_out=AdbError("adb not found at adb"))
    with pytest.raises(AdbError) as err:
        device.connect()
    assert "cannot reach the emulator at 127.0.0.1:16384" in str(err.value)
    assert "ADB debugging" in str(err.value)


def test_connect_rejects_a_device_that_is_not_ready():
    device = ScriptedAdb(state="offline")
    with pytest.raises(AdbError) as err:
        device.connect()
    text = str(err.value)
    assert "not ready (get-state: offline)" in text
    assert "unlock the emulator" in text
    assert device.connected is False


def test_connect_explains_get_state_failure():
    device = ScriptedAdb()
    device.fail_get_state = True
    with pytest.raises(AdbError) as err:
        device.connect()
    assert "get-state failed (device offline)" in str(err.value)


def test_connect_returns_size_and_clears_last_error():
    device = ScriptedAdb()
    device.last_error = "old error"
    assert device.connect() == (1280, 720)
    assert device.connected is True
    assert device.last_error == ""
    assert ("connect", "127.0.0.1:16384") in device.exec_calls


class FlakyCapture(Device):
    def __init__(self, fail_times=1, reconnect_ok=True):
        super().__init__("adb", 16384)
        self.fail_times = fail_times
        self.reconnect_ok = reconnect_ok
        self.attempts = 0
        self.reconnects = 0

    def connect(self):
        self.reconnects += 1
        if not self.reconnect_ok:
            raise AdbError("emulator not listening on 127.0.0.1:16384")
        self.connected = True
        return (2, 2)

    def _screencap_once(self, fast):
        self.attempts += 1
        if self.attempts <= self.fail_times:
            raise AdbError("device offline")
        return np.zeros((2, 2, 3), dtype=np.uint8)


def test_capture_reconnects_once_and_recovers():
    device = FlakyCapture(fail_times=1, reconnect_ok=True)
    image = device.capture()
    assert image.shape == (2, 2, 3)
    assert device.reconnects == 1
    assert device.attempts == 2
    assert device.connected is True


def test_capture_fails_closed_with_both_reasons_when_reconnect_fails():
    device = FlakyCapture(fail_times=5, reconnect_ok=False)
    with pytest.raises(AdbError) as err:
        device.capture()
    text = str(err.value)
    assert "screen capture failed (device offline)" in text
    assert "reconnect failed: emulator not listening" in text
    assert device.connected is False
    assert "emulator not listening" in device.last_error
    assert device.attempts == 1


def test_capture_fails_after_a_failed_retry():
    device = FlakyCapture(fail_times=99, reconnect_ok=True)
    with pytest.raises(AdbError) as err:
        device.capture()
    assert "screen capture failed after reconnect: device offline" in str(err.value)
    assert device.connected is False


class RawScripted(Device):
    def __init__(self, replies):
        super().__init__("adb", 16384)
        self.replies = list(replies)
        self.calls = []

    def _adb(self, *args, timeout=15.0):
        self.calls.append(args)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def test_empty_screencap_has_a_clear_message():
    device = RawScripted([b""])
    with pytest.raises(AdbError) as err:
        device._screencap_once(fast=False)
    assert "screencap returned no data" in str(err.value)


def test_undecodable_screencap_has_a_clear_message():
    device = RawScripted([b"not a png"])
    with pytest.raises(AdbError) as err:
        device._screencap_once(fast=False)
    assert "undecodable image" in str(err.value)


def test_fast_capture_falls_back_to_png_on_bad_raw_header():
    ok, buf = cv2.imencode(".png", np.zeros((3, 3, 3), dtype=np.uint8))
    assert ok
    device = RawScripted([b"garbage-header", buf.tobytes()])
    image = device._screencap_once(fast=True)
    assert image.shape == (3, 3, 3)
    assert device.calls == [("exec-out", "screencap"), ("exec-out", "screencap", "-p")]


class TapRecorder(Device):
    def __init__(self, size=(1280, 720), fail=False):
        super().__init__("adb", 16384)
        self.size = size
        self.fail = fail
        self.calls = []

    def shell(self, *args, timeout=15.0):
        self.calls.append(args)
        if self.fail:
            raise AdbError("device offline")
        return ""


def test_tap_clamps_to_the_screen_bounds():
    device = TapRecorder()
    device.tap(-5, 9999)
    device.tap(2000, -1)
    assert device.calls == [
        ("input", "tap", "0", "719"),
        ("input", "tap", "1279", "0"),
    ]


def test_tap_without_known_size_passes_coordinates_through():
    device = TapRecorder(size=None)
    device.tap(400, 300)
    assert device.calls == [("input", "tap", "400", "300")]


def test_tap_error_names_the_point():
    device = TapRecorder(fail=True)
    with pytest.raises(AdbError) as err:
        device.tap(10, 20)
    assert "tap (10, 20) failed: device offline" in str(err.value)


def test_press_sends_a_zero_distance_swipe_with_the_hold_time():
    device = TapRecorder()
    device.press(100, 200, 650)
    device.press(-10, 9999, 0)
    assert device.calls == [
        ("input", "swipe", "100", "200", "100", "200", "650"),
        ("input", "swipe", "0", "719", "0", "719", "1"),
    ]


def test_press_error_names_point_and_hold():
    device = TapRecorder(fail=True)
    with pytest.raises(AdbError) as err:
        device.press(10, 20, 800)
    assert "hold (10, 20, 800 ms) failed: device offline" in str(err.value)


def _fake_runner(ready_ports: set[int], states: dict[int, str] | None = None):
    states = states or {}
    calls: list[list[str]] = []

    class _Proc:
        def __init__(self, out: bytes, err: bytes = b"") -> None:
            self.stdout = out
            self.stderr = err
            self.returncode = 0

    def run(cmd, **kwargs):
        calls.append(cmd)
        port = int(cmd[2].split(":")[1]) if cmd[1] in ("connect", "-s") else 0
        if cmd[1] == "connect":
            if port in ready_ports:
                return _Proc(f"connected to {cmd[2]}\n".encode())
            return _Proc(b"", f"cannot connect to {cmd[2]}: Connection refused\n".encode())
        return _Proc((states.get(port, "device") + "\n").encode())

    return run, calls


def test_scan_ports_reports_only_emulators_that_answer(monkeypatch):
    from crkwraith.adb import scan_ports

    run, calls = _fake_runner({16384, 16385}, {16385: "offline"})
    monkeypatch.setattr("crkwraith.adb.subprocess.run", run)
    found = scan_ports("adb.exe", ports=(16384, 16385, 16386))
    assert found == [
        {"port": 16384, "serial": "127.0.0.1:16384", "state": "device"},
        {"port": 16385, "serial": "127.0.0.1:16385", "state": "offline"},
    ]
    assert sorted(call[2] for call in calls if call[1] == "connect") == [
        "127.0.0.1:16384", "127.0.0.1:16385", "127.0.0.1:16386",
    ]


def test_scan_ports_survives_a_missing_adb_and_timeouts():
    from crkwraith.adb import scan_ports

    def boom(cmd, **kwargs):
        raise FileNotFoundError(cmd[0])

    import crkwraith.adb as adb_mod
    original = adb_mod.subprocess.run
    adb_mod.subprocess.run = boom
    try:
        assert scan_ports("nope.exe", ports=(16384, 16385)) == []
    finally:
        adb_mod.subprocess.run = original


def test_scan_devices_demo_and_endpoint(tmp_path):
    from fastapi.testclient import TestClient

    from crkwraith.server import create_app
    from crkwraith.state import AppState

    state = AppState(tmp_path, demo=True)
    rows = state.scan_devices()
    assert rows and rows[0]["state"] == "device" and rows[0]["port"] == 16384
    with TestClient(create_app(state)) as client:
        res = client.get("/api/devices")
        assert res.status_code == 200
        assert res.json()["devices"][0]["serial"] == "127.0.0.1:16384"


def test_scan_devices_without_adb_is_a_400(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from crkwraith.server import create_app
    from crkwraith.state import AppState

    state = AppState(tmp_path, demo=False)
    monkeypatch.setattr("crkwraith.state.detect_adb", lambda: None)
    with TestClient(create_app(state)) as client:
        res = client.get("/api/devices")
        assert res.status_code == 400 and "adb not found" in res.json()["detail"]


def test_scan_devices_marks_the_current_device(tmp_path, monkeypatch):
    from crkwraith.adb import Device
    from crkwraith.state import AppState

    state = AppState(tmp_path, demo=False)
    state.device = Device("adb.exe", 16385)
    monkeypatch.setattr("crkwraith.state.detect_adb", lambda: "adb.exe")
    monkeypatch.setattr(
        "crkwraith.state.scan_ports",
        lambda path: [{"port": 16384, "serial": "127.0.0.1:16384", "state": "device"},
                      {"port": 16385, "serial": "127.0.0.1:16385", "state": "device"}],
    )
    rows = state.scan_devices()
    assert [row["current"] for row in rows] == [False, True]


class _StubEngine:
    def __init__(self) -> None:
        from crkwraith.engine import EngineStats

        self.running = False
        self.stopping = False
        self.stats = EngineStats()

    def stop(self, timeout: float = 4.0) -> None:
        self.running = False

    def history(self) -> list[dict]:
        return []


def test_last_port_is_remembered_and_reused_when_no_port_is_given(tmp_path, monkeypatch):
    import crkwraith.state as state_mod
    from crkwraith.state import AppState

    ports: list[int] = []

    class FakeDevice:
        def __init__(self, path: str, port: int) -> None:
            self.adb_path = path
            self.port = int(port)
            self.serial = f"127.0.0.1:{port}"
            self.size = (1280, 720)
            self.connected = False
            self.last_error = ""

        def connect(self) -> tuple[int, int]:
            ports.append(self.port)
            self.connected = True
            return self.size

    monkeypatch.setattr(state_mod, "Device", FakeDevice)
    monkeypatch.setattr(state_mod, "detect_adb", lambda: "adb.exe")
    st = AppState(tmp_path, demo=False)
    monkeypatch.setattr(st, "_make_hub", lambda device: object())
    monkeypatch.setattr(st, "_make_engine", lambda hub: _StubEngine())
    assert st.last_port() is None
    st.connect(port=16385)
    assert st.last_port() == 16385
    assert (tmp_path / "reports" / "last_port.txt").read_text(encoding="utf-8").strip() == "16385"
    st.connect()                                   # no port: falls back to the remembered one
    assert ports == [16385, 16385]
    assert st.snapshot()["device"]["last_port"] == 16385


def test_last_port_ignores_a_garbage_file(tmp_path):
    from crkwraith.state import AppState

    st = AppState(tmp_path, demo=True)
    (tmp_path / "reports").mkdir(parents=True, exist_ok=True)
    (tmp_path / "reports" / "last_port.txt").write_text("nope", encoding="utf-8")
    assert st.last_port() is None
    (tmp_path / "reports" / "last_port.txt").write_text("99999", encoding="utf-8")
    assert st.last_port() is None
    (tmp_path / "reports" / "last_port.txt").write_text(" 16384 ", encoding="utf-8")
    assert st.last_port() == 16384
