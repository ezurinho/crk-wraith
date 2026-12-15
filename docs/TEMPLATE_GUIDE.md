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

## Common failure map

| Symptom on probe / in the log | Likely cause | Fix |
|---|---|---|
| `missing`, no score | Template PNG does not exist | Capture it or disable the action |
| Score 0.3–0.6, miss | Wrong screen, or crop includes moving background | Go to the right screen; recapture tight, avoid animated areas |
| Score 0.7–0.78, miss | UI slightly changed, or crop stale after an update | Probe a hit state, recapture, or lower threshold only if verified at this band |
| Score 0.95+ but wrong tap | Crop centre is not the button, or offset/tap override stale | Adjust offset or set `tap`; confirm the point on a hit |
| Action never fires but probes hit | Disabled action, or another earlier action already matches and wins the tick | Enable it; reorder the Actions table |
| Paused pill, log `paused — foreground is …` | `require_package` set, another app in front | Bring CRK to front; check the package string is `com.devsisters.ck` |
| `stopped — idle limit reached` | `idle_limit_ticks` hit while nothing matched | Probe, fix the miss, or set the limit to 0 |
| Tap consistently lands a few px off | Resolution changed since capture, or jitter too high | Fix `template_width`, lower `tap_jitter_px` |
