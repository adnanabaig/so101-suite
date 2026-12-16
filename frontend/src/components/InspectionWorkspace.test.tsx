import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import InspectionWorkspace from "./InspectionWorkspace";

const state = vi.hoisted(() => ({ mode: "idle", stale: false, timeline: vi.fn(), snapshot: vi.fn(), playback: vi.fn(), post: vi.fn(), get: vi.fn(), reviews: vi.fn(), review: vi.fn() }));
vi.mock("./safety/SafetyProvider", () => ({ useSafety: () => ({ status: { mode: state.mode }, statusStale: state.stale }) }));
vi.mock("./RobotTwin", () => ({ default: ({ observation }: { observation: unknown }) => <div data-testid="recorded-twin">{JSON.stringify(observation)}</div> }));
vi.mock("recharts", () => ({ ResponsiveContainer: () => <div>Tracking chart</div>, CartesianGrid: () => null, Legend: () => null, Line: () => null, LineChart: () => null, Tooltip: () => null, XAxis: () => null, YAxis: () => null }));
vi.mock("../api", () => ({
  api: { get: state.get, post: state.post },
  getControlTicks: async () => ({ stream_id: "stream", last_seq: 0, missing_before_buffer: 0, ticks: [] }),
  getMcapStatus: async () => ({ cameras: {} }),
  getMcapReviews: () => state.reviews(),
  reviewMcapEpisode: state.review,
  ApiError: class ApiError extends Error { status = 0; },
  getMcapTimeline: state.timeline, getMcapSnapshot: state.snapshot, startMcapPlayback: state.playback,
  getCachedCalibrationPose: async () => null,
}));

function catalog(decision?: "pending" | "accepted" | "declined") {
  return { recordings: [
    { episode: { id: "b".repeat(32), task: "interrupted test", status: "interrupted" }, recording_available: false, review: null },
    { episode: { id: "a".repeat(32), task: "tuning", status: "saved", ended_at_ns: 1_000_000_000, review_decision: decision }, recording_available: true, review: null },
  ] };
}

async function settle() { await act(async () => { await new Promise(resolve => setTimeout(resolve, 0)); }); }
beforeEach(() => {
  state.mode = "idle"; state.stale = false; vi.clearAllMocks();
  state.get.mockResolvedValue({ arms: {} });
  state.reviews.mockImplementation(async () => catalog());
  state.snapshot.mockResolvedValue({ record: null });
  state.playback.mockResolvedValue({ playback_id: "recorded-session", delay_seconds: 0.3 });
  state.timeline.mockResolvedValue({ episode: { id: "a".repeat(32), task: "tuning" }, duration_seconds: 2, sample_count: 61, display_sample_count: 61,
    measured_control_hz: 30, max_control_gap_seconds: 0.034, cameras: ["obsbot"], topics: { "/robot/health": 3 }, profile: { limits: { wrist_roll: [-160, 160] } },
    ticks: [{ seconds: 0, timestamp_ns: 1000000000, observation: { "wrist_roll.pos": 159 }, action: { "wrist_roll.pos": 160 }, desired_action: { "wrist_roll.pos": 175 } }],
  });
});

test("recorded playback preserves measured and command distinctions without motor control posts", async () => {
  render(<MemoryRouter><InspectionWorkspace initialTab="recordings" /></MemoryRouter>); await settle();
  expect(screen.getByRole("region", { name: "Episode log" })).toBeVisible();
  expect(screen.getByText("interrupted test")).toBeVisible();
  expect(screen.getByText("No finalized MCAP")).toBeVisible();
  expect(state.timeline).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: /aaaaaaaa.*tuning/ })); await settle();
  expect(screen.getByRole("button", { name: /aaaaaaaa.*tuning/ })).toHaveAttribute("aria-pressed", "true");
  expect(state.timeline).toHaveBeenCalledWith("a".repeat(32));
  expect(screen.getByTestId("recorded-twin")).toHaveTextContent('"wrist_roll.pos":159');
  expect(screen.getByText("Position limit")).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Play recording" })); await settle();
  expect(state.playback).toHaveBeenCalledWith("a".repeat(32), 0, 1);
  expect(screen.getByRole("img", { name: "Recorded obsbot" }).getAttribute("src")).toContain("playback_id=recorded-session");
  fireEvent.click(screen.getByRole("button", { name: "Pause playback" }));
  expect(state.post).not.toHaveBeenCalled();
});

test("starting motion removes recorded playback and does not turn replay into robot commands", async () => {
  const view = render(<MemoryRouter><InspectionWorkspace initialTab="recordings" /></MemoryRouter>); await settle();
  fireEvent.click(screen.getByRole("button", { name: /aaaaaaaa.*tuning/ })); await settle();
  state.mode = "teleop";
  view.rerender(<MemoryRouter><InspectionWorkspace initialTab="recordings" /></MemoryRouter>);
  expect(screen.queryByTestId("recorded-twin")).not.toBeInTheDocument();
  expect(screen.getByText(/Stop motion before loading/)).toBeVisible();
  expect(state.post).not.toHaveBeenCalled();
});

test("missing camera frame is explicit and live inspection labels paused sampling", async () => {
  render(<MemoryRouter><InspectionWorkspace initialTab="recordings" /></MemoryRouter>); await settle();
  fireEvent.click(screen.getByRole("button", { name: /aaaaaaaa.*tuning/ })); await settle();
  fireEvent.error(screen.getByRole("img", { name: "Recorded obsbot" }));
  expect(screen.getByText(/No recorded frame available/)).toBeVisible();
  fireEvent.click(screen.getByRole("tab", { name: "Live data" })); await settle();
  expect(screen.getByText(/Control sampling paused/)).toBeVisible();
});

test("Foxglove button opens the selected finalized episode and reports a launch request", async () => {
  state.post.mockResolvedValue({ launch_requested: true });
  render(<MemoryRouter><InspectionWorkspace initialTab="recordings" /></MemoryRouter>); await settle();
  fireEvent.click(screen.getByRole("button", { name: /aaaaaaaa.*tuning/ })); await settle();
  fireEvent.click(screen.getByRole("button", { name: "Open this episode in Foxglove" })); await settle();
  expect(state.post).toHaveBeenCalledWith(`/api/mcap/reviews/${"a".repeat(32)}/open-foxglove`, {}, 60000);
  expect(screen.getByText("Foxglove launch requested for aaaaaaaa.")).toBeVisible();
  fireEvent.click(screen.getByRole("tab", { name: "Quality report" }));
  expect(screen.getByText(/Human task acceptance remains separate/)).toBeVisible();
});

test("recorded health never requests a future bucket and fractional end frames stay within the episode", async () => {
  const original = await state.timeline();
  state.timeline.mockResolvedValue({ ...original, duration_seconds: 2.0006 });
  render(<MemoryRouter><InspectionWorkspace initialTab="recordings" /></MemoryRouter>); await settle();
  fireEvent.click(screen.getByRole("button", { name: /aaaaaaaa.*tuning/ })); await settle();
  fireEvent.change(screen.getByRole("slider", { name: "Recorded timeline" }), { target: { value: "0.126" } }); await settle();
  expect(state.snapshot.mock.calls.every(call => call[2] <= 0.126)).toBe(true);
  fireEvent.change(screen.getByRole("slider", { name: "Recorded timeline" }), { target: { value: "2.0006" } }); await settle();
  const end = `/api/mcap/reviews/${"a".repeat(32)}/frames/obsbot?seconds=2.0006`;
  expect(screen.getByTestId("preload-obsbot")).toHaveAttribute("src", end);
  fireEvent.load(screen.getByTestId("preload-obsbot"));
  expect(screen.getByRole("img", { name: "Recorded obsbot" })).toHaveAttribute("src", end);
});

test("the playhead never shows a future pose, steps to retained ticks, and restarts at the end", async () => {
  const original = await state.timeline();
  const [tick] = original.ticks;
  state.timeline.mockResolvedValue({ ...original, topics: { ...original.topics, "/robot/control_tick": 2 },
    ticks: [{ ...tick, seconds: 0.1 }, { ...tick, seconds: 1.5, observation: { "wrist_roll.pos": 140 } }],
  });
  render(<MemoryRouter><InspectionWorkspace initialTab="recordings" /></MemoryRouter>); await settle();
  fireEvent.click(screen.getByRole("button", { name: "Open latest recording" })); await settle();
  expect(screen.getByText("Awaiting first encoder sample")).toBeVisible();
  expect(screen.getByTestId("recorded-twin")).not.toHaveTextContent("159");
  fireEvent.click(screen.getByRole("button", { name: "Next tick" }));
  expect(screen.getByTestId("recorded-twin")).toHaveTextContent("159");
  fireEvent.click(screen.getByRole("button", { name: "Next tick" }));
  expect(screen.getByTestId("recorded-twin")).toHaveTextContent("140");
  fireEvent.change(screen.getByRole("combobox", { name: "Recorded source" }), { target: { value: "/robot/control_tick" } });
  expect(screen.getByText(/Nearest preceding retained message at 1.500 s/)).toBeVisible();
  fireEvent.change(screen.getByRole("slider", { name: "Recorded timeline" }), { target: { value: "2" } });
  fireEvent.click(screen.getByRole("button", { name: "Play recording" })); await settle();
  expect(state.playback).toHaveBeenCalledWith("a".repeat(32), 0, 1);
});

async function tick(ms: number) { await act(async () => { await vi.advanceTimersByTimeAsync(ms); }); }
const HEALTH = (celsius: number) => ({ record: { seconds: 0, data: { arms: { follower: { active: true, motors: { shoulder_pan: { level: "ok", sample: { motor_id: 1, temperature_c: celsius } } } } } } } });

afterEach(() => { vi.useRealTimers(); });

const healthTable = () => within(screen.getByRole("columnheader", { name: "Raw status" }).closest("table")!);

async function openPlaying() {
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval", "performance"] });
  const view = render(<MemoryRouter><InspectionWorkspace initialTab="recordings" /></MemoryRouter>); await tick(1);
  fireEvent.click(screen.getByRole("button", { name: /aaaaaaaa.*tuning/ })); await tick(1);
  fireEvent.click(screen.getByRole("button", { name: "Play recording" })); await tick(1);
  return view;
}

test("a playing session keeps the last health record on screen while the next snapshot loads", async () => {
  const original = await state.timeline();
  state.timeline.mockResolvedValue({ ...original, duration_seconds: 4 });
  let resolveNext: ((value: unknown) => void) | undefined;
  state.snapshot.mockResolvedValueOnce(HEALTH(31)).mockImplementation(() => new Promise((resolve) => { resolveNext = resolve; }));
  await openPlaying();
  expect(healthTable().getByText("1 · shoulder_pan")).toBeVisible();
  expect(healthTable().getByText("31.0")).toBeVisible();
  const calls = state.snapshot.mock.calls.length;
  // 0.3 s start delay, then past the first whole second: a new snapshot key.
  await tick(1500);
  expect(screen.getByRole("button", { name: "Pause playback" })).toBeVisible();
  expect(state.snapshot.mock.calls.length).toBeGreaterThan(calls);
  expect(state.snapshot.mock.lastCall?.[2]).toBe(1);
  // The request is still in flight; the previous rows stay rendered.
  expect(healthTable().getByText("1 · shoulder_pan")).toBeVisible();
  expect(healthTable().getByText("31.0")).toBeVisible();
  await act(async () => { resolveNext?.(HEALTH(33)); });
  expect(healthTable().getByText("33.0")).toBeVisible();
  // During playback snapshots follow whole seconds, not every 0.25 s.
  const during = state.snapshot.mock.calls.length;
  await tick(500);
  expect(state.snapshot.mock.calls.length).toBe(during);
});

test("the natural end of a session keeps the last camera frame until the still frame loads", async () => {
  await openPlaying();
  const stream = screen.getByRole("img", { name: "Recorded obsbot" }).getAttribute("src");
  expect(stream).toContain("playback_id=recorded-session");
  await tick(2500);
  expect(screen.getByRole("button", { name: "Play recording" })).toBeVisible();
  expect(screen.getByRole("img", { name: "Recorded obsbot" })).toHaveAttribute("src", stream!);
  const still = `/api/mcap/reviews/${"a".repeat(32)}/frames/obsbot?seconds=2`;
  expect(screen.getByTestId("preload-obsbot")).toHaveAttribute("src", still);
  fireEvent.load(screen.getByTestId("preload-obsbot"));
  expect(screen.getByRole("img", { name: "Recorded obsbot" })).toHaveAttribute("src", still);
  expect(screen.queryByTestId("preload-obsbot")).not.toBeInTheDocument();
});

test("a transient stale safety status does not unmount, reload or disable the player", async () => {
  const view = await openPlaying();
  const twin = screen.getByTestId("recorded-twin");
  state.stale = true;
  view.rerender(<MemoryRouter><InspectionWorkspace initialTab="recordings" /></MemoryRouter>); await tick(100);
  expect(screen.getByTestId("recorded-twin")).toBe(twin);
  expect(screen.getByRole("button", { name: "Pause playback" })).toBeEnabled();
  expect(screen.getByRole("slider", { name: "Recorded timeline" })).toBeEnabled();
  expect(screen.getByText(/Robot status is stale/)).toBeVisible();
  state.stale = false;
  view.rerender(<MemoryRouter><InspectionWorkspace initialTab="recordings" /></MemoryRouter>); await tick(100);
  expect(screen.getByTestId("recorded-twin")).toBe(twin);
  expect(screen.getByRole("button", { name: "Pause playback" })).toBeEnabled();
  expect(state.timeline).toHaveBeenCalledTimes(1);
});

async function openLegacy(decision?: "pending" | "accepted" | "declined") {
  state.reviews.mockImplementation(async () => catalog(decision));
  state.review.mockImplementation(async (_id: string, review: { decision: "accepted" | "declined" }) => {
    state.reviews.mockImplementation(async () => catalog(review.decision));
    return catalog(review.decision).recordings[1].episode;
  });
  render(<MemoryRouter><InspectionWorkspace initialTab="recordings" /></MemoryRouter>); await settle();
  fireEvent.click(screen.getByRole("button", { name: /aaaaaaaa.*tuning/ })); await settle();
}
const reviewGroup = () => screen.queryByRole("group", { name: "Review saved episode" });

test("an unreviewed build 0001 episode reads Not reviewed and accepts in one action", async () => {
  await openLegacy();
  expect(screen.getByRole("button", { name: /aaaaaaaa.*Not reviewed.*tuning/ })).toBeVisible();
  const review = within(reviewGroup()!);
  expect(review.queryByRole("link")).not.toBeInTheDocument();
  const accept = review.getByRole("button", { name: "Accept episode" });
  expect(accept).toBeEnabled();
  expect(review.queryAllByRole("checkbox")).toHaveLength(0);
  // SoTeleop's review keys are not bound in SoBrain.
  fireEvent.keyDown(document.body, { key: "b" }); await settle();
  expect(state.review).not.toHaveBeenCalled();
  fireEvent.click(accept); await settle();
  expect(state.review).toHaveBeenCalledWith("a".repeat(32), { decision: "accepted", reason: "", task_complete: true, views_usable: true, motion_usable: true });
  expect(state.reviews.mock.calls.length).toBeGreaterThanOrEqual(2);
  expect(reviewGroup()).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: /aaaaaaaa.*accepted.*tuning/ })).toBeVisible();
});

test("a pending episode can be declined with a reason from SoBrain", async () => {
  await openLegacy("pending");
  expect(screen.getByRole("button", { name: /aaaaaaaa.*Awaiting review/ })).toBeVisible();
  const review = within(reviewGroup()!);
  fireEvent.change(review.getByLabelText(/Review note/), { target: { value: "gripper slipped" } });
  fireEvent.click(review.getByRole("button", { name: "Decline episode" })); await settle();
  expect(state.review).toHaveBeenCalledWith("a".repeat(32), expect.objectContaining({ decision: "declined", reason: "gripper slipped" }));
  expect(reviewGroup()).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: /aaaaaaaa.*declined/ })).toBeVisible();
});

test("not sure declines an unreviewed episode as operator unsure", async () => {
  await openLegacy();
  fireEvent.click(within(reviewGroup()!).getByRole("button", { name: "Not sure" })); await settle();
  expect(state.review).toHaveBeenCalledWith("a".repeat(32), expect.objectContaining({ decision: "declined", reason: "operator unsure" }));
});

test.each(["accepted", "declined"] as const)("an %s episode shows no review controls", async (decision) => {
  await openLegacy(decision);
  expect(screen.getByRole("button", { name: new RegExp(`aaaaaaaa.*${decision}`) })).toBeVisible();
  expect(reviewGroup()).not.toBeInTheDocument();
});

test("a failed review keeps the controls and shows the server's words", async () => {
  await openLegacy();
  state.review.mockRejectedValue(new Error("Episode is not saved"));
  fireEvent.click(within(reviewGroup()!).getByRole("button", { name: "Decline episode" })); await settle();
  expect(screen.getByRole("alert")).toHaveTextContent("Episode is not saved");
  expect(reviewGroup()).toBeInTheDocument();
});

test("the episode log shows the automatic reviewer's label beside the operator's", async () => {
  state.reviews.mockImplementation(async () => {
    const base = catalog("accepted");
    return { ...base, recordings: base.recordings.map((item, index) => index === 1 ? {
      ...item,
      episode: { ...item.episode, auto_review: { decision: "declined", reason: "gripper never closed", verifier: "scripts/auto_review_mcap.py", reviewed_at_ns: 5 } },
    } : item) };
  });
  render(<MemoryRouter><InspectionWorkspace initialTab="recordings" /></MemoryRouter>); await settle();
  expect(screen.getByRole("button", { name: /aaaaaaaa.*Operator: accepted · Auto: declined \(gripper never closed\).*tuning/ })).toBeVisible();
  // The operator already decided: no review form, whatever the automatic label says.
  fireEvent.click(screen.getByRole("button", { name: /aaaaaaaa/ })); await settle();
  expect(reviewGroup()).not.toBeInTheDocument();
});
