# The project config

One JSON file per project, `.claude/orchestrator.json` (or `.orchestrator.json`), found by walking
up from the working directory, never above the home folder. `config.example.json` beside SKILL.md is a filled-in example. Keys
starting with `_` are comments and are ignored.

**Null or missing.** A field marked *optional* below may be null or left out; the step that uses it
then does what the last column says, and the coordinator names every skipped step in step 0's
restatement. A *required* field that is missing stops the run at setup, with a line naming it.

**Paths** may start with `~`. **Placeholders** are filled in by the coordinator before a command
runs or a path is used:

| Placeholder | Becomes | Used in |
|---|---|---|
| `{date}` | Today, `YYYY-MM-DD` | `morning_file`, `ledgers.backup_pattern` |
| `{session}` | This (coordinating) session's short name | `morning_file` |
| `{number}`, `{letter}` | The next session's number and letter | `session_title_pattern` |
| `{ledger}` | The ledger file being backed up or verified | `ledgers.backup_pattern`, `ledgers.verifier` |
| `{slug}` | A short word naming the change, e.g. the row id | `ledgers.backup_pattern` |
| `{handoff}` | The handoff path from a READY note | `review.fingerprint_command` |

## Fields

Types: *string*, *number*, *list of strings*, *argv* (a list of strings run without a shell: the
first is the program, so a single string would be run as one program name), *shell string* (one
string run by a shell, quoting and all). A default applies when the field is missing or null.

| Field | Type | Required? | Default | Used in | What it is | If null or missing |
|---|---|---|---|---|---|---|
| `project` | string | required | none | everywhere | The project's name, used in reports | Stop |
| `git_root` | string (path) | required | none | step 1 | The repository root | Stop |
| `main_branch`, `remote` | string | required | none | step 1 | Where the base commit is measured (`git ls-remote <remote> <main_branch>`) | Stop |
| `user_name` | string | optional | "you" | morning file, questions | How to address the user | Default |
| `reviewer_names` | list of strings | optional | [] | step 7 | Names used for reviewer sends | Sends listed without a name |
| `session_title_pattern` | string | required | none | step 3 | Side-session titles, e.g. `MyApp {number}{letter}`. The next title: read every live and archived title with `list_sessions`, take the highest number and letter, and count up one letter (after z, number plus one and back to a). A side session's short name is its title's filled-in part | Stop |
| `notes_dir` | string | required | none | steps 2, 3, 4a, 5 | Where READY notes go: an absolute path, or `"app"` for the shared notes folder the desktop app gives this group of sessions (its path appears in this session's instructions; read it from there, and if it is not given, use an absolute path instead) | Stop |
| `morning_file` | string (path) | required in away mode | none | step 7 | The away-mode decision file | Away mode refuses to start |
| `standing_permissions_source` | string (path) | required in away mode | none | steps 0, 8 | The user's written permission to start the approved rows and successors while away | Away mode refuses to start; in present mode each start or successor is a question |
| `carry_on_config` | string (path) | optional | none | steps 8, end | carry-on's config, for still points and this session's own handoff | Hand off by hand, said in the report |
| `models.build`, `models.design` | string | optional | none | step 2 | Models used only when the user has no model-routing rule | Ask (away mode: do not start the row) |
| `successor_at_context_pct` | number | optional | 60 | step 8 | Context level that sends the next round to a successor | Default |
| `builds.max_parallel_builders` | number | optional | 3 | step 3 | Build rows running at once | Default |
| `builds.max_concurrent_builds` | number | optional | 1 | step 3, slot | Build slots on the machine. With a gate that refuses while any build process runs (`--no-process xcodebuild`), more than 1 has no effect: the gate holds every second build | Default |
| `builds.lock_dir` | string (path, local disk) | optional | `~/.claude/orchestrator-locks` | slot | Folder of slot lock files, shared by every project on the machine | Default |
| `builds.lock_wait_minutes` | number | optional | 60 | slot | How long a build waits for a slot and a passing gate | Default |
| `builds.gate_command` | shell string | optional | none | slot | Must exit 0 before a build starts; exit 2, 126 or 127 means the gate itself is broken (slot exits 77). `scripts/machine_gate.py check ...` is a ready gate | Only the brief's prose checks (`build_gate`); said in step 0 |
| `builds.watch_disks` | list of strings (paths) | optional | [] | step 4a | Disks the load watch reads | No disk watch |
| `builds.abort_at_pressure_level` | number | optional | 0 (off) | slot | Memory-pressure level that stops a running build (macOS: 4 = critical) | Off |
| `builds.abort_after_seconds`, `builds.abort_grace_seconds` | number | optional | 60, 30 | slot | How long pressure must hold before the stop, and the wait between the polite and the forced stop | Defaults |
| `limits.check_interval_minutes` | number | optional | 30 | step 4a | Timer between stall and load checks | Default |
| `limits.stall_minutes` | number | optional | 60 | step 4a | No activity for this long means hung | Default |
| `limits.max_attempts_per_row` | number | optional | 2 | step 4a | Sessions per row, the first included | Default |
| `limits.max_corrected_notes` | number | optional | 2 | steps 4a, 5 | Corrections a READY note may get | Default |
| `limits.max_sessions_per_run` | number | optional | 8 | step 4a | Side sessions per run, successors included | Default |
| `limits.max_run_hours` | number | optional | 10 | step 4a | Run length before new starts stop | Default |
| `limits.stop_starting_at_plan_pct` | number | optional | 90 | step 4a | Plan usage that stops new starts | Default |
| `limits.stop_at_pressure_level` | number | optional | 4 | step 4a | Memory pressure that pauses new rows | Default |
| `limits.max_booted_simulators` | number | optional | 2 | step 4a | Booted simulators before owners are asked to shut theirs | Default |
| `ledgers.dir` | string (path) | optional | none | steps 0, 1, 6 | Folder holding the ledgers | No ledger: rows only from the user; step 6.1 records nothing (the morning file carries the text) |
| `ledgers.files` | list of strings | optional | [] | steps 0, 1, 6 | Ledger file names in `ledgers.dir` the run reads and writes | As above |
| `ledgers.backup_pattern` | string | required with ledgers | none | step 6.1 | Backup name before any ledger edit (`{ledger}`, `{date}`, `{slug}`) | Stop before the first ledger write |
| `ledgers.verifier` | argv | optional | none | steps 1, 6.1 | Checks a ledger (`{ledger}`) and prints JSON | Skip the gate reading and the after-write check; say so |
| `ledgers.status_cell_budget` | object `{soft, hard}` of numbers | optional | none | step 6.1 | Character limits for a status cell | No length check; say so |
| `ledgers.release_blocking_marker` | string | optional | none | steps 0, 6.1 | Text marking a release-blocking row, e.g. `🚢 THIS` | No row treated as release-blocking |
| `review.skill` | string | optional | none | brief, steps 5, 6.2, 7 | The review skill side sessions prepare rounds with | No review rounds: no fingerprint, no review log, no sends |
| `review.status_command` | argv | optional | none | step 1 | Prints the review state | Skip that reading |
| `review.fingerprint_command` | argv | optional | none | step 5 | Prints a handoff's fingerprint (`{handoff}`) as its last line | Fingerprint check skipped, said in the record |
| `review.edit_command` | argv | optional | none | step 6.2 | The review skill's own tool for editing its log | Step 6.2 skipped; never hand-edit instead |
| `review.status_file` | string (path) | optional | none | step 2 | The review log, checked for a live entry on the row | Ownership uses sessions and ledger only |
| `board.url` | string | optional | none | step 6.3 | The status board | Board refresh skipped |
| `board.build_command` | argv | optional | none | step 6.3 | Rebuilds the board's data | Board refresh skipped |
| `board.upload` | string (plain words) | optional | none | step 6.3 | Upload steps the coordinator follows by hand | Board refresh skipped |
| `build_gate` | list of strings (plain words) | optional | [] | brief | Gate checks written out, used only when `builds.gate_command` is missing | No gate at all; said in step 0 |
| `processes` | list of strings | optional | [] | steps 4a, 5 | Exact process names to look for when re-measuring | Stray-process reading skipped |
| `single_writer_files` | list of strings (paths) | optional | [] | step 2 | Files every row edits, shared only by mechanical merge | None |
| `worktree_setup` | list of strings (plain words) | optional | [] | brief | Steps a fresh worktree needs before it can build | None |
| `project_rules` | list of strings | optional | [] | setup, brief | Rules the coordinator and every side session follow | None |

## A filled-in gate

`builds.gate_command` is one shell string, so paths with spaces need their own quotes inside it.
Use the skill's absolute installed path. A macOS example (memory pressure normal, CPU at least
15% idle, no other xcodebuild, at least 15 GB free on the system disk, under 90% used on a build
disk):

```json
"gate_command": "python3 -I \"/path/to/skills/orchestrator/scripts/machine_gate.py\" check --max-pressure-level 1 --min-cpu-idle 15 --no-process xcodebuild --disk \"/:15G\" --disk \"/Volumes/Build Disk:90\""
```

Side sessions never type this string: they pass `--config` to `build_slot.py`, which reads it.
