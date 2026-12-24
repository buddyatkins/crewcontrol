import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import crew_state  # noqa: E402
import crewcontrol as cc  # noqa: E402
import projects  # noqa: E402
import snapshot  # noqa: E402

EXAMPLE = (ROOT / "examples" / "profile.toml").read_text(encoding="utf-8").replace("paused = true", "paused = false", 1)


class Projects(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        self.local = self.home / "local"
        self.local.mkdir()
        (self.local / "projects.md").write_text("# Projects\n\n| Project | What it is | Facts |\n|---|---|---|\n")

    def app(self, name, linear, cell="{}", profile="- Profile: {}\n"):
        """An app of its own, listed after the ones before it. Returns its profile."""
        path = self.local / f"{name}.toml"
        text = EXAMPLE.split("# [linear]")[0].split("\n[linear]")[0]
        path.write_text(text.replace('project = "Example app"', f'project = "{name}"') + linear)
        facts = self.home / f"{name} | app" / ".crewcontrol" / "project.md"
        facts.parent.mkdir(parents=True)
        facts.write_text(f"# {name}\n\n{profile.format(path)}")
        with (self.local / "projects.md").open("a") as out:
            out.write(f"| {name} | An app | {cell.format(str(facts).replace('|', chr(92) + '|'))} |\n")
        return path

    def problem(self, path):
        return projects.linear_problem(path, cc.load_profile(path))

    LINEAR = '\n[linear]\nteam = "{}"\nworkspace = "{}"\n'

    def test_where_each_app_is(self):
        one, two = self.app("One", "", "[facts]({})"), self.app("Two", "", profile="- Profile: `{}`\n")
        self.app("Three", "", profile="")
        with (self.local / "projects.md").open("a") as out:
            out.write("| Gone | x | /nowhere/project.md |\n|\n")
        self.assertEqual(list(projects.listed(self.local)), [(self.home / "One | app", one), (self.home / "Two | app", two)])
        self.assertEqual(projects.folder_of(two), self.home / "Two | app")
        with self.assertRaisesRegex(cc.PolicyError, "no app with the profile"):
            projects.folder_of(self.local / "Four.toml")
        self.assertEqual(list(projects.listed(self.home)), [])

    def test_linear_settings(self):
        bill = self.app("Bill", self.LINEAR.format("BILL", "w-1"))
        plain = self.app("Plain", "")
        self.assertEqual([self.problem(bill), self.problem(plain)], [None, None])       # no Linear is fine
        for linear in ('\n[linear]\nteam = "A"\n', self.LINEAR.format("A", "00000000-0000-0000-0000-000000000000"),
                       self.LINEAR.format("A", "<id>")):
            with self.subTest(linear):
                path = self.app(f"A{len(linear)}", linear)
                self.assertIn("has no Linear workspace in its settings yet", self.problem(path))
                self.assertIn(str(path), self.problem(path))
        tips = self.app("Tips", self.LINEAR.format("TIP", "w-1"))
        self.assertIn("Tips names the same Linear workspace as Bill", self.problem(tips))
        self.assertIsNone(self.problem(bill))       # the first app isn't stopped by the second one's mistake
        self.assertIsNone(self.problem(self.app("Same key", self.LINEAR.format("BILL", "w-3"))))
        bill.write_text("[")        # its own trouble
        self.assertIsNone(self.problem(tips))
        (self.local / "projects.md").unlink()
        self.assertIsNone(self.problem(tips))

    def test_nothing_starts_with_wrong_linear_settings(self):
        path = self.app("Tips", '\n[linear]\nteam = "TIP"\n')
        ledger = self.home / "Tips | app/.crewcontrol/ledger.jsonl"
        ledger.write_text('{"event": "idea_started", "design": "x", "ts": "2026-12-24T10:00:00Z"}\n')

        def get():
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                return crew_state.main(["get", str(path), str(ledger)]), out.getvalue().strip(), err.getvalue()

        def reading():
            taken = {"crew_state": "working", "problems": []}
            with mock.patch.object(snapshot, "collect", lambda *_: taken), contextlib.redirect_stdout(io.StringIO()) as out, \
                    mock.patch.object(snapshot, "describe", lambda *_: "x"):
                snapshot.main([str(path), str(ledger)])
            return taken["crew_state"], out.getvalue()
        code, state, why = get()
        self.assertEqual((code, state), (1, "stopped"))
        self.assertIn("Nothing starts: Tips has no Linear workspace", why)
        self.assertEqual(reading()[0], "stopped")
        self.assertIn("Nothing starts: Tips", reading()[1])
        path.write_text(path.read_text().replace('team = "TIP"', 'team = "TIP"\nworkspace = "w-1"'))
        self.assertEqual(get(), (0, "working", ""))
        self.assertEqual(reading(), ("working", "x\n"))


if __name__ == "__main__":
    unittest.main()
