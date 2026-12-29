"""The easy team first (D-105): each round's team, the count, the Architect's call and who has the ticket next.
From ledger lines to decisions, as the bots get them. Every reading and commit here is invented."""
import tomllib
import unittest
from datetime import timedelta

from tests import test_crew_view, test_roll_call
from tests.test_policy import PROFILE_PATH, base_profile
from tests.test_snapshot import NOW, cc, event, github, pr, reader, readings
from crew_view import model
import ledger

KEY = "T-1"
SONNET, OPUS = "claude claude-sonnet-5-6", "claude claude-opus-5-6"
TEAMS = {"low": f"{SONNET} low", "medium": f"{SONNET} high", "high": f"{OPUS} medium", "stuck": f"{OPUS} high"}
ROUNDS = ("low", "low", "medium", "high", "stuck")
SHAS = [digit * 40 for digit in "123456789"]
CALL = event("architect_call", ticket=KEY, call="change_approach")
ACCEPT = CALL | {"call": "accept_with_followup"}
NO = event("ticket_marked", ticket=KEY, by="architect", xcode="no")


def verdict(result, version, **fields):
    return event("verdict", ticket=KEY, pr=7, head=SHAS[version], verdict=result, **fields)


def failed(count, call=True):
    """So many failed rounds, with the Architect's call after the second."""
    lines = [verdict("FIX", i) for i in range(count)]
    return lines[:2] + [CALL] * call + lines[2:] if count >= 2 else lines


def started(level, provider="claude"):
    return event("ticket_started", ticket=KEY, kind="fix", branch="t-1", dispatch="d", level=level, provider=provider,
                 codex_without_xcode=provider == "codex")


class Case(unittest.TestCase):
    rating = "high"

    def setUp(self):
        self.data = base_profile()
        self.data["models"]["step_up"] = True

    @property
    def profile(self):
        return cc.parse_profile(self.data, xcode_lock=False)

    def decide(self, *events, role=cc.WORKER, failing=0, quick_fix=False):
        created = event("tickets_created", tickets=[KEY], levels={KEY: self.rating}, **{"quick_fix": True} if quick_fix else {})
        heads = [e["head"] for e in events if e["event"] == "verdict"]
        change = pr(head_sha=heads[-1] if heads else SHAS[8], failed_versions=failing)
        self.raw, _ = reader.assemble(self.profile, readings(ledger=[created, *events], github=github(change)), NOW)
        request = cc.StartRequest("build" if role == cc.WORKER else "review", role, KEY)
        return cc.evaluate(self.profile, cc.parse_snapshot(self.raw), request, NOW)

    def assertTeam(self, decision, level, turn):
        self.assertTrue(decision.eligible, decision.reasons)
        self.assertEqual((decision.details["level"], decision.details["model"], decision.details["round"]),
                         (level, TEAMS[level], f"{turn} of 5"))

    def assertWaits(self, decision, words):
        self.assertFalse(decision.eligible)
        for reason in decision.reasons:
            self.assertIn(words, reason)


class Teams(Case):
    def test_each_rounds_team_whatever_the_level(self):
        for self.rating in cc.RATINGS:
            for turn, level in enumerate(ROUNDS, 1):
                with self.subTest(rating=self.rating, turn=turn):
                    self.assertTeam(self.decide(*failed(turn - 1)), level, turn)
        self.assertTeam(self.decide(quick_fix=True), "low", 1)

    def test_a_fresh_worker_only_when_the_team_changes(self):
        self.assertNotIn("fresh_worker", self.decide().details)
        for turn, level in enumerate(ROUNDS, 1):
            before = started(ROUNDS[max(turn - 2, 0)])
            fresh = self.decide(*failed(turn - 1), before).details.get("fresh_worker", False)
            self.assertEqual(fresh, turn > 2, turn)
            self.assertNotIn("fresh_worker", self.decide(*failed(turn - 1), started(level)).details)

    def test_the_architect_after_round_2_and_the_owner_after_round_5(self):
        self.assertWaits(self.decide(*failed(2, call=False)), "waiting for the Architect's decision")
        self.assertWaits(self.decide(*failed(5)), "needs the owner")

    def test_a_block_goes_to_the_architect_at_once_in_every_round(self):
        for behind in range(4):
            with self.subTest(turn=behind + 1):
                events = [*failed(behind), verdict("BLOCK", 7)]
                self.assertWaits(self.decide(*events), "waiting for the Architect's decision")
                turn = max(behind + 2, 3)       # early or late, it goes on at round 3 or later
                self.assertTeam(self.decide(*events, CALL), ROUNDS[turn - 1], turn)
        self.assertWaits(self.decide(*failed(4), verdict("BLOCK", 7)), "needs the owner")

    def test_what_the_architect_accepted_is_judged_in_round_3(self):
        events = [verdict("FIX", 0), verdict("FIX", 1), ACCEPT]
        self.assertEqual(self.decide(*events, role=cc.JUDGE).details["round"], "3 of 5")
        self.assertTeam(self.decide(*events, verdict("FIX", 1)), "high", 4)     # the same version, failed again

    def test_what_is_no_failed_review_keeps_the_round(self):
        for more in ([verdict("FIX", 5, check_failed=True)], [verdict("PASS", 5), verdict("FIX", 5)],
                     [verdict("FIX", 2)]):                                        # that version failed already
            self.assertTeam(self.decide(*failed(3), *more), "high", 4)
        self.assertTeam(self.decide(verdict("PASS", 0), CALL, verdict("FIX", 0)), "medium", 3)

    def test_failed_checks_have_as_many_more_tries(self):
        self.assertWaits(self.decide(failing=3), "waiting for the Architect's decision")
        self.assertTeam(self.decide(CALL, failing=3), "medium", 3)
        self.assertTeam(self.decide(CALL, failing=5), "medium", 3)
        self.assertWaits(self.decide(CALL, failing=6), "needs the owner")


class Reviews(Case):
    def test_the_review_is_that_of_an_app_without_it(self):
        for self.rating in cc.RATINGS:
            for behind in range(5):
                for role in (cc.JUDGE, *cc.READERS):
                    with self.subTest(rating=self.rating, behind=behind, role=role):
                        self.data["models"]["step_up"] = False
                        today = self.decide(*failed(min(behind, 2)), role=role).details     # there round 3 is the last
                        self.data["models"]["step_up"] = True
                        now = self.decide(*failed(behind), role=role).details
                        self.assertEqual((now["level"], now["model"]), (today["level"], today["model"]))
                        self.assertEqual(now["round"], f"{behind + 1} of 5")


class Codex(Case):
    """The OpenAI switches of D-101 and D-102, on and off."""

    def test_off_nothing_goes_to_openai(self):
        for turn in range(1, 6):
            self.assertTeam(self.decide(NO, *failed(turn - 1)), ROUNDS[turn - 1], turn)

    def test_on_the_same_step_picks_the_codex_worker(self):
        self.data["models"].update(codex_without_xcode=True, codex_review_at_cap=True)
        for turn, level in enumerate(ROUNDS, 1):
            worker = self.decide(NO, *failed(turn - 1))
            self.assertTrue(worker.eligible, worker.reasons)
            self.assertEqual((worker.details["level"], worker.details["model"]), (level, cc.CODEX_WORKERS[level]))
            self.assertTeam(self.decide(*failed(turn - 1)), level, turn)        # without the mark it's Claude's
        last = self.decide(NO, *failed(4), started("high", "codex")).details    # the same model, still a fresh worker
        self.assertTrue(last["fresh_worker"])

    def test_switching_it_off_gives_the_ticket_to_claude_with_its_count(self):
        back = self.decide(NO, started("low", "codex"), *failed(3))
        self.assertTeam(back, "high", 4)
        self.assertIn("fresh Claude worker", back.details["note"])

    def test_the_checker_isnt_one_of_the_writers(self):
        easy, hard = [NO, started("low", "codex")], [NO, started("low", "codex"), started("high", "codex")]
        self.assertEqual([ledger.codex_checker(events, KEY) for events in (easy, hard)], ["gpt-6.3-astra", "gpt-6.2-astra"])


class Settings(Case):
    def test_without_the_option_nothing_changes(self):
        self.rating = "low"
        for off in (False, None):
            self.data["models"]["step_up"] = off
            if off is None:
                del self.data["models"]["step_up"]
            for behind, level in enumerate(("low", "medium", "stuck")):
                found = self.decide(*failed(behind))
                self.assertTrue(found.eligible, found.reasons)
                self.assertEqual((found.details["level"], found.details["model"]), (level, TEAMS[level]))
                self.assertNotIn("round", found.details)
            self.assertWaits(self.decide(*failed(3)), "needs the owner")
            early = self.decide(verdict("BLOCK", 0), CALL)
            self.assertEqual((early.details["level"], self.raw["tickets"][KEY]["review_rounds"]), ("stuck", 1))
            self.assertTrue(self.decide(*failed(2), verdict("FIX", 1)).eligible)
            self.assertEqual(self.raw["tickets"][KEY]["review_rounds"], 2)
        self.assertEqual((self.profile.rounds, self.profile.rounds_after_call), (2, 1))

    def test_the_example_has_it_ready_but_off(self):
        text = PROFILE_PATH.read_text()
        self.assertNotIn("step_up", tomllib.loads(text)["models"])
        self.assertTrue(cc.parse_profile(tomllib.loads(text.replace("# step_up = true", "step_up = true"))).step_up)

    def test_two_levels_with_one_worker_are_refused(self):
        self.data["models"]["medium"]["builder_worker"] = TEAMS["low"]
        with self.assertRaisesRegex(cc.PolicyError, "models.low and models.medium"):
            self.profile
        self.data["models"]["step_up"] = False
        self.assertFalse(self.profile.step_up)
        self.data["models"]["step_up"] = "yes"
        with self.assertRaises(cc.PolicyError):
            self.profile

    def test_switching_on_halfway_keeps_the_count(self):
        second = self.decide(verdict("FIX", 0), started("high"))
        self.assertTeam(second, "low", 2)
        self.assertTrue(second.details["fresh_worker"])
        third = [*failed(2), started("stuck")]
        self.assertTeam(self.decide(*third), "medium", 3)
        self.assertTeam(self.decide(*third, verdict("FIX", 2)), "high", 4)      # this one needed the owner before


class Shown(Case):
    """Linear's save point, the roll call and crew view agree with the policy."""

    def steps(self):
        """(name, events, what it waits for, round)"""
        block = verdict("BLOCK", 7)
        return (("round 1", failed(1), "maker", 2), ("round 2", failed(2, call=False), "architect", 3),
                ("round 3", failed(3), "maker", 4), ("round 4", failed(4), "maker", 5), ("round 5", failed(5), "owner", 6),
                ("a block", [*failed(3), block], "architect", 5), ("a last block", [*failed(4), block], "owner", 6))

    def test_the_save_point(self):
        says = {"maker": "Next: the Builder", "architect": "Next: the Architect", "owner": "Next: the owner"}
        for name, events, who, _ in self.steps():
            with self.subTest(name):
                self.assertIn(says[who], ledger.comment(events[-1], KEY, events, self.profile, 7))
                self.assertEqual(self.decide(*events).eligible, who == "maker")

    def test_the_roll_call(self):
        def timed(events):
            return [*test_roll_call.ASKED, *({**e, "ts": test_roll_call.at(140 - i)} for i, e in enumerate(events))]

        case = test_roll_call.Case()
        for name, events, who, _ in self.steps():
            with self.subTest(name):
                row = case.ticket(timed(events), test_roll_call.pr(head_sha=events[-1]["head"]), profile=self.profile)
                self.assertEqual(row["step"], "fixing" if who == "maker" else "with_architect")
                self.assertEqual("Blocked card" in row["restart"], who == "owner")
        row = case.ticket(timed([*failed(3), verdict("BLOCK", 7), CALL]), test_roll_call.pr(head_sha=SHAS[7]), profile=self.profile)
        self.assertEqual(row["step"], "rebuilding")
        asked = [*failed(2), event("review_requested", ticket=KEY, pr=7, head=SHAS[4], round=3)]
        for failing, step in ((3, "waiting_review"), (6, "with_architect")):
            change = test_roll_call.pr(head_sha=SHAS[4], checks="failing", failed_versions=failing)
            self.assertEqual(case.ticket(timed(asked), change, profile=self.profile)["step"], step)

    def test_crew_view(self):
        def ticket(events):
            picture, _ = model.build({"ledger": [test_crew_view.G2, *events], "designs": [test_crew_view.DESIGN],
                                      "github": github(pr(head_sha=events[-1]["head"])), "orca": test_crew_view.orca(),
                                      "linear": [], "spend": "10", "health": {}}, self.profile,
                                     test_crew_view.NOW, test_crew_view.MIDNIGHT)
            self.assertEqual(picture["rounds"], 5)
            return picture["live"][0]

        for name, events, who, turn in self.steps():
            with self.subTest(name):
                found = ticket(events)
                self.assertEqual((found["round"], found["architect"], found["held"]),
                                 (turn, who == "architect", "The last try failed" if who == "owner" else None))
                self.assertEqual(found["runs"]["review"]["level"], 2)
        self.assertEqual(ticket(failed(1))["runs"]["build"]["level"], 0)
        self.assertEqual(ticket(failed(3))["runs"]["build"]["level"], 2)


if __name__ == "__main__":
    unittest.main()
