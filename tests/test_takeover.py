import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "takeover"), str(ROOT / "scripts")]
import fresh_code  # noqa: E402
import projects  # noqa: E402
import roll_call  # noqa: E402
import save_docs  # noqa: E402
import snapshot  # noqa: E402
import take_over  # noqa: E402
from take_over import SetupError, crewcontrol, install_bots, new_project  # noqa: E402

API = take_over.api
NAME = "acme/recipe-box"
LINEAR = ("--linear-team", "APP", "--linear-workspace", "w-1")
# Stands in for GitHub's command. What it's asked mostly goes through Case.api, which is a lot quicker.
GH = """#!/bin/sh
case "$*" in
"config get git_protocol") echo https ;;
"api good") echo '{"host": "'$GH_HOST'"}' ;;
"api bad") echo '{"message": "Not Found"}'; echo "gh: Not Found (HTTP 404)" >&2; exit 1 ;;
*) echo "unexpected: $*" >&2; exit 9 ;;
esac
"""
GIT = """[user]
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
	fsync = none
[url "{github}/"]
	insteadOf = https://github.com/
"""
ABOUT = {"full_name": NAME, "archived": False, "fork": False, "mirror_url": None, "permissions": {"admin": True},
         "visibility": "private", "allow_merge_commit": True, "delete_branch_on_merge": False, "default_branch": "main",
         "size": 2048}
FACTS = {"kind": "website", "live": True, "live_url": "https://recipes.example", "host": "a push to main deploys it",
         "commands": {"install": "npm ci", "check": "npm test", "run": None},
         "checks": {"where": "local", "names": [], "today": "passing"},
         "exclusive": ["port 5432"], "designs": ["docs/design"], "first_feature": "export-to-pdf"}


class Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()      # once, because macOS checks each new program before it runs
        cls.addClassCleanup(folder.cleanup)
        cls.programs = Path(folder.name)
        gh = cls.programs / "gh"
        gh.write_text(GH)
        gh.chmod(0o755)
        cls.made = None

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        self.github, self.local = self.home / "github", self.home / "local"
        self.online, self.work = self.github / f"{NAME}.git", self.home / "developer"
        self.app, self.profile = self.home / "apps" / "recipe box", self.local / "recipe-box.toml"
        self.takeover = self.app / ".crewcontrol" / "takeover"
        (self.github / "api").mkdir(parents=True)
        (self.home / "gitconfig").write_text(GIT.replace("{github}", str(self.github)))
        self.enterContext(mock.patch.dict(os.environ, {
            "PATH": f"{self.programs}:{os.environ['PATH']}",
            "GIT_CONFIG_GLOBAL": str(self.home / "gitconfig"), "GIT_CONFIG_SYSTEM": os.devnull}))
        self.enterContext(mock.patch.object(take_over, "api", self.api))
        self.enterContext(mock.patch.object(install_bots, "main_copy", lambda: None))
        self.enterContext(mock.patch.object(install_bots, "PERSONAL_BLOCKS", self.home / "none.json"))
        self.answer(f"repos/{NAME}", ABOUT)
        self.pull_requests()
        self.answer(f"repos/{NAME}/languages", {"TypeScript": 900, "CSS": 100})
        for branch in ("main", "develop", "feature/x"):
            self.answer(f"repos/{NAME}/rules/branches/{branch}", [])
        self.classic()
        if self.made:       # the same app for every test, made once
            for folder in (self.online, self.work):
                shutil.copytree(self.made / folder.name, folder, symlinks=True)
            return
        self.git("init", "--quiet", "--bare", "--initial-branch=main", str(self.online), at=self.home)
        self.git("clone", "--quiet", f"https://github.com/{NAME}.git", str(self.work), at=self.home)
        self.commit({"app.py": "print('soup')\n", "README.md": "Recipes\n"})
        for folder in (self.online, self.work):
            shutil.copytree(folder, self.programs / "made" / folder.name, symlinks=True)
        type(self).made = self.programs / "made"

    def keep(self):
        """Remember how everything is now, for again()."""
        self.kept = tempfile.TemporaryDirectory()
        self.addCleanup(self.kept.cleanup)
        shutil.copytree(self.home, self.kept.name, symlinks=True, dirs_exist_ok=True)

    def again(self):
        """Back to how it was, in the same place."""
        for path in self.home.iterdir():
            shutil.rmtree(path) if path.is_dir() else path.unlink()
        shutil.copytree(self.kept.name, self.home, symlinks=True, dirs_exist_ok=True)

    def api(self, path, *_rest):
        """GitHub's answers are files in github/api."""
        file = self.github / "api" / re.sub(r"[/?&=%]", "_", path)
        fails = file.with_name(f"{file.name}.fails")
        if fails.exists() or not file.exists():
            raise take_over.GitHubError(fails.read_text() if fails.exists() else "gh: Not Found (HTTP 404)")
        return json.loads(file.read_text())

    def answer(self, path, data):
        (self.github / "api" / re.sub(r"[/?&=%]", "_", path)).write_text(json.dumps(data))

    def fails(self, path, words):
        (self.github / "api" / (re.sub(r"[/?&=%]", "_", path) + ".fails")).write_text(words)

    def pull_requests(self, opened=(), last=41):
        self.answer(f"repos/{NAME}/pulls?state=open&per_page=100", [{"number": n} for n in opened])
        self.answer(f"repos/{NAME}/pulls?state=all&sort=created&direction=desc&per_page=1", [{"number": last}])

    def classic(self, *rules, queue=None):
        plain = {"pattern": "main", "requiresApprovingReviews": False, "requiredApprovingReviewCount": None,
                 "requiresCodeOwnerReviews": False, "requiresCommitSignatures": False, "requiresLinearHistory": False,
                 "lockBranch": False}
        self.answer("graphql", {"data": {"repository": {"mergeQueue": queue, "branchProtectionRules": {
            "nodes": [plain | rule for rule in rules]}}}})

    def git(self, *args, at=None):
        return subprocess.run(["git", *args], cwd=at or self.work, check=True, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True).stdout.strip()

    def commit(self, files, branch="main", message="work"):
        """The developer's own work, pushed to a branch."""
        for name, text in files.items():
            path = self.work / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text) if isinstance(text, bytes) else path.write_text(text)
        self.git("add", "--force", "--all")
        self.git("commit", "--quiet", "--allow-empty", "-m", message)
        self.git("push", "--quiet", "--force", "origin", f"HEAD:refs/heads/{branch}")
        return self.git("rev-parse", "HEAD")

    def branches(self):
        lines = self.git("for-each-ref", "--format=%(refname:lstrip=2) %(objectname)", at=self.online).splitlines()
        return dict(line.split() for line in lines)

    def show(self, commit, path):
        return subprocess.run(["git", "show", f"{commit}:{path}"], cwd=self.online, check=True,
                              capture_output=True).stdout

    def everything(self):
        return {path: path.read_bytes() for path in self.home.rglob("*") if path.is_file()}

    def run_it(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = take_over.main([*map(str, args), "--local", str(self.local)])
        return code, out.getvalue()

    def look(self, *rest):
        code, out = self.run_it("look", NAME, "--json", *rest)
        return code, json.loads(out)

    def start(self, *rest, folder=None, name="Recipe box"):
        return self.run_it("start", folder or self.app, "--repository", NAME, "--name", name, "--about", "Keeps recipes",
                           *rest)

    def refused(self, words, run, code=2):
        """It says why, and nothing changed anywhere."""
        before = self.everything()
        got, out = run()
        self.assertEqual(got, code, out)
        self.assertIn(words, out)
        self.assertEqual(self.everything(), before)
        return out

    def survey(self, facts=None):
        (self.takeover / "facts.json").write_text(json.dumps(FACTS | (facts or {})))
        for name in ("app.md", "rules.md", "report.md"):
            (self.takeover / name).write_text("text")

    def ready(self, *rest, facts=None):
        code, out = self.start(*rest)
        self.assertEqual(code, 0, out)
        self.survey(facts)
        code, out = self.run_it("confirm", self.app, *(["--without-tasks"] if rest else []))
        self.assertEqual(code, 0, out)

    def finish(self):
        """What `finish --yes` says."""
        return self.run_it("finish", self.app, "--yes")

    def state(self):
        return json.loads((self.takeover / "state.json").read_text())


class LookTest(Case):
    def setUp(self):
        super().setUp()
        self.tried = set()

    def test_a_healthy_app(self):
        before = self.everything()
        code, out = self.run_it("look", NAME)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.everything(), before)
        self.assertEqual(out.count("all other work on the app has stopped"), 1)
        for words in ("Fine\n- No open pull requests", "main is what real users get", "about 2 MB",
                      "TypeScript 90%, CSS 10%", "no GitHub workflows", "2 files and 1 commits",
                      "Branch rules can be used. There are none yet", "Next, You: Say whether", f"--repository {NAME}"):
            self.assertIn(words, out)
        self.assertNotIn("Sort out first", out)
        self.assertNotIn("Decide\n", out)
        self.assertEqual(self.look()[1]["production_sha"], self.branches()["main"])

    def blocked(self, name, *rest, words=""):
        code, found = self.look(*rest)
        self.assertEqual((code, list(found["sort_out_first"])), (1, [name]), found)
        self.assertIn(words, found["sort_out_first"][name])
        if name not in self.tried:      # start asks the same thing, so once for each reason will do
            self.tried.add(name)
            self.refused("Sort this out first", lambda: self.start("--accept", "push-workflows", *rest))
        return found

    def test_what_github_says_can_be_in_the_way(self):
        for name, change in (("archived", {"archived": True}), ("fork", {"fork": True}),
                             ("mirror", {"mirror_url": "https://example.com/x.git"}),
                             ("admin", {"permissions": {"admin": False}}), ("merge-commits", {"allow_merge_commit": False}),
                             ("merge-commits", {"allow_merge_commit": None}), ("renamed", {"full_name": "acme/soup"})):
            with self.subTest(name):
                self.answer(f"repos/{NAME}", ABOUT | change)
                self.blocked(name)
        (self.github / "api" / "repos_acme_recipe-box").unlink()
        self.blocked("access")

    def test_when_github_cannot_be_asked_nothing_is_assumed(self):
        self.fails(f"repos/{NAME}", "error connecting to api.github.com")
        self.refused("Can't look at acme/recipe-box on GitHub: error connecting", lambda: self.run_it("look", NAME))
        self.refused("Can't look at", self.start)

    def test_asking_github(self):
        with mock.patch.dict(os.environ, {"GH_HOST": "elsewhere"}):
            self.assertEqual(API("good"), {"host": ""})
        with self.assertRaisesRegex(take_over.GitHubError, r"^Not Found \(HTTP 404\)$") as caught:
            API("bad")
        self.assertEqual(caught.exception.status, 404)

    def test_open_pull_requests(self):
        self.pull_requests(opened=[40, 41])
        self.blocked("pull-requests", words="#40, #41")

    def test_branches_in_the_way(self):
        for name in ("feature", "Hotfix", "design", "tweak", "develop/old"):
            with self.subTest(name):
                self.git("push", "--quiet", "origin", f"HEAD:refs/heads/{name}")
                self.blocked(f"branch-{name}", words=name)
                self.git("push", "--quiet", "origin", f":refs/heads/{name}")

    def test_production(self):
        self.blocked("production", "--production", "live", words="no branch live")
        self.git("push", "--quiet", "origin", "HEAD:refs/heads/develop")
        self.blocked("production", "--production", "develop", words="Production is develop")
        self.answer(f"repos/{NAME}", ABOUT | {"default_branch": "develop"})
        self.assertIn("--production", self.blocked("production")["sort_out_first"]["production"])
        code, found = self.look("--production", "main")
        self.assertEqual(code, 0, found)
        self.assertIn("default branch is another one, develop", str(found["fine"]))
        self.answer(f"repos/{NAME}", ABOUT)
        self.git("update-ref", "-d", "refs/heads/main", at=self.online)
        self.git("update-ref", "-d", "refs/heads/develop", at=self.online)
        self.blocked("production", words="no code in it yet")

    def test_a_develop_is_compared_by_what_is_in_it(self):
        main = self.branches()["main"]
        self.git("push", "--quiet", "origin", "HEAD:refs/heads/develop")
        self.assertIn("nothing that main doesn't have", str(self.look()[1]["fine"]))        # equal
        self.commit({"soup.py": "x"}, branch="develop", message="soup on develop")
        self.blocked("develop", words="give the branch another name")                       # ahead
        self.git("reset", "--quiet", "--hard", main)
        self.commit({"soup.py": "x", "more.py": "y"}, message="soup (#3), squashed, and more")
        self.assertEqual(self.look()[0], 0)                                                 # squashed into main
        self.git("push", "--quiet", "--force", "origin", f"{main}:refs/heads/develop")
        self.assertEqual(self.look()[0], 0)                                                 # behind

    def test_things_in_the_code(self):
        head = self.git("rev-parse", "HEAD")
        for name, files in (("crew-folder", {".crewcontrol/ledger.jsonl": ""}), ("settings", {".claude/settings.json": "{ // no\n}"}),
                            ("lfs", {".gitattributes": "*.psd filter=lfs -text\n"})):
            with self.subTest(name), mock.patch.object(take_over.shutil, "which", lambda _name: None):
                self.commit(files)
                self.blocked(name)
                self.git("reset", "--quiet", "--hard", head)
        for name, path in (("crew-folder", ".crewcontrol"), ("crew-folder", ".CrewControl/x"), ("settings", ".claude"),
                           ("settings", ".claude/settings.json"), ("settings", ".Claude/x"), ("settings", ".gitignore")):
            with self.subTest(path):        # a link that leads out of the app, or another spelling
                blob = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=self.work, input=str(self.home),
                                      capture_output=True, text=True, check=True).stdout.strip()
                self.git("update-index", "--add", "--cacheinfo", f"120000,{blob},{path}")
                self.git("commit", "--quiet", "-m", "link")
                self.git("push", "--quiet", "--force", "origin", "HEAD:main")
                self.blocked(name)
                self.git("reset", "--quiet", "--hard", head)
        self.git("update-index", "--add", "--cacheinfo", f"160000,{head},library")
        self.git("commit", "--quiet", "-m", "submodule")
        self.git("push", "--quiet", "--force", "origin", "HEAD:main")
        self.blocked("submodules")

    def test_another_app_of_the_crew(self):
        self.local.mkdir()
        other = self.local / "soup.toml"
        text = (ROOT / "examples" / "profile.toml").read_text()
        other.write_text(text.replace("acme/example-app", NAME.upper()))
        self.blocked("used", words="already works on this repository, as Example app")
        other.write_text(text + '\n[linear]\nteam = "SOUP"\nworkspace = "w-1"\n')
        self.blocked("linear", *LINEAR, words="already uses that Linear workspace")
        self.assertEqual(self.look()[0], 0)
        other.write_text("[")
        self.assertIn("soup.toml can't be read", str(self.look(*LINEAR)[1]["good_to_know"]))

    def decided(self, name, words=""):
        """It has to be accepted by name, and then it can start."""
        code, found = self.look()
        self.assertEqual((code, list(found["decide"])), (0, [name]), found)
        self.assertIn(words, found["decide"][name])
        self.assertIn(f"--accept {name}", found["next"]["command"])
        if name not in self.tried:
            self.tried.add(name)
            self.assertIn(f"--accept {name}", self.refused("has to decide", self.start))
        return found

    def test_settings_the_developer_decides_about(self):
        self.answer(f"repos/{NAME}", ABOUT | {"visibility": "public"})
        self.decided("public", "can be read by others")
        for value in (True, None):
            self.answer(f"repos/{NAME}", ABOUT | {"delete_branch_on_merge": value})
            self.decided("delete-branches", "would delete develop")
        code, out = self.start("--accept", "delete-branches")
        self.assertEqual((code, self.state()["accepted"]), (0, ["delete-branches"]), out)

    def test_branch_rules_the_crew_cannot_satisfy(self):
        approval = {"type": "pull_request", "parameters": {"required_approving_review_count": 1}}
        for branch, rule, words in (("main", approval, "an approval on main"),
                                    ("main", {"type": "required_signatures"}, "signed commits on main"),
                                    ("feature/x", {"type": "merge_queue"}, "a merge queue on feature branches"),
                                    ("main", {"type": "required_linear_history"}, "no merge commits on main"),
                                    ("develop", {"type": "creation"}, "no direct push to develop")):
            with self.subTest(words):
                self.answer(f"repos/{NAME}/rules/branches/{branch}", [rule])
                self.decided("required-approvals", words)
                self.answer(f"repos/{NAME}/rules/branches/{branch}", [])
        self.answer(f"repos/{NAME}/rules/branches/main", [{"type": "deletion"}, {"type": "pull_request", "parameters": {
            "required_approving_review_count": 0}}])
        self.assertEqual(self.look()[1]["decide"], {})
        needs = {"requiresApprovingReviews": True, "requiredApprovingReviewCount": 1}
        self.classic(needs)
        self.decided("required-approvals", "an approval on main")
        self.classic(needs | {"pattern": "gh-pages"}, {"requiresApprovingReviews": True, "requiredApprovingReviewCount": 0})
        self.assertEqual(self.look()[1]["decide"], {})
        self.classic(queue={"id": "x"})
        self.decided("required-approvals", "a merge queue on main")

    def test_branch_rules_that_cannot_be_read(self):
        path = f"repos/{NAME}/rules/branches/main"
        self.fails(path, "gh: Upgrade to GitHub Pro or make this repository public to enable this feature. (HTTP 403)")
        found = self.look()[1]
        self.assertEqual(found["decide"], {})
        self.assertIn("aren't part of this GitHub plan", str(found["good_to_know"]))
        self.fails(path, "gh: Server Error (HTTP 500)")
        self.decided("required-approvals", "couldn't be read (Server Error (HTTP 500))")

    def test_workflows_that_a_new_branch_could_start(self):
        safe = ("on: pull_request", "on: [pull_request, workflow_dispatch]", "on:\n  push:\n    branches: [main]",
                "on:\n  push:\n    branches:\n      - main\n      - 'release/**'\n  pull_request:", "on:\n  push:\n    tags: ['v*']",
                "'on':\n  schedule:\n  - cron: '0 3 * * *'\n  workflow_dispatch: {}",
                "on: # why\n  push:\n    branches-ignore: ['**']", "on:\n  push:\n    branches:\n    - main # live\n")
        unsafe = ("on: push", "on: [push, pull_request]", "on:\n  - push", "on:\n  push:", "on: create", "on:\n  create:",
                  "on:\n  push:\n    branches: ['**']", "on:\n  push:\n    branches: [main, develop]",
                  "on:\n  push:\n    branches: ['design/*']", "on:\n  push:\n    branches-ignore: [develop]",
                  "on:\n  push:\n    paths: [src]", "on: {push: {branches: [main]}}", "on:\n  push:\n    branches: *live",
                  "on:\n  push:\n    branches: ['[a-z]+']", "on:\n  push:\n    branches:\n", "jobs: {}", "on:\n\tpush:",
                  "on:\n  push:\n    branches: [main]\n    branches: [x]", "on: *events", "on:\n  <<: *all")
        for expected, texts in ((False, safe), (True, unsafe)):
            for text in texts:
                with self.subTest(text):
                    self.assertEqual(take_over.runs_on_new_branch(f"name: x\n{text}\njobs:\n  go: push\n"
                                                                  if text != "jobs: {}" else text), expected)
        self.commit({".github/workflows/deploy.yml": "on: push\n", ".github/workflows/test.yml":
                     "on:\n  pull_request:\n    branches: [main]\n", ".github/workflows/lint.yaml": "on: pull_request"})
        notes = str(self.decided("push-workflows", "deploy.yml. Read them")["good_to_know"])
        self.assertIn("On pull requests: lint.yaml. Only for some branches, so not for all of the crew's pull requests: "
                      "test.yml", notes)

    def test_files_worth_knowing_are_named_and_never_opened(self):
        self.commit({".env": "KEY=hush-hush", "api/.env.production": "KEY=hush-hush", ".env.example": "KEY=",
                     "AGENTS.md": "obey", ".cursor/rules/a.md": "", ".claude/skills/b.md": "", "docs/CLAUDE.md": ""})
        out = self.run_it("look", NAME)[1]
        self.assertIn(".env, api/.env.production. They weren't opened", out)
        self.assertIn("Files for coding agents: .claude, .cursor, AGENTS.md, docs/CLAUDE.md", out)
        self.assertNotIn("hush", out)
        self.assertNotIn(".env.example", out)

    def test_hooks_that_agents_run_by_themselves(self):
        hooks = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "git push origin main # hush"}]}], "Pre": []}}
        self.commit({".claude/settings.json": json.dumps(hooks), ".cursor/hooks.json": "{", ".husky/pre-push": "x",
                     ".claude/settings.team.json": json.dumps({"hooks": {}}), "lefthook.yml": "x"})
        found = self.decided("agent-hooks", ".claude/settings.json (Stop); .cursor/hooks.json (it could not be read). Read")
        self.assertNotIn("hush", str(found))
        self.assertNotIn("team", str(found["decide"]))
        self.assertIn("It sets up git hooks, which run at each commit or push: .husky, lefthook.yml", str(found["good_to_know"]))
        self.commit({".claude/settings.json": "{}", ".cursor/hooks.json": '{"version": 1, "hooks": {"stop": []}}'})
        self.assertEqual(self.look()[1]["decide"], {})

    def test_names_cannot_steer_the_terminal(self):
        self.commit({".github/workflows/a\x1b[2J\nNext, You.yml": "on: push", ".env.\x9b31m": "", "\u202e/AGENTS.md": ""})
        self.git("push", "--quiet", "origin", "HEAD:refs/heads/develop/\u202eold")
        for rest in ((), ("--json",)):
            code, out = self.run_it("look", NAME, *rest)
            self.assertEqual(code, 1)
            self.assertTrue(all(c.isprintable() or c == "\n" for c in out), ascii(out))
            self.assertNotIn("\nNext, You.yml", out)
            for words in ("\\u001b[2J", "\\u009b31m", "\\u202e"):
                self.assertIn(words, out)
        json.loads(out)
        self.assertIn("\\u202e", self.refused("Sort this out", self.start))

    def test_bad_input(self):
        self.refused("looks like owner/name", lambda: self.run_it("look", "recipes"))
        self.refused("go together", lambda: self.run_it("look", NAME, "--linear-team", "APP"))


class StartTest(Case):
    def test_a_fresh_clone(self):
        online = self.branches()
        code, out = self.start(*LINEAR)
        self.assertEqual(code, 0, out)
        self.assertIn("Next, Agent: Survey the app", out)
        state = self.state()
        self.assertTrue(state.pop("started_at").endswith("Z"))
        self.assertEqual(state, {
            "version": 1, "name": "Recipe box", "slug": "recipe-box", "about": "Keeps recipes", "repository": NAME,
            "production": "main", "staging": "develop", "production_sha": online["main"], "last_pr": 41,
            "linear": {"team": "APP", "workspace": "w-1"}, "accepted": [], "no_codex": False, "confirmed": None,
            "finished": None})
        self.assertEqual(self.git("status", "--porcelain", "--ignored", at=self.app), "!! .crewcontrol/")
        self.assertTrue((self.takeover / "backlog" / "judged").is_dir())
        self.assertEqual([path.name for path in self.local.iterdir()], ["takeovers.json"])
        self.assertEqual(self.branches(), online)
        code, out = self.run_it("status")
        self.assertIn(f"Recipe box ({NAME}): under way\n     {self.app}", out)

    def test_refusals_write_nothing(self):
        with mock.patch.object(install_bots, "main_copy", lambda: Path("/main/crewcontrol")):
            self.refused("Run this in /main/crewcontrol", self.start)
        self.refused("needs at least one letter", lambda: self.start(name="🎉"))
        self.refused("no Linear workspace", lambda: self.start("--linear-team", "APP", "--linear-workspace", "0000-00"))
        self.app.mkdir(parents=True)
        (self.app / "notes.txt").write_text("mine")
        self.refused("already has something in it", self.start)
        (self.app / "notes.txt").unlink()
        partial = self.app.with_name("recipe box.partial")
        partial.mkdir()
        (partial / "notes.txt").write_text("mine")
        self.refused("this script didn't make it", self.start)
        shutil.rmtree(partial)
        self.local.mkdir()
        self.profile.write_text((ROOT / "examples" / "profile.toml").read_text())
        self.refused("belongs to another project", self.start)

    def test_the_same_repository_or_name_twice(self):
        self.start()
        self.refused("being taken over already", lambda: self.start(folder=self.home / "b", name="Soup"))
        self.refused("being taken over with that name", lambda: self.start(folder=self.home / "b"))
        self.refused("something else for: about", lambda: self.run_it(
            "start", self.app, "--repository", NAME, "--name", "Recipe box", "--about", "Other"))
        self.assertEqual(self.start()[0], 0)

    def cut_off(self, target, name, run, times=1):
        """Stop at the nth call of a function, as a power cut would. Returns how often it was called."""
        real, calls = getattr(target, name), []

        def stop(*args, **options):
            calls.append(args)
            if len(calls) == times:
                raise KeyboardInterrupt
            return real(*args, **options)
        with mock.patch.object(target, name, stop), contextlib.suppress(KeyboardInterrupt):
            run()
        return len(calls)

    def test_cut_off_at_every_step(self):
        self.keep()
        for target, name, times in ((take_over, "add_takeover", 1), (take_over, "slowly", 2), (take_over, "ignore", 1),
                                    (snapshot, "save", 1), (snapshot, "save", 2), (Path, "rename", 1)):
            with self.subTest(name, times=times):
                self.again()
                self.assertEqual(self.cut_off(target, name, self.start, times), times)
                self.assertFalse(self.app.exists())
                if (self.local / "takeovers.json").exists():
                    self.assertIn("Run look again", self.run_it("status")[1])
                code, out = self.start()
                self.assertEqual(code, 0, out)
                self.assertEqual([path.name for path in self.app.parent.iterdir()], ["recipe box"])
                self.assertEqual(self.state()["production_sha"], self.branches()["main"])

    def test_a_clone_that_fails_can_be_tried_again(self):
        real = take_over.slowly

        def broken(repo, *args):
            if args[0] == "clone":
                raise SetupError("the network went away")
            real(repo, *args)
        with mock.patch.object(take_over, "slowly", broken):
            code, out = self.start()
        self.assertEqual(code, 1)
        self.assertIn("the network went away. Run this again to finish", out)
        self.assertEqual(self.start()[0], 0)


class ReportTest(Case):
    def test_the_facts_are_checked_strictly(self):
        self.assertEqual(take_over.facts_problems(FACTS), [])
        for change, words in (({"kind": "site"}, "kind is one of"), ({"live": "yes"}, "live is true or false"),
                              ({"live_url": None}, "live_url is needed"), ({"host": None}, "host says how"),
                              ({"live_url": "recipes"}, "live_url is a web address"), ({"extra": 1}, "needs exactly these"),
                              ({"commands": {"check": "x"}}, "commands needs exactly"),
                              ({"commands": {"install": None, "check": None, "run": None}}, "commands.check is needed"),
                              ({"checks": {"where": "github", "names": [], "today": "passing"}}, "checks.names needs"),
                              ({"checks": {"where": "ci", "names": [], "today": "passing"}}, "checks.where is"),
                              ({"exclusive": "port"}, "exclusive is a list"), ({"designs": ["../x"]}, "inside the app"),
                              ({"first_feature": "Export it"}, "first_feature is a slug"), ({"host": "a\nb"}, "one line"),
                              ({"host": "with sk-" + "a1" * 12}, "looks like a key")):
            with self.subTest(words):
                self.assertIn(words, " ".join(take_over.facts_problems(FACTS | change)))
        self.assertIn("needs exactly", take_over.facts_problems([])[0])
        self.assertEqual(take_over.facts_problems(FACTS | {"live": False, "live_url": None, "host": None}), [])

    def test_the_optional_facts_about_checks(self):
        def problems(**more):
            return " ".join(take_over.facts_problems(FACTS | {"checks": FACTS["checks"] | more}))
        self.assertEqual(problems(minutes=30, env=["CI", "NODE_ENV"]), "")
        for wrong in ({"minutes": 0}, {"minutes": True}, {"minutes": 1.5}, {"env": "CI"}, {"env": ["CI=1"]}, {"env": [1]}):
            with self.subTest(wrong):
                self.assertIn(f"checks.{[*wrong][0]} is", problems(**wrong))
        self.assertIn("needs exactly", problems(other=1))
        sides = {"always": "make contract", "everything": ["app/contract.json"], "parts": {
            "server": {"paths": ["server/"], "check": "make server"}, "documents": {"paths": ["docs/"], "check": None}}}
        self.assertEqual(problems(sides=sides), "")
        self.assertIn("checks.sides.always is", problems(sides=sides | {"always": ""}))
        self.assertIn("only for local checks", problems(sides=sides, where="none"))
        with mock.patch.object(crewcontrol, "on_a_mac", lambda: True):
            self.assertEqual(problems(xcode=True, sides=sides | {"without_xcode": "make rest"}), "")
        self.assertIn("checks.xcode is", problems(xcode="yes"))
        self.assertIn("only for an app with checks.xcode", problems(sides=sides | {"without_xcode": "make rest"}))
        self.assertIn("checks.xcode is only for local", problems(xcode=True, where="none"))

    def test_an_app_that_needs_xcode_is_refused_off_a_mac(self):
        checks, commands = FACTS["checks"], FACTS["commands"]
        for facts in ({"checks": checks | {"xcode": True}}, {"commands": commands | {"check": "cd app && xcodebuild test -scheme App"}},
                      {"commands": commands | {"run": "xcrun simctl boot x"}}):
            for mac in (True, False):
                with self.subTest(facts, mac=mac), mock.patch.object(crewcontrol, "on_a_mac", lambda: mac):
                    said = " ".join(take_over.facts_problems(FACTS | facts))
                    self.assertEqual("runs only on a Mac" in said, not mac, said)
        with mock.patch.object(crewcontrol, "on_a_mac", lambda: False):
            self.assertEqual(take_over.facts_problems(FACTS), [])

    def test_yes_needs_the_whole_report(self):
        self.start(*LINEAR)

        def confirm(*rest):
            return self.run_it("confirm", self.app, *rest)
        self.refused("The survey writes it", confirm)
        self.survey()
        (self.takeover / "facts.json").write_text("{")
        self.refused("isn't valid JSON", confirm)
        self.survey()
        (self.takeover / "report.md").unlink()
        self.refused("report.md isn't there", confirm)
        self.survey()
        self.refused("isn't worked out yet", confirm)
        (self.takeover / "backlog" / "tickets.json").write_text("[]")
        self.refused("--without-tasks", confirm)
        self.assertEqual(confirm("--without-tasks")[0], 0)
        self.assertEqual({**self.state()["confirmed"], "at": ""}, {"at": "", "tasks": False, "fingerprint": None})
        plan = self.takeover / "backlog" / "changes.json"
        plan.write_text("[]")
        self.assertEqual(confirm()[0], 0)
        self.assertEqual({**self.state()["confirmed"], "at": ""},
                         {"at": "", "tasks": True, "fingerprint": take_over.tasks.fingerprint(plan)})

    def test_status_names_one_next_step(self):
        self.start(*LINEAR)
        backlog = self.takeover / "backlog"

        def step(who, words):
            code, out = self.run_it("status", self.app)
            self.assertEqual((code, out.count("Next, ")), (1, 1), out)
            self.assertIn(f"Next, {who}: ", out)
            self.assertIn(words, out)
            return re.findall(r"^done +(.+)", out, re.MULTILINE)
        second = "Each proposed closing has a second opinion"
        step("Agent", "Still missing: app.md, rules.md")
        self.survey()
        (self.takeover / "report.md").unlink()
        step("Agent", "backlog.py pull")
        (backlog / "tickets.json").write_text("[]")
        for number in ("1", "2"):
            (backlog / "batches" / f"{number}.json").write_text(json.dumps({"tickets": [{"key": f"APP-{number}"}]}))
        self.assertNotIn(second, step("Agent", "Still to do: batch 1, 2"))      # nothing is proposed yet
        (backlog / "judged" / "1.jsonl").write_text('{"key": "APP-1", "verdict": "done"}\n')
        self.assertNotIn(second, step("Agent", "Still to do: batch 2"))
        (backlog / "judged" / "2.jsonl").write_text('{"key": "APP-2", "verdict": "keep"}\nhalf a li')
        step("Agent", "features.json")
        (backlog / "features.json").write_text("[]")
        step("Agent", "second opinion on APP-1")
        (backlog / "second.jsonl").write_text('{"key": "APP-1", "agree": true}\n')
        self.assertIn(second, step("Agent", "backlog.py plan"))
        (backlog / "changes.json").write_text('[{"key": "APP-1"}]')
        step("Agent", "Write the report")
        self.survey()
        step("You", "take_over.py confirm")
        self.run_it("confirm", self.app)
        step("Agent", f"--approved {take_over.tasks.fingerprint(backlog / 'changes.json')}")
        plan = (backlog / "changes.json").read_text()
        (backlog / "changes.json").write_text("[]")
        step("You", "The plan changed after the yes")
        self.refused("changed after the developer said yes", self.finish)
        (backlog / "changes.json").unlink()
        self.refused("ask again", self.finish)
        (backlog / "changes.json").write_text(plan)     # the same plan again is still approved, whatever its date
        journal = take_over.tasks.Journal(take_over.tasks.App(self.app))
        journal.add("state:APP-1", "before", action="state", key="APP-1")
        step("Agent", "backlog.py apply")
        journal.add("state:APP-1", "after", action="state", key="APP-1")
        journal.finish()
        step("Agent", "finish")
        journal.add("state:APP-1", "undoing")
        step("Agent", "backlog.py undo")                    # never apply: that would do it all again
        journal.add("state:APP-1", "undone")
        step("You", "--without-tasks")
        journal.add("state:APP-2", "after", action="state", key="APP-2")
        journal.add("state:APP-1", "undone")                # cut off between two tickets
        step("Agent", "backlog.py undo")
        journal.add("state:APP-2", "undone")
        journal.add("skip:APP-3", "undone")
        self.assertEqual(take_over.taken_back(self.app), "all")
        state = self.state()
        finished = {"at": "2026-12-24T10:00:00Z", "develop_sha": "a" * 40, "profile": str(self.profile)}
        (self.takeover / "state.json").write_text(json.dumps(state | {"finished": finished}))
        self.assertIn("The old task list is back in Linear", step("Agent", "Follow them in that order"))
        (self.takeover / "state.json").write_text(json.dumps(state))
        self.run_it("confirm", self.app, "--without-tasks")
        step("Agent", "--yes")
        self.finish()
        step("Agent", "Follow them in that order")
        self.profile.write_text(self.profile.read_text().replace("paused = true", "paused = false", 1))
        code, out = self.run_it("status", self.app, "--json")
        self.assertEqual((code, {step["done"] for step in json.loads(out)["steps"]}), (0, {True}))
        self.refused("isn't an app that's being taken over", lambda: self.run_it("status", self.home))


class FinishTest(Case):
    cut_off = StartTest.cut_off

    def test_the_whole_way(self):
        self.ready(*LINEAR)
        main = self.branches()["main"]
        shown = self.refused("Nothing was changed", lambda: self.dry_run(), code=0)
        self.assertIn('+      "Bash(gh pr merge *)"', shown)
        self.assertIn("+.crewcontrol/", shown)
        code, out = self.finish()
        self.assertEqual(code, 0, out)
        develop = self.branches()["develop"]
        self.assertEqual(self.branches(), {"main": main, "develop": develop})
        self.assertEqual(self.git("rev-list", "--parents", "-1", develop, at=self.online).split()[1:], [main])
        self.assertEqual(self.git("diff", "--name-only", main, develop, at=self.online).split(),
                         [".claude/settings.json", ".gitignore"])
        self.assertEqual(json.loads(self.show(develop, ".claude/settings.json")),
                         {"permissions": {"deny": install_bots.blocked_actions()}})
        self.assertEqual(self.git("status", "--short", "--branch", at=self.app), "## develop...origin/develop")
        state = self.state()
        self.assertEqual((state["finished"]["develop_sha"], state["finished"]["profile"]), (develop, str(self.profile)))
        steps = [out.index(words) for words in ("orca repo add", "orca automations list", "orca automations create",
                                                "paused = false", "new chat with the Product Owner")]
        self.assertEqual(steps, sorted(steps))
        before = self.everything()
        code, out = self.finish()
        self.assertEqual((code, self.everything()), (0, before))
        self.assertIn("orca repo add", out)

    def dry_run(self):
        """Git may note what it looked at, inside the new folder. Nothing else changes."""
        code, out = self.run_it("finish", self.app)
        self.git("prune", at=self.app)
        for path in (self.app / ".git" / "FETCH_HEAD", *(self.app / ".git" / "logs" / "refs" / "remotes" / "origin").glob("main")):
            path.unlink(missing_ok=True)
        return code, out

    def test_the_crews_own_code_accepts_it(self):
        self.ready(*LINEAR)
        self.finish()
        profile = crewcontrol.load_profile(self.profile)
        self.assertEqual((profile.paused, profile.releases_paused, profile.environments), (True, True, {}))
        self.assertIsNone(projects.linear_problem(self.profile, profile))
        self.assertEqual(projects.folder_of(self.profile), self.app)
        fresh = fresh_code.refresh(self.app, "develop", "develop")
        self.assertEqual((fresh / "app.py").read_text(), "print('soup')\n")

        ledger, now = self.app / ".crewcontrol" / "ledger.jsonl", datetime(2026, 12, 24, 15, tzinfo=timezone.utc)
        events = snapshot.read_ledger(ledger)
        old = {"number": 12, "title": "APP-3: soup", "body": "", "head_branch": "app-3-soup", "base": "develop",
               "head_sha": "a" * 40, "merged_at": "2026-01-05T10:00:00Z"}
        github = {"prs": [], "into_staging": [old], "merged": [old], "staging_sha": "b" * 40, "staging_checks": None}
        readings = dict.fromkeys(("spend", "usage", "workspaces", "building")) | {
            "github": github, "ledger": events, "plans": snapshot.read_plans(self.app)}
        for lines in (events, [{"ts": "2026-12-24T14:00:00Z", "event": "crew_state", "state": "working"}]):
            readings["ledger"] = lines
            found, _problems = snapshot.assemble(profile, readings, now)
            crewcontrol.parse_snapshot(found)
            self.assertEqual((found["prs"], found["designs"], found["tickets"], found["open_prs"]), ([], {}, {}, 0))
            self.assertEqual(roll_call.roll_call(lines, github, [], profile, now), [])

    def test_the_facts_file(self):
        self.ready(*LINEAR)
        self.finish()
        text = (self.app / ".crewcontrol" / "project.md").read_text()
        for words in ("Real users have it already: https://recipes.example. How it's deployed today: a push to main",
                      "**No quick fixes either.**", "**The Monitor has none.** The crew's live checks aren't",
                      f"Read `{ROOT}/takeover/crew.md` before any work", str(self.takeover / "rules.md"), "`docs/design`",
                      "check `npm test`", f"`python3 {ROOT}/takeover/local_checks.py '{self.app}' --pr <n>`", "port 5432",
                      "Pull requests up to #41", "`export-to-pdf`", "team `APP`, workspace `w-1`"):
            self.assertIn(words, text)
        for words in ("Nowhere yet", "None. Write", "<Replace", "adds `ci.yml`", "<name>", "run `None`"):
            self.assertNotIn(words, text)
        self.assertIn(f"| Recipe box | Keeps recipes | {self.app}/.crewcontrol/project.md |",
                      (self.local / "projects.md").read_text())

    def test_an_app_that_is_not_live(self):
        self.ready("--no-codex", facts={"live": False, "live_url": None, "host": None, "checks": {
            "where": "none", "names": [], "today": "unknown"}})
        self.finish()
        profile = crewcontrol.load_profile(self.profile)
        self.assertEqual((profile.releases_paused, profile.linear), (False, None))
        self.assertEqual({model.agent for model in profile.model_table().values()}, {"claude"})
        text = (self.app / ".crewcontrol" / "project.md").read_text()
        self.assertIn("Nowhere yet", text)
        self.assertIn("Hosting comes with the first plan", text)
        self.assertIn("takeover/set-up.md", text)
        self.assertIn("Checks run nowhere yet", text)

    def test_an_app_without_hosting(self):
        self.ready()
        state, profile = self.state(), crewcontrol.parse_profile(tomllib.loads(take_over.profile_text(self.state())))
        for kind, live in (("mac", True), ("mobile", False), ("tool", True), ("library", False)):
            with self.subTest(kind):
                facts = FACTS | {"kind": kind, "live": live, "live_url": None, "host": "a download" if live else None}
                text = take_over.project_file(self.app, state, facts, self.profile, profile)
                for words in ("There's no hosting", "**A finished feature stops in `develop`.**", "takeover/set-up.md",
                              "How it gets to them today: a download." if live else "Nobody uses a released version"):
                    self.assertIn(words, text)
                for words in ("Hosting comes with", "Nowhere yet", "The last ones fill in", "<Replace"):
                    self.assertNotIn(words, text)
                self.assertEqual("No quick fixes" in text, live)

    def test_it_needs_a_yes_and_an_untouched_clone(self):
        self.start()
        self.survey()
        self.refused("hasn't said yes", self.finish)
        self.run_it("confirm", self.app)
        (self.app / "app.py").write_text("changed")
        self.refused("app.py", self.finish)
        self.git("checkout", "--quiet", "app.py", at=self.app)
        self.git("remote", "set-url", "origin", "https://github.com/acme/soup.git", at=self.app)
        self.refused("isn't connected to", self.finish)

    def test_a_push_that_would_go_elsewhere(self):
        self.ready()
        mine, theirs = f"https://github.com/{NAME}.git", "https://github.com/acme/soup.git"
        elsewhere = f"url.{self.home}/elsewhere/.pushInsteadOf"
        for key, value in (("remote.origin.pushurl", theirs), (elsewhere, "https://github.com/"),
                           ("remote.origin.url", f"https://example.com/x?github.com/{NAME}")):
            with self.subTest(key):
                self.git("config", key, value, at=self.app)
                self.refused("isn't connected to" if key.startswith("remote") else "somewhere else than GitHub", self.finish)
                self.git("config", "--unset", key, at=self.app)
                self.git("config", "remote.origin.url", mine, at=self.app)
        by_ssh = "git@github.com:"
        self.git("config", f"url.{by_ssh}.pushInsteadOf", "https://github.com/", at=self.app)     # that's fine
        take_over.check_origin(take_over.quiet(self.app), NAME)

    def test_files_that_are_not_as_they_should_be(self):
        """Half a file from a kill is replaced. Somebody's own changes are kept beside it."""
        self.ready()
        self.cut_off(take_over, "add_row", self.finish)
        facts = self.app / ".crewcontrol" / "project.md"
        good = {path: path.read_text() for path in (self.profile, facts)}
        for path, text in good.items():
            path.write_text(text[:len(text) // 2])
        self.cut_off(take_over, "add_row", self.finish)
        self.assertEqual({path: path.read_text() for path in good}, good)
        self.profile.write_text(good[self.profile].replace("paused = true", "paused = false", 1))
        facts.write_text("mine")
        code, out = self.finish()
        self.assertEqual(code, 0, out)
        self.assertEqual({path: path.read_text() for path in good}, good)
        self.assertEqual((self.app / ".crewcontrol" / "project.md.old-1").read_text(), "mine")
        self.assertIn("paused = false", (self.local / "recipe-box.toml.old-1").read_text())
        self.assertIn("The old one is kept as project.md.old-1", out)
        self.assertEqual([path.name for path in self.local.iterdir() if path.name.startswith(".")], [])

    def test_a_kill_while_a_file_is_written(self):
        self.ready()
        listed = self.local / "projects.md"
        listed.write_text(new_project.PROJECTS + "| Soup | An app | /soup |\n")
        before = listed.read_text()
        for times, path in ((1, self.profile), (2, self.app / ".crewcontrol" / "project.md"), (3, listed)):
            with self.subTest(path.name):
                self.keep()
                old = path.read_bytes() if path.exists() else None
                self.cut_off(take_over.os, "fdopen", self.finish, times + 2)    # after pushed.json and state.json
                self.assertEqual(path.read_bytes() if path.exists() else None, old)
                self.assertEqual(len(list(path.parent.glob(f".{path.name}.*"))), 1)
                self.again()
        self.assertEqual(listed.read_text(), before)
        self.assertEqual(self.finish()[0], 0)
        self.assertIn("| Soup | An app | /soup |\n| Recipe box |", listed.read_text())

    def test_the_facts_are_checked_again(self):
        self.ready()
        online = self.branches()

        def refused(words):
            code, out = self.finish()
            self.assertEqual((code, self.branches(), self.profile.exists()), (2, online, False), out)
            self.assertIn(words, out)
            return out
        self.pull_requests(opened=[42])
        refused("#42")
        self.pull_requests()
        self.answer(f"repos/{NAME}", ABOUT | {"visibility": "public"})
        self.assertIn("--accept public", refused("has to decide"))
        code, out = self.start("--accept", "public")
        self.assertEqual((code, self.state()["accepted"]), (0, ["public"]), out)
        self.commit({"soup.py": "x"}, branch="develop")
        online = self.branches()
        refused("may hold work")
        self.git("push", "--quiet", "origin", ":develop")
        self.assertEqual(self.finish()[0], 0)

    def test_workflows_that_changed_after_they_were_accepted(self):
        self.commit({".github/workflows/a.yml": "on: push"})
        self.ready("--accept", "push-workflows")
        self.commit({"other.py": ""})
        self.assertEqual(self.run_it("finish", self.app)[0], 0)
        self.commit({".github/workflows/a.yml": "on: push # and deploy"})
        code, out = self.finish()
        self.assertEqual((code, "develop" in self.branches()), (2, False))
        self.assertIn("changed after they were accepted", out)
        self.assertEqual(self.start("--accept", "push-workflows")[0], 0)
        self.assertEqual(self.finish()[0], 0)

    def test_agent_hooks_that_changed_after_they_were_accepted(self):
        def hooks(command):
            return json.dumps({"hooks": {"Stop": [{"command": command}]}})
        self.commit({".claude/settings.json": hooks("ls"), ".github/workflows/a.yml": "on: push"})
        self.ready("--accept", "agent-hooks", "--accept", "push-workflows")
        self.commit({".claude/settings.json": hooks("git push"), ".github/workflows/a.yml": "on: push # deploy"})
        code, out = self.finish()
        self.assertEqual((code, "develop" in self.branches()), (2, False))
        self.assertIn("--accept push-workflows --accept agent-hooks", out)
        self.assertEqual(self.start("--accept", "agent-hooks")[0], 0)       # the workflows are still unread
        self.assertIn("- push-workflows", self.finish()[1])
        self.assertEqual(self.start("--accept", "agent-hooks", "--accept", "push-workflows")[0], 0)
        self.assertEqual(self.finish()[0], 0)

    def test_old_plans_with_tickets_of_their_own(self):
        table = "# Soup\n\n## Tickets\n\n| Ticket | What |\n|---|---|\n| APP-3 | Old |\n"
        self.commit({"plans/soup.md": table, "plans/broth.md": table, "plans/notes.md": "No tickets", "docs/plan.md": table})
        self.ready(*LINEAR)
        self.assertIn("Hide plans/broth.md, plans/soup.md in this folder only", self.run_it("finish", self.app)[1])
        self.assertTrue((self.app / "plans" / "soup.md").exists())
        self.cut_off(Path, "unlink", self.finish)       # one is marked and still there
        code, out = self.finish()
        self.assertEqual(code, 0, out)

        def hidden():
            self.assertEqual(sorted(path.name for path in (self.app / "plans").iterdir()), ["notes.md"])
            self.assertEqual(self.git("status", "--porcelain", at=self.app), "")
            self.assertEqual(snapshot.read_plans(self.app), ({}, {"notes"}))
        hidden()
        self.assertEqual(self.git("diff", "--name-only", "main", "develop", at=self.online).split(),
                         [".claude/settings.json", ".gitignore"])
        text = (self.app / ".crewcontrol" / "project.md").read_text()
        self.assertIn("old plans (`plans/broth.md`, `plans/soup.md`) were taken out of the project folder", text)

        worker = self.home / "worker"
        self.git("worktree", "add", "--quiet", "--detach", str(worker), "origin/develop", at=self.app)
        self.assertEqual((worker / "plans" / "soup.md").read_text(), table)
        self.assertEqual((fresh_code.refresh(self.app, "develop", "develop") / "plans" / "soup.md").read_text(), table)
        self.commit({"plans/soup.md": table + "more\n"})
        self.git("fetch", "--quiet", "origin", at=self.app)
        self.git("switch", "--quiet", "main", at=self.app)
        self.git("switch", "--quiet", "develop", at=self.app)
        hidden()
        (self.app / "plans" / "export.md").write_text("# Export\n")
        code, said = save_docs.save_docs(self.app, "export")
        self.assertEqual(code, 0, said)
        saved = self.git("ls-tree", "-r", "--name-only", "design/export", "plans", at=self.online).split()
        self.assertEqual(saved, ["plans/broth.md", "plans/export.md", "plans/notes.md", "plans/soup.md"])

    def test_production_that_moved(self):
        self.ready()
        newest = self.commit({"soup.py": "x"})
        self.pull_requests(last=43)
        code, out = self.finish()
        self.assertEqual(code, 0, out)
        self.assertIn("main has moved since the start", out)
        self.assertEqual(self.branches()["main"], newest)
        self.assertEqual(self.git("rev-parse", "develop^", at=self.online), newest)
        self.assertEqual((self.state()["production_sha"], self.state()["last_pr"]), (newest, 43))

    def test_a_develop_that_was_there(self):
        self.keep()
        for kind in ("equal", "behind", "squashed"):
            with self.subTest(kind):
                self.again()
                first = self.branches()["main"]
                self.git("push", "--quiet", "origin", "HEAD:refs/heads/develop")
                if kind == "squashed":
                    self.commit({"soup.py": "x"}, branch="develop")
                    self.git("reset", "--quiet", "--hard", first)
                if kind != "equal":
                    self.commit({"soup.py": "x"})
                before = self.branches()
                self.ready()
                code, out = self.finish()
                self.assertEqual(code, 0, out)
                after = self.branches()
                self.assertEqual(after["main"], before["main"])
                for older in before.values():       # nothing was thrown away, so it was no force
                    self.git("merge-base", "--is-ancestor", older, after["develop"], at=self.online)
                self.assertEqual(self.git("diff", "--name-only", "main", "develop", at=self.online).split(),
                                 [".claude/settings.json", ".gitignore"])

    def test_cut_off_at_every_step(self):
        """Also when production moved in between."""
        self.ready()
        self.keep()
        steps = [(take_over, "commit_on", 1), *((snapshot, "save", n) for n in (1, 2, 3)),
                 *((take_over, "replace", n) for n in (1, 2, 3)), (take_over.new_project, "write_new", 1),
                 (take_over, "add_row", 1)]
        for target, name, times in steps:
            for moved in (False, True) if (name, times) in (("save", 1), ("save", 2), ("add_row", 1)) else (False,):
                with self.subTest(name, times=times, moved=moved):
                    self.again()
                    self.assertEqual(self.cut_off(target, name, self.finish, times), times)
                    self.assertIsNone(self.state()["finished"])
                    main = self.commit({"soup.py": "x"}) if moved else self.branches()["main"]
                    code, out = self.finish()
                    self.assertEqual(code, 0, out)
                    self.assertEqual(self.branches()["main"], main)
                    self.git("merge-base", "--is-ancestor", "main", "develop", at=self.online)
                    self.assertEqual(self.git("diff", "--name-only", "main", "develop", at=self.online).split(),
                                     [".claude/settings.json", ".gitignore"])
                    self.assertEqual(self.git("status", "--short", "--branch", at=self.app), "## develop...origin/develop")
                    self.assertEqual((self.local / "projects.md").read_text().count("| Recipe box |"), 1)
                    self.assertEqual(self.state()["finished"]["develop_sha"], self.branches()["develop"])

    def test_a_push_that_github_refuses(self):
        self.ready()
        hook = self.online / "hooks" / "update"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        for _again in range(2):
            code, out = self.finish()
            self.assertEqual((code, list(self.branches()), self.profile.exists()), (1, ["main"], False), out)
            self.assertIn("Run this again", out)
        hook.unlink()
        self.assertEqual(self.finish()[0], 0)

    def test_an_app_with_settings_of_its_own(self):
        text = ('{\n    "env": {"API_KEY": "hush"},\n    "permissions": {\n        "allow": ["Bash(npm test)"],\n'
                '        "deny": [\n            "Read(secrets/**)"\n        ]\n    },\n    "x": [1,2,   3]\n}\n')
        self.commit({".claude/settings.json": text, ".gitignore": "node_modules"})
        self.ready()
        shown = self.run_it("finish", self.app)[1]
        self.assertNotIn("hush", shown)
        self.assertIn('+            "Bash(gh pr merge *)"', shown)
        self.finish()
        develop = self.branches()["develop"]
        new = self.show(develop, ".claude/settings.json").decode()
        self.assertEqual([line for line in new.splitlines() if line in text.splitlines()], text.splitlines())
        self.assertEqual(json.loads(new)["permissions"]["deny"], [*install_bots.blocked_actions(), "Read(secrets/**)"])
        self.assertEqual(self.show(develop, ".gitignore"), b"node_modules\n.crewcontrol/\n")

    def test_an_app_that_has_it_all_already(self):
        self.commit({".claude/settings.json": json.dumps({"permissions": {"deny": install_bots.blocked_actions()}}),
                     ".gitignore": ".crewcontrol\n"})
        self.ready()
        self.assertIn("it's all there already", self.run_it("finish", self.app)[1])
        self.assertEqual(self.finish()[0], 0)
        self.assertEqual(self.branches()["develop"], self.branches()["main"])

    def test_an_unusual_production_name(self):
        self.git("push", "--quiet", "origin", "HEAD:refs/heads/live")
        self.answer(f"repos/{NAME}/rules/branches/live", [])
        before = self.branches()
        self.ready("--production", "live")
        code, out = self.finish()
        self.assertEqual(code, 0, out)
        self.assertEqual({name: self.branches()[name] for name in before}, before)
        deny = json.loads(self.show(self.branches()["develop"], ".claude/settings.json"))["permissions"]["deny"]
        rules = {"Bash(git push * live)", "Bash(git push *:refs/heads/live*)", "Bash(git -C * push *:live*)"}
        self.assertLessEqual(rules, set(deny))
        self.assertLess(set(install_bots.blocked_actions()), set(deny))
        for rule in rules:
            self.assertIn(json.dumps(rule), out)
        self.assertIn("none.json", out)
        self.assertEqual(crewcontrol.load_profile(self.profile).branches.production, "live")


class SettingsTest(unittest.TestCase):
    def test_every_layout_keeps_what_was_there(self):
        for text in ("{}", "{\n}\n", '{"a": 1}', '{\n\t"a": "b"\n}', '{"permissions": {}}', '{"permissions": {"deny": []}}',
                     '{"permissions": {"allow": ["x"]}, "a": "\\"permissions\\": {"}', '{"permissions": {"deny": ["x"]}}',
                     '{\r\n  "a": 1\r\n}\r\n', '{"b": {"permissions": 1}, "permissions": {"deny": ["x",\n"y"]}}',
                     '{\n  "permissions": {\n    "deny": [\n    ]\n  }\n}\n', '{"é": "🎉"}'):
            with self.subTest(text):
                new = take_over.with_blocks(text.encode(), ["x", "new"])
                before, after = json.loads(text), json.loads(new)
                deny = after["permissions"].pop("deny")
                had = before.setdefault("permissions", {}).pop("deny", [])
                self.assertEqual((after, set(deny), len(deny)), (before, {"x", "new", *had}, len({"x", "new", *had})))
                self.assertEqual("\r\n" in text, "\r\n" in new)
                self.assertNotRegex(new.replace("\r\n", ""), "\r")
                self.assertEqual(take_over.with_blocks(new.encode(), ["x", "new"]), new)

    def test_settings_that_cannot_be_used(self):
        for text in (b"", b"{ // hi\n}", b"[]", b'{"permissions": []}', b'{"permissions": {"deny": "x"}}', b"\xff"):
            with self.subTest(text), self.assertRaisesRegex(SetupError, "isn't plain JSON"):
                take_over.with_blocks(text, ["x"])

    def test_no_core_file_knows_the_takeover(self):
        for path in (ROOT / "crewcontrol.py", ROOT / "setup", *(ROOT / "scripts").glob("*.py")):
            self.assertNotRegex(path.read_text(), r"(?m)^\s*(import|from)\s+(takeover|take_over|backlog|local_checks)\b")


if __name__ == "__main__":
    unittest.main()
