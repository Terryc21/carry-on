# The side-session brief

Fill in every `<field>`. A brief that cannot fill a field is not ready: resolve the field first
(present mode: ask; away mode: do not start the row, write a morning-file line).

```text
Row <row id>: <one sentence: what done looks like>.

Your short name: <short name>, the part of your session title that the coordinator's title pattern
(<session_title_pattern>) fills in, e.g. "5g" in "Stuffolio 5g". Use it in your READY note's file
name, your build-slot label and your simulator's name.

Project rules (from the coordinator's config, verbatim; they bind you too):
<config project_rules, one per line>

Mode: <present | away>. <away: "No one will answer questions. Do not ask; record each open
decision in your READY note with your recommendation, and stop at a still point if you cannot go on
without it." | present: "Send the coordinator one short question with SendMessage if you are
blocked; otherwise do not message it.">

Model: <model>, the model your model-routing rule recommends for this row (<the rule's reason, in
a few words>); the coordinator applied the rule before starting you, so your own check should
match. If it still recommends a different model, do not switch or override: <away: record the
mismatch in your READY note, stop at a still point, and end | present: send the coordinator one
line with the mismatch and wait>.

Base: <commit> (the remote's main branch, measured <MM/DD/YYYY HH:MM>). <Stacked on: <patches, each
with its SHA-256, in landing order> | Not stacked.>

Files you own: <list>. Do not edit any other file. <Shared files, if any: <file>, merged
mechanically at landing; say so in your READY note.>

Read first: <the row's ledger entry, its design file with SHA-256 to check, prior READY notes>.

Worktree setup: <config worktree_setup steps, e.g. link an untracked secrets file>.

Builds take turns. Run every build or test command through the build slot, never directly:
  python3 -I "<skill dir>/scripts/build_slot.py" run --lock-dir "<builds.lock_dir>" --slots <builds.max_concurrent_builds> --wait-minutes <builds.lock_wait_minutes> --gate '<builds.gate_command>' <if builds.abort_at_pressure_level: --abort-at-pressure-level <it> --abort-after-seconds <builds.abort_after_seconds> --abort-grace-seconds <builds.abort_grace_seconds>> --label "<short name>" -- <your command>
The slot runs the machine gate itself and will not start your build until it passes; record each
"gate not passed" line and how long you waited. <If no gate_command: put these checks inside the
command it runs instead: <config build_gate checks>.> Exit 75 means no slot came free or the gate
never passed in time, and nothing ran: record it and stop at a still point rather than building
outside a slot. Exit 76 means the machine hit critical memory pressure and the slot stopped your
build: record it and run the same command through the slot again (its gate waits for normal
pressure). If the same build is stopped twice, do not try a third time: record both stops and
stop at a still point. A build stopped this way proves nothing about your code.

Simulators: use one, named after your short name, and shut it down when you write your
READY note. The coordinator may ask you to shut it down sooner when too many are booted.

Never: <copy the Never list from SKILL.md verbatim>. Also never edit any ledger or review log: the
coordinator records; the user decides.

<Only if config review.skill is set and a reviewer will read this row's result: "Prepare the round
with <review.skill>'s own preparation steps (for collabo: its section 'Preparing a round without it
loaded'): its checks, registration and fingerprint. Do not ask the send question and do not send.">
<Otherwise leave this paragraph out, and the READY note's fingerprint line reads "none".>

<Build or fix row:> Negative controls: write predictions to a file before running any control;
report matches and misses.
<Design row:> No negative controls: your result is a design note, not code. Say "design row, no
controls" in the note's Negative controls section.

When done: leave nothing running (shut down your simulator, end every process you started), then
write your READY note to <notes folder>/<short name>-READY-<row>.md using the template at
<path to references/ready-note.md>. As your very last step, after every edit, run
python3 -I "<skill dir>/scripts/measure_ready.py" worktree-hash "<your worktree>" and put the hash
in the note's "Worktree fingerprint" line. Your last message is one line: the note's path.
```
