import { useState } from "react";
import { runHardwarePreflight, type PreflightReport } from "../api";
import { errorMessage } from "../lib/errors";
import Button from "./Button";
import { useSafety } from "./safety/SafetyProvider";

export default function HardwarePreflight({ onReport }: { onReport: (report: PreflightReport) => void }) {
  const { status, statusStale, control, view } = useSafety();
  const real = status?.backend === "real" && !status.mock;
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const ready = real && !statusStale && view.known && !view.tripped
    && status.mode === "idle" && status.torque_state === "off" && view.stopState === "none"
    && view.safetyState === "disarmed" && control?.safety_state === "disarmed"
    && !control.armed && !control.lease;

  const run = async () => {
    if (!ready || running) return;
    setRunning(true);
    setError(null);
    try {
      onReport(await runHardwarePreflight());
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setRunning(false);
    }
  };

  if (!real) return null;

  return <div className="space-y-2">
    <Button size="sm" variant="secondary" onClick={() => void run()} disabled={!ready || running}>
      {running ? "Running preflight…" : "Run preflight"}
    </Button>
    {!ready && <p className="text-xs text-amber-200">Preflight requires idle, disarmed arms with torque off and manual control released.</p>}
    {error && <p role="alert" className="text-xs text-rose-300">{error}</p>}
  </div>;
}
