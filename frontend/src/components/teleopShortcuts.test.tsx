import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import McapWorkflow, { AUTO_HOME_REASON, HOME_BLOCKER } from "./McapWorkflow";
import type { McapEpisode } from "../api";
import { advance, FakeWebSocket, fakeShellTimers, installFakeBackend, installFakeWebSocket, jsonResponse, Shell, telemetryFrame, type FakeBackend } from "../test/harness";
import { UNSURE_REASON } from "./shortcuts/useActionKeys";

let backend: FakeBackend;
let active: McapEpisode | null;
let episodes: McapEpisode[];

beforeEach(() => {
  fakeShellTimers(); installFakeWebSocket(); backend = installFakeBackend();
  active = null; episodes = [];
  backend.route("GET", "/api/mcap/status", () => jsonResponse({ recorder: { recording: true, telemetry_fresh: true }, cameras: {}, active, episodes }));
  backend.route("POST", "/api/teleop/start", () => { backend.mode = "teleop"; return jsonResponse({ ok: true }); });
  backend.route("POST", "/api/teleop/stop", () => { backend.mode = "idle"; return jsonResponse({ ok: true }); });
  backend.route("POST", "/api/mcap/episodes/start", () => {
    active = { id: "episode-1", task: "move cube", source: "leader_teleop", status: "recording", started_at_ns: 1000, starting_segment: "test.mcap" };
    return jsonResponse(active);
  });
  backend.route("POST", "/api/mcap/episodes/save", () => {
    const saved = { ...active!, status: "saved" as const, ended_at_ns: 2000, review_decision: "pending" as const };
    episodes.push(saved); active = null;
    return jsonResponse(saved);
  });
  backend.route("POST", "/api/mcap/episodes/review", (call) => {
    const body = call.body as { decision: "accepted" | "declined" };
    episodes[0].review_decision = body.decision;
    return jsonResponse(episodes[0]);
  });
});

afterEach(() => { vi.useRealTimers(); window.sessionStorage.clear(); });

function press(key: string, init: KeyboardEventInit = {}, target: Element = document.body) {
  fireEvent.keyDown(target, { key, ...init });
}

async function open(task = "move cube") {
  window.sessionStorage.setItem("so101.episodeTask", task);
  render(<Shell path="/operate"><McapWorkflow /></Shell>);
  await advance(20); act(() => FakeWebSocket.broadcast(telemetryFrame(false))); await advance(20);
}

const reviewCalls = () => backend.callsTo("/api/mcap/episodes/review");

/** Record and save one episode, leaving it awaiting review. */
async function recordOne() {
  press("z"); await advance(30);
  press("x"); await advance(30);
  return within(screen.getByRole("group", { name: "Review saved episode" }));
}

describe("SoTeleop episode keys", () => {
  test("Z and X press the Start and Stop Teleop buttons", async () => {
    await open();
    const start = screen.getByRole("button", { name: "Start Teleop" });
    const stop = screen.getByRole("button", { name: "Stop Teleop" });
    expect(start).toHaveAttribute("aria-keyshortcuts", "z");
    expect(stop).toHaveAttribute("aria-keyshortcuts", "x");
    const clicks: string[] = [];
    start.addEventListener("click", () => clicks.push("start"));
    stop.addEventListener("click", () => clicks.push("stop"));
    press("z"); await advance(30);
    press("x"); await advance(30);
    expect(clicks).toEqual(["start", "stop"]);
    expect(backend.posts().filter((path) => !path.includes("heartbeat"))).toEqual([
      "/api/teleop/start", "/api/mcap/episodes/start", "/api/mcap/episodes/save", "/api/teleop/stop", "/api/robot/collapse",
    ]);
    // X is the normal stop and save, never a safety stop.
    expect(backend.callsTo("/api/robot/estop")).toHaveLength(0);
    expect(backend.callsTo("/api/robot/halt")).toHaveLength(0);
    // The only collapse is the automatic Home after a successful Halt.
    expect(backend.callsTo("/api/robot/collapse").map((call) => (call.body as { reason: string }).reason)).toEqual(["auto Home after Stop"]);
  });

  test("Z does nothing while Start Teleop is disabled", async () => {
    await open("");
    expect(screen.getByRole("button", { name: "Start Teleop" })).toBeDisabled();
    press("z"); await advance(30);
    expect(backend.callsTo("/api/teleop/start")).toHaveLength(0);
  });

  test("keys are ignored in a text field, on repeat, with modifiers and while a dialog is open", async () => {
    await open();
    press("z", {}, screen.getByLabelText("Episode task"));
    press("z", { repeat: true });
    press("z", { ctrlKey: true });
    press("z", { metaKey: true });
    press("z", { altKey: true });
    press("z", { shiftKey: true });
    press("z", { isComposing: true });
    await advance(30);
    expect(backend.callsTo("/api/teleop/start")).toHaveLength(0);

    press("?", { shiftKey: true }); await advance(10);
    const dialog = screen.getByRole("dialog", { name: "Keyboard shortcuts" });
    expect(within(dialog).getByText("SoTeleop episodes")).toBeInTheDocument();
    press("z"); press("x"); await advance(30);
    expect(backend.callsTo("/api/teleop/start")).toHaveLength(0);
    expect(backend.callsTo("/api/teleop/stop")).toHaveLength(0);
  });

  test("the letter after G is page navigation, not an episode key", async () => {
    await open();
    press("g"); press("x"); await advance(30);
    expect(backend.callsTo("/api/teleop/stop")).toHaveLength(0);
  });

  test("C presses Accept directly: there is no review checklist", async () => {
    await open();
    const review = await recordOne();
    const accept = review.getByRole("button", { name: "Accept episode" });
    expect(accept).toBeEnabled();
    expect(review.queryAllByRole("checkbox")).toHaveLength(0);
    const clicks: string[] = [];
    accept.addEventListener("click", () => clicks.push("accept"));
    press("c"); await advance(30);
    expect(clicks).toEqual(["accept"]);
    expect(reviewCalls()).toHaveLength(1);
    expect(reviewCalls()[0].body).toMatchObject({
      episode_id: "episode-1", decision: "accepted", reason: "",
      task_complete: true, views_usable: true, motion_usable: true,
    });
  });

  test("V declines the saved episode", async () => {
    await open();
    const review = await recordOne();
    const clicks: string[] = [];
    review.getByRole("button", { name: "Decline episode" }).addEventListener("click", () => clicks.push("decline"));
    press("v"); await advance(30);
    expect(clicks).toEqual(["decline"]);
    expect(reviewCalls()[0].body).toMatchObject({ episode_id: "episode-1", decision: "declined", reason: "" });
  });

  test("B declines the saved episode as operator unsure, like its button", async () => {
    await open();
    const review = await recordOne();
    const unsure = review.getByRole("button", { name: "Not sure" });
    expect(unsure).toHaveAttribute("aria-keyshortcuts", "b");
    press("b"); await advance(30);
    expect(reviewCalls()).toHaveLength(1);
    expect(reviewCalls()[0].body).toMatchObject({ episode_id: "episode-1", decision: "declined", reason: UNSURE_REASON });
    expect(UNSURE_REASON).toBe("operator unsure");
  });

  test("review keys do nothing with no episode awaiting review or while the review is busy", async () => {
    await open();
    press("c"); press("v"); press("b"); await advance(30);
    expect(reviewCalls()).toHaveLength(0);
    let release: (() => void) | undefined;
    backend.route("POST", "/api/mcap/episodes/review", () => new Promise<Response>((resolve) => {
      release = () => { episodes[0].review_decision = "declined"; resolve(jsonResponse(episodes[0])); };
    }));
    await recordOne();
    press("v"); await advance(5);
    expect(screen.getByRole("button", { name: "Not sure" })).toBeDisabled();
    press("b"); press("v"); await advance(5);
    expect(reviewCalls()).toHaveLength(1);
    release?.(); await advance(30);
  });

  test("Escape and H still go to safety, not to Stop Teleop", async () => {
    backend.statusExtra = { stop_kinds: ["estop", "halt", "collapse"] };
    await open();
    press("h"); await advance(30);
    expect(backend.callsTo("/api/robot/halt")).toHaveLength(1);
    press("Escape"); await advance(30);
    expect(backend.callsTo("/api/robot/estop")).toHaveLength(1);
    expect(backend.callsTo("/api/teleop/stop")).toHaveLength(0);
  });
});

describe("Home gate, automatic Home and mouse review", () => {
  const ALL_STOPS = ["estop", "halt", "collapse"];
  const controls = () => within(screen.getByRole("region", { name: "Teleop controls and readiness" }));
  const collapseCalls = () => backend.callsTo("/api/robot/collapse");

  test("Start waits for home_ready and a missing field does not block", async () => {
    backend.statusExtra = { stop_kinds: ALL_STOPS, home_ready: false };
    await open();
    const start = screen.getByRole("button", { name: "Start Teleop" });
    expect(start).toBeDisabled();
    // The reason is listed in the status board's details panel.
    fireEvent.click(screen.getByTestId("readiness-status"));
    expect(within(screen.getByRole("region", { name: "Readiness checks" })).getByText(HOME_BLOCKER)).toBeInTheDocument();
    expect(controls().getByText("Home required before Start")).toBeInTheDocument();
    backend.statusExtra = { stop_kinds: ALL_STOPS, home_ready: true };
    await advance(2100);
    expect(start).toBeEnabled();
    expect(screen.queryByText(HOME_BLOCKER)).not.toBeInTheDocument();
    expect(controls().getByText("Home complete")).toBeInTheDocument();
  });

  test("an older server without home_ready keeps Start available", async () => {
    await open();
    expect(screen.getByRole("button", { name: "Start Teleop" })).toBeEnabled();
    expect(screen.queryByText(HOME_BLOCKER)).not.toBeInTheDocument();
  });

  test("SoTeleop shows one Home and it sends the operator Collapse", async () => {
    backend.statusExtra = { stop_kinds: ALL_STOPS, home_ready: false };
    await open();
    expect(screen.getAllByRole("button", { name: "Home" })).toHaveLength(1);
    fireEvent.click(screen.getByTestId("teleop-home")); await advance(30);
    expect(collapseCalls()).toHaveLength(1);
    expect(collapseCalls()[0].body).toMatchObject({ reason: "operator pressed Collapse" });
  });

  test("Home with the motors already off confirms the resting pose instead of lowering", async () => {
    backend.statusExtra = { stop_kinds: ALL_STOPS, home_ready: false, torque_state: "off", stop_state: "none" };
    let answer = jsonResponse({ detail: "The arm is not at rest (wrist_flex 40° away)." }, 409);
    backend.route("POST", "/api/robot/home/confirm", () => answer);
    await open();
    fireEvent.click(screen.getByTestId("teleop-home")); await advance(30);
    expect(backend.callsTo("/api/robot/home/confirm")).toHaveLength(1);
    expect(collapseCalls()).toHaveLength(0);
    expect(screen.getByRole("alert")).toHaveTextContent("Home not confirmed");
    expect(screen.getByRole("alert")).toHaveTextContent("wrist_flex 40");
    answer = jsonResponse({ home_ready: true, rest_source: "recorded", deviation_deg: {} });
    fireEvent.click(screen.getByTestId("teleop-home")); await advance(30);
    expect(backend.callsTo("/api/robot/home/confirm")).toHaveLength(2);
    expect(collapseCalls()).toHaveLength(0);
  });

  test("Stop saves, Halts, then requests Home automatically", async () => {
    await open();
    fireEvent.click(screen.getByRole("button", { name: "Start Teleop" })); await advance(30);
    fireEvent.click(screen.getByRole("button", { name: "Stop Teleop" })); await advance(30);
    expect(backend.posts().filter((path) => !path.includes("heartbeat"))).toEqual([
      "/api/teleop/start", "/api/mcap/episodes/start", "/api/mcap/episodes/save", "/api/teleop/stop", "/api/robot/collapse",
    ]);
    expect(collapseCalls()[0].body).toMatchObject({ reason: AUTO_HOME_REASON });
    expect(AUTO_HOME_REASON).toBe("auto Home after Stop");
  });

  test("a failed save still Homes after a successful Halt", async () => {
    await open();
    press("z"); await advance(30);
    backend.route("POST", "/api/mcap/episodes/save", () => jsonResponse({ detail: "disk full" }, 409));
    press("x"); await advance(30);
    expect(collapseCalls()).toHaveLength(1);
    expect(screen.getByRole("alert")).toHaveTextContent("disk full");
  });

  test("a failed Halt never requests Home and keeps the E-stop advice", async () => {
    await open();
    press("z"); await advance(30);
    backend.route("POST", "/api/teleop/stop", () => jsonResponse({ detail: "bus timeout" }, 500));
    press("x"); await advance(30);
    expect(collapseCalls()).toHaveLength(0);
    expect(screen.getByRole("alert")).toHaveTextContent(/Halt failed: .*Use E-stop/);
  });

  test("a failed automatic Home is shown and the Home button stays available", async () => {
    backend.statusExtra = { stop_kinds: ALL_STOPS };
    backend.route("POST", "/api/robot/collapse", () => jsonResponse({ detail: "rest pose unknown" }, 409));
    await open();
    press("z"); await advance(30);
    press("x"); await advance(30);
    expect(collapseCalls()).toHaveLength(1);
    expect(screen.getByText(/Automatic Home failed: .*rest pose unknown/)).toBeInTheDocument();
    expect(screen.getByTestId("teleop-home")).toBeEnabled();
  });

  test("left-click in the review zone accepts", async () => {
    await open();
    await recordOne();
    const zone = screen.getByTestId("review-click-zone");
    expect(zone).toHaveTextContent("Left-click: Accept · Right-click: Decline");
    expect(zone).not.toHaveTextContent("three checks");
    fireEvent.click(zone, { button: 0 }); await advance(30);
    expect(reviewCalls()).toHaveLength(1);
    expect(reviewCalls()[0].body).toMatchObject({ episode_id: "episode-1", decision: "accepted", task_complete: true, views_usable: true, motion_usable: true });
  });

  test("right-click in the review zone declines and suppresses the context menu", async () => {
    await open();
    const review = await recordOne();
    fireEvent.change(review.getByLabelText(/Review note/), { target: { value: "dropped cube" } });
    const zone = screen.getByTestId("review-click-zone");
    expect(fireEvent.contextMenu(zone)).toBe(false);
    await advance(30);
    expect(reviewCalls()).toHaveLength(1);
    expect(reviewCalls()[0].body).toMatchObject({ decision: "declined", reason: "operator declined (right-click): dropped cube" });
  });

  test("clicks on controls inside the zone, modified clicks and clicks outside it do not submit", async () => {
    await open();
    const review = await recordOne();
    fireEvent.click(review.getByLabelText(/Review note/));
    fireEvent.click(review.getByText(/Review note/));
    const zone = screen.getByTestId("review-click-zone");
    fireEvent.click(zone, { ctrlKey: true });
    fireEvent.click(zone, { shiftKey: true });
    fireEvent.click(zone, { button: 1 });
    expect(fireEvent.contextMenu(zone, { ctrlKey: true })).toBe(true);
    fireEvent.click(document.body);
    expect(fireEvent.contextMenu(document.body)).toBe(true);
    await advance(30);
    expect(reviewCalls()).toHaveLength(0);
  });

  test("a double click submits once", async () => {
    await open();
    await recordOne();
    const zone = screen.getByTestId("review-click-zone");
    fireEvent.click(zone); fireEvent.click(zone); fireEvent.dblClick(zone);
    fireEvent.contextMenu(zone);
    await advance(30);
    expect(reviewCalls()).toHaveLength(1);
  });
});
