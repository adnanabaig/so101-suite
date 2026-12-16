import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, expect, test } from "vitest";
import CvLab, { cvTiles } from "./CvLab";
import type { CvPipeline, CvSource } from "../api";
import { advance, fakeShellTimers, installFakeBackend, jsonResponse, type FakeBackend } from "../test/harness";

const SOURCES: CvSource[] = [
  { id: "realsense", label: "D435i · table", live: true, fps: 30, depth_enabled: true },
  { id: "d405", label: "D405 · wrist", live: true, fps: 30, depth_enabled: false },
  { id: "obsbot", label: "OBSBOT · observation", live: false },
];
const PIPELINES: CvPipeline[] = [
  { id: "raw", label: "Raw", kinds: ["color", "depth"] },
  { id: "cloth", label: "Yellow cloth mask", kinds: ["color"] },
  { id: "depth_map", label: "Depth colour map", kinds: ["depth"] },
];

let backend: FakeBackend;
beforeEach(() => {
  fakeShellTimers();
  backend = installFakeBackend();
  backend.route("GET", "/api/cv/sources", () => jsonResponse({ sources: SOURCES, kinds: ["color", "depth"], pipelines: PIPELINES, max_streams: 3, max_fps: 15 }));
  backend.route("GET", "/api/cv/stats", () => jsonResponse({ streams: {
    "realsense:color:raw": { fps: 9.5, process_ms: 2, fetch_ms: 5, age_ms: 30, metrics: {}, error: null },
    "realsense:color:cloth": { fps: 9, process_ms: 11, fetch_ms: 6, age_ms: 31, metrics: { cloth_pct: 4.9, cloth_centroid: [641, 321] }, error: null },
  } }));
});

test("tiles cross each enabled feed with the pipelines that apply to its frames", () => {
  const tiles = cvTiles(SOURCES, PIPELINES, ["realsense:color", "realsense:depth"], ["raw", "cloth", "depth_map"], 10);
  expect(tiles.map((tile) => `${tile.source.id}:${tile.kind}:${tile.pipeline.id}`)).toEqual([
    "realsense:color:raw", "realsense:color:cloth", "realsense:depth:raw", "realsense:depth:depth_map",
  ]);
  expect(cvTiles(SOURCES, PIPELINES, ["realsense:color"], ["depth_map"], 10)).toEqual([]);
  expect(cvTiles(SOURCES, PIPELINES, ["realsense:color", "realsense:depth"], ["raw", "cloth", "depth_map"], 3)).toHaveLength(3);
});

test("the lab starts on the first live camera, shows live stats and respects depth availability", async () => {
  render(<CvLab />);
  await advance(50);
  const realsense = screen.getByTestId("cv-source-realsense");
  expect(within(realsense).getByRole("button", { name: "Colour" })).toHaveAttribute("aria-pressed", "true");
  // Depth is off on the D405 relay and the OBSBOT is offline.
  expect(within(screen.getByTestId("cv-source-d405")).getByRole("button", { name: "Depth" })).toBeDisabled();
  expect(within(screen.getByTestId("cv-source-obsbot")).getByRole("button", { name: "Colour" })).toBeDisabled();

  const tile = screen.getByTestId("cv-tile");
  expect(within(tile).getByRole("img")).toHaveAttribute("src", expect.stringContaining("/api/cv/frame.jpg?source=realsense&kind=color&pipeline=raw"));
  expect(tile).toHaveTextContent("9.5 fps");

  fireEvent.click(screen.getByRole("button", { name: "Yellow cloth mask" }));
  await advance(1100);
  const tiles = screen.getAllByTestId("cv-tile");
  expect(tiles).toHaveLength(2);
  expect(tiles[1]).toHaveTextContent("cloth centroid 641, 321");
});

test("each view asks for its next frame only after the last one loads", async () => {
  render(<CvLab />);
  await advance(50);
  const image = within(screen.getByTestId("cv-tile")).getByRole("img");
  const first = image.getAttribute("src");
  await advance(500);
  expect(image.getAttribute("src")).toBe(first); // nothing loaded yet: no new request
  fireEvent.load(image);
  await advance(150);
  expect(image.getAttribute("src")).not.toBe(first);
  expect(image.getAttribute("src")).toContain("n=1");
});

test("more views than the server allows are trimmed with an explanation", async () => {
  render(<CvLab />);
  await advance(50);
  fireEvent.click(within(screen.getByTestId("cv-source-realsense")).getByRole("button", { name: "Depth" }));
  fireEvent.click(screen.getByRole("button", { name: "Yellow cloth mask" }));
  fireEvent.click(screen.getByRole("button", { name: "Depth colour map" }));
  await advance(50);
  expect(screen.getAllByTestId("cv-tile")).toHaveLength(3);
  expect(screen.getByText(/Showing 3 of 4 streams/)).toBeInTheDocument();
});
