import contextlib
import io
import json
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import crewcontrol  # noqa: E402
import install_bots  # noqa: E402
import ledger  # noqa: E402


def was(word):
    """An earlier soul of the crew's own."""
    return f"{install_bots.OLD_PURPOSES[0]}\n\n{word}\n"


PROFILE = str(ROOT / "examples" / "profile.toml")


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = install_bots.main(list(argv))
    return code, out.getvalue()


class InstallBotsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bots = Path(self.tmp.name) / "bots"
        self.bots.mkdir()
        # This computer's own block list mustn't change what the tests see.
        self.personal = Path(self.tmp.name) / "blocked-actions.json"
        patch = mock.patch.object(install_bots, "PERSONAL_BLOCKS", self.personal)
        patch.start()
        self.addCleanup(patch.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def make_bot(self, name, soul=None):
        folder = self.bots / name.lower()
        folder.mkdir()
        (folder / "bot.json").write_text(json.dumps({"id": name, "name": name}))
        if soul is not None:
            (folder / "SOUL.md").write_text(soul)
        return folder

    def test_every_soul_exists_and_has_a_purpose_line(self):
        for folder, _role in install_bots.BOTS.values():
            self.assertTrue(install_bots.purpose(folder))

    def test_plan_prints_one_offer_per_missing_bot(self):
        self.make_bot("Designer")
        code, out = run("--bots-dir", str(self.bots), "plan", PROFILE)
        self.assertEqual(code, 0)
        self.assertEqual(out.count("orca bot create --offer"), len(install_bots.BOTS) - 1)
        self.assertIn("Designer: already exists", out)
        self.assertIn("--name ProjectManager", out)
        self.assertIn("--model claude-opus-5-6 --effort high", out)

    def test_install_is_dry_run_without_yes(self):
        folder = self.make_bot("Architect", was("placeholder"))
        code, out = run("--bots-dir", str(self.bots), "install")
        self.assertEqual(code, 1)  # other bots still missing
        self.assertIn("Architect: would install", out)
        self.assertEqual((folder / "SOUL.md").read_text(), was("placeholder"))

    def test_install_backs_up_and_check_passes(self):
        folders = {name: self.make_bot(name, was("old")) for name in install_bots.BOTS}
        code, _ = run("--bots-dir", str(self.bots), "install", "--yes")
        self.assertEqual(code, 0)
        backups = list(folders["Reviewer"].glob("SOUL.md.bak-*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(), was("old"))
        code, out = run("--bots-dir", str(self.bots), "check")
        self.assertEqual(code, 0)
        self.assertEqual(out.count("up to date"), len(install_bots.BOTS))

    def test_second_install_same_day_keeps_the_first_backup(self):
        folder = self.make_bot("Builder", was("original"))
        run("--bots-dir", str(self.bots), "install", "--yes")
        (folder / "SOUL.md").write_text(was("edited"))
        run("--bots-dir", str(self.bots), "install", "--yes")
        backups = {b.read_text() for b in folder.glob("SOUL.md.bak-*")}
        self.assertEqual(backups, {was("original"), was("edited")})

    def test_install_blocks_actions_and_keeps_other_settings(self):
        folders = {name: self.make_bot(name, was("old")) for name in install_bots.BOTS}
        settings = folders["Builder"] / ".claude" / "settings.json"
        settings.parent.mkdir()
        settings.write_text(json.dumps({"model": "opus", "permissions": {"deny": ["Bash(x)"], "allow": ["Bash(y)"]}}))
        run("--bots-dir", str(self.bots), "install", "--yes")
        saved = json.loads(settings.read_text())
        self.assertEqual(saved["model"], "opus")
        self.assertEqual(saved["permissions"]["allow"], ["Bash(y)"])
        self.assertEqual(saved["permissions"]["deny"][0], "Bash(x)")
        self.assertIn("Bash(gh pr merge *)", saved["permissions"]["deny"])
        release = json.loads((folders["Release"] / ".claude" / "settings.json").read_text())["permissions"]["deny"]
        self.assertNotIn("Bash(gh pr merge *)", release)
        self.assertIn("Bash(gh repo delete*)", release)

    def test_every_bot_gets_the_chat_limits_and_rereads_its_soul(self):
        folders = {name: self.make_bot(name, was("old")) for name in install_bots.BOTS}
        saved = {name: folder / ".claude" / "settings.json" for name, folder in folders.items()}
        for name, mine in (
                ("Builder", {"autoCompactWindow": 100_000, "bashOutputMaxChars": 8_000}),
                ("Release", {"autoCompactWindow": 400_000, "bashOutputMaxChars": 30_000})):
            saved[name].parent.mkdir()
            other = {"matcher": "startup", "hooks": [{"type": "command", "command": "echo mine"}]}
            saved[name].write_text(json.dumps({**mine, "hooks": {"SessionStart": [other], "Stop": []}}))
        run("--bots-dir", str(self.bots), "install", "--yes")
        read = {name: json.loads(path.read_text()) for name, path in saved.items()}
        for key, ours, lower in (("autoCompactWindow", 180_000, 100_000), ("bashOutputMaxChars", 12_000, 8_000)):
            self.assertEqual({name: s.get(key) for name, s in read.items()},
                             dict.fromkeys(install_bots.BOTS, ours) | {"Builder": lower})
        for name, settings in read.items():
            hook = settings["hooks"]["SessionStart"][-1]
            self.assertEqual(hook["matcher"], "compact")
            said = subprocess.run(["/bin/sh", "-c", hook["hooks"][0]["command"]], capture_output=True, text=True).stdout
            self.assertIn(str(folders[name] / "SOUL.md"), said)
        self.assertEqual(len(read["Builder"]["hooks"]["SessionStart"]), 2)
        self.assertIn("Stop", read["Builder"]["hooks"])
        old = json.loads(saved["Monitor"].read_text())             # an older note of ours is replaced, not doubled
        old["autoCompactWindow"] = 120_000                        # and so is our older limit
        old["hooks"]["SessionStart"][0]["hooks"][0]["command"] = "echo 'CrewControl: old note'"
        saved["Monitor"].write_text(json.dumps(old))
        run("--bots-dir", str(self.bots), "install", "--yes")
        self.assertEqual(json.loads(saved["Monitor"].read_text()), read["Monitor"])
        before = {name: path.read_text() for name, path in saved.items()}
        run("--bots-dir", str(self.bots), "install", "--yes")      # a second time changes nothing
        self.assertEqual({name: path.read_text() for name, path in saved.items()}, before)

    def test_check_notices_missing_chat_settings(self):
        folder = self.make_bot("Monitor", was("old"))
        run("--bots-dir", str(self.bots), "install", "--yes")
        path = folder / ".claude" / "settings.json"
        whole = json.loads(path.read_text())
        for key in ("autoCompactWindow", "bashOutputMaxChars"):
            path.write_text(json.dumps({name: value for name, value in whole.items() if name != key}))
            self.assertIn("Monitor: chat settings missing", run("--bots-dir", str(self.bots), "check")[1], key)

    def test_check_notices_a_missing_block_list(self):
        folder = self.make_bot("Builder", was("old"))
        run("--bots-dir", str(self.bots), "install", "--yes")
        (folder / ".claude" / "settings.json").unlink()
        _, out = run("--bots-dir", str(self.bots), "check")
        self.assertIn("Builder: block list missing", out)

    def test_block_rules_avoid_the_trailing_colon_star_trap(self):
        # A rule ending in ":*" is read as a plain prefix, so it wouldn't match in the middle.
        for rule in install_bots.blocked_actions():
            self.assertFalse(rule.endswith(":*)"), rule)

    def test_check_reports_missing_and_changed(self):
        self.make_bot("Builder", was("changed"))
        code, out = run("--bots-dir", str(self.bots), "check")
        self.assertEqual(code, 1)
        self.assertIn("Builder: differs from repo", out)
        self.assertIn("Designer: not created", out)

    def test_plan_needs_no_profile_and_starts_with_the_contact(self):
        code, out = run("--bots-dir", str(self.bots), "plan")
        self.assertEqual(code, 0)
        offers = [shlex.split(line) for line in out.splitlines() if line.startswith("orca bot create --offer")]
        self.assertEqual([offer[offer.index("--name") + 1] for offer in offers], list(install_bots.BOTS))
        self.assertEqual(next(iter(install_bots.BOTS)), install_bots.CONTACT)

    def test_the_contact_comes_first_wherever_it_is_in_the_file(self):
        path = Path(self.tmp.name) / "crew.toml"
        path.write_text('contact = "B"\n[[bot]]\nname = "A"\n[[bot]]\nname = "B"\n[[bot]]\nname = "C"\n')
        self.assertEqual([bot["name"] for bot in install_bots.load_crew(path)["bot"]], ["B", "A", "C"])

    def test_the_soul_gets_the_real_folder_and_check_compares_with_that(self):
        folder = self.make_bot("ProductOwner", was("old"))
        run("--bots-dir", str(self.bots), "install", "--yes")
        text = (folder / "SOUL.md").read_text()
        self.assertIn(f"`{install_bots.main_copy() or ROOT}`", text)
        self.assertNotIn("{{", text)
        self.assertIn("ProductOwner: up to date", run("--bots-dir", str(self.bots), "check")[1])
        with mock.patch.object(install_bots, "ROOT", ROOT / "moved"), \
                mock.patch.object(install_bots, "main_copy", lambda: None), \
                mock.patch.object(install_bots, "soul_path", lambda name: ROOT / "bots" / name / "SOUL.md"), \
                mock.patch.object(install_bots, "blocked_actions", lambda name=None: []):
            self.assertIn("ProductOwner: differs from repo", run("--bots-dir", str(self.bots), "check")[1])

    def test_this_computers_own_block_list_is_added_for_bots_and_projects(self):
        self.personal.write_text('{"every_bot": ["Edit(//private/**)"]}')
        folder = self.make_bot("Release")
        run("--bots-dir", str(self.bots), "install", "--yes")
        self.assertIn("Edit(//private/**)", json.loads((folder / ".claude" / "settings.json").read_text())["permissions"]["deny"])
        self.assertIn("Edit(//private/**)", install_bots.blocked_actions())

    def test_a_mistake_in_the_own_block_list_stops_the_install(self):
        folder = self.make_bot("Release", was("old"))
        for text in ("{", "[]", "{}", '{"every_bot": "Edit(x)"}', '{"every_bot": [1]}'):
            self.personal.write_text(text)
            with contextlib.redirect_stderr(io.StringIO()) as err:
                code, _ = run("--bots-dir", str(self.bots), "install", "--yes")
            self.assertEqual(code, 2, text)
            self.assertIn("should look like", err.getvalue())
        self.assertEqual((folder / "SOUL.md").read_text(), was("old"))

    def test_unreadable_settings_are_left_alone_and_dont_stop_the_others(self):
        broken, fine = self.make_bot("Builder", was("old")), self.make_bot("Monitor", was("old"))
        (broken / ".claude").mkdir()
        for text in ("{ not json", "[]"):
            (broken / ".claude" / "settings.json").write_text(text)
            code, out = run("--bots-dir", str(self.bots), "install", "--yes")
            self.assertEqual(code, 1)
            self.assertIn("can't be read", out)
            self.assertEqual((broken / ".claude" / "settings.json").read_text(), text)
        self.assertNotEqual((fine / "SOUL.md").read_text(), was("old"))

    def test_a_bot_that_isnt_ours_is_left_alone_unless_asked(self):
        mine = "You are a poster designer.\n\nAlways use blue.\n"
        folder = self.make_bot("Designer", mine)
        code, out = run("--bots-dir", str(self.bots), "install", "--yes")
        self.assertEqual(code, 1)
        self.assertIn("Designer: left alone", out)
        self.assertEqual((folder / "SOUL.md").read_text(), mine)
        self.assertFalse((folder / ".claude").exists())
        self.assertIn("Designer: has instructions of its own", run("--bots-dir", str(self.bots), "check")[1])
        run("--bots-dir", str(self.bots), "install", "--yes", "--replace", "Designer")
        self.assertIn("Designer: up to date", run("--bots-dir", str(self.bots), "check")[1])
        self.assertEqual(next(folder.glob("SOUL.md.bak-*")).read_text(), mine)

    def test_replace_with_nothing_to_replace_says_so_and_carries_on(self):
        folder = self.make_bot("Monitor", was("old"))
        _code, out = run("--bots-dir", str(self.bots), "install", "--yes", "--replace", "Designer", "--replace", "Monitor")
        self.assertIn("Designer: nothing to replace, because there is no bot with that name", out)
        self.assertIn("Monitor: nothing to replace, because it's the crew's own bot already", out)
        self.assertNotEqual((folder / "SOUL.md").read_text(), was("old"))

    def test_which_bots_are_ours(self):
        folder = self.make_bot("ProjectManager")
        first = install_bots.purpose("project-manager")
        never = "\n\n## Never\n\n- Change anything (comments, posts anywhere but here) until my owner says I can. I start by reading.\n"
        for text, ours in ((None, True), ("", True), (first, True), (f"# ProjectManager\n\n{first}{never}", True),
                           (f"# ProjectManager\n\n{install_bots.OLD_PURPOSES[2]}{never}", True),
                           ("# ProjectManager\n\nDescribe ProjectManager here: what it is for, how it talks, and what it must never do.\n", True),
                           ("An older first line.\n\n# Project Manager\n\nRead the crewcontrol ledger.\n", True),
                           (f"# ProjectManager\n\nRuns my house move.{never}", False),
                           # After its first chat a new bot adds this by itself.
                           (f"# ProjectManager\n\n{first}\n\n## How I work\n\n- I look in Orca.{never}", True),
                           (f"{first}\n\n## How I work\n\n- I look in Orca.\n", True),
                           ("# ProjectManager\n\nRuns my house move.\n\n## How I work\n\n- I look in Orca.\n", False),
                           ("Runs my house move.\n\n# Project Manager\n\nBe quick.\n", False)):
            if text is not None:
                (folder / "SOUL.md").write_text(text)
            self.assertEqual(install_bots.is_ours("ProjectManager", folder), ours, text)
        for bot in install_bots.CREW["bot"]:
            (folder / "SOUL.md").write_bytes(install_bots.soul(bot["folder"]))
            self.assertTrue(install_bots.is_ours(bot["name"], folder), bot["name"])
        contact = install_bots.purpose("product-owner")
        for text, ours in (("# ProductOwner\n", True), (f"# ProductOwner\n\n{contact}\n\n## How I work\n\n- I ask you.\n", True),
                           # Somebody's own, however short.
                           ("My helper.\n", False), ("# My helper\n", False), ("# ProductOwner\n\nMy helper.\n", False),
                           ("# ProductOwner\n\nMy helper.\n\n## How I work\n\n- I ask you.\n", False),
                           ("Describe ProductOwner here: it runs my shop.\n", False)):
            (folder / "SOUL.md").write_text(text)
            self.assertEqual(install_bots.is_ours("ProductOwner", folder), ours, text)

    def test_a_soul_with_how_i_work_in_it_installs_and_checks_the_same(self):
        folder = self.make_bot("Monitor", was("old"))
        source = Path(self.tmp.name) / "SOUL.md"
        text = install_bots.soul_path("monitor").read_text().replace("## How I work", "## Before")
        source.write_text(text + "\n## How I work\n\nIn {{CREWCONTROL}}.\n")
        with mock.patch.object(install_bots, "soul_path", lambda name: source):
            run("--bots-dir", str(self.bots), "install", "--yes")
            self.assertEqual(install_bots.state_of("Monitor", {"Monitor": folder}), "up to date")
        self.assertTrue(install_bots.is_ours("Monitor", folder))

    def test_a_temporary_copy_writes_the_main_folder_into_the_souls(self):
        folder = self.make_bot("ProductOwner", was("old"))
        with mock.patch.object(install_bots, "main_copy", lambda: Path("/main copy")):
            run("--bots-dir", str(self.bots), "install", "--yes")
        text = (folder / "SOUL.md").read_text()
        self.assertIn("`/main copy`", text)
        self.assertNotIn(str(ROOT), text)

    def test_plan_skips_a_name_orca_would_refuse(self):
        self.make_bot("designer")
        _code, out = run("--bots-dir", str(self.bots), "plan")
        self.assertNotIn("--name Designer", out)
        self.assertIn("# Designer: Orca has a bot called designer", out)

    def test_orca_decides_which_folder_is_the_live_bot(self):
        live = self.make_bot("Monitor", was("live"))
        old = self.bots / "zz-old"
        old.mkdir()
        (old / "bot.json").write_text(json.dumps({"id": "gone", "name": "Monitor"}))
        (old / "SOUL.md").write_text(was("old"))
        listed = {"Monitor": {"id": "Monitor", "name": "Monitor"}}
        self.assertEqual(install_bots.installed_dirs(self.bots, listed), {"Monitor": live})
        with contextlib.redirect_stdout(io.StringIO()) as out:
            install_bots.main(["--bots-dir", str(self.bots), "install", "--yes"], listed)
        self.assertIn(f"{old}: left alone", out.getvalue())
        self.assertEqual((old / "SOUL.md").read_text(), was("old"))
        self.assertNotEqual((live / "SOUL.md").read_text(), was("live"))

    def test_the_real_bots_are_safe_from_a_temporary_copy_and_a_silent_orca(self):
        folder = self.make_bot("Monitor", was("old"))
        listed = {"Monitor": {"id": "Monitor", "name": "Monitor"}}
        for copy, bots, words in ((Path("/main"), listed, "temporary copy"), (None, None, "didn't say which bots")):
            with mock.patch.object(install_bots, "DEFAULT_BOTS_DIR", self.bots), \
                    mock.patch.object(install_bots, "main_copy", lambda: copy), \
                    mock.patch.object(install_bots, "ask", lambda command: None), \
                    contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(install_bots.main(["install", "--yes"], bots), 2)
            self.assertIn(words, err.getvalue())
            self.assertEqual((folder / "SOUL.md").read_text(), was("old"))


def files_of(folder):
    """The soul and the files it sends its bot to."""
    return {path: path.read_text(encoding="utf-8") for path in (ROOT / "bots" / folder).glob("*.md")}


class CrewFileTest(unittest.TestCase):
    def test_messages_match_the_souls(self):
        for bot in install_bots.CREW["bot"]:
            text = "\n".join(files_of(bot["folder"]).values())
            named = set(re.findall(r"@(\w+)", text)) & set(install_bots.BOTS)    # `@Name` explains the notation
            self.assertEqual(named - {bot["name"]}, set(bot["messages"]), bot["name"])

    def test_bots_match_the_rest_of_the_repo(self):
        self.assertEqual(set(install_bots.BOTS), set(ledger.BOTS))
        folders = {path.parent.name for path in (ROOT / "bots").glob("*/SOUL.md")}
        self.assertEqual({folder for folder, _role in install_bots.BOTS.values()}, folders)
        helpers = {"architect_critic", crewcontrol.JUDGE, *crewcontrol.READERS, "monitor_watcher", crewcontrol.WORKER}
        roles = {role for crew in crewcontrol.CREW_ROLES.values() for role in crew}
        self.assertEqual({role for _folder, role in install_bots.BOTS.values()}, roles - helpers)
        models = crewcontrol.load_profile(PROFILE).models
        for _folder, role in install_bots.BOTS.values():
            self.assertIn(role, models)

    def test_souls_have_no_other_token_and_nobodys_folder(self):
        for folder in ("shared", *(folder for folder, _role in install_bots.BOTS.values())):
            for path, text in files_of(folder).items():
                filled_in = {"{{CREWCONTROL}}"} if path.name == "SOUL.md" else set()     # only in a soul
                self.assertEqual(set(re.findall(r"\{\{.*?\}\}", text)) - filled_in, set(), path)
                self.assertNotIn("/Users/", text, path)


if __name__ == "__main__":
    unittest.main()
