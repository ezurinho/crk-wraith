/* CRK Wraith dashboard — vanilla JS, no build step. */
(() => {
  'use strict';

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

  const VIEWS = {
    control: ['Control', 'Live screen, template capture and the engine.'],
    actions: ['Actions', 'What the engine looks for, in priority order.'],
    templates: ['Templates', 'PNG crops the matcher looks for.'],
    speed: ['Speed', 'GameGuardian speed hack for farm runs.'],
  };

  const state = {
    snapshot: null,
    draft: null,
    dirty: false,
    view: 'control',
    logCursor: 0,
    streamOn: false,
    streamPaused: false,     // window is hidden: preview sleep, polls off
    cropMode: false,
    crop: null,
    cropSource: null,
    drag: null,
    roiDraw: null,           // action being edited while ROI box-drawing is armed
    pickDraw: null,          // tap point picker target (action tap or recovery tap)
    tapMode: false,          // click the live screen to tap the device
    swipeMode: false,        // drag on the live screen to swipe the device
    cropFromFrame: false,    // crop box is drawn on the saved stop frame
    tapMark: null,           // last manual tap drawn on the preview canvas
    swipeMark: null,         // last manual swipe drawn on the preview canvas
    swipeDrag: null,         // drag in progress while swipe mode is on
    macroRecording: false,   // record manual taps and swipes into macroSteps
    macroSteps: [],          // recorded steps waiting to be saved
    macroLastAt: 0,          // time of the last recorded step (for delay_ms)
    macroKey: '',            // saved macro list key (rebuild the select only when it changes)
    macroInfo: null,         // last macro status from /api/state
    actionsKey: '',
    probe: null,
    probeBusy: false,
    resetBusy: false,
    pauseBusy: false,
    finishBusy: false,
    routineBusy: false,
    routineAllBusy: false,
    routineKey: '',
    scheduleBusy: false,
    tplCheckBusy: false,
    update: null,
    updateBusy: false,
    goalDay: '',
    goalPct: undefined,
  };

  const stream = $('#stream');
  const cropCanvas = $('#crop');
  const cropCtx = cropCanvas.getContext('2d');
  const RUN_TAGS = ['farm', 'arena', 'event', 'test', 'issue'];

  /* ── helpers ─────────────────────────────────────────────────── */
  function esc(value) {
    return String(value ?? '')
      .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
      .replaceAll('"', '&quot;').replaceAll("'", '&#39;');
  }

  let toastSeq = 0;

  function toast(text, kind = '') {
    const box = document.createElement('div');
    box.className = `toast ${kind}`;
    box.dataset.seq = String(++toastSeq);   // lets tests wait for a specific toast
    box.textContent = text;
    $('#toasts').appendChild(box);
    setTimeout(() => {
      box.classList.add('out');
      setTimeout(() => box.remove(), 200);
    }, 2600);
  }

  async function api(path, options = {}) {
    const init = { ...options };
    if (init.body && typeof init.body !== 'string') {
      init.body = JSON.stringify(init.body);
      init.headers = { 'Content-Type': 'application/json', ...(init.headers || {}) };
    }
    const res = await fetch(path, init);
    let data = null;
    const type = res.headers.get('content-type') || '';
    if (type.includes('application/json')) data = await res.json();
    if (!res.ok) {
      const detail = data && (data.detail || data.message) ? (data.detail || data.message) : `HTTP ${res.status}`;
      throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
    }
    return data;
  }

  /* ── navigation ──────────────────────────────────────────────── */
  function setView(name) {
    state.view = name;
    $$('.nav-btn').forEach((btn) => {
      const on = btn.dataset.view === name;
      btn.classList.toggle('active', on);
      if (on) btn.setAttribute('aria-current', 'page');
      else btn.removeAttribute('aria-current');
    });
    $$('.view').forEach((section) => section.classList.toggle('active', section.id === `view-${name}`));
    const [title, sub] = VIEWS[name];
    $('#viewTitle').textContent = title;
    $('#viewSub').textContent = sub;
  }

  $('#nav').addEventListener('click', (event) => {
    const btn = event.target.closest('.nav-btn');
    if (btn) setView(btn.dataset.view);
  });

  /* ── simple / advanced mode ──────────────────────────────────── */
  // 1.67.0: Simple is the default and shows only the essentials (live screen,
  // device, engine, Routine). Advanced adds the other views and the Probe, Log
  // and Doctor cards. The choice is remembered in localStorage.
  const MODE_KEY = 'crk-mode';
  function applyMode(mode, animate) {
    const next = mode === 'advanced' ? 'advanced' : 'simple';
    state.mode = next;
    document.documentElement.dataset.mode = next;
    const btn = $('#btnMode');
    if (btn) {
      btn.textContent = next;
      btn.setAttribute('aria-pressed', next === 'advanced' ? 'true' : 'false');
      btn.title = next === 'simple'
        ? 'simple shows the essentials; click for every control and stat'
        : 'advanced shows every control and stat; click for the essentials';
    }
    try { localStorage.setItem(MODE_KEY, next); } catch (err) { /* storage blocked */ }
    if (next === 'simple' && state.view !== 'control') setView('control');
    if (animate) {
      const views = $('.views');
      if (views) {
        views.classList.remove('mode-swap');
        void views.offsetWidth;
        views.classList.add('mode-swap');
      }
    }
  }
  function initMode() {
    let saved = 'simple';
    try { saved = localStorage.getItem(MODE_KEY) || 'simple'; } catch (err) { saved = 'simple'; }
    applyMode(saved, false);
  }
  $('#btnMode').addEventListener('click', () => applyMode(state.mode === 'advanced' ? 'simple' : 'advanced', true));
  if ($('#btnMoreMode')) $('#btnMoreMode').addEventListener('click', () => applyMode('advanced', true));

  /* ── snapshot rendering ──────────────────────────────────────── */
  function setNum(sel, value) {
    const el = $(sel);
    if (!el) return;
    const next = String(value);
    if (el.textContent === next) return;
    el.textContent = next;
    el.classList.remove('bump');
    void el.offsetWidth;
    el.classList.add('bump');
  }

  function setTransport(eng, dev) {
    const bar = $('#transport');
    if (!bar) return;
    const running = !!(eng && eng.running);
    const paused = !!(eng && eng.paused);
    const dry = !!(eng && eng.dry);
    const starting = running && !paused && Number(eng.starting_in || 0) > 0;
    const stateName = !dev.connected ? 'offline' : paused ? 'paused' : running ? (dry ? 'dry' : 'running') : 'idle';
    bar.dataset.state = stateName;
    bar.classList.toggle('running', running && !paused && !dry);
    bar.classList.toggle('paused', paused);
    bar.classList.toggle('dry', running && dry && !paused);
    const note = $('#transportNote');
    if (note) {
      let text;
      if (!dev.connected) text = 'no device — connect MuMu to start';
      else if (paused) text = 'paused — press resume to keep going';
      else if (starting) text = `starting in ${Number(eng.starting_in)} s — bring the game to the front`;
      else if (running && eng.finishing) text = 'finishing after this run — it stops on its own';
      else if (running && dry) text = 'dry run — matching and logging, no taps';
      else if (running) text = eng.last_action ? `running — last match ${eng.last_action} at ${Number(eng.last_score || 0).toFixed(2)}` : 'running — waiting for a match';
      else if (eng && eng.stop_reason) text = `stopped — ${eng.stop_reason}`;
      else if (eng && eng.ended_at) text = 'stopped by hand — press start engine to go again';
      else text = 'ready — press start engine';
      note.textContent = text;
    }
    const last = $('#transportLast');
    if (last) last.textContent = eng && eng.last_action ? `${eng.last_action} · ${Number(eng.last_score || 0).toFixed(2)}` : '—';
    const fps = $('#transportFps');
    if (fps) fps.textContent = eng && eng.fps ? Number(eng.fps).toFixed(1) : '0';
    const navDot = $('#navEngineDot');
    if (navDot) navDot.className = `nav-badge${running ? (paused ? ' paused' : ' on') : ''}`;
    const now = $('#engineNow');
    if (now) {
      let line;
      if (!eng) line = 'idle — waiting for a start';
      else if (paused) line = `paused — ${eng.paused_manual ? 'you pressed pause' : 'the game lost focus'}`;
      else if (running && Number(eng.starting_in || 0) > 0) line = `starting in ${Number(eng.starting_in)} s — the first tick is on its way`;
      else if (running && eng.finishing) line = 'finishing after this run — it stops on its own';
      else if (running) line = eng.dry ? 'dry run — matching only, no taps' : (eng.last_action ? `running — last match ${eng.last_action} at ${Number(eng.last_score || 0).toFixed(2)}` : 'running — waiting for a match');
      else if (eng.stop_reason) line = `stopped — ${eng.stop_reason}`;
      else if (eng.ended_at) line = 'stopped by hand';
      else line = 'idle — waiting for a start';
      now.textContent = line;
      now.dataset.state = !eng ? 'idle' : paused ? 'paused' : running ? (eng.dry ? 'dry' : 'running') : eng.stop_reason ? 'stopped' : 'idle';
    }
  }

  function renderSnapshot() {
    const snap = state.snapshot;
    if (!snap) return;
    const dev = snap.device;
    const eng = snap.engine;

    // sidebar + device card
    const dot = $('#deviceStatus .dot');
    dot.className = `dot ${eng && eng.paused ? 'warn' : eng && eng.running ? 'run' : dev.connected ? 'ok' : 'off'}`;
    $('#deviceStatusText').textContent = dev.connected
      ? `${dev.demo ? 'demo screen' : dev.serial} · ${dev.width}×${dev.height}`
      : 'no device';
    const devPill = $('#devicePill');
    devPill.textContent = dev.connected ? (dev.demo ? 'demo' : 'online') : 'offline';
    devPill.className = `pill ${dev.connected ? 'ok' : ''}`;
    $('#devAdb').textContent = dev.adb || '—';
    $('#devSerial').textContent = dev.connected ? dev.serial : '—';
    $('#devSize').textContent = dev.connected ? `${dev.width}×${dev.height}` : '—';
    $('#devGame').textContent = dev.connected ? (dev.game_version || '—') : '—';
    $('#devPower').textContent = dev.connected ? (dev.screen_awake === true ? 'on' : dev.screen_awake === false ? 'off' : '—') : '—';
    const gameHint = $('#devGameHint');
    if (gameHint) {
      const updated = !!(dev.connected && dev.game_updated);
      gameHint.hidden = !updated;
      gameHint.textContent = updated ? `game updated to ${dev.game_version || 'a new version'} — check your templates` : '';
    }
    if ($('#devStayOn') && document.activeElement !== $('#devStayOn')) $('#devStayOn').checked = dev.stay_on === true;
    const lastError = String(dev.last_error || '').trim();
    $('#devErrorRow').hidden = !lastError;
    $('#devError').textContent = lastError || '—';
    if (document.activeElement !== $('#portInput') && (dev.port || dev.last_port) && !dev.demo) {
      $('#portInput').placeholder = `ADB port · ${dev.port || dev.last_port}`;
    }

    // engine
    const pill = $('#enginePill');
    if (!eng) {
      pill.textContent = 'idle';
      pill.className = 'pill';
      setNum('#stTicks', '0');
      setNum('#stTaps', '0');
      setNum('#stIdle', '0');
      setNum('#stFps', '0');
      $('#stLast').textContent = '—';
      $('#stTarget').textContent = '—';
      $('#stMissing').textContent = '—';
      $('#stFailures').textContent = '0';
      const recEl = $('#stRecoveries');
      if (recEl) recEl.textContent = '—';
      $('#stError').hidden = true;
      $('#stError').textContent = '';
      setStopReason('');
    } else {
      if (eng.paused) {
        pill.textContent = eng.paused_manual ? 'paused (manual)' : 'paused (focus)';
        pill.className = 'pill warn';
      } else if (eng.running && Number(eng.starting_in || 0) > 0) {
        pill.textContent = `starting ${Number(eng.starting_in)}s`;
        pill.className = 'pill run';
      } else if (eng.running && eng.finishing) {
        pill.textContent = 'finishing';
        pill.className = 'pill warn';
      } else if (eng.running) {
        pill.textContent = eng.dry ? 'dry run' : 'running';
        pill.className = 'pill run';
      } else {
        pill.textContent = 'idle';
        pill.className = 'pill';
      }
      setNum('#stTicks', eng.ticks);
      setNum('#stTaps', eng.taps);
      setNum('#stIdle', eng.idle);
      setNum('#stFps', eng.fps ? eng.fps.toFixed(1) : '0');
      $('#stLast').textContent = eng.last_action
        ? `${eng.last_action} · ${eng.last_score.toFixed(2)}`
        : '—';
      $('#stTarget').textContent = eng.last_target ? `${eng.last_target[0]}, ${eng.last_target[1]}` : '—';
      $('#stMissing').textContent = eng.missing.length ? eng.missing.join(', ') : 'none';
      const counts = eng.action_counts || {};
      const fireText = Object.entries(counts)
        .sort((a, b) => b[1] - a[1])
        .map(([name, n]) => `${name} ×${n}`)
        .join(' · ');
      $('#stFires').textContent = fireText || '—';
      $('#stFailures').textContent = eng.failures
        ? `${eng.failures}${eng.reconnects ? ` · ${eng.reconnects} reconnected` : ''}`
        : (eng.reconnects ? `${eng.reconnects} reconnected` : '0');
      const recEl = $('#stRecoveries');
      if (recEl) {
        const recN = Number(eng.recoveries) || 0;
        const recLog = Array.isArray(eng.recovery_log) ? eng.recovery_log : [];
        const lastRec = recLog[recLog.length - 1];
        recEl.textContent = recN
          ? `${recN}${lastRec ? ` · last (${lastRec.x}, ${lastRec.y}) · ${lastRec.resolved ? 'worked' : 'no change'}` : ''}`
          : 'none';
      }
      const errText = eng.running && eng.last_error ? eng.last_error : '';
      const errEl = $('#stError');
      errEl.hidden = !errText;
      errEl.textContent = errText;
      setStopReason(eng.stop_reason);
    }
    setTransport(eng, dev);
    renderRoutine(eng, dev);
    refreshTemplateHealth(snap);
    renderToday(snap.today);
    paintEvent(snap.event);
    renderSchedule(snap);
    if (typeof paintFullAuto === 'function' && fullAutoInfo) paintFullAuto(fullAutoInfo);
    renderStopFrames(snap.stop_frames);
    renderMacros(snap);
    const navActions = $('#navActionCount');
    if (navActions) navActions.textContent = String(((snap.config || {}).actions || []).length);
    const navTpls = $('#navTplCount');
    if (navTpls) navTpls.textContent = String((snap.templates || []).length);
    $('#btnStart').disabled = !!(eng && eng.running) || !dev.connected;
    $('#btnStop').disabled = !(eng && eng.running);
    // pause only applies to a live engine; the label flips to Resume while held
    $('#btnPause').disabled = !(eng && eng.running) || state.pauseBusy;
    $('#btnPause').textContent = eng && eng.paused_manual ? 'Resume' : 'Pause';
    // finish lets the current run end on its own, then stays stopped instead of auto-restarting
    const finBtn = $('#btnFinish');
    if (finBtn) {
      finBtn.disabled = !(eng && eng.running) || state.finishBusy;
      finBtn.textContent = eng && eng.finishing ? 'Cancel finish' : 'Finish';
      finBtn.classList.toggle('fin', !!(eng && eng.running && eng.finishing));
      finBtn.title = eng && eng.finishing
        ? 'auto-restart stays on when this run ends'
        : 'let this run end on its own, then stop';
      finBtn.setAttribute('aria-pressed', eng && eng.running && eng.finishing ? 'true' : 'false');
    }
    // reset works whenever a device exists — the engine may be idle or running
    $('#btnResetStats').disabled = !dev.connected || state.resetBusy;
    // Keep the user's dry toggle when the engine is idle; only mirror it while running.
    if (eng && eng.running) $('#dryToggle').checked = !!eng.dry;

    // preview
    const previewBox = $('#preview');
    const liveBadge = $('#previewLive');
    if (dev.connected) {
      $('#previewEmpty').hidden = true;
      if (previewBox) previewBox.classList.add('has-stream');
      if (liveBadge) liveBadge.hidden = false;
      if (!state.streamOn && !state.streamPaused && !document.hidden) {
        stream.src = `/api/stream?t=${Date.now()}`;
        state.streamOn = true;
      }
      $('#previewMeta').textContent = `${dev.width}×${dev.height} · MJPEG live · ${dev.demo ? 'demo feed' : dev.serial}`;
    } else {
      $('#previewEmpty').hidden = false;
      if (previewBox) previewBox.classList.remove('has-stream');
      if (liveBadge) liveBadge.hidden = true;
      if (state.streamOn) {
        stream.removeAttribute('src');
        state.streamOn = false;
      }
      $('#previewMeta').textContent = 'no signal';
    }
    $('#btnCapture').disabled = !dev.connected;
    ['#btnTapMode', '#btnSwipeMode', '#btnRecoverTapPick', '#btnRecoverTapsPick'].forEach((sel) => {
      const el = $(sel);
      if (el) el.disabled = !dev.connected;
    });

    // probe (manual only — never polled)
    $('#btnProbe').disabled = !dev.connected || state.probeBusy;
    $('#btnCheckTpl').disabled = !dev.connected || state.tplCheckBusy;
    if (!dev.connected && state.probe) resetProbe();

    // config draft (first load or after an external change when clean)
    const key = JSON.stringify(snap.config);
    // a roi draw or point pick holds a reference to a draft action; never swap the draft under it
    if (!state.draft || (!state.dirty && !state.roiDraw && !state.pickDraw && state.actionsKey !== key)) {
      state.draft = structuredClone(snap.config);
      state.actionsKey = key;
      resetProbe();               // scores belong to the old config
      renderDraft();
    }

    // profiles (server lists them sorted; rebuilt only when the list changes)
    renderProfiles(snap.profiles);
    if (!presetsLoaded) loadPresets();

    // templates
    renderTemplates(snap.templates);

    // footer + version chip
    $('#verLine').textContent = `CRK Wraith v${snap.version}${dev.demo ? ' · demo' : ''}`;
    $('#verChip').textContent = `v${snap.version}`;
    $('#captureState').textContent = cropStateText();
  }

  // 1.97.0: a hidden window (tray or minimized) sleeps: close the preview stream and stop the polls
  function sleepPreview() {
    state.streamPaused = true;
    if (state.streamOn) {
      stream.removeAttribute('src');
      state.streamOn = false;
    }
  }

  function wakePreview() {
    state.streamPaused = false;
    pollState();
    pollEvents();
    refreshAgent();
  }

  async function pollState() {
    try {
      state.snapshot = await api('/api/state');
      pollFails = 0;
      setServerDown(false);
      renderSnapshot();
      paintStartCard(state.snapshot);
      syncUpdater();
    } catch (err) {
      // dashboard stays up; after two misses say so instead of freezing silently
      pollFails += 1;
      if (pollFails >= 2) setServerDown(true);
    }
  }

  let pollFails = 0;

  function setServerDown(down) {
    document.body.classList.toggle('server-down', down);
    if (down) $('#verLine').textContent = 'server unreachable — retrying…';
  }

  /* ── 1.114.0: repo agent line in the sidebar footer ── */
  async function refreshAgent() {
    const line = $('#agentLine');
    const text = $('#agentText');
    if (!line || !text) return;
    try {
      const info = await api('/api/agent');
      text.textContent = info.report_line || 'agent: nothing to do · hit rate 0% (0/0) · 0 blocked';
      line.dataset.blocked = String((info.blocked || []).length);
      const last = info.last;
      line.dataset.state = last ? (last.ok ? 'ok' : 'fail') : 'idle';
      const memory = info.memory_file || '.agent/memory.json';
      line.title = last
        ? `Repo agent: last ${last.kind} (${last.context}) — ${last.detail || (last.ok ? 'worked' : 'failed')} · memory ${memory}`
        : `Repo agent: no saved runs yet — run python -m crkwraith.agent run · memory ${memory}`;
    } catch (_) {
      // keep the last painted line when the server is restarting
    }
  }

  function setStopReason(reason) {
    const el = $('#stReason');
    const text = String(reason || '').trim();
    el.hidden = !text;
    el.textContent = text ? `stopped — ${text}` : '';
  }

  /* ── routine card: step timeline, per-step timing, stop reason, run history ── */
  function clockText(epoch) {
    const date = new Date((Number(epoch) || 0) * 1000);
    const pad = (n) => String(n).padStart(2, '0');
    return `${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`;
  }

  function stepChipHtml(step) {
    const recovery = step.action === 'stuck-recovery';
    const gap = Number(step.gap_ms) || 0;
    const timing = gap > 0 ? `+${gap} ms` : 'start';
    const detail = `score ${Number(step.score || 0).toFixed(2)} · ${step.taps} tap(s) at ${clockText(step.at)}`;
    return `<span class="step-chip${recovery ? ' recovery' : ''}" title="${esc(detail)}">`
      + `<b>${esc(step.action)}</b><i>${esc(timing)}</i></span>`;
  }

  let routineShown = [];
  let selectedRunKey = '';

  function runKey(run) {
    return `${Number(run.started_at) || 0}:${Number(run.ended_at) || 0}`;
  }

  function runRowHtml(run, index) {
    const reason = String(run.stop_reason || '').trim() || 'stopped by hand';
    const seconds = Number(run.duration_s || 0);
    const rec = Number(run.recoveries) || 0;
    const tag = String(run.tag || '').trim();
    const note = String(run.note || '').trim();
    const selected = runKey(run) === selectedRunKey;
    const pinned = isPinned(run);
    const kind = !String(run.stop_reason || '').trim() ? 'clean' : ((Number(run.failures) || 0) > 0 ? 'failed' : 'stopped');
    return `<div class="run-row${selected ? ' selected' : ''}${pinned ? ' pinned' : ''}" role="button" tabindex="0" aria-pressed="${selected}" data-run-index="${index}" title="${esc(clockText(run.started_at))} → ${esc(clockText(run.ended_at))}${note ? ` · ${esc(note)}` : ''} · click for details">`
      + `<span class="run-dot ${kind}" aria-hidden="true"></span>`
      + `<span class="run-time">${esc(clockText(run.ended_at))}</span>`
      + `<span class="run-meta">${seconds.toFixed(1)}s · ${Number(run.taps) || 0} taps · ${Number(run.failures) || 0} fail${rec ? ` · ${rec} rec` : ''}</span>`
      + (tag ? `<span class="run-tag">${esc(tag)}</span>` : '')
      + (note ? '<span class="run-note-mark" title="has a run note">note</span>' : '')
      + `<span class="run-reason">${esc(reason)}</span>`
      + `<button class="run-pin${pinned ? ' on' : ''}" type="button" data-pin="${esc(runKey(run))}" aria-pressed="${pinned}" title="${pinned ? 'unpin this run' : 'pin this run to the top'}">${pinned ? 'unpin' : 'pin'}</button></div>`;
  }

  function breakdownRowsHtml(rows, labelKey, valueFn) {
    const maxShare = Math.max(1, ...rows.map((row) => Number(row.share) || 0));
    return rows.map((row) => {
      const share = Number(row.share) || 0;
      const label = String(row[labelKey] || '');
      const value = valueFn(row);
      return `<div class="timing-row breakdown-row" title="${esc(label)}: ${esc(value)} (${share}%)">`
        + `<span class="timing-name">${esc(label)}</span>`
        + `<span class="timing-bar"><i style="width:${Math.max(5, Math.round((share / maxShare) * 100))}%"></i></span>`
        + `<span class="timing-val">${esc(value)} · ${esc(share)}%</span></div>`;
    }).join('');
  }

  function paintBreakdown(bd, historyLength) {
    const box = $('#historyBreakdown');
    if (!box) return;
    if (!bd || !Number(bd.runs) || !historyLength) {
      box.hidden = true;
      box.innerHTML = '';
      return;
    }
    const reasons = Array.isArray(bd.stop_reasons) ? bd.stop_reasons : [];
    const actions = Array.isArray(bd.actions) ? bd.actions : [];
    const reasonHtml = reasons.length
      ? breakdownRowsHtml(reasons, 'reason', (row) => `${Number(row.count) || 0} run${Number(row.count) === 1 ? '' : 's'}`)
      : '<div class="routine-empty">no stop reasons yet</div>';
    const actionHtml = actions.length
      ? breakdownRowsHtml(actions, 'name', (row) => `${Number(row.fires) || 0} fires`)
      : '<div class="routine-empty">no action counts saved yet</div>';
    box.hidden = false;
    box.innerHTML = `<div class="breakdown-head"><span>run breakdown</span><span class="muted">${Number(bd.runs) || 0} saved runs · ${Number(bd.action_fires_total) || 0} fires</span></div>`
      + `<div class="breakdown-grid"><div class="breakdown-group"><div class="breakdown-title">stop reasons</div>${reasonHtml}</div>`
      + `<div class="breakdown-group"><div class="breakdown-title">action fires</div>${actionHtml}</div></div>`;
  }

  function closeRunDetail() {
    selectedRunKey = '';
    const box = $('#runDetail');
    if (box) {
      box.hidden = true;
      box.innerHTML = '';
    }
    document.querySelectorAll('#runsBody .run-row').forEach((row) => {
      row.classList.remove('selected');
      row.setAttribute('aria-pressed', 'false');
    });
  }

  function paintRunDetail(history) {
    const box = $('#runDetail');
    if (!box) return;
    const run = (history || []).find((item) => runKey(item) === selectedRunKey);
    if (!run) {
      box.hidden = true;
      box.innerHTML = '';
      selectedRunKey = '';
      return;
    }
    const reason = String(run.stop_reason || '').trim() || 'stopped by hand';
    const counts = (run.action_counts && typeof run.action_counts === 'object') ? run.action_counts : {};
    const fires = Object.entries(counts)
      .filter(([, value]) => Number(value) > 0)
      .map(([name, value]) => `${name} ×${Number(value)}`)
      .join(' · ') || 'no action fires';
    const cells = [
      ['started', clockText(run.started_at)],
      ['ended', clockText(run.ended_at)],
      ['duration', `${(Number(run.duration_s) || 0).toFixed(1)}s`],
      ['ticks', String(Math.round(Number(run.ticks) || 0))],
      ['taps', String(Math.round(Number(run.taps) || 0))],
      ['failures', String(Math.round(Number(run.failures) || 0))],
      ['reconnects', String(Math.round(Number(run.reconnects) || 0))],
      ['recoveries', String(Math.round(Number(run.recoveries) || 0))],
      ['actions', fires],
      ['stop reason', reason],
    ];
    const tag = String(run.tag || '').trim();
    const note = String(run.note || '').trim();
    const options = ['<option value="">no tag</option>']
      .concat(RUN_TAGS.map((name) => `<option value="${esc(name)}">${esc(name)}</option>`)).join('');
    box.hidden = false;
    box.innerHTML = `<div class="run-detail-head"><span>run detail</span><span class="run-detail-tools"><button class="btn sm ghost danger" id="btnDeleteRun" title="delete this finished run from the history">delete run</button><button class="btn sm ghost" id="btnCloseRunDetail" title="close the run detail (Esc)">close</button></span></div>`
      + `<div class="run-detail-grid">${cells.map(([label, value]) =>
        `<div class="run-detail-cell"><span>${esc(label)}</span><b>${esc(value)}</b></div>`).join('')}</div>`
      + `<div class="run-journal" id="runJournal">`
      + `<div class="run-journal-head"><span>run journal</span><span class="muted">tag and note saved in runs.jsonl</span></div>`
      + `<div class="run-journal-row">`
      + `<label class="field"><span>tag</span><select class="input sm" id="runTag">${options}</select></label>`
      + `<label class="field run-note-field"><span>note</span><input class="input sm" id="runNote" type="text" maxlength="240" placeholder="what happened in this run?" autocomplete="off" spellcheck="false" value="${esc(note)}"></label>`
      + `<button class="btn sm" id="btnSaveRunNote" title="save this tag and note on the finished run">save note</button>`
      + `</div></div>`;
    const tagSelect = $('#runTag');
    if (tagSelect) tagSelect.value = RUN_TAGS.includes(tag) ? tag : '';
    $('#btnCloseRunDetail').addEventListener('click', closeRunDetail);
    const deleteBtn = $('#btnDeleteRun');
    if (deleteBtn) deleteBtn.addEventListener('click', () => deleteRun(run, deleteBtn));
    const saveBtn = $('#btnSaveRunNote');
    if (saveBtn) saveBtn.addEventListener('click', () => saveRunAnnotation(run, saveBtn));
    const noteInput = $('#runNote');
    if (noteInput) noteInput.addEventListener('keydown', (ev) => {
      if (ev.key === 'Enter' && saveBtn) {
        ev.preventDefault();
        saveRunAnnotation(run, saveBtn);
      }
    });
  }

  async function deleteRun(run, btn) {
    if (!btn || btn.dataset.busy) return;
    btn.dataset.busy = '1';
    btn.disabled = true;
    try {
      await api('/api/history/delete', {
        method: 'POST',
        body: { started_at: Number(run.started_at), ended_at: Number(run.ended_at) },
      });
      setPinned(runKey(run), false);
      closeRunDetail();
      toast('run deleted', 'ok');
      await pollState();
    } catch (err) {
      toast(`delete run failed: ${err.message}`, 'err');
      delete btn.dataset.busy;
      btn.disabled = false;
    }
  }

  async function saveRunAnnotation(run, btn) {
    if (!btn || btn.dataset.busy) return;
    btn.dataset.busy = '1';
    btn.disabled = true;
    const tag = String(($('#runTag') && $('#runTag').value) || '');
    const note = String(($('#runNote') && $('#runNote').value) || '').trim();
    try {
      const res = await api('/api/history/annotate', {
        method: 'POST',
        body: { started_at: Number(run.started_at), ended_at: Number(run.ended_at), tag, note },
      });
      const saved = (res && res.run) || {};
      if (saved.tag || saved.note) toast(`run journal saved${saved.tag ? ` · ${saved.tag}` : ''}`, 'ok');
      else toast('run journal cleared', 'ok');
      await pollState();
    } catch (err) {
      toast(`run journal failed: ${err.message}`, 'err');
      delete btn.dataset.busy;
      btn.disabled = false;
    }
  }

  function selectRunRow(index) {
    const run = routineShown[Number(index)];
    if (!run) return;
    const key = runKey(run);
    if (selectedRunKey === key) {
      closeRunDetail();
      return;
    }
    selectedRunKey = key;
    document.querySelectorAll('#runsBody .run-row').forEach((row) => {
      const on = row.dataset.runIndex === String(index);
      row.classList.toggle('selected', on);
      row.setAttribute('aria-pressed', String(on));
    });
    const snap = state.snapshot;
    paintRunDetail(((snap && snap.engine && snap.engine.history) || []));
  }

  function historyControls() {
    return {
      q: String(($('#historySearch') && $('#historySearch').value) || '').trim().toLowerCase(),
      filter: String(($('#historyFilter') && $('#historyFilter').value) || 'all'),
      sort: String(($('#historySort') && $('#historySort').value) || 'newest'),
      tag: String(($('#historyTag') && $('#historyTag').value) || '').trim().toLowerCase(),
    };
  }

  const PIN_KEY = 'crk-history-pins';

  function loadPins() {
    try {
      const raw = JSON.parse(localStorage.getItem(PIN_KEY) || '[]');
      return Array.isArray(raw) ? raw.map((k) => String(k)).filter(Boolean) : [];
    } catch (err) {
      return [];
    }
  }

  let pinnedRuns = loadPins();

  function isPinned(run) {
    return pinnedRuns.includes(runKey(run));
  }

  function setPinned(key, on) {
    const has = pinnedRuns.includes(key);
    if (on && !has) pinnedRuns = [key, ...pinnedRuns].slice(0, 200);
    if (!on && has) pinnedRuns = pinnedRuns.filter((k) => k !== key);
    try { localStorage.setItem(PIN_KEY, JSON.stringify(pinnedRuns)); } catch (err) { /* storage blocked */ }
  }

  function togglePin(key) {
    const on = !pinnedRuns.includes(key);
    setPinned(key, on);
    toast(on ? 'run pinned' : 'run unpinned', 'ok');
  }

  function historyTags(history) {
    const seen = new Set();
    for (const run of history || []) {
      const tag = String(run.tag || '').trim().toLowerCase();
      if (tag) seen.add(tag);
    }
    return [...seen].sort();
  }

  function syncHistoryTag(history) {
    const select = $('#historyTag');
    if (!select) return;
    const tags = historyTags(history);
    const current = String(select.value || '');
    select.hidden = tags.length === 0;
    const key = JSON.stringify(tags);
    if (select.dataset.key !== key) {
      select.dataset.key = key;
      select.innerHTML = '<option value="">all tags</option>'
        + tags.map((tag) => `<option value="${esc(tag)}">#${esc(tag)}</option>`).join('');
    }
    select.value = tags.includes(current) ? current : '';
  }

  function visibleHistory(history) {
    const ctrl = historyControls();
    const rows = history.filter((run) => {
      const reason = String(run.stop_reason || '').trim();
      const rec = Number(run.recoveries) || 0;
      const fail = Number(run.failures) || 0;
      const tag = String(run.tag || '').trim();
      const note = String(run.note || '').trim();
      if (ctrl.filter === 'clean' && reason) return false;
      if (ctrl.filter === 'stopped' && !reason) return false;
      if (ctrl.filter === 'failed' && fail <= 0) return false;
      if (ctrl.filter === 'recovered' && rec <= 0) return false;
      if (ctrl.filter === 'tagged' && !tag && !note) return false;
      if (ctrl.tag && tag.toLowerCase() !== ctrl.tag) return false;
      if (!ctrl.q) return true;
      const hay = `${reason} ${tag} ${note} ${Math.round(Number(run.duration_s) || 0)}s ${Number(run.taps) || 0} taps ${fail} fail ${rec} rec`;
      return hay.toLowerCase().includes(ctrl.q);
    });
    if (ctrl.sort === 'slowest') rows.sort((a, b) => (Number(b.duration_s) || 0) - (Number(a.duration_s) || 0));
    else if (ctrl.sort === 'fastest') rows.sort((a, b) => (Number(a.duration_s) || 0) - (Number(b.duration_s) || 0));
    else if (ctrl.sort === 'taps') rows.sort((a, b) => (Number(b.taps) || 0) - (Number(a.taps) || 0));
    else if (ctrl.sort === 'pinned') {
      rows.sort((a, b) => Number(isPinned(b)) - Number(isPinned(a))
        || (Number(b.started_at) || 0) - (Number(a.started_at) || 0));
    }
    return rows;
  }

  // Shown stats: one chip per number for the runs the filters leave visible.
  function shownStats(runs) {
    const list = Array.isArray(runs) ? runs : [];
    if (!list.length) return null;
    const clean = list.filter((run) => !String(run.stop_reason || '').trim()).length;
    const totalDur = list.reduce((sum, run) => sum + (Number(run.duration_s) || 0), 0);
    const totalTaps = list.reduce((sum, run) => sum + (Number(run.taps) || 0), 0);
    const tags = new Map();
    for (const run of list) {
      const tag = String(run.tag || '').trim().toLowerCase();
      if (tag) tags.set(tag, (tags.get(tag) || 0) + 1);
    }
    const top = [...tags.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))[0];
    return {
      shown: list.length,
      clean,
      success: Math.round((clean / list.length) * 100),
      avgTime: (totalDur / list.length).toFixed(1),
      avgTaps: (totalTaps / list.length).toFixed(1),
      topTag: top ? top[0] : '',
      topTagCount: top ? top[1] : 0,
      pinned: list.filter(isPinned).length,
    };
  }

  function paintShownStats(runs, historyLength) {
    const box = $('#historyShownStats');
    if (!box) return;
    const stats = shownStats(runs);
    if (!stats || !historyLength) {
      box.hidden = true;
      box.innerHTML = '';
      return;
    }
    const chips = [
      ['shown', String(stats.shown), false],
      ['success', `${stats.success}%`, true],
      ['avg time', `${stats.avgTime}s`, false],
      ['avg taps', stats.avgTaps, false],
      ['top tag', stats.topTag ? `#${stats.topTag} x${stats.topTagCount}` : 'none', false],
      ['pinned', String(stats.pinned), false],
    ];
    box.hidden = false;
    box.innerHTML = chips.map(([label, value, ok]) =>
      `<span class="shown-chip${ok && stats.success === 100 ? ' ok' : ''}" title="${esc(label)}: ${esc(value)}">${esc(label)} <b>${esc(value)}</b></span>`).join('');
  }

  // 1.68.0: clean streak for the newest runs, plus one tick per run in the last 24.
  // clean = no stop reason; failed = stop reason and at least one failure; stopped = any other stop reason.
  function runStreak(runs) {
    const list = Array.isArray(runs) ? runs : [];
    if (!list.length) return null;
    const kind = (run) => {
      if (!String(run.stop_reason || '').trim()) return 'clean';
      return (Number(run.failures) || 0) > 0 ? 'failed' : 'stopped';
    };
    let current = 0;
    for (const run of list) {
      if (kind(run) !== 'clean') break;
      current += 1;
    }
    let best = 0;
    let streak = 0;
    for (const run of list) {
      if (kind(run) === 'clean') { streak += 1; if (streak > best) best = streak; } else streak = 0;
    }
    const last = list.slice(0, 24).map((run) => ({
      kind: kind(run),
      at: Number(run.ended_at) || 0,
      seconds: Number(run.duration_s) || 0,
      reason: String(run.stop_reason || '').trim(),
    })).reverse();
    return { current, best, total: list.length, last };
  }

  function paintStreak(history) {
    const box = $('#historyStreak');
    if (!box) return;
    const streak = runStreak(history);
    if (!streak) {
      box.hidden = true;
      box.innerHTML = '';
      return;
    }
    const ticks = streak.last.map((run) => {
      const label = run.kind === 'clean' ? 'clean' : (run.kind === 'failed' ? `failed: ${run.reason || 'no reason'}` : run.reason || 'stopped by hand');
      return `<i class="streak-tick ${run.kind}" title="${esc(clockText(run.at))} · ${esc(run.seconds.toFixed(1))}s · ${esc(label)}"></i>`;
    }).join('');
    box.hidden = false;
    box.innerHTML = `<div class="streak-head"><span>clean streak</span><span class="muted">last ${streak.last.length} of ${streak.total}</span></div>`
      + `<div class="streak-row"><b class="streak-now${streak.current > 0 && streak.current === streak.best ? ' best' : ''}">${streak.current}</b>`
      + `<span class="streak-ticks">${ticks}</span>`
      + `<span class="streak-best" title="longest clean streak in the history">best ${streak.best}</span></div>`;
  }

  // 1.69.0: personal bests from the clean runs (no stop reason): fastest and leanest,
  // plus the average clean time. Local history only.
  function personalBests(runs) {
    const list = Array.isArray(runs) ? runs : [];
    const clean = list.filter((run) => !String(run.stop_reason || '').trim());
    if (!clean.length) return null;
    let fast = null;
    let lean = null;
    let total = 0;
    for (const run of clean) {
      const dur = Number(run.duration_s) || 0;
      const taps = Number(run.taps) || 0;
      const at = Number(run.ended_at) || 0;
      total += dur;
      if (!fast || dur < fast.duration || (dur === fast.duration && taps < fast.taps)) fast = { duration: dur, taps, at };
      if (!lean || taps < lean.taps || (taps === lean.taps && dur < lean.duration)) lean = { taps, duration: dur, at };
    }
    return { count: clean.length, fast, lean, avg: total / clean.length };
  }

  function paintBests(history) {
    const box = $('#historyBests');
    if (!box) return;
    const best = personalBests(history);
    if (!best) {
      box.hidden = true;
      box.innerHTML = '';
      return;
    }
    const chips = [
      ['fastest clean', `${best.fast.duration.toFixed(1)}s`, `${best.fast.taps} taps`, 'fast', clockText(best.fast.at)],
      ['fewest taps', `${best.lean.taps}`, `${best.lean.duration.toFixed(1)}s`, 'lean', clockText(best.lean.at)],
      ['avg clean', `${best.avg.toFixed(1)}s`, `${best.count} runs`, 'avg', ''],
    ];
    box.hidden = false;
    box.innerHTML = `<div class="bests-head"><span>personal bests</span><span class="muted">${best.count} clean ${best.count === 1 ? 'run' : 'runs'}</span></div>`
      + `<div class="bests-grid">${chips.map(([label, value, sub, kind, when]) =>
        `<div class="best-cell ${kind}" title="${esc(label)}: ${esc(value)}${when ? ` at ${esc(when)}` : ''}"><span class="best-name">${esc(label)}</span><b>${esc(value)}</b><span class="best-sub">${esc(sub)}</span></div>`).join('')}</div>`;
  }

  // 1.70.0: watch time from the finished runs: clean time today and over the
  // last seven local days. Local history only: no request, no new storage key.
  function watchFmt(seconds) {
    const s = Math.max(0, Math.round(Number(seconds) || 0));
    if (s < 60) return `${s}s`;
    const totalMin = Math.floor(s / 60);
    const h = Math.floor(totalMin / 60);
    const m = totalMin % 60;
    return h > 0 ? `${h}h ${String(m).padStart(2, '0')}m` : `${totalMin}m`;
  }

  function dayKeyOf(epochSec) {
    const d = new Date((Number(epochSec) || 0) * 1000);
    return `${d.getFullYear()}-${d.getMonth() + 1}-${d.getDate()}`;
  }

  function watchTime(runs, nowMs) {
    const list = Array.isArray(runs) ? runs : [];
    const now = new Date(Number.isFinite(Number(nowMs)) && Number(nowMs) > 0 ? Number(nowMs) : Date.now());
    const todayKey = `${now.getFullYear()}-${now.getMonth() + 1}-${now.getDate()}`;
    const weekStart = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 6).getTime();
    let today = 0;
    let week = 0;
    let todayRuns = 0;
    let weekRuns = 0;
    for (const run of list) {
      if (String(run.stop_reason || '').trim()) continue;
      const sec = Number(run.duration_s) || 0;
      const at = Number(run.ended_at) || 0;
      if (sec <= 0 || at <= 0) continue;
      if (at * 1000 < weekStart) continue;
      week += sec;
      weekRuns += 1;
      if (dayKeyOf(at) === todayKey) { today += sec; todayRuns += 1; }
    }
    return { today, week, todayRuns, weekRuns };
  }

  function watchTimeLine(runs, nowMs) {
    const w = watchTime(runs, nowMs);
    const t = w.today > 0 ? watchFmt(w.today) : '\u2014';
    const wk = w.week > 0 ? watchFmt(w.week) : '\u2014';
    return `watch time today ${t} \u00b7 week ${wk}`;
  }

  function paintWatch(history) {
    const box = $('#historyWatch');
    if (!box) return;
    const w = watchTime(history, Date.now());
    if (!w.weekRuns) {
      box.hidden = true;
      box.innerHTML = '';
      return;
    }
    box.hidden = false;
    box.innerHTML = `<div class="watch-head"><span>${esc(watchTimeLine(history, Date.now()))}</span>`
      + `<span class="muted">${w.weekRuns} clean ${w.weekRuns === 1 ? 'run' : 'runs'} · last 7 days</span></div>`
      + `<div class="watch-bar" role="img" aria-label="today against the seven day total"><i style="width:${Math.min(100, Math.round((w.today / Math.max(1, w.week)) * 100))}%"></i></div>`;
    box.dataset.today = String(Math.round(w.today));
    box.dataset.week = String(Math.round(w.week));
  }

  // 1.75.0: run clock — finished runs grouped by local hour of day, so you see
  // when your runs usually happen and where the busiest hour is.
  function runHours(runs) {
    const list = Array.isArray(runs) ? runs : [];
    const counts = new Array(24).fill(0);
    let total = 0;
    for (const run of list) {
      const at = Number(run.ended_at) || 0;
      if (at <= 0) continue;
      const hour = new Date(at * 1000).getHours();
      if (hour < 0 || hour > 23) continue;
      counts[hour] += 1;
      total += 1;
    }
    if (!total) return null;
    let peak = 0;
    for (let h = 1; h < 24; h += 1) if (counts[h] > counts[peak]) peak = h;
    return { counts, total, peak, peakCount: counts[peak] };
  }

  function hourLabel(h) {
    return `${String(h).padStart(2, '0')}:00`;
  }

  function runHoursLine(runs) {
    const r = runHours(runs);
    if (!r) return '';
    return `peak ${hourLabel(r.peak)} (${r.peakCount} ${r.peakCount === 1 ? 'run' : 'runs'})`;
  }

  function paintHours(history) {
    const box = $('#historyHours');
    if (!box) return;
    const r = runHours(history);
    if (!r) {
      box.hidden = true;
      box.innerHTML = '';
      return;
    }
    const nowHour = new Date().getHours();
    const top = Math.max(1, r.peakCount);
    const bars = r.counts.map((n, h) => {
      const pct = Math.round((n / top) * 100);
      const cls = `hour-bar${h === r.peak ? ' peak' : ''}${h === nowHour ? ' now' : ''}`;
      return `<i class="${cls}" style="height:${Math.max(6, pct)}%" title="${hourLabel(h)} \u00b7 ${n} ${n === 1 ? 'run' : 'runs'}"></i>`;
    }).join('');
    box.hidden = false;
    box.innerHTML = `<div class="hours-head"><span>run clock</span><span class="muted">${r.total} ${r.total === 1 ? 'run' : 'runs'} \u00b7 ${esc(runHoursLine(history))}</span></div>`
      + `<div class="hours-bars" role="img" aria-label="finished runs by hour of day, ${esc(runHoursLine(history))}">${bars}</div>`;
    box.dataset.peak = String(r.peak);
    box.dataset.total = String(r.total);
  }

  // 1.71.0: current in-game event card from the config window (event_name,
  // event_from, event_to). Local only: no request.
  function eventLeft(seconds) {
    const s = Math.max(0, Math.round(Number(seconds) || 0));
    if (s <= 0) return '0m';
    const days = Math.floor(s / 86400);
    const hours = Math.floor((s % 86400) / 3600);
    const mins = Math.floor((s % 3600) / 60);
    if (days > 0) return `${days}d ${hours}h`;
    if (hours > 0) return `${hours}h ${String(mins).padStart(2, '0')}m`;
    return `${Math.max(1, mins)}m`;
  }

  function eventCard(ev) {
    const name = String((ev && ev.name) || '').trim();
    const state = String((ev && ev.state) || 'none');
    const progress = Math.max(0, Math.min(1, Number(ev && ev.progress) || 0));
    if (!name || state === 'none') {
      return { active: false, state: 'none', progress: 0, text: 'no active event', sub: '' };
    }
    if (state === 'ended') {
      return { active: false, state: 'ended', progress: 1, text: `event ${name} · ended`, sub: '' };
    }
    if (state === 'upcoming') {
      const left = ev.remaining_s != null ? eventLeft(ev.remaining_s) : '';
      return { active: false, state: 'upcoming', progress: 0,
        text: `event ${name} · starts${left ? ` in ${left}` : ' soon'}`, sub: '' };
    }
    const pct = Math.round(progress * 100);
    const left = ev.remaining_s != null ? `${eventLeft(ev.remaining_s)} left` : 'no end time';
    return { active: true, state: 'active', progress, pct,
      text: `event ${name} · ${pct}% · ${left}`, sub: `${Math.max(0, 100 - pct)}% to go` };
  }

  function paintEvent(ev) {
    const box = $('#historyEvent');
    if (!box) return;
    const card = eventCard(ev);
    box.hidden = false;
    box.dataset.state = card.state;
    box.dataset.progress = String(Math.round((card.progress || 0) * 100));
    box.className = `history-event${card.active ? ' active' : ''}`;
    box.innerHTML = `<div class="event-head"><span class="event-dot" aria-hidden="true"></span><span>${esc(card.text)}</span>`
      + (card.sub ? `<span class="muted">${esc(card.sub)}</span>` : '')
      + `</div><div class="event-bar" role="img" aria-label="event time progress"><i style="width:${Math.round((card.progress || 0) * 100)}%"></i></div>`;
  }

  // 1.71.0: last run against the average of the clean runs. Local history only.
  function runDur(seconds) {
    const s = Math.max(0, Math.round(Number(seconds) || 0));
    if (s < 60) return `${s}s`;
    const m = Math.floor(s / 60);
    const r = s % 60;
    return r ? `${m}m ${String(r).padStart(2, '0')}s` : `${m}m`;
  }

  function runVsAverage(runs) {
    const list = Array.isArray(runs) ? runs : [];
    const clean = list.filter((run) => !String(run.stop_reason || '').trim() && (Number(run.duration_s) || 0) > 0);
    if (clean.length < 2) return null;
    const last = Number(clean[0].duration_s) || 0;
    const total = clean.reduce((sum, run) => sum + (Number(run.duration_s) || 0), 0);
    const avg = total / clean.length;
    const diff = avg > 0 ? ((avg - last) / avg) * 100 : 0;
    const pct = Math.round(Math.abs(diff));
    let pace;
    if (pct < 1) pace = 'same pace as your average';
    else if (diff > 0) pace = `${pct}% faster than your average`;
    else pace = `${pct}% slower than your average`;
    return { last, avg, pct: diff, count: clean.length, speed: diff >= 0 ? 'faster' : 'slower',
      text: `your last run ${runDur(last)} · ${pace}` };
  }

  function paintVsAvg(history) {
    const box = $('#historyVsAvg');
    if (!box) return;
    const cmp = runVsAverage(history);
    if (!cmp) {
      box.hidden = true;
      box.innerHTML = '';
      return;
    }
    box.hidden = false;
    box.dataset.speed = cmp.speed;
    box.dataset.pct = String(Math.round(cmp.pct));
    box.innerHTML = `<div class="vsavg-head"><span>${esc(cmp.text)}</span>`
      + `<span class="muted">avg ${esc(runDur(cmp.avg))} · ${cmp.count} clean runs</span></div>`;
  }

  // 1.73.0: the newest finished run against the average of every older run
  // in the same list, all four tracked fields at once, lower is better.
  function vsAverageAll(runs) {
    const rows = Array.isArray(runs) ? runs.filter((run) => run && typeof run === 'object') : [];
    if (rows.length < 2) return { ready: false, runs: rows.length, fields: {} };
    const latest = rows[0];
    const older = rows.slice(1);
    const fields = {};
    for (const [key, round] of [['duration_s', 1], ['taps', 0], ['failures', 0], ['recoveries', 0]]) {
      const now = Number(latest[key]) || 0;
      const avg = older.reduce((sum, run) => sum + (Number(run[key]) || 0), 0) / older.length;
      const f = (v) => (round ? Math.round(v * 10) / 10 : Math.round(v));
      const delta = f(now) - f(avg);
      fields[key] = { latest: f(now), average: f(avg), delta, trend: delta === 0 ? 'same' : (delta < 0 ? 'better' : 'worse') };
    }
    return { ready: true, runs: rows.length, older: older.length, fields };
  }

  function paintVsAvgAll(history) {
    const el = $('#historyVsAvgAll');
    if (!el) return;
    const cmp = vsAverageAll(history);
    if (!cmp.ready) {
      el.hidden = true;
      el.innerHTML = '';
      return;
    }
    const fmt = (v) => (Number.isInteger(v) ? String(v) : Number(v).toFixed(1));
    const cells = [
      ['time', 'duration_s', (v) => `${Number(v).toFixed(1)}s`, (d) => `${d > 0 ? '+' : ''}${Number(d).toFixed(1)}s`],
      ['taps', 'taps', fmt, (d) => `${d > 0 ? '+' : ''}${fmt(d)}`],
      ['failures', 'failures', fmt, (d) => `${d > 0 ? '+' : ''}${fmt(d)}`],
      ['recoveries', 'recoveries', fmt, (d) => `${d > 0 ? '+' : ''}${fmt(d)}`],
    ].map(([label, key, show, showDelta]) => {
      const f = cmp.fields[key];
      const cls = f.trend === 'better' ? 'good' : f.trend === 'worse' ? 'bad' : 'same';
      return `<div class="compare-cell ${cls}" title="${esc(label)}: average ${esc(show(f.average))} → latest ${esc(show(f.latest))}"><span class="compare-name">${esc(label)}</span>`
        + `<b>${esc(show(f.average))} → ${esc(show(f.latest))}</b><span class="compare-delta">${esc(showDelta(f.delta))}</span></div>`;
    }).join('');
    el.hidden = false;
    el.innerHTML = `<div class="compare-head"><span>latest vs average</span><span class="muted">${cmp.older} older ${cmp.older === 1 ? 'run' : 'runs'} · lower is better</span></div>`
      + `<div class="compare-grid">${cells}</div>`;
  }

  function renderRoutine(eng, dev) {
    const pill = $('#routinePill');
    const runBtn = $('#btnRunRoutine');
    const stopEl = $('#routineStop');
    const stepsEl = $('#routineTimeline');
    const runsEl = $('#runsBody');
    const running = !!(eng && eng.running);
    pill.textContent = running ? (eng.paused ? 'paused' : 'running') : (eng && eng.taps > 0 ? 'finished' : 'idle');
    pill.className = `pill${running && !eng.paused ? ' run' : eng && eng.taps > 0 && !running ? ' ok' : running ? ' warn' : ''}`;
    runBtn.disabled = !dev.connected || running || state.routineBusy;
    const all = (state.snapshot && state.snapshot.routine_all) || {};
    const allBtn = $('#btnRunAllRoutine');
    const allEl = $('#routineAll');
    const allRunning = !!all.running;
    if (allBtn) {
      allBtn.textContent = allRunning ? 'stop all' : 'run on all';
      allBtn.title = allRunning
        ? 'stop the routine on all instances'
        : 'run the routine on every running MuMu instance, one by one';
      allBtn.disabled = state.routineAllBusy || (running && !allRunning);
      allBtn.classList.toggle('danger', allRunning);
    }
    if (allEl) {
      const total = Number(all.total) || 0;
      const done = Number(all.done) || 0;
      const results = Array.isArray(all.results) ? all.results : [];
      const failed = results.filter((row) => !row.ok).length;
      const stopped = results.some((row) => row.reason === 'stopped');
      let text = '';
      if (allRunning) {
        text = `all instances: ${done} of ${total} done${all.current_name ? ` — ${all.current_name}` : ''}`;
      } else if (total > 0) {
        text = stopped
          ? `all instances: stopped — ${done} of ${total} done`
          : `all instances: ${done} of ${total} done${failed ? ` — ${failed} failed` : ''}`;
      }
      allEl.hidden = !text;
      allEl.textContent = text;
      allEl.classList.toggle('running', allRunning);
    }
    const reason = String((eng && eng.stop_reason) || '').trim();
    stopEl.textContent = running
      ? 'running — waiting for the stop template'
      : reason
        ? `stopped — ${reason}`
        : (eng && eng.ended_at ? 'stopped by hand' : 'idle — no stop reason yet');
    stopEl.classList.toggle('done', !running && !!reason);
    stopEl.classList.toggle('running', running);
    const recent = (eng && eng.recent) || [];
    const history = (eng && eng.history) || [];
    const ctrl = historyControls();
    const key = JSON.stringify([recent, history, running, reason, eng && eng.ended_at, ctrl, pinnedRuns]);
    if (key === state.routineKey) return;
    state.routineKey = key;
    stepsEl.innerHTML = recent.length
      ? [...recent].reverse().map(stepChipHtml).join('')
      : '<div class="routine-empty">no steps yet — start the engine or run routine once</div>';
    const timingEl = $('#routineTiming');
    const byAction = new Map();
    for (const step of recent) {
      const gap = Number(step.gap_ms) || 0;
      if (!gap) continue;
      const row = byAction.get(step.action) || { total: 0, n: 0 };
      row.total += gap;
      row.n += 1;
      byAction.set(step.action, row);
    }
    const timing = [...byAction.entries()]
      .map(([action, row]) => ({ action, avg: Math.round(row.total / row.n) }))
      .sort((a, b) => b.avg - a.avg);
    const maxAvg = Math.max(1, ...timing.map((row) => row.avg));
    timingEl.innerHTML = timing.length
      ? '<div class="routine-history-title">scene timing · average gap between steps</div>'
        + timing.map((row) => `<div class="timing-row"><span class="timing-name">${esc(row.action)}</span>`
          + `<span class="timing-bar"><i style="width:${Math.max(6, Math.round((row.avg / maxAvg) * 100))}%"></i></span>`
          + `<span class="timing-val">${row.avg} ms</span></div>`).join('')
      : '';
    const historyTools = $('#historyTools');
    const shown = visibleHistory(history);
    routineShown = shown.slice(0, 10);
    if (historyTools) historyTools.hidden = history.length === 0;
    syncHistoryTag(history);
    const countEl = $('#historyCount');
    if (countEl) {
      const pinnedCount = history.filter(isPinned).length;
      countEl.textContent = history.length
        ? `${shown.length} of ${history.length} runs${pinnedCount ? ` · ${pinnedCount} pinned` : ''}`
        : '';
    }
    paintShownStats(shown, history.length);
    paintStreak(history);
    paintBests(history);
    paintWatch(history);
    paintHours(history);
    paintVsAvg(history);
    paintVsAvgAll(history);
    runsEl.innerHTML = history.length
      ? (routineShown.length
        ? routineShown.map((run, index) => runRowHtml(run, index)).join('')
        : '<div class="routine-empty">no runs match this filter</div>')
      : '<div class="routine-empty">no finished runs yet — press start engine or run routine once</div>';
    paintBreakdown(eng && eng.breakdown, history.length);
    paintRunDetail(history);
    const summaryEl = $('#historySummary');
    if (summaryEl) {
      if (history.length) {
        const totalDur = history.reduce((sum, run) => sum + (Number(run.duration_s) || 0), 0);
        const totalTaps = history.reduce((sum, run) => sum + (Number(run.taps) || 0), 0);
        const totalFail = history.reduce((sum, run) => sum + (Number(run.failures) || 0), 0);
        const totalRec = history.reduce((sum, run) => sum + (Number(run.recoveries) || 0), 0);
        const clean = history.filter((run) => !String(run.stop_reason || '').trim()).length;
        const reasons = new Map();
        for (const run of history) {
          const reason = String(run.stop_reason || '').trim() || 'stopped by hand';
          reasons.set(reason, (reasons.get(reason) || 0) + 1);
        }
        const top = [...reasons.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))[0];
        const cells = [
          ['runs', String(history.length)],
          ['clean', `${Math.round((clean / history.length) * 100)}%`],
          ['avg time', `${(totalDur / history.length).toFixed(1)}s`],
          ['avg taps', `${(totalTaps / history.length).toFixed(1)}`],
          ['failures', String(totalFail)],
          ['recoveries', String(totalRec)],
          ['top stop', top ? `${top[0]} ×${top[1]}` : '—'],
          ...(history.some((run) => run.tag || run.note)
            ? [['tagged', String(history.filter((run) => run.tag || run.note).length)]] : []),
        ];
        summaryEl.hidden = false;
        summaryEl.innerHTML = cells.map(([label, value]) =>
          `<div class="history-stat" title="${esc(label)}: ${esc(value)}"><b>${esc(value)}</b><span>${esc(label)}</span></div>`).join('');
      } else {
        summaryEl.hidden = true;
        summaryEl.innerHTML = '';
      }
    }
    const cmpEl = $('#historyCompare');
    if (cmpEl) {
      if (history.length >= 2) {
        const latest = history[0];
        const prev = history[1];
        const rows = [
          ['time', 'duration_s', (v) => `${Number(v).toFixed(1)}s`, (d) => `${d > 0 ? '+' : ''}${Number(d).toFixed(1)}s`],
          ['taps', 'taps', (v) => String(Math.round(Number(v) || 0)), (d) => `${d > 0 ? '+' : ''}${Math.round(d)}`],
          ['failures', 'failures', (v) => String(Math.round(Number(v) || 0)), (d) => `${d > 0 ? '+' : ''}${Math.round(d)}`],
          ['recoveries', 'recoveries', (v) => String(Math.round(Number(v) || 0)), (d) => `${d > 0 ? '+' : ''}${Math.round(d)}`],
        ];
        const cells = rows.map(([label, key, fmt, fmtDelta]) => {
          const now = Number(latest[key]) || 0;
          const before = Number(prev[key]) || 0;
          const delta = key === 'duration_s' ? Math.round((now - before) * 10) / 10 : Math.round(now - before);
          const trend = delta === 0 ? 'same' : (delta < 0 ? 'good' : 'bad');
          return `<div class="compare-cell ${trend}" title="${esc(label)}: ${esc(fmt(before))} → ${esc(fmt(now))}"><span class="compare-name">${esc(label)}</span>`
            + `<b>${esc(fmt(before))} → ${esc(fmt(now))}</b><span class="compare-delta">${esc(fmtDelta(delta))}</span></div>`;
        }).join('');
        cmpEl.hidden = false;
        cmpEl.innerHTML = `<div class="compare-head"><span>vs previous run</span><span class="muted">lower is better</span></div>`
          + `<div class="compare-grid">${cells}</div>`;
      } else {
        cmpEl.hidden = true;
        cmpEl.innerHTML = '';
      }
    }
  }

  /* ── today summary strip ─────────────────────────────────────── */
  function renderToday(today) {
    const t = today || {};
    setNum('#todayRuns', String(Number(t.runs) || 0));
    setNum('#todayTaps', String(Number(t.taps) || 0));
    const failures = Number(t.failures) || 0;
    setNum('#todayFailures', String(failures));
    $('#todayFailuresCell').classList.toggle('bad', failures > 0);
    const goal = Number(t.tap_goal) || 0;
    $('#todayGoalCell').hidden = goal <= 0;
    if (goal > 0) {
      const tapsNow = Number(t.taps) || 0;
      const pct = Number(t.goal_pct) || 0;
      $('#todayGoalPct').textContent = `${pct}%`;
      $('#todayGoalText').textContent = `${tapsNow} / ${goal} taps`;
      $('#todayGoalCell').classList.toggle('ok', tapsNow >= goal);
      const bar = $('#todayGoalBar');
      if (bar) bar.style.width = `${Math.max(0, Math.min(100, pct))}%`;
      const day = String(t.date || '');
      if (state.goalDay !== day) {
        state.goalDay = day;
        state.goalPct = undefined;
      }
      if (state.goalPct !== undefined && state.goalPct < 100 && pct >= 100) toast('daily tap goal reached', 'ok');
      state.goalPct = pct;
    } else {
      state.goalDay = '';
      state.goalPct = undefined;
    }
  }

  /* ── routine scheduler row + auto toggle ─────────────────────── */
  function formatCountdown(seconds) {
    const total = Math.max(0, Math.round(Number(seconds) || 0));
    const m = Math.floor(total / 60);
    const s = total % 60;
    return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  }

  function scheduleLine(sched, running) {
    const s = sched || {};
    const every = Number(s.every_min) || 60;
    if (!s.enabled) return 'auto off';
    const times = String(s.times || '').trim();
    const cadence = times ? `auto at ${times}` : `auto every ${every} min`;
    const windowText = !times && s.window_start && s.window_end ? ` · window ${s.window_start}–${s.window_end}` : '';
    const daysText = s.days && s.days !== '1234567' ? ` · days ${s.days}` : '';
    const cap = Number(s.max_runs) > 0 ? ` · ${Number(s.runs_done) || 0}/${Number(s.max_runs)}` : '';
    if (s.cap_reached) return `auto off · max runs reached${cap}`;
    if (running) return `${cadence}${windowText}${daysText}${cap} · running now`;
    if (s.next_run_in_s === null || s.next_run_in_s === undefined) return `${cadence}${windowText}${daysText}${cap} · next —`;
    const when = s.day_allowed === false
      ? `off day · next in ${formatCountdown(s.next_run_in_s)}`
      : s.in_window === false
        ? `window opens in ${formatCountdown(s.next_run_in_s)}`
        : `next ${formatCountdown(s.next_run_in_s)}`;
    return `${cadence}${windowText}${daysText}${cap} · ${when}`;
  }

  function renderSchedule(snap) {
    const sched = snap.schedule || {};
    const running = !!(snap.engine && snap.engine.running);
    const row = $('#routineSchedule');
    row.textContent = scheduleLine(sched, running);
    row.classList.toggle('on', !!sched.enabled);
    const toggle = $('#routineAuto');
    if (document.activeElement !== toggle) toggle.checked = !!sched.enabled;
    toggle.disabled = !(snap.device && snap.device.connected) || state.scheduleBusy;
  }

  async function setScheduleEnabled(enabled) {
    if (state.scheduleBusy) return;
    state.scheduleBusy = true;
    const toggle = $('#routineAuto');
    toggle.disabled = true;
    try {
      const cfg = await api('/api/config');
      cfg.schedule_enabled = !!enabled;
      await api('/api/config', { method: 'PUT', body: cfg });
      toast(enabled ? 'auto schedule on' : 'auto schedule off', 'ok');
      await pollState();
    } catch (err) {
      toast(err.message, 'err');
      toggle.checked = !enabled;
    } finally {
      state.scheduleBusy = false;
      if (state.snapshot) renderSnapshot();
      else toggle.disabled = false;
    }
  }

  $('#routineAuto').addEventListener('change', (ev) => {
    setScheduleEnabled(ev.target.checked);
  });

  /* 1.77.0: Auto card — autonomous top bot (check device, open the game, play, repeat) */
  let fullAutoInfo = { active: false };
  function fullAutoOn() { return !!(fullAutoInfo && fullAutoInfo.active); }
  function fullAutoLine(info) {
    const f = info || {};
    if (!f.active) return f.reason ? `full auto off · ${f.reason}` : 'full auto off';
    const roundText = f.rounds > 0 ? `round ${f.round}/${f.rounds}` : `round ${f.round || 1}`;
    const pass = f.passes ? ` · ${f.passes} passes` : '';
    const tail = f.awaiting ? ' · pass running' : (f.reason && f.reason !== 'running' ? ` · ${f.reason}` : '');
    return `full auto · ${f.phase_label || f.phase || 'starting'} · ${roundText}${pass}${tail}`;
  }
  function hhmmss(at) {
    const d = new Date((Number(at) || 0) * 1000);
    const p2 = (n) => String(n).padStart(2, '0');
    return `${p2(d.getHours())}:${p2(d.getMinutes())}:${p2(d.getSeconds())}`;
  }
  function paintFullAuto(info) {
    fullAutoInfo = info || { active: false };
    const f = fullAutoInfo;
    const toggle = $('#fullAuto');
    const row = $('#fullAutoState');
    if (toggle && document.activeElement !== toggle) toggle.checked = fullAutoOn();
    if (row) {
      row.textContent = fullAutoLine(f);
      row.classList.toggle('on', fullAutoOn());
    }
    const pill = $('#autoPill');
    if (pill) {
      const st = f.state || (f.active ? 'running' : 'idle');
      pill.textContent = st.replace(/_/g, ' ');
      pill.className = `pill ${st === 'playing' ? 'ok' : (st === 'stopped' ? 'err' : (st === 'waiting_device' || st === 'waiting_game' || st === 'retrying' ? 'warn' : ''))}`;
    }
    const set = (id, text) => { const el = $(id); if (el) el.textContent = text; };
    const daily = Number(f.daily_rounds || 0);
    set('#autoToday', daily > 0 ? `${Number(f.rounds_today || 0)} / ${daily}` : `${Number(f.rounds_today || 0)} / unlimited`);
    set('#autoRound', f.round ? (f.rounds > 0 ? `${f.round} / ${f.rounds}` : String(f.round)) : '—');
    set('#autoPasses', String(Number(f.passes || 0)));
    set('#autoPhase', f.phase || '—');
    set('#autoTime', f.time_today || '0s');
    set('#autoSessions', String(Number(f.sessions_today || 0)));
    set('#autoLeft', f.budget_left || 'unlimited');
    set('#autoWeek', f.week_report || 'no rounds this week');
    set('#autoLastStop', f.last_stop || 'nothing stopped yet');
    set('#autoState', (f.state || 'idle').replace(/_/g, ' '));
    set('#autoNext', f.next_action || '—');
    set('#autoLast', f.last_decision || 'idle — nothing started yet');
    const hist = $('#autoHistory');
    if (hist) {
      const rows = Array.isArray(f.history) ? f.history.slice().reverse() : [];
      if (!rows.length) {
        hist.innerHTML = '<div class="auto-empty">no decisions yet — turn on full auto</div>';
      } else {
        hist.innerHTML = rows.map((item) => `<div class="auto-history-row"><time>${esc(hhmmss(item.at))}</time><b>${esc(String(item.state || '').replace(/_/g, ' '))}</b><span>${esc(String(item.detail || ''))}</span></div>`).join('');
      }
    }
  }
  async function refreshFullAuto() {
    try {
      const info = await api('/api/fullauto/state');
      paintFullAuto(info);
    } catch (err) { /* the loop status is never worth a toast */ }
  }
  if ($('#autoExportDay')) $('#autoExportDay').addEventListener('click', () => {
    const info = fullAutoInfo || {};
    const csv = (fullAutoInfo && fullAutoInfo.day_csv) || '';
    const lines = String(csv).trim().split('\n').filter(Boolean);
    if (lines.length < 2) {
      toast('no auto decisions to export yet', 'err');
      return;
    }
    const name = String((fullAutoInfo && fullAutoInfo.day_export) || 'crk-wraith-auto-today.csv').replace(/[^a-z0-9._-]/gi, '-');
    downloadText(name, csv, 'text/csv');
    toast(`day csv saved (${lines.length - 1} decisions)`, 'ok');
  });
  if ($('#autoCopyDay')) $('#autoCopyDay').addEventListener('click', async () => {
    const text = (fullAutoInfo && fullAutoInfo.day_report) || '';
    if (!text) {
      toast('no auto day yet', 'err');
      return;
    }
    let ok = false;
    try {
      ok = await copyText(text);
    } catch (err) {
      ok = false;
    }
    toast(ok ? 'day summary copied' : 'clipboard blocked — day summary not saved', ok ? 'ok' : 'err');
  });
  if ($('#autoCopySettings')) $('#autoCopySettings').addEventListener('click', async () => {
    const text = (fullAutoInfo && fullAutoInfo.settings_report) || '';
    if (!text) {
      toast('no auto settings yet', 'err');
      return;
    }
    let ok = false;
    try {
      ok = await copyText(text);
    } catch (err) {
      ok = false;
    }
    toast(ok ? 'settings summary copied' : 'clipboard blocked — settings summary not saved', ok ? 'ok' : 'err');
  });
  $('#fullAuto').addEventListener('change', async (ev) => {
    const on = ev.target.checked;
    try {
      const info = await api(on ? '/api/fullauto/start' : '/api/fullauto/stop', { method: 'POST' });
      paintFullAuto(info);
      toast(on ? 'full auto on' : 'full auto off', 'ok');
    } catch (err) {
      ev.target.checked = !on;
      toast(err.message, 'err');
    }
  });
  async function saveAutoConfig(patch) {
    try {
      const cfg = await api('/api/config');
      await api('/api/config', { method: 'PUT', body: Object.assign({}, cfg, patch) });
      toast('auto settings saved', 'ok');
      await refreshFullAuto();
    } catch (err) {
      toast(err.message, 'err');
    }
  }
  async function loadAutoConfig() {
    try {
      const cfg = await api('/api/config');
      const daily = $('#autoDailyRounds');
      if (daily && document.activeElement !== daily) daily.value = cfg.full_auto_daily_rounds ?? 0;
      const session = $('#autoRounds');
      if (session && document.activeElement !== session) session.value = cfg.full_auto_rounds ?? 0;
      const launch = $('#autoLaunch');
      if (launch) launch.checked = cfg.full_auto_launch ?? true;
    } catch (err) { /* settings stay as they are */ }
  }
  const autoDaily = $('#autoDailyRounds');
  if (autoDaily) autoDaily.addEventListener('change', (ev) => {
    const n = Math.max(0, Math.min(1000, Math.round(Number(ev.target.value || 0))));
    ev.target.value = n;
    saveAutoConfig({ full_auto_daily_rounds: n });
  });
  const autoRounds = $('#autoRounds');
  if (autoRounds) autoRounds.addEventListener('change', (ev) => {
    const n = Math.max(0, Math.min(1000, Math.round(Number(ev.target.value || 0))));
    ev.target.value = n;
    saveAutoConfig({ full_auto_rounds: n });
  });
  const autoLaunch = $('#autoLaunch');
  if (autoLaunch) autoLaunch.addEventListener('change', (ev) => saveAutoConfig({ full_auto_launch: ev.target.checked }));
  loadAutoConfig();
  setInterval(() => { if (!$('#fullAuto') || document.hidden) return; refreshFullAuto(); }, 5000);
  refreshFullAuto();

  /* ── last stop frame thumbnail ───────────────────────────────── */
  let stopFrameKey = '';

  function renderStopFrameList(frames) {
    const holder = $('#stopFrameList');
    if (!holder) return;
    if (frames.length < 2) {
      holder.hidden = true;
      holder.innerHTML = '';
      return;
    }
    holder.hidden = false;
    holder.innerHTML = frames.slice(0, 5).map((frame) =>
      `<span class="frame-chip" title="${esc(frame.reason || 'stop frame')}">`
      + `<a href="/api/report/frames/${encodeURIComponent(frame.name)}" target="_blank" rel="noopener">`
      + `${esc(frame.name.replace(/^stop-|\.png$/g, ''))}</a>`
      + `<button class="frame-x" data-name="${esc(frame.name)}" title="delete this frame">✕</button></span>`).join('');
  }

  $('#stopFrameList').addEventListener('click', async (ev) => {
    const btn = ev.target.closest('.frame-x');
    if (!btn) return;
    try {
      const res = await api(`/api/report/frames/${encodeURIComponent(btn.dataset.name)}`, { method: 'DELETE' });
      toast(`frame deleted (${res.count} left)`, 'ok');
      await pollState();
    } catch (err) {
      toast(`frame delete failed: ${err.message}`, 'err');
    }
  });

  function renderStopFrames(frames) {
    const list = Array.isArray(frames) ? frames : [];
    const box = $('#routineFrame');
    renderStopFrameList(list);
    if (!list.length) {
      box.hidden = true;
      stopFrameKey = '';
      return;
    }
    const latest = list[0];
    const key = `${latest.name}:${latest.saved_at}:${list.length}`;
    box.hidden = false;
    if (key === stopFrameKey) return;
    stopFrameKey = key;
    $('#stopFrameName').textContent = latest.name;
    $('#stopFrameReason').textContent = latest.reason ? `stop reason: ${latest.reason}` : '';
    const src = `/api/report/frames/latest?t=${encodeURIComponent(latest.saved_at || '')}`;
    $('#stopFrameLink').href = src;
    $('#stopFrameThumb').src = src;
  }

  async function exportHistory(format) {
    const btn = format === 'csv' ? $('#btnHistoryCsv') : (format === 'md' ? $('#btnHistoryMd') : $('#btnHistoryJson'));
    if (btn.dataset.busy) return;
    btn.dataset.busy = '1';
    try {
      const ctrl = historyControls();
      const params = new URLSearchParams({ format });
      if (ctrl.tag) params.set('tag', ctrl.tag);
      if (ctrl.q) params.set('q', ctrl.q);
      const res = await fetch(`/api/history/export?${params.toString()}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const text = await res.text();
      const header = res.headers.get('content-disposition') || '';
      const match = /filename="?([^"\n;]+)"?/i.exec(header);
      const stamp = new Date().toISOString().replace(/[-:]/g, '').slice(0, 15).replace('T', '-');
      downloadText(match ? match[1] : `crk-history-${stamp}.${format}`, text,
        format === 'csv' ? 'text/csv' : (format === 'md' ? 'text/markdown' : 'application/json'));
      toast(`history exported (${format})`, 'ok');
    } catch (err) {
      toast(`history export failed: ${err.message}`, 'err');
    } finally {
      delete btn.dataset.busy;
    }
  }

  $('#btnHistoryCsv').addEventListener('click', () => exportHistory('csv'));
  $('#btnHistoryJson').addEventListener('click', () => exportHistory('json'));
  $('#btnHistoryMd').addEventListener('click', () => exportHistory('md'));

  function historyCopyText(shown, format) {
    const runs = shown || [];
    const rows = runs.map((run) => ({
      time: clockText(run.ended_at),
      seconds: Number(run.duration_s || 0).toFixed(1),
      taps: Number(run.taps) || 0,
      failures: Number(run.failures) || 0,
      reason: String(run.stop_reason || '').trim() || 'stopped by hand',
      tag: String(run.tag || '').trim(),
      note: String(run.note || '').trim(),
      pinned: isPinned(run),
    }));
    if (format === 'plain') {
      return ['crk wraith finished runs · ' + rows.length + ' shown']
        .concat(rows.map((row) => `${row.pinned ? '* ' : ''}${row.time} · ${row.seconds}s · ${row.taps} taps · `
          + `${row.failures} fail · ${row.reason}${row.tag ? ` #${row.tag}` : ''}${row.note ? ` — ${row.note}` : ''}`))
        .join('\n') + '\n';
    }
    const head = '| ended | duration s | taps | failures | stop reason | tag | note | pinned |';
    const rule = '| --- | --- | --- | --- | --- | --- | --- | --- |';
    const cell = (value) => String(value ?? '').replace(/\|/g, '\\|').replace(/\r?\n/g, ' ');
    const body = rows.map((row) => `| ${[row.time, row.seconds, row.taps, row.failures, row.reason, row.tag || '-', row.note || '-', row.pinned ? 'yes' : 'no'].map(cell).join(' | ')} |`);
    return [head, rule, ...body].join('\n') + '\n';
  }

  async function copyHistory(format) {
    const snap = state.snapshot;
    const history = ((snap && snap.engine && snap.engine.history) || []);
    const shown = visibleHistory(history);
    if (!shown.length) {
      toast('no runs match this filter', 'err');
      return;
    }
    const text = historyCopyText(shown, format);
    let ok = false;
    try {
      ok = await copyText(text);
    } catch (err) {
      ok = false;
    }
    toast(ok ? `copied ${shown.length} run${shown.length === 1 ? '' : 's'} (${format === 'plain' ? 'list' : 'markdown'})`
      : 'clipboard blocked — use export md', ok ? 'ok' : 'err');
  }

  function setToolsMenu(open) {
    const menu = $('#historyToolsMenu');
    const btn = $('#btnHistoryTools');
    if (!menu || !btn) return;
    menu.hidden = !open;
    btn.setAttribute('aria-expanded', open ? 'true' : 'false');
  }

  if ($('#btnHistoryTools')) $('#btnHistoryTools').addEventListener('click', () => {
    setToolsMenu($('#historyToolsMenu') ? $('#historyToolsMenu').hidden : false);
  });
  if ($('#btnHistoryCopyMd')) $('#btnHistoryCopyMd').addEventListener('click', () => copyHistory('md'));
  if ($('#btnHistoryCopyPlain')) $('#btnHistoryCopyPlain').addEventListener('click', () => copyHistory('plain'));
  document.addEventListener('click', (ev) => {
    const menu = $('#historyToolsMenu');
    if (!menu || menu.hidden) return;
    if (ev.target.closest('#historyToolsMenu') || ev.target.closest('#btnHistoryTools')) return;
    setToolsMenu(false);
  });

  const runsHolder = $('#runsBody');
  runsHolder.addEventListener('click', (ev) => {
    const pin = ev.target.closest('.run-pin');
    if (pin) {
      togglePin(pin.dataset.pin);
      const snap = state.snapshot;
      if (snap) renderRoutine(snap.engine || {}, snap.device || {});
      return;
    }
    const row = ev.target.closest('.run-row');
    if (row) selectRunRow(row.dataset.runIndex);
  });
  runsHolder.addEventListener('keydown', (ev) => {
    if (ev.key !== 'Enter' && ev.key !== ' ') return;
    const row = ev.target.closest('.run-row');
    if (!row) return;
    ev.preventDefault();
    selectRunRow(row.dataset.runIndex);
  });

  $('#btnClearHistory').addEventListener('click', async () => {
    try {
      const res = await api('/api/history', { method: 'DELETE' });
      pinnedRuns = [];
      try { localStorage.removeItem(PIN_KEY); } catch (err) { /* storage blocked */ }
      toast(res.removed ? `run history cleared (${res.removed})` : 'no finished runs to clear', 'ok');
      await pollState();
    } catch (err) {
      toast(err.message, 'err');
    }
  });

  for (const id of ['historySearch', 'historyFilter', 'historySort', 'historyTag']) {
    const el = $('#' + id);
    if (!el) continue;
    el.addEventListener(id === 'historySearch' ? 'input' : 'change', () => {
      const snap = state.snapshot;
      if (snap) renderRoutine(snap.engine || {}, snap.device || {});
    });
  }

  $('#btnClearFrames').addEventListener('click', async () => {
    try {
      const res = await api('/api/report/frames', { method: 'DELETE' });
      toast(res.removed ? `stop frames cleared (${res.removed})` : 'no stop frames to clear', 'ok');
      await pollState();
    } catch (err) {
      toast(err.message, 'err');
    }
  });

  $('#btnRunRoutine').addEventListener('click', async () => {
    if (state.routineBusy) return;
    state.routineBusy = true;
    const btn = $('#btnRunRoutine');
    btn.disabled = true;
    try {
      await api('/api/routine/run', { method: 'POST' });
      toast('routine run started', 'ok');
      await pollState();
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      state.routineBusy = false;
      if (state.snapshot) renderSnapshot();
      else btn.disabled = false;
    }
  });

  if ($('#btnRunAllRoutine')) $('#btnRunAllRoutine').addEventListener('click', async () => {
    if (state.routineAllBusy) return;
    const btn = $('#btnRunAllRoutine');
    const stopping = !!(state.snapshot && state.snapshot.routine_all && state.snapshot.routine_all.running);
    state.routineAllBusy = true;
    btn.disabled = true;
    try {
      if (stopping) {
        await api('/api/routine/all/stop', { method: 'POST', body: {} });
        toast('stopping all instances', 'ok');
      } else {
        await api('/api/routine/all', { method: 'POST', body: {} });
        toast('running routine on all instances', 'ok');
      }
      await pollState();
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      state.routineAllBusy = false;
      if (state.snapshot) renderSnapshot();
      else btn.disabled = false;
    }
  });

  /* ── template health: wiring summary without capturing a frame ── */
  async function refreshTemplateHealth(snap) {
    const box = $('#tplHealth');
    if (!box) return;
    const templates = (snap.templates || []).map((t) => `${t.name}:${t.bytes || 0}`).join(',');
    const cfg = snap.config || {};
    const refs = [cfg.stop_template || ''].concat((cfg.actions || []).flatMap((a) => [a.template || '', a.gate_template || ''])).join('|');
    const key = `${templates}::${refs}`;
    if (state.tplHealthKey === key && state.tplHealthData) {
      renderTemplateHealth(state.tplHealthData);
      renderTemplateQuality(state.tplQualityData);
      return;
    }
    if (state.tplHealthBusy) return;
    state.tplHealthBusy = true;
    try {
      const [res, quality] = await Promise.all([
        api('/api/templates/health'),
        api('/api/templates/quality').catch(() => null),
      ]);
      state.tplHealthKey = key;
      state.tplHealthData = res;
      state.tplQualityData = quality;
      renderTemplateHealth(res);
      renderTemplateQuality(quality);
    } catch (err) {
      box.hidden = false;
      box.classList.add('bad');
      box.textContent = 'template health unavailable';
    } finally {
      state.tplHealthBusy = false;
    }
  }

  function renderTemplateQuality(q) {
    const box = $('#tplQuality');
    if (!box) return;
    if (!q) { box.hidden = true; return; }
    const total = Number(q.total) || 0;
    const okCount = Number(q.ok_count) || 0;
    const flagged = Array.isArray(q.flagged) ? q.flagged : [];
    const parts = [`${okCount}/${total} ok`];
    if (flagged.length) {
      const names = flagged.slice(0, 4).map((row) => `${row.name} (${(row.issues || []).join('+')})`);
      parts.push(names.join(', ') + (flagged.length > 4 ? ` +${flagged.length - 4} more` : ''));
    }
    box.hidden = false;
    box.classList.toggle('bad', !q.ok);
    box.innerHTML = `<span class="tpl-health-label">template quality</span><span class="muted"> · ${esc(parts.join(' · '))}</span>`;
  }

  function renderTemplateHealth(h) {
    const box = $('#tplHealth');
    if (!box || !h) return;
    const missing = h.missing || [];
    const unused = h.unused || [];
    const duplicates = h.duplicates || [];
    const parts = [`${Number(h.total) || 0} stored`, `${Number(h.referenced) || 0} referenced`];
    parts.push(missing.length ? `missing ${missing.join(', ')}` : 'missing none');
    if (unused.length) parts.push(`unused ${unused.join(', ')}`);
    parts.push(duplicates.length ? `duplicates ${duplicates.map((g) => g.join(' = ')).join('; ')}` : 'duplicates none');
    box.hidden = false;
    box.classList.toggle('bad', !h.ok);
    box.innerHTML = `<span class="tpl-health-label">template health</span><span class="muted"> · ${esc(parts.join(' · '))}</span>`;
  }

  /* ── check templates: score every template on the current frame ── */
  function renderTplCheck(res) {
    const box = $('#tplCheck');
    const rows = (res && res.templates) || [];
    box.hidden = false;
    if (!rows.length) {
      box.innerHTML = '<div class="routine-empty">no templates saved yet — capture one from the live screen</div>';
      return;
    }
    const confidence = Number(res.confidence) || 0;
    box.innerHTML = '<div class="tpl-check-head"><span>templates on this frame</span>'
      + `<span class="muted">${rows.length} scored · ok ≥ ${confidence.toFixed(2)}</span></div>`
      + rows.map((r) => {
        const score = Number(r.score) || 0;
        const pct = Math.max(0, Math.min(100, score * 100)).toFixed(1);
        return `<div class="tpl-check-row"><span class="tpl-check-name" title="${esc(r.name)}">${esc(r.name)}</span>`
          + `<span class="tpl-check-bar"><i class="${r.ok ? 'ok' : 'miss'}" style="width:${pct}%"></i></span>`
          + `<span class="tpl-check-score">${score.toFixed(2)}</span>`
          + `<span class="pill ${r.ok ? 'ok' : 'err'}">${r.ok ? 'ok' : 'below'}</span></div>`;
      }).join('');
  }

  $('#btnCheckTpl').addEventListener('click', async () => {
    if (state.tplCheckBusy) return;
    state.tplCheckBusy = true;
    $('#btnCheckTpl').disabled = true;
    try {
      renderTplCheck(await api('/api/templates/check'));
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      state.tplCheckBusy = false;
      if (state.snapshot) renderSnapshot();
      else $('#btnCheckTpl').disabled = false;
    }
  });

  /* ── macros ──────────────────────────────────────────────────── */
  function macroStepText(step) {
    if (step.kind === 'swipe') return `swipe (${step.x}, ${step.y}) -> (${step.x2}, ${step.y2}) · ${step.ms} ms`;
    return `tap (${step.x}, ${step.y})`;
  }

  function renderMacroSteps() {
    const box = $('#macroSteps');
    if (!box) return;
    if (!state.macroSteps.length) {
      box.innerHTML = '<div class="macro-empty">no steps recorded yet</div>';
    } else {
      box.innerHTML = state.macroSteps.map((step, i) =>
        `<div class="macro-step"><b>${i + 1}</b><span>${esc(macroStepText(step))}</span>`
        + `<span class="muted">+${Number(step.delay_ms || 0)} ms</span></div>`).join('');
    }
    const rec = $('#macroRecState');
    if (rec) {
      rec.textContent = state.macroRecording
        ? `recording — ${state.macroSteps.length} step(s); use tap screen or swipe screen on the live screen`
        : (state.macroSteps.length
          ? `${state.macroSteps.length} step(s) ready — save them under a name`
          : 'not recording — turn on tap screen or swipe screen, then click record');
    }
    const btn = $('#btnMacroRecord');
    if (btn) {
      btn.textContent = state.macroRecording ? 'stop recording' : 'record';
      btn.classList.toggle('rec', state.macroRecording);
    }
  }

  function recordMacroStep(step) {
    if (!state.macroRecording) return;
    const now = Date.now();
    const delay = state.macroLastAt ? Math.max(0, Math.min(60000, now - state.macroLastAt)) : 0;
    state.macroLastAt = now;
    if (state.macroSteps.length >= 100) {
      toast('macro is full (100 steps)', 'err');
      return;
    }
    state.macroSteps.push({ ...step, delay_ms: delay });
    renderMacroSteps();
  }

  function renderMacros(snap) {
    const macros = snap.macros || [];
    const info = snap.macro || {};
    state.macroInfo = info;
    const select = $('#macroSelect');
    if (select) {
      const key = JSON.stringify(macros.map((m) => [m.name, m.steps]));
      if (key !== state.macroKey) {
        const keep = select.value;
        state.macroKey = key;
        select.innerHTML = macros.length
          ? macros.map((m) => `<option value="${esc(m.name)}">${esc(m.name)} · ${m.steps} steps</option>`).join('')
          : '<option value="">— no macros —</option>';
        if (macros.some((m) => m.name === keep)) select.value = keep;
      }
    }
    const pill = $('#macroPill');
    if (pill) {
      pill.textContent = info.playing ? 'playing' : info.error ? 'error' : 'idle';
      pill.className = `pill ${info.playing ? 'run' : info.error ? 'err' : ''}`;
    }
    const status = $('#macroStatus');
    if (status) {
      if (info.playing) {
        status.textContent = `playing ${info.name} — step ${info.step}/${info.total} · loop ${info.loop}/${info.loops}`;
      } else if (info.error) {
        status.textContent = `last macro failed: ${info.error}`;
      } else if (info.name) {
        status.textContent = `${info.stopped ? 'stopped' : 'done'}: ${info.name} — ${info.steps_done || 0} step(s)`;
      } else {
        status.textContent = 'idle — record a few taps or swipes, save, then play';
      }
    }
    const playBtn = $('#btnMacroPlay');
    if (playBtn) playBtn.disabled = !!info.playing || !macros.length;
    const stopBtn = $('#btnMacroStop');
    if (stopBtn) stopBtn.disabled = !info.playing;
  }

  if ($('#btnMacroRecord')) $('#btnMacroRecord').addEventListener('click', () => {
    state.macroRecording = !state.macroRecording;
    if (state.macroRecording) state.macroLastAt = Date.now();
    renderMacroSteps();
    toast(state.macroRecording ? 'recording — tap or swipe on the live screen' : 'recording stopped', 'ok');
  });

  if ($('#btnMacroClear')) $('#btnMacroClear').addEventListener('click', () => {
    state.macroSteps = [];
    state.macroLastAt = Date.now();
    renderMacroSteps();
    toast('macro steps cleared');
  });

  if ($('#btnMacroSave')) $('#btnMacroSave').addEventListener('click', async () => {
    const name = $('#macroName').value.trim() || $('#macroSelect').value;
    if (!name) { toast('type a macro name first', 'err'); $('#macroName').focus(); return; }
    if (!state.macroSteps.length) { toast('record a few steps first', 'err'); return; }
    try {
      const res = await api('/api/macros', { method: 'POST', body: { name, steps: state.macroSteps } });
      toast(`macro saved: ${res.macro.name} (${res.macro.steps} steps)`, 'ok');
      $('#macroName').value = '';
      state.macroKey = '';
      await pollState();
    } catch (err) {
      toast(err.message, 'err');
    }
  });

  if ($('#btnMacroPlay')) $('#btnMacroPlay').addEventListener('click', async () => {
    const name = $('#macroSelect').value;
    if (!name) { toast('save a macro first', 'err'); return; }
    try {
      await api(`/api/macros/${encodeURIComponent(name)}/play`, { method: 'POST', body: { loops: 1, speed: 1 } });
      toast(`playing macro ${name}`, 'ok');
      await pollState();
    } catch (err) {
      toast(err.message, 'err');
    }
  });

  if ($('#btnMacroStop')) $('#btnMacroStop').addEventListener('click', async () => {
    try {
      await api('/api/macros/stop', { method: 'POST' });
      toast('macro stopped', 'ok');
      await pollState();
    } catch (err) {
      toast(err.message, 'err');
    }
  });

  if ($('#btnMacroDelete')) $('#btnMacroDelete').addEventListener('click', async () => {
    const name = $('#macroSelect').value;
    if (!name) { toast('no macro selected', 'err'); return; }
    try {
      await api(`/api/macros/${encodeURIComponent(name)}`, { method: 'DELETE' });
      toast(`macro deleted: ${name}`, 'ok');
      state.macroKey = '';
      await pollState();
    } catch (err) {
      toast(err.message, 'err');
    }
  });

  renderMacroSteps();

  /* ── probe panel ─────────────────────────────────────────────── */
  function resetProbe() {
    state.probe = null;
    renderProbe();
  }

  function clampPct(value) {
    return Math.max(0, Math.min(100, value)).toFixed(1);
  }

  function probeRowHtml(r, index) {
    const score = Number(r.score) || 0;
    const threshold = Number(r.threshold) || 0;
    const fillPct = clampPct(score * 100);
    const thrPct = clampPct(threshold * 100);
    const badge = r.missing ? 'missing' : r.hit ? 'hit' : 'miss';
    const badgeClass = r.missing ? 'warn' : r.hit ? 'ok' : 'err';
    const fillClass = r.missing ? 'empty' : r.hit ? 'hit' : 'miss';
    const scoreText = r.missing ? 'no template' : `${score.toFixed(2)} / ${threshold.toFixed(2)}`;
    const point = r.hit && r.point
      ? (Array.isArray(r.swipe) && r.swipe.length >= 4
        ? `swipe (${r.swipe[0]}, ${r.swipe[1]}) -> (${r.swipe[2]}, ${r.swipe[3]})`
        : `tap (${r.point[0]}, ${r.point[1]})`)
      : '';
    const suggested = r.suggested != null && Number.isFinite(Number(r.suggested)) ? Number(r.suggested) : null;
    const useBtn = suggested != null
      ? `<button class="btn sm ghost probe-use" type="button" data-index="${index}" title="set the threshold for ${esc(r.name)} to ${suggested.toFixed(2)} (score ${score.toFixed(2)} minus 0.05)">use ${suggested.toFixed(2)}</button>`
      : '';
    return `<div class="probe-row${r.enabled ? '' : ' off'}">
      <div class="probe-top">
        <span class="probe-name" title="${esc(r.name)} → ${esc(r.template)}">${esc(r.name)}</span>
        <span class="pill ${badgeClass}">${badge}</span>
      </div>
      <div class="probe-bar" title="score ${score.toFixed(2)} · threshold ${threshold.toFixed(2)}">
        <i class="probe-fill ${fillClass}" style="width:${fillPct}%"></i>
        <i class="probe-thresh" style="left:${thrPct}%"></i>
      </div>
      <div class="probe-meta">
        <span class="probe-score">${esc(scoreText)}</span>
        <span class="probe-point">${esc(point)}</span>
        ${useBtn}
      </div>
    </div>`;
  }

  function renderProbe() {
    const box = $('#probeRows');
    const empty = $('#probeEmpty');
    const results = state.probe;
    if (!results || !results.length) {
      box.innerHTML = '';
      empty.textContent = results
        ? 'No actions configured to probe.'
        : 'No probe yet. Hit Probe now to score the current frame.';
      empty.hidden = false;
      return;
    }
    empty.hidden = true;
    box.innerHTML = results.map((r, i) => probeRowHtml(r, i)).join('');
  }

  $('#probeRows').addEventListener('click', (ev) => {
    const btn = ev.target.closest('.probe-use');
    if (!btn || !state.draft) return;
    const row = state.probe?.[Number(btn.dataset.index)];
    if (!row) return;
    const next = Number(row.suggested);
    if (!Number.isFinite(next)) return;
    const action = (state.draft.actions || []).find((a) => a.name === row.name);
    if (!action) {
      toast(`action ${row.name} is not in the draft`, 'err');
      return;
    }
    action.threshold = next;
    row.threshold = next;
    markDirty();
    renderDraft();
    renderProbe();
    toast(`threshold for ${action.name} set to ${next.toFixed(2)} — save config to keep it`, 'ok');
  });

  /* ── log ─────────────────────────────────────────────────────── */
  function updateLogCounts() {
    const box = $('#log');
    if (!box) return;
    const counts = { all: 0, info: 0, tap: 0, warn: 0, error: 0 };
    for (const line of box.querySelectorAll('.log-line')) {
      counts.all += 1;
      for (const level of ['info', 'tap', 'warn', 'error']) {
        if (line.classList.contains(level)) counts[level] += 1;
      }
    }
    $$('#logFilters .filter-btn').forEach((btn) => {
      let badge = btn.querySelector('.fc');
      if (!badge) {
        badge = document.createElement('span');
        badge.className = 'fc';
        btn.appendChild(badge);
      }
      badge.textContent = String(counts[btn.dataset.filter] || 0);
    });
  }

  function appendLog(events) {
    const box = $('#log');
    const stick = box.scrollTop + box.clientHeight >= box.scrollHeight - 24;
    const holder = box.querySelector('.log-empty');
    if (holder) holder.remove();
    for (const ev of events) {
      const line = document.createElement('div');
      line.className = `log-line ${ev.level}`;
      line.innerHTML = `<span class="t">${esc(ev.t)}</span><span class="m">${esc(ev.text)}</span>`;
      box.appendChild(line);
    }
    while (box.children.length > 400) box.firstElementChild.remove();
    updateLogCounts();
    applyLogSearch();
    if (stick) box.scrollTop = box.scrollHeight;
  }

  const LOG_FILTERS = ['all', 'info', 'tap', 'warn', 'error'];
  let logQuery = '';

  function applyLogSearch() {
    const box = $('#log');
    if (!box) return;
    const q = logQuery.trim().toLowerCase();
    const filter = box.dataset.filter || 'all';
    let shown = 0;
    for (const line of box.querySelectorAll('.log-line')) {
      const kindOk = filter === 'all' || line.classList.contains(filter);
      const textOk = !q || line.textContent.toLowerCase().includes(q);
      const hide = !kindOk || !textOk;
      line.classList.toggle('no-match', hide);
      if (!hide) shown += 1;
    }
    box.classList.toggle('no-match', !!q && shown === 0);
  }

  function applyLogFilter(filter) {
    const value = LOG_FILTERS.includes(filter) ? filter : 'all';
    $('#log').dataset.filter = value;
    $$('#logFilters .filter-btn').forEach((btn) => {
      const active = btn.dataset.filter === value;
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-pressed', active ? 'true' : 'false');
    });
    applyLogSearch();
  }

  $('#logFilters').addEventListener('click', (event) => {
    const btn = event.target.closest('.filter-btn');
    if (btn) applyLogFilter(btn.dataset.filter);
  });

  const logSearch = $('#logSearch');
  if (logSearch) {
    logSearch.addEventListener('input', () => {
      logQuery = logSearch.value || '';
      applyLogSearch();
    });
  }

  async function pollEvents() {
    try {
      const data = await api(`/api/events?since=${state.logCursor}`);
      if (data.events.length) appendLog(data.events);
      state.logCursor = data.cursor;
    } catch (err) {
      /* ignore */
    }
  }

  $('#btnClearLog').addEventListener('click', () => {
    const box = $('#log');
    box.innerHTML = '<div class="log-empty">log cleared</div>';
    updateLogCounts();
  });

  /* ── device + engine controls ────────────────────────────────── */
  function renderScanList(rows) {
    const box = $('#scanList');
    if (!box) return;
    if (!rows.length) {
      box.hidden = true;
      box.innerHTML = '';
      return;
    }
    box.hidden = false;
    box.innerHTML = rows.map((row) =>
      `<button class="btn sm ghost scan-pick${row.current ? ' current' : ''}" type="button" data-port="${Number(row.port)}" title="connect to port ${Number(row.port)}">${Number(row.port)}${row.current ? ' · current' : ''}</button>`
    ).join('');
  }

  function notifyGameUpdate(dev) {
    if (dev && dev.game_updated) {
      toast(`game updated to ${dev.game_version || 'a new version'} — check your templates`, 'warn');
    }
  }

  async function connectPort(port) {
    const adbInfo = await api('/api/adb');
    const dev = await api('/api/device/connect', { method: 'POST', body: { port, adb_path: adbInfo.adb_path } });
    $('#portInput').value = String(port);
    toast(`connected ${dev.serial} · ${dev.width}×${dev.height}`, 'ok');
    notifyGameUpdate(dev);
    await pollState();
    await pollEvents();
    return dev;
  }

  if ($('#scanList')) $('#scanList').addEventListener('click', async (ev) => {
    const btn = ev.target.closest('.scan-pick');
    if (!btn || btn.disabled) return;
    const port = Number(btn.dataset.port);
    btn.disabled = true;
    try {
      const dev = await connectPort(port);
      const hint = $('#scanHint');
      if (hint) {
        hint.hidden = false;
        hint.textContent = `connected to port ${port} · ${dev.width}×${dev.height}`;
      }
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      btn.disabled = false;
    }
  });

  /* ── 1.99.0: MuMu instances through MuMuManager ─────────────── */
  /* ── 1.104.0: show or hide one MuMu window from its row ──────── */
  /* ── 1.105.0: MuMu window tools (on top, fullscreen, mute) ───── */
  /* ── 1.106.0: rename an instance and check the game on each row ─ */
  /* ── 1.107.0: tile windows, hide or show all, start or close the game ─ */
  /* ── 1.108.0: start all instances, stopped-instance low CPU rows ────── */
  let mumuListData = null;
  const mumuHidden = new Set();
  const mumuToolsOpen = new Set();
  let mumuGameStates = {};
  let mumuAllHidden = false;

  function updateMumuWindowsBtn() {
    const btn = $('#btnMumuWindows');
    if (!btn) return;
    btn.textContent = mumuAllHidden ? 'show all' : 'hide all';
    btn.title = mumuAllHidden ? 'show every MuMu window with MuMuManager' : 'hide every MuMu window with MuMuManager';
  }

  function renderMumuList(data) {
    mumuListData = data || null;
    const box = $('#mumuList');
    if (!box) return;
    const rows = (data && data.instances) || [];
    if (!rows.length) {
      box.hidden = true;
      box.innerHTML = '';
      return;
    }
    const cur = state.snapshot && state.snapshot.device ? Number(state.snapshot.device.port || 0) : 0;
    box.hidden = false;
    box.innerHTML = rows.map((row) => {
      const rawName = row.name || `MuMu ${row.index}`;
      const name = esc(rawName);
      const port = Number(row.port || 0);
      const st = row.state || (row.android ? 'running' : 'stopped');
      const live = st === 'running' && port > 0;
      const label = live ? `${name} · ${port} · connect` : `${name} · ${st === 'starting' ? 'starting' : 'start'}`;
      const title = live ? `connect to ${name} on port ${port}` : `start ${name} with MuMuManager`;
      const cls = live && cur === port ? ' current' : '';
      const hidden = mumuHidden.has(String(row.index));
      const toolsOpen = mumuToolsOpen.has(String(row.index));
      const gs = mumuGameStates[String(row.index)];
      const gameLabels = { running: 'game running', stopped: 'game stopped', not_installed: 'no game' };
      const gameTitles = {
        running: `Cookie Run: Kingdom is running on ${rawName}`,
        stopped: `Cookie Run: Kingdom is installed but not running on ${rawName}`,
        not_installed: `Cookie Run: Kingdom is not installed on ${rawName}`,
      };
      const gameCls = { running: 'ok', stopped: 'warn', not_installed: '' };
      const game = gs
        ? `<span class="pill mumu-game ${gameCls[gs.state] || ''}" title="${esc(gs.error || gameTitles[gs.state] || '')}">${gameLabels[gs.state] || 'game ?'}</span>`
        : '';
      const gameBtn = gs && gs.state === 'stopped'
        ? `<button class="btn sm ghost mumu-game-start" type="button" data-index="${esc(row.index)}" data-name="${name}" aria-label="start Cookie Run: Kingdom on ${name}" title="start Cookie Run: Kingdom on ${name} with MuMuManager">▶</button>`
        : gs && gs.state === 'running'
          ? `<button class="btn sm ghost mumu-game-close" type="button" data-index="${esc(row.index)}" data-name="${name}" aria-label="close Cookie Run: Kingdom on ${name}" title="close Cookie Run: Kingdom on ${name} with MuMuManager">■</button>`
          : '';
      const rename = `<button class="btn sm icon ghost mumu-rename" type="button" data-index="${esc(row.index)}" data-name="${name}" aria-label="rename ${name}" title="rename ${name} with MuMuManager">✎</button>`;
      const win = live
        ? `<button class="btn sm ghost mumu-window" type="button" data-index="${esc(row.index)}" data-name="${name}" data-action="${hidden ? 'show' : 'hide'}" title="${hidden ? 'show' : 'hide'} ${name} with MuMuManager">${hidden ? 'show' : 'hide'}</button>`
        : '';
      const more = live
        ? `<button class="btn sm icon ghost mumu-tools-toggle" type="button" data-index="${esc(row.index)}" data-name="${name}" aria-expanded="${toolsOpen ? 'true' : 'false'}" aria-label="window tools for ${name}" title="window tools for ${name} with MuMuManager">⋯</button>`
        : '';
      const tools = live
        ? win + more
          + `<button class="btn sm icon ghost mumu-restart" type="button" data-index="${esc(row.index)}" data-name="${name}" aria-label="restart ${name}" title="restart ${name} with MuMuManager">↻</button>`
          + `<button class="btn sm icon ghost danger mumu-close" type="button" data-index="${esc(row.index)}" data-name="${name}" aria-label="close ${name}" title="close ${name} with MuMuManager">✕</button>`
        : '';
      const toolRow = live && toolsOpen
        ? `<span class="mumu-tools" data-index="${esc(row.index)}">`
          + `<button class="btn sm ghost mumu-tool" type="button" data-index="${esc(row.index)}" data-name="${name}" data-tool="top_most" title="keep ${name} on top with MuMuManager">on top</button>`
          + `<button class="btn sm ghost mumu-tool" type="button" data-index="${esc(row.index)}" data-name="${name}" data-tool="fullscreen" title="toggle fullscreen for ${name} with MuMuManager">fullscreen</button>`
          + `<button class="btn sm ghost mumu-tool" type="button" data-index="${esc(row.index)}" data-name="${name}" data-tool="volume_mute" title="mute ${name} with MuMuManager">mute</button>`
          + `<button class="btn sm ghost mumu-tool" type="button" data-index="${esc(row.index)}" data-name="${name}" data-tool="go_home" title="press Home on ${name} with MuMuManager">home</button>`
          + `<button class="btn sm ghost mumu-tool" type="button" data-index="${esc(row.index)}" data-name="${name}" data-tool="go_back" title="press Back on ${name} with MuMuManager">back</button>`
          + `<button class="btn sm ghost mumu-tool" type="button" data-index="${esc(row.index)}" data-name="${name}" data-tool="rotate" title="rotate the screen of ${name} with MuMuManager">rotate</button>`
          + `</span>`
        : '';
      return `<span class="mumu-item"><button class="btn sm ghost scan-pick mumu-pick${cls}" type="button" data-index="${esc(row.index)}" data-port="${port}" data-state="${esc(st)}" data-name="${name}" title="${title}">${label}</button>${game}${gameBtn}${rename}${tools}</span>${toolRow}`;
    }).join('');
  }

  /* ── 1.102.0: low CPU check through MuMuManager settings ─────── */
  /* ── 1.103.0: turn on low CPU tips and cap CPU from the panel ── */
  /* ── 1.108.0: stopped instances can change settings; running ones cannot ─ */
  const MUMU_CPU_NOTE = 'MuMu only saves settings while the instance is stopped — close it, turn on the tips, then start it again.';
  const MUMU_STOPPED_NOTE = 'stopped instances — settings can be changed now';
  let mumuCpuRows = [];
  let mumuCpuStoppedRows = [];

  function mumuCpuRowHtml(row, stopped) {
    const name = esc(row.name || `MuMu ${row.index}`);
    const info = row.info || {};
    const bits = [];
    if (info.performance) bits.push(`performance ${esc(info.performance)}`);
    if (info.cpu) bits.push(`cpu ${esc(info.cpu)}`);
    if (info.memory) bits.push(`mem ${esc(info.memory)} GB`);
    if (info.fps) bits.push(`fps ${esc(info.fps)}`);
    if (info.resolution) bits.push(esc(info.resolution));
    const tips = (row.checks || []).map((c) => {
      const fix = c.on ? '' : `<button class="btn sm ghost mumu-fix" type="button" data-index="${esc(row.index)}" data-key="${esc(c.key)}" data-name="${name}" title="turn on ${esc(c.label)} for ${name} with MuMuManager">turn on</button>`;
      return `<span class="mumu-tip${c.on ? ' on' : ''}" title="${c.on ? 'on' : `turn it on in MuMu settings → ${esc(c.where)}`}">${c.on ? '✓' : '✕'} ${esc(c.label)}${fix}</span>`;
    }).join('');
    const err = row.error ? `<span class="mumu-cpu-err">${esc(row.error)}</span>` : '';
    const pill = row.total ? `<span class="pill${row.score === row.total ? ' ok' : ''}">${row.score}/${row.total} tips</span>` : '';
    const fixAll = row.total && row.score < row.total
      ? `<button class="btn sm ghost mumu-fix-all" type="button" data-index="${esc(row.index)}" data-name="${name}" title="turn on every low CPU tip for ${name} with MuMuManager">turn on all</button>`
      : '';
    const sleep = `<label class="toggle mumu-sleep" data-index="${esc(row.index)}" title="stop the PC from sleeping while ${name} runs (MuMu setting prevent_sleep)"><input type="checkbox" class="mumu-prevent-sleep" data-index="${esc(row.index)}" data-name="${name}"${row.prevent_sleep ? ' checked' : ''}><span class="track"></span><span class="label">keep PC awake</span></label>`;
    let cap = `<div class="mumu-cpu-cap">${sleep}</div>`;
    if (!stopped) {
      const capValue = Number(row.cap || 100);
      const capOpts = [[100, 'no cap'], [75, '75%'], [50, '50%'], [25, '25%']]
        .map(([value, label]) => `<option value="${value}"${capValue === value ? ' selected' : ''}>${label}</option>`).join('');
      cap = `<div class="mumu-cpu-cap"><span class="muted">cpu cap</span><select class="mumu-cap" data-index="${esc(row.index)}" data-name="${name}" title="limit this instance's CPU with MuMuManager until it restarts">${capOpts}</select>${sleep}</div>`;
    }
    const kept = row.keptlive
      ? `<div class="mumu-cpu-warn"><span>background keep-alive is on — screenshot scripts can fail</span><button class="btn sm ghost mumu-keptlive-off" type="button" data-index="${esc(row.index)}" data-name="${name}" title="turn off background keep-alive for ${name} with MuMuManager">turn off</button></div>`
      : '';
    return `<div class="mumu-cpu-row"><div class="mumu-cpu-head"><b>${name}</b><span class="mumu-cpu-actions">${pill}${fixAll}</span></div>`
      + (bits.length ? `<div class="mumu-cpu-info muted">${bits.join(' · ')}</div>` : '')
      + (tips ? `<div class="mumu-cpu-tips">${tips}</div>` : '') + kept + cap + err + '</div>';
  }

  function renderMumuCpu(rows) {
    mumuCpuRows = Array.isArray(rows) ? rows : [];
    const box = $('#mumuCpu');
    if (!box) return;
    if (!mumuCpuRows.length) {
      box.hidden = true;
      box.innerHTML = '';
      renderMumuCpuStopped([]);
      return;
    }
    box.hidden = false;
    box.innerHTML = `<div class="mumu-cpu-note">${MUMU_CPU_NOTE}</div>`
      + mumuCpuRows.map((row) => mumuCpuRowHtml(row, false)).join('');
  }

  function renderMumuCpuStopped(rows) {
    mumuCpuStoppedRows = Array.isArray(rows) ? rows : [];
    const box = $('#mumuCpuStopped');
    if (!box) return;
    if (!mumuCpuStoppedRows.length) {
      box.hidden = true;
      box.innerHTML = '';
      return;
    }
    box.hidden = false;
    box.innerHTML = `<div class="mumu-cpu-note">${MUMU_STOPPED_NOTE}</div>`
      + mumuCpuStoppedRows.map((row) => mumuCpuRowHtml(row, true)).join('');
  }

  function updateMumuCpuRow(index, patch) {
    const hit = (r) => String(r.index) === String(index);
    mumuCpuRows = mumuCpuRows.map((r) => (hit(r) ? { ...r, ...patch } : r));
    mumuCpuStoppedRows = mumuCpuStoppedRows.map((r) => (hit(r) ? { ...r, ...patch } : r));
    if (mumuCpuRows.length) renderMumuCpu(mumuCpuRows);
    if (mumuCpuStoppedRows.length) renderMumuCpuStopped(mumuCpuStoppedRows);
  }

  function mumuCpuHint() {
    const on = mumuCpuRows.reduce((n, r) => n + Number(r.score || 0), 0);
    const total = mumuCpuRows.reduce((n, r) => n + Number(r.total || 0), 0);
    const hint = $('#mumuHint');
    if (hint) hint.textContent = `low CPU tips: ${on}/${total} on across ${mumuCpuRows.length} running instance(s)`;
    return { on, total };
  }

  async function waitForMumu(index, name) {
    const hint = $('#mumuHint');
    for (let i = 0; i < 10; i += 1) {
      let data = null;
      try {
        data = await api('/api/mumu/instances');
      } catch (err) {
        data = null;
      }
      if (data) {
        renderMumuList(data);
        const row = (data.instances || []).find((r) => String(r.index) === String(index));
        if (row && row.state === 'running' && Number(row.port || 0) > 0) {
          if (hint) hint.textContent = `${name} is up on port ${row.port} — click connect`;
          toast(`${name} is up on port ${row.port}`, 'ok');
          return true;
        }
      }
      if (i < 9) await new Promise((resolve) => setTimeout(resolve, 3000));
    }
    if (hint) hint.textContent = `${name} is still starting — press find MuMu again in a few seconds`;
    return false;
  }

  if ($('#btnMumuInstances')) $('#btnMumuInstances').addEventListener('click', async () => {
    const btn = $('#btnMumuInstances');
    if (btn.dataset.busy) return;
    btn.dataset.busy = '1';
    btn.disabled = true;
    const hint = $('#mumuHint');
    hint.hidden = false;
    hint.textContent = 'looking for MuMu instances…';
    try {
      const data = await api('/api/mumu/instances');
      renderMumuList(data);
      renderMumuCpu([]);
      const rows = data.instances || [];
      if (!rows.length) {
        hint.textContent = data.error ? `MuMu instances: ${data.error}` : 'no MuMu instances found';
        toast('no MuMu instances found', 'err');
        return;
      }
      const running = rows.filter((r) => r.state === 'running' && Number(r.port || 0) > 0).length;
      hint.textContent = `found ${rows.length} MuMu instance(s) · ${running} running${data.demo ? ' · demo' : ''}`;
      toast(`found ${rows.length} MuMu instance(s)`, 'ok');
    } catch (err) {
      hint.textContent = `MuMu instances failed: ${err.message}`;
      toast(`MuMu instances failed: ${err.message}`, 'err');
    } finally {
      delete btn.dataset.busy;
      btn.disabled = false;
    }
  });

  if ($('#btnMumuStartAll')) $('#btnMumuStartAll').addEventListener('click', async () => {
    const btn = $('#btnMumuStartAll');
    if (btn.dataset.busy) return;
    btn.dataset.busy = '1';
    btn.disabled = true;
    const hint = $('#mumuHint');
    hint.hidden = false;
    hint.textContent = 'starting all MuMu instances…';
    try {
      await api('/api/mumu/start-all', { method: 'POST', body: {} });
      const line = 'starting all MuMu instances';
      hint.textContent = line;
      toast(line, 'ok');
      mumuGameStates = {};
      const data = await api('/api/mumu/instances');
      renderMumuList(data);
    } catch (err) {
      hint.textContent = `could not start all MuMu instances: ${err.message}`;
      toast(`could not start all MuMu instances: ${err.message}`, 'err');
    } finally {
      delete btn.dataset.busy;
      btn.disabled = false;
    }
  });

  if ($('#btnMumuCpu')) $('#btnMumuCpu').addEventListener('click', async () => {
    const btn = $('#btnMumuCpu');
    if (btn.dataset.busy) return;
    btn.dataset.busy = '1';
    btn.disabled = true;
    const hint = $('#mumuHint');
    hint.hidden = false;
    hint.textContent = 'reading MuMu settings…';
    try {
      const data = await api('/api/mumu/instances');
      renderMumuList(data);
      const all = data.instances || [];
      const running = all.filter((r) => r.state === 'running');
      const stopped = all.filter((r) => r.state !== 'running');
      const readRows = (list) => Promise.all(list.map(async (r) => {
        const name = r.name || `MuMu ${r.index}`;
        try {
          const res = await api(`/api/mumu/settings?index=${encodeURIComponent(r.index)}`);
          return { ...res, name };
        } catch (err) {
          return { index: r.index, name, checks: [], score: 0, total: 0, info: {}, error: err.message };
        }
      }));
      const stoppedRows = await readRows(stopped);
      if (!running.length) {
        renderMumuCpu([]);
        renderMumuCpuStopped(stoppedRows);
        hint.textContent = data.error ? `MuMu instances: ${data.error}`
          : (stoppedRows.length ? 'no running MuMu instance to check — stopped instances are listed below'
            : 'no running MuMu instance to check');
        toast('no running MuMu instance to check', 'err');
        return;
      }
      const rows = await readRows(running);
      renderMumuCpu(rows);
      renderMumuCpuStopped(stoppedRows);
      const { on, total } = mumuCpuHint();
      toast(`low CPU tips: ${on}/${total} on`, on === total ? 'ok' : 'err');
    } catch (err) {
      hint.textContent = `low CPU check failed: ${err.message}`;
      toast(`low CPU check failed: ${err.message}`, 'err');
    } finally {
      delete btn.dataset.busy;
      btn.disabled = false;
    }
  });

  if ($('#btnMumuGame')) $('#btnMumuGame').addEventListener('click', async () => {
    const btn = $('#btnMumuGame');
    if (btn.dataset.busy) return;
    btn.dataset.busy = '1';
    btn.disabled = true;
    const hint = $('#mumuHint');
    hint.hidden = false;
    hint.textContent = 'checking the game on each MuMu instance…';
    try {
      const data = await api('/api/mumu/instances');
      const rows = data.instances || [];
      if (!rows.length) {
        renderMumuList(data);
        hint.textContent = data.error ? `MuMu instances: ${data.error}` : 'no MuMu instances to check';
        toast('no MuMu instances to check', 'err');
        return;
      }
      const results = await Promise.all(rows.map(async (r) => {
        try {
          const res = await api(`/api/mumu/app?index=${encodeURIComponent(r.index)}`);
          return { index: String(r.index), state: res.state || '', error: res.error || '' };
        } catch (err) {
          return { index: String(r.index), state: '', error: err.message };
        }
      }));
      mumuGameStates = {};
      results.forEach((res) => { mumuGameStates[res.index] = { state: res.state, error: res.error }; });
      renderMumuList(data);
      const running = results.filter((r) => r.state === 'running').length;
      const line = `game running on ${running} of ${results.length} instance(s)`;
      hint.textContent = line;
      toast(line, running ? 'ok' : 'err');
    } catch (err) {
      hint.textContent = `check game failed: ${err.message}`;
      toast(`check game failed: ${err.message}`, 'err');
    } finally {
      delete btn.dataset.busy;
      btn.disabled = false;
    }
  });

  if ($('#btnMumuTile')) $('#btnMumuTile').addEventListener('click', async () => {
    const btn = $('#btnMumuTile');
    if (btn.dataset.busy) return;
    btn.dataset.busy = '1';
    btn.disabled = true;
    const hint = $('#mumuHint');
    hint.hidden = false;
    hint.textContent = 'tiling MuMu windows…';
    try {
      const res = await api('/api/mumu/tile', { method: 'POST', body: {} });
      const n = Number(res.tiled || 0);
      const screen = res.screen || [1920, 1080];
      const line = `tiled ${n} window(s)`;
      const warnings = Array.isArray(res.warnings) ? res.warnings : [];
      if (warnings.length) {
        const names = warnings.map((row) => row.name).join(', ');
        hint.textContent = `${line} on ${screen[0]}×${screen[1]} — window size is not fixed on ${names}`;
        hint.title = 'turn on fixed window size in MuMu settings: display → window position and size';
        toast(`${line} — window size is not fixed on ${names}`, 'warn');
      } else {
        hint.textContent = `${line} on ${screen[0]}×${screen[1]}`;
        hint.title = '';
        toast(line, 'ok');
      }
    } catch (err) {
      hint.textContent = `could not tile MuMu windows: ${err.message}`;
      toast(`could not tile MuMu windows: ${err.message}`, 'err');
    } finally {
      delete btn.dataset.busy;
      btn.disabled = false;
    }
  });

  if ($('#btnMumuWindows')) $('#btnMumuWindows').addEventListener('click', async () => {
    const btn = $('#btnMumuWindows');
    if (btn.dataset.busy) return;
    btn.dataset.busy = '1';
    btn.disabled = true;
    const action = mumuAllHidden ? 'show' : 'hide';
    const hint = $('#mumuHint');
    hint.hidden = false;
    hint.textContent = `${action === 'hide' ? 'hiding' : 'showing'} all MuMu windows…`;
    try {
      await api('/api/mumu/windows', { method: 'POST', body: { action } });
      mumuAllHidden = action === 'hide';
      if (action === 'hide') {
        ((mumuListData && mumuListData.instances) || []).forEach((row) => {
          if (row.state === 'running') mumuHidden.add(String(row.index));
        });
      } else {
        mumuHidden.clear();
      }
      updateMumuWindowsBtn();
      renderMumuList(mumuListData);
      const line = action === 'hide' ? 'hiding all MuMu windows' : 'showing all MuMu windows';
      hint.textContent = line;
      toast(line, 'ok');
    } catch (err) {
      hint.textContent = `could not ${action} all MuMu windows: ${err.message}`;
      toast(`could not ${action} all MuMu windows: ${err.message}`, 'err');
    } finally {
      delete btn.dataset.busy;
      btn.disabled = false;
    }
  });

  async function onMumuCpuClick(ev) {
    const kept = ev.target.closest('.mumu-keptlive-off');
    if (kept && !kept.disabled) {
      const index = kept.dataset.index;
      const name = kept.dataset.name || `instance ${index}`;
      const hint = $('#mumuHint');
      kept.disabled = true;
      try {
        await api('/api/mumu/setting', { method: 'POST', body: { index: Number(index), key: 'app_keptlive', value: 'false' } });
        updateMumuCpuRow(index, { keptlive: false });
        const line = `background keep-alive off for ${name}`;
        hint.textContent = line;
        toast(line, 'ok');
      } catch (err) {
        hint.textContent = `could not turn off background keep-alive for ${name}: ${err.message}`;
        toast(`could not turn off background keep-alive for ${name}: ${err.message}`, 'err');
      } finally {
        kept.disabled = false;
      }
      return;
    }
    const btn = ev.target.closest('.mumu-fix, .mumu-fix-all');
    if (!btn || btn.disabled) return;
    const index = btn.dataset.index;
    const name = btn.dataset.name || `instance ${index}`;
    const key = btn.dataset.key || '';
    const hint = $('#mumuHint');
    btn.disabled = true;
    hint.textContent = `turning on low CPU tips for ${name}…`;
    try {
      const body = key ? { index: Number(index), keys: [key] } : { index: Number(index) };
      const res = await api('/api/mumu/cpu', { method: 'POST', body });
      const row = mumuCpuRows.concat(mumuCpuStoppedRows).find((r) => String(r.index) === String(index));
      const merged = { ...(row || {}), ...res, name: (row && row.name) || name };
      updateMumuCpuRow(index, merged);
      const { on, total } = mumuCpuHint();
      const applied = (res.applied || []).length;
      const runningRow = mumuCpuRows.some((r) => String(r.index) === String(index));
      if (res.failed && res.failed.length) {
        toast(`turned on ${applied} tip(s), ${res.failed.length} failed for ${name}`, 'err');
      } else if (runningRow && on === total) {
        toast(`low CPU tips: ${on}/${total} on`, 'ok');
      } else {
        toast(`turned on ${applied} tip(s) for ${name}`, 'ok');
      }
    } catch (err) {
      hint.textContent = `could not turn on low CPU tips for ${name}: ${err.message}`;
      toast(`could not turn on low CPU tips for ${name}: ${err.message}`, 'err');
    } finally {
      btn.disabled = false;
    }
  }

  async function onMumuCpuChange(ev) {
    const sleep = ev.target.closest('.mumu-prevent-sleep');
    if (sleep) {
      const index = sleep.dataset.index;
      const name = sleep.dataset.name || `instance ${index}`;
      const on = sleep.checked;
      const hint = $('#mumuHint');
      sleep.disabled = true;
      try {
        await api('/api/mumu/setting', { method: 'POST', body: { index: Number(index), key: 'prevent_sleep', value: on ? 'true' : 'false' } });
        updateMumuCpuRow(index, { prevent_sleep: on });
        const line = on ? `keep PC awake: on for ${name}` : `keep PC awake: off for ${name}`;
        hint.textContent = line;
        toast(line, 'ok');
      } catch (err) {
        sleep.checked = !on;
        hint.textContent = `could not change keep PC awake for ${name}: ${err.message}`;
        toast(`could not change keep PC awake for ${name}: ${err.message}`, 'err');
      } finally {
        sleep.disabled = false;
      }
      return;
    }
    const sel = ev.target.closest('.mumu-cap');
    if (!sel) return;
    const index = sel.dataset.index;
    const name = sel.dataset.name || `instance ${index}`;
    const percent = Number(sel.value || 100);
    const hint = $('#mumuHint');
    sel.disabled = true;
    try {
      await api('/api/mumu/cap', { method: 'POST', body: { index: Number(index), percent } });
      updateMumuCpuRow(index, { cap: percent });
      const line = percent >= 100 ? `cpu cap off for ${name}` : `cpu cap ${percent}% for ${name}`;
      hint.textContent = line;
      toast(line, 'ok');
    } catch (err) {
      hint.textContent = `could not cap CPU for ${name}: ${err.message}`;
      toast(`could not cap CPU for ${name}: ${err.message}`, 'err');
    } finally {
      sel.disabled = false;
    }
  }

  for (const box of [$('#mumuCpu'), $('#mumuCpuStopped')]) {
    if (!box) continue;
    box.addEventListener('click', onMumuCpuClick);
    box.addEventListener('change', onMumuCpuChange);
  }

  if ($('#mumuList')) $('#mumuList').addEventListener('click', async (ev) => {
    const gameBtn = ev.target.closest('.mumu-game-start, .mumu-game-close');
    if (gameBtn && !gameBtn.disabled) {
      const index = gameBtn.dataset.index;
      const name = gameBtn.dataset.name || `instance ${index}`;
      const action = gameBtn.classList.contains('mumu-game-start') ? 'launch' : 'close';
      const hint = $('#mumuHint');
      gameBtn.disabled = true;
      hint.textContent = `${action === 'launch' ? 'starting' : 'closing'} the game on ${name}…`;
      try {
        const res = await api('/api/mumu/app', { method: 'POST', body: { index: Number(index), action } });
        mumuGameStates[String(index)] = { state: res.state || (action === 'launch' ? 'running' : 'stopped'), error: '' };
        renderMumuList(mumuListData);
        const line = action === 'launch' ? `game started on ${name}` : `game closed on ${name}`;
        hint.textContent = line;
        toast(line, 'ok');
      } catch (err) {
        hint.textContent = `could not ${action === 'launch' ? 'start' : 'close'} the game on ${name}: ${err.message}`;
        toast(`could not ${action === 'launch' ? 'start' : 'close'} the game on ${name}: ${err.message}`, 'err');
      } finally {
        gameBtn.disabled = false;
      }
      return;
    }
    const rename = ev.target.closest('.mumu-rename');
    if (rename && !rename.disabled) {
      const index = rename.dataset.index;
      const name = rename.dataset.name || `instance ${index}`;
      const next = window.prompt(`New name for ${name}`, name);
      if (next === null) return;
      const clean = next.trim();
      if (!clean) {
        toast('name is empty', 'err');
        return;
      }
      const hint = $('#mumuHint');
      rename.disabled = true;
      try {
        const res = await api('/api/mumu/rename', { method: 'POST', body: { index: Number(index), name: clean } });
        const line = `renamed to ${res.name}`;
        hint.textContent = line;
        toast(line, 'ok');
        updateMumuCpuRow(index, { name: res.name });
        const data = await api('/api/mumu/instances');
        renderMumuList(data);
      } catch (err) {
        hint.textContent = `could not rename ${name}: ${err.message}`;
        toast(`could not rename ${name}: ${err.message}`, 'err');
      } finally {
        rename.disabled = false;
      }
      return;
    }
    const toolsToggle = ev.target.closest('.mumu-tools-toggle');
    if (toolsToggle && !toolsToggle.disabled) {
      const index = String(toolsToggle.dataset.index);
      if (mumuToolsOpen.has(index)) mumuToolsOpen.delete(index);
      else mumuToolsOpen.add(index);
      renderMumuList(mumuListData);
      return;
    }
    const toolBtn = ev.target.closest('.mumu-tool');
    if (toolBtn && !toolBtn.disabled) {
      const index = toolBtn.dataset.index;
      const name = toolBtn.dataset.name || `instance ${index}`;
      const tool = toolBtn.dataset.tool || 'top_most';
      const labels = { top_most: 'on top', fullscreen: 'fullscreen', volume_mute: 'mute', go_home: 'home', go_back: 'back', rotate: 'rotate' };
      const label = labels[tool] || tool;
      const hint = $('#mumuHint');
      toolBtn.disabled = true;
      try {
        await api('/api/mumu/tool', { method: 'POST', body: { index: Number(index), name: tool } });
        const line = `${label}: ${name}`;
        hint.textContent = line;
        toast(line, 'ok');
      } catch (err) {
        hint.textContent = `could not run ${label} on ${name}: ${err.message}`;
        toast(`could not run ${label} on ${name}: ${err.message}`, 'err');
      } finally {
        toolBtn.disabled = false;
      }
      return;
    }
    const win = ev.target.closest('.mumu-window');
    if (win && !win.disabled) {
      const index = win.dataset.index;
      const name = win.dataset.name || `instance ${index}`;
      const action = win.dataset.action === 'show' ? 'show' : 'hide';
      const hint = $('#mumuHint');
      win.disabled = true;
      try {
        await api('/api/mumu/window', { method: 'POST', body: { index: Number(index), action } });
        if (action === 'hide') mumuHidden.add(String(index));
        else mumuHidden.delete(String(index));
        renderMumuList(mumuListData);
        const line = action === 'hide' ? `hiding ${name}` : `showing ${name}`;
        hint.textContent = line;
        toast(line, 'ok');
      } catch (err) {
        hint.textContent = `could not ${action} ${name}: ${err.message}`;
        toast(`could not ${action} ${name}: ${err.message}`, 'err');
      } finally {
        win.disabled = false;
      }
      return;
    }
    const restart = ev.target.closest('.mumu-restart');
    if (restart && !restart.disabled) {
      const index = restart.dataset.index;
      const name = restart.dataset.name || `instance ${index}`;
      const hint = $('#mumuHint');
      restart.disabled = true;
      hint.textContent = `restarting ${name}…`;
      try {
        await api('/api/mumu/restart', { method: 'POST', body: { index: Number(index) } });
        mumuHidden.delete(String(index));
        delete mumuGameStates[String(index)];
        toast(`restarting ${name}`, 'ok');
        await waitForMumu(index, name);
      } catch (err) {
        hint.textContent = `could not restart ${name}: ${err.message}`;
        toast(`could not restart ${name}: ${err.message}`, 'err');
      } finally {
        restart.disabled = false;
      }
      return;
    }
    const close = ev.target.closest('.mumu-close');
    if (close && !close.disabled) {
      const index = close.dataset.index;
      const name = close.dataset.name || `instance ${index}`;
      const hint = $('#mumuHint');
      close.disabled = true;
      hint.textContent = `closing ${name}…`;
      try {
        await api('/api/mumu/shutdown', { method: 'POST', body: { index: Number(index) } });
        mumuHidden.delete(String(index));
        delete mumuGameStates[String(index)];
        toast(`closed ${name}`, 'ok');
        const data = await api('/api/mumu/instances');
        renderMumuList(data);
        renderMumuCpu([]);
        hint.textContent = `closed ${name} — press start to open it again`;
      } catch (err) {
        hint.textContent = `could not close ${name}: ${err.message}`;
        toast(`could not close ${name}: ${err.message}`, 'err');
      } finally {
        close.disabled = false;
      }
      return;
    }
    const btn = ev.target.closest('.mumu-pick');
    if (!btn || btn.disabled) return;
    const index = btn.dataset.index;
    const port = Number(btn.dataset.port || 0);
    const name = btn.dataset.name || `instance ${index}`;
    const hint = $('#mumuHint');
    if (btn.dataset.state === 'running' && port > 0) {
      btn.disabled = true;
      try {
        const dev = await connectPort(port);
        hint.textContent = `${name} connected on port ${port} · ${dev.width}×${dev.height}`;
      } catch (err) {
        hint.textContent = `could not connect ${name}: ${err.message}`;
        toast(err.message, 'err');
      } finally {
        btn.disabled = false;
      }
      return;
    }
    btn.disabled = true;
    hint.textContent = `starting ${name}…`;
    try {
      await api('/api/mumu/launch', { method: 'POST', body: { index: Number(index) } });
      mumuHidden.delete(String(index));
      delete mumuGameStates[String(index)];
      toast(`starting ${name}`, 'ok');
      await waitForMumu(index, name);
    } catch (err) {
      hint.textContent = `could not start ${name}: ${err.message}`;
      toast(`could not start ${name}: ${err.message}`, 'err');
    } finally {
      btn.disabled = false;
    }
  });

  $('#btnScanPorts').addEventListener('click', async () => {
    const btn = $('#btnScanPorts');
    if (btn.dataset.busy) return;
    btn.dataset.busy = '1';
    const hint = $('#scanHint');
    btn.disabled = true;
    hint.hidden = false;
    hint.textContent = 'scanning ports 16384-16415, 7555, 5555, 21503…';
    const started = performance.now();
    try {
      const data = await api('/api/devices');
      const rows = data.devices || [];
      const secs = ((performance.now() - started) / 1000).toFixed(1);
      renderScanList(rows);
      if (!rows.length) {
        hint.textContent = `no emulator answered in ${secs}s — start MuMu and enable ADB debugging`;
        toast('no emulator found', 'err');
        return;
      }
      const first = rows[0];
      $('#portInput').value = String(first.port);
      hint.textContent = `found ${rows.length} emulator(s) in ${secs}s: ` + rows.map((row) => `${row.port} (${row.state})`).join(', ');
      toast(`found emulator on port ${first.port}`, 'ok');
    } catch (err) {
      hint.textContent = `scan failed: ${err.message}`;
      toast(`scan failed: ${err.message}`, 'err');
    } finally {
      delete btn.dataset.busy;
      btn.disabled = false;
    }
  });

  $('#btnAutoConnect').addEventListener('click', async () => {
    const btn = $('#btnAutoConnect');
    if (btn.dataset.busy) return;
    btn.dataset.busy = '1';
    btn.disabled = true;
    const hint = $('#scanHint');
    hint.hidden = false;
    hint.textContent = 'scanning for an emulator to connect…';
    try {
      const data = await api('/api/devices');
      const rows = data.devices || [];
      renderScanList(rows);
      if (!rows.length) {
        hint.textContent = 'no emulator answered — start MuMu and enable ADB debugging';
        toast('no emulator found', 'err');
        return;
      }
      const pick = rows.find((row) => !row.current) || rows[0];
      hint.textContent = `connecting to port ${pick.port}…`;
      const adbInfo = await api('/api/adb');
      const dev = await api('/api/device/connect', {
        method: 'POST', body: { port: pick.port, adb_path: adbInfo.adb_path } });
      $('#portInput').value = String(pick.port);
      hint.textContent = `connected to port ${pick.port} · ${dev.width}×${dev.height}`;
      toast(`connected ${dev.serial} · ${dev.width}×${dev.height}`, 'ok');
      notifyGameUpdate(dev);
      await pollState();
      await pollEvents();
    } catch (err) {
      hint.textContent = `auto connect failed: ${err.message}`;
      toast(`auto connect failed: ${err.message}`, 'err');
    } finally {
      delete btn.dataset.busy;
      btn.disabled = false;
    }
  });

  if ($('#btnEmptyConnect')) $('#btnEmptyConnect').addEventListener('click', () => $('#btnAutoConnect').click());

  $('#btnConnect').addEventListener('click', async () => {
    const raw = $('#portInput').value.trim();
    const port = raw ? Number(raw) : null;
    const btn = $('#btnConnect');
    btn.disabled = true;
    btn.textContent = 'Connecting…';
    try {
      const adbInfo = await api('/api/adb');
      const dev = await api('/api/device/connect', { method: 'POST', body: { port, adb_path: adbInfo.adb_path } });
      toast(`connected ${dev.serial} · ${dev.width}×${dev.height}`, 'ok');
      notifyGameUpdate(dev);
      await pollState();
      await pollEvents();
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      btn.disabled = false;
      btn.textContent = 'Connect';
    }
  });

  $('#btnStart').addEventListener('click', async () => {
    try {
      await api('/api/engine/start', { method: 'POST', body: { dry: $('#dryToggle').checked } });
      await pollState();
    } catch (err) {
      toast(err.message, 'err');
    }
  });

  $('#btnStop').addEventListener('click', async () => {
    try {
      await api('/api/engine/stop', { method: 'POST' });
      await pollState();
    } catch (err) {
      toast(err.message, 'err');
    }
  });

  $('#dryToggle').addEventListener('change', async () => {
    const running = state.snapshot && state.snapshot.engine && state.snapshot.engine.running;
    if (!running) return;
    try {
      await api('/api/engine/stop', { method: 'POST' });
      await api('/api/engine/start', { method: 'POST', body: { dry: $('#dryToggle').checked } });
      await pollState();
    } catch (err) {
      toast(err.message, 'err');
    }
  });

  async function toggleEngine() {
    const snap = state.snapshot;
    if (!snap) return;
    const running = !!(snap.engine && snap.engine.running);
    try {
      if (running) {
        await api('/api/engine/stop', { method: 'POST' });
      } else {
        if (!snap.device.connected) {
          toast('no device connected', 'err');
          return;
        }
        await api('/api/engine/start', { method: 'POST', body: { dry: $('#dryToggle').checked } });
      }
      await pollState();
    } catch (err) {
      toast(err.message, 'err');
    }
  }

  $('#btnPause').addEventListener('click', async () => {
    if (state.pauseBusy) return;
    const btn = $('#btnPause');
    const eng = state.snapshot && state.snapshot.engine;
    const next = !(eng && eng.paused_manual);
    state.pauseBusy = true;
    btn.disabled = true;
    try {
      const res = await api('/api/engine/pause', { method: 'POST', body: { paused: next } });
      toast(res.paused_manual ? 'engine paused' : 'engine resumed', 'ok');
      await pollState();
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      state.pauseBusy = false;
      if (state.snapshot) renderSnapshot();
      else btn.disabled = true;
    }
  });

  $('#btnFinish').addEventListener('click', async () => {
    if (state.finishBusy) return;
    const btn = $('#btnFinish');
    const eng = state.snapshot && state.snapshot.engine;
    const next = !(eng && eng.finishing);
    state.finishBusy = true;
    btn.disabled = true;
    try {
      const res = await api('/api/engine/finish', { method: 'POST', body: { on: next } });
      toast(res.finishing ? 'engine will stop after this run' : 'finish cancelled — auto-restart stays on', 'ok');
      await pollState();
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      state.finishBusy = false;
      if (state.snapshot) renderSnapshot();
      else btn.disabled = true;
    }
  });

  $('#btnResetStats').addEventListener('click', async () => {
    if (state.resetBusy) return;
    state.resetBusy = true;
    $('#btnResetStats').disabled = true;
    try {
      await api('/api/engine/reset', { method: 'POST' });
      toast('counters reset', 'ok');
      await pollState();
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      state.resetBusy = false;
      $('#btnResetStats').disabled = !(state.snapshot && state.snapshot.device.connected);
    }
  });

  $('#btnProbe').addEventListener('click', async () => {
    const btn = $('#btnProbe');
    const label = btn.textContent;
    state.probeBusy = true;
    btn.disabled = true;
    btn.textContent = 'Probing…';
    try {
      const data = await api('/api/probe', { method: 'POST' });
      state.probe = data.results || [];
      renderProbe();
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      state.probeBusy = false;
      btn.textContent = label;
      btn.disabled = !(state.snapshot && state.snapshot.device.connected);
    }
  });

  /* ── template capture, tap screen and point pickers ──────────── */
  function canvasMode() {
    if (state.roiDraw) return 'roi';
    if (state.pickDraw) return 'pick';
    if (state.tapMode) return 'tap';
    if (state.swipeMode) return 'swipe';
    if (state.cropMode) return 'crop';
    return '';
  }

  function modeName() {
    return state.roiDraw?.name || state.pickDraw?.name || '';
  }

  function modeHint(mode) {
    if (mode === 'roi') return `Drag a box around the button for ${modeName()} · Esc cancels`;
    if (mode === 'pick') return `Click the tap point for ${modeName()} · Esc cancels`;
    if (mode === 'tap') return 'Click the screen to tap · Esc cancels';
    if (mode === 'swipe') return 'Drag on the screen to swipe · Esc cancels';
    if (mode === 'crop') {
      return state.cropFromFrame ? 'Drag a box on the stop frame · Esc cancels' : 'Drag a box around the button · Esc cancels';
    }
    return '';
  }

  function cropStateText() {
    const mode = canvasMode();
    if (!mode) return '';
    if (mode === 'roi') return `roi mode — drag a box around the button for ${modeName()} (Esc cancels)`;
    if (mode === 'pick') return `pick mode — click the tap point for ${modeName()} (Esc cancels)`;
    if (mode === 'tap') return 'tap mode — click the screen to tap (Esc cancels)';
    if (mode === 'swipe') return 'swipe mode — drag on the screen to swipe (Esc cancels)';
    return state.cropFromFrame ? 'crop mode — drag a box on the stop frame' : 'crop mode — drag a box on the frame';
  }

  function setCoordsText(text) {
    const el = $('#previewCoords');
    if (el) el.textContent = text || '';
  }

  function setCanvasUi() {
    const mode = canvasMode();
    const on = !!mode;
    cropCanvas.classList.toggle('on', on);
    cropCanvas.classList.toggle('tap-on', mode === 'tap' || mode === 'swipe');
    $('#previewHint').classList.toggle('show', on);
    if (on) $('#previewHint').textContent = modeHint(mode);
    const capLabel = $('#btnCaptureLabel');
    if (capLabel) capLabel.textContent = state.roiDraw
      ? 'Cancel roi'
      : state.cropMode ? 'Cancel capture' : 'Capture template';
    const tapBtn = $('#btnTapMode');
    if (tapBtn) tapBtn.textContent = state.tapMode ? 'Cancel tap' : 'Tap screen';
    const swipeBtn = $('#btnSwipeMode');
    if (swipeBtn) swipeBtn.textContent = state.swipeMode ? 'Cancel swipe' : 'Swipe screen';
    $('#captureState').textContent = cropStateText();
    if (!on) setCoordsText('');
  }

  function drawTapMark(mark) {
    const { x, y } = mark;
    cropCtx.strokeStyle = '#ffb347';
    cropCtx.lineWidth = 2;
    cropCtx.beginPath();
    cropCtx.arc(x, y, 14, 0, Math.PI * 2);
    cropCtx.stroke();
    cropCtx.beginPath();
    cropCtx.moveTo(x - 20, y); cropCtx.lineTo(x + 20, y);
    cropCtx.moveTo(x, y - 20); cropCtx.lineTo(x, y + 20);
    cropCtx.stroke();
  }

  function drawSwipeMark(mark) {
    const { x1, y1, x2, y2 } = mark;
    cropCtx.strokeStyle = '#ffb347';
    cropCtx.fillStyle = '#ffb347';
    cropCtx.lineWidth = 2;
    cropCtx.beginPath();
    cropCtx.moveTo(x1, y1);
    cropCtx.lineTo(x2, y2);
    cropCtx.stroke();
    cropCtx.beginPath();
    cropCtx.arc(x1, y1, 6, 0, Math.PI * 2);
    cropCtx.stroke();
    const angle = Math.atan2(y2 - y1, x2 - x1);
    const head = 14;
    cropCtx.beginPath();
    cropCtx.moveTo(x2, y2);
    cropCtx.lineTo(x2 - head * Math.cos(angle - 0.5), y2 - head * Math.sin(angle - 0.5));
    cropCtx.lineTo(x2 - head * Math.cos(angle + 0.5), y2 - head * Math.sin(angle + 0.5));
    cropCtx.closePath();
    cropCtx.fill();
  }

  function redrawCrop() {
    cropCtx.clearRect(0, 0, cropCanvas.width, cropCanvas.height);
    if (state.tapMode) {
      // tap mode keeps the canvas clear so the live feed shows through
      if (state.tapMark) drawTapMark(state.tapMark);
      return;
    }
    if (state.swipeMode) {
      if (state.swipeMark) drawSwipeMark(state.swipeMark);
      if (state.swipeDrag) {
        drawSwipeMark({ x1: state.swipeDrag.x0, y1: state.swipeDrag.y0, x2: state.swipeDrag.x1, y2: state.swipeDrag.y1 });
      }
      return;
    }
    if (!state.cropSource) return;
    cropCtx.drawImage(state.cropSource, 0, 0);
    if (!state.crop) return;
    const { x0, y0, x1, y1 } = state.crop;
    const x = Math.min(x0, x1), y = Math.min(y0, y1);
    const w = Math.abs(x1 - x0), h = Math.abs(y1 - y0);
    cropCtx.fillStyle = 'rgba(6, 9, 13, 0.62)';
    cropCtx.fillRect(0, 0, cropCanvas.width, cropCanvas.height);
    cropCtx.drawImage(state.cropSource, x, y, w, h, x, y, w, h);
    cropCtx.strokeStyle = '#ffb347';
    cropCtx.lineWidth = 2;
    cropCtx.strokeRect(x + 1, y + 1, Math.max(0, w - 2), Math.max(0, h - 2));
  }

  function eventToCanvas(ev) {
    const rect = cropCanvas.getBoundingClientRect();
    return {
      x: Math.max(0, Math.min(cropCanvas.width - 1, Math.round((ev.clientX - rect.left) * (cropCanvas.width / rect.width)))),
      y: Math.max(0, Math.min(cropCanvas.height - 1, Math.round((ev.clientY - rect.top) * (cropCanvas.height / rect.height)))),
    };
  }

  function exitCanvas() {
    state.roiDraw = null;
    state.pickDraw = null;
    state.tapMode = false;
    state.swipeMode = false;
    state.cropMode = false;
    state.cropFromFrame = false;
    state.crop = null;
    state.drag = null;
    state.tapMark = null;
    state.swipeMark = null;
    state.swipeDrag = null;
    state.cropSource?.close?.();
    state.cropSource = null;
    cropCtx.clearRect(0, 0, cropCanvas.width, cropCanvas.height);
    setCanvasUi();
  }

  // one frame fetch shared by template capture, ROI drawing, point picking and tap mode
  async function loadFrame() {
    const res = await fetch(`/api/frame?t=${Date.now()}`);
    if (!res.ok) {
      let detail = '';
      try {
        const body = await res.json();
        detail = body && body.detail ? String(body.detail) : '';
      } catch (err) { /* not json */ }
      throw new Error(detail || 'no frame — is the device connected?');
    }
    const bitmap = await createImageBitmap(await res.blob());
    state.cropSource = bitmap;
    cropCanvas.width = bitmap.width;
    cropCanvas.height = bitmap.height;
    state.crop = null;
    state.drag = null;
    redrawCrop();
    return bitmap;
  }

  async function startCapture() {
    const nameField = $('#tplName');
    const name = nameField.value.trim();
    if (!name) {
      toast('Type a template name first', 'err');
      nameField.focus();
      return;
    }
    exitCanvas();
    try {
      await loadFrame();
      state.cropMode = true;
      state.cropFromFrame = false;
      redrawCrop();
      setCanvasUi();
    } catch (err) {
      toast(err.message, 'err');
    }
  }

  async function startRoiDraw(action, index) {
    exitCanvas();
    try {
      // stable handle: the draft gets swapped/rebuilt while the draw is armed
      state.roiDraw = { index, name: action.name };
      await loadFrame();
      setCanvasUi();
      setView('control');
      toast(`roi mode — drag a box around the button for ${action.name} (Esc cancels)`);
    } catch (err) {
      state.roiDraw = null;
      setCanvasUi();
      toast(err.message, 'err');
    }
  }

  async function startTapMode() {
    exitCanvas();
    try {
      await loadFrame();
      state.tapMode = true;
      redrawCrop();
      setCanvasUi();
      toast('tap mode — click the screen to tap (Esc cancels)');
    } catch (err) {
      state.tapMode = false;
      setCanvasUi();
      toast(err.message, 'err');
    }
  }

  async function startSwipeMode() {
    exitCanvas();
    try {
      await loadFrame();
      state.swipeMode = true;
      redrawCrop();
      setCanvasUi();
      toast('swipe mode — drag on the screen to swipe (Esc cancels)');
    } catch (err) {
      state.swipeMode = false;
      setCanvasUi();
      toast(err.message, 'err');
    }
  }

  async function startPickDraw(handle) {
    exitCanvas();
    state.pickDraw = handle;
    try {
      await loadFrame();
      setCanvasUi();
      setView('control');
      toast(handle.kind === 'action-tap'
        ? `pick mode — click the tap point for ${handle.name} (Esc cancels)`
        : 'pick mode — click the point on the frame (Esc cancels)');
    } catch (err) {
      state.pickDraw = null;
      setCanvasUi();
      toast(err.message, 'err');
    }
  }

  async function sendManualTap(x, y) {
    try {
      const res = await api('/api/device/tap', { method: 'POST', body: { x, y } });
      state.tapMark = { x: res.x, y: res.y, at: Date.now() };
      if (state.tapMode) redrawCrop();
      toast(`tap (${res.x}, ${res.y})`, 'ok');
      recordMacroStep({ kind: 'tap', x: res.x, y: res.y });
      const at = state.tapMark.at;
      setTimeout(() => {
        if (state.tapMark && state.tapMark.at === at) {
          state.tapMark = null;
          if (state.tapMode) redrawCrop();
        }
      }, 650);
    } catch (err) {
      toast(err.message, 'err');
    }
  }

  async function sendManualSwipe(x1, y1, x2, y2, ms) {
    try {
      const res = await api('/api/device/swipe', { method: 'POST', body: { x1, y1, x2, y2, ms } });
      state.swipeMark = { x1: res.x1, y1: res.y1, x2: res.x2, y2: res.y2, at: Date.now() };
      if (state.swipeMode) redrawCrop();
      toast(`swipe (${res.x1}, ${res.y1}) -> (${res.x2}, ${res.y2})`, 'ok');
      recordMacroStep({ kind: 'swipe', x: res.x1, y: res.y1, x2: res.x2, y2: res.y2, ms: res.ms });
      const at = state.swipeMark.at;
      setTimeout(() => {
        if (state.swipeMark && state.swipeMark.at === at) {
          state.swipeMark = null;
          if (state.swipeMode) redrawCrop();
        }
      }, 650);
    } catch (err) {
      toast(err.message, 'err');
    }
  }

  function applyPickFromPoint(p) {
    const handle = state.pickDraw;
    if (!handle) return;
    if (handle.kind === 'recover-tap') {
      if (!state.draft) { exitCanvas(); return; }
      state.draft.recover_tap = [p.x, p.y];
      markDirty();
      exitCanvas();
      renderDraft();
      toast(`recovery tap set: ${p.x},${p.y}`, 'ok');
      return;
    }
    if (handle.kind === 'recover-taps') {
      if (!state.draft) { exitCanvas(); return; }
      const list = Array.isArray(state.draft.recover_taps) ? state.draft.recover_taps : [];
      if (list.length >= 4) {
        exitCanvas();
        toast('recovery sequence is full (4 points)', 'err');
        return;
      }
      state.draft.recover_taps = [...list, [p.x, p.y]];
      markDirty();
      exitCanvas();
      renderDraft();
      toast(`recovery sequence point added: ${p.x},${p.y}`, 'ok');
      return;
    }
    const actions = state.draft?.actions || [];
    const target = actions.find((a) => a.name === handle.name) ?? actions[handle.index];
    if (!target) {
      toast('pick target is gone', 'err');
      exitCanvas();
      return;
    }
    target.tap = [p.x, p.y];
    markDirty();
    exitCanvas();
    renderDraft();
    toast(`tap point set for ${target.name}: ${p.x},${p.y}`, 'ok');
  }

  // box is in frame pixels; the backend scales roi by template_width, so convert
  function applyRoiFromBox() {
    const handle = state.roiDraw;
    const c = state.crop;
    if (!handle || !c) return;
    const actions = state.draft?.actions || [];
    const target = actions.find((a) => a.name === handle.name) ?? actions[handle.index];
    if (!target) {
      toast('roi target is gone', 'err');
      exitCanvas();
      return;
    }
    const x = Math.min(c.x0, c.x1), y = Math.min(c.y0, c.y1);
    const w = Math.abs(c.x1 - c.x0), h = Math.abs(c.y1 - c.y0);
    if (w < 6 || h < 6) {
      toast('Selection too small — drag a bigger box', 'err');
      state.crop = null;
      redrawCrop();
      return;                       // stay armed so the next drag lands
    }
    const frameW = state.cropSource?.width || cropCanvas.width || 0;
    const frameH = state.cropSource?.height || cropCanvas.height || 0;
    const tplW = state.draft?.template_width || frameW;
    const tplH = frameW ? tplW * (frameH / frameW) : frameH;
    const k = frameW ? tplW / frameW : 1;
    const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
    const rx = clamp(Math.round(x * k), 0, tplW - 4);
    const ry = clamp(Math.round(y * k), 0, tplH - 4);
    const rw = Math.max(4, Math.min(Math.round(w * k), tplW - rx));
    const rh = Math.max(4, Math.min(Math.round(h * k), tplH - ry));
    const roi = [rx, ry, rw, rh];
    target.roi = roi;
    state.roiDraw = null;
    markDirty();
    renderDraft();
    exitCanvas();
    toast(`roi set for ${target.name}: ${roi.join(',')}`, 'ok');
  }

  $('#btnCapture').addEventListener('click', () => {
    if (state.cropMode || state.roiDraw) exitCanvas();
    else startCapture();
  });

  $('#btnTapMode').addEventListener('click', () => {
    if (state.tapMode) exitCanvas();
    else startTapMode();
  });

  $('#btnSwipeMode').addEventListener('click', () => {
    if (state.swipeMode) exitCanvas();
    else startSwipeMode();
  });

  /* ── 1.102.0: back and home keys ─────────────────────────────── */
  async function sendKey(key, btnSel) {
    const btn = $(btnSel);
    if (btn && btn.disabled) return;
    if (btn) btn.disabled = true;
    try {
      await api('/api/device/key', { method: 'POST', body: { key } });
      toast(`${key} key sent`, 'ok');
    } catch (err) {
      toast(`${key} key failed: ${err.message}`, 'err');
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  if ($('#btnBackKey')) $('#btnBackKey').addEventListener('click', () => sendKey('back', '#btnBackKey'));
  if ($('#btnHomeKey')) $('#btnHomeKey').addEventListener('click', () => sendKey('home', '#btnHomeKey'));

  $('#tplName').addEventListener('keydown', (ev) => {
    if (ev.key === 'Enter' && !canvasMode()) startCapture();
  });

  cropCanvas.addEventListener('pointerdown', (ev) => {
    const mode = canvasMode();
    if (!mode) return;
    ev.preventDefault();
    const p = eventToCanvas(ev);
    setCoordsText(`${p.x}, ${p.y}`);
    if (mode === 'tap') {
      sendManualTap(p.x, p.y);
      return;
    }
    if (mode === 'swipe') {
      cropCanvas.setPointerCapture(ev.pointerId);
      state.swipeDrag = { x0: p.x, y0: p.y, x1: p.x, y1: p.y };
      redrawCrop();
      return;
    }
    if (mode === 'pick') {
      applyPickFromPoint(p);
      return;
    }
    cropCanvas.setPointerCapture(ev.pointerId);
    state.drag = p;
    state.crop = { x0: p.x, y0: p.y, x1: p.x, y1: p.y };
    redrawCrop();
  });

  cropCanvas.addEventListener('pointermove', (ev) => {
    const p = eventToCanvas(ev);
    if (canvasMode()) setCoordsText(`${p.x}, ${p.y}`);
    if (state.swipeDrag) {
      state.swipeDrag.x1 = p.x;
      state.swipeDrag.y1 = p.y;
      redrawCrop();
      return;
    }
    if (!state.drag) return;
    state.crop.x1 = p.x;
    state.crop.y1 = p.y;
    redrawCrop();
  });

  cropCanvas.addEventListener('pointerleave', () => setCoordsText(''));

  cropCanvas.addEventListener('pointerup', async (ev) => {
    if (state.swipeDrag) {
      const p = eventToCanvas(ev);
      const drag = state.swipeDrag;
      state.swipeDrag = null;
      drag.x1 = p.x;
      drag.y1 = p.y;
      const dist = Math.hypot(drag.x1 - drag.x0, drag.y1 - drag.y0);
      if (dist < 8) {
        redrawCrop();
        toast('drag further to swipe', 'err');
        return;
      }
      const ms = Math.max(150, Math.min(1200, Math.round(dist * 0.6)));
      redrawCrop();
      await sendManualSwipe(drag.x0, drag.y0, drag.x1, drag.y1, ms);
      return;
    }
    if (!state.drag) return;
    const p = eventToCanvas(ev);
    state.crop.x1 = p.x;
    state.crop.y1 = p.y;
    state.drag = null;
    redrawCrop();
    if (state.roiDraw) {
      applyRoiFromBox();
      return;
    }
    await saveCrop();
  });

  cropCanvas.addEventListener('pointercancel', () => {
    // pointer stolen mid-drag: drop the selection instead of leaving a stuck half-box
    state.drag = null;
    state.crop = null;
    state.swipeDrag = null;
    redrawCrop();
  });

  async function saveCrop() {
    const c = state.crop;
    if (!c) return;
    const x = Math.min(c.x0, c.x1), y = Math.min(c.y0, c.y1);
    const w = Math.abs(c.x1 - c.x0), h = Math.abs(c.y1 - c.y0);
    if (w < 6 || h < 6) {
      toast('Selection too small — drag a bigger box', 'err');
      return;
    }
    const off = document.createElement('canvas');
    off.width = w;
    off.height = h;
    off.getContext('2d').drawImage(state.cropSource, x, y, w, h, 0, 0, w, h);
    const png = off.toDataURL('image/png');
    const name = $('#tplName').value.trim();
    try {
      const info = await api('/api/templates', { method: 'POST', body: { name, png } });
      toast(`saved ${info.name}.png · ${info.width}×${info.height}`, 'ok');
      $('#tplName').value = '';
      exitCanvas();
      resetProbe();
      await pollState();
      await pollEvents();
    } catch (err) {
      toast(err.message, 'err');
    }
  }

  async function startFrameCrop() {
    const nameField = $('#tplName');
    if (!nameField.value.trim()) {
      toast('Type a template name first', 'err');
      nameField.focus();
      return;
    }
    try {
      const res = await fetch(`/api/report/frames/latest?t=${Date.now()}`);
      if (!res.ok) throw new Error('no stop frame saved yet');
      const bitmap = await createImageBitmap(await res.blob());
      exitCanvas();
      state.cropSource = bitmap;
      cropCanvas.width = bitmap.width;
      cropCanvas.height = bitmap.height;
      state.cropMode = true;
      state.cropFromFrame = true;
      redrawCrop();
      setCanvasUi();
      toast('crop mode — drag a box on the stop frame (Esc cancels)');
    } catch (err) {
      toast(err.message, 'err');
    }
  }

  $('#btnFrameCrop').addEventListener('click', startFrameCrop);

  function isTyping() {
    const el = document.activeElement;
    if (!el) return false;
    const tag = el.tagName;
    return tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA' || el.isContentEditable;
  }

  document.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape') {
      if ($('#palette') && !$('#palette').hidden) {
        ev.preventDefault();
        closePalette();
        return;
      }
      const search = $('#logSearch');
      if (search && document.activeElement === search) {
        if (search.value) {
          search.value = '';
          logQuery = '';
          applyLogSearch();
        } else {
          search.blur();
        }
        return;
      }
      if ($('#runDetail') && !$('#runDetail').hidden) closeRunDetail();
      if (!$('#updatePanel').hidden) setUpdateOpen(false);
      if (!$('#shortcutPanel').hidden) setShortcutOpen(false);
      if (canvasMode()) {
        const wasRoi = !!state.roiDraw;
        const wasPick = !!state.pickDraw;
        const wasTap = state.tapMode;
        const wasSwipe = state.swipeMode;
        exitCanvas();
        if (wasRoi) toast('roi draw cancelled');
        else if (wasPick) toast('pick cancelled');
        else if (wasTap) toast('tap mode off');
        else if (wasSwipe) toast('swipe mode off');
      }
      return;
    }
    if ((ev.ctrlKey || ev.metaKey) && String(ev.key).toLowerCase() === 'k') {
      ev.preventDefault();
      if ($('#palette') && $('#palette').hidden) openPalette();
      else closePalette();
      return;
    }
    if ((ev.ctrlKey || ev.metaKey) && String(ev.key).toLowerCase() === 's') {
      ev.preventDefault();
      const save = $('#btnSaveConfig');
      if (save && state.dirty) save.click();
      return;
    }
    if (isTyping()) return;
    if (ev.key === 'Enter' && (ev.ctrlKey || ev.metaKey)) {
      ev.preventDefault();
      toggleEngine();
      return;
    }
    if (ev.ctrlKey || ev.metaKey || ev.altKey) return;
    if (ev.key === '?') {
      ev.preventDefault();
      setShortcutOpen($('#shortcutPanel').hidden);
      return;
    }
    if (ev.key === 'u') {
      setUpdateOpen($('#updatePanel').hidden);
      return;
    }
    if (ev.key === '/') {
      const search = $('#logSearch');
      if (search && search.offsetParent) {
        ev.preventDefault();
        search.focus();
        search.select();
      }
      return;
    }
    if (ev.key === 'r') {
      const run = $('#btnRunRoutine');
      if (run && !run.disabled && run.offsetParent) run.click();
      return;
    }
    if (ev.key === 's') {
      if (!(state.snapshot && state.snapshot.engine && state.snapshot.engine.running)) return;
      $('#btnStop').click();
      return;
    }
    if (ev.key === 'p') {
      const btn = $('#btnPause');
      if (btn && !btn.disabled && btn.offsetParent) btn.click();
      return;
    }
    if (ev.key === 'f') {
      const btn = $('#btnFinish');
      if (btn && !btn.disabled && btn.offsetParent) btn.click();
      return;
    }
    if (!ev.ctrlKey && !ev.metaKey && !ev.altKey) {
      const idx = ['1', '2', '3', '4'].indexOf(ev.key);
      if (idx >= 0) {
        ev.preventDefault();
        if (idx === 0 || state.mode === 'advanced') setView(['control', 'actions', 'templates', 'speed'][idx]);
      }
    }
  });

  /* ── actions editor ──────────────────────────────────────────── */
  function markDirty() {
    state.dirty = true;
    updateHint();
  }

  function updateHint() {
    const cfg = state.draft;
    if (!cfg) return;
    const enabled = cfg.actions.filter((a) => a.enabled).length;
    $('#configHint').textContent =
      `${cfg.actions.length} actions (${enabled} on) · tick ${cfg.tick_ms} ms · threshold ${cfg.confidence} · ` +
      `${state.dirty ? 'unsaved changes' : 'in sync'}`;
    document.body.classList.toggle('dirty', state.dirty);
  }

  function templateOptions(current) {
    const names = (state.snapshot?.templates || []).map((t) => t.name);
    const options = names.map((n) => `<option value="${esc(n)}"${n === current ? ' selected' : ''}>${esc(n)}</option>`);
    if (current && !names.includes(current)) {
      options.unshift(`<option value="${esc(current)}" selected>${esc(current)} (missing)</option>`);
    }
    if (!options.length) options.push('<option value="">— capture a template first —</option>');
    return options.join('');
  }

  function gateOptions(current) {
    const names = (state.snapshot?.templates || []).map((t) => t.name);
    const options = ['<option value="">(none)</option>'];
    if (current && !names.includes(current)) {
      options.push(`<option value="${esc(current)}" selected>${esc(current)} (missing)</option>`);
    }
    for (const n of names) {
      options.push(`<option value="${esc(n)}"${n === current ? ' selected' : ''}>${esc(n)}</option>`);
    }
    return options.join('');
  }

  function stopTemplateOptions(current) {
    const names = (state.snapshot?.templates || []).map((t) => t.name);
    const options = ['<option value="">— none —</option>'];
    if (current && !names.includes(current)) {
      options.push(`<option value="${esc(current)}" selected>${esc(current)} (missing)</option>`);
    }
    for (const n of names) {
      options.push(`<option value="${esc(n)}"${n === current ? ' selected' : ''}>${esc(n)}</option>`);
    }
    return options.join('');
  }

  function templateThumb(name) {
    const known = (state.snapshot?.templates || []).some((t) => t.name === name);
    if (!known) return `<span class="a-thumb missing" title="template missing: ${esc(name)}">?</span>`;
    return `<span class="a-thumb" title="${esc(name)}" `
      + `style="background-image:url('/api/templates/${encodeURIComponent(name)}')"></span>`;
  }

  function buildTplCell(action) {
    const cell = document.createElement('div');
    cell.className = 'a-tpl-cell';
    cell.innerHTML = `${templateThumb(action.template)}<select class="input sm a-template">${templateOptions(action.template)}</select>`;
    cell.querySelector('.a-template').addEventListener('change', (ev) => {
      action.template = ev.target.value;
      markDirty();
      cell.replaceWith(buildTplCell(action));
    });
    return cell;
  }

  function actionRow(action, index, total) {
    const tr = document.createElement('tr');
    if (!action.enabled) tr.classList.add('disabled');
    tr.innerHTML = `
      <td class="c-on"><input type="checkbox" class="chk a-enabled" ${action.enabled ? 'checked' : ''}></td>
      <td><input class="input sm cell-name a-name" value="${esc(action.name)}" spellcheck="false" autocomplete="off"></td>
      <td><div class="a-tpl-cell">${templateThumb(action.template)}<select class="input sm a-template">${templateOptions(action.template)}</select></div></td>
      <td class="c-gate"><select class="input sm a-gate">${gateOptions(action.gate_template)}</select></td>
      <td class="c-thresh">
        <div class="thresh-cell">
          <input type="range" class="a-thresh" min="0.3" max="0.99" step="0.01" value="${Number(action.threshold)}">
          <b class="thresh-val">${Number(action.threshold).toFixed(2)}</b>
        </div>
      </td>
      <td class="c-cd"><input class="input sm a-cd" type="number" min="0" max="600000" step="50" value="${Number(action.cooldown_ms)}"></td>
      <td class="c-jit"><input class="input sm a-jit" type="number" min="0" max="100" step="5" value="${Number(action.cooldown_jitter_pct ?? 0)}" title="vary this action's cooldown by +- this percent after each fire (0 = exact)"></td>
      <td class="c-settle"><input class="input sm a-settle" type="number" min="0" max="10000" step="50" value="${Number(action.settle_ms ?? 0)}" title="wait after this action's tap; 0 = global post-tap settle"></td>
      <td class="c-hold"><input class="input sm a-hold" type="number" min="0" max="3000" step="50" value="${Number(action.hold_ms ?? 0)}" title="long press this action's tap for N ms; 0 = global tap hold"></td>
      <td class="c-confirm"><input class="input sm a-confirm" type="number" min="1" max="10" step="1" value="${Number(action.confirm_ticks ?? 1)}" title="consecutive matching ticks before firing"></td>
      <td class="c-max"><input class="input sm a-max" type="number" min="0" max="1000000" step="1" value="${Number(action.max_fires ?? 0)}" title="fire at most N times per run (0 = unlimited)"></td>
      <td class="c-gone"><input type="checkbox" class="chk a-gone" title="wait until the template leaves the screen before firing again" ${action.require_gone ? 'checked' : ''}></td>
      <td class="c-all"><input type="checkbox" class="chk a-all" title="tap every match in one tick" ${action.tap_all ? 'checked' : ''}></td>
      <td class="c-tap"><div class="pick-cell"><input class="input sm cell-tap a-tap" placeholder="auto" value="${action.tap ? `${action.tap[0]},${action.tap[1]}` : ''}" spellcheck="false" ${action.tap_all ? 'disabled title="ignored when all is on"' : ''}><button class="btn sm icon ghost a-tap-pick" title="pick the tap point on the frame" ${state.snapshot?.device?.connected ? '' : 'disabled'}>◎</button></div></td>
      <td class="c-swipe"><input class="input sm cell-swipe a-swipe" placeholder="off" value="${action.swipe ? action.swipe.join(',') : ''}" spellcheck="false" title="swipe from x1,y1 to x2,y2 over ms (default 300) instead of tapping"></td>
      <td class="c-roi">
        <div class="roi-cell">
          <input class="input sm cell-roi a-roi" placeholder="full screen" value="${action.roi ? action.roi.join(',') : ''}" spellcheck="false">
          <button class="btn sm icon ghost a-roi-draw" title="draw ROI on the frame" ${state.snapshot?.device?.connected ? '' : 'disabled'}>▭</button>
        </div>
      </td>
      <td class="c-order">
        <div class="order-btns">
          <button class="btn sm icon ghost a-up" title="Move up" ${index === 0 ? 'disabled' : ''}>↑</button>
          <button class="btn sm icon ghost a-down" title="Move down" ${index === total - 1 ? 'disabled' : ''}>↓</button>
          <button class="btn sm icon ghost a-dup" title="Duplicate this action">⧉</button>
          <button class="btn sm icon ghost danger a-del" title="Delete">✕</button>
        </div>
      </td>`;

    const refresh = () => renderDraft();
    tr.querySelector('.a-enabled').addEventListener('change', (ev) => {
      action.enabled = ev.target.checked;
      markDirty();
      tr.classList.toggle('disabled', !action.enabled);
    });
    tr.querySelector('.a-name').addEventListener('input', (ev) => { action.name = ev.target.value; markDirty(); });
    tr.querySelector('.a-gate').addEventListener('change', (ev) => { action.gate_template = ev.target.value || null; markDirty(); });
    tr.querySelector('.a-thresh').addEventListener('input', (ev) => {
      action.threshold = Number(ev.target.value);
      tr.querySelector('.thresh-val').textContent = action.threshold.toFixed(2);
      markDirty();
    });
    tr.querySelector('.a-cd').addEventListener('input', (ev) => { action.cooldown_ms = Number(ev.target.value || 0); markDirty(); });
    tr.querySelector('.a-settle').addEventListener('input', (ev) => {
      const n = Number(ev.target.value);
      action.settle_ms = Number.isFinite(n) ? Math.max(0, Math.min(10000, Math.trunc(n))) : 0;
      markDirty();
    });
    tr.querySelector('.a-hold').addEventListener('input', (ev) => {
      const n = Number(ev.target.value);
      action.hold_ms = Number.isFinite(n) ? Math.max(0, Math.min(3000, Math.trunc(n))) : 0;
      markDirty();
    });
    tr.querySelector('.a-confirm').addEventListener('input', (ev) => {
      const n = Number(ev.target.value);
      action.confirm_ticks = Number.isFinite(n) ? Math.max(1, Math.min(10, n)) : 1;
      markDirty();
    });
    tr.querySelector('.a-jit').addEventListener('change', (ev) => { ev.target.value = Number(action.cooldown_jitter_pct ?? 0); });
    tr.querySelector('.a-jit').addEventListener('input', (ev) => {
      const n = Number(ev.target.value);
      action.cooldown_jitter_pct = Number.isFinite(n) ? Math.max(0, Math.min(100, Math.trunc(n))) : 0;
      markDirty();
    });
    tr.querySelector('.a-max').addEventListener('change', (ev) => { ev.target.value = Number(action.max_fires ?? 0); });
    tr.querySelector('.a-max').addEventListener('input', (ev) => {
      const n = Number(ev.target.value);
      action.max_fires = Number.isFinite(n) ? Math.max(0, Math.min(1000000, Math.trunc(n))) : 0;
      markDirty();
    });
    tr.querySelector('.a-gone').addEventListener('change', (ev) => { action.require_gone = ev.target.checked; markDirty(); });
    tr.querySelector('.a-all').addEventListener('change', (ev) => {
      action.tap_all = ev.target.checked;
      const tapInput = tr.querySelector('.a-tap');
      tapInput.disabled = ev.target.checked;
      if (ev.target.checked) tapInput.title = 'ignored when all is on';
      else tapInput.removeAttribute('title');
      markDirty();
    });
    tr.querySelector('.a-tap').addEventListener('input', (ev) => {
      const text = ev.target.value.trim();
      if (!text) { action.tap = null; markDirty(); return; }
      const match = text.match(/^\s*(-?\d+)\s*,\s*(-?\d+)\s*$/);
      action.tap = match ? [Number(match[1]), Number(match[2])] : action.tap;
      markDirty();
    });
    tr.querySelector('.a-swipe').addEventListener('input', (ev) => {
      const text = ev.target.value.trim();
      if (!text) { action.swipe = null; markDirty(); return; }
      const match = text.match(/^\s*(-?\d+)\s*,\s*(-?\d+)\s*,\s*(-?\d+)\s*,\s*(-?\d+)(?:\s*,\s*(\d+))?\s*$/);
      if (match) {
        action.swipe = [Number(match[1]), Number(match[2]), Number(match[3]), Number(match[4])];
        if (match[5] !== undefined) action.swipe.push(Number(match[5]));
      }
      markDirty();
    });
    tr.querySelector('.a-roi').addEventListener('input', (ev) => {
      const text = ev.target.value.trim();
      if (!text) { action.roi = null; markDirty(); return; }
      const match = text.match(/^\s*(-?\d+)\s*,\s*(-?\d+)\s*,\s*(-?\d+)\s*,\s*(-?\d+)\s*$/);
      action.roi = match ? [Number(match[1]), Number(match[2]), Number(match[3]), Number(match[4])] : action.roi;
      markDirty();
    });
    tr.querySelector('.a-roi-draw').addEventListener('click', (ev) => {
      if (ev.currentTarget.disabled) return;
      startRoiDraw(action, index);
    });
    tr.querySelector('.a-tap-pick').addEventListener('click', (ev) => {
      if (ev.currentTarget.disabled) return;
      startPickDraw({ kind: 'action-tap', index, name: action.name });
    });
    tr.querySelector('.a-template').addEventListener('change', (ev) => {
      action.template = ev.target.value;
      markDirty();
      ev.target.closest('.a-tpl-cell').replaceWith(buildTplCell(action));
    });
    tr.querySelector('.a-up').addEventListener('click', () => {
      if (index > 0) {
        const list = state.draft.actions;
        [list[index - 1], list[index]] = [list[index], list[index - 1]];
        markDirty(); refresh();
      }
    });
    tr.querySelector('.a-down').addEventListener('click', () => {
      const list = state.draft.actions;
      if (index < list.length - 1) {
        [list[index + 1], list[index]] = [list[index], list[index + 1]];
        markDirty(); refresh();
      }
    });
    tr.querySelector('.a-dup').addEventListener('click', () => {
      const list = state.draft.actions;
      const copy = JSON.parse(JSON.stringify(list[index]));
      const taken = new Set(list.map((a) => a.name));
      let name = `${copy.name}-copy`;
      let n = 2;
      while (taken.has(name)) { name = `${copy.name}-copy-${n}`; n += 1; }
      copy.name = name;
      list.splice(index + 1, 0, copy);
      markDirty(); refresh();
      toast(`duplicated ${list[index].name} → ${name}`, 'ok');
    });
    tr.querySelector('.a-del').addEventListener('click', () => {
      exitCanvas();
      state.draft.actions.splice(index, 1);
      markDirty(); refresh();
    });
    return tr;
  }

  function renderDraft() {
    const cfg = state.draft;
    if (!cfg) return;
    $('#cfgTick').value = cfg.tick_ms;
    $('#cfgStartDelay').value = cfg.start_delay_s ?? 0;
    $('#cfgConfidence').value = cfg.confidence;
    $('#cfgTplWidth').value = cfg.template_width;
    $('#cfgTapJitter').value = cfg.tap_jitter_px ?? 0;
    $('#cfgTickJitter').value = cfg.tick_jitter_pct ?? 0;
    $('#cfgPackage').value = cfg.require_package ?? '';
    $('#cfgLaunchOnStart').checked = cfg.launch_on_start ?? false;
    $('#cfgWakeOnStart').checked = cfg.wake_on_start ?? true;
    $('#cfgMaxRuntime').value = cfg.max_runtime_s ?? 0;
    $('#cfgIdleLimit').value = cfg.idle_limit_ticks ?? 0;
    $('#cfgFastCapture').checked = cfg.fast_capture ?? true;
    $('#cfgGray').checked = cfg.match_grayscale ?? false;
    $('#cfgPostTap').value = cfg.post_tap_ms ?? 0;
    $('#cfgTapHold').value = cfg.tap_hold_ms ?? 0;
    $('#cfgRetryBase').value = cfg.retry_base_ms ?? 1000;
    $('#cfgRetryMax').value = cfg.retry_max_ms ?? 15000;
    $('#cfgReconnect').value = cfg.reconnect_after ?? 3;
    $('#cfgStopTemplate').innerHTML = stopTemplateOptions(cfg.stop_template ?? '');
    $('#cfgStopTemplate').value = cfg.stop_template ?? '';
    $('#cfgQuietTemplate').innerHTML = stopTemplateOptions(cfg.quiet_template ?? '');
    $('#cfgQuietTemplate').value = cfg.quiet_template ?? '';
    $('#cfgStuckAfter').value = cfg.stuck_after_ticks ?? 0;
    $('#cfgRecoverMax').value = cfg.recover_max ?? 3;
    $('#cfgRecoverTap').value = Array.isArray(cfg.recover_tap) ? cfg.recover_tap.join(',') : (cfg.recover_tap ?? '');
    $('#cfgMaxFailures').value = cfg.max_failures ?? 0;
    $('#cfgRecoverTaps').value = Array.isArray(cfg.recover_taps)
      ? cfg.recover_taps.map((point) => (Array.isArray(point) ? point.join(',') : String(point))).join('; ')
      : '';
    $('#cfgRecoverWait').value = cfg.recover_wait_ms ?? 0;
    $('#cfgRecoverWaitMax').value = cfg.recover_wait_max_ms ?? 8000;
    $('#cfgAutoRestart').checked = cfg.auto_restart ?? false;
    $('#cfgAutoRestartWait').value = cfg.auto_restart_wait_s ?? 0;
    $('#cfgAutoRestartMax').value = cfg.auto_restart_max ?? 0;
    $('#cfgDailyGoal').value = cfg.daily_tap_goal ?? 0;
    $('#cfgStopAtDailyGoal').checked = cfg.stop_at_daily_goal ?? false;
    $('#cfgScheduleEnabled').checked = cfg.schedule_enabled ?? false;
    $('#cfgScheduleEvery').value = cfg.schedule_every_min ?? 60;
    $('#cfgScheduleTimes').value = cfg.schedule_times ?? '';
    $('#cfgScheduleMax').value = cfg.schedule_max_runs ?? 0;
    $('#cfgScheduleStart').value = cfg.schedule_window_start ?? '';
    $('#cfgScheduleEnd').value = cfg.schedule_window_end ?? '';
    $('#cfgScheduleProfile').value = cfg.schedule_profile || '';
    renderScheduleProfiles(state.snapshot ? state.snapshot.profiles : []);
    const days = cfg.schedule_days || '1234567';
    $$('#scheduleDays .day-chip').forEach((btn) => {
      const on = days.includes(btn.dataset.day);
      btn.classList.toggle('on', on);
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    $('#cfgSaveStopFrame').checked = cfg.save_stop_frame ?? true;
    $('#cfgStopFrameKeep').value = cfg.stop_frame_keep ?? 10;
    $('#cfgWebhookUrl').value = cfg.webhook_url ?? '';
    const hookEvents = Array.isArray(cfg.webhook_events) ? cfg.webhook_events : ['stopped', 'failure_limit', 'auto_restart'];
    $('#cfgWebhookStarted').checked = hookEvents.includes('started');
    $('#cfgWebhookStopped').checked = hookEvents.includes('stopped');
    $('#cfgWebhookFailureLimit').checked = hookEvents.includes('failure_limit');
    $('#cfgWebhookAutoRestart').checked = hookEvents.includes('auto_restart');
    $('#cfgWebhookDailyGoal').checked = hookEvents.includes('daily_goal');

    const body = $('#actionsBody');
    body.innerHTML = '';
    cfg.actions.forEach((action, index) => body.appendChild(actionRow(action, index, cfg.actions.length)));
    $('#actionsEmpty').hidden = cfg.actions.length > 0;
    $('#actionsTable').hidden = cfg.actions.length === 0;
    const summary = $('#actionsSummary');
    if (summary) {
      const on = cfg.actions.filter((a) => a.enabled).length;
      summary.textContent = `${cfg.actions.length} ${cfg.actions.length === 1 ? 'action' : 'actions'} · ${on} on`;
    }
    updateHint();
  }

  $('#cfgTick').addEventListener('input', (ev) => { if (!state.draft) return; state.draft.tick_ms = Number(ev.target.value || 700); markDirty(); });
  $('#cfgStartDelay').addEventListener('input', (ev) => {
    if (!state.draft) return;
    state.draft.start_delay_s = Math.max(0, Math.min(30, Math.round(Number(ev.target.value || 0))));
    markDirty();
  });
  $('#cfgConfidence').addEventListener('input', (ev) => { if (!state.draft) return; state.draft.confidence = Number(ev.target.value || 0.82); markDirty(); });
  $('#cfgTplWidth').addEventListener('input', (ev) => { if (!state.draft) return; state.draft.template_width = Number(ev.target.value || 0); markDirty(); });
  $('#cfgTapJitter').addEventListener('input', (ev) => { if (!state.draft) return; state.draft.tap_jitter_px = Number(ev.target.value || 0); markDirty(); });
  $('#cfgTickJitter').addEventListener('input', (ev) => { if (!state.draft) return; state.draft.tick_jitter_pct = Number(ev.target.value || 0); markDirty(); });
  $('#cfgPackage').addEventListener('input', (ev) => { if (!state.draft) return; state.draft.require_package = ev.target.value; markDirty(); });
  $('#cfgLaunchOnStart').addEventListener('change', (ev) => { if (!state.draft) return; state.draft.launch_on_start = ev.target.checked; markDirty(); });
  $('#cfgWakeOnStart').addEventListener('change', (ev) => { if (!state.draft) return; state.draft.wake_on_start = ev.target.checked; markDirty(); });
  $('#cfgMaxRuntime').addEventListener('input', (ev) => { if (!state.draft) return; state.draft.max_runtime_s = Number(ev.target.value || 0); markDirty(); });
  $('#cfgIdleLimit').addEventListener('input', (ev) => { if (!state.draft) return; state.draft.idle_limit_ticks = Number(ev.target.value || 0); markDirty(); });
  $('#cfgFastCapture').addEventListener('change', (ev) => { if (!state.draft) return; state.draft.fast_capture = ev.target.checked; markDirty(); });
  $('#cfgGray').addEventListener('change', (ev) => { if (!state.draft) return; state.draft.match_grayscale = ev.target.checked; markDirty(); });
  $('#cfgPostTap').addEventListener('input', (ev) => { if (!state.draft) return; state.draft.post_tap_ms = Number(ev.target.value || 0); markDirty(); });
  $('#cfgTapHold').addEventListener('input', (ev) => {
    if (!state.draft) return;
    state.draft.tap_hold_ms = Math.max(0, Math.min(3000, Math.round(Number(ev.target.value || 0))));
    markDirty();
  });
  $('#cfgRetryBase').addEventListener('input', (ev) => { if (!state.draft) return; state.draft.retry_base_ms = Number(ev.target.value || 1000); markDirty(); });
  $('#cfgRetryMax').addEventListener('input', (ev) => { if (!state.draft) return; state.draft.retry_max_ms = Number(ev.target.value || 15000); markDirty(); });
  $('#cfgReconnect').addEventListener('input', (ev) => { if (!state.draft) return; state.draft.reconnect_after = Number(ev.target.value || 3); markDirty(); });
  $('#cfgMaxFailures').addEventListener('input', (ev) => {
    if (!state.draft) return;
    const n = Math.round(Number(ev.target.value || 0));
    state.draft.max_failures = Math.max(0, Math.min(10000, n));
    markDirty();
  });
  $('#cfgStopTemplate').addEventListener('change', (ev) => { if (!state.draft) return; state.draft.stop_template = ev.target.value; markDirty(); });
  $('#cfgQuietTemplate').addEventListener('change', (ev) => { if (!state.draft) return; state.draft.quiet_template = ev.target.value; markDirty(); });
  $('#cfgStuckAfter').addEventListener('input', (ev) => {
    if (!state.draft) return;
    const n = Math.round(Number(ev.target.value || 0));
    state.draft.stuck_after_ticks = Math.max(0, Math.min(1000, n));
    markDirty();
  });
  $('#cfgRecoverMax').addEventListener('input', (ev) => {
    if (!state.draft) return;
    const n = Math.round(Number(ev.target.value || 0));
    state.draft.recover_max = Math.max(0, Math.min(100, n));
    markDirty();
  });
  $('#cfgRecoverTap').addEventListener('input', (ev) => {
    if (!state.draft) return;
    const raw = ev.target.value.trim();
    state.draft.recover_tap = raw || null;
    markDirty();
  });
  $('#cfgRecoverTaps').addEventListener('input', (ev) => {
    if (!state.draft) return;
    state.draft.recover_taps = ev.target.value.split(';').map((part) => part.trim()).filter(Boolean);
    markDirty();
  });
  $('#btnRecoverTapPick').addEventListener('click', () => startPickDraw({ kind: 'recover-tap' }));
  $('#btnRecoverTapsPick').addEventListener('click', () => startPickDraw({ kind: 'recover-taps' }));
  $('#cfgRecoverWait').addEventListener('input', (ev) => {
    if (!state.draft) return;
    const n = Math.round(Number(ev.target.value || 0));
    state.draft.recover_wait_ms = Math.max(0, Math.min(30000, n));
    markDirty();
  });
  $('#cfgRecoverWaitMax').addEventListener('input', (ev) => {
    if (!state.draft) return;
    const n = Math.round(Number(ev.target.value || 0));
    state.draft.recover_wait_max_ms = Math.max(0, Math.min(120000, n));
    markDirty();
  });
  $('#cfgAutoRestart').addEventListener('change', (ev) => { if (!state.draft) return; state.draft.auto_restart = ev.target.checked; markDirty(); });
  $('#cfgAutoRestartWait').addEventListener('input', (ev) => {
    if (!state.draft) return;
    const n = Math.round(Number(ev.target.value || 0));
    state.draft.auto_restart_wait_s = Math.max(0, Math.min(3600, n));
    markDirty();
  });
  $('#cfgAutoRestartMax').addEventListener('input', (ev) => {
    if (!state.draft) return;
    const n = Math.round(Number(ev.target.value || 0));
    state.draft.auto_restart_max = Math.max(0, Math.min(1000, n));
    markDirty();
  });
  $('#cfgDailyGoal').addEventListener('input', (ev) => {
    if (!state.draft) return;
    const n = Math.round(Number(ev.target.value || 0));
    state.draft.daily_tap_goal = Math.max(0, Math.min(1000000, n));
    markDirty();
  });
  $('#cfgStopAtDailyGoal').addEventListener('change', (ev) => {
    if (!state.draft) return;
    state.draft.stop_at_daily_goal = ev.target.checked;
    markDirty();
  });
  $('#cfgScheduleEnabled').addEventListener('change', (ev) => { if (!state.draft) return; state.draft.schedule_enabled = ev.target.checked; markDirty(); });
  $('#cfgScheduleEvery').addEventListener('input', (ev) => {
    if (!state.draft) return;
    const n = Math.round(Number(ev.target.value || 60));
    state.draft.schedule_every_min = Math.max(5, Math.min(1440, n));
    markDirty();
  });
  $('#cfgScheduleTimes').addEventListener('input', (ev) => {
    if (!state.draft) return;
    state.draft.schedule_times = ev.target.value.trim();
    markDirty();
  });
  $('#cfgScheduleMax').addEventListener('input', (ev) => {
    if (!state.draft) return;
    const n = Math.round(Number(ev.target.value || 0));
    state.draft.schedule_max_runs = Math.max(0, Math.min(10000, n));
    markDirty();
  });
  $('#scheduleDays').addEventListener('click', (ev) => {
    const btn = ev.target.closest('.day-chip');
    if (!btn || !state.draft) return;
    const day = btn.dataset.day;
    const current = (state.draft.schedule_days || '1234567').split('');
    const next = current.includes(day) ? current.filter((d) => d !== day) : [...current, day];
    if (!next.length) {
      toast('keep at least one schedule day', 'err');
      return;
    }
    state.draft.schedule_days = next.sort().join('');
    markDirty();
    renderDraft();
  });

  $('#cfgScheduleStart').addEventListener('input', (ev) => { if (!state.draft) return; state.draft.schedule_window_start = ev.target.value.trim(); markDirty(); });
  $('#cfgScheduleEnd').addEventListener('input', (ev) => { if (!state.draft) return; state.draft.schedule_window_end = ev.target.value.trim(); markDirty(); });
  $('#cfgScheduleProfile').addEventListener('change', (ev) => {
    if (!state.draft) return;
    state.draft.schedule_profile = ev.target.value;
    markDirty();
  });
  $('#cfgSaveStopFrame').addEventListener('change', (ev) => { if (!state.draft) return; state.draft.save_stop_frame = ev.target.checked; markDirty(); });
  $('#cfgStopFrameKeep').addEventListener('input', (ev) => {
    if (!state.draft) return;
    state.draft.stop_frame_keep = Math.max(1, Math.min(50, Math.round(Number(ev.target.value || 10))));
    markDirty();
  });
  $('#cfgWebhookUrl').addEventListener('input', (ev) => { if (!state.draft) return; state.draft.webhook_url = ev.target.value.trim(); markDirty(); });

  function syncWebhookEvents() {
    if (!state.draft) return;
    const list = [];
    if ($('#cfgWebhookStarted').checked) list.push('started');
    if ($('#cfgWebhookStopped').checked) list.push('stopped');
    if ($('#cfgWebhookFailureLimit').checked) list.push('failure_limit');
    if ($('#cfgWebhookAutoRestart').checked) list.push('auto_restart');
    if ($('#cfgWebhookDailyGoal').checked) list.push('daily_goal');
    state.draft.webhook_events = list;
    markDirty();
  }
  ['#cfgWebhookStarted', '#cfgWebhookStopped', '#cfgWebhookFailureLimit', '#cfgWebhookAutoRestart', '#cfgWebhookDailyGoal'].forEach((sel) => {
    $(sel).addEventListener('change', syncWebhookEvents);
  });

  $('#btnWebhookTest').addEventListener('click', async () => {
    const btn = $('#btnWebhookTest');
    if (btn.dataset.busy) return;
    btn.dataset.busy = '1';
    btn.disabled = true;
    const out = $('#webhookTestOut');
    out.textContent = 'sending…';
    try {
      const url = state.draft ? String(state.draft.webhook_url || '').trim() : '';
      const res = await api('/api/webhook/test', { method: 'POST', body: { url } });
      if (res && res.ok) {
        toast('webhook test ok', 'ok');
        out.textContent = `ok · ${res.detail || ''}`;
      } else {
        const detail = (res && res.detail) || 'unknown error';
        toast(`webhook test failed: ${detail}`, 'err');
        out.textContent = `failed · ${detail}`;
      }
    } catch (err) {
      toast(`webhook test failed: ${err.message}`, 'err');
      out.textContent = `failed · ${err.message}`;
    } finally {
      delete btn.dataset.busy;
      btn.disabled = false;
    }
  });

  $('#btnAddAction').addEventListener('click', () => {
    if (!state.draft) return;
    const names = new Set(state.draft.actions.map((a) => a.name));
    let n = state.draft.actions.length + 1;
    let name = `action-${n}`;
    while (names.has(name)) { n += 1; name = `action-${n}`; }
    const firstTpl = (state.snapshot?.templates || [])[0]?.name || '';
    state.draft.actions.push({
      name,
      template: firstTpl,
      threshold: state.draft.confidence,
      cooldown_ms: 900,
      confirm_ticks: 1,
      max_fires: 0,
      gate_template: null,
      settle_ms: 0,
      hold_ms: 0,
      cooldown_jitter_pct: 0,
      require_gone: false,
      tap_all: false,
      tap: null,
      offset: [0, 0],
      roi: null,
      enabled: true,
    });
    markDirty();
    renderDraft();
    const rows = $$('#actionsBody tr');
    const input = rows[rows.length - 1]?.querySelector('.a-name');
    if (input) input.select();
  });

  $('#btnResetDraft').addEventListener('click', () => {
    if (!state.snapshot) return;
    exitCanvas();
    state.draft = structuredClone(state.snapshot.config);
    state.dirty = false;
    renderDraft();
  });

  $('#btnSaveConfig').addEventListener('click', async () => {
    if (!state.draft) return;
    exitCanvas();
    try {
      const saved = await api('/api/config', { method: 'PUT', body: state.draft });
      state.draft = structuredClone(saved);
      state.dirty = false;
      state.actionsKey = JSON.stringify(saved);
      renderDraft();
      resetProbe();
      toast('config saved', 'ok');
      await pollState();
    } catch (err) {
      toast(err.message, 'err');
    }
  });

  /* ── config profiles ─────────────────────────────────────────── */
  let profilesKey = null;

  // mirrors the server's sanitize_name() exactly (crkwraith/config.py):
  // sub -> strip -_ -> collapse -- -> slice 32 -> Windows reserved suffix
  const PROFILE_RESERVED = new Set([
    'con', 'prn', 'aux', 'nul',
    ...Array.from({ length: 9 }, (_, i) => `com${i + 1}`),
    ...Array.from({ length: 9 }, (_, i) => `lpt${i + 1}`),
  ]);
  function profileSlug(raw) {
    let name = String(raw ?? '').trim().toLowerCase()
      .replace(/[^a-z0-9_-]+/g, '-')
      .replace(/^[-_]+|[-_]+$/g, '')
      .replace(/-{2,}/g, '-');
    if (!name) return '';
    name = name.slice(0, 32);
    if (PROFILE_RESERVED.has(name.toLowerCase())) name = `${name}-tpl`;
    return name;
  }

  function syncProfileButtons() {
    const hasSelection = !!$('#profileSelect').value;
    $('#btnProfileLoad').disabled = !hasSelection;
    $('#btnProfileDelete').disabled = !hasSelection;
    $('#btnProfileSave').disabled = !$('#profileName').value.trim();
  }

  let scheduleProfilesKey = '';

  function renderScheduleProfiles(profiles) {
    const sel = $('#cfgScheduleProfile');
    if (!sel) return;
    const list = Array.isArray(profiles) ? profiles : [];
    const want = state.draft ? String(state.draft.schedule_profile || '') : sel.value;
    const key = `${list.join('\u0000')}|${want}`;
    if (key === scheduleProfilesKey) return;
    scheduleProfilesKey = key;
    sel.innerHTML = '';
    sel.add(new Option('— current config —', ''));
    for (const name of list) sel.add(new Option(name, name));
    if (want && !list.includes(want)) sel.add(new Option(`${want} (missing)`, want));
    sel.value = want;
  }

  // preferred === undefined → snapshot sync (keep the current selection when it still exists)
  function renderProfiles(profiles, preferred) {
    const list = Array.isArray(profiles) ? profiles : [];
    const key = list.join('\u0000');
    const sel = $('#profileSelect');
    if (preferred === undefined && key === profilesKey) {
      syncProfileButtons();
      renderScheduleProfiles(list);
      return;
    }
    profilesKey = key;
    const wanted = preferred === undefined ? sel.value : preferred;
    const keep = wanted && list.includes(wanted) ? wanted : null;
    sel.innerHTML = '';
    if (!list.length) {
      sel.add(new Option('— no profiles —', ''));
    } else {
      for (const name of list) sel.add(new Option(name, name));
      sel.value = keep || list[0];
    }
    syncProfileButtons();
    renderScheduleProfiles(list);
  }

  let presetsLoaded = false;

  async function loadPresets() {
    const sel = $('#presetSelect');
    if (!sel) return;
    try {
      const rows = await api('/api/presets');
      sel.innerHTML = '';
      if (!rows.length) {
        sel.add(new Option('— no presets —', ''));
      } else {
        for (const row of rows) {
          const label = `${row.name} · ${row.actions} actions`;
          sel.add(new Option(label, row.name));
        }
        const keep = rows.some((row) => row.name === sel.dataset.wanted) ? sel.dataset.wanted : rows[0].name;
        sel.value = keep;
      }
      presetsLoaded = true;
      $('#btnPresetLoad').disabled = !sel.value;
    } catch (err) {
      sel.innerHTML = '<option value="">— presets unavailable —</option>';
      $('#btnPresetLoad').disabled = true;
    }
  }

  $('#presetSelect').addEventListener('change', (ev) => {
    ev.target.dataset.wanted = ev.target.value;
    $('#btnPresetLoad').disabled = !ev.target.value;
  });

  $('#btnPresetLoad').addEventListener('click', async () => {
    const name = $('#presetSelect').value;
    if (!name) return;
    if (state.dirty && !confirm('replace the unsaved draft and the live config with this preset?')) return;
    try {
      const data = await api(`/api/presets/${encodeURIComponent(name)}/load`, { method: 'POST' });
      if (data && data.config) {
        exitCanvas();
        state.draft = structuredClone(data.config);
        state.dirty = false;
        state.actionsKey = JSON.stringify(data.config);
        resetProbe();
        renderDraft();
      }
      toast(`preset loaded: ${name}`, 'ok');
      await pollState();
    } catch (err) {
      toast(err.message, 'err');
    }
  });

  $('#profileName').addEventListener('input', syncProfileButtons);
  $('#profileSelect').addEventListener('change', syncProfileButtons);

  $('#btnProfileSave').addEventListener('click', async () => {
    const name = $('#profileName').value.trim();
    if (!name) {
      toast('profile name is empty', 'err');
      return;
    }
    const slug = profileSlug(name);
    if (!slug) {
      toast('profile name needs letters or numbers', 'err');
      return;
    }
    try {
      // A profile snapshots the LIVE config on the server, so an unsaved draft would
      // be left out: persist the draft to /api/config first, then save the profile.
      if (state.dirty) {
        if (!state.draft) {
          toast('nothing to save', 'err');
          return;
        }
        const saved = await api('/api/config', { method: 'PUT', body: state.draft });
        exitCanvas();
        state.draft = structuredClone(saved);
        state.dirty = false;
        state.actionsKey = JSON.stringify(saved);
        renderDraft();
        resetProbe();
      }
      // no body: the endpoint takes the name from the path only
      const data = await api(`/api/profiles/${encodeURIComponent(slug)}`, { method: 'POST' });
      const profiles = data.profiles || [];
      const chosen = profiles.includes(slug) ? slug : (profiles[0] || '');
      $('#profileName').value = '';
      renderProfiles(profiles, chosen);
      toast(`profile saved: ${chosen || slug}`, 'ok');
      await pollState();
    } catch (err) {
      toast(err.message, 'err');
    }
  });

  $('#btnProfileLoad').addEventListener('click', async () => {
    const name = $('#profileSelect').value;
    if (!name) return;
    const slug = profileSlug(name);
    if (!slug) {
      toast('profile name needs letters or numbers', 'err');
      return;
    }
    if (state.dirty && !confirm('replace the unsaved draft and the live config with this profile?')) return;
    try {
      const data = await api(`/api/profiles/${encodeURIComponent(slug)}/load`, { method: 'POST' });
      if (data && data.config) {
        exitCanvas();
        state.draft = structuredClone(data.config);
        state.dirty = false;
        state.actionsKey = JSON.stringify(data.config);
        resetProbe();
        renderDraft();
      }
      renderProfiles(data.profiles || [], slug);
      toast(`profile loaded: ${slug}`, 'ok');
      await pollState();
    } catch (err) {
      toast(err.message, 'err');
    }
  });

  $('#btnProfileDelete').addEventListener('click', async () => {
    const name = $('#profileSelect').value;
    if (!name) return;
    const slug = profileSlug(name);
    if (!slug) {
      toast('profile name needs letters or numbers', 'err');
      return;
    }
    if (!confirm(`delete profile ${slug}?`)) return;
    try {
      const data = await api(`/api/profiles/${encodeURIComponent(slug)}`, { method: 'DELETE' });
      renderProfiles(data.profiles || []);
      toast(`profile deleted: ${slug}`, 'ok');
      await pollState();
    } catch (err) {
      toast(err.message, 'err');
    }
  });

  /* ── downloads ──────────────────────────────────────────────── */
  function downloadText(filename, text, mime = 'text/plain') {
    const blob = new Blob([text], { type: `${mime};charset=utf-8` });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      try {
        await navigator.clipboard.writeText(text);
        return true;
      } catch (err) {
        // fall through to the textarea path when the browser denies the clipboard API
      }
    }
    const holder = document.createElement('textarea');
    holder.value = text;
    holder.setAttribute('readonly', '');
    holder.style.position = 'fixed';
    holder.style.opacity = '0';
    document.body.appendChild(holder);
    holder.select();
    let ok = false;
    try {
      ok = document.execCommand('copy');
    } catch (err) {
      ok = false;
    }
    holder.remove();
    return ok;
  }

  function todayStamp() {
    const d = new Date();
    const p = (n) => String(n).padStart(2, '0');
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
  }

  function buildLogText(events) {
    const day = todayStamp();
    const stampOf = (ev) => {
      if (typeof ev.ts === 'string' && ev.ts.length >= 19) {
        return `${ev.ts.slice(0, 10)} ${ev.ts.slice(11, 19)}`;
      }
      return `${day} ${ev.t || '00:00:00'}`;
    };
    const lines = events.map((ev) =>
      `[${stampOf(ev)}] ${String(ev.level || 'info').toUpperCase()}  ${ev.text ?? ''}`);
    return lines.join('\n') + (lines.length ? '\n' : '');
  }

  async function fetchAllEvents() {
    // the DOM list is capped and the ring only holds the live set: pull since 0
    const data = await api('/api/events?since=0');
    return data.events || [];
  }

  $('#btnLogExport').addEventListener('click', async () => {
    let events;
    try {
      events = await fetchAllEvents();
    } catch (err) {
      toast(`log export failed: ${err.message}`, 'err');
      return;
    }
    if (!events.length) {
      toast('log is empty', 'err');
      return;
    }
    downloadText('crk-wraith-log.txt', buildLogText(events));
    toast(`log exported (${events.length} events)`, 'ok');
  });

  $('#btnLogCopy').addEventListener('click', async () => {
    let events;
    try {
      events = await fetchAllEvents();
    } catch (err) {
      toast(`log copy failed: ${err.message}`, 'err');
      return;
    }
    if (!events.length) {
      toast('log is empty', 'err');
      return;
    }
    const text = buildLogText(events);
    try {
      await navigator.clipboard.writeText(text);
      toast('log copied', 'ok');
    } catch (err) {
      toast('clipboard blocked — use download log', 'err');
    }
  });

  function reportStamp() {
    const d = new Date();
    const p = (n) => String(n).padStart(2, '0');
    return `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}`
      + `-${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}`;
  }

  function reportFilename(res) {
    const header = res.headers.get('content-disposition') || '';
    const match = /filename="?([^"\n;]+)"?/i.exec(header);
    // the server stamps its own name; fall back to a local stamp when the header is stripped
    return match ? match[1] : `crk-report-${reportStamp()}.md`;
  }

  $('#btnReport').addEventListener('click', async () => {
    const btn = $('#btnReport');
    if (btn.dataset.busy) return;
    btn.dataset.busy = '1';
    let res;
    try {
      res = await fetch('/api/report?format=md');
    } catch (err) {
      toast(`report failed: ${err.message}`, 'err');
      return;
    }
    if (!res.ok) {
      toast(`report failed: HTTP ${res.status}`, 'err');
      return;
    }
    try {
      const text = await res.text();
      downloadText(reportFilename(res), text, 'text/markdown');
      toast('report saved', 'ok');
    } catch (err) {
      toast(`report failed: ${err.message}`, 'err');
    } finally {
      delete btn.dataset.busy;
    }
  });

  $('#btnCopyReport').addEventListener('click', async () => {
    const btn = $('#btnCopyReport');
    if (btn.dataset.busy) return;
    btn.dataset.busy = '1';
    try {
      const res = await fetch('/api/report?format=md');
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const text = await res.text();
      const ok = await copyText(text);
      toast(ok ? `report copied (${text.length} chars)` : 'clipboard blocked — use run report to download',
            ok ? 'ok' : 'err');
    } catch (err) {
      toast(`copy failed: ${err.message}`, 'err');
    } finally {
      delete btn.dataset.busy;
    }
  });

  $('#btnDiagnostics').addEventListener('click', async () => {
    const btn = $('#btnDiagnostics');
    if (!btn || btn.dataset.busy) return;
    btn.dataset.busy = '1';
    try {
      const res = await fetch('/api/diagnostics');
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const text = await res.text();
      const header = res.headers.get('content-disposition') || '';
      const match = /filename="?([^"\n;]+)"?/i.exec(header);
      const stamp = new Date().toISOString().replace(/[-:]/g, '').slice(0, 15).replace('T', '-');
      downloadText(match ? match[1] : `crk-diagnostics-${stamp}.json`, text, 'application/json');
      toast('diagnostics downloaded', 'ok');
    } catch (err) {
      toast(`diagnostics failed: ${err.message}`, 'err');
    } finally {
      delete btn.dataset.busy;
    }
  });

  $('#btnReportHtml').addEventListener('click', async () => {
    const btn = $('#btnReportHtml');
    if (btn.dataset.busy) return;
    btn.dataset.busy = '1';
    let res;
    try {
      res = await fetch('/api/report?format=html');
    } catch (err) {
      toast(`report failed: ${err.message}`, 'err');
      delete btn.dataset.busy;
      return;
    }
    if (!res.ok) {
      toast(`report failed: HTTP ${res.status}`, 'err');
      delete btn.dataset.busy;
      return;
    }
    try {
      const text = await res.text();
      const header = res.headers.get('content-disposition') || '';
      const match = /filename="?([^"\n;]+)"?/i.exec(header);
      downloadText(match ? match[1] : `crk-report-${reportStamp()}.html`, text, 'text/html');
      toast('html report saved', 'ok');
    } catch (err) {
      toast(`report failed: ${err.message}`, 'err');
    } finally {
      delete btn.dataset.busy;
    }
  });

  /* ── config export / import ──────────────────────────────────── */
  $('#btnExport').addEventListener('click', () => {
    const cfg = (state.dirty && state.draft) ? state.draft : (state.snapshot?.config ?? state.draft);
    if (!cfg) return;
    downloadText('crk-wraith-config.json', JSON.stringify(cfg, null, 2), 'application/json');
    toast('config exported', 'ok');
  });

  $('#btnBackup').addEventListener('click', () => {
    const link = document.createElement('a');
    link.href = '/api/backup';
    link.download = '';
    document.body.appendChild(link);
    link.click();
    link.remove();
    toast('backup zip downloading', 'ok');
  });

  $('#btnRestore').addEventListener('click', () => $('#fileRestoreBackup').click());

  $('#fileRestoreBackup').addEventListener('change', async (ev) => {
    const file = ev.target.files && ev.target.files[0];
    ev.target.value = '';
    if (!file) return;
    let payload;
    try {
      const res = await fetch('/api/restore', {
        method: 'POST', headers: { 'Content-Type': 'application/zip' }, body: file,
      });
      payload = await res.json().catch(() => null);
      if (!res.ok) throw new Error(payload?.detail ? JSON.stringify(payload.detail) : `http ${res.status}`);
    } catch (err) {
      toast(`restore failed: ${err.message}`, 'err');
      return;
    }
    state.dirty = false;
    const macros = payload.macros || [];
    const profiles = payload.profiles || [];
    toast(`restored ${payload.templates.length} templates${payload.config ? ', config' : ''}`
      + `${macros.length ? `, ${macros.length} macro${macros.length === 1 ? '' : 's'}` : ''}`
      + `${profiles.length ? `, ${profiles.length} profile${profiles.length === 1 ? '' : 's'}` : ''}`
      + `${payload.app_settings ? ', app settings' : ''}`
      + `${payload.history_added ? `, ${payload.history_added} runs` : ''}`, 'ok');
    await pollState();
  });

  $('#btnImport').addEventListener('click', () => $('#fileImportConfig').click());

  $('#fileImportConfig').addEventListener('change', async (ev) => {
    const file = ev.target.files && ev.target.files[0];
    ev.target.value = '';                 // same file twice still fires change
    if (!file) return;
    let parsed;
    try {
      parsed = JSON.parse(await file.text());
    } catch (err) {
      toast(`invalid json: ${err.message}`, 'err');
      return;
    }
    if (state.dirty) {
      if (!confirm('replace the unsaved draft and the saved config?')) {
        ev.target.value = '';
        return;
      }
    }
    try {
      // api() sets the json content-type only for non-string bodies
      const saved = await api('/api/config', { method: 'PUT', body: parsed });
      exitCanvas();
      state.draft = structuredClone(saved);
      state.dirty = false;
      state.actionsKey = JSON.stringify(saved);
      renderDraft();
      resetProbe();
      toast('config imported', 'ok');
      await pollState();
    } catch (err) {
      toast(err.message, 'err');
    }
  });

  /* ── templates grid ──────────────────────────────────────────── */
  let templatesKey = '';

  function templateUsage(name) {
    const cfg = (state.snapshot && state.snapshot.config) || {};
    const used = [];
    for (const action of cfg.actions || []) {
      if (action.template === name) used.push(action.name);
      if (action.gate_template === name) used.push(`gate of ${action.name}`);
    }
    if (cfg.stop_template === name) used.push('stop');
    if (cfg.quiet_template === name) used.push('quiet');
    return used;
  }

  function renderTemplates(list) {
    const usage = new Map(list.map((t) => [t.name, templateUsage(t.name)]));
    const key = list.map((t) => `${t.name}:${t.updated}:${(usage.get(t.name) || []).join(',')}`).join('|');
    if (key === templatesKey) return;
    templatesKey = key;

    const grid = $('#tplGrid');
    grid.innerHTML = '';
    $('#tplEmpty').hidden = list.length > 0;
    const usedCount = list.filter((t) => (usage.get(t.name) || []).length).length;
    const summary = $('#tplViewSummary');
    if (summary) {
      summary.textContent = list.length
        ? `${list.length} ${list.length === 1 ? 'template' : 'templates'} · ${usedCount} used · ${list.length - usedCount} unused`
        : 'no templates yet';
    }
    for (const tpl of list) {
      const used = usage.get(tpl.name) || [];
      const useText = used.length ? `used by ${used.join(', ')}` : 'unused';
      const card = document.createElement('div');
      card.className = 'tpl';
      card.innerHTML = `
        <div class="tpl-thumb">
          <img src="/api/templates/${encodeURIComponent(tpl.name)}?t=${tpl.updated}" alt="${esc(tpl.name)}" loading="lazy">
          <span class="tpl-use${used.length ? ' on' : ''}">${esc(useText)}</span>
        </div>
        <div class="tpl-info">
          <div class="tpl-name" title="${esc(tpl.name)}">${esc(tpl.name)}.png</div>
          <span class="tpl-dims">${tpl.width}×${tpl.height}</span>
          <div class="tpl-actions">
            <button class="btn sm icon ghost tpl-rec" title="Recapture this template from the live screen" aria-label="Recapture ${esc(tpl.name)}">↻</button>
            <button class="btn sm icon ghost tpl-ren" title="Rename template" aria-label="Rename ${esc(tpl.name)}">✎</button>
            <button class="btn sm icon ghost danger tpl-del" title="Delete template" aria-label="Delete ${esc(tpl.name)}">✕</button>
          </div>
        </div>`;
      card.querySelector('.tpl-rec').addEventListener('click', () => {
        const nameField = $('#tplName');
        if (nameField) nameField.value = tpl.name;
        setView('control');
        const pv = $('#preview');
        if (pv && pv.scrollIntoView) pv.scrollIntoView({ block: 'center' });
        startCapture();
      });
      card.querySelector('.tpl-ren').addEventListener('click', async () => {
        const answer = window.prompt(`New name for ${tpl.name}`, tpl.name);
        if (answer === null) return;
        const value = answer.trim();
        if (!value || value === tpl.name) return;
        try {
          const res = await api('/api/templates/rename', { method: 'POST', body: { old: tpl.name, new: value } });
          if (res.template.name === tpl.name) {
            toast(`name unchanged: ${tpl.name}`, 'ok');     // sanitised to the same slug — keep the draft
            templatesKey = '';
            await pollState();
            return;
          }
          // the server rewrote action.template / stop_template: adopt the saved config, even over a dirty draft
          const dropped = state.dirty;
          const note = dropped ? ' · server config applied, draft replaced' : '';
          const pins = res.profiles_updated && res.profiles_updated.length
            ? ` · profile${res.profiles_updated.length > 1 ? 's' : ''} updated: ${res.profiles_updated.join(', ')}`
            : '';
          toast(`renamed ${tpl.name} → ${res.template.name}${note}${pins}`, 'ok');
          templatesKey = '';
          resetProbe();
          if (!state.roiDraw) {
            // a live ROI draw still points at the old name; leave the draft dirty so it is not swapped under it
            state.dirty = false;
            state.actionsKey = '';
          }
          await pollState();
          await pollEvents();
        } catch (err) {
          toast(err.message, 'err');
        }
      });
      card.querySelector('.tpl-del').addEventListener('click', async () => {
        try {
          const res = await api(`/api/templates/${encodeURIComponent(tpl.name)}`, { method: 'DELETE' });
          const refs = (res && res.references) || {};
          const who = [];
          if ((refs.actions || []).length) who.push(`action${refs.actions.length > 1 ? 's' : ''} ${refs.actions.join(', ')}`);
          if ((refs.gates || []).length) who.push(`gate of ${refs.gates.join(', ')}`);
          if (refs.stop) who.push('stop template');
          if (who.length) toast(`removed ${tpl.name}.png — still used by ${who.join('; ')}`, 'warn');
          else toast(`removed ${tpl.name}.png`, 'ok');
          templatesKey = '';
          resetProbe();
          await pollState();
          await pollEvents();
        } catch (err) {
          toast(err.message, 'err');
        }
      });
      grid.appendChild(card);
    }
  }

  const dropZone = $('#dropZone');
  dropZone.addEventListener('click', () => toast('Use the Control tab to capture, or drop PNG files here'));

  // dropping a file outside the zone would make the browser open it and leave the dashboard
  ['dragover', 'drop'].forEach((name) => {
    window.addEventListener(name, (ev) => ev.preventDefault());
  });

  ['dragenter', 'dragover'].forEach((name) => {
    dropZone.addEventListener(name, (ev) => { ev.preventDefault(); dropZone.classList.add('over'); });
  });
  ['dragleave', 'drop'].forEach((name) => {
    dropZone.addEventListener(name, (ev) => { ev.preventDefault(); dropZone.classList.remove('over'); });
  });

  dropZone.addEventListener('drop', async (ev) => {
    const files = [...(ev.dataTransfer?.files || [])].filter((f) => f.type === 'image/png' || f.name.toLowerCase().endsWith('.png'));
    if (!files.length) {
      toast('drop PNG files', 'err');
      return;
    }
    for (const file of files) {
      try {
        const dataUrl = await new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(String(reader.result));
          reader.onerror = () => reject(new Error(`could not read ${file.name}`));
          reader.readAsDataURL(file);
        });
        const name = file.name.replace(/\.png$/i, '');
        const info = await api('/api/templates', { method: 'POST', body: { name, png: dataUrl } });
        toast(`saved ${info.name}.png`, 'ok');
      } catch (err) {
        toast(`${file.name}: ${err.message}`, 'err');
      }
    }
    templatesKey = '';
    resetProbe();
    await pollState();
    await pollEvents();
  });

  /* ── doctor panel ────────────────────────────────────────────── */
  const DOC_STATUS = { ok: 'ok', warn: 'warn', fail: 'err' };

  function doctorRowHtml(check) {
    const cls = DOC_STATUS[check.status] || 'err';
    const hint = cls !== 'ok' && check.hint ? `<div class="doc-hint">${esc(check.hint)}</div>` : '';
    return `<div class="doc-row ${cls}">
      <div class="doc-top">
        <span class="doc-name" title="${esc(check.name)}">${esc(check.name)}</span>
        <span class="pill ${cls}">${esc(check.status)}</span>
      </div>
      <div class="doc-detail">${esc(check.detail)}</div>
      ${hint}
    </div>`;
  }

  function renderDoctor(res) {
    const checks = Array.isArray(res.checks) ? res.checks : [];
    const counts = { ok: 0, warn: 0, fail: 0 };
    for (const check of checks) {
      const bucket = check.status === 'ok' ? 'ok' : check.status === 'warn' ? 'warn' : 'fail';
      counts[bucket] += 1;
    }
    $('#doctorSummary').textContent = res.ok
      ? 'all checks passed'
      : `${counts.ok} ok · ${counts.warn} warn · ${counts.fail} fail`;
    $('#doctorRows').innerHTML = checks.map(doctorRowHtml).join('');
  }

  $('#btnDoctor').addEventListener('click', async () => {
    const btn = $('#btnDoctor');
    btn.disabled = true;
    btn.textContent = 'Running…';
    try {
      renderDoctor(await api('/api/doctor'));
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      btn.disabled = false;
      btn.textContent = 'Run checks';
    }
  });

  /* ── speed view ──────────────────────────────────────────────── */
  $('#btnCopyLua').addEventListener('click', async () => {
    const text = $('#luaCode').textContent;
    try {
      await navigator.clipboard.writeText(text);
      toast('lua copied', 'ok');
    } catch (err) {
      toast('clipboard blocked — select and copy manually', 'err');
    }
  });

  /* ── theme: dark by default, animated rgb hue optional ───────── */
  const THEME_KEY = 'crk-theme';

  const ACCENTS = new Set(['dark', 'teal', 'lime', 'sky', 'rose', 'rgb']);
  let lastAccent = 'dark';

  function applyTheme(theme) {
    const name = ACCENTS.has(theme) ? theme : 'dark';
    const rgb = name === 'rgb';
    const root = document.documentElement;
    if (rgb) {
      root.dataset.theme = 'rgb';
      delete root.dataset.accent;
    } else {
      delete root.dataset.theme;
      if (name === 'dark') delete root.dataset.accent;
      else root.dataset.accent = name;
      lastAccent = name;
    }
    const btn = $('#btnTheme');
    btn.classList.toggle('rgb-on', rgb);
    btn.setAttribute('aria-pressed', rgb ? 'true' : 'false');
    btn.title = rgb ? 'rgb hue theme on — click for dark' : 'rgb hue theme';
    $$('.theme-swatch').forEach((el) => el.classList.toggle('on', el.dataset.accent === name));
    try { localStorage.setItem(THEME_KEY, name); } catch (err) { /* storage blocked */ }
  }

  function initTheme() {
    let saved = 'dark';
    try { saved = localStorage.getItem(THEME_KEY) || 'dark'; } catch (err) { saved = 'dark'; }
    applyTheme(ACCENTS.has(saved) ? saved : 'dark');
  }

  $('#btnTheme').addEventListener('click', () => {
    const rgb = document.documentElement.dataset.theme === 'rgb';
    applyTheme(rgb ? lastAccent : 'rgb');
  });
  $('#btnThemes').addEventListener('click', () => {
    const panel = $('#themePanel');
    panel.hidden = !panel.hidden;
    $('#btnThemes').setAttribute('aria-expanded', panel.hidden ? 'false' : 'true');
  });
  $('#themePanel').addEventListener('click', (ev) => {
    const sw = ev.target.closest('.theme-swatch');
    if (sw) applyTheme(sw.dataset.accent);
  });

  /* ── update button with short changelog ──────────────────────── */
  function renderUpdate() {
    const info = state.update;
    if (!info) return;
    $('#updCurrent').textContent = `v${info.version}`;
    $('#updLink').href = info.url || 'https://github.com/ezurinho/crk-wraith/releases';
    const status = $('#updStatus');
    const pill = $('#btnUpdate');
    const pillLabel = $('#updLabel');
    const fresh = !!(info.update_available && info.latest);
    // 1.67.0: the update pill (and any retry/error label) only shows when a
    // newer release really exists. Up to date or a failed check keeps it hidden.
    pill.hidden = !fresh;
    if (info.checked) {
      if (info.error) {
        status.textContent = info.error;
        status.className = 'update-status err';
        pill.dataset.state = 'err';
        pillLabel.textContent = 'update';
      } else if (fresh) {
        status.textContent = info.skipped
          ? `v${info.latest} is out on github (skipped)`
          : `v${info.latest} is out on github`;
        status.className = info.skipped ? 'update-status' : 'update-status new';
        pill.dataset.state = 'new';
        pillLabel.textContent = `update v${info.latest}`;
      } else {
        status.textContent = `up to date · latest on github is v${info.latest || info.version}`;
        status.className = 'update-status ok';
        pill.dataset.state = 'ok';
        pillLabel.textContent = 'update';
      }
    } else {
      status.textContent = 'latest changes';
      status.className = 'update-status';
      pill.dataset.state = 'idle';
      pillLabel.textContent = 'update';
    }
    // 1.86.0: auto-update row: the server downloads, checks the SHA-256, installs and restarts.
    const up = info.updater || {};
    const upState = up.state || 'idle';
    const upBusy = upState === 'checking' || upState === 'downloading' || upState === 'verifying' || upState === 'installing';
    const applyBox = $('#updApply');
    const applyText = $('#updApplyText');
    const applyBtn = $('#btnUpdateApply');
    if (applyBox && applyText && applyBtn) {
      const upLatest = up.latest || info.latest || '';
      const upLines = {
        checking: 'checking github for a newer version…',
        downloading: `downloading v${upLatest}…`,
        verifying: `checking the SHA-256 of v${upLatest}…`,
        installing: `installing v${upLatest} — the app restarts by itself`,
        ready: up.message || `v${upLatest} is ready`,
        waiting: up.message || `v${upLatest} is out — waiting for the bot to stop`,
      };
      let applyLine = upLines[upState] || '';
      let applyClass = 'update-apply-text';
      if (upState === 'error' && up.error) {
        applyLine = `update failed: ${up.error}`;
        applyClass = 'update-apply-text err';
      } else if (!applyLine) {
        applyLine = info.skipped
          ? `you skipped v${info.latest} — auto update stays off for this version`
          : (up.auto ? 'updates install by themselves when the bot is idle' : 'auto update is off — press update now');
      }
      applyText.textContent = applyLine;
      applyText.className = applyClass;
      applyBox.hidden = !fresh && upState === 'idle';
      applyBtn.hidden = upBusy;
      applyBtn.disabled = upBusy;
      applyBtn.textContent = upState === 'error' ? 'try again' : 'update now';
      const skipBtn = $('#btnUpdateSkip');
      if (skipBtn) {
        skipBtn.hidden = !fresh;
        skipBtn.disabled = upBusy;
        skipBtn.textContent = info.skipped ? 'unskip' : 'skip';
        skipBtn.title = info.skipped
          ? 'stop skipping this version: it shows again'
          : 'skip this version: auto update stays off until a newer one is out';
      }
    }
    const entries = (info.changelog || []).slice(0, 4);
    const rows = entries.map((entry, index) => {
      const bullets = entry.bullets || [];
      const show = index === 0 ? bullets.slice(0, 3) : bullets.slice(0, 1);
      const note = index === 0 && fresh
        ? `<div class="changelog-note">v${esc(info.latest)}: ${esc(bullets[0] || 'bug fixes')}</div>` : '';
      return `<div class="update-ver"><b>v${esc(entry.version)}</b><span>${esc(entry.date || '')}</span></div>`
        + note + `<ul>${show.map((b) => `<li>${esc(b)}</li>`).join('')}</ul>`;
    });
    const releaseUrl = info.url || 'https://github.com/ezurinho/crk-wraith/releases';
    // 1.78.0: an installed desktop app updates with the Setup installer, not the source zip.
    const setupName = info.installer_asset || `CRK-Wraith-Setup-${info.latest}.exe`;
    const zipUrl = (fresh && (info.installer_url || info.download_url))
      || (fresh && releaseUrl.includes('/releases/tag/')
        ? `${releaseUrl.replace('/releases/tag/', '/releases/download/')}/${setupName}`
        : releaseUrl);
    const sumHref = info.installer_checksum_url || info.checksum_url || '';
    const sumUrl = fresh && sumHref
      ? ` · <a class="changelog-link" href="${esc(sumHref)}" target="_blank" rel="noopener">SHA256SUMS</a>`
      : '';
    const shownAsset = info.installer_asset || info.asset;
    const assetNote = fresh && shownAsset ? `<div class="changelog-note">asset ${esc(shownAsset)} · check the SHA-256 before running</div>` : '';
    const link = fresh
      ? `${assetNote}<a class="changelog-link" href="${esc(zipUrl)}" target="_blank" rel="noopener">download v${esc(info.latest)} from github →</a>${sumUrl}`
      : '';
    $('#updList').innerHTML = rows.join('') + link || '<div class="update-status">no changelog entries</div>';
    document.title = fresh ? `update v${info.latest} · CRK Wraith` : 'CRK Wraith';
  }

  // 1.84.0: two update reads start together on boot (cached changelog and the
  // automatic GitHub check). A sequence number keeps the older answer from
  // overwriting the newer one, so a slow unchecked reply can no longer hide
  // the "up to date" line the automatic check already painted.
  let updateSeq = 0;
  async function loadUpdate(check = false) {
    const my = ++updateSeq;
    try {
      const info = await api(`/api/update${check ? '?check=1' : ''}`);
      if (my !== updateSeq) return paintWhatsNew(info);
      state.update = info;
      renderUpdate();
      paintWhatsNew(info);
    } catch (err) {
      toast(`update info failed: ${err.message}`, 'err');
    }
  }

  // 1.86.0: the snapshot carries the updater status; repaint the panel only when it changes.
  let updaterSeen = '';
  function syncUpdater() {
    const up = state.snapshot && state.snapshot.updater;
    if (!up || !state.update) return;
    const cur = state.update.updater || {};
    const key = [up.state || 'idle', up.latest || '', up.message || '', up.error || ''].join('|');
    if (key === updaterSeen) return;
    if (Number(up.at || 0) < Number(cur.at || 0)) return;
    updaterSeen = key;
    state.update.updater = up;
    renderUpdate();
  }

  /* ── automatic update check (1.74.0) ───────────────────────────── */
  // Runs on open, every 10 minutes and whenever the window regains focus or
  // becomes visible again. The pill, the tab title and one toast announce a
  // newer release by themselves; nothing shows when the version is current.
  const UPDATE_EVERY_MS = 10 * 60 * 1000;
  const UPDATE_FOCUS_GAP_MS = 60 * 1000;
  let updateAutoAt = 0;
  let updateAnnounced = '';

  async function autoCheckUpdate(force = false) {
    if (state.updateBusy) return null;
    const now = Date.now();
    if (!force && now - updateAutoAt < UPDATE_FOCUS_GAP_MS) return null;
    updateAutoAt = now;
    const my = ++updateSeq;
    try {
      const info = await api('/api/update?check=1');
      if (my !== updateSeq) return null;
      state.update = info;
      renderUpdate();
      paintWhatsNew(info);
    } catch (err) {
      return null;
    }
    const info = state.update;
    if (info && info.update_available && info.latest && info.latest !== updateAnnounced) {
      updateAnnounced = String(info.latest);
      toast(`update v${info.latest} is out · open update`, 'ok');
    }
    return info;
  }

  /* ── desktop app card (1.93.0, 1.94.0) ───────────────────────── */
  // Version, mode, data folder, saved window size, the tray pill and the
  // desktop toggles: start with Windows, close to tray, notify when a run
  // ends, global hotkeys and always on top. The toggles save to
  // config/app.json through /api/app/settings; in demo mode nothing touches
  // this PC.
  function backupAgo(seconds) {
    const s = Math.max(0, Math.round(Number(seconds) || 0));
    if (s < 60) return 'just now';
    if (s < 3600) return `${Math.floor(s / 60)} min ago`;
    if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
    return `${Math.floor(s / 86400)} d ago`;
  }

  function backupWhen(ms) {
    const d = new Date(Number(ms) * 1000);
    if (Number.isNaN(d.getTime())) return '';
    const pad = (n) => String(n).padStart(2, '0');
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
  }

  function backupSize(bytes) {
    const n = Number(bytes) || 0;
    return n >= 1024 * 1024 ? `${(n / (1024 * 1024)).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`;
  }

  const backupPreviews = new Map();
  let lastBackupItems = [];

  function previewBackupLines(data) {
    const lines = [];
    const files = (n) => `${n} file${n === 1 ? '' : 's'}`;
    const cfg = data.config || {};
    if (cfg.present) {
      const stop = cfg.stop_template ? ` · stop ${cfg.stop_template}` : '';
      lines.push(`config: ${Number(cfg.actions) || 0} actions (${Number(cfg.enabled) || 0} on) · tick ${Number(cfg.tick_ms) || 0} ms${stop}`);
    } else {
      lines.push('config: none');
    }
    const group = (label, g) => {
      const count = Number(g?.count) || 0;
      if (!count) return `${label}: none`;
      const names = (g.names || []).join(', ');
      return `${label}: ${count} — ${(g.new || []).length} new, ${(g.replaces || []).length} replace: ${names}`;
    };
    lines.push(group('templates', data.templates));
    lines.push(group('macros', data.macros));
    lines.push(group('profiles', data.profiles));
    const app = data.app_settings || {};
    if (app.present) {
      const s = app.settings || {};
      lines.push(`app settings: auto backup ${s.auto_backup ? 'on' : 'off'} · keep ${Number(s.backup_keep) || 5}`
        + ` · connect on start ${s.connect_on_start ? 'on' : 'off'}`);
    } else {
      lines.push('app settings: none');
    }
    const hist = data.history || {};
    lines.push(`history: ${Number(hist.runs) || 0} runs, ${Number(hist.new) || 0} new`);
    const sched = data.schedule || {};
    lines.push(sched.present ? `schedule: ${Number(sched.runs_done) || 0} runs done` : 'schedule: none');
    const ch = data.changes || {};
    lines.push(`restore would add ${files(Number(ch.new) || 0)} and replace ${files(Number(ch.replaces) || 0)}`);
    return lines;
  }

  function renderBackupPreview(data) {
    const panel = document.createElement('div');
    panel.className = 'backup-preview-panel';
    const title = document.createElement('div');
    title.className = 'backup-preview-title';
    title.textContent = 'backup contents';
    panel.appendChild(title);
    for (const text of previewBackupLines(data)) {
      const line = document.createElement('div');
      line.className = 'backup-preview-line';
      line.textContent = text;
      panel.appendChild(line);
    }
    return panel;
  }

  async function previewSavedBackup(name) {
    if (!name) return;
    if (backupPreviews.has(name)) {
      backupPreviews.delete(name);
      renderBackupList(lastBackupItems);
      return;
    }
    let res;
    let payload;
    try {
      res = await fetch(`/api/backups/${encodeURIComponent(name)}/preview`);
      payload = await res.json().catch(() => null);
      if (!res.ok) {
        const detail = payload?.detail;
        throw new Error(detail ? (typeof detail === 'string' ? detail : JSON.stringify(detail)) : `http ${res.status}`);
      }
    } catch (err) {
      toast(`preview failed: ${err.message}`, 'err');
      return;
    }
    backupPreviews.set(name, payload || {});
    renderBackupList(lastBackupItems);
    toast(`backup preview: ${name}`, 'ok');
  }

  function downloadSavedBackup(name) {
    if (!name) return;
    const link = document.createElement('a');
    link.href = `/api/backups/${encodeURIComponent(name)}/download`;
    link.download = name;
    document.body.appendChild(link);
    link.click();
    link.remove();
    toast(`backup downloading: ${name}`, 'ok');
  }

  async function importBackupFile(file) {
    if (!file) return;
    let res;
    let payload;
    try {
      res = await fetch('/api/backups/import', {
        method: 'POST', headers: { 'Content-Type': 'application/zip' }, body: file,
      });
      payload = await res.json().catch(() => null);
      if (!res.ok) {
        const detail = payload?.detail;
        throw new Error(detail ? (typeof detail === 'string' ? detail : JSON.stringify(detail)) : `http ${res.status}`);
      }
    } catch (err) {
      toast(`import failed: ${err.message}`, 'err');
      return;
    }
    paintBackup(payload.backup || {});
    toast(`backup imported: ${payload.name}`, 'ok');
  }

  async function restoreSavedBackup(name, btn) {
    if (!name || (btn && btn.disabled)) return;
    if (!confirm(`restore ${name}? this replaces the config, templates, macros and profiles in this home`)) return;
    if (btn) btn.disabled = true;
    try {
      const res = await api(`/api/backups/${encodeURIComponent(name)}/restore`, { method: 'POST', body: {} });
      state.dirty = false;
      backupPreviews.clear();
      paintBackup(res.backup || {});
      const macros = res.macros || [];
      const profiles = res.profiles || [];
      toast(`restored ${(res.templates || []).length} templates${res.config ? ', config' : ''}`
        + `${macros.length ? `, ${macros.length} macro${macros.length === 1 ? '' : 's'}` : ''}`
        + `${profiles.length ? `, ${profiles.length} profile${profiles.length === 1 ? '' : 's'}` : ''}`
        + `${res.app_settings ? ', app settings' : ''}`, 'ok');
      await loadAppInfo();
      await pollState();
    } catch (err) {
      toast(`restore failed: ${err.message}`, 'err');
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function deleteSavedBackup(name, btn) {
    if (!name || (btn && btn.disabled)) return;
    if (!confirm(`delete backup ${name}?`)) return;
    if (btn) btn.disabled = true;
    try {
      const res = await api(`/api/backups/${encodeURIComponent(name)}`, { method: 'DELETE' });
      backupPreviews.delete(name);
      paintBackup(res.backup || {});
      toast(`backup deleted: ${name}`, 'ok');
    } catch (err) {
      toast(`delete failed: ${err.message}`, 'err');
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  function renderBackupList(items) {
    const box = $('#backupList');
    if (!box) return;
    const rows = Array.isArray(items) ? items : [];
    lastBackupItems = rows;
    const present = new Set(rows.map((row) => row.name));
    for (const key of [...backupPreviews.keys()]) {
      if (!present.has(key)) backupPreviews.delete(key);
    }
    box.textContent = '';
    if (!rows.length) {
      const empty = document.createElement('div');
      empty.className = 'backup-empty';
      empty.textContent = 'no saved backups yet — save backup writes one in the backups folder';
      box.appendChild(empty);
      return;
    }
    rows.forEach((row) => {
      const item = document.createElement('div');
      item.className = 'backup-item';
      const line = document.createElement('div');
      line.className = 'backup-row';
      const name = document.createElement('span');
      name.className = 'backup-name';
      name.textContent = backupWhen(row.mtime);
      name.title = row.name || '';
      const size = document.createElement('span');
      size.className = 'backup-size';
      size.textContent = backupSize(row.bytes);
      const pv = document.createElement('button');
      pv.type = 'button';
      pv.className = 'btn sm ghost backup-preview';
      pv.textContent = backupPreviews.has(row.name) ? 'hide' : 'preview';
      pv.title = `preview what ${row.name} holds before restore`;
      pv.addEventListener('click', () => previewSavedBackup(row.name));
      const dl = document.createElement('button');
      dl.type = 'button';
      dl.className = 'btn sm ghost backup-download';
      dl.textContent = 'download';
      dl.title = `download ${row.name}`;
      dl.addEventListener('click', () => downloadSavedBackup(row.name));
      const restore = document.createElement('button');
      restore.type = 'button';
      restore.className = 'btn sm ghost backup-restore';
      restore.textContent = 'restore';
      restore.title = `restore ${row.name} into this home`;
      restore.addEventListener('click', () => restoreSavedBackup(row.name, restore));
      const del = document.createElement('button');
      del.type = 'button';
      del.className = 'btn sm ghost danger backup-delete';
      del.textContent = 'delete';
      del.title = `delete ${row.name}`;
      del.addEventListener('click', () => deleteSavedBackup(row.name, del));
      line.append(name, size, dl, restore, del);
      line.insertBefore(pv, dl);
      item.appendChild(line);
      if (backupPreviews.has(row.name)) item.appendChild(renderBackupPreview(backupPreviews.get(row.name)));
      box.appendChild(item);
    });
  }

  function paintBackup(bk) {
    const bkEl = $('#appBackup');
    if (!bkEl) return;
    const when = bk.last_at ? backupAgo(Date.now() / 1000 - Number(bk.last_at)) : '';
    const stateText = bk.auto ? 'auto on' : 'auto off';
    bkEl.textContent = when ? `${stateText} · last ${when}` : `${stateText} · no backup yet`;
    bkEl.title = bk.folder ? `${Number(bk.count) || 0} backup zip(s) in ${bk.folder}` : '';
    renderBackupList(bk.items || []);
  }

  function paintAppInfo(info) {
    if (!info) return;
    const ver = $('#appVersion');
    if (ver) ver.textContent = 'v' + (info.version || '—');
    const pill = $('#appModePill');
    if (pill) pill.textContent = info.mode || 'app';
    const home = $('#appHome');
    if (home) {
      home.textContent = info.home || '—';
      home.title = info.home || '';
    }
    const win = info.window || {};
    const winEl = $('#appWindow');
    if (winEl) {
      winEl.textContent = win.width ? `${win.width} × ${win.height}${win.maximized ? ' · maximized' : ''}` : 'default';
      winEl.title = 'saved in config/window.json and restored next time';
    }
    const auto = info.autostart || {};
    const box = $('#appAutostart');
    if (box) {
      box.checked = !!auto.enabled;
      box.disabled = !auto.supported;
      box.title = auto.supported ? (auto.command || 'start with Windows') : 'Windows only';
    }
    const desk = info.desktop || {};
    const trayPill = $('#appTrayPill');
    if (trayPill) {
      trayPill.textContent = desk.tray ? 'tray on' : 'tray off';
      trayPill.title = desk.tray
        ? 'the tray icon is on — right click it for the menu'
        : (desk.tray_available ? 'the tray icon shows when the desktop window runs' : 'tray icon needs Windows');
    }
    for (const [id, key] of [['#appConnect', 'connect_on_start'], ['#appCloseTray', 'close_to_tray'],
                              ['#appNotify', 'notify_run_end'], ['#appSound', 'notify_sound'],
                              ['#appHotkeys', 'hotkeys'], ['#appOnTop', 'on_top'],
                              ['#appAutoBackup', 'auto_backup']]) {
      const el = $(id);
      if (el) el.checked = !!desk[key];
    }
    paintBackup(info.backup || {});
    const keepBtn = $('#appBackupKeep');
    if (keepBtn) {
      const keep = Number(desk.backup_keep) || 5;
      keepBtn.textContent = `keep ${keep}`;
      keepBtn.title = `how many backup zips to keep: 3, 5, 10 or 20 (now ${keep})`;
    }
    const hint = $('#appHotkeysHint');
    if (hint) {
      const failed = desk.hotkeys_failed || [];
      hint.textContent = failed.length
        ? `in use by another app: ${failed.join(', ')}`
        : (desk.hotkeys_text || 'Ctrl+Alt+S start / stop · Ctrl+Alt+P pause · Ctrl+Alt+F finish · Ctrl+Alt+R run routine · Ctrl+Alt+O show window');
      hint.classList.toggle('warn', failed.length > 0);
    }
  }

  async function loadAppInfo() {
    try {
      paintAppInfo(await api('/api/app'));
    } catch (err) {
      /* the card keeps its placeholders when the app info cannot load */
    }
  }

  if ($('#appAutostart')) {
    $('#appAutostart').addEventListener('change', async (ev) => {
      const want = ev.target.checked;
      ev.target.disabled = true;
      try {
        const info = await api('/api/app/autostart', { method: 'POST', body: { enabled: want } });
        paintAppInfo(info);
        toast(want ? 'start with Windows on' : 'start with Windows off', 'ok');
      } catch (err) {
        ev.target.checked = !want;
        toast('start with Windows failed: ' + err.message, 'err');
      } finally {
        ev.target.disabled = false;
      }
    });
  }

  const APP_TOGGLES = [
    ['#appConnect', 'connect_on_start', 'connect on start'],
    ['#appCloseTray', 'close_to_tray', 'close to tray'],
    ['#appNotify', 'notify_run_end', 'run end notify'],
    ['#appSound', 'notify_sound', 'run end sound'],
    ['#appHotkeys', 'hotkeys', 'global hotkeys'],
    ['#appOnTop', 'on_top', 'always on top'],
    ['#appAutoBackup', 'auto_backup', 'auto backup'],
  ];
  for (const [id, key, label] of APP_TOGGLES) {
    const el = $(id);
    if (!el) continue;
    el.addEventListener('change', async (ev) => {
      const want = ev.target.checked;
      ev.target.disabled = true;
      try {
        const info = await api('/api/app/settings', { method: 'POST', body: { [key]: want } });
        paintAppInfo(info);
        toast(`${label} ${want ? 'on' : 'off'}`, 'ok');
      } catch (err) {
        ev.target.checked = !want;
        toast(`${label} failed: ` + err.message, 'err');
      } finally {
        ev.target.disabled = false;
      }
    });
  }

  if ($('#appBackupKeep')) {
    const KEEP_CHOICES = [3, 5, 10, 20];
    $('#appBackupKeep').addEventListener('click', async (ev) => {
      const btn = ev.currentTarget;
      const now = Number((btn.textContent || '').replace(/[^0-9]/g, '')) || 5;
      const next = KEEP_CHOICES[(KEEP_CHOICES.indexOf(now) + 1) % KEEP_CHOICES.length];
      btn.disabled = true;
      try {
        const info = await api('/api/app/settings', { method: 'POST', body: { backup_keep: next } });
        paintAppInfo(info);
        toast(`backup keep ${next}`, 'ok');
      } catch (err) {
        toast('backup keep failed: ' + err.message, 'err');
      } finally {
        btn.disabled = false;
      }
    });
  }

  if ($('#btnSaveBackup')) {
    $('#btnSaveBackup').addEventListener('click', async () => {
      const btn = $('#btnSaveBackup');
      if (btn.disabled) return;
      btn.disabled = true;
      try {
        const res = await api('/api/backup/save', { method: 'POST', body: {} });
        paintBackup(res.backup || {});
        toast(`backup saved: ${res.name}`, 'ok');
      } catch (err) {
        toast(err.message, 'err');
      } finally {
        btn.disabled = false;
      }
    });
  }

  if ($('#btnImportBackup')) {
    $('#btnImportBackup').addEventListener('click', () => $('#fileImportBackup').click());
    $('#fileImportBackup').addEventListener('change', async (ev) => {
      const file = ev.target.files && ev.target.files[0];
      ev.target.value = '';
      if (!file) return;
      await importBackupFile(file);
    });
  }

  if ($('#btnOpenHome')) {
    $('#btnOpenHome').addEventListener('click', async () => {
      try {
        await api('/api/app/open-folder', { method: 'POST' });
        toast('data folder opened', 'ok');
      } catch (err) {
        toast(err.message, 'err');
      }
    });
  }

  /* ── what's new after an update (1.95.0) ─────────────────────── */
  // Shown once per version, only when a previous version was already seen
  // (a fresh install just remembers the version). "got it" stores the
  // version in localStorage crk-whatsnew so it never shows again.
  const WHATS_KEY = 'crk-whatsnew';
  const SEEN_KEY = 'crk-seen-version';

  function shortBullet(text) {
    const raw = String(text || '').trim();
    if (raw.length <= 160) return raw;
    const cut = raw.slice(0, 160);
    const stop = cut.search(/[.!?](\s|$)/);
    if (stop >= 40) return cut.slice(0, stop + 1);
    const space = cut.lastIndexOf(' ');
    return (space > 60 ? cut.slice(0, space) : cut).replace(/[.,;:—-]+$/, '') + '…';
  }

  function paintWhatsNew(info) {
    const card = $('#whatsNew');
    if (!card || !info) return;
    const version = String(info.version || '');
    if (!version) return;
    let seen = '';
    let dismissed = '';
    try {
      seen = localStorage.getItem(SEEN_KEY) || '';
      dismissed = localStorage.getItem(WHATS_KEY) || '';
    } catch (err) { /* private mode: keep the card hidden */ }
    if (!seen) {
      try { localStorage.setItem(SEEN_KEY, version); } catch (err) { /* ignore */ }
      card.hidden = true;
      return;
    }
    const entries = info.changelog || [];
    const entry = entries.find((row) => row.version === version) || entries[0];
    if (seen === version || dismissed === version || !entry) {
      card.hidden = true;
      return;
    }
    const ver = $('#whatsNewVersion');
    if (ver) ver.textContent = 'v' + version;
    const list = $('#whatsNewList');
    if (list) {
      list.innerHTML = '';
      for (const bullet of (entry.bullets || []).slice(0, 3)) {
        const li = document.createElement('li');
        li.textContent = shortBullet(bullet);
        li.title = bullet;
        list.appendChild(li);
      }
    }
    card.hidden = false;
  }

  if ($('#btnWhatsNew')) {
    $('#btnWhatsNew').addEventListener('click', () => {
      const version = String((state.update && state.update.version) || '');
      try {
        if (version) localStorage.setItem(WHATS_KEY, version);
        localStorage.setItem(SEEN_KEY, version);
      } catch (err) { /* ignore */ }
      const card = $('#whatsNew');
      if (card) card.hidden = true;
      toast("what's new closed", 'ok');
    });
  }

  /* ── get started card (1.95.0) ───────────────────────────────── */
  // Three steps to the first run: connect, capture a template, start the
  // engine. Hidden when all three are done or after dismiss; the dismiss
  // flag lives in localStorage crk-start-dismissed.
  const START_KEY = 'crk-start-dismissed';

  function startDismissed() {
    try { return localStorage.getItem(START_KEY) === '1'; } catch (err) { return false; }
  }

  function paintStartCard(snap) {
    const card = $('#startCard');
    if (!card) return;
    const device = (snap && snap.device) || {};
    const templates = (snap && snap.templates) || [];
    const engine = (snap && snap.engine) || {};
    const history = engine.history || [];
    const steps = {
      connect: !!device.connected,
      capture: templates.length > 0,
      run: !!engine.running || history.length > 0,
    };
    const done = steps.connect && steps.capture && steps.run;
    card.hidden = done || startDismissed();
    const rows = { connect: '#startStepConnect', capture: '#startStepCapture', run: '#startStepRun' };
    for (const [name, sel] of Object.entries(rows)) {
      const row = $(sel);
      if (row) row.classList.toggle('done', steps[name]);
    }
    const buttons = { '#btnStartConnect': steps.connect, '#btnStartRun': steps.run };
    for (const [sel, ok] of Object.entries(buttons)) {
      const btn = $(sel);
      if (btn) btn.disabled = ok;
    }
  }

  if ($('#btnStartConnect')) {
    $('#btnStartConnect').addEventListener('click', () => {
      const btn = $('#btnAutoConnect');
      if (btn) btn.click();
    });
  }
  if ($('#btnStartCapture')) {
    $('#btnStartCapture').addEventListener('click', () => {
      const input = $('#tplName');
      if (input) {
        input.scrollIntoView({ block: 'center' });
        input.focus();
      }
      toast('type a template name, then drag a box on the live screen', 'ok');
    });
  }
  if ($('#btnStartRun')) {
    $('#btnStartRun').addEventListener('click', () => {
      const btn = $('#btnStart');
      if (btn) btn.click();
    });
  }
  if ($('#btnStartDismiss')) {
    $('#btnStartDismiss').addEventListener('click', () => {
      try { localStorage.setItem(START_KEY, '1'); } catch (err) { /* ignore */ }
      const card = $('#startCard');
      if (card) card.hidden = true;
      toast('get started hidden', 'ok');
    });
  }

  /* ── open game button (1.95.0) ───────────────────────────────── */
  if ($('#btnOpenGame')) {
    $('#btnOpenGame').addEventListener('click', async () => {
      const btn = $('#btnOpenGame');
      btn.disabled = true;
      try {
        const res = await api('/api/device/launch', { method: 'POST' });
        toast(`game launched (${(res && res.package) || 'com.devsisters.ck'})`, 'ok');
      } catch (err) {
        toast('open game failed: ' + err.message, 'err');
      } finally {
        btn.disabled = false;
      }
    });
  }

  /* ── 1.103.0: restart game button ─────────────────────────────── */
  if ($('#btnRestartGame')) {
    $('#btnRestartGame').addEventListener('click', async () => {
      const btn = $('#btnRestartGame');
      btn.disabled = true;
      try {
        const res = await api('/api/device/restart', { method: 'POST' });
        toast(`game restarted (${(res && res.package) || 'com.devsisters.ck'})`, 'ok');
      } catch (err) {
        toast('restart game failed: ' + err.message, 'err');
      } finally {
        btn.disabled = false;
      }
    });
  }

  /* ── 1.105.0: wake the screen and keep it on ──────────────────── */
  if ($('#btnWakeScreen')) {
    $('#btnWakeScreen').addEventListener('click', async () => {
      const btn = $('#btnWakeScreen');
      btn.disabled = true;
      try {
        await api('/api/device/wake', { method: 'POST' });
        toast('screen woken', 'ok');
      } catch (err) {
        toast('could not wake the screen: ' + err.message, 'err');
      } finally {
        btn.disabled = false;
      }
    });
  }
  if ($('#devStayOn')) {
    $('#devStayOn').addEventListener('change', async (ev) => {
      const box = ev.target;
      const on = box.checked;
      box.disabled = true;
      try {
        const res = await api('/api/device/stayon', { method: 'POST', body: { on } });
        box.checked = res.stay_on === true;
        toast(res.stay_on ? 'keep screen on' : 'keep screen off', 'ok');
      } catch (err) {
        box.checked = !on;
        toast('could not change keep screen on: ' + err.message, 'err');
      } finally {
        box.disabled = false;
      }
    });
  }

  /* ── daily checklist (1.74.0) ─────────────────────────────────── */
  // The five-minute Cookie Run: Kingdom morning routine: login and mail,
  // spend energy below the cap, daily quests, free shop pulls, friend
  // gifts, guild check-in, arena tickets, guild battle, event dailies,
  // fountain reward, balloon expedition, daily bounties and the wish tree.
  // Cookie Run: Kingdom resets at
  // 00:00 KST (15:00 UTC), so the checklist day and the reset time follow
  // the game, not the PC clock. Local only: saved in localStorage with the
  // game day, so a new day starts fresh.
  const DAILY_KEY = 'crk-daily-v1';
  const CRK_RESET_UTC_HOUR = 15;
  const DAILY_ITEMS = [
    ['login', 'login reward + mail'],
    ['energy', 'spend energy below cap'],
    ['quests', 'daily quests'],
    ['pass', 'kingdom pass missions'],
    ['shop', 'free shop pulls'],
    ['gifts', 'friend gifts'],
    ['wafflephone', 'wafflephone daily gifts'],
    ['workshop', 'gift workshop crafts'],
    ['guild', 'guild check-in'],
    ['arena', 'arena tickets'],
    ['battle', 'guild battle'],
    ['alliance', 'cookie alliance tickets'],
    ['event', 'event dailies'],
    ['fountain', 'fountain reward'],
    ['balloon', 'balloon expedition'],
    ['bounties', 'daily bounties'],
    ['super', 'super bounties'],
    ['wishes', 'wish tree'],
  ];
  let dailyShownDay = '';

  function dailyResetAt(nowMs) {
    const raw = Number(nowMs);
    const now = Number.isFinite(raw) && raw > 0 ? raw : Date.now();
    const d = new Date(now);
    const reset = Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate(), CRK_RESET_UTC_HOUR, 0, 0, 0);
    return reset > now ? reset : reset + 86400000;
  }

  function dailyResetText(nowMs) {
    const d = new Date(dailyResetAt(nowMs));
    const p = (n) => String(n).padStart(2, '0');
    return `${p(d.getHours())}:${p(d.getMinutes())}`;
  }

  function dailyResetIn(nowMs) {
    const raw = Number(nowMs);
    const now = Number.isFinite(raw) && raw > 0 ? raw : Date.now();
    return Math.max(0, dailyResetAt(now) - now);
  }

  function dailyResetInText(nowMs) {
    const total = Math.floor(dailyResetIn(nowMs) / 60000);
    const h = Math.floor(total / 60);
    const m = total % 60;
    if (h > 0) return `reset in ${h}h ${m}m`;
    if (m > 0) return `reset in ${m}m`;
    return 'reset in <1m';
  }

  function dailyDay(nowMs) {
    const raw = Number(nowMs);
    const now = Number.isFinite(raw) && raw > 0 ? raw : Date.now();
    const d = new Date(now + 9 * 3600000);
    const p = (n) => String(n).padStart(2, '0');
    return `${d.getUTCFullYear()}-${p(d.getUTCMonth() + 1)}-${p(d.getUTCDate())}`;
  }

  function dailyNormalize(raw, nowMs) {
    const today = dailyDay(nowMs);
    const done = new Set(raw && raw.date === today && Array.isArray(raw.done) ? raw.done : []);
    return { date: today, done: DAILY_ITEMS.map(([id]) => id).filter((id) => done.has(id)) };
  }

  function loadDaily(nowMs) {
    let saved = null;
    try { saved = JSON.parse(localStorage.getItem(DAILY_KEY) || 'null'); } catch (err) { saved = null; }
    return dailyNormalize(saved, nowMs);
  }

  function saveDaily(day) {
    try { localStorage.setItem(DAILY_KEY, JSON.stringify(day)); } catch (err) { /* storage blocked */ }
  }

  function dailyLine(done) {
    const left = DAILY_ITEMS.length - done;
    if (left <= 0) return `all done today · next reset at ${dailyResetText()}`;
    return `${done} of ${DAILY_ITEMS.length} done · ${left} left`;
  }

  function toggleDaily(id, nowMs) {
    const day = loadDaily(nowMs);
    const rest = day.done.filter((x) => x !== id);
    const next = day.done.includes(id) ? rest : [...day.done, id];
    day.done = DAILY_ITEMS.map(([key]) => key).filter((key) => next.includes(key));
    saveDaily(day);
    return day;
  }

  function paintDailyReset(nowMs) {
    const el = $('#dailyReset');
    if (!el) return;
    el.textContent = dailyResetInText(nowMs);
    el.title = 'time until the game resets (00:00 KST / 15:00 UTC)';
  }

  function paintDaily(nowMs) {
    const list = $('#dailyList');
    if (!list) return;
    const day = loadDaily(nowMs);
    dailyShownDay = day.date;
    const done = new Set(day.done);
    list.innerHTML = DAILY_ITEMS.map(([id, label]) => {
      const on = done.has(id);
      return `<button class="daily-item${on ? ' done' : ''}" type="button" data-item="${esc(id)}" aria-pressed="${on ? 'true' : 'false'}">`
        + `<span class="daily-box" aria-hidden="true"></span><span class="daily-label">${esc(label)}</span></button>`;
    }).join('');
    const pill = $('#dailyPill');
    if (pill) pill.textContent = `${day.done.length}/${DAILY_ITEMS.length}`;
    const line = $('#dailyLine');
    if (line) {
      line.textContent = dailyLine(day.done.length);
      line.title = 'Cookie Run: Kingdom resets at 00:00 KST (15:00 UTC)';
    }
    const bar = $('#dailyBar');
    if (bar) bar.style.width = `${Math.round((day.done.length / DAILY_ITEMS.length) * 100)}%`;
    const card = $('#dailyCard');
    if (card) card.dataset.done = String(day.done.length);
    paintDailyReset(nowMs);
  }

  function refreshDaily() {
    const today = dailyDay();
    if (today !== dailyShownDay) paintDaily();
    else paintDailyReset();
  }

  if ($('#dailyList')) {
    $('#dailyList').addEventListener('click', (ev) => {
      const btn = ev.target.closest('.daily-item');
      if (!btn) return;
      const before = loadDaily().done.length;
      const day = toggleDaily(btn.dataset.item);
      paintDaily();
      if (day.done.length === DAILY_ITEMS.length && before < DAILY_ITEMS.length) toast('daily checklist complete', 'ok');
      else if (day.done.length < DAILY_ITEMS.length && before === DAILY_ITEMS.length) toast(`${DAILY_ITEMS.length - day.done.length} daily left`, 'ok');
    });
    $('#btnDailyReset').addEventListener('click', () => {
      saveDaily({ date: dailyDay(), done: [] });
      paintDaily();
      toast('daily checklist reset', 'ok');
    });
  }

  /* ── 1.101.0: weekly checklist ───────────────────────────────── */
  // The game week resets on Monday 00:00 KST (Sunday 15:00 UTC). Local
  // only: saved in localStorage with the week start day, so a new week
  // starts fresh.
  const WEEKLY_KEY = 'crk-weekly-v1';
  const WEEKLY_ITEMS = [
    ['quests', 'weekly quests'],
    ['guild', 'guild battle weekly rewards'],
    ['arena', 'arena season rewards'],
    ['shop', 'weekly shop stock'],
  ];
  let weeklyShownWeek = '';

  function weeklyStartKst(nowMs) {
    const raw = Number(nowMs);
    const now = Number.isFinite(raw) && raw > 0 ? raw : Date.now();
    const d = new Date(now + 9 * 3600000);
    const weekday = (d.getUTCDay() + 6) % 7;
    return Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate() - weekday);
  }

  function weeklyResetAt(nowMs) {
    return weeklyStartKst(nowMs) + 7 * 86400000 - 9 * 3600000;
  }

  function weeklyResetText(nowMs) {
    const d = new Date(weeklyResetAt(nowMs));
    const p = (n) => String(n).padStart(2, '0');
    return `${p(d.getHours())}:${p(d.getMinutes())}`;
  }

  function weeklyResetIn(nowMs) {
    const raw = Number(nowMs);
    const now = Number.isFinite(raw) && raw > 0 ? raw : Date.now();
    return Math.max(0, weeklyResetAt(now) - now);
  }

  function weeklyResetInText(nowMs) {
    const total = Math.floor(weeklyResetIn(nowMs) / 60000);
    const days = Math.floor(total / 1440);
    const h = Math.floor((total % 1440) / 60);
    const m = total % 60;
    if (days > 0) return `reset in ${days}d ${h}h`;
    if (h > 0) return `reset in ${h}h ${m}m`;
    if (m > 0) return `reset in ${m}m`;
    return 'reset in <1m';
  }

  function weeklyDay(nowMs) {
    return new Date(weeklyStartKst(nowMs)).toISOString().slice(0, 10);
  }

  function weeklyNormalize(raw, nowMs) {
    const week = weeklyDay(nowMs);
    const done = new Set(raw && raw.week === week && Array.isArray(raw.done) ? raw.done : []);
    return { week, done: WEEKLY_ITEMS.map(([id]) => id).filter((id) => done.has(id)) };
  }

  function loadWeekly(nowMs) {
    let saved = null;
    try { saved = JSON.parse(localStorage.getItem(WEEKLY_KEY) || 'null'); } catch (err) { saved = null; }
    return weeklyNormalize(saved, nowMs);
  }

  function saveWeekly(week) {
    try { localStorage.setItem(WEEKLY_KEY, JSON.stringify(week)); } catch (err) { /* storage blocked */ }
  }

  function weeklyLine(done) {
    const left = WEEKLY_ITEMS.length - done;
    if (left <= 0) return `all done this week · next reset at ${weeklyResetText()}`;
    return `${done} of ${WEEKLY_ITEMS.length} done · ${left} left`;
  }

  function toggleWeekly(id, nowMs) {
    const week = loadWeekly(nowMs);
    const rest = week.done.filter((x) => x !== id);
    const next = week.done.includes(id) ? rest : [...week.done, id];
    week.done = WEEKLY_ITEMS.map(([key]) => key).filter((key) => next.includes(key));
    saveWeekly(week);
    return week;
  }

  function paintWeeklyReset(nowMs) {
    const el = $('#weeklyReset');
    if (!el) return;
    el.textContent = weeklyResetInText(nowMs);
    el.title = 'time until the weekly reset (Monday 00:00 KST / Sunday 15:00 UTC)';
  }

  function paintWeekly(nowMs) {
    const list = $('#weeklyList');
    if (!list) return;
    const week = loadWeekly(nowMs);
    weeklyShownWeek = week.week;
    const done = new Set(week.done);
    list.innerHTML = WEEKLY_ITEMS.map(([id, label]) => {
      const on = done.has(id);
      return `<button class="daily-item${on ? ' done' : ''}" type="button" data-item="${esc(id)}" aria-pressed="${on ? 'true' : 'false'}">`
        + `<span class="daily-box" aria-hidden="true"></span><span class="daily-label">${esc(label)}</span></button>`;
    }).join('');
    const pill = $('#weeklyPill');
    if (pill) pill.textContent = `${week.done.length}/${WEEKLY_ITEMS.length}`;
    const line = $('#weeklyLine');
    if (line) {
      line.textContent = weeklyLine(week.done.length);
      line.title = 'Cookie Run: Kingdom resets every Monday at 00:00 KST (Sunday 15:00 UTC)';
    }
    const bar = $('#weeklyBar');
    if (bar) bar.style.width = `${Math.round((week.done.length / WEEKLY_ITEMS.length) * 100)}%`;
    paintWeeklyReset(nowMs);
  }

  function refreshWeekly() {
    const week = weeklyDay();
    if (week !== weeklyShownWeek) paintWeekly();
    else paintWeeklyReset();
  }

  if ($('#weeklyList')) {
    $('#weeklyList').addEventListener('click', (ev) => {
      const btn = ev.target.closest('.daily-item');
      if (!btn) return;
      const before = loadWeekly().done.length;
      const week = toggleWeekly(btn.dataset.item);
      paintWeekly();
      if (week.done.length === WEEKLY_ITEMS.length && before < WEEKLY_ITEMS.length) toast('weekly checklist complete', 'ok');
      else if (week.done.length < WEEKLY_ITEMS.length && before === WEEKLY_ITEMS.length) toast(`${WEEKLY_ITEMS.length - week.done.length} weekly left`, 'ok');
    });
    $('#btnWeeklyReset').addEventListener('click', () => {
      saveWeekly({ week: weeklyDay(), done: [] });
      paintWeekly();
      toast('weekly checklist reset', 'ok');
    });
  }

  /* ── command palette (Ctrl+K) ────────────────────────────────── */
  const PALETTE_VIEWS = [
    ['control', 'control view', '1'],
    ['actions', 'actions view', '2'],
    ['templates', 'templates view', '3'],
    ['speed', 'speed view', '4'],
  ];

  function clickIf(id) {
    const el = $(id);
    if (el && !el.disabled) el.click();
  }

  function paletteCommands() {
    const eng = state.snapshot && state.snapshot.engine;
    const running = !!(eng && eng.running);
    const list = [
      { label: running ? 'stop the engine' : 'start the engine', hint: 'ctrl + enter', run: () => clickIf(running ? '#btnStop' : '#btnStart') },
      { label: 'pause or resume the engine', hint: 'p', run: () => clickIf('#btnPause') },
      { label: 'finish this run', hint: 'f', run: () => clickIf('#btnFinish') },
      { label: 'run the routine once', hint: 'r', run: () => clickIf('#btnRunRoutine') },
      { label: 'connect to MuMu', hint: '', run: () => clickIf('#btnConnect') },
      { label: 'auto connect', hint: '', run: () => clickIf('#btnAutoConnect') },
      { label: 'scan the MuMu ports', hint: '', run: () => clickIf('#btnScanPorts') },
      { label: 'find MuMu instances', hint: '', run: () => clickIf('#btnMumuInstances') },
      { label: 'check MuMu low CPU settings', hint: '', run: () => clickIf('#btnMumuCpu') },
      { label: 'check the game on MuMu', hint: '', run: () => clickIf('#btnMumuGame') },
      { label: 'open the game', hint: '', run: () => clickIf('#btnOpenGame') },
      { label: 'restart the game', hint: '', run: () => clickIf('#btnRestartGame') },
      { label: 'wake the screen', hint: '', run: () => clickIf('#btnWakeScreen') },
      { label: 'toggle keep screen on', hint: '', run: () => clickIf('#devStayOn') },
      { label: 'press the back key', hint: '', run: () => clickIf('#btnBackKey') },
      { label: 'press the home key', hint: '', run: () => clickIf('#btnHomeKey') },
      { label: 'probe the current frame', hint: '', run: () => clickIf('#btnProbe') },
      { label: 'save the config', hint: 'ctrl + s', run: () => clickIf('#btnSaveConfig') },
      { label: 'reset the draft', hint: '', run: () => clickIf('#btnResetDraft') },
      { label: 'toggle advanced mode', hint: '', run: () => clickIf('#btnMode') },
      { label: 'toggle the rgb theme', hint: '', run: () => clickIf('#btnTheme') },
      { label: 'open the update panel', hint: 'u', run: () => setUpdateOpen($('#updatePanel').hidden) },
      { label: 'open the shortcut list', hint: '?', run: () => setShortcutOpen($('#shortcutPanel').hidden) },
      { label: 'copy the run report', hint: '', run: () => clickIf('#btnCopyReport') },
      { label: 'download the run report', hint: '', run: () => clickIf('#btnReport') },
      { label: 'download the report as html', hint: '', run: () => clickIf('#btnReportHtml') },
      { label: 'backup zip', hint: '', run: () => clickIf('#btnBackup') },
      { label: 'open the data folder', hint: '', run: () => clickIf('#btnOpenHome') },
      { label: 'copy the log', hint: '', run: () => clickIf('#btnLogCopy') },
      { label: 'download the log', hint: '', run: () => clickIf('#btnLogExport') },
      { label: 'clear the log', hint: '', run: () => clickIf('#btnClearLog') },
    ];
    for (const [view, label, hint] of PALETTE_VIEWS) {
      list.push({
        label,
        hint,
        run: () => {
          if (view === 'control' || state.mode === 'advanced') setView(view);
          else toast('switch to advanced mode for this view');
        },
      });
    }
    return list;
  }

  let paletteRows = [];
  let paletteIndex = 0;

  function renderPalette(query) {
    const q = String(query || '').trim().toLowerCase();
    const all = paletteCommands();
    paletteRows = q ? all.filter((c) => c.label.toLowerCase().includes(q)) : all;
    if (paletteIndex >= paletteRows.length) paletteIndex = Math.max(0, paletteRows.length - 1);
    const list = $('#paletteList');
    if (!list) return;
    if (!paletteRows.length) {
      list.innerHTML = '<div class="palette-empty">no command matches</div>';
      return;
    }
    list.innerHTML = paletteRows.map((c, i) => (
      `<button class="palette-row${i === paletteIndex ? ' active' : ''}" type="button" role="option" data-index="${i}" aria-selected="${i === paletteIndex ? 'true' : 'false'}">` +
      `<span>${esc(c.label)}</span>${c.hint ? `<span class="palette-hint">${esc(c.hint)}</span>` : ''}</button>`
    )).join('');
  }

  function setPaletteIndex(next) {
    if (!paletteRows.length) return;
    paletteIndex = (next + paletteRows.length) % paletteRows.length;
    renderPalette($('#paletteInput').value);
    const active = $('#paletteList .palette-row.active');
    if (active && active.scrollIntoView) active.scrollIntoView({ block: 'nearest' });
  }

  function openPalette() {
    const box = $('#palette');
    if (!box) return;
    box.hidden = false;
    paletteIndex = 0;
    const input = $('#paletteInput');
    input.value = '';
    renderPalette('');
    input.focus();
  }

  function closePalette() {
    const box = $('#palette');
    if (!box || box.hidden) return;
    box.hidden = true;
    const input = $('#paletteInput');
    if (input) input.blur();
  }

  function runPalette(index) {
    const cmd = paletteRows[index];
    if (!cmd) return;
    closePalette();
    try { cmd.run(); } catch (err) { toast(err.message, 'err'); }
  }

  if ($('#palette')) {
    $('#paletteInput').addEventListener('input', (ev) => {
      paletteIndex = 0;
      renderPalette(ev.target.value);
    });
    $('#paletteInput').addEventListener('keydown', (ev) => {
      if (ev.key === 'ArrowDown') { ev.preventDefault(); setPaletteIndex(paletteIndex + 1); }
      else if (ev.key === 'ArrowUp') { ev.preventDefault(); setPaletteIndex(paletteIndex - 1); }
      else if (ev.key === 'Enter') { ev.preventDefault(); runPalette(paletteIndex); }
      else if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); closePalette(); }
    });
    $('#paletteList').addEventListener('click', (ev) => {
      const row = ev.target.closest('.palette-row');
      if (row) runPalette(Number(row.dataset.index));
    });
    $('#palette').addEventListener('mousedown', (ev) => {
      if (ev.target === $('#palette')) closePalette();
    });
  }

  const SHORTCUTS = [
    ['ctrl + enter', 'start or stop the engine'],
    ['ctrl + s', 'save the config'],
    ['ctrl + k', 'open the command palette'],
    ['r', 'run the routine once'],
    ['p', 'pause or resume the engine'],
    ['f', 'finish this run (stop after it ends)'],
    ['s', 'stop all actions'],
    ['u', 'toggle the update panel'],
    ['/', 'search the log'],
    ['?', 'toggle this list'],
    ['esc', 'close panels, cancel crop / roi draw'],
  ];

  function renderShortcuts() {
    $('#shortcutList').innerHTML = SHORTCUTS
      .map(([keys, what]) => `<div class="shortcut-row"><kbd>${esc(keys)}</kbd><span>${esc(what)}</span></div>`)
      .join('');
  }

  function setShortcutOpen(open) {
    $('#shortcutPanel').hidden = !open;
    $('#btnShortcuts').setAttribute('aria-expanded', open ? 'true' : 'false');
  }

  function setUpdateOpen(open) {
    $('#updatePanel').hidden = !open;
    $('#btnUpdate').setAttribute('aria-expanded', open ? 'true' : 'false');
  }

  $('#btnShortcuts').addEventListener('click', (ev) => {
    ev.stopPropagation();
    setShortcutOpen($('#shortcutPanel').hidden);
  });
  renderShortcuts();

  $('#btnUpdate').addEventListener('click', (ev) => {
    ev.stopPropagation();
    const open = $('#updatePanel').hidden;
    setUpdateOpen(open);
    if (open && !state.update) loadUpdate(false);
  });

  $('#btnUpdateCheck').addEventListener('click', async (ev) => {
    ev.stopPropagation();
    if (state.updateBusy) return;
    state.updateBusy = true;
    const btn = $('#btnUpdateCheck');
    btn.disabled = true;
    btn.textContent = 'checking…';
    try {
      await loadUpdate(true);
    } finally {
      state.updateBusy = false;
      btn.disabled = false;
      btn.textContent = 'check github';
    }
  });

  if ($('#btnUpdateSkip')) {
    $('#btnUpdateSkip').addEventListener('click', async (ev) => {
      const info = state.update || {};
      const latest = String(info.latest || '');
      if (!latest) return;
      const skipping = !info.skipped;
      ev.target.disabled = true;
      try {
        await api('/api/app/settings', { method: 'POST', body: { skipped_version: skipping ? latest : '' } });
        toast(skipping ? `v${latest} skipped` : `v${latest} shows again`, 'ok');
        await loadUpdate(true);
      } catch (err) {
        toast(`skip failed: ${err.message}`, 'err');
      } finally {
        ev.target.disabled = false;
      }
    });
  }

  $('#btnUpdateApply').addEventListener('click', async (ev) => {
    ev.stopPropagation();
    if (state.updateBusy) return;
    state.updateBusy = true;
    const btn = $('#btnUpdateApply');
    btn.disabled = true;
    btn.textContent = 'starting…';
    try {
      const res = await api('/api/update/apply', { method: 'POST' });
      if (state.update && res) {
        state.update.updater = Object.assign({}, state.update.updater || {}, res);
        renderUpdate();
      }
      if (res && res.ok === false && res.error) toast('update failed: ' + res.error, 'err');
    } catch (err) {
      toast('update failed: ' + err.message, 'err');
      btn.disabled = false;
      btn.textContent = 'update now';
    } finally {
      state.updateBusy = false;
    }
  });

  $('#updatePanel').addEventListener('click', (ev) => ev.stopPropagation());
  document.addEventListener('click', () => {
    setUpdateOpen(false);
    setShortcutOpen(false);
  });

  /* ── boot ────────────────────────────────────────────────────── */
  initTheme();
  initMode();
  setView('control');
  paintDaily();
  paintWeekly();
  loadAppInfo();
  refreshAgent();
  updateLogCounts();
  loadUpdate(false);
  autoCheckUpdate(true);
  pollState();
  pollEvents();
  setInterval(() => { if (!document.hidden) pollState(); }, 600);
  setInterval(() => { if (!document.hidden) pollEvents(); }, 800);
  setInterval(() => { if (!document.hidden) refreshAgent(); }, 30000);
  setInterval(() => { if (!document.hidden) autoCheckUpdate(false); }, UPDATE_EVERY_MS);
  setInterval(refreshDaily, 60000);
  setInterval(refreshWeekly, 60000);
  window.addEventListener('focus', () => autoCheckUpdate(false));
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) {
      sleepPreview();
      return;
    }
    wakePreview();
    autoCheckUpdate(false);
  });
})();
