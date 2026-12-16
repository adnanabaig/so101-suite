/**
 * Chart colours (DESIGN.md `chart`). Recharts takes literal colours, which the
 * class-based a11y checks cannot see, so every value lives here, is a colour
 * pinned in styles/palette.css, and is checked by chartTheme.test.ts.
 */
export const CHART = {
  /** Axis tick text: the muted token, 6.71:1 on slate-950 (slate-500 was 4.24:1). */
  axisText: "#8796ab",
  /** Axis lines: slate-700. */
  axisLine: "#334155",
  /** Grid lines: slate-800. */
  grid: "#1e293b",
  /** Tooltip panel: slate-950 with a slate-700 border, slate-400 label text. */
  tooltipBg: "#020617",
  tooltipBorder: "#334155",
  tooltipLabel: "#94a3b8",
} as const;

/** Series colours, always assigned in this order: cyan, violet, amber, emerald, pink, slate. */
export const CHART_SERIES = ["#22d3ee", "#a78bfa", "#fbbf24", "#34d399", "#f472b6", "#94a3b8"] as const;

/** Recharts tick props for a dense axis. */
export const CHART_TICK = { fill: CHART.axisText, fontSize: 10 } as const;

/** Recharts Tooltip contentStyle. */
export const CHART_TOOLTIP_STYLE = {
  background: CHART.tooltipBg,
  border: `1px solid ${CHART.tooltipBorder}`,
  borderRadius: 8,
  fontSize: 12,
} as const;
