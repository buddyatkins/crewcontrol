#!/usr/bin/env python3
"""Compare the tests on this computer before and after the gate was switched on (D-100). It only reads.

    python3 scripts/room_report.py [<app folder>] [--split <time>] [--hours 48] [--json]

<app folder> adds the app's full checks, whose own record goes back to before the gate. --split is the moment to compare
around, such as 2026-12-27T09:00. Without it, it's the last time the gate was switched on. --hours is how far it looks on
each side. What isn't known is shown as "-", never as 0.

"Before" counts only what began while the gate was off, and "after" only while it was on. The two sides are seldom equally
long, so it shows the hours in which something was written down, and rates instead of sums. Before the gate, the builders'
smaller tests didn't go through the queue. So only the full checks and the reviews compare like with like.
"""

import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import heavy_run  # noqa: E402
import room  # noqa: E402

HIGHEST = re.compile(r"^heavy_run: [^\n]*\(highest load (\d+)", re.MULTILINE)


def when(text):
    """A time, with this computer's own zone if it names none."""
    found = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return found if found.tzinfo else found.astimezone()


def lines(path):
    """[(time, entry)] of a file with one entry a line. A damaged line is left out."""
    found = []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return found
    for line in text.splitlines():
        try:
            entry = json.loads(line)
            found.append((when(entry["at"]), entry))
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return found


def at(values, part):
    """The value below which this part of them lies, or None without any."""
    values = sorted(value for value in values if isinstance(value, (int, float)))
    return values[min(len(values) - 1, int(part * len(values)))] if values else None


def log_of(entry):
    """What a full check printed. Its name follows from the score's."""
    score = entry.get("score")
    return Path(score.removesuffix(".score.txt") + ".log") if isinstance(score, str) and score.endswith(".score.txt") else None


def hours(entries):
    """In how many hours of the clock something was written down. A night without work doesn't count."""
    return len({int(time.timestamp() // 3600) for time, _ in entries}) or None


def share(part, whole):
    return 100 * part / whole if whole else None


def number(entry, name):
    return entry[name] if isinstance(entry.get(name), (int, float)) else None


def minutes_of(entry, log, alone):
    """How long a check ran. Older ones didn't write it down: there it's the age of its log when it ended, if macOS knows
    that and only one check wrote the log."""
    if number(entry, "seconds") is not None:
        return entry["seconds"] / 60
    try:
        found = log.stat()
        return (found.st_mtime - found.st_birthtime) / 60 if alone else None
    except (OSError, AttributeError):
        return None


def with_logs(checks):
    """The checks with what their logs say, for those that didn't write it down themselves. A check that is repeated writes
    over the log, so an older log tells only about the last one. Give this all checks, not one side of them."""
    written, last, found = Counter(log_of(entry) for _, entry in checks), {}, []
    for place, (_, entry) in enumerate(checks):
        last[log_of(entry)] = place
    for place, (time, entry) in enumerate(checks):
        log, highest = log_of(entry), number(entry, "highest")
        if log and highest is None and last[log] == place:
            try:
                highest = max(map(int, HIGHEST.findall(log.read_text(errors="replace"))), default=None)
            except OSError:
                pass
        found.append((time, {**entry, "highest": highest, "minutes": minutes_of(entry, log, written[log] == 1) if log else None}))
    return found


def full_checks(entries):
    results, loads = Counter(entry.get("result") for _, entry in entries), [number(entry, "highest") for _, entry in entries]
    # A check that was overloaded had such a load, also where the figure is lost.
    busy = [load is None or load >= heavy_run.BUSY for (_, entry), load in zip(entries, loads)
            if load is not None or entry.get("result") == "overloaded"]
    took = [number(entry, "minutes") for _, entry in entries]
    waited = [entry["waited"] / 60 for _, entry in entries if number(entry, "waited") is not None]
    many, there = len(entries), hours(entries)
    return {"hours with data": there, "full checks": many or None, "full checks an hour": many / there if there else None,
            "minutes, middle": at(took, .5), "minutes, slowest tenth": at(took, .9),
            "minutes waited for the app or Xcode, middle": at(waited, .5), "minutes waited, slowest tenth": at(waited, .9),
            "failed, %": share(results["failure"], many), "to be repeated, computer overloaded, %": share(results["overloaded"], many),
            "highest load, middle": at(loads, .5), "highest load, worst tenth": at(loads, .9),
            f"checks with a load of {heavy_run.BUSY} or more, %": share(sum(busy), len(busy))}


def whole_runs(entries):
    """One entry for each run that began, with all steps of a full check as one. A step whose beginning is missing is left out."""
    found, open_, checks = [], {}, {}      # by the run's own mark, and by who it was for
    for _, entry in entries:
        who, mark, answer = entry.get("who"), entry.get("run"), entry.get("answer")
        if answer == "go":
            waited = number(entry, "waited") or 0
            if not entry.get("carries_on"):
                run = {"waited": waited, "load": number(entry, "load"), "seconds": None, "failed": None, "overloaded": False}
                open_[mark] = checks[who] = run
                found.append(run)
            elif who in checks:
                open_[mark] = checks[who]
                checks[who]["waited"] += waited
        elif answer == "over" and mark in open_:
            run = open_.pop(mark)
            run["seconds"] = (run["seconds"] or 0) + (number(entry, "seconds") or 0)
            run["failed"] = bool(run["failed"]) or entry.get("code") != 0
            run["overloaded"] = run["overloaded"] or bool(entry.get("overloaded"))
    return found


def runs(entries, kind):
    """What the gate wrote down about one kind of run."""
    mine = [one for one in entries if one[1].get("kind") == kind]
    begun, there = whole_runs(mine), hours(mine)
    over = [run for run in begun if run["failed"] is not None]
    waited = [run["waited"] / 60 for run in begun]
    return {"hours with data": there, "runs": len(begun) if mine else None, "runs an hour": len(begun) / there if there else None,
            "told \"not now\", for each run": sum(entry.get("answer") == "not now" for _, entry in mine) / len(begun) if begun else None,
            "minutes from asking to start, middle": at(waited, .5),
            "minutes from asking to start, slowest tenth": at(waited, .9),
            "minutes from asking to start, longest": at(waited, 1),
            "minutes it ran, middle": at([run["seconds"] / 60 for run in over], .5),
            "load at the start, middle": at([run["load"] for run in begun], .5),
            "failed, %": share(sum(run["failed"] for run in over), len(over)),
            "failed on an overloaded computer, %": share(sum(run["overloaded"] for run in over), len(over))}


class Switch:
    """When the gate was on, from its own record."""

    def __init__(self, answers):
        self.turns = [(time, entry["answer"] == "switched on") for time, entry in answers
                      if entry.get("answer") in ("switched on", "switched off")]

    def was_on(self, time):
        """None when it was never switched."""
        if not self.turns:
            return None
        return next((on for since, on in reversed(self.turns) if since <= time), not self.turns[0][1])

    def fits(self, time, entry, on):
        """Whether all of this belongs to the time when the gate was on, or off."""
        if isinstance(entry.get("on"), bool):       # as it was when the run asked
            return entry["on"] == on
        began = time - timedelta(seconds=(number(entry, "seconds") or 0) + (number(entry, "waited") or 0))
        return all(one is None or one == on for one in (self.was_on(began), self.was_on(time)))


def report(answers, checks, split, far):
    """{part: {line: [before, after]}}. far: how many hours to look on each side."""
    far, switch = timedelta(hours=far), Switch(answers)

    def sides(entries):
        return ([one for one in entries if split - far <= one[0] < split and switch.fits(*one, False)],
                [one for one in entries if split <= one[0] < split + far and switch.fits(*one, True)])
    parts = {"Full checks of the app": [full_checks(side) for side in sides(with_logs(checks))]} if checks else {}
    parts |= {name: [runs(side, kind) for side in sides(answers)] for name, kind in
              (("Runs of the reviews", "review"), ("Runs of the builders", "builder"))}
    return {name: {line: [before[line], after[line]] for line in before} for name, (before, after) in parts.items()}


def shown(value):
    return "-" if value is None else f"{value:.1f}" if isinstance(value, float) else str(value)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("app", nargs="?", type=Path)
    parser.add_argument("--split", type=when, help="compare before and after this moment")
    parser.add_argument("--hours", type=float, default=48, help="how far to look on each side")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--slots-dir", type=Path, default=heavy_run.SLOTS_DIR, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    log = args.slots_dir / room.LOG
    answers = lines(log.with_suffix(".old.jsonl")) + lines(log)
    split = args.split or next((time for time, entry in reversed(answers) if entry.get("answer") == "switched on"), None)
    if not split:
        print("error: the gate was never switched on, so say with --split which moment to compare around", file=sys.stderr)
        return 1
    checks = lines(args.app.expanduser() / ".crewcontrol" / "takeover" / "local-checks.jsonl") if args.app else []
    found = report(answers, checks, split, args.hours)
    if args.json:
        print(json.dumps({"split": split.astimezone(timezone.utc).isoformat(), "hours": args.hours, "parts": found}, indent=2))
        return 0
    print(f"Before and after {split.astimezone():%Y-%m-%d %H:%M}, up to {args.hours:g} hours on each side. "
          "Compare the rates: the sides aren't equally long.")
    for name, rows in found.items():
        print(f"\n{name:<52}{'before':>10}{'after':>10}")
        for line, (before, after) in rows.items():
            print(f"  {line:<50}{shown(before):>10}{shown(after):>10}")
    print("\nBefore the gate, the builders' smaller tests didn't go through the queue, so their two columns aren't about the same tests.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
