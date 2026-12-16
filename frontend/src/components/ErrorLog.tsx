import { useEffect, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { CircleAlert, X } from "lucide-react";
import { getOrchestratorStatus, type ActiveRobotFault } from "../api";
import { usePolling } from "../hooks/usePolling";
import { useSafety } from "./safety/SafetyProvider";

export default function ErrorLog() {
  const { status, statusStale, view } = useSafety();
  const real = status?.backend === "real" && !status.mock;
  const orchestrator = usePolling(getOrchestratorStatus, 2000, { enabled: real });
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const trigger = useRef<HTMLButtonElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);

  const report = real && !orchestrator.error && !orchestrator.stale ? orchestrator.data : null;
  const faults = [...(report?.faults ?? [])];
  const addFault = (fault: ActiveRobotFault) => {
    if (!faults.some((entry) => entry.code === fault.code)) faults.unshift(fault);
  };
  if (view.torqueUnconfirmed) addFault({
    id: "torque", code: "torque_off_unconfirmed", title: "Motor torque",
    message: "Torque off could not be confirmed.", critical: true, recovery: "non_recoverable",
    remediation: "Use the physical power cutoff and follow supervised fault recovery.",
  });
  if (view.tripped && status?.estopped && !view.torqueUnconfirmed) addFault({
    id: "estop", code: "software_estop_latched", title: "E-stop",
    message: "Software E-stop is latched.", critical: true, recovery: "recoverable",
    remediation: "Resolve the cause and use the existing E-stop reset.",
  });
  if (status?.fault && !statusStale && !view.torqueUnconfirmed && !status.estopped) addFault({
    id: "fault", code: "runtime_fault", title: "Robot fault", message: status.fault,
    critical: true, recovery: "recoverable",
    remediation: "Resolve the cause and use the existing supervised fault reset.",
  });
  if (real && (orchestrator.error || orchestrator.stale || statusStale)) addFault({
    id: "orchestrator", code: "orchestrator_unavailable", title: "Robot status unavailable",
    message: "The dashboard cannot verify current faults.", critical: true,
    recovery: "recoverable", remediation: "Check the dashboard connection and the motor service.",
  });

  const hasFaults = faults.length > 0;
  const panelOpen = open && hasFaults;
  useEffect(() => {
    if (panelOpen) closeButton.current?.focus();
  }, [panelOpen]);
  const close = () => {
    setOpen(false);
    trigger.current?.focus();
  };

  if (!hasFaults) {
    if (open) setOpen(false);
    return null;
  }
  const first = faults.find((fault) => fault.critical) ?? faults[0];
  return <>
    <button ref={trigger} type="button" aria-label={`Errors, ${faults.length} active`}
      aria-expanded={panelOpen} aria-controls={panelOpen ? panelId : undefined}
      onClick={() => panelOpen ? close() : setOpen(true)}
      className={`flex min-w-0 max-w-[min(42vw,22rem)] items-center gap-2 rounded-xl border px-2.5 py-1.5 text-left shadow-lg backdrop-blur focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-cyan-300 ${first.critical ? "border-rose-400/50 bg-rose-950/90 text-rose-100" : "border-amber-400/50 bg-amber-950/90 text-amber-100"}`}>
      <CircleAlert aria-hidden="true" className="h-4 w-4 shrink-0" />
      <span className="min-w-0">
        <span className="block text-[11px] font-bold" aria-live="polite">{faults.length} active {faults.length === 1 ? "error" : "errors"}</span>
        <span className="hidden truncate text-xs sm:block">{first.title}</span>
      </span>
    </button>
    {panelOpen && createPortal(
      <div className="fixed inset-x-0 bottom-0 top-16 z-[45]" onKeyDown={(event) => {
        if (event.key === "Escape") close();
      }}>
        <button type="button" tabIndex={-1} aria-hidden="true" onClick={close} className="absolute inset-0 bg-black/40" />
        <section id={panelId} aria-label="Error log" className="absolute inset-y-0 right-0 flex w-full flex-col border-l border-slate-700 bg-slate-950 text-sm shadow-2xl sm:max-w-xl">
          <header className="flex shrink-0 items-center justify-between gap-3 border-b border-slate-800 px-5 py-3">
            <h2 className="text-base font-semibold text-slate-100">Error log</h2>
            <button ref={closeButton} type="button" onClick={close} aria-label="Close error log"
              className="rounded-lg p-2 text-slate-300 hover:bg-slate-800 focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-cyan-300">
              <X aria-hidden="true" className="h-5 w-5" />
            </button>
          </header>
          <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain p-4 [overflow-wrap:anywhere] sm:p-5">
            <ul className="space-y-3">
              {faults.map((fault) => <li key={fault.id} className="space-y-1 rounded-lg border border-slate-800 p-3">
                <p className="font-semibold text-slate-100">{fault.title}</p>
                <p className="text-xs text-slate-300">{fault.critical ? "Blocks teleop" : "Warning"} · {fault.recovery === "recoverable" ? "Recoverable" : "Manual recovery required"}</p>
                <code className="text-xs text-rose-200">{fault.code}</code>
                <p className="text-slate-200">{fault.message}</p>
                {fault.remediation && <p className="text-slate-400">{fault.remediation}</p>}
                {report?.services.find((service) => service.id === fault.id)?.journal.length ? <details className="pt-1 text-xs text-slate-400">
                  <summary className="cursor-pointer">Service journal</summary>
                  <pre className="mt-2 whitespace-pre-wrap">{report.services.find((service) => service.id === fault.id)?.journal.join("\n")}</pre>
                </details> : null}
              </li>)}
            </ul>
          </div>
        </section>
      </div>,
      document.body,
    )}
  </>;
}
