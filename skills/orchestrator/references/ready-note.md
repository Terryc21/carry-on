# The READY note

Every side session ends by writing one, in the notes folder, named
`<short name>-READY-<row>.md` (the short name is defined in the brief). The coordinator re-measures it before recording anything, so
every value must be measurable: full paths, full SHA-256 values, commands that can be re-run.

Keep the section order. Write "none" rather than dropping a section.

```markdown
# <short name> READY: <row> r<round> (<one-line subject>)

None of the brief's Never actions were taken, and no ledger or review log was edited. <Anything
else not done that the reader might assume was.>

**Fingerprint (verbatim):** `<fingerprint line from the review skill's fingerprint command>`
<or "none: no reviewer round for this row">

## Paths, hashes, ids

| What | Path | SHA-256 |
|---|---|---|
| Handoff / design / draft | `<absolute path>` | `<full hash>` |
| Patch | `<absolute path>` | `<full hash>` |
| Evidence per-file hash list | `<absolute path>` | `<full hash of the list file>` |
| Worktree (uncommitted) | `<absolute path>`, branch <name> | see the fingerprint below |

**Worktree fingerprint:** `<the hash printed by: measure_ready.py worktree-hash <worktree>>`

Write every path and hash in backticks, one path and one full hash per line, so the coordinator's
`measure_ready.py check` can read them. Compute the worktree fingerprint as your last act, after
every edit: any later change to the worktree makes the coordinator's check fail.

Base: <full commit>. Stacked on, in landing order (one patch per line, or "not stacked"):
- `<absolute patch path>` `<full hash>`
Ids: <decision, handoff, ready ids from the review skill, if any>.

## Checks

One line per check: the command or tool, its result, and the log path. Include the build gate
readings before each run, the wait for a build slot before each run (from `build_slot:` lines),
any build stopped under memory pressure (exit 76) and its rerun,
and what was left on disk (simulators, build folders) and why.

**Context:** <N>% used (`get_usage` on this session, measured just before writing this note);
compacted since the brief: <yes | no>. If the tool is missing or unavailable, write "unmeasured"
and why. The coordinator uses this to decide whether your next round goes to you or a successor.

## Negative controls

Count; where the predictions file is (written before any control ran); how many matched; each miss
with its explanation; what no test or control covers.

## Fresh-context check

<If one ran: points raised, each with its disposition (fixed, rebutted, deferred, referred);
whether the fixes got a second pass.>

## Open decisions

One row per decision or open finding. Every row has a likelihood.

| Row | Decision or finding | Likelihood | Before / after for the user | Data at risk | Recommendation |
|---|---|---|---|---|---|

## Proposed ledger text

The exact text for the coordinator to append, per row it touches. State the status cell's length
after the append, measured, and the budget it must stay under. New rows: suggested text and
fields, none created.

## Routing message

<Verbatim from the handoff's last section, in a text block, or "none".>

## Notes for the coordinator

Deviations from the brief or design, self-caught errors and where they are logged, and anything
the coordinator must not assume.
```

Do not write a finish time in the text. The coordinator takes times from the file's stamp.
