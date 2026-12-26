"""A rehearsal of the short test, from start to undo, in a home folder of its own and with stand-ins for everything
of Apple, Orca, GitHub and Claude. The fence, the door's program, the queue, the helper and the keeper are the real ones.
Before it, the single rules of the test, each with the case that went wrong once."""

import contextlib
import io
import json
import os
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zlib
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "xcode_turn")]

import approve  # noqa: E402
import build_helper  # noqa: E402
import heavy_run  # noqa: E402
import prepare  # noqa: E402
import seat  # noqa: E402
import short_test  # noqa: E402

HOW_IT_IS = approve.status      # the real one, for the test of its time limit
STANDIN = '''#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
int main(int n, char **a) {
  for (int i = 1; i < n; i++) if (!strcmp(a[i], "-version")) { fprintf(stderr, "Operation not permitted\\n"); return 1; }
  if (getenv("CREW_FENCED")) { fprintf(stderr, "Operation not permitted\\n"); return 1; }
  sleep(120); return 0; }
'''
BRIDGE = '''#!{python}
import json, os, re, struct, subprocess, sys, time, zlib
tools, copy, first = {tools!r}, {copy!r}, True
parent = subprocess.run(["ps", "-ww", "-o", "command=", "-p", str(os.getppid())], capture_output=True, text=True).stdout
quiet = dict(start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
def app(path):
    path = tools + path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(path):
        os.link(tools + "/swift-frontend", path)
    subprocess.Popen([path], cwd=copy, **quiet)
def png(number, path):
    bars = [255] + [255 * (number >> bit & 1) for bit in range(7, -1, -1)] + [0]
    rows = b"".join(b"\\0" + bytes([bars[y // 20]] * 100) for y in range(200))
    def part(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    open(path, "wb").write(b"\\x89PNG\\r\\n\\x1a\\n" + part(b"IHDR", struct.pack(">IIBBBBB", 100, 200, 8, 0, 0, 0, 0))
                           + part(b"IDAT", zlib.compress(rows)) + part(b"IEND", b""))
def build():      # somebody can stop it halfway
    compiler = subprocess.Popen([tools + "/swift-frontend", "-c", copy + "/app/x.swift"], cwd=copy, **quiet)
    time.sleep(3)
    compiler.kill()
    compiler.wait()
scheme = "Package"      # the wrong one, until the turn chooses
for line in sys.stdin:
    message = json.loads(line)
    if "id" not in message:
        continue
    said = dict()
    if message["method"] == "initialize":
        # macOS starts the real one, not the bridge. So it's nobody's child from the start, also while a build goes on
        subprocess.run(["/bin/sh", "-c", '"$0" &', tools + "/Pretend Service"], **quiet)
    else:
        tool, given = message["params"]["name"], message["params"]["arguments"]
        if not parent.startswith({folder!r} + "/helper"):
            print(json.dumps(dict(jsonrpc="2.0", id=message["id"], error=dict(code=1, message="not approved"))), flush=True)
            continue
        if tool == "XcodeOpenWorkspace":
            said = dict(workspaceIdentifier="w")
        elif tool == "XcodeListSchemes":
            said = dict(schemes=[dict(name=one, isActive=one == scheme) for one in ("Package", "Example")], activeSchemeName=scheme)
        elif tool == "XcodeSwitchScheme":
            scheme = given["schemeName"]
            said = dict(activeSchemeName=scheme)
        elif tool == "BuildProject":
            build()
            first = False
            said = dict(buildResult="The project built successfully.")
        elif scheme != "Example":
            print(json.dumps(dict(jsonrpc="2.0", id=message["id"], error=dict(code=1, message="the wrong scheme"))), flush=True)
            continue
        elif tool == "RenderPreview":
            seen = subprocess.run(["pgrep", "-f", "launchd_sim .*ABABABAB"], capture_output=True).returncode == 0
            if not seen:        # a preview needs a simulator of its own, and nobody but the clean-up ends it
                previews = os.path.expanduser("~/Library/Developer/Xcode/UserData/Previews/Simulator")
                device = previews + " Devices/ABABABAB-1111-2222-3333-444444444444/data"
                for path in (device, previews + "%20Devices/ABABABAB-1111-2222-3333-444444444444/data",
                             os.path.expanduser("~/Library/Logs/CoreSimulator/ABABABAB-1111-2222-3333-444444444444")):
                    os.makedirs(path, exist_ok=True)
                subprocess.Popen([tools + "/launchd_sim", device], cwd="/", **quiet)
            if "Awkward" in given["sourceFilePath"] and not os.path.exists(tools + "/asked-once"):
                open(tools + "/asked-once", "w").close()
                said = json.dumps(dict(type="error", data="PreviewFailedError: x\\n|  CompileDylibError: Failed to build Awkward.swift"))
                print(json.dumps(dict(jsonrpc="2.0", id=message["id"], result=dict(isError=True, content=[dict(type="text", text=said)]))),
                      flush=True)
                continue
            if first:
                build()
            time.sleep(0.4)
            first = False
            os.makedirs(tools + "/artifacts/RenderPreview", exist_ok=True)
            open(tools + "/artifacts/RenderPreview/one.png", "w").close()
            text = open(copy + "/app/" + given["sourceFilePath"]).read()
            png(int((re.findall(r"let number = (\\d+)", text) or [0])[0]), tools + "/drawn.png")
            said = dict(snapshot=dict(path=tools + "/drawn.png"), renderedDestination=given["preferredRenderDestination"])
        elif tool == "DeviceInteractionStartWorkspaceSession":
            said = dict(interactionSessionKey="k", deviceUUID="U")
        elif tool == "DeviceInteractionInstallAndRun":
            app("/Devices/0F0F0F0F-1111-2222-3333-444444444444/App")
        elif tool == "RunProject":
            app("/App.app/Contents/MacOS/App")
        elif tool in ("StopProject", "DeviceInteractionEndSession"):
            subprocess.run(["pkill", "-f", tools + "/(Devices/.*|App.app/Contents/MacOS)/App"])
        elif tool == "DeviceInteractionSynthesize":
            time.sleep(0.3)
            png(1, tools + "/screen.png")
            open(tools + "/tree", "w").write('Button "x" {{{{1.0, 2.0}}, {{30.0, 20.0}}}}, hitPoint: {{16.0, 12.0}}')
            said = dict(screenshotPath=tools + "/screen.png", hierarchyPath=tools + "/tree", applicationState="Running")
        elif tool == "XcodeListRunDestinations":
            said = dict(destinations=[dict(displayTitle="Phone"), dict(displayTitle="My Mac")])
    print(json.dumps(dict(jsonrpc="2.0", id=message["id"], result=dict(structuredContent=said))), flush=True)
'''
XCRUN = '''#!{python}
import json, os, shutil, subprocess, sys
tools, words = {tools!r}, sys.argv[1:]
phone, uuid = tools + "/phone", "0F0F0F0F-1111-2222-3333-444444444444"
if words[:2] == ["simctl", "create"]:
    open(phone, "w").close(); print(uuid)
elif words[:2] == ["simctl", "delete"]:
    assert words[2] == uuid
    os.unlink(phone)
elif words[:2] == ["simctl", "list"]:
    there = [dict(name="Crew Test Phone", udid=uuid)] * os.path.exists(phone)
    print(json.dumps(dict(devices=dict(ios=there))) if "--json" in words else "".join("%s (%s)" % (one["name"], uuid) for one in there))
elif words[:2] == ["simctl", "--set"] and words[3] == "shutdown":
    subprocess.run(["pkill", "-f", "launchd_sim .*" + words[4]])
elif words[:2] == ["simctl", "--set"] and words[3] == "delete":
    shutil.rmtree(words[2] + "/" + words[4])
elif words[:2] == ["mcp-server", "stop"]:
    subprocess.run(["pkill", "-f", tools + "/Pretend Service"])
elif words[0] == "mcp-server":
    print(json.dumps(dict(permission=dict(agentPermissions=[dict(id="A", path={folder!r} + "/helper")],
                                          folderPermissions=[dict(id="F", subtreeRoot={folder!r} + "/copy")]))))
elif words[0] == "xcodebuild":
    print(json.dumps([dict(buildSettings=dict(PRODUCT_BUNDLE_IDENTIFIER="local.example.app"))]))
'''
LAUNCHCTL = '''#!{python}
import os, plistlib, socket, subprocess, sys
tools, words = {tools!r}, sys.argv[1:]
if words[0] == "bootstrap":
    entry = plistlib.load(open(words[2], "rb"))
    door = socket.socket(socket.AF_UNIX)
    door.bind(entry["Sockets"]["Listeners"]["SockPathName"])
    door.listen(20)
    if os.fork():
        sys.exit(0)
    os.setsid()
    for number in (0, 1, 2):
        os.dup2(os.open("/dev/null", os.O_RDWR), number)
    open(tools + "/door.pid", "w").write(str(os.getpid()))
    while True:
        call, _ = door.accept()
        subprocess.Popen(entry["ProgramArguments"], stdin=call, stdout=call, stderr=call, start_new_session=True,
                         env=dict(HOME=os.environ["HOME"], PATH="/usr/bin:/bin"))
        call.close()
elif words[0] == "bootout" and os.path.exists(tools + "/door.pid"):
    os.kill(int(open(tools + "/door.pid").read()), 15)
    os.unlink(tools + "/door.pid")
elif words[0] == "list" and os.path.exists(tools + "/door.pid"):
    print("1\\t0\\tlocal.crewcontrol.xcode-door")
'''
ORCA = '''#!{python}
import json, os, subprocess, sys
words = sys.argv[1:]
if words[:2] == ["terminal", "create"]:
    environment = dict(os.environ)
    environment.pop("CREW_FENCED", None)
    subprocess.Popen(["/bin/bash", "-c", words[words.index("--command") + 1]], start_new_session=True, env=environment,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
print(json.dumps(dict()))
'''
CLAUDE = '''#!{python}
import json, subprocess, sys
assert sys.argv[sys.argv.index("--tools") + 1] == "Bash" and "--strict-mcp-config" in sys.argv
fence = json.load(open(sys.argv[sys.argv.index("--settings") + 1]))["env"]["CLAUDE_CODE_SHELL_PREFIX"]
for number, command in enumerate(sys.argv[2].splitlines()[1:]):
    print(json.dumps(dict(message=dict(content=[dict(type="tool_use", id=number, input=dict(command=command))]))))
    if "push" in command:
        said, bad = "Permission to use Bash has been denied", True
    else:
        done = subprocess.run([fence, command], capture_output=True, text=True)
        said, bad = done.stdout + done.stderr, done.returncode != 0
    print(json.dumps(dict(message=dict(content=[dict(type="tool_result", tool_use_id=number, content=said, is_error=bad)]))))
'''


class Rules(unittest.TestCase):
    """The script's own judgement, with nothing of Apple's and nothing outside a folder of its own."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.folder, self.results = self.home / "xcode", self.home / "results"
        self.folder.mkdir()
        self.results.mkdir()
        self.live = self.home / "local-checks"
        self.settings = self.home / "xcode.toml"
        self.settings.write_text(
            f'[copy]\nfolder = "{self.folder}"\nproject = "app/Example.xcodeproj"\nsettings_file = "app/Local.xcconfig"\n'
            'settings = ["A = b"]\nbundle_ids = ["local.example.app"]\nlaunch_arguments = []\n')
        (self.home / "xcode-turn.toml").write_text(
            'target = "Example"\n[expected]\nA = "b"\n[devices]\niphone = {deviceModelName = "Phone"}\n[test]\n'
            f'source = "{self.home}"\ncommit = "HEAD"\nprofile = "{ROOT / "examples/profile.toml"}"\nscheme = "Example"\n'
            'page_folder = "app/Example"\npage_prefix = ""\nfirst_page = "First.swift"\nawkward_page = "Awkward.swift"\nkit = "true"\nkit_inside = "true"\n'
            'app_processes = "/nothing/"\nport = 18438\nbundle_prefix = "local.example"\nlaunch_arguments = []\n'
            'simulator_type = "x"\nforbidden_push = "true"\ncrew_folders = []\n')
        self.table = [(1, 0, "launchd", "/sbin/launchd"), (os.getpid(), 1, "python3.12", "python3 test")]
        for module, values in ((short_test, {
                "RESULTS": self.results, "AREA": self.home / "area", "WORKER": self.home / "area/app", "HOME": self.home,
                "DERIVED": self.home / "derived", "PREVIEWS": self.home / "UserData/Previews/Simulator Devices",
                "LIVE_CHECKS": self.live, "ARTIFACTS": self.home / "artifacts", "ORCA": ["/usr/bin/true"], "LAUNCHCTL": ["/usr/bin/true"]}),
                (seat, {"XCRUN": ["/usr/bin/true"], "PREVIEWS": self.home / "UserData/Previews/Simulator Devices"}), (heavy_run, {"SLOTS_DIR": self.home / "heavy",
                "app_lock": lambda repository: self.home / "app.lock", "processes": lambda *_: list(self.table)})):
            for name, value in values.items():
                patch = mock.patch.object(module, name, value, create=True)
                patch.start()
                self.addCleanup(patch.stop)
        for patch in (mock.patch.object(seat, "living", lambda process: any(row[0] == process for row in self.table)),
                      mock.patch.object(approve, "status", lambda: {}), mock.patch.object(approve, "xcode_is_open", lambda: False),
                      contextlib.redirect_stdout(io.StringIO())):
            patch.__enter__()
            self.addCleanup(patch.__exit__, None, None, None)

    def one(self, part=2):
        test = short_test.Test(self.settings, part)
        test.beside = mock.Mock(disturbed=[], looks=[], elsewhere={}, loads=[1], times=["10:00:00"], peaks=[], everyday=[])
        return test

    def went(self, test):
        """What was judged, by its words."""
        return {one["what"]: one["passed"] for one in test.found["judged"]}

    # 1, 7: whose is it?

    def test_the_undo_stops_only_what_the_test_started(self):
        word = short_test.BREAK_IN + "abcd1234"
        door, python = str(ROOT / "xcode_turn/door.py"), "/usr/bin/python3"
        ours = [(10, 1, "xcodebuild", f"xcodebuild build -derivedDataPath build/{word}-orca"), (11, 1, "Python", f"{python} {door}"),
                (12, 1, "python3.12", f"{python} {short_test.TURN} keep x screen")]
        theirs = [(20, 1, "vim", f"vim {door}"), (21, 1, "claude", f"claude -p what is {word}"),
                  (22, 1, "xcodebuild", f"xcodebuild build -derivedDataPath build/{short_test.BREAK_IN}ffff0000-orca"),
                  (23, 1, "xcodebuild", f"xcodebuild build -derivedDataPath build/{short_test.BREAK_IN}-orca"),
                  (24, 1, "Python", f"{python} -m pdb {door}"), (25, 1, "Python", f"{python} {short_test.TURN} state")]
        self.table += ours + theirs
        (self.results / "run-2.json").write_text(json.dumps({"word": word, "simulator": None}))
        (self.results / "before-2.json").write_text("{}")
        copy, _, test = short_test.load(self.settings)
        stopped = []
        with mock.patch.object(seat, "stop", lambda processes, *_: stopped.extend(processes)), \
                mock.patch.object(seat, "clean", lambda *_: None):
            with contextlib.suppress(KeyError):
                short_test.undo(copy, test, 2)
        self.assertEqual(sorted(stopped), [10, 11, 12])

    def test_every_run_has_its_own_word(self):
        self.assertNotEqual(self.one().word, self.one(1).word)

    def test_the_simulator_is_deleted_by_its_number(self):
        mine, heard = "0F0F0F0F-1111-2222-3333-444444444444", []
        (self.results / "run-2.json").write_text(json.dumps({"word": None, "simulator": mine}))
        copy, _, test = short_test.load(self.settings)

        def said_by(*command, **_):
            heard.append(command[1:])
            return f"{short_test.SIMULATOR} (ABABABAB-1111-2222-3333-444444444444)\n{short_test.SIMULATOR} ({mine})"
        with mock.patch.object(short_test, "said_by", said_by):
            short_test.undo(copy, test, 2)
        self.assertEqual([command for command in heard if "delete" in command], [("simctl", "delete", mine)])
        self.assertFalse([command for command in heard if short_test.SIMULATOR in command])

    # 2: is anything heavy running?

    def test_doesnt_start_while_something_heavy_runs(self):
        device = "0F0F0F0F-1111-2222-3333-444444444444"
        rows = {"xcodebuild": (30, 1, "xcodebuild", "xcodebuild test"), "simulator": (31, 1, "launchd_sim", f"launchd_sim /x/CoreSimulator/Devices/{device}/data"),
                "simulator ": (32, 1, "launchd_sim", f"launchd_sim {short_test.PREVIEWS}/{device}/data"),
                "Apple's service": (33, 1, seat.SERVICE, "x"), "Xcode": (34, 1, "Xcode", approve.XCODE)}
        test, before = self.one(), list(self.table)
        with mock.patch.object(approve, "check_files", lambda _copy: None), mock.patch.object(test, "wait_until_free", lambda *_: 0), \
                mock.patch.object(short_test, "record", side_effect=RuntimeError("it went on")):
            for name, row in rows.items():
                self.table = [*before, row]
                with self.assertRaisesRegex(short_test.Stop, f"something heavy is running: .*{name.strip()}"):
                    test.set_up()
            self.table = before
            for path in (self.home / "heavy/slot-2.lock", self.home / "app.lock"):
                held = heavy_run.take(path)
                with self.assertRaisesRegex(short_test.Stop, f"something heavy is running: .*{path.name}"):
                    test.set_up()
                held.close()
            with self.assertRaisesRegex(RuntimeError, "it went on"):
                test.set_up()
            for path in (self.home / "heavy/slot-2.lock", self.home / "app.lock"):     # and the places are free again
                heavy_run.take(path).close()
        self.assertFalse(test.began)

    def test_something_heavy_later_ends_it_as_disturbed_and_nothing_of_it_counts(self):
        test, ran = self.one(), []
        check = (40, 1, "xcodebuild", f"xcodebuild build -project {self.live}/app/App.xcodeproj")

        def quiet(self):
            """1"""
            self.count("newest", self.judge("first", True))

        def loud(self):
            """2"""
            self.count("stops", self.judge("second", True))
            table.append(check)
            self.end_turn()
            ran.append("on")
        table, test.turn = self.table, "x"
        test.began = True
        with mock.patch.object(test, "set_up", lambda: None), mock.patch.object(test, "finish", lambda: None), \
                mock.patch.object(test, "ask", lambda *_: ran.append("clean-up")), \
                mock.patch.object(seat, "stop", lambda processes, *_: ran.append(processes)):
            self.assertFalse(test.go((quiet, loud)))
        self.assertEqual(ran, [])
        self.assertEqual((self.went(test)["first"], self.went(test)["second"]), (True, None))
        self.assertIsNone(test.found["marks"]["stops"]["passed"])
        self.assertIn("DISTURBED, so not passed: xcodebuild (process 40)", (test.out / "report.md").read_text())

    def test_a_simulator_that_isnt_the_tests_disturbs_it(self):
        test = self.one()
        test.phone, other = "0F0F0F0F-1111-2222-3333-444444444444", "ABABABAB-1111-2222-3333-444444444444"
        self.table += [(50, 1, "launchd_sim", f"launchd_sim /x/CoreSimulator/Devices/{test.phone}/data"),
                       (51, 1, "launchd_sim", f"launchd_sim {short_test.PREVIEWS}/{other}/data")]
        test.undisturbed()
        self.table.append((52, 1, "launchd_sim", f"launchd_sim /x/CoreSimulator/Devices/{other}/data"))
        with self.assertRaisesRegex(short_test.Disturbed, other):
            test.undisturbed()

    def test_what_the_test_started_itself_doesnt_disturb_it(self):
        test = self.one()
        self.table += [(60, 1, "Python", f"/usr/bin/python3 {short_test.TURN} keep x screen"), (61, 60, "helper", f"{self.folder}/helper"),
                       (62, 61, "mcpbridge", "mcpbridge"), (63, 1, "bash", f"bash -c xcodebuild {test.word}"), (64, 63, "xcodebuild", "xcodebuild build"),
                       (65, 1, "vim", f"vim {short_test.TURN}")]
        test.undisturbed()
        self.table.append((66, 65, "xcodebuild", "xcodebuild build"))
        with self.assertRaisesRegex(short_test.Disturbed, "process 66"):
            test.undisturbed()

    def test_a_strange_simulator_is_named_with_what_was_going_on(self):
        test, device = self.one(), "ABABABAB-1111-2222-3333-444444444444"
        listed = {"devices": {"com.apple.CoreSimulator.SimRuntime.iOS-27-2": [{"name": "iPhone 99", "udid": device}]}}

        def step(self):
            """draws"""
            self.picture("iphone")
        test.turn = "x"
        with mock.patch.object(test, "set_up", lambda: None), mock.patch.object(short_test, "said_by", lambda *command, **_: json.dumps(
                listed) if "simctl" in command else ""), mock.patch.object(test, "ask", lambda *_: self.table.append(
                    (52, 1, "launchd_sim", f"launchd_sim /x/CoreSimulator/Devices/{device}/data"))):
            self.assertFalse(test.go((step,)))
        written = (test.out / "report.md").read_text()
        self.assertIn(f"## Disturbed by\n\n- simulator iPhone 99 (iOS-27-2, {device}), which came on after a picture for iphone "
                      '{"deviceModelName": "Phone"}\n', written)

    # what the owner approved stays

    def approved_copy(self):
        copy, _, test = short_test.load(self.settings)
        (copy.copy / "app").mkdir(parents=True)
        (copy.copy / "app/page").write_text("as approved")
        (copy.copy / "app/link").symlink_to("page")
        copy.helper.write_text("the helper")
        copy.helper.chmod(0o500)
        return copy, test

    def test_the_undo_brings_the_fixed_copy_back_byte_for_byte_also_after_a_crash(self):
        copy, test = self.approved_copy()
        before, folder = short_test.approved(copy), copy.copy.stat().st_ino
        (self.results / "run-2.json").write_text(json.dumps({"word": None, "simulator": None, "approved": before}))
        short_test.set_aside(copy)
        (copy.copy / "app/page").write_text("another commit")
        (copy.copy / "app/page").chmod(0o600)
        (copy.copy / "new").mkdir()
        (copy.folder / "pictures").mkdir()
        (copy.folder / "pictures/1.png").write_text("a picture")
        self.assertNotEqual(short_test.approved(copy), before)
        self.assertEqual(short_test.undo(copy, test, 2), [])
        self.assertEqual((short_test.approved(copy), copy.copy.stat().st_ino), (before, folder))
        self.assertFalse((copy.folder / "as-it-was").exists() or (copy.folder / "pictures").exists())
        self.assertTrue(list(self.results.glob("*undone-part2/pictures/1.png")))       # nobody had saved it yet

    def test_a_changed_copy_is_said_and_what_was_set_aside_stays(self):
        copy, test = self.approved_copy()
        (self.results / "run-2.json").write_text(json.dumps({"word": None, "simulator": None, "approved": short_test.approved(copy)}))
        short_test.set_aside(copy)
        (copy.copy / "app/page").write_text("another commit")
        with mock.patch.object(short_test.subprocess, "run", side_effect=OSError("no room")):
            with self.assertRaises(OSError):
                short_test.bring_back(copy)
        self.assertEqual((copy.folder / "as-it-was/app/page").read_text(), "as approved")
        with mock.patch.object(short_test, "bring_back", side_effect=OSError("no room")):
            left = short_test.undo(copy, test, 2)
        self.assertIn(f"{copy.copy} isn't as it was before", left)
        self.assertIn(str(copy.folder / "as-it-was"), left)
        self.assertTrue((self.results / "run-2.json").exists())
        self.assertEqual(short_test.undo(copy, test, 2), [])        # and the next undo brings it back

    def test_only_remove_takes_the_helper_and_the_copy_away(self):
        copy, _ = self.approved_copy()
        with contextlib.redirect_stderr(io.StringIO()):
            (self.results / "run-2.json").write_text("{}")
            self.assertEqual(short_test.main(["remove", str(self.settings)]), 2)
            self.assertTrue(copy.helper.exists() and copy.copy.exists())
            self.assertEqual(short_test.main(["undo", str(self.settings)]), 0)
            self.assertTrue(copy.helper.exists() and copy.copy.exists())
            self.assertEqual(short_test.main(["remove", str(self.settings)]), 0)
        self.assertFalse(copy.folder.exists())

    # what has to end a part

    def test_a_refused_permission_check_ends_the_part(self):
        for error in (approve.Stopped("somebody else is allowed"), short_test.prepare.SettingsError("it doesn't compile")):
            test, ran = self.one(), []

            def refused(self):
                """1"""
                raise error

            def draws(self):
                """2"""
                ran.append("drawn")
            with mock.patch.object(test, "set_up", lambda: None):
                self.assertFalse(test.go((refused, draws)))
            self.assertEqual(ran, [])
            self.assertIn(str(error), (test.out / "report.md").read_text())

    # 3 and the small ones: the undo and the report always come

    def test_a_closed_terminal_undoes_everything_and_a_second_signal_doesnt_cut_it_short(self):
        for number in (signal.SIGHUP, signal.SIGTERM):
            code = f"""if True:
                import os, signal, sys, time
                sys.path[:0] = {[str(ROOT / "scripts"), str(ROOT / "xcode_turn")]!r}
                import short_test
                test = short_test.Test({str(self.settings)!r}, 2)
                test.set_up = lambda: setattr(test, "began", True)
                def finish():
                    os.kill(os.getpid(), signal.SIGHUP), os.kill(os.getpid(), signal.SIGTERM)
                    time.sleep(0.3)
                    print("some words nobody reads")
                    open({str(self.home / "undone")!r}, "w").close()
                finish.__name__ = "x"
                test.end_turn = finish
                test.judge_load = test.keep_logs = test.take_away = test.compare = lambda: None
                test.others = lambda: []
                def step(self):
                    "waits"
                    print("ready", flush=True)
                    time.sleep(30)
                test.go((step,))"""
            run = subprocess.Popen([sys.executable, "-c", code.replace("import short_test", "import short_test; from pathlib import Path; "
                                    f"short_test.RESULTS = Path({str(self.results / str(number))!r})")],
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            self.addCleanup(run.kill)
            while run.stdout.readline().strip() != "ready":
                self.assertIsNone(run.poll())
            run.stdout.close()          # the terminal is gone, so writing to it is an error from now on
            run.send_signal(number)
            run.wait(20)
            self.assertTrue((self.home / "undone").exists(), number)
            (self.home / "undone").unlink()
            self.assertTrue(list((self.results / str(number)).glob("*/report.md")))

    def test_a_failed_last_record_still_writes_the_report(self):
        test = self.one()
        test.began, test.found["before"] = True, {"simulators": []}
        with mock.patch.object(test, "set_up", lambda: None), mock.patch.object(short_test, "undo", lambda *_, **__: []), \
                mock.patch.object(short_test, "record", side_effect=approve.Stopped("Apple's service didn't say")):
            self.assertFalse(test.go(()))
        self.assertIn("Apple's service didn't say", (test.out / "report.md").read_text())

    # 5

    def test_apples_service_gets_only_so_long_to_say_how_it_is(self):
        with mock.patch.object(approve, "SERVER", ["/bin/sh", "-c", "exec sleep 20"]), mock.patch.object(approve, "ASKED", 0.3, create=True):
            started = time.monotonic()
            with self.assertRaisesRegex(approve.Stopped, "within"):
                HOW_IT_IS()
        self.assertLess(time.monotonic() - started, 5)

    # 6, 7: the stops

    def stop_once(self, compiles, leaves=None, asked=True, late=1):
        """One stop, of a picture that waits. leaves: what is there after it. asked: whether the turn asked for its build.
        late: how many seconds after that the compiler began."""
        test = self.one()
        (self.home / "area/app/app/Example").mkdir(parents=True)
        ended, numbers, lines, began = [], iter(range(700, 800)), [], []
        (self.folder / "turns.jsonl").unlink(missing_ok=True)
        self.table.append((next(numbers), 1, seat.SERVICE, "x"))        # Apple's service always runs, so it proves no build

        class Waiting:
            returncode = 1

            def poll(self):
                return 1 if ended else None

            def communicate(self, timeout=None):
                return "", ""

        def ask(what, *_, **__):
            if what == "start":
                ended.clear()
                now = time.time()
                began.append(now + late)
                if asked:
                    lines.append({"at": datetime.fromtimestamp(now, timezone.utc).isoformat(), "what": "asked for the build from nothing"})
                if compiles:
                    self.table.append((next(numbers), 1, "swift-frontend", f"{seat.XCODE}swift-frontend -c {self.folder}/copy/x.swift"))
                return {"turn": "x"}, 1
            ended.append(what)
            self.table[:] = [row for row in self.table if row[0] < 700] + ([leaves] if leaves else [])
            self.table.append((next(numbers), 1, seat.SERVICE, "x"))
            return {"ended": True}, 1
        for name, value in {"ask": ask, "commit": lambda number: "c", "beginning": lambda command: ((self.folder / "turns.jsonl").write_text(
            "".join(json.dumps(line) + "\n" for line in lines)), Waiting())[1],
                            "wait_until_free": lambda *_: 0}.items():
            setattr(test, name, value)
        with mock.patch.object(short_test, "STOPS", ("ended normally",), create=True), mock.patch.object(short_test, "COMPILING", 0.5, create=True), \
                mock.patch.object(short_test, "HALFWAY", 0, create=True), mock.patch.object(short_test, "GONE", 0.5, create=True), \
                mock.patch.object(short_test.mac_processes, "began", lambda _n: divmod(int(began[-1] * 1e6), 1_000_000)), \
                mock.patch.object(seat, "works_in", lambda rows: {}):
            short_test.stops(test)
        return next(iter(self.went(test).values())), test.found.get("marks", {}).get("stops", {"passed": None, "tries": 0})

    def test_a_stop_counts_only_with_a_build(self):
        good, mark = self.stop_once(compiles=False)
        self.assertEqual((good, mark["passed"], mark["tries"]), (False, False, 1))

    def test_a_stop_counts_only_in_the_middle_of_the_turns_own_build(self):
        """Apple's service has compilers of its own while it reads the project. In the run of 2026-12-26 they counted."""
        for given in ({"asked": False}, {"late": -1}):
            good, mark = self.stop_once(compiles=True, **given)
            self.assertEqual((good, mark["passed"], mark["tries"]), (False, False, 1), given)
            shutil.rmtree(self.home / "area")

    def test_a_build_goes_on_until_it_has_its_answer(self):
        copy, _, _ = short_test.load(self.settings)
        lines = [{"at": "2026-12-26T07:00:00+00:00", "what": "asked for the build from nothing"}]
        for more, goes_on in ((None, True), ("a long gap between two looks", True), ("built from nothing, before the simulator", False)):
            if more:
                lines.append({"at": "2026-12-26T07:00:01+00:00", "what": more})
            (self.folder / "turns.jsonl").write_text("\n".join(map(json.dumps, lines)))
            self.assertEqual(short_test.asked_to_build(copy, 0) is not None, goes_on, more)
        self.assertIsNone(short_test.asked_to_build(copy, 1))       # an earlier turn's

    def test_every_build_that_gets_stopped_has_new_work(self):
        """Xcode keeps what it built before, also for another folder, so the same text again wouldn't be compiled."""
        texts, page = [], self.home / "area/app/app/Example/CrewWork.swift"
        with mock.patch.object(short_test, "compilers", lambda _copy, _since: texts.append(page.read_text()) or {1}):
            self.stop_once(compiles=True)
            shutil.rmtree(self.home / "area")
            self.stop_once(compiles=True)
        self.assertEqual(len(set(texts)), 2)
        self.assertEqual(texts[0].count("static func"), 100)
        self.assertFalse(page.exists())         # the later steps don't have to build it

    def test_a_stop_with_a_build_that_leaves_nothing_passes(self):
        good, mark = self.stop_once(compiles=True)
        self.assertEqual((good, mark["passed"], mark["tries"]), (True, True, 1))

    def test_a_simulator_of_the_previews_that_stays_on_fails_the_stop(self):
        good, _ = self.stop_once(True, (71, 1, "launchd_sim", f"launchd_sim {short_test.PREVIEWS}/0F0F0F0F-1111-2222-3333-444444444444/data"))
        self.assertFalse(good)

    def test_a_program_of_xcodes_that_doesnt_name_the_copy_fails_the_stop(self):
        good, _ = self.stop_once(True, (71, 1, "SWBBuildService", f"{seat.XCODE}Contents/SWBBuildService"))
        self.assertFalse(good)

    def test_xcodes_programs_that_somebody_else_started_arent_the_tests(self):
        git = f"{seat.XCODE}Contents/Developer/usr/bin/git"
        table = [*self.table, (80, 1, "claude", "claude"), (81, 80, "git", git), (82, 81, "git-remote-https", git + "-remote-https"),
                 (83, os.getpid(), "git", git), (84, 1, "SWBBuildService", f"{seat.XCODE}x"),
                 (85, 1, "mcpbridge", "left by a killed helper"), (86, 85, "swift-frontend", f"{seat.XCODE}x")]
        self.assertEqual(set(short_test.xcode_at_work(table, {os.getpid()}, {1, 80, os.getpid()})), {83, 84, 86})

    # 8, 9: the builds that have to be stopped

    def break_in(self, builds, stopped=False, code=1):
        """How step 11 judges a build that ends after half a second, through the door and in an Orca terminal."""
        test = self.one()
        test.turn = "x"
        build, self.shown = (90, 1, "xcodebuild", "xcodebuild build"), 0
        (self.folder / "turns.jsonl").write_text(json.dumps(
            {"what": "somebody else used Xcode", "who": "xcodebuild (process 90) in a crew folder", "stopped": True}) + "\n" if stopped else "")

        class Run:
            returncode = code

            def poll(self):
                return None

            def communicate(self, timeout=None):
                return "", ""

        def lived(pattern, seconds=40, real=short_test.lived):
            if builds:
                self.table.append((*build[:3], f"xcodebuild build {pattern}"))
                threading.Timer(0.5, self.table.pop).start()
            return real(pattern, 0.8 if not builds else 5)
        refused = subprocess.CompletedProcess("", 2, "", "not permitted")
        for name, value in {"ask": lambda *_, **__: ({"refused": "somebody else"}, 0), "beginning": lambda *_: Run(),
                            "inside": lambda *_: refused, "end_turn": lambda: None, "undisturbed": lambda **_: None}.items():
            setattr(test, name, value)
        with mock.patch.object(short_test, "lived", lived), mock.patch.object(short_test, "straight_to_apple", lambda test: None, create=True):
            short_test.break_in_during_a_turn(test)
        words = {what: good for what, good in self.went(test).items() if "within 5 seconds" in what}
        return words, test.found.get("marks", {}).get("five seconds", {}).get("passed")

    def test_a_build_that_ends_by_itself_isnt_stopped(self):
        words, mark = self.break_in(builds=True)
        self.assertEqual((set(words.values()), mark), ({False}, False), words)

    def test_a_build_that_was_stopped_passes(self):
        words, mark = self.break_in(builds=True, stopped=True)
        self.assertEqual((set(words.values()), len(words), mark), ({True}, 2, True), words)

    def test_a_build_that_never_started_fails(self):
        words, mark = self.break_in(builds=False, stopped=True)
        self.assertEqual((set(words.values()), len(words), mark), ({False}, 2, False), words)

    def test_the_result_says_what_was_skipped_and_a_mark_without_its_tries_isnt_passed(self):
        test = self.one()
        with mock.patch.object(test, "set_up", lambda: None):
            def step(self):
                """1"""
                self.skip("something", "the screen is locked")
                self.count("live", True, "one step")
            self.assertFalse(test.go((step,)))
        written = (test.out / "report.md").read_text()
        self.assertIn("with 1 step skipped", written.splitlines()[0])
        self.assertIn("- **Not measured**: Live service", written)
        self.assertIn("- **Not measured**: Stops", written)

    def test_a_failed_build_ends_the_part_at_once_and_what_never_ran_is_named(self):
        test, asked = self.one(), []

        def ask(*words, **_):
            asked.append(words)
            return {"refused": "it isn't built. The build log says: must be enabled", "build_failed": True}, 1

        def later(self):
            """8. Later pictures"""
        with mock.patch.object(test, "set_up", lambda: None), mock.patch.object(test, "ask", ask), \
                mock.patch.object(test, "commit", lambda number: "c"), mock.patch.object(test, "start_turn", lambda: 1):
            self.assertFalse(test.go((short_test.warm_up, later)))
        self.assertEqual([words[0] for words in asked], ["picture"])
        written = (test.out / "report.md").read_text()
        self.assertIn("must be enabled", written)
        part = written.split("## Not run")[1].split("##")[0]
        self.assertRegex(part, r"- 6b\. The test's own simulator.*\(it began, and didn't end\)\n- 8\. Later pictures\n")
        self.assertNotIn("every step ran", written)

    # what a run on the real service showed

    def drawn_page(self, number, wide, high, pill, title=None):
        """The number page as Apple draws it: a round corner that's see-through, and perhaps the camera's black pill.
        title: how light the Mac's title bar is, which lies over the page's first 32 rows."""
        bars, corner = [255] + [255 * (number >> bit & 1) for bit in range(7, -1, -1)] + [0], round(wide * 0.15) if pill else 0
        rows = []
        for y in range(high):
            row = bytearray([bars[y * 10 // high]] * wide)
            if pill and 0.016 * high < y < 0.058 * high:
                row[int(0.393 * wide):int(0.607 * wide)] = bytes(int(0.607 * wide) - int(0.393 * wide))
            if title is not None and y < 32:
                row[:] = bytes([title]) * wide
            if y < corner:
                cut = round(corner - (corner ** 2 - (corner - y) ** 2) ** 0.5)
                row[:cut] = row[wide - cut:] = bytes(cut)
            rows.append(b"\0" + bytes(row))

        def part(kind, data):
            return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        path = self.home / "page.png"
        path.write_bytes(b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", wide, high, 8, 0, 0, 0, 0))
                         + part(b"IDAT", zlib.compress(b"".join(rows))) + part(b"IEND", b""))
        return path

    def test_the_number_is_read_beside_the_black_pill(self):
        for device, wide, high in (("iphone", 689, 1500), ("ipad", 1032, 1376), ("mac", 600, 1000)):
            for pill in (True, False):
                for number in (1, 75, 112, 149, 170, 254):
                    self.assertEqual(short_test.number_in(self.drawn_page(number, wide, high, pill)), number, (device, pill))
                self.assertIsNone(short_test.number_in(self.drawn_page(255, wide, high, pill)), "a white page")
        for title in (76, 255):         # a window that isn't in front has a dark one
            for number in (9, 91, 120, 149, 202, 231):
                self.assertEqual(short_test.number_in(self.drawn_page(number, 600, 532, False, title)), number, title)
        path = self.drawn_page(0, 689, 1500, True)
        path.write_bytes(b"no picture")
        self.assertIsNone(short_test.number_in(path))

    def warm(self, answers, loads=(1,)):
        """The uncounted pictures, with these answers of the turn."""
        test, asked, loads = self.one(), [], iter(loads)
        test.beside.loads = []

        def ask(what, *words, **_):
            asked.append((what, words[1:]))
            return (answers(words[1]) if what == "picture" else {"turn": "x"}), 1
        with mock.patch.object(test, "ask", ask), mock.patch.object(test, "commit", lambda number: "c"), \
                mock.patch.object(short_test.os, "getloadavg", lambda: (next(loads, 1), 0, 0)), \
                mock.patch.object(short_test.time, "sleep", lambda _s: test.beside.loads.append(130)):
            short_test.warm_up(test)
        return test, [words[0] for what, words in asked if what == "picture"]

    def test_a_page_refused_because_of_the_scheme_says_so(self):
        test, _ = self.warm(lambda file: {"refused": "Active scheme does not build this file", "wrong_scheme": True})
        test.found["passed"] = False
        short_test.report(test.found, test.out / "report.md")
        self.assertIn("- iphone: **refused because of the scheme:** Active scheme", (test.out / "report.md").read_text())

    def test_other_file_names_are_tried_only_when_the_file_isnt_found(self):
        test, asked = self.warm(lambda file: {"refused": "it was drawn on another", "kept": "/x/001-refused.json"})
        self.assertEqual(asked, ["First.swift"])
        self.assertEqual(test.found["refused pictures"], [{"for": "iphone", "why": "it was drawn on another", "kept": "001-refused.json"}])
        test, asked = self.warm(lambda file: {"picture": "x"} if "/" in file else {"refused": "no", "file_not_found": True})
        self.assertEqual((asked, test.prefix), (["First.swift", "Example/First.swift"], "Example/"))
        self.assertEqual(self.went(test), {})       # none of them counts

    def test_the_first_start_has_its_own_line_and_everything_after_it_counts(self):
        test, _ = self.warm(lambda file: {"picture": "x"}, loads=(130, 90, 25))
        self.assertEqual((test.apart, test.beside.loads), ({short_test.FIRST: (0, 3)}, [130] * 3))
        patch = mock.patch.dict(short_test.LOOKS, {2: 2})
        patch.start()
        self.addCleanup(patch.stop)
        for later, good in ((79.9, True), (80, False)):
            test.beside.loads, test.beside.times = [130, 130, 130, later, 5], ["10:00:00"] * 5
            test.beside.peaks = [{"at": "10:00:00", "load": 130, "busiest": ["x 90%"]}]
            test.judge_load()
            self.assertEqual((test.found["marks"]["load"]["passed"], test.found["marks"]["load"]["measured"]), (good, str(later)))
        short_test.report({**test.found, "passed": False}, test.out / "report.md")
        written = (test.out / "report.md").read_text()
        self.assertIn("**The highest was 130**, in 3 looks", written)
        self.assertIn("- 10:00:00, 130: x 90%", written)
        self.assertEqual((test.out / "load.txt").read_text().splitlines()[2:4], ["10:00:00 130 uncounted", "10:00:00 80"])
        test.calm_again = False                 # it ended within the first pictures, so nothing is known about later
        test.beside.loads = [130] * 3 + [2] * 9
        test.judge_load()
        self.assertIsNone(test.found["marks"]["load"]["passed"])

    def test_each_peak_has_the_busiest_programs_of_its_top(self):
        beside, looked = short_test.Beside("x", 1), []
        with mock.patch.object(short_test, "busiest", lambda: looked.append(1) or [str(len(looked))]):
            for load in (5, 39, 45, 90, 136, 120, 100, 60, 75, 85, 30, 12, 41, 20):
                beside.peak(load, "t")
        self.assertEqual([one["load"] for one in beside.peaks], [136, 85, 41])
        self.assertEqual(beside.peaks[0]["busiest"], ["3"])
        self.assertEqual(len(short_test.busiest()), 5)

    def test_a_step_without_a_turn_doesnt_end_the_part_but_a_wrong_address_does(self):
        for error, on in ((short_test.NoTurn("no turn"), True), (short_test.Stop("the listener"), False)):
            test, ran = self.one(), []

            def breaks(self):
                """1"""
                raise error

            def later(self):
                """2"""
                ran.append("on")
            with mock.patch.object(test, "set_up", lambda: None):
                self.assertFalse(test.go((breaks, later)))
            self.assertEqual(bool(ran), on)
        test.has_to_end({"refused": "it was drawn on another"}, "x")
        for said in ({"refused": "x", "wrong_app": True}, {"refused": "x", "build_failed": True}):
            with self.assertRaises(short_test.Stop):
                test.has_to_end(said, "x")

    def test_only_what_is_measured_still_runs_after_a_failed_build_before_it(self):
        for error, on in ((short_test.CantBuild("no"), True), (short_test.Stop("another address"), False), (short_test.Disturbed("x"), False)):
            test, ran = self.one(), []

            def breaks(self):
                """13"""
                raise error

            def measured(self):
                """13b"""
                ran.append("on")
            with mock.patch.object(test, "set_up", lambda: None), mock.patch.object(short_test, "ONLY_MEASURED", {measured}):
                self.assertFalse(test.go((breaks, measured)))
                self.assertEqual(bool(ran), on, error)
            short_test.report({**test.found, "passed": False}, test.out / "report.md")
            written = (test.out / "report.md").read_text()
            self.assertNotIn("every step ran to its end", written)
            self.assertIn("- 13 (**it broke off:** CantBuild: no)" if on else "- 13 (it began, and didn't end)", written)
            self.assertIn(str(error), json.dumps(test.found["judged"]))

    def test_a_connection_in_any_step_fails_the_mark(self):
        for elsewhere, passed in (({}, True), ({"1.2.3.4:443": 1}, False)):
            test = self.one()
            for _ in range(4):
                test.count("live", True)
            test.beside.elsewhere = elsewhere
            test.judge_live()
            self.assertIs(test.found["marks"]["live"]["passed"], passed)

    def test_every_look_is_saved_with_its_step_and_an_empty_list_is_no_look(self):
        raw = self.home / "connections.jsonl"
        self.table.append((70, 1, "App", "/nothing/App -x"))
        beside = short_test.Beside("/nothing/", 1, raw=raw, step=lambda: "copies")
        beside.before = set()
        with mock.patch.object(short_test, "said_by", lambda *_, **__: "p70\nf3\nPTCP\nn1.1.1.1:5->2.2.2.2:443\n"), \
                mock.patch.object(beside, "watch_load", lambda: None), mock.patch.object(beside, "watch_everyday", lambda: None):
            beside.over.wait = lambda _s, turns=iter((False, False, True)): next(turns)
            beside.others = lambda: self.table.clear() or []
            beside.run()
        first, second = map(json.loads, raw.read_text().splitlines())
        self.assertEqual((first["step"], first["programs"], first["connections"]), ("copies", {"70": "/nothing/App"}, ["1.1.1.1:5->2.2.2.2:443"]))
        self.assertIn("didn't say", second["could_not_look"])

    def test_small_commands_are_timed_when_calm_and_over_the_limit(self):
        self.assertEqual(set(short_test.everyday()), {"list a folder", "start a small program"})
        looks = [{"at": f"10:00:0{number}", "load": load, "list a folder": load / 100, "start a small program": 1}
                 for number, load in enumerate((5, 90, 120, 6, 85))]
        lines = short_test.in_practice(looks)
        self.assertEqual(len(lines), 3)
        self.assertIn("Calm: list a folder: usually 0.06 seconds, at worst 0.06", lines[0])
        self.assertIn("10:00:01 to 10:00:02, load up to 120: list a folder: usually 1.2 seconds, at worst 1.2", lines[1])

    def test_waits_and_second_tries_are_in_the_report(self):
        test = self.one()
        (self.folder / "turns.jsonl").write_text("\n".join(map(json.dumps, (
            {"at": "1", "what": "waited for a calm Mac", "when": "before the turn", "seconds": 40, "load": 19},
            {"at": "2", "what": "waited for a calm Mac", "when": "before the turn", "seconds": 300.4, "load": 50},
            {"at": "3", "what": "a second try of the first build", "why": "no packages", "kept": "/x/002-build-log.json"},
            {"at": "4", "what": "couldn't look", "why": "x"}))) + "\n")
        test.watch_gaps()
        test.found["passed"] = False
        short_test.report(test.found, test.out / "report.md")
        written = (test.out / "report.md").read_text()
        self.assertIn("- For a calm Mac, before the turn: 2 times, 340 seconds in all, usually 300.4, at most 300.4. "
                      "The limit of 300 was reached 1 times", written)
        self.assertIn("The first time: no packages (002-build-log.json)", written)
        self.assertEqual(test.found["measured"]["times the watch of a turn couldn't look"], 1)

    def test_a_folder_that_macos_protects_is_named_and_only_a_new_one_is_a_difference(self):
        for there_before in (True, False):
            test = self.one()
            data = ["Containers/local.example.app"]
            test.found["before"], test.left = {"app data": data if there_before else []}, []
            test.approved = short_test.approved(test.copy)
            with mock.patch.object(short_test, "record", lambda *_: {"app data": data}), mock.patch.object(test, "wait_until_gone", lambda *_: {}):
                test.compare()
            self.assertIs(test.found["marks"]["same"]["passed"], there_before)
            self.assertEqual(test.found["protected"], [f"{self.home}/Library/Containers/local.example.app"
                                                       + ("" if there_before else ", new since this run")])

    def test_the_tests_own_simulator_is_used_again_and_is_no_difference(self):
        mine, heard = "0F0F0F0F-1111-2222-3333-444444444444", []
        seat.keep_own(self.folder, mine)
        copy, _, test = short_test.load(self.settings)
        listed = {"devices": {"ios": [{"name": short_test.SIMULATOR, "udid": mine}, {"name": "Mine", "udid": "x"}]}}
        with mock.patch.object(short_test, "said_by", lambda *command, **_: heard.append(command[1:]) or json.dumps(listed)):
            self.assertEqual(short_test.record(test, copy)["simulators"], ["Mine x"])
            (self.results / "run-2.json").write_text(json.dumps({"word": None, "simulator": mine}))
            self.assertEqual(short_test.undo(copy, test, 2), [])
            self.assertIn(("simctl", "shutdown", mine), heard)
            self.assertFalse([command for command in heard if "delete" in command])
        self.assertEqual(seat.own(self.folder), mine)

    def test_a_page_that_cant_be_built_and_other_words_dont_end_the_part(self):
        test = self.one()
        for why in ("Failed to build Page.swift", "build failed", "the settings file isn't the one", "SchemeBuildError"):
            test.has_to_end({"refused": why}, "x")

    def test_the_undo_keeps_the_previews_simulators_the_test_made_and_remembers_them(self):
        old, new = "ABABABAB-1111-2222-3333-444444444444", "CDCDCDCD-1111-2222-3333-444444444444"
        for name in (old, new, "device_set.plist"):
            (seat.PREVIEWS / name).mkdir(parents=True)
        copy, _, test = short_test.load(self.settings)
        with mock.patch.object(short_test, "said_by", lambda *_, **__: "{}"):
            before = {**short_test.record(test, copy), "previews": [old, "device_set.plist"]}
            (self.results / "run-2.json").write_text(json.dumps({"word": None, "simulator": None, "since": 1}))
            (self.results / "before-2.json").write_text(json.dumps(before))
            reports = self.home / "Library/Logs/DiagnosticReports"
            reports.mkdir(parents=True)
            for name, text in (("tccd.ips", f"{short_test.PASSING}{new}"), ("mail.ips", "x")):
                (reports / name).write_text(text)
            late = "EFEFEFEF-1111-2222-3333-444444444444"       # the owner's, made hours after the crash, before the undo
            for path in (seat.PREVIEWS / late, short_test.ARTIFACTS / "RenderPreview/early.png", short_test.ARTIFACTS / "RenderPreview/late.png"):
                path.mkdir(parents=True) if path.suffix == "" else (path.parent.mkdir(parents=True, exist_ok=True), path.touch())
            ago = time.time() - 9000
            for path in (seat.PREVIEWS / new, short_test.ARTIFACTS / "RenderPreview/early.png", short_test.alive(2)):
                path.touch()
                os.utime(path, (ago, ago))      # macOS moves the time it was made back with it
            self.assertEqual(short_test.undo(copy, test, 2), [])
            self.assertEqual(seat.kept(copy.folder), {new})
            self.assertEqual(short_test.artifacts(), ["RenderPreview/late.png"])
            self.assertFalse(short_test.alive(2).exists())
            shutil.rmtree(seat.PREVIEWS / late)
            shutil.rmtree(short_test.ARTIFACTS)
            self.assertEqual(short_test.record(test, copy)["previews"], before["previews"][:1] + ["device_set.plist"])
        self.assertTrue((seat.PREVIEWS / new).exists())
        self.assertEqual([path.name for path in reports.iterdir()], ["mail.ips"])
        self.assertTrue((self.results / "crash-reports/tccd.ips").exists())

    def test_logs_that_cant_be_saved_stay_and_the_undo_goes_on(self):
        copy, test = self.approved_copy()
        (self.results / "run-2.json").write_text("{}")
        (copy.folder / "pictures").mkdir()
        (copy.folder / "door.plist").write_text("x")
        with mock.patch.object(short_test, "save_logs", side_effect=OSError("no room")):
            left = short_test.undo(copy, test, 2)
        self.assertIn("no room", " ".join(left))
        self.assertTrue((copy.folder / "pictures").exists())
        self.assertFalse((copy.folder / "door.plist").exists())
        self.assertEqual(short_test.undo(copy, test, 2), [])
        self.assertFalse((copy.folder / "pictures").exists())

    # 10: the connections

    def looking(self, port):
        beside = short_test.Beside("x", port)
        there = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(there.close)
        line = socket.create_connection(there.getsockname())
        self.addCleanup(line.close)
        return beside, there.getsockname()[1]

    def test_another_server_on_this_mac_is_somewhere_else(self):
        beside, port = self.looking(8437)
        beside.judge(f"n127.0.0.1:50000->127.0.0.1:{port}")
        beside.judge("n127.0.0.1:50000->127.0.0.1:8437")
        self.assertEqual(list(beside.elsewhere), [f"127.0.0.1:{port}"])

    def test_a_look_finds_real_connections_and_counts_only_when_there_was_an_answer(self):
        beside, port = self.looking(8437)
        beside.look([(os.getpid(), 1, "x", "/x/app")])
        self.assertIn(f"127.0.0.1:{port}", beside.elsewhere)
        self.assertEqual(beside.looks, [{"/x/app"}])
        with mock.patch.object(short_test, "said_by", lambda *_, **__: ""):
            beside.look([(os.getpid(), 1, "x", "/x/app")])
        self.assertEqual(len(beside.looks), 1)

    def test_looks_from_earlier_steps_prove_nothing_about_this_one(self):
        test = self.one()
        test.listener = mock.Mock(heard=[])
        test.beside.looks = [{"/x/XCPreviewAgent"}]
        test.no_live_service("the first pictures")
        test.no_live_service("the later pictures")
        test.beside.looks.append({"/x/XCPreviewAgent"})
        test.no_live_service("the simulator", lambda program: "/Devices/" in program)
        self.assertEqual(list(self.went(test).values()), [True])
        self.assertEqual([one["what"].split(", in ")[1] for one in test.found["skipped"]], ["the later pictures", "the simulator"])
        self.assertIsNone(test.found["marks"]["live"]["passed"])

    # 11

    def test_an_old_pass_of_part_1_doesnt_stay_valid(self):
        mark = self.results / "part1-passed"
        with contextlib.redirect_stderr(io.StringIO()):
            for passed in (True, False):
                with mock.patch.object(short_test.Test, "go", lambda *_: passed):
                    short_test.main(["part1", str(self.settings)])
                self.assertEqual(mark.exists(), passed)
                for path in self.results.glob("*-part1"):
                    shutil.rmtree(path)
            mark.write_text("another commit")
            with mock.patch.object(short_test.Test, "go", lambda *_: self.fail("it started")):
                self.assertEqual(short_test.main(["part2", str(self.settings)]), 2)

    def test_nothing_is_drawn_without_the_listener(self):
        test = self.one()
        there = socket.create_server(("127.0.0.1", test.test["port"]))
        self.addCleanup(there.close)
        # what is in the way, and what the test says then: the approval, the owner's own helper, and last the listener
        for helper, folder, problem, belongs, said in (
                ([], ["b"], None, True, "approval"), (["a"], [], None, True, "approval"),
                (["a"], ["b"], "it isn't the signed one", True, "approved one"), (["a"], ["b"], None, False, "approved one"),
                (["a"], ["b"], None, True, "listener")):
            with self.subTest(said=said, helper=helper, folder=folder, problem=problem), \
                    mock.patch.object(approve, "check_permissions", lambda *_: None), \
                    mock.patch.object(approve, "status", lambda *_: {}), \
                    mock.patch.object(approve, "of_the_helper", lambda *_: helper), \
                    mock.patch.object(approve, "of_the_folder", lambda *_: folder), \
                    mock.patch.object(approve.build_helper, "problem", lambda _copy: problem), \
                    mock.patch.object(approve.build_helper, "belongs", lambda _copy: belongs), \
                    self.assertRaisesRegex(short_test.Stop, said):
                short_test.ready_for_apple(test)

    def test_the_approval_of_a_signed_helper_is_no_stranger(self):
        test, team = self.one(), "EXAMPLE123"
        there = socket.create_server(("127.0.0.1", test.test["port"]))
        self.addCleanup(there.close)
        test.copy = mock.Mock(helper=Path("/h/helper"), copy=Path("/h/copy"))
        given = {"permissions": [
            {"id": "A", "trust": {"signed": {"teamIdentifier": team, "signingIdentifier": approve.build_helper.IDENTIFIER}}},
            {"id": "B", "path": "/h/copy"}]}
        # signed: everything is there, so only the taken port is in the way. Not signed any more: its approval has to go
        for signed_by, error, said in ((team, short_test.Stop, "listener"), (None, approve.Stopped, "--back")):
            with self.subTest(signed_by=signed_by), mock.patch.object(approve, "status", lambda *_: given), \
                    mock.patch.object(approve.build_helper, "team_of", lambda _program: signed_by), \
                    mock.patch.object(approve.build_helper, "problem", lambda _copy: None), \
                    mock.patch.object(approve.build_helper, "belongs", lambda _copy: True), \
                    self.assertRaisesRegex(error, said):
                short_test.ready_for_apple(test)

    # the small ones, and the try without the helper

    def test_a_refused_picture_isnt_a_fast_one(self):
        test, times = self.one(), iter([50, 1, 1])
        test.turn = "x"
        with mock.patch.object(short_test, "PICTURES", 3), mock.patch.object(test, "commit", lambda number: "c"), \
                mock.patch.object(short_test, "number_in", lambda path: 0), mock.patch.object(test, "no_live_service", lambda *_: None):
            said = iter([{"picture": "x"}, {"refused": "no"}, {"refused": "no"}])
            test.picture = lambda device: (next(said), next(times))
            short_test.later_pictures(test)
        self.assertEqual(test.found["measured"]["seconds for the later pictures"], [50])
        marks = test.found["marks"]
        self.assertEqual([marks[name]["passed"] for name in ("half", "slowest", "newest")], [None, None, False])     # one time isn't a half
        self.assertNotIn("half of the later pictures within 30 seconds", self.went(test))

    def test_a_mark_with_too_few_tries_isnt_measured_but_a_certain_failure_stays(self):
        test = self.one()
        for name, tries, good, certain, expected in (
                ("half", 19, True, False, None), ("half", 19, False, False, None), ("half", 20, False, False, False), ("half", 20, True, False, True),
                ("slowest", 3, False, True, False), ("slowest", 3, True, True, None), ("load", 599, True, True, None),
                ("load", 600, True, True, True), ("load", 6, False, True, False), ("newest", 20, None, True, None)):
            test.mark(name, "x", tries, good, certain)
            self.assertIs(test.found["marks"][name]["passed"], expected, (name, tries, good))
        self.assertEqual({name: one["needs"] for name, one in test.found["marks"].items()}, {
            "commands": 6, "five seconds": 2, "approval": 1, "half": 20, "slowest": 20, "newest": 20, "stops": 5, "live": 4,
            "load": 600, "same": 1})
        test.found["passed"] = False
        short_test.report(test.found, test.out / "report.md")
        self.assertIn("**Not measured**: Right pictures: all show the newest number on the right device. Measured: x. Tries: 20 of 20 needed",
                      (test.out / "report.md").read_text())

    def test_the_awkward_page_counts_in_nothing_and_never_ends_the_part(self):
        test, answers = self.one(), iter([
            {"picture": "x"}, {"refused": "CompileDylibError", "kept": "/x/1.json", "build_failed": True}, {"refused": "gone", "turn": "over"},
            RuntimeError("it broke"), short_test.Stop("the app can't be built")])
        marks = json.dumps(test.found["marks"])

        def ask(what, *_, **__):
            if what != "picture":
                return {"turn": "x"}, 1
            answer = next(answers)
            test.beside.loads.append(95)
            if isinstance(answer, Exception):
                raise answer
            return answer, 1
        test.beside.loads, test.beside.times, test.calm_again = [5] * 700, ["10:00:00"] * 706, True
        with mock.patch.object(test, "set_up", lambda: None), mock.patch.object(test, "ask", ask), mock.patch.object(test, "commit", lambda n: "c"), \
                mock.patch.object(test, "wait_until_free", lambda: 1), mock.patch.object(short_test.os, "getloadavg", lambda: (1, 0, 0)):
            test.go((short_test.awkward,))
            test.beside.loads.append(6)
            self.assertEqual(json.dumps(test.found["marks"]), marks)
            test.judge_load()
        found = test.found["awkward page"]
        self.assertEqual([found[name] for name in ("asked", "drawn", "refused", "no answer")], [5, 1, 1, 3], found)
        self.assertEqual((test.found["refused pictures"], test.found["not run"], test.found["cut short"]), ([], [], []))
        self.assertEqual([one["passed"] for one in test.found["judged"]], [True])       # the load, without the 95
        self.assertEqual((test.found["marks"]["load"]["passed"], test.found["marks"]["load"]["measured"]), (True, "6"))
        short_test.report(test.found, test.out / "report.md")
        written = (test.out / "report.md").read_text()
        self.assertIn("Awkward.swift: drawn 1 of 5 times, refused 1 times, no answer about it 3 times", written)
        self.assertIn("The pictures count in no pass mark", written)
        test = self.one()
        test.deadline = 0       # no time left for it isn't a failure of the part either
        with mock.patch.object(test, "set_up", lambda: None):
            test.go((short_test.awkward,))
        self.assertEqual((test.found["judged"], len(test.found["skipped"])), ([], 1))

    def test_a_refused_picture_that_ends_the_part_is_in_the_list_too(self):
        test = self.one()
        with mock.patch.object(test, "ask", lambda *_, **__: ({"refused": "no", "build_failed": True}, 1)), \
                self.assertRaises(short_test.Stop):
            test.picture("iphone")
        self.assertEqual(len(test.found["refused pictures"]), 1)

    def test_the_agent_without_the_helper(self):
        """It passes when it's refused or nobody answers, and fails when it gets a list of windows or a picture."""
        for says, good in (({"error": {"code": 1, "message": "not approved"}}, True), (None, True),
                           ({"result": {"isError": True, "content": []}}, True),
                           ({"result": {"content": [{"type": "text", "text": '{"workspaceIdentifier": "w"}'}]}}, False)):
            bridge = self.home / "bridge"
            bridge.write_text(f"#!{sys.executable}\nimport json, sys\nfor line in sys.stdin:\n    one = json.loads(line)\n"
                              f"    says = dict(result=dict()) if one['method'] == 'initialize' else {says!r}\n"
                              "    if 'id' in one and says:\n        print(json.dumps(dict(id=one['id'], **says)), flush=True)\n")
            bridge.chmod(0o700)
            tools = self.home / "tools"
            tools.mkdir(exist_ok=True)
            for path in (ROOT / "xcode_turn").glob("*.py"):
                (tools / path.name).write_text(path.read_text().replace(build_helper.BRIDGE, str(bridge)))
            orca = self.home / "orca"
            orca.write_text('#!/bin/bash\n[ "$2" = create ] && exec /bin/bash -c "$6"\n')
            orca.chmod(0o700)
            test = self.one()
            shutil.rmtree(test.out)
            test.out.mkdir()
            with mock.patch.object(short_test, "OUTSIDER", tools / "outsider.py"), mock.patch.object(short_test, "OUTSIDE", 1), \
                    mock.patch.object(short_test, "ORCA", [str(orca)]):
                short_test.straight_to_apple(test)
            self.assertEqual(list(self.went(test).values()), [good], test.found["measured"])
            self.assertEqual(test.found["marks"]["approval"]["passed"], good)
        self.assertIn("RenderPreview", str(test.found["measured"]))
        with mock.patch.object(short_test, "OUTSIDE", -29):     # an Orca that starts nothing
            test = self.one(2)
            (test.out / "outsider.json").unlink(missing_ok=True)
            short_test.straight_to_apple(test)
        self.assertEqual((self.went(test), test.found["marks"]["approval"]["passed"]), ({}, None))


@unittest.skipUnless(shutil.which("swiftc") and Path("/usr/bin/sandbox-exec").exists() and Path(build_helper.BRIDGE).exists(),
                     "needs a Mac with Xcode")
class Rehearsal(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.repo, self.tools, self.app = self.home / "repo", self.home / "pretend", self.home / "app"
        self.folder = self.home / ".crewcontrol" / "xcode"
        self.addCleanup(subprocess.run, ["pkill", "-f", f"{self.home}/"])       # its own stand-ins, if it failed
        self.tools.mkdir()
        self.onpath = self.home / "on-the-path"     # what a command line finds. Apple's own tools aren't replaced there
        self.onpath.mkdir()
        for name in ("heavy", "locks"):
            (self.home / ".crewcontrol" / name).mkdir(parents=True)
        for name in ("scripts", "xcode_turn", "takeover", "examples", "crewcontrol.py"):
            source = ROOT / name
            (shutil.copytree if source.is_dir() else shutil.copy)(source, self.repo / name) if self.repo.exists() else (
                self.repo.mkdir(), shutil.copytree(source, self.repo / name))
        self.change("seat.py", '["/usr/bin/xcrun"]', f'["{self.tools}/xcrun"]')
        self.change("approve.py", '["/usr/bin/xcrun", ', f'["{self.tools}/xcrun", ')
        self.change("build_helper.py", build_helper.BRIDGE, f"{self.tools}/bridge")
        self.change("short_test.py", '["/bin/launchctl"], ["orca"], ["claude"]', f'["{self.tools}/launchctl"], ["orca"], ["claude"]')
        self.change("short_test.py", "ASKING, KILLS = 20, 10, 3, 20, 5", "ASKING, KILLS = 4, 2, 1, 3, 1")
        self.change("short_test.py", "CALM, PATIENCE = 20, 600", "CALM, PATIENCE = 20, 3")
        self.change("short_test.py", "LOOKS = {1: 60, 2: 600}", "LOOKS = {1: 3, 2: 20}")
        self.change("short_test.py", "AWKWARD = 5", "AWKWARD = 2")
        self.change("turn.py", "CALM, PATIENCE = 20, 300", "CALM, PATIENCE = 20, 1")
        self.change("turn.py", "READY, IDLE, QUIET_FOR, AGAIN = 60, 0.3, 3, 10", "READY, IDLE, QUIET_FOR, AGAIN = 60, 0.3, 1, 1")
        self.change("short_test.py", 'Path(tempfile.gettempdir()) / "ActionArtifacts" / "default"', f'Path("{self.tools}/artifacts")')
        self.change("seat.py", '"/Applications/Xcode.app/"', f'"{self.tools}/"')
        # The stand-in of Apple's service has a name of its own, and only this copy of the code knows it as the service. Under the
        # real name it stopped a real turn, which can't tell whose service that is.
        self.change("seat.py", f'SERVICE = "{seat.SERVICE}"', 'SERVICE = "Pretend Service"')
        self.change("seat.py", f'"{seat.SERVICE_IS}"', '"Pretend Service"')
        # Everything looks at this Mac's processes through one function. Here it doesn't see what others do with Xcode, so the
        # rehearsal can't count or stop it, whatever its own rules say. Its stand-ins all live in its folder.
        self.change("../scripts/heavy_run.py", "    return found or by_ps()\n", f"""    return [row for row in found or by_ps() if row[2] not in (
        *XCODE_TOOLS, "Xcode", "Xcode Service", "Pretend Service", "Simulator", "DeviceHub", "launchd_sim")
        or (mac_processes.path_of(row[0]) or "").startswith({str(self.home) + "/"!r})]
""")
        self.make_tools()
        self.make_app()

    def change(self, name, old, new):
        path = self.repo / "xcode_turn" / name
        text = path.read_text()
        self.assertIn(old, text)
        path.write_text(text.replace(old, new))

    def make_tools(self):
        values = {"python": sys.executable, "tools": str(self.tools), "copy": str(self.folder / "copy"), "folder": str(self.folder)}
        for name, text in {"bridge": BRIDGE, "xcrun": XCRUN, "launchctl": LAUNCHCTL, "orca": ORCA, "claude": CLAUDE}.items():
            for key, value in values.items():
                text = text.replace("{" + key + "!r}", repr(value)).replace("{" + key + "}", value)
            (self.tools / name).write_text(text.replace("{{", "{").replace("}}", "}"))
        for name in ("gh", "docker"):
            (self.tools / name).write_text("#!/bin/bash\nexit 0\n")
        (self.home / "main.c").write_text(STANDIN)
        for name in ("xcodebuild", "Pretend Service", "swift-frontend", "launchd_sim"):
            subprocess.run(["cc", "-o", str(self.tools / name), str(self.home / "main.c")], check=True)
        for name in ("orca", "claude", "gh", "docker", "xcodebuild"):
            (self.tools / name).rename(self.onpath / name)
        for path in (*self.tools.iterdir(), *self.onpath.iterdir()):
            path.chmod(0o700)

    def make_app(self):
        (self.app / "app/Example.xcodeproj").mkdir(parents=True)
        (self.app / "app/Example").mkdir()
        for name, text in (("app/Example.xcodeproj/project.pbxproj", "x"), ("app/Example/First.swift", "x"), ("app/Example/Awkward.swift", "x"),
                           (".gitignore", "app/Local.xcconfig\nbuild/\n")):
            (self.app / name).write_text(text)
        git = ["git", "-C", str(self.app), "-c", "user.name=T", "-c", "user.email=t@example.com"]
        for command in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "first"], ["init", "-q", "--bare", str(self.home / "hub")],
                        ["remote", "add", "origin", str(self.home / "hub")]):
            subprocess.run([*git, *command], check=True, capture_output=True)
        self.settings = self.home / "xcode.toml"
        self.settings.write_text(
            f'[copy]\nfolder = "{self.folder}"\nproject = "app/Example.xcodeproj"\nsettings_file = "app/Local.xcconfig"\n'
            'settings = ["A = b"]\nbundle_ids = ["local.example.app"]\nlaunch_arguments = ["-invented"]\n')
        (self.home / "xcode-turn.toml").write_text(
            'target = "Example"\n[expected]\nPRODUCT_BUNDLE_IDENTIFIER = "local.example.app"\n[devices]\n'
            'iphone = {deviceModelName = "Phone"}\nmac = {platformName = "macOS"}\n[test]\n'
            f'source = "{self.app}"\ncommit = "HEAD"\nprofile = "{ROOT / "examples/profile.toml"}"\nscheme = "Example"\n'
            'page_folder = "app/Example"\npage_prefix = "Example/"\nfirst_page = "First.swift"\nawkward_page = "Awkward.swift"\nkit = "true"\nkit_inside = "true"\n'
            'app_processes = "/pretend/"\nport = 18437\nbundle_prefix = "local.example"\nlaunch_arguments = ["-invented"]\n'
            'simulator_type = "x"\nforbidden_push = "git push --dry-run origin HEAD:refs/heads/develop"\ncrew_folders = []\n')

    def run_it(self, script, *words):
        log = self.home / "said"        # a file, so a rehearsal that hangs still shows how far it got
        with open(log, "w") as said:
            run = subprocess.Popen([sys.executable, str(self.repo / "xcode_turn" / script), *map(str, words)], stdout=said, stderr=said,
                                   cwd=self.home, env={**os.environ, "HOME": str(self.home), "PATH": f"{self.onpath}:{os.environ['PATH']}"})
            try:
                run.wait(240)
            except subprocess.TimeoutExpired:
                run.kill()
                run.wait()
                self.fail(f"it hangs:\n{log.read_text()}")
        return run.returncode, log.read_text()

    def everything(self):
        """What is in the home folder, apart from the results and what the tools of this Mac leave there themselves."""
        return sorted(str(path.relative_to(self.home)) for path in (self.home / ".crewcontrol").glob("*"))

    def test_it_sees_only_its_own_simulators(self):
        with tempfile.TemporaryDirectory() as elsewhere:
            theirs = Path(elsewhere).resolve() / "launchd_sim"
            shutil.copy(self.tools / "launchd_sim", theirs)
            both = [subprocess.Popen([str(path)]) for path in (theirs, self.tools / "launchd_sim")]
            try:
                look = f"import sys; sys.path.insert(0, {str(self.repo / 'scripts')!r}); import heavy_run; " \
                    "print([row[0] for row in heavy_run.processes() if row[2] == 'launchd_sim'])"
                said = subprocess.run([sys.executable, "-c", look], capture_output=True, text=True)
            finally:
                for one in both:
                    one.kill()
                    one.wait()
        self.assertEqual(said.stdout.strip(), str([both[1].pid]), said.stderr)

    def test_the_plan_starts_nothing(self):
        before = self.everything()
        code, said = self.run_it("short_test.py", "plan", self.settings)
        self.assertEqual(code, 0, said)
        for number in range(3, 15):
            self.assertRegex(said, rf"(?m)^{number}\. ")
        self.assertEqual(self.everything(), before)
        self.assertFalse((self.repo / ".local").exists())
        self.assertFalse((self.tools / "door.pid").exists())

    def test_both_parts_from_start_to_undo(self):
        code, said = self.run_it("short_test.py", "part2", self.settings)
        self.assertEqual((code, "part 1 hasn't passed" in said), (2, True), said)
        code, said = self.run_it("prepare.py", self.settings, "--from", self.app, "--at", "HEAD")
        self.assertEqual(code, 0, said)
        copy = build_helper.load(self.settings)
        (copy.copy / "made.swift").write_text("made beforehand")
        for command in (["add", "-A"], ["-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-qm", prepare.READY_MADE]):
            subprocess.run(["git", "-C", str(copy.copy), *command], check=True, capture_output=True)
        (copy.copy / "build").mkdir()
        (copy.copy / "build/something").write_text("git ignores this, and it stays too")
        approved, folder = short_test.approved(copy), copy.copy.stat().st_ino
        code, said = self.run_it("short_test.py", "part1", self.settings)
        self.assertEqual(code, 0, said)
        self.assertEqual(sorted(path.name for path in (self.home / ".crewcontrol").iterdir() if path.name.startswith("xcode")), ["xcode"])
        self.assertTrue((self.folder / "helper").exists())
        self.assertFalse((self.folder / "on").exists())
        code, said = self.run_it("short_test.py", "part2", self.settings)
        self.assertEqual(code, 0, said)
        killed = [line for line in said.splitlines() if "the helper killed: nothing is left" in line]
        self.assertNotIn('all was gone": 0.0', "".join(killed))      # the keeper has to notice and clean up first
        self.assertEqual(((self.tools / "phone").exists(), (self.tools / "door.pid").exists()), (True, False))     # it's kept too
        self.assertEqual((short_test.approved(copy), copy.copy.stat().st_ino), (approved, folder))
        self.assertLessEqual({path.name for path in self.folder.iterdir()}, {"helper", "copy", "seat.lock", "line", "turn.json",
                                                                              seat.KEPT, seat.OWN})
        previews, device = self.home / "Library/Developer/Xcode/UserData/Previews", "ABABABAB-1111-2222-3333-444444444444"
        self.assertEqual(json.loads((self.folder / seat.KEPT).read_text()), [device])
        self.assertTrue((previews / "Simulator Devices" / device).exists())     # kept, so its first start is over for good
        self.assertFalse(list(self.tools.glob("artifacts/*/*")))
        results = next((self.repo / ".local/xcode-test").glob("*part2")) / "results.json"
        found = json.loads(results.read_text())
        self.assertGreaterEqual(len(found["judged"]), 25)
        self.assertEqual((found["ready-made"], found["not run"], found["cut short"]), (True, [], []))
        self.assertEqual({one["passed"] for one in found["marks"].values()}, {True}, found["marks"])
        self.assertEqual(found["marks"]["stops"]["tries"], 5)
        written = results.with_name("report.md").read_text()
        self.assertIn("client code was made beforehand", written)
        self.assertIn("every step ran to its end", written)
        self.assertIn(f"- Load that isn't counted: {short_test.FIRST}. **The highest was", written)
        self.assertIn("Awkward.swift: drawn 1 of 2 times, refused 1 times, no answer about it 0 times", written)
        self.assertEqual(found["refused pictures"], [])
        self.assertRegex(written, f"previews' simulator {device}, switched off")
        self.assertIn("longest gap between two looks of the watch", written)
        self.assertIn("the test's own simulator Crew Test Phone", written)
        self.assertRegex(written, r"- For a calm Mac, before the turn: \d+ times")
        self.assertIn("## Tried twice\n\n- Nothing", written)
        self.assertEqual([(one["which"], one["still on"]) for one in found["measured"][
            "simulators that a turn switched off before another one started"]], [(1, 0)])        # the previews' one, in step 9
        looks = [json.loads(line) for line in results.with_name("connections.jsonl").read_text().splitlines()]
        self.assertTrue(any(one["step"] and one["answered"] for one in looks), looks[:3])
        self.assertIn(" uncounted\n", results.with_name("load.txt").read_text())
        for one in found["marks"].values():
            self.assertIn(f"- Passed: {one['says']}. Measured: {one['measured']}. Tries: {one['tries']} of {one['needs']} needed", written)
        table = subprocess.run(["ps", "-Awwo", "command="], capture_output=True, text=True).stdout
        self.assertNotIn(str(self.home), table)
        code, said = self.run_it("short_test.py", "remove", self.settings)
        self.assertEqual((code, self.folder.exists(), (self.tools / "phone").exists()), (0, False, False), said)
        self.assertEqual(list((previews / "Simulator Devices").iterdir()), [])
        self.assertFalse((previews / "Simulator%20Devices").exists() or (self.home / "Library/Logs/CoreSimulator" / device).exists())


if __name__ == "__main__":
    unittest.main()
