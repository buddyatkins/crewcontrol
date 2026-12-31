#!/usr/bin/env python3
"""A turn in Xcode: pictures of a page, and trying it in a simulator, with the seat (D-081).

    turn.py start <settings.toml> [--line check|fix|screen] [--profile <profile> --ticket <KEY> | --feature <slug>]
                                                                waits for the seat, and prints the turn's number
    turn.py picture <turn> <file.swift> --device <name> [--preview <n>] [--variant <group>=<name>]
    turn.py try <turn> run [--device iphone|ipad|<simulator>] [-- <launch argument>...]     starts the app in a simulator
    turn.py try <turn> do "<command>"               such as "t 100 200" for a tap. Without one, it only looks
    turn.py try <turn> mac                          starts the Mac app
    turn.py try <turn> stop                         stops the app
    turn.py end <turn>
    turn.py state                                   whether a turn is going on, and how many wait
    turn.py remove-simulators                       deletes the simulators that turns and the short test made

`try run` takes `iphone` or `ipad` (any case; without `--device` it's `iphone`), a simulator's identifier, or its
exact name, when only one available simulator has that name. Which simulators `iphone` and `ipad` are stands in the
settings' second file, <settings>-turn.toml, each as an identifier or such a name:

    [simulators]
    iphone = "<identifier>"
    ipad = "<identifier>"

The table can be left out. Without a simulator that's certain, nothing is opened (D-111).

`picture` and `try run` use the last commit of the folder they are typed in, so commit first. It's brought into
the crew's one fixed copy of the app. Each picture is saved with its commit, device and time. The answer is
JSON, with where the picture is. A picture that isn't right is refused, but kept beside the others with Apple's answer.
Apple's previews make a simulator of their own for each kind of device. Those stay, switched off, because their first
start is slow and heavy.

A turn begins when the Mac is calm, or after 5 minutes at the latest. It chooses the app's scheme in Apple's service and
reads back that it's chosen. If that isn't possible, there is no turn. Before its first build it waits until Apple's
service has read the project. When the app has to be built from nothing, it's built first, and the simulator of the
previews starts after that. A first build that fails is tried once more, and the answer says so (`second_try`).

Two simulators never start at once, and each starts only on a calm Mac. It first waits up to 8 minutes for the other heavy
runs of the queue, and none begins until it has settled (D-092). If one is still going on after that, the answer says so
(`beside`). Those of the previews may stay on together. The one the app is tried in runs without the others: the turn
switches those off that it started itself, and no others.

One agent has the turn. Nobody gets anything out of it without its number. If somebody waits for the seat, it ends 10
minutes after the last request, or after 30 minutes. Its own waiting for other heavy work doesn't count there, but after
60 minutes in all it ends in any case. Without anybody waiting it ends 30 minutes after the last request. Begin again then.
"""

import argparse
import json
import os
import plistlib
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import tomllib
from contextlib import contextmanager, suppress
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "scripts")]
import allowed  # noqa: E402
import build_helper  # noqa: E402
import door  # noqa: E402
import heavy_run  # noqa: E402
import mac_processes  # noqa: E402
import seat  # noqa: E402
import xcode_mark  # noqa: E402
from helper_client import Helper, HelperError, SeatTaken  # noqa: E402

LONGEST, QUIET, FORGOTTEN = 30 * 60, 10 * 60, 30 * 60       # seconds. The first one without the turn's own waiting
OUTER = 60 * 60         # with all of it, when somebody waits for the seat
CONNECT, OPEN, DRAW, RUN = 60, 180, 240, 600                # seconds a request to Apple's service may take
CALM, PATIENCE = 20, 300        # the load to wait for before a turn and before heavy work from nothing, and the seconds for it
READY, IDLE, QUIET_FOR, AGAIN = 60, 0.3, 3, 10      # Apple's service has read the project when it uses less than this part of one
                        # processor for so many seconds. The limit is READY, and before a second try it's AGAIN at least
DERIVED = Path.home() / "Library/Developer/Xcode/DerivedData"
BEFORE_A_START = 600    # seconds that a simulator waits at most, for the queue and for a calm Mac together
PLACES = 2              # in the queue. The same as max_heavy_runs has always been
BUILD_FILES = re.compile(r"\.(xcconfig|plist|entitlements)$|\.xcodeproj/|/Package\.(swift|resolved)$")
KEEPER = [sys.executable, str(Path(__file__).resolve())]
STOP = (signal.SIGTERM, signal.SIGHUP, signal.SIGINT)
# The helper's own words, and nothing else in the message. Another address, perhaps:
SETTINGS_CHANGED = re.compile("the fixed copy's settings file isn't the one this was built with$")
GONE = re.compile(r"(no answer within \d+ seconds|the helper ended|Apple's connection ended)$")
WRONG_SCHEME = ("PreviewBlockedReason: Active scheme does not build this file", "Current scheme cannot be run")
IDENTIFIER = re.compile(r"[0-9a-f]{8}-([0-9a-f]{4}-){3}[0-9a-f]{12}|[0-9a-f]{8}-[0-9a-f]{16}", re.I)  # or a real device's
WORDS = ("iphone", "ipad")      # for `try run`: the simulator that the settings name under [simulators]
APPLES_ERROR = re.compile(r"(?m)^[|\s]*(\w+Error): *(.*)$")      # a line of its own, perhaps behind the bars of a nested one


class Refused(Exception):
    """The agent asked for something that isn't possible. The turn goes on. more: what else goes into the answer."""
    def __init__(self, why, **more):
        super().__init__(why)
        self.more = more


def load(path):
    """(the fixed copy, the [turn] table): the devices, and what the app's build settings have to say."""
    copy = build_helper.load(path)
    more = Path(path).with_name(Path(path).stem + "-turn.toml")
    try:
        table = tomllib.loads(more.read_text())
        turn = {"target": table["target"], "expected": dict(table["expected"]), "devices": dict(table["devices"]),
                "scheme": table.get("scheme", table["target"]),         # Xcode names an app's own scheme after its target
                "simulators": dict(table.get("simulators", {}))}
    except (OSError, tomllib.TOMLDecodeError, KeyError, TypeError, ValueError) as error:
        raise build_helper.SettingsError(f"{more} needs target, [expected] and [devices] ({error})") from error
    if not turn["expected"]:
        raise build_helper.SettingsError(f"{more}: [expected] can't be empty")
    if any(word not in WORDS or not isinstance(one, str) or not one for word, one in turn["simulators"].items()):
        raise build_helper.SettingsError(f"{more}: [simulators] takes only {' and '.join(WORDS)}, each with an identifier or a name")
    return copy, turn


def git(folder, *command):
    """No hooks, no helpers of the folder's own."""
    done = subprocess.run(["git", "-C", str(folder), "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
                           *command], capture_output=True, text=True)
    if done.returncode:
        raise Refused(f"git {command[0]} didn't work: {done.stderr.strip()}")
    return done.stdout.strip()


def messages(data):
    """Every "message" in an answer of Apple's service, however deep."""
    if isinstance(data, dict):
        own = data.get("message")
        return [own] * (isinstance(own, str) and bool(own)) + [one for value in data.values() for one in messages(value)]
    return [one for value in data for one in messages(value)] if isinstance(data, list) else []


# why was it refused?

def apples_words(why):
    """What Apple's service says in a refusal, without what it's wrapped in. Nothing when it isn't in its usual form."""
    text = re.sub(r"^\w+: (?=\{)", "", why)      # the helper puts the tool's name before it
    with suppress(ValueError, LookupError, TypeError):
        text = json.JSONDecoder().raw_decode(text)[0]["data"]
    return text if isinstance(text, str) else ""


def apples_errors(why):
    """[(kind, what it says)] for each error that Apple's service names in a refusal, the outermost first. A compiler's
    message or a line of the app can have any words in it, so only the kinds count, and only where Apple puts them."""
    return APPLES_ERROR.findall(apples_words(why))


def reasons(why):
    """What a refusal means for whoever asked, as far as it's certain. Only a build of the whole app counts as a failed
    build: a page that Apple's service can't rewrite for a preview is `CompileDylibError`, and says nothing about others."""
    found = apples_errors(why)
    said = {"build_failed": any(kind == "SchemeBuildError" and text.startswith("Failed to build the scheme") for kind, text in found),
            "file_not_found": bool(found) and found[0][0] == "SourceFileNotFoundInProjectError",
            "wrong_scheme": apples_words(why).startswith(WRONG_SCHEME),
            "wrong_app": bool(SETTINGS_CHANGED.match(why))}
    return {name: True for name, so in said.items() if so}


# is it ready to be built?

def build_files(project):
    """Xcode's folder with the build files of this project, or None."""
    for info in DERIVED.glob("*/info.plist"):
        with suppress(OSError, KeyError, TypeError, plistlib.InvalidFileException):
            if Path(plistlib.loads(info.read_bytes())["WorkspacePath"]) == Path(project):
                return info.parent
    return None


def packages_missing(project):
    """The packages the project names that aren't there yet, or only in another version. Nothing when it names none."""
    try:
        pins = json.loads((Path(project) / "project.xcworkspace/xcshareddata/swiftpm/Package.resolved").read_text())["pins"]
        wanted = {pin["identity"]: (pin.get("state") or {}).get("revision") for pin in pins
                  if pin.get("kind", "remoteSourceControl") != "registry"}
    except (OSError, ValueError, LookupError, TypeError):
        return set()
    packages, there = (build_files(project) or Path("/nowhere")) / "SourcePackages", set()
    with suppress(OSError, ValueError, LookupError, TypeError):
        for one in json.loads((packages / "workspace-state.json").read_text())["object"]["dependencies"]:
            name = one["packageRef"]["identity"]
            has = ((one.get("state") or {}).get("checkoutState") or {}).get("revision")
            other = has and wanted.get(name) and has != wanted[name]
            if not other and (packages / "checkouts" / one["subpath"] / "Package.swift").is_file():
                there.add(name)
    return set(wanted) - there


# which device was it?

def this_mac():
    """(every number, every name of this Mac's model, its macOS version), as Apple's programs may call it."""
    def said(*command):
        return subprocess.run(command, capture_output=True, text=True, timeout=30).stdout
    try:
        found = json.loads(said("/usr/sbin/system_profiler", "SPHardwareDataType", "-json"))["SPHardwareDataType"][0]
        version = said("/usr/bin/sw_vers", "-productVersion").strip()
    except (OSError, ValueError, LookupError, TypeError, subprocess.TimeoutExpired):
        return set(), set(), None
    return ({found[name] for name in ("provisioning_UDID", "platform_UUID") if found.get(name)},
            {"My Mac", *(found[name] for name in ("machine_name", "machine_model") if found.get(name))}, version)


def is_it(drawn, wanted, others=()):
    """Whether Apple's service means the wanted device with this. Everything that was asked for has to be exactly so. Only
    the word for the platform may differ, because Apple's own description has it wrong, and only when the device is
    certain without it: the exact model and system, or this very Mac. others: words that are another device's here."""
    if any(drawn.get(name) != value for name, value in wanted.items() if name != "platformName"):
        return False
    word = drawn.get("platformName")
    if word == wanted.get("platformName", word):
        return True
    if word in others:          # such as an iPad app on this Mac
        return False
    if wanted.get("deviceModelName"):
        return bool(wanted.get("systemVersion"))
    numbers, models, version = this_mac()
    return drawn.get("identifier") in numbers or (
        bool(version) and drawn.get("deviceModelName") in models and drawn.get("systemVersion") == version)


# outside the fence: the program that keeps the turn

class Ending(threading.Event):
    """An event that the queue's own waiting understands too."""
    def __bool__(self):
        return self.is_set()


class Turn:
    def __init__(self, copy, table, folders=None):
        self.copy, self.table, self.folders = copy, table, folders
        self.number, self.helper, self.watch = secrets.token_hex(8), None, None
        self.device, self.checked, self.ending = None, None, Ending()
        self.chosen = None      # the device Apple's service builds for, as far as we know
        self.working = threading.Lock()     # one request at a time, but it can always be ended
        self.started = self.last = time.monotonic()
        self.pictures = copy.folder / "pictures" / datetime.now().strftime("%Y-%m-%d-%H%M%S")
        self.count, self.lost = 0, False
        self.places = []        # the devices Apple's service offered with its last answer
        self.gap = 0            # seconds, the longest between two looks of the watch
        self.tried_again = False
        self.simulators = {}    # {name: number} of those the app was tried in
        self.stood, self.stands = 0, None       # seconds of its age that it waited, and since when it's waiting now
        self.coming, self.starting, self.beside = None, None, False      # a start that may begin now, one that hasn't settled, and whether one wasn't alone
        self.builds, self.waited = 0, 0         # what heavy() did, and the seconds this turn waited before heavy work

    def log(self, what, **more):
        with open(self.copy.folder / "turns.jsonl", "a") as file:
            file.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), "by": "turn", "what": what,
                                   **more}) + "\n")

    def begin(self, line, stopped, tell, **whose):
        """Wait for the seat, make sure nothing is left of the turn before, and connect. False when stopped."""
        def take():
            why = build_helper.problem(self.copy)
            if why:
                raise Refused(f"{why}, so Xcode stays closed. The Project Manager brings this to the Product Owner, who asks "
                              "the owner")
            try:
                return Helper(self.copy.helper)
            except SeatTaken:
                return None
        asked = time.monotonic()
        self.helper = seat.wait_for(self.copy.folder, line, take, stopped, tell)
        if not self.helper:
            return False
        self.started = self.last = time.monotonic()
        seat.clean(self.copy.folder, self.folders, tell, needs_service=True)
        self.watch = seat.Watch(self.copy.folder, [os.getpid()], self.folders, knows=True)
        threading.Thread(target=self.keep_looking, daemon=True).start()
        self.log("started", waited=line, seconds=round(self.started - asked, 1), **whose)
        if os.getloadavg()[0] >= CALM:
            tell(f"Waiting until the Mac is calm, at most {PATIENCE // 60} minutes")
        self.until_calm("before the turn", stopped)
        if stopped:
            return False
        self.started = self.last = time.monotonic()
        self.stood = 0
        self.apple(lambda: self.helper.ask("connect", CONNECT))
        self.apple(lambda: self.helper.ask("open", OPEN))
        self.until_ready("before the scheme is chosen", stopped=stopped)     # the packages bring schemes of their own
        if stopped:
            return False
        self.choose_scheme()
        return True

    def keep_looking(self):
        seat.hurry()
        last = looked = time.monotonic()        # looked: when it last saw something. An empty answer is no look
        while not self.ending.wait(max(0, last + seat.EVERY - time.monotonic())) and self.helper.process.poll() is None:
            now = time.monotonic()
            last = now
            try:
                for what, gone in self.watch.look():
                    self.log("somebody else used Xcode", who=what, stopped=gone)
            except Exception as error:      # it has to go on looking, whatever happens
                self.log("couldn't look", why=str(error))
                self.gap = max(self.gap, now - looked)
                continue
            if now - looked > max(self.gap, 2 * seat.EVERY):    # also written at once, for a turn that is killed
                self.log("a long gap between two looks", longest_gap=round(now - looked, 2))
            self.gap, looked = max(self.gap, now - looked), now

    @contextmanager
    def standing(self):
        """While the turn waits for other heavy work. That doesn't count as its own time."""
        self.stands = time.monotonic()
        try:
            yield
        finally:
            self.stood += time.monotonic() - self.stands
            self.stands = None

    def until_calm(self, what, stopped=(), at_most=None):
        """Wait until the load is low, so one heavy thing doesn't come on top of another. Never for longer than PATIENCE."""
        at_most = PATIENCE if at_most is None else min(PATIENCE, at_most)
        started = time.monotonic()
        with self.standing():
            while (load := os.getloadavg()[0]) >= CALM and time.monotonic() - started < at_most and not stopped:
                if self.ending.wait(1):
                    break
        seconds = round(time.monotonic() - started, 1)
        self.waited += seconds
        self.log("waited for a calm Mac", when=what, seconds=seconds, load=round(load, 1))

    def apple(self, work):
        """Work of Apple's service. A simulator that comes on meanwhile, or right after, is this turn's own."""
        self.watch.open = float("inf")
        try:
            return work()
        finally:
            self.watch.open = time.monotonic() + seat.AFTERWARDS

    def heavy(self, work):
        """The same, with a place in the queue, so kit and server checks can go on beside a turn that only thinks."""
        self.builds += 1
        start, self.coming, done = self.coming, None, threading.Event()
        try:
            if start and start.late:        # it has waited long enough, so it goes on, with a place or without
                place = heavy_run.take_slot(heavy_run.SLOTS_DIR, PLACES)
            else:
                free = heavy_run.Place(heavy_run.SLOTS_DIR, PLACES, gate=not self.starting,
                                       tell=lambda what: self.log("the queue", said=what))
                with self.standing():
                    place = heavy_run.wait_for(free, None, self.ending)
                if not place:
                    raise Refused("the turn was ended")
                place = place[0]
        except BaseException:
            if start:
                self.settled(start)
            raise
        if start:
            threading.Thread(target=self.until_settled, args=(start, done), daemon=True, name="until settled").start()
        try:
            started = time.monotonic()
            return self.apple(work), round(time.monotonic() - started, 2)
        finally:
            done.set()
            if place:
                place.close()

    def alone(self):
        """Before a simulator starts: wait until no other heavy run is left, and let none begin until it has settled."""
        start = heavy_run.Start(heavy_run.SLOTS_DIR)
        with self.standing():
            while not start.ready() and not self.ending.wait(1):
                pass
        seconds = round(start.waited, 1)
        self.waited += seconds
        self.beside = self.beside or start.late
        self.log("waited for other heavy runs", when="before a simulator starts", seconds=seconds, still_there=start.late)
        if not self.ending:
            self.until_calm("before a simulator starts", at_most=BEFORE_A_START - seconds)
        if self.ending:
            start.drop()
            raise Refused("the turn was ended")
        self.coming = self.starting = start

    def until_settled(self, start, done):
        """Beside the request, so that a picture is answered at once and others still wait."""
        with suppress(Exception):       # whatever happens, the others may go on in the end
            while not self.ending.wait(seat.EVERY) and not start.over(not done.is_set()):
                pass
        self.settled(start)
        if not self.ending:         # the turn's last line comes from its end
            self.log("a simulator has settled", came_on=bool(start.came),
                     seconds=round(time.monotonic() - start.went, 1))

    def settled(self, start):
        if self.starting is start:
            self.starting = None
        start.drop()

    # the copy

    def bring(self, folder):
        """The last commit of the agent's folder, in the fixed copy."""
        folder, copy = Path(folder), self.copy.copy
        if folder.resolve() == copy:
            raise Refused("type this in your own folder, not in the fixed copy")
        if git(folder, "status", "--porcelain"):
            raise Refused("commit first: a picture always belongs to a commit")
        commit = git(folder, "rev-parse", "HEAD")
        before = git(copy, "rev-parse", "HEAD")
        if commit != before or git(copy, "status", "--porcelain"):
            git(copy, "-c", "protocol.file.allow=always", "fetch", "-q", "--no-tags", "--no-write-fetch-head", str(folder), "HEAD")
            git(copy, "merge-base", before, commit)     # another app has no commit in common
            git(copy, "checkout", "-q", "--force", "--detach", commit)
            git(copy, "clean", "-fdq")      # what git ignores stays: the copy's own settings, and its build files
        changed = git(copy, "diff", "--name-only", self.checked, commit).splitlines() if self.checked else ["everything"]
        if not self.checked or any(BUILD_FILES.search(f"/{path}") for path in changed):
            if not self.until_ready("before the build settings are asked for"):
                raise Refused("the turn was ended" if self.ending else "Apple's service is still reading the project, so the build "
                              "settings can't be asked for now, and nothing is drawn. Ask again in a minute")
            self.check_identity()
            self.choose_scheme()        # a project that changed is read again
        self.checked = commit
        return commit

    def check_identity(self):
        """What the app would really be built as. The helper only checks the settings file's own text. Only while Apple's
        service has nothing to do: this fetches the app's packages too, and two at once break each other's."""
        done = subprocess.run([*seat.XCRUN, "xcodebuild", "-showBuildSettings", "-json", "-project",
                               str(self.copy.project_path), "-target", self.table["target"]],
                              capture_output=True, text=True, timeout=180, cwd=self.copy.copy)
        try:
            found = json.loads(done.stdout)[0]["buildSettings"]
        except (ValueError, LookupError, TypeError):
            raise Refused(f"the build settings can't be read, so nothing is drawn: {done.stderr.strip()[-500:]}") from None
        for name, value in self.table["expected"].items():
            if found.get(name) != value:
                raise Refused(f"the copy would be built with {name} = {found.get(name)}, not {value}. Nothing is drawn",
                              wrong_app=True)

    # the requests

    def keep(self, name, source, **facts):
        """Save a picture with what it shows. Nothing is ever overwritten."""
        self.pictures.mkdir(parents=True, exist_ok=True)
        self.count += 1
        path = self.pictures / f"{self.count:03}-{re.sub(r'[^A-Za-z0-9]+', '-', name).strip('-')}{Path(source).suffix}"
        shutil.copyfile(source, path)
        facts = {"picture": str(path), **facts, "time": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        path.with_suffix(".json").write_text(json.dumps(facts, indent=2) + "\n")
        return facts

    def choose_scheme(self):
        """Switch Apple's service to the app's scheme, and read back that it's chosen. The fixed copy has no saved choice, so
        the service picks one by itself, and with one of a package's no page can be drawn. Refused when it can't be."""
        wanted, project = self.table["scheme"], Path(self.copy.project).stem

        def look():
            """(the whole answer, the app's own scheme in it)"""
            said = self.helper.tool("XcodeListSchemes", 60)
            self.log("the list of schemes", answer=json.dumps(said)[:4000])
            found = [one for one in said.get("schemes") or [] if one.get("name") == wanted]
            # A package can have one with the same name. Apple's service writes "X project" for the project's own (2026-12-26).
            found = [one for one in found if (len(found) == 1 and not one.get("containerName"))
                     or one.get("containerName") in (project, f"{project} project", f"{project}.xcodeproj")]
            return said, found[0] if len(found) == 1 else {}
        try:
            said, mine = look()
            was = said.get("activeSchemeName")
            if mine.get("isActive") is not True and (mine or said.get("truncated")):
                name = mine.get("disambiguatedName") or wanted
                self.apple(lambda: self.helper.tool("XcodeSwitchScheme", 60, schemeName=name))
                self.chosen = None      # it may have switched the device too
                said, mine = look()
        except HelperError as error:
            if GONE.match(str(error)) or reasons(str(error)):
                raise
            self.log("couldn't choose the scheme", wanted=wanted, why=str(error))
            raise Refused(f"the app's scheme {wanted} can't be chosen: {error}", wrong_scheme=True) from None
        there = [one.get("disambiguatedName") or one.get("name") for one in said.get("schemes") or []]
        good = mine.get("isActive") is True
        self.log("chose the scheme" if good else "couldn't choose the scheme", wanted=wanted, was=was,
                 now=said.get("activeSchemeName"), there=there)
        if not good:
            raise Refused(f"the app's scheme {wanted} can't be chosen. Apple's service has {said.get('activeSchemeName')} chosen, "
                          f"and offers {', '.join(map(str, there)) or 'none'}", wrong_scheme=True)

    def choose(self, wanted):
        """Switch Apple's service to the device first. It builds for the one that is switched on, whichever a picture asks
        for. Without a fitting one, the picture is tried all the same: it's checked afterwards what it was drawn on."""
        name = wanted.get("deviceModelName") or "My Mac"
        if name == self.chosen:
            return
        try:
            places = self.helper.tool("XcodeListRunDestinations", 60).get("destinations") or []
            titles = [place.get("displayTitle") or "" for place in places]
            title = next((one for fits in (lambda one: one == name, lambda one: one.startswith(f"{name} ("))
                          for one in titles if fits(one)), None)
            if title:
                self.apple(lambda: self.helper.tool("XcodeSwitchRunDestination", 60, displayTitle=title))
                self.chosen = name
            self.log("chose the device", wanted=name, chose=title, there=titles)
        except HelperError as error:
            if GONE.match(str(error)):
                raise
            self.log("couldn't choose the device", wanted=name, why=str(error))

    def until_ready(self, when, at_least=0, stopped=()):
        """Wait until Apple's service has read the project, and say whether it has. It has no answer for that, and a
        build before then fails with "operation in progress". What shows it: the packages are there, and the service and
        what it started have nothing to do."""
        def used():
            table = heavy_run.processes(heavy_run.needed)
            rows = [row for one in table if one[2] == seat.SERVICE for row in heavy_run.started_by(one[0], table)]
            return {row[0]: mac_processes.work_of(row[0]) or 0 for row in rows}
        started = last = time.monotonic()
        before, quiet, missing = used(), 0, set()
        while time.monotonic() - started < READY and not stopped and not self.ending.wait(1):
            now, there, missing = time.monotonic(), used(), packages_missing(self.copy.project_path)
            busy = sum(max(0, seconds - before.get(number, 0)) for number, seconds in there.items()) / (now - last)
            quiet = 0 if missing or busy >= IDLE else quiet + now - last
            before, last = there, now
            if quiet >= QUIET_FOR and now - started >= at_least:
                break
        ready = quiet >= QUIET_FOR
        self.log("waited for Apple's service to be ready", when=when, seconds=round(time.monotonic() - started, 1),
                 missing=sorted(missing), ready=ready)
        return ready

    def make_room(self, preview=None, app=None):
        """Before a simulator is used: the previews' own for this model, or the one with this name for trying the app. The
        app's runs alone, because three at once were too much for this Mac. Only what this turn provably started is
        switched off, and nothing while Xcode or the Simulator app is open. One that has to start waits until it's alone."""
        self.watch.note_previews()
        table = heavy_run.processes(heavy_run.needed)
        on, drawn = seat.devices(table), seat.previews(table)
        mine = set(seat.noted(self.copy.folder).get("previews", []))
        tried = on & set(self.simulators.values()) - self.watch.before - {self.simulators.get(app)}
        others = [] if seat.somebody_looks(table) else [sorted(tried), sorted(drawn & mine) if app else []]
        if any(others):
            if tried:
                self.stop_app()
            seat.switch_off(*others)
            table = heavy_run.processes(heavy_run.needed)
            still = sorted((seat.devices(table) & tried) | (seat.previews(table) & set(others[1])))
            self.log("switched simulators off", which=[*others[0], *others[1]], still_on=still)
        there = self.simulators.get(app) in on if app else any(seat.preview_name(one) == preview for one in drawn)
        if not there:
            self.alone()

    def get_ready(self, wanted):
        """Before the turn's first build: Apple's service has to be ready. When nothing is built yet, the app is built before
        a simulator starts, because both at once are the heaviest there is. Says why that build failed, if it did, or that
        it isn't certain."""
        if self.builds:
            return None
        self.until_ready("before the first build of a turn")
        built = (build_files(self.copy.project_path) or Path("/nowhere")) / "Build/Products"
        if not wanted.get("deviceModelName") or built.exists():
            return None
        self.until_calm("before a build from nothing")
        if self.ending:
            raise Refused("the turn was ended")
        why = None

        def build():
            self.log("asked for the build from nothing")        # the short test stops a turn after this
            return self.helper.tool("BuildProject", RUN)
        try:
            said, seconds = self.heavy(build)
            self.log("built from nothing, before the simulator", seconds=seconds, said=said)
            result = str(said.get("buildResult")).lower()
            if said.get("errors") or "fail" in result:
                why = json.dumps(said)[:1000]
            elif "built successfully" not in result:
                why = f"not certain whether it worked: {json.dumps(said)[:1000]}"
        except HelperError as error:
            if GONE.match(str(error)):
                raise
            why = str(error)
        if self.ending:
            raise Refused("the turn was ended")
        if why:         # what comes now is the second try, and says for itself whether the app can be built
            self.until_ready("before the second try", AGAIN)
            self.tried_again = True
            self.log("a second try of the first build", why=why)
        return why

    def with_second_try(self, todo):
        """todo(), and once more when it was the turn's first build and the app couldn't be built: after a project was opened
        from nothing, Apple's service may begin before it has read it all. The answer says that there were two."""
        first = not self.builds
        try:
            return todo()
        except (Refused, HelperError) as error:
            more = getattr(error, "more", None) or reasons(str(error))
            if not first or self.tried_again or not more.get("build_failed") or self.ending:
                raise
            why = str(error)
        self.tried_again = True
        self.log("a second try of the first build", why=why, kept=more.get("kept"))
        self.until_ready("before the second try", AGAIN)
        self.until_calm("before the second try")
        try:
            return {**todo(), "second_try": why}
        except Refused as error:
            error.more["second_try"] = why
            raise
        except HelperError as error:
            if GONE.match(str(error)):
                raise
            raise Refused(str(error), **reasons(str(error)), second_try=why) from None

    def not_right(self, why, name, said, source=None):
        """The refusal for a picture that isn't the wanted one. It's kept with Apple's whole answer, for whoever looks into it."""
        self.pictures.mkdir(parents=True, exist_ok=True)
        self.count += 1
        kept = self.pictures / f"{self.count:03}-refused-{re.sub(r'[^A-Za-z0-9]+', '-', name).strip('-')}.json"
        facts = {"refused": why, "apple": said, "time": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        if source and Path(source).is_file():
            facts["refused_picture"] = str(kept.with_suffix(Path(source).suffix))
            shutil.copyfile(source, facts["refused_picture"])
        kept.write_text(json.dumps(facts, indent=2) + "\n")
        return Refused(why, kept=str(kept))

    def not_drawn(self, why, name, said, errors=None):
        """The refusal for a picture that didn't come, with what the build log says. The log is kept with the pictures.
        errors: Apple's own words, when why has more than those."""
        if self.ending:
            return Refused(why)
        more = {**reasons(why if errors is None else errors), **self.not_right(why, name, said).more}
        try:
            log = self.helper.tool("GetBuildLog", 60, severity="error")
        except HelperError as error:
            return Refused(f"{why}. The build log can't be read: {error}", **more)
        self.pictures.mkdir(parents=True, exist_ok=True)
        self.count += 1
        kept = self.pictures / f"{self.count:03}-build-log.json"
        kept.write_text(json.dumps(log, indent=2) + "\n")
        whole, text = log.get("fullLogPath"), ""
        if isinstance(whole, str) and Path(whole).is_file():
            text = Path(whole).read_text(errors="replace")
            kept.with_suffix(".txt").write_text(text)
        errors = list(dict.fromkeys([*messages(log), *re.findall(r"(?m)^.*(?:error:|must be enabled).*$", text)]))[:20]
        more |= {"build_errors": errors, "build_log": str(kept)}
        return Refused(f"{why}. The build log says: {'; '.join(errors) or 'no error'}", **more)

    def picture(self, folder, file, device, preview=0, variants=None):
        wanted = self.table["devices"].get(device)
        if wanted is None:
            raise Refused(f"the devices are {', '.join(self.table['devices'])}")
        commit, name = self.bring(folder), f"{Path(file).stem}-{device}"
        others = {one.get("platformName") for one in self.table["devices"].values()} - {wanted.get("platformName"), None}
        fitting = [place for place in self.places if is_it(place, wanted, others)]
        asked = wanted      # by its number only when Apple's service offered it under another word
        if fitting and not any(place.get("platformName") == wanted.get("platformName") for place in fitting):
            asked = {"identifier": fitting[0]["identifier"]}
        given = {"sourceFilePath": file, "previewDefinitionIndexInFile": preview, "preferredRenderDestination": asked,
                 "timeout": DRAW - 20}      # its own patience is 120 seconds, too short for a first build
        if variants:
            given["previewVariantOverrides"] = variants
        self.choose(wanted)
        failed = self.get_ready(wanted)
        if wanted.get("deviceModelName"):
            self.make_room(preview=wanted["deviceModelName"])
        try:
            said, seconds = self.heavy(lambda: self.helper.tool("RenderPreview", DRAW, **given))
        except HelperError as error:
            if GONE.match(str(error)):
                raise
            raise self.not_drawn(str(error), name, str(error)) from None
        offered = (said.get("supportedOverrides") or {}).get("renderDestinations")
        self.places = [place for place in offered if isinstance(place, dict) and place.get("identifier")] \
            if isinstance(offered, list) else self.places
        errors = "\n".join(str(error.get("message", "")) for error in said.get("errors") or [])
        source, drawn = (said.get("snapshot") or {}).get("path"), said.get("renderedDestination") or {}
        if not source or not Path(source).is_file():
            raise self.not_drawn(f"no picture came: {errors or json.dumps(said)[:500]}", name, said, errors)
        if not is_it(drawn, wanted, others):    # Apple's service picks another by itself when it can't use the one asked for
            raise self.not_right(f"it was drawn on {json.dumps(drawn)}, not on {device}", name, said, source)
        word = drawn.get("platformName")
        other = {"other_word": word} if word != wanted.get("platformName", word) else {}
        other |= {"second_try": failed} if failed else {}
        return self.keep(name, source, commit=commit, device=device, drawn_on=drawn, **other,
                         preview=said.get("displayName"), variants=variants or {}, seconds=seconds, errors=errors)

    def simulator(self, asked):
        """(identifier, name) of the one simulator that `try run` was asked for. Refused when that isn't certain, because
        Apple's service opens one of its own choice for a word such as "iPhone"."""
        word = asked.lower() if asked.lower() in WORDS else None
        wanted = self.table["simulators"].get(word) if word else asked
        if not word and IDENTIFIER.fullmatch(asked):
            return asked, asked
        try:
            done = subprocess.run([*seat.XCRUN, "simctl", "list", "devices", "available", "--json"], capture_output=True,
                                  text=True, timeout=60)
            there = [(one["udid"], one["name"], system.split(".")[-1])
                     for system, group in json.loads(done.stdout)["devices"].items() for one in group]
        except (OSError, subprocess.TimeoutExpired, ValueError, LookupError, TypeError, AttributeError):
            raise Refused("the simulators can't be listed, so none is opened. Ask again in a minute") from None
        found = [one for one in there if wanted and (one[0].lower() == wanted.lower() or one[1] == wanted)]
        if len(found) == 1:
            return found[0][:2]
        if word and not wanted:
            why = f"no simulator is set for {word} under [simulators] in the settings"
        else:
            why = f"{'several simulators are' if found else 'no available simulator is'} called {wanted}"
            why += f", which the settings have for {word}" if word else ""
        usable = [*sorted(self.table["simulators"]), *(f"{udid} ({name}, {system})" for udid, name, system in found or there)]
        raise Refused(f"{why}, so none is opened. --device can be: {'; '.join(usable) or 'nothing, there is no simulator'}")

    def run_app(self, folder, device, arguments):
        """The session's name is new each time: Apple's service refuses one that was used shortly before."""
        device, name = self.simulator(device)       # first, so a refusal leaves the app that runs alone
        commit = self.bring(folder)
        self.stop_app()
        failed = None
        if not self.builds:
            self.choose({"deviceModelName": name})
            failed = self.get_ready({"deviceModelName": name})
        self.make_room(app=device)
        self.chosen = None      # it may switch to that simulator
        said, start = self.heavy(lambda: self.helper.tool("DeviceInteractionStartWorkspaceSession", RUN,
                                                          sessionIdentifier=f"Crew Try {secrets.token_hex(4)}", deviceIdentifier=device))
        self.device = said["interactionSessionKey"]
        if said.get("deviceUUID"):
            self.simulators[device] = said["deviceUUID"]
        _, seconds = self.heavy(lambda: self.helper.tool("DeviceInteractionInstallAndRun", RUN, commandLineArguments=arguments,
                                                         interactionSessionKey=self.device))
        return {"simulator": said.get("deviceUUID"), "commit": commit, "seconds": round(start + seconds, 2),
                **self.interact(None), **({"second_try": failed} if failed else {})}

    def interact(self, command):
        if not self.device:
            raise Refused("start the app first, with: try <turn> run")
        given = {"interactionCommand": command} if command else {}
        started = time.monotonic()
        said = self.apple(lambda: self.helper.tool("DeviceInteractionSynthesize", 90, interactSessionKey=self.device, **given))
        facts = {"did": command, "app": said.get("applicationState"), "commit": self.checked,
                 "seconds": round(time.monotonic() - started, 2)}
        elements = said.get("hierarchyPath")
        if not said.get("screenshotPath"):
            raise Refused(f"no picture came: {json.dumps(said)[:500]}")
        facts = self.keep("try", said["screenshotPath"], **facts)
        if elements and Path(elements).is_file():
            kept = Path(facts["picture"]).with_suffix(".elements.txt")
            shutil.copyfile(elements, kept)
            facts["elements"] = str(kept)
        return facts

    def run_mac(self, folder):
        commit = self.bring(folder)
        self.stop_app()
        places = self.helper.tool("XcodeListRunDestinations", 60)
        mac = next((place["displayTitle"] for place in places.get("destinations", [])
                    if place.get("displayTitle") == "My Mac"), None)     # not the iPad app on this Mac
        if not mac:
            raise Refused("this app has no Mac version here")
        self.helper.tool("XcodeSwitchRunDestination", 60, displayTitle=mac)
        self.chosen = "My Mac"
        self.get_ready({})
        said, seconds = self.heavy(lambda: self.helper.tool("RunProject", RUN))
        return {"commit": commit, "seconds": seconds, "said": said}

    def stop_app(self):
        if self.device:
            self.apple(lambda: self.helper.tool("DeviceInteractionEndSession", 60, interactionSessionKey=self.device))
            self.device = None
        with suppress(HelperError):         # it's an error when no app runs
            self.helper.tool("StopProject", 60)

    def answer(self, request):
        what, given = request.get("do"), request.get("given") or {}
        if request.get("turn") != self.number:
            raise Refused("somebody else has the turn. Start your own, and it waits for its place in the line")
        if what == "end":
            self.interrupt()
            return {"ended": True}
        if what in ("picture", "run", "mac"):
            waited, self.beside = self.waited, False
            try:
                said = self.with_second_try(lambda: getattr(self, {"picture": "picture", "run": "run_app", "mac": "run_mac"}[what])(**given))
            finally:
                if self.coming:         # nothing started after all
                    self.settled(self.coming)
                    self.coming = None
            return {**said, **({"waited": round(self.waited - waited, 1)} if self.waited > waited else {}),
                    **({"beside": "other heavy work was still going on when the simulator started"} if self.beside else {})}
        todo = {"do": self.interact,
                "stop": lambda: self.stop_app() or {"stopped": True}}.get(what)
        if not todo:
            raise Refused("that isn't something a turn does")
        return todo(**given)

    def interrupt(self):
        """End the turn, also in the middle of a build. The helper then drops Apple's connection, and answers whoever
        is still waiting for a picture."""
        self.ending.set()
        if self.working.locked() and not self.lost:
            self.lost = True
            with suppress(HelperError):
                self.helper.send("disconnect")

    # its life

    def over(self, now=None):
        """Why the turn has to end now, or None."""
        now, stands = now or time.monotonic(), self.stands
        quiet = 0 if self.working.locked() else now - self.last         # a request may take long
        whole = now - self.started
        age = whole - self.stood - (now - stands if stands else 0)
        if quiet > FORGOTTEN:
            return "nobody used it"
        if whole <= min(LONGEST, QUIET) or not seat.waiting(self.copy.folder):
            return None
        return "somebody waits" if age > LONGEST or whole > OUTER or quiet > QUIET else None

    def serve(self, listening, stopped):
        """Answer one request after the other, until the turn is over."""
        listening.settimeout(1)
        while not self.ending.is_set() and not stopped:
            why = self.over()
            if why:
                return why
            if self.helper.process.poll() is not None:
                return "the helper ended"
            try:
                line, _ = listening.accept()
            except TimeoutError:
                continue
            threading.Thread(target=self.talk, args=(line,), daemon=True).start()
        return "it was ended" if self.ending.is_set() else "it was stopped"

    def talk(self, line):
        """One request and its answer."""
        with line:
            line.settimeout(10)
            try:
                request = json.loads(door.read_line(line))
                what = request.get("do")
                if what == "state":
                    said = {"going_on": True, "waiting": seat.waiting(self.copy.folder)}
                elif what == "end":
                    said = self.answer(request)
                else:
                    with self.working:
                        said = self.work(request)
            except (Refused, ValueError, OSError, AttributeError) as error:
                said = {"refused": str(error) or type(error).__name__}
            with suppress(OSError):
                line.sendall(json.dumps(said).encode() + b"\n")

    def work(self, request):
        started, said = time.monotonic(), {}
        if self.ending:
            raise Refused("the turn was ended")
        try:
            said = self.answer(request)
        except (Refused, HelperError, ValueError, OSError, LookupError, TypeError, AttributeError,
                subprocess.TimeoutExpired) as error:
            said = {"refused": str(error) or type(error).__name__,
                    **(reasons(str(error)) if isinstance(error, HelperError) else getattr(error, "more", {}))}
            if isinstance(error, HelperError) and GONE.match(str(error)):
                said["turn"], self.lost = "over", True      # Apple's service may still be at it
                self.ending.set()
        if request.get("turn") == self.number:
            self.last = time.monotonic()
            self.log(request.get("do"), given=request.get("given"), said=said, seconds=round(self.last - started, 2))
        return said

    def finish(self, why):
        """Close everything Apple's service has open, and only then free the seat."""
        if not self.helper:
            return
        self.interrupt()
        self.working.acquire(timeout=30)        # whoever was waiting for a picture has an answer now
        if not self.lost:       # one that doesn't answer isn't asked politely
            with suppress(HelperError, OSError):
                self.stop_app()
                self.helper.tool("XcodeCloseWorkspace", 30)
        with suppress(HelperError, OSError):
            self.helper.ask("disconnect", 20)
        left, mine = "the helper was killed, so the next turn cleans up", None
        killed = self.helper.process.poll() is not None
        for _ in range(20 if killed else 0):    # its seat is free, and cleaning without one could hit somebody else's turn
            mine = seat.take(self.copy.folder, "cleaning up after a killed helper")
            if mine or seat.waiting(self.copy.folder):      # whoever waits cleans up before it starts
                break
            time.sleep(0.25)
        if mine or not killed:
            try:
                if self.watch:
                    self.watch.note_previews()      # one that came on since its last look
                    self.watch.note_started()
                seat.clean(self.copy.folder, self.folders)
                left = None
            except seat.NotClean as error:
                left = str(error)       # the next one isn't let in before it's gone
        if mine:
            mine.close()
        self.helper.close()
        self.log("over", why=why, left=left, longest_gap=round(self.gap, 2))


def keep(settings, line, whose="{}"):
    """The program behind a turn. Its first lines go to whoever started it, and end with the number or an error."""
    stopped = []
    for number in STOP:
        signal.signal(number, lambda number, _frame: stopped.append(number))

    def tell(what):
        with suppress(OSError):
            print(json.dumps({"tell": what}), flush=True)
    copy, table = load(settings)
    turn, why, listening = Turn(copy, table), "it was stopped", None
    try:
        if not turn.begin(line, stopped, tell, **json.loads(whose)):
            return 143
        address = copy.folder / "turn.sock"
        address.unlink(missing_ok=True)         # only whoever has the seat gets here
        listening = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        with_mask = os.umask(0o177)
        listening.bind(str(address))
        os.umask(with_mask)
        listening.listen(8)
        print(json.dumps({"turn": turn.number, "waited": turn.waited}), flush=True)
        nothing = os.open(os.devnull, os.O_RDWR)
        os.dup2(nothing, 1)
        why = turn.serve(listening, stopped)
    except (Refused, HelperError, seat.NotClean, OSError) as error:
        why = str(error)
        with suppress(OSError):
            print(json.dumps({"refused": why}), flush=True)
        return 75
    finally:
        if listening:
            listening.close()
            if turn.helper.process.poll() is None:      # without the seat, it may be the next turn's by now
                (copy.folder / "turn.sock").unlink(missing_ok=True)
        turn.finish(why)
    return 0


# the commands

def start(settings, line, profile=None, ticket=None, feature=None, from_door=False):
    """Starts the keeper, in a session of its own, and waits with it until it has the seat."""
    copy, _ = load(settings)
    why = xcode_mark.outside(copy.folder, from_door) or xcode_mark.refusal(profile, ticket, feature, copy.folder)
    if not why and allowed.counts(copy.folder, from_door):
        why = allowed.turn_problem(settings) or (None if allowed.app_of(profile) else f"{profile} isn't one of this crew's apps")
    if why:
        print(json.dumps({"refused": f"no seat for Xcode: {why}"}))
        return 2
    with open(copy.folder / "keeper.log", "a") as log:      # not the caller's: the keeper and the helper outlive it
        keeper = subprocess.Popen([*KEEPER, "keep", str(Path(settings).resolve()), line,
                                   json.dumps({"ticket": ticket, "feature": feature})], stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=log, text=True, start_new_session=True)

    def leave(number, _frame):
        keeper.terminate()
    for number in STOP:         # whoever waited is gone, so nobody would use the turn
        signal.signal(number, leave)
    for said in map(json.loads, keeper.stdout):
        if "tell" in said:
            print(said["tell"], file=sys.stderr, flush=True)
            continue
        print(json.dumps(said), flush=True)
        return 0 if "turn" in said else 75
    print(json.dumps({"refused": "the turn didn't start"}))
    return 75


def remove_simulators(folder):
    """Delete the simulators that turns and the short test made, when nobody has the seat."""
    mine = seat.take(folder, "deleting the previews' simulators")
    if not mine:
        return {"refused": "somebody has the seat. Try again after that turn"}
    with mine:
        before = seat.kept(folder) | ({seat.own(folder)} - {None})
        try:
            left = seat.remove_kept(folder)
        except seat.NotClean as error:
            return {"refused": str(error)}
    return {"refused": f"still there: {', '.join(left)}"} if left else {"deleted": sorted(before)}


def request(folder, **what):
    """What the keeper of the turn says. Without one, nobody has a turn."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as line:
        try:
            line.connect(str(folder / "turn.sock"))
        except OSError:
            return {"refused": "no turn is going on. Start one"} if what["do"] != "state" else {
                "going_on": False, "waiting": seat.waiting(folder) if (folder / "line").exists() else 0}
        line.sendall(json.dumps(what).encode() + b"\n")
        with line.makefile() as said:
            return json.loads(said.readline() or '{"refused": "the turn ended"}')


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if door.fenced():
        return door.ask("turn.py", argv)
    from_door = door.follow_the_door()
    if argv[:1] == ["keep"]:
        return keep(*argv[1:])
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--folder", type=Path, default=seat.FOLDER, help=argparse.SUPPRESS)
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("start")
    one.add_argument("settings")
    one.add_argument("--line", choices=seat.KINDS[1:], default="screen")
    one.add_argument("--profile", help="the app's profile, to look the ticket up")
    one.add_argument("--ticket", help="the ticket that needs Xcode")
    one.add_argument("--feature", help="or the whole feature that is reviewed")
    one = commands.add_parser("picture")
    one.add_argument("turn")
    one.add_argument("file")
    one.add_argument("--device", required=True)
    one.add_argument("--preview", type=int, default=0)
    one.add_argument("--variant", action="append", default=[])
    one = commands.add_parser("try")
    one.add_argument("turn")
    one.add_argument("what", choices=("run", "do", "mac", "stop"))
    one.add_argument("rest", nargs="*")
    one.add_argument("--device", default="iphone")
    commands.add_parser("end").add_argument("turn")
    commands.add_parser("state")
    commands.add_parser("remove-simulators")
    args = parser.parse_args(argv)
    if args.command == "start":
        try:
            return start(args.settings, args.line, args.profile, args.ticket, args.feature, from_door)
        except build_helper.SettingsError as error:
            print(json.dumps({"refused": str(error)}))
            return 2
    if args.command == "remove-simulators":
        said = remove_simulators(args.folder)
        print(json.dumps(said, indent=2))
        return 1 if "refused" in said else 0
    what, given = args.command, {}
    try:
        if what in ("picture", "try") and (what == "picture" or args.what in ("run", "mac")):
            given["folder"] = git(os.getcwd(), "rev-parse", "--show-toplevel")
        if what == "picture":
            variants = dict(pair.split("=", 1) for pair in args.variant)
            given.update(file=args.file, device=args.device, preview=args.preview, variants=variants)
        elif what == "try":
            what = args.what
            if what == "run":
                given.update(device=args.device, arguments=args.rest)
            elif what == "do":
                given["command"] = " ".join(args.rest) or None
        said = request(args.folder, turn=getattr(args, "turn", None), do=what, given=given)
    except (Refused, ValueError) as error:
        said = {"refused": str(error)}
    print(json.dumps(said, indent=2))
    return 1 if "refused" in said else 0


if __name__ == "__main__":
    sys.exit(main())
