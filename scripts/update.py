#!/usr/bin/env python3
"""Keep this copy of CrewControl up to date by itself. Uses no AI.

    python3 scripts/update.py check       for the automation: take a new version when the crew is quiet
    python3 scripts/update.py now         for "Update the crew": the same, without waiting for a quiet moment
    python3 scripts/update.py status      which version is here, and what is in the way of a newer one
    python3 scripts/update.py automation  print the command that turns the automatic updates on

A new version is a release on GitHub (scripts/release.py), made after its tests passed. It is only ever added on top of what is here:
a copy with changes of its own is left alone. After it, the bots get their new instructions and crew view is started
again if it was on.

`check` is an automation's precheck, so its exit code decides whether a bot wakes: 0 only when the owner has to know
something, and 1 otherwise, also after an update that went well. The others exit 0 when all is well, else 1.
"""

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import crewcontrol  # noqa: E402
import install_bots  # noqa: E402
import projects  # noqa: E402
import this_computer  # noqa: E402
from new_project import python_command  # noqa: E402
from release import NAME  # noqa: E402

BRANCH = "main"
HOUR = 3600
WAIT_FOR_QUIET = 24 * HOUR      # a crew that never rests still gets its update after this
TELL_AFTER = 72 * HOUR          # most things in the way go away by themselves
TELL_UNFINISHED = HOUR // 2     # the update is in, but the crew isn't ready: the second try failed too
TELL_AGAIN = 7 * 24 * HOUR
CHECK_SECONDS = 300             # for the whole check, in Orca
PLACES = ("/opt/homebrew/bin", "/usr/local/bin", str(Path.home() / ".local" / "bin"))


class InTheWay(Exception):
    """Why there's no update now, in plain words."""


class Busy(InTheWay):
    """The crew is at work."""


def run(*command, seconds=60):
    """(exit code, output), or (None, "") without an answer."""
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_SSH_COMMAND": "ssh -oBatchMode=yes", "GH_PROMPT_DISABLED": "1"}
    try:
        done = subprocess.run(command, cwd=ROOT, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              errors="replace", timeout=seconds)
        return done.returncode, done.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return None, ""


def git(*command, seconds=60):
    return run("git", *command, seconds=seconds)


def repository():
    """owner/name on GitHub that this copy came from, or None."""
    found = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$", git("remote", "get-url", "origin")[1])
    return found[1] if found else None


def contains(newer, older):
    return git("merge-base", "--is-ancestor", older, newer)[0] == 0


# ---------------------------------------------------------------- is there a new version, and can it be taken


def new_version():
    """The commit of the newest release, or None when there's nothing newer than what is here."""
    if install_bots.main_copy():
        raise InTheWay("This is a temporary copy of CrewControl. Only the main folder is updated")
    source = repository()
    if not source:
        raise InTheWay("This copy of CrewControl didn't come from a GitHub address")
    if git("fetch", "--quiet", "origin", f"+refs/heads/{BRANCH}:refs/remotes/origin/{BRANCH}")[0] != 0:
        raise InTheWay("GitHub couldn't be reached")
    newest = f"refs/remotes/origin/{BRANCH}"
    release = newest_release(source)
    if release is None or contains("HEAD", release):
        return None
    if not contains(newest, release):
        raise InTheWay("The newest release isn't part of CrewControl's main version")
    if git("symbolic-ref", "--short", "HEAD")[1] != BRANCH or not contains(release, "HEAD"):
        raise InTheWay("This copy of CrewControl has changes of its own, and a new version would clash with them")
    return release


def newest_release(source):
    """Its commit, or None when there's no release yet."""
    code, name = run("gh", "api", f"repos/{source}/releases?per_page=30", "--jq",
                     '[.[] | select((.draft or .prerelease) | not)] | max_by(.published_at) | .tag_name // ""')
    if code != 0:
        raise InTheWay("GitHub didn't say which release is the newest")
    if not name:
        return None
    if not NAME.fullmatch(name):
        raise InTheWay("The newest release has a name that isn't one of CrewControl's")
    tag = f"refs/tags/{name}"
    if git("fetch", "--quiet", "origin", f"+{tag}:{tag}")[0] != 0:
        raise InTheWay("The newest release couldn't be fetched from GitHub")
    return git("rev-parse", f"{tag}^{{commit}}")[1]


def at_work():
    """The crew's bots that are busy, their workers included. None when Orca didn't say."""
    answer = install_bots.ask([this_computer.orca() or "orca", "worktree", "ps", "--limit", "10000", "--json"])
    places = (install_bots.result_of(answer)[0] or {}).get("worktrees")
    if not isinstance(places, list):
        return None
    return sorted({place["bot"] for place in places if place.get("bot") in install_bots.BOTS
                   and any(agent.get("state") == "working" for agent in place.get("agents") or [])})


def take(version, state, may_interrupt):
    if git("status", "--porcelain", "--untracked-files=no") != (0, ""):
        raise InTheWay("Somebody changed CrewControl's files here, and those changes aren't saved in git")
    busy = at_work()
    if busy is None:        # without Orca the bots can't get their new instructions either
        raise InTheWay("Orca didn't answer")
    if busy and not may_interrupt:
        raise Busy(f"The crew is at work ({', '.join(busy)}). The update waits for a quiet moment")
    before = git("rev-parse", "HEAD")[1]
    state["unfinished"] = before        # first, so a computer that stops halfway goes on from here
    write(state)
    if git("merge", "--ff-only", "--quiet", version)[0] != 0:
        del state["unfinished"]
        write(state)
        raise InTheWay("git couldn't add the new version to this copy")
    clear(state)


def finish(state):
    """Run the new version's own set-up, so that it does whatever that version needs."""
    _code, said = run(sys.executable, str(ROOT / "scripts" / "setup_crew.py"), "--yes", "--json", seconds=150)
    try:
        steps = json.loads(said)["steps"]
    except (ValueError, KeyError, TypeError):
        raise InTheWay("The new version is here, but its set-up stopped with a mistake") from None
    restart_crew_view()
    left = "; ".join(step["title"] for step in steps if step["state"] == "todo" and step["id"] != "updates")
    if left:
        raise InTheWay(f"The new version is here, but the crew isn't ready: {left}")
    state["last"] = {"from": state.pop("unfinished"), "to": git("rev-parse", "HEAD")[1], "at": int(time.time())}
    clear(state)
    write(state)


def restart_crew_view():
    """Only a page that was on. One that doesn't come back is started again the next time somebody asks for it."""
    launcher = [sys.executable, str(ROOT / "crew_view" / "launch.py")]
    try:
        pages = json.loads(run(*launcher, "status", "--json")[1])["pages"]
    except (ValueError, KeyError, TypeError):
        return
    for page in pages:
        if page["state"] == "older version" and page["app"] in [name for name, _folder, _facts in apps()]:
            run(*launcher, "start", page["app"], "--json")


# ---------------------------------------------------------------- the apps' own block lists


def apps():
    """(name, folder, facts file) of each app. The name is the one in projects.md, which crew view goes by."""
    try:
        lines = (ROOT / ".local" / "projects.md").read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError):
        return
    for row in filter(None, map(projects.facts_of, lines)):
        folder = row[1].expanduser().parent.parent
        if row[1].is_absolute() and folder.is_dir():
            yield row[0], folder, row[1].expanduser()


def missing_on_github(folder, facts):
    """Workers start from the branch the crew builds on, as it is on GitHub. The app's own folder can be far behind it."""
    branch = crewcontrol.load_profile(projects.profile_in(facts.read_text(encoding="utf-8"))).branches.staging
    git("-C", str(folder), "fetch", "--quiet", "origin", f"+refs/heads/{branch}:refs/remotes/origin/{branch}")
    code, said = git("-C", str(folder), "show", f"refs/remotes/origin/{branch}:.claude/settings.json")
    have = json.loads(said)["permissions"]["deny"] if code == 0 else []
    return [rule for rule in install_bots.blocked_actions() if rule not in have]


def older_lists():
    """The apps whose coding workers don't have the newest block list yet. That file is in the app's own repository,
    so an update here can't change it."""
    found = []
    for name, folder, facts in apps():
        try:
            if missing_on_github(folder, facts) if (folder / ".git").exists() else install_bots.missing_blocks(folder)[1]:
                found.append(name)
        except (OSError, ValueError, KeyError, AttributeError, TypeError):
            found.append(name)
    return found


# ---------------------------------------------------------------- what is remembered between two checks


def record():
    return ROOT / ".local" / "updates.json"


def read():
    try:
        state = json.loads(record().read_text(encoding="utf-8"))
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}


def write(state):
    record().parent.mkdir(exist_ok=True)
    new = record().with_suffix(".new")
    new.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    new.replace(record())


def clear(state):
    """Nothing is in the way any more."""
    for key in ("since", "why", "told"):
        state.pop(key, None)


# ---------------------------------------------------------------- the commands


def update(state, may_interrupt):
    """What happened, in one line."""
    if "unfinished" not in state:
        version = new_version()
        if version is None:
            clear(state)
            write(state)
            return "CrewControl is up to date"
        take(version, state, may_interrupt)
    finish(state)
    return f"CrewControl was updated to {state['last']['to'][:7]}"


def cmd_check():
    state, now = read(), int(time.time())
    waited = now - state.get("since", now)
    last = state.get("last")
    try:
        said = update(state, may_interrupt=waited >= WAIT_FOR_QUIET)
    except InTheWay as reason:
        if "since" not in state:
            state["since"] = now
        state["why"] = str(reason)
        limit = TELL_UNFINISHED if "unfinished" in state else TELL_AFTER
        tell = not isinstance(reason, Busy) and now - state["since"] >= limit and now - state.get("told", 0) >= TELL_AGAIN
        if tell:
            state["told"] = now
        write(state)
        print(reason)
        return 0 if tell else 1
    print(said)
    return 0 if state.get("last") != last and older_lists() else 1


def cmd_now():
    state = read()
    try:
        print(update(state, may_interrupt=True))
    except InTheWay as reason:
        if "unfinished" in state:
            state.setdefault("since", int(time.time()))
            state["why"] = str(reason)
            write(state)
        print(reason)
        return 1
    return cmd_status()


def cmd_status():
    state = read()
    code, version = git("log", "-1", "--format=%h of %cs")
    print(f"This is version {version}." if code == 0 else "The version here couldn't be read.")
    if "last" in state:
        print(f"The last update was on {time.strftime('%Y-%m-%d at %H:%M', time.localtime(state['last']['at']))}.")
    if "why" in state:
        print(f"In the way of an update: {state['why']}.")
    behind = older_lists()
    if behind:
        print(f"The coding workers of {', '.join(behind)} don't have the newest list of blocked actions. The owner can open a "
              'chat in the CrewControl project in Orca and say: "Bring the block lists of my apps up to date."')
    return 1 if "why" in state or behind else 0


def automation():
    """Hourly, at a minute when the roll calls and the sweep don't run."""
    script = [python_command(), str(ROOT / "scripts" / "update.py")]
    return shlex.join(["orca", "automations", "create", "--name", "crewcontrol-updates", "--bot", install_bots.CONTACT,
                       "--trigger", "17 * * * *", "--precheck", shlex.join([*script, "check"]),
                       "--precheck-timeout", str(CHECK_SECONDS), "--prompt",
                       f"Automatic updates of CrewControl: the owner has to know something. Run `{shlex.join([*script, 'status'])}` "
                       "and tell the owner what it says, in plain words, with what they can do: open a chat in the CrewControl "
                       'project in Orca and say "Update the crew", or the words it gives. Change nothing yourself.'])


def cmd_automation():
    print(automation())
    return 0


COMMANDS = {"check": cmd_check, "now": cmd_now, "status": cmd_status, "automation": cmd_automation}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=COMMANDS)
    args = parser.parse_args(argv)
    # An automation starts from an app, not from a terminal, and may not have the folders orca and gh are in.
    have = os.environ.get("PATH", os.defpath).split(os.pathsep)
    os.environ["PATH"] = os.pathsep.join([*have, *(place for place in PLACES if place not in have)])
    return COMMANDS[args.command]()


if __name__ == "__main__":
    sys.exit(main())
