"""crk-wraith 1.124.0: repo agent with observe, decide, act, learn and the sidebar agent line."""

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


def _js() -> str:
    return (ROOT / "web" / "app.js").read_text(encoding="utf-8")


def _html() -> str:
    return (ROOT / "web" / "index.html").read_text(encoding="utf-8")


def _css() -> str:
    return (ROOT / "web" / "style.css").read_text(encoding="utf-8")


def _ui() -> str:
    return (ROOT / "tools" / "ui_check.py").read_text(encoding="utf-8")


def _copy_repo(tmp_path: Path, memory: bool = True) -> Path:
    """Copy the files the agent reads and the smoke tests need into a temp checkout."""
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


# -- learning core -----------------------------------------------------------


def test_initial_rate_and_score_formula():
    mem = agent.empty_memory()
    assert agent.rate("fix_readme_truth", mem) == 0.5
    assert agent.score_candidate(0.8, 0.5) == pytest.approx(0.5)
    assert agent.score_candidate(0.8, 2 / 3) == pytest.approx(0.6)
    assert agent.score_candidate(2.0, 2.0) == pytest.approx(1.0)
    won = agent.apply_outcome(mem, {"kind": "fix_docs_index", "context": "docs", "score": 0.4},
                              {"ok": True, "detail": "linked"}, ts="2026-12-29T20:00:00Z")
    assert agent.rate("fix_docs_index", won) == pytest.approx(2 / 3)
    assert agent.summarize(won)["hit_rate"] == pytest.approx(1.0)
    assert agent.summarize(won)["wins"] == 1 and agent.summarize(won)["tries"] == 1


def test_decide_uses_initial_rate_and_real_rules(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    pyproject = dst / "pyproject.toml"
    pyproject.write_text(pyproject.read_text(encoding="utf-8").replace('version = "1.124.0"', 'version = "1.113.0"'),
                         encoding="utf-8")
    readme = dst / "README.md"
    text = readme.read_text(encoding="utf-8")
    text = text.replace("version-1.124.0-ffb347", "version-1.113.0-ffb347")
    text = text.replace("CRK-Wraith-Setup-1.124.0.exe", "CRK-Wraith-Setup-1.113.0.exe")
    readme.write_text(text, encoding="utf-8")
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    assert obs["version_pins"]["pyproject_ok"] is False
    assert obs["version_pins"]["readme_ok"] is False
    candidates = agent.decide(obs, memory=agent.empty_memory())
    by_kind = {item["kind"]: item for item in candidates}
    assert "sync_pyproject_version" in by_kind and "fix_readme_version" in by_kind
    assert by_kind["sync_pyproject_version"]["score"] == pytest.approx(0.95 * 0.625)
    assert by_kind["fix_readme_version"]["score"] == pytest.approx(0.85 * 0.625)
    assert [item["kind"] for item in candidates].index("sync_pyproject_version") < \
        [item["kind"] for item in candidates].index("fix_readme_version")
    assert candidates == sorted(candidates, key=lambda c: (-c["score"], -c["base"], c["kind"], c["context"]))


def test_learning_changes_the_choice(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    (dst / "pyproject.toml").write_text(
        (dst / "pyproject.toml").read_text(encoding="utf-8").replace('version = "1.124.0"', 'version = "1.113.0"'),
        encoding="utf-8")
    readme = dst / "README.md"
    readme.write_text(readme.read_text(encoding="utf-8")
                      .replace("version-1.124.0-ffb347", "version-1.113.0-ffb347"), encoding="utf-8")
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    before = {item["kind"]: item for item in agent.decide(obs, memory=agent.empty_memory())}
    assert before["sync_pyproject_version"]["score"] > before["fix_readme_version"]["score"]
    learned = agent.empty_memory()
    learned["stats"] = {
        "sync_pyproject_version": {"wins": 0, "losses": 1, "tries": 1, "last": "2026-12-29T20:00:00Z"},
        "fix_readme_version": {"wins": 2, "losses": 0, "tries": 2, "last": "2026-12-29T20:00:00Z"},
    }
    after = {item["kind"]: item for item in agent.decide(obs, memory=learned)}
    assert agent.rate("sync_pyproject_version", learned) == pytest.approx(1 / 3)
    assert agent.rate("fix_readme_version", learned) == pytest.approx(3 / 4)
    assert after["fix_readme_version"]["score"] > after["sync_pyproject_version"]["score"]
    assert after["fix_readme_version"]["score"] > before["fix_readme_version"]["score"]
    assert after["sync_pyproject_version"]["score"] < before["sync_pyproject_version"]["score"]
    ranked = agent.decide(obs, memory=learned)
    assert ranked[0]["kind"] == "fix_readme_version"


def test_two_failures_block_and_success_clears():
    cand = {"kind": "refresh_checksums", "context": "presets/SHA256SUMS.txt", "score": 0.46875}
    mem = agent.empty_memory()
    mem = agent.apply_outcome(mem, cand, {"ok": False, "detail": "missing presets"}, ts="2026-12-29T20:00:00Z")
    assert not agent.is_blocked(cand["kind"], cand["context"], mem)
    assert agent.failure_streak(mem["history"], cand["kind"], cand["context"]) == 1
    mem = agent.apply_outcome(mem, cand, {"ok": False, "detail": "missing presets"}, ts="2026-12-29T20:01:00Z")
    assert agent.is_blocked(cand["kind"], cand["context"], mem)
    blocked = mem["blocked"][0]
    assert blocked["kind"] == "refresh_checksums" and blocked["context"] == "presets/SHA256SUMS.txt"
    assert blocked["failures"] == 2 and blocked["since"] == "2026-12-29T20:01:00Z"
    assert not agent.is_blocked("refresh_checksums", "other/context", mem)
    assert mem["stats"]["refresh_checksums"] == {"wins": 0, "losses": 2, "tries": 2, "last": "2026-12-29T20:01:00Z"}
    assert agent.rate("refresh_checksums", mem) == pytest.approx(1 / 4)
    mem = agent.apply_outcome(mem, cand, {"ok": True, "detail": "updated"}, ts="2026-12-29T20:02:00Z")
    assert not agent.is_blocked(cand["kind"], cand["context"], mem)
    assert mem["blocked"] == []
    assert mem["stats"]["refresh_checksums"] == {"wins": 1, "losses": 2, "tries": 3, "last": "2026-12-29T20:02:00Z"}
    assert agent.failure_streak(mem["history"], cand["kind"], cand["context"]) == 0
    assert agent.rate("refresh_checksums", mem) == pytest.approx(2 / 5)


def test_run_cycle_skips_blocked_candidate(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    manifest = dst / "presets" / "SHA256SUMS.txt"
    if manifest.exists():
        manifest.unlink()
    mem = agent.empty_memory()
    mem["blocked"] = [{"kind": "refresh_checksums", "context": "presets/SHA256SUMS.txt",
                       "failures": 2, "since": "2026-12-29T20:00:00Z"}]
    agent.save_memory(mem, dst)
    report = agent.run_cycle({"dry_run": True, "skip_ci": True, "skip_tests": True}, root=dst)
    assert any(item["kind"] == "refresh_checksums" for item in report["candidates"])
    assert report["chosen"] is None or report["chosen"]["kind"] != "refresh_checksums"
    assert "1 blocked" in report["report_line"]
    assert report["memory"]["blocked"][0]["kind"] == "refresh_checksums"


def test_memory_persists_across_runs(tmp_path):
    root = tmp_path / "checkout"
    root.mkdir()
    cand = {"kind": "fix_docs_index", "context": "docs/research", "score": 0.4375}
    summary = agent.learn(cand, {"ok": True, "changed": True, "detail": "linked research notes: 1.87.0"}, root=root)
    assert summary["wins"] == 1 and summary["tries"] == 1
    path = root / ".agent" / "memory.json"
    assert path.is_file()
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert agent.validate_memory(raw) == (True, "memory is valid")
    reloaded = agent.load_memory(root)
    assert reloaded["stats"] == raw["stats"]
    assert reloaded["history"] == raw["history"]
    status = agent.status(root=root)
    assert status["wins"] == 1 and status["tries"] == 1 and status["hit_rate"] == pytest.approx(1.0)
    assert status["per_kind"]["fix_docs_index"]["wins"] == 1
    assert status["last"]["kind"] == "fix_docs_index" and status["last"]["ok"] is True
    assert status["report_line"] == "agent: fix docs index \u00b7 hit rate 100% (1/1) \u00b7 0 blocked"
    again = agent.learn(cand, {"ok": True, "changed": True, "detail": "nothing new"}, root=root)
    assert again["wins"] == 2 and again["tries"] == 2
    assert agent.status(root=root)["last"]["detail"] == "nothing new"


def test_dry_run_does_not_write_or_learn(tmp_path):
    dst = _copy_repo(tmp_path, memory=False)
    shutil.rmtree(dst / ".agent", ignore_errors=True)
    readme = dst / "README.md"
    text = readme.read_text(encoding="utf-8")
    readme.write_text(re.sub(r"tests-\d+%20passing", "tests-9999%20passing", text, count=1), encoding="utf-8")
    before = _tree(dst)
    report = agent.run_cycle({"dry_run": True, "skip_ci": True}, root=dst)
    assert report["dry_run"] is True
    assert report["result"] is None
    assert report["chosen"]["kind"] == "repair_memory"
    assert report["memory"]["tries"] == 0
    assert report["report_line"] == "agent: repair agent memory \u00b7 hit rate 0% (0/0) \u00b7 0 blocked"
    assert report["observation"]["tests"]["passed"] == report["observation"]["tests"]["total"] > 0
    assert not (dst / ".agent" / "memory.json").exists()
    assert _tree(dst) == before
    dry = agent.act({"kind": "fix_readme_truth", "context": "README.md"}, {"dry_run": True}, root=dst)
    assert dry["ok"] is True and dry["changed"] is True and dry["detail"].startswith("would update")
    assert _tree(dst) == before


def test_repair_memory_archives_bad_file_and_learns(tmp_path):
    dst = _copy_repo(tmp_path, memory=False)
    shutil.rmtree(dst / ".agent", ignore_errors=True)
    (dst / ".agent").mkdir()
    (dst / ".agent" / "memory.json").write_text("{not json", encoding="utf-8")
    report = agent.run_cycle({"skip_ci": True, "skip_tests": True}, root=dst)
    assert report["chosen"]["kind"] == "repair_memory"
    assert report["result"]["ok"] is True and report["result"]["changed"] is True
    assert "memory archived to .agent/memory.archive-" in report["result"]["detail"]
    assert report["report_line"] == "agent: repair agent memory \u00b7 hit rate 100% (1/1) \u00b7 0 blocked"
    raw = json.loads((dst / ".agent" / "memory.json").read_text(encoding="utf-8"))
    assert agent.validate_memory(raw) == (True, "memory is valid")
    assert raw["stats"]["repair_memory"]["wins"] == 1 and raw["stats"]["repair_memory"]["tries"] == 1
    archives = list((dst / ".agent").glob("memory.archive-*.json"))
    assert len(archives) == 1 and archives[0].read_text(encoding="utf-8") == "{not json"
    again = agent.run_cycle({"skip_ci": True, "skip_tests": True}, root=dst)
    assert again["chosen"] is None or again["chosen"]["kind"] != "repair_memory"
    raw_again = json.loads((dst / ".agent" / "memory.json").read_text(encoding="utf-8"))
    assert raw_again["stats"]["repair_memory"]["tries"] == 1


# -- real actions ------------------------------------------------------------


def test_real_actions_fix_repo_copy_and_are_idempotent(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    pyproject = dst / "pyproject.toml"
    pyproject.write_text(pyproject.read_text(encoding="utf-8").replace('version = "1.124.0"', 'version = "1.113.0"'),
                         encoding="utf-8")
    first = agent.act({"kind": "sync_pyproject_version", "context": "pyproject.toml"}, {}, root=dst)
    assert first["ok"] is True and first["changed"] is True and "1.113.0 -> 1.124.0" in first["detail"]
    assert 'version = "1.124.0"' in pyproject.read_text(encoding="utf-8")
    second = agent.act({"kind": "sync_pyproject_version", "context": "pyproject.toml"}, {}, root=dst)
    assert second["ok"] is True and second["changed"] is False

    readme_path = dst / "README.md"
    readme = readme_path.read_text(encoding="utf-8")
    readme = readme.replace("version-1.124.0-ffb347", "version-1.113.0-ffb347")
    readme = readme.replace("Download-CRK--Wraith--Setup--1.124.0-ffb347", "Download-CRK--Wraith--Setup--1.113.0-ffb347")
    readme = readme.replace("CRK-Wraith-Setup-1.124.0.exe", "CRK-Wraith-Setup-1.113.0.exe")
    readme = readme.replace("current desktop app (1.124.0:", "current desktop app (1.113.0:")
    readme_path.write_text(readme, encoding="utf-8")
    res = agent.act({"kind": "fix_readme_version", "context": "README.md"}, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True and "1.124.0" in res["detail"]
    fixed = readme_path.read_text(encoding="utf-8")
    for needle in ("version-1.124.0-ffb347", "Download-CRK--Wraith--Setup--1.124.0-ffb347",
                   "CRK-Wraith-Setup-1.124.0.exe", "current desktop app (1.124.0:"):
        assert needle in fixed, needle
    again = agent.act({"kind": "fix_readme_version", "context": "README.md"}, {}, root=dst)
    assert again["ok"] is True and again["changed"] is False

    changelog_py = dst / "crkwraith" / "changelog.py"
    changelog_py.write_text(changelog_py.read_text(encoding="utf-8")
                            .replace('"version": "1.124.0"', '"version": "1.113.0"', 1), encoding="utf-8")
    res = agent.act({"kind": "sync_bundled_version", "context": "crkwraith/changelog.py"}, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True and "1.113.0 -> 1.124.0" in res["detail"]
    assert agent._bundled_version(dst) == "1.124.0"
    again = agent.act({"kind": "sync_bundled_version", "context": "crkwraith/changelog.py"}, {}, root=dst)
    assert again["ok"] is True and again["changed"] is False

    inventory = agent.count_tests(dst)
    total = inventory["total"]
    readme = readme_path.read_text(encoding="utf-8")
    readme = re.sub(r"tests-\d+%20passing", "tests-9999%20passing", readme, count=1)
    readme = readme.replace(f"python -m pytest -q   # {total} tests", "python -m pytest -q   # 9999 tests")
    readme = re.sub(r"\| `tests/test_round1113\.py` \| \d+ \|.*\n", "", readme, count=1)
    readme_path.write_text(readme, encoding="utf-8")
    agents_path = dst / "AGENTS.md"
    agents = agents_path.read_text(encoding="utf-8")
    agents_path.write_text(re.sub(r"pytest suite \(\d+ tests across [a-z-]+ files\)",
                                  "pytest suite (1093 tests across seventy files)", agents, count=1), encoding="utf-8")
    res = agent.act({"kind": "fix_readme_truth", "context": "README.md"}, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True and str(total) in res["detail"]
    readme = readme_path.read_text(encoding="utf-8")
    assert f"tests-{total}%20passing" in readme
    assert f"python -m pytest -q   # {total} tests" in readme
    assert "| `tests/test_round1113.py` | " in readme
    assert f"pytest suite ({total} tests across {agent._number_word(len(inventory['files']))} files)" \
        in agents_path.read_text(encoding="utf-8")
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    assert _check(obs, "readme_truth")["ok"] is True
    again = agent.act({"kind": "fix_readme_truth", "context": "README.md"}, {}, root=dst)
    assert again["ok"] is True and again["changed"] is False

    readme = readme_path.read_text(encoding="utf-8")
    lines = [line for line in readme.splitlines() if "round-1.87.0.md" not in line]
    readme_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    res = agent.act({"kind": "fix_docs_index", "context": "docs/research"}, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True and "1.87.0" in res["detail"]
    readme = readme_path.read_text(encoding="utf-8")
    assert "[docs/research/round-1.87.0.md](docs/research/round-1.87.0.md)" in readme
    section = readme[readme.index("## What 1.87.0 changes"):]
    section = section[:section.index("\n## ", 1)] if "\n## " in section[1:] else section
    assert "round-1.87.0.md" in section
    assert _check(agent.observe(dst, {"skip_ci": True, "skip_tests": True}), "docs_index")["ok"] is True
    again = agent.act({"kind": "fix_docs_index", "context": "docs/research"}, {}, root=dst)
    assert again["ok"] is True and again["changed"] is False

    manifest = dst / "presets" / "SHA256SUMS.txt"
    if manifest.exists():
        manifest.unlink()
    res = agent.act({"kind": "refresh_checksums", "context": "presets/SHA256SUMS.txt"}, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True
    assert agent._parse_checksums(manifest.read_text(encoding="utf-8")) == agent._expected_checksums(dst)
    assert _check(agent.observe(dst, {"skip_ci": True, "skip_tests": True}), "checksums")["ok"] is True
    again = agent.act({"kind": "refresh_checksums", "context": "presets/SHA256SUMS.txt"}, {}, root=dst)
    assert again["ok"] is True and again["changed"] is False


def test_real_cycle_on_clean_repo_copy(tmp_path):
    dst = _copy_repo(tmp_path, memory=False)
    shutil.rmtree(dst / ".agent", ignore_errors=True)
    first = agent.run_cycle({"skip_ci": True}, root=dst)
    assert first["observation"]["tests"]["source"] == "smoke"
    assert first["observation"]["tests"]["passed"] == first["observation"]["tests"]["total"] > 0
    assert first["chosen"]["kind"] == "repair_memory"
    assert first["result"]["ok"] is True and first["result"]["changed"] is True
    assert first["report_line"] == "agent: repair agent memory \u00b7 hit rate 100% (1/1) \u00b7 0 blocked"
    raw = json.loads((dst / ".agent" / "memory.json").read_text(encoding="utf-8"))
    assert agent.validate_memory(raw) == (True, "memory is valid")
    assert raw["stats"]["repair_memory"]["wins"] == 1
    second = agent.run_cycle({"skip_ci": True, "skip_tests": True}, root=dst)
    assert second["chosen"] is None
    assert second["result"] is None
    assert second["report_line"] == "agent: nothing to do \u00b7 hit rate 100% (1/1) \u00b7 0 blocked"
    raw_again = json.loads((dst / ".agent" / "memory.json").read_text(encoding="utf-8"))
    assert raw_again["history"] == raw["history"]


def test_real_cycle_fixes_a_broken_repo_copy(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    pyproject = dst / "pyproject.toml"
    pyproject.write_text(pyproject.read_text(encoding="utf-8").replace('version = "1.124.0"', 'version = "1.113.0"'),
                         encoding="utf-8")
    readme_path = dst / "README.md"
    readme = readme_path.read_text(encoding="utf-8")
    readme = re.sub(r"tests-\d+%20passing", "tests-9999%20passing", readme, count=1)
    readme = "\n".join(line for line in readme.splitlines() if "round-1.87.0.md" not in line) + "\n"
    readme_path.write_text(readme, encoding="utf-8")
    manifest = dst / "presets" / "SHA256SUMS.txt"
    if manifest.exists():
        manifest.unlink()
    chosen_kinds = []
    for _ in range(8):
        report = agent.run_cycle({"skip_ci": True, "skip_tests": True}, root=dst)
        if report["chosen"] is None:
            break
        assert report["result"]["ok"] is True, report["result"]
        chosen_kinds.append(report["chosen"]["kind"])
    assert {"sync_pyproject_version", "fix_readme_truth", "fix_docs_index", "refresh_checksums"} <= set(chosen_kinds)
    assert 'version = "1.124.0"' in pyproject.read_text(encoding="utf-8")
    assert manifest.is_file()
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    for name in ("version_sync", "pyproject", "readme_truth", "docs_index", "checksums", "memory_valid"):
        assert _check(obs, name)["ok"] is True, (name, _check(obs, name))
    raw = json.loads((dst / ".agent" / "memory.json").read_text(encoding="utf-8"))
    assert raw["blocked"] == []
    for kind in chosen_kinds:
        assert raw["stats"][kind]["wins"] >= 1
    final = agent.run_cycle({"skip_ci": True, "skip_tests": True}, root=dst)
    assert final["chosen"] is None
    assert final["report_line"].startswith("agent: nothing to do \u00b7 hit rate 100%")
    assert "0 blocked" in final["report_line"]


def test_observe_reads_real_repo_signals(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    obs = agent.observe(dst, {"skip_ci": True})
    assert obs["version"] == "1.124.0"
    names = [item["name"] for item in obs["checks"]]
    for name in ("version_sync", "pyproject", "readme_truth", "docs_index", "tests", "english", "checksums",
                 "memory_valid", "ci_workflows", "deps", "release_workflow", "agent_docs"):
        assert name in names, name
    for item in obs["checks"]:
        assert item["ok"] is True, item
    assert obs["tests"]["source"] == "smoke"
    assert obs["tests"]["total"] >= 17 and obs["tests"]["passed"] == obs["tests"]["total"]
    assert obs["tests"]["failed"] == 0 and obs["tests"]["skipped"] == 0
    assert obs["tests"]["command"] == "python -m pytest -q tests/test_release.py tests/test_changelog.py tests/test_launchers.py"
    assert obs["ci"]["workflows"] == ["ci.yml", "release.yml", "windows-release.yml"]
    assert obs["ci"]["last"] == "unknown"
    assert obs["deps"]["missing"] == 0 and obs["deps"]["outdated"] == 0
    assert obs["timestamp"].endswith("Z")
    assert obs["errors"] == []
    assert obs["version_pins"]["init"] == "1.124.0" and obs["version_pins"]["pyproject_ok"] is True
    assert obs["inventory"]["total"] == agent.count_tests(dst)["total"]


def test_english_check_catches_spanish_leftover(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    readme_path = dst / "README.md"
    original = readme_path.read_text(encoding="utf-8")
    readme_path.write_text(original + "\nhola amigo\n", encoding="utf-8")
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "english")
    assert check["ok"] is False and "hola" in check["detail"]
    assert any("english:" in item for item in obs["errors"])
    readme_path.write_text(original + "\nconfiguraci\u00f3n\n", encoding="utf-8")
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "english")
    assert check["ok"] is False and "non-English character" in check["detail"]
    readme_path.write_text(original, encoding="utf-8")
    assert _check(agent.observe(dst, {"skip_ci": True, "skip_tests": True}), "english")["ok"] is True


# -- CLI, status and memory --------------------------------------------------


def test_cli_commands(tmp_path):
    dst = _copy_repo(tmp_path, memory=False)
    shutil.rmtree(dst / ".agent", ignore_errors=True)
    dry = _cli(dst, "run", "--dry-run", "--json", "--skip-ci", "--root", str(dst))
    assert dry.returncode == 0, dry.stderr
    report = json.loads(dry.stdout)
    assert report["dry_run"] is True and report["chosen"]["kind"] == "repair_memory"
    assert report["report_line"].startswith("agent: repair agent memory \u00b7 hit rate 0% (0/0)")
    assert not (dst / ".agent" / "memory.json").exists()

    ran = _cli(dst, "run", "--json", "--skip-ci", "--root", str(dst))
    assert ran.returncode == 0, ran.stderr
    report = json.loads(ran.stdout)
    assert report["dry_run"] is False and report["chosen"]["kind"] == "repair_memory"
    assert report["result"]["ok"] is True
    assert report["report_line"] == "agent: repair agent memory \u00b7 hit rate 100% (1/1) \u00b7 0 blocked"
    assert (dst / ".agent" / "memory.json").is_file()

    status_json = _cli(dst, "status", "--json", "--root", str(dst))
    assert status_json.returncode == 0, status_json.stderr
    summary = json.loads(status_json.stdout)
    assert summary["wins"] == 1 and summary["tries"] == 1 and summary["hit_rate"] == 1.0
    assert summary["per_kind"]["repair_memory"]["wins"] == 1
    assert summary["last"]["kind"] == "repair_memory" and summary["last"]["ok"] is True
    assert summary["report_line"] == "agent: repair agent memory \u00b7 hit rate 100% (1/1) \u00b7 0 blocked"
    assert summary["memory_file"] == ".agent/memory.json"

    status_text = _cli(dst, "status", "--root", str(dst))
    assert status_text.returncode == 0
    assert "hit rate: 100% (1/1)" in status_text.stdout
    assert "repair_memory: 1/1 wins" in status_text.stdout
    assert "blocked: none" in status_text.stdout

    shim = _cli(ROOT, "status", "--json", "--root", str(dst), script=str(ROOT / "agent.py"))
    assert shim.returncode == 0, shim.stderr
    assert json.loads(shim.stdout)["wins"] == 1

    reset = _cli(dst, "reset-memory", "--json", "--root", str(dst))
    assert reset.returncode == 0, reset.stderr
    info = json.loads(reset.stdout)
    assert info["archived"].startswith(".agent/memory.archive-")
    assert (dst / info["archived"]).is_file()
    fresh = agent.load_memory(dst)
    assert fresh["stats"] == {} and fresh["history"] == [] and fresh["blocked"] == []


def test_report_line_and_status_formats(tmp_path):
    root = tmp_path / "checkout"
    root.mkdir()
    mem = agent.empty_memory()
    mem["stats"] = {
        "fix_docs_index": {"wins": 2, "losses": 1, "tries": 3, "last": "2026-12-29T20:00:00Z"},
        "refresh_checksums": {"wins": 1, "losses": 0, "tries": 1, "last": "2026-12-29T20:01:00Z"},
    }
    mem["blocked"] = [{"kind": "repair_memory", "context": "memory", "failures": 2, "since": "2026-12-29T20:02:00Z"}]
    mem["history"] = [
        {"ts": "2026-12-29T20:00:00Z", "kind": "fix_docs_index", "context": "docs/research", "score": 0.5,
         "ok": True, "detail": "linked research notes: 1.87.0"},
        {"ts": "2026-12-29T20:01:00Z", "kind": "refresh_checksums", "context": "presets/SHA256SUMS.txt",
         "score": 0.6, "ok": True, "detail": "presets/SHA256SUMS.txt updated for 5 presets"},
        {"ts": "2026-12-29T20:02:00Z", "kind": "repair_memory", "context": "memory", "score": 0.5,
         "ok": False, "detail": "disk full"},
    ]
    agent.save_memory(mem, root)
    summary = agent.status(root=root)
    assert summary["wins"] == 3 and summary["tries"] == 4
    assert summary["report_line"] == "agent: repair agent memory \u00b7 hit rate 75% (3/4) \u00b7 1 blocked"
    assert summary["last_decision"] == "repair agent memory"
    assert summary["last"]["detail"] == "disk full"
    assert summary["blocked"][0]["kind"] == "repair_memory"
    assert summary["per_kind"]["fix_docs_index"]["rate"] == pytest.approx(3 / 5)
    assert agent.report_line(None, mem) == "agent: nothing to do \u00b7 hit rate 75% (3/4) \u00b7 1 blocked"
    assert agent.hit_rate(mem) == pytest.approx(0.75)
    assert agent.title_for_kind("fix_readme_truth") == "fix README test counts"
    assert agent.title_for_kind("custom_kind") == "custom kind"


def test_committed_memory_is_valid_and_used():
    path = ROOT / ".agent" / "memory.json"
    assert path.is_file(), "the repo agent memory file must be committed"
    raw = json.loads(path.read_text(encoding="utf-8"))
    ok, detail = agent.validate_memory(raw)
    assert ok is True, detail
    assert raw["version"] == 1
    summary = agent.status()
    assert summary["tries"] >= 1 and summary["wins"] >= 1
    assert summary["last"] is not None and summary["last"]["ok"] is True
    assert set(summary["per_kind"]) <= set(agent.KIND_TITLES)
    assert re.fullmatch(r"agent: .+ \u00b7 hit rate \d+% \(\d+/\d+\) \u00b7 \d+ blocked", summary["report_line"])
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert ".agent/last-tests.json" in gitignore


# -- web UI hooks ------------------------------------------------------------


def test_agent_route_and_ui_hooks(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        client = TestClient(create_app(state))
        res = client.get("/api/agent")
        assert res.status_code == 200
        assert res.headers.get("cache-control") == "no-store"
        body = res.json()
        for key in ("report_line", "hit_rate", "wins", "tries", "per_kind", "blocked", "last", "memory_file"):
            assert key in body, key
        assert body["report_line"].startswith("agent: ")
        assert "hit rate" in body["report_line"] and body["report_line"].endswith(" blocked")
        assert body["memory_file"] == ".agent/memory.json"
        assert isinstance(body["blocked"], list) and isinstance(body["per_kind"], dict)
    finally:
        state.shutdown()
    html = _html()
    for hook in ('id="agentLine"', 'id="agentText"', 'class="agent-line"', 'class="agent-dot"',
                 'class="agent-text"', 'data-state="idle"', 'data-blocked="0"'):
        assert hook in html, hook
    js = _js()
    for hook in (
        "/* ── 1.114.0: repo agent line in the sidebar footer ── */",
        "async function refreshAgent()",
        "const info = await api('/api/agent');",
        "text.textContent = info.report_line || 'agent: nothing to do · hit rate 0% (0/0) · 0 blocked';",
        "line.dataset.blocked = String((info.blocked || []).length);",
        "line.dataset.state = last ? (last.ok ? 'ok' : 'fail') : 'idle';",
        "const memory = info.memory_file || '.agent/memory.json';",
        "refreshAgent();",
        "setInterval(() => { if (!document.hidden) refreshAgent(); }, 30000);",
    ):
        assert hook in js, hook
    css = _css()
    for hook in (
        "/* ── 1.114.0: repo agent line in the sidebar footer ── */",
        ".agent-line { display: flex; align-items: flex-start; gap: 7px;",
        "border-left: 3px solid var(--amber);",
        ".agent-dot { width: 6px; height: 6px;",
        ".agent-text { min-width: 0; overflow-wrap: anywhere; }",
        '.agent-line[data-state="fail"] { border-left-color: var(--red); }',
        '.agent-line[data-blocked]:not([data-blocked="0"]) { border-left-color: var(--teal); }',
    ):
        assert hook in css, hook


def test_ui_check_covers_round_1114():
    ui = _ui()
    for hook in (
        "1.114.0: repo agent line in the sidebar footer",
        "sidebar shows the repo agent line with hit rate and blocked count",
        "repo agent line keeps its ledger accent bar",
        "document.querySelector('#agentText').textContent.startsWith('agent:')",
        'get_json(base, "/api/agent")',
        "agent endpoint returns the report line and hit rate",
    ):
        assert hook in ui, hook


# -- docs and version pins ---------------------------------------------------


def test_whats_new_bullets_for_1_114_0_are_short():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    entries = parse_changelog(changelog, max_versions=11, max_bullets=3)
    entry = next(e for e in entries if e["version"] == "1.114.0")
    assert len(entry["bullets"]) == 3
    for bullet in entry["bullets"]:
        first = bullet.split(". ")[0]
        assert len(first) <= 160, first
    assert entry["bullets"][0].startswith("Repo agent — ")
    assert "observe" in entry["bullets"][0].lower()
    assert "checks" in entry["bullets"][1].lower()
    assert "actions" in entry["bullets"][2].lower()
    assert "Dashboard agent line" in changelog and "sidebar" in changelog.lower()


def test_research_note_and_docs_for_1_114_0():
    assert __version__ == "1.124.0"
    assert 'version = "1.124.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.124.0" in changelog
    assert "Repo agent" in changelog
    assert BUNDLED[0]["version"] == "1.124.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.124.0", "1.123.0", "1.122.0", "1.121.0"]
    assert len(BUNDLED) == 12
    assert not any(e["version"] == "1.107.0" for e in BUNDLED)
    assert any(e["version"] == "1.74.0" for e in BUNDLED)
    note = ROOT / "docs" / "research" / "round-1.114.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for needle in ("Laplace", "CREATE_NO_WINDOW", "docs.python.org/3/library/subprocess.html",
                   "docs.python.org/3/library/ast.html", "hit rate", "blocked"):
        assert needle in text, needle
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for needle in ("CRK-Wraith-Setup-1.124.0.exe", "What 1.113.0 changes", "What 1.124.0 changes",
                   "docs/research/round-1.114.0.md", "## Repo agent", "python -m crkwraith.agent run",
                   ".agent/memory.json", "hit rate", "1.124.0"):
        assert needle in readme, needle
    inventory = agent.count_tests(ROOT)
    row = f"| `tests/test_round1114.py` | {inventory['files']['test_round1114.py']} |"
    assert row in readme
    assert f"{inventory['total']} tests across {agent._number_word(len(inventory['files']))} files" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    for needle in ("1.124.0", "crkwraith/agent.py", ".agent/memory.json", "python -m crkwraith.agent run"):
        assert needle in agents, needle
