"""Who may have the seat for Xcode: the seat asks the ledger (D-081). Uses no AI.

For heavy_run.py --xcode and turn.py. The Architect marks every ticket with `ticket_marked`: "yes" when something has
to be seen or touched on a screen, "no" when tests and calling the code prove it. A ticket without a mark counts as
"no", for whoever builds it and whoever reviews it. The full check doesn't ask: it goes by the changed files.
"""

import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
import crewcontrol as cc  # noqa: E402
import ledger  # noqa: E402
import projects  # noqa: E402

SWITCH = "marks"        # this file beside the seat means: nobody gets in without saying for what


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


def ticket_refusal(ticket, events):
    mark = ledger.marks(events).get(ticket)
    if mark == "yes":
        return None
    if mark == "no":
        return (f"{ticket} is marked \"Xcode: no\". Its building and its review use no app build, simulator or screen. If it "
                "can't be proven without, the ticket is wrong: it goes back to the Architect")
    return f"{ticket} has no mark for Xcode in the ledger. Ask the Architect to record `ticket_marked`"


def feature_refusal(slug, events):
    """A whole feature is looked at once, in its own review. That one names no ticket."""
    merged = {event.get("pr") for event in events if event["event"] == "merged"}
    asked = any(event["event"] == "review_requested" and event.get("design") == slug and event.get("integration") is True
                and event.get("ticket") is None and event.get("pr") not in merged for event in events)
    return None if asked else f"no review of the whole feature {slug} was asked for. For a ticket, give --ticket <KEY>"
