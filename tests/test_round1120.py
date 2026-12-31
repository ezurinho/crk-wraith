"""crk-wraith 1.124.0: repo agent context-aware exploration and changelog note links."""

from __future__ import annotations

import json
import math
import re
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


def _context(key: str, kind: str, context: str, wins: int, losses: int, streak: int = 0) -> dict:
    return {"kind": kind, "context": context, "wins": wins, "losses": losses,
            "tries": wins + losses, "last": "", "streak": streak}


def _explore_memory() -> dict:
    mem = agent.empty_memory()
    mem["stats"] = {"fix_requirements": {"wins": 10, "losses": 0, "tries": 10, "last": ""},
                    "fix_docs_links": {"wins": 1, "losses": 0, "tries": 1, "last": ""}}
    mem["contexts"] = {
        "fix_requirements::requirements.txt": _context(
            "fix_requirements::requirements.txt", "fix_requirements", "requirements.txt", 10, 0),
        "fix_requirements::pyproject.toml": _context(
            "fix_requirements::pyproject.toml", "fix_requirements", "pyproject.toml", 1, 0),
    }
    return mem


def _remove_note_lines(dst: Path, version: str) -> str:
    path = dst / "CHANGELOG.md"
    text = path.read_text(encoding="utf-8")
    pattern = re.compile(rf"^## {re.escape(version)}\b.*?(?=^## |\Z)", re.M | re.S)
    section = pattern.search(text).group(0)
    kept = [line for line in section.splitlines() if f"round-{version}.md" not in line]
    path.write_text(text.replace(section, "\n".join(kept) + "\n", 1), encoding="utf-8")
    return text


# -- context-aware exploration -------------------------------------------------


def test_exploration_bonus_uses_context_tries():
    mem = _explore_memory()
    total = 11
    expected = round(math.sqrt(2 * math.log(total + 1) / (1 + 1)) / 2, 4)
    bonus = agent.exploration_bonus("fix_requirements", mem, "pyproject.toml")
    assert bonus == pytest.approx(expected)
    assert bonus > agent.exploration_bonus("fix_requirements", mem)


def test_exploration_bonus_falls_back_to_kind_tries():
    mem = agent.empty_memory()
    mem["stats"] = {"fix_requirements": {"wins": 10, "losses": 0, "tries": 10, "last": ""}}
    kind_only = agent.exploration_bonus("fix_requirements", mem)
    assert agent.exploration_bonus("fix_requirements", mem, "requirements.txt") == pytest.approx(kind_only)
    assert agent.exploration_bonus("fix_requirements", mem, "new-context") == pytest.approx(kind_only)


def test_exploration_bonus_rare_context_beats_tried_context():
    mem = _explore_memory()
    rare = agent.exploration_bonus("fix_requirements", mem, "pyproject.toml")
    tried = agent.exploration_bonus("fix_requirements", mem, "requirements.txt")
    kind_only = agent.exploration_bonus("fix_requirements", mem)
    assert rare > kind_only == pytest.approx(tried)
    assert 0.0 <= tried <= rare <= 1.0


def test_decide_uses_context_explore_bonus():
    obs = {"checks": [{"name": "requirements", "ok": False, "detail": "requirements mismatch"}],
           "version_pins": {}}
    mem = _explore_memory()
    mem["contexts"]["fix_requirements::requirements.txt"] = _context(
        "fix_requirements::requirements.txt", "fix_requirements", "requirements.txt", 1, 0)
    cand = agent.decide(obs, memory=mem)[0]
    expected = agent.exploration_bonus("fix_requirements", mem, "requirements.txt")
    assert cand["kind"] == "fix_requirements"
    assert cand["explore"] == pytest.approx(expected)
    assert cand["explore"] > agent.exploration_bonus("fix_requirements", mem)
    assert cand["priority"] == pytest.approx(round(cand["score"] + 0.08 * cand["explore"], 4))
    assert cand["score"] == pytest.approx(agent.score_candidate(cand["base"], cand["rate"]))


# -- changelog research note check and action ---------------------------------


def test_changelog_notes_check_passes_on_clean_repo(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "changelog_notes")
    notes = sorted(path.name for path in (dst / "docs" / "research").glob("round-*.md"))
    assert check["ok"] is True and check["detail"] == f"all {len(notes)} research notes linked from CHANGELOG"
    assert obs["summary"]["checks_total"] == 25
    assert obs["summary"]["checks_ok"] == 25 and obs["summary"]["failing"] == []


def test_changelog_notes_check_catches_missing_link(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    _remove_note_lines(dst, "1.119.0")
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "changelog_notes")
    assert check["ok"] is False and "notes not linked in CHANGELOG: 1.119.0" in check["detail"]
    assert "changelog_notes" in obs["summary"]["failing"]


def test_changelog_notes_check_catches_missing_section(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / "CHANGELOG.md"
    text = path.read_text(encoding="utf-8")
    section = re.search(r"^## 1\.119\.0\b.*?(?=^## |\Z)", text, re.M | re.S).group(0)
    path.write_text(text.replace(section, "", 1), encoding="utf-8")
    ok, detail = agent._changelog_notes_check(dst)
    assert ok is False and "1.119.0" in detail and "notes not linked in CHANGELOG" in detail


def test_fix_changelog_notes_inserts_link_and_keeps_other_lines(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    _remove_note_lines(dst, "1.119.0")
    path = dst / "CHANGELOG.md"
    before = path.read_text(encoding="utf-8")
    cand = {"kind": "fix_changelog_notes", "context": "CHANGELOG.md", "score": 0.4}
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True
    assert "linked research notes in CHANGELOG: 1.119.0" in res["detail"]
    fixed = path.read_text(encoding="utf-8")
    assert "- **Research note** \u2014 [docs/research/round-1.119.0.md](docs/research/round-1.119.0.md)." in fixed
    assert "## 1.119.0 \u2014 2026-12-30" in fixed
    assert "## 1.118.0 \u2014 2026-12-30" in fixed
    assert "`tests/test_round1119.py` adds 20 tests" in fixed
    assert fixed.endswith("\n")
    assert _check(agent.observe(dst, {"skip_ci": True, "skip_tests": True}), "changelog_notes")["ok"] is True
    assert fixed != before


def test_fix_changelog_notes_dry_run_safe(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    _remove_note_lines(dst, "1.119.0")
    path = dst / "CHANGELOG.md"
    before = path.read_text(encoding="utf-8")
    cand = {"kind": "fix_changelog_notes", "context": "CHANGELOG.md", "score": 0.4}
    dry = agent.act(cand, {"dry_run": True}, root=dst)
    assert dry["ok"] is True and dry["changed"] is True
    assert dry["detail"].startswith("would link research notes in CHANGELOG: 1.119.0")
    assert path.read_text(encoding="utf-8") == before


def test_fix_changelog_notes_fails_honestly_without_changelog(tmp_path):
    dst = tmp_path / "repo"
    (dst / "docs" / "research").mkdir(parents=True)
    (dst / "docs" / "research" / "round-1.0.0.md").write_text("# note\n", encoding="utf-8")
    cand = {"kind": "fix_changelog_notes", "context": "CHANGELOG.md", "score": 0.4}
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is False and res["changed"] is False
    assert "CHANGELOG.md is missing" in res["detail"]


def test_fix_changelog_notes_fails_honestly_without_notes(tmp_path):
    dst = tmp_path / "repo"
    dst.mkdir(parents=True)
    (dst / "CHANGELOG.md").write_text("# Changelog\n\n## 1.0.0 \u2014 2026-01-01\n\n- one line\n", encoding="utf-8")
    cand = {"kind": "fix_changelog_notes", "context": "CHANGELOG.md", "score": 0.4}
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is False and res["changed"] is False
    assert "no research notes found" in res["detail"]


def test_fix_changelog_notes_fails_honestly_when_section_missing(tmp_path):
    dst = tmp_path / "repo"
    (dst / "docs" / "research").mkdir(parents=True)
    (dst / "docs" / "research" / "round-1.0.0.md").write_text("# note\n", encoding="utf-8")
    (dst / "docs" / "research" / "round-2.0.0.md").write_text("# note\n", encoding="utf-8")
    path = dst / "CHANGELOG.md"
    path.write_text("# Changelog\n\n## 1.0.0 \u2014 2026-01-01\n\n- **Tests** \u2014 [docs/research/round-1.0.0.md](docs/research/round-1.0.0.md).\n",
                    encoding="utf-8")
    before = path.read_text(encoding="utf-8")
    cand = {"kind": "fix_changelog_notes", "context": "CHANGELOG.md", "score": 0.4}
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is False and res["changed"] is False
    assert "CHANGELOG has no section for 2.0.0" in res["detail"]
    assert path.read_text(encoding="utf-8") == before


def test_fix_changelog_notes_idempotent(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    cand = {"kind": "fix_changelog_notes", "context": "CHANGELOG.md", "score": 0.4}
    clean = agent.act(cand, {}, root=dst)
    assert clean["ok"] is True and clean["changed"] is False
    assert "every research note is linked from CHANGELOG" in clean["detail"]
    _remove_note_lines(dst, "1.119.0")
    first = agent.act(cand, {}, root=dst)
    assert first["ok"] is True and first["changed"] is True
    second = agent.act(cand, {}, root=dst)
    assert second["ok"] is True and second["changed"] is False


def test_fix_changelog_notes_fixes_multiple_sections(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    _remove_note_lines(dst, "1.119.0")
    _remove_note_lines(dst, "1.118.0")
    path = dst / "CHANGELOG.md"
    cand = {"kind": "fix_changelog_notes", "context": "CHANGELOG.md", "score": 0.4}
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True
    assert "1.118.0" in res["detail"] and "1.119.0" in res["detail"]
    fixed = path.read_text(encoding="utf-8")
    for version in ("1.118.0", "1.119.0"):
        assert f"[docs/research/round-{version}.md](docs/research/round-{version}.md)" in fixed
    assert "## 1.117.0 \u2014 2026-12-30" in fixed
    assert _check(agent.observe(dst, {"skip_ci": True, "skip_tests": True}), "changelog_notes")["ok"] is True


def test_decide_includes_fix_changelog_notes_candidate():
    obs = {"checks": [{"name": "changelog_notes", "ok": False,
                       "detail": "notes not linked in CHANGELOG: 1.85.0"}],
           "version_pins": {}}
    cands = agent.decide(obs, memory=agent.empty_memory())
    assert [item["kind"] for item in cands] == ["fix_changelog_notes"]
    cand = cands[0]
    assert cand["context"] == "CHANGELOG.md" and cand["base"] == 0.64
    assert cand["score"] == pytest.approx(0.64 * 0.625)
    assert cand["explore"] == 0.0
    assert cand["priority"] == pytest.approx(round(cand["score"] + 0.08 * cand["explore"], 4))
    assert cand["title"] == "link changelog research notes"
    assert agent.title_for_kind("fix_changelog_notes") == "link changelog research notes"


def test_run_cycle_fixes_changelog_note_drift_on_copy(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    _remove_note_lines(dst, "1.119.0")
    report = agent.run_cycle({"skip_ci": True, "skip_tests": True, "now": "2026-12-30T16:00:00Z"}, root=dst)
    assert report["chosen"]["kind"] == "fix_changelog_notes"
    assert report["result"]["ok"] is True and report["result"]["changed"] is True
    assert "1.119.0" in report["result"]["detail"]
    fixed = (dst / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "[docs/research/round-1.119.0.md](docs/research/round-1.119.0.md)" in fixed
    assert _check(agent.observe(dst, {"skip_ci": True, "skip_tests": True}), "changelog_notes")["ok"] is True
    saved = agent.load_memory(dst)
    assert saved["stats"]["fix_changelog_notes"]["wins"] >= 1
    assert saved["cycles"][-1]["checks_total"] == 25
    again = agent.run_cycle({"skip_ci": True, "skip_tests": True}, root=dst)
    assert again["chosen"] is None


# -- cycles, memory and docs ---------------------------------------------------


def test_quiet_cycle_records_twenty_five_checks(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    agent.save_memory(agent.empty_memory(), dst)
    report = agent.run_cycle({"skip_ci": True, "skip_tests": True, "now": "2026-12-30T16:00:00Z"}, root=dst)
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


def test_whats_new_bullets_for_1_120_0_are_short():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    entries = parse_changelog(changelog, max_versions=5, max_bullets=3)
    entry = next(e for e in entries if e["version"] == "1.120.0")
    assert len(entry["bullets"]) == 3
    for bullet in entry["bullets"]:
        first = bullet.split(". ")[0]
        assert len(first) <= 160, first
    assert entry["bullets"][0].startswith("Agent learning \u2014 ")
    assert "context" in entry["bullets"][0].lower()
    assert "explor" in entry["bullets"][0].lower()
    assert "changelog" in entry["bullets"][1].lower()
    assert "Tests" in entry["bullets"][2]


def test_research_note_and_docs_for_1_120_0():
    assert __version__ == "1.124.0"
    assert 'version = "1.124.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.124.0" in changelog
    assert "Agent learning" in changelog
    assert BUNDLED[0]["version"] == "1.124.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.124.0", "1.123.0", "1.122.0", "1.121.0"]
    assert len(BUNDLED) == 12
    assert BUNDLED[7]["version"] == "1.109.0"
    assert not any(e["version"] == "1.113.0" for e in BUNDLED)
    assert any(e["version"] == "1.74.0" for e in BUNDLED)
    note = ROOT / "docs" / "research" / "round-1.120.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for needle in ("context-aware", "exploration", "changelog_notes", "fix_changelog_notes",
                   "UCB", "CREATE_NO_WINDOW", "docs.python.org/3/library/math.html",
                   "docs.python.org/3/library/datetime.html", "Sutton"):
        assert needle in text, needle
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for needle in ("CRK-Wraith-Setup-1.124.0.exe", "What 1.118.0 changes", "What 1.119.0 changes",
                   "What 1.120.0 changes", "What 1.124.0 changes",
                   "docs/research/round-1.118.0.md", "docs/research/round-1.119.0.md",
                   "docs/research/round-1.120.0.md", "docs/research/round-1.124.0.md",
                   "## Repo agent", "python -m crkwraith.agent run", "--skip-tests",
                   ".agent/memory.json", "hit rate", "1.124.0"):
        assert needle in readme, needle
    inventory = agent.count_tests(ROOT)
    row = f"| `tests/test_round1120.py` | {inventory['files']['test_round1120.py']} |"
    assert row in readme
    assert f"{inventory['total']} tests across {agent._number_word(len(inventory['files']))} files" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    for needle in ("1.124.0", "changelog_notes", "fix_changelog_notes", "exploration",
                   "crkwraith/agent.py", ".agent/memory.json", "python -m crkwraith.agent run"):
        assert needle in agents, needle
