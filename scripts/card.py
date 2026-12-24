#!/usr/bin/env python3
"""Record the cards the owner gets, and what they answer. Uses no AI.

    python3 scripts/card.py send <ledger.jsonl> --kind blocked --by ProductOwner \\
        --title "Pick allowed sites" --design import --ticket APP-12 --recommends "Top 50 sites"
    python3 scripts/card.py answer <ledger.jsonl> <card id> "Top 50 sites"
    python3 scripts/card.py close <ledger.jsonl> <card id> "Fixed before you answered"
    python3 scripts/card.py open <ledger.jsonl>

`send` prints the card's id, which `answer` and `close` need. `open` prints the
cards still waiting, oldest first, as JSON. This only records: sending the card
to the owner is still the bot's job. Exits 0 when done, 2 when refused.
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ledger import BOTS, _key, _slug, append, load  # noqa: E402

KINDS = ("design", "question", "plan", "blocked", "try", "quick-fix", "setup", "incident", "security")
SEVERAL = ("question", "setup", "incident", "security")     # different ones can wait at the same time
MAX_TITLE = 40      # it's shown in very large type


class CardError(Exception):
    pass


def open_cards(events):
    """Cards sent and not yet answered or closed, oldest first."""
    cards = {}
    for event in events:
        if event.get("event") == "card_sent":
            cards[event.get("card")] = event
        elif event.get("event") in ("card_answered", "card_closed"):
            cards.pop(event.get("card"), None)
    return list(cards.values())


def short(value, name):
    value = " ".join(value.split())
    if not value:
        raise CardError(f"{name} is empty")
    if len(value) > MAX_TITLE:
        raise CardError(f"{name} is {len(value)} characters; keep it to {MAX_TITLE}")
    return value


def highest_number(events):
    """The highest number a card ever had, also on a damaged line that a repair moved out."""
    names = [event.get("card") for event in events]
    for event in events:
        if event.get("event") == "ledger_repaired" and isinstance(event.get("lines"), list):
            names += re.findall(r'"card"\s*:\s*"([^"]*)"', "\n".join(map(str, event["lines"])))
    found = (re.fullmatch(r"[a-z-]+-(\d{1,9})", name) for name in names if isinstance(name, str))
    return max((int(number[1]) for number in found if number), default=0)


def new_card(events, args):
    for name, value, check in (("--design", args.design, _slug), ("--ticket", args.ticket, _key)):
        wrong = value is not None and check(value)
        if wrong:
            raise CardError(f"{name} {wrong}")
    title = short(args.title, "The title")
    recommends = short(args.recommends, "The recommendation") if args.recommends else None
    for card in open_cards(events):
        if (card.get("kind"), card.get("design"), card.get("ticket")) == (args.kind, args.design, args.ticket) \
                and (args.kind not in SEVERAL or card.get("title") == title):
            raise CardError(f"{card['card']} is still open for this. Answer or close it first")
    return {"design": args.design, "event": "card_sent", "card": f"{args.kind}-{highest_number(events) + 1}", "kind": args.kind,
            "title": title, "by": args.by, "ticket": args.ticket, "recommends": recommends, "file": args.file}


def settled(events, args):
    for card in open_cards(events):
        if card.get("card") == args.card:
            text = " ".join(args.text.split())
            if not text:
                raise CardError("Say what the answer or reason was")
            event, field = ("card_answered", "answer") if args.command == "answer" else ("card_closed", "reason")
            return {"design": card.get("design"), "event": event, "card": args.card, field: text}
    raise CardError(f"No open card called {args.card}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    send = commands.add_parser("send", help="record a card just sent to the owner")
    send.add_argument("ledger", type=Path)
    send.add_argument("--kind", required=True, choices=KINDS)
    send.add_argument("--by", required=True, choices=BOTS)
    send.add_argument("--title", required=True, help=f"plain words, {MAX_TITLE} characters at most")
    send.add_argument("--design", help="design slug")
    send.add_argument("--ticket", help="ticket key, for a blocked ticket")
    send.add_argument("--recommends", help="the recommended option, in a few words")
    send.add_argument("--file", help="where the card is saved")
    for name, text in (("answer", "what the owner answered"), ("close", "why it no longer needs an answer")):
        command = commands.add_parser(name)
        command.add_argument("ledger", type=Path)
        command.add_argument("card")
        command.add_argument("text", help=text)
    commands.add_parser("open", help="list the cards still waiting").add_argument("ledger", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "open":
            print(json.dumps(open_cards(load(args.ledger)), ensure_ascii=False, indent=2))
        else:
            build = new_card if args.command == "send" else settled
            print(append(args.ledger, lambda events: build(events, args))["card"])
    except (CardError, OSError) as error:
        print(error, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
