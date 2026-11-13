#!/usr/bin/env python3
"""
session_inventory.py: what is open RIGHT NOW in a project, measured, before a session hands off.

Part of the carry-on skill. Read-only: it runs git, optional ledger verifiers and an optional
review-status tool, and reports. It never stages, commits, pushes, deletes, prunes or edits
anything, and it always exits 0 unless it cannot run at all (no config, bad config). It is a
report, not a gate; the carry-on skill decides what to do with it.

WHAT IT MEASURES (each section runs only if the config enables it)
  1. git, main checkout: uncommitted files grouped by area, main vs the remote, stashes.
  2. git, every `git worktree list` entry: uncommitted files, HEAD on main or not, prunable.
  3. Branches with commits not on main, and whether the SERVER has them (`git ls-remote`,
     not cached remote refs).
  4. Build/test processes running on this machine (they may belong to another session).
  5. Review status: a status command's output, and items in a status file whose next owner
     is the agent or the human (format: "## Live items" sections with "### <item>" entries and
     "- **Next owner:** ..." lines; see README).
  6. Release gate: an unforget-style verifier (`verify_ledger.py`, JSON with ship_ready and
     this_open) on each gate ledger, plus extra checks that print a value to compare.
  7. Ledger rows changed today: each ledger against its baseline backup (see BASELINE).
  8. Coverage hints: for each worktree or branch with open work, whether its name appears in
     the newest plan, the newest continuation block, or any configured source file.

WHAT IT DOES NOT MEASURE (say so in a handoff; silence reads as clean)
  - Whose a running process is: names say "a build is running", not which session started it.
  - Half-written files: only the session that was writing them knows.
  - Coverage hints are NAME MENTIONS, not proof that the work is described there.
  - Gitignored files never show in `git status`.
  - Whether a detached worktree's HEAD is on the server (it is checked against local main and
    cached remote refs only; branches ARE checked against the server).

BASELINE for "rows changed today"
  Ledgers are often gitignored, so there may be no history to diff. The convention this
  assumes: a session copies `<ledger>.bak-<something>` before editing. The baseline is the
  EARLIEST backup made today (by file time, or a YYYY-MM-DD / YYYYMMDD date in its name): the
  ledger as it stood before today's first recorded edit. With no backup today, the newest
  earlier backup is used and the report says so. An edit made today BEFORE the first backup is
  invisible. `--baseline newest` compares against the newest backup instead.

CONFIG (JSON; see config.example.json). Found in this order:
  --config PATH, then $CARRY_ON_CONFIG, then the first `.carry-on.json` or `.claude/carry-on.json`
  walking up from the current directory. Relative paths in the config resolve against the
  config file's own folder.

USAGE
  python3 session_inventory.py                  # human summary
  python3 session_inventory.py --json           # machine-readable
  python3 session_inventory.py --baseline newest
  python3 session_inventory.py --no-gate        # skip the gate checks (fast)
"""

import argparse
import datetime as dt
import glob as globmod
import json
import os
import re
import subprocess
import sys
from pathlib import Path

TODAY = dt.date.today()

DEFAULT_NOISE = r"(^|/)(build|DerivedData|\.build|node_modules|\.claude|dist|\.venv)/$|\.log$|(^|/)\.DS_Store$"
DEFAULT_EXECS = ["xcodebuild", "xctest", "simctl", "devicectl", "xcresulttool", "pytest", "jest", "vitest", "gradle", "cargo"]
SHELLS = {"zsh", "bash", "sh", "-zsh", "-bash", "fish"}


# ---------------------------------------------------------------- config

class Config:
    def __init__(self, path):
        self.path = Path(path).resolve()
        self.base = self.path.parent
        self.d = json.loads(self.path.read_text(encoding="utf-8"))
        if "git_root" not in self.d:
            raise ValueError("config needs \"git_root\"")

    def get(self, *keys, default=None):
        cur = self.d
        for k in keys:
            if not isinstance(cur, dict) or k not in cur:
                return default
            cur = cur[k]
        return cur

    def path_of(self, *keys):
        v = self.get(*keys)
        return self.resolve(v) if v else None

    def resolve(self, p):
        p = Path(os.path.expanduser(str(p)))
        return p if p.is_absolute() else (self.base / p).resolve()

    def command(self, *keys):
        """A command is a list of strings; elements that look like relative paths stay as given
        (they run in the command's cwd)."""
        return self.get(*keys)


def find_config(explicit):
    if explicit:
        return Path(explicit)
    env = os.environ.get("CARRY_ON_CONFIG")
    if env:
        return Path(env)
    here = Path.cwd().resolve()
    for d in [here, *here.parents]:
        for name in (".carry-on.json", ".claude/carry-on.json"):
            if (d / name).is_file():
                return d / name
    return None


# ---------------------------------------------------------------- helpers

def run(cmd, cwd=None, timeout=120, env=None):
    """Run a command; return (returncode, stdout, stderr). Never raises on failure."""
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=env)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return 124, "", f"timed out after {timeout}s"
    except (FileNotFoundError, NotADirectoryError) as e:
        return 127, "", str(e)


class Git:
    def __init__(self, cfg):
        self.root = cfg.resolve(cfg.get("git_root"))
        self.main = cfg.get("main_branch", default="main")
        self.remote = cfg.get("remote", default="origin")
        self.subdir = (cfg.get("subdir") or "").strip("/")
        self.depth2 = set(cfg.get("area_depth2", default=["Sources", "Tests", "src", "lib", "tests", "app", "packages"]))
        self.noise = re.compile(cfg.get("untracked_noise_regex", default=DEFAULT_NOISE))

    def __call__(self, *args, cwd=None, timeout=120):
        return run(["git", "-C", str(cwd or self.root), *args], timeout=timeout)

    def porcelain(self, cwd):
        # Default untracked mode: an untracked directory is ONE entry, not every file in it.
        rc, out, err = self("status", "--porcelain=v1", cwd=cwd, timeout=180)
        if rc != 0:
            return None, err.strip()
        files = []
        for line in out.splitlines():
            if len(line) < 4:
                continue
            code, path = line[:2], line[3:]
            if " -> " in path:
                path = path.split(" -> ", 1)[1]
            path = path.strip('"')
            files.append({"status": code.strip() or code, "path": path,
                          "noise": code == "??" and bool(self.noise.search(path))})
        return files, None

    def area(self, path):
        parts = path.split("/")
        if self.subdir and parts[0] == self.subdir and len(parts) > 1:
            parts = parts[1:]
        if len(parts) > 2 and parts[0] in self.depth2:
            return "/".join(parts[:2])
        return parts[0] if len(parts) > 1 else "(top level)"

    def is_ancestor(self, commit):
        rc, _, _ = self("merge-base", "--is-ancestor", commit, self.main)
        return rc == 0

    def count(self, rev_range):
        """Commits in a range, or None when git cannot answer (a missing ref, a typo'd branch name).
        Never 0 on failure: a failed count must read as UNKNOWN, not as nothing open."""
        rc, out, _ = self("rev-list", "--count", rev_range)
        try:
            return int(out.strip()) if rc == 0 else None
        except ValueError:
            return None

    def main_exists(self):
        rc, _, _ = self("rev-parse", "--verify", "--quiet", f"refs/heads/{self.main}")
        return rc == 0

    def on_cached_remote(self, ref):
        rc, out, _ = self("branch", "-r", "--contains", ref)
        return bool(out.strip()) if rc == 0 else False

    def server_heads(self):
        env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
        rc, out, err = run(["git", "-C", str(self.root), "ls-remote", "--heads", self.remote], timeout=30, env=env)
        if rc != 0:
            return None, ((err.strip().splitlines() or [f"ls-remote exit {rc}"])[0])[:200]
        heads = {}
        for line in out.splitlines():
            sha, _, ref = line.partition("\t")
            heads[ref.replace("refs/heads/", "")] = sha
        return heads, None


def real(files):
    return [f for f in (files or []) if not f.get("noise")]


def group(git, files):
    g = {}
    for f in files:
        g.setdefault(git.area(f["path"]), []).append(f)
    return g


# ---------------------------------------------------------------- git

def worktrees(git):
    _, out, _ = git("worktree", "list", "--porcelain")
    items, cur = [], {}
    for line in out.splitlines() + [""]:
        if not line:
            if cur:
                items.append(cur)
            cur = {}
            continue
        key, _, val = line.partition(" ")
        if key == "worktree":
            cur["path"] = val
        elif key == "HEAD":
            cur["head"] = val
        elif key == "branch":
            cur["branch"] = val.replace("refs/heads/", "")
        elif key == "detached":
            cur["detached"] = True
        elif key in ("prunable", "locked"):
            cur[key] = val or True
    return items


def branches(git, heads):
    _, out, _ = git("for-each-ref", "--format=%(refname:short)\t%(upstream:short)\t%(objectname:short)\t%(subject)", "refs/heads")
    res = []
    for line in out.splitlines():
        name, upstream, sha, subject = (line.split("\t") + ["", "", "", ""])[:4]
        if name == git.main:
            continue
        ahead = git.count(f"{git.main}..{name}")
        unpushed = git.count(f"{upstream}..{name}") if upstream else None
        _, full, _ = git("rev-parse", name)
        server = None if heads is None else ("same commit" if heads.get(name) == full.strip()
                                             else ("different commit" if name in heads else "absent"))
        res.append({"branch": name, "sha": sha, "subject": subject, "ahead_of_main": ahead,
                    "upstream": upstream or None, "unpushed_to_upstream": unpushed,
                    "on_cached_remote": git.on_cached_remote(name) if ahead != 0 else None,
                    "on_server": server})
    return res


def git_section(git):
    files, err = git.porcelain(git.root)
    up = f"{git.remote}/{git.main}"
    ahead = git.count(f"{up}..{git.main}")
    behind = git.count(f"{git.main}..{up}")
    _, head, _ = git("log", "-1", "--format=%h %s", git.main)
    _, stash, _ = git("stash", "list")
    heads, herr = git.server_heads()
    _, main_full, _ = git("rev-parse", git.main)
    wts = []
    for w in worktrees(git):
        if Path(w["path"]).resolve() == git.root:
            continue
        entry = {"path": w["path"], "branch": w.get("branch"), "detached": bool(w.get("detached")),
                 "head": w.get("head", "")[:8], "prunable": w.get("prunable"), "locked": w.get("locked")}
        if not Path(w["path"]).exists():
            entry["missing"] = True
            wts.append(entry)
            continue
        wf, werr = git.porcelain(w["path"])
        entry["uncommitted"] = wf if wf is not None else []
        entry["error"] = werr
        head_full = w.get("head", "")
        entry["head_on_main"] = git.is_ancestor(head_full) if head_full else None
        if head_full and not entry["head_on_main"]:
            entry["commits_not_on_main"] = git.count(f"{git.main}..{head_full}")
            entry["head_on_cached_remote"] = git.on_cached_remote(head_full)
        wts.append(entry)
    return {
        "root": str(git.root),
        "main": git.main,
        "head": head.strip(),
        "main_unpushed_cached": ahead,
        "main_behind_cached": behind,
        "server_error": herr,
        "server_main_matches_local": (heads.get(git.main) == main_full.strip()) if heads else None,
        "main_uncommitted": files or [],
        "main_status_error": err,
        "stashes": [l for l in stash.splitlines() if l.strip()],
        "worktrees": wts,
        "branches": branches(git, heads),
    }


# ---------------------------------------------------------------- processes

def processes(cfg):
    execs = set(cfg.get("processes", "execs", default=DEFAULT_EXECS))
    scripts = cfg.get("processes", "scripts", default=[])
    ignore = cfg.get("processes", "ignore", default=[])
    _, out, _ = run(["ps", "-axo", "pid=,etime=,command="])
    hits, me = [], os.getpid()
    for line in out.splitlines():
        parts = line.strip().split(None, 2)
        if len(parts) < 3:
            continue
        pid, etime, cmd = parts
        if int(pid) == me or "session_inventory.py" in cmd:
            continue
        exe = os.path.basename(cmd.split()[0])
        # Shell wrappers (`zsh -c "...build..."`) are skipped: the real child shows up on its own.
        if exe in SHELLS and " -c " in f" {cmd} ":
            continue
        if any(i in cmd for i in ignore):
            continue
        match = exe if exe in execs else next((s for s in scripts if s in cmd), None)
        if match:
            hits.append({"pid": int(pid), "elapsed": etime, "match": match, "command": cmd[:200]})
    return hits


# ---------------------------------------------------------------- reviews

def review_status(cfg):
    cmd = cfg.get("reviews", "status_command")
    if not cmd:
        return None
    cwd = cfg.path_of("reviews", "status_cwd") or cfg.base
    rc, out, err = run(cmd, cwd=cwd)
    res = {"returncode": rc, "raw": out.strip(), "error": err.strip() or None, "format": cfg.get("reviews", "status_format", default="raw")}
    if res["format"] == "collabo":
        res.update({"mode": None, "owed_reviews": None, "held_digests": None, "no_answer": [], "caps": []})
        section = None
        for line in out.splitlines():
            for key, pat in (("mode", r"- Mode: (\S+)"), ("owed_reviews", r"- Owed reviews: (\d+)"), ("held_digests", r"- Held digests: (\d+)")):
                m = re.match(pat, line)
                if m:
                    res[key] = int(m.group(1)) if m.group(1).isdigit() else m.group(1)
            if line.startswith("- No answer recorded"):
                section = "no_answer"
                continue
            if line.startswith("- Round caps"):
                section = "caps"
                continue
            if line.startswith("- "):
                section = None
                continue
            if section and line.startswith("  - "):
                res[section].append(line[4:].strip())
    return res


DATE_RE = re.compile(r"\b(\d{2})/(\d{2})/(20\d{2})\b|\b(20\d{2})-(\d{2})-(\d{2})\b")


def latest_date(text):
    best = None
    for m in DATE_RE.finditer(text):
        try:
            d = dt.date(int(m.group(3)), int(m.group(1)), int(m.group(2))) if m.group(1) else dt.date(int(m.group(4)), int(m.group(5)), int(m.group(6)))
        except ValueError:
            continue
        if d <= TODAY and (best is None or d > best):
            best = d
    return best


def classify_owner(text, names):
    t = re.sub(r"^\s*(\(\S[^)]*\))?\s*:?\s*\**\s*", "", text).strip()
    low = t.lower()
    if low.startswith(("none", "nobody", "no owner")):
        return "none"
    if low.startswith(("a later session", "later session", "next session", "a new session")):
        return names[0]
    first, pos = None, 10 ** 9
    for n in names:
        i = t.find(n)
        if 0 <= i < pos:
            first, pos = n, i
    return first or "unclear"


def status_items(cfg):
    f = cfg.path_of("reviews", "status_file")
    if not f:
        return None
    agent = cfg.get("agent_name", default="Claude")
    human = cfg.get("human_name", default="the user")
    names = [agent, human] + list(cfg.get("reviewer_names", default=[]))
    live = cfg.get("reviews", "live_section", default="## Live items")
    closed_prefixes = tuple(cfg.get("reviews", "closed_heading_prefixes", default=["✅", "(superseded)"]))
    if not f.exists():
        return {"error": f"missing: {f}", "items": [], "names": names}
    lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
    try:
        start = next(i for i, l in enumerate(lines) if l.startswith(live))
    except StopIteration:
        return {"error": f"no '{live}' section", "items": [], "names": names}
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    items, cur = [], None
    for i in range(start + 1, end):
        l = lines[i]
        if l.startswith("### "):
            if cur:
                items.append(cur)
            cur = {"line": i + 1, "heading": l[4:], "body": []}
        elif cur is not None:
            cur["body"].append(l)
    if cur:
        items.append(cur)
    out = []
    for it in items:
        h = it["heading"]
        if h.lower().startswith(tuple(p.lower() for p in closed_prefixes)):
            continue
        name = re.sub(r"^[^\w(]+", "", h).split(":")[0].split(" · ")[0].strip()[:60]
        heading_next = None
        for m in re.finditer(r"\bnext(?: owner)?(?: \([^)]*\))?:\s*(.+?)(?=;|·|\*\*|$)", h, re.IGNORECASE):
            heading_next = m.group(1).strip()
        body_next = None
        for l in it["body"]:
            m = re.match(r"\s*- \*\*Next owner[^*]*\*\*\s*(.*)", l)
            if m and not m.group(1).lstrip().startswith("~~"):
                body_next = m.group(1).strip()
        h_owner = classify_owner(heading_next, names) if heading_next else None
        b_owner = classify_owner(body_next, names) if body_next else None
        d = latest_date(h + "\n" + "\n".join(it["body"]))
        out.append({"item": name, "line": it["line"], "owner": h_owner or b_owner or "unknown",
                    "heading_next": heading_next, "body_next": body_next,
                    "owners_disagree": bool(h_owner and b_owner and h_owner != b_owner),
                    "last_date": d.isoformat() if d else None})
    out.sort(key=lambda x: x["last_date"] or "", reverse=True)
    return {"error": None, "items": out, "names": names, "file": str(f)}


# ---------------------------------------------------------------- gate

def gate(cfg):
    led_dir = cfg.path_of("ledgers", "dir")
    verifier = cfg.path_of("ledgers", "verifier")
    names = cfg.get("ledgers", "gate", default=[])
    extra = cfg.get("extra_gate_checks", default=[])
    if not (verifier and names) and not extra:
        return None
    res = {"verifier_version": None, "ledgers": {}, "checks": []}
    vf = cfg.path_of("ledgers", "verifier_version_file")
    if vf:
        try:
            res["verifier_version"] = json.loads(vf.read_text()).get("version")
        except Exception as e:
            res["verifier_version"] = f"unreadable: {e}"
    for name in names if verifier else []:
        f = led_dir / name
        rc, out, err = run([sys.executable, str(verifier), "--file", str(f), "--dir", str(led_dir)], cwd=led_dir, timeout=300)
        try:
            d = json.loads(out)
            res["ledgers"][name] = {k: d.get(k) for k in ("ship_ready", "this_open", "gate_pass", "error_count", "warn_count", "rows_checked")}
        except json.JSONDecodeError:
            res["ledgers"][name] = {"error": f"no JSON (exit {rc}): {(err or out)[:300]}"}
    for c in extra:
        cwd = cfg.resolve(c["cwd"]) if c.get("cwd") else cfg.base
        rc, out, err = run(c["command"], cwd=cwd)
        m = re.search(c["value_regex"], out)
        val = m.group(1) if m else None
        show = re.compile(c["show_lines_regex"]) if c.get("show_lines_regex") else None
        res["checks"].append({"name": c["name"], "value": val, "pass_value": c.get("pass_value"),
                              "passed": (val == str(c["pass_value"])) if (val is not None and "pass_value" in c) else None,
                              "lines": [l for l in out.splitlines() if show and show.search(l)],
                              "error": None if m else f"value not found (exit {rc}): {(err or out)[:300]}"})
    ready = [v.get("ship_ready") for v in res["ledgers"].values()] + [c["passed"] for c in res["checks"]]
    res["all_pass"] = all(r is True for r in ready) if ready and None not in ready else None
    return res


# ---------------------------------------------------------------- ledger diff

ROW_RE = re.compile(r"^\|\s*([A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*)\s*\|")
STATUS_RE = re.compile(r"@status:\s*([a-z-]+)")
NAME_DATE_RE = re.compile(r"(20\d{2})-?(\d{2})-?(\d{2})")


def rows(path):
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    res = {}
    for line in text.splitlines():
        m = ROW_RE.match(line)
        if not m or set(line.replace("|", "").strip()) <= set("-: "):
            continue
        rid, key, n = m.group(1), m.group(1), 2
        while key in res:
            key = f"{rid}#{n}"
            n += 1
        s = STATUS_RE.search(line)
        res[key] = {"text": line, "status": s.group(1) if s else None}
    return res


def is_today(p):
    if dt.date.fromtimestamp(p.stat().st_mtime) == TODAY:
        return True
    m = NAME_DATE_RE.search(p.name.split(".bak", 1)[-1])
    if m:
        try:
            return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))) == TODAY
        except ValueError:
            return False
    return False


def baseline_for(led_dir, name, mode):
    baks = [p for p in led_dir.glob(f"{name}.bak*") if p.is_file()]
    if not baks:
        return None, "no backups exist"
    key = lambda p: p.stat().st_mtime
    if mode == "newest":
        return max(baks, key=key), "newest backup"
    todays = [p for p in baks if is_today(p)]
    if todays:
        return min(todays, key=key), "earliest backup made today"
    return max(baks, key=key), "no backup today; newest earlier backup"


def ledger_changes(cfg, mode):
    led_dir = cfg.path_of("ledgers", "dir")
    names = cfg.get("ledgers", "diff", default=cfg.get("ledgers", "gate", default=[]))
    if not led_dir or not names:
        return None
    out = {}
    for name in names:
        cur = led_dir / name
        if not cur.exists():
            out[name] = {"error": "ledger file missing"}
            continue
        modified = dt.datetime.fromtimestamp(cur.stat().st_mtime)
        base, why = baseline_for(led_dir, name, mode)
        e = {"ledger_modified": modified.isoformat(timespec="minutes"), "modified_today": modified.date() == TODAY,
             "baseline": base.name if base else None, "baseline_reason": why,
             "baseline_time": dt.datetime.fromtimestamp(base.stat().st_mtime).isoformat(timespec="minutes") if base else None,
             "added": [], "removed": [], "changed": [], "status_changes": []}
        if base:
            new, old = rows(cur), rows(base)
            if new is not None and old is not None:
                e["added"] = [k for k in new if k not in old]
                e["removed"] = [k for k in old if k not in new]
                for k in new:
                    if k in old and new[k]["text"] != old[k]["text"]:
                        e["changed"].append(k)
                        if new[k]["status"] != old[k]["status"]:
                            e["status_changes"].append({"id": k, "from": old[k]["status"], "to": new[k]["status"]})
                for k in e["added"]:
                    e["status_changes"].append({"id": k, "from": None, "to": new[k]["status"]})
        out[name] = e
    return out


# ---------------------------------------------------------------- coverage

def newest(pattern):
    hits = [Path(p) for p in globmod.glob(os.path.expanduser(pattern))]
    return max(hits, key=lambda p: p.stat().st_mtime) if hits else None


def newest_block(path):
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    blocks = re.split(r"\n(?=## )", text)
    return blocks[1] if len(blocks) > 1 else text


def coverage(cfg, gitinfo):
    sources = {}
    pg = cfg.get("plan_glob")
    plan = newest(str(cfg.resolve(pg))) if pg else None
    if plan:
        sources["plan"] = plan.read_text(encoding="utf-8", errors="replace")
    cont = cfg.path_of("continuation_file")
    if cont:
        sources["continuation (newest block)"] = newest_block(cont)
    for label, p in (cfg.get("coverage_sources", default={}) or {}).items():
        rp = cfg.resolve(p)
        if rp.exists():
            sources[label] = rp.read_text(encoding="utf-8", errors="replace")
    subjects = []
    for w in gitinfo["worktrees"]:
        if real(w.get("uncommitted")) or w.get("head_on_main") is False:
            subjects.append(("worktree", w["path"], [Path(w["path"]).name] + ([w["branch"]] if w.get("branch") else [])))
    for b in gitinfo["branches"]:
        if b["ahead_of_main"] != 0:  # None (unknown) counts as open
            subjects.append(("branch", b["branch"], [b["branch"], b["sha"]]))
    hints = []
    for kind, label, needles in subjects:
        found = sorted({src for src, text in sources.items() for n in needles if n and n in text})
        hints.append({"kind": kind, "subject": label, "searched_for": needles, "mentioned_in": found})
    return {"plan": str(plan) if plan else None, "searched": sorted(sources), "hints": hints}


# ---------------------------------------------------------------- output

def n_or_unknown(n):
    return "UNKNOWN" if n is None else n


def human(r, git):
    L = []
    g = r["git"]
    L.append(f"SESSION INVENTORY  {r['project']}  {r['measured_at']}  (read-only; every line below was measured just now)")
    L.append(f"  config: {r['config']}")
    for rule in r["project_rules"]:
        L.append(f"  rule: {rule}")
    L.append("")
    L.append(f"GIT  {g['main']} HEAD {g['head']}")
    L.append(f"  {g['main']} vs remote (cached refs): {n_or_unknown(g['main_unpushed_cached'])} unpushed, {n_or_unknown(g['main_behind_cached'])} behind"
             + ("" if g["main_unpushed_cached"] is not None else f"  (no cached {git.remote}/{g['main']} ref)"))
    if g["server_error"]:
        L.append(f"  ! server not reachable ({g['server_error']}): 'server:' lines below are UNKNOWN")
    else:
        L.append(f"  server (ls-remote): remote {g['main']} {'matches' if g['server_main_matches_local'] else 'DIFFERS FROM'} local {g['main']}")
    mu = real(g["main_uncommitted"])
    extra = len(g["main_uncommitted"]) - len(mu)
    L.append(f"  main checkout: {len(mu)} uncommitted file(s)" + (f" (+{extra} untracked build/tool entries)" if extra else "")
             + (f"  [status error: {g['main_status_error']}]" if g["main_status_error"] else ""))
    for a, fs in sorted(group(git, mu).items()):
        L.append(f"    {a}: {len(fs)}  " + ", ".join(f"{f['status']} {Path(f['path']).name}" for f in fs[:6]) + (" ..." if len(fs) > 6 else ""))
    if g["stashes"]:
        L.append(f"  stashes: {len(g['stashes'])}")
        L.extend(f"    {s}" for s in g["stashes"])
    L.append("")
    L.append(f"WORKTREES  {len(g['worktrees'])} besides the main checkout")
    for w in g["worktrees"]:
        tag = w.get("branch") or f"detached {w['head']}"
        if w.get("missing"):
            L.append(f"  ! {w['path']}  [{tag}]  DIRECTORY MISSING (prunable: {w.get('prunable')})")
            continue
        rw = real(w.get("uncommitted"))
        noise = len(w.get("uncommitted") or []) - len(rw)
        flags = []
        if rw:
            flags.append(f"{len(rw)} uncommitted")
        if w.get("head_on_main") is False:
            flags.append(f"HEAD has {n_or_unknown(w.get('commits_not_on_main'))} commit(s) not on {g['main']}" + ("" if w.get("head_on_cached_remote") else ", no cached remote ref"))
        if w.get("prunable"):
            flags.append(f"prunable: {w['prunable']}")
        tail = ("; ".join(flags) if flags else f"clean, HEAD on {g['main']}") + (f"  (+{noise} untracked build/tool entries)" if noise else "")
        L.append(f"  {'!' if flags else ' '} {w['path']}  [{tag}]  {tail}")
        for a, fs in sorted(group(git, rw).items()):
            L.append(f"      {a}: {len(fs)}  " + ", ".join(f"{f['status']} {Path(f['path']).name}" for f in fs[:4]) + (" ..." if len(fs) > 4 else ""))
    L.append("")
    # A branch whose count failed (None) is listed as open, never as a leftover: leftovers are
    # offered for deletion in the handoff, so only a measured 0 qualifies.
    ahead = [b for b in g["branches"] if b["ahead_of_main"] != 0]
    merged = [b for b in g["branches"] if b["ahead_of_main"] == 0]
    attached = {w.get("branch") for w in g["worktrees"] if w.get("branch")}
    L.append(f"BRANCHES  {len(ahead)} with commits not on {g['main']}; {len(merged)} fully on {g['main']} (leftovers)")
    for b in ahead:
        where = f"server: {b['on_server']}" if b["on_server"] else ("cached remote ref exists" if b["on_cached_remote"] else "no cached remote ref")
        up = f", {n_or_unknown(b['unpushed_to_upstream'])} unpushed to {b['upstream']}" if b["upstream"] else ""
        L.append(f"  ! {b['branch']}: {n_or_unknown(b['ahead_of_main'])} commit(s) not on {g['main']}, {where}{up}  ({b['sha']} {b['subject'][:70]})")
    if merged:
        L.append("    leftovers: " + ", ".join(b["branch"] + (" (worktree attached)" if b["branch"] in attached else "") for b in merged))
    L.append("")
    p = r["processes"]
    L.append(f"RUNNING  {len(p)} build/test process(es) on this machine (owner unknown: may be another session)")
    L.extend(f"  pid {x['pid']} ({x['elapsed']}) {x['command'][:120]}" for x in p[:12])
    L.append("")
    rs = r["review_status"]
    if rs is None:
        L.append("REVIEWS  status command not configured")
    else:
        if rs["format"] == "collabo":
            L.append(f"REVIEWS  mode {rs['mode']}; owed reviews {rs['owed_reviews']}; held digests {rs['held_digests']}; sends with no answer recorded {len(rs['no_answer'])}")
            L.extend(f"  - {x}" for x in rs["no_answer"])
        else:
            L.append("REVIEWS  status command output:")
            L.extend(f"  {l}" for l in rs["raw"].splitlines()[:15])
        if rs["returncode"] or rs["error"]:
            L.append(f"  ! status command exit {rs['returncode']}: {rs['error']}")
    si = r["status_items"]
    if si:
        if si["error"]:
            L.append(f"  ! status file: {si['error']}")
        for who in si["names"][:2]:
            its = [i for i in si["items"] if i["owner"] == who]
            L.append(f"  next owner {who}: {len(its)} item(s) (newest first; dated by the latest date in the entry)")
            for i in its[:15]:
                nxt = (i["heading_next"] or i["body_next"] or "")[:110]
                dis = "  [heading and body disagree]" if i["owners_disagree"] else ""
                L.append(f"    {i['last_date'] or '????-??-??'}  {i['item']} (line {i['line']}): {nxt}{dis}")
            if len(its) > 15:
                L.append(f"    ... {len(its) - 15} older (see --json)")
        unk = [i for i in si["items"] if i["owner"] in ("unknown", "unclear")]
        if unk:
            L.append(f"  owner not parseable: {len(unk)} item(s) (see --json)")
    L.append("")
    gt = r["gate"]
    if gt is None:
        L.append("GATE  " + ("skipped (--no-gate)" if r["gate_skipped"] else "not configured"))
    else:
        L.append(f"GATE  verifier {gt['verifier_version']}; everything passes: {gt['all_pass']}")
        for name, v in gt["ledgers"].items():
            if "error" in v:
                L.append(f"  ! {name}: {v['error']}")
            else:
                L.append(f"  {name}: ship_ready={v['ship_ready']} this_open={v['this_open']}  (gate_pass={v['gate_pass']}, errors={v['error_count']})")
        for c in gt["checks"]:
            L.append(f"  {c['name']}: {c['value']} (pass at {c['pass_value']})" + (f"  ! {c['error']}" if c["error"] else ""))
            L.extend(f"    {l.strip()}" for l in c["lines"])
    L.append("")
    lc = r["ledger_changes"]
    if lc is None:
        L.append("LEDGER ROWS CHANGED  not configured")
    else:
        L.append("LEDGER ROWS CHANGED  (baseline = a .bak copy)")
        for name, e in lc.items():
            if e.get("error"):
                L.append(f"  ! {name}: {e['error']}")
                continue
            if not e["baseline"]:
                L.append(f"  {name}: {e['baseline_reason']}; modified {e['ledger_modified']}")
                continue
            n = len(e["added"]) + len(e["removed"]) + len(e["changed"])
            L.append(f"  {name}: {n} row(s) vs {e['baseline']} ({e['baseline_reason']}, {e['baseline_time']}); file modified {e['ledger_modified']}")
            for k in ("added", "removed", "changed"):
                if e[k]:
                    L.append(f"    {k}: {', '.join(e[k])}")
            L.extend(f"    @status {sc['id']}: {sc['from']} -> {sc['to']}" for sc in e["status_changes"])
    L.append("")
    cv = r["coverage"]
    L.append(f"COVERAGE HINTS  (name mentions only; searched: {', '.join(cv['searched']) or 'nothing configured'})")
    if cv["plan"]:
        L.append(f"  plan: {cv['plan']}")
    for h in cv["hints"]:
        where = ", ".join(h["mentioned_in"]) if h["mentioned_in"] else "NOT MENTIONED ANYWHERE"
        L.append(f"  {'!' if not h['mentioned_in'] else ' '} {h['kind']} {h['subject']}: {where}")
    L.append("")
    L.append("NOT MEASURED: whose processes these are; half-written files; gitignored files; detached worktree HEADs on the server.")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description="Measure what is open before a session hands off (read-only).")
    ap.add_argument("--config", help="config JSON (default: $CARRY_ON_CONFIG, then .carry-on.json / .claude/carry-on.json walking up)")
    ap.add_argument("--json", action="store_true", help="print JSON instead of the summary")
    ap.add_argument("--baseline", choices=["today", "newest"], default="today",
                    help="ledger diff baseline: earliest backup made today (default) or the newest backup")
    ap.add_argument("--no-gate", action="store_true", help="skip the gate checks")
    a = ap.parse_args()
    path = find_config(a.config)
    if not path or not path.is_file():
        print("carry-on: no config found. Pass --config, set CARRY_ON_CONFIG, or add .carry-on.json "
              "(or .claude/carry-on.json) at the project root. See config.example.json.", file=sys.stderr)
        return 2
    try:
        cfg = Config(path)
    except (ValueError, json.JSONDecodeError) as e:
        print(f"carry-on: bad config {path}: {e}", file=sys.stderr)
        return 2
    git = Git(cfg)
    if not git.main_exists():
        print(f"carry-on: bad config {path}: no local branch \"{git.main}\" in {git.root} "
              f"(set \"main_branch\"; the default is \"main\"). Without it, every branch would "
              f"read as fully merged.", file=sys.stderr)
        return 2
    gitinfo = git_section(git)
    r = {
        "project": cfg.get("project", default=git.root.name),
        "config": str(cfg.path),
        "project_rules": cfg.get("project_rules", default=[]),
        "measured_at": dt.datetime.now().isoformat(timespec="seconds"),
        "git": gitinfo,
        "processes": processes(cfg),
        "review_status": review_status(cfg),
        "status_items": status_items(cfg),
        "gate": None if a.no_gate else gate(cfg),
        "gate_skipped": a.no_gate,
        "ledger_changes": ledger_changes(cfg, a.baseline),
        "coverage": coverage(cfg, gitinfo),
    }
    print(json.dumps(r, indent=2, default=str) if a.json else human(r, git))
    return 0


if __name__ == "__main__":
    sys.exit(main())
