# Changelog

## Unreleased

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
