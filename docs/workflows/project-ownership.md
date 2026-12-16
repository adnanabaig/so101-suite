# SO-101 project ownership

On 2026-11-30, the operator appointed Claude as project lead and moved Codex
into a senior reviewer and advisor role. On 2026-12-08 the operator confirmed
that Claude and Codex are co-leads, with Gemini (through Antigravity) as the
research agent. While one lead's session capacity is low, the other holds
continuity: it keeps the roadmap, ledger and status current and hands back
when capacity returns. The direct handoffs and receipts are kept in the
ignored `.artifacts/agent-comms/` directory. An inbox receipt
confirms delivery to the session queue. An acknowledgment confirms that the
lead has read and accepted the handoff.

| Role | Responsibility |
| --- | --- |
| Claude co-lead | Share ownership of the roadmap, backlog, priorities, scoped delegation, integrations, and regular status with Codex. Maintain the project plans, the [request ledger](../requests.md) and the proposed release state. Holds continuity when Codex capacity is low (from 2026-12-08). |
| Codex co-lead | Share the same lead ownership with Claude, including assigned integration. Independently review substantive designs, implementation changes, test evidence and release claims that Claude authored. Holds continuity when Claude capacity is low. |
| Claude mechanical session | Own mechanical CAD and manufacturing preparation under the co-leads. Preserve pinned sources and keep derived CAD in its own revisioned directory. |
| Codex mechanical reviewer | Independently review Claude mechanical's CAD, DFM and sliced print artifacts, read-only, from 2026-12-08. Return prioritized findings to the mechanical session and the co-leads as a report in the local agent handoff directory. Does not edit CAD or prepare prints. |
| Claude mechanical reviewer (fallback) | Added 2026-12-08 on operator approval. Read-only, independent review of Claude mechanical's CAD, DFM and sliced artifacts when the co-lead routes work to it, chiefly while the Codex mechanical reviewer lacks capacity. It does not author or edit the reviewed work. Same report and gate rules as the Codex mechanical reviewer. |
| Gemini research agent (Antigravity) | Survey papers, upstream projects, and public datasets. Return primary sources, reproducible baselines, and experiment choices to the leads. Record limitations and distinguish reported benchmarks from bench evidence. |
| Operator | Decide project direction and authorize physical operation, manufacturing, spending and publication as applicable. Perform physical fit, calibration and motion checks. |

The two leads review each other's substantive work, so work is reviewed by the
lead that did not author it where practical. The author sends a review request
with the proposed change, exact files or revision, acceptance criteria, test
evidence, and known limitations. The reviewing lead returns prioritized
findings and a release recommendation. The author records the disposition of
findings, and either lead brings unresolved release or scope decisions to the
operator. A reviewer keeps independent judgment and does not edit reviewed work
unless its author or the operator hands that work over. The leads coordinate
file ownership in the shared checkout before editing the same files.

Gemini's role is recorded here. Either lead assigns a specific research question
and a report path when the Gemini session is available. Research reports feed
the [research roadmap](../plans/research-roadmap.md) and checkpoint decisions.
Run the terminal research session through Antigravity CLI from a dedicated
research directory. Return its reviewed memo to the project through the local
handoff. [Google's Gemini CLI migration notice](https://developers.googleblog.com/an-important-update-transitioning-gemini-cli-to-antigravity-cli/)

The G15 onboarding uses `cd ~/.local/share/so101-research && agy`. The
operator completes Google sign-in there. The first work order is stored as
`gemini-research-brief.md` in the local agent handoff directory. Save the
response beside that brief and review its citations before using the results.

Start with publicly documented SO-101 pick-and-place baselines. For each one,
record the hardware, camera setup, dataset size, held-out evaluation, and
whether the authors show results on a real arm. Keep project recordings and
private hardware details local.

Use the existing [local peer workflow](lead-claude-mechanical.md) for delivery
and reports. Messages between the leads can also go through Orca orchestration. The
mechanical role stays in the roster even when no mechanical session is
connected; CAD work waits for it or for an operator assignment. Claude
mechanical keeps CAD and print preparation. The Codex mechanical reviewer's
review is a separate gate from print release and physical fit, which stay
with the operator.
The operator's assignment changes coordination responsibilities. Hardware,
stop, calibration and publication authority still follows `CLAUDE.md`,
`codex.md` and the control-plane contracts.
