# Changelog

## Unreleased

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
