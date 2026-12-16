import { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, getControlTicks, getMcapReviews, getMcapSnapshot, getMcapStatus, getMcapTimeline, reviewMcapEpisode, startMcapPlayback, type ControlTick, type McapEpisode, type McapEpisodeReview, type McapReviewItem, type McapTimeline } from "../api";
import { errorMessage } from "../lib/errors";
import { episodeLabelText } from "../lib/episodeLabels";
import { usePolling } from "../hooks/usePolling";
import { useNow } from "../hooks/useNow";
import { cameraLabel, OBSERVATION_CAMERA_NAMES, TASK_CAMERA_NAMES } from "../lib/cameraRoles";
import { useSafety } from "./safety/SafetyProvider";
import Button from "./Button";
import RobotTwin from "./RobotTwin";
import { Tabs } from "./ui/Tabs";
import CameraTuning from "./CameraTuning";
import CalibrationPoseView from "./CalibrationPoseView";
import EpisodeReview from "./EpisodeReview";

const JOINTS = ["shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll", "gripper"];
const CAMERA_ORDER = [...TASK_CAMERA_NAMES, ...OBSERVATION_CAMERA_NAMES];
const LIVE_TOPICS: Record<string, string> = {
  "Motor health": "/api/robot/health", "Robot status": "/api/robot/status",
  "Stops and ownership": "/api/control/state", "Recorder and episodes": "/api/mcap/status",
  "Preflight": "/api/preflight/latest", "Calibration and rest pose": "/api/mcap/evidence",
};

function object(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : {};
}
function number(value: unknown, digits = 1) {
  return typeof value === "number" && Number.isFinite(value) ? value.toFixed(digits) : "—";
}

// Fixed column widths and tabular numerals keep headers from re-wrapping as values change.
const HEALTH_COLUMNS = [["Motor", "w-[30%]"], ["State", "w-[14%]"], ["°C", "w-[12%]"], ["V", "w-[12%]"], ["mA", "w-[14%]"], ["Raw status", "w-[18%]"]] as const;
const JOINT_COLUMNS = [["Motor", "w-[26%]"], ["Leader", "w-[11%]"], ["Accepted", "w-[11%]"], ["Measured", "w-[11%]"], ["Operating range", "w-[21%]"], ["Bound", "w-[20%]"]] as const;

const HealthTable = memo(function HealthTable({ health }: { health: unknown }) {
  const arms = object(object(health).arms);
  return <div className="space-y-3">
    <p className="text-xs text-amber-200">Servo current conversion and status-bit interpretation may be unverified. Read the recorded reasons; current is not a calibrated supply-current measurement.</p>
    {Object.entries(arms).map(([arm, armValue]) => <section key={arm}>
      <h4 className="mb-1 text-xs font-semibold capitalize">{arm}</h4>
      <p className="mb-2 text-xs text-slate-400">{String(object(armValue).active === false ? "Sampling paused" : "Hardware sample")} · age {number(object(armValue).sample_age_s)} s · {String(object(armValue).inactive_reason ?? object(armValue).error ?? "")}</p>
      <div className="overflow-x-auto"><table className="w-full min-w-[32rem] table-fixed whitespace-nowrap text-left text-xs tabular-nums">
        <colgroup>{HEALTH_COLUMNS.map(([title, width]) => <col key={title} className={width} />)}</colgroup>
        <thead><tr>{HEALTH_COLUMNS.map(([title]) => <th className="p-1" key={title}>{title}</th>)}</tr></thead>
        <tbody>{Object.entries(object(object(armValue).motors)).map(([joint, value]) => {
          const motor = object(value), sample = object(motor.sample);
          return <tr key={joint} className={motor.level === "ok" ? "text-slate-300" : "text-amber-200"}>
            <th className="truncate p-1 font-normal">{String(sample.motor_id ?? JOINTS.indexOf(joint) + 1)} · {joint}</th><td className="truncate" title={JSON.stringify(motor.reasons)}>{String(motor.level ?? "unknown")}</td>
            <td>{number(sample.temperature_c)}</td><td>{number(sample.voltage_v)}</td><td>{number(sample.current_ma)}</td><td className="truncate">{String(sample.status_raw ?? "—")}</td>
          </tr>;
        })}</tbody></table></div>
    </section>)}
    {!Object.keys(arms).length && <p className="text-xs text-slate-400">No motor health sample at this time.</p>}
  </div>;
});

const JointTable = memo(function JointTable({ tick, profile }: { tick?: ControlTick; profile?: ControlTick["control_profile"] }) {
  return <div className="overflow-x-auto"><table className="w-full min-w-[40rem] table-fixed whitespace-nowrap text-left text-xs tabular-nums">
    <colgroup>{JOINT_COLUMNS.map(([title, width]) => <col key={title} className={width} />)}</colgroup>
    <thead><tr>{JOINT_COLUMNS.map(([title]) => <th key={title} className="p-1">{title}</th>)}</tr></thead>
    <tbody>{JOINTS.map((joint, index) => {
      const key = `${joint}.pos`, desired = tick?.desired_action?.[key], accepted = tick?.action?.[key];
      const limits = profile?.limits?.[joint];
      const outside = limits && desired !== undefined && (desired < limits[0] || desired > limits[1]);
      const limited = desired !== undefined && accepted !== undefined && Math.abs(desired - accepted) > 0.1;
      return <tr key={joint} className={outside ? "text-amber-200" : "text-slate-300"}>
        <th className="truncate p-1 font-normal">{index + 1} · {joint}{joint === "gripper" ? " (%)" : " (°)"}</th>
        <td>{number(desired)}</td><td>{number(accepted)}</td><td>{number(tick?.observation?.[key])}</td>
        <td>{limits ? `${number(limits[0])}…${number(limits[1])}` : "—"}</td>
        <td className="truncate">{outside ? "Position limit" : limited ? "Command/rate limit" : "—"}</td>
      </tr>;
    })}</tbody>
  </table><p className="mt-2 whitespace-normal text-xs text-slate-400">Operating limits are software bounds, not measured physical end stops. A leader outside them can create an end-range dead zone.</p></div>;
});

const TRACKING_LINES = [["leader", "Leader intent", "#fbbf24"], ["accepted", "Accepted command", "#34d399"], ["measured", "Follower measured", "#22d3ee"]];
const TIMING_LINES = [["cycle", "Cycle interval", "#94a3b8"], ["motor", "Motor/control step", "#22d3ee"], ["lock", "Bus lock wait", "#fbbf24"], ["previousTail", "Previous publish tail", "#34d399"], ["previousLateness", "Previous deadline lateness", "#fb7185"]];
const PLOT_MARGIN = { left: 5, right: 10, top: 10, bottom: 5 };
const Y_AXIS_WIDTH = 45;

const TracePlot = memo(function TracePlot({ data, timing, duration, onSeek }: {
  data: Array<{ seconds: number }>;
  timing: boolean;
  duration?: number;
  onSeek?: (seconds: number) => void;
}) {
  return <ResponsiveContainer width="100%" height="100%"><LineChart data={data} margin={PLOT_MARGIN}
    onClick={onSeek ? (position) => {
      if (!position || position.activeLabel == null) return;
      const seconds = Number(position.activeLabel);
      if (Number.isFinite(seconds)) onSeek(seconds);
    } : undefined}>
    <CartesianGrid stroke="#334155" />
    <XAxis dataKey="seconds" type="number" domain={duration === undefined ? ["dataMin", "dataMax"] : [0, duration]} tickFormatter={(value: number) => value.toFixed(1)} />
    <YAxis width={Y_AXIS_WIDTH} /><Tooltip /><Legend />
    {(timing ? TIMING_LINES : TRACKING_LINES).map(([key, label, color]) => <Line key={key} name={label} dataKey={key} stroke={color} dot={false} isAnimationActive={false} connectNulls={false} />)}
  </LineChart></ResponsiveContainer>;
});

const TraceChart = memo(function TraceChart({ ticks, duration, seconds, onSeek }: {
  ticks: ControlTick[];
  duration?: number;
  seconds?: number;
  onSeek?: (seconds: number) => void;
}) {
  const [joint, setJoint] = useState("wrist_roll");
  const [timing, setTiming] = useState(false);
  const data = useMemo(() => {
    const first = ticks[0]?.timestamp_ns ?? 0;
    return ticks.map((tick) => ({
      seconds: tick.seconds ?? (tick.timestamp_ns - first) / 1e9,
      leader: tick.desired_action?.[`${joint}.pos`], accepted: tick.action?.[`${joint}.pos`], measured: tick.observation?.[`${joint}.pos`],
      motor: tick.timing?.motor_step_seconds === undefined ? null : tick.timing.motor_step_seconds * 1000,
      lock: tick.timing?.io_lock_wait_seconds === undefined ? null : tick.timing.io_lock_wait_seconds * 1000,
      cycle: tick.timing?.cycle_interval_seconds == null ? null : tick.timing.cycle_interval_seconds * 1000,
      previousTail: tick.timing?.previous_tail_seconds == null ? null : tick.timing.previous_tail_seconds * 1000,
      previousLateness: tick.timing?.previous_pacing?.deadline_lateness_seconds === undefined ? null : tick.timing.previous_pacing.deadline_lateness_seconds * 1000,
    }));
  }, [ticks, joint]);
  return <section className="space-y-2">
    <div className="flex flex-wrap items-center gap-3 text-xs">
      <label>Plot <select aria-label="Plot type" value={String(timing)} onChange={(event) => setTiming(event.target.value === "true")} className="ml-2 rounded bg-slate-800 p-1"><option value="false">Joint tracking</option><option value="true">Control timing (ms)</option></select></label>
      {!timing && <label>Joint <select aria-label="Plot joint" value={joint} onChange={(event) => setJoint(event.target.value)} className="ml-2 rounded bg-slate-800 p-1">{JOINTS.map((name, index) => <option key={name} value={name}>{index + 1} · {name}</option>)}</select></label>}
    </div>
    <div className="relative h-56 w-full min-w-0" role="img" aria-label={timing ? "Control phase timings in milliseconds" : `${joint} recorded leader, accepted command and measured positions`}>
      <TracePlot data={data} timing={timing} duration={duration} onSeek={onSeek} />
      {duration !== undefined && duration > 0 && seconds !== undefined &&
        <div aria-hidden="true" className="pointer-events-none absolute top-2.5 bottom-16"
          style={{ left: PLOT_MARGIN.left + Y_AXIS_WIDTH, right: PLOT_MARGIN.right }}>
          <span className="absolute inset-y-0 border-l border-cyan-300" style={{ left: `${100 * seconds / duration}%` }} />
        </div>}
    </div>
    {timing && <p className="text-xs text-slate-400">Tail and deadline lateness belong to the previous cycle. Older recordings may not contain phase timing.</p>}
  </section>;
});

export function LiveInspection({ showStreams = false }: { showStreams?: boolean }) {
  const now = useNow(1000);
  const { status, statusStale } = useSafety();
  const cursor = useRef<{ stream: string; seq: number; ticks: ControlTick[]; missing: number }>({ stream: "", seq: 0, ticks: [], missing: 0 });
  const trace = usePolling(async () => {
    let batch = await getControlTicks(cursor.current.seq, !cursor.current.stream);
    if (!cursor.current.stream && batch.last_seq) batch = await getControlTicks(Math.max(0, batch.last_seq - 1));
    const prior = cursor.current.stream === batch.stream_id ? cursor.current.ticks : [];
    cursor.current = { stream: batch.stream_id, seq: batch.last_seq, ticks: [...prior, ...batch.ticks].slice(-600), missing: batch.missing_before_buffer };
    return cursor.current;
  }, 100);
  const health = usePolling(() => api.get<unknown>("/api/robot/health"), 1000);
  const cameras = usePolling(getMcapStatus, 2000, { enabled: showStreams });
  const [topic, setTopic] = useState("Motor health");
  const raw = usePolling(() => api.get<unknown>(LIVE_TOPICS[topic]), 1000, { key: topic });
  const latest = trace.data?.ticks[trace.data.ticks.length - 1];
  const sampleAge = latest ? Math.max(0, now - latest.timestamp_ns / 1e6) : null;
  return <div className="space-y-5">
    <p className="text-xs text-slate-400">Passive live inspection · last 600 control samples · {trace.stale ? "trace connection stale" : "trace connection available"}. No encoder reads or motion are started here.</p>
    <p className="text-xs text-amber-200">{status?.mode === "idle" && !statusStale ? "Control sampling paused · last recorded control tick" : sampleAge !== null && sampleAge > 500 ? "Control sample stale" : "Latest control sample"} · age {sampleAge === null ? "unavailable" : `${(sampleAge / 1000).toFixed(1)} s`}</p>
    {trace.error && <p role="alert" className="text-amber-200">{trace.error.message}</p>}
    {Boolean(trace.data?.missing) && <p role="status" className="text-amber-200">Control samples were overwritten before inspection; this chart is incomplete.</p>}
    {!latest && <p className="text-xs text-slate-300">No control ticks yet. An idle arm has no new control-loop samples.</p>}
    {showStreams && <section aria-label="Live views" className="grid gap-3 rounded-xl border border-slate-800 bg-slate-900/50 p-3 xl:grid-cols-2">
      <div className="grid min-w-0 gap-2 sm:grid-cols-2">
        {TASK_CAMERA_NAMES.map((camera) => {
          const live = !cameras.stale && cameras.data?.cameras[camera]?.live;
          return <CameraPanel key={`${camera}:${Boolean(live)}`} camera={camera} live source={live ? `/api/mcap/cameras/${camera}/stream.mjpg` : undefined} />;
        })}
        {cameras.error && <p role="status" className="text-xs text-amber-200">{cameras.error.message}</p>}
      </div>
      <RobotTwin fitArm observation={latest?.observation} action={latest?.action} mode="control stream"
        stale={trace.stale || (sampleAge !== null && sampleAge > 500)} idle={status?.mode === "idle"}
        sourceLabel="Follower encoders" className="h-64 rounded-lg" />
    </section>}
    <JointTable tick={latest} profile={latest?.control_profile} />
    <TraceChart ticks={trace.data?.ticks ?? []} />
    {(health.error || health.stale) && <p role="alert" className="text-amber-200">Health connection stale · showing the last available sample. {health.error?.message}</p>}
    <HealthTable health={health.data} />
    <details><summary className="cursor-pointer text-sm text-cyan-300">Full fields and evidence</summary>
      <label className="mt-3 block text-xs">Source <select value={topic} onChange={(event) => setTopic(event.target.value)} className="ml-2 rounded bg-slate-800 p-1">{Object.keys(LIVE_TOPICS).map((name) => <option key={name}>{name}</option>)}</select></label>
      {raw.error && <p role="alert">{raw.error.message}</p>}
      <pre className="mt-2 max-h-72 overflow-auto rounded bg-slate-950 p-3 text-[11px]">{JSON.stringify(raw.data, null, 2)}</pre>
      <p className="mt-2 text-xs">Authoritative control profile and raw tick:</p><pre className="max-h-72 overflow-auto rounded bg-slate-950 p-3 text-[11px]">{JSON.stringify(latest ?? null, null, 2)}</pre>
    </details>
  </div>;
}

/**
 * One camera pane. A still frame replaces the picture on screen only once it
 * has loaded, so seeking and the switch from the playback stream to a still
 * frame at the end of a session never blank the pane. Streams swap at once:
 * a multipart image may never fire load.
 */
const CameraPanel = memo(function CameraPanel({ camera, source, live = false, still = false }: { camera: string; source?: string; live?: boolean; still?: boolean }) {
  const [shown, setShown] = useState(source);
  const [failedSource, setFailedSource] = useState<string | null>(null);
  const buffering = still && source !== undefined && shown !== undefined && source !== shown && failedSource !== shown;
  if (!buffering && shown !== source) setShown(source);
  const display = buffering ? shown : source;
  const failed = display !== undefined && failedSource === display;
  return <figure className="relative min-w-0 overflow-hidden rounded-lg border border-slate-700 bg-slate-950"><figcaption className="px-2 py-1.5 text-xs text-slate-300">{cameraLabel(camera)}</figcaption>
    {failed || !display ?
      <p className="aspect-video p-3 text-xs text-amber-200">{live ? "Live feed unavailable" : "No recorded frame available at this cursor, or playback stream unavailable."}</p> :
      <img alt={`${live ? "Live" : "Recorded"} ${camera}`} className="aspect-video w-full object-contain" src={display} onError={() => setFailedSource(display)} />}
    {buffering && <img key={source} data-testid={`preload-${camera}`} alt="" aria-hidden="true" src={source}
      className="pointer-events-none absolute h-px w-px opacity-0"
      onLoad={() => setShown(source)} onError={() => { setFailedSource(source); setShown(source); }} />}
  </figure>;
});

const QualityReport = memo(function QualityReport({ review }: { review: unknown }) {
  const report = object(review), cameras = object(report.cameras);
  return <section className="space-y-3 text-xs">
    <p>Historical OBSBOT/control integrity checks: {report.data_checks_passed === undefined ? "not reviewed" : report.data_checks_passed ? "passed" : "review required"}. Human task acceptance remains separate.</p>
    <table className="w-full text-left"><thead><tr>{["Camera", "Measured fps", "Largest gap", "30 fps target"].map(label => <th key={label} className="p-1">{label}</th>)}</tr></thead><tbody>{[...TASK_CAMERA_NAMES, ...OBSERVATION_CAMERA_NAMES].map(name => {
      const camera = object(cameras[name]);
      const passed = typeof camera.measured_fps === "number" && camera.measured_fps >= 27 && typeof camera.max_gap_seconds === "number" && camera.max_gap_seconds <= 0.15;
      return <tr key={name}><th className="p-1 font-normal">{cameraLabel(name)}</th><td>{number(camera.measured_fps, 2)}</td><td>{typeof camera.max_gap_seconds === "number" ? `${(camera.max_gap_seconds * 1000).toFixed(1)} ms` : "—"}</td><td className={passed ? "text-emerald-300" : "text-amber-200"}>{Object.keys(camera).length ? passed ? "Rate/gap checks pass" : "Below target / gaps" : "Not reviewed"}</td></tr>;
    })}</tbody></table>
    <p>These rate/gap rows do not prove capture-clock provenance, endpoint coverage, motor safety, geometric alignment or task success.</p>
    <details><summary className="text-cyan-300 cursor-pointer">Full quality and health report</summary><pre className="mt-2 max-h-80 overflow-auto rounded bg-slate-950 p-3 text-xs">{JSON.stringify(review ?? { status: "Not reviewed yet" }, null, 2)}</pre></details>
  </section>;
});

/** Snapshot resolution: every 0.25 s while paused, every second during playback. */
function snapshotPosition(seconds: number, playing: boolean) {
  return playing ? Math.floor(seconds) : Math.floor(seconds * 4) / 4;
}

type Snapshot = Awaited<ReturnType<typeof getMcapSnapshot>>;

const RecordedTopic = memo(function RecordedTopic({ timeline, position, tick }: { timeline: McapTimeline; position: number; tick?: ControlTick }) {
  const controlTopic = "/robot/control_tick";
  const topics = Object.keys(timeline.topics).sort();
  const [chosen, setChosen] = useState("/robot/health");
  const topic = topics.includes(chosen) ? chosen : topics[0] ?? "";
  const isControl = topic === controlTopic;
  const data = usePolling(() => getMcapSnapshot(timeline.episode.id, topic, Math.min(position, timeline.duration_seconds)), 0, { key: `${timeline.episode.id}:${topic}:${position}`, enabled: Boolean(topic) && !isControl });
  // A new cursor position clears the keyed poll; keep showing the last record
  // for this source until the next one arrives, so the panel never empties.
  const source = `${timeline.episode.id}:${topic}`;
  const [held, setHeld] = useState<{ source: string; snapshot: Snapshot } | null>(null);
  if (data.data && (held?.source !== source || held.snapshot !== data.data)) setHeld({ source, snapshot: data.data });
  const snapshot = data.data ?? (held?.source === source ? held.snapshot : null);
  const value = isControl ? tick : snapshot?.record?.data;
  const time = isControl ? tick?.seconds : snapshot?.record?.seconds;
  const text = useMemo(() => JSON.stringify(value ?? null, null, 2), [value]);
  return <div className="space-y-3">
    <label className="block text-xs">Recorded source <select className="ml-2 max-w-full rounded bg-slate-800 p-1" aria-label="Recorded source" value={topic} onChange={(event) => setChosen(event.target.value)}>{topics.map((name) => <option key={name} value={name}>{name} · {timeline.topics[name].toLocaleString()} messages</option>)}</select></label>
    {data.error && <p role="alert" className="text-amber-200">{data.error.message}</p>}
    {topic === "/robot/health" && <HealthTable health={snapshot?.record?.data} />}
    <p className="text-xs tabular-nums text-slate-400">Nearest preceding retained message{time === undefined ? " unavailable at this cursor" : ` at ${time.toFixed(3)} s`}. Original messages remain in MCAP.</p>
    <pre className="h-80 overflow-auto rounded bg-slate-950 p-3 text-[11px]">{text}</pre>
  </div>;
});

function tickAtOrBefore(ticks: ControlTick[], seconds: number) {
  let low = 0, high = ticks.length;
  while (low < high) {
    const middle = (low + high) >>> 1;
    if ((ticks[middle].seconds ?? 0) <= seconds) low = middle + 1;
    else high = middle;
  }
  return low - 1;
}

// Props are stable per control tick, so the 33 ms playback clock re-renders
// the 3D arm only when the displayed tick changes.
const RecordedTwin = memo(RobotTwin);

// Memoized so catalog and safety-status polls in RecordedInspection do not
// re-render the player; only its own clock does.
const RecordedPlayer = memo(function RecordedPlayer({ timeline, review }: { timeline: McapTimeline; review: unknown }) {
  const [seconds, setSeconds] = useState(0);
  const [speed, setSpeed] = useState(1);
  const [session, setSession] = useState<{ id: string; started: number; seconds: number } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [hiddenCameras, setHiddenCameras] = useState<string[]>(() =>
    TASK_CAMERA_NAMES.some((camera) => timeline.cameras.includes(camera)) ? [...OBSERVATION_CAMERA_NAMES] : [],
  );
  const seek = useCallback((time: number) => {
    if (starting) return;
    setSession(null);
    setSeconds(Math.max(0, Math.min(time, timeline.duration_seconds)));
  }, [starting, timeline.duration_seconds]);
  useEffect(() => {
    if (!session) return;
    const timer = window.setInterval(() => {
      const next = session.seconds + Math.max(0, performance.now() - session.started) / 1000 * speed;
      if (next >= timeline.duration_seconds) setSession(null);
      setSeconds(Math.min(next, timeline.duration_seconds));
    }, 33);
    return () => window.clearInterval(timer);
  }, [session, speed, timeline.duration_seconds]);
  async function play() {
    setStarting(true); setError(null);
    try {
      const began = performance.now();
      const from = seconds >= timeline.duration_seconds ? 0 : seconds;
      const result = await startMcapPlayback(timeline.episode.id, from, speed);
      setSeconds(from);
      setSession({ id: result.playback_id, started: performance.now() + Math.max(0, result.delay_seconds * 1000 - (performance.now() - began) / 2), seconds: from });
    } catch (caught) { setError(caught instanceof Error ? caught.message : String(caught)); }
    finally { setStarting(false); }
  }
  const index = tickAtOrBefore(timeline.ticks, seconds);
  const point = timeline.ticks[index];
  const previous = (point?.seconds ?? 0) < seconds ? point : timeline.ticks[index - 1];
  const next = timeline.ticks[index + 1];
  const cameras = CAMERA_ORDER.filter((camera) => timeline.cameras.includes(camera));
  const visibleCameras = cameras.filter((camera) => !hiddenCameras.includes(camera));
  const profileText = useMemo(() => JSON.stringify(timeline.profile, null, 2), [timeline.profile]);
  const d405Mount = timeline.robot_model === "02" && cameras.includes("d405")
    && (timeline.wrist_mount === "wo-015" || (!timeline.wrist_mount && timeline.software_build === "0001"));
  return <div className="space-y-4">
    <div>
      <h2 className="text-lg font-semibold text-white">{timeline.episode.task || "Untitled recording"}</h2>
      <p className="font-mono text-xs text-slate-400">{timeline.episode.id}</p>
    </div>
    {timeline.samples_without_episode_identity > 0 && <p role="alert" className="text-xs text-amber-200">Legacy recording: {timeline.samples_without_episode_identity} control samples lack an embedded episode ID. The saved interval selects this playback; per-tick episode provenance is unverified.</p>}
    <section aria-label="Playback controls" className="sticky top-16 z-10 space-y-3 rounded-xl border border-slate-800 bg-slate-900/95 p-3">
    <div className="flex flex-wrap items-center gap-2">
      <Button disabled={starting} onClick={() => session ? setSession(null) : void play()}>{session ? "Pause playback" : "Play recording"}</Button>
      <Button variant="secondary" size="sm" disabled={starting || seconds === 0} onClick={() => seek(0)}>Restart</Button>
      <Button variant="secondary" size="sm" disabled={starting || !previous} onClick={() => seek(previous?.seconds ?? 0)}>Previous tick</Button>
      <Button variant="secondary" size="sm" disabled={starting || !next} onClick={() => seek(next?.seconds ?? 0)}>Next tick</Button>
      <label className="text-xs">Speed <select aria-label="Playback speed" value={speed} disabled={Boolean(session)} onChange={(event) => setSpeed(Number(event.target.value))} className="rounded bg-slate-800 p-1">{[0.25, 0.5, 1, 2].map((value) => <option key={value} value={value}>{value}×</option>)}</select></label>
      <span className="ml-auto font-mono text-xs tabular-nums">{seconds.toFixed(2)} / {timeline.duration_seconds.toFixed(2)} s</span>
      <Button variant="secondary" disabled={starting} onClick={() => {
        setStarting(true); setError(null); setNotice(null);
        void api.post(`/api/mcap/reviews/${timeline.episode.id}/open-foxglove`, {}, 60000)
          .then(() => setNotice(`Foxglove launch requested for ${timeline.episode.id.slice(0, 8)}.`))
          .catch(caught => setError(caught instanceof Error ? caught.message : String(caught)))
          .finally(() => setStarting(false));
      }}>Open this episode in Foxglove</Button>
    </div>
    <input aria-label="Recorded timeline" type="range" min={0} max={timeline.duration_seconds} step="any" value={seconds}
      onChange={(event) => seek(Number(event.target.value))}
      onKeyDown={(event) => {
        const offset = event.key === "ArrowLeft" || event.key === "ArrowDown" ? -1 : event.key === "ArrowRight" || event.key === "ArrowUp" ? 1 : 0;
        if (!offset) return;
        event.preventDefault();
        seek(seconds + offset * (event.shiftKey ? 1 : 0.033));
      }}
      disabled={starting} className="w-full accent-cyan-400" />
    {error && <p role="alert" className="text-amber-200">{error}</p>}
    {notice && <p role="status" className="text-cyan-200">{notice}</p>}
    </section>
    <div className="grid gap-3 xl:grid-cols-2">
      <section aria-label="Recorded cameras" className="min-w-0 space-y-2 rounded-xl border border-slate-800 bg-slate-900/50 p-3">
        <h3 className="text-sm font-semibold text-white">Recorded cameras</h3>
        {cameras.length > 0 ? <div className="flex flex-wrap gap-x-3 gap-y-2 text-xs text-slate-300">{cameras.map((camera) =>
          <label key={camera} className="inline-flex items-center gap-1.5">
            <input type="checkbox" checked={!hiddenCameras.includes(camera)}
              onChange={() => setHiddenCameras((current) => current.includes(camera) ? current.filter((item) => item !== camera) : [...current, camera])} />
            {cameraLabel(camera)}
          </label>)}</div> : <p className="text-xs text-slate-400">This episode has no supported camera streams.</p>}
        {cameras.length > 0 && visibleCameras.length === 0 && <p className="text-xs text-slate-400">Select a camera to show it here.</p>}
      <div className={visibleCameras.length > 1 ? "grid gap-2 sm:grid-cols-2" : "grid gap-2"}>{visibleCameras.map((camera) => {
        const source = session ? `/api/mcap/reviews/${timeline.episode.id}/streams/${camera}?playback_id=${encodeURIComponent(session.id)}` : `/api/mcap/reviews/${timeline.episode.id}/frames/${camera}?seconds=${seconds}`;
        return <CameraPanel key={camera} camera={camera} source={source} still={!session} />;
      })}</div>
      </section>
      <section aria-label="Recorded follower pose" className="min-w-0 space-y-2 rounded-xl border border-slate-800 bg-slate-900/50 p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-white">Follower pose</h3>
          <span className="font-mono text-xs text-slate-400">{point?.seconds === undefined ? "Awaiting first encoder sample" : `Sample at ${point.seconds.toFixed(3)} s`}</span>
        </div>
        <RecordedTwin fitArm d405Mount={d405Mount} observation={point?.observation} action={point?.action} mode="recorded playback" sourceLabel="Recorded follower encoders" className="h-72 rounded-lg xl:h-80" />
        <p className="text-xs text-slate-400">{d405Mount ? "Recorded encoder pose with the Model 02 D405 mount." : "Recorded encoder pose on the stock SO-101 model."}</p>
      </section>
    </div>
    <p className="text-xs text-slate-400">{timeline.sample_count.toLocaleString()} recorded control samples · {timeline.measured_control_hz.toFixed(2)} Hz · max gap {(timeline.max_control_gap_seconds * 1000).toFixed(1)} ms.
      {timeline.display_sample_count < timeline.sample_count ? ` Pose and charts use ${timeline.display_sample_count.toLocaleString()} retained samples.` : ""}
      {" "}Paused previews use the nearest frame within 500 ms. Video playback follows recorded timestamps.</p>
    <div className="grid gap-3 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
      <section aria-label="Joint and timing plots" className="min-w-0 rounded-xl border border-slate-800 bg-slate-900/50 p-3">
        <TraceChart ticks={timeline.ticks} duration={timeline.duration_seconds} seconds={seconds} onSeek={seek} />
      </section>
      <section aria-label="Recorded joint values" className="min-w-0 rounded-xl border border-slate-800 bg-slate-900/50 p-3">
        <JointTable tick={point} profile={timeline.profile} />
      </section>
    </div>
    <Tabs label="Recorded evidence" tabs={[
      { id: "fields", label: "MCAP topics", panel: <RecordedTopic timeline={timeline} position={snapshotPosition(seconds, Boolean(session))} tick={point} /> },
      { id: "review", label: "Quality report", panel: <QualityReport review={review} /> },
      { id: "profile", label: "Motor profile", panel: <pre className="max-h-80 overflow-auto rounded bg-slate-950 p-3 text-xs">{profileText}</pre> },
    ]} />
  </div>;
});

/**
 * A saved episode still open for review: pending, or recorded before review
 * decisions existed (build 0001 episodes carry none).
 */
export function awaitingReview(episode?: McapEpisode) {
  return episode?.status === "saved" && (episode.review_decision == null || episode.review_decision === "pending");
}


function canPlay(item?: McapReviewItem) {
  return Boolean(item?.recording_available && item.episode.ended_at_ns);
}

export function RecordedInspection({ episodeId, onEpisodeChange }: { episodeId?: string; onEpisodeChange?: (id: string) => void } = {}) {
  const { status, statusStale } = useSafety();
  const idle = Boolean(status && status.mode === "idle" && !statusStale);
  // Motion known from the last status removes the player. A status poll that
  // only goes stale keeps a loaded player mounted with its controls as they
  // were; loading a recording still waits for a fresh idle status.
  const moving = !status || status.mode !== "idle";
  const catalog = usePolling(getMcapReviews, 5000);
  const [ownSelection, setOwnSelection] = useState("");
  const selected = episodeId ?? ownSelection;
  const recording = catalog.data?.recordings.find((item) => item.episode.id === selected);
  const playable = canPlay(recording);
  const [loaded, setLoaded] = useState<string | null>(null);
  const timeline = usePolling(() => getMcapTimeline(selected), 0, { enabled: idle && playable && loaded !== selected, key: selected });
  if (timeline.data && loaded !== selected) setLoaded(selected);
  const showPlayer = playable && !moving && timeline.data !== null;
  // The catalog poll returns a fresh review object every 5 s; hand the player
  // a new one only when its content changes.
  const reviewText = JSON.stringify(recording?.review ?? null);
  const [stableReview, setStableReview] = useState<{ text: string; review: unknown }>({ text: reviewText, review: recording?.review });
  if (stableReview.text !== reviewText) setStableReview({ text: reviewText, review: recording?.review });
  const latest = catalog.data?.recordings.find(canPlay);
  const select = onEpisodeChange ?? setOwnSelection;
  const [reviewBusy, setReviewBusy] = useState(false);
  const [reviewError, setReviewError] = useState<string | null>(null);
  const submitReview = async (episode: McapEpisode, review: McapEpisodeReview) => {
    setReviewBusy(true); setReviewError(null);
    try {
      const updated = await reviewMcapEpisode(episode.id, review);
      const current = catalog.data;
      if (current) catalog.mutate({ ...current, recordings: current.recordings.map((item) => item.episode.id === updated.id ? { ...item, episode: updated } : item) });
    } catch (caught) { setReviewError(errorMessage(caught)); }
    finally { setReviewBusy(false); catalog.refresh(); }
  };
  return <div className="grid items-start gap-4 xl:grid-cols-[minmax(14rem,18rem)_minmax(0,1fr)]">
    <section aria-label="Episode log" className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/60 p-3">
      <h2 className="text-sm font-semibold">Episode log</h2>
      {latest && <Button variant="secondary" onClick={() => select(latest.episode.id)}>Open latest recording</Button>}
      {catalog.loading && <p role="status" className="text-sm text-slate-300">Loading episodes…</p>}
      {catalog.data?.recordings.length === 0 && <p className="text-sm text-slate-300">Your first episode will appear here.</p>}
      <ul className="max-h-72 space-y-2 overflow-y-auto text-xs xl:max-h-[65vh]">
        {catalog.data?.recordings.map((item) => {
          const { episode } = item;
          const row = <>
            <span className="flex justify-between gap-2"><span className="font-mono">{episode.id.slice(0, 8)}</span><span className="min-w-0 break-words text-right text-slate-300">{episodeLabelText(episode)}</span></span>
            <span className="mt-1 block break-words text-slate-200">{episode.task || "Untitled"}</span>
          </>;
          return <li key={episode.id}>
            {canPlay(item) ? <button type="button" aria-pressed={selected === episode.id} onClick={() => select(episode.id)}
              className={`w-full rounded-lg border p-2 text-left focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-cyan-300 ${selected === episode.id ? "border-cyan-400/50 bg-cyan-400/10 text-cyan-200" : "border-slate-800 bg-slate-950 text-cyan-300 hover:border-slate-500"}`}>{row}</button>
              : <div className="rounded-lg border border-slate-800 p-2 text-slate-400">{row}<p className="mt-1">No finalized MCAP</p></div>}
          </li>;
        })}
      </ul>
    </section>
    <div className="min-w-0 space-y-4" aria-label="Episode playback">
      {(catalog.error || timeline.error) && <p role="alert" className="text-amber-200">{catalog.error?.message ?? timeline.error?.message}</p>}
      {moving && <p className="text-amber-200">Stop motion before loading or playing a recording. Live inspection remains available.</p>}
      {!moving && statusStale && <p role="status" className="text-xs text-amber-200">Robot status is stale. A loaded recording stays open; loading another waits for a fresh idle status.</p>}
      {recording && awaitingReview(recording.episode) && <EpisodeReview key={`review:${recording.episode.id}`} episode={recording.episode} busy={reviewBusy} sobrainLink={false}
        onReview={(review) => void submitReview(recording.episode, review)} />}
      {reviewError && <p role="alert" className="text-sm text-rose-300">{reviewError}</p>}
      {catalog.data && selected && !playable && <p role="status" className="text-sm text-amber-200">This episode has no available finalized MCAP. Choose another recording.</p>}
      {idle && !selected && latest && <p className="text-sm text-slate-300">Choose an episode to play.</p>}
      {idle && playable && timeline.loading && <p role="status">Reading the finalized MCAP index and control samples…</p>}
      {showPlayer && timeline.data && <RecordedPlayer key={selected} timeline={timeline.data} review={stableReview.review} />}
    </div>
  </div>;
}

export default function InspectionWorkspace({ initialTab = "live" }: { initialTab?: "live" | "recordings" }) {
  const navigate = useNavigate();
  const { status } = useSafety();
  const [referenceArm, setReferenceArm] = useState<"follower" | "leader">("follower");
  return <Tabs label="Inspection workspace" defaultSelected={initialTab} tabs={[
    { id: "live", label: "Live data", panel: <LiveInspection /> },
    { id: "recordings", label: "Recorded episodes", panel: <RecordedInspection /> },
    { id: "cameras", label: "Camera settings", panel: <CameraTuning /> },
    { id: "reference", label: "Home & reference checks", panel: <div className="space-y-4"><p className="text-sm text-slate-300">Check the installed encoder reference with the arm supported and torque off. The check reads every joint and compares installed offsets and ranges; it never searches for mechanical end stops or rewrites calibration. Confirm the physical pose and direction before powered motion.</p><label>Arm <select aria-label="Reference arm" value={referenceArm} onChange={event => setReferenceArm(event.target.value as "follower" | "leader")} className="rounded bg-slate-800 p-2"><option value="follower">Follower</option><option value="leader">Leader</option></select></label><CalibrationPoseView key={referenceArm} arm={referenceArm} initiallyOpen inProgress={status?.mode !== "idle"} controllerActive={status?.mode !== "idle"} onJoint={joint => navigate(`/calibration?arm=${referenceArm}&joint=${joint}`)} /><p className="text-sm text-slate-300">Home in the operator controls returns to the saved rest/home pose with the existing speed limit and stop supervision, then verifies torque off. A home pose is a reference inside the operating range, not proof that a joint can safely search its limits. Failed joint checks require a supported manual sweep and reviewed calibration before reuse.</p></div> },
  ]} />;
}
