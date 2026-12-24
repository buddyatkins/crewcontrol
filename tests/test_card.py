import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import card  # noqa: E402
import ledger  # noqa: E402


class CardTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ledger = Path(tmp.name) / "ledger.jsonl"

    def run_card(self, command, *rest):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = card.main([command, str(self.ledger), *rest])
        return code, out.getvalue().strip(), err.getvalue()

    def send(self, *extra, kind="blocked", title="Pick allowed sites"):
        return self.run_card("send", "--kind", kind, "--by", "ProjectManager", "--title", title, *extra)

    def waiting(self):
        return [c["card"] for c in json.loads(self.run_card("open")[1])]

    def test_a_card_waits_until_it_is_answered(self):
        self.assertEqual(self.waiting(), [])
        code, first, _ = self.send("--design", "import", "--ticket", "APP-1", "--recommends", "Top 50 sites")
        self.assertEqual(code, 0)
        _, second, _ = self.send("--design", "accounts", kind="try", title="Accounts is ready")
        self.assertEqual(self.waiting(), [first, second])
        self.assertEqual(self.run_card("answer", first, "Top 50 sites")[0], 0)
        self.assertEqual(self.waiting(), [second])
        self.assertEqual(self.run_card("close", second, "Feature dropped")[0], 0)
        self.assertEqual(self.waiting(), [])
        lines = [json.loads(line) for line in self.ledger.read_text().splitlines()]
        self.assertEqual([e["event"] for e in lines], ["card_sent", "card_sent", "card_answered", "card_closed"])
        self.assertEqual((lines[0]["recommends"], lines[2]["answer"], lines[2]["design"]),
                         ("Top 50 sites", "Top 50 sites", "import"))

    def test_the_same_question_cannot_be_open_twice(self):
        _, first, _ = self.send("--design", "import", "--ticket", "APP-1")
        self.assertEqual(self.send("--design", "import", "--ticket", "APP-1", title="Reworded")[0], 2)
        self.assertEqual(self.send("--design", "import", "--ticket", "APP-2")[0], 0)
        self.run_card("answer", first, "Wait")
        code, again, _ = self.send("--design", "import", "--ticket", "APP-1")
        self.assertEqual(code, 0)
        self.assertNotEqual(again, first)

    def test_two_set_up_steps_for_a_project_can_wait_together(self):
        self.assertEqual(self.send(kind="setup", title="Open a payments account")[0], 0)
        self.assertEqual(self.send(kind="setup", title="Buy the domain")[0], 0)
        self.assertEqual(self.send(kind="setup", title="Buy the domain")[0], 2)

    def test_two_incidents_in_one_feature_can_wait_together(self):
        self.assertEqual(self.send("--design", "a", kind="incident", title="Sign-in stopped working")[0], 0)
        self.assertEqual(self.send("--design", "a", kind="incident", title="Emails are late")[0], 0)

    def test_refuses_long_or_empty_titles_and_unknown_cards(self):
        self.assertEqual(self.send(title="x" * 41)[0], 2)
        self.assertEqual(self.send(title="  ")[0], 2)
        self.assertEqual(self.run_card("answer", "blocked-9", "Yes")[0], 2)
        self.assertEqual(self.ledger.read_text(), "")

    def test_refuses_a_design_or_ticket_that_is_no_key(self):
        self.assertIn("--design must be the idea's slug", self.send("--design", "Dark Mode")[2])
        self.assertIn("--ticket must be a ticket key", self.send("--ticket", "app-1")[2])
        self.assertFalse(self.ledger.exists() and self.ledger.read_text())

    def test_an_id_is_never_used_twice(self):
        for title in "ABC":
            self.send(kind="question", title=title)
        lines = self.ledger.read_text().splitlines()
        for damaged in (1, 2):      # the last one's number is only on the line that was moved out
            broken = [line[:-2] if number == damaged else line for number, line in enumerate(lines)]
            self.ledger.write_text("\n".join(broken) + "\n")
            self.assertEqual(len(ledger.repair(self.ledger)), 1)
            self.assertEqual(self.send(kind="question", title="D")[1], "question-4")

    def test_keeps_other_lines_and_survives_a_broken_one(self):
        before = '{"event": "merged", "pr": 1}\nnot json'
        self.ledger.write_text(before)
        code, _, warning = self.send()
        self.assertEqual(code, 0)
        self.assertIn("line 2", warning)
        self.assertIn("repair", warning)
        self.assertTrue(self.ledger.read_text().startswith(before + "\n"))
        self.assertEqual(len(self.waiting()), 1)

    def test_bots_sending_at_once_get_different_ids(self):
        runs = [subprocess.Popen([sys.executable, str(ROOT / "scripts/card.py"), "send", str(self.ledger),
                                  "--kind", "setup", "--by", "ProjectManager", "--title", f"Step {n}"],
                                 stdout=subprocess.PIPE, text=True) for n in range(6)]
        ids = {run.communicate(timeout=30)[0].strip() for run in runs}
        self.assertEqual(len(ids), 6)
        self.assertEqual(len(self.waiting()), 6)


if __name__ == "__main__":
    unittest.main()
