# The morning file (away mode)

One dated file per run, at the config's `morning_file` path. It is the first thing the user reads,
so it holds only what waits on them, each item with a recommendation. Keep it current as READY
notes arrive; never leave it for the end of the night.

```markdown
# Morning decisions, <MM/DD/YYYY> (<coordinator session>)

Everything below waits on you. <What was not done overnight: nothing committed, sent, pushed.>
<Measured baseline: remote main at <commit>, so every base is current | which bases moved.>
<Fingerprints recomputed at <time from the measurement> and matching their READY notes | which did
not.> Board: <url>

## 0. Questions open in other sessions right now (checked <MM/DD/YYYY HH:MM>)

Measured from each side session's latest turns (`list_events`), not from the plan. One line per
session: its link and the exact question it is asking, nothing else. When the user returns, each
line also becomes a card in the coordinator's session (SKILL.md, "How questions reach the user").
"None" when none is open.

## 1. Decisions (answer these first; sends wait on some)

| # | Item | Question | Likelihood | Recommended |
|---|---|---|---|---|

## 2. Reviewer sends, in this order

When you return, the coordinator asks each one in its own session, in this order; your click there
authorizes it and the coordinator sends it. <Stack and landing order.>

| Order | Item | Waits on | Fingerprint |
|---|---|---|---|

If a decision above changes a handoff, its fingerprint is recomputed before the send question.

## 3. Other items waiting on you

Landing, device checks, merges, anything else only you can do. One bullet each, with its source note.

## What each ready item changes for the user (before/after)

One bullet per item.

## Rows not started, and why

Each with the decision or condition it waits on, including any run limit reached (which limit, and
when).

## Stalled or failed

One line per event, from step 4a: the row, the session, what happened (hung, ended without a note,
gone, failed start, too many corrected notes, verifier error), the evidence (state, last activity,
worktree status), what was done (nudge, successor, backup restored, nothing), and what is left for
you. A hung session is listed here and never stopped by the coordinator.

## Side sessions

Nothing was archived overnight; each line below waits on your approval by name.

- **Recommended to archive:** each by title, with the four "finished" checks and carry-on's checks
  that passed, and anything it made or found you might want first (links, commands, paths).
- **Held:** each by title, with every failing check and what would clear it.
- **Kept on purpose:** each by title, with the row work still waiting on it (a review round, landing).
```
