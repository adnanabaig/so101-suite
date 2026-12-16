import { useEffect, useRef, useState, type MouseEvent } from "react";
import { Link } from "react-router-dom";
import type { McapEpisode, McapEpisodeReview } from "../api";
import Button from "./Button";
import { KeyHint } from "./shortcuts/ShortcutsDialog";
import { pressIfEnabled, TELEOP_KEYS, UNSURE_REASON, useActionKeys } from "./shortcuts/useActionKeys";

// The operator removed the review checklist (2026-12-11): Accept is one
// action and stands for all three criteria the server records.
const ACCEPTED = { task_complete: true, views_usable: true, motion_usable: true } as const;
const NOT_ACCEPTED = { task_complete: false, views_usable: false, motion_usable: false } as const;

/** Reason sent when the operator declines with a right-click in the review area. */
export const RIGHT_CLICK_REASON = "operator declined (right-click)";
const INTERACTIVE = "button, input, textarea, select, a, label";

function withNote(base: string, note: string) {
  const trimmed = note.trim();
  return trimmed ? `${base}: ${trimmed}`.slice(0, 1000) : base;
}

function plainClick(event: MouseEvent<HTMLElement>) {
  if (event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return false;
  const target = event.target;
  // Clicks on the note, buttons and links are theirs, not a decision.
  return !(target instanceof Element && target.closest(INTERACTIVE) && event.currentTarget.contains(target.closest(INTERACTIVE)));
}

/**
 * Review controls for one saved episode. SoTeleop binds the C, V and B keys
 * (`shortcuts`) and makes the whole panel a mouse zone (`mouseZone`): a plain
 * left-click accepts, a plain right-click
 * declines. SoBrain shows the same controls without keys, zone or the link
 * back to itself (`sobrainLink={false}`).
 */
export default function EpisodeReview({ episode, busy, onReview, shortcuts = false, sobrainLink = true, mouseZone = false }: {
  episode: McapEpisode;
  busy: boolean;
  onReview: (review: McapEpisodeReview) => void;
  shortcuts?: boolean;
  sobrainLink?: boolean;
  mouseZone?: boolean;
}) {
  const [reason, setReason] = useState("");
  const acceptButton = useRef<HTMLButtonElement>(null);
  const declineButton = useRef<HTMLButtonElement>(null);
  const unsureButton = useRef<HTMLButtonElement>(null);
  // One decision at a time: a double click, or a click racing the busy flag,
  // submits once. Cleared when the parent reports the request settled.
  const inFlight = useRef(false);
  useEffect(() => { if (!busy) inFlight.current = false; }, [busy]);
  const submit = (review: McapEpisodeReview) => {
    if (busy || inFlight.current) return;
    inFlight.current = true;
    onReview(review);
  };
  // C, V and B press the real buttons, so their disabled state applies.
  useActionKeys({
    [TELEOP_KEYS.accept]: () => pressIfEnabled(acceptButton),
    [TELEOP_KEYS.decline]: () => pressIfEnabled(declineButton),
    [TELEOP_KEYS.unsure]: () => pressIfEnabled(unsureButton),
  }, shortcuts);
  const hint = (key: string) => shortcuts ? <KeyHint>{key}</KeyHint> : null;
  const zone = mouseZone ? {
    onClick: (event: MouseEvent<HTMLFieldSetElement>) => {
      if (event.button !== 0 || !plainClick(event)) return;
      submit({ ...ACCEPTED, reason, decision: "accepted" });
    },
    onContextMenu: (event: MouseEvent<HTMLFieldSetElement>) => {
      if (!plainClick(event)) return;
      event.preventDefault();
      submit({ ...NOT_ACCEPTED, reason: withNote(RIGHT_CLICK_REASON, reason), decision: "declined" });
    },
  } : {};
  return <fieldset disabled={busy} data-testid={mouseZone ? "review-click-zone" : undefined} {...zone}
    className={`space-y-3 rounded-lg border p-3 ${mouseZone ? "min-h-48 cursor-pointer border-2 border-cyan-500/60 bg-cyan-400/[0.04] p-4 hover:bg-cyan-400/[0.08]" : "border-cyan-700/50"}`}>
    <legend className="px-1 text-sm font-semibold text-white">Review saved episode</legend>
    {mouseZone && <div className="space-y-1 rounded-lg border border-cyan-500/30 bg-slate-950/40 p-3 text-center">
      <p className="text-base font-semibold text-white">Left-click: Accept · Right-click: Decline</p>
      <p className="text-xs text-slate-300">Click anywhere in this panel outside the controls.</p>
    </div>}
    {sobrainLink && <Link className="text-xs font-semibold text-cyan-300 underline" to={`/episodes?episode=${encodeURIComponent(episode.id)}`}>
      Open {episode.task || "episode"} in SoBrain
    </Link>}
    <label className="block text-xs text-slate-400">Review note (optional)
      <input value={reason} onChange={(event) => setReason(event.target.value)} maxLength={1000}
        className="mt-1 block w-full rounded-lg border border-slate-700 bg-slate-950 px-2 py-2 text-white" />
    </label>
    <div className="flex flex-wrap gap-2">
      <Button ref={acceptButton} aria-keyshortcuts={shortcuts ? TELEOP_KEYS.accept : undefined} disabled={busy} onClick={() => submit({ ...ACCEPTED, reason, decision: "accepted" })}>Accept episode{hint(TELEOP_KEYS.accept)}</Button>
      <Button ref={declineButton} aria-keyshortcuts={shortcuts ? TELEOP_KEYS.decline : undefined} variant="secondary" disabled={busy} onClick={() => submit({ ...NOT_ACCEPTED, reason, decision: "declined" })}>Decline episode{hint(TELEOP_KEYS.decline)}</Button>
      <Button ref={unsureButton} aria-keyshortcuts={shortcuts ? TELEOP_KEYS.unsure : undefined} variant="secondary" disabled={busy}
        onClick={() => submit({ ...NOT_ACCEPTED, reason: withNote(UNSURE_REASON, reason), decision: "declined" })}>
        Not sure{hint(TELEOP_KEYS.unsure)}
      </Button>
    </div>
    <p className="text-[11px] text-muted">Not sure declines the take with the reason &ldquo;{UNSURE_REASON}&rdquo;, so it stays out of training.</p>
  </fieldset>;
}
