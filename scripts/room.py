#!/usr/bin/env python3
"""Is there room on this computer for one more test? heavy_run.py asks this before each run (D-100). Uses no AI.

    python3 scripts/room.py status
    python3 scripts/room.py on | off
    python3 scripts/room.py urgent <KEY> [--pr N]      goes first for 4 hours. Only one at a time
    python3 scripts/room.py urgent --none

The answer comes from what is running, who waits, and how busy the whole computer is, other programs included. A review waits
in line. A builder's run is told "not now" instead, so that it can go on coding, but only for so long. Everything here has an
end, and when something here is broken or missing, heavy_run.py falls back to its places alone.

It's off until somebody switches it on. Each answer is written down either way, without the command, a path or a secret.
"""

import argparse
import contextlib
import hashlib
import json
import math
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import heavy_run  # noqa: E402

NOT_NOW = 79            # the exit code. Free: sysexits.h ends at 78, and `timeout`, the shell and signals begin at 124
FULL = 3 * heavy_run.CORES      # load from which nothing new starts
A_START = heavy_run.CORES       # what a run that just began will add to the load. It takes a minute to show
PUT_OFF = 15 * 60       # seconds a builder is put off, at most. Then it waits in line like a review, ahead of who asked later
LOAD_WAIT = 10 * 60     # seconds that anybody else waits for the load, at most
IN_VAIN = 30 * 60       # for so long after somebody waited for the load in vain ...
SHORTLY = 2 * 60        # ... the others wait only this long for it. So does whoever holds a lock that others may wait for
APART = 60              # seconds between two starts while the load is too high ...
APART_WAIT = 3 * 60     # ... but nobody waits longer than this for that
TINY = 10               # seconds. A test that takes less needs no answer
URGENT = 4 * 60 * 60    # seconds until an urgent ticket is an ordinary one again
FORGOTTEN = 4 * 60 * 60     # seconds after which nobody comes back for a test that was put off
ASLEEP = 30             # seconds without a sign from somebody in the line. Then the next one may go
LOG, LOG_SIZE = "answers.jsonl", 4_000_000
BEGAN = "began"         # the folder with the time of the last start in each place. heavy_run.py writes it
SWITCH, PRESSING, VAIN = "room-on", "urgent.json", "waited-in-vain"
# Who goes first in a line. A step of a check that is under way comes before everybody, then whoever HOLDS the seat for Xcode
# or the app's lock, because others may wait for it. What is urgent or has waited for long is FIRST, a review NORMAL, and a
# builder that waits LATER.
UNDER_WAY, HOLDS, FIRST, NORMAL, LATER = 0, 1, 2, 3, 4


def is_on(folder):
    try:
        return (Path(folder) / SWITCH).exists()
    except OSError:         # before Python 3.13, a folder that can't be read is an error here
        return False


def load():
    """How busy the computer is, or None where nobody can tell."""
    return heavy_run.load()


def age(path):
    """Seconds since the file was touched, or None. One from the future, after the clock was changed, says nothing."""
    try:
        seconds = time.time() - path.stat().st_mtime
    except OSError:
        return None
    return max(0, seconds) if seconds > -5 else None


def starts(folder):
    """How long ago the last run began in each place of the queue."""
    return [one for one in map(age, (Path(folder) / BEGAN).glob("*")) if one is not None]


def expected(folder, now=None):
    """The load with what the newest runs will still add. The average shows only 63% of a new load after a minute, so without
    this several would start in the same quiet moment."""
    now = load() if now is None else now
    return None if now is None else now + sum(A_START * math.exp(-one / 60) for one in starts(folder))


def workspace(at=None):
    """The top folder of the git worktree that this was started in, or None."""
    try:
        here = Path(at or os.getcwd()).resolve()
    except OSError:
        return None
    return next((one for one in (here, *here.parents) if (one / ".git").exists() and one != Path.home()), None)


def cleaned(name):
    return re.sub(r"[^A-Za-z0-9._-]", "-", name)[:40]


def record(folder, **what):
    """One line in the log. It never stops a run."""
    path = Path(folder) / LOG
    line = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **what}
    with contextlib.suppress(OSError, ValueError, TypeError):
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and path.stat().st_size > LOG_SIZE:
            path.replace(path.with_suffix(".old.jsonl"))
        with open(path, "a", encoding="utf-8") as file:
            file.write(json.dumps(line) + "\n")


def pressing(folder):
    """The names that go first now: a ticket's workspace, and its reviews."""
    try:
        said = json.loads((Path(folder) / PRESSING).read_text(encoding="utf-8"))
        names, until = said["names"], float(said["until"])
        fine = isinstance(names, list) and all(isinstance(name, str) and name for name in names)
    except (OSError, ValueError, KeyError, TypeError):
        return []
    return names if fine and 0 < until - time.time() <= URGENT else []


def is_pressing(folder, *names):
    return any(name and (name.lower() == one or name.lower().startswith(one + "-")) for one in pressing(folder) for name in names)


class Line:
    """A place in a line, as a file that its owner keeps locked. So one of a run that was killed belongs to nobody. Call it to
    ask whether this is the first. Whoever has waited for PUT_OFF comes before everybody who asked later and holds no lock, so
    nobody waits for good. When the line itself is broken, everybody is first: the locks behind it still hold."""

    def __init__(self, folder, rank, asked, tell=None):
        self.folder, self.tell, self.broken = Path(folder), tell, False
        self.name, self.place = f"{rank}-{int(asked * 1000)}-{os.getpid()}-{time.monotonic_ns()}.wait", None

    @contextlib.contextmanager
    def looking(self):
        """Nobody sees a half-made place. Held for a moment only, so one who keeps it for longer is stuck."""
        self.folder.mkdir(parents=True, exist_ok=True)
        end = time.monotonic() + 5
        while not (lock := heavy_run.take(self.folder / "lock")):
            if time.monotonic() > end:
                raise TimeoutError("somebody keeps the line locked")
            time.sleep(0.02)
        with lock:
            yield

    def places(self):
        """Who waits, in order. Without those that gave no sign for a while: a stopped process keeps its lock."""
        def order(name):
            rank, asked = map(int, name.split("-")[:2])
            asked = min(asked / 1000, now)
            return (min(rank, FIRST) if now - asked >= PUT_OFF else rank, asked, name)

        now, living = time.time(), []
        for path in self.folder.glob("*-*-*-*.wait"):
            free = heavy_run.take(path)
            if free:
                path.unlink(missing_ok=True)
                free.close()
            elif path.name == self.name or (quiet := age(path)) is None or quiet < ASLEEP:
                living.append(path.name)
        return sorted(living, key=order)

    def __call__(self):
        if self.broken:
            return True
        try:
            with self.looking():
                if not self.place:
                    self.place = heavy_run.take(self.folder / self.name)
                os.utime(self.folder / self.name, (time.time(),) * 2)
                return self.places()[0] == self.name
        except Exception as error:      # whatever it is, a test must not wait for it
            self.broken = True
            if self.tell:
                self.tell(f"heavy_run: the line can't be used ({type(error).__name__}), so this goes on without it")
            return True

    def __enter__(self):
        return self

    def __exit__(self, *_):
        with contextlib.suppress(OSError):
            (self.folder / self.name).unlink(missing_ok=True)
        if self.place:
            self.place.close()
            self.place = None


def somebody_waits(folder):
    """Whether anybody is in this line."""
    line = Line(folder, LATER, time.time())
    with contextlib.suppress(Exception), line.looking():
        return bool(line.places())
    return False


def app_line(lock):
    """Where the runs wait that need what only one run of an app may use."""
    return Path(lock).with_suffix(".line")


class NotNow(Exception):
    """A builder's run was put off. Nothing was run."""


class Asking:
    """One run that asks. review: a check or a try of the Reviewer. wait: a builder with nothing left to code."""

    def __init__(self, folder, name=None, review=False, wait=False, ticket=None, carries_on=False, tell=None):
        """carries_on: a later step of a check that is under way. It made the load itself, so it doesn't wait for it."""
        self.folder, self.tell, self.carries_on = Path(folder), tell, carries_on
        where = None if name else workspace()
        self.who = cleaned(name or (where.name if where else "")) or None
        self.review = review or carries_on or (self.who or "").startswith("review-")
        self.urgent = is_pressing(folder, self.who, ticket)
        self.waits = wait or self.review or self.urgent
        self.began = self.asked = time.time()
        self.on = is_on(folder)     # now, because it may be switched while this runs
        self.run = f"{os.getpid()}-{time.time_ns() % 10 ** 9}"      # so that its lines in the log can be told apart
        self.apart = None           # since when it only waits for the last start to be a minute ago
        self.holds = False          # it has the seat for Xcode or the app's lock, so others may wait for it
        self.note, self.told, self.took_to_start = None, set(), None
        if not self.review:
            key = hashlib.sha256(str(where or name).encode()).hexdigest()[:16]
            self.note = self.folder / "put-off" / key
            self.asked = self.first_asked() or self.began

    def first_asked(self):
        """When this workspace was first told "not now", since its last run. None without such a time."""
        try:
            first = float(self.note.read_text())
        except (OSError, ValueError):
            return None
        return first if 0 <= self.began - first < FORGOTTEN else None

    @property
    def kind(self):
        return "review" if self.review else "builder"

    def waited(self):
        return max(0, time.time() - self.asked)

    def due(self):
        """Whether a builder was put off for long enough."""
        return self.waited() >= PUT_OFF

    def rank(self):
        if self.carries_on:
            return UNDER_WAY
        if self.holds:
            return HOLDS
        if self.urgent:
            return FIRST
        return NORMAL if self.review else LATER

    def too_busy(self):
        """Why the load keeps this from starting, or None."""
        now = load()
        soon = expected(self.folder, now)
        if self.carries_on or now is None:
            return None
        vain = self.folder / VAIN
        if now < FULL:
            with contextlib.suppress(OSError):
                vain.unlink(missing_ok=True)
        if soon < FULL:
            return None
        lately = age(vain)
        patience = LOAD_WAIT if self.review or self.urgent else PUT_OFF
        if self.holds or lately is not None and lately < IN_VAIN:
            patience = SHORTLY
        if self.waited() < patience:
            return f"the load is {now:.0f}, and nothing new starts above {FULL}" if now >= FULL else \
                f"another run has just begun, and the load is {now:.0f}"
        if any(one < APART for one in starts(self.folder)):
            self.apart = self.apart or time.time()
            if time.time() - self.apart < APART_WAIT:
                return "the load is too high, and another run has just begun"
        if now >= FULL:
            with contextlib.suppress(OSError):
                vain.touch()
        return None

    def say_once(self, what):
        if self.tell and what not in self.told:
            self.told.add(what)
            self.tell(what)

    def put_off(self, why):
        """Tell a builder "not now". Not without a note of when it first asked, or it could go on for good."""
        try:
            if self.asked == self.began:
                self.note.parent.mkdir(parents=True, exist_ok=True)
                self.note.write_text(repr(self.began))      # exact, or it could seem to lie in the future
            if self.first_asked() is None:
                raise ValueError
        except (OSError, ValueError):
            self.waits = True       # so it waits in line instead
            return
        raise NotNow(why)

    def may_be_put_off(self):
        return not (self.waits or self.holds or self.due())

    def before_the_locks(self, ways):
        """For a builder that needs the seat or the app's lock. It's put off before it has them, not with them in its hand.
        ways: [(what is taken now, as a question, and how to say it)]. Gives whether it may ask for them."""
        if self.review or self.urgent or self.due():
            return True
        why = next((words for closed, words in ways if closed()), None) or self.too_busy()
        if why and self.may_be_put_off():
            self.put_off(why)
        if why:
            self.say_once(f"Waiting: {why}")
        return not why

    def started(self, answer="go"):
        """It begins now."""
        self.took_to_start = round(self.waited())
        if self.note:
            with contextlib.suppress(OSError):
                self.note.unlink(missing_ok=True)
        self.log(answer)

    def log(self, answer, **more):
        now = load()
        record(self.folder, who=self.who, kind=self.kind, urgent=self.urgent, load=None if now is None else round(now, 1),
               answer=answer, waited=round(self.waited()) if self.took_to_start is None else self.took_to_start, on=self.on,
               carries_on=self.carries_on, run=self.run, **more)


def wait_for_the_load(asking, stopped):
    """Before a run takes the seat for Xcode or the app's lock, so that others can use them meanwhile. It already stands in
    the line for a place, where a builder sees that somebody is ahead."""
    try:
        if not asking.too_busy():
            return
        with Line(asking.folder / "line", asking.rank(), asking.asked, asking.tell) as line:
            def calm():
                line()
                why = asking.too_busy()
                if why:
                    asking.say_once(f"Waiting: {why}")
                return not why
            heavy_run.wait_for(calm, None, stopped)
    except Exception as error:
        asking.say_once(f"heavy_run: can't tell how busy this computer is ({type(error).__name__}), so this doesn't wait for it")


class Turn:
    """Asks for the places of heavy_run.py, once it's this run's turn and there's room. For heavy_run.wait_for."""

    def __init__(self, asking, place, line, calms_down=False):
        """calms_down: it runs alone, and waits for a calm computer itself."""
        self.asking, self.place, self.line, self.calms_down, self.broken = asking, place, line, calms_down, False

    def __call__(self):
        if self.broken:
            return self.place()
        try:
            why = None if self.line() else "somebody else is ahead in the line"
            why = why or (None if self.calms_down else self.asking.too_busy())
        except Exception as error:
            self.broken = True
            self.asking.say_once(f"heavy_run: can't tell whether there's room ({type(error).__name__}), so this only waits for a place")
            return self.place()
        if why:
            self.place.let_go()
        found = None if why else self.place()
        if not found and self.asking.may_be_put_off():
            self.place.let_go()
            self.asking.put_off(why or self.place.why or "the queue is full")
        if why and not found:
            self.asking.say_once(f"Waiting: {why}")
        return found


def not_now(asking, why):
    """The one line for a run that was put off."""
    at_last = time.strftime("%H:%M", time.localtime(asking.asked + PUT_OFF))
    return (f"heavy_run: not now, because {why}. Nothing was run, so no test has failed. Keep coding and ask again in a few "
            f"minutes. Nothing left to code? Add --wait. From {at_last} on, this is no longer put off")


def status(folder):
    folder, now = Path(folder), load()
    print(f"The gate for tests is {'on' if is_on(folder) else 'off'}.")
    print(f"Load: {'unknown' if now is None else f'{now:.0f}'}. Nothing new starts above {FULL}.")
    print(f"Running: {sum(map(heavy_run.taken, folder.glob('slot-*.lock')))}. "
          f"Somebody waits: {'yes' if (folder / 'line').exists() and somebody_waits(folder / 'line') else 'no'}.")
    print(f"Urgent: {', '.join(pressing(folder)) or 'nothing'}.")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--slots-dir", type=Path, default=heavy_run.SLOTS_DIR, help=argparse.SUPPRESS)
    commands = parser.add_subparsers(dest="what", required=True)
    commands.add_parser("status", help="whether it's on, how busy it is, and who goes first")
    commands.add_parser("on", help="tests ask for room from now on")
    commands.add_parser("off", help="only the places count again, as before")
    urgent = commands.add_parser("urgent", help="which ticket goes first, for 4 hours")
    urgent.add_argument("ticket", nargs="?", metavar="KEY")
    urgent.add_argument("--pr", type=int, help="its pull request, so that its reviews go first too")
    urgent.add_argument("--none", action="store_true", help="nothing is urgent any more")
    args = parser.parse_args(argv)
    folder = args.slots_dir
    try:
        folder.mkdir(parents=True, exist_ok=True)
        if args.what in ("on", "off"):
            before = is_on(folder)
            if args.what == "on":
                (folder / SWITCH).touch()
            else:
                (folder / SWITCH).unlink(missing_ok=True)
            if before != is_on(folder):
                record(folder, answer=f"switched {args.what}")
        elif args.what == "urgent":
            if bool(args.ticket) == args.none or args.none and args.pr:
                parser.error("give a ticket key, or --none")
            if args.ticket and not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*-\d+", args.ticket):
                parser.error("a ticket key looks like APP-12")
            if args.none:
                (folder / PRESSING).unlink(missing_ok=True)
            else:
                names = [args.ticket.lower()] + [f"review-{args.pr}"] * bool(args.pr)
                new = folder / f"{PRESSING}.{os.getpid()}"
                new.write_text(json.dumps({"names": names, "until": time.time() + URGENT - 1}), encoding="utf-8")
                new.replace(folder / PRESSING)
    except OSError as error:
        print(f"error: {folder} can't be written ({error.strerror})", file=sys.stderr)
        return 1
    return status(folder)


if __name__ == "__main__":
    sys.exit(main())
