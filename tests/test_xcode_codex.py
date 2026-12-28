"""The starter for Codex and the seat's look for agents outside it, with a stand-in for Codex. No setting of Orca is touched."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "xcode_turn"), str(ROOT)]

import codex_agents  # noqa: E402
import heavy_run  # noqa: E402
import seat  # noqa: E402
from tests.test_xcode_seat import until  # noqa: E402

STARTER = str(ROOT / "xcode_turn" / "codex")
# Says all it was given, tries to start two of the refused programs, and gives a result of its own.
SCRIPT = """#!/bin/bash
printf 'arg=%s\\n' "$@"
echo "cwd=$(pwd -P)"; echo "pid=$$"; echo "in=$(cat)"
echo "fenced=${CREW_FENCED:-no}"
/bin/launchctl version >/dev/null 2>&1 && echo launchctl=works || echo launchctl=refused
/bin/bash -c '/usr/bin/open -h' 2>&1 | grep -q 'not permitted' && echo open=refused || echo open=works
echo "problem" >&2
exit 7
"""
PROGRAM = '#include <unistd.h>\nint main(void) { sleep(60); return 0; }\n'
SAME_AS_ALWAYS = {"SHLVL", "_", "PWD", "OLDPWD"}     # bash itself changes these, and Codex's own shells do too


@unittest.skipUnless(Path("/usr/bin/sandbox-exec").exists(), "needs macOS")
class WithCodex(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.folder = self.home / ".crewcontrol" / "xcode"
        self.crew, self.own = self.home / "crew work" / "app", self.home / "own" / "app"
        self.bin = self.home / "bin"
        for one in (self.folder, self.crew / "deep", self.own, self.bin):
            one.mkdir(parents=True)
        (self.home / f"crew-xcrun-{os.getuid()}{str(self.home).replace('/', '-')}").touch()     # see test_xcode_fence
        self.list([str(self.home / "nowhere"), "~/crew work"])
        self.variables = {**os.environ, "HOME": str(self.home), "TMPDIR": str(self.home),
                          "PATH": f"{self.bin}:/usr/bin:/bin"}
        self.variables.pop("CREW_FENCED", None)

    def list(self, folders):
        (self.folder / "folders").write_text(json.dumps(folders))

    def codex(self, text=SCRIPT, at=None):
        path = (at or self.bin) / "codex"
        path.write_text(text)
        path.chmod(0o755)
        return str(path)

    def start(self, command, at, *arguments, **variables):
        return subprocess.run([command, *arguments], cwd=at, env={**self.variables, **variables}, input="hello",
                              capture_output=True, text=True, timeout=60)


class Starter(WithCodex):
    def test_in_a_crew_folder_codex_is_inside_the_fence(self):
        self.codex()
        link = self.home / "link"
        link.symlink_to(self.crew)
        for at in (self.crew, self.crew / "deep", self.crew.parent, self.folder, link, str(self.crew).replace("crew work", "CREW work")):
            with self.subTest(at=at):
                done = self.start(STARTER, at, "app-server", "-c", "a  'b'=\"c\"")
                self.assertEqual(done.returncode, 7, done.stderr)
                self.assertIn("arg=app-server\narg=-c\narg=a  'b'=\"c\"\n", done.stdout)
                self.assertIn("in=hello\nfenced=1\nlaunchctl=refused\nopen=refused\n", done.stdout)
                self.assertEqual(done.stderr, "problem\n")

    def test_without_any_word_and_with_a_space_in_its_place(self):
        place = self.home / "my programs"
        place.mkdir()
        self.codex(at=place)
        for at, fenced in ((self.crew, "1"), (self.own, "no")):
            done = self.start(STARTER, at, PATH=f"{place}:/usr/bin:/bin")
            self.assertEqual(done.returncode, 7, done.stderr)
            self.assertIn(f"fenced={fenced}\n", done.stdout)

    def test_the_owners_chats_are_as_without_the_starter(self):
        """Same words, input, output, result, folder and surroundings, and the same process: Orca watches and ends that."""
        real = self.codex(SCRIPT.replace('echo "pid=$$";', "env | sort;"))
        beside = self.home / "crew work too"        # begins like a crew folder, and isn't one
        beside.mkdir()
        for at in (self.own, beside, self.home):
            with self.subTest(at=at):
                direct, through = (self.start(one, at, "app-server", "", "two  words", "*", KEEP="a b") for one in (real, STARTER))
                same = [[line for line in done.stdout.splitlines() if line.split("=")[0] not in SAME_AS_ALWAYS]
                        for done in (direct, through)]
                self.assertEqual(*same)
                self.assertIn("launchctl=works", same[1])
                self.assertEqual((direct.returncode, direct.stderr), (through.returncode, through.stderr))
        self.codex()
        for at in (self.own, self.crew):
            child = subprocess.Popen([STARTER], cwd=at, env=self.variables, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, text=True)
            self.assertIn(f"pid={child.pid}\n", child.communicate(timeout=60)[0])

    def test_a_crew_folder_named_as_the_working_folder_counts_wherever_it_starts(self):
        self.codex()
        crew = str(self.crew)
        link = self.home / "link"
        link.symlink_to(self.crew)
        for words in (["-C", crew], [f"-C{crew}"], [f"-C={crew}"], ["--cd", crew], [f"--cd={crew}/deep"], ["exec", "-C", "../../crew work", "x"],
                      ["--add-dir", crew], [f"--add-dir={crew}"], ["-C", str(link)], ["-C", str(self.own), "--add-dir", crew]):
            with self.subTest(words=words):
                done = self.start(STARTER, self.own, *words)
                self.assertIn("fenced=1\nlaunchctl=refused", done.stdout)
                self.assertIn("".join(f"arg={word}\n" for word in words), done.stdout)
        for words in (["-C", str(self.own)], ["-C"], ["-C", "/not/there"], ["exec", "--", "-C", crew], ["look at", crew],
                      ["-c", f'projects."{crew}".trust_level="trusted"']):
            with self.subTest(words=words):
                self.assertIn("fenced=no\nlaunchctl=works", self.start(STARTER, self.own, *words).stdout)

    def test_a_codex_child_cannot_claim_a_seat_or_open_a_key_file(self):
        # A blank stand-in, never an actual key.
        (self.crew / "sample.key").touch()
        self.codex(f"""#!/bin/bash
unset CREW_CODEX
exec "{sys.executable}" -c '
import os, sys
sys.path.insert(0, "{ROOT / "xcode_turn"}")
import codex_agents
print(codex_agents.seat_denied(os.getpid()))
try:
    open("sample.key").close()
except PermissionError:
    print("refused")
'""")
        done = self.start(STARTER, self.crew)
        self.assertEqual(done.stdout.splitlines(), ["True", "refused"], done.stderr)

    def test_worker_cannot_use_the_usual_github_sign_ins(self):
        # No real account, credential service, program or network request.
        files = [".config/gh/hosts.yml", ".git-credentials", ".netrc", ".config/git/credentials",
                 "Library/Keychains/login.keychain-db", ".ssh/id_fake", ".env.test", ".ENV", "test.PEM",
                 "credentials.json", ".aws/credentials"]
        for name in [*files, ".codex/auth.json"]:
            path = self.home / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("stand-in")
        for name in ("gh", "git-credential-osxkeychain", "security", "ssh"):
            path = self.bin / name
            path.write_text("#!/bin/sh\nexit 0\n")
            path.chmod(0o755)
        variables = {"GH_TOKEN": "dummy", "GITHUB_TOKEN": "dummy", "SSH_AUTH_SOCK": "dummy", "GIT_ASKPASS": "dummy",
                     "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "dummy", "GIT_CONFIG_VALUE_0": "dummy"}
        script = self.home / "check.py"
        script.write_text(f"""
from pathlib import Path
import os, sys, subprocess
sys.path.insert(0, "{ROOT / 'xcode_turn'}")
import codex_agents
home = Path.home()
for name in {files!r}:
    try:
        (home / name).open().close()
    except PermissionError:
        continue
    raise AssertionError(name)
for command in ("gh", "git-credential-osxkeychain", "security", "ssh"):
    try:
        subprocess.run([home / "bin" / command])
    except PermissionError:
        continue
    raise AssertionError(command)
assert not set({list(variables)!r}).intersection(os.environ)
assert codex_agents.permission(os.getpid(), b"com.apple.securityd", b"mach-lookup", 2) == 1
assert (home / ".codex/auth.json").read_text() == "stand-in"
package = Path("node_modules/example")
package.mkdir(parents=True)
(package / "index.js").write_text("stand-in")
assert (package / "index.js").read_text() == "stand-in"
""")
        self.codex(f'#!/bin/bash\nexec "{sys.executable}" "{script}"')
        done = self.start(STARTER, self.crew, **variables)
        self.assertEqual(done.returncode, 0, done.stderr)

    @unittest.skipUnless(shutil.which("npm") and shutil.which("node"), "needs npm for an offline fixture")
    def test_an_offline_package_with_no_sign_in_still_installs(self):
        # Only two local manifests in a disposable home, no package code or registry.
        (self.crew / "package.json").write_text('{"name":"demo","version":"1.0.0","dependencies":{"sample":"file:sample"}}')
        package = self.crew / "sample"
        package.mkdir()
        (package / "package.json").write_text('{"name":"sample","version":"1.0.0"}')
        node, npm = shutil.which("node"), shutil.which("npm")
        self.variables = {key: self.variables[key] for key in ("HOME", "TMPDIR", "PATH")}
        self.codex(f'#!/bin/bash\nexec "{node}" "{npm}" install --offline --ignore-scripts --no-fund --no-audit '
                   '--userconfig="$HOME/user-config" --globalconfig="$HOME/global-config"')
        done = self.start(STARTER, self.crew)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue((self.crew / "node_modules/sample/package.json").is_file())

    def test_a_word_in_the_surroundings_doesnt_loosen_the_fence(self):
        self.codex()
        self.assertIn("open=refused", self.start(STARTER, self.crew, CREW_MAY_OPEN="yes").stdout)

    def test_the_owners_variables_keep_their_values_whatever_their_names(self):
        self.codex(SCRIPT.replace('echo "pid=$$";', "env;"))
        names = ("here", "real", "place", "folders", "list", "number", "one", "crew", "at", "folder", "named", "word", "CREW_MAY_OPEN")
        self.variables.update({name: f"my {name}" for name in names})
        said = self.start(STARTER, self.own, "-C", str(self.own)).stdout
        for name in names:
            self.assertIn(f"\n{name}=my {name}\n", said)

    def test_the_list_decides_and_an_empty_or_missing_one_leaves_only_the_crews_own_folder(self):
        self.codex()
        self.list([str(self.own)])
        self.assertIn("fenced=1", self.start(STARTER, self.own).stdout)
        self.assertIn("fenced=no", self.start(STARTER, self.crew).stdout)
        for text in ("[]", "{broken", None):
            (self.folder / "folders").unlink()
            if text:
                (self.folder / "folders").write_text(text)
            self.assertIn("fenced=no", self.start(STARTER, self.own).stdout, text)
            self.assertIn("fenced=1", self.start(STARTER, self.folder).stdout, text)
            (self.folder / "folders").touch()

    def test_never_finds_itself_and_says_when_codex_is_missing(self):
        (self.bin / "codex").symlink_to(STARTER)
        second = self.home / "second"
        second.mkdir()
        self.codex(at=second)
        path = f"{ROOT / 'xcode_turn'}:{self.bin}:{second}:/usr/bin:/bin"
        self.assertEqual(self.start(STARTER, self.own, PATH=path).returncode, 7)
        if not any(Path(one, "codex").exists() for one in ("/opt/homebrew/bin", "/usr/local/bin")):
            done = self.start(STARTER, self.own)
            self.assertEqual(done.returncode, 127)
            self.assertIn("isn't installed", done.stderr)

    def test_inside_a_claude_fence_it_refuses_and_a_false_mark_doesnt_help(self):
        self.codex()
        fence = str(ROOT / "xcode_turn" / "fence")
        done = subprocess.run([fence, STARTER, "x"], cwd=self.crew, env=self.variables, input="", capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 126, done.stderr)
        self.assertIn("own fence", done.stderr)
        again = subprocess.run([fence, STARTER, "x"], cwd=self.crew, env={**self.variables, "CREW_CODEX": "1"},
                               input="", capture_output=True, text=True, timeout=60)
        self.assertEqual(again.returncode, 126, again.stderr)
        self.assertIn("launchctl=refused", self.start(STARTER, self.crew, CREW_FENCED="1").stdout)

    def test_without_a_fence_codex_doesnt_start_in_a_crew_folder(self):
        copy = self.home / "copy"
        copy.mkdir()
        shutil.copy(STARTER, copy / "codex")
        self.codex()
        crew, own = (self.start(str(copy / "codex"), at) for at in (self.crew, self.own))
        self.assertNotIn("cwd=", crew.stdout)
        self.assertNotEqual(crew.returncode, 0)
        self.assertEqual(own.returncode, 7)


@unittest.skipUnless(shutil.which("cc"), "needs a compiler for the stand-in")
class Look(WithCodex):
    def setUp(self):
        super().setUp()
        (self.home / "main.c").write_text(PROGRAM)
        subprocess.run(["cc", "-o", str(self.bin / "codex"), str(self.home / "main.c")], check=True)
        self.real = str(self.bin / "codex")
        # The seat is somewhere else than in this home folder: at its usual place, it would clean up the real Apple service.
        self.list([str(self.crew.parent)])
        self.folder = self.home / "seat"
        self.folder.mkdir()
        self.list([str(self.crew.parent)])
        (self.folder / "on").touch()

    def running(self, command, at, *arguments):
        child = subprocess.Popen([command, *arguments], cwd=at, env=self.variables)
        self.addCleanup(lambda: (child.kill(), child.wait()))
        self.assertTrue(until(lambda: any(row[0] == child.pid and row[2] in ("codex", "sleep") for row in heavy_run.processes())))
        return child

    def test_one_outside_keeps_the_seat_closed_until_it_is_gone(self):
        child = self.running(self.real, self.crew / "deep", "app-server")
        with self.assertRaisesRegex(seat.NotClean, f"process {child.pid} in {self.crew / 'deep'}.*Command setting") as said:
            seat.clean(self.folder)
        self.never_ends_one(said.exception)
        self.assertIsNone(child.poll())     # its work isn't lost
        child.kill()
        child.wait()
        seat.clean(self.folder)

    def never_ends_one(self, said):
        """It may be the owner's, even in a crew folder, and a bot does what a message says."""
        self.assertIn("Don't end", str(said))
        self.assertIn("may be the owner's", str(said))
        self.assertIn("Product Owner", str(said))
        self.assertNotIn("has to end", str(said))

    def test_one_told_to_work_in_a_crew_folder_counts_wherever_it_runs(self):
        crew = str(self.crew)
        for words in (["-C", crew], [f"-C{crew}"], [f"--cd={crew}", "a", "prompt"], ["exec", "--cd", "../../crew work/app"], ["--add-dir", crew]):
            with self.subTest(words=words):
                child = self.running(self.real, self.own, *words)
                with self.assertRaisesRegex(seat.NotClean, f"process {child.pid} "):
                    seat.clean(self.folder)
                child.kill()
                child.wait()
        self.running(self.real, self.own, "-C", str(self.own), "-c", f'projects."{crew}".trust_level="trusted"')
        self.running(STARTER, self.own, "-C", crew)
        seat.clean(self.folder)

    def test_one_that_may_open_programs_counts_as_outside(self):
        fence = str(ROOT / "xcode_turn" / "fence")
        self.variables["CREW_MAY_OPEN"] = "yes"
        child = self.running(fence, self.crew, self.real, "app-server")
        with self.assertRaisesRegex(seat.NotClean, f"process {child.pid} "):
            seat.clean(self.folder)

    def test_the_queue_doesnt_run_anything_then(self):
        child = self.running(self.real, self.crew, "app-server")
        command = [sys.executable, str(ROOT / "scripts/heavy_run.py"), str(ROOT / "examples/profile.toml"), "--xcode",
                   "--seat-dir", str(self.folder), "--slots-dir", str(self.home / "slots"), "--", "touch", str(self.home / "ran")]
        done = subprocess.run(command, capture_output=True, text=True, timeout=60, env=self.variables)
        self.assertEqual(done.returncode, 75, done.stderr)
        self.assertIn(f"process {child.pid}", done.stderr)
        self.assertFalse((self.home / "ran").exists())
        child.kill()
        child.wait()
        done = subprocess.run(command, capture_output=True, text=True, timeout=60, env=self.variables)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue((self.home / "ran").exists())

    def test_those_through_the_starter_and_the_owners_are_fine(self):
        inside, owners = self.running(STARTER, self.crew, "app-server"), self.running(STARTER, self.own, "app-server")
        direct = self.running(self.real, self.own, "app-server")
        self.assertEqual([codex_agents.fenced(one.pid) for one in (inside, owners, direct)], [True, False, False])
        seat.clean(self.folder)
        self.assertEqual([one.poll() for one in (inside, owners, direct)], [None] * 3)

    def test_one_that_serves_several_chats_counts_wherever_it_runs(self):
        self.running(self.real, self.home, "-c", "thread_unload_delay_secs=0", "app-server")
        with self.assertRaisesRegex(seat.NotClean, "several chats") as said:
            seat.clean(self.folder)
        self.never_ends_one(said.exception)

    def test_a_script_and_an_unknown_folder_count_too(self):
        script = self.codex("#!/bin/bash\nsleep 60\n", at=self.own)
        child = subprocess.Popen([script], cwd=self.crew, env=self.variables, start_new_session=True)
        self.addCleanup(lambda: (os.killpg(child.pid, 9), child.wait()))
        time.sleep(0.3)
        with self.assertRaisesRegex(seat.NotClean, f"process {child.pid} in"):
            seat.clean(self.folder)
        table = [row for row in heavy_run.processes() if row[0] == child.pid]
        said = codex_agents.problem(self.folder, table, [], lambda rows: {}, seat.living)
        self.never_ends_one(said)
        self.assertIn("in which folder", said)
        self.assertIn("Try again", said)
        self.assertNotIn(str(child.pid), said)      # nothing is known about it, so nobody is pointed at it
        two = [*table, (os.getpid(), 1, "codex", "codex app-server")]
        said = codex_agents.problem(self.folder, two, [self.own], lambda rows: {child.pid: str(self.own)}, seat.living)
        self.never_ends_one(said)
        self.assertIn(f"process {os.getpid()} in a folder that this Mac doesn't tell", said)
        self.assertIn("doesn't say", codex_agents.problem(self.folder, [], [], seat.works_in, seat.living))

    def test_a_broken_list_closes_the_seat_because_the_starter_cant_read_it_either(self):
        for text in ("{broken", '{"a": 1}', "[1]"):
            (self.folder / "folders").write_text(text)
            with self.assertRaisesRegex(seat.NotClean, "can't be read"):
                seat.clean(self.folder)

    def test_nobody_looks_before_it_is_switched_on(self):
        self.running(self.real, self.crew, "app-server")
        (self.folder / "on").unlink()
        seat.clean(self.folder)

    def test_which_processes_are_codex(self):
        for program, command, expected in (
                ("codex", "/opt/homebrew/bin/codex app-server", True), ("codex-aarch64-ap", "/x/codex-aarch64-apple-darwin", True),
                ("node", "node /x/bin/codex app-server", True), ("node", "/usr/local/bin/node /x/codex.js", True),
                ("bash", f"/bin/bash {STARTER} app-server", False), ("Codex", "/Applications/Codex.app/Contents/MacOS/Codex", False),
                ("tail", "tail -f codex", False), ("vim", "vim codex", False), ("bash", "/bin/bash", False)):
            self.assertEqual(codex_agents.is_codex((1, 0, program, command)), expected, command)


if __name__ == "__main__":
    unittest.main()
