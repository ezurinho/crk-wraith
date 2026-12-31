"""crk-wraith 1.124.0: repo agent decayed kind exploration, gitattributes check and fix action."""

from __future__ import annotations

import json
import math
import shutil
from pathlib import Path

import pytest

import crkwraith.agent as agent
from crkwraith import __version__
from crkwraith.changelog import BUNDLED, parse_changelog

ROOT = Path(__file__).resolve().parent.parent
COPY_DIRS = ("crkwraith", "web", "presets", "tests", "tools", "scripts", "installer", ".github")
COPY_FILES = ("README.md", "CHANGELOG.md", "AGENTS.md", "pyproject.toml", "requirements.txt",
              "run.py", "agent.py", "start.ps1", "start.bat", "start-hidden.vbs", "LICENSE",
              ".gitignore", ".gitattributes")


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


def _explore_memory(last: str) -> dict:
    mem = agent.empty_memory()
    mem["stats"] = {"fix_readme_truth": {"wins": 10, "losses": 0, "tries": 10, "last": last}}
    mem["history"] = [{"ts": "2026-12-30T12:00:00Z", "kind": "other_kind", "context": "repo",
                       "score": 0.8, "ok": True, "detail": "test"}]
    return mem


def _remove_rule(path: Path, rule: str) -> str:
    text = path.read_text(encoding="utf-8")
    broken = text.replace(rule + "\n", "", 1)
    assert broken != text
    path.write_text(broken, encoding="utf-8")
    return broken


# -- gitattributes check and action --------------------------------------------


def test_gitattributes_check_passes_on_repo_copy(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "gitattributes")
    assert check["ok"] is True and check["detail"] == "gitattributes lists 8 required rules"
    assert obs["summary"]["checks_total"] == 25
    assert obs["summary"]["checks_ok"] == 25 and obs["summary"]["failing"] == []


def test_gitattributes_catches_missing_rule(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / ".gitattributes"
    _remove_rule(path, "*.py text eol=lf")
    assert agent._gitattributes_check(dst) == (False, "missing rules: *.py text eol=lf")
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "gitattributes")
    assert check["ok"] is False and "*.py text eol=lf" in check["detail"]
    assert "gitattributes" in obs["summary"]["failing"]


def test_gitattributes_catches_missing_file(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    (dst / ".gitattributes").unlink()
    assert agent._gitattributes_check(dst) == (False, ".gitattributes is missing")
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    assert _check(obs, "gitattributes")["ok"] is False


def test_gitattributes_ignores_comment_lines(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / ".gitattributes"
    path.write_text("# * text=auto eol=lf\n# *.py text eol=lf\n# *.png binary\n", encoding="utf-8")
    ok, detail = agent._gitattributes_check(dst)
    assert ok is False and "missing rules:" in detail and "* text=auto eol=lf" in detail
    cand = {"kind": "fix_gitattributes", "context": ".gitattributes", "score": 0.3}
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True
    fixed = path.read_text(encoding="utf-8")
    assert "# * text=auto eol=lf\n" in fixed
    assert "\n* text=auto eol=lf\n" in fixed
    assert agent._gitattributes_check(dst)[0] is True


def test_fix_gitattributes_adds_rule_dry_run_and_idempotent(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / ".gitattributes"
    _remove_rule(path, "*.py text eol=lf")
    cand = {"kind": "fix_gitattributes", "context": ".gitattributes", "score": 0.3}
    before = path.read_text(encoding="utf-8")
    dry = agent.act(cand, {"dry_run": True}, root=dst)
    assert dry["ok"] is True and dry["changed"] is True
    assert dry["detail"] == "would add gitattributes rules: *.py text eol=lf"
    assert path.read_text(encoding="utf-8") == before
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True
    assert res["detail"] == "added gitattributes rules: *.py text eol=lf"
    fixed = path.read_text(encoding="utf-8")
    assert fixed.endswith("*.py text eol=lf\n")
    assert fixed.count("*.py text eol=lf") == 1
    assert agent._gitattributes_check(dst)[0] is True
    again = agent.act(cand, {}, root=dst)
    assert again["ok"] is True and again["changed"] is False
    assert again["detail"] == "gitattributes already has every required rule"


def test_fix_gitattributes_creates_file_when_missing(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / ".gitattributes"
    path.unlink()
    cand = {"kind": "fix_gitattributes", "context": ".gitattributes", "score": 0.3}
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True
    assert res["detail"].startswith("added gitattributes rules: * text=auto eol=lf")
    fixed = path.read_text(encoding="utf-8")
    assert "* text=auto eol=lf\n" in fixed and "*.png binary\n" in fixed
    assert agent._gitattributes_check(dst) == (True, "gitattributes lists 8 required rules")
    again = agent.act(cand, {}, root=dst)
    assert again["ok"] is True and again["changed"] is False


def test_fix_gitattributes_fixes_multiple_rules_and_keeps_other_lines(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / ".gitattributes"
    _remove_rule(path, "*.py text eol=lf")
    _remove_rule(path, "*.png binary")
    text = path.read_text(encoding="utf-8")
    path.write_text(text + "*.md text eol=lf\n", encoding="utf-8")
    cand = {"kind": "fix_gitattributes", "context": ".gitattributes", "score": 0.3}
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True
    assert "*.py text eol=lf" in res["detail"] and "*.png binary" in res["detail"]
    fixed = path.read_text(encoding="utf-8")
    assert "*.md text eol=lf\n" in fixed
    assert fixed.endswith("*.py text eol=lf\n*.png binary\n")
    assert agent._gitattributes_check(dst)[0] is True


def test_decide_adds_fix_gitattributes_only_when_check_fails():
    failing = {"checks": [{"name": "gitattributes", "ok": False,
                           "detail": "missing rules: *.py text eol=lf"}],
               "version_pins": {}}
    cands = agent.decide(failing, memory=agent.empty_memory())
    assert [item["kind"] for item in cands] == ["fix_gitattributes"]
    cand = cands[0]
    assert cand["context"] == ".gitattributes" and cand["base"] == 0.59
    assert cand["score"] == pytest.approx(0.59 * 0.625)
    assert cand["explore"] == 0.0
    assert cand["priority"] == pytest.approx(round(cand["score"] + 0.08 * cand["explore"], 4))
    assert cand["title"] == "fix gitattributes"
    assert agent.title_for_kind("fix_gitattributes") == "fix gitattributes"
    passing = {"checks": [{"name": "gitattributes", "ok": True,
                           "detail": "gitattributes lists 8 required rules"}],
               "version_pins": {}}
    assert agent.decide(passing, memory=agent.empty_memory()) == []


def test_real_cycle_fixes_missing_gitattributes_rule_on_copy(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / ".gitattributes"
    _remove_rule(path, "*.py text eol=lf")
    report = agent.run_cycle({"skip_ci": True, "skip_tests": True, "now": "2026-12-31T04:00:00Z"}, root=dst)
    assert report["chosen"]["kind"] == "fix_gitattributes"
    assert report["result"]["ok"] is True and report["result"]["changed"] is True
    assert "*.py text eol=lf" in report["result"]["detail"]
    assert agent._gitattributes_check(dst)[0] is True
    saved = agent.load_memory(dst)
    assert saved["stats"]["fix_gitattributes"]["wins"] >= 1
    assert saved["cycles"][-1]["checks_total"] == 25
    again = agent.run_cycle({"skip_ci": True, "skip_tests": True}, root=dst)
    assert again["chosen"] is None


# -- decayed kind exploration bonus --------------------------------------------


def test_exploration_bonus_grows_for_old_kind_evidence():
    recent = _explore_memory("2026-12-30T11:00:00Z")
    old = _explore_memory("2026-12-28T12:00:00Z")
    recent_bonus = agent.exploration_bonus("fix_readme_truth", recent)
    old_bonus = agent.exploration_bonus("fix_readme_truth", old)
    assert recent_bonus == pytest.approx(round(math.sqrt(2 * math.log(11) / 11) / 2, 4))
    assert old_bonus == pytest.approx(round(math.sqrt(2 * math.log(11) / (10 * 0.25 + 1)) / 2, 4))
    assert old_bonus > recent_bonus


def test_exploration_bonus_flat_for_recent_or_missing_kind_evidence():
    recent = _explore_memory("2026-12-30T11:00:00Z")
    recent_bonus = agent.exploration_bonus("fix_readme_truth", recent)
    assert agent.exploration_bonus("fix_readme_truth", _explore_memory("")) == recent_bonus
    assert agent.exploration_bonus("fix_readme_truth", _explore_memory("not a date")) == recent_bonus
    assert agent.exploration_bonus("fix_readme_truth", _explore_memory("2026-12-31T12:00:00Z")) == recent_bonus
    no_history = _explore_memory("2026-12-28T12:00:00Z")
    no_history["history"] = []
    assert agent.exploration_bonus("fix_readme_truth", no_history) == recent_bonus


def test_exploration_bonus_flat_for_bad_or_missing_timestamps():
    recent = _explore_memory("2026-12-30T11:00:00Z")
    recent_bonus = agent.exploration_bonus("fix_readme_truth", recent)
    bad_history = _explore_memory("2026-12-28T12:00:00Z")
    bad_history["history"] = [{"ts": "bad", "kind": "other_kind", "context": "repo",
                               "score": 0.8, "ok": True, "detail": "test"}]
    assert agent.exploration_bonus("fix_readme_truth", bad_history) == recent_bonus
    missing_ts = _explore_memory("2026-12-28T12:00:00Z")
    missing_ts["history"] = [{"ts": "", "kind": "other_kind", "context": "repo",
                              "score": 0.8, "ok": True, "detail": "test"}]
    assert agent.exploration_bonus("fix_readme_truth", missing_ts) == recent_bonus


def test_exploration_bonus_very_old_kind_reaches_max():
    recent = _explore_memory("2026-12-30T11:00:00Z")
    very_old = _explore_memory("2026-12-20T12:00:00Z")
    recent_bonus = agent.exploration_bonus("fix_readme_truth", recent)
    old_bonus = agent.exploration_bonus("fix_readme_truth", very_old)
    assert old_bonus == 1.0
    assert old_bonus > recent_bonus
    assert 0.0 <= recent_bonus <= old_bonus <= 1.0


def test_exploration_bonus_context_still_uses_context_decay():
    mem = agent.empty_memory()
    mem["stats"] = {"fix_readme_truth": {"wins": 10, "losses": 0, "tries": 10,
                                         "last": "2026-12-28T12:00:00Z"}}
    mem["contexts"] = {
        "fix_readme_truth::README.md": {
            "kind": "fix_readme_truth", "context": "README.md",
            "wins": 5, "losses": 0, "tries": 5, "last": "2026-12-28T12:00:00Z", "streak": 0,
        },
    }
    mem["history"] = [{"ts": "2026-12-30T12:00:00Z", "kind": "other_kind", "context": "repo",
                       "score": 0.8, "ok": True, "detail": "test"}]
    kind_bonus = agent.exploration_bonus("fix_readme_truth", mem)
    ctx_bonus = agent.exploration_bonus("fix_readme_truth", mem, "README.md")
    assert kind_bonus == pytest.approx(round(math.sqrt(2 * math.log(11) / (10 * 0.25 + 1)) / 2, 4))
    assert ctx_bonus == pytest.approx(round(math.sqrt(2 * math.log(11) / (5 * 0.25 + 1)) / 2, 4))
    assert ctx_bonus > kind_bonus


def test_decide_uses_decayed_kind_exploration_in_priority():
    obs = {"checks": [{"name": "readme_truth", "ok": False, "detail": "README test counts are stale"}],
           "version_pins": {}}
    old = _explore_memory("2026-12-28T12:00:00Z")
    recent = _explore_memory("2026-12-30T11:00:00Z")
    old_cand = next(item for item in agent.decide(obs, memory=old) if item["kind"] == "fix_readme_truth")
    recent_cand = next(item for item in agent.decide(obs, memory=recent) if item["kind"] == "fix_readme_truth")
    assert old_cand["explore"] == pytest.approx(agent.exploration_bonus("fix_readme_truth", old))
    assert old_cand["explore"] > recent_cand["explore"]
    assert old_cand["priority"] == pytest.approx(round(old_cand["score"] + agent.EXPLORE_WEIGHT * old_cand["explore"], 4))
    assert old_cand["score"] == pytest.approx(agent.score_candidate(old_cand["base"], old_cand["rate"]))


# -- cycles, memory and docs ----------------------------------------------------


def test_quiet_cycle_records_twenty_five_checks(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    agent.save_memory(agent.empty_memory(), dst)
    report = agent.run_cycle({"skip_ci": True, "skip_tests": True, "now": "2026-12-31T04:00:00Z"}, root=dst)
    assert report["chosen"] is None and report["result"] is None
    saved = agent.load_memory(dst)
    assert saved["cycles"][-1]["checks_total"] == 25
    assert saved["cycles"][-1]["checks_ok"] == 25
    assert saved["cycles"][-1]["result"] == "none"
    assert report["report_line"] == "agent: nothing to do \u00b7 hit rate 0% (0/0) \u00b7 0 blocked"


def test_real_cycle_quiet_on_clean_repo_copy(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    report = agent.run_cycle({"skip_ci": True, "skip_tests": True, "now": "2026-12-31T04:00:00Z"}, root=dst)
    assert report["chosen"] is None and report["result"] is None
    saved = agent.load_memory(dst)
    assert saved["cycles"][-1]["checks_total"] == 25
    assert saved["cycles"][-1]["checks_ok"] == 25
    assert report["report_line"] == "agent: nothing to do \u00b7 hit rate 100% (6/6) \u00b7 0 blocked"


def test_committed_memory_is_valid_and_compact():
    raw = json.loads((ROOT / ".agent" / "memory.json").read_text(encoding="utf-8"))
    assert agent.validate_memory(raw) == (True, "memory is valid")
    assert agent._memory_health(raw, "") == (True, "memory is valid and compact")
    cycle = raw["cycles"][-1]
    assert cycle["version"] == "1.124.0"
    assert cycle["checks_ok"] == cycle["checks_total"] == 25
    assert len(raw["history"]) <= agent.HISTORY_MAX
    assert len(raw["cycles"]) <= agent.CYCLES_MAX


def test_whats_new_bullets_for_1_124_0_are_short():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    entries = parse_changelog(changelog, max_versions=1, max_bullets=3)
    assert entries[0]["version"] == "1.124.0"
    assert len(entries[0]["bullets"]) == 3
    for bullet in entries[0]["bullets"]:
        first = bullet.split(". ")[0]
        assert len(first) <= 160, first
    first_bullet = entries[0]["bullets"][0]
    assert first_bullet.startswith("Agent learning \u2014 ")
    assert "explor" in first_bullet.lower()
    assert "kind" in first_bullet.lower()
    assert "decay" in first_bullet.lower() or "half-life" in first_bullet.lower()
    assert "gitattributes" in entries[0]["bullets"][1].lower()
    assert "rules" in entries[0]["bullets"][1].lower()
    assert "Tests" in entries[0]["bullets"][2]


def test_research_note_and_docs_for_1_124_0():
    assert __version__ == "1.124.0"
    assert 'version = "1.124.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.124.0" in changelog
    assert "Agent learning" in changelog
    assert BUNDLED[0]["version"] == "1.124.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.124.0", "1.123.0", "1.122.0", "1.121.0"]
    assert len(BUNDLED) == 12
    assert BUNDLED[7]["version"] == "1.109.0"
    assert not any(e["version"] == "1.117.0" for e in BUNDLED)
    assert any(e["version"] == "1.74.0" for e in BUNDLED)
    note = ROOT / "docs" / "research" / "round-1.124.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for needle in ("gitattributes", "fix_gitattributes", "exploration", "kind", "half-life",
                   "CREATE_NO_WINDOW", "docs.python.org/3/library/math.html",
                   "git-scm.com/docs/gitattributes", "Sutton"):
        assert needle in text, needle
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for needle in ("CRK-Wraith-Setup-1.124.0.exe", "What 1.120.0 changes", "What 1.121.0 changes",
                   "What 1.122.0 changes", "What 1.123.0 changes", "What 1.124.0 changes",
                   "docs/research/round-1.120.0.md", "docs/research/round-1.121.0.md",
                   "docs/research/round-1.122.0.md", "docs/research/round-1.123.0.md",
                   "docs/research/round-1.124.0.md", "## Repo agent", "python -m crkwraith.agent run",
                   "--skip-tests", ".agent/memory.json", "hit rate", "1.124.0"):
        assert needle in readme, needle
    inventory = agent.count_tests(ROOT)
    row = f"| `tests/test_round1124.py` | {inventory['files']['test_round1124.py']} |"
    assert row in readme
    assert inventory["total"] == 1324 and len(inventory["files"]) == 82
    assert f"{inventory['total']} tests across {agent._number_word(len(inventory['files']))} files" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    for needle in ("1.124.0", "gitattributes", "fix_gitattributes", "exploration", "kind",
                   "crkwraith/agent.py", ".agent/memory.json", "python -m crkwraith.agent run"):
        assert needle in agents, needle
