/*
 * SoTeleop status module above the camera feeds: one row that answers "what is
 * the rig doing and is anything wrong", with a details panel for preflight,
 * diagnostics, services and the recent event log.
 *
 * It replaces the readiness check beside Halt on this page (useHostReadiness),
 * so the same checks are not shown twice. Read only: every control stays in
 * the rail and the safety bar.
 */
import { useEffect, useId, useRef, useState } from "react";
import { Activity, AlertTriangle, CheckCircle2, ChevronDown, Circle, Server, Stethoscope, XCircle } from "lucide-react";
import {
  getDiagnostics, getEvents, type ActiveRobotFault, type AuditEvent, type DiagnosticCheck,
  type McapEpisode, type OrchestratorService, type PreflightReport,
} from "../api";
import { usePolling } from "../hooks/usePolling";
import { useNow } from "../hooks/useNow";
import { SafetyStateControls } from "./safety/SafetyBar";
import { useHostReadiness, useReadinessItems } from "./safety/ReadinessStatus";
import { useSafety } from "./safety/SafetyProvider";

/** Services the rig no longer uses; hidden from the status count. */
const RETIRED_SERVICES = new Set(["so101-camera-1.service", "so101-camera-2.service"]);

type Tone = "ok" | "warn" | "error" | "idle";
const TONE: Record<Tone, string> = {
  ok: "border-emerald-500/40 bg-emerald-500/10 text-emerald-300",
  warn: "border-amber-400/50 bg-amber-400/10 text-amber-200",
  error: "border-rose-500/60 bg-rose-500/10 text-rose-200",
  idle: "border-slate-700 bg-slate-900 text-slate-300",
};

export function formatElapsed(ms: number): string {
  const total = Math.max(0, Math.floor(ms / 1000));
  const minutes = Math.floor(total / 60);
  const seconds = String(total % 60).padStart(2, "0");
  return minutes >= 60 ? `${Math.floor(minutes / 60)}:${String(minutes % 60).padStart(2, "0")}:${seconds}` : `${minutes}:${seconds}`;
}

const passing = (status: string) => ["pass", "ok"].includes(status);
const failing = (status: string) => ["fail", "error"].includes(status);

export function serviceSummary(services: OrchestratorService[]) {
  const used = services.filter((service) => !RETIRED_SERVICES.has(service.id));
  const ready = used.filter((service) => service.state === "ready").length;
  const tone: Tone = used.length === 0 ? "idle" : ready === used.length ? "ok"
    : used.some((service) => service.state === "offline" || service.state === "unknown") ? "warn" : "warn";
  return { used, ready, tone };
}

function eventTime(event: AuditEvent): string {
  const raw = event.timestamp ?? event.created_at;
  if (!raw) return "";
  const date = new Date(raw);
  return Number.isNaN(date.getTime()) ? raw : date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

export interface OperateStatusProps {
  /** The open MCAP episode, if any. */
  episode: McapEpisode | null | undefined;
  teleop: boolean;
  homing: boolean;
  recorderReady: boolean;
  services: OrchestratorService[] | undefined;
  preflight: PreflightReport | null | undefined;
  faults: ActiveRobotFault[] | undefined;
  /** Extra live problems from the page, such as a failed encoder read. */
  notes?: string[];
}

export default function OperateStatus({ episode, teleop, homing, recorderReady, services, preflight, faults, notes = [] }: OperateStatusProps) {
  useHostReadiness();
  const items = useReadinessItems();
  const { status, control, statusStale } = useSafety();
  const arm = statusStale || !status ? "No robot connection"
    : [status.estopped ? "E-stop latched" : control?.armed ? "Armed" : "Disarmed",
      `torque ${status.torque_state ?? "unknown"}`].join(" · ");
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const wrapper = useRef<HTMLDivElement>(null);
  const now = useNow(1000);
  const diagnostics = usePolling(getDiagnostics, 5000);
  const events = usePolling(getEvents, 5000, { enabled: open });

  useEffect(() => {
    if (!open) return;
    const close = (event: Event) => { if (!wrapper.current?.contains(event.target as Node)) setOpen(false); };
    const escape = (event: KeyboardEvent) => { if (event.key === "Escape") setOpen(false); };
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", escape);
    return () => { document.removeEventListener("pointerdown", close); document.removeEventListener("keydown", escape); };
  }, [open]);

  const errors = items.filter((item) => item.level === "error").length + (faults?.length ?? 0);
  const warnings = items.length - items.filter((item) => item.level === "error").length + notes.length;
  const issuesLabel = errors || warnings
    ? [errors ? `${errors} error${errors > 1 ? "s" : ""}` : "", warnings ? `${warnings} warning${warnings > 1 ? "s" : ""}` : ""].filter(Boolean).join(" · ")
    : "No issues";

  const recording = Boolean(episode);
  const elapsed = episode?.started_at_ns ? formatElapsed(now - episode.started_at_ns / 1e6) : null;
  const session = recording
    ? { tone: "error" as Tone, text: `Recording · ${episode?.task || "untitled"}${elapsed ? ` · ${elapsed}` : ""}` }
    : homing ? { tone: "warn" as Tone, text: "Homing" }
    : teleop ? { tone: "ok" as Tone, text: "Teleop · not recording" }
    : { tone: "idle" as Tone, text: recorderReady ? "Standby · recorder ready" : "Standby" };

  const preflightText = !preflight ? "Preflight · none" : `Preflight · ${preflight.overall}`;

  const diag = diagnostics.data;
  const diagProblems = (diag?.checks ?? []).filter((check) => !passing(check.status));
  const diagText = !diag ? "Diagnostics · …" : diagProblems.length ? `Diagnostics · ${diagProblems.length} to check` : "Diagnostics · ok";

  const svc = serviceSummary(services ?? []);
  const svcText = services ? `Services · ${svc.ready}/${svc.used.length}` : "Services · …";

  const preflightIssues = (preflight?.checks ?? []).filter((check) => check.status === "fail" || check.status === "warn");

  // One feed for the board: errors first, then warnings, then service notes.
  const feed: Array<{ tone: Tone; text: string }> = [
    ...(faults ?? []).map((fault) => ({ tone: "error" as Tone, text: `Fault · ${fault.title}: ${fault.message}` })),
    ...items.filter((item) => item.level === "error").map((item) => ({ tone: "error" as Tone, text: item.text })),
    ...preflightIssues.filter((check) => check.status === "fail").map((check) => ({ tone: "error" as Tone, text: `Preflight · ${check.title}: ${check.message}` })),
    ...diagProblems.filter((check) => failing(check.status)).map((check) => ({ tone: "error" as Tone, text: `${check.label}: ${check.detail}` })),
    ...items.filter((item) => item.level === "warning").map((item) => ({ tone: "warn" as Tone, text: item.text })),
    ...notes.map((note) => ({ tone: "warn" as Tone, text: note })),
    ...preflightIssues.filter((check) => check.status === "warn").map((check) => ({ tone: "warn" as Tone, text: `Preflight · ${check.title}: ${check.message}` })),
    ...diagProblems.filter((check) => !failing(check.status)).map((check) => ({ tone: "warn" as Tone, text: `${check.label}: ${check.detail}` })),
    ...svc.used.filter((service) => service.state !== "ready").map((service) => ({ tone: "warn" as Tone, text: `${service.label} · ${service.detail}` })),
  ];
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (feed.length < 2) return;
    const timer = window.setInterval(() => setTick((value) => value + 1), 3000);
    return () => window.clearInterval(timer);
  }, [feed.length]);
  const current = feed.length ? feed[tick % feed.length] : null;
  const boardTone: Tone = feed.some((entry) => entry.tone === "error") ? "error" : feed.length ? "warn" : "ok";
  const eventList: AuditEvent[] = Array.isArray(events.data) ? events.data : events.data?.events ?? [];

  return <div ref={wrapper} className="relative" data-testid="operate-status">
    <div role="status" aria-label="Rig status" className="flex flex-wrap items-center gap-1.5 rounded-xl border border-slate-800 bg-slate-900/60 p-1.5">
      <span aria-label="Session" className={`inline-flex h-7 items-center gap-1.5 rounded-md border px-2 text-[11px] font-semibold ${TONE[session.tone]}`}>
        <Circle aria-hidden="true" className={`h-2.5 w-2.5 shrink-0 ${recording ? "motion-safe:animate-pulse fill-rose-400 text-rose-400" : "fill-current"}`} />
        <span className="max-w-[22ch] truncate sm:max-w-[36ch]">{session.text}</span>
        <span className="hidden font-medium opacity-70 lg:inline">· {arm}</span>
      </span>
      <SafetyStateControls chip={false} />
      <button type="button" data-testid="readiness-status" aria-expanded={open} aria-controls={panelId}
        aria-label={`Readiness: ${errors || warnings ? issuesLabel : "Ready"}`}
        onClick={() => setOpen((value) => !value)}
        className={`flex h-7 min-w-0 flex-1 items-center gap-2 rounded-md border px-2 text-left text-[11px] font-semibold focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-slate-300/60 ${TONE[boardTone]}`}>
        {boardTone === "ok" ? <CheckCircle2 aria-hidden="true" className="h-3.5 w-3.5 shrink-0" /> : boardTone === "error" ? <XCircle aria-hidden="true" className="h-3.5 w-3.5 shrink-0" /> : <AlertTriangle aria-hidden="true" className="h-3.5 w-3.5 shrink-0" />}
        <span aria-live="polite" data-testid="status-board-message" key={current?.text ?? "clear"} className="min-w-0 flex-1 truncate motion-safe:animate-[fadein_300ms_ease-out]">
          {current ? current.text : "All systems ready"}
        </span>
        {feed.length > 1 && <span className="shrink-0 tabular-nums opacity-70">{(tick % feed.length) + 1}/{feed.length}</span>}
        <span className="hidden shrink-0 items-center gap-2 border-l border-current/30 pl-2 font-medium opacity-80 md:inline-flex">
          <span title={preflightText} className="inline-flex items-center gap-1"><Activity aria-hidden="true" className="h-3 w-3" />{preflight ? preflight.overall : "—"}</span>
          <span title={diagText} className="inline-flex items-center gap-1"><Stethoscope aria-hidden="true" className="h-3 w-3" />{diag ? (diagProblems.length || "ok") : "…"}</span>
          <span title={svcText} className="inline-flex items-center gap-1"><Server aria-hidden="true" className="h-3 w-3" />{services ? `${svc.ready}/${svc.used.length}` : "…"}</span>
        </span>
        <ChevronDown aria-hidden="true" className={`h-3.5 w-3.5 shrink-0 transition ${open ? "rotate-180" : ""}`} />
      </button>
    </div>

    {open && <div id={panelId} role="region" aria-label="Readiness checks"
      className="absolute inset-x-0 top-full z-40 mt-1 grid max-h-[70vh] gap-3 overflow-y-auto rounded-xl border border-slate-700 bg-slate-950/95 p-3 text-xs text-slate-300 shadow-2xl backdrop-blur md:grid-cols-2">
      <section aria-label="Issues" className="space-y-1.5">
        <h3 className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">Issues</h3>
        {items.length === 0 && !faults?.length && notes.length === 0 ? <p className="text-emerald-300">All checks clear.</p> : <ul className="space-y-1">
          {faults?.map((fault) => <li key={fault.id} className="text-rose-200"><span className="font-semibold">Fault: </span>{fault.title} · {fault.message}{fault.remediation ? ` — ${fault.remediation}` : ""}</li>)}
          {items.map((item) => <li key={item.text} className={item.level === "error" ? "text-rose-200" : "text-amber-100"}>
            <span className="font-semibold">{item.level === "error" ? "Error: " : "Warning: "}</span><span>{item.text}</span>
          </li>)}
          {notes.map((note) => <li key={note} className="text-amber-100"><span className="font-semibold">Warning: </span>{note}</li>)}
        </ul>}
      </section>

      <section aria-label="Preflight" className="space-y-1.5">
        <h3 className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">Preflight</h3>
        {!preflight ? <p>No preflight report yet.</p> : <>
          <p>{preflight.overall} · {new Date(preflight.created_at).toLocaleString()}{preflight.rehearsal ? " · rehearsal" : ""}</p>
          {preflightIssues.length ? <ul className="space-y-1">{preflightIssues.map((check) => <li key={check.key} className={check.status === "fail" ? "text-rose-200" : "text-amber-100"}>{check.title}: {check.message}</li>)}</ul>
            : <p className="text-emerald-300">Every check passed.</p>}
        </>}
      </section>

      <section aria-label="Diagnostics" className="space-y-1.5">
        <h3 className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">Diagnostics</h3>
        {!diag ? <p>{diagnostics.error ? `Unavailable: ${diagnostics.error.message}` : "Loading…"}</p>
          : <ul className="space-y-1">{diag.checks.map((check: DiagnosticCheck) => <li key={check.id} className={failing(check.status) ? "text-rose-200" : passing(check.status) ? "text-slate-300" : "text-amber-100"}>
            <span className="font-semibold">{check.label}: </span>{check.detail}</li>)}</ul>}
      </section>

      <section aria-label="Services" className="space-y-1.5">
        <h3 className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">Services</h3>
        {!services ? <p>Waiting for the service list.</p> : <ul className="space-y-1">{svc.used.map((service) => <li key={service.id}>
          <span className={service.state === "ready" ? "text-emerald-300" : service.state === "degraded" ? "text-amber-200" : "text-slate-400"}>● </span>
          <span className="font-semibold">{service.label}</span> · {service.detail}
          {service.journal.length > 0 && <pre className="mt-0.5 whitespace-pre-wrap break-words font-mono text-[10px] text-slate-400">{service.journal.slice(-2).join("\n")}</pre>}
        </li>)}</ul>}
      </section>

      <section aria-label="Recent events" className="space-y-1.5 md:col-span-2">
        <h3 className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">Recent events</h3>
        {eventList.length === 0 ? <p>{events.error ? `Unavailable: ${events.error.message}` : "No events yet."}</p>
          : <ul className="space-y-0.5 font-mono text-[10px]">{eventList.slice(0, 10).map((event, index) => <li key={String(event.id ?? index)}
            className={event.level === "error" ? "text-rose-200" : event.level === "warning" || event.level === "warn" ? "text-amber-100" : "text-slate-300"}>
            {eventTime(event)} {event.source ? `[${event.source}] ` : ""}{event.message ?? event.type ?? ""}</li>)}</ul>}
      </section>
    </div>}
  </div>;
}
