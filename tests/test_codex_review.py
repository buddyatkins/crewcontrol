"""The D-102 exception is per round. All readings, commits and workers here are invented."""
import json
import unittest
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

from tests import test_crew_view
from tests.test_codex_workers import CREATED, NO, YES, KEY, START
from tests.test_snapshot import A, B, D, NOW, base_profile, cc, event, github, pr, reader, readings, verdict
import ledger
import post_verdict

OPEN = event("review_started", pr=7, head=A, ticket=KEY, round=1)
PIN = OPEN | {"provider": "codex"}


class Reviews(unittest.TestCase):
    def setUp(self):
        self.data = base_profile()
        self.data["models"].update(codex_without_xcode=True, codex_review_at_cap=True)
        self.data["spend"]["plan_usage_cap_percent"]["claude"] = 85

    def take(self, *extra, claude=85, codex=79, workers=(START,), mark=NO, **fields):
        self.profile = cc.parse_profile(self.data, xcode_lock=True)
        self.events = [CREATED, mark, *workers, *extra]
        data = readings(ledger=self.events, usage={"claude": claude, "codex": codex}, github=github(pr())) | fields
        raw, _ = reader.assemble(self.profile, data, NOW)
        self.snapshot = cc.parse_snapshot(raw)

    def start(self, role=cc.JUDGE, opening=True, feature=None):
        request = cc.StartRequest("review", role, None if feature else KEY, feature, opening)
        return cc.evaluate(self.profile, self.snapshot, request, NOW)

    def test_just_under_at_over_and_both_limits(self):
        for claude, provider in [(84.99, "claude"), (85, "codex"), (99, "codex")]:
            self.take(claude=claude)
            for role in (*cc.READERS, cc.JUDGE):
                result = self.start(role)
                self.assertTrue(result.eligible, result.reasons)
                self.assertEqual(result.details["model"].split()[0], provider)
        for codex in (80, 90, None):
            self.take(codex=codex)
            self.assertIn("Codex", self.start().reasons[0])
        self.take(claude=84, codex=80)
        self.assertTrue(self.start().eligible)

    def test_unknown_and_stale_never_start(self):
        for agent in cc.AGENTS:
            for time in (None, (NOW - timedelta(minutes=12)).isoformat()):
                self.take(usage_read_at=dict.fromkeys(cc.AGENTS, NOW.isoformat()) | {agent: time})
                self.assertFalse(self.start().eligible)
        for events in ((), (PIN,)):
            self.take(*events, claude=None)
            self.assertIn("unknown", self.start().reasons[0])

    def test_exclusions_and_opt_in(self):
        for workers in ((), (START | {"provider": "claude"},), (START, START | {"provider": "claude"}),
                        (START | {"level": None},), (START | {"codex_without_xcode": False},)):
            self.take(workers=workers)
            self.assertIn("Claude", self.start().reasons[0])
        for mark in (YES, CREATED):
            self.take(mark=mark)
            self.assertIn("Claude", self.start().reasons[0])
        self.take(PIN)
        self.assertIn("Claude", self.start(feature="dark-mode").reasons[0])
        self.take(PIN, YES, claude=15)
        self.assertFalse(self.start().eligible)
        del self.data["models"]["codex_without_xcode"]
        with self.assertRaises(cc.PolicyError):
            self.take()
        self.data["models"]["codex_without_xcode"] = True
        del self.data["models"]["codex_review_at_cap"]
        self.take()
        self.assertIn("Claude", self.start().reasons[0])
        self.take(PIN, claude=15)
        self.assertTrue(self.start().details["fresh_worker"])

    def test_every_reader_and_judge_avoids_all_writers_even_after_a_raise(self):
        for levels in (["low"], ["medium"], ["high"], ["stuck"], ["high", "low"]):
            self.take(PIN, event("ticket_raised", ticket=KEY, level="high", by="reviewer"),
                      workers=[START | {"level": level} for level in levels])
            for role in (*cc.READERS, cc.JUDGE):
                decision = self.start(role, opening=False)
                self.assertTrue(decision.eligible, decision.reasons)
                model = decision.details["model"]
                self.assertTrue(decision.details["fresh_worker"])
                for level in levels:
                    self.assertNotIn(cc.CODEX_WORKERS[level].split()[1], model)
                self.assertTrue(model.endswith(" high"))
        self.take(PIN)
        self.assertEqual(self.start(cc.READERS[0]).details["model"], "codex gpt-6.3-astra medium")
        self.assertEqual(self.start().details["model"], "codex gpt-6.3-astra high")

    def test_round_sticks_across_retries_but_can_change_after_verdict(self):
        self.take()
        self.assertFalse(self.start(opening=False).eligible)
        for record in (event("review_started", pr=7, head=A), PIN | {"provider": "claude"}):
            self.take(record)
            self.assertIn("Claude", self.start(opening=False).reasons[0])
        old = [event("review_requested", pr=7, ticket=KEY, head=A, round=1), event("review_started", pr=7, head=A)]
        self.assertEqual(ledger.round_provider(old, 7, B, 1), "claude")
        self.take(PIN, event("review_started", pr=7, head=A), claude=10)
        self.assertEqual(self.start(opening=False).details["model"].split()[0], "codex")
        self.assertEqual(ledger.round_provider(self.events, 7, B, 1), "codex")
        second = OPEN | {"head": B, "round": 2}
        with self.assertRaises(ledger.LedgerError):
            ledger.bind_review(second, self.events, None)
        self.take(PIN, verdict("FIX", round=1), claude=10, github=github(pr(head_sha=B)))
        with patch.object(cc, "load_profile", return_value=self.profile), \
                patch.object(cc, "load_snapshot", return_value=self.snapshot), patch.object(ledger, "datetime") as date:
            date.now.return_value = NOW
            ledger.bind_review(second, self.events, SimpleNamespace(profile="app", ledger=reader.ROOT / "ledger"))
        self.assertEqual(second["provider"], "claude")
        self.take(*self.events[3:], second, github=github(pr(head_sha=B)))
        self.assertFalse(self.start(opening=False).eligible)
        view = test_crew_view.ModelCase().draw(*self.events)
        self.assertEqual(view["features"][0]["tickets"][0]["checkedBy"], "Codex + Claude")
        with self.assertRaises(ledger.LedgerError):
            ledger.bind_review(verdict(round=2), self.events, None)
        with self.assertRaises(ledger.LedgerError):
            ledger.checked(json.dumps({k: v for k, v in PIN.items() if k != "ts"}))

    def test_merge_still_needs_a_pass_current_commits_and_checks(self):
        for result, change, eligible in [("FIX", {}, False), ("PASS", {"checks": "failing"}, False),
                ("PASS", {"head_sha": B}, False), ("PASS", {"base_sha": B}, False), ("PASS", {}, True)]:
            self.take(PIN, verdict(result, provider="codex", round=1), github=github(pr(**change)))
            self.assertEqual(cc.evaluate(self.profile, self.snapshot, cc.MergeRequest(7), NOW).eligible, eligible)


class Posting(unittest.TestCase):
    args = SimpleNamespace(pr=7, head=A, base=D)
    body = f"**Head:** `{A}`  ·  **Tested with base at:** `{D}`"

    def post(self):
        return post_verdict.post(self.args, self.body, {}, "example/app")

    def reading(self, **changes):
        node = {"state": "OPEN", "headRefOid": A, "baseRef": {"target": {"oid": D}}} | changes
        return {"data": {"repository": {"pullRequest": node}}}

    @patch.object(post_verdict.subprocess, "run")
    def test_posts_with_latest_target_even_when_pr_was_last_updated_at_b(self, run):
        def github(command, **kwargs):
            if command[1:3] == ["pr", "comment"]:
                return SimpleNamespace(returncode=0, stdout="posted")
            if command[1:3] == ["pr", "view"]:
                answer = {"state": "OPEN", "headRefOid": A, "baseRefOid": B}
            else:
                self.assertEqual(command[1:3], ["api", "graphql"])
                self.assertIn("baseRef{target{oid}}", "".join(command[4].split()))
                answer = self.reading()
            return SimpleNamespace(returncode=0, stdout=json.dumps(answer))

        run.side_effect = github
        self.assertEqual(self.post(), "posted")
        self.assertEqual(run.call_count, 3)
        self.assertEqual(run.call_args_list[1].kwargs["input"], self.body)

    @patch.object(post_verdict.subprocess, "run")
    def test_refuses_changed_or_uncertain_readings_before_posting(self, run):
        run.return_value.returncode = 0
        for answer in (self.reading(state="CLOSED"), self.reading(headRefOid=B),
                       self.reading(baseRef={"target": {"oid": B}}), self.reading(baseRef=None),
                       self.reading(baseRef={"target": None}), self.reading() | {"errors": [{}]}, {}):
            with self.subTest(answer=answer):
                run.reset_mock()
                run.return_value.stdout = json.dumps(answer)
                with self.assertRaises(cc.PolicyError):
                    self.post()
                run.assert_called_once()
                self.assertEqual(run.call_args.args[0][1:3], ["api", "graphql"])

    @patch.object(post_verdict.subprocess, "run")
    def test_refuses_target_that_moves_during_post(self, run):
        moved = self.reading(baseRef={"target": {"oid": B}})
        run.side_effect = [SimpleNamespace(returncode=0, stdout=output)
                           for output in (json.dumps(self.reading()), "posted", json.dumps(moved))]
        with self.assertRaises(cc.PolicyError):
            self.post()
        self.assertEqual(run.call_count, 3)
        self.assertEqual(run.call_args_list[1].kwargs["input"], self.body)

    @patch.object(post_verdict.subprocess, "run")
    def test_refuses_mismatched_body(self, run):
        with self.assertRaises(cc.PolicyError):
            post_verdict.post(self.args, self.body.replace(A, B), {}, "example/app")
        run.assert_not_called()
