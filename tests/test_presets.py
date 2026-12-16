import json
from pathlib import Path

from crkwraith.config import Config

ROOT = Path(__file__).resolve().parent.parent
FARM_PRESET = ROOT / "presets" / "crk-farm.json"


def load_preset() -> Config:
    return Config.from_json(json.loads(FARM_PRESET.read_text(encoding="utf-8")))


def test_farm_preset_loads_cleanly():
    assert FARM_PRESET.is_file()
    cfg = Config.load(FARM_PRESET)
    assert cfg.require_package == "com.devsisters.ck"
    assert cfg.post_tap_ms == 350
    assert cfg.stop_template == "tickets-empty"
    assert len(cfg.actions) == 13


def test_farm_preset_action_names_are_unique_and_complete():
    cfg = load_preset()
    names = [a.name for a in cfg.actions]
    assert len(names) == len(set(names))
    assert names == [
        "claim", "confirm", "ok", "next", "skip", "replay",
        "play", "ready", "auto", "rewards", "update", "login", "tickets-empty",
    ]


def test_farm_preset_action_flags():
    by_name = {a.name: a for a in load_preset().actions}

    assert by_name["rewards"].tap_all is True
    for name in ("replay", "play", "ready", "update", "login", "skip"):
        assert by_name[name].confirm_ticks == 2
    for name in ("claim", "confirm", "ok", "auto", "update", "login", "skip"):
        assert by_name[name].require_gone is True
    # the out-of-tickets dialog is the stop screen, not a tap target
    assert by_name["tickets-empty"].enabled is False


def test_launchers_exist():
    assert (ROOT / "start.ps1").is_file()
    assert (ROOT / "start.bat").is_file()


def test_farm_preset_actions_are_unlimited_by_default():
    # the preset predates max_fires: every action loads with the field at 0 (unlimited)
    for action in load_preset().actions:
        assert action.max_fires == 0, action.name


DAILY_PRESET = ROOT / "presets" / "crk-daily.json"


def test_daily_preset_loads_cleanly_with_schedule_and_webhook():
    assert DAILY_PRESET.is_file()
    cfg = Config.load(DAILY_PRESET)
    assert cfg.require_package == "com.devsisters.ck"
    assert cfg.stop_template == "tickets-empty" and cfg.quiet_template == "battle"
    assert cfg.schedule_enabled is True
    assert cfg.schedule_every_min == 60
    assert (cfg.schedule_window_start, cfg.schedule_window_end) == ("08:00", "23:00")
    assert cfg.webhook_url.startswith("https://discord.com/api/webhooks/")
    assert cfg.webhook_events == ["stopped", "failure_limit", "auto_restart"]
    assert cfg.save_stop_frame is True
    assert cfg.max_failures == 5
    assert cfg.auto_restart is False
    assert cfg.recover_taps == [[1120, 640], [1090, 620]]
    assert cfg.recover_tap is None
    assert cfg.stuck_after_ticks == 2 and cfg.recover_max == 2
    assert cfg.recover_wait_ms == 300 and cfg.recover_wait_max_ms == 6000
    assert cfg.max_runtime_s == 600
    names = [a.name for a in cfg.actions]
    assert len(names) == len(set(names)) == 11
    assert names == [
        "claim", "confirm", "ok", "replay", "play", "ready", "rewards",
        "update", "login", "skip", "tickets-empty",
    ]
    by_name = {a.name: a for a in cfg.actions}
    assert by_name["rewards"].tap_all is True
    assert by_name["tickets-empty"].enabled is False
    for name in ("claim", "confirm", "ok", "update", "login", "skip"):
        assert by_name[name].require_gone is True
    for name in ("update", "login", "skip"):
        assert by_name[name].confirm_ticks == 2
    # the daily preset keeps the same template names as the farm preset
    farm = json.loads(FARM_PRESET.read_text(encoding="utf-8"))
    farm_actions = {a["name"]: a["template"] for a in farm["actions"]}
    for action in cfg.to_json()["actions"]:
        assert farm_actions[action["name"]] == action["template"]
