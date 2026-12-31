"""crk-wraith 1.124.0: repo agent learns faster with context rates, cooldowns and new checks."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import crkwraith.agent as agent
from crkwraith import __version__
from crkwraith.changelog import BUNDLED, parse_changelog
from crkwraith.server import create_app
from crkwraith.state import AppState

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


def _tree(root: Path) -> dict[str, str]:
    out = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        if "__pycache__" in rel or rel.startswith(".pytest_cache/"):
            continue
        out[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


def _hidden() -> dict:
    if os.name != "nt":
        return {}
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = subprocess.SW_HIDE
    return {"creationflags": 0x08000000, "startupinfo": info}


def _cli(cwd: Path, *args: str, script: str | None = None) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["AGENT_OFFLINE"] = "1"
    cmd = [sys.executable, script, *args] if script else [sys.executable, "-m", "crkwraith.agent", *args]
    return subprocess.run(cmd, cwd=str(cwd), env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=180, **_hidden())


def _history_row(kind: str, context: str, ok: bool, ts: str = "2026-12-29T20:00:00Z") -> dict:
    return {"ts": ts, "kind": kind, "context": context, "score": 0.5, "ok": ok, "detail": "x"}


def _cycle_row(ts: str = "2026-12-29T20:00:00Z") -> dict:
    return {"ts": ts, "version": "1.124.0", "checks_ok": 25, "checks_total": 25,
            "tests_passed": 20, "tests_total": 20, "chosen": "", "result": "none", "skipped": 0}


# -- learning core -----------------------------------------------------------


def test_context_aware_rate_and_decide_score():
    mem = agent.empty_memory()
    good = {"kind": "fix_docs_index", "context": "docs/a", "score": 0.4}
    bad = {"kind": "fix_docs_index", "context": "docs/b", "score": 0.4}
    for i in range(2):
        mem = agent.apply_outcome(mem, good, {"ok": True, "detail": "ok"}, ts=f"2026-12-29T20:0{i}:00Z")
    for i in range(2):
        mem = agent.apply_outcome(mem, bad, {"ok": False, "detail": "no"}, ts=f"2026-12-29T20:0{i + 2}:00Z")
    assert agent.context_rate("fix_docs_index", "docs/a", mem) == pytest.approx(3 / 4)
    assert agent.context_rate("fix_docs_index", "docs/b", mem) == pytest.approx(1 / 4)
    assert agent.context_rate("fix_docs_index", "docs/c", mem) is None
    rate_a = agent.rate("fix_docs_index", mem, context="docs/a")
    rate_b = agent.rate("fix_docs_index", mem, context="docs/b")
    assert rate_a > agent.rate("fix_docs_index", mem) > rate_b
    key = agent.context_key("fix_docs_index", "docs/a")
    assert mem["contexts"][key]["wins"] == 2 and mem["contexts"][key]["streak"] == 0
    assert mem["contexts"][agent.context_key("fix_docs_index", "docs/b")]["streak"] == 2
    assert agent.validate_memory(mem) == (True, "memory is valid")

    learned = agent.empty_memory()
    learned["stats"] = {"fix_readme_truth": {"wins": 0, "losses": 2, "tries": 2, "last": "2026-12-29T20:00:00Z"}}
    learned["contexts"] = {
        agent.context_key("fix_readme_truth", "README.md"): {
            "kind": "fix_readme_truth", "context": "README.md",
            "wins": 2, "losses": 0, "tries": 2, "last": "2026-12-29T20:00:00Z", "streak": 0,
        },
    }
    context_rate = agent.rate("fix_readme_truth", learned, context="README.md")
    assert context_rate == pytest.approx(0.5)
    assert agent.rate("fix_readme_truth", learned) == pytest.approx(1 / 4)
    obs = {"checks": [{"name": "readme_truth", "ok": False, "detail": "stale"}], "version_pins": {}}
    cand = next(item for item in agent.decide(obs, memory=learned) if item["kind"] == "fix_readme_truth")
    assert cand["rate"] == pytest.approx(context_rate)
    assert cand["score"] == pytest.approx(agent.score_candidate(0.8, context_rate))


def test_failure_streak_resets_on_success():
    cand = {"kind": "fix_gitignore", "context": ".gitignore", "score": 0.5}
    mem = agent.empty_memory()
    for i in range(2):
        mem = agent.apply_outcome(mem, cand, {"ok": False, "detail": "x"}, ts=f"2026-12-29T20:0{i}:00Z")
    key = agent.context_key(cand["kind"], cand["context"])
    assert agent.streak(cand["kind"], cand["context"], mem) == 2
    assert mem["contexts"][key]["streak"] == 2
    assert agent.is_blocked(cand["kind"], cand["context"], mem)
    mem = agent.apply_outcome(mem, cand, {"ok": True, "detail": "fixed"}, ts="2026-12-29T20:03:00Z")
    assert agent.streak(cand["kind"], cand["context"], mem) == 0
    assert mem["contexts"][key]["streak"] == 0
    assert mem["blocked"] == []
    mem = agent.apply_outcome(mem, cand, {"ok": False, "detail": "x"}, ts="2026-12-29T20:04:00Z")
    assert agent.streak(cand["kind"], cand["context"], mem) == 1
    assert not agent.is_blocked(cand["kind"], cand["context"], mem)
    assert mem["blocked"] == []


def test_recency_weighted_rate_reacts_faster():
    laplace = agent.laplace_rate(1, 4)
    assert laplace == pytest.approx(2 / 7)
    warm = agent.empty_memory()
    warm["stats"] = {"fix_docs_index": {"wins": 1, "losses": 4, "tries": 5, "last": "2026-12-29T20:00:00Z"}}
    warm["history"] = [_history_row("fix_docs_index", "docs/research", False)] * 2 + \
        [_history_row("fix_docs_index", "docs/research", True)] * 3
    recent = agent.laplace_rate(3, 2)
    assert agent.recency_weight(warm["history"], "fix_docs_index") == agent.RECENCY_STREAK_WEIGHT
    expected = (1 - agent.RECENCY_STREAK_WEIGHT) * laplace + agent.RECENCY_STREAK_WEIGHT * recent
    assert agent.rate("fix_docs_index", warm) == pytest.approx(expected)
    assert agent.rate("fix_docs_index", warm) > laplace
    flat = (1 - agent.RECENCY_WEIGHT) * laplace + agent.RECENCY_WEIGHT * recent
    assert agent.rate("fix_docs_index", warm) > flat

    cold = agent.empty_memory()
    cold["stats"] = {"fix_docs_index": {"wins": 4, "losses": 1, "tries": 5, "last": "2026-12-29T20:00:00Z"}}
    cold["history"] = [_history_row("fix_docs_index", "docs/research", True)] * 2 + \
        [_history_row("fix_docs_index", "docs/research", False)] * 3
    base = agent.laplace_rate(4, 1)
    assert agent.recency_weight(cold["history"], "fix_docs_index") == agent.RECENCY_STREAK_WEIGHT
    expected_cold = (1 - agent.RECENCY_STREAK_WEIGHT) * base + agent.RECENCY_STREAK_WEIGHT * agent.laplace_rate(2, 3)
    assert agent.rate("fix_docs_index", cold) == pytest.approx(expected_cold)
    assert agent.rate("fix_docs_index", cold) < base

    mixed = agent.empty_memory()
    mixed["stats"] = {"fix_docs_index": {"wins": 1, "losses": 4, "tries": 5, "last": ""}}
    mixed["history"] = [_history_row("fix_docs_index", "docs/research", ok) for ok in (True, False, True)]
    assert agent.recency_weight(mixed["history"], "fix_docs_index") == agent.RECENCY_WEIGHT
    expected_mixed = (1 - agent.RECENCY_WEIGHT) * laplace + agent.RECENCY_WEIGHT * agent.laplace_rate(2, 1)
    assert agent.rate("fix_docs_index", mixed) == pytest.approx(expected_mixed)

    short = agent.empty_memory()
    short["stats"] = {"fix_docs_index": {"wins": 1, "losses": 4, "tries": 5, "last": ""}}
    short["history"] = [_history_row("fix_docs_index", "docs/research", True)]
    assert agent.rate("fix_docs_index", short) == pytest.approx(laplace)


def test_cooldown_blocks_then_allows_retry():
    cand = {"kind": "refresh_checksums", "context": "presets/SHA256SUMS.txt", "score": 0.5}
    mem = agent.empty_memory()
    mem = agent.apply_outcome(mem, cand, {"ok": False, "detail": "x"}, ts="2026-12-29T20:00:00Z")
    mem = agent.apply_outcome(mem, cand, {"ok": False, "detail": "x"}, ts="2026-12-29T20:01:00Z")
    entry = mem["blocked"][0]
    assert entry["until"] == "2026-12-29T21:01:00Z"
    assert agent.is_blocked(cand["kind"], cand["context"], mem, now="2026-12-29T20:30:00Z")
    assert agent.is_blocked(cand["kind"], cand["context"], mem, now="2026-12-29T21:00:59Z")
    assert not agent.is_blocked(cand["kind"], cand["context"], mem, now="2026-12-29T21:01:00Z")
    legacy = agent.empty_memory()
    legacy["blocked"] = [{"kind": "refresh_checksums", "context": "presets/SHA256SUMS.txt",
                          "failures": 2, "since": "2026-12-29T20:00:00Z"}]
    assert agent.is_blocked(cand["kind"], cand["context"], legacy, now="2030-01-01T00:00:00Z")
    mem = agent.apply_outcome(mem, cand, {"ok": False, "detail": "still broken"}, ts="2026-12-29T21:05:00Z")
    entry = mem["blocked"][0]
    assert entry["failures"] == 3
    assert entry["until"] == "2026-12-29T23:05:00Z"
    assert agent.cooldown_for(2) == agent.COOLDOWN_S
    assert agent.cooldown_for(3) == agent.COOLDOWN_S * 2
    assert agent.cooldown_for(20) == agent.COOLDOWN_MAX_S
    short = agent.empty_memory()
    short = agent.apply_outcome(short, cand, {"ok": False, "detail": "x"},
                                ts="2026-12-29T20:00:00Z", cooldown_s=60)
    short = agent.apply_outcome(short, cand, {"ok": False, "detail": "x"},
                                ts="2026-12-29T20:01:00Z", cooldown_s=60)
    assert short["blocked"][0]["until"] == "2026-12-29T20:02:00Z"


def test_learn_persists_cooldown_and_validation(tmp_path):
    root = tmp_path / "checkout"
    root.mkdir()
    cand = {"kind": "fix_gitignore", "context": ".gitignore", "score": 0.5}
    first = agent.learn(cand, {"ok": False, "detail": "missing"}, root=root, cooldown_s=120)
    assert first["per_kind"]["fix_gitignore"]["losses"] == 1
    assert first["contexts"]["fix_gitignore::.gitignore"]["streak"] == 1
    second = agent.learn(cand, {"ok": False, "detail": "still missing"}, root=root, cooldown_s=120)
    assert second["blocked"][0]["failures"] == 2
    assert second["blocked"][0]["until"].endswith("Z")
    raw = agent.load_memory(root)
    assert raw["blocked"][0]["until"] != ""
    assert raw["contexts"]["fix_gitignore::.gitignore"]["streak"] == 2
    assert raw["cycles"] == []
    assert agent.validate_memory(raw) == (True, "memory is valid")
    third = agent.learn(cand, {"ok": True, "detail": "fixed"}, root=root)
    assert third["blocked"] == []
    assert third["contexts"]["fix_gitignore::.gitignore"]["streak"] == 0
    assert third["per_kind"]["fix_gitignore"]["wins"] == 1


# -- cycle behavior ----------------------------------------------------------


def test_run_cycle_explores_lower_ranked_when_top_blocked(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    pyproject = dst / "pyproject.toml"
    pyproject.write_text(pyproject.read_text(encoding="utf-8").replace('version = "1.124.0"', 'version = "1.114.0"'),
                         encoding="utf-8")
    readme = dst / "README.md"
    readme.write_text(re.sub(r"tests-\d+%20passing", "tests-9999%20passing",
                             readme.read_text(encoding="utf-8"), count=1), encoding="utf-8")
    mem = agent.empty_memory()
    mem["blocked"] = [{"kind": "sync_pyproject_version", "context": "pyproject.toml",
                       "failures": 2, "since": "2026-12-29T20:00:00Z", "until": "2099-01-01T00:00:00Z"}]
    agent.save_memory(mem, dst)
    report = agent.run_cycle({"dry_run": True, "skip_ci": True, "skip_tests": True,
                              "now": "2026-12-29T20:30:00Z"}, root=dst)
    kinds = [item["kind"] for item in report["candidates"]]
    assert kinds[0] == "sync_pyproject_version"
    assert report["chosen"]["kind"] != "sync_pyproject_version"
    assert report["chosen"]["kind"] == "fix_readme_truth"
    assert report["explored"] is True
    assert [item["kind"] for item in report["skipped"]] == ["sync_pyproject_version"]
    real = agent.run_cycle({"skip_ci": True, "skip_tests": True, "now": "2026-12-29T20:31:00Z"}, root=dst)
    assert real["chosen"]["kind"] == "fix_readme_truth"
    assert real["result"]["ok"] is True
    assert real["explored"] is True
    assert "hit rate" in real["report_line"] and "1 blocked" in real["report_line"]
    saved = agent.load_memory(dst)
    assert saved["blocked"][0]["kind"] == "sync_pyproject_version"
    assert saved["stats"]["fix_readme_truth"]["wins"] == 1


def test_run_cycle_retries_after_cooldown_and_clears_block(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    manifest = dst / "presets" / "SHA256SUMS.txt"
    if manifest.exists():
        manifest.unlink()
    mem = agent.empty_memory()
    mem["blocked"] = [{"kind": "refresh_checksums", "context": "presets/SHA256SUMS.txt",
                       "failures": 2, "since": "2026-12-29T20:00:00Z", "until": "2026-12-29T21:00:00Z"}]
    agent.save_memory(mem, dst)
    blocked = agent.run_cycle({"dry_run": True, "skip_ci": True, "skip_tests": True,
                               "now": "2026-12-29T20:30:00Z"}, root=dst)
    assert blocked["chosen"] is None
    assert blocked["skipped"][0]["kind"] == "refresh_checksums"
    report = agent.run_cycle({"skip_ci": True, "skip_tests": True, "now": "2026-12-29T21:05:00Z"}, root=dst)
    assert report["chosen"]["kind"] == "refresh_checksums"
    assert report["result"]["ok"] is True and report["result"]["changed"] is True
    saved = agent.load_memory(dst)
    assert saved["blocked"] == []
    assert saved["stats"]["refresh_checksums"]["wins"] == 1
    assert saved["contexts"][agent.context_key("refresh_checksums", "presets/SHA256SUMS.txt")]["streak"] == 0


def test_cycles_recorded_when_nothing_to_do(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    agent.save_memory(agent.empty_memory(), dst)
    first = agent.run_cycle({"skip_ci": True, "skip_tests": True, "now": "2026-12-29T20:00:00Z"}, root=dst)
    assert first["chosen"] is None and first["result"] is None
    assert first["report_line"] == "agent: nothing to do \u00b7 hit rate 0% (0/0) \u00b7 0 blocked"
    saved = agent.load_memory(dst)
    assert len(saved["cycles"]) == 1
    cycle = saved["cycles"][0]
    assert cycle["version"] == "1.124.0" and cycle["result"] == "none" and cycle["chosen"] == ""
    assert cycle["checks_ok"] == cycle["checks_total"] == 25
    assert saved["history"] == []
    dry = agent.run_cycle({"dry_run": True, "skip_ci": True, "skip_tests": True}, root=dst)
    assert dry["chosen"] is None
    assert len(agent.load_memory(dst)["cycles"]) == 1
    second = agent.run_cycle({"skip_ci": True, "skip_tests": True, "now": "2026-12-29T20:05:00Z"}, root=dst)
    assert second["chosen"] is None
    saved = agent.load_memory(dst)
    assert len(saved["cycles"]) == 2
    assert saved["cycles"][-1]["ts"] == "2026-12-29T20:05:00Z"
    status = agent.status(root=dst)
    assert status["cycles"] == 2
    assert status["last_cycle"]["ts"] == "2026-12-29T20:05:00Z"


# -- new checks and actions --------------------------------------------------


def test_gitignore_check_and_fix_action(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / ".gitignore"
    original = path.read_text(encoding="utf-8")
    path.write_text(original.replace(".agent/memory.archive-*.json\n", ""), encoding="utf-8")
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "gitignore")
    assert check["ok"] is False and "memory.archive" in check["detail"]
    assert any("check gitignore:" in item for item in obs["errors"])
    cands = agent.decide(obs, memory=agent.empty_memory())
    cand = next(item for item in cands if item["kind"] == "fix_gitignore")
    assert cand["context"] == ".gitignore" and cand["base"] == 0.6
    before = path.read_text(encoding="utf-8")
    dry = agent.act(cand, {"dry_run": True}, root=dst)
    assert dry["ok"] is True and dry["changed"] is True and dry["detail"].startswith("would add gitignore")
    assert path.read_text(encoding="utf-8") == before
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True and ".agent/memory.archive-*.json" in res["detail"]
    text = path.read_text(encoding="utf-8")
    assert ".agent/memory.archive-*.json" in text and "# repo agent" in text
    assert _check(agent.observe(dst, {"skip_ci": True, "skip_tests": True}), "gitignore")["ok"] is True
    again = agent.act(cand, {}, root=dst)
    assert again["ok"] is True and again["changed"] is False
    path.unlink()
    created = agent.act(cand, {}, root=dst)
    assert created["ok"] is True and created["changed"] is True
    assert _check(agent.observe(dst, {"skip_ci": True, "skip_tests": True}), "gitignore")["ok"] is True


def test_memory_health_check_and_compact_action(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    raw = agent.empty_memory()
    raw["stats"] = {"fix_docs_index": {"wins": 1, "losses": 1, "tries": 1, "last": "2026-12-29T20:00:00Z"}}
    raw["blocked"] = [
        {"kind": "fix_gitignore", "context": ".gitignore", "failures": 2, "since": "2026-12-29T20:00:00Z"},
        {"kind": "fix_gitignore", "context": ".gitignore", "failures": 2, "since": "2026-12-29T20:01:00Z"},
    ]
    raw["history"] = [dict(_history_row("fix_docs_index", "README.md", True), detail="")] * 205
    raw["contexts"] = {
        agent.context_key("fix_docs_index", "README.md"): {
            "kind": "fix_docs_index", "context": "README.md",
            "wins": 1, "losses": 0, "tries": 0, "last": "2026-12-29T20:00:00Z", "streak": 0,
        },
    }
    raw["cycles"] = [_cycle_row()] * 51
    memory_path = dst / ".agent" / "memory.json"
    memory_path.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    assert _check(obs, "memory_valid")["ok"] is True
    health = _check(obs, "memory_health")
    assert health["ok"] is False
    for needle in ("tries", "history", "duplicate", "context", "cycles"):
        assert needle in health["detail"], health["detail"]
    cands = agent.decide(obs, memory=agent.load_memory(dst))
    cand = next(item for item in cands if item["kind"] == "compact_memory")
    assert cand["context"] == "memory"
    before = memory_path.read_text(encoding="utf-8")
    dry = agent.act(cand, {"dry_run": True}, root=dst)
    assert dry["ok"] is True and dry["changed"] is True and dry["detail"].startswith("would compact memory")
    assert memory_path.read_text(encoding="utf-8") == before
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True and "memory compacted" in res["detail"]
    saved = json.loads(memory_path.read_text(encoding="utf-8"))
    assert agent.validate_memory(saved) == (True, "memory is valid")
    assert len(saved["history"]) == 200 and len(saved["cycles"]) == 50
    assert len(saved["blocked"]) == 1 and saved["stats"]["fix_docs_index"]["tries"] == 2
    assert saved["contexts"][agent.context_key("fix_docs_index", "README.md")]["tries"] == 1
    assert _check(agent.observe(dst, {"skip_ci": True, "skip_tests": True}), "memory_health")["ok"] is True
    again = agent.act(cand, {}, root=dst)
    assert again["ok"] is True and again["changed"] is False
    old = dst / ".agent" / "memory.json"
    old.write_text(json.dumps({
        "version": 1,
        "stats": {"repair_memory": {"wins": 1, "losses": 0, "tries": 1, "last": "2026-12-29T20:00:00Z"}},
        "blocked": [], "history": [],
    }, indent=2) + "\n", encoding="utf-8")
    old_obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    assert _check(old_obs, "memory_valid")["ok"] is True
    assert _check(old_obs, "memory_health")["ok"] is True


def test_changelog_style_check(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    assert _check(obs, "changelog_style")["ok"] is True
    path = dst / "CHANGELOG.md"
    original = path.read_text(encoding="utf-8")
    heading = "## 1.124.0"
    start = original.index(heading)
    end = original.index("\n## ", start + 1)
    section = original[start:end]
    added_end = section.index("### Tests")
    four = section[:added_end] + "- **Extra** — fourth bullet that should fail the style check.\n\n" + section[added_end:]
    path.write_text(original.replace(section, four), encoding="utf-8")
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "changelog_style")
    assert check["ok"] is False and "4 bullets" in check["detail"]
    assert any("check changelog_style:" in item for item in obs["errors"])
    no_tests = section.replace("- **Tests**", "- **Docs**")
    path.write_text(original.replace(section, no_tests), encoding="utf-8")
    check = _check(agent.observe(dst, {"skip_ci": True, "skip_tests": True}), "changelog_style")
    assert check["ok"] is False and "no Tests bullet" in check["detail"]
    long_bullet = section.replace("- **Agent learning**", "- **Agent learning** " + "x" * 170 + ". ", 1)
    path.write_text(original.replace(section, long_bullet), encoding="utf-8")
    check = _check(agent.observe(dst, {"skip_ci": True, "skip_tests": True}), "changelog_style")
    assert check["ok"] is False and "long first sentences" in check["detail"]
    path.write_text(original.replace(section, ""), encoding="utf-8")
    check = _check(agent.observe(dst, {"skip_ci": True, "skip_tests": True}), "changelog_style")
    assert check["ok"] is False and "has no 1.124.0 section" in check["detail"]
    path.write_text(original, encoding="utf-8")
    assert _check(agent.observe(dst, {"skip_ci": True, "skip_tests": True}), "changelog_style")["ok"] is True


def test_observe_reports_elapsed_head_and_summary(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    assert isinstance(obs["elapsed_ms"], int) and obs["elapsed_ms"] >= 0
    assert set(obs["head"]) == {"branch", "head"}
    summary = obs["summary"]
    assert summary["checks_total"] == len(obs["checks"]) == 25
    assert summary["checks_ok"] == 25 and summary["failing"] == []
    assert obs["errors"] == []
    manifest = dst / "presets" / "SHA256SUMS.txt"
    manifest.unlink()
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    assert obs["summary"]["failing"] == ["checksums"]
    assert any(item.startswith("check checksums:") for item in obs["errors"])


def test_memory_schema_optional_fields_and_validation():
    old = {"version": 1, "stats": {}, "blocked": [], "history": []}
    assert agent.validate_memory(old) == (True, "memory is valid")
    loaded = agent.sanitize_memory(old)
    assert loaded["contexts"] == {} and loaded["cycles"] == []
    good = agent.empty_memory()
    good["contexts"] = {agent.context_key("fix_docs_index", "README.md"): {
        "kind": "fix_docs_index", "context": "README.md", "wins": 1, "losses": 0,
        "tries": 1, "last": "2026-12-29T20:00:00Z", "streak": 0}}
    good["cycles"] = [_cycle_row()]
    good["blocked"] = [{"kind": "x", "context": "y", "failures": 2,
                        "since": "2026-12-29T20:00:00Z", "until": "2026-12-29T21:00:00Z"}]
    assert agent.validate_memory(good) == (True, "memory is valid")
    bad_ctx = json.loads(json.dumps(good))
    bad_ctx["contexts"]["fix_docs_index::README.md"]["wins"] = "two"
    assert agent.validate_memory(bad_ctx)[0] is False
    bad_ctx = json.loads(json.dumps(good))
    bad_ctx["contexts"] = []
    assert agent.validate_memory(bad_ctx)[0] is False
    bad_block = json.loads(json.dumps(good))
    bad_block["blocked"][0]["until"] = 5
    assert agent.validate_memory(bad_block)[0] is False
    bad_cycle = json.loads(json.dumps(good))
    bad_cycle["cycles"][0]["result"] = "maybe"
    assert agent.validate_memory(bad_cycle)[0] is False
    bad_cycle = json.loads(json.dumps(good))
    bad_cycle["cycles"] = {}
    assert agent.validate_memory(bad_cycle)[0] is False
    trimmed = agent.sanitize_memory({"version": 1, "stats": {}, "blocked": [], "history": [],
                                     "cycles": [_cycle_row()] * 70})
    assert len(trimmed["cycles"]) == agent.CYCLES_MAX


# -- status, CLI and real cycle ----------------------------------------------


def test_status_shows_confidence_contexts_and_cycle(tmp_path):
    root = tmp_path / "checkout"
    root.mkdir()
    mem = agent.empty_memory()
    cand = {"kind": "fix_readme_truth", "context": "README.md", "score": 0.5}
    mem = agent.apply_outcome(mem, cand, {"ok": True, "detail": "fixed"}, ts="2026-12-29T20:00:00Z")
    mem = agent.apply_outcome(mem, cand, {"ok": False, "detail": "failed"}, ts="2026-12-29T20:01:00Z")
    mem = agent.apply_outcome(mem, cand, {"ok": False, "detail": "failed"}, ts="2026-12-29T20:02:00Z")
    assert agent.is_blocked(cand["kind"], cand["context"], mem) is False
    mem = agent.apply_outcome(mem, cand, {"ok": False, "detail": "failed"}, ts="2026-12-29T20:02:30Z")
    other = {"kind": "fix_docs_index", "context": "docs/research", "score": 0.4}
    mem = agent.apply_outcome(mem, other, {"ok": True, "detail": "linked"}, ts="2026-12-29T20:03:00Z")
    mem = agent.record_cycle(mem, {"version": "1.124.0", "checks": [{"ok": True}, {"ok": False}],
                                   "tests": {"passed": 2, "total": 3}}, cand,
                             {"ok": False, "detail": "failed"}, ts="2026-12-29T20:04:00Z", skipped=1)
    agent.save_memory(mem, root)
    summary = agent.status(root=root)
    assert summary["per_kind"]["fix_readme_truth"]["tries"] == 4
    assert summary["per_kind"]["fix_readme_truth"]["confidence"] == pytest.approx(4 / 8)
    assert summary["per_kind"]["fix_readme_truth"]["streak"] == 3
    assert summary["contexts"]["fix_readme_truth::README.md"]["confidence"] == pytest.approx(4 / 8)
    assert summary["contexts"]["fix_readme_truth::README.md"]["streak"] == 3
    assert summary["cycles"] == 1
    assert summary["last_cycle"]["checks_ok"] == 1 and summary["last_cycle"]["checks_total"] == 2
    assert summary["last_cycle"]["chosen"] == "fix_readme_truth"
    assert summary["last_cycle"]["result"] == "failed" and summary["last_cycle"]["skipped"] == 1
    assert agent.confidence_for(0) == 0.0
    assert agent.confidence_for(1) == pytest.approx(1 / 5)
    assert agent.confidence_for(4) == pytest.approx(0.5)
    assert summary["report_line"].endswith("1 blocked")

    status_json = _cli(ROOT, "status", "--json", "--root", str(root))
    assert status_json.returncode == 0, status_json.stderr
    body = json.loads(status_json.stdout)
    assert body["per_kind"]["fix_readme_truth"]["confidence"] == pytest.approx(4 / 8)
    assert body["last_cycle"]["skipped"] == 1
    assert "fix_readme_truth::README.md" in body["contexts"]
    status_text = _cli(ROOT, "status", "--root", str(root))
    assert status_text.returncode == 0
    assert "confidence 50%" in status_text.stdout
    assert "per context:" in status_text.stdout
    assert "last cycle:" in status_text.stdout


def test_cli_run_skip_tests_and_compact_cycle(tmp_path):
    dst = _copy_repo(tmp_path, memory=False)
    shutil.rmtree(dst / ".agent", ignore_errors=True)
    dry = _cli(dst, "run", "--dry-run", "--json", "--skip-ci", "--skip-tests", "--root", str(dst))
    assert dry.returncode == 0, dry.stderr
    report = json.loads(dry.stdout)
    assert report["observation"]["tests"]["source"] == "skipped"
    assert report["observation"]["tests"]["total"] > 0
    assert report["observation"]["tests"]["passed"] == 0
    assert report["chosen"]["kind"] == "repair_memory"
    assert "elapsed_ms" in report["observation"]
    assert not (dst / ".agent" / "memory.json").exists()

    raw = agent.empty_memory()
    raw["blocked"] = [
        {"kind": "fix_gitignore", "context": ".gitignore", "failures": 2, "since": "2026-12-29T20:00:00Z"},
        {"kind": "fix_gitignore", "context": ".gitignore", "failures": 2, "since": "2026-12-29T20:01:00Z"},
    ]
    (dst / ".agent").mkdir(parents=True, exist_ok=True)
    (dst / ".agent" / "memory.json").write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
    ran = agent.run_cycle({"skip_ci": True, "skip_tests": True, "now": "2026-12-29T20:30:00Z"}, root=dst)
    assert ran["chosen"]["kind"] == "compact_memory"
    assert ran["result"]["ok"] is True and ran["result"]["changed"] is True
    assert "agent: compact agent memory" in ran["report_line"]
    assert ran["memory"]["per_kind"]["compact_memory"]["wins"] == 1
    assert agent.validate_memory(agent.load_memory(dst)) == (True, "memory is valid")


def test_real_cycle_fixes_new_drift_on_copy(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    gitignore = dst / ".gitignore"
    gitignore.write_text(gitignore.read_text(encoding="utf-8").replace(".agent/memory.archive-*.json\n", ""),
                         encoding="utf-8")
    manifest = dst / "presets" / "SHA256SUMS.txt"
    if manifest.exists():
        manifest.unlink()
    initial_cycles = len(agent.load_memory(dst)["cycles"])
    chosen_kinds = []
    for _ in range(8):
        report = agent.run_cycle({"skip_ci": True, "skip_tests": True}, root=dst)
        if report["chosen"] is None:
            break
        assert report["result"]["ok"] is True, report["result"]
        chosen_kinds.append(report["chosen"]["kind"])
    assert {"fix_gitignore", "refresh_checksums"} <= set(chosen_kinds)
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    for name in ("gitignore", "memory_health", "checksums", "changelog_style"):
        assert _check(obs, name)["ok"] is True, (name, _check(obs, name))
    saved = agent.load_memory(dst)
    assert saved["blocked"] == []
    assert saved["stats"]["fix_gitignore"]["wins"] >= 1
    assert saved["stats"]["refresh_checksums"]["wins"] >= 1
    assert len(saved["cycles"]) == initial_cycles + len(chosen_kinds) + 1
    final = agent.run_cycle({"skip_ci": True, "skip_tests": True}, root=dst)
    assert final["chosen"] is None
    assert final["report_line"].startswith("agent: nothing to do \u00b7 hit rate 100%")


def test_agent_route_reports_confidence_contexts_and_cycles(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        client = TestClient(create_app(state))
        res = client.get("/api/agent")
        assert res.status_code == 200
        assert res.headers.get("cache-control") == "no-store"
        body = res.json()
        for key in ("report_line", "per_kind", "contexts", "blocked", "cycles", "last", "last_cycle",
                    "last_decision", "memory_file"):
            assert key in body, key
        for kind, stat in body["per_kind"].items():
            assert "confidence" in stat and 0.0 <= stat["confidence"] <= 1.0, kind
        assert body["report_line"].startswith("agent: ")
        assert re.fullmatch(r"agent: .+ \u00b7 hit rate \d+% \(\d+/\d+\) \u00b7 \d+ blocked", body["report_line"])
    finally:
        state.shutdown()


def test_committed_memory_is_valid_and_compact():
    path = ROOT / ".agent" / "memory.json"
    assert path.is_file()
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert agent.validate_memory(raw) == (True, "memory is valid")
    assert agent._memory_health(raw, "") == (True, "memory is valid and compact")
    assert raw["contexts"] and raw["cycles"]
    summary = agent.status()
    assert summary["tries"] >= 1 and summary["wins"] >= 1
    assert summary["last"] is not None and summary["last"]["ok"] is True
    assert set(summary["per_kind"]) <= set(agent.KIND_TITLES)
    assert "fix_gitignore" in summary["per_kind"] or "compact_memory" in summary["per_kind"]
    assert re.fullmatch(r"agent: .+ \u00b7 hit rate \d+% \(\d+/\d+\) \u00b7 \d+ blocked", summary["report_line"])
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert ".agent/last-tests.json" in gitignore and ".agent/memory.archive-*.json" in gitignore


# -- docs and version pins ---------------------------------------------------


def test_whats_new_bullets_for_1_115_0_are_short():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    entries = parse_changelog(changelog, max_versions=10, max_bullets=3)
    entry = next(e for e in entries if e["version"] == "1.115.0")
    assert len(entry["bullets"]) == 3
    for bullet in entry["bullets"]:
        first = bullet.split(". ")[0]
        assert len(first) <= 160, first
    assert entry["bullets"][0].startswith("Agent learning \u2014 ")
    assert "context" in entry["bullets"][0].lower()
    assert "cooldown" in entry["bullets"][1].lower() or "gitignore" in entry["bullets"][1].lower()
    assert "Tests" in entry["bullets"][2]


def test_research_note_and_docs_for_1_115_0():
    assert __version__ == "1.124.0"
    assert 'version = "1.124.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.124.0" in changelog
    assert "Agent learning" in changelog
    assert BUNDLED[0]["version"] == "1.124.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.124.0", "1.123.0", "1.122.0", "1.121.0"]
    assert len(BUNDLED) == 12
    assert not any(e["version"] == "1.108.0" for e in BUNDLED)
    assert any(e["version"] == "1.74.0" for e in BUNDLED)
    note = ROOT / "docs" / "research" / "round-1.115.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for needle in ("Laplace", "cooldown", "recency", "confidence", "context", "CREATE_NO_WINDOW",
                   "docs.python.org/3/library/subprocess.html", "docs.python.org/3/library/datetime.html"):
        assert needle in text, needle
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for needle in ("CRK-Wraith-Setup-1.124.0.exe", "What 1.114.0 changes", "What 1.115.0 changes",
                   "docs/research/round-1.114.0.md", "docs/research/round-1.115.0.md",
                   "## Repo agent", "python -m crkwraith.agent run", "--skip-tests",
                   ".agent/memory.json", "hit rate", "1.124.0"):
        assert needle in readme, needle
    inventory = agent.count_tests(ROOT)
    row = f"| `tests/test_round1115.py` | {inventory['files']['test_round1115.py']} |"
    assert row in readme
    assert f"{inventory['total']} tests across {agent._number_word(len(inventory['files']))} files" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    for needle in ("1.124.0", "crkwraith/agent.py", ".agent/memory.json", "python -m crkwraith.agent run"):
        assert needle in agents, needle
