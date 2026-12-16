/*
 * CV lab: toggle camera sources (colour and depth) and OpenCV pipelines and
 * watch each combination live, with its frame rate, processing time, frame
 * age and detections. Observation only: the server reads relay frames and
 * never the motor bus, and it caps concurrent streams and their rate.
 */
import { useEffect, useRef, useState } from "react";
import { cvFrameUrl, getCvSources, getCvStats, type CvKind, type CvPipeline, type CvSource, type CvStreamStats } from "../api";
import { usePolling } from "../hooks/usePolling";
import Button from "./Button";
import MotorVisionPanel from "./MotorVisionPanel";

const KIND_LABEL: Record<CvKind, string> = { color: "Colour", depth: "Depth" };
const FPS_CHOICES = [5, 10, 15];

export interface CvTile { source: CvSource; kind: CvKind; pipeline: CvPipeline }

/** Every enabled source and kind crossed with every enabled pipeline that applies to it. */
export function cvTiles(sources: CvSource[], pipelines: CvPipeline[], feeds: string[], selected: string[], limit: number): CvTile[] {
  const tiles: CvTile[] = [];
  for (const feed of feeds) {
    const [id, kind] = feed.split(":") as [string, CvKind];
    const source = sources.find((entry) => entry.id === id);
    if (!source) continue;
    for (const pipeline of pipelines) {
      if (selected.includes(pipeline.id) && pipeline.kinds.includes(kind)) tiles.push({ source, kind, pipeline });
    }
  }
  return tiles.slice(0, limit);
}

function formatMetric(key: string, value: unknown): string {
  if (Array.isArray(value)) return `${key.replace(/_/g, " ")} ${value.length ? value.join(", ") : "none"}`;
  if (typeof value === "number") return `${key.replace(/_pct$/, " %").replace(/_mm$/, " mm").replace(/_/g, " ")} ${value}`;
  return `${key.replace(/_/g, " ")} ${String(value)}`;
}

function TileStats({ stats }: { stats?: CvStreamStats }) {
  if (!stats) return <p className="text-slate-400">Starting…</p>;
  if (stats.error) return <p role="alert" className="text-rose-300">{stats.error}</p>;
  return <div className="space-y-0.5">
    <p className="tabular-nums text-slate-300">
      <span className={stats.fps > 0 ? "text-emerald-300" : "text-amber-200"}>{stats.fps.toFixed(1)} fps</span>
      {" · "}process {stats.process_ms.toFixed(0)} ms · fetch {stats.fetch_ms.toFixed(0)} ms
      {stats.age_ms !== null && ` · age ${stats.age_ms.toFixed(0)} ms`}
    </p>
    {Object.keys(stats.metrics).length > 0 && <p className="truncate text-slate-400">
      {Object.entries(stats.metrics).map(([key, value]) => formatMetric(key, value)).join(" · ")}
    </p>}
  </div>;
}

/**
 * One live view. It asks for the next frame only after the last one loaded,
 * so a view never holds a connection open (the page keeps its connections
 * for Halt, E-stop and status) and a slow pipeline slows only itself.
 */
function CvFrame({ source, kind, pipeline, fps, alt }: { source: string; kind: CvKind; pipeline: string; fps: number; alt: string }) {
  const [n, setN] = useState(0);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const requested = useRef(0);
  useEffect(() => () => { if (timer.current !== null) clearTimeout(timer.current); }, []);
  const next = (delay: number) => {
    if (timer.current !== null) clearTimeout(timer.current);
    timer.current = setTimeout(() => { requested.current = performance.now(); setN((value) => value + 1); }, delay);
  };
  return <img src={cvFrameUrl(source, kind, pipeline, n)} alt={alt} className="aspect-video w-full bg-black object-contain"
    onLoad={() => next(Math.max(0, 1000 / fps - (performance.now() - requested.current)))}
    onError={() => next(1000)} />;
}

function Toggle({ pressed, disabled, title, onClick, children }: { pressed: boolean; disabled?: boolean; title?: string; onClick: () => void; children: React.ReactNode }) {
  return <button type="button" aria-pressed={pressed} disabled={disabled} title={title} onClick={onClick}
    className={`h-7 rounded-md border px-2 text-xs font-semibold transition focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-cyan-400 disabled:cursor-not-allowed disabled:opacity-40 ${pressed ? "border-cyan-500 bg-cyan-500/15 text-cyan-200" : "border-slate-700 bg-slate-900 text-slate-300 hover:bg-slate-800"}`}>
    {children}
  </button>;
}

export default function CvLab() {
  const catalog = usePolling(getCvSources, 5000);
  const stats = usePolling(getCvStats, 1000);
  const [feeds, setFeeds] = useState<string[] | null>(null);
  const [selected, setSelected] = useState<string[]>(["raw"]);
  const [fps, setFps] = useState(10);
  const [tracker, setTracker] = useState(false);

  const sources = catalog.data?.sources ?? [];
  const pipelines = catalog.data?.pipelines ?? [];
  const limit = catalog.data?.max_streams ?? 6;
  // Until the operator picks, show the first live camera's colour feed.
  const defaultFeed = sources.find((source) => source.live && source.id !== "synthetic") ?? sources.find((source) => source.live);
  const activeFeeds = feeds ?? (defaultFeed ? [`${defaultFeed.id}:color`] : []);
  const toggle = (list: string[], value: string) => list.includes(value) ? list.filter((item) => item !== value) : [...list, value];
  const all = cvTiles(sources, pipelines, activeFeeds, selected, Number.POSITIVE_INFINITY);
  const tiles = all.slice(0, limit);

  return <div className="space-y-4 text-xs">
    <section aria-label="Sources" className="space-y-2">
      <h3 className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">Sources</h3>
      {catalog.error && !catalog.data && <p role="alert" className="text-rose-300">CV lab unavailable: {catalog.error.message}</p>}
      <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
        {sources.map((source) => <div key={source.id} data-testid={`cv-source-${source.id}`} className="flex items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/60 px-2 py-1.5">
          <div className="min-w-0">
            <p className="truncate font-semibold text-slate-200">{source.label}</p>
            <p className={source.live ? "text-emerald-300" : "text-muted"}>{source.live ? `Live${source.fps ? ` · ${Number(source.fps).toFixed(1)} fps` : ""}` : "Offline"}</p>
          </div>
          <div className="flex shrink-0 gap-1">
            {(["color", "depth"] as CvKind[]).map((kind) => {
              const feed = `${source.id}:${kind}`;
              const unavailable = !source.live || (kind === "depth" && !source.depth_enabled);
              return <Toggle key={kind} pressed={activeFeeds.includes(feed)} disabled={unavailable && !activeFeeds.includes(feed)}
                title={kind === "depth" && !source.depth_enabled ? "Depth is off on this relay (SO101_RELAY_DEPTH)" : !source.live ? "Camera offline" : undefined}
                onClick={() => setFeeds(toggle(activeFeeds, feed))}>{KIND_LABEL[kind]}</Toggle>;
            })}
          </div>
        </div>)}
      </div>
    </section>

    <section aria-label="Pipelines" className="flex flex-wrap items-center gap-1.5">
      <h3 className="mr-1 text-[11px] font-semibold uppercase tracking-wide text-slate-400">Pipelines</h3>
      {pipelines.map((pipeline) => <Toggle key={pipeline.id} pressed={selected.includes(pipeline.id)}
        onClick={() => setSelected(toggle(selected, pipeline.id))}>{pipeline.label}</Toggle>)}
      <label className="ml-auto flex items-center gap-1.5 text-slate-400">Rate
        <select value={fps} onChange={(event) => setFps(Number(event.target.value))}
          className="rounded border border-slate-700 bg-slate-950 px-1.5 py-1 text-slate-200">
          {FPS_CHOICES.map((choice) => <option key={choice} value={choice}>{choice} fps</option>)}
        </select>
      </label>
    </section>

    {all.length > tiles.length && <p className="text-amber-200">Showing {tiles.length} of {all.length} streams; the server runs at most {limit} at once to protect Thor's CPU.</p>}
    {tiles.length === 0 ? <p className="rounded-lg border border-dashed border-slate-700 p-6 text-center text-slate-400">Turn on a source and at least one pipeline that applies to it.</p>
      : <div className="grid gap-3 md:grid-cols-2 2xl:grid-cols-3">
        {tiles.map(({ source, kind, pipeline }) => {
          const key = `${source.id}:${kind}:${pipeline.id}`;
          return <figure key={key} className="overflow-hidden rounded-lg border border-slate-800 bg-slate-950" data-testid="cv-tile">
            <CvFrame source={source.id} kind={kind} pipeline={pipeline.id} fps={fps}
              alt={`${source.label} ${KIND_LABEL[kind].toLowerCase()} · ${pipeline.label}`} />
            <figcaption className="space-y-0.5 p-2">
              <p className="font-semibold text-slate-200">{source.label} · {KIND_LABEL[kind]} · {pipeline.label}</p>
              <TileStats stats={stats.data?.streams[key]} />
            </figcaption>
          </figure>;
        })}
      </div>}

    <section aria-label="Background tag tracker" className="space-y-2 border-t border-slate-800 pt-3">
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="secondary" onClick={() => setTracker(!tracker)}>{tracker ? "Hide background tag tracker" : "Background tag tracker"}</Button>
        <a className="text-cyan-300 underline" href="/api/mcap/vision/tags.png" target="_blank" rel="noreferrer">Printable motor tags</a>
      </div>
      {tracker && <MotorVisionPanel />}
    </section>
  </div>;
}
