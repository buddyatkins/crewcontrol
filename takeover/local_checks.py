#!/usr/bin/env python3
"""Run an app's checks on this computer and post the result on its pull request. Uses no AI.

    python3 takeover/local_checks.py <app folder> --pr <number> [--again] [--dry-run]

For an app whose checks can't run on GitHub. It takes what would be on the base branch after
merging the pull request, in a throwaway copy, runs the app's install and check commands there,
and posts the commit status crewcontrol/local-checks on the pull request's commit. The commands
come from .crewcontrol/takeover/facts.json, never from the pull request. When they pass, the change
is scored against the profile's [quality] limits, and over a limit is a failed check. A result for
exactly the same code, commands and limits is posted again without running, unless --again.
--dry-run posts nothing.

When facts.json divides the app into sides (checks.sides), a pull request into a feature branch gets
only the check of the side it changes, and what always runs. This script decides that from the changed
files, and nobody can ask for less. Files on two sides, on none, or listed under "everything" mean the
whole check, and so does every other target branch. The posted result says which it was. A pass of one
side never counts as a pass of everything. A side can include another one, whose check it runs too.

For an app built with Xcode (checks.xcode), a run that needs Xcode first waits for the seat, the one place for
Xcode on this whole Mac (D-081), and only then for the app's turn. Any other computer refuses such an app. A side
can say that it needs no Xcode. Two of those, or the contract with them, get checks.sides.without_xcode: everything
but what needs a screen.

For an app where some things allow one run at a time, these checks take turns. One whose turn comes
right after another pull request passed gives that one up to 5 minutes to be merged, and then
tests with it: otherwise it would have to run again. When the checks fail while this computer is
overloaded, that's no result. The next run of the same code waits until it can run alone.

The commands get only the usual variables (PATH, HOME and the like) and those named in
checks.env. Each may take checks.minutes (default 60). A pass isn't posted when the pull request
or its base moved in the meantime.

Exits 0 when the checks passed, 1 when they failed or couldn't run, 2 when refused.
"""

import argparse
import contextlib
import fcntl
import itertools
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import code_score  # noqa: E402
import crewcontrol  # noqa: E402
import heavy_run  # noqa: E402
import xcode_mark  # noqa: E402
from save_docs import Repo, SaveError, reason_in  # noqa: E402

CONTEXT = crewcontrol.LOCAL_CHECKS
NOT_RUN = "Couldn't run on this Mac"        # the bots look for these words, so they're the same on every system
NEEDS_A_MAC = "this app needs Xcode, and that runs only on a Mac"
XCODE = re.compile(r"\b(xcodebuild|xcrun|simctl)\b")
SCORE = "Code score"
EVERYTHING = "everything"
NO_SCREENS = "the parts without screens"        # what checks.sides.without_xcode covers
SIDE = re.compile(r"[a-z][a-z0-9-]*")
HEAVY_RUN = ROOT / "scripts" / "heavy_run.py"
STOP = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
# The only variables the app's commands get, besides LC_*, CI and checks.env.
PASSED_ON = ("PATH", "HOME", "USER", "LOGNAME", "SHELL", "TMPDIR", "LANG", "TERM", "DEVELOPER_DIR", "JAVA_HOME",
             "ANDROID_HOME")
VARIABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
MINUTES = 60    # for each command
TOO_LONG = "local_checks: stopped, over the time limit"
FENCED = re.compile(r"sandbox_apply: Operation not permitted|\b(xcodebuild|simctl|xcrun)\b[^\n]*Operation not permitted")
# The other ways to say that the fence refused a program (xcode_turn/fence.sb). Only a run inside it is searched for these.
CLOSED = r"(?:xcodebuild|simctl|mcpbridge|mcp-server|devicectl|launchctl|osascript|shortcuts|automator|open)"
REFUSED = re.compile(rf"(?:/bin/|\b(?:env|nohup|make): ){CLOSED}: Operation not permitted"
                     rf"|Operation not permitted: ['\"]?(?:/[^\n]*/bin/)?{CLOSED}['\"]?\s*$"
                     rf"|\bspawn\w* (?:/[^\n]*/bin/)?{CLOSED} EPERM\b"
                     r"|/xcodebuild [^\n]*failed with exit code 32256\b", re.IGNORECASE | re.MULTILINE)
# What the queue and the fence say themselves. It stands between the command's output, or behind its last word.
OURS = re.compile(r"(?:heavy_run|The crew's fence): [^\n]*")
CODES = re.compile(r"\x1b(\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(\x07|\x1b\\))")
REPOSITORY = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+")
# What the output of a failed command says when this computer is the problem, not the code.
MACHINE = {"No space left on device": "the disk is full: free some space",
           "ENOSPC": "the disk is full: free some space",
           "database is locked": "something else has a build database open: let it finish",
           "Device is locked": "the device is locked: unlock it",
           "User interaction is not allowed": "the Mac or its keychain is locked: unlock it"}
TAIL = 4000     # characters at the end of the output searched for those
MERGE_WAIT = 300    # seconds a pull request that just passed gets to be merged, before the next one runs


class Refused(Exception):
    pass


class NotRun(Exception):
    """This computer, the network or a person got in the way. It's no failed check."""


class Overloaded(NotRun):
    """The checks failed, but this computer was too busy for that to say anything about the code."""


def plain(text):
    """Printable text only: names and errors can carry terminal codes."""
    return "".join(char if char.isprintable() else " " for char in CODES.sub("", text))


def read_json(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise Refused(f"{path} can't be read ({error})") from None
    if not isinstance(data, dict):
        raise Refused(f"{path} isn't what the takeover writes")
    return data


def _line(value):
    return isinstance(value, str) and bool(value.strip()) and value.isprintable()


def _paths(value):
    return isinstance(value, list) and value and all(
        _line(path) and path.strip("*/. ") and not path.startswith("/") and "**" not in path
        and ".." not in path.split("/") for path in value)


def sides_problem(sides, xcode=False):
    """What is wrong with checks.sides in facts.json, or None. Not having any is fine. xcode: checks.xcode."""
    if sides is None:
        return None
    needed, may = {"always", "everything", "parts"}, {"contract", "without_xcode"}
    if not isinstance(sides, dict) or not needed <= set(sides) <= needed | may:
        return "checks.sides needs always, everything and parts, and can have contract and without_xcode"
    if not _line(sides["always"]):
        return "checks.sides.always is the command that runs every time, such as comparing the contract between the sides"
    if not _paths(sides["everything"]):
        return "checks.sides.everything lists the files and folders that can affect every side, such as the contract"
    if may & set(sides) and xcode is not True:
        return "checks.sides.contract and without_xcode are only for an app with checks.xcode"
    if "without_xcode" in sides and not _line(sides["without_xcode"]):
        return "checks.sides.without_xcode is the command that checks every side that needs no Xcode"
    if "contract" in sides and not ("without_xcode" in sides and _paths(sides["contract"])):
        return "checks.sides.contract lists the contract's files, and needs without_xcode, the command that checks them"
    parts = sides["parts"]
    if not isinstance(parts, dict) or len(parts) < 2 or not all(SIDE.fullmatch(name) for name in parts):
        return "checks.sides.parts needs two sides or more, with names such as server"
    if set(parts) & {"always", "install", "check", EVERYTHING}:
        return "checks.sides.parts can't have a side named always, install, check or everything"
    return next(filter(None, (part_problem(name, parts, xcode) for name in parts)), None) \
        or next(filter(None, (includes_problem(name, parts, xcode) for name in parts)), None)


def part_problem(name, parts, xcode):
    part = parts[name]
    if not isinstance(part, dict) or not {"paths", "check"} <= set(part) <= {"paths", "check", "includes", "xcode"} \
            or not _paths(part["paths"]) or not (part["check"] is None or _line(part["check"])):
        return (f"checks.sides.parts.{name} needs paths, a list of its files and folders inside the app, "
                "and check, its command or null. It can have includes and xcode")
    if "xcode" in part and (type(part["xcode"]) is not bool or part["xcode"] and xcode is not True):
        return f"checks.sides.parts.{name}.xcode is true or false, and true only in an app with checks.xcode"
    return None


def includes_problem(name, parts, xcode):
    """A side that is left out because another includes it must really be checked there, on its own terms."""
    if "includes" not in parts[name]:
        return None
    others = parts[name]["includes"]
    if not isinstance(others, list) or not others or not all(isinstance(other, str) and other in parts for other in others):
        return f"checks.sides.parts.{name}.includes is a list of the other sides that its command checks too"
    if not all(parts[side]["check"] for side in (name, *others)) or any("includes" in parts[other] for other in others):
        return f"checks.sides.parts.{name}.includes: each side needs a command, and an included one can't include others"
    if not needs_xcode(parts[name], xcode) and any(needs_xcode(parts[other], xcode) for other in others):
        return f"checks.sides.parts.{name} includes a side that needs Xcode, so it needs Xcode too"
    return None


def needs_xcode(part, xcode):
    """A side that doesn't say so needs whatever the app needs. So a forgotten word never means less."""
    return part.get("xcode", xcode)


def impossible_here(facts):
    """Whether these facts ask for Xcode on a computer that can't have it. Not every app says so in checks.xcode."""
    commands, checks = facts.get("commands") or {}, facts.get("checks") or {}
    return not crewcontrol.on_a_mac() and bool(checks.get("xcode") is True or XCODE.search(json.dumps([commands, checks.get("sides")])))


def matches(path, patterns):
    """A pattern is a file, or a folder ending in / with all that's below it. A * is any text within one name."""
    return any(re.fullmatch("[^/]*".join(map(re.escape, pattern.split("*"))) + (".*" if pattern.endswith("/") else ""),
                            path, re.DOTALL) for pattern in patterns)


def what_to_run(commands, sides, partly, changed, xcode=False):
    """(what it covers, the commands, whether they need Xcode). partly: whether a part can be enough for this
    pull request at all. xcode: checks.xcode. Everything, unless the changed files prove that less is enough."""
    everything = EVERYTHING, commands, xcode
    if not sides or not partly or not changed:
        return everything
    parts, contract, touched = sides["parts"], False, set()
    for path in changed:
        owners = {name for name, part in parts.items() if matches(path, part["paths"])}
        shared = matches(path, sides.get("contract", []))
        if not (owners or shared) or matches(path, sides["everything"]) \
                or len([name for name in owners if parts[name]["check"]]) > 1:      # whose is it?
            return everything
        contract = contract or shared
        touched |= owners
    included = {other for name in touched for other in parts[name].get("includes", [])}
    checked = [name for name in touched - included if parts[name]["check"]]
    seat = any(needs_xcode(parts[name], xcode) for name in touched)
    some = {"install": commands["install"], "always": sides["always"]}
    if contract or len(checked) > 1:
        if "without_xcode" not in sides or any(needs_xcode(parts[name], xcode) for name in checked):
            return everything
        return NO_SCREENS, {**some, "without_xcode": sides["without_xcode"]}, seat
    if checked:
        return checked[0], {**some, checked[0]: parts[checked[0]]["check"]}, seat
    return " and ".join(sorted(touched)), some, seat


def settings(folder):
    """(repository, profile, limits, branches, commands, sides, exclusive, variables, minutes, xcode) from the
    takeover's own files."""
    own = folder / ".crewcontrol" / "takeover"
    facts, state = read_json(own / "facts.json"), read_json(own / "state.json")
    where = (facts.get("checks") or {}).get("where")
    if where != "local":
        raise Refused(f"This app's checks don't run on {crewcontrol.here()} (checks.where is {where!r}, not 'local')")
    if impossible_here(facts):
        raise Refused(NEEDS_A_MAC)
    repository = state.get("repository")
    if not isinstance(repository, str) or not REPOSITORY.fullmatch(repository):
        raise Refused("state.json names no GitHub repository")
    profile = (state.get("finished") or {}).get("profile")
    if not profile:
        raise Refused("The takeover isn't finished: run take_over.py finish first")
    try:
        loaded = crewcontrol.load_profile(profile)
    except (crewcontrol.PolicyError, OSError, ValueError) as error:
        raise Refused(f"The app's profile can't be used ({error})") from None
    commands = {name: (facts.get("commands") or {}).get(name) for name in ("install", "check")}
    if not commands["check"]:
        raise Refused("facts.json has no check command")
    variables, minutes = facts["checks"].get("env") or [], facts["checks"].get("minutes", MINUTES)
    if not isinstance(variables, list) or not all(isinstance(v, str) and VARIABLE.fullmatch(v) for v in variables):
        raise Refused("checks.env in facts.json is a list of variable names, without values")
    if type(minutes) not in (int, float) or not 0 < minutes < float("inf"):
        raise Refused("checks.minutes in facts.json is a number above 0")
    sides, xcode = facts["checks"].get("sides"), facts["checks"].get("xcode", False)
    if type(xcode) is not bool:
        raise Refused("checks.xcode in facts.json is true or false")
    problem = sides_problem(sides, xcode)
    if problem:
        raise Refused(f"facts.json isn't right: {problem}")
    return (repository, profile, loaded.quality, loaded.branches, commands, sides, bool(facts.get("exclusive")),
            variables, minutes, xcode)


def gh(*args):
    try:
        done = subprocess.run(["gh", "api", *args], capture_output=True, text=True, timeout=45,
                              stdin=subprocess.DEVNULL)
        if not done.returncode:
            return json.loads(done.stdout)
        why = reason_in(done.stderr)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        why = str(error)
    raise NotRun(f"GitHub didn't answer ({why}). Check the connection and `gh auth status`, then run this again")


def pull_request(repository, number):
    """(head commit, base branch), for an open pull request from the repository itself."""
    pr = gh(f"repos/{repository}/pulls/{number}")
    try:
        source = (pr["head"].get("repo") or {}).get("full_name") or ""
        head, base, state = pr["head"]["sha"], pr["base"]["ref"], pr["state"]
    except (KeyError, TypeError, AttributeError):
        raise NotRun("GitHub's answer about the pull request couldn't be understood") from None
    if source.lower() != repository.lower():
        raise Refused(f"Pull request {number} comes from a fork, and its code isn't run here")
    if state != "open":
        raise Refused(f"Pull request {number} isn't open")
    return head, base


def fetch(repo, number, head, base):
    """Get both commits without touching the project's branches. Returns the base branch's newest."""
    done = repo.run("ls-remote", "origin", f"refs/heads/{base}")
    tip = done.stdout.split("\t")[0]
    if done.returncode or not tip:
        raise NotRun(f"{base} can't be read from GitHub ({reason_in(done.stderr)})")
    done = repo.run("fetch", "--quiet", "--no-tags", "--no-write-fetch-head", "--refmap=", "origin",
                    f"refs/heads/{base}", f"refs/pull/{number}/head")
    if done.returncode or not repo.commit(head) or not repo.commit(tip):
        raise NotRun(f"The pull request couldn't be fetched ({reason_in(done.stderr)}). Run this again")
    return tip


def merged_tree(repo, base, head):
    """The files after merging, or None on a conflict."""
    done = repo.run("merge-tree", "--write-tree", "--no-messages", base, head)
    if done.returncode > 1:
        raise NotRun(f"git couldn't merge them ({reason_in(done.stderr)})")
    return None if done.returncode else done.stdout.split()[0]


def changed_files(repo, base, tree):
    """Every file the merge would add, change or delete on the base. A renamed one counts in both places."""
    done = repo.run("diff-tree", "-r", "-z", "--no-renames", "--name-only", base, tree)
    if done.returncode:
        raise NotRun(f"git couldn't list the changed files ({reason_in(done.stderr)})")
    return [path for path in done.stdout.split("\0") if path]


@contextlib.contextmanager
def locked(path, stopped, waiting=None, first=lambda: True):
    """Hold the file's lock. With `waiting`, wait a turn; without, give None when it's taken. first: whether it's our turn."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as file:
        while True:
            try:
                if not first():
                    raise BlockingIOError
                fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if waiting is None:
                    yield None
                    return
                if waiting:
                    print(waiting, file=sys.stderr, flush=True)
                    waiting = ""
                if stopped:
                    raise NotRun("It was stopped while waiting its turn") from None
                time.sleep(0.2)
        yield file


def asks_for_room(number):
    """This check's question to room.py (D-100), or None while that is off or broken. Then everything is as before."""
    with contextlib.suppress(Exception):
        import room
        if room.is_on(heavy_run.SLOTS_DIR):
            return room.Asking(heavy_run.SLOTS_DIR, f"review-{number}", review=True, tell=heavy_run.say)
    return None


@contextlib.contextmanager
def app_turn(repository, stopped, asking=None):
    """The app's lock. In line with the crew's other runs, once they ask for room."""
    lock, first = heavy_run.app_lock(repository), None
    if asking:
        import room
        first = room.Line(room.app_line(lock), asking.rank(), asking.asked, heavy_run.say)
    with first or contextlib.nullcontext(), \
            locked(lock, stopped, "Waiting: another check of this app is running", first or (lambda: True)) as mine:
        yield mine


@contextlib.contextmanager
def xcode_seat(folder, what, stopped, from_door=False, line="check"):
    """The seat for Xcode, as its open and locked file. Nothing of an earlier turn is left when it's given, and
    nothing of this one when it's freed."""
    why = xcode_mark.outside(folder, from_door)
    if why:
        raise NotRun(f"No seat for Xcode: {why}")
    seat = heavy_run.seat_module()
    file = seat.wait_for(folder, line, lambda: seat.take(folder, what), stopped, heavy_run.say)
    if file is None:
        raise NotRun("It was stopped while waiting for its turn in Xcode")
    with file:
        try:
            seat.clean(folder, say=heavy_run.say)
        except seat.NotClean as error:
            raise NotRun(f"Xcode isn't free: {error}. Tell the Project Manager") from None
        try:
            yield file
        finally:
            try:
                seat.clean(folder, say=heavy_run.say)
            except seat.NotClean as error:      # the next one looks again, and isn't let in before it's gone
                heavy_run.say(f"local_checks: {error}")


def make_writable(folder):
    """A check may leave folders that nothing can be removed from. Links aren't followed."""
    with contextlib.suppress(OSError):
        os.chmod(folder, os.stat(folder).st_mode | 0o700)
        with os.scandir(folder) as entries:
            for entry in entries:
                if entry.is_dir(follow_symlinks=False):
                    make_writable(entry.path)


def remove_copy(repo, tree):
    if not tree.parent.is_symlink():
        make_writable(tree.parent)
    repo.run("worktree", "remove", "-f", "-f", str(tree))
    shutil.rmtree(tree.parent, ignore_errors=True)


@contextlib.contextmanager
def throwaway(repo, work, commit, stopped):
    """A detached worktree of the commit, outside the app folder, removed afterwards.

    Each run holds run-<n>.lock while run-<n>/ exists, so a folder whose lock is free was left
    by a killed run. The paths are reused, which keeps build caches from piling up."""
    for lock in work.glob("run-*.lock"):
        with locked(lock, stopped) as mine:
            if mine and lock.with_suffix("").exists():
                remove_copy(repo, lock.with_suffix("") / "tree")
    for number in itertools.count(1):
        with locked(work / f"run-{number}.lock", stopped) as mine:
            if not mine:
                continue
            tree = work / f"run-{number}" / "tree"
            try:
                remove_copy(repo, tree)
                repo.git("-c", "core.hooksPath=/dev/null", "worktree", "add", "--quiet", "--detach", str(tree), commit)
                yield tree, mine
            finally:
                remove_copy(repo, tree)
            return


def end_group(child):
    """Stop whatever is still running in the command's process group."""
    for number, patience in ((signal.SIGTERM, 50), (signal.SIGKILL, 50)):
        try:
            os.killpg(child.pid, number)
            for _ in range(patience):
                time.sleep(0.1)
                child.poll()        # on Linux, one that ended counts as there until somebody asks for its result
                os.killpg(child.pid, 0)
        except OSError:
            return


def limited(seconds, command):
    """What heavy_run starts: the command, with a time limit that begins when its turn comes and
    holds even if the script that asked for it was killed. While it waits to start a simulator, the time stands still."""
    child = subprocess.Popen(["/bin/bash", "-o", "pipefail", "-c", command])
    end = time.monotonic() + seconds
    try:
        code = None
        while code is None:
            left = end + heavy_run.waited_for_starts(os.environ.get("CREW_STARTS")) - time.monotonic()
            if left <= 0:
                raise subprocess.TimeoutExpired(command, seconds)
            with contextlib.suppress(subprocess.TimeoutExpired):
                code = child.wait(timeout=min(left, 5))
    except subprocess.TimeoutExpired:
        print(f"\n{TOO_LONG}", flush=True)
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        os.killpg(0, signal.SIGTERM)        # heavy_run's group: everything the command started
        with contextlib.suppress(subprocess.TimeoutExpired):
            child.wait(timeout=2)
        os.killpg(0, signal.SIGKILL)
    return code if code >= 0 else 128 - code


def run_step(profile, options, command, tree, log, env, seconds, locks, stopped):
    """Run one command through heavy_run. Returns its exit code.

    heavy_run inherits the locks, the seat for Xcode too, and lives as long as the command, so they stay taken even if
    this script is killed. heavy_run doesn't hand them on, so no daemon can keep them."""
    child = subprocess.Popen([sys.executable, str(HEAVY_RUN), profile, *options, "--", sys.executable,
                              str(Path(__file__).resolve()), "--limited", str(seconds), command],
                             cwd=tree, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                             start_new_session=True, pass_fds=[lock.fileno() for lock in locks])
    try:
        while child.poll() is None and not stopped:
            time.sleep(0.1)
    finally:
        end_group(child)
        child.wait()
    if stopped:
        raise NotRun("It was stopped before it finished")
    return child.returncode


def told_apart(output):
    """(what the command said, the lines of the queue and the fence). Their advice quotes the very words that are searched for."""
    return OURS.sub("", output), OURS.findall(output)


def fence_refused(said, ours):
    """Whether the crew's fence stopped something. After a run inside it all of the output counts, because much can come after
    the refusal. In any other run Xcode's own long output can have such words, and only the end counts."""
    if any(line.startswith(heavy_run.INSIDE_FENCE) for line in ours):
        return bool(FENCED.search(said) or REFUSED.search(said))
    return bool(FENCED.search(said[-TAIL:]))


def machine_problem(code, output):
    """Why a failed command says nothing about the code, or None. output: all of it, with the queue's lines."""
    said, ours = told_apart(output)
    end = said[-TAIL:]
    if TOO_LONG in end:
        return "a command ran over the time limit (checks.minutes in facts.json)"
    if code == 75 and any(heavy_run.WITHOUT_SEAT in line for line in ours):
        return ("a command used Xcode without the seat, because facts.json doesn't say that it needs Xcode. Correct "
                "`checks.xcode`, or `xcode` of this side in `checks.sides`")
    if fence_refused(said, ours):
        return ("a command needs more than the crew's fence allows. If it uses Xcode, facts.json has to say so in `checks.xcode` "
                "or `xcode` of its side. If it is Swift, it needs --disable-sandbox")
    if code == 75:
        return "the check said it can't run right now (exit 75)"
    if code in (126, 127) and not crewcontrol.on_a_mac() and XCODE.search(end):
        return NEEDS_A_MAC
    if code in (126, 127):
        return "a command wasn't found or can't be run: install what's missing"
    if code < 0 or 128 < code < 160:
        return f"the command was killed by signal {-code if code < 0 else code - 128}"
    return next((why for words, why in MACHINE.items() if words in end), None)


def overloaded(output):
    """Whether the queue says so in its last line. A test that prints the same words says nothing about this computer."""
    ours = told_apart(output)[1]
    return bool(ours) and ours[-1].startswith(heavy_run.OVERLOADED)


def run_checks(commands, log_path, step):
    """The name of the step that failed, or None when all passed."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "w+b") as log:
        for name, command in commands.items():
            if not command:
                continue
            log.write(f"$ {command}\n".encode())
            log.flush()
            start = log.seek(0, os.SEEK_END)
            code = step(command, log)
            if code:
                log.seek(start)
                output = log.read().decode(errors="replace")
                problem = machine_problem(code, output)
                if not problem and overloaded(output):
                    raise Overloaded(f"The checks failed while {crewcontrol.here()} was overloaded, so that says nothing about the code "
                                     f"yet. Run this again: it then waits until it can run alone. Output: {log_path}")
                if problem:
                    raise NotRun(f"{problem[0].upper()}{problem[1:]}, then run this again. Output: {log_path}")
                return name.capitalize() if name == "install" else "Checks"
    return None


def scored(copy, base, commit, limits, path):
    """Score the merged code and save it for the review. Returns whether it's within the limits."""
    try:
        result = code_score.score(copy, base, commit, limits)
    except code_score.ScoreError as error:
        raise NotRun(f"The change couldn't be scored ({error}). Run this again") from None
    path.write_text(code_score.shown(result) + "\n", encoding="utf-8")
    return result["passed"]


def highest_load(log):
    """How busy this computer got, from what the queue said in the log, or None. The next run of the same version writes over it."""
    with contextlib.suppress(OSError):
        said = OURS.findall(log.read_text(errors="replace"))
        return max((int(load) for line in said for load in re.findall(r"\(highest load (\d+),", line)), default=None)
    return None


def runs(record):
    """Every run so far, oldest first."""
    with contextlib.suppress(OSError):
        for line in record.read_text(encoding="utf-8").splitlines():
            with contextlib.suppress(ValueError):
                entry = json.loads(line)
                if isinstance(entry, dict):
                    yield entry


def latest(record, tree, enough, quality):
    """The latest run of exactly this code and limits that says something about it, or an empty one.
    enough: the sets of commands of which a pass counts. A failure always counts, whatever ran."""
    same = [entry for entry in runs(record) if (entry.get("tree"), entry.get("quality")) == (tree, quality)
            and (entry.get("commands") in enough or entry.get("result") == "failure")]
    return same[-1] if same else {}


def about_to_be_merged(repository, record, number, tip, seconds):
    """Another pull request that just passed on this same base and is still to be merged into it, or None."""
    now = datetime.now(timezone.utc)
    other = next((entry["pr"] for entry in runs(record)
                  if entry.get("result") == "success" and entry.get("base") == tip and entry.get("pr") != number
                  and (now - datetime.fromisoformat(entry["at"])).total_seconds() < seconds), None)
    if other is not None:
        try:
            pull_request(repository, other)
        except (Refused, NotRun):       # merged or closed; or GitHub is away, which the run itself will notice
            return None
    return other


def let_it_merge(repository, record, number, tip, seconds, stopped):
    """Wait while another pull request is about to be merged. Returns whether it waited."""
    said = False
    while not stopped and (other := about_to_be_merged(repository, record, number, tip, seconds)) is not None:
        if not said:
            print(f"Waiting: pull request {other} just passed and is about to be merged", file=sys.stderr, flush=True)
            said = True
        time.sleep(min(5, seconds))
    return said


def check(folder, number, again, dry_run, stopped, busy=heavy_run.BUSY, settle=heavy_run.SETTLE, merge_wait=MERGE_WAIT,
          seat_dir=heavy_run.SEAT_DIR, from_door=False):
    """Returns (exit code, the sentence to end with)."""
    repository, profile, limits, branches, whole, sides, exclusive, variables, minutes, xcode = settings(folder)
    quality = json.loads(json.dumps(asdict(limits)))
    if not shutil.which("git") or not (folder / ".git").exists():
        raise Refused(f"{folder} isn't a git clone of the app")
    repo = Repo(folder)
    record = folder / ".crewcontrol" / "takeover" / "local-checks.jsonl"

    def look():
        """What there is to check now."""
        head, base = pull_request(repository, number)
        tip = fetch(repo, number, head, base)
        tree = merged_tree(repo, tip, head)
        # Only a ticket on its way into a feature branch. The feature gets everything before it goes further.
        partly = branches.is_feature(base)
        covers, commands, seat = what_to_run(whole, sides, partly, changed_files(repo, tip, tree) if tree else [], xcode)
        return head, base, tip, tree, f"{base} {tip[:7]}", covers, commands, seat

    head, base, tip, tree, against, covers, commands, seat_needed = look()

    def passed_what(covers):
        return crewcontrol.PASSED_EVERYTHING if covers == EVERYTHING else f"Passed {covers} only"

    def post(state, description):
        description = plain(description)
        if not dry_run:
            gh("--method", "POST", f"repos/{repository}/statuses/{head}", "-f", f"state={state}",
               "-f", f"context={CONTEXT}", "-f", f"description={description[:140]}")

    def done(code, what):
        extra = " (dry run, nothing posted)" if dry_run else ""
        return code, f"{what} for pull request {number} at {head[:7]} with {against}{extra}."

    def moved():
        now = pull_request(repository, number)[0], repo.run("ls-remote", "origin", f"refs/heads/{base}").stdout[:40]
        return " and ".join(name for name, old, new in (("the pull request", head, now[0]), (base, tip, now[1]))
                            if old != new)

    def passed(description, what):
        """Post the pass, unless it's out of date: a newer run's result must not be covered by it."""
        changed = moved()
        if changed:
            post("pending", f"Run again: {changed} moved since {against}")
            return done(1, f"Run again: {changed} moved, so the pass wasn't posted,")
        post("success", description)
        return done(0, what)

    def without_running():
        """The answer, if it takes no run."""
        if tree is None:
            post("failure", f"Conflicts with {against}")
            return done(1, f"Failed: {base} has conflicting changes, so merge it into the branch first,")
        before = {} if again else latest(record, tree, (commands, whole), quality)
        if before.get("result") != "success" or not Path(before["score"]).is_file():
            return None
        what = passed_what(EVERYTHING if before["commands"] == whole else covers)
        code, sentence = passed(f"{what} on {crewcontrol.here()} with {against} (same code as an earlier run)",
                                f"{what} earlier with the same code, so it wasn't run again,")
        return code, f"{sentence} Score: {before['score']}"

    def save(result):
        record.parent.mkdir(parents=True, exist_ok=True)
        with open(record, "a", encoding="utf-8") as file:
            file.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "pr": number, "head": head,
                                   "base": tip, "tree": tree, "covers": covers, "commands": commands,
                                   "quality": quality, "score": str(score), "result": result, "xcode": seat_needed,
                                   "waited": waited, "seconds": took, "highest": highest_load(log)}) + "\n")

    @contextlib.contextmanager
    def turns(with_seat):
        """(the seat, the app's lock), each None when it isn't needed. Always in this order, so no two runs wait
        for each other, and one without the seat isn't held up by one that waits for it."""
        asking = asks_for_room(number) if with_seat or exclusive else None
        if asking:
            import room
            room.wait_for_the_load(asking, stopped)
        line = heavy_run.seat_module().URGENT if asking and asking.urgent else "check"
        with xcode_seat(seat_dir, f"the full check of pull request {number}", stopped, from_door, line) if with_seat \
                else contextlib.nullcontext() as seat:
            if asking:
                asking.holds = bool(seat)       # so it's the first in the app's line
            with app_turn(repository, stopped, asking) if exclusive else contextlib.nullcontext() as app_lock:
                yield seat, app_lock

    answer = without_running()
    if answer:
        return answer
    post("pending", f"Running {covers} on {crewcontrol.here()} with {against}")
    log = folder / ".crewcontrol" / "evidence" / "local-checks" / f"pr-{number}-{head[:7]}.log"
    score = log.with_suffix(".score.txt")
    home, waited, took = Path.home() / ".crewcontrol", None, None
    name = repository.replace("/", "__").lower()
    try:
        identity = {f"GIT_{who}_{what}": value for who in ("AUTHOR", "COMMITTER")
                    for what, value in (("NAME", "CrewControl"), ("EMAIL", "checks@localhost"))}
        repo.env.update(identity)
        env = {key: value for key, value in os.environ.items()
               if key in PASSED_ON or key in variables or key.startswith("LC_")}
        env["CI"] = "1"
        asked, failed, over, newest_tip = time.monotonic(), None, False, tip
        while not over:
            with_seat = seat_needed
            if with_seat:       # nobody waits for a merge with the seat in hand
                let_it_merge(repository, record, number, newest_tip, merge_wait, stopped)
            with turns(with_seat) as (seat, app_lock):
                if seat or app_lock:        # it may have waited long: other work can have landed, or the same code can have run
                    newest = look()
                    if seat and about_to_be_merged(repository, record, number, newest[2], merge_wait):
                        newest_tip = newest[2]
                        continue        # it passed while this waited in line: let go of everything, and wait above
                    if not seat and let_it_merge(repository, record, number, newest[2], merge_wait, stopped):
                        newest = look()
                    if newest[0] != head:
                        raise NotRun("The pull request moved while this waited its turn. If the new version is ready, run this again")
                    moved_on = newest[2] != tip
                    head, base, tip, tree, against, covers, commands, seat_needed = newest
                    answer = without_running()
                    if answer:
                        return answer
                    if moved_on:
                        post("pending", f"Running {covers} on {crewcontrol.here()} with {against}")
                    if seat_needed and not with_seat:
                        continue        # what landed meanwhile changed what has to run: begin again, the seat first
                waited = round(time.monotonic() - asked, 1)
                options = ["--busy", str(busy), "--settle", str(settle), "--seat-dir", str(seat_dir)]
                options += ["--strict"] * from_door
                if seat:
                    options += ["--seat-fd", str(seat.fileno())]
                if latest(record, tree, (commands, whole), quality).get("result") == "overloaded":
                    options.append("--alone")
                commit = repo.git("commit-tree", tree, "-p", tip, "-p", head, "-m", f"Local checks of pull request {number}")
                with throwaway(repo, home / "local-checks" / name, commit, stopped) as (copy, copy_lock):
                    if stopped:
                        raise NotRun("It was stopped before it started")
                    locks = [lock for lock in (seat, app_lock, copy_lock) if lock]
                    options += ["--who", f"review-{number}"] + ["--holds"] * bool(seat or app_lock)
                    began, steps = time.monotonic(), itertools.count()
                    # Only the first step asks how busy this computer is. The load of the next one is the check's own.
                    try:
                        failed = run_checks(commands, log, lambda command, output: run_step(
                            profile, [*options, *["--carries-on"] * bool(next(steps))], command, copy, output, env, minutes * 60,
                            locks, stopped))
                    finally:
                        took = round(time.monotonic() - began, 1)       # its waits for a place included
                    if not failed and not scored(copy, tip, commit, limits, score):
                        failed = SCORE
                over = True
            save("failure" if failed else "success")
    except BaseException as error:
        if isinstance(error, Overloaded):
            save("overloaded")
        with contextlib.suppress(NotRun):
            post("pending", NOT_RUN)
        raise

    if not failed:
        code, sentence = passed(f"{passed_what(covers)} on {crewcontrol.here()} with {against}", passed_what(covers))
        return code, f"{sentence} Score: {score}"
    post("failure", f"{failed} failed on {crewcontrol.here()} with {against} (ran {covers})")
    code, sentence = done(1, f"Failed: {failed.lower()} failed (output in {score if failed == SCORE else log})")
    with contextlib.suppress(NotRun, Refused):
        changed = moved()
        if changed:
            sentence = f"{sentence[:-1]}; {changed} moved while it ran, so this is only about the commit tested."
    return code, sentence


def refuse_strangers(folder, seat_dir, from_door):
    """Once the crew works this way, only its own apps are checked outside the fence: their facts name the commands (D-084)."""
    if from_door:
        import allowed
        if allowed.counts(seat_dir, from_door) and not allowed.is_an_app(folder):
            raise Refused(f"{folder} isn't one of this crew's apps")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["--limited"]:
        return limited(float(argv[1]), argv[2])
    door = None
    if "CREW_FENCED" in os.environ or "CREW_FROM_DOOR" in os.environ:       # not switched on yet (D-081)
        sys.path.insert(0, str(ROOT / "xcode_turn"))
        import door
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--pr", type=int, required=True)
    parser.add_argument("--again", action="store_true", help="run even if the same code passed before")
    parser.add_argument("--dry-run", action="store_true", help="run everything, post nothing")
    parser.add_argument("--busy", type=float, default=heavy_run.BUSY, help=argparse.SUPPRESS)
    parser.add_argument("--settle", type=float, default=heavy_run.SETTLE, help=argparse.SUPPRESS)
    parser.add_argument("--seat-dir", type=Path, default=heavy_run.SEAT_DIR, help=argparse.SUPPRESS)
    parser.add_argument("--merge-wait", type=float, default=MERGE_WAIT, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if door and door.fenced():      # as a whole, because the app's lock can't be handed on
        try:
            names = settings(args.folder.expanduser().resolve())[7]
        except Refused:
            names = []              # it says so itself, on the other side
        return door.ask("local_checks.py", argv, names)

    stopped = []
    before = {number: signal.signal(number, lambda number, _frame: stopped.append(number)) for number in STOP}
    from_door = bool(door and door.follow_the_door())
    try:
        refuse_strangers(args.folder, args.seat_dir, from_door)
        code, sentence = check(args.folder.expanduser().resolve(), args.pr, args.again, args.dry_run, stopped,
                               args.busy, args.settle, args.merge_wait, args.seat_dir, from_door)
    except Refused as error:
        code, sentence = 2, f"Refused: {error}."
    except (NotRun, SaveError, OSError) as error:
        code, sentence = 1, f"{NOT_RUN}: {str(error).rstrip('.')}."
    finally:
        for number, handler in before.items():
            signal.signal(number, handler)
    print(plain(sentence))
    return code


if __name__ == "__main__":
    sys.exit(main())
