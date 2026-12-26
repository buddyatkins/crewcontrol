"""The helper, compiled for real and run against a pretend Apple connection. Nothing of Xcode is started."""

import contextlib
import fcntl
import io
import json
import os
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "xcode_turn"))

import approve  # noqa: E402
import build_helper  # noqa: E402
import prepare  # noqa: E402
from helper_client import Helper as Client, HelperError, SeatTaken  # noqa: E402

IDENTITY = ["APP_PREFIX = local.example", "APP_SERVER = http:/$()/127.0.0.1:1"]

# Answers like Apple's service, and writes down everything it gets. `mode` lets a test make it misbehave.
PRETEND = '''#!{python}
import json, os, sys, time
here = {here!r}
def note(what):
    with open(here + "/heard", "a") as file:
        file.write(json.dumps(what) + "\\n")
def mode():
    try:
        return open(here + "/mode").read()
    except OSError:
        return ""
def say(**what):
    print(json.dumps(dict(jsonrpc="2.0", **what)), flush=True)
note(dict(started=os.getpid(), environment=sorted(os.environ), files=sorted(os.listdir("/dev/fd"))))
for line in sys.stdin:
    message = json.loads(line)
    note(message)
    if "id" not in message or "method" not in message:
        continue
    if mode() == "silent":
        continue
    if mode() == "die":
        sys.exit(1)
    if message["method"] == "initialize":
        if mode() == "refuse":
            say(id=message["id"], error=dict(code=-1, message="this agent isn't approved"))
            continue
        say(id="q1", method="roots/list")
        say(method="notifications/something")
        say(id=message["id"], result=dict(protocolVersion="2025-06-18", capabilities=dict()))
    elif message["params"]["name"] == "XcodeOpenWorkspace":
        while mode() == "ask" and not os.path.exists(here + "/approved"):     # like the real one: only now, and until it's allowed
            open(here + "/asking", "w").close()
            time.sleep(0.05)
        answer = dict(workspaceIdentifier="workspace-XYZ")
        if mode() == "text":
            say(id=message["id"], result=dict(content=[dict(type="text", text=json.dumps(answer))]))
        elif mode() == "closed":
            say(id=message["id"], result=dict(isError=True, content=[dict(type="text", text="folder not allowed")]))
        else:
            say(id=message["id"], result=dict(structuredContent=answer))
    else:
        say(id=message["id"], result=dict(structuredContent=dict(used=message["params"]["name"])))
note("ended")
'''


# Apple's command for permissions, with the pretend connection's question in it.
SERVER = '''#!{python}
import json, os, sys, time
here, words = {here!r}, sys.argv[1:]
with open(here + "/typed", "a") as file:
    file.write(" ".join(words) + "\\n")
if words[0] == "sudo":
    words = words[1:]
if words[0] == "status":
    end = dict(expiration=time.time() - 978307200 + 86400)
    given, extra = os.path.exists(here + "/approved"), os.path.exists(here + "/stranger")
    asking = os.path.exists(here + "/asking") and not given
    print(json.dumps(dict(permission=dict(
        enabled=True, unsafeAlwaysAllowAllAgents=os.path.exists(here + "/everyone"),
        agentPermissions=[dict(id="A", trust=dict(unsigned=dict(path=here + "/helper", **end)))] * given
        + [json.loads(open(here + "/stranger").read())] * extra if extra else [dict(
            id="A", trust=dict(unsigned=dict(path=here + "/helper", hash="x", **end)))] * given,
        folderPermissions=[dict(id="F", subtreeRoot=here + "/copy", **end)] * os.path.exists(here + "/folder")),
        pendingRequests=[dict(id="R" + str(n + 1), agent=dict(path=path)) for n, path in enumerate(
            os.environ.get("ASKS", here + "/helper").split(":"))] * asking)))
elif words[0] == "allow-folder":
    open(here + "/folder", "w").close()
elif words[0] == "approve":
    if os.environ.get("WRONG"):
        sys.exit(1)
    open(here + "/approved", "w").close()
'''


def alive(process):
    try:
        os.kill(process, 0)
        return True
    except ProcessLookupError:
        return False


def until(true, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if true():
            return True
        time.sleep(0.02)
    return False


@unittest.skipUnless(shutil.which("swiftc"), "needs the Swift compiler")
class Helper(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name).resolve()
        cls.copy = build_helper.Copy(cls.folder, "app/Example.xcodeproj", "app/Local.xcconfig",
                                     "\n".join(IDENTITY) + "\n", ("local.example.app",), ("-invented", "YES"))
        cls.bridge = cls.folder / "bridge"
        cls.bridge.write_text(PRETEND.format(python=sys.executable, here=str(cls.folder)))
        cls.bridge.chmod(0o700)
        cls.copy.helper.write_bytes(build_helper.compiled(cls.copy, cls.bridge))
        cls.copy.helper.chmod(0o500)

    def setUp(self):
        shutil.rmtree(self.copy.copy, ignore_errors=True)
        for name in ("heard", "mode", "seat.lock", "asking", "approved", "stranger", "typed", "everyone", "folder"):
            (self.folder / name).unlink(missing_ok=True)
        self.copy.project_path.mkdir(parents=True)
        self.copy.settings_path.write_text(self.copy.settings)

    def mode(self, word):
        (self.folder / "mode").write_text(word)

    def heard(self):
        path = self.folder / "heard"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def used(self):
        """What reached Apple's side, as (tool, arguments)."""
        return [(message["params"]["name"], message["params"]["arguments"]) for message in self.heard()
                if isinstance(message, dict) and message.get("method") == "tools/call"]

    def start(self, **options):
        helper = subprocess.Popen([str(self.copy.helper)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True, **options)
        self.addCleanup(self.stop, helper)
        return helper

    def stop(self, helper):
        if helper.poll() is None:
            helper.kill()
        helper.communicate()

    def seated(self, **options):
        helper = self.start(**options)
        self.assertEqual(self.read(helper), {"ready": True, "pid": helper.pid})
        return helper

    def read(self, helper):
        line = b""      # read letter by letter, because a second answer may be right behind it
        while not line.endswith(b"\n"):
            self.assertTrue(select.select([helper.stdout], [], [], 15)[0], "no answer")
            letter = os.read(helper.stdout.fileno(), 1)
            self.assertTrue(letter, "the helper ended")
            line += letter
        return json.loads(line)

    def ask(self, helper, do, tool=None, **arguments):
        request = {"id": 7, "do": do, **({"tool": tool, "arguments": arguments} if tool else {})}
        helper.stdin.write(json.dumps(request) + "\n")
        helper.stdin.flush()
        return self.read(helper)

    def open(self):
        helper = self.seated()
        for do in ("connect", "open"):
            said = self.ask(helper, do)
            self.assertTrue(said["ok"], said)
        return helper

    def refused(self, helper, word, do, tool=None, **arguments):
        said = self.ask(helper, do, tool, **arguments)
        self.assertFalse(said["ok"], said)
        self.assertIn(word, said["error"])

    # the seat

    def test_only_one_has_the_seat(self):
        first = self.seated()
        second = self.start()
        self.assertEqual(second.wait(10), 75)
        self.assertEqual(second.stdout.read(), "")
        self.assertIn("somebody else has the seat", second.stderr.read())
        self.assertEqual(json.loads(self.copy.seat.read_text())["pid"], first.pid)
        self.assertEqual(self.heard(), [])      # nobody got as far as Apple's side

    def test_a_seat_taken_by_something_else_counts_too(self):
        with open(self.copy.seat, "a") as other:
            fcntl.flock(other, fcntl.LOCK_EX)
            self.assertEqual(self.start().wait(10), 75)

    def test_a_killed_helper_frees_the_seat_and_its_connection_ends(self):
        helper = self.open()
        bridge = self.heard()[0]["started"]
        helper.send_signal(signal.SIGKILL)
        helper.wait(10)
        self.seated()
        self.assertTrue(until(lambda: not alive(bridge)))

    def test_a_stopped_helper_stops_its_connection(self):
        helper = self.open()
        bridge = self.heard()[0]["started"]
        helper.send_signal(signal.SIGTERM)
        self.assertEqual(helper.wait(10), 128 + signal.SIGTERM)
        self.assertTrue(until(lambda: not alive(bridge)))

    def test_ends_when_whoever_started_it_is_gone(self):
        helper = self.open()
        bridge = self.heard()[0]["started"]
        helper.stdin.close()
        self.assertEqual(helper.wait(10), 0)
        self.assertFalse(alive(bridge))
        helper.stdin = None

    def test_a_replaced_seat_ends_the_turn(self):
        helper = self.open()
        self.copy.seat.unlink()
        self.copy.seat.write_text("")
        self.refused(helper, "replaced", "call", "BuildProject")
        self.assertEqual(helper.wait(10), 75)
        self.assertEqual(self.used()[1:], [])

    def test_a_seat_that_is_a_link_is_refused(self):
        self.copy.seat.symlink_to(self.folder / "elsewhere")
        self.assertEqual(self.start().wait(10), 2)
        self.assertFalse((self.folder / "elsewhere").exists())

    # Apple's connection

    def test_the_connection_gets_neither_the_seat_nor_other_variables(self):
        helper = self.start(env={**os.environ, "DEVELOPER_DIR": "/elsewhere", "MCP_XCODE_PID": "1", "A_TOKEN": "x"})
        self.read(helper)
        self.ask(helper, "connect")
        first = self.heard()[0]
        self.assertLessEqual(set(first["environment"]),
                             {"HOME", "USER", "LOGNAME", "TMPDIR", "PATH", "LANG", "LC_CTYPE", "__CF_USER_TEXT_ENCODING"})
        self.assertLessEqual(set(first["files"]), {"0", "1", "2", "3"})     # 3 is the listing itself

    def test_a_refused_connection_can_be_tried_again(self):
        self.mode("refuse")
        helper = self.seated()
        self.refused(helper, "isn't approved", "connect")
        self.refused(helper, "not connected", "open")
        self.assertTrue(self.ask(helper, "disconnect")["ok"])
        self.mode("")
        self.assertTrue(self.ask(helper, "connect")["ok"])
        self.assertTrue(self.ask(helper, "open")["ok"])

    def test_answers_apples_questions_with_no(self):
        self.open()
        answer = [message for message in self.heard() if isinstance(message, dict) and message.get("id") == "q1"]
        self.assertIn("error", answer[0])

    def test_a_lost_connection_answers_everything_that_waits(self):
        helper = self.open()
        self.mode("die")
        self.refused(helper, "connection ended", "call", "BuildProject")
        self.refused(helper, "not connected", "call", "BuildProject")
        self.mode("")
        self.assertTrue(self.ask(helper, "connect")["ok"])

    def test_disconnect_works_while_a_request_waits_and_keeps_the_seat(self):
        helper = self.open()
        self.mode("silent")
        helper.stdin.write(json.dumps({"id": 1, "do": "call", "tool": "BuildProject"}) + "\n")
        helper.stdin.flush()
        self.assertTrue(until(lambda: len(self.used()) == 2))
        helper.stdin.write(json.dumps({"id": 2, "do": "disconnect"}) + "\n")
        helper.stdin.flush()
        said = [self.read(helper), self.read(helper)]
        self.assertEqual([(answer["id"], answer["ok"]) for answer in said], [(1, False), (2, True)])
        self.assertFalse(alive(self.heard()[0]["started"]))
        self.assertEqual(self.start().wait(10), 75)

    # the tools

    def test_opens_its_own_project_and_names_it_in_each_call(self):
        helper = self.open()
        said = self.ask(helper, "call", "RenderPreview", sourceFilePath="Example/Page.swift", timeout=60)
        self.assertEqual(said["result"]["structuredContent"], {"used": "RenderPreview"})
        self.ask(helper, "call", "DeviceInteractionEndSession", interactionSessionKey="k")
        self.assertEqual(self.used(), [
            ("XcodeOpenWorkspace", {"path": str(self.copy.project_path)}),
            ("RenderPreview", {"sourceFilePath": "Example/Page.swift", "timeout": 60, "workspaceIdentifier": "workspace-XYZ"}),
            ("DeviceInteractionEndSession", {"interactionSessionKey": "k"})])

    def test_understands_an_answer_that_comes_as_text(self):
        self.mode("text")
        self.open()

    def test_a_project_that_doesnt_open_is_a_refusal(self):
        self.mode("closed")
        helper = self.seated()
        self.ask(helper, "connect")
        self.refused(helper, "folder not allowed", "open")
        self.refused(helper, "isn't open", "call", "BuildProject")

    def test_refuses_what_isnt_listed(self):
        helper = self.open()
        before = self.used()
        for word, tool, arguments in [
                ("isn't allowed", "RunCodeSnippet", {}),
                ("isn't allowed", "XcodeOpenWorkspace", {"path": "/elsewhere/Other.xcodeproj"}),
                ("isn't allowed", "UpdateTargetBuildSetting", {}),
                ("isn't allowed", "InvokeDebuggerCommand", {}),
                ("workspaceIdentifier", "BuildProject", {"workspaceIdentifier": "workspace-OTHER"}),
                ("environmentVariables", "DeviceInteractionInstallAndRun", {"environmentVariables": {"A": "b"}}),
                ("launch arguments", "DeviceInteractionInstallAndRun", {"commandLineArguments": ["-server", "x"]}),
                ("own app", "DeviceInteractionSynthesize", {"activationBundleId": "com.apple.Preferences"}),
                ("inside the project", "RenderPreview", {}),
                ("inside the project", "RenderPreview", {"sourceFilePath": "/elsewhere/Page.swift"}),
                ("inside the project", "RenderPreview", {"sourceFilePath": "Example/../../Page.swift"})]:
            with self.subTest(tool=tool, arguments=arguments):
                self.refused(helper, word, "call", tool, **arguments)
        self.refused(helper, "can only", "shell")
        self.assertEqual(self.used(), before)

    def test_passes_on_what_is_allowed_for_the_apps_own_run(self):
        helper = self.open()
        self.assertTrue(self.ask(helper, "call", "DeviceInteractionInstallAndRun", interactionSessionKey="k",
                                 commandLineArguments=["-invented", "YES"])["ok"])
        self.assertTrue(self.ask(helper, "call", "DeviceInteractionSynthesize", interactSessionKey="k",
                                 interactionCommand="t 1 2", activationBundleId="local.example.app")["ok"])

    def test_nonsense_is_answered_and_changes_nothing(self):
        helper = self.seated()
        helper.stdin.write("not json\n[1]\n")
        helper.stdin.flush()
        self.assertFalse(self.read(helper)["ok"])
        self.assertFalse(self.read(helper)["ok"])
        self.assertTrue(self.ask(helper, "connect")["ok"])

    # the fixed copy

    def test_draws_nothing_when_the_copys_identity_is_missing_or_wrong(self):
        helper = self.open()
        path = self.copy.settings_path
        for change in (path.unlink, lambda: path.write_text(self.copy.settings.replace("local.example", "com.real")),
                       lambda: path.write_text(self.copy.settings + "APP_SERVER = http:/$()/real\n")):
            change()
            self.refused(helper, "", "call", "RenderPreview", sourceFilePath="Example/Page.swift")
            self.refused(helper, "", "call", "RunProject")
        elsewhere = self.folder / "same-settings"
        elsewhere.write_text(self.copy.settings)
        path.unlink()
        path.symlink_to(elsewhere)
        self.refused(helper, "leads somewhere else", "call", "BuildProject")
        self.assertEqual(len(self.used()), 1)

    def test_doesnt_even_connect_without_the_right_copy(self):
        self.copy.settings_path.write_text("")
        helper = self.seated()
        self.refused(helper, "settings file", "connect")
        shutil.rmtree(self.copy.copy)
        other = self.folder / "other"
        shutil.rmtree(other, ignore_errors=True)
        (other / "app/Example.xcodeproj").mkdir(parents=True)
        (other / "app/Local.xcconfig").write_text(self.copy.settings)
        self.copy.copy.symlink_to(other)
        self.addCleanup(self.copy.copy.unlink)
        self.refused(helper, "leads somewhere else", "connect")
        self.assertEqual(self.heard(), [])


    # the owner's part

    def approve(self, tty=True, **variables):
        """Runs the owner's command. Gives its exit code, what it said and what was typed with the password."""
        server = self.folder / "server"
        server.write_text(SERVER.format(python=sys.executable, here=str(self.folder)))
        server.chmod(0o700)
        settings = self.folder / "xcode.toml"
        settings.write_text(f'[copy]\nfolder = "{self.folder}"\nproject = "app/Example.xcodeproj"\n'
                            f'settings_file = "app/Local.xcconfig"\nsettings = {json.dumps(IDENTITY)}\n'
                            'bundle_ids = ["local.example.app"]\n')

        def run(command, **options):
            if command[0] == "sudo-stand-in":
                command = [str(server), "sudo", *command[1:]] if command[1] == "-k" else \
                    [str(server), "sudo", *command[2:]]
            return real(command, **options)

        real, said = subprocess.run, io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said), \
                mock.patch.object(approve, "SERVER", [str(server)]), mock.patch.object(approve, "SUDO", ["sudo-stand-in"]), \
                mock.patch.object(approve.subprocess, "run", run), mock.patch.object(approve, "TRIES", 2), \
                mock.patch.object(approve, "ANSWER", 2), mock.patch.object(approve, "xcode_is_open", lambda: False), \
                mock.patch.object(build_helper, "compiled", lambda _copy: self.copy.helper.read_bytes()), \
                mock.patch.object(sys, "stdin", mock.Mock(isatty=lambda: tty)), mock.patch.dict(os.environ, variables):
            code = approve.main([str(settings)])
        typed = (self.folder / "typed").read_text().splitlines() if (self.folder / "typed").exists() else []
        return code, said.getvalue(), [line for line in typed if line.startswith("sudo")]

    def test_the_owner_allows_exactly_two_things(self):
        self.mode("ask")
        code, said, typed = self.approve()
        self.assertEqual(code, 0, said)
        self.assertEqual(typed, [f"sudo allow-folder {self.copy.copy} --for-24-hours", "sudo approve R1 --for-24-hours",
                                 "sudo -k"])
        self.assertEqual([tool for tool, _ in self.used()], ["XcodeOpenWorkspace", "XcodeCloseWorkspace"] * 2)    # and the check
        self.seated()       # the seat is free again

    def test_only_exactly_the_helpers_own_single_request_is_allowed(self):
        self.mode("ask")
        ours = str(self.copy.helper)
        for asks in ("/elsewhere/other", ours + "-other", ours + "/other", "/elsewhere" + ours, f"{ours}:/elsewhere/other",
                     f"{ours}:{ours}"):
            with self.subTest(asks=asks):
                (self.folder / "typed").unlink(missing_ok=True)
                code, said, typed = self.approve(ASKS=asks)
                self.assertEqual((code, typed[1:]), (1, ["sudo -k"]))
                self.assertIn("nothing was allowed", said)

    def test_stops_when_anybody_else_is_allowed(self):
        self.mode("ask")
        ours = str(self.copy.helper)
        for entry in ({"id": "S", "trust": {"signed": {"teamIdentifier": "OTHER"}}},
                      {"id": "S", "trust": {"unsigned": {"path": ours + "-other"}}},
                      {"id": "S", "subtreeRoot": str(self.folder)}, {"id": "S", "trust": {"path": ours, "from": "/other"}},
                      {"without": "an id"}, "just a word"):
            with self.subTest(entry=entry):
                (self.folder / "typed").unlink(missing_ok=True)
                (self.folder / "stranger").write_text(json.dumps(entry))
                code, said, typed = self.approve()
                self.assertEqual((code, typed), (1, ["sudo -k"]))
                self.assertIn("already", said)
        (self.folder / "stranger").unlink()
        (self.folder / "typed").unlink()
        (self.folder / "everyone").touch()
        code, said, typed = self.approve()
        self.assertEqual((code, typed), (1, ["sudo -k"]))
        self.assertIn("Every program", said)

    def test_our_own_folder_with_a_slash_at_the_end_is_no_stranger(self):
        ours = str(self.copy.copy)
        for folder, count in ((ours, 0), (ours + "/", 0), (f"file://{ours}/", 0), (ours + "-other/", 1), ("/", 1),
                              (str(self.folder) + "/", 1)):
            data = {"permission": {"folderPermissions": [{"id": "F", "subtreeRoot": folder}]}}
            self.assertEqual(len(approve.strangers(data, self.copy)), count, folder)

    def test_the_password_isnt_used_for_a_copy_that_isnt_right(self):
        self.mode("ask")
        other = self.folder / "other"
        shutil.rmtree(other, ignore_errors=True)
        shutil.copytree(self.copy.copy, other)

        def linked(path, to):
            shutil.rmtree(path) if path.is_dir() else path.unlink()
            path.symlink_to(to)

        for wrong in (lambda: linked(self.copy.copy, other),
                      lambda: linked(self.copy.project_path, other / "app/Example.xcodeproj"),
                      lambda: linked(self.copy.settings_path, other / "app/Local.xcconfig"),
                      lambda: self.copy.settings_path.write_text("other"),
                      lambda: self.copy.settings_path.unlink(), lambda: shutil.rmtree(self.copy.copy)):
            wrong()
            (self.folder / "typed").unlink(missing_ok=True)
            code, said, typed = self.approve()
            self.assertEqual((code, typed), (1, ["sudo -k"]), said)
            if self.copy.copy.is_symlink():
                self.copy.copy.unlink()
            shutil.rmtree(self.copy.copy, ignore_errors=True)
            shutil.copytree(other, self.copy.copy)
        self.assertEqual(self.approve()[0], 0)      # and with everything right again, it works

    def test_the_owners_part_stops_when_anything_is_off(self):
        self.mode("ask")
        self.assertIn("Was the password right", self.approve(WRONG="1")[1])
        self.mode("refuse")
        self.assertIn("never let the helper in", self.approve()[1])
        self.assertIn("in a terminal", self.approve(tty=False)[1])
        self.seated()
        self.assertIn("using Xcode right now", self.approve()[1])

    def test_no_other_code_can_be_loaded_into_the_helper(self):
        """The same program without the hardened runtime does load it, so this tests what it says."""
        library, soft, mark = self.folder / "other.dylib", self.folder / "soft", self.folder / "loaded"
        (self.folder / "other.c").write_text(
            '#include <fcntl.h>\n#include <stdlib.h>\n'
            '__attribute__((constructor)) static void f(void) { open(getenv("MARK"), O_CREAT | O_WRONLY, 0600); }\n')
        subprocess.run(["cc", "-dynamiclib", "-o", str(library), str(self.folder / "other.c")], check=True)
        shutil.copy(self.copy.helper, soft)
        soft.chmod(0o700)
        subprocess.run(["codesign", "--force", "--sign", "-", str(soft)], check=True, capture_output=True)
        for program, loaded in ((soft, True), (self.copy.helper, False)):
            mark.unlink(missing_ok=True)
            done = subprocess.run([str(program)], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                  env={**os.environ, "DYLD_INSERT_LIBRARIES": str(library), "MARK": str(mark)})
            self.assertIn('"ready":true', done.stdout)
            self.assertEqual(mark.exists(), loaded)

    # the Python side

    def test_the_client_keeps_answers_apart_and_frees_the_seat(self):
        client = Client(self.copy.helper)
        with self.assertRaises(SeatTaken):
            Client(self.copy.helper)
        client.ask("connect")
        client.ask("open")
        self.mode("silent")
        with self.assertRaisesRegex(HelperError, "no answer"):
            client.tool("BuildProject", 0.3)
        client.ask("disconnect")
        self.mode("")
        client.ask("connect")
        with self.assertRaisesRegex(HelperError, "isn't allowed"):
            client.tool("RunAllTests")
        self.assertEqual(client.close(), 0)
        Client(self.copy.helper).close()


class Settings(unittest.TestCase):
    GOOD = ('[copy]\nfolder = "/x"\nproject = "a/E.xcodeproj"\nsettings_file = "a/L.xcconfig"\n'
            'settings = ["A = \\"b\\"", "C = $()"]\nbundle_ids = ["local.example"]\n')

    def load(self, text):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "xcode.toml"
            path.write_text(text)
            return build_helper.load(path)

    def test_reads_a_complete_file(self):
        copy = self.load(self.GOOD)
        self.assertEqual(copy.settings, 'A = "b"\nC = $()\n')
        self.assertEqual(copy.settings_path, Path("/x/copy/a/L.xcconfig"))
        self.assertIn('"A = \\"b\\"\\nC = $()\\n"', build_helper.fixed_values(copy))

    def test_refuses_an_incomplete_or_strange_one(self):
        for text in ("", "[copy]\n", self.GOOD + 'extra = "x"\n', self.GOOD.replace('"a/E.xcodeproj"', '"/E.xcodeproj"'),
                     self.GOOD.replace('"a/L.xcconfig"', '"../L.xcconfig"'), self.GOOD.replace('"/x"', '"x"'),
                     self.GOOD.replace('["local.example"]', '[]'), self.GOOD.replace('["local.example"]', '"x"')):
            with self.subTest(text=text), self.assertRaises(build_helper.SettingsError):
                self.load(text)

    @unittest.skipUnless(shutil.which("swiftc"), "needs the Swift compiler")
    def test_builds_the_same_file_twice_and_doesnt_replace_another_by_itself(self):
        with tempfile.TemporaryDirectory() as folder:
            settings, to = Path(folder) / "xcode.toml", Path(folder) / "deep" / "helper"
            settings.write_text(self.GOOD)

            def build(*options):
                said = io.StringIO()
                with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
                    code = build_helper.main([str(settings), "--to", str(to), *options])
                return code, said.getvalue()

            code, said = build()
            self.assertEqual(code, 0, said)
            self.assertIn(build_helper.fingerprint(to.read_bytes()), said)
            first = to.stat().st_ino
            settings.write_text(self.GOOD.replace("local.example", "local.other"))
            self.assertEqual(build()[0], 2)
            linked = Path(folder) / "linked"
            linked.symlink_to(folder)
            settings.write_text(self.GOOD.replace('"/x"', json.dumps(str(linked / "xcode"))))
            self.assertIn("leads somewhere else", build()[1])
            settings.write_text(self.GOOD.replace("local.example", "local.other"))
            self.assertEqual(to.stat().st_ino, first)
            self.assertEqual(build("--replace")[0], 0)

    def test_prepares_a_copy_that_cant_push_and_leaves_a_changed_one_alone(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder).resolve()
            app, settings = folder / "app", folder / "xcode.toml"
            (app / "a/E.xcodeproj").mkdir(parents=True)
            (app / "a/E.xcodeproj/project.pbxproj").write_text("x")
            (app / ".gitignore").write_text("a/L.xcconfig\n")
            git = ["git", "-C", str(app), "-c", "user.name=T", "-c", "user.email=t@example.com"]
            for command in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "first"]):
                subprocess.run([*git, *command], check=True)
            settings.write_text(self.GOOD.replace('"/x"', json.dumps(str(folder / "xcode"))))

            def run():
                said = io.StringIO()
                with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said), \
                        mock.patch.object(build_helper, "compiled", lambda _copy: b"program"):
                    return prepare.main([str(settings), "--from", str(app), "--at", "HEAD"]), said.getvalue()

            self.assertEqual(run()[0], 0)
            self.assertEqual(run()[0], 0)
            copy = build_helper.load(settings)
            self.assertEqual(copy.settings_path.read_text(), copy.settings)
            self.assertEqual(copy.helper.read_bytes(), b"program")
            self.assertEqual(copy.folder.stat().st_mode & 0o777, 0o700)
            self.assertEqual(prepare.git(copy.copy, "remote"), "")
            (copy.copy / "a/new.swift").write_text("")
            self.assertIn("changed", run()[1])
            (copy.copy / "a/new.swift").unlink()
            copy.settings_path.write_text("other")
            self.assertIn("something else", run()[1])


if __name__ == "__main__":
    unittest.main()
