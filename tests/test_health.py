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


def test_template_quality_flags_flat_tiny_large_and_accepts_textured_crop():
    import numpy as np
    from crkwraith.quality import template_quality

    flat = np.full((40, 40, 3), 120, dtype=np.uint8)
    checker = np.zeros((32, 32, 3), dtype=np.uint8)
    checker[::2, ::2] = 255
    checker[1::2, 1::2] = 255
    tiny = np.zeros((6, 30, 3), dtype=np.uint8)
    large = np.full((400, 40, 3), 200, dtype=np.uint8)
    tiny[0, 0] = 255
    res = template_quality({"flat": flat, "checker": checker, "tiny": tiny, "large": large})
    rows = {row["name"]: row for row in res["templates"]}
    assert rows["flat"]["issues"] == ["flat", "blurry"]
    assert rows["checker"]["ok"] is True
    assert rows["tiny"]["issues"] == ["tiny"]
    assert rows["large"]["issues"] == ["large"]
    assert res["total"] == 4 and res["ok_count"] == 1 and res["ok"] is False
    assert [row["name"] for row in res["flagged"]] == ["flat", "large", "tiny"]
    clean = template_quality({"checker": checker})
    assert clean == {"templates": [rows["checker"]], "total": 1, "ok_count": 1, "flagged": [], "ok": True}
    empty = template_quality({})
    assert empty["total"] == 0 and empty["ok"] is True and empty["templates"] == []


def test_template_quality_reports_empty_array_as_issue():
    import numpy as np
    from crkwraith.quality import template_quality

    res = template_quality({"broken": np.zeros((0, 0, 3), dtype=np.uint8)})
    assert res["ok"] is False and res["flagged"][0]["issues"] == ["empty"]


def test_template_health_counts_the_quiet_template_as_referenced():
    cfg = {"quiet_template": "battle", "actions": [{"name": "play", "template": "play"}]}
    res = template_health(cfg, ["play"], {"play": "a"})
    assert res["missing"] == ["battle"]
    assert res["unused"] == []
    assert res["ok"] is False
    ok = template_health(cfg, ["play", "battle"], {"play": "a", "battle": "b"})
    assert ok["missing"] == [] and ok["unused"] == [] and ok["ok"] is True
