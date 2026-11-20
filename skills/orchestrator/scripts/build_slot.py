#!/usr/bin/env python3
"""Run one build or test command inside a shared build slot, so parallel side sessions take turns.

  build_slot.py run --lock-dir DIR [--slots N] [--wait-minutes M] [--label TEXT] [--gate SHELL_CMD]
                    [--abort-at-pressure-level N [--abort-after-seconds S] [--abort-grace-seconds S]]
                    -- COMMAND [ARG...]
  build_slot.py status --lock-dir DIR

A slot is a directory DIR/slot-<i> (mkdir is atomic), holding holder.json with this process's PID,
the label and the start time. The script waits for a free slot, runs COMMAND, and frees the slot
when COMMAND ends, however it ends (normal exit, error, or SIGINT/SIGTERM, which are passed on).

A slot whose holder PID is no longer alive is stale: it is cleared and taken. A slot held by a live
process is never cleared.

With --gate, the gate command runs after a slot is taken. If it fails (machine under memory
pressure, CPU busy, disk full, a build outside the slots running), the slot is freed at once and
the gate is retried every GATE_RETRY_SECONDS (env BUILD_SLOT_GATE_RETRY_SECONDS, default 30) until
it passes or --wait-minutes runs out. A build never starts on a machine that fails its gate.

With --abort-at-pressure-level N (off unless given), memory pressure is read every WATCH_SECONDS
(env BUILD_SLOT_WATCH_SECONDS, default 15) while COMMAND runs. If it stays at or above N for
--abort-after-seconds (default 60), this script stops its own COMMAND: SIGTERM to COMMAND's process
group, SIGKILL after --abort-grace-seconds (default 30). It never signals any other process. A
reading below N resets the count; an unreadable reading leaves the build running.

Exit codes: COMMAND's own code (128+N if a signal ended it); 75 if no slot came free or the gate
never passed within --wait-minutes (nothing was run); 76 if the build was stopped under memory
pressure; 2 for usage errors. Messages go to stderr, prefixed "build_slot:".
"""
import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import time

WAIT_TIMEOUT = 75
ABORTED = 76
POLL_SECONDS = 10
WATCH_SECONDS = float(os.environ.get("BUILD_SLOT_WATCH_SECONDS", "15"))
GATE_RETRY_SECONDS = int(os.environ.get("BUILD_SLOT_GATE_RETRY_SECONDS", "30"))


def say(msg):
    print(f"build_slot: {msg}", file=sys.stderr, flush=True)


def pid_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def read_holder(slot):
    try:
        with open(os.path.join(slot, "holder.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def try_take(slot, label):
    try:
        os.mkdir(slot)
    except FileExistsError:
        holder = read_holder(slot)
        if holder is None:
            # Taken a moment ago and not yet written, or half-written by a dead process.
            try:
                age = time.time() - os.stat(slot).st_mtime
            except OSError:
                return False
            if age < 60:
                return False
        elif pid_alive(int(holder.get("pid", -1))):
            return False
        say(f"clearing stale slot {os.path.basename(slot)} (holder {holder})")
        shutil.rmtree(slot, ignore_errors=True)
        try:
            os.mkdir(slot)
        except FileExistsError:
            return False
    with open(os.path.join(slot, "holder.json"), "w", encoding="utf-8") as f:
        json.dump({"pid": os.getpid(), "label": label, "started": time.strftime("%Y-%m-%d %H:%M:%S")}, f)
    return True


def gate_passes(gate):
    """Run the gate command (a shell string). True when it exits 0; its output says why not."""
    try:
        r = subprocess.run(gate, shell=True, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        say("gate timed out; treating as not passed")
        return False
    if r.returncode != 0:
        reasons = "; ".join(line.strip() for line in (r.stdout + r.stderr).splitlines() if line.strip())
        say(f"gate not passed (exit {r.returncode}): {reasons or 'no reason given'}")
    return r.returncode == 0


def acquire(lock_dir, slots, deadline, label):
    os.makedirs(lock_dir, exist_ok=True)
    wait_minutes = round(max(deadline - time.time(), 0) / 60, 1)
    waited_since = time.time()
    announced = False
    while True:
        for i in range(1, slots + 1):
            slot = os.path.join(lock_dir, f"slot-{i}")
            if try_take(slot, label):
                waited = int(time.time() - waited_since)
                say(f"took {os.path.basename(slot)} after waiting {waited} s")
                return slot
        if time.time() >= deadline:
            return None
        if not announced:
            say(f"all {slots} slot(s) busy; waiting up to {wait_minutes} min")
            announced = True
        time.sleep(POLL_SECONDS)


def run(args):
    if not args.command:
        say("no command given after --")
        return 2
    deadline = time.time() + args.wait_minutes * 60
    lock_dir = os.path.expanduser(args.lock_dir)
    while True:
        slot = acquire(lock_dir, args.slots, deadline, args.label)
        if slot is None:
            say(f"no slot free (or gate not passed) within {args.wait_minutes} min; nothing was run")
            return WAIT_TIMEOUT
        if not args.gate or gate_passes(args.gate):
            break
        # Never hold a slot while the machine is not fit to build: free it and try again later.
        shutil.rmtree(slot, ignore_errors=True)
        if time.time() + GATE_RETRY_SECONDS >= deadline:
            say(f"gate still not passed near the end of {args.wait_minutes} min; nothing was run")
            return WAIT_TIMEOUT
        time.sleep(GATE_RETRY_SECONDS)
    child = None

    def signal_group(signum):
        # The command runs in its own process group, so its helpers (compilers, test runners) get
        # the signal too. Only this command's group is ever signalled.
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
        child = subprocess.Popen(args.command, start_new_session=True)
        if args.abort_at_pressure_level:
            code = watch(child, args, signal_group)
        else:
            code = child.wait()
        if code == ABORTED:
            return ABORTED
        return 128 - code if code < 0 else code  # killed by signal N: 128+N, as a shell reports it
    finally:
        shutil.rmtree(slot, ignore_errors=True)
        say(f"freed {os.path.basename(slot)}")


def pressure_level():
    """macOS kernel memory pressure (1 normal, 2 warning, 4 critical), or None if unreadable.
    BUILD_SLOT_PRESSURE_CMD replaces the reading with a shell command's output (for tests)."""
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


def watch(child, args, signal_group):
    """Wait for the command; stop it if memory pressure stays at or above the abort level.

    Pressure is read every WATCH_SECONDS. Only an unbroken run of readings at or above
    --abort-at-pressure-level lasting --abort-after-seconds stops the build: SIGTERM to its process
    group, then SIGKILL after --abort-grace-seconds. Returns the command's code, or ABORTED."""
    high_since = None
    unreadable_said = False
    while True:
        try:
            return child.wait(timeout=WATCH_SECONDS)
        except subprocess.TimeoutExpired:
            pass
        level = pressure_level()
        if level is None:
            if not unreadable_said:
                say("memory pressure unreadable; the build runs without the abort watch")
                unreadable_said = True
            continue
        if level < args.abort_at_pressure_level:
            if high_since is not None:
                say(f"memory pressure back to {level}; carrying on")
            high_since = None
            continue
        now = time.time()
        if high_since is None:
            high_since = now
            say(f"memory pressure at {level}; stopping the build if it lasts "
                f"{args.abort_after_seconds:g} s")
            continue
        if now - high_since < args.abort_after_seconds:
            continue
        say(f"memory pressure at {level} for {int(now - high_since)} s; stopping this build "
            f"(SIGTERM, then SIGKILL after {args.abort_grace_seconds:g} s)")
        signal_group(signal.SIGTERM)
        try:
            child.wait(timeout=args.abort_grace_seconds)
        except subprocess.TimeoutExpired:
            signal_group(signal.SIGKILL)
            child.wait()
        say(f"build stopped under memory pressure; exit {ABORTED}. Rerun it through the slot: "
            "the gate holds it until pressure is normal")
        return ABORTED


def status(args):
    lock_dir = os.path.expanduser(args.lock_dir)
    try:
        names = sorted(n for n in os.listdir(lock_dir) if n.startswith("slot-"))
    except FileNotFoundError:
        names = []
    if not names:
        print("no slots held")
    for n in names:
        holder = read_holder(os.path.join(lock_dir, n)) or {}
        pid = int(holder.get("pid", -1))
        state = "live" if pid > 0 and pid_alive(pid) else "stale"
        print(f"{n}: {state} pid={pid} label={holder.get('label')} started={holder.get('started')}")
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--lock-dir", required=True)
    r.add_argument("--slots", type=int, default=1)
    r.add_argument("--wait-minutes", type=float, default=60)
    r.add_argument("--label", default="")
    r.add_argument("--gate", default="", help="shell command that must exit 0 after a slot is taken; "
                   "otherwise the slot is freed and the gate retried until --wait-minutes")
    r.add_argument("--abort-at-pressure-level", type=int, default=0,
                   help="stop the build if memory pressure stays at or above this level "
                   "(macOS: 4 = critical); 0 (default) turns the watch off")
    r.add_argument("--abort-after-seconds", type=float, default=60)
    r.add_argument("--abort-grace-seconds", type=float, default=30)
    r.add_argument("command", nargs=argparse.REMAINDER)
    s = sub.add_parser("status")
    s.add_argument("--lock-dir", required=True)
    args = p.parse_args()
    if args.cmd == "run":
        if args.command and args.command[0] == "--":
            args.command = args.command[1:]
        if args.slots < 1:
            say("--slots must be at least 1")
            return 2
        return run(args)
    return status(args)


if __name__ == "__main__":
    sys.exit(main())
