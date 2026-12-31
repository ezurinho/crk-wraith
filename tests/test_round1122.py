"""crk-wraith 1.124.0: repo agent decayed exploration, workflow job timeouts and inline code links."""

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


def _explore_memory(last: str) -> dict:
    mem = agent.empty_memory()
    mem["stats"] = {"fix_readme_truth": {"wins": 10, "losses": 10, "tries": 20, "last": ""}}
    mem["contexts"] = {
        "fix_readme_truth::README.md": {
            "kind": "fix_readme_truth", "context": "README.md",
            "wins": 5, "losses": 0, "tries": 5, "last": last, "streak": 0,
        },
    }
    mem["history"] = [{"ts": "2026-12-30T12:00:00Z", "kind": "fix_readme_truth", "context": "README.md",
                       "score": 0.8, "ok": True, "detail": "test"}]
    return mem


def _strip_timeouts(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    broken = re.sub(r"^\s*timeout-minutes:.*\n", "", text, flags=re.M)
    path.write_text(broken, encoding="utf-8")
    return broken


# -- workflow job timeouts check and action ------------------------------------


def test_workflow_timeouts_check_passes_on_repo_copy(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "workflow_timeouts")
    assert check["ok"] is True and check["detail"] == "all 4 workflow jobs set timeout-minutes"
    assert obs["summary"]["checks_total"] == 25
    assert obs["summary"]["checks_ok"] == 25 and obs["summary"]["failing"] == []


def test_workflow_timeouts_catches_one_missing_job_timeout(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / ".github" / "workflows" / "ci.yml"
    text = path.read_text(encoding="utf-8")
    broken = text.replace("    timeout-minutes: 20\n", "", 1)
    assert broken != text
    path.write_text(broken, encoding="utf-8")
    assert agent._workflow_hardening_check(dst)[0] is True
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "workflow_timeouts")
    assert check["ok"] is False
    assert "jobs missing timeout-minutes: ci.yml:test" in check["detail"]
    assert "workflow_timeouts" in obs["summary"]["failing"]


def test_workflow_timeouts_catches_all_missing_timeouts(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / ".github" / "workflows" / "ci.yml"
    _strip_timeouts(path)
    ok, detail = agent._workflow_timeouts_check(dst)
    assert ok is False and "ci.yml:test" in detail and "ci.yml:ui" in detail
    assert agent._workflow_hardening_check(dst)[0] is False


def test_workflow_timeouts_catches_missing_workflows_and_no_jobs(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    folder = dst / ".github" / "workflows"
    shutil.rmtree(folder)
    assert agent._workflow_timeouts_check(dst) == (False, "no workflow files found")
    folder.mkdir(parents=True)
    assert agent._workflow_timeouts_check(dst) == (False, "no workflow files found")
    (folder / "ci.yml").write_text("name: x\non:\n  push:\n", encoding="utf-8")
    assert agent._workflow_timeouts_check(dst) == (False, "no workflow jobs found")


def test_fix_workflow_timeouts_adds_missing_timeout_dry_run_and_idempotent(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / ".github" / "workflows" / "ci.yml"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("    timeout-minutes: 20\n", "", 1), encoding="utf-8")
    cand = {"kind": "fix_workflow_timeouts", "context": ".github/workflows", "score": 0.3}
    before = path.read_text(encoding="utf-8")
    dry = agent.act(cand, {"dry_run": True}, root=dst)
    assert dry["ok"] is True and dry["changed"] is True
    assert dry["detail"].startswith("would add timeout-minutes to ci.yml:test")
    assert path.read_text(encoding="utf-8") == before
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True
    assert res["detail"].startswith("added timeout-minutes to ci.yml:test")
    fixed = path.read_text(encoding="utf-8")
    assert "  test:\n    timeout-minutes: 20\n    runs-on: ubuntu-latest\n" in fixed
    assert fixed.count("timeout-minutes:") == 2
    assert agent._workflow_timeouts_check(dst)[0] is True
    again = agent.act(cand, {}, root=dst)
    assert again["ok"] is True and again["changed"] is False
    assert again["detail"] == "every workflow job sets timeout-minutes"


def test_fix_workflow_timeouts_fixes_multiple_jobs_and_workflows(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    ci = dst / ".github" / "workflows" / "ci.yml"
    release = dst / ".github" / "workflows" / "release.yml"
    _strip_timeouts(ci)
    _strip_timeouts(release)
    cand = {"kind": "fix_workflow_timeouts", "context": ".github/workflows", "score": 0.3}
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True
    for needle in ("ci.yml:test", "ci.yml:ui", "release.yml:release"):
        assert needle in res["detail"]
    assert agent._workflow_timeouts_check(dst) == (True, "all 4 workflow jobs set timeout-minutes")
    assert agent._workflow_hardening_check(dst)[0] is True


def test_fix_workflow_timeouts_honest_failure_without_workflows(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    folder = dst / ".github" / "workflows"
    shutil.rmtree(folder)
    cand = {"kind": "fix_workflow_timeouts", "context": ".github/workflows", "score": 0.3}
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is False and res["changed"] is False
    assert res["detail"] == "no workflow files found"
    folder.mkdir(parents=True)
    (folder / "ci.yml").write_text("name: x\non:\n  push:\n", encoding="utf-8")
    empty = agent.act(cand, {}, root=dst)
    assert empty["ok"] is False and empty["changed"] is False
    assert empty["detail"] == "no workflow jobs found"


def test_decide_adds_fix_workflow_timeouts_only_when_check_fails():
    failing = {"checks": [{"name": "workflow_timeouts", "ok": False,
                           "detail": "jobs missing timeout-minutes: ci.yml:test"}],
               "version_pins": {}}
    cands = agent.decide(failing, memory=agent.empty_memory())
    assert [item["kind"] for item in cands] == ["fix_workflow_timeouts"]
    cand = cands[0]
    assert cand["context"] == ".github/workflows" and cand["base"] == 0.6
    assert cand["score"] == pytest.approx(0.6 * 0.625)
    assert cand["explore"] == 0.0
    assert cand["priority"] == pytest.approx(round(cand["score"] + 0.08 * cand["explore"], 4))
    assert cand["title"] == "fix workflow timeouts"
    assert agent.title_for_kind("fix_workflow_timeouts") == "fix workflow timeouts"
    passing = {"checks": [{"name": "workflow_timeouts", "ok": True,
                           "detail": "all 4 workflow jobs set timeout-minutes"}],
               "version_pins": {}}
    assert agent.decide(passing, memory=agent.empty_memory()) == []


def test_real_cycle_fixes_missing_job_timeout_on_copy(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / ".github" / "workflows" / "ci.yml"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("    timeout-minutes: 20\n", "", 1), encoding="utf-8")
    report = agent.run_cycle({"skip_ci": True, "skip_tests": True, "now": "2026-12-31T02:00:00Z"}, root=dst)
    assert report["chosen"]["kind"] == "fix_workflow_timeouts"
    assert report["result"]["ok"] is True and report["result"]["changed"] is True
    assert "ci.yml:test" in report["result"]["detail"]
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    assert _check(obs, "workflow_timeouts")["ok"] is True
    assert _check(obs, "workflow_hardening")["ok"] is True
    saved = agent.load_memory(dst)
    assert saved["stats"]["fix_workflow_timeouts"]["wins"] >= 1
    assert saved["cycles"][-1]["checks_total"] == 25
    again = agent.run_cycle({"skip_ci": True, "skip_tests": True}, root=dst)
    assert again["chosen"] is None


# -- decayed exploration bonus --------------------------------------------------


def test_exploration_bonus_grows_for_old_context_evidence():
    recent = _explore_memory("2026-12-30T11:00:00Z")
    old = _explore_memory("2026-12-28T12:00:00Z")
    recent_bonus = agent.exploration_bonus("fix_readme_truth", recent, context="README.md")
    old_bonus = agent.exploration_bonus("fix_readme_truth", old, context="README.md")
    assert recent_bonus == pytest.approx(round(math.sqrt(2 * math.log(21) / 6) / 2, 4))
    assert old_bonus == pytest.approx(round(math.sqrt(2 * math.log(21) / (5 * 0.25 + 1)) / 2, 4))
    assert old_bonus > recent_bonus


def test_exploration_bonus_flat_for_bad_or_missing_timestamps():
    recent = _explore_memory("2026-12-30T11:00:00Z")
    recent_bonus = agent.exploration_bonus("fix_readme_truth", recent, context="README.md")
    assert agent.exploration_bonus("fix_readme_truth", _explore_memory("not a date"),
                                   context="README.md") == recent_bonus
    assert agent.exploration_bonus("fix_readme_truth", _explore_memory("2026-12-31T12:00:00Z"),
                                   context="README.md") == recent_bonus
    no_history = _explore_memory("2026-12-28T12:00:00Z")
    no_history["history"] = []
    assert agent.exploration_bonus("fix_readme_truth", no_history, context="README.md") == recent_bonus
    bad_history = _explore_memory("2026-12-28T12:00:00Z")
    bad_history["history"] = [{"ts": "bad", "kind": "fix_readme_truth", "context": "README.md",
                               "score": 0.8, "ok": True, "detail": "test"}]
    assert agent.exploration_bonus("fix_readme_truth", bad_history, context="README.md") == recent_bonus


def test_exploration_bonus_very_old_context_reaches_max():
    recent = _explore_memory("2026-12-30T11:00:00Z")
    very_old = _explore_memory("2026-12-20T12:00:00Z")
    recent_bonus = agent.exploration_bonus("fix_readme_truth", recent, context="README.md")
    old_bonus = agent.exploration_bonus("fix_readme_truth", very_old, context="README.md")
    assert old_bonus == 1.0
    assert old_bonus > recent_bonus
    assert 0.0 <= recent_bonus <= old_bonus <= 1.0


def test_decide_uses_decayed_exploration_in_priority():
    obs = {"checks": [{"name": "readme_truth", "ok": False, "detail": "README test counts are stale"}],
           "version_pins": {}}
    old = _explore_memory("2026-12-28T12:00:00Z")
    recent = _explore_memory("2026-12-30T11:00:00Z")
    cand = agent.decide(obs, memory=old)[0]
    expected = agent.exploration_bonus("fix_readme_truth", old, context="README.md")
    assert cand["kind"] == "fix_readme_truth"
    assert cand["explore"] == pytest.approx(expected)
    assert cand["explore"] > agent.exploration_bonus("fix_readme_truth", recent, context="README.md")
    assert cand["priority"] == pytest.approx(round(cand["score"] + agent.EXPLORE_WEIGHT * cand["explore"], 4))
    assert cand["score"] == pytest.approx(agent.score_candidate(0.8, cand["rate"]))


# -- inline code links ----------------------------------------------------------


def test_docs_links_ignores_inline_code_links(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    readme = dst / "README.md"
    text = readme.read_text(encoding="utf-8")
    readme.write_text(text + "\nSee `[fake](docs/nope.md)` for an example.\n", encoding="utf-8")
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "docs_links")
    assert check["ok"] is True and "local markdown links resolve" in check["detail"]
    cand = {"kind": "fix_docs_links", "context": "docs_links", "score": 0.4}
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is True and res["changed"] is False
    assert "`[fake](docs/nope.md)`" in readme.read_text(encoding="utf-8")


def test_fix_docs_links_skips_inline_code_and_fixes_real_link(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    readme = dst / "README.md"
    original = readme.read_text(encoding="utf-8")
    broken = original.replace("](docs/research/round-1.122.0.md)", "](round-1.122.0.md#sources)", 1)
    assert broken != original
    readme.write_text(broken + "\nSee `[fake](docs/nope.md)` for an example.\n", encoding="utf-8")
    cand = {"kind": "fix_docs_links", "context": "docs_links", "score": 0.4}
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True
    fixed = readme.read_text(encoding="utf-8")
    assert "[docs/research/round-1.122.0.md](docs/research/round-1.122.0.md#sources)" in fixed
    assert "](round-1.122.0.md#sources)" not in fixed
    assert "`[fake](docs/nope.md)`" in fixed
    assert agent._docs_links_check(dst)[0] is True


# -- cycles, memory and docs ----------------------------------------------------


def test_real_cycle_quiet_on_clean_repo_copy(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    report = agent.run_cycle({"skip_ci": True, "skip_tests": True, "now": "2026-12-31T02:00:00Z"}, root=dst)
    assert report["chosen"] is None and report["result"] is None
    saved = agent.load_memory(dst)
    assert saved["cycles"][-1]["checks_total"] == 25
    assert saved["cycles"][-1]["checks_ok"] == 25


def test_quiet_cycle_records_twenty_five_checks(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    agent.save_memory(agent.empty_memory(), dst)
    report = agent.run_cycle({"skip_ci": True, "skip_tests": True, "now": "2026-12-31T02:00:00Z"}, root=dst)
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


def test_whats_new_bullets_for_1_122_0_are_short():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    entries = parse_changelog(changelog, max_versions=3, max_bullets=3)
    entry = next(e for e in entries if e["version"] == "1.122.0")
    assert len(entry["bullets"]) == 3
    for bullet in entry["bullets"]:
        first = bullet.split(". ")[0]
        assert len(first) <= 160, first
    first_bullet = entry["bullets"][0]
    assert first_bullet.startswith("Agent learning \u2014 ")
    assert "explor" in first_bullet.lower()
    assert "decay" in first_bullet.lower() or "half-life" in first_bullet.lower()
    assert "workflowtimeouts" in entry["bullets"][1].lower()
    assert "timeout-minutes" in entry["bullets"][1]
    assert "Tests" in entry["bullets"][2]


def test_research_note_and_docs_for_1_122_0():
    assert __version__ == "1.124.0"
    assert 'version = "1.124.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.124.0" in changelog
    assert "Agent learning" in changelog
    assert BUNDLED[0]["version"] == "1.124.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.124.0", "1.123.0", "1.122.0", "1.121.0"]
    assert len(BUNDLED) == 12
    assert BUNDLED[7]["version"] == "1.109.0"
    assert not any(e["version"] == "1.115.0" for e in BUNDLED)
    assert any(e["version"] == "1.74.0" for e in BUNDLED)
    note = ROOT / "docs" / "research" / "round-1.122.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for needle in ("exploration", "decay", "workflow_timeouts", "fix_workflow_timeouts",
                   "timeout-minutes", "inline code", "CREATE_NO_WINDOW",
                   "docs.python.org/3/library/math.html", "datetime", "Sutton",
                   "spec.commonmark.org/0.31.2/#code-spans"):
        assert needle in text, needle
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for needle in ("CRK-Wraith-Setup-1.124.0.exe", "What 1.119.0 changes", "What 1.120.0 changes",
                   "What 1.121.0 changes", "What 1.122.0 changes", "What 1.124.0 changes",
                   "docs/research/round-1.119.0.md", "docs/research/round-1.120.0.md",
                   "docs/research/round-1.121.0.md", "docs/research/round-1.122.0.md",
                   "docs/research/round-1.124.0.md", "## Repo agent", "python -m crkwraith.agent run",
                   "--skip-tests", ".agent/memory.json", "hit rate", "1.124.0"):
        assert needle in readme, needle
    inventory = agent.count_tests(ROOT)
    row = f"| `tests/test_round1122.py` | {inventory['files']['test_round1122.py']} |"
    assert row in readme
    assert inventory["total"] == 1324 and len(inventory["files"]) == 82
    assert f"{inventory['total']} tests across {agent._number_word(len(inventory['files']))} files" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    for needle in ("1.124.0", "workflow_timeouts", "fix_workflow_timeouts", "exploration",
                   "crkwraith/agent.py", ".agent/memory.json", "python -m crkwraith.agent run"):
        assert needle in agents, needle
