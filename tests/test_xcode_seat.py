"""The seat for Xcode, with stand-in programs. Nothing of Xcode is started, and only the test's own folder is looked at."""

import contextlib
import io
import json
import os
import plistlib
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PATHS = [str(ROOT / "scripts"), str(ROOT / "xcode_turn")]
sys.path[:0] = PATHS

import heavy_run  # noqa: E402
import mac_processes  # noqa: E402
import seat  # noqa: E402

PROFILE = str(ROOT / "examples/profile.toml")
DEVICE = "0F0F0F0F-1111-2222-3333-444444444444"


def until(true, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if true():
            return True
        time.sleep(0.02)
    return False


class WithSeat(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.folder = self.home / "xcode"

    def program(self, name, code, *arguments, **options):
        """Python code running in the background, in a process of its own."""
        path = self.home / name
        path.write_text(f"import sys\nsys.path[:0] = {PATHS!r}\n{code}")
        child = subprocess.Popen([sys.executable, str(path), str(self.folder), *map(str, arguments)],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **options)
        self.addCleanup(self.end, child)
        return child

    def end(self, child):
        if child.poll() is None:
            child.kill()
        child.communicate()


@unittest.skipUnless(shutil.which("cc"), "needs a compiler for the stand-in programs")
class Programs(WithSeat):
    """Stand-ins with the real names, because macOS doesn't run a copied program of its own."""

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.tools = Path(tmp.name).resolve()
        (cls.tools / "main.c").write_text(
            "#include <signal.h>\n#include <string.h>\n#include <unistd.h>\n"
            'int main(int n, char **a) { if (n > 1 && !strcmp(a[1], "stubborn")) signal(SIGTERM, SIG_IGN);'
            " sleep(60); return 0; }\n")
        subprocess.run(["cc", "-o", str(cls.tools / "xcodebuild"), str(cls.tools / "main.c")], check=True)

    def build(self, *arguments, at=None):
        at = at or self.folder
        at.mkdir(parents=True, exist_ok=True)
        child = subprocess.Popen([str(self.tools / "xcodebuild"), *arguments], cwd=at)
        self.addCleanup(self.end, child)
        return child

    def orphan(self, *arguments):
        """A stand-in that nobody is the parent of any more, as after a killed turn."""
        self.folder.mkdir(parents=True, exist_ok=True)
        done = subprocess.run(["/bin/bash", "-c", '"$@" >/dev/null 2>&1 & echo $!', "x", str(self.tools / "xcodebuild"),
                               *arguments], cwd=self.folder, capture_output=True, text=True)
        number = int(done.stdout)
        self.addCleanup(lambda: seat.living(number) and os.kill(number, signal.SIGKILL))
        return number


class Seat(WithSeat):
    def test_only_one_of_many_gets_it(self):
        """Twenty times, eight ask at the same moment."""
        code = ("import seat, time\nwhile time.time() < float(sys.argv[2]):\n    pass\n"
                "mine = seat.take(sys.argv[1], 'x')\nprint(bool(mine), flush=True)\nsys.stdin.read()")
        for _ in range(20):
            start = time.time() + 0.5
            asking = [self.program(f"ask-{number}", code, start, stdin=subprocess.PIPE) for number in range(8)]
            said = [child.stdout.readline().strip() for child in asking]
            for child in asking:
                child.communicate("")
            self.assertEqual(sorted(said), ["False"] * 7 + ["True"])

    def test_a_killed_holder_frees_it(self):
        code = "import seat\nmine = seat.take(sys.argv[1], 'x')\nprint(bool(mine), flush=True)\nsys.stdin.read()"
        for _ in range(5):
            holder = self.program("hold", code, stdin=subprocess.PIPE)
            self.assertEqual(holder.stdout.readline(), "True\n")
            self.assertIsNone(seat.take(self.folder, "me"))
            holder.kill()
            holder.wait()
            mine = seat.take(self.folder, "me")
            self.assertEqual(json.loads(seat.path_of(self.folder).read_text())["pid"], os.getpid())
            mine.close()

    def test_a_replaced_file_isnt_the_seat(self):
        mine = seat.take(self.folder, "me")
        self.assertTrue(seat.is_the_seat(mine, self.folder))
        seat.path_of(self.folder).unlink()
        self.assertFalse(seat.is_the_seat(mine, self.folder))
        mine.close()

    def test_the_line_serves_checks_then_fixes_then_screens(self):
        code = ("import seat, time\nmine = seat.wait_for(sys.argv[1], sys.argv[2], lambda: seat.take(sys.argv[1], 'x'), [], "
                "lambda what: print(what, flush=True), 0.02)\n"
                "open(sys.argv[3], 'a').write(sys.argv[2] + '\\n')\ntime.sleep(0.1)")
        order = self.home / "order"
        held = seat.take(self.folder, "me")
        waiting = []
        for kind in ("screen", "fix", "screen", "check"):
            waiting.append(self.program(f"wait-{len(waiting)}", code, kind, order))
            self.assertIn("Waiting", waiting[-1].stdout.readline())
        self.assertEqual(seat.waiting(self.folder), 4)
        dead = waiting.pop(0)       # one that was killed holds nobody up
        dead.kill()
        dead.wait()
        self.assertEqual(seat.waiting(self.folder), 3)
        held.close()
        for child in waiting:
            child.wait(20)
        self.assertEqual(order.read_text().split(), ["check", "fix", "screen"])
        self.assertEqual(seat.waiting(self.folder), 0)

    def test_only_the_listed_folders_are_the_crews(self):
        self.folder.mkdir()
        self.assertEqual(seat.crew_folders(self.folder), [self.folder])
        (self.folder / "folders").write_text('["/a/crew/app"]')
        self.assertEqual(seat.crew_folders(self.folder), [self.folder, Path("/a/crew/app")])
        with mock.patch.object(seat, "FOLDER", self.folder):
            self.assertEqual(seat.crew_folders(self.folder), [Path.home() / ".crewcontrol", Path("/a/crew/app")])

    def test_leaves_the_line_when_stopped(self):
        held = seat.take(self.folder, "me")
        stopped = []
        self.assertIsNone(seat.wait_for(self.folder, "fix", lambda: stopped.append(1), stopped, pause=0))
        self.assertEqual(seat.waiting(self.folder), 0)
        held.close()

    def test_which_commands_use_xcode(self):
        for command, expected in {
                "xcodebuild -scheme App build": True, "xcodebuild test -destination x": True, "xcodebuild": True,
                "xcodebuild -version": False, "xcodebuild -sdk /x -find make": False, "xcodebuild -list -project X": False, "simctl boot X": True,
                "simctl list devices": False, "mcpbridge": True, "mcp-server status --format json": False,
                "mcp-server open X": True, "git log -- xcodebuild": False, "swift test": False}.items():
            self.assertEqual(seat.uses_xcode((1, 1, command.split()[0], command)), expected, command)


class Clean(Programs):
    def test_sees_a_program_with_a_space_in_its_name(self):
        """Apple's service has one, and the clean-up has to find it."""
        path = self.tools / "Some Service"
        if not path.exists():
            subprocess.run(["cc", "-o", str(path), str(self.tools / "main.c")], check=True)
        child = subprocess.Popen([str(path), "one", "two  three"])
        self.addCleanup(self.end, child)
        self.assertTrue(until(lambda: (child.pid, os.getpid(), "Some Service", f"{path} one two  three") in heavy_run.processes()))

    def test_nobody_gets_in_before_the_leftovers_are_gone(self):
        left, stubborn = self.orphan("build"), self.orphan("stubborn")
        said = []
        seat.clean(self.folder, say=said.append)
        self.assertFalse(seat.living(left) or seat.living(stubborn))
        self.assertIn(str(left), said[0])

    def test_refuses_while_something_cant_be_stopped(self):
        self.orphan("build")
        with mock.patch.object(seat, "stop", lambda processes: processes), self.assertRaisesRegex(seat.NotClean, "doesn't end"):
            seat.clean(self.folder)
        with mock.patch.object(heavy_run, "processes", lambda *_: []), self.assertRaisesRegex(seat.NotClean, "doesn't say"):
            seat.clean(self.folder)

    def test_leaves_everything_elsewhere_alone(self):
        owners = self.build("build", at=self.home / "the-owners-app")
        asking = self.build("-version")
        seat.clean(self.folder)
        self.assertIsNone(owners.poll())
        self.assertIsNone(asking.poll())

    def test_shuts_down_only_the_simulators_an_earlier_turn_started(self):
        self.folder.mkdir()
        seat.note(self.folder, devices=[DEVICE])
        other = DEVICE.replace("0F", "AB")
        on, ran = {DEVICE, other}, []

        def table(*_):
            return [(1, 0, "launchd", "launchd")] + [
                (50 + n, 1, "launchd_sim", f"launchd_sim /Users/x/Library/Developer/CoreSimulator/Devices/{device}/data/x")
                for n, device in enumerate(sorted(on))] + [(os.getppid(), 1, seat.SERVICE, "x")] * service

        def xcrun(*command, **_):
            nonlocal service
            ran.append(command)
            if command[0] == "simctl":
                on.discard(command[2])
            else:
                service = 0
        service = 1
        with mock.patch.object(heavy_run, "processes", table), mock.patch.object(seat, "xcrun", xcrun), \
                mock.patch.object(seat, "FOLDER", self.folder):
            seat.note(self.folder, devices=[DEVICE], services=[[os.getppid(), mac_processes.origin(os.getppid())[0], 0, 0]])
            seat.clean(self.folder, folders=[self.folder])
        self.assertEqual(ran, [("mcp-server", "stop"), ("simctl", "shutdown", DEVICE)])
        self.assertEqual(on, {other})

    def test_apples_service_that_nothing_proves_to_be_ours_stays_on(self):
        """The owner may use it. A check goes on beside it, and a turn with pictures waits."""
        self.folder.mkdir()
        number, ran, said = os.getppid(), [], []
        mark = mac_processes.origin(number)[0]
        table = [(1, 0, "launchd", "launchd"), (number, 1, seat.SERVICE, "x")]
        with mock.patch.object(heavy_run, "processes", lambda *_: table), mock.patch.object(seat, "FOLDER", self.folder), \
                mock.patch.object(seat, "xcrun", lambda *command, **_: ran.append(command)):
            for services in ([], [[number, mark + 1, 0, 0]], [[number + 1, mark, 0, 0]]):      # another one had the number
                seat.note(self.folder, services=services)
                seat.clean(self.folder, folders=[self.folder], say=said.append)
                with self.assertRaisesRegex(seat.NotClean, "may be the owner's"):
                    seat.clean(self.folder, folders=[self.folder], needs_service=True)
            self.assertEqual(ran, [])
            self.assertEqual(["service stays on" in words for words in said], [True] * 3)
            for kept in ({"services": [[number, mark, 0, 0]]}, {"earlier": {"services": [[number, mark, 0, 0]]}}):
                seat.note(self.folder, **kept)
                with self.assertRaises(seat.NotClean):      # the stand-in doesn't really stop it
                    seat.clean(self.folder, folders=[self.folder])
        self.assertEqual(set(ran), {("mcp-server", "stop")})

    def test_a_simulator_that_came_on_again_since_is_somebody_elses(self):
        self.folder.mkdir()
        table, ran = [(1, 0, "launchd", "launchd"), (5, 1, "launchd_sim", f"launchd_sim /x/CoreSimulator/Devices/{DEVICE}/data")], []
        with mock.patch.object(heavy_run, "processes", lambda *_: table), \
                mock.patch.object(mac_processes, "began", lambda number: (200, 0)), \
                mock.patch.object(seat, "xcrun", lambda *command, **_: ran.append(command)):
            seat.note(self.folder, **{"devices": [DEVICE], "came on": {DEVICE: [100, 0]}})
            seat.clean(self.folder, folders=[self.folder])
            self.assertEqual(ran, [])
            seat.note(self.folder)
            seat.note_booted(self.folder, {DEVICE}, table)
            with self.assertRaises(seat.NotClean):
                seat.clean(self.folder, folders=[self.folder])
        self.assertIn(("simctl", "shutdown", DEVICE), ran)


@unittest.skipUnless(shutil.which("cc"), "needs a compiler for the stand-in programs")
class SmallPrograms(Programs):
    """Xcode's programs that go into the background, with real processes, because the proof comes from macOS."""

    def setUp(self):
        super().setUp()
        self.folder.mkdir()
        self.xcode, self.elsewhere = self.home / "Xcode.app", self.home / "owners"
        for folder in (self.xcode, self.elsewhere):
            folder.mkdir()
        (self.home / "small.c").write_text(     # starts another program in the background and ends, or stays when it's asked to
            "#include <stdlib.h>\n#include <string.h>\n#include <unistd.h>\nint main(int n, char **a) { "
            'if (n > 1) { if (!fork()) { char *b[] = {a[1], 0}; setsid(); execv(a[1], b); _exit(1); } if (!strcmp(a[2], "stay")) sleep(60); return 0; }'
            " sleep(60); return 0; }\n")
        for path in (self.xcode / "actool", self.xcode / "ibtoold", self.elsewhere / "ibtoold"):
            subprocess.run(["cc", "-o", str(path), str(self.home / "small.c")], check=True)
        self.addCleanup(subprocess.run, ["pkill", "-f", f"^{self.home}/"])
        self.also = []
        for patch in (mock.patch.object(seat, "XCODE", f"{self.xcode}/"), mock.patch.object(seat, "SETTLE", 0),
                      mock.patch.object(heavy_run, "processes", lambda *_, real=heavy_run.processes: [
                          row for row in real() if row[0] in (1, os.getpid()) or f"{self.home}/" in row[3]] + self.also)):
            patch.start()
            self.addCleanup(patch.stop)

    def turn(self):
        """A turn in which `actool` starts `ibtoold` and ends."""
        parent = subprocess.Popen([str(self.xcode / "actool"), str(self.xcode / "ibtoold"), "stay"])
        self.addCleanup(self.end, parent)
        watch = seat.Watch(self.folder, [parent.pid], [self.folder])
        self.assertTrue(until(lambda: len(self.running()) == 2))
        watch.look()
        parent.kill()
        parent.wait()
        self.assertTrue(until(lambda: len(self.running()) == 1))
        return self.running()[0]

    def running(self):
        return [row for row in heavy_run.processes() if (mac_processes.path_of(row[0]) or "").startswith(f"{self.xcode}/")]

    def test_one_that_the_turn_started_is_ended_and_the_others_stay(self):
        before = subprocess.Popen([str(self.xcode / "ibtoold")])        # it was there before
        owners = subprocess.Popen([str(self.elsewhere / "ibtoold")])
        for child in (before, owners):
            self.addCleanup(self.end, child)
        parent = subprocess.Popen([str(self.xcode / "actool"), str(self.xcode / "ibtoold"), "stay"])
        self.addCleanup(self.end, parent)
        self.assertTrue(until(lambda: len(self.running()) == 3))
        with mock.patch.object(heavy_run, "started_by", lambda root, table, real=heavy_run.started_by: [] if root == os.getpid() else real(root, table)):
            watch = seat.Watch(self.folder, [parent.pid], [self.folder])
            watch.look()
            parent.kill()
            parent.wait()
            left = [row for row in self.running() if row[0] != before.pid]
            self.assertEqual([row[1] for row in left], [1])       # its parent is macOS by now
            for what, one in {"Xcode is open": (8, 1, "Xcode", f"{seat.XCODE}Contents/MacOS/Xcode"),
                              "somebody else builds": (9, 1, "xcodebuild", "xcodebuild build")}.items():
                self.also[:] = [one]
                seat.clean(self.folder, [self.folder])
                self.assertTrue(seat.living(left[0][0]), what)
            self.also.clear()
        seat.note(self.folder)
        seat.clean(self.folder, [self.folder])
        self.assertTrue(seat.living(left[0][0]), "nothing proves it")

    def test_one_that_shows_up_after_the_clean_up_is_ended_by_the_next(self):
        left = self.turn()
        with mock.patch.object(seat, "started_by_the_turn", lambda *_: []):
            seat.clean(self.folder, [self.folder])      # it wasn't there yet
        self.assertIn("marks", seat.noted(self.folder)["earlier"])
        self.assertTrue(seat.living(left[0]))
        seat.clean(self.folder, [self.folder])
        self.assertFalse(seat.living(left[0]))
        seat.clean(self.folder, [self.folder])
        self.assertEqual(seat.noted(self.folder), {})

    def test_a_mark_from_before_a_restart_proves_nothing(self):
        """The marks begin anew then, so the same one can be a program of the owner's."""
        left = self.turn()
        with mock.patch.object(mac_processes, "this_start", lambda: "the next one"):
            self.assertEqual(seat.noted(self.folder), {})
            seat.clean(self.folder, [self.folder])
            self.assertTrue(seat.living(left[0]))
            seat.note_started(self.folder, [7])
            self.assertEqual(seat.noted(self.folder)["marks"], [7])
        self.assertEqual(seat.noted(self.folder), {})
        self.assertTrue(mac_processes.this_start())
        self.assertEqual(mac_processes.this_start(), mac_processes.this_start())

    def test_what_macos_holds_the_turns_service_responsible_for_is_the_turns(self):
        """Each case differs from the turn's own program in one thing only."""
        now = time.time()
        for what, change, ours in (
                ("the turn's own", {}, True), ("another one is responsible", {"responsible": 11}, False),
                ("macOS doesn't say", {"responsible": None}, False), ("it's older than the service", {"mark": 400}, False),
                ("it began long after the service ended", {"began": now + 60}, False),
                ("the service's number is somebody else's now", {"service": (600, 1)}, False),
                ("the service has ended", {"service": None}, True), ("it isn't Xcode's", {"path": "/usr/bin/x"}, False),
                ("Apple's DeviceHub, which is only asked", {"program": "DeviceHub"}, False)):
            seat.note(self.folder, services=[[10, 500, now - 5, now]])
            marks = {30: (change.get("mark", 550), 1), 10: change.get("service", (500, 1))}
            with mock.patch.object(mac_processes, "origin", marks.get), \
                    mock.patch.object(mac_processes, "began", lambda _number: (change.get("began", now - 2), 0)), \
                    mock.patch.object(mac_processes, "path_of", lambda _number: change.get("path", f"{self.xcode}/ibtoold")), \
                    mock.patch.object(mac_processes, "responsible_for", lambda _number: change.get("responsible", 10)):
                row = (30, 1, change.get("program", "ibtoold"), "x")
                self.assertEqual(seat.started_by_the_turn([row], self.folder), [row] if ours else [], what)

    def test_the_turns_service_is_written_down_and_one_from_before_isnt(self):
        table = [(1, 0, "launchd", "x")]
        with mock.patch.object(heavy_run, "processes", lambda *_: list(table)), \
                mock.patch.object(mac_processes, "origin", lambda number: (number * 10, 1)), \
                mock.patch.object(mac_processes, "began", lambda _number: (100, 0)), \
                mock.patch.object(mac_processes, "path_of", lambda number: f"{self.xcode}/{seat.SERVICE_IS}"):
            for before in (False, True):
                seat.note(self.folder)
                table[1:] = [(10, 1, seat.SERVICE, "x")] * before
                watch = seat.Watch(self.folder, [], [self.folder], knows=True)
                table[1:] = [(10, 1, seat.SERVICE, "x"), (20, 10, "SWBBuildService", "x")]
                watch.note_started()
                known = seat.noted(self.folder)
                self.assertEqual([one[:3] for one in known.get("services", [])], [] if before else [[10, 100, 100]])
                self.assertEqual(known.get("marks", []), [] if before else [100, 200])

    def test_macos_keeps_who_started_a_program_and_who_is_responsible(self):
        left = self.turn()
        mark, parent = mac_processes.origin(left[0])
        self.assertEqual(left[1], 1)
        self.assertNotEqual(parent, mac_processes.origin(1) and mac_processes.origin(1)[0])
        self.assertIn(parent, seat.noted(self.folder)["marks"])
        self.assertGreater(mark, parent)
        self.assertEqual(mac_processes.responsible_for(left[0]), mac_processes.responsible_for(os.getpid()))
        self.assertGreater(mac_processes.work_of(os.getpid()), 0)
        self.assertIsNone(mac_processes.origin(99999999))


class Hub(WithSeat):
    """Apple's DeviceHub, which the service opens by itself."""

    def closing(self, opener="ASN:0x0-0x5", before=False, app=None, stubborn=False, path=None, began=(7, 7)):
        """(what was quit, what was stopped) by the clean-up after a turn in which a DeviceHub came."""
        self.folder.mkdir(exist_ok=True)
        hub, service = (40, 1, "DeviceHub", seat.XCODE + seat.HUB), (10, 1, seat.SERVICE, "x")
        table, there, polite, stopped = [(1, 0, "launchd", "x")] + [hub] * before, {40, 10}, [], []
        paths, times = {10: seat.XCODE + seat.SERVICE_IS, 40: path or seat.XCODE + seat.HUB}, iter([began])

        def quit_politely(command, **_):
            polite.append(int(command[-1]))
            if not stubborn:
                table.remove(hub)
                there.discard(40)
            return mock.Mock(stdout="")

        def stop(numbers, *_):
            stopped.extend(numbers)
            table[:] = [row for row in table if row[0] not in numbers]
            return []
        with mock.patch.object(heavy_run, "processes", lambda *_: list(table)), mock.patch.object(seat, "living", lambda number: number in there), \
                mock.patch.object(mac_processes, "path_of", paths.get), mock.patch.object(mac_processes, "folder_of", lambda _number: "/"), \
                mock.patch.object(mac_processes, "began", lambda _number: next(times, (7, 7))), mock.patch.object(seat, "stop", stop), \
                mock.patch.object(seat, "app_of", lambda number: ("ASN:0x0-0x5", None) if number == 10 else ("ASN:0x0-0x9", opener)), \
                mock.patch.object(seat.subprocess, "run", quit_politely), mock.patch.object(seat.time, "sleep", lambda _s: None), \
                mock.patch.object(seat.time, "monotonic", iter(range(10 ** 6)).__next__):
            seat.note(self.folder)
            watch = seat.Watch(self.folder, [], [self.folder], knows=True)
            watch.open = float("inf")
            table.append(service)
            table.extend([] if before else [hub])
            for _ in range(5):
                watch.look()
            table.extend([(8, 1, app, f"{seat.XCODE}Contents/MacOS/{app}")] if app else [])
            seat.clean(self.folder, [self.folder])
        return polite, [number for number in stopped if number == 40]

    def test_one_that_the_turns_service_opened_is_asked_to_quit(self):
        self.assertEqual(self.closing(), ([40], []))
        self.assertNotIn("hubs", seat.noted(self.folder))

    def test_one_that_doesnt_quit_is_never_forced_and_is_named_as_left(self):
        with mock.patch.object(seat.os, "kill", side_effect=AssertionError("it was forced")), \
                self.assertRaisesRegex(seat.NotClean, r"doesn't end: DeviceHub \(process 40\)$"):
            self.closing(stubborn=True)
        self.assertEqual(seat.noted(self.folder)["hubs"], [[40, 7, 7]])     # the next clean-up asks again

    def test_quitting_gives_a_program_that_ignores_it_back_alive(self):
        child = subprocess.Popen(["sleep", "30"])       # no app, so macOS can't ask it to quit
        self.addCleanup(self.end, child)
        self.assertEqual(seat.quit_apps([child.pid], patience=0.3), [child.pid])
        self.assertIsNone(child.poll())

    def test_every_other_one_stays(self):
        for what, change in {"it was open before": {"before": True}, "somebody else opened it": {"opener": "ASN:0x0-0x6"},
                             "macOS doesn't say who did": {"opener": None}, "Xcode is open by now": {"app": "Xcode"},
                             "another program with its name": {"path": "/tmp/DeviceHub"}, "another process with its number": {"began": (1, 1)}}.items():
            self.assertEqual(self.closing(**change), ([], []), what)

    def test_macos_says_which_app_opened_another(self):
        said = self.home / "lsappinfo"
        said.write_text("#!/bin/bash\n"
                        '[ "$1" = find ] && echo "ASN:0x0-0x34c-\\"DeviceHub\\":" && exit\n'
                        '[ "$3" = ASN:0x0-0x34c ] && printf \'"LSDisplayName"="DeviceHub"\\n"LSParentASN"=ASN:0x0-0x34b64b3:\\n\'\n')
        said.chmod(0o700)
        with mock.patch.object(seat, "LSAPPINFO", str(said)):
            self.assertEqual(seat.app_of(40), ("ASN:0x0-0x34c", "ASN:0x0-0x34b64b3"))
        with mock.patch.object(seat, "LSAPPINFO", "/usr/bin/true"):
            self.assertEqual(seat.app_of(40), (None, None))

    def test_a_process_says_when_it_began(self):
        child = subprocess.Popen(["sleep", "30"])
        self.addCleanup(self.end, child)
        self.assertLess(abs(mac_processes.began(child.pid)[0] - time.time()), 5)
        self.end(child)
        self.assertIsNone(mac_processes.began(child.pid))


class Watching(Programs):
    def test_an_empty_list_is_no_look(self):
        self.folder.mkdir()
        with mock.patch.object(heavy_run, "processes", lambda *_: []), mock.patch.object(seat.time, "sleep", lambda _s: None), \
                self.assertRaisesRegex(seat.NotClean, "the watch can't begin"):
            seat.Watch(self.folder, [])
        watch = seat.Watch(self.folder, [])
        with mock.patch.object(heavy_run, "processes", lambda *_: []), self.assertRaises(seat.CouldNotLook):
            watch.look()

    def test_the_short_tests_own_simulator_is_deleted_with_the_kept_ones(self):
        self.folder.mkdir()
        seat.keep_own(self.folder, DEVICE)
        there, ran = [DEVICE], []

        def xcrun(*command, **_):
            ran.append(command)
            if command[1] == "delete" and stays is False:
                there.clear()
        with mock.patch.object(heavy_run, "processes", lambda *_: [(1, 0, "launchd", "x")]), mock.patch.object(seat, "xcrun", xcrun), \
                mock.patch.object(seat, "on_this_mac", lambda device: device in there), mock.patch.object(seat, "PREVIEWS", self.home / "previews"), \
                mock.patch.object(seat.Path, "home", lambda: self.home):
            for stays, left in ((True, [DEVICE]), (False, [])):
                self.assertEqual(seat.remove_kept(self.folder), left)
                self.assertEqual(seat.own(self.folder), DEVICE if stays else None)
        self.assertEqual(ran, [("simctl", "shutdown", DEVICE), ("simctl", "delete", DEVICE)] * 2)

    def test_stops_a_second_user_in_a_crew_folder_and_only_reports_others(self):
        ours, owners = self.build("build"), self.build("build", at=self.home / "the-owners-app")
        watch = seat.Watch(self.folder, [ours.pid])
        with mock.patch.object(heavy_run, "processes", lambda *_, real=heavy_run.processes: [
                row for row in real() if row[0] in (ours.pid, owners.pid) or f"{self.tools}/" in row[3]]):
            self.assertEqual([gone for _, gone in watch.look()], [False])
            second, stubborn = self.build("build"), self.build("stubborn")
            started = time.monotonic()
            found = watch.look()
            took = time.monotonic() - started
        self.assertEqual([gone for _, gone in found], [True, True], found)
        self.assertLess(took + seat.EVERY, 5)
        self.assertIsNotNone(second.poll())
        self.assertIsNotNone(stubborn.poll())
        self.assertIsNone(ours.poll())
        self.assertIsNone(owners.poll())

    def test_what_apples_service_started_for_the_turn_is_the_turns_and_nothing_else(self):
        """Each case differs from the turn's own program in one thing only, and is stopped or reported as before."""
        self.folder.mkdir()
        service, copy = seat.XCODE + seat.SERVICE_IS, self.folder / "copy"
        inside = f"xcodebuild -project {copy}/app/X.xcodeproj -json -describeAllArchivableProducts"
        launchd, own, other = (1, 0, "launchd", "x"), (10, 1, seat.SERVICE, "x"), (11, 1, seat.SERVICE, "x")
        bridge, stranger = (20, 900, "mcpbridge", "mcpbridge"), (21, 1, "mcpbridge", "mcpbridge")
        turn, new = (900, 1, "python3", "turn.py"), (30, 10, "xcodebuild", inside)
        for what, rows, change, is_the_turns in (
                ("the turn's own", [own, new], {}, True),
                ("through a program between them", [own, (29, 10, "sh", "sh"), (30, 29, "xcodebuild", inside)], {}, True),
                ("only its name", [own, (30, 1, "xcodebuild", inside)], {}, False),
                ("another program with the service's name", [own, new], {"path": "/tmp/Xcode Service"}, False),
                ("a service that an agent started", [(10, 40, seat.SERVICE, "x"), (40, 1, "zsh", "zsh"), new], {}, False),
                ("a service from before the turn", [own, new], {"before": [own]}, False),
                ("two services", [own, other, new], {}, False),
                ("another project", [own, (30, 10, "xcodebuild", "xcodebuild -project /x/Other.xcodeproj")], {}, False),
                ("no request", [own, new], {"open": 0}, False),
                ("a second agent is connected", [own, stranger, new], {}, False),
                ("a check, not a turn", [own, new], {"knows": False}, False)):
            table, stopped = [launchd, turn, bridge, *change.get("before", [])], []
            with mock.patch.object(heavy_run, "processes", lambda *_: list(table)), \
                    mock.patch.object(mac_processes, "path_of", lambda _number: change.get("path", service)), \
                    mock.patch.object(mac_processes, "folder_of", lambda _number: "/"), \
                    mock.patch.object(seat, "stop", lambda processes: stopped.extend(processes)):
                watch = seat.Watch(self.folder, [900], [self.folder], knows=change.get("knows", True))
                watch.open = change.get("open", float("inf"))
                table[3:] = rows
                found = [who for who, _ in watch.look() if "xcodebuild" in who]
                self.assertEqual((found == [], 30 in stopped), (is_the_turns, not is_the_turns and "another project" != what), what)
                if is_the_turns:        # it stays the turn's when somebody else comes later, but nothing new does
                    table += [stranger, (31, 30, "xcodebuild", "xcodebuild"), (32, 10, "xcodebuild", inside)]
                    self.assertIn("process 32", str(watch.look()))
                    self.assertEqual(stopped, [32])
                    table.remove(stranger)
                    table.append((33, 10, "xcodebuild", inside))        # what the stranger asked for may still go on
                    watch.look()
                    self.assertIn(33, stopped)

    def test_a_strangers_build_that_cant_be_stopped_never_becomes_the_turns(self):
        self.folder.mkdir()
        build = (30, 10, "xcodebuild", f"xcodebuild -project {self.folder}/copy/app/X.xcodeproj build")
        table = [(1, 0, "launchd", "x"), (900, 1, "python3", "turn.py")]
        with mock.patch.object(heavy_run, "processes", lambda *_: list(table)), mock.patch.object(seat, "AFTERWARDS", 0.3), \
                mock.patch.object(mac_processes, "path_of", lambda _number: seat.XCODE + seat.SERVICE_IS), \
                mock.patch.object(mac_processes, "folder_of", lambda _number: "/"), \
                mock.patch.object(seat, "stop", lambda processes: processes):
            watch = seat.Watch(self.folder, [900], [self.folder], knows=True)
            watch.open = float("inf")
            table += [(10, 1, seat.SERVICE, "x"), build, (21, 1, "mcpbridge", "mcpbridge")]
            self.assertIn("process 30", str(watch.look()))
            table.pop()         # its agent is gone, and so is the time in which nothing is certain
            time.sleep(0.4)
            self.assertIn(("xcodebuild (process 30) in a crew folder", False), watch.look())

    def test_a_real_program_of_the_service_is_spared_and_a_pretender_is_stopped(self):
        """With real processes: who started whom comes from macOS."""
        service = self.tools / "Pretend Service"       # not the real name: a real turn would take it for Apple's
        (self.tools / "service.c").write_text(
            "#include <unistd.h>\n#include <sys/wait.h>\nint main(int n, char **a) { if (!fork()) { execv(a[1], a + 1); _exit(1); }"
            " wait(0); return 0; }\n")
        subprocess.run(["cc", "-o", str(service), str(self.tools / "service.c")], check=True)
        copy = self.folder / "copy"
        copy.mkdir(parents=True)

        def start(*command):
            done = subprocess.run(["/bin/bash", "-c", '"$@" >/dev/null 2>&1 & echo $!', "x", *map(str, command)], cwd=copy,
                                  capture_output=True, text=True)
            self.addCleanup(lambda: seat.living(int(done.stdout)) and os.kill(int(done.stdout), signal.SIGKILL))
            return int(done.stdout)
        with mock.patch.object(seat, "XCODE", f"{self.tools}/"), mock.patch.object(seat, "SERVICE_IS", "Pretend Service"), \
                mock.patch.object(seat, "SERVICE", "Pretend Service"), \
                mock.patch.object(heavy_run, "processes", lambda *_, real=heavy_run.processes: [
                    row for row in real() if row[0] == 1 or f"{self.tools}/" in row[3]]):
            watch = seat.Watch(self.folder, [], [self.folder], knows=True)
            watch.open = float("inf")
            its = start(service, self.tools / "xcodebuild", "for-the-turn")
            pretender = start(self.tools / "xcodebuild", "for-the-turn")
            self.assertTrue(until(lambda: sum(row[2] == "xcodebuild" for row in heavy_run.processes()) == 2))
            child = next(row[0] for row in heavy_run.processes() if row[1] == its)
            self.addCleanup(lambda: seat.living(child) and os.kill(child, signal.SIGKILL))
            self.assertEqual(watch.look(), [(f"xcodebuild (process {pretender}) in a crew folder", True)])
        self.assertTrue(seat.living(child))
        self.assertFalse(seat.living(pretender))

    def test_the_previews_simulators_of_a_turn_are_shut_down_and_no_others(self):
        self.folder.mkdir()
        old, new, ran = DEVICE, DEVICE.replace("0F", "AB"), []

        def row(number, device):
            return number, 1, "launchd_sim", f"launchd_sim {seat.PREVIEWS}/{device}/data/var/run/launchd_bootstrap.plist"
        base = [(1, 0, "launchd", "/sbin/launchd"), row(5, old)]

        def xcrun(*command, **_):
            ran.append(command)
            table[:] = [one for one in table if command[-1] not in one[3]]
        apps = {"Xcode": (8, 1, "Xcode", f"{seat.XCODE}Contents/MacOS/Xcode"), "Simulator": (8, 1, "Simulator", "Simulator")}
        for app in (None, *apps):
            for opened in ("before", "after") if app else ("never",):       # it came on, or it is to be cleaned up
                table, ran[:] = list(base), []
                with mock.patch.object(heavy_run, "processes", lambda *_: list(table)), mock.patch.object(seat, "xcrun", xcrun):
                    seat.note(self.folder)
                    watch = seat.Watch(self.folder, [], knows=True)
                    table.append(row(6, new))
                    if opened == "before":
                        table.append(apps[app])
                    watch.look()
                    if opened == "after":
                        table.append(apps[app])
                    watch.note_previews()
                    seat.clean(self.folder)
                self.assertEqual(ran, [] if app else [("simctl", "--set", str(seat.PREVIEWS), "shutdown", new)], (app, opened))
                self.assertIn(row(5, old), table)
                self.assertNotIn("previews", seat.noted(self.folder))

    def test_the_previews_simulators_a_turn_made_are_kept_and_only_they_are_deleted(self):
        self.folder.mkdir()
        old, new, owners = (DEVICE.replace("0F", two) for two in ("AA", "BB", "CC"))
        table, ran, home = [(1, 0, "launchd", "/sbin/launchd")], [], self.folder / "home"
        previews = home / "Simulator Devices"

        def xcrun(*command, **_):
            ran.append(command[3:])
            if command[3] == "delete":
                shutil.rmtree(previews / command[4])
        with mock.patch.object(heavy_run, "processes", lambda *_: list(table)), mock.patch.object(seat, "xcrun", xcrun), \
                mock.patch.object(seat, "PREVIEWS", previews), mock.patch.object(seat.Path, "home", lambda: home):
            (previews / old).mkdir(parents=True)
            watch = seat.Watch(self.folder, [], knows=True)
            (previews / new).mkdir()
            watch.look()
            table.append((8, 1, "Xcode", f"{seat.XCODE}Contents/MacOS/Xcode"))
            (previews / owners).mkdir()
            watch.look()
            with self.assertRaisesRegex(seat.NotClean, "Xcode or the Simulator app is open"):
                seat.remove_kept(self.folder)
            table.pop()
            watch.look()
            self.assertEqual(seat.kept(self.folder), {new})
            for device in (old, new):
                (home / "Simulator%20Devices" / device).mkdir(parents=True)
                (home / "Library/Logs/CoreSimulator" / device).mkdir(parents=True)
            self.assertEqual(seat.remove_kept(self.folder), [])
        self.assertEqual(ran, [("shutdown", new), ("delete", new)])
        for places in (previews, home / "Simulator%20Devices", home / "Library/Logs/CoreSimulator"):
            self.assertEqual({path.name for path in places.iterdir()}, {old, owners} if places == previews else {old})
        self.assertFalse((self.folder / seat.KEPT).exists())

    def test_a_killed_turns_previews_are_shut_down_by_the_next_one(self):
        self.folder.mkdir()
        table = [(1, 0, "launchd", "/sbin/launchd"), (6, 1, "launchd_sim", f"launchd_sim {seat.PREVIEWS}/{DEVICE}/data")]
        with mock.patch.object(heavy_run, "processes", lambda *_: list(table)), \
                mock.patch.object(seat, "xcrun", lambda *command, **_: table.pop()):
            seat.note(self.folder, devices=["other"], previews=[DEVICE])
            seat.clean(self.folder)
        self.assertEqual(len(table), 1)

    def test_what_the_short_test_spares_is_never_stopped(self):
        """Not by the watch and not by the clean-up: a build in a spared folder, and a simulator that isn't the test's."""
        live = self.folder / "local-checks"
        spared, plain = self.build("build", at=live), self.build("build")
        (self.folder / "spared").write_text(json.dumps({"folders": [str(live)], "simulators": [DEVICE]}))
        self.assertTrue(until(lambda: len(seat.works_in([(spared.pid,), (plain.pid,)])) == 2))
        watch = seat.Watch(self.folder, [])
        with mock.patch.object(heavy_run, "processes", lambda *_, real=heavy_run.processes: [
                row for row in real() if row[0] in (spared.pid, plain.pid)]):
            found = watch.look()
            seat.clean(self.folder)
        self.assertEqual(sorted(gone for _, gone in found), [False, True], found)
        self.assertIsNotNone(plain.poll())
        self.assertIsNone(spared.poll())
        other, ran = DEVICE.replace("0F", "AB"), []
        table = [(5 + n, 1, "launchd_sim", f"launchd_sim /x/CoreSimulator/Devices/{device}/data") for n, device in
                 enumerate((DEVICE, other))]
        with mock.patch.object(seat, "xcrun", lambda *command, **_: ran.append(command)):
            for knows in (True, False):
                watch = seat.Watch(self.folder, [], knows=knows)
                watch.before, watch.open = set(), float("inf")
                self.assertEqual([gone for _, gone in watch.simulators(table)], [False])
                self.assertEqual(seat.noted(self.folder)["devices"], [DEVICE])
        self.assertEqual(ran, [])

    def test_a_strange_simulator_is_shut_down_unless_it_may_be_the_owners(self):
        self.folder.mkdir()
        table, ran = [(1, 0, "launchd", "launchd")], []
        path = "launchd_sim /Users/x/Library/Developer/CoreSimulator/Devices/%s/data"
        with mock.patch.object(heavy_run, "processes", lambda *_: list(table)), \
                mock.patch.object(seat, "xcrun", lambda *command, **_: ran.append(command)):
            for knows, open_until, app, gone in ((False, 0, "", None), (True, 1e12, "", None), (True, 0, "", True),
                                                 (True, 0, "Simulator", False), (False, 0, "Simulator", None),
                                                 (False, 0, "Xcode", None), (True, 1e12, "Simulator", None)):
                table[1:] = []
                said = []
                watch = seat.Watch(self.folder, [], knows=knows, say=said.append)
                watch.open = open_until
                table.append((5, 1, "launchd_sim", path % DEVICE))
                table.extend([(6, 1, app, app)] * bool(app))
                seat.note(self.folder)
                self.assertEqual([stopped for _, stopped in watch.look()], [] if gone is None else [gone])
                self.assertEqual(seat.noted(self.folder).get("devices"), None if app or not knows else [DEVICE])
                self.assertEqual(watch.look(), [])
                self.assertEqual(["stays on" in words for words in said], [True] if app and gone is None else [])
        self.assertEqual(ran, [("simctl", "shutdown", DEVICE)])

    def test_a_check_shuts_down_only_a_simulator_that_its_own_command_named_first(self):
        """Whoever starts one, its process belongs to macOS. So the command has to name it, and be older."""
        self.folder.mkdir()
        other, places, ran = DEVICE.replace("0F", "AB"), self.home / "devices", []
        for device, system in ((DEVICE, "iOS-27-3"), (other, "iOS-26-1")):
            (places / device).mkdir(parents=True)
            (places / device / "device.plist").write_bytes(plistlib.dumps(
                {"name": "iPhone 17 Pro", "runtime": f"com.apple.CoreSimulator.SimRuntime.{system}"}))
        test = "xcodebuild test -project a.xcodeproj -destination platform=iOS Simulator,%s -derivedDataPath build"
        table, times = [(1, 0, "launchd", "launchd")], {}
        with mock.patch.object(heavy_run, "processes", lambda *_: list(table)), mock.patch.object(seat, "SIMULATORS", places), \
                mock.patch.object(mac_processes, "began", lambda number: times.get(number)), \
                mock.patch.object(seat, "xcrun", lambda *command, **_: ran.append(command)):
            for what, program, command, device, ours, began, noted in (
                    ("its name and the newest system", "xcodebuild", test % "name=iPhone 17 Pro,OS=latest", DEVICE, True, 100, True),
                    ("the same, but the older one came on", "xcodebuild", test % "name=iPhone 17 Pro,OS=latest", other, True, 100, False),
                    ("the older system", "xcodebuild", test % "name=iPhone 17 Pro,OS=26.1", other, True, 100, True),
                    ("its number", "xcodebuild", test % f"id={other}", other, True, 100, True),
                    ("started by hand", "simctl", f"simctl boot {DEVICE}", DEVICE, True, 100, True),
                    ("a name that two have", "simctl", "simctl boot iPhone 17 Pro", DEVICE, True, 100, False),
                    ("another name", "xcodebuild", test % "name=iPhone 17,OS=latest", DEVICE, True, 100, False),
                    ("only a build", "xcodebuild", (test % f"id={DEVICE}").replace(" test ", " build "), DEVICE, True, 100, False),
                    ("it was on before the command", "xcodebuild", test % f"id={DEVICE}", DEVICE, True, 300, False),
                    ("somebody else's command", "xcodebuild", test % f"id={DEVICE}", DEVICE, False, 100, False)):
                with self.subTest(what):
                    table[1:], said = [], []
                    times.update({5: (200, 0), 40: (began, 0)})
                    seat.note(self.folder)
                    watch = seat.Watch(self.folder, [30], folders=[], say=said.append)
                    table += [(30, 1, "bash", "bash"), (40, 30 if ours else 1, program, command)]
                    watch.look()
                    del table[2]        # the command may be over by the time the simulator is seen
                    table.append((5, 1, "launchd_sim", f"launchd_sim /x/CoreSimulator/Devices/{device}/data"))
                    watch.look()
                    watch.last_look()
                    self.assertEqual(seat.noted(self.folder).get("devices", []), [device] * noted)
                    self.assertEqual(["nothing proves" in words for words in said], [] if noted else [True])
        self.assertEqual(ran, [])

    def test_a_check_says_when_a_simulator_came_on_a_second_time(self):
        self.folder.mkdir()
        table, said, times = [(1, 0, "launchd", "launchd")], [], {40: (100, 0), 5: (200, 0), 6: (300, 0)}
        on = "launchd_sim /x/CoreSimulator/Devices/%s/data" % DEVICE
        with mock.patch.object(heavy_run, "processes", lambda *_: list(table)), \
                mock.patch.object(mac_processes, "began", lambda number: times.get(number)):
            for again, words in ((False, 0), (True, 1)):
                table[1:] = []
                said.clear()
                seat.note(self.folder)
                watch = seat.Watch(self.folder, [30], folders=[], say=said.append)
                table += [(30, 1, "bash", "bash"), (40, 30, "simctl", f"simctl boot {DEVICE}"), (5, 1, "launchd_sim", on)]
                watch.look()
                if again:
                    table[-1] = (6, 1, "launchd_sim", on)
                watch.last_look()
                self.assertEqual(sum("came on again" in one for one in said), words, said)

    def test_no_turn_begins_when_macos_doesnt_say_what_runs(self):
        """An empty answer once, and the clean-up would pass over a service that it couldn't see."""
        self.folder.mkdir()
        answers, there = [[]], [(1, 0, "launchd", "launchd"), (os.getppid(), 1, seat.SERVICE, "x")]
        with mock.patch.object(heavy_run, "processes", lambda *_: answers.pop() if answers else there), \
                mock.patch.object(seat, "FOLDER", self.folder), self.assertRaisesRegex(seat.NotClean, "doesn't say what is running"):
            seat.clean(self.folder, folders=[self.folder])

    def test_a_check_leaves_the_previews_simulators_alone(self):
        self.folder.mkdir()
        table = [(1, 0, "launchd", "launchd")]
        with mock.patch.object(heavy_run, "processes", lambda *_: list(table)):
            watch = seat.Watch(self.folder, [], folders=[])
            table.append((6, 1, "launchd_sim", f"launchd_sim {seat.PREVIEWS}/{DEVICE}/data/x"))
            watch.look()
            watch.note_previews()
        self.assertEqual(seat.noted(self.folder), {})

    def test_the_clean_up_leaves_a_simulator_on_that_may_be_the_owners_now(self):
        """An earlier turn was killed, and since then the owner opened the Simulator app, maybe with the same device."""
        self.folder.mkdir()
        seat.note(self.folder, devices=[DEVICE])
        table, ran, said = [(1, 0, "launchd", "launchd"), (6, 1, "Simulator", "Simulator"), (
            5, 1, "launchd_sim", f"launchd_sim /Users/x/Library/Developer/CoreSimulator/Devices/{DEVICE}/data")], [], []
        with mock.patch.object(heavy_run, "processes", lambda *_: table), \
                mock.patch.object(seat, "xcrun", lambda *command, **_: ran.append(command)):
            seat.clean(self.folder, folders=[self.folder], say=said.append)
            self.assertEqual(ran, [])
            self.assertIn("stays on", said[0])
            seat.clean(self.folder, folders=[self.folder])
            self.assertEqual(seat.noted(self.folder)["devices"], [DEVICE])      # so that a later one can end it
            del table[1]
            with self.assertRaises(seat.NotClean):      # the stand-in doesn't really shut it down
                seat.clean(self.folder, folders=[self.folder])
        self.assertIn(("simctl", "shutdown", DEVICE), ran)

    def test_the_short_tests_own_simulator_is_certain_and_goes_off_whatever_is_open(self):
        self.folder.mkdir()
        seat.note(self.folder, devices=[DEVICE])
        (self.folder / "spared").write_text(json.dumps({"folders": [], "simulators": [DEVICE]}))
        row, ran = (5, 1, "launchd_sim", f"launchd_sim /Users/x/Library/Developer/CoreSimulator/Devices/{DEVICE}/data"), []
        table = [(1, 0, "launchd", "launchd"), (6, 1, "Simulator", "Simulator"), row]

        def xcrun(*command, **_):
            ran.append(command)
            table.remove(row)
        with mock.patch.object(heavy_run, "processes", lambda *_: list(table)), mock.patch.object(seat, "xcrun", xcrun):
            seat.clean(self.folder, folders=[self.folder])
        self.assertEqual(ran, [("simctl", "shutdown", DEVICE)])

    def test_a_simulator_that_went_off_leaves_the_list(self):
        """If it comes on again, it's somebody else's."""
        self.folder.mkdir()
        seat.note(self.folder, devices=[DEVICE])
        with mock.patch.object(heavy_run, "processes", lambda *_: [(1, 0, "launchd", "launchd"), (6, 1, "Simulator", "Simulator")]):
            seat.clean(self.folder, folders=[self.folder])
        self.assertFalse(seat.noted(self.folder).get("devices"))


class HeavyRunWithXcode(Programs):
    def run_it(self, *options, command=("true",), **more):
        child = subprocess.Popen(
            [sys.executable, str(ROOT / "scripts/heavy_run.py"), PROFILE, "--slots-dir", str(self.home / "slots"),
             "--seat-dir", str(self.folder), *options, "--", *command],
            stderr=subprocess.PIPE, text=True, env={**os.environ, "HOME": str(self.home)}, cwd=self.home, **more)
        self.addCleanup(self.end, child)
        return child

    def finished(self, child):
        _, said = child.communicate(timeout=30)
        return child.returncode, said

    def tool(self, *arguments):
        return str(self.tools / "xcodebuild"), *arguments

    def test_waits_for_the_seat_before_it_takes_anything_else(self):
        held = seat.take(self.folder, "me")
        run = self.run_it("--xcode")
        self.assertIn("seat for Xcode", run.stderr.readline())
        slots = [heavy_run.take_slot(self.home / "slots", 2) for _ in range(2)]
        self.assertNotIn(None, slots)
        for slot in slots:
            slot.close()
        held.close()
        self.assertEqual(self.finished(run)[0], 0)
        seat.take(self.folder, "me").close()

    def test_a_run_with_the_seat_may_build_and_cleans_up_after_itself(self):
        run = self.run_it("--xcode", command=("/bin/bash", "-c", 'cd "$1"; "$2" build >/dev/null 2>&1 & sleep 3', "x",
                                              str(self.folder), str(self.tools / "xcodebuild")))
        code, said = self.finished(run)
        self.assertEqual(code, 0, said)
        self.assertIn("cleaning up", said)
        self.assertNotIn("in a crew folder", said)

    def test_a_second_user_beside_a_run_is_stopped_within_five_seconds(self):
        run = self.run_it("--xcode", command=("sleep", "9"))
        self.assertTrue(until(lambda: seat.path_of(self.folder).exists() and seat.path_of(self.folder).read_text()))
        time.sleep(0.5)
        second, started = self.build("build"), time.monotonic()
        second.wait(20)
        self.assertLess(time.monotonic() - started, 5)
        run.terminate()
        self.assertIn("somebody else used Xcode", self.finished(run)[1])

    def test_once_switched_on_nothing_builds_without_the_seat(self):
        self.folder.mkdir()
        self.assertEqual(self.finished(self.run_it(command=("sleep", "0")))[0], 0)
        (self.folder / "on").touch()
        script = ("/bin/bash", "-c", '"$1" build', "x", str(self.tools / "xcodebuild"))
        runs = [self.run_it(command=script), self.run_it(command=(*script, heavy_run.FULL_CHECK))]
        for run in runs:
            code, said = self.finished(run)
            self.assertEqual(code, 75)      # it says nothing about the code
            self.assertIn("--xcode", said)
        self.assertEqual(self.finished(self.run_it(command=("sleep", "3")))[0], 0)

    def test_a_build_that_went_into_the_background_is_stopped_too(self):
        """Its parent is macOS then, so it isn't among the run's children any more. The command itself starts it here.
        When something between them has come and gone, only the door knows: see the test with the door."""
        self.folder.mkdir()
        (self.folder / "on").touch()
        away = '"$1" build > /dev/null 2>&1 & echo $! > "$2"; '
        leaves = "import subprocess, sys; subprocess.run(['/bin/bash', '-c', *sys.argv[1:]]); import time; time.sleep(20)"
        number = self.home / "number"
        words = ("x", str(self.tools / "xcodebuild"), str(number))
        for command in ((sys.executable, "-c", leaves, away + "sleep 3", *words),       # while the run goes on
                        ("/bin/bash", "-c", away + "sleep 0.3", *words)):               # right when it's over
            run = self.run_it(command=command)
            code, said = self.finished(run)
            self.assertEqual(code, 75, said)
            self.assertIn("--xcode", said)
            self.assertTrue(until(lambda: not seat.living(int(number.read_text()))))

    def test_one_in_the_background_that_got_the_seat_meanwhile_may_build(self):
        self.folder.mkdir()
        rows = [(5, 1, "bash", "bash"), (6, 5, "Python", "heavy_run.py"), (7, 6, "xcodebuild", "xcodebuild build"),
                (8, 5, "xcodebuild", "xcodebuild build"), (9, 1, "xcodebuild", "xcodebuild build")]
        family = mock.Mock(look=lambda: {5, 6, 7, 8})       # 9 is somebody else's
        with mock.patch.object(heavy_run, "processes", lambda *_: rows):
            self.assertEqual([row[0] for row in heavy_run.left_behind(family, self.folder)], [7, 8])
            seat.path_of(self.folder).write_text(json.dumps({"pid": 6, "what": "a run in the queue"}))
            self.assertEqual([row[0] for row in heavy_run.left_behind(family, self.folder)], [8])

    def test_the_file_names_the_run_that_holds_it(self):
        run = self.run_it("--xcode", command=("sleep", "2"))
        self.assertTrue(until(lambda: seat.path_of(self.folder).exists() and seat.path_of(self.folder).read_text()))
        self.assertEqual(json.loads(seat.path_of(self.folder).read_text())["pid"], run.pid)
        self.assertEqual(self.finished(run)[0], 0)

    def test_refuses_to_start_when_an_earlier_turn_cant_be_cleaned_up(self):
        with mock.patch.object(seat, "clean", side_effect=seat.NotClean("it doesn't end")), \
                mock.patch.object(heavy_run, "seat_module", lambda: seat), \
                mock.patch.dict(os.environ, {"HOME": str(self.home)}), \
                contextlib.redirect_stderr(io.StringIO()) as said:
            before = [signal.getsignal(number) for number in heavy_run.STOP]
            code = heavy_run.main([PROFILE, "--xcode", "--seat-dir", str(self.folder), "--slots-dir",
                                   str(self.home / "slots"), "--", "touch", str(self.home / "ran")])
            for number, handler in zip(heavy_run.STOP, before):
                signal.signal(number, handler)
        self.assertEqual(code, 75)
        self.assertIn("doesn't end", said.getvalue())
        self.assertFalse((self.home / "ran").exists())


if __name__ == "__main__":
    unittest.main()
