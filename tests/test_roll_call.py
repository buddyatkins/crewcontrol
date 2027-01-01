import contextlib
import io
import itertools
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import crewcontrol as cc  # noqa: E402
import ledger  # noqa: E402
import roll_call  # noqa: E402
import snapshot  # noqa: E402
from tests.test_policy import base_profile  # noqa: E402

NOW = datetime(2026, 12, 24, 15, 0, tzinfo=timezone.utc)
A, B, C = "a" * 40, "b" * 40, "c" * 40
BASE = {key: value for key, value in base_profile().items() if key != "environments"}
LIVE = {"environments": {"production": {"url": "https://x.example"}}}
PO, PM = "ProductOwner", "ProjectManager"


def profile(**fields):
    return cc.parse_profile(BASE | {"paused": False} | fields)


def at(minutes):
    return (NOW - timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")


def event(name, minutes=180, /, **fields):
    return {"ts": at(minutes), "design": "dark", "event": name} | fields


def verdict(result="PASS", minutes=100, /, **fields):
    return event("verdict", minutes, **{"ticket": "T-1", "pr": 7, "head": A, "base_sha": C, "verdict": result} | fields)


PLANNED = [event("idea_started", 300, title="Dark mode"), event("g1_approved", 290),
           event("tickets_created", 280, tickets=["T-1"]), event("g2_approved", 270)]
STARTED = [*PLANNED, event("ticket_started", 200, ticket="T-1", kind="build", branch="t-1", dispatch="ctx_1")]
ASKED = [*STARTED, event("review_requested", 150, ticket="T-1", pr=7, head=A, round=1)]
DONE = [*ASKED, verdict(), event("merged", 90, pr=7, head=A, into="feature/dark")]
STAGED = [*DONE, event("merged", 80, pr=8, head=B, into="develop"), event("staged", 80, pr=8, sha=C)]
APPROVED = [*STAGED, event("g3_approved", 70)]
RELEASED = [*APPROVED, event("released", 65, pr=9, sha=B, designs=["dark"])]


def pr(number=7, **fields):
    return {"number": number, "title": "T-1: Dark", "body": "", "open": True, "base": "feature/dark",
            "head_branch": "t-1", "head_sha": A, "base_sha": C, "checks": "passing", "failed_versions": 0} | fields


def merged(number=7, **fields):
    return {"number": number, "title": "T-1: Dark", "body": "", "base": "feature/dark", "head_branch": "t-1",
            "head_sha": A, "merged_at": at(95)} | fields


def github(*prs, merged=()):
    return {"prs": list(prs), "merged": list(merged)}


def worker(liveness="live", dispatch="ctx_1", **fields):
    return {"dispatch": dispatch, "liveness": liveness, "working": liveness == "live", "names": ["t-1"],
            "bot": None} | fields


class Case(unittest.TestCase):
    profile = profile(**LIVE)

    def rows(self, events, prs=None, workers=(), seen=None, now=NOW, **fields):
        self.found = {row["id"]: row for row in roll_call.roll_call(
            events, prs or github(), list(workers), fields.get("profile", self.profile), now, seen)}
        for row in self.found.values():
            if not row["finished"]:
                self.assertIn(row["holder"], (*ledger.BOTS, "the owner"))
                self.assertTrue(row["restart"])
                self.assertIn(row["step"], (*ledger.TICKET_STEPS, *ledger.IDEA_STEPS, ledger.ANSWERED))
                roll_call.describe(row, now)
        return self.found

    def ticket(self, events, *prs, **fields):
        return self.rows(events, github(*prs), **fields)["dark/T-1"]

    def idea(self, events, *prs, **fields):
        return self.rows(events, github(*prs), **fields)["dark"]

    def assertStuck(self, row, step, holder, chaser=PM):
        self.assertEqual((row["step"], row["holder"], row["chaser"], row["stalled"]), (step, holder, chaser, True))


class TicketSteps(Case):
    """Every row of the contract's table."""

    def test_not_started(self):
        row = self.ticket(PLANNED)
        self.assertStuck(row, "not_started", PM)
        self.assertIn("Builder", row["restart"])

    def test_building(self):
        self.assertStuck(self.ticket(STARTED), "building", "Builder")

    def test_waiting_review(self):
        row = self.ticket(ASKED, pr())
        self.assertStuck(row, "waiting_review", "Reviewer")
        self.assertIn(A, row["restart"])
        self.assertEqual(row["since"], NOW - timedelta(minutes=150))

    def test_waiting_review_when_nobody_asked(self):
        row = self.ticket(STARTED, pr())
        self.assertStuck(row, "waiting_review", "Reviewer")
        self.assertIn("Nobody has asked", row["restart"])
        self.assertStuck(self.ticket(STARTED, pr(checks="failing", failed_versions=1)), "waiting_review", "Builder")

    def test_a_new_version_waits_for_its_own_review(self):
        self.assertStuck(self.ticket([*ASKED, verdict("FIX")], pr(head_sha=B)), "waiting_review", "Reviewer")
        self.assertStuck(self.ticket([*ASKED, verdict()], pr(head_sha=B)), "waiting_review", "Reviewer")

    def test_in_review_from_the_beginning_again(self):
        row = self.ticket([*ASKED, event("review_started", 70, pr=7, head=A)], pr())
        self.assertStuck(row, "in_review", "Reviewer")
        self.assertIn("from the beginning", row["restart"])

    def test_asking_again_puts_it_back_to_waiting(self):
        events = [*ASKED, event("review_started", 140, pr=7, head=A),
                  event("review_requested", 100, ticket="T-1", pr=7, head=A, round=1)]
        self.assertEqual(self.ticket(events, pr())["step"], "waiting_review")

    def test_fixing(self):
        row = self.ticket([*ASKED, verdict("FIX")], pr(), workers=[worker(working=False)])
        self.assertStuck(row, "fixing", "Builder")
        self.assertIn("send the verdict", row["restart"])

    def test_a_fix_found_in_a_retest_goes_to_the_same_worker(self):
        failed = [verdict("FIX", 140, head=B), verdict("FIX", 130, head=C), event("architect_call", 125, ticket="T-1", call="split")]
        for before in ([], failed[:1], failed):
            events = [*ASKED, *before, verdict("PASS", 110), verdict("FIX", 90)]
            self.assertStuck(self.ticket(events, pr()), "fixing", "Builder")

    def test_with_architect_for_each_reason(self):
        second = [*ASKED, verdict("FIX", 140), verdict("FIX", 100, head=B)]
        self.assertStuck(self.ticket(second, pr(head_sha=B)), "with_architect", "Architect")
        self.assertStuck(self.ticket([*ASKED, verdict("BLOCK")], pr()), "with_architect", "Architect")
        checks = pr(checks="failing", failed_versions=3)
        self.assertStuck(self.ticket(ASKED, checks), "with_architect", "Architect")
        self.assertEqual(self.ticket(ASKED, checks | {"failed_versions": 2})["step"], "waiting_review")

    def test_the_same_version_failing_twice_is_one_round(self):
        self.assertEqual(self.ticket([*ASKED, verdict("FIX", 140), verdict("FIX")], pr())["step"], "fixing")

    def test_rebuilding_until_there_is_a_new_version(self):
        call = event("architect_call", 60, ticket="T-1", call="change_approach")
        events = [*ASKED, verdict("BLOCK"), call]
        self.assertStuck(self.ticket(events, pr()), "rebuilding", "Builder")
        self.assertEqual(self.ticket(events, pr(head_sha=B))["step"], "waiting_review")
        self.assertStuck(self.ticket([*STARTED, call]), "rebuilding", "Builder")
        self.assertStuck(self.ticket([*ASKED, call], pr(checks="failing", failed_versions=3)), "rebuilding", "Builder")

    def test_failing_after_the_architects_call_needs_a_card(self):
        events = [*ASKED, verdict("BLOCK", 140), event("architect_call", 130, ticket="T-1", call="split"),
                  verdict("FIX", 100, head=B)]
        row = self.ticket(events, pr(head_sha=B))
        self.assertStuck(row, "with_architect", "Architect")
        self.assertIn("Blocked card", row["restart"])

    def test_passed(self):
        row = self.ticket([*ASKED, verdict()], pr())
        self.assertStuck(row, "passed", PM)
        self.assertIn("Merge #7", row["restart"])

    def test_a_quick_fix_waits_for_its_card_then_for_release(self):
        fix = pr(base=self.profile.branches.production, head_branch="hotfix/dark")
        self.assertIn("Quick fix card", self.ticket([*ASKED, verdict()], fix)["restart"])
        approved = [*ASKED, verdict(), event("hotfix_approved", 60, pr=7, head=A)]
        self.assertEqual(self.ticket(approved, fix)["holder"], "Release")
        self.assertEqual(self.ticket(approved, fix | {"head_sha": B})["step"], "waiting_review")

    def test_merged_and_cancelled_are_finished(self):
        self.assertEqual(self.ticket(DONE)["step"], "merged")
        for last in (event("ticket_cancelled", ticket="T-1"), event("architect_call", ticket="T-1", call="drop")):
            row = self.ticket([*ASKED, last], pr())
            self.assertEqual((row["step"], row["finished"], row["stalled"]), ("cancelled", True, False))

    def test_a_cancelled_ticket_created_again_starts_afresh(self):
        events = [*ASKED, verdict("BLOCK"), event("ticket_cancelled", 90, ticket="T-1"),
                  event("tickets_created", 60, tickets=["T-1"])]
        self.assertStuck(self.ticket(events), "not_started", PM)

    def test_a_merge_the_ledger_lacks_is_never_built_again(self):
        for events in (PLANNED, STARTED, [*ASKED, verdict()]):
            row = self.rows(events, github(merged=[merged()]))["dark/T-1"]
            self.assertStuck(row, "merged_not_recorded", PM)
            self.assertIn(f"pr 7, head {A} and into feature/dark", row["restart"])
        lost = [*ASKED, verdict(), event("staged", 80, pr=7, sha=C)]        # only its `merged` line is missing
        self.assertStuck(self.rows(lost, github(merged=[merged()]))["dark/T-1"], "merged_not_recorded", PM)
        fix = merged(base=self.profile.branches.production, head_branch="hotfix/dark")
        self.assertStuck(self.rows(STARTED, github(merged=[fix]))["dark/T-1"], "merged_not_recorded", "Release")

    def test_a_merge_github_does_not_show_is_never_claimed(self):
        row = self.ticket([*ASKED, verdict()])      # neither list has #7: both only go back so far
        self.assertStuck(row, "check_github", PM)
        self.assertIn("Check #7 on GitHub; its state is unknown", row["restart"])
        titled = pr(title="Take out the legacy banner", head_branch="t-1-banner")
        self.assertEqual(self.ticket(ASKED, titled)["step"], "waiting_review")
        self.assertEqual(self.ticket(ASKED, titled | {"title": "Take out dark", "base": "develop"})["step"], "waiting_review")

    def test_a_retest_is_a_review_until_its_result(self):
        again = event("review_requested", 50, ticket="T-1", pr=7, head=A, round=1, retest=True)
        events = [*ASKED, verdict(), again]
        row = self.ticket(events, pr())
        self.assertStuck(row, "waiting_review", "Reviewer")
        self.assertIn("retest #7", row["restart"])
        events.append(event("review_started", 45, pr=7, head=A))
        self.assertEqual((self.ticket(events, pr())["step"], self.ticket(events, pr())["stalled"]), ("in_review", False))
        self.assertStuck(self.ticket([*events, event("retested", 30, pr=7, head=A, base_sha=B)], pr()), "passed", PM)
        self.assertEqual(self.ticket([*events, verdict("FIX", 30)], pr())["step"], "fixing")

    def test_an_accepted_version_is_judged_against_the_call(self):
        events = [*ASKED, verdict("BLOCK"), event("architect_call", 90, ticket="T-1", call="accept_with_followup")]
        row = self.ticket(events, pr())
        self.assertStuck(row, "waiting_review", "Reviewer")
        self.assertIn("Record `review_requested`", row["restart"])
        events.append(event("review_requested", 80, ticket="T-1", pr=7, head=A, round=2))
        row = self.ticket(events, pr())
        self.assertStuck(row, "waiting_review", "Reviewer")
        self.assertIn("against the Architect's call", row["restart"])
        self.assertEqual(self.ticket([*events, verdict("PASS", 60)], pr())["step"], "passed")
        self.assertIn("Blocked card", self.ticket([*events, verdict("BLOCK", 60)], pr())["restart"])

    def test_a_set_up_ticket_is_the_release_bots(self):
        planned = [*PLANNED[:2], event("tickets_created", 280, tickets=["T-1", "T-2"], setup=["T-1"]), PLANNED[3]]
        row = self.ticket(planned)
        self.assertStuck(row, "not_started", PM)
        self.assertIn("Release", row["restart"])
        started = [*planned, event("ticket_started", 46, ticket="T-1", kind="setup", branch=None, dispatch=None)]
        row = self.ticket(started)
        self.assertStuck(row, "building", "Release")
        self.assertNotIn("Builder", row["restart"])
        self.assertEqual(self.ticket([*started, verdict("FIX", 50)], pr())["holder"], "Release")
        self.assertEqual(self.ticket([*started, verdict("BLOCK", 50), event("architect_call", 48, ticket="T-1", call="split")],
                                     pr())["holder"], "Release")
        self.assertEqual(self.ticket(started, pr(checks="failing", failed_versions=1))["holder"], "Release")
        rows = self.rows([*started, event("ticket_done", 30, ticket="T-1", by="release", note="Made")])
        self.assertEqual(rows["dark/T-1"]["step"], "merged")
        self.assertStuck(rows["dark/T-2"], "not_started", PM)

    def test_a_pull_request_closed_without_merging_is_built_again(self):
        row = self.ticket(ASKED, pr(open=False))
        self.assertStuck(row, "building", "Builder")
        self.assertIn("closed without merging", row["restart"])

    def test_a_pull_request_is_matched_by_ledger_branch_or_name(self):
        for fields in ({"title": "Dark", "head_branch": "t-1"}, {"head_branch": "x"}, {"title": "Dark", "head_branch": "me/t-1-dark"}):
            self.assertEqual(self.ticket(STARTED, pr(**fields))["step"], "waiting_review", fields)
        self.assertEqual(self.ticket(STARTED, pr(title="T-11: Other", head_branch="t-11"))["step"], "building")
        self.assertEqual(self.ticket(STARTED, pr(title="Take out dark", head_branch="t-1", base="develop"))["step"],
                         "waiting_review")      # it's the ticket's own branch, so an ordinary pull request

    def test_without_github_the_ledger_is_enough(self):
        rows = roll_call.roll_call([*ASKED, verdict("FIX")], None, [], self.profile, NOW)
        self.assertEqual(rows[1]["step"], "fixing")


class MainTicket(Case):
    def test_it_is_never_a_row_or_a_turn(self):
        created = event("tickets_created", 280, tickets=["T-1", "T-2"], parent="T-100")
        planned = [created if e["event"] == "tickets_created" else e for e in PLANNED]
        loose = pr(8, title="T-100: All of it", head_branch="t-100")
        for events in (planned, [*planned, event("ticket_started", 200, ticket="T-1", kind="build", branch="t-1")]):
            rows = self.rows(events, github(loose))
            self.assertEqual(set(rows), {"dark", "dark/T-1", "dark/T-2"})
            self.assertNotIn("T-100", json.dumps([roll_call.as_json(row) for row in rows.values()]))
        # All its work tickets merged: the idea is ready, whatever the main ticket is at.
        done = [created if e["event"] == "tickets_created" else e for e in DONE]
        done.append(event("ticket_cancelled", 85, ticket="T-2", reason="Not needed"))
        self.assertStuck(self.idea(done), "ready_for_staging", PM)


class OnlySetUp(Case):
    """An idea that was nothing but set-up work has nothing to put on staging."""
    PLAN = [*PLANNED[:2], event("tickets_created", 280, tickets=["T-1"], setup=["T-1"]), PLANNED[3],
            event("ticket_started", 200, ticket="T-1", kind="setup", branch=None, dispatch=None)]
    OVER = [*PLAN, event("ticket_done", 150, ticket="T-1", by="release", note="Made")]

    def test_it_is_finished_once_all_of_it_is_done(self):
        self.assertEqual(self.idea(self.PLAN)["step"], "building")
        row = self.idea(self.OVER)
        self.assertEqual((row["step"], row["finished"], row["stalled"], row["since"]),
                         ("finished", True, False, NOW - timedelta(minutes=150)))
        self.assertEqual(set(self.found), {"dark"})
        self.assertTrue(all(r["finished"] for r in self.rows(
            [*self.OVER, *(event("nudged", m, step="ready_for_staging", ticket=None) for m in (100, 70))]).values()))
        self.assertEqual(roll_call.roll_call(self.OVER, None, None, self.profile, NOW)[0]["step"], "finished")
        bug = [event("bug_accepted", 290), self.OVER[2], *self.OVER[4:]]
        self.assertEqual(self.idea(bug)["step"], "finished")
        two = [*self.PLAN[:2], event("tickets_created", 280, tickets=["T-1", "T-2"], setup=["T-1", "T-2"]), *self.OVER[3:]]
        self.assertEqual(self.idea(two)["step"], "building")
        self.assertEqual(self.idea([*two, event("ticket_cancelled", 90, ticket="T-2", reason="No")])["step"], "finished")

    def test_one_ticket_that_builds_something_is_judged_as_before(self):
        both = [*PLANNED[:2], event("tickets_created", 280, tickets=["T-1", "T-2"], setup=["T-2"]), PLANNED[3]]
        done = event("ticket_done", 85, ticket="T-2", by="release", note="Made")
        self.assertEqual(self.idea([*both, done])["step"], "building")
        self.assertStuck(self.ticket([*both, done]), "not_started", PM)
        self.assertStuck(self.idea([*both, *DONE[4:], done]), "ready_for_staging", PM)

    def test_set_up_work_with_a_pull_request_goes_to_staging(self):
        self.assertStuck(self.idea([*self.PLAN, *DONE[5:]]), "ready_for_staging", PM)
        self.assertStuck(self.idea([*self.OVER, event("review_requested", 100, ticket=None, pr=8, head=B)]), "ready_for_staging", PM)
        self.assertEqual(self.idea(self.OVER, pr(8, title="Dark", head_branch="feature/dark", base="develop"))["step"],
                         "ready_for_staging")
        self.assertEqual(self.idea(self.OVER, pr())["step"], "ready_for_staging")
        self.assertStuck(self.idea([*self.OVER, event("staged", 100, pr=8, sha=C)]), "on_staging", "Monitor")

    def test_a_card_that_waits_still_shows(self):
        for fields in ({}, {"ticket": "T-1"}):
            sent = event("card_sent", 100, card="question-1", kind="question", title="Which plan?", by=PM, **fields)
            row = self.idea([*self.OVER, sent])
            self.assertEqual((row["finished"], row["holder"], row["wait"]), (False, "the owner", "waiting for the owner: Which plan?"))
            self.assertNotIn("staging, record", row["restart"])
            self.assertTrue(self.idea([*self.OVER, sent, event("card_closed", 90, card="question-1", reason="Not needed")])["finished"])
        old = event("card_sent", 60 * 30, card="blocked-1", kind="blocked", title="No account", by=PM)
        self.assertStuck(self.idea([old, *self.OVER]), "building", PM)     # asked over a day ago: somebody reminds them

    def test_an_answer_nobody_acted_on_still_shows(self):
        for fields, name in (({}, "dark"), ({"ticket": "T-1"}, "dark/T-1")):
            answered = [*self.OVER, event("card_sent", 100, card="question-1", kind="question", title="Which plan?", by=PM, **fields),
                        event("card_answered", 90, card="question-1", answer="The big one")]
            rows = self.rows(answered)
            self.assertStuck(rows[name], ledger.ANSWERED, PO, PO)
            self.assertEqual([r["id"] for r in rows.values() if r["stalled"]], [name])
            acted = [*answered, event("ticket_done", 80, ticket="T-1", by="release", note="Changed")]
            self.assertTrue(all(r["finished"] for r in self.rows(acted).values()))

    def test_a_new_ticket_opens_it_again(self):
        for setup in ([], ["T-2"]):
            again = [*self.OVER, event("tickets_created", 60, tickets=["T-2"], setup=setup)]
            self.assertEqual(self.idea(again)["step"], "building")
            self.assertStuck(self.found["dark/T-2"], "not_started", PM)
        self.assertEqual(self.idea([*again, event("ticket_done", 50, ticket="T-2", by="release", note="Made")])["step"], "finished")

    def test_a_new_plan_without_tickets_is_chased(self):
        late = event("ticket_done", 40, ticket="T-1", by="release", note="Again")
        for plan in ([event("next_milestone", 60)], [event("design_reopened", 70), event("g1_approved", 60)]):
            approved = [*self.OVER, *plan, event("g2_approved", 50)]
            row = self.idea(approved)
            self.assertStuck(row, "building", PM)
            self.assertIn("has no tickets. Ask the Architect", row["restart"])
            quick = event("tickets_created", 45, tickets=["T-9"], quick_fix=True)
            self.assertIn("no tickets", self.idea([*approved, quick, event("ticket_cancelled", 44, ticket="T-9", reason="No")])["restart"])
            made = [*approved, event("tickets_created", 45, tickets=["T-2"], setup=["T-2"])]
            self.assertEqual(self.idea(made)["wait"], "see its tickets")
            self.assertTrue(self.idea([*made, late | {"ticket": "T-2"}])["finished"])
        # What was left of the last milestone says nothing about the next one. A ticket the changed plan kept does.
        two = [*self.PLAN[:2], event("tickets_created", 280, tickets=["T-1", "T-2"], setup=["T-1", "T-2"]), *self.OVER[3:]]
        for start, over in (("next_milestone", False), ("design_reopened", True)):
            self.assertEqual(self.idea([*two, event(start, 60), event("g2_approved", 50), late | {"ticket": "T-2"}])["finished"], over)

    def test_a_cancelled_piece_that_nothing_replaced_is_chased(self):
        both = [*PLANNED[:2], event("tickets_created", 280, tickets=["T-1", "T-2"], setup=["T-1"]), *self.OVER[3:]]
        gone = event("ticket_cancelled", 90, ticket="T-2", reason="Not needed")
        asked = event("review_requested", 120, ticket="T-2", pr=7, head=A, round=1)
        for events in ([*both, gone], [*both, asked, gone]):
            row = self.idea(events)
            self.assertStuck(row, "building", PM)
            self.assertIn("nothing took its place. Ask the Architect", row["restart"])
        self.assertEqual(self.idea([*both, gone, event("dropped", 80, stage="build")])["step"], "dropped")
        again = event("tickets_created", 80, tickets=["T-3"], setup=["T-3"])
        done = event("ticket_done", 70, ticket="T-3", by="release", note="Made")
        # A later ticket about something else replaces nothing, until somebody says that it does.
        row = self.idea([*both, gone, again, done])
        self.assertStuck(row, "building", PM)
        self.assertIn('`ticket_cancelled` for the old one again, with the reason "replaced by <KEY>"', row["restart"])
        named = gone | {"ts": at(60), "reason": "replaced by T-3"}
        self.assertTrue(self.idea([*both, gone, again, done, named])["finished"])
        busy = [*both[:-1], gone, again, both[-1], done]        # it was cancelled while the set-up work still ran
        self.assertStuck(self.idea(busy), "building", PM)
        self.assertTrue(self.idea([*busy, named])["finished"])
        for follow, over in (("T-3", True), ("T-9", False), (None, False)):
            call = event("architect_call", 95, ticket="T-2", call="drop", followup=follow)
            self.assertEqual(self.idea([*both, call, again, done])["finished"], over, follow)
        # A plan that was approved without it settles it as well.
        self.assertTrue(self.idea([*both, gone, again, event("g2_approved", 75), done])["finished"])
        self.assertFalse(self.idea([*both, event("g2_approved", 95), gone, again, done])["finished"])
        # The Architect's replacement is written before the old one is closed.
        for reason, over in (("replaced by T-3", True), ("Not needed", False), ("replaced by T-33", False)):
            self.assertEqual(self.idea([*both, again, done, gone | {"ts": at(60), "reason": reason}])["finished"], over, reason)

    def test_any_pull_request_into_its_branch_counts(self):
        loose = {"title": "Small things", "head_branch": "small-things"}
        self.assertEqual(self.idea(self.OVER, pr(8, **loose))["step"], "ready_for_staging")
        self.assertEqual(self.rows(self.OVER, github(merged=[merged(8, **loose)]))["dark"]["step"], "ready_for_staging")
        for other in (pr(8, **loose, open=False), pr(8, **loose, base="feature/other")):
            self.assertTrue(self.idea(self.OVER, other)["finished"])

    def test_an_idea_that_was_live_is_live_again(self):
        live = [*RELEASED, event("all_clear", 60, env="production", sha=B), event("live_announced", 59)]
        new = [event("tickets_created", 50, tickets=["T-5"], setup=["T-5"])]
        done = event("ticket_done", 40, ticket="T-5", by="release", note="Made")
        self.assertEqual(self.idea([*live, *new])["step"], "building")
        for before in (new, [event("bug_accepted", 55), *new]):
            self.assertEqual(self.idea([*live, *before, done])["step"], "live")
        old = merged(6, title="Old", head_branch="old", merged_at=at(120))
        self.assertEqual(self.rows([*live, *new, done], github(merged=[old]))["dark"]["step"], "live")
        # Its watch and its announcement aren't forgotten.
        self.assertEqual(self.idea([*RELEASED, *new, done])["step"], "released")
        self.assertStuck(self.idea([*live[:-1], *new, done]), "announcing", PM)
        # Whatever was merged since, or came too late for that version, still has to go to staging. So does an undone one.
        built = event("merged", 45, pr=12, head=C, into="feature/dark")
        self.assertStuck(self.idea([*live, *new, built, done]), "ready_for_staging", PM)
        late = [event("ticket_started", 78, ticket="T-4", kind="build", branch="t-4"),
                event("merged", 75, ticket="T-4", pr=11, head=C, into="feature/dark")]
        self.assertStuck(self.idea([*STAGED, *late, *live[len(STAGED):], *new, done]), "ready_for_staging", PM)
        undone = event("rolled_back", 55, env="production", **{"from": B, "to": C}, reason="Broken")
        self.assertStuck(self.idea([*live, undone, *new, done]), "ready_for_staging", PM)

    def test_what_else_is_said_about_the_idea_counts(self):
        self.assertEqual(self.idea([*self.OVER, event("cancel_requested", 60, reason="No")])["step"], "cancelling")
        self.assertEqual(self.idea([*self.OVER, event("design_reopened", 60)])["step"], "designing")
        more = [event("g2_approved", 270, milestone="M1") if e["event"] == "g2_approved" else e for e in self.OVER]
        self.assertStuck(self.idea(more), "next_milestone", PO, PO)      # a first milestone of only set-up work


class Workers(Case):
    def test_dead_unknown_and_missing_workers_are_told_apart(self):
        dead = self.ticket(STARTED, workers=[worker("exited")])
        self.assertTrue(dead["stalled"])
        self.assertIn("dispatch:ctx_1", dead["restart"])
        self.assertIn("--retry-of ctx_1", dead["restart"])
        unknown = self.ticket(STARTED, workers=[worker("unverifiable")])
        self.assertIn("Don't stop it or start another", unknown["restart"])
        self.assertNotIn("--retry-of", unknown["restart"])
        gone = self.ticket(STARTED)
        self.assertIn("No worker is on it", gone["restart"])
        self.assertEqual(len({roll_call.describe(row, NOW) for row in (dead, unknown, gone)}), 3)

    def test_a_running_worker_is_left_alone_for_two_hours(self):
        def started(minutes):
            return [*PLANNED, event("ticket_started", minutes, ticket="T-1", kind="build", dispatch="ctx_1")]
        for liveness in ("live", "unverifiable"):
            self.assertFalse(self.ticket(started(119), workers=[worker(liveness)])["stalled"])
            self.assertTrue(self.ticket(started(121), workers=[worker(liveness)])["stalled"])
        self.assertTrue(self.ticket(started(119), workers=[worker("exited")])["stalled"])

    def test_found_by_dispatch_else_by_worktree(self):
        events = [*PLANNED, event("ticket_started", 60, ticket="T-1", kind="build", dispatch="ctx_1")]
        for one, found in ((worker(names=[]), True), (worker(dispatch="ctx_9"), True),
                           (worker(dispatch="ctx_9", names=["t-11"]), False),
                           (worker(dispatch="ctx_9", bot="Reviewer"), False)):
            self.assertEqual(self.ticket(events, workers=[one])["moving"], found, one)

    def test_a_running_worker_counts_before_a_dead_one(self):
        events = [*PLANNED, event("ticket_started", 60, ticket="T-1", kind="build", dispatch="ctx_1")]
        both = [worker("exited"), worker("live", "ctx_2")]
        self.assertTrue(self.ticket(events, workers=both)["moving"])

    def test_a_worker_nobody_recorded_still_counts(self):
        row = self.ticket([*PLANNED[:3], event("g2_approved", 60)], workers=[worker(dispatch="ctx_5")])
        self.assertEqual((row["step"], row["moving"]), ("building", True))

    def test_an_idle_worker_that_never_got_the_verdict_is_a_stall(self):
        events = [*ASKED, verdict("FIX", 60)]
        self.assertTrue(self.ticket(events, pr(), workers=[worker(working=False)])["stalled"])
        self.assertFalse(self.ticket(events, pr(), workers=[worker(working=True)])["stalled"])
        took = event("ticket_started", 50, ticket="T-1", kind="fix", dispatch="ctx_2")
        self.assertFalse(self.ticket([*events, took], pr(), workers=[worker(dispatch="ctx_2", working=False)])["stalled"])

    def test_a_builder_kept_open_does_not_hide_a_lost_review_request(self):
        self.assertTrue(self.ticket(ASKED, pr(), workers=[worker()])["stalled"])

    def test_reading_orcas_answer(self):
        def one(place, verdict, activity="unknown"):
            return {"dispatchId": place, "projection": {"workspace": {"id": place}, "liveness": {"verdict": verdict},
                                                        "stage": {"activity": activity}}}
        spaces = [{"worktreeId": "r::/p", "repoId": "r", "isMainWorktree": True, "path": "/p"},
                  {"worktreeId": "r::/w/t-1", "repoId": "r", "path": "/w/t-1", "branch": "refs/heads/me/t-1"}]
        here, other, main, odd = roll_call.workers_here(
            [one("r::/w/t-1", "live", "working"), one("q::/w/t-1", "exited"), one("r::/p", "live"),
             {"dispatchId": "z"}], spaces, Path("/p"))
        self.assertEqual((here["liveness"], here["working"], here["names"]), ("live", True, ["t-1", "refs/heads/me/t-1"]))
        self.assertEqual((other["names"], main["names"]), ([], []))
        self.assertEqual(odd["liveness"], "unverifiable")


class NotAStall(Case):
    def test_something_recorded_lately(self):
        for minutes, stalled in ((19, False), (21, True)):
            events = [*ASKED, verdict("PASS", minutes)]
            self.assertEqual(self.ticket(events, pr())["stalled"], stalled)
        self.assertFalse(self.ticket([*ASKED, verdict("PASS", 21)], pr(), profile=profile(
            limits=BASE["limits"] | {"stall_minutes": 40}))["stalled"])

    def test_a_nudge_counts_as_activity(self):
        self.assertFalse(self.ticket([*ASKED, event("nudged", 5, ticket="T-1", step="waiting_review")], pr())["stalled"])

    def test_a_review_has_an_hour_or_a_running_helper(self):
        def review(minutes, *workers):
            return self.ticket([*ASKED, event("review_started", minutes, pr=7, head=A)], pr(), workers=workers)["stalled"]
        self.assertFalse(review(59))
        self.assertTrue(review(61))
        self.assertFalse(review(61, worker(dispatch="x", names=["pr-7-aaaaaaa"], bot="Reviewer")))
        self.assertTrue(review(61, worker(dispatch="x", names=["pr-77-aaaaaaa"], bot="Reviewer")))
        self.assertFalse(review(61, worker(dispatch="x", names=["review-7-second"], bot="Reviewer")))
        self.assertTrue(review(61, worker(dispatch="x", names=["review-77-second"], bot="Reviewer")))
        self.assertTrue(review(61, worker("exited", "x", names=["pr-7-aaaaaaa"], bot="Reviewer")))

    def test_waiting_for_the_owner(self):
        blocked = event("card_sent", 60, card="blocked-1", kind="blocked", ticket="T-1", title="Pick sites")
        row = self.ticket([*STARTED, blocked])
        self.assertEqual((row["holder"], row["stalled"]), ("the owner", False))
        self.assertIn("Pick sites", row["wait"])
        try_it = event("card_sent", 60, card="try-1", kind="try", title="Try it")
        self.assertFalse(self.idea([*STAGED, try_it])["stalled"])
        news = event("card_sent", 60, card="incident-1", kind="incident", title="Down")
        self.assertTrue(self.idea([*STAGED, news])["stalled"])

    def test_tickets_wait_their_turn(self):
        events = [PLANNED[0], PLANNED[1], event("tickets_created", 280, tickets=["T-1", "T-2", "T-3"]), PLANNED[3]]
        rows = self.rows(events)
        self.assertEqual([rows[f"dark/T-{n}"]["stalled"] for n in (1, 2, 3)], [True, False, False])
        rows = self.rows([*events, STARTED[-1]])
        self.assertEqual([rows[f"dark/T-{n}"]["stalled"] for n in (1, 2, 3)], [True, False, False])
        blocked = event("card_sent", 60, card="blocked-1", kind="blocked", ticket="T-1", title="Pick sites")
        export = event("tickets_created", 200, design="export", tickets=["T-9"])
        rows = self.rows([*events, export, STARTED[-1], blocked])       # they may need it, another idea doesn't
        self.assertEqual([rows[f"dark/T-{n}"]["stalled"] for n in (1, 2, 3)], [False, False, False])
        self.assertIn("T-1, which waits for the owner", rows["dark/T-2"]["wait"])
        self.assertTrue(rows["export/T-9"]["stalled"])
        rows = self.rows([*events, STARTED[-1], blocked], now=NOW + timedelta(hours=24))
        self.assertEqual([rows[f"dark/T-{n}"]["stalled"] for n in (1, 2, 3)], [False, True, False])
        self.assertIn("T-1 has waited for the owner", rows["dark/T-2"]["restart"])
        merge = [event("review_requested", 50, ticket="T-1", pr=7, head=A), event("merged", 10, pr=7, head=A, into="f")]
        self.assertFalse(self.rows([*events, *merge])["dark/T-2"]["stalled"])       # its turn has only just come

    def test_a_quick_fix_waits_for_no_other_ticket(self):
        fix = event("tickets_created", 60, design="signin", tickets=["T-9"], quick_fix=True)
        busy = event("review_started", 5, pr=7, head=A)
        rows = self.rows([*ASKED, fix, busy], github(pr()))
        self.assertTrue(rows["signin/T-9"]["stalled"])
        self.assertIn("quick fix", rows["signin/T-9"]["restart"])
        rows = self.rows([*PLANNED, fix])
        self.assertTrue(rows["signin/T-9"]["stalled"])
        self.assertIn("after T-9", rows["dark/T-1"]["wait"])

    def test_a_worker_that_is_gone_is_not_moving_because_the_crew_started(self):
        events = [*STARTED, event("crew_state", 5, design=None, state="working")]
        self.assertTrue(self.ticket(events)["stalled"])
        self.assertTrue(self.ticket(events, workers=[worker("exited")])["stalled"])
        self.assertFalse(self.ticket(events, workers=[worker()])["stalled"])

    def test_designing_and_planning_have_45_minutes(self):
        for before, kind in (([], "idea_started"), (PLANNED[:1], "g1_approved"), (PLANNED[:1], "bug_accepted")):
            for minutes, stalled in ((44, False), (46, True)):
                self.assertEqual(self.idea([*before, event(kind, minutes)])["stalled"], stalled)

    def test_an_open_incident_holds_a_release_and_is_chased_itself(self):
        opened = event("incident_opened", 60, design=None, incident="i1", severity="P1", env="production", sha=B)
        rows = self.rows([*APPROVED, opened])
        self.assertFalse(rows["dark"]["stalled"])
        self.assertStuck(rows["incident/i1"], "incident", "Monitor")
        fix = event("tickets_created", 50, design="signin", tickets=["T-9"], quick_fix=True)
        self.assertTrue(self.rows([*APPROVED, opened, fix])["incident/i1"]["stalled"])      # it may be for another one
        for one, its_fix in ((opened | {"design": "signin"}, fix), (opened, fix | {"incident": "i1"})):
            rows = self.rows([*APPROVED, one, its_fix])
            self.assertFalse(rows["incident/i1"]["stalled"])        # its quick fix is what's stuck
            self.assertTrue(rows["signin/T-9"]["stalled"])
            stopped = event("ticket_cancelled", 45, design="signin", ticket="T-9", reason="Not needed")
            self.assertTrue(self.rows([*APPROVED, one, its_fix, stopped])["incident/i1"]["stalled"])
        closed = event("incident_closed", 40, design=None, incident="i1", resolution="other")
        rows = self.rows([*APPROVED, opened, closed])
        self.assertNotIn("incident/i1", rows)
        self.assertTrue(rows["dark"]["stalled"])
        going = event("merged", 60, pr=9, head=B, into=self.profile.branches.production)
        self.assertTrue(self.rows([*APPROVED, going, opened])["dark"]["stalled"])       # half a release is never left

    def test_wait_on_a_quick_fix_is_asked_again_after_two_hours(self):
        fix = pr(base=self.profile.branches.production, head_branch="hotfix/dark")
        def said(minutes):
            return self.ticket([*ASKED, verdict("PASS", 145), event("card_sent", 140, card="q", kind="quick-fix", ticket="T-1", title="Fix"),
                                event("card_answered", minutes, card="q", answer="Wait")], fix)
        self.assertFalse(said(119)["stalled"])
        self.assertStuck(said(121), "passed", PM)
        self.assertIn("Quick fix card", said(121)["restart"])

    def test_the_staging_slot_is_taken(self):
        other = [event("staged", 120, design="export", pr=5, sha=B)]
        self.assertStuck(self.idea(DONE), "ready_for_staging", PM)
        row = self.idea([*DONE, *other])
        self.assertFalse(row["stalled"])
        self.assertIn("export", row["wait"])
        approved = [*DONE, *other, event("g3_approved", 50, design="export")]
        self.assertIn("export", self.idea(approved)["wait"])        # until its release is merged
        self.assertFalse(self.idea([*approved, event("merged", 5, design="export", pr=6, head=B, into="main")])["stalled"])
        self.assertTrue(self.idea([*approved, event("merged", 40, design="export", pr=6, head=B, into="main")])["stalled"])
        for settings in (profile(), profile(**LIVE, release={"releases_paused": True})):    # nothing to wait for
            self.assertTrue(self.idea(approved, profile=settings)["stalled"])
        tweak = pr(base="develop")
        self.assertFalse(self.ticket([*ASKED, verdict(), *other], tweak)["stalled"])

    def test_the_slot_is_the_same_as_the_policys(self):
        """Every pair of designs, in every state: a bot is never sent to do what is refused, or left out of what isn't."""
        def there(slug, *kinds):
            lines = {"staged": event("staged", 120, design=slug, pr=5, sha=B), "g3": event("g3_approved", 110, design=slug),
                     "live": event("released", 108, design=slug, pr=6, sha=A, designs=[slug]),
                     "undone": event("rolled_back", 106, design=slug, env="production", **{"from": A, "to": C}),
                     "again": event("g3_approved", 104, design=slug), "cancel": event("cancel_requested", 102, design=slug),
                     "late": event("g3_approved", 100, design=slug), "next": event("next_milestone", 99, design=slug),
                     "reopened": event("design_reopened", 98, design=slug, reason="Bigger"),
                     "broke": event("rolled_back", 98, design=slug, env="staging", **{"from": B, "to": C}),
                     "new": event("staged", 97, design=slug, pr=12, sha=C), "ok": event("g3_approved", 96, design=slug)}
            return [lines[kind] for kind in kinds]
        states = [(), ("staged",), ("staged", "g3"), ("staged", "cancel"), ("staged", "cancel", "late")]
        states += [("staged", "g3", "live", "undone", *more) for more in ((), ("again",), ("cancel",), ("cancel", "late"))]
        states += [("staged", "g3", "next", *more) for more in ((), ("reopened",), ("broke",), ("new",), ("new", "ok"))]
        states += [("staged", "g3", "broke", "next"), ("staged", "reopened", "g3", "next"), ("staged", "cancel", "g3", "next")]
        states += [("staged", "next"), ("staged", "g3", "live", "next"), ("staged", "g3", "live", "undone", "next")]
        settings = (profile(**LIVE), profile(), profile(**LIVE, release={"releases_paused": True}))
        for mine, other, chosen in itertools.product((s for s in states if "cancel" not in s), states, settings):
            events = [event("idea_started", 200), *there("dark", *mine), *there("export", *other)]
            shipping = snapshot.shipping_designs(events, "main")
            facts = {slug: cc.Design(**d, shipping=slug in shipping) for slug, d in snapshot.design_states(events).items()}
            refused = cc._staging_slot_reasons(chosen, mock.Mock(designs=facts), mock.Mock(design="dark"), "develop")
            call = roll_call.RollCall(events, None, None, chosen, NOW)
            with self.subTest(mine=mine, other=other):
                self.assertEqual(bool(call.staging_taken(call.ideas["dark"])), bool(refused))

    def test_an_approved_part_lets_the_next_feature_go(self):
        """In an app that isn't online: one feature's part is approved, and another feature is ready."""
        def other(name, minutes, /, **fields):
            return event(name, minutes, design="export", **fields)
        offline = {"profile": profile()}
        events = [*DONE, other("g2_approved", 130, milestone="One"), other("staged", 120, pr=5, sha=B)]
        self.assertIn("export", self.idea(events, **offline)["wait"])
        events += [other("g3_approved", 60), other("next_milestone", 59)]
        self.assertStuck(self.idea(events, **offline), "ready_for_staging", PM)
        self.assertIn("export", self.idea(events)["wait"])      # online it waits for the release
        # The next part waits in its turn, goes once this one has its OK, and then takes the place itself.
        events += [other("tickets_created", 58, tickets=["T-5"]), other("g2_approved", 57, milestone="Two", last=True),
                   other("ticket_started", 56, ticket="T-5", kind="build", branch="t-5", dispatch="ctx_5"),
                   other("merged", 50, ticket="T-5", pr=15, head=B, into="feature/export"), event("staged", 48, pr=8, sha=C)]
        self.assertIn("dark", self.rows(events, **offline)["export"]["wait"])
        events.append(event("g3_approved", 45))
        self.assertStuck(self.rows(events, **offline)["export"], "ready_for_staging", PM)
        call = roll_call.RollCall([*events, other("staged", 40, pr=16, sha=C)], None, None, profile(), NOW)
        self.assertEqual(call.staging_taken(roll_call.Idea("search")), "export is on staging first")
        self.assertEqual(call.idea(call.ideas["export"], [])["step"], "on_staging")

    def test_a_release_waits_for_what_it_would_take_along(self):
        """Releases were paused, so the next feature went to staging, and then they were resumed."""
        other = event("staged", 60, design="export", pr=12, sha=B)
        row = self.idea([*APPROVED, other])
        self.assertFalse(row["stalled"])
        self.assertIn("export", row["wait"])
        self.assertStuck(self.idea([*APPROVED, other, event("g3_approved", 55, design="export")]), "approved", "Release")
        # Merged as another design's release: it's on its way, so what came to staging later doesn't matter.
        login = [event("staged", 75, design="login", pr=11, sha=B), event("g3_approved", 70, design="login")]
        merge = event("merged", 65, design="login", pr=9, head=B, into="main")
        self.assertStuck(self.idea([*APPROVED, *login, merge, other]), "approved", "Release")

    def test_the_crew_is_not_working(self):
        for state in ("stopped", "wrapping_up"):
            rows = self.rows([*ASKED, event("crew_state", 60, state=state)], github(pr()))
            self.assertFalse(any(row["stalled"] for row in rows.values()))
        rows = self.rows(ASKED, github(pr()), profile=profile(paused=True))
        self.assertFalse(any(row["stalled"] for row in rows.values()))

    def test_starting_up_gives_everything_a_moment(self):
        self.assertFalse(self.ticket([*ASKED, event("crew_state", 5, design=None, state="working")], pr())["stalled"])

    def test_releases_are_paused(self):
        paused = profile(**LIVE, release={"releases_paused": True})
        self.assertFalse(self.idea(APPROVED, profile=paused)["stalled"])


class FreePlaces(Case):
    """D-113. A ticket doesn't wait its turn while a builder place is free for it."""
    EVENTS = [PLANNED[0], PLANNED[1], event("tickets_created", 280, tickets=["T-1", "T-2", "T-3"]), PLANNED[3], STARTED[-1]]
    AFTER = {("dark", "T-1"): (), ("dark", "T-2"): (), ("dark", "T-3"): ("T-2",)}
    profile = profile(**LIVE, limits=BASE["limits"] | {"max_builders": 3, "max_open_prs": 4})

    def room(self, builders=1, after=None, known=True):
        tickets = {f"T-{n}": cc.Ticket(0, 0, False, design="dark") for n in (1, 2, 3)}
        status = cc.Snapshot(NOW, None, {"claude": 1, "codex": 1}, builders, 0, tickets, crew_state="working",
                             plan_usage_read_at={"claude": NOW, "codex": NOW})
        return lambda: (status, self.AFTER if after is None else after) if known else (None, None)

    def look(self, events=None, room=None, minutes=30, free=True, **fields):
        """Rows at a look, when T-2 was first seen with a free place `minutes` ago."""
        events = self.EVENTS if events is None else events
        seen = {"checked": at(5), "crew": 0, "free": {"dark/T-2": {"first": at(minutes)}}} if free else None
        rows = roll_call.roll_call(events, github(), [worker()], fields.get("profile", self.profile), NOW, seen,
                                   room or self.room())
        return {row["ticket"]: row for row in rows if row["ticket"]}

    def test_a_free_place_and_a_ready_ticket(self):
        rows = self.look()
        self.assertStuck(rows["T-2"], "not_started", PM)
        self.assertIn("A place is free", rows["T-2"]["restart"])
        self.assertIn("after T-1", rows["T-3"]["wait"])

    def test_a_place_free_for_a_few_minutes_is_no_alarm(self):
        for rows in (self.look(minutes=5), self.look(free=False)):
            self.assertFalse(rows["T-2"]["stalled"])
            self.assertIn("after T-1", rows["T-2"]["wait"])
            self.assertIsNotNone(rows["T-2"]["free_since"])

    def test_a_nudge_waits_again(self):
        events = [*self.EVENTS, event("nudged", 5, ticket="T-2", step="not_started")]
        self.assertFalse(self.look(events)["T-2"]["stalled"])

    def test_other_work_does_not_start_the_wait_again(self):
        events = [*self.EVENTS, event("review_requested", 1, ticket="T-1", pr=7, head=A, round=1)]
        self.assertTrue(self.look(events)["T-2"]["stalled"])

    def assertWaits(self, rows, key="T-2"):
        self.assertFalse(rows[key]["stalled"])
        self.assertIsNone(rows[key]["free_since"])
        self.assertIn("after T-1", rows[key]["wait"])

    def test_no_place(self):
        self.assertWaits(self.look(room=self.room(builders=self.profile.max_builders)))

    def test_a_dependency_that_is_not_merged(self):
        self.assertWaits(self.look(room=self.room(after=self.AFTER | {("dark", "T-2"): ("T-1",)})))

    def test_unknown(self):
        self.assertFalse(self.look(room=self.room(known=False), free=False)["T-2"]["free_since"])
        for room in (self.room(after={}), self.room(after={("dark", "T-2"): ("T-99",)})):
            self.assertWaits(self.look(room=room))

    def test_on_hold(self):
        held = event("hold_started", 60, hold="h1", tickets=["T-2"], reason="New sign-in", until=at(-60), by=PM)
        row = self.look([*self.EVENTS, held])["T-2"]
        self.assertFalse(row["stalled"])
        self.assertIn("on hold", row["wait"])

    def marked(self, **marks):
        return [*self.EVENTS, *(event("ticket_marked", 250, ticket=key.replace("_", "-"), screen=mark, by="architect")
                                for key, mark in marks.items())]

    def test_the_screen_rule(self):
        self.assertWaits(self.look(self.marked(T_1="yes", T_2="yes", T_3="no")))
        self.assertTrue(self.look(self.marked(T_1="no", T_2="yes", T_3="no"))["T-2"]["stalled"])
        self.assertWaits(self.look(self.marked(T_1="no")))          # unmarked, where the app marks its tickets

    def test_a_place_is_kept_for_a_screen_ticket(self):
        events = self.marked(T_1="no", T_2="no", T_3="yes")
        self.assertWaits(self.look(events, self.room(builders=self.profile.max_builders - 1)))
        self.assertTrue(self.look(self.marked(T_1="no", T_2="no", T_3="no"),
                                  self.room(builders=self.profile.max_builders - 1))["T-2"]["stalled"])

    def test_as_many_as_there_are_places(self):
        after = dict.fromkeys(self.AFTER, ())
        one = self.room(builders=self.profile.max_builders - 1, after=after)
        rows = self.look(room=one)
        self.assertTrue(rows["T-2"]["stalled"])
        self.assertIsNone(rows["T-3"]["free_since"])

    def test_the_first_look_is_remembered(self):
        rows = self.look(free=False)
        kept = roll_call.remember(list(rows.values()), None, NOW)
        self.assertEqual(kept["free"]["dark/T-2"], {"first": NOW.isoformat()})

    def needs_other(self, *lines, after=()):
        """T-2 depends on O-1 of another idea, whose history is `lines`. `after`: lines after this idea began."""
        made = event("tickets_created", 260, design="other", tickets=["O-1"])
        events = [*self.EVENTS[:-1], made, *lines, self.EVENTS[-1], *after]
        return self.look(events, self.room(after=self.AFTER | {("dark", "T-2"): ("O-1",)}))

    def merged(self, into, minutes=250):
        return event("merged", minutes, design="other", ticket="O-1", pr=5, head=B, into=into)

    STAGED = event("staged", 240, design="other", pr=6, sha=C)

    def test_another_ideas_work_counts_once_it_is_in_the_starting_code(self):
        into_feature = self.merged("feature/other")
        self.assertTrue(self.needs_other(into_feature, self.STAGED)["T-2"]["stalled"])
        self.assertTrue(self.needs_other(self.merged("develop"))["T-2"]["stalled"])
        self.assertWaits(self.needs_other(into_feature))
        # Staged only after this idea's branch was made.
        self.assertWaits(self.needs_other(into_feature, after=[self.STAGED]))

    def test_another_ideas_work_that_was_taken_away(self):
        there = (self.merged("feature/other"), self.STAGED)
        for gone in (event("dropped", 230, design="other", pr=None, stage="build"),
                     event("cancel_requested", 230, design="other", reason="No"),
                     event("rolled_back", 230, design="other", env="production", **{"from": A, "to": C})):
            self.assertWaits(self.needs_other(*there, gone))

    def test_a_failed_reading_does_not_start_the_wait_again(self):
        rows = self.look(room=self.room(known=False))
        self.assertFalse(rows["T-2"]["stalled"])
        self.assertEqual(rows["T-2"]["free_since"], NOW - timedelta(minutes=30))
        seen = {"checked": at(20), "crew": 0, "free": {"dark/T-2": {"first": at(30)}}}     # one look was missed
        rows = roll_call.roll_call(self.EVENTS, github(), [worker()], self.profile, NOW, seen, self.room())
        self.assertTrue(next(r for r in rows if r["ticket"] == "T-2")["stalled"])

    def test_no_builder_while_the_computer_is_too_busy(self):
        status, _ = self.room()()
        with mock.patch.object(snapshot, "collect"), mock.patch.object(cc, "parse_snapshot", return_value=status), \
                mock.patch.object(snapshot, "read_dependencies", return_value={}):
            read = roll_call.room_for(PM, self.profile, Path("a/b/ledger.jsonl"), NOW)
            for busy, known in ((0.0, True), (roll_call.heavy_run.BUSY, False)):
                with mock.patch.object(roll_call.heavy_run, "load", return_value=busy):
                    self.assertEqual(read()[0] is not None, known)
        self.assertIn("so the roll call doesn't ask for them", (ROOT / "bots" / "project-manager" / "SOUL.md").read_text())

    def test_the_tables_of_later_milestones(self):
        table = "| Key | Title | Depends on |\n|---|---|---|\n| T-{} | Work | — |\n"
        text = "".join((f"## Tickets\n{table.format(1)}", f"## Milestone two\n### Tickets of milestone two\n{table.format(2)}",
                        f"## Part 3\n### Tickets\n{table.format(3)}", f"### Risks\n{table.format(4)}"))
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "plans").mkdir()
            (Path(folder) / "plans" / "dark.md").write_text(text)
            self.assertEqual(sorted(key for _, key in snapshot.read_dependencies(folder)), ["T-1", "T-2", "T-3"])
        self.assertEqual([row["key"] for row in snapshot.ticket_table(text)], ["T-1"])

    def test_the_plan_says_what_a_ticket_depends_on(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "plans").mkdir()
            rows = "".join(f"| T-{n} | Work | {cell} |\n" for n, cell in
                           enumerate(("—", "T-1", "T-1, T-2", "Settings page", "", "T-1 (the API only)"), 1))
            (Path(folder) / "plans" / "dark.md").write_text(f"## Tickets\n| Key | Title | Depends on |\n|---|---|---|\n{rows}")
            self.assertEqual(snapshot.read_dependencies(folder),
                             {("dark", "T-1"): (), ("dark", "T-2"): ("T-1",), ("dark", "T-3"): ("T-1", "T-2")})


class Nudges(Case):
    def nudge(self, minutes, step="waiting_review", ticket="T-1"):
        return event("nudged", minutes, ticket=ticket, step=step, to="Reviewer")

    def test_after_two_it_needs_the_owner(self):
        once = [*ASKED, self.nudge(100)]
        self.assertFalse(self.ticket(once, pr())["needs_owner"])
        row = self.ticket([*once, self.nudge(60)], pr())
        self.assertTrue(row["stalled"] and row["needs_owner"])
        self.assertIn("Needs the owner", roll_call.describe(row, NOW))

    def test_asking_again_is_not_progress_but_a_new_version_is(self):
        again = event("review_requested", 99, ticket="T-1", pr=7, head=A, round=1)
        self.assertTrue(self.ticket([*ASKED, self.nudge(100), again, self.nudge(60)], pr())["needs_owner"])
        new = event("review_requested", 50, ticket="T-1", pr=7, head=B, round=2)
        self.assertFalse(self.ticket([*ASKED, self.nudge(100), self.nudge(60), new], pr(head_sha=B))["needs_owner"])

    def test_only_nudges_for_this_step_and_ticket_count(self):
        for nudge in (self.nudge(60, step="building"), self.nudge(60, ticket="T-2"), self.nudge(60, ticket=None)):
            self.assertFalse(self.ticket([*ASKED, self.nudge(100), nudge], pr())["needs_owner"], nudge)

    def test_once_the_owner_is_asked_it_waits(self):
        asked = event("card_sent", 50, card="question-1", kind="question", ticket=None, title="Skip it?")
        row = self.ticket([*ASKED, self.nudge(100), self.nudge(60), asked], pr())
        self.assertEqual((row["holder"], row["stalled"]), ("the owner", False))

    def test_a_day_after_the_owner_was_asked_it_is_raised_again(self):
        asked = event("card_sent", 50, card="question-1", kind="question", ticket=None, title="Skip it?")
        closed = event("card_closed", 45, card="question-1", reason="Sent twice")
        for events in ([asked], [asked, closed], [asked | {"kind": "blocked", "ticket": "T-1"}]):
            events = [*ASKED, self.nudge(100), self.nudge(60), *events]
            later = self.ticket(events, pr(), now=NOW + timedelta(hours=23))
            self.assertFalse(later["stalled"])
            row = self.ticket(events, pr(), now=NOW + timedelta(hours=24))
            self.assertTrue(row["stalled"] and row["needs_owner"])
            self.assertIn("remind them", row["restart"])

    def test_a_blocked_card_about_something_else_does_not_hide_an_idea_for_ever(self):
        events = [*STAGED, event("card_sent", 60, card="blocked-1", kind="blocked", ticket=None, title="Quick fix")]
        self.assertFalse(self.idea(events)["stalled"])
        self.assertStuck(self.idea(events, now=NOW + timedelta(hours=23)), "on_staging", "Monitor")

    def test_the_owners_answer_starts_the_count_again(self):
        card = [event("card_sent", 50, card="question-1", kind="question", ticket=None, title="Skip it?"),
                event("card_answered", 40, card="question-1", answer="Carry on")]
        row = self.ticket([*ASKED, self.nudge(100), self.nudge(60), *card], pr())
        self.assertEqual((row["stalled"], row["needs_owner"]), (True, False))


class IdeaSteps(Case):
    def test_before_building_it_is_the_product_owners(self):
        self.assertStuck(self.idea(PLANNED[:1]), "designing", "Designer", PO)
        self.assertStuck(self.idea(PLANNED[:2]), "planning", "Architect", PO)
        rows = self.rows(PLANNED[:3])
        self.assertStuck(rows["dark"], "plan_waiting", PO, PO)
        self.assertFalse(rows["dark/T-1"]["stalled"])

    def test_work_on_an_old_ticket_never_approves_a_new_plan(self):
        again = [event("g1_approved", 100), event("tickets_created", 95, tickets=["T-4"]),
                 event("ticket_started", 90, ticket="T-1", kind="fix", dispatch="ctx_2")]
        rows = self.rows([*STARTED, *again])
        self.assertStuck(rows["dark"], "plan_waiting", PO, PO)
        self.assertIn("plan isn't approved", rows["dark/T-4"]["wait"])
        self.assertStuck(rows["dark/T-1"], "building", "Builder")
        rows = self.rows([*STARTED, *again, event("tickets_created", 80, tickets=["T-9"], quick_fix=True)])
        self.assertTrue(rows["dark/T-9"]["stalled"])            # a quick fix needs no plan, and approves none
        self.assertIn("plan isn't approved", rows["dark/T-4"]["wait"])

    def test_after_the_plan_is_approved_it_is_the_project_managers(self):
        rows = self.rows(PLANNED)
        self.assertEqual({row["chaser"] for row in rows.values()}, {PM})
        self.assertFalse(rows["dark"]["stalled"])       # its ticket is what is stuck
        self.assertTrue(rows["dark/T-1"]["stalled"])
        self.assertStuck(self.idea([PLANNED[0], PLANNED[1], PLANNED[3]]), "building", PM)      # no tickets yet

    def test_a_bug_changes_hands_when_its_tickets_exist(self):
        bug = [PLANNED[0], event("bug_accepted", 200, by="product_owner")]
        self.assertStuck(self.idea(bug), "planning", "Architect", PO)
        rows = self.rows([*bug, event("tickets_created", 100, tickets=["T-1"])])
        self.assertEqual((rows["dark"]["step"], rows["dark"]["chaser"]), ("building", PM))
        self.assertStuck(rows["dark/T-1"], "not_started", PM)

    def test_a_bug_from_the_monitor_has_only_tickets(self):
        for before in ([], RELEASED, PLANNED[:1]):
            rows = self.rows([*before, event("tickets_created", 40, tickets=["T-8"])])
            self.assertEqual((rows["dark"]["step"], rows["dark"]["chaser"]), ("building", PM))
            self.assertStuck(rows["dark/T-8"], "not_started", PM)

    def test_the_next_milestone_is_never_forgotten(self):
        def live(**plan):
            return [*(e | plan if e["event"] == "g2_approved" else e for e in RELEASED), event("all_clear", 60, sha=B),
                    event("live_announced", 55)]
        self.assertStuck(self.idea(live(milestone="One")), "next_milestone", PO, PO)
        self.assertStuck(self.idea(live(milestone="One", last=False)), "next_milestone", PO, PO)
        self.assertEqual(self.idea(live(milestone="One", last=True))["step"], "live")
        events = [*live(milestone="One"), event("next_milestone", 50, by="product_owner")]
        self.assertStuck(self.idea(events), "planning", "Architect", PO)
        events.append(event("tickets_created", 45, tickets=["T-2"], milestone="Two"))
        self.assertStuck(self.idea(events), "plan_waiting", PO, PO)
        events.append(event("g2_approved", 40, milestone="Two", last=True))
        self.assertStuck(self.rows(events)["dark/T-2"], "not_started", PM)

    def test_tickets_left_over_are_still_chased(self):
        two = [e | {"tickets": ["T-1", "T-2"]} if e["event"] == "tickets_created" else e for e in RELEASED]
        live = [*two, event("all_clear", 60, sha=B), event("live_announced", 55)]
        for events in (two[:-2], two[:-1], two, live):
            self.assertStuck(self.rows(events)["dark/T-2"], "not_started", PM)
        self.assertNotIn("dark/T-1", self.rows(live))
        events = [*live, event("review_requested", 50, ticket="T-2", pr=12, head=A), event("merged", 45, pr=12, head=A, into="feature/dark")]
        self.assertStuck(self.idea(events), "ready_for_staging", PM)        # what came late goes live too
        events[-1] |= {"into": "develop"}
        self.assertStuck(self.idea(events), "merged_not_recorded", PM)
        self.assertStuck(self.idea([*events, event("staged", 40, pr=12, sha=C)]), "on_staging", "Monitor")

    def test_the_owner_reopens_a_design_on_the_final_card(self):
        events = [*STAGED, event("design_reopened", 50, by="product_owner", reason="Green")]
        self.assertStuck(self.idea(events), "designing", "Designer", PO)
        events += [event("g1_approved", 49), event("tickets_created", 48, tickets=["T-2"])]
        self.assertStuck(self.idea(events), "plan_waiting", PO, PO)

    def test_a_change_of_course_while_building(self):
        """D-062: nothing is due from the Project Manager until the new plan is approved."""
        keys = ["T-1", "T-2", "T-3", "T-4"]
        events = [*(e | {"tickets": keys} if e["event"] == "tickets_created" else e for e in ASKED),
                  event("ticket_started", 190, ticket="T-2", kind="build", branch="t-2", dispatch="ctx_2"),
                  event("nudged", 185, ticket="T-2", step="building", to="Builder"),
                  event("nudged", 184, ticket="T-2", step="building", to="Builder"),
                  event("card_sent", 140, card="blocked-1", kind="blocked", title="Which one?", ticket="T-2"),
                  event("design_reopened", 120, by="product_owner", reason="Green"),
                  event("card_answered", 119, card="blocked-1", answer="Neither")]
        prs = github(pr(), merged=[merged(9, title="T-3: Dark", head_branch="t-3")])

        def due(events, bot):
            return {name: row["step"] for name, row in self.rows(events, prs).items() if row["stalled"] and row["chaser"] == bot}

        steps = [([], "designing"), ([event("g1_approved", 100)], "planning"),
                 ([event("ticket_cancelled", 95, ticket="T-1", reason="Not wanted"),
                   event("tickets_created", 94, tickets=["T-5"])], "plan_waiting")]
        for more, step in steps:
            events = [*events, *more]
            self.assertEqual((due(events, PM), due(events, PO)), ({}, {"dark": step}))
        rows = self.rows([*events, event("g2_approved", 60)], prs)
        self.assertEqual({key: row["step"] for key, row in rows.items() if row["stalled"]},
                         {"dark/T-2": "answered", "dark/T-3": "merged_not_recorded"})
        self.assertEqual((rows["dark/T-1"]["step"], rows["dark/T-1"]["stalled"]), ("cancelled", False))
        rows = self.rows([*(e for e in events if not e["event"].startswith("card_")), event("g2_approved", 60)], prs)
        self.assertStuck(rows["dark/T-2"], "building", "Builder")
        self.assertEqual((rows["dark/T-2"]["nudges"], rows["dark/T-2"]["needs_owner"]), (0, False))
        self.assertEqual((rows["dark/T-5"]["step"], rows["dark/T-5"]["stalled"]), ("not_started", False))

    def test_old_tickets_recorded_late_are_no_new_plan(self):
        """The Architect was still writing fix tickets when the owner changed their mind."""
        events = [*DONE, event("design_reopened", 80), event("tickets_created", 75, tickets=["T-5"])]
        self.assertStuck(self.idea(events), "designing", "Designer", PO)
        self.assertFalse(self.found["dark/T-5"]["stalled"])
        events += [event("g1_approved", 70)]
        self.assertStuck(self.idea(events), "planning", "Architect", PO)
        self.assertStuck(self.idea([*events, event("tickets_created", 50, tickets=["T-6"])]), "plan_waiting", PO, PO)
        self.assertStuck(self.rows([*events, event("g2_approved", 50)])["dark/T-5"], "not_started", PM)

    def test_a_change_of_course_leaves_a_quick_fix_and_other_ideas_alone(self):
        events = [*STARTED, event("tickets_created", 150, tickets=["T-9"], quick_fix=True),
                  event("tickets_created", 150, design="export", tickets=["T-20"]), event("design_reopened", 120)]
        rows = self.rows(events)
        self.assertTrue(rows["dark/T-9"]["stalled"])
        self.assertIsNotNone(rows["dark/T-1"]["wait"])
        self.assertNotIn("T-1,", f"{rows['export/T-20']['wait']},")
        events += [event("cancel_requested", 90, reason="No")]
        self.assertStuck(self.rows(events)["dark"], "cancelling", PM)

    def test_the_next_milestone_needs_its_own_approval(self):
        first = [e | {"milestone": "One"} if e["event"] == "g2_approved" else e for e in RELEASED]
        self.assertStuck(self.idea([*first, event("tickets_created", 40, tickets=["T-8"])]), "plan_waiting", PO, PO)

    def test_without_hosting_nobody_asks_the_monitor(self):
        row = self.idea(STAGED, profile=profile())
        self.assertStuck(row, "on_staging", PM)
        self.assertIn("final OK card", row["restart"])
        self.assertNotIn("Ask the Monitor", row["restart"])

    def test_from_staging_to_live(self):
        self.assertStuck(self.idea(DONE), "ready_for_staging", PM)
        self.assertStuck(self.idea(STAGED), "on_staging", "Monitor")
        self.assertStuck(self.idea(APPROVED), "approved", "Release")
        self.assertStuck(self.idea(RELEASED), "released", "Monitor")
        clear = [*RELEASED, event("all_clear", 30, sha=B)]
        row = self.idea(clear)
        self.assertStuck(row, "announcing", PM)
        self.assertIn("tell the owner it's live", roll_call.describe(row, NOW))
        self.assertTrue(self.idea([*clear, event("live_announced", 5)])["finished"])

    def test_the_watch_after_a_release_is_not_a_stall(self):
        def watched(minutes):
            return self.idea([*APPROVED, event("released", minutes, pr=9, sha=B, designs=["dark"])])["stalled"]
        self.assertFalse(watched(45))
        self.assertTrue(watched(55))

    def test_one_all_clear_covers_every_design_in_the_release(self):
        events = [*APPROVED, event("g3_approved", 70, design="export"),
                  event("released", 65, pr=9, sha=B, designs=["dark", "export"]), event("all_clear", 30, sha=B)]
        rows = self.rows(events)
        self.assertEqual({rows["dark"]["step"], rows["export"]["step"]}, {"announcing"})
        rows = self.rows([*events, event("live_announced", 25)])
        self.assertEqual((rows["dark"]["step"], rows["export"]["step"]), ("live", "announcing"))

    def test_a_quick_fix_is_live_after_the_all_clear(self):
        fix = [event("tickets_created", 200, tickets=["T-1"]), event("review_requested", 150, ticket="T-1", pr=7, head=A),
               verdict(), event("merged", 90, pr=7, head=A, into=self.profile.branches.production)]
        self.assertStuck(self.idea(fix), "approved", "Release")
        fix.append(event("hotfix_released", 80, pr=7, sha=B))
        clear, back = event("all_clear", 30, sha=B), event("merged", 60, pr=52, head=C, into="develop", merge_back=True)
        self.assertStuck(self.idea(fix), "merge_back", "Release")
        self.assertStuck(self.idea([*fix, clear]), "merge_back", "Release")
        self.assertStuck(self.idea([*fix, back]), "released", "Monitor")
        for both in ([clear, back], [back, clear]):
            self.assertEqual(self.idea([*fix, *both])["step"], "live")
        shown = merged(52, base="develop", head_branch=self.profile.branches.production, title="Bring it back")
        row = self.rows([*fix, clear], github(merged=[shown | {"merged_at": at(50)}]))["dark"]
        self.assertStuck(row, "merged_not_recorded", "Release")
        self.assertIn("merge_back", row["restart"])

    def test_a_quick_fix_gives_the_idea_back_what_it_interrupted(self):
        fix = [event("tickets_created", 60, tickets=["T-9"], quick_fix=True), event("review_requested", 58, ticket="T-9", pr=51, head=A),
               event("merged", 56, pr=51, head=A, into=self.profile.branches.production), event("hotfix_released", 55, pr=51, sha=C),
               event("merged", 54, pr=52, head=C, into="develop", merge_back=True), event("all_clear", 50, sha=C)]
        self.assertEqual(self.idea([*PLANNED[:2], *fix])["step"], "planning")
        self.assertEqual(self.idea([*STAGED, *fix])["step"], "on_staging")
        self.assertEqual(self.idea([*DONE, *fix])["step"], "ready_for_staging")

    def test_an_undone_release_needs_fix_tickets(self):
        def undone(version, **fields):
            return event("rolled_back", 40, env="production", **{"from": version, "to": C} | fields)
        events = [*RELEASED, undone(B)]
        row = self.idea(events)
        self.assertStuck(row, "undone", "Architect")
        self.assertIn("fix tickets", row["restart"])
        self.assertEqual(self.idea([*events, event("all_clear", 35, sha=B), event("g3_approved", 35)])["step"], "undone")
        rows = self.rows([*events, event("tickets_created", 30, tickets=["T-2"])])
        self.assertEqual((rows["dark"]["step"], rows["dark/T-2"]["stalled"]), ("building", True))

    FIX = [event("tickets_created", 39, tickets=["T-9"], quick_fix=True), event("review_requested", 38, ticket="T-9", pr=51, head=A),
           event("merged", 37, pr=51, head=A, into=Case.profile.branches.production), event("hotfix_released", 36, pr=51, sha=C),
           event("merged", 35, pr=52, head=C, into="develop", merge_back=True), event("all_clear", 34, sha=C)]

    def test_a_quick_fix_never_ends_an_undo(self):
        undone = [*RELEASED, event("rolled_back", 40, env="production", **{"from": B, "to": C})]
        for cut in range(1, len(self.FIX) + 1):
            self.assertEqual(self.idea([*undone, *self.FIX[:cut]])["step"], "undone", cut)
        rows = self.rows([*undone, *self.FIX[:4]])
        self.assertEqual(rows["dark/quick-fix"]["step"], "merge_back")
        other = [e | {"design": "signin"} for e in self.FIX]
        self.assertEqual({i: r["step"] for i, r in self.rows([*undone, *other]).items() if not r["ticket"]},
                         {"dark": "undone", "signin": "live"})
        self.assertEqual(self.idea([*undone, *self.FIX, event("staged", 30, pr=8, sha=C)])["step"], "on_staging")

    def test_a_cancelled_quick_fix_leaves_the_idea_as_it_was(self):
        live = [*RELEASED, event("all_clear", 60, sha=B), event("live_announced", 59)]
        for last in (event("ticket_cancelled", 38, ticket="T-9", reason="No"), event("architect_call", 38, ticket="T-9", call="drop")):
            self.assertEqual(self.idea([*live, self.FIX[0], last])["step"], "live")
            self.assertEqual(self.idea([*STAGED, self.FIX[0], last])["step"], "on_staging")
            row = self.idea([self.FIX[0], last])
            self.assertStuck(row, "building", PM)
            self.assertIn("was cancelled", row["restart"])

    def test_a_final_ok_during_a_quick_fix_is_kept(self):
        events = [*STAGED, self.FIX[0], event("g3_approved", 38), *self.FIX[1:]]
        for cut in range(len(STAGED) + 2, len(events) + 1):
            self.assertEqual(self.rows(events[:cut])["dark"]["step"], "approved")

    def test_an_undo_recorded_after_its_fix_tickets(self):
        undone = event("rolled_back", 38, env="production", **{"from": B, "to": C})
        for plan in ({}, {"milestone": "One"}):
            before = [e | plan if e["event"] == "g2_approved" else e for e in RELEASED]
            events = [*before, event("tickets_created", 40, tickets=["T-5"]), undone]
            rows = self.rows(events)
            self.assertEqual((rows["dark"]["step"], rows["dark/T-5"]["wait"]), ("building", None))
            events += [event("review_requested", 37, ticket="T-5", pr=12, head=A), event("merged", 36, pr=12, head=A, into="feature/dark")]
            self.assertEqual(self.idea(events)["step"], "ready_for_staging")
        old = [*RELEASED, event("tickets_created", 64, tickets=["T-5"]),       # a bug found before the incident
               event("incident_opened", 50, incident="i1", severity="P1", env="production", sha=B), undone | {"incident": "i1"}]
        self.assertEqual(self.idea(old)["step"], "undone")

    def test_a_failed_deploy_is_the_quick_fixs_only_if_that_was_merged(self):
        asked = event("review_requested", 60, ticket="T-9", pr=51, head=A)
        fix = [self.FIX[0], asked, event("hotfix_approved", 58, pr=51, head=A, incident=None)]
        undone = event("rolled_back", 30, env="production", **{"from": "d" * 40, "to": C})
        rows = self.rows([*APPROVED, *fix, undone])
        self.assertEqual((rows["dark"]["step"], rows["dark/quick-fix"]["step"]), ("undone", "building"))
        rows = self.rows([*APPROVED, *fix, self.FIX[2], undone])
        self.assertEqual((rows["dark"]["step"], rows["dark/quick-fix"]["step"]), ("approved", "undone"))

    def test_an_undo_never_approves_the_next_plan(self):
        first = [e | {"milestone": "One"} if e["event"] == "g2_approved" else e for e in RELEASED]
        events = [*first, event("all_clear", 60, sha=B), event("live_announced", 59), event("next_milestone", 58),
                  event("tickets_created", 50, tickets=["T-2"], milestone="Two"),
                  event("incident_opened", 45, incident="i1", severity="P1", env="production", sha=B),
                  event("rolled_back", 40, env="production", incident="i1", **{"from": B, "to": C})]
        rows = self.rows(events)
        self.assertEqual(rows["dark"]["step"], "undone")
        self.assertIn("plan isn't approved", rows["dark/T-2"]["wait"])
        rows = self.rows([*events, event("tickets_created", 35, tickets=["T-5"])])
        self.assertTrue(rows["dark/T-5"]["stalled"])
        self.assertIn("plan isn't approved", rows["dark/T-2"]["wait"])

    def test_tickets_from_before_the_release_merged_are_no_fix_for_it(self):
        events = [*APPROVED, event("tickets_created", 60, tickets=["T-6"]),
                  event("merged", 50, pr=9, head=B, into=self.profile.branches.production)]
        undone = event("rolled_back", 40, env="production", incident=None, **{"from": "d" * 40, "to": C})
        self.assertStuck(self.idea([*events, undone]), "undone", "Architect")
        self.assertEqual(self.idea([*events, event("tickets_created", 45, tickets=["T-7"]), undone])["step"], "building")

    def test_a_quick_fix_does_not_hide_an_answer(self):
        def card(minutes, **fields):
            return [event("card_sent", minutes + 1, card="c-1", kind="question", ticket=None, title="Which?"),
                    event("card_answered", minutes, card="c-1", answer="Blue")]
        live = [*RELEASED, event("all_clear", 60, sha=B), event("live_announced", 59)]
        for before in (STAGED, live):
            rows = self.rows([*before, *card(50), *self.FIX[:4]])
            self.assertStuck(rows["dark"], "answered", PO, PO)
            self.assertEqual(rows["dark/quick-fix"]["step"], "merge_back")
        rows = self.rows([*self.FIX[:4], *card(30)])
        self.assertStuck(rows["dark"], "answered", PO, PO)
        self.assertEqual(rows["dark/quick-fix"]["step"], "merge_back")
        self.assertStuck(self.rows([*self.FIX[:4], card(30)[0]])["dark"], "merge_back", "Release")     # nor does an open card

    def test_two_undone_designs_do_not_wait_for_each_other(self):
        both = [*APPROVED, event("staged", 75, design="export", pr=5, sha=C), event("g3_approved", 74, design="export"),
                event("released", 65, pr=9, sha=B, designs=["dark", "export"]),
                event("rolled_back", 60, env="production", **{"from": B, "to": C}),
                event("tickets_created", 50, tickets=["T-5"]), event("review_requested", 49, ticket="T-5", pr=12, head=A),
                event("merged", 48, pr=12, head=A, into="feature/dark")]
        self.assertStuck(self.idea(both), "ready_for_staging", PM)
        self.assertIn("export", self.idea([*DONE, event("staged", 75, design="export", pr=5, sha=C)])["wait"])

    def test_undoing_touches_no_other_release(self):
        live = [e | {"design": "tint"} | ({"designs": ["tint"]} if "designs" in e else {})
                | ({"tickets": ["T-7"]} if "tickets" in e else {}) | ({"ticket": "T-7"} if "ticket" in e else {}) for e in RELEASED]
        live += [event("all_clear", 60, design="tint", sha=B), event("live_announced", 59, design="tint")]
        slow = [e | ({"pr": e["pr"] + 20} if "pr" in e else {}) for e in APPROVED]      # its deploy failed: no `released`
        rows = self.rows([*live, *slow, event("rolled_back", 40, env="production", **{"from": "d" * 40, "to": B})])
        self.assertEqual((rows["tint"]["step"], rows["dark"]["step"]), ("live", "undone"))
        fix = [event("tickets_created", 58, tickets=["T-9"], quick_fix=True), event("hotfix_released", 50, pr=51, sha=C)]
        for name in ("dark", None):
            rows = self.rows([*live, *fix, event("rolled_back", 40, design=name, env="production", **{"from": C, "to": B})])
            self.assertEqual((rows["tint"]["step"], rows["dark"]["step"]), ("live", "undone"))
        rows = self.rows([*live, event("rolled_back", 40, design=None, env="production", **{"from": "d" * 40, "to": B})])
        self.assertEqual(rows["tint"]["step"], "live")

    def test_without_a_live_copy_the_final_ok_is_the_end(self):
        self.assertEqual(self.idea(APPROVED, profile=profile())["step"], "finished")

    def test_not_quite_brings_it_back_to_building(self):
        events = [*STAGED, event("tickets_created", 60, tickets=["T-2"])]
        rows = self.rows(events)
        self.assertEqual((rows["dark"]["step"], rows["dark/T-2"]["step"]), ("building", "not_started"))
        self.assertEqual(self.idea([*STAGED, event("tickets_created", 60, tickets=["T-1"])])["step"], "on_staging")

    def test_the_whole_features_pull_request(self):
        whole = pr(8, base="develop", head_branch="feature/dark", head_sha=B, title="Dark mode")
        self.assertIn("Open the pull request", self.idea(DONE)["restart"])
        self.assertIn("Ask the Reviewer for the integration verdict on #8", self.idea(DONE, whole)["restart"])
        began = event("review_started", 50, pr=8, head=B)
        self.assertFalse(self.idea([*DONE, began], whole)["stalled"])       # a review has an hour
        checked = verdict("PASS", 50, ticket=None, pr=8, head=B, integration=True)
        self.assertIn("Merge #8", self.idea([*DONE, checked], whole)["restart"])
        again = event("review_requested", 40, ticket=None, pr=8, head=B, integration=True, retest=True)
        self.assertIn("a retest of #8", self.idea([*DONE, checked, again], whole)["restart"])
        done = event("retested", 30, pr=8, head=B, base_sha=C)
        self.assertIn("Merge #8", self.idea([*DONE, checked, again, done], whole)["restart"])
        self.assertIn("fix tickets", self.idea([*DONE, checked | {"verdict": "FIX"}], whole)["restart"])

    def test_a_merge_into_staging_or_live_that_the_ledger_lacks(self):
        whole = merged(8, base="develop", head_branch="feature/dark", title="Dark mode")
        self.assertStuck(self.rows(DONE, github(merged=[whole]))["dark"], "merged_not_recorded", PM)
        half = [*DONE, event("merged", 80, pr=8, head=B, into="develop")]
        row = self.idea(half)
        self.assertStuck(row, "merged_not_recorded", PM)
        self.assertIn("`staged` isn't recorded", row["restart"])
        release = merged(9, base=self.profile.branches.production, head_branch="develop", merged_at=at(40))
        self.assertStuck(self.rows(APPROVED, github(merged=[release]))["dark"], "merged_not_recorded", "Release")
        before = release | {"merged_at": at(500)}
        self.assertEqual(self.rows(APPROVED, github(merged=[before]))["dark"]["step"], "approved")


class OnlyTheCrewsRules(Case):
    pull = {"number": 3, "title": "Newer block list", "head_branch": "someone/crew-rules", "merged_at": at(80),
            "only_rules": True}
    reviewed = [event(kind, 90, pr=3, head=A, ticket=None, **more) for kind, more in (
        ("review_requested", {}), ("review_started", {}), ("verdict", {"verdict": "PASS"}), ("merged", {"into": "develop"}))]

    def look(self, *more, **pull):
        known = github(merged=[merged(3, base="develop", head_branch="someone/crew-rules", title="Newer block list")])
        return self.rows([*self.reviewed, *more], known | {"into_staging": [self.pull | pull]})["dark"]

    def test_merged_they_are_finished(self):
        self.assertTrue(self.look()["finished"])
        self.assertTrue(self.look(event("nudged", 10))["finished"])
        held = event("hold_started", 10, hold="hold-1", project=False, tickets=[], reason="x", until=at(-600), by=PM)
        self.assertTrue(self.look(held)["finished"])

    def test_anything_else_stays_open(self):
        self.assertFalse(self.look(only_rules=False)["finished"])
        self.assertFalse(self.look(event("review_requested", 10, pr=4, head=B))["finished"])
        self.assertFalse(self.look(event("g1_approved", 10))["finished"])
        self.assertFalse(self.idea(self.reviewed)["finished"])      # GitHub didn't show it


class Cancelling(Case):
    ask = event("cancel_requested", 60, reason="Not needed")

    def test_its_tickets_are_not_chased(self):
        for events in (STARTED, ASKED, DONE):
            rows = self.rows([*events, self.ask], github(pr()))
            self.assertStuck(rows["dark"], "cancelling", PM)
            self.assertEqual(list(rows), ["dark"])

    def test_on_staging_release_takes_it_out(self):
        self.assertStuck(self.idea([*STAGED, self.ask]), "cancelling", "Release")
        self.assertStuck(self.idea([*APPROVED, self.ask], profile=profile()), "cancelling", "Release")

    def test_a_merge_into_staging_nobody_recorded_is_taken_out_too(self):
        half = [*DONE, event("merged", 80, pr=8, head=B, into="develop")]
        self.assertStuck(self.idea([*half, self.ask]), "cancelling", "Release")
        whole = merged(8, base="develop", head_branch="feature/dark", title="Dark mode")
        self.assertStuck(self.rows([*DONE, self.ask], github(merged=[whole]))["dark"], "cancelling", "Release")

    def test_after_the_take_out_release_records_it(self):
        out = merged(90, base="develop", head_branch="take-out-dark", title="Take out `dark`", merged_at=at(20))
        row = self.rows([*STAGED, self.ask], github(merged=[out]))["dark"]
        self.assertEqual((row["step"], row["holder"]), ("cancelling", "Release"))
        self.assertIn("`dropped` with pr 90", row["restart"])
        dropped = event("dropped", 10, pr=90, stage="staging")
        self.assertTrue(self.rows([*STAGED, self.ask, dropped], github(merged=[out]))["dark"]["finished"])

    def test_dropped_without_a_take_out_is_not_over(self):
        dropped = event("dropped", 50, pr=None, stage="build")
        self.assertStuck(self.idea([*STAGED, dropped]), "cancelling", "Release")
        out = event("dropped", 40, pr=90, stage="staging")
        self.assertEqual(self.idea([*STAGED, self.ask, out])["step"], "dropped")

    def test_a_late_plan_does_not_bring_a_dropped_idea_back(self):
        for before in (PLANNED[:1], PLANNED[:2], [PLANNED[0], event("bug_accepted", 290)]):
            rows = self.rows([*before, event("dropped", 250, pr=None, stage="plan"), event("tickets_created", 240, tickets=["T-1"])])
            self.assertStuck(rows["dark"], "plan_waiting", PO, PO)
            self.assertIn("Record `dropped` again", rows["dark"]["restart"])
            self.assertFalse(rows["dark/T-1"]["stalled"])

    def test_dropped_at_any_stage_is_closed(self):
        for events in (PLANNED[:1], PLANNED[:2], PLANNED, ASKED, [*ASKED, self.ask]):
            row = self.idea([*events, event("dropped", 50, stage="build")])
            self.assertEqual((row["step"], row["finished"], row["stalled"]), ("dropped", True, False))

    def test_a_dropped_idea_does_not_hold_up_other_tickets(self):
        other = [event("tickets_created", 100, design="export", tickets=["T-5"])]
        self.assertTrue(self.rows([*STARTED, *other, self.ask])["export/T-5"]["stalled"])

    def test_the_owner_can_want_it_after_all(self):
        self.assertEqual(self.idea([*STARTED, self.ask, event("g2_approved", 30)])["step"], "building")
        self.assertEqual(self.idea([*STARTED, self.ask, event("tickets_created", 30, tickets=["T-2"])])["step"], "building")

    def test_an_idea_with_only_cancelled_tickets_is_never_ready(self):
        row = self.idea([*STARTED, event("ticket_cancelled", 60, ticket="T-1")])
        self.assertEqual(row["step"], "building")
        self.assertIn("Every ticket was cancelled", row["restart"])


class Answers(Case):
    def card(self, kind, answer="Not quite…", **fields):
        return [event("card_sent", 80, card="c-1", kind=kind, title="A title", **{"ticket": None} | fields),
                event("card_answered", 60, card="c-1", answer=answer)]

    def test_an_answer_nobody_acted_on_is_a_save_point(self):
        for kind, events, holder in (("design", PLANNED[:1], PO), ("question", PLANNED[:2], PO),
                                     ("plan", PLANNED[:3], PO), ("try", STAGED, PM)):
            row = self.idea([*events, *self.card(kind)])
            self.assertStuck(row, "answered", holder, holder)
            self.assertIn("Not quite…", row["restart"])
        row = self.ticket([*STARTED, *self.card("blocked", ticket="T-1")], workers=[worker()])
        self.assertStuck(row, "answered", PM)

    def test_after_the_last_round_the_answer_goes_to_the_architect(self):
        events = [*ASKED, verdict("BLOCK", 140), event("architect_call", 130, ticket="T-1", call="split"), verdict("FIX", 100, head=B),
                  *self.card("blocked", "Use the bank", ticket="T-1")]
        row = self.ticket(events, pr(head_sha=B))
        self.assertStuck(row, "answered", PM)
        self.assertIn("a ticket that replaces it", row["restart"])

    def test_it_ends_when_something_follows(self):
        events = [*PLANNED[:1], *self.card("design", "👍")]
        self.assertEqual(self.idea([*events, event("g1_approved", 50)])["step"], "planning")
        self.assertEqual(self.idea([*events, event("nudged", 30, ticket=None, step="answered")])["step"], "answered")

    def test_it_does_not_nag_for_ever(self):
        nudges = [event("nudged", minutes, ticket=None, step="answered", to=PO) for minutes in (50, 40)]
        self.assertEqual(self.idea([*PLANNED[:1], *self.card("design"), *nudges])["step"], "designing")


class TwoLooks(Case):
    def look(self, minutes_ago, events, seen, *prs, workers=()):
        now = NOW - timedelta(minutes=minutes_ago)
        rows = roll_call.roll_call(events, github(*prs or (pr(),)), list(workers), self.profile, now, seen)
        crew = sum(e["event"] == "crew_state" for e in events)
        return [row["id"] for row in rows if row["flagged"]], json.loads(json.dumps(roll_call.remember(rows, seen, now, crew)))

    def test_only_the_second_look_counts(self):
        flagged, seen = self.look(10, ASKED, None)
        self.assertEqual(flagged, [])
        self.assertEqual(self.look(6, ASKED, seen)[0], [])      # too soon
        self.assertEqual(self.look(5, ASKED, seen)[0], ["dark/T-1"])

    def test_looks_too_close_together_still_add_up(self):
        seen = None
        for minutes in (12, 10, 8):
            flagged, seen = self.look(minutes, ASKED, seen)
            self.assertEqual(flagged, [])
        self.assertEqual(self.look(7, ASKED, seen)[0], ["dark/T-1"])

    def test_the_computer_was_off_in_between(self):
        _, seen = self.look(60, ASKED, None)
        flagged, seen = self.look(10, ASKED, seen)      # just back: Orca may be continuing the chat
        self.assertEqual(flagged, [])
        self.assertEqual(self.look(0, ASKED, seen)[0], ["dark/T-1"])
        _, seen = self.look(16, ASKED, None)
        self.assertEqual(self.look(0, ASKED, seen)[0], [])
        _, seen = self.look(15, ASKED, None)
        self.assertEqual(self.look(0, ASKED, seen)[0], ["dark/T-1"])    # 15 minutes is still fine

    def test_a_worker_that_just_died_or_a_new_crew_state_starts_again(self):
        for before, after in (("live", "exited"), ("unverifiable", "exited")):
            quiet = [*STARTED[:-1], STARTED[-1] | {"ts": at(150)}]
            _, seen = self.look(8, quiet, None, pr(open=False), workers=[worker(before)])
            self.assertIn("dark/T-1", seen["stalled"])
            flagged, seen = self.look(2, quiet, seen, pr(open=False), workers=[worker(after)])
            self.assertEqual(flagged, [])
        _, seen = self.look(8, ASKED, None)
        moved = [*ASKED, event("crew_state", 100, design=None, state="stopped"), event("crew_state", 99, design=None, state="working")]
        self.assertEqual(self.look(2, moved, seen)[0], [])

    def test_another_save_point_starts_again(self):
        _, seen = self.look(10, ASKED, None)
        self.assertEqual(self.look(0, ASKED, seen, pr(head_sha=B))[0], [])
        self.assertEqual(self.look(0, [*ASKED, verdict("PASS", 40)], seen)[0], [])

    def test_a_clock_that_went_back_or_a_damaged_memory_starts_again(self):
        _, seen = self.look(0, ASKED, None)
        self.assertEqual(self.look(10, ASKED, seen)[0], [])
        for seen in ([], {"checked": 3}, {"checked": NOW.isoformat(), "stalled": {"dark/T-1": 1}}):
            self.assertEqual(self.look(0, ASKED, seen)[0], [])


class Command(Case):
    """The whole command, with GitHub and Orca replaced."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.ledger = Path(folder.name) / ".crewcontrol/ledger.jsonl"
        self.ledger.parent.mkdir()
        self.settings, self.answer = self.profile, (github(pr()), [], [])
        for name, value in (("roll_call.read_all", lambda *_: self.answer), ("snapshot.time.sleep", lambda _: None)):
            patch = mock.patch(name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def write(self, *events):
        self.ledger.write_text("".join(json.dumps(e) + "\n" for e in events))

    problem = None

    def check(self, bot=PM, minutes=0):
        args = mock.Mock(bot=bot, json=False, problem=self.problem)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = roll_call.stalled(args, self.settings, self.ledger, NOW + timedelta(minutes=minutes))
        self.said = out.getvalue()
        return code

    def state(self, state, minutes):
        return event("crew_state", minutes, design=None, state=state)

    def test_wakes_the_bot_whose_it_is_on_the_second_look(self):
        self.write(*ASKED, event("idea_started", 100, design="export", title="Export"))
        self.assertEqual([self.check(PO), self.check(PM, 1)], [1, 1])
        self.assertEqual(self.check(PO, 6), 0)
        self.assertIn("export", self.said)
        self.assertNotIn("T-1", self.said)
        self.assertEqual(self.check(PM, 7), 0)
        self.assertIn("T-1", self.said)
        self.assertNotIn("export", self.said)

    def wakes(self, *minutes):
        return [minute for minute in minutes if self.check(PM, minute) == 0]

    def test_the_same_save_point_wakes_less_and_less_but_never_stops(self):
        self.write(*ASKED)
        self.assertEqual(self.wakes(*range(0, 400, 10)), [10, 30, 70, 150, 230, 310, 390])

    def test_an_interruption_or_a_new_save_point_wakes_as_before(self):
        self.write(*ASKED)
        self.assertEqual(self.wakes(0, 10, 20, 30, 40), [10, 30])
        self.assertEqual(self.wakes(60, 70), [70])      # the wake may be lost with the power
        self.write(*ASKED, verdict("PASS", 30))
        self.assertEqual(self.wakes(80, 90), [90])

    def test_once_the_owner_was_asked_it_wakes_once_a_day(self):
        nudges = [event("nudged", minutes, ticket="T-1", step="waiting_review", to="Reviewer") for minutes in (100, 60)]
        self.write(*ASKED, *nudges, event("card_sent", 50, card="b-1", kind="blocked", ticket=None, title="Skip it?"))
        found = self.wakes(*range(0, 3 * 1440, 10))
        self.assertEqual(found, [1400, 1400 + 1440, 1400 + 2 * 1440])

    def test_wrong_linear_settings_wake_the_product_owner_once_a_day(self):
        self.write(*ASKED)
        with mock.patch.object(self, "problem", "Tips has no workspace"):
            self.assertEqual(self.wakes(*range(0, 60, 10)), [])
            self.assertEqual([minute for minute in range(0, 2 * 1440, 10) if self.check(PO, minute) == 0], [0, 1440])
            self.assertIn("Tips has no workspace", self.said)
            self.write(*ASKED, self.state("stopped", 5))        # the owner stopped it, so it can wait
            self.assertEqual(self.check(PO, 5000), 1)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                roll_call.listing(mock.Mock(bot=None, json=False, problem=self.problem), self.settings, self.ledger, NOW)
            self.assertIn("the crew is stopped. Nothing starts: Tips has no workspace", out.getvalue())

    def test_both_checks_at_once_keep_their_own_memory(self):
        self.write(*ASKED, event("idea_started", 100, design="export", title="Export"))
        for minute in (0, 10):
            memory = {p.name: p.read_text() for p in self.ledger.parent.glob("roll-call*")}
            self.assertEqual(self.check(PM, minute), 1 if minute == 0 else 0)
            mine = {p.name: p.read_text() for p in self.ledger.parent.glob("roll-call*")}
            for name in mine:       # the other check read the files before this one saved them
                (self.ledger.parent / name).write_text(memory[name]) if name in memory else (self.ledger.parent / name).unlink()
            self.assertEqual(self.check(PO, minute), 1 if minute == 0 else 0)
            for name, text in mine.items():
                if not (self.ledger.parent / name).exists() or (self.ledger.parent / name).read_text() == memory.get(name):
                    (self.ledger.parent / name).write_text(text)
        self.assertEqual([self.check(PM, 20), self.check(PO, 20)], [1, 1])

    def test_a_mistake_in_the_settings_wakes_the_project_manager(self):
        settings = self.ledger.parent / "p.toml"
        settings.write_text('max_builders = "2\n')

        def check(bot):
            with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                code = roll_call.main([str(settings), str(self.ledger), "--for", bot, "--stalled"])
            return code, out.getvalue()
        self.write(*ASKED)
        code, said = check(PM)
        self.assertEqual(code, 0)
        self.assertIn("The project's settings have a mistake, so nothing starts: Profile is not valid TOML", said)
        self.assertIn(f"Correct that line in {settings}", said)
        self.assertEqual([check(PM)[0], check(PO)[0]], [1, 2])      # it was told a moment ago
        self.write(*ASKED, self.state("stopped", 5))
        self.assertEqual(check(PM)[0], 2)
        self.write(*ASKED)
        (self.ledger.parent / "roll-call-ProjectManager.json").unlink()
        settings.write_text('paused = true\nmax_builders = "2"\n')
        self.assertEqual(check(PM)[0], 2)
        settings.write_text('paused = false\nmax_builders = "2"\n')
        self.assertEqual(check(PM)[0], 0)

    def test_a_lost_crew_state_wakes_the_product_owner_until_it_is_set(self):
        repaired = event("ledger_repaired", 50, design=None, lines=['{"ts": "2026", "event": "crew_state", "state": "sto'])
        self.write(*ASKED, repaired)
        self.assertEqual([self.check(PO, minute) for minute in (0, 10, 20, 50, 60)], [0, 1, 0, 1, 0])
        self.assertIn("Ask the owner", self.said)
        self.assertEqual(self.check(PM), 1)
        self.write(*ASKED, repaired, event("card_sent", 1, design=None, card="question-1", kind="question", title="Start up?"))
        self.assertEqual([self.check(PO, minute) for minute in (140, 60 + 1440)], [1, 0])
        self.write(*ASKED, repaired, self.state("stopped", 0))
        self.assertEqual(self.check(PO, 5000), 1)

    def test_a_stopped_or_paused_crew_wakes_nobody(self):
        self.write(*ASKED, self.state("stopped", 100))
        self.assertEqual([self.check(PM), self.check(PM, 10), self.check(PO, 10)], [1, 1, 1])
        self.write(*ASKED)
        self.settings = profile(paused=True)
        self.assertEqual([self.check(PM), self.check(PM, 10)], [1, 1])

    def test_a_worker_of_an_idea_that_changes_holds_up_a_wrap_up(self):
        events = [*STARTED, event("nudged", 20, ticket="T-1", step="building", to="Builder"), event("design_reopened", 20),
                  self.state("wrapping_up", 3)]
        for liveness, active in (("live", True), ("exited", False)):
            row = self.ticket(events, workers=[worker(liveness)])
            self.assertEqual((row["active"], row["stalled"]), (active, False))

    def test_wrapping_up_waits_until_nothing_is_active(self):
        busy = [*ASKED, event("review_started", 15, pr=7, head=A), self.state("wrapping_up", 10)]
        self.write(*busy)
        self.assertEqual(self.check(PM), 1)
        self.assertIn("dark/T-1", self.said)
        self.answer = (github(), [worker()], [])
        self.write(*PLANNED, event("ticket_started", 30, ticket="T-1", kind="build", dispatch="ctx_1"),
                   self.state("wrapping_up", 10))
        self.assertEqual(self.check(PM), 1)
        self.answer = (github(), [worker("exited")], [])
        self.assertEqual(self.check(PM), 0)
        self.assertIn("wrapped_up", self.said)
        self.assertEqual(self.check(PO), 1)

    def test_after_half_an_hour_it_parks_what_is_left_without_nagging(self):
        self.write(*ASKED, event("review_started", 15, pr=7, head=A), self.state("wrapping_up", 29))
        self.assertEqual(self.check(PM), 1)
        self.assertEqual(self.check(PM, 1), 0)
        self.assertIn("Park what is left", self.said)
        self.assertEqual([self.check(PM, 2), self.check(PM, 8), self.check(PM, 11)], [1, 1, 0])

    def test_a_lost_wrapped_up_message_wakes_the_product_owner(self):
        self.write(*ASKED, self.state("wrapping_up", 40), event("wrapped_up", 4, design=None, note="Safe"))
        self.assertEqual([self.check(PM), self.check(PO), self.check(PO, 1)], [1, 1, 0])
        self.assertIn("stopped", self.said)
        self.write(*ASKED, self.state("wrapping_up", 90), event("wrapped_up", 80, design=None, note="Safe"),
                   self.state("working", 70), self.state("wrapping_up", 5))
        self.assertEqual(self.check(PO), 1)         # that one was for the time before

    def test_an_unreadable_ledger_wakes_only_the_project_manager(self):
        self.write(*ASKED)
        with self.ledger.open("a") as handle:
            handle.write('{"half')
        self.assertEqual([self.check(PM), self.check(PO)], [0, 1])
        self.assertIn("repair", self.said)
        self.ledger.unlink()
        self.assertEqual(self.check(PM), 1)

    def test_an_unreachable_service_wakes_nobody_and_does_not_count_as_a_look(self):
        self.write(*ASKED)
        self.check(PM)
        before = (self.ledger.parent / f"roll-call-{PM}.json").read_text()
        self.answer = (None, None, ["GitHub didn't answer within 45 seconds"])
        self.assertEqual(self.check(PM, 10), 1)
        self.assertIn("GitHub didn't answer", self.said)
        self.assertEqual((self.ledger.parent / f"roll-call-{PM}.json").read_text(), before)

    def test_the_list_shows_everything_unfinished_and_changes_nothing(self):
        self.write(*ASKED, event("idea_started", 100, design="export", title="Export"),
                   event("dropped", 90, design="old", stage="design"))
        for as_json, bot, words in ((False, None, ["T-1", "Export", "[waiting_review]", "NOT MOVING"]),
                                    (True, None, ["waiting_review"]), (False, PO, ["Export"])):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = roll_call.listing(mock.Mock(bot=bot, json=as_json, problem=None), self.settings, self.ledger, NOW)
            self.assertEqual(code, 0)
            for word in words:
                self.assertIn(word, out.getvalue())
            if as_json:
                self.assertEqual({row["id"] for row in json.loads(out.getvalue())["rows"]}, {"dark", "dark/T-1", "export"})
        self.assertNotIn("T-1", out.getvalue())
        self.assertEqual([p.name for p in self.ledger.parent.iterdir()], ["ledger.jsonl"])


class OldLedger(Case):
    """Ledgers from before ticket_started and review_requested."""

    def test_finished_ideas_come_out_finished(self):
        old = [event("review_started", 200, design="split", pr=1, head=A), verdict("PASS", 190, design="split", pr=1),
               event("merged", 180, design="split", pr=1, head=A, into="develop"),
               event("staged", 180, design="split", pr=1, sha=B), event("g3_approved", 170, design="split"),
               event("card_sent", 160, card="plan-1", kind="plan", title="Clearer"), event("card_answered", 150, card="plan-1", answer="👍"),
               event("g1_approved", 150), event("g2_approved", 150), event("tickets_created", 140, tickets=["T-2"]),
               verdict("PASS", 130, ticket="T-2", pr=2), event("merged", 120, pr=2, head=A, into="feature/dark"),
               event("review_started", 110, pr=3, head=B), verdict("PASS", 100, ticket=None, pr=3, head=B, integration=True),
               event("merged", 90, pr=3, head=B, into="develop"), event("staged", 90, pr=3, sha=C), event("g3_approved", 80)]
        rows = self.rows(old, profile=profile())
        self.assertEqual({i: row["step"] for i, row in rows.items()}, {"split": "finished", "dark": "finished"})
        for cut in range(len(old)):         # a power cut at any line: something always has it, or it's closed
            self.rows(old[:cut], profile=profile())


if __name__ == "__main__":
    unittest.main()
