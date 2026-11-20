#!/usr/bin/env python3
"""UserPromptSubmit hook: suggest /orchestrator when a prompt describes its job.

The orchestrator skill sets disable-model-invocation, so Claude cannot see or load it. This hook
reads each prompt and, when it matches the skill's phrases, adds a note asking Claude to suggest
that the user type /orchestrator. It never starts anything.

Silent (prints nothing, exits 0) unless all of these hold:
- this orchestrator skill is installed at ~/.claude/skills/orchestrator (or $ORCHESTRATOR_SKILL_DIR)
  and its SKILL.md carries MARKER, so another skill of the same name never triggers it;
- the prompt does not already start with /orchestrator;
- the prompt is not a side-session brief (briefs name a "-READY-" note file);
- a phrase matches.

Register in ~/.claude/settings.json under hooks.UserPromptSubmit as:
  python3 -I "<path to this file>"
Any error is swallowed: a broken hook must never block a prompt.
"""
import json
import os
import re
import sys

MARKER = "it never invokes itself"
PHRASES = [
    r"\borchestrat\w*",
    r"\bcoordinat\w* (?:the|these|those|my|some|all)\b",
    r"\bwhile (?:i'?m|i am) (?:away|out|gone|asleep|sleeping)\b",
    r"\bwhile i sleep\b",
    r"\bovernight\b",
    r"\brun (?:the|these|my) blockers\b",
    r"\bone session per row\b",
    r"\bwork through (?:the|these|those) rows\b",
    r"\bkeep going without me\b",
]
NOTE = (
    "This prompt matches the orchestrator skill's phrases (matched: {hit!r}). That skill is "
    "installed but only the user can start it. If the user is asking for work to be coordinated "
    "across side sessions, ask in one line whether they want to type /orchestrator, and do not "
    "coordinate by hand meanwhile. If the match is incidental, ignore this note and do not "
    "mention it."
)


def installed() -> bool:
    skill_dir = os.environ.get("ORCHESTRATOR_SKILL_DIR") or os.path.expanduser("~/.claude/skills/orchestrator")
    try:
        with open(os.path.join(skill_dir, "SKILL.md"), encoding="utf-8") as f:
            return MARKER in f.read()
    except OSError:
        return False


def main() -> None:
    try:
        prompt = (json.load(sys.stdin).get("prompt") or "").strip()
    except (ValueError, AttributeError):
        return
    if not prompt or prompt.lower().startswith("/orchestrator") or "-READY-" in prompt:
        return
    lowered = prompt.lower().replace("’", "'")
    hit = next((m.group(0) for p in PHRASES if (m := re.search(p, lowered))), None)
    if not hit or not installed():
        return
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": NOTE.format(hit=hit),
        }
    }))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
