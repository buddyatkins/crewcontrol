import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import crew_state  # noqa: E402
import crewcontrol as cc  # noqa: E402
from tests.test_policy import base_profile  # noqa: E402


class CrewState(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.ledger = Path(folder.name) / "ledger.jsonl"
        self.ledger.write_text('{"event": "idea_started", "design": "x"}\n')

    def run_it(self, *command):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = crew_state.main([str(part) for part in command])
        return code, out.getvalue().strip()

    def get(self, paused=False):
        profile = cc.parse_profile(base_profile() | {"paused": paused})
        with mock.patch("crew_state.cc.load_profile", return_value=profile):
            return self.run_it("get", "p", self.ledger)

    def test_the_latest_state_counts_and_only_working_exits_0(self):
        self.assertEqual(self.get(), (0, "working"))
        for state, code in (("wrapping_up", 1), ("stopped", 1), ("working", 0)):
            self.assertEqual(self.run_it("set", self.ledger, state), (0, state))
            self.assertEqual(self.get(), (code, state))
        last = json.loads(self.ledger.read_text().splitlines()[-1])
        last.pop("ts")
        self.assertEqual(last, {"design": None, "event": "crew_state", "state": "working", "by": "owner"})

    def test_a_paused_project_is_stopped(self):
        self.run_it("set", self.ledger, "working")
        self.assertEqual(self.get(paused=True), (1, "stopped"))

    def test_when_it_cannot_tell_it_exits_2_and_says_no_state(self):
        for text in ('{"event": "crew_st', '{"event": "crew_state", "state": "resting"}\n'):
            self.ledger.write_text(text)
            with mock.patch("snapshot.time.sleep"):
                self.assertEqual(self.get(), (2, ""))
        self.ledger.unlink()
        self.assertEqual(self.get(), (2, ""))

    def test_the_owner_can_always_stop_the_crew(self):
        self.ledger.write_text('{"half')
        self.assertEqual(self.run_it("set", self.ledger, "stopped")[0], 0)
        self.assertIn('"stopped"', self.ledger.read_text().splitlines()[1])

    def test_an_unknown_state_is_refused(self):
        before = self.ledger.read_text()
        with self.assertRaises(SystemExit) as stopped:
            self.run_it("set", self.ledger, "paused")
        self.assertEqual(stopped.exception.code, 2)
        self.assertEqual(self.ledger.read_text(), before)


if __name__ == "__main__":
    unittest.main()
