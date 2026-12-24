#!/usr/bin/env python3
"""Is the crew working, wrapping up or stopped? Uses no AI.

    python3 scripts/crew_state.py get <profile> <ledger.jsonl>
    python3 scripts/crew_state.py set <ledger.jsonl> working|wrapping_up|stopped

`get` prints the state. A project paused in its profile counts as stopped, and so
does one whose Linear workspace is missing or another app's: it says which. It
exits 0 only when the crew is working, 1 when it isn't, and 2 when it can't
tell, which counts as stopped.

`set` is for the Product Owner only, on the owner's own words.
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import crewcontrol as cc  # noqa: E402
import ledger  # noqa: E402
import projects  # noqa: E402
import snapshot  # noqa: E402


def current(profile, path):
    """The state, or an error when it can't be told."""
    if profile.paused:
        return "stopped"
    state = snapshot.crew_state(snapshot.read_ledger(Path(path)))
    if state is None:
        raise snapshot.SourceError("The latest crew_state line in the ledger is badly written")
    return state


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    get = commands.add_parser("get", help="print the state")
    get.add_argument("profile")
    get.add_argument("ledger", type=Path)
    change = commands.add_parser("set", help="Product Owner only, on the owner's own words")
    change.add_argument("ledger", type=Path)
    change.add_argument("state", choices=cc.CREW_STATES)
    args = parser.parse_args(argv)
    try:
        if args.command == "set":
            ledger.append(args.ledger, lambda events: {"design": None, "event": "crew_state", "state": args.state,
                                                       "by": "owner"})
            print(args.state)
            return 0
        profile = cc.load_profile(args.profile)
        state = current(profile, args.ledger)
        problem = None if state == "stopped" else projects.linear_problem(args.profile, profile)
        if problem:
            print(f"Nothing starts: {problem}", file=sys.stderr)
            state = "stopped"
    except (cc.PolicyError, snapshot.SourceError, OSError) as error:
        print(f"{error}. Treat the crew as stopped" if args.command == "get" else error, file=sys.stderr)
        return 2
    print(state)
    return 0 if state == "working" else 1


if __name__ == "__main__":
    sys.exit(main())
