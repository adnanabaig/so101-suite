import { useState, type ReactNode } from "react";
import Button from "../Button";
import { Dialog } from "../ui/Dialog";
import { clearFaultAndConfirmHome, poweredRehome } from "../../lib/homeRecovery";

type Step =
  | { kind: "closed" }
  | { kind: "confirm_clear"; fault: string }
  | { kind: "working"; text: string }
  | { kind: "not_at_rest"; offsets: Record<string, number> }
  | { kind: "error"; message: string };

/**
 * "Clear fault and Home again" for both Home buttons (lib/homeRecovery.ts).
 * ``start(fault)`` opens the first confirm; render ``dialog`` once. The dialog
 * never closes on Escape, so Escape still reaches E-stop, and Halt and E-stop
 * stay clickable above it.
 */
export function useHomeRecovery(onSettled: () => void): { start: (fault: string) => void; dialog: ReactNode } {
  const [step, setStep] = useState<Step>({ kind: "closed" });
  const close = () => { setStep({ kind: "closed" }); onSettled(); };

  const clearAndCheck = async () => {
    setStep({ kind: "working", text: "Clearing the fault and reading the encoders…" });
    const result = await clearFaultAndConfirmHome();
    if (result.kind === "home_ready") { close(); return; }
    setStep(result.kind === "not_at_rest"
      ? { kind: "not_at_rest", offsets: result.offsets }
      : { kind: "error", message: result.message });
    onSettled();
  };
  const powerAndLower = async () => {
    setStep({ kind: "working", text: "Powering the motors and starting Home…" });
    const result = await poweredRehome();
    if (result.ok) close();
    else { setStep({ kind: "error", message: result.message }); onSettled(); }
  };

  let dialog: ReactNode = null;
  if (step.kind === "confirm_clear") {
    dialog = <Dialog open role="alertdialog" tone="warn" title="Clear fault and Home again?"
      description="The last Home stopped with the motors off and a fault latched."
      actions={<>
        <Button variant="secondary" onClick={close}>Cancel</Button>
        <Button onClick={() => void clearAndCheck()}>Clear fault and check rest</Button>
      </>}>
      <p className="break-words text-xs text-slate-300" data-testid="home-recovery-fault">{step.fault}</p>
      <p className="text-sm text-slate-300">This clears the fault, then reads the encoders once. Nothing moves in this step.</p>
    </Dialog>;
  } else if (step.kind === "working") {
    dialog = <Dialog open title="Home recovery" description="Halt and E-stop stay available.">
      <p role="status" className="text-sm text-cyan-200">{step.text}</p>
    </Dialog>;
  } else if (step.kind === "not_at_rest") {
    const joints = Object.entries(step.offsets).sort(([a], [b]) => a.localeCompare(b));
    dialog = <Dialog open role="alertdialog" tone="danger" title="The arm is not at rest"
      description="The fault is cleared and the motors are still off."
      actions={<>
        <Button variant="secondary" onClick={close}>Leave the motors off</Button>
        <Button variant="danger" onClick={() => void powerAndLower()}>Power and lower to rest</Button>
      </>}>
      {joints.length > 0 && <ul aria-label="Joints away from rest" className="space-y-0.5 text-sm tabular-nums text-slate-200">
        {joints.map(([joint, degrees]) => <li key={joint}>{joint.replace(/_/g, " ")}: {degrees}° from rest</li>)}
      </ul>}
      <p className="text-sm font-semibold text-amber-100">Power the motors and lower the arm to rest at 15 °/s. Keep clear.</p>
      <p className="text-xs text-slate-400">Or support the arm, place it at rest by hand, and press Home again. Halt and E-stop stay available.</p>
    </Dialog>;
  } else if (step.kind === "error") {
    dialog = <Dialog open role="alertdialog" tone="danger" title="Home recovery stopped"
      actions={<Button variant="secondary" onClick={close}>Close</Button>}>
      <p role="alert" className="text-sm text-rose-200 break-words">{step.message}</p>
    </Dialog>;
  }
  return { start: (fault) => setStep({ kind: "confirm_clear", fault }), dialog };
}
