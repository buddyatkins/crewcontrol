import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import idea  # noqa: E402


class IdeaTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.ledger = Path(folder.name) / "ledger.jsonl"

    def run_idea(self, command, *rest):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = idea.main([command, str(self.ledger), *rest])
        return code, out.getvalue(), err.getvalue()

    def start(self, slug="dark-mode", chat="chat-1", title="Dark mode"):
        return self.run_idea("start", slug, "--chat", chat, "--title", title)

    def log(self, event, design="dark-mode", **fields):
        with self.ledger.open("a") as ledger:
            ledger.write(json.dumps({"ts": "2026-12-24T10:00:00Z", "design": design, "event": event, **fields}) + "\n")

    def test_an_idea_is_found_by_its_slug(self):
        self.assertEqual(self.start()[0], 0)
        self.start("export", "chat-2", "Export")
        self.assertEqual(self.run_idea("chat", "dark-mode")[:2], (0, "chat-1\n"))
        self.assertEqual(self.run_idea("chat", "export")[:2], (0, "chat-2\n"))

    def test_moving_an_idea_changes_its_chat_and_keeps_its_step(self):
        self.start()
        self.log("g1_approved")
        self.start(chat="chat-9")
        self.assertEqual(self.run_idea("chat", "dark-mode")[1], "chat-9\n")
        self.assertEqual(self.run_idea("list")[1], "Dark mode (dark-mode): being planned\n")

    def test_an_idea_without_a_chat_prints_nothing(self):
        self.assertEqual(self.run_idea("chat", "dark-mode")[:2], (1, ""))
        self.log("g1_approved")     # started before there was a Product Owner
        self.assertEqual(self.run_idea("chat", "dark-mode")[:2], (1, ""))

    def test_the_list_shows_each_step_newest_first(self):
        self.start()
        for event, words in (("g1_approved", "being planned"), ("g2_approved", "being built"),
                             ("merged", "being built"), ("staged", "ready for your final OK"),
                             ("g3_approved", "approved")):
            self.log(event)
            self.assertEqual(self.run_idea("list")[1], f"Dark mode (dark-mode): {words}\n")
        self.start("export", "chat-2", "Export")
        self.assertEqual(self.run_idea("list")[1].splitlines(),
                         ["Export (export): being designed", "Dark mode (dark-mode): approved"])

    def test_a_bug_is_being_fixed_once_it_has_tickets(self):
        self.start()
        self.log("bug_accepted")
        self.assertIn(": a bug, being looked into", self.run_idea("list")[1])
        self.log("tickets_created", tickets=["T-1"])
        self.assertIn(": being fixed", self.run_idea("list")[1])
        self.log("staged")
        self.assertIn(": ready for your final OK", self.run_idea("list")[1])
        self.log("tickets_created", "from-the-monitor", tickets=["T-2"])
        self.assertIn("(from-the-monitor): being fixed", self.run_idea("list")[1])

    def test_an_idea_with_only_set_up_work_is_finished_once_thats_done(self):
        for before in (("g1_approved", "g2_approved"), ("bug_accepted",)):
            with self.subTest(before):
                self.ledger.unlink(missing_ok=True)
                self.start()
                for event in before:
                    self.log(event)
                self.log("tickets_created", tickets=["T-1"], setup=["T-1"])
                self.assertIn(": being ", self.run_idea("list")[1])
                self.log("ticket_done", ticket="T-1", by="release", note="Made")
                self.assertEqual(self.run_idea("list")[1], "Dark mode (dark-mode): finished\n")
                self.log("card_sent", card="question-1", kind="question", title="Which plan?")
                self.assertIn(": finished · waiting for you: Which plan?", self.run_idea("list")[1])
                self.log("tickets_created", tickets=["T-2"])
                self.assertIn(": being ", self.run_idea("list")[1])
                self.log("merged", ticket="T-2", pr=7, into="feature/dark-mode")
                self.assertIn(": being ", self.run_idea("list")[1])
                self.log("staged", pr=8)
                self.assertIn(": ready for your final OK", self.run_idea("list")[1])

    def test_what_is_missing_keeps_it_from_being_finished(self):
        for events, words in (((("next_milestone", {}), ("g2_approved", {})), ": being built"),
                              ((("ticket_cancelled", {"ticket": "T-2", "reason": "No"}),), ": being built")):
            with self.subTest(words):
                self.ledger.unlink(missing_ok=True)
                self.start()
                self.log("tickets_created", tickets=["T-1", "T-2"], setup=["T-1"] if len(events) == 1 else ["T-1", "T-2"])
                self.log("g2_approved")
                self.log("ticket_done", ticket="T-1")
                self.log("ticket_done", ticket="T-2")       # refused for a ticket that builds something, and ignored here
                for event, fields in events:
                    self.log(event, **fields)
                self.assertIn(words, self.run_idea("list")[1])

    def test_a_live_idea_is_live_again_after_set_up_work(self):
        self.start()
        self.log("released", designs=["dark-mode"], sha="a" * 40, pr=9)
        self.log("bug_accepted")
        self.log("tickets_created", tickets=["T-1"], setup=["T-1"])
        self.assertIn(": being fixed", self.run_idea("list")[1])
        self.log("ticket_done", ticket="T-1")
        self.assertIn(": live", self.run_idea("list")[1])

    def test_a_finished_first_part_of_set_up_work_isnt_the_end(self):
        self.start()
        self.log("g2_approved", milestone="M1")
        self.log("tickets_created", tickets=["T-1"], setup=["T-1"])
        self.log("ticket_done", ticket="T-1")
        self.assertIn(": being built", self.run_idea("list")[1])

    def test_tickets_for_a_plan_do_not_change_its_step(self):
        self.start()
        self.log("g1_approved")
        self.log("tickets_created", tickets=["T-1"])
        self.assertIn(": being planned", self.run_idea("list")[1])

    def test_dropped_at_any_stage_stays_dropped_until_it_starts_again(self):
        for before in ((), ("g1_approved",), ("g1_approved", "g2_approved"), ("bug_accepted", "tickets_created"),
                       ("g1_approved", "g2_approved", "staged"), ("g2_approved", "cancel_requested")):
            with self.subTest(before):
                self.ledger.unlink(missing_ok=True)
                self.start()
                for event in (*before, "dropped", "ticket_cancelled", "merged", "staged"):
                    self.log(event)
                self.assertIn(": dropped", self.run_idea("list")[1])
                self.start()
                self.assertIn(": being designed", self.run_idea("list")[1])

    def test_being_cancelled_until_it_is_dropped_or_wanted_again(self):
        self.start()
        self.log("g2_approved")
        self.log("cancel_requested", reason="Not needed")
        self.log("merged")
        self.start(chat="chat-2")
        self.assertIn(": being cancelled", self.run_idea("list")[1])
        self.log("tickets_created", tickets=["T-1"])
        self.assertIn(": being built", self.run_idea("list")[1])

    def test_undone_reopened_and_the_next_part(self):
        self.start()
        self.log("g2_approved")
        sha = "a" * 40
        self.log("released", designs=["dark-mode"], sha=sha)
        self.log("next_milestone")
        self.assertIn(": live, the next part is being planned", self.run_idea("list")[1])
        self.log("rolled_back", design="other", env="production", **{"from": sha, "to": "b" * 40})
        self.assertIn("(dark-mode): undone, waiting for a fix", self.run_idea("list")[1])
        self.log("tickets_created", tickets=["T-2"])
        self.assertIn("(dark-mode): being fixed", self.run_idea("list")[1])
        self.log("design_reopened")
        self.assertIn("(dark-mode): being designed again", self.run_idea("list")[1])

    def test_a_quick_fix_ends_nothing_else(self):
        self.start()
        sha, fix = "a" * 40, "c" * 40
        self.log("released", designs=["dark-mode"], sha=sha)
        self.log("rolled_back", env="production", **{"from": sha, "to": "b" * 40})
        for event, fields in (("tickets_created", {"tickets": ["T-9"], "quick_fix": True}), ("hotfix_released", {"sha": fix})):
            self.log(event, **fields)
            self.log(event, "signin", **fields)
        self.assertIn("(dark-mode): undone", self.run_idea("list")[1])
        self.assertIn("signin (signin): live", self.run_idea("list")[1])

    def test_a_late_plan_does_not_show_a_dropped_idea_as_being_built(self):
        self.start()
        for event in ("g1_approved", "dropped", "tickets_created"):
            self.log(event, tickets=["T-1"])
        self.assertIn(": being planned", self.run_idea("list")[1])

    def test_a_release_covers_every_feature_in_it(self):
        self.start()
        self.start("export", "chat-2", "Export")
        self.log("released", design=None, designs=["dark-mode", "export"])
        self.assertEqual(self.run_idea("list")[1].count(": live"), 2)

    def test_the_list_says_what_waits_on_the_owner(self):
        self.start()
        self.log("card_sent", card="design-1", kind="design", title="Dark mode design")
        self.assertIn("waiting for you: Dark mode design", self.run_idea("list")[1])
        self.log("card_answered", card="design-1", answer="👍")
        self.assertNotIn("waiting", self.run_idea("list")[1])

    def test_bad_input_is_refused_and_writes_nothing(self):
        for slug, chat, title in (("Dark Mode", "chat-1", "x"), ("dark-mode", "chat 1; ls", "x"),
                                  ("dark-mode", "", "x"), ("dark-mode", "chat-1", " "), ("dark-mode", "chat-1", "x" * 41)):
            with self.subTest(slug=slug, chat=chat, title=title):
                self.assertEqual(self.start(slug, chat, title)[0], 2)
        self.assertFalse(self.ledger.exists())

    def test_a_merge_without_an_idea_isnt_shown_as_started(self):
        self.log("review_requested", "crew-rules", pr=3, ticket=None)
        self.assertIn("crew-rules (crew-rules): started", self.run_idea("list")[1])
        self.log("merged", "crew-rules", pr=3, into="develop")
        self.log("nudged", "crew-rules")
        self.assertIn("merged, a change without an idea behind it", self.run_idea("list")[1])
        self.log("g2_approved", "crew-rules")
        self.assertIn("being built", self.run_idea("list")[1])

    def test_a_missing_ledger_has_no_ideas(self):
        self.assertEqual(self.run_idea("list")[:2], (0, ""))


if __name__ == "__main__":
    unittest.main()
