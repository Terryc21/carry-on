---
name: carry-on
description: Hand a coding session off safely. Measures everything still open in the project (uncommitted files in every git worktree, branches the server lacks, stashes, running builds, review turns, the release gate, ledger rows changed today), makes sure each item is carried by the plan, a ledger row, or a checked copy outside its worktree, prepends a short dated block to the project's continuation file, runs its lint, and names the next session. Never commits, pushes, archives, deletes or discards anything; those stay questions for the user. Use when the user says "hand off", "carry on in a new session", "wrap up this session", "close this session", "write the continuation", or "carry-on".
---

# carry-on: a session handoff that measures before it closes

A session that closes with work still open leaves that work in places nobody looks: a worktree's
uncommitted files, a branch the server never received, a question still waiting for an answer. The
work goes stale against a moving main branch, or a later session redoes it and the two collide. Each
of those items is usually one command away from being seen. This skill runs the commands, and it
turns "carried" into something checked rather than something remembered.

**What this skill never does, at any step:** commit, push, close or archive a session, remove a
worktree, delete a branch, drop a stash, discard a file, change the status of a release-blocking
ledger row, or send anything to a reviewer. Each is a question for the user, asked once at the end
(step 7). Finishing and committing work is the session's normal job, done *before* this skill runs,
under the project's usual rules. When it was not done, the skill does not commit it either: it saves
a checked copy (step 3) and asks (step 7). Once the handoff is written, this session stops writing
(step 8).

## Setup: the project config

The script reads a JSON config (see `config.example.json` beside this file and the README). It looks
for `--config`, then `$CARRY_ON_CONFIG`, then `.carry-on.json` or `.claude/carry-on.json` walking up
from the current directory. If none exists, say so and offer to write one from the example; do not
guess paths.

The config names: the git root, the plan file pattern, the continuation file and its lint command, a
folder for saved copies (`safe_copy_dir`), optional ledgers and their verifier, optional review-status
tools, the session-title pattern, and `project_rules`: project-specific rules the script prints at
the top of its report. **Read and follow those rules;** where one conflicts with this file, the
project's rule wins.

Script: `scripts/session_inventory.py` in this skill's folder (when installed by symlink, for example
`~/.claude/skills/carry-on/scripts/session_inventory.py`).

---

## Step 0. Refuse while something is still moving

Hand off only from a still point. **Stop and say why in one line** if any of these holds; resume
when it clears:

1. **A background run this session started is still going:** a background shell command, a subagent,
   a workflow, a monitor, or a session this one started that is still working. You know your own;
   check them, don't assume.
2. **A file is half-written:** an edit this session made whose step is unfinished (a patch applied to
   some files but not all, a rename with callers not yet updated, an edit whose build or test this
   session meant to run and hasn't). Also check mechanically, in each worktree this session touched:
   ```bash
   W="<worktree or main checkout>"
   git -C "$W" diff --check | head                       # conflict markers, whitespace damage
   find "$W" \( -path "$W/.git" -o -path "*/worktrees" -o -name build -o -name DerivedData -o -name node_modules \) -prune \
     -o \( -name '*.rej' -o -name '*.orig' \) -print | head   # leftovers of a half-applied patch
   ```
   Empty output from both is the pass. Without the prune, `find` walks every nested worktree and
   build folder and can take minutes.
3. **A ledger or plan edit is mid-flight:** a backup taken but the edit not yet made or verified.

The refusal names the run or file and what will finish it, for example "Not handing off: the test
suite I started at 06:20 is still running (pid 81527); I'll continue when it reports." It is a
statement, not a question.

**Handing off around a long run, only when the user chooses it.** When the blocker is a run (1), the
refusal also names one alternative: hand off now and let the next session own the run. Take it only
on the user's words. The run qualifies only if its result lands somewhere the next session can read
(a log file, a test result bundle, an exit-status file). A subagent or workflow whose result returns
only to this session does not qualify: wait for it. Record the run as an open item (pid, working
directory, start time, what it checks, where its result lands, how to tell it has finished); the
continuation block's "Carried" list carries it, marked `in flight`. Whether a run survives its session
being archived is not measured, so step 7 does not offer to archive this session while it is going.
Half-written files (2) and ledger edits mid-flight (3) have no such exception: finish them first.
Reverting one is the user's decision.

⚠️ The script's RUNNING list shows build and test processes on **the whole machine**. Another
session's run does not block this handoff. Tell them apart by working directory
(`lsof -a -p <pid> -d cwd -Fn` on macOS, `readlink /proc/<pid>/cwd` on Linux). A run in a worktree
this session never used belongs to someone else.

## Step 1. Measure

```bash
python3 "<this skill's folder>/scripts/session_inventory.py"
python3 "<this skill's folder>/scripts/session_inventory.py" --json > "<scratch dir>/inventory.json"
```

Read-only. It reports, as configured: uncommitted files in the main checkout and every worktree
(build folders and tool state counted separately), stashes, branches with commits not on main and
whether the server has them (`git ls-remote`, not cached refs), build and test processes running,
review status and status-file items whose next owner is the agent or the human, the release gate,
ledger rows changed since today's first backup, and name-mention coverage hints.

Its last line lists what it cannot measure. Carry that line into the report: silence reads as clean.

## Step 2. Attribute every open item

For each item the script lists (each dirty worktree, each branch ahead of main, each stash, each
review item waiting on the agent, each ledger row changed today, each pending question), decide
whose it is:

| Owner | How to tell | What this handoff does |
|---|---|---|
| **This session** | You made it: your edits, your branch, your review round | Must be carried (step 3) |
| **Another live session** | Other sessions you can list; a running process whose working directory is that worktree; file times newer than your last touch | Name that session in the report; do not carry or touch its work |
| **Nobody (orphan)** | No live session claims it, and the plan does not say whose it is | Carry it as if it were this session's (step 3), and say it was orphaned |

A worked case: a worktree showed 25 uncommitted files against a saved patch of 22, which looked like
3 files about to be lost. They were not lost: another session had edited them minutes earlier and
was running its test suite in that worktree at the time. Check before calling anything stranded.

## Step 3. Make sure each item is carried

An item of this session (or an orphan) is carried when **at least one** of these is true, checked
just now:

- **(a) The plan names it.** The plan is the newest file matching `plan_glob`. Quote the plan line,
  with its section.
- **(b) A ledger row carries it.** Give the row ID and its status, **read from the ledger now**, not
  from memory or from this session's earlier reading. Rows change under you; the script's LEDGER
  ROWS CHANGED section shows what moved today.
- **(c) A copy is saved outside its worktree,** in `safe_copy_dir`, as a patch or a git bundle, with
  its SHA-256, and **checked**: every file in the worktree's `git status` is in the patch (compare
  the file lists), and the patch applies (`git apply --check` in a scratch copy) or the bundle
  verifies (`git bundle verify`). A patch saved before later edits does not carry those edits.

⚠️ The script's COVERAGE HINTS are name mentions only. "Mentioned in plan" means the worktree's name
appears there, not that every file in it is described. Read the line.

**If an item is not carried, carry it, then re-check:**

- Missing from the plan and the ledgers → add a ledger row in the project's ledger format, backing
  the ledger up first and running its verifier after, as `project_rules` describe. A new row is a
  record of deferred work. **Changing an existing release-blocking row's status is the user's
  decision:** propose it in step 7.
- The plan is the user's. Do not rewrite its steps. If an item belongs in the plan, add a dated line
  under a heading `## Carried at handoff (<date>, "<session>")` at the end, naming the item and where
  its work lives. A step that would need to change is a question for the user.
- Uncommitted work with no saved copy → save it to `safe_copy_dir` without touching the worktree's
  index, record each SHA-256, and check it as in (c):
  ```bash
  W="<worktree>"; X="<safe_copy_dir>"; B="<item>-<session>-YYYY-MM-DD"
  git -C "$W" diff HEAD --binary > "$X/$B.patch"                                   # tracked changes
  git -C "$W" ls-files --others --exclude-standard -z \
    | grep -zvE '(^|/)(build|DerivedData|\.build|node_modules|\.claude|dist|\.venv)/|\.log$' \
    > "$X/$B-untracked.list"                                                        # new files, NUL-separated
  tr -cd '\0' < "$X/$B-untracked.list" | wc -c                                      # how many: if 0, stop here
  (cd "$W" && tar -czf "$X/$B-untracked.tgz" --null -T "$X/$B-untracked.list")     # one tar run reads the whole list
  tar -tzf "$X/$B-untracked.tgz" | wc -l                                            # must equal the count above
  shasum -a 256 "$X/$B.patch" "$X/$B-untracked.tgz"
  ```
  🛑 Keep the `grep -zv` filter. Build folders and tool state are often untracked but not ignored
  inside worktrees: in testing, one worktree listed 49,393 untracked files without the filter and
  exactly one real new file with it. Skip the tarball when the filtered list is empty.

  🛑 Never feed the list to `xargs tar -czf`. xargs splits a long list into batches and runs `tar`
  once per batch, and each run overwrites the archive: in testing, 6,000 new files produced a
  tarball holding the last 1,000, with exit status 0. `tar --null -T <list>` reads the whole list in
  one run. If the two counts differ, the copy is not a carrier; do not go on to step 4.
- Branch commits the server lacks → `git bundle create "<safe_copy_dir>/<item>-YYYY-MM-DD.bundle" <main>..<branch>`
  and `git bundle verify` it. Do not push the branch; that is a question for the user.
- A pending question to the user → it goes in the continuation block's "Questions" list (step 4)
  verbatim, with the session it came from.

Then report a table, one row per item: item · owner · carried by (plan line / row ID + status / saved
copy + SHA-256) · checked how. **An item with an empty "carried by" cell blocks step 4.**

A saved copy protects this session's own uncommitted work from loss; it does not commit it. Mark
those rows `uncommitted` in the table. Step 7 asks about committing them before anything else, and
step 6 needs the answer: a next session started in its own new worktree begins from the branch tip
and does not see uncommitted files.

## Step 4. Prepend the continuation block

File: `continuation_file` from the config. Read its first block first, every time: the format drifts
and the newest block is the model to follow. If the file does not exist yet, ask before creating it.

**Keep the block short: about 15 to 25 lines.** It points to the plan and the ledgers; it does not
restate them. A long block is how continuation files grow to thousands of lines and hide stale claims.

Put it directly under the file's title line, above the previous newest block. Default shape (follow
the file's own format where it differs):

````markdown
## <date> <time> <zone> · "<this session>": **<one sentence: what changed, what is open>.** Next session: **"<next session>"**

*Supersedes, for <lane>, the <date> "<previous session>" block's <section>. Everything else in that block stands.*

### Verify first (measure; don't trust)
```bash
python3 "<this skill's folder>/scripts/session_inventory.py"
```
Plan: `<plan path>` (next: <section>, <step>)

### Carried (where each open item lives)
- <item>: plan <section> / row <ID> (<status>, read <time>) / saved `<path>` (SHA-256 `<first 12>`)
- Owned by another live session, not carried here: <item> ("<session>")

### Questions for <user>
- <question, verbatim from where it was asked, with the session name>
````

Rules for the block:
- Take the time from `date`; never type it from memory.
- Every path in it must exist (`ls` each one): a dangling pointer sends the next session nowhere.
- Facts in it were measured in this session, or are marked as not measured. No counts or version
  numbers unless the script just printed them, and then say when they were measured.
- Edit safely: copy the file to a scratch location first; re-read its first lines right before
  writing; if another session prepended a block meanwhile, put yours above theirs and keep theirs
  whole. Insert at the title line with a targeted edit, never a whole-file rewrite.

## Step 5. Run the continuation lint

Run `continuation_lint` from the config, if set. Fix an error your block caused (usually a path that
does not exist). An error in another session's block is reported, not fixed. Warnings that predate
this handoff are reported as pre-existing. With no lint configured, say so.

**An error your block caused that you cannot fix blocks steps 6 and 7,** the same way an uncarried
item blocks step 4: report it in the lint's own words and stop. A next session's brief must not point
at a block that fails its own lint. An error in another session's block does not block.

## Step 6. Name the next session

Use `session_title_pattern` from the config, for example `"MyApp {number}{letter}"`. Find the latest
title in use from the live session list (in Claude Code's desktop app: `list_sessions`), not from
memory and not from the continuation file, which lags. Take the next letter; after `z`, the number
goes up and the letter restarts at `a`. With no pattern configured, propose a name and say it is a
proposal.

**Offer to start it, every time.** The handoff ends by offering the next session as something the
user can start with one click, not as a name they must remember to act on. Write its brief from the
continuation block (where to start, the verify-first commands, what is waiting on the user, what done
looks like) and put it to the user in step 7's question (after the commit choice, when there is
one), or, where the host has
a way to propose a session (in Claude Code's desktop app: `start_session` with
`initiation: "own_initiative"`, which shows a card the user starts), as that card. Starting it is the
user's act: never start the session on silence or on a general "go ahead", and skip the offer only
when the user has already said where the next session runs or that none is wanted. *(Added
11/13/2026: the earlier wording, "If the user wants it now, offer it", gave no trigger, so handoffs
ended silent and the user had to type the start request themselves.)*

**How to start it.** Start it fresh, with the brief as its whole context (in Claude Code's desktop
app, `context: "fresh"`). A handoff usually happens because this conversation has grown long, and a
fork would carry that length into the new session. Where it runs depends on step 7's commit answer:
- This session's work is committed, or there was none: follow the project's usual rule for
  worktrees.
- This session's uncommitted work remains: a session in its own new worktree will not see it. Either
  start the next session in this checkout (`use_worktree: false`; step 8 keeps this session from
  writing to it), or start it in its own worktree with a brief that names the saved copy, its
  SHA-256, and the commands that check and apply it (`git apply --check`, then `git apply`, then
  `tar -xzf` for the untracked-files tarball when there is one). Say which in the offer.

## Step 7. Report, then ask

Report in this order:
1. Step 0's checks passed, in one line (or the run handed off `in flight`, named).
2. The carried table (step 3).
3. The block's header line and the lint result.
4. The next session's name.
5. What the script could not measure.

Then put the user's decisions as **one** question with choices, in this order:

1. **Commit this session's own work,** whenever step 3 marked a row `uncommitted`. Name the worktree
   and the files. It comes first because the answer decides where the next session can start (step 6).
2. **Start the next session now** (step 6), whenever the handoff left work for one, with "later" as
   its alternative.
3. The typical ones, each only when the report measured a reason for it (list below).

- archive this session (and any sessions it started that have finished). Not while a run handed off
  `in flight` (step 0) is going. What archiving does to a worktree's files is not measured here, so
  while this session's uncommitted work lives only in its worktree and a saved copy, say so beside
  the choice;
- remove worktrees whose work is on main or saved elsewhere (name each path);
- delete branches already on main (the script's "leftovers"), or push or bundle ones the server lacks;
- drop stashes (show `git stash show -p stash@{n} | head` first);
- status changes for release-blocking ledger rows that this session's evidence supports.

Never act on any of these on silence or on a general "go ahead": each needs the user's words naming it.

## Step 8. After the handoff: this session stands down

Once the block is written and step 7's question is asked, the carried items belong to the next
session, or, if none is started, to the continuation block. This session stays open until the user
archives it, and it can still be woken: in Claude Code's desktop app, a session that started another
gets a turn each time that one finishes a turn, with an invitation to carry on. Being woken is not
the work coming back.

What this session still does:
- answers the user's questions;
- runs a closing action from step 7 that the user names;
- passes a message to the next session when the user asks.

What it does not do, however it was woken: edit files, start runs, add ledger rows, or take plan
steps. When a note arrives from the next session, report it in one line and stop.

**Taking the work back** happens only on the user's words ("continue here", "cancel the handoff").
Then, before the first new edit:
1. If the next session was started and may be working, ask the user to stop it, or message it to
   stand down and wait for its reply. Two sessions never write to one worktree.
2. Prepend a one-line block above the handoff block, with the time from `date`, and run the lint
   (step 5):
   `## <date> <time> <zone> · "<this session>": **Handoff of <time> taken back; work continues here.** The block below no longer names the next session; its Carried list stands until the next handoff.`

Without that line, the newest block names a session that never ran, and the next reader trusts it.
