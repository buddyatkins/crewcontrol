#!/usr/bin/env python3
"""Run an app's checks on this Mac and post the result on its pull request. Uses no AI.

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
side never counts as a pass of everything.

For an app where some things allow one run at a time, these checks take turns. One whose turn comes
right after another pull request passed gives that one up to 5 minutes to be merged, and then
tests with it: otherwise it would have to run again. When the checks fail while this Mac is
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
from save_docs import Repo, SaveError, reason_in  # noqa: E402

CONTEXT = crewcontrol.LOCAL_CHECKS
NOT_RUN = "Couldn't run on this Mac"
SCORE = "Code score"
EVERYTHING = "everything"
SIDE = re.compile(r"[a-z][a-z0-9-]*")
HEAVY_RUN = ROOT / "scripts" / "heavy_run.py"
STOP = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
# The only variables the app's commands get, besides LC_*, CI and checks.env.
PASSED_ON = ("PATH", "HOME", "USER", "LOGNAME", "SHELL", "TMPDIR", "LANG", "TERM", "DEVELOPER_DIR", "JAVA_HOME",
             "ANDROID_HOME")
VARIABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
MINUTES = 60    # for each command
TOO_LONG = "local_checks: stopped, over the time limit"
CODES = re.compile(r"\x1b(\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(\x07|\x1b\\))")
REPOSITORY = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+")
# What the output of a failed command says when this Mac is the problem, not the code.
MACHINE = {"No space left on device": "the disk is full: free some space",
           "ENOSPC": "the disk is full: free some space",
           "database is locked": "something else has a build database open: let it finish",
           "Device is locked": "the device is locked: unlock it",
           "User interaction is not allowed": "the Mac or its keychain is locked: unlock it"}
TAIL = 4000     # bytes of output searched for those
MERGE_WAIT = 300    # seconds a pull request that just passed gets to be merged, before the next one runs


class Refused(Exception):
    pass


class NotRun(Exception):
    """This Mac, the network or a person got in the way. It's no failed check."""


class Overloaded(NotRun):
    """The checks failed, but this Mac was too busy for that to say anything about the code."""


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


def sides_problem(sides):
    """What is wrong with checks.sides in facts.json, or None. Not having any is fine."""
    def line(value):
        return isinstance(value, str) and bool(value.strip()) and value.isprintable()

    def paths(value):
        return isinstance(value, list) and value and all(
            line(path) and path.strip("*/. ") and not path.startswith("/") and "**" not in path
            and ".." not in path.split("/") for path in value)
    if sides is None:
        return None
    if not isinstance(sides, dict) or set(sides) != {"always", "everything", "parts"}:
        return "checks.sides needs exactly these: always, everything, parts"
    if not line(sides["always"]):
        return "checks.sides.always is the command that runs every time, such as comparing the contract between the sides"
    if not paths(sides["everything"]):
        return "checks.sides.everything lists the files and folders that can affect every side, such as the contract"
    parts = sides["parts"]
    if not isinstance(parts, dict) or len(parts) < 2 or not all(SIDE.fullmatch(name) for name in parts):
        return "checks.sides.parts needs two sides or more, with names such as server"
    if set(parts) & {"always", "install", "check", EVERYTHING}:
        return "checks.sides.parts can't have a side named always, install, check or everything"
    for name, part in parts.items():
        if not isinstance(part, dict) or set(part) != {"paths", "check"} or not paths(part["paths"]) \
                or not (part["check"] is None or line(part["check"])):
            return (f"checks.sides.parts.{name} needs paths, a list of its files and folders inside the app, "
                    "and check, its command or null")
    return None


def matches(path, patterns):
    """A pattern is a file, or a folder ending in / with all that's below it. A * is any text within one name."""
    return any(re.fullmatch("[^/]*".join(map(re.escape, pattern.split("*"))) + (".*" if pattern.endswith("/") else ""),
                            path, re.DOTALL) for pattern in patterns)


def what_to_run(commands, sides, partly, changed):
    """(what it covers, the commands). partly: whether a part can be enough for this pull request at all.
    Everything, unless the changed files prove that one side is enough."""
    if not sides or not partly or not changed:
        return EVERYTHING, commands
    parts, touched = sides["parts"], set()
    for path in changed:
        owners = [name for name, part in parts.items() if matches(path, part["paths"])]
        if not owners or matches(path, sides["everything"]):
            return EVERYTHING, commands
        touched.update(owners)
    checked = [name for name in touched if parts[name]["check"]]
    if len(checked) > 1:
        return EVERYTHING, commands
    some = {"install": commands["install"], "always": sides["always"]}
    if checked:
        return checked[0], {**some, checked[0]: parts[checked[0]]["check"]}
    return " and ".join(sorted(touched)), some


def settings(folder):
    """(repository, profile, limits, branches, commands, sides, exclusive, variables, minutes) from the takeover's
    own files."""
    own = folder / ".crewcontrol" / "takeover"
    facts, state = read_json(own / "facts.json"), read_json(own / "state.json")
    where = (facts.get("checks") or {}).get("where")
    if where != "local":
        raise Refused(f"This app's checks don't run on this Mac (checks.where is {where!r}, not 'local')")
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
    sides = facts["checks"].get("sides")
    problem = sides_problem(sides)
    if problem:
        raise Refused(f"facts.json isn't right: {problem}")
    return (repository, profile, loaded.quality, loaded.branches, commands, sides, bool(facts.get("exclusive")),
            variables, minutes)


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
def locked(path, stopped, waiting=None):
    """Hold the file's lock. With `waiting`, wait a turn; without, give None when it's taken."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as file:
        while True:
            try:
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


def end_group(group):
    """Stop whatever is still running in the command's process group."""
    for number, patience in ((signal.SIGTERM, 50), (signal.SIGKILL, 50)):
        try:
            os.killpg(group, number)
            for _ in range(patience):
                time.sleep(0.1)
                os.killpg(group, 0)
        except OSError:
            return


def limited(seconds, command):
    """What heavy_run starts: the command, with a time limit that begins when its turn comes and
    holds even if the script that asked for it was killed."""
    child = subprocess.Popen(["/bin/bash", "-o", "pipefail", "-c", command])
    try:
        code = child.wait(timeout=seconds)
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

    heavy_run inherits the locks and lives as long as the command, so they stay taken even if
    this script is killed. heavy_run doesn't hand them on, so no daemon can keep them."""
    child = subprocess.Popen([sys.executable, str(HEAVY_RUN), profile, *options, "--", sys.executable,
                              str(Path(__file__).resolve()), "--limited", str(seconds), command],
                             cwd=tree, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                             start_new_session=True, pass_fds=[lock.fileno() for lock in locks])
    try:
        while child.poll() is None and not stopped:
            time.sleep(0.1)
    finally:
        end_group(child.pid)
        child.wait()
    if stopped:
        raise NotRun("It was stopped before it finished")
    return child.returncode


def machine_problem(code, output):
    """Why a failed command says nothing about the code, or None."""
    if TOO_LONG in output:
        return "a command ran over the time limit (checks.minutes in facts.json)"
    if code == 75:
        return "the check said it can't run right now (exit 75)"
    if code in (126, 127):
        return "a command wasn't found or can't be run: install what's missing"
    if code < 0 or 128 < code < 160:
        return f"the command was killed by signal {-code if code < 0 else code - 128}"
    return next((why for words, why in MACHINE.items() if words in output), None)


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
                log.seek(max(start, log.seek(0, os.SEEK_END) - TAIL))
                output = log.read().decode(errors="replace")
                problem = machine_problem(code, output)
                if not problem and heavy_run.OVERLOADED in output:
                    raise Overloaded("The checks failed while this Mac was overloaded, so that says nothing about the code "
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


def let_it_merge(repository, record, number, tip, seconds, stopped):
    """Wait while another pull request that just passed on this same base is still to be merged into it.
    Returns whether it waited."""
    said = False
    while not stopped:
        now = datetime.now(timezone.utc)
        other = next((entry["pr"] for entry in runs(record)
                      if entry.get("result") == "success" and entry.get("base") == tip and entry.get("pr") != number
                      and (now - datetime.fromisoformat(entry["at"])).total_seconds() < seconds), None)
        if other is None:
            return said
        try:
            pull_request(repository, other)
        except (Refused, NotRun):       # merged or closed; or GitHub is away, which the run itself will notice
            return said
        if not said:
            print(f"Waiting: pull request {other} just passed and is about to be merged", file=sys.stderr, flush=True)
            said = True
        time.sleep(min(5, seconds))
    return said


def check(folder, number, again, dry_run, stopped, busy=heavy_run.BUSY, settle=heavy_run.SETTLE, merge_wait=MERGE_WAIT):
    """Returns (exit code, the sentence to end with)."""
    repository, profile, limits, branches, whole, sides, exclusive, variables, minutes = settings(folder)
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
        covers, commands = what_to_run(whole, sides, partly, changed_files(repo, tip, tree) if tree else [])
        return head, base, tip, tree, f"{base} {tip[:7]}", covers, commands

    head, base, tip, tree, against, covers, commands = look()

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
        code, sentence = passed(f"{what} on this Mac with {against} (same code as an earlier run)",
                                f"{what} earlier with the same code, so it wasn't run again,")
        return code, f"{sentence} Score: {before['score']}"

    def save(result):
        record.parent.mkdir(parents=True, exist_ok=True)
        with open(record, "a", encoding="utf-8") as file:
            file.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "pr": number, "head": head,
                                   "base": tip, "tree": tree, "covers": covers, "commands": commands,
                                   "quality": quality, "score": str(score), "result": result}) + "\n")

    answer = without_running()
    if answer:
        return answer
    post("pending", f"Running {covers} on this Mac with {against}")
    log = folder / ".crewcontrol" / "evidence" / "local-checks" / f"pr-{number}-{head[:7]}.log"
    score = log.with_suffix(".score.txt")
    home = Path.home() / ".crewcontrol"
    name = repository.replace("/", "__").lower()
    try:
        identity = {f"GIT_{who}_{what}": value for who in ("AUTHOR", "COMMITTER")
                    for what, value in (("NAME", "CrewControl"), ("EMAIL", "checks@localhost"))}
        repo.env.update(identity)
        turn = (locked(heavy_run.app_lock(repository), stopped,
                       "Waiting: another check of this app is running") if exclusive
                else contextlib.nullcontext())
        env = {key: value for key, value in os.environ.items()
               if key in PASSED_ON or key in variables or key.startswith("LC_")}
        env["CI"] = "1"
        with turn as app_lock:
            if app_lock:        # it may have waited long: other work can have landed, or the same code can have run
                newest = look()
                if let_it_merge(repository, record, number, newest[2], merge_wait, stopped):
                    newest = look()
                if newest[0] != head:
                    raise NotRun("The pull request moved while this waited its turn. If the new version is ready, run this again")
                moved_on = newest[2] != tip
                head, base, tip, tree, against, covers, commands = newest
                answer = without_running()
                if answer:
                    return answer
                if moved_on:
                    post("pending", f"Running {covers} on this Mac with {against}")
            options = ["--busy", str(busy), "--settle", str(settle)]
            if latest(record, tree, (commands, whole), quality).get("result") == "overloaded":
                options.append("--alone")
            commit = repo.git("commit-tree", tree, "-p", tip, "-p", head, "-m", f"Local checks of pull request {number}")
            with throwaway(repo, home / "local-checks" / name, commit, stopped) as (copy, copy_lock):
                if stopped:
                    raise NotRun("It was stopped before it started")
                locks = [lock for lock in (app_lock, copy_lock) if lock]
                failed = run_checks(commands, log, lambda command, output: run_step(
                    profile, options, command, copy, output, env, minutes * 60, locks, stopped))
                if not failed and not scored(copy, tip, commit, limits, score):
                    failed = SCORE
            save("failure" if failed else "success")
    except BaseException as error:
        if isinstance(error, Overloaded):
            save("overloaded")
        with contextlib.suppress(NotRun):
            post("pending", NOT_RUN)
        raise

    if not failed:
        code, sentence = passed(f"{passed_what(covers)} on this Mac with {against}", passed_what(covers))
        return code, f"{sentence} Score: {score}"
    post("failure", f"{failed} failed on this Mac with {against} (ran {covers})")
    code, sentence = done(1, f"Failed: {failed.lower()} failed (output in {score if failed == SCORE else log})")
    with contextlib.suppress(NotRun, Refused):
        changed = moved()
        if changed:
            sentence = f"{sentence[:-1]}; {changed} moved while it ran, so this is only about the commit tested."
    return code, sentence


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
    if door:
        door.follow_the_door()
    try:
        code, sentence = check(args.folder.expanduser().resolve(), args.pr, args.again, args.dry_run, stopped,
                               args.busy, args.settle, args.merge_wait)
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
