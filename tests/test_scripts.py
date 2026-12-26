import contextlib
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import crewcontrol  # noqa: E402
import heavy_run  # noqa: E402
import mac_processes  # noqa: E402
import review_waiting  # noqa: E402
from crewcontrol import Branches, parse_profile  # noqa: E402
from tests.test_policy import base_profile  # noqa: E402

PROFILE = str(ROOT / "examples/profile.toml")
NOW = datetime(2026, 12, 23, 20, 0, tzinfo=timezone.utc)
HEAD, OLD = "a" * 40, "b" * 40


class HeavyRun(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.slots = Path(tmp.name)

    def command(self, *command):
        return [sys.executable, str(ROOT / "scripts/heavy_run.py"), PROFILE,
                "--slots-dir", str(self.slots), "--", *command]

    def with_options(self, *options, command=("true",)):
        line = self.command(*command)
        return [*line[:3], *options, *line[3:]]

    def test_passes_the_exit_code_through(self):
        self.assertEqual(subprocess.run(self.command(sys.executable, "-c", "raise SystemExit(7)")).returncode, 7)

    def test_third_run_waits_for_a_free_slot(self):
        held = [heavy_run.take_slot(self.slots, 2) for _ in range(2)]
        self.assertIsNone(heavy_run.take_slot(self.slots, 2))
        run = subprocess.Popen(self.command("true"), stderr=subprocess.PIPE, text=True)
        self.assertIn("Waiting", run.stderr.readline())
        time.sleep(0.2)
        self.assertIsNone(run.poll())
        held.pop().close()
        run.communicate(timeout=15)
        self.assertEqual(run.returncode, 0)
        held.pop().close()


    def test_alone_waits_for_every_other_heavy_run(self):
        held = [heavy_run.take_slot(self.slots, 2) for _ in range(2)]
        held.pop(0).close()     # one place is free, which is enough for any other run
        run = subprocess.Popen(self.with_options("--alone", "--settle", "0"), stderr=subprocess.PIPE, text=True)
        self.assertIn("runs alone", run.stderr.readline())
        self.assertIsNone(heavy_run.take_slot(self.slots, 1))       # nobody can get in front of it any more
        held.pop().close()
        run.communicate(timeout=15)
        self.assertEqual(run.returncode, 0)

    def test_exclusive_waits_for_the_apps_full_check(self):
        with tempfile.TemporaryDirectory() as home:
            repository = crewcontrol.load_profile(PROFILE).repository
            with mock.patch.dict(os.environ, {"HOME": home}):
                held = heavy_run.take(heavy_run.app_lock(repository))
            run = subprocess.Popen(self.with_options("--exclusive"), stderr=subprocess.PIPE, text=True,
                                   env={**os.environ, "HOME": home})
            self.assertIn("simulator or screen", run.stderr.readline())
            slot = heavy_run.take_slot(self.slots, 1)       # it holds up nobody else meanwhile
            self.assertIsNotNone(slot)
            slot.close()
            held.close()
            run.communicate(timeout=15)
            self.assertEqual(run.returncode, 0)

    def test_it_counts_the_simulators_a_run_uses(self):
        test = "xcodebuild test-without-building -scheme App -destination platform=iOS Simulator,id="
        def table(*commands):
            return [(10, 1, "bash", "bash trial.sh"),
                    *((20 + n, 10, command.split()[0], command) for n, command in enumerate(commands)),
                    (90, 1, "xcodebuild", test + "somebody-elses")]

        def said(*commands, exclusive=True):
            return heavy_run.not_allowed(heavy_run.started_by(10, table(*commands)), exclusive)
        self.assertIsNone(said(test + "A"))
        self.assertIn("--exclusive", said(test + "A", exclusive=False))
        self.assertIn("2 simulators", said(test + "A", test + "B"))
        self.assertIn("2 simulators", said(test + "A -destination platform=iOS Simulator,name=iPad"))
        nested = [(10, 1, "xcodebuild", test + "A"), (11, 10, "xcodebuild", test + "A")]
        self.assertIsNone(heavy_run.not_allowed(nested, True))
        for harmless in ("xcodebuild build-for-testing -destination generic/platform=iOS Simulator",
                         "xcodebuild build -destination platform=iOS Simulator,name=iPhone",
                         "xcodebuild test -destination platform=macOS,arch=arm64", f"grep {test}A log"):
            self.assertIsNone(said(harmless, exclusive=False), harmless)

    def test_ps_shows_every_program_on_this_system(self):
        """Its column for the name isn't equally wide everywhere, and one too many made every row vanish."""
        long = self.slots / "a name longer than the column"
        long.symlink_to("/bin/sh")        # not sleep: newer systems have one program for many names
        children = [subprocess.Popen([shutil.which("sleep"), "20"]), subprocess.Popen([str(long), "-c", "read x"], stdin=subprocess.PIPE)]
        self.addCleanup(lambda: [(child.kill(), child.communicate()) for child in children])
        time.sleep(0.3)
        rows = {row[0]: row for row in heavy_run.by_ps()}
        self.assertEqual(rows[children[0].pid][1:3], (os.getpid(), "sleep"))
        self.assertTrue(rows[children[0].pid][3].endswith("sleep 20"))
        self.assertEqual(rows[children[1].pid][3], f"{long} -c read x")
        self.assertIn(os.getpid(), rows)
        self.assertIn(os.getpid(), [row[0] for row in heavy_run.processes()])

    def test_a_system_without_ps_still_runs_commands(self):
        with mock.patch.object(subprocess, "run", side_effect=FileNotFoundError("ps")):
            self.assertEqual(heavy_run.by_ps(), [])
        with mock.patch.object(heavy_run, "processes", return_value=[]):
            before = [signal.getsignal(number) for number in heavy_run.STOP]
            try:
                self.assertEqual(heavy_run.run(["sleep", "6"], [], []), 0)      # long enough for one look
            finally:
                for number, handler in zip(heavy_run.STOP, before):
                    signal.signal(number, handler)

    def test_xcode_is_refused_on_a_computer_that_isnt_a_mac(self):
        ran = self.slots / "ran"
        with mock.patch.object(crewcontrol, "on_a_mac", lambda: False), contextlib.redirect_stderr(io.StringIO()) as said:
            self.assertEqual(heavy_run.main([PROFILE, "--xcode", "--seat-dir", str(self.slots), "--", "touch", str(ran)]), 2)
        self.assertIn("runs only on a Mac", said.getvalue())
        self.assertFalse(ran.exists() or (self.slots / "seat.lock").exists())

    def test_a_worker_gets_its_workspace_on_every_system(self):
        """workspace.py loads the whole of the Xcode lock, also where there is no Xcode."""
        orca = self.slots / "orca"
        orca.write_text("#!/bin/sh\necho '{\"result\": {\"worktree\": {\"path\": \"/work/t-1\"}}}'\n")
        orca.chmod(0o755)
        env = {key: value for key, value in os.environ.items() if not key.startswith("CREW_")}
        done = subprocess.run([sys.executable, str(ROOT / "xcode_turn" / "workspace.py"), "new", str(self.slots), "--name", "t-1",
                               "--base-branch", "origin/develop"], capture_output=True, text=True,
                              env={**env, "HOME": str(self.slots), "PATH": f"{self.slots}{os.pathsep}{os.environ['PATH']}"})
        self.assertEqual((done.returncode, done.stdout), (0, "/work/t-1\n"), done.stderr)

    @unittest.skipUnless(sys.platform == "darwin", "asks macOS itself, which only a Mac can answer")
    def test_macos_says_directly_what_ps_says(self):
        """The watch over Xcode can't wait for a program to start. (D-081)"""
        child = subprocess.Popen(["/bin/sleep", "20"], cwd=self.slots)
        ended = subprocess.Popen(["/usr/bin/true"])
        self.addCleanup(lambda: (child.kill(), child.wait(), ended.wait()))
        time.sleep(0.3)
        row = (child.pid, os.getpid(), "sleep", "/bin/sleep 20")
        direct, said = heavy_run.processes(), heavy_run.by_ps()
        self.assertIn(row, direct)
        self.assertIn(row, said)
        both = {one[0]: one for one in direct}.keys() & {one[0]: one for one in said}.keys()
        self.assertGreater(len(both), 0.9 * len(said))
        by_number = {one[0]: one for one in said}
        others = [one for one in direct if one[0] in both and (one[1], one[2][:15]) != (
            by_number[one[0]][1], by_number[one[0]][2][:15].strip())]
        self.assertLess(len(others), 5, others)     # one that just became another program, between the two looks
        self.assertIn((child.pid, os.getpid(), "sleep", "/bin/sleep"), heavy_run.processes(heavy_run.needed))     # only where it is
        self.assertEqual([mac_processes.living(one) for one in (child.pid, ended.pid, 1)], [True, False, True])
        self.assertNotIn(ended.pid, [one[0] for one in direct])
        self.assertEqual(mac_processes.folder_of(child.pid), str(Path(self.slots).resolve()))
        with mock.patch.object(mac_processes, "_numbers", lambda: []):
            self.assertIn(row, heavy_run.processes())        # `ps`, when macOS doesn't say it directly

    def test_a_script_with_two_simulators_is_stopped_with_all_it_started(self):
        left = self.slots / "left"
        script = f"(sleep 9; touch '{left}') & (sleep 9; touch '{left}') & wait"
        real = heavy_run.processes()
        self.assertIn(os.getpid(), [row[0] for row in real])

        def pretend(*_):
            return [(a, b, "xcodebuild", "xcodebuild test -destination platform=iOS Simulator,id=A")
                    if program == "sleep" else (a, b, program, command) for a, b, program, command in heavy_run_processes()]
        heavy_run_processes, before = heavy_run.processes, [signal.getsignal(number) for number in heavy_run.STOP]
        try:
            with mock.patch("heavy_run.processes", pretend), contextlib.redirect_stderr(io.StringIO()) as said:
                self.assertEqual(heavy_run.run(["/bin/bash", "-c", script], [], [], exclusive=True), 2)
        finally:
            for number, handler in zip(heavy_run.STOP, before):
                signal.signal(number, handler)
        self.assertIn("2 simulators at once", said.getvalue())
        time.sleep(5)
        self.assertFalse(left.exists())

    def test_a_run_that_hangs_is_stopped_with_all_it_started_and_frees_its_place(self):
        pids = self.slots / "pids"
        # A script that waits for one deaf to the friendly signal, and for one that another script started.
        script = (f"(trap '' TERM; while :; do sleep 1; done) & echo $! >> '{pids}'; "
                  f"/bin/bash -c 'sleep 60 & echo $! >> \"{pids}\"; wait' & "
                  # And for one that starts another while it's being stopped.
                  f"(trap 'sleep 60 & echo $! >> \"{pids}\"; /bin/sleep 0.3; exit' TERM; while :; do sleep 1; done) & wait")
        done = subprocess.run(self.with_options("--minutes", "0.05", "--busy", "0", command=("/bin/bash", "-c", script)),
                              stderr=subprocess.PIPE, text=True, timeout=60)
        self.assertEqual(done.returncode, heavy_run.OUT_OF_TIME, done.stderr)
        self.assertIn("stopped after 0.05 minutes", done.stderr)
        self.assertNotIn(heavy_run.OVERLOADED, done.stderr)     # or the test that hangs would be started once more
        numbers = [int(line) for line in pids.read_text().split()]
        self.assertEqual(len(numbers), 3)
        self.assertEqual([mac_processes.living(number) for number in numbers], [False] * 3)
        held = [heavy_run.take_slot(self.slots, 2) for _ in range(2)]
        self.assertNotIn(None, held)
        for slot in held:
            slot.close()

    def test_the_time_limit_leaves_everything_else_alone(self):
        # Waiting for a turn takes longer here than the limit, and the command itself doesn't.
        held = [heavy_run.take_slot(self.slots, 2) for _ in range(2)]
        run = subprocess.Popen(self.with_options("--minutes", "0.05"), stderr=subprocess.PIPE, text=True)
        self.assertIn("Waiting", run.stderr.readline())
        time.sleep(4)
        for slot in held:
            slot.close()
        self.assertNotIn("stopped after", run.communicate(timeout=15)[1])
        self.assertEqual(run.returncode, 0)
        # The full check's own steps have a limit of their own.
        step = ("/bin/sh", "-c", "sleep 6", heavy_run.FULL_CHECK)
        self.assertEqual(subprocess.run(self.with_options("--minutes", "0.01", command=step)).returncode, 0)
        self.assertEqual(subprocess.run(self.with_options("--minutes", "0"), stderr=subprocess.DEVNULL).returncode, 2)
        # Nobody who says nothing is cut off early: twice the longest run seen.
        self.assertGreaterEqual(heavy_run.LONGEST, 60)

    def test_the_wait_for_a_simulators_start_isnt_the_commands_own_time(self):
        class Starts:
            folder, variables, step = self.slots, staticmethod(lambda: None), staticmethod(lambda: None)
        before = [signal.getsignal(number) for number in heavy_run.STOP]
        try:
            for waited, code in ((3600, 0), (0, heavy_run.OUT_OF_TIME)):
                with mock.patch("heavy_run.waited_for_starts", lambda _folder: waited), \
                        contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(heavy_run.run(["/bin/sleep", "5"], [], [], True, starts=Starts, minutes=0.01), code)
        finally:
            for number, handler in zip(heavy_run.STOP, before):
                signal.signal(number, handler)

    def test_it_says_when_a_failure_may_be_the_computers_fault(self):
        for busy, code, expected in (("0", "1", True), ("0", "0", False), ("1e9", "1", False)):
            done = subprocess.run(self.with_options("--busy", busy, command=("/bin/sh", "-c", f"exit {code}")),
                                  capture_output=True, text=True)
            self.assertEqual((done.returncode, heavy_run.OVERLOADED in done.stderr), (int(code), expected), done.stderr)
            self.assertIn("highest load", done.stderr)

    def test_stopping_it_stops_the_command_and_frees_the_slot(self):
        for number in (signal.SIGTERM, signal.SIGHUP):
            done = self.slots / f"stopped-{number}"
            code = "import signal, sys, time, pathlib\n" \
                   f"signal.signal({int(number)}, lambda *_: (pathlib.Path(sys.argv[1]).touch(), sys.exit(3)))\n" \
                   "print('ready', flush=True); time.sleep(30)"
            run = subprocess.Popen(self.command(sys.executable, "-c", code, str(done)), stdout=subprocess.PIPE, text=True)
            self.addCleanup(run.stdout.close)
            self.assertEqual(run.stdout.readline(), "ready\n")
            run.send_signal(number)
            self.assertEqual(run.wait(timeout=15), 3)
            self.assertTrue(done.exists())
            held = [heavy_run.take_slot(self.slots, 2) for _ in range(2)]
            self.assertNotIn(None, held)
            for slot in held:
                slot.close()


class Checks(unittest.TestCase):
    def test_a_check_that_hangs_fails_before_its_job_is_cancelled(self):
        """A cancelled check is no failed attempt, so a job's own limit must never be the first to run out."""
        text = (Path(__file__).resolve().parents[1] / "templates" / "ci" / "ci.yml").read_text(encoding="utf-8")
        jobs = re.split(r"\n  (?=[a-z-]+:\n    name:)", text.split("\njobs:")[1])[1:]
        self.assertEqual(len(jobs), 4)
        for job in jobs:
            whole, *steps = map(int, re.findall(r"timeout-minutes: (\d+)", job))
            self.assertEqual(len(steps), job.count("run: |"))
            self.assertLess(sum(steps), whole)


class ReviewWaiting(unittest.TestCase):
    def waiting(self, *events, **fields):
        pr = {"number": 7, "headRefOid": HEAD, "headRefName": "t-1", "baseRefName": "feature/x",
              "isDraft": False, "updatedAt": "2026-12-23T19:30:00Z"} | fields
        return review_waiting.waiting([pr], events, Branches(), NOW)

    def event(self, kind, head=HEAD, ts="2026-12-23T19:40:00Z", **fields):
        return {"event": kind, "pr": 7, "head": head, "ts": ts} | fields

    def test_unreviewed_and_fixed_versions_are_waiting(self):
        self.assertEqual(self.waiting(), [7])
        self.assertEqual(self.waiting(self.event("verdict", head=OLD)), [7])

    def test_reviewed_or_in_review_is_not_waiting(self):
        self.assertEqual(self.waiting(self.event("verdict")), [])
        self.assertEqual(self.waiting(self.event("review_started")), [])

    def test_a_review_that_died_is_waiting_again(self):
        self.assertEqual(self.waiting(self.event("review_started", ts="2026-12-23T18:30:00Z")), [7])

    def test_a_retest_or_an_accepted_version_is_waiting_again(self):
        passed, call = self.event("verdict", ticket="T-1"), {"event": "architect_call", "ticket": "T-1"}
        again, retest = self.event("review_requested"), self.event("review_requested", retest=True)
        self.assertEqual(self.waiting(passed, again), [])
        self.assertEqual(self.waiting(passed, retest), [7])
        self.assertEqual(self.waiting(passed, call, again), [7])
        self.assertEqual(self.waiting(passed, self.event("review_requested", retest=True, ts="2026-12-23T19:55:00Z")), [])
        for done in ("retested", "verdict", "review_started"):
            self.assertEqual(self.waiting(passed, retest, self.event(done)), [])

    def test_skips_drafts_fresh_work_releases_and_merge_backs(self):
        self.assertEqual(self.waiting(isDraft=True), [])
        self.assertEqual(self.waiting(updatedAt="2026-12-23T19:55:00Z"), [])
        self.assertEqual(self.waiting(headRefName="develop", baseRefName="main"), [])
        self.assertEqual(self.waiting(headRefName="main", baseRefName="develop"), [])

    def test_cancelled_work_is_not_waiting(self):
        created = {"event": "tickets_created", "design": "x", "tickets": ["T-1"], "ts": "2026-12-23T18:00:00Z"}
        cancel = {"event": "cancel_requested", "design": "x", "ts": "2026-12-23T18:30:00Z"}
        self.assertEqual(self.waiting(created), [7])
        self.assertEqual(self.waiting(created, cancel), [])
        self.assertEqual(self.waiting(created, {"event": "ticket_cancelled", "design": "x", "ticket": "T-1"}), [])
        self.assertEqual(self.waiting(created, cancel, {"event": "g2_approved", "design": "x"}), [7])
        self.assertEqual(self.waiting(created, cancel, headRefName="feature/x", baseRefName="develop"), [])
        # Taking it out of staging is reviewed like anything else, and so is the live app's quick fix.
        self.assertEqual(self.waiting(created, cancel, title="Take out `x`", headRefName="out-x", baseRefName="develop"), [7])
        self.assertEqual(self.waiting(created | {"quick_fix": True}, cancel, headRefName="hotfix/x", baseRefName="main",
                                      title="T-1: Fix"), [7])

    def test_work_that_isnt_finished_waits_for_its_checks(self):
        prs = [{"number": 7, "headRefOid": HEAD}]
        for checks, expected in (("passing", [7]), (None, [7]), ("failing", []), ("pending", [])):
            self.assertEqual(review_waiting.ready(prs, [7], [], {7: checks}), expected)
            self.assertEqual(review_waiting.ready(prs, [7], [self.event("review_requested")], {7: checks}), [7])
            self.assertEqual(review_waiting.ready(prs, [7], [self.event("review_requested", OLD)], {7: checks}), expected)

    def sweep(self, text=None, paused=False, prs=None, checks="passing"):
        """The whole check. prs is what GitHub answers; None means it can't be reached."""
        profile = parse_profile(base_profile() | {"paused": paused, "repository": "o/r"})
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch("review_waiting.crewcontrol.load_profile", return_value=profile), \
                mock.patch("review_waiting.subprocess.run", side_effect=OSError("no gh") if prs is None else None,
                           return_value=mock.Mock(stdout=json.dumps(prs))) as self.github, \
                mock.patch("snapshot.read_pull_requests", return_value=[{"number": 7, "checks": checks}]), \
                mock.patch("snapshot.time.sleep"), mock.patch("builtins.print"):
            ledger = Path(folder) / "ledger.jsonl"
            if text is not None:
                ledger.write_text(text)
            return review_waiting.main(["p.toml", str(ledger)])

    def test_wakes_the_reviewer_when_it_cannot_tell(self):
        self.assertEqual(self.sweep(), 0)
        self.assertEqual(self.sweep('{"event": "verd', prs=[]), 0)

    def test_nothing_wakes_the_reviewer_while_the_crew_is_stopped(self):
        waiting = [{"number": 7, "headRefOid": HEAD, "headRefName": "t-1", "baseRefName": "feature/x",
                    "isDraft": False, "updatedAt": "2026-01-01T00:00:00Z"}]

        def state(name):
            return json.dumps({"event": "crew_state", "state": name}) + "\n"

        self.assertEqual(self.sweep("", prs=waiting), 0)
        self.assertEqual(self.sweep("", prs=waiting, checks="failing"), 1)
        odd = json.dumps({"event": "ticket_started", "design": "x", "ticket": "T-1", "branch": ["t-1"]}) + "\n"
        self.assertEqual(self.sweep(odd, prs=waiting), 0)       # it can't tell, so somebody looks
        self.assertEqual(self.sweep(state("wrapping_up"), prs=waiting), 0)
        self.assertEqual(self.sweep(state("stopped") + state("working"), prs=waiting), 0)
        for text, paused in ((state("stopped"), False), ("", True), (state("stopped") + '{"half\n', False)):
            self.assertEqual(self.sweep(text, paused, waiting), 1)
            self.github.assert_not_called()
            self.assertEqual(self.sweep(text, paused), 1)


if __name__ == "__main__":
    unittest.main()
