#!/usr/bin/env python3
"""Run one build or test command inside a shared build slot, so parallel side sessions take turns.

  build_slot.py run [--config CFG] [--lock-dir DIR] [--slots N] [--wait-minutes M] [--label TEXT]
                    [--gate SHELL_CMD] [--abort-at-pressure-level N [--abort-after-seconds S]
                    [--abort-grace-seconds S]] -- COMMAND [ARG...]
  build_slot.py status [--config CFG] [--lock-dir DIR]

--config reads the orchestrator config's `builds` block (lock_dir, max_concurrent_builds,
lock_wait_minutes, gate_command, abort_at_pressure_level, abort_after_seconds,
abort_grace_seconds); a flag given on the command line wins over the config. Passing --config is
the way to use a gate command: nothing has to be quoted inline.

Slots. A slot is the file DIR/slot-<i>.lock, held with an exclusive kernel lock (flock) for as long
as this script runs its command. Taking a lock is atomic, and the kernel frees it when this script
exits however it exits, so a crashed holder never leaves a slot stuck. The file also records the
command's process group. If this script is killed but its build keeps running, the next taker gets
the lock, finds that process group still alive, and treats the slot as held until it ends: one
build at a time holds even after a crash. A normal finish clears the record.

Gate. With a gate command, the gate runs after a slot is taken. If it fails (memory pressure, busy
CPU, full disk, a build outside the slots), the slot is freed and the gate retried every
GATE_RETRY_SECONDS until it passes or the wait runs out. A gate that exits 2, 126 or 127 is broken,
not failing: the script stops at once with exit 77 and runs nothing.

Abort (off unless --abort-at-pressure-level is set). While the command runs, memory pressure is
read every WATCH_SECONDS. If it stays at or above the level for --abort-after-seconds, the command's
whole process group gets SIGTERM, then SIGKILL after --abort-grace-seconds. Nothing else is ever
signalled. A reading below the level resets the count; an unreadable reading leaves the build
running.

Exit codes: the command's own code (128+N if signal N ended it); 75 when no slot came free or the
gate never passed in time; 76 when the build was stopped under memory pressure; 77 when the gate
command is broken; 2 for usage or config errors. Nothing runs on 75, 77 or 2. A command that itself
exits 75, 76 or 77 passes that code through; the "build_slot:" lines on stderr say which happened.

Test hooks (environment): BUILD_SLOT_POLL_SECONDS (default 10), BUILD_SLOT_GATE_RETRY_SECONDS (30),
BUILD_SLOT_WATCH_SECONDS (15), BUILD_SLOT_PRESSURE_CMD (a shell command printing the level).
The lock folder must be on a local disk: flock is not reliable on network filesystems.
"""
import argparse
import fcntl
import json
import os
import signal
import subprocess
import sys
import time

WAIT_TIMEOUT = 75
ABORTED = 76
GATE_BROKEN = 77
BROKEN_GATE_CODES = {2, 126, 127}
POLL_SECONDS = float(os.environ.get("BUILD_SLOT_POLL_SECONDS", "10"))
GATE_RETRY_SECONDS = float(os.environ.get("BUILD_SLOT_GATE_RETRY_SECONDS", "30"))
WATCH_SECONDS = float(os.environ.get("BUILD_SLOT_WATCH_SECONDS", "15"))

DEFAULTS = {"lock_dir": "~/.claude/orchestrator-locks", "slots": 1, "wait_minutes": 60.0,
            "gate": "", "abort_at_pressure_level": 0, "abort_after_seconds": 60.0,
            "abort_grace_seconds": 30.0}
CONFIG_KEYS = {"lock_dir": "lock_dir", "slots": "max_concurrent_builds",
               "wait_minutes": "lock_wait_minutes", "gate": "gate_command",
               "abort_at_pressure_level": "abort_at_pressure_level",
               "abort_after_seconds": "abort_after_seconds",
               "abort_grace_seconds": "abort_grace_seconds"}


def say(msg):
    print(f"build_slot: {msg}", file=sys.stderr, flush=True)


def group_alive(pgid):
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def read_record(fd):
    try:
        os.lseek(fd, 0, os.SEEK_SET)
        data = os.read(fd, 65536)
        return json.loads(data) if data.strip() else {}
    except (OSError, ValueError):
        return {}


def write_record(fd, record):
    os.ftruncate(fd, 0)
    os.lseek(fd, 0, os.SEEK_SET)
    os.write(fd, json.dumps(record).encode())


def try_take(path, label):
    """Return an open, locked fd for this slot, or None if it is held (by a live wrapper, or by an
    orphaned build whose wrapper died)."""
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        return None
    orphan = read_record(fd).get("pgid")
    if orphan and group_alive(int(orphan)):
        os.close(fd)  # its wrapper died, but its build still runs: the slot is still held
        return None
    write_record(fd, {"pid": os.getpid(), "label": label, "started": time.strftime("%Y-%m-%d %H:%M:%S")})
    return fd


def acquire(lock_dir, slots, deadline, label):
    os.makedirs(lock_dir, exist_ok=True)
    waited_since = time.time()
    announced = False
    while True:
        for i in range(1, slots + 1):
            fd = try_take(os.path.join(lock_dir, f"slot-{i}.lock"), label)
            if fd is not None:
                say(f"took slot-{i} after waiting {int(time.time() - waited_since)} s")
                return fd, i
        if time.time() >= deadline:
            return None, None
        if not announced:
            say(f"all {slots} slot(s) busy; waiting up to {round(max(deadline - time.time(), 0) / 60, 1)} min")
            announced = True
        time.sleep(POLL_SECONDS)


def release(fd):
    try:
        write_record(fd, {})
    except OSError:
        pass
    os.close(fd)


def run_gate(gate):
    """Return 'pass', 'fail' or 'broken'."""
    try:
        r = subprocess.run(gate, shell=True, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        say("gate timed out; treating as not passed")
        return "fail"
    if r.returncode == 0:
        return "pass"
    reasons = "; ".join(line.strip() for line in (r.stdout + r.stderr).splitlines() if line.strip())
    if r.returncode in BROKEN_GATE_CODES:
        say(f"gate command is broken (exit {r.returncode}): {reasons or 'no output'}")
        return "broken"
    say(f"gate not passed (exit {r.returncode}): {reasons or 'no reason given'}")
    return "fail"


def pressure_level():
    cmd = os.environ.get("BUILD_SLOT_PRESSURE_CMD")
    try:
        if cmd:
            s = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=10).stdout
        else:
            s = subprocess.run(["sysctl", "-n", "kern.memorystatus_vm_pressure_level"],
                               capture_output=True, text=True, timeout=10).stdout
        return int(s.strip())
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def watch(child, opts, signal_group):
    """Wait for the command. Returns (exit code, aborted?)."""
    high_since = None
    unreadable_said = False
    while True:
        try:
            return child.wait(timeout=WATCH_SECONDS), False
        except subprocess.TimeoutExpired:
            pass
        level = pressure_level()
        if level is None:
            if not unreadable_said:
                say("memory pressure unreadable; the build runs without the abort watch")
                unreadable_said = True
            continue
        if level < opts["abort_at_pressure_level"]:
            if high_since is not None:
                say(f"memory pressure back to {level}; carrying on")
            high_since = None
            continue
        now = time.time()
        if high_since is None:
            high_since = now
            say(f"memory pressure at {level}; stopping the build if it lasts {opts['abort_after_seconds']:g} s")
            continue
        if now - high_since < opts["abort_after_seconds"]:
            continue
        say(f"memory pressure at {level} for {int(now - high_since)} s; stopping this build "
            f"(SIGTERM, then SIGKILL after {opts['abort_grace_seconds']:g} s)")
        signal_group(signal.SIGTERM)
        try:
            child.wait(timeout=opts["abort_grace_seconds"])
        except subprocess.TimeoutExpired:
            signal_group(signal.SIGKILL)
            child.wait()
        say(f"build stopped under memory pressure; exit {ABORTED}. Rerun it through the slot: "
            "the gate holds it until pressure is normal")
        return ABORTED, True


def options(args):
    cfg = {}
    if args.config:
        try:
            with open(os.path.expanduser(args.config), encoding="utf-8") as f:
                cfg = json.load(f).get("builds") or {}
        except (OSError, ValueError) as e:
            raise SystemExit(f"build_slot: cannot read --config: {e}")
    opts = {}
    for key, default in DEFAULTS.items():
        given = getattr(args, key, None)
        from_cfg = cfg.get(CONFIG_KEYS[key])
        opts[key] = given if given is not None else (from_cfg if from_cfg is not None else default)
    opts["lock_dir"] = os.path.expanduser(opts["lock_dir"])
    opts["slots"] = int(opts["slots"])
    if opts["slots"] < 1:
        raise SystemExit("build_slot: slots must be at least 1")
    return opts


def run(args):
    if not args.command:
        say("no command given after --")
        return 2
    try:
        opts = options(args)
    except SystemExit as e:
        print(e, file=sys.stderr)
        return 2
    deadline = time.time() + float(opts["wait_minutes"]) * 60
    while True:
        fd, slot_no = acquire(opts["lock_dir"], opts["slots"], deadline, args.label)
        if fd is None:
            say(f"no slot free (or gate not passed) within {opts['wait_minutes']} min; nothing was run")
            return WAIT_TIMEOUT
        if not opts["gate"]:
            break
        verdict = run_gate(opts["gate"])
        if verdict == "pass":
            break
        release(fd)
        if verdict == "broken":
            say(f"nothing was run; fix the gate command (exit {GATE_BROKEN})")
            return GATE_BROKEN
        if time.time() + GATE_RETRY_SECONDS >= deadline:
            say(f"gate still not passed near the end of {opts['wait_minutes']} min; nothing was run")
            return WAIT_TIMEOUT
        time.sleep(GATE_RETRY_SECONDS)

    child = None

    def signal_group(signum):
        try:
            os.killpg(child.pid, signum)
        except (ProcessLookupError, PermissionError):
            pass

    def forward(signum, _frame):
        if child and child.poll() is None:
            signal_group(signum)

    signal.signal(signal.SIGINT, forward)
    signal.signal(signal.SIGTERM, forward)
    try:
        # Its own process group, so a stop reaches its helpers. The lock fd is not passed on, so a
        # long-lived helper that outlives the build cannot hold the slot by holding the fd.
        child = subprocess.Popen(args.command, start_new_session=True)
        record = read_record(fd)
        record["pgid"] = child.pid
        write_record(fd, record)
        if opts["abort_at_pressure_level"]:
            code, _aborted = watch(child, opts, signal_group)
        else:
            code = child.wait()
        return 128 - code if code < 0 else code
    finally:
        release(fd)
        say(f"freed slot-{slot_no}")


def status(args):
    try:
        opts = options(args)
    except SystemExit as e:
        print(e, file=sys.stderr)
        return 2
    lock_dir = opts["lock_dir"]
    try:
        names = sorted(n for n in os.listdir(lock_dir) if n.startswith("slot-") and n.endswith(".lock"))
    except FileNotFoundError:
        names = []
    if not names:
        print("no slots")
    for n in names:
        fd = os.open(os.path.join(lock_dir, n), os.O_RDWR)
        try:
            rec = read_record(fd)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                print(f"{n[:-5]}: held label={rec.get('label')} pid={rec.get('pid')} started={rec.get('started')}")
                continue
            pgid = rec.get("pgid")
            if pgid and group_alive(int(pgid)):
                print(f"{n[:-5]}: held by an orphaned build pgid={pgid} label={rec.get('label')}")
            else:
                print(f"{n[:-5]}: free")
        finally:
            os.close(fd)
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    s = sub.add_parser("status")
    for sp in (r, s):
        sp.add_argument("--config")
        sp.add_argument("--lock-dir")
    r.add_argument("--slots", type=int)
    r.add_argument("--wait-minutes", type=float)
    r.add_argument("--label", default="")
    r.add_argument("--gate", help="shell command that must exit 0 after a slot is taken; prefer "
                   "--config with builds.gate_command, which needs no quoting")
    r.add_argument("--abort-at-pressure-level", type=int,
                   help="stop the build if memory pressure stays at or above this level "
                   "(macOS: 4 = critical); 0 turns the watch off (default)")
    r.add_argument("--abort-after-seconds", type=float)
    r.add_argument("--abort-grace-seconds", type=float)
    r.add_argument("command", nargs=argparse.REMAINDER)
    args = p.parse_args()
    if args.cmd == "run":
        if args.command and args.command[0] == "--":
            args.command = args.command[1:]
        return run(args)
    return status(args)


if __name__ == "__main__":
    sys.exit(main())
