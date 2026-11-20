#!/usr/bin/env python3
"""Run one build or test command inside a shared build slot, so parallel side sessions take turns.

  build_slot.py run --lock-dir DIR [--slots N] [--wait-minutes M] [--label TEXT] -- COMMAND [ARG...]
  build_slot.py status --lock-dir DIR

A slot is a directory DIR/slot-<i> (mkdir is atomic), holding holder.json with this process's PID,
the label and the start time. The script waits for a free slot, runs COMMAND, and frees the slot
when COMMAND ends, however it ends (normal exit, error, or SIGINT/SIGTERM, which are passed on).

A slot whose holder PID is no longer alive is stale: it is cleared and taken. A slot held by a live
process is never cleared.

Exit codes: COMMAND's own code; 75 if no slot came free within --wait-minutes (nothing was run);
2 for usage errors. Messages go to stderr, prefixed "build_slot:".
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
POLL_SECONDS = 10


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


def acquire(lock_dir, slots, wait_minutes, label):
    os.makedirs(lock_dir, exist_ok=True)
    deadline = time.time() + wait_minutes * 60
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
    slot = acquire(os.path.expanduser(args.lock_dir), args.slots, args.wait_minutes, args.label)
    if slot is None:
        say(f"no slot free after {args.wait_minutes} min; nothing was run")
        return WAIT_TIMEOUT
    child = None

    def forward(signum, _frame):
        if child and child.poll() is None:
            child.send_signal(signum)

    signal.signal(signal.SIGINT, forward)
    signal.signal(signal.SIGTERM, forward)
    try:
        child = subprocess.Popen(args.command)
        code = child.wait()
        return 128 - code if code < 0 else code  # killed by signal N: 128+N, as a shell reports it
    finally:
        shutil.rmtree(slot, ignore_errors=True)
        say(f"freed {os.path.basename(slot)}")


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
