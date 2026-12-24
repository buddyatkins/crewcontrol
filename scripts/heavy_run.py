#!/usr/bin/env python3
"""Run a heavy command (a full test run, an app build) when this computer has room.

    python3 scripts/heavy_run.py <profile> -- <command> [args...]

At most [limits] max_heavy_runs of these run at once on this computer, across
every crew and project. The rest wait their turn. The slot is freed when the
command ends, even if it crashes. Exits with the command's own exit code.
"""

import argparse
import fcntl
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import crewcontrol  # noqa: E402

SLOTS_DIR = Path.home() / ".crewcontrol" / "heavy"


def take_slot(slots_dir, count):
    """An open, locked slot file, or None when every slot is in use."""
    slots_dir.mkdir(parents=True, exist_ok=True)
    for number in range(1, count + 1):
        slot = open(slots_dir / f"slot-{number}.lock", "w")
        try:
            fcntl.flock(slot, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return slot
        except BlockingIOError:
            slot.close()
    return None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("profile")
    parser.add_argument("--slots-dir", type=Path, default=SLOTS_DIR, help=argparse.SUPPRESS)
    parser.add_argument("command", nargs="+", help="put -- before the command")
    args = parser.parse_args(argv)
    try:
        count = crewcontrol.load_profile(args.profile).max_heavy_runs
    except crewcontrol.PolicyError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    slot = take_slot(args.slots_dir, count)
    if slot is None:
        print(f"Waiting: {count} heavy runs are already going on this computer", file=sys.stderr, flush=True)
    while slot is None:
        time.sleep(1)
        slot = take_slot(args.slots_dir, count)
    with slot:
        try:
            return subprocess.run(args.command).returncode
        except OSError as error:
            print(f"error: can't run {args.command[0]} ({error.strerror})", file=sys.stderr)
            return 127


if __name__ == "__main__":
    sys.exit(main())
