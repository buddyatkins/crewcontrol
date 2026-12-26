import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import crewcontrol  # noqa: E402
import install_bots  # noqa: E402
import setup_crew  # noqa: E402
import this_computer  # noqa: E402

CONTACT = install_bots.CONTACT
WAS = f"{install_bots.OLD_PURPOSES[0]}\n\nAn earlier version.\n"
WANTED = install_bots.CREW["orca"]
REAL_MAIN_COPY = install_bots.main_copy     # the tests may run in a temporary copy themselves


def answer(result):
    return json.dumps({"id": "x", "ok": True, "result": result, "_meta": {"runtimeId": "r"}})


def refusal(code):
    return json.dumps({"id": "x", "ok": False, "error": {"code": code, "message": "secret@example.com"}})


def status(version=WANTED):
    return answer({"app": {"running": True}, "runtime": {"state": "ready", "reachable": True, "appVersion": version}})


STOPPED = answer({"app": {"running": False}, "runtime": {"state": "stopped", "reachable": False}})
NO_ACCOUNTS = {"claude": {"accounts": []}, "codex": {"accounts": []}, "rateLimits": {}}
GH_SAYS = """cat <<'END'
github.com
  Logged in to github.com account secret-user (keyring)
  - Token scopes: {}
END"""
TEAM = {"id": "t", "name": "Secret team", "key": "APP", "workspace": {"id": "w1", "name": "Secret space"}}


class SetupCrewTest(unittest.TestCase):
    """A fake orca, gh, claude, codex and git are all that's on PATH."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        here = Path(self.tmp.name).resolve()
        self.bin, self.bots, self.local = here / "bin", here / "bots", here / "local"
        self.bin.mkdir()
        self.app = here / "Orca.app"
        for patch in (mock.patch.dict(os.environ, {"PATH": str(self.bin), "SHELL": str(self.bin / "shell"), "ORCA_CLI_COMMAND": ""}),
                      mock.patch.object(crewcontrol, "on_a_mac", lambda: True),     # OnAPc has the rest
                      mock.patch.object(setup_crew, "ORCA_APPS", (self.app,)),
                      mock.patch.object(install_bots, "main_copy", lambda: None),
                      mock.patch.object(setup_crew.update, "repository", lambda: None),     # test_automatic_updates has it
                      mock.patch.object(setup_crew, "CLAUDE_HOME", here / "home" / "claude"),
                      mock.patch.object(install_bots, "PERSONAL_BLOCKS", here / "none.json")):
            patch.start()
            self.addCleanup(patch.stop)
        self.names = []
        self.orca = {"--version": WANTED, "status": status(), "bot list": None, "account": answer(NO_ACCOUNTS),
                     "linear": (refusal("linear_not_connected"), 1),
                     "automations": answer({"automations": [], "items": []})}
        self.fake("git", 'echo "Someone"')
        self.fake("gh", GH_SAYS.format("'gist', 'repo', 'workflow'"))
        self.fake("python3", "echo 3.12")
        self.fake("shell", f"echo Welcome; echo '{self.bin}/python3'; echo crew-end")
        self.fake("claude", """echo '{"loggedIn": true, "email": "secret@example.com"}'""")
        self.fake("codex", 'echo "Logged in using ChatGPT" >&2')

    def fake(self, name, body):
        path = self.bin / name
        path.write_text(f"#!/bin/sh\nPATH=/bin:/usr/bin\n{body}\n")
        path.chmod(0o755)

    def fake_orca(self):
        cases = []
        for number, (words, said) in enumerate(self.orca.items()):
            if said is None:
                said = answer({"bots": [{"id": n, "name": n, "agent": "claude", "paused": False, "linked": [],
                                         "specialty": "", "chats": {"count": 0, "home": False}} for n in self.names],
                               "unreachable": []})
            text, code = said if isinstance(said, tuple) else (said, 0)
            file = self.bin / f"answer{number}"
            file.write_text(text)
            cases.append(f'"{words}"*) cat "{file}"; exit {code};;')
        self.fake("orca", 'case "$*" in\n' + "\n".join(cases) + "\nesac\nexit 9")

    def make(self, *names, soul=WAS):
        for name in names:
            folder = self.bots / name.lower()
            folder.mkdir(parents=True)
            (folder / "bot.json").write_text(json.dumps({"id": name, "name": name, "agent": "claude"}))
            (folder / "SOUL.md").write_text(soul)
            self.names.append(name)

    def app_row(self, name, profile):
        """An app in the project list, with its facts file and its profile."""
        facts, settings = self.local / f"{name} facts.md", self.local / f"{name}.toml"
        settings.write_text(profile)
        facts.write_text(f"# {name}\n\n- Project: x\n- Profile: {settings}\n")
        path = self.local / "projects.md"
        text = path.read_text() if path.exists() else "# Projects\n\n| Project | What it is | Facts |\n|---|---|---|\n"
        path.write_text(f"{text}| {name} | this \\| that | {facts} |\n")

    def run_it(self, *argv, orca=True):
        if orca:
            self.fake_orca()
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = setup_crew.main(["--bots-dir", str(self.bots), "--local", str(self.local), *argv])
        return code, out.getvalue(), err.getvalue()

    def facts(self, *argv, **options):
        code, out, _err = self.run_it("--json", *argv, **options)
        data = json.loads(out)
        self.assertEqual(code, 0 if data["ready"] else 1)
        for step in data["steps"]:
            self.assertEqual(set(step), {"id", "title", "state", "who", "do"})
            self.assertIn(step["state"], ("done", "todo", "optional", "blocked"))
            self.assertIn(step["who"], ("you", "agent"))
            if step["state"] in ("todo", "optional"):
                self.assertTrue(step["do"], step)
        if not data["ready"]:       # never stuck: there is always something to do
            self.assertIn(data["next"], [step["id"] for step in data["steps"] if step["state"] == "todo"])
        return data, {step["id"]: step for step in data["steps"]}

    # ---- the way through, from nothing to ready

    def test_an_empty_orca_asks_for_the_first_bot(self):
        data, steps = self.facts()
        self.assertEqual(data["next"], "contact")
        self.assertEqual(steps["contact"]["who"], "you")
        self.assertIn(f"Name: {CONTACT}\nIdentity, exactly this: {install_bots.purpose('product-owner')}\n", steps["contact"]["do"])
        self.assertIn("press Create.", steps["contact"]["do"])
        self.assertEqual([steps[name]["state"] for name in ("crew", "souls", "models")], ["blocked"] * 3)
        self.assertEqual(steps["linear"]["title"], "Linear isn't connected")
        self.assertFalse(self.bots.exists())

    def test_the_whole_way(self):
        self.make(CONTACT)
        self.assertEqual(self.facts()[0]["next"], "souls")      # the agent's part goes first
        data, steps = self.facts("--yes")
        self.assertEqual(data["next"], "crew")
        self.assertEqual(steps["souls"]["state"], "blocked")
        self.make(*[name for name in install_bots.BOTS if name != CONTACT])
        data, steps = self.facts()
        self.assertEqual((data["next"], steps["crew"]["state"]), ("souls", "done"))
        data, _steps = self.facts("--yes")
        self.assertTrue(data["ready"])
        self.assertEqual(data["next"], "projects")
        self.local.mkdir()
        self.app_row("Some app", (ROOT / "examples" / "profile.toml").read_text())
        data, steps = self.facts()
        self.assertTrue(data["ready"])
        self.assertIsNone(data["next"])
        self.assertEqual(steps["projects"]["title"], "1 app set up")
        code, out, _err = self.run_it()
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("The crew is ready"))
        self.assertEqual(out.count("Next step ·"), 1)

    def test_the_prompt_works_without_a_soul(self):
        self.make(CONTACT)
        _data, steps = self.facts("--yes")
        prompt = steps["crew"]["do"]
        self.assertIn(str(ROOT / "scripts" / "install_bots.py"), prompt)
        self.assertNotIn("<", prompt)
        line = next(line for line in prompt.splitlines() if line.endswith(" plan"))
        done = subprocess.run(["/bin/sh", "-c", line], capture_output=True, text=True, cwd="/", env={"PATH": "/bin"})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.count("\norca bot create --offer"), len(install_bots.BOTS) - 1)
        self.assertIn(f"# {CONTACT}: already exists", done.stdout)

    def test_without_yes_nothing_changes(self):
        self.make(*install_bots.BOTS)
        before = {path: path.read_bytes() for path in self.bots.rglob("*") if path.is_file()}
        self.run_it()
        self.run_it("--json")
        self.assertEqual({path: path.read_bytes() for path in self.bots.rglob("*") if path.is_file()}, before)
        self.assertFalse(self.local.exists())

    def test_yes_keeps_the_old_soul_and_json_stays_clean(self):
        self.make(CONTACT)
        _code, out, err = self.run_it("--yes", "--json")
        json.loads(out)
        self.assertIn(f"{CONTACT}: has the latest instructions", err)
        self.assertNotIn("not created", err)
        folder = self.bots / CONTACT.lower()
        self.assertEqual(next(folder.glob("SOUL.md.bak-*")).read_text(), WAS)
        self.assertIn(str(ROOT), (folder / "SOUL.md").read_text())

    # ---- Orca

    def test_orca_missing(self):
        data, steps = self.facts(orca=False)
        self.assertEqual((data["next"], steps["orca"]["title"]), ("orca", "Orca isn't installed"))
        self.assertEqual(steps["contact"]["state"], "blocked")
        self.assertIn("couldn't check", steps["linear"]["title"])

    def test_orca_command_only_inside_the_app(self):
        self.fake_orca()
        inside = self.app / "Contents" / "Resources" / "bin"
        inside.mkdir(parents=True)
        (self.bin / "orca").rename(inside / "orca")
        _data, steps = self.facts(orca=False)
        self.assertIn("isn't switched on", steps["orca"]["title"])
        self.assertIn("Settings > General", steps["orca"]["do"])

    def test_orca_stopped_answers_with_exit_code_0(self):
        stopped = refusal("runtime_unavailable"), 1
        self.orca |= {"status": STOPPED, "bot list": stopped, "account": stopped, "linear": stopped}
        self.make(*install_bots.BOTS)
        run = self.facts("--yes")
        self.assertEqual((run[0]["next"], run[1]["orca"]["do"]), ("orca", "orca open"))
        self.assertIn("couldn't check", run[1]["contact"]["title"])
        self.assertIn("couldn't check", run[1]["crew"]["title"])
        self.assertIn("couldn't check", run[1]["linear"]["title"])

    def test_versions_compare_as_numbers(self):
        for one, other, expected in (("1.4.99", "1.4.316", True), ("1.10.0", "1.9.9", False), ("2.0", "1.4.316", False),
                                     ("1.4", "1.4.0", False), ("1.4.316", "1.4.316", False), ("1.4.315", "1.4.316", True)):
            self.assertEqual(setup_crew.older(setup_crew.version_of(one), setup_crew.version_of(other)), expected, one)
        self.orca["status"] = status("1.4.99")
        _data, steps = self.facts()
        self.assertIn("1.4.99 is too old", steps["orca"]["title"])
        self.assertEqual(steps["orca"]["state"], "todo")

    def test_an_unknown_version_is_never_fine(self):
        self.orca |= {"status": status("dev"), "--version": "dev"}
        _data, steps = self.facts()
        self.assertEqual(steps["orca"]["state"], "todo")
        self.assertIn("Couldn't check its version", steps["orca"]["title"])

    def test_bots_switched_off(self):
        self.orca["bot list"] = refusal("bots_disabled"), 1
        data, steps = self.facts()
        self.assertEqual(data["next"], "contact")
        self.assertIn("Enable bots", steps["contact"]["do"])

    def test_a_name_that_is_nearly_right(self):
        self.make("Product Owner")
        _data, steps = self.facts()
        self.assertIn(f'Rename "Product Owner" to exactly {CONTACT}.', steps["names"]["do"])
        self.assertEqual(steps["contact"]["state"], "blocked")
        self.assertNotIn("already have", steps["names"]["title"])

    def test_a_folder_left_behind_by_a_deleted_bot_doesnt_count(self):
        self.make(*install_bots.BOTS)
        self.names.remove("Monitor")
        _data, steps = self.facts("--yes")
        self.assertIn("Still missing: Monitor", steps["crew"]["title"])

    def test_bots_in_another_folder(self):
        self.names += list(install_bots.BOTS)
        data, steps = self.facts()
        self.assertEqual(data["next"], "crew")
        self.assertIn("--bots-dir", steps["crew"]["do"])

    def test_no_answer_about_the_bots(self):
        self.make(*install_bots.BOTS)
        self.orca["bot list"] = "oops", 1
        data, steps = self.facts("--yes")
        self.assertFalse(data["ready"])
        self.assertIn("couldn't check", steps["crew"]["title"])

    def test_a_bot_on_another_agent_is_shown_but_isnt_a_fault(self):
        self.make(*install_bots.BOTS)
        self.orca["bot list"] = answer({"bots": [{"id": name, "name": name, "agent": "codex" if name == "Builder" else "claude"}
                                                 for name in install_bots.BOTS], "unreachable": []})
        data, steps = self.facts("--yes")
        self.assertTrue(data["ready"])
        self.assertIn("default: Builder", steps["models"]["title"])
        self.assertIn("--bot Builder --agent claude", steps["models"]["do"])

    def test_no_circles_while_orca_doesnt_list_its_bots(self):
        self.make(*install_bots.BOTS)       # with old instructions, so there is something to install
        for said, following in ((refusal("bots_disabled"), "contact"), ("oops", "contact")):
            self.orca["bot list"] = said, 1
            data, steps = self.facts("--yes")
            self.assertEqual((data["next"], steps["souls"]["state"]), (following, "blocked"))
            self.assertNotIn("--yes", steps[following]["do"])
        self.orca |= {"status": "oops", "bot list": ("oops", 1)}
        data, steps = self.facts()
        self.assertEqual((data["next"], steps["orca"]["who"], steps["souls"]["state"]), ("orca", "you", "blocked"))

    # ---- sign-ins

    def test_github(self):
        self.fake("gh", 'echo "You are not logged into any GitHub hosts." >&2; exit 1')
        self.assertEqual(self.facts()[1]["github"]["title"], "Not signed in to GitHub")
        # What gh says without internet, too.
        self.fake("gh", 'echo "X Failed to log in to github.com account secret-user. The token is invalid." >&2; exit 1')
        self.assertIn("couldn't check", self.facts()[1]["github"]["title"])
        self.fake("gh", 'case "$*" in *--active*) echo "unknown flag: --active" >&2; exit 1;; esac\n'
                  + GH_SAYS.format("'repo', 'workflow'"))
        self.assertEqual(self.facts()[1]["github"]["state"], "done")
        (self.bin / "gh").unlink()
        step = self.facts()[1]["github"]
        self.assertIn("isn't installed", step["title"])
        for words in ("_macOS_universal.pkg", "GitHub.com, HTTPS, Yes, Login with a web browser"):
            self.assertIn(words, step["do"])

    def test_github_permission_to_add_checks(self):
        self.fake("gh", GH_SAYS.format("'gist', 'repo'"))
        step = self.facts()[1]["github"]
        self.assertEqual(step["state"], "todo")
        self.assertIn("gh auth refresh -h github.com -s workflow", step["do"])
        for scopes in ("none", ""):     # another kind of sign-in doesn't list them
            self.fake("gh", GH_SAYS.format(scopes))
            step = self.facts()[1]["github"]
            self.assertEqual(step["state"], "optional")
            self.assertIn("Couldn't check", step["title"])

    # ---- Python, the one the bots use

    def test_python_too_old_for_the_bots(self):
        self.make(*install_bots.BOTS)
        self.facts("--yes")
        self.assertTrue(self.facts()[0]["ready"])
        self.fake("python3", "echo 3.9")
        data, steps = self.facts()
        self.assertEqual((data["ready"], data["next"], steps["python"]["who"]), (False, "python", "you"))
        self.assertIn("3.9, which is too old", steps["python"]["title"])
        self.assertIn("https://www.python.org/downloads/macos/", steps["python"]["do"])
        self.fake("python3", "exit 1")
        self.assertIn("couldn't check", self.facts()[1]["python"]["title"])
        (self.bin / "python3").unlink()
        self.fake("shell", "echo crew-end")
        self.assertIn("can't find Python", self.facts()[1]["python"]["title"])

    def test_python_in_the_chats_orca_starts_later(self):
        (self.bin / "old").mkdir()
        self.fake("old/python3", "echo 3.9")
        self.fake("shell", f"echo '{self.bin}/old/python3'; echo crew-end")
        self.assertEqual(self.facts()[1]["python"]["state"], "todo")
        for body in ("exit 1", "echo 'alias python3=python3.12'; echo crew-end"):
            self.fake("shell", body)
            step = self.facts()[1]["python"]
            self.assertEqual(step["state"], "done")
            self.assertIn("Couldn't check whether new chats", step["title"])

    def test_python_installed_but_orca_not_reopened(self):
        (self.bin / "new").mkdir()
        self.fake("new/python3", "echo 3.14")
        self.fake("python3", "echo 3.9")
        self.fake("shell", f"echo '{self.bin}/new/python3'; echo crew-end")
        step = self.facts()[1]["python"]
        self.assertEqual(step["state"], "todo")
        self.assertIn("Python 3.14 is installed, but Orca", step["title"])
        self.assertNotIn("Download", step["do"])

    # ---- names that are taken

    def test_somebody_elses_bot_is_left_alone(self):
        mine = "# Designer\n\nDraws posters.\n\nAlways use blue.\n"
        self.make(CONTACT)
        self.make("Designer", soul=mine)
        _code, out, _err = self.run_it("--yes")
        self.assertIn("Designer: left alone", out)
        soul = self.bots / "designer" / "SOUL.md"
        self.assertEqual(soul.read_text(), mine)
        self.assertFalse((self.bots / "designer" / ".claude").exists())
        data, steps = self.facts()
        self.assertEqual((data["next"], steps["names"]["who"]), ("names", "you"))
        self.assertIn('"Designer"', steps["names"]["title"])
        self.assertIn("./setup --yes --replace Designer", steps["names"]["do"])
        self.assertNotIn("Designer", steps["crew"]["title"])
        data, steps = self.facts("--yes", "--replace", "Designer")
        self.assertNotIn("names", steps)
        self.assertNotEqual(soul.read_text(), mine)
        self.assertEqual(next(soul.parent.glob("SOUL.md.bak-*")).read_text(), mine)

    def test_a_contact_with_another_identity_is_never_replaced_without_a_yes(self):
        for number, mine in enumerate(("Runs my shop.\n", "# ProductOwner\n\nMy helper.\n\n## How I work\n\n- I ask.\n")):
            with self.subTest(mine):
                if number:
                    shutil.rmtree(self.bots)
                    self.names.clear()
                self.make(CONTACT, soul=mine)
                data, steps = self.facts("--yes")
                self.assertEqual((self.bots / CONTACT.lower() / "SOUL.md").read_text(), mine)
                self.assertEqual((data["next"], steps["names"]["who"]), ("names", "you"))
                self.assertIn("If you just made it for the crew", steps["names"]["do"])
                self.assertIn(f"./setup --yes --replace {CONTACT}", steps["names"]["do"])
                self.assertEqual(self.facts("--yes", "--replace", CONTACT)[0]["next"], "crew")

    def test_replace_with_nothing_to_replace_says_so_and_carries_on(self):
        self.make(CONTACT)
        _code, out, _err = self.run_it("--yes", "--replace", "Designer", "--replace", CONTACT)
        self.assertIn("Designer: nothing to replace, because there is no bot with that name", out)
        self.assertIn(f"{CONTACT}: nothing to replace, because it's the crew's own bot already", out)
        self.assertIn(f"{CONTACT}: has the latest instructions", out)

    def test_replace_needs_yes(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stop:
            setup_crew.main(["--replace", "Designer"])
        self.assertEqual(stop.exception.code, 2)

    def test_the_same_name_in_lower_case(self):
        self.make(CONTACT)
        self.make("designer", soul="Draws posters.\n\nAlways use blue.\n")
        self.make("monitor")
        data, steps = self.facts("--yes")
        self.assertEqual(data["next"], "names")
        self.assertIn('Rename your own bot "designer" to something else.', steps["names"]["do"])
        self.assertIn('Rename "monitor" to exactly Monitor.', steps["names"]["do"])
        self.assertIn('you already have: "designer". The name of a crew bot', steps["names"]["title"])
        self.assertNotIn("Monitor", steps["crew"]["title"])

    def test_a_leftover_folder_never_wins_over_the_live_bot(self):
        self.make(*install_bots.BOTS)
        old = self.bots / "zz-old"
        old.mkdir()
        (old / "bot.json").write_text(json.dumps({"id": "gone", "name": "Monitor"}))
        (old / "SOUL.md").write_text(WAS)
        _code, out, _err = self.run_it("--yes")
        self.assertIn(f"{old}: left alone", out)
        self.assertEqual((old / "SOUL.md").read_text(), WAS)
        self.assertTrue(self.facts()[0]["ready"])

    # ---- apps and their regular checks

    def test_an_app_with_a_mistake_in_its_settings(self):
        self.make(*install_bots.BOTS)
        self.local.mkdir()
        self.app_row("Good app", (ROOT / "examples" / "profile.toml").read_text())
        self.app_row("Bad app", "nonsense = 1\n")
        data, steps = self.facts("--yes")
        self.assertEqual((data["ready"], data["next"], steps["projects"]["who"]), (False, "projects", "agent"))
        self.assertIn("Bad app", steps["projects"]["title"])
        self.assertNotIn("Good app", steps["projects"]["title"])
        self.assertIn(str(self.local / "Bad app.toml"), steps["projects"]["do"])
        (self.local / "Bad app facts.md").unlink()
        step = self.facts()[1]["projects"]
        self.assertIn("isn't there", step["do"])
        self.assertEqual(step["title"], "The crew can't find the files of Bad app")

    def automation(self, number, folder, script="roll_call.py"):
        command = f"/usr/bin/python3 '{folder}/scripts/{script}' '{folder}/.local/app.toml' /app/ledger.jsonl --stalled"
        return {"id": f"id{number}", "name": f"app-check-{number}", "precheck": {"command": command}, "enabled": True}

    def test_automatic_updates(self):
        self.make(*install_bots.BOTS)
        self.run_it("--yes")
        self.assertNotIn("updates", self.facts()[1])
        with mock.patch.object(setup_crew.update, "repository", lambda: "someone/crew"):
            data, steps = self.facts()
            self.assertEqual((data["ready"], data["next"], steps["updates"]["who"]), (False, "updates", "agent"))
            self.assertIn("orca automations create --name crewcontrol-updates", steps["updates"]["do"])
            ours = self.automation(1, ROOT, "update.py")
            self.orca["automations"] = answer({"automations": [ours | {"enabled": True}]})
            data, steps = self.facts()
            self.assertEqual((data["ready"], steps["updates"]["state"]), (True, "done"))
            self.orca["automations"] = answer({"automations": [ours | {"enabled": False}]})
            data, steps = self.facts()
            self.assertEqual((data["ready"], steps["updates"]["state"]), (True, "optional"))
            self.orca["automations"] = "", 1
            self.assertNotIn("updates", self.facts()[1])

    def test_automations_of_another_folder(self):
        self.make(*install_bots.BOTS)
        other = Path(self.tmp.name).resolve() / "other copy"
        other.mkdir()
        others = [{"id": "x", "name": "own", "precheck": None}, {"id": "y", "name": "own 2", "precheck": {"command": "a 'b"}}]
        self.orca["automations"] = answer({"automations": [*others, self.automation(1, ROOT)]})
        data, steps = self.facts("--yes")
        self.assertTrue(data["ready"])
        self.assertEqual(steps["automations"]["state"], "done")
        self.orca["automations"] = answer({"automations": [*others, self.automation(1, ROOT), self.automation(2, other),
                                                           self.automation(3, "/gone", "review_waiting.py")]})
        data, steps = self.facts()
        self.assertEqual((data["next"], steps["automations"]["who"]), ("automations", "agent"))
        self.assertIn(f"{other}, /gone (gone)", steps["automations"]["title"])
        self.assertIn("app-check-3: orca automations remove id3", steps["automations"]["do"])
        self.assertNotIn("id1", steps["automations"]["do"])
        self.orca["automations"] = "", 1
        self.assertIn("couldn't check", self.facts()[1]["automations"]["title"])

    def test_after_a_move_the_app_goes_before_its_regular_checks(self):
        self.make(*install_bots.BOTS)
        old = Path(self.tmp.name).resolve() / "old"
        self.orca["automations"] = answer({"automations": [self.automation(1, old)]})
        self.local.mkdir()
        profile = (ROOT / "examples" / "profile.toml").read_text()
        self.app_row("Some app", profile)
        facts = self.local / "Some app facts.md"
        right = facts.read_text()
        facts.write_text(right.replace(str(self.local), str(old / ".local")))
        for still_there in (False, True):       # moved, or copied
            if still_there:
                (old / ".local").mkdir(parents=True)
                (old / ".local" / "Some app.toml").write_text(profile)
            data, steps = self.facts("--yes")
            self.assertEqual((data["next"], steps["automations"]["state"]), ("projects", "blocked"))
            self.assertIn(f"still points to {old}", steps["projects"]["do"])
            self.assertEqual(steps["projects"]["title"], "CrewControl was moved, and Some app still points to the old folder")
            self.assertLess(list(steps).index("projects"), list(steps).index("automations"))
        facts.write_text(right)
        data, steps = self.facts()
        self.assertEqual((data["next"], steps["automations"]["state"]), ("automations", "todo"))

    def test_a_folder_that_gets_cleaned_up(self):
        for place in ("/private/tmp/crew", "/private/var/folders/x/crew", str(Path.home().resolve() / "Downloads" / "crew"),
                      str(Path.home().resolve() / ".Trash" / "crew")):
            with mock.patch.object(setup_crew, "ROOT", Path(place)):
                self.assertEqual(setup_crew.folder_step().state, "optional", place)
        with mock.patch.object(setup_crew, "ROOT", Path("/private/tmpfiles/crew")):
            self.assertEqual(setup_crew.folder_step().state, "done")

    def test_titles_have_no_inside_words(self):
        self.make(CONTACT)
        self.make("Designer", soul="Draws.\n\nBlue.\n")
        _code, out, _err = self.run_it("--yes")
        for word in ("soul", "block list", "profile", "ledger"):
            self.assertNotIn(word, out.lower())

    def test_claude(self):
        signed_out = """echo '{"loggedIn": false}'; exit 1"""
        self.fake("claude", signed_out)
        self.assertEqual(self.facts()[1]["claude"]["title"], "Not signed in to Claude")
        self.orca["account"] = answer({**NO_ACCOUNTS, "claude": {"accounts": [{"id": "a"}]}})
        self.assertEqual(self.facts()[1]["claude"]["state"], "done")
        self.orca["account"] = answer(NO_ACCOUNTS)
        self.fake("claude", "exit 1")
        self.assertEqual(self.facts()[1]["claude"]["state"], "todo")
        self.assertIn("couldn't check", self.facts()[1]["claude"]["title"])
        self.orca["account"] = answer({**NO_ACCOUNTS, "rateLimits": {"claude": {"status": "ok"}}})
        self.assertEqual(self.facts()[1]["claude"]["state"], "done")

    def test_claude_is_there_but_not_on_the_path(self):
        (self.bin / "claude").rename(self.bin / "elsewhere")
        self.assertEqual(self.facts()[1]["claude"]["title"], "Claude Code isn't installed")
        setup_crew.CLAUDE_HOME.parent.mkdir()
        (self.bin / "elsewhere").rename(setup_crew.CLAUDE_HOME)
        step = self.facts()[1]["claude"]
        self.assertEqual(step["state"], "todo")
        self.assertNotIn("install.sh", step["do"])
        self.assertIn("~/.local/bin", step["do"])
        self.fake("shell", f"echo '{self.bin}/python3'; echo '{setup_crew.CLAUDE_HOME}'; echo crew-end")
        self.assertIn("Close Orca and open it again", self.facts()[1]["claude"]["do"])

    def test_the_path_line_goes_in_the_file_the_shell_reads(self):
        home = Path(self.tmp.name)
        with mock.patch.dict(os.environ, {"HOME": str(home), "SHELL": "/bin/zsh"}):
            line = """echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc"""
            self.assertIn(line, setup_crew.path_fix())
            self.assertIn(line, (ROOT / "SETUP.md").read_text())
            os.environ["SHELL"] = "/bin/bash"
            self.assertIn(">> ~/.bash_profile ", setup_crew.path_fix())
            (home / ".profile").touch()
            self.assertIn(">> ~/.profile ", setup_crew.path_fix())
            os.environ["SHELL"] = "/opt/homebrew/bin/fish"
            self.assertNotIn(">>", setup_crew.path_fix())

    def test_codex_is_optional(self):
        self.make(*install_bots.BOTS)
        for body, words in (('echo "Not logged in" >&2; exit 1', "Not signed in"), ("exit 3", "couldn't check")):
            self.fake("codex", body)
            data, steps = self.facts("--yes")
            self.assertTrue(data["ready"])
            self.assertIn(words, steps["codex"]["title"])
            self.assertNotIn("--no-codex", steps["codex"]["do"])

    def test_git(self):
        self.fake("git", "exit 1")
        data, steps = self.facts()
        self.assertEqual((steps["git"]["state"], steps["git-name"]["state"]), ("done", "optional"))
        (self.bin / "git").unlink()
        self.assertEqual(self.facts()[1]["git"]["state"], "todo")

    def test_an_app_without_its_linear_workspace_isnt_set_up(self):
        example = (ROOT / "examples" / "profile.toml").read_text() + '\n[linear]\nteam = "APP"\n'
        self.local.mkdir(exist_ok=True)
        self.app_row("Half app", example)
        self.assertEqual(setup_crew.project_step(self.local).state, "done")     # paused: still being set up
        self.app_row("Stuck app", example.replace("paused = true", "paused = false", 1))
        step = setup_crew.project_step(self.local)
        self.assertEqual((step.state, step.who), ("todo", "agent"))
        self.assertIn("can't work on Stuck app,", step.title)
        self.assertIn("no Linear workspace", step.do)

    def test_linear(self):
        self.orca["linear"] = answer({"teams": [TEAM, {**TEAM, "id": "u"}], "meta": {"workspaceErrors": []}})
        self.assertEqual(self.facts()[1]["linear"]["title"], "Linear is connected: 1 workspace")
        self.orca["linear"] = refusal("linear_timeout"), 1
        self.assertIn("couldn't check", self.facts()[1]["linear"]["title"])

    # ---- the rest

    def test_a_slow_answer_doesnt_hold_everything_up(self):
        for name in ("gh", "claude", "codex"):
            self.fake(name, "sleep 20 & sleep 20")      # the one in the background keeps the output open
        start = time.monotonic()
        with mock.patch.object(install_bots, "CHECK_SECONDS", 1):
            _data, steps = self.facts()
        self.assertLess(time.monotonic() - start, 6)
        for name in ("github", "claude", "codex"):
            self.assertIn("couldn't check", steps[name]["title"])

    def test_no_account_names(self):
        self.make(*install_bots.BOTS)
        self.orca["linear"] = answer({"teams": [TEAM], "meta": {}})
        self.orca["account"] = answer({**NO_ACCOUNTS, "claude": {"accounts": [{"email": "secret@example.com"}]}})
        for flags in ([], ["--json"], ["--yes"]):
            _code, out, err = self.run_it(*flags)
            self.assertNotIn("secret", (out + err).lower())

    def test_unreadable_settings(self):
        self.make(*install_bots.BOTS)
        settings = self.bots / "builder" / ".claude" / "settings.json"
        settings.parent.mkdir()
        settings.write_text("{")
        data, steps = self.facts("--yes")
        self.assertEqual(data["next"], "souls")
        self.assertIn(str(settings), steps["souls"]["do"])

    def test_a_mistake_in_the_own_block_list_is_an_error(self):
        self.make(CONTACT)
        install_bots.PERSONAL_BLOCKS.write_text("{")
        for flags in ([], ["--yes"]):
            code, _out, err = self.run_it(*flags)
            self.assertEqual(code, 2)
            self.assertIn("should look like", err)

    def test_a_temporary_copy_never_gets_into_the_real_bots(self):
        self.make(CONTACT)
        with mock.patch.object(install_bots, "main_copy", lambda: Path("/main")), \
                mock.patch.object(install_bots, "DEFAULT_BOTS_DIR", self.bots):
            data, steps = self.facts("--yes")
        self.assertEqual((data["next"], steps["folder"]["do"]), ("folder", "cd /main && ./setup"))
        self.assertEqual((self.bots / CONTACT.lower() / "SOUL.md").read_text(), WAS)

    def test_it_knows_a_temporary_copy(self):
        folder = Path(self.tmp.name) / "copy"
        folder.mkdir()
        with mock.patch.object(install_bots, "ROOT", folder):
            self.assertIsNone(REAL_MAIN_COPY())
            (folder / ".git").write_text("gitdir: /main/.git/worktrees/copy\n")
            self.assertEqual(REAL_MAIN_COPY(), Path("/main"))
            (folder / ".git").write_text("gitdir: ../.git/modules/copy\n")
            self.assertIsNone(REAL_MAIN_COPY())


class OnAPc(SetupCrewTest):
    """Ubuntu inside Windows. Everything a Mac's crew can do has to work there too, with other advice."""
    ADVICE = re.compile(r"xcode|macos|\bmac\b|a terminal|zsh|\.pkg|General > Command", re.IGNORECASE)

    def setUp(self):
        super().setUp()
        for patch in (mock.patch.object(crewcontrol, "on_a_mac", lambda: False),
                      mock.patch.dict(os.environ, {"WSL_DISTRO_NAME": "Ubuntu"})):
            patch.start()
            self.addCleanup(patch.stop)

    # What only a Mac has
    test_orca_missing = test_orca_command_only_inside_the_app = test_the_path_line_goes_in_the_file_the_shell_reads = None
    test_git = test_orca_stopped_answers_with_exit_code_0 = None
    test_claude_is_there_but_not_on_the_path = None
    test_github = test_python_too_old_for_the_bots = None      # these two name Apple's downloads

    def test_nothing_is_there_yet_and_no_advice_is_for_a_mac(self):
        for name in ("git", "gh", "python3", "claude", "codex"):
            (self.bin / name).unlink()
        self.fake("shell", "echo crew-end")
        _data, steps = self.facts(orca=False)
        for name in ("python", "orca", "git", "github", "claude"):
            self.assertEqual((steps[name]["state"], steps[name]["who"]), ("todo", "you"), name)
        for name, package in (("python", "python3"), ("git", "git"), ("github", "gh")):
            self.assertIn(f"sudo apt update && sudo apt install -y {package} ", steps[name]["do"])
        self.assertIn("chat in Orca", steps["orca"]["do"])
        for step in steps.values():
            self.assertNotRegex(f"{step['title']} {step['do']}", self.ADVICE)

    def test_nobody_is_signed_in(self):
        self.fake("gh", 'echo "You are not logged into any GitHub hosts." >&2; exit 1')
        self.fake("claude", """echo '{"loggedIn": false}'; exit 1""")
        self.fake("codex", 'echo "Not logged in" >&2; exit 1')
        self.fake("git", "exit 1")
        _data, steps = self.facts()
        self.assertIn("https://github.com/login/device", steps["github"]["do"])
        self.assertEqual(steps["git-name"]["state"], "todo")       # Ubuntu's git saves nothing without a name
        for step in steps.values():
            self.assertNotRegex(f"{step['title']} {step['do']}", self.ADVICE)

    def test_ubuntus_own_git_and_python_count(self):
        with mock.patch.object(this_computer.shutil, "which", lambda name, path=None: f"/usr/bin/{name}"), \
                mock.patch.object(setup_crew, "ask", lambda command, env=None: (0, "3.12", "")):
            self.assertTrue(setup_crew.has_git())
            self.assertEqual(setup_crew.python_here(), (3, 12))

    def test_orca_closed(self):
        self.orca |= {"status": STOPPED}
        self.assertIn("Open Orca in Windows", self.facts()[1]["orca"]["do"])

    def test_orca_says_where_its_command_is(self):
        self.fake_orca()
        (self.bin / "own").mkdir()
        own = (self.bin / "orca").rename(self.bin / "own" / "orca")
        self.assertIsNone(this_computer.orca())
        with mock.patch.dict(os.environ, {"ORCA_CLI_COMMAND": str(own)}):
            self.assertEqual(self.facts(orca=False)[1]["orca"]["state"], "done")
        with mock.patch.dict(os.environ, {"ORCA_CLI_COMMAND": "orca-ide"}):
            self.assertIsNone(this_computer.orca())

    def test_the_screen_reader_and_the_programs_of_windows_dont_count(self):
        seen = []
        with mock.patch.dict(os.environ, {"PATH": f"/mnt/c/Tools:/usr/bin:{self.bin}:/mnt/data:/bin"}), \
                mock.patch.object(this_computer.shutil, "which", lambda _name, path: seen.append(path)):
            this_computer.which("orca")
            this_computer.which("claude")
        self.assertEqual(seen, [f"{self.bin}:/mnt/data", f"/usr/bin:{self.bin}:/mnt/data:/bin"])
        self.fake("shell", f"echo '{self.bin}/python3'; echo /mnt/c/npm/claude; echo crew-end")
        self.assertIs(setup_crew.new_chats()["claude"], False)

    def test_a_folder_on_a_windows_drive(self):
        with mock.patch.object(setup_crew, "ROOT", Path("/mnt/c/Users/x/crewcontrol")):
            step = setup_crew.folder_step()
            self.assertEqual((step.state, step.who), ("todo", "you"))
            self.assertIn("Windows drive", step.title)
            with mock.patch.object(crewcontrol, "on_a_mac", lambda: True):
                self.assertEqual(setup_crew.folder_step().state, "done")
        with mock.patch.object(setup_crew, "ROOT", Path("/mnt/data/crewcontrol")):
            self.assertEqual(setup_crew.folder_step().state, "done")

    def test_the_path_line_goes_in_ubuntus_file(self):
        for shell, file in (("", ".bashrc"), ("/bin/bash", ".bashrc"), ("/usr/bin/zsh", ".zshrc")):
            with mock.patch.dict(os.environ, {"SHELL": shell}):
                self.assertIn(f">> ~/{file} ", setup_crew.path_fix())

    def test_a_restart_that_really_reaches_ubuntu(self):
        self.fake("shell", "echo crew-end")
        (self.bin / "claude").unlink()
        setup_crew.CLAUDE_HOME.parent.mkdir()
        setup_crew.CLAUDE_HOME.write_text("#!/bin/sh\n")
        not_found = self.facts()[1]["claude"]["do"]
        self.fake("shell", f"echo '{self.bin}/python3'; echo '{setup_crew.CLAUDE_HOME}'; echo crew-end")
        not_used = self.facts()[1]["claude"]["do"]
        for said in (not_found, not_used):
            self.assertIn("wsl --terminate Ubuntu ", said)
            self.assertLess(said.index("stops everything"), said.index("wsl --terminate"))      # the warning goes first
            self.assertIn("wrap up", said)
            self.assertNotIn("lose Orca and open it again", said)
        with mock.patch.dict(os.environ, {"WSL_DISTRO_NAME": "Ubuntu-24.04"}):
            self.assertIn("wsl --terminate Ubuntu-24.04 ", setup_crew.path_fix())

    def test_orca_may_have_to_be_connected_to_ubuntu(self):
        self.orca |= {"status": STOPPED}
        self.assertIn("Settings > Remote Orca servers and press Start or Connect", self.facts()[1]["orca"]["do"])

    def test_every_bot_is_made_in_ubuntu(self):
        def steps():
            by_hand = self.facts()[1]["contact"]["do"]
            self.make(CONTACT)
            cards = self.facts()[1]["crew"]["do"]
            shutil.rmtree(self.bots)
            self.names.clear()
            return by_hand, *cards.split("\n\n", 1)       # what the person reads, and what the bot gets

        for said in steps():
            self.assertIn("choose Ubuntu", said)
            self.assertIn("can't be moved afterwards", said)
            self.assertLess(said.index("choose Ubuntu"), said.index("press Create"))
            self.assertNotIn("{", said)
        with mock.patch.object(crewcontrol, "on_a_mac", lambda: True):
            for said in steps():
                self.assertNotIn("Ubuntu", said)
                self.assertNotIn("{", said)

    def test_it_knows_windows_by_its_kernel(self):
        kernel = Path(self.tmp.name) / "osrelease"
        with mock.patch.dict(os.environ):
            del os.environ["WSL_DISTRO_NAME"]
            for text, expected in (("5.15.1-microsoft-standard-WSL2\n", True), ("6.8.0-45-generic\n", False)):
                kernel.write_text(text)
                self.assertEqual(this_computer.in_wsl(kernel), expected)
            self.assertFalse(this_computer.in_wsl(kernel / "none"))


class LineEndings(unittest.TestCase):
    def test_scripts_keep_theirs_and_pictures_are_left_alone(self):
        rules = (ROOT / ".gitattributes").read_text().splitlines()
        self.assertIn("* text=auto eol=lf", rules)
        self.assertIn("*.png binary", rules)
        for script in ("setup", "crew-view"):
            self.assertNotIn(b"\r", (ROOT / script).read_bytes())


class LauncherTest(unittest.TestCase):
    """The bash part, run by the Mac's own bash, with only the Pythons a test puts there."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.here = Path(self.tmp.name).resolve() / "a folder"
        self.bin = self.here / "bin"
        self.bin.mkdir(parents=True)
        text, count = re.subn(r'(for folder in "").*(; do)', r"\1\2", (ROOT / "setup").read_text())
        self.assertEqual(count, 1)      # leave out this computer's own folders
        self.launcher = self.here / "setup"
        self.launcher.write_text(text)
        (self.here / "scripts").mkdir()
        (self.here / "scripts" / "setup_crew.py").write_text(
            "import sys\nprint(sys.argv[1:])\nsys.exit(int(sys.argv[1]))\n")

    def run_it(self, *argv, **env):
        # In Ubuntu /bin has a Python too, so only the test's own folder counts.
        return subprocess.run(["/bin/bash", str(self.launcher), *argv], capture_output=True, text=True, cwd="/",
                              env={"PATH": str(self.bin), "HOME": str(self.here), **env})

    def python(self, name, body):
        (self.bin / name).write_text(f"#!/bin/sh\n{body}\n")
        (self.bin / name).chmod(0o755)

    def test_it_can_run_and_bash_can_read_it(self):
        self.assertTrue(os.access(ROOT / "setup", os.X_OK))
        self.assertEqual(subprocess.run(["/bin/bash", "-n", str(ROOT / "setup")]).returncode, 0)

    @unittest.skipUnless(Path("/usr/bin/dirname").exists(), "needs dirname")
    def test_only_an_old_python(self):
        os.symlink("/usr/bin/dirname", self.bin / "dirname")
        for prepare in (lambda: None, lambda: self.python("python3", "exit 1"), lambda: self.python("python3.12", "exit 127")):
            prepare()
            done = self.run_it()
            self.assertEqual((done.returncode, done.stderr), (1, ""))
            self.assertIn("\nNext step · You · ", done.stdout)
            self.assertTrue(done.stdout.endswith(f"\n\n{setup_crew.get_python()}\n"), done.stdout)
            done = self.run_it("--yes", "--json")
            self.assertEqual((done.returncode, done.stderr), (1, ""))
            data = json.loads(done.stdout)
            self.assertEqual((data["ready"], data["next"], len(data["steps"])), (False, "python", 1))
            self.assertEqual(set(data["steps"][0]), {"id", "title", "state", "who", "do"})
            self.assertEqual(data["steps"][0]["do"], setup_crew.get_python())

    @unittest.skipUnless(Path("/usr/bin/dirname").exists(), "needs dirname")
    def test_the_advice_fits_the_system(self):
        os.symlink("/usr/bin/dirname", self.bin / "dirname")
        for system, mac in (("darwin25", True), ("linux-gnu", False)):
            done = self.run_it("--json", OSTYPE=system)
            with mock.patch.object(crewcontrol, "on_a_mac", lambda: mac):
                self.assertEqual(json.loads(done.stdout)["steps"][0]["do"], setup_crew.get_python())

    @unittest.skipUnless(Path("/usr/bin/dirname").exists(), "needs dirname")
    def test_windows_itself_gets_one_sentence(self):
        os.symlink("/usr/bin/dirname", self.bin / "dirname")
        text = (ROOT / "crew-view").read_text()
        for script in (self.launcher.read_text(), text):
            self.launcher.write_text(script)
            done = self.run_it(OSTYPE="msys")
            self.assertEqual((done.returncode, done.stdout, done.stderr.count("\n")), (2, "", 1))
            self.assertIn("WSL", done.stderr)

    @unittest.skipUnless(Path("/usr/bin/dirname").exists(), "needs dirname")
    def test_it_goes_past_the_old_one_and_passes_everything_on(self):
        os.symlink("/usr/bin/dirname", self.bin / "dirname")
        self.python("python3", "exit 1")
        self.python("python3.13", f'exec "{sys.executable}" "$@"')
        done = self.run_it("1", "two words", "--yes")
        self.assertEqual((done.returncode, done.stdout.strip()), (1, "['1', 'two words', '--yes']"), done.stderr)


if __name__ == "__main__":
    unittest.main()
