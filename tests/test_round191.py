"""crk-wraith 1.91.0: game reset daily checklist, log search, daily goal webhook.

- The daily checklist follows the Cookie Run: Kingdom reset (00:00 KST /
  15:00 UTC): the saved day is the KST date, the all-done line shows the
  next reset in local time, and the list adds friend gifts (nine items).
- The Log card has a search box that works with the level filter and shows
  a clear empty state when nothing matches.
- Webhooks get an opt-in `daily_goal` event: one ping per day when today's
  tap goal is reached, remembered in reports/goal_day.json, plus a toast.
"""

from __future__ import annotations

from pathlib import Path

from crkwraith import __version__
from crkwraith.changelog import BUNDLED
from crkwraith.config import DEFAULT_WEBHOOK_EVENTS, WEBHOOK_EVENTS, Config, clean_webhook_events
from crkwraith.state import AppState
from crkwraith.webhook import WebhookNotifier, webhook_payload

ROOT = Path(__file__).resolve().parent.parent


def _js() -> str:
    return (ROOT / "web" / "app.js").read_text(encoding="utf-8")


def _html() -> str:
    return (ROOT / "web" / "index.html").read_text(encoding="utf-8")


def _css() -> str:
    return (ROOT / "web" / "style.css").read_text(encoding="utf-8")


def _ui() -> str:
    return (ROOT / "tools" / "ui_check.py").read_text(encoding="utf-8")


def _today(date: str, taps: int, goal: int) -> dict:
    pct = min(100, round(taps * 100 / goal)) if goal > 0 else 0
    return {"date": date, "runs": 1, "taps": taps, "failures": 0, "tap_goal": goal, "goal_pct": pct}


def test_daily_reset_helpers_follow_the_game_reset():
    js = _js()
    for hook in (
        "const CRK_RESET_UTC_HOUR = 15;",
        "function dailyResetAt(nowMs)",
        "function dailyResetText(nowMs)",
        "function dailyDay(nowMs)",
        "Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate(), CRK_RESET_UTC_HOUR, 0, 0, 0)",
        "return reset > now ? reset : reset + 86400000;",
        "const d = new Date(now + 9 * 3600000);",
        "return `${d.getUTCFullYear()}-${p(d.getUTCMonth() + 1)}-${p(d.getUTCDate())}`;",
        "if (left <= 0) return `all done today · next reset at ${dailyResetText()}`;",
        "line.title = 'Cookie Run: Kingdom resets at 00:00 KST (15:00 UTC)';",
    ):
        assert hook in js, hook
    start = js.index("const DAILY_KEY")
    end = js.index("if ($('#dailyList'))")
    body = js[start:end]
    assert "getFullYear()" not in body and "getMonth()" not in body and "getDate()" not in body, \
        "the checklist day must not use the PC local date"
    assert "next reset at midnight" not in js


def test_daily_checklist_has_sixteen_items_with_friend_gifts():
    js = _js()
    start = js.index("const DAILY_ITEMS = [")
    end = js.index("];", start)
    block = js[start:end]
    items = [line.strip() for line in block.splitlines() if line.strip().startswith("['")]
    assert len(items) == 18, items
    assert "['gifts', 'friend gifts']," in block
    assert "['wafflephone', 'wafflephone daily gifts']," in block
    assert "['workshop', 'gift workshop crafts']," in block
    order = [item.split("'")[1] for item in items]
    assert order == ["login", "energy", "quests", "pass", "shop", "gifts", "wafflephone", "workshop", "guild", "arena",
                     "battle", "alliance", "event", "fountain", "balloon", "bounties", "super", "wishes"]
    assert 'id="dailyPill">0/18<' in _html()
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "eighteen Cookie Run: Kingdom dailies" in readme and "friend gifts" in readme


def test_log_search_hooks():
    html = _html()
    assert 'id="logSearch"' in html and 'type="search"' in html
    assert 'placeholder="search log"' in html and 'aria-label="Search log"' in html
    assert html.index('id="logSearch"') < html.index('id="log"')
    js = _js()
    for hook in (
        "let logQuery = '';",
        "function applyLogSearch()",
        "const q = logQuery.trim().toLowerCase();",
        "const kindOk = filter === 'all' || line.classList.contains(filter);",
        "const textOk = !q || line.textContent.toLowerCase().includes(q);",
        "line.classList.toggle('no-match', hide);",
        "box.classList.toggle('no-match', !!q && shown === 0);",
        "logSearch.addEventListener('input', () => {",
        "logQuery = logSearch.value || '';",
        "applyLogSearch();",
    ):
        assert hook in js, hook
    append = js[js.index("function appendLog(events)"):js.index("const LOG_FILTERS")]
    assert "applyLogSearch();" in append, "new log lines must respect the search"
    filt = js[js.index("function applyLogFilter(filter)"):js.index("$('#logFilters').addEventListener")]
    assert "applyLogSearch();" in filt, "changing the level filter must re-run the search"


def test_log_search_css_layer():
    css = _css()
    layer = css[css.index("1.91.0: log search"):]
    for hook in (
        ".log-filters #logSearch { flex: 1 1 160px; min-width: 120px; max-width: 260px; margin-left: auto; }",
        ".log-line.no-match { display: none; }",
        '.log.no-match::after { content: "no log lines match"; display: block; color: var(--dim);',
        "@media (max-width: 560px) {",
        ".log-filters #logSearch { flex: 1 1 100%; max-width: none; margin-left: 0; }",
    ):
        assert hook in layer, hook
    low = layer.lower()
    for bad in ("gradient(", "box-shadow", "text-shadow"):
        assert bad not in low, bad


def test_webhook_daily_goal_event_config():
    assert WEBHOOK_EVENTS == ("started", "stopped", "failure_limit", "auto_restart", "daily_goal")
    assert DEFAULT_WEBHOOK_EVENTS == ("stopped", "failure_limit", "auto_restart")
    assert clean_webhook_events(["daily_goal"]) == ["daily_goal"]
    assert clean_webhook_events(["daily_goal", "started", "stopped"]) == ["started", "stopped", "daily_goal"]
    assert Config().normalised().webhook_events == ["stopped", "failure_limit", "auto_restart"]
    cfg = Config(webhook_events=["daily_goal", "stopped"]).normalised()
    assert cfg.webhook_events == ["stopped", "daily_goal"]
    assert Config.from_json({"webhook_events": ["daily_goal"], "actions": []}).webhook_events == ["daily_goal"]
    assert cfg.to_json()["webhook_events"] == ["stopped", "daily_goal"]


def test_webhook_daily_goal_payload_and_notify():
    body = webhook_payload("daily_goal", "daily tap goal reached (10/10 taps)", 10, 0.0, False)
    assert body["content"] == "crk-wraith · daily_goal — daily tap goal reached (10/10 taps)"
    assert body["event"] == "daily_goal" and body["taps"] == 10 and body["runtime_s"] == 0.0
    assert body["dry"] is False
    sent: list[tuple[str, dict]] = []
    notifier = WebhookNotifier(poster=lambda url, payload: (sent.append((url, payload)), (True, "HTTP 200"))[1])
    assert notifier.notify("http://127.0.0.1:9/hook", ["daily_goal"], "daily_goal",
                           "daily tap goal reached (10/10 taps)", 10, 0.0, False, background=False) is True
    assert len(sent) == 1 and sent[0][1]["event"] == "daily_goal"
    assert notifier.notify("http://127.0.0.1:9/hook", ["stopped"], "daily_goal",
                           "daily tap goal reached (10/10 taps)", 10, 0.0, False, background=False) is False
    assert len(sent) == 1, "daily_goal must stay opt-in"


def test_state_sends_daily_goal_once_per_day(tmp_path):
    state = AppState(tmp_path, demo=True)
    calls: list[tuple] = []

    def fake_notify(url, events, event, reason="", taps=0, runtime_s=0.0, dry=False, background=True):
        calls.append((url, list(events), event, reason, taps, runtime_s, dry))
        return True

    state.webhook.notify = fake_notify
    cfg = state.config_json()
    cfg["webhook_url"] = "http://127.0.0.1:9/hook"
    cfg["webhook_events"] = ["daily_goal"]
    state.set_config(cfg)
    state._today_summary = lambda now=None: _today("2026-12-22", 10, 10)
    state.snapshot()
    state.snapshot()
    assert len(calls) == 1, "one daily_goal webhook per day"
    url, events, event, reason, taps, runtime_s, dry = calls[0]
    assert url == "http://127.0.0.1:9/hook" and events == ["daily_goal"]
    assert event == "daily_goal" and reason == "daily tap goal reached (10/10 taps)"
    assert taps == 10 and runtime_s == 0.0 and dry is False
    saved = tmp_path / "reports" / "goal_day.json"
    assert saved.is_file() and "2026-12-22" in saved.read_text(encoding="utf-8")

    # a restart on the same day does not send it again
    again = AppState(tmp_path, demo=True)
    calls2: list[tuple] = []
    again.webhook.notify = lambda *args, **kwargs: (calls2.append(args), True)[1]
    again._today_summary = lambda now=None: _today("2026-12-22", 12, 10)
    again.snapshot()
    assert calls2 == []

    # a new day sends once more
    again._today_summary = lambda now=None: _today("2026-12-23", 10, 10)
    again.snapshot()
    again.snapshot()
    assert len(calls2) == 1 and calls2[0][2] == "daily_goal"


def test_state_daily_goal_waits_for_goal_and_subscription(tmp_path):
    state = AppState(tmp_path, demo=True)
    calls: list[tuple] = []
    state.webhook.notify = lambda *args, **kwargs: (calls.append(args), False)[1]
    cfg = state.config_json()
    cfg["webhook_url"] = "http://127.0.0.1:9/hook"
    cfg["webhook_events"] = ["daily_goal"]
    state.set_config(cfg)

    state._today_summary = lambda now=None: _today("2026-12-22", 4, 10)
    state.snapshot()
    state._today_summary = lambda now=None: _today("2026-12-22", 4, 0)
    state.snapshot()
    assert calls == [], "no webhook before the goal is reached or when the goal is off"

    state._today_summary = lambda now=None: _today("2026-12-22", 10, 10)
    state.snapshot()
    assert len(calls) == 1, "the event is attempted when the goal is reached"
    assert not (tmp_path / "reports" / "goal_day.json").exists(), "a skipped send must not mark the day"

    state.webhook.notify = lambda *args, **kwargs: (calls.append(args), True)[1]
    state.snapshot()
    state.snapshot()
    assert len(calls) == 2, "once subscribed, the same day sends once"
    assert (tmp_path / "reports" / "goal_day.json").is_file()


def test_today_summary_keys_unchanged(tmp_path):
    state = AppState(tmp_path, demo=True)
    assert set(state._today_summary()) == {"date", "runs", "taps", "failures", "tap_goal", "goal_pct"}


def test_daily_goal_ui_hooks():
    html = _html()
    assert 'id="cfgWebhookDailyGoal"' in html
    assert '<span class="label">daily goal</span>' in html
    js = _js()
    for hook in (
        "$('#cfgWebhookDailyGoal').checked = hookEvents.includes('daily_goal');",
        "if ($('#cfgWebhookDailyGoal').checked) list.push('daily_goal');",
        "'#cfgWebhookFailureLimit', '#cfgWebhookAutoRestart', '#cfgWebhookDailyGoal'",
        "toast('daily tap goal reached', 'ok')",
        "if (state.goalPct !== undefined && state.goalPct < 100 && pct >= 100)",
        "if (state.goalDay !== day) {",
        "goalDay: '',",
        "goalPct: undefined,",
    ):
        assert hook in js, hook
    ui = _ui()
    for hook in (
        "started and daily goal stay opt-in",
        'label:has(#cfgWebhookDailyGoal)',
        '["started", "stopped", "failure_limit", "daily_goal"]',
    ):
        assert hook in ui, hook


def test_ui_check_covers_round_191():
    ui = _ui()
    for hook in (
        "the checklist is saved in localStorage with the game day (00:00 KST)",
        "all eighteen ticked says all done today with the local reset time",
        "the daily line explains the game reset time",
        "log search keeps only lines with the word",
        "log search hides every line when nothing matches",
        "clearing the log search shows every line again",
    ):
        assert hook in ui, hook
    script = (ROOT / "tools" / "render_dashboard.py").read_text(encoding="utf-8")
    assert 'daily-{tag}.png' in script and "daily_card.screenshot" in script


def test_research_note_exists():
    note = ROOT / "docs" / "research" / "round-1.91.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for source in ("gamertagmythras.com", "gamingtoolshub.com", "reddit.com", "github.com/Thiti-Dev/ckdom-bot"):
        assert source in text, source


def test_version_and_docs_for_1_91_0():
    assert __version__ == "1.108.0"
    assert 'version = "1.108.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.91.0" in changelog and "Log search" in changelog and "Daily checklist reset time" in changelog
    assert BUNDLED[0]["version"] == "1.108.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.108.0", "1.107.0", "1.106.0", "1.105.0"]
    assert len(BUNDLED) == 12
    assert any(e["version"] == "1.77.0" for e in BUNDLED) and any(e["version"] == "1.74.0" for e in BUNDLED)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "CRK-Wraith-Setup-1.108.0.exe" in readme
    assert "What 1.91.0 changes" in readme
    assert "docs/research/round-1.91.0.md" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "1.91.0" in agents
