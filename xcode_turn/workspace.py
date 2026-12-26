#!/usr/bin/env python3
"""A workspace for one of the crew's workers, with the fence and the block rules for Xcode in it (D-084). Uses no AI.

    python3 xcode_turn/workspace.py new <app folder> --name <name> --base-branch <origin/branch>
    python3 xcode_turn/workspace.py prepare <workspace>
    python3 xcode_turn/workspace.py check <workspace>

`new` asks Orca for the workspace, without an agent in it, and prints its full path. Once the strict rule is switched on
(xcode_turn/switch.py), it writes the two settings there first. Start the worker in it afterwards: `orca orchestration
worker-start --worktree path:<path> --keep-open ...`. That way Claude has them from its first command on. `prepare` writes
them into a workspace that is there already; a chat that is open in it follows within seconds. `check` says what is
missing.

Never for the app's main folder: the owner's own chats work there. Exits 0 when it's done, 1 when it isn't: then start
no worker there.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import claude_agents  # noqa: E402

ORCA = ["orca"]
SWITCH = Path.home() / ".crewcontrol" / "xcode" / "marks"


class NoWorkspace(Exception):
    """Orca didn't make one."""


def new(project, name, base):
    try:
        done = subprocess.run([*ORCA, "worktree", "create", "--repo", f"path:{Path(project).resolve()}", "--name", name,
                               "--base-branch", base, "--json"], capture_output=True, text=True, timeout=600)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise NoWorkspace(f"{error}. Look at `orca worktree list` before you try again") from None
    try:
        return Path(json.loads(done.stdout)["result"]["worktree"]["path"])
    except (ValueError, KeyError, TypeError):
        raise NoWorkspace(f"{(done.stderr or done.stdout).strip()[-500:]}. Look at `orca worktree list` before you try "
                          "again") from None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("new")
    one.add_argument("project", type=Path)
    one.add_argument("--name", required=True)
    one.add_argument("--base-branch", required=True)
    for name in ("prepare", "check"):
        commands.add_parser(name).add_argument("workspace", type=Path)
    args = parser.parse_args(argv)
    if args.command == "check":
        why = claude_agents.missing(args.workspace.resolve())
        print(why or "The fence and the rules are there")
        return 1 if why else 0
    try:
        place = new(args.project, args.name, args.base_branch) if args.command == "new" else args.workspace.resolve()
    except NoWorkspace as error:
        print(f"error: Orca made no workspace: {error}", file=sys.stderr)
        return 1
    try:
        if args.command == "prepare" or SWITCH.exists():
            claude_agents.prepare(place)
    except (claude_agents.CantPrepare, OSError) as error:
        print(f"error: {place} has no fence: {error}. Start no worker there", file=sys.stderr)
        return 1
    print(place)
    return 0


if __name__ == "__main__":
    sys.exit(main())
