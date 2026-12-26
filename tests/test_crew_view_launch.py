import contextlib
import http.client
import http.server
import io
import json
import os
import re
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from crew_view import launch, mac, phone, sample, server
from tests.test_snapshot import PROFILE

ROOT = Path(__file__).resolve().parent.parent
SOMEONE = "/Users/" + "someone/x"      # in two parts, so share_copy.py takes it for no real one
EXAMPLE = next((ROOT / "examples").glob("*.toml")).read_text()


def settings(name, paused="false"):
    text = re.sub(r"^project = .*", f'project = "{name}"', EXAMPLE, count=1, flags=re.MULTILINE)
    return re.sub(r"^paused = \w+", f"paused = {paused}", text, count=1, flags=re.MULTILINE)


class TooMany(server.snapshot.SourceError):
    pass


def free_port():
    """A port with free ones after it, far from the real page's."""
    for port in range(20000 + os.getpid() % 20000, 60000, 7):
        if not any(launch.in_use(port + n) for n in range(4)):
            return port


class Folder(unittest.TestCase):
    """A computer of its own: a home folder, a list of apps, and an Orca that never answers."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="crew view ")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.local, self.bin = self.home / "my crew" / ".local", self.home / "bin"
        self.local.mkdir(parents=True)
        self.bin.mkdir()
        for name in ("orca", "gh", "codeburn"):
            (self.bin / name).write_text("#!/bin/sh\necho 'not here' >&2\nexit 1\n")
            (self.bin / name).chmod(0o755)

    def add(self, name, row="{}"):
        project = self.home / f"{name} folder"
        facts, profile = project / ".crewcontrol" / "project.md", self.local / f"{name}.toml"
        facts.parent.mkdir(parents=True)
        facts.with_name("ledger.jsonl").touch()
        profile.write_text(settings(name))
        facts.write_text(f"# {name}\n\n- Profile: {profile}\n")
        listed = self.local / "projects.md"
        if not listed.exists():
            listed.write_text("# Projects\n\n| Project | What it is | Facts |\n|---|---|---|\n")
        with listed.open("a") as file:
            cells = " | ".join(cell.replace("|", "\\|") for cell in (name, "An app", row.format(facts)))
            file.write(f"| {cells} |\n")
        return project


class Apps(Folder):
    def test_reads_the_list_as_the_kit_writes_it(self):
        first, second = self.add("Bill splitter"), self.add("This | that", "[facts]({})")
        apps = launch.apps_in(self.local)
        self.assertEqual([(app.name, app.project, app.problem) for app in apps],
                         [("Bill splitter", first, None), ("This | that", second, None)])
        self.assertNotEqual(apps[0].key, apps[1].key)

    def test_picks_by_name_or_part_of_it(self):
        self.add("Bill"), self.add("Bill splitter"), self.add("Notes")
        apps = launch.apps_in(self.local)
        self.assertEqual([launch.choose(apps, name).name for name in ("bill", "SPLIT", "notes")], ["Bill", "Bill splitter", "Notes"])
        for name, there in (("", 3), ("l", 2), ("x", 3)):
            with self.assertRaises(launch.LaunchError) as caught:
                launch.choose(apps, name)
            self.assertEqual((caught.exception.code, len(caught.exception.facts["apps"])), (1, there))

    def test_says_what_is_wrong_with_an_app(self):
        facts = self.add("Bill") / ".crewcontrol" / "project.md"
        problem = lambda: launch.apps_in(self.local)[0].problem
        (self.local / "Bill.toml").write_text("nonsense = 1\n")
        self.assertIn("Bill.toml", problem())
        (self.local / "Bill.toml").write_bytes(b"\xff\xfe")
        self.assertIn("plain text", problem())
        facts.write_text("# Bill\n")
        self.assertIn("no line", problem())
        facts.unlink()
        self.assertIn("isn't there", problem())
        with self.assertRaises(launch.LaunchError):
            launch.choose(launch.apps_in(self.local), "")

    def test_no_list_means_no_apps(self):
        self.assertEqual(launch.apps_in(self.local), [])
        with self.assertRaises(launch.LaunchError) as caught:
            launch.choose([], "")
        self.assertIn("demo", str(caught.exception))


class Pages(Folder):
    """The real command, with real processes."""

    def setUp(self):
        super().setUp()
        self.first = free_port()
        self.addCleanup(self.run_it, "stop")

    def run_it(self, *words, code=0):
        done = subprocess.run([str(ROOT / "crew-view"), *words, "--json", "--local", str(self.local), "--port", str(self.first)],
                              capture_output=True, text=True, timeout=40,
                              env={"HOME": str(self.home), "PATH": f"{self.bin}:{Path(sys.executable).parent}:/usr/bin:/bin"})
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return json.loads(done.stdout)

    def record(self):
        path, = (self.local / "crew-view").glob("*.json")
        return path, json.loads(path.read_text())

    def test_start_again_stop(self):
        self.assertEqual(self.run_it(code=1)["apps"], [])
        project = self.add("Bill splitter")
        page = self.run_it()
        self.assertEqual((page["state"], page["url"]), ("started", f"http://127.0.0.1:{self.first}"))
        again = self.run_it("bill", "splitter")
        self.assertEqual((again["state"], again["pid"], again["url"]), ("running", page["pid"], page["url"]))
        self.assertEqual([(p["app"], p["state"]) for p in self.run_it("status")["pages"]], [("Bill splitter", "running")])
        self.assertTrue(project.is_dir())
        path, record = self.record()
        path.write_text(json.dumps(record | {"code": "old"}))
        self.assertEqual(self.run_it("status")["pages"][0]["state"], "older version")
        new = self.run_it()
        self.assertEqual((new["state"], new["url"]), ("restarted", page["url"]))
        self.assertNotEqual(new["pid"], page["pid"])
        self.assertEqual(self.run_it("stop")["stopped"], ["Bill splitter"])
        self.assertFalse(launch.in_use(self.first))
        self.assertEqual((self.run_it("stop")["stopped"], self.run_it("status")["pages"]), ([], []))

    def test_a_stopped_copy_has_let_go_of_its_port(self):
        """On Linux its command is gone a moment before its port is."""
        ours, taken = iter((True, False)), iter((True, True, False))
        with mock.patch.object(launch, "is_ours", lambda record: next(ours)), mock.patch.object(launch.os, "kill"), \
                mock.patch.object(launch, "in_use", lambda port: next(taken)):
            self.assertTrue(launch.end({"pid": 1, "port": 1, "phone": None}))
        self.assertEqual(list(taken), [])

    def test_two_apps_the_demo_and_a_taken_port(self):
        self.add("Bill"), self.add("Notes")
        with socket.create_server(("", self.first)):       # on every address, which a plain bind doesn't notice
            self.assertEqual(self.run_it(code=1)["apps"], ["Bill", "Notes"])
            urls = [self.run_it(*words)["url"] for words in (("Bill",), ("Notes",), ("demo",))]
        self.assertEqual(urls, [f"http://127.0.0.1:{self.first + n}" for n in (1, 2, 3)])
        self.assertEqual(self.run_it("stop", "bill")["stopped"], ["Bill"])
        self.assertEqual(len(self.run_it("status")["pages"]), 2)

    @unittest.skipUnless(sys.platform == "darwin", "watching from a phone needs a Mac")
    def test_the_phone_link_lasts_until_it_is_switched_off(self):
        self.add("Bill")
        plain = self.run_it()
        self.assertNotIn("phone", plain)
        page = self.run_it("phone", "bill")
        path, record = self.record()
        kept = path.with_suffix(".phone")
        settings = phone.read(kept)
        self.assertEqual((page["state"], page["url"], page["phone"]), ("restarted", plain["url"], plain["url"] + "/phone"))
        self.assertEqual(kept.stat().st_mode & 0o777, 0o600)
        command = launch.command_of(record["pid"])
        self.assertIn(record["copy"], command)
        self.assertNotIn(settings["key"], json.dumps(page) + path.read_text() + command)
        self.assertTrue(launch.in_use(settings["port"]))
        self.assertEqual(self.run_it("phone")["state"], "running")
        self.run_it("stop")
        self.assertFalse(launch.in_use(settings["port"]))
        self.assertIn("phone", self.run_it())                       # an icon on the phone still works
        self.assertEqual(phone.read(kept), settings)
        self.assertEqual(self.run_it("phone", "off")["off"], ["Bill"])
        self.assertFalse(kept.exists() or launch.in_use(settings["port"]))
        self.assertEqual([p.get("phone") for p in self.run_it("status")["pages"]], [None])
        self.assertEqual(self.run_it("phone", "off")["off"], [])

    def test_stops_only_the_app_with_exactly_that_name(self):
        self.add("Bill"), self.add("Bill splitter")
        self.run_it("Bill splitter")
        self.assertEqual(self.run_it("stop", "Bill")["stopped"], [])
        self.assertEqual(self.run_it("stop", "split")["stopped"], ["Bill splitter"])

    def test_a_number_used_again_is_left_alone(self):
        self.add("Bill")
        self.run_it()
        path, record = self.record()
        other = subprocess.Popen(["/bin/sleep", "60"])
        self.addCleanup(other.wait)
        self.addCleanup(other.kill)
        launch.end(record)
        path.write_text(json.dumps(record | {"pid": other.pid}))
        self.assertEqual(self.run_it("status")["pages"], [])
        self.assertEqual(self.run_it()["state"], "started")
        disowned = self.record()[1]["pid"]
        path.write_text(json.dumps(self.record()[1] | {"copy": "0" * 16}))      # nor one with another mark
        self.assertEqual(self.run_it("stop")["stopped"], [])
        self.assertIsNone(other.poll())
        os.kill(disowned, signal.SIGKILL)

    def test_a_page_that_cannot_start_says_why(self):
        said = self.run_it("demo", "nowhere", code=2)
        self.assertIn("no moment called nowhere", said["say"])
        self.assertEqual(self.run_it("status")["pages"], [])


class OnAPc(Folder):
    """Ubuntu inside Windows, where the browser is the one of Windows."""

    def setUp(self):
        super().setUp()
        for patch in (mock.patch.object(launch.cc, "on_a_mac", lambda: False),
                      mock.patch.dict(os.environ, {"WSL_DISTRO_NAME": "Ubuntu", "PATH": str(self.bin)})):
            patch.start()
            self.addCleanup(patch.stop)

    def program(self, name, code):
        (self.bin / name).write_text(f'#!/bin/sh\necho "$1" >> "{self.home}/{name}.said"\nexit {code}\n')
        (self.bin / name).chmod(0o755)

    def test_opens_the_browser_of_windows(self):
        said = lambda name: (self.home / f"{name}.said").read_text().split()
        self.program("explorer.exe", 1)         # its code when it worked, too
        self.assertTrue(launch.open_in_browser("http://a"))
        self.program("wslview", 1)
        self.assertTrue(launch.open_in_browser("http://b"))
        self.program("wslview", 0)
        self.assertTrue(launch.open_in_browser("http://c"))
        self.assertEqual((said("explorer.exe"), said("wslview")), (["http://a", "http://b"], ["http://b", "http://c"]))

    def test_no_browser_is_no_error(self):
        page = {"app": "the demo", "url": "http://127.0.0.1:1", "state": "started"}
        for wsl in ("Ubuntu", ""):
            with mock.patch.dict(os.environ, {"WSL_DISTRO_NAME": wsl}), mock.patch.object(launch, "start", return_value=page), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(launch.main(["demo", "--open", "--local", str(self.local)]), 0)
            self.assertIn(page["url"], out.getvalue())
            self.assertIn("in your browser yourself", out.getvalue())

    def test_the_phone_is_refused_in_one_sentence(self):
        for words in (["phone"], ["phone", "Bill"], ["phone", "demo"]):
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(launch.main([*words, "--local", str(self.local)]), 2)
            self.assertEqual(err.getvalue(), "Watching from an iPhone only works when the crew runs on a Mac.\n")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(launch.main(["phone", "off", "--local", str(self.local)]), 0)

    @unittest.skipUnless(sys.platform == "linux", "reads Linux's own list")
    def test_a_command_without_ps(self):
        self.assertIn("python", launch.command_of(os.getpid()))
        self.assertEqual(launch.command_of(2**30), "")

    @unittest.skipIf(sys.platform == "darwin", "a Mac has them")
    def test_no_dials_and_no_error(self):
        meter = mac.Meter()
        with self.assertRaises(Exception):      # run() catches it
            meter.read()
        self.assertIsNone(meter.now())


class FakeMac:
    """A Mac whose numbers the test sets."""
    busy = 50           # percent of the processor
    used, free, short = 16, 400, False

    def __init__(self):
        self.count = [0, 0]

    def ticks(self):
        self.count = [self.count[0] + self.busy, self.count[1] + 100]
        return tuple(self.count)

    def memory(self):
        return self.used * mac.GIB, 32 * mac.GIB

    def pressed(self):
        return self.short

    def disk(self):
        return (1000 - self.free) * 10**9, self.free * 10**9, 1000 * 10**9


class ThisMac(unittest.TestCase):
    def setUp(self):
        self.asked = []
        self.meter = mac.Meter(FakeMac, lambda column: self.asked.append(column) or "Xcode")
        self.at = 1_800_000_000

    def go(self, minutes, **numbers):
        for name, value in numbers.items():
            setattr(self.meter.mac, name, value)
        for _ in range(minutes * 60 // mac.EVERY):
            self.at += mac.EVERY
            self.meter.read(self.at)
        return self.meter.last

    def test_an_hour_minute_by_minute(self):
        self.meter.read(self.at)
        self.assertIsNone(self.meter.last)          # one reading can't say how busy it is
        said = self.go(5)
        self.assertEqual([said[k]["says"] for k in ("cpu", "memory", "disk")], ["50%", "16 of 32 GB", "400 GB free"])
        self.assertEqual((said["past"][-1][1:], said["warn"], self.asked), ([50, 50, 60], [], []))
        said = self.go(90, busy=20)
        self.assertEqual(len(said["past"]), mac.KEEP)
        self.assertEqual({p[1] for p in said["past"]}, {20})

    def test_a_full_memory_is_only_short_when_the_mac_says_so(self):
        self.meter.read(self.at)
        self.assertEqual(self.go(1, used=31)["warn"], [])
        said = self.go(1, short=True)
        self.assertEqual((said["warn"], said["memory"]["short"]), (["Short of memory. Xcode uses the most"], True))
        self.assertEqual(self.go(1, short=False)["warn"], [])

    def test_a_burst_isnt_flat_out(self):
        self.meter.read(self.at)
        self.assertEqual(self.go(8, busy=100)["warn"], [])
        self.assertEqual(self.go(4)["warn"], ["The processor is flat out. Xcode uses the most"])
        self.assertEqual(self.go(2, busy=10)["warn"], [])

    def test_an_almost_full_disk(self):
        self.meter.read(self.at)
        self.assertEqual(self.go(1, free=12)["warn"], ["The disk is almost full"])

    def test_sleep_leaves_a_hole(self):
        self.meter.read(self.at)
        self.go(12, busy=100)
        self.at += 20 * 60
        said = self.go(2)
        self.assertEqual(said["warn"], [])          # nobody knows what it did meanwhile
        times = [p[0] for p in said["past"]]
        self.assertGreater(max(b - a for a, b in zip(times, times[1:])), 19 * 60_000)

    def test_an_old_reading_isnt_shown(self):
        self.at = time.time() - 600
        self.meter.read(self.at)
        self.go(1)
        self.assertIsNone(self.meter.now())
        self.meter.read(time.time())
        self.meter.read(time.time())
        self.assertIsNotNone(self.meter.now())

    def test_names_apps_without_their_folder(self):
        for path, name in (("/Applications/Xcode.app/Contents/Developer/usr/bin/swift", "Xcode"), ("-bash", "bash"),
                           (SOMEONE + "/bin/tool", "tool"),
                           ("/System/x/com.apple.Virtualization.VirtualMachine", "a virtual machine")):
            self.assertEqual(mac.app_of(path), name)

    @unittest.skipUnless(sys.platform == "darwin", "reads a real Mac")
    def test_a_real_mac(self):
        real = mac.Mac()
        busy, total = real.ticks()
        self.assertTrue(0 < busy < total)
        used, memory = real.memory()
        self.assertTrue(0 < used <= memory * 1.1)
        self.assertEqual(memory, int(subprocess.check_output(["/usr/sbin/sysctl", "-n", "hw.memsize"])))
        self.assertIn(real.pressed(), (True, False))
        self.assertGreater(real.disk()[2], 0)

    def test_the_demo_has_one_too(self):
        self.assertEqual(sample.Demo("busy").state()["mac"]["warn"], [])
        self.assertTrue(sample.Demo("tight").state()["mac"]["memory"]["short"])


class Readings(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.settings = Path(self.temp.name) / "app.toml"
        self.settings.write_text(settings("Bill"))
        self.watcher = server.Watcher(PROFILE, self.temp.name, self.settings)
        self.watcher.draw = lambda: None
        self.watcher.skipped = set
        for target in (mock.patch.object(server.sources, "TooMany", TooMany, create=True), mock.patch("builtins.print")):
            target.start()
            self.addCleanup(target.stop)

    def give(self, name, answer):
        def job():
            if isinstance(answer, Exception):
                raise answer
            return answer
        self.watcher.jobs[name] = (*self.watcher.jobs[name][:2], job)
        self.watcher.read(name)
        return self.watcher.health[self.watcher.jobs[name][0]]

    def test_waits_longer_after_each_refusal(self):
        self.give("linear", ["kept"])
        now, waits = time.time(), []
        for _ in range(3):
            health = self.give("linear", TooMany("Linear got too many requests"))
            waits.append(round((self.watcher.due("linear", now) - now) / 60))
        self.assertEqual((waits, self.watcher.readings["linear"], health["ok"]), ([15, 30, 60], ["kept"], False))
        self.assertIn("next try", health["why"])
        self.watcher.seen = 0
        self.watcher.state()        # someone looking doesn't shorten it
        self.assertGreater(self.watcher.due("linear", 0), now + 59 * 60)
        self.give("linear", TooMany('Linear refused: {"code": "linear_not_connected"'))
        self.assertAlmostEqual(self.watcher.not_before["linear"], time.time() + 15 * 60, delta=5)
        self.watcher.not_before.clear()
        self.assertTrue(self.give("linear", [])["ok"])
        self.assertEqual(self.watcher.due("linear", now), now + 45)

    def test_asks_github_little_and_shares_it_between_copies(self):
        hourly = lambda: 3600 / self.watcher.every("github")
        self.assertEqual(hourly(), 30)
        folder = Path(self.temp.name) / "crew-view"
        folder.mkdir()
        for name in ("a", "b", "c", "demo"):
            (folder / f"{name}.json").write_text(json.dumps(
                {"pid": os.getpid() if name != "c" else 99999999, "port": 1, "copy": "0" * 16, "app": name}))
        self.watcher.local = Path(self.temp.name)
        self.watcher.look_around()
        self.assertEqual(hourly(), 15)
        self.watcher.seen = 0
        self.assertEqual(hourly(), 6)

    def drawn(self):
        """Let it draw, and give what each picture was made from."""
        del self.watcher.draw
        made = []
        build = mock.patch.object(server.model, "build", lambda readings, *_: (made.append(readings) or {"n": len(made)}, {}))
        build.start()
        self.addCleanup(build.stop)
        for name, answer in (("designs", []), ("linear", []), ("orca", {}), ("github", {}), ("ledger", [])):
            self.give(name, answer)
        return made

    def test_draws_only_when_something_changed_or_time_passed(self):
        made = self.drawn()
        self.assertEqual(len(made), 1)
        self.give("ledger", [])
        self.assertEqual(len(made), 1)
        self.give("ledger", [{"event": "x"}])
        self.assertEqual(len(made), 2)
        self.watcher.drawn_at -= server.REDRAW
        self.give("ledger", [{"event": "x"}])
        self.assertEqual(len(made), 3)

    def test_the_page_is_answered_while_a_picture_is_made(self):
        self.drawn()
        busy, go_on = threading.Event(), threading.Event()

        def build(*_):
            busy.set()
            go_on.wait(5)
            return {"n": "new"}, {}
        with mock.patch.object(server.model, "build", build):
            making = threading.Thread(target=self.give, args=("ledger", ["changed"]))
            making.start()
            self.assertTrue(busy.wait(5))
            asking = threading.Thread(target=self.watcher.state, daemon=True)
            asking.start()
            asking.join(2)
            self.assertFalse(asking.is_alive())
            go_on.set()
            making.join()
        self.assertEqual(self.watcher.state()["picture"], {"n": "new"})

    def test_an_old_answer_is_not_trusted(self):
        made = self.drawn()
        self.watcher.health["Orca"]["at"] -= 60_000
        self.give("ledger", ["a"])
        self.assertTrue(made[-1]["health"]["Orca"]["ok"])
        self.watcher.health["Orca"]["at"] -= 10_000
        self.give("ledger", ["b"])
        self.assertFalse(made[-1]["health"]["Orca"]["ok"])

    def test_after_a_gap_it_reads_the_facts_before_it_draws(self):
        made = self.drawn()
        for clocks in ((3600, 0), (-3600, 0), (130, 130)):      # slept, the clock put back, stood still
            count = len(made)
            self.watcher.ticks = tuple(now - gone for now, gone in zip(self.watcher.ticks, clocks))
            self.give("ledger", [])
            self.give("orca", {})
            self.assertEqual(len(made), count)
            self.give("github", {})
            self.assertEqual(len(made), count + 1)
        self.watcher.ticks = (self.watcher.ticks[0] - 3600, self.watcher.ticks[1])
        self.give("ledger", [])
        self.watcher.started -= server.PATIENCE
        self.give("ledger", [])
        self.assertEqual([made[-1]["health"][said]["ok"] for said in ("the ledger", "Orca", "GitHub")], [True, False, False])

    def test_an_answer_from_before_the_gap_does_not_count(self):
        self.drawn()

        def slept():
            self.watcher.ticks = (self.watcher.ticks[0] - 3600, self.watcher.ticks[1])
            return {"old": True}
        self.watcher.jobs["orca"] = ("Orca", 6, slept)
        epoch = self.watcher.epoch
        self.watcher.read("orca")
        self.assertNotIn("orca", self.watcher.tried)
        begin = time.monotonic()
        self.watcher.rest("orca", epoch)        # and it's asked again at once
        self.assertLess(time.monotonic() - begin, 2)

    def test_knows_whether_this_is_the_only_app(self):
        local = Path(self.temp.name)
        listed = "| Project | What | Facts |\n|---|---|---|\n| Bill | x | {}/.crewcontrol/project.md |\n"
        self.watcher.local = local
        self.watcher.look_around()
        self.assertTrue(self.watcher.alone)
        for row, alone in (("", True), ("| Notes | x | /notes/.crewcontrol/project.md |\n", False), ("", True)):
            (local / "projects.md").write_text(listed.format(local) + row)
            self.watcher.look_around()
            self.assertEqual(self.watcher.alone, alone)
        self.assertIs(self.drawn()[-1]["alone"], True)

    def test_slows_down_unseen_and_catches_up(self):
        late = lambda: [self.watcher.due(name, 0) for name in ("ledger", "orca", "github", "linear")]
        self.assertEqual(late(), [3, 6, 120, 45])
        self.watcher.seen = time.time() - 121
        self.assertEqual(late(), [60, 60, 600, 300])
        self.watcher.jobs["orca"] = ("Orca", 0, None)
        resting = threading.Thread(target=self.watcher.rest, args=("orca",), daemon=True)
        resting.start()
        resting.join(0.1)
        self.assertTrue(resting.is_alive())
        self.watcher.state()
        resting.join(2)
        self.assertFalse(resting.is_alive())

    def test_the_first_picture_does_not_wait_forever(self):
        del self.watcher.draw
        drawn = []
        with mock.patch.object(server.model, "build", lambda readings, *_: (drawn.append(readings["health"]) or {}, {})):
            self.give("ledger", [])
            self.assertEqual(drawn, [])
            self.watcher.started -= 60
            self.give("ledger", [])
        self.assertEqual((drawn[0]["the ledger"]["ok"], drawn[0]["Orca"]["ok"], "Codeburn" in drawn[0]), (True, False, False))
        self.assertNotIn("Orca", self.watcher.health)

    def test_what_a_project_does_not_have_is_not_missing(self):
        del self.watcher.skipped
        self.watcher.profile = mock.Mock(repository=None, linear=None)
        with mock.patch.object(server.shutil, "which", return_value=None):
            self.assertEqual(self.watcher.skipped(), {"github", "linear", "spend"})
            self.watcher.read("github")
        self.assertEqual(self.watcher.health, {})

    def test_notices_a_changed_profile(self):
        self.settings.write_text(settings("Bill", "true"))
        self.watcher.reload()
        self.assertTrue(self.watcher.profile.paused)
        self.settings.write_text("nonsense = 1\n")
        self.watcher.reload()
        self.assertTrue(self.watcher.profile.paused)
        self.assertFalse(self.watcher.health["the settings"]["ok"])
        self.settings.write_bytes(b"\xff\xfe nonsense")
        self.assertTrue(self.give("ledger", [])["ok"])
        self.give("ledger", [])
        self.assertIn("plain text", self.watcher.health["the settings"]["why"])
        self.settings.write_text(settings("Bill"))
        self.watcher.reload()
        self.assertNotIn("the settings", self.watcher.health)

    def test_errors_in_plain_words(self):
        error = server.snapshot.SourceError
        self.assertEqual(self.give("github", error("GitHub reported an error: please run: gh auth login"))["why"],
                         f"GitHub isn't signed in on {server.cc.here()}")
        self.assertIn("added to Orca", self.give("orca", error("Orca doesn't know the project folder " + SOMEONE))["why"])
        self.assertIn("Is it open", self.give("orca", error('Orca reported an error: {"code": "runtime_unavailable"'))["why"])
        self.assertEqual(self.give("orca", error('Orca reported an error: {"error": {"message": "No ' + SOMEONE + '"'))["why"],
                         "Orca reported an error: No ~/x")
        for address in ("https://github.com/ho" + "me/app/pull/3", "https://a.example:80/ho" + "me/app"):
            self.assertEqual(server.clean(address), address)
        self.assertEqual(server.clean("/mnt/c/Us" + "ers/someone/x"), "~/x")
        self.assertEqual(server.cleaned({"a": ["x\n" + SOMEONE]}), {"a": ["x\n~/x"]})
        self.assertEqual(self.give("orca", error('Orca reported an error: { "id": "local"'))["why"], "Orca reported an error")
        self.assertEqual(server.clean(f"{Path.home()}/a ghp_{'a' * 20}"), "~/a (hidden)")

    def test_finds_programs_without_a_terminal(self):
        with mock.patch.dict(os.environ, {"PATH": "/usr/bin"}):
            server.find_programs()
            server.find_programs()
            places = os.environ["PATH"].split(":")
        self.assertEqual((places[0], places.count("/opt/homebrew/bin")), ("/usr/bin", 1))
        self.assertIn("/Applications/Orca.app/Contents/Resources/bin", places)

    def test_opens_the_chat_that_holds_stale_work(self):
        self.watcher.picture = {"stale": [{"id": "notes/T-1", "holder": "build"}, {"id": "T-2", "holder": "you"}]}
        with mock.patch.dict(server.model.BOTS, {"build": "Builder"}), mock.patch.object(server, "open_chat", return_value=None) as chat:
            self.assertIsNone(self.watcher.open("stale", "notes/T-1"))
            self.assertTrue(self.watcher.open("stale", "T-2"))
            self.assertTrue(self.watcher.open("stale", "T-3"))
        chat.assert_called_once_with("Builder", "T-1", "notes")

    def test_a_ticket_is_not_another_with_a_longer_number(self):
        chats = [{"id": "twelve", "title": "T-12", "lastActivityAt": 2}, {"id": "one", "lastSaid": "On t-1.", "lastActivityAt": 1}]
        self.assertEqual(server.pick_chat(chats, ["T-1"]), "one")

    def test_a_click_while_orca_is_closed(self):
        closed = '{"ok": false, "error": {"code": "runtime_unavailable", "message": "Could not read metadata"}}'
        with mock.patch.object(server.subprocess, "run", return_value=mock.Mock(returncode=1, stdout=closed, stderr="")):
            for said in (server.open_chat("Builder", "T-1"), server.tell_orca("worktree", "activate")):
                self.assertEqual(said, "Orca isn't answering. Is it open?")

    def test_the_log_stays_short_and_plain(self):
        code = ("import sys; sys.path.insert(0, sys.argv[1])\n"
                "from crew_view import server\n"
                "server.log.short, server.LOG_LIMIT = True, 1000\n"
                "for n in range(200): server.log('line', n)\n"
                "try: raise RuntimeError('/Users/' + 'someone')\n"
                "except RuntimeError: server.Server.handle_error(None, None, None)\n")
        path = Path(self.temp.name) / "log"
        with path.open("wb") as out:
            subprocess.run([sys.executable, "-c", code, str(ROOT)], stdout=out, stderr=out, check=True, timeout=20)
        said = path.read_text()
        self.assertLess(len(said), 1100)
        self.assertTrue(said.startswith("line"))
        self.assertTrue(said.endswith("went wrong: RuntimeError\n"))

    def test_a_dropped_connection_is_no_error(self):
        made = server.handler(self.watcher, 1)
        for name in ("handle", "finish"):
            with mock.patch.object(http.server.BaseHTTPRequestHandler, name, side_effect=BrokenPipeError):
                getattr(made, name)(made.__new__(made))

    def test_the_page_gives_nothing_private_away(self):
        self.watcher.picture = {"title": f"See {Path.home()}/notes"}
        web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), None)
        port = web.server_address[1]
        web.RequestHandlerClass = server.handler(self.watcher, port, "mark")
        threading.Thread(target=web.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(web.server_close)
        self.addCleanup(web.shutdown)
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        connection.request("GET", "/state")
        answer = connection.getresponse()
        self.assertEqual(json.loads(answer.read())["picture"], {"title": "See ~/notes"})
        connection.close()
        self.assertTrue(launch.answers({"port": port, "copy": "mark"}))
        self.assertFalse(launch.answers({"port": port, "copy": "other"}))

    def test_a_phone_needs_the_key_and_can_only_look(self):
        self.watcher.picture = {"live": [{"id": "T-1"}]}
        settings = {"key": "k" * 22, "port": 1}
        web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), server.phone_handler(self.watcher, settings))
        threading.Thread(target=web.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(web.server_close)
        self.addCleanup(web.shutdown)

        def ask(method, path):
            connection = http.client.HTTPConnection("127.0.0.1", web.server_address[1], timeout=5)
            connection.request(method, path, '{"what": "builder", "name": "T-1"}' if method == "POST" else None,
                               {"Host": "a-mac.local", "Content-Type": "application/json"})
            answer = connection.getresponse()
            answer.read()
            connection.close()
            return answer.status

        key = settings["key"]
        for path in server.FILES:
            self.assertEqual(ask("GET", f"/{key}{path}"), 200)
        self.assertEqual(ask("GET", f"/{key}/state"), 200)
        for path in ("/", "/state", f"/{key}", f"/{key}x/state", f"/{key[1:]}/state", f"/{key}/phone", f"/{key}/../server.py"):
            self.assertEqual(ask("GET", path), 404, path)
        with mock.patch.object(self.watcher, "open") as opened:
            self.assertEqual(ask("POST", f"/{key}/open"), 403)
        opened.assert_not_called()

    def test_the_code_page_has_a_way_for_home_and_one_for_tailscale(self):
        answers = {"--get": "A-Mac", "ip": "100.64.0.7", "-l": "UE5H"}
        with mock.patch.object(phone, "said", lambda *command, **_: answers[command[1]]):
            page = phone.page({"key": "k" * 22, "port": 9}).decode()
        for link in ("http://A-Mac.local:9/", "http://100.64.0.7:9/"):
            self.assertIn(f'<a href="{link}{"k" * 22}/">', page)
        with mock.patch.object(phone, "said", lambda *command, **_: "A-Mac" if "--get" in command else ""):
            page = phone.page({"key": "k" * 22, "port": 9}).decode()
        self.assertNotIn("Tailscale", page)
        self.assertNotIn("<img", page)

    def test_the_page_works_below_the_key(self):
        """An address that starts with a slash would lose the phone's key."""
        for path in (ROOT / "crew_view" / "page").rglob("*.*"):
            self.assertNotRegex(path.read_text(), r"""(?:src=|href=|fetch\()["']/""", path.name)

    def test_help_needs_nothing(self):
        with contextlib.redirect_stdout(io.StringIO()) as out, self.assertRaises(SystemExit):
            launch.main(["--help"])
        self.assertIn("./crew-view stop", out.getvalue())


if __name__ == "__main__":
    unittest.main()
