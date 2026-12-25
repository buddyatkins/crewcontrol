#!/usr/bin/env python3
"""Run a heavy command (a full check, an app build, a simulator) when this computer has room.

    python3 scripts/heavy_run.py <profile> [--exclusive] [--alone] -- <command> [args...]

At most [limits] max_heavy_runs of these run at once on this computer, across
every crew and project. The rest wait their turn. The slot is freed when the
command ends, even if it crashes. Exits with the command's own exit code. When
this is stopped, it stops the command too.

--exclusive is for what only one run of this app may use at a time, such as a
simulator or the screen. It also waits for the app's full check, and holds that up.
--alone waits until no other heavy run is left and the computer has calmed down,
for up to 10 minutes. The last line says how busy the computer was, because a
test that fails on an overloaded one says little about the code.
"""

import argparse
import fcntl
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import crewcontrol  # noqa: E402

SLOTS_DIR = Path.home() / ".crewcontrol" / "heavy"
STOP = (signal.SIGTERM, signal.SIGHUP)
CORES = os.cpu_count() or 1
BUSY = 8 * CORES        # load average from which a failed test may be the computer's fault
CALM = 2 * CORES        # what --alone waits for
SETTLE = 600            # seconds, at most
OVERLOADED = "heavy_run: this computer was overloaded"      # local_checks.py looks for it


def app_lock(repository):
    """The file that is locked while something only one run of this app may use is in use."""
    return Path.home() / ".crewcontrol" / "locks" / f"local-checks-{repository.replace('/', '__').lower()}.lock"


def take(path):
    """The file, open and locked, or None when somebody else has it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    file = open(path, "a")
    try:
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return file
    except BlockingIOError:
        file.close()
        return None


def take_slot(slots_dir, count):
    """An open, locked slot file, or None when every slot is in use."""
    return next(filter(None, (take(slots_dir / f"slot-{number}.lock") for number in range(1, count + 1))), None)


def wait_for(ready, why, stopped, seconds=None):
    """What ready() gives, once it gives something. None when stopped, or when the time is up."""
    end = None if seconds is None else time.monotonic() + seconds
    while not stopped:
        found = ready()
        if found or end is not None and time.monotonic() >= end:
            return found or None
        if why:
            print(f"Waiting: {why}", file=sys.stderr, flush=True)
            why = None
        time.sleep(1)
    return None


def take_turn(args, profile, stopped):
    """Every lock this run needs, or None when stopped. The app's lock always comes first and the slots
    in order, so two runs can't wait for each other."""
    held, count = [], profile.max_heavy_runs
    wanted = [(lambda: take_slot(args.slots_dir, count), f"{count} heavy runs are already going on this computer")]
    if args.alone:
        wanted = [(lambda number=number: take(args.slots_dir / f"slot-{number}.lock"),
                   "this one runs alone, once the other heavy runs are done") for number in range(1, count + 1)]
    if args.exclusive:
        wanted.insert(0, (lambda: take(app_lock(profile.repository)), "another run of this app has the simulator or screen"))
    for ready, why in wanted:
        held.append(wait_for(ready, why, stopped))
        if held[-1] is None:
            return None
    if args.alone:
        wait_for(lambda: os.getloadavg()[0] < CALM, "for this computer to calm down", stopped, args.settle)
    return held


def run(command, stopped, loads):
    """Run it, and pass on a signal to stop. stopped: the signals so far. loads: how busy it was, for the caller."""
    child = subprocess.Popen(command)

    def pass_on(number, _frame):
        stopped.append(number)
        child.send_signal(number)

    for number in STOP:
        signal.signal(number, pass_on)
    for number in stopped[:1]:      # it came while the command was starting
        child.send_signal(number)
    try:
        code = None
        while code is None:
            try:
                code = child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
            loads.append(os.getloadavg()[0])
    except KeyboardInterrupt:       # Ctrl-C reaches the command by itself
        child.terminate()
        child.wait()
        return 128 + signal.SIGINT
    return code if code >= 0 else 128 - code


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("profile")
    parser.add_argument("--exclusive", action="store_true", help="it uses a simulator, the screen or the like")
    parser.add_argument("--alone", action="store_true", help="wait until nothing else heavy runs")
    parser.add_argument("--slots-dir", type=Path, default=SLOTS_DIR, help=argparse.SUPPRESS)
    parser.add_argument("--busy", type=float, default=BUSY, help=argparse.SUPPRESS)
    parser.add_argument("--settle", type=float, default=SETTLE, help=argparse.SUPPRESS)
    parser.add_argument("command", nargs="+", help="put -- before the command")
    args = parser.parse_args(argv)
    try:
        profile = crewcontrol.load_profile(args.profile)
        if args.exclusive and not profile.repository:
            raise crewcontrol.PolicyError("--exclusive needs the repository in the profile")
    except crewcontrol.PolicyError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    stopped = []
    for number in STOP:
        signal.signal(number, lambda number, _frame: stopped.append(number))
    held = take_turn(args, profile, stopped)    # kept until this ends
    if held is None or stopped:
        return 128 + stopped[0]
    loads = []
    try:
        code = run(args.command, stopped, loads)
    except OSError as error:
        print(f"error: can't run {args.command[0]} ({error.strerror})", file=sys.stderr)
        return 127
    most = max(loads, default=0)
    said = OVERLOADED if code and most >= args.busy else "heavy_run: done"
    print(f"{said} (highest load {most:.0f}, {CORES} cores)", file=sys.stderr, flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main())
