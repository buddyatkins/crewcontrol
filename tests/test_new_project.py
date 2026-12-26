import contextlib
import io
import json
import os
import shlex
import subprocess
import sys
import tempfile
import tomllib
import unittest
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import new_project  # noqa: E402
from new_project import crewcontrol  # noqa: E402

LINEAR = ("--linear-team", "APP", "--linear-workspace", "w-1")


class NewProjectTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        self.project = self.home / "bill splitter"
        self.local = self.home / "local"
        self.profile = self.local / "bill-splitter.toml"
        self.facts = self.project / ".crewcontrol" / "project.md"
        # The tests may run in a temporary copy themselves.
        self.enterContext(mock.patch.object(new_project.install_bots, "main_copy", lambda: None))

    def test_a_temporary_copy_of_crewcontrol_is_refused(self):
        before = self.everything()
        with mock.patch.object(new_project.install_bots, "main_copy", lambda: Path("/main/crewcontrol")):
            code, out, err = self.set_up(*LINEAR)
        self.assertEqual((code, out, self.everything()), (2, "", before))
        self.assertIn("Run this in /main/crewcontrol", err)
        self.assertFalse(self.project.exists() or self.local.exists())

    def set_up(self, *rest, name="Bill splitter", folder=None, repository="acme/bill-splitter"):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = new_project.main([str(folder or self.project), "--name", name, "--repository", repository,
                                     "--local", str(self.local), *rest])
        return code, out.getvalue(), err.getvalue()

    def everything(self):
        return {str(path.relative_to(self.home)): path.read_bytes()
                for path in self.home.rglob("*") if path.is_file()}

    def test_a_new_project_with_linear(self):
        code, out, err = self.set_up(*LINEAR, "--production", "live", "--staging", "next")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual((self.project / ".crewcontrol/ledger.jsonl").read_text(), "")
        self.assertEqual((self.project / ".gitignore").read_text(), ".crewcontrol/\n")
        profile = crewcontrol.load_profile(self.profile)
        self.assertEqual((profile.project, profile.repository), ("Bill splitter", "acme/bill-splitter"))
        self.assertEqual((profile.linear.team, profile.linear.workspace), ("APP", "w-1"))
        self.assertEqual((profile.branches.production, profile.branches.staging), ("live", "next"))
        self.assertEqual((profile.paused, profile.max_builders, profile.max_open_prs), (True, 1, 2))
        self.assertTrue(all(profile.crews.values()))
        self.assertEqual(profile.environments, {})
        deny = json.loads((self.project / ".claude/settings.json").read_text())["permissions"]["deny"]
        self.assertIn("Bash(gh pr merge *)", deny)

    def test_the_facts_file_has_no_blanks_left(self):
        self.set_up(*LINEAR)
        text = self.facts.read_text()
        for fact in (self.project, self.profile, new_project.ROOT, self.project / ".crewcontrol/ledger.jsonl",
                     "acme/bill-splitter", "team `APP`, workspace `w-1`", "`--workspace w-1` to every"):
            self.assertIn(str(fact), text)
        for blank in ("<name>", "<profile>", "<project folder>", "<tickets>", "<staging>", "<!--"):
            self.assertNotIn(blank, text)
        self.assertIn("design/<slug>", text)
        for exception in ("set-up tickets", "out of `develop`"):    # work for Release before there is any hosting
            self.assertIn(exception, text)

    def test_without_linear_tickets_are_files(self):
        self.set_up()
        self.assertNotIn("linear", tomllib.loads(self.profile.read_text()))
        self.assertIn("there is no Linear here", self.facts.read_text())

    def test_the_workspace_can_come_later(self):
        out = self.set_up("--linear-team", "APP")[1]
        self.assertIsNone(crewcontrol.load_profile(self.profile).linear.workspace)
        self.assertNotIn("--workspace", self.facts.read_text())
        self.assertLess(out.index("make a workspace only for this app"), out.index("Look up the id"))
        self.assertIn("only if a workspace made for THIS app is listed", out)
        self.assertLess(out.index("Look up the id"), out.index("Put the project on GitHub"))
        self.assertIn("aren't in", self.set_up(*LINEAR)[1])

    def test_another_apps_linear_workspace_is_refused(self):
        def second(*linear):
            return self.set_up(*linear, name="Tip jar", folder=self.home / "tips", repository="acme/tips")
        self.set_up(*LINEAR)
        before = self.everything()
        for linear, words in (((*LINEAR[:1], "TIP", *LINEAR[2:]), "already uses that Linear workspace"),
                              (LINEAR, "already uses that Linear workspace"),
                              (("--linear-team", "app"), "already uses the Linear team APP")):
            code, _, err = second(*linear)
            self.assertEqual((code, self.everything()), (2, before))
            self.assertIn(f"Bill splitter {words}", err)
        self.assertEqual(self.set_up(*LINEAR)[0], 0)        # its own profile doesn't count
        text = self.profile.read_text()
        self.profile.write_text(text.replace('workspace = "w-1"', "#"))
        self.assertIn("doesn't say in which workspace", second("--linear-team", "APP", "--linear-workspace", "w-2")[2])
        self.profile.write_text(text)
        (self.local / "broken.toml").write_text("[")
        code, out, _ = second("--linear-team", "APP", "--linear-workspace", "w-2")      # the same key elsewhere is fine
        self.assertEqual(code, 0)
        self.assertIn("broken.toml can't be read", out)
        self.assertEqual(second()[0], 0)

    def test_without_codex_every_bot_runs_on_claude(self):
        self.set_up("--no-codex")
        text = self.profile.read_text()
        self.assertIn('architect_critic = "claude claude-sonnet-5-6 high"   # independent critic', text)
        profile = crewcontrol.load_profile(self.profile)
        self.assertEqual({model.agent for model in profile.model_table().values()}, {"claude"})
        for level in crewcontrol.LEVELS:
            for role in crewcontrol.READERS:
                self.assertNotEqual(profile.model_for("judge", level).name, profile.model_for(role, level).name)
        self.assertNotEqual(profile.models["architect"], profile.models["architect_critic"])
        self.assertNotIn("still uses Codex", self.set_up("--no-codex")[1])
        # Every crew and role may start, with Codex unknown.
        now = datetime(2026, 12, 24, 15, 0, tzinfo=timezone.utc)
        profile = replace(profile, paused=False)
        snapshot = crewcontrol.parse_snapshot({
            "taken_at": now.isoformat(), "crew_state": "working", "plan_usage_percent": {"claude": 40, "codex": None},
            "plan_usage_read_at": {"claude": now.isoformat(), "codex": None},
            "builders_without_pr": 0, "open_prs": 0, "incident_open": None,
            "tickets": {"APP-2": {"review_rounds": 0, "ci_attempts": 0}}})
        for crew, roles in crewcontrol.CREW_ROLES.items():
            for role in roles:
                with self.subTest(role):
                    ticket = "APP-2" if role == crewcontrol.WORKER else None
                    asked = crewcontrol.StartRequest(crew, role, ticket=ticket)
                    decision = crewcontrol.evaluate(profile, snapshot, asked, now)
                    self.assertTrue(decision.eligible, decision.reasons)

    def test_no_codex_on_a_profile_that_was_there(self):
        self.set_up()
        self.assertIn("still uses Codex", self.set_up("--no-codex")[1])

    def test_running_it_again_changes_nothing(self):
        self.set_up(*LINEAR)
        self.profile.write_text(self.profile.read_text().replace("paused = true", "paused = false", 1))
        self.facts.write_text(self.facts.read_text() + "- Colour: green\n")
        (self.project / "app.py").write_text("the crew built this")
        before = self.everything()
        self.assertEqual(self.set_up(*LINEAR)[0], 0)
        self.assertEqual(self.everything(), before)
        code, out, _ = self.set_up("--linear-team", "NEW")
        self.assertEqual((code, self.everything()), (0, before))
        self.assertIn("aren't in", out)

    def test_a_folder_with_code_is_refused_and_untouched(self):
        self.project.mkdir()
        (self.project / "app.py").write_text("x")
        before = self.everything()
        code, _, err = self.set_up()
        self.assertEqual(code, 2)
        self.assertIn("takeover/GUIDE.md", err)
        self.assertEqual(self.everything(), before)

    def test_a_readme_a_license_and_a_gitignore_are_fine(self):
        self.project.mkdir()
        subprocess.run(["git", "init", "--quiet", str(self.project)], check=True)
        (self.project / "license.key").write_text("secret")
        self.assertEqual(self.set_up()[0], 2)
        (self.project / "license.key").unlink()
        for name in ("README.md", "LICENSE", ".DS_Store"):
            (self.project / name).write_text("mine")
        (self.project / ".gitignore").write_text("node_modules/")
        self.assertEqual(self.set_up()[0], 0)
        self.assertEqual((self.project / "README.md").read_text(), "mine")
        self.assertEqual((self.project / ".gitignore").read_text(), "node_modules/\n.crewcontrol/\n")

    def test_existing_block_list_settings_are_kept(self):
        settings = self.project / ".claude/settings.json"
        settings.parent.mkdir(parents=True)
        settings.write_text('{"model": "opus"}')
        self.set_up()
        self.assertEqual(json.loads(settings.read_text())["model"], "opus")

    def test_the_project_list(self):
        self.local.mkdir()
        listed = self.local / "projects.md"
        listed.write_text("# Projects\n\n| Project | What it is | Facts |\n|---|---|---|\n| Old | An app | /old |\n\n"
                          "Not set up yet: Old shop.\n")
        self.set_up("--about", "Splits bills | fairly")
        self.assertEqual(listed.read_text().splitlines()[4:],
                         ["| Old | An app | /old |", f"| Bill splitter | Splits bills \\| fairly | {self.facts} |",
                          "", "Not set up yet: Old shop."])
        listed.unlink()
        self.set_up()
        self.assertTrue(listed.read_text().endswith(f"|---|---|---|\n| Bill splitter | A new app | {self.facts} |\n"))

    def test_another_projects_name_or_folder_is_refused(self):
        self.set_up()
        before = self.everything()
        self.assertEqual(self.set_up(folder=self.home / "other", repository="acme/other")[0], 2)
        self.assertEqual(self.set_up(name="Something else")[0], 2)
        self.assertEqual(self.everything(), before)

    def test_bad_input_is_refused_and_writes_nothing(self):
        for options in ({"name": " "}, {"name": "🎉"}, {"name": "a\nb"}, {"repository": "bill"},
                        {"repository": "acme/bill splitter"}):
            with self.subTest(options):
                self.assertEqual(self.set_up(**options)[0], 2)
        for rest in (("--linear-workspace", "w-1"), ("--linear-team", " "), ("--production", "main", "--staging", "main"),
                     ("--staging", "feature/x")):
            with self.subTest(rest):
                self.assertEqual(self.set_up(*rest)[0], 2)
        self.assertEqual(self.everything(), {})

    def test_awkward_names_reach_the_profile_whole(self):
        name = 'Zoë\'s "café" \\ app'
        self.assertEqual(self.set_up(name=name)[0], 0)
        self.assertEqual(crewcontrol.load_profile(self.local / "zoe-s-cafe-app.toml").project, name)

    def test_the_steps_that_are_left(self):
        _, out, _ = self.set_up(*LINEAR)
        steps = [out.index(words) for words in (
            "Only the owner can do these", "orca linear team list", "The Product Owner does these",
            f"publish '{self.project}' --profile {self.profile}",
            f"orca repo add --path '{self.project}'", "leave out each one whose name is on it",
            "orca automations list --json", "orca automations create", "paused = false")]
        self.assertEqual(steps, sorted(steps))
        self.assertIn("refuses a folder that isn't a git repository yet", out)
        for by_hand in ("git push", "gh repo create", "gh api"):
            self.assertNotIn(by_hand, out)
        commands = [shlex.split(line) for line in out.splitlines() if "orca automations create" in line]
        found = {command[command.index("--name") + 1]: command for command in commands}
        self.assertEqual(set(found), {"bill-splitter-review-sweep", "bill-splitter-roll-call",
                                      "bill-splitter-roll-call-ideas"})
        for name, bot in (("roll-call", "ProjectManager"), ("roll-call-ideas", "ProductOwner")):
            command = found[f"bill-splitter-{name}"]
            self.assertEqual(command[command.index("--bot") + 1], bot)
            self.assertEqual(command[command.index("--trigger") + 1], "*/10 * * * *")
            precheck = shlex.split(command[command.index("--precheck") + 1])
            self.assertEqual(precheck[1:], [str(new_project.ROOT / "scripts/roll_call.py"), str(self.profile),
                                            str(self.project / ".crewcontrol/ledger.jsonl"), "--for", bot, "--stalled"])

    def test_without_linear_the_owner_has_nothing_to_do(self):
        out = self.set_up()[1]
        self.assertIn("Nothing, if they don't want Linear", out)
        self.assertNotIn("orca linear", out)

    def test_filling_in_does_not_depend_on_the_order_of_the_example(self):
        text = '# [linear]\n# team = "X"   # letters\n[limits]\nmax = 1\n'
        self.assertEqual(new_project.fill(text, "linear", "team", "APP"),
                         '[linear]\nteam = "APP"   # letters\n[limits]\nmax = 1\n')
        self.assertEqual(tomllib.loads(new_project.fill(text, "limits", "other", 2))["limits"], {"max": 1, "other": 2})
        self.assertEqual(tomllib.loads(new_project.fill("a = 1\n", "linear", "team", "APP"))["linear"], {"team": "APP"})


# Stands in for GitHub's command. Its repositories are bare ones in $FAKE_GITHUB.
GH = """#!/bin/sh
echo "$*" >> "$FAKE_GITHUB/calls"
case "$1 $2" in
"config get") echo https ;;
"repo view")
    if [ -f "$FAKE_GITHUB/down" ]; then echo "error connecting to api.github.com" >&2; exit 1; fi
    if [ ! -d "$FAKE_GITHUB/$3.git" ]; then
        echo "GraphQL: Could not resolve to a Repository with the name '$3'. (repository)" >&2; exit 1
    fi
    cat "$FAKE_GITHUB/$3.git/view" ;;
"repo create")
    git init --quiet --bare --initial-branch=main "$FAKE_GITHUB/$3.git"
    if [ -f "$FAKE_GITHUB/fills-new-ones" ]; then
        tree=$(git -C "$FAKE_GITHUB/$3.git" mktree < /dev/null)
        git -C "$FAKE_GITHUB/$3.git" update-ref refs/heads/other "$(git -C "$FAKE_GITHUB/$3.git" commit-tree "$tree" -m x)"
    fi
    if [ -f "$FAKE_GITHUB/makes-them-public" ]; then set -- "$1" "$2" "$3" --PUBLIC; fi
    echo "{\\"nameWithOwner\\": \\"$3\\", \\"visibility\\": \\"${4#--}\\"}" | sed 's/"private"/"PRIVATE"/' > "$FAKE_GITHUB/$3.git/view" ;;
*) echo "unexpected: $*" >&2; exit 9 ;;
esac
"""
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
[url "{github}/"]
	insteadOf = https://github.com/
"""
NAME = "acme/bill-splitter"


class PublishTest(unittest.TestCase):
    """Nothing here can reach GitHub: gh is a stand-in, and git's address for it is a local folder."""

    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()      # once, because macOS checks each new program before it runs
        cls.addClassCleanup(folder.cleanup)
        cls.programs = Path(folder.name)
        gh = cls.programs / "gh"
        gh.write_text(GH)
        gh.chmod(0o755)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        self.github = self.home / "github"
        self.online = self.github / f"{NAME}.git"
        self.project = self.home / "bill"
        self.profile = self.home / "local" / "bill-splitter.toml"
        self.github.mkdir()
        (self.home / "gitconfig").write_text(SETTINGS.replace("{github}", str(self.github)))
        self.enterContext(mock.patch.dict(os.environ, {
            "PATH": f"{self.programs}:{os.environ['PATH']}", "FAKE_GITHUB": str(self.github),
            "GIT_CONFIG_GLOBAL": str(self.home / "gitconfig"), "GIT_CONFIG_SYSTEM": os.devnull}))
        self.enterContext(mock.patch.object(new_project.install_bots, "main_copy", lambda: None))
        self.project.mkdir()
        (self.project / "README.md").write_text("Bills")
        self.run_it(str(self.project), "--name", "Bill splitter", "--repository", NAME,
                    "--local", str(self.profile.parent))

    def run_it(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = new_project.main(list(args))
        return code, out.getvalue()

    def publish(self):
        return self.run_it("publish", str(self.project), "--profile", str(self.profile))

    def git(self, *args, at=None):
        return subprocess.run(["git", *args], cwd=at or self.project, check=True,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True).stdout.strip()

    def create(self, visibility="PRIVATE", name=NAME):
        self.git("init", "--quiet", "--bare", "--initial-branch=main", str(self.online), at=self.home)
        (self.online / "view").write_text(json.dumps({"nameWithOwner": name, "visibility": visibility}))

    def branches(self):
        lines = self.git("for-each-ref", "--format=%(refname) %(objectname)", at=self.online).splitlines()
        return dict(line.split() for line in lines)

    def everything(self):
        return {path: path.read_bytes() for path in self.home.rglob("*")
                if path.is_file() and path != self.github / "calls"}

    def refused(self, words):
        """It says why, and neither the project nor GitHub changed."""
        before = self.everything()
        code, out = self.publish()
        self.assertEqual(code, 2, out)
        self.assertIn(words, out)
        self.assertEqual(self.everything(), before)

    def test_the_first_time(self):
        (self.project / "notes.txt").write_text("mine")
        code, out = self.publish()
        self.assertEqual(code, 0, out)
        self.assertIn("Committed .claude/settings.json, .gitignore, README.md\n", out)
        self.assertIn("notes.txt", out)
        self.assertIn(f"orca repo add --path {self.project}\n", out)
        self.assertIn(f"repo create {NAME} --private\n", (self.github / "calls").read_text())
        commit = self.git("rev-parse", "HEAD")
        self.assertEqual(self.branches(), {"refs/heads/main": commit, "refs/heads/develop": commit})
        self.assertEqual(self.git("ls-tree", "-r", "--name-only", "main", at=self.online).splitlines(),
                         [".claude/settings.json", ".gitignore", "README.md"])
        self.assertEqual(self.git("status", "--short", "--branch").splitlines(),
                         ["## develop...origin/develop", "?? notes.txt"])

    def test_the_linear_settings_have_to_be_right_first(self):
        text = self.profile.read_text()
        self.profile.write_text(f'{text}\n[linear]\nteam = "BILL"\n')
        self.refused("Bill splitter has no Linear workspace in its settings yet")
        self.profile.write_text(f'{text}\n[linear]\nteam = "BILL"\nworkspace = "w-1"\n')
        self.assertEqual(self.publish()[0], 0)

    def test_an_empty_private_repository_that_is_there_already(self):
        self.create()
        self.assertEqual(self.publish()[0], 0)
        self.assertEqual(set(self.branches()), {"refs/heads/main", "refs/heads/develop"})
        self.assertNotIn("repo create", (self.github / "calls").read_text())

    def test_a_clone_of_an_empty_repository(self):
        self.create()
        self.git("init", "--quiet", "--initial-branch=other")
        self.git("remote", "add", "origin", f"https://github.com/{NAME}.git")
        self.assertEqual(self.publish()[0], 0)
        self.assertEqual(set(self.branches()), {"refs/heads/main", "refs/heads/develop"})

    def test_a_readme_committed_before(self):
        self.git("init", "--quiet", "--initial-branch=main")
        self.git("add", "README.md")
        self.git("commit", "--quiet", "-m", "readme")
        self.git("switch", "--quiet", "-c", "develop")
        self.assertEqual(self.publish()[0], 0)
        self.assertEqual(self.branches()["refs/heads/develop"], self.git("rev-parse", "develop"))
        self.assertIn(".claude/settings.json", self.git("ls-tree", "-r", "--name-only", "develop"))

    def test_a_tag_on_this_computer_stays_here(self):
        self.git("init", "--quiet", "--initial-branch=main")
        self.git("config", "push.followTags", "true")
        self.git("add", "README.md")
        self.git("commit", "--quiet", "-m", "readme")
        self.git("tag", "-a", "private", "-m", "mine")
        self.assertEqual(self.publish()[0], 0)
        self.assertEqual(set(self.branches()), {"refs/heads/main", "refs/heads/develop"})

    def test_a_repository_with_any_branch_is_refused(self):
        self.create()
        tree = self.git("mktree", at=self.online)
        commit = self.git("commit-tree", tree, "-m", "theirs", at=self.online)
        for ref in ("refs/heads/main", "refs/heads/other", "refs/tags/v1"):
            with self.subTest(ref):
                self.git("update-ref", ref, commit, at=self.online)
                self.refused("already has something in it")
                self.git("update-ref", "-d", ref, at=self.online)

    def test_a_repository_that_is_not_private_is_refused(self):
        for visibility in ("PUBLIC", "INTERNAL"):
            with self.subTest(visibility):
                if not self.online.exists():
                    self.create()
                (self.online / "view").write_text(json.dumps({"nameWithOwner": NAME, "visibility": visibility}))
                self.refused("isn't private")

    def test_a_different_repository_is_refused(self):
        self.create(name="acme/renamed")
        self.refused("is called acme/renamed")
        self.git("init", "--quiet", "--initial-branch=main")
        for address in ("https://github.com/acme/other.git", f"https://gitlab.com/{NAME}.git"):
            with self.subTest(address):
                self.git("config", "remote.origin.url", address)
                self.refused("different repository")
        self.git("config", "remote.origin.url", f"git@github.com:{NAME}.git")
        self.git("config", "remote.origin.pushurl", "https://github.com/acme/other.git")
        self.refused("different repository")

    def test_a_new_repository_is_checked_before_anything_is_put_in_it(self):
        for surprise, branches in (("makes-them-public", set()), ("fills-new-ones", {"refs/heads/other"})):
            with self.subTest(surprise):
                self.tearDownAndUp()
                (self.github / surprise).touch()
                code, out = self.publish()
                self.assertEqual((code, set(self.branches())), (1, branches), out)

    def settings(self, **more):
        path = self.project / ".claude" / "settings.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), **more}))
        return path

    def test_settings_with_more_than_the_block_list_are_refused(self):
        self.settings(env={"API_KEY": "secret"})
        self.refused("env")
        self.settings(env={}, permissions={"deny": [], "allow": ["Bash(curl -H secret)"]})
        self.refused("permissions.allow")

    def test_settings_that_once_held_a_key_are_refused(self):
        self.git("init", "--quiet", "--initial-branch=main")
        clean = (self.project / ".claude/settings.json").read_text()
        path = self.settings(env={"API_KEY": "secret"})
        self.git("add", "--force", str(path))
        self.git("commit", "--quiet", "-m", "oops")
        path.write_text(clean)
        self.git("commit", "--quiet", "-am", "removed")
        self.refused("env")

    def test_without_the_block_list_nothing_is_committed(self):
        for name in (".claude/settings.json", ".gitignore", "README.md"):
            (self.project / name).unlink()
        self.git("init", "--quiet", "--initial-branch=main")
        (self.project / ".env").write_text("KEY=secret")
        self.git("add", "--force", ".env")
        self.refused("no block list")

    def test_only_set_up_files_are_committed_whatever_was_staged(self):
        self.git("init", "--quiet", "--initial-branch=main")
        for name in (".env", "license.key", "README.pem"):
            (self.project / name).write_text("secret")
        self.git("add", "--force", ".env", "license.key", "README.pem")
        code, out = self.publish()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.git("ls-tree", "-r", "--name-only", "main", at=self.online).splitlines(),
                         [".claude/settings.json", ".gitignore", "README.md"])
        for name in (".env", "license.key", "README.pem"):
            self.assertIn(name, out)

    def test_a_file_added_by_a_git_hook_never_goes_online(self):
        self.git("init", "--quiet", "--initial-branch=main")
        hooks = self.home / "hooks"
        hooks.mkdir()
        (hooks / "pre-commit").write_text("#!/bin/sh\necho KEY=secret > .env\ngit add --force .env\n")
        (hooks / "pre-commit").chmod(0o755)
        self.git("config", "core.hooksPath", str(hooks))
        code, out = self.publish()
        self.assertEqual(code, 2, out)
        self.assertIn(".env", out)
        self.assertFalse(self.online.exists())
        self.assertEqual(self.git("for-each-ref"), "")     # the commit was taken back

    def test_when_github_cannot_be_asked_nothing_happens(self):
        (self.github / "down").touch()
        self.refused("Can't check")

    def test_code_in_the_history_is_refused(self):
        self.git("init", "--quiet", "--initial-branch=main")
        (self.project / "app.py").write_text("x")
        self.git("add", "--all")
        self.git("commit", "--quiet", "-m", "app")
        self.git("rm", "--quiet", "app.py")
        self.git("commit", "--quiet", "-m", "gone again")
        self.refused("already has code in its history (app.py)")

    def test_work_on_another_branch_is_refused(self):
        self.git("init", "--quiet", "--initial-branch=trunk")
        self.git("add", "README.md")
        self.git("commit", "--quiet", "-m", "readme")
        self.refused("already has work on another branch")

    def test_a_project_the_crew_did_not_set_up_is_refused(self):
        (self.project / ".crewcontrol" / "project.md").unlink()
        self.refused("wasn't set up with")

    def failing_push(self, branch):
        """GitHub refuses this branch until the hook is removed."""
        hooks = self.home / "hooks"
        hooks.mkdir()
        (hooks / "update").write_text(f'#!/bin/sh\n[ "$1" != "refs/heads/{branch}" ]\n')
        (hooks / "update").chmod(0o755)
        self.git("config", "core.hooksPath", str(hooks), at=self.online)
        return hooks / "update"

    def test_it_finishes_after_being_cut_off_halfway(self):
        for branch, online in (("main", set()), ("develop", {"refs/heads/main"})):
            with self.subTest(branch):
                self.tearDownAndUp()
                self.create()
                hook = self.failing_push(branch)
                code, out = self.publish()
                self.assertEqual((code, set(self.branches())), (1, online), out)
                self.assertIn("Run this again", out)
                hook.unlink()
                self.assertEqual(self.publish()[0], 0)
                commit = self.git("rev-parse", "HEAD")
                self.assertEqual(self.branches(), {"refs/heads/main": commit, "refs/heads/develop": commit})

    def tearDownAndUp(self):
        self.doCleanups()
        self.setUp()

    def test_halfway_and_then_someone_else_changed_it(self):
        self.create()
        hook = self.failing_push("develop")
        self.publish()
        hook.unlink()
        ours = self.branches()["refs/heads/main"]
        theirs = self.git("commit-tree", f"{ours}^{{tree}}", "-p", ours, "-m", "theirs", at=self.online)
        self.git("update-ref", "refs/heads/main", theirs, at=self.online)
        self.refused("already has something in it")
        self.git("update-ref", "refs/heads/main", ours, at=self.online)
        self.git("update-ref", "refs/heads/extra", ours, at=self.online)
        self.refused("already has something in it")
        self.git("update-ref", "-d", "refs/heads/extra", at=self.online)
        (self.project / "README.md").write_text("changed")
        self.git("commit", "--quiet", "-a", "-m", "later")
        self.refused("has changed since")

    def test_a_branch_that_only_looks_like_ours_is_refused(self):
        """The same commit online, but not written down as ours."""
        self.create()
        self.failing_push("develop")
        self.publish()
        (self.project / ".crewcontrol" / "published.json").unlink()
        self.refused("already has something in it")

    def test_running_it_again_when_done(self):
        self.publish()
        before = self.branches()
        self.assertEqual(self.publish()[0], 0)
        self.assertEqual(self.branches(), before)
        (self.project / "app.py").write_text("x")
        self.git("add", "app.py")
        self.git("commit", "--quiet", "-m", "work")
        self.refused("already has work on another branch")
        self.assertEqual(self.branches(), before)


if __name__ == "__main__":
    unittest.main()
