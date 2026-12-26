"""Ready-made code instead of a build plug-in: with an app of its own, and a script as its build."""

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "xcode_turn")]

import approve  # noqa: E402
import build_helper  # noqa: E402
import prepare  # noqa: E402
import ready_made  # noqa: E402
import short_test  # noqa: E402

PLIST = ('<?xml version="1.0"?><plist version="1.0"><dict><key>CFBundleIdentifier</key><string>local.example.app</string>'
         '<key>Server</key><string>{address}</string></dict></plist>')


class ReadyMade(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.app, self.folder = self.home / "app", self.home / "xcode"
        (self.app / "Example.xcodeproj").mkdir(parents=True)
        for name, text in (("Example.xcodeproj/project", "x"), ("Package.swift", "plugin\nrest\n"), (".gitignore", "Local.xcconfig\nbuild/\n")):
            (self.app / name).write_text(text)
        for command in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "first"]):
            subprocess.run(["git", "-C", str(self.app), "-c", "user.name=T", "-c", "user.email=t@example.com", *command],
                           check=True, capture_output=True)
        self.address = "http://127.0.0.1:1"
        self.settings = self.home / "xcode.toml"
        self.settings.write_text(f'[copy]\nfolder = "{self.folder}"\nproject = "Example.xcodeproj"\nsettings_file = "Local.xcconfig"\n'
                                 'settings = ["A = b"]\nbundle_ids = ["local.example.app"]\nlaunch_arguments = []\n')
        self.write()
        self.copy = build_helper.load(self.settings)
        self.folder.mkdir()
        prepare.make_copy(self.copy, self.app, "HEAD")
        self.copy.helper.write_text("helper")
        self.said, self.commands = {"allowed": 1}, []
        for module, name, value in ((ready_made, "PLACE", self.home / "made"), (ready_made, "HERE", self.home / "repo/xcode_turn"),
                                    (ready_made, "TRUST", self.home / "trust"), (ready_made, "run", self.run_it),
                                    (approve, "status", lambda: dict(self.said)), (approve, "xcode_is_open", lambda: False),
                                    (short_test, "said_by", lambda *_: "")):
            patch = mock.patch.object(module, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def write(self, **changed):
        table = {"build": ["build"], "made": "build/made", "into": "Made", "manifest": "Package.swift", "replace": [["plugin\n", ""]],
                 "resolve": [], "check": [["check"]], "built": ["build/Info.plist"], **changed}
        (self.home / "xcode-turn.toml").write_text(
            f'target = "Example"\n[expected]\nA = "local.example.app"\nB = "{self.address}"\n[devices]\nmac = {{platformName = "macOS"}}\n[test]\n'
            f'source = "{self.app}"\ncommit = "HEAD"\nport = 1\ncrew_folders = []\nlaunch_arguments = []\n'
            + "".join(f'{name} = "x"\n' for name in sorted(short_test.KEYS - {"source", "commit", "port", "crew_folders", "launch_arguments"}))
            + "[ready_made]\n" + "".join(f"{name} = {json.dumps(value)}\n" for name, value in table.items()))

    def run_it(self, folder, test, words, log):
        """What the builds would do."""
        self.commands.append(words)
        (folder / "build").mkdir(exist_ok=True)
        if words == ["build"]:
            (folder / "build/made").mkdir()
            (folder / "build/made/Client.swift").write_text("client")
        else:
            self.assertEqual((folder / "Package.swift").read_text(), "rest\n")
            (folder / "build/Info.plist").write_text(PLIST.format(address=self.address))
            if words == ["trusting"]:
                (self.home / "trust").mkdir()

    def did(self, what):
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = ready_made.main([what, str(self.settings)])
        return code, said.getvalue()

    def test_the_same_app_gives_the_same_commit_and_it_gets_into_the_folder_that_was_approved(self):
        self.assertEqual(self.did("make")[0], 0)
        first = json.loads((self.home / "made/result.json").read_text())
        self.assertEqual(self.did("make")[0], 0)
        self.assertEqual(json.loads((self.home / "made/result.json").read_text()), first)
        self.assertFalse((self.home / "made/check/build").exists())
        before, original = self.copy.copy.stat().st_ino, short_test.fingerprint(self.copy.copy)
        for _ in range(2):      # a second time changes nothing
            code, said = self.did("put")
            self.assertEqual(code, 0, said)
        self.assertEqual(self.copy.copy.stat().st_ino, before)
        self.assertEqual((self.copy.copy / "Made/Client.swift").read_text(), "client")
        self.assertEqual(self.copy.settings_path.read_text(), "A = b\n")
        self.assertTrue(prepare.is_ready_made(self.copy.copy, first["app's commit"]))
        self.assertFalse(prepare.is_ready_made(self.app, first["app's commit"]))
        backups = self.home / "repo/.local"
        self.assertEqual(short_test.fingerprint(backups / "backup-original/copy"), original)
        self.assertEqual(short_test.fingerprint(backups / "backup-ready-made/copy"), short_test.fingerprint(self.copy.copy))

    def test_it_stops_when_something_isnt_as_it_should_be(self):
        for changed, address, why in (({"replace": [["nothing", ""]]}, None, "0 times"), ({"check": [["trusting"]]}, None, "trust changed"),
                                      ({}, "https://example.com", "was built with")):
            self.write(**changed)
            self.address, old = address or self.address, self.address
            code, said = self.did("make")
            self.address = old
            self.assertEqual((code, why in said), (1, True), said)
            self.assertFalse((self.home / "made/result.json").exists())

    def test_a_lost_approval_is_an_error(self):
        self.did("make")
        with mock.patch.object(approve, "status", mock.Mock(side_effect=[{"allowed": 1}, {}])):
            code, said = self.did("put")
        self.assertEqual((code, "approval isn't the same" in said), (1, True), said)


if __name__ == "__main__":
    unittest.main()
