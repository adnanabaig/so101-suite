import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { CHART, CHART_SERIES } from "./chartTheme";

const paletteCss = readFileSync(resolve(process.cwd(), "src/styles/palette.css"), "utf8");
const muted = readFileSync(resolve(process.cwd(), "src/index.css"), "utf8").match(/--color-muted:\s*(#[0-9a-f]{6})/i)?.[1];
const pinned = new Set([...paletteCss.matchAll(/--color-[a-z]+-\d+:\s*(#[0-9a-f]{6})/gi)].map((m) => m[1].toLowerCase()));
if (muted) pinned.add(muted.toLowerCase());

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

describe("chart theme", () => {
  it("uses only pinned palette colours", () => {
    for (const hex of [...Object.values(CHART), ...CHART_SERIES]) {
      expect(pinned, hex).toContain(hex.toLowerCase());
    }
  });

  it("keeps axis and tooltip text at 4.5:1 or better on the darkest and lightest chart surfaces", () => {
    for (const bg of ["#020617", "#0f172a"]) {
      expect(contrast(CHART.axisText, bg)).toBeGreaterThanOrEqual(4.5);
      expect(contrast(CHART.tooltipLabel, bg)).toBeGreaterThanOrEqual(4.5);
    }
  });

  it("keeps every series line at 3:1 or better against the chart background", () => {
    for (const hex of CHART_SERIES) expect(contrast(hex, "#020617"), hex).toBeGreaterThanOrEqual(3);
  });
});
