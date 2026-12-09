import { useId, useState } from "react";
import { ListChecks } from "lucide-react";
import { ApiError, getEvents, getLatestPreflight, getMcapStatus, getOrchestratorStatus } from "../api";
import { usePolling } from "../hooks/usePolling";
import { cameraLabel, TASK_CAMERA_NAMES } from "../lib/cameraRoles";
import HardwarePreflight from "./HardwarePreflight";
import { useSafety } from "./safety/SafetyProvider";

interface Issue {
  id: string;
  code: string;
  title: string;
  message: string;
  time?: string;
  next?: string;
}

const PREFLIGHT_CODES: Record<string, string> = {
  serial_ports: "serial_port_unavailable",
  motors: "motor_bus_check_failed",
  supply_voltage: "motor_voltage_check_failed",
  temperature: "motor_temperature_check_failed",
  firmware: "actuator_firmware_check_failed",
  calibration: "motor_calibration_check_failed",
};

function displayTime(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

export default function ErrorLog() {
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const { status, statusStale, view, alerts } = useSafety();
  const real = status?.backend === "real" && !status.mock;
  const orchestrator = usePolling(getOrchestratorStatus, 5000, { enabled: real });
  const fallback = real && Boolean(orchestrator.error);
  const preflight = usePolling(getLatestPreflight, 5000, { enabled: fallback });
  const capture = usePolling(getMcapStatus, 5000, { enabled: fallback });
  const audit = usePolling(getEvents, 5000, { enabled: open });
  const live: Issue[] = [];
  const saved: Issue[] = [];
  const services = real && !orchestrator.error ? orchestrator.data?.services ?? [] : [];
  const report = real ? orchestrator.data?.preflight ?? preflight.data : null;
  const serviceIssues = services.filter((service) => service.state !== "ready");

  if (view.tripped) live.push({ id: "estop", code: "software_estop_latched", title: "E-stop", message: "Software E-stop is latched." });
  if (view.torqueUnconfirmed) live.push({ id: "torque", code: "torque_off_unconfirmed", title: "Motor torque", message: "Torque off could not be confirmed. Use the physical power cutoff." });
  if (status?.fault && !statusStale) live.push({ id: "fault", code: "runtime_fault", title: "Robot fault", message: status.fault });
  for (const alert of alerts) {
    live.push({ id: `alert:${alert.id}`, code: "safety_action_alert", title: alert.title, message: alert.message });
  }
  if (fallback && capture.data && !capture.error) {
    for (const name of TASK_CAMERA_NAMES) {
      const camera = capture.data.cameras[name];
      if (!camera || camera.live) continue;
      const code = camera.error?.includes("Frame didn't arrive") ? "camera_stall" : "camera_feed_unavailable";
      live.push({ id: name, code, title: cameraLabel(name), message: camera.error || "No fresh camera frames." });
    }
    const { recorder } = capture.data;
    if (recorder.error || recorder.service_ready === false) live.push({
      id: "recorder", code: "mcap_recorder_unavailable", title: "MCAP recorder",
      message: recorder.error || "The recorder service is unavailable.",
    });
  }
  if (report) {
    for (const check of report.checks) {
      if (check.status === "pass" || (check.status === "skip" && !check.blocking)) continue;
      saved.push({
        id: check.key, code: PREFLIGHT_CODES[check.id] ?? "startup_self_test_failed",
        title: check.title, message: check.message, next: check.remediation,
      });
    }
  }
  const events = Array.isArray(audit.data) ? audit.data : audit.data?.events ?? [];
  const history = events.filter((event) => ["error", "critical", "fatal"].includes(event.level?.toLowerCase() ?? ""))
    .slice(0, 10).map((event, index): Issue => ({
      id: `event:${event.id ?? index}`,
      code: event.type?.startsWith("runtime.fault") ? "runtime_fault" : "robot_audit_error",
      title: event.type ?? "Robot event",
      message: event.message ?? (typeof event.detail === "string" ? event.detail : "Error details unavailable."),
      time: event.timestamp ?? event.created_at,
    }));
  const count = live.length + saved.length + serviceIssues.length;
  const reportError = preflight.error instanceof ApiError && preflight.error.status === 404 ? null : preflight.error;

  return (
    <>
      <button type="button" aria-label="Error log" aria-expanded={open} aria-controls={open ? panelId : undefined}
        title={count ? `Error log · ${count} items to review` : "Error log"} onClick={() => setOpen((value) => !value)}
        className={`inline-flex h-11 shrink-0 items-center justify-center gap-1.5 rounded-xl border px-2 text-xs font-semibold focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-cyan-300 sm:px-3 ${count ? "border-rose-400/50 bg-rose-950/70 text-rose-100" : "border-slate-700 bg-slate-900 text-slate-200"}`}>
        <ListChecks aria-hidden="true" className="h-4 w-4" />
        <span className="hidden sm:inline">Errors</span>
        {count > 0 && <span className="tabular-nums" aria-hidden="true">{count}</span>}
      </button>
      {open && (
        <section id={panelId} aria-label="Error log" className="absolute right-0 top-full mt-2 max-h-[min(70dvh,36rem)] w-[min(28rem,calc(100vw-1.5rem))] overflow-auto rounded-xl border border-slate-700 bg-slate-950 p-4 text-sm shadow-2xl">
          <h2 className="font-semibold text-slate-100">Error log</h2>
          {statusStale && <p className="mt-2 text-amber-200">Robot status is unavailable or stale.</p>}
          {orchestrator.error && real && <p className="mt-2 text-amber-200">Orchestrator status unavailable. {orchestrator.error.message}</p>}
          {capture.error && fallback && <p className="mt-2 text-amber-200">Camera and recorder status unavailable. {capture.error.message}</p>}
          {reportError && fallback && <p className="mt-2 text-amber-200">Saved preflight unavailable. {reportError.message}</p>}
          {real && <div className="mt-3 space-y-3 rounded-lg border border-slate-800 p-3">
            <h3 className="font-semibold">Orchestrator checks</h3>
            {services.length > 0 && <ul aria-label="Service status" className="grid grid-cols-2 gap-x-2 gap-y-1 text-xs">
              {services.map((service) => <li key={service.id} className="flex items-center gap-1.5" title={service.detail}>
                <span aria-hidden="true" className={`h-2 w-2 shrink-0 rounded-full ${service.state === "ready" ? "bg-emerald-400" : service.state === "offline" ? "bg-rose-400" : service.state === "degraded" ? "bg-amber-400" : "bg-slate-500"}`} />
                <span>{service.label}<span className="sr-only"> · {service.state}</span></span>
              </li>)}
            </ul>}
            <p className="text-xs text-slate-300">{report ? `${report.ready_for_hardware ? "Preflight passed" : `Preflight · ${report.overall}`} · ${displayTime(report.created_at)}` : "No saved preflight report."}</p>
            <HardwarePreflight onReport={(result) => {
              if (orchestrator.data) orchestrator.mutate({ ...orchestrator.data, preflight: result });
              preflight.mutate(result);
              orchestrator.refresh();
            }} />
            {report?.checks.some((check) => check.status === "pass") && <details className="text-xs text-slate-400">
              <summary className="cursor-pointer">Passed preflight checks</summary>
              <ul className="mt-1 space-y-1">{report.checks.filter((check) => check.status === "pass").map((check) => (
                <li key={check.key}><span className="font-medium text-emerald-300">{check.title}</span><p>{check.message}</p></li>
              ))}</ul>
            </details>}
          </div>}
          {serviceIssues.length > 0 && <div className="mt-4">
            <h3 className="text-xs font-semibold text-slate-300">Service failures and warnings</h3>
            <ul className="mt-1 divide-y divide-slate-800">
              {serviceIssues.map((service) => <li key={service.id} className="space-y-1 break-words py-2">
                <code className="text-xs text-rose-200">{service.code ?? "service_status_unknown"}</code>
                <p className="font-medium">{service.label} · {service.state}</p>
                <p className="text-slate-300">{service.detail}</p>
                {!!service.journal.length && <details className="text-xs text-slate-400">
                  <summary className="cursor-pointer">Journal · {service.id}</summary>
                  <pre className="mt-1 whitespace-pre-wrap break-words">{service.journal.join("\n")}</pre>
                </details>}
              </li>)}
            </ul>
          </div>}
          <IssueList title="Current issues" issues={live} />
          <IssueList title="Preflight findings" issues={saved} />
          <IssueList title="Recent recorded errors" issues={history} />
          {audit.error && <p className="mt-2 text-amber-200">Error history unavailable. {audit.error.message}</p>}
          {count === 0 && !history.length && !statusStale && !orchestrator.error && !audit.error && (
            <p className="mt-2 text-slate-400">{audit.loading || (real && orchestrator.loading) ? "Checking for errors…" : "No errors reported."}</p>
          )}
        </section>
      )}
    </>
  );
}

function IssueList({ title, issues }: { title: string; issues: Issue[] }) {
  if (!issues.length) return null;
  return <div className="mt-4">
    <h3 className="text-xs font-semibold text-slate-300">{title}</h3>
    <ul className="mt-1 divide-y divide-slate-800">
      {issues.map((issue) => <li key={issue.id} className="space-y-1 break-words py-2">
        <code className="font-mono text-xs text-rose-200">{issue.code}</code>
        <p className="font-medium text-slate-200">{issue.title}{issue.time && <span className="ml-2 text-xs font-normal text-slate-400">{displayTime(issue.time)}</span>}</p>
        <p className="text-slate-300">{issue.message}</p>
        {issue.next && <p className="text-slate-400">{issue.next}</p>}
      </li>)}
    </ul>
  </div>;
}
