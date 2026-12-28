#!/usr/bin/env python3
"""The door in the fence (D-081): runs the crew's own queue outside it.

Inside the fence nothing can start Xcode's tools, and whatever a command starts stays inside. So the queue's
scripts hand themselves over: they call ask(), and this program runs the same script with the same arguments
outside. The agent types the same command as always, and sees the same output and exit code.

macOS starts one of these for each call, with the call as its input and output, and nothing runs in between.
It runs only the scripts in SCRIPTS, from its own folder. Only the listed variables are passed on. What those scripts
then run for the caller is in allowed.py: without the seat, a command goes back inside the fence, and with it only what the
app's facts name runs outside. A run without the seat that starts an app build is stopped by the queue. What a run leaves in
the background can't build either: while something of it is there, this program stays and looks, for an hour at most. When
the caller goes away, so does the run, and when this program is killed, the run notices and ends.
"""

import contextlib
import json
import os
import plistlib
import selectors
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "xcode_turn"), str(ROOT / "scripts")]
import mac_processes  # noqa: E402

FOLDER = Path.home() / ".crewcontrol" / "xcode"
LABEL = "local.crewcontrol.xcode-door"
SCRIPTS = {"heavy_run.py": ROOT / "scripts" / "heavy_run.py",
           "local_checks.py": ROOT / "takeover" / "local_checks.py",
           "turn.py": ROOT / "xcode_turn" / "turn.py",
           "workspace.py": ROOT / "xcode_turn" / "workspace.py"}        # it writes what nobody inside may change
VARIABLES = ("PATH", "HOME", "USER", "LOGNAME", "SHELL", "TMPDIR", "LANG", "TERM", "DEVELOPER_DIR", "JAVA_HOME",
             "ANDROID_HOME")
MARKS = "marks"         # beside the seat: the crew works this way, so only its fenced agents come here (D-084)
FENCED, FROM_DOOR = "CREW_FENCED", "CREW_FROM_DOOR"
CALLERS_PATH = "CREW_CALLERS_PATH"      # for a command that goes back inside the fence
LONGEST = 1 << 20       # bytes in a request
PATIENCE = 40           # seconds a run gets to end and clean up
EVERY = 2               # seconds between two looks at what a run started
STAYS = 60 * 60         # seconds this program looks after a run that left something in the background
LEAVES = ("turn.py", "workspace.py")    # a turn goes on after the call, and has the seat. Orca's workspaces do too


# inside the fence

def fenced():
    return bool(os.environ.get(FENCED))


def ask(script, arguments, names=()):
    """Run the script outside the fence. Shows its output and gives its exit code. names: more variables to pass on."""
    path = Path(os.environ.get("CREW_DOOR") or FOLDER / "door.sock")
    passed = {name: value for name, value in os.environ.items()
              if name in VARIABLES or name.startswith("LC_") or name in names}
    request = {"script": script, "arguments": list(map(str, arguments)), "at": os.getcwd(), "variables": passed}
    door = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        door.connect(str(path))
        door.sendall(json.dumps(request).encode() + b"\n")
    except OSError as error:
        print(f"error: the door for Xcode and the queue doesn't open ({error.strerror}). Tell the Project Manager",
              file=sys.stderr)
        return 75

    stopped = []

    def leave(number, _frame):      # closing the line is what stops the run
        stopped.append(number)
        with contextlib.suppress(OSError):
            door.shutdown(socket.SHUT_WR)
    before = {number: signal.signal(number, leave) for number in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT)}
    try:
        with door, door.makefile("rb") as lines:
            for line in lines:
                said = json.loads(line)
                if "code" in said:
                    return 128 + stopped[0] if stopped else said["code"]
                stream = (sys.stdout if said["to"] == 1 else sys.stderr).buffer
                stream.write(said["text"].encode("latin-1"))
                stream.flush()
    except (OSError, ValueError):
        pass
    finally:
        for number, handler in before.items():
            signal.signal(number, handler)
    print("error: the door closed before the run was over, and the run was stopped", file=sys.stderr)
    return 128 + stopped[0] if stopped else 75


# outside the fence

def follow_the_door():
    """For a run that the door started: end when the door is gone. Called by the scripts themselves."""
    if not os.environ.pop(FROM_DOOR, None):
        return False
    parent = os.getppid()

    def look():
        while os.getppid() == parent:
            time.sleep(1)
        os.kill(os.getpid(), signal.SIGTERM)
    threading.Thread(target=look, daemon=True).start()
    return True


def understood(line):
    """(command, folder, variables), or a ValueError with what's wrong."""
    request = json.loads(line)
    if not isinstance(request, dict) or set(request) != {"script", "arguments", "at", "variables"}:
        raise ValueError("that isn't a request")
    script, arguments, at, given = (request[name] for name in ("script", "arguments", "at", "variables"))
    if script not in SCRIPTS:
        raise ValueError("only the crew's own queue is run here")
    if not isinstance(arguments, list) or not all(isinstance(word, str) and "\0" not in word for word in arguments):
        raise ValueError("the arguments are a list of words")
    if not isinstance(at, str) or not os.path.isabs(at) or not os.path.isdir(at):
        raise ValueError("the folder isn't there")
    if not isinstance(given, dict) or not all(isinstance(value, str) for value in given.values()):
        raise ValueError("the variables are names with text")
    options = arguments[:arguments.index("--")] if "--" in arguments else arguments
    if script in ("heavy_run.py", "local_checks.py") and any(word.startswith("--s") for word in options):
        raise ValueError("another place for the seat or the queue isn't possible here")     # those are for tests
    if script == "turn.py" and arguments[:1] == ["keep"]:
        raise ValueError("a turn starts with `start`")
    # Names that decide which code is loaded are never passed on, whoever asks for them.
    fine = {name: value for name, value in given.items() if not name.startswith(("DYLD_", "PYTHON", "CREW_", "BASH_ENV"))}
    # The home folder is this program's own: another one would mean another seat.
    return [sys.executable, str(SCRIPTS[script]), *arguments], at, {**fine, "HOME": str(Path.home()), FROM_DOOR: "1"}


def strictly(command, variables):
    """The same variables once the crew works this way. What runs outside finds its programs where the owner's terminal
    found them when the rule was switched on, not where the caller says."""
    script = Path(command[1]).name
    known = {*VARIABLES, FROM_DOOR} - {"DEVELOPER_DIR"}
    # Only a check names more itself, in the app's facts.
    fine = {name: value for name, value in variables.items() if name in known or name.startswith("LC_")
            or script == "workspace.py" and name.startswith("ORCA_")
            or script == "local_checks.py" and name != "DEVELOPER_DIR" and not name.startswith(("GIT_", "NODE_OPTIONS"))}
    if script == "heavy_run.py" and "PATH" in variables:
        fine[CALLERS_PATH] = variables["PATH"]
    try:
        return {**fine, "PATH": (FOLDER / "path").read_text().strip()}
    except OSError:
        raise ValueError("the list of places for programs is gone. Whoever switched the rule on does it again") from None


def read_line(line):
    data = b""
    while not data.endswith(b"\n"):
        more = line.recv(65536)
        if not more or len(data) > LONGEST:
            raise ValueError("no whole request came")
        data += more
    return data


def caller(line):
    """The process at the other end, as macOS says, or None."""
    try:
        return struct.unpack("i", line.getsockopt(0, 2, 4))[0] or None      # SOL_LOCAL, LOCAL_PEERPID
    except (OSError, struct.error):
        return None


def in_a_fence(process):
    """macOS itself is asked, because anybody can set the mark CREW_FENCED."""
    import codex_agents
    return bool(process) and codex_agents.fenced(process, may_open=True)


def serve(line):
    """One call: run it, pass its output on, and end it when the caller goes away."""
    def tell(**what):
        line.sendall(json.dumps(what).encode() + b"\n")

    try:
        asking = caller(line)       # now, because it may be gone after its request
        command, at, variables = understood(read_line(line))
        if (FOLDER / MARKS).exists():
            if not in_a_fence(asking):
                raise ValueError("whoever asks isn't inside the crew's fence. A worker's workspace gets it from "
                                 "xcode_turn/workspace.py. Tell the Project Manager")
            variables = strictly(command, variables)
            import codex_agents
            if codex_agents.seat_denied(asking) is not False:
                if Path(command[1]).name != "heavy_run.py":
                    raise ValueError("Codex can only run tests without the Xcode seat. Tell the Builder")
                # The caller can't supply CREW_ variables. The queue checks the parsed options
                # and puts this same restriction around the test and all its children.
                variables["CREW_CODEX"] = "1"
    except ValueError as error:
        tell(to=2, text=f"error: the door refused this: {error}\n")
        tell(code=2)
        return
    child = subprocess.Popen(command, cwd=at, env=variables, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, start_new_session=True)
    family = None if Path(command[1]).name in LEAVES else mac_processes.Family(child.pid, os.getpid())
    looked = time.monotonic()
    watched, there, ended = selectors.DefaultSelector(), True, None
    watched.register(line, selectors.EVENT_READ, 0)
    watched.register(child.stdout, selectors.EVENT_READ, 1)
    watched.register(child.stderr, selectors.EVENT_READ, 2)
    open_pipes = 2
    while open_pipes:
        ready = watched.select(0.2)
        if family and time.monotonic() - looked >= EVERY:       # who started whom is only seen while both are there
            family.look()
            looked = time.monotonic()
        for key, _ in ready:
            if key.data == 0:       # the caller sends nothing more, so this is the end of the line
                with contextlib.suppress(OSError):
                    if line.recv(4096):
                        continue
                watched.unregister(line)
                there = False
                child.terminate()
                ended = time.monotonic()
                continue
            data = os.read(key.fileobj.fileno(), 65536)
            if not data:
                watched.unregister(key.fileobj)
                open_pipes -= 1
                continue
            with contextlib.suppress(OSError):
                tell(to=key.data, text=data.decode("latin-1"))
        if child.poll() is not None and not ready:
            break       # something it left running still holds its output
        if not there and child.poll() is None and time.monotonic() - ended > PATIENCE:
            with contextlib.suppress(OSError):
                os.killpg(child.pid, signal.SIGKILL)
    code = child.wait()
    with contextlib.suppress(OSError):
        tell(code=code if code >= 0 else 128 - code)
    return family       # for look_after()


def look_after(family):
    """Stop what a run left in the background when it uses Xcode without the seat, also while nobody has the seat.
    Without this, it could wait until the run is over. It ends with the last of them, or after STAYS."""
    end = time.monotonic() + STAYS
    while family.look() and time.monotonic() < end:
        import heavy_run
        import seat
        for row in heavy_run.left_behind(family, FOLDER):
            seat.record(FOLDER, "door", "a run left a build in the background", who=f"{row[2]} (process {row[0]})",
                        stopped=heavy_run.stop_all([row]))
        time.sleep(EVERY)


def entry(folder=FOLDER, python=None):
    """What tells macOS to start this program for each call. It's installed only by the test, and later by the crew."""
    return plistlib.dumps({
        "Label": LABEL, "ProgramArguments": [python or sys.executable, str(Path(__file__).resolve())],
        "Sockets": {"Listeners": {"SockPathName": str(Path(folder) / "door.sock"), "SockPathMode": 0o600}},
        "inetdCompatibility": {"Wait": False}, "ProcessType": "Interactive", "AbandonProcessGroup": True})


def main():
    line = socket.socket(fileno=os.dup(0))
    line.setblocking(True)
    nothing = os.open(os.devnull, os.O_RDWR)
    for number in (0, 1, 2):        # all three were the call, and an error message there would garble it
        os.dup2(nothing, number)
    with line:
        family = serve(line)
    if family:
        look_after(family)


if __name__ == "__main__":
    main()
