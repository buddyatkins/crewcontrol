"""A simulator that starts has the queue to itself (D-092). With stand-ins only: no Xcode and no simulator."""

import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PATHS = [str(ROOT / "scripts"), str(ROOT / "xcode_turn"), str(ROOT / "takeover"), str(ROOT)]
sys.path[:0] = PATHS

import build_helper  # noqa: E402
import heavy_run  # noqa: E402
import turn  # noqa: E402

PROFILE = str(ROOT / "examples" / "profile.toml")
SIM = (900, 1, "launchd_sim", "launchd_sim /x")
TEST = "xcodebuild test -scheme App -destination 'platform=iOS Simulator,name=Phone'"
QUEUE = '''import sys
sys.path[:0] = {paths!r}
import heavy_run
heavy_run.START_WAIT, heavy_run.GATE_WAIT = {start}, {gate}
sys.exit(heavy_run.main())
'''


def until(ready, seconds=20):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if ready():
            return True
        time.sleep(0.05)
    return False


class Folder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.slots = self.home / "slots"

    def put(self, name, value, on=heavy_run):
        patch = mock.patch.object(on, name, value)
        patch.start()
        self.addCleanup(patch.stop)

    def take(self, name):
        file = heavy_run.take(self.slots / name)
        self.addCleanup(file.close)
        return file


class TheRule(Folder):
    def place(self, **more):
        self.said = []
        place = heavy_run.Place(self.slots, 2, tell=self.said.append, **more)
        self.addCleanup(lambda: [one.close() for one in place.held])
        return place

    def start(self, *own):
        start = heavy_run.Start(self.slots, own)
        self.addCleanup(start.drop)
        return start

    def test_a_start_waits_for_the_others_and_nobody_new_begins(self):
        self.put("processes", lambda *_: [SIM])
        other, start = self.place()(), self.start()
        self.assertFalse(start.ready())
        waiting = self.place()
        self.assertIsNone(waiting())
        self.assertIn("a simulator is starting", self.said[0])
        self.assertEqual(waiting.held, [])          # it lets go of its slot, so the start doesn't wait for it
        self.assertIsNone(self.place(alone=True)())
        other[0].close()
        self.assertTrue(start.ready())
        self.assertFalse(start.late)
        self.assertIsNone(waiting())
        start.drop()
        self.assertTrue(waiting())

    def test_one_that_waits_to_run_alone_lets_go_for_a_start(self):
        """It has one slot and wants the other, whose run wants to start a simulator."""
        self.put("processes", lambda *_: [SIM])
        mine = heavy_run.take(self.slots / "slot-2.lock")
        self.addCleanup(mine.close)
        alone, start = self.place(alone=True), self.start(mine)
        self.assertIsNone(alone())
        self.assertEqual(len(alone.held), 1)
        self.assertFalse(start.ready())
        self.assertIsNone(alone())
        self.assertTrue(start.ready())
        self.assertFalse(start.late)

    def test_two_runs_that_both_want_a_start_never_wait_for_each_other(self):
        self.put("processes", lambda *_: [SIM])
        slots = [self.take(f"slot-{number}.lock") for number in (1, 2)]
        first, second = (self.start(slot) for slot in slots)
        self.assertFalse(first.ready())     # the second one isn't waiting yet
        self.assertFalse(second.ready())
        self.assertTrue(first.ready())
        self.assertFalse(second.ready())
        first.drop()
        self.assertFalse(second.ready())    # the first one's run still goes on
        slots[0].close()
        self.assertTrue(second.ready())
        self.assertFalse(second.late)

    def test_what_a_killed_run_wrote_into_its_slot_doesnt_count_for_the_next(self):
        self.slots.mkdir()
        (self.slots / "slot-1.lock").write_text(heavy_run.WAITS)
        self.assertTrue(self.place()())
        self.assertEqual((self.slots / "slot-1.lock").read_text(), "")

    def test_both_waits_end_and_say_so(self):
        self.put("processes", lambda *_: [SIM])
        clock = [100]
        self.put("monotonic", lambda: clock[0], heavy_run.time)
        self.take("slot-1.lock")
        start, waiting = self.start(), self.place()
        for _ in range(2):
            self.assertFalse(start.ready())
            self.assertIsNone(waiting())
            clock[0] += heavy_run.START_WAIT - 1
        self.assertTrue(start.ready())
        self.assertTrue(start.late)
        self.assertTrue(waiting())
        self.assertIn("no longer waits", self.said[-1])

    def test_only_time_at_the_gate_counts_for_its_limit(self):
        clock, waiting = [100], self.place()
        self.put("monotonic", lambda: clock[0], heavy_run.time)
        busy, gate = [self.take(f"slot-{number}.lock") for number in (1, 2)], self.take(heavy_run.GATE)
        self.assertIsNone(waiting())
        gate.close()
        for _ in range(3):          # it only waits for a slot now
            clock[0] += heavy_run.GATE_WAIT
            self.assertIsNone(waiting())
        self.take(heavy_run.GATE)
        busy[0].close()
        self.assertIsNone(waiting())

    def test_a_start_whose_run_is_killed_holds_up_nobody(self):
        code = (f"import sys, time; sys.path[:0] = {PATHS!r}; import heavy_run; from pathlib import Path\n"
                f"s = heavy_run.Start(Path({str(self.slots)!r})); s.ready(); print('has it', flush=True); time.sleep(60)")
        run = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
        self.addCleanup(run.stdout.close)
        run.stdout.readline()
        self.assertIsNone(self.place()())
        run.kill()
        run.wait()
        self.assertTrue(self.place()())

    def follow(self, looks, working=lambda _second: False):
        """The second in which it counts as settled. looks(second): (processes, {process: seconds of work})."""
        clock = [0]
        self.put("monotonic", lambda: clock[0], heavy_run.time)
        self.put("processes", lambda *_: looks(clock[0])[0])
        self.put("work_of", lambda number: looks(clock[0])[1].get(number), heavy_run.mac_processes)
        start = heavy_run.Start(self.slots)
        self.assertTrue(start.ready())
        while not start.over(working(clock[0])):
            clock[0] += 2
            self.assertLess(clock[0], 2000)
        start.drop()
        return clock[0]

    def test_it_has_settled_once_it_needs_little(self):
        other = (1, 0, "launchd", "x")
        child = (901, 900, "x", "x")

        def on(work, comes=10, goes=10 ** 6):
            return lambda now: ([other, SIM, child] if comes <= now < goes else [other], {900: 1, 901: work(now)})
        busy_for = lambda seconds: lambda now: 6 * min(now, seconds)       # noqa: E731
        going_on = lambda _second: True     # noqa: E731
        self.assertIn(self.follow(on(busy_for(50)), going_on), range(55, 60))
        self.assertIn(self.follow(on(busy_for(12)), going_on), range(30, 33))                       # not in a lull at its start
        self.assertIn(self.follow(on(busy_for(9999)), going_on), range(130, 133))                    # nor for ever
        self.assertIn(self.follow(on(busy_for(9999), goes=40), going_on), range(40, 43))            # it went off
        self.assertEqual(self.follow(lambda _now: ([other], {}), lambda now: now < 30), 30)      # none came
        self.assertEqual(self.follow(lambda _now: ([other], {}), going_on), heavy_run.START_LONGEST)
        self.assertEqual(self.follow(lambda _now: ([], {})), heavy_run.START_LONGEST)            # macOS doesn't say
        self.assertEqual(self.follow(lambda _now: ([other, SIM], {})), 0)       # it was on before


class InTheQueue(Folder):
    """The real queue, with pretend tools of Apple's on the PATH."""

    def setUp(self):
        super().setUp()
        self.tools, self.did = self.home / "tools", self.home / "did"
        self.tools.mkdir()
        for name in ("xcodebuild", "xcrun"):
            path = self.tools / name
            path.write_text(f'#!/bin/bash\necho "$$ {name} $*" >>"{self.did}"\ncase "$*" in *ends*) ;; *test*) sleep "${{LASTS:-2}}" ;; esac\n')
            path.chmod(0o755)

    def queue(self, command, *options, start=60, gate=60, **variables):
        path = self.home / f"queue-{start}-{gate}.py"
        path.write_text(QUEUE.format(paths=PATHS, start=start, gate=gate))
        run = subprocess.Popen([sys.executable, str(path), PROFILE, "--slots-dir", str(self.slots), "--seat-dir", str(self.home / "xcode"),
                                *options, "--", "/bin/bash", "-c", command], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               start_new_session=True, env={**os.environ, "HOME": str(self.home), "TMPDIR": str(self.home),
                                                            "PATH": f"{self.tools}:{os.environ['PATH']}", **variables})

        def end():
            if run.poll() is None:
                os.killpg(run.pid, signal.SIGKILL)
            run.communicate()
        self.addCleanup(end)
        return run

    def test_a_second_starts_whole_wait_counts_as_waiting(self):
        """It waits for the first one, before its own turn even comes."""
        self.put("processes", lambda *_: [(1, 0, "launchd", "x")])
        starts, asks = heavy_run.Starts(tempfile.mkdtemp(dir=self.home), self.slots, []), []
        for _ in range(2):
            run = subprocess.Popen(["sleep", "60"])
            self.addCleanup(run.wait)
            self.addCleanup(run.kill)
            asks.append((starts.folder / "asks" / str(run.pid), run))
        (first, its), (second, _) = asks
        first.touch()
        starts.step()
        self.assertTrue(first.with_suffix(".go").exists())
        second.touch()
        os.utime(second, (time.time() - 100,) * 2)
        starts.step()
        self.assertFalse(second.with_suffix(".go").exists())
        its.kill()
        its.wait()
        starts.step()
        before = heavy_run.waited_for_starts(starts.folder / "asks")
        starts.step()
        self.assertTrue(second.with_suffix(".go").exists())
        after = heavy_run.waited_for_starts(starts.folder / "asks")
        self.assertGreaterEqual(before, 100)
        self.assertAlmostEqual(before, after, delta=5)

    def test_apples_program_gets_the_commands_own_variables(self):
        (self.tools / "xcodebuild").write_text(f'#!/bin/bash\n/usr/bin/env >"{self.did}"\n')
        (self.home / "bin").mkdir()
        (self.home / "bin" / "xcodebuild").symlink_to(ROOT / "xcode_turn" / "start_quietly")
        asks = self.home / "asks"
        asks.mkdir()
        given = {name: "mine" for name in ("name", "rest", "one", "clean", "looks", "word", "before", "tool", "tests", "device", "other")}
        given |= {"CREW_STARTS": str(asks), "CREW_STARTS_BY": str(os.getpid()), "CREW_STARTS_LOOKS": "1"}
        for words in (["-version"], ["test"]):
            subprocess.run([str(self.home / "bin" / "xcodebuild"), *words], env={**given, "PATH": f"{self.tools}:/bin"},
                           capture_output=True, timeout=10, check=True)
            got = dict(line.split("=", 1) for line in self.done().splitlines())
            self.assertEqual({name: got.get(name) for name in given}, given)
            self.assertFalse([name for name in got if name.startswith("_crew_")])

    def test_it_never_finds_itself(self):
        for name in ("one", "two"):
            (self.home / name).mkdir()
            (self.home / name / "xcodebuild").symlink_to(ROOT / "xcode_turn" / "start_quietly")
        path = f"{self.home / 'one'}:{self.home / 'two'}"
        done = subprocess.run(["xcodebuild", "a b"], env={"PATH": f"{path}:{self.tools}:/bin"}, timeout=10)
        self.assertEqual((done.returncode, self.done().split(" ", 1)[1]), (0, "xcodebuild a b\n"))
        done = subprocess.run(["xcodebuild"], env={"PATH": path}, timeout=10, capture_output=True)
        self.assertIn(done.returncode, (126, 127))

    def test_without_a_word_from_the_queue_it_goes_on_in_the_end(self):
        variables = {"PATH": f"{self.tools}:/bin", "CREW_STARTS": str(self.home), "CREW_STARTS_BY": str(os.getpid()),
                     "CREW_STARTS_LOOKS": "3", "LASTS": "0"}
        done = subprocess.run([str(ROOT / "xcode_turn" / "start_quietly"), "x"], env=variables, capture_output=True, timeout=10)
        self.assertEqual(done.returncode, 127)      # under its own name it's nothing of Apple's
        (self.home / "bin").mkdir()
        (self.home / "bin" / "xcodebuild").symlink_to(ROOT / "xcode_turn" / "start_quietly")
        done = subprocess.run([str(self.home / "bin" / "xcodebuild"), "test"], env=variables, capture_output=True, text=True, timeout=10)
        self.assertEqual((done.returncode, self.done().split(" ", 1)[1]), (0, "xcodebuild test\n"))
        self.assertIn("starts all the same", done.stderr)

    def done(self):
        return self.did.read_text() if self.did.exists() else ""

    def test_a_test_in_a_script_waits_for_the_others_and_they_wait_for_it(self):
        other = self.queue(f"echo other >>'{self.did}'; until [ -e '{self.home}/go' ]; do sleep 0.1; done")
        self.assertTrue(until(lambda: "other" in self.done()))
        run = self.queue(f"echo $$ started >>'{self.did}'; xcodebuild -version; {TEST}; echo over >>'{self.did}'", "--exclusive")
        self.assertTrue(until(lambda: "-version" in self.done()))       # everything else goes straight on
        self.assertTrue(until(lambda: heavy_run.taken(self.slots / heavy_run.GATE)))
        third = self.queue(f"echo third >>'{self.did}'")
        time.sleep(2)
        self.assertNotIn(" test ", self.done())
        self.assertNotIn("third", self.done())
        (self.home / "go").touch()
        for one in (other, run, third):
            self.assertEqual(one.wait(30), 0)
        lines = self.done()
        self.assertLess(lines.index(" test -scheme App"), lines.index("third"))
        self.assertEqual(lines.count("xcodebuild test"), 1)
        self.assertEqual(list(self.home.glob("crew-starts-*")), [])

    def test_after_the_limit_both_go_on_and_say_so(self):
        self.take("slot-1.lock")
        run = self.queue(TEST, "--exclusive", start=1)
        self.assertEqual(run.wait(30), 0)
        self.assertIn("starts beside it", run.stdout.read())
        self.take(heavy_run.GATE)
        run = self.queue("true", gate=2)
        self.assertEqual(run.wait(30), 0)
        self.assertIn("no longer waits", run.stdout.read())

    def test_when_the_queue_is_killed_no_simulator_starts_any_more_and_everything_is_free(self):
        busy = self.take("slot-1.lock")
        run = self.queue(TEST, "--exclusive")
        asked = lambda: [path for path in self.home.glob("crew-starts-*/asks/*")]       # noqa: E731
        self.assertTrue(until(asked))
        waiter = int(asked()[0].name)
        run.kill()
        run.wait()
        self.assertTrue(until(lambda: not heavy_run.there(waiter)))
        self.assertEqual(self.done(), "")
        busy.close()
        self.assertFalse(heavy_run.taken(self.slots / heavy_run.GATE))
        self.assertEqual(self.queue("true").wait(30), 0)

    def test_the_full_checks_own_time_stands_still_while_it_waits(self):
        busy = self.take("slot-1.lock")
        checks = str(ROOT / "takeover" / "local_checks.py")
        run = self.queue(f"exec '{sys.executable}' '{checks}' --limited 4 \"{TEST} ends\"", "--exclusive")
        self.assertTrue(until(lambda: list(self.home.glob("crew-starts-*/asks/*"))))
        time.sleep(6)
        self.assertIsNone(run.poll())
        busy.close()
        self.assertEqual(run.wait(30), 0, run.stdout)
        self.assertNotIn("over the time limit", run.stdout.read())
        run = self.queue(f"exec '{sys.executable}' '{checks}' --limited 1 'sleep 20'", "--exclusive")
        self.assertNotEqual(run.wait(15), 0)

    def test_what_asks_and_what_goes_straight_on(self):
        phone = ["-destination", "platform=iOS Simulator,name=Phone"]
        mac = ["-destination", "platform=macOS,arch=arm64"]
        for command, asks in ((["xcodebuild", "test", *phone], True), (["xcodebuild", *phone, "test-without-building"], True),
                              (["xcodebuild", "test", "-scheme", "App"], True), (["xcodebuild", "-quiet", "test", *phone], True),
                              (["xcodebuild", "test", *mac], False), (["xcodebuild", "test", *mac, *phone], True),
                              (["xcodebuild", "build", *phone], False), (["xcodebuild", "build", "-scheme", "test", *phone], False),
                              (["xcodebuild", "build-for-testing", *phone], False), (["xcodebuild", "-version"], False),
                              (["xcrun", "xcodebuild", "test", *phone], True), (["xcrun", "simctl", "boot", "X"], True),
                              (["xcrun", "simctl", "bootstatus", "X", "-b"], True), (["xcrun", "simctl", "list"], False),
                              (["xcrun", "llvm-cov", "export", "test"], False)):
            with self.subTest(command), tempfile.TemporaryDirectory() as folder:
                self.put("processes", lambda *_: [])
                starts = heavy_run.Starts(folder, self.slots, [])
                with mock.patch.dict(os.environ, {"PATH": f"{self.tools}:/usr/bin:/bin", "LASTS": "0"}):
                    run = subprocess.Popen(command, env=starts.variables())
                asked = Path(folder, "asks", str(run.pid))
                self.assertTrue(until(lambda: asked.exists() or run.poll() is not None))
                self.assertEqual(asked.exists(), asks)
                asked.with_suffix(".go").write_text("0")
                self.assertEqual(run.wait(10), 0)
                self.assertTrue(self.done().splitlines()[-1].startswith(f"{run.pid} {' '.join(command)}"))      # the same process

    def test_a_simulator_that_didnt_ask_still_holds_up_the_next(self):
        table = [(1, 0, "launchd", "x")]
        self.put("processes", lambda *_: list(table))
        starts = heavy_run.Starts(tempfile.mkdtemp(dir=self.home), self.slots, [])
        starts.step()
        self.assertFalse(heavy_run.taken(self.slots / heavy_run.GATE))
        table.append(SIM)
        with mock.patch.object(heavy_run, "say") as say:
            starts.step()
        self.assertIn("without waiting", say.call_args[0][0])
        self.assertTrue(heavy_run.taken(self.slots / heavy_run.GATE))
        table.pop()
        starts.step()       # it hasn't been seen by the start itself yet, and it's gone
        starts.step()
        self.assertFalse(heavy_run.taken(self.slots / heavy_run.GATE))


class InATurn(Folder):
    def setUp(self):
        super().setUp()
        for name, value in (("PATIENCE", 0), ("READY", 0), ("QUIET_FOR", 0)):
            self.put(name, value, turn)
        self.put("SLOTS_DIR", self.slots)
        self.put("EVERY", 0.05, turn.seat)
        self.table = [(1, 0, "launchd", "x")]
        self.put("processes", lambda *_: list(self.table))
        self.put("work_of", lambda _number: 1, heavy_run.mac_processes)
        self.one = turn.Turn(build_helper.Copy(self.home, "a", "b", "c", (), ()), {"devices": {}})
        self.one.watch, self.one.helper = mock.Mock(before=set()), mock.Mock()
        self.addCleanup(self.end)

    def end(self):
        self.one.ending.set()
        for thread in threading.enumerate():
            if thread.name == "until settled":
                thread.join(10)

    def closed(self):
        return heavy_run.taken(self.slots / heavy_run.GATE)

    def logged(self, what):
        return [one for one in map(json.loads, (self.home / "turns.jsonl").read_text().splitlines()) if one["what"] == what]

    def test_a_picture_from_nothing_holds_up_the_queue_until_its_simulator_has_settled(self):
        self.put("START_SHORTEST", 0.6)
        self.put("SETTLED_FOR", 0.2)
        self.one.make_room(preview="Phone")

        def draws():
            self.assertTrue(self.closed())
            self.table.append(SIM)
            return "drawn"
        self.assertEqual(self.one.heavy(draws)[0], "drawn")
        self.assertTrue(self.closed())      # it's answered, and the simulator isn't ready yet
        self.assertEqual(self.one.heavy(lambda: "next")[0], "next")     # the turn's own next picture doesn't wait
        self.assertTrue(until(lambda: not self.closed()))
        self.assertTrue(until(lambda: self.logged("a simulator has settled")))
        self.assertTrue(self.logged("a simulator has settled")[0]["came_on"])
        self.assertIsNone(self.one.starting)

    def test_a_request_that_fails_or_ends_frees_the_queue(self):
        self.one.make_room(preview="Phone")
        with self.assertRaises(ZeroDivisionError):
            self.one.heavy(lambda: 1 / 0)
        self.assertTrue(until(lambda: not self.closed()))
        self.take("slot-1.lock")
        threading.Timer(0.5, self.one.ending.set).start()
        with self.assertRaisesRegex(turn.Refused, "ended"):
            self.one.make_room(preview="Phone")
        self.assertFalse(self.closed())

    def test_after_the_limit_it_starts_beside_the_others_and_the_answer_says_so(self):
        self.put("START_WAIT", 0)
        for number in (1, 2):
            self.take(f"slot-{number}.lock")
        self.one.picture = lambda **_: self.one.make_room(preview="Phone") or {"picture": self.one.heavy(lambda: "x")[0]}
        said = self.one.answer({"do": "picture", "turn": self.one.number})
        self.assertEqual(said["picture"], "x")
        self.assertIn("still going on", said["beside"])
        self.assertTrue(self.logged("waited for other heavy runs")[0]["still_there"])

    def test_a_turns_age_counts_without_its_waiting_but_not_without_end(self):
        minutes, waits = 60, [1]
        self.put("waiting", lambda _folder: waits[0], turn.seat)
        self.one.started = self.one.last = 1000
        with self.one.working:          # a picture is under way
            def over(after):
                return self.one.over(1000 + after * minutes)
            self.assertEqual((over(29), over(31)), (None, "somebody waits"))
            self.one.stood = 20 * minutes
            self.assertEqual((over(49), over(51)), (None, "somebody waits"))
            self.one.stood, self.one.stands = 5 * minutes, 1000 + 20 * minutes       # and it's still waiting
            self.assertEqual((over(31), over(59), over(61)), (None, None, "somebody waits"))
            waits[0] = 0
            self.assertIsNone(over(61))         # nobody needs the seat
            waits[0] = 1
        self.one.stood, self.one.stands = 5 * minutes, None
        self.assertEqual(self.one.over(1000 + 12 * minutes), "somebody waits")      # nobody used it for 10 minutes

    def test_every_wait_for_other_heavy_work_is_left_out_of_the_age(self):
        slots = [heavy_run.take(self.slots / f"slot-{number}.lock") for number in (1, 2)]
        seen = []

        def free():
            seen.append(self.one.stands)
            for slot in slots:
                slot.close()
        for work in (lambda: self.one.make_room(preview="Phone"), lambda: self.one.heavy(lambda: "x")):
            before = self.one.stood
            threading.Timer(1, free).start()
            work()
            self.assertIsNotNone(seen[-1])
            self.assertIsNone(self.one.stands)
            self.assertGreater(self.one.stood - before, 0.9)
            self.one.settled(self.one.starting) if self.one.starting else None
            self.one.coming = None
            slots[:] = [heavy_run.take(self.slots / f"slot-{number}.lock") for number in (1, 2)]
        free()

    def test_each_try_has_a_session_of_its_own_and_ends_only_that(self):
        names, ended = [], []

        def tool(name, _seconds, **given):
            if name == "DeviceInteractionStartWorkspaceSession":
                names.append(given["sessionIdentifier"])
                return {"interactionSessionKey": f"key {len(names)}", "deviceUUID": "U"}
            if name == "DeviceInteractionEndSession":
                ended.append(given["interactionSessionKey"])
            return {}
        self.one.helper.tool, self.one.bring, self.one.interact = tool, lambda _folder: "c", lambda _what: {}
        self.one.builds = 1
        for _ in range(3):
            self.one.run_app("f", "33333333-0000-0000-0000-333333333333", [])
        self.assertEqual(len(set(names)), 3)
        self.assertTrue(all(name.startswith("Crew Try ") for name in names))
        self.assertEqual(ended, ["key 1", "key 2"])


if __name__ == "__main__":
    unittest.main()
