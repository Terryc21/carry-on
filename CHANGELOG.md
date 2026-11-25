# Changelog

## Unreleased

- carry-on: hand-off limits are counted from a **takeover baseline** (the user's decision, 11/25/2026).
  A session's baseline is its first `get_usage` reading after it has read what its brief or handoff
  note says to read first, and before its first change. It hands off at an item boundary past
  baseline + `successor_after_takeover_tokens` (default 250,000), or mid-item past the absolute
  `successor_hard_ceiling_tokens` (default now 650,000, was 400,000), whichever comes first. An
  orchestrator coordinator has its own pair, `coordinator_successor_after_takeover_tokens` (500,000)
  and `coordinator_successor_hard_ceiling_tokens` (850,000), which never fall back to the worker keys.
  The block's measured line now carries baseline, work since baseline, total and the hand-off point,
  and the next session's brief tells it to take its own baseline. The script takes
  `--takeover-baseline`, `--context` and `--coordinator`, prints both roles' limits and this session's
  point, and checks each ceiling is above its after-takeover figure. Its JSON replaces the two
  top-level `successor_*` fields with a `handoff` object. `successor_at_context_tokens` is deprecated:
  still read, as `successor_after_takeover_tokens`, with a "!" note in the report. Before, a fresh
  coordinator spent 184,000 to 208,000 tokens on its opening reads, so a 250,000 line counted from zero
  left it 40,000 to 65,000 tokens of work, and one review round needed seven sessions. The README
  has a new section, "When to hand off", with both roles' limits.

- carry-on: a hard ceiling, `successor_hard_ceiling_tokens` (config; default 400,000, the
  orchestrator's key and default). Past it, the skill recommends handing off mid-item at the next
  still point instead of waiting for the item to finish; the block says "handoff: context" and names
  the step reached, and its Dead ends section carries what was ruled out. The script checks the
  ceiling is above `successor_at_context_tokens` and prints both. Before, a long hunt that never
  reached an item boundary could grow without limit, since the 250,000 line waits for one.

- carry-on: a required **Dead ends** section in every handoff block: each approach tried and dropped,
  what ruled it out, and what would reopen it, or "None this session". Before, a block carried
  conclusions only, so a successor could retry a path its predecessor had already closed, most of
  all when a long hunt handed off mid-item.
- carry-on: hand off past `successor_at_context_tokens` (config; default 250,000, the orchestrator's
  key and default), at the next item boundary (cost rule R2). The skill measures this session with
  `get_usage` and writes its context size and the week's "all models" use and reset (R9) in the
  block's new measured line; the script validates the key and prints the value in use. A ready
  review round whose item's target release moved is named with both targets and offered for holding
  or retiring (R5); the skill never retires a round itself. Before, a session could run to 500,000
  tokens or more with nothing suggesting a handoff, and a round could sit ready for an item already
  moved to a later release.
- carry-on: the RUNNING list finds a test run whose launcher option takes a value before the
  program: `python3 -W ignore -m pytest`, `uv run --with coverage pytest`,
  `node --require ts-node/register …/jest.js`. Before, the option's value was taken for the program
  and the run was missed (review finding 4, rechecked 11/23/2026).
- carry-on: check (c) says how a new file counts as saved: the recipe's two counts match, or it sits
  under a folder the "left out" line names.

- orchestrator: a README of its own (`skills/orchestrator/README.md`), linked from the main README's new
  "Also in this repository" section.
- orchestrator: the shared Never list now matches how approvals work. Commit, push or merge, a
  release-blocking row's status change, and archiving are allowed only on the user's own quoted word
  naming that change, row or session (archiving also needs the session's work saved outside its
  worktree); tag, deploy, secrets and remote config stay absolute. New: never delete or discard a
  worktree, branch, stash or file the session did not create unless the user names it. Before, the list
  read as absolute, so in the second run (11/21/2026) every landing, close and archive the user
  approved broke its letter, and deleting another session's leftovers was not covered at all.
- orchestrator: everything reaches the user in the coordinator's session, as option cards. Side
  sessions no longer ask the user directly: they send the coordinator their question with its options
  and recommendation, and it asks the user and relays the answer word for word. The coordinator is now
  the session that sends reviewer rounds: it asks the review skill's own send question with the
  recomputed fingerprint and, after the user's own click there, runs that skill's authorize and send
  steps (the shared Never list keeps "send to a reviewer" for side sessions, with this one coordinator
  exception). Only what cannot be done in the coordinator's session (a device step, a question a side
  session asked anyway) goes in a "Waiting for you in other sessions" block at the top of the reply,
  each with a card. The morning file gains a section 0 for open questions. Before, a send question
  sat open in a side session for hours while the coordinator reported it as "whenever you like", and
  each answer meant leaving the coordinator's session (second run, 11/21/2026). Every relayed card
  also offers "Discuss in <session>" for when the user wants the side session's full context: ordinary
  decisions may be answered there (the side session reports the exact words), but a reviewer send is
  only discussed there and still approved in the coordinator, so one session alone sends.
- Step 3's saved copy no longer drops new files silently. The untracked list now comes from
  `session_inventory.py --untracked-list`, which filters with the project's `untracked_noise_regex`
  (the same pattern as the report) and prints a "left out" line naming each skipped folder; `--keep`
  saves a skipped folder. Before, a filter written into SKILL.md left out every new file under
  `.claude/`, `build/` or `dist/`, and the count check passed because both counts used the filtered
  list (reproduced: a new `.claude/commands/` file was missing from the tarball, counts 2 = 2).
- A mistake in an optional config section (`ledgers.verifier` and `gate` without `dir`, a
  `value_regex` with no capture group, a command given as a string, an invalid regex) is reported as
  a bad config, exit 2. Before, the first two crashed with a traceback partway through the run.
- The RUNNING list finds test runs started through a launcher: `python3 -m pytest`,
  `python3 -m unittest`, `npx jest`, `uv run pytest`. Before, only the command's first word was
  checked. `unittest` is in the default list.
- First tests: `tests/test_session_inventory.py`, 27 tests on throwaway git repositories.
- Step 4's transcript finder now searches for the header as a transcript stores it (JSON-escaped,
  `\"` for each quote, non-ASCII kept). The raw header, which contains the session name in quotes,
  never matched, so every handoff would have left the transcript line out. Retested with a header
  holding quotes and `·`: one match, the writing session; the raw form matched none.
- The archive "Still in use" check now has a snippet that counts only what a person wrote after the
  handoff. Tool results, loaded skill text and app notices are also logged as user records (153 of
  187 in one transcript) and would have marked every candidate Hold.
- Step 0 no longer says step 7 might offer to archive the handing-off session; it never does.
- README: the `status_format: "collabo"` option is described as a parser for one private, unpublished
  review tool, to be left unset. Before, it read as an option any reader could use.
- New "Where it runs" section: which steps need the desktop app's session tools (starting the next
  session from a card, detaching it, marking the old session, archiving, transcript search) and what
  happens elsewhere. A missing desktop-only tool skips its step; it never stops a handoff. The
  archive section and its step 7 choice are marked desktop app only.
- The sample archive offer uses "MyApp 12c" and "MyApp 12b" instead of one real project's sessions.
- A handed-off session is no longer offered for archiving at its own handoff. It stays open through
  the next two handoffs and is offered at the third, by title; only the user's words naming it archive
  it. Before, step 7 offered "archive this session" at once, which is when the least is known about
  what the next session will need from it, and in the desktop app it also archived the next session
  whenever that one was idle.
- Each archive offer shows a verdict measured during the handoff, Safe or Hold, with its reasons:
  uncommitted work nothing carries, use after its handoff, unanswered questions, sessions still
  attached. Hold sessions get no archive button; the user can still name one to archive it. A closing
  note says that archiving can be undone and transcripts stay searchable, but not forever.
- At handoff, the next session is detached once started, so it is not archived with the old one and
  no longer wakes it; the old session's title is marked "handed off → <next>".
- A session running in an app-made worktree never starts the next session in that worktree.
- The continuation block gains "Made or found this session" (full paths), an optional kept-passages
  file for prose, accepted decisions or evidence that exist only in the conversation, and the
  session's transcript path, found by searching for the block's own header line.
- New section, "Getting something back from an earlier session": continuation blocks, then the
  session itself if open, then its transcript, then a search across sessions (archived ones
  included), and restoring a session only to continue it.
- What archiving does is now stated, from the desktop app's tool descriptions, in the new "When a
  handed-off session is archived" section, replacing step 7's "not measured" note.
- The handoff now ends by offering to start the next session (step 6, and the first option of
  step 7's question), with a brief written from the continuation block. Before, step 6 said "If the
  user wants it now, offer it", which gave no trigger, so handoffs ended without one.
- New step 8: after the handoff, the old session stands down. It answers, relays and runs the closing
  actions the user names, but it no longer edits, even when the next session's turns wake it. Taking
  the work back needs the user's words and a one-line block in the continuation file saying the
  handoff was taken back.
- Step 7 now asks about committing the session's own uncommitted work first. Step 3 marks those rows
  `uncommitted`: a saved copy protects them but does not commit them.
- Step 6 says how to start the next session: fresh, and either in this checkout or with the saved
  copy named in its brief, so it is never started where it cannot see uncommitted work.
- Step 5: a lint error the handoff block caused, if it cannot be fixed, blocks steps 6 and 7.
- Step 0: the user may choose to hand off around a long run whose result lands in a file; the run is
  carried as `in flight`. Subagents and workflows still have to finish first.

## 0.1.0 (11/12/2026)

First version. `session_inventory.py` (read-only inventory of open work, configured per project by
`.carry-on.json`) and the `carry-on` skill (refuse mid-motion, measure, attribute, check each item is
carried, prepend a continuation block, lint, name the next session, ask before closing anything).
