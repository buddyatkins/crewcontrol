"""The seat: one lock for Xcode on this Mac, for every app and crew (D-081).

Whoever has it may use Apple's agent service, build the app, and run a simulator or the Mac app. heavy_run.py
takes it with --xcode, and the helper takes it for a turn with pictures. Those who wait are served in this
order: a check that a merge waits for, a fix, new screen work.

macOS holds the lock and frees it when its holder ends, however it ends. Work that Apple's programs do can
outlive the holder, though. So every turn starts and ends with clean(), and while it lasts, a Watch looks
for app builds in the crew's folders that don't belong to it.
"""

import contextlib
import fcntl
import json
import os
import re
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import heavy_run  # noqa: E402

FOLDER = Path.home() / ".crewcontrol" / "xcode"
KINDS = ("check", "fix", "screen")      # the order in the line
EVERY = 2               # seconds between two looks of the watch
XCRUN = ["/usr/bin/xcrun"]
SERVICE = "Xcode Service"
XCODE = "/Applications/Xcode.app/"
TOOLS = {"xcodebuild", "simctl", "mcpbridge", "mcp-server"}
ONLY_TELLS = re.compile(r"\s-(version|help|list|showsdks|usage|license|find|find-library)\b")     # xcodebuild, without building
STATUS = re.compile(r"\s(status|show-logs|list|help|--help|-h)(\s|$)")          # the other tools
DEVICE = re.compile(r"/CoreSimulator/Devices/([0-9A-F-]{36})/")


STAYS_ON = "a simulator that may be the owner's stays on, because Simulator or Xcode is open"


class NotClean(Exception):
    """Something of an earlier turn is still running, so nobody can start."""


# the lock and the line

def path_of(folder):
    return Path(folder) / "seat.lock"


def switched_on(folder=FOLDER):
    """Whether runs without the seat are refused an app build. Off until the crew works this way (D-081)."""
    return (Path(folder) / "on").exists()


def record(folder, by, what, **more):
    """One line in the seat's own record, for the numbers of a trial. It never stops a run."""
    line = {"at": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), "by": by, "what": what, **more}
    with contextlib.suppress(OSError), open(Path(folder) / "turns.jsonl", "a") as file:
        file.write(json.dumps(line) + "\n")


def is_the_seat(file, folder):
    """A file that was deleted and made again would be a second seat."""
    try:
        there, held = os.lstat(path_of(folder)), os.fstat(file.fileno())
    except OSError:
        return False
    return (there.st_dev, there.st_ino) == (held.st_dev, held.st_ino)


def take(folder, what):
    """The seat, as an open and locked file, or None when somebody has it. Closing the file frees it."""
    file = heavy_run.take(path_of(folder))
    if file and not is_the_seat(file, folder):
        file.close()
        return None
    if file:
        file.truncate(0)
        file.write(json.dumps({"pid": os.getpid(), "what": what}) + "\n")
        file.flush()
    return file


@contextlib.contextmanager
def _line(folder):
    """The line's own lock, held for a moment only, so nobody sees a half-made place in it."""
    line = Path(folder) / "line"
    line.mkdir(parents=True, exist_ok=True)
    with open(line / "lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield line


def _places(line):
    """Who waits, in order. Everyone keeps their place locked, so one that isn't locked belongs to nobody any more."""
    living = []
    for place in sorted(line.glob("*-*.wait")):
        mine = heavy_run.take(place)
        if mine:
            place.unlink()
            mine.close()
        else:
            living.append(place.name)
    return living


def waiting(folder):
    """How many wait for the seat now."""
    with _line(folder) as line:
        return len(_places(line))


def wait_for(folder, kind, taking, stopped, tell=None, pause=0.5):
    """What taking() gives, once this is the first in the line and taking() gives something. None when stopped."""
    with _line(folder) as line:
        name = f"{KINDS.index(kind)}-{time.time_ns()}-{os.getpid()}.wait"
        place = heavy_run.take(line / name)
    try:
        while not stopped:
            with _line(folder) as line:
                first = _places(line)[0] == name
            found = taking() if first else None
            if found:
                return found
            if tell:
                tell("Waiting: somebody else has the seat for Xcode")
                tell = None
            time.sleep(pause)
        return None
    finally:
        with _line(folder) as line:
            (line / name).unlink(missing_ok=True)
            place.close()


# looking at what runs

def works_in(rows):
    """{process: the folder it works in}, for those that say."""
    if not rows:
        return {}
    try:
        done = subprocess.run(["/usr/sbin/lsof", "-a", "-d", "cwd", "-Fpn", "-p", ",".join(str(row[0]) for row in rows)],
                              capture_output=True, text=True, errors="replace", timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return {}
    found, process = {}, None
    for line in done.stdout.splitlines():
        if line.startswith("p"):
            process = int(line[1:])
        elif line.startswith("n"):
            found[process] = line[1:]
    return found


def uses_xcode(row):
    """Whether this process is one of Xcode's tools doing more than answering a question."""
    _, _, program, command = row
    if program not in TOOLS:
        return False
    return not (ONLY_TELLS if program == "xcodebuild" else STATUS).search(command)


def in_folders(rows, folders):
    """The rows that work in one of the folders, or name one in their command."""
    at = works_in(rows)
    folders = [str(folder).rstrip("/") for folder in folders]
    return [row for row in rows if any(f"{at.get(row[0], '')}/".startswith(f"{folder}/") or f"{folder}/" in row[3]
                                       for folder in folders)]


def devices(table):
    """The simulators that are on now."""
    return {found[1] for _, _, program, command in table
            if program == "launchd_sim" and (found := DEVICE.search(command))}


def by_owner(table):
    """Whether a simulator may be the owner's: with one of these apps open, nobody can tell who started it."""
    return any(program in ("Simulator", "Xcode") for _, _, program, _ in table)


def crew_folders(folder=FOLDER):
    """Where the crew's agents work: its own folder, and what the file `folders` beside the seat lists. Not all of
    Orca's workspaces, because the owner works there too. A seat somewhere else is a test's, and sees only itself."""
    folders = [Path(folder) if Path(folder) != FOLDER else Path.home() / ".crewcontrol"]
    try:
        return folders + [Path(one).expanduser() for one in json.loads((Path(folder) / "folders").read_text())]
    except (OSError, ValueError, TypeError):
        return folders


# stopping and cleaning

def living(process):
    """Whether it still runs. One that ended, but that its parent hasn't noticed yet, doesn't."""
    try:
        os.kill(process, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    done = subprocess.run(["/bin/ps", "-o", "stat=", "-p", str(process)], capture_output=True, text=True)
    return not done.stdout.strip().startswith("Z") and done.returncode == 0


def stop(processes, patience=1):
    """Ask them to end, then make them. Gives the ones that are still there."""
    for number, seconds in ((signal.SIGTERM, patience), (signal.SIGKILL, patience)):
        for process in processes:
            with contextlib.suppress(OSError):
                os.kill(process, number)
        end = time.monotonic() + seconds
        while (processes := [process for process in processes if living(process)]) and time.monotonic() < end:
            time.sleep(0.05)
    return processes


def keep_noted(folder):
    """After a clean-up: only the noted simulators that were left on stay in the list, so that a later one can end them.
    One that is off leaves it, because if it comes on again it's somebody else's."""
    on = devices(heavy_run.processes()) & set(noted(folder).get("devices", []))
    note(folder, **({"devices": sorted(on)} if on else {}))


def note(folder, **what):
    """Write down what this turn started, for the next one in case this one is killed."""
    path = Path(folder) / "turn.json"
    path.with_suffix(".new").write_text(json.dumps(what))
    path.with_suffix(".new").replace(path)


def noted(folder):
    try:
        found = json.loads((Path(folder) / "turn.json").read_text())
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def left_over(folder, folders, say=None):
    """(processes, whether Apple's service runs, simulators): what an ended turn left running. For whoever has the seat."""
    table = heavy_run.processes()
    if not table:
        raise NotClean("this Mac doesn't say what is running, so nobody can be sure to be alone")
    mine = {row[0] for row in heavy_run.started_by(os.getpid(), table)}
    others = [row for row in table if row[0] not in mine]
    tools = in_folders([row for row in others if uses_xcode(row)], folders)
    # Any of Xcode's programs at work in the fixed copy. Elsewhere, `swift test` needs no seat.
    copy = in_folders([row for row in others if row[3].startswith(XCODE)], [Path(folder) / "copy"])
    service = Path(folder) == FOLDER and any(row[2] == SERVICE and living(row[0]) for row in others)
    booted = devices(table) & set(noted(folder).get("devices", []))
    if booted and by_owner(table):      # the owner may have opened the same one since
        if say:
            say(f"{STAYS_ON}: {', '.join(sorted(booted))}")
        booted = set()
    return sorted({row[0] for row in tools + copy}), service, sorted(booted)


def xcrun(*command, seconds=60):
    with contextlib.suppress(OSError, subprocess.TimeoutExpired):
        subprocess.run([*XCRUN, *command], capture_output=True, timeout=seconds)


def clean(folder, folders=None, say=None):
    """Stop what an earlier turn left, and be sure it's gone. Call it with the seat, before and after using it."""
    folders = crew_folders(folder) if folders is None else folders
    for again in range(3):
        processes, service, booted = left_over(folder, folders, None if again else say)
        if not (processes or service or booted):
            keep_noted(folder)
            no_codex_outside(folder, folders)
            return
        if say:
            say("cleaning up what an earlier turn left: " + ", ".join(
                [f"process {process}" for process in processes] + ["Apple's service"] * service
                + [f"simulator {device}" for device in booted]))
        if service:
            xcrun("mcp-server", "stop")
        for device in booted:
            xcrun("simctl", "shutdown", device)
        stop(processes)
    processes, service, booted = left_over(folder, folders)
    if processes or service or booted:
        raise NotClean("something of an earlier turn doesn't end: " + ", ".join(
            [f"process {process}" for process in processes] + ["Apple's service"] * service
            + [f"simulator {device}" for device in booted]))
    keep_noted(folder)
    no_codex_outside(folder, folders)


def no_codex_outside(folder, folders):
    """A Codex agent of the crew without the fence could start Xcode's tools at any moment (D-083). It isn't stopped,
    because its work would be lost. Looked at only once the crew works this way."""
    if not switched_on(folder):
        return
    import codex_agents
    why = codex_agents.problem(folder, heavy_run.processes(), folders, works_in, living)
    if why:
        raise NotClean(why)


class Watch:
    """Looks for a second user of Xcode while somebody has the seat. Call look() every EVERY seconds."""

    def __init__(self, folder, roots, folders=None, knows=False, say=heavy_run.say):
        """roots: the processes whose children belong to the seat. knows: this turn says when Apple's service may
        start a simulator for it, by setting `open` until then. Any other new one is a stranger. A check can't know,
        so there they are only written down. say: where to tell about a simulator that is left on."""
        self.say = say
        self.folder, self.roots, self.knows, self.open = Path(folder), roots, knows, 0
        self.folders = crew_folders(folder) if folders is None else folders
        self.before = devices(heavy_run.processes())
        self.seen, self.told = set(), set()

    def look(self):
        """[(what it was, whether it was stopped)] for everything new that doesn't belong here."""
        table = heavy_run.processes()
        if not table:
            return []
        ours = {row[0] for root in self.roots for row in heavy_run.started_by(root, table)}
        others = [row for row in table if row[0] not in ours and uses_xcode(row)]
        crew = in_folders(others, self.folders)
        found = []
        for row in crew:
            left = stop([number for number, *_ in heavy_run.started_by(row[0], table)])
            found.append((f"{row[2]} (process {row[0]}) in a crew folder", not left))
        for row in others:
            if row not in crew and row[0] not in self.told:
                self.told.add(row[0])
                found.append((f"{row[2]} (process {row[0]}) outside the crew's folders", False))
        return found + self.simulators(table)

    def simulators(self, table):
        """New ones are written down for the clean-up. A stranger is shut down. But with the Simulator app or Xcode
        open it may be the owner's, whoever has the seat: then it stays on, and isn't written down either."""
        new = devices(table) - self.before - self.seen
        unclear = by_owner(table)
        ours = not self.knows or time.monotonic() < self.open
        self.seen |= new
        if new and not unclear:
            note(self.folder, devices=sorted(set(noted(self.folder).get("devices", [])) | new))
        if ours:
            if new and unclear:
                self.say(f"{STAYS_ON}: {', '.join(sorted(new))}")
            return []
        for device in new:
            if not unclear:
                xcrun("simctl", "shutdown", device, seconds=20)
        return [(f"simulator {device}", not unclear) for device in sorted(new)]
