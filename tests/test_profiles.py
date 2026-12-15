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
