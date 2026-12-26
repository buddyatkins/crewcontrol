"""The seat asks the ledger, takes itself from a caller that has it, and keeps a record (D-081, D-082)."""

import argparse
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

from tests import test_xcode_mark
from tests import test_xcode_seat
from tests.test_xcode_seat import PATHS, PROFILE, ROOT

import heavy_run  # noqa: E402
import door  # noqa: E402
import seat  # noqa: E402

PROFILE_TEXT = (ROOT / "examples" / "profile.toml").read_text()


class TheQueue(test_xcode_seat.Programs):
    def run_it(self, *options, command=("true",), profile=PROFILE, **more):
        return subprocess.run([sys.executable, str(ROOT / "scripts/heavy_run.py"), str(profile), "--seat-dir", str(self.folder),
                               "--slots-dir", str(self.home / "slots"), *options, "--", *command], capture_output=True, text=True,
                              timeout=60, env={**os.environ, "HOME": str(self.home)}, **more)

    def record(self):
        path = self.folder / "turns.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def test_only_the_seat_itself_is_taken_from_a_caller(self):
        (self.folder / "copy").mkdir(parents=True)
        (self.folder / "on").touch()
        build = (str(self.tools / "xcodebuild"), "build")
        with seat.take(self.folder, "a full check") as mine:
            given = ("--seat-fd", str(mine.fileno()))
            self.assertEqual(self.run_it(*given, pass_fds=[mine.fileno()]).returncode, 0)
            self.assertIsNone(seat.take(self.folder, "a second one"))       # it stays the caller's
            done = self.run_it(*given, pass_fds=[mine.fileno()], command=("/bin/bash", "-c", f"{' '.join(build)} & sleep 5; kill $!"))
            self.assertEqual(done.returncode, 0, done.stderr)               # it may build
            with open(self.home / "other", "a") as other:
                self.assertEqual(self.run_it("--seat-fd", str(other.fileno()), pass_fds=[other.fileno()]).returncode, 75)
            with open(self.folder / "seat.lock", "a") as another:            # the right file, but not the holder's
                self.assertEqual(self.run_it("--seat-fd", str(another.fileno()), pass_fds=[another.fileno()]).returncode, 75)
        with open(self.folder / "seat.lock", "a") as free:                  # nobody holds it, so nobody hands it on
            self.assertEqual(self.run_it("--seat-fd", str(free.fileno()), pass_fds=[free.fileno()]).returncode, 75)
        self.assertEqual(self.run_it("--seat-fd", "77").returncode, 75)
        self.assertEqual(self.run_it(command=("/bin/bash", "-c", f"{' '.join(build)}; true")).returncode, 75)      # without it, nobody

    def test_a_holder_that_lets_go_in_between_hands_nothing_on(self):
        """The seat is free by the time this looks a second time, so an own open file could be locked."""
        self.folder.mkdir()
        seat.take(self.folder, "somebody else").close()
        path = self.folder / "seat.lock"
        for holder in (1, 0, "x"):      # nobody that started this
            path.write_text(json.dumps({"pid": holder}))
            mine = os.open(path, os.O_RDWR | os.O_APPEND)
            args = argparse.Namespace(seat_fd=mine, seat_dir=self.folder)
            with mock.patch.object(heavy_run, "take", lambda path: None):
                self.assertIs(heavy_run.given_seat(args), False, holder)

    def test_asking_for_the_seat_and_bringing_it_is_refused(self):
        self.folder.mkdir()
        with seat.take(self.folder, "a full check") as mine:
            done = self.run_it("--xcode", "--seat-fd", str(mine.fileno()), pass_fds=[mine.fileno()])
        self.assertEqual(done.returncode, 2, done.stderr)

    def test_a_ticket_is_looked_up_before_anybody_waits(self):
        place = test_xcode_mark.Marks()
        place.setUp()
        self.addCleanup(place.doCleanups)
        place.profile.write_text(PROFILE_TEXT)
        with seat.take(self.folder, "somebody"):
            done = self.run_it("--xcode", "--ticket", "T-1", profile=place.profile)
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("goes back to the Architect", done.stderr)
        self.assertEqual(self.record(), [])
        self.assertEqual(self.run_it("--xcode", "--ticket", "T-2", profile=place.profile).returncode, 0)
        self.assertEqual([(line["what"], line["by"], line["ticket"]) for line in self.record()],
                         [("started", "queue", "T-2"), ("over", "queue", "T-2")])
        self.assertIsInstance(self.record()[0]["seconds"], float)
        self.assertEqual(self.run_it("--xcode").returncode, 0)
        (self.folder / "marks").touch()
        self.assertIn("inside the crew's fence", self.run_it("--xcode", "--ticket", "T-2", profile=place.profile).stderr)

    def test_a_turn_with_pictures_asks_too(self):
        place = test_xcode_mark.Marks()
        place.setUp()
        self.addCleanup(place.doCleanups)
        code = ("import sys, types\nsys.path[:0] = %r\nimport turn\nturn.load = lambda path: (types.SimpleNamespace("
                "folder=__import__('pathlib').Path(%r)), {})\nturn.subprocess.Popen = None\nsys.exit(turn.start('x', 'screen', *sys.argv[1:]))"
                % (PATHS, str(self.folder)))
        self.folder.mkdir()
        done = subprocess.run([sys.executable, "-c", code, str(place.profile), "T-1"], capture_output=True, text=True, timeout=30)
        self.assertEqual((done.returncode, "goes back to the Architect" in done.stdout), (2, True), done.stderr)

    def test_a_record_that_cant_be_written_stops_nothing(self):
        (self.folder / "turns.jsonl").mkdir(parents=True)
        self.assertEqual(self.run_it("--xcode").returncode, 0)

    def test_the_door_refuses_another_seat_for_the_full_check(self):
        request = {"script": "local_checks.py", "arguments": ["app", "--pr", "1"], "at": "/", "variables": {}}
        door.understood(json.dumps(request))
        with self.assertRaises(ValueError):
            door.understood(json.dumps(request | {"arguments": ["app", "--pr", "1", "--seat-dir=/tmp/x"]}))


if __name__ == "__main__":
    unittest.main()
