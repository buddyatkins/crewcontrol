#!/usr/bin/env python3
"""Codex coding worker checks and the three allowed writes to GitHub (D-101).

Run in the ticket workspace with its profile and key. Without a verb this checks
the fence, the current mark and the plan. For "open" and "update" pipe the pull
request body on standard input. No shell command comes from the worker.
"""

import argparse
import fnmatch
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "xcode_turn")]
import codex_agents  # noqa: E402
import crewcontrol as cc  # noqa: E402
import install_bots  # noqa: E402
import ledger  # noqa: E402
import projects  # noqa: E402
import snapshot  # noqa: E402
import this_computer  # noqa: E402


def check_fence():
    if cc.XCODE_LOCK.exists():
        pid = os.getpid()
        if not (cc.on_a_mac() and (cc.XCODE_LOCK.parent / "marks").exists() and os.environ.get("CREW_FENCED")
                and codex_agents.fenced(pid) and codex_agents.seat_denied(pid) is True):
            raise cc.PolicyError("Codex needs its starter and the fence without a seat. Stop and tell the Builder")


def probe():
    """Run in a new Orca Codex chat while the lock is on. Never takes the seat."""
    import seat
    if not cc.XCODE_LOCK.exists():
        raise cc.PolicyError("The Xcode lock isn't on")
    check_fence()
    try:
        seat.nobody_outside(seat.FOLDER, seat.crew_folders())
    except seat.NotClean as error:
        raise cc.PolicyError(str(error)) from None
    print("Codex is fenced without a seat. No agent is keeping the seat closed.")


def check(profile, events, ticket):
    state = snapshot.crew_state(events)
    work = ledger.Board(events).tickets.get(ticket)
    if (not profile.codex_without_xcode or ledger.seat_needs(events).get(ticket) is not False):
        raise cc.PolicyError("This ticket needs a Claude worker. Stop and tell the Builder")
    if (not work or work["state"] in ledger.CLOSED or profile.paused or not profile.crews["build"]
            or not profile.crews["review"] or state != "working" and not (state == "wrapping_up" and work["pr"])):
        raise cc.PolicyError("Work on this ticket is stopped")
    limits = snapshot.orca("account", "list").get("rateLimits")
    now = datetime.now(timezone.utc)
    usage, times, _ = snapshot.plan_usage(limits, now, ("codex",))
    reading = cc.parse_snapshot({"plan_usage_percent": usage, "plan_usage_read_at": times})
    reasons = cc._plan_reasons(profile, reading, "codex", now)
    if reasons:
        raise cc.PolicyError(reasons[0])


def git(*words):
    program = this_computer.which("git")
    if not program:
        raise cc.PolicyError("Git isn't installed")
    result = subprocess.run([program, *words], capture_output=True, text=True)
    if result.returncode:
        raise cc.PolicyError("Git couldn't verify the workspace or commits")
    return result.stdout.strip()


def publication(args, profile, events, app):
    started = next((e for e in reversed(events) if e["event"] == "ticket_started" and e.get("ticket") == args.ticket), {})
    branch = started.get("branch")
    if started.get("provider") != "codex" or not branch:
        raise cc.PolicyError("The Builder must first record the Codex worker and its branch")
    if Path(git("rev-parse", "--path-format=absolute", "--git-common-dir")).resolve() != (app / ".git").resolve() \
            or Path(git("rev-parse", "--show-toplevel")).resolve() == app:
        raise cc.PolicyError("Use the ticket's own worktree")
    branches = profile.branches
    protected = {"main", "master", "develop", branches.staging, branches.production}
    quick = ledger.Board(events).tickets[args.ticket]["quick_fix"]
    if (branch in protected or branches.is_feature(branch) or branch.startswith(("-", "refs/"))
            or not re.fullmatch(r"[\w./-]+", branch) or branches.is_hotfix(branch) != quick
            or not quick and branch != git("branch", "--show-current")):
        raise cc.PolicyError("That isn't an allowed ticket branch")
    repo = profile.repository
    if not repo or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise cc.PolicyError("The profile needs the app's repository")
    if args.verb == "push":
        remote = git("remote", "get-url", "--push", "--all", "origin")
        if not re.fullmatch(r"(?:https://github.com/|git@github.com:|ssh://git@github.com/)" + re.escape(repo)
                            + r"(?:\.git)?", remote, re.I):
            raise cc.PolicyError("The push destination doesn't match the app")
        names = git("log", "--format=", "--name-only", "-m", "-z", "HEAD", "--not", "--remotes=origin")
        if any(re.search(r"(^|/)(\.env(\..*)?|id_rsa|id_ed25519|credentials|.*\.(key|p8|p12|pem))$", name, re.I)
               and not name.endswith(".env.example") for name in names.split("\0")):
            raise cc.PolicyError("A commit has a possible secret file. Tell the Builder without printing it")
        return ["git", "push", "origin", f"HEAD:refs/heads/{branch}"]
    if args.verb == "open":
        if not args.title or not args.base or not (args.base == branches.production if quick else
                                  args.base == branches.staging or branches.is_feature(args.base)):
            raise cc.PolicyError("Give the pull request title and the ticket's target branch")
        return ["gh", "pr", "create", "--repo", repo, "--head", branch, "--base", args.base,
                "--title", args.title, "--body-file", "-"]
    return ["gh", "pr", "edit", branch, "--repo", repo, "--body-file", "-"]


def allowed(command):
    """The shared worker list, including local additions. Never echo the command or a private rule."""
    for rule in install_bots.blocked_actions():
        pattern = rule[5:-1]
        if pattern.endswith(":*"):
            pattern = pattern[:-2] + "*"
        if rule == "Bash" or rule.startswith("Bash(") and fnmatch.fnmatchcase(" ".join(command), pattern):
            raise cc.PolicyError("The crew's block list refused this command")
    program = this_computer.which(command[0])
    if not program:
        raise cc.PolicyError("The command isn't installed")
    return [program, *command[1:]]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", action="store_true", help="check the running Codex and the seat without using it")
    parser.add_argument("profile", nargs="?")
    parser.add_argument("ticket", nargs="?")
    parser.add_argument("verb", nargs="?", metavar="verb", choices=("push", "open", "update"))
    parser.add_argument("--base")
    parser.add_argument("--title")
    args = parser.parse_args(argv)
    try:
        if args.probe:
            probe()
            return 0
        if not args.profile or not args.ticket:
            parser.error("give the profile and ticket")
        check_fence()
        profile = cc.load_profile(args.profile)
        app = projects.folder_of(args.profile)
        events = snapshot.read_ledger(app / ".crewcontrol" / "ledger.jsonl")
        check(profile, events, args.ticket)
        if args.verb:
            command = allowed(publication(args, profile, events, app))
            return subprocess.run(command).returncode
        print("Codex may work without the seat")
        return 0
    except (OSError, snapshot.SourceError, ValueError) as error:
        print(str(error) if isinstance(error, cc.PolicyError) else "Couldn't verify this work. Stop and tell the Builder",
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
