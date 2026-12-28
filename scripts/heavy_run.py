#!/usr/bin/env python3
"""Run a heavy command (a full check, an app build, a simulator) when this computer has room.

    python3 scripts/heavy_run.py <profile> [--exclusive] [--xcode] [--alone] [--minutes N] -- <command> [args...]

At most [limits] max_heavy_runs of these run at once on this computer, across
every crew and project. The rest wait their turn. The slot is freed when the
command ends, even if it crashes. Exits with the command's own exit code. When
this is stopped, it stops the command too.

--exclusive is for what only one run of this app may use at a time, such as a
simulator or the screen. It also waits for the app's full check, and holds that up.
A command that runs tests in a simulator without --exclusive is stopped, and so is one
that uses two simulators at once, also when a script of its own starts them. That can only
be seen for Xcode's own tests. The app's full check in local_checks.py arranges its own.
--xcode is for an app build, a simulator or the Mac app. It takes the seat, the one place for Xcode on
this whole Mac, and everything --exclusive does. On any other computer it is refused. --line says who
goes first when several wait: check for one that a merge waits for, fix for a fix, and screen for the
rest. Not in use yet (D-081).
--ticket or --feature says what it is for: the seat asks the ledger whether that work needs Xcode.
--alone waits until no other heavy run is left and the computer has calmed down,
for up to 10 minutes. The last line says how busy the computer was, because a
test that fails on an overloaded one says little about the code.
--minutes is how long the command may run, 60 without it. Then it is stopped with the programs it started, because one
that hangs would hold its place for good. A container stays on: it belongs to Docker. Waiting for a turn doesn't count.
The steps of local_checks.py have their own limit. A full check that runs as one command here needs more (D-095).

Once it's switched on, every run first asks room.py whether there's room on this computer (D-100). Reviews wait in line
and go first: --review says that it is one. A builder's run is put off instead: exit code 79 and one line that begins with
"heavy_run: not now". Nothing was run then. --wait makes it wait in line, for a builder with nothing left to code.

A simulator that starts has the queue to itself until it has settled: it waits until the other runs have ended,
and no new one begins meanwhile. Both waits have a limit, and whoever reaches it goes on and says so. A command that
starts one from a script waits right there (xcode_turn/start_quietly), and that isn't counted as its own time.
"""

import argparse
import contextlib
import fcntl
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import crewcontrol  # noqa: E402
import mac_processes  # noqa: E402

SLOTS_DIR = Path.home() / ".crewcontrol" / "heavy"
SEAT_DIR = Path.home() / ".crewcontrol" / "xcode"
STOP = (signal.SIGTERM, signal.SIGHUP)
CORES = os.cpu_count() or 1
WITHOUT_SEAT = "without the seat"       # local_checks.py looks for it
# Both were measured on a Mac. Linux also counts what waits for the disk, and inside WSL2 neither the load nor the
# cores say anything about Windows itself.
BUSY = 8 * CORES        # load average from which a failed test may be the computer's fault
CALM = 2 * CORES        # what --alone waits for
SETTLE = 600            # seconds, at most
LONGEST = 60            # minutes a command may run, unless --minutes says otherwise. The longest seen took about 30
OUT_OF_TIME = 124       # the exit code then, as the program `timeout` has it
# A simulator's start (D-092). It takes most of the computer for about 40 seconds. All in seconds, but for the cores.
START_WAIT = 480        # for the runs that are going on, at most. A check of one side usually takes less
GATE_WAIT = 600         # for a start, at most, by everybody else
START_LONGEST = 600     # until a simulator comes on, such as when its tests are built first. Then others may begin
START_SHORTEST, START_SETTLED = 20, 120     # after it came on: never settled before, and always after
SETTLED_FOR, SETTLED_CORES = 5, 2           # settled: for so long it used less than so many cores
GATE = "simulator-start.lock"               # beside the slots
WAITS = "waits"         # in the slot of a run whose own start waits for somebody else's: it holds nobody up
FULL_CHECK = "--limited"     # how local_checks.py starts the app's own check. It holds the app's lock already
DEVICE = re.compile(r"(?<!generic/)platform=\w+ Simulator\b")
XCODE_TOOLS = {"xcodebuild", "simctl", "mcpbridge", "mcp-server"}
PS_NAME = 16 if crewcontrol.on_a_mac() else 15     # how wide `ps` prints a program's name. It can have spaces, as "Xcode Service"
OVERLOADED = "heavy_run: this computer was overloaded"      # local_checks.py looks for it
INSIDE_FENCE = "heavy_run: this ran inside the crew's fence"    # and for this. It skips every other line that begins with heavy_run:


def app_lock(repository):
    """The file that is locked while something only one run of this app may use is in use."""
    return Path.home() / ".crewcontrol" / "locks" / f"local-checks-{repository.replace('/', '__').lower()}.lock"


def take(path):
    """The file, open and locked, or None when somebody else has it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    file = open(path, "a")
    try:
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return file
    except BlockingIOError:
        file.close()
        return None


def take_slot(slots_dir, count):
    """An open, locked slot file, or None when every slot is in use."""
    return next(filter(None, (take(slots_dir / f"slot-{number}.lock") for number in range(1, count + 1))), None)


def wait_for(ready, why, stopped, seconds=None):
    """What ready() gives, once it gives something. None when stopped, or when the time is up."""
    end = None if seconds is None else time.monotonic() + seconds
    while not stopped:
        found = ready()
        if found or end is not None and time.monotonic() >= end:
            return found or None
        if why:
            print(f"Waiting: {why}", file=sys.stderr, flush=True)
            why = None
        time.sleep(1)
    return None


def load():
    """How busy this computer is, or None where nobody can tell."""
    try:
        return os.getloadavg()[0]
    except OSError:
        return None


def taken(path):
    """Whether somebody has this lock. Two that look at the same moment don't disturb each other."""
    try:
        with open(path) as file:
            fcntl.flock(file, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    except OSError:         # nobody ever had it
        return False
    return False


class Place:
    """Asks for one slot, or for all of them. Gives the locks once this run may begin, for wait_for.

    Whoever begins takes its slot first and looks at the gate afterwards. A start closes the gate first and looks at the
    slots afterwards. So one of the two always sees the other. And whoever finds the gate closed lets go of its slot
    before it waits, so a start never waits for somebody who waits for it."""

    def __init__(self, slots_dir, count, alone=False, gate=True, tell=None):
        """gate: False for whoever starts the simulator itself."""
        self.slots_dir, self.count, self.alone, self.gate, self.tell = slots_dir, count, alone, gate, tell
        self.held, self.told, self.waited, self.last = [], set(), 0, None
        self.why = None         # what it waits for

    def let_go(self):
        for one in self.held:
            one.close()
        self.held = []

    def say_once(self, what):
        if self.tell and what not in self.told:
            self.told.add(what)
            self.tell(what)

    def __call__(self):
        wanted = self.count if self.alone else 1
        while len(self.held) < wanted:
            one = take(self.slots_dir / f"slot-{len(self.held) + 1}.lock") if self.alone else take_slot(self.slots_dir, self.count)
            if not one:
                break
            one.truncate(0)
            self.held.append(one)
        if self.gate and taken(self.slots_dir / GATE):
            now = time.monotonic()
            self.waited += now - self.last if self.last else 0
            self.last = now
            if self.waited < GATE_WAIT:
                self.let_go()
                self.why = "a simulator is starting"
                self.say_once("Waiting: a simulator is starting, and has the computer to itself until it has settled")
                return None
            self.say_once(f"heavy_run: a simulator has been starting for {GATE_WAIT // 60} minutes, so this no longer waits for it")
        else:
            self.last = None
        if len(self.held) == wanted:
            for one in self.held:
                with contextlib.suppress(OSError):      # room.py reads from it when this began. Only a real start counts
                    began = self.slots_dir / "began" / Path(one.name).stem
                    began.parent.mkdir(exist_ok=True)
                    began.touch()
            return self.held
        self.why = f"{self.count} heavy runs are already going on" if not self.alone else "other heavy runs are going on"
        self.say_once("Waiting: this one runs alone, once the other heavy runs are done" if self.alone else
                      f"Waiting: {self.count} heavy runs are already going on this computer")
        return None


class Start:
    """One start of a simulator. Ask ready() until it's true, then start it, then ask over() until that is true.
    The gate is a lock of this process, so it's free again as soon as the process is gone, however it ended."""

    def __init__(self, slots_dir, own=()):
        """own: the slots that this very run holds."""
        self.slots_dir, self.own = slots_dir, own
        self.gate, self.late, self.asked, self.waited = None, False, time.monotonic(), 0
        self.before, self.went, self.came, self.last, self.work, self.quiet = set(), None, None, None, None, 0

    def mark(self, what):
        for one in self.own:
            if one.closed:
                continue
            one.truncate(0)
            one.write(what)
            one.flush()

    def others(self):
        """Whether another run is going on."""
        mine = {Path(one.name).name for one in self.own}
        for path in self.slots_dir.glob("slot-*.lock"):
            if path.name not in mine and taken(path) and path.read_text() != WAITS:
                return True
        return False

    def ready(self):
        """Whether the simulator may start now: no other run is left and none can begin, or the time is up (late)."""
        if not self.gate:
            self.slots_dir.mkdir(parents=True, exist_ok=True)
            self.gate = take(self.slots_dir / GATE)
            self.mark("" if self.gate else WAITS)
        self.waited = time.monotonic() - self.asked
        alone = self.gate and not self.others()
        if not alone and self.waited < START_WAIT:
            return False
        self.mark("")
        self.late = not alone
        self.before, self.went = simulators_on(processes(needed)), time.monotonic()
        return True

    def over(self, working):
        """Whether it has settled, so that others may begin. working: whether what starts it is still at it."""
        now, table = time.monotonic(), processes(needed)
        if not self.gate:
            return True
        new = simulators_on(table) - self.before
        if not table:       # macOS didn't say, and that isn't the same as no simulator
            return now - (self.came or self.went) >= START_LONGEST
        if not new:         # it went off again, or none came
            return bool(self.came) or not working or now - self.went >= START_LONGEST
        self.came = self.came or now
        work = {row[0]: mac_processes.work_of(row[0]) or 0 for one in new for row in started_by(one, table)}
        if self.work is not None and now > self.last:
            cores = sum(max(0, seconds - self.work.get(number, 0)) for number, seconds in work.items()) / (now - self.last)
            self.quiet = self.quiet + now - self.last if cores < SETTLED_CORES else 0
        self.work, self.last = work, now
        there = now - self.came
        return there >= START_SETTLED or there >= START_SHORTEST and self.quiet >= SETTLED_FOR

    def drop(self):
        self.mark("")
        if self.gate:
            self.gate.close()
            self.gate = None


def simulators_on(table):
    """The first process of each simulator that is on."""
    return {number for number, _, program, _ in table if program == "launchd_sim"}


def there(number):
    try:
        os.kill(number, 0)
    except ProcessLookupError:
        return False
    except OSError:
        pass
    return True


class Starts:
    """The simulators that a command's own scripts start. In front of Apple's xcodebuild and xcrun, the command finds
    start_quietly. That puts a file with its number here before it starts a simulator, and goes on once <number>.go is
    there. A simulator that comes on without having asked can't be held up any more, but it still keeps others waiting."""

    def __init__(self, folder, slots_dir, own):
        self.folder, self.slots_dir, self.own = Path(folder), slots_dir, own
        (self.folder / "bin").mkdir()
        (self.folder / "asks").mkdir()
        for name in ("xcodebuild", "xcrun"):
            (self.folder / "bin" / name).symlink_to(ROOT / "xcode_turn" / "start_quietly")
        self.start, self.asker, self.known = None, None, simulators_on(processes(needed))

    def variables(self):
        return {**os.environ, "PATH": f"{self.folder / 'bin'}:{os.environ.get('PATH', os.defpath)}",
                "CREW_STARTS": str(self.folder / "asks"), "CREW_STARTS_BY": str(os.getpid())}

    def step(self):
        """Call it every other second."""
        if not self.start:
            asks = [path for path in (self.folder / "asks").glob("*[0-9]") if not path.with_suffix(".go").exists()
                    and there(int(path.name))]
            on = simulators_on(processes(needed))
            if asks:
                self.start, self.asker = Start(self.slots_dir, self.own), asks[0]
            elif on - self.known:
                self.start, self.asker = Start(self.slots_dir, self.own), None
                self.start.gate = take(self.slots_dir / GATE)
                self.start.before, self.start.went = self.known, time.monotonic()
                say("heavy_run: a simulator came on without waiting for its turn. "
                    "Other heavy runs wait until it has settled")
            self.known = on
            if not self.start:
                return
        working = self.asker is not None and there(int(self.asker.name))
        if self.start.went is None:
            if working and not self.start.ready():
                return
            if working:
                if self.start.late:
                    say(f"heavy_run: other heavy work was still going on after {START_WAIT // 60} minutes, so the simulator "
                        "starts beside it")
                new = self.asker.with_suffix(".new")
                # Since its question, because it may have waited for an earlier start before this one's turn came.
                new.write_text(f"{max(0, time.time() - self.asker.stat().st_mtime):.1f}")
                new.rename(self.asker.with_suffix(".go"))
                return
        elif not self.start.over(working):
            return
        self.start.drop()
        self.start, self.known = None, simulators_on(processes(needed))


def waited_for_starts(folder):
    """The seconds that a command has waited there so far. They don't count as its own time."""
    seconds = 0
    for path in Path(folder).glob("*[0-9]") if folder else ():
        try:
            seconds += float(path.with_suffix(".go").read_text())
        except OSError:
            seconds += max(0, time.time() - path.stat().st_mtime) if there(int(path.name)) else 0
    return seconds


def seat_module():
    """The seat for Xcode. Loaded only when it's needed, because it uses this file itself."""
    sys.path.insert(0, str(ROOT / "xcode_turn"))
    import seat
    return seat


def say(what):
    print(what, file=sys.stderr, flush=True)


def given_seat(args):
    """The seat that the caller holds and hands on, None without one, and False when the caller doesn't hold it.
    It counts only when the seat is taken, and taken through this very descriptor: a file that somebody else opened
    can't be locked a second time, and one that nobody locked never waited in the line. And whoever took it has to have
    started this run: the holder could let go while this looks, and then anybody's file could be locked."""
    if args.seat_fd is None:
        return None
    try:
        file = os.fdopen(args.seat_fd, "a")
        if not seat_module().is_the_seat(file, args.seat_dir):
            return False
        free = take(args.seat_dir / "seat.lock")
        if free:
            free.close()
            return False
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        holder = json.loads((args.seat_dir / "seat.lock").read_text())["pid"]
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return file if holder in callers() else False


def callers():
    """The processes that this one was started by, without the first one of the Mac, which started them all."""
    parents, found, one = {row[0]: row[1] for row in processes()}, set(), os.getpid()
    while (one := parents.get(one, 0)) > 1 and one not in found:
        found.add(one)
    return found


def room_module():
    """Whether there's room on this computer. Loaded only when it's needed, because it uses this file itself."""
    import room
    return room


def asks_for_room(args):
    """This run's question to room.py, or None when that is broken. Then the places alone count, as before (D-100)."""
    try:
        return room_module().Asking(args.slots_dir, args.who, args.review or FULL_CHECK in args.command, args.wait, args.ticket,
                                    args.carries_on, say)
    except Exception as error:
        say(f"heavy_run: can't ask whether there's room ({type(error).__name__}), so this only waits for a place")
        return None


class Sooner:
    """Ends a wait when somebody stopped it, or when it's time to ask again with a better place."""

    def __init__(self, stopped, due):
        self.stopped, self.due = stopped, due

    def __bool__(self):
        return bool(self.stopped) or self.due()


def take_seat(args, asking, stopped):
    """The seat for Xcode, or None when stopped. A review stands in line like a check, and so does a builder that was put
    off for long enough."""
    seat = seat_module()

    def ask(line, stopped):
        return seat.wait_for(args.seat_dir, line, lambda: seat.take(args.seat_dir, "a run in the queue"), stopped, say)
    if asking and asking.urgent:
        return ask(seat.URGENT, stopped)
    if asking and args.line != "check":
        found = None if asking.review or asking.due() else ask(args.line, Sooner(stopped, asking.due))
        return found or (None if stopped else ask("check", stopped))
    return ask(args.line, stopped)


def take_app_lock(lock, asking, stopped, tell=say):
    """The app's lock, or None when stopped. In line, because whoever only looks now and then could always come too late."""
    if not asking:
        return wait_for(lambda: take(lock), "another run of this app has the simulator or screen", stopped)
    room = room_module()
    with room.Line(room.app_line(lock), asking.rank(), asking.asked, tell) as first:
        return wait_for(lambda: first() and take(lock), "another run of this app has the simulator or screen", stopped)


def before_the_locks(args, asking, lock, stopped):
    """A builder is put off before it takes the seat or the app's lock, so that it never holds up a review meanwhile."""
    room = room_module()
    slots = [args.slots_dir / f"slot-{number}.lock" for number in range(1, args.places + 1)]
    ways = [(lambda: args.xcode and (taken(args.seat_dir / "seat.lock") or seat_module().waiting(args.seat_dir)),
             "somebody else has Xcode"),
            (lambda: taken(lock) or room.somebody_waits(room.app_line(lock)), "another run of this app has the simulator or screen"),
            (lambda: taken(args.slots_dir / GATE), "a simulator is starting"),
            (lambda: all(map(taken, slots)), f"{args.places} heavy runs are already going on"),
            (lambda: room.somebody_waits(args.slots_dir / "line"), "somebody else is ahead in the line")]
    wait_for(lambda: asking.before_the_locks(ways), None, stopped)


def take_turn(args, profile, stopped):
    """(every lock this run needs, the slots among them), or None when stopped. The seat always comes first, then the
    app's lock and the slots in order, so two runs can't wait for each other. See Place for a simulator that starts, and
    room.py for who goes first. Raises its NotNow for a builder's run that is put off. That one holds nothing then."""
    held, count = [], profile.max_heavy_runs
    args.places, lock = count, app_lock(profile.repository) if args.exclusive else None
    asking = args.asking = asks_for_room(args)
    gate = asking if asking and room_module().is_on(args.slots_dir) else None
    if gate and args.exclusive:
        try:
            before_the_locks(args, gate, lock, stopped)
            room_module().wait_for_the_load(gate, stopped)
        except Exception as error:
            if type(error).__name__ == "NotNow":
                asking.log("not now")
                raise
            say(f"heavy_run: can't tell whether there's room ({type(error).__name__}), so this only waits for its turn")
            gate = None
        if stopped:
            return None
    if args.xcode:
        seat, asked = seat_module(), time.monotonic()
        held.append(take_seat(args, gate, stopped))
        if held[-1] is None:
            return None
        if gate:
            gate.holds = True       # so it's the first in the app's line, too
        seat.record(args.seat_dir, "queue", "started", ticket=args.ticket, feature=args.feature,
                    seconds=round(time.monotonic() - asked, 1))
        seat.clean(args.seat_dir, say=lambda what: say(f"heavy_run: {what}"))
    if args.exclusive:
        held.append(take_app_lock(lock, gate, stopped))
        if held[-1] is None:
            return None
    place, slots = Place(args.slots_dir, count, args.alone, tell=say), None
    try:
        if gate:
            gate.holds = bool(held) or args.holds
            room = room_module()
            with room.Line(args.slots_dir / "line", gate.rank(), gate.asked, say) as line:
                slots = wait_for(room.Turn(gate, place, line, args.alone), None, stopped)
        else:
            slots = wait_for(place, None, stopped)
    except OSError as error:        # not even a place can be taken. Better one run too many than none ever again
        say(f"heavy_run: the queue can't be used ({error.strerror}), so this runs without a place in it")
        slots = []
    except Exception as error:
        if type(error).__name__ == "NotNow":
            asking.log("not now")
        raise
    if slots is None:
        return None
    if args.alone:
        wait_for(lambda: (load() or 0) < CALM, "for this computer to calm down", stopped, args.settle)
    if asking:
        asking.started()
    return held, slots


def processes(whole=None):
    """[(process, its parent, program, whole command)] for everything on this computer, or nothing if it can't be read.
    whole: for whoever is in a hurry. It says for (program, where it is) whether the whole command is needed."""
    try:
        found = mac_processes.processes(whole)
    except (AttributeError, OSError):       # it isn't a Mac
        found = []
    return found or by_ps()


def by_ps():
    """The same from the program `ps`, which can take many seconds on a busy Mac. There only when macOS doesn't say it
    directly, and always on Linux. Nothing where `ps` isn't installed: only the rules about Xcode need this."""
    try:
        done = subprocess.run(["ps", "-Aww", "-o", "pid=,ppid=,ucomm=,command="], capture_output=True, text=True,
                              errors="replace", timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return []
    lines = [re.match(rf"\s*(\d+)\s+(\d+) (.{{{PS_NAME}}}) (.+)", line) for line in done.stdout.splitlines()]
    return [(int(line[1]), int(line[2]), line[3].strip(), line[4]) for line in lines if line]


def needed(program, _path):
    """Whose whole command says whether Xcode is used, and by whom."""
    return program in XCODE_TOOLS or program == "launchd_sim"


def started_by(root, table):
    """The rows of `root` and of everything it started."""
    children, found, todo = {}, [], [root]
    for row in table:
        children.setdefault(row[1], []).append(row[0])
    rows = {row[0]: row for row in table}
    while todo:
        number = todo.pop()
        found += [rows[number]] if number in rows else []
        todo += children.pop(number, [])
    return found


def simulators(rows):
    """How many simulators these processes run tests in now. One xcodebuild started by another is the same test."""
    xcode = {number for number, _, program, _ in rows if program == "xcodebuild"}
    return sum(len(DEVICE.findall(command)) for number, parent, _, command in rows
               if number in xcode and parent not in xcode and re.search(r"\stest(-without-building)?(\s|$)", command))


def not_allowed(rows, exclusive):
    """Why this run has to stop, or None."""
    count = simulators(rows)
    if count > 1:
        return f"it uses {count} simulators at once. Test on one after the other"
    return "it uses a simulator. Start it again with --exclusive" if count and not exclusive else None


def without_seat(rows):
    """Why a run that didn't ask for the seat has to stop, or None."""
    found = next((row for row in rows if seat_module().uses_xcode(row)), None)
    return f"it uses Xcode ({found[2]}) {WITHOUT_SEAT}. Start it again with --xcode" if found else None


def left_behind(family, folder):
    """Who of a run that is over still uses Xcode, also when it left the run for the background. Not one that has the
    seat by now: a script in the background may have asked the queue for it. folder: the seat's."""
    try:
        holder = json.loads((Path(folder) / "seat.lock").read_text())["pid"]
    except (OSError, ValueError, KeyError, TypeError):
        holder = None
    there, table = family.look(), processes(needed)
    spared = {row[0] for row in started_by(holder, table)}
    return [row for row in table if row[0] in there - spared and seat_module().uses_xcode(row)]


def stop_all(rows):
    """End these with what they started, such as compilers. Whether all of them are gone."""
    table = processes(needed)
    return not seat_module().stop(list({one[0] for row in rows for one in started_by(row[0], table)}))


def everything(child, family):
    """The numbers of all that a run started and that is still there. Without the door, one in the background whose own
    starter ended at once can be missed. It no longer holds a place then."""
    found = {row[0] for row in started_by(child.pid, processes(needed))}
    return list(found | (family.look() if family else set()) | {child.pid})


def run(command, stopped, loads, exclusive=False, watch=None, strict=False, door=None, folder=SEAT_DIR,
        starts=None, minutes=None):
    """Run it, and pass on a signal to stop. stopped: the signals so far. loads: how busy it was, for the caller.
    watch: looks for a second user of Xcode, for a run with the seat. strict: nothing uses Xcode without it, nor does
    anything it left in the background. door: the process that macOS started for this run. folder: the seat's.
    starts: for the simulators that it starts. minutes: how long it may take, without its waits for a simulator's start."""
    child = subprocess.Popen(command, env=starts.variables() if starts else None)
    began = time.monotonic()
    try:
        family = mac_processes.Family(child.pid, door)
    except (AttributeError, OSError):       # it isn't a Mac
        if strict:
            raise
        family = None
    watched = FULL_CHECK not in command
    if watch:
        watch.roots.append(child.pid)

    def pass_on(number, _frame):
        stopped.append(number)
        child.send_signal(number)

    for number in STOP:
        signal.signal(number, pass_on)
    for number in stopped[:1]:      # it came while the command was starting
        child.send_signal(number)
    try:
        code = None
        while code is None:
            try:
                code = child.wait(timeout=2 if watch or strict or starts else 5)
            except subprocess.TimeoutExpired:
                pass
            loads.append(load() or 0)
            waited = waited_for_starts(starts.folder / "asks") if starts else 0
            if minutes and watched and code is None and time.monotonic() - began - waited > minutes * 60:
                say(f"heavy_run: stopped after {minutes:g} minutes, with the programs it started, so that others get their turn. "
                    "Containers stay on: remove yours. "
                    "Find out whether it hangs before you start it again. If it only needs longer, give it --minutes <more>")
                for _ in range(2):      # again for what was started while the first ones were ending
                    seat_module().stop(everything(child, family), patience=5)
                child.wait()
                return OUT_OF_TIME
            if starts and code is None:
                try:
                    starts.step()
                except OSError as error:        # the command goes on, and still has to be waited for
                    say(f"heavy_run: couldn't look for a simulator that starts: {error}")
            try:
                looked = watch.look() if watch and code is None else []
            except LookupError as error:        # that's not the same as a quiet Mac
                looked = []
                say(f"heavy_run: couldn't look for a second user of Xcode: {error}")
            for what, gone in looked:
                seat_module().record(watch.folder, "queue", "somebody else used Xcode", who=what, stopped=gone)
                say(f"heavy_run: somebody else used Xcode: {what}. {'Stopped' if gone else 'Only reported'}")
            rows = []
            if strict and code is None:
                there = family.look()
                rows = [row for row in processes(needed) if row[0] in there]
            elif watched and code is None:
                rows = started_by(child.pid, processes(needed))
            no_seat = without_seat(rows) if strict else None
            why = (not_allowed(rows, exclusive) if watched else None) or no_seat
            if why:
                print(f"heavy_run: stopped, because {why}. Shut down the simulators it left on",
                      file=sys.stderr, flush=True)
                for number, *_ in rows:     # a script doesn't pass the signal on to what it started
                    try:
                        os.kill(number, signal.SIGTERM)
                    except OSError:
                        pass
                child.wait()
                return 75 if no_seat else 2     # 75: local_checks.py takes it for "couldn't run", not for broken code
    except KeyboardInterrupt:       # Ctrl-C reaches the command by itself
        child.terminate()
        child.wait()
        return 128 + signal.SIGINT
    finally:
        if family:
            family.leave()
    left = left_behind(family, folder) if strict else []
    if left:
        stop_all(left)
        say(f"heavy_run: stopped what the command left in the background, because {without_seat(left)}")
        return 75
    return code if code >= 0 else 128 - code


def it_is_over(args, code, seconds, most):
    """Write down how it went, and tell a builder when a test is too small for the queue."""
    if not args.asking:
        return
    with contextlib.suppress(Exception):        # the command's own result counts, whatever happens here
        args.asking.log("over", seconds=round(seconds, 1), code=code, highest=round(most, 1),
                        overloaded=code not in (0, None, OUT_OF_TIME) and most >= args.busy)
        room = room_module()
        if args.asking.on and code == 0 and seconds < room.TINY and not (args.exclusive or args.alone or FULL_CHECK in args.command):
            say(f"heavy_run: this took less than {room.TINY} seconds, so it's tiny. Run exactly this directly next time")


def not_named(args, from_door):
    """Why this command can't run with the seat, once the crew works this way (D-084)."""
    sys.path.insert(0, str(ROOT / "xcode_turn"))
    import allowed
    return allowed.refusal(args.profile, args.command) if allowed.counts(args.seat_dir, from_door) else None


def main(argv=None):
    from_door = False
    if "CREW_FENCED" in os.environ or "CREW_FROM_DOOR" in os.environ:       # not switched on yet (D-081)
        sys.path.insert(0, str(ROOT / "xcode_turn"))
        import door
        if door.fenced():
            return door.ask("heavy_run.py", sys.argv[1:] if argv is None else argv)
        from_door = door.follow_the_door()
    callers_path = os.environ.pop("CREW_CALLERS_PATH", None)
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("profile")
    parser.add_argument("--exclusive", action="store_true", help="it uses a simulator, the screen or the like")
    parser.add_argument("--alone", action="store_true", help="wait until nothing else heavy runs")
    parser.add_argument("--minutes", type=float, default=LONGEST, help=f"how long it may run, {LONGEST} without this")
    parser.add_argument("--xcode", action="store_true", help="it builds the app, or uses a simulator or the Mac app")
    parser.add_argument("--line", choices=("check", "fix", "screen"), default="screen", help="who goes first for Xcode")
    parser.add_argument("--review", action="store_true", help="it checks or tries a change for the Reviewer, so it goes first")
    parser.add_argument("--wait", action="store_true", help="a builder with nothing left to code: wait instead of \"not now\"")
    parser.add_argument("--ticket", help="the ticket that this is for")
    parser.add_argument("--feature", help="or the whole feature that is reviewed")
    parser.add_argument("--seat-dir", type=Path, default=SEAT_DIR, help=argparse.SUPPRESS)
    parser.add_argument("--seat-fd", type=int, help=argparse.SUPPRESS)
    parser.add_argument("--strict", action="store_true", help=argparse.SUPPRESS)       # from the door, see below
    parser.add_argument("--who", help=argparse.SUPPRESS)        # from local_checks.py, as the next two
    parser.add_argument("--carries-on", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--holds", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--slots-dir", type=Path, default=SLOTS_DIR, help=argparse.SUPPRESS)
    parser.add_argument("--busy", type=float, default=BUSY, help=argparse.SUPPRESS)
    parser.add_argument("--settle", type=float, default=SETTLE, help=argparse.SUPPRESS)
    parser.add_argument("command", nargs="+", help="put -- before the command")
    args = parser.parse_args(argv)
    if os.environ.get("CREW_CODEX") == "1" and (args.xcode or args.seat_fd is not None):
        parser.error("Codex cannot take the Xcode seat. Stop and tell the Builder")
    if args.xcode and args.seat_fd is not None:
        parser.error("--xcode asks for the seat, and --seat-fd brings it")      # it would wait for itself
    if args.xcode and not crewcontrol.on_a_mac():
        print("error: --xcode needs Xcode, and that runs only on a Mac", file=sys.stderr)
        return 2
    if not args.minutes > 0:
        parser.error("--minutes has to be more than 0")
    args.exclusive = args.exclusive or args.xcode
    try:
        profile = crewcontrol.load_profile(args.profile)
        if args.exclusive and not profile.repository:
            raise crewcontrol.PolicyError("--exclusive and --xcode need the repository in the profile")
    except crewcontrol.PolicyError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    if args.xcode and (args.ticket or args.feature or (args.seat_dir / "marks").exists()):
        import xcode_mark
        why = xcode_mark.outside(args.seat_dir, from_door) \
            or xcode_mark.refusal(args.profile, args.ticket, args.feature, args.seat_dir) \
            or not_named(args, from_door)
        if why:
            print(f"error: no seat for Xcode: {why}", file=sys.stderr)
            return 2
    given = given_seat(args)
    if given is False:
        print("error: that isn't the seat for Xcode", file=sys.stderr)
        return 75
    stopped = []
    for number in STOP:
        signal.signal(number, lambda number, _frame: stopped.append(number))
    try:
        held = take_turn(args, profile, stopped)
    except Exception as error:
        if type(error).__name__ == "NotNow":
            room = room_module()
            say(room.not_now(args.asking, error))
            return room.NOT_NOW
        if type(error).__name__ != "NotClean":
            raise
        say(f"heavy_run: not started, because {error}")
        return 75
    if held is None or stopped:     # held: kept until this ends
        return 128 + stopped[0]
    loads = []
    fenced = not args.xcode and not given and (args.seat_dir / "marks").exists()
    if fenced:      # env, because the fence takes a single word for a whole command line
        args.command = [str(ROOT / "xcode_turn" / "fence"), "/usr/bin/env", *([f"PATH={callers_path}"] if callers_path else []),
                        *args.command]
    seat = seat_module() if args.xcode else None
    try:
        watch = seat_module().Watch(args.seat_dir, []) if seat or given else None
    except seat_module().NotClean as error:
        say(f"heavy_run: not started, because {error}")
        return 75
    code, began = None, time.monotonic()
    quiet = None        # inside the fence nothing can start a simulator
    if not fenced and (args.exclusive or given or FULL_CHECK in args.command):
        quiet = tempfile.TemporaryDirectory(prefix="crew-starts-", ignore_cleanup_errors=True)
    try:
        code = run(args.command, stopped, loads, args.exclusive, watch,
                   not watch and (from_door or args.strict or (args.seat_dir / "on").exists()),
                   os.getppid() if from_door else None, args.seat_dir,
                   Starts(quiet.name, args.slots_dir, held[1]) if quiet else None, args.minutes)
    except OSError as error:
        print(f"error: can't run {args.command[0]} ({error.strerror})", file=sys.stderr)
        return 127
    finally:
        it_is_over(args, code, time.monotonic() - began, max(loads, default=0))
        if quiet:
            quiet.cleanup()
        if watch:
            watch.last_look()
        if seat:
            try:
                watch.note_previews()
                watch.note_started()
                seat.clean(args.seat_dir, say=lambda what: say(f"heavy_run: {what}"))
            except seat.NotClean as error:      # the next one looks again, and isn't let in before it's gone
                say(f"heavy_run: {error}")
            seat.record(args.seat_dir, "queue", "over", ticket=args.ticket, feature=args.feature)
    if fenced and code:
        say(f"{INSIDE_FENCE}, because it didn't ask for the seat. After \"sandbox_apply: Operation "
            "not permitted\", give Swift --disable-sandbox. What needs Xcode asks with --xcode --ticket <KEY>")
    most = max(loads, default=0)
    said = OVERLOADED if code not in (0, OUT_OF_TIME) and most >= args.busy else "heavy_run: done"
    print(f"{said} (highest load {most:.0f}, {CORES} cores)", file=sys.stderr, flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main())
