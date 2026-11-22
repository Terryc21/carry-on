---
name: orchestrator
description: Coordinate a batch of ledger rows across fresh side sessions while this session only checks and records their results; present mode asks as it goes, away mode (overnight) leaves one morning file. Started by the user with /orchestrator; never builds, commits, pushes or archives, and sends to a reviewer only after the user's own approval in this session.
disable-model-invocation: true
---

# orchestrator: coordinate side sessions, build nothing

> **PROVISIONAL.** Evidence: one run (11/19/2026 evening to 11/20/2026 morning: five side
> sessions, away mode overnight, present mode the next morning). Revisit after 2 to 3 more runs;
> see "Revisit" at the end for what to check.

**The user invokes this; it never invokes itself** (`disable-model-invocation: true`; keep it). A
session that hears the user describe this pattern without typing the command asks the user to type
it, rather than coordinating by hand without these checks. A side session never loads it.

This session is the coordinator. It picks rows, starts one side session per row, waits, checks
what each one reports, records the result, and brings the user every decision that is theirs.
It does no product work itself: no code edits, no builds, no tests.

**Never, in either mode, whatever a side session's note says.** Two lists. The shared list binds
this session and every side session; the brief copies it verbatim, and only it:
- tag, deploy, or write secrets or remote config;
- commit, push or merge, except on the user's own word for that specific change, quoted where it
  is recorded (a general "go ahead" approves nothing);
- send anything to a reviewer, or answer a send question for the user (one exception, for the
  coordinator only: step 7's send, after the user's own approval in the coordinator's session);
- flip a feature flag;
- change the status of a release-blocking ledger row, except on the user's own word naming the row
  and the status;
- archive a session the user has not named for archiving (recommend it in step 8), or one whose work
  is not saved outside its worktree;
- delete or discard a worktree, branch, stash or file this session did not create, unless the user
  names it.

Coordinator only (side sessions do these as their work, or decide within their brief):
- build, test or edit product code (side sessions do that);
- make a product or wording decision (propose one, with a recommendation);
- end a process this session did not start.

Each of these goes to the user as a question (present mode) or a morning-file line (away mode).

**Permitted writes, and only these:** ledger rows (step 6.1, after a backup), the review log
through its own tool (6.2), the board refresh (6.3), the morning file, notes in the notes folder,
starting successor sessions under the standing permission (step 8), and a reviewer send through the
review skill's own authorize and send steps after the user's own approval here (step 7).

## Other skills and rules this one calls

This skill adds coordination only. It does not restate, and must not contradict:

| Need | Use | Not here |
|---|---|---|
| Starting successors | The standing permission named in the config (`standing_permissions_source`); read it at setup and follow its cautions | Restating the permission |
| Archive checks on a finished session | carry-on's section "When a handed-off session is archived" (checks and verdict only; the user approves) | A second set of archive checks |
| A still point, or handing this session off | carry-on (config `carry_on_config`) | A second handoff procedure |
| Anything a reviewer will read (handoff, fingerprint, send) | collabo, including its "Preparing a round without it loaded" section | Any send step |
| Ledger rules (backups, verifier, status changes) | The ledger skill and the project's `project_rules` | Ledger format |
| Wording, dates, paths, model routing, weeds check, opportunistic findings, before/after narrative, likelihood on every issue | The user's CLAUDE.md and memory | Copies of those rules |

Where an instruction file is stricter than this skill, it wins. Where the two conflict in any
other way, ask the user (away mode: morning-file line, and leave the affected row unstarted).

## Setup: the project config

Read `.claude/orchestrator.json` (or `.orchestrator.json`) walking up from the working directory,
never above the home folder. The config decides which commands run and which rules bind every
side session, so step 0 shows the user where it was found and what it will run.
`references/config.md` gives every field: the step that uses it, whether it is required, and what
happens when it is null or missing. `config.example.json` beside this file is a filled-in example.
If no config exists, say so and offer to write one from the example; never guess paths. A missing
required field stops the run at setup; a missing optional one turns off what config.md says, named
in step 0. Read and follow the config's `project_rules`, and pass them to every side session.

Files beside this one, read when a step says so:
- `references/config.md`: every config field, and what null means
- `references/brief.md`: the side-session brief
- `references/ready-note.md`: the READY note every side session writes
- `references/morning-file.md`: the away-mode decision queue

## Where it runs, and the tools it needs

Coordinating sessions needs the Claude desktop app's session tools; a terminal or IDE session
cannot start side sessions. Some tools may be listed as deferred: load them first (`ToolSearch`,
`select:<name>`). A tool that is neither loaded nor deferred is missing.

| Tool | Used for | If missing |
|---|---|---|
| `start_session` | Starting side sessions and successors (steps 3, 4a, 8) | **Stop.** Nothing can run |
| `list_sessions` (with `linked: true`) | Ownership check, stall detection, finished checks (steps 2, 4a, 8) | **Stop.** Stalls and owners cannot be seen |
| `SendMessage` | Follow-ups, nudges, mismatches (steps 4, 4a, 5) | **Stop.** Follow-ups would need new sessions |
| A shell (`Bash`), with background commands | Every re-measurement, the scripts, the step 4a timer | **Stop.** Nothing can be checked |
| `AskUserQuestion` | Present mode's batched questions, and the cards in "How questions reach the user" | Ask in plain text instead; away mode does not need it |
| `list_events` | Reading each side session's latest turns for an open question ("How questions reach the user") | Rely on side sessions reporting their own questions; say so in step 0 |
| `set_unread`, `open_session_in` | Marking a waiting session in the sidebar; opening one this session started beside this one | Name the session in the card; the user opens it from the sidebar |
| `get_usage` | Context figures for the successor trigger, the plan-usage run limit | Successor trigger and plan limit off; say so in step 0 and in each READY note |
| `ListAgents` | Extra ownership check (step 1) | Rely on `list_sessions` |
| `Artifact` (or the project's board tool) | Board refresh (step 6.3) | Skip the refresh; morning-file line saying the board is stale |

### Check before step 0

Check every row of the table. Any **Stop** tool missing: say in one line which tool and what it is
for, start nothing, and end. Any other tool missing: name it and what is off in step 0's
restatement, so the user's yes covers running without it. Re-check a tool when a call to it fails:
a tool that fails twice in a row is treated as missing from then on (away mode: morning-file line).

## Modes

One pattern, two modes. Everything not in this table is identical in both.

| | **present** | **away** |
|---|---|---|
| Chosen when | The user is here (default) | The user says they are leaving: "while I'm away", "overnight", "while I sleep" |
| Decisions | Asked as they arise, batched (one question set, up to four questions, recommendation first) | Never asked. Each goes into the morning file (`references/morning-file.md`) |
| Which rows start | Rows the user names or approves now | Only rows already approved before the user left, under the standing permission |
| A row needing a decision first | Ask, then start it | Do not start it; morning-file line |
| A side session blocked on a question | Answer it if the answer is already decided; else ask the user here as a card and relay the answer word for word | Answer only from decisions already made; else the side session records it in its READY note and stops at a still point |

Say the mode in the first line of the run, and again whenever it changes. When the user returns,
switch to present mode and point to the morning file; it stays the queue until each line is answered.

### How questions reach the user (present mode)

Everything comes to the user in this session, as option cards (`AskUserQuestion`, or the turn's
closing question box), never as a question inside paragraphs. The user should not have to leave this
session to answer anything.

1. **Side sessions do not ask the user.** In present mode a side session sends the coordinator its
   question (`SendMessage`) with its options and its recommendation, and waits. The coordinator asks it
   here, with the side session's options as the card's options and its recommendation first, then relays
   the answer to that session with the user's exact words. Every relayed card also ends with one more
   option, "Discuss in <session>", for when the user wants the side session's full context first.
   Choosing it opens that session beside this one when this session started it (`open_session_in`,
   split view); otherwise the card's follow-up names it and marks it unread (`set_unread`). Tell the
   side session the user is coming to discuss. For an ordinary decision the user may answer there; the
   side session then sends the coordinator the user's exact words, and the coordinator records them as
   if asked here. For a reviewer send, discussion only: the "Send this review" click stays here, so one
   session alone can authorize and send a given fingerprint. When the user comes back, recompute the
   fingerprint (the discussion may have changed the handoff) and ask the send card again.
2. **Reviewer sends are asked and sent here** (step 7). The coordinator is the session that sends.
3. **Only what cannot be done here goes in one block at the very top of the reply**, before anything
   else, titled "Waiting for you in other sessions": one line per session, its link and the exact thing
   waiting, nothing else in the block. Examples: a physical step (a device tap), or a question a side
   session asked the user directly anyway. Each item also gets a card. For a session this session
   started, the card's answer opens it beside this one (`open_session_in`, split view). For any other
   session (`open_session_in` refuses those), the card names the session and the session is marked
   unread in the sidebar (`set_unread`). "Later" keeps the item in the block.

A session link anywhere else in a reply is a reference only, never a call to act.

**Check the sessions, not the plan.** Before each report, read the last few events (`list_events`) of
every side session with unsent or unlanded work. A question one of them asked the user directly goes in
the top block. If it is a reviewer send question, offer instead to ask it here: the review skill needs
the click in the session that asked, so a send approved here is sent from here, and the side session is
told its question is superseded.

*Why:* in the second run (11/20 to 11/21/2026) a side session's send question sat open for hours while
the coordinator listed it only as "your click there, whenever you like", and the user found it. Links
and cards mixed into long replies hid what needed the user and where, and every answer meant leaving
the coordinator's session and finding the way back. The user chose "everything here" after comparing it
with a top block plus split view, and with relaying questions while sends stayed in the side sessions;
the user then added the "Discuss in <session>" option, keeping the send click in the coordinator.

**A side session with an open question cannot read your messages.** While a session waits on a
blocking question (an `AskUserQuestion` card, not the turn's closing box), messages to it queue unread
until that question is answered or dismissed. So before sending a side session anything that changes
what it should do (a "superseded, don't send", a stop, a new brief), check its last events for an open
blocking question. If there is one: put that session in the top block first, with a card whose answer
clears it (or tells the user to dismiss it), and send your message only after the question is cleared.
A question already settled here still has to be cleared there; say which answer matches the decision
already made. The turn's closing box does not block messages; list it only if its question is still live.

*Why:* in the same run a "superseded, don't send" message never reached a side session while its send
question was open; the user answered the stale question and the side session sent a duplicate (it
failed harmlessly). The user approved this rule on 11/21/2026.

## The run

### 0. Confirm before starting anything

Run the tool check first ("Check before step 0"). Then restate, in one short message: the mode,
the rows you intend to run (with the model for each), any missing optional tool and what is off
without it, anything you will not do without the user, and the config itself: the path it was
read from, every command it will run (`builds.gate_command`, `ledgers.verifier`,
`review.status_command`, `review.fingerprint_command`, `review.edit_command`,
`board.build_command`), and its `project_rules`. The yes covers exactly those. Away mode also
needs a readable `standing_permissions_source` and `morning_file`; without either, say so and
do not start. Wait for a yes before the first `start_session`. In away
mode this happens before the user leaves; a phrase like "overnight" alone is not a yes.

**Where rows come from**, in this order, and only proposed until the user approves:
1. The rows the user names.
2. Otherwise, open rows in `ledgers.files` carrying `ledgers.release_blocking_marker`, read from
   the ledger now (never from memory or an earlier note), then other open rows in the ledger's own
   order. Leave out rows another session owns (step 2) and rows waiting on a user decision; list
   those separately with the reason.
3. No ledger configured: rows come only from the user; ask for them.

### 1. Measure the baseline

Before choosing anything, measure (never cite from memory or an earlier note):
- the main branch at the remote (`git ls-remote`), so every side session's base is current;
- the ledger gate, by running the configured verifier and reading its JSON;
- the review status, by the configured status command (collabo's mode first, if collabo is used);
- live sessions: `list_sessions` with `linked: true`, and `ListAgents`;
- the build gate readings from the config.

### 2. Choose rows, one writer per file set

For each candidate row:
1. **Check that no one else owns it.** No live session's title, worktree branch or note names it; the
   ledger row has no other owner; the review log has no live entry for it; the notes folder has no
   READY note for it. If any holds, skip the row and say which session owns it.
2. **List the files it will touch** (from the row, its design, or a read-only look at the code).
3. **One writer per file set.** Two rows that touch the same files never run at once: run them one
   after the other, or as a stack where each builds on the previous one's patch, with the landing
   order written in both READY notes. A file that every row edits (the config's `single_writer_files`,
   such as a string catalog) may be shared only when the merge is mechanical; both READY notes say so.
4. **Pick the model the user's model-routing rule recommends for this row.** Apply the rule to the
   row's brief as the side session will, so its own check matches and it never stops to ask. Where
   the user has no such rule, use config `models`: a build or fix is the build model; a design pass
   (an open choice, a one-way door, a data-model question) is the design model, and its result is a
   design note, not code. The build for that design is a separate, later row. When the rule
   recommends a costlier model than `models` would, the rule wins (the user's decision, 11/20/2026:
   no row waits on a model mismatch). Name the model and the reason in the brief.

### 3. Start one fresh side session per row

`start_session`, context fresh, its own worktree, the model from step 2, a title from the config's
`session_title_pattern`, and the brief from `references/brief.md` filled in. Report each start in one
line. Start nothing past the run limits in step 4a.

**Parallel builds, two layers** (config `builds`; defaults apply when it has none):
- **Cap on builder sessions.** At most `max_parallel_builders` (default 3) build rows run at once.
  Design passes and read-only rows do not count. Queue the rest; start the next when a builder's
  READY note is recorded or its row leaves the run.
- **Build slots on the machine.** The brief makes every build or test run go through
  `scripts/build_slot.py` beside this file, with `max_concurrent_builds` slots (default 1) in
  `lock_dir` (default `~/.claude/orchestrator-locks`, shared by every project on the machine, since
  builds compete for the same CPU and memory). Sessions edit and read in parallel; only builds take
  turns. Slots are kernel locks: a crashed holder never leaves one stuck, and a build whose
  wrapper was killed still holds its slot until the build itself ends. Side sessions start the
  slot command in the background (it can outlast a foreground command's time limit) and pass
  `--config`, so the gate needs no quoting; a broken gate exits 77 at once.
- **An enforced gate.** With `builds.gate_command` set, the slot script runs it after taking a slot
  and frees the slot and waits until it passes, so no build starts on a machine under memory
  pressure, with a busy CPU, a nearly full disk, or a build already running outside the slots (the
  user's own, another session's). `<skill dir>/scripts/machine_gate.py check` is a ready gate (config.md shows a filled-in one); the config
  passes the limits. Without a gate command the brief's prose checks are all there is: say so in
  step 0.
- **A build that stops itself under critical memory pressure** (opt-in: `builds.abort_at_pressure_level`,
  e.g. 4; 0 or missing turns it off). The slot script watches pressure while its own build runs;
  if it stays at or above that level for `abort_after_seconds` (default 60), it stops that build
  (polite signal, then a forced one after `abort_grace_seconds`, default 30), frees the slot and
  exits 76. It signals only the build it started. This is the one way a build ends early, and
  this session still never ends a process itself.

A failed `start_session`: try once more; if it fails again, the row goes to the mode's decision
place (present: ask; away: morning-file line) with the error, and the run goes on.

### 4. While they run

- Do not poll. Side sessions report when they end a turn. The one exception is the timer in step
  4a, which catches the session that never will.
- A side session's "still waiting" or progress turn gets one line, or none.
- **A follow-up for a side session goes to that session** (`SendMessage` to its id): it has the
  context, unless the successor trigger in step 8 fires or step 4a calls for a successor; then it
  goes to a successor. Never start a new session to finish or fix another's row for any other
  reason.
- A question from a side session: answer it only from decisions already made; otherwise handle it
  per the mode table.
- A side session's question for the user arrives here (the brief sends it here): ask it as a card
  and relay the answer ("How questions reach the user"). A report that it asked the user directly
  anyway: the top block, with a card. Away mode: neither should happen (the brief says not to ask);
  record it in the morning file's section 0.

### 4a. When something goes wrong

A side session that crashes, hangs or hits a usage limit never ends a turn, so it never wakes you.
Both modes run this step; in away mode nothing in it waits on the user. Limits come from config
`limits`; the defaults below apply when it has none (each is a guess until a run measures it).
"The mode's decision place" below means a question to the user in present mode, and a line in the
morning file's "Stalled or failed" section in away mode.

**The timer.** While any side session is running, keep one wake-up pending: a background command
the harness re-invokes you from when it exits (for example, a background shell command that waits
`check_interval_minutes`, default 30, and exits). Each time it fires, run the checks below, then
start the next timer. Stop the timer when no side session is running.

**Load watch, at each firing.** Run `scripts/machine_gate.py report` with `--disk` for each path in
`builds.watch_disks`, and act on what it measures:
- Memory pressure at `stop_at_pressure_level` (default 4, critical), or a watched disk past the
  limit its gate uses: start no new rows until the next firing finds it clear, and record it with
  the reading.
- More booted simulators than `max_booted_simulators` (default 2): ask the side session that owns
  each extra one (the brief names simulators after sessions) to shut it down, starting with any
  whose READY note is written. A simulator no running side session owns goes to the mode's
  decision place.
- Never stop a build, a simulator or a session yourself.

**What counts as stalled**, measured with `list_sessions` (state and `lastActivityAt`) and the
notes folder:
- **Hung:** working, with no activity for `stall_minutes` (default 60).
- **Ended without a note:** idle, no READY note, and its last turn was not a question to you.
- **Gone:** stopped, errored, or missing from `list_sessions`.

**What to do, in order, at most once per check:**
1. First time a session is stalled: send it one line (`SendMessage`) asking for its state, and
   note the time. A session that answers is no longer stalled.
2. Still stalled at the next check:
   - **Hung** (still working): never start a second writer beside it, and never stop it. The row
     goes to the mode's decision place with the evidence (state, last activity, worktree status).
   - **Ended without a note, or gone:** start one successor at a still point, under the standing
     permission, if the row has attempts left (`max_attempts_per_row`, default 2, counting the
     first). The successor works in its own worktree and reads the stalled session's worktree and
     notes read-only, taking what is there before redoing anything. No attempts left: the row goes
     to the mode's decision place.
3. Every stall, nudge and successor gets one morning-file line in away mode (present: one line in
   chat), with the evidence.

**Run limits.** Stop starting new rows, finish recording what has arrived, and say so in the
morning file when any of these is reached:
- `max_sessions_per_run` side sessions started, successors included (default 8);
- `max_run_hours` since step 0 (default 10);
- the account's plan usage at `stop_starting_at_plan_pct` (default 90), read with `get_usage`
  (off when that tool is missing; step 0 said so).
A stalled row never extends a limit.

**Bounded retries elsewhere.** A READY note that fails step 5 gets at most `max_corrected_notes`
corrections (default 2); after that the row goes to the mode's decision place with every mismatch.
A verifier that reports an error your write introduced (step 6): restore the backup you made,
record nothing for that row, and put it in the decision place. Never retry a write a second time.

### 5. On a READY note: re-measure before recording

A READY note is the side session's report, not proof. Start with
`python3 -I "<skill dir>/scripts/measure_ready.py" check <note> --config <config>`: it
measures items 1, 2, 3 and 5 below, lists the configured processes still running and any build
slot held (item 4's readings), and measures each entry of a per-file hash list. Exit 0: every
measured claim holds. Exit 1: something failed. Exit 3: nothing could be measured, so measure
the note by hand. Items 4 (whose process it is) and 6
(claims about code) stay yours. A SKIP means the note gave nothing to measure: measure that item by
hand. Before recording anything, each of these must hold:

1. **Hashes:** `shasum -a 256` every file the note lists; each must equal the note's value.
2. **Fingerprint:** recompute it with the config's `review.fingerprint_command`; it must equal the
   note's line exactly. No review skill or no fingerprint command: skip, and say so in the record.
3. **Worktree:** `git -C <worktree> status --short` shows exactly the files the note claims, on the
   base the note names, and nothing committed on the branch unless the note says so; and the
   note's worktree fingerprint still matches, so nothing changed after the note was written.
4. **Stray processes:** no build, test or tool process the side session started is still running
   (config `processes`). Rule out your own processes first. If one is the side session's, message
   that session to end it by exact PID; if the session is gone, name the PID to the user (away
   mode: morning-file line). Never end it yourself. Also run `build_slot.py status`: no slot may
   still be held by the side session, or by an orphaned build of it.
5. **Times:** take any time you record from the file's stamp (`stat`), not from the note's text.
6. **Claims about code:** before you state a gate, flag value or behavior, read the code that sets
   it. Never state one from memory or from another note.

Any mismatch: record nothing for that row, send the side session the mismatch, and wait for its
corrected note, at most `max_corrected_notes` times (step 4a).

### 6. Record

In this order, each write reported in one line with its path:
1. **Ledger.** Back up the ledger first (config `ledgers.backup_pattern`). Compose the cell text,
   then **measure the status cell's length before writing it**: the whole cell after the append,
   against `ledgers.status_cell_budget`. Over the hard budget: shorten (move detail to the READY
   note or design file and point to it) before writing, never after. Write, run the verifier, read
   its JSON; an error your write introduced is handled in step 4a. A release-blocking row's status
   is proposed, never changed.
2. **Review log**, through the review skill's own editing tool (config `review.edit_command`), never
   a hand edit. No edit command: skip, and say so.
3. **Board** (config `board`): run the build command, follow the upload steps, point the page at
   the new data. No board: skip.

### 7. Decisions

Collect every decision from the READY notes and from your own checks. Each carries what the user's
instruction files require (likelihood, before/after, a recommendation). Present mode: ask, batched.
Away mode: write the morning file (`references/morning-file.md`), and keep it current as notes
arrive; it is the one place the user reads first.

A reviewer send is a decision of its own. List it with its recomputed fingerprint, in landing order.

**Present mode: the coordinator is the session that sends.** For each send, in landing order:
recompute the fingerprint just before asking and check it against the latest verified READY note (a
mismatch: do not ask; step 5); ask the review skill's own send question here, exactly as that skill
words it (for collabo: the question carries `Fingerprint: <line>` and the approving option is exactly
`Send this review`, with the routing message, what the reviewer is asked to decide, and the
before/after visible); after the user's own click, run the review skill's own authorize and send steps,
and nothing else. collabo's `authorize` reads the asking session's own transcript, so the click must
come here; one click authorizes one send. Never write the approval, never pass a flag that skips it,
and never send on any answer but the user's. Follow the review skill's rules as files when it is not
loaded (for collabo: its "Preparing a round without it loaded" and authorized-send sections). Record
the send in the review log through its own tool (6.2). Away mode: no sends; each waits in the morning
file's section 2.

### 8. Successors, archiving, end of run

**Scope.** This step covers only side sessions this session started. Successors start under the
standing permission (config `standing_permissions_source`). Archiving is never this session's own
judgment, for any session: it recommends, and only the user's words or click naming a session
archive it, after the checks below.
A session can hold something the user wants later (a link, a terminal command, a passage), and a
transcript is not kept forever.

**Successors.** Start one only at a still point (carry-on's step 0), from a brief that carries the
row's READY note and open items (and, for a review round, the reviewer's response).

**When a side session needs a successor.** Check at each round boundary, before sending the session
its next round or follow-up (step 4). Read the context figure in its latest READY note (the side
session measures itself with `get_usage` when it writes the note; an idle session cannot be read
from outside, so do not try). Start a successor instead of sending the follow-up when either holds:
- its context used is at or above `successor_at_context_pct` (config; 60 if the config has none);
- it has compacted since its brief (its note says so).

If the note has no figure (the tool was missing or unavailable), send the follow-up to the same
session and say so in one line; never guess a figure. Report each successor in one line with the
figure that triggered it (away mode: a morning-file line). The old session is then a candidate for
the archive checks below, never archived by this session.

**The same check for this session.** At each still point between READY notes, measure your own
context with `get_usage`. At or above the threshold, or after a compaction, hand off through
carry-on and tell the user which session to talk to.

**When a side session is finished.** All four hold, each measured now, not remembered:
1. Its READY note passed step 5 and was recorded in step 6.
2. Its row needs nothing more from it: no reviewer round, landing, follow-up or open question that
   would go to it. Step 4 sends follow-ups to the session that has the context, so a row still under
   review keeps its session.
3. Everything in its worktree is carried: committed, landed, or saved outside the worktree with a
   SHA-256 that reconstructs the files (the READY note's patch counts once step 5 checked it).
4. It is not working, and no process it started is running (`list_sessions`, config `processes`).

**Then run carry-on's archive checks on it** (carry-on's section "When a handed-off session is
archived": uncommitted work, still in use, open questions, linked sessions). For "still in use",
measure from its READY note's file stamp instead of a handoff block's time.
- **Safe:** recommend archiving it, by title, with the checks that passed and what it made or
  found that the user might want first (links, commands, paths). Present mode: one button per
  session in the next batched question, plus "keep for now"; a general "yes" approves nothing.
  Away mode: the morning file's "Recommended to archive" list; nothing is archived overnight.
- **Hold:** no recommendation. List it with each failing check and what would clear it (present
  mode: in the same question, with no button; away mode: the morning file's "Held" list).

Archive only after the user approves that session by name, and report it in one line.

End of run: every row is recorded or has a morning-file line; the board is current; no process is
left running. Then report: rows done, rows skipped and why, every write made, every decision waiting.
If this session itself should hand off, use carry-on.

## Checks from the first run

Each of these happened in the 11/19-20/2026 run; each is a step above, listed here with its evidence.

| Check | Why |
|---|---|
| Times from file stamps, not note text | A note said it finished at 02:10; its file was stamped 02:01 |
| Status-cell length measured before writing | A ledger cell went over its 1600-character hard budget twice |
| Read code before stating a gate | The coordinator stated a gate from memory that the code contradicted |
| One line or none for "still waiting" turns | Lesson the run itself recorded; the notes read for this draft do not show the turns, so the cost is unmeasured |
| Follow-ups go to the session that has the context | It already holds the row's files, evidence and reasoning |
| Name your own stray processes before blaming another session | A side session read its own 73 orphaned test-runtime processes as another session's run; the coordinator found it |
| Every question asked in the coordinator's session; the coordinator sends reviews after the user's click there (second run) | A side session's send question sat open for hours while the coordinator reported it as "whenever you like"; each answer meant leaving the coordinator's session and finding the way back |
| Clear a side session's open question before messaging it (second run) | A "superseded, don't send" message never reached a side session while its send question was open; the user answered the stale question and the side session sent a duplicate (failed harmlessly) |

## Revisit (after 2 to 3 runs)

Promote, change or retire this skill on evidence. At the revisit, check:
- Did any READY note fail re-measurement? Which step caught it?
- Did any row collide with another writer despite step 2?
- Did away mode ever need a decision it could not defer? What happened?
- Was any tool in "Where it runs" missing or failing, and did the run stop or degrade as the table
  says?
- How long did side sessions wait for build slots and for the gate (which limit held them), and
  did any build collide or hit memory pressure anyway? Did the load watch stop new rows? Was any
  build stopped under critical pressure (exit 76), and did its rerun pass? Set
  `max_parallel_builders`, `max_concurrent_builds`, the gate limits and the abort timing from that.
- Did any side session stall (hung, ended without a note, gone)? Did step 4a's timer catch it, how
  long after it stopped, and did a successor finish the row? Set the `limits` defaults from that.
- Was the model pick wrong for any row (a build that needed a design pass, or the reverse)? Did
  any side session's own rule check still disagree with the coordinator's pick, and what did
  following the rule cost compared with `models`?
- How many morning-file lines did the user answer without needing more context?
- Did the status-cell, time-stamp and code-before-claim checks fire again?
- What context figures did READY notes report per round, and did the successor trigger fire? Set
  `successor_at_context_pct` from those numbers (the 60 default is a guess, added before any run
  measured it).

Record the answers beside this file before changing it.
