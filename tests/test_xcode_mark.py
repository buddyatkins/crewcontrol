"""A ticket that needs no Xcode can't have the seat, whoever asks for it (D-081)."""
import json
import tempfile
import unittest
from pathlib import Path

from tests.test_ledger import ledger, line  # it puts the scripts on the path
import xcode_mark  # noqa: E402


class Marks(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        self.seat, self.profile = self.home / "seat", self.home / "app.toml"
        self.ledger = self.home / "app" / ".crewcontrol" / "ledger.jsonl"
        for place in (self.seat, self.ledger.parent):
            place.mkdir(parents=True)
        self.profile.write_text("")
        facts = self.ledger.with_name("project.md")
        facts.write_text(f"- Profile: `{self.profile}`\n")
        (self.home / "projects.md").write_text(f"| App | Facts |\n|---|---|\n| App | [facts]({facts}) |\n")
        self.write(line("tickets_created", tickets=["T-1", "T-2", "T-3"]), self.mark("T-1", "no"),
                   self.mark("T-2", "yes", **{"for": "the page on three devices"}))

    def write(self, *events):
        with open(self.ledger, "a") as file:
            file.writelines(json.dumps(event) + "\n" for event in events)

    def mark(self, ticket, xcode, **more):
        return {"design": "x", "event": "ticket_marked", "ticket": ticket, "xcode": xcode, "by": "architect", **more}

    def asks(self, ticket=None, feature=None, profile=True):
        return xcode_mark.refusal(self.profile if profile else None, ticket, feature, self.seat)

    def test_only_a_ticket_marked_yes_gets_the_seat_for_its_builder_and_its_review(self):
        for step in (line("ticket_started"), line("review_started"), line("verdict")):
            self.write(step)
            self.assertIsNone(self.asks("T-2"))
            self.assertIn("goes back to the Architect", self.asks("T-1"))
            self.assertIn("no mark", self.asks("T-3"))
            self.assertIn("doesn't know", self.asks("T-99"))

    def test_an_idea_without_marks_stays_as_it_is_and_one_with_a_mark_needs_them_all(self):
        """Its Architect was never told to mark tickets. With a mark, a missing one is a mistake."""
        other = {"design": "y", "by": "architect"}
        self.write(line("tickets_created", **other, tickets=["T-7", "T-8"]))
        (self.seat / xcode_mark.SWITCH).touch()
        self.assertIsNone(self.asks("T-7"))
        self.assertIsNone(self.asks(feature="y"))
        self.assertIn("--ticket", self.asks())          # but it says what it's for
        self.write(self.mark("T-7", "no", design="y"))
        self.assertIn("no mark", self.asks("T-8"))
        self.assertIn("goes back to the Architect", self.asks("T-7"))
        self.assertIsNotNone(self.asks(feature="y"))
        self.assertIsNone(self.asks("T-2"))

    def test_the_latest_mark_counts(self):
        self.write(self.mark("T-1", "yes", **{"for": "the menu"}), self.mark("T-2", "no"))
        self.assertIsNone(self.asks("T-1"))
        self.assertIsNotNone(self.asks("T-2"))

    def test_a_whole_feature_only_during_its_own_review(self):
        self.assertIsNotNone(self.asks(feature="x"))
        self.write(line("review_requested", ticket="T-1", integration=True))     # one ticket straight into staging
        self.assertIsNotNone(self.asks(feature="x"))
        self.write(line("review_requested", ticket=None, pr=9, integration=True))
        self.assertIsNone(self.asks(feature="x"))
        self.assertIn("doesn't know", self.asks(feature="y"))
        self.write(line("merged", pr=9))
        self.assertIsNotNone(self.asks(feature="x"))

    def test_without_a_ticket_nothing_changes_until_it_is_switched_on(self):
        self.assertIsNone(self.asks())
        (self.seat / xcode_mark.SWITCH).touch()
        self.assertIn("--ticket", self.asks())
        self.assertIsNone(self.asks("T-2"))

    def test_what_cant_be_looked_up_is_refused(self):
        self.assertIn("--profile", self.asks("T-2", profile=False))
        self.assertIn("not both", self.asks("T-2", "x"))
        (self.home / "projects.md").unlink()
        self.assertIn("can't be read", self.asks("T-2"))


class Ledger(unittest.TestCase):
    def test_yes_says_what_for_and_no_doesnt(self):
        good = {"design": "x", "event": "ticket_marked", "ticket": "T-1", "xcode": "yes", "for": "the page", "by": "architect"}
        ledger.checked(json.dumps(good))
        ledger.checked(json.dumps({key: value for key, value in good.items() if key != "for"} | {"xcode": "no"}))
        for wrong in ({"xcode": "no"}, {"xcode": "maybe"}, {"xcode": True}, {"by": "builder"}, {"for": ""}, {"for": ["a"]}):
            with self.subTest(wrong), self.assertRaises(ledger.LedgerError):
                ledger.checked(json.dumps(good | wrong))
        with self.assertRaises(ledger.LedgerError):
            ledger.checked(json.dumps({key: value for key, value in good.items() if key != "for"}))

    def test_a_mark_moves_nothing(self):
        events = [line("tickets_created")]
        board = ledger.Board([*events, {"design": "y", "event": "ticket_marked", "ticket": "T-7", "xcode": "no"}])
        self.assertEqual(board.tickets, ledger.Board(events).tickets)


if __name__ == "__main__":
    unittest.main()
