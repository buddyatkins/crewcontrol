import contextlib
import copy
import io
import json
import subprocess
import sys
import tempfile
import tomllib
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import crewcontrol as cc  # noqa: E402
from crewcontrol import MergeRequest, PolicyError, RollbackRequest, StartRequest  # noqa: E402

NOW = datetime(2026, 12, 18, 15, 2, tzinfo=timezone.utc)
PROFILE_PATH = ROOT / "examples/profile.toml"
SNAPSHOT_PATH = ROOT / "examples/snapshot.example.json"
SHA_A = "a" * 40
SHA_B = "b" * 40
SHA_C = "c" * 40
SHA_D = "d" * 40


def base_profile():
    data = tomllib.loads(PROFILE_PATH.read_text())
    data["paused"] = False
    data["crews"]["design"] = True
    return data


def base_snapshot():
    return {
        "taken_at": "2026-12-18T15:00:00Z",
        "crew_state": "working",
        "spend_usd": "10",
        "plan_usage_percent": {"claude": 40, "codex": 10},
        "plan_usage_read_at": {"claude": "2026-12-18T14:59:00Z", "codex": "2026-12-18T14:59:00Z"},
        "builders_without_pr": 0,
        "open_prs": 0,
        "incident_open": None,
        "staging": {"sha": SHA_C, "live_checks": "pass"},
        "designs": {
            "dark-mode": {"g3_approved": False, "on_staging": False, "hotfix_approved": False},
            "tweak": {"g3_approved": False, "on_staging": False, "hotfix_approved": False},
        },
        "tickets": {"T-1": {"review_rounds": 0, "ci_attempts": 0, "architect_call_recorded": False}},
        "prs": [],
    }


def pr(number=7, base="feature/dark-mode", ticket="T-1", design="dark-mode", **fields):
    entry = dict(number=number, base=base, ticket=ticket, design=design, head_sha=SHA_A,
                 verdict="PASS", verdict_sha=SHA_A, checks="passing", head_branch="t-1-work",
                 base_sha=SHA_D, tested_base_sha=SHA_D, checks_cover="everything")
    return entry | fields


def release_pr(number=9, **fields):
    """The Release bot's pull request from develop (staging) into main (production)."""
    entry = dict(number=number, base="main", head_branch="develop", head_sha=SHA_C,
                 checks="passing", checks_cover="everything", verdict=None, verdict_sha=None, ticket=None, design=None)
    return entry | fields


def hotfix_pr(number=11, **fields):
    entry = dict(number=number, base="main", head_branch="hotfix/login", design="login",
                 ticket="T-9", head_sha=SHA_B, verdict="PASS", verdict_sha=SHA_B, checks="passing",
                 base_sha=SHA_D, tested_base_sha=SHA_D, checks_cover="everything")
    return entry | fields


class PolicyCase(unittest.TestCase):
    def setUp(self):
        self.profile = base_profile()
        self.snapshot = base_snapshot()

    def decide(self, request, now=NOW):
        profile = cc.parse_profile(self.profile)
        snapshot = cc.parse_snapshot(self.snapshot)
        return cc.evaluate(profile, snapshot, request, now)

    def start(self, crew="build", **kw):
        if crew == "build" and "role" not in kw:
            kw.setdefault("ticket", "T-1")
        return self.decide(StartRequest(crew, **kw))

    def merge(self, number=7):
        return self.decide(MergeRequest(number))

    def design(self, slug, **fields):
        self.snapshot["designs"].setdefault(slug, {}).update(fields)

    def assertAllowed(self, decision):
        self.assertTrue(decision.eligible, decision.reasons)
        self.assertEqual(decision.reasons, ())

    def assertRefused(self, decision, *fragments):
        self.assertFalse(decision.eligible)
        text = " | ".join(decision.reasons)
        for fragment in fragments:
            self.assertIn(fragment, text)


class ExampleFiles(PolicyCase):
    def test_example_profile_loads_and_keeps_owner_values(self):
        profile = cc.load_profile(PROFILE_PATH)
        self.assertTrue(profile.paused)
        self.assertEqual((profile.max_builders, profile.max_open_prs), (1, 2))
        self.assertEqual((profile.max_review_rounds, profile.max_ci_attempts, profile.max_heavy_runs),
                         (2, 3, 2))
        self.assertEqual(profile.who_merges, "crew")
        self.assertEqual((profile.branches.production, profile.branches.staging), ("main", "develop"))
        self.assertEqual((profile.releases_paused, profile.hotfix_needs_owner), (False, True))
        self.assertEqual((profile.watch_minutes, profile.live_check_minutes), (30, 15))
        self.assertEqual(profile.environments, {})
        self.assertEqual((profile.stall_minutes, profile.linear), (20, None))
        self.assertTrue(all(profile.crews[crew] for crew in ("release", "monitor")))

    def test_example_snapshot_loads(self):
        snapshot = cc.load_snapshot(SNAPSHOT_PATH)
        self.assertEqual(snapshot.open_prs, 2)
        self.assertEqual(snapshot.crew_state, "working")
        self.assertEqual(snapshot.prs[57].verdict, "PASS")
        self.assertEqual(snapshot.prs[59].head_branch, "develop")
        self.assertEqual(snapshot.plan_usage_percent["codex"], cc.Decimal("12.5"))
        self.assertEqual(snapshot.staging.live_checks, "pass")
        self.assertEqual((snapshot.incident_open, snapshot.incident_known), (None, True))
        self.assertTrue(snapshot.designs["button-color"].on_staging)


    def test_linear_section_works_once_uncommented(self):
        lines = PROFILE_PATH.read_text().splitlines()
        start = lines.index("# [linear]")
        kept = [line.removeprefix("# ") for line in lines[start:] if line.startswith("# [") or " = " in line]
        profile = cc.parse_profile(tomllib.loads("\n".join(lines[:start] + kept)))
        self.assertEqual(profile.linear, cc.Linear("APP", "00000000-0000-0000-0000-000000000000", cc.DEFAULT_LINEAR_STATES))


class StartRules(PolicyCase):
    def test_allowed_baseline_for_every_crew(self):
        for crew in cc.CREWS:
            self.assertAllowed(self.start(crew))
        self.assertAllowed(self.start("build", ticket="T-1"))

    def test_pause_beats_everything(self):
        self.profile["paused"] = True
        self.profile["crews"]["build"] = False
        self.snapshot["spend_usd"] = None
        for crew in cc.CREWS:
            decision = self.start(crew)
            self.assertEqual(decision.reasons, ("Paused by the owner",))
            self.assertFalse(decision.eligible)

    def test_each_crew_switch(self):
        for crew in cc.CREWS:
            self.setUp()
            self.profile["crews"][crew] = False
            self.assertRefused(self.start(crew), "switched off")

    def test_drain_build_off_review_on(self):
        self.profile["crews"]["build"] = False
        self.assertRefused(self.start("build"), "Building is switched off")
        self.assertAllowed(self.start("review"))

    def test_build_requires_review(self):
        self.profile["crews"]["review"] = False
        self.assertRefused(self.start("build"), "reviewing is switched off")
        self.assertRefused(self.start("build", role="builder"), "reviewing is switched off")
        self.assertAllowed(self.start("plan"))

    def test_dollars_spent_never_block(self):
        for spent in ("999999", 0, None):
            self.snapshot["spend_usd"] = spent
            self.assertAllowed(self.start())
        del self.snapshot["spend_usd"]
        self.assertAllowed(self.start("design"))

    def test_invalid_spend_reading(self):
        for value in ("NaN", "-1", "Infinity", "abc", True, -5, [1], float("nan"), -0.5):
            self.snapshot["spend_usd"] = value
            with self.assertRaises(PolicyError, msg=value):
                self.start()

    def test_plan_usage_uses_the_role_provider(self):
        self.snapshot["plan_usage_percent"]["claude"] = 80
        self.assertRefused(self.start("plan"), "Claude plan usage (80%) has reached its limit (80%)")
        self.assertAllowed(self.start("plan", role="architect_critic"))
        self.assertAllowed(self.start("review", role="reader_correctness"))
        self.snapshot["plan_usage_percent"] = {"claude": 79.9, "codex": None}
        self.assertAllowed(self.start("review"))
        self.assertRefused(self.start("review", role="reader_correctness"), "Codex plan usage is unknown")
        del self.snapshot["plan_usage_percent"]
        self.assertRefused(self.start("manage"), "Claude plan usage is unknown")

    def test_plan_usage_follows_model_override(self):
        self.profile["models"]["high"]["builder_worker"] = "codex gpt-6.2-astra xhigh"
        self.snapshot["plan_usage_percent"]["codex"] = 95
        self.snapshot["tickets"]["T-1"]["rating"] = "low"
        self.assertAllowed(self.start(ticket="T-1"))
        self.snapshot["tickets"]["T-1"]["rating"] = "high"
        decision = self.start(ticket="T-1")
        self.assertRefused(decision, "Codex plan usage")
        self.assertEqual(decision.details["model"], "codex gpt-6.2-astra xhigh")

    def test_single_number_plan_cap(self):
        self.profile["spend"]["plan_usage_cap_percent"] = 50
        self.snapshot["plan_usage_percent"]["codex"] = 50
        self.assertAllowed(self.start("plan"))
        self.assertRefused(self.start("plan", role="architect_critic"), "(50%) has reached its limit (50%)")


class Staleness(PolicyCase):
    def test_fresh_at_the_limit(self):
        self.assertAllowed(self.decide(StartRequest("review"), now=NOW + timedelta(seconds=178)))

    def test_stale_blocks_starts_and_merges(self):
        self.snapshot["prs"] = [pr()]
        later = NOW + timedelta(minutes=10)
        for request in (StartRequest("review"), StartRequest("build"), MergeRequest(7)):
            self.assertRefused(self.decide(request, now=later), "12 minutes old (limit 5 minutes)")

    def test_stale_limit_comes_from_profile(self):
        self.profile["spend"]["stale_after_seconds"] = 3600
        self.snapshot["plan_usage_read_at"]["claude"] = "2026-12-18T15:30:00Z"      # it has a limit of its own
        self.assertAllowed(self.decide(StartRequest("review"), now=NOW + timedelta(minutes=30)))

    def test_plan_usage_goes_by_its_own_age_at_the_decision(self):
        def at(minute, second):
            return cc.parse_time(f"2026-12-18T15:{minute:02}:{second:02}Z", "now")
        # Read at 14:55, so 5 minutes old and fine when the snapshot was taken at 15:00.
        self.snapshot["plan_usage_read_at"]["claude"] = "2026-12-18T14:55:00Z"
        self.profile["spend"]["stale_after_seconds"] = 3600     # so that only the figure can be too old
        self.assertAllowed(self.decide(StartRequest("review"), now=at(5, 59)))
        self.assertAllowed(self.decide(StartRequest("review"), now=at(6, 0)))
        self.assertRefused(self.decide(StartRequest("review"), now=at(6, 1)),
                           "Claude plan usage is 11 minutes old (limit 11 minutes), so it's out of date")
        # A figure that was almost too old already, in a snapshot that is fresh.
        self.profile["spend"]["stale_after_seconds"] = 300
        self.snapshot["plan_usage_read_at"]["claude"] = "2026-12-18T14:49:30Z"
        self.assertAllowed(self.decide(StartRequest("review"), now=at(0, 29)))
        self.assertRefused(self.decide(StartRequest("review"), now=at(0, 31)), "plan usage is 11 minutes old")
        # Only the plan of the role that starts counts, and a merge needs none.
        self.assertAllowed(self.decide(StartRequest("review", "reader_correctness"), now=at(0, 31)))
        self.snapshot["prs"] = [pr()]
        self.assertAllowed(self.decide(MergeRequest(7), now=at(0, 31)))

    def test_plan_usage_without_a_time_or_from_the_future_blocks(self):
        self.snapshot["plan_usage_read_at"]["claude"] = "2026-12-18T16:00:00Z"
        self.assertRefused(self.start("review"), "Claude plan usage is dated in the future")
        self.snapshot["plan_usage_read_at"]["claude"] = None
        self.assertRefused(self.start("review"), "Claude plan usage has no time on it")
        del self.snapshot["plan_usage_read_at"]
        self.assertRefused(self.start("review"), "Claude plan usage has no time on it")

    def test_missing_time_blocks(self):
        self.snapshot["taken_at"] = None
        self.assertRefused(self.start("review"), "no time on it")
        del self.snapshot["taken_at"]
        self.assertRefused(self.start("review"), "no time on it")

    def test_future_reading_blocks(self):
        self.snapshot["taken_at"] = "2026-12-18T15:10:00Z"
        self.assertRefused(self.start("review"), "dated in the future")

    def test_time_needs_a_zone(self):
        self.snapshot["taken_at"] = "2026-12-18T15:00:00"
        with self.assertRaises(PolicyError):
            self.start()

    def test_default_now_is_the_real_clock(self):
        profile = cc.parse_profile(self.profile)
        snapshot = cc.parse_snapshot(self.snapshot)
        self.assertRefused(cc.evaluate(profile, snapshot, StartRequest("review")), "old")


class Capacity(PolicyCase):
    def test_limits(self):
        self.snapshot["open_prs"] = 1
        self.assertAllowed(self.start())
        self.snapshot["open_prs"] = 2
        self.assertRefused(self.start(), "Too much work is waiting")
        self.snapshot.update(open_prs=0, builders_without_pr=1)
        self.assertRefused(self.start(), "All builder slots are in use (1 of 1)")

    def test_prs_count_builders(self):
        self.profile["limits"]["max_builders"] = 2
        self.snapshot.update(open_prs=1, builders_without_pr=1)
        self.assertRefused(self.start(), "1 waiting plus 1 being built, limit 2")

    def test_unknown_counts(self):
        self.snapshot["open_prs"] = None
        self.assertRefused(self.start(), "waiting for review or merge is unknown")
        self.snapshot["open_prs"] = 0
        del self.snapshot["builders_without_pr"]
        self.assertRefused(self.start(), "builders at work is unknown")

    def test_invalid_counts(self):
        for value in (-1, 1.5, "2", True):
            self.snapshot["open_prs"] = value
            with self.assertRaises(PolicyError, msg=value):
                self.start()

    def test_capacity_applies_only_to_build_workers(self):
        self.snapshot.update(open_prs=5, builders_without_pr=5)
        self.assertAllowed(self.start("review"))
        self.assertAllowed(self.start("build", role="builder"))
        self.assertRefused(self.start("build"))

    def test_a_build_worker_needs_its_ticket(self):
        self.assertRefused(self.start(ticket=None), "add --ticket <KEY>")
        self.assertRefused(self.start(role="builder_worker"), "add --ticket <KEY>")

    def test_fix_round_on_one_confirmed_open_pr_reuses_capacity(self):
        self.snapshot.update(open_prs=2, prs=[pr(verdict="FIX")])
        self.snapshot["tickets"]["T-1"]["review_rounds"] = 1
        self.assertRefused(self.start(ticket="T-1"), "Too much work is waiting")
        self.snapshot["prs"][0]["capacity_ticket"] = "T-1"
        self.assertAllowed(self.start(ticket="T-1"))
        self.snapshot["tickets"]["T-2"] = {"review_rounds": 0, "ci_attempts": 0}
        self.assertRefused(self.start(ticket="T-2"), "Too much work is waiting")


    def test_one_quick_fix_goes_past_the_limits(self):
        self.snapshot["tickets"]["T-9"] = {"review_rounds": 0, "ci_attempts": 0, "quick_fix": True}
        for builders, waiting in ((1, 0), (0, 3), (1, 3)):
            self.snapshot.update(builders_without_pr=builders, open_prs=waiting)
            self.assertAllowed(self.start(ticket="T-9"))
            self.assertFalse(self.start(ticket="T-1").eligible)
            self.assertFalse(self.start().eligible)
        self.snapshot["builders_without_pr"] = 2        # only one beyond the limit
        self.assertRefused(self.start(ticket="T-9"), "All builder slots are in use")
        self.snapshot.update(builders_without_pr=None, open_prs=0)
        self.assertRefused(self.start(ticket="T-9"), "builders at work is unknown")
        self.snapshot.update(builders_without_pr=0, open_prs=None)
        self.assertRefused(self.start(ticket="T-9"), "waiting for review or merge is unknown")

    def test_quick_fix_keeps_every_other_rule(self):
        self.snapshot["tickets"]["T-9"] = {"review_rounds": 0, "ci_attempts": 0, "quick_fix": True}
        self.snapshot["crew_state"] = "stopped"
        self.assertRefused(self.start(ticket="T-9"), "The crew is stopped")
        self.snapshot["crew_state"] = "working"
        self.snapshot["tickets"]["T-9"]["cancelled"] = True
        self.assertRefused(self.start(ticket="T-9"), "was cancelled")


class Rounds(PolicyCase):
    def setUp(self):
        super().setUp()
        self.ticket = self.snapshot["tickets"]["T-1"]
        self.snapshot.update(open_prs=1, prs=[pr(verdict="FIX")])

    def test_review_rounds_ladder(self):
        self.ticket["review_rounds"] = 1
        self.assertAllowed(self.start(ticket="T-1"))
        self.ticket["review_rounds"] = 2
        self.assertRefused(self.start(ticket="T-1"), "used all 2 review rounds",
                           "waiting for the Architect's decision")
        self.ticket["architect_call_recorded"] = True
        self.assertAllowed(self.start(ticket="T-1"))  # the one extra round
        self.ticket["review_rounds"] = 3
        self.assertRefused(self.start(ticket="T-1"), "after the Architect's decision", "needs the owner")

    def test_a_ticket_moves_up_with_each_failed_review(self):
        opus, sonnet = "claude claude-opus-5-6", "claude claude-sonnet-5-6"
        for rating, failed, called, level, worker, judge in (
                ("low", 0, False, "low", f"{sonnet} low", f"{opus} medium"),
                ("low", 1, False, "medium", f"{sonnet} high", f"{opus} medium"),
                ("low", 2, True, "stuck", f"{opus} high", f"{opus} high"),
                ("medium", 0, False, "medium", f"{sonnet} high", f"{opus} medium"),
                ("medium", 1, False, "high", f"{opus} medium", f"{opus} high"),
                ("high", 1, False, "high", f"{opus} medium", f"{opus} high"),
                ("medium", 0, True, "stuck", f"{opus} high", f"{opus} high"),      # a design-level block in round 1
                (None, 0, False, "high", f"{opus} medium", f"{opus} high")):
            with self.subTest(rating=rating, failed=failed, called=called):
                self.ticket.update(rating=rating, review_rounds=failed, architect_call_recorded=called)
                start = self.start(ticket="T-1")
                self.assertAllowed(start)
                self.assertEqual((start.details["level"], start.details["model"]), (level, worker))
                self.assertEqual(start.details.get("fresh_worker", False), level != (rating or "high"))
                judged = self.start("review", role="judge", ticket="T-1")
                self.assertAllowed(judged)
                self.assertEqual((judged.details["level"], judged.details["model"]), (level, judge))

    def test_a_worker_already_on_the_level_goes_on(self):
        self.ticket.update(rating="low", review_rounds=1, worker_level="medium")
        self.assertNotIn("fresh_worker", self.start(ticket="T-1").details)
        self.ticket.update(rating="high", review_rounds=0, worker_level="low")       # a review raised it
        self.assertTrue(self.start(ticket="T-1").details["fresh_worker"])

    def test_a_quick_fix_and_what_has_no_ticket_are_high(self):
        self.ticket.update(rating="low", quick_fix=True)
        self.assertEqual(self.start(ticket="T-1").details["level"], "high")
        self.assertEqual(self.start("review", role="judge").details["level"], "high")
        self.assertRefused(self.start("review", role="reader_tests", ticket="T-404"), "no record of ticket T-404")

    def test_odd_levels_are_invalid(self):
        for field, value in (("rating", "stuck"), ("rating", 1), ("worker_level", "tiny")):
            self.ticket.pop("rating", None)
            self.ticket[field] = value
            with self.assertRaises(PolicyError):
                self.start(ticket="T-1")
            del self.ticket[field]

    def test_ci_attempts_ladder(self):
        self.ticket["ci_attempts"] = 3
        self.assertRefused(self.start(ticket="T-1"), "used all 3 automated check attempts")
        self.ticket["architect_call_recorded"] = True
        self.assertAllowed(self.start(ticket="T-1"))
        self.ticket["ci_attempts"] = 4
        self.assertRefused(self.start(ticket="T-1"), "needs the owner")

    def test_limits_come_from_profile(self):
        self.profile["limits"].update(max_review_rounds=5, max_ci_attempts=1)
        self.ticket["review_rounds"] = 4
        self.assertAllowed(self.start(ticket="T-1"))
        self.ticket["ci_attempts"] = 1
        self.assertRefused(self.start(ticket="T-1"), "used all 1 automated check attempts")

    def test_block_verdict_goes_straight_to_architect(self):
        self.snapshot["prs"] = [pr(verdict="BLOCK")]
        self.assertRefused(self.start(ticket="T-1"), "design-level problem")
        self.ticket["architect_call_recorded"] = True
        self.assertAllowed(self.start(ticket="T-1"))

    def test_unknown_ticket_or_counts_block(self):
        self.assertRefused(self.start(ticket="T-9"), "no record of ticket T-9")
        self.ticket["review_rounds"] = None
        self.assertRefused(self.start(ticket="T-1"), "number of review rounds for ticket T-1 is unknown")

    def test_cancelled_ticket_never_starts(self):
        self.ticket["cancelled"] = False
        self.assertAllowed(self.start(ticket="T-1"))
        self.ticket["cancelled"] = True
        self.assertEqual(self.start(ticket="T-1").reasons, ("Ticket T-1 was cancelled",))

    def test_rounds_only_for_build_workers(self):
        self.ticket["review_rounds"] = 9
        self.assertAllowed(self.start("review", ticket="T-1"))
        self.assertAllowed(self.start("build", role="builder", ticket="T-1"))


class MergeRules(PolicyCase):
    def test_refused_when_other_work_landed_since_testing(self):
        for base, fields in (("feature/dark-mode", {}), ("develop", {"head_branch": "feature/dark-mode"})):
            self.snapshot["prs"] = [pr(base=base, tested_base_sha=SHA_B, **fields)]
            self.assertRefused(self.merge(), "Other work has landed")
        self.design("login", hotfix_approved=True)
        self.snapshot["prs"] = [hotfix_pr(tested_base_sha=SHA_B)]
        self.assertRefused(self.merge(11), "Other work has landed")

    def test_refused_when_tested_version_is_unknown(self):
        for key in ("base_sha", "tested_base_sha"):
            self.snapshot["prs"] = [pr(**{key: None})]
            self.assertRefused(self.merge(), "unknown whether this was tested together")

    def test_feature_merge(self):
        self.snapshot["prs"] = [pr()]
        decision = self.merge()
        self.assertAllowed(decision)
        self.assertEqual(decision.details["base"], "feature/dark-mode")

    def test_verdict_must_be_pass_on_current_head(self):
        self.snapshot["prs"] = [pr(verdict_sha=SHA_B)]
        self.assertRefused(self.merge(), "earlier version")
        self.snapshot["prs"] = [pr(head_sha=None, verdict_sha=None)]
        self.assertRefused(self.merge(), "earlier version")
        self.snapshot["prs"] = [pr(verdict_sha=SHA_A.upper())]
        self.assertAllowed(self.merge())
        for verdict in ("FIX", "BLOCK", None):
            self.snapshot["prs"] = [pr(verdict=verdict)]
            self.assertRefused(self.merge(), "hasn't passed review")

    def test_checks_must_pass(self):
        for checks in ("failing", "pending", None):
            self.snapshot["prs"] = [pr(checks=checks)]
            self.assertRefused(self.merge(), f"aren't passing ({checks or 'unknown'})")

    def test_one_side_is_enough_only_for_a_ticket_going_into_its_feature(self):
        self.snapshot["designs"]["login"] = {"g3_approved": False, "on_staging": False, "hotfix_approved": True}
        self.snapshot["tickets"]["T-9"] = {"review_rounds": 0, "ci_attempts": 0, "quick_fix": True}
        self.snapshot["designs"]["dark-mode"] = {"g3_approved": True, "on_staging": True}
        ways = {"a whole feature": pr(base="develop", head_branch="feature/dark-mode", ticket=None),
                "a tweak": pr(base="develop"), "a quick fix": hotfix_pr(7), "a release": release_pr(7),
                "bringing a quick fix back": pr(base="develop", head_branch="main", ticket=None)}
        for covers, words in (("part", "Only one side"), (None, "unknown whether the checks covered")):
            self.snapshot["prs"] = [pr(checks_cover=covers)]
            self.assertAllowed(self.merge())
            for name, entry in ways.items():
                with self.subTest(name, covers=covers):
                    self.snapshot["prs"] = [entry | {"checks_cover": covers}]
                    self.assertRefused(self.merge(), words)
        for name, entry in ways.items():
            with self.subTest(name):
                self.snapshot["prs"] = [entry]
                self.assertAllowed(self.merge())

    def test_other_bases_refused(self):
        for base in ("release", "feature/", "features/x", "hotfix/login", "master", None):
            self.snapshot["prs"] = [pr(base=base)]
            self.assertRefused(self.merge(), "only go into a feature branch, develop or main")

    def test_feature_prefix_from_profile(self):
        self.profile["branches"]["feature_prefix"] = "feat-"
        self.snapshot["prs"] = [pr(base="feat-dark-mode")]
        self.assertAllowed(self.merge())
        self.snapshot["prs"] = [pr()]
        self.assertRefused(self.merge(), "only go into a feature branch")

    def test_feature_merge_ignores_source_branch(self):
        self.snapshot["prs"] = [pr(head_branch=None)]
        self.assertAllowed(self.merge())

    def test_pause_missing_and_stale(self):
        self.assertRefused(self.merge(), "no record of pull request #7")
        self.profile["paused"] = True
        self.snapshot["prs"] = [pr(), pr(number=8, base="develop", head_branch="feature/dark-mode"),
                                release_pr(), hotfix_pr(), pr(number=12, base="develop", head_branch="main")]
        self.design("login", hotfix_approved=True)
        for number in (7, 8, 9, 11, 12):
            self.assertEqual(self.merge(number).reasons, ("Paused by the owner",), number)

    def test_invalid_pr_entries(self):
        bad = [pr(head_sha="abc123"), pr(verdict="pass"), pr(checks="green"), pr(checks_cover="app"), pr(number=0),
               pr(head_branch=""), pr(head_branch=5)]
        for entry in bad:
            self.snapshot["prs"] = [entry]
            with self.assertRaises(PolicyError, msg=entry):
                self.merge()
        self.snapshot["prs"] = [pr(), pr()]
        with self.assertRaisesRegex(PolicyError, "appears twice"):
            self.merge()


class StagingMerges(PolicyCase):
    """Into develop: a feature or tweak needs PASS, checks and a free staging slot."""

    def setUp(self):
        super().setUp()
        self.snapshot["prs"] = [pr(base="develop", head_branch="feature/dark-mode", ticket=None)]

    def test_feature_into_staging(self):
        self.assertAllowed(self.merge())

    def test_tweak_into_staging(self):
        self.snapshot["prs"] = [pr(base="develop", head_branch="tweak-button", design="tweak")]
        self.assertAllowed(self.merge())

    def test_needs_pass_on_head_and_checks(self):
        self.snapshot["prs"] = [pr(base="develop", head_branch="feature/dark-mode", verdict_sha=SHA_B)]
        self.assertRefused(self.merge(), "earlier version")
        self.snapshot["prs"] = [pr(base="develop", head_branch="feature/dark-mode", verdict="FIX",
                                   checks="pending")]
        self.assertRefused(self.merge(), "hasn't passed review", "aren't passing (pending)")

    def test_slot_taken_by_another_design(self):
        self.design("tweak", on_staging=True, g3_approved=False)
        self.assertRefused(self.merge(), "Another feature is waiting on develop for your thumbs-up (tweak)")
        self.design("tweak", g3_approved=None)
        self.assertRefused(self.merge(), "waiting on develop", "(tweak)")

    def test_an_approved_design_keeps_the_slot_until_its_release_is_merged(self):
        self.design("tweak", on_staging=True, g3_approved=True)
        self.assertAllowed(self.merge())        # there's no production copy, so nothing to wait for
        self.profile["environments"] = {"production": {"url": "https://app.example"}}
        self.assertRefused(self.merge(), "on develop until its release is merged into main (tweak)")
        self.design("dark-mode", on_staging=True)       # already there: they'd wait for each other
        self.assertAllowed(self.merge())
        self.design("dark-mode", on_staging=False)
        self.design("tweak", shipping=True)
        self.assertAllowed(self.merge())
        self.design("tweak", g3_approved=False)
        self.assertRefused(self.merge(), "for your thumbs-up (tweak)")
        self.design("tweak", shipping=False, g3_approved=True)
        self.profile["release"]["releases_paused"] = True
        self.assertAllowed(self.merge())

    def test_an_approved_part_counts_like_an_approved_design_for_the_slot_only(self):
        self.design("tweak", on_staging=True, g3_approved=False, part_approved=True)
        self.assertAllowed(self.merge())
        for state, reason in (("undone", "whose release was undone"), ("cancelled", "has to be taken out")):
            self.design("tweak", **{state: True})
            self.assertRefused(self.merge(), reason)
            self.design("tweak", **{state: False})
        self.profile["environments"] = {"production": {"url": "https://app.example"}}
        self.assertRefused(self.merge(), "on develop until its release is merged into main (tweak)")
        self.design("tweak", shipping=True)
        self.assertAllowed(self.merge())
        self.snapshot["prs"] = [release_pr()]
        self.assertRefused(self.merge(9), 'final thumbs-up ("Ship it") for the tweak design')

    def test_slot_lists_every_waiting_design(self):
        self.design("tweak", on_staging=True)
        self.design("search", on_staging=True, g3_approved=False)
        self.assertRefused(self.merge(), "(search, tweak)")

    def test_own_design_on_staging_doesnt_block(self):
        # A "Not quite..." fix returns to staging while its design waits there.
        self.design("dark-mode", on_staging=True)
        self.assertAllowed(self.merge())

    def test_unknown_staging_state_blocks(self):
        self.snapshot["designs"]["tweak"] = {"g3_approved": True}
        self.assertRefused(self.merge(), "unknown whether these designs are on develop", "(tweak)")

    def test_needs_a_design(self):
        self.snapshot["prs"] = [pr(base="develop", head_branch="feature/x", design=None)]
        self.assertRefused(self.merge(), "isn't linked to a design, so the staging slot")

    def test_source_branch_rules(self):
        self.snapshot["prs"] = [pr(base="develop", head_branch=None)]
        self.assertRefused(self.merge(), "comes from is unknown")
        for head in ("hotfix/login", "develop"):
            self.snapshot["prs"] = [pr(base="develop", head_branch=head)]
            self.assertRefused(self.merge(), "may come from a feature branch, a tweak or main",
                               f"'{head}'")

    def test_back_merge_after_quick_fix_needs_only_checks(self):
        self.design("tweak", on_staging=True)  # slot taken: doesn't matter here
        self.snapshot["prs"] = [pr(base="develop", head_branch="main", verdict=None,
                                   verdict_sha=None, design=None, ticket=None)]
        self.assertAllowed(self.merge())
        self.snapshot["prs"][0]["checks"] = "failing"
        self.assertRefused(self.merge(), "aren't passing (failing)")

    def test_staging_name_from_profile(self):
        self.profile["branches"]["staging"] = "staging"
        self.assertRefused(self.merge(), "only go into a feature branch, staging or main")
        self.snapshot["prs"][0]["base"] = "staging"
        self.assertAllowed(self.merge())


class CancelledDesigns(PolicyCase):
    """Once the owner cancels, only taking the feature out of staging may still merge."""

    def setUp(self):
        super().setUp()
        self.design("dark-mode", cancelled=True, on_staging=True)
        self.take_out = pr(number=8, base="develop", head_branch="revert-3-dark-mode", ticket=None, takes_out=True)
        self.snapshot["prs"] = [self.take_out]

    def test_nothing_of_it_merges(self):
        self.design("dark-mode", hotfix_approved=True)
        for entry in (pr(), pr(base="develop", head_branch="feature/dark-mode"), pr(base="develop"),
                      hotfix_pr(7, design="dark-mode")):
            self.snapshot["prs"] = [entry]
            self.design("dark-mode", cancelled=True, on_staging=False)
            self.assertEqual(self.merge().reasons, ("The dark-mode design was cancelled",))
            self.design("dark-mode", cancelled=False)
            self.assertAllowed(self.merge())

    def test_taking_it_out(self):
        self.assertAllowed(self.merge(8))
        # Whatever else is on staging, this only frees the slot.
        self.design("tweak", on_staging=True)
        self.design("search", on_staging=None)
        self.assertAllowed(self.merge(8))
        # Nobody cancelled it: an ordinary change, whatever its title says.
        self.design("dark-mode", cancelled=False)
        self.assertRefused(self.merge(8), "waiting on develop", "(tweak)")

    def test_a_reopened_design_waits_for_its_new_plan(self):
        self.design("dark-mode", cancelled=False, on_staging=False, reopened=True)
        for base in ("feature/dark-mode", "develop"):
            self.snapshot["prs"] = [pr(base=base)]
            self.assertRefused(self.merge(), "dark-mode design is on hold", "new plan isn't approved")
        self.design("dark-mode", reopened=False)
        self.assertAllowed(self.merge())
        self.snapshot["tickets"]["T-1"]["reopened"] = True      # the pull request may not say which design it is
        self.assertRefused(self.merge(), "Ticket T-1 is on hold")
        self.assertRefused(self.start(), "Ticket T-1 is on hold")
        self.assertRefused(self.start("release", ticket="T-1"), "Ticket T-1 is on hold")
        self.assertAllowed(self.start("release"))
        # The live app's quick fix, bringing it back, and taking the design out go on.
        self.snapshot["prs"] = [hotfix_pr(design="dark-mode"), pr(8, base="develop", head_branch="main", design="dark-mode"),
                                pr(12, base="develop", head_branch="take-out/dark-mode", ticket=None, takes_out=True)]
        self.snapshot["tickets"]["T-9"] = {"review_rounds": 0, "ci_attempts": 0, "quick_fix": True}
        self.design("dark-mode", reopened=True, hotfix_approved=True)
        self.assertAllowed(self.merge(11))
        self.assertAllowed(self.merge(8))
        self.assertRefused(self.merge(12), "on hold")       # not cancelled, so it isn't a take-out
        self.design("dark-mode", cancelled=True, on_staging=True)
        self.assertAllowed(self.merge(12))

    def test_a_cancelled_ticket_never_merges(self):
        self.design("dark-mode", cancelled=False, on_staging=False)
        ticket = self.snapshot["tickets"]["T-1"]
        self.snapshot["tickets"]["T-9"] = {"review_rounds": 0, "ci_attempts": 0}
        self.design("login", hotfix_approved=True, on_staging=False)
        for entry in (pr(), pr(base="develop"), hotfix_pr(7, ticket="T-1")):
            self.snapshot["prs"] = [entry]
            ticket["cancelled"] = True
            self.assertEqual(self.merge().reasons, ("Ticket T-1 was cancelled",))
            ticket["cancelled"] = False
            self.snapshot["tickets"]["T-9"]["cancelled"] = True     # another ticket's cancellation doesn't matter
            self.assertAllowed(self.merge())

    def test_undone_design_holds_staging_until_its_fix(self):
        self.design("dark-mode", cancelled=False, undone=True, g3_approved=True)
        self.snapshot["prs"] = [release_pr(), pr(base="develop", head_branch="feature/tweak", design="tweak"),
                                pr(8, base="develop", head_branch="t-1-fix")]
        for number in (9, 7):
            self.assertRefused(self.merge(number), "dark-mode", "undone")
        self.assertAllowed(self.merge(8))       # its own fix can go in

    def test_only_a_quick_fix_ticket_passes_a_cancelled_design(self):
        self.design("dark-mode", hotfix_approved=True)
        self.snapshot["tickets"]["T-9"] = {"review_rounds": 0, "ci_attempts": 0, "quick_fix": True}
        self.snapshot["prs"] = [hotfix_pr(7, design="dark-mode")]
        self.assertAllowed(self.merge())
        for entry in (hotfix_pr(7, design="dark-mode", ticket="T-1"), hotfix_pr(7, design="dark-mode", ticket=None),
                      pr(ticket="T-9"), pr(ticket="T-9", base="develop"),
                      pr(ticket="T-9", base="develop", head_branch="hotfix/dark-mode")):
            self.snapshot["prs"] = [entry]
            self.assertRefused(self.merge(), "design was cancelled")
        self.snapshot["prs"] = [pr(ticket=None, base="develop", head_branch="main", verdict=None)]
        self.assertAllowed(self.merge())        # bringing it back

    def test_designs_undone_together_dont_block_each_other(self):
        self.design("dark-mode", cancelled=False, undone=True)
        self.design("tweak", on_staging=True, undone=True)
        self.snapshot["prs"] = [release_pr(), pr(8, base="develop", head_branch="t-1-fix")]
        self.assertAllowed(self.merge(8))
        # Its fix is there and the owner said "Not quite": that fix can't wait for the other one either.
        self.design("dark-mode", undone=False, g3_approved=False)
        self.assertAllowed(self.merge(8))
        # Each needs its own fix and its own final OK before anything is released.
        self.design("dark-mode", g3_approved=True)
        self.assertRefused(self.merge(9), "tweak design's release was undone")
        self.design("tweak", undone=False)
        self.assertRefused(self.merge(9), "final thumbs-up", "tweak design")
        self.design("dark-mode", on_staging=False)      # something new still waits
        self.design("tweak", undone=True)
        self.assertRefused(self.merge(8), "undone", "(tweak)")

    def test_taking_it_out_still_needs_review_and_checks(self):
        self.take_out.update(verdict="FIX", checks="failing")
        self.assertRefused(self.merge(8), "hasn't passed review", "aren't passing")

    def test_only_out_of_staging_and_only_when_its_there(self):
        for on_staging in (False, None):
            self.design("dark-mode", on_staging=on_staging)
            self.assertRefused(self.merge(8), "was cancelled")
        self.design("dark-mode", on_staging=True)
        for base, head in (("feature/dark-mode", "x"), ("main", "hotfix/x")):
            self.take_out.update(base=base, head_branch=head)
            self.assertRefused(self.merge(8), "was cancelled")

    def test_blocks_releases_and_the_slot_until_its_out(self):
        self.design("dark-mode", g3_approved=True)      # even with an approval that wasn't cleared
        self.snapshot["prs"] = [release_pr(), pr(base="develop", head_branch="feature/tweak", design="tweak")]
        for number in (9, 7):
            self.assertRefused(self.merge(number), "cancelled", "taken out of develop first")
        self.design("dark-mode", on_staging=False)
        for number in (9, 7):
            self.assertAllowed(self.merge(number))


class ReleaseMerges(PolicyCase):
    """Into main from develop: the Release bot ships what the owner approved."""

    def setUp(self):
        super().setUp()
        self.snapshot["prs"] = [release_pr()]
        self.design("dark-mode", on_staging=True, g3_approved=True)

    def test_release_allowed(self):
        decision = self.merge(9)
        self.assertAllowed(decision)
        self.assertEqual((decision.details["base"], decision.details["head_branch"]),
                         ("main", "develop"))

    def test_needs_no_review_verdict(self):
        self.snapshot["prs"] = [release_pr(verdict="FIX", verdict_sha=SHA_B)]
        self.assertAllowed(self.merge(9))

    def test_quality_limits(self):
        self.assertEqual(cc.parse_profile(self.profile).quality, cc.Quality())
        self.profile["quality"] = {"cyclomatic": 12, "coverage_reports": ["server/coverage.xml"], "coverage_folders": ["src/"]}
        quality = cc.parse_profile(self.profile).quality
        self.assertEqual((quality.cyclomatic, quality.cognitive, quality.coverage_folders), (12, 15, ("src",)))
        for wrong in ({"cyclomatic": 0}, {"changed_lines_tested_percent": 101}, {"coverage_reports": ["a.xml"]}, {"lines": 3},
                      {"coverage_reports": ["/tmp/a.xml"], "coverage_folders": ["src"]},
                      {"coverage_reports": ["../a.xml"], "coverage_folders": ["src"]},
                      {"coverage_reports": "a.xml", "coverage_folders": ["src"]}):
            self.profile["quality"] = wrong
            with self.subTest(wrong), self.assertRaises(cc.PolicyError):
                cc.parse_profile(self.profile)

    def test_the_old_second_opinion_says_what_to_do(self):
        self.profile["models"]["reviewer_second"] = "codex gpt-6.2-astra high"
        with self.assertRaisesRegex(cc.PolicyError, "delete that line.*reader_correctness"):
            cc.parse_profile(self.profile)

    def test_every_design_on_staging_needs_thumbs_up(self):
        self.design("tweak", on_staging=True, g3_approved=False)
        self.assertRefused(self.merge(9), "hasn't given the final thumbs-up", "tweak design, which is on develop")
        self.design("tweak", g3_approved=None)
        self.assertRefused(self.merge(9), "tweak design")
        self.design("tweak", on_staging=False)
        self.assertAllowed(self.merge(9))
        self.design("tweak", on_staging=None)
        self.assertRefused(self.merge(9), "unknown whether the tweak design is on develop")

    def test_staging_must_have_passed_this_exact_version(self):
        self.snapshot["staging"]["sha"] = SHA_B
        self.assertRefused(self.merge(9), "haven't passed on this exact version yet",
                           "staging runs a different version")
        self.snapshot["staging"]["sha"] = None
        self.assertRefused(self.merge(9), "staging's version is unknown")
        del self.snapshot["staging"]
        self.assertRefused(self.merge(9), "staging's version is unknown")
        self.snapshot["staging"] = {"sha": SHA_C.upper(), "live_checks": "pass"}
        self.assertAllowed(self.merge(9))
        self.snapshot["prs"] = [release_pr(head_sha=None)]
        self.assertRefused(self.merge(9), "this exact version")

    def test_staging_live_checks_must_pass(self):
        for state, words in (("fail", "they failed"), ("pending", "still running"),
                             (None, "result is unknown")):
            self.snapshot["staging"]["live_checks"] = state
            self.assertRefused(self.merge(9), "Staging's live checks haven't passed", words)

    def test_checks_must_pass(self):
        self.snapshot["prs"] = [release_pr(checks=None)]
        self.assertRefused(self.merge(9), "aren't passing (unknown)")

    def test_serious_incident_blocks_release(self):
        for severity in ("P0", "P1"):
            self.snapshot["incident_open"] = severity
            self.assertRefused(self.merge(9), f"open serious incident ({severity}); only a quick fix can ship")
        for severity in ("P2", "P3"):
            self.snapshot["incident_open"] = severity
            self.assertAllowed(self.merge(9))

    def test_missing_incident_reading_blocks(self):
        del self.snapshot["incident_open"]
        self.assertRefused(self.merge(9), "Whether there's an open incident is unknown")

    def test_releases_paused(self):
        self.profile["release"]["releases_paused"] = True
        self.assertRefused(self.merge(9), "Releases are paused by the owner")

    def test_owner_presses_release_merge(self):
        self.profile["merge"]["who_merges"] = "owner"
        self.snapshot["prs"].append(pr(number=8, base="develop", head_branch="feature/dark-mode"))
        self.assertRefused(self.merge(9), "The owner merges releases into main personally")
        self.design("dark-mode", on_staging=False)
        self.assertAllowed(self.merge(8))  # the crew still puts features on staging

    def test_other_sources_into_production_refused(self):
        for head in ("feature/dark-mode", "tweak-button", "hotfix/", "main", None):
            self.snapshot["prs"] = [pr(base="main", head_branch=head)]
            self.assertRefused(self.merge(), "Only a release from develop or a quick fix from hotfix/")

    def test_branch_names_from_profile(self):
        self.profile["branches"]["production"] = "live"
        self.assertRefused(self.merge(9), "only go into a feature branch, develop or live")
        self.snapshot["prs"] = [release_pr(base="live")]
        self.assertAllowed(self.merge(9))
        del self.profile["branches"]        # then it's main and develop
        self.snapshot["prs"] = [release_pr()]
        self.assertAllowed(self.merge(9))


class HotfixMerges(PolicyCase):
    """Into main from hotfix/*: PASS, checks and the owner's one tap."""

    def setUp(self):
        super().setUp()
        self.snapshot["incident_open"] = "P1"
        self.snapshot["prs"] = [hotfix_pr()]
        self.design("login", hotfix_approved=True)

    def test_quick_fix_ships_during_incident(self):
        self.assertAllowed(self.merge(11))

    def test_needs_one_tap(self):
        for value in (False, None):
            self.design("login", hotfix_approved=value)
            self.assertRefused(self.merge(11), "one-tap thumbs-up for the login quick fix")
        del self.snapshot["designs"]["login"]
        self.assertRefused(self.merge(11), "one-tap thumbs-up")
        self.snapshot["prs"] = [hotfix_pr(design=None)]
        self.assertRefused(self.merge(11), "quick fix isn't linked to a design")

    def test_one_tap_can_be_switched_off(self):
        self.profile["release"]["hotfix_needs_owner"] = False
        self.design("login", hotfix_approved=False)
        self.assertAllowed(self.merge(11))

    def test_needs_pass_on_head_and_checks(self):
        self.snapshot["prs"] = [hotfix_pr(verdict_sha=SHA_A, checks="failing")]
        self.assertRefused(self.merge(11), "earlier version", "aren't passing (failing)")

    def test_not_blocked_by_release_settings_or_staging(self):
        self.profile["release"]["releases_paused"] = True
        self.profile["merge"]["who_merges"] = "owner"
        self.snapshot["staging"] = {"sha": None, "live_checks": "fail"}
        self.design("dark-mode", on_staging=True)
        self.assertAllowed(self.merge(11))

    def test_hotfix_prefix_from_profile(self):
        self.profile["branches"]["hotfix_prefix"] = "urgent/"
        self.assertRefused(self.merge(11), "quick fix from urgent/")
        self.snapshot["prs"] = [hotfix_pr(head_branch="urgent/login")]
        self.assertAllowed(self.merge(11))


class CrewStates(PolicyCase):
    """The "Crew states and policy" table: every cell, plus unknown."""

    STATES = ("working", "wrapping_up", "stopped", None)

    def setUp(self):
        super().setUp()
        self.design("login", hotfix_approved=True, on_staging=False)
        self.snapshot["tickets"]["T-2"] = {"review_rounds": 0, "ci_attempts": 0}
        self.snapshot["prs"] = [
            pr(number=7),
            pr(number=8, base="develop", head_branch="feature/dark-mode", ticket=None),
            release_pr(number=9),
            hotfix_pr(number=11),
            pr(number=12, base="develop", head_branch="main", verdict=None, ticket=None, design=None),
        ]

    def assertRow(self, request, *expected):
        """expected: allowed while working, wrapping up, stopped, unknown."""
        for state, allowed in zip(self.STATES, expected, strict=True):
            with self.subTest(state=state, request=request):
                self.snapshot["crew_state"] = state
                decision = self.decide(request)
                if allowed:
                    self.assertAllowed(decision)
                else:
                    self.assertEqual((decision.eligible, len(decision.reasons)), (False, 1), decision.reasons)
                    words = {"wrapping_up": "wrapping up", "stopped": "The crew is stopped",
                             None: "wrapping up or stopped is unknown"}[state]
                    self.assertIn(words, decision.reasons[0])

    def test_new_work(self):
        for request in (StartRequest("design"), StartRequest("plan"), StartRequest("plan", role="architect_critic"),
                        StartRequest("build", ticket="T-2")):
            self.assertRow(request, True, False, False, False)

    def test_work_already_going(self):
        self.snapshot["tickets"]["T-1"]["review_rounds"] = 1
        for request in (StartRequest("build", ticket="T-1"), StartRequest("build", role="builder"),
                        StartRequest("review"), StartRequest("review", role="reader_correctness"),
                        StartRequest("manage"), StartRequest("manage", role="product_owner"),
                        StartRequest("release"), StartRequest("monitor"),
                        StartRequest("monitor", role="monitor_watcher")):
            self.assertRow(request, True, True, False, False)

    def test_retry_after_the_architects_call_needs_an_open_pull_request(self):
        for key in ("T-1", "T-2"):
            self.snapshot["tickets"][key].update(review_rounds=2, architect_call_recorded=True)
        self.assertRow(StartRequest("build", ticket="T-1"), True, True, False, False)
        self.assertRow(StartRequest("build", ticket="T-2"), True, False, False, False)

    def test_another_tickets_pull_request_doesnt_help(self):
        self.snapshot["crew_state"] = "wrapping_up"
        self.assertRefused(self.start(ticket="T-2"), "only a ticket with an open pull request")

    def test_merges(self):
        for number in (7, 8, 11, 12):       # feature, staging, quick fix, bringing it back
            self.assertRow(MergeRequest(number), True, True, False, False)
        self.assertRow(MergeRequest(9), True, False, False, False)
        self.snapshot["crew_state"] = "wrapping_up"
        self.profile["release"]["watch_minutes"] = 45
        self.assertRefused(self.merge(9), "for 45 minutes")

    def test_wrapping_up_keeps_every_other_rule(self):
        self.snapshot["crew_state"] = "wrapping_up"
        self.snapshot["prs"][0]["verdict"] = "FIX"
        self.assertRefused(self.merge(7), "hasn't passed review")
        self.design("login", hotfix_approved=False)
        self.assertRefused(self.merge(11), "one-tap thumbs-up")
        self.snapshot["tickets"]["T-1"]["review_rounds"] = 2
        self.assertRefused(self.start(ticket="T-1"), "waiting for the Architect's decision")
        self.snapshot["plan_usage_percent"]["claude"] = 99
        self.assertRefused(self.start("review"), "has reached its limit")

    def test_serious_incident(self):
        for severity in ("P0", "P1"):
            self.snapshot["incident_open"] = severity
            for request in (StartRequest("monitor"), StartRequest("monitor", role="monitor_watcher"),
                            StartRequest("release")):
                self.assertRow(request, True, True, True, True)
            self.assertRow(StartRequest("review"), True, True, False, False)
            self.assertRow(MergeRequest(11), True, True, False, False)
        self.snapshot["incident_open"] = "P2"
        self.assertRow(StartRequest("monitor"), True, True, False, False)

    def test_missing_is_unknown(self):
        del self.snapshot["crew_state"]
        for decision in (self.start("review"), self.merge(7)):
            self.assertRefused(decision, "wrapping up or stopped is unknown")

    def test_undo_is_always_allowed(self):
        for state in self.STATES:
            for env in cc.ENVIRONMENTS:
                self.snapshot["crew_state"] = state
                self.assertTrue(self.decide(RollbackRequest(env)).eligible)
        self.snapshot["crew_state"] = "stopped"
        self.assertIn("The crew is stopped; undo goes ahead anyway", self.decide(RollbackRequest("staging")).reasons)

    def test_paused_profile_is_stopped_and_keeps_its_reason(self):
        self.profile["paused"] = True
        for state in self.STATES:
            self.snapshot["crew_state"] = state
            for request in (StartRequest("review"), MergeRequest(7), MergeRequest(11)):
                self.assertEqual(self.decide(request).reasons, ("Paused by the owner",))

    def test_old_reading_is_reported_as_old(self):
        self.snapshot["crew_state"] = "stopped"
        for request in (StartRequest("review"), MergeRequest(7)):
            decision = self.decide(request, now=NOW + timedelta(minutes=10))
            self.assertRefused(decision, "out of date")
            self.assertEqual(len(decision.reasons), 1)

    def test_invalid(self):
        for value in ("paused", "Working", "", True, ["working"]):
            self.snapshot["crew_state"] = value
            with self.assertRaisesRegex(PolicyError, "crew_state must be one of"):
                self.start()


class ReleaseAndMonitorStarts(PolicyCase):
    def test_roles_and_models(self):
        self.assertEqual(self.start("release").details["model"], "claude claude-opus-5-6 medium")
        self.assertEqual(self.start("monitor").details["role"], "monitor")
        decision = self.start("monitor", role="monitor_watcher")
        self.assertAllowed(decision)
        self.assertEqual(decision.details["model"], "claude sonnet low")
        with self.assertRaisesRegex(PolicyError, "can start monitor, monitor_watcher"):
            self.start("monitor", role="release")

    def test_switches(self):
        self.profile["crews"]["monitor"] = False
        self.assertRefused(self.start("monitor", role="monitor_watcher"), "Monitoring is switched off")
        self.profile["crews"]["release"] = False
        self.assertRefused(self.start("release"), "Releasing is switched off")

    def test_releases_paused_doesnt_block_starts(self):
        self.profile["release"]["releases_paused"] = True
        for crew, role in (("monitor", "monitor"), ("monitor", "monitor_watcher"), ("release", None)):
            self.assertAllowed(self.start(crew, role=role))

    def test_plan_limits_apply_without_a_serious_incident(self):
        self.snapshot["plan_usage_percent"] = {"claude": 95, "codex": 95}
        for severity in (None, "P2", "P3"):
            self.snapshot["incident_open"] = severity
            self.assertRefused(self.start("monitor"), "has reached its limit")
            self.assertRefused(self.start("monitor", role="monitor_watcher"), "has reached its limit")
        del self.snapshot["incident_open"]
        self.assertRefused(self.start("monitor"), "has reached its limit")

    def test_serious_incident_skips_plan_limits_and_pause(self):
        self.snapshot["plan_usage_percent"] = {}
        self.profile["paused"] = True
        for severity in ("P0", "P1"):
            self.snapshot["incident_open"] = severity
            for crew, role in (("monitor", "monitor"), ("monitor", "monitor_watcher"), ("release", None)):
                decision = self.start(crew, role=role)
                self.assertAllowed(decision)
                self.assertEqual(decision.details["incident"], severity)
                self.assertIn("a pause, a stopped crew and plan limits don't apply", decision.details["note"])

    def test_serious_incident_doesnt_help_other_crews(self):
        self.snapshot["incident_open"] = "P0"
        self.profile["paused"] = True
        for crew in ("design", "plan", "manage", "build", "review"):
            self.assertEqual(self.start(crew).reasons, ("Paused by the owner",))
        self.profile["paused"] = False
        self.snapshot["plan_usage_percent"] = {"claude": 95, "codex": 95}
        self.assertRefused(self.start("review"), "has reached its limit")

    def test_serious_incident_still_respects_switch_and_staleness(self):
        self.snapshot["incident_open"] = "P0"
        self.profile["paused"] = True
        self.profile["crews"]["monitor"] = False
        self.assertRefused(self.start("monitor"), "Monitoring is switched off")
        self.profile["crews"]["monitor"] = True
        # A stale reading can't prove there's an incident, so pause applies again.
        decision = self.decide(StartRequest("monitor"), now=NOW + timedelta(minutes=10))
        self.assertEqual(decision.reasons, ("Paused by the owner",))
        self.profile["paused"] = False
        self.assertRefused(self.decide(StartRequest("monitor"), now=NOW + timedelta(minutes=10)),
                           "out of date")


class Rollback(PolicyCase):
    def undo(self, env="production", profile=True, snapshot=True, now=NOW):
        return cc.evaluate(cc.parse_profile(self.profile) if profile else None,
                           cc.parse_snapshot(self.snapshot) if snapshot else None,
                           RollbackRequest(env), now)

    def test_always_allowed(self):
        decision = self.undo()
        self.assertTrue(decision.eligible)
        self.assertEqual(decision.reasons, ("Undo is always allowed",))
        self.assertEqual(decision.details, {"env": "production", "project": "Example app"})

    def test_allowed_when_paused_stale_or_unknown(self):
        self.profile["paused"] = True
        self.profile["release"]["releases_paused"] = True
        self.snapshot["incident_open"] = "P0"
        decision = self.undo("staging", now=NOW + timedelta(hours=2))
        self.assertTrue(decision.eligible)
        text = " | ".join(decision.reasons)
        for fragment in ("Undo is always allowed", "project is paused", "Releases are paused",
                         "2 hours old", "Open incident: P0"):
            self.assertIn(fragment, text)
        decision = self.undo(profile=False, snapshot=False)
        self.assertTrue(decision.eligible)
        self.assertIn("no status reading", " | ".join(decision.reasons))

    def test_environment_url_in_details(self):
        self.profile["environments"] = {"production": {"url": "https://app.example"}}
        self.assertEqual(self.undo().details["url"], "https://app.example")
        self.assertNotIn("url", self.undo("staging").details)

    def test_unknown_environment(self):
        with self.assertRaisesRegex(PolicyError, "staging, production"):
            self.undo("preview")


class SnapshotFields(PolicyCase):
    def test_invalid_new_fields(self):
        for key, value in (("incident_open", "P4"), ("incident_open", "p1"), ("incident_open", 1),
                           ("staging", []), ("staging", {"sha": "abc"}),
                           ("staging", {"live_checks": "passing"})):
            self.setUp()
            self.snapshot[key] = value
            with self.assertRaises(PolicyError, msg=(key, value)):
                self.start()
        for field_name in ("on_staging", "hotfix_approved", "g3_approved", "cancelled", "undone", "shipping", "reopened",
                           "part_approved"):
            self.setUp()
            self.design("tweak", **{field_name: "yes"})
            with self.assertRaisesRegex(PolicyError, f"designs.tweak.{field_name}"):
                self.start()

    def test_null_incident_means_none_missing_means_unknown(self):
        snapshot = cc.parse_snapshot(self.snapshot)
        self.assertEqual((snapshot.incident_open, snapshot.incident_known), (None, True))
        del self.snapshot["incident_open"]
        snapshot = cc.parse_snapshot(self.snapshot)
        self.assertEqual((snapshot.incident_open, snapshot.incident_known), (None, False))


class ProfileValidation(PolicyCase):
    def assertInvalid(self, pattern=""):
        with self.assertRaisesRegex(PolicyError, pattern):
            cc.parse_profile(self.profile)

    def test_unknown_and_missing_settings(self):
        self.profile["auto_merge"] = False
        self.assertInvalid("Unknown setting 'auto_merge'")
        self.setUp()
        self.profile["limits"]["max_bulders"] = 1
        self.assertInvalid(r"'max_bulders' in \[limits\]")
        for key in ("project", "paused", "crews", "spend", "limits"):
            self.setUp()
            del self.profile[key]
            self.assertInvalid(f"Missing setting '{key}'")

    def test_v1_profile_rejected(self):
        v1 = {"project": "X", "repository": "a/b", "branch": "main", "paused": True,
              "monthly_cap_usd": "1", "max_builders": 1, "max_open_prs": 2,
              "crews": {"design": False, "build": True, "review": True}}
        with self.assertRaisesRegex(PolicyError, "Unknown setting"):
            cc.parse_profile(v1)

    def test_crews(self):
        del self.profile["crews"]["manage"]
        self.assertInvalid("exactly design, plan, manage, build, review, release, monitor")
        for crew in ("release", "monitor"):
            self.setUp()
            del self.profile["crews"][crew]
            self.assertInvalid("must list exactly")
        self.setUp()
        self.profile["crews"]["build"] = "true"
        self.assertInvalid("true or false")
        self.setUp()
        self.profile["paused"] = "false"
        self.assertInvalid("true or false")

    def test_spend(self):
        self.profile["spend"]["monthly_cap_usd"] = "1251.74"
        self.assertInvalid("dollar limit was dropped")
        for cap in (101, -1, "80", True, {"claude": 80, "gemini": 5}, {"claude": 80}):
            self.setUp()
            self.profile["spend"]["plan_usage_cap_percent"] = cap
            self.assertInvalid("plan_usage_cap_percent")
        self.setUp()
        self.profile["spend"]["stale_after_seconds"] = 0
        self.assertInvalid("stale_after_seconds")

    def test_claude_only_profile_needs_no_codex_cap(self):
        self.profile["models"]["architect_critic"] = "claude opus high"
        for level in ("medium", "high", "stuck"):
            self.profile["models"][level]["reader_correctness"] = "claude opus high"
        self.profile["spend"]["plan_usage_cap_percent"] = {"claude": 80}
        cc.parse_profile(self.profile)

    def test_limits(self):
        for key, value in (("max_builders", 0), ("max_open_prs", 1.5), ("max_review_rounds", 0), ("max_heavy_runs", 0),
                           ("stall_minutes", 0), ("stall_minutes", "20"), ("max_ci_attempts", True)):
            self.setUp()
            self.profile["limits"][key] = value
            self.assertInvalid(key)
        self.setUp()
        del self.profile["limits"]["max_open_prs"]
        self.assertInvalid("max_open_prs")

    def test_linear(self):
        self.profile["linear"] = {"team": " APP ", "workspace": " w-1 "}
        self.profile["limits"]["stall_minutes"] = 45
        profile = cc.parse_profile(self.profile)
        self.assertEqual(profile.stall_minutes, 45)
        self.assertEqual((profile.linear.team, profile.linear.workspace), ("APP", "w-1"))
        self.assertEqual(profile.linear.states, {
            "ready": "Todo", "building": "In Progress", "fixing": "In Progress",
            "review": "In Review", "merged": "Done", "cancelled": "Canceled"})
        self.profile["linear"]["states"] = {"review": "Checking"}
        states = cc.parse_profile(self.profile).linear.states
        self.assertEqual((states["review"], states["ready"]), ("Checking", "Todo"))
        good = {"team": "APP"}
        self.assertIsNone(cc.parse_profile(self.profile | {"linear": good}).linear.workspace)
        for value, pattern in (
                ("APP", r"\[linear\] must be a section"),
                ({}, r"Missing setting 'team' in \[linear\]"),
                (good | {"project": "Bills"}, "projects aren't used any more.*delete project.*orca linear team list"),
                (good | {"team": " "}, "linear.team"), (good | {"workspace": 3}, "linear.workspace"),
                (good | {"token": "x"}, r"'token' in \[linear\]"),
                (good | {"states": "Todo"}, r"\[linear.states\] must be a section"),
                (good | {"states": {"blocked": "Blocked"}}, r"'blocked' in \[linear.states\]"),
                (good | {"states": {"review": ""}}, "linear.states.review")):
            self.profile["linear"] = value
            self.assertInvalid(pattern)

    def test_models(self):
        for value in ("claude opus", "gemini pro high", "claude opus extreme", "claude  opus high extra", 3):
            self.setUp()
            self.profile["models"]["reviewer"] = value
            self.assertInvalid("models.reviewer")
        self.setUp()
        self.profile["models"]["low"]["builder"] = "claude opus high"
        self.assertInvalid("'builder' in .models.low")
        self.setUp()
        self.profile["models"]["high"]["judge"] = "opus"
        self.assertInvalid("models.high.judge")

    def test_a_profile_from_before_the_levels_is_told_what_to_do(self):
        for old in ({"builder_workers": {"small": "claude opus low"}}, {"reader_tests": "claude sonnet low"}):
            self.setUp()
            self.profile["models"].update(old)
            self.assertInvalid("depends on the ticket's level.*models.low")

    def test_merge(self):
        self.profile["merge"]["who_merges"] = "anyone"
        self.assertInvalid("who_merges must be one of crew, owner")
        self.profile["merge"]["who_merges"] = "project_manager"
        self.assertInvalid('now called "crew"')
        self.setUp()
        self.profile["merge"]["main_branch"] = "main"
        self.assertInvalid(r"moved: set production = .* under \[branches\]")

    def test_branches(self):
        for key, value in (("production", ""), ("staging", 3), ("feature_prefix", "  "),
                           ("production", "my branch")):
            self.setUp()
            self.profile["branches"][key] = value
            self.assertInvalid(f"branches.{key}")
        self.setUp()
        self.profile["branches"]["staging"] = "main"
        self.assertInvalid("must be different branches")
        self.setUp()
        self.profile["branches"]["hotfix_prefix"] = "feature/"
        self.assertInvalid("must be different")
        self.setUp()
        self.profile["branches"]["staging"] = "feature/develop"
        self.assertInvalid("can't start with the feature or hotfix prefix")
        self.setUp()
        self.profile["branches"]["trunk"] = "x"
        self.assertInvalid(r"'trunk' in \[branches\]")

    def test_release(self):
        for key, value in (("releases_paused", "false"), ("hotfix_needs_owner", 1),
                           ("watch_minutes", 0), ("live_check_minutes", 2.5), ("watch_minutes", True)):
            self.setUp()
            self.profile["release"][key] = value
            self.assertInvalid(f"release.{key}")
        self.setUp()
        self.profile["release"]["auto_release"] = True
        self.assertInvalid(r"'auto_release' in \[release\]")

    def test_environments(self):
        self.profile["environments"] = {
            "staging": {"url": "https://staging.app.example",
                        "health_url": "https://staging.app.example/health"},
            "production": {"url": "https://app.example"},
        }
        profile = cc.parse_profile(self.profile)
        self.assertEqual(profile.environments["staging"].health_url, "https://staging.app.example/health")
        self.assertIsNone(profile.environments["production"].health_url)
        bad = [
            ({"preview": {"url": "https://x.example"}}, "'preview' in \\[environments\\]"),
            ({"staging": {"url": "http://x.example"}}, "environments.staging.url must be a web address"),
            ({"staging": {"url": "https://"}}, "environments.staging.url"),
            ({"staging": {"url": "https://a b"}}, "environments.staging.url"),
            ({"staging": {"url": "https://x", "health_url": "x.example/health"}}, "health_url"),
            ({"staging": {"health_url": "https://x/health"}}, "Missing setting 'url'"),
            ({"staging": {"url": "https://x", "token": "s"}}, "'token' in \\[environments.staging\\]"),
            ({"staging": "https://x"}, "must be a section"),
        ]
        for value, pattern in bad:
            self.profile["environments"] = value
            self.assertInvalid(pattern)

    def test_defaults(self):
        del self.profile["models"], self.profile["merge"], self.profile["branches"], self.profile["release"]
        del self.profile["limits"]["max_review_rounds"], self.profile["limits"]["max_ci_attempts"]
        del self.profile["spend"]["stale_after_seconds"], self.profile["limits"]["stall_minutes"]
        profile = cc.parse_profile(self.profile)
        table = {role: str(model) for role, model in profile.model_table().items()}
        self.assertEqual(table, {
            "product_owner": "claude claude-opus-5-6 medium",
            "designer": "claude claude-opus-5-6 medium",
            "architect": "claude claude-opus-5-6 high",
            "architect_critic": "codex gpt-6.2-astra high",
            "project_manager": "claude sonnet medium",
            "builder": "claude sonnet medium",
            "reviewer": "claude claude-sonnet-5-6 medium",
            "release": "claude claude-opus-5-6 medium",
            "monitor": "claude sonnet medium",
            "monitor_watcher": "claude sonnet low",
            **{f"{level}.{role}": model for level, models in cc.DEFAULT_LEVELS.items() for role, model in models.items()},
        })
        self.assertEqual([table[f"{level}.builder_worker"] for level in cc.LEVELS],
                         ["claude claude-sonnet-5-6 low", "claude claude-sonnet-5-6 high",
                          "claude claude-opus-5-6 medium", "claude claude-opus-5-6 high"])
        self.assertEqual([table[f"{level}.judge"] for level in cc.LEVELS],
                         [f"claude claude-opus-5-6 {effort}" for effort in ("medium", "medium", "high", "high")])
        self.assertEqual(cc.parse_profile(tomllib.loads(PROFILE_PATH.read_text())).model_table(), profile.model_table())
        self.assertEqual(profile.who_merges, "crew")
        self.assertEqual(profile.branches, cc.Branches("main", "develop", "feature/", "hotfix/"))
        self.assertEqual((profile.releases_paused, profile.hotfix_needs_owner), (False, True))
        self.assertEqual((profile.watch_minutes, profile.live_check_minutes), (30, 15))
        self.assertEqual(profile.environments, {})
        self.assertEqual((profile.max_review_rounds, profile.max_ci_attempts, profile.max_heavy_runs),
                         (2, 3, 2))
        self.assertEqual(profile.stale_after_seconds, 300)
        self.assertEqual((profile.stall_minutes, profile.linear), (20, None))

    def test_a_reader_stands_in_while_the_xcode_lock_is_on(self):
        self.profile["models"]["with_xcode_lock"] = {"reader_correctness": "claude claude-sonnet-5-6 high"}
        for lock, model in ((False, "codex gpt-6.3-astra medium"), (True, "claude claude-sonnet-5-6 high")):
            profile = cc.parse_profile(self.profile, lock)
            self.assertEqual(str(profile.model_for("reader_correctness", "medium")), model)
            # It stands in for Codex, and leaves a reader on Claude as it is.
            self.assertEqual(str(profile.model_for("reader_correctness", "low")), "claude claude-sonnet-5-6 medium")
        for wrong in ({"builder": "claude sonnet low"}, {"reader_tests": "sonnet"}):
            self.profile["models"]["with_xcode_lock"] = wrong
            self.assertInvalid("with_xcode_lock")

    def test_bad_role_for_crew(self):
        with self.assertRaisesRegex(PolicyError, "can start"):
            self.start("review", role="architect")
        with self.assertRaisesRegex(PolicyError, "Unknown crew"):
            self.start("deploy")


class Cli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.profile = self.write("profile.toml", PROFILE_PATH.read_text().replace(
            "paused = true", "paused = false"))
        self.snapshot = str(SNAPSHOT_PATH)
        self.now = ["--now", "2026-12-18T15:02:00Z"]

    def write(self, name, text):
        path = self.dir / name
        path.write_text(text)
        return str(path)

    def run_cli(self, *argv, stdin=""):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                mock.patch("sys.stdin", io.StringIO(stdin)):
            try:
                code = cc.main(list(argv))
            except SystemExit as exit_:
                code = exit_.code
        return code, out.getvalue(), err.getvalue()

    def check(self, *extra, profile=None):
        return self.run_cli("check", profile or self.profile, *extra,
                            "--snapshot", self.snapshot, *self.now)

    def test_the_lock_is_looked_up_each_time(self):
        text = Path(self.profile).read_text() + '\n[models.with_xcode_lock]\nreader_correctness = "claude claude-sonnet-5-6 high"\n'
        profile, lock = self.write("lock.toml", text), self.dir / "on"
        with mock.patch.object(cc, "XCODE_LOCK", lock):
            self.assertIn("codex gpt-6.3-astra high", self.check("review", "--role", "reader_correctness", profile=profile)[1])
            lock.touch()
            self.assertIn("claude claude-sonnet-5-6 high", self.check("review", "--role", "reader_correctness", profile=profile)[1])

    def test_exit_codes(self):
        self.assertEqual(self.check("review")[0], 0)
        self.assertEqual(self.check("build")[0], 1)  # 3 open PRs, limit 2
        self.assertEqual(self.check("monitor", "--role", "monitor_watcher")[0], 0)
        self.assertEqual(self.check("release")[0], 0)
        self.assertEqual(self.check("build", "--ticket", "APP-101")[0], 0)
        self.assertEqual(self.check("build", "--ticket", "APP-102")[0], 1)
        self.assertEqual(self.check("review", profile=str(PROFILE_PATH))[0], 1)  # paused

    def test_human_output(self):
        code, out, _ = self.check("design", profile=str(PROFILE_PATH))
        self.assertEqual(code, 1)
        self.assertIn("Refused", out)
        self.assertIn("- Paused by the owner", out)
        code, out, _ = self.check("plan", "--role", "architect_critic")
        self.assertIn("Allowed", out)
        self.assertIn("codex gpt-6.2-astra high", out)

    def test_json_output(self):
        code, out, _ = self.check("build", "--ticket", "APP-102", "--json")
        result = json.loads(out)
        self.assertEqual(code, 1)
        self.assertIs(result["eligible"], False)
        self.assertEqual(len(result["reasons"]), 1)
        self.assertIn("review rounds", result["reasons"][0])

    def test_merge(self):
        code, out, _ = self.run_cli("merge", self.profile, "--pr", "57", "--snapshot",
                                    self.snapshot, *self.now, "--json")
        self.assertEqual((code, json.loads(out)["eligible"]), (0, True))
        code, out, _ = self.run_cli("merge", self.profile, "--pr", "58", "--snapshot",
                                    self.snapshot, *self.now)
        self.assertEqual(code, 1)
        self.assertIn("latest verdict: FIX", out)

    def test_release_merge(self):
        code, out, _ = self.run_cli("merge", self.profile, "--pr", "59", "--snapshot",
                                    self.snapshot, *self.now)
        self.assertEqual(code, 0)
        self.assertIn("Allowed: Example app pull request #59 from develop into main", out)
        code, out, _ = self.run_cli("merge", str(PROFILE_PATH), "--pr", "59", "--snapshot",
                                    self.snapshot, *self.now)
        self.assertEqual(code, 1)
        self.assertIn("Paused by the owner", out)

    def test_rollback_always_exits_0(self):
        cases = [
            ("rollback", str(PROFILE_PATH), "--env", "production"),  # paused, no snapshot
            ("rollback", self.profile, "--env", "staging", "--snapshot", self.snapshot),  # stale
            ("rollback", str(self.dir / "missing.toml"), "--env", "production",
             "--snapshot", str(self.dir / "missing.json"), "--now", "garbage"),
        ]
        for argv in cases:
            code, out, err = self.run_cli(*argv)
            self.assertEqual(code, 0, argv)
            self.assertIn("Allowed", out)
            self.assertIn("- Undo is always allowed", out)
        code, out, _ = self.run_cli(*cases[0])
        self.assertIn("project is paused", out)
        self.assertIn("no status reading", out)
        code, out, _ = self.run_cli(*cases[1])
        self.assertIn("out of date; undo goes ahead anyway", out)
        code, out, _ = self.run_cli(*cases[2])
        self.assertIn("profile couldn't be read", out)
        self.assertIn("status reading couldn't be read", out)
        self.assertNotIn("no status reading", out)

    def test_input_that_cannot_be_decoded_never_stops_an_undo(self):
        for name, data in (("bytes", b"\xff\xfe paused"), ("deep", b"a = " + b"[" * 100_000),
                           ("number", b"a = " + b"9" * 5000)):
            path = self.dir / name
            path.write_bytes(data)
            reading = self.dir / f"{name}.json"
            reading.write_bytes(data.removeprefix(b"a = "))
            with self.subTest(name):
                code, out, _ = self.run_cli("rollback", str(path), "--env", "production", "--snapshot", str(reading))
                self.assertEqual(code, 0)
                self.assertIn("profile couldn't be read", out)
                self.assertIn("status reading couldn't be read", out)
                self.assertEqual(self.check("review", profile=str(path))[0], 2)
                self.assertEqual(self.run_cli("check", self.profile, "review", "--snapshot", str(reading))[0], 2)

    def test_rollback_json(self):
        code, out, _ = self.run_cli("rollback", str(PROFILE_PATH), "--env", "production",
                                    "--snapshot", self.snapshot, *self.now, "--json")
        result = json.loads(out)
        self.assertEqual(code, 0)
        self.assertIs(result["eligible"], True)
        self.assertEqual(result["env"], "production")
        self.assertEqual(result["reasons"][0], "Undo is always allowed")

    def test_monitor_note_printed_during_incident(self):
        data = json.loads(SNAPSHOT_PATH.read_text()) | {"incident_open": "P1", "plan_usage_percent": {"claude": 99}}
        snapshot = self.write("incident.json", json.dumps(data))
        code, out, _ = self.run_cli("check", str(PROFILE_PATH), "monitor", "--snapshot", snapshot, *self.now)
        self.assertEqual(code, 0)
        self.assertIn("Open P1 incident: a pause, a stopped crew and plan limits don't apply", out)

    def test_snapshot_from_stdin(self):
        code, _, _ = self.run_cli("check", self.profile, "review", "--snapshot", "-", *self.now,
                                  stdin=SNAPSHOT_PATH.read_text())
        self.assertEqual(code, 0)

    def test_stale_by_real_clock(self):
        code, out, _ = self.run_cli("check", self.profile, "review", "--snapshot", self.snapshot)
        self.assertEqual(code, 1)
        self.assertIn("out of date", out)

    def test_models(self):
        code, out, _ = self.run_cli("models", self.profile, "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["architect"], "claude claude-opus-5-6 high")
        code, out, _ = self.run_cli("models", self.profile)
        self.assertIn("stuck.builder_worker", out)

    def test_invalid_input_exits_2(self):
        bad_profile = self.write("bad.toml", "project = ")
        bad_json = self.write("bad.json", "{")
        bad_value = self.write("bad_value.json", json.dumps(base_snapshot() | {"open_prs": -1}))
        cases = [
            ("check", bad_profile, "review", "--snapshot", self.snapshot),
            ("check", str(self.dir / "missing.toml"), "review", "--snapshot", self.snapshot),
            ("check", self.profile, "review", "--snapshot", bad_json),
            ("check", self.profile, "review", "--snapshot", bad_value),
            ("check", self.profile, "review", "--snapshot", str(self.dir / "missing.json")),
            ("check", self.profile, "review", "--snapshot", self.snapshot, "--now", "yesterday"),
            ("check", self.profile, "review", "--snapshot", self.snapshot, "--now", "2026-12-18T15:00"),
            ("check", self.profile, "review", "--role", "architect", "--snapshot", self.snapshot),
            ("check", self.profile, "deploy", "--snapshot", self.snapshot),
            ("check", self.profile, "review"),
            ("merge", self.profile, "--pr", "x", "--snapshot", self.snapshot),
            ("rollback", self.profile),
            ("rollback", self.profile, "--env", "preview"),
            ("models", bad_profile),
            (str(PROFILE_PATH), "build", "--spent", "10", "--builders", "0", "--prs", "0"),
            (),
        ]
        for argv in cases:
            code, _, err = self.run_cli(*argv)
            self.assertEqual(code, 2, argv)
            self.assertTrue(err, argv)

    def test_invalid_input_json(self):
        bad = self.write("bad.json", "[]")
        code, out, _ = self.run_cli("check", self.profile, "review", "--snapshot", bad, "--json")
        self.assertEqual(code, 2)
        self.assertIn("JSON object", json.loads(out)["error"])

    def test_legacy_form_explains(self):
        code, _, err = self.run_cli(str(PROFILE_PATH), "build", "--spent", "10")
        self.assertEqual(code, 2)
        self.assertIn("v1 form", err)

    def test_script_entry_point(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "crewcontrol.py"), "check", str(PROFILE_PATH), "build",
             "--snapshot", self.snapshot, *self.now],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Paused by the owner", result.stdout)


if __name__ == "__main__":
    unittest.main()
