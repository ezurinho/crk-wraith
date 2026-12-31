"""crk-wraith 1.124.0: repo agent time-aware recency and stale test rows."""

from __future__ import annotations

import json
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

import crkwraith.agent as agent
from crkwraith import __version__
from crkwraith.changelog import BUNDLED, parse_changelog

ROOT = Path(__file__).resolve().parent.parent
COPY_DIRS = ("crkwraith", "web", "presets", "tests", "tools", "scripts", "installer", ".github")
COPY_FILES = ("README.md", "CHANGELOG.md", "AGENTS.md", "pyproject.toml", "requirements.txt",
              "run.py", "agent.py", "start.ps1", "start.bat", "start-hidden.vbs", "LICENSE", ".gitignore", ".gitattributes")


def _copy_repo(tmp_path: Path, memory: bool = True) -> Path:
    dst = tmp_path / "repo"
    for name in COPY_DIRS:
        src = ROOT / name
        if src.is_dir():
            shutil.copytree(src, dst / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache"))
    for name in COPY_FILES:
        src = ROOT / name
        if src.is_file():
            (dst / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst / name)
    docs = dst / "docs"
    (docs / "research").mkdir(parents=True, exist_ok=True)
    for src in (ROOT / "docs").glob("*.md"):
        shutil.copy2(src, docs / src.name)
    for src in (ROOT / "docs" / "research").glob("*.md"):
        shutil.copy2(src, docs / "research" / src.name)
    renders = ROOT / "docs" / "renders"
    if renders.is_dir():
        (docs / "renders").mkdir(parents=True, exist_ok=True)
        for src in renders.glob("*.png"):
            (docs / "renders" / src.name).write_bytes(b"")
    if memory and (ROOT / ".agent" / "memory.json").is_file():
        (dst / ".agent").mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / ".agent" / "memory.json", dst / ".agent" / "memory.json")
    return dst


def _check(obs: dict, name: str) -> dict:
    return next(item for item in obs["checks"] if item["name"] == name)


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _row(ts: str, ok: bool, kind: str = "fix_docs_index", context: str = "docs") -> dict:
    return {"ts": ts, "kind": kind, "context": context, "score": 0.5, "ok": ok, "detail": "x"}


def _window_rows(now: datetime | None = None, span_days: int = 2) -> list[dict]:
    now = now or datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
    start = now - timedelta(days=span_days)
    return [_row(_iso(start), False), _row(_iso(now - timedelta(days=1)), False), _row(_iso(now), True)]


# -- time-aware recency ------------------------------------------------------


def test_recency_weights_flat_for_short_span():
    now = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
    rows = [_row(_iso(now - timedelta(minutes=30)), False),
            _row(_iso(now - timedelta(minutes=10)), True),
            _row(_iso(now), True)]
    assert agent._recency_weights(rows) == [1.0, 1.0, 1.0]


def test_recency_weights_decay_old_rows():
    now = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
    rows = [_row(_iso(now - timedelta(days=2)), False),
            _row(_iso(now - timedelta(days=1)), False),
            _row(_iso(now), True)]
    weights = agent._recency_weights(rows)
    assert weights == pytest.approx([0.25, 0.5, 1.0])
    assert agent.RECENCY_HALF_LIFE_S == 86400
    assert agent.RECENCY_TIME_MIN_SPAN_S == 3600


def test_recency_weights_bad_timestamps_fall_back_flat():
    now = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
    bad = [_row(_iso(now - timedelta(days=2)), False),
           _row("not-a-date", False),
           _row(_iso(now), True)]
    assert agent._recency_weights(bad) == [1.0, 1.0, 1.0]
    missing = [_row("", False), _row("", True), _row("", True)]
    assert agent._recency_weights(missing) == [1.0, 1.0, 1.0]


def test_recent_rate_uses_half_life_decay():
    rows = _window_rows()
    recent = agent._recent_rate(rows, "fix_docs_index", "docs")
    flat = agent.laplace_rate(1, 2)
    expected = agent.laplace_rate(1.0, 0.75)
    assert recent == pytest.approx(expected)
    assert recent > flat


def test_rate_rises_with_new_wins_on_old_losses():
    now = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
    rows = [_row(_iso(now - timedelta(days=5)), False),
            _row(_iso(now - timedelta(days=2, hours=12)), False),
            _row(_iso(now), True)]
    mem = agent.empty_memory()
    mem["stats"] = {"fix_docs_index": {"wins": 1, "losses": 2, "tries": 3, "last": ""}}
    mem["history"] = rows
    recent = agent._recent_rate(mem["history"], "fix_docs_index", "docs")
    weight = agent.recency_weight(mem["history"], "fix_docs_index", "docs")
    flat = agent.laplace_rate(1, 2)
    expected = (1 - weight) * flat + weight * recent
    assert weight == pytest.approx(agent.RECENCY_WEIGHT)
    assert agent.rate("fix_docs_index", mem) == pytest.approx(expected)
    assert agent.rate("fix_docs_index", mem) > flat
    mem["history"] = [_row(item["ts"], not item["ok"]) for item in rows]
    assert agent.rate("fix_docs_index", mem) < flat


def test_recency_weight_still_boosts_streak_with_time_decay():
    now = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
    rows = [_row(_iso(now - timedelta(days=3)), False),
            _row(_iso(now - timedelta(days=2)), False),
            _row(_iso(now - timedelta(days=1, hours=12)), True),
            _row(_iso(now - timedelta(hours=12)), True),
            _row(_iso(now), True)]
    assert agent.recency_weight(rows, "fix_docs_index", "docs") == pytest.approx(agent.RECENCY_STREAK_WEIGHT)
    recent = agent._recent_rate(rows, "fix_docs_index", "docs")
    flat = agent.laplace_rate(3, 2)
    assert recent > flat


def test_recent_rate_uses_last_five_rows():
    now = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
    rows = [_row(_iso(now - timedelta(hours=2)), False)]
    rows += [_row(_iso(now - timedelta(minutes=20 - i * 4)), True) for i in range(5)]
    assert len(agent._recent_rows(rows, "fix_docs_index", "docs")) == 5
    assert agent._recent_rate(rows, "fix_docs_index", "docs") == pytest.approx(agent.laplace_rate(5, 0))


# -- stale test rows check and action ---------------------------------------


def test_stale_rows_check_passes_on_repo_copy(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "stale_test_rows")
    assert check["ok"] is True and check["detail"] == "README test table has no stale rows"
    assert obs["summary"]["checks_total"] == 25
    assert obs["summary"]["checks_ok"] == 25 and obs["summary"]["failing"] == []


def test_stale_rows_check_catches_extra_row(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    readme = dst / "README.md"
    text = readme.read_text(encoding="utf-8")
    row = "| `tests/test_deleted_old.py` | 3 | old test file |\n"
    readme.write_text(text.replace("| `tests/test_round1119.py` |", row + "| `tests/test_round1119.py` |", 1),
                      encoding="utf-8")
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "stale_test_rows")
    assert check["ok"] is False and "stale test rows: test_deleted_old.py" in check["detail"]
    assert "stale_test_rows" in obs["summary"]["failing"]


def test_fix_stale_test_rows_removes_only_stale_rows(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    readme = dst / "README.md"
    text = readme.read_text(encoding="utf-8")
    stale = "| `tests/test_deleted_old.py` | 3 | old test file |\n"
    readme.write_text(text.replace("| `tests/test_round1119.py` |", stale + "| `tests/test_round1119.py` |", 1),
                      encoding="utf-8")
    cand = {"kind": "fix_stale_test_rows", "context": "README.md", "score": 0.4}
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True
    assert "test_deleted_old.py" in res["detail"]
    fixed = readme.read_text(encoding="utf-8")
    assert stale.strip() not in fixed
    assert "| `tests/test_round1119.py` | 20 |" in fixed
    assert "| File | Tests | Covers |" in fixed
    assert _check(agent.observe(dst, {"skip_ci": True, "skip_tests": True}), "stale_test_rows")["ok"] is True


def test_fix_stale_test_rows_dry_run_safe(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    readme = dst / "README.md"
    text = readme.read_text(encoding="utf-8")
    stale = "| `tests/test_deleted_old.py` | 3 | old test file |\n"
    readme.write_text(text.replace("| `tests/test_round1119.py` |", stale + "| `tests/test_round1119.py` |", 1),
                      encoding="utf-8")
    before = readme.read_text(encoding="utf-8")
    cand = {"kind": "fix_stale_test_rows", "context": "README.md", "score": 0.4}
    dry = agent.act(cand, {"dry_run": True}, root=dst)
    assert dry["ok"] is True and dry["changed"] is True
    assert dry["detail"].startswith("would remove stale test rows")
    assert "test_deleted_old.py" in dry["detail"]
    assert readme.read_text(encoding="utf-8") == before


def test_fix_stale_test_rows_fails_honestly_without_readme(tmp_path):
    dst = tmp_path / "repo"
    (dst / "tests").mkdir(parents=True)
    (dst / "tests" / "test_one.py").write_text("def test_one():\n    assert True\n", encoding="utf-8")
    cand = {"kind": "fix_stale_test_rows", "context": "README.md", "score": 0.4}
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is False and res["changed"] is False
    assert "README.md is missing" in res["detail"]
    (dst / "README.md").write_text("# Repo\n", encoding="utf-8")
    (dst / "tests" / "test_one.py").unlink()
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is False and res["changed"] is False
    assert "no test files found" in res["detail"]


def test_fix_stale_test_rows_idempotent(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    cand = {"kind": "fix_stale_test_rows", "context": "README.md", "score": 0.4}
    clean = agent.act(cand, {}, root=dst)
    assert clean["ok"] is True and clean["changed"] is False
    assert "no stale rows" in clean["detail"]
    readme = dst / "README.md"
    text = readme.read_text(encoding="utf-8")
    readme.write_text(text + "\n| `tests/test_gone.py` | 1 | gone |\n", encoding="utf-8")
    first = agent.act(cand, {}, root=dst)
    assert first["ok"] is True and first["changed"] is True
    second = agent.act(cand, {}, root=dst)
    assert second["ok"] is True and second["changed"] is False


def test_fix_stale_test_rows_removes_multiple_rows_and_keeps_others(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    readme = dst / "README.md"
    text = readme.read_text(encoding="utf-8")
    extra = "| `tests/test_old_a.py` | 2 | old a |\n| `tests/test_old_b.py` | 4 | old b |\n"
    readme.write_text(text.replace("| `tests/test_round1119.py` |", extra + "| `tests/test_round1119.py` |", 1),
                      encoding="utf-8")
    cand = {"kind": "fix_stale_test_rows", "context": "README.md", "score": 0.4}
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True
    assert "test_old_a.py" in res["detail"] and "test_old_b.py" in res["detail"]
    fixed = readme.read_text(encoding="utf-8")
    assert "test_old_a.py" not in fixed and "test_old_b.py" not in fixed
    assert "| `tests/test_round1119.py` | 20 |" in fixed
    assert "## What 1.119.0 changes" in fixed


def test_decide_includes_fix_stale_test_rows_candidate():
    obs = {"checks": [{"name": "stale_test_rows", "ok": False,
                       "detail": "stale test rows: test_deleted_old.py"}],
           "version_pins": {}}
    cands = agent.decide(obs, memory=agent.empty_memory())
    assert [item["kind"] for item in cands] == ["fix_stale_test_rows"]
    cand = cands[0]
    assert cand["context"] == "README.md" and cand["base"] == 0.58
    assert cand["score"] == pytest.approx(0.58 * 0.625)
    assert cand["explore"] == 0.0
    assert cand["priority"] == pytest.approx(round(cand["score"] + 0.08 * cand["explore"], 4))
    assert cand["title"] == "remove stale test rows"
    assert agent.title_for_kind("fix_stale_test_rows") == "remove stale test rows"


def test_run_cycle_fixes_stale_row_drift_on_copy(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    readme = dst / "README.md"
    text = readme.read_text(encoding="utf-8")
    stale = "| `tests/test_deleted_old.py` | 3 | old test file |\n"
    readme.write_text(text.replace("| `tests/test_round1119.py` |", stale + "| `tests/test_round1119.py` |", 1),
                      encoding="utf-8")
    report = agent.run_cycle({"skip_ci": True, "skip_tests": True, "now": "2026-12-30T14:00:00Z"}, root=dst)
    assert report["chosen"]["kind"] == "fix_stale_test_rows"
    assert report["result"]["ok"] is True and report["result"]["changed"] is True
    assert "test_deleted_old.py" not in readme.read_text(encoding="utf-8")
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    assert _check(obs, "stale_test_rows")["ok"] is True
    saved = agent.load_memory(dst)
    assert saved["stats"]["fix_stale_test_rows"]["wins"] >= 1
    assert saved["cycles"][-1]["checks_total"] == 25
    again = agent.run_cycle({"skip_ci": True, "skip_tests": True}, root=dst)
    assert again["chosen"] is None


# -- cycles, memory and docs ------------------------------------------------


def test_quiet_cycle_records_twenty_five_checks(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    agent.save_memory(agent.empty_memory(), dst)
    report = agent.run_cycle({"skip_ci": True, "skip_tests": True, "now": "2026-12-30T14:00:00Z"}, root=dst)
    assert report["chosen"] is None and report["result"] is None
    saved = agent.load_memory(dst)
    assert saved["cycles"][-1]["checks_total"] == 25
    assert saved["cycles"][-1]["checks_ok"] == 25
    assert saved["cycles"][-1]["result"] == "none"
    assert report["report_line"] == "agent: nothing to do \u00b7 hit rate 0% (0/0) \u00b7 0 blocked"


def test_committed_memory_is_valid_and_compact():
    raw = json.loads((ROOT / ".agent" / "memory.json").read_text(encoding="utf-8"))
    assert agent.validate_memory(raw) == (True, "memory is valid")
    assert agent._memory_health(raw, "") == (True, "memory is valid and compact")
    cycle = raw["cycles"][-1]
    assert cycle["version"] == "1.124.0"
    assert cycle["checks_ok"] == cycle["checks_total"] == 25
    assert len(raw["history"]) <= agent.HISTORY_MAX
    assert len(raw["cycles"]) <= agent.CYCLES_MAX


def test_whats_new_bullets_for_1_119_0_are_short():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    entries = parse_changelog(changelog, max_versions=6, max_bullets=3)
    entry = next(e for e in entries if e["version"] == "1.119.0")
    assert len(entry["bullets"]) == 3
    for bullet in entry["bullets"]:
        first = bullet.split(". ")[0]
        assert len(first) <= 160, first
    assert entry["bullets"][0].startswith("Agent learning \u2014 ")
    assert "half-life" in entry["bullets"][0].lower()
    assert "stale" in entry["bullets"][1].lower() or "staletestrows" in entry["bullets"][1].lower()
    assert "Tests" in entry["bullets"][2]


def test_research_note_and_docs_for_1_119_0():
    assert __version__ == "1.124.0"
    assert 'version = "1.124.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.124.0" in changelog
    assert "Agent learning" in changelog
    assert BUNDLED[0]["version"] == "1.124.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.124.0", "1.123.0", "1.122.0", "1.121.0"]
    assert len(BUNDLED) == 12
    assert BUNDLED[7]["version"] == "1.109.0"
    assert not any(e["version"] == "1.112.0" for e in BUNDLED)
    assert any(e["version"] == "1.74.0" for e in BUNDLED)
    note = ROOT / "docs" / "research" / "round-1.119.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for needle in ("half-life", "stale_test_rows", "fix_stale_test_rows", "RECENCY_HALF_LIFE_S",
                   "CREATE_NO_WINDOW", "docs.python.org/3/library/math.html",
                   "docs.python.org/3/library/datetime.html", "Sutton"):
        assert needle in text, needle
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for needle in ("CRK-Wraith-Setup-1.124.0.exe", "What 1.118.0 changes", "What 1.119.0 changes",
                   "What 1.124.0 changes", "docs/research/round-1.118.0.md",
                   "docs/research/round-1.119.0.md", "docs/research/round-1.124.0.md",
                   "## Repo agent", "python -m crkwraith.agent run", "--skip-tests",
                   ".agent/memory.json", "hit rate", "1.124.0"):
        assert needle in readme, needle
    inventory = agent.count_tests(ROOT)
    row = f"| `tests/test_round1119.py` | {inventory['files']['test_round1119.py']} |"
    assert row in readme
    assert f"{inventory['total']} tests across {agent._number_word(len(inventory['files']))} files" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    for needle in ("1.124.0", "stale_test_rows", "fix_stale_test_rows", "RECENCY_HALF_LIFE_S",
                   "crkwraith/agent.py", ".agent/memory.json", "python -m crkwraith.agent run"):
        assert needle in agents, needle
