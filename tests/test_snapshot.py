import contextlib
import io
import re
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import crewcontrol as cc  # noqa: E402
import snapshot as reader  # noqa: E402
from snapshot import SourceError  # noqa: E402
from tests.test_policy import base_profile  # noqa: E402

NOW = datetime(2026, 12, 23, 15, 0, tzinfo=timezone.utc)
A, B, C, D = ("a" * 40, "b" * 40, "c" * 40, "d" * 40)
PROFILE = cc.parse_profile(base_profile())      # production is main, staging is develop


def pr(number=7, **fields):
    entry = {"number": number, "title": "T-1: Work", "open": True, "base": "feature/dark-mode",
             "head_branch": "t-1-work", "head_sha": A, "base_sha": D, "checks": "passing", "checks_cover": "everything",
             "failed_versions": 0}
    return entry | fields


def event(kind, /, **fields):
    return {"ts": "2026-12-23T14:00:00Z", "event": kind, "design": "dark-mode"} | fields


def verdict(result="PASS", **fields):
    return event("verdict", **({"ticket": "T-1", "pr": 7, "head": A, "base_sha": D, "verdict": result} | fields))


def github(*prs, **fields):
    return {"prs": list(prs), "into_staging": [], "staging_sha": C, "staging_checks": "pass"} | fields


def readings(**fields):
    return {"spend": "10", "usage": {"claude": 40, "codex": 10}, "usage_read_at": dict.fromkeys(cc.AGENTS, NOW.isoformat()),
            "building": [], "workspaces": [], "repo_id": "r",
            "github": github(), "ledger": [], "plans": ({"T-1": "dark-mode"}, {"dark-mode"})} | fields


class AssembleCase(unittest.TestCase):
    def take(self, **fields):
        self.snapshot, self.problems = reader.assemble(PROFILE, readings(**fields), NOW)
        self.parsed = cc.parse_snapshot(self.snapshot)
        return self.snapshot

    def start(self, ticket="T-1", crew="build"):
        return cc.evaluate(PROFILE, self.parsed, cc.StartRequest(crew, ticket=ticket), NOW)

    def merge(self, number=7):
        return cc.evaluate(PROFILE, self.parsed, cc.MergeRequest(number), NOW)


class Tickets(AssembleCase):
    def test_planned_ticket_can_start(self):
        self.take()
        self.assertTrue(self.start().eligible, self.start().reasons)

    def test_unplanned_ticket_needs_recording(self):
        self.take()
        self.assertFalse(self.start("T-9").eligible)
        self.take(ledger=[event("tickets_created", design="login", tickets=["T-9"])])
        self.assertTrue(self.start("T-9").eligible)

    def test_where_a_pull_request_names_its_ticket(self):
        def key(title="Fix UTF-8 names", head="x", body=""):
            return reader.find_ticket([head], {"T-1": None}, title, body)
        self.assertEqual(key(head="me/app-12-names"), "APP-12")
        self.assertEqual(key(body="Ticket: https://linear.app/a/issue/APP-7/some-name"), "APP-7")
        self.assertEqual(key(head="tweak-for-t-1"), "T-1")
        self.assertIsNone(key())

    def test_counts_failed_reviews_once_each(self):
        fix = verdict("FIX")
        self.take(ledger=[fix, fix, verdict("FIX", base_sha=B), verdict("BLOCK", head=B), verdict()])
        self.assertEqual(self.snapshot["tickets"]["T-1"]["review_rounds"], 2)
        self.assertIn("Architect", self.start().reasons[0])
        self.take(ledger=[fix, verdict("FIX", head=B), event("architect_call", ticket="T-1")])
        self.assertTrue(self.start().eligible)

    def test_a_failed_retest_is_no_review_round(self):
        for result in ("FIX", "BLOCK"):
            self.take(ledger=[verdict("FIX", head=B), verdict(), verdict(result, base_sha=B)])
            self.assertEqual(self.snapshot["tickets"]["T-1"]["review_rounds"], 1)
        self.take(ledger=[verdict("FIX"), verdict(), verdict("FIX")])       # it failed before it passed
        self.assertEqual(self.snapshot["tickets"]["T-1"]["review_rounds"], 1)
        self.take(ledger=[verdict(), verdict("FIX", head=B)])               # another version
        self.assertEqual(self.snapshot["tickets"]["T-1"]["review_rounds"], 1)

    def test_a_design_is_shipping_once_its_release_is_merged(self):
        def shipping(*events):
            self.take(ledger=list(events))
            return self.snapshot["designs"]["dark-mode"]["shipping"]
        staged, approved = event("staged", pr=8, sha=C), event("g3_approved")
        release = event("merged", pr=9, head=C, into="main")
        self.assertFalse(shipping(staged, approved))
        self.assertTrue(shipping(staged, approved, release))
        self.assertFalse(shipping(staged, approved, release, event("released", pr=9, sha=C, designs=["dark-mode"])))
        self.assertFalse(shipping(staged, approved, release, event("rolled_back", env="production", **{"from": C, "to": A})))
        self.assertFalse(shipping(staged, approved, release, event("staged", pr=10, sha=D), approved))
        self.assertFalse(shipping(staged, approved, verdict(design="login", pr=9), release))    # a quick fix's
        self.assertFalse(shipping(staged, approved, event("hotfix_approved", design="login", pr=9, head=A), release))

    def test_a_reopened_design_stops_until_a_new_plan_is_approved(self):
        before = [event("tickets_created", tickets=["T-1"]), event("g2_approved"), verdict(), event("design_reopened")]
        fix = event("tickets_created", tickets=["T-9"], quick_fix=True)
        for more, goes_on in (([], False), ([event("g1_approved"), event("tickets_created", tickets=["T-2"])], False),
                              ([event("g1_approved"), event("g2_approved")], True), ([event("bug_accepted")], True)):
            self.take(ledger=[*before, fix, *more], github=github(pr()))
            self.assertEqual((self.start().eligible, self.merge().eligible), (goes_on, goes_on), more)
            self.assertTrue(self.start("T-9").eligible, self.start("T-9").reasons)
        self.take(ledger=[*before, event("g2_approved"), event("design_reopened")], github=github(pr()))
        self.assertFalse(self.start().eligible or self.merge().eligible)

    def test_failed_checks_add_up_across_pull_requests(self):
        self.take(github=github(pr(failed_versions=1), pr(5, open=False, failed_versions=2)))
        self.assertEqual(self.snapshot["tickets"]["T-1"]["ci_attempts"], 3)
        self.assertEqual(self.snapshot["open_prs"], 1)
        self.take(github=github(pr(failed_versions=None)))
        self.assertIsNone(self.snapshot["tickets"]["T-1"]["ci_attempts"])


class PullRequests(AssembleCase):
    def test_reviewed_and_current_can_merge(self):
        self.take(github=github(pr()), ledger=[verdict()])
        self.assertTrue(self.merge().eligible, self.merge().reasons)

    def test_other_work_landed_until_retested(self):
        moved = github(pr(base_sha=B))
        self.take(github=moved, ledger=[verdict()])
        self.assertIn("Other work", self.merge().reasons[0])
        self.take(github=moved, ledger=[verdict(), event("retested", pr=7, head=A, base_sha=B)])
        self.assertTrue(self.merge().eligible)

    def test_new_version_drops_old_pass(self):
        self.take(github=github(pr(head_sha=B)), ledger=[verdict()])
        self.assertIsNone(self.snapshot["prs"][0]["tested_base_sha"])
        self.assertFalse(self.merge().eligible)

    def test_later_fix_beats_earlier_pass(self):
        self.take(github=github(pr()), ledger=[verdict(), verdict("FIX")])
        self.assertFalse(self.merge().eligible)

    def test_accepted_version_can_pass_when_reviewed_again(self):
        call = event("architect_call", ticket="T-1", call="accept_with_followup")
        asked = event("review_requested", ticket="T-1", pr=7, head=A, round=2)
        self.take(github=github(pr()), ledger=[verdict("FIX"), call, asked])
        self.assertIn("hasn't passed review", self.merge().reasons[0])
        self.take(github=github(pr()), ledger=[verdict("FIX"), call, asked, verdict()])
        self.assertTrue(self.merge().eligible, self.merge().reasons)

    def test_a_retest_asked_for_has_to_come_back(self):
        def retest(**fields):
            return event("review_requested", **({"ticket": "T-1", "pr": 7, "head": A, "retest": True} | fields))
        for answer in (verdict(), event("retested", pr=7, head=A, base_sha=D)):
            self.take(github=github(pr()), ledger=[verdict(), retest()])
            self.assertFalse(self.merge().eligible)
            self.assertIn("needs a retest", reader.describe(PROFILE, self.snapshot | {"problems": []}))
            self.take(github=github(pr()), ledger=[verdict(), retest(), answer])
            self.assertTrue(self.merge().eligible, self.merge().reasons)
        self.take(github=github(pr()), ledger=[verdict(), retest(), verdict("FIX")])
        self.assertIn("latest verdict: FIX", self.merge().reasons[0])
        for other in (retest(retest=False), retest(head=B), retest(pr=8)):
            self.take(github=github(pr()), ledger=[verdict(), other])
            self.assertTrue(self.merge().eligible, other)

    def test_late_verdict_on_an_old_version_doesnt_hide_the_newest(self):
        self.take(github=github(pr()), ledger=[verdict(), verdict("FIX", head=B)])
        self.assertTrue(self.merge().eligible, self.merge().reasons)
        self.take(github=github(pr()), ledger=[verdict("FIX"), verdict(head=B)])
        self.assertIn("latest verdict: FIX", self.merge().reasons[0])

    def test_badly_written_verdict_is_unknown_not_fatal(self):
        for bad in (verdict(head="abc123"), verdict("LGTM")):
            self.take(github=github(pr()), ledger=[verdict(), bad])
            self.assertFalse(self.merge().eligible)
            self.assertIn("badly written", self.problems[0])

    def test_releases_and_features_are_not_builder_work(self):
        self.take(github=github(
            pr(1, base="main", head_branch="develop", title="Release"),
            pr(2, base="develop", head_branch="main", title="Bring back"),
            pr(3, base="develop", head_branch="feature/dark-mode", title="Dark mode"),
            pr(4, base="develop", head_branch="t-1-tweak"),
            pr(5, base="main", head_branch="hotfix/login", title="Fix sign-in")))
        self.assertEqual(self.snapshot["open_prs"], 2)
        self.assertEqual([p["design"] for p in self.snapshot["prs"]],
                         [None, None, "dark-mode", "dark-mode", "login"])

    def test_a_linked_workspace_names_the_ticket(self):
        space = {"repoId": "r", "linkedPR": {"number": 7}, "linkedLinearIssue": "T-4"}
        self.take(github=github(pr(title="Work", head_branch="x")), workspaces=[space])
        self.assertEqual(self.snapshot["prs"][0]["ticket"], "T-4")


    def test_the_main_ticket_is_never_work(self):
        created = event("tickets_created", tickets=["T-1", "T-2"], parent="T-100")
        space = {"repoId": "r", "linkedPR": {"number": 8}, "linkedLinearIssue": "T-100"}
        self.take(ledger=[created], plans=({"T-1": "dark-mode", "T-100": "dark-mode"}, {"dark-mode"}), workspaces=[space],
                  github=github(pr(), pr(8, title="T-100: Everything", head_branch="t-100")))
        self.assertEqual(set(self.snapshot["tickets"]), {"T-1", "T-2"})
        self.assertEqual([p["ticket"] for p in self.snapshot["prs"]], ["T-1", None])
        self.assertIn("no record of ticket T-100", " | ".join(self.start("T-100").reasons))


class Builders(AssembleCase):
    started = event("ticket_started", ticket="T-1", kind="build", branch="owner/t-1", dispatch="d")
    requested = event("review_requested", ticket="T-1", pr=7, head=A, round=1)
    live = {"dispatchId": "d", "resource": {"worktreeId": "r::/w/t-1"}}
    space = {"branch": "refs/heads/owner/t-1", "displayName": "t-1", "worktreeId": "r::/w/t-1"}

    def test_counts_until_the_pull_request_opens(self):
        self.take(building=[self.space])
        self.assertEqual(self.snapshot["builders_without_pr"], 1)
        self.assertFalse(self.start("T-1").eligible)
        self.take(building=[self.space], github=github(pr()), ledger=[self.started, self.requested], workers=[self.live])
        self.assertEqual(self.snapshot["builders_without_pr"], 0)
        self.take(building=[self.space], github=github(pr(open=False)))
        self.assertEqual(self.snapshot["builders_without_pr"], 1)

    def test_a_counted_builder_can_continue_even_above_both_limits(self):
        profile = base_profile()
        profile["limits"].update(max_builders=1, max_open_prs=6)
        loaded = cc.parse_profile(profile)
        start = self.started
        waiting = [pr(n, title=f"T-{n}: Work", head_branch=f"t-{n}") for n in range(10, 16)]

        def check(*, work=None, prs=waiting[:5], key="T-1", **fields):
            data = readings(ledger=[start], workers=[self.live], building=[self.space if work is None else work],
                            github=github(*prs), plans=({"T-1": "dark-mode", "T-2": "dark-mode"}, {"dark-mode"}))
            raw, _ = reader.assemble(loaded, data | fields, NOW)
            return cc.evaluate(loaded, cc.parse_snapshot(raw), cc.StartRequest("build", ticket=key), NOW)

        self.assertTrue(check().eligible)
        self.assertTrue(check(prs=[]).eligible)    # max_builders alone
        self.assertFalse(check(key="T-2").eligible)
        self.assertTrue(check(prs=waiting).eligible)
        self.assertFalse(check(prs=waiting, key="T-2").eligible)
        over = [self.space, {"worktreeId": "r::/extra"}]
        self.assertTrue(check(building=over).eligible)
        self.assertFalse(check(building=over, ledger=[]).eligible)
        self.assertFalse(check(building=over, key="T-2").eligible)
        self.assertFalse(check(ledger=[]).eligible)   # a name alone is no proof
        self.assertTrue(check(work=self.space | {"linkedLinearIssue": "T-2"}).eligible)
        unnamed = {"worktreeId": "r::/unknown"}
        self.assertFalse(check(work=unnamed).eligible)
        self.assertTrue(check(work=unnamed, workers=[{"dispatchId": "d", "resource": unnamed}]).eligible)
        self.assertFalse(check(work=unnamed, workers=[{"dispatchId": "old", "resource": unnamed}]).eligible)
        self.assertFalse(check(work=unnamed | {"linkedLinearIssue": "T-1"}, ledger=[]).eligible)
        self.assertFalse(check(usage={"claude": 100}).eligible)
        self.assertFalse(check(ledger=[start, event("crew_state", state="wrapping_up")]).eligible)

    def test_a_counted_pull_request_reuses_only_its_own_place(self):
        profile = base_profile()
        profile["limits"].update(max_builders=1, max_open_prs=6)
        loaded = cc.parse_profile(profile)
        waiting = [pr(n, title=f"T-{n}: Work", head_branch=f"t-{n}") for n in range(10, 16)]

        def check(prs, **fields):
            raw, _ = reader.assemble(loaded, readings(github=github(*prs), ledger=[self.requested]) | fields, NOW)
            return cc.evaluate(loaded, cc.parse_snapshot(raw), cc.StartRequest("build", ticket="T-1"), NOW)

        self.assertFalse(check(waiting).eligible)
        self.assertTrue(check([pr(), *waiting[:5]]).eligible)
        self.assertTrue(check([pr(), *waiting[:4]], building=[{"worktreeId": "r::/other"}]).eligible)
        self.assertTrue(check([pr(), *waiting]).eligible)
        self.assertFalse(check([*waiting, pr(16, title="T-16: Work", head_branch="t-16")]).eligible)
        other_builders = [{"worktreeId": "r::/other"}, {"worktreeId": "r::/extra"}]
        self.assertTrue(check([pr(), *waiting], building=other_builders).eligible)
        self.assertFalse(check([pr(), *waiting], building=other_builders, ledger=[]).eligible)
        self.assertFalse(check([pr(), *waiting[:5]], building=None).eligible)
        self.assertFalse(check([pr(), pr(8), *waiting[:4]], ledger=[self.requested, self.requested | {"pr": 8}]).eligible)
        self.assertFalse(check([pr(), *waiting[:5]], ledger=[]).eligible)
        link = {"repoId": "r", "linkedPR": {"number": 7}, "linkedLinearIssue": "T-1"}
        self.assertFalse(check([pr(), *waiting[:5]], ledger=[], workspaces=[link]).eligible)
        self.assertFalse(check([pr(head_branch="fork:team/t-1"), *waiting[:5]]).eligible)
        self.assertFalse(check([pr(open=False), *waiting]).eligible)
        self.assertTrue(check([pr(head_branch="unknown"), *waiting[:5]], ledger=[verdict("FIX")]).eligible)
        self.assertFalse(check([pr(), *waiting[:5]], ledger=[verdict(ticket="T-2"), verdict()]).eligible)

    def test_recorded_pr_number_survives_utf8_in_the_title_or_body(self):
        for fields in ({"title": "T-1: Use UTF-8"}, {"body": "Ticket: T-1\nHandle UTF-8 input"}):
            with self.subTest(fields=fields):
                self.take(github=github(pr(**fields), pr(8, title="T-3", head_branch="t-3")), ledger=[self.requested])
                self.assertTrue(self.start("T-1").eligible)

    def test_recorded_pr_number_wins_over_other_tickets_in_the_text_and_branch(self):
        other = event("tickets_created", tickets=["T-2"])
        change = pr(title="T-2: Follow-up", body="Ticket: T-1\nSee also T-2", head_branch="t-2")
        records = [other, self.started | {"ticket": "T-2", "branch": "t-2"}, self.requested]
        self.take(github=github(change, pr(8, title="T-3", head_branch="t-3")), ledger=records)
        self.assertTrue(self.start("T-1").eligible)
        self.assertFalse(self.start("T-2").eligible)

    def test_branch_fallback_cannot_cancel_an_existing_number_link(self):
        self.take(github=github(pr(), pr(8, head_branch="owner/t-1")), ledger=[self.started, self.requested])
        self.assertTrue(self.start("T-1").eligible)
        self.assertIsNone(self.parsed.prs[8].capacity_ticket)

    def test_only_a_unique_latest_recorded_branch_can_stand_in_for_a_missing_number(self):
        hub = github(pr(head_branch="owner/t-1", title="T-2: Work", body="Ticket: T-2"), pr(8, title="T-3", head_branch="t-3"))
        self.take(github=hub, ledger=[self.started])
        self.assertTrue(self.start("T-1").eligible)
        self.assertFalse(self.start("T-2").eligible)
        for extra in (self.started | {"branch": "new"}, self.started | {"ticket": "T-2"},
                      self.requested | {"ticket": "T-2"}):
            self.take(github=hub, ledger=[self.started, extra])
            self.assertFalse(self.start("T-1").eligible)
        self.take(github=hub, ledger=[self.started, self.requested, self.requested | {"ticket": "T-2"}])
        self.assertFalse(self.start("T-1").eligible)
        self.assertFalse(self.start("T-2").eligible)

    def test_running_dispatch_survives_utf8_and_other_keys_in_names(self):
        for branch, name in (("t-1-fix-utf-8", "T-1"), ("owner/t-1", "T-1 and T-2")):
            with self.subTest(branch=branch, name=name):
                work = self.space | {"branch": "refs/heads/" + branch, "displayName": name}
                self.take(building=[work], ledger=[self.started | {"branch": branch}], workers=[self.live])
                self.assertTrue(self.start("T-1").eligible)

    def test_a_dispatch_recorded_for_two_tickets_proves_neither(self):
        records = [self.started, self.started | {"ticket": "T-2"}]
        for ledger in (records, [*records, records[1] | {"dispatch": "new"}]):
            self.take(building=[self.space], ledger=ledger, workers=[self.live])
            self.assertFalse(self.start("T-1").eligible)
            self.assertFalse(self.start("T-2").eligible)

    def test_another_tickets_open_branch_cannot_hide_a_builder(self):
        work = self.space | {"branch": "refs/heads/t-2", "displayName": "T-2"}
        self.take(building=[work], workers=[self.live], github=github(pr(head_branch="t-2")),
                  ledger=[self.started, self.requested | {"ticket": "T-2"}])
        self.assertEqual(self.snapshot["builders_without_pr"], 1)
        self.assertTrue(self.start("T-1").eligible)

    def test_a_reader_name_cannot_hide_a_recorded_builder(self):
        project = Path.cwd().resolve()
        main = {"repoId": "r", "isMainWorktree": True, "path": str(project)}
        work = self.space | {"repoId": "r", "displayName": "review-7-tests"}
        found = reader.builder_workspaces([main, work], [self.live], project, "claude", [self.started])
        self.assertEqual(found, [work])

    def test_a_matching_branch_without_a_dispatch_cannot_remove_a_builder_from_the_count(self):
        self.take(building=[self.space], github=github(pr(head_branch="owner/t-1")), ledger=[self.requested])
        self.assertEqual(self.snapshot["builders_without_pr"], 1)

    def test_branch_and_issue_cannot_replace_the_latest_dispatch(self):
        work = self.space | {"linkedLinearIssue": "T-1"}
        for workers in ([], [self.live], [self.live | {"dispatchId": "other"}]):
            self.take(ledger=[self.started, self.started | {"dispatch": "new"}], building=[work], workers=workers)
            self.assertFalse(self.start("T-1").eligible)

    def test_unrelated_title_does_not_cancel_an_independent_place(self):
        mention = pr(8, title="T-1: Mention", head_branch="other")
        self.take(github=github(pr(), mention), ledger=[self.requested])
        self.assertTrue(self.start("T-1").eligible)
        self.take(github=github(mention, pr(9, title="T-3: Work", head_branch="t-3")),
                  ledger=[self.started], building=[self.space], workers=[self.live])
        self.assertEqual(self.snapshot["builders_without_pr"], 1)
        self.assertTrue(self.start("T-1").eligible)

    def test_quick_fix_can_continue_in_its_extra_builder_place(self):
        fix = event("tickets_created", tickets=["T-1"], quick_fix=True)
        self.take(ledger=[fix, self.started], building=[self.space, {"worktreeId": "r::/other"}], workers=[self.live])
        self.assertEqual(self.snapshot["builders_without_pr"], 2)
        self.assertTrue(self.start("T-1").eligible)

    def test_unnamed_builder_still_counts(self):
        self.take(building=[{"worktreeId": "r::/elsewhere"}], github=github(pr()))
        self.assertEqual(self.snapshot["builders_without_pr"], 1)

    def test_whose_workspace_it_is(self):
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder).resolve()
            spaces = [{"worktreeId": "r::main", "repoId": "r", "path": str(project), "isMainWorktree": True},
                      {"worktreeId": "r::b", "repoId": "r", "bot": "Builder"},
                      {"worktreeId": "r::n", "repoId": "r"},
                      {"worktreeId": "r::v", "repoId": "r", "bot": "Reviewer"},
                      {"worktreeId": "o::x", "repoId": "o"}]
            workers = [{"projection": {"workspace": {"id": i}}} for i in
                       ("r::main", "r::b", "r::b", "r::n", "r::v", "o::x", "r::remote", "folder:1", None)]
            workers.append({"projection": {"workspace": {"id": "r::critic"}, "provider": {"id": "codex"}}})
            # The Reviewer's readers, in a project that uses Claude alone.
            spaces.append({"worktreeId": "r::/w/review-7-tests", "repoId": "r", "displayName": "Second"})
            spaces.append({"worktreeId": "r::/w/critic-dark-mode-1", "repoId": "r", "displayName": "Critic"})
            workers += [{"projection": {"workspace": {"id": i}, "provider": {"id": "claude"}}}
                        for i in ("r::/w/review-7-tests", "r::/remote/review-8-maintainability", "r::/w/critic-dark-mode-1",
                                  "r::/remote/critic-login-2")]
            found = reader.builder_workspaces(spaces, workers, project, "claude")
            self.assertEqual([w["worktreeId"] for w in found], ["r::b", "r::n", "r::remote"])
            with self.assertRaises(SourceError):
                reader.builder_workspaces(spaces, workers, project / "other", "claude")


class Designs(AssembleCase):
    def state(self, *events, **fields):
        design = self.take(ledger=list(events), **fields)["designs"]["dark-mode"]
        return design["on_staging"], design["g3_approved"]

    def test_from_staging_to_live(self):
        staged, approved = event("staged", pr=3), event("g3_approved")
        shipped = event("released", sha=B, designs=["dark-mode"])
        self.assertEqual(self.state(), (False, False))
        self.assertEqual(self.state(staged), (True, False))
        self.assertEqual(self.state(staged, approved), (True, True))
        self.assertEqual(self.state(staged, approved, event("staged", pr=4)), (True, False))
        self.assertEqual(self.state(staged, event("dropped", pr=5)), (False, False))
        self.assertEqual(self.state(staged, approved, shipped), (False, True))
        undone = event("rolled_back", env="production", **{"from": B, "to": A})
        self.assertEqual(self.state(staged, approved, shipped, undone), (True, False))
        vague = event("rolled_back", env="production", design=None)     # no version, no design: guess nothing
        self.assertEqual(self.state(staged, approved, shipped, vague), (False, True))
        self.assertEqual(self.state(staged, approved, shipped, event("hotfix_released", design="login"), vague), (False, True))

    def test_quick_fix_approval_is_for_one_version(self):
        fix = pr(5, base="main", head_branch="hotfix/login")
        approved = event("hotfix_approved", design="login", pr=5, head=A)
        self.take(ledger=[approved], github=github(fix))
        self.assertTrue(self.snapshot["designs"]["login"]["hotfix_approved"])
        self.take(ledger=[approved], github=github(fix | {"head_sha": B}))
        self.assertFalse(self.snapshot["designs"]["login"]["hotfix_approved"])

    # Only the crew's rules changed: reviewed and merged, with no ticket, no plan and no `staged` line.
    RULES = {"number": 3, "title": "Newer block list", "head_branch": "someone/crew-rules",
             "merged_at": "2026-12-23T14:30:00Z", "only_rules": True}
    REVIEWED = [event("crew_state", state="working"), *(event(kind, design="crew-rules", pr=3, head=A, ticket=None, **more)
                for kind, more in (("review_requested", {}), ("review_started", {}), ("verdict", {"verdict": "PASS"}),
                                   ("merged", {"into": "develop"})))]

    def slot(self, *more, merged=RULES, ledger=REVIEWED, **fields):
        """May the next feature go into staging after this merge?"""
        feature = pr(9, base="develop", head_branch="feature/dark-mode", title="Dark mode")
        checked = verdict(pr=9, ticket=None)
        self.take(ledger=[*ledger, *more, checked], github=github(feature, into_staging=[merged]), **fields)
        return self.merge(9)

    def test_only_the_crews_rules_dont_take_the_slot(self):
        self.assertTrue(self.slot().eligible, self.slot().reasons)
        self.assertEqual(self.problems, [])
        self.assertTrue(self.slot(event("nudged", design="crew-rules")).eligible)
        self.assertTrue(self.slot(event("hold_started", design="crew-rules", hold="hold-1", tickets=[])).eligible)
        # Nobody recorded anything about it.
        self.assertTrue(self.slot(ledger=self.REVIEWED[:1]).eligible)
        # A second one is still in review, or was closed.
        self.assertTrue(self.slot(event("review_requested", design="crew-rules", pr=4, head=B)).eligible)

    def test_rules_with_anything_of_the_app_take_the_slot(self):
        for known in ({"only_rules": False}, {"only_rules": None}):
            decision = self.slot(merged=self.RULES | known)
            self.assertFalse(decision.eligible)
            self.assertIn("crew-rules", " ".join(decision.reasons))
            self.assertIn("#3 went into develop", self.problems[0])
        # A second pull request of the same name brought app code.
        self.assertFalse(self.slot(event("merged", design="crew-rules", pr=4, head=B, into="develop")).eligible)

    def test_rules_with_a_feature_behind_them_take_the_slot(self):
        for line in (event("idea_started", design="crew-rules", title="Look"), event("g1_approved", design="crew-rules"),
                     event("tickets_created", design="crew-rules", tickets=["T-5"]),
                     event("card_sent", design="crew-rules", card="c"), event("staged", design="crew-rules", pr=3),
                     event("ticket_started", design="crew-rules", ticket="T-5"),
                     event("hold_started", design="crew-rules", hold="hold-1", tickets=["T-5"]),
                     event("review_requested", design=None, ticket="T-5", pr=3)):
            with self.subTest(line=line["event"]):
                self.assertFalse(self.slot(line).eligible)
        for pull in ({"head_branch": "feature/crew-rules"}, {"head_branch": "tweak/crew-rules"}, {"title": "T-1: Rules"},
                     {"head_branch": "someone/t-1-rules"}, {"title": "Take out `look`"}):
            with self.subTest(pull=pull):
                self.assertFalse(self.slot(merged=self.RULES | pull).eligible)
        workspace = {"repoId": "r", "linkedPR": {"number": 3}, "linkedLinearIssue": "T-1"}
        self.assertFalse(self.slot(workspaces=[workspace]).eligible)
        # The project's own folder isn't among the workspaces, so nobody can tell whose link it is.
        self.assertFalse(self.slot(workspaces=[workspace], repo_id=None).eligible)
        self.assertFalse(self.slot(repo_id=None).eligible)
        # Linked to a feature's main ticket.
        main = event("tickets_created", design="look", tickets=["T-5"], parent="T-9")
        self.assertTrue(self.slot(main).eligible, self.slot(main).reasons)
        self.assertFalse(self.slot(main, workspaces=[workspace | {"linkedLinearIssue": "T-9"}]).eligible)
        self.assertTrue(self.slot(main, workspaces=[workspace | {"linkedLinearIssue": "T-9", "repoId": "other"}]).eligible)
        self.assertFalse(self.slot(plans=({}, {"crew-rules"})).eligible)
        self.assertFalse(self.slot(plans=None).eligible)
        self.assertFalse(self.slot(workspaces=None).eligible)

    def test_a_feature_without_a_staged_line_takes_the_slot(self):
        look = {"number": 3, "title": "Look", "head_branch": "feature/look", "merged_at": "2026-12-23T14:30:00Z",
                "only_rules": False}
        merged = event("merged", design="look", pr=3, head=A, into="develop")
        self.assertFalse(self.slot(merged, merged=look, ledger=self.REVIEWED[:1]).eligible)

    def test_undone_quick_fix_doesnt_take_the_slot(self):
        self.take(ledger=[event("hotfix_released", design="login", sha=B),
                          event("rolled_back", design="login", env="production", **{"from": B, "to": A})])
        self.assertFalse(self.snapshot["designs"]["login"]["on_staging"])

    def test_unrecorded_merge_into_staging_blocks_a_release(self):
        merged = {"number": 3, "title": "Dark mode", "head_branch": "feature/dark-mode",
                  "merged_at": "2026-12-23T14:30:00Z"}
        release = pr(9, base="main", head_branch="develop", head_sha=C, title="Release")
        hub = github(release, into_staging=[merged])
        self.assertEqual(self.state(event("g1_approved"), github=hub)[0], None)
        self.assertFalse(self.merge(9).eligible)
        self.state(event("staged", pr=3), event("g3_approved"), github=hub)
        self.assertTrue(self.merge(9).eligible, self.merge(9).reasons)
        # Recorded as merged, it still needs a `staged` line after it. That one line covers all there is.
        def recorded(number, minute):
            return event("merged", pr=number, head=A, into="develop", ts=f"2026-12-23T14:{minute}:00Z")
        two = github(release, into_staging=[merged, merged | {"number": 4}])
        self.assertIsNone(self.state(event("g1_approved"), recorded(3, 30), github=hub)[0])
        self.assertIn("#3 went into develop, but the ledger has no `staged` line after it", self.problems[0])
        self.assertIsNone(self.state(event("staged", pr=3), event("g3_approved"), recorded(4, 31), github=two)[0])
        self.state(event("g1_approved"), recorded(3, 30), recorded(4, 31), event("staged", pr=4), event("g3_approved"), github=two)
        self.assertTrue(self.merge(9).eligible, self.merge(9).reasons)
        # Another idea's `staged` line says nothing about this one.
        self.assertIsNone(self.state(event("g1_approved"), recorded(3, 30), event("staged", pr=4, design="login"),
                                     github=hub)[0])
        # Before the last release, or before the ledger began, it's settled.
        self.assertEqual(self.state(event("released", ts="2026-12-23T14:45:00Z"), github=hub)[0], False)
        odd = merged | {"title": "Odd", "head_branch": "odd"}
        self.take(ledger=[event("g1_approved")], github=github(into_staging=[odd]))
        self.assertIsNone(self.snapshot["designs"]["#3"]["on_staging"])


    def test_dropped_before_staging_isnt_left_active(self):
        for stage in ("design", "plan", "build"):
            with self.subTest(stage):
                drop = event("dropped", pr=None, stage=stage)
                self.assertEqual(self.state(event("g1_approved"), drop), (False, False))
                self.assertEqual(self.problems, [])
        # It frees nothing and blocks nothing: another design can use the slot.
        other = pr(3, base="develop", head_branch="feature/login", title="Login")
        self.take(ledger=[event("g2_approved"), drop, verdict(design="login", ticket=None, pr=3)],
                  github=github(other))
        self.assertTrue(self.merge(3).eligible, self.merge(3).reasons)

    def test_dropped_quick_fix_loses_its_thumbs_up(self):
        fix = pr(5, base="main", head_branch="hotfix/login")
        approved = event("hotfix_approved", design="login", pr=5, head=A)
        passed = verdict(design="login", pr=5)
        self.take(ledger=[passed, approved], github=github(fix))
        self.assertTrue(self.merge(5).eligible, self.merge(5).reasons)
        self.take(ledger=[passed, approved, event("dropped", design="login", pr=None, stage="build")],
                  github=github(fix))
        self.assertIn("was cancelled", self.merge(5).reasons[0])
        for gone in (event("dropped", design="login", pr=None, stage="build"), event("cancel_requested", design="login")):
            revived = event("tickets_created", design="login", tickets=["T-1"])
            self.take(ledger=[passed, approved, gone, revived], github=github(fix))
            self.assertIn("one-tap thumbs-up", self.merge(5).reasons[0])

    def test_cancelled_work_cant_start(self):
        created = event("tickets_created", tickets=["T-1", "T-2"])

        def cancelled(*events):
            tickets = self.take(ledger=[created, *events])["tickets"]
            return [key for key in ("T-1", "T-2") if tickets[key]["cancelled"]]
        self.assertEqual(cancelled(), [])
        self.assertEqual(cancelled(event("ticket_cancelled", ticket="T-1", reason="Not needed")), ["T-1"])
        self.assertIn("was cancelled", self.start("T-1").reasons[0])
        self.assertTrue(self.start("T-2").eligible)
        self.assertEqual(cancelled(event("architect_call", ticket="T-2", call="drop")), ["T-2"])
        self.assertEqual(cancelled(event("architect_call", ticket="T-2", call="split")), [])
        dropped = event("dropped", pr=None, stage="build")
        self.assertEqual(cancelled(dropped), ["T-1", "T-2"])
        self.assertEqual(cancelled(dropped | {"design": "login"}), [])
        self.assertEqual(cancelled(dropped, created), [])

    def test_cancel_stops_everything_until_revived(self):
        created, cancel = event("tickets_created", tickets=["T-1"]), event("cancel_requested", reason="Changed mind")
        whole = pr(8, base="develop", head_branch="feature/dark-mode", title="Dark mode")
        hub = github(pr(), whole)
        before = [created, event("g2_approved"), verdict(), verdict(ticket=None, pr=8)]
        self.take(ledger=before, github=hub)
        self.assertTrue(self.start().eligible and self.merge(7).eligible and self.merge(8).eligible)
        for after in ([], [event("ticket_started", ticket="T-1", kind="fix")], [event("dropped", pr=None, stage="build")]):
            self.take(ledger=[*before, cancel, *after], github=hub)
            for decision in (self.start(), self.merge(7), self.merge(8)):
                self.assertIn("was cancelled", decision.reasons[0])
        for revival in (created, event("g2_approved")):
            self.take(ledger=[*before, cancel, revival], github=hub)
            self.assertTrue(self.start().eligible and self.merge(7).eligible and self.merge(8).eligible)
            self.take(ledger=[*before, cancel, revival | {"design": "login"}], github=hub)
            self.assertFalse(self.merge(7).eligible)

    def test_cancel_on_staging_blocks_the_release_until_taken_out(self):
        approved = [event("staged", pr=8), event("g3_approved")]
        cancel = event("cancel_requested", reason="Changed mind")
        release = pr(9, base="main", head_branch="develop", head_sha=C, title="Release")
        # gh names the branch of a take-out like this, and the Release bot sets the title.
        out = pr(10, base="develop", head_branch="revert-8-feature/dark-mode", title="Take out `dark-mode`")
        hub = github(release, out)
        self.assertEqual(self.state(*approved, github=hub), (True, True))
        self.assertTrue(self.merge(9).eligible, self.merge(9).reasons)
        self.assertEqual(self.state(*approved, cancel, github=hub), (True, False))
        self.assertIn("taken out", self.merge(9).reasons[0])
        self.assertIn("On staging: dark-mode, cancelled, to be taken out",
                      reader.describe(PROFILE, self.snapshot | {"problems": []}))
        # Another feature waiting there doesn't hold the take-out up.
        passed = verdict(ticket=None, pr=10, integration=True)
        self.take(ledger=[*approved, event("staged", design="login", pr=6), cancel, passed], github=hub)
        self.assertTrue(self.merge(10).eligible, self.merge(10).reasons)
        entry = self.snapshot["prs"][1]
        self.assertEqual((entry["takes_out"], entry["ticket"], entry["design"]), (True, None, "dark-mode"))
        self.assertEqual(self.snapshot["open_prs"], 0)
        self.assertEqual(self.state(*approved, cancel, event("dropped", pr=10, stage="staging"),
                                    github=github(release))[0], False)
        self.assertTrue(self.merge(9).eligible, self.merge(9).reasons)

    def test_a_title_alone_isnt_a_take_out(self):
        cancelled = [event("staged", pr=8), event("cancel_requested", reason="x")]
        for fields in ({"title": "Take out `login`"}, {"title": "Dark mode"}, {"base": "feature/dark-mode"},
                       {"head_branch": "feature/dark-mode"}):
            entry = pr(**({"base": "develop", "title": "Take out `dark-mode`"} | fields))
            self.take(ledger=[*cancelled, verdict()], github=github(entry))
            self.assertFalse(self.snapshot["prs"][0]["takes_out"], fields)
            self.assertFalse(self.merge().eligible, fields)
        self.take(ledger=[event("cancel_requested"), verdict()],      # never reached staging
                  github=github(pr(base="develop", title="Take out `dark-mode`")))
        self.assertIn("was cancelled", self.merge().reasons[0])

    # ---- undoing

    def test_undo_touches_only_what_was_undone(self):
        ledger = [event("staged", design="tint", pr=2), event("g3_approved", design="tint"),
                  event("released", design="tint", sha=B, designs=["tint"]),
                  event("staged", pr=3), event("g3_approved"), event("merged", pr=4, head=C, into="main")]

        def after(*more):
            designs = self.take(ledger=[*ledger, *more])["designs"]
            return [(designs[s]["on_staging"], designs[s]["g3_approved"], designs[s]["undone"])
                    for s in ("tint", "dark-mode")]
        live, broken = (False, True, False), (True, False, True)
        # The deploy failed, so nothing says `released` for that version.
        failed = event("rolled_back", env="production", **{"from": C, "to": B})
        self.assertEqual(after(failed), [live, broken])
        self.assertEqual(after(event("released", sha=C, designs=["dark-mode"]), failed), [live, broken])
        # A quick fix undone touches neither, live or failed.
        for fix in ([event("hotfix_released", design="tint", sha=D)], []):
            undone = event("rolled_back", design="tint", env="production", **{"from": D, "to": B})
            merged = event("merged", design="tint", pr=5, head=D, into="main")
            self.assertEqual(after(event("hotfix_approved", design="tint", pr=5, head=D), merged, *fix, undone)[0], live)

    def test_undone_quick_fix_that_never_needed_an_ok(self):
        self.assertEqual(self.state(event("rolled_back", env="production", **{"from": D, "to": B})), (False, False))

    def test_a_quick_fix_never_ends_an_undo(self):
        undone = [event("staged", pr=3), event("g3_approved"), event("released", sha=B, designs=["dark-mode"]),
                  event("rolled_back", env="production", **{"from": B, "to": A})]
        for slug in ("login", "dark-mode"):
            fix = [event("tickets_created", design=slug, tickets=["T-9"], quick_fix=True),
                   event("hotfix_approved", design=slug, pr=5, head=D), event("hotfix_released", design=slug, sha=D),
                   event("merged", design=slug, pr=6, head=C, into="develop", merge_back=True),
                   event("all_clear", design=slug, env="production", sha=D)]
            for done in range(len(fix) + 1):
                design = self.take(ledger=[*undone, *fix[:done]])["designs"]["dark-mode"]
                self.assertEqual((design["undone"], design["on_staging"]), (True, True), (slug, done))
            # "Nothing to fix": the same work is recorded as staged again.
            design = self.take(ledger=[*undone, *fix, event("staged", pr=3)])["designs"]["dark-mode"]
            self.assertEqual((design["undone"], design["g3_approved"]), (False, False))

    def test_an_abandoned_quick_fix_doesnt_hide_a_later_undo(self):
        self.take(ledger=[event("hotfix_approved", pr=5, head=D), event("merged", pr=5, head=D, into="main"),
                          event("staged", pr=3), event("g3_approved"),
                          event("rolled_back", env="production", **{"from": C, "to": B})])
        design = self.snapshot["designs"]["dark-mode"]
        self.assertEqual((design["undone"], design["g3_approved"]), (True, False))

    def test_a_cancelled_designs_quick_fix_gets_through_and_nothing_else_of_it(self):
        created = event("tickets_created", tickets=["T-1"])
        fix = event("tickets_created", tickets=["T-9"], quick_fix=True)
        hub = github(pr(5, base="main", head_branch="hotfix/dark-mode", title="T-9: Fix"),
                     pr(6, base="develop", head_branch="main", title="Bring the fix back"),
                     pr(7), pr(8, base="develop", head_branch="feature/dark-mode", title="Dark mode"),
                     pr(9, base="main", head_branch="develop", head_sha=C, title="Release"),
                     pr(11, base="develop", head_branch="t-9-more", title="T-9: More"))
        reviews = [verdict(ticket=t, pr=n) for n, t in ((5, "T-9"), (7, "T-1"), (8, None), (11, "T-9"))]
        for before in ([event("g1_approved")], [event("g1_approved"), event("g2_approved")]):
            for gone in (event("cancel_requested", reason="x"), event("dropped", pr=None, stage="build")):
                ledger = [*before, created, event("staged", pr=3), gone, fix, *reviews]
                self.take(ledger=ledger, github=hub)
                self.assertTrue(self.snapshot["designs"]["dark-mode"]["cancelled"])
                self.assertTrue(self.start("T-9").eligible, self.start("T-9").reasons)
                self.assertTrue(self.merge(6).eligible, self.merge(6).reasons)
                self.assertIn("one-tap thumbs-up", self.merge(5).reasons[0])
                for decision in (self.start("T-1"), *map(self.merge, (7, 8, 9, 11))):
                    self.assertIn("cancelled", decision.reasons[0])
                self.take(ledger=[*ledger, event("hotfix_approved", pr=5, head=A)], github=hub)
                self.assertTrue(self.merge(5).eligible, self.merge(5).reasons)
                # Cancelled itself, it stops like any other ticket.
                self.take(ledger=[*ledger, event("hotfix_approved", pr=5, head=A),
                                  event("ticket_cancelled", ticket="T-9", reason="x")], github=hub)
                self.assertFalse(self.start("T-9").eligible or self.merge(5).eligible)

    def test_an_unshipped_quick_fix_doesnt_take_the_undo(self):
        ledger = [event("staged", pr=3), event("g3_approved"), event("hotfix_approved", pr=5, head=D)]
        undo = event("rolled_back", env="production", **{"from": C, "to": B})
        for more, credited in (([], True), ([event("merged", pr=4, head=C, into="main")], True),
                               ([event("merged", pr=5, head=D, into="main")], False)):
            design = self.take(ledger=[*ledger, *more, undo])["designs"]["dark-mode"]
            self.assertEqual((design["undone"], design["g3_approved"]), (credited, not credited), more)

    def test_undone_work_needs_its_fix_on_staging_first(self):
        release = github(pr(9, base="main", head_branch="develop", head_sha=C, title="Release"))
        ledger = [event("staged", pr=3), event("g3_approved"),
                  event("rolled_back", env="production", **{"from": C, "to": B}), event("g3_approved")]
        self.take(ledger=ledger, github=release)
        self.assertIn("undone", self.merge(9).reasons[0])
        self.assertIn("On staging: dark-mode, undone, waiting for its fix",
                      reader.describe(PROFILE, self.snapshot | {"problems": []}))
        ledger += [event("tickets_created", tickets=["T-9"]), event("staged", pr=5)]
        self.take(ledger=ledger, github=release)
        self.assertIn("final thumbs-up", self.merge(9).reasons[0])
        self.take(ledger=[*ledger, event("g3_approved")], github=release)
        self.assertTrue(self.merge(9).eligible, self.merge(9).reasons)

    # ---- the owner changing their mind, and milestones

    def test_reopened_design_stays_on_staging_without_its_final_ok(self):
        done = [event("staged", pr=3), event("g3_approved")]
        self.assertEqual(self.state(*done, event("design_reopened", reason="Bigger")), (True, False))

    def test_next_milestone_needs_its_own_final_ok(self):
        done = [event("staged", pr=3), event("g3_approved"), event("released", sha=B, designs=["dark-mode"])]
        self.assertEqual(self.state(*done, event("live_announced"), event("next_milestone")), (False, False))

    PART = [event("staged", pr=3), event("g3_approved"), event("next_milestone")]

    def part(self, *events):
        """What the ledger says of dark-mode: is it on staging, approved for a release, approved for the slot?"""
        found = reader.design_states(events)["dark-mode"]
        return found["on_staging"], found["g3_approved"], bool(reader.slot_approved(found))

    def test_an_approved_part_frees_the_slot_until_the_next_one_is_staged(self):
        """The whole way: a part approved, another feature on staging, and then the next part."""
        whole = {"head_sha": A, "base_sha": D, "base": "develop"}
        merges = github(pr(20, head_branch="feature/export", title="Export", **whole),
                        pr(21, head_branch="feature/dark-mode", title="Dark mode, part two", **whole),
                        pr(22, head_branch="feature/search", title="Search", **whole),
                        pr(9, base="main", head_branch="develop", head_sha=C, title="Release"))
        passed = [event("verdict", design=slug, pr=number, head=A, base_sha=D, verdict="PASS")
                  for number, slug in ((20, "export"), (21, "dark-mode"), (22, "search"))]
        ledger = [*passed, event("tickets_created", tickets=["T-1"]), event("g2_approved", milestone="One")]

        def goes(*more):
            """Which of the three features, and the release, may merge once these lines are added too."""
            ledger.extend(more)
            self.take(ledger=ledger, github=merges, plans=({}, set()))
            return [self.merge(number).eligible for number in (20, 21, 22, 9)]
        self.assertEqual(goes(event("staged", pr=3, sha=C)), [False, True, False, False])
        self.assertEqual(goes(event("g3_approved", milestone="One")), [True, True, True, True])
        self.assertEqual(goes(event("next_milestone")), [True, True, True, False])      # no release on the old OK
        plan = [event("tickets_created", tickets=["T-2"]), event("g2_approved", milestone="Two", last=True)]
        self.assertEqual(goes(*plan), [True, True, True, False])
        self.assertIn("On staging: dark-mode, approved, the next part is still to come",
                      reader.describe(PROFILE, self.snapshot | {"problems": []}))
        self.assertEqual(goes(event("staged", design="export", pr=20, sha=C)), [True, False, False, False])
        self.assertIn("for your thumbs-up (export)", self.merge(21).reasons[0])
        self.assertEqual(goes(event("g3_approved", design="export")), [True, True, True, False])
        self.assertIn("for the dark-mode design", self.merge(9).reasons[0])
        self.assertEqual(goes(event("staged", pr=21, sha=C)), [False, True, False, False])
        self.assertIn("for your thumbs-up (dark-mode)", self.merge(22).reasons[0])
        self.assertEqual(goes(event("g3_approved", milestone="Two")), [True, True, True, True])

    def test_the_next_part_takes_the_slot_before_anybody_recorded_it(self):
        merged = {"number": 21, "title": "Dark mode", "head_branch": "feature/dark-mode", "merged_at": "2026-12-23T14:30:00Z"}
        self.take(ledger=self.PART, github=github(pr(20, base="develop", head_branch="feature/export"), into_staging=[merged]))
        self.assertIn("unknown whether these designs are on develop", self.merge(20).reasons[-1])

    def test_an_old_ok_never_counts_for_new_work(self):
        self.assertEqual(self.part(*self.PART), (True, False, True))
        self.assertEqual(self.part(*self.PART, event("next_milestone")), (True, False, True))   # recorded twice
        self.assertEqual(self.part(*self.PART, event("staged", pr=5)), (True, False, False))
        self.assertEqual(self.part(*self.PART, event("staged", pr=5), event("next_milestone")), (True, False, False))
        self.assertEqual(self.part(event("staged", pr=3), event("next_milestone")), (True, False, False))
        self.assertEqual(self.part(event("g3_approved"), event("next_milestone"), event("staged", pr=3)), (True, False, False))

    def test_what_was_reopened_cancelled_or_undone_holds_the_slot_after_a_next_milestone(self):
        reopened, approved = event("design_reopened", reason="Bigger"), event("g2_approved")
        cancel, dropped = event("cancel_requested", reason="x"), event("dropped", pr=None, stage="build")
        broke = event("rolled_back", env="staging", **{"from": B, "to": A})
        for more in ([reopened], [reopened, approved], [reopened, event("next_milestone")], [cancel], [cancel, approved],
                     [dropped], [dropped, approved], [broke], [broke, event("next_milestone")]):
            with self.subTest([e["event"] for e in more]):
                self.assertEqual(self.part(*self.PART, *more), (True, False, False))
        self.assertEqual(self.part(*self.PART, event("dropped", pr=9, stage="staging")), (False, False, False))
        live = event("released", sha=B, designs=["dark-mode"])
        undo = event("rolled_back", env="production", **{"from": B, "to": A})
        for ledger in ([*self.PART[:2], live, self.PART[2], undo], [*self.PART, live, undo], [*self.PART, undo]):
            self.assertEqual(self.part(*ledger), (True, False, False))
            self.assertTrue(reader.design_states(ledger)["dark-mode"]["undone"])

    def test_next_milestone_after_trouble_doesnt_free_the_slot(self):
        """The same as last line: a late OK says nothing about what was reopened, cancelled or broken before it."""
        staged, approved, following = self.PART
        again, broke = event("g2_approved"), event("rolled_back", env="staging", **{"from": B, "to": A})
        reopened, cancel = event("design_reopened", reason="Bigger"), event("cancel_requested", reason="x")
        dropped = event("dropped", pr=None, stage="build")
        undone = [event("released", sha=B, designs=["dark-mode"]), event("rolled_back", env="production", **{"from": B, "to": A})]
        for lines in ([approved, broke], [broke, approved], [reopened, approved], [approved, reopened, approved],
                      [reopened, approved, again], [cancel, approved, again], [dropped, approved, again],
                      [cancel, dropped, approved, again], [approved, *undone, approved]):
            with self.subTest([e["event"] for e in lines]):
                self.assertEqual(self.part(staged, *lines, following), (True, False, False))
                self.assertEqual(self.part(staged, *lines, following, again), (True, False, False))
                self.take(ledger=[staged, *lines, following, again, event("verdict", design="export", pr=20, head=A, base_sha=D,
                                                                         verdict="PASS")],
                          github=github(pr(20, base="develop", head_branch="feature/export")))
                self.assertFalse(self.merge(20).eligible)
                # New work on staging, with its own OK, ends it.
                self.assertEqual(self.part(staged, *lines, staged, approved, following), (True, False, True))
        for late in (cancel, dropped):      # the OK, `next_milestone`, and only then wanted after all
            self.assertEqual(self.part(staged, late, approved, following, again), (True, False, False))

    def test_a_quick_fix_leaves_an_approved_part_as_it_is(self):
        fix = [event("tickets_created", tickets=["T-9"], quick_fix=True), event("hotfix_approved", pr=9, head=A),
               event("merged", pr=9, head=A, into="main"), event("hotfix_released", pr=9, sha=B),
               event("rolled_back", env="production", **{"from": B, "to": A})]
        for lines in range(len(fix) + 1):
            self.assertEqual(self.part(*self.PART, *fix[:lines]), (True, False, True))
        self.assertEqual(reader.shipping_designs([*self.PART, *fix[:3]], "main"), set())

    def test_online_an_approved_part_waits_for_its_release_as_before(self):
        self.assertEqual(reader.shipping_designs(self.PART, "main"), set())
        release = event("merged", pr=9, head=C, into="main")
        self.assertEqual(reader.shipping_designs([*self.PART[:2], release, self.PART[2]], "main"), {"dark-mode"})
        self.assertEqual(reader.shipping_designs([*self.PART[:2], release, self.PART[2], event("staged", pr=5)], "main"), set())

    def test_late_tickets_dont_revive_an_unapproved_plan(self):
        late = event("tickets_created", tickets=["T-1"])
        dropped = event("dropped", pr=None, stage="plan")
        for before in ([event("g1_approved")], [event("g1_approved"), event("g2_approved"), event("next_milestone")]):
            self.take(ledger=[*before, dropped, late])
            self.assertIn("was cancelled", self.start().reasons[0])
            self.take(ledger=[*before, dropped, late, event("g2_approved")])
            self.assertTrue(self.start().eligible, self.start().reasons)

    # ---- cancelled code that is still in staging

    MERGED = {"number": 8, "title": "Dark mode", "head_branch": "feature/dark-mode", "merged_at": "2026-12-23T14:30:00Z"}

    def at(self, minute, kind, **fields):
        return event(kind, **({"ts": f"2026-12-23T14:{minute}:00Z"} | fields))

    def test_cancelled_code_in_staging_blocks_the_release_however_it_was_recorded(self):
        release = pr(9, base="main", head_branch="develop", head_sha=C, title="Release")
        merged, staged = (self.at(31, kind, pr=8, **f) for kind, f in
                          (("merged", {"head": A, "into": "develop"}), ("staged", {})))
        cancel = self.at(35, "cancel_requested", reason="x")
        drops = [[], *([self.at(40, "dropped", pr=n, stage=stage)] for n, stage in
                       ((8, "build"), (None, "build"), (8, "staging"), (None, "staging")))]
        for recorded in ([merged], [merged, staged], []):       # a power cut can lose either line
            for dropped in drops:
                with self.subTest(recorded=recorded, dropped=dropped):
                    ledger = [event("g2_approved"), *recorded, cancel, *dropped]
                    self.take(ledger=ledger, github=github(release, into_staging=[self.MERGED]))
                    self.assertIn("cancelled and has to be taken out", self.merge(9).reasons[0])
                    out = self.MERGED | {"number": 10, "title": "Take out `dark-mode`", "merged_at": "2026-12-23T14:45:00Z",
                                         "head_branch": "revert-8-feature/dark-mode"}
                    # GitHub is enough to see it's out, before the Release bot has recorded that.
                    self.take(ledger=ledger, github=github(release, into_staging=[self.MERGED, out]))
                    self.assertTrue(self.merge(9).eligible, self.merge(9).reasons)
                    # And the ledger is, once GitHub's list no longer reaches that far back.
                    if recorded:
                        self.take(ledger=[*ledger, self.at(46, "merged", pr=10, head=B, into="develop"),
                                          self.at(47, "dropped", pr=10, stage="staging")], github=github(release))
                        self.assertTrue(self.merge(9).eligible, self.merge(9).reasons)

    def test_revived_after_a_drop_its_unrecorded_merge_is_still_unknown(self):
        ledger = [event("g2_approved"), self.at(35, "cancel_requested", reason="x"),
                  self.at(40, "dropped", pr=8, stage="build"), self.at(45, "tickets_created", tickets=["T-1"])]
        self.assertIsNone(self.state(*ledger, github=github(into_staging=[self.MERGED]))[0])

    def test_what_counts_as_in_staging(self):
        def there(*events, merged=()):
            return reader.in_staging([event("g2_approved"), *events], list(merged), "dark-mode", PROFILE.branches)
        staged, shipped = self.at(31, "staged", pr=8), self.at(40, "released", sha=B, designs=["dark-mode"])
        undone = self.at(50, "rolled_back", env="production", **{"from": B, "to": A})
        self.assertFalse(there())
        self.assertTrue(there(staged))
        self.assertTrue(there(self.at(31, "merged", pr=8, head=A, into="develop", ticket="T-1")))
        self.assertFalse(there(self.at(31, "merged", pr=8, head=A, into="feature/dark-mode")))
        self.assertFalse(there(self.at(31, "merged", pr=8, head=A, into="develop", merge_back=True)))
        self.assertFalse(there(staged, shipped))
        self.assertTrue(there(staged, shipped, undone))
        self.assertTrue(there(staged, self.at(40, "released", sha=B, designs=["login"])))
        # A tweak goes in from its ticket's own branch.
        tweak = self.MERGED | {"head_branch": "t-1-button", "title": "Button"}
        self.assertTrue(there(event("tickets_created", tickets=["T-1"]), merged=[tweak]))
        self.assertFalse(there(event("tickets_created", tickets=["T-2"]), merged=[tweak]))
        before = self.MERGED | {"merged_at": "2026-12-01T10:00:00Z"}        # from before the crew's time
        self.assertFalse(there(merged=[before]))
        # Merged, taken out, and later brought back.
        out = self.MERGED | {"number": 10, "title": "Take out dark-mode", "head_branch": "out",
                             "merged_at": "2026-12-23T14:35:00Z"}
        again = self.MERGED | {"number": 12, "merged_at": "2026-12-23T14:55:00Z"}
        self.assertFalse(there(merged=[self.MERGED, out]))
        self.assertTrue(there(merged=[self.MERGED, out, again]))

    def test_only_a_real_take_out_gets_past_the_rules(self):
        cancelled = [event("tickets_created", tickets=["T-1"]), event("staged", pr=8),
                     event("cancel_requested", reason="x")]

        def named(events=cancelled, **fields):
            entry = pr(10, **({"base": "develop", "head_branch": "revert-8-t-1-button",
                               "title": "Take out `dark-mode`"} | fields))
            return reader.take_out_of(entry, events, [], PROFILE.branches)
        self.assertEqual(named(), "dark-mode")
        self.assertEqual(named(title="Take out dark-mode"), "dark-mode")
        self.assertEqual(named(head_branch="revert-8-owner/t-1-button"), "dark-mode")
        self.assertIsNone(named(cancelled[:2]))                         # on staging, but nobody cancelled it
        self.assertIsNone(named([cancelled[0], cancelled[2]]))          # cancelled, but never on staging
        for fields in ({"title": "Take out dark-mode toggle from login"}, {"title": "Take out `dark-mode"},
                       {"title": "Take out `login`"}, {"head_branch": "feature/login"}, {"base": "main"},
                       {"head_branch": "t-1-banner"}, {"head_branch": "owner/t-1"}, {"body": "Ticket: T-1"}):
            self.assertIsNone(named(**fields), fields)
        for line in (event("ticket_started", ticket="T-1", kind="build", branch="banner"),
                     event("review_requested", ticket="T-1", pr=10, head=A)):
            self.assertIsNone(named([*cancelled, line], head_branch="banner"))

    def test_a_title_doesnt_skip_the_slot_or_hide_a_ticket(self):
        other = pr(5, base="develop", head_branch="feature/login", title="Take out dark-mode toggle from login")
        self.take(ledger=[event("staged", pr=8), verdict(design="login", ticket=None, pr=5)], github=github(other))
        self.assertIn("Another feature is waiting", self.merge(5).reasons[0])
        ticket = pr(5, base="develop", head_branch="t-1-banner", title="Take out `dark-mode`")
        self.take(ledger=[event("tickets_created", design="login", tickets=["T-1"]), event("staged", pr=8),
                          event("cancel_requested")], github=github(ticket))
        self.assertEqual((self.snapshot["prs"][0]["ticket"], self.snapshot["open_prs"]), ("T-1", 1))

    def test_cancelled_ticket_cant_merge(self):
        created = event("tickets_created", tickets=["T-1", "T-2"])
        for gone in (event("ticket_cancelled", ticket="T-1", reason="x"), event("architect_call", ticket="T-1", call="drop")):
            self.take(ledger=[created, verdict(), gone], github=github(pr()))
            self.assertIn("Ticket T-1 was cancelled", self.merge().reasons[0])
            self.take(ledger=[created, verdict(), gone, created], github=github(pr()))
            self.assertTrue(self.merge().eligible, self.merge().reasons)

    def test_quick_fix_ticket_starts_past_a_full_crew(self):
        busy = [{"worktreeId": "r::/w/t-1", "displayName": "t-1"}]
        waiting = github(*(pr(n, title=f"T-{n}: Work", head_branch=f"t-{n}") for n in (20, 21, 22)))
        for quick in (True, False):
            self.take(building=busy, github=waiting, ledger=[
                event("tickets_created", design="login", tickets=["T-5"], quick_fix=quick)])
            self.assertEqual(self.start("T-5").eligible, quick, self.start("T-5").reasons)

    def test_a_tickets_level_comes_from_the_ledger(self):
        def look(*more):
            self.take(ledger=[event("tickets_created", design="login", tickets=["T-5", "T-6"], levels={"T-5": "low"}), *more])
            return tuple(self.snapshot["tickets"]["T-5"][name] for name in ("rating", "worker_level"))
        started = event("ticket_started", design="login", ticket="T-5", kind="build", branch="t-5", dispatch="d1", level="low")
        raised = event("ticket_raised", design="login", ticket="T-5", level="medium", reason="x", by="reviewer")
        self.assertEqual(look(), ("low", None))
        self.assertIsNone(self.snapshot["tickets"]["T-6"]["rating"])
        self.assertEqual(self.start("T-6").details["level"], "high")
        self.assertEqual(look(started), ("low", "low"))
        self.assertEqual(self.start("T-5").details["level"], "low")
        self.assertEqual(look(started, raised), ("medium", "low"))
        self.assertTrue(self.start("T-5").details["fresh_worker"])
        self.assertEqual(look(raised | {"level": "high"}, raised), ("high", None))      # a review never lowers it
        again = event("tickets_created", design="login", tickets=["T-5"], levels={"T-5": "low"})
        self.assertEqual(look(raised, again), ("low", None))        # a new rating by the Architect counts

    def test_a_bug_goes_the_whole_way_without_design_approval(self):
        def bug(kind, /, **fields):
            return event(kind, **({"design": "wrong-total"} | fields))
        ledger = [bug("bug_accepted", by="product_owner"), bug("tickets_created", tickets=["T-5"])]
        nothing_planned = {"plans": ({}, set())}
        self.take(ledger=ledger, **nothing_planned)
        self.assertTrue(self.start("T-5").eligible, self.start("T-5").reasons)

        ledger += [bug("ticket_started", ticket="T-5", kind="build", branch="t-5-total", dispatch="d1"),
                   bug("review_requested", ticket="T-5", pr=7, head=A, round=1), bug("verdict", ticket="T-5", pr=7,
                                                                                    head=A, base_sha=D, verdict="PASS")]
        self.take(ledger=ledger, github=github(pr(base="feature/wrong-total", head_branch="t-5-total")),
                  **nothing_planned)
        self.assertEqual(self.snapshot["prs"][0]["design"], "wrong-total")
        self.assertTrue(self.merge().eligible, self.merge().reasons)

        ledger += [bug("verdict", ticket=None, pr=8, head=B, base_sha=D, verdict="PASS")]
        into = github(pr(8, base="develop", head_branch="feature/wrong-total", head_sha=B, title="Fix total"))
        self.take(ledger=ledger, github=into, **nothing_planned)
        self.assertTrue(self.merge(8).eligible, self.merge(8).reasons)
        self.take(ledger=[event("staged", design="look", pr=2), *ledger], github=into, **nothing_planned)
        self.assertIn("Another feature is waiting", self.merge(8).reasons[0])

        ledger += [bug("staged", pr=8)]
        live = github(pr(9, base="main", head_branch="develop", head_sha=C, title="Release"))
        self.take(ledger=ledger, github=live, **nothing_planned)
        self.assertIn("final thumbs-up", self.merge(9).reasons[0])      # bugs still need the owner's last OK
        self.take(ledger=[*ledger, bug("g3_approved")], github=live, **nothing_planned)
        self.assertTrue(self.merge(9).eligible, self.merge(9).reasons)
        self.take(ledger=[*ledger, bug("g3_approved"), bug("released", sha=C, designs=["wrong-total"])],
                  **nothing_planned)
        self.assertFalse(self.snapshot["designs"]["wrong-total"]["on_staging"])


class CrewState(AssembleCase):
    def said(self, *states):
        return [event("crew_state", design=None, state=state, by="owner") for state in states]

    def test_latest_line_wins(self):
        self.assertEqual(reader.crew_state([]), "working")
        self.assertEqual(reader.crew_state([event("staged")]), "working")
        self.assertEqual(reader.crew_state([*self.said("stopped", "wrapping_up"), event("staged")]), "wrapping_up")
        self.assertEqual(reader.crew_state(self.said("wrapping_up", "stopped", "working")), "working")

    def test_a_badly_written_latest_line_is_unknown(self):
        for bad in ("paused", None, ["working"], ""):
            self.assertIsNone(reader.crew_state(self.said("working", bad)))
        self.assertEqual(reader.crew_state(self.said("paused", "stopped")), "stopped")
        self.take(ledger=self.said("paused"))
        self.assertIn("crew_state line in the ledger can't be read", self.problems[0])
        self.assertFalse(self.start().eligible)

    def test_a_damaged_line_is_unknown_until_set_again(self):
        whole = '{"ts": "2026-12-23T14:00:00Z", "design": null, "event": "crew_state", "state": "stopped", "by": "owner"}'
        staged = '{"ts": "2026-12-23T14:00:00Z", "design": "dark-mode", "event": "staged", "pr": 8'
        for cut in (whole[:-1], whole[:whole.index("stop") + 4], whole[:whole.index("_state")], whole[:30], "x", "\0",
                    '{"ts": "x", "event": "', '{"ts": "x", "event": "cre', whole.replace("crew", "cr\\xffw"), staged + whole[:-1]):
            repaired = event("ledger_repaired", design=None, lines=[staged, cut])
            self.assertIsNone(reader.crew_state([*self.said("working"), repaired]), cut)
            self.assertIsNone(reader.crew_state([repaired, event("staged")]), cut)
            self.assertEqual(reader.crew_state([repaired, *self.said("working")]), "working")
        # Cut off as well, but it was about an idea, or was another kind of line.
        for lines in ([staged], ['{"event":"staged","de'], [], None, [staged[:staged.index("ged")]], [staged[:45]]):
            self.assertEqual(reader.crew_state([*self.said("stopped"), event("ledger_repaired", lines=lines)]), "stopped")

    def test_in_the_snapshot(self):
        self.assertEqual(self.take()["crew_state"], "working")
        self.assertTrue(self.start().eligible)
        self.assertEqual(self.take(ledger=self.said("stopped"))["crew_state"], "stopped")
        self.assertIn("The crew is stopped", self.start().reasons[0])
        self.assertIsNone(self.take(ledger=None)["crew_state"])
        self.assertIn("unknown", self.start().reasons[0])

    def test_wrapping_up_lets_an_open_pull_request_finish(self):
        self.take(ledger=[verdict("FIX"), *self.said("wrapping_up")], github=github(pr()))
        self.assertTrue(self.start("T-1").eligible, self.start("T-1").reasons)
        self.take(ledger=self.said("wrapping_up"), github=github(pr(open=False)))
        self.assertIn("wrapping up", self.start("T-1").reasons[0])

    def test_new_bookkeeping_lines_change_nothing_else(self):
        hub = github(pr())
        before = self.take(ledger=[verdict()], github=hub)
        after = self.take(ledger=[
            verdict(), *self.said("wrapping_up"), event("wrapped_up", design=None, note="Parked"),
            event("ticket_started", ticket="T-1", kind="fix", branch="t-1-work", dispatch="d1"),
            event("review_requested", ticket="T-1", pr=7, head=A, round=1),
            event("review_requested", ticket=None, pr=7, head=A, round=1, integration=True),
            event("nudged", ticket=None, step="planning", to="Architect"),
            event("ticket_done", ticket="T-1", by="Release", note="Account made"),
            event("ticket_started", ticket="T-1", kind="setup", branch=None, dispatch=None),
            event("ledger_repaired", design=None, lines=['{"event": "sta']), *self.said("working")], github=hub)
        self.assertEqual(after, before)
        self.assertEqual(self.problems, [])


class StagingAndIncidents(AssembleCase):
    def test_either_failure_counts(self):
        def checks(hub, said):
            lines = [event("live_checks", env="staging", sha=C, result=said)] if said else []
            return self.take(ledger=lines, github=github(staging_checks=hub))["staging"]["live_checks"]
        self.assertEqual(checks("pass", None), "pass")
        self.assertEqual(checks("pass", "fail"), "fail")
        self.assertEqual(checks("fail", "pass"), "fail")
        self.assertEqual(checks(None, "pass"), "pass")
        self.assertEqual(checks("pending", "pass"), "pending")
        self.assertIsNone(checks(None, None))

    def test_undone_staging_runs_the_older_version(self):
        undo = event("rolled_back", env="staging", **{"from": C, "to": B})
        self.assertEqual(self.take(ledger=[undo])["staging"], {"sha": B, "live_checks": None})

    def test_incidents(self):
        opened = event("incident_opened", incident="i1", severity="P1")
        self.assertEqual(self.take(ledger=[opened, opened | {"incident": "i2", "severity": "P0"}])["incident_open"], "P0")
        self.assertIsNone(self.take(ledger=[opened, event("incident_closed", incident="i1")])["incident_open"])
        self.assertEqual(self.take(ledger=[opened | {"severity": "bad"}])["incident_open"], "P0")


class Unknown(AssembleCase):
    def test_each_missing_source_blocks(self):
        for name in ("usage", "building", "github", "ledger"):
            with self.subTest(name):
                self.take(**{name: None})
                self.assertFalse(self.start().eligible)
        self.take(spend=None)      # shown to the owner, decides nothing
        self.assertTrue(self.start().eligible)
        self.take(github=None)
        self.assertFalse(self.merge().eligible)

    def test_unreadable_ledger_blocks_a_release(self):
        release = pr(9, base="main", head_branch="develop", head_sha=C)
        self.take(ledger=None, github=github(release))
        self.assertNotIn("incident_open", self.snapshot)
        self.assertFalse(self.merge(9).eligible)


class Reading(unittest.TestCase):
    def test_plan_usage(self):
        def usage(**fields):
            entry = {"status": "ok", "session": {"usedPercent": 43}, "weekly": {"usedPercent": 60}, "monthly": None,
                     "updatedAt": NOW.timestamp() * 1000} | fields
            return reader.plan_usage({"claude": entry}, NOW)[0]["claude"]
        self.assertEqual(usage(), 60)
        self.assertIsNone(usage(status="error"))
        self.assertIsNone(usage(session=None, weekly=None))
        self.assertIsNone(usage(updatedAt=None))
        self.assertIsNone(reader.plan_usage(None, NOW)[0]["codex"])
        entry = {"status": "ok", "weekly": {"usedPercent": 60}, "updatedAt": NOW.timestamp() * 1000}
        self.assertEqual(reader.plan_usage({"claude": entry}, NOW, ("claude",)),
                         ({"claude": 60, "codex": None}, {"claude": NOW.strftime("%Y-%m-%dT%H:%M:%SZ"), "codex": None}, []))
        self.assertEqual(reader.agents_of(PROFILE), ("claude", "codex"))

    def test_plan_usage_may_be_11_minutes_old_and_nothing_else(self):
        def usage(used, **age):
            entry = {"status": "ok", "weekly": {"usedPercent": used}, "updatedAt": (NOW - timedelta(**age)).timestamp() * 1000}
            return reader.plan_usage({"claude": entry}, NOW, ("claude",))

        def refused(used, **age):
            figures, read_at, _ = usage(used, **age)
            snapshot = cc.parse_snapshot(reader.assemble(PROFILE, readings(usage=figures, usage_read_at=read_at), NOW)[0])
            return cc._plan_reasons(PROFILE, snapshot, "claude", NOW)
        self.assertEqual(usage(60, minutes=10, seconds=59)[::2], ({"claude": 60, "codex": None}, []))
        self.assertEqual(refused(60, minutes=10, seconds=59), [])
        self.assertEqual(usage(60, minutes=11, seconds=1),
                         ({"claude": None, "codex": None}, {"claude": None, "codex": None},
                          ["Orca's Claude plan usage is out of date"]))
        self.assertEqual(refused(60, minutes=11, seconds=1), ["Claude plan usage is unknown"])
        self.assertIn("has reached its limit (80%)", refused(80, minutes=10, seconds=59)[0])       # the cap is as it was

        # The snapshot itself, with its counts and reviews, still counts for 5 minutes.
        self.assertEqual(PROFILE.stale_after_seconds, 300)
        taken = cc.parse_snapshot({"taken_at": (NOW - timedelta(minutes=5)).isoformat()})
        self.assertIsNone(cc.staleness(PROFILE, taken, NOW))
        self.assertIn("5 minutes", cc.staleness(PROFILE, taken, NOW + timedelta(seconds=1)))

    def test_spend(self):
        with mock.patch.object(reader, "run_json", return_value={"currency": "USD", "month": {"cost": 12.5}}):
            self.assertEqual(reader.read_spend(), "12.5")
        for bad in ({"currency": "GBP", "month": {"cost": 1}}, {"currency": "USD"}, [], {"currency": "USD", "month": {"cost": "x"}}):
            with mock.patch.object(reader, "run_json", return_value=bad), self.assertRaises(SourceError):
                reader.read_spend()

    def test_workers_need_the_whole_list(self):
        def page(ids, source="all", cursor=None):
            return {"scope": {"source": source}, "page": {"hasMore": bool(cursor), "nextCursor": cursor},
                    "workers": [{"dispatchId": i, "dispatchStatus": s} for i, s in ids]}
        pages = [page([("1", "dispatched"), ("2", "completed")], cursor="n"), page([("3", "dispatched")]), page([("4", "failed")])]
        with mock.patch.object(reader, "orca", side_effect=pages):
            self.assertEqual([w["dispatchId"] for w in reader.running_workers()], ["1", "3"])
        with mock.patch.object(reader, "orca", return_value=page([], source="bound")), self.assertRaises(SourceError):
            reader.running_workers()

    def test_command_failures_are_plain(self):
        for command, words in ((["no-such-command-here"], "isn't installed"), (["false"], "reported an error"),
                               (["echo", "hi"], "couldn't be understood")):
            with self.assertRaisesRegex(SourceError, words):
                reader.run_json(command, "Orca")

    def test_checks(self):
        def run(state, name="test", conclusion="SUCCESS", started="1", required=False):
            return {"__typename": "CheckRun", "name": name, "status": state, "conclusion": conclusion,
                    "startedAt": started, "isRequired": required, "checkSuite": None}

        def result(*nodes, more=False):
            return reader.check_state({"statusCheckRollup": {"contexts": {
                "nodes": list(nodes), "pageInfo": {"hasNextPage": more}}}})
        done, bad = run("COMPLETED"), run("COMPLETED", conclusion="FAILURE")
        self.assertIsNone(reader.check_state({"statusCheckRollup": None}))
        self.assertEqual(result(done), "passing")
        self.assertEqual(result(done, run("QUEUED", "lint")), "pending")
        self.assertEqual(result(bad, run("QUEUED", "lint")), "failing")
        self.assertEqual(result(bad, done | {"startedAt": "2"}), "passing")      # run again and passed
        self.assertEqual(result(bad, run("COMPLETED", "lint", required=True)), "passing")
        self.assertIsNone(result(done, more=True))
        gone = run("COMPLETED", conclusion="CANCELLED")
        self.assertEqual(result(gone, run("QUEUED", "lint")), "cancelled")
        self.assertEqual(result(gone, run("COMPLETED", "lint", conclusion="FAILURE")), "failing")
        self.assertEqual(result(gone, done | {"startedAt": "2"}), "passing")
        status = {"__typename": "StatusContext", "context": "review", "state": "ERROR", "isRequired": False}
        self.assertEqual(result(done, status), "failing")

    def test_what_the_checks_covered(self):
        def covers(*said, state="SUCCESS", more=False):
            nodes = [{"__typename": "StatusContext", "context": cc.LOCAL_CHECKS, "state": state, "description": words,
                      "isRequired": False} for words in said]
            nodes += [{"__typename": "StatusContext", "context": "other", "state": "SUCCESS", "isRequired": False}]
            return reader.checks_cover({"statusCheckRollup": {"contexts": {
                "nodes": nodes, "pageInfo": {"hasNextPage": more}}}})
        self.assertEqual(covers("Passed everything on this Mac with develop abc1234"), "everything")
        self.assertEqual(covers("Passed app only on this Mac with feature/x abc1234"), "part")
        self.assertEqual(covers("Passed app and documents only on this Mac with feature/x abc1234"), "part")
        self.assertEqual(covers(), "everything")        # checks on GitHub always run whole
        # An older script's words, nobody's words, a check that didn't pass, or one that wasn't read: unknown.
        self.assertIsNone(covers("Passed on this Mac with develop abc1234"))
        self.assertIsNone(covers(None))
        self.assertIsNone(covers("Passed everything on this Mac", state="PENDING"))
        self.assertIsNone(covers("Passed everything on this Mac", more=True))
        self.assertIsNone(reader.checks_cover({"statusCheckRollup": None}))
        self.assertIn("context state description", reader.DETAIL)

    def test_a_check_cancelled_by_a_newer_push_is_no_failed_attempt(self):
        def commit(sha, conclusion, parent=None):
            return {"commit": {"oid": sha, "parents": {"nodes": [{"oid": parent}] if parent else []}, "statusCheckRollup": {"contexts": {"pageInfo": {"hasNextPage": False}, "nodes": [
                {"__typename": "CheckRun", "name": "test", "status": "COMPLETED", "conclusion": conclusion,
                 "startedAt": "1", "isRequired": True, "checkSuite": None}]}}}}

        def read(*commits):
            return reader.read_pull_request({
                "number": 7, "title": "T-1", "state": "OPEN", "baseRefName": "feature/x", "headRefName": "t-1",
                "isCrossRepository": False, "headRefOid": commits[-1]["commit"]["oid"],
                "commits": {"nodes": list(commits), "totalCount": len(commits),
                            "pageInfo": {"hasPreviousPage": False}}}, "someone/app")
        pushed = [commit(A, "CANCELLED"), commit(B, "STALE", A), commit(C, "FAILURE", B)]
        found = read(*pushed, commit(D, "SUCCESS", C))
        self.assertEqual((found["checks"], found["failed_versions"]), ("passing", 1))
        found = read(*pushed, commit(D, "CANCELLED", C))      # nothing merges on it
        self.assertEqual((found["checks"], found["failed_versions"]), ("failing", 1))

    # A pull request on GitHub: commits "c0", "c1", ... with the newest last, in pages of 100.
    def history(self, count, failing=(), merged=(), pushes=None, unread=(), cancelled=(), total=None, spoil=None,
                branch="open"):
        """(checks, failed versions, how many pages, how many lists of pushes). merged: commits another branch brought
        in. pushes: (before, after) by number, None for nothing; as a rule each own commit was pushed by itself.
        From 1000 on, commits are the target branch's own, the newest first. From 2000 on, a force-push replaced them.
        branch: the newest commit of its branch today, if it moved on after closing, or None once it's deleted.
        spoil(kind, answer) changes one of GitHub's answers, or raises."""
        def sha(number):
            return "0" * 40 if number is None else f"{number + 1:040x}"

        own, asked = [n for n in range(count) if n not in merged], []
        self.asked, tip = asked, count - 1 if branch == "open" else branch

        def commit(number):
            line = own if number in own else sorted(merged)
            parent = number + 1 if number >= 1000 else max((n for n in line if n < number), default=1000)
            return {"commit": {"oid": sha(number), "committedDate": "2026-07-01T10:00:00Z",
                               "parents": {"nodes": [{"oid": sha(parent)}]},
                               "statusCheckRollup": {"contexts": {"pageInfo": {"hasNextPage": number in unread}, "nodes": [
                                   {"__typename": "StatusContext", "context": "test", "isRequired": True, "description": "",
                                    "state": "FAILURE" if number in failing else "SUCCESS"},
                                   *[{"__typename": "CheckRun", "name": "build", "status": "COMPLETED", "startedAt": "1",
                                      "conclusion": "CANCELLED", "isRequired": True, "checkSuite": None}] * (number in cancelled)
                               ]}}}}

        def page(end):
            start = max(0, end - 100)
            return {"headRefOid": sha(count - 1), "commits": {
                "totalCount": total or count, "nodes": [commit(n) for n in range(start, end)],
                "pageInfo": {"hasPreviousPage": start > max(0, count - 250), "startCursor": str(start)}}}

        def looked_up(query):
            """What GitHub says about commits by name: whole, with the 100 before it, or compared with a branch."""
            def number(name):
                return int(name, 16) - 1

            def history(newest):
                known = [*range(min(newest, count - 1), -1, -1)] if newest < 1000 else []
                return {"history": {"nodes": [commit(n)["commit"] for n in [*known, *range(max(1000, newest), 1200)][:100]]}}

            pr, found = {"headRefOid": sha(count - 1)}, {}
            for side, inside in re.findall(r"(baseRef|headRef)\{(.*?\})\}", query):
                if side == "headRef" and tip is None:
                    pr[side] = None
                    continue
                there = (lambda n: 1000 <= n < 2000) if side == "baseRef" else \
                    (lambda n: n >= 1000) if tip >= 2000 else (lambda n: n < 2000)
                pr[side] = {alias: {"aheadBy": 0 if there(number(name)) else 1}
                            for alias, name in re.findall(r'(c\d+):compare\(headRef:"(\w{40})"\)', inside)}
                if "target{oid}" in inside:
                    pr[side]["target"] = {"oid": sha(1000 if side == "baseRef" else tip)}
            for alias, name in re.findall(r'(\w+):object\(oid:"(\w{40})"\)', query):
                found[alias] = None if name == sha(None) else history(number(name)) if alias == "line" \
                    else commit(number(name))["commit"]
            return {"pullRequest": pr, **found}

        def answer(command, name):
            if "graphql" not in command:
                asked.append("pushes")
                self.assertIn("repos/someone/app/activity", command)
                self.assertIn("ref=refs/heads/t-1", command)
                self.assertIn("--paginate", command)        # or only the newest pushes come back
                found = [{"before": sha(before), "after": sha(after), "timestamp": "2026-07-01T10:00:00Z"} for before, after
                         in (zip([None, *own], own) if pushes is None else pushes)]
            elif "object(" in command[4] or "compare(" in command[4]:
                asked.append("line" if "line:" in command[4] else "named" if "object(" in command[4] else "compared")
                found = {"data": {"repository": looked_up(command[4])}}
            else:
                before = [word.split("=")[1] for word in command if word.startswith("before=")]
                asked.append("older" if before else "first")
                pr = page(int(before[0]) if before else count)
                if not before:
                    pr |= {"number": 7, "title": "T-1", "state": "OPEN", "baseRefName": "feature/x", "headRefName": "t-1",
                           "isCrossRepository": False, "createdAt": "2026-07-01T11:00:00Z"}
                found = {"data": {"repository": {"pullRequest" if before else "p7": pr}}}
            return (spoil and spoil(asked[-1], found)) or found

        with mock.patch.object(reader, "run_json", side_effect=answer):
            pr, = reader.read_pull_requests("someone/app", [7])
        self.assertEqual(asked[0], "first")
        return pr["checks"], pr["failed_versions"], asked.count("older"), asked.count("pushes")

    def test_failed_versions_are_counted_over_every_page(self):
        self.assertEqual(self.history(3, failing=(0, 1)), ("passing", 2, 0, 0))
        self.assertEqual(self.history(100, failing=(0, 99)), ("failing", 2, 0, 0))      # one full page, nothing more to ask
        self.assertEqual(self.history(101, failing=(0, 1, 100)), ("failing", 3, 1, 0))
        self.assertEqual(self.history(209), ("passing", 0, 2, 0))
        self.assertEqual(self.history(250, failing=(0, 60, 249)), ("failing", 3, 2, 0))

    def test_failed_versions_are_unknown_when_a_page_is_missing(self):
        def broken(kind, answer):
            if kind == "older":
                raise SourceError("GitHub didn't answer")

        def older(change):
            def spoil(kind, answer):
                if kind == "older":
                    change(answer["data"]["repository"]["pullRequest"])
            return spoil

        unknown = ("passing", None)     # the rest of the pull request is still known
        for spoil in (broken, older(lambda pr: pr.update(headRefOid="e" * 40)),
                      older(lambda pr: pr["commits"].update(totalCount=151)),
                      older(lambda pr: pr["commits"].update(nodes=[])),
                      older(lambda pr: pr["commits"]["nodes"].pop()),
                      older(lambda pr: pr["commits"]["pageInfo"].update(hasPreviousPage=True)),
                      older(lambda pr: pr.update(commits=None)),
                      lambda kind, answer: {"data": {"repository": {"pullRequest": None}}} if kind == "older" else None,
                      lambda kind, answer: {"errors": ["x"], **answer} if kind == "older" else None):
            self.assertEqual(self.history(150, failing=(3, 120), spoil=spoil)[:2], unknown)
        # The first page itself can be short, or its commits older than the branch.
        self.assertEqual(self.history(3, failing=(0,), total=4)[:2], unknown)

        def moved(kind, answer):
            answer["data"]["repository"].get("p7", {}).update(headRefOid="e" * 40)
            answer["data"]["repository"].get("pullRequest", {}).update(headRefOid="e" * 40)
        self.assertEqual(self.history(150, failing=(3,), spoil=moved)[:2], (None, None))

    # GitHub stops at 250 commits and says there is nothing before them. Only the total shows it.

    def test_more_commits_than_github_lists_are_looked_up_by_name(self):
        others = range(10, 420)         # the target branch merged in, as one big piece
        for count, failing, pushes, failed, asked in (
                # Everything in one push: only the end of the line has to be looked at.
                (427, (426,), [(None, 426)], 1, ["first", "pushes", "compared", "line", "compared"]),
                (427, (5, 20, 300, 419, 426), [(None, 5), (5, 426)], 2, None),
                # A version on the merged side that was pushed here counts. Its neighbours don't.
                (427, (20, 21, 300, 301), [(None, 20), (20, 300), (300, 426)], 2, None),
                # Several commits in one push: a failed one in the middle is on the branch's own line, so it counts.
                (427, (3, 5), [(None, 7), (7, 426)], 2, None)):
            found = self.history(count, merged=others, failing=failing, pushes=pushes)
            self.assertEqual(found[1], failed, failing)
            if asked:
                self.assertEqual(self.asked, asked)
        self.assertEqual(self.history(251, failing=(0, 3, 250))[1], 3)      # just past the list, and no merge at all
        self.assertEqual(self.history(251)[:2], ("passing", 0))

    def test_a_merge_into_a_new_branch_takes_few_requests(self):
        # The branch is one merge on top of the target branch's newest commit.
        self.assertEqual(self.history(427, merged=range(426), failing=(3, 400, 426), pushes=[(None, 426)])[:2], ("failing", 1))
        self.assertEqual(self.asked, ["first", "pushes", "compared"])
        # It started at a commit of the target branch whose own checks had failed.
        self.assertEqual(self.history(427, merged=range(426), failing=(1000, 1001), pushes=[(None, 1000), (1000, 426)])[1], 0)
        self.assertEqual(self.asked, ["first", "pushes", "named", "compared", "compared"])

    def test_versions_a_force_push_replaced_are_not_seen_in_a_large_one_either(self):
        pushes = [(None, 2000), (2000, 2001), (2001, 426)]
        self.assertEqual(self.history(427, merged=range(426), failing=(2000, 426), pushes=pushes)[1], 1)
        self.assertEqual(self.history(427, merged=range(426), unread=(2000,), pushes=pushes)[1], 0)

    def test_a_closed_large_one_whose_branch_moved_on(self):
        pushed = [*zip([None, *range(299)], range(300))]
        self.assertEqual(self.history(300, failing=(5, 50), pushes=pushed)[1], 2)
        # A force-push after closing. The branch of today doesn't hold the failed versions, but they did fail.
        moved = dict(pushes=[*pushed, (299, 2000)], branch=2000)
        self.assertIsNone(self.history(300, failing=(5, 50), **moved)[1])
        self.assertIsNone(self.history(300, failing=(5, 50, 299), **moved)[1])
        self.assertEqual(self.history(300, failing=(250, 299), **moved)[1], 2)      # both are in GitHub's list
        self.assertEqual(self.history(300, **moved)[1], 0)

    def test_a_closed_large_one_whose_branch_was_deleted(self):
        pushed = [*zip([None, *range(299)], range(300))]
        gone = dict(pushes=[*pushed, (299, None)], branch=None)
        self.assertEqual(self.history(300, **gone)[1], 0)
        self.assertEqual(self.history(300, failing=(250, 299), **gone)[1], 2)
        self.assertIsNone(self.history(300, failing=(5, 299), **gone)[1])       # nothing left to compare it with
        self.assertIsNone(self.history(300, unread=(299,), **gone)[1])
        self.assertIsNone(self.history(300, pushes=[*pushed[1:], (299, None)], branch=None)[1])     # not the whole list

    def test_many_pushes_are_looked_up_fifty_at_a_time(self):
        found = self.history(400, merged=range(1, 399), failing=range(0, 220),
                             pushes=[(None, 0), *((n, n + 1) for n in range(219)), (219, 399)])
        self.assertEqual(found[1], 220)
        self.assertEqual([self.asked.count(kind) for kind in ("pushes", "named", "compared")], [1, 5, 6])

    def test_a_long_own_line_is_followed_to_its_end(self):
        pushes = [(None, 899)]
        self.assertEqual(self.history(900, failing=(0, 450, 899), pushes=pushes)[1], 3)
        self.assertEqual(self.asked.count("line"), 8)
        self.assertEqual(self.history(1000, failing=(0,), pushes=[(None, 999)])[1], 1)
        with mock.patch.object(reader, "LINE_ROUNDS", 5):       # too far to follow
            self.assertIsNone(self.history(900, pushes=pushes)[1])

    def test_a_large_one_is_unknown_when_it_cant_be_told(self):
        others, pushes = range(10, 420), [(None, 20), (20, 426)]

        def count(spoil=None, pushes=pushes, **options):
            return self.history(427, merged=others, failing=(5, 20), pushes=pushes, spoil=spoil, **options)[:2]

        def at(kind, change):
            return lambda asked, answer: change(answer["data"]["repository"]) if asked == kind else None

        def down(answer):
            raise SourceError("GitHub didn't answer")
        unknown = ("passing", None)     # the rest of the pull request is still known
        self.assertEqual(count(), ("passing", 2))
        for kind in ("named", "line", "compared"):
            self.assertEqual(count(at(kind, down)), unknown)
            self.assertEqual(count(at(kind, lambda found: found["pullRequest"].update(headRefOid="e" * 40))), unknown)
            self.assertEqual(count(at(kind, lambda found: found.update(pullRequest=None))), unknown)
        self.assertEqual(count(at("named", lambda found: found.update(v0=None))), unknown)
        self.assertEqual(count(at("line", lambda found: found.update(line=None))), unknown)
        self.assertEqual(count(at("compared", lambda found: found["pullRequest"].update(baseRef=None))), unknown)
        self.assertEqual(count(at("compared", lambda found: "headRef" in found["pullRequest"]
                                  and found["pullRequest"].update(headRef=None))), unknown)
        self.assertEqual(count(unread=(20,)), ("passing", 2))       # it failed, whatever the rest says
        for some in (dict(unread=(4,)), dict(unread=(4,), cancelled=(4,))):
            self.assertEqual(count(**some), unknown)
        self.assertEqual(count(unread=(30,)), ("passing", 2))       # not its own
        # A list of pushes that isn't whole, or belongs to a branch that was renamed.
        for some in ([], [(20, 426)], [(None, 20), (21, 426)], [(None, 20)]):
            self.assertEqual(count(pushes=some), unknown)
        self.assertEqual(count(lambda kind, answer: [push | {"timestamp": "2026-07-01T12:00:00Z"} for push in answer]
                               if kind == "pushes" else None), unknown)

    def test_failed_versions_are_unknown_when_checks_went_unread(self):
        self.assertEqual(self.history(3, unread=(1,))[1], None)
        self.assertEqual(self.history(150, unread=(1,))[1], None)
        self.assertEqual(self.history(3, unread=(1,), failing=(1,))[1], 1)      # it failed, whatever the rest says
        # A cancelled check among those read says nothing about the rest.
        self.assertEqual(self.history(3, cancelled=(1,))[1], 0)
        self.assertEqual(self.history(3, cancelled=(1,), unread=(1,))[1], None)
        self.assertEqual(self.history(150, cancelled=(1,), unread=(1,))[1], None)
        self.assertEqual(self.history(3, cancelled=(1,), unread=(1,), failing=(0,))[1], None)

    def test_commits_another_branch_brought_in_are_no_versions_of_this_one(self):
        others = range(10, 180)
        self.assertEqual(self.history(200, merged=others), ("passing", 0, 1, 0))
        self.assertEqual(self.history(200, merged=others, failing=(5, 199)), ("failing", 2, 1, 0))
        self.assertEqual(self.history(200, merged=others, failing=(5, 20, 150, 199)), ("failing", 2, 1, 1))
        self.assertEqual(self.history(200, merged=others, failing=(5,), unread=(20,)), ("passing", 1, 1, 1))
        # A pull of this branch itself puts its own versions on the merged side. They were pushed here, so they count.
        pushes = [(None, 20), (20, 150), (150, 199)]
        self.assertEqual(self.history(200, merged=others, failing=(5, 20, 30, 150), pushes=pushes), ("passing", 3, 1, 1))
        # The same on both sides of 100 commits, and the pushes are asked for only when such a commit failed.
        for count, pages in ((90, 0), (100, 0), (101, 1)):
            some = range(10, 80)
            self.assertEqual(self.history(count, merged=some, failing=(5,)), ("passing", 1, pages, 0))
            self.assertEqual(self.history(count, merged=some, failing=(5, 20, 70)), ("passing", 1, pages, 1))
            self.assertEqual(self.history(count, merged=some, failing=(20,)), ("passing", 0, pages, 1))
            pulled = [(None, 20), (20, count - 1)]
            self.assertEqual(self.history(count, merged=some, failing=(5, 20, 30), pushes=pulled), ("passing", 2, pages, 1))
            self.assertEqual(self.history(count, merged=some, failing=(5, 20), pushes=pulled[1:]), ("passing", None, pages, 1))

    def test_failed_versions_are_unknown_without_every_push(self):
        def count(**options):
            return self.history(200, merged=range(10, 180), failing=(5, 20), **options)[:2]

        def spoil(change):
            return lambda kind, answer: change(answer) if kind == "pushes" else None

        def down(answer):
            raise SourceError("GitHub didn't answer")
        self.assertEqual(count(pushes=[(None, 3), (3, 199)]), ("passing", 1))
        self.assertEqual(count(pushes=[(3, 199), (199, 3), (None, 3)]), ("passing", 1))     # in any order
        for pushes in ([], [(3, 199)], [(None, 3), (4, 199)], [(None, 3), (3, 198)]):
            self.assertEqual(count(pushes=pushes), ("passing", None), pushes)
        for change in (down, lambda answer: {"message": "Not Found"}, lambda answer: [None],
                       # Made after the pull request: the branch was renamed, and its older pushes aren't listed.
                       lambda answer: [push | {"timestamp": "2026-07-01T12:00:00Z"} for push in answer]):
            self.assertEqual(count(spoil=spoil(change)), ("passing", None))

    def test_only_the_crews_rules(self):
        def rules(*files, count=None):
            return reader.only_rules({"changedFiles": len(files) if count is None else count, "files": {
                "nodes": [{"path": path, "changeType": kind} for path, kind in files]}})
        ours = (".claude/settings.json", "MODIFIED")
        self.assertTrue(rules(ours))
        self.assertTrue(rules((ours[0], "ADDED")))
        self.assertFalse(rules(ours, ("src/app.py", "MODIFIED")))
        self.assertFalse(rules(ours, count=2))      # GitHub didn't list them all
        self.assertFalse(rules((ours[0], "RENAMED")))
        self.assertFalse(rules((ours[0], "DELETED")))
        self.assertFalse(rules(("app/.claude/settings.json", "MODIFIED")))
        self.assertFalse(rules())
        for node in ({}, {"changedFiles": 1, "files": None}, {"changedFiles": 1, "files": {"nodes": [None]}}):
            self.assertFalse(reader.only_rules(node))

    def test_github_says_which_merges_changed_only_the_rules(self):
        def node(number, path):
            return {"number": number, "title": "x", "headRefName": "x", "isCrossRepository": False, "mergedAt": None,
                    "changedFiles": 1, "files": {"nodes": [{"path": path, "changeType": "MODIFIED"}]}}
        page = {"open": {"nodes": [], "pageInfo": {"hasNextPage": False}}, "closed": {"nodes": []}, "staging": None,
                "staged": {"nodes": [node(3, ".claude/settings.json"), node(4, "src/app.py")]}}
        with mock.patch.object(reader, "graphql", return_value=page), \
                mock.patch.object(reader, "read_pull_requests", return_value=[]):
            merged = reader.read_github("someone/app", "develop")["into_staging"]
        self.assertEqual([pr["only_rules"] for pr in merged], [True, False])
        self.assertIn("changedFiles files(first:5){nodes{path changeType}}", reader.LIST)

    def test_a_forks_branch_cant_pass_for_ours(self):
        fork = {"isCrossRepository": True, "headRefName": "develop", "headRepositoryOwner": {"login": "someone"}}
        self.assertEqual(reader.branch_name(fork), "someone:develop")

    def test_ledger_and_plans(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with self.assertRaisesRegex(SourceError, "no ledger"):
                reader.read_ledger(root / "l")
            (root / "l").write_text('{"event": "x"}\n\n{"event": "y"}')
            self.assertEqual(len(reader.read_ledger(root / "l")), 2)
            (root / "l").write_text('{"event": "x"}\n{"event":\n')
            with mock.patch.object(reader.time, "sleep"), self.assertRaisesRegex(SourceError, "Line 2"):
                reader.read_ledger(root / "l")
            for name in ("plans", "specs"):
                (root / name).mkdir()
            (root / "specs/offline.md").write_text("# Offline")
            (root / "plans/dark-mode-brief.md").write_text("## Tickets\n| T-8 |")
            (root / "plans/dark-mode.md").write_text(
                "## Risks\n| T-7 | x |\n## Tickets\n| Key | Title |\n|---|---|\n| [T-1](x) | a |\n| T-2 | after T-3 |\n")
            self.assertEqual(reader.read_plans(root), ({"T-1": "dark-mode", "T-2": "dark-mode"}, {"dark-mode", "offline"}))


class CommandLine(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.args = [str(ROOT / "examples/profile.toml"), str(self.folder / "ledger.jsonl")]

    def run_cli(self, *args, **patch):
        with mock.patch.object(reader, "run_json", **patch), contextlib.redirect_stdout(io.StringIO()) as out, \
                contextlib.redirect_stderr(io.StringIO()):
            return reader.main(list(args)), out.getvalue()

    def test_everything_down_still_writes_a_blocking_reading(self):
        code, out = self.run_cli(*self.args, side_effect=SourceError("It's down"))
        self.assertEqual(code, 1)
        self.assertIn("Unknown: It's down", out)
        self.assertFalse(cc.evaluate(PROFILE, cc.load_snapshot(self.folder / "snapshot.json"), cc.StartRequest("design")).eligible)
        self.assertEqual([p.name for p in self.folder.iterdir()], ["snapshot.json"])

    def test_bad_input(self):
        self.assertEqual(self.run_cli(self.args[0], "/no/such/ledger.jsonl")[0], 2)
        self.assertEqual(self.run_cli("/no/such.toml", self.args[1])[0], 2)

    def test_plain_words(self):
        snapshot, problems = reader.assemble(PROFILE, readings(
            github=github(pr(base_sha=B)), ledger=[verdict(), event("staged", design="look", pr=2)]), NOW)
        text = reader.describe(PROFILE, snapshot | {"problems": problems})
        for words in ("Crew: working", "Spent this month, whole computer: $10.00", "Open changes: 1 of 2", "Open incident: none",
                      "#7 T-1: Work: passed review, needs a retest, checks passing",
                      "On staging: look, waiting for your thumbs-up"):
            self.assertIn(words, text)
        snapshot["problems"] = problems
        for state, words in (("wrapping_up", "Crew: wrapping up, nothing new starts"), ("stopped", "Crew: stopped\n"),
                             (None, "Crew: unknown, so nothing starts or merges")):
            self.assertIn(words, reader.describe(PROFILE, snapshot | {"crew_state": state}))
        paused = cc.parse_profile(base_profile() | {"paused": True})
        self.assertIn("Crew: stopped, paused in the profile", reader.describe(paused, snapshot))


if __name__ == "__main__":
    unittest.main()
