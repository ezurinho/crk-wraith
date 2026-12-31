"""crk-wraith 1.124.0: repo agent time-aware context decay and workflow hardening."""

from __future__ import annotations

import json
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


def _decay_memory(last: str) -> dict:
    mem = agent.empty_memory()
    mem["stats"] = {"fix_readme_truth": {"wins": 0, "losses": 10, "tries": 10, "last": ""}}
    mem["contexts"] = {
        "fix_readme_truth::README.md": {
            "kind": "fix_readme_truth", "context": "README.md",
            "wins": 5, "losses": 0, "tries": 5, "last": last, "streak": 0,
        },
    }
    mem["history"] = [{"ts": "2026-12-30T12:00:00Z", "kind": "fix_readme_truth", "context": "README.md",
                       "score": 0.8, "ok": True, "detail": "test"}]
    return mem


# -- time-aware context decay --------------------------------------------------


def test_context_decay_flat_for_recent_or_missing():
    history = [{"ts": "2026-12-30T12:00:00Z"}]
    assert agent._context_decay([], {"last": "2026-12-01T00:00:00Z"}) == 1.0
    assert agent._context_decay(history, {}) == 1.0
    assert agent._context_decay(history, {"last": ""}) == 1.0
    assert agent._context_decay(history, {"last": "2026-12-30T11:30:00Z"}) == 1.0
    assert agent._context_decay(history, {"last": "2026-12-30T11:00:00Z"}) == 1.0
    assert agent._context_decay(history, {"last": "2026-12-31T12:00:00Z"}) == 1.0


def test_context_decay_uses_half_life():
    assert agent.CONTEXT_HALF_LIFE_S == 86400
    assert agent.CONTEXT_MIN_AGE_S == 3600
    history = [{"ts": "2026-12-30T12:00:00Z"}]
    assert agent._context_decay(history, {"last": "2026-12-29T12:00:00Z"}) == pytest.approx(0.5)
    assert agent._context_decay(history, {"last": "2026-12-28T12:00:00Z"}) == pytest.approx(0.25)


def test_context_decay_bad_timestamps_flat():
    assert agent._context_decay([{"ts": "2026-12-30T12:00:00Z"}], {"last": "not a date"}) == 1.0
    assert agent._context_decay([], {"last": "2026-12-28T12:00:00Z"}) == 1.0
    assert agent._context_decay([{"ts": "bad"}], {"last": "2026-12-28T12:00:00Z"}) == 1.0
    assert agent._context_decay([{}], {"last": "2026-12-28T12:00:00Z"}) == 1.0


def test_old_context_gets_less_weight_in_rate():
    kind_rate = agent.laplace_rate(0, 10)
    ctx_rate = agent.laplace_rate(5, 0)
    recent = _decay_memory("2026-12-30T11:00:00Z")
    old = _decay_memory("2026-12-28T12:00:00Z")
    recent_weight = 5 / 7
    old_weight = (5 * 0.25) / (5 * 0.25 + agent.CONTEXT_PRIOR)
    assert old_weight == pytest.approx(5 / 13)
    recent_expected = recent_weight * ctx_rate + (1 - recent_weight) * kind_rate
    old_expected = old_weight * ctx_rate + (1 - old_weight) * kind_rate
    assert agent.rate("fix_readme_truth", recent, context="README.md") == pytest.approx(recent_expected)
    assert agent.rate("fix_readme_truth", old, context="README.md") == pytest.approx(old_expected)
    assert old_expected < recent_expected


def test_very_old_context_falls_back_toward_kind_rate():
    kind_rate = agent.laplace_rate(0, 10)
    very_old = _decay_memory("2026-12-20T12:00:00Z")
    recent = _decay_memory("2026-12-30T11:00:00Z")
    old_rate = agent.rate("fix_readme_truth", very_old, context="README.md")
    recent_rate = agent.rate("fix_readme_truth", recent, context="README.md")
    assert old_rate < recent_rate
    assert old_rate > kind_rate
    assert old_rate - kind_rate < 0.01


def test_decide_uses_time_aware_context_rate():
    obs = {"checks": [{"name": "readme_truth", "ok": False, "detail": "README test counts are stale"}],
           "version_pins": {}}
    mem = _decay_memory("2026-12-28T12:00:00Z")
    cands = agent.decide(obs, memory=mem)
    assert [item["kind"] for item in cands] == ["fix_readme_truth"]
    cand = cands[0]
    expected = agent.rate("fix_readme_truth", mem, context="README.md")
    assert cand["rate"] == pytest.approx(expected)
    assert cand["score"] == pytest.approx(agent.score_candidate(0.8, cand["rate"]))
    assert cand["priority"] == pytest.approx(round(cand["score"] + agent.EXPLORE_WEIGHT * cand["explore"], 4))
    recent_rate = agent.rate("fix_readme_truth", _decay_memory("2026-12-30T11:00:00Z"), context="README.md")
    assert cand["rate"] < recent_rate


# -- workflow hardening check --------------------------------------------------


def test_workflow_hardening_check_passes_on_repo_copy(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "workflow_hardening")
    assert check["ok"] is True
    assert check["detail"].startswith("all 3 workflows")
    assert obs["summary"]["checks_total"] == 25
    assert obs["summary"]["checks_ok"] == 25 and obs["summary"]["failing"] == []


def test_workflow_hardening_catches_unpinned_action(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / ".github" / "workflows" / "ci.yml"
    text = path.read_text(encoding="utf-8")
    sha = "11d5960a326750d5838078e36cf38b85af677262"
    assert f"actions/checkout@{sha}" in text
    path.write_text(text.replace(f"actions/checkout@{sha}", "actions/checkout@v4"), encoding="utf-8")
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "workflow_hardening")
    assert check["ok"] is False
    assert "ci.yml: unpinned action" in check["detail"]
    assert "actions/checkout@v4" in check["detail"]
    assert "workflow_hardening" in obs["summary"]["failing"]


def test_workflow_hardening_catches_missing_permissions(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / ".github" / "workflows" / "ci.yml"
    text = path.read_text(encoding="utf-8")
    assert "permissions:\n  contents: read\n" in text
    path.write_text(text.replace("permissions:\n  contents: read\n", ""), encoding="utf-8")
    ok, detail = agent._workflow_hardening_check(dst)
    assert ok is False and "ci.yml: missing permissions" in detail


def test_workflow_hardening_catches_pull_request_target(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / ".github" / "workflows" / "ci.yml"
    text = path.read_text(encoding="utf-8")
    assert "  pull_request:\n" in text
    path.write_text(text.replace("  pull_request:\n", "  pull_request_target:\n"), encoding="utf-8")
    ok, detail = agent._workflow_hardening_check(dst)
    assert ok is False and "ci.yml: uses pull_request_target" in detail


def test_workflow_hardening_catches_missing_timeout(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / ".github" / "workflows" / "ci.yml"
    text = path.read_text(encoding="utf-8")
    stripped = re.sub(r"^\s*timeout-minutes:.*\n", "", text, flags=re.M)
    assert stripped != text and "timeout-minutes:" not in stripped
    path.write_text(stripped, encoding="utf-8")
    ok, detail = agent._workflow_hardening_check(dst)
    assert ok is False and "ci.yml: missing timeout-minutes" in detail


def test_workflow_hardening_catches_missing_workflows(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    folder = dst / ".github" / "workflows"
    shutil.rmtree(folder)
    assert agent._workflow_hardening_check(dst) == (False, "no workflow files found")
    folder.mkdir(parents=True)
    assert agent._workflow_hardening_check(dst) == (False, "no workflow files found")


def test_workflow_hardening_allows_local_actions(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / ".github" / "workflows" / "ci.yml"
    path.write_text(path.read_text(encoding="utf-8") + "      - uses: ./local-action\n", encoding="utf-8")
    ok, detail = agent._workflow_hardening_check(dst)
    assert ok is True and detail.startswith("all 3 workflows")


def test_workflow_hardening_ignores_commented_uses(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / ".github" / "workflows" / "ci.yml"
    path.write_text(path.read_text(encoding="utf-8") + "      # uses: actions/checkout@v4\n", encoding="utf-8")
    ok, detail = agent._workflow_hardening_check(dst)
    assert ok is True and detail.startswith("all 3 workflows")


def test_workflow_hardening_is_check_only():
    obs = {"checks": [{"name": "workflow_hardening", "ok": False,
                       "detail": "ci.yml: unpinned action actions/checkout@v4"}],
           "version_pins": {}}
    assert agent.decide(obs, memory=agent.empty_memory()) == []


# -- cycles, memory and docs ---------------------------------------------------


def test_real_cycle_quiet_on_clean_repo_copy(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    report = agent.run_cycle({"skip_ci": True, "skip_tests": True, "now": "2026-12-31T00:30:00Z"}, root=dst)
    assert report["chosen"] is None and report["result"] is None
    saved = agent.load_memory(dst)
    assert saved["cycles"][-1]["checks_total"] == 25
    assert saved["cycles"][-1]["checks_ok"] == 25


def test_quiet_cycle_records_twenty_five_checks(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    agent.save_memory(agent.empty_memory(), dst)
    report = agent.run_cycle({"skip_ci": True, "skip_tests": True, "now": "2026-12-31T00:30:00Z"}, root=dst)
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


def test_whats_new_bullets_for_1_121_0_are_short():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    entries = parse_changelog(changelog, max_versions=4, max_bullets=3)
    entry = next(e for e in entries if e["version"] == "1.121.0")
    assert len(entry["bullets"]) == 3
    for bullet in entry["bullets"]:
        first = bullet.split(". ")[0]
        assert len(first) <= 160, first
    first_bullet = entry["bullets"][0]
    assert first_bullet.startswith("Agent learning \u2014 ")
    assert "context" in first_bullet.lower()
    assert "decay" in first_bullet.lower() or "half-life" in first_bullet.lower()
    assert "workflow" in entry["bullets"][1].lower()
    assert "Tests" in entry["bullets"][2]


def test_research_note_and_docs_for_1_121_0():
    assert __version__ == "1.124.0"
    assert 'version = "1.124.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.124.0" in changelog
    assert "Agent learning" in changelog
    assert BUNDLED[0]["version"] == "1.124.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.124.0", "1.123.0", "1.122.0", "1.121.0"]
    assert len(BUNDLED) == 12
    assert BUNDLED[7]["version"] == "1.109.0"
    assert not any(e["version"] == "1.114.0" for e in BUNDLED)
    assert any(e["version"] == "1.74.0" for e in BUNDLED)
    note = ROOT / "docs" / "research" / "round-1.121.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for needle in ("context", "decay", "workflow_hardening", "permissions", "pull_request_target",
                   "CONTEXT_HALF_LIFE_S", "CREATE_NO_WINDOW", "docs.python.org/3/library/math.html",
                   "datetime", "Sutton"):
        assert needle in text, needle
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for needle in ("CRK-Wraith-Setup-1.124.0.exe", "What 1.118.0 changes", "What 1.119.0 changes",
                   "What 1.120.0 changes", "What 1.121.0 changes", "What 1.124.0 changes",
                   "docs/research/round-1.118.0.md", "docs/research/round-1.119.0.md",
                   "docs/research/round-1.120.0.md", "docs/research/round-1.121.0.md",
                   "docs/research/round-1.124.0.md", "## Repo agent", "python -m crkwraith.agent run",
                   "--skip-tests", ".agent/memory.json", "hit rate", "1.124.0"):
        assert needle in readme, needle
    inventory = agent.count_tests(ROOT)
    row = f"| `tests/test_round1121.py` | {inventory['files']['test_round1121.py']} |"
    assert row in readme
    assert inventory["total"] == 1324 and len(inventory["files"]) == 82
    assert f"{inventory['total']} tests across {agent._number_word(len(inventory['files']))} files" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    for needle in ("1.124.0", "workflow_hardening", "CONTEXT_HALF_LIFE_S", "exploration",
                   "crkwraith/agent.py", ".agent/memory.json", "python -m crkwraith.agent run"):
        assert needle in agents, needle
