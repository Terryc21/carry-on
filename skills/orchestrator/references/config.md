# The project config

One JSON file per project, `.claude/orchestrator.json` (or `.orchestrator.json`), found by walking
up from the working directory. `config.example.json` beside SKILL.md is a filled-in example. Keys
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

| Field | Required? | Used in | What it is | If null or missing |
|---|---|---|---|---|
| `project` | required | everywhere | The project's name, used in reports | Stop |
| `git_root` | required | step 1 | The repository root | Stop |
| `main_branch`, `remote` | required | step 1 | Where the base commit is measured (`git ls-remote <remote> <main_branch>`) | Stop |
| `user_name` | optional | morning file, questions | How to address the user | "you" |
| `reviewer_names` | optional | step 7 | Names used for reviewer sends | Sends are listed without a name |
| `session_title_pattern` | required | step 3 | Side-session titles, e.g. `MyApp {number}{letter}` | Stop |
| `notes_dir` | required | steps 2, 3, 4a, 5 | Where READY notes go: `"app"` means the shared notes folder the desktop app gives this group of sessions; otherwise an absolute path | Stop |
| `morning_file` | required in away mode | step 7 | The away-mode decision file | Away mode refuses to start |
| `standing_permissions_source` | optional | step 8 | The user's written permission to start successors | No successors: each one becomes a question |
| `carry_on_config` | optional | steps 8, end | carry-on's config, for still points and this session's own handoff | Hand off by hand, said in the report |
| `models.build`, `models.design` | optional | step 2 | Models used only when the user has no model-routing rule | Ask which model (away mode: do not start the row) |
| `successor_at_context_pct` | optional | step 8 | Context level that sends the next round to a successor | 60 |
| `builds.*` | optional | step 3 | Parallel-build caps, slot lock folder, gate command, watched disks, memory-pressure abort; see SKILL.md step 3 | Defaults in SKILL.md; no `gate_command` means the brief's prose checks only; `abort_at_pressure_level` 0 or missing means no abort |
| `limits.*` | optional | step 4a | Timer, stall, attempt and run limits | Defaults in SKILL.md step 4a |
| `ledgers.dir`, `ledgers.files` | optional | steps 0, 1, 6 | Where the ledgers are and which ones the run reads and writes | No ledger: rows come only from the user, and step 6.1 records nothing (the morning file carries the text instead) |
| `ledgers.backup_pattern` | required with ledgers | step 6.1 | Backup file name before any ledger edit | Stop before the first ledger write |
| `ledgers.verifier` | optional | steps 1, 6.1 | Command that checks a ledger and prints JSON | Skip the gate reading and the after-write check; say so |
| `ledgers.status_cell_budget` | optional | step 6.1 | Soft and hard character limits for a status cell | No length check; say so |
| `ledgers.release_blocking_marker` | optional | steps 0, 6.1 | Text marking a release-blocking row, e.g. `🚢 THIS` | No row is treated as release-blocking; step 0 proposes rows in ledger order |
| `review.skill` | optional | brief, steps 5, 6.2, 7 | The review skill side sessions prepare rounds with | No review rounds: no fingerprint, no review log, no sends |
| `review.status_command` | optional | step 1 | Prints the review state | Skip that reading |
| `review.fingerprint_command` | optional | step 5 | Recomputes a handoff's fingerprint (`{handoff}`) | Fingerprint check skipped, said in the record |
| `review.edit_command` | optional | step 6.2 | The review skill's own tool for editing its log | Step 6.2 skipped; never hand-edit the log instead |
| `review.status_file` | optional | step 2 | The review log, checked for a live entry on the row | Ownership check uses sessions and ledger only |
| `board.url`, `board.build_command`, `board.upload` | optional | step 6.3 | The status board, its build command, and plain-words upload steps the coordinator follows | Board refresh skipped |
| `build_gate` | optional | brief | Plain-words gate checks, used only when `builds.gate_command` is missing | No gate at all; say so in step 0 |
| `processes` | optional | steps 4a, 5 | Build and tool process names to look for when re-measuring | Stray-process reading skipped |
| `single_writer_files` | optional | step 2 | Files every row edits, shared only by mechanical merge | None |
| `worktree_setup` | optional | brief | Steps a fresh worktree needs before it can build | None |
| `project_rules` | optional | setup, brief | Project rules the coordinator and every side session follow | None |
