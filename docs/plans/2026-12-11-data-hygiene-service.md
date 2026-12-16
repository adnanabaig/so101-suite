# Offline Data-Hygiene & Visual Task-Verification Service

**Status:** Draft design spec (no `src/` edits yet; schema fields owned by `mcap_sessions.py` / `mcap_export.py`)
**Date:** 2026-12-11
**Prototype already in tree:** `scripts/auto_review_mcap.py` + `tests/test_auto_review_mcap.py`

## 1. Goal

Promote offline MCAP auto-review from a one-off script into a deterministic, auditable **Data-Hygiene & Task-Verification Service** in the training data pipeline so that only clean, synchronized, task-successful demonstrations reach `LeRobotDataset` training runs—without requiring manual review of every episode and without ever touching live robot control.

## 2. Non-Negotiable Boundaries

1. **Strictly offline, post-save, read-only on recordings:** Operates only on finalized `.mcap` segments (`status == "saved"`). Never opens serial/motor buses, never acquires `RobotManager` leases, and never runs inside the 30 Hz live control loop.
2. **Honest provenance (`review_source` / `outcome_source`):** Automated decisions must never be labeled `"human"`. Every decision carries explicit provenance fields (schema owned in `src/so101/services/mcap_sessions.py` and propagated by `src/so101/data/mcap_export.py` into `so101_outcomes.json` and `so101_export.json`):
   - `review_source`: `"human"` | `"auto_review"`
   - `verifier_version`: semver or git commit + gate config digest
   - `hygiene_report`: structured per-gate pass/fail metrics
   - `outcome_source` in `so101_outcomes.json`: `"human"` for human-accepted episodes, `"auto_review"` for bot-accepted episodes.
3. **Local-first; external VLM Tier 2 is optional and OFF by default:** Sending recorded camera frames to any outside model API requires explicit opt-in configuration and operator approval for that data path. All default pipeline gates execute 100% locally on Thor/G15.
4. **Dry-run safe and one-shot review compatible:** Grading produces a persisted JSON report first; posting decisions through `POST /api/mcap/episodes/review` is explicit (`--apply` or configured worker policy) and never overwrites an existing human decision.

## 3. Four-Stage Hygiene Pipeline

Each finalized episode runs through four ordered fail-fast stages:

| Stage | Execution | What It Checks | Real Failures Caught |
|---|---|---|---|
| **1. Stream & Sync Integrity** | Deterministic (local) | Reuses `mcap_export.py` `read_episode_streams` + `align_episode`: `<= 50 ms` frame/pair skew, `<= 100 ms` control gap, `<= 3 s` preroll, `<= 0.5 s` postroll, zero conflicting duplicates, `table` + `wrist` cameras live. | `#37` (`218.8 ms` control gap), `#61` (`56.2 ms` pair skew), `#74` (`59.7 ms` skew) |
| **2. Kinematics & Control Hygiene** | Deterministic (local) | Duration band (`5–30 s` default, per-task configurable), gripper actuation span (`>= 10`), start-pose / start-gripper sanity (catches mid-reach starts), SafetyGuard clipping (`max |desired_action - action|`), and `/robot/health` thermal/voltage/overload flags. | `#33` (`1.8 s`), `#35` (`grip_span=8.1`), `#85` (`32.9 s`), `#87` (`1.5 s`), `#92` (`53.4 s` mid-reach) |
| **3. Camera & Image Quality** | Local CV (`realsense` + `d405`) | Grayscale luma range (`40..225`) and mid-episode luma drift (`<= 25`), wrist `d405` Laplacian variance sharpness floor (catches `33 ms` motion blur), and optional policy-ROI intrusion check (operator hand / leader arm entering `x >= 0.30`). | Auto-exposure flicker/drift, blurry fast wrist sweeps, leader-arm leakage into policy crop |
| **4. Visual Task Success / Failure Inference** | **Tier 1 (Local CV, default)** + **Tier 2 (VLM Judge, optional / OFF by default)** | **Tier 1:** task-specific local verifier (e.g., 3-point `start`/`mid`/`end` yellow-cloth area ratio `>= 1.35x` + non-monotonicity check `mid/start >= 0.75x`; extensible to local YOLO-seg / SAM masks for arbitrary objects).<br>**Tier 2 (opt-in only):** 5-frame dual-camera storyboard (`start`, `approach`, `grasp`, `mid`, `end` for `table` + `wrist`) evaluated by a local Thor VLM or operator-approved external VLM returning structured JSON (`started_valid`, `task_succeeded`, `single_clean_attempt`, `hand_or_leader_in_roi`, `confidence`, `failure_mode`). | `#91` (`034655d0`: started already unfolded, folded mid-way, then unfolded — `0.85x` & non-monotonic) |

## 4. Three-Way Confidence Routing

When promoted into `src/so101/data/hygiene.py`:

- **`auto_accepted`**: Stages 1–3 pass, Tier 1 passes (and Tier 2, if enabled, returns `task_succeeded == true` with `confidence >= 0.90`).
- **`auto_declined`**: Any hard gate in Stages 1–3 fails, Tier 1 fails, or Tier 2 returns `task_succeeded == false`. Records structured `failure_mode` for failure-driven / corrective imitation learning analysis.
- **`needs_human_review`**: Stages 1–3 pass, but visual verification sits in the borderline band (e.g., `0.60 <= confidence < 0.90`, or near-threshold metrics). Leaves `review_decision = "pending"` so the operator only eyeballs ~5% edge cases.

## 5. Planned Code & CLI Integration (Post-`ACT` #1 / Build `0003`+)

1. **Schema landing (owned by `mcap_sessions.py` / `mcap_export.py`):**
   - Add `review_source: Literal["human", "auto_review"]` and optional `hygiene_report` metadata to `episodes.json` review records.
   - Propagate `outcome_source` honestly in `so101_outcomes.json` and `so101_export.json`.
   - Allow `so101 train` / preflight to select outcome sources explicitly (e.g., `--outcome-sources human,auto_review` or `--outcome-sources human`).
2. **Module & CLI (`src/so101/data/hygiene.py` + `so101 mcap grade`):**
   - Move core evaluators out of `scripts/auto_review_mcap.py` into `src/so101/data/hygiene.py` with pluggable per-task `TaskVerifier` registry (`cloth_unfold_hsv`, future `yolo_seg`, optional disabled-by-default `vlm_storyboard`).
   - Expose `so101 mcap grade --task <task> [--apply] [--enable-vlm-tier2 ...]` (dry-run default, `--enable-vlm-tier2` disabled unless explicitly opted in with a local model path or approved external endpoint).
3. **Optional Thor post-save background worker:**
   - Watches finalized episodes (never touching active segments) and writes sidecar hygiene reports / queues borderline takes for the Review UI.

## 6. Verification Plan

- Deterministic unit tests (no live hardware, no network) covering every gate, non-monotonic `#91`-style reversals, mid-reach `#92`-style starts, luma drift, wrist blur, `review_source` / `outcome_source` propagation, and default-off Tier 2 VLM guard (must refuse external calls unless explicitly enabled).
- Replay regression benchmark against the historical Thor `v2` (`#32–#65`) and `v3` (`#66–#92`) corpus verifying known-bad episodes (`#33`, `#37`, `#61`, `#74`, `#85`, `#87`, `#91`, `#92`) are declined and known-clean episodes pass.
