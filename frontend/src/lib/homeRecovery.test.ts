import { beforeEach, describe, expect, test, vi } from "vitest";
import * as api from "../api";
import {
  clearFaultAndConfirmHome,
  HOME_RECOVERY_LEASE_SOURCE,
  needsHomeRecovery,
  parseRestOffsets,
  poweredRehome,
  REHOME_REASON,
} from "./homeRecovery";

vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api")>();
  return {
    ...actual,
    resetFault: vi.fn(),
    confirmHome: vi.fn(),
    createControlLease: vi.fn(),
    armControl: vi.fn(),
    releaseControlLease: vi.fn(),
    collapseRobot: vi.fn(),
  };
});

const mocked = vi.mocked(api);
const NOT_AT_REST =
  "The arm is not at rest (elbow_flex 23°, shoulder_lift 4° away). With the motors off, support the arm and place it in the rest pose by hand, then press Home again.";
const FAULTED = {
  mode: "idle",
  torque_state: "off",
  stop_state: "none",
  estopped: false,
  fault: "Collapse fell back to torque-off (timeout): not at the rest pose within 11.0 s (3.7 deg to go)",
} as api.RobotStatus;

beforeEach(() => {
  vi.resetAllMocks();
  mocked.resetFault.mockResolvedValue({ ok: true, detail: "runtime fault cleared" });
  mocked.confirmHome.mockResolvedValue({ home_ready: true, rest_source: "recorded", deviation_deg: {} });
  mocked.createControlLease.mockResolvedValue({ id: "lease-1", source: HOME_RECOVERY_LEASE_SOURCE, server_time: "" });
  mocked.armControl.mockResolvedValue({} as never);
  mocked.releaseControlLease.mockResolvedValue({ ok: true, detail: "" });
  mocked.collapseRobot.mockResolvedValue({ ok: true, detail: "collapsing" });
});

describe("needsHomeRecovery", () => {
  test("only idle, motors off, no E-stop, no stop running, with a fault latched", () => {
    expect(needsHomeRecovery(FAULTED)).toBe(true);
    expect(needsHomeRecovery({ ...FAULTED, stop_state: undefined })).toBe(true);
    expect(needsHomeRecovery({ ...FAULTED, fault: null })).toBe(false);
    expect(needsHomeRecovery({ ...FAULTED, estopped: true })).toBe(false);
    expect(needsHomeRecovery({ ...FAULTED, torque_state: "on" })).toBe(false);
    expect(needsHomeRecovery({ ...FAULTED, torque_state: "unknown" })).toBe(false);
    expect(needsHomeRecovery({ ...FAULTED, mode: "teleop" })).toBe(false);
    expect(needsHomeRecovery({ ...FAULTED, stop_state: "collapsing" })).toBe(false);
    expect(needsHomeRecovery(FAULTED, true)).toBe(false);
    expect(needsHomeRecovery(null)).toBe(false);
  });
});

describe("parseRestOffsets", () => {
  test("reads each joint's degrees from the server's not-at-rest refusal", () => {
    expect(parseRestOffsets(NOT_AT_REST)).toEqual({ elbow_flex: 23, shoulder_lift: 4 });
    expect(parseRestOffsets("Clear the E-stop or fault before Home.")).toBeNull();
  });
});

describe("clearFaultAndConfirmHome", () => {
  test("at rest: resets the fault, confirms Home, and never powers anything", async () => {
    expect(await clearFaultAndConfirmHome()).toEqual({ kind: "home_ready" });
    expect(mocked.resetFault).toHaveBeenCalledTimes(1);
    expect(mocked.confirmHome).toHaveBeenCalledTimes(1);
    expect(mocked.resetFault.mock.invocationCallOrder[0]).toBeLessThan(mocked.confirmHome.mock.invocationCallOrder[0]);
    expect(mocked.createControlLease).not.toHaveBeenCalled();
    expect(mocked.armControl).not.toHaveBeenCalled();
    expect(mocked.collapseRobot).not.toHaveBeenCalled();
  });

  test("a 409 on the fault reset stops the flow with the server's message", async () => {
    mocked.resetFault.mockRejectedValue(
      new api.ApiError(409, "torque-off is still unconfirmed; send power_cut_acknowledged after cutting power", ""),
    );
    const result = await clearFaultAndConfirmHome();
    expect(result).toEqual({
      kind: "error",
      step: "reset",
      message: "Fault not cleared: torque-off is still unconfirmed; send power_cut_acknowledged after cutting power",
    });
    expect(mocked.confirmHome).not.toHaveBeenCalled();
    expect(mocked.armControl).not.toHaveBeenCalled();
  });

  test("not at rest: reports the joints and does not power the arm", async () => {
    mocked.confirmHome.mockRejectedValue(new api.ApiError(409, NOT_AT_REST, ""));
    const result = await clearFaultAndConfirmHome();
    expect(result).toEqual({ kind: "not_at_rest", message: NOT_AT_REST, offsets: { elbow_flex: 23, shoulder_lift: 4 } });
    expect(mocked.createControlLease).not.toHaveBeenCalled();
    expect(mocked.armControl).not.toHaveBeenCalled();
    expect(mocked.collapseRobot).not.toHaveBeenCalled();
  });

  test("any other confirm failure is an error, not an offer to power the arm", async () => {
    mocked.confirmHome.mockRejectedValue(new api.ApiError(503, "the follower bus is busy", ""));
    const result = await clearFaultAndConfirmHome();
    expect(result).toMatchObject({ kind: "error", step: "confirm" });
  });
});

describe("poweredRehome", () => {
  test("lease, arm (hold), release (Halt), then Home, in that order", async () => {
    expect(await poweredRehome()).toEqual({ ok: true });
    expect(mocked.createControlLease).toHaveBeenCalledWith(HOME_RECOVERY_LEASE_SOURCE);
    expect(mocked.armControl).toHaveBeenCalledWith("lease-1");
    expect(mocked.releaseControlLease).toHaveBeenCalledWith("lease-1");
    expect(mocked.collapseRobot).toHaveBeenCalledWith(REHOME_REASON);
    const order = [mocked.createControlLease, mocked.armControl, mocked.releaseControlLease, mocked.collapseRobot]
      .map((fn) => fn.mock.invocationCallOrder[0]);
    expect(order).toEqual([...order].sort((a, b) => a - b));
  });

  test("a failed arm gives the lease back and stops: no Home, no retry", async () => {
    mocked.armControl.mockRejectedValue(new api.ApiError(409, "robot is busy (teleop)", ""));
    const result = await poweredRehome();
    expect(result).toMatchObject({ ok: false, step: "arm" });
    expect(mocked.armControl).toHaveBeenCalledTimes(1);
    expect(mocked.releaseControlLease).toHaveBeenCalledTimes(1);
    expect(mocked.collapseRobot).not.toHaveBeenCalled();
  });

  test("a failed Home leaves the arm holding and says so; no retry", async () => {
    mocked.collapseRobot.mockRejectedValue(new api.ApiError(503, "the collapse fell back to torque-off", ""));
    const result = await poweredRehome();
    expect(result).toMatchObject({ ok: false, step: "home" });
    expect(result.ok === false && result.message).toMatch(/holding \(Halt\)/);
    expect(mocked.collapseRobot).toHaveBeenCalledTimes(1);
  });

  test("no lease: nothing is powered", async () => {
    mocked.createControlLease.mockRejectedValue(new api.ApiError(409, "another client holds control", ""));
    expect(await poweredRehome()).toMatchObject({ ok: false, step: "lease" });
    expect(mocked.armControl).not.toHaveBeenCalled();
  });
});
