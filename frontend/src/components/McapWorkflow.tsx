import { lazy, Suspense, useEffect, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { ChevronDown } from "lucide-react";
import { ApiError, collapseRobot, confirmHome, getCachedCalibrationPose, getCapabilities, getMcapStatus, getOrchestratorStatus, monitorFollowerPose, reviewMcapEpisode, saveMcapEpisode, startMcapEpisode, startTeleop, stopTeleop, type McapEpisode } from "../api";
import { usePolling } from "../hooks/usePolling";
import { useNow } from "../hooks/useNow";
import { useDocumentVisible } from "../hooks/useVisibility";
import { useOperatorSupervision } from "../hooks/useOperatorSupervision";
import { errorMessage } from "../lib/errors";
import { cameraLabel, OBSERVATION_CAMERA_NAMES, TASK_CAMERA_NAMES } from "../lib/cameraRoles";
import { useSafety } from "./safety/SafetyProvider";
import { useHomeRecovery } from "./safety/HomeRecovery";
import { useReportReadiness, type ReadinessItem } from "./safety/ReadinessStatus";
import { needsHomeRecovery } from "../lib/homeRecovery";
import Button from "./Button";
import EpisodeReview from "./EpisodeReview";
import RobotTwin from "./RobotTwin";
import WebRtcPreview from "./WebRtcPreview";
import ZoomPanView from "./ZoomPanView";
import OperateStatus from "./OperateStatus";
import CvLab from "./CvLab";
import JointBars from "./JointBars";
import { useTelemetry } from "../hooks/useTelemetry";
import SetupChecklist from "./onboarding/SetupChecklist";
import { Dialog } from "./ui/Dialog";
import { KeyHint } from "./shortcuts/ShortcutsDialog";
import { pressIfEnabled, TELEOP_KEYS, useActionKeys } from "./shortcuts/useActionKeys";

const JOINTS = ["shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll", "gripper"];
const RELAY_PORTS: Record<string, number> = { obsbot: 8765, camera_1: 8768, camera_2: 8769, realsense: 8770, d405: 8771 };
export const AUTO_HOME_REASON = "auto Home after Stop";
export const HOME_BLOCKER = "Press Home first: Start unlocks when the arm reaches rest with motors off.";
const InspectionWorkspace = lazy(() => import("./InspectionWorkspace"));

/** Tasks offered in the picker; tasks from recorded episodes are added first. */
/** The icSpring USB cameras are retired from this rig; OBSBOT is the only observation view. */
const OPERATE_OBSERVATION_CAMERAS = OBSERVATION_CAMERA_NAMES.filter((name) => name === "obsbot");

export const KNOWN_TASKS = ["test", "fold_yellow_cloth_v1"];

/**
 * Episode task: free text, with a menu of known tasks under the field. A
 * native <datalist> rendered detached from the field in Chromium, so the menu
 * is drawn here and anchored to the input.
 */
function TaskPicker({ value, tasks, disabled, onChange }: {
  value: string; tasks: string[]; disabled: boolean; onChange: (value: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const wrapper = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (event: Event) => { if (!wrapper.current?.contains(event.target as Node)) setOpen(false); };
    document.addEventListener("pointerdown", close);
    return () => document.removeEventListener("pointerdown", close);
  }, [open]);
  return <div ref={wrapper} className="relative">
    <label htmlFor="so101-episode-task" className="block text-xs text-slate-400">Episode task</label>
    <div className="mt-1 flex rounded-lg border border-slate-700 bg-slate-950 focus-within:border-cyan-400">
      <input id="so101-episode-task" className="min-w-0 flex-1 rounded-l-lg bg-transparent px-2 py-2 text-sm text-white outline-none focus-visible:ring-2 focus-visible:ring-cyan-400/40 disabled:opacity-60"
        value={value} onChange={(event) => onChange(event.target.value)} maxLength={1000} required
        placeholder="Type a task or pick one" disabled={disabled} autoComplete="off"
        onKeyDown={(event) => { if (event.key === "Escape") setOpen(false); }} />
      <button type="button" aria-label="Show known tasks" aria-expanded={open} aria-haspopup="listbox" disabled={disabled}
        className="rounded-r-lg border-l border-slate-700 px-2 text-slate-300 hover:bg-slate-800 disabled:opacity-60"
        onClick={() => setOpen((shown) => !shown)}>
        <ChevronDown aria-hidden="true" className={`h-4 w-4 transition ${open ? "rotate-180" : ""}`} />
      </button>
    </div>
    {open && <ul role="listbox" aria-label="Known tasks"
      className="absolute left-0 right-0 z-30 mt-1 max-h-56 overflow-y-auto rounded-lg border border-slate-700 bg-slate-950 py-1 shadow-xl">
      {tasks.map((item) => <li key={item} role="option" aria-selected={item === value.trim()}
        className={`cursor-pointer px-2 py-1.5 text-sm hover:bg-slate-800 ${item === value.trim() ? "text-cyan-300" : "text-slate-100"}`}
        onPointerDown={(event) => event.preventDefault()}
        onClick={() => { onChange(item); setOpen(false); }}>{item}</li>)}
    </ul>}
  </div>;
}

export function cameraPreviewUrl(name: string, origin = window.location.origin) {
  const location = new URL(origin);
  const local = ["127.0.0.1", "localhost", "[::1]"].includes(location.hostname);
  if (local && location.protocol === "http:" && RELAY_PORTS[name]) {
    location.port = String(RELAY_PORTS[name]);
    return `${location.origin}/stream.mjpg`;
  }
  return `/api/mcap/cameras/${name}/stream.mjpg`;
}

function CameraTile({ name, label, live, fps, offline, paused = false }: { name: string; label?: string; live: boolean; fps?: number; offline?: string; paused?: boolean }) {
  const [failed, setFailed] = useState(false);
  const [retry, setRetry] = useState(0);
  const [proxy, setProxy] = useState(() => !cameraPreviewUrl(name).startsWith("http"));
  const [frame, setFrame] = useState(0);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const requestedAt = useRef(0);
  const visible = useDocumentVisible();
  useEffect(() => () => { if (timer.current !== null) clearTimeout(timer.current); }, [visible, paused]);
  useEffect(() => {
    if (!failed || !live || !visible || paused) return;
    const reconnect = window.setTimeout(() => {
      setProxy(!cameraPreviewUrl(name).startsWith("http")); setFailed(false); setRetry(value => value + 1);
    }, 2000);
    return () => window.clearTimeout(reconnect);
  }, [failed, live, visible, paused, name]);
  const slow = live && fps !== undefined && fps < 27;
  return <section className="flex min-h-0 flex-col overflow-hidden rounded-xl border border-slate-800 bg-slate-950" aria-label={`${name} camera feed`}>
    <div className="flex shrink-0 flex-wrap items-center justify-between gap-x-2 gap-y-1 px-2 py-1.5 text-[10px]">
      <span className="font-medium text-slate-200">{label ?? cameraLabel(name)}</span>
      <span className={live && !failed && !slow ? "text-emerald-300" : "text-amber-200"}>{failed ? "Preview unavailable" : live ? "Live" : "Offline"}{fps !== undefined ? ` · ${fps.toFixed(1)} fps` : ""}{slow ? " · below target" : ""}</span>
    </div>
    <ZoomPanView label={label ?? cameraLabel(name)}>
    <WebRtcPreview name={name} enabled={live && visible && !paused}
      className="aspect-video min-h-0 w-full flex-1 object-contain"
      fallback={live && visible && !paused && !failed ? <img key={`${retry}-${proxy}`} src={proxy ? `/api/mcap/cameras/${name}/snapshot.jpg?frame=${retry}-${frame}` : cameraPreviewUrl(name)} alt={`${name} arm camera`}
      onLoad={() => {
        if (!proxy) return;
        const interval = 1000 / Math.min(30, fps && fps > 0 ? fps : 15);
        if (!requestedAt.current) requestedAt.current = performance.now();
        timer.current = setTimeout(() => { requestedAt.current = performance.now(); setFrame(value => value + 1); }, Math.max(0, interval - (performance.now() - requestedAt.current)));
      }}
      onError={() => { if (!proxy && cameraPreviewUrl(name).startsWith("http")) setProxy(true); else setFailed(true); }} className="aspect-video min-h-0 w-full flex-1 object-contain" />
      : <div className="flex aspect-video min-h-0 flex-1 items-center justify-center p-4 text-center text-xs text-slate-400">
        {failed ? <button onClick={() => { setFailed(false); setRetry(retry + 1); }} className="text-cyan-300 underline">Retry camera preview</button>
          : paused ? "Preview paused during inspection." : visible ? offline ?? "Waiting for fresh camera frames." : "Preview paused while this page is hidden."}
      </div>} />
    </ZoomPanView>
  </section>;
}

// The twin keeps showing the last usable encoder sample for up to three
// seconds: idle reads poll every 250 ms through the Thor tunnel and the bus is
// sometimes busy, so a few failed reads or a dropped socket must not flash
// "Last known pose". Display only: motion gating never reads this.
export const TWIN_SAMPLE_TIMEOUT_MS = 3000;

export function encoderSampleFresh(capturedAt: number, receivedAt: number | null, clock: number): boolean {
  const age = Math.max(clock, receivedAt ?? clock) - capturedAt * 1000;
  return age >= 0 && age < TWIN_SAMPLE_TIMEOUT_MS;
}

export function episodeName(episode: McapEpisode): string {
  const started = new Date(episode.started_at_ns / 1e6);
  const when = Number.isNaN(started.getTime()) || episode.started_at_ns < 1e15 ? ""
    : started.toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
  return [when, episode.id.slice(0, 8)].filter(Boolean).join(" · ");
}

/** The newest saved episode as a card that opens it in SoBrain. */
function LatestEpisodeCard({ episode, saved, camera }: { episode?: McapEpisode | null; saved: McapEpisode | null; camera: string }) {
  // Keyed by episode, so a new episode retries its thumbnail.
  const [failedId, setFailedId] = useState<string | null>(null);
  const thumbFailed = episode != null && failedId === episode.id;
  const label = saved?.review_decision === "accepted" ? "Episode accepted · Open in SoBrain"
    : saved?.review_decision === "declined" ? "Episode declined · Open in SoBrain"
    : saved ? "Episode saved · Open in SoBrain" : "Review episodes in SoBrain";
  if (!episode) {
    return <Link className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs font-semibold text-cyan-300 hover:border-cyan-700 focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-cyan-400" to="/episodes">
      {label}<span aria-hidden="true">›</span>
    </Link>;
  }
  const decision = episode.review_decision;
  return <Link aria-label={label} data-testid="latest-episode" to={`/episodes?episode=${encodeURIComponent(episode.id)}`}
    className="group flex gap-3 rounded-lg border border-slate-800 bg-slate-950/60 p-2 hover:border-cyan-700 focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-cyan-400">
    <div className="aspect-video w-28 shrink-0 overflow-hidden rounded bg-slate-900">
      {!thumbFailed && <img alt="" className="h-full w-full object-cover" loading="lazy"
        src={`/api/mcap/reviews/${encodeURIComponent(episode.id)}/frames/${encodeURIComponent(camera)}?seconds=1`}
        onError={() => setFailedId(episode.id)} />}
    </div>
    <div className="min-w-0 flex-1 space-y-0.5 text-xs">
      <p className="text-[10px] uppercase tracking-wide text-slate-400">{saved ? "Just recorded" : "Latest episode"}{decision && decision !== "pending" ? ` · ${decision}` : ""}</p>
      <p className="truncate font-semibold text-slate-100">{episode.task || "Untitled task"}</p>
      <p className="truncate text-slate-400">{episodeName(episode)}</p>
      <p className="font-semibold text-cyan-300 group-hover:underline">Watch now ›</p>
    </div>
  </Link>;
}

function ReadinessChecklist() {
  const capabilities = usePolling(getCapabilities, 15000);
  return <SetupChecklist capabilities={capabilities} />;
}

export default function McapWorkflow({ extraControls }: { extraControls?: ReactNode }) {
  const { status, statusStale, control, view, refresh, fireCollapse } = useSafety();
  const supervised = useOperatorSupervision();
  const { telemetry, transportStale, lastMessageAt } = useTelemetry();
  const recording = usePolling(getMcapStatus, 1000);
  const orchestrator = usePolling(getOrchestratorStatus, 2000);
  const teleopReady = orchestrator.data?.teleop_ready === true && !orchestrator.stale && !orchestrator.error;
  const [busy, setBusy] = useState(false);
  const watching = status?.backend === "real" && !status.mock && !statusStale && status.mode === "idle"
    && status.torque_state === "off" && control?.armed === false && !control.lease
    && view.known && !view.tripped && !busy;
  const sampled = usePolling(monitorFollowerPose, 250, { enabled: watching });
  const cached = usePolling(() => getCachedCalibrationPose("follower"), 250,
    { enabled: status?.backend === "real" && !watching });
  const pose = sampled.data && (!cached.data || sampled.data.captured_at >= cached.data.captured_at) ? sampled.data : cached.data;
  const poseReceivedAt = pose === sampled.data ? sampled.lastSuccessAt : cached.lastSuccessAt;
  const now = useNow(100);
  const [task, setTask] = useState(() => window.sessionStorage.getItem("so101.episodeTask") ?? "");
  const [controlRate, setControlRate] = useState(30);
  const episodeTask = task.trim();
  const [savedEpisode, setSavedEpisode] = useState<McapEpisode | null>(null);
  const starting = useRef(false);
  const cancelled = useRef(false);
  const episodeId = useRef<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [homeError, setHomeError] = useState<string | null>(null);
  const [showVision, setShowVision] = useState(false);
  const [showJoints, setShowJoints] = useState(false);
  const [showSetup, setShowSetup] = useState(false);
  const [inspection, setInspection] = useState(false);
  const startButton = useRef<HTMLButtonElement>(null);
  const stopButton = useRef<HTMLButtonElement>(null);
  // Z and X press the real buttons, so every gate on them applies unchanged.
  useActionKeys({
    [TELEOP_KEYS.start]: () => pressIfEnabled(startButton),
    [TELEOP_KEYS.stop]: () => pressIfEnabled(stopButton),
  });
  const data = recording.data;
  const savedInCatalog = data?.episodes?.some((episode) => episode.id === savedEpisode?.id);
  const pendingReview = data?.episodes?.find((episode) => episode.review_decision === "pending"
    && !(episode.id === savedEpisode?.id && savedEpisode.review_decision !== "pending"))
    ?? (!savedInCatalog && savedEpisode?.review_decision === "pending" ? savedEpisode : undefined);
  const taskCameras = data?.task_views ? [data.task_views.table, data.task_views.wrist] : TASK_CAMERA_NAMES;
  const teleop = !statusStale && status?.mode === "teleop";
  const recorderLive = data?.recorder.recording === true && !recording.stale;
  const recorderReady = (recorderLive || data?.recorder.service_ready === true) && !recording.stale;
  const blockers = [
    ...(!view.known || statusStale ? ["Waiting for the robot connection."] : []),
    ...(transportStale ? ["Waiting for the live telemetry connection."] : []),
    ...(view.tripped ? ["Clear the reported safety fault first."] : []),
    ...(!supervised ? ["Keep this page visible and connected."] : []),
    ...(control?.armed || control?.lease ? ["Release manual control before leader teleop."] : []),
    ...(status?.mode !== "idle" && !teleop ? ["Stop the current operation first."] : []),
    ...(status?.backend === "real" && !teleopReady
      ? ["Waiting for automatic preflight to clear."] : []),
    ...(!recorderReady ? ["Start the local MCAP recording service."] : []),
    ...(data?.active ? ["Finish the current episode before starting another."] : []),
    ...(pendingReview ? ["Accept or decline the saved episode before starting another."] : []),
    // A missing field (older server) does not block.
    ...(status?.home_ready === false ? [HOME_BLOCKER] : []),
  ];
  // The checks show in the readiness status beside Halt, not in this panel.
  const readiness: ReadinessItem[] = teleop ? [] : blockers.map((text) => ({
    level: text === "Clear the reported safety fault first." ? "error" as const : "warning" as const, text,
  }));
  useReportReadiness("soteleop", readiness);
  const knownTasks = Array.from(new Set([
    ...[...(data?.episodes ?? [])].reverse().map((episode) => episode.task?.trim() ?? ""),
    ...KNOWN_TASKS,
  ].filter(Boolean)));
  const homing = !statusStale && status?.stop_state === "collapsing";
  const latestSaved = [...(data?.episodes ?? [])].reverse().find((episode) => episode.status === "saved");
  const homeRecovery = useHomeRecovery(refresh);
  const act = async (action: () => Promise<unknown>) => {
    setBusy(true); setError(null);
    try { await action(); }
    catch (caught) { setError(errorMessage(caught)); }
    finally { setBusy(false); recording.refresh(); refresh(); }
  };
  const begin = () => {
    if (starting.current || !episodeTask || pendingReview) return;
    starting.current = true;
    cancelled.current = false;
    setSavedEpisode(null);
    void act(async () => {
      let started = false;
      try {
        await startTeleop({ fps: controlRate, review_before_recording: true });
        started = true;
        if (cancelled.current) { await stopTeleop(); return; }
        const episode = await startMcapEpisode(episodeTask);
        episodeId.current = episode.id;
        if (cancelled.current) { episodeId.current = null; await stopTeleop(); }
      } catch (caught) {
        if (!started && caught instanceof ApiError && caught.status === 409) {
          orchestrator.refresh();
          throw caught;
        }
        try { await stopTeleop(); }
        catch (stopError) { throw Object.assign(new Error(`${errorMessage(caught)}; Halt failed: ${errorMessage(stopError)}. Use E-stop.`), { cause: stopError }); }
        throw caught;
      } finally { starting.current = false; }
    });
  };
  const end = () => {
    cancelled.current = true;
    const id = episodeId.current ?? data?.active?.id;
    void act(async () => {
      let saveError: unknown;
      try {
        if (id && !starting.current) {
          const episode = await saveMcapEpisode(id, 1000);
          if (episode.status !== "saved") throw new Error("Episode was interrupted; review the capture before using it.");
          setSavedEpisode(episode);
          episodeId.current = null;
        }
      } catch (caught) { saveError = caught; }
      try { await stopTeleop(); }
      catch (caught) { throw Object.assign(new Error(`${saveError ? `${errorMessage(saveError)}; ` : ""}Halt failed: ${errorMessage(caught)}. Use E-stop.`), { cause: caught }); }
      // Halt held: Home now, whether or not the save worked. Arm safety does
      // not depend on the recording. A failed Home leaves the Home button.
      setHomeError(null);
      try { await collapseRobot(AUTO_HOME_REASON); }
      catch (caught) { setHomeError(`Automatic Home failed: ${errorMessage(caught)}. Press Home, or use Halt or E-stop.`); }
      if (saveError) throw saveError;
    });
  };
  const complete = telemetry && JOINTS.every((joint) => Number.isFinite(telemetry.observation[`${joint}.pos`]));
  const physical = status?.backend === "real" && !status.mock;
  const cachedPose = physical && pose?.arm === "follower" && pose.backend === "real" && pose.complete
    && JOINTS.every((joint) => Number.isFinite(pose.observation[`${joint}.pos`])) ? pose : null;
  // Age the last usable sample for display. An individual failed poll or
  // dropped socket does not immediately replace the encoder pose.
  const idlePoseLive = Boolean((watching || (statusStale && status?.mode === "idle"))
    && cachedPose && sampled.data === cachedPose
    && encoderSampleFresh(cachedPose.captured_at, poseReceivedAt, now));
  const controlPoseLive = Boolean(complete && telemetry && lastMessageAt !== null
    && (telemetry.observation_live || telemetry.mode !== "idle" || control?.armed)
    && Math.max(0, now - lastMessageAt) + Math.max(0, telemetry.sample_age_ms) < TWIN_SAMPLE_TIMEOUT_MS);
  const useControl = Boolean(complete && !idlePoseLive
    && (controlPoseLive || !cachedPose || (telemetry?.t ?? 0) >= cachedPose.captured_at));
  const observation = useControl ? telemetry?.observation : cachedPose?.observation;
  const poseLive = useControl ? controlPoseLive : idlePoseLive;
  const samplingPaused = Boolean(observation && !poseLive && !teleop && status?.mode === "idle" && !statusStale && !transportStale && !watching);
  const renderCamera = (name: string) => {
    const camera = data?.cameras[name];
    const usbWrist = name === "camera_1" && data?.task_views?.wrist === name;
    return <CameraTile key={name} name={name} paused={inspection} label={usbWrist ? "USB · Wrist view" : undefined}
      live={camera?.live === true && !recording.stale} fps={camera?.actual_preview_fps}
      offline={name === "d405" && data ? "Waiting for the D405 wrist camera." : undefined} />;
  };

  return <div data-testid="operate-workflow" className="grid h-full min-h-0 grid-rows-[minmax(0,3fr)_minmax(0,2fr)] gap-3 overflow-hidden sm:grid-cols-[minmax(0,3fr)_minmax(260px,1fr)] sm:grid-rows-1">
    <section aria-label="Live cameras and arm" data-testid="operate-visuals" className="@container grid min-h-0 grid-rows-[auto_minmax(0,auto)_minmax(150px,1fr)] gap-2 overflow-hidden">
      <OperateStatus episode={data?.active} teleop={teleop} homing={homing} recorderReady={recorderReady}
        services={orchestrator.data?.services} preflight={orchestrator.data?.preflight} faults={orchestrator.data?.faults}
        notes={watching && sampled.error && !idlePoseLive ? [`Encoder read unavailable: ${sampled.error.message}`] : []} />
      <div aria-label="Task cameras" className="grid h-full min-h-0 auto-rows-[minmax(0,1fr)] grid-cols-1 gap-2 @2xl:grid-cols-2">
        {taskCameras.map(renderCamera)}
      </div>
      <section aria-label="Follower arm" className="flex min-h-0 flex-col overflow-hidden rounded-xl border border-slate-800 bg-slate-900/60">
        <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-slate-800 px-3 py-2 text-xs">
          <h2 className="font-semibold">Follower arm · encoder view</h2>
          <span className={poseLive ? "text-emerald-300" : samplingPaused ? "text-slate-300" : "text-amber-200"}>{poseLive ? "Fresh encoder sample" : samplingPaused ? "Sampling paused · last read" : observation ? "Last known pose" : "No encoder pose yet"}</span>
        </div>
        <RobotTwin fitArm view="d435i" observation={observation} action={useControl ? telemetry?.action : undefined}
          d405Mount={physical && data?.robot_model === "02" && data.task_views?.wrist === "d405"}
          className="h-full min-h-0 flex-1" sourceLabel={physical ? "Follower encoders" : "Rehearsal telemetry"}
          stale={!poseLive && !samplingPaused && !!observation} idle={samplingPaused} mode={teleop ? "teleop" : "idle"} />
      </section>
    </section>

    <section aria-label="Teleop controls and readiness" data-testid="operate-controls" tabIndex={0}
      className="flex min-h-0 min-w-0 flex-col gap-3 overflow-hidden rounded-xl border border-slate-800 bg-slate-900/60 p-3 sm:pt-16">
      <section className="space-y-3">
        <TaskPicker value={task} tasks={knownTasks} disabled={!!data?.active} onChange={(value) => {
          setTask(value);
          window.sessionStorage.setItem("so101.episodeTask", value);
        }} />
        <label className="flex items-center justify-between gap-2 text-xs text-slate-400">
          Control rate
          <select className="rounded border border-slate-700 bg-slate-950 px-2 py-1 text-slate-200"
            value={controlRate} disabled={busy || teleop || !!data?.active}
            onChange={(event) => setControlRate(Number(event.target.value))}>
            <option value={30}>30 Hz</option>
            <option value={60}>60 Hz</option>
          </select>
        </label>
        <div className="grid gap-2">
          {view.canCollapse && <div className="space-y-1">
            {/* The same Home path as the SafetyBar Home button. */}
            <Button variant="secondary" className="w-full" data-testid="teleop-home" title="Home: lower to the saved rest pose at a capped speed, then turn motors off"
              onClick={() => {
                setHomeError(null);
                // A Home that faulted left the motors off with a fault latched:
                // offer to clear it and Home again (lib/homeRecovery.ts).
                if (needsHomeRecovery(status, statusStale)) { homeRecovery.start(status!.fault!); return; }
                // With the motors already off, a lowering Home has nothing to do:
                // confirm the resting pose with one read-only encoder read instead.
                if (status?.mode === "idle" && status.torque_state === "off" && (status.stop_state ?? "none") === "none") {
                  void confirmHome().then(() => refresh(), (caught: unknown) => setHomeError(`Home not confirmed: ${errorMessage(caught)}`));
                } else fireCollapse("button");
              }}>Home</Button>
            <p role="status" className="text-[11px] tabular-nums text-slate-400">{homing
              ? `Homing · ${Math.round(Math.min(1, Math.max(0, status?.collapse?.progress ?? 0)) * 100)}%`
              : status?.home_ready ? <span className="text-emerald-300">Home complete</span>
              : status?.home_ready === false ? "Home required before Start" : ""}</p>
          </div>}
          <Button ref={startButton} aria-keyshortcuts={TELEOP_KEYS.start} disabled={busy || teleop || blockers.length > 0 || !episodeTask} onClick={begin}>Start Teleop<KeyHint>{TELEOP_KEYS.start}</KeyHint></Button>
          <Button ref={stopButton} aria-keyshortcuts={TELEOP_KEYS.stop} variant="danger" onClick={end}>Stop Teleop<KeyHint>{TELEOP_KEYS.stop}</KeyHint></Button>
        </div>
        {homeError && <p role="alert" className="text-sm text-rose-300">{homeError}</p>}
        {pendingReview ? <EpisodeReview key={pendingReview.id} episode={pendingReview} busy={busy} shortcuts mouseZone
          onReview={(review) => void act(async () => setSavedEpisode(await reviewMcapEpisode(pendingReview.id, review)))} />
          : <LatestEpisodeCard episode={savedEpisode ?? latestSaved} saved={savedEpisode}
            camera={data?.task_views?.table ?? TASK_CAMERA_NAMES[0]} />}
        {(error || recording.error) && <p role="alert" className="text-sm text-rose-300">{error ?? recording.error?.message}</p>}
      </section>

      <section aria-label="Observation cameras" className="flex min-h-0 flex-1 flex-col gap-2 overflow-hidden border-t border-slate-800 pt-3 [&>section]:max-h-full [&>section]:min-h-0 [&>section]:shrink">
        <h2 className="text-xs font-semibold text-slate-300">Observation cameras</h2>
        {OPERATE_OBSERVATION_CAMERAS.filter(name => !taskCameras.some(taskCamera => taskCamera === name)).map(renderCamera)}
      </section>

      <section aria-label="Tools" className="mt-auto shrink-0 space-y-2 border-t border-slate-800 pt-3 [&_a]:h-8 [&_a]:truncate [&_a]:whitespace-nowrap [&_a]:text-xs [&_button]:h-8 [&_button]:truncate [&_button]:whitespace-nowrap [&_button]:px-2 [&_button]:text-xs">
        <h2 className="text-xs font-semibold text-slate-300">Tools</h2>
        <div className="grid grid-cols-2 gap-1.5 [&_div]:contents">
          <Button variant="secondary" className="w-full" onClick={() => setInspection(true)}>Inspect data</Button>
          <Button variant="secondary" className="w-full" onClick={() => setShowSetup(true)}>Setup checklist</Button>
          <Button variant="secondary" className="w-full" onClick={() => setShowVision(true)}>CV lab</Button>
          <Button variant="secondary" className="w-full" onClick={() => setShowJoints(true)}>Joint readings</Button>
          {extraControls}
        </div>
      </section>
    </section>
    {homeRecovery.dialog}
    <Dialog open={showJoints} title="Joint readings" size="wide" actions={<Button variant="secondary" onClick={() => setShowJoints(false)}>Close joint readings</Button>}>
      {showJoints && <div className="space-y-3"><JointBars observation={observation} action={useControl ? telemetry?.action : undefined} />
        <p className="text-xs text-slate-200">Motor 2 · shoulder lift: <strong className="font-mono">{Number.isFinite(observation?.["shoulder_lift.pos"]) ? `${observation!["shoulder_lift.pos"].toFixed(2)}°` : "No reading"}</strong></p>
      </div>}
    </Dialog>
    <Dialog open={showVision} title="CV lab" size="workspace" description="Toggle cameras and OpenCV pipelines to watch them live. Observation only: nothing here moves the arm."
      actions={<Button variant="secondary" onClick={() => setShowVision(false)}>Close CV lab</Button>}>
      {showVision && <CvLab />}
    </Dialog>
    <Dialog open={showSetup} title="Workstation setup" size="wide" actions={<Button variant="secondary" onClick={() => setShowSetup(false)}>Close setup</Button>}>
      {showSetup && <ReadinessChecklist />}
    </Dialog>
    <Dialog open={inspection} title="Data inspection" size="workspace" actions={<Button variant="secondary" onClick={() => setInspection(false)}>Close inspection</Button>}>
      {inspection && <Suspense fallback={<p role="status">Loading inspection workspace…</p>}><InspectionWorkspace /></Suspense>}
    </Dialog>
  </div>;
}
