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
    assert len(cfg.actions) == 11


def test_farm_preset_action_names_are_unique_and_complete():
    cfg = load_preset()
    names = [a.name for a in cfg.actions]
    assert len(names) == len(set(names))
    assert names == [
        "claim", "confirm", "ok", "next", "skip", "replay",
        "play", "ready", "auto", "rewards", "tickets-empty",
    ]


def test_farm_preset_action_flags():
    by_name = {a.name: a for a in load_preset().actions}

    assert by_name["rewards"].tap_all is True
    for name in ("replay", "play", "ready"):
        assert by_name[name].confirm_ticks == 2
    for name in ("claim", "confirm", "ok", "auto"):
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
