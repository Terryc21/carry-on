#!/usr/bin/env python3
"""Tests for the orchestrator skill's scripts (build_slot, measure_ready, machine_gate) and its hook.

Run from the repository root:
  python3 -m unittest discover -s tests -v

Everything runs in temporary folders. build_slot's waits are shortened through its test
environment variables, and memory pressure is simulated through BUILD_SLOT_PRESSURE_CMD, so no
test depends on the machine's real load. The checks that matter most are the ones that guard a
real machine: one build at a time (including after a crash), a stopped build that stops all of its
processes, and a READY note that fails when anything it claims has changed.
"""
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "orchestrator" / "scripts"
SLOT = SCRIPTS / "build_slot.py"
MEASURE = SCRIPTS / "measure_ready.py"
GATE = SCRIPTS / "machine_gate.py"
SKILL_DIR = SCRIPTS.parent
HOOK = SKILL_DIR / "hooks" / "suggest_orchestrator.py"
PY = sys.executable

FAST = dict(os.environ, BUILD_SLOT_POLL_SECONDS="0.2", BUILD_SLOT_GATE_RETRY_SECONDS="0.3",
            BUILD_SLOT_WATCH_SECONDS="0.2")
GIT_ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid",
               GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")


def py_cmd(code, *args):
    return [PY, "-c", code, *args]


SLEEP_LOG = ("import sys,time;open(sys.argv[1],'a').write('start %f\\n'%time.time());"
             "time.sleep(float(sys.argv[2]));open(sys.argv[1],'a').write('end %f\\n'%time.time())")


class SlotTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.locks = self.dir / "locks"
        self.env = dict(FAST)
        self.procs = []

    def tearDown(self):
        for p in self.procs:
            if p.poll() is None:
                p.kill()
                p.wait()
            p.stderr.close()
        self.tmp.cleanup()

    def slot(self, *args, cmd, wait="0.5", env=None, popen=False):
        argv = [PY, "-I", str(SLOT), "run", "--lock-dir", str(self.locks), "--wait-minutes", wait,
                *args, "--", *cmd]
        if popen:
            p = subprocess.Popen(argv, env=env or self.env, stderr=subprocess.PIPE, text=True)
            self.procs.append(p)
            return p
        return subprocess.run(argv, env=env or self.env, capture_output=True, text=True, timeout=120)

    def wait_until_running(self, slot_no=1, timeout=30):
        """Wait until the wrapper has started its build and recorded the build's process group.
        A fixed sleep is not enough: under load the wrapper can take seconds to start."""
        path = self.locks / f"slot-{slot_no}.lock"
        end = time.time() + timeout
        while time.time() < end:
            try:
                if "pgid" in path.read_text():
                    return
            except FileNotFoundError:
                pass
            time.sleep(0.05)
        self.fail(f"slot-{slot_no} never recorded a running build")

    def intervals(self, log):
        stamps = [line.split() for line in log.read_text().splitlines()]
        starts = sorted(float(v) for k, v in stamps if k == "start")
        ends = sorted(float(v) for k, v in stamps if k == "end")
        return list(zip(starts, ends))

    def test_one_slot_never_overlaps_even_with_many_waiters(self):
        log = self.dir / "log"
        procs = [self.slot(cmd=py_cmd(SLEEP_LOG, str(log), "0.4"), popen=True) for _ in range(5)]
        for p in procs:
            self.assertEqual(p.wait(timeout=60), 0, p.stderr.read())
        iv = self.intervals(log)
        self.assertEqual(len(iv), 5)
        for (s1, e1), (s2, _) in zip(iv, iv[1:]):
            self.assertGreaterEqual(s2, e1 - 0.01, "two builds ran at once on one slot")

    def test_two_slots_run_together(self):
        log = self.dir / "log"
        a = self.slot("--slots", "2", cmd=py_cmd(SLEEP_LOG, str(log), "6"), popen=True)
        self.wait_until_running(1)
        b = self.slot("--slots", "2", cmd=py_cmd(SLEEP_LOG, str(log), "0.1"))
        a.wait(timeout=30)
        self.assertEqual(b.returncode, 0)
        (s1, e1), (s2, _) = self.intervals(log)
        self.assertLess(s2, e1, "second slot waited for the first")

    def test_exit_code_passes_through(self):
        self.assertEqual(self.slot(cmd=py_cmd("import sys;sys.exit(7)")).returncode, 7)

    def test_command_exiting_76_is_not_reported_as_an_abort(self):
        r = self.slot(cmd=py_cmd("import sys;sys.exit(76)"))
        self.assertEqual(r.returncode, 76)
        self.assertNotIn("memory pressure", r.stderr)

    def test_held_slot_times_out_with_75_and_runs_nothing(self):
        holder = self.slot(cmd=py_cmd("import time;time.sleep(3)"), popen=True)
        self.wait_until_running()
        marker = self.dir / "ran"
        r = self.slot(cmd=py_cmd("import sys;open(sys.argv[1],'w')", str(marker)), wait="0.02")
        holder.wait(timeout=30)
        self.assertEqual(r.returncode, 75, r.stderr)
        self.assertFalse(marker.exists())

    def test_killed_wrapper_keeps_slot_held_until_its_build_ends(self):
        # The wrapper is SIGKILLed (no cleanup runs); its build keeps going. The slot must stay
        # held until that orphaned build ends, then come free.
        wrapper = self.slot(cmd=py_cmd("import time;time.sleep(4)"), popen=True)
        self.wait_until_running()
        os.kill(wrapper.pid, signal.SIGKILL)
        wrapper.wait()
        r = self.slot(cmd=py_cmd("pass"), wait="0.02")
        self.assertEqual(r.returncode, 75, "slot came free while the orphaned build still ran")
        self.assertEqual(self.slot(cmd=py_cmd("pass"), wait="0.5").returncode, 0,
                         "slot never came free after the orphaned build ended")

    def test_sigterm_reaches_the_build_and_frees_the_slot(self):
        p = self.slot(cmd=py_cmd("import time;time.sleep(30)"), popen=True)
        self.wait_until_running()
        p.send_signal(signal.SIGTERM)
        self.assertEqual(p.wait(timeout=20), 143)
        self.assertEqual(self.slot(cmd=py_cmd("pass"), wait="0.05").returncode, 0)

    def test_gate_failing_then_passing_runs_once_it_passes(self):
        flag = self.dir / "flag"
        gate = f"test -f '{flag}' || {{ touch '{flag}'; echo not-yet; exit 1; }}"
        r = self.slot("--gate", gate, cmd=py_cmd("print('ran')"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("gate not passed", r.stderr)
        self.assertIn("ran", r.stdout)

    def test_gate_that_never_passes_times_out_with_75(self):
        r = self.slot("--gate", "exit 1", cmd=py_cmd("print('ran')"), wait="0.03")
        self.assertEqual(r.returncode, 75)
        self.assertNotIn("ran", r.stdout)

    def test_broken_gate_fails_fast_with_77(self):
        for gate in ("exit 2", "no-such-command-xyz"):
            t0 = time.time()
            r = self.slot("--gate", gate, cmd=py_cmd("print('ran')"), wait="1")
            self.assertEqual(r.returncode, 77, (gate, r.stderr))
            self.assertLess(time.time() - t0, 10, "a broken gate waited instead of failing")
            self.assertNotIn("ran", r.stdout)

    def test_sustained_critical_pressure_stops_the_whole_build_with_76(self):
        level = self.dir / "level"
        level.write_text("4")
        env = dict(self.env, BUILD_SLOT_PRESSURE_CMD=f"cat '{level}'")
        child_pid = self.dir / "child"
        cmd = ["bash", "-c", f"{PY} -c 'import time;time.sleep(30)' & echo $! > '{child_pid}'; wait"]
        r = self.slot("--abort-at-pressure-level", "4", "--abort-after-seconds", "0.6",
                      "--abort-grace-seconds", "1", cmd=cmd, env=env)
        self.assertEqual(r.returncode, 76, r.stderr)
        self.assertIn("stopped under memory pressure", r.stderr)
        time.sleep(0.3)
        with self.assertRaises(ProcessLookupError, msg="the build's helper process survived"):
            os.kill(int(child_pid.read_text()), 0)

    def test_brief_spike_does_not_stop_the_build(self):
        level = self.dir / "level"
        level.write_text("4")
        env = dict(self.env, BUILD_SLOT_PRESSURE_CMD=f"cat '{level}'")
        code = f"import time;time.sleep(0.4);open('{level}','w').write('1');time.sleep(1)"
        r = self.slot("--abort-at-pressure-level", "4", "--abort-after-seconds", "1",
                      cmd=py_cmd(code), env=env)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_abort_is_off_unless_asked(self):
        level = self.dir / "level"
        level.write_text("4")
        env = dict(self.env, BUILD_SLOT_PRESSURE_CMD=f"cat '{level}'")
        self.assertEqual(self.slot(cmd=py_cmd("import time;time.sleep(0.8)"), env=env).returncode, 0)

    def test_config_supplies_lock_dir_and_gate(self):
        cfg = self.dir / "cfg.json"
        other = self.dir / "other-locks"
        cfg.write_text(json.dumps({"builds": {"lock_dir": str(other), "gate_command": "exit 2"}}))
        argv = [PY, "-I", str(SLOT), "run", "--config", str(cfg), "--", *py_cmd("print('ran')")]
        r = subprocess.run(argv, env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 77, r.stderr)
        self.assertTrue(other.is_dir(), "lock_dir from the config was not used")

    def test_status_shows_held_and_free(self):
        p = self.slot("--label", "busy-one", cmd=py_cmd("import time;time.sleep(2)"), popen=True)
        self.wait_until_running()
        st = subprocess.run([PY, "-I", str(SLOT), "status", "--lock-dir", str(self.locks)],
                            capture_output=True, text=True).stdout
        self.assertIn("held", st)
        self.assertIn("busy-one", st)
        p.wait(timeout=30)
        st = subprocess.run([PY, "-I", str(SLOT), "status", "--lock-dir", str(self.locks)],
                            capture_output=True, text=True).stdout
        self.assertNotIn("held", st)


class MeasureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name).resolve()
        self.wt = self.dir / "wt"
        self.wt.mkdir()
        for args in (["init", "-q"], ["config", "user.name", "t"], ["config", "user.email", "t@e"]):
            subprocess.run(["git", *args], cwd=self.wt, env=GIT_ENV, check=True)
        (self.wt / "a.txt").write_text("a\n")
        subprocess.run(["git", "add", "a.txt"], cwd=self.wt, env=GIT_ENV, check=True)
        subprocess.run(["git", "commit", "-qm", "base"], cwd=self.wt, env=GIT_ENV, check=True)
        (self.wt / "a.txt").write_text("changed\n")

    def tearDown(self):
        self.tmp.cleanup()

    def sha(self, path):
        import hashlib
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()

    def wt_hash(self):
        out = subprocess.run([PY, "-I", str(MEASURE), "worktree-hash", str(self.wt)],
                             capture_output=True, text=True, check=True).stdout
        return out.split()[1]

    def note(self, body):
        p = self.dir / "note.md"
        p.write_text(body)
        return p

    def check(self, note, *extra):
        return subprocess.run([PY, "-I", str(MEASURE), "check", str(note), *extra],
                              capture_output=True, text=True, timeout=60)

    def standard_note(self, fingerprint=None):
        a = self.wt / "a.txt"
        fp = f"**Fingerprint (verbatim):** `{fingerprint}`\n" if fingerprint else ""
        return self.note(
            f"# X READY\n{fp}"
            f"| Handoff | `{a}` | `{self.sha(a)}` |\n"
            f"| Worktree (uncommitted) | `{self.wt}`, branch x | see below |\n"
            f"**Worktree fingerprint:** `{self.wt_hash()}`\n")

    def test_clean_note_passes(self):
        r = self.check(self.standard_note())
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(r.stdout.count("PASS"), 2)

    def test_edit_after_the_note_fails_hash_and_worktree(self):
        note = self.standard_note()
        (self.wt / "a.txt").write_text("late edit\n")
        r = self.check(note)
        self.assertEqual(r.returncode, 1)
        self.assertIn("FAIL hashes", r.stdout)
        self.assertIn("FAIL worktree", r.stdout)

    def test_untracked_file_after_the_note_fails_worktree_only(self):
        note = self.standard_note()
        (self.wt / "new.txt").write_text("x\n")
        r = self.check(note)
        self.assertIn("PASS hashes", r.stdout)
        self.assertIn("FAIL worktree", r.stdout)

    def test_rename_is_hashed_and_a_later_edit_to_it_is_caught(self):
        subprocess.run(["git", "mv", "a.txt", "b.txt"], cwd=self.wt, env=GIT_ENV, check=True)
        before = self.wt_hash()
        (self.wt / "b.txt").write_text("edited after rename\n")
        self.assertNotEqual(before, self.wt_hash())

    def test_line_with_several_hashes_is_reported_not_dropped(self):
        a = self.wt / "a.txt"
        h = self.sha(a)
        note = self.note(f"Stacked on: `{a}` (`{h}`) then `{a}` (`{h}`)\n")
        r = self.check(note)
        self.assertIn("SKIP hashes", r.stdout)
        self.assertIn("could not pair", r.stdout)

    def test_fingerprint_must_match_exactly(self):
        fake = self.dir / "fp.sh"
        fake.write_text("#!/bin/sh\necho 'Proj/X r1 · handoff abc extra'\n")
        fake.chmod(0o755)
        cfg = self.dir / "cfg.json"
        cfg.write_text(json.dumps({"review": {"fingerprint_command": [str(fake), "{handoff}"]}}))
        r = self.check(self.standard_note("Proj/X r1 · handoff abc"), "--config", str(cfg))
        self.assertIn("FAIL fingerprint", r.stdout)
        fake.write_text("#!/bin/sh\necho 'Proj/X r1 · handoff abc'\n")
        r = self.check(self.standard_note("Proj/X r1 · handoff abc"), "--config", str(cfg))
        self.assertIn("PASS fingerprint", r.stdout)

    def test_nothing_measurable_exits_3(self):
        r = self.check(self.note("# X READY\nNothing here.\n"))
        self.assertEqual(r.returncode, 3, r.stdout)

    def test_missing_worktree_is_a_fail_not_a_crash(self):
        note = self.note(f"| Worktree | `{self.dir / 'gone'}` | x |\n"
                         f"**Worktree fingerprint:** `{'0' * 64}`\n")
        r = self.check(note)
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("FAIL worktree", r.stdout)
        self.assertNotIn("Traceback", r.stderr)

    def test_not_a_git_folder_is_a_fail_not_a_crash(self):
        plain = self.dir / "plain"
        plain.mkdir()
        note = self.note(f"| Worktree | `{plain}` | x |\n**Worktree fingerprint:** `{'0' * 64}`\n")
        r = self.check(note)
        self.assertIn("FAIL worktree", r.stdout)
        self.assertNotIn("Traceback", r.stderr)

    def test_hash_list_entries_are_measured(self):
        listing = self.dir / "file-sha256.txt"
        listing.write_text(f"{self.sha(self.wt / 'a.txt')}  a.txt\n")
        note = self.note(f"| Evidence per-file hash list | `{listing}` | `{self.sha(listing)}` |\n"
                         f"| Worktree | `{self.wt}` | see below |\n")
        r = self.check(note)
        self.assertIn("PASS hash list", r.stdout)
        (self.wt / "a.txt").write_text("edited after the list\n")
        r = self.check(note)
        self.assertIn("FAIL hash list", r.stdout)
        self.assertIn("changed: a.txt", r.stdout)

    def test_slot_reading_shows_held_then_free(self):
        locks = self.dir / "locks"
        cfg = self.dir / "cfg.json"
        cfg.write_text(json.dumps({"builds": {"lock_dir": str(locks)}}))
        holder = subprocess.Popen([PY, "-I", str(SLOT), "run", "--config", str(cfg), "--label", "holder-x",
                                   "--", *py_cmd("import time;time.sleep(3)")],
                                  env=FAST, stderr=subprocess.DEVNULL)
        end = time.time() + 30
        while time.time() < end:
            try:
                if "pgid" in (locks / "slot-1.lock").read_text():
                    break
            except FileNotFoundError:
                pass
            time.sleep(0.05)
        r = self.check(self.standard_note(), "--config", str(cfg))
        self.assertIn("holder-x", [l for l in r.stdout.splitlines() if "slots" in l][0])
        holder.wait(timeout=30)
        r = self.check(self.standard_note(), "--config", str(cfg))
        self.assertIn("INFO slots: no slots held", r.stdout)


class GateTests(unittest.TestCase):
    def gate(self, *args):
        return subprocess.run([PY, "-I", str(GATE), *args], capture_output=True, text=True, timeout=60)

    def test_lenient_limits_pass(self):
        self.assertEqual(self.gate("check", "--disk", "/:100", "--disk", "/:0G").returncode, 0)

    def test_each_disk_form_fails_when_crossed(self):
        r = self.gate("check", "--disk", "/:0.001")
        self.assertEqual(r.returncode, 1)
        self.assertIn("stop at", r.stdout)
        r = self.gate("check", "--disk", "/:999999G")
        self.assertEqual(r.returncode, 1)
        self.assertIn("GB free", r.stdout)

    def test_bad_disk_spec_exits_2_so_the_slot_reports_a_broken_gate(self):
        for spec in ("nocolon", "/:abcG", ":90"):
            self.assertEqual(self.gate("check", "--disk", spec).returncode, 2, spec)

    def test_running_process_blocks(self):
        sleeper = subprocess.Popen(["sleep", "20"])
        try:
            r = self.gate("check", "--no-process", "sleep")
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("sleep process", r.stdout)
        finally:
            sleeper.kill()
            sleeper.wait()

    def test_report_is_json_with_every_reading(self):
        d = json.loads(self.gate("report", "--disk", "/").stdout)
        for key in ("memory_pressure_level", "cpu_idle_pct", "disk_used_pct", "disk_free_gb",
                    "booted_simulator_count", "build_processes"):
            self.assertIn(key, d)


class HookTests(unittest.TestCase):
    def hook(self, prompt, skill_dir=SKILL_DIR):
        env = dict(os.environ, ORCHESTRATOR_SKILL_DIR=str(skill_dir))
        return subprocess.run([PY, "-I", str(HOOK)], input=json.dumps({"prompt": prompt}),
                              env=env, capture_output=True, text=True, timeout=30)

    def test_the_marker_the_hook_needs_is_in_skill_md(self):
        sys.path.insert(0, str(HOOK.parent))
        import importlib
        hook = importlib.import_module("suggest_orchestrator")
        self.assertIn(hook.MARKER, (SKILL_DIR / "SKILL.md").read_text())

    def test_matching_prompt_adds_the_note(self):
        r = self.hook("please work through these rows overnight")
        self.assertEqual(r.returncode, 0)
        out = json.loads(r.stdout)
        self.assertIn("/orchestrator", out["hookSpecificOutput"]["additionalContext"])

    def test_silent_cases(self):
        for prompt in ("/orchestrator start", "Row A1 ... write <notes>/5x-READY-A1.md overnight",
                       "fix the price watch bug", ""):
            r = self.hook(prompt)
            self.assertEqual((r.returncode, r.stdout.strip()), (0, ""), prompt)

    def test_silent_when_the_skill_is_not_this_one(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "SKILL.md").write_text("name: orchestrator\n")
            self.assertEqual(self.hook("overnight please", d).stdout.strip(), "")
            self.assertEqual(self.hook("overnight please", Path(d) / "missing").stdout.strip(), "")

    def test_bad_input_never_blocks(self):
        env = dict(os.environ, ORCHESTRATOR_SKILL_DIR=str(SKILL_DIR))
        r = subprocess.run([PY, "-I", str(HOOK)], input="not json", env=env,
                           capture_output=True, text=True, timeout=30)
        self.assertEqual((r.returncode, r.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
