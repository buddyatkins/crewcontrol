import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import code_score  # noqa: E402
import crewcontrol  # noqa: E402
from crewcontrol import Quality  # noqa: E402

BRANCHY = "def {name}(x):\n" + "".join(f"    if x == {n}:\n        return {n}\n" for n in range(11)) + "    return x\n"
BLOCK = "".join(f"total_{n} = price_{n} * amount_{n}\n" for n in range(6))
SWIFT = "func pick(x: Int) -> Int {\n" + "".join(f"    if x == {n} {{ return {n} }}\n" for n in range(11)) + "    return x\n}\n"


class CodeScoreTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.app = Path(folder.name).resolve() / "app"
        self.app.mkdir()
        self.git("init", "--quiet", "-b", "develop")
        self.base = self.commit({"README.md": "x\n", ".gitignore": "coverage.*\n"})

    def git(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        return subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.com", *args], cwd=self.app, env=env,
                              check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, files):
        for name, text in files.items():
            (self.app / name).parent.mkdir(parents=True, exist_ok=True)
            (self.app / name).write_text(text)
        self.git("add", "-A")
        self.git("commit", "--quiet", "--allow-empty", "-m", "x")
        return self.git("rev-parse", "HEAD")

    def score(self, base=None, coverage=True, **limits):
        return code_score.score(self.app, base or self.base, "HEAD", Quality(**limits), coverage)

    def test_a_new_complex_function_blocks_and_an_old_one_does_not(self):
        old = self.commit({"a.py": BRANCHY.format(name="old")})
        result = self.score()
        self.assertFalse(result["passed"])
        self.assertIn("a.py:1 old: cyclomatic 12, limit 10", result["blockers"][0])
        self.commit({"a.py": BRANCHY.format(name="old").replace("return x\n", "return x + 1\n")})
        self.assertTrue(self.score(old)["passed"])          # touched, not worse
        self.commit({"a.py": BRANCHY.format(name="old").replace("    return x\n", "    if x:\n        return 0\n    return x\n")})
        self.assertIn("cyclomatic 13", self.score(old)["blockers"][0])

    def test_a_renamed_file_is_not_new(self):
        old = self.commit({"a.py": BRANCHY.format(name="old")})
        self.git("mv", "a.py", "b.py")
        self.commit({})
        self.assertTrue(self.score(old)["passed"])

    def test_cyclomatic_and_cognitive_numbers(self):
        text = ("def f(a, b):\n    for x in a:\n        if x and b:\n            continue\n        elif b:\n            pass\n"
                "        else:\n            pass\n    try:\n        pass\n    except ValueError:\n        pass\n"
                "    match a:\n        case 1:\n            pass\n        case _:\n            pass\n")
        ((_, _, _, branches, hard),) = code_score.python_functions(text)
        # cyclomatic: 1 + for, if, elif, except, case 1. cognitive: for 1, if 2, and 1, elif 1, else 1, except 1, match 1.
        self.assertEqual((branches, hard), (6, 8))
        ((_, _, _, _, hard),) = code_score.python_functions("def f(n):\n    return f(n - 1) if n else 0\n")
        self.assertEqual(hard, 2)

    def test_swift_is_for_a_reader_to_confirm(self):
        self.commit({"a.swift": SWIFT})
        result = self.score()
        self.assertTrue(result["passed"])
        self.assertIn("a.swift:1 pick: cyclomatic 12, limit 10", result["to_confirm"][0])

    def test_other_languages_and_broken_files_are_named_as_not_measured(self):
        self.commit({"a.ts": "let x = 1\n", "b.py": "def (:\n"})
        said = "\n".join(self.score()["not_measured"])
        self.assertIn("Complexity of .ts files", said)
        self.assertIn("Complexity of b.py", said)

    def test_copied_blocks(self):
        old = self.commit({"a.py": BLOCK})
        self.commit({"b.py": "first = 1\n\n# a comment\n" + BLOCK})
        self.assertEqual(self.score(old)["to_confirm"], ["Copied: b.py:4-9 is the same as a.py:1-6"])
        self.assertEqual(self.score(old, copied_lines=7)["to_confirm"], [])
        self.assertEqual(self.score()["to_confirm"], ["Copied: a.py:1-6 is the same as b.py:4-9"])     # both are new
        moved = self.git("rev-parse", "HEAD")
        (self.app / "b.py").unlink()
        self.commit({"c.py": "first = 1\n" + BLOCK, "a.py": "x = 1\n"})
        self.assertEqual(self.score(moved)["to_confirm"], [])       # moved, not copied

    def cobertura(self, hits, name="src/a.py"):
        lines = "".join(f'<line number="{n}" hits="{h}"/>' for n, h in enumerate(hits, 1))
        (self.app / "coverage.xml").write_text(
            f'<?xml version="1.0"?><coverage><sources><source>{self.app}</source></sources><packages><package><classes>'
            f'<class filename="{name}"><lines>{lines}</lines></class></classes></package></packages></coverage>')

    def test_tested_lines(self):
        limits = {"coverage_reports": ("coverage.xml",), "coverage_folders": ("src",)}
        self.commit({"src/a.py": "a = 1\nb = 2\nc = 3\nd = 4\ne = 5\n", "tool.py": "x = 1\n"})
        self.assertIn("coverage.xml wasn't made", self.score(**limits)["blockers"][0])
        self.cobertura([1, 1, 1, 1, 0])
        result = self.score(**limits)
        self.assertTrue(result["passed"], result)
        self.assertIn("4 of 5 changed lines (80%)", result["tested"])
        self.assertIn("1 changed code files", result["not_measured"][-1])
        self.cobertura([1, 1, 1, 0, 0])
        self.assertIn("src/a.py: 4, 5", self.score(**limits)["blockers"][0])
        self.cobertura([1], "src/other.py")
        self.assertIn("Not in any coverage report: src/a.py", self.score(**limits)["blockers"][0])

    def test_before_the_full_check_tested_lines_are_left_out(self):
        self.commit({"src/a.py": "a = 1\n"})
        self.assertFalse(self.score(coverage_reports=("coverage.xml",), coverage_folders=("src",))["passed"])
        result = self.score(coverage=False, coverage_reports=("coverage.xml",), coverage_folders=("src",))
        self.assertTrue(result["passed"], result)
        self.assertIn("the full check measures them", result["not_measured"][-1])

    def test_lcov_with_full_paths_and_a_report_in_a_subfolder(self):
        self.commit({"web/src/a.ts": "a\nb\n"})
        for name in (self.app / "web/src/a.ts", "src/a.ts"):
            (self.app / "web" / "coverage.info").write_text(f"TN:\nSF:{name}\nDA:1,3\nDA:2,0\nend_of_record\n")
            result = self.score(coverage_reports=("web/coverage.info",), coverage_folders=("web",))
            self.assertIn("1 of 2 changed lines (50%)", result["tested"])
            self.assertFalse(result["passed"])

    def test_a_report_saved_in_git_is_refused(self):
        self.commit({"report.xml": "<coverage/>", "a.py": "a = 1\n"})
        with self.assertRaisesRegex(code_score.ScoreError, "saved in git"):
            self.score(coverage_reports=("report.xml",), coverage_folders=(".",))

    def test_only_what_this_change_adds_counts(self):
        self.git("checkout", "--quiet", "-b", "feature")
        self.commit({"mine.py": "a = 1\n"})
        self.git("checkout", "--quiet", "develop")
        theirs = self.commit({"theirs.py": BRANCHY.format(name="theirs")})
        self.git("checkout", "--quiet", "feature")
        self.assertEqual(self.score(theirs)["changed_code_files"], 1)
        self.git("merge", "--quiet", "--no-edit", "develop")
        result = self.score(theirs)
        self.assertEqual((result["changed_code_files"], result["passed"]), (1, True))

    def test_command_line(self):
        profile = str(ROOT / "examples" / "profile.toml")
        self.commit({"a.py": BRANCHY.format(name="new")})
        for extra, code in ((["--base", self.base], 1), (["--base", "HEAD"], 0), (["--base", "nowhere"], 2)):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                self.assertEqual(code_score.main([profile, str(self.app), *extra]), code, err.getvalue())
        with contextlib.redirect_stdout(out):
            code_score.main([profile, str(self.app), "--base", self.base, "--json"])
        self.assertFalse(json.loads(out.getvalue()[out.getvalue().index("{"):])["passed"])

    def test_every_reader_has_a_guide_and_a_workspace_the_snapshot_knows(self):
        import snapshot
        guides = {path.stem for path in (ROOT / "bots" / "reviewer" / "readers").glob("*.md")}
        self.assertEqual({f"reader_{name}" for name in guides}, set(crewcontrol.READERS))
        soul = (ROOT / "bots" / "reviewer" / "SOUL.md").read_text()
        self.assertTrue(snapshot.READERS.fullmatch("review-7-judge") and snapshot.READERS.fullmatch("review-7-tests-2"))
        for name in guides:
            self.assertTrue(snapshot.READERS.fullmatch(f"review-7-{name}"))
            self.assertIn(f"`{name}`", soul)


if __name__ == "__main__":
    unittest.main()
