"""A whole turn, with the real helper and keeper, a pretend Apple connection and a pretend xcrun."""

import json
import os
import plistlib
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PATHS = [str(ROOT / "scripts"), str(ROOT / "xcode_turn"), str(ROOT)]
sys.path[:0] = PATHS

import build_helper  # noqa: E402
import seat  # noqa: E402
import turn  # noqa: E402
from tests.test_xcode_seat import until  # noqa: E402

PHONE, PAD = "11111111-0000-0000-0000-111111111111", "22222222-0000-0000-0000-222222222222"       # invented
IDENTITY = ["APP_PREFIX = local.example", "APP_SERVER = http:/$()/127.0.0.1:1"]
# Draws by copying the page's text into the "picture", so a test sees which version was drawn.
BRIDGE = '''#!{python}
import json, os, sys, time
here = {here!r}
def mode():
    try:
        return open(here + "/mode").read()
    except OSError:
        return ""
scheme = "Package"
for line in sys.stdin:
    message = json.loads(line)
    if "id" not in message:
        continue
    said = dict()
    if message["method"] == "tools/call":
        tool, given = message["params"]["name"], message["params"]["arguments"]
        with open(here + "/heard", "a") as file:
            file.write(json.dumps([tool, given]) + "\\n")
        if mode() == "silent" and tool == "RenderPreview":
            time.sleep(60)
        if tool == "XcodeOpenWorkspace":
            said = dict(workspaceIdentifier="workspace-1")
        elif tool == "RenderPreview":
            path = here + "/drawn.png"
            open(path, "w").write(open(here + "/copy/app/" + given["sourceFilePath"]).read())
            on = dict(given["preferredRenderDestination"], identifier="i")
            if mode() == "other device":
                on["deviceModelName"] = "Another"
            offered = [dict(identifier="n", platformName="Mac word", deviceModelName="My Mac", systemVersion="0")]
            said = dict(snapshot=dict(path=path), renderedDestination=on, displayName="Page",
                        supportedOverrides=dict(renderDestinations=offered))
            if mode() == "error":
                said = dict(errors=[dict(message="it doesn't compile")])
            if mode() in ("build", "page"):         # as the real service said it on 2026-12-25
                inner = "SchemeBuildError: Failed to build the scheme" if mode() == "build" else "CompileDylibError: Failed to build Page.swift"
                text = json.dumps(dict(type="error", data="PreviewFailedError: Preview errored.\\n\\n|  UpdateSessionError\\n|  |  " + inner))
                print(json.dumps(dict(jsonrpc="2.0", id=message["id"], result=dict(isError=True, content=[dict(
                    type="text", text=text)]))), flush=True)
                continue
        elif tool == "BuildProject":
            said = dict(buildResult="The project built successfully.")
        elif tool == "GetBuildLog":
            open(here + "/whole-log", "w").write("fine\\nPage.swift:1: error: no such thing\\n")
            said = dict(buildLogEntries=[dict(emittedIssues=[dict(severity="error", message="the plug-in must be enabled")])],
                        fullLogPath=here + "/whole-log")
        elif tool == "DeviceInteractionStartWorkspaceSession":
            said = dict(interactionSessionKey="k", deviceUUID="U", summary="", skillToTrigger="")
        elif tool == "DeviceInteractionSynthesize":
            open(here + "/screen.png", "w").write("screen")
            open(here + "/tree", "w").write("elements")
            said = dict(screenshotPath=here + "/screen.png", hierarchyPath=here + "/tree", applicationState="Running")
        elif tool == "XcodeListSchemes":
            said = dict(schemes=[dict(name=one, disambiguatedName=one, isActive=one == scheme) for one in ("Package", "Example")],
                        activeSchemeName=scheme)
            if mode() == "no scheme":
                said["schemes"].pop()
        elif tool == "XcodeSwitchScheme":
            if mode() != "stays":
                scheme = given["schemeName"]
            said = dict(activeSchemeName=given["schemeName"])       # what it says itself isn't enough
        elif tool == "XcodeListRunDestinations":
            said = dict(destinations=[dict(displayTitle=one) for one in ("Phone Max", "Phone (1.0)", "My Mac")])
    print(json.dumps(dict(jsonrpc="2.0", id=message["id"], result=dict(structuredContent=said))), flush=True)
'''
XCRUN = '''#!{python}
import json, sys
here = {here!r}
with open(here + "/xcrun-heard", "a") as file:
    file.write(" ".join(sys.argv[1:]) + "\\n")
if "simctl" in sys.argv:
    made = [("26-0", "1", "Crew Phone"), ("26-0", "2", "Crew Pad"), ("18-0", "3", "Twin"), ("26-0", "4", "Twin")]
    found = dict()
    for system, number, name in made:
        udid = number * 8 + "-0000-0000-0000-" + number * 12
        found.setdefault("com.apple.CoreSimulator.SimRuntime.iOS-" + system, []).append(dict(udid=udid, name=name))
    print(json.dumps(dict(devices=found)))
elif "-showBuildSettings" in sys.argv:
    text = open(here + "/copy/app/Base.xcconfig").read()
    prefix = "com.real" if "hard" in text else "local.example"
    print(json.dumps([dict(buildSettings=dict(PRODUCT_BUNDLE_IDENTIFIER=prefix + ".app"))]))
'''
# turn.py, with the pretend xcrun and shorter patience.
WRAPPER = '''import sys
sys.path[:0] = {paths!r}
import seat, turn
seat.XCRUN, seat.EVERY = [{here!r} + "/xcrun"], 0.2
turn.KEEPER = [sys.executable, __file__]
turn.DRAW, turn.QUIET, turn.LONGEST = 5, {quiet}, 60
turn.PATIENCE, turn.READY, turn.QUIET_FOR, turn.DERIVED = 0, 10, 0, turn.Path({here!r}) / "derived"
turn.heavy_run.SLOTS_DIR = turn.Path({here!r}) / "slots"
sys.exit(turn.main(["--folder", {here!r}, *sys.argv[1:]] if sys.argv[1] != "keep" else None))
'''


@unittest.skipUnless(shutil.which("swiftc"), "needs the Swift compiler")
class ATurn(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.home = Path(tmp.name).resolve()
        cls.folder = cls.home / "xcode"
        cls.folder.mkdir()
        cls.copy = build_helper.Copy(cls.folder, "app/Example.xcodeproj", "app/Local.xcconfig",
                                     "\n".join(IDENTITY) + "\n", ("local.example.app",), ("-invented",))
        for name, text in (("bridge", BRIDGE), ("xcrun", XCRUN)):
            (cls.folder / name).write_text(text.format(python=sys.executable, here=str(cls.folder)))
            (cls.folder / name).chmod(0o700)
        cls.copy.helper.write_bytes(build_helper.compiled(cls.copy, cls.folder / "bridge"))
        cls.copy.helper.chmod(0o500)
        cls.settings = cls.home / "xcode.toml"
        cls.settings.write_text(f'[copy]\nfolder = "{cls.folder}"\nproject = "app/Example.xcodeproj"\n'
                                f'settings_file = "app/Local.xcconfig"\nsettings = {json.dumps(IDENTITY)}\n'
                                'bundle_ids = ["local.example.app"]\nlaunch_arguments = ["-invented"]\n')
        (cls.home / "xcode-turn.toml").write_text(
            'target = "Example"\n[expected]\nPRODUCT_BUNDLE_IDENTIFIER = "local.example.app"\n[devices]\n'
            'iphone = {platformName = "iOS", deviceModelName = "Phone"}\nmac = {platformName = "macOS"}\n'
            f'[simulators]\niphone = "{PHONE}"\nipad = "Crew Pad"\n')

    def setUp(self):
        for name in ("copy", "pictures", "line", "slots"):
            shutil.rmtree(self.folder / name, ignore_errors=True)
        for name in ("mode", "heard", "xcrun-heard", "turns.jsonl", "turn.json", "turn.sock"):
            (self.folder / name).unlink(missing_ok=True)
        self.app = self.home / "app-folder"
        shutil.rmtree(self.app, ignore_errors=True)
        (self.app / "app/Example.xcodeproj").mkdir(parents=True)
        for name, text in (("app/Example.xcodeproj/project.pbxproj", "x"), ("app/Page.swift", "one"),
                           ("app/Base.xcconfig", "x"), (".gitignore", "app/Local.xcconfig\n")):
            (self.app / name).write_text(text)
        self.git("init", "-q")
        self.commit("first")
        subprocess.run(["git", "clone", "-q", str(self.app), str(self.copy.copy)], check=True, capture_output=True)
        self.copy.settings_path.write_text(self.copy.settings)

    def git(self, *command):
        return subprocess.run(["git", "-C", str(self.app), "-c", "user.name=T", "-c", "user.email=t@example.com", *command],
                              check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, text):
        self.git("add", "-A")
        self.git("commit", "-qm", text)
        return self.git("rev-parse", "HEAD")

    def turn(self, *words, quiet=60, background=False):
        path = self.home / "wrapper.py"
        path.write_text(WRAPPER.format(paths=PATHS[:2], here=str(self.folder), quiet=quiet))
        run = subprocess.Popen([sys.executable, str(path), *words], cwd=self.app, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True)
        self.addCleanup(lambda: run.poll() is None and (run.kill(), run.communicate()))
        if background:
            return run
        out, err = run.communicate(timeout=15)
        self.assertTrue(out, err)
        return json.loads(out)

    def start(self, **options):
        said = self.turn("start", str(self.settings), **options)
        self.assertIn("turn", said)
        self.addCleanup(self.free)      # the last one goes first
        self.addCleanup(self.turn, "end", said["turn"])
        return said["turn"]

    def free(self):
        return until(lambda: (mine := seat.take(self.folder, "test")) and mine.close() is None, 20)

    def lines(self, name):
        path = self.folder / name
        return path.read_text().splitlines() if path.exists() else []

    def test_pictures_show_the_last_commit_and_say_which(self):
        number = self.start()
        for text in ("one", "two", "three"):
            (self.app / "app/Page.swift").write_text(text)
            commit = self.commit(text) if text != "one" else self.git("rev-parse", "HEAD")
            said = self.turn("picture", number, "Page.swift", "--device", "iphone", "--variant", "Color Scheme=Dark")
            self.assertEqual(Path(said["picture"]).read_text(), text, said)
            self.assertEqual((said["commit"], said["device"]), (commit, "iphone"))
            # What the request waited for isn't a fact about the picture, so only the answer says it.
            said.pop("waited", None)
            self.assertEqual(json.loads(Path(said["picture"]).with_suffix(".json").read_text()), said)
        self.assertEqual(len(list((self.folder / "pictures").glob("*/*.png"))), 3)
        tool, given = json.loads(self.lines("heard")[-1])
        self.assertEqual(given["previewVariantOverrides"], {"Color Scheme": "Dark"})
        # The build settings are read once, because only the page changed.
        self.assertEqual(sum("-showBuildSettings" in line for line in self.lines("xcrun-heard")), 1)
        self.assertTrue(self.copy.settings_path.exists())

    def test_what_isnt_right_gives_no_picture_and_the_turn_goes_on(self):
        number = self.start()

        def refused(word, *words):
            said = self.turn(*(words or ("picture", number, "Page.swift", "--device", "iphone")))
            self.assertIn(word, said.get("refused", said))
        refused("somebody else has the turn", "picture", "0" * 16, "Page.swift", "--device", "iphone")
        refused("the devices are", "picture", number, "Page.swift", "--device", "watch")
        refused("inside the project", "picture", number, "../Page.swift", "--device", "iphone")
        (self.folder / "mode").write_text("other device")
        refused("not on iphone")
        kept = json.loads(next((self.folder / "pictures").glob("*/*-refused-Page-iphone.json")).read_text())
        self.assertEqual(Path(kept["refused_picture"]).read_text(), "one")
        self.assertEqual(kept["apple"]["renderedDestination"]["deviceModelName"], "Another")
        self.assertIn("renderDestinations", kept["apple"]["supportedOverrides"])
        (self.folder / "mode").write_text("error")
        refused("doesn't compile")
        (self.folder / "mode").write_text("")
        (self.app / "app/Page.swift").write_text("not committed")
        refused("commit first")
        (self.app / "app/Base.xcconfig").write_text("hard")
        self.commit("its own name written into the project")
        before = len(self.lines("heard"))
        refused("com.real.app")
        self.copy.settings_path.write_text("other")
        refused("com.real.app")
        (self.app / "app/Base.xcconfig").write_text("x")
        self.commit("back")
        refused("settings file")
        self.assertEqual(len(self.lines("heard")), before)
        self.copy.settings_path.write_text(self.copy.settings)
        self.assertIn("picture", self.turn("picture", number, "Page.swift", "--device", "iphone"))

    def test_the_device_is_chosen_before_a_picture_and_only_when_it_changes(self):
        number = self.start()
        for device in ("iphone", "iphone", "mac"):
            self.assertIn("picture", self.turn("picture", number, "Page.swift", "--device", device))
        heard = [json.loads(line) for line in self.lines("heard")]
        self.assertEqual([given["displayTitle"] for tool, given in heard if tool == "XcodeSwitchRunDestination"], ["Phone (1.0)", "My Mac"])
        tools = [tool for tool, _ in heard]
        self.assertLess(tools.index("XcodeSwitchRunDestination"), tools.index("RenderPreview"))

    def test_the_apps_scheme_is_chosen_and_read_back_before_a_turn_begins(self):
        self.start()
        tools = [json.loads(line)[0] for line in self.lines("heard")]
        self.assertEqual(tools, ["XcodeOpenWorkspace", "XcodeListSchemes", "XcodeSwitchScheme", "XcodeListSchemes"])
        said = next(one for one in map(json.loads, self.lines("turns.jsonl")) if one["what"] == "chose the scheme")
        self.assertEqual((said["wanted"], said["was"], said["now"]), ("Example", "Package", "Example"))

    def test_without_the_apps_scheme_no_turn_begins_and_it_says_why(self):
        for mode in ("stays", "no scheme"):
            (self.folder / "mode").write_text(mode)
            said = self.turn("start", str(self.settings))
            self.assertNotIn("turn", said)
            self.assertIn("scheme Example can't be chosen. Apple's service has Package chosen, and offers Package", said["refused"])
            self.assertTrue(self.free())
            self.assertFalse(self.turn("state")["going_on"])

    def test_a_failed_build_says_why_and_the_turn_goes_on(self):
        number = self.start()
        (self.folder / "mode").write_text("build")
        said = self.turn("picture", number, "Page.swift", "--device", "iphone")
        self.assertTrue(said["build_failed"], said)
        self.assertEqual(said["build_errors"], ["the plug-in must be enabled", "Page.swift:1: error: no such thing"])
        self.assertIn("must be enabled", said["refused"])
        self.assertIn("emittedIssues", Path(said["build_log"]).read_text())
        self.assertIn("no such thing", Path(said["build_log"]).with_suffix(".txt").read_text())
        self.assertNotIn("turn", said)
        (self.folder / "mode").write_text("page")       # only this page can't be drawn
        self.assertNotIn("build_failed", self.turn("picture", number, "Page.swift", "--device", "iphone"))
        (self.folder / "mode").write_text("error")      # no picture, and nothing says that the build failed
        said = self.turn("picture", number, "Page.swift", "--device", "iphone")
        self.assertNotIn("build_failed", said)
        self.assertIn("must be enabled", said["refused"])
        (self.folder / "mode").write_text("")
        self.assertIn("picture", self.turn("picture", number, "Page.swift", "--device", "iphone"))

    def test_trying_it_and_ending_leave_nothing_behind(self):
        number = self.start()
        said = self.turn("try", number, "run", "--device", "Crew Phone", "--", "-invented")
        self.assertEqual((said["simulator"], said["app"]), ("U", "Running"), said)
        said = self.turn("try", number, "do", "t 1 2")
        self.assertEqual(Path(said["elements"]).read_text(), "elements")
        self.assertIn("mac", str(self.turn("try", number, "mac")).lower() + "mac")
        self.assertTrue(self.turn("state")["going_on"])
        self.assertEqual(self.turn("end", number), {"ended": True})
        self.assertTrue(self.free())
        self.assertEqual(self.turn("state"), {"going_on": False, "waiting": 0})
        self.assertIn("no turn", self.turn("try", number, "do")["refused"])
        used = [json.loads(line)[0] for line in self.lines("heard")]
        self.assertIn("DeviceInteractionEndSession", used)
        self.assertIn("RunProject", used)
        self.assertEqual(used[-1], "XcodeCloseWorkspace")
        over = json.loads(self.lines("turns.jsonl")[-1])
        self.assertIsNone(over["left"])
        self.assertGreater(over["longest_gap"], 0)

    def test_the_app_is_tried_only_in_the_simulator_that_is_meant(self):
        number = self.start()

        def opened(*words):
            said = self.turn("try", number, "run", *words)
            self.assertNotIn("refused", said)
            return [given["deviceIdentifier"] for tool, given in map(json.loads, self.lines("heard"))
                    if tool == "DeviceInteractionStartWorkspaceSession"][-1]
        other = "99999999-0000-0000-0000-999999999999"
        for words, identifier in (((), PHONE), (("--device", "iPhone"), PHONE), (("--device", "IPAD"), PAD),
                                  (("--device", "Crew Phone"), PHONE), (("--device", other), other)):
            self.assertEqual(opened(*words), identifier, words)
        before = len(self.lines("heard"))
        for device, why in (("Twin", "several simulators are called Twin"), ("crew phone", "no available simulator"),
                            ("iPhone 99", "no available simulator")):
            said = self.turn("try", number, "run", "--device", device)["refused"]
            self.assertIn(why, said)
            self.assertIn("--device can be: ipad; iphone; ", said)
        self.assertEqual(len(self.lines("heard")), before)

    def test_without_a_simulator_in_the_settings_a_word_opens_nothing(self):
        more = self.home / "xcode-turn.toml"
        text = more.read_text()
        self.addCleanup(more.write_text, text)
        more.write_text(text.split("[simulators]")[0])
        number = self.start()
        said = self.turn("try", number, "run", "--device", "iPhone")["refused"]
        self.assertIn("no simulator is set for iphone", said)
        self.assertIn(f"{PHONE} (Crew Phone, iOS-26-0)", said)
        self.assertNotIn("DeviceInteractionStartWorkspaceSession", str(self.lines("heard")))
        more.write_text(text.replace('ipad = "Crew Pad"', 'watch = "Crew Pad"'))
        with self.assertRaisesRegex(build_helper.SettingsError, "takes only iphone and ipad"):
            turn.load(self.settings)

    def test_a_second_agent_waits_and_gets_its_own_turn(self):
        number = self.start()
        second = self.turn("start", str(self.settings), "--line", "fix", background=True)
        self.assertIn("Waiting", second.stderr.readline())
        self.assertEqual(self.turn("state")["waiting"], 1)
        self.assertEqual(subprocess.run([str(self.copy.helper)], stdin=subprocess.DEVNULL, capture_output=True).returncode, 75)
        self.turn("end", number)
        other = json.loads(second.stdout.readline())["turn"]
        second.communicate(timeout=20)
        self.assertNotEqual(other, number)
        self.assertIn("somebody else", self.turn("try", number, "do")["refused"])
        self.turn("end", other)

    def test_a_quiet_turn_ends_when_somebody_waits(self):
        self.start(quiet=1)
        second = self.turn("start", str(self.settings), quiet=1, background=True)
        other = json.loads(second.stdout.readline())["turn"]
        second.communicate(timeout=20)
        self.turn("end", other)

    def test_whoever_stops_waiting_leaves_the_line(self):
        self.start()
        second = self.turn("start", str(self.settings), background=True)
        second.stderr.readline()
        second.terminate()
        second.communicate(timeout=20)
        self.assertTrue(until(lambda: seat.waiting(self.folder) == 0))

    def test_a_killed_turn_frees_the_seat(self):
        for victim in ("keep", "helper"):
            number = self.start()
            pid = json.loads(seat.path_of(self.folder).read_text())["pid"]
            if victim == "keep":
                pid = int(subprocess.run(["ps", "-o", "ppid=", "-p", str(pid)], capture_output=True, text=True).stdout)
            os.kill(pid, signal.SIGKILL)
            self.assertTrue(self.free())
            self.assertIn("refused", self.turn("picture", number, "Page.swift", "--device", "iphone"))
            if victim == "helper":      # the keeper takes the free seat once more, and cleans up
                self.assertTrue(until(lambda: json.loads(self.lines("turns.jsonl")[-1]).get("what") == "over"))
                self.assertIsNone(json.loads(self.lines("turns.jsonl")[-1])["left"])

    def test_a_killed_turn_leaves_the_next_ones_connection_alone(self):
        self.start()
        helper = json.loads(seat.path_of(self.folder).read_text())["pid"]
        keeper = int(subprocess.run(["ps", "-o", "ppid=", "-p", str(helper)], capture_output=True, text=True).stdout)
        os.kill(keeper, signal.SIGSTOP)         # so slow that the next turn has begun before it notices
        os.kill(helper, signal.SIGKILL)
        try:
            number = self.start()
        finally:
            os.kill(keeper, signal.SIGCONT)
        self.assertTrue(until(lambda: json.loads(self.lines("turns.jsonl")[-1])["what"] == "over"))
        self.assertTrue(self.turn("state")["going_on"])
        self.assertEqual(self.turn("end", number), {"ended": True})

    def test_a_turn_can_be_ended_in_the_middle_of_a_picture(self):
        number = self.start()
        (self.folder / "mode").write_text("silent")
        busy = self.turn("picture", number, "Page.swift", "--device", "iphone", background=True)
        self.assertTrue(until(lambda: "RenderPreview" in "".join(self.lines("heard"))))
        started = time.monotonic()
        self.assertEqual(self.turn("end", number), {"ended": True})
        self.assertIn("refused", json.loads(busy.communicate(timeout=10)[0]))
        self.assertTrue(self.free())
        self.assertLess(time.monotonic() - started, 9)
        (self.folder / "mode").write_text("")
        self.assertIn("turn", self.turn("state") | {"turn": self.start()})

    def test_a_service_that_doesnt_answer_ends_the_turn(self):
        number = self.start()
        (self.folder / "mode").write_text("silent")
        said = self.turn("picture", number, "Page.swift", "--device", "iphone")
        self.assertIn("no answer", said["refused"])
        self.assertEqual(said["turn"], "over")
        self.assertTrue(self.free())


class Reasons(unittest.TestCase):
    def test_only_apples_own_kind_of_error_says_why(self):
        def refusal(text, tool="RenderPreview"):
            return f"{tool}: {json.dumps({'type': 'error', 'data': text})}"
        bars = "PreviewFailedError: Preview errored.\n\n====\n\n|  UpdateSessionError\n|  \n|  |  %s\n|  |  \n|  |  "
        copy = "the fixed copy's settings file isn't the one this was built with"
        for why, expected in (
                (refusal(bars % "SchemeBuildError: Failed to build the scheme “App”"), {"build_failed"}),
                (refusal(bars % "CompileDylibError: Failed to build Page.swift\n|  |  Compiling failed: ambiguous use"), set()),
                (refusal(bars % 'CompileDylibError: Failed to build Page.swift\n|  |  12 | Text("SchemeBuildError: Failed to build '
                                'the scheme, build failed, settings file isn\'t the one, SourceFileNotFoundInProjectError: x")'), set()),
                (refusal("SourceFileNotFoundInProjectError: File not found in project structure: Page.swift"), {"file_not_found"}),
                (refusal(bars % "CompileDylibError: x\n|  |  SourceFileNotFoundInProjectError: y"), set()),
                (refusal("PreviewBlockedReason: Active scheme does not build this file\n\nSelect a scheme"), {"wrong_scheme"}),
                (refusal("Current scheme cannot be run. To recover, pick a different one.", "DeviceInteractionStartWorkspaceSession"),
                 {"wrong_scheme"}),
                (refusal(bars % "CompileDylibError: x\n|  |  Current scheme cannot be run"), set()),
                (copy, {"wrong_app"}), (f"RenderPreview: {copy}", set()), ("RunProject: Build failed", set()),
                ("the helper ended", set()), ("", set()), (refusal(["SchemeBuildError: Failed to build the scheme"]), set())):
            self.assertEqual(set(turn.reasons(why)), expected, why)
        for why, gone in (("no answer within 240 seconds", True), ("the helper ended", True), ("Apple's connection ended", True),
                          ("RenderPreview: the helper ended", False), ("the helper ended the preview", False)):
            self.assertEqual(bool(turn.GONE.match(why)), gone, why)


class WhichDevice(unittest.TestCase):
    def test_only_the_platforms_word_may_differ_and_only_when_the_device_is_certain(self):
        phone = {"platformName": "iOS", "deviceModelName": "Phone", "systemVersion": "27.3"}
        mac, others = {"platformName": "macOS"}, {"iOS"}
        with mock.patch.object(turn, "this_mac", lambda: ({"0000-1"}, {"My Mac", "MacBook"}, "27.2")):
            for drawn, wanted, good in (
                    (phone, phone, True), ({**phone, "platformName": "iOS Simulator"}, phone, True),
                    ({**phone, "deviceModelName": "Phone Max"}, phone, False), ({**phone, "systemVersion": "27.2"}, phone, False),
                    ({**phone, "platformName": "x"}, {"platformName": "iOS", "deviceModelName": "Phone"}, False),    # no system asked for
                    ({}, phone, False), ({"platformName": "macOS"}, mac, True), ({"platformName": "Mac"}, mac, False),
                    ({"platformName": "Mac", "identifier": "0000-1"}, mac, True), ({"platformName": "Mac", "identifier": "0000-2"}, mac, False),
                    ({"platformName": "Mac", "deviceModelName": "MacBook", "systemVersion": "27.2"}, mac, True),
                    ({"platformName": "Mac", "deviceModelName": "MacBook", "systemVersion": "27.3"}, mac, False),
                    ({"platformName": "iOS", "identifier": "0000-1"}, mac, False), (phone, mac, False)):
                self.assertEqual(turn.is_it(drawn, wanted, others if wanted is mac else {"macOS"}), good, (drawn, wanted))

    def test_this_mac_knows_its_own_names(self):
        numbers, models, version = turn.this_mac()
        self.assertTrue(numbers and len(models) > 1 and version)

    def test_a_mac_under_another_word_is_asked_for_by_its_number(self):
        with tempfile.TemporaryDirectory() as folder:
            one = turn.Turn(build_helper.Copy(Path(folder), "a", "b", "c", (), ()), {"devices": {
                "iphone": {"platformName": "iOS", "deviceModelName": "Phone"}, "mac": {"platformName": "macOS"}}})
            (Path(folder) / "x.png").write_text("x")
            asked, place = [], {"identifier": "0000-1", "platformName": "Mac", "deviceModelName": "MacBook", "systemVersion": "27.2"}

            def tool(name, _seconds, **given):
                asked.append(given["preferredRenderDestination"])
                return {"snapshot": {"path": f"{folder}/x.png"}, "renderedDestination": place, "supportedOverrides": {"renderDestinations": [place]}}
            one.helper, one.bring, one.choose = mock.Mock(tool=tool), lambda _folder: "c", lambda _wanted: None
            one.heavy, one.builds, one.make_room = lambda work: (work(), 1), 1, lambda **_: None
            with mock.patch.object(turn, "this_mac", lambda: ({"0000-1"}, set(), "27.2")):
                with self.assertRaisesRegex(turn.Refused, "not on iphone"):
                    one.picture("f", "Page.swift", "iphone")
                said = one.picture("f", "Page.swift", "mac")
            self.assertEqual((asked[1], said["other_word"]), ({"identifier": "0000-1"}, "Mac"))


class FirstBuild(unittest.TestCase):
    """The packages, the build before the simulator, the wait for a calm Mac, and the one second try."""

    FAILED = 'RenderPreview: ' + json.dumps({"data": "PreviewFailedError: x\n|  SchemeBuildError: Failed to build the scheme"})
    PAGE = 'RenderPreview: ' + json.dumps({"data": "PreviewFailedError: x\n|  CompileDylibError: Failed to build Page.swift"})

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        for name, value in {"DERIVED": self.home / "derived", "READY": 0, "PATIENCE": 0}.items():
            patch = mock.patch.object(turn, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(turn.heavy_run, "SLOTS_DIR", self.home / "slots")
        patch.start()
        self.addCleanup(patch.stop)
        (self.home / "x.png").write_text("x")

    def one(self, answers, build=lambda: {"buildResult": "The project built successfully."}):
        """A turn whose service answers each picture with the next of these: a refusal, or None for a picture."""
        one = turn.Turn(build_helper.Copy(self.home, "app/X.xcodeproj", "b", "c", (), ()), {"devices": {
            "iphone": {"deviceModelName": "Phone"}, "mac": {}}})
        self.asked, answers = [], iter(answers)

        def tool(name, _seconds=60, **given):
            self.asked.append(name)
            if name == "BuildProject":
                return build()
            if name != "RenderPreview":
                return {}
            if why := next(answers):
                raise turn.HelperError(why)
            return {"snapshot": {"path": str(self.home / "x.png")}, "renderedDestination": given["preferredRenderDestination"]}

        def heavy(work):
            one.builds += 1
            return work(), 1
        one.watch = mock.Mock(before=set())
        one.helper, one.bring, one.choose, one.heavy = mock.Mock(tool=tool), lambda _folder: "c", lambda _wanted: None, heavy
        return one

    def picture(self, one, device="mac"):
        self.asked.clear()
        try:
            return one.answer({"turn": one.number, "do": "picture", "given": {"folder": "f", "file": "Page.swift", "device": device}})
        except turn.Refused as error:
            return {"refused": str(error), **error.more}

    def logged(self, what):
        return [one for one in map(json.loads, (self.home / "turns.jsonl").read_text().splitlines()) if one["what"].startswith(what)]

    def test_a_first_build_that_fails_is_tried_once_more_and_the_answer_says_so(self):
        one = self.one([self.FAILED, None, self.FAILED])
        said = self.picture(one)
        self.assertIn("picture", said)
        self.assertIn("SchemeBuildError", said["second_try"])
        self.assertEqual(len(self.logged("a second try")), 1)
        said = self.picture(one)        # a later build of the turn isn't the first one
        self.assertEqual((said["build_failed"], "second_try" in said, self.asked.count("RenderPreview")), (True, False, 1))

    def test_there_is_no_third_try_and_a_page_that_cant_be_built_gets_no_second(self):
        said = self.picture(self.one([self.FAILED, self.FAILED]))
        self.assertEqual((said["build_failed"], "SchemeBuildError" in said["second_try"]), (True, True))
        said = self.picture(self.one([self.PAGE]))
        self.assertNotIn("second_try", said)
        self.assertEqual(len(self.logged("a second try")), 1)

    def test_from_nothing_the_app_is_built_before_a_simulator_starts(self):
        one = self.one([None, None])
        self.assertNotIn("second_try", self.picture(one, "iphone"))
        self.assertEqual(self.asked, ["BuildProject", "RenderPreview"])
        self.picture(one, "iphone")
        self.assertEqual(self.asked, ["RenderPreview"])
        self.assertEqual([one["when"] for one in self.logged("waited for a calm Mac")],
                         ["before a build from nothing"] + ["before a simulator starts"] * 2)
        self.picture(self.one([None]), "mac")       # no simulator, so nothing to keep apart
        self.assertEqual(self.asked, ["RenderPreview"])
        built = self.home / "derived/X-abc"
        (built / "Build/Products").mkdir(parents=True)
        (built / "info.plist").write_bytes(plistlib.dumps({"WorkspacePath": str(self.home / "copy/app/X.xcodeproj")}))
        self.picture(self.one([None]), "iphone")
        self.assertEqual(self.asked, ["RenderPreview"])

    def test_a_failed_build_beforehand_is_the_first_try(self):
        def refused():
            raise turn.HelperError("BuildProject: no")
        for build in (refused, lambda: {"errors": [{"message": "no"}]}, lambda: {"buildResult": "The project build failed"},
                      lambda: {"something": "new"}):
            one = self.one([self.FAILED], build)
            said = self.picture(one, "iphone")
            self.assertEqual((said["build_failed"], self.asked.count("RenderPreview")), (True, 1))
            self.assertIn("second_try", self.picture(self.one([None], build), "iphone"))
        self.assertIn("not certain", self.picture(self.one([None], build), "iphone")["second_try"])     # the last one

    def test_waits_until_every_package_the_project_names_is_there(self):
        project = self.home / "copy/app/X.xcodeproj"
        self.assertEqual(turn.packages_missing(project), set())     # it names none
        resolved = project / "project.xcworkspace/xcshareddata/swiftpm/Package.resolved"
        resolved.parent.mkdir(parents=True)
        resolved.write_text(json.dumps({"pins": [{"identity": "a", "kind": "remoteSourceControl"}, {"identity": "b"}]}))
        self.assertEqual(turn.packages_missing(project), {"a", "b"})
        packages = self.home / "derived/X-abc/SourcePackages"
        packages.mkdir(parents=True)
        (packages.parent / "info.plist").write_bytes(plistlib.dumps({"WorkspacePath": str(project)}))
        (packages / "workspace-state.json").write_text(json.dumps({"object": {"dependencies": [
            {"packageRef": {"identity": one}, "subpath": one} for one in ("a", "b")]}}))
        for name, missing in (("a", {"b"}), ("b", set())):
            (packages / "checkouts" / name).mkdir(parents=True)
            (packages / "checkouts" / name / "Package.swift").write_text("x")
            self.assertEqual(turn.packages_missing(project), missing)
        resolved.write_text(json.dumps({"pins": [{"identity": "a", "state": {"revision": "2"}}, {"identity": "b"}]}))
        for revision, missing in (("1", {"a"}), ("2", set())):      # a commit that only raises a version
            (packages / "workspace-state.json").write_text(json.dumps({"object": {"dependencies": [
                {"packageRef": {"identity": one}, "subpath": one, "state": {"checkoutState": {"revision": revision}}}
                for one in ("a", "b")]}}))
            self.assertEqual(turn.packages_missing(project), missing)
        shutil.rmtree(packages / "checkouts/a")
        one = self.one([None])
        with mock.patch.object(turn, "READY", 30), mock.patch.object(turn, "QUIET_FOR", 0.1):
            threading.Timer(0.5, lambda: ((packages / "checkouts/a").mkdir(), (packages / "checkouts/a/Package.swift").write_text("x"))).start()
            self.picture(one)
        said = self.logged("waited for Apple's service")[-1]
        self.assertEqual((said["missing"], said["ready"]), ([], True))
        self.assertGreater(said["seconds"], 0.3)

    def test_waits_until_apples_service_has_nothing_to_do(self):
        """The times are those of the run in which a build came too early: busy for some seconds, then nothing."""
        one, clock, work = self.one([]), [100.0], [0.0]
        table = [(10, 1, seat.SERVICE, "x"), (20, 10, "SWBBuildService", "x"), (30, 1, "SWBBuildService", "somebody else's")]
        busy = [0.7, 1.2, 5.3, 1.0, 0.1, 0.1, 2.0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]

        def wait(_seconds):
            clock[0] += 1
            work[0] += share.pop(0)
            return False
        with mock.patch.object(turn.heavy_run, "processes", lambda *_: table), mock.patch.object(turn.time, "monotonic", lambda: clock[0]), \
                mock.patch.object(turn.mac_processes, "work_of", lambda number: work[0] if number == 20 else clock[0] * 9 if number == 30 else 1), \
                mock.patch.object(one.ending, "wait", wait), mock.patch.object(turn, "READY", 60):
            for share, at_least, seconds, ready in ((busy[:], 0, 10, True), (busy[:], 15, 15, True), ([1] * 99, 0, 60, False)):
                self.assertEqual(one.until_ready("x", at_least), ready)
                said = self.logged("waited for Apple's service")[-1]
                self.assertEqual((said["seconds"], said["ready"]), (seconds, ready))

    def test_the_build_settings_are_asked_for_only_when_the_service_is_ready(self):
        """Both fetch the app's packages, and broke each other's in the run of 2026-12-26."""
        one, asked = self.one([]), []
        del one.bring
        one.table |= {"target": "X", "scheme": "X", "expected": {"A": "b"}}
        one.check_identity, one.choose_scheme = lambda: asked.append("settings"), lambda: asked.append("scheme")
        with mock.patch.object(turn, "git", lambda _folder, command, *_: "" if command == "status" else "c"):
            with self.assertRaisesRegex(turn.Refused, "still reading"):
                one.bring(self.home)
            self.assertEqual((asked, one.checked), ([], None))
            with mock.patch.object(one, "until_ready", lambda when: asked.append(when) or True):
                one.bring(self.home)
                one.bring(self.home)
        self.assertEqual(asked, ["before the build settings are asked for", "settings", "scheme"])

    def choose_scheme(self, *answers):
        """(what was switched to, why it was refused). answers: what the service lists, first and after the switch"""
        one, answers, switched = self.one([]), iter(answers), []
        one.table["scheme"], one.chosen = "X", "Phone"

        def tool(name, _seconds, **given):
            if name == "XcodeSwitchScheme":
                return switched.append(given["schemeName"])
            said = next(answers)
            if isinstance(said, Exception):
                raise said
            return said
        one.helper = mock.Mock(tool=tool)
        try:
            one.choose_scheme()
        except turn.Refused as error:
            self.assertTrue(error.more["wrong_scheme"])
            return switched, str(error)
        self.assertEqual(one.chosen, None if switched else "Phone")
        return switched, None

    def test_the_apps_own_scheme_is_chosen_whatever_else_is_there(self):
        def there(active, *names, **more):
            return {"schemes": [{"name": name, "disambiguatedName": f"{name} ({where})" if where else name, "containerName": where,
                                 "isActive": number == active} for number, (name, where) in enumerate(names)], **more}
        mine, other, twin = ("X", ""), ("P", "P"), ("X", "Package")
        self.assertEqual(self.choose_scheme(there(1, other, mine)), ([], None))
        self.assertEqual(self.choose_scheme(there(0, other, mine), there(1, other, mine)), (["X"], None))
        for name in ("X project", "X.xcodeproj"):
            self.assertEqual(self.choose_scheme(there(0, twin, ("X", name)), there(1, twin, ("X", name))), ([f"X ({name})"], None))
        two = [twin, ("X", "X.xcodeproj")]
        self.assertEqual(self.choose_scheme(there(0, *two), there(1, *two)), (["X (X.xcodeproj)"], None))
        self.assertEqual(self.choose_scheme(there(0, other, truncated=True), there(0, mine, other)), (["X"], None))
        for answers, words in (([there(0, other)], "offers P"), ([{}], "offers none"), ([there(0, other, mine)] * 2, "can't be chosen"),
                               ([there(0, twin, ("X", "Another"))], "can't be chosen"),
                               ([there(0, twin, other)], "can't be chosen"), ([there(0, ("X", "X package"))], "can't be chosen"), ([turn.HelperError("it says no")], "it says no")):
            self.assertIn(words, self.choose_scheme(*answers)[1])
        for error in ("the helper ended", "the fixed copy's settings file isn't the one this was built with"):
            with self.assertRaisesRegex(turn.HelperError, error):       # these have a meaning of their own
                self.choose_scheme(turn.HelperError(error))

    def room(self, on, wanted, app=False, tried=None, before=()):
        """(which simulators were switched off, how often it waited for calm). on: {number: whether it's the previews'}"""
        names, ran = {"P1": "Phone", "P2": "Pad", "OWNERS": "Phone"}, []
        one = self.one([])
        one.simulators, one.device, one.watch.before = dict(tried or {}), None, set(before)
        one.stop_app = lambda: ran.append("the app")
        seat.note(self.home, previews=["P1", "P2"], devices=["A1"])
        with mock.patch.object(turn.heavy_run, "processes", lambda *_: [(1, 0, "x", "x")]), mock.patch.object(seat, "devices", lambda _t: {
                name for name, theirs in on.items() if not theirs}), mock.patch.object(seat, "previews", lambda _t: {
                    name for name, theirs in on.items() if theirs}), mock.patch.object(seat, "preview_name", names.get), \
                mock.patch.object(seat, "somebody_looks", lambda _t: self.looks), \
                mock.patch.object(seat, "switch_off", lambda booted, drawn: ran.extend([*booted, *drawn]) or [on.pop(name) for name in (*booted, *drawn)]):
            before = len(self.logged("waited for a calm")) if (self.home / "turns.jsonl").exists() else 0
            one.make_room(**{"app" if app else "preview": wanted})
            if one.starting:
                one.settled(one.starting)
            one.log("end")
        return ran, len(self.logged("waited for a calm")) - before

    def test_the_simulator_for_trying_the_app_runs_alone_and_the_previews_stay_together(self):
        self.looks = False
        for what, given, expected in (
                ("the first one", ({}, "Phone"), ([], 1)),
                ("the second of the previews waits, and the first stays", ({"P1": True}, "Pad"), ([], 1)),
                ("one that is on already", ({"P1": True, "P2": True}, "Pad"), ([], 0)),
                ("trying the app", ({"P1": True, "P2": True}, "Try", True), (["P1", "P2"], 1)),
                ("trying it again", ({"A1": False}, "Try", True, {"Try": "A1"}), ([], 0)),
                ("a second one to try it in", ({"A1": False}, "Other", True, {"Try": "A1"}), (["the app", "A1"], 1)),
                ("back to a picture", ({"A1": False}, "Phone", False, {"Try": "A1"}), (["the app", "A1"], 1)),
                ("one that was on before the turn stays", ({"A1": False}, "Phone", False, {"Try": "A1"}, ["A1"]), ([], 1)),
                ("and only that one", ({"A1": False, "A2": False}, "Phone", False, {"Try": "A1", "New": "A2"}, ["A1"]),
                 (["the app", "A2"], 1)),
                ("somebody else's stay", ({"OWNERS": True, "X": False}, "Try", True), ([], 1))):
            self.assertEqual(self.room(*given), expected, what)
        self.looks = True       # with Xcode or the Simulator app open, they may be the owner's
        self.assertEqual(self.room({"P1": True}, "Try", True), ([], 1))

    def test_waits_for_a_calm_mac_but_not_for_ever_and_an_end_cuts_it_short(self):
        one, loads = self.one([]), iter([90, 30, 19.9])
        with mock.patch.object(turn.os, "getloadavg", lambda: (next(loads, 90), 0, 0)), mock.patch.object(turn, "PATIENCE", 60), \
                mock.patch.object(one.ending, "wait", lambda _s: one.ending.is_set()):
            one.until_calm("before the turn")
            self.assertEqual(self.logged("waited")[-1]["load"], 19.9)
            one.ending.set()
            started = time.monotonic()
            one.until_calm("before the turn")
        with mock.patch.object(turn.os, "getloadavg", lambda: (90, 0, 0)):
            one.until_calm("before the turn")       # its patience is over at once here
        self.assertLess(time.monotonic() - started, 5)

    def test_a_look_that_saw_nothing_counts_as_a_gap(self):
        one, looks = self.one([]), iter([[], seat.CouldNotLook("x"), seat.CouldNotLook("x"), []])

        def look():
            said = next(looks, None)
            if said is None:
                one.ending.set()
                return []
            if isinstance(said, Exception):
                raise said
            return said
        one.watch = mock.Mock(look=look)
        one.helper.process.poll = lambda: None
        with mock.patch.object(seat, "EVERY", 0.2):
            one.keep_looking()
        self.assertGreater(one.gap, 0.55)
        self.assertEqual((len(self.logged("couldn't look")), len(self.logged("a long gap"))), (2, 1))


class Limits(unittest.TestCase):
    def test_when_a_turn_is_over(self):
        with tempfile.TemporaryDirectory() as folder:
            one = turn.Turn(build_helper.Copy(Path(folder), "a", "b", "c", (), ()), {})
            one.started = one.last = 1000
            for waiting, now, last, over in ((0, 1000 + 1500, 1000, None), (0, 1000 + 1900, 1000, "nobody"), (1, 1000 + 500, 1000, None),
                                             (1, 1000 + 700, 1000, "waits"), (1, 1000 + 700, 1600, None),
                                             (1, 1000 + 1900, 2890, "waits"), (0, 1000 + 1900, 2890, None)):
                one.last = last
                with mock.patch.object(seat, "waiting", lambda _folder: waiting):
                    self.assertIn(over or "None", str(one.over(now)))
            one.last = 1000
            with one.working, mock.patch.object(seat, "waiting", lambda _folder: 1):       # a long request isn't a quiet turn
                self.assertIsNone(one.over(1000 + 700))


if __name__ == "__main__":
    unittest.main()
