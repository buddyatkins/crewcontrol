"""The fence and the block rules of the crew's own Claude agents (D-084).

Claude Code reads two settings from the folder an agent works in: the block rules, and a program that every shell
command goes through. prepare() writes both to `.claude/settings.local.json` there. Git never sees that file, and the
app's main folder, where the owner's own chats are, never gets one.

That a file was written once proves nothing later. So before each turn the seat looks here at every Claude agent that
works in a crew folder. Its file has to be exactly the one that was written, and no other settings of the app may change
how its commands are started. Otherwise nobody gets the seat.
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
SEAT = Path.home() / ".crewcontrol" / "xcode"
FILE, SHARED = Path(".claude") / "settings.local.json", Path(".claude") / "settings.json"
PREFIX, MAY_OPEN = "CLAUDE_CODE_SHELL_PREFIX", "CREW_MAY_OPEN"
# With one of these, something else could run before the fence is there, or instead of it.
AROUND = {PREFIX, MAY_OPEN, "BASH_ENV", "ENV", "PATH", "SHELL", "CLAUDE_CODE_SHELL", "CLAUDE_CONFIG_DIR", "HOME", "ZDOTDIR", "TMPDIR",
          "DEVELOPER_DIR", "NODE_OPTIONS", "BUN_OPTIONS"}
OWNERS_MAY = {"PATH", "SHELL", "CLAUDE_CODE_SHELL", "TMPDIR", "DEVELOPER_DIR", "NODE_OPTIONS", "BUN_OPTIONS"}      # in their own settings
# Programs that Claude itself starts, outside any fence.
HELPERS = {"apiKeyHelper", "awsAuthRefresh", "awsCredentialExport", "gcpAuthRefresh", "otelHeadersHelper"}
SCRIPT = re.compile(r"(node|bun|deno)$")
SOURCES = re.compile(r"--setting-sources[= ](\S+)")


class CantPrepare(Exception):
    """Why this folder can't have the rules and the fence."""


def rules():
    return json.loads(RULES.read_text())["crews_claude_agents"]


def shell():
    """The copy beside the seat. It outlives an undo of CrewControl's code, and nobody inside the fence can change it."""
    return str(SEAT / "crew_shell")


def put_shell():
    """Lay that copy there, with the place of CrewControl beside it."""
    for name, text in (("crewcontrol", f"{ROOT}\n"), ("crew_shell", (ROOT / "xcode_turn" / "crew_shell").read_text())):
        new = SEAT / f"{name}.new"
        new.write_text(text)
        new.chmod(0o755 if name == "crew_shell" else 0o644)
        new.replace(SEAT / name)


def shell_problem():
    """Why the program that the commands go through isn't as it should be, or ""."""
    try:
        same = (SEAT / "crew_shell").read_bytes() == (ROOT / "xcode_turn" / "crew_shell").read_bytes() \
            and (SEAT / "crewcontrol").read_text() == f"{ROOT}\n" and os.access(shell(), os.X_OK)
    except OSError:
        same = False
    fence = ROOT / "xcode_turn" / "fence"
    if same and os.access(fence, os.X_OK) and fence.with_suffix(".sb").is_file():
        return ""
    return "the fence isn't in its place, or is another version. Run xcode_turn/switch.py on once more"


def wanted(may_open=False):
    """Everything in the file, word for word."""
    return {"permissions": {"deny": rules()}, "env": {PREFIX: shell(), **({MAY_OPEN: "yes"} if may_open else {})}}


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


def is_ours(settings):
    return str(settings.get("env", {}).get(PREFIX, "")).endswith("/crew_shell")


def prepare(folder, may_open=False):
    """Give the agents that work in this folder the rules and the fence."""
    folder = Path(folder).resolve()
    if not folder.is_dir():
        raise CantPrepare("the folder isn't there")
    if re.search(r"\s", shell()):
        raise CantPrepare(f"your home folder has a space in its name ({SEAT}), and Claude can't start the fence there")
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
    if settings and not is_ours(settings):
        raise CantPrepare(f"{FILE} has settings of somebody else's. Move them away first")
    (folder / ".claude").mkdir(exist_ok=True)
    _write(folder / FILE, wanted(may_open))
    why = missing(folder, may_open)
    if why:
        raise CantPrepare(why)


def take_out(folder):
    """Undo prepare(), and say whether there was anything to undo. What else is in the file stays. A running chat drops the rules at once and keeps the program its
    commands go through until it starts again, but without the file `on` that one changes nothing."""
    path = Path(folder) / FILE
    settings = _read(path)
    env, permissions = settings.get("env", {}), settings.get("permissions", {})
    if not is_ours(settings):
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


def around(settings, owners=False):
    """What in these settings could get round the fence."""
    names = set(settings.get("env", {}))
    if owners:
        return sorted(names & (AROUND - OWNERS_MAY))
    return sorted(names & AROUND | {name for name in names if name.startswith("DYLD_")} | HELPERS & set(settings))


def starts_programs(folder):
    """The first .mcp.json that Claude reads here, in this folder or above it, and that starts a program, or None. Claude
    starts that itself, so outside the fence. An address on the web is fine."""
    for path in (one / ".mcp.json" for one in (folder, *folder.parents)):
        try:
            servers = json.loads(path.read_text())["mcpServers"].values()
            if any("command" in server for server in servers):
                return path
        except FileNotFoundError:
            continue
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return path     # nobody knows what's in it
    return None


def missing(folder, may_open=False):
    """What an agent that works in this folder lacks, or "". """
    folder = Path(folder)
    try:
        settings, main = _read(folder / FILE), main_folder(folder)
        others = {folder / SHARED: _read(folder / SHARED)}
        if main and main != folder:
            others[main / FILE] = _read(main / FILE)        # Claude lets this one win
        owners = _read(Path.home() / SHARED)
    except ValueError as error:
        return f"its settings can't be read ({error})"
    if not is_ours(settings):
        return "it has no fence"
    if settings != wanted(may_open):
        return f"its {FILE} isn't as the crew wrote it. xcode_turn/workspace.py prepare writes it anew"
    for path, names in (*((path, around(found)) for path, found in others.items()),
                        (Path.home() / SHARED, around(owners, owners=True))):
        if names:
            return f"{path} sets {', '.join(names)}, and that could get round the fence"
    path = starts_programs(folder)
    if path:
        return f"{path} starts programs outside the fence, or can't be read"
    return shell_problem()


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
    said = [name for name in sorted(AROUND) if re.search(rf"[\"']{name}[\"']\s*:", command)]
    return f"its command line sets {', '.join(said)}" if said else None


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
