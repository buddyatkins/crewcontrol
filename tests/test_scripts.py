import json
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

import heavy_run  # noqa: E402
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

    def sweep(self, text=None, paused=False, prs=None):
        """The whole check. prs is what GitHub answers; None means it can't be reached."""
        profile = parse_profile(base_profile() | {"paused": paused, "repository": "o/r"})
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch("review_waiting.crewcontrol.load_profile", return_value=profile), \
                mock.patch("review_waiting.subprocess.run", side_effect=OSError("no gh") if prs is None else None,
                           return_value=mock.Mock(stdout=json.dumps(prs))) as self.github, \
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
        self.assertEqual(self.sweep(state("wrapping_up"), prs=waiting), 0)
        self.assertEqual(self.sweep(state("stopped") + state("working"), prs=waiting), 0)
        for text, paused in ((state("stopped"), False), ("", True), (state("stopped") + '{"half\n', False)):
            self.assertEqual(self.sweep(text, paused, waiting), 1)
            self.github.assert_not_called()
            self.assertEqual(self.sweep(text, paused), 1)


if __name__ == "__main__":
    unittest.main()
