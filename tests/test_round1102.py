"""crk-wraith 1.102.0: MuMu low CPU check, back and home keys, kingdom pass daily."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from crkwraith import __version__, mumu
from crkwraith.adb import AdbError, Device
from crkwraith.changelog import BUNDLED
from crkwraith.demo import DemoDevice
from crkwraith.server import create_app
from crkwraith.state import AppState, StateError

ROOT = Path(__file__).resolve().parent.parent


def _js() -> str:
    return (ROOT / "web" / "app.js").read_text(encoding="utf-8")


def _html() -> str:
    return (ROOT / "web" / "index.html").read_text(encoding="utf-8")


def _css() -> str:
    return (ROOT / "web" / "style.css").read_text(encoding="utf-8")


def _ui() -> str:
    return (ROOT / "tools" / "ui_check.py").read_text(encoding="utf-8")


# -- MuMu settings parsing and low CPU report ------------------------------


def test_parse_settings_json_and_lines():
    text = 'log line\n{"performance_mode": "middle", "max_frame_rate": 60, "system_disk_readonly": true, "nested": {"a": 1}}'
    parsed = mumu.parse_settings(text)
    assert parsed == {"performance_mode": "middle", "max_frame_rate": "60", "system_disk_readonly": "true"}
    lines = '{\n  "performance_mode": "low",\n  "max_frame_rate": "30",\n  "system_volume_close": "true"\n}'
    assert mumu.parse_settings(lines) == {"performance_mode": "low", "max_frame_rate": "30", "system_volume_close": "true"}
    broken = '"system_disk_readonly": "true",\n"dynamic_adjust_frame_rate": "false",'
    assert mumu.parse_settings(broken) == {"system_disk_readonly": "true", "dynamic_adjust_frame_rate": "false"}
    assert mumu.parse_settings("") == {}
    assert mumu.parse_settings("no settings here") == {}


def test_read_settings_runs_setting_all(monkeypatch):
    calls = []

    def fake_run(args, timeout=8.0):
        calls.append((args, timeout))
        return 0, '{"performance_mode": "middle", "max_frame_rate": "60"}'

    monkeypatch.setattr(mumu, "_run", fake_run)
    res = mumu.read_settings(1, manager="C:/MuMu/MuMuManager.exe")
    assert res["error"] == "" and res["index"] == "1"
    assert res["settings"] == {"performance_mode": "middle", "max_frame_rate": "60"}
    assert calls[0][0] == ["C:/MuMu/MuMuManager.exe", "setting", "-v", "1", "-a"]
    assert calls[0][1] == 8.0
    assert mumu.read_settings(1, manager="")["error"] == "MuMuManager not found"
    monkeypatch.setattr(mumu, "_run", lambda args, timeout=8.0: (1, "boom happened"))
    res = mumu.read_settings(2, manager="C:/MuMu/MuMuManager.exe")
    assert res["settings"] == {} and "MuMuManager failed: boom happened" in res["error"]


def test_low_cpu_report_checks_and_info():
    settings = {
        "performance_mode": "middle",
        "performance_cpu.custom": "4",
        "performance_mem.custom": "6.000000",
        "max_frame_rate": "60",
        "dynamic_adjust_frame_rate": "false",
        "system_disk_readonly": "true",
        "system_volume_close": "false",
        "resolution_width.custom": "1600.000000",
        "resolution_height.custom": "900.000000",
    }
    report = mumu.low_cpu_report(settings)
    assert report["score"] == 1 and report["total"] == 3
    assert [c["key"] for c in report["checks"]] == ["system_disk_readonly", "dynamic_adjust_frame_rate", "system_volume_close"]
    assert [c["on"] for c in report["checks"]] == [True, False, False]
    assert report["checks"][1]["where"] == "display → dynamic frame rate"
    assert report["info"] == {"performance": "middle", "cpu": "4", "memory": "6", "fps": "60", "resolution": "1600x900"}
    assert mumu.low_cpu_report({})["score"] == 0
    assert mumu.low_cpu_report(None)["total"] == 3
    assert mumu.low_cpu_report({"resolution_mode": "tablet.1"})["info"]["resolution"] == "tablet.1"


def test_demo_settings_main_and_alt():
    main = mumu.demo_settings("0")
    alt = mumu.demo_settings("1")
    assert main["player_name"] == "MuMu 12" and alt["player_name"] == "farm alt"
    assert mumu.low_cpu_report(main)["score"] == 1
    assert mumu.low_cpu_report(alt)["score"] == 3
    assert alt["max_frame_rate"] == "30" and alt["performance_mode"] == "low"


# -- state and routes ------------------------------------------------------


def test_state_mumu_settings_demo(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        res = state.mumu_settings(0)
        assert res["demo"] is True and res["score"] == 1 and res["total"] == 3
        assert res["error"] == "" and res["info"]["fps"] == "60"
        assert [c["on"] for c in res["checks"]] == [True, False, False]
        alt = state.mumu_settings(1)
        assert alt["score"] == 3 and alt["info"]["resolution"] == "1600x900"
        for bad in (-1, "nope"):
            try:
                state.mumu_settings(bad)  # type: ignore[arg-type]
                raise AssertionError("bad index must raise")
            except StateError:
                pass
    finally:
        state.shutdown()


def test_state_mumu_settings_real(monkeypatch, tmp_path):
    state = AppState(tmp_path)
    try:
        seen = {}

        def fake_read(index, manager=None, timeout=8.0):
            seen["index"] = index
            return {"manager": "C:/MuMu/MuMuManager.exe", "index": str(index),
                    "settings": {"system_disk_readonly": "true", "dynamic_adjust_frame_rate": "true",
                                 "system_volume_close": "true", "max_frame_rate": "30"},
                    "error": ""}

        monkeypatch.setattr(mumu, "read_settings", fake_read)
        res = state.mumu_settings(2)
        assert seen["index"] == "2" and res["demo"] is False and res["score"] == 3
        assert res["info"]["fps"] == "30"
        monkeypatch.setattr(mumu, "read_settings", lambda index, manager=None, timeout=8.0: {
            "manager": "", "index": str(index), "settings": {}, "error": "MuMuManager not found"})
        res = state.mumu_settings(0)
        assert res["error"] == "MuMuManager not found" and res["score"] == 0
        assert any("mumu: settings for instance 0" in ev["text"] for ev in state.log.since(0)[1])
    finally:
        state.shutdown()


def test_mumu_settings_route(tmp_path):
    state = AppState(tmp_path, demo=True)
    client = TestClient(create_app(state))
    try:
        res = client.get("/api/mumu/settings?index=1")
        assert res.status_code == 200
        body = res.json()
        assert body["score"] == 3 and body["total"] == 3 and body["demo"] is True
        assert client.get("/api/mumu/settings?index=0").json()["score"] == 1
        assert client.get("/api/mumu/settings?index=-1").status_code == 400
        assert client.get("/api/mumu/settings?index=x").status_code == 422
    finally:
        state.shutdown()


# -- back and home keys ----------------------------------------------------


def test_device_keyevent_sends_keyevent():
    device = Device("adb.exe", 16384)
    calls = []
    device.shell = lambda *args, **kwargs: calls.append(args) or ""
    device.keyevent("back")
    device.keyevent("home")
    assert calls == [("input", "keyevent", "4"), ("input", "keyevent", "3")]
    with pytest.raises(AdbError) as err:
        device.keyevent("menu")
    assert "unknown key" in str(err.value)

    def boom(*args, **kwargs):
        raise AdbError("adb refused")

    device.shell = boom
    with pytest.raises(AdbError) as err:
        device.keyevent("back")
    assert "key back failed" in str(err.value)


def test_demo_device_keyevent_records_keys():
    device = DemoDevice()
    device.keyevent("back")
    device.keyevent("home")
    assert device.keys == ["back", "home"]


def test_state_device_key_demo(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        res = state.device_key("back")
        assert res == {"ok": True, "key": "back"}
        assert state.device.keys == ["back"]
        assert state.device_key("HOME") == {"ok": True, "key": "home"}
        events = state.log.since(0)[1]
        assert any(e["level"] == "tap" and e["text"] == "manual key back" for e in events)
        assert any(e["level"] == "tap" and e["text"] == "manual key home" for e in events)
        with pytest.raises(StateError) as err:
            state.device_key("menu")
        assert "back or home" in str(err.value)
        state.engine.start(dry=True)
        try:
            with pytest.raises(StateError) as err:
                state.device_key("back")
            assert "engine is running" in str(err.value)
            state.engine.pause()
            assert state.device_key("back")["ok"] is True
            state.engine.resume()
        finally:
            state.engine.stop(timeout=8.0)
        state.device = None
        with pytest.raises(StateError) as err:
            state.device_key("home")
        assert "no device connected" in str(err.value)
    finally:
        state.shutdown()


def test_device_key_route(tmp_path):
    state = AppState(tmp_path, demo=True)
    client = TestClient(create_app(state))
    try:
        res = client.post("/api/device/key", json={"key": "back"})
        assert res.status_code == 200 and res.json() == {"ok": True, "key": "back"}
        res = client.post("/api/device/key", json={"key": "home"})
        assert res.status_code == 200 and res.json() == {"ok": True, "key": "home"}
        assert client.post("/api/device/key", json={"key": "menu"}).status_code == 400
        assert client.post("/api/device/key", json={}).json() == {"ok": True, "key": "back"}
    finally:
        state.shutdown()


# -- web UI hooks ----------------------------------------------------------


def test_ui_hooks_for_round_1102():
    html = _html()
    for hook in ('id="btnBackKey"', 'id="btnHomeKey"', 'id="btnMumuCpu"', 'id="mumuCpu"',
                 'id="dailyPill">0/18<', "low CPU check", "send the Android back key",
                 "send the Android home key", "read each running instance"):
        assert hook in html, hook
    js = _js()
    for hook in (
        "function renderMumuCpu(rows)",
        "api('/api/device/key', { method: 'POST', body: { key } })",
        "api(`/api/mumu/settings?index=${encodeURIComponent(r.index)}`)",
        "low CPU tips: ${on}/${total} on",
        "turn it on in MuMu settings →",
        "['pass', 'kingdom pass missions']",
        "press the back key",
        "press the home key",
        "check MuMu low CPU settings",
        "`${key} key sent`",
        "`${key} key failed: ${err.message}`",
        "mumu-cpu-row",
    ):
        assert hook in js, hook
    assert chr(0) not in js
    css = _css()
    for hook in (".mumu-cpu {", ".mumu-cpu-row {", ".mumu-cpu-head {", ".mumu-cpu-info {",
                 ".mumu-cpu-tips {", ".mumu-tip {", ".mumu-tip.on {", ".mumu-cpu-err {"):
        assert hook in css, hook


def test_daily_checklist_has_seventeen_items_with_kingdom_pass():
    js = _js()
    start = js.index("const DAILY_ITEMS = [")
    end = js.index("];", start)
    block = js[start:end]
    items = [line.strip() for line in block.splitlines() if line.strip().startswith("['")]
    assert len(items) == 18, items
    order = [item.split("'")[1] for item in items]
    assert order == ["login", "energy", "quests", "pass", "shop", "gifts", "wafflephone", "workshop", "guild",
                     "arena", "battle", "alliance", "event", "fountain", "balloon", "bounties", "super", "wishes"]
    assert "['pass', 'kingdom pass missions']," in block


def test_ui_check_covers_round_1102():
    ui = _ui()
    for hook in (
        "live screen tools have back and home keys",
        "back and home keys hit the device and log manual key back / home",
        "a manual key does not change the engine tap counter",
        "device card has a low CPU check button",
        "low CPU check reads the running instances only",
        "low CPU rows show the tips score per instance",
        "low CPU row shows the performance, cpu, memory, fps and resolution",
        "low CPU row marks each tip on or off",
        "a missing tip says where to turn it on",
        "an instance with every tip on shows three checks",
        "closing an instance clears the low CPU panel",
        "eighteen dailies",
        "kingdom pass missions",
        "0/18",
        "2 of 18 done · 16 left",
        "all eighteen ticked",
    ):
        assert hook in ui, hook


def test_render_script_checks_low_cpu():
    script = (ROOT / "tools" / "render_dashboard.py").read_text(encoding="utf-8")
    assert 'page.click("#btnMumuCpu")' in script
    assert "#mumuCpu .mumu-cpu-row" in script


def test_research_note_and_docs_for_1_102_0():
    assert __version__ == "1.108.0"
    assert 'version = "1.108.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.102.0" in changelog and "Low CPU check" in changelog
    assert "Back and home keys" in changelog and "Kingdom Pass" in changelog
    assert BUNDLED[0]["version"] == "1.108.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.108.0", "1.107.0", "1.106.0", "1.105.0"]
    assert len(BUNDLED) == 12
    assert not any(e["version"] == "1.96.0" for e in BUNDLED)
    assert any(e["version"] == "1.74.0" for e in BUNDLED)
    note = ROOT / "docs" / "research" / "round-1.102.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for source in ("mumu.163.com", "genrihx2", "cookierun.wiki", "developer.android.com"):
        assert source in text, source
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "CRK-Wraith-Setup-1.108.0.exe" in readme
    assert "What 1.102.0 changes" in readme
    assert "docs/research/round-1.102.0.md" in readme
    assert "1.108.0" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "1.108.0" in agents
