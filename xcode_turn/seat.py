"""The seat: one lock for Xcode on this Mac, for every app and crew (D-081).

Whoever has it may use Apple's agent service, build the app, and run a simulator or the Mac app. heavy_run.py
takes it with --xcode, and the helper takes it for a turn with pictures. Those who wait are served in this
order: a check that a merge waits for, a fix, new screen work.

macOS holds the lock and frees it when its holder ends, however it ends. Work that Apple's programs do can
outlive the holder, though. So every turn starts and ends with clean(), and while it lasts, a Watch looks
for app builds in the crew's folders that don't belong to it.
"""

import contextlib
import ctypes
import fcntl
import json
import os
import plistlib
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import heavy_run  # noqa: E402
import mac_processes  # noqa: E402

FOLDER = Path.home() / ".crewcontrol" / "xcode"
URGENT = "urgent"       # what the Project Manager named (D-100). Nobody asks for it by hand
KINDS = (URGENT, "check", "fix", "screen")      # the order in the line
EVERY = 2               # seconds between two looks of the watch
SETTLE = 1              # seconds after which a clean-up looks once more: a build that is stopped may just be starting something
AFTERWARDS = 10         # seconds after a request in which Apple's service may still start something for it
XCRUN = ["/usr/bin/xcrun"]
SERVICE = "Xcode Service"
SERVICE_IS = "Contents/Developer/Library/Xcode/Agents/Xcode Service.app/Contents/MacOS/Xcode Service"     # in Xcode
XCODE = "/Applications/Xcode.app/"
TOOLS = heavy_run.XCODE_TOOLS
ONLY_TELLS = re.compile(r"\s-(version|help|list|showsdks|usage|license|find|find-library)\b")     # xcodebuild, without building
STARTS_ONE = re.compile(r"\bsimctl\s+(?:boot\s+(.+?)(?:\s+-.*)?|bootstatus\s+(.+?)\s+-\w*b.*)$")      # a simulator
TESTS = re.compile(r"\stest(-without-building)?(\s|$)")
WHERE = re.compile(r"-destination\s+(.+?)(?=\s+-\w|\s+(?:test|test-without-building|build|clean)(?:\s|$)|$)")
SIMULATORS = Path.home() / "Library/Developer/CoreSimulator/Devices"
STATUS = re.compile(r"\s(status|show-logs|list|help|--help|-h)(\s|$)")          # the other tools
DEVICE = re.compile(r"/CoreSimulator/Devices/([0-9A-F-]{36})/")
PREVIEWS = Path.home() / "Library/Developer/Xcode/UserData/Previews/Simulator Devices"      # the previews' own simulators
ONE = re.compile(r"[0-9A-F]{8}(-[0-9A-F]{4}){3}-[0-9A-F]{12}")      # a simulator's number
HUB = "Contents/Applications/DeviceHub.app/Contents/MacOS/DeviceHub"        # in Xcode. Its service opens it with a simulator
LSAPPINFO = "/usr/bin/lsappinfo"        # says which app opened which
QUIT = """ObjC.import("AppKit"); function run(words) {
  const app = $.NSRunningApplication.runningApplicationWithProcessIdentifier(Number(words[0])); return app.terminate }"""
KEPT = "kept-simulators"        # in the crew's folder: the previews' simulators that its turns made
OWN = "test-simulator"          # in the crew's folder: the short test's own simulator. It stays too
WRITING = threading.Lock()      # a turn's watch and its end may both write down something


STAYS_ON = "a simulator that may be the owner's stays on, because Simulator or Xcode is open"


class NotClean(Exception):
    """Something of an earlier turn is still running, so nobody can start."""


class CouldNotLook(LookupError):
    """macOS said nothing about what runs. That isn't the same as a quiet Mac."""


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


@contextlib.contextmanager
def ahead_of_all(folder):
    """The first place in the line while this lasts, so that nobody of the crew gets the seat between two steps of the
    owner's own command. Gives False when somebody has the seat or waits for it. Then it changes nothing."""
    with _line(folder) as line:
        place = None if _places(line) else heavy_run.take(line / f"0-0-{os.getpid()}.wait")
    try:
        mine = place and take(folder, "the owner's own command")
        if mine:
            mine.close()        # the helper takes it itself
        yield bool(mine)
    finally:
        if place:
            with _line(folder):
                Path(place.name).unlink(missing_ok=True)
                place.close()


# looking at what runs

def works_in(rows):
    """{process: the folder it works in}, for those that say."""
    found = {row[0]: mac_processes.folder_of(row[0]) for row in rows}
    return {process: folder for process, folder in found.items() if folder}


def needed(program, path):
    """Whose whole command the clean-up needs: also of Xcode's other programs, which name the folder they work on."""
    return heavy_run.needed(program, path) or path.startswith(XCODE)


def uses_xcode(row):
    """Whether this process is one of Xcode's tools doing more than answering a question."""
    _, _, program, command = row
    if program not in TOOLS:
        return False
    return not (ONLY_TELLS if program == "xcodebuild" else STATUS).search(command)


def in_folders(rows, folders, at=None):
    """The rows that work in one of the folders, or name one in their command. at: what works_in said, if it's known."""
    at = works_in(rows) if at is None else at
    folders = [str(folder).rstrip("/") for folder in folders]
    return [row for row in rows if any(f"{at.get(row[0], '')}/".startswith(f"{folder}/") or f"{folder}/" in row[3]
                                       for folder in folders)]


def devices(table):
    """The simulators that are on now."""
    return {found[1] for _, _, program, command in table
            if program == "launchd_sim" and (found := DEVICE.search(command))}


def where_on(table):
    """{simulator: its process} for those that are on now."""
    return {found[1]: number for number, _, program, command in table
            if program == "launchd_sim" and (found := DEVICE.search(command))}


def named(command, program):
    """The simulators that this command starts: [(its name or number, the system it asks for)]."""
    if program == "simctl":
        found = STARTS_ONE.search(command)
        return [((found[1] or found[2]).strip(), "")] if found else []
    if program != "xcodebuild" or not TESTS.search(command):
        return []
    found = []
    for one in WHERE.findall(command):
        said = dict(re.findall(r"(\w+)=(.*?)(?=,\w+=|$)", one))
        if said.get("id") or said.get("name"):
            found.append((said.get("id") or said["name"], said.get("OS", "latest").split(" ")[0]))
    return found


def is_the_one(device, name, system):
    """Whether a command that says this name, and maybe a system, can only mean this simulator."""
    if name == device:
        return True
    same = []
    for path in SIMULATORS.glob("*/device.plist"):
        with contextlib.suppress(OSError, ValueError, KeyError, plistlib.InvalidFileException):
            facts = plistlib.loads(path.read_bytes())
            if facts["name"] == name:
                same.append((tuple(map(int, re.findall(r"\d+", facts["runtime"].rsplit(".", 1)[-1]))), path.parent.name))
    if system == "latest" and same:
        same = [one for one in same if one[0] == max(same)[0]]
    elif system:
        same = [one for one in same if ".".join(map(str, one[0])) == system]
    return [one[1] for one in same] == [device]


def previews(table):
    """The previews' own simulators that are on now."""
    found = re.compile(re.escape(f"{PREVIEWS}/") + r"([0-9A-F-]{36})(/|\s|$)")
    return {one[1] for _, _, program, command in table if program == "launchd_sim" and (one := found.search(command))}


def somebody_looks(table):
    """Whether Xcode, any version of it, or the Simulator app is open. Then a simulator may be the owner's."""
    app = re.compile(re.escape(f"{XCODE}Contents/MacOS/Xcode") + r"(\s|$)")
    return any(program in ("Simulator", "Xcode") or app.match(command) for _, _, program, command in table)


def crew_folders(folder=FOLDER):
    """Where the crew's agents work: its own folder, and what the file `folders` beside the seat lists. Not all of
    Orca's workspaces, because the owner works there too. A seat somewhere else is a test's, and sees only itself."""
    folders = [Path(folder) if Path(folder) != FOLDER else Path.home() / ".crewcontrol"]
    try:
        return folders + [Path(one).expanduser() for one in json.loads((Path(folder) / "folders").read_text())]
    except (OSError, ValueError, TypeError):
        return folders


def spared(folder):
    """Only the short test writes this file: {"folders": those in which nothing is ever stopped, "simulators": the test's
    own}. While it's there, every other simulator is somebody else's and stays on too."""
    try:
        found = json.loads((Path(folder) / "spared").read_text())
        return {"folders": list(found["folders"]), "simulators": list(found["simulators"])}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def crews(rows, folders, folder):
    """The rows that may be stopped: those in the crew's folders, but not in a spared one."""
    at = works_in(rows)         # once, because it's slow on a busy Mac
    left_alone = {row[0] for row in in_folders(rows, (spared(folder) or {"folders": []})["folders"], at)}
    return [row for row in in_folders(rows, folders, at) if row[0] not in left_alone]


# stopping and cleaning

def living(process):
    """Whether it still runs. One that ended, but that its parent hasn't noticed yet, doesn't."""
    return mac_processes.living(process)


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


def note(folder, **what):
    """Write down what this turn started, for the next one in case this one is killed."""
    with WRITING:
        _note(folder, what)


def _note(folder, what):
    """With the Mac's own word for the time since its last start: after a restart, nothing of this is true any more."""
    _write(Path(folder) / "turn.json", {**what, "start": mac_processes.this_start()} if what else what)


def _write(path, what):
    new = path.with_name(path.name + ".new")
    new.write_text(json.dumps(what))
    new.replace(path)


def noted(folder):
    """What is written down. Nothing from before the Mac was restarted: its marks and numbers may be another program's now."""
    try:
        found = json.loads((Path(folder) / "turn.json").read_text())
        return found if isinstance(found, dict) and found.pop("start", None) == mac_processes.this_start() else {}
    except (OSError, ValueError):
        return {}


def note_more(folder, name, devices):
    """Add simulators to what is noted."""
    with WRITING:
        known = noted(folder)
        if set(devices) - set(known.get(name, [])):
            _note(folder, {**known, name: sorted({*known.get(name, []), *devices})})


# Apple's DeviceHub, a window with the simulators. The service opens it by itself, and doesn't close it

def app_of(number):
    """(macOS's own number for this app, and for the one that opened it), None for what it doesn't say."""
    def asked(*words):
        with contextlib.suppress(OSError, subprocess.TimeoutExpired):
            return subprocess.run([LSAPPINFO, *words], capture_output=True, text=True, errors="replace", timeout=1).stdout
        return ""
    one = re.search(r"ASN:0x[0-9a-f]+-0x[0-9a-f]+", asked("find", f"pid={number}"))
    opener = one and re.search(r'"LSParentASN"=(ASN:0x[0-9a-f]+-0x[0-9a-f]+)', asked("info", "-long", one[0]))
    return one and one[0], opener and opener[1]


def hubs(table):
    return {row[0] for row in table if row[2] == "DeviceHub" and mac_processes.path_of(row[0]) == XCODE + HUB}


def note_booted(folder, devices, table):
    """Write down simulators that this turn started, each with the moment it came on: on again later, it's somebody else's."""
    note_more(folder, "devices", devices)
    began = {device: mac_processes.began(number) for device, number in where_on(table).items() if device in devices}
    with WRITING:
        known = noted(folder)
        came_on = {**known.get("came on", {}), **{device: list(when) for device, when in began.items() if when}}
        if came_on != known.get("came on", {}):
            _note(folder, {**known, "came on": came_on})


def note_hub(folder, number):
    with WRITING:
        known, one = noted(folder), [number, *(mac_processes.began(number) or ())]
        if len(one) == 3 and one not in known.get("hubs", []):
            _note(folder, {**known, "hubs": [*known.get("hubs", []), one]})


def quit_apps(numbers, patience=5):
    """Ask them as the menu's Quit does, and never force them. Gives those that are still there."""
    for number in numbers:
        with contextlib.suppress(OSError, subprocess.TimeoutExpired):
            subprocess.run(["/usr/bin/osascript", "-l", "JavaScript", "-e", QUIT, str(number)], capture_output=True, timeout=10)
    end = time.monotonic() + patience
    while any(map(living, numbers)) and time.monotonic() < end:
        time.sleep(0.1)
    return [number for number in numbers if living(number)]


def preview_name(device):
    """What the previews call this simulator of theirs: the model it stands for."""
    with contextlib.suppress(OSError, KeyError, plistlib.InvalidFileException):
        return plistlib.loads((PREVIEWS / device / "device.plist").read_bytes())["name"]
    return None


# the previews' simulators that the crew's turns made. They stay, switched off, so each has its slow first start only once

def there():
    """The numbers of the previews' simulators on this Mac."""
    try:
        return {path.name for path in PREVIEWS.iterdir() if ONE.fullmatch(path.name)}
    except OSError:
        return set()


def kept(folder):
    try:
        return {one for one in json.loads((Path(folder) / KEPT).read_text()) if ONE.fullmatch(one)}
    except (OSError, ValueError, TypeError):
        return set()


def own(folder):
    """The short test's own simulator, or None."""
    try:
        one = json.loads((Path(folder) / OWN).read_text())
        return one if ONE.fullmatch(one) else None
    except (OSError, ValueError, TypeError):
        return None


def keep_own(folder, device):
    with WRITING:
        _write(Path(folder) / OWN, device)


def on_this_mac(device):
    """Whether this simulator is there. True when that can't be found out."""
    try:
        done = subprocess.run([*XCRUN, "simctl", "list", "devices"], capture_output=True, text=True, timeout=60)
        return bool(done.returncode) or device in done.stdout
    except (OSError, subprocess.TimeoutExpired):
        return True


def keep(folder, made):
    """Remember these as made by the crew. Only what is remembered here is ever deleted."""
    with WRITING:
        if set(made) - kept(folder):
            _write(Path(folder) / KEPT, sorted(kept(folder) | set(made)))


def places_of(device):
    """Where a simulator of the previews also leaves something. Deleting it doesn't take these away."""
    return [PREVIEWS.with_name(PREVIEWS.name.replace(" ", "%20")) / device, Path.home() / "Library/Logs/CoreSimulator" / device,
            Path(f"/private/tmp/com.apple.CoreSimulator.SimDevice.{device}")]


def remove_kept(folder):
    """Delete the simulators the crew's turns and its short test made, with everything named after them, and no others.
    For whoever has the seat. Gives those that are still there."""
    mine, the_tests, table = kept(folder), own(folder), heavy_run.processes(heavy_run.needed)
    if not mine and not the_tests:
        return []
    if not table or somebody_looks(table):
        raise NotClean("Xcode or the Simulator app is open. Close it first" if table else "this Mac doesn't say what is running")
    for device in sorted(mine):
        if device in there():
            xcrun("simctl", "--set", str(PREVIEWS), "shutdown", device)
            xcrun("simctl", "--set", str(PREVIEWS), "delete", device)
        if device not in there():
            for path in places_of(device):
                shutil.rmtree(path, ignore_errors=True)
    with contextlib.suppress(OSError):
        places_of("x")[0].parent.rmdir()        # only when it's empty
    left = sorted(mine & there())
    with WRITING:
        if left:
            _write(Path(folder) / KEPT, left)
        else:
            (Path(folder) / KEPT).unlink(missing_ok=True)
    if the_tests:
        xcrun("simctl", "shutdown", the_tests)
        xcrun("simctl", "delete", the_tests)
        if on_this_mac(the_tests):
            return [*left, the_tests]
        for path in places_of(the_tests)[1:]:
            shutil.rmtree(path, ignore_errors=True)
        (Path(folder) / OWN).unlink(missing_ok=True)
    return left


# Xcode's small programs, such as ibtoold. They go into the background, so their parent is macOS, and they outlive the build

def note_started(folder, marks, service=None):
    """Write down what this turn runs, for the clean-up. marks: of the processes that are certainly the turn's. service:
    (number, mark) of Apple's service, when it came during this turn. Until now, it was still seen."""
    with WRITING:
        known = noted(folder)
        services = {tuple(one[:3]): one for one in known.get("services", [])}
        if service and (began := mac_processes.began(service[0])):
            services[(*service, began[0])] = [*service, began[0], time.time()]
        new = {**known, "marks": sorted({*known.get("marks", []), *marks}), "services": list(services.values())}
        if new != {"marks": [], "services": [], **known}:
            _note(folder, new)


def started_by_the_turn(table, folder):
    """Xcode's programs that this turn or the one before started, however they got away from it. What proves it:
    - macOS's own mark of who started it is one of the turn's, or
    - macOS holds the turn's own service responsible for it, and it began while that service ran.
    None while Xcode or the Simulator app is open, or while somebody else builds: they may be using it."""
    known = noted(folder)
    records = [known, known.get("earlier", {})]
    marks = {mark for one in records for mark in one.get("marks", [])}
    services = [one for record in records for one in record.get("services", [])]
    if not marks and not services or somebody_looks(table):
        return []

    def is_ours(row):
        who = mac_processes.origin(row[0])
        if not who:
            return False
        if marks & set(who):
            return True
        began, responsible = mac_processes.began(row[0]), mac_processes.responsible_for(row[0])
        for number, mark, first, last in services:
            now = mac_processes.origin(number)
            if responsible == number and (not now or now[0] == mark) and who[0] > mark and began \
                    and first <= began[0] <= last + AFTERWARDS:
                return True
        return False
    ours = [row for row in table if (mac_processes.path_of(row[0]) or "").startswith(XCODE)
            and row[2] not in (SERVICE, "DeviceHub", "Xcode", "Simulator") and is_ours(row)]
    numbers = {row[0] for one in ours for row in heavy_run.started_by(one[0], table)}
    if any(uses_xcode(row) and row[0] not in numbers for row in table):
        return []
    return ours


def left_over(folder, folders, say=None):
    """(processes, whether Apple's service runs, simulators, the previews' simulators, DeviceHubs): what an ended turn left
    running. For whoever has the seat."""
    table = heavy_run.processes(needed)
    if not table:
        raise NotClean("this Mac doesn't say what is running, so nobody can be sure to be alone")
    mine = {row[0] for row in heavy_run.started_by(os.getpid(), table)}
    others = [row for row in table if row[0] not in mine]
    tools = crews([row for row in others if uses_xcode(row)], folders, folder)
    # Any of Xcode's programs at work in the fixed copy. Elsewhere, `swift test` needs no seat.
    copy = in_folders([row for row in others if row[3].startswith(XCODE)], [Path(folder) / "copy"])
    service = bool(Path(folder) == FOLDER and services_of(table, folder)[0])
    booted = {device for device, number in where_on(table).items() if came_on_for_us(folder, device, number)}
    unsure = booted - set((spared(folder) or {"simulators": []})["simulators"])      # the short test's own is certain
    if unsure and somebody_looks(table):        # the owner may have opened the same one since
        if say:
            say(f"{STAYS_ON}: {', '.join(sorted(unsure))}")
        booted -= unsure
    drawn, opened = set(), []
    if not somebody_looks(table):       # with Xcode open, both may be the owner's by now
        drawn = previews(table) & set(noted(folder).get("previews", []))
        there_now = hubs(table)
        opened = [number for number, *began in noted(folder).get("hubs", [])
                  if number in there_now and began == list(mac_processes.began(number) or ())]
    # A service of ours that still runs may have started more since the watch looked last
    known, service_now = noted(folder).get("services", []), next((row[0] for row in others if row[2] == SERVICE), None)
    for number, mark, *_ in known:
        if number == service_now and (mac_processes.origin(number) or (0,))[0] == mark:
            note_started(folder, (), (number, mark))
    held = {row[0] for row in tools + copy}
    small = [row for row in started_by_the_turn([row for row in others if row[0] not in held], folder)]
    left_alone = {row[0] for row in in_folders(small, (spared(folder) or {"folders": []})["folders"])}
    return sorted((held | {row[0] for row in small} - left_alone) - set(opened)), service, sorted(booted), sorted(drawn), opened


def came_on_for_us(folder, device, number):
    """Whether a turn started this simulator, and it's still that time. number: its process now."""
    known = noted(folder)
    then, now = known.get("came on", {}).get(device), mac_processes.began(number)
    return device in known.get("devices", []) and (not then or then == list(now or ()))


def services_of(table, folder):
    """(Apple's agent services that certainly came for a turn of ours, the others that run). The owner may use one too."""
    known = noted(folder)
    ours = {(number, mark) for one in (known, known.get("earlier", {})) for number, mark, *_ in one.get("services", [])}
    running = [row[0] for row in table if row[2] == SERVICE and living(row[0])]
    certain = [number for number in running if (number, (mac_processes.origin(number) or (0,))[0]) in ours]
    return certain, [number for number in running if number not in certain]


def in_words(processes, service, booted, drawn, opened=()):
    return ", ".join([f"process {process}" for process in processes] + ["Apple's service"] * service
                     + [f"simulator {device}" for device in booted] + [f"the previews' simulator {device}" for device in drawn]
                     + [f"DeviceHub (process {number})" for number in opened])


def xcrun(*command, seconds=60):
    with contextlib.suppress(OSError, subprocess.TimeoutExpired):
        subprocess.run([*XCRUN, *command], capture_output=True, timeout=seconds)


def switch_off(booted, drawn):
    """These simulators, and those of the previews."""
    for device in booted:
        xcrun("simctl", "shutdown", device)
    for device in drawn:
        xcrun("simctl", "--set", str(PREVIEWS), "shutdown", device)


def forget(folder):
    """A new page for the next turn. What this one started stays written down once more, for one that shows up late."""
    known, table = noted(folder), heavy_run.processes(needed)
    earlier = {name: known[name] for name in ("marks", "services") if known.get(name)}
    # So do the simulators that were left on, for a later clean-up. One that is off leaves the list, because if it comes
    # on again it's somebody else's. Those of the previews all leave it: the owner's Xcode uses the very same ones.
    left = [one for one in known.get("devices", []) if not table or one in devices(table)]
    came_on = {one: when for one, when in known.get("came on", {}).items() if one in left}
    note(folder, **({"earlier": earlier} if earlier else {}), **({"devices": left} if left else {}),
         **({"came on": came_on} if came_on else {}))


def nothing_left(folder, folders, say=None):
    """What left_over() says. When the turn built something, only a second look a moment later is certain."""
    left = left_over(folder, folders, say)
    if not any(left) and any(noted(folder).get(name) for name in ("marks", "services")):
        time.sleep(SETTLE)
        left = left_over(folder, folders)
    return left


def clean(folder, folders=None, say=None, needs_service=False):
    """Stop what an earlier turn left, and be sure it's gone. Call it with the seat, before and after using it.
    needs_service: this turn works with Apple's agent service, so somebody else's can't stay beside it."""
    folders = crew_folders(folder) if folders is None else folders
    table = heavy_run.processes(needed)
    if not table:
        raise NotClean("this Mac doesn't say what is running, so nobody can be sure to be alone")
    others = services_of(table, folder)[1] if Path(folder) == FOLDER else []
    if others and needs_service:
        raise NotClean(f"Apple's agent service runs (process {others[0]}), and nothing proves that it's the crew's. It may be "
                       "the owner's, so it stays on, and pictures wait until it's gone. The Project Manager brings this to "
                       "the Product Owner, who asks the owner")
    if others and say:
        say(f"Apple's agent service stays on, because nothing proves that it's the crew's (process {others[0]})")
    for again in range(3):
        processes, service, booted, drawn, opened = left = nothing_left(folder, folders, None if again else say)
        if not any(left):
            forget(folder)
            nobody_outside(folder, folders)
            return
        if say:
            say(f"cleaning up what an earlier turn left: {in_words(*left)}")
        if service:
            xcrun("mcp-server", "stop")
        switch_off(booted, drawn)       # after the service, or it could start them again
        quit_apps(opened)
        stop(processes)
    left = nothing_left(folder, folders)
    if any(left):
        raise NotClean(f"something of an earlier turn doesn't end: {in_words(*left)}")
    forget(folder)
    nobody_outside(folder, folders)


def listed(folder, name):
    """The folders in this list beside the seat."""
    try:
        return [Path(one).expanduser() for one in json.loads((Path(folder) / name).read_text())]
    except (OSError, ValueError, TypeError):
        return []


def nobody_outside(folder, folders):
    """An agent of the crew without the fence could start Xcode's tools at any moment: Codex (D-083) or Claude (D-084). It
    isn't stopped, because its work would be lost. Looked at only once the crew works this way. Claude only with the file
    `marks`, because the short test gives its own worker the fence in another way."""
    if not switched_on(folder):
        return
    import claude_agents
    import codex_agents
    if (Path(folder) / "marks").exists() and not listed(folder, "folders"):
        raise NotClean("the list of the crew's folders can't be read. Run xcode_turn/switch.py off, and then on again")
    table = heavy_run.processes()
    why = codex_agents.problem(folder, table, folders, works_in, living)
    if not why and (Path(folder) / "marks").exists():
        why = claude_agents.problem(table, folders, listed(folder, "may-open"), works_in, living)
    if why:
        raise NotClean(why)


def hurry():
    """Ask macOS to let this thread go first. Only the thread itself: a program can't raise what it starts."""
    with contextlib.suppress(AttributeError, OSError):
        ctypes.CDLL(None).pthread_set_qos_class_self_np(0x21, 0)        # QOS_CLASS_USER_INTERACTIVE


class Watch:
    """Looks for a second user of Xcode while somebody has the seat. Call look() every EVERY seconds."""

    def __init__(self, folder, roots, folders=None, knows=False, say=heavy_run.say):
        """roots: the processes whose children belong to the seat. knows: this turn says when Apple's service may
        start a simulator for it, by setting `open` until then. Any other new one is a stranger. A check can't know,
        so there they are only written down. The same goes for the programs that Apple's service starts. say: where to
        tell about a simulator that is left on."""
        self.say = say
        self.folder, self.roots, self.knows, self.open = Path(folder), roots, knows, 0
        self.folders = crew_folders(folder) if folders is None else folders
        for _ in range(3):
            table = heavy_run.processes(heavy_run.needed)
            if table:
                break
            time.sleep(0.5)
        else:       # without it, nobody could say later what is new
            raise NotClean("this Mac doesn't say what is running, so the watch can't begin")
        self.before, self.previews_before, self.there_before = devices(table), previews(table), there()
        self.services_before = {row[0] for row in table if row[2] == SERVICE}
        self.hubs_judged = {number: 0 for number in hubs(table)}      # {process: how often it may still be asked about}
        self.seen, self.told, self.turns, self.stranger = set(), set(), set(), float("-inf")
        self.strangers = set()      # (process, when it began) of what once wasn't the turn's. It never becomes the turn's
        self.asked, self.unproven = {}, set()       # what a check's own commands start, and new ones that none of them named

    def look(self):
        """[(what it was, whether it was stopped)] for everything new that doesn't belong here."""
        table = heavy_run.processes(heavy_run.needed)
        if not table:
            raise CouldNotLook("macOS didn't say what is running")
        ours = {row[0] for root in self.roots for row in heavy_run.started_by(root, table)}
        ours |= self.for_the_turn(table, ours)
        if not self.knows:
            self.asked |= {(row[0], *one): mac_processes.began(row[0]) for row in table if row[0] in ours
                           for one in named(row[3], row[2])}
        others = [row for row in table if row[0] not in ours and uses_xcode(row)]
        self.strangers |= {(row[0], mac_processes.began(row[0])) for row in others}
        crew = crews(others, self.folders, self.folder)
        self.note_previews(table)
        self.note_started(table)
        found = []
        for row in crew:
            left = stop([number for number, *_ in heavy_run.started_by(row[0], table)])
            found.append((f"{row[2]} (process {row[0]}) in a crew folder", not left))
        for row in others:
            if row not in crew and row[0] not in self.told:
                self.told.add(row[0])
                found.append((f"{row[2]} (process {row[0]}) outside the crew's folders", False))
        return found + self.simulators(table)

    def for_the_turn(self, table, ours):
        """What Apple's service started for this turn: its number has to say so, not its name. All of this has to be true
        when it's first seen, and whatever is in doubt isn't the turn's:
        - Exactly one of Apple's service runs. It's the program inside Xcode, macOS itself started it, and it came
          during this turn. One that was there before belongs to somebody else.
        - macOS says that this service started the program, or something between them.
        - A request of this turn is being worked on, or was a moment ago.
        - The program works in the turn's own fixed copy, or names it.
        - Nobody else is connected to the service, now or a moment ago. Two agents' work can't be told apart there:
          both come from the same service, and may be about the same copy."""
        self.turns = {row[0] for one in self.turns for row in heavy_run.started_by(one, table)}     # what they started too
        if any(row[2] == "mcpbridge" and row[0] not in ours for row in table):
            self.stranger = time.monotonic()
        number = self.service_of_the_turn(table)
        if not number:
            return self.turns
        started = [row for row in heavy_run.started_by(number, table) if uses_xcode(row) and row[0] not in self.turns
                   and (row[0], mac_processes.began(row[0])) not in self.strangers]
        self.turns |= {row[0] for row in in_folders(started, [self.folder / "copy"])} if started else set()
        return self.turns

    def note_started(self, table=None):
        """Write down the marks of the turn's own programs, and its service. Call it once more right before the clean-up."""
        table = heavy_run.processes(heavy_run.needed) if table is None else table
        services = [row for row in table if row[2] == SERVICE]
        one = services[0] if self.knows and len(services) == 1 else None
        if one and (one[1] != 1 or one[0] in self.services_before or mac_processes.path_of(one[0]) != XCODE + SERVICE_IS):
            one = None
        roots = [*self.roots, *([one[0]] if one else [])]
        rows = [row for root in roots for row in heavy_run.started_by(root, table)
                if (mac_processes.path_of(row[0]) or "").startswith(XCODE) and row[2] != "DeviceHub"]
        marks = {row[0]: who[0] for row in rows if (who := mac_processes.origin(row[0]))}
        if marks:
            note_started(self.folder, marks.values(), one and one[0] in marks and (one[0], marks[one[0]]))

    def service_of_the_turn(self, table):
        """The number of Apple's service, when what it starts now can only be for this turn. Otherwise None."""
        now, services = time.monotonic(), [row for row in table if row[2] == SERVICE]
        if not self.knows or now >= self.open or now < self.stranger + AFTERWARDS or len(services) != 1:
            return None
        number, parent = services[0][:2]
        if parent != 1 or number in self.services_before or mac_processes.path_of(number) != XCODE + SERVICE_IS:
            return None
        return number

    def note_hubs(self, table):
        """Write down a DeviceHub that the turn's own service opened, for the clean-up. Its parent is macOS, so macOS is
        asked which app opened it. One that was there before stays, and so does one that's in doubt when it's first seen."""
        new = {number for number in hubs(table) if self.hubs_judged.get(number, 3)}
        service = self.service_of_the_turn(table) if new else None
        for number in new:
            itself, opener = app_of(number) if service else (None, None)
            unsure = service and not (itself and opener)        # it may not have told macOS yet
            self.hubs_judged[number] = self.hubs_judged.get(number, 3) - 1 if unsure else 0
            if not unsure and service and opener == app_of(service)[0]:
                note_hub(self.folder, number)

    def note_previews(self, table=None):
        """Write down the previews' simulators that came on since this began, for the clean-up. Call it once more right
        before that. One that was on before is never noted, and none while Xcode or the Simulator app is open. The new
        ones among them are the crew's own, and are kept."""
        table = heavy_run.processes(heavy_run.needed) if table is None else table
        self.note_hubs(table)
        if somebody_looks(table):
            self.there_before |= there()        # these may be the owner's
            return
        if not self.knows:      # only a turn has previews drawn. In a check, they are somebody else's
            return
        note_more(self.folder, "previews", previews(table) - self.previews_before)
        if table:
            keep(self.folder, there() - self.there_before)

    def simulators(self, table):
        """New ones are written down for the clean-up. During a turn, a stranger is shut down. A check writes down only one
        that its own command named, and that came on after that command. Any other stays on. With the Simulator app or
        Xcode open it may be the owner's, whoever has the seat: then it stays on, and isn't written down either."""
        new = devices(table) - self.before - self.seen
        test = spared(self.folder)
        if test:
            self.seen |= new
            mine = new & set(test["simulators"])
            note_more(self.folder, "devices", mine)
            return [(f"simulator {device}, which isn't the test's", False) for device in sorted(new - mine)]
        unclear = somebody_looks(table)
        ours = not self.knows or time.monotonic() < self.open
        self.seen |= new
        if not self.knows and not unclear:
            self.of_the_check(new, table)
            return []
        if new and not unclear:
            note_booted(self.folder, new, table)
        if ours:
            if new and unclear:
                self.say(f"{STAYS_ON}: {', '.join(sorted(new))}")
            return []
        for device in new:
            if not unclear:
                xcrun("simctl", "shutdown", device, seconds=20)
        return [(f"simulator {device}", not unclear) for device in sorted(new)]

    def of_the_check(self, new, table):
        """Write down those that the check started itself. One that isn't proven yet is looked at again each time."""
        on = where_on(table)
        self.unproven = {device for device in self.unproven | new if device in on}
        for device in sorted(self.unproven):
            came = mac_processes.began(on[device])
            if any(came and began and began <= came and is_the_one(device, name, system)
                   for (_, name, system), began in self.asked.items()):
                note_booted(self.folder, {device}, table)
                self.unproven.discard(device)

    def last_look(self):
        """At the end of a check: one more look, and a word about each simulator that stays on."""
        table = heavy_run.processes(heavy_run.needed)
        if table:
            self.simulators(table)
        for device in sorted(self.unproven):
            self.say(f"a simulator stays on, because nothing proves that this check started it: {device}")
        written = self.seen & set(noted(self.folder).get("devices", [])) - self.unproven
        for device, number in sorted(where_on(table).items()):
            if device in written and not came_on_for_us(self.folder, device, number):
                self.say(f"a simulator stays on, because it went off and came on again, maybe for somebody else: {device}")
