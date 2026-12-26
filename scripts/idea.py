#!/usr/bin/env python3
"""Which Product Owner chat an idea belongs to, and where every idea stands. Uses no AI.

    python3 scripts/idea.py start <ledger.jsonl> <slug> --chat <chat id> --title "Dark mode"
    python3 scripts/idea.py chat <ledger.jsonl> <slug>
    python3 scripts/idea.py list <ledger.jsonl>

The Product Owner runs `start` when the owner brings an idea, and again if it
moves to another chat. Other bots run `chat` to send a message to the right one:
it prints the chat id, or nothing (exit 1) when there is none, which means the
Product Owner's Home Chat. `list` prints one line per idea, newest first.
Exits 2 when refused.
"""

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import card  # noqa: E402
import ledger  # noqa: E402
import snapshot  # noqa: E402

SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
CHAT = re.compile(r"[0-9A-Za-z][0-9A-Za-z_-]*")
STEPS = {
    "idea_started": "being designed",
    "g1_approved": "being planned",
    "g2_approved": "being built",
    "staged": "ready for your final OK",
    "g3_approved": "approved",
    "released": "live",
    "dropped": "dropped",
    "bug_accepted": "a bug, being looked into",
    "cancel_requested": "being cancelled",
    "design_reopened": "being designed again",
    "next_milestone": "live, the next part is being planned",
    "hotfix_released": "live",
    "rolled_back": "undone, waiting for a fix",
}
BEGINS = ("idea_started", "g1_approved", "bug_accepted")


def chat_of(events, slug):
    """The chat the idea was last recorded in, or None."""
    chats = [e["chat"] for e in events
             if e.get("event") == "idea_started" and e.get("design") == slug and isinstance(e.get("chat"), str)]
    return chats[-1] if chats else None


def merged_without_an_idea(events):
    """Names under which nothing was recorded but reviews and then a merge, such as an update of the crew's own rules."""
    last, more = {}, set()
    for event in events:
        kind, slug = event.get("event"), event.get("design")
        if not isinstance(slug, str) or kind in ("nudged", "policy_refused", *ledger.ASIDE):
            continue
        last[slug] = kind
        if event.get("ticket") or kind not in (*snapshot.REVIEW_LINES, "merged"):
            more.add(slug)
    return {slug for slug, kind in last.items() if kind == "merged" and slug not in more}


def ideas(events):
    """One entry per idea, newest activity first: slug, title, step, and any open card's title."""
    found, releases = {}, {}
    for number, event in enumerate(events):
        step = STEPS.get(event.get("event"))
        undone, several = snapshot.record_release(event, releases), event.get("designs")
        slugs = undone or (several if isinstance(several, list) else [event.get("design")])
        if event.get("event") == "rolled_back" and event.get("env") != "production":
            continue
        for slug in slugs:
            if not isinstance(slug, str) or not slug:
                continue
            idea = found.setdefault(slug, {"slug": slug, "title": slug, "step": "started", "bug": False, "plan": False,
                                          "quick": False, "more": False})
            idea["last"] = number
            kind = event.get("event")
            fix = kind == "tickets_created" and event.get("quick_fix") is True or kind == "hotfix_released" \
                or kind == "rolled_back" and not undone
            idea["quick"] = idea["quick"] or fix and idea["step"] == "started"
            if fix and not idea["quick"]:
                continue        # a quick fix ends nothing else the idea is at
            if kind == "idea_started":
                idea["title"] = event.get("title") or slug
                if idea["step"] not in ("started", STEPS["dropped"]):       # moved to another chat: the step stays
                    continue
            closing = idea["step"] in (STEPS["dropped"], STEPS["cancel_requested"])
            if closing and kind not in (*BEGINS, "dropped", "g2_approved", "tickets_created"):
                continue        # tidying up changes nothing
            if kind in BEGINS:
                idea["bug"], idea["plan"] = kind == "bug_accepted", kind == "g1_approved"
            idea["plan"] = idea["plan"] and kind != "g2_approved"       # not approved yet
            if kind == "g2_approved":
                idea["more"] = bool(event.get("milestone")) and event.get("last") is not True
            undesigned = idea["bug"] or idea["step"] in ("started", STEPS["idea_started"], STEPS["rolled_back"])
            if kind == "tickets_created" and closing and idea["plan"]:
                idea["step"] = STEPS["g1_approved"]
            elif kind == "tickets_created" and (undesigned or closing):
                # Without an approved design it's a bug. Tickets for a cancelled idea bring it back.
                idea["step"] = STEPS["g2_approved"] if closing and not idea["bug"] else "being fixed"
            elif step:
                idea["step"] = step
    for slug, (how, live) in ledger.set_up_only(events).items():        # nothing of it goes to staging, so this is the end
        idea = found.get(slug)
        if idea and how == "done" and idea["step"] in ("started", "being fixed", STEPS["g2_approved"]) and (live or not idea["more"]):
            idea["step"] = STEPS["released"] if live else "finished"
    for slug in merged_without_an_idea(events) & found.keys():
        found[slug]["step"] = "merged, a change without an idea behind it"
    for waiting in card.open_cards(events):
        if waiting.get("design") in found:
            found[waiting["design"]]["waiting"] = waiting.get("title")
    return sorted(found.values(), key=lambda idea: -idea["last"])


def started(args):
    if not SLUG.fullmatch(args.slug):
        raise card.CardError("The slug is lowercase words joined by hyphens, such as dark-mode")
    if not CHAT.fullmatch(args.chat):
        raise card.CardError("That isn't a chat id. Use the id from `orca bot chats --json`")
    title = card.short(args.title, "The title")
    return lambda events: {"design": args.slug, "event": "idea_started", "chat": args.chat, "title": title}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (("start", "record which chat an idea belongs to"), ("chat", "print an idea's chat id"),
                       ("list", "where every idea stands")):
        command = commands.add_parser(name, help=text)
        command.add_argument("ledger", type=Path)
        if name != "list":
            command.add_argument("slug")
        if name == "start":
            command.add_argument("--chat", required=True)
            command.add_argument("--title", required=True, help=f"plain words, {card.MAX_TITLE} characters at most")
    args = parser.parse_args(argv)
    try:
        if args.command == "start":
            ledger.append(args.ledger, started(args))
            print(f"{args.slug} belongs to chat {args.chat}")
            return 0
        events = ledger.load(args.ledger)
        if args.command == "chat":
            chat = chat_of(events, args.slug)
            if chat:
                print(chat)
            return 0 if chat else 1
        for idea in ideas(events):
            waiting = f" · waiting for you: {idea['waiting']}" if idea.get("waiting") else ""
            print(f"{idea['title']} ({idea['slug']}): {idea['step']}{waiting}")
    except (card.CardError, OSError) as error:
        print(error, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
