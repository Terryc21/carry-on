# Changelog

## Unreleased

- The handoff now ends by offering to start the next session (step 6, and the first option of
  step 7's question), with a brief written from the continuation block. Before, step 6 said "If the
  user wants it now, offer it", which gave no trigger, so handoffs ended without one.

## 0.1.0 (11/12/2026)

First version. `session_inventory.py` (read-only inventory of open work, configured per project by
`.carry-on.json`) and the `carry-on` skill (refuse mid-motion, measure, attribute, check each item is
carried, prepend a continuation block, lint, name the next session, ask before closing anything).
