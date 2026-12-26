"""An early look counts as no approval and holds nothing up, and the report on a screen (D-081)."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from tests import test_roll_call as calls
from tests.test_roll_call import A, B, event, github, pr, verdict

import idea  # noqa: E402
import ledger  # noqa: E402
import roll_call  # noqa: E402
import screens_report  # noqa: E402
import snapshot  # noqa: E402

CARD = event("card_sent", 60, card="q-1", kind="question", title="Which one?", by="ProductOwner", action="settled")
RECORDS = {
    "planned": calls.PLANNED, "started": calls.STARTED, "asked for a review": calls.ASKED, "passed": [*calls.ASKED, verdict()],
    "to be fixed": [*calls.ASKED, verdict("FIX")], "merged": calls.DONE, "on staging": calls.STAGED,
    "approved": calls.APPROVED, "live": calls.RELEASED, "asked the owner": [*calls.STARTED, CARD],
    "answered": [*calls.STARTED, CARD, event("card_answered", 50, card="q-1", answer="The first")],
    "nudged": [*calls.STARTED, event("nudged", 100, ticket="T-1", step="building", to="Builder"),
               event("nudged", 50, ticket="T-1", step="building", to="Builder")],
    "reopened": [*calls.STARTED, event("design_reopened", 50, by="product_owner", reason="green")],
    "cancelled": [*calls.STARTED, event("cancel_requested", 50, reason="no")],
    "a quick fix": [event("tickets_created", 90, tickets=["T-1"], quick_fix=True)]}
SAID = (event("early_look", 1, ticket="T-1", pictures="early/", by="product_owner"),
        event("ticket_marked", 1, ticket="T-1", xcode="no", by="architect"))


class NothingChanges(calls.Case):
    def everything(self, events):
        prs = github(pr()) if any(e["event"] == "review_requested" for e in events) else github()
        board = ledger.Board(events)
        return (self.rows(events, prs), snapshot.design_states(events), board.tickets, board.owner, ledger.main_states(self.profile, events),
                [{key: value for key, value in found.items() if key != "last"} for found in idea.ideas(events)],
                [c["card"] for c in roll_call.card.open_cards(events)])

    def test_wherever_it_stands_in_the_ledger(self):
        for name, events in RECORDS.items():
            expected = self.everything(events)
            for said in SAID:
                for place in range(1, len(events) + 1):
                    with self.subTest(name, said=said["event"], place=place):
                        self.assertEqual(self.everything([*events[:place], said, *events[place:]]), expected)

    def test_a_thumbs_up_is_only_what_the_owner_gives(self):
        states = snapshot.design_states([*calls.STAGED, SAID[0]])["dark"]
        self.assertFalse(states["g3_approved"])


class Report(unittest.TestCase):
    EVENTS = [
        event("tickets_created", 600, tickets=["T-1", "T-2", "T-3", "T-4"]), event("ticket_marked", 590, ticket="T-1", xcode="yes"),
        event("ticket_marked", 590, ticket="T-2", xcode="no"), event("ticket_marked", 590, ticket="T-3", xcode="no"),
        event("ticket_started", 580, ticket="T-2", kind="build"), event("ticket_started", 500, ticket="T-1", kind="build"),
        event("early_look", 410, ticket="T-1", pictures="p"), event("ticket_marked", 400, ticket="T-3", xcode="yes"),
        event("review_requested", 300, ticket="T-1", pr=7, head=A), event("review_started", 290, pr=7, head=A),
        event("review_started", 250, pr=7, head=A), verdict("FIX", 240), event("review_requested", 200, ticket="T-1", pr=7, head=B),
        event("review_started", 170, pr=7, head=B), verdict("FIX", 160, head=B, check_failed=True), verdict("PASS", 150, head="d" * 40),
        verdict("FIX", 140, ticket="T-4", pr=9), event("early_look", 100, ticket="T-1", pictures="p"),
        event("staged", 80, pr=8, sha=A)]
    CHECKS = [{"pr": 7, "covers": "app", "waited": 120}, {"pr": 7, "covers": "app", "waited": 360}, {"pr": 9, "covers": "app"}]
    TURNS = [{"at": calls.at(550), "what": "somebody else used Xcode", "stopped": True},
             {"at": calls.at(450), "what": "somebody else used Xcode", "stopped": True},
             {"at": calls.at(440), "what": "somebody else used Xcode", "stopped": False},
             {"at": calls.at(430), "what": "started", "ticket": "T-1", "seconds": 90},
             {"at": calls.at(430), "what": "started", "ticket": "T-9", "seconds": 9000}]

    def test_the_numbers(self):
        found = screens_report.report(self.EVENTS, "dark", self.CHECKS, self.TURNS)
        self.assertEqual(found["tickets"], {"with_xcode": ["T-1", "T-3"], "without": ["T-2"]})
        self.assertEqual((found["first_picture"], found["pictures_sent"], found["until_staging"]), (90, 2, 420))
        self.assertEqual(found["second_in_xcode"], {"times": 2, "stopped": 1})
        self.assertEqual(found["needed_a_screen_after_all"], ["T-3"])
        self.assertEqual(found["reviews"], {"all": 3, "failed_check": 1, "found_something": 1})
        self.assertEqual(found["failed_rounds"], {"T-1": 1, "T-2": 0, "T-3": 0})
        self.assertEqual(found["wait_for_review"], {"count": 2, "middle": 20, "longest": 30})
        self.assertEqual(found["wait_for_check"], {"count": 2, "middle": 4, "longest": 6})
        self.assertEqual((found["wait_for_xcode"]["count"], found["checks"]), (1, {"app": 2}))

    def test_what_nobody_recorded_isnt_zero(self):
        found = screens_report.report(self.EVENTS[:5], "dark", None, None)
        self.assertEqual({found[name] for name in ("first_picture", "second_in_xcode", "wait_for_review", "wait_for_check",
                                                   "wait_for_xcode", "checks", "until_staging")}, {None})
        self.assertIn("not known", screens_report.shown(found, "dark"))
        self.assertIsNone(screens_report.report(calls.STAGED, "dark", [], []))

    def test_the_command(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ledger.jsonl"
            path.write_text("".join(json.dumps(e) + "\n" for e in self.EVENTS))
            for more, said in (([], "to the first picture for the owner: 90 min"), (["--json"], '"first_picture": 90')):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(screens_report.main([str(path), "dark", "--seat-dir", folder, *more]), 0)
                self.assertIn(said, out.getvalue())
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(screens_report.main([str(path), "other", "--seat-dir", folder]), 2)


if __name__ == "__main__":
    unittest.main()
