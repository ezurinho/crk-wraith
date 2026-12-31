"""crk-wraith 1.124.0: repo agent proven-pair blocks, docs checks and saved inventory."""

from __future__ import annotations

import json
import re
import shutil
from datetime import UTC, datetime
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


def _now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _fake_smoke() -> dict:
    return {"total": 17, "passed": 17, "failed": 0, "skipped": 0,
            "command": "python -m pytest -q " + " ".join(agent.SMOKE_TESTS), "errors": []}


def _write_saved(dst: Path, inventory: dict, fingerprint: str, ts: str, source: str = "full",
                 passed: int | None = None, failed: int = 0) -> Path:
    passed = inventory["total"] if passed is None else passed
    raw = {
        "total": inventory["total"], "passed": passed, "failed": failed, "skipped": 0, "errors": [],
        "files": inventory["files"], "inventory_total": inventory["total"],
        "source": source, "fingerprint": fingerprint, "ts": ts,
    }
    path = dst / ".agent" / "last-tests.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
    return path


# -- learning ----------------------------------------------------------------


def test_proven_pair_needs_three_failures_to_block():
    cand = {"kind": "refresh_checksums", "context": "presets/SHA256SUMS.txt", "score": 0.4}
    mem = agent.empty_memory()
    mem = agent.apply_outcome(mem, cand, {"ok": True, "detail": "ok"}, ts="2026-12-29T20:00:00Z")
    for i in range(2):
        mem = agent.apply_outcome(mem, cand, {"ok": False, "detail": "x"}, ts=f"2026-12-29T20:0{i + 1}:00Z")
    assert agent.streak(cand["kind"], cand["context"], mem) == 2
    assert not agent.is_blocked(cand["kind"], cand["context"], mem)
    assert mem["blocked"] == []
    mem = agent.apply_outcome(mem, cand, {"ok": False, "detail": "x"}, ts="2026-12-29T20:03:00Z")
    assert agent.is_blocked(cand["kind"], cand["context"], mem)
    entry = mem["blocked"][0]
    assert entry["failures"] == 3 and entry["since"] == "2026-12-29T20:03:00Z"
    assert entry["until"] == "2026-12-29T22:03:00Z"
    assert agent.validate_memory(mem) == (True, "memory is valid")
    assert agent._memory_health(mem, "") == (True, "memory is valid and compact")
    mem = agent.apply_outcome(mem, cand, {"ok": True, "detail": "fixed"}, ts="2026-12-29T20:04:00Z")
    assert not agent.is_blocked(cand["kind"], cand["context"], mem)
    assert agent.streak(cand["kind"], cand["context"], mem) == 0 and mem["blocked"] == []


def test_fresh_pair_still_blocks_after_two_failures():
    mem = agent.empty_memory()
    other = {"kind": "fix_gitignore", "context": "other", "score": 0.4}
    mem = agent.apply_outcome(mem, other, {"ok": True, "detail": "ok"}, ts="2026-12-29T20:00:00Z")
    cand = {"kind": "fix_gitignore", "context": ".gitignore", "score": 0.4}
    for i in range(2):
        mem = agent.apply_outcome(mem, cand, {"ok": False, "detail": "x"}, ts=f"2026-12-29T20:0{i + 1}:00Z")
    assert agent.is_blocked(cand["kind"], cand["context"], mem)
    entry = mem["blocked"][0]
    assert entry["context"] == ".gitignore" and entry["failures"] == 2
    assert entry["until"] == "2026-12-29T21:02:00Z"
    assert agent.PROVEN_BLOCK_AFTER == 3 and agent.BLOCK_AFTER == 2


def test_status_shows_proven_block_and_cooldown():
    cand = {"kind": "fix_requirements", "context": "requirements.txt", "score": 0.4}
    mem = agent.empty_memory()
    mem = agent.apply_outcome(mem, cand, {"ok": True, "detail": "ok"}, ts="2026-12-29T20:00:00Z")
    for i in range(3):
        mem = agent.apply_outcome(mem, cand, {"ok": False, "detail": "x"}, ts=f"2026-12-29T20:0{i + 1}:00Z")
    summary = agent.summarize(mem, with_last=True)
    assert summary["blocked"][0]["failures"] == 3
    assert summary["contexts"]["fix_requirements::requirements.txt"]["streak"] == 3
    assert summary["per_kind"]["fix_requirements"]["streak"] == 3
    assert agent.report_line("fix requirements", mem).endswith("1 blocked")
    assert agent.is_blocked(cand["kind"], cand["context"], mem, now="2026-12-29T21:00:00Z")
    assert not agent.is_blocked(cand["kind"], cand["context"], mem, now="2026-12-29T23:00:00Z")


# -- what's new check and action --------------------------------------------


def test_whats_new_check_passes_on_repo_copy_and_normalizes_markup(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "whats_new")
    assert check["ok"] is True and "matches 3 CHANGELOG bullets" in check["detail"]
    links = _check(obs, "docs_links")
    assert links["ok"] is True and "local markdown links resolve" in links["detail"]
    assert obs["summary"]["checks_total"] == 25
    assert obs["inventory"]["source"] == "scan"
    readme_path = dst / "README.md"
    readme = readme_path.read_text(encoding="utf-8")
    section = readme[readme.index("## What 1.124.0 changes"):readme.index("## What 1.118.0 changes")]
    plain = section.replace("**", "").replace("`", "")
    readme_path.write_text(readme.replace(section, plain), encoding="utf-8")
    ok, detail = agent._whats_new_check(dst, "1.124.0")
    assert ok is True and "matches 3 CHANGELOG bullets" in detail


def test_whats_new_check_catches_mismatch_and_missing_and_syncs(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    readme_path = dst / "README.md"
    original = readme_path.read_text(encoding="utf-8")
    broken = original.replace("exploration now discounts old kind tries with the same one-day half-life as the kind rate", "exploration now breaks old kind tries with the same one-day half-life as the kind rate", 1)
    readme_path.write_text(broken, encoding="utf-8")
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "whats_new")
    assert check["ok"] is False and "does not match CHANGELOG" in check["detail"]
    cand = next(item for item in agent.decide(obs, memory=agent.empty_memory())
                if item["kind"] == "sync_whats_new")
    assert cand["context"] == "README.md" and cand["base"] == 0.68
    assert cand["score"] == pytest.approx(0.68 * 0.625)
    assert cand["title"] == "sync what's new"
    before = readme_path.read_text(encoding="utf-8")
    dry = agent.act(cand, {"dry_run": True}, root=dst)
    assert dry["ok"] is True and dry["changed"] is True and dry["detail"].startswith("would sync")
    assert readme_path.read_text(encoding="utf-8") == before
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True and res["detail"].startswith("synced")
    assert _check(agent.observe(dst, {"skip_ci": True, "skip_tests": True}), "whats_new")["ok"] is True
    assert agent.act(cand, {}, root=dst)["changed"] is False

    heading = "## What 1.124.0 changes"
    text = readme_path.read_text(encoding="utf-8")
    start = text.index(heading)
    end = text.index("## What 1.118.0 changes", start)
    readme_path.write_text(text[:start] + text[end:], encoding="utf-8")
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "whats_new")
    assert check["ok"] is False and "README has no What 1.124.0 changes section" in check["detail"]
    added = agent.act(cand, {}, root=dst)
    assert added["ok"] is True and added["changed"] is True
    fixed = readme_path.read_text(encoding="utf-8")
    assert heading in fixed and fixed.index(heading) < fixed.index("## What 1.118.0 changes")
    assert _check(agent.observe(dst, {"skip_ci": True, "skip_tests": True}), "whats_new")["ok"] is True
    assert agent.act(cand, {}, root=dst)["changed"] is False


def test_sync_whats_new_fails_honestly_without_changelog_bullets(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    path = dst / "CHANGELOG.md"
    text = path.read_text(encoding="utf-8")
    start = text.index("## 1.124.0")
    end = text.index("## 1.118.0", start)
    section = "## 1.124.0 — 2026-12-30\n\n### Added\n\nNo bullets here.\n\n"
    path.write_text(text[:start] + section + text[end:], encoding="utf-8")
    cand = {"kind": "sync_whats_new", "context": "README.md", "score": 0.4}
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is False and res["changed"] is False
    assert "CHANGELOG has no 1.124.0 bullets" in res["detail"]


# -- docs links check and action --------------------------------------------


def test_docs_links_check_catches_broken_link_and_fixes_it(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    readme_path = dst / "README.md"
    original = readme_path.read_text(encoding="utf-8")
    broken = original.replace("](docs/research/round-1.124.0.md)", "](round-1.124.0.md#sources)", 1)
    readme_path.write_text(broken, encoding="utf-8")
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    check = _check(obs, "docs_links")
    assert check["ok"] is False and "broken links:" in check["detail"] and "README.md" in check["detail"]
    cand = next(item for item in agent.decide(obs, memory=agent.empty_memory())
                if item["kind"] == "fix_docs_links")
    assert cand["context"] == "docs_links" and cand["base"] == 0.62
    assert cand["score"] == pytest.approx(0.62 * 0.625)
    assert cand["title"] == "fix docs links"
    before = readme_path.read_text(encoding="utf-8")
    dry = agent.act(cand, {"dry_run": True}, root=dst)
    assert dry["ok"] is True and dry["changed"] is True and dry["detail"].startswith("would fix")
    assert readme_path.read_text(encoding="utf-8") == before
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True and res["detail"].startswith("fixed")
    fixed = readme_path.read_text(encoding="utf-8")
    assert "[docs/research/round-1.124.0.md](docs/research/round-1.124.0.md#sources)" in fixed
    assert "](round-1.124.0.md#sources)" not in fixed
    assert _check(agent.observe(dst, {"skip_ci": True, "skip_tests": True}), "docs_links")["ok"] is True
    assert agent.act(cand, {}, root=dst)["changed"] is False


def test_fix_docs_links_fails_honestly_for_missing_or_ambiguous(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    readme_path = dst / "README.md"
    original = readme_path.read_text(encoding="utf-8")
    readme_path.write_text(original + "\n[missing](docs/nope.md)\n", encoding="utf-8")
    cand = {"kind": "fix_docs_links", "context": "docs_links", "score": 0.4}
    before = readme_path.read_text(encoding="utf-8")
    missing = agent.act(cand, {}, root=dst)
    assert missing["ok"] is False and missing["changed"] is False
    assert "could not fix links:" in missing["detail"] and "docs/nope.md" in missing["detail"]
    assert readme_path.read_text(encoding="utf-8") == before

    readme_path.write_text(original, encoding="utf-8")
    shutil.copy2(dst / "docs" / "research" / "round-1.124.0.md", dst / "docs" / "round-1.124.0.md")
    ambiguous = original.replace("](docs/research/round-1.124.0.md)", "](round-1.124.0.md)", 1)
    readme_path.write_text(ambiguous, encoding="utf-8")
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is False and res["changed"] is False
    assert "could not fix links:" in res["detail"]
    assert readme_path.read_text(encoding="utf-8") == ambiguous


def test_docs_links_ignores_external_anchor_and_code_fence_links(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    readme_path = dst / "README.md"
    extra = ("\n[site](https://example.com/x)\n[top](#top)\n[mail](mailto:a@b.c)\n"
             "```md\n[inside](missing-code.md)\n```\n")
    readme_path.write_text(readme_path.read_text(encoding="utf-8") + extra, encoding="utf-8")
    ok, detail = agent._docs_links_check(dst)
    assert ok is True and "broken" not in detail
    assert "local markdown links resolve" in detail


def test_fix_docs_links_preserves_fragment_query_and_title(tmp_path):
    dst = tmp_path / "repo"
    (dst / "docs").mkdir(parents=True)
    (dst / "docs" / "target.md").write_text("# Target\n", encoding="utf-8")
    (dst / "README.md").write_text('[x](old/target.md?x=1#part "title")\n', encoding="utf-8")
    cand = {"kind": "fix_docs_links", "context": "docs_links", "score": 0.4}
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True
    text = (dst / "README.md").read_text(encoding="utf-8")
    assert '[x](docs/target.md?x=1#part "title")' in text


def test_fix_docs_links_leaves_valid_and_external_links_untouched(tmp_path):
    dst = tmp_path / "repo"
    (dst / "docs").mkdir(parents=True)
    (dst / "docs" / "a.md").write_text("# A\n", encoding="utf-8")
    (dst / "docs" / "b.md").write_text("# B\n", encoding="utf-8")
    original = ("[a](docs/a.md)\n[e](https://example.com/x)\n[b](old/b.md)\n")
    (dst / "README.md").write_text(original, encoding="utf-8")
    cand = {"kind": "fix_docs_links", "context": "docs_links", "score": 0.4}
    res = agent.act(cand, {}, root=dst)
    assert res["ok"] is True and res["changed"] is True
    fixed = (dst / "README.md").read_text(encoding="utf-8")
    assert "[a](docs/a.md)" in fixed
    assert "[e](https://example.com/x)" in fixed
    assert "[b](docs/b.md)" in fixed
    assert agent.act(cand, {}, root=dst)["changed"] is False


# -- faster observe ----------------------------------------------------------


def test_saved_inventory_reused_when_fingerprint_matches(tmp_path, monkeypatch):
    dst = _copy_repo(tmp_path, memory=True)
    inventory = agent.count_tests(dst)
    _write_saved(dst, inventory, agent._tests_fingerprint(dst), _now_iso())

    def boom(*args, **kwargs):
        raise AssertionError("saved inventory and tests should be reused")

    monkeypatch.setattr(agent, "count_tests", boom)
    monkeypatch.setattr(agent, "_run_pytest", boom)
    obs = agent.observe(dst, {"skip_ci": True})
    assert obs["inventory"]["source"] == "saved"
    assert obs["inventory"]["total"] == inventory["total"]
    assert obs["tests"]["source"] == "saved"
    assert obs["summary"]["checks_total"] == 25
    assert obs["summary"]["checks_ok"] == 25 and obs["errors"] == []


def test_saved_inventory_invalidated_by_fingerprint_or_bad_file(tmp_path, monkeypatch):
    dst = _copy_repo(tmp_path, memory=True)
    inventory = agent.count_tests(dst)
    fp = agent._tests_fingerprint(dst)
    _write_saved(dst, inventory, fp, _now_iso())
    real_count = agent.count_tests
    calls: list[int] = []

    def counting(root):
        calls.append(1)
        return real_count(root)

    monkeypatch.setattr(agent, "count_tests", counting)
    test_file = dst / "tests" / "test_round1117.py"
    test_file.write_text(test_file.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    assert obs["inventory"]["source"] == "scan" and len(calls) == 1
    raw = json.loads((dst / ".agent" / "last-tests.json").read_text(encoding="utf-8"))
    raw["fingerprint"] = agent._tests_fingerprint(dst)
    raw["inventory_total"] = raw["inventory_total"] + 1
    (dst / ".agent" / "last-tests.json").write_text(json.dumps(raw), encoding="utf-8")
    calls.clear()
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    assert obs["inventory"]["source"] == "scan" and len(calls) == 1


def test_observe_saves_inventory_and_smoke_then_reuses_both(tmp_path, monkeypatch):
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
    assert first["inventory"]["source"] == "scan" and first["tests"]["source"] == "smoke"
    assert len(calls) == 1
    raw = json.loads(saved.read_text(encoding="utf-8"))
    assert raw["files"] == agent.count_tests(dst)["files"]
    assert raw["inventory_total"] == agent.count_tests(dst)["total"]
    assert raw["fingerprint"] == agent._tests_fingerprint(dst)
    assert raw["source"] == "smoke" and raw["passed"] == 17

    def boom(*args, **kwargs):
        raise AssertionError("second observe should reuse both caches")

    monkeypatch.setattr(agent, "count_tests", boom)
    second = agent.observe(dst, {"skip_ci": True})
    assert second["inventory"]["source"] == "saved"
    assert second["tests"]["source"] == "saved-smoke"
    assert len(calls) == 1


# -- rules and cycles --------------------------------------------------------


def test_decide_includes_new_candidates_and_sorted():
    obs = {
        "checks": [
            {"name": "whats_new", "ok": False, "detail": "README What 1.124.0 changes does not match CHANGELOG"},
            {"name": "docs_links", "ok": False, "detail": "broken links: README.md: x"},
        ],
        "version_pins": {},
    }
    cands = agent.decide(obs, memory=agent.empty_memory())
    by_kind = {item["kind"]: item for item in cands}
    assert by_kind["sync_whats_new"]["score"] == pytest.approx(0.68 * 0.625)
    assert by_kind["fix_docs_links"]["score"] == pytest.approx(0.62 * 0.625)
    assert [item["kind"] for item in cands] == ["sync_whats_new", "fix_docs_links"]
    assert agent.title_for_kind("sync_whats_new") == "sync what's new"
    assert agent.title_for_kind("fix_docs_links") == "fix docs links"


def test_run_cycle_fixes_new_drift_on_copy(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    readme_path = dst / "README.md"
    text = readme_path.read_text(encoding="utf-8")
    text = text.replace("exploration now discounts old kind tries with the same one-day half-life as the kind rate", "exploration now breaks old kind tries with the same one-day half-life as the kind rate", 1)
    text = text.replace("](docs/research/round-1.124.0.md)", "](round-1.124.0.md)", 1)
    readme_path.write_text(text, encoding="utf-8")
    chosen_kinds: list[str] = []
    for _ in range(8):
        report = agent.run_cycle({"skip_ci": True, "skip_tests": True}, root=dst)
        if report["chosen"] is None:
            break
        assert report["result"]["ok"] is True, report["result"]
        chosen_kinds.append(report["chosen"]["kind"])
    assert {"sync_whats_new", "fix_docs_links"} <= set(chosen_kinds)
    obs = agent.observe(dst, {"skip_ci": True, "skip_tests": True})
    for name in ("whats_new", "docs_links"):
        assert _check(obs, name)["ok"] is True, (name, _check(obs, name))
    saved = agent.load_memory(dst)
    assert saved["stats"]["sync_whats_new"]["wins"] >= 1
    assert saved["stats"]["fix_docs_links"]["wins"] >= 1
    assert saved["cycles"][-1]["checks_total"] == 25


def test_quiet_cycle_records_twenty_five_checks(tmp_path):
    dst = _copy_repo(tmp_path, memory=True)
    agent.save_memory(agent.empty_memory(), dst)
    report = agent.run_cycle({"skip_ci": True, "skip_tests": True, "now": "2026-12-30T08:00:00Z"}, root=dst)
    assert report["chosen"] is None and report["result"] is None
    saved = agent.load_memory(dst)
    assert saved["cycles"][-1]["checks_total"] == 25
    assert saved["cycles"][-1]["checks_ok"] == 25
    assert saved["cycles"][-1]["result"] == "none"
    assert report["report_line"] == "agent: nothing to do \u00b7 hit rate 0% (0/0) \u00b7 0 blocked"


# -- memory and docs ---------------------------------------------------------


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
    assert "sync_whats_new" in agent.KIND_TITLES and "fix_docs_links" in agent.KIND_TITLES


def test_whats_new_bullets_for_1_117_0_are_short():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    entries = parse_changelog(changelog, max_versions=8, max_bullets=3)
    entry = next(e for e in entries if e["version"] == "1.117.0")
    assert len(entry["bullets"]) == 3
    for bullet in entry["bullets"]:
        first = bullet.split(". ")[0]
        assert len(first) <= 160, first
    assert entry["bullets"][0].startswith("Agent learning \u2014 ")
    assert "three failures" in entry["bullets"][0].lower()
    assert "whatsnew" in entry["bullets"][1].lower() or "docslinks" in entry["bullets"][1].lower()
    assert "Tests" in entry["bullets"][2]


def test_research_note_and_docs_for_1_117_0():
    assert __version__ == "1.124.0"
    assert 'version = "1.124.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.124.0" in changelog
    assert "Agent learning" in changelog
    assert BUNDLED[0]["version"] == "1.124.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.124.0", "1.123.0", "1.122.0", "1.121.0"]
    assert len(BUNDLED) == 12
    assert not any(e["version"] == "1.110.0" for e in BUNDLED)
    assert any(e["version"] == "1.74.0" for e in BUNDLED)
    note = ROOT / "docs" / "research" / "round-1.117.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for needle in ("proven", "what's new", "docs links", "inventory", "smoke", "CREATE_NO_WINDOW",
                   "docs.python.org/3/library/subprocess.html", "docs.python.org/3/library/hashlib.html"):
        assert needle in text, needle
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for needle in ("CRK-Wraith-Setup-1.124.0.exe", "What 1.116.0 changes", "What 1.117.0 changes",
                   "What 1.124.0 changes", "docs/research/round-1.116.0.md",
                   "docs/research/round-1.117.0.md", "## Repo agent", "python -m crkwraith.agent run",
                   "--skip-tests", ".agent/memory.json", "hit rate", "1.124.0"):
        assert needle in readme, needle
    inventory = agent.count_tests(ROOT)
    row = f"| `tests/test_round1117.py` | {inventory['files']['test_round1117.py']} |"
    assert row in readme
    assert f"{inventory['total']} tests across {agent._number_word(len(inventory['files']))} files" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    for needle in ("1.124.0", "crkwraith/agent.py", ".agent/memory.json", "python -m crkwraith.agent run"):
        assert needle in agents, needle
