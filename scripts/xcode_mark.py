"""Who may have the seat for Xcode: the seat asks the ledger (D-081). Uses no AI.

For heavy_run.py --xcode and turn.py. Where an idea works by the rules of D-082, the Architect marks every ticket with
`ticket_marked`: "yes" when something has to be seen or touched on a screen, "no" when tests and calling the code prove
it. There, a ticket without a mark counts as "no", for whoever builds it and whoever reviews it. An idea without any
mark works as before: its tickets get the seat, one at a time. The full check doesn't ask: it goes by the changed files.
"""

import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
import crewcontrol as cc  # noqa: E402
import ledger  # noqa: E402
import projects  # noqa: E402

# This file beside the seat means: nobody gets in without saying for what. It's made together with `on` (D-082). The
# short test needs `on` alone, because it has no ledger.
SWITCH = "marks"


def outside(seat_dir, from_door):
    """Why whoever asks can't have the seat: once the crew works this way, only the door hands work on, and the door
    looks whether macOS really keeps the caller inside the fence (D-084). None when it's fine."""
    if from_door or not (Path(seat_dir) / SWITCH).exists():
        return None
    return ("this wasn't started from inside the crew's fence. A worker's workspace gets it from xcode_turn/workspace.py. "
            "Tell the Project Manager")


def refusal(profile, ticket, feature, seat_dir):
    """Why this work can't have the seat, or None when it can."""
    if not ticket and not feature:
        return "say what it's for, with --ticket <KEY>, or --feature <slug> for the review of a whole feature" \
            if (Path(seat_dir) / SWITCH).exists() else None
    if ticket and feature:
        return "give a ticket or a feature, not both"
    if not profile:
        return "without the app's profile nobody can look the ticket up. Add --profile"
    try:
        events = ledger.load(projects.folder_of(profile) / ".crewcontrol" / "ledger.jsonl")
    except (cc.PolicyError, OSError) as error:
        return f"the ledger can't be read ({error})"
    return ticket_refusal(ticket, events) if ticket else feature_refusal(feature, events)


def marked_ideas(events):
    return {event.get("design") for event in events if event["event"] == "ticket_marked"}


def ticket_refusal(ticket, events):
    history = ledger.coding_history(events).get(ticket, [])
    if "codex" in history and history[-1] != "claude":
        return f"{ticket} has a Codex worker. Stop it and have the Builder hand the ticket to Claude before using Xcode"
    mark = ledger.marks(events).get(ticket)
    if mark == "yes":
        return None
    if mark == "no":
        return (f"{ticket} is marked as needing no screen. Its building and its review use no app build, simulator or screen. If it "
                "can't be proven without, the ticket is wrong: it goes back to the Architect")
    known = ledger.Board(events).tickets.get(ticket)
    if not known:
        return f"the ledger doesn't know {ticket}. Give the key of the ticket you work on"
    if known["design"] in marked_ideas(events):
        return f"{ticket} has no mark in the ledger. Ask the Architect to record `ticket_marked`"
    return None


def feature_refusal(slug, events):
    """A whole feature is looked at once, in its own review. That one names no ticket."""
    if all(event.get("design") != slug for event in events):
        return f"the ledger doesn't know {slug}"
    if slug not in marked_ideas(events):
        return None
    merged = {event.get("pr") for event in events if event["event"] == "merged"}
    asked = any(event["event"] == "review_requested" and event.get("design") == slug and event.get("integration") is True
                and event.get("ticket") is None and event.get("pr") not in merged for event in events)
    return None if asked else f"no review of the whole feature {slug} was asked for. For a ticket, give --ticket <KEY>"
