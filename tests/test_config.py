import json

import pytest

from crkwraith.config import ActionSpec, Config, default_config, sanitize_name


def test_sanitize_name_slugifies():
    assert sanitize_name("  Play Button!! ") == "play-button"
    assert sanitize_name("__ready__") == "ready"
    with pytest.raises(ValueError):
        sanitize_name("!!!")


def test_sanitize_name_dodges_windows_device_names():
    assert sanitize_name("CON") == "con-tpl"
    assert sanitize_name("nul") == "nul-tpl"
    assert sanitize_name("com1") == "com1-tpl"
    assert sanitize_name("console") == "console"
    assert sanitize_name("lpt9") == "lpt9-tpl"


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


# -- v1.1 fields ---------------------------------------------------------


def test_v11_defaults_are_inert():
    cfg = Config().normalised()
    assert cfg.tap_jitter_px == 0
    assert cfg.tick_jitter_pct == 0
    assert cfg.fast_capture is True
    assert cfg.require_package == ""
    assert cfg.max_runtime_s == 0
    assert cfg.idle_limit_ticks == 0


def test_v11_numbers_are_clamped():
    high = Config(
        tap_jitter_px=999,
        tick_jitter_pct=500,
        max_runtime_s=10_000_000,
        idle_limit_ticks=10_000_000,
    ).normalised()
    assert high.tap_jitter_px == 64
    assert high.tick_jitter_pct == 75
    assert high.max_runtime_s == 86_400
    assert high.idle_limit_ticks <= 1_000_000

    low = Config(tap_jitter_px=-5, tick_jitter_pct=-3, max_runtime_s=-1, idle_limit_ticks=-1).normalised()
    assert low.tap_jitter_px == 0
    assert low.tick_jitter_pct == 0
    assert low.max_runtime_s == 0
    assert low.idle_limit_ticks == 0


def test_require_package_is_normalised():
    cfg = Config(require_package="  Com.Devsisters.CK  ").normalised()
    assert cfg.require_package == "com.devsisters.ck"
    assert Config(require_package="").normalised().require_package == ""
    assert Config(require_package="   ").normalised().require_package == ""
    assert Config(require_package="a1.b.2").normalised().require_package == "a1.b.2"


@pytest.mark.parametrize("bad", ["com devsisters", ".ck", "com/ck", "com.ck-1", "_com.ck", "-com.ck", "com.ck!"])
def test_invalid_require_package_raises(bad):
    with pytest.raises(ValueError, match="require_package"):
        Config(require_package=bad).normalised()


def test_roi_is_kept_and_clamped():
    kept = ActionSpec(name="play", template="play", roi=[540, 470, 200, 76]).normalised()
    assert kept.roi == [540, 470, 200, 76]

    clamped = ActionSpec(name="play", template="play", roi=[-40, -10, 99999, 99999]).normalised()
    assert clamped.roi == [0, 0, 8192, 8192]

    assert ActionSpec(name="play", template="play").normalised().roi is None
    assert ActionSpec(name="play", template="play", roi=[1, 2, 4, 4]).normalised().roi == [1, 2, 4, 4]


@pytest.mark.parametrize("bad", [[1, 2, 3], [1, 2, 3, 4, 5], [0, 0, 3, 40], [0, 0, 40, 3]])
def test_bad_roi_raises(bad):
    with pytest.raises(ValueError, match="roi"):
        ActionSpec(name="play", template="play", roi=bad).normalised()


def test_roi_from_json_requires_four_numbers():
    with pytest.raises(ValueError, match="roi"):
        ActionSpec.from_json({"name": "a", "template": "a", "roi": [1, 2, 3]})
    action = ActionSpec.from_json({"name": "a", "template": "a", "roi": [10, 20, 30, 40]})
    assert action.roi == [10, 20, 30, 40]
    assert ActionSpec.from_json({"name": "a", "template": "a"}).roi is None


def test_config_json_roundtrip_with_v11_fields(tmp_path):
    raw = {
        "confidence": 0.9,
        "tick_ms": 500,
        "template_width": 1280,
        "tap_jitter_px": 12,
        "tick_jitter_pct": 25,
        "fast_capture": False,
        "require_package": "com.devsisters.ck",
        "max_runtime_s": 3600,
        "idle_limit_ticks": 50,
        "actions": [
            {"name": "play", "template": "play", "threshold": 0.88, "cooldown_ms": 1200,
             "tap": [640, 360], "roi": [540, 470, 200, 76], "enabled": True},
            {"name": "ok", "template": "ok", "enabled": False},
        ],
    }
    cfg = Config.from_json(raw)
    assert cfg.tap_jitter_px == 12
    assert cfg.tick_jitter_pct == 25
    assert cfg.fast_capture is False
    assert cfg.require_package == "com.devsisters.ck"
    assert cfg.max_runtime_s == 3600
    assert cfg.idle_limit_ticks == 50
    assert cfg.actions[0].roi == [540, 470, 200, 76]
    assert cfg.actions[1].roi is None

    path = tmp_path / "config" / "crk_config.json"
    cfg.save(path)
    again = Config.load(path)
    assert again.to_json() == cfg.to_json()
    assert again.to_json()["tap_jitter_px"] == 12
    assert again.to_json()["actions"][0]["roi"] == [540, 470, 200, 76]


def test_old_config_without_v11_keys_loads_with_defaults():
    legacy = {
        "confidence": 0.85,
        "tick_ms": 600,
        "template_width": 1280,
        "actions": [{"name": "play", "template": "play", "threshold": 0.9, "cooldown_ms": 1000}],
    }
    cfg = Config.from_json(legacy)
    assert cfg.tap_jitter_px == 0
    assert cfg.tick_jitter_pct == 0
    assert cfg.fast_capture is True
    assert cfg.require_package == ""
    assert cfg.max_runtime_s == 0
    assert cfg.idle_limit_ticks == 0
    assert cfg.actions[0].roi is None
    assert cfg.to_json()["actions"][0]["roi"] is None


def test_bad_require_package_from_json_raises():
    with pytest.raises(ValueError, match="require_package"):
        Config.from_json({"require_package": "com.dev sisters", "actions": []})
