import type { McapEpisode } from "../api";

/**
 * Before build 0005 the automatic reviewer posted through the operator's review
 * with this reason prefix; such a decision is the reviewer's, not the
 * operator's. Mirrors ``episode_labels`` in src/so101/data/mcap_export.py.
 */
export const AUTO_REVIEW_PREFIX = "auto-review";

export interface EpisodeLabels {
  /** The operator's decision; null when the operator has not decided. */
  operator: McapEpisode["review_decision"] | null;
  /** The automatic reviewer's decision and reason; null when none ran. */
  auto: { decision: string; reason: string } | null;
}

export function episodeLabels(episode: McapEpisode): EpisodeLabels {
  const stored = episode.auto_review ?? null;
  let operator = episode.review_decision ?? null;
  let auto: EpisodeLabels["auto"] = stored?.decision ? { decision: stored.decision, reason: (stored.reason ?? "").trim() } : null;
  const reason = episode.review_reason ?? "";
  if (reason.startsWith(AUTO_REVIEW_PREFIX)) {
    if (!auto && operator) auto = { decision: operator, reason: reason.trim() };
    operator = null;
  }
  return { operator, auto };
}

const AUTO_NAMES: Record<string, string> = { accepted: "accepted", declined: "declined", needs_human: "needs a human" };

/** "Operator: accepted", plus " · Auto: declined (reason)" when a reviewer ran. */
export function episodeLabelText(episode: McapEpisode): string {
  const { operator, auto } = episodeLabels(episode);
  const operatorText = operator === "pending" ? "Awaiting review"
    : operator ? operator
    : episode.status === "saved" ? "Not reviewed" : episode.status;
  if (!auto) return `Operator: ${operatorText}`;
  const autoReason = auto.reason ? ` (${auto.reason})` : "";
  return `Operator: ${operatorText} · Auto: ${AUTO_NAMES[auto.decision] ?? auto.decision}${autoReason}`;
}
