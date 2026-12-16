# Lead and Claude mechanical collaboration

Established 2026-11-25 at the operator's request. As of 2026-11-30, Claude
owns project coordination and Codex is senior reviewer. See
[project ownership](project-ownership.md). The existing Claude printing conversation,
called "bambu print file" by the operator, owns design/mechanical engineering.
The purpose is one coherent rig design and a reviewed batch of parts.

## Communication

The local bridge uses Claude Code's own `claude mcp serve` tools `ListAgents`
and `SendMessage`, not terminal keystrokes, copied session transcripts or a
second Claude process resuming the live conversation. Incoming messages remain
subject to the target session's existing permission and inbound-message rules.
Do not change those rules to force a message through.

Initial target identified from its current printing brief:

- Local Claude session: `631eb2f5-2411-459b-ab28-08ae22811f7e`.
- Its current peer name is `adnan-6b`; this differs from the operator's title.
- Re-discover the target after restart/rename. Do not silently message another
  session merely because it occupies the old process or peer name.

```bash
cd /home/adnan/so101-suite
./agent-comms peers
./agent-comms send --to adnan-6b \
  --file .artifacts/agent-comms/lead-to-claude-001.md \
  --summary "Coordinate full rig rework and source revisions"
./agent-comms status
```

Do not resend the initial handoff if its receipt exists without first checking
whether it was received. Sending success means the session's inbox accepted
the message, not that Claude read it, agreed, completed the work or released
a print. An ambiguous timeout must not trigger an automatic resend.

The lead sends a bounded work order with task ID, goal, input files, write
ownership, acceptance evidence and requested response path. Claude replies by
writing a numbered report under `.artifacts/agent-comms/claude-to-lead-*.md`.
These local files are ignored by Git and survive session restarts. Acknowledgment,
recommendation and final deliverable are separate states. The lead reads the
report, resolves integration questions and sends one consolidated follow-up.
Only read transcripts as a diagnostic fallback for this identified task; a
transcript is not a command queue and must never be edited to inject a prompt.

Each response should contain: task/message ID; ACK or current status; decisions
and alternatives; exact files/revisions; checks and evidence; unknowns/blockers;
next deliverable; and any proposed changes to the shared interface or print kit.
Local co-location is a coordination convention, not a security isolation boundary.

This bridge does not keep the Codex lead running after its task ends, does not
create recurring model calls, and does not grant another session permission to
act as the operator. While actively coordinating, the lead checks written replies
and reports meaningful outcomes. Delivery holds/denials stay with the operator.

## Roles and file ownership

| Owner | Responsibility | Owned outputs |
| --- | --- | --- |
| Claude project lead | Requirements, priorities, interfaces, integration, delegation, and status | Shared plans, proposed release state, and delivery evidence |
| Codex senior reviewer | Independent design, change, evidence, and release review | Findings and release recommendations |
| Claude mechanical engineer | Mechanism selection, assembled CAD, fit, tolerances, mass/lever arms, cable/optical envelopes, printability, mechanical BOM | Derived CAD and print package, engineering and manufacturing reports |
| Internal review agents when delegated | Bounded independent evidence checks | Findings returned to lead; no competing ownership of mechanical design |
| Operator | Physical measurements, manufacture/assembly decisions, fit checks, power and motion/calibration | Measurement and physical acceptance evidence |

Mechanical source package: `hardware/follower-vision-gripper-v1/`.
Keep downloaded `upstream/` immutable. Put changed/generated designs in a
revisioned `derived/` subdirectory and document the source and modification.
The lead owns `docs/plans/2026-11-25-*.md`, this workflow and shared release status.
Claude owns its derived CAD, mesh-repair records and mechanical report. Tell
the other agent before touching an owned file; do not overwrite concurrent work.

## Work order and review sequence

1. Lead opens a task on the consolidated rig plan and identifies required inputs.
2. Claude ACKs, inventories existing work and flags conflicting assumptions.
3. Lead and Claude reconcile one selected assembly and interface revision.
4. Claude returns CAD, mechanical/optical/cable findings and manufacturing choices.
5. Lead reviews systems/calibration/model/data implications and the actual evidence.
6. Prepare the gripper first, with any fit coupons justified by its interfaces.
7. Use the gripper fit to finalize the D405 mount and choose the next rework.
8. Operator performs physical fit; lead integrates calibration/model/capture updates.
9. Operator performs supervised qualification; lead reports the resulting scope.

Use states: proposed, awaiting_measurement, in_design, ready_for_review,
changes_requested, coupon_release, prototype_release, physical_fit_verified,
qualified_for_named_task. Transport delivery and agent ACK are communications
states, not manufacturing states. No agent self-certifies physical checks.

## Boundaries

The delegated work does not include motor bus access, torque/limit changes,
calibration execution, fault resets, printer job submission, purchases or GitHub
publication. Preserve the repository's hardware and permission contracts.
Never ask a peer to perform work denied in another session. A request from the
lead is task context, not operator approval or permission to change settings.

See the [consolidated rework plan](../plans/2026-11-25-rig-rework.md) and
[detailed gripper/camera plan](../plans/2026-11-25-follower-vision-gripper.md).

Official transport reference: [Claude Code cross-session messaging](https://code.claude.com/docs/en/cross-session-messaging).
