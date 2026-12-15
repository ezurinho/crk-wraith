# Template guide — CRK on MuMu Player

One job: make the crops reliable so the engine can tap without you watching.
This is the practical workflow for Cookie Run Kingdom running inside MuMu
Player 12 with a fixed resolution.

## What to crop

- **The button, tight.** Crop the face of the button — the whole button body if it is small, or just the middle with the label if the button is huge. Leave out surrounding background that changes.
- **Static, distinctive text or icon.** The word **Play**, **Replay**, **Confirm**, **Claim**, **OK** and the button's own icon are ideal: high contrast, unique on the screen, no animation.
- **A region that only appears when the button is actionable.** A button that dims while loading matches at a different score when disabled — if the game has a dimmed state, crop the enabled visual and set the threshold on the enabled score.
- **Consistent size.** Keep the crop above 6 × 6 pixels (the store rejects anything smaller). Bigger than 40–60 px wide is plenty for CRK buttons; the bigger the crop the more that can change under it.
- **One crop per state you want to act on.** If the "OK" button and the "Claim" button look alike, give each its own crop and, if needed, its own ROI (below).

## What not to crop

| Avoid | Why |
|---|---|
| Animated glow / shimmer / pulsing ring | Every frame is different — the score drops on the frames where the glow is at a different phase. |
| Timers and progress rings | The digits and fill change every tick; the template will only match one instant. |
| Character art / background | Animation, particle effects and other UI can overlap it. |
| Text rendered with a fade or slide animation | The transition frames don't match the final state. |
| The whole bar / whole panel | You invite false hits from any similar panel and you drag the score down with irrelevant detail. |
| Anything that only partially overlaps the button | The tap lands on the centre of the template — if the button is not centred in the crop, the tap misses. |

If the button is *only* animated, crop a corner of it that stays still (the
label, the border) and keep the crop small.

## Threshold ranges

Scores are `TM_CCOEFF_NORMED` (normalised cross-correlation) unless the crop is
flat, in which case `TM_SQDIFF_NORMED` is used. What the number means:

| Score band | Meaning | What to do |
|---|---|---|
| **0.95+** | Pixel-identical or near-identical crop. Same scene, same resolution. | Keep it. A threshold at 0.90–0.94 gives headroom against compression noise. |
| **0.80 – 0.90** | Tolerant match: the button is there but rendered slightly differently — a few pixels of scale, brightness, compression, anti-aliasing. | Good target zone with a reasonable threshold just below the observed score. This is the default band (`confidence` = 0.82). |
| **Below 0.75** | Risky. Similar-looking UI can reach this score — the same button shape in a different panel, tinted icons, different text in the same layout. | Recapture or add an ROI before trusting it. Do not lower the threshold below 0.75 to make a stale crop work. |

Set each action's threshold just below the score you see on a **good** probe
(hit state), not barely at it: a hit at 0.99 with threshold 0.99 turns into a
miss when one frame lands at 0.985.

Per-action overrides: the Actions view's threshold slider goes 0.30–0.99; the
config allows 0.05–0.999. Defaults: `confidence` 0.82, action threshold 0.82.

## Tuning with the Probe

The Probe answers "why isn't the engine tapping?" without side effects.

1. Put the emulator on the exact screen state you want the engine to act on.
2. Control → **Probe now**. Each action shows a bar filled to its score with a marker at its threshold, a `hit` / `miss` / `missing` badge, `score / threshold`, and the tap point on a hit.
3. **hit with a wide margin** — leave the threshold where it is, or raise it closer to the score for safety.
4. **miss** — look at the score: close to the threshold (within ~0.05) means recapture or move the threshold just below the score; far below means the crop is wrong (lighting, animation, wrong screen) or the template is missing.
5. **`missing`** — the action points at a template that does not exist: capture it or disable the action.
6. **tap point off the button** — set a `tap` override (device coordinates) or adjust `offset`; the point is the predicted tap target, not the template's top-left corner.
7. Change the crop or config, then Probe again. Repeat until every action you expect is a hit.
8. Switch the engine on in **dry run** first (top bar `dry` toggle) and watch the log lines: each tap line carries the action name, score and coordinates, without tapping.

## ROI — stop false positives

A match anywhere on the screen fires the action. If a button shape appears in
two places (e.g. a small "OK" in a popup and a big one in the lobby, or the
top-left and bottom-right of a result screen), the action can fire on the
wrong one — or the right one in the wrong context.

`roi: [x, y, w, h]` restricts the search to a rectangle in **template (capture)
pixels**. When `template_width` is set and the device runs at another width,
the ROI is scaled by the same factor as the templates (`scale_roi`), so a rect
drawn at capture resolution keeps covering the same element:

- Test with the Probe: with the button where you expect it, the action is a hit. Move to a screen where a look-alike appears elsewhere and the action should miss.
- Draw the ROI with some padding — typically 10–20 px around the button — so a few pixels of drift or rounding do not push the button out.
- One ROI per action. Full-screen actions can leave `roi` null.
- ROI smaller than the template, or entirely off the screen edge, returns no match (no crash). An area partly off-screen is clipped to the screen.
- The Actions view's `roi (x,y,w,h)` column takes `x,y,w,h` with no spaces, blank for whole screen. `x`/`y` are clamped to ≥ 0 and `w`/`h` to 4–8192.
- Or draw it on the live frame: click the `▭` button in that action's ROI cell. The Actions view jumps to Control, the next drag on the frame becomes the ROI, and the box is converted from frame pixels to template pixels (`template_width / frameWidth`) before it is saved, so it matches the same element at another device width. The frame hint reads `roi mode — drag a box around the button for <name> (Esc cancels)`. `Esc` or the capture button cancels; a drag under 6 px is refused with a toast and the draw stays armed for another attempt.

ROI does not change the tap point: the centre returned is still in full-screen
device coordinates, so offsets and tap overrides work as before.

## Resolution and `template_width`

Templates are scaled to the running device resolution before matching:
`scale = device_width / template_width`, and the template is resized by that
factor (no scaling when `template_width` is 0).

- On the **first template capture**, `template_width` is pinned to the current device width (`state.save_template`). So crops taken at 1280×720 run at 1920×1080 by scaling them up.
- Keep MuMu at one resolution. If you move to a different resolution, either leave `template_width` at the capture width (auto-scaling handles it) or recapture at the new resolution and set `template_width` to the new width.
- `0` means "templates are already the right size" — no scaling; use it when you captured outside the app at the exact device resolution and want to be sure nothing is resized.
- If the scaled template would be larger than the screen, or the ROI, the action returns no match instead of raising. A tiny template on a low resolution could round to zero — recapture rather than hand-editing `template_width`.

## Grayscale matching

Turning on **grayscale match** (`match_grayscale: true` in the config) scores
on luminance only: about 1.7× faster per template, but hue is gone. Capture crops
that differ by shape or brightness — text, icons, borders — and leave the option
off when your buttons are colour-coded (an enabled red **OK** next to a disabled
grey one will score 1.0 against each other in grayscale).

## Recapturing after a game update

A CRK update that moves or restyles buttons does not touch the engine. Update
the crops:

1. Launch the game, go to the screen with the button.
2. Note which actions miss in a Probe — those templates changed.
3. Control → type the same template name (the name is the file stem, e.g. `play`) → **Capture template** → drag the new box → saved. Overwrites `templates/<name>.png` atomically.
4. Probe again to confirm the hit.
5. Optional: bump that action's threshold if the new art differs.

Do not lower thresholds to compensate for a changed UI unless the probe shows
the score is still in the 0.80–0.90 band; a redrawn button usually needs a
recapture.

## Dry-run workflow

1. Set the actions you want enabled, leave the rest toggled off.
2. Top bar → tick **dry run** → **Start engine**.
3. Watch the Engine card: `ticks`, `taps` (stays 0 in dry), `idle`, `last action`, `target`, `missing`.
4. Watch the log for `tap <name> · score <x> · (<x>, <y>) · dry` lines. A line repeating every tick on the same action means that action keeps matching and never changes scene — that is expected in dry run; in a real run the tap would advance the screen.
5. Check cooldown behaviour: with `cooldown_ms` set, a button that stays on screen should not log twice inside its cooldown window.
6. Toggle dry run off (the dashboard restarts the engine in place) or stop and start with the engine button.

Once a dry run reaches the end of a scene loop with the actions you expect and
no `missing` templates, switch dry run off and start a real run.

## Stop template — a crop that ends the run

Some screens mean "stop": the out-of-tickets dialog, the "energy refill"
popup, a purchase prompt. Crop that dialog once and point `stop_template` at
it; the engine checks it every tick and stops instead of tapping through it.

- Capture it like any other template (Control → name → Capture template), e.g.
  `tickets_out` from the dialog's title text or its OK label.
- Set **Control → settings → Stop template** to that name. Empty means off.
- The check runs **before** action matching, full-screen, at the global
  `confidence` (not an action threshold). A hit sets
  `stop_reason = "stop template matched (<name>, score 0.XX)"` and the tick
  taps nothing — so an OK button that is also an action cannot fire on the
  same frame.
- Check the crop's score before trusting it: the Probe does not score the stop template on its own, so add a disabled action pointing at the same template and Probe it. Read the score against `confidence` with the band table above, not against an action threshold — the stop check uses `confidence`.
- Tune it against the Probe band rules above: if the dialog scores 0.95, the
  `confidence` of 0.82 will not misfire on ordinary screens; if you see false
  stops, raise the score you trust by picking a more distinctive crop (the
  dialog's own text) rather than lowering anything.
- A stop template whose PNG does not exist logs one
  `stop template missing: <name>.png` warning and the run carries on — it
  does not stall the engine.

## `require_gone` — one tap per appearance

Some buttons stay on screen while the server is still answering: the tap went
through, the dialog is fading, the screen has not changed yet. With a plain
cooldown short enough to keep the loop responsive, the engine taps it twice.

- Tick **wait gone** for that action in the Actions table (`require_gone` in
  config). The action fires once, then stays armed-but-held while its template
  keeps matching; the first tick where it misses re-arms it.
- Use it instead of a huge `cooldown_ms` when the delay is unpredictable: a
  cooldown is a guess at how long the screen takes, `require_gone` waits for
  the screen itself to change.
- A held action still counts as **matched**, so it does not advance the idle
  streak — `idle_limit_ticks` will not stop a run that is waiting out a slow
  dialog.
- Pair it with `post_tap_ms` when the whole screen is slow: `post_tap_ms`
  holds the next *capture* for N ms after any tap, `require_gone` holds one
  *action* until its own button is gone. Set `post_tap_ms` first (200–400 ms
  covers most CRK transitions); reach for `require_gone` when a specific
  button still double-fires.

## `confirm_ticks` — N matching ticks before the tap

When a button is there one tick and correct the next — a popup fading in, a
button sliding into place, a banner mid-transition — a single match is not
evidence enough. `confirm_ticks` makes the action prove itself over
consecutive ticks.

- Set **confirm** in the Actions table (`confirm_ticks` in config, 1–10,
default 1). With N set, the action must match on N consecutive ticks before it
may fire; a tick where it misses resets the streak to 0, so the count starts
over the next time it appears.
- Raise it for animated or transitioning buttons, popups that fade or slide in,
and banners whose final position is not their first frame — 2 or 3 ticks (at the
default 700 ms tick, ~1.4–2 s) clears most CRK transitions.
- Do not raise it for time-critical taps: every extra tick is another tick
before the tap lands, and a fast dialog can close first. `confirm_ticks: 1`
fires on the first match and is right for the Play / Replay / OK buttons.
- A matched-but-confirming action counts as **matched**, not idle —
`idle_limit_ticks` will not stop the run while a button is building its
streak.
- Combine it with `require_gone` or `cooldown_ms` when needed: both still apply
after the confirmation streak is satisfied.

## `tap_all` — every match in one tick

Some screens show the same button many times at once: a row of chests, a
grid of reward tiles, a batch of identical claim buttons. One action with
`tap_all` taps all of them in a single tick instead of only the best match.

- Tick **all** for that action in the Actions table (`tap_all` in config).
- How it fires: the matcher returns every distinct hit above the action's
  threshold, best score first, up to 12 per tick, with a non-max suppression
  box of half the smaller template dimension around each accepted hit so one
  button cannot be counted twice. Every hit is tapped once, `offset` is added
  to each one, `tap_jitter_px` is rolled per hit, and the `tap` override is
  **ignored** (a fixed point makes no sense for a multi-hit action).
- The log line carries ` · xN` when more than one hit was tapped, so a single
  line in the Engine card tells you how many landed.
- Cooldown and `require_gone` apply to the action as a whole: after a batch,
  the action waits out `cooldown_ms`, and with `require_gone` it stays held
  until **no** copy is left on screen.

When to use it: repeated identical buttons you want all of in one pass —
chest/reward grids, identical claim tiles, a row of the same "OK".

When not to use it: **it taps every look-alike on screen.** The same button in
a different panel, a dimmed copy, a reward overlay that uses the same art —
all become extra taps. Pair it with a **ROI** around the grid (draw it with the
`▭` button), or crop something distinctive per tile so the template cannot hit
anything else. If the buttons differ by state, give each state its own action.

## Templates and config profiles

Profiles (`<home>/profiles/<name>.json`) store **config only** — thresholds,
cooldowns, ROI, the action list — never PNGs. The template store lives in
`templates/<name>.png` and is shared across every profile, so switching from a
farm profile to an arena profile keeps the same crops on disk: nothing is lost,
nothing needs recapturing. Name templates the same across profiles (e.g. `play`,
`replay`, `ok` in both) and each profile's actions will find their crop as soon
as it exists.

## Common failure map

| Symptom on probe / in the log | Likely cause | Fix |
|---|---|---|
| `missing`, no score | Template PNG does not exist | Capture it or disable the action |
| Score 0.3–0.6, miss | Wrong screen, or crop includes moving background | Go to the right screen; recapture tight, avoid animated areas |
| Score 0.7–0.78, miss | UI slightly changed, or crop stale after an update | Probe a hit state, recapture, or lower threshold only if verified at this band |
| Score 0.95+ but wrong tap | Crop centre is not the button, or offset/tap override stale | Adjust offset or set `tap`; confirm the point on a hit |
| Action never fires but probes hit | Disabled action, or another earlier action already matches and wins the tick | Enable it; reorder the Actions table |
| Action fires once then never again | `require_gone` on and the button never leaves the screen | Untick **wait gone**, or the crop is matching a permanent element — recapture the button itself |
| Engine stops on a screen you wanted it to play | `stop_template` crop matches a normal screen too | Recapture the stop template from the dialog's own text; check the score against `confidence` in the Probe |
| Paused pill, log `paused — foreground is …` | `require_package` set, another app in front | Bring CRK to front; check the package string is `com.devsisters.ck` |
| `stopped — idle limit reached` | `idle_limit_ticks` hit while nothing matched | Probe, fix the miss, or set the limit to 0 |
| Tap consistently lands a few px off | Resolution changed since capture, or jitter too high | Fix `template_width`, lower `tap_jitter_px` |
