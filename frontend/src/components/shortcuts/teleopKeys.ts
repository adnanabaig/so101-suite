/**
 * SoTeleop episode keys. These are not safety keys: Escape (E-stop) and H
 * (Halt) stay with SafetyProvider's capture-phase listener and are never
 * bound here.
 */
export const TELEOP_KEYS = {
  start: "z",
  stop: "x",
  accept: "c",
  decline: "v",
  unsure: "b",
} as const;

/** The reason a "not sure" take is declined with, so it never enters training. */
export const UNSURE_REASON = "operator unsure";
