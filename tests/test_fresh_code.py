import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import fresh_code  # noqa: E402
import save_docs  # noqa: E402
from tests.test_save_docs import SETTINGS, git  # noqa: E402

SCRIPT = ROOT / "scripts" / "fresh_code.py"
PROFILE = (ROOT / "examples" / "profile.toml").read_text(encoding="utf-8")


class FreshCodeTest(unittest.TestCase):
    """The branches are called live and next, so nothing can rely on the usual names."""

    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        home = Path(folder.name).resolve()
        (home / "gitconfig").write_text(SETTINGS)
        cls.enterClassContext(mock.patch.dict(os.environ, {
            "GIT_CONFIG_GLOBAL": str(home / "gitconfig"), "GIT_CONFIG_SYSTEM": os.devnull}))
        cls.template = home / "template"
        other = cls.template / "someone else"
        other.mkdir(parents=True)
        git("init", "--quiet", "--bare", "--initial-branch=live", "remote.git", at=cls.template)
        git("init", "--quiet", "--initial-branch=live", at=other)
        git("remote", "add", "origin", "../remote.git", at=other)
        (other / ".gitignore").write_text(".crewcontrol/\nbuild/\n")
        (other / "app.py").write_text("one")
        git("add", "--all", at=other)
        git("commit", "--quiet", "-m", "one", at=other)
        git("switch", "--quiet", "-c", "next", at=other)
        git("push", "--quiet", "origin", "live", "next", at=other)
        git("clone", "--quiet", "--branch", "next", "remote.git", "my app", at=cls.template)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve() / "home"
        shutil.copytree(self.template, self.home)
        self.other, self.project = self.home / "someone else", self.home / "my app"
        git("remote", "set-url", "origin", str(self.home / "remote.git"), at=self.project)
        self.profile = self.home / "local" / "my-app.toml"
        self.profile.parent.mkdir()
        self.profile.write_text(PROFILE.replace('production = "main"', 'production = "live"')
                                .replace('staging = "develop"', 'staging = "next"'))
        facts = self.project / ".crewcontrol" / "project.md"
        facts.parent.mkdir()
        facts.write_text(f"# My app\n\n- Profile: {self.profile}\n")
        (self.profile.parent / "projects.md").write_text(
            f"| Project | What it is | Facts |\n|---|---|---|\n| Gone | x | /nowhere/project.md |\n| My app | x | {facts} |\n")
        for path in ("plans/idea.md", "specs/idea.md"):     # only on this computer, as the crew's plans are
            (self.project / path).parent.mkdir()
            (self.project / path).write_text("mine")
        self.develop = self.project / ".crewcontrol/code/develop"

    def run_it(self, *rest):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = fresh_code.main(["--profile", str(self.profile), *rest])
        return code, out.getvalue(), err.getvalue()

    def fresh(self, *rest):
        code, out, err = self.run_it(*rest)
        self.assertEqual((code, out.count("\n")), (0, 1), err)
        return Path(out.strip())

    def ship(self, text, name="app.py", branch="next"):
        """Somebody else's change reaches GitHub."""
        git("switch", "--quiet", branch, at=self.other)
        (self.other / name).parent.mkdir(exist_ok=True)
        (self.other / name).write_text(text)
        git("add", "--all", "--force", at=self.other)
        git("commit", "--quiet", "-m", text, at=self.other)
        git("push", "--quiet", "--force", "origin", branch, at=self.other)
        return git("rev-parse", "HEAD", at=self.other)

    def aside(self):
        return [path for path in self.develop.parent.glob("develop-old-*")]

    def refused(self, *words):
        """It says why, prints no folder and leaves the copy as it was."""
        before = {p: p.read_bytes() for p in self.develop.rglob("*") if p.is_file()}
        code, out, err = self.run_it()
        self.assertEqual((code, out), (1, ""))
        for word in words:
            self.assertIn(word, err)
        self.assertNotIn("Traceback", err)
        self.assertEqual({p: p.read_bytes() for p in self.develop.rglob("*") if p.is_file()}, before)

    def test_it_makes_a_copy_and_then_keeps_it_up_to_date(self):
        self.assertEqual(self.fresh(), self.develop)
        self.assertEqual((self.develop / "app.py").read_text(), "one")
        for text in ("two", "three"):
            commit = self.ship(text)
            self.assertEqual(self.fresh(), self.develop)
            self.assertEqual((self.develop / "app.py").read_text(), text)
            self.assertEqual(git("rev-parse", "HEAD", at=self.develop), commit)
        self.assertEqual(git("branch", "--show-current", at=self.develop), "")
        self.assertEqual(self.aside(), [])

    def test_production_is_a_copy_of_its_own(self):
        self.ship("two")
        develop, live = self.fresh(), self.fresh("--production")
        self.assertEqual(live, self.project / ".crewcontrol/code/production")
        self.assertEqual([(folder / "app.py").read_text() for folder in (develop, live)], ["two", "one"])

    def test_the_project_folder_is_left_alone(self):
        def state():
            return ((self.project / ".git/HEAD").read_text(), git("rev-parse", "next", at=self.project),
                    git("status", "--porcelain", at=self.project), (self.project / "app.py").read_text(),
                    (self.project / "plans/idea.md").read_text(), (self.project / "specs/idea.md").read_text())
        before = state()
        self.ship("theirs", "plans/idea.md")        # the same file, now on GitHub too: a pull would be refused
        self.assertEqual((self.fresh() / "plans/idea.md").read_text(), "theirs")
        self.assertEqual(state(), before)

    def test_other_branches_come_along_for_the_next_worker(self):
        git("switch", "--quiet", "-c", "feature/x", at=self.other)
        commit = self.ship("two", branch="feature/x")
        self.fresh()
        self.assertEqual(git("rev-parse", "origin/feature/x", at=self.project), commit)

    def test_git_ignores_the_copies_even_when_the_app_does_not(self):
        (self.project / ".gitignore").write_text("build/")
        self.fresh()
        self.fresh()
        self.assertNotIn(".crewcontrol", git("status", "--porcelain", "--untracked-files=all", at=self.project))
        self.assertEqual((self.project / ".git/info/exclude").read_text().count(".crewcontrol/"), 1)

    def test_changed_files_are_never_thrown_away(self):
        self.fresh()
        self.ship("two")
        (self.develop / "app.py").write_text("mine")
        self.refused("files in it were changed (app.py)", str(self.develop))
        git("add", "app.py", at=self.develop)
        self.refused("app.py")
        git("restore", "--staged", "--worktree", "app.py", at=self.develop)
        self.fresh()

    def test_a_commit_of_its_own_is_never_thrown_away(self):
        self.fresh()
        (self.develop / "app.py").write_text("mine")
        git("commit", "--quiet", "-am", "mine", at=self.develop)
        self.refused("a commit that isn't on GitHub")
        git("switch", "--quiet", "-c", "keep", at=self.develop)      # a branch keeps it
        self.fresh()
        self.assertEqual(git("show", "keep:app.py", at=self.project), "mine")

    def test_new_files_stay_and_are_not_overwritten(self):
        self.fresh()
        (self.develop / "build").mkdir()
        (self.develop / "build/out").write_text("mine")     # ignored
        (self.develop / "notes.txt").write_text("mine")
        self.ship("two")
        self.fresh()
        self.assertEqual((self.develop / "notes.txt").read_text(), "mine")
        for name in ("notes.txt", "build/out"):
            self.ship("theirs", name)
            self.refused("files that somebody already made there", name)
            (self.develop / name).unlink()
            self.fresh()
            self.assertEqual((self.develop / name).read_text(), "theirs")

    def test_history_rewritten_on_github_is_no_work_of_ours(self):
        self.ship("two")
        self.fresh()
        git("reset", "--quiet", "--hard", "HEAD~1", at=self.other)
        self.ship("three")
        self.assertEqual((self.fresh() / "app.py").read_text(), "three")

    def test_a_branch_that_does_not_exist_yet(self):
        git("push", "--quiet", "origin", "--delete", "next", at=self.other)
        self.refused("GitHub has no branch next")
        self.assertEqual(self.fresh("--production").name, "production")

    def test_a_branch_that_went_away_is_not_taken_for_the_newest(self):
        self.fresh()
        git("push", "--quiet", "origin", "--delete", "next", at=self.other)
        self.refused("GitHub has no branch next")

    def test_without_github_it_says_where_the_last_copy_is(self):
        remote = self.home / "remote.git"
        remote.rename(self.home / "away")
        self.refused("couldn't be fetched")
        (self.home / "away").rename(remote)
        self.fresh()
        remote.rename(self.home / "away")
        self.refused("couldn't be fetched", f"still in {self.develop}", "may be out of date")

    def test_another_branch_that_is_in_the_way_does_not_matter(self):
        git("update-ref", "refs/remotes/origin/old", "HEAD", at=self.project)
        git("switch", "--quiet", "-c", "old/name", at=self.other)
        self.ship("x", branch="old/name")
        self.ship("two")
        self.assertEqual((self.fresh() / "app.py").read_text(), "two")

    def test_an_app_that_is_not_there_yet(self):
        shutil.rmtree(self.project / ".git")
        self.refused("isn't a git project yet")
        (self.profile.parent / "projects.md").unlink()
        self.refused("no app with the profile")
        self.profile.write_text("[")
        self.refused("not valid TOML")

    def test_a_removed_copy_is_made_again(self):
        shutil.rmtree(self.fresh())
        self.assertEqual((self.fresh() / "app.py").read_text(), "one")
        self.assertEqual(self.aside(), [])

    def test_a_folder_that_is_no_copy_is_kept_under_another_name(self):
        self.develop.mkdir(parents=True)
        (self.develop / "app.py").write_text("whose?")
        code, out, err = self.run_it()
        self.assertEqual((code, out), (0, f"{self.develop}\n"))
        self.assertIn("It's kept as", err)
        self.assertEqual([(path / "app.py").read_text() for path in self.aside()], ["whose?"])
        self.assertEqual((self.develop / "app.py").read_text(), "one")

    def test_an_app_moved_from_another_computer(self):
        """The runbook copies .crewcontrol along, and then the copy's link leads nowhere."""
        self.fresh()
        (self.develop / ".git").write_text("gitdir: /nowhere/.git/worktrees/develop\n")
        self.assertEqual((self.fresh() / "app.py").read_text(), "one")
        self.assertEqual(len(self.aside()), 1)

    def test_a_power_cut_halfway_leaves_a_good_copy_next_time(self):
        self.fresh()
        self.ship("two")
        real = save_docs.Repo.run

        def cut(repo, *args, **options):
            if args[0] == "checkout":
                (self.develop / "app.py").write_text("tw")
                (self.develop / "new.py").write_text("half")
                raise KeyboardInterrupt
            return real(repo, *args, **options)
        with mock.patch.object(save_docs.Repo, "run", cut), self.assertRaises(KeyboardInterrupt):
            self.run_it()
        self.assertEqual((self.fresh() / "app.py").read_text(), "two")
        self.assertFalse((self.develop / "new.py").exists())
        self.assertEqual([(path / "app.py").read_text() for path in self.aside()], ["tw"])

    def test_a_first_copy_that_was_cut_off(self):
        real = save_docs.Repo.run

        def cut(repo, *args, **options):
            done = real(repo, *args, **options)
            if args[:2] == ("worktree", "add"):
                (self.develop / "app.py").unlink()
                raise KeyboardInterrupt
            return done
        with mock.patch.object(save_docs.Repo, "run", cut), self.assertRaises(KeyboardInterrupt):
            self.run_it()
        self.assertEqual((self.fresh() / "app.py").read_text(), "one")

    def test_a_lock_somebody_left_long_ago(self):
        self.fresh()
        self.ship("two")
        lock = Path(git("rev-parse", "--path-format=absolute", "--git-path", "index.lock", at=self.develop))
        lock.touch()
        with mock.patch.object(fresh_code.time, "sleep"):
            self.refused("index.lock")          # it may still be in use
        os.utime(lock, (time.time() - 3600,) * 2)
        self.assertEqual((self.fresh() / "app.py").read_text(), "two")

    def test_the_apps_own_hooks_do_not_run(self):
        hook = self.project / ".git/hooks/post-checkout"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text(f"#!/bin/sh\ntouch '{self.home}/ran'\n")
        hook.chmod(0o755)
        git("config", "core.hooksPath", str(hook.parent), at=self.project)
        self.fresh()
        self.ship("two")
        self.fresh()
        self.assertFalse((self.home / "ran").exists())

    def test_bots_that_call_at_the_same_moment(self):
        def at_once():
            calls = [subprocess.Popen([sys.executable, str(SCRIPT), "--profile", str(self.profile), *rest],
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                     for rest in ((), (), ("--production",))]
            return [(call.communicate(timeout=60), call.returncode) for call in calls]
        self.ship("two")
        for text in ("two", "three"):
            if text == "three":
                self.ship(text)
            for (out, err), code in at_once():
                self.assertEqual((code, err), (0, ""))
            self.assertEqual((self.develop / "app.py").read_text(), text)
        self.assertEqual(self.aside(), [])

    def test_waiting_for_a_bot_that_hangs_ends(self):
        self.fresh()
        with fresh_code.held(self.develop.parent / ".lock"), mock.patch.object(fresh_code, "WAIT", 0):
            self.refused("Another bot is still refreshing")

    def test_saving_documents_still_works_next_to_the_copies(self):
        self.fresh()
        self.fresh("--production")
        self.assertEqual(save_docs.save_docs(self.project, "idea", "next")[0], 0)


if __name__ == "__main__":
    unittest.main()
