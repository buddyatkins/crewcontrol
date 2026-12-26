#!/usr/bin/env python3
"""Is a pull request waiting for a review nobody has started? Uses no AI.

    python3 scripts/review_waiting.py <profile> <ledger.jsonl>

The precheck for the Reviewer's 30-minute sweep. Exits 0 (wake the Reviewer)
when something is waiting, 1 when nothing is, and always 1 while the crew is
stopped or the project is paused. Cancelled work and work on hold (hold.py)
aren't listed. Neither is a
version whose checks fail or still run, unless its review was asked for. If it can't tell, it exits 0, so a broken
check is noticed instead of quietly switching the sweep off.
"""

import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import crewcontrol  # noqa: E402
import hold  # noqa: E402
import ledger  # noqa: E402
import snapshot  # noqa: E402

SETTLE = timedelta(minutes=10)       # leave new work time to be picked up normally
ABANDONED = timedelta(minutes=60)    # a review started this long ago with no verdict has died
FIELDS = "number,title,body,headRefOid,headRefName,baseRefName,isDraft,updatedAt"


def left_alone(pr, events, branches, now):
    """Does this pull request belong to a ticket or a design that was cancelled, or that is on hold? Taking the
    design out of staging still needs a review, and so does the live app's quick fix. Same rules as the policy."""
    head, base = pr["headRefName"], pr["baseRefName"]
    title, body = pr.get("title") or "", pr.get("body") or ""
    if snapshot.titled_take_out({"number": pr["number"], "title": title, "body": body, "base": base,
                                 "head_branch": head}, events, branches):
        return False
    board = ledger.Board(events)
    started = {e.get("branch"): e.get("ticket") for e in events if e["event"] == "ticket_started" and e.get("branch")}
    key = board.owner.get(pr["number"]) or started.get(head) or snapshot.find_ticket([head], board.tickets, title, body)
    ticket = board.tickets.get(key, {})
    if key in snapshot.cancelled_tickets(events):
        return True
    slug = snapshot.branch_design(branches, base, head) or ticket.get("design")
    if (key in board.tickets or base != branches.production) and key not in hold.urgent(events) and hold.on(hold.read(events, now), slug, key, now):
        return True
    if ticket.get("quick_fix"):
        return False
    return snapshot.design_states(events).get(slug, snapshot.NEW_DESIGN)["cancelled"]


def ready(prs, numbers, events, checks):
    """Of these pull requests, the ones to review now. One whose checks fail or still run isn't finished,
    unless a review of that version was asked for. checks: number -> its state, as in a snapshot."""
    asked = {(e.get("pr"), e.get("head")) for e in events if e["event"] == "review_requested"}
    versions = {pr["number"]: pr["headRefOid"] for pr in prs}
    return [number for number in numbers
            if (number, versions[number]) in asked or checks.get(number) not in ("failing", "pending")]


def waiting(prs, events, branches, now):
    """Numbers of the open pull requests whose current version nobody is reviewing."""
    handled, called, judged = set(), set(), {}      # judged: ticket -> its versions that have a verdict
    for event in events:
        kind, version = event.get("event"), (event.get("pr"), event.get("head"))
        if kind == "architect_call":
            called |= judged.get(event.get("ticket"), set())
        elif kind == "review_requested" and (event.get("retest") is True or version in called):
            # Asked again about a version that has a verdict: a retest, or to judge it against the Architect's call.
            if now - crewcontrol.parse_time(event["ts"], "ts") >= SETTLE:
                handled.discard(version)
        elif kind == "review_started" and now - crewcontrol.parse_time(event["ts"], "ts") > ABANDONED:
            continue
        elif kind in ("review_started", "verdict", "retested"):
            handled.add(version)
            if kind == "verdict":
                called.discard(version)
                judged.setdefault(event.get("ticket"), set()).add(version)
    # Releases and merge-backs carry work that was already reviewed.
    already_reviewed = {(branches.staging, branches.production), (branches.production, branches.staging)}
    return [pr["number"] for pr in prs
            if not pr["isDraft"]
            and (pr["headRefName"], pr["baseRefName"]) not in already_reviewed
            and now - crewcontrol.parse_time(pr["updatedAt"], "updatedAt") >= SETTLE
            and (pr["number"], pr["headRefOid"]) not in handled
            and not left_alone(pr, events, branches, now)]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        profile = crewcontrol.load_profile(argv[0])
        # A damaged line elsewhere doesn't hide that the owner stopped the crew.
        if profile.paused or snapshot.crew_state(ledger.load(argv[1])) == "stopped":
            print("The crew is stopped, so nobody is woken")
            return 1
        if not profile.repository:
            raise crewcontrol.PolicyError("The profile has no repository")
        events = snapshot.read_ledger(Path(argv[1])) if Path(argv[1]).exists() else []
        out = subprocess.run(["gh", "pr", "list", "--repo", profile.repository, "--state", "open",
                              "--limit", "100", "--json", FIELDS],
                             capture_output=True, text=True, check=True, timeout=45).stdout
        prs = json.loads(out)
        found = waiting(prs, events, profile.branches, datetime.now(timezone.utc))
        if found:
            checks = {pr["number"]: pr["checks"] for pr in snapshot.read_pull_requests(profile.repository, found)}
            found = ready(prs, found, events, checks)
    except (crewcontrol.PolicyError, snapshot.SourceError, OSError, ValueError, KeyError,
            TypeError, AttributeError, subprocess.SubprocessError) as error:
        print(f"Can't tell what's waiting ({error}); waking the Reviewer to look")
        return 0
    if found:
        print("Waiting for review: " + ", ".join(f"#{number}" for number in found))
        return 0
    print("Nothing is waiting for review")
    return 1


if __name__ == "__main__":
    sys.exit(main())
