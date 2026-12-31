"""crk-wraith 1.124.0: repo agent adaptive recency, requirements check, agent docs fix and smoke cache."""

from __future__ import annotations

import json
import re
import shutil
from datetime import UTC, datetime, timedelta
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


def _history_row(kind: str, context: str, ok: bool, ts: str = "2026-12-29T20:00:00Z") -> dict:
    return {"ts": ts, "kind": kind, "context": context, "score": 0.5, "ok": ok, "detail": "x"}


def _fake_smoke() -> dict:
    return {"total": 17, "passed": 17, "failed": 0, "skipped": 0,
            "command": "python -m pytest -q " + " ".join(agent.SMOKE_TESTS), "errors": []}


def _write_saved_smoke(dst: Path, inventory: dict, fingerprint: str, ts: str, failed: int = 0) -> Path:
    raw = {
        "total": 17, "passed": 17 - failed, "failed": failed, "skipped": 0, "errors": [],
        "files": inventory["files"], "inventory_total": inventory["total"],
        "source": "smoke", "fingerprint": fingerprint, "ts": ts,
    }
    path = dst / ".agent" / "last-tests.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
    return path


def _now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


# -- learning -----------------------------------------------------------------


def test_adaptive_recency_weight_reacts_to_streaks():
    assert agent.recency_weight([], "fix_docs_index") == agent.RECENCY_WEIGHT
    rows = [_history_row("fix_docs_index", "docs", False)] * 2 + \
        [_history_row("fix_docs_index", "docs", True)] * 3
    assert agent.recency_weight(rows, "fix_docs_index") == agent.RECENCY_STREAK_WEIGHT
    mixed = [_history_row("fix_docs_index", "docs", ok) for ok in (True, False, True)]
    assert agent.recency_weight(mixed, "fix_docs_index") == agent.RECENCY_WEIGHT
    short = [_history_row("fix_docs_index", "docs", True)]
    assert agent.recency_weight(short, "fix_docs_index") == agent.RECENCY_WEIGHT
    mem = agent.empty_memory()
    mem["stats"] = {"fix_docs_index": {"wins": 1, "losses": 4, "tries": 5, "last": "2026-12-29T20:00:00Z"}}
    mem["history"] = rows
    laplace = agent.laplace_rate(1, 4)
    recent = agent.laplace_rate(3, 2)
    streak_rate = (1 - agent.RECENCY_STREAK_WEIGHT) * laplace + agent.RECENCY_STREAK_WEIGHT * recent
    flat_rate = (1 - agent.RECENCY_WEIGHT) * laplace + agent.RECENCY_WEIGHT * recent
    assert agent.rate("fix_docs_index", mem) == pytest.approx(streak_rate)
    assert agent.rate("fix_docs_index", mem) > flat_rate
    cold = agent.empty_memory()
    cold["stats"] = {"fix_docs_index": {"wins": 4, "losses": 1, "tries": 5, "last": "2026-12-29T20:00:00Z"}}
    cold["history"] = [_history_row("fix_docs_index", "docs", True)] * 2 + \
        [_history_row("fix_docs_index", "docs", False)] * 3
    base = agent.laplace_rate(4, 1)
    expected_cold = (1 - agent.RECENCY_STREAK_WEIGHT) * base + \
        agent.RECENCY_STREAK_WEIGHT * agent.laplace_rate(2, 3)
    assert agent.rate("fix_docs_index", cold) == pytest.approx(expected_cold)
    assert agent.rate("fix_docs_index", cold) < (1 - agent.RECENCY_WEIGHT) * base + \
        agent.RECENCY_WEIGHT * agent.laplace_rate(2, 3)


# -- requirements check and action -------------------------------------------


def test_split_dep_handles_markers_comments_and_names():
    assert agent._split_dep("pywebview>=5; sys_platform == 'win32'") == ("pywebview", ">=5")
    assert agent._split_dep("opencv-python-headless>=4.8  # crop") == ("opencv-python-headless", ">=4.8")
    assert agent._split_dep("FastAPI>=0.115") == ("fastapi", ">=0.115")
    assert agent._split_dep("-r other.txt") == ("", "")
    assert agent._split_dep("") == ("", "")
    assert agent._normalize_dep_name("Foo_Bar.baz") == "foo-bar-baz"


def test_requirements_check_passes_on_clean_copy(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "requirements")
    assert check["ok"] is True
    assert "matches 5 pyproject dependencies" in check["detail"]
    assert [item["name"] for item in obs["checks"]].count("requirements") == 1
    assert obs["summary"]["checks_total"] == 25


def test_requirements_check_catches_missing_and_mismatch(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / "requirements.txt"
    text = path.read_text(encoding="utf-8")
    text = "\n".join(line for line in text.splitlines() if not line.startswith("numpy")) + "\n"
    text = text.replace("fastapi>=0.115", "fastapi>=0.100")
    path.write_text(text, encoding="utf-8")
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "requirements")
    assert check["ok"] is False
    assert "missing numpy" in check["detail"] and "fastapi" in check["detail"]
    assert any("check requirements:" in item for item in obs["errors"])
    cand = next(item for item in agent.decide(obs, memory=agent.empty_memory())
                if item["kind"] == "fix_requirements")
    assert cand["context"] == "requirements.txt" and cand["base"] == 0.72
    assert cand["score"] == pytest.approx(0.72 * 0.625)
    assert cand["title"] == "fix requirements"


def test_fix_requirements_action_updates_and_is_idempotent(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / "requirements.txt"
    original = path.read_text(encoding="utf-8")
    text = "# runtime deps\n" + original
    text = "\n".join(line for line in text.splitlines() if not line.startswith("numpy")) + "\n"
    text = text.replace("fastapi>=0.115", "fastapi>=0.100")
    path.write_text(text, encoding="utf-8")
    cand = {"kind": "fix_requirements", "context": "requirements.txt", "score": 0.45}
    before = path.read_text(encoding="utf-8")
    dry = agent.act(cand, {"dry_run": True}, root=dst)
    assert dry["ok"] is True and dry["changed"] is True and dry["detail"].startswith("would update")
    assert path.read_text(encoding="utf-8") == before
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True
    assert "fastapi" in res["detail"] and "add numpy" in res["detail"]
    fixed = path.read_text(encoding="utf-8")
    assert "fastapi>=0.115" in fixed and "fastapi>=0.100" not in fixed
    assert "numpy>=1.26" in fixed
    assert 'pywebview>=5; sys_platform == "win32"' in fixed
    assert "# runtime deps" in fixed
    assert _check(agent.observe(dst, {"skip_ci": True, "skip_tests": True}), "requirements")["ok"] is True
    again = agent.act(cand, {}, root=dst)
    assert again["ok"] is True and again["changed"] is False
    path.unlink()
    created = agent.act(cand, {}, root=dst)
    assert created["ok"] is True and created["changed"] is True
    new_text = path.read_text(encoding="utf-8")
    for name in ("fastapi>=0.115", "uvicorn>=0.30", "opencv-python-headless>=4.8", "numpy>=1.26"):
        assert name in new_text
    assert _check(agent.observe(dst, {"skip_ci": True, "skip_tests": True}), "requirements")["ok"] is True


def test_requirements_check_catches_optional_mismatch(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / "requirements.txt"
    text = path.read_text(encoding="utf-8").replace('pywebview>=5; sys_platform == "win32"',
                                                    'pywebview>=4; sys_platform == "win32"')
    path.write_text(text, encoding="utf-8")
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "requirements")
    assert check["ok"] is False and "pywebview" in check["detail"]
    cand = {"kind": "fix_requirements", "context": "requirements.txt", "score": 0.45}
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True and "pywebview" in res["detail"]
    fixed = path.read_text(encoding="utf-8")
    assert 'pywebview>=5; sys_platform == "win32"' in fixed
    assert _check(agent.observe(dst, {"skip_ci": True, "skip_tests": True}), "requirements")["ok"] is True


# -- agent docs action -------------------------------------------------------


def test_agent_docs_check_and_fix_readme_section(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    readme_path = dst / "README.md"
    original = readme_path.read_text(encoding="utf-8")
    start = original.index("## Repo agent\n")
    end = original.index("## Doctor / troubleshooting\n")
    broken = original[:start] + original[end:]
    readme_path.write_text(broken, encoding="utf-8")
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "agent_docs")
    assert check["ok"] is False and "README Repo agent section" in check["detail"]
    cand = next(item for item in agent.decide(obs, memory=agent.empty_memory())
                if item["kind"] == "fix_agent_docs")
    assert cand["context"] == "agent_docs" and cand["base"] == 0.65
    assert cand["title"] == "fix agent docs"
    before = readme_path.read_text(encoding="utf-8")
    dry = agent.act(cand, {"dry_run": True}, root=dst)
    assert dry["ok"] is True and dry["changed"] is True and dry["detail"].startswith("would add")
    assert readme_path.read_text(encoding="utf-8") == before
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True and "README Repo agent section" in res["detail"]
    fixed = readme_path.read_text(encoding="utf-8")
    for needle in ("## Repo agent", "python -m crkwraith.agent run", ".agent/memory.json", "hit rate"):
        assert needle in fixed, needle
    assert _check(agent.observe(dst, {"skip_ci": True, "skip_tests": True}), "agent_docs")["ok"] is True
    again = agent.act(cand, {}, root=dst)
    assert again["ok"] is True and again["changed"] is False


def test_fix_agent_docs_repairs_missing_cli_needle(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    readme_path = dst / "README.md"
    lines = [line for line in readme_path.read_text(encoding="utf-8").splitlines()
             if "python -m crkwraith.agent run" not in line]
    readme_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "agent_docs")
    assert check["ok"] is False and "README CLI command" in check["detail"]
    cand = {"kind": "fix_agent_docs", "context": "agent_docs", "score": 0.4}
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True and "README agent docs lines" in res["detail"]
    fixed = readme_path.read_text(encoding="utf-8")
    assert fixed.count("## Repo agent") == 1
    assert "python -m crkwraith.agent run" in fixed
    assert _check(agent.observe(dst, {"skip_ci": True, "skip_tests": True}), "agent_docs")["ok"] is True
    assert agent.act(cand, {}, root=dst)["changed"] is False


def test_fix_agent_docs_inserts_dashboard_line(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    html_path = dst / "web" / "index.html"
    original = html_path.read_text(encoding="utf-8")
    lines = [line for line in original.splitlines(keepends=True) if 'id="agentLine"' not in line]
    html_path.write_text("".join(lines), encoding="utf-8")
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "agent_docs")
    assert check["ok"] is False and "dashboard agent line" in check["detail"]
    cand = {"kind": "fix_agent_docs", "context": "agent_docs", "score": 0.4}
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True and "dashboard agent line" in res["detail"]
    fixed = html_path.read_text(encoding="utf-8")
    assert fixed.count('id="agentLine"') == 1 and fixed.count('id="agentText"') == 1
    assert fixed.index('id="verLine"') < fixed.index('id="agentLine"')
    assert _check(agent.observe(dst, {"skip_ci": True, "skip_tests": True}), "agent_docs")["ok"] is True
    assert agent.act(cand, {}, root=dst)["changed"] is False


def test_fix_agent_docs_fails_honestly_without_anchor(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    html_path = dst / "web" / "index.html"
    lines = [line for line in html_path.read_text(encoding="utf-8").splitlines(keepends=True)
             if 'id="agentLine"' not in line and 'id="verLine"' not in line]
    html_path.write_text("".join(lines), encoding="utf-8")
    cand = {"kind": "fix_agent_docs", "context": "agent_docs", "score": 0.4}
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is False and res["changed"] is False
    assert "could not find verLine" in res["detail"]


# -- faster observation ------------------------------------------------------


def test_saved_smoke_tests_reused_when_fresh(tmp_path, monkeypatch):
    dst = _copy_repo(tmp_path, memory=True)
    inventory = agent.count_tests(dst)
    _write_saved_smoke(dst, inventory, agent._tests_fingerprint(dst), _now_iso())

    def boom(*args, **kwargs):
        raise AssertionError("smoke pytest should not run when a fresh saved result exists")

    monkeypatch.setattr(agent, "_run_pytest", boom)
    obs = agent.observe(dst, {"skip_ci": True})
    assert obs["tests"]["source"] == "saved-smoke"
    assert obs["tests"]["passed"] == 17 and obs["tests"]["total"] == 17
    assert obs["tests"]["command"] == "python -m pytest -q " + " ".join(agent.SMOKE_TESTS)
    assert _check(obs, "tests")["ok"] is True


def test_saved_smoke_tests_invalidated_by_fingerprint_age_and_failure(tmp_path, monkeypatch):
    dst = _copy_repo(tmp_path, memory=True)
    inventory = agent.count_tests(dst)
    calls: list[list[str]] = []

    def fake(root, args, timeout):
        calls.append(list(args))
        return _fake_smoke()

    monkeypatch.setattr(agent, "_run_pytest", fake)
    fp = agent._tests_fingerprint(dst)
    _write_saved_smoke(dst, inventory, "deadbeef", _now_iso())
    assert agent.observe(dst, {"skip_ci": True})["tests"]["source"] == "smoke"
    assert len(calls) == 1
    old = (datetime.now(UTC) - timedelta(seconds=agent.SMOKE_MAX_AGE_S + 60)).isoformat(
        timespec="seconds").replace("+00:00", "Z")
    _write_saved_smoke(dst, inventory, fp, old)
    assert agent.observe(dst, {"skip_ci": True})["tests"]["source"] == "smoke"
    assert len(calls) == 2
    _write_saved_smoke(dst, inventory, fp, _now_iso(), failed=1)
    assert agent.observe(dst, {"skip_ci": True})["tests"]["source"] == "smoke"
    assert len(calls) == 3
    saved = dst / ".agent" / "last-tests.json"
    if saved.exists():
        saved.unlink()
    calls.clear()
    obs = agent.observe(dst, {"skip_ci": True, "dry_run": True})
    assert obs["tests"]["source"] == "smoke" and len(calls) == 1
    assert not saved.exists()


def test_observe_saves_smoke_result_and_reuses_it(tmp_path, monkeypatch):
    dst = _copy_repo(tmp_path, memory=True)
    saved = dst / ".agent" / "last-tests.json"
    if saved.exists():
        saved.unlink()
    calls: list[list[str]] = []

    def fake(root, args, timeout):
        calls.append(list(args))
        return _fake_smoke()

    monkeypatch.setattr(agent, "_run_pytest", fake)
    first = agent.observe(dst, {"skip_ci": True})
    assert first["tests"]["source"] == "smoke" and len(calls) == 1
    assert saved.is_file()
    raw = json.loads(saved.read_text(encoding="utf-8"))
    assert raw["source"] == "smoke" and raw["passed"] == 17 and raw["failed"] == 0
    assert raw["inventory_total"] == agent.count_tests(dst)["total"]
    assert raw["fingerprint"] == agent._tests_fingerprint(dst)
    assert raw["ts"].endswith("Z")
    second = agent.observe(dst, {"skip_ci": True})
    assert second["tests"]["source"] == "saved-smoke" and len(calls) == 1


# -- rules and cycles --------------------------------------------------------


def test_decide_includes_new_candidates_and_sorted():
    obs = {
        "checks": [
            {"name": "requirements", "ok": False, "detail": "missing numpy"},
            {"name": "agent_docs", "ok": False, "detail": "dashboard agent line"},
        ],
        "version_pins": {},
    }
    cands = agent.decide(obs, memory=agent.empty_memory())
    by_kind = {item["kind"]: item for item in cands}
    assert by_kind["fix_requirements"]["score"] == pytest.approx(0.72 * 0.625)
    assert by_kind["fix_agent_docs"]["score"] == pytest.approx(0.65 * 0.625)
    assert cands == sorted(cands, key=lambda c: (-c["score"], -c["base"], c["kind"], c["context"]))
    assert agent.title_for_kind("fix_requirements") == "fix requirements"
    assert agent.title_for_kind("fix_agent_docs") == "fix agent docs"


def test_run_cycle_fixes_new_drift_on_copy(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    req = dst / "requirements.txt"
    text = "\n".join(line for line in req.read_text(encoding="utf-8").splitlines()
                     if not line.startswith("numpy")) + "\n"
    req.write_text(text, encoding="utf-8")
    html = dst / "web" / "index.html"
    lines = [line for line in html.read_text(encoding="utf-8").splitlines(keepends=True)
             if 'id="agentLine"' not in line]
    html.write_text("".join(lines), encoding="utf-8")
    chosen_kinds = []
    for _ in range(8):
        report = agent.run_cycle({"skip_ci": True, "skip_tests": True}, root=dst)
        if report["chosen"] is None:
            break
        assert report["result"]["ok"] is True, report["result"]
        chosen_kinds.append(report["chosen"]["kind"])
    assert {"fix_requirements", "fix_agent_docs"} <= set(chosen_kinds)
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    for name in ("requirements", "agent_docs"):
        assert _check(obs, name)["ok"] is True, (name, _check(obs, name))
    saved = agent.load_memory(dst)
    assert saved["stats"]["fix_requirements"]["wins"] >= 1
    assert saved["stats"]["fix_agent_docs"]["wins"] >= 1
    assert saved["cycles"][-1]["checks_total"] == 25


def test_quiet_cycle_records_twenty_five_checks(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    agent.save_memory(agent.empty_memory(), dst)
    report = agent.run_cycle({"skip_ci": True, "skip_tests": True, "now": "2026-12-30T04:00:00Z"}, root=dst)
    assert report["chosen"] is None and report["result"] is None
    saved = agent.load_memory(dst)
    assert saved["cycles"][-1]["checks_total"] == 25
    assert saved["cycles"][-1]["checks_ok"] == 25
    assert saved["cycles"][-1]["result"] == "none"
    assert report["report_line"] == "agent: nothing to do \u00b7 hit rate 0% (0/0) \u00b7 0 blocked"


# -- API, memory and docs ----------------------------------------------------


def test_agent_route_still_reports_confidence_and_cycles(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        client = TestClient(create_app(state))
        res = client.get("/api/agent")
        assert res.status_code == 200 and res.headers.get("cache-control") == "no-store"
        body = res.json()
        for key in ("report_line", "per_kind", "contexts", "blocked", "cycles", "last", "last_cycle"):
            assert key in body, key
        assert re.fullmatch(r"agent: .+ \u00b7 hit rate \d+% \(\d+/\d+\) \u00b7 \d+ blocked", body["report_line"])
        for kind, stat in body["per_kind"].items():
            assert "confidence" in stat, kind
    finally:
        state.shutdown()


def test_committed_memory_is_valid_and_compact():
    path = ROOT / ".agent" / "memory.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert agent.validate_memory(raw) == (True, "memory is valid")
    assert agent._memory_health(raw, "") == (True, "memory is valid and compact")
    assert raw["contexts"] and raw["cycles"]
    summary = agent.status()
    assert summary["last"] is not None and summary["last"]["ok"] is True
    assert set(summary["per_kind"]) <= set(agent.KIND_TITLES)
    assert re.fullmatch(r"agent: .+ \u00b7 hit rate \d+% \(\d+/\d+\) \u00b7 \d+ blocked", summary["report_line"])
    assert "fix_gitignore" in agent.KIND_TITLES and "fix_requirements" in agent.KIND_TITLES


def test_whats_new_bullets_for_1_116_0_are_short():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    entries = parse_changelog(changelog, max_versions=9, max_bullets=3)
    entry = next(e for e in entries if e["version"] == "1.116.0")
    assert len(entry["bullets"]) == 3
    for bullet in entry["bullets"]:
        first = bullet.split(". ")[0]
        assert len(first) <= 160, first
    assert entry["bullets"][0].startswith("Agent learning \u2014 ")
    assert "recency" in entry["bullets"][0].lower() or "streak" in entry["bullets"][0].lower()
    assert "requirements" in entry["bullets"][1].lower() or "agent docs" in entry["bullets"][1].lower()
    assert "Tests" in entry["bullets"][2]


def test_research_note_and_docs_for_1_116_0():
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
    note = ROOT / "docs" / "research" / "round-1.116.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for needle in ("adaptive recency", "requirements", "agent docs", "smoke", "CREATE_NO_WINDOW",
                   "docs.python.org/3/library/subprocess.html", "docs.python.org/3/library/hashlib.html"):
        assert needle in text, needle
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for needle in ("CRK-Wraith-Setup-1.124.0.exe", "What 1.115.0 changes", "What 1.116.0 changes",
                   "docs/research/round-1.115.0.md", "docs/research/round-1.116.0.md",
                   "## Repo agent", "python -m crkwraith.agent run", "--skip-tests",
                   ".agent/memory.json", "hit rate", "1.124.0"):
        assert needle in readme, needle
    inventory = agent.count_tests(ROOT)
    row = f"| `tests/test_round1116.py` | {inventory['files']['test_round1116.py']} |"
    assert row in readme
    assert f"{inventory['total']} tests across {agent._number_word(len(inventory['files']))} files" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    for needle in ("1.124.0", "crkwraith/agent.py", ".agent/memory.json", "python -m crkwraith.agent run"):
        assert needle in agents, needle
