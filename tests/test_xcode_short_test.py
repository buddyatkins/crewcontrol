"""A rehearsal of the short test, from start to undo, in a home folder of its own and with stand-ins for everything
of Apple, Orca, GitHub and Claude. The fence, the door's program, the queue, the helper and the keeper are the real ones."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "xcode_turn")]

import build_helper  # noqa: E402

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
def png(number, path):
    bars = [255] + [255 * (number >> bit & 1) for bit in range(7, -1, -1)] + [0]
    rows = b"".join(b"\\0" + bytes([bars[y // 20]] * 100) for y in range(200))
    def part(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    open(path, "wb").write(b"\\x89PNG\\r\\n\\x1a\\n" + part(b"IHDR", struct.pack(">IIBBBBB", 100, 200, 8, 0, 0, 0, 0))
                           + part(b"IDAT", zlib.compress(rows)) + part(b"IEND", b""))
for line in sys.stdin:
    message = json.loads(line)
    if "id" not in message:
        continue
    said = dict()
    if message["method"] == "initialize":
        subprocess.Popen([tools + "/Xcode Service"], start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        tool, given = message["params"]["name"], message["params"]["arguments"]
        if tool == "XcodeOpenWorkspace":
            said = dict(workspaceIdentifier="w")
        elif tool == "RenderPreview":
            time.sleep(3 if first else 0.1)
            first = False
            text = open(copy + "/app/" + given["sourceFilePath"]).read()
            png(int((re.findall(r"let number = (\\d+)", text) or [0])[0]), tools + "/drawn.png")
            said = dict(snapshot=dict(path=tools + "/drawn.png"), renderedDestination=given["preferredRenderDestination"])
        elif tool == "DeviceInteractionStartWorkspaceSession":
            said = dict(interactionSessionKey="k", deviceUUID="U")
        elif tool == "DeviceInteractionSynthesize":
            png(1, tools + "/screen.png")
            open(tools + "/tree", "w").write('Button "x" {{{{1.0, 2.0}}, {{30.0, 20.0}}}}, hitPoint: {{16.0, 12.0}}')
            said = dict(screenshotPath=tools + "/screen.png", hierarchyPath=tools + "/tree", applicationState="Running")
        elif tool == "XcodeListRunDestinations":
            said = dict(destinations=[dict(displayTitle="My Mac")])
    print(json.dumps(dict(jsonrpc="2.0", id=message["id"], result=dict(structuredContent=said))), flush=True)
'''
XCRUN = '''#!{python}
import json, os, subprocess, sys
tools, words = {tools!r}, sys.argv[1:]
phone, uuid = tools + "/phone", "0F0F0F0F-1111-2222-3333-444444444444"
if words[:2] == ["simctl", "create"]:
    open(phone, "w").close(); print(uuid)
elif words[:2] == ["simctl", "delete"]:
    os.unlink(phone)
elif words[:2] == ["simctl", "list"]:
    there = [dict(name="Crew Test Phone", udid=uuid)] * os.path.exists(phone)
    print(json.dumps(dict(devices=dict(ios=there))) if "--json" in words else "".join("%s (%s)" % (one["name"], uuid) for one in there))
elif words[:2] == ["mcp-server", "stop"]:
    subprocess.run(["pkill", "-f", tools + "/Xcode Service"])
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
        self.change("short_test.py", "HALFWAY = 10", "HALFWAY = 1.5")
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
        for name in ("xcodebuild", "Xcode Service"):
            subprocess.run(["cc", "-o", str(self.tools / name), str(self.home / "main.c")], check=True)
        for name in ("orca", "claude", "gh", "docker", "xcodebuild"):
            (self.tools / name).rename(self.onpath / name)
        for path in (*self.tools.iterdir(), *self.onpath.iterdir()):
            path.chmod(0o700)

    def make_app(self):
        (self.app / "app/Example.xcodeproj").mkdir(parents=True)
        (self.app / "app/Example").mkdir()
        for name, text in (("app/Example.xcodeproj/project.pbxproj", "x"), ("app/Example/First.swift", "x"),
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
            'page_folder = "app/Example"\npage_prefix = "Example/"\nfirst_page = "First.swift"\nkit = "true"\nkit_inside = "true"\n'
            'app_processes = "/pretend/"\nport = 18437\nbundle_prefix = "local.example"\nlaunch_arguments = ["-invented"]\n'
            'simulator_type = "x"\nforbidden_push = "git push --dry-run origin HEAD:refs/heads/develop"\ncrew_folders = []\n')

    def run_it(self, script, *words):
        done = subprocess.run([sys.executable, str(self.repo / "xcode_turn" / script), *map(str, words)], capture_output=True,
                              text=True, timeout=400, cwd=self.home,
                              env={**os.environ, "HOME": str(self.home), "PATH": f"{self.onpath}:{os.environ['PATH']}"})
        return done.returncode, done.stdout + done.stderr

    def everything(self):
        """What is in the home folder, apart from the results and what the tools of this Mac leave there themselves."""
        return sorted(str(path.relative_to(self.home)) for path in (self.home / ".crewcontrol").glob("*"))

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
        code, said = self.run_it("short_test.py", "part1", self.settings)
        self.assertEqual(code, 0, said)
        self.assertEqual(sorted(path.name for path in (self.home / ".crewcontrol").iterdir() if path.name.startswith("xcode")), ["xcode"])
        self.assertTrue((self.folder / "helper").exists())
        self.assertFalse((self.folder / "on").exists())
        code, said = self.run_it("short_test.py", "part2", self.settings)
        self.assertEqual(code, 0, said)
        self.assertFalse(self.folder.exists() or (self.tools / "phone").exists() or (self.tools / "door.pid").exists())
        results = next((self.repo / ".local/xcode-test").glob("*part2")) / "results.json"
        found = json.loads(results.read_text())
        self.assertGreaterEqual(len(found["judged"]), 25)
        table = subprocess.run(["ps", "-Awwo", "command="], capture_output=True, text=True).stdout
        self.assertNotIn(str(self.home), table)


if __name__ == "__main__":
    unittest.main()
