"""The optional parts: what fits an app, what its owner said, and what the bots then read (D-090)."""
import contextlib
import io
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import components  # noqa: E402
import ledger  # noqa: E402

FACTS = "# App: facts\n\n- Profile: {}\n- Branches: some\n\n## Where it's online\n\nNowhere yet.\n\n## Exceptions\n\n- The owner's own words.\n"


class Parts(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        self.app, self.profile = self.home / "app", self.home / "app.toml"
        self.facts = self.app / ".crewcontrol" / "project.md"
        self.facts.parent.mkdir(parents=True)
        self.profile.write_text((ROOT / "examples" / "profile.toml").read_text(encoding="utf-8"))
        self.facts.write_text(FACTS.format(self.profile))
        (self.home / "projects.md").write_text(f"| Project | What | Facts |\n|---|---|---|\n| App | It | {self.facts} |\n")
        self.lock = self.home / "on"
        self.on_a(mac=True)
        real = components.catalog()
        real["one-xcode"] = components.replace(real["one-xcode"], proof=str(self.lock))
        self.real_catalog = components.catalog
        patch = mock.patch.object(components, "catalog", lambda: real)
        patch.start()
        self.addCleanup(patch.stop)

    def on_a(self, mac):
        patch = mock.patch.object(components.cc, "on_a_mac", lambda: mac)
        patch.start()
        self.addCleanup(patch.stop)

    def run_it(self, *words):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = components.main([words[0], str(self.profile), *words[1:]])
        return code, out.getvalue() + err.getvalue()

    def set(self, *words, code=0):
        got, said = self.run_it("set", *words)
        self.assertEqual(got, code, said)
        return said

    def code(self, *names):
        """The app's newest code, with these files."""
        def git(*command):
            subprocess.run(["git", "-C", str(self.app), "-c", "user.name=x", "-c", "user.email=x@example.com", *command],
                           check=True, capture_output=True)
        git("init", "-q")
        for name in names:
            path = self.app / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x")
            git("add", "-f", name)
        git("commit", "-q", "-m", "x")
        git("update-ref", "refs/remotes/origin/develop", "HEAD")

    def fitting(self):
        code, said = self.run_it("look")
        self.assertEqual(code, 0, said)
        return re.findall(r"^([\w-]+): fits", said, re.MULTILINE)

    # ---------------------------------------------------------------- noticing

    def test_each_kind_of_app_gets_what_fits_it(self):
        self.code("src/pages/Home.tsx", "package.json")
        self.assertEqual(self.fitting(), ["browser", "screens-first"])

    def test_an_apple_app(self):
        self.code("app/App.xcodeproj/project.pbxproj", "app/Home.swift")
        self.assertEqual(self.fitting(), ["apple", "screens-first"])

    def test_a_program_without_a_screen_gets_nothing(self):
        self.code("main.go", "README.md", "specs/idea/mockup.html", "docs/index.html", "web/node_modules/x/a.html")
        self.assertEqual(self.fitting(), [])
        self.assertIn("Nothing new fits", self.run_it("look")[1])

    def test_an_app_without_code_yet_goes_by_the_owners_words(self):
        self.assertIn("Go by what the owner said", self.run_it("look")[1])

    def test_what_the_owner_answered_isnt_offered_again(self):
        self.code("index.html")
        self.set("browser", "later")
        self.set("screens-first", "no")
        self.assertEqual(self.fitting(), [])

    def test_a_part_that_is_being_set_up_comes_back_after_an_interruption(self):
        self.code("index.html")
        self.set("browser", "agreed")
        self.assertIn("browser: agreed and not finished", self.run_it("look")[1])
        self.assertIn("no optional parts", self.run_it("rules")[1])       # its check hasn't worked yet

    # ---------------------------------------------------------------- recording

    def test_the_rest_of_the_facts_stays_word_for_word(self):
        before = self.facts.read_text()
        self.set("browser", "on", "--note", "npm start,  http://localhost:3000")
        self.set("browser", "on")               # the note stays
        self.set("screens-first", "on", "--ideas", "dark-mode, accounts")
        after = self.facts.read_text()
        head, words, rest = components.split(after)
        self.assertEqual((head + rest).split(), before.split())
        self.assertEqual(after.count(components.HEADING), 1)
        self.assertNotIn("<crewcontrol>", words)
        self.assertNotIn("<profile>", words)
        self.assertIn("Note: npm start, http://localhost:3000", words)
        said = self.run_it("rules")[1]
        self.assertIn(f"{ROOT}/components/screens-first/rules.md (only for dark-mode, accounts)", said)
        self.assertIn(f"{ROOT}/components/browser/rules.md\n    Note: npm start", said)

    def test_facts_that_end_with_the_section_or_have_no_heading(self):
        for text in (f"# App\n\n- Profile: {self.profile}\n", f"# App\n\n- Profile: {self.profile}\n\n## Components\n\nWords.\n"):
            self.facts.write_text(text)
            self.set("browser", "no")
            self.set("apple", "later")
            self.assertEqual(set(components.answers_in(self.facts.read_text())), {"browser", "apple"})
            self.assertIn(f"- Profile: {self.profile}\n", self.facts.read_text())

    def test_a_part_waits_for_what_it_needs(self):
        self.assertIn("browser or apple first", self.set("screens-first", "on", code=1))
        self.set("screens-first", "on", "--note", "make run, adb exec-out screencap")       # another kind of app
        self.assertIn("needs apple first", self.set("one-xcode", "on", code=1))
        self.set("apple", "on")
        self.assertIn("doesn't work on this Mac yet", self.set("one-xcode", "on", code=1))
        self.lock.touch()
        self.set("one-xcode", "on")

    def test_nothing_is_turned_off_under_a_part_that_needs_it(self):
        self.set("browser", "on")
        self.set("screens-first", "on")
        self.assertIn("screens-first needs browser", self.set("browser", "no", code=1))
        self.set("apple", "on")
        self.set("browser", "no")               # there's another way to take pictures now
        self.lock.touch()
        self.set("one-xcode", "on")
        self.assertIn("still works on this Mac", self.set("one-xcode", "no", code=1))
        self.lock.unlink()
        self.set("one-xcode", "no")

    def test_mistakes_change_nothing(self):
        before = self.facts.read_text()
        self.assertIn("there is no part", self.set("android", "on", code=1))
        self.assertIn("whole app", self.set("browser", "on", "--ideas", "dark-mode", code=1))
        self.assertIn("slugs", self.set("screens-first", "agreed", "--ideas", "Dark Mode", code=1))
        self.assertEqual(self.facts.read_text(), before)

    def test_a_line_nobody_can_read_is_never_passed_over(self):
        self.set("browser", "no")
        broken = self.facts.read_text().replace("- browser: no", "- browser: rather not")
        self.facts.write_text(broken)
        for words in (("rules",), ("look",), ("set", "apple", "on")):
            code, said = self.run_it(*words)
            self.assertEqual(code, 2)
            self.assertIn("rather not", said)
        self.assertEqual(self.facts.read_text(), broken)

    # ---------------------------------------------------------------- a computer that isn't a Mac

    def test_what_needs_a_mac_isnt_offered_or_recorded_elsewhere(self):
        self.on_a(mac=False)
        self.code("Package.swift", "index.html")
        self.assertEqual(self.fitting(), ["browser", "screens-first"])
        said = self.run_it("look")[1]
        self.assertIn("apple: don't offer it. The app has Package.swift, but this part only works on a Mac, so not on this computer", said)
        self.assertIn("Needs: browser\n", said)
        self.assertEqual(self.run_it("list")[1].count("It only works on a Mac, so not on this computer"), 2)
        self.lock.touch()
        for name in ("apple", "one-xcode"):
            for answer in ("agreed", "on"):
                self.assertIn(f"{name} only works on a Mac", self.set(name, answer, code=1))
            self.set(name, "later")
        self.set("browser", "on")

    def test_an_app_that_came_from_a_mac(self):
        self.set("apple", "on")
        self.set("screens-first", "on")
        self.on_a(mac=False)
        said = self.run_it("rules")[1]
        self.assertIn("apple is on, but it only works on a Mac", said)
        self.assertNotIn("components/apple/rules.md", said)
        self.assertIn("components/screens-first/rules.md", said)
        self.assertIn("browser first", self.set("screens-first", "on", code=1))     # apple is no help here
        self.set("apple", "no")
        self.on_a(mac=True)
        self.set("apple", "agreed")
        self.on_a(mac=False)
        self.assertIn("apple: agreed, but it only works on a Mac", self.run_it("look")[1])

    def test_a_system_nobody_knows_is_a_mistake(self):
        folder = self.home / "parts" / "x"
        folder.mkdir(parents=True)
        for systems, fine in (('["macos", "linux"]', True), ('["windows"]', False), ('"macos"', False)):
            (folder / "component.toml").write_text(f'title = "x"\noffer = "x"\nfits = "x"\nplatforms = {systems}\n')
            with self.subTest(systems), contextlib.nullcontext() if fine else self.assertRaises(components.ComponentError):
                self.real_catalog(self.home / "parts")

    # ---------------------------------------------------------------- the folders

    def test_every_part_is_whole(self):
        parts = components.catalog()
        self.assertEqual(set(parts), {path.name for path in components.FOLDER.iterdir() if path.is_dir()})
        for name, part in parts.items():
            with self.subTest(name):
                self.assertLessEqual({*part.needs, *part.needs_one_of}, set(parts))
                self.assertIn(f"`{name}`", (components.FOLDER / "README.md").read_text())
                setup = (components.FOLDER / name / "setup.md").read_text()
                for words in ("The owner's part", "Check it", "Record it", "Turning it off", f" {name} on"):
                    self.assertIn(words, setup)
                self.assertTrue((components.FOLDER / name / "rules.md").read_text())

    def test_what_every_app_gets_says_nothing_about_one_kind(self):
        for path in ("bots/shared/worker.md", "bots/reviewer/SOUL.md"):
            text = (ROOT / path).read_text()
            self.assertIn("scripts/components.py rules <profile>", text)
            self.assertNotRegex(text, r"--xcode|xcodebuild|disable-sandbox|iPhone")

    def test_the_mark_has_one_name_or_the_other(self):
        line = {"design": "x", "ticket": "T-1", "by": "architect"}
        for more, fine in (({"screen": "no"}, True), ({"xcode": "no"}, True), ({"screen": "yes", "for": "the page"}, True),
                           ({"screen": "yes"}, False), ({"screen": "no", "for": "the page"}, False), ({}, False),
                           ({"screen": "no", "xcode": "no"}, False), ({"screen": "maybe"}, False)):
            with self.subTest(more):
                event = json.dumps({**line, "event": "ticket_marked", **more})
                if fine:
                    ledger.checked(event)
                else:
                    self.assertRaises(ledger.LedgerError, ledger.checked, event)
        self.assertEqual(ledger.marks([{"event": "ticket_marked", "ticket": "T-1", "screen": "yes"},
                                       {"event": "ticket_marked", "ticket": "T-2", "xcode": "no"}]), {"T-1": "yes", "T-2": "no"})


if __name__ == "__main__":
    unittest.main()
