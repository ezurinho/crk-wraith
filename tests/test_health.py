from crkwraith.health import template_health


def test_template_health_missing_unused_and_ok():
    cfg = {
        "stop_template": "stop",
        "actions": [
            {"name": "play", "template": "play", "gate_template": "gate"},
            {"name": "skip", "template": "skip"},
        ],
    }
    res = template_health(cfg, ["play", "gate", "extra"], {"play": "a", "gate": "b", "extra": "c"})
    assert res["total"] == 3
    assert res["referenced"] == 2
    assert res["missing"] == ["skip", "stop"]
    assert res["unused"] == ["extra"]
    assert res["duplicates"] == []
    assert res["ok"] is False


def test_template_health_duplicates_grouped_and_sorted():
    cfg = {"actions": [{"name": "a", "template": "a"}, {"name": "b", "template": "b"}, {"name": "c", "template": "c"}]}
    res = template_health(cfg, ["c", "b", "a", "d"], {"a": "same", "b": "same", "c": "other", "d": "same"})
    assert res["duplicates"] == [["a", "b", "d"]]
    assert res["missing"] == []
    assert res["ok"] is False


def test_template_health_clean_and_empty():
    cfg = {"stop_template": "stop", "actions": [{"name": "play", "template": "play"}]}
    res = template_health(cfg, ["play", "stop"], {"play": "1", "stop": "2"})
    assert res == {"total": 2, "referenced": 2, "missing": [], "unused": [], "duplicates": [], "ok": True}
    empty = template_health({}, [], {})
    assert empty["total"] == 0 and empty["ok"] is True
