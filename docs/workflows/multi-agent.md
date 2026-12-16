# Multi-agent workflow

Established 2026-11-30 at the operator's request. Roles are defined in
[project ownership](project-ownership.md). The mechanical bridge is described in
[lead and Claude mechanical](lead-claude-mechanical.md). The work being
coordinated is in [the design plan](../plans/2026-11-30-design-plan.md).

## Who does what

| Participant | Kind | Owns |
| --- | --- | --- |
| Operator | Human | Direction, measurements, prints, calibration, powered operation, publication, purchases |
| Claude project lead | Claude Code session | Plans, work orders, integration into the main checkout, status |
| Claude mechanical | Separate long-lived Claude Code session (`adnan-6b`) | CAD, master assembly, file register, slices |
| Codex | Separate Codex task | Independent review and release recommendation |
| Worker agents | Subagents started by the lead | One bounded workstream each (S1–S6, W1, G1) |

## Worker agent rules

1. **Isolation.** Each worker gets its own git worktree under
   `/home/adnan/so101-agents/<id>`. The main checkout is a dirty recovery tree,
   so worktrees branch from a snapshot commit of the full working tree
   (`refs/agent-snapshots/<date>`), not from HEAD. Making the snapshot does not
   change the main index or branch:

   ```bash
   export GIT_INDEX_FILE=$(mktemp -u) && git read-tree HEAD && git add -A
   T=$(git write-tree); unset GIT_INDEX_FILE
   S=$(git commit-tree "$T" -p HEAD -m "snapshot: working tree <date>")
   git update-ref refs/agent-snapshots/<date> "$S"
   git worktree add --detach /home/adnan/so101-agents/<id> "$S"
   ```

2. **Environment.** Workers use the shared venv with their own source first:
   `PYTHONPATH=$PWD/src SO101_MOCK=1 /home/adnan/so101-suite/.venv/bin/python`.
   They first check that `import so101` resolves inside the worktree. Frontend
   work may symlink `frontend/node_modules` to the main checkout.
3. **No hardware.** Workers never open serial, camera, RealSense, Quest or HID
   devices, start services, or run anything that connects to the arm. Only mock
   and sim are allowed. Analysis may read recorded MCAPs and calibration files
   read-only.
4. **Repo contracts still apply.** `CLAUDE.md` safety rules, a test that fails
   without each fix, `make lint`/`make test` results reported exactly, no lowered
   floors, and settings in `.env.example`.
5. **No outward actions.** Workers commit only inside their worktree. They never
   push, publish, message other sessions or change settings.
6. **Report.** Each worker writes `.artifacts/agent-comms/agent-<id>-report.md`
   in the main checkout. The report gives the root cause or design, commit sha
   and diffstat against the snapshot, test results, safety impact, and what still
   needs hardware.

## Integration

The lead reads each report, reviews the diff and integrates it into the main
checkout with `git diff <snapshot> <worker-commit> | git apply --3way`, which
preserves concurrent edits. The lead then runs the checks again on the main
checkout. Substantive changes go to Codex with exact files, acceptance criteria
and evidence. The lead records the disposition of each finding. Unresolved
release or scope questions go to the operator. Remove a worktree only after its
change is integrated or rejected:
`git worktree remove /home/adnan/so101-agents/<id>`.

## States

An agent's acknowledgment, its report, the lead's integration, Codex review,
operator acceptance and physical qualification are separate states. A worker
finishing never counts as hardware verification.
