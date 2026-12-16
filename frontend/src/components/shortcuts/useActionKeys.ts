import { useEffect, useRef, type RefObject } from "react";
import { isEditableTarget } from "../../lib/keyboard";
import { GO_SEQUENCE_MS } from "./ShortcutsProvider";

export { TELEOP_KEYS, UNSURE_REASON } from "./teleopKeys";

function modalOpen(): boolean {
  return document.querySelector('[aria-modal="true"]') !== null;
}

/** Press a button the way a click would, only if it is enabled right now. */
export function pressIfEnabled(ref: RefObject<HTMLButtonElement | null>): boolean {
  const button = ref.current;
  if (!button || !button.isConnected || button.disabled || button.matches(":disabled")) return false;
  button.click();
  return true;
}

/**
 * Single-letter action keys for the mounted page. Guards mirror
 * ShortcutsProvider: no repeats, no modifiers, nothing while typing or
 * composing, nothing while any modal dialog is open, and the letter after a
 * "G" belongs to page navigation (G then C opens Calibration, not Accept).
 */
export function useActionKeys(bindings: Record<string, () => void>, enabled = true) {
  const bindingsRef = useRef(bindings);
  useEffect(() => {
    bindingsRef.current = bindings;
  });
  useEffect(() => {
    if (!enabled) return;
    let goUntil = 0;
    const onKeyDown = (event: KeyboardEvent) => {
      if (
        event.defaultPrevented ||
        event.isComposing ||
        event.ctrlKey ||
        event.metaKey ||
        event.altKey ||
        event.shiftKey ||
        isEditableTarget(event.target)
      ) {
        goUntil = 0;
        return;
      }
      if (event.repeat) return;
      const key = event.key.length === 1 ? event.key.toLowerCase() : event.key;
      if (goUntil > performance.now()) {
        goUntil = 0;
        return;
      }
      goUntil = 0;
      if (key === "g") {
        goUntil = performance.now() + GO_SEQUENCE_MS;
        return;
      }
      if (modalOpen()) return;
      const action = bindingsRef.current[key];
      if (!action) return;
      event.preventDefault();
      action();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [enabled]);
}
