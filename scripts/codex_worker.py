#!/usr/bin/env python3
"""Codex coding checks and the Claude Builder's three writes to GitHub (D-101).

Run in the ticket workspace with its profile and key. Without a verb this checks
the fence, the current mark and the plan. Only the Builder publishes, with
--head and the full commit from the handoff. For "open" and "update" pipe the pull
request body on standard input. No shell command comes from the worker.
"""

import argparse
import fnmatch
import os
import re
import subprocess
import sys
import tempfile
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


def check_fence(publishing=False):
    if publishing:
        if cc.on_a_mac() and (codex_agents.seat_denied(os.getpid()) is not False or
                              cc.XCODE_LOCK.exists() and not codex_agents.fenced(os.getpid())):
            raise cc.PolicyError("Only the Claude Builder or Reviewer publishes after the worker hands over")
        return
    if cc.XCODE_LOCK.exists():
        if any(name in os.environ for name in ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN",
                                               "SSH_AUTH_SOCK", "GIT_ASKPASS", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT")):
            raise cc.PolicyError("A sign-in or helper may have returned after the starter. Stop and tell the Builder")
        pid = os.getpid()
        if not (cc.on_a_mac() and (cc.XCODE_LOCK.parent / "marks").exists() and os.environ.get("CREW_FENCED")
                and codex_agents.fenced(pid) and codex_agents.seat_denied(pid) is True
                and codex_agents.permission(pid, b"com.apple.securityd", b"mach-lookup", 2) == 1):
            raise cc.PolicyError("Codex needs its starter and the fence without a seat. Stop and tell the Builder")


def probe():
    """Run in a new Orca Codex chat while the lock is on. Never takes the seat."""
    import seat
    if not cc.XCODE_LOCK.exists():
        raise cc.PolicyError("The Xcode lock isn't on")
    old = codex_agents.outside(seat.heavy_run.processes(), seat.crew_folders(), seat.works_in, seat.living, old_fences=True)
    if old is None or old:
        raise cc.PolicyError("Check older Codex chats with the owner. " + (", ".join(old) if old else "Unknown folders"))
    check_fence()
    try:
        seat.nobody_outside(seat.FOLDER, seat.crew_folders())
    except seat.NotClean as error:
        raise cc.PolicyError(str(error)) from None
    print("Codex is fenced without a seat. No agent is keeping the seat closed.")


def check(profile, events, ticket, agent="codex"):
    state = snapshot.crew_state(events)
    work = ledger.Board(events).tickets.get(ticket)
    if (not profile.codex_without_xcode or ledger.seat_needs(events).get(ticket) is not False):
        raise cc.PolicyError("This ticket needs a Claude worker. Stop and tell the Builder")
    if (not work or work["state"] in ledger.CLOSED or profile.paused or not profile.crews["build"]
            or not profile.crews["review"] or state != "working" and not (state == "wrapping_up" and work["pr"])):
        raise cc.PolicyError("Work on this ticket is stopped")
    limits = snapshot.orca("account", "list").get("rateLimits")
    now = datetime.now(timezone.utc)
    usage, times, _ = snapshot.plan_usage(limits, now, (agent,))
    reading = cc.parse_snapshot({"plan_usage_percent": usage, "plan_usage_read_at": times})
    # D-102. Publishing a Codex handoff starts no Claude worker. Still require a fresh reading.
    publishing_at_cap = agent == "claude" and profile.codex_review_at_cap
    reasons = cc._plan_reasons(profile, reading, agent, now, enforce_cap=not publishing_at_cap)
    if reasons:
        raise cc.PolicyError(reasons[0])


def git(options, *words):
    result = subprocess.run(["git", *words], **options, capture_output=True, text=True)
    if result.returncode:
        raise cc.PolicyError("Git couldn't verify the workspace, origin or commits")
    return result.stdout.strip()


def isolated(directory, app):
    """A temporary bare repository. No checkout, hooks, worktree or inherited Git settings.
    Git and gh (including their children) get the same closed set of Git options.
    """
    here = Path(directory)
    places = [path for path in os.get_exec_path() if os.path.isabs(path)
              and not any(Path(path).resolve().is_relative_to(root) for root in (app, Path.cwd()))
              and not this_computer.on_windows_drive(path)]
    env = {key: os.environ[key] for key in ("HOME", "TMPDIR", "LANG", "LC_ALL") if key in os.environ}
    env.update(PATH=os.pathsep.join(places), GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_NO_REPLACE_OBJECTS="1", GIT_ALLOW_PROTOCOL="https", GIT_TERMINAL_PROMPT="0",
               GIT_SSH_COMMAND="false", GH_PROMPT_DISABLED="1", GH_HOST="github.com")
    settings = [("core.hooksPath", os.devnull), ("core.fsmonitor", "false"), ("credential.helper", ""),
                ("credential.helper", "!gh auth git-credential"), ("http.followRedirects", "false")]
    env["GIT_CONFIG_COUNT"] = str(len(settings))
    for i, (key, value) in enumerate(settings):
        env[f"GIT_CONFIG_KEY_{i}"] = key
        env[f"GIT_CONFIG_VALUE_{i}"] = value
    (here / "HEAD").write_text("ref: refs/heads/unused\n")
    (here / "refs").mkdir()
    (here / "objects").mkdir()
    (here / "config").write_text("[core]\n  bare = true\n")
    return {"cwd": here, "env": env}


def check_origin(profile, options, app):
    repo = profile.repository
    if not repo or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise cc.PolicyError("The profile needs the app's repository")
    # Read only the two literal addresses. Never load this file as the Builder's Git settings.
    config = app / ".git" / "config"
    if config.resolve() != config:
        raise cc.PolicyError("Expected the app's own Git settings")
    rows = git(options, "config", "--file", str(config), "--no-includes", "--get-regexp", r"^remote\.origin\.(push)?url$")
    names = []
    for row in rows.splitlines():
        key, _, address = row.partition(" ")
        names.append(key)
        if not re.fullmatch("https://github.com/" + re.escape(repo) + r"(?:\.git)?", address, re.I):
            raise cc.PolicyError("Both origin addresses must be the app on GitHub over HTTPS. SSH is unsupported")
    if sorted(names) not in (["remote.origin.url"], ["remote.origin.pushurl", "remote.origin.url"]):
        raise cc.PolicyError("Expected just one HTTPS origin for the app")
    return repo


def attach_ticket(options, app, repo):
    """Share only objects and refs with the app. Confirm both ends of the worktree link."""
    common = app / ".git"
    link = Path.cwd() / ".git"
    if link.is_symlink() or not link.is_file():
        raise cc.PolicyError("Use the ticket's own worktree")
    marker = link.read_text().strip()
    meta = (link.parent / marker.removeprefix("gitdir: ")).resolve()
    if (not marker.startswith("gitdir: ") or meta.parent != common / "worktrees"
            or (meta / (meta / "commondir").read_text().strip()).resolve() != common
            or (meta / (meta / "gitdir").read_text().strip()).resolve() != link):
        raise cc.PolicyError("The ticket workspace doesn't match the app")
    here = options["cwd"]
    head = (meta / "HEAD").read_text().strip()
    if not re.fullmatch(r"ref: refs/heads/[\w./-]+", head):
        raise cc.PolicyError("The ticket needs its own branch")
    (here / "HEAD").write_text(head + "\n")
    for name in ("refs/heads", "refs/remotes", "packed-refs"):
        if (common / name).exists():
            (here / name).symlink_to(common / name)
    options["env"]["GIT_ALTERNATE_OBJECT_DIRECTORIES"] = str(common / "objects")
    with (here / "config").open("a") as out:
        out.write(f'[remote "origin"]\n  url = https://github.com/{repo}.git\n')


def publication(args, profile, events, app, options):
    started = next((e for e in reversed(events) if e["event"] == "ticket_started" and e.get("ticket") == args.ticket), {})
    branch = started.get("branch")
    if started.get("provider") != "codex" or started.get("codex_without_xcode") is not True or not branch:
        raise cc.PolicyError("The Builder must first record the Codex worker and its branch")
    repo = check_origin(profile, options, app)
    attach_ticket(options, app, repo)
    branches = profile.branches
    protected = {"main", "master", "develop", branches.staging, branches.production}
    quick = ledger.Board(events).tickets[args.ticket]["quick_fix"]
    if (branch in protected or branches.is_feature(branch) or branch.startswith(("-", "refs/"))
            or not re.fullmatch(r"[\w./-]+", branch) or branches.is_hotfix(branch) != quick
            or not quick and branch != git(options, "branch", "--show-current")):
        raise cc.PolicyError("That isn't an allowed ticket branch")
    if not re.fullmatch("[0-9a-f]{40}", args.head or "") or git(options, "rev-parse", "HEAD") != args.head:
        raise cc.PolicyError("Give --head with the full commit the worker handed over. It must still be HEAD")
    if args.verb == "push":
        names = git(options, "log", "--format=", "--name-only", "-m", "-z", "HEAD", "--not", "--remotes=origin")
        secret = re.compile(r"(^|/)(\.env(\..*)?|id_rsa|id_ed25519|credentials(\.json)?|hosts\.yml|auth\.json|"
                            r"\.netrc|\.git-credentials|.*\.(key|p8|p12|pem))$", re.I)
        if any(secret.search(name) and Path(name).name != ".env.example" for name in names.split("\0")):
            raise cc.PolicyError("A commit has a possible secret file. Tell the Builder without printing it")
        return ["git", "push", "--no-follow-tags", "origin", f"{args.head}:refs/heads/{branch}"]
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
    return command   # subprocess uses the isolated PATH


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-origin", action="store_true", help="check HTTPS locally without showing the remote")
    parser.add_argument("--probe", action="store_true", help="check the running Codex and the seat without using it")
    parser.add_argument("profile", nargs="?")
    parser.add_argument("ticket", nargs="?")
    parser.add_argument("verb", nargs="?", metavar="verb", choices=("push", "open", "update"))
    parser.add_argument("--head")
    parser.add_argument("--base")
    parser.add_argument("--title")
    args = parser.parse_args(argv)
    try:
        if args.probe:
            probe()
            return 0
        if args.check_origin and args.profile:
            with tempfile.TemporaryDirectory() as directory:
                app = projects.folder_of(args.profile)
                check_origin(cc.load_profile(args.profile), isolated(directory, app), app)
            print("Both origin addresses match the app over HTTPS")
            return 0
        if not args.profile or not args.ticket:
            parser.error("give the profile and ticket")
        check_fence(bool(args.verb))
        profile = cc.load_profile(args.profile)
        app = projects.folder_of(args.profile)
        events = snapshot.read_ledger(app / ".crewcontrol" / "ledger.jsonl")
        check(profile, events, args.ticket, "claude" if args.verb else "codex")
        if args.verb:
            with tempfile.TemporaryDirectory() as directory:
                options = isolated(directory, app)
                command = allowed(publication(args, profile, events, app, options))
                return subprocess.run(command, **options).returncode
        print("Codex may work without the seat")
        return 0
    except (OSError, snapshot.SourceError, ValueError) as error:
        print(str(error) if isinstance(error, cc.PolicyError) else "Couldn't verify this work. Stop and tell the Builder",
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
