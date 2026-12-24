import contextlib
import io
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import save_docs  # noqa: E402

SCRIPT = Path(save_docs.__file__)
# Quick, and the same on every computer. No hooks, so a test that needs one switches them on.
SETTINGS = """[user]
	name = Test
	email = test@example.com
[init]
	templateDir =
[commit]
	gpgSign = false
[gc]
	auto = 0
[maintenance]
	auto = false
[receive]
	autogc = false
[core]
	hooksPath = /dev/null
	fsync = none
"""


def git(*args, at):
    return subprocess.run(["git", *args], cwd=at, check=True, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True).stdout.strip()


class SaveDocsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """One project and its GitHub, made once. Each test gets its own copy."""
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        home = Path(folder.name).resolve()
        (home / "gitconfig").write_text(SETTINGS)
        cls.enterClassContext(mock.patch.dict(os.environ, {
            "GIT_CONFIG_GLOBAL": str(home / "gitconfig"), "GIT_CONFIG_SYSTEM": os.devnull}))
        cls.template = home / "template"
        project = cls.template / "project"
        project.mkdir(parents=True)
        git("init", "--quiet", "--bare", "--initial-branch=main", "remote.git", at=cls.template)
        git("init", "--quiet", "--initial-branch=main", at=project)
        git("remote", "add", "origin", "../remote.git", at=project)
        for branch, name in (("main", "README.md"), ("develop", "app.py")):
            if branch != "main":
                git("switch", "--quiet", "-c", branch, at=project)
            (project / name).write_text("text")
            git("add", "--all", at=project)
            git("commit", "--quiet", "-m", name, at=project)
        git("push", "--quiet", "origin", "main", "develop", at=project)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve() / "home"
        shutil.copytree(self.template, self.home)
        self.remote = self.home / "remote.git"
        self.project = self.home / "project"

    def git(self, *args, at=None):
        return git(*args, at=at or self.project)

    def write(self, path, text="text", at=None):
        file = (at or self.project) / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)

    def commit(self, message, at=None):
        self.git("add", "--all", at=at)
        self.git("commit", "--quiet", "-m", message, at=at)

    def save(self, slug="dark-mode", *rest, at=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = save_docs.main([str(at or self.project), slug, *rest])
        return code, out.getvalue() + err.getvalue()

    def saved(self, slug="dark-mode", at=None):
        """The idea files on the branch, on GitHub unless told otherwise."""
        names = self.git("ls-tree", "-r", "--name-only", f"design/{slug}", "specs", "plans", at=at or self.remote)
        return names.splitlines()

    def tip(self, slug="dark-mode", at=None):
        return self.git("rev-parse", f"refs/heads/design/{slug}", at=at or self.remote)

    def unplug(self):
        self.git("remote", "set-url", "origin", "../gone.git")

    def plug_in(self):
        self.git("remote", "set-url", "origin", "../remote.git")

    def test_every_file_of_the_idea_is_saved(self):
        files = ["plans/dark-mode-APP-12.md", "plans/dark-mode-brief.md", "plans/dark-mode.md",
                 "specs/dark-mode.md", "specs/dark-mode/img/a b.png", "specs/dark-mode/méridien.html"]
        for path in files:
            self.write(path)
        self.write("specs/dark-mode/.DS_Store")
        code, words = self.save()
        self.assertEqual((code, words), (0, "Saved 6 files on design/dark-mode\n"))
        self.assertEqual(self.git("-c", "core.quotePath=false", "ls-tree", "-r", "--name-only", "design/dark-mode",
                                  "specs", "plans", at=self.remote).splitlines(), files)
        # It starts from develop, so merging it brings only these files.
        self.assertEqual(self.git("rev-parse", "design/dark-mode^", at=self.remote),
                         self.git("rev-parse", "develop", at=self.remote))

    def test_the_checkout_is_left_alone(self):
        self.write("specs/dark-mode.md")
        self.write("staged.py", "half done")
        self.git("add", "staged.py")
        self.write("app.py", "changed")
        self.write("untracked.txt")
        before = [self.git("status", "--porcelain"), self.git("rev-parse", "HEAD", "develop", "origin/develop")]
        index = (self.project / ".git" / "index").read_bytes()      # after status, which may refresh it
        self.assertEqual(self.save()[0], 0)
        self.assertEqual((self.project / ".git" / "index").read_bytes(), index)
        self.assertEqual([self.git("status", "--porcelain"), self.git("rev-parse", "HEAD", "develop", "origin/develop")],
                         before)
        self.assertEqual(self.git("branch", "--show-current"), "develop")
        self.assertNotIn("staged.py", self.git("ls-tree", "-r", "--name-only", "design/dark-mode"))

    def test_nothing_changed_makes_no_commit(self):
        self.write("specs/dark-mode.md")
        self.save()
        tip = self.tip()
        self.assertEqual(self.save(), (0, "Already saved on design/dark-mode\n"))
        self.assertEqual(self.tip(), tip)

    def test_changed_and_deleted_files(self):
        self.write("specs/dark-mode.md", "one")
        self.write("specs/dark-mode/old.html")
        self.save()
        self.write("specs/dark-mode.md", "two")
        (self.project / "specs/dark-mode/old.html").unlink()
        self.assertEqual(self.save(), (0, "Saved 2 files on design/dark-mode\n"))
        self.assertEqual(self.saved(), ["specs/dark-mode.md"])
        self.assertEqual(self.git("show", "design/dark-mode:specs/dark-mode.md", at=self.remote), "two")

    def test_names_that_start_the_same_stay_apart(self):
        for path in ("specs/dark.md", "plans/dark.md", "plans/dark-brief.md", "plans/dark-APP-1.md",
                     "specs/dark-mode.md", "specs/dark-mode/a.html", "plans/dark-mode.md",
                     "plans/dark-mode-brief.md", "plans/dark-mode-APP-2.md"):
            self.write(path)
        self.assertEqual(self.save("dark")[0], 0)
        self.assertEqual(self.save("dark-mode")[0], 0)
        self.assertEqual(self.saved("dark"),
                         ["plans/dark-APP-1.md", "plans/dark-brief.md", "plans/dark.md", "specs/dark.md"])
        self.assertEqual(self.saved("dark-mode"),
                         ["plans/dark-mode-APP-2.md", "plans/dark-mode-brief.md", "plans/dark-mode.md",
                          "specs/dark-mode.md", "specs/dark-mode/a.html"])

    def test_another_ideas_files_already_on_the_starting_branch_stay(self):
        self.write("plans/dark-mode.md")
        self.commit("shipped")
        self.git("push", "--quiet", "origin", "develop")
        self.write("plans/dark.md")
        self.save("dark")
        self.assertEqual(self.saved("dark"), ["plans/dark-mode.md", "plans/dark.md"])

    def test_without_a_connection_it_is_saved_here_and_pushed_later(self):
        self.write("specs/dark-mode.md")
        self.unplug()
        code, words = self.save()
        self.assertEqual(code, 1)
        self.assertIn("isn't backed up", words)
        self.assertEqual(self.saved(at=self.project), ["specs/dark-mode.md"])
        self.assertEqual(self.save()[0], 1)         # nothing new, but still not backed up
        self.plug_in()
        self.assertEqual(self.save()[0], 0)
        self.assertEqual(self.tip(), self.tip(at=self.project))
        self.unplug()
        self.assertEqual(self.save()[0], 0)         # GitHub already had all of it

    def test_without_a_github_repository(self):
        self.git("remote", "remove", "origin")
        self.write("specs/dark-mode.md")
        code, words = self.save()
        self.assertEqual(code, 1)
        self.assertIn("no GitHub repository yet", words)
        self.assertEqual(self.saved(at=self.project), ["specs/dark-mode.md"])

    def other_computer(self):
        other = self.home / "other"
        self.git("clone", "--quiet", str(self.remote), str(other), at=self.home)
        return other

    def up_to_date_computer(self):
        """One that has everything saved so far, and saved it itself."""
        return Path(shutil.copytree(self.project, self.home / "other"))

    def take_over(self, words):
        """Run the commands the refusal gives."""
        for line in words.splitlines():
            if line.strip().startswith("git "):
                subprocess.run(shlex.split(line), check=True, stdin=subprocess.DEVNULL, capture_output=True)

    def test_newer_documents_on_github_are_never_replaced_silently(self):
        self.write("specs/dark-mode.md", "one")
        self.save()
        other = self.other_computer()
        self.git("checkout", "--quiet", "origin/design/dark-mode", "--", "specs", at=other)
        self.assertEqual(self.save(at=other)[0], 0)         # it has everything, so it may go on from there
        self.write("specs/dark-mode.md", "two", at=other)
        self.write("plans/dark-mode.md", "plan", at=other)
        self.assertEqual(self.save(at=other)[0], 0)
        theirs, mine = self.tip(), self.tip(at=self.project)
        for text in ("one", "three"):       # an old copy, and one that was changed here as well
            self.write("specs/dark-mode.md", text)
            code, words = self.save()
            self.assertEqual(code, 2)
            self.assertIn("plans/dark-mode.md, specs/dark-mode.md", words)
            self.assertEqual((self.tip(), self.tip(at=self.project)), (theirs, mine))
            self.assertEqual((self.project / "specs/dark-mode.md").read_text(), text)
        self.take_over(words)
        self.assertEqual((self.project / "plans/dark-mode.md").read_text(), "plan")
        self.assertEqual(self.save()[0], 0)
        self.write("specs/dark-mode.md", "three")
        self.assertEqual(self.save()[0], 0)
        self.assertEqual(self.git("rev-parse", "design/dark-mode^", at=self.remote), theirs)
        self.assertEqual(self.saved(), ["plans/dark-mode.md", "specs/dark-mode.md"])

    def test_a_computer_with_only_an_old_document_cannot_empty_the_branch(self):
        for path in ("specs/dark.md", "specs/dark/a.html", "plans/dark.md", "plans/dark-brief.md", "plans/dark-APP-1.md"):
            self.write(path)
        self.save("dark")
        theirs = self.tip("dark")
        other = self.other_computer()
        self.write("specs/dark.md", "older", at=other)
        code, words = self.save("dark", at=other)
        self.assertEqual((code, self.tip("dark")), (2, theirs))
        self.assertIn("plans/dark-APP-1.md", words)

    def test_a_document_removed_on_another_computer_does_not_come_back(self):
        self.write("specs/dark-mode.md")
        self.write("specs/dark-mode/old.html")
        self.save()
        other = self.up_to_date_computer()
        (other / "specs/dark-mode/old.html").unlink()
        self.save(at=other)
        code, words = self.save()
        self.assertEqual(code, 2)
        self.assertIn("Removed there: specs/dark-mode/old.html", words)
        (self.project / "specs/dark-mode/old.html").unlink()
        self.assertEqual(self.save()[0], 0)

    def test_changes_to_different_documents_on_two_computers_are_combined(self):
        self.write("specs/dark-mode.md", "one")
        self.save()
        other = self.up_to_date_computer()
        for folder in (other, self.project):
            self.write("plans/dark-mode.md", "plan", at=folder)
        self.save(at=other)
        self.write("specs/dark-mode.md", "two")
        self.assertEqual(self.save()[0], 0)
        self.assertEqual(self.git("show", "design/dark-mode:specs/dark-mode.md", at=self.remote), "two")

    def test_work_saved_offline_on_two_computers_keeps_both_histories(self):
        self.write("specs/dark-mode.md", "one")
        self.save()
        other = self.up_to_date_computer()
        self.unplug()
        self.write("specs/dark-mode.md", "offline")
        self.save()
        mine = self.tip(at=self.project)
        self.write("specs/dark-mode.md", "theirs", at=other)
        self.save(at=other)
        theirs = self.tip()
        self.plug_in()
        code, words = self.save()
        self.assertEqual((code, self.tip()), (2, theirs))
        self.take_over(words)
        self.assertEqual(self.save()[0], 0)
        self.assertEqual(self.git("rev-parse", "design/dark-mode^1", "design/dark-mode^2", at=self.remote).split(),
                         [theirs, mine])

    def test_the_projects_own_record_of_github_is_left_alone(self):
        """Even when a commit has to be fetched first."""
        other = self.other_computer()
        self.git("switch", "--quiet", "develop", at=other)
        self.write("app.py", "newer", at=other)
        self.commit("newer", at=other)
        self.git("push", "--quiet", "origin", "develop", at=other)
        before = self.git("rev-parse", "origin/develop")
        self.write("specs/dark-mode.md")
        self.assertEqual(self.save()[0], 0)
        self.assertEqual(self.git("show", "design/dark-mode:app.py", at=self.remote), "newer")
        self.assertEqual(self.git("rev-parse", "origin/develop"), before)

    def moving_push(self, times):
        """Another computer pushes just before each of our first pushes."""
        real, left = save_docs.Repo.run, [times]

        def run(repo, *args, **options):
            if args[0] == "push" and left[0]:
                left[0] -= 1
                old = self.git("rev-parse", "--verify", "design/dark-mode^{commit}", at=self.remote)
                new = self.git("commit-tree", f"{old}^{{tree}}", "-p", old, "-m", "theirs", at=self.remote)
                self.git("update-ref", "refs/heads/design/dark-mode", new, at=self.remote)
            return real(repo, *args, **options)
        return mock.patch.object(save_docs.Repo, "run", run)

    def test_when_github_moves_it_tries_once_more_and_never_forces(self):
        self.write("specs/dark-mode.md", "one")
        self.save()
        self.write("specs/dark-mode.md", "two")
        self.enterContext(mock.patch("save_docs.time.sleep"))
        with self.moving_push(1):
            self.assertEqual(self.save()[0], 0)
        self.assertIn("theirs", self.git("log", "--format=%s", "design/dark-mode", at=self.remote).splitlines())
        self.assertEqual(self.git("show", "design/dark-mode:specs/dark-mode.md", at=self.remote), "two")
        self.write("specs/dark-mode.md", "three")
        with self.moving_push(9):
            code, words = self.save()
        self.assertEqual(code, 1)
        self.assertIn("may not be backed up", words)

    def test_a_push_github_refuses_is_reported(self):
        hook = self.remote / "hooks" / "pre-receive"
        hook.parent.mkdir(exist_ok=True)
        self.git("config", "core.hooksPath", str(hook.parent), at=self.remote)
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        self.write("specs/dark-mode.md")
        code, words = self.save()
        self.assertEqual(code, 1)
        self.assertIn("GitHub refused it", words)

    def test_bots_saving_at_the_same_time(self):
        slugs = ["dark", "dark-mode", "dark-mode", "export", "export"]
        for slug in set(slugs):
            self.write(f"specs/{slug}.md")
        running = [subprocess.Popen([sys.executable, str(SCRIPT), str(self.project), slug],
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for slug in slugs]
        for process in running:
            words = process.communicate(timeout=60)[0]
            self.assertEqual(process.returncode, 0, words)
        for slug in set(slugs):
            self.assertEqual(self.saved(slug), [f"specs/{slug}.md"])

    def test_the_starting_branch(self):
        self.git("push", "--quiet", "origin", "develop:trunk")
        self.write("specs/dark-mode.md")
        self.write("specs/export.md")
        self.write("extra.py")
        self.git("add", "extra.py")
        self.git("commit", "--quiet", "-m", "extra")
        self.git("push", "--quiet", "origin", "HEAD:trunk")
        self.save("dark-mode", "--base", "trunk")
        self.assertIn("extra.py", self.git("ls-tree", "--name-only", "design/dark-mode", at=self.remote))
        self.save("export", "--base", "missing")    # GitHub's default branch
        self.assertNotIn("app.py", self.git("ls-tree", "--name-only", "design/export", at=self.remote))

    def test_what_it_refuses(self):
        self.write("specs/dark-mode.md")
        self.assertEqual(self.save("Dark Mode")[0], 2)
        self.assertEqual(self.save("../etc")[0], 2)
        self.assertEqual(self.save("missing")[0], 2)
        self.assertEqual(self.save(at=self.project / "specs")[0], 2)
        self.assertEqual(self.save(at=self.home / "nowhere")[0], 2)
        self.save()
        self.git("stash", "--include-untracked", "--quiet")
        self.git("switch", "--quiet", "design/dark-mode")
        self.write("specs/dark-mode.md", "two")
        code, words = self.save()
        self.assertEqual(code, 2)
        self.assertIn("Switch that folder", words)

    def test_a_typo_cannot_empty_a_saved_idea(self):
        self.write("specs/dark-mode.md")
        self.save()
        (self.project / "specs/dark-mode.md").unlink()
        self.assertEqual(self.save()[0], 2)
        self.assertEqual(self.saved(), ["specs/dark-mode.md"])

    def test_a_project_without_commits(self):
        empty = self.home / "empty"
        self.git("init", "--quiet", str(empty), at=self.home)
        self.write("specs/dark-mode.md", at=empty)
        code, words = self.save(at=empty)
        self.assertEqual(code, 2)
        self.assertIn("no commits yet", words)

    def test_links_to_files_elsewhere_are_not_saved(self):
        self.write("secret.txt")
        self.write("specs/dark-mode.md")
        (self.project / "specs/dark-mode").mkdir()
        (self.project / "specs/dark-mode/link.txt").symlink_to(self.project / "secret.txt")
        self.save()
        self.assertEqual(self.saved(), ["specs/dark-mode.md"])


if __name__ == "__main__":
    unittest.main()
