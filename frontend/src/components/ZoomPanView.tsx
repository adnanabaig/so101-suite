import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";

export const MIN_ZOOM = 1;
export const MAX_ZOOM = 8;
const WHEEL_STEP = 1.15;
const KEY_STEP = 1.25;

export interface View { zoom: number; x: number; y: number }
export const IDENTITY: View = { zoom: 1, x: 0, y: 0 };

/** Keep the zoomed content covering the frame: no empty margin can be panned into view. */
export function clampView(view: View, width: number, height: number): View {
  const zoom = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, view.zoom));
  if (zoom === MIN_ZOOM) return IDENTITY;
  const maxX = (width * (zoom - 1)) / 2;
  const maxY = (height * (zoom - 1)) / 2;
  return {
    zoom,
    x: Math.min(maxX, Math.max(-maxX, view.x)),
    y: Math.min(maxY, Math.max(-maxY, view.y)),
  };
}

/**
 * Zoom about a point given relative to the frame centre, so the pixel under the
 * cursor stays under the cursor.
 */
export function zoomAbout(view: View, factor: number, px: number, py: number, width: number, height: number): View {
  const zoom = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, view.zoom * factor));
  const ratio = zoom / view.zoom;
  return clampView({ zoom, x: px - (px - view.x) * ratio, y: py - (py - view.y) * ratio }, width, height);
}

/**
 * Wheel to zoom about the cursor, drag to pan, double-click or 0 to reset.
 * With focus, + and - zoom about the centre. Display only: the stream and its
 * recording are unchanged.
 */
export default function ZoomPanView({ label, children }: { label: string; children: ReactNode }) {
  const frameRef = useRef<HTMLDivElement>(null);
  const [view, setView] = useState<View>(IDENTITY);
  const drag = useRef<{ id: number; x: number; y: number; start: View } | null>(null);
  const [dragging, setDragging] = useState(false);

  const size = useCallback(() => {
    const rect = frameRef.current?.getBoundingClientRect();
    return { rect, width: rect?.width ?? 0, height: rect?.height ?? 0 };
  }, []);

  // React registers wheel listeners as passive; this one must cancel page scroll.
  useEffect(() => {
    const frame = frameRef.current;
    if (!frame) return;
    const onWheel = (event: WheelEvent) => {
      if (event.deltaY === 0) return;
      event.preventDefault();
      const { rect, width, height } = size();
      const px = rect ? event.clientX - rect.left - width / 2 : 0;
      const py = rect ? event.clientY - rect.top - height / 2 : 0;
      const factor = event.deltaY < 0 ? WHEEL_STEP : 1 / WHEEL_STEP;
      setView((current) => zoomAbout(current, factor, px, py, width, height));
    };
    frame.addEventListener("wheel", onWheel, { passive: false });
    return () => frame.removeEventListener("wheel", onWheel);
  }, [size]);

  const zoomed = view.zoom > MIN_ZOOM;
  return <div
    ref={frameRef}
    role="group"
    aria-label={`${label} view, zoom ${view.zoom.toFixed(1)}×`}
    aria-roledescription="zoomable camera view"
    tabIndex={0}
    data-testid="zoom-pan-view"
    data-zoom={view.zoom.toFixed(2)}
    className={`relative flex min-h-0 flex-1 flex-col overflow-hidden outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 ${zoomed ? (dragging ? "cursor-grabbing" : "cursor-grab") : "cursor-zoom-in"}`}
    style={{ touchAction: "none" }}
    onPointerDown={(event) => {
      if (!zoomed || event.button !== 0) return;
      drag.current = { id: event.pointerId, x: event.clientX, y: event.clientY, start: view };
      event.currentTarget.setPointerCapture?.(event.pointerId);
      setDragging(true);
    }}
    onPointerMove={(event) => {
      const active = drag.current;
      if (!active || active.id !== event.pointerId) return;
      const { width, height } = size();
      setView(clampView({ ...active.start, x: active.start.x + event.clientX - active.x, y: active.start.y + event.clientY - active.y }, width, height));
    }}
    onPointerUp={(event) => {
      if (drag.current?.id !== event.pointerId) return;
      drag.current = null;
      setDragging(false);
    }}
    onPointerCancel={() => { drag.current = null; setDragging(false); }}
    onDoubleClick={() => setView(IDENTITY)}
    onDragStart={(event) => event.preventDefault()}
    onKeyDown={(event) => {
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      const { width, height } = size();
      if (event.key === "+" || event.key === "=") setView((current) => zoomAbout(current, KEY_STEP, 0, 0, width, height));
      else if (event.key === "-" || event.key === "_") setView((current) => zoomAbout(current, 1 / KEY_STEP, 0, 0, width, height));
      else if (event.key === "0") setView(IDENTITY);
      else return;
      event.preventDefault();
    }}
  >
    <div
      className="flex min-h-0 flex-1 flex-col"
      style={zoomed ? { transform: `translate(${view.x}px, ${view.y}px) scale(${view.zoom})`, transformOrigin: "center center" } : undefined}
    >
      {children}
    </div>
    {zoomed && <button
      type="button"
      onPointerDown={(event) => event.stopPropagation()}
      onClick={() => setView(IDENTITY)}
      className="absolute bottom-1 right-1 rounded bg-slate-950/80 px-1.5 py-0.5 text-[10px] text-slate-200 hover:bg-slate-800 focus-visible:outline focus-visible:outline-2 focus-visible:outline-cyan-400"
    >
      {view.zoom.toFixed(1)}× · Reset
    </button>}
  </div>;
}
