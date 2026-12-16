// "Clear fault and Home again" through both Home buttons (SoTeleop and the
// SafetyBar), against the fake backend.
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, test } from "vitest";
import McapWorkflow from "../McapWorkflow";
import { REHOME_REASON } from "../../lib/homeRecovery";
import { advance, FakeWebSocket, fakeShellTimers, installFakeBackend, installFakeWebSocket, jsonResponse, Shell, telemetryFrame, type FakeBackend } from "../../test/harness";

const FAULT = "Collapse fell back to torque-off (timeout): not at the rest pose within 11.0 s (3.7 deg to go)";
const NOT_AT_REST = "The arm is not at rest (elbow_flex 23°, shoulder_lift 4° away). With the motors off, support the arm and place it in the rest pose by hand, then press Home again.";
const POWER_TEXT = "Power the motors and lower the arm to rest at 15 °/s. Keep clear.";

let backend: FakeBackend;
let confirmAnswer: () => Response;
let resetAnswer: () => Response;

beforeEach(() => {
  fakeShellTimers(); installFakeWebSocket(); backend = installFakeBackend();
  backend.route("GET", "/api/mcap/status", () => jsonResponse({ recorder: { recording: true, telemetry_fresh: true }, cameras: {}, active: null, episodes: [] }));
  backend.statusExtra = { stop_kinds: ["estop", "halt", "collapse"], home_ready: false, torque_state: "off", stop_state: "none", fault: FAULT };
  resetAnswer = () => {
    backend.statusExtra = { ...backend.statusExtra, fault: null };
    return jsonResponse({ ok: true, detail: "runtime fault cleared" });
  };
  confirmAnswer = () => jsonResponse({ home_ready: true, rest_source: "recorded", deviation_deg: {} });
  backend.route("POST", "/api/robot/fault/reset", () => resetAnswer());
  backend.route("POST", "/api/robot/home/confirm", () => confirmAnswer());
  backend.route("POST", "/api/control/lease", () => jsonResponse({ id: "lease-1", source: "home recovery", server_time: "" }));
  backend.route("POST", "/api/control/arm", () => jsonResponse({ armed: true, safety_state: "armed", lease: null, watchdog_ms: 500, last_command_at: null }));
  backend.route("DELETE", "/api/control/lease/lease-1", () => jsonResponse({ ok: true, detail: "released" }));
});

async function open() {
  window.sessionStorage.setItem("so101.episodeTask", "move cube");
  render(<Shell path="/operate"><McapWorkflow /></Shell>);
  await advance(20); act(() => FakeWebSocket.broadcast(telemetryFrame(false))); await advance(20);
}

const teleopHome = () => screen.getByTestId("teleop-home");
const dialog = () => screen.getByRole("alertdialog");
const posts = (path: string) => backend.callsTo(path).length;
const powered = () => posts("/api/control/lease") + posts("/api/control/arm") + posts("/api/robot/collapse");

// SoTeleop has one Home (the rail); the duplicate in "Calibration & pose
// checks" was removed at the operator's request.
describe.each([
  ["SoTeleop", teleopHome],
])("%s Home after a faulted Home", (_name, home) => {
  test("asks first, then clears the fault and confirms Home at rest without powering anything", async () => {
    await open();
    fireEvent.click(home()); await advance(30);
    // Nothing is sent before the operator confirms.
    expect(posts("/api/robot/fault/reset")).toBe(0);
    expect(posts("/api/robot/home/confirm")).toBe(0);
    expect(within(dialog()).getByTestId("home-recovery-fault")).toHaveTextContent(FAULT);
    fireEvent.click(within(dialog()).getByRole("button", { name: "Clear fault and check rest" })); await advance(30);
    expect(posts("/api/robot/fault/reset")).toBe(1);
    expect(posts("/api/robot/home/confirm")).toBe(1);
    expect(powered()).toBe(0);
    expect(screen.queryByRole("alertdialog")).toBeNull();
  });

  test("Cancel sends nothing", async () => {
    await open();
    fireEvent.click(home()); await advance(30);
    fireEvent.click(within(dialog()).getByRole("button", { name: "Cancel" })); await advance(30);
    expect(posts("/api/robot/fault/reset")).toBe(0);
    expect(powered()).toBe(0);
    expect(screen.queryByRole("alertdialog")).toBeNull();
  });

  test("a 409 on the fault reset is shown and stops the flow", async () => {
    resetAnswer = () => jsonResponse({ detail: "torque-off is still unconfirmed; send power_cut_acknowledged after cutting physical power" }, 409);
    await open();
    fireEvent.click(home()); await advance(30);
    fireEvent.click(within(dialog()).getByRole("button", { name: "Clear fault and check rest" })); await advance(30);
    expect(within(dialog()).getByRole("alert")).toHaveTextContent("Fault not cleared: torque-off is still unconfirmed");
    expect(posts("/api/robot/home/confirm")).toBe(0);
    expect(powered()).toBe(0);
  });

  test("not at rest: shows the joints, and declining leaves the motors off", async () => {
    confirmAnswer = () => jsonResponse({ detail: NOT_AT_REST }, 409);
    await open();
    fireEvent.click(home()); await advance(30);
    fireEvent.click(within(dialog()).getByRole("button", { name: "Clear fault and check rest" })); await advance(30);
    const offsets = within(dialog()).getByRole("list", { name: "Joints away from rest" });
    expect(offsets).toHaveTextContent("elbow flex: 23° from rest");
    expect(offsets).toHaveTextContent("shoulder lift: 4° from rest");
    expect(dialog()).toHaveTextContent(POWER_TEXT);
    expect(powered()).toBe(0);
    fireEvent.click(within(dialog()).getByRole("button", { name: "Leave the motors off" })); await advance(30);
    expect(powered()).toBe(0);
    expect(screen.queryByRole("alertdialog")).toBeNull();
  });

  test("not at rest: only the second confirm powers, holds, then Homes", async () => {
    confirmAnswer = () => jsonResponse({ detail: NOT_AT_REST }, 409);
    await open();
    fireEvent.click(home()); await advance(30);
    fireEvent.click(within(dialog()).getByRole("button", { name: "Clear fault and check rest" })); await advance(30);
    expect(powered()).toBe(0);
    fireEvent.click(within(dialog()).getByRole("button", { name: "Power and lower to rest" })); await advance(30);
    const order = backend.calls
      .filter((call) => ["/api/control/lease", "/api/control/arm", "/api/control/lease/lease-1", "/api/robot/collapse"].includes(call.path) && call.method !== "GET")
      .map((call) => `${call.method} ${call.path}`);
    expect(order).toEqual(["POST /api/control/lease", "POST /api/control/arm", "DELETE /api/control/lease/lease-1", "POST /api/robot/collapse"]);
    expect(backend.callsTo("/api/control/lease")[0].body).toMatchObject({ source: "home recovery" });
    expect(backend.callsTo("/api/robot/collapse")[0].body).toMatchObject({ reason: REHOME_REASON });
    expect(screen.queryByRole("alertdialog")).toBeNull();
  });

  test("a failed arm is shown, the lease is given back, and Home is never requested", async () => {
    confirmAnswer = () => jsonResponse({ detail: NOT_AT_REST }, 409);
    backend.route("POST", "/api/control/arm", () => jsonResponse({ detail: "robot is busy (calibration)" }, 409));
    await open();
    fireEvent.click(home()); await advance(30);
    fireEvent.click(within(dialog()).getByRole("button", { name: "Clear fault and check rest" })); await advance(30);
    fireEvent.click(within(dialog()).getByRole("button", { name: "Power and lower to rest" })); await advance(30);
    expect(within(dialog()).getByRole("alert")).toHaveTextContent("Could not power the motors: robot is busy (calibration)");
    expect(posts("/api/control/arm")).toBe(1);
    expect(backend.callsTo("/api/control/lease/lease-1", "DELETE")).toHaveLength(1);
    expect(posts("/api/robot/collapse")).toBe(0);
  });

  test("Halt and E-stop stay reachable while the recovery dialog is open", async () => {
    await open();
    fireEvent.click(home()); await advance(30);
    expect(dialog()).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Halt" }));
    fireEvent.keyDown(document.body, { key: "Escape" }); await advance(30);
    expect(posts("/api/robot/halt")).toBe(1);
    expect(posts("/api/robot/estop")).toBe(1);
  });
});

test("without a fault, Home keeps its existing behaviour (no recovery dialog)", async () => {
  backend.statusExtra = { ...backend.statusExtra, fault: null };
  await open();
  fireEvent.click(teleopHome()); await advance(30);
  expect(screen.queryByRole("alertdialog")).toBeNull();
  expect(posts("/api/robot/home/confirm")).toBe(1);
  expect(posts("/api/robot/fault/reset")).toBe(0);
});
