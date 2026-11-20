#!/usr/bin/env python3
"""Re-measure a side session's READY note, so the coordinator does not redo step 5 by hand.

  measure_ready.py check NOTE [--config CONFIG] [--no-fingerprint]
  measure_ready.py worktree-hash WORKTREE

check reads the note and measures what it claims, printing one line per check:
  PASS / FAIL  a claim measured now (exit 1 if any FAIL; exit 3 if nothing at all passed)
  INFO         a reading the coordinator must judge (processes, slots, the note's file stamp)
  SKIP         a check the note or config gives nothing to measure with

Checks:
  hashes       every absolute path in backticks paired on the same line with a 64-hex SHA-256 (in
               backticks, or as a "<hash>  <path>" line) is hashed now and compared
  hash list    a hashed file that is itself a per-file list ("<sha256>  <path>" lines) has every
               entry measured too; relative entries resolve against the note's worktree
  worktree     the note's "Worktree fingerprint:" line against worktree-hash of the worktree path
               on the note's "Worktree" line; catches any edit made after the note was written
  fingerprint  the note's "Fingerprint" line against the config's review.fingerprint_command run
               for the path on the note's "Handoff" line (read-only; skipped with --no-fingerprint)
  processes    config `processes` still running (INFO: they may be another session's)
  slots        build slots held (INFO), read through build_slot.py status --config
  stamp        the note file's modification time (use this, not times written in the note)

Not checked here (stay manual, step 5): whose a running process is, and claims about code.

worktree-hash prints "worktree-hash <sha256> files=<n> head=<commit>": a SHA-256 over HEAD and
every changed, added, deleted or untracked (not ignored) file with its content hash. A side session
writes it into its note as its last act; any later edit changes it.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time

HEX64 = r"[0-9a-f]{64}"
BACKTICK_PATH = re.compile(r"`(/[^`]+)`")
BACKTICK_HASH = re.compile(rf"`({HEX64})`")
SUM_LINE = re.compile(rf"^\s*({HEX64})\s+\*?(/.+?)\s*$")
LIST_LINE = re.compile(rf"^\s*({HEX64})\s+\*?(\S.*?)\s*$")
WT_FP = re.compile(rf"Worktree fingerprint:\**\s*`?({HEX64})")
FINGERPRINT = re.compile(r"\*\*Fingerprint[^`\n]*`([^`]+)`")

results = []


def report(kind, check, detail):
    results.append(kind)
    print(f"{kind:4} {check}: {detail}")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def git(worktree, *args):
    return subprocess.run(["git", "-C", worktree, *args], capture_output=True, check=True).stdout


def worktree_hash(worktree):
    head = git(worktree, "rev-parse", "HEAD").decode().strip()
    raw = git(worktree, "status", "--porcelain=v1", "-z", "--untracked-files=all")
    entries = []
    parts = raw.split(b"\0")
    i = 0
    while i < len(parts):
        item = parts[i].decode("utf-8", "surrogateescape")
        i += 1
        if not item:
            continue
        code, path = item[:2], item[3:]
        if code[0] in "RC":  # a rename or copy carries its source path next
            i += 1
        full = os.path.join(worktree, path)
        content = sha256(full) if os.path.isfile(full) else "absent"
        entries.append(f"{path}\t{code}\t{content}")
    entries.sort()
    digest = hashlib.sha256(("head " + head + "\n" + "\n".join(entries)).encode("utf-8", "surrogateescape"))
    return digest.hexdigest(), len(entries), head


def load_config(path):
    if not path:
        return {}
    with open(os.path.expanduser(path), encoding="utf-8") as f:
        return json.load(f)


def line_path_after(text, label):
    """The first absolute path in backticks on the first line that starts a table row or field
    with this label ("| Handoff", "Handoff:")."""
    for line in text.splitlines():
        s = line.strip().lstrip("|").strip().lstrip("*").strip()
        if s.lower().startswith(label.lower()):
            m = BACKTICK_PATH.search(line)
            if m:
                return m.group(1)
    return None


def check_hashes(text):
    seen = set()
    unpaired = 0
    for line in text.splitlines():
        pairs = []
        m = SUM_LINE.match(line)
        if m:
            pairs.append((m.group(2), m.group(1)))
        else:
            paths, hashes = BACKTICK_PATH.findall(line), BACKTICK_HASH.findall(line)
            if len(paths) == 1 and len(hashes) == 1:
                pairs.append((paths[0], hashes[0]))
            elif paths and hashes:
                # Several paths or hashes on one line: which hash belongs to which path is a
                # guess, so measure none of them and say so.
                unpaired += 1
                report("SKIP", "hashes", f"could not pair {len(paths)} path(s) with {len(hashes)} "
                       f"hash(es) on one line; measure by hand or put one per line: {line.strip()[:120]}")
        for path, want in pairs:
            if (path, want) in seen:
                continue
            seen.add((path, want))
            if not os.path.isfile(path):
                report("FAIL", "hashes", f"{path}: missing")
                continue
            got = sha256(path)
            report("PASS" if got == want else "FAIL", "hashes",
                   f"{path}" + ("" if got == want else f": note {want[:12]}, now {got[:12]}"))
            if got == want:
                check_hash_list(path, line_path_after(text, "Worktree"))
    if not seen and not unpaired:
        report("SKIP", "hashes", "no absolute path paired with a full SHA-256 on one line")


def check_hash_list(path, worktree):
    """If a hashed file is itself a per-file hash list ("<sha256>  <path>" on every line), measure
    each entry too. Relative entries resolve against the note's worktree, else the list's folder."""
    try:
        with open(path, encoding="utf-8") as f:
            lines = [line for line in f.read().splitlines() if line.strip()]
    except (OSError, UnicodeDecodeError):
        return
    entries = [LIST_LINE.match(line) for line in lines]
    if not lines or not all(entries):
        return
    bases = [b for b in (worktree, os.path.dirname(path)) if b]
    ok, changed, missing = 0, [], []
    for m in entries:
        want, name = m.group(1), m.group(2)
        candidates = [name] if os.path.isabs(name) else [os.path.join(b, name) for b in bases]
        found = next((c for c in candidates if os.path.isfile(c)), None)
        if found is None:
            missing.append(name)
        elif sha256(found) == want:
            ok += 1
        else:
            changed.append(name)
    detail = f"{path}: {ok} of {len(entries)} files match"
    if changed:
        detail += f"; changed: {', '.join(changed[:5])}"
    if missing:
        detail += f"; missing: {', '.join(missing[:5])}"
    report("FAIL" if changed or missing else "PASS", "hash list", detail)


def check_worktree(text):
    m = WT_FP.search(text)
    wt = line_path_after(text, "Worktree")
    if not m or not wt:
        report("SKIP", "worktree", "note has no 'Worktree fingerprint:' line or no Worktree path")
        return
    if not os.path.isdir(wt):
        report("FAIL", "worktree", f"{wt}: missing")
        return
    try:
        got, n, head = worktree_hash(wt)
    except (subprocess.CalledProcessError, OSError) as e:
        err = getattr(e, "stderr", b"") or b""
        report("FAIL", "worktree", f"{wt}: cannot read it as a git worktree "
               f"({err.decode(errors='replace').strip()[:120] or e})")
        return
    ok = got == m.group(1)
    report("PASS" if ok else "FAIL", "worktree",
           f"{wt} ({n} changed files, head {head[:8]})" + ("" if ok else ": changed since the note"))


def check_fingerprint(text, cfg, skip):
    m = FINGERPRINT.search(text)
    cmd = (cfg.get("review") or {}).get("fingerprint_command")
    handoff = line_path_after(text, "Handoff")
    if skip or not m or not cmd or not handoff:
        why = "--no-fingerprint" if skip else "no fingerprint line, no handoff path, or no fingerprint_command"
        report("SKIP", "fingerprint", why)
        return
    argv = [os.path.expanduser(a.replace("{handoff}", handoff)) for a in cmd]
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=120,
                           cwd=os.path.dirname(handoff))
    except (OSError, subprocess.TimeoutExpired) as e:
        report("FAIL", "fingerprint", f"command failed: {e}")
        return
    lines = [line.strip() for line in r.stdout.splitlines() if line.strip()]
    now = lines[-1] if lines else ""
    ok = r.returncode == 0 and now == m.group(1).strip()  # exactly, as SKILL.md step 5 says
    detail = m.group(1).strip() if ok else f"note `{m.group(1).strip()}`, now `{(now or r.stderr.strip())[:200]}`"
    report("PASS" if ok else "FAIL", "fingerprint", detail)


def info_processes(cfg):
    names = cfg.get("processes") or []
    if not names:
        report("SKIP", "processes", "config lists no processes")
        return
    running = []
    for n in names:
        out = subprocess.run(["pgrep", "-x", n], capture_output=True, text=True).stdout.split()
        if out:
            running.append(f"{n} x{len(out)} (pids {' '.join(out[:5])})")
    report("INFO", "processes", "; ".join(running) if running else "none of the configured processes running")


def info_slots(config_path):
    """Ask build_slot.py itself, so the reading always follows the slot format it writes."""
    if not config_path:
        report("SKIP", "slots", "no --config, so no lock folder to read")
        return
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "build_slot.py")
    r = subprocess.run([sys.executable, "-I", script, "status", "--config", config_path],
                       capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        report("SKIP", "slots", f"build_slot status failed: {(r.stderr or r.stdout).strip()[:160]}")
        return
    held = [line.strip() for line in r.stdout.splitlines() if ": held" in line]
    report("INFO", "slots", "; ".join(held) if held else "no slots held")


def check(a):
    with open(a.note, encoding="utf-8") as f:
        text = f.read()
    cfg = load_config(a.config)
    check_hashes(text)
    check_worktree(text)
    check_fingerprint(text, cfg, a.no_fingerprint)
    info_processes(cfg)
    info_slots(a.config)
    stamp = time.strftime("%m/%d/%Y %H:%M:%S %Z", time.localtime(os.stat(a.note).st_mtime))
    report("INFO", "stamp", f"note file modified {stamp}")
    fails, passes = results.count("FAIL"), results.count("PASS")
    print(f"---- {fails} failed, {passes} passed, {results.count('SKIP')} skipped")
    if fails:
        return 1
    if not passes:
        print("---- nothing was measured: re-measure this note by hand (exit 3)")
        return 3
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("note")
    c.add_argument("--config")
    c.add_argument("--no-fingerprint", action="store_true")
    w = sub.add_parser("worktree-hash")
    w.add_argument("worktree")
    a = p.parse_args()
    if a.cmd == "worktree-hash":
        got, n, head = worktree_hash(a.worktree)
        print(f"worktree-hash {got} files={n} head={head}")
        return 0
    return check(a)


if __name__ == "__main__":
    sys.exit(main())
