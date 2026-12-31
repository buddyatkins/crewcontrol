#!/usr/bin/env python3
"""Propose the eight CrewControl bots to Orca and install their souls.

    python3 scripts/install_bots.py plan [<profile>] # print the `orca bot create --offer` commands
    python3 scripts/install_bots.py install [--yes]  # copy bots/<bot>/SOUL.md into Orca (dry run without --yes)
    python3 scripts/install_bots.py check            # compare installed souls and block lists with this repo
    python3 scripts/install_bots.py block <project>  # add the block list to a project, for the coding workers

Orca only writes SOUL.md when it is missing, so `install` overwrites it on purpose,
after backing up any existing copy. It also adds the actions in
bots/shared/blocked-actions.json to the deny list in the bot's .claude/settings.json,
which holds even with full access. The bots with one chat for everything get a limit on
its length, and every bot is told to check its soul and the record after a chat was shortened (D-076). Other
settings there are kept.

`./setup` runs all of this for you. The bots come from crew.toml. {{CREWCONTROL}} in a soul
becomes this folder. A bot that has one of our names but isn't ours is left alone, unless you
add `--replace <Name>`. An optional .local/blocked-actions.json, {"every_bot": [...]}, adds
actions to block on this computer only.
"""

import argparse
import contextlib
import datetime
import json
import os
import shlex
import shutil
import signal
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import crewcontrol  # noqa: E402
import this_computer  # noqa: E402


def load_crew(path=ROOT / "crew.toml"):
    """The crew file, with the contact bot first: it's the one that proposes the others."""
    crew = tomllib.loads(path.read_text(encoding="utf-8"))
    crew["bot"].sort(key=lambda bot: bot["name"] != crew["contact"])
    return crew


CREW = load_crew()
CONTACT = CREW["contact"]
# Orca bot name (also the @mention used in the souls) -> (soul folder, profile role)
BOTS = {bot["name"]: (bot["folder"], bot["role"]) for bot in CREW["bot"]}
DEFAULT_PROFILE = ROOT / "examples" / "profile.toml"
PERSONAL_BLOCKS = ROOT / ".local" / "blocked-actions.json"
DEFAULT_BOTS_DIR = Path.home() / ".orca" / "bots"
CHECK_SECONDS = 8
NOT_OURS = "has instructions of its own"
# Every bot's chat is shortened early (D-076, D-106). Claude Code does it 35,000 to 40,000 tokens before this number, and
# a chat that was just shortened already holds 60,000 to 80,000.
CHAT_TOKENS = 180_000
OLD_CHAT_TOKENS = (120_000,)     # ours before: too tight, so it is replaced
OUTPUT_CHARS = 12_000            # a command's longer output goes to a file, and the chat gets its first lines (D-106)
HOOK_MARK = "CrewControl: "      # how we recognise our own hook
# First lines our souls had before. A bot made from an old card may still have only that.
OLD_PURPOSES = (
    "Coordinate coding workers so each ready ticket becomes one pull request with passing checks, fixed in place until "
    "the Reviewer passes it.",
    "Work with the owner, in words and pictures, to turn an idea into an approved design doc the engineering crew can "
    "build from.",
    "Run an approved ticket set to done within policy, keep the owner informed in plain language, and be the owner's "
    "single contact once the plan is approved.",
    "Run an approved ticket set to done within policy, manage every handoff between the building bots, and prepare the "
    "cards the Product Owner brings to the owner.",
    "Check every pull request, try to break it, return one verdict per head, and at the end show the owner's acceptance "
    "examples working.",
    "Check every pull request, try to break it, return one verdict per head, and give each whole feature an integration "
    "verdict before it reaches staging.",
)


class BlockListError(OSError):
    """This computer's own block list can't be used. An OSError, so new_project.py reports it as it is."""


def soul_path(folder):
    return ROOT / "bots" / folder / "SOUL.md"


def purpose(folder):
    return soul_path(folder).read_text(encoding="utf-8").splitlines()[0].strip()


def soul(folder):
    """A bot's soul as it's installed: with the real path of this folder. From a temporary copy, that of the main one."""
    return soul_path(folder).read_text(encoding="utf-8").replace("{{CREWCONTROL}}", str(main_copy() or ROOT)).encode()


def main_copy():
    """The main folder when this one is a temporary copy (a git worktree), else None."""
    link = ROOT / ".git"
    if not link.is_file():
        return None
    main, found, _ = link.read_text(encoding="utf-8").strip().removeprefix("gitdir: ").partition("/.git/worktrees/")
    return Path(main) if found else None


def ask(command, env=None):
    """(exit code, what it said, its errors), or None without an answer in time."""
    env = {k: v for k, v in (env or os.environ).items() if k not in ("ORCA_ENVIRONMENT", "ORCA_PAIRING_CODE")}
    try:
        # Its own group, so whatever it started stops with it. From /, so no folder's own settings count.
        child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 text=True, errors="replace", env=env, cwd="/", start_new_session=True)
    except OSError:
        return None
    try:
        out, err = child.communicate(timeout=CHECK_SECONDS)
        return child.returncode, out, err
    except subprocess.TimeoutExpired:
        with contextlib.suppress(OSError):
            os.killpg(child.pid, signal.SIGKILL)
        child.stdout.close()
        child.stderr.close()
        child.wait()
        return None


def result_of(answer):
    """What `orca ... --json` answered: (result, error code). Both None when there was no clear answer."""
    try:
        data = json.loads(answer[1])
        if data["ok"] is True:
            return data["result"], None
        return None, data["error"]["code"]
    except (TypeError, ValueError, KeyError):
        return None, None


def bots_in(answer):
    """The bots Orca has, id -> what it says about each, from `orca bot list --json`. None when it didn't say."""
    try:
        return {bot["id"]: bot for bot in result_of(answer)[0]["bots"] if bot["name"]}
    except (TypeError, KeyError):
        return None


def installed_dirs(bots_dir, listed=None):
    """Map Orca bot name -> its folder, read from each bot.json. When Orca said which bots it has, only those count:
    a folder that a deleted bot left behind can have the same name."""
    found = {}
    for meta in sorted(bots_dir.glob("*/bot.json")):
        try:
            data = json.loads(meta.read_text())
            name = data.get("name") if listed is None else listed.get(data.get("id"), {}).get("name")
        except (OSError, ValueError, AttributeError, TypeError):
            continue
        if name:
            found[name] = meta.parent
    return found


def left_behind(bots_dir, listed):
    """Folders with one of our names that belong to no bot in Orca."""
    live = set(installed_dirs(bots_dir, listed).values())
    folders = []
    for meta in sorted(bots_dir.glob("*/bot.json")):
        with contextlib.suppress(OSError, ValueError, AttributeError, TypeError):
            if meta.parent not in live and json.loads(meta.read_text()).get("name") in BOTS:
                folders.append(meta.parent)
    return folders


def is_ours(name, folder):
    """Is this the crew's own bot, or a new one with nothing in it yet? Anything else may be somebody's own work."""
    path = folder / "SOUL.md"
    if not path.exists():
        return True
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = [" ".join(line.split()) for line in text.splitlines() if line.strip()]
    title = BOTS[name][0].replace("-", " ").title()
    if f"# {title}" in lines[:3] and all(word in text.lower() for word in ("crewcontrol", "ledger")):
        return True         # this version or an older one
    # What Orca writes for a new bot: its name, the Identity line, and sometimes one standard rule.
    if lines and lines[0] in (f"# {name}", f"# {title}"):
        del lines[0]
    if lines and lines[0] in (purpose(BOTS[name][0]), *OLD_PURPOSES):
        return True         # whatever follows: after its first chat, a new bot adds how it works by itself
    if len(lines) >= 2 and lines[-2] == "## Never" and lines[-1].startswith("- Change anything (") \
            and "until my owner says I can" in lines[-1]:
        del lines[-2:]
    return lines in ([], [f"Describe {name} here: what it is for, how it talks, and what it must never do."])


def nothing_to_replace(names, found):
    """What to say about each --replace that has nothing to do."""
    return [f"{name}: nothing to replace, because " + ("it's the crew's own bot already" if name in found else
                                                       "there is no bot with that name")
            for name in dict.fromkeys(names) if name not in found or is_ours(name, found[name])]


def lookalikes(names):
    """Our missing names -> the name in the way. Orca sees no difference between Designer and designer."""
    found = {}
    for ours in BOTS:
        if ours not in names:
            found |= {ours: other for other in sorted(names) if other.lower() == ours.lower()}
    return found


def personal_blocks():
    """This computer's own rules. A file with a mistake in it stops everything: skipping it would block too little."""
    if not PERSONAL_BLOCKS.exists():
        return []
    try:
        rules = json.loads(PERSONAL_BLOCKS.read_text(encoding="utf-8"))["every_bot"]
        if isinstance(rules, list) and all(isinstance(rule, str) for rule in rules):
            return rules
    except (ValueError, KeyError, TypeError):
        pass
    raise BlockListError(f'{PERSONAL_BLOCKS} should look like {{"every_bot": ["Bash(...)"]}}')


def blocked_actions(name=None):
    """The deny rules for a bot. Coding workers (name=None) get the strictest list."""
    rules = json.loads((ROOT / "bots" / "shared" / "blocked-actions.json").read_text())
    merges = name in ("ProjectManager", "Release")
    return rules["every_bot"] + personal_blocks() + ([] if merges else rules["not_project_manager_or_release"])


def missing_blocks(folder, name=None):
    """Return (settings, rules not yet blocked) for a bot or project folder."""
    path = folder / ".claude" / "settings.json"
    settings = json.loads(path.read_text()) if path.exists() else {}
    have = settings.get("permissions", {}).get("deny", [])
    return settings, [rule for rule in blocked_actions(name) if rule not in have]


def reread_hook(folder):
    """Orca sends the soul again after a chat was shortened, but only with the next message. This covers the time until then."""
    text = (f"{HOOK_MARK}this chat was just shortened. If you can't see your SOUL.md in full in this chat, read "
            f"{folder / 'SOUL.md'} before you do anything else. Then read the crew state, the ledger and GitHub again for whatever you "
            "were doing. Go by those, not by the summary, and never do the same work twice.")
    return {"matcher": "compact", "hooks": [{"type": "command", "command": f"echo {shlex.quote(text)}"}]}


def is_our_hook(entry):
    return any(HOOK_MARK in hook.get("command", "") for hook in entry.get("hooks", []))


def with_chat_settings(settings, folder):
    """A copy of a bot's settings with its chat's limits and the hook. A lower limit somebody chose is kept."""
    new = json.loads(json.dumps(settings))
    limit = new.get("autoCompactWindow")
    if not (isinstance(limit, int) and limit <= CHAT_TOKENS and limit not in OLD_CHAT_TOKENS):
        new["autoCompactWindow"] = CHAT_TOKENS
    output = new.get("bashOutputMaxChars")
    if not (isinstance(output, int) and output <= OUTPUT_CHARS):
        new["bashOutputMaxChars"] = OUTPUT_CHARS
    hooks = new.setdefault("hooks", {})
    others = [entry for entry in hooks.get("SessionStart", []) if not is_our_hook(entry)]
    hooks["SessionStart"] = [*others, reread_hook(folder)]
    return new


def chat_settings_missing(folder, name):
    settings = missing_blocks(folder, name)[0]
    return with_chat_settings(settings, folder) != settings


def add_chat_settings(folder, name):
    settings = missing_blocks(folder, name)[0]
    new = with_chat_settings(settings, folder)
    if new != settings:
        path = folder / ".claude" / "settings.json"
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(new, indent=2) + "\n")
    return new != settings


def state_of(name, found):
    """How a bot compares with this repo: "up to date", or what's wrong."""
    if name not in found:
        return "not created"
    if not is_ours(name, found[name]):
        return NOT_OURS
    try:
        missing = missing_blocks(found[name], name)[1]
        chat = chat_settings_missing(found[name], name)
    except (ValueError, AttributeError, TypeError):
        return "settings can't be read"     # first, because install skips this bot until it's fixed
    dest = found[name] / "SOUL.md"
    if not dest.exists():
        return "no soul installed"
    if dest.read_bytes() != soul(BOTS[name][0]):
        return "differs from repo"
    if missing:
        return "block list missing"
    return "chat settings missing" if chat else "up to date"


def add_blocks(folder, name=None):
    settings, missing = missing_blocks(folder, name)
    if missing:
        settings.setdefault("permissions", {}).setdefault("deny", []).extend(missing)
        path = folder / ".claude" / "settings.json"
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(settings, indent=2) + "\n")
    return len(missing)


def cmd_block(args):
    if not args.project.is_dir():
        print(f"{args.project} isn't a folder", file=sys.stderr)
        return 2
    print(f"{args.project}: {add_blocks(args.project)} blocked actions added")
    return 0


def cmd_plan(args):
    profile = crewcontrol.load_profile(args.profile)
    found = installed_dirs(args.bots_dir, args.listed)
    in_the_way = lookalikes(found)
    print("# Run each command from a bot's chat, then press Create bot on each card.")
    for name, (folder, role) in BOTS.items():
        model = profile.models[role]
        if name in found:
            print(f"# {name}: already exists at {found[name]}; skip")
            continue
        if name in in_the_way:
            print(f"# {name}: Orca has a bot called {in_the_way[name]}. Rename that one first; skip")
            continue
        cmd = [
            "orca", "bot", "create", "--offer",
            "--name", name,
            "--purpose", purpose(folder),
            "--agent", model.agent,
            "--model", model.name,
            "--effort", model.effort,
        ]
        print(shlex.join(cmd))
    print("# When all are created, whoever is setting up the crew runs ./setup --yes")
    return 0


def cmd_install(args):
    if args.yes and args.bots_dir == DEFAULT_BOTS_DIR:
        if main_copy():
            print("This is a temporary copy of CrewControl, and the bots would lose their files when it's removed. "
                  f"Run this in {main_copy()}", file=sys.stderr)
            return 2
        if args.listed is None:
            print("Orca didn't say which bots it has. Open Orca and try again", file=sys.stderr)
            return 2
    found = installed_dirs(args.bots_dir, args.listed)
    if args.listed is not None:
        for folder in left_behind(args.bots_dir, args.listed):
            print(f"{folder}: left alone, because Orca has no bot for it")
    for line in nothing_to_replace(args.replace, found):
        print(line)
    stamp = datetime.date.today().isoformat()
    missing = 0
    for name, (folder, _role) in BOTS.items():
        if name not in found:
            print(f"{name}: not created in Orca yet; run `plan` first")
            missing += 1
            continue
        if name not in args.replace and not is_ours(name, found[name]):
            print(f"{name}: left alone, because it {NOT_OURS}. Rename it in Orca, or add --replace {name}")
            missing += 1
            continue
        try:
            if args.yes:
                added = add_blocks(found[name], name)
                if added:
                    print(f"{name}: {added} blocked actions added")
                if add_chat_settings(found[name], name):
                    print(f"{name}: chat settings added")
            else:
                if missing_blocks(found[name], name)[1]:
                    print(f"{name}: would add the block list")
                if chat_settings_missing(found[name], name):
                    print(f"{name}: would add the chat settings")
        except (ValueError, AttributeError, TypeError):
            print(f"{name}: {found[name] / '.claude' / 'settings.json'} can't be read. Fix or remove it first")
            missing += 1
            continue
        dest = found[name] / "SOUL.md"
        if dest.exists() and dest.read_bytes() == soul(folder):
            print(f"{name}: up to date")
            continue
        if not args.yes:
            print(f"{name}: would install {soul_path(folder).relative_to(ROOT)} -> {dest}")
            continue
        if dest.exists():
            backup, n = dest.with_name(f"SOUL.md.bak-{stamp}"), 1
            while backup.exists():  # never overwrite an earlier backup
                n += 1
                backup = dest.with_name(f"SOUL.md.bak-{stamp}-{n}")
            shutil.copy2(dest, backup)
            print(f"{name}: backed up old soul to {backup.name}")
        dest.write_bytes(soul(folder))
        print(f"{name}: installed")
    if not args.yes:
        print("Dry run. Add --yes to install.")
    return 1 if missing else 0


def cmd_check(args):
    found = installed_dirs(args.bots_dir, args.listed)
    stale = 0
    for name in BOTS:
        status = state_of(name, found)
        stale += status != "up to date"
        print(f"{name}: {status}")
    return 1 if stale else 0


def main(argv=None, listed=None):
    """`listed` is what bots_in() gives. Without it, Orca is asked, but only about its own bots folder."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--bots-dir", type=Path, default=DEFAULT_BOTS_DIR, help="Orca bots folder (default ~/.orca/bots)")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("plan", help="print the bot create commands")
    p.add_argument("profile", nargs="?", default=DEFAULT_PROFILE, help="for the models (default examples/profile.toml)")
    p.set_defaults(func=cmd_plan)
    p = sub.add_parser("install", help="install souls into Orca")
    p.add_argument("--yes", action="store_true", help="actually write (default is a dry run)")
    p.add_argument("--replace", action="append", default=[], choices=BOTS, metavar="NAME",
                   help="take over a bot with this name that isn't the crew's; its old soul is backed up")
    p.set_defaults(func=cmd_install)
    p = sub.add_parser("check", help="compare installed souls with the repo")
    p.set_defaults(func=cmd_check)
    p = sub.add_parser("block", help="add the block list to a project folder")
    p.add_argument("project", type=Path)
    p.set_defaults(func=cmd_block)
    args = parser.parse_args(argv)
    args.bots_dir = args.bots_dir.expanduser().absolute()
    args.listed = listed
    if listed is None and args.command != "block" and args.bots_dir == DEFAULT_BOTS_DIR:
        args.listed = bots_in(ask([this_computer.orca() or "orca", "bot", "list", "--json"]))
    try:
        return args.func(args)
    except crewcontrol.PolicyError as exc:
        print(f"Invalid profile: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
