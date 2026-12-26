"""The owner's command that signs the helper, against a pretend Apple. The helper is compiled for real. No real key, no
keychain, no password and nothing of Xcode is used: `codesign`, `security`, `sudo` and Apple's service are stand-ins.

What the service does when is taken from its own log on a real Mac (ASKED, LATER, REFUSED below), not from what this code
expects. The first stand-in asked on connecting. The real one doesn't, so the first real signing failed (D-089)."""

import contextlib
import dataclasses
import io
import json
import os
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
import seat  # noqa: E402
import sign_helper  # noqa: E402
import turn  # noqa: E402

NAME, OTHER, TEAM = "A" * 40, "B" * 40, "EXAMPLE123"
IDENTITY = ["APP_PREFIX = local.example"]
DAY = 24 * 3600

# Apple's own log of Xcode 27.3, `xcrun mcp-server show-logs`, without the times, names and numbers, and without the list of
# workspaces that Apple's bridge asks for by itself after connecting. The first time that the
# helper was let in, on 25 December: it connects and lists at once, and the question only comes when it opens the project.
# The owner answered that one in a window three seconds later, and the opening waited for it.
ASKED = """connected
agent access pending (the user is asked when this agent first opens or creates a project)
agent access permitted (approved by user while connected)
project access permitted
tool call: XcodeOpenWorkspace
tool call: XcodeCloseWorkspace
disconnected"""
# Every time after that, 81 times until the next day
LATER = ASKED.replace("agent access pending (the user is asked when this agent first opens or creates a project)\n", "").replace(
    "approved by user while connected", "already approved, always allow")
# Another program that nobody answered, on 26 December at 00:39:52: refused after 1m 1s
REFUSED = """connected
agent access pending (the user is asked when this agent first opens or creates a project)
tool call refused: XcodeOpenWorkspace
tool call: XcodeOpenWorkspace"""
# A helper that only connected and went away again, on 26 December at 10:21:30, left no line at all: Apple's bridge answered
# before the service even ran.

# The shape of `status` is the one that Apple's own types in Xcode 27.3 read and write: what is allowed, asked and denied, for
# programs and for folders, and who tried to open a project. When Apple fills which list wasn't seen. The stand-in keeps every
# question that got no yes as an attempt and everything denied as denied, because that is the hardest case for the code.

# One program for all of Apple's parts. What it knows is in apple.json, and `mode` lets a test make it misbehave.
APPLE = '''#!{python}
import contextlib, fcntl, hashlib, json, os, subprocess, sys, time
here, words = {here!r}, sys.argv[1:] or ["connection"]
helper, REAL = here + "/helper", "/usr/bin/codesign"
def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()
def mode(word):
    return word in open(here + "/mode").read().split()
@contextlib.contextmanager
def known():
    with open(here + "/apple.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = json.load(open(here + "/apple.json"))
        try:
            yield data
        finally:
            with open(here + "/apple.json.new", "w") as file:       # it may be ended at any moment
                json.dump(data, file)
            os.replace(here + "/apple.json.new", here + "/apple.json")
def typed():
    with open(here + "/typed", "a") as file:
        file.write(" ".join(words) + "\\n")
now = time.time() - 978307200
def counts(entry, end):
    return end is None or end > now
def end_of(entry):
    return (entry["trust"].get("signed") or entry["trust"]["unsigned"]).get("expiration")
def me(data):
    if sha(helper) in data["signed"] and not mode("sees-no-signature"):
        return dict(signed=dict(teamIdentifier={team!r}, signingIdentifier="crewcontrol.xcode-helper"))
    return dict(unsigned=dict(path=helper, sha256=sha(helper)))
def tell(words, one=None):
    with open(here + "/log", "a") as file:
        file.write("x | " + words + (" | grant: " + one["id"] if one else "") + (" | via: y" if "folder" in words else "") + "\\n")
def allow(data, one, end):
    for kind, facts in one["trust"].items():
        data["agents"].append(dict(id=one["id"], trust={{kind: dict(facts, **end)}}))
    data["pending"] = []
def no_answer(data):
    for one in data["pending"]:
        data["attempts"].append(dict(id=one["id"], agent=dict(name="x", trust=one["trust"]), endpoints=[]))
    data["pending"] = []
def how(end):
    return "always" if not end else "24 hours"
def same(one, other):
    strip = lambda trust: {{kind: {{k: v for k, v in facts.items() if k not in ("expiration", "validUntil")}} for kind, facts in trust.items()}}
    return strip(one) == strip(other)

if words[0] == "codesign":
    if "--sign" in words:
        if mode("key-refused"):
            sys.exit(1)
        words[words.index("--sign") + 1] = "-"
        done = subprocess.run([REAL, "-r=designated => identifier \\"made.up\\"", *words[1:]], capture_output=True)
        with known() as data:
            data["signed"].append(sha(words[-1]))
        sys.exit(done.returncode)
    if "--verify" in words:
        with known() as data:
            sys.exit(0 if sha(words[-1]) in data["signed"] and not mode("wrong-certificate") else 3)
    done = subprocess.run([REAL, *words[1:]], capture_output=True, text=True)
    with known() as data:
        ours = sha(words[-1]) in data["signed"]
    sys.stderr.write(done.stderr.replace("TeamIdentifier=not set", "TeamIdentifier=" + {team!r}) if ours else done.stderr)
elif words[0] == "security":
    print(open(here + "/identities").read())
elif words[0] == "server":
    words = words[1:]
    sudo = words[0] == "sudo"
    if sudo:
        words = words[1:]
        typed()
        if words[0] in ("-v", "-k"):
            sys.exit(1 if words[0] == "-v" and mode("wrong-password") else 0)
        words = words[2:]       # the stand-in's own name and "server"
    with known() as data:
        if words[0] == "status":
            def agents(name, status):
                return [dict(id=one["id"], status=status, subject=dict(agent=dict(_0=dict(name="x", trust=one["trust"])))) for one in data[name]]
            def folder(one, status):
                return dict(id=one["id"], status=status, subject=dict(folder=dict(_0=dict(subtreeRoot=one["subtreeRoot"], projectName="E"))))
            pending = agents("pending", "pending")
            asked = [folder(dict(id="Q", subtreeRoot=here + "/copy"), "pending")] if pending and mode("asks-for-the-folder-too") else []
            if mode("names-the-project"):
                pending = [dict(one, project=here + "/copy/app/E.xcodeproj") for one in pending]
            if mode("names-another-project"):
                pending = [dict(one, project="/elsewhere/E.xcodeproj") for one in pending]
            if mode("asks-in-new-words"):
                pending = [dict(id=one["id"], kind="x") for one in pending]
            if mode("hides-the-question"):
                pending = []
            print(json.dumps(dict(permission=dict(enabled=True, unsafeAlwaysAllowAllAgents=False, permittedAgents=data["agents"],
                                                  permittedFolders=data["folders"], pendingAgentApprovals=pending,
                                                  pendingFolderApprovals=asked, deniedAgentApprovals=agents("denied", "denied"),
                                                  deniedFolderApprovals=[folder(one, "denied") for one in data["denied_folders"]],
                                                  projectAccessAttempts=data["attempts"]), running=False)))
            sys.exit()
        if words[0] == "stop":
            no_answer(data)
            sys.exit()
        if words[0] == "show-logs":
            os.makedirs(here + "/XcodeService", exist_ok=True)
            path = here + "/XcodeService/all.log"
            with open(path, "w") as file:
                file.write("" if mode("no-log") else open(here + "/log").read().replace("always", "for ever" if mode("other-words") else "always"))
            print("collecting\\n" + path)
            sys.exit()
        if not sudo:
            sys.exit(1)
        end = {{}} if "--always" in words else dict(expiration=now + 86400)
        if mode("a-day-at-most") or mode("a-day-for-the-folder") and words[0] == "allow-folder":
            end = dict(expiration=now + 86400)
        if mode("a-short-day"):
            end = dict(expiration=now + 3600)
        data["count"] += 1
        if words[0] == "allow-folder":
            if mode("no-second-folder") and data["count"] > 1 or mode("no-lasting-folder") and "--always" in words:
                sys.exit(1)
            if mode("keeps-the-older-folder") and data["folders"]:
                sys.exit()
            if mode("no-new-folder") or mode("no-new-lasting-folder") and "--always" in words:
                sys.exit(1)
            tell("folder allowed (" + how(end) + "): " + words[1], dict(id="F%d" % data["count"]))
            if mode("renamed-end"):
                end = dict(validUntil=now + 86400)
            if mode("no-end"):
                end = {{}}
            data["folders"] = [dict(id="F%d" % data["count"], subtreeRoot=words[1], **end)]
        elif words[0] == "deny":
            if mode("deny-fails"):
                sys.exit(1)
            for name, denied in (("agents", "denied"), ("folders", "denied_folders"), ("pending", "denied")):
                data[denied] += [one for one in data[name] if one["id"] == words[1]]
                data[name] = [one for one in data[name] if one["id"] != words[1]]
        elif words[0] == "approve":
            asked = [one for one in data["pending"] if one["id"] == words[1]]
            if not asked or mode("no-approval") or "unsigned" in asked[0]["trust"] and "--always" in words:
                sys.exit(1)
            if mode("renamed-end"):
                end = dict(validUntil=now + 86400)
            if mode("no-end"):
                end = {{}}
            if mode("a-day-for-the-helper"):
                end = dict(expiration=now + 86400)
            if mode("window-first") and data["windows"] == 0:      # the owner was faster
                data["windows"] += 1
                allow(data, asked[0], dict(expiration=now + 86400))
                sys.exit(1)
            allow(data, asked[0], end)
else:       # Apple's connection, started by the helper
    def say(**what):
        print(json.dumps(dict(jsonrpc="2.0", **what)), flush=True)
    def allowed():
        with known() as data:
            mine = me(data)
            found = [one for one in data["agents"] if same(one["trust"], mine) and counts(one, end_of(one))]
        return found and found[-1]
    def let_in():
        """The service asks when a project is opened, and the opening waits for the answer."""
        global now
        began = time.time()
        while not allowed():
            now = time.time() - 978307200
            with known() as data:
                mine = me(data)
                if not any(same(one["trust"], mine) for one in data["pending"]):
                    data["count"] += 1
                    data["pending"].append(dict(id="R%d" % data["count"], trust=mine))
                if mode("window") and time.time() > began + 1.5:
                    allow(data, data["pending"][0], dict(expiration=now + 86400))
            if time.time() > began + (2 if mode("nobody-answers") else 61):
                with known() as data:
                    no_answer(data)
                tell("tool call refused: XcodeOpenWorkspace | reason: awaiting user approval")
                return False
            if os.getppid() == 1:
                sys.exit()
            time.sleep(0.05)
        return True
    served = False
    for line in sys.stdin:
        message = json.loads(line)
        if message.get("method") == "initialize":
            say(id=message["id"], result=dict())        # the bridge does, whoever connects, and without the service
        elif message.get("method") == "tools/call":
            tool = message["params"]["name"]
            before = allowed()
            if not served:
                served = True
                tell("connected")
                if before:
                    tell("agent access permitted (already approved, " + ("always allow" if end_of(before) is None and not
                         mode("log-says-until") else "until 2030-01-01T00:00:00-0500") + ")", before)
                else:
                    tell("agent access pending (the user is asked when this agent first opens or creates a project)")
            if tool == "XcodeOpenWorkspace":
                if not let_in():
                    tell("tool call: " + tool)
                    say(id=message["id"], result=dict(isError=True, content=[dict(type="text", text="awaiting user approval")]))
                    continue
                if not before:
                    tell("agent access permitted (approved by user while connected)")
            with known() as data:
                closed = not any(counts(one, one.get("expiration")) for one in data["folders"]) or mode("opens-nothing") \\
                    or mode("signed-opens-nothing") and "signed" in me(data)
            if closed and tool == "XcodeOpenWorkspace":
                say(id=message["id"], result=dict(isError=True, content=[dict(type="text", text="no")]))
            else:
                if tool == "XcodeOpenWorkspace":
                    tell("project access permitted")
                tell("tool call: " + tool)
                say(id=message["id"], result=dict(structuredContent=dict(workspaceIdentifier="W")))
    if served:
        tell("disconnected")
'''


@unittest.skipUnless(shutil.which("swiftc") and sys.platform == "darwin", "needs the Swift compiler on a Mac")
class Signing(unittest.TestCase):
    really_compiled = staticmethod(build_helper.compiled)

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.top = Path(tmp.name).resolve()
        cls.folder = cls.top / "xcode"
        cls.folder.mkdir()
        cls.copy = build_helper.Copy(cls.folder, "app/E.xcodeproj", "app/L.xcconfig", "\n".join(IDENTITY) + "\n",
                                     ("local.example.app",), ())
        cls.apple = cls.top / "apple"
        cls.unsigned = build_helper.compiled(cls.copy, cls.apple)
        cls.settings = cls.top / ".local" / "xcode.toml"
        cls.settings.parent.mkdir()
        cls.settings.write_text(f'[copy]\nfolder = "{cls.folder}"\nproject = "app/E.xcodeproj"\nsettings_file = "app/L.xcconfig"\n'
                                f'settings = {json.dumps(IDENTITY)}\nbundle_ids = ["local.example.app"]\n')
        cls.apple.write_text(APPLE.format(python=sys.executable, here=str(cls.folder), team=TEAM))
        cls.apple.chmod(0o700)

    def setUp(self):
        shutil.rmtree(self.folder)
        self.copy.project_path.mkdir(parents=True)
        self.copy.settings_path.write_text(self.copy.settings)
        self.copy.helper.write_bytes(self.unsigned)
        self.copy.helper.chmod(0o500)
        self.secret().unlink(missing_ok=True)
        self.settings.with_name("xcode-approval.log").unlink(missing_ok=True)
        self.mode("")
        (self.folder / "log").touch()
        self.identities(f'  1) {NAME} "{sign_helper.KIND}: A Person (X)"')
        self.left = 5 * 3600        # today's approval has some hours to go
        end = time.time() - approve.APPLES_ZERO + self.left
        self.say(signed=[], pending=[], attempts=[], denied=[], denied_folders=[], count=0, windows=0, folders=[{"id": "F0", "subtreeRoot": str(self.copy.copy), "expiration": end}],
                 agents=[{"id": "A0", "trust": {"unsigned": {"path": str(self.copy.helper), "expiration": end,
                                                            "sha256": build_helper.fingerprint(self.unsigned)}}}])
        apple = str(self.apple)
        for one in (mock.patch.object(approve, "SERVER", [apple, "server"]), mock.patch.object(approve, "SUDO", [apple, "server", "sudo"]),
                    mock.patch.object(build_helper, "CODESIGN", [apple, "codesign"]),
                    mock.patch.object(sign_helper, "SECURITY", [apple, "security"]),
                    mock.patch.object(approve, "xcode_is_open", lambda: False), mock.patch.object(approve, "TRIES", 1),
                    mock.patch.object(approve, "LATE", (0, 0)),
                    mock.patch.object(approve, "ANSWER", 4), mock.patch.object(approve, "OPENS", 10),
                    mock.patch.object(approve, "WINDOW", 1), mock.patch.object(build_helper, "compiled", lambda _copy: self.unsigned),
                    mock.patch.object(sys, "stdin", mock.Mock(isatty=lambda: True))):
            one.start()
            self.addCleanup(one.stop)

    def secret(self):
        return self.settings.with_name("xcode-signing.toml")

    def mode(self, words):
        (self.folder / "mode").write_text(words)

    def identities(self, text):
        (self.folder / "identities").write_text(text)

    def say(self, **data):
        (self.folder / "apple.json").write_text(json.dumps(data))

    def knows(self):
        return json.loads((self.folder / "apple.json").read_text())

    def typed(self):
        path = self.folder / "typed"
        return path.read_text().splitlines() if path.exists() else []

    def run_it(self, *more, command=sign_helper):
        (self.folder / "typed").unlink(missing_ok=True)
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = command.main([str(self.settings), *more])
        self.said = said.getvalue()
        self.kept = self.settings.with_name("xcode-approval.log").read_text()
        for secret in (NAME, OTHER, TEAM, "A Person"):
            self.assertNotIn(secret, self.said + self.kept)
        with seat.ahead_of_all(self.folder) as mine:
            self.assertTrue(mine)       # the seat and the line are free again
        self.assertFalse((self.folder / "helper.new").exists())
        return code

    def signed(self):
        self.assertEqual(self.run_it(), 0, self.said)
        self.assertIn("All done", self.said)

    def as_before(self):
        """The helper of before, exactly, still approved, and nothing left of the signed one."""
        self.assertIn("NOT DONE", self.said)
        self.assertNotIn("All done", self.said)
        self.assertEqual(self.copy.helper.read_bytes(), self.unsigned)
        self.assertFalse(self.copy.record.exists() or (self.folder / "helper.before").exists())
        data = self.knows()
        self.assertEqual([one["id"] for one in data["agents"]], ["A0"])
        self.assertEqual(data["pending"], [])
        self.assertIsNone(build_helper.problem(self.copy))

    # it works

    def test_signs_and_allows_both_for_good_while_todays_approval_counts(self):
        self.signed()
        data = self.knows()
        new = [one for one in data["agents"] if one["id"] != "A0"]
        self.assertEqual([one["trust"] for one in new],
                         [{"signed": {"teamIdentifier": TEAM, "signingIdentifier": "crewcontrol.xcode-helper"}}])
        self.assertEqual([(one["subtreeRoot"], "expiration" in one) for one in data["folders"]], [(str(self.copy.copy), False)])
        self.assertEqual([line.split()[0] if line[0] == "-" else line.split()[2] for line in self.typed()],
                         ["-v", "approve", "allow-folder", "-k"])      # the copy's permission of today goes last
        self.assertNotEqual(self.copy.helper.read_bytes(), self.unsigned)
        self.assertEqual(self.copy.helper.stat().st_mode & 0o777, 0o500)
        self.assertTrue(build_helper.belongs(self.copy))
        self.assertIsNone(build_helper.problem(self.copy))
        self.assertFalse((self.folder / "helper.before").exists())

    def test_who_signed_is_only_written_down_beside_the_settings(self):
        self.signed()
        self.assertEqual(sign_helper.identity(self.settings), {"certificate": NAME, "team": TEAM})
        self.assertEqual(self.secret().stat().st_mode & 0o777, 0o600)
        self.assertNotIn(TEAM, self.copy.record.read_text())
        elsewhere = self.top / "xcode.toml"
        shutil.copy(self.settings, elsewhere)
        self.addCleanup(elsewhere.unlink)
        with contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(sign_helper.main([str(elsewhere)]), 1)
        self.assertIn(".local/", said.getvalue())

    def test_running_it_again_changes_nothing_and_needs_no_new_signature(self):
        self.signed()
        before, data = self.copy.helper.read_bytes(), self.knows()
        self.mode("key-refused")
        self.signed()
        self.assertEqual(self.copy.helper.read_bytes(), before)
        self.assertEqual(self.knows()["agents"], data["agents"])

    def test_a_new_version_of_the_helper_is_signed_again_and_needs_no_new_approval(self):
        self.signed()
        newer = self.really_compiled(dataclasses.replace(self.copy, launch_arguments=("-new",)), self.apple)
        before, record = self.copy.helper.read_bytes(), self.copy.record.read_text()
        with mock.patch.object(build_helper, "compiled", lambda _copy: newer):
            self.mode("no-lasting-folder")      # one that fails goes back to the signed helper of before, which stays allowed
            self.assertEqual(self.run_it(), 1)
            self.assertIn("The crew can go on as before", self.said)
            self.assertEqual((self.copy.helper.read_bytes(), json.loads(self.copy.record.read_text())), (before, json.loads(record)))
            self.mode("")
        with mock.patch.object(build_helper, "compiled", lambda _copy: newer):
            self.assertFalse(build_helper.belongs(self.copy))
            self.signed()
            self.assertTrue(build_helper.belongs(self.copy))
        self.assertNotEqual(self.copy.helper.read_bytes(), before)

    # Apple's question

    def log(self):
        """What the stand-in wrote about the helper, in the words of Apple's own log."""
        return "\n".join(line.split(" | ")[1] for line in (self.folder / "log").read_text().splitlines() if "folder" not in line)

    def test_apple_asks_when_the_project_is_opened_and_not_before(self):
        """The stand-in does what the real log shows, and connecting alone asks nothing and leaves no line."""
        helper = approve.Helper(self.copy.helper)
        self.say(**{**self.knows(), "agents": []})
        helper.ask("connect")
        time.sleep(0.3)
        self.assertEqual((self.knows()["pending"], (self.folder / "log").read_text()), ([], ""))
        helper.close()
        self.mode("nobody-answers")
        helper = approve.Helper(self.copy.helper)
        helper.ask("connect")
        with self.assertRaises(approve.HelperError):
            helper.ask("open")
        helper.close()
        self.assertEqual(self.log().removesuffix("\ndisconnected"), REFUSED)
        (self.folder / "log").write_text("")
        self.mode("")
        self.signed()
        self.assertEqual(self.log(), f"{ASKED}\n{LATER}")       # the approval, and the check after it

    def test_the_question_may_name_the_crews_own_project(self):
        self.mode("names-the-project")
        self.signed()

    def test_a_question_that_cant_be_found_is_answered_in_the_window(self):
        for word in ("hides-the-question", "asks-in-new-words"):
            with self.subTest(word=word):
                self.doCleanups()
                self.setUp()
                self.mode(word + " window")
                self.assertEqual(self.run_it(command=approve), 0, self.said)
                self.assertIn("please allow it there", self.said)
                self.assertFalse([line for line in self.typed() if " approve " in line])        # never one that isn't surely ours

    def test_the_owner_may_be_faster_in_the_window(self):
        self.mode("window-first")
        self.assertEqual(self.run_it(command=approve), 0, self.said)
        self.setUp()
        self.mode("window-first")
        self.signed()       # the window gave one day, so that went away and the second question got the lasting answer
        self.assertIn("only for a time", self.said)
        self.assertEqual(len([one for one in self.knows()["agents"] if "signed" in one["trust"]]), 1)

    def test_todays_approval_only_goes_when_everything_else_works(self):
        self.mode("opens-nothing")
        self.assertEqual(self.run_it(command=approve), 1)
        self.assertIn("didn't open", self.said)
        self.assertNotIn("gone too", self.said)
        self.assertEqual([one["id"] for one in self.knows()["agents"]], ["A0"])
        self.assertFalse([line for line in self.typed() if " deny " in line])

    def test_what_was_said_is_kept_for_the_crew(self):
        self.mode("sees-no-signature")
        self.assertEqual(self.run_it(), 1)
        path = self.settings.with_name("xcode-approval.log")
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        for words in ("2. macOS asks for your Mac password", "doesn't see that the helper is signed", '"pending"', "asked Apple's service: stop",
                      "Exit code 0", "the end of Apple's log", "NOT DONE, for the reason above"):
            self.assertIn(words, self.kept)
        path.chmod(0o644)
        for signer in ("Apple Development: A Person (ABCDE12345)", "Developer ID Application: A Person, Inc. (Any) (ABCDE12345)", "ABCDE12345",
                       "Apple Development: A Person"):
            approve.note(f"x | signed by: {signer} | grant: R1")
            self.assertRegex(path.read_text().splitlines()[-1], r" x \| signed by: \(hidden\) ?\| grant: R1$")
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)       # also one that was there and readable for others
        approve.hide("a secret")
        approve.note(f'"teamIdentifier": "ABCDE12345", signed by: ABCDE12345 | {"C" * 40} a secret, signed by: crewcontrol.xcode-helper')
        last = path.read_text().splitlines()[-1]
        self.assertTrue(last.endswith('"teamIdentifier": "(hidden)", signed by: (hidden) | (hidden) (hidden), signed by: crewcontrol.xcode-helper'), last)
        elsewhere = self.top / "elsewhere"
        elsewhere.mkdir()
        approve.keep_words(elsewhere / "xcode.toml")
        self.assertEqual(list(elsewhere.iterdir()), [])       # only in .local/, which git leaves alone

    # it fails, and everything is as it was

    def test_every_failure_leaves_todays_helper_and_its_approval(self):
        self.fails(("key-refused", "wasn't signed", "sign"), ("wrong-certificate", "not in the way", "sign"),
                   ("wrong-password", "password", "password"), ("no-approval", "wasn't allowed", ""),
                   ("sees-no-signature", "doesn't see", ""))

    def test_every_failure_with_apples_approvals_does_too(self):
        self.fails(("a-day-at-most", "write down a lasting approval", ""), ("a-day-for-the-folder", "not for the time", ""), ("log-says-until", "only allowed for a time", ""),
                   ("no-lasting-folder", "folder wasn't allowed", ""), ("signed-opens-nothing", "didn't open", ""))

    def test_every_failure_with_apples_question_does_too(self):
        self.fails(("a-day-for-the-helper", "write down a lasting approval", ""), ("names-another-project", "nothing was allowed", ""),
                   ("asks-for-the-folder-too", "Both questions are the crew's own", ""),
                   ("nobody-answers hides-the-question", "never let the helper in", ""))

    def fails(self, *cases):
        for word, why, first in cases:
            with self.subTest(word=word):
                self.doCleanups()
                self.setUp()
                self.mode(word)
                self.assertEqual(self.run_it(), 1)
                self.assertIn(why, self.said)
                self.as_before()
                if first:
                    self.assertIn("same one as before", self.said)
                    self.assertFalse([line for line in self.typed() if line[0] != "-"])
                else:
                    self.assertIn("The crew can go on as before", self.said)
                    self.assertTrue(self.said.rstrip().splitlines()[-1].startswith("NOT DONE"))       # not only somewhere above
                self.assertIn("NOT DONE", self.kept)

    def test_says_so_when_the_new_approval_cant_be_taken_back(self):
        self.mode("signed-opens-nothing deny-fails")
        self.assertEqual(self.run_it(), 1)
        self.assertIn("still allowed", self.said)
        self.assertIn("sudo xcrun mcp-server deny R", self.said)
        self.assertEqual(self.copy.helper.read_bytes(), self.unsigned)
        self.mode("")       # nothing goes on as if it were strict, and --back takes it away
        self.assertEqual(self.run_it(command=approve), 1)
        self.assertIn("--back", self.said)
        self.assertEqual(self.run_it("--back"), 0, self.said)
        self.assertFalse([one for one in self.knows()["agents"] if "signed" in one["trust"]])

    def test_says_so_when_todays_approval_is_over_after_a_failure(self):
        data = self.knows()
        for entry in (data["folders"][0], data["agents"][0]["trust"]["unsigned"]):
            entry["expiration"] -= DAY
        self.say(**data)
        self.mode("no-approval")
        self.assertEqual(self.run_it(), 1)
        self.assertIn("run approve.py", self.said)
        self.assertNotIn("can go on", self.said)
        self.assertEqual(self.copy.helper.read_bytes(), self.unsigned)

    def test_the_copys_permission_of_today_is_touched_last(self):
        """Apple may keep the older one, so that it has to go first. Then a failure must not have cost it before its turn."""
        before = self.knows()["folders"]
        self.mode("keeps-the-older-folder no-new-folder no-approval")
        self.assertEqual(self.run_it(), 1)
        self.as_before()
        self.assertEqual(self.knows()["folders"], before)
        self.assertFalse([line for line in self.typed() if " allow-folder " in line])
        self.assertIn("The crew can go on as before", self.said)

    def test_the_copy_comes_first_when_its_permission_doesnt_last_long_enough(self):
        for left in (-60, 60):
            with self.subTest(left=left):
                self.doCleanups()
                self.setUp()
                data = self.knows()
                data["folders"][0]["expiration"] = time.time() - approve.APPLES_ZERO + left
                self.say(**data)
                self.signed()
                self.assertEqual([line.split()[2] for line in self.typed() if line[0] != "-"][:2], ["allow-folder", "approve"])

    def test_a_copys_permission_that_got_lost_is_given_again(self):
        self.mode("keeps-the-older-folder no-new-lasting-folder")
        self.assertEqual(self.run_it(), 1)
        self.as_before()
        self.assertIn("It's allowed again, for 24 hours", self.said)
        self.assertIn("The crew can go on as before", self.said)
        self.assertTrue(approve.good(self.knows()["folders"], False))
        self.setUp()
        self.mode("keeps-the-older-folder no-new-folder")
        self.assertEqual(self.run_it(), 1)
        self.as_before()
        self.assertIn("couldn't be allowed again", self.said)
        self.assertIn("run approve.py", self.said)
        self.assertNotIn("can go on", self.said)

    def test_what_was_denied_or_only_tried_isnt_allowed(self):
        self.mode("no-approval")
        self.assertEqual(self.run_it(), 1)
        self.as_before()
        data = self.knows()
        self.assertTrue([one for one in data["attempts"] + data["denied"] if "signed" in one.get("agent", one)["trust"]])
        self.assertIn("The signed helper isn't allowed any more", self.said)
        self.assertNotIn("still allowed", self.said)
        stranger = {"signed": {"teamIdentifier": "SOMEONE", "signingIdentifier": "other"}}
        data["attempts"].append({"id": "S1", "agent": {"name": "other", "trust": stranger}, "endpoints": []})
        data["denied"].append({"id": "S2", "trust": stranger})
        data["denied_folders"].append({"id": "S3", "subtreeRoot": "/elsewhere"})
        self.say(**data)
        seen = approve.status()
        self.assertEqual({one["id"] for one in approve.permissions(seen)}, {"A0", "F0"})
        self.assertEqual((approve.of_the_helper(seen, self.copy, TEAM), sign_helper.ours(seen, self.copy, TEAM)), ([], []))
        self.mode("")
        self.signed()

    def test_a_stop_from_outside_puts_everything_back(self):
        real = approve.allow_folder

        def stopped(*words, **more):
            os.kill(os.getpid(), signal.SIGHUP)
            real(*words, **more)
        was = signal.getsignal(signal.SIGHUP)
        with mock.patch.object(approve, "allow_folder", stopped):
            self.assertEqual(self.run_it(), 1)
        self.assertIn("It was stopped", self.said)
        self.as_before()
        self.assertEqual(signal.getsignal(signal.SIGHUP), was)

    def cut_off(self, when):
        """The power goes: nothing is put back."""
        class PowerCut(BaseException):
            pass
        with mock.patch.object(sign_helper.approve, when, mock.Mock(side_effect=PowerCut)), self.assertRaises(PowerCut):
            self.run_it()
        self.assertTrue((self.folder / "helper.before").exists())
        self.assertIsNone(build_helper.problem(self.copy))

    def test_after_a_power_cut_it_goes_on_or_goes_back(self):
        self.cut_off("renew")
        self.signed()
        self.assertFalse((self.folder / "helper.before").exists())
        self.doCleanups()
        self.setUp()
        self.cut_off("allow_folder")
        self.mode("no-lasting-folder")
        self.assertEqual(self.run_it(), 1)
        self.as_before()

    def test_a_power_cut_between_the_record_and_the_helper(self):
        real = os.replace

        def cut(old, new):
            if Path(new) == self.copy.helper:
                raise KeyboardInterrupt
            real(old, new)
        with mock.patch.object(sign_helper.os, "replace", cut), self.assertRaises(KeyboardInterrupt):
            self.run_it()
        self.assertEqual(self.copy.helper.read_bytes(), self.unsigned)
        self.assertIsNone(build_helper.problem(self.copy))
        self.signed()

    def test_a_stop_at_the_very_end_changes_nothing_any_more(self):
        for moment in ("before", "after"):
            with self.subTest(moment=moment):
                self.doCleanups()
                self.setUp()
                real = sign_helper.Swap.done

                def done(swap, unsigned):
                    if moment == "before":
                        os.kill(os.getpid(), signal.SIGINT)
                    real(swap, unsigned)
                    os.kill(os.getpid(), signal.SIGHUP)
                with mock.patch.object(sign_helper.Swap, "done", done):
                    self.signed()
                self.assertNotIn("before is in its place", self.said)
                self.assertTrue([one for one in self.knows()["agents"] if "signed" in one["trust"]])
                self.assertTrue(build_helper.belongs(self.copy))

    def test_an_error_nobody_thought_of_puts_everything_back(self):
        with mock.patch.object(approve, "allow_folder", mock.Mock(side_effect=KeyError("new"))):
            self.assertEqual(self.run_it(), 1)
        self.assertIn("unforeseen", self.said)
        self.assertIn("The crew can go on as before", self.said)
        self.as_before()

    def test_never_done_when_apples_words_are_unknown(self):
        for word in ("renamed-end", "other-words", "no-log"):
            with self.subTest(word=word):
                self.doCleanups()
                self.setUp()
                self.mode(word)
                self.assertEqual(self.run_it(), 1)
                self.assertNotIn("All done", self.said)
                self.assertIn("NOT SURE", self.said)
                self.assertIn("xcrun mcp-server status", self.said)
                self.assertTrue(build_helper.belongs(self.copy))        # it works, so it stays
                self.assertFalse("was" in build_helper.record(self.copy))
                self.mode("")
        self.assertFalse(list((self.folder / "XcodeService").iterdir()))

    def test_a_missing_end_is_an_error_for_the_unsigned_helper(self):
        for word in ("no-end", "renamed-end"):
            with self.subTest(word=word):
                self.doCleanups()
                self.setUp()
                self.mode(word)
                self.assertEqual(self.run_it(command=approve), 1)
                self.assertIn("names no end", self.said)
                self.assertNotIn("All done", self.said)
                self.assertEqual(len(self.knows()["folders"]), 1)       # what Apple gave last stays
        self.assertEqual(self.run_it("--back"), 1)
        self.assertNotIn("All done", self.said)
        self.setUp()
        data = self.knows()
        del data["agents"][0]["trust"]["unsigned"]["expiration"]
        self.say(**data)
        self.assertEqual(self.run_it(command=approve), 1)
        self.assertEqual([one["id"] for one in self.knows()["agents"]], ["A0"])     # and nothing is taken away for that

    def test_a_folder_that_lasts_from_a_failed_signing_isnt_in_the_way(self):
        self.mode("log-says-until")
        self.assertEqual(self.run_it(), 1)
        self.assertIn("allowed without an end. That can stay", self.said)
        self.assertNotIn("expiration", self.knows()["folders"][0])      # it stayed allowed for good
        for word in ("keeps-the-older-folder", ""):
            with self.subTest(word=word):
                self.mode(word)
                data = self.knows()
                data["folders"][0].pop("expiration", None)
                self.say(**data)
                self.assertEqual(self.run_it(command=approve), 0, self.said)
                self.assertTrue(approve.good(self.knows()["folders"], False))

    def test_says_that_the_older_folder_permission_is_gone_too(self):
        self.mode("a-short-day no-second-folder")
        self.assertEqual(self.run_it(command=approve), 1)
        self.assertIn("gone too. Running this again brings it back", self.said)
        self.assertEqual(self.knows()["folders"], [])
        self.mode("")
        self.assertEqual(self.run_it(command=approve), 0, self.said)

    def test_a_line_that_comes_late_in_apples_log(self):
        real, looks = approve.apples_log, []

        def late():
            looks.append(1)
            return real() if len(looks) > 1 else real().replace("folder allowed (always)", "folder allowed (24 hours)")
        with mock.patch.object(approve, "apples_log", late):
            self.signed()
        self.assertEqual(len(looks), 2)

    def test_an_approval_of_an_older_build_isnt_taken_for_this_ones(self):
        data = self.knows()
        old = data["agents"][0]["trust"]["unsigned"]
        old["expiration"] += DAY
        old["sha256"] = "0" * 64
        self.say(**data)
        self.assertEqual(self.run_it(command=approve), 0, self.said)
        self.assertEqual([one["trust"]["unsigned"]["sha256"] for one in self.knows()["agents"]],
                         ["0" * 64, build_helper.fingerprint(self.unsigned)])

    def test_the_unsigned_command_waits_for_nobody_and_disturbs_nobody(self):
        with seat._line(self.folder) as line:
            place = seat.heavy_run.take(line / "2-1-1.wait")
        with place, contextlib.redirect_stderr(io.StringIO()) as said:
            self.assertEqual(approve.main([str(self.settings)]), 1)
        self.assertIn("waits for it", said.getvalue())
        self.assertEqual(self.typed(), [])

    def test_putting_back_that_was_cut_off_can_be_done_again(self):
        self.cut_off("renew")
        swap = sign_helper.Swap(self.copy)
        os.replace(swap.before, self.copy.helper)       # and the power goes again
        self.signed()

    # it doesn't start

    def test_doesnt_start_while_somebody_has_the_seat_or_waits_for_it(self):
        with seat.take(self.folder, "a turn"):
            with contextlib.redirect_stdout(io.StringIO()) as said:
                self.assertEqual(sign_helper.main([str(self.settings)]), 1)
            self.assertIn("using Xcode right now", said.getvalue())
        with seat._line(self.folder) as line:
            place = seat.heavy_run.take(line / "2-1-1.wait")
        with place, contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(sign_helper.main([str(self.settings)]), 1)
        self.assertIn("waits for it", said.getvalue())
        self.assertEqual(self.typed(), [])
        self.assertEqual(self.copy.helper.read_bytes(), self.unsigned)

    def test_nobody_gets_the_seat_while_it_works(self):
        with seat.ahead_of_all(self.folder) as mine:
            self.assertTrue(mine)
            until = time.monotonic() + 1
            stopped = type("Until", (), {"__bool__": lambda self: time.monotonic() > until})()
            self.assertIsNone(seat.wait_for(self.folder, "check", lambda: seat.take(self.folder, "x"), stopped, pause=0.05))
        taken = seat.wait_for(self.folder, "check", lambda: seat.take(self.folder, "x"), [])
        self.assertTrue(taken)
        taken.close()

    def test_doesnt_start_when_something_isnt_right(self):
        def stranger():
            data = self.knows()
            data["agents"].append({"id": "S", "trust": {"signed": {"teamIdentifier": TEAM, "signingIdentifier": "other"}}})
            self.say(**data)
        for do, why in ((lambda: self.copy.settings_path.write_text("other"), "own settings"),
                        (lambda: (self.copy.helper.chmod(0o700), self.copy.helper.write_bytes(self.unsigned + b"x")), "isn't one that"),
                        (lambda: self.identities("     0 valid identities found"), "has 0 valid"),
                        (lambda: self.identities(f'  1) {NAME} "Apple Development: A"\n  2) {OTHER} "Apple Development: B"'), "has 2 valid"),
                        (lambda: self.identities(f'  1) {NAME} "Apple Distribution: A"'), "has 0 valid"), (stranger, "Something else")):
            with self.subTest(why=why):
                self.doCleanups()
                self.setUp()
                do()
                self.assertEqual(self.run_it(), 1)
                self.assertIn(why, self.said)
                self.assertEqual([line for line in self.typed() if line != "-k"], [])
                self.assertFalse(self.copy.record.exists())

    # before every turn

    def turn(self):
        one = turn.Turn(self.copy, {}, [])
        started = mock.Mock(side_effect=AssertionError("it was started"))
        with mock.patch.object(turn, "Helper", started):
            one.begin("fix", [], lambda _what: None)

    def test_a_turn_begins_only_with_the_helper_that_was_signed(self):
        with self.assertRaisesRegex(AssertionError, "it was started"):
            self.turn()         # the unsigned one: Apple's approval looks at its content
        self.signed()
        with self.assertRaisesRegex(AssertionError, "it was started"):
            self.turn()
        good, record = self.copy.helper.read_bytes(), self.copy.record.read_text()

        def helper(content):
            self.copy.helper.unlink()
            self.copy.helper.write_bytes(content)
            self.copy.helper.chmod(0o500)
        for do in (lambda: helper(good + b"x"), lambda: helper(self.unsigned), self.copy.record.unlink,
                   lambda: self.copy.record.write_text("{"), lambda: self.copy.record.write_text('{"helper": "x", "unsigned": "y"}')):
            do()
            with self.assertRaisesRegex(turn.Refused, "signed"):
                self.turn()
            helper(good)
            self.copy.record.write_text(record)
        self.assertIsNone(build_helper.problem(self.copy))

    # back to strict, and the unsigned helper's own command

    def test_back_to_strict(self):
        self.signed()
        self.assertEqual(self.run_it("--back"), 0, self.said)
        data = self.knows()
        self.assertEqual(self.copy.helper.read_bytes(), self.unsigned)
        self.assertFalse(self.copy.record.exists())
        self.assertEqual([list(one["trust"]) for one in data["agents"]], [["unsigned"]])
        for end in (data["agents"][0]["trust"]["unsigned"]["expiration"], data["folders"][0]["expiration"]):
            self.assertGreater(end + approve.APPLES_ZERO, time.time() + 23 * 3600)
        self.assertIn("allowed until", self.said)
        self.assertEqual(self.run_it("--back"), 0, self.said)

    def test_back_that_fails_never_gives_the_signed_approval_again(self):
        self.signed()
        self.mode("no-approval")
        data = self.knows()
        data["agents"] = [one for one in data["agents"] if one["id"] != "A0"]
        self.say(**data)
        self.assertEqual(self.run_it("--back"), 1)
        self.assertIn("halfway", self.said)
        self.assertEqual(self.knows()["agents"], [])
        self.mode("")
        self.assertEqual(self.run_it("--back"), 0, self.said)

    def test_the_unsigned_command_really_renews_an_approval_that_still_counts(self):
        self.assertEqual(self.run_it(command=approve), 0, self.said)
        data = self.knows()
        self.assertEqual(len(data["agents"]), 1)
        self.assertGreater(data["agents"][0]["trust"]["unsigned"]["expiration"] + approve.APPLES_ZERO, time.time() + 23 * 3600)
        self.assertIn("All done", self.said)
        before = self.knows()["agents"]
        self.assertEqual(self.run_it(command=approve), 0, self.said)        # just renewed, so nothing is taken away
        self.assertEqual(self.knows()["agents"], before)
        self.mode("keeps-the-older-folder")
        data = self.knows()
        data["folders"][0]["expiration"] -= 3 * 3600
        self.say(**data)
        self.assertEqual(self.run_it(command=approve), 0, self.said)
        self.assertGreater(self.knows()["folders"][0]["expiration"] + approve.APPLES_ZERO, time.time() + 23 * 3600)

    def test_the_unsigned_command_never_says_done_when_nothing_was_renewed(self):
        self.mode("deny-fails")
        self.assertEqual(self.run_it(command=approve), 1)
        self.assertNotIn("All done", self.said)
        self.assertEqual([one["id"] for one in self.knows()["agents"]], ["A0"])
        self.mode("no-approval")
        self.assertEqual(self.run_it(command=approve), 1)
        self.assertIn("gone too", self.said)
        self.mode("")
        self.signed()
        self.assertEqual(self.run_it(command=approve), 1)
        self.assertIn("sign_helper.py", self.said)

    def test_the_build_command_knows_a_signed_helper(self):
        self.signed()
        there = self.copy.helper.read_bytes()

        def build(*more):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                return build_helper.main([str(self.settings), "--to", str(self.copy.helper), *more])
        self.assertEqual(build(), 0)
        self.assertEqual(self.copy.helper.read_bytes(), there)
        with mock.patch.object(build_helper, "compiled", lambda _copy: b"newer"):
            self.assertEqual(build(), 2)
            self.assertEqual(self.copy.helper.read_bytes(), there)
            self.assertEqual(build("--replace"), 0)
        self.assertFalse(self.copy.record.exists())


if __name__ == "__main__":
    unittest.main()
