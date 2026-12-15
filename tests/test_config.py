import json

import pytest

from crkwraith.config import ActionSpec, Config, default_config, sanitize_name


def test_sanitize_name_slugifies():
    assert sanitize_name("  Play Button!! ") == "play-button"
    assert sanitize_name("__ready__") == "ready"
    with pytest.raises(ValueError):
        sanitize_name("!!!")


def test_action_normalises_and_clamps():
    action = ActionSpec(name="Play", template="Play Button", threshold=4.2, cooldown_ms=-50, tap=[10, 20])
    out = action.normalised()
    assert out.name == "play"
    assert out.template == "play-button"
    assert out.threshold == 0.999
    assert out.cooldown_ms == 0
    assert out.tap == [10, 20]


def test_action_rejects_bad_tap_string():
    with pytest.raises(ValueError):
        ActionSpec.from_json({"name": "a", "template": "a", "tap": "not-a-point"})


def test_action_from_json_parses_tap_string():
    action = ActionSpec.from_json({"name": "a", "template": "a", "tap": "640, 360"})
    assert action.tap == [640, 360]


def test_config_from_json_roundtrip(tmp_path):
    raw = {
        "confidence": 0.9,
        "tick_ms": 500,
        "template_width": 1280,
        "actions": [
            {"name": "play", "template": "play", "threshold": 0.88, "cooldown_ms": 1200, "tap": [640, 360]},
            {"name": "ok", "template": "ok", "enabled": False},
        ],
    }
    cfg = Config.from_json(raw)
    assert [a.name for a in cfg.actions] == ["play", "ok"]
    assert cfg.actions[0].tap == [640, 360]
    assert cfg.actions[1].enabled is False

    path = tmp_path / "config" / "crk_config.json"
    cfg.save(path)
    again = Config.load(path)
    assert again.to_json() == cfg.to_json()


def test_config_rejects_duplicate_names():
    with pytest.raises(ValueError, match="duplicate"):
        Config.from_json({"actions": [
            {"name": "play", "template": "a"},
            {"name": "Play", "template": "b"},
        ]})


def test_missing_file_gives_default_outline(tmp_path):
    cfg = Config.load(tmp_path / "nope.json")
    assert cfg.actions == default_config().actions
    assert len(cfg.actions) == 6


def test_save_is_atomic_and_leaves_no_tmp(tmp_path):
    path = tmp_path / "c.json"
    Config().save(path)
    assert path.is_file()
    assert json.loads(path.read_text())["actions"] == []
    assert not (tmp_path / "c.json.tmp").exists()
