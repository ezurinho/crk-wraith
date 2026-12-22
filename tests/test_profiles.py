import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from crkwraith.config import Config
from crkwraith.server import create_app
from crkwraith.state import AppState, StateError


def make_state(home: Path) -> AppState:
    return AppState(home, demo=True)


@pytest.fixture()
def state(tmp_path):
    return make_state(tmp_path)


@pytest.fixture()
def client(tmp_path):
    state = make_state(tmp_path)
    app = create_app(state)
    with TestClient(app) as test_client:
        test_client.state = state
        yield test_client


def distinctive_config() -> dict:
    cfg = Config.from_json({
        "tick_ms": 333,
        "actions": [{"name": "p1", "template": "p1", "threshold": 0.85, "cooldown_ms": 500}],
    })
    return cfg.to_json()


# -- AppState round-trip -------------------------------------------------


def test_save_list_load_roundtrip(state):
    state.set_config(distinctive_config())

    profiles = state.save_profile("Farm Run!")
    assert profiles == ["farm-run"]
    saved = state.home / "profiles" / "farm-run.json"
    assert saved.is_file()
    assert not (state.home / "profiles" / "farm-run.json.tmp").exists()

    # mutate the live config, then load the saved profile back
    live = state.config_json()
    live["tick_ms"] = 900
    state.set_config(live)
    assert state.config_json()["tick_ms"] == 900

    loaded = state.load_profile("farm-run")
    assert loaded["tick_ms"] == 333
    assert [a["name"] for a in loaded["actions"]] == ["p1"]
    assert state.config_json()["tick_ms"] == 333
    assert [a["name"] for a in state.config_json()["actions"]] == ["p1"]

    # persisted live config now holds the loaded profile
    on_disk = json.loads(state.config_path.read_text(encoding="utf-8"))
    assert on_disk["tick_ms"] == 333
    assert Config.load(state.config_path).tick_ms == 333


def test_save_profile_sanitizes_name(state):
    state.set_config(distinctive_config())
    assert state.save_profile("My Farm") == ["my-farm"]
    assert (state.home / "profiles" / "my-farm.json").is_file()

    assert state.list_profiles() == ["my-farm"]


def test_profile_name_rejects_punctuation_only(state):
    with pytest.raises(StateError):
        state.profile_name("!!!")
    with pytest.raises(StateError):
        state.save_profile("!!!")


def test_list_profiles_missing_dir_is_empty(tmp_path):
    fresh = make_state(tmp_path / "nohome")
    assert fresh.list_profiles() == []
    assert not (tmp_path / "nohome" / "profiles").exists()


def test_list_profiles_is_sorted(tmp_path):
    state = make_state(tmp_path)
    state.set_config(distinctive_config())
    state.save_profile("zeta")
    state.save_profile("alpha")
    state.save_profile("mid")
    assert state.list_profiles() == ["alpha", "mid", "zeta"]


def test_snapshot_includes_profiles(state):
    state.set_config(distinctive_config())
    state.save_profile("Farm Run!")
    snap = state.snapshot()
    assert snap["profiles"] == ["farm-run"]


def test_load_unknown_profile_raises(state):
    with pytest.raises(StateError, match="no profile"):
        state.load_profile("ghost")


def test_delete_unknown_profile_raises(state):
    with pytest.raises(StateError, match="no profile"):
        state.delete_profile("ghost")


def test_delete_profile_removes_file(state):
    state.set_config(distinctive_config())
    state.save_profile("farm")

    # live config untouched when a profile is deleted
    live = state.config_json()
    live["tick_ms"] = 777
    state.set_config(live)

    assert state.delete_profile("farm") == []
    assert not (state.home / "profiles" / "farm.json").exists()
    assert state.config_json()["tick_ms"] == 777


def test_corrupt_profile_leaves_live_config_untouched(state):
    state.set_config(distinctive_config())
    live = state.config_json()
    live["tick_ms"] = 900
    state.set_config(live)

    profiles_dir = state.home / "profiles"
    profiles_dir.mkdir(parents=True, exist_ok=True)
    (profiles_dir / "bad.json").write_text("{ not json", encoding="utf-8")

    with pytest.raises(StateError, match="unreadable"):
        state.load_profile("bad")

    assert state.config_json()["tick_ms"] == 900
    assert json.loads(state.config_path.read_text(encoding="utf-8"))["tick_ms"] == 900


def test_invalid_config_profile_is_unreadable(state):
    state.set_config(distinctive_config())
    live = state.config_json()
    live["tick_ms"] = 900
    state.set_config(live)

    profiles_dir = state.home / "profiles"
    profiles_dir.mkdir(parents=True, exist_ok=True)
    bad = {"actions": [{"name": "a", "template": "a"}, {"name": "a", "template": "b"}]}
    (profiles_dir / "bad.json").write_text(json.dumps(bad), encoding="utf-8")

    with pytest.raises(StateError, match="unreadable"):
        state.load_profile("bad")

    assert state.config_json()["tick_ms"] == 900


# -- HTTP API ------------------------------------------------------------


def test_api_profiles_shape(client):
    res = client.get("/api/profiles")
    assert res.status_code == 200
    assert res.json() == {"profiles": []}
    snap = client.get("/api/state").json()
    assert snap["profiles"] == []


def test_api_profiles_save_load_delete(client):
    assert client.put("/api/config", json=distinctive_config()).status_code == 200

    saved = client.post("/api/profiles/Farm Run!")
    assert saved.status_code == 200
    assert saved.json() == {"profiles": ["farm-run"]}

    snap = client.get("/api/state").json()
    assert snap["profiles"] == ["farm-run"]

    live = client.get("/api/config").json()
    live["tick_ms"] = 900
    assert client.put("/api/config", json=live).status_code == 200
    assert client.get("/api/config").json()["tick_ms"] == 900

    loaded = client.post("/api/profiles/farm-run/load")
    assert loaded.status_code == 200
    body = loaded.json()
    assert "config" in body
    assert body["config"]["tick_ms"] == 333
    assert [a["name"] for a in body["config"]["actions"]] == ["p1"]
    assert body["profiles"] == ["farm-run"]
    assert client.get("/api/config").json()["tick_ms"] == 333

    deleted = client.delete("/api/profiles/farm-run")
    assert deleted.status_code == 200
    assert deleted.json() == {"profiles": []}
    assert client.get("/api/profiles").json() == {"profiles": []}

    missing = client.post("/api/profiles/farm-run/load")
    assert missing.status_code == 400
    assert "no profile" in missing.json()["detail"]


def test_api_profile_bad_name_is_400(client):
    res = client.post("/api/profiles/!!!")
    assert res.status_code == 400


def test_api_profile_unknown_load_is_400_and_delete_is_404(client):
    res = client.post("/api/profiles/ghost/load")
    assert res.status_code == 400
    assert "no profile" in res.json()["detail"]

    res = client.delete("/api/profiles/ghost")
    assert res.status_code == 404
    assert "no profile" in res.json()["detail"]


def _png(w: int = 40, h: int = 30) -> bytes:
    import cv2
    import numpy as np

    img = np.full((h, w, 3), 120, dtype=np.uint8)
    img[5:15, 5:20] = 250
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes()


def test_rename_template_repoints_actions_and_stop_template(state):
    state.store.save_png("play", _png())
    state.store.save_png("stop", _png())
    state.set_config({
        "stop_template": "stop",
        "actions": [
            {"name": "a1", "template": "play", "threshold": 0.85, "cooldown_ms": 100},
            {"name": "a2", "template": "play", "threshold": 0.85, "cooldown_ms": 100},
            {"name": "a3", "template": "stop", "threshold": 0.85, "cooldown_ms": 100},
        ],
    })

    result = state.rename_template("stop", "done")
    assert result["repinned"] is True
    assert result["template"]["name"] == "done"
    assert result["config"]["stop_template"] == "done"
    assert [a["template"] for a in result["config"]["actions"]] == ["play", "play", "done"]

    on_disk = json.loads(state.config_path.read_text(encoding="utf-8"))
    assert on_disk["stop_template"] == "done"
    assert [a["template"] for a in on_disk["actions"]] == ["play", "play", "done"]

    result = state.rename_template("play", "tap")
    assert result["repinned"] is True
    on_disk = json.loads(state.config_path.read_text(encoding="utf-8"))
    assert [a["template"] for a in on_disk["actions"]] == ["tap", "tap", "done"]


def test_rename_unreferenced_template_leaves_config_untouched(state):
    state.store.save_png("loose", _png())
    state.set_config({
        "actions": [{"name": "a1", "template": "other", "threshold": 0.85, "cooldown_ms": 100}],
    })
    before = state.config_path.read_bytes()

    result = state.rename_template("loose", "moved")
    assert result["repinned"] is False
    assert result["template"]["name"] == "moved"
    assert state.config_path.read_bytes() == before
    assert [a["template"] for a in result["config"]["actions"]] == ["other"]


def test_rename_missing_template_raises_state_error(state):
    with pytest.raises(StateError, match="no template named ghost"):
        state.rename_template("ghost", "other")


def test_api_profile_corrupt_is_400(client):
    assert client.put("/api/config", json=distinctive_config()).status_code == 200
    live = client.get("/api/config").json()
    live["tick_ms"] = 900
    assert client.put("/api/config", json=live).status_code == 200

    profiles_dir = client.state.home / "profiles"
    profiles_dir.mkdir(parents=True, exist_ok=True)
    (profiles_dir / "bad.json").write_text("{ not json", encoding="utf-8")

    res = client.post("/api/profiles/bad/load")
    assert res.status_code == 400
    assert "unreadable" in res.json()["detail"]
    assert client.get("/api/config").json()["tick_ms"] == 900


def test_rename_template_repoints_saved_profiles(state):
    state.store.save_png("play", _png())
    state.set_config({
        "stop_template": "play",
        "actions": [{"name": "a1", "template": "play", "threshold": 0.85, "cooldown_ms": 100}],
    })
    state.save_profile("farm")
    other = state.config.to_json()
    other["actions"][0]["template"] = "something-else"
    other["stop_template"] = ""
    assert state.set_config(other)["actions"][0]["template"] == "something-else"
    state.save_profile("arena")

    result = state.rename_template("play", "tap")
    assert result["profiles_updated"] == ["farm"]

    farm = json.loads((state.home / "profiles" / "farm.json").read_text(encoding="utf-8"))
    assert farm["stop_template"] == "tap"
    assert farm["actions"][0]["template"] == "tap"
    arena = json.loads((state.home / "profiles" / "arena.json").read_text(encoding="utf-8"))
    assert arena["actions"][0]["template"] == "something-else"
    assert arena["stop_template"] == ""


def test_rename_template_same_slug_is_a_noop(state):
    state.store.save_png("play", _png())
    state.set_config({
        "actions": [{"name": "a1", "template": "play", "threshold": 0.85, "cooldown_ms": 100}],
    })
    before = state.config_path.read_bytes()

    result = state.rename_template("play", "Play")
    assert result["repinned"] is False
    assert result["profiles_updated"] == []
    assert result["template"]["name"] == "play"
    assert state.config_path.read_bytes() == before


# -- v1.10: engine reset --------------------------------------------------


def test_state_engine_reset_returns_engine_json(state):
    payload = state.engine_reset()
    assert payload["running"] is False
    assert payload["ticks"] == 0
    assert payload["taps"] == 0
    assert payload["failures"] == 0
    assert payload["reconnects"] == 0
    assert payload["last_error"] == ""


def test_state_engine_reset_without_device_raises(tmp_path):
    fresh = AppState(tmp_path)
    assert fresh.engine is None
    with pytest.raises(StateError, match="no device connected"):
        fresh.engine_reset()


def test_api_engine_reset_returns_zeroed_engine_json(client):
    res = client.post("/api/engine/reset")
    assert res.status_code == 200
    body = res.json()
    for key in ("running", "dry", "ticks", "taps", "failures", "reconnects", "last_error"):
        assert key in body, (key, sorted(body))
    assert body["running"] is False
    assert body["ticks"] == 0
    assert body["taps"] == 0
    assert body["failures"] == 0
    assert body["reconnects"] == 0
    assert body["last_error"] == ""


# -- v1.11: engine pause --------------------------------------------------


def test_state_engine_pause_roundtrip_on_the_demo_engine(state):
    with pytest.raises(StateError, match="engine is not running"):
        state.engine_pause()
    state.engine_start(dry=True)
    try:
        paused = state.engine_pause(True)
        assert paused["running"] is True
        assert paused["paused"] is True

        resumed = state.engine_pause(False)
        assert resumed["running"] is True
        assert resumed["paused"] is False
    finally:
        state.engine_stop()
    assert state.snapshot()["engine"]["running"] is False


def test_state_engine_pause_without_device_raises(tmp_path):
    fresh = AppState(tmp_path)
    assert fresh.engine is None
    with pytest.raises(StateError, match="no device connected"):
        fresh.engine_pause()


def test_snapshot_reports_paused_manual_only_for_a_manual_hold(state):
    assert state.engine_start(dry=True)["running"] is True
    try:
        assert state.snapshot()["engine"]["paused_manual"] is False
        assert state.engine_pause(True)["paused_manual"] is True
        assert state.snapshot()["engine"]["paused_manual"] is True
        assert state.engine_pause(False)["paused_manual"] is False
    finally:
        state.engine_stop()
    assert state.snapshot()["engine"]["paused_manual"] is False


# -- v1.12: engine reset log line -----------------------------------------


def test_state_engine_reset_logs_session_reset_line(state):
    cursor = state.log.since(0)[0]
    payload = state.engine_reset()
    assert payload["ticks"] == 0
    assert payload["taps"] == 0
    assert payload["action_counts"] == {}
    engine = state.snapshot()["engine"]
    assert engine["ticks"] == 0
    assert engine["taps"] == 0
    assert engine["action_counts"] == {}
    texts = [ev["text"] for ev in state.log.since(cursor)[1]]
    assert "session reset (counters zeroed)" in texts, texts


def _png_url() -> str:
    import base64

    import cv2
    import numpy as np

    img = np.full((40, 60, 3), 90, dtype=np.uint8)
    img[10:20, 10:30] = 255
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return "data:image/png;base64," + base64.b64encode(buf.tobytes()).decode()


def test_delete_template_reports_its_references_and_warns(state):
    cfg = state.config.to_json()
    cfg["actions"] = [
        {"name": "play", "template": "play", "threshold": 0.9, "cooldown_ms": 500},
        {"name": "gated", "template": "other", "threshold": 0.9, "cooldown_ms": 500, "gate_template": "play"},
    ]
    cfg["stop_template"] = "play"
    state.set_config(cfg)
    state.save_template("play", _png_url())
    result = state.delete_template("play")
    assert result["deleted"] == "play"
    assert result["references"] == {"actions": ["play"], "gates": ["gated"], "stop": True}
    texts = [ev["text"] for ev in state.log.since(0)[1] if "template removed" in ev["text"]]
    assert texts and "still referenced by" in texts[-1]
    assert "play" in texts[-1] and "gated" in texts[-1] and "stop template" in texts[-1]


def test_delete_template_without_references_logs_a_plain_removed_line(state):
    cfg = state.config.to_json()
    cfg["actions"] = [{"name": "play", "template": "other", "threshold": 0.9, "cooldown_ms": 500}]
    cfg["stop_template"] = ""
    state.set_config(cfg)
    state.save_template("solo", _png_url())
    result = state.delete_template("solo")
    assert result["references"] == {"actions": [], "gates": [], "stop": False}
    texts = [ev["text"] for ev in state.log.since(0)[1] if "template removed" in ev["text"]]
    assert texts[-1] == "template removed: solo.png"


def test_presets_catalogue_and_load_replace_the_live_config(tmp_path):
    from fastapi.testclient import TestClient

    from crkwraith.server import create_app
    from crkwraith.state import AppState

    state = AppState(tmp_path, demo=True)
    with TestClient(create_app(state)) as client:
        rows = client.get("/api/presets").json()
        names = {row["name"]: row for row in rows}
        assert "crk-farm" in names and names["crk-farm"]["actions"] == 13
        assert names["crk-farm"]["source"] == "bundled"
        res = client.post("/api/presets/crk-farm/load")
        assert res.status_code == 200
        assert len(res.json()["config"]["actions"]) == 13
        assert state.config.stop_template == "tickets-empty"
        assert client.post("/api/presets/not-a-preset/load").status_code == 404
        assert client.post("/api/presets/..%2Fsecrets/load").status_code in (400, 404)


def test_home_preset_shadows_the_bundled_one(tmp_path):
    from crkwraith.state import AppState

    home = tmp_path / "home"
    (home / "presets").mkdir(parents=True)
    (home / "presets" / "crk-farm.json").write_text(
        json.dumps({"tick_ms": 321, "actions": [{"name": "only", "template": "play", "threshold": 0.8}]}),
        encoding="utf-8")
    state = AppState(home, demo=True)
    rows = {row["name"]: row for row in state.list_presets()}
    assert rows["crk-farm"]["source"] == "home" and rows["crk-farm"]["actions"] == 1
    state.load_preset("crk-farm")
    assert state.config.tick_ms == 321 and len(state.config.actions) == 1


def test_rename_template_repoints_quiet_template_in_config_and_profiles(state):
    state.store.save_png("battle", _png())
    state.set_config({
        "quiet_template": "battle",
        "actions": [{"name": "a1", "template": "battle", "threshold": 0.85, "cooldown_ms": 100}],
    })
    state.save_profile("farm")
    result = state.rename_template("battle", "fight")
    assert result["repinned"] is True
    assert result["config"]["quiet_template"] == "fight"
    on_disk = json.loads(state.config_path.read_text(encoding="utf-8"))
    assert on_disk["quiet_template"] == "fight"
    farm = json.loads((state.home / "profiles" / "farm.json").read_text(encoding="utf-8"))
    assert farm["quiet_template"] == "fight"
    assert farm["actions"][0]["template"] == "fight"


def test_delete_template_rejects_an_invalid_name_with_state_error(state):
    with pytest.raises(StateError):
        state.delete_template("!!!")


def test_delete_template_warns_when_it_is_the_quiet_template(state):
    state.store.save_png("battle", _png())
    state.set_config({"quiet_template": "battle", "actions": []})
    result = state.delete_template("battle")
    assert result["deleted"] == "battle"
    texts = [ev["text"] for ev in state.log.since(0)[1] if "template removed" in ev["text"]]
    assert texts and "quiet template" in texts[-1]
