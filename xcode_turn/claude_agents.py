"""The fence and the block rules of the crew's own Claude agents (D-084).

Claude Code reads two settings from the folder an agent works in: the block rules, and a program that every shell
command goes through. prepare() writes both to `.claude/settings.local.json` there. Git never sees that file, and the
app's main folder, where the owner's own chats are, never gets one.

That a file was written once proves nothing later. So before each turn the seat looks here at every Claude agent that
works in a crew folder. While one of them lacks a rule or the fence, nobody gets the seat.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "xcode_turn"))
import codex_agents  # noqa: E402

RULES = ROOT / "bots" / "shared" / "xcode-rules.json"
FILE = Path(".claude") / "settings.local.json"
PREFIX, MAY_OPEN = "CLAUDE_CODE_SHELL_PREFIX", "CREW_MAY_OPEN"
SCRIPT = re.compile(r"(node|bun|deno)$")
SOURCES = re.compile(r"--setting-sources[= ](\S+)")


class CantPrepare(Exception):
    """Why this folder can't have the rules and the fence."""


def rules():
    return json.loads(RULES.read_text())["crews_claude_agents"]


def shell(root=ROOT):
    return str(Path(root) / "xcode_turn" / "crew_shell")


def _git(folder, *command):
    return subprocess.run(["git", "-C", str(folder), *command], capture_output=True, text=True)


def _read(path):
    """The settings in this file, {} when there is none. A ValueError when it can't be read."""
    try:
        found = json.loads(path.read_text())
    except FileNotFoundError:
        return {}
    except OSError as error:
        raise ValueError(str(error)) from None
    if not isinstance(found, dict) or not isinstance(found.get("env", {}), dict) \
            or not isinstance(found.get("permissions", {}), dict) \
            or not isinstance(found.get("permissions", {}).get("deny", []), list):
        raise ValueError("these aren't Claude's settings")
    return found


def _write(path, settings):
    new = path.with_name(path.name + ".new")        # an agent may be reading it now
    new.write_text(json.dumps(settings, indent=2) + "\n")
    new.replace(path)


def main_folder(folder):
    """The app's main folder, when this is one of its workspaces. None for a folder without git."""
    link = Path(folder) / ".git"
    if not link.exists():
        return None
    return Path(folder) if link.is_dir() else Path(_git(folder, "rev-parse", "--path-format=absolute",
                                                       "--git-common-dir").stdout.strip()).parent


def keep_out_of_git(folder):
    if _git(folder, "ls-files", "--", str(FILE)).stdout.strip():
        raise CantPrepare(f"the app has {FILE} in git, so it would end up in a pull request")
    if _git(folder, "check-ignore", "-q", "--", str(FILE)).returncode:
        own = Path(_git(folder, "rev-parse", "--path-format=absolute", "--git-path", "info/exclude").stdout.strip())
        own.parent.mkdir(exist_ok=True)
        before = own.read_text() if own.exists() else ""
        own.write_text(before + "\n" * (before[-1:] not in ("", "\n")) + f"**/{FILE}\n")
        if _git(folder, "check-ignore", "-q", "--", str(FILE)).returncode:
            raise CantPrepare(f"git doesn't leave {FILE} out")


def prepare(folder, may_open=False, root=ROOT):
    """Give the agents that work in this folder the rules and the fence. Whatever else is in the file stays."""
    folder = Path(folder).resolve()
    if not folder.is_dir():
        raise CantPrepare("the folder isn't there")
    if re.search(r"\s", shell(root)):
        raise CantPrepare(f"CrewControl is in a folder with a space in its name ({root}), and Claude can't start the fence there")
    if (folder / ".claude").is_symlink() or (folder / FILE).is_symlink():
        raise CantPrepare(f"{FILE} is a link to somewhere else")
    main = main_folder(folder)
    if main == folder:
        raise CantPrepare("this is the app's main folder, and the owner's own chats work there")
    if not main and _git(folder, "rev-parse").returncode == 0:
        raise CantPrepare("this isn't the top folder of a workspace")
    if main:
        keep_out_of_git(folder)
    try:
        settings = _read(folder / FILE)
    except ValueError as error:
        raise CantPrepare(f"{FILE} can't be read: {error}") from None
    denied = settings.setdefault("permissions", {}).setdefault("deny", [])
    denied += [rule for rule in rules() if rule not in denied]
    settings.setdefault("env", {})[PREFIX] = shell(root)
    if may_open:
        settings["env"][MAY_OPEN] = "yes"
    else:
        settings["env"].pop(MAY_OPEN, None)
    (folder / ".claude").mkdir(exist_ok=True)
    _write(folder / FILE, settings)
    why = missing(folder, may_open, root)
    if why:
        raise CantPrepare(why)


def take_out(folder):
    """Undo prepare(), and say whether there was anything to undo. What else is in the file stays. A running chat drops the rules at once and keeps the program its
    commands go through until it starts again, but without the file `on` that one changes nothing."""
    path = Path(folder) / FILE
    settings = _read(path)
    env, permissions = settings.get("env", {}), settings.get("permissions", {})
    if not str(env.get(PREFIX, "")).endswith("/xcode_turn/crew_shell"):
        return False        # not ours
    del env[PREFIX]
    env.pop(MAY_OPEN, None)
    permissions["deny"] = [rule for rule in permissions.get("deny", []) if rule not in rules()]
    for inner, name, holder in ((permissions, "deny", permissions), (env, "env", settings), (permissions, "permissions", settings)):
        if name in holder and not holder[name]:
            del holder[name]
    if settings:
        _write(path, settings)
        return True
    path.unlink()
    if not any(path.parent.iterdir()):
        path.parent.rmdir()
    return True


def missing(folder, may_open=False, root=ROOT):
    """What an agent that works in this folder lacks, or "". """
    try:
        settings = _read(Path(folder) / FILE)
        main = main_folder(folder)
        over = _read(main / FILE) if main and main != Path(folder) else {}
    except ValueError as error:
        return f"its settings can't be read ({error})"
    env = settings.get("env", {})
    if env.get(PREFIX) != shell(root) or not os.access(shell(root), os.X_OK):
        return "it has no fence"
    if over.get("env", {}).get(PREFIX, shell(root)) != shell(root):      # Claude lets this one win
        return f"the app's main folder sets {PREFIX} itself, and that overrules the fence"
    if MAY_OPEN in {**env, **over.get("env", {})} and not may_open:
        return "its fence has a gap for opening programs"
    lacks = [rule for rule in rules() if rule not in settings.get("permissions", {}).get("deny", [])]
    return f"it lacks {len(lacks)} of the block rules" if lacks else ""


# the look before each turn

def is_claude(row):
    first, second = (row[3].split(None, 2) + ["", ""])[:2]
    if os.path.basename(first) == "claude" or "/claude/versions/" in first:
        return True
    return bool(SCRIPT.match(os.path.basename(first)) and re.search(r"(/claude|/claude-code/\S+\.m?js)$", second))


def overruled(command):
    """What on its command line makes the settings in its folder worthless, or None."""
    sources = SOURCES.search(command)
    if sources and "local" not in sources[1].split(","):
        return "it was told not to read the settings in its folder"
    return "its command line sets another program for its commands" if PREFIX in command else None


def problem(table, folders, may_open, works_in, living):
    """Why nobody may have the seat now, or "". may_open: folders whose agent may open programs."""
    if not table:
        return "this Mac doesn't say what is running, so nobody knows whether Claude runs without the fence"
    rows = [row for row in table if is_claude(row) and not codex_agents.fenced(row[0])]
    at = works_in(rows)
    found = []
    for process, _, _, command in rows:
        if not living(process):
            continue
        where = at.get(process)
        if where is None:
            found.append(f"process {process} in a folder that this Mac doesn't tell")
        elif codex_agents.inside(where, folders):
            why = overruled(command) or missing(where, codex_agents.inside(where, may_open))
            if why:
                found.append(f"process {process} in {where}: {why}")
    if not found:
        return ""
    return (f"Claude runs without the crew's fence or rules: {'; '.join(found)}. Don't end it: it may be the owner's. For a "
            "crew worker's workspace, whoever started it runs xcode_turn/workspace.py prepare. Otherwise the Project "
            "Manager brings this to the Product Owner, who asks the owner")
