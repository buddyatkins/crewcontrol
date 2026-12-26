"""The fence, with commands that only print a version or help, and the door on a socket in the test's own folder."""

import json
import os
import plistlib
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "xcode_turn"), str(ROOT)]

import door  # noqa: E402
import seat  # noqa: E402
from tests.test_xcode_seat import until  # noqa: E402

FENCE = str(ROOT / "xcode_turn" / "fence")
PROFILE = str(ROOT / "examples/profile.toml")
TOOLS = Path("/Applications/Xcode.app/Contents/Developer/usr/bin")

# Opens an app as Finder does, then asks whether this fence closes both ways out: opening, and telling another app.
ASK_MACOS = """
import ctypes, os, sys
frameworks = "/System/Library/Frameworks/"
cf = ctypes.CDLL(frameworks + "CoreFoundation.framework/CoreFoundation")
services = ctypes.CDLL(frameworks + "CoreServices.framework/CoreServices")
make, path = cf.CFURLCreateFromFileSystemRepresentation, os.fsencode(sys.argv[1])
make.restype, make.argtypes = ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_bool]
services.LSOpenCFURLRef.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
print(services.LSOpenCFURLRef(make(None, path, len(path), True), None))
check = ctypes.CDLL("/usr/lib/libsandbox.1.dylib").sandbox_check
print(check(os.getpid(), b"lsopen", 0), check(os.getpid(), b"appleevent-send", 0))
"""


class Folder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.folder = self.home / ".crewcontrol" / "xcode"
        self.folder.mkdir(parents=True)
        self.variables = {**os.environ, "HOME": str(self.home), "TMPDIR": str(self.home)}
        # The fence looks up where Xcode's tools are, once a day. Most tests go without, because it takes seconds.
        self.known = self.home / f"crew-xcrun-{os.getuid()}{str(self.home).replace('/', '-')}"
        self.known.touch()

    def inside(self, command, **variables):
        return subprocess.run([FENCE, command], capture_output=True, text=True, timeout=60, cwd=self.home,
                              env={**self.variables, **variables})


@unittest.skipUnless(Path("/usr/bin/sandbox-exec").exists(), "needs macOS")
class Fence(Folder):
    @unittest.skipUnless(TOOLS.exists(), "needs Xcode")
    def test_xcodes_tools_cant_be_started_in_any_way(self):
        self.known.unlink()
        script, python, makefile = self.home / "s.sh", self.home / "p.py", self.home / "Makefile"
        script.write_text("#!/bin/bash\nxcodebuild -version\n")
        script.chmod(0o700)
        python.write_text("import subprocess\nprint(subprocess.run(['xcodebuild', '-version']))\n")
        makefile.write_text("all:\n\txcodebuild -version\n")
        for command in ("xcodebuild -version", "/usr/bin/xcodebuild -version", f"{TOOLS}/xcodebuild -version",
                        "xcrun xcodebuild -version", "xcrun simctl help", f"{TOOLS}/simctl help",
                        "/Library/Developer/PrivateFrameworks/CoreSimulator.framework/Versions/A/Resources/bin/simctl help",
                        "xcrun mcpbridge --help", "xcrun mcp-server --help", f"{TOOLS}/mcpbridge --help",
                        "./s.sh", f"{sys.executable} p.py", "make", "(xcodebuild -version) & wait", "nohup xcodebuild -version",
                        f"DEVELOPER_DIR={TOOLS.parents[1]} xcodebuild -version", "env -i /usr/bin/xcodebuild -version",
                        f"ln -s {TOOLS}/xcodebuild x && ./x -version", "env -u CREW_FENCED /bin/zsh -c 'xcodebuild -version'"):
            with self.subTest(command=command):
                done = self.inside(command)
                self.assertRegex(done.stdout + done.stderr, "(?i)operation not permitted|PermissionError|can't exec|couldn't spawn")
                self.assertNotIn("Build version", done.stdout)
                self.assertNotIn("USAGE", done.stdout)

    def test_nor_can_what_starts_something_outside(self):
        for command in ("open -h", "launchctl version", "osascript -e 1"):
            done = self.inside(command)
            self.assertIn("not permitted", done.stderr, command)
        allowed = self.inside("osascript -e 1+1; launchctl version", CREW_MAY_OPEN="yes")
        self.assertEqual(allowed.stdout.strip(), "2")
        self.assertIn("not permitted", allowed.stderr)

        for command in ("shortcuts help", "automator"):         # not for the Product Owner's bot either
            for variables in ({}, {"CREW_MAY_OPEN": "yes"}):
                self.assertIn("not permitted", self.inside(command, **variables).stderr, command)

    def test_nor_can_a_program_that_asks_macos_itself(self):
        """What `open` does, called from Python. The app is the test's own, has no window and would only write a file."""
        inner = self.home / "Try.app/Contents"
        (inner / "MacOS").mkdir(parents=True)
        (inner / "Info.plist").write_bytes(plistlib.dumps({
            "CFBundleIdentifier": "local.crewtest.try", "CFBundleExecutable": "try", "CFBundlePackageType": "APPL",
            "LSBackgroundOnly": True}))
        (inner / "MacOS/try").write_text(f"#!/bin/bash\ntouch '{self.home}/got-out'\n")
        (inner / "MacOS/try").chmod(0o700)
        (self.home / "ask.py").write_text(ASK_MACOS)
        done = self.inside(f"{sys.executable} ask.py '{self.home}/Try.app'")
        self.assertEqual(done.stdout.split(), ["-54", "1", "1"], done.stderr)       # -54: macOS doesn't allow it
        self.assertFalse(until((self.home / "got-out").exists, seconds=1))

    def test_ordinary_work_goes_on(self):
        done = self.inside("git --version && ps -o pid= -p $$ && echo \"a  'b'\" | cat && touch here && exit 7")
        self.assertEqual(done.returncode, 7, done.stderr)
        self.assertIn("a  'b'\n", done.stdout)
        self.assertTrue((self.home / "here").exists())
        done = subprocess.run([FENCE, "/bin/echo", "a", "b  c"], capture_output=True, text=True)
        self.assertEqual(done.stdout, "a b  c\n")

    def test_a_search_of_the_whole_disk_or_home_folder_isnt_started(self):
        def claude(command, quoted=None):
            """The line that Claude Code really hands over. It writes a quote inside in one of two ways."""
            quoted = quoted or "'" + command.replace("'", "'\"'\"'") + "'"
            return ("source /dev/null 2>/dev/null || true && { \\builtin shopt -u extglob failglob 2>/dev/null || true; } && "
                    f"eval {quoted} < /dev/null && pwd -P >| '{self.home}/cwd'")

        # The test's home folder is empty, and -quit ends a search of the disk at once if one gets through.
        for command in ("find / -quit", "/usr/bin/find / -name try.md -quit 2>/dev/null | head", "find ~ -quit", "find ~/ -quit",
                        "find $HOME -quit", 'find "$HOME" -quit', "find ${HOME}/ -quit", f"find {self.home} -quit",
                        "find -x / -quit", "find /Users -quit", "cd . && find / -quit", "echo a; find / -quit",
                        "echo a\nfind / -quit", "x=$(find / -quit)", "timeout 60 find / -quit", "nice find / -quit",
                        "find '/' -quit", "find /", "find ~"):
            double = '"' + re.sub(r'([\\"$`])', r"\\\1", command) + '"'
            for line in (command, claude(command), claude(command, double)):
                with self.subTest(line=line):
                    done = self.inside(line)
                    self.assertEqual((done.returncode, done.stdout), (2, ""))
                    self.assertIn("Name the folder", done.stderr)
        (self.home / "work").mkdir()
        for command in ("find . -name a", "find work -name a", "find ~/work -name a", f"find {self.home}/work -name a",
                        "find $HOME/work", "find / -maxdepth 0", "find ./work | grep /", "echo find / it", "grep 'find / ' /dev/null; true",
                        "find '/dev/null'", 'find "$HOME/work"', 'find "$HOME"/work', 'find ~/"work"'):
            for line in (command, claude(command)):
                with self.subTest(line=line):
                    done = self.inside(line)
                    self.assertEqual((done.returncode, done.stderr), (0, ""))

    @unittest.skipUnless(TOOLS.exists(), "needs Xcode")
    def test_make_and_swift_work_inside_on_a_mac_that_never_looked_them_up(self):
        """The test's home folder is new, so xcrun remembers nothing for it."""
        self.known.unlink()
        (self.home / "Makefile").write_text("all:\n\techo made\n")
        done = self.inside("make && swift --version && xcrun --sdk macosx --show-sdk-path && xcrun --find llvm-cov")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("made", done.stdout)

    def test_the_seats_folder_cant_be_changed_from_inside(self):
        lock = self.folder / "seat.lock"
        lock.write_text("held")
        for command in (f"rm -f '{lock}'", f"echo x > '{lock}'", f"mv '{self.folder}' '{self.home}/away'",
                        f"touch '{self.folder}/on'"):
            self.assertNotEqual(self.inside(command).returncode, 0, command)
        self.assertEqual([path.name for path in self.folder.iterdir()], ["seat.lock"])
        self.assertEqual(lock.read_text(), "held")


# Becomes the program it's given, and macOS holds that one responsible for all it starts, as it does with a real door.
ON_ITS_OWN = """
#include <spawn.h>
extern char **environ;
int responsibility_spawnattrs_setdisclaim(posix_spawnattr_t *, int);
int main(int n, char **a) {
  posix_spawnattr_t how; posix_spawnattr_init(&how); posix_spawnattr_setflags(&how, POSIX_SPAWN_SETEXEC);
  return responsibility_spawnattrs_setdisclaim(&how, 1) || posix_spawn(0, a[1], 0, &how, a + 1, environ);
}
"""


class WithDoor(Folder):
    """macOS isn't asked to start the door. The test does it in the same way: one program for each call."""
    first = ()      # what starts the door

    def setUp(self):
        super().setUp()
        self.address, self.doors = self.folder / "door.sock", []
        self.listening = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.listening.bind(str(self.address))
        self.listening.listen(8)
        self.answering = threading.Thread(target=self.answer, daemon=True)
        self.answering.start()
        self.addCleanup(self.close)

    def answer(self):
        while True:
            try:
                call, _ = self.listening.accept()
            except OSError:
                return
            # The few variables that macOS gives a program it starts.
            self.doors.append(subprocess.Popen([*self.first, sys.executable, str(ROOT / "xcode_turn/door.py")], stdin=call, stdout=call,
                                               stderr=call, env={"HOME": str(self.home), "PATH": "/usr/bin:/bin"}))
            call.close()

    def close(self):
        self.listening.shutdown(socket.SHUT_RDWR) if sys.platform != "darwin" else None
        self.listening.close()
        for one in self.doors:
            if one.poll() is None:
                one.kill()
            one.wait()

    def call(self, **request):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as line:
            line.connect(str(self.address))
            line.sendall(json.dumps(request).encode() + b"\n")
            return [json.loads(said) for said in line.makefile()]

    def queue(self, *options, command, prefix=(FENCE,)):
        """heavy_run.py as an agent types it, inside the fence."""
        return subprocess.Popen([*prefix, sys.executable, str(ROOT / "scripts/heavy_run.py"), PROFILE, *options, "--",
                                 *command], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=self.home,
                                env={**self.variables, "A_SECRET": "x", "LC_ALL": "C"})


@unittest.skipUnless(Path("/usr/bin/sandbox-exec").exists(), "needs macOS")
class Door(WithDoor):
    def test_the_same_command_runs_outside_with_its_output_and_exit_code(self):
        run = self.queue(command=("/bin/bash", "-c", "echo out; echo err >&2; pwd; env; launchctl version; exit 7"))
        out, err = run.communicate(timeout=30)
        self.assertEqual(run.returncode, 7, err)
        self.assertTrue(out.startswith(f"out\n{self.home}\n"), out)
        self.assertIn("err\n", err)
        self.assertRegex(err, "heavy_run: (done|this computer was overloaded)")       # it failed on purpose, on a Mac that may be busy
        self.assertIn("Version", out)       # launchctl, which the fence refuses
        self.assertIn("LC_ALL=C", out)
        self.assertNotIn("A_SECRET", out)
        self.assertNotIn("CREW_", out)

    def test_without_a_door_it_says_so(self):
        self.address.unlink()
        run = self.queue(command=("true",))
        self.assertIn("doesn't open", run.communicate(timeout=30)[1])
        self.assertEqual(run.returncode, 75)

    def test_without_the_mark_it_fails_inside(self):
        run = self.queue("--xcode", command=("true",), prefix=(FENCE, "/usr/bin/env", "-u", "CREW_FENCED"))
        run.communicate(timeout=30)
        self.assertNotEqual(run.returncode, 0)
        self.assertFalse((self.folder / "seat.lock").exists())

    def test_the_run_ends_with_its_caller_and_with_the_door(self):
        for stop in (lambda run: run.terminate(), lambda run: run.kill(), lambda run: self.doors[-1].kill()):
            mark = self.home / "running"
            mark.unlink(missing_ok=True)
            run = self.queue("--xcode", command=("/bin/bash", "-c", f"echo $$ > '{mark}'; exec sleep 60"))
            self.assertTrue(until(lambda: mark.exists() and mark.read_text().strip()))
            process = int(mark.read_text())
            self.assertIsNone(seat.take(self.folder, "me"))
            stop(run)
            run.communicate(timeout=30)
            self.assertNotEqual(run.returncode, 0)
            self.assertTrue(until(lambda: not seat.living(process)))
            self.assertTrue(until(lambda: (mine := seat.take(self.folder, "me")) and mine.close() is None))

    @unittest.skipUnless(shutil.which("cc"), "needs a compiler for the stand-in")
    def test_a_build_through_the_door_without_the_seat_is_stopped(self):
        (self.home / "main.c").write_text("#include <unistd.h>\nint main(void) { sleep(60); return 0; }\n")
        subprocess.run(["cc", "-o", str(self.home / "xcodebuild"), str(self.home / "main.c")], check=True)
        started = time.monotonic()
        run = self.queue(command=("/bin/bash", "-c", "./xcodebuild build"))
        _, err = run.communicate(timeout=30)
        self.assertEqual(run.returncode, 75)
        self.assertIn("--xcode", err)
        self.assertLess(time.monotonic() - started, 6)

    @unittest.skipUnless(shutil.which("cc"), "needs a compiler for the stand-in")
    def test_a_build_that_begins_in_the_background_after_the_run_is_stopped(self):
        (self.home / "main.c").write_text("#include <unistd.h>\nint main(void) { sleep(60); return 0; }\n")
        subprocess.run(["cc", "-o", str(self.home / "xcodebuild"), str(self.home / "main.c")], check=True)
        script = self.home / "later.sh"
        script.write_text("(sleep 4; ./xcodebuild build & echo $! > number; wait) > /dev/null 2>&1 &\nsleep 2.5\n")
        run = self.queue(command=("/bin/bash", "later.sh"))
        _, err = run.communicate(timeout=30)
        self.assertEqual(run.returncode, 0, err)
        self.assertFalse((self.home / "number").exists())       # the run is over, and nobody has the seat
        self.assertTrue(until(lambda: (self.home / "number").exists() and (self.home / "number").read_text().strip()))
        number = int((self.home / "number").read_text())
        self.assertTrue(until(lambda: not seat.living(number), seconds=5))
        self.assertTrue(until(lambda: self.doors[-1].poll() is not None, seconds=5), "the door ends with the last of them")
        self.assertIn("left a build in the background", (self.folder / "turns.jsonl").read_text())

    @unittest.skipUnless(shutil.which("cc"), "needs a compiler for the stand-in")
    def test_one_that_cuts_every_tie_but_macos_own_is_stopped_too(self):
        """A session of its own, and whatever started it is gone before anybody looks."""
        for name, code in (("own", ON_ITS_OWN), ("xcodebuild", "#include <unistd.h>\nint main(void) { sleep(60); return 0; }\n")):
            (self.home / f"{name}.c").write_text(code)
            subprocess.run(["cc", "-o", str(self.home / name), str(self.home / f"{name}.c")], check=True)
        self.first = (str(self.home / "own"),)
        (self.home / "away.py").write_text(
            "import os\nfor _ in range(2):\n    if os.fork():\n        os._exit(0)\n    os.setsid()\nopen('number', 'w').write(str(os.getpid()))\n"
            "null = os.open('/dev/null', os.O_RDWR)\nfor one in range(3):\n    os.dup2(null, one)\nos.execv('./xcodebuild', ['xcodebuild', 'build'])\n")
        run = self.queue(command=(sys.executable, "away.py"))
        run.communicate(timeout=30)
        self.assertTrue(until(lambda: (self.home / "number").exists() and (self.home / "number").read_text()))
        number = int((self.home / "number").read_text())
        self.addCleanup(lambda: seat.living(number) and os.kill(number, signal.SIGKILL))
        self.assertTrue(until(lambda: not seat.living(number), seconds=6))

    def test_refuses_everything_but_the_queue(self):
        good = {"script": "heavy_run.py", "arguments": ["--help"], "at": str(self.home), "variables": {}}
        self.assertEqual(self.call(**good)[-1], {"code": 0})
        for wrong in ({"script": "/bin/bash"}, {"script": "../crewcontrol.py"}, {"arguments": "x"}, {"at": "."},
                      {"at": "/not/there"}, {"variables": {"A": 1}}, {"extra": 1}, {"script": "turn.py", "arguments": ["keep"]},
                      {"arguments": [PROFILE, "--seat-dir", "/tmp/x", "--", "true"]},
                      {"arguments": [PROFILE, "--sea=/tmp/x", "--", "true"]}):
            with self.subTest(wrong=wrong):
                said = self.call(**{**good, **wrong})
                self.assertEqual(said[-1], {"code": 2})
                self.assertIn("refused", said[0]["text"])

    def test_keeps_its_own_home_folder_and_loads_no_other_code(self):
        _, _, variables = door.understood(json.dumps({"script": "heavy_run.py", "arguments": [], "at": "/", "variables": {
            "HOME": "/elsewhere", "PATH": "/x", "PYTHONPATH": "/x", "DYLD_INSERT_LIBRARIES": "/x", "CREW_FENCED": "1"}}))
        self.assertEqual(variables, {"HOME": str(Path.home()), "PATH": "/x", "CREW_FROM_DOOR": "1"})


class LocalChecks(WithDoor):
    def test_the_whole_check_is_handed_over(self):
        done = subprocess.run([sys.executable, str(ROOT / "takeover/local_checks.py"), str(self.home), "--pr", "1"],
                              capture_output=True, text=True, timeout=30,
                              env={**os.environ, "HOME": str(self.home), "CREW_FENCED": "1"})
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("Refused", done.stdout)
        self.assertEqual(len(self.doors), 1)


class Entry(unittest.TestCase):
    def test_what_macos_would_be_told(self):
        found = plistlib.loads(door.entry("/a/folder", "/a/python"))
        self.assertEqual(found["Sockets"]["Listeners"], {"SockPathName": "/a/folder/door.sock", "SockPathMode": 0o600})
        self.assertEqual(found["inetdCompatibility"], {"Wait": False})
        self.assertNotIn("KeepAlive", found)
        self.assertNotIn("RunAtLoad", found)
        if shutil.which("plutil"):
            self.assertEqual(subprocess.run(["plutil", "-lint", "-"], input=door.entry(), capture_output=True).returncode, 0)


if __name__ == "__main__":
    unittest.main()
