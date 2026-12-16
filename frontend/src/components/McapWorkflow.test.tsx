import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import McapWorkflow, { cameraPreviewUrl, encoderSampleFresh } from "./McapWorkflow";
import { ReadinessIndicator } from "./safety/ReadinessStatus";
import { SafetyProvider } from "./safety/SafetyProvider";
import { TelemetryProvider } from "../hooks/useTelemetry";
import { advance, FakeWebSocket, fakeShellTimers, installFakeBackend, installFakeWebSocket, jsonResponse, telemetryFrame, type FakeBackend } from "../test/harness";
import type { McapEpisode } from "../api";
import { MemoryRouter } from "react-router-dom";

let backend: FakeBackend;
let active: McapEpisode | null;
let episodes: McapEpisode[];
let recording: boolean;

test("a sample arriving between clock ticks stays fresh without hiding expired or future samples", () => {
  expect(encoderSampleFresh(1.05, 1060, 1000)).toBe(true);
  expect(encoderSampleFresh(1.05, 1060, 1500)).toBe(true);
  // The twin keeps the last sample for three seconds, then ages it out.
  expect(encoderSampleFresh(1.05, 1060, 4049)).toBe(true);
  expect(encoderSampleFresh(1.05, 1060, 4050)).toBe(false);
  expect(encoderSampleFresh(1.1, 1060, 1000)).toBe(false);
});

beforeEach(() => {
  fakeShellTimers(); installFakeWebSocket(); backend = installFakeBackend();
  active = null; episodes = []; recording = true;
  backend.route("GET", "/api/mcap/status", () => jsonResponse({ recorder: { recording, telemetry_fresh: true }, cameras: { realsense: { live: true } }, active, episodes }));
  backend.route("POST", "/api/teleop/start", () => { backend.mode = "teleop"; return jsonResponse({ ok: true }); });
  backend.route("POST", "/api/teleop/stop", () => { backend.mode = "idle"; return jsonResponse({ ok: true }); });
  backend.route("POST", "/api/mcap/episodes/start", () => {
    active = { id: "episode-1", task: "move cube", source: "leader_teleop", status: "recording", started_at_ns: 1000, starting_segment: "test.mcap" };
    return jsonResponse(active);
  });
  backend.route("POST", "/api/mcap/episodes/save", () => { const saved = { ...active!, status: "saved" as const, ended_at_ns: 2000 }; episodes.push(saved); active = null; return jsonResponse(saved); });
});

async function open(task = "move cube") {
  window.sessionStorage.setItem("so101.episodeTask", task);
  render(<MemoryRouter><TelemetryProvider><SafetyProvider><ReadinessIndicator /><McapWorkflow /></SafetyProvider></TelemetryProvider></MemoryRouter>);
  await advance(20); act(() => FakeWebSocket.broadcast(telemetryFrame(false))); await advance(20);
}

test("blank task blocks teleop and the entered task stays in the browser tab", async () => {
  await open("");
  const task = screen.getByLabelText("Episode task");
  const start = screen.getByRole("button", { name: "Start Teleop" });
  expect(start).toBeDisabled();
  fireEvent.change(task, { target: { value: "   " } });
  fireEvent.click(start);
  expect(backend.callsTo("/api/teleop/start")).toHaveLength(0);
  fireEvent.change(task, { target: { value: "  move cube  " } });
  expect(start).toBeEnabled();
  expect(window.sessionStorage.getItem("so101.episodeTask")).toBe("  move cube  ");
  fireEvent.click(start); await advance(30);
  expect(backend.callsTo("/api/teleop/start")[0].body).toMatchObject({ fps: 30 });
  expect(backend.callsTo("/api/mcap/episodes/start")[0].body).toMatchObject({ task: "move cube" });
});

test("selecting 60 Hz sends that control rate when opening an episode", async () => {
  await open();
  const rate = screen.getByLabelText("Control rate");
  fireEvent.change(rate, { target: { value: "60" } });
  fireEvent.click(screen.getByRole("button", { name: "Start Teleop" }));
  expect(rate).toBeDisabled();
  await advance(30);
  expect(backend.callsTo("/api/teleop/start")[0].body).toMatchObject({
    fps: 60, review_before_recording: true,
  });
  expect(backend.callsTo("/api/mcap/episodes/start")).toHaveLength(1);
});

test("Start and Stop Teleop automatically open and save one MCAP episode", async () => {
  await open();
  expect(screen.getByRole("img", { name: "realsense arm camera" })).toHaveAttribute("src", cameraPreviewUrl("realsense"));
  expect(screen.getByText("Waiting for the D405 wrist camera.")).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Episode task"), { target: { value: "move cube" } });
  fireEvent.click(screen.getByRole("button", { name: "Start Teleop" })); await advance(30);
  expect(backend.callsTo("/api/mcap/episodes/start")[0].body).toMatchObject({ task: "move cube", operator_id: expect.any(String) });
  fireEvent.click(screen.getByRole("button", { name: "Stop Teleop" })); await advance(30);
  expect(screen.getByRole("link", { name: "Episode saved · Open in SoBrain" })).toHaveAttribute("href", "/episodes?episode=episode-1");
  expect(backend.callsTo("/api/mcap/episodes/save")[0].body).toMatchObject({ episode_id: "episode-1" });
  expect(backend.callsTo("/api/teleop/stop")).toHaveLength(1);
  expect(backend.posts().filter((path) => !path.includes("heartbeat"))).toEqual([
    "/api/teleop/start", "/api/mcap/episodes/start", "/api/mcap/episodes/save", "/api/teleop/stop", "/api/robot/collapse",
  ]);
});

test("saved episode blocks the next start until accepted or declined", async () => {
  await open("fold_yellow_cloth_v1");
  // The task menu is drawn under the field (no detached native datalist).
  expect(document.querySelector("datalist")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Show known tasks" }));
  const menu = screen.getByRole("listbox", { name: "Known tasks" });
  expect(within(menu).getAllByRole("option").map((option) => option.textContent)).toEqual(["test", "fold_yellow_cloth_v1"]);
  fireEvent.click(within(menu).getByRole("option", { name: "test" }));
  expect(screen.getByLabelText("Episode task")).toHaveValue("test");
  expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Episode task"), { target: { value: "fold_yellow_cloth_v1" } });
  backend.route("POST", "/api/mcap/episodes/save", () => {
    const saved = { ...active!, status: "saved" as const, review_decision: "pending" as const };
    episodes.push(saved); active = null;
    return jsonResponse(saved);
  });
  backend.route("POST", "/api/mcap/episodes/review", () => {
    episodes[0].review_decision = "accepted";
    return jsonResponse(episodes[0]);
  });
  const start = screen.getByRole("button", { name: "Start Teleop" });
  fireEvent.click(start); await advance(30);
  fireEvent.click(screen.getByRole("button", { name: "Stop Teleop" })); await advance(30);
  expect(start).toBeDisabled();
  const review = within(screen.getByRole("group", { name: "Review saved episode" }));
  const accept = review.getByRole("button", { name: "Accept episode" });
  expect(accept).toBeEnabled();  // no checklist: Accept is one action
  expect(review.queryAllByRole("checkbox")).toHaveLength(0);
  expect(review.getByRole("button", { name: "Decline episode" })).toBeEnabled();
  fireEvent.click(accept); await advance(30);
  expect(backend.callsTo("/api/mcap/episodes/review")[0].body).toMatchObject({
    episode_id: "episode-1", decision: "accepted",
    task_complete: true, views_usable: true, motion_usable: true,
  });
  expect(start).toBeEnabled();
});

test("recorder failure blocks new starts while Halt remains available", async () => {
  recording = false; await open();
  expect(screen.getByRole("button", { name: "Start Teleop" })).toBeDisabled();
  // The reason shows in the readiness status beside Halt, not in the panel.
  fireEvent.click(screen.getByTestId("readiness-status"));
  expect(within(screen.getByRole("region", { name: "Readiness checks" }))
    .getByText(/Start the local MCAP recording service\./)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Stop Teleop" })); await advance(30);
  expect(backend.callsTo("/api/teleop/stop")).toHaveLength(1);
});

test("an idle ready recorder allows teleop and an episode without continuous disk recording", async () => {
  backend.route("GET", "/api/mcap/status", () => jsonResponse({
    recorder: { recording: false, service_ready: true, telemetry_fresh: false },
    cameras: { obsbot: { live: true } }, active, episodes,
  }));
  await open();
  expect(screen.queryByText(/waiting for activity/)).not.toBeInTheDocument();
  expect(screen.queryByText(/Leader teleop stopped/)).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Start Teleop" })).toBeEnabled();
  fireEvent.click(screen.getByRole("button", { name: "Start Teleop" })); await advance(30);
  expect(backend.callsTo("/api/mcap/episodes/start")).toHaveLength(1);
  expect(screen.queryByRole("button", { name: "Start MCAP episode" })).not.toBeInTheDocument();
});

test("local previews use separate relay origins while remote and HTTPS clients retain the proxy", () => {
  expect(cameraPreviewUrl("obsbot", "http://127.0.0.1:8000")).toBe("http://127.0.0.1:8765/stream.mjpg");
  expect(cameraPreviewUrl("realsense", "http://localhost:8000")).toBe("http://localhost:8770/stream.mjpg");
  expect(cameraPreviewUrl("d405", "http://127.0.0.1:8000")).toBe("http://127.0.0.1:8771/stream.mjpg");
  expect(cameraPreviewUrl("obsbot", "https://robot.example")).toBe("/api/mcap/cameras/obsbot/stream.mjpg");
  expect(cameraPreviewUrl("obsbot", "http://192.168.1.2:8000")).toBe("/api/mcap/cameras/obsbot/stream.mjpg");
});

test("a failed MCAP start Halts teleop and exposes the capture failure", async () => {
  backend.route("POST", "/api/mcap/episodes/start", () => jsonResponse({ detail: "Capture unavailable" }, 409));
  await open();
  fireEvent.click(screen.getByRole("button", { name: "Start Teleop" })); await advance(30);
  expect(backend.callsTo("/api/teleop/stop")).toHaveLength(1);
  expect(screen.getByRole("alert")).toHaveTextContent("Capture unavailable");
  expect(episodes).toHaveLength(0);
});

test("a failed episode save still Halts and never claims the episode was saved", async () => {
  await open();
  fireEvent.click(screen.getByRole("button", { name: "Start Teleop" })); await advance(30);
  backend.route("POST", "/api/mcap/episodes/save", () => jsonResponse({ detail: "Disk unavailable" }, 409));
  fireEvent.click(screen.getByRole("button", { name: "Stop Teleop" })); await advance(30);
  expect(backend.callsTo("/api/teleop/stop")).toHaveLength(1);
  expect(screen.getByRole("alert")).toHaveTextContent("Disk unavailable");
  expect(episodes).toHaveLength(0);
});

test("Stop during a pending start Halts immediately and again after a late start acknowledgement", async () => {
  let acknowledge!: () => void;
  backend.route("POST", "/api/teleop/start", () => new Promise<Response>((resolve) => {
    acknowledge = () => { backend.mode = "teleop"; resolve(jsonResponse({ ok: true })); };
  }));
  await open();
  fireEvent.click(screen.getByRole("button", { name: "Start Teleop" })); await advance(10);
  fireEvent.click(screen.getByRole("button", { name: "Stop Teleop" })); await advance(10);
  expect(backend.callsTo("/api/teleop/stop")).toHaveLength(1);
  acknowledge(); await advance(30);
  expect(backend.callsTo("/api/teleop/stop")).toHaveLength(2);
  expect(backend.callsTo("/api/mcap/episodes/start")).toHaveLength(0);
});

test("an unresponsive episode save cannot delay Halt beyond one second", async () => {
  await open();
  fireEvent.click(screen.getByRole("button", { name: "Start Teleop" })); await advance(30);
  const fetch = window.fetch;
  vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) => {
    if (String(input).includes("/api/mcap/episodes/save")) return new Promise<Response>((_resolve, reject) => {
      init?.signal?.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError")));
    });
    return fetch(input, init);
  });
  fireEvent.click(screen.getByRole("button", { name: "Stop Teleop" })); await advance(1100);
  expect(backend.callsTo("/api/teleop/stop")).toHaveLength(1);
  expect(screen.getByRole("alert")).toBeInTheDocument();
});

test("the visual stage prioritizes table and wrist cameras while the control rail owns preflight and recording", async () => {
  backend.statusExtra = { backend: "real", mock: false, torque_state: "off" };
  backend.route("GET", "/api/mcap/status", () => jsonResponse({
    recorder: { recording: false, service_ready: true }, active, episodes,
    cameras: Object.fromEntries(["obsbot", "camera_1", "camera_2", "realsense", "d405"].map((name) => [name, { live: true, actual_preview_fps: 30 }])),
  }));
  backend.route("GET", "/api/orchestrator/status", () => jsonResponse({
    services: [], faults: [], teleop_ready: false, preflight: { ready_for_hardware: false, created_at: "2026-10-27T10:00:00Z",
    checks: [
      { key: "rest.follower", title: "Rest pose", status: "fail", blocking: true, message: "Rest pose needs review", remediation: "Record the supported rest." },
      { key: "storage", title: "Storage", status: "pass", blocking: false, message: "Space available" },
    ] },
  }));
  render(<MemoryRouter><TelemetryProvider><SafetyProvider><ReadinessIndicator /><McapWorkflow /></SafetyProvider></TelemetryProvider></MemoryRouter>);
  await advance(40);
  const visuals = screen.getByTestId("operate-visuals");
  const controls = screen.getByTestId("operate-controls");
  // One fixed screen at every width: neither column scrolls.
  expect(visuals).toHaveClass("overflow-hidden");
  expect(controls).toHaveClass("overflow-hidden");
  expect(screen.getByTestId("operate-workflow")).toHaveClass("h-full", "overflow-hidden", "sm:grid-cols-[minmax(0,3fr)_minmax(260px,1fr)]");
  expect(within(visuals).getAllByRole("img", { name: /arm camera$/ })).toHaveLength(2);
  expect(within(visuals).getByText("D435i · Table view")).toBeInTheDocument();
  expect(within(visuals).getByText("D405 · Wrist view")).toBeInTheDocument();
  expect(within(visuals).queryByRole("img", { name: "obsbot arm camera" })).not.toBeInTheDocument();
  expect(within(controls).getByText("Observation cameras")).toBeInTheDocument();
  expect(within(visuals).getByRole("region", { name: "Follower arm" })).toBeInTheDocument();
  expect(within(controls).getByRole("button", { name: "Start Teleop" })).toBeDisabled();
  expect(within(controls).getByRole("button", { name: "Stop Teleop" })).toBeEnabled();
  // Preflight and its blockers moved to the readiness status beside Halt.
  expect(within(controls).queryByText(/Automatic preflight/)).not.toBeInTheDocument();
  expect(within(controls).queryByText(/Motion blocked/)).not.toBeInTheDocument();
  expect(within(controls).queryByText(/Press Home first/)).not.toBeInTheDocument();
  fireEvent.click(screen.getByTestId("readiness-status"));
  expect(screen.getByText(/Waiting for automatic preflight to clear\./)).toBeInTheDocument();
  expect(within(controls).queryByText("Rest pose needs review")).not.toBeInTheDocument();
  expect(backend.callsTo("/api/preflight", "POST")).toHaveLength(0);
  expect(backend.callsTo("/api/teleop/start")).toHaveLength(0);
  expect(backend.callsTo("/api/calibration/pose/follower", "POST")).toHaveLength(0);
});

test("a disarmed follower supplies live encoder readings on dashboard load", async () => {
  backend.statusExtra = { backend: "real", mock: false, torque_state: "off" };
  backend.route("POST", "/api/calibration/pose/follower/monitor", () => jsonResponse({
    arm: "follower", backend: "real", captured_at: Date.now() / 1000, complete: true,
    observation: { "shoulder_pan.pos": 1, "shoulder_lift.pos": -95, "elbow_flex.pos": 96,
      "wrist_flex.pos": 34, "wrist_roll.pos": 0, "gripper.pos": 0 },
  }));
  await open();
  expect(screen.getByText("Fresh encoder sample")).toBeInTheDocument();
  expect(backend.callsTo("/api/calibration/pose/follower", "POST")).toHaveLength(0);
});

test("the twin tolerates several failed idle reads, ages out at three seconds, and recovers", async () => {
  backend.statusExtra = { backend: "real", mock: false, torque_state: "off" };
  let fail = false;
  backend.route("POST", "/api/calibration/pose/follower/monitor", () => fail
    ? jsonResponse({ detail: "Bus busy" }, 503)
    : jsonResponse({
      arm: "follower", backend: "real", captured_at: Date.now() / 1000, complete: true,
      observation: { "shoulder_pan.pos": 1, "shoulder_lift.pos": -95, "elbow_flex.pos": 96,
        "wrist_flex.pos": 34, "wrist_roll.pos": 0, "gripper.pos": 0 },
    }));
  await open();
  fireEvent.click(screen.getByTestId("readiness-status"));
  const checks = screen.getByRole("region", { name: "Readiness checks" });
  fail = true;
  await advance(2000);
  expect(screen.getByText("Fresh encoder sample")).toBeInTheDocument();
  expect(checks).not.toHaveTextContent("Encoder read unavailable");
  await advance(1100);
  expect(screen.getByText("Last known pose", { exact: true })).toBeInTheDocument();
  expect(checks).toHaveTextContent("Encoder read unavailable: Bus busy");
  fail = false;
  await advance(300);
  expect(screen.getByText("Fresh encoder sample")).toBeInTheDocument();
});

test("a dropped teleop socket only marks the twin stale after the last sample ages out", async () => {
  backend.mode = "teleop";
  await open();
  act(() => FakeWebSocket.broadcast(telemetryFrame(false, {
    mode: "teleop",
    observation: { "shoulder_pan.pos": 1, "shoulder_lift.pos": -50, "elbow_flex.pos": 60,
      "wrist_flex.pos": 20, "wrist_roll.pos": 0, "gripper.pos": 0 },
  })));
  expect(screen.getByText("Fresh encoder sample")).toBeInTheDocument();
  act(() => FakeWebSocket.latest().drop());
  await advance(2000);
  expect(screen.getByText("Fresh encoder sample")).toBeInTheDocument();
  await advance(1100);
  expect(screen.getByText("Last known pose", { exact: true })).toBeInTheDocument();
});

test("an armed control session does not poll for idle encoder readings", async () => {
  backend.statusExtra = { backend: "real", mock: false, torque_state: "off" };
  backend.armed = true;
  await open();
  expect(backend.callsTo("/api/calibration/pose/follower/monitor")).toHaveLength(0);
});

test("after Home, a fresh idle read wins over the last control-loop pose", async () => {
  backend.statusExtra = { backend: "real", mock: false, torque_state: "off" };
  const home = {
    "shoulder_pan.pos": 2, "shoulder_lift.pos": -99, "elbow_flex.pos": 96,
    "wrist_flex.pos": 34, "wrist_roll.pos": 0, "gripper.pos": 1,
  };
  backend.route("POST", "/api/calibration/pose/follower/monitor", () => jsonResponse({
    arm: "follower", backend: "real", captured_at: Date.now() / 1000, complete: true,
    observation: home,
  }));
  await open();
  act(() => FakeWebSocket.broadcast(telemetryFrame(false, {
    t: Date.now() / 1000,
    observation_live: false,
    observation: { ...home, "shoulder_lift.pos": -30 },
  })));
  await advance(20);
  expect(screen.getByText("Fresh encoder sample")).toBeInTheDocument();
});

test("the status board shows each problem in turn without a click, and hides retired cameras", async () => {
  backend.route("GET", "/api/orchestrator/status", () => jsonResponse({
    teleop_ready: false, preflight: null, faults: [],
    services: [
      { id: "so101-realsense.service", label: "D435i table camera", state: "offline", detail: "Systemd unit stopped", journal: [] },
      { id: "so101-camera-1.service", label: "icSpring camera 1", state: "offline", detail: "Systemd unit stopped", journal: [] },
      { id: "so101-arm-camera.service", label: "OBSBOT arm camera", state: "ready", detail: "Fresh camera frames received", journal: [] },
    ],
  }));
  recording = false;
  await open("");
  await advance(2100);
  const board = screen.getByTestId("readiness-status");
  const seen = new Set<string>();
  for (let step = 0; step < 6; step += 1) {
    seen.add(screen.getByTestId("status-board-message").textContent ?? "");
    await advance(3000);
  }
  // It cycles on its own through the recorder warning and the offline D435i service.
  expect([...seen].some((text) => text.includes("Start the local MCAP recording service."))).toBe(true);
  expect([...seen].some((text) => text.includes("D435i table camera"))).toBe(true);
  expect([...seen].some((text) => text.includes("icSpring"))).toBe(false);
  expect(board).toHaveTextContent("1/2");
  fireEvent.click(board);
  const panel = screen.getByRole("region", { name: "Readiness checks" });
  expect(within(panel).getByRole("region", { name: "Services" })).not.toHaveTextContent("icSpring");
  expect(within(panel).getByRole("region", { name: "Diagnostics" })).toBeInTheDocument();
  expect(within(panel).getByRole("region", { name: "Recent events" })).toBeInTheDocument();
});

test("the latest saved episode is a card with its thumbnail, task and Watch now", async () => {
  episodes = [{ id: "a".repeat(32), task: "fold_yellow_cloth_v1", source: "leader_teleop", status: "saved",
    started_at_ns: Date.UTC(2026, 11, 12, 20, 30) * 1e6, ended_at_ns: Date.UTC(2026, 11, 12, 20, 31) * 1e6, review_decision: "accepted" }];
  await open();
  const card = screen.getByTestId("latest-episode");
  expect(card).toHaveAttribute("href", `/episodes?episode=${"a".repeat(32)}`);
  expect(card).toHaveTextContent("fold_yellow_cloth_v1");
  expect(card).toHaveTextContent("Watch now");
  expect(card).toHaveTextContent("aaaaaaaa");
  const thumb = card.querySelector("img");
  expect(thumb).toHaveAttribute("src", `/api/mcap/reviews/${"a".repeat(32)}/frames/realsense?seconds=1`);
  // A thumbnail the server refuses (for example while the arm moves) falls back to a plain tile.
  fireEvent.error(thumb!);
  expect(card.querySelector("img")).toBeNull();
});
