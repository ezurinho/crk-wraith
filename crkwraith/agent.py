"""Repo agent: one small autonomous loop for the crk-wraith repo.

No LLM, no chat. Every cycle runs OBSERVE -> DECIDE -> ACT -> LEARN on real
repo checks and saves the outcome in ``.agent/memory.json`` so the next
decision is better.

CLI::

    python -m crkwraith.agent run [--dry-run] [--json] [--tests]
    python -m crkwraith.agent status [--json]
    python -m crkwraith.agent reset-memory
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import math
import os
import re
import subprocess
import sys
import time
import tomllib
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
REPO = "ezurinho/crk-wraith"
MEMORY_VERSION = 1
HISTORY_MAX = 200
CYCLES_MAX = 50
BLOCK_AFTER = 2
PROVEN_BLOCK_AFTER = 3
COOLDOWN_S = 3600
COOLDOWN_MAX_S = 86400
RECENCY_WINDOW = 5
RECENCY_WEIGHT = 0.35
RECENCY_STREAK_WEIGHT = 0.55
RECENCY_STREAK_MIN = 2
RECENCY_MIN = 3
RECENCY_HALF_LIFE_S = 24 * 3600
RECENCY_TIME_MIN_SPAN_S = 3600
CONTEXT_HALF_LIFE_S = 24 * 3600
CONTEXT_MIN_AGE_S = 3600
CONTEXT_PRIOR = 2
KIND_HALF_LIFE_S = 24 * 3600
KIND_MIN_AGE_S = 3600
KIND_PRIOR = 2
CONFIDENCE_PRIOR = 4
EXPLORE_WEIGHT = 0.08
SMOKE_MAX_AGE_S = 6 * 3600
CREATE_NO_WINDOW = 0x08000000
MEMORY_REL = Path(".agent") / "memory.json"
LAST_TESTS_REL = Path(".agent") / "last-tests.json"
CHECKSUMS_REL = Path("presets") / "SHA256SUMS.txt"
GITIGNORE_REL = Path(".gitignore")
GITATTRIBUTES_REL = Path(".gitattributes")
GITATTRIBUTES_REQUIRED = (
    "* text=auto eol=lf",
    "*.py text eol=lf",
    "*.js text eol=lf",
    "*.css text eol=lf",
    "*.html text eol=lf",
    "*.png binary",
    "*.jpg binary",
    "*.ico binary",
)
GITIGNORE_REQUIRED = (
    "__pycache__/",
    "*.py[cod]",
    ".pytest_cache/",
    ".venv/",
    "dist/",
    "build/",
    ".agent/last-tests.json",
    ".agent/memory.archive-*.json",
)
SMOKE_TESTS = ("tests/test_release.py", "tests/test_changelog.py", "tests/test_launchers.py")
RUNTIME_DEPS = ("fastapi", "uvicorn", "cv2", "numpy")

KIND_TITLES = {
    "repair_memory": "repair agent memory",
    "sync_pyproject_version": "sync pyproject version",
    "fix_readme_version": "fix README version",
    "sync_bundled_version": "sync bundled changelog",
    "fix_readme_truth": "fix README test counts",
    "fix_docs_index": "fix docs index",
    "refresh_checksums": "refresh preset checksums",
    "fix_gitignore": "fix gitignore",
    "fix_gitattributes": "fix gitattributes",
    "compact_memory": "compact agent memory",
    "fix_requirements": "fix requirements",
    "fix_agent_docs": "fix agent docs",
    "sync_whats_new": "sync what's new",
    "fix_docs_links": "fix docs links",
    "fix_agents_layout": "fix agents layout",
    "fix_stale_test_rows": "remove stale test rows",
    "fix_changelog_notes": "link changelog research notes",
    "fix_workflow_timeouts": "fix workflow timeouts",
    "fix_ci_deps": "fix CI dependencies",
}

AGENT_DOC_SECTION = """## Repo agent

This repo has one small autonomous agent. It has no LLM and is not a chatbot.
It runs the same loop as the other ezurinho repos:

1. **Observe**: read the repo checks and the smoke test run.
2. **Decide**: score the real actions with the learned success rate.
3. **Act**: run the best action that is not blocked.
4. **Learn**: save every result in `.agent/memory.json`.

The dashboard sidebar shows one line from the saved memory:

`agent: fix docs index \u00b7 hit rate 100% (4/4) \u00b7 0 blocked`

```pwsh
python -m crkwraith.agent run
python -m crkwraith.agent status
python -m crkwraith.agent reset-memory
```

`python agent.py run` is the same CLI. Memory file: `.agent/memory.json`
(schema version 1).
"""

AGENT_DOC_LINE = (
    '      <div class="agent-line" id="agentLine" data-state="idle" data-blocked="0" '
    'title="Repo agent: last decision, hit rate and blocked actions">'
    '<i class="agent-dot" aria-hidden="true"></i>'
    '<span class="agent-text" id="agentText">'
    'agent: nothing to do \u00b7 hit rate 0% (0/0) \u00b7 0 blocked</span></div>\n'
)

_VERSION_LINE_RE = re.compile(r'^__version__\s*=\s*["\']([^"\']+)["\']', re.M)
_PROJECT_VERSION_RE = re.compile(r'(?m)^version\s*=\s*"([^"]+)"')
_CHANGELOG_HEADING_RE = re.compile(r"^##\s+([0-9]+\.[0-9]+\.[0-9]+)\b\s*(?:[-\u2014]\s*(.*))?$")
_MARKUP_RE = re.compile(r"[`*_]")
_TEST_ROW_RE = re.compile(r"^\| `tests/([^`]+)` \| (\d+) \|(.*)$", re.M)
_TEST_ROW_ANY_RE = re.compile(r"^\| `tests/[^`]+` \| \d+ \|.*$", re.M)
_SHA_LINE_RE = re.compile(r"^([0-9a-f]{64})\s+\*?(.+)$")
_REQ_LINE_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)\s*(.*)$")
_MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\n]+)\)")
_MD_EXTERNAL_PREFIXES = ("#", "http://", "https://", "mailto:", "drive://", "data:", "//")
_INLINE_CODE_RE = re.compile(r"(`+)(.+?)\1")


def _mask_inline_code(line: str) -> str:
    """Blank out inline code spans so links shown as code are not treated as links."""
    return _INLINE_CODE_RE.sub(lambda match: " " * len(match.group(0)), line)
_SPANISH_CHARS = re.compile(r"[\u00bf\u00a1\u00f1\u00e1\u00e9\u00ed\u00f3\u00fa\u00fc]", re.I)
_SPANISH_WORD_SET = frozenset("""
hola gracias espanol configuracion informacion busqueda tambien aqui asi esta estan pero porque
cuando donde desde hasta entre sobre para que por una esto todo nada siempre nunca ahora bueno
buena nuevo nueva hacer puede debe tiene hace todos todas otro otra mismo misma fue decir saber
querer llegar pasar quedar poner parecer creer hablar llevar dejar seguir encontrar venir pensar
salir volver tomar conocer vivir sentir tratar mirar contar empezar esperar buscar existir entrar
trabajar escribir perder producir ocurrir entender pedir recibir recordar terminar permitir
aparecer conseguir comenzar suponer cambiar presentar crear abrir considerar acabar convertir
ganar formar traer partir morir aceptar realizar necesitar resultar caer mantener archivo carpeta
ventana usuario informe ejecutar prueba pruebas hoy ayer semana hora minuto segundo jugar juego
mejor peor grande pequeno rapido lento facil dificil abierto cerrado encendido apagado arriba
abajo izquierda derecha centro lista listo hecho fallo aviso texto palabra frase linea punto
guion signo fondo borde sombra fuente tamano ancho alto bajo largo corto claro oscuro blanco
negro rojo verde azul amarillo naranja morado rosa gris marron
""".split())
_WORD_RE = re.compile(r"[a-z]+")
_ENGLISH_FILES = (
    "README.md", "CHANGELOG.md", "AGENTS.md", "pyproject.toml", "requirements.txt",
    "installer/CRK-Wraith.iss", "start.ps1", "start.bat", "start-hidden.vbs", "run.py",
)
_ENGLISH_GLOBS = ("docs/*.md", "docs/research/*.md", "crkwraith/*.py", "tools/*.py",
                  "scripts/*.py", "web/*")


# --------------------------------------------------------------------------- #
# small helpers
# --------------------------------------------------------------------------- #


def _root(root: Path | str | None = None) -> Path:
    return Path(root).resolve() if root else ROOT


def _now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def _hidden_kwargs() -> dict[str, Any]:
    if os.name != "nt":
        return {}
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = subprocess.SW_HIDE
    return {"creationflags": CREATE_NO_WINDOW, "startupinfo": info}


def _result(ok: bool, changed: bool, detail: str) -> dict[str, Any]:
    return {"ok": bool(ok), "changed": bool(changed), "detail": str(detail)}


def _check(name: str, ok: bool, detail: str) -> dict[str, Any]:
    return {"name": name, "ok": bool(ok), "detail": str(detail)}


def _count(value: Any) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return 0
    return number if number > 0 else 0


def _clamp01(value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, min(1.0, number))


def _number_word(number: int) -> str:
    ones = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
            "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen",
            "eighteen", "nineteen"]
    tens = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
    n = max(0, int(number))
    if n < 20:
        return ones[n]
    if n < 100:
        rest = n % 10
        return tens[n // 10] + (f"-{ones[rest]}" if rest else "")
    if n < 1000:
        rest = n % 100
        head = f"{ones[n // 100]} hundred"
        if not rest:
            return head
        tail = _number_word(rest)
        return f"{head} {tail}"
    return str(n)


def _number_from_word(text: str) -> int | None:
    words = {
        "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
        "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
        "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
        "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
        "seventy": 70, "eighty": 80, "ninety": 90,
    }
    parts = text.strip().lower().replace(" and ", " ").split()
    if not parts:
        return None
    total = 0
    for part in parts:
        if part == "hundred":
            total = max(1, total) * 100
            continue
        for piece in part.split("-"):
            if piece not in words:
                return None
            total += words[piece]
    return total


def title_for_kind(kind: str) -> str:
    return KIND_TITLES.get(kind, str(kind).replace("_", " "))


# --------------------------------------------------------------------------- #
# memory
# --------------------------------------------------------------------------- #


def memory_path(root: Path | str | None = None) -> Path:
    return _root(root) / MEMORY_REL


def empty_memory() -> dict[str, Any]:
    return {"version": MEMORY_VERSION, "stats": {}, "contexts": {}, "blocked": [], "history": [], "cycles": []}


def context_key(kind: str, context: str) -> str:
    return f"{kind}::{context}"


def sanitize_memory(raw: Any) -> dict[str, Any]:
    """Keep only valid fields so a hand-edited or older file never crashes a cycle."""
    out = empty_memory()
    if not isinstance(raw, dict):
        return out
    stats = raw.get("stats")
    if isinstance(stats, dict):
        for kind, stat in stats.items():
            if not kind or not isinstance(stat, dict):
                continue
            wins = _count(stat.get("wins"))
            losses = _count(stat.get("losses"))
            tries = max(_count(stat.get("tries")), wins + losses)
            if not wins and not losses and not tries:
                continue
            out["stats"][str(kind)] = {
                "wins": wins,
                "losses": losses,
                "tries": tries,
                "last": str(stat.get("last") or ""),
            }
    contexts = raw.get("contexts")
    if isinstance(contexts, dict):
        for key, stat in contexts.items():
            if not key or not isinstance(stat, dict):
                continue
            kind = str(stat.get("kind") or "")
            context = str(stat.get("context") if stat.get("context") is not None else "")
            if not kind:
                continue
            wins = _count(stat.get("wins"))
            losses = _count(stat.get("losses"))
            tries = max(_count(stat.get("tries")), wins + losses)
            streak = _count(stat.get("streak"))
            if not tries and not streak:
                continue
            out["contexts"][str(key)] = {
                "kind": kind,
                "context": context,
                "wins": wins,
                "losses": losses,
                "tries": tries,
                "last": str(stat.get("last") or ""),
                "streak": streak,
            }
    blocked = raw.get("blocked")
    if isinstance(blocked, list):
        seen: set[tuple[str, str]] = set()
        for item in blocked:
            if not isinstance(item, dict) or not item.get("kind"):
                continue
            kind = str(item["kind"])
            context = str(item.get("context") if item.get("context") is not None else "repo")
            key = (kind, context)
            if key in seen:
                continue
            seen.add(key)
            until = item.get("until")
            out["blocked"].append({
                "kind": kind,
                "context": context,
                "failures": max(BLOCK_AFTER, _count(item.get("failures")) or BLOCK_AFTER),
                "since": str(item.get("since") or ""),
                "until": str(until) if isinstance(until, str) else "",
            })
    history = raw.get("history")
    if isinstance(history, list):
        rows: list[dict[str, Any]] = []
        for item in history:
            if not isinstance(item, dict) or not item.get("kind") or not isinstance(item.get("ok"), bool):
                continue
            try:
                score = float(item.get("score"))
            except (TypeError, ValueError):
                score = 0.0
            rows.append({
                "ts": str(item.get("ts") or ""),
                "kind": str(item["kind"]),
                "context": str(item.get("context") if item.get("context") is not None else "repo"),
                "score": score,
                "ok": bool(item["ok"]),
                "detail": str(item.get("detail") or ""),
            })
        out["history"] = rows[-HISTORY_MAX:]
    cycles = raw.get("cycles")
    if isinstance(cycles, list):
        rows = []
        for item in cycles:
            if not isinstance(item, dict):
                continue
            result = str(item.get("result") or "none")
            if result not in ("ok", "failed", "none"):
                result = "none"
            rows.append({
                "ts": str(item.get("ts") or ""),
                "version": str(item.get("version") or ""),
                "checks_ok": _count(item.get("checks_ok")),
                "checks_total": _count(item.get("checks_total")),
                "tests_passed": _count(item.get("tests_passed")),
                "tests_total": _count(item.get("tests_total")),
                "chosen": str(item.get("chosen") or ""),
                "result": result,
                "skipped": _count(item.get("skipped")),
            })
        out["cycles"] = rows[-CYCLES_MAX:]
    return out


def validate_memory(raw: Any) -> tuple[bool, str]:
    """Strict schema check used by the memory_valid signal."""
    if not isinstance(raw, dict):
        return False, "memory is not an object"
    if raw.get("version") != MEMORY_VERSION:
        return False, f"memory version is not {MEMORY_VERSION}"
    if not isinstance(raw.get("stats"), dict):
        return False, "memory stats is not an object"
    if not isinstance(raw.get("blocked"), list):
        return False, "memory blocked is not a list"
    if not isinstance(raw.get("history"), list):
        return False, "memory history is not a list"
    for kind, stat in raw["stats"].items():
        if not isinstance(kind, str) or not kind or not isinstance(stat, dict):
            return False, f"stat {kind!r} is not an object"
        for field in ("wins", "losses", "tries"):
            value = stat.get(field)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                return False, f"stat {kind} has a bad {field}"
        if not isinstance(stat.get("last"), str):
            return False, f"stat {kind} has a bad last time"
    contexts = raw.get("contexts", {})
    if not isinstance(contexts, dict):
        return False, "memory contexts is not an object"
    for key, stat in contexts.items():
        if not isinstance(key, str) or not key or not isinstance(stat, dict):
            return False, f"context stat {key!r} is not an object"
        for field in ("kind", "context", "last"):
            if not isinstance(stat.get(field), str):
                return False, f"context stat {key} has a bad {field}"
        if not stat.get("kind"):
            return False, f"context stat {key} has no kind"
        for field in ("wins", "losses", "tries", "streak"):
            value = stat.get(field)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                return False, f"context stat {key} has a bad {field}"
    for index, item in enumerate(raw["blocked"]):
        if not isinstance(item, dict) or not isinstance(item.get("kind"), str) or not item["kind"]:
            return False, f"blocked entry {index} has no kind"
        if not isinstance(item.get("context"), str):
            return False, f"blocked entry {index} has no context"
        failures = item.get("failures")
        if isinstance(failures, bool) or not isinstance(failures, int) or failures < BLOCK_AFTER:
            return False, f"blocked entry {index} has fewer than {BLOCK_AFTER} failures"
        if not isinstance(item.get("since"), str):
            return False, f"blocked entry {index} has no since time"
        if "until" in item and not isinstance(item.get("until"), str):
            return False, f"blocked entry {index} has a bad until time"
    for index, item in enumerate(raw["history"]):
        if not isinstance(item, dict) or not isinstance(item.get("kind"), str) or not item["kind"]:
            return False, f"history entry {index} has no kind"
        if not isinstance(item.get("context"), str):
            return False, f"history entry {index} has no context"
        if not isinstance(item.get("ok"), bool):
            return False, f"history entry {index} has no ok flag"
        if not isinstance(item.get("ts"), str):
            return False, f"history entry {index} has no time"
        score = item.get("score")
        if isinstance(score, bool) or not isinstance(score, (int, float)):
            return False, f"history entry {index} has a bad score"
        if not isinstance(item.get("detail"), str):
            return False, f"history entry {index} has a bad detail"
    cycles = raw.get("cycles", [])
    if not isinstance(cycles, list):
        return False, "memory cycles is not a list"
    for index, item in enumerate(cycles):
        if not isinstance(item, dict):
            return False, f"cycle entry {index} is not an object"
        for field in ("ts", "version", "chosen", "result"):
            if not isinstance(item.get(field), str):
                return False, f"cycle entry {index} has a bad {field}"
        if item.get("result") not in ("ok", "failed", "none"):
            return False, f"cycle entry {index} has a bad result"
        for field in ("checks_ok", "checks_total", "tests_passed", "tests_total", "skipped"):
            value = item.get(field)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                return False, f"cycle entry {index} has a bad {field}"
    return True, "memory is valid"


def read_memory_file(root: Path | str | None = None) -> tuple[Any, str]:
    path = memory_path(root)
    if not path.is_file():
        return None, "missing"
    try:
        return json.loads(path.read_text(encoding="utf-8")), ""
    except (OSError, ValueError) as exc:
        return None, f"bad json: {exc}"


def load_memory(root: Path | str | None = None) -> dict[str, Any]:
    raw, err = read_memory_file(root)
    if err:
        return empty_memory()
    return sanitize_memory(raw)


def save_memory(memory: dict[str, Any], root: Path | str | None = None) -> None:
    _atomic_write(memory_path(root), json.dumps(sanitize_memory(memory), indent=2) + "\n")


def _archive_memory(root: Path) -> str:
    path = memory_path(root)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    base = f"memory.archive-{stamp}"
    target = path.parent / f"{base}.json"
    n = 1
    while target.exists():
        target = path.parent / f"{base}-{n}.json"
        n += 1
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(path.read_bytes())
    return target.relative_to(_root(root)).as_posix()


def reset_memory(root: Path | str | None = None) -> dict[str, Any]:
    """Archive the current memory (when there is one) and start fresh."""
    path = memory_path(root)
    archived = ""
    if path.is_file():
        archived = _archive_memory(root)
    save_memory(empty_memory(), root)
    return {"ok": True, "archived": archived, "memory_file": MEMORY_REL.as_posix()}


# --------------------------------------------------------------------------- #
# learning
# --------------------------------------------------------------------------- #


def _parse_ts(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(UTC)
    except ValueError:
        return None


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _moment(value: Any = None) -> datetime:
    return _parse_ts(value) or datetime.now(UTC)


def cooldown_for(failures: int, base_s: float | None = None) -> int:
    """Seconds to wait before a blocked pair may be tried again (doubles on each failure)."""
    base = COOLDOWN_S if base_s is None else max(0.0, float(base_s))
    extra = max(0, int(failures) - BLOCK_AFTER)
    return int(min(COOLDOWN_MAX_S, base * (2 ** extra)))


def laplace_rate(wins: int, losses: int) -> float:
    return (wins + 1) / (wins + losses + 2)


def confidence_for(tries: int) -> float:
    """Confidence grows with evidence: tries / (tries + 4)."""
    count = _count(tries)
    return count / (count + CONFIDENCE_PRIOR) if count else 0.0


def context_rate(kind: str, context: str, memory: dict[str, Any] | None = None) -> float | None:
    mem = sanitize_memory(memory) if memory is not None else empty_memory()
    stat = mem["contexts"].get(context_key(kind, context))
    if not stat or stat["tries"] <= 0:
        return None
    return laplace_rate(stat["wins"], stat["losses"])


def _recent_rows(history: list[dict[str, Any]], kind: str, context: str | None = None) -> list[dict[str, Any]]:
    rows = [item for item in history
            if item.get("kind") == kind and (context is None or item.get("context") == context)]
    if len(rows) < RECENCY_MIN and context is not None:
        rows = [item for item in history if item.get("kind") == kind]
    return rows[-RECENCY_WINDOW:]


def _recency_weights(rows: list[dict[str, Any]]) -> list[float]:
    """Half-life decay by timestamp when the window spans more than an hour."""
    stamps = [_parse_ts(item.get("ts")) for item in rows]
    if any(stamp is None for stamp in stamps):
        return [1.0] * len(rows)
    newest = max(stamps)
    span = (newest - min(stamps)).total_seconds()
    if span <= RECENCY_TIME_MIN_SPAN_S:
        return [1.0] * len(rows)
    return [0.5 ** ((newest - stamp).total_seconds() / RECENCY_HALF_LIFE_S) for stamp in stamps]


def _recent_rate(history: list[dict[str, Any]], kind: str, context: str | None = None) -> float | None:
    rows = _recent_rows(history, kind, context)
    if len(rows) < RECENCY_MIN:
        return None
    weights = _recency_weights(rows)
    wins = sum(weight for item, weight in zip(rows, weights, strict=True) if item.get("ok"))
    losses = sum(weight for item, weight in zip(rows, weights, strict=True) if not item.get("ok"))
    return laplace_rate(wins, losses)


def _evidence_decay(history: list[dict[str, Any]], last_value: Any,
                    min_age_s: float, half_life_s: float) -> float:
    """Weight of stored evidence: 1.0 when recent, half-life decay when old."""
    last = _parse_ts(last_value)
    if last is None:
        return 1.0
    stamps = [stamp for stamp in (_parse_ts(item.get("ts")) for item in history) if stamp is not None]
    if not stamps:
        return 1.0
    newest = max(stamps)
    age = (newest - last).total_seconds()
    if age <= min_age_s:
        return 1.0
    return 0.5 ** (age / half_life_s)


def _context_decay(history: list[dict[str, Any]], ctx: dict[str, Any]) -> float:
    """Weight of context evidence: 1.0 when recent, half-life decay when old."""
    return _evidence_decay(history, ctx.get("last"), CONTEXT_MIN_AGE_S, CONTEXT_HALF_LIFE_S)


def _kind_decay(history: list[dict[str, Any]], stat: dict[str, Any]) -> float:
    """Weight of kind evidence: 1.0 when recent, half-life decay when old."""
    return _evidence_decay(history, stat.get("last"), KIND_MIN_AGE_S, KIND_HALF_LIFE_S)


def recency_weight(history: list[dict[str, Any]], kind: str, context: str | None = None) -> float:
    """Weight of the recent rate: stronger when the newest results form a win or loss streak."""
    rows = _recent_rows(history, kind, context)
    if len(rows) < RECENCY_MIN:
        return RECENCY_WEIGHT
    tail = 1
    last_ok = bool(rows[-1].get("ok"))
    for item in reversed(rows[:-1]):
        if bool(item.get("ok")) != last_ok:
            break
        tail += 1
    return RECENCY_STREAK_WEIGHT if tail >= RECENCY_STREAK_MIN else RECENCY_WEIGHT


def rate(kind: str, memory: dict[str, Any] | None = None, context: str | None = None) -> float:
    """Learned success rate: Laplace prior, context blend and an adaptive recency push."""
    mem = sanitize_memory(memory) if memory is not None else empty_memory()
    stat = mem["stats"].get(kind) or {}
    wins = _count(stat.get("wins"))
    losses = _count(stat.get("losses"))
    tries = _count(stat.get("tries"))
    effective = laplace_rate(wins, losses)
    if tries > 0:
        decay = _kind_decay(mem["history"], stat)
        if decay < 1.0:
            effective_tries = tries * decay
            weight = effective_tries / (effective_tries + KIND_PRIOR)
            effective = weight * effective + (1.0 - weight) * 0.5
    if context is not None:
        ctx = mem["contexts"].get(context_key(kind, context))
        if ctx and ctx["tries"] > 0:
            ctx_rate = laplace_rate(ctx["wins"], ctx["losses"])
            effective_tries = ctx["tries"] * _context_decay(mem["history"], ctx)
            weight = effective_tries / (effective_tries + CONTEXT_PRIOR)
            effective = weight * ctx_rate + (1 - weight) * effective
    recent = _recent_rate(mem["history"], kind, context)
    if recent is not None:
        weight = recency_weight(mem["history"], kind, context)
        effective = (1 - weight) * effective + weight * recent
    return max(0.0, min(1.0, effective))


def score_candidate(base: float, rate_value: float) -> float:
    return _clamp01(base) * (0.25 + 0.75 * _clamp01(rate_value))


def exploration_bonus(kind: str, memory: dict[str, Any] | None = None,
                      context: str | None = None) -> float:
    """UCB-style bonus: rarely tried kinds or contexts get a small optimism push (0..1)."""
    mem = sanitize_memory(memory) if memory is not None else empty_memory()
    total = sum(_count(stat.get("tries")) for stat in mem["stats"].values())
    if total <= 0:
        return 0.0
    stat = mem["stats"].get(kind) or {}
    tries: float = float(_count(stat.get("tries")))
    if tries > 0:
        tries *= _kind_decay(mem["history"], stat)
    if context is not None:
        ctx = mem["contexts"].get(context_key(kind, context))
        if ctx and _count(ctx.get("tries")) > 0:
            tries = _count(ctx.get("tries")) * _context_decay(mem["history"], ctx)
    raw = math.sqrt(2.0 * math.log(total + 1.0) / (tries + 1.0))
    return round(max(0.0, min(1.0, raw / 2.0)), 4)


def blocked_entry(kind: str, context: str, memory: dict[str, Any] | None = None) -> dict[str, Any] | None:
    mem = sanitize_memory(memory) if memory is not None else empty_memory()
    return next((b for b in mem["blocked"] if b["kind"] == kind and b["context"] == context), None)


def is_blocked(kind: str, context: str, memory: dict[str, Any] | None,
               now: str | datetime | None = None) -> bool:
    """A blocked pair stays blocked until its cooldown ends (legacy entries without until stay blocked)."""
    entry = blocked_entry(kind, context, memory)
    if entry is None:
        return False
    if now is None:
        return True
    until = entry.get("until") or ""
    if not until:
        return True
    expiry = _parse_ts(until)
    if expiry is None:
        return True
    return _moment(now) < expiry


def failure_streak(history: list[dict[str, Any]], kind: str, context: str) -> int:
    """Consecutive failures for one kind and context since its last success."""
    count = 0
    for item in reversed(history):
        if item.get("kind") != kind or item.get("context") != context:
            continue
        if item.get("ok"):
            break
        count += 1
    return count


def streak(kind: str, context: str, memory: dict[str, Any] | None = None) -> int:
    """Failure streak that resets to zero on a success."""
    mem = sanitize_memory(memory) if memory is not None else empty_memory()
    stat = mem["contexts"].get(context_key(kind, context))
    if stat is not None:
        return _count(stat.get("streak"))
    return failure_streak(mem["history"], kind, context)


def apply_outcome(memory: dict[str, Any], candidate: dict[str, Any], result: dict[str, Any] | None,
                  ts: str | None = None, cooldown_s: float | None = None) -> dict[str, Any]:
    mem = sanitize_memory(memory)
    at_dt = _moment(ts)
    at = _iso(at_dt)
    ok = bool(result and result.get("ok"))
    kind = str((candidate or {}).get("kind") or "")
    if not kind:
        return mem
    context = str(candidate.get("context") if candidate.get("context") is not None else "repo")
    detail = str((result or {}).get("detail") or "")
    try:
        score = float(candidate.get("score") or 0.0)
    except (TypeError, ValueError):
        score = 0.0
    mem["history"].append({"ts": at, "kind": kind, "context": context, "score": score,
                           "ok": ok, "detail": detail})
    if len(mem["history"]) > HISTORY_MAX:
        mem["history"] = mem["history"][-HISTORY_MAX:]
    prev = mem["stats"].get(kind) or {"wins": 0, "losses": 0, "tries": 0, "last": ""}
    mem["stats"][kind] = {
        "wins": _count(prev.get("wins")) + (1 if ok else 0),
        "losses": _count(prev.get("losses")) + (0 if ok else 1),
        "tries": _count(prev.get("tries")) + 1,
        "last": at,
    }
    key = context_key(kind, context)
    prev_ctx = mem["contexts"].get(key) or {"wins": 0, "losses": 0, "tries": 0, "last": "", "streak": 0}
    hist_streak = failure_streak(mem["history"], kind, context)
    if ok:
        new_streak = 0
    elif key in mem["contexts"]:
        new_streak = max(_count(prev_ctx.get("streak")) + 1, hist_streak)
    else:
        new_streak = hist_streak
    mem["contexts"][key] = {
        "kind": kind,
        "context": context,
        "wins": _count(prev_ctx.get("wins")) + (1 if ok else 0),
        "losses": _count(prev_ctx.get("losses")) + (0 if ok else 1),
        "tries": _count(prev_ctx.get("tries")) + 1,
        "last": at,
        "streak": new_streak,
    }
    index = next((i for i, b in enumerate(mem["blocked"]) if b["kind"] == kind and b["context"] == context), -1)
    if ok:
        if index >= 0:
            mem["blocked"].pop(index)
    else:
        if index >= 0:
            entry = mem["blocked"][index]
            failures = max(entry["failures"] + 1, new_streak)
            entry["failures"] = failures
            entry["until"] = _iso(at_dt + timedelta(seconds=cooldown_for(failures, cooldown_s)))
        else:
            threshold = PROVEN_BLOCK_AFTER if _count(prev_ctx.get("wins")) > 0 else BLOCK_AFTER
            if new_streak >= threshold:
                until = _iso(at_dt + timedelta(seconds=cooldown_for(new_streak, cooldown_s)))
                mem["blocked"].append({"kind": kind, "context": context, "failures": new_streak,
                                       "since": at, "until": until})
    return mem


def record_cycle(memory: dict[str, Any], observation: dict[str, Any], chosen: dict[str, Any] | None,
                 result: dict[str, Any] | None, ts: str | None = None, skipped: int = 0) -> dict[str, Any]:
    """Keep the newest observation summaries in memory, even on a quiet cycle."""
    mem = sanitize_memory(memory)
    checks = [item for item in (observation.get("checks") or []) if isinstance(item, dict)]
    tests = observation.get("tests") or {}
    row = {
        "ts": _iso(_moment(ts)),
        "version": str(observation.get("version") or ""),
        "checks_ok": sum(1 for item in checks if item.get("ok")),
        "checks_total": len(checks),
        "tests_passed": _count(tests.get("passed")),
        "tests_total": _count(tests.get("total")),
        "chosen": str((chosen or {}).get("kind") or ""),
        "result": "none" if result is None else ("ok" if result.get("ok") else "failed"),
        "skipped": _count(skipped),
    }
    mem["cycles"].append(row)
    if len(mem["cycles"]) > CYCLES_MAX:
        mem["cycles"] = mem["cycles"][-CYCLES_MAX:]
    return mem


def summarize(memory: dict[str, Any] | None, with_last: bool = False) -> dict[str, Any]:
    mem = sanitize_memory(memory) if memory is not None else empty_memory()
    wins = 0
    tries = 0
    per_kind: dict[str, Any] = {}
    for kind in sorted(mem["stats"]):
        stat = mem["stats"][kind]
        wins += stat["wins"]
        tries += stat["tries"]
        kind_streak = max((ctx["streak"] for ctx in mem["contexts"].values() if ctx["kind"] == kind), default=0)
        per_kind[kind] = {
            "wins": stat["wins"],
            "losses": stat["losses"],
            "tries": stat["tries"],
            "rate": rate(kind, mem),
            "confidence": confidence_for(stat["tries"]),
            "streak": kind_streak,
            "last": stat.get("last") or "",
        }
    contexts: dict[str, Any] = {}
    for key in sorted(mem["contexts"]):
        ctx = mem["contexts"][key]
        contexts[key] = {
            "kind": ctx["kind"],
            "context": ctx["context"],
            "wins": ctx["wins"],
            "losses": ctx["losses"],
            "tries": ctx["tries"],
            "rate": rate(ctx["kind"], mem, context=ctx["context"]),
            "confidence": confidence_for(ctx["tries"]),
            "streak": ctx["streak"],
            "last": ctx.get("last") or "",
        }
    out: dict[str, Any] = {
        "hit_rate": (wins / tries) if tries else 0.0,
        "wins": wins,
        "tries": tries,
        "per_kind": per_kind,
        "contexts": contexts,
        "blocked": [dict(item) for item in mem["blocked"]],
        "cycles": len(mem["cycles"]),
    }
    if with_last:
        out["last"] = dict(mem["history"][-1]) if mem["history"] else None
        out["last_cycle"] = dict(mem["cycles"][-1]) if mem["cycles"] else None
    return out


def hit_rate(memory: dict[str, Any] | None = None, root: Path | str | None = None) -> float:
    mem = load_memory(root) if memory is None else memory
    return summarize(mem)["hit_rate"]


def report_line(title: str | None, memory: dict[str, Any] | None) -> str:
    summary = summarize(memory)
    pct = int(summary["hit_rate"] * 100 + 0.5) if summary["tries"] else 0
    name = str(title) if title else "nothing to do"
    return (f"agent: {name} \u00b7 hit rate {pct}% "
            f"({summary['wins']}/{summary['tries']}) \u00b7 {len(summary['blocked'])} blocked")


# --------------------------------------------------------------------------- #
# repo signals
# --------------------------------------------------------------------------- #


def _init_version(root: Path) -> str:
    match = _VERSION_LINE_RE.search(_read(root / "crkwraith" / "__init__.py"))
    return match.group(1) if match else ""


def _load_pyproject(root: Path) -> tuple[dict[str, Any], str]:
    text = _read(root / "pyproject.toml")
    if not text:
        return {}, "pyproject.toml is missing"
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        return {}, f"pyproject.toml is not valid TOML: {exc}"
    if not isinstance(data, dict):
        return {}, "pyproject.toml is not a table"
    return data, ""


def _bundled_version(root: Path) -> str:
    text = _read(root / "crkwraith" / "changelog.py")
    match = re.search(r"BUNDLED: list\[dict\] = \[\n    \{\n        \"version\":\s*\"([^\"]+)\"", text)
    return match.group(1) if match else ""


def _count_test_file(path: Path) -> int:
    try:
        tree = ast.parse(_read(path))
    except SyntaxError:
        return 0
    total = 0
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or not node.name.startswith("test_"):
            continue
        multiplier = 1
        for dec in node.decorator_list:
            if not isinstance(dec, ast.Call):
                continue
            func = dec.func
            if not isinstance(func, ast.Attribute) or func.attr != "parametrize" or len(dec.args) < 2:
                continue
            values = dec.args[1]
            if isinstance(values, (ast.List, ast.Tuple)):
                multiplier *= max(1, len(values.elts))
            elif isinstance(values, ast.Constant) and isinstance(values.value, (list, tuple)):
                multiplier *= max(1, len(values.value))
        total += multiplier
    return total


def count_tests(root: Path | str | None = None) -> dict[str, Any]:
    """Count test functions per file, expanding literal pytest.mark.parametrize lists."""
    folder = _root(root) / "tests"
    files: dict[str, int] = {}
    total = 0
    if folder.is_dir():
        for path in sorted(folder.glob("test_*.py")):
            count = _count_test_file(path)
            files[path.name] = count
            total += count
    return {"total": total, "files": files}


def _expected_checksums(root: Path) -> dict[str, str]:
    folder = root / "presets"
    out: dict[str, str] = {}
    if not folder.is_dir():
        return out
    for path in sorted(folder.glob("*.json")):
        out[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


def _parse_checksums(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in text.splitlines():
        match = _SHA_LINE_RE.match(line.strip())
        if match:
            out[match.group(2)] = match.group(1).lower()
    return out


def _english_hits(root: Path) -> tuple[int, list[str]]:
    files: list[Path] = []
    for rel in _ENGLISH_FILES:
        path = root / rel
        if path.is_file():
            files.append(path)
    for pattern in _ENGLISH_GLOBS:
        files.extend(path for path in sorted(root.glob(pattern)) if path.is_file())
    seen: set[Path] = set()
    scanned = 0
    hits: list[str] = []
    for path in files:
        resolved = path.resolve()
        rel = path.relative_to(root).as_posix()
        if resolved in seen or rel == "crkwraith/agent.py":
            continue
        seen.add(resolved)
        scanned += 1
        for number, line in enumerate(_read(path).splitlines(), 1):
            if _SPANISH_CHARS.search(line):
                hits.append(f"{rel}:{number}: non-English character")
            else:
                found = next((word for word in _WORD_RE.findall(line.lower()) if word in _SPANISH_WORD_SET), "")
                if found:
                    hits.append(f"{rel}:{number}: {found}")
            if len(hits) >= 20:
                return scanned, hits
    return scanned, hits


def _parse_changelog_entries(text: str, max_versions: int = 1, max_bullets: int = 3) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for line in text.splitlines():
        heading = _CHANGELOG_HEADING_RE.match(line.strip())
        if heading:
            if current is not None:
                entries.append(current)
            if len(entries) >= max_versions:
                current = None
                break
            current = {"version": heading.group(1), "date": (heading.group(2) or "").strip(), "bullets": []}
            continue
        if current is None:
            continue
        stripped = line.strip()
        if stripped.startswith("###") or not stripped.startswith("- "):
            continue
        if len(current["bullets"]) >= max_bullets:
            continue
        bullet = _MARKUP_RE.sub("", stripped[2:]).strip()
        if bullet:
            current["bullets"].append(bullet)
    if current is not None and len(entries) < max_versions:
        entries.append(current)
    return entries


def _parse_pytest_counts(output: str) -> tuple[int, int, int, int]:
    passed = failed = skipped = 0
    for number, label in re.findall(r"(\d+) (passed|failed|skipped|errors?)", output):
        value = int(number)
        if label == "passed":
            passed += value
        elif label == "failed":
            failed += value
        elif label == "skipped":
            skipped += value
        else:
            failed += value
    return passed, failed, skipped, passed + failed + skipped


def _run_pytest(root: Path, args: list[str], timeout: int) -> dict[str, Any]:
    command = "python -m pytest -q" + (f" {' '.join(args)}" if args else "")
    cmd = [sys.executable, "-m", "pytest", "-o", "addopts=", "-q", "-p", "no:cacheprovider", *args]
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        proc = subprocess.run(cmd, cwd=str(root), env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout, **_hidden_kwargs())
    except subprocess.TimeoutExpired:
        return {"total": 0, "passed": 0, "failed": 0, "skipped": 0, "command": command,
                "error": f"pytest timed out after {timeout}s", "errors": [f"tests: timed out after {timeout}s"]}
    except OSError as exc:
        return {"total": 0, "passed": 0, "failed": 0, "skipped": 0, "command": command,
                "error": str(exc), "errors": [f"tests: {exc}"]}
    output = (proc.stdout or "") + "\n" + (proc.stderr or "")
    passed, failed, skipped, total = _parse_pytest_counts(output)
    failure_lines = [line.strip()[:200] for line in output.splitlines()
                     if line.startswith(("FAILED ", "ERROR "))][:5]
    result: dict[str, Any] = {"total": total, "passed": passed, "failed": failed, "skipped": skipped,
                              "command": command, "errors": failure_lines}
    if proc.returncode != 0 and failed == 0 and passed == 0:
        result["error"] = f"pytest exited with code {proc.returncode}"
    return result


def _saved_tests(root: Path, inventory: dict[str, Any]) -> dict[str, Any] | None:
    path = root / LAST_TESTS_REL
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(raw, dict):
        return None
    if raw.get("files") != inventory["files"]:
        return None
    for field in ("passed", "failed", "skipped"):
        if not isinstance(raw.get(field), int):
            return None
    fingerprint = _tests_fingerprint(root)
    source = str(raw.get("source") or "full")
    if source == "smoke":
        if raw.get("inventory_total") != inventory["total"] or raw.get("failed") != 0:
            return None
        if raw.get("fingerprint") != fingerprint:
            return None
        saved_at = _parse_ts(raw.get("ts"))
        if saved_at is None or (datetime.now(UTC) - saved_at).total_seconds() > SMOKE_MAX_AGE_S:
            return None
        return {"total": raw["total"], "passed": raw["passed"], "failed": raw["failed"],
                "skipped": raw["skipped"], "command": "python -m pytest -q " + " ".join(SMOKE_TESTS),
                "source": "saved-smoke", "errors": raw.get("errors") if isinstance(raw.get("errors"), list) else []}
    if _count(raw.get("total")) != inventory["total"]:
        return None
    if raw.get("fingerprint") and raw.get("fingerprint") != fingerprint:
        return None
    return {"total": raw["total"], "passed": raw["passed"], "failed": raw["failed"],
            "skipped": raw["skipped"], "command": "python -m pytest -q", "source": "saved",
            "errors": raw.get("errors") if isinstance(raw.get("errors"), list) else []}


def _saved_inventory(root: Path) -> dict[str, Any] | None:
    """Reuse the test inventory saved with the last test run when the test files did not change."""
    path = root / LAST_TESTS_REL
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(raw, dict):
        return None
    files = raw.get("files")
    total = raw.get("inventory_total")
    if not isinstance(files, dict) or not files or isinstance(total, bool) or not isinstance(total, int):
        return None
    if any(not isinstance(name, str) or not name or isinstance(count, bool) or not isinstance(count, int)
           or count < 0 for name, count in files.items()):
        return None
    if sum(files.values()) != total:
        return None
    if raw.get("fingerprint") != _tests_fingerprint(root):
        return None
    return {"total": total, "files": dict(files), "source": "saved"}


def _save_tests_result(root: Path, inventory: dict[str, Any], result: dict[str, Any], source: str) -> None:
    saved = {key: result.get(key) for key in ("total", "passed", "failed", "skipped", "errors")}
    saved["files"] = inventory["files"]
    saved["inventory_total"] = inventory["total"]
    saved["source"] = source
    saved["fingerprint"] = _tests_fingerprint(root)
    saved["ts"] = _now_iso()
    _atomic_write(root / LAST_TESTS_REL, json.dumps(saved, indent=2) + "\n")


def _observe_tests(root: Path, inventory: dict[str, Any], options: dict[str, Any],
                   dry_run: bool) -> dict[str, Any]:
    if options.get("skip_tests"):
        return {"total": inventory["total"], "passed": 0, "failed": 0, "skipped": 0,
                "command": "skipped", "source": "skipped", "errors": []}
    if options.get("run_tests"):
        result = _run_pytest(root, [], timeout=900)
        result["source"] = "full"
        if not dry_run and result.get("passed", 0) + result.get("failed", 0) + result.get("skipped", 0) > 0:
            _save_tests_result(root, inventory, result, "full")
        return result
    saved = _saved_tests(root, inventory)
    if saved is not None:
        return saved
    result = _run_pytest(root, list(SMOKE_TESTS), timeout=180)
    result["source"] = "smoke"
    if not dry_run and result.get("failed", 0) == 0 and result.get("passed", 0) > 0 and not result.get("error"):
        _save_tests_result(root, inventory, result, "smoke")
    return result


def _read_ci(root: Path, options: dict[str, Any]) -> dict[str, Any]:
    folder = root / ".github" / "workflows"
    workflows = sorted(path.name for path in folder.glob("*.y*ml")) if folder.is_dir() else []
    last: Any = "unknown"
    if workflows and not options.get("skip_ci") and os.environ.get("AGENT_OFFLINE") != "1":
        try:
            proc = subprocess.run(
                ["gh", "run", "list", "--repo", REPO, "--limit", "1",
                 "--json", "status,conclusion,headSha,workflowName"],
                cwd=str(root), capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=5, **_hidden_kwargs(),
            )
            if proc.returncode == 0 and proc.stdout.strip():
                rows = json.loads(proc.stdout)
                if isinstance(rows, list) and rows and isinstance(rows[0], dict):
                    row = rows[0]
                    last = {
                        "status": row.get("status") or "unknown",
                        "conclusion": row.get("conclusion") or "unknown",
                        "headSha": row.get("headSha") or "",
                        "workflow": row.get("workflowName") or "",
                    }
        except (OSError, ValueError, subprocess.SubprocessError):
            last = "unknown"
    return {"workflows": workflows, "last": last}


def _deps_signal(root: Path) -> dict[str, int]:
    missing = sum(1 for name in RUNTIME_DEPS if importlib.util.find_spec(name) is None)
    pinned = 0
    for line in _read(root / "requirements.txt").splitlines():
        clean = line.split("#", 1)[0].split(";", 1)[0].strip()
        if clean and "==" in clean:
            pinned += 1
    data, _err = _load_pyproject(root)
    for item in ((data.get("project") or {}).get("dependencies") or []):
        if isinstance(item, str) and "==" in item:
            pinned += 1
    return {"missing": missing, "outdated": 0, "pinned": pinned}


def _normalize_dep_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", str(name or "").strip().lower())


def _split_dep(text: str) -> tuple[str, str]:
    clean = str(text or "").split("#", 1)[0].strip()
    if not clean or clean.startswith("-"):
        return "", ""
    base = clean.split(";", 1)[0].strip()
    match = _REQ_LINE_RE.match(base)
    if not match:
        return "", ""
    return _normalize_dep_name(match.group(1)), match.group(2).strip()


def _pyproject_deps(root: Path) -> tuple[dict[str, str], dict[str, str], str]:
    data, err = _load_pyproject(root)
    if err:
        return {}, {}, err
    project = data.get("project") if isinstance(data.get("project"), dict) else {}
    runtime: dict[str, str] = {}
    for item in project.get("dependencies") or []:
        if isinstance(item, str):
            name, spec = _split_dep(item)
            if name:
                runtime[name] = spec
    optional: dict[str, str] = {}
    groups = project.get("optional-dependencies")
    if isinstance(groups, dict):
        for group in groups.values():
            if not isinstance(group, list):
                continue
            for item in group:
                if isinstance(item, str):
                    name, spec = _split_dep(item)
                    if name:
                        optional[name] = spec
    return runtime, optional, ""


def _requirements_check(root: Path) -> tuple[bool, str]:
    path = root / "requirements.txt"
    if not path.is_file():
        return False, "requirements.txt is missing"
    runtime, optional, err = _pyproject_deps(root)
    if err:
        return False, err
    if not runtime:
        return False, "pyproject has no runtime dependencies"
    req: dict[str, str] = {}
    for line in _read(path).splitlines():
        name, spec = _split_dep(line)
        if name:
            req[name] = spec
    issues: list[str] = []
    for name in sorted(runtime):
        if name not in req:
            issues.append(f"missing {name}")
        elif req[name] != runtime[name]:
            issues.append(f"{name} {req[name] or '(any)'} != {runtime[name] or '(any)'}")
    for name in sorted(optional):
        if name in req and req[name] != optional[name]:
            issues.append(f"{name} {req[name] or '(any)'} != {optional[name] or '(any)'}")
    if issues:
        return False, "; ".join(issues[:6])
    matched = len(runtime) + sum(1 for name in optional if name in req)
    return True, f"requirements.txt matches {matched} pyproject dependencies"


def _tests_fingerprint(root: Path) -> str:
    digest = hashlib.sha256()
    folder = root / "tests"
    if folder.is_dir():
        for path in sorted(folder.glob("test_*.py")):
            try:
                stat = path.stat()
            except OSError:
                continue
            digest.update(f"{path.name}:{stat.st_size}:{stat.st_mtime_ns}\n".encode())
    return digest.hexdigest()[:16]


def _git_head(root: Path) -> dict[str, str]:
    """Read the checkout branch and short sha from .git without starting a process."""
    git = root / ".git"
    git_dir = git
    if git.is_file():
        text = _read(git).strip()
        if text.startswith("gitdir:"):
            candidate = Path(text[len("gitdir:"):].strip())
            git_dir = candidate if candidate.is_absolute() else (root / candidate).resolve()
    head_text = _read(git_dir / "HEAD").strip()
    if not head_text:
        return {"branch": "", "head": ""}
    if head_text.startswith("ref:"):
        ref = head_text[4:].strip()
        branch = ref.rsplit("/", 1)[-1]
        sha = _read(git_dir / ref).strip()
        if not sha:
            for line in _read(git_dir / "packed-refs").splitlines():
                if line.strip().endswith(" " + ref):
                    sha = line.split()[0]
                    break
        return {"branch": branch, "head": sha[:7]}
    return {"branch": "detached", "head": head_text[:7]}


def _gitignore_check(root: Path) -> tuple[bool, str]:
    path = root / GITIGNORE_REL
    if not path.is_file():
        return False, ".gitignore is missing"
    lines = {line.strip() for line in _read(path).splitlines()
             if line.strip() and not line.strip().startswith("#")}
    missing = [pattern for pattern in GITIGNORE_REQUIRED if pattern not in lines]
    if missing:
        return False, "missing patterns: " + ", ".join(missing[:6])
    return True, f"gitignore lists {len(GITIGNORE_REQUIRED)} required patterns"


def _gitattributes_check(root: Path) -> tuple[bool, str]:
    path = root / GITATTRIBUTES_REL
    if not path.is_file():
        return False, ".gitattributes is missing"
    lines = {line.strip() for line in _read(path).splitlines()
             if line.strip() and not line.strip().startswith("#")}
    missing = [rule for rule in GITATTRIBUTES_REQUIRED if rule not in lines]
    if missing:
        return False, "missing rules: " + ", ".join(missing[:6])
    return True, f"gitattributes lists {len(GITATTRIBUTES_REQUIRED)} required rules"


def _memory_health(raw: Any, error: str) -> tuple[bool, str]:
    """Check that the memory file is valid and compact, not just parseable."""
    if error == "missing":
        return False, "memory file is missing"
    if error:
        return False, error
    valid, why = validate_memory(raw)
    if not valid:
        return False, why
    issues: list[str] = []
    stats = raw.get("stats") or {}
    bad_stats = sum(1 for stat in stats.values()
                    if stat.get("tries") != stat.get("wins", 0) + stat.get("losses", 0))
    if bad_stats:
        issues.append(f"{bad_stats} stat(s) with tries != wins + losses")
    history = raw.get("history") or []
    if len(history) > HISTORY_MAX:
        issues.append(f"history has {len(history)} entries (max {HISTORY_MAX})")
    blocked = raw.get("blocked") or []
    seen: set[tuple[Any, Any]] = set()
    duplicates = 0
    weak = 0
    for item in blocked:
        key = (item.get("kind"), item.get("context"))
        if key in seen:
            duplicates += 1
        seen.add(key)
        if _count(item.get("failures")) < BLOCK_AFTER:
            weak += 1
    if duplicates:
        issues.append(f"{duplicates} duplicate blocked entries")
    if weak:
        issues.append(f"{weak} blocked entries with fewer than {BLOCK_AFTER} failures")
    contexts = raw.get("contexts")
    if isinstance(contexts, dict):
        bad_ctx = sum(1 for ctx in contexts.values()
                      if isinstance(ctx, dict)
                      and ctx.get("tries") != ctx.get("wins", 0) + ctx.get("losses", 0))
        if bad_ctx:
            issues.append(f"{bad_ctx} context stat(s) out of sync")
    cycles = raw.get("cycles")
    if isinstance(cycles, list) and len(cycles) > CYCLES_MAX:
        issues.append(f"cycles has {len(cycles)} entries (max {CYCLES_MAX})")
    if issues:
        return False, "; ".join(issues)
    return True, "memory is valid and compact"


def _changelog_style(root: Path, version: str) -> tuple[bool, str]:
    changelog = _read(root / "CHANGELOG.md")
    if not version or not re.search(rf"^## {re.escape(version)}\b", changelog, re.M):
        return False, f"CHANGELOG has no {version or 'current'} section"
    match = re.search(rf"^## {re.escape(version)}\b.*?(?=^## |\Z)", changelog, re.M | re.S)
    section = match.group(0) if match else ""
    bullets: list[str] = []
    for line in section.splitlines():
        stripped = line.strip()
        if stripped.startswith("###") and bullets:
            break
        if stripped.startswith("- "):
            bullet = _MARKUP_RE.sub("", stripped[2:]).strip()
            if bullet:
                bullets.append(bullet)
    issues: list[str] = []
    if not bullets:
        issues.append("no bullets")
    elif len(bullets) > 3:
        issues.append(f"{len(bullets)} bullets (max 3)")
    long_ones = []
    for bullet in bullets:
        first = bullet.split(". ")[0]
        if len(first) > 160:
            long_ones.append(f"{len(first)} chars")
    if long_ones:
        issues.append("long first sentences: " + ", ".join(long_ones[:3]))
    if bullets and not any(bullet.lower().startswith("tests") for bullet in bullets):
        issues.append("no Tests bullet")
    if issues:
        return False, "; ".join(issues)
    return True, f"{version} has {len(bullets)} short bullets and a Tests bullet"


def _changelog_raw_bullets(root: Path, version: str) -> list[str]:
    changelog = _read(root / "CHANGELOG.md")
    if not version or not re.search(rf"^## {re.escape(version)}\b", changelog, re.M):
        return []
    match = re.search(rf"^## {re.escape(version)}\b.*?(?=^## |\Z)", changelog, re.M | re.S)
    section = match.group(0) if match else ""
    bullets: list[str] = []
    for line in section.splitlines():
        stripped = line.strip()
        if stripped.startswith("###") and bullets:
            break
        if stripped.startswith("- "):
            bullet = stripped[2:].strip()
            if bullet:
                bullets.append(bullet)
    return bullets


def _normalize_bullet(text: str) -> str:
    return re.sub(r"\s+", " ", _MARKUP_RE.sub("", str(text or ""))).strip()


def _readme_whats_new_bullets(readme: str, version: str) -> list[str] | None:
    heading = f"## What {version} changes"
    lines = readme.splitlines()
    index = next((i for i, line in enumerate(lines) if line.strip() == heading), -1)
    if index < 0:
        return None
    bullets: list[str] = []
    for line in lines[index + 1:]:
        if line.startswith("## "):
            break
        stripped = line.strip()
        if stripped.startswith("- "):
            bullets.append(stripped[2:].strip())
    return bullets


def _whats_new_check(root: Path, version: str) -> tuple[bool, str]:
    changelog = _read(root / "CHANGELOG.md")
    if not version or not re.search(rf"^## {re.escape(version)}\b", changelog, re.M):
        return False, f"CHANGELOG has no {version or 'current'} section"
    expected = _changelog_raw_bullets(root, version)[:3]
    if not expected:
        return False, f"CHANGELOG {version} has no bullets"
    actual = _readme_whats_new_bullets(_read(root / "README.md"), version)
    if actual is None:
        return False, f"README has no What {version} changes section"
    if [_normalize_bullet(b) for b in actual] != [_normalize_bullet(b) for b in expected]:
        return False, f"README What {version} changes does not match CHANGELOG"
    return True, f"README What {version} changes matches {len(expected)} CHANGELOG bullets"


def _fence_step(line: str, in_fence: bool) -> tuple[bool, bool]:
    stripped = line.strip()
    if stripped.startswith("```") or stripped.startswith("~~~"):
        if not in_fence:
            return True, True
        if stripped in ("```", "~~~"):
            return True, False
        return True, True
    return False, in_fence


def _iter_local_links(text: str):
    in_fence = False
    for number, line in enumerate(text.splitlines(), 1):
        fence_line, in_fence = _fence_step(line, in_fence)
        if fence_line or in_fence:
            continue
        for match in _MD_LINK_RE.finditer(_mask_inline_code(line)):
            raw = match.group(1).strip()
            if not raw or raw.startswith(_MD_EXTERNAL_PREFIXES):
                continue
            parts = raw.split(None, 1)
            path_part = parts[0].strip("<>")
            suffix = (" " + parts[1]) if len(parts) > 1 else ""
            target = path_part.split("#", 1)[0].split("?", 1)[0]
            if not target:
                continue
            yield {"line": number, "raw": raw, "path": path_part, "target": target, "suffix": suffix}


def _markdown_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for name in ("README.md", "AGENTS.md", "CHANGELOG.md"):
        path = root / name
        if path.is_file():
            files.append(path)
    docs = root / "docs"
    if docs.is_dir():
        files.extend(sorted(docs.glob("*.md")))
        research = docs / "research"
        if research.is_dir():
            files.extend(sorted(research.glob("round-*.md")))
    return files


def _research_notes(root: Path) -> list[str]:
    research = root / "docs" / "research"
    if not research.is_dir():
        return []
    return sorted(path.name for path in research.glob("round-*.md"))


def _changelog_sections(text: str) -> dict[str, str]:
    sections: dict[str, str] = {}
    for match in re.finditer(r"^## ([0-9]+\.[0-9]+\.[0-9]+)\b.*?(?=^## |\Z)", text, re.M | re.S):
        sections[match.group(1)] = match.group(0)
    return sections


def _changelog_notes_check(root: Path) -> tuple[bool, str]:
    notes = _research_notes(root)
    if not notes:
        return False, "no research notes found"
    changelog = _read(root / "CHANGELOG.md")
    if not changelog:
        return False, "CHANGELOG.md is missing"
    sections = _changelog_sections(changelog)
    missing: list[str] = []
    for name in notes:
        version = name[len("round-"):-len(".md")]
        section = sections.get(version, "")
        if not section or f"docs/research/{name}" not in section:
            missing.append(version)
    if missing:
        return False, "notes not linked in CHANGELOG: " + ", ".join(missing[:5])
    return True, f"all {len(notes)} research notes linked from CHANGELOG"


_WORKFLOW_USES_RE = re.compile(r"^\s*(?:-\s*)?uses:\s*(\S+)", re.M)
_WORKFLOW_SHA_RE = re.compile(r"^[^@\s]+@[0-9a-f]{40}$")
_WORKFLOW_JOB_RE = re.compile(r"^  ([A-Za-z0-9_-]+):\s*(?:#.*)?$")
_WORKFLOW_JOB_TIMEOUT_RE = re.compile(r"^    timeout-minutes:\s*\d+\s*(?:#.*)?$")


def _workflow_job_timeouts(text: str) -> list[tuple[str, bool]]:
    """List each job under jobs: with whether it sets timeout-minutes."""
    jobs: list[tuple[str, bool]] = []
    in_jobs = False
    name = ""
    has_timeout = False

    def flush() -> None:
        nonlocal name, has_timeout
        if name:
            jobs.append((name, has_timeout))
        name = ""
        has_timeout = False

    for line in text.splitlines():
        if re.match(r"^jobs:\s*(?:#.*)?$", line):
            flush()
            in_jobs = True
            continue
        if in_jobs and line and not line.startswith(" "):
            flush()
            in_jobs = False
            continue
        if not in_jobs:
            continue
        job = _WORKFLOW_JOB_RE.match(line)
        if job:
            flush()
            name = job.group(1)
            continue
        if name and _WORKFLOW_JOB_TIMEOUT_RE.match(line):
            has_timeout = True
    flush()
    return jobs


def _workflow_timeouts_check(root: Path) -> tuple[bool, str]:
    folder = root / ".github" / "workflows"
    files = sorted([*folder.glob("*.yml"), *folder.glob("*.yaml")]) if folder.is_dir() else []
    if not files:
        return False, "no workflow files found"
    total = 0
    missing: list[str] = []
    for path in files:
        jobs = _workflow_job_timeouts(_read(path))
        total += len(jobs)
        missing.extend(f"{path.name}:{name}" for name, has_timeout in jobs if not has_timeout)
    if total == 0:
        return False, "no workflow jobs found"
    if missing:
        return False, "jobs missing timeout-minutes: " + ", ".join(missing[:5])
    return True, f"all {total} workflow jobs set timeout-minutes"


def _add_missing_workflow_timeouts(text: str) -> tuple[str, list[str]]:
    lines = text.splitlines()
    jobs: list[tuple[int, str, bool]] = []
    in_jobs = False
    current: list[Any] | None = None

    def flush() -> None:
        nonlocal current
        if current is not None:
            jobs.append((int(current[0]), str(current[1]), bool(current[2])))
        current = None

    for index, line in enumerate(lines):
        if re.match(r"^jobs:\s*(?:#.*)?$", line):
            flush()
            in_jobs = True
            continue
        if in_jobs and line and not line.startswith(" "):
            flush()
            in_jobs = False
            continue
        if not in_jobs:
            continue
        job = _WORKFLOW_JOB_RE.match(line)
        if job:
            flush()
            current = [index, job.group(1), False]
            continue
        if current is not None and _WORKFLOW_JOB_TIMEOUT_RE.match(line):
            current[2] = True
    flush()
    added = [name for _index, name, has_timeout in jobs if not has_timeout]
    if not added:
        return text, []
    new_lines = list(lines)
    for index, _name, has_timeout in reversed(jobs):
        if not has_timeout:
            new_lines.insert(index + 1, "    timeout-minutes: 20")
    out = "\n".join(new_lines)
    if text.endswith("\n"):
        out += "\n"
    return out, added


_CI_PIP_RE = re.compile(r"^\s*(?:python -m )?pip install\s+(.+?)\s*$")


def _ci_required_deps(root: Path) -> tuple[dict[str, str], str]:
    """Map normalized runtime and dev dependencies from pyproject to install tokens."""
    data, err = _load_pyproject(root)
    if err:
        return {}, err
    project = data.get("project") if isinstance(data.get("project"), dict) else {}
    items = list(project.get("dependencies") or [])
    groups = project.get("optional-dependencies")
    if isinstance(groups, dict):
        dev = groups.get("dev")
        if isinstance(dev, list):
            items.extend(dev)
    reqs: dict[str, str] = {}
    for item in items:
        if not isinstance(item, str):
            continue
        raw = item.strip()
        if not raw or ";" in raw:
            continue
        name, _spec = _split_dep(raw)
        if not name:
            continue
        token = raw.split("#", 1)[0].strip().strip('"').strip("'")
        reqs.setdefault(name, token)
    return reqs, ""


def _ci_pip_jobs(text: str) -> list[dict[str, Any]]:
    """List CI jobs with their pip install lines and installed package names."""
    jobs: list[dict[str, Any]] = []
    in_jobs = False
    current: dict[str, Any] | None = None
    for index, line in enumerate(text.splitlines()):
        if re.match(r"^jobs:\s*(?:#.*)?$", line):
            in_jobs = True
            continue
        if in_jobs and line and not line.startswith(" "):
            in_jobs = False
            current = None
            continue
        if not in_jobs:
            continue
        job = _WORKFLOW_JOB_RE.match(line)
        if job:
            current = {"name": job.group(1), "lines": [], "text": []}
            jobs.append(current)
            continue
        if current is None:
            continue
        current["text"].append(line)
        pip = _CI_PIP_RE.match(line)
        if not pip or "--upgrade" in line:
            continue
        packages: set[str] = set()
        for token in pip.group(1).split():
            clean = token.strip('"').strip("'")
            if not clean or clean.startswith("-") or not re.match(r"^[A-Za-z0-9]", clean):
                continue
            name = re.split(r"[<>=!~\[]", clean, maxsplit=1)[0]
            norm = _normalize_dep_name(name)
            if norm:
                packages.add(norm)
        current["lines"].append({"index": index, "line": line, "packages": packages})
    return jobs


def _ci_deps_check(root: Path) -> tuple[bool, str]:
    reqs, err = _ci_required_deps(root)
    if err:
        return False, err
    if not reqs:
        return False, "pyproject has no CI dependencies"
    path = root / ".github" / "workflows" / "ci.yml"
    text = _read(path)
    if not text:
        return False, "ci.yml is missing"
    jobs = _ci_pip_jobs(text)
    if not jobs:
        return False, "ci.yml has no jobs"
    pip_jobs = [job for job in jobs if job["lines"]]
    if not pip_jobs:
        return False, "ci.yml has no pip install lines"
    missing: list[str] = []
    for job in pip_jobs:
        installed = set().union(*(line["packages"] for line in job["lines"]))
        for name in sorted(set(reqs) - installed):
            missing.append(f"{job['name']}:{name}")
    if missing:
        return False, "ci.yml missing deps: " + ", ".join(missing[:6])
    return True, f"ci.yml installs {len(reqs)} pyproject deps in {len(pip_jobs)} jobs"


def _workflow_hardening_check(root: Path) -> tuple[bool, str]:
    folder = root / ".github" / "workflows"
    files = sorted([*folder.glob("*.yml"), *folder.glob("*.yaml")]) if folder.is_dir() else []
    if not files:
        return False, "no workflow files found"
    issues: list[str] = []
    for path in files:
        text = _read(path)
        if not re.search(r"^permissions:", text, re.M):
            issues.append(f"{path.name}: missing permissions")
        if "timeout-minutes:" not in text:
            issues.append(f"{path.name}: missing timeout-minutes")
        if re.search(r"\bpull_request_target\b", text):
            issues.append(f"{path.name}: uses pull_request_target")
        for match in _WORKFLOW_USES_RE.finditer(text):
            ref = match.group(1)
            if ref.startswith("./"):
                continue
            if not _WORKFLOW_SHA_RE.match(ref):
                issues.append(f"{path.name}: unpinned action {ref}")
    if issues:
        return False, "; ".join(issues[:5])
    return True, (f"all {len(files)} workflows pin actions, set permissions, "
                  "add timeouts and avoid pull_request_target")


def _docs_links_check(root: Path) -> tuple[bool, str]:
    files = _markdown_files(root)
    total = 0
    broken: list[str] = []
    for path in files:
        rel = path.relative_to(root).as_posix()
        for link in _iter_local_links(_read(path)):
            total += 1
            if not (path.parent / link["target"]).exists():
                broken.append(f"{rel}: {link['raw']}")
    if broken:
        return False, "broken links: " + "; ".join(broken[:5])
    return True, f"all {total} local markdown links resolve in {len(files)} files"


def _agents_modules(root: Path) -> list[str]:
    package = root / "crkwraith"
    if not package.is_dir():
        return []
    return sorted(path.name for path in package.glob("*.py")
                  if path.name not in ("__init__.py", "__main__.py"))


def _agents_layout_check(root: Path) -> tuple[bool, str]:
    modules = _agents_modules(root)
    if not modules:
        return False, "no crkwraith modules found"
    agents = _read(root / "AGENTS.md")
    if not agents:
        return False, "AGENTS.md is missing"
    missing = [name for name in modules if f"| `crkwraith/{name}` |" not in agents]
    if missing:
        return False, f"{len(missing)} module(s) missing from AGENTS layout: " + ", ".join(missing[:5])
    return True, f"all {len(modules)} package modules listed in AGENTS layout"


# --------------------------------------------------------------------------- #
# observe
# --------------------------------------------------------------------------- #


def observe(root: Path | str | None = None, options: dict[str, Any] | None = None) -> dict[str, Any]:
    """Read the real repo signals: version, tests, checks, CI, errors, deps."""
    started = time.perf_counter()
    base = _root(root)
    opts = dict(options or {})
    dry_run = bool(opts.get("dry_run") or opts.get("dryRun"))
    init_v = _init_version(base)
    pyproject, pyproject_error = _load_pyproject(base)
    project = pyproject.get("project") if isinstance(pyproject.get("project"), dict) else {}
    pyproject_v = str(project.get("version") or "")
    readme = _read(base / "README.md")
    changelog = _read(base / "CHANGELOG.md")
    agents = _read(base / "AGENTS.md")
    bundled_v = _bundled_version(base)
    cached_inventory = _saved_inventory(base)
    if cached_inventory is not None:
        inventory = cached_inventory
    else:
        inventory = count_tests(base)
        inventory["source"] = "scan"
    total = inventory["total"]
    file_count = len(inventory["files"])
    word = _number_word(file_count)

    # -- version pins --
    readme_badge = bool(init_v) and f"version-{init_v}-ffb347" in readme
    readme_download = bool(init_v) and f"Download-CRK--Wraith--Setup--{init_v}-ffb347" in readme
    readme_exe = bool(init_v) and f"CRK-Wraith-Setup-{init_v}.exe" in readme
    readme_render = bool(init_v) and f"current desktop app ({init_v}:" in readme
    readme_ok = readme_badge and readme_download and readme_exe and readme_render
    pyproject_ok = bool(init_v) and pyproject_v == init_v
    bundled_ok = bool(init_v) and bundled_v == init_v
    changelog_ok = bool(init_v) and bool(re.search(rf"^## {re.escape(init_v)}\b", changelog, re.M))
    version_ok = bool(init_v) and pyproject_ok and readme_ok and bundled_ok and changelog_ok
    version_issues: list[str] = []
    if not init_v:
        version_issues.append("crkwraith/__init__.py has no __version__")
    else:
        if not pyproject_ok:
            version_issues.append(f"pyproject={pyproject_v or 'missing'}")
        if not readme_ok:
            version_issues.append("README version pins")
        if not bundled_ok:
            version_issues.append(f"BUNDLED={bundled_v or 'missing'}")
        if not changelog_ok:
            version_issues.append(f"CHANGELOG has no {init_v} section")
    version_detail = f"all version pins match {init_v}" if version_ok else "; ".join(version_issues)

    # -- pyproject structure --
    py_issues: list[str] = []
    if pyproject_error:
        py_issues.append(pyproject_error)
    else:
        if project.get("name") != "crk-wraith":
            py_issues.append("name is not crk-wraith")
        if project.get("version") != init_v:
            py_issues.append(f"version {project.get('version') or 'missing'} != {init_v or 'missing'}")
        if not str(project.get("description") or "").strip():
            py_issues.append("description is empty")
        if project.get("readme") != "README.md":
            py_issues.append("readme is not README.md")
        scripts = project.get("scripts") if isinstance(project.get("scripts"), dict) else {}
        if scripts.get("crk-wraith") != "crkwraith.cli:main":
            py_issues.append("crk-wraith script is missing")
        if not project.get("dependencies"):
            py_issues.append("dependencies are empty")
    pyproject_check_ok = not py_issues
    pyproject_detail = "pyproject is valid and matches the package" if pyproject_check_ok else "; ".join(py_issues)
    requirements_ok, requirements_detail = _requirements_check(base)

    # -- README and AGENTS truth --
    truth_issues: list[str] = []
    badge = re.search(r"tests-(\d+)%20passing", readme)
    if not badge or int(badge.group(1)) != total:
        truth_issues.append(f"badge={badge.group(1) if badge else 'missing'}")
    pytest_line = re.search(r"python -m pytest -q\s+#\s*(\d+) tests", readme)
    if not pytest_line or int(pytest_line.group(1)) != total:
        truth_issues.append(f"README pytest line={pytest_line.group(1) if pytest_line else 'missing'}")
    across = re.search(r"(\d+) tests across ([a-z-]+) files:", readme)
    if not across or int(across.group(1)) != total or across.group(2) != word:
        truth_issues.append(f"README summary={across.group(0) if across else 'missing'}")
    row_counts = {name: int(number) for name, number, _tail in _TEST_ROW_RE.findall(readme)}
    wrong_rows = [f"{name} {row_counts[name]}!={count}" for name, count in inventory["files"].items()
                  if name in row_counts and row_counts[name] != count]
    missing_rows = [name for name in inventory["files"] if name not in row_counts]
    if wrong_rows:
        truth_issues.append("wrong rows: " + ", ".join(wrong_rows[:4]))
    if missing_rows:
        truth_issues.append(f"{len(missing_rows)} test rows missing")
    stale_rows = sorted(name for name in row_counts if name not in inventory["files"])
    stale_ok = not stale_rows
    stale_detail = ("README test table has no stale rows" if stale_ok
                    else "stale test rows: " + ", ".join(stale_rows[:5]))
    agents_suite = re.search(r"pytest suite \((\d+) tests across ([a-z-]+) files\)", agents)
    if not agents_suite or int(agents_suite.group(1)) != total or agents_suite.group(2) != word:
        truth_issues.append(f"AGENTS suite={agents_suite.group(1) if agents_suite else 'missing'}")
    agents_line = re.search(r"python -m pytest -q\s+#\s*(\d+) tests", agents)
    if not agents_line or int(agents_line.group(1)) != total:
        truth_issues.append(f"AGENTS pytest line={agents_line.group(1) if agents_line else 'missing'}")
    truth_ok = not truth_issues
    truth_detail = (f"{total} tests across {word} files match README and AGENTS"
                    if truth_ok else "; ".join(truth_issues))

    # -- docs index --
    research_dir = base / "docs" / "research"
    notes = sorted(path.name for path in research_dir.glob("round-*.md")) if research_dir.is_dir() else []
    latest_note = f"round-{init_v}.md"
    docs_issues: list[str] = []
    if not init_v or not (research_dir / latest_note).is_file():
        docs_issues.append(f"missing docs/research/{latest_note}")
    if init_v and latest_note not in readme:
        docs_issues.append(f"README does not link {latest_note}")
    if init_v and f"## What {init_v} changes" not in readme:
        docs_issues.append(f"README has no What {init_v} changes section")
    if not changelog_ok:
        docs_issues.append(f"CHANGELOG has no {init_v or 'current'} section")
    unlinked_notes = [name for name in notes if name not in readme]
    if unlinked_notes:
        docs_issues.append("notes not linked: " + ", ".join(unlinked_notes[:4]))
    docs_ok = not docs_issues
    docs_detail = (f"{len(notes)} research notes linked, current note present"
                   if docs_ok else "; ".join(docs_issues))
    changelog_notes_ok, changelog_notes_detail = _changelog_notes_check(base)
    whats_new_ok, whats_new_detail = _whats_new_check(base, init_v)

    # -- tests --
    tests = _observe_tests(base, inventory, opts, dry_run)
    test_errors = [str(line) for line in (tests.get("errors") or [])][:5]
    tests_skipped = tests.get("source") == "skipped"
    tests_ok = tests_skipped or (
        bool(tests.get("total")) and tests.get("failed", 0) == 0 and tests.get("passed", 0) > 0
        and tests.get("passed", 0) + tests.get("skipped", 0) == tests.get("total", 0))
    if tests_skipped:
        tests_detail = f"tests skipped ({tests.get('total', 0)} in inventory)"
    elif tests_ok:
        tests_detail = f"{tests['passed']}/{tests['total']} passed ({tests['command']})"
    elif tests.get("error"):
        tests_detail = str(tests["error"])
    elif tests.get("total", 0) == 0:
        tests_detail = "no tests were run"
    else:
        tests_detail = (f"{tests.get('passed', 0)}/{tests.get('total', 0)} passed, "
                        f"{tests.get('failed', 0)} failed ({tests['command']})")

    # -- English check --
    scanned, english_hits = _english_hits(base)
    english_ok = not english_hits
    english_detail = (f"no Spanish leftovers in {scanned} files" if english_ok
                      else f"{len(english_hits)} hits: " + "; ".join(english_hits[:4]))
    docs_links_ok, docs_links_detail = _docs_links_check(base)

    # -- preset checksums --
    expected = _expected_checksums(base)
    manifest_path = base / CHECKSUMS_REL
    manifest_text = _read(manifest_path)
    actual = _parse_checksums(manifest_text)
    checksum_issues: list[str] = []
    if not manifest_path.is_file():
        checksum_issues.append("presets/SHA256SUMS.txt is missing")
    else:
        if not expected:
            checksum_issues.append("no preset json files")
        for name in sorted(set(expected) | set(actual)):
            if name not in actual:
                checksum_issues.append(f"missing {name}")
            elif name not in expected:
                checksum_issues.append(f"extra {name}")
            elif actual[name] != expected[name]:
                checksum_issues.append(f"changed {name}")
    checksums_ok = not checksum_issues
    checksums_detail = (f"presets/SHA256SUMS.txt matches {len(expected)} presets" if checksums_ok
                        else "; ".join(checksum_issues[:5]))

    # -- memory --
    raw_memory, memory_error = read_memory_file(base)
    if memory_error == "missing":
        memory_ok, memory_detail = False, "memory file is missing"
    elif memory_error:
        memory_ok, memory_detail = False, memory_error
    else:
        memory_ok, memory_detail = validate_memory(raw_memory)
    memory_health_ok, memory_health_detail = _memory_health(raw_memory, memory_error)
    gitignore_ok, gitignore_detail = _gitignore_check(base)
    gitattributes_ok, gitattributes_detail = _gitattributes_check(base)
    changelog_style_ok, changelog_style_detail = _changelog_style(base, init_v)

    # -- CI workflows and release pipeline --
    wf_dir = base / ".github" / "workflows"
    ci_text = _read(wf_dir / "ci.yml")
    release_text = _read(wf_dir / "release.yml")
    win_text = _read(wf_dir / "windows-release.yml")
    ci_issues: list[str] = []
    if not ci_text:
        ci_issues.append("ci.yml missing")
    else:
        if "pytest" not in ci_text:
            ci_issues.append("ci.yml does not run pytest")
        if "ui_check.py" not in ci_text:
            ci_issues.append("ci.yml does not run ui_check.py")
    if not release_text or "SHA256SUMS-crk.txt" not in release_text:
        ci_issues.append("release.yml checksum step missing")
    if not win_text or "SHA256SUMS.txt" not in win_text or "CRK-Wraith-Setup-" not in win_text:
        ci_issues.append("windows-release.yml checksum step missing")
    ci_workflows_ok = not ci_issues
    ci_workflows_detail = ("ci, release and windows-release workflows are present"
                           if ci_workflows_ok else "; ".join(ci_issues))
    ci_deps_ok, ci_deps_detail = _ci_deps_check(base)
    workflow_hardening_ok, workflow_hardening_detail = _workflow_hardening_check(base)
    workflow_timeouts_ok, workflow_timeouts_detail = _workflow_timeouts_check(base)

    member_block = ""
    if "members = [" in release_text:
        member_block = release_text[release_text.index("members = ["):]
        member_block = member_block[:member_block.index("]")] if "]" in member_block else member_block
    release_issues: list[str] = []
    for member in ("crkwraith", "web", "presets", "docs", "tools", ".agent", "run.py", "start.bat",
                   "start-hidden.vbs", "requirements.txt"):
        if f'"{member}"' not in member_block:
            release_issues.append(f"zip member {member} missing")
    if "gh release upload" not in release_text:
        release_issues.append("release.yml does not upload assets")
    if "build_exe.py" not in win_text or "build_installer.py" not in win_text:
        release_issues.append("windows-release.yml build steps missing")
    release_ok = not release_issues
    release_detail = ("release zip, installer and checksum upload steps are present"
                      if release_ok else "; ".join(release_issues[:5]))

    # -- dependencies --
    deps = _deps_signal(base)
    deps_ok = deps["missing"] == 0
    deps_detail = (f"all {len(RUNTIME_DEPS)} runtime deps import; {deps['pinned']} pinned"
                   if deps_ok else f"{deps['missing']} runtime dep(s) missing")

    # -- agent docs and panel line --
    html = _read(base / "web" / "index.html")
    agent_docs_issues: list[str] = []
    for needle, label in (("## Repo agent", "README Repo agent section"),
                          ("python -m crkwraith.agent run", "README CLI command"),
                          (".agent/memory.json", "README memory path"),
                          ("hit rate", "README report line")):
        if needle not in readme:
            agent_docs_issues.append(label)
    if 'id="agentLine"' not in html:
        agent_docs_issues.append("dashboard agent line")
    agent_docs_ok = not agent_docs_issues
    agent_docs_detail = ("README Repo agent section and dashboard line are present"
                         if agent_docs_ok else "; ".join(agent_docs_issues))
    agents_layout_ok, agents_layout_detail = _agents_layout_check(base)

    checks = [
        _check("version_sync", version_ok, version_detail),
        _check("pyproject", pyproject_check_ok, pyproject_detail),
        _check("requirements", requirements_ok, requirements_detail),
        _check("readme_truth", truth_ok, truth_detail),
        _check("stale_test_rows", stale_ok, stale_detail),
        _check("docs_index", docs_ok, docs_detail),
        _check("changelog_notes", changelog_notes_ok, changelog_notes_detail),
        _check("whats_new", whats_new_ok, whats_new_detail),
        _check("tests", tests_ok, tests_detail),
        _check("english", english_ok, english_detail),
        _check("docs_links", docs_links_ok, docs_links_detail),
        _check("checksums", checksums_ok, checksums_detail),
        _check("memory_valid", memory_ok, memory_detail),
        _check("memory_health", memory_health_ok, memory_health_detail),
        _check("gitignore", gitignore_ok, gitignore_detail),
        _check("gitattributes", gitattributes_ok, gitattributes_detail),
        _check("changelog_style", changelog_style_ok, changelog_style_detail),
        _check("ci_workflows", ci_workflows_ok, ci_workflows_detail),
        _check("ci_deps", ci_deps_ok, ci_deps_detail),
        _check("workflow_hardening", workflow_hardening_ok, workflow_hardening_detail),
        _check("workflow_timeouts", workflow_timeouts_ok, workflow_timeouts_detail),
        _check("deps", deps_ok, deps_detail),
        _check("release_workflow", release_ok, release_detail),
        _check("agent_docs", agent_docs_ok, agent_docs_detail),
        _check("agents_layout", agents_layout_ok, agents_layout_detail),
    ]
    failing = [item["name"] for item in checks if not item["ok"]]

    # -- recent errors --
    mem = load_memory(base)
    errors: list[str] = []
    if tests.get("failed", 0) or tests.get("error"):
        errors.append(f"tests: {tests.get('error') or str(tests.get('failed')) + ' failed'}")
        errors.extend(test_errors[:4])
    for item in reversed(mem["history"]):
        if not item["ok"] and len(errors) < 8:
            errors.append(f"{item['kind']}: {item['detail']}"[:200])
    if not memory_ok:
        errors.append(f"memory: {memory_detail}")
    if english_hits:
        errors.extend(f"english: {hit}" for hit in english_hits[:3])
    for item in checks:
        if not item["ok"] and item["name"] not in ("tests", "english", "memory_valid") and len(errors) < 10:
            errors.append(f"check {item['name']}: {item['detail']}"[:200])
    errors = errors[:10]

    tests_out = {
        "total": int(tests.get("total") or 0),
        "passed": int(tests.get("passed") or 0),
        "failed": int(tests.get("failed") or 0),
        "skipped": int(tests.get("skipped") or 0),
        "command": str(tests.get("command") or ""),
        "source": str(tests.get("source") or ""),
    }
    return {
        "version": init_v,
        "tests": tests_out,
        "checks": checks,
        "ci": _read_ci(base, opts),
        "errors": errors,
        "deps": deps,
        "timestamp": _now_iso(),
        "elapsed_ms": int((time.perf_counter() - started) * 1000),
        "head": _git_head(base),
        "summary": {"checks_ok": len(checks) - len(failing), "checks_total": len(checks), "failing": failing},
        "version_pins": {
            "init": init_v,
            "pyproject": pyproject_v,
            "bundled": bundled_v,
            "pyproject_ok": pyproject_ok,
            "readme_ok": readme_ok,
            "bundled_ok": bundled_ok,
            "changelog_ok": changelog_ok,
        },
        "inventory": {"total": total, "files": file_count, "source": str(inventory.get("source") or "scan")},
    }


# --------------------------------------------------------------------------- #
# decide
# --------------------------------------------------------------------------- #


def decide(observation: dict[str, Any] | None, memory: dict[str, Any] | None = None,
           root: Path | str | None = None) -> list[dict[str, Any]]:
    """Rank the real repo actions with simple rules and the learned success rate."""
    obs = observation or {}
    mem = sanitize_memory(memory) if memory is not None else load_memory(root)
    checks = {item.get("name"): item for item in (obs.get("checks") or []) if isinstance(item, dict)}
    pins = obs.get("version_pins") or {}
    candidates: list[dict[str, Any]] = []

    def failed(name: str) -> dict[str, Any] | None:
        item = checks.get(name)
        return item if item and not item.get("ok") else None

    def add(kind: str, context: str, base: float, reason: str, expected: str) -> None:
        learned = rate(kind, mem, context=context)
        score = score_candidate(base, learned)
        explore = exploration_bonus(kind, mem, context=context)
        candidates.append({
            "id": f"{kind}:{context}",
            "kind": kind,
            "context": context,
            "title": title_for_kind(kind),
            "reason": reason,
            "base": base,
            "rate": learned,
            "score": score,
            "explore": explore,
            "priority": round(score + EXPLORE_WEIGHT * explore, 4),
            "expected": expected,
        })

    item = failed("memory_valid")
    if item:
        add("repair_memory", "memory", 0.9, item.get("detail") or "memory is missing or invalid",
            "fresh memory saved in .agent/memory.json")
    item = failed("memory_health")
    if item and not failed("memory_valid"):
        add("compact_memory", "memory", 0.55, item.get("detail") or "memory needs compacting",
            "memory is valid and compact")
    if pins.get("pyproject_ok") is False:
        add("sync_pyproject_version", "pyproject.toml", 0.95,
            "pyproject version does not match crkwraith/__init__.py",
            "pyproject version matches crkwraith/__init__.py")
    if pins.get("readme_ok") is False:
        add("fix_readme_version", "README.md", 0.85,
            "README version lines do not match the package version",
            "README badges, installer name and render line show the package version")
    if pins.get("bundled_ok") is False and pins.get("changelog_ok"):
        add("sync_bundled_version", "crkwraith/changelog.py", 0.8,
            "the first bundled changelog entry does not match CHANGELOG.md",
            "BUNDLED[0] matches the latest CHANGELOG.md section")
    item = failed("readme_truth")
    if item:
        add("fix_readme_truth", "README.md", 0.8, item.get("detail") or "README test counts are stale",
            "README and AGENTS test counts and test rows match the test files")
    item = failed("stale_test_rows")
    if item:
        add("fix_stale_test_rows", "README.md", 0.58, item.get("detail") or "README test table has stale rows",
            "README test table only lists real test files")
    item = failed("docs_index")
    if item:
        add("fix_docs_index", "docs/research", 0.7, item.get("detail") or "docs index is incomplete",
            "every research note is linked from README and the current note is present")
    item = failed("changelog_notes")
    if item:
        add("fix_changelog_notes", "CHANGELOG.md", 0.64,
            item.get("detail") or "research notes are not linked from CHANGELOG",
            "every research note is linked from its CHANGELOG section")
    item = failed("whats_new")
    if item:
        add("sync_whats_new", "README.md", 0.68, item.get("detail") or "README what's new section is stale",
            "README What's new bullets match CHANGELOG")
    item = failed("checksums")
    if item:
        add("refresh_checksums", "presets/SHA256SUMS.txt", 0.75,
            item.get("detail") or "preset checksums are stale",
            "presets/SHA256SUMS.txt matches every preset json")
    item = failed("gitignore")
    if item:
        add("fix_gitignore", ".gitignore", 0.6, item.get("detail") or "gitignore is missing patterns",
            "gitignore lists build output, test cache and agent temp files")
    item = failed("gitattributes")
    if item:
        add("fix_gitattributes", ".gitattributes", 0.59,
            item.get("detail") or "gitattributes is missing rules",
            "gitattributes lists text and binary rules")
    item = failed("requirements")
    if item:
        add("fix_requirements", "requirements.txt", 0.72,
            item.get("detail") or "requirements.txt is out of sync with pyproject.toml",
            "requirements.txt matches pyproject dependencies")
    item = failed("agent_docs")
    if item:
        add("fix_agent_docs", "agent_docs", 0.65, item.get("detail") or "agent docs are incomplete",
            "README Repo agent section and dashboard line are present")
    item = failed("docs_links")
    if item:
        add("fix_docs_links", "docs_links", 0.62, item.get("detail") or "local markdown links are broken",
            "every local markdown link resolves")
    item = failed("agents_layout")
    if item:
        add("fix_agents_layout", "AGENTS.md", 0.63, item.get("detail") or "AGENTS layout is missing modules",
            "every package module is listed in the AGENTS layout table")
    item = failed("workflow_timeouts")
    if item:
        add("fix_workflow_timeouts", ".github/workflows", 0.6,
            item.get("detail") or "workflow jobs are missing timeout-minutes",
            "every workflow job sets timeout-minutes")
    item = failed("ci_deps")
    if item:
        add("fix_ci_deps", ".github/workflows/ci.yml", 0.61,
            item.get("detail") or "ci.yml is missing pyproject dependencies",
            "ci.yml installs every pyproject dependency")
    candidates.sort(key=lambda c: (-c["score"], -c["base"], c["kind"], c["context"]))
    return candidates


# --------------------------------------------------------------------------- #
# act
# --------------------------------------------------------------------------- #


def _is_dry(options: dict[str, Any] | None) -> bool:
    opts = options or {}
    return bool(opts.get("dry_run") or opts.get("dryRun"))


def _act_repair_memory(root: Path, dry: bool) -> dict[str, Any]:
    raw, err = read_memory_file(root)
    if err == "missing":
        if dry:
            return _result(True, True, "would start fresh memory")
        save_memory(empty_memory(), root)
        return _result(True, True, "memory started")
    if not err:
        valid, why = validate_memory(raw)
        if valid:
            return _result(True, False, "memory is valid")
        err = why
    if dry:
        return _result(True, True, "would archive bad memory and reset")
    archived = _archive_memory(root)
    save_memory(empty_memory(), root)
    return _result(True, True, f"memory archived to {archived} and reset")


def _act_sync_pyproject_version(root: Path, dry: bool) -> dict[str, Any]:
    init_v = _init_version(root)
    if not init_v:
        return _result(False, False, "crkwraith/__init__.py has no __version__")
    path = root / "pyproject.toml"
    text = _read(path)
    data, err = _load_pyproject(root)
    if err:
        return _result(False, False, err)
    project = data.get("project") if isinstance(data.get("project"), dict) else {}
    current = str(project.get("version") or "")
    if current == init_v:
        return _result(True, False, f"pyproject version already {init_v}")
    updated = _PROJECT_VERSION_RE.sub(f'version = "{init_v}"', text, count=1)
    if updated == text:
        return _result(False, False, "could not find the project version line in pyproject.toml")
    if dry:
        return _result(True, True, f"would set pyproject version {current} -> {init_v}")
    _atomic_write(path, updated)
    return _result(True, True, f"pyproject version {current} -> {init_v}")


def _act_fix_readme_version(root: Path, dry: bool) -> dict[str, Any]:
    init_v = _init_version(root)
    if not init_v:
        return _result(False, False, "crkwraith/__init__.py has no __version__")
    path = root / "README.md"
    text = _read(path)
    if not text:
        return _result(False, False, "README.md is missing")
    updated = text
    edits = 0
    for pattern, replacement in (
        (r"version-\d+\.\d+\.\d+-ffb347", f"version-{init_v}-ffb347"),
        (r"Download-CRK--Wraith--Setup--\d+\.\d+\.\d+-ffb347", f"Download-CRK--Wraith--Setup--{init_v}-ffb347"),
        (r"CRK-Wraith-Setup-\d+\.\d+\.\d+\.exe", f"CRK-Wraith-Setup-{init_v}.exe"),
        (r"current desktop app \(\d+\.\d+\.\d+:", f"current desktop app ({init_v}:"),
    ):
        updated, count = re.subn(pattern, replacement, updated)
        edits += count
    if updated == text:
        return _result(True, False, f"README version lines already match {init_v}")
    if dry:
        return _result(True, True, f"would update {edits} README version line(s) to {init_v}")
    _atomic_write(path, updated)
    return _result(True, True, f"README version lines updated to {init_v} ({edits} edits)")


def _bundled_entry_text(entry: dict[str, Any]) -> str:
    lines = [
        "    {",
        f'        "version": {json.dumps(entry.get("version") or "")},',
        f'        "date": {json.dumps(entry.get("date") or "")},',
        '        "bullets": [',
    ]
    for bullet in (entry.get("bullets") or [])[:3]:
        lines.append(f"            {json.dumps(str(bullet))},")
    lines += ["        ],", "    },"]
    return "\n".join(lines)


def _act_sync_bundled_version(root: Path, dry: bool) -> dict[str, Any]:
    init_v = _init_version(root)
    entries = _parse_changelog_entries(_read(root / "CHANGELOG.md"), max_versions=1, max_bullets=3)
    if not entries:
        return _result(False, False, "CHANGELOG.md has no version section")
    entry = entries[0]
    if init_v and entry["version"] != init_v:
        return _result(False, False, f"CHANGELOG.md newest version is {entry['version']}, not {init_v}")
    path = root / "crkwraith" / "changelog.py"
    text = _read(path)
    match = re.search(r"BUNDLED: list\[dict\] = \[\n    \{\n.*?\n    \},\n", text, re.S)
    if not match:
        return _result(False, False, "could not find the first BUNDLED entry in crkwraith/changelog.py")
    block = match.group(0)
    new_block = "BUNDLED: list[dict] = [\n" + _bundled_entry_text(entry) + "\n"
    if new_block == block:
        return _result(True, False, "BUNDLED already matches CHANGELOG.md")
    old_version = _bundled_version(root)
    if dry:
        return _result(True, True, f"would update BUNDLED[0] {old_version or 'missing'} -> {entry['version']}")
    updated = text[:match.start()] + new_block + text[match.end():]
    _atomic_write(path, updated)
    return _result(True, True, f"BUNDLED[0] updated {old_version or 'missing'} -> {entry['version']}")


def _docstring_summary(path: Path) -> str:
    try:
        tree = ast.parse(_read(path))
        doc = ast.get_docstring(tree) or ""
    except SyntaxError:
        doc = ""
    text = " ".join(doc.strip().split())
    text = re.sub(r"^crk-wraith\s+[0-9.]+\s*:\s*", "", text, flags=re.I)
    if len(text) > 150:
        text = text[:150].rsplit(" ", 1)[0] + "..."
    text = text.replace("|", "/").strip().rstrip(".")
    return text or f"tests for {path.stem}"


def _act_fix_readme_truth(root: Path, dry: bool) -> dict[str, Any]:
    inventory = count_tests(root)
    total = inventory["total"]
    files = inventory["files"]
    if total <= 0 or not files:
        return _result(False, False, "no test files found")
    file_count = len(files)
    word = _number_word(file_count)
    readme_path = root / "README.md"
    agents_path = root / "AGENTS.md"
    readme = _read(readme_path)
    agents = _read(agents_path)
    if not readme:
        return _result(False, False, "README.md is missing")
    original_readme = readme
    original_agents = agents
    notes: list[str] = []

    updated = re.sub(r"tests-\d+%20passing", f"tests-{total}%20passing", readme, count=1)
    if updated != readme:
        notes.append("badge")
    readme = updated
    updated = re.sub(r"(python -m pytest -q\s+#\s*)\d+( tests)", rf"\g<1>{total}\g<2>", readme, count=1)
    if updated != readme:
        notes.append("pytest line")
    readme = updated
    updated = re.sub(r"\d+ tests across [a-z-]+ files:", f"{total} tests across {word} files:", readme, count=1)
    if updated != readme:
        notes.append("summary")
    readme = updated

    fixed_rows: list[str] = []

    def fix_row(match: re.Match[str]) -> str:
        name, number, tail = match.group(1), int(match.group(2)), match.group(3)
        actual = files.get(name)
        if actual is not None and actual != number:
            fixed_rows.append(name)
            return f"| `tests/{name}` | {actual} |{tail}"
        return match.group(0)

    readme = _TEST_ROW_RE.sub(fix_row, readme)
    present = {name for name, _number, _tail in _TEST_ROW_RE.findall(readme)}
    missing = sorted(name for name in files if name not in present)
    if missing:
        rows = [f"| `tests/{name}` | {files[name]} | {_docstring_summary(root / 'tests' / name)} |"
                for name in missing]
        matches = list(_TEST_ROW_ANY_RE.finditer(readme))
        if matches:
            pos = matches[-1].end()
            readme = readme[:pos] + "\n" + "\n".join(rows) + readme[pos:]
        else:
            readme = readme.rstrip("\n") + "\n\n" + "\n".join(rows) + "\n"
        notes.append(f"{len(missing)} rows added")

    updated = re.sub(r"pytest suite \(\d+ tests across [a-z-]+ files\)",
                     f"pytest suite ({total} tests across {word} files)", agents, count=1)
    if updated != agents:
        notes.append("AGENTS suite")
    agents = updated
    updated = re.sub(r"(python -m pytest -q\s+#\s*)\d+( tests)", rf"\g<1>{total}\g<2>", agents, count=1)
    if updated != agents:
        notes.append("AGENTS pytest line")
    agents = updated

    changed = readme != original_readme or agents != original_agents
    if not changed:
        return _result(True, False, "README and AGENTS test counts already match")
    detail = (f"tests {total} across {word} files; " + ", ".join(notes)
              + (f"; fixed {len(fixed_rows)} row(s)" if fixed_rows else ""))
    if dry:
        return _result(True, True, "would update: " + detail)
    if readme != original_readme:
        _atomic_write(readme_path, readme)
    if agents != original_agents:
        _atomic_write(agents_path, agents)
    return _result(True, True, detail)


def _act_fix_stale_test_rows(root: Path, dry: bool) -> dict[str, Any]:
    path = root / "README.md"
    text = _read(path)
    if not text:
        return _result(False, False, "README.md is missing")
    inventory = count_tests(root)
    if not inventory["files"]:
        return _result(False, False, "no test files found")
    known = set(inventory["files"])
    removed: list[str] = []
    kept: list[str] = []
    for line in text.splitlines():
        match = _TEST_ROW_RE.match(line)
        if match and match.group(1) not in known:
            removed.append(match.group(1))
            continue
        kept.append(line)
    if not removed:
        return _result(True, False, "README test table has no stale rows")
    new_text = "\n".join(kept)
    if text.endswith("\n"):
        new_text += "\n"
    detail = ", ".join(removed)
    if dry:
        return _result(True, True, f"would remove stale test rows: {detail}")
    _atomic_write(path, new_text)
    return _result(True, True, f"removed stale test rows: {detail}")


def _act_fix_changelog_notes(root: Path, dry: bool) -> dict[str, Any]:
    path = root / "CHANGELOG.md"
    text = _read(path)
    if not text:
        return _result(False, False, "CHANGELOG.md is missing")
    notes = _research_notes(root)
    if not notes:
        return _result(False, False, "no research notes found")
    sections = _changelog_sections(text)
    missing: list[tuple[str, str]] = []
    for name in notes:
        version = name[len("round-"):-len(".md")]
        section = sections.get(version, "")
        if not section or f"docs/research/{name}" not in section:
            missing.append((version, name))
    if not missing:
        return _result(True, False, "every research note is linked from CHANGELOG")
    no_section = [version for version, _name in missing if version not in sections]
    if no_section:
        return _result(False, False, "CHANGELOG has no section for " + ", ".join(no_section[:5]))
    lines = text.split("\n")
    added: list[str] = []
    for version, name in missing:
        heading_re = re.compile(rf"^## {re.escape(version)}\b")
        start = next((index for index, line in enumerate(lines) if heading_re.match(line)), -1)
        if start < 0:
            continue
        end = start + 1
        while end < len(lines) and not lines[end].startswith("## "):
            end += 1
        last = end - 1
        while last > start and not lines[last].strip():
            last -= 1
        link = f"[docs/research/{name}](docs/research/{name})"
        note_line = f"- **Research note** \u2014 {link}."
        insert_at = last + 1
        prefix = [] if lines[last].lstrip().startswith(("- ", "  ")) else [""]
        lines[insert_at:insert_at] = [*prefix, note_line]
        added.append(version)
    if not added:
        return _result(True, False, "every research note is linked from CHANGELOG")
    if dry:
        return _result(True, True, "would link research notes in CHANGELOG: " + ", ".join(added))
    new_text = "\n".join(lines)
    if text.endswith("\n") and not new_text.endswith("\n"):
        new_text += "\n"
    _atomic_write(path, new_text)
    return _result(True, True, "linked research notes in CHANGELOG: " + ", ".join(added))


def _act_fix_docs_index(root: Path, dry: bool) -> dict[str, Any]:
    init_v = _init_version(root)
    research = root / "docs" / "research"
    if not research.is_dir():
        return _result(False, False, "docs/research folder is missing")
    if init_v and not (research / f"round-{init_v}.md").is_file():
        return _result(False, False, f"missing research note docs/research/round-{init_v}.md")
    notes = sorted(path.name for path in research.glob("round-*.md"))
    readme_path = root / "README.md"
    readme = _read(readme_path)
    if not readme:
        return _result(False, False, "README.md is missing")
    missing = [name for name in notes if name not in readme]
    if not missing:
        return _result(True, False, "every research note is linked from README")
    added: list[str] = []
    for name in missing:
        version = name[len("round-"):-len(".md")]
        link = f"[docs/research/{name}](docs/research/{name})"
        line = f"- **Research note** \u2014 {link}."
        heading = f"## What {version} changes"
        lines = readme.split("\n")
        found = False
        for index, current in enumerate(lines):
            if current.strip() != heading:
                continue
            end = index + 1
            while end < len(lines) and not lines[end].startswith("## "):
                end += 1
            last = end - 1
            while last > index and not lines[last].strip():
                last -= 1
            insert_at = last + 1
            lines[insert_at:insert_at] = [line]
            if insert_at + 1 < len(lines) and lines[insert_at + 1].strip():
                lines.insert(insert_at + 1, "")
            readme = "\n".join(lines)
            found = True
            break
        if not found:
            if not readme.endswith("\n"):
                readme += "\n"
            readme += f"\n{heading}\n\n{line}\n"
        added.append(version)
    if dry:
        return _result(True, True, "would link research notes: " + ", ".join(added))
    _atomic_write(readme_path, readme)
    return _result(True, True, "linked research notes: " + ", ".join(added))


def _act_refresh_checksums(root: Path, dry: bool) -> dict[str, Any]:
    expected = _expected_checksums(root)
    if not expected:
        return _result(False, False, "no preset json files in presets/")
    text = "".join(f"{digest}  {name}\n" for name, digest in sorted(expected.items()))
    path = root / CHECKSUMS_REL
    if _read(path) == text:
        return _result(True, False, "presets/SHA256SUMS.txt already matches")
    if dry:
        return _result(True, True, f"would write presets/SHA256SUMS.txt for {len(expected)} presets")
    _atomic_write(path, text)
    return _result(True, True, f"presets/SHA256SUMS.txt updated for {len(expected)} presets")


def _act_fix_gitignore(root: Path, dry: bool) -> dict[str, Any]:
    path = root / GITIGNORE_REL
    text = _read(path) if path.is_file() else ""
    lines = {line.strip() for line in text.splitlines()
             if line.strip() and not line.strip().startswith("#")}
    missing = [pattern for pattern in GITIGNORE_REQUIRED if pattern not in lines]
    if not missing:
        return _result(True, False, "gitignore already has every required pattern")
    if dry:
        return _result(True, True, "would add gitignore patterns: " + ", ".join(missing))
    addition = ""
    if text and not text.endswith("\n"):
        addition += "\n"
    if text and "# repo agent" not in text:
        addition += "\n# repo agent\n"
    addition += "".join(f"{pattern}\n" for pattern in missing)
    _atomic_write(path, text + addition)
    return _result(True, True, "added gitignore patterns: " + ", ".join(missing))


def _act_fix_gitattributes(root: Path, dry: bool) -> dict[str, Any]:
    path = root / GITATTRIBUTES_REL
    text = _read(path) if path.is_file() else ""
    lines = {line.strip() for line in text.splitlines()
             if line.strip() and not line.strip().startswith("#")}
    missing = [rule for rule in GITATTRIBUTES_REQUIRED if rule not in lines]
    if not missing:
        return _result(True, False, "gitattributes already has every required rule")
    if dry:
        return _result(True, True, "would add gitattributes rules: " + ", ".join(missing))
    addition = ""
    if text and not text.endswith("\n"):
        addition += "\n"
    addition += "".join(f"{rule}\n" for rule in missing)
    _atomic_write(path, text + addition)
    return _result(True, True, "added gitattributes rules: " + ", ".join(missing))


def _act_compact_memory(root: Path, dry: bool) -> dict[str, Any]:
    raw, err = read_memory_file(root)
    if err == "missing":
        return _result(False, False, "memory file is missing")
    if err:
        return _result(False, False, err)
    valid, why = validate_memory(raw)
    if not valid:
        return _result(False, False, why)
    compact = sanitize_memory(raw)
    if compact == raw:
        return _result(True, False, "memory is already compact")
    history_before = len(raw.get("history") or [])
    blocked_before = len(raw.get("blocked") or [])
    detail = (f"history {history_before} -> {len(compact['history'])}, "
              f"blocked {blocked_before} -> {len(compact['blocked'])}, "
              f"contexts {len(compact['contexts'])}, cycles {len(compact['cycles'])}")
    if dry:
        return _result(True, True, "would compact memory: " + detail)
    save_memory(compact, root)
    return _result(True, True, "memory compacted: " + detail)


def _act_fix_requirements(root: Path, dry: bool) -> dict[str, Any]:
    runtime, optional, err = _pyproject_deps(root)
    if err:
        return _result(False, False, err)
    if not runtime:
        return _result(False, False, "pyproject has no runtime dependencies")
    path = root / "requirements.txt"
    text = _read(path) if path.is_file() else ""
    wanted = {**optional, **runtime}
    out: list[str] = []
    seen: set[str] = set()
    changes: list[str] = []
    for line in text.splitlines():
        name, spec = _split_dep(line)
        if not name or name not in wanted:
            out.append(line)
            continue
        seen.add(name)
        if spec == wanted[name]:
            out.append(line)
            continue
        clean, hash_sep, comment = line.partition("#")
        marker = ";" + clean.split(";", 1)[1] if ";" in clean else ""
        new_line = f"{name}{wanted[name]}{marker}"
        if hash_sep:
            new_line += "  #" + comment
        out.append(new_line)
        changes.append(f"{name} {spec or '(any)'} -> {wanted[name] or '(any)'}")
    for name in sorted(runtime):
        if name not in seen:
            out.append(f"{name}{runtime[name]}")
            changes.append(f"add {name}{runtime[name]}")
    if not changes:
        return _result(True, False, "requirements.txt already matches pyproject")
    new_text = "\n".join(out) + ("\n" if out else "")
    detail = ", ".join(changes)
    if dry:
        return _result(True, True, "would update requirements.txt: " + detail)
    _atomic_write(path, new_text)
    return _result(True, True, "requirements.txt updated: " + detail)


def _act_fix_agent_docs(root: Path, dry: bool) -> dict[str, Any]:
    readme_path = root / "README.md"
    html_path = root / "web" / "index.html"
    readme = _read(readme_path)
    html = _read(html_path)
    notes: list[str] = []
    new_readme = readme
    needles = ("## Repo agent", "python -m crkwraith.agent run", ".agent/memory.json", "hit rate")
    missing = [needle for needle in needles if needle not in readme]
    if missing:
        if "## Repo agent" not in readme:
            if new_readme and not new_readme.endswith("\n"):
                new_readme += "\n"
            if new_readme:
                new_readme += "\n"
            new_readme += AGENT_DOC_SECTION
            notes.append("README Repo agent section")
        else:
            additions: list[str] = []
            if "python -m crkwraith.agent run" in missing:
                additions.append("```pwsh\npython -m crkwraith.agent run\n```")
            if ".agent/memory.json" in missing:
                additions.append("Memory file: `.agent/memory.json`.")
            if "hit rate" in missing:
                additions.append("The report line shows the hit rate and blocked count.")
            if additions:
                if new_readme and not new_readme.endswith("\n"):
                    new_readme += "\n"
                new_readme += "\n" + "\n".join(additions) + "\n"
                notes.append("README agent docs lines")
    new_html = html
    if 'id="agentLine"' not in html:
        lines = html.splitlines(keepends=True)
        anchor = next((i for i, line in enumerate(lines) if 'id="verLine"' in line), -1)
        if anchor < 0:
            return _result(False, False, "could not find verLine in web/index.html to add the agent line")
        lines.insert(anchor + 1, AGENT_DOC_LINE)
        new_html = "".join(lines)
        notes.append("dashboard agent line")
    if new_readme == readme and new_html == html:
        return _result(True, False, "agent docs already complete")
    if dry:
        return _result(True, True, "would add " + ", ".join(notes))
    if new_readme != readme:
        _atomic_write(readme_path, new_readme)
    if new_html != html:
        _atomic_write(html_path, new_html)
    return _result(True, True, "added " + ", ".join(notes))


def _act_fix_agents_layout(root: Path, dry: bool) -> dict[str, Any]:
    path = root / "AGENTS.md"
    text = _read(path)
    if not text:
        return _result(False, False, "AGENTS.md is missing")
    modules = _agents_modules(root)
    if not modules:
        return _result(False, False, "no crkwraith modules found")
    missing = [name for name in modules if f"| `crkwraith/{name}` |" not in text]
    if not missing:
        return _result(True, False, "AGENTS layout already lists every module")
    lines = text.splitlines()
    last = max((i for i, line in enumerate(lines) if line.startswith("| `crkwraith/")), default=-1)
    if last < 0:
        return _result(False, False, "could not find crkwraith rows in AGENTS layout")
    rows: list[str] = []
    for name in missing:
        module = root / "crkwraith" / name
        summary = _docstring_summary(module)
        if summary == f"tests for {module.stem}":
            summary = f"module in crkwraith/{name}"
        rows.append(f"| `crkwraith/{name}` | {summary} |")
    new_text = "\n".join(lines[:last + 1] + rows + lines[last + 1:])
    if text.endswith("\n"):
        new_text += "\n"
    detail = ", ".join(missing)
    if dry:
        return _result(True, True, f"would add AGENTS layout rows: {detail}")
    _atomic_write(path, new_text)
    return _result(True, True, f"added AGENTS layout rows: {detail}")


def _act_sync_whats_new(root: Path, dry: bool) -> dict[str, Any]:
    init_v = _init_version(root)
    if not init_v:
        return _result(False, False, "crkwraith/__init__.py has no __version__")
    expected = _changelog_raw_bullets(root, init_v)[:3]
    if not expected:
        return _result(False, False, f"CHANGELOG has no {init_v} bullets")
    path = root / "README.md"
    readme = _read(path)
    if not readme:
        return _result(False, False, "README.md is missing")
    heading = f"## What {init_v} changes"
    lines = readme.splitlines()
    index = next((i for i, line in enumerate(lines) if line.strip() == heading), -1)
    new_bullets = [f"- {bullet}" for bullet in expected]
    if index >= 0:
        end = next((i for i in range(index + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
        block = lines[index + 1:end]
        positions = [i for i, line in enumerate(block) if line.strip().startswith("- ")]
        if positions:
            first, last = positions[0], positions[-1]
            block = block[:first] + new_bullets + block[last + 1:]
        else:
            block = [""] + new_bullets + ([""] if block else [])
        new_lines = lines[:index + 1] + block + lines[end:]
    else:
        section = [heading, "", *new_bullets, ""]
        insert_at = next((i for i, line in enumerate(lines) if line.startswith("## What ")), -1)
        if insert_at >= 0:
            new_lines = lines[:insert_at] + section + lines[insert_at:]
        else:
            while lines and not lines[-1].strip():
                lines.pop()
            new_lines = [*lines, "", *section]
    new_readme = "\n".join(new_lines).rstrip("\n") + "\n"
    if new_readme == readme:
        return _result(True, False, f"README What {init_v} changes already matches CHANGELOG")
    if dry:
        return _result(True, True, f"would sync README What {init_v} changes from CHANGELOG")
    _atomic_write(path, new_readme)
    return _result(True, True, f"synced README What {init_v} changes from CHANGELOG")


def _docs_basename_index(root: Path) -> dict[str, list[Path]]:
    index: dict[str, list[Path]] = {}
    skip = {".git", "build", "dist", "node_modules", "__pycache__", ".venv", ".pytest_cache", ".agent"}
    for current, dirs, files in os.walk(root):
        dirs[:] = [name for name in dirs if name not in skip]
        for name in files:
            index.setdefault(name, []).append(Path(current) / name)
    return index


def _rewrite_docs_links(text: str, path: Path, root: Path, index: dict[str, list[Path]],
                        fixed: list[str], unresolved: list[str]) -> str:
    def replace_link(match: re.Match[str]) -> str:
        raw = match.group(1).strip()
        if not raw or raw.startswith(_MD_EXTERNAL_PREFIXES):
            return match.group(0)
        parts = raw.split(None, 1)
        path_part = parts[0].strip("<>")
        suffix = (" " + parts[1]) if len(parts) > 1 else ""
        if not path_part or path_part.startswith("#"):
            return match.group(0)
        base_target, sep, fragment = path_part.partition("#")
        target_path, qsep, query = base_target.partition("?")
        if not target_path or (path.parent / target_path).exists():
            return match.group(0)
        candidates = index.get(Path(target_path).name, [])
        rel_path = path.relative_to(root).as_posix()
        if len(candidates) != 1:
            unresolved.append(f"{rel_path}: {raw}")
            return match.group(0)
        rel = os.path.relpath(candidates[0], path.parent).replace("\\", "/")
        new_path_part = rel + (qsep + query) + (sep + fragment)
        fixed.append(f"{rel_path}: {path_part} -> {new_path_part}")
        whole = match.group(0)
        start = match.start(1) - match.start(0)
        end = match.end(1) - match.start(0)
        return whole[:start] + new_path_part + suffix + whole[end:]

    out: list[str] = []
    in_fence = False
    for line in text.splitlines(keepends=True):
        fence_line, in_fence = _fence_step(line, in_fence)
        if fence_line or in_fence:
            out.append(line)
            continue
        parts: list[str] = []
        last = 0
        for match in _MD_LINK_RE.finditer(_mask_inline_code(line)):
            parts.append(line[last:match.start()])
            parts.append(replace_link(match))
            last = match.end()
        parts.append(line[last:])
        out.append("".join(parts))
    return "".join(out)


def _act_fix_docs_links(root: Path, dry: bool) -> dict[str, Any]:
    files = _markdown_files(root)
    if not files:
        return _result(False, False, "no markdown files found")
    index = _docs_basename_index(root)
    changed: dict[Path, str] = {}
    fixed: list[str] = []
    unresolved: list[str] = []
    for path in files:
        original = _read(path)
        updated = _rewrite_docs_links(original, path, root, index, fixed, unresolved)
        if updated != original:
            changed[path] = updated
    if unresolved:
        return _result(False, False, "could not fix links: " + "; ".join(unresolved[:5]))
    if not changed:
        return _result(True, False, "all local markdown links already resolve")
    detail = f"{len(fixed)} link(s): " + "; ".join(fixed[:5])
    if dry:
        return _result(True, True, "would fix " + detail)
    for path, text in changed.items():
        _atomic_write(path, text)
    return _result(True, True, "fixed " + detail)


def _act_fix_workflow_timeouts(root: Path, dry: bool) -> dict[str, Any]:
    folder = root / ".github" / "workflows"
    files = sorted([*folder.glob("*.yml"), *folder.glob("*.yaml")]) if folder.is_dir() else []
    if not files:
        return _result(False, False, "no workflow files found")
    changed: dict[Path, str] = {}
    added: list[str] = []
    total_jobs = 0
    for path in files:
        original = _read(path)
        if not original:
            continue
        total_jobs += len(_workflow_job_timeouts(original))
        updated, jobs = _add_missing_workflow_timeouts(original)
        if jobs:
            changed[path] = updated
            added.extend(f"{path.name}:{job}" for job in jobs)
    if total_jobs == 0:
        return _result(False, False, "no workflow jobs found")
    if not added:
        return _result(True, False, "every workflow job sets timeout-minutes")
    detail = ", ".join(added[:5])
    if dry:
        return _result(True, True, f"would add timeout-minutes to {detail}")
    for path, text in changed.items():
        _atomic_write(path, text)
    return _result(True, True, f"added timeout-minutes to {detail}")


def _act_fix_ci_deps(root: Path, dry: bool) -> dict[str, Any]:
    reqs, err = _ci_required_deps(root)
    if err:
        return _result(False, False, err)
    if not reqs:
        return _result(False, False, "pyproject has no CI dependencies")
    path = root / ".github" / "workflows" / "ci.yml"
    text = _read(path)
    if not text:
        return _result(False, False, "ci.yml is missing")
    jobs = _ci_pip_jobs(text)
    if not jobs:
        return _result(False, False, "ci.yml has no jobs")
    pip_jobs = [job for job in jobs if job["lines"]]
    if not pip_jobs:
        return _result(False, False, "ci.yml has no pip install lines")
    lines = text.splitlines()
    changes: dict[int, str] = {}
    added: list[str] = []
    for job in pip_jobs:
        installed = set().union(*(line["packages"] for line in job["lines"]))
        missing = sorted(set(reqs) - installed)
        if not missing:
            continue
        target = job["lines"][-1]
        tokens = [reqs[name] for name in missing]
        line = lines[target["index"]]
        body, sep, comment = line.partition("#")
        new_line = body.rstrip() + " " + " ".join(tokens)
        if sep:
            new_line += " " + sep + comment
        changes[target["index"]] = new_line
        added.extend(f"{job['name']}:{name}" for name in missing)
    if not added:
        return _result(True, False, "ci.yml installs every pyproject dependency")
    detail = ", ".join(added[:5])
    if dry:
        return _result(True, True, f"would add missing CI deps: {detail}")
    for index, new_line in changes.items():
        lines[index] = new_line
    out = "\n".join(lines)
    if text.endswith("\n"):
        out += "\n"
    _atomic_write(path, out)
    return _result(True, True, f"added missing CI deps: {detail}")


_ACTIONS = {
    "repair_memory": _act_repair_memory,
    "sync_pyproject_version": _act_sync_pyproject_version,
    "fix_readme_version": _act_fix_readme_version,
    "sync_bundled_version": _act_sync_bundled_version,
    "fix_readme_truth": _act_fix_readme_truth,
    "fix_docs_index": _act_fix_docs_index,
    "refresh_checksums": _act_refresh_checksums,
    "fix_gitignore": _act_fix_gitignore,
    "fix_gitattributes": _act_fix_gitattributes,
    "compact_memory": _act_compact_memory,
    "fix_requirements": _act_fix_requirements,
    "fix_agent_docs": _act_fix_agent_docs,
    "sync_whats_new": _act_sync_whats_new,
    "fix_docs_links": _act_fix_docs_links,
    "fix_agents_layout": _act_fix_agents_layout,
    "fix_stale_test_rows": _act_fix_stale_test_rows,
    "fix_changelog_notes": _act_fix_changelog_notes,
    "fix_workflow_timeouts": _act_fix_workflow_timeouts,
    "fix_ci_deps": _act_fix_ci_deps,
}


def act(candidate: dict[str, Any] | None, options: dict[str, Any] | None = None,
        root: Path | str | None = None) -> dict[str, Any]:
    """Apply one candidate action for real (or compute what dry-run would change)."""
    if not isinstance(candidate, dict) or not candidate.get("kind"):
        return _result(False, False, "no candidate")
    kind = str(candidate["kind"])
    handler = _ACTIONS.get(kind)
    if handler is None:
        return _result(False, False, f"no action for {kind}")
    opts = options or {}
    base = _root(opts.get("root") or root)
    try:
        return handler(base, _is_dry(opts))
    except Exception as exc:
        return _result(False, False, f"{type(exc).__name__}: {exc}")


# --------------------------------------------------------------------------- #
# learn / cycle / status
# --------------------------------------------------------------------------- #


def learn(candidate: dict[str, Any], result: dict[str, Any] | None,
          root: Path | str | None = None, cooldown_s: float | None = None) -> dict[str, Any]:
    """Save one outcome in memory and return the new summary."""
    base = _root(root)
    mem = apply_outcome(load_memory(base), candidate, result, cooldown_s=cooldown_s)
    save_memory(mem, base)
    return summarize(mem)


def run_cycle(options: dict[str, Any] | None = None, root: Path | str | None = None) -> dict[str, Any]:
    """Observe, decide, skip blocked candidates, act the best one and learn."""
    opts = dict(options or {})
    base = _root(opts.get("root") or root)
    dry = _is_dry(opts)
    observation = observe(base, opts)
    before = load_memory(base)
    now = _moment(opts.get("now"))
    now_iso = _iso(now) if opts.get("now") is not None else None
    candidates = decide(observation, memory=before, root=base)
    allowed: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for item in candidates:
        if is_blocked(item["kind"], item["context"], before, now=now):
            entry = blocked_entry(item["kind"], item["context"], before) or {}
            skipped.append({"id": item["id"], "kind": item["kind"], "context": item["context"],
                            "until": entry.get("until") or ""})
        else:
            allowed.append(item)
    chosen = max(allowed, key=lambda item: item.get("priority", item["score"])) if allowed else None
    explored = bool(chosen and candidates and chosen["id"] != candidates[0]["id"])
    if dry:
        return {
            "observation": observation,
            "candidates": candidates,
            "chosen": chosen,
            "result": None,
            "dry_run": True,
            "skipped": skipped,
            "explored": explored,
            "memory": summarize(before),
            "report_line": report_line(chosen["title"] if chosen else None, before),
        }
    result = None
    mem = before
    if chosen is not None:
        result = act(chosen, {**opts, "observation": observation}, root=base)
        mem = apply_outcome(mem, chosen, result, ts=now_iso, cooldown_s=opts.get("cooldown_s"))
    mem = record_cycle(mem, observation, chosen, result, ts=now_iso, skipped=len(skipped))
    save_memory(mem, base)
    after = load_memory(base)
    return {
        "observation": observation,
        "candidates": candidates,
        "chosen": chosen,
        "result": result,
        "dry_run": False,
        "skipped": skipped,
        "explored": explored,
        "memory": summarize(after),
        "report_line": report_line(chosen["title"] if chosen else None, after),
    }


def status(root: Path | str | None = None) -> dict[str, Any]:
    """Memory summary: hit rate, per-kind stats, blocked list and the last result."""
    base = _root(root)
    mem = load_memory(base)
    summary = summarize(mem, with_last=True)
    last = summary.get("last")
    summary["last_decision"] = title_for_kind(last["kind"]) if last else ""
    summary["report_line"] = report_line(summary["last_decision"] if last else None, mem)
    summary["memory_file"] = MEMORY_REL.as_posix()
    return summary


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #


def _print_run(report: dict[str, Any]) -> None:
    obs = report["observation"]
    print(f"version {obs.get('version') or '?'} · tests {obs['tests']['passed']}/{obs['tests']['total']} passed"
          f" ({obs['tests']['source'] or obs['tests']['command']}) · observed in {obs.get('elapsed_ms', 0)} ms")
    checks = obs.get("checks") or []
    bad = [item for item in checks if not item.get("ok")]
    print(f"checks: {len(checks) - len(bad)}/{len(checks)} ok")
    for item in checks:
        print(f"  [{'ok' if item['ok'] else 'FAIL'}] {item['name']}: {item['detail']}")
    candidates = report.get("candidates") or []
    print(f"candidates: {len(candidates)}")
    for item in candidates[:5]:
        print(f"  {item['score']:.4f}  {item['kind']} ({item['context']}) — {item['title']}")
    skipped = report.get("skipped") or []
    if skipped:
        print(f"skipped: {len(skipped)} blocked candidate(s)")
    if report.get("explored"):
        print("explored: top candidate was blocked, chose the next one")
    chosen = report.get("chosen")
    if report.get("dry_run"):
        print(f"dry run: would choose {chosen['title'] if chosen else 'nothing to do'}")
    elif chosen:
        result = report.get("result") or {}
        print(f"acted: {chosen['kind']} -> {'ok' if result.get('ok') else 'failed'}: {result.get('detail')}")
    else:
        print("nothing to do")
    print(report["report_line"])


def _print_status(summary: dict[str, Any]) -> None:
    print(summary["report_line"])
    pct = int(summary["hit_rate"] * 100 + 0.5) if summary["tries"] else 0
    print(f"hit rate: {pct}% ({summary['wins']}/{summary['tries']})")
    if summary["per_kind"]:
        print("per kind:")
        for kind, stat in summary["per_kind"].items():
            confidence = int(stat.get("confidence", 0.0) * 100 + 0.5)
            streak_text = f", streak {stat['streak']}" if stat.get("streak") else ""
            print(f"  {kind}: {stat['wins']}/{stat['tries']} wins "
                  f"(rate {stat['rate']:.3f}, confidence {confidence}%{streak_text})")
    else:
        print("per kind: none yet")
    contexts = summary.get("contexts") or {}
    if contexts:
        print("per context:")
        for key, stat in contexts.items():
            confidence = int(stat.get("confidence", 0.0) * 100 + 0.5)
            print(f"  {key}: {stat['wins']}/{stat['tries']} wins "
                  f"(rate {stat['rate']:.3f}, confidence {confidence}%, streak {stat['streak']})")
    blocked = summary.get("blocked") or []
    if blocked:
        print("blocked:")
        for item in blocked:
            until = f" until {item['until']}" if item.get("until") else ""
            print(f"  {item['kind']} ({item['context']}): {item['failures']} failures "
                  f"since {item['since']}{until}")
    else:
        print("blocked: none")
    last = summary.get("last")
    if last:
        print(f"last: {last['ts']} {last['kind']} ({last['context']}) "
              f"{'ok' if last['ok'] else 'failed'} — {last['detail']}")
    else:
        print("last: none")
    cycle = summary.get("last_cycle")
    if cycle:
        print(f"last cycle: {cycle['ts']} checks {cycle['checks_ok']}/{cycle['checks_total']} · "
              f"tests {cycle['tests_passed']}/{cycle['tests_total']} · "
              f"chosen {cycle['chosen'] or 'none'} ({cycle['result']})")
    print(f"memory: {summary['memory_file']}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m crkwraith.agent",
                                     description="Repo agent: observe, decide, act, learn.")
    sub = parser.add_subparsers(dest="command", required=True)
    run_p = sub.add_parser("run", help="one cycle: observe, decide, act, learn")
    run_p.add_argument("--dry-run", action="store_true", help="observe and decide only, no writes")
    run_p.add_argument("--json", action="store_true", help="print the full cycle report as JSON")
    run_p.add_argument("--tests", action="store_true", help="run the full pytest suite in observe")
    run_p.add_argument("--skip-tests", action="store_true", help="skip pytest in observe for a faster cycle")
    run_p.add_argument("--skip-ci", action="store_true", help="do not ask gh for the last CI run")
    run_p.add_argument("--root", default=None, help="run against another checkout")
    status_p = sub.add_parser("status", help="hit rate, per-kind stats, blocked list, last result")
    status_p.add_argument("--json", action="store_true", help="print the summary as JSON")
    status_p.add_argument("--root", default=None, help="read memory from another checkout")
    reset_p = sub.add_parser("reset-memory", help="archive memory and start fresh")
    reset_p.add_argument("--json", action="store_true", help="print the result as JSON")
    reset_p.add_argument("--root", default=None, help="reset memory in another checkout")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "run":
        options = {"dry_run": bool(args.dry_run), "run_tests": bool(args.tests),
                   "skip_tests": bool(args.skip_tests), "skip_ci": bool(args.skip_ci)}
        report = run_cycle(options, root=args.root)
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            _print_run(report)
        return 0
    if args.command == "status":
        summary = status(root=args.root)
        if args.json:
            print(json.dumps(summary, indent=2))
        else:
            _print_status(summary)
        return 0
    if args.command == "reset-memory":
        result = reset_memory(root=args.root)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            if result["archived"]:
                print(f"memory archived to {result['archived']}")
            print(f"fresh memory saved in {result['memory_file']}")
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
