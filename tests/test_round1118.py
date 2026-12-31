"""crk-wraith 1.118.0: repo agent UCB exploration and the AGENTS layout check."""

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


def _stat(kind: str, wins: int, losses: int) -> dict:
    return {kind: {"wins": wins, "losses": losses, "tries": wins + losses, "last": ""}}


def _explore_memory() -> dict:
    mem = agent.empty_memory()
    mem["stats"] = _stat("fix_readme_version", 1, 2)
    return mem


# -- UCB exploration ---------------------------------------------------------


def test_exploration_bonus_zero_on_empty_memory():
    mem = agent.empty_memory()
    assert agent.EXPLORE_WEIGHT == 0.08
    assert agent.exploration_bonus("fix_gitignore", mem) == 0.0
    assert agent.exploration_bonus("fix_docs_links", mem) == 0.0


def test_exploration_bonus_untried_higher_than_tried():
    mem = agent.empty_memory()
    mem["stats"] = {"fix_gitignore": {"wins": 3, "losses": 0, "tries": 3, "last": ""}}
    tried = agent.exploration_bonus("fix_gitignore", mem)
    untried = agent.exploration_bonus("fix_docs_links", mem)
    assert tried > 0 and untried > tried
    expected_tried = round(math.sqrt(2 * math.log(4) / 4) / 2, 4)
    expected_untried = round(math.sqrt(2 * math.log(4) / 1) / 2, 4)
    assert tried == pytest.approx(expected_tried)
    assert untried == pytest.approx(expected_untried)


def test_exploration_bonus_bounded():
    mem = agent.empty_memory()
    mem["stats"] = {"fix_gitignore": {"wins": 1000, "losses": 0, "tries": 1000, "last": ""}}
    for kind in ("fix_gitignore", "fix_docs_links", "unknown_kind"):
        bonus = agent.exploration_bonus(kind, mem)
        assert 0.0 <= bonus <= 1.0
    assert agent.exploration_bonus("fix_docs_links", mem) == 1.0


def test_decide_candidates_include_explore_and_priority():
    obs = {
        "checks": [
            {"name": "requirements", "ok": False, "detail": "requirements mismatch"},
            {"name": "agents_layout", "ok": False, "detail": "missing module"},
        ],
        "version_pins": {},
    }
    mem = _explore_memory()
    mem["stats"]["fix_requirements"] = {"wins": 1, "losses": 2, "tries": 3, "last": ""}
    cands = agent.decide(obs, memory=mem)
    for cand in cands:
        assert "explore" in cand and "priority" in cand
        assert cand["explore"] == pytest.approx(agent.exploration_bonus(cand["kind"], mem))
        assert cand["priority"] == pytest.approx(round(cand["score"] + 0.08 * cand["explore"], 4))
    by_kind = {item["kind"]: item for item in cands}
    assert by_kind["fix_agents_layout"]["explore"] > by_kind["fix_requirements"]["explore"]
    assert by_kind["fix_requirements"]["priority"] > by_kind["fix_requirements"]["score"]


def test_decide_keeps_score_formula_and_sort_order():
    obs = {
        "checks": [
            {"name": "gitignore", "ok": False, "detail": "missing patterns"},
            {"name": "requirements", "ok": False, "detail": "requirements mismatch"},
            {"name": "agents_layout", "ok": False, "detail": "missing module"},
        ],
        "version_pins": {},
    }
    mem = _explore_memory()
    cands = agent.decide(obs, memory=mem)
    for cand in cands:
        assert cand["score"] == pytest.approx(agent.score_candidate(cand["base"], cand["rate"]))
    assert cands == sorted(cands, key=lambda c: (-c["score"], -c["base"], c["kind"], c["context"]))
    assert [item["kind"] for item in cands] == ["fix_requirements", "fix_agents_layout", "fix_gitignore"]


def test_run_cycle_explores_rarely_tried_kind(tmp_path):
    dst = _copy_repo(tmp_path, memory=False)
    readme = dst / "README.md"
    readme.write_text(readme.read_text(encoding="utf-8").replace(
        "version-1.124.0-ffb347", "version-1.113.0-ffb347", 1), encoding="utf-8")
    reqs = dst / "requirements.txt"
    reqs.write_text(reqs.read_text(encoding="utf-8").replace("fastapi>=0.115", "fastapi==0.1", 1),
                    encoding="utf-8")
    agent.save_memory(_explore_memory(), dst)
    report = agent.run_cycle({"skip_ci": True, "skip_tests": True, "now": "2026-12-30T12:00:00Z"}, root=dst)
    assert report["candidates"][0]["kind"] == "fix_readme_version"
    assert report["chosen"]["kind"] == "fix_requirements"
    assert report["chosen"]["score"] < report["candidates"][0]["score"]
    assert report["explored"] is True
    assert report["result"]["ok"] is True and report["result"]["changed"] is True
    assert "fastapi>=0.115" in reqs.read_text(encoding="utf-8")
    saved = agent.load_memory(dst)
    assert saved["stats"]["fix_requirements"]["wins"] == 1


def test_dry_run_explores_without_writing_or_learning(tmp_path):
    dst = _copy_repo(tmp_path, memory=False)
    readme = dst / "README.md"
    readme.write_text(readme.read_text(encoding="utf-8").replace(
        "version-1.124.0-ffb347", "version-1.113.0-ffb347", 1), encoding="utf-8")
    reqs = dst / "requirements.txt"
    original = reqs.read_text(encoding="utf-8")
    reqs.write_text(original.replace("fastapi>=0.115", "fastapi==0.1", 1), encoding="utf-8")
    mem = _explore_memory()
    agent.save_memory(mem, dst)
    before = json.dumps(agent.load_memory(dst), sort_keys=True)
    report = agent.run_cycle({"dry_run": True, "skip_ci": True, "skip_tests": True,
                              "now": "2026-12-30T12:00:00Z"}, root=dst)
    assert report["dry_run"] is True and report["result"] is None
    assert report["chosen"]["kind"] == "fix_requirements"
    assert report["explored"] is True
    assert "fastapi==0.1" in reqs.read_text(encoding="utf-8")
    assert json.dumps(agent.load_memory(dst), sort_keys=True) == before


# -- AGENTS layout check and action -----------------------------------------


def test_agents_layout_check_passes_on_repo_copy(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "agents_layout")
    assert check["ok"] is True and "all 34 package modules listed" in check["detail"]
    assert obs["summary"]["checks_total"] == 25
    assert obs["summary"]["checks_ok"] == 25 and obs["summary"]["failing"] == []


def test_agents_layout_check_catches_missing_module(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    (dst / "crkwraith" / "new_helper.py").write_text('"""Helper for the new check."""\n', encoding="utf-8")
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "agents_layout")
    assert check["ok"] is False
    assert "1 module(s) missing from AGENTS layout: new_helper.py" in check["detail"]
    assert "agents_layout" in obs["summary"]["failing"]


def test_fix_agents_layout_adds_rows_from_docstrings(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    (dst / "crkwraith" / "new_helper.py").write_text('"""Helper for the new check."""\n', encoding="utf-8")
    agents_path = dst / "AGENTS.md"
    lines = [line for line in agents_path.read_text(encoding="utf-8").splitlines()
             if not line.startswith("| `crkwraith/doctor.py` |")]
    agents_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    cand = {"kind": "fix_agents_layout", "context": "AGENTS.md", "score": 0.4}
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True
    assert "doctor.py" in res["detail"] and "new_helper.py" in res["detail"]
    text = agents_path.read_text(encoding="utf-8")
    assert "| `crkwraith/new_helper.py` | Helper for the new check |" in text
    assert "| `crkwraith/doctor.py` | Environment diagnostics:" in text
    assert _check(agent.observe(dst, {"skip_ci": True, "skip_tests": True}), "agents_layout")["ok"] is True


def test_fix_agents_layout_fails_honestly_without_agents(tmp_path):
    dst = tmp_path / "repo"
    (dst / "crkwraith").mkdir(parents=True)
    (dst / "crkwraith" / "foo.py").write_text('"""Foo module."""\n', encoding="utf-8")
    cand = {"kind": "fix_agents_layout", "context": "AGENTS.md", "score": 0.4}
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is False and res["changed"] is False
    assert "AGENTS.md is missing" in res["detail"]
    (dst / "AGENTS.md").write_text("# Empty\n", encoding="utf-8")
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is False and res["changed"] is False
    assert "could not find crkwraith rows" in res["detail"]
    ok, detail = agent._agents_layout_check(dst)
    assert ok is False and "missing from AGENTS layout" in detail


def test_fix_agents_layout_idempotent(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    cand = {"kind": "fix_agents_layout", "context": "AGENTS.md", "score": 0.4}
    clean = agent.act(cand, {}, root=dst)
    assert clean["ok"] is True and clean["changed"] is False
    assert "already lists every module" in clean["detail"]
    (dst / "crkwraith" / "one_more.py").write_text('"""One more module."""\n', encoding="utf-8")
    first = agent.act(cand, {}, root=dst)
    assert first["ok"] is True and first["changed"] is True
    second = agent.act(cand, {}, root=dst)
    assert second["ok"] is True and second["changed"] is False


def test_fix_agents_layout_dry_run_safe(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    (dst / "crkwraith" / "new_helper.py").write_text('"""Helper for the new check."""\n', encoding="utf-8")
    agents_path = dst / "AGENTS.md"
    before = agents_path.read_text(encoding="utf-8")
    cand = {"kind": "fix_agents_layout", "context": "AGENTS.md", "score": 0.4}
    dry = agent.act(cand, {"dry_run": True}, root=dst)
    assert dry["ok"] is True and dry["changed"] is True
    assert dry["detail"].startswith("would add AGENTS layout rows")
    assert "new_helper.py" in dry["detail"]
    assert agents_path.read_text(encoding="utf-8") == before
    real = agent.act(cand, {}, root=dst)
    assert real["ok"] is True and real["changed"] is True
    assert "new_helper.py" in agents_path.read_text(encoding="utf-8")


def test_decide_includes_fix_agents_layout_candidate():
    obs = {"checks": [{"name": "agents_layout", "ok": False, "detail": "1 module(s) missing from AGENTS layout: x.py"}],
           "version_pins": {}}
    cands = agent.decide(obs, memory=agent.empty_memory())
    assert [item["kind"] for item in cands] == ["fix_agents_layout"]
    cand = cands[0]
    assert cand["context"] == "AGENTS.md" and cand["base"] == 0.63
    assert cand["score"] == pytest.approx(0.63 * 0.625)
    assert cand["explore"] == 0.0
    assert cand["priority"] == pytest.approx(round(cand["score"] + 0.08 * cand["explore"], 4))
    assert cand["title"] == "fix agents layout"
    assert agent.title_for_kind("fix_agents_layout") == "fix agents layout"


def test_run_cycle_fixes_agents_layout_drift_on_copy(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    (dst / "crkwraith" / "extra_agent_module.py").write_text(
        '"""Extra module for the layout test."""\n', encoding="utf-8")
    report = agent.run_cycle({"skip_ci": True, "skip_tests": True, "now": "2026-12-30T12:00:00Z"}, root=dst)
    assert report["chosen"]["kind"] == "fix_agents_layout"
    assert report["result"]["ok"] is True and report["result"]["changed"] is True
    assert "extra_agent_module.py" in (dst / "AGENTS.md").read_text(encoding="utf-8")
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    assert _check(obs, "agents_layout")["ok"] is True
    saved = agent.load_memory(dst)
    assert saved["stats"]["fix_agents_layout"]["wins"] >= 1
    assert saved["cycles"][-1]["checks_total"] == 25
    again = agent.run_cycle({"skip_ci": True, "skip_tests": True}, root=dst)
    assert again["chosen"] is None


# -- cycles, memory and docs ------------------------------------------------


def test_quiet_cycle_records_twenty_five_checks(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    agent.save_memory(agent.empty_memory(), dst)
    report = agent.run_cycle({"skip_ci": True, "skip_tests": True, "now": "2026-12-30T12:00:00Z"}, root=dst)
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


def test_whats_new_bullets_for_1_118_0_are_short():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    entries = parse_changelog(changelog, max_versions=7, max_bullets=3)
    entry = next(e for e in entries if e["version"] == "1.118.0")
    assert len(entry["bullets"]) == 3
    for bullet in entry["bullets"]:
        first = bullet.split(". ")[0]
        assert len(first) <= 160, first
    assert entry["bullets"][0].startswith("Agent learning \u2014 ")
    assert "ucb" in entry["bullets"][0].lower()
    assert "exploration" in entry["bullets"][0].lower()
    assert "agentslayout" in entry["bullets"][1].lower() or "agents layout" in entry["bullets"][1].lower()
    assert "Tests" in entry["bullets"][2]


def test_research_note_and_docs_for_1_118_0():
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
    note = ROOT / "docs" / "research" / "round-1.118.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for needle in ("UCB", "exploration", "agents_layout", "AGENTS layout", "CREATE_NO_WINDOW",
                   "docs.python.org/3/library/math.html", "docs.python.org/3/library/ast.html",
                   "Sutton"):
        assert needle in text, needle
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for needle in ("CRK-Wraith-Setup-1.124.0.exe", "What 1.117.0 changes", "What 1.118.0 changes",
                   "What 1.124.0 changes", "docs/research/round-1.117.0.md",
                   "docs/research/round-1.118.0.md", "## Repo agent", "python -m crkwraith.agent run",
                   "--skip-tests", ".agent/memory.json", "hit rate", "1.124.0"):
        assert needle in readme, needle
    inventory = agent.count_tests(ROOT)
    row = f"| `tests/test_round1118.py` | {inventory['files']['test_round1118.py']} |"
    assert row in readme
    assert f"{inventory['total']} tests across {agent._number_word(len(inventory['files']))} files" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    for needle in ("1.124.0", "agents_layout", "fix_agents_layout", "exploration",
                   "crkwraith/agent.py", ".agent/memory.json", "python -m crkwraith.agent run"):
        assert needle in agents, needle


def test_agents_layout_ignores_init_and_main(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    modules = agent._agents_modules(dst)
    assert "__init__.py" not in modules and "__main__.py" not in modules
    assert "doctor.py" in modules and "agent.py" in modules
    rows = [line for line in (dst / "AGENTS.md").read_text(encoding="utf-8").splitlines()
            if line.startswith("| `crkwraith/")]
    assert not any("__init__.py" in line or "__main__.py" in line for line in rows)
    assert _check(agent.observe(dst, {"skip_ci": True, "skip_tests": True}), "agents_layout")["ok"] is True
