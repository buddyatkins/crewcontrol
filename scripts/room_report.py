#!/usr/bin/env python3
"""Compare the tests on this computer before and after the gate was switched on (D-100). It only reads.

    python3 scripts/room_report.py [<app folder>] [--split <time>] [--hours 48] [--json]

<app folder> adds the app's full checks, whose own record goes back to before the gate. --split is the moment to compare
around, such as 2026-12-27T09:00. Without it, it's the last time the gate was switched on. --hours is how far it looks on
each side. What isn't known is shown as "-", never as 0.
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


def minutes_of(entry, log, alone):
    """How long a check ran. Older ones didn't write it down: there it's the age of its log when it ended, if macOS knows
    that and only one check wrote the log."""
    if isinstance(entry.get("seconds"), (int, float)):
        return entry["seconds"] / 60
    try:
        found = log.stat()
        return (found.st_mtime - found.st_birthtime) / 60 if alone else None
    except (OSError, AttributeError):
        return None


def full_checks(entries):
    logs = Counter(log_of(entry) for _, entry in entries)
    took, highest = [], []
    for _, entry in entries:
        log = log_of(entry)
        if not log:
            continue
        took.append(minutes_of(entry, log, logs[log] == 1))
        if logs[log] == 1:
            try:
                highest += [max(map(int, found))] if (found := HIGHEST.findall(log.read_text(errors="replace"))) else []
            except OSError:
                pass
    waited = [entry["waited"] / 60 for _, entry in entries if isinstance(entry.get("waited"), (int, float))]
    results = Counter(entry.get("result") for _, entry in entries)
    return {"full checks": len(entries) or None, "minutes, middle": at(took, .5), "minutes, slowest tenth": at(took, .9),
            "minutes waited for the app or Xcode, middle": at(waited, .5), "minutes waited, slowest tenth": at(waited, .9),
            "failed": results["failure"] if entries else None,
            "to be repeated, computer overloaded": results["overloaded"] if entries else None,
            "highest load, middle": at(highest, .5), "highest load, worst tenth": at(highest, .9),
            f"checks with a load of {heavy_run.BUSY} or more, %": 100 * sum(one >= heavy_run.BUSY for one in highest) / len(highest)
            if highest else None}


def runs(entries, kind):
    """What the gate wrote down about one kind of run."""
    mine = [entry for _, entry in entries if entry.get("kind") == kind]
    begun = [entry for entry in mine if entry.get("answer") == "go"]
    over = [entry for entry in mine if entry.get("answer") == "over"]
    known = bool(mine)
    return {"runs": len(begun) if known else None, "told \"not now\"": sum(e.get("answer") == "not now" for e in mine) if known else None,
            "minutes from asking to start, middle": at([e["waited"] / 60 for e in begun if "waited" in e], .5),
            "minutes from asking to start, slowest tenth": at([e["waited"] / 60 for e in begun if "waited" in e], .9),
            "minutes from asking to start, longest": at([e["waited"] / 60 for e in begun if "waited" in e], 1),
            "minutes it ran, middle": at([e["seconds"] / 60 for e in over if "seconds" in e], .5),
            "load at the start, middle": at([e.get("load") for e in begun], .5),
            "failed": sum(e.get("code") not in (0, None) for e in over) if over else None,
            "failed on an overloaded computer": sum(bool(e.get("overloaded")) for e in over) if over else None}


def report(answers, checks, split, hours):
    """{part: {line: [before, after]}}"""
    far = timedelta(hours=hours)

    def sides(entries):
        return ([one for one in entries if split - far <= one[0] < split], [one for one in entries if split <= one[0] < split + far])
    parts = {"Full checks of the app": map(full_checks, sides(checks))} if checks else {}
    parts |= {name: [runs(side, kind) for side in sides(answers)] for name, kind in
              (("Runs of the reviews", "review"), ("Runs of the builders", "builder"))}
    found = {}
    for name, (before, after) in ((name, tuple(both)) for name, both in parts.items()):
        found[name] = {line: [before[line], after[line]] for line in before}
    return found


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
    print(f"{args.hours:g} hours before and after {split.astimezone():%Y-%m-%d %H:%M}")
    for name, rows in found.items():
        print(f"\n{name:<52}{'before':>10}{'after':>10}")
        for line, (before, after) in rows.items():
            print(f"  {line:<50}{shown(before):>10}{shown(after):>10}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
