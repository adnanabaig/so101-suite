/*
 * The readiness check beside Halt: always visible, a green check when nothing
 * blocks motion, otherwise the count of errors and warnings with a list.
 *
 * Global state (robot connection, E-stop, latched fault) comes from the
 * safety context. A page adds its own checks (SoTeleop: preflight, recorder,
 * pending review, Home) with useReportReadiness while it is mounted.
 */
import { useEffect, useId, useRef, useState, useSyncExternalStore } from "react";
import { AlertTriangle, CheckCircle2, XCircle } from "lucide-react";
import { useSafety } from "./SafetyProvider";

export type ReadinessLevel = "error" | "warning";
export interface ReadinessItem { level: ReadinessLevel; text: string }

const reports = new Map<string, ReadinessItem[]>();
const listeners = new Set<() => void>();
let snapshot: ReadinessItem[] = [];

function publish() {
  snapshot = Array.from(reports.values()).flat();
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

/** Report a page's checks while it is mounted; an empty list reports "clear". */
export function useReportReadiness(source: string, items: ReadinessItem[]) {
  const key = JSON.stringify(items);
  useEffect(() => {
    reports.set(source, JSON.parse(key) as ReadinessItem[]);
    publish();
  }, [source, key]);
  useEffect(() => () => { reports.delete(source); publish(); }, [source]);
}

// Pages that show the checks themselves (SoTeleop's status module) host them;
// the indicator beside Halt then steps aside so nothing shows twice.
let hosts = 0;
let hostSnapshot = false;

/** Mark that this page shows the readiness checks itself while mounted. */
export function useHostReadiness() {
  useEffect(() => {
    hosts += 1; hostSnapshot = true; listeners.forEach((listener) => listener());
    return () => { hosts -= 1; hostSnapshot = hosts > 0; listeners.forEach((listener) => listener()); };
  }, []);
}

export function useReadinessHosted(): boolean {
  return useSyncExternalStore(subscribe, () => hostSnapshot, () => hostSnapshot);
}

export function useReadinessItems(): ReadinessItem[] {
  const { view, status, statusStale } = useSafety();
  const page = useSyncExternalStore(subscribe, () => snapshot, () => snapshot);
  const global: ReadinessItem[] = [
    ...(!view.known || statusStale ? [{ level: "warning" as const, text: "Waiting for the robot connection." }] : []),
    ...(status?.estopped ? [{ level: "error" as const, text: "E-stop is latched." }] : []),
    ...(status?.fault ? [{ level: "error" as const, text: `Fault: ${status.fault}` }] : []),
  ];
  const unique = new Map<string, ReadinessItem>();
  for (const item of [...global, ...page]) if (!unique.has(item.text)) unique.set(item.text, item);
  // Errors first; order within a level is kept.
  return [...unique.values()].sort((a, b) => Number(b.level === "error") - Number(a.level === "error"));
}

export function ReadinessIndicator() {
  return useReadinessHosted() ? null : <ReadinessButton />;
}

function ReadinessButton() {
  const items = useReadinessItems();
  const [open, setOpen] = useState(false);
  const listId = useId();
  const wrapper = useRef<HTMLDivElement>(null);
  const errors = items.filter((item) => item.level === "error").length;
  const warnings = items.length - errors;

  useEffect(() => {
    if (!open) return;
    const close = (event: Event) => {
      if (!wrapper.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", close);
    return () => document.removeEventListener("pointerdown", close);
  }, [open]);

  const tone = errors ? "border-rose-500/60 bg-rose-500/10 text-rose-200"
    : warnings ? "border-amber-400/60 bg-amber-400/10 text-amber-200"
    : "border-emerald-500/50 bg-emerald-500/10 text-emerald-300";
  const label = errors || warnings
    ? [errors ? `${errors} error${errors > 1 ? "s" : ""}` : "", warnings ? `${warnings} warning${warnings > 1 ? "s" : ""}` : ""]
      .filter(Boolean).join(", ")
    : "Ready";
  const Icon = errors ? XCircle : warnings ? AlertTriangle : CheckCircle2;

  return (
    <div ref={wrapper} className="relative">
      <button type="button" data-testid="readiness-status" aria-expanded={open} aria-controls={listId}
        aria-label={`Readiness: ${label}`}
        title={items.length ? items.map((item) => item.text).join("\n") : "All checks clear"}
        onClick={() => setOpen((value) => !value)}
        className={`inline-flex h-10 items-center gap-1.5 rounded-lg border px-2.5 text-xs font-semibold focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-slate-300/60 ${tone}`}>
        <Icon aria-hidden="true" className="h-4 w-4 shrink-0" />
        <span className="hidden sm:inline">{label}</span>
        {(errors || warnings) ? <span aria-hidden="true" className="sm:hidden">{items.length}</span> : null}
      </button>
      {open && (
        <div id={listId} role="region" aria-label="Readiness checks"
          className="absolute right-0 z-50 mt-2 w-72 rounded-xl border border-slate-700 bg-slate-950 p-3 text-xs text-slate-300 shadow-xl">
          {items.length === 0 ? <p className="text-emerald-300">All checks clear.</p> : (
            <ul className="space-y-1.5">
              {items.map((item) => (
                <li key={item.text} className={item.level === "error" ? "text-rose-200" : "text-amber-100"}>
                  <span className="font-semibold">{item.level === "error" ? "Error: " : "Warning: "}</span><span>{item.text}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
