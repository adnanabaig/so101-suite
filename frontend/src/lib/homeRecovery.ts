/*
 * Home after a fault: "Clear fault and Home again".
 *
 * A Home (Collapse) that cannot finish falls back to torque off with a latched
 * fault. Pressing Home then reaches POST /api/robot/home/confirm, which refuses
 * while the fault is latched, so the operator was stuck. Both Home buttons
 * (SoTeleop and the SafetyBar) share this flow:
 *
 * 1. The operator confirms. Reset the fault. A 409 here (torque-off still
 *    unconfirmed, or a loop or stop still active) stops the flow.
 * 2. Confirm Home from one read-only encoder read. At rest: done.
 * 3. Not at rest: report the joints, and only after a second, explicit
 *    confirm power the motors (arm holds the measured pose), release the lease
 *    (a Halt that keeps holding) and Home (lower at 15 deg/s, then torque off).
 *
 * Nothing here retries. A failed step returns an error and leaves Halt and
 * E-stop as the way out.
 */
import {
  ApiError,
  armControl,
  collapseRobot,
  confirmHome,
  createControlLease,
  releaseControlLease,
  resetFault,
  type RobotStatus,
} from "../api";
import { errorMessage } from "./errors";

export const HOME_RECOVERY_LEASE_SOURCE = "home recovery";
export const REHOME_REASON = "re-home after fault";

/** The robot state in which Home offers "Clear fault and Home again". */
export function needsHomeRecovery(status: RobotStatus | null | undefined, statusStale = false): boolean {
  return Boolean(
    status && !statusStale && status.mode === "idle" && status.torque_state === "off"
      && !status.estopped && status.fault && (status.stop_state ?? "none") === "none",
  );
}

export type ClearAndConfirmResult =
  | { kind: "home_ready" }
  /** The fault is cleared, but the arm is away from rest; ``offsets`` in degrees. */
  | { kind: "not_at_rest"; message: string; offsets: Record<string, number> }
  | { kind: "error"; step: "reset" | "confirm"; message: string };

/** ``"The arm is not at rest (elbow_flex 23°, shoulder_lift 4° away)..."`` -> offsets. */
export function parseRestOffsets(message: string): Record<string, number> | null {
  if (!/not at rest/i.test(message)) return null;
  const inside = /\(([^)]*)\)/.exec(message)?.[1] ?? "";
  const offsets: Record<string, number> = {};
  for (const match of inside.matchAll(/([a-z_]+)\s+(-?\d+(?:\.\d+)?)°/g)) {
    offsets[match[1]] = Number(match[2]);
  }
  return offsets;
}

/** Steps 1 and 2: reset the fault, then confirm Home from the encoders. */
export async function clearFaultAndConfirmHome(): Promise<ClearAndConfirmResult> {
  try {
    await resetFault();
  } catch (caught) {
    return { kind: "error", step: "reset", message: `Fault not cleared: ${errorMessage(caught)}` };
  }
  try {
    await confirmHome();
    return { kind: "home_ready" };
  } catch (caught) {
    const message = errorMessage(caught);
    const offsets = caught instanceof ApiError && caught.status === 409 ? parseRestOffsets(message) : null;
    if (offsets) return { kind: "not_at_rest", message, offsets };
    return { kind: "error", step: "confirm", message: `Fault cleared, but Home not confirmed: ${message}` };
  }
}

export type PoweredRehomeResult =
  | { ok: true }
  | { ok: false; step: "lease" | "arm" | "release" | "home"; message: string };

/**
 * Step 3, only after the operator's second confirm. Each failure says what
 * state the arm is left in; none of them retries.
 */
export async function poweredRehome(): Promise<PoweredRehomeResult> {
  let leaseId: string;
  try {
    leaseId = (await createControlLease(HOME_RECOVERY_LEASE_SOURCE)).id;
  } catch (caught) {
    return { ok: false, step: "lease", message: `Could not take control: ${errorMessage(caught)}. The motors stay off.` };
  }
  try {
    await armControl(leaseId);
  } catch (caught) {
    // Give the lease back so it does not lapse into a trip; releasing is a
    // Halt, which holds an energized arm and does nothing to one that is off.
    try { await releaseControlLease(leaseId); } catch { /* it expires on its own */ }
    return {
      ok: false,
      step: "arm",
      message: `Could not power the motors: ${errorMessage(caught)}. Check the robot state; use Halt or E-stop if the arm is energized.`,
    };
  }
  try {
    await releaseControlLease(leaseId);
  } catch (caught) {
    return {
      ok: false,
      step: "release",
      message: `The motors are on and holding, but control was not handed back: ${errorMessage(caught)}. Press Halt, or E-stop.`,
    };
  }
  try {
    await collapseRobot(REHOME_REASON);
  } catch (caught) {
    return {
      ok: false,
      step: "home",
      message: `The motors are on and holding (Halt), but Home did not start: ${errorMessage(caught)}. Press Home again, or E-stop.`,
    };
  }
  return { ok: true };
}
