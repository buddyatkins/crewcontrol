import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import update  # noqa: E402

READY = {"ready": True, "steps": [{"id": "crew", "title": "x", "state": "done"}]}


class UpdateTest(unittest.TestCase):
    """Real git, with a folder as GitHub. gh, Orca and the set-up are fakes."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        here = Path(tmp.name).resolve()
        self.maker, self.github, self.copy, self.bin = here / "maker", here / "hub.git", here / "copy", here / "bin"
        self.bin.mkdir()
        clean = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}"}
        clean |= {f"GIT_{who}_{what}": "a@b" for who in ("AUTHOR", "COMMITTER") for what in ("NAME", "EMAIL")}
        self.now, self.busy = 1_000_000, []
        for patch in (mock.patch.dict(os.environ, clean), mock.patch.object(update, "ROOT", self.copy),
                      mock.patch.object(update.install_bots, "main_copy", lambda: None),
                      mock.patch.object(update, "repository", lambda: "someone/crew"),
                      mock.patch.object(update, "at_work", lambda: self.busy),
                      mock.patch.object(update, "PLACES", ()),
                      mock.patch.object(update.time, "time", lambda: self.now)):
            patch.start()
            self.addCleanup(patch.stop)
        self.git(here, "init", "-q", "-b", "main", str(self.maker))
        (self.maker / "scripts").mkdir()
        (self.maker / ".gitignore").write_text(".local/\nset-up-ran\n")
        self.set_up_says(READY)
        self.first = self.commit("one")
        self.git(here, "clone", "-q", "--bare", str(self.maker), str(self.github))
        self.git(self.maker, "remote", "add", "origin", str(self.github))
        self.git(here, "clone", "-q", str(self.github), str(self.copy))
        self.newest()

    def git(self, folder, *command):
        return subprocess.run(["git", *command], cwd=folder, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, text):
        (self.maker / "file").write_text(text)
        self.git(self.maker, "add", "-A")
        self.git(self.maker, "commit", "-qm", text)
        return self.git(self.maker, "rev-parse", "HEAD")

    def push(self, text):
        version = self.commit(text)
        self.git(self.maker, "push", "-q", "origin", "main")
        return version

    def set_up_says(self, data):
        (self.maker / "scripts" / "setup_crew.py").write_text(
            f"open('set-up-ran', 'a').write('x')\nprint({json.dumps(json.dumps(data))})\n")

    def release(self, version, name="2026.12.28"):
        self.git(self.maker, "tag", "-f", name, version)
        self.git(self.maker, "push", "-qf", "origin", f"refs/tags/{name}")
        self.newest(name)

    def newest(self, name="", code=0):
        """gh's answer: the name of the newest release."""
        (self.bin / "gh").write_text(f"#!/bin/sh\necho '{name}'\nexit {code}\n")
        (self.bin / "gh").chmod(0o755)

    def run_it(self, command="check"):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = update.main([command])
        return code, out.getvalue()

    def here(self):
        return self.git(self.copy, "rev-parse", "HEAD")

    def set_up_ran(self):
        path = self.copy / "set-up-ran"
        return len(path.read_text()) if path.exists() else 0

    def test_takes_a_release_and_wakes_nobody(self):
        self.assertEqual(self.run_it(), (1, "CrewControl is up to date\n"))
        new = self.push("two")
        self.assertEqual(self.run_it()[1], "CrewControl is up to date\n")       # not released yet
        self.release(new)
        code, said = self.run_it()
        self.assertEqual((code, self.here(), self.set_up_ran()), (1, new, 1))
        self.assertIn("was updated", said)
        self.assertEqual(self.run_it()[0], 1)
        self.assertEqual(self.set_up_ran(), 1)
        self.assertEqual((update.read()["last"]["from"], update.read()["last"]["to"]), (self.first, new))

    def test_takes_the_release_and_not_what_came_after_it(self):
        good = self.push("two")
        self.release(good)
        self.push("three")
        self.run_it()
        self.assertEqual(self.here(), good)
        self.assertIn("up to date", self.run_it()[1])
        self.assertEqual(self.here(), good)

    def test_ignores_a_release_that_isnt_on_main_or_has_an_odd_name(self):
        self.git(self.maker, "checkout", "-qb", "other")
        stray = self.commit("stray")
        self.git(self.maker, "checkout", "-q", "main")
        self.push("two")
        self.release(stray)
        self.assertIn("isn't part of", self.run_it()[1])
        self.newest("--upload-pack=x")
        self.assertIn("a name that isn't", self.run_it()[1])
        self.assertEqual(self.here(), self.first)

    def test_nothing_happens_when_github_doesnt_say(self):
        self.release(self.push("two"))
        self.newest(code=1)
        self.assertIn("didn't say", self.run_it()[1])
        self.newest("2027.01.01")
        self.assertIn("couldn't be fetched", self.run_it()[1])
        self.assertEqual(self.here(), self.first)

    def test_own_changes_are_kept(self):
        self.release(self.push("two"))
        (self.copy / "file").write_text("mine")
        self.assertIn("aren't saved in git", self.run_it()[1])
        self.assertEqual((self.here(), (self.copy / "file").read_text()), (self.first, "mine"))
        self.git(self.copy, "commit", "-qam", "mine")
        self.assertIn("changes of its own", self.run_it()[1])
        self.assertIn("changes of its own", self.run_it("now")[1])
        self.assertEqual((self.copy / "file").read_text(), "mine")

    def test_a_copy_that_is_ahead_is_up_to_date(self):
        (self.copy / "file").write_text("mine")
        self.git(self.copy, "commit", "-qam", "mine")
        self.assertIn("up to date", self.run_it()[1])

    def test_another_branch_is_left_alone(self):
        self.release(self.push("two"))
        self.git(self.copy, "checkout", "-qb", "trying")
        self.assertIn("changes of its own", self.run_it()[1])
        self.assertEqual(self.here(), self.first)

    def test_a_file_in_the_way_leaves_nothing_half_done(self):
        (self.maker / "extra").write_text("theirs")
        self.release(self.push("two"))
        (self.copy / "extra").write_text("mine")
        for command in ("now", "check"):
            self.assertIn("couldn't add", self.run_it(command)[1])
            self.assertNotIn("unfinished", update.read())
        self.assertEqual((self.here(), (self.copy / "extra").read_text()), (self.first, "mine"))

    def test_waits_for_a_quiet_crew_but_not_for_ever(self):
        new = self.push("two")
        self.release(new)
        self.busy = ["Builder"]
        code, said = self.run_it()
        self.assertEqual((code, self.here()), (1, self.first))
        self.assertIn("Builder", said)
        self.now += update.WAIT_FOR_QUIET - 1
        self.run_it()
        self.assertEqual(self.here(), self.first)
        self.now += 1
        self.assertEqual((self.run_it()[0], self.here()), (1, new))

    def test_now_doesnt_wait(self):
        new = self.push("two")
        self.release(new)
        self.busy = ["Builder"]
        self.assertEqual((self.run_it("now")[0], self.here()), (0, new))

    def test_without_orca_nothing_changes_even_after_a_day(self):
        self.release(self.push("two"))
        self.busy = None
        self.run_it()
        self.now += 2 * update.WAIT_FOR_QUIET
        self.assertIn("Orca didn't answer", self.run_it()[1])
        self.assertIn("Orca didn't answer", self.run_it("now")[1])
        self.assertEqual(self.here(), self.first)

    def test_tells_the_owner_once_when_something_stays_in_the_way(self):
        self.release(self.push("two"))
        (self.copy / "file").write_text("mine")
        self.assertEqual(self.run_it()[0], 1)
        self.now += update.TELL_AFTER
        self.assertEqual(self.run_it()[0], 0)
        self.assertIn("aren't saved", self.run_it("status")[1])
        self.now += update.HOUR
        self.assertEqual(self.run_it()[0], 1)
        self.now += update.TELL_AGAIN
        self.assertEqual(self.run_it()[0], 0)
        self.git(self.copy, "checkout", "file")
        self.assertEqual(self.run_it()[0], 1)
        self.assertNotIn("why", update.read())

    def test_an_update_that_was_cut_off_is_finished(self):
        new = self.push("two")
        self.release(new)
        with mock.patch.object(update, "finish", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.run_it()
        self.assertEqual((self.here(), self.set_up_ran()), (new, 0))
        self.run_it()
        self.assertEqual(self.set_up_ran(), 1)
        self.assertNotIn("unfinished", update.read())

    def test_a_crew_that_isnt_ready_after_it_is_told_at_the_second_try(self):
        self.set_up_says({"ready": False, "steps": [{"id": "orca", "title": "Orca is too old", "state": "todo"},
                                                    {"id": "updates", "title": "no updates", "state": "todo"}]})
        self.release(self.push("two"))
        code, said = self.run_it()
        self.assertEqual(code, 1)
        self.assertIn("isn't ready: Orca is too old\n", said)
        self.now += update.HOUR
        self.assertEqual((self.run_it()[0], self.set_up_ran()), (0, 2))
        self.assertIn("Orca is too old", self.run_it("status")[1])

    def test_a_missing_automation_doesnt_keep_an_update_unfinished(self):
        self.set_up_says({"ready": False, "steps": [{"id": "updates", "title": "no updates", "state": "todo"}]})
        self.release(self.push("two"))
        self.assertEqual(self.run_it("now")[0], 0)
        self.assertNotIn("unfinished", update.read())

    def test_a_set_up_that_breaks_is_reported(self):
        (self.maker / "scripts" / "setup_crew.py").write_text("raise SystemExit(2)\n")
        self.release(self.push("two"))
        self.assertIn("stopped with a mistake", self.run_it()[1])
        self.assertIn("unfinished", update.read())

    def test_tells_the_owner_about_an_apps_older_block_list(self):
        self.release(self.push("two"))
        with mock.patch.object(update, "older_lists", lambda: ["Notes"]):
            self.assertEqual(self.run_it()[0], 0)
            self.assertEqual(self.run_it()[0], 1)       # once
            self.assertIn("The coding workers of Notes", self.run_it("status")[1])

    def test_which_apps_have_an_older_block_list(self):
        app = self.copy.parent / "app"
        (app / ".crewcontrol").mkdir(parents=True)
        (self.copy / ".local").mkdir()
        (self.copy / ".local" / "projects.md").write_text(
            f"| Project | What | Facts |\n|---|---|---|\n| Notes | x | {app}/.crewcontrol/project.md |\n| Gone | x | /no/a/b.md |\n")
        self.assertEqual(update.older_lists(), ["Notes"])
        update.install_bots.add_blocks(app)
        self.assertEqual(update.older_lists(), [])

    def test_the_list_that_counts_is_the_one_on_github(self):
        app = self.copy.parent / "app"
        self.git(self.maker, "checkout", "-qb", "develop")
        self.git(self.maker, "push", "-q", "origin", "develop")
        self.git(self.copy.parent, "clone", "-qb", "develop", str(self.github), str(app))
        facts = app / ".crewcontrol" / "project.md"
        facts.parent.mkdir()
        facts.write_text(f"- Profile: {ROOT / 'examples' / 'profile.toml'}\n")
        with mock.patch.object(update, "apps", lambda: [("Notes", app, facts)]):
            self.assertEqual(update.older_lists(), ["Notes"])
            update.install_bots.add_blocks(self.maker)
            self.git(self.maker, "add", "-Af")
            self.git(self.maker, "commit", "-qm", "list")
            self.git(self.maker, "push", "-q", "origin", "develop")
            self.assertEqual(update.older_lists(), [])
            self.assertFalse((app / ".claude").exists())

    def test_only_an_older_page_is_started_again(self):
        calls = []

        def run(*command, seconds=60):
            calls.append(command[2:])
            return 0, json.dumps({"pages": [{"app": "Notes", "state": "older version"}, {"app": "Shop", "state": "running"},
                                            {"app": "the demo", "state": "older version"}]})
        with mock.patch.object(update, "run", run), \
                mock.patch.object(update, "apps", lambda: [("Notes", Path("/n"), None), ("Shop", Path("/s"), None)]):
            update.restart_crew_view()
        self.assertEqual(calls, [("status", "--json"), ("start", "Notes", "--json")])


class AskingTest(unittest.TestCase):
    def test_who_is_at_work(self):
        def place(bot, *states):
            return {"bot": bot, "agents": [{"state": state} for state in states]}
        places = [place("Builder", "done", "working"), place("Reviewer", "done"), place(None, "working"), place("Mine", "working"),
                  {"bot": "Release"}]
        for said, expected in (((0, json.dumps({"ok": True, "result": {"worktrees": places}}), ""), ["Builder"]),
                               ((1, "", "no"), None), (None, None)):
            with mock.patch.object(update.install_bots, "ask", lambda _command, said=said: said):
                self.assertEqual(update.at_work(), expected)

    def test_which_repository(self):
        for address, expected in (("https://github.com/some-one/crew.control.git", "some-one/crew.control"),
                                  ("git@github.com:a/b.git", "a/b"), ("https://github.com/a/b/", "a/b"),
                                  ("https://example.com/a/b", None), ("", None)):
            with mock.patch.object(update, "git", lambda *_command, address=address: (0, address)):
                self.assertEqual(update.repository(), expected)


if __name__ == "__main__":
    unittest.main()
