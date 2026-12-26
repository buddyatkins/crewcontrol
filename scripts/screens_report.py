#!/usr/bin/env python3
"""How a screen was built: the first picture, the waiting, the reviews and the turns in Xcode. Uses no AI.

    python3 scripts/screens_report.py <ledger.jsonl> <slug> [--json]

Reads the ledger, the record of the full checks and the seat's own record, and changes nothing. It counts the
idea's tickets that have a mark for Xcode. What nobody recorded is "not known", never zero. Exits 2 when the
ledger can't be read or has no such tickets.
"""

import argparse
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import heavy_run  # noqa: E402
import ledger  # noqa: E402
import snapshot  # noqa: E402

SECOND = "somebody else used Xcode"
BY_HAND = ("Times a change to shared code broke the app",
           "Faults found on the last screen ticket or the whole feature that an earlier picture should have shown")


def read_lines(path):
    """The readable JSON lines, or None when there is no such file."""
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    found = []
    for line in text.splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        found += [entry] if isinstance(entry, dict) else []
    return found


def minutes(start, end):
    return None if start is None or end is None else round((end - start).total_seconds() / 60, 1)


def spread(values):
    """How many, the middle one and the longest, in minutes."""
    values = [value for value in values if type(value) in (int, float)]
    return {"count": len(values), "middle": round(statistics.median(values), 1), "longest": max(values)} if values else None


def first(events, start, kind, **fields):
    """The time of the first such line from `start` on, or None."""
    return next((snapshot.moment(e.get("ts")) for e in events[start:]
                 if e["event"] == kind and all(e.get(name) == value for name, value in fields.items())), None)


def review_waits(events, prs):
    """Minutes from asking for each version's review until it began."""
    waits, asked = [], {}
    for event in events:
        version = event.get("pr"), event.get("head")
        if event["event"] == "review_requested" and event.get("pr") in prs:
            asked.setdefault(version, snapshot.moment(event.get("ts")))
        elif event["event"] == "review_started" and version in asked:
            waits.append(minutes(asked.pop(version), snapshot.moment(event.get("ts"))))
    return spread(waits)


def report(events, slug, checks, turns):
    """The numbers, or None when no ticket of the idea has a mark."""
    board, marks = ledger.Board(events), ledger.marks(events)
    mine = {key for key in marks if board.tickets.get(key, {}).get("design") == slug}
    if not mine:
        return None
    screens = {key for key in mine if marks[key] == "yes"}
    once_no = {e["ticket"] for e in events if e["event"] == "ticket_marked" and ledger.mark_of(e) == "no"} & mine
    start = next((i for i, e in enumerate(events) if e["event"] == "ticket_started" and e.get("ticket") in screens), None)
    began = None if start is None else snapshot.moment(events[start].get("ts"))
    prs = {number for number, key in board.owner.items() if key in mine}
    verdicts = [e for e in events if e["event"] == "verdict" and (e.get("ticket") in mine or e.get("pr") in prs)]
    failed_checks = [e for e in verdicts if e.get("check_failed") is True]
    ran = None if checks is None else [entry for entry in checks if entry.get("pr") in prs]

    def since(entry):
        at = snapshot.moment(entry.get("at"))
        return began is not None and at is not None and at >= began
    seconds = None if turns is None else [entry for entry in turns if entry.get("what") == SECOND and since(entry)]
    taken = None if turns is None else [entry for entry in turns if entry.get("what") == "started"
                                        and (entry.get("ticket") in mine or entry.get("feature") == slug)]
    return {
        "tickets": {"with_xcode": sorted(screens), "without": sorted(mine - screens)},
        "first_picture": None if start is None else minutes(began, first(events, start, "early_look", design=slug)),
        "pictures_sent": sum(e["event"] == "early_look" and e.get("design") == slug for e in events),
        "second_in_xcode": None if seconds is None else {
            "times": len(seconds), "stopped": sum(entry.get("stopped") is True for entry in seconds)},
        "needed_a_screen_after_all": sorted(once_no & screens),
        "reviews": {"all": len(verdicts), "failed_check": len(failed_checks), "found_something": sum(
            e.get("verdict") != "PASS" for e in verdicts if e not in failed_checks)},
        "failed_rounds": {key: len(ledger.failed_versions(events, key)) for key in sorted(mine)},
        "wait_for_review": review_waits(events, prs),
        "wait_for_check": None if ran is None else spread(
            [round(entry["waited"] / 60, 1) for entry in ran if type(entry.get("waited")) in (int, float)]),
        "checks": None if ran is None else {covers: sum(entry.get("covers") == covers for entry in ran)
                                            for covers in sorted({str(entry.get("covers")) for entry in ran})},
        "wait_for_xcode": None if taken is None else spread(
            [round(entry["seconds"] / 60, 1) for entry in taken if type(entry.get("seconds")) in (int, float)]),
        "until_staging": None if start is None else minutes(began, first(events, start, "staged", design=slug)),
        "by_hand": list(BY_HAND)}


def shown(found, slug):
    def time(value):
        return "not known" if value is None else f"{value:g} min" if value < 120 else f"{value / 60:.1f} h"

    def wait(value):
        return "not known" if value is None else \
            f"{value['count']} times, the middle one {time(value['middle'])}, the longest {time(value['longest'])}"
    tickets, second, reviews = found["tickets"], found["second_in_xcode"], found["reviews"]
    rows = [
        ("Tickets", f"{len(tickets['with_xcode'])} with Xcode, {len(tickets['without'])} without"),
        ("From the first screen ticket's start to the first picture for the owner", time(found["first_picture"])),
        ("Pictures sent", found["pictures_sent"]),
        ("Somebody else in Xcode during a turn, on this whole Mac", "not known" if second is None else
         f"{second['times']} times, {second['stopped']} of them stopped"),
        ("Tickets without Xcode that needed a screen after all", ", ".join(found["needed_a_screen_after_all"]) or "none"),
        ("Reviews that found something to fix", f"{reviews['found_something']} of {reviews['all']}, and "
                                                f"{reviews['failed_check']} more failed only the full check"),
        ("Failed versions", ", ".join(f"{key}: {count}" for key, count in found["failed_rounds"].items())),
        ("Waiting for a review to begin", wait(found["wait_for_review"])),
        ("A full check waiting for its turn", wait(found["wait_for_check"])),
        ("Waiting for the seat for Xcode, without the full checks", wait(found["wait_for_xcode"])),
        ("Full checks", "not known" if found["checks"] is None else
         ", ".join(f"{count} of {covers}" for covers, count in found["checks"].items()) or "none"),
        ("From the first screen ticket's start until it's on staging", time(found["until_staging"])),
        *((words, "write this one by hand") for words in found["by_hand"])]
    return "\n".join([f"Screens first: {slug}", "", *(f"- {name}: {value}" for name, value in rows)])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("ledger", type=Path)
    parser.add_argument("slug")
    parser.add_argument("--json", action="store_true", help="the same as data")
    parser.add_argument("--seat-dir", type=Path, default=heavy_run.SEAT_DIR, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        events = ledger.read_events(args.ledger.read_bytes().decode("utf-8", "replace"))
    except OSError as error:
        print(f"The ledger can't be read ({error.strerror})", file=sys.stderr)
        return 2
    found = report(events, args.slug, read_lines(args.ledger.parent / "takeover" / "local-checks.jsonl"),
                   read_lines(args.seat_dir / "turns.jsonl"))
    if found is None:
        print(f"No ticket of {args.slug} has a mark for Xcode", file=sys.stderr)
        return 2
    print(json.dumps(found, indent=2) if args.json else shown(found, args.slug))
    return 0


if __name__ == "__main__":
    sys.exit(main())
