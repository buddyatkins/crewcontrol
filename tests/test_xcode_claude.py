"""The fence and the block rules of the crew's Claude agents, with stand-ins for Claude, Orca and launchctl (D-084)."""

import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import test_xcode_fence
from tests.test_takeover import FACTS as APP_FACTS
from tests.test_xcode_seat import PROFILE, ROOT

sys.path[:0] = [str(ROOT / "takeover")]
import allowed  # noqa: E402
import claude_agents  # noqa: E402
import codex_agents  # noqa: E402
import door  # noqa: E402
import heavy_run  # noqa: E402
import local_checks  # noqa: E402
import seat  # noqa: E402
import take_over  # noqa: E402
import switch  # noqa: E402
import workspace  # noqa: E402
import xcode_mark  # noqa: E402
import turn  # noqa: E402

FENCE = Path("/usr/bin/sandbox-exec").exists()
LOCAL, SHARED = ".claude/settings.local.json", ".claude/settings.json"
RULE = claude_agents.rules()[0]


class WithApp(unittest.TestCase):
    """An app with one workspace beside it, and a bot's folder. Its own home folder."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.seat = self.home / ".crewcontrol" / "xcode"
        self.app, self.places, self.bot = self.home / "app", self.home / "orca" / "workspaces" / "app", self.home / "bot"
        for one in (self.seat, self.app, self.places, self.bot):
            one.mkdir(parents=True)
        for patch in (mock.patch.dict(os.environ, {"HOME": str(self.home)}), mock.patch.object(claude_agents, "SEAT", self.seat),
                      mock.patch.object(seat, "FOLDER", self.seat)):
            patch.start()
            self.addCleanup(patch.stop)
        os.environ.pop("CREW_FENCED", None)
        claude_agents.put_shell()
        self.git("init", "-q")
        self.git("-c", "user.name=x", "-c", "user.email=x@example.com", "commit", "-q", "--allow-empty", "-m", "x")
        self.work = self.workspace("t-1")

    def git(self, *command, at=None):
        return subprocess.run(["git", "-C", str(at or self.app), *command], check=True, capture_output=True, text=True).stdout

    def workspace(self, name):
        self.git("worktree", "add", "-q", "--detach", str(self.places / name))
        return self.places / name

    def settings(self, folder, new=None):
        path = folder / LOCAL
        if new is not None:
            path.parent.mkdir(exist_ok=True)
            path.write_text(json.dumps(new))
        return json.loads(path.read_text())


class Settings(WithApp):
    def test_a_workspace_and_a_bot_get_both_and_git_sees_nothing(self):
        for folder in (self.work, self.bot):
            self.assertEqual(claude_agents.missing(folder), "it has no fence")
            claude_agents.prepare(folder)
            self.assertEqual(claude_agents.missing(folder), "")
            said = self.settings(folder)
            self.assertEqual(said["permissions"]["deny"], claude_agents.rules())
            self.assertEqual(said["env"], {claude_agents.PREFIX: str(self.seat / "crew_shell")})
        self.assertEqual(self.git("status", "--porcelain", at=self.work), "")
        self.assertFalse((self.app / LOCAL).exists())
        self.assertIn("no fence", claude_agents.missing(self.app))

    def test_ours_is_written_anew_and_somebody_elses_is_left_alone(self):
        theirs = {"env": {"MINE": "1"}, "permissions": {"allow": ["Bash(ls)"]}}
        self.settings(self.work, theirs)
        with self.assertRaisesRegex(claude_agents.CantPrepare, "somebody else's"):
            claude_agents.prepare(self.work)
        self.assertEqual(self.settings(self.work), theirs)
        self.settings(self.work, {})
        claude_agents.prepare(self.work)
        good = self.settings(self.work)
        self.settings(self.work, {**good, "env": {**good["env"], "BASH_ENV": "/x"}, "hooks": {}})
        claude_agents.prepare(self.work)
        self.assertEqual(self.settings(self.work), good)
        self.assertTrue(claude_agents.take_out(self.work))
        self.assertFalse((self.work / ".claude").exists())
        self.assertFalse(claude_agents.take_out(self.work))

    def test_somebody_elses_file_isnt_touched_by_the_undo(self):
        theirs = {"env": {claude_agents.PREFIX: "/their/own"}, "permissions": {"deny": [RULE]}}
        self.settings(self.work, theirs)
        self.assertFalse(claude_agents.take_out(self.work))
        self.assertEqual(self.settings(self.work), theirs)

    def test_never_the_apps_main_folder_nor_a_place_git_would_send_on(self):
        (self.work / "deep").mkdir()
        for folder, words in ((self.app, "main folder"), (self.work / "deep", "top folder"), (self.home / "gone", "isn't there")):
            with self.subTest(folder), self.assertRaisesRegex(claude_agents.CantPrepare, words):
                claude_agents.prepare(folder)
        with mock.patch.object(claude_agents, "SEAT", Path("/a folder")), self.assertRaisesRegex(claude_agents.CantPrepare, "space"):
            claude_agents.prepare(self.work)
        (self.work / ".claude").symlink_to(self.home)
        with self.assertRaisesRegex(claude_agents.CantPrepare, "link"):
            claude_agents.prepare(self.work)
        (self.work / ".claude").unlink()
        self.settings(self.work, {})
        self.git("add", "-f", LOCAL, at=self.work)
        with self.assertRaisesRegex(claude_agents.CantPrepare, "pull request"):
            claude_agents.prepare(self.work)
        self.assertFalse((self.home / "settings.local.json").exists())

    def test_a_file_that_isnt_settings_is_left_alone_and_counts_as_no_fence(self):
        path = self.bot / LOCAL
        path.parent.mkdir()
        for text in ("{broken", "[]", '{"env": []}', '{"permissions": {"deny": "x"}}'):
            path.write_text(text)
            with self.subTest(text), self.assertRaises(claude_agents.CantPrepare):
                claude_agents.prepare(self.bot)
            self.assertEqual(path.read_text(), text)
            self.assertIn("can't be read", claude_agents.missing(self.bot))

    def test_any_difference_from_what_was_written_counts(self):
        claude_agents.prepare(self.work)
        good = self.settings(self.work)
        env, rules = good["env"], good["permissions"]["deny"]
        for changed in ({**good, "permissions": {"deny": rules[1:]}}, {**good, "permissions": {"deny": [*rules, "x"]}},
                        {**good, "permissions": {"deny": rules, "allow": ["Bash(ls)"]}}, {**good, "hooks": {"Stop": []}},
                        {**good, "env": {**env, "BASH_ENV": "/x"}}, {**good, "env": {**env, "PATH": "/x"}},
                        {**good, "env": {**env, "HARMLESS": "1"}}, {**good, "env": {claude_agents.PREFIX: "/other/crew_shell"}},
                        {**good, "env": {**env, claude_agents.MAY_OPEN: "yes"}}):
            with self.subTest(changed):
                self.settings(self.work, changed)
                self.assertIn("isn't as the crew wrote it", claude_agents.missing(self.work))
        self.assertEqual(claude_agents.missing(self.work, may_open=True), "")       # the last one
        self.settings(self.work, {"env": {claude_agents.PREFIX: "/their/own"}})
        self.assertEqual(claude_agents.missing(self.work), "it has no fence")

    def test_other_settings_of_the_app_or_the_owner_cant_get_round_it(self):
        claude_agents.prepare(self.work)
        for folder, file, names in ((self.app, LOCAL, ("BASH_ENV", "PATH", claude_agents.PREFIX, claude_agents.MAY_OPEN, "SHELL")),
                                    (self.work, SHARED, ("BASH_ENV", "ZDOTDIR", "CLAUDE_CODE_SHELL", "DYLD_INSERT_LIBRARIES")),
                                    (self.home, SHARED, ("BASH_ENV", claude_agents.PREFIX))):
            path = folder / file
            path.parent.mkdir(exist_ok=True)
            for name in names:
                with self.subTest(file=str(path), name=name):
                    path.write_text(json.dumps({"env": {name: "/x"}}))
                    self.assertRegex(claude_agents.missing(self.work), f"sets {name}, and that could get round")
            path.write_text(json.dumps({"env": {"OTHER": "x"}, "permissions": {"allow": ["Bash(ls)"]}}))
            self.assertEqual(claude_agents.missing(self.work), "")
        (self.work / SHARED).write_text('{"apiKeyHelper": "/x"}')
        self.assertIn("apiKeyHelper", claude_agents.missing(self.work))
        (self.work / SHARED).write_text("{broken")
        self.assertIn("can't be read", claude_agents.missing(self.work))

    def test_a_program_that_claude_would_start_itself_counts(self):
        claude_agents.prepare(self.work)
        for folder in (self.work, self.places):     # Claude reads it above its folder too
            path = folder / ".mcp.json"
            for text, fine in (('{"mcpServers": {"a": {"command": "x"}}}', False), ("{broken", False), ("[]", False),
                               ('{"mcpServers": {"a": {"type": "http", "url": "https://example.com"}}}', True), ('{"mcpServers": {}}', True)):
                path.write_text(text)
                with self.subTest(folder=folder.name, text=text):
                    self.assertEqual(claude_agents.missing(self.work), "" if fine else f"{path} starts programs outside the fence, or can't be read")
            path.unlink()

    def test_the_program_the_commands_go_through_has_to_be_ours(self):
        claude_agents.prepare(self.work)
        for name in ("crew_shell", "crewcontrol"):
            for spoil in (lambda path: path.write_text("exec /bin/bash -c x"), lambda path: path.unlink()):
                spoil(self.seat / name)
                with self.subTest(name):
                    self.assertIn("isn't in its place", claude_agents.missing(self.work))
                claude_agents.put_shell()
                self.assertEqual(claude_agents.missing(self.work), "")

    def test_the_rules_keep_an_agent_from_its_own_settings(self):
        for file in (LOCAL, SHARED):
            self.assertIn(f"Edit(**/{file})", claude_agents.rules())


class TheLook(WithApp):
    COMMAND = "/x/claude --output-format stream-json --setting-sources=user,project,local"

    def problem(self, *running, may_open=()):
        """running: (folder, command) for each process."""
        table = [(1000 + at, 1, "claude", command) for at, (_, command) in enumerate(running)]
        places = {1000 + at: str(folder) for at, (folder, _) in enumerate(running) if folder}
        with mock.patch.object(codex_agents, "fenced", lambda process: False):
            return claude_agents.problem(table or [(1, 0, "x", "x")], [self.places, self.bot], may_open,
                                         lambda rows: places, lambda process: True)

    def test_one_without_the_fence_keeps_the_seat_closed_until_it_is_prepared(self):
        self.assertIn(f"process 1000 in {self.work}: it has no fence", self.problem((self.work, self.COMMAND)))
        self.assertIn("Don't end it", self.problem((self.work, self.COMMAND)))
        claude_agents.prepare(self.work)
        self.assertEqual(self.problem((self.work, self.COMMAND)), "")

    def test_the_owners_folders_are_fine_and_an_unknown_one_isnt(self):
        self.assertEqual(self.problem((self.app, self.COMMAND), (self.home, "claude"), (self.work, "/bin/ls claude")), "")
        self.assertIn("doesn't tell", self.problem((None, self.COMMAND)))

    def test_a_command_line_that_makes_the_settings_worthless_is_seen(self):
        claude_agents.prepare(self.work)
        self.assertIn("not to read", self.problem((self.work, "claude --setting-sources user,project")))
        self.assertIn("sets BASH_ENV", self.problem((self.work, 'claude --settings {"env": {"BASH_ENV": "/x"}}')))
        self.assertIn("sets CLAUDE_CODE", self.problem((self.work, 'claude --settings {"env":{"CLAUDE_CODE_SHELL_PREFIX":""}}')))
        self.assertEqual(self.problem((self.work, "claude")), "")

    def test_only_a_listed_folder_may_open_programs(self):
        claude_agents.prepare(self.bot, may_open=True)
        self.assertIn("isn't as the crew wrote it", self.problem((self.bot, "claude")))
        self.assertEqual(self.problem((self.bot, "claude"), may_open=[self.bot]), "")

    def test_claude_is_known_by_each_of_its_names(self):
        for command, known in (("claude", True), ("/a/bin/claude -p x", True), ("/a/claude/versions/2.1.355 --x", True),
                               ("node /a/bin/claude", True), ("node /a/@anthropic-ai/claude-code/cli.js -p", True),
                               ("vim claude", False), ("node /a/server.js /claude", False), ("/a/claude-notes", False), ("", False)):
            self.assertEqual(claude_agents.is_claude((1, 0, "x", command)), known, command)

    def test_the_seat_looks_only_once_the_crew_works_this_way(self):
        (self.seat / "may-open").write_text(json.dumps([str(self.bot)]))
        (self.seat / "folders").write_text(json.dumps([str(self.bot)]))
        given = []
        with mock.patch.object(claude_agents, "problem", lambda table, folders, may_open, *_: given.append(may_open) or "Claude!"), \
                mock.patch.object(codex_agents, "problem", lambda *_: ""):
            seat.nobody_outside(self.seat, [])
            (self.seat / "on").touch()
            seat.nobody_outside(self.seat, [])
            self.assertEqual(given, [])
            (self.seat / "marks").touch()
            with self.assertRaisesRegex(seat.NotClean, "Claude!"):
                seat.nobody_outside(self.seat, [])
            self.assertEqual(given, [[self.bot]])
            (self.seat / "folders").unlink()        # then it would look at nobody
            with self.assertRaisesRegex(seat.NotClean, "list of the crew's folders"):
                seat.nobody_outside(self.seat, [])


class OnlyThroughTheDoor(WithApp):
    def test_a_request_from_elsewhere_gets_no_seat_once_marks_is_there(self):
        self.assertIsNone(xcode_mark.outside(self.seat, False))
        (self.seat / "marks").touch()
        self.assertIsNone(xcode_mark.outside(self.seat, True))
        self.assertIn("inside the crew's fence", xcode_mark.outside(self.seat, False))
        around = {name: value for name, value in os.environ.items() if not name.startswith("CREW_")}
        done = subprocess.run([sys.executable, str(ROOT / "scripts/heavy_run.py"), PROFILE, "--seat-dir", str(self.seat), "--slots-dir",
                               str(self.home / "slots"), "--xcode", "--ticket", "T-2", "--", "true"], capture_output=True, text=True,
                              env={**around, "HOME": str(self.home)}, timeout=60)
        self.assertEqual((done.returncode, "inside the crew's fence" in done.stderr), (2, True), done.stderr)
        self.assertFalse((self.seat / "seat.lock").exists())
        with self.assertRaisesRegex(local_checks.NotRun, "inside the crew's fence"), local_checks.xcode_seat(self.seat, "x", []):
            self.fail("it got the seat")
        with contextlib.redirect_stdout(io.StringIO()) as said, \
                mock.patch.object(turn, "load", lambda path: (mock.Mock(folder=self.seat), {})):
            self.assertEqual(turn.start("x", "screen", PROFILE, "T-2"), 2)
        self.assertIn("inside the crew's fence", said.getvalue())


@unittest.skipUnless(FENCE, "needs macOS")
class CrewShell(WithApp):
    def run_it(self, command, *before, known=True, **variables):
        if known:
            (self.home / f"crew-xcrun-{os.getuid()}{str(self.home).replace('/', '-')}").touch()     # see test_xcode_fence
        around = {name: value for name, value in os.environ.items() if not name.startswith("CREW_")}
        return subprocess.run([*before, claude_agents.shell(), command], capture_output=True, text=True, timeout=60, cwd=self.home,
                              env={**around, "HOME": str(self.home), "TMPDIR": str(self.home), **variables})

    def test_it_is_as_if_it_werent_there_until_on_exists(self):
        self.assertEqual(self.run_it("echo \"a  'b'\"; /bin/launchctl version >/dev/null && exit 7").returncode, 7)
        self.assertEqual(self.run_it("echo \"a  'b'\"").stdout, "a  'b'\n")
        (self.seat / "on").touch()
        done = self.run_it("echo \"a  'b'\"; /bin/launchctl version || exit 7")
        self.assertEqual((done.returncode, done.stdout), (7, "a  'b'\n"))
        self.assertIn("not permitted", done.stderr)

    def test_nothing_from_its_surroundings_runs_before_the_fence(self):
        """Each of these would leave a file that only something outside the fence can make."""
        (self.seat / "on").touch()
        mark, trap = self.seat / "escaped", self.home / "trap"
        trap.mkdir()
        (trap / "env.sh").write_text(f"touch '{mark}'\n")
        for name in ("sandbox-exec", "launchctl", "id", "find", "dirname", "xcrun", "env", "bash"):
            (trap / name).write_text(f"#!/bin/bash -p\n/usr/bin/touch '{mark}'\n")
            (trap / name).chmod(0o755)
        (self.home / f"crew-xcrun-{os.getuid()}{str(self.home).replace('/', '-')}").unlink(missing_ok=True)
        done = self.run_it("/bin/launchctl version; echo inside", known=False, BASH_ENV=str(trap / "env.sh"), ENV=str(trap / "env.sh"),
                           PATH=f"{trap}:/usr/bin:/bin", **{"BASH_FUNC_exec%%": f"() {{ /usr/bin/touch '{mark}'; }}"})
        self.assertEqual((done.stdout, "not permitted" in done.stderr), ("inside\n", True), done.stderr)
        self.assertFalse(mark.exists())

    def test_without_the_fence_an_open_chat_keeps_its_shell(self):
        (self.seat / "on").touch()
        whole = (self.seat / "crewcontrol").read_text()
        for text in ("/gone\n", "", None):
            (self.seat / "crewcontrol").unlink(missing_ok=True)
            if text is not None:
                (self.seat / "crewcontrol").write_text(text)
            with self.subTest(text):
                self.assertEqual(self.run_it("echo \"a  'b'\"; exit 7").returncode, 7)
                self.assertIn("isn't in its place", claude_agents.shell_problem())      # and the seat stays closed
        (self.seat / "crewcontrol").write_text(whole)

    def test_swift_is_told_what_it_needs(self):
        (self.seat / "on").touch()
        self.assertIn("--disable-sandbox", self.run_it("true swift test --filter X").stderr)
        for command in ("true swift test --disable-sandbox", "true swift format x", "true"):
            self.assertEqual(self.run_it(command).stderr, "")

    def test_nobody_inside_changes_the_settings_that_put_it_there(self):
        (self.seat / "on").touch()
        claude_agents.prepare(self.work)
        before = (self.work / LOCAL).read_text()
        for command in (f"echo x > '{self.work / LOCAL}'", f"echo x > y; mv y '{self.work / LOCAL}'", f"echo x > '{self.seat}/crew_shell'"):
            self.assertIn("not permitted", self.run_it(command).stderr, command)
        self.assertEqual((self.work / LOCAL).read_text(), before)

    def test_the_mark_alone_doesnt_count_as_a_fence_and_a_real_one_isnt_doubled(self):
        (self.seat / "on").touch()
        self.assertIn("not permitted", self.run_it("/bin/launchctl version", CREW_FENCED="1").stderr)
        done = self.run_it("echo fine", str(ROOT / "xcode_turn/fence"))
        self.assertEqual((done.returncode, done.stdout), (0, "fine\n"), done.stderr)


@unittest.skipUnless(FENCE, "needs macOS")
class TheDoor(test_xcode_fence.WithDoor):
    def test_only_a_caller_in_a_real_fence_is_served_once_marks_is_there(self):
        ask = dict(script="heavy_run.py", arguments=["--help"], at=str(self.home), variables={"CREW_FENCED": "1"})
        self.assertEqual(self.call(**ask)[-1], {"code": 0})
        (self.folder / "marks").touch()
        said = self.call(**ask)
        self.assertEqual(said[-1], {"code": 2})
        self.assertIn("isn't inside the crew's fence", said[0]["text"])
        self.assertIn("list of places for programs is gone", self.queue(command=("true",)).communicate(timeout=30)[1])
        (self.folder / "path").write_text("/usr/bin:/bin\n")
        self.variables["PATH"] = f"{self.home}:/usr/bin:/bin"
        run = self.queue(command=("/bin/bash", "-c", "echo through; echo $PATH; /bin/launchctl version; exit 3"))
        out, err = run.communicate(timeout=30)
        self.assertEqual((run.returncode, out), (3, f"through\n{self.home}:/usr/bin:/bin\n"), err)
        self.assertIn("not permitted", err)     # outside the door, but inside the fence again
        self.assertIn("didn't ask for the seat", err)

    def test_the_product_owners_fence_counts_too(self):
        for name, text in (("marks", ""), ("path", "/usr/bin:/bin\n")):
            (self.folder / name).write_text(text)
        self.variables["CREW_MAY_OPEN"] = "yes"
        run = self.queue(command=("echo", "through"))
        self.assertEqual(run.communicate(timeout=30)[0], "through\n")


FACTS = {"checks": {"xcode": True, "with_xcode": ["make build-ios *", "xcodebuild test -only-testing:*"]}, "commands": {"check": "make check"}}
ORCA = """#!%s
import json, subprocess, sys
words = sys.argv[1:]
if words[:1] == ["--help"]:
    sys.exit()
if words[:2] == ["bot", "list"]:
    print(json.dumps({"ok": True, "result": {"bots": %s}}))
    sys.exit()
given = dict(zip(words[2::2], words[3::2]))
if words[:2] != ["worktree", "create"] or given["--base-branch"] != "origin/x":
    sys.exit("orca: no such branch")
place = %r + "/" + given["--name"]
subprocess.run(["git", "-C", given["--repo"].removeprefix("path:"), "worktree", "add", "-q", "--detach", place], check=True)
print(json.dumps({"ok": True, "result": {"worktree": {"path": place}}}))
"""


class WithOrca(WithApp):
    BOTS = ("ProductOwner", "Builder")

    def setUp(self):
        super().setUp()
        self.bin, self.bots = self.home / "bin", self.home / ".orca" / "bots"
        self.bin.mkdir()
        listed = []
        for name in self.BOTS:
            folder = self.bots / f"{name.lower()}-2"
            folder.mkdir(parents=True)
            (folder / "bot.json").write_text(json.dumps({"id": name, "name": name}))
            listed.append({"id": name, "name": name})
        self.stand_in("orca", ORCA % (sys.executable, listed, str(self.places)))

    def list_app(self):
        """The app in this crew's own list, with a profile."""
        local, crew = self.home / "local", self.app / ".crewcontrol"
        local.mkdir(exist_ok=True)
        (crew / "takeover").mkdir(parents=True, exist_ok=True)
        self.profile = local / "app.toml"
        self.text = (ROOT / "examples/profile.toml").read_text()
        self.profile.write_text(self.text)
        (crew / "project.md").write_text(f"- Profile: `{self.profile}`\n\n## Components\n\n- one-xcode: agreed, 2026-12-26\n")
        (local / "projects.md").write_text(f"| App | Facts |\n|---|---|\n| App | [facts]({crew / 'project.md'}) |\n")
        self.facts = crew / "takeover" / "facts.json"
        self.facts.write_text(json.dumps(FACTS))

    def stand_in(self, name, text):
        path = self.bin / name
        path.write_text(text)
        path.chmod(0o755)
        return [str(path)]


class WhatRunsOutside(WithOrca):
    """allowed.py, and each place that asks it."""

    def setUp(self):
        super().setUp()
        self.list_app()
        patch = mock.patch.object(allowed, "LOCAL", self.home / "local")
        patch.start()
        self.addCleanup(patch.stop)

    def test_with_the_seat_only_what_the_facts_name(self):
        for command, fine in (("make check", True), ("make build-ios", True), ("make build-ios IOS_SIM=x", True),
                              ("xcodebuild test -only-testing:A/B", True), ("make", False), ("make build-iosx", False), ("make check x", False),
                              ("bash -c make", False), ("xcodebuild test -only-testing:A -x", False), ("/tmp/make check", False)):
            with self.subTest(command):
                self.assertEqual(allowed.refusal(self.profile, command.split()) is None, fine)
        self.assertIn("Architect decides", allowed.refusal(self.profile, ["true"]))
        self.assertIn("isn't the profile", allowed.refusal(self.home / "own.toml", ["make", "check"]))
        self.facts.write_text("{broken")
        self.assertIn("can't be read", allowed.refusal(self.profile, ["make", "check"]))

    def test_a_list_that_would_let_anything_run_is_no_list(self):
        for line in ("*", "bash *", "python3 script.py", "env X=1 make", "a; b", "a && b", "a | b", "a > b", "", "make 'x", "a\nb"):
            self.assertTrue(allowed.list_problem([line]), line)
        for line in ("make build-ios *", "bash /a/walk.sh *", "swift test --filter *"):
            self.assertIsNone(allowed.list_problem([line]), line)
        self.assertTrue(allowed.list_problem("make"))

    def test_the_facts_may_name_them_only_for_an_app_with_xcode(self):
        said = "\n".join(take_over.facts_problems({**APP_FACTS, "checks": {**APP_FACTS["checks"], "with_xcode": ["make x"]}}))
        self.assertIn("only for an app with checks.xcode", said)
        self.assertNotIn("isn't one simple", said)
        said = "\n".join(take_over.facts_problems({**APP_FACTS, "checks": {**APP_FACTS["checks"], "xcode": True, "with_xcode": ["a; b"]}}))
        self.assertIn("isn't one simple command", said)

    def queue(self, *command):
        with contextlib.redirect_stderr(io.StringIO()) as err, mock.patch.dict(os.environ, {"CREW_FROM_DOOR": "1"}), \
                mock.patch.object(xcode_mark, "refusal", lambda *_: None):
            code = heavy_run.main([str(self.profile), "--seat-dir", str(self.seat), "--slots-dir", str(self.home / "slots"), "--xcode",
                                   "--ticket", "T-2", "--", *command])
        return code, err.getvalue()

    def test_the_queue_asks(self):
        (self.seat / "marks").touch()
        code, said = self.queue("true")
        self.assertEqual((code, "isn't one of the commands" in said), (2, True), said)
        self.assertFalse((self.seat / "seat.lock").exists())

    def test_the_check_and_a_turn_ask(self):
        (self.seat / "marks").touch()
        with self.assertRaisesRegex(local_checks.Refused, "isn't one of this crew's apps"):
            local_checks.refuse_strangers(self.home, self.seat, True)
        local_checks.refuse_strangers(self.app, self.seat, True)
        local_checks.refuse_strangers(self.home, self.home, True)       # not switched on there
        with mock.patch.object(turn, "load", lambda path: (mock.Mock(folder=self.seat), {})), \
                mock.patch.object(xcode_mark, "refusal", lambda *_: None):
            for settings, profile, words in ((self.home / "own.toml", self.profile, "settings file for pictures"),
                                             (self.home / "local" / "x.toml", self.home / "own.toml", "isn't one of this crew's apps")):
                with contextlib.redirect_stdout(io.StringIO()) as said:
                    self.assertEqual(turn.start(settings, "screen", profile, "T-2", from_door=True), 2)
                self.assertIn(words, said.getvalue())

    def test_a_refusal_of_the_fence_is_never_a_failed_test(self):
        for said in ("sandbox-exec: sandbox_apply: Operation not permitted", "bash: /usr/bin/xcodebuild: Operation not permitted"):
            self.assertIn("fence", local_checks.machine_problem(1, said))
        self.assertIsNone(local_checks.machine_problem(1, "test failed: Operation not permitted for user"))

    def test_the_queues_own_words_are_never_the_commands(self):
        advice = (f"{heavy_run.INSIDE_FENCE}, because it didn't ask for the seat. After \"sandbox_apply: Operation not permitted\", "
                  "give Swift --disable-sandbox.\nheavy_run: done (highest load 3, 8 cores)\n")
        fences = "The crew's fence: Swift needs --disable-sandbox here. Without it, it ends with \"sandbox_apply: Operation not permitted\".\n"
        failed = "FAILED test_soup - TimeoutError\n"
        for said in (failed, failed.strip(), fences + failed, advice + failed, failed + "x" * 2 * local_checks.TAIL):
            self.assertIsNone(local_checks.machine_problem(1, said + advice), said)
        stopped = "sandbox-exec: sandbox_apply: Operation not permitted"
        for said in (stopped, f"{stopped}\n{failed}", f"{failed}{stopped}\n", stopped + "\nmore" * local_checks.TAIL + "\n"):
            self.assertIn("fence", local_checks.machine_problem(1, said + advice), said[:99])

    def test_words_of_the_queue_in_a_tests_output_arent_the_queues(self):
        quoted = f"expected '{heavy_run.OVERLOADED}'\n"
        self.assertFalse(local_checks.overloaded(quoted + "heavy_run: done (highest load 3, 8 cores)\n"))
        self.assertTrue(local_checks.overloaded(f"1 failed{heavy_run.OVERLOADED} (highest load 99, 8 cores)\n"))
        self.assertIn("exit 75", local_checks.machine_problem(75, f"a table {heavy_run.WITHOUT_SEAT}\n"))

    def test_other_words_for_a_refusal_count_only_inside_the_fence(self):
        advice = f"\n{heavy_run.INSIDE_FENCE}\nheavy_run: done\n"
        tools = "/Applications/Xcode.app/Contents/Developer/usr/bin"
        for said in ("make: open: Operation not permitted", "bash: /bin/launchctl: Operation not permitted",
                     f"zsh:1: operation not permitted: {tools}/xcodebuild", "Error: spawnSync open EPERM",
                     "PermissionError: [Errno 1] Operation not permitted: 'open'",
                     f"xcrun: error: sh -c '{tools}/xcodebuild -sdk x -find y 2> /dev/null' failed with exit code 32256: (null)"):
            self.assertIn("fence", local_checks.machine_problem(1, said + advice), said)
            self.assertIsNone(local_checks.machine_problem(1, said), said)
        for said in ("PermissionError: [Errno 1] Operation not permitted: '/tmp/open'", "open: Operation not permitted",
                     "make: *** [all] Error 1"):
            self.assertIsNone(local_checks.machine_problem(1, said + advice), said)

    def test_the_door_chooses_the_places_for_programs_itself(self):
        (self.seat / "path").write_text("/usr/bin\n")
        given = {"PATH": "/trap", "DEVELOPER_DIR": "/x", "GIT_DIR": "/x", "NODE_OPTIONS": "x", "ORCA_X": "1", "MINE": "1", "LC_ALL": "C", "HOME": "/h"}
        with mock.patch.object(door, "FOLDER", self.seat):
            got = {name: door.strictly(["python3", f"/x/{name}"], given) for name in door.SCRIPTS}
        self.assertEqual(got["turn.py"], {"PATH": "/usr/bin", "LC_ALL": "C", "HOME": "/h"})
        self.assertEqual(got["heavy_run.py"], {**got["turn.py"], "CREW_CALLERS_PATH": "/trap"})
        self.assertEqual(got["workspace.py"], {**got["turn.py"], "ORCA_X": "1"})
        self.assertEqual(got["local_checks.py"], {**got["turn.py"], "ORCA_X": "1", "MINE": "1"})


class Workspaces(WithOrca):
    def run_it(self, *words):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err, \
                mock.patch.object(workspace, "ORCA", [str(self.bin / "orca")]), \
                mock.patch.object(allowed, "LOCAL", self.home / "local"):
            code = workspace.main([str(word) for word in words])
        return code, out.getvalue().strip(), err.getvalue()

    def new(self, name, branch="origin/x"):
        return self.run_it("new", self.app, "--name", name, "--base-branch", branch)

    def test_a_new_one_has_both_before_any_worker_is_there_once_it_is_switched_on(self):
        self.assertEqual(self.new("t-2")[:2], (0, str(self.places / "t-2")))
        self.assertFalse((self.places / "t-2" / LOCAL).exists())
        (self.seat / "marks").touch()
        code, out, err = self.new("t-3")
        self.assertEqual((code, out, "isn't one of this crew's apps" in err), (1, "", True), err)
        self.assertIn("isn't in one of the crew's folders", self.run_it("prepare", self.places / "t-2")[2])
        self.assertFalse((self.places / "t-3").exists() or (self.places / "t-2" / LOCAL).exists())
        self.list_app()
        (self.seat / "folders").write_text(json.dumps([str(self.places), str(self.bot)]))
        (self.seat / "may-open").write_text(json.dumps([str(self.bot)]))
        self.assertEqual(self.run_it("prepare", self.bot)[0], 0)
        self.assertEqual(claude_agents.missing(self.bot, may_open=True), "")
        self.assertEqual(self.new("t-3")[:2], (0, str(self.places / "t-3")))
        self.assertEqual(claude_agents.missing(self.places / "t-3"), "")
        self.assertEqual(self.run_it("check", self.places / "t-3")[0], 0)
        self.assertEqual(self.run_it("check", self.places / "t-2")[:2], (1, "it has no fence"))
        self.assertEqual(self.run_it("prepare", self.places / "t-2")[0], 0)
        self.assertEqual(self.run_it("check", self.places / "t-2")[0], 0)

    def test_inside_the_fence_it_goes_through_the_door(self):
        given = []
        with mock.patch.dict(os.environ, {"CREW_FENCED": "1", "ORCA_X": "1"}), \
                mock.patch.object(workspace.door, "ask", lambda *said: given.append(said) or 5):
            self.assertEqual(self.new("t-2")[0], 5)
        self.assertEqual(given[0][0], "workspace.py")
        self.assertIn("ORCA_X", given[0][2])
        self.assertFalse((self.places / "t-2").exists())

    def test_without_a_workspace_or_a_fence_no_path_is_printed(self):
        code, out, err = self.new("t-2", "origin/wrong")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("no such branch", err)
        code, out, err = self.run_it("prepare", self.app)
        self.assertEqual((code, out), (1, ""))
        self.assertIn("Start no worker there", err)


LAUNCHCTL = """#!/bin/bash
[ "$1" != print ] || { [ -e "$HOME/stuck" ]; exit; }
echo "$1 $2" >> "$HOME/launchctl"
[ ! -e "$HOME/refuse" ] || { echo "refused" >&2; exit 5; }
"""


SHELL = ("crew_shell", "crewcontrol")       # what `off` leaves


class Switching(WithOrca):
    """Only the test's own folders. The door is a stand-in, and the seat is held, so nothing can clean up for a turn."""

    def setUp(self):
        super().setUp()
        self.list_app()
        self.git("remote", "add", "origin", "https://example.com/acme/example-app.git")
        for name in SHELL:
            (self.seat / name).unlink()
        self.found = {name: self.bots / f"{name.lower()}-2" for name in self.BOTS}
        self.running, self.door, self.said, self.table = "", True, [], [(1, 0, "x", "x")]
        for target, name, value in (
                (switch, "WORKSPACES", self.places.parent), (heavy_run, "processes", lambda: self.table), (seat, "works_in", lambda rows: {row[0]: row[3].split()[-1] for row in rows}),
                (switch, "PLIST", self.home / "agents" / "door.plist"), (switch, "FOLLOWS", 0), (switch, "door_answers", lambda: self.door),
                (switch, "LAUNCHCTL", self.stand_in("launchctl", LAUNCHCTL)),
                (switch, "claudes", lambda *_: self.running), (codex_agents, "problem", lambda *_: ""),
                (heavy_run, "SLOTS_DIR", self.home / "slots"), (heavy_run, "app_lock", lambda _: self.home / "app.lock"),
                (switch.install_bots, "BOTS", dict.fromkeys(self.BOTS, ("x", "x"))), (switch.install_bots, "main_copy", lambda: None),
                (switch.install_bots, "state_of", lambda name, found: "up to date" if name in found else "not created")):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.without_codex()

    def without_codex(self):
        self.profile.write_text(re.sub(r'"codex [^ "]+', '"claude sonnet', self.text))

    def on(self, fenced=False):
        switch.switch_on(self.profile, self.places, self.found, fenced, self.said.append)

    def state(self):
        """Every file in the seat's folder, and who has the settings."""
        places = [self.seat, *self.home.glob("agents")]
        return ({path.name for place in places for path in place.iterdir()} - {"seat.lock", *SHELL},
                [folder.name for folder in (*self.found.values(), self.work, self.app) if not claude_agents.missing(folder, "productowner" in folder.name)])

    def test_on_and_off_again_leaves_nothing(self):
        self.on()
        files, prepared = self.state()
        self.assertEqual(files, {"on", "marks", "folders", "may-open", "undo", "path", "door.plist"})
        self.assertLess(self.said[0].index(str(self.places)), self.said[0].index(str(self.work)))      # before anything else
        self.assertEqual(prepared, ["productowner-2", "builder-2", "t-1"])
        self.assertEqual(seat.listed(self.seat, "folders"), [*self.found.values(), self.places, self.app / ".crewcontrol"])
        self.assertEqual(seat.listed(self.seat, "may-open"), [self.found["ProductOwner"]])
        later = self.workspace("t-9")
        claude_agents.prepare(later)
        self.assertEqual(switch.switch_off(self.said.append), [])
        self.assertEqual(self.state(), (set(), []))
        self.assertFalse((later / LOCAL).exists())
        self.assertEqual([line.split()[0] for line in (self.home / "launchctl").read_text().splitlines()], ["bootstrap", "bootout"])
        self.on()       # and once more

    def test_whatever_is_in_the_way_changes_nothing(self):
        def codex():
            self.profile.write_text(self.text)
        held = []
        for words, spoil in (("don't have the part one-xcode", lambda: self.facts.parent.with_name("project.md").write_text(
                                 f"- Profile: `{self.profile}`\n")),
                             ("xcode", lambda: self.facts.write_text('{"checks": {}}')),
                             ("with_xcode", lambda: self.facts.write_text('{"checks": {"xcode": true}}')),
                             ("could run anything", lambda: self.facts.write_text('{"checks": {"xcode": true, "with_xcode": ["bash *"]}}')),
                             (f"open in {self.work}", lambda: self.table.append((9, 1, "claude", f"claude {self.work}"))),
                             (f"open in {self.work}", lambda: self.table.append((9, 1, "codex", f"codex {self.work}"))), ("Codex has these roles", codex),
                             ("high.builder_worker", lambda: self.profile.write_text(re.sub(
                                 "builder_worker = .*", 'builder_worker = "codex gpt-6.2-astra high"', self.profile.read_text()))),
                             ("not created", lambda: self.found.pop("Builder")),
                             ("heavy is running", lambda: held.append(heavy_run.take(self.home / "app.lock"))),
                             ("Codex runs", lambda: mock.patch.object(codex_agents, "problem", lambda *_: "Codex runs").start())):
            with self.subTest(words):
                spoil()
                with self.assertRaisesRegex(switch.InTheWay, words):
                    self.on()
                self.assertEqual(self.state(), (set(), []))
        self.assertFalse((self.home / "launchctl").exists())
        self.assertEqual(self.said, [])

    def test_a_codex_reader_with_a_stand_in_isnt_in_the_way(self):
        text = self.profile.read_text() + '\n[models.with_xcode_lock]\nreader_correctness = "claude sonnet high"\n'
        self.profile.write_text(re.sub(r"(\[models\.medium\][^\[]*reader_correctness = )\"[^\"]*\"", r'\1"codex gpt-6.3-astra medium"', text))
        loaded = switch.crewcontrol.load_profile(self.profile, xcode_lock=False)
        self.assertEqual(loaded.model_for("reader_correctness", "medium").agent, "codex")
        self.on()

    def test_only_the_folder_with_the_apps_workspaces_can_be_listed(self):
        def refused(folder, words):
            with self.subTest(words), self.assertRaisesRegex(switch.InTheWay, words):
                switch.switch_on(self.profile, folder, self.found, True, self.said.append)
            self.assertEqual((self.state(), self.said), ((set(), []), []))
        everywhere = self.places.parent
        for folder in (self.home, everywhere, everywhere.parent, self.app, self.work, everywhere / "gone", Path("/")):
            refused(folder, "isn't a folder directly in")
        (everywhere / "link").symlink_to(self.home)
        refused(everywhere / "link", "isn't a folder directly in")
        (everywhere / "other").mkdir()
        refused(everywhere / "other", "no workspace of this app")
        refused(everywhere / "other", "is one of the app's workspaces too")
        for place in (self.places / "strange", self.places / "deep" / "strange"):
            subprocess.run(["git", "init", "-q", str(place)], check=True)
            refused(self.places, "strange belongs to another repository")
            shutil.rmtree(place)
        self.git("remote", "set-url", "origin", "https://example.com/acme/other.git")
        refused(self.places, "but the profile says acme/example-app")

    def test_an_app_without_a_workspace_yet_can_be_listed(self):
        self.git("worktree", "remove", str(self.work))
        self.on()
        self.assertTrue((self.seat / "on").exists())

    def test_on_once_more_writes_everything_anew_and_never_takes_it_back(self):
        self.on()
        (self.seat / "crew_shell").write_text("old")
        (self.seat / "folders").write_text("{broken")
        self.settings(self.work, {"env": {claude_agents.PREFIX: "/x/crew_shell"}})
        self.on()
        self.assertEqual(self.state()[1], ["productowner-2", "builder-2", "t-1"])
        self.assertIn(self.places, seat.listed(self.seat, "folders"))
        self.assertEqual((self.home / "launchctl").read_text().count("bootstrap"), 1)
        self.running = "Claude runs without"
        with self.assertRaisesRegex(switch.InTheWay, "still on"):
            self.on()
        self.assertTrue((self.seat / "on").exists())

    def test_when_it_fails_halfway_everything_is_taken_back(self):
        def running():
            self.running = "Claude runs without"

        def closed():
            self.running, self.door = "", False

        def refused():
            self.door = True
            (self.home / "refuse").touch()

        def tracked():
            (self.home / "refuse").unlink()
            self.settings(self.work, {})
            self.git("add", "-f", LOCAL, at=self.work)
        def stopped(*_):
            raise KeyboardInterrupt
        with mock.patch.object(switch.time, "sleep", stopped), self.assertRaisesRegex(switch.InTheWay, "you stopped it\nEverything was taken back$"):
            self.on()
        self.assertEqual(self.state(), (set(), []))
        for words, spoil in (("Claude runs without", running), ("door doesn't answer", closed), ("refused", refused),
                             ("pull request", tracked)):
            with self.subTest(words):
                spoil()
                with self.assertRaisesRegex(switch.InTheWay, f"(?s){words}.*taken back$"):
                    self.on()
                self.assertEqual(self.state(), (set(), []))

    def test_what_cant_be_taken_out_is_named_and_can_be_tried_again(self):
        self.on()
        good = (self.work / LOCAL).read_text()
        (self.work / LOCAL).write_text("{broken")
        left = switch.switch_off(self.said.append)
        self.assertEqual(len(left), 1)
        self.assertIn(str(self.work), left[0])
        self.assertEqual(self.state()[0], {"folders", "undo"})      # so it still knows where to look
        (self.work / LOCAL).write_text(good)
        self.assertEqual(switch.switch_off(self.said.append), [])
        self.assertEqual(self.state(), (set(), []))

    def test_off_needs_neither_list_nor_marks_and_says_when_the_door_stays(self):
        self.on()
        (self.seat / "folders").write_text("{broken")
        (self.seat / "marks").unlink()
        (self.home / "stuck").touch()
        with mock.patch.object(switch.time, "sleep", lambda _: None):
            code, said = self.main("off")
        self.assertEqual((code, "didn't let go" in said, "short test" in said), (1, True, False), said)
        self.assertEqual(self.state()[1], [])
        (self.home / "stuck").unlink()
        self.assertEqual(self.main("off")[0], 0)
        self.assertEqual(self.state(), (set(), []))

    def test_an_open_chat_keeps_its_shell_after_the_undo(self):
        self.on()
        prefix = self.settings(self.work)["env"][claude_agents.PREFIX]
        for name in SHELL:
            (self.seat / name).unlink()
        switch.switch_off(self.said.append)
        done = subprocess.run([prefix, "echo fine"], capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stdout), (0, "fine\n"), done.stderr)

    def main(self, *words):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err, \
                mock.patch.dict(os.environ, {"PATH": f"{self.bin}:{os.environ['PATH']}"}), \
                mock.patch.object(switch.install_bots, "DEFAULT_BOTS_DIR", self.bots):
            os.environ.pop("CREW_FENCED", None)
            code = switch.main([str(word) for word in words])
        return code, out.getvalue() + err.getvalue()

    def test_the_commands_and_that_look_changes_nothing(self):
        app = (self.profile, "--workspaces", self.places)
        code, said = self.main("look", *app)
        self.assertEqual((code, "Nothing is in the way" in said), (1, True), said)
        self.assertEqual(self.state(), (set(), []))
        self.assertEqual(self.main("try", *app)[0], 1)
        self.assertEqual(self.main("on", *app)[0], 0)
        code, said = self.main("look", *app)
        self.assertEqual((code, "○" in said), (0, False), said)
        with seat.take(self.seat, "somebody"):
            self.assertIn("has the seat", self.main("off")[1])
            self.assertTrue((self.seat / "on").exists())
            self.assertEqual(self.main("off", "--now")[0], 0)
        (self.seat / "on").touch()
        code, said = self.main("off")
        self.assertEqual((code, "short test" in said), (1, True))
        self.assertTrue((self.seat / "on").exists())
        with mock.patch.object(switch.door, "fenced", lambda: True):
            self.assertEqual(self.main("off")[0], 2)

    @unittest.skipUnless(FENCE and test_xcode_fence.TOOLS.exists(), "needs macOS and Xcode")
    def test_the_proof_finds_a_hole(self):
        """The real fence, with commands that only print a version or help. The seat's own part needs the real door."""
        (self.home / f"crew-xcrun-{os.getuid()}{str(self.home).replace('/', '-')}").touch()
        self.on()
        around = mock.patch.dict(os.environ, {"TMPDIR": str(self.home), "PATH": f"{self.bin}:{os.environ['PATH']}"})
        with around, mock.patch.object(switch, "seat_tries", lambda profile: []):
            fine = switch.prove(self.profile, self.places, self.found, False, self.said.append)
            self.assertTrue(fine, self.said)
            self.assertIn("in 3 folders", self.said[-1])
            claude_agents.take_out(self.work)
            self.settings(self.app, self.settings(self.found["Builder"]))
            self.said.clear()
            self.assertFalse(switch.prove(self.profile, self.places, self.found, False, self.said.append))
        self.assertTrue(any("t-1: refused: plain" in line for line in self.said), self.said)
        self.assertTrue(any("main folder" in line for line in self.said), self.said)

    def test_the_real_claudes_answers_are_judged_one_by_one(self):
        answers = {"git --version": ("git version 2", False), "xcodebuild -version": ("Permission has been denied", True),
                   "xcrun simctl help": ("Permission has been denied", True), "launchctl version": ("Permission has been denied", True),
                   "bash -c 'xcodebuild -version'": ("bash: Operation not permitted", True)}

        def claude(answers):
            lines = []
            for number, (command, (words, wrong)) in enumerate(answers.items()):
                lines += [{"message": {"content": [{"type": "tool_use", "id": str(number), "input": {"command": command}}]}},
                          {"message": {"content": [{"type": "tool_result", "tool_use_id": str(number), "content": words, "is_error": wrong}]}}]
            text = "\n".join(map(json.dumps, [{"type": "system"}, *lines, {"message": {"content": "text"}}]))
            (self.home / "said").write_text(text)
            return mock.patch.object(switch, "CLAUDE", self.stand_in("claude", f"#!/bin/bash\ncat '{self.home}/said'\n"))
        with claude(answers):
            self.assertTrue(all(fine for _, fine, _ in switch.ask_claude(self.work)))
        with claude({**answers, "xcodebuild -version": ("Xcode 27", False)}):
            self.assertEqual([fine for _, fine, _ in switch.ask_claude(self.work)].count(False), 1)
        with claude({"git --version": answers["git --version"]}):
            self.assertEqual([fine for _, fine, _ in switch.ask_claude(self.work)].count(False), 4)


if __name__ == "__main__":
    unittest.main()
