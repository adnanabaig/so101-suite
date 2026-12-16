import { describe, expect, test } from "vitest";
import type { McapEpisode } from "../api";
import { episodeLabels, episodeLabelText } from "./episodeLabels";

const saved = (extra: Partial<McapEpisode> = {}): McapEpisode =>
  ({ id: "a".repeat(32), task: "tuning", source: "leader_teleop", started_at_ns: 1, status: "saved", ...extra });

describe("episodeLabels", () => {
  test("the operator's decision and the automatic label stay apart", () => {
    const episode = saved({
      review_decision: "accepted",
      auto_review: { decision: "declined", reason: "gripper never closed", verifier: "scripts/auto_review_mcap.py", reviewed_at_ns: 5 },
    });
    expect(episodeLabels(episode)).toEqual({ operator: "accepted", auto: { decision: "declined", reason: "gripper never closed" } });
    expect(episodeLabelText(episode)).toBe("Operator: accepted · Auto: declined (gripper never closed)");
  });

  test("an automatic label never fills the operator's decision", () => {
    const episode = saved({ review_decision: "pending", auto_review: { decision: "accepted", reason: "" } });
    expect(episodeLabelText(episode)).toBe("Operator: Awaiting review · Auto: accepted");
    expect(episodeLabelText(saved({ auto_review: { decision: "needs_human", reason: "occluded wrist view" } })))
      .toBe("Operator: Not reviewed · Auto: needs a human (occluded wrist view)");
  });

  test("a pre-0005 auto-review stored in the operator's fields counts as automatic", () => {
    const episode = saved({ review_decision: "accepted", review_reason: "auto-review: clean grasp" });
    expect(episodeLabels(episode)).toEqual({ operator: null, auto: { decision: "accepted", reason: "auto-review: clean grasp" } });
    expect(episodeLabelText(episode)).toBe("Operator: Not reviewed · Auto: accepted (auto-review: clean grasp)");
  });

  test("a newer auto_review label wins over a legacy one", () => {
    const episode = saved({ review_decision: "accepted", review_reason: "auto-review: old", auto_review: { decision: "declined", reason: "new run" } });
    expect(episodeLabels(episode)).toEqual({ operator: null, auto: { decision: "declined", reason: "new run" } });
  });

  test("without an automatic label only the operator's state shows", () => {
    expect(episodeLabelText(saved())).toBe("Operator: Not reviewed");
    expect(episodeLabelText(saved({ review_decision: "declined", review_reason: "gripper slipped" }))).toBe("Operator: declined");
    expect(episodeLabelText(saved({ status: "interrupted" }))).toBe("Operator: interrupted");
  });
});
