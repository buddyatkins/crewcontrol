#!/usr/bin/env python3
"""Hold work on purpose, with a reason and a time to look again. Uses no AI.

    python3 scripts/hold.py start <ledger.jsonl> --by ProjectManager --for 2h \\
        --reason "waiting for the one-agent screen rule" --ticket APP-12 --ticket APP-13
    python3 scripts/hold.py extend <ledger.jsonl> <hold id> --by ProjectManager --for 1h
    python3 scripts/hold.py end <ledger.jsonl> <hold id> --by ProjectManager
    python3 scripts/hold.py list <ledger.jsonl>

A hold covers named tickets, one feature (--design) or the whole project
(--project). `start` prints its id, which `extend` and `end` need. `list` prints
the holds that haven't ended, as JSON.

Held work isn't stuck: the roll call and the review sweep leave it alone, and
crew view shows it as paused, with the reason. The time on hold doesn't count as
time without progress. A hold never covers an incident or its quick fix, a
question for the owner, a cancelled idea, or a release that is already going live.

Once --for has passed, whoever set it is reminded to end or extend it. Two hours
later it covers nothing any more, so a forgotten hold can't hide stuck work.

Only the Product Owner holds a whole project, on the owner's own words. It doesn't
change the crew's state: crew_state.py does that. Exits 0 when done, 2 when refused.
"""

import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import ledger  # noqa: E402
import snapshot  # noqa: E402

PO, PM = "ProductOwner", "ProjectManager"
LAPSE = timedelta(hours=2)          # this long after its time to look again, a hold covers nothing
LONGEST = timedelta(hours=24)       # for one --for. It can be extended
MAX_REASON = 80                     # it stands on one line of crew view
GOES_ON = ("released", "announcing", "merge_back", "cancelling", "merged_not_recorded")     # steps no hold covers


class HoldError(Exception):
    """The message is for people."""


class Hold:
    """One hold, as the ledger tells it."""

    def __init__(self, event, start, until):
        self.id, self.by, self.reason = event["hold"], event.get("by"), event.get("reason")
        self.design, self.tickets = event.get("design"), tuple(event.get("tickets") or ())
        self.start, self.until, self.ended = start, until, None
        self.earlier = []           # stretches it covered before it lapsed and was extended after all

    def covers(self, design, ticket):
        return ticket in self.tickets if self.tickets else self.design in (None, design)

    @property
    def lapses(self):
        return self.until + LAPSE

    def stretches(self, now):
        """(from, to) for each time it covered something, up to now."""
        last = (self.start, min(now, self.lapses, self.ended or now))
        return [(a, b) for a, b in (*self.earlier, last) if b > a]

    def active(self, now):
        return self.ended is None and now < self.lapses

    def overdue(self, now):
        return self.ended is None and now >= self.until

    def about(self):
        return ", ".join(self.tickets) or self.design or "the whole project"


def usable(event):
    """Can this hold be read? One that says it covers something else than it can name would hide work."""
    tickets, design = event.get("tickets") or [], event.get("design")
    return isinstance(event.get("reason"), str) and event.get("by") in (PO, PM) and isinstance(tickets, list) \
        and all(isinstance(key, str) for key in tickets) and (design is None or isinstance(design, str)) \
        and bool(tickets or design or event.get("project") is True)


def read(events, now):
    """Every hold in the ledger, oldest first. A line that can't be used is left out: then the work counts as usual."""
    found = {}
    for event in events:
        if event.get("event") not in ledger.HOLDS or not isinstance(event.get("hold"), str):
            continue
        at, until = snapshot.moment(event.get("ts")), snapshot.moment(event.get("until"))
        if at and until and until - at > LONGEST + timedelta(minutes=1):
            until = None        # hold.py never writes one that long
        hold = found.get(event["hold"])
        if at is None or at > now + timedelta(minutes=1):
            continue
        if event["event"] == "hold_started":
            if until and hold is None and usable(event):
                found[event["hold"]] = Hold(event, at, until)
        elif hold is None or hold.ended:
            continue
        elif event["event"] == "hold_ended":
            hold.ended = at
        elif until:
            if at > hold.lapses:
                hold.earlier.append((hold.start, hold.lapses))
                hold.start = at
            hold.until = until
    return list(found.values())


def on(holds, design, ticket, now):
    """The hold that covers this now, or None. The one that lasts longest, so that it says when to expect more."""
    return max((h for h in holds if h.active(now) and h.covers(design, ticket)), key=lambda h: h.until, default=None)


def time_held(holds, design, ticket, since, now):
    """How much of the time since then it was on hold. Holds that overlap count once."""
    total, reached = timedelta(0), since
    for start, end in sorted(s for h in holds if h.covers(design, ticket) for s in h.stretches(now)):
        start = max(start, reached)
        if end > start:
            total, reached = total + (end - start), end
    return total


def urgent(events):
    """The tickets of quick fixes for an incident that is still open. No hold covers those. A quick fix that names
    no incident counts for any."""
    still_open = {}
    for event in events:
        if event["event"] == "incident_opened":
            still_open[event.get("incident")] = event.get("design")
        elif event["event"] == "incident_closed":
            still_open.pop(event.get("incident"), None)
    found = set()
    for event in events:
        if event["event"] == "tickets_created" and event.get("quick_fix") is True and isinstance(event.get("tickets"), list) \
                and (still_open and event.get("incident") is None or event.get("incident") in still_open
                     or event.get("design") is not None and event.get("design") in still_open.values()):
            found |= {key for key in event["tickets"] if isinstance(key, str)}
    return found


# ---------------------------------------------------------------- commands


def length(text):
    match = re.fullmatch(r"(\d{1,4})\s*(m|min|h)", text.strip())
    spent = timedelta(**{"hours" if match[2] == "h" else "minutes": int(match[1])}) if match else timedelta(0)
    if not timedelta(0) < spent <= LONGEST:
        raise HoldError("--for must be a time such as 45m or 2h, and 24h at most. A longer hold is extended")
    return spent


def later(spent, now):
    return (now + spent).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_hold(events, args, now):
    if bool(args.project) + bool(args.design) + bool(args.ticket) != 1:
        raise HoldError("Say what to hold: --ticket (more than once is fine), --design or --project, and only one of them")
    if args.project and args.by != PO:
        raise HoldError("Only the Product Owner holds the whole project, on the owner's own words")
    reason = " ".join(args.reason.split())
    if not reason or len(reason) > MAX_REASON:
        raise HoldError(f"--reason must be plain words, {MAX_REASON} characters at most: the owner reads it")
    board, tickets = ledger.Board(events), list(dict.fromkeys(args.ticket or ()))
    for key in tickets:
        if key not in board.tickets or board.tickets[key]["state"] in ledger.CLOSED:
            raise HoldError(f"{key} isn't an open ticket in the ledger")
        if key in urgent(events):
            raise HoldError(f"{key} is the quick fix for an open incident. It never waits")
    if args.design and not any(e.get("design") == args.design for e in events):
        raise HoldError(f"The ledger has no idea called {args.design}")
    slugs = {board.tickets[key]["design"] for key in tickets}
    design = args.design or (slugs.pop() if len(slugs) == 1 else None)
    for hold in read(events, now):
        if hold.ended is None and (set(hold.tickets), hold.design) == (set(tickets), design):
            raise HoldError(f"{hold.id} already holds this. Extend it, or end it first")
    number = 1 + max((int(m[1]) for e in events if (m := re.fullmatch(r"hold-(\d{1,9})", str(e.get("hold"))))), default=0)
    return {"design": design, "event": "hold_started", "hold": f"hold-{number}", "project": bool(args.project),
            "tickets": tickets, "reason": reason, "until": later(length(args.time), now), "by": args.by}


def change(events, args, now):
    hold = next((h for h in read(events, now) if h.id == args.hold and h.ended is None), None)
    if hold is None:
        raise HoldError(f"No open hold called {args.hold}")
    if args.by not in (hold.by, PO):
        raise HoldError(f"{hold.id} was set by {hold.by}. Only that bot or the Product Owner can change it")
    line = {"design": hold.design, "event": "hold_ended", "hold": hold.id, "by": args.by}
    return line if args.command == "end" else \
        line | {"event": "hold_extended", "until": later(length(args.time), now)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    start = commands.add_parser("start", help="hold work on purpose")
    extend = commands.add_parser("extend", help="it takes longer: from now, look again after --for")
    end = commands.add_parser("end", help="the work goes on")
    for command in (start, extend, end):
        command.add_argument("ledger", type=Path)
        if command is not start:
            command.add_argument("hold", help="its id, such as hold-3")
        command.add_argument("--by", required=True, choices=(PO, PM))
        if command is not end:
            command.add_argument("--for", dest="time", required=True, help="when to look again: 45m or 2h, 24h at most")
    start.add_argument("--reason", required=True, help=f"plain words for the owner, {MAX_REASON} characters at most")
    start.add_argument("--ticket", action="append", help="a ticket to hold. Repeat it for more")
    start.add_argument("--design", help="hold one feature: its slug")
    start.add_argument("--project", action="store_true", help="hold everything. Product Owner only, on the owner's own words")
    commands.add_parser("list", help="the holds that haven't ended").add_argument("ledger", type=Path)
    args = parser.parse_args(argv)
    now = datetime.now(timezone.utc)
    try:
        if args.command == "list":
            print(json.dumps([{"hold": h.id, "covers": h.about(), "reason": h.reason, "by": h.by,
                               "since": h.start.isoformat(), "until": h.until.isoformat(), "active": h.active(now), "overdue": h.overdue(now)}
                              for h in read(ledger.load(args.ledger), now) if h.ended is None],
                             ensure_ascii=False, indent=2))
        else:
            build = new_hold if args.command == "start" else change
            print(ledger.append(args.ledger, lambda events: build(events, args, now))["hold"])
    except (HoldError, OSError) as error:
        print(error, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
