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


# -- v1.2 fields ---------------------------------------------------------


def test_post_tap_ms_is_clamped():
    assert Config(post_tap_ms=-250).normalised().post_tap_ms == 0
    assert Config(post_tap_ms=99_999).normalised().post_tap_ms == 10_000
    assert Config(post_tap_ms=0).normalised().post_tap_ms == 0
    assert Config(post_tap_ms=400).normalised().post_tap_ms == 400
    assert Config().normalised().post_tap_ms == 0


def test_stop_template_is_slugified_and_blank_disables():
    assert Config(stop_template="Ready Button!").normalised().stop_template == "ready-button"
    assert Config(stop_template="  Tickets  Out ").normalised().stop_template == "tickets-out"
    assert Config(stop_template="").normalised().stop_template == ""
    assert Config(stop_template="  ").normalised().stop_template == ""
    assert Config().normalised().stop_template == ""


def test_require_gone_roundtrips_through_json(tmp_path):
    action = ActionSpec.from_json({"name": "play", "template": "play", "require_gone": True})
    assert action.require_gone is True
    assert action.to_json()["require_gone"] is True

    cfg = Config(actions=[action]).normalised()
    assert cfg.actions[0].require_gone is True
    path = tmp_path / "config" / "crk_config.json"
    cfg.save(path)
    again = Config.load(path)
    assert again.actions[0].require_gone is True
    assert again.to_json() == cfg.to_json()

    assert ActionSpec(name="ok", template="ok").normalised().require_gone is False
    assert ActionSpec.from_json({"name": "ok", "template": "ok"}).require_gone is False


def test_config_json_roundtrip_with_v12_fields(tmp_path):
    raw = {
        "confidence": 0.9,
        "tick_ms": 500,
        "post_tap_ms": 350,
        "stop_template": "Tickets Out!",
        "actions": [
            {"name": "play", "template": "play", "require_gone": True},
            {"name": "ok", "template": "ok", "require_gone": False},
        ],
    }
    cfg = Config.from_json(raw)
    assert cfg.post_tap_ms == 350
    assert cfg.stop_template == "tickets-out"
    assert cfg.actions[0].require_gone is True
    assert cfg.actions[1].require_gone is False

    path = tmp_path / "config" / "crk_config.json"
    cfg.save(path)
    again = Config.load(path)
    assert again.to_json() == cfg.to_json()
    assert again.to_json()["post_tap_ms"] == 350
    assert again.to_json()["stop_template"] == "tickets-out"
    assert again.to_json()["actions"][0]["require_gone"] is True


def test_old_config_without_v12_keys_loads_with_defaults():
    legacy = {
        "confidence": 0.85,
        "tick_ms": 600,
        "template_width": 1280,
        "actions": [{"name": "play", "template": "play", "threshold": 0.9, "cooldown_ms": 1000}],
    }
    cfg = Config.from_json(legacy)
    assert cfg.post_tap_ms == 0
    assert cfg.stop_template == ""
    assert cfg.actions[0].require_gone is False
    payload = cfg.to_json()
    assert payload["post_tap_ms"] == 0
    assert payload["stop_template"] == ""
    assert payload["actions"][0]["require_gone"] is False


def test_stop_template_null_and_punctuation_mean_disabled():
    assert Config.from_json({"stop_template": None, "actions": []}).stop_template == ""
    assert Config.from_json({"stop_template": "!!!", "actions": []}).stop_template == ""
    assert Config.from_json({"stop_template": 0, "actions": []}).stop_template == ""


def test_post_tap_ms_null_is_zero():
    assert Config.from_json({"post_tap_ms": None, "actions": []}).post_tap_ms == 0


def test_string_booleans_in_action_json():
    off = ActionSpec.from_json({"name": "play", "template": "play", "require_gone": "false", "enabled": "false"})
    assert off.require_gone is False
    assert off.enabled is False
    on = ActionSpec.from_json({"name": "play", "template": "play", "require_gone": "true", "enabled": 1})
    assert on.require_gone is True
    assert on.enabled is True


# -- v1.3 fields ---------------------------------------------------------


def test_tap_all_roundtrips_through_json(tmp_path):
    action = ActionSpec.from_json({"name": "play", "template": "play", "tap_all": True})
    assert action.tap_all is True
    assert action.to_json()["tap_all"] is True
    assert action.normalised().tap_all is True

    cfg = Config(actions=[action]).normalised()
    assert cfg.actions[0].tap_all is True
    path = tmp_path / "config" / "crk_config.json"
    cfg.save(path)
    again = Config.load(path)
    assert again.actions[0].tap_all is True
    assert again.to_json() == cfg.to_json()

    assert ActionSpec(name="ok", template="ok").normalised().tap_all is False
    assert ActionSpec(name="ok", template="ok").to_json()["tap_all"] is False


def test_old_config_without_tap_all_key_defaults_false():
    legacy = {
        "confidence": 0.85,
        "tick_ms": 600,
        "template_width": 1280,
        "actions": [{"name": "play", "template": "play", "threshold": 0.9, "cooldown_ms": 1000}],
    }
    cfg = Config.from_json(legacy)
    assert cfg.actions[0].tap_all is False
    assert cfg.to_json()["actions"][0]["tap_all"] is False


def test_tap_all_string_booleans():
    off = ActionSpec.from_json({"name": "play", "template": "play", "tap_all": "false"})
    assert off.tap_all is False
    assert ActionSpec.from_json({"name": "a", "template": "a", "tap_all": "0"}).tap_all is False
    on = ActionSpec.from_json({"name": "play", "template": "play", "tap_all": "true"})
    assert on.tap_all is True
    assert ActionSpec.from_json({"name": "a", "template": "a", "tap_all": "TRUE"}).tap_all is True
    assert ActionSpec.from_json({"name": "a", "template": "a", "tap_all": 1}).tap_all is True


# -- v1.4 fields ---------------------------------------------------------


def test_confirm_ticks_default_is_one_in_legacy_json():
    legacy = {
        "confidence": 0.85,
        "tick_ms": 600,
        "template_width": 1280,
        "actions": [{"name": "play", "template": "play", "threshold": 0.9, "cooldown_ms": 1000}],
    }
    cfg = Config.from_json(legacy)
    assert cfg.actions[0].confirm_ticks == 1
    assert cfg.to_json()["actions"][0]["confirm_ticks"] == 1
    assert ActionSpec(name="play", template="play").confirm_ticks == 1
    assert ActionSpec.from_json({"name": "play", "template": "play"}).confirm_ticks == 1


def test_confirm_ticks_is_clamped_to_one_through_ten():
    assert ActionSpec(name="play", template="play", confirm_ticks=0).normalised().confirm_ticks == 1
    assert ActionSpec(name="play", template="play", confirm_ticks=-5).normalised().confirm_ticks == 1
    assert ActionSpec(name="play", template="play", confirm_ticks=99).normalised().confirm_ticks == 10
    assert ActionSpec(name="play", template="play", confirm_ticks=3).normalised().confirm_ticks == 3
    assert ActionSpec.from_json({"name": "play", "template": "play", "confirm_ticks": 0}).normalised().confirm_ticks == 1
    assert ActionSpec.from_json({"name": "play", "template": "play", "confirm_ticks": -5}).normalised().confirm_ticks == 1
    assert ActionSpec.from_json({"name": "play", "template": "play", "confirm_ticks": 99}).normalised().confirm_ticks == 10


def test_confirm_ticks_roundtrips_through_json_and_disk(tmp_path):
    action = ActionSpec.from_json({"name": "play", "template": "play", "confirm_ticks": 3})
    assert action.confirm_ticks == 3
    assert action.to_json()["confirm_ticks"] == 3
    assert action.normalised().confirm_ticks == 3

    cfg = Config(actions=[action]).normalised()
    assert cfg.actions[0].confirm_ticks == 3
    path = tmp_path / "config" / "crk_config.json"
    cfg.save(path)
    again = Config.load(path)
    assert again.actions[0].confirm_ticks == 3
    assert again.to_json() == cfg.to_json()
    assert again.to_json()["actions"][0]["confirm_ticks"] == 3


# -- v1.6 fields ---------------------------------------------------------


def test_match_grayscale_defaults_false_in_legacy_json():
    legacy = {
        "confidence": 0.85,
        "tick_ms": 600,
        "template_width": 1280,
        "actions": [{"name": "play", "template": "play", "threshold": 0.9, "cooldown_ms": 1000}],
    }
    cfg = Config.from_json(legacy)
    assert cfg.match_grayscale is False
    assert cfg.to_json()["match_grayscale"] is False
    assert Config().normalised().match_grayscale is False


def test_match_grayscale_string_booleans_via_from_json():
    for raw in ("true", "TRUE", "1", "yes", "on"):
        assert Config.from_json({"match_grayscale": raw, "actions": []}).match_grayscale is True
    for raw in ("false", "FALSE", "0", "no", "off", ""):
        assert Config.from_json({"match_grayscale": raw, "actions": []}).match_grayscale is False
    assert Config.from_json({"match_grayscale": 1, "actions": []}).match_grayscale is True
    assert Config.from_json({"match_grayscale": True, "actions": []}).match_grayscale is True
    assert Config.from_json({"match_grayscale": None, "actions": []}).match_grayscale is False


def test_match_grayscale_survives_normalised_and_roundtrips_through_disk(tmp_path):
    cfg = Config.from_json({"match_grayscale": True, "actions": [
        {"name": "play", "template": "play", "threshold": 0.8},
    ]})
    assert cfg.normalised().match_grayscale is True
    assert cfg.to_json()["match_grayscale"] is True

    path = tmp_path / "config" / "crk_config.json"
    cfg.save(path)
    again = Config.load(path)
    assert again.match_grayscale is True
    assert again.to_json() == cfg.to_json()
    assert again.to_json()["match_grayscale"] is True


# -- v1.7 retry/backoff fields -------------------------------------------


def test_retry_defaults_are_the_documented_values():
    raw = Config().to_json()
    assert raw["retry_base_ms"] == 1000
    assert raw["retry_max_ms"] == 15000
    assert raw["reconnect_after"] == 3
    cfg = Config().normalised()
    assert cfg.retry_base_ms == 1000
    assert cfg.retry_max_ms == 15000
    assert cfg.reconnect_after == 3


def test_retry_fields_roundtrip_through_disk(tmp_path):
    cfg = Config(retry_base_ms=250, retry_max_ms=4000, reconnect_after=5, actions=[]).normalised()
    path = tmp_path / "config" / "crk_config.json"
    cfg.save(path)
    again = Config.load(path)
    assert again.retry_base_ms == 250
    assert again.retry_max_ms == 4000
    assert again.reconnect_after == 5
    assert again.to_json() == cfg.to_json()
    assert again.to_json()["retry_base_ms"] == 250
    assert again.to_json()["retry_max_ms"] == 4000
    assert again.to_json()["reconnect_after"] == 5


def test_retry_numbers_are_clamped():
    low = Config(retry_base_ms=100, retry_max_ms=999999, reconnect_after=-5).normalised()
    assert low.retry_base_ms == 200
    assert low.retry_max_ms == 120000
    assert low.reconnect_after == 0

    high = Config(retry_base_ms=999999, retry_max_ms=999999, reconnect_after=500).normalised()
    assert high.retry_base_ms == 60000
    assert high.retry_max_ms == 120000
    assert high.reconnect_after == 100


def test_retry_max_is_raised_to_the_base_when_lower():
    cfg = Config.from_json({"retry_base_ms": 5000, "retry_max_ms": 1000, "actions": []})
    assert cfg.retry_base_ms == 5000
    assert cfg.retry_max_ms == 5000


def test_reconnect_after_zero_survives_the_whole_pipeline(tmp_path):
    cfg = Config.from_json({"reconnect_after": 0, "actions": []})
    assert cfg.reconnect_after == 0
    assert cfg.normalised().reconnect_after == 0
    assert cfg.to_json()["reconnect_after"] == 0

    path = tmp_path / "config" / "crk_config.json"
    cfg.save(path)
    assert Config.load(path).reconnect_after == 0


def test_reconnect_after_missing_or_null_falls_back_to_three():
    assert Config.from_json({"actions": []}).reconnect_after == 3
    assert Config.from_json({"reconnect_after": None, "actions": []}).reconnect_after == 3
    assert Config.from_json({"reconnect_after": True, "actions": []}).reconnect_after == 3
    assert Config.from_json({"reconnect_after": "garbage", "actions": []}).reconnect_after == 3


def test_reconnect_after_accepts_a_numeric_string():
    assert Config.from_json({"reconnect_after": "5", "actions": []}).reconnect_after == 5
    assert Config.from_json({"reconnect_after": "0", "actions": []}).reconnect_after == 0


def test_old_config_without_retry_keys_gets_defaults():
    legacy = {
        "confidence": 0.85,
        "tick_ms": 600,
        "template_width": 1280,
        "actions": [{"name": "play", "template": "play", "threshold": 0.9, "cooldown_ms": 1000}],
    }
    cfg = Config.from_json(legacy)
    assert cfg.retry_base_ms == 1000
    assert cfg.retry_max_ms == 15000
    assert cfg.reconnect_after == 3
    payload = cfg.to_json()
    assert payload["retry_base_ms"] == 1000
    assert payload["retry_max_ms"] == 15000
    assert payload["reconnect_after"] == 3


# -- max_fires ------------------------------------------------------------


def test_max_fires_defaults_to_zero_when_missing_null_or_bool():
    assert ActionSpec(name="play", template="play").max_fires == 0
    assert ActionSpec.from_json({"name": "play", "template": "play"}).max_fires == 0
    assert ActionSpec.from_json({"name": "play", "template": "play", "max_fires": None}).max_fires == 0
    assert ActionSpec.from_json({"name": "play", "template": "play", "max_fires": True}).max_fires == 0
    assert ActionSpec.from_json({"name": "play", "template": "play", "max_fires": "garbage"}).max_fires == 0


def test_max_fires_accepts_a_numeric_string():
    assert ActionSpec.from_json({"name": "play", "template": "play", "max_fires": "5"}).max_fires == 5
    assert ActionSpec.from_json({"name": "play", "template": "play", "max_fires": "0"}).max_fires == 0


def test_max_fires_is_clamped_to_zero_through_a_million():
    assert ActionSpec(name="play", template="play", max_fires=-5).normalised().max_fires == 0
    assert ActionSpec(name="play", template="play", max_fires=2_000_000).normalised().max_fires == 1_000_000
    assert ActionSpec.from_json({"name": "play", "template": "play", "max_fires": -5}).normalised().max_fires == 0
    assert ActionSpec.from_json({"name": "play", "template": "play", "max_fires": 2_000_000}).normalised().max_fires == 1_000_000
    assert ActionSpec(name="play", template="play", max_fires=7).normalised().max_fires == 7
    assert ActionSpec(name="play", template="play", max_fires=0).normalised().max_fires == 0


def test_max_fires_roundtrips_through_json_and_disk(tmp_path):
    cfg = Config.from_json({
        "actions": [{"name": "play", "template": "play", "max_fires": 5}],
    }).normalised()
    assert cfg.actions[0].max_fires == 5
    payload = cfg.to_json()
    assert payload["actions"][0]["max_fires"] == 5
    again = Config.from_json(payload).normalised()
    assert again.actions[0].max_fires == 5
    assert again.to_json() == payload

    path = tmp_path / "config" / "crk_config.json"
    cfg.save(path)
    loaded = Config.load(path)
    assert loaded.actions[0].max_fires == 5
    assert loaded.to_json() == payload


def test_old_action_without_max_fires_loads_as_zero():
    legacy = {
        "confidence": 0.85,
        "tick_ms": 600,
        "template_width": 1280,
        "actions": [{"name": "play", "template": "play", "threshold": 0.9, "cooldown_ms": 1000}],
    }
    cfg = Config.from_json(legacy)
    assert cfg.actions[0].max_fires == 0
    assert cfg.to_json()["actions"][0]["max_fires"] == 0


# -- gate_template --------------------------------------------------------


def test_gate_template_defaults_to_none_when_missing_empty_or_null():
    assert ActionSpec(name="play", template="play").gate_template is None
    assert ActionSpec(name="play", template="play", gate_template=None).normalised().gate_template is None
    assert ActionSpec(name="play", template="play", gate_template="").normalised().gate_template is None
    assert ActionSpec.from_json({"name": "play", "template": "play"}).gate_template is None
    assert ActionSpec.from_json({"name": "play", "template": "play", "gate_template": None}).gate_template is None
    assert ActionSpec.from_json({"name": "play", "template": "play", "gate_template": ""}).gate_template is None
    empty = ActionSpec.from_json({"name": "play", "template": "play", "gate_template": ""})
    assert empty.normalised().gate_template is None


def test_gate_template_is_slugified_on_normalise():
    assert ActionSpec(name="play", template="play", gate_template=" Play ").normalised().gate_template == "play"
    from_json = ActionSpec.from_json({"name": "play", "template": "play", "gate_template": "Ready Button!"})
    assert from_json.normalised().gate_template == "ready-button"
    numeric = ActionSpec.from_json({"name": "play", "template": "play", "gate_template": 5})
    assert numeric.normalised().gate_template == "5"


def test_gate_template_roundtrips_through_json_and_disk(tmp_path):
    cfg = Config.from_json({
        "actions": [
            {"name": "play", "template": "play", "gate_template": " Play "},
            {"name": "ok", "template": "ok", "gate_template": None},
        ],
    }).normalised()
    assert cfg.actions[0].gate_template == "play"
    assert cfg.actions[1].gate_template is None
    payload = cfg.to_json()
    assert payload["actions"][0]["gate_template"] == "play"
    assert payload["actions"][1]["gate_template"] is None
    again = Config.from_json(payload).normalised()
    assert again.actions[0].gate_template == "play"
    assert again.actions[1].gate_template is None
    assert again.to_json() == payload

    path = tmp_path / "config" / "crk_config.json"
    cfg.save(path)
    loaded = Config.load(path)
    assert loaded.actions[0].gate_template == "play"
    assert loaded.actions[1].gate_template is None
    assert loaded.to_json() == payload


def test_old_action_without_gate_template_loads_as_none():
    legacy = {
        "confidence": 0.85,
        "tick_ms": 600,
        "template_width": 1280,
        "actions": [{"name": "play", "template": "play", "threshold": 0.9, "cooldown_ms": 1000}],
    }
    cfg = Config.from_json(legacy)
    assert cfg.actions[0].gate_template is None
    assert cfg.to_json()["actions"][0]["gate_template"] is None


# -- auto_restart ---------------------------------------------------------


def test_auto_restart_defaults_are_false_and_zero():
    cfg = Config().normalised()
    assert cfg.auto_restart is False
    assert cfg.auto_restart_wait_s == 0
    raw = Config().to_json()
    assert raw["auto_restart"] is False
    assert raw["auto_restart_wait_s"] == 0


def test_auto_restart_missing_or_null_falls_back_to_defaults():
    for raw in ({"actions": []}, {"auto_restart": None, "auto_restart_wait_s": None, "actions": []}):
        cfg = Config.from_json(raw)
        assert cfg.auto_restart is False
        assert cfg.auto_restart_wait_s == 0
        payload = cfg.to_json()
        assert payload["auto_restart"] is False
        assert payload["auto_restart_wait_s"] == 0


def test_auto_restart_accepts_string_booleans_and_numeric_strings():
    assert Config.from_json({"auto_restart": "true", "actions": []}).auto_restart is True
    assert Config.from_json({"auto_restart": "1", "actions": []}).auto_restart is True
    assert Config.from_json({"auto_restart": "false", "actions": []}).auto_restart is False
    assert Config.from_json({"auto_restart": 1, "actions": []}).auto_restart is True
    cfg = Config.from_json({"auto_restart": True, "auto_restart_wait_s": "15", "actions": []})
    assert cfg.auto_restart is True
    assert cfg.auto_restart_wait_s == 15
    assert Config.from_json({"auto_restart_wait_s": True, "actions": []}).auto_restart_wait_s == 0
    assert Config.from_json({"auto_restart_wait_s": "garbage", "actions": []}).auto_restart_wait_s == 0


def test_auto_restart_wait_is_clamped():
    assert Config(auto_restart_wait_s=-5, actions=[]).normalised().auto_restart_wait_s == 0
    assert Config(auto_restart_wait_s=99999, actions=[]).normalised().auto_restart_wait_s == 3600
    assert Config(auto_restart_wait_s=3600, actions=[]).normalised().auto_restart_wait_s == 3600
    assert Config.from_json({"auto_restart_wait_s": -5, "actions": []}).auto_restart_wait_s == 0
    assert Config.from_json({"auto_restart_wait_s": 99999, "actions": []}).auto_restart_wait_s == 3600


def test_auto_restart_roundtrips_through_json_and_disk(tmp_path):
    cfg = Config(auto_restart=True, auto_restart_wait_s=30, actions=[]).normalised()
    payload = cfg.to_json()
    assert payload["auto_restart"] is True
    assert payload["auto_restart_wait_s"] == 30

    again = Config.from_json(payload)
    assert again.auto_restart is True
    assert again.auto_restart_wait_s == 30
    assert again.to_json() == payload

    path = tmp_path / "config" / "crk_config.json"
    cfg.save(path)
    loaded = Config.load(path)
    assert loaded.auto_restart is True
    assert loaded.auto_restart_wait_s == 30
    assert loaded.to_json() == payload


def test_old_config_without_auto_restart_keys_loads_off(tmp_path):
    legacy = {
        "confidence": 0.85,
        "tick_ms": 600,
        "template_width": 1280,
        "stop_template": "tickets-out",
        "actions": [{"name": "play", "template": "play", "threshold": 0.9, "cooldown_ms": 1000}],
    }
    cfg = Config.from_json(legacy)
    assert cfg.auto_restart is False
    assert cfg.auto_restart_wait_s == 0
    payload = cfg.to_json()
    assert payload["auto_restart"] is False
    assert payload["auto_restart_wait_s"] == 0

    path = tmp_path / "config" / "crk_config.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(legacy), encoding="utf-8")
    loaded = Config.load(path)
    assert loaded.auto_restart is False
    assert loaded.auto_restart_wait_s == 0


def test_cooldown_jitter_defaults_parses_clamps_and_roundtrips(tmp_path):
    assert ActionSpec(name="play", template="play").cooldown_jitter_pct == 0
    assert ActionSpec.from_json({"name": "play", "template": "play"}).cooldown_jitter_pct == 0
    assert ActionSpec.from_json({"name": "play", "template": "play", "cooldown_jitter_pct": None}).cooldown_jitter_pct == 0
    assert ActionSpec.from_json({"name": "play", "template": "play", "cooldown_jitter_pct": "25"}).normalised().cooldown_jitter_pct == 25
    assert ActionSpec(name="play", template="play", cooldown_jitter_pct=-5).normalised().cooldown_jitter_pct == 0
    assert ActionSpec(name="play", template="play", cooldown_jitter_pct=400).normalised().cooldown_jitter_pct == 100
    spec = ActionSpec(name="play", template="play", cooldown_ms=1000, cooldown_jitter_pct=30).normalised()
    assert spec.to_json()["cooldown_jitter_pct"] == 30
    again = ActionSpec.from_json(spec.to_json()).normalised()
    assert again.cooldown_jitter_pct == 30
    cfg = Config(actions=[spec])
    cfg.save(tmp_path / "config.json")
    loaded = Config.load(tmp_path / "config.json")
    assert loaded.actions[0].cooldown_jitter_pct == 30
def test_stuck_recovery_defaults_and_roundtrip(tmp_path):
    cfg = Config.from_json({"actions": []})
    assert cfg.stuck_after_ticks == 0
    assert cfg.recover_max == 3
    assert cfg.recover_tap is None
    payload = cfg.to_json()
    assert payload["stuck_after_ticks"] == 0
    assert payload["recover_max"] == 3
    assert payload["recover_tap"] is None

    raw = {"stuck_after_ticks": 2, "recover_max": 2, "recover_tap": "1120,640", "actions": []}
    cfg = Config.from_json(raw)
    assert cfg.stuck_after_ticks == 2 and cfg.recover_max == 2
    assert cfg.recover_tap == [1120, 640]
    again = Config.from_json(cfg.to_json())
    assert again.to_json() == cfg.to_json()

    path = tmp_path / "config" / "crk_config.json"
    cfg.save(path)
    loaded = Config.load(path)
    assert loaded.recover_tap == [1120, 640]
    assert loaded.to_json() == cfg.to_json()


def test_stuck_recovery_is_clamped_and_rejects_bad_points():
    assert Config(stuck_after_ticks=-3, actions=[]).normalised().stuck_after_ticks == 0
    assert Config(stuck_after_ticks=5000, actions=[]).normalised().stuck_after_ticks == 1000
    assert Config(recover_max=-1, actions=[]).normalised().recover_max == 0
    assert Config(recover_max=999, actions=[]).normalised().recover_max == 100
    assert Config.from_json({"stuck_after_ticks": "garbage", "recover_max": None, "actions": []}).recover_max == 3
    for bad in ([1, 2, 3], "10", "a,b"):
        try:
            Config(recover_tap=bad, actions=[]).normalised()
            raise AssertionError(f"expected ValueError for {bad!r}")
        except ValueError:
            pass
    assert Config(recover_tap="", actions=[]).normalised().recover_tap is None
    assert Config(recover_tap=" 640 , 360 ", actions=[]).normalised().recover_tap == [640, 360]


def test_quiet_template_is_sanitised_and_optional(tmp_path):
    assert Config.from_json({"actions": []}).quiet_template == ""
    assert Config.from_json({"quiet_template": "Battle Screen!", "actions": []}).quiet_template == "battle-screen"
    assert Config.from_json({"quiet_template": "...", "actions": []}).quiet_template == ""
    assert Config.from_json({"quiet_template": None, "actions": []}).quiet_template == ""
    cfg = Config(quiet_template="battle", actions=[]).normalised()
    assert cfg.to_json()["quiet_template"] == "battle"
    assert Config.from_json(cfg.to_json()).quiet_template == "battle"
    legacy = {"actions": [{"name": "play", "template": "play"}]}
    assert Config.from_json(legacy).quiet_template == ""


def test_settle_ms_roundtrip_and_clamp(tmp_path):
    assert ActionSpec(name="play", template="play").normalised().settle_ms == 0
    assert ActionSpec(name="play", template="play", settle_ms=250).normalised().to_json()["settle_ms"] == 250
    raw = {"name": "play", "template": "play", "settle_ms": 99999}
    assert ActionSpec.from_json(raw).normalised().settle_ms == 10_000
    assert ActionSpec.from_json({"name": "play", "template": "play", "settle_ms": -5}).normalised().settle_ms == 0
    assert ActionSpec.from_json({"name": "play", "template": "play", "settle_ms": None}).normalised().settle_ms == 0
    cfg = Config(actions=[ActionSpec(name="play", template="play", settle_ms=180)]).normalised()
    again = Config.from_json(cfg.to_json())
    assert again.to_json() == cfg.to_json()
    assert again.actions[0].settle_ms == 180
    path = tmp_path / "config" / "crk_config.json"
    cfg.save(path)
    assert Config.load(path).actions[0].settle_ms == 180


def test_max_failures_roundtrip_and_clamp(tmp_path):
    cfg = Config.from_json({"actions": []})
    assert cfg.max_failures == 0
    assert cfg.to_json()["max_failures"] == 0
    assert Config(max_failures=-4, actions=[]).normalised().max_failures == 0
    assert Config(max_failures=99999, actions=[]).normalised().max_failures == 10_000
    assert Config.from_json({"max_failures": "garbage", "actions": []}).max_failures == 0
    raw = {"max_failures": 5, "actions": []}
    cfg = Config.from_json(raw)
    assert cfg.max_failures == 5
    assert Config.from_json(cfg.to_json()).to_json() == cfg.to_json()
    path = tmp_path / "config" / "crk_config.json"
    cfg.save(path)
    assert Config.load(path).max_failures == 5


def test_recover_taps_sequence_roundtrip_and_limits(tmp_path):
    cfg = Config.from_json({"actions": []})
    assert cfg.recover_taps == []
    assert cfg.recovery_points() == []
    assert cfg.to_json()["recover_taps"] == []

    raw = {"recover_taps": ["1120,640", [1090, 620], {"x": 1}], "actions": []}
    try:
        Config.from_json(raw)
        raise AssertionError("expected ValueError for a bad point")
    except ValueError:
        pass

    raw = {"recover_tap": "1120,640", "recover_taps": ["1120,640", [1090, 620], "1240,660"], "actions": []}
    cfg = Config.from_json(raw)
    assert cfg.recover_taps == [[1120, 640], [1090, 620], [1240, 660]]
    assert cfg.recover_tap == [1120, 640]
    # the sequence wins over the single point; the single point still works when no sequence is set
    assert cfg.recovery_points() == [[1120, 640], [1090, 620], [1240, 660]]
    single = Config.from_json({"recover_tap": "1120,640", "actions": []})
    assert single.recovery_points() == [[1120, 640]]
    # a fifth point is dropped
    five = Config(recover_taps=[[1, 1], [2, 2], [3, 3], [4, 4], [5, 5]], actions=[]).normalised()
    assert five.recover_taps == [[1, 1], [2, 2], [3, 3], [4, 4]]
    # blank entries are ignored, a non-list is rejected
    blank = Config(recover_taps=["", "1090,620"], actions=[]).normalised()
    assert blank.recover_taps == [[1090, 620]]
    try:
        Config(recover_taps="1120,640", actions=[]).normalised()
        raise AssertionError("expected ValueError for a bare string")
    except ValueError:
        pass
    assert Config.from_json(cfg.to_json()).to_json() == cfg.to_json()
    path = tmp_path / "config" / "crk_config.json"
    cfg.save(path)
    assert Config.load(path).recover_taps == [[1120, 640], [1090, 620], [1240, 660]]


# -- scheduler, stop frame, webhook settings (1.18.0) ----------------------


def test_schedule_frame_and_webhook_defaults():
    cfg = Config().normalised()
    assert cfg.save_stop_frame is True
    assert cfg.schedule_enabled is False
    assert cfg.schedule_every_min == 60
    assert cfg.schedule_window_start == "" and cfg.schedule_window_end == ""
    assert cfg.webhook_url == ""
    assert cfg.webhook_events == ["stopped", "failure_limit", "auto_restart"]
    raw = cfg.to_json()
    assert raw["schedule_enabled"] is False and raw["schedule_every_min"] == 60
    assert raw["webhook_events"] == ["stopped", "failure_limit", "auto_restart"]
    assert raw["save_stop_frame"] is True


def test_schedule_frame_and_webhook_roundtrip_through_json_and_disk(tmp_path):
    cfg = Config(
        schedule_enabled=True, schedule_every_min=15, schedule_window_start="08:00", schedule_window_end="23:30",
        save_stop_frame=False, webhook_url=" https://discord.com/api/webhooks/123/abc ",
        webhook_events=["auto_restart", "stopped", "stopped"],
    ).normalised()
    assert cfg.schedule_every_min == 15
    assert cfg.schedule_window_start == "08:00" and cfg.schedule_window_end == "23:30"
    assert cfg.save_stop_frame is False
    assert cfg.webhook_url == "https://discord.com/api/webhooks/123/abc"
    assert cfg.webhook_events == ["stopped", "auto_restart"]      # deduped, canonical order
    again = Config.from_json(cfg.to_json())
    assert again == cfg
    path = tmp_path / "cfg.json"
    cfg.save(path)
    assert Config.load(path) == cfg


def test_schedule_fields_clamp_and_accept_strings():
    low = Config(schedule_every_min=-10, schedule_enabled="false", save_stop_frame="0").normalised()
    assert low.schedule_every_min == 5 and low.schedule_enabled is False and low.save_stop_frame is False
    high = Config(schedule_every_min=99_999, schedule_enabled="yes", save_stop_frame="true").normalised()
    assert high.schedule_every_min == 1440 and high.schedule_enabled is True and high.save_stop_frame is True
    assert Config(schedule_every_min=None).normalised().schedule_every_min == 60
    assert Config(schedule_every_min="30").normalised().schedule_every_min == 30


def test_schedule_window_validation():
    cfg = Config(schedule_window_start="08:00", schedule_window_end="23:00").normalised()
    assert (cfg.schedule_window_start, cfg.schedule_window_end) == ("08:00", "23:00")
    cfg = Config(schedule_window_start="22:00", schedule_window_end="06:00").normalised()
    assert cfg.schedule_window_end == "06:00"
    for bad in ("8:00", "24:00", "12:60", "noon", "08:00:00"):
        with pytest.raises(ValueError, match="HH:MM"):
            Config(schedule_window_start=bad, schedule_window_end="23:00").normalised()
    with pytest.raises(ValueError, match="both schedule_window_start and schedule_window_end"):
        Config(schedule_window_start="08:00").normalised()
    with pytest.raises(ValueError, match="both schedule_window_start and schedule_window_end"):
        Config(schedule_window_end="23:00").normalised()
    with pytest.raises(ValueError, match="cannot be the same"):
        Config(schedule_window_start="08:00", schedule_window_end="08:00").normalised()


def test_webhook_url_and_events_validation():
    assert Config(webhook_url="  ").normalised().webhook_url == ""
    assert Config(webhook_url=None).normalised().webhook_url == ""
    assert Config(webhook_url="http://127.0.0.1:9000/hook").normalised().webhook_url == "http://127.0.0.1:9000/hook"
    with pytest.raises(ValueError, match="http"):
        Config(webhook_url="ftp://example.test/hook").normalised()
    with pytest.raises(ValueError, match="http"):
        Config(webhook_url="discord.com/api/webhooks/x").normalised()
    with pytest.raises(ValueError, match="http"):
        Config(webhook_url="https://").normalised()
    with pytest.raises(ValueError, match="too long"):
        Config(webhook_url="https://example.test/" + "a" * 3000).normalised()
    assert Config(webhook_events=[]).normalised().webhook_events == []
    assert Config(webhook_events="failure_limit").normalised().webhook_events == ["failure_limit"]
    with pytest.raises(ValueError, match="unknown webhook event"):
        Config(webhook_events=["stopped", "exploded"]).normalised()
    with pytest.raises(ValueError, match="webhook_events must be a list"):
        Config(webhook_events=123).normalised()


def test_old_config_without_new_keys_loads_with_defaults():
    cfg = Config.from_json({"tick_ms": 500, "actions": []})
    assert cfg.schedule_enabled is False and cfg.schedule_every_min == 60
    assert cfg.schedule_window_start == "" and cfg.schedule_window_end == ""
    assert cfg.save_stop_frame is True
    assert cfg.webhook_url == "" and cfg.webhook_events == ["stopped", "failure_limit", "auto_restart"]


def test_stop_frame_keep_is_clamped_one_to_fifty():
    assert Config().normalised().stop_frame_keep == 10
    assert Config(stop_frame_keep=0).normalised().stop_frame_keep == 1
    assert Config(stop_frame_keep=-5).normalised().stop_frame_keep == 1
    assert Config(stop_frame_keep=999).normalised().stop_frame_keep == 50
    assert Config(stop_frame_keep=25).normalised().stop_frame_keep == 25


def test_tap_hold_ms_is_clamped_zero_to_3000():
    assert Config().normalised().tap_hold_ms == 0
    assert Config(tap_hold_ms=-100).normalised().tap_hold_ms == 0
    assert Config(tap_hold_ms=9999).normalised().tap_hold_ms == 3000
    assert Config(tap_hold_ms=450).normalised().tap_hold_ms == 450


def test_action_hold_ms_is_clamped_and_round_trips():
    action = ActionSpec(name="play", template="play", hold_ms=9999).normalised()
    assert action.hold_ms == 3000
    assert ActionSpec(name="play", template="play", hold_ms=-5).normalised().hold_ms == 0
    assert ActionSpec(name="play", template="play", hold_ms=420).to_json()["hold_ms"] == 420
    assert ActionSpec.from_json({"name": "play", "template": "play", "hold_ms": 700}).hold_ms == 700
    assert ActionSpec.from_json({"name": "play", "template": "play"}).hold_ms == 0


def test_schedule_days_normalises_to_sorted_unique_digits():
    assert Config().schedule_days == "1234567"
    cfg = Config.from_json({**Config().to_json(), "schedule_days": " 7,1 ,1;9 "})
    assert cfg.schedule_days == "17"
    assert Config.from_json({**Config().to_json(), "schedule_days": "xx"}).schedule_days == "1234567"
    assert Config.from_json({k: v for k, v in Config().to_json().items() if k != "schedule_days"}).schedule_days == "1234567"


def test_auto_restart_max_clamps_and_survives_json(tmp_path):
    cfg = Config(auto_restart_max=5).normalised()
    assert cfg.auto_restart_max == 5 and cfg.to_json()["auto_restart_max"] == 5
    assert Config.from_json({**cfg.to_json(), "auto_restart_max": -3}).normalised().auto_restart_max == 0
    assert Config.from_json({**cfg.to_json(), "auto_restart_max": 5000}).normalised().auto_restart_max == 1000
    assert Config.from_json({k: v for k, v in cfg.to_json().items() if k != "auto_restart_max"}).auto_restart_max == 0


def test_daily_tap_goal_clamps_and_survives_json():
    cfg = Config(daily_tap_goal=250).normalised()
    assert cfg.daily_tap_goal == 250 and cfg.to_json()["daily_tap_goal"] == 250
    assert Config.from_json({**cfg.to_json(), "daily_tap_goal": -5}).normalised().daily_tap_goal == 0
    assert Config.from_json({**cfg.to_json(), "daily_tap_goal": 9_999_999}).normalised().daily_tap_goal == 1_000_000
    assert Config.from_json({k: v for k, v in cfg.to_json().items() if k != "daily_tap_goal"}).daily_tap_goal == 0


def test_daily_tap_goal_shows_in_the_snapshot_config(tmp_path):
    from crkwraith.state import AppState

    state = AppState(tmp_path, demo=True)
    state.scheduler_stop()
    state.config = state.config.normalised()
    state.config.daily_tap_goal = 40
    assert state.snapshot()["config"]["daily_tap_goal"] == 40
    assert state.snapshot()["today"]["tap_goal"] == 40


def test_schedule_times_normalises_to_a_sorted_hhmm_list():
    cfg = Config(schedule_times="21:30, 09:00;09:00, junk").normalised()
    assert cfg.schedule_times == "09:00,21:30" and cfg.to_json()["schedule_times"] == "09:00,21:30"
    assert Config.from_json({k: v for k, v in cfg.to_json().items() if k != "schedule_times"}).schedule_times == ""
    assert Config.from_json({**cfg.to_json(), "schedule_times": "99:99"}).normalised().schedule_times == ""


def test_null_numeric_fields_fall_back_to_defaults_and_keep_actions():
    raw = Config().to_json()
    raw["actions"] = [{
        "name": "play", "template": "play", "threshold": None, "cooldown_ms": None,
        "cooldown_jitter_pct": None, "offset": None, "confirm_ticks": None, "max_fires": None,
        "settle_ms": None, "hold_ms": None, "enabled": None, "require_gone": None, "tap_all": None,
    }]
    for key in ("confidence", "tick_ms", "template_width", "tap_jitter_px", "tick_jitter_pct",
                "max_runtime_s", "idle_limit_ticks", "post_tap_ms", "tap_hold_ms", "retry_base_ms",
                "retry_max_ms", "reconnect_after", "max_failures", "auto_restart_wait_s",
                "auto_restart_max", "daily_tap_goal", "stop_frame_keep", "full_auto_rounds",
                "full_auto_daily_rounds", "schedule_every_min", "schedule_max_runs",
                "stuck_after_ticks", "recover_max", "recover_wait_ms", "recover_wait_max_ms"):
        raw[key] = None
    for key in ("fast_capture", "save_stop_frame", "full_auto_launch"):
        raw[key] = None
    raw["require_package"] = None
    cfg = Config.from_json(raw)
    defaults = Config()
    assert cfg.confidence == defaults.confidence and cfg.tick_ms == defaults.tick_ms
    assert cfg.retry_base_ms == 1000 and cfg.retry_max_ms == 15000
    assert cfg.reconnect_after == 3 and cfg.recover_max == 3
    assert cfg.stop_frame_keep == 10 and cfg.schedule_every_min == 60
    assert cfg.fast_capture is True and cfg.save_stop_frame is True and cfg.full_auto_launch is True
    assert cfg.require_package == ""
    assert len(cfg.actions) == 1
    action = cfg.actions[0]
    assert action.name == "play" and action.template == "play"
    assert action.threshold == 0.82 and action.cooldown_ms == 900
    assert action.offset == [0, 0] and action.confirm_ticks == 1 and action.enabled is True
    assert Config.from_json({"actions": None}).actions == []
