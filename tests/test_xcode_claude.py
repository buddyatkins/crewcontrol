"""The fence and the block rules of the crew's Claude agents, with stand-ins for Claude, Orca and launchctl (D-084)."""

import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import test_xcode_fence
from tests.test_xcode_seat import PROFILE, ROOT

sys.path[:0] = [str(ROOT / "takeover")]
import claude_agents  # noqa: E402
import codex_agents  # noqa: E402
import heavy_run  # noqa: E402
import local_checks  # noqa: E402
import seat  # noqa: E402
import switch  # noqa: E402
import workspace  # noqa: E402
import xcode_mark  # noqa: E402
import turn  # noqa: E402

FENCE = Path("/usr/bin/sandbox-exec").exists()
LOCAL = ".claude/settings.local.json"
RULE = claude_agents.rules()[0]


class WithApp(unittest.TestCase):
    """An app with one workspace beside it, and a bot's folder. Its own home folder."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.seat = self.home / ".crewcontrol" / "xcode"
        self.app, self.places, self.bot = self.home / "app", self.home / "places", self.home / "bot"
        for one in (self.seat, self.app, self.places, self.bot):
            one.mkdir(parents=True)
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
            self.assertEqual(said["env"], {claude_agents.PREFIX: str(ROOT / "xcode_turn/crew_shell")})
        self.assertEqual(self.git("status", "--porcelain", at=self.work), "")
        self.assertFalse((self.app / LOCAL).exists())
        self.assertIn("no fence", claude_agents.missing(self.app))

    def test_what_was_there_stays_and_comes_back(self):
        before = {"env": {"MINE": "1"}, "permissions": {"allow": ["Bash(ls)"], "deny": ["Bash(rm *)"]}, "model": "x"}
        self.settings(self.work, before)
        claude_agents.prepare(self.work)
        claude_agents.prepare(self.work)
        self.assertEqual(self.settings(self.work)["permissions"]["deny"], ["Bash(rm *)", *claude_agents.rules()])
        self.assertEqual(self.settings(self.work)["env"]["MINE"], "1")
        self.assertTrue(claude_agents.take_out(self.work))
        self.assertEqual(self.settings(self.work), before)
        self.assertFalse(claude_agents.take_out(self.work))
        claude_agents.prepare(self.bot)
        claude_agents.take_out(self.bot)
        self.assertEqual(list(self.bot.iterdir()), [])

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
        with self.assertRaisesRegex(claude_agents.CantPrepare, "space"):
            claude_agents.prepare(self.work, root="/a folder")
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

    def test_every_gap_is_named(self):
        claude_agents.prepare(self.work)
        good = self.settings(self.work)
        self.settings(self.work, {**good, "permissions": {"deny": claude_agents.rules()[1:]}})
        self.assertIn("lacks 1 ", claude_agents.missing(self.work))
        self.settings(self.work, {**good, "env": {claude_agents.PREFIX: "/other/crew_shell"}})
        self.assertIn("no fence", claude_agents.missing(self.work))
        self.settings(self.work, {**good, "env": {**good["env"], claude_agents.MAY_OPEN: "yes"}})
        self.assertIn("gap", claude_agents.missing(self.work))
        self.assertEqual(claude_agents.missing(self.work, may_open=True), "")
        self.settings(self.work, good)
        self.settings(self.app, {"env": {claude_agents.PREFIX: "/their/own"}})      # Claude lets this one win
        self.assertIn("overrules", claude_agents.missing(self.work))
        self.settings(self.app, {"env": {claude_agents.MAY_OPEN: "yes"}})
        self.assertIn("gap", claude_agents.missing(self.work))
        self.settings(self.app, {"env": {"OTHER": "x"}, "permissions": {"allow": ["Bash(ls)"]}})
        self.assertEqual(claude_agents.missing(self.work), "")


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
        self.assertIn("another program", self.problem((self.work, 'claude --settings {"env":{"CLAUDE_CODE_SHELL_PREFIX":""}}')))
        self.assertEqual(self.problem((self.work, "claude")), "")

    def test_only_a_listed_folder_may_open_programs(self):
        claude_agents.prepare(self.bot, may_open=True)
        self.assertIn("gap", self.problem((self.bot, "claude")))
        self.assertEqual(self.problem((self.bot, "claude"), may_open=[self.bot]), "")

    def test_claude_is_known_by_each_of_its_names(self):
        for command, known in (("claude", True), ("/a/bin/claude -p x", True), ("/a/claude/versions/2.1.355 --x", True),
                               ("node /a/bin/claude", True), ("node /a/@anthropic-ai/claude-code/cli.js -p", True),
                               ("vim claude", False), ("node /a/server.js /claude", False), ("/a/claude-notes", False), ("", False)):
            self.assertEqual(claude_agents.is_claude((1, 0, "x", command)), known, command)

    def test_the_seat_looks_only_once_the_crew_works_this_way(self):
        (self.seat / "may-open").write_text(json.dumps([str(self.bot)]))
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
    def run_it(self, command, *before, **variables):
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
        run = self.queue(command=("echo", "through"))
        self.assertEqual(run.communicate(timeout=30)[0], "through\n")
        self.assertEqual(run.returncode, 0)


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

    def stand_in(self, name, text):
        path = self.bin / name
        path.write_text(text)
        path.chmod(0o755)
        return [str(path)]


class Workspaces(WithOrca):
    def run_it(self, *words):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err, \
                mock.patch.object(workspace, "ORCA", [str(self.bin / "orca")]), \
                mock.patch.object(workspace, "SWITCH", self.seat / "marks"):
            code = workspace.main([str(word) for word in words])
        return code, out.getvalue().strip(), err.getvalue()

    def new(self, name, branch="origin/x"):
        return self.run_it("new", self.app, "--name", name, "--base-branch", branch)

    def test_a_new_one_has_both_before_any_worker_is_there_once_it_is_switched_on(self):
        self.assertEqual(self.new("t-2")[:2], (0, str(self.places / "t-2")))
        self.assertFalse((self.places / "t-2" / LOCAL).exists())
        (self.seat / "marks").touch()
        self.assertEqual(self.new("t-3")[:2], (0, str(self.places / "t-3")))
        self.assertEqual(claude_agents.missing(self.places / "t-3"), "")
        self.assertEqual(self.run_it("check", self.places / "t-3")[0], 0)
        self.assertEqual(self.run_it("check", self.places / "t-2")[:2], (1, "it has no fence"))
        self.assertEqual(self.run_it("prepare", self.places / "t-2")[0], 0)
        self.assertEqual(self.run_it("check", self.places / "t-2")[0], 0)

    def test_without_a_workspace_or_a_fence_no_path_is_printed(self):
        code, out, err = self.new("t-2", "origin/wrong")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("no such branch", err)
        code, out, err = self.run_it("prepare", self.app)
        self.assertEqual((code, out), (1, ""))
        self.assertIn("Start no worker there", err)


LAUNCHCTL = """#!/bin/bash
echo "$1 $2" >> "$HOME/launchctl"
[ ! -e "$HOME/refuse" ] || { echo "refused" >&2; exit 5; }
"""


class Switching(WithOrca):
    """Only the test's own folders. The door is a stand-in, and the seat is held, so nothing can clean up for a turn."""

    def setUp(self):
        super().setUp()
        self.local = self.home / "local"
        self.local.mkdir()
        self.profile = self.local / "app.toml"
        self.text = (ROOT / "examples/profile.toml").read_text()
        self.profile.write_text(self.text)
        crew = self.app / ".crewcontrol"
        (crew / "takeover").mkdir(parents=True)
        (crew / "project.md").write_text(f"- Profile: `{self.profile}`\n")
        (self.local / "projects.md").write_text(f"| App | Facts |\n|---|---|\n| App | [facts]({crew / 'project.md'}) |\n")
        self.facts = crew / "takeover" / "facts.json"
        self.facts.write_text('{"checks": {"xcode": true}}')
        self.found = {name: self.bots / f"{name.lower()}-2" for name in self.BOTS}
        self.running, self.door, self.said = "", True, []
        for target, name, value in (
                (seat, "FOLDER", self.seat), (switch, "PLIST", self.home / "agents" / "door.plist"), (switch, "FOLLOWS", 0), (switch, "door_answers", lambda: self.door),
                (switch, "LAUNCHCTL", self.stand_in("launchctl", LAUNCHCTL)),
                (switch, "claudes", lambda *_: self.running), (codex_agents, "problem", lambda *_: ""),
                (heavy_run, "SLOTS_DIR", self.home / "slots"), (heavy_run, "app_lock", lambda _: self.home / "app.lock"),
                (switch.install_bots, "BOTS", dict.fromkeys(self.BOTS, ("x", "x"))), (switch.install_bots, "main_copy", lambda: None),
                (switch.install_bots, "state_of", lambda name, found: "up to date" if name in found else "not created")):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        home = mock.patch.dict(os.environ, {"HOME": str(self.home)})
        home.start()
        self.addCleanup(home.stop)
        self.without_codex()

    def without_codex(self):
        self.profile.write_text(self.text.replace("codex gpt-6.2-astra", "claude sonnet"))

    def on(self, fenced=False):
        switch.switch_on(self.profile, self.places, self.found, fenced, self.said.append)

    def state(self):
        """Every file in the seat's folder, and who has the settings."""
        places = [self.seat, *self.home.glob("agents")]
        return ({path.name for place in places for path in place.iterdir()} - {"seat.lock"},
                [folder.name for folder in (*self.found.values(), self.work, self.app) if not claude_agents.missing(folder, "productowner" in folder.name)])

    def test_on_and_off_again_leaves_nothing(self):
        self.on()
        files, prepared = self.state()
        self.assertEqual(files, {"on", "marks", "folders", "may-open", "door.plist"})
        self.assertEqual(prepared, ["productowner-2", "builder-2", "t-1"])
        self.assertEqual(seat.listed(self.seat, "folders"), [*self.found.values(), self.places, self.app / ".crewcontrol"])
        self.assertEqual(seat.listed(self.seat, "may-open"), [self.found["ProductOwner"]])
        with self.assertRaisesRegex(switch.InTheWay, "on already"):
            self.on()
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
        for words, spoil in (("xcode", lambda: self.facts.write_text('{"checks": {}}')), ("Codex has these roles", codex),
                             ("builder_workers.large", lambda: self.profile.write_text(re.sub(
                                 "large = .*", 'large = "codex gpt-6.2-astra high"', self.profile.read_text()))),
                             ("not created", lambda: self.found.pop("Builder")),
                             ("heavy is running", lambda: held.append(heavy_run.take(self.home / "app.lock"))),
                             ("Codex runs", lambda: mock.patch.object(codex_agents, "problem", lambda *_: "Codex runs").start())):
            with self.subTest(words):
                spoil()
                with self.assertRaisesRegex(switch.InTheWay, words):
                    self.on()
                self.assertEqual(self.state(), (set(), []))
        self.assertFalse((self.home / "launchctl").exists())
        with self.assertRaisesRegex(switch.InTheWay, "main folder"):
            switch.switch_on(self.profile, self.home, self.found, True, self.said.append)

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
        for words, spoil in (("Claude runs without", running), ("door doesn't open", closed), ("refused", refused),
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
        self.assertEqual(self.state()[0], {"folders"})      # so it still knows where to look
        (self.work / LOCAL).write_text(good)
        self.assertEqual(switch.switch_off(self.said.append), [])
        self.assertEqual(self.state(), (set(), []))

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
