"""crk-wraith 1.124.0: repo agent kind evidence decay, CI dependency check and fix action."""

from __future__ import annotations

import json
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
TEST_INSTALL = "pip install fastapi uvicorn numpy pytest httpx opencv-python-headless ruff"
UI_INSTALL = "pip install fastapi uvicorn numpy pytest httpx opencv-python-headless ruff playwright"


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


def _kind_memory(last: str) -> dict:
    mem = agent.empty_memory()
    mem["stats"] = {"old_kind": {"wins": 10, "losses": 0, "tries": 10, "last": last}}
    mem["history"] = [{"ts": "2026-12-30T12:00:00Z", "kind": "other_kind", "context": "repo",
                       "score": 0.8, "ok": True, "detail": "test"}]
    return mem


# -- CI dependency check and action --------------------------------------------


def test_ci_deps_check_passes_on_repo_copy(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "ci_deps")
    assert check["ok"] is True and check["detail"] == "ci.yml installs 7 pyproject deps in 2 jobs"
    assert obs["summary"]["checks_total"] == 25
    assert obs["summary"]["checks_ok"] == 25 and obs["summary"]["failing"] == []


def test_ci_deps_catches_missing_runtime_dep(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / ".github" / "workflows" / "ci.yml"
    text = path.read_text(encoding="utf-8")
    broken = text.replace(TEST_INSTALL, TEST_INSTALL.replace(" numpy", ""), 1)
    assert broken != text
    path.write_text(broken, encoding="utf-8")
    assert agent._ci_deps_check(dst) == (False, "ci.yml missing deps: test:numpy")
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "ci_deps")
    assert check["ok"] is False and "test:numpy" in check["detail"]
    assert "ci_deps" in obs["summary"]["failing"]


def test_ci_deps_catches_missing_dev_dep_in_both_jobs(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / ".github" / "workflows" / "ci.yml"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace(" httpx", ""), encoding="utf-8")
    assert agent._ci_deps_check(dst) == (False, "ci.yml missing deps: test:httpx, ui:httpx")


def test_ci_deps_catches_missing_ci_and_no_jobs_and_no_pip(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / ".github" / "workflows" / "ci.yml"
    path.unlink()
    assert agent._ci_deps_check(dst) == (False, "ci.yml is missing")
    path.write_text("name: x\non:\n  push:\n", encoding="utf-8")
    assert agent._ci_deps_check(dst) == (False, "ci.yml has no jobs")
    path.write_text("name: x\non:\n  push:\njobs:\n  test:\n    runs-on: ubuntu-latest\n", encoding="utf-8")
    assert agent._ci_deps_check(dst) == (False, "ci.yml has no pip install lines")


def test_ci_deps_ignores_env_marked_optional_deps(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    pyproject = dst / "pyproject.toml"
    text = pyproject.read_text(encoding="utf-8")
    broken = text.replace('    "numpy>=1.26",\n',
                          '    "numpy>=1.26",\n    "win-only>=1; sys_platform == \'win32\'",\n', 1)
    assert broken != text
    pyproject.write_text(broken, encoding="utf-8")
    reqs, err = agent._ci_required_deps(dst)
    assert err == "" and "win-only" not in reqs and "pywebview" not in reqs
    assert agent._ci_deps_check(dst)[0] is True


def test_fix_ci_deps_adds_missing_dep_dry_run_and_idempotent(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / ".github" / "workflows" / "ci.yml"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace(TEST_INSTALL, TEST_INSTALL.replace(" numpy", ""), 1), encoding="utf-8")
    cand = {"kind": "fix_ci_deps", "context": ".github/workflows/ci.yml", "score": 0.3}
    before = path.read_text(encoding="utf-8")
    dry = agent.act(cand, {"dry_run": True}, root=dst)
    assert dry["ok"] is True and dry["changed"] is True
    assert dry["detail"] == "would add missing CI deps: test:numpy"
    assert path.read_text(encoding="utf-8") == before
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True
    assert res["detail"] == "added missing CI deps: test:numpy"
    fixed = path.read_text(encoding="utf-8")
    assert "ruff numpy>=1.26\n" in fixed
    assert fixed.count("numpy") == 2
    assert agent._ci_deps_check(dst)[0] is True
    again = agent.act(cand, {}, root=dst)
    assert again["ok"] is True and again["changed"] is False
    assert again["detail"] == "ci.yml installs every pyproject dependency"


def test_fix_ci_deps_fixes_multiple_jobs(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / ".github" / "workflows" / "ci.yml"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace(" httpx", ""), encoding="utf-8")
    cand = {"kind": "fix_ci_deps", "context": ".github/workflows/ci.yml", "score": 0.3}
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True
    assert "test:httpx" in res["detail"] and "ui:httpx" in res["detail"]
    fixed = path.read_text(encoding="utf-8")
    assert "ruff httpx>=0.27\n" in fixed
    assert "playwright httpx>=0.27\n" in fixed
    assert agent._ci_deps_check(dst) == (True, "ci.yml installs 7 pyproject deps in 2 jobs")


def test_fix_ci_deps_honest_failure_without_ci_or_jobs_or_pip(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / ".github" / "workflows" / "ci.yml"
    path.unlink()
    cand = {"kind": "fix_ci_deps", "context": ".github/workflows/ci.yml", "score": 0.3}
    assert agent.act(cand, {}, root=dst) == {"ok": False, "changed": False, "detail": "ci.yml is missing"}
    path.write_text("name: x\non:\n  push:\n", encoding="utf-8")
    assert agent.act(cand, {}, root=dst)["detail"] == "ci.yml has no jobs"
    path.write_text("name: x\non:\n  push:\njobs:\n  test:\n    runs-on: ubuntu-latest\n", encoding="utf-8")
    assert agent.act(cand, {}, root=dst)["detail"] == "ci.yml has no pip install lines"


def test_ci_deps_reports_pyproject_errors(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / "pyproject.toml"
    path.write_text("[project\nname = 'crk-wraith'\n", encoding="utf-8")
    ok, detail = agent._ci_deps_check(dst)
    assert ok is False and detail.startswith("pyproject.toml is not valid TOML:")
    cand = {"kind": "fix_ci_deps", "context": ".github/workflows/ci.yml", "score": 0.3}
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is False and res["changed"] is False and res["detail"] == detail


def test_decide_adds_fix_ci_deps_only_when_check_fails():
    failing = {"checks": [{"name": "ci_deps", "ok": False,
                           "detail": "ci.yml missing deps: test:numpy"}],
               "version_pins": {}}
    cands = agent.decide(failing, memory=agent.empty_memory())
    assert [item["kind"] for item in cands] == ["fix_ci_deps"]
    cand = cands[0]
    assert cand["context"] == ".github/workflows/ci.yml" and cand["base"] == 0.61
    assert cand["score"] == pytest.approx(0.61 * 0.625)
    assert cand["explore"] == 0.0
    assert cand["priority"] == pytest.approx(round(cand["score"] + 0.08 * cand["explore"], 4))
    assert cand["title"] == "fix CI dependencies"
    assert agent.title_for_kind("fix_ci_deps") == "fix CI dependencies"
    passing = {"checks": [{"name": "ci_deps", "ok": True,
                           "detail": "ci.yml installs 7 pyproject deps in 2 jobs"}],
               "version_pins": {}}
    assert agent.decide(passing, memory=agent.empty_memory()) == []


def test_real_cycle_fixes_missing_ci_dep_on_copy(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / ".github" / "workflows" / "ci.yml"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace(TEST_INSTALL, TEST_INSTALL.replace(" numpy", ""), 1), encoding="utf-8")
    report = agent.run_cycle({"skip_ci": True, "skip_tests": True, "now": "2026-12-31T03:00:00Z"}, root=dst)
    assert report["chosen"]["kind"] == "fix_ci_deps"
    assert report["result"]["ok"] is True and report["result"]["changed"] is True
    assert "test:numpy" in report["result"]["detail"]
    assert agent._ci_deps_check(dst)[0] is True
    saved = agent.load_memory(dst)
    assert saved["stats"]["fix_ci_deps"]["wins"] >= 1
    assert saved["cycles"][-1]["checks_total"] == 25
    again = agent.run_cycle({"skip_ci": True, "skip_tests": True}, root=dst)
    assert again["chosen"] is None


# -- kind evidence decay --------------------------------------------------------


def test_kind_decay_flat_for_recent_or_missing():
    assert agent.KIND_HALF_LIFE_S == 86400
    assert agent.KIND_MIN_AGE_S == 3600
    history = [{"ts": "2026-12-30T12:00:00Z"}]
    assert agent._kind_decay([], {"last": "2026-12-01T00:00:00Z"}) == 1.0
    assert agent._kind_decay(history, {}) == 1.0
    assert agent._kind_decay(history, {"last": ""}) == 1.0
    assert agent._kind_decay(history, {"last": "2026-12-30T11:30:00Z"}) == 1.0
    assert agent._kind_decay(history, {"last": "2026-12-30T11:00:00Z"}) == 1.0
    assert agent._kind_decay(history, {"last": "2026-12-31T12:00:00Z"}) == 1.0


def test_kind_decay_uses_half_life():
    history = [{"ts": "2026-12-30T12:00:00Z"}]
    assert agent._kind_decay(history, {"last": "2026-12-29T12:00:00Z"}) == pytest.approx(0.5)
    assert agent._kind_decay(history, {"last": "2026-12-28T12:00:00Z"}) == pytest.approx(0.25)
    assert agent._kind_decay(history, {"last": "2026-12-26T12:00:00Z"}) == pytest.approx(0.0625)


def test_kind_decay_bad_timestamps_flat():
    assert agent._kind_decay([{"ts": "2026-12-30T12:00:00Z"}], {"last": "not a date"}) == 1.0
    assert agent._kind_decay([], {"last": "2026-12-28T12:00:00Z"}) == 1.0
    assert agent._kind_decay([{"ts": "bad"}], {"last": "2026-12-28T12:00:00Z"}) == 1.0
    assert agent._kind_decay([{}], {"last": "2026-12-28T12:00:00Z"}) == 1.0


def test_old_kind_evidence_moves_rate_toward_prior():
    recent = _kind_memory("2026-12-30T11:00:00Z")
    old = _kind_memory("2026-12-28T12:00:00Z")
    fresh_rate = agent.laplace_rate(10, 0)
    assert agent.rate("old_kind", recent) == pytest.approx(fresh_rate)
    old_rate = agent.rate("old_kind", old)
    assert old_rate == pytest.approx(79 / 108)
    assert old_rate < fresh_rate


def test_very_old_kind_evidence_falls_back_to_prior():
    recent = _kind_memory("2026-12-30T11:00:00Z")
    very_old = _kind_memory("2026-12-20T12:00:00Z")
    recent_rate = agent.rate("old_kind", recent)
    old_rate = agent.rate("old_kind", very_old)
    assert old_rate < recent_rate
    assert old_rate > 0.5
    assert old_rate - 0.5 < 0.01


def test_kind_decay_flat_without_history_or_bad_history():
    base = agent.laplace_rate(10, 0)
    mem = _kind_memory("2026-12-28T12:00:00Z")
    mem["history"] = []
    assert agent.rate("old_kind", mem) == pytest.approx(base)
    mem["history"] = [{"ts": "bad", "kind": "other_kind", "context": "repo",
                       "score": 0.8, "ok": True, "detail": "test"}]
    assert agent.rate("old_kind", mem) == pytest.approx(base)
    mem["history"] = [{"ts": "", "kind": "other_kind", "context": "repo",
                       "score": 0.8, "ok": True, "detail": "test"}]
    assert agent.rate("old_kind", mem) == pytest.approx(base)


def test_decide_uses_decayed_kind_rate():
    obs = {"checks": [{"name": "readme_truth", "ok": False, "detail": "README test counts are stale"}],
           "version_pins": {}}
    recent = agent.empty_memory()
    recent["stats"] = {"fix_readme_truth": {"wins": 10, "losses": 0, "tries": 10,
                                            "last": "2026-12-30T11:00:00Z"}}
    recent["history"] = [{"ts": "2026-12-30T12:00:00Z", "kind": "other_kind", "context": "repo",
                          "score": 0.8, "ok": True, "detail": "test"}]
    old = agent.empty_memory()
    old["stats"] = {"fix_readme_truth": {"wins": 10, "losses": 0, "tries": 10,
                                         "last": "2026-12-28T12:00:00Z"}}
    old["history"] = list(recent["history"])
    recent_cand = next(item for item in agent.decide(obs, memory=recent) if item["kind"] == "fix_readme_truth")
    old_cand = next(item for item in agent.decide(obs, memory=old) if item["kind"] == "fix_readme_truth")
    assert recent_cand["rate"] == pytest.approx(agent.rate("fix_readme_truth", recent))
    assert old_cand["rate"] == pytest.approx(agent.rate("fix_readme_truth", old))
    assert old_cand["rate"] < recent_cand["rate"]
    assert old_cand["score"] == pytest.approx(agent.score_candidate(0.8, old_cand["rate"]))
    assert recent_cand["score"] == pytest.approx(agent.score_candidate(0.8, recent_cand["rate"]))


# -- cycles, memory and docs ----------------------------------------------------


def test_real_cycle_quiet_on_clean_repo_copy_with_twenty_five_checks(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    report = agent.run_cycle({"skip_ci": True, "skip_tests": True, "now": "2026-12-31T03:00:00Z"}, root=dst)
    assert report["chosen"] is None and report["result"] is None
    saved = agent.load_memory(dst)
    assert saved["cycles"][-1]["checks_total"] == 25
    assert saved["cycles"][-1]["checks_ok"] == 25
    assert report["report_line"] == "agent: nothing to do \u00b7 hit rate 100% (6/6) \u00b7 0 blocked"


def test_committed_memory_whats_new_and_docs_for_1_123_0():
    raw = json.loads((ROOT / ".agent" / "memory.json").read_text(encoding="utf-8"))
    assert agent.validate_memory(raw) == (True, "memory is valid")
    assert agent._memory_health(raw, "") == (True, "memory is valid and compact")
    cycle = raw["cycles"][-1]
    assert cycle["version"] == "1.124.0"
    assert cycle["checks_ok"] == cycle["checks_total"] == 25
    assert len(raw["history"]) <= agent.HISTORY_MAX
    assert len(raw["cycles"]) <= agent.CYCLES_MAX

    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    entries = parse_changelog(changelog, max_versions=2, max_bullets=3)
    entry = next(e for e in entries if e["version"] == "1.123.0")
    assert len(entry["bullets"]) == 3
    for bullet in entry["bullets"]:
        first = bullet.split(". ")[0]
        assert len(first) <= 160, first
    first_bullet = entry["bullets"][0]
    assert first_bullet.startswith("Agent learning \u2014 ")
    assert "kind" in first_bullet.lower()
    assert "decay" in first_bullet.lower() or "half-life" in first_bullet.lower()
    assert "cideps" in entry["bullets"][1].lower()
    assert "pip install" in entry["bullets"][1].lower()
    assert "Tests" in entry["bullets"][2]

    assert __version__ == "1.124.0"
    assert 'version = "1.124.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "## 1.124.0" in changelog
    assert BUNDLED[0]["version"] == "1.124.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.124.0", "1.123.0", "1.122.0", "1.121.0"]
    assert len(BUNDLED) == 12
    assert BUNDLED[7]["version"] == "1.109.0"
    assert not any(e["version"] == "1.117.0" for e in BUNDLED)
    assert any(e["version"] == "1.74.0" for e in BUNDLED)

    note = ROOT / "docs" / "research" / "round-1.123.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for needle in ("ci_deps", "fix_ci_deps", "kind evidence", "half-life", "pyproject.toml",
                   "CREATE_NO_WINDOW", "docs.python.org/3/library/subprocess.html",
                   "docs.python.org/3/library/datetime.html",
                   "docs.github.com/en/actions/using-workflows/workflow-syntax-for-github-actions"):
        assert needle in text, needle
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for needle in ("CRK-Wraith-Setup-1.124.0.exe", "What 1.119.0 changes", "What 1.120.0 changes",
                   "What 1.121.0 changes", "What 1.122.0 changes", "What 1.123.0 changes",
                   "What 1.124.0 changes", "docs/research/round-1.119.0.md",
                   "docs/research/round-1.120.0.md", "docs/research/round-1.121.0.md",
                   "docs/research/round-1.122.0.md", "docs/research/round-1.123.0.md",
                   "docs/research/round-1.124.0.md", "## Repo agent", "python -m crkwraith.agent run",
                   "--skip-tests", ".agent/memory.json", "hit rate", "1.124.0"):
        assert needle in readme, needle
    inventory = agent.count_tests(ROOT)
    row = f"| `tests/test_round1123.py` | {inventory['files']['test_round1123.py']} |"
    assert row in readme
    assert inventory["total"] == 1324 and len(inventory["files"]) == 82
    assert f"{inventory['total']} tests across {agent._number_word(len(inventory['files']))} files" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    for needle in ("1.124.0", "ci_deps", "fix_ci_deps", "kind evidence", "crkwraith/agent.py",
                   ".agent/memory.json", "python -m crkwraith.agent run"):
        assert needle in agents, needle
