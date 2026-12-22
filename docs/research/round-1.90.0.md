# Research note - round 1.90.0 (2026-12-22)

Scope: how to make the CRK Wraith dashboard prettier and easier to use
without changing any logic. Sources were read on 2026-12-22.

## Sources

- AdminLTE, "20 Best Dark Mode Dashboard Templates & Design Examples (2026)":
  <https://adminlte.io/blog/dark-dashboard-templates/> - dark gray or navy, not
  pure black; off-white text, not pure white; elevation comes from lighter
  surface steps, not shadows; keep saturated color for status, gains and calls
  to action; aim for WCAG AA contrast.
- Material Design, "Dark theme":
  <https://m2.material.io/design/color/dark-theme.html> - higher elevation is a
  lighter surface; a dark theme uses dark grey instead of black so text has
  less glare and layers are easier to tell apart.
- Vercel Geist, "Colors": <https://vercel.com/geist/colors> - two page
  backgrounds, three component backgrounds (default, hover, active), three
  border strengths (default, hover, active), and two text tones (primary and
  secondary). Draw each border once.
- Dribbble, "Dark Dashboard" tag: <https://dribbble.com/tags/dark-dashboard> -
  current dark dashboards use one quiet surface, a small number of clear
  numbers, and one accent color for the main action.
- Mobbin, "Web Dark Mode Design":
  <https://mobbin.com/explore/web/screens/dark-mode> - real product screens
  (Vercel, Linear, Plane, Notion) keep navigation quiet and let the content
  card carry the contrast.
- Linear style notes: <https://www.stylekit.top/en/styles/linear-style> -
  near-black background, thin borders, precise type, one accent.

## What was hard to read in 1.89.0

1. **Flat hierarchy.** The page title was 20 px and card titles were 14 px, so
   the page name and the cards looked almost the same. Many labels were
   10.5-11.5 px and the dim text was low contrast.
2. **Boxes inside boxes.** The Routine card put every sub-section in its own
   bordered box, and the compare cells were another box inside that. The card
   looked busy even when the numbers were fine.
3. **Cramped right column on laptops.** At 1280-1440 px the right column is
   about 340-390 px wide. Four-column stat and compare grids cut numbers with
   `...` ("818...", "4.2s -> 12..."), and the Auto card broke words in the
   middle ("unlimite d", "kingdo m").
4. **Accent everywhere.** Amber was used for section titles, cards, chips,
   bars and buttons. The Auto card had an amber border even when full auto was
   off.
5. **Old CSS variables were missing.** `--accent`, `--border`, `--surface-2`,
   `--fg` and `--danger` were read by older rules but never defined, so the
   day chips, full auto state, auto history, frame chips, action thumbs and
   shortcut keys lost their color.
6. **No loading state on buttons.** Buttons set `data-busy="1"` while a
   request runs, but nothing showed it.
7. **Renders cut the top.** `tools/render_dashboard.py` hid the top bar for
   the Routine card shot and then saved the Control shot without showing it
   again, so the 1366/1440/390 renders had no header.

## What 1.90.0 changes

- **Type scale.** Page title 26 px with tight tracking, card titles 15 px,
  section titles 12 px, body 12.5-13.5 px, numbers in mono with tabular
  figures. Dim text is lighter (#8590a3) for AA contrast.
- **Surfaces.** Four clear steps: page `#080a0e`, soft `#0c0f15`, panel
  `#12151c`, raised `#181c25`, hover `#202531`. Borders stay 1 px and flat.
- **Routine card.** Sub-sections are hairline-separated blocks instead of
  nested boxes; compare and best cells are the only raised boxes inside.
- **Right column on laptops.** At 1500 px and below, the history summary,
  compare grid and Auto grid switch to two columns so numbers never cut off.
- **Color discipline.** Amber is for the main action, the active nav item,
  running state and key numbers. Section titles are neutral with a small
  amber marker. The Auto card border turns amber only when full auto is on.
- **States.** Buttons get a busy pulse (`data-busy="1"`), a small lift on the
  primary button, clearer disabled opacity, and a focus ring that stays
  visible. The transport bar tints its border and background for running,
  paused/dry and offline. Selects get a small chevron.
- **Small screens.** The today strip fills the row, transport buttons share
  the width, the preview is shorter, and the top bar stays compact.
- **Simple and advanced mode.** The header toggle is a pill with a state dot
  (`simple` neutral, `advanced` amber) and saves the choice in `localStorage`
  `crk-mode`. Simple mode hides the deep routine history (compare, event,
  streak, bests, watch, hours, breakdown, search tools, journal), the Auto
  fine settings and decision history, the export/copy day buttons, the reset
  counters button and the hotkey hint. Advanced mode shows every control.
- **Renders.** The script now restores the top bar and scrolls to the top
  before the Control shot, and hides the sticky top bar for the Auto card
  shot so it does not cover the card.
