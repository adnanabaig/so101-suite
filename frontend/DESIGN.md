---
version: 1
name: so101-suite-operator-console
description: >-
  A dark, dense operator console for a physical robot arm. Near-black slate
  canvas, flat slate panels with hairline borders, one cyan accent, and a
  locked set of state colours that always travel with words. Numbers are the
  protagonist: live values in tabular mono, labels small and quiet. Calm until
  something needs the operator, then unmistakable.

# Every hex below is pinned in src/styles/palette.css (Tailwind v3 values) or
# the @theme block in src/index.css. Contrast ratios are measured (WCAG 2).
colors:
  canvas: "#020617"          # slate-950, page background
  surface-1: "#0f172a"       # slate-900, panels and cards (often /60 over canvas)
  surface-2: "#1e293b"       # slate-800, controls, inset rows, secondary buttons
  surface-3: "#334155"       # slate-700, hover on surface-2
  hairline: "#1e293b"        # slate-800, panel edges and dividers
  hairline-control: "#334155" # slate-700, control borders
  hairline-strong: "#475569" # slate-600, hover or emphasised edges
  ink: "#f1f5f9"             # slate-100, body text on canvas (18.4:1)
  ink-strong: "#ffffff"      # page titles, KPI values
  ink-2: "#cbd5e1"           # slate-300, card titles, dense table text (12.0:1 on 900)
  ink-3: "#94a3b8"           # slate-400, subtitles, labels (7.0:1 on 900, 5.7:1 on 800)
  muted: "#8796ab"           # secondary text token (6.7 / 5.9 / 4.86:1 on 950 / 900 / 800)
  accent: "#22d3ee"          # cyan-400, the single brand accent
  accent-fill: "#06b6d4"     # cyan-500, primary button (slate-950 text 8.3:1)
  focus: "#67e8f9"           # cyan-300, focus outline (13.9:1 on 950)

# LOCKED. Semantic safety colours. Not brand choices: do not retune, reuse
# for decoration, or swap for a "nicer" hue. Every use pairs with words.
state:
  danger:                    # E-stop, E-stopped, torque unconfirmed, unsafe states, errors, destructive actions
    fill: "#e11d48"          # rose-600, white text 4.70:1
    fill-hover: "#be123c"    # rose-700, white text 6.29:1 (darken on hover, never lighten)
    text: "#fda4af"          # rose-300 on 15% rose tint: 8.2:1 over 900
    border: "rose-400 / 50%"
  warn:                      # armed (torque live), halted, collapsing, deadman held, stale-but-recent
    fill: "#fbbf24"          # amber-400, slate-950 text 12.1:1
    text: "#fcd34d"          # amber-300 on 15% amber tint: 9.7:1 over 900
    border: "amber-400 / 50%"
  ok:                        # check passed, connected, saved. Never "the arm is moving"
    fill: "#10b981"          # emerald-500, slate-950 text 8.0:1
    text: "#6ee7b7"          # emerald-300 on 15% tint: 9.3:1 over 900
    border: "emerald-500 / 30%"
  info:                      # neutral information, in progress (shares the accent hue)
    text: "#67e8f9"          # cyan-300 on 15% tint: 9.6:1 over 900
    border: "cyan-500 / 30%"
  neutral:
    text: "#cbd5e1"          # slate-300 on slate-800
    border: "#334155"
  unknown:                   # stale or unreadable state. Never rendered as ok
    text: "#94a3b8"
    border: "slate-600, dashed"
  backend-sim:  "violet-300 / 70% dashed border, violet-500 / 15% fill, violet-100 text"
  backend-mock: "sky-300 / 70% dashed border, sky-500 / 15% fill, sky-100 text"
  # Torque has no colour of its own: torque off = neutral, torque on (armed) =
  # warn, torque unconfirmed = danger. Deadman: released = info tint, held = warn fill.

chart:
  series: ["#22d3ee", "#a78bfa", "#fbbf24", "#34d399", "#f472b6", "#94a3b8"] # cyan-400, violet-400, amber-400, emerald-400, pink-400, slate-400
  axis-text: "#8796ab"       # muted. Never slate-500 (4.24:1 on 950)
  axis-line: "#334155"
  grid: "#1e293b"
  tooltip-bg: "#020617"
  tooltip-border: "#334155"

typography:
  sans: "var(--font-sans): ui-sans-serif, system-ui, sans-serif, emoji fallbacks"
  mono: "var(--font-mono): ui-monospace, SFMono-Regular, Menlo, monospace"
  page-title:   { size: 24px, weight: 700, tracking: tight, color: ink-strong }        # text-2xl font-bold tracking-tight
  card-title:   { size: 12px, weight: 600, case: upper, tracking: wider, color: ink-2 } # h2
  body:         { size: 14px, weight: 400, lineHeight: 1.5, color: ink }               # text-sm
  body-dense:   { size: 12px, weight: 400, lineHeight: 1.5 }                           # text-xs, the workhorse
  hint:         { size: 11px, color: muted }                                           # text-[11px]
  micro-label:  { size: 10px, weight: 600, case: upper, tracking: wider, color: muted } # floor; labels and units only
  metric:       { size: 24px, family: mono, weight: 600, numerals: tabular, color: ink-strong }
  metric-unit:  { size: 12px, family: mono, color: muted }
  value:        { size: 12px, family: mono, numerals: tabular }                        # joint angles, IDs, paths, timestamps

rounded:
  chip: 4px       # rounded-sm: kbd, inline tags
  control: 8px    # rounded-lg: buttons, inputs, inset rows
  panel: 12px     # rounded-xl: cards, panels, dialogs
  pill: 9999px    # rounded-full: status pills only

spacing:
  base: 4px
  dense-panel: 12px   # p-3, gap-2
  card-body: 20px     # p-5
  card-header: "12px 20px" # py-3 px-5
  stack: 8px | 12px   # gap-2 | gap-3
  control-md: "6px 14px, 14px text (~32px tall)"
  control-sm: "4px 10px, 12px text"

elevation:
  panels: none         # hierarchy comes from the surface step and the hairline
  overlays: "shadow-lg shadow-black/20 to /40"  # dialogs, toasts, safety banners, E-stop only

motion:
  default: "transition-colors, 150ms"
  reduced: "everything ends at once except [data-essential-motion]"
---

# SO-101 operator console design

This file is the visual contract for `frontend/`. It records rules the code
already follows, plus the few corrections listed under "Known deviations". It
does not change behaviour: teleop, deadman, hold-to-confirm, recording and
calibration logic are out of scope for any styling change.

Accessibility rules live in [docs/operator-ui.md](../docs/operator-ui.md#accessibility)
and are enforced by `src/test/a11yStyles.test.ts`. Where this file and that
section overlap, that section wins.

## Overview

The console is a tool used while a real arm is powered. The design goal is
legibility under stress: the operator should find the arm's state, the stop
controls and the live numbers without reading anything else. So the chrome is
quiet (flat slate, hairlines, one accent) and the loudest things on screen are
always the safety states.

Three ideas carry the system:

1. **One accent.** Cyan marks interaction: focus, the primary action, the
   selected tab or nav item, links, the live data line. It is not decoration.
2. **State colours are locked and never alone.** Rose, amber and emerald mean
   danger, live or caution, and passed. They always come with a word.
3. **Numbers first.** Live values are large, mono and tabular; their labels are
   small and muted. A panel should read like an instrument, not a form.

## Colours

### Surfaces
Four steps, no skipping: canvas (slate-950) → panel (slate-900, usually /60
over the faint workstation grid) → control or inset row (slate-800) → hover
(slate-700). Translucent slate-950 layers (/30 to /60) are allowed for insets
inside a panel. Never true black, never a light surface.

### Text
- `ink` (slate-100) for body text, white for page titles and KPI values.
- `ink-2` (slate-300) for card titles and dense table text.
- `muted` (#8796ab) or slate-400 for secondary text. Slate-500 and slate-600
  are never used for words (the test fails).

### Accent
Cyan-400 is the accent; cyan-500 fills the primary button; cyan-300 draws focus.
Allowed: focus, primary button, selected nav or tab, links, `info` pills, the
primary chart series, the released deadman. Not allowed: section backgrounds,
decorative icon tiles, eyebrow text, glows.

### State colours (locked)
See the `state` group above. Rules:
- Danger is **rose**. E-stop and the safety chips already use rose; `Button`
  and `StatusPill` still use red for danger and move to rose (contrast holds:
  white on rose-600 is 4.70:1, on rose-700 6.29:1).
- A filled danger button darkens on hover. White text never drops below 4.5:1.
- Amber means "the arm is live or needs attention": armed, halted, collapsing,
  deadman held. Emerald never means motion.
- Unknown or stale state uses a dashed slate border and the word "unknown",
  never a green default.
- Sim and mock backend badges (violet, sky, dashed) are part of the locked set:
  they tell the operator no real arm is attached.
- Never use a state colour for decoration, branding or a chart series that has
  no state meaning.

### New colours
Only colours pinned in `palette.css`. A new token is added there (or to the
`@theme` block) with its measured contrast in a comment, and the a11y test
stays green. Colours passed to charts, canvases or 3D scenes as JS strings must
also come from the palette (see "Known deviations").

## Typography

System stacks only: `--font-sans` and `--font-mono`. No web fonts, no brand
fonts. Hierarchy comes from size and weight, not from typefaces.

| Role | Classes | Use |
| --- | --- | --- |
| Page title (h1) | `text-2xl font-bold tracking-tight text-white` | One per page |
| Card title (h2) | `text-xs font-semibold uppercase tracking-wider text-slate-300` | Every `Card` |
| Body | `text-sm` | Paragraphs, dialog text |
| Dense | `text-xs` | Tables, lists, panel content (the default inside panels) |
| Hint | `text-[11px] text-muted` | Field hints, captions |
| Micro label | `text-[10px] font-semibold uppercase tracking-wider text-muted` | KPI labels, units, eyebrows |
| Metric | `text-2xl font-semibold tabular-nums text-white` | KPI tiles, the one number a panel exists for (`MetricTile`) |
| Value | `font-mono text-xs tabular-nums` | Joint angles, IDs, paths, timestamps |

Rules:
- 10 px is the floor, and only for uppercase labels and units. Nothing is set
  at 8 or 9 px.
- Any number that updates live uses `tabular-nums` so it does not jitter.
- Uppercase is for labels (card titles, micro labels, the E-stop). Sentences
  are sentence case.
- Two weights do most of the work: 400 and 600. 700 for page titles. 900
  (`font-black`) only on the E-stop and the deadman.

## Layout and density

- 4 px grid. Inside panels: `p-3` and `gap-2`. Standard cards: header
  `px-5 py-3`, body `p-5`. Between panels: `gap-3` or `gap-4`.
- Page anatomy for operating pages: header (title, one-line purpose, page
  actions) → KPI strip (3 to 6 tiles) → the primary viewport (twin, camera or
  chart) taking the largest area → secondary panels beside it → logs and history
  last.
- Prefer one dense table over a grid of small cards when items share fields.
- Truncate long paths and IDs in the middle with a `title` that holds the full
  value; never wrap a mono value mid-token.

## Panels and cards

- `Card`: `rounded-xl border border-slate-800 bg-slate-900/60`, no drop
  shadow. Header separated by a `border-b border-slate-800` hairline.
- Inset rows and wells: `rounded-lg bg-slate-950/40` (or slate-800), no border
  or a slate-800 hairline.
- A state-tinted panel (a warning card, an error block) uses the state border
  at /30 to /60 and a 10 to 15 % tint of the same hue, with the words in the
  state's 100 to 300 shade.
- Panels do not nest more than two levels (card → inset).

## Borders

Hairlines carry structure. Slate-800 for panel edges and dividers, slate-700
for control borders, slate-600 for hover or emphasis. No borders brighter than
slate-600 except state borders, the focus ring and input fields. Input
borders are slate-500, the first slate that meets WCAG 1.4.11's 3:1 for a
control boundary (3.98:1 on the card surface, 3.07:1 on the slate-800 fill;
slate-700 measured 1.83:1). No double borders: a panel
inside a panel loses its border.

## Elevation

Panels are flat; hierarchy comes from the surface step. Shadows belong to
things that float above the page: dialogs, toasts, safety banners, the E-stop
(`shadow-lg`, black or the state's 950 shade at /20 to /40). No coloured glows.

## Shapes

Four radii: 4 px chips, 8 px controls (`rounded-lg`), 12 px panels and dialogs
(`rounded-xl`), full for status pills. `rounded-2xl` and bare `rounded`,
`rounded-md`, `rounded-xs` are retired as components are touched. Buttons are
not pill-shaped.

## Components

### Buttons (`components/Button.tsx`)
Variants and their meaning do not change. Primary is cyan-500 with slate-950
text; secondary is slate-800 with a slate-700 border; ghost is transparent
with slate-800 hover; success is emerald-500; danger is the locked rose fill.
Sizes `sm` and `md` cover almost everything; `lg` is for the single main
action on a page. One primary button per panel.

### Status pills (`components/ui/StatusPill.tsx`)
`rounded-full border px-2.5 py-0.5 text-xs`, 15 % tint, 300-shade text, border
at /30. "label value": the label at 80 % opacity, the value semibold. The value
is always words ("owned", "stale", "3 of 6"). In dense lists a 6 px dot plus
the word may replace the pill; the dot is `aria-hidden` and never shown alone.

### KPI tile
Micro label on top, metric below, unit after the metric in `metric-unit`,
optional one-line delta or context in hint style. Tiles sit on surface-1 with a
hairline; no icons required. A tile showing a safety state uses the locked
state treatment, not a custom colour.

### Inputs (`components/ui/Field.tsx`)
`INPUT_CLASS`: slate-800 fill, slate-500 border (see Borders), `rounded-lg`, cyan-400 border
plus a cyan-400/40 ring on focus, rose border when invalid. Labels `text-xs
text-slate-400`, hints `text-[11px] text-muted`, errors `text-rose-300`.

### Tabs, nav
Selected item: slate-800 fill plus cyan text or a 2 px cyan indicator.
Unselected: slate-300 or muted text, slate-800 hover. Never a filled cyan tab.

### Charts
Use the `chart` tokens: muted axis text, slate-700 axis lines, slate-800 grid,
slate-950 tooltip with a slate-700 border, series in the fixed order above, a
legend whenever there is more than one series. Animations off
(`isAnimationActive={false}`): plotted data must not ease.

### Safety surfaces
The E-stop, safety bar, safety banners, hold-to-confirm and deadman keep their
current size, position, colours and behaviour. A restyle may align their radii
and borders with this file but never moves, shrinks, recolours or relabels
them.

## Focus

A global `:focus-visible` outline, 2 px cyan-300 with a 2 px offset, covers
every control. A component may replace it with
`ring-2 ring-cyan-300 ring-offset-2 ring-offset-slate-950`, or for inputs a
cyan border plus ring, but never remove it. Only programmatic focus targets
(main, dialog panel, a focused heading) go without.

## Motion

- Colour transitions only (`transition-colors`, about 150 ms). No layout,
  entrance or scroll animation.
- Decorative animation (spinners, pings) uses `motion-safe:`.
- Under `prefers-reduced-motion: reduce` everything ends at once, except
  `[data-essential-motion]`, which only the hold-to-confirm fill uses. The twin
  snaps to each pose.

## Do

- Let the state chips and the E-stop be the most saturated things on screen.
- Put the number first and the label second.
- Use `text-muted` for anything secondary.
- Keep one primary action per panel.
- Measure contrast before adding a colour, and pin it in `palette.css`.

## Don't

- Don't add a second accent (orange, yellow or green as brand colours collide
  with warn, danger and ok).
- Don't show state by colour alone, or default an unknown state to green.
- Don't add gradients, glows, drop shadows on panels, or decorative imagery.
- Don't load fonts.
- Don't set text below 10 px, or use slate-500/600 for words.
- Don't change behaviour, timings, hit areas or positions of safety controls in
  a styling change.

## Known deviations (to fix in the restyle pass)

PR 0 (shared primitives) resolved 2, 3 and 6, the `Card` and `MetricTile`
half of 5, and 1 for `DatasetReplayPanel`, `Training` and `Simulation`
(`lib/chartTheme.ts`, checked by `chartTheme.test.ts`). Still open: 1 for the
3D scenes and `InspectionWorkspace`, 4, the page-level radii in 5, 7, 8, 9.

1. Chart and canvas colours are raw hex in JS (`DatasetReplayPanel`,
   `Training`, `InspectionWorkspace`, `RobotTwin`, `HardwareScene`), so the
   a11y test cannot see them. Chart axis text uses slate-500 (`#64748b`,
   4.24:1 on 950): the one real contrast failure found.
2. Danger is split: the safety layer uses rose, `Button` and `StatusPill` use red.
3. `body` names Inter first, so text renders differently on machines that have
   Inter installed. It should use `var(--font-sans)`.
4. 33 uses of 8 and 9 px text (Layout, QuestWebXRPanel, ManualControlPanel,
   Dashboard, Connect, AgentLab, Datasets, Simulation).
5. Seven radii in use; `Card` itself uses `rounded-2xl` plus a drop shadow.
6. `PageHeader` uses a cyan icon tile and cyan eyebrow text (accent as
   decoration), `font-black` and `sm:text-3xl`; page titles mix bold and black.
7. Decorative hues outside the state set: blue and violet Dashboard tiles,
   teal on Hardware, violet notes in Simulation and AgentLab.
8. No live value uses `tabular-nums`.
9. Twin and scene backgrounds (`#070b14`, `#10151c`) and grid colours are not
   palette colours.
