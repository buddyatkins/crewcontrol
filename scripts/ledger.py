#!/usr/bin/env python3
"""Record the crew's save points, mend a damaged ledger, keep Linear matching. Uses no AI.

    python3 scripts/ledger.py add <ledger.jsonl> '<json without ts>' [--profile <profile>]
    python3 scripts/ledger.py repair <ledger.jsonl>
    python3 scripts/ledger.py sync <profile> <ledger.jsonl>

`add` puts the time on the line, checks it and makes sure it's on the disk. With
a profile that has [linear], it then updates the ticket there. Linear is a copy:
if that fails you get a warning, and the line is still recorded.

`repair` moves lines that can't be read (a power cut can leave half a line) to
ledger.damaged.jsonl and prints each one, so it can be recorded again.

`sync` reads the team's tickets once and corrects those that are behind. Tickets
the ledger doesn't know are left alone.

An idea's main ticket (`parent` in tickets_created) only groups the others in Linear.
It's never worked on itself: its state there follows the idea.

Exits 0 when done and 2 when refused. `sync` exits 1 when Linear couldn't be
read or changed: carry on, nothing waits for it.
"""

import argparse
import contextlib
import fcntl
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import crewcontrol as cc  # noqa: E402

BOTS = ("ProductOwner", "Designer", "Architect", "ProjectManager", "Builder", "Reviewer", "Release", "Monitor")
TICKET_STEPS = ("not_started", "building", "waiting_review", "in_review", "fixing", "with_architect", "rebuilding",
                "passed", "merged_not_recorded", "check_github", "merged", "cancelled")
IDEA_STEPS = ("designing", "planning", "plan_waiting", "building", "ready_for_staging", "on_staging", "approved",
              "released", "merge_back", "undone", "announcing", "next_milestone", "cancelling", "merged_not_recorded",
              "incident", "hold", "live", "finished", "dropped")
ANSWERED = "answered"       # the owner answered a card and nothing followed
CLOSED = ("merged", "cancelled")
HOLDS = ("hold_started", "hold_extended", "hold_ended")     # hold.py writes and reads these
ASIDE = ("ticket_marked", "ticket_raised", "early_look", "readers_drawn", *HOLDS)     # says something about the work, and moves none of it
LINEAR_TIMEOUT = 20         # seconds for one command
HOPELESS = ("linear_rate_limited", "linear_not_connected", "linear_auth_expired", "linear_network_error",
            "linear_timeout", "linear_invalid_workspace")       # Orca's error codes after which the next command fails too
KEY = re.compile(r"[A-Z][A-Z0-9]*-\d+")
SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")


class LedgerError(Exception):
    """The message is for people."""


# ---------------------------------------------------------------- reading and writing


def parse_line(line):
    """The event on a line, or None when it can't be read. Same rule as snapshot.read_ledger."""
    try:
        event = json.loads(line)
    except (ValueError, RecursionError):
        return None
    return event if isinstance(event, dict) and isinstance(event.get("event"), str) else None


def read_events(text):
    """Every readable ledger line. A broken line is reported, never fatal."""
    events = []
    for number, line in enumerate(text.split("\n"), 1):
        if not line.strip():
            continue
        event = parse_line(line)
        if event is None:
            print(f"Skipped ledger line {number}: it can't be read. `ledger.py repair` moves it out", file=sys.stderr)
        else:
            events.append(event)
    return events


def load(path):
    """The readable events, or none when there's no ledger yet."""
    path = Path(path)
    return read_events(path.read_bytes().decode("utf-8", "replace")) if path.exists() else []


def encode(event):
    text = json.dumps(event, ensure_ascii=False)
    for odd in "\x85\u2028\u2029":      # some readers take these for the end of a line
        text = text.replace(odd, f"\\u{ord(odd):04x}")
    return text.encode("utf-8", "backslashreplace") + b"\n"


def stamp():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def to_disk(handle):
    handle.flush()
    os.fsync(handle.fileno())
    if hasattr(fcntl, "F_FULLFSYNC"):   # on a Mac, fsync alone can stop at the drive's own memory
        with contextlib.suppress(OSError):
            fcntl.fcntl(handle.fileno(), fcntl.F_FULLFSYNC)


def folder_to_disk(folder):
    """So a new or replaced file is still there after a power cut."""
    handle = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(handle)
    finally:
        os.close(handle)


@contextlib.contextmanager
def locked(path):
    """The ledger, open and held. `repair` replaces the file, so whoever was
    waiting for the old one has to open the new one."""
    while True:
        handle = path.open("a+b", buffering=0)
        try:
            fcntl.flock(handle, fcntl.LOCK_EX)
            if path.exists() and os.path.samestat(os.fstat(handle.fileno()), path.stat()):
                yield handle
                return
        finally:
            handle.close()


def write_whole(handle, data):
    """Add data after whatever is there. A cut-off last line keeps a line of its own."""
    size = handle.seek(0, os.SEEK_END)
    if size:
        handle.seek(size - 1)
        if handle.read(1) != b"\n":
            data = b"\n" + data
    try:
        while data:
            data = data[handle.write(data):]
        to_disk(handle)
    except OSError:
        with contextlib.suppress(OSError):      # a full disk must not leave half a line
            os.ftruncate(handle.fileno(), size)
        raise


def append(path, build):
    """Read, decide and add one line while holding the file, so two bots can't collide."""
    path = Path(path).resolve()
    with locked(path) as ledger:
        ledger.seek(0)
        data = ledger.read()
        fields = build(read_events(data.decode("utf-8", "replace")))
        event = {"ts": stamp()} | {key: value for key, value in fields.items() if key != "ts"}
        write_whole(ledger, encode(event))
        if not data:
            folder_to_disk(path.parent)
    return event


def repair(path):
    """Move unreadable lines out and return them. The ledger is replaced in one
    step, after the lines are safe in the other file, so stopping halfway loses nothing."""
    path = Path(path).resolve()
    if not path.exists():
        raise LedgerError(f"There's no ledger at {path}")
    with locked(path) as ledger:
        ledger.seek(0)
        good, bad, changed = [], [], False
        for raw in ledger.read().split(b"\n"):
            if not raw.strip():
                continue
            try:
                line = raw.decode("utf-8")
                event = parse_line(line)
            except UnicodeDecodeError:
                event = None
            if event is None:
                bad.append(raw)
            elif len(line.splitlines()) > 1:        # readable, but not by every reader
                good.append(encode(event))
                changed = True
            else:
                good.append(raw + b"\n")
        if not bad and not changed:
            return []
        lines = [raw.decode("utf-8", "backslashreplace") for raw in bad]
        if bad:
            damaged = path.with_name(f"{path.stem}.damaged{path.suffix}")
            with damaged.open("a+b", buffering=0) as kept:
                kept.seek(0)
                already = set(kept.read().split(b"\n"))     # from a repair that was cut short
                new = [raw for raw in dict.fromkeys(bad) if raw not in already]
                if new:
                    write_whole(kept, b"\n".join(new) + b"\n")
            good.append(encode({"ts": stamp(), "design": None, "event": "ledger_repaired", "lines": lines}))
        number, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
        try:
            with os.fdopen(number, "wb") as out:
                out.write(b"".join(good))
                to_disk(out)
            shutil.copymode(path, temporary)
            os.replace(temporary, path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(temporary)
            raise
        folder_to_disk(path.parent)
    return lines


# ---------------------------------------------------------------- checking a new line


def _text(value):
    return None if isinstance(value, str) and value.strip() else "must be text"


def _number(value):
    return None if type(value) is int and value > 0 else "must be a whole number above zero"


def _sha(value):
    return None if isinstance(value, str) and cc.SHA.fullmatch(value) else \
        "must be the full commit SHA, all 40 characters in lower case"


def _key(value):
    return None if isinstance(value, str) and KEY.fullmatch(value) else "must be a ticket key, such as APP-12"


def _slug(value):
    return None if isinstance(value, str) and SLUG.fullmatch(value) else \
        "must be the idea's slug: lowercase words joined by hyphens"


def _keys(value):
    return None if isinstance(value, list) and value and not any(map(_key, value)) else \
        "must be a list of ticket keys, such as [\"APP-12\"]"


def _slugs(value):
    return None if isinstance(value, list) and value and not any(map(_slug, value)) else "must be a list of slugs"


def _ratings(value):
    return None if isinstance(value, dict) and value and not any(map(_key, value)) \
        and all(isinstance(rating, str) and rating in cc.RATINGS for rating in value.values()) else \
        f"must give {', '.join(cc.RATINGS)} for each key, such as {{\"APP-12\": \"low\"}}"


def _subjects(value):
    return None if isinstance(value, list) and value and all(isinstance(one, str) and one in cc.SUBJECTS for one in value) \
        and len(set(value)) == len(value) else f"must be a list of the readers that start: {', '.join(cc.SUBJECTS)}"


def _read_by(value):
    return None if isinstance(value, dict) and set(value) <= set(cc.SUBJECTS) \
        and all(isinstance(one, str) and one in (*cc.AGENTS, cc.JUDGE) for one in value.values()) else \
        'must say who read each subject, claude, codex or judge, such as {"tests": "codex"}'


def _switch(value):
    return None if type(value) is bool else "must be true or false"


def _one(*allowed):
    return lambda value: None if isinstance(value, str) and value in allowed else f"must be {' or '.join(allowed)}"


def _maybe(check):
    """null is an answer too."""
    def either(value):
        return None if value is None else check(value)
    either.nullable = True
    return either


_ENV = _one(*cc.ENVIRONMENTS)
_OWNER = _one("owner")
# What each line needs besides design and event. Extra fields are kept.
FIELDS = {
    "g1_approved": {"doc": _text, "by": _OWNER},
    "g2_approved": {"brief": _text, "by": _one("owner", "product_owner")},
    "g3_approved": {"by": _OWNER},
    "hotfix_approved": {"pr": _number, "head": _sha, "by": _OWNER},
    "settled": {"question": _text, "answer": _text, "by": _one("product_owner")},
    "bug_accepted": {"by": _one("product_owner")},
    "design_reopened": {"by": _one("product_owner"), "reason": _text},
    "next_milestone": {"by": _one("product_owner")},
    "tickets_created": {"tickets": _keys, "by": _one("architect")},
    "ticket_marked": {"ticket": _key, "by": _one("architect")},
    "ticket_raised": {"ticket": _key, "level": _one(*cc.RATINGS[1:]), "reason": _text, "by": _one("architect", "reviewer")},
    "early_look": {"ticket": _key, "pictures": _text, "by": _one("product_owner")},
    "architect_call": {"ticket": _key, "call": _one("change_approach", "split", "accept_with_followup", "drop")},
    "ticket_started": {"ticket": _key, "kind": _one("build", "fix", "retry", "setup"), "branch": _text, "dispatch": _text},
    "ticket_done": {"ticket": _key, "by": _one("release"), "note": _text},
    "review_requested": {"ticket": _maybe(_key), "pr": _number, "head": _sha, "round": _number},
    "review_started": {"pr": _number, "head": _sha},
    "readers_drawn": {"ticket": _maybe(_key), "pr": _number, "head": _sha, "round": _number, "readers": _subjects},
    "verdict": {"ticket": _maybe(_key), "pr": _number, "head": _sha, "base_sha": _sha,
                "verdict": _one(*cc.VERDICTS), "round": _number},
    "retested": {"pr": _number, "head": _sha, "base_sha": _sha},
    "merged": {"pr": _number, "head": _sha, "into": _text},
    "staged": {"pr": _number, "sha": _sha},
    "released": {"pr": _number, "sha": _sha, "designs": _slugs},
    "rolled_back": {"env": _ENV, "from": _sha, "to": _sha, "reason": _text},
    "hotfix_released": {"pr": _number, "sha": _sha},
    "ticket_cancelled": {"ticket": _key, "reason": _text},
    "cancel_requested": {"reason": _text},
    "live_announced": {},
    "dropped": {"pr": _maybe(_number), "stage": _one("design", "plan", "build", "staging")},
    "nudged": {"ticket": _maybe(_key), "step": _one(*dict.fromkeys((*TICKET_STEPS, *IDEA_STEPS, ANSWERED))),
               "to": _one(*BOTS)},
    "wrapped_up": {"note": _text},
    "live_checks": {"env": _ENV, "sha": _sha, "result": _one("pass", "fail"), "run": _text},
    "incident_opened": {"incident": _text, "severity": _one(*cc.SEVERITIES), "env": _ENV, "sha": _sha,
                        "report": _text},
    "incident_closed": {"incident": _text, "resolution": _one("rolled_back", "hotfix", "other")},
    "all_clear": {"env": _ENV, "sha": _sha},
    "policy_refused": {"reason": _text},
}
# Checked when they are there. Leaving one out means null.
OPTIONAL = {
    "g2_approved": {"milestone": _maybe(_text), "last": _switch}, "g3_approved": {"milestone": _maybe(_text)},
    "hotfix_approved": {"incident": _maybe(_text)}, "architect_call": {"followup": _maybe(_key)},
    "tickets_created": {"parent": _maybe(_key), "setup": _keys, "quick_fix": _switch, "milestone": _maybe(_text),
                        "incident": _maybe(_text), "levels": _ratings},
    "ticket_started": {"level": _one(*cc.LEVELS), "provider": _one(*cc.AGENTS), "codex_without_xcode": _switch},
    "ticket_marked": {"screen": _one("yes", "no"), "xcode": _one("yes", "no"), "for": _text},     # one of the first two
    "review_requested": {"integration": _switch, "retest": _switch}, "merged": {"merge_back": _switch},
    "review_started": {"ticket": _key, "round": _number, "provider": _one(*cc.AGENTS)},
    "verdict": {"provider": _one(*cc.AGENTS), "integration": _switch, "check_failed": _switch, "level": _one(*cc.LEVELS),
                "readers": _read_by},
    "released": {"backup": _maybe(_text)}, "rolled_back": {"incident": _maybe(_text)},
    "hotfix_released": {"incident": _maybe(_text)}, "policy_refused": {"ticket": _maybe(_key)},
}
SETUP_START = {"branch": _maybe(_text), "dispatch": _maybe(_text)}     # the Release bot has no worker
# Readers look things up by these. On a line that doesn't check them, a list there would stop them all.
SINGLE = {name for fields in (*FIELDS.values(), *OPTIONAL.values()) for name in fields} \
    - {"tickets", "setup", "designs", "levels", "readers"} | {"card"}
NO_DESIGN = ("wrapped_up",)
MAYBE_NO_DESIGN = ("live_checks", "incident_opened", "incident_closed", "all_clear", "policy_refused", "released",
                   "rolled_back", "hotfix_released")
OWN_SCRIPT = {"card_sent": "card.py send", "card_answered": "card.py answer", "card_closed": "card.py close",
              "idea_started": "idea.py start", "crew_state": "crew_state.py set", "ledger_repaired": "ledger.py repair",
              "hold_started": "hold.py start", "hold_extended": "hold.py extend", "hold_ended": "hold.py end"}


def checked(text):
    """The event to record, or LedgerError with everything that's wrong with it."""
    def odd(value):
        raise ValueError(f"{value} isn't allowed")
    try:
        event = json.loads(text, parse_constant=odd)
    except (ValueError, RecursionError) as error:
        raise LedgerError(f"That isn't valid JSON ({error})") from None
    if not isinstance(event, dict):
        raise LedgerError('Give one JSON object, such as {"design": "dark-mode", "event": "…"}')
    kind = event.get("event")
    if isinstance(kind, str) and kind in OWN_SCRIPT:
        raise LedgerError(f"{kind} lines are written by `{OWN_SCRIPT[kind]}`")
    if not isinstance(kind, str) or kind not in FIELDS:
        raise LedgerError(f"Unknown event {kind!r}. Use one of: {', '.join(sorted(FIELDS))}")
    problems = []

    def look(name, check):
        wrong = check(event[name]) if name in event else "is missing"
        if wrong:
            problems.append(f"{name} {wrong}")

    if kind in NO_DESIGN:
        if event.setdefault("design", None) is not None:
            problems.append("design must be null")
    else:
        either = kind in MAYBE_NO_DESIGN or kind == "nudged" and event.get("step") in ("incident", "hold")
        look("design", _maybe(_slug) if either else _slug)
    setup = SETUP_START if (kind, event.get("kind")) == ("ticket_started", "setup") else {}
    for name, check in FIELDS[kind].items():
        if name not in setup:
            look(name, check)
    for name, check in (OPTIONAL.get(kind, {}) | setup).items():
        if hasattr(check, "nullable"):
            event.setdefault(name, None)
        if name in event:
            look(name, check)
    if kind in ("verdict", "review_requested") and event.get("ticket", "") is None \
            and event.get("integration") is not True:
        problems.append('ticket can only be null with "integration": true')
    if kind in ("review_started", "verdict") and "provider" in event:
        problems.append("the policy chooses the provider, leave it out")
    if kind == "review_started" and "reader_provider" in event:
        problems.append("the policy chooses the readers' provider, leave it out")
    if kind == "readers_drawn" and "drawn" in event:
        problems.append("the script draws, leave drawn out")
    if kind == "review_started" and ("round" in event) != ("ticket" in event):
        problems.append("give the ticket and round together")
    if kind == "ticket_marked" and ("screen" in event) == ("xcode" in event):
        problems.append('give "screen", or "xcode" where the project facts ask for that mark, and not both')
    elif kind == "ticket_marked" and (mark_of(event) == "yes") != ("for" in event):
        problems.append('"yes" needs "for", what has to be seen or touched and on which screen, and "no" has none')
    if kind == "dropped" and event.get("stage") == "staging" and event.get("pr", "") is None:
        problems.append("pr must be the take-out's number at stage staging. Only the Release bot records that one")
    if kind == "tickets_created" and not problems and not set(event.get("setup", ())) <= set(event["tickets"]):
        problems.append("setup can only name keys that are in tickets")
    if kind == "tickets_created" and not problems and not set(event.get("levels", ())) <= set(event["tickets"]):
        problems.append("levels can only name keys that are in tickets")
    if kind == "tickets_created" and not problems and event["parent"] in event["tickets"]:
        problems.append("parent is the idea's main ticket, so it can't be in tickets too")
    if problems:
        raise LedgerError(f"Not recorded, {kind}: " + "; ".join(problems))
    for name in sorted(SINGLE & set(event) - {"design"} - set(FIELDS[kind]) - set(OPTIONAL.get(kind, {}))):
        if isinstance(event[name], (list, dict)):       # never worth losing the line for
            print(f"Left out {name}: it can't be a list, and {kind} doesn't need it", file=sys.stderr)
            del event[name]
    return event


# ---------------------------------------------------------------- what the lines mean for each ticket


def whole(value):
    return value if type(value) is int and value > 0 else None


class Board:
    """Where every ticket stands according to the ledger alone."""

    def __init__(self, events=()):
        self.tickets, self.owner = {}, {}       # owner: pull request -> ticket
        self.mains, self.listed = {}, set()     # main ticket -> its idea; every key ever created as a work ticket
        for event in events:
            self.apply(event)

    @staticmethod
    def new(design):
        """setup: the Release bot does it. quick_fix: it goes ahead of everything."""
        return {"design": design, "state": "ready", "pr": None, "setup": False, "quick_fix": False}

    def apply(self, event):
        """Take in one line. Returns the (ticket, step) pairs it settles, as the keys of [linear.states]."""
        kind, design, number = event["event"], event.get("design"), whole(event.get("pr"))
        if kind in ASIDE:
            return []
        design = design if isinstance(design, str) else None
        if kind == "tickets_created":       # creating a cancelled ticket again brings it back
            listed = event.get("tickets") if isinstance(event.get("tickets"), list) else []
            main = event.get("parent")
            if isinstance(main, str) and main.strip() and main not in self.listed and main not in listed:
                self.mains.setdefault(main, design)
                self.tickets.pop(main, None)        # it was cancelled before anyone could say what it was
            listed = [key for key in listed if not isinstance(key, str) or key not in self.mains]
            self.listed |= {key for key in listed if isinstance(key, str)}
            new = [key for key in dict.fromkeys(k for k in listed if isinstance(k, str))
                   if key not in self.tickets or self.tickets[key]["state"] == "cancelled"]
            for key in new:
                self.tickets[key] = self.new(design)
            for name in ("setup", "quick_fix"):
                marked = event.get(name) if isinstance(event.get(name), list) else listed * (event.get(name) is True)
                for key in {k for k in marked if isinstance(k, str)} & set(self.tickets):
                    self.tickets[key][name] = True
            return [(key, "ready") for key in new]
        if kind == "dropped":
            changed = [key for key, ticket in self.tickets.items()
                       if design and ticket["design"] == design and ticket["state"] not in CLOSED]
            for key in changed:
                self.tickets[key]["state"] = "cancelled"
            return [(key, "cancelled") for key in changed]
        key = event.get("ticket")
        if isinstance(key, str) and key in self.mains:      # never work of its own
            return []
        if isinstance(key, str) and key.strip():
            ticket = self.tickets.setdefault(key, self.new(design))
            ticket["design"] = ticket["design"] or design
            if number:
                ticket["pr"], self.owner[number] = number, key
        else:
            key = self.owner.get(number)
        if key is None or self.tickets[key]["state"] in CLOSED:
            return []
        ticket = self.tickets[key]
        state = {"review_requested": "review", "review_started": "review", "retested": "review",
                 "ticket_cancelled": "cancelled", "merged": "merged"}.get(kind)
        if kind == "ticket_started":
            ticket["setup"] = ticket["setup"] or event.get("kind") == "setup"
            state = "fixing" if event.get("kind") == "fix" or ticket["pr"] else "building"
        elif kind == "verdict":
            state = "review" if event.get("verdict") == "PASS" else "fixing"
        elif kind == "architect_call":
            state = {"drop": "cancelled", "accept_with_followup": "review"}.get(str(event.get("call")), "fixing")
        elif kind == "ticket_done" and ticket["setup"]:
            state = "merged"
        if state is None:
            return []
        ticket["state"] = state
        return [(key, state)]


def mark_of(event):
    """The mark in a `ticket_marked` line. It was called xcode first (D-082), and is screen for any kind of app."""
    return event.get("screen", event.get("xcode"))


def set_up_only(events):
    """Idea -> (how it stands, was it live before?), for each idea whose work is over and was nothing but set-up tickets
    since it was last live. Nothing of it can go to staging, because no pull request is recorded for it. How it stands:
    "done"; "no_tickets", when a newer plan is approved and has none; or "cancelled", when a ticket that would have built
    something was cancelled, no ticket is named that replaces it, and no plan was approved without it."""
    board, settled, reasons, followups, last, shown, undone = Board(), {}, {}, {}, {}, [], -1
    for line, event in enumerate(events):
        kind, number, several = event["event"], whole(event.get("pr")), event.get("designs")
        if kind in ASIDE:
            continue
        settled |= {key: line for key, _ in board.apply(event)}
        undone = line if kind == "rolled_back" and event.get("env") == "production" else undone
        if kind == "ticket_cancelled" and isinstance(event.get("ticket"), str):
            reasons[event["ticket"]] = str(event.get("reason"))
        elif kind == "architect_call" and isinstance(event.get("ticket"), str) and isinstance(event.get("followup"), str):
            followups[event["ticket"]] = event["followup"]
        for slug in kind == "released" and isinstance(several, list) and several or [event.get("design")]:
            if not isinstance(slug, str) or kind == "tickets_created" and event.get("quick_fix") is True:
                continue
            last[kind, slug] = line
            if kind != "released" and (number or kind in ("staged", "hotfix_released")):
                shown.append((slug, line, kind, board.owner.get(number)))
    return {slug: (how, ("released", slug) in last) for slug in {t["design"] for t in board.tickets.values()} if slug
            and (how := _set_up_state(slug, board, settled, reasons, followups, last, shown, undone))}


def _set_up_state(slug, board, settled, reasons, followups, last, shown, undone):
    """See set_up_only. None when the idea is judged like any other."""
    def at(kind):
        return last.get((kind, slug), -1)
    live, tickets = at("released"), board.tickets
    mine = {key: t for key, t in tickets.items() if t["design"] == slug and (t["state"] not in CLOSED or settled[key] > live)}
    done = [t for t in mine.values() if t["state"] != "cancelled"]
    if undone > live >= 0 or not done or not all(t["setup"] and t["state"] == "merged" and not t["pr"] for t in done):
        return None
    for name, line, kind, owner in shown:       # also what was merged too late for the version that went live
        if name == slug and (line > live or kind == "merged" and owner and line > at("staged")) \
                and (kind == "merged" or tickets.get(owner, {}).get("state") != "cancelled"):
            return None
    created, approved = at("tickets_created"), at("g2_approved")
    if approved > max(created, at("ticket_done")) or approved > at("next_milestone") > created:
        return "no_tickets"

    def replaced(key):
        """By a ticket that its cancellation or the Architect's call names, or by a plan approved without it."""
        return approved > settled[key] or any(
            other != key and t["design"] == slug and t["state"] != "cancelled" and (
                other == followups.get(key) or re.search(rf"(?<![\w-]){re.escape(other)}(?!\w)", reasons.get(key, "")))
            for other, t in tickets.items())
    return "done" if all(replaced(key) for key, t in mine.items() if t["state"] == "cancelled" and not t["setup"]) else "cancelled"


def coding_history(events):
    """Ticket -> providers in dispatch order. A legacy entry has no proven provider."""
    history = {}
    for event in events:
        if event["event"] == "ticket_started" and event.get("kind") != "setup" and isinstance(event.get("ticket"), str):
            agent = event.get("provider")
            history.setdefault(event["ticket"], []).append(agent if agent in cc.AGENTS else None)
    return history


def codex_writers(events, key):
    """The Codex models that wrote a ticket. Empty when that isn't certain, or somebody else wrote some of it (D-102).
    A level raised during review isn't the level the coder used."""
    writers = set()
    for e in events:
        if e["event"] != "ticket_started" or e.get("ticket") != key:
            continue
        if (e.get("provider") != "codex" or e.get("codex_without_xcode") is not True
                or e.get("level") not in cc.LEVELS or e.get("kind") == "setup"):
            return set()
        writers.add(cc.CODEX_WORKERS[e["level"]].split()[1])
    return writers


def codex_checker(events, key):
    """D-102. Exclude every writer."""
    writers = codex_writers(events, key)
    return next((model for model in cc.CODEX_CHECKERS if model not in writers), None) if writers else None


def round_provider(events, number, head, round_no=None):
    """A retry keeps its first provider, even for a new head in the same round.
    Before D-102 the first start of a D-101 review always meant Claude."""
    by_round, by_head, requested, legacy = {}, {}, {}, set()
    for e in events:
        if e.get("pr") != number or not isinstance(e.get("head"), str):
            continue
        sha = e["head"]
        if e["event"] == "review_requested":
            requested[sha] = e.get("round")
        elif e["event"] == "review_started":
            # Old starts and full-check reminders lack a round. Don't let a reminder
            # overwrite an explicit choice, including after an Architect's call.
            if "round" not in e and sha in by_head:
                continue
            turn = e.get("round", requested.get(sha))
            if type(turn) is int:
                by_head[sha] = by_round.setdefault(turn, e.get("provider", "claude"))
            else:
                legacy.add(sha)
                by_head[sha] = "claude"
    if round_no is None:
        return by_head.get(head)
    return by_round.get(round_no, "claude" if head in legacy else None)


def reader_provider(events, number, head):
    """"codex" when the readers of this head run there while Claude judges (D-115). For a head that nobody recorded yet,
    "codex" when the round it came in began that way and goes on, so that its start is asked for."""
    starts = [e for e in events if e["event"] == "review_started" and e.get("pr") == number and "round" in e]
    start = next((e for e in reversed(starts) if e.get("head") == head), None)
    if start is None and starts and round_provider(events, number, head) is None:
        start = starts[-1]
        if any(e["event"] == "verdict" and e.get("pr") == number and e.get("round") == start["round"]
               and e.get("head") == start.get("head") and e.get("check_failed") is not True for e in events):
            return None         # that round is over
    return "codex" if start and start.get("reader_provider") == "codex" else None


def bind_review(event, events, args):
    """Choose under the ledger lock, using the same policy as every reader and judge."""
    key, number, head, turn = (event[k] for k in ("ticket", "pr", "head", "round"))
    pinned = round_provider(events, number, head, turn)
    previous = next((e for e in reversed(events) if e["event"] == "review_started"
                     and e.get("pr") == number and "round" in e), None)
    if event["event"] == "verdict":
        if previous:
            if any(event[k] != previous.get(k) for k in ("ticket", "head", "round")):
                raise LedgerError("The verdict must match the ticket, head and round that started")
            event["provider"] = pinned
        return
    if previous and previous["round"] != turn:
        if turn < previous["round"] or not any(e["event"] == "verdict" and e.get("pr") == number
                and e.get("head") == previous["head"] and e.get("round") == previous["round"] for e in events):
            raise LedgerError("Finish the current review round before starting another")
    if not args.profile:
        raise LedgerError("A ticket review needs --profile")
    profile = cc.load_profile(args.profile)
    checker, needs = codex_checker(events, key), seat_needs(events).get(key)
    # D-115. Only a new round chooses. One that began keeps its readers, also after switching on or off. Only a new head
    # that isn't Codex's alone any more, or may need Xcode, goes to Claude, and the rest of the round with it.
    codex_only = checker is not None and needs is False
    reads_own = profile.codex_readers_for_codex and pinned is None and codex_only
    if previous and previous["round"] == turn and previous.get("reader_provider") == "codex" \
            and (codex_only or previous["head"] == head):
        event["reader_provider"] = "codex"
    if not profile.codex_review_at_cap and pinned != "codex" and not reads_own:
        event["provider"] = "claude"
        return
    status = cc.load_snapshot(args.ledger.with_name("snapshot.json"))
    pr, ticket = status.prs.get(number), status.tickets.get(key)
    if (not ticket or not pr or pr.ticket != key or pr.head_sha != head or ticket.design != event["design"]
            or sum(p.ticket == key for p in status.prs.values()) != 1):
        raise LedgerError("Take a fresh snapshot for the exact ticket and pull request head")
    ticket = replace(ticket, review_provider=pinned, codex_checker=checker, needs_xcode=needs)
    status = replace(status, tickets={key: ticket})
    now = datetime.now(timezone.utc)
    decision = cc.evaluate(profile, status, cc.StartRequest("review", cc.JUDGE, key, opening_review=True), now)
    if not decision.eligible:
        raise LedgerError("Review refused. " + ". ".join(decision.reasons))
    event["provider"] = decision.details["model"].split()[0]
    if reads_own and event["provider"] == "claude":
        unknown = cc._plan_reasons(profile, status, "codex", now, enforce_cap=False)
        if unknown:
            raise LedgerError("Review refused. " + ". ".join(unknown))
        if not cc._plan_reasons(profile, status, "codex", now):     # at its limit, Claude reads this round as before
            event["reader_provider"] = "codex"


def by_codex(events, profile):
    """The tickets with code from Codex. A start that doesn't say counts too, where Codex can code or has done so before."""
    may, found = "codex" in profile.builders(), set()
    for e in events:
        if e["event"] != "ticket_started" or not isinstance(e.get("ticket"), str):
            continue
        said = e.get("provider") == "codex" or e.get("codex_without_xcode") is True
        may = may or said
        if said or may and e.get("provider") not in cc.AGENTS and e.get("kind") != "setup":
            found.add(e["ticket"])
    return found


def draws(events, number):
    """The usable draws of a pull request's readers, oldest first (D-108)."""
    return [e for e in events if e["event"] == "readers_drawn" and e.get("pr") == number and type(e.get("round")) is int
            and all(isinstance(e.get(name), list) and all(isinstance(one, str) and one in cc.SUBJECTS for one in e[name])
                    for name in ("readers", "drawn"))]


def drawn_for(events, number, head):
    """The latest draw for this version, or nothing. A new version needs a line of its own, also within a round."""
    return next((e for e in reversed(draws(events, number)) if e.get("head") == head), {})


def bind_draw(event, events, args):
    """Draw once a round, under the ledger lock. A restart, or a new version in the round, keeps what was drawn."""
    if not args.profile:
        raise LedgerError("A draw needs --profile")
    profile = cc.load_profile(args.profile)
    if not profile.random_codex_readers:
        raise LedgerError("This app draws no readers: its profile has no random_codex_readers")
    key, turn, last = event["ticket"], event["round"], next(reversed(draws(events, event["pr"])), None)
    if last and last["round"] != turn:      # or another number would be a second try
        since = events[next(i for i, e in enumerate(events) if e is last) + 1:]
        # Any verdict will do: the last draw may have had a wrong number.
        if not any(e["event"] == "verdict" and e.get("pr") == event["pr"]
                   or key and e["event"] == "architect_call" and e.get("ticket") == key for e in since):
            raise LedgerError(f"Not drawn: the last draw of this pull request was for round {last['round']}, and there's no "
                              f"verdict since. Record it with \"round\": {last['round']}")
    mine = {key} if key else {k for k, t in Board(events).tickets.items() if t["design"] == event["design"]}
    if mine & by_codex(events, profile):
        event["drawn"] = []                 # Codex never reads what it wrote because of a draw
    elif last and last["round"] == turn:
        event["drawn"] = last["drawn"]
    else:
        event["drawn"] = sorted(random.sample(event["readers"], min(profile.random_codex_readers, len(event["readers"]))))


def seat_needs(events):
    """Only an explicit, current Architect mark can send work to Codex (D-101)."""
    needs, designs = {}, {}
    for event in events:
        kind, key = event["event"], event.get("ticket")
        if kind == "tickets_created" and isinstance(event.get("tickets"), list):
            for ticket in event["tickets"]:
                if isinstance(ticket, str):
                    designs[ticket] = event.get("design")
                    needs.pop(ticket, None)
        elif kind == "ticket_marked" and isinstance(key, str):
            needs.pop(key, None)
            if (event.get("by") == "architect" and designs.get(key) and event.get("design") == designs[key]
                    and ("screen" in event) != ("xcode" in event) and mark_of(event) in ("yes", "no")
                    and (mark_of(event) == "yes") == ("for" in event)):
                needs[key] = mark_of(event) == "yes"
    return needs


def marks(events):
    """Ticket -> "yes" or "no": whether it needs a screen. The Architect's latest word counts."""
    return {e["ticket"]: mark_of(e) for e in events if e["event"] == "ticket_marked" and isinstance(e.get("ticket"), str)}


def check_main(event, events):
    """Refuse a line that takes a main ticket for a work ticket, or the reverse. Lines that aren't
    about a ticket always pass: an undo must be recorded whatever else it says."""
    if event["event"] != "tickets_created" and "ticket" not in FIELDS[event["event"]] | OPTIONAL.get(event["event"], {}):
        return
    board, design, main = Board(events), event.get("design"), event.get("parent")
    for key in [event.get("ticket"), *(event["tickets"] if event["event"] == "tickets_created" else ())]:
        if key in board.mains:
            raise LedgerError(f"Not recorded, {event['event']}: {key} is the main ticket of {board.mains[key]}. It only "
                              "groups the others, and is updated and closed by itself")
    if event["event"] != "tickets_created" or main is None:
        return
    if board.mains.get(main, design) != design:
        raise LedgerError(f"Not recorded, tickets_created: {main} is the main ticket of {board.mains[main]}")
    known = next((key for key, idea in board.mains.items() if idea == design), main)
    if known != main:
        raise LedgerError(f"Not recorded, tickets_created: the main ticket of {design} is {known}, not {main}")
    if main in board.listed or board.tickets.get(main, {}).get("state", "cancelled") != "cancelled":
        raise LedgerError(f"Not recorded, tickets_created: {main} is a work ticket, so it can't be the main one")


def main_states(profile, events):
    """Each idea's main ticket and its step, as a key of [linear.states]. It follows the idea, not one ticket."""
    board, begun = Board(), set()
    for event in events:
        begun |= {board.tickets[key]["design"] for key, state in board.apply(event)
                  if state in ("building", "fixing", "review", "merged") and not board.tickets[key]["quick_fix"]}
    if not board.mains:
        return {}
    import roll_call        # here, because it's built on this file
    ideas, found = roll_call.replay(events, profile.branches.production)[0], {}
    for key, design in board.mains.items():
        phase = ideas[design].phase_for(profile) if design in ideas else None
        left = any(t["design"] == design and t["state"] not in CLOSED and not t["quick_fix"]
                   for t in board.tickets.values())
        found[key] = "cancelled" if phase == "dropped" else "merged" if phase in ("live", "finished") and not left \
            else "building" if design in begun else "ready"
    return found


def review_history(events, ticket):
    """(the versions of a ticket's code that failed review, was the latest FIX no failed review?)
    One version is one round. A version that had passed and fails in a retest isn't a failed review:
    other work broke it. Nor is one that only failed the full check: its failed result on the pull
    request counts as a check attempt, which has a limit of its own."""
    failed, passed, other = set(), set(), False
    for event in events:
        if event["event"] != "verdict" or event.get("ticket") != ticket:
            continue
        version, ok = (whole(event.get("pr")), event.get("head")), event.get("verdict") == "PASS"
        other = not ok and (version in passed or event.get("check_failed") is True and event.get("verdict") == "FIX")
        if ok:
            passed.add(version)
        elif not other:
            failed.add(version)
    return failed, other


def failed_versions(events, ticket):
    return review_history(events, ticket)[0]


def out_of_rounds(events, ticket, limit):
    """Does its latest verdict need the Architect, or the owner after the Architect's call? A fix found
    in a retest or by the full check goes back to the same worker, within the limits the policy has."""
    failed, other = review_history(events, ticket)
    called = any(e["event"] == "architect_call" and e.get("ticket") == ticket for e in events)
    return len(failed) >= limit + (other and called)


def rounds_used(events, ticket, profile):
    """The review rounds behind a ticket: its next verdict is for the round after these. That's its failed versions.
    With step_up (D-105) the Architect's call moves it on to the first round after their look, however early the call
    came, and a version that fails again after a call is another round."""
    if not profile.step_up:
        return len(failed_versions(events, ticket))
    used, since = 0, []         # since: its lines after the last call
    for event in events:
        if event["event"] == "architect_call" and event.get("ticket") == ticket:
            used = max(used + len(failed_versions(since, ticket)), profile.max_review_rounds)
            since = [e for e in since if e.get("verdict") == "PASS"]     # what passed can still be broken by other work
        else:
            since.append(event)
    return used + len(failed_versions(since, ticket))


def unanswered_block(events, ticket):
    """Is its last verdict a BLOCK, with no Architect's call since?"""
    last = next((e for e in reversed(events) if e["event"] in ("verdict", "architect_call") and e.get("ticket") == ticket), {})
    return last.get("verdict") == "BLOCK"


def next_after(verdict, events, ticket, profile):
    """Who has the ticket after this verdict, its latest and not a PASS: "maker", "architect" or "owner"."""
    called = any(e["event"] == "architect_call" and e.get("ticket") == ticket for e in events)
    blocked = verdict.get("verdict") != "FIX"
    if not profile.step_up:
        stuck = blocked or out_of_rounds(events, ticket, profile.max_review_rounds)
        return "maker" if not stuck else "owner" if called else "architect"
    used = rounds_used(events, ticket, profile)
    if called and used >= profile.rounds:
        return "owner"
    return "architect" if blocked or not called and used >= profile.max_review_rounds else "maker"


def comment(event, ticket, events, profile, number=None, setup=False):
    """The save point in plain words for Linear, or None. events includes this one."""
    kind, pr = event["event"], f"pull request #{number}" if number else "the pull request"
    maker, fresh = ("the Release bot", f"makes the {'next' if profile.step_up else 'extra'} round") if setup else \
        ("the Builder", "starts a fresh worker")
    if kind == "tickets_created":
        said = "the Architect wrote this ticket. Next: the Project Manager starts it when its turn comes"
    elif kind == "ticket_started":
        said = {"fix": f"{maker} is fixing what the review of {pr} found. "
                       "Next: the Reviewer, once the fix is in",
                "retry": f"{maker} started a fresh worker on this. Next: the Reviewer, once the work is in",
                }.get(event.get("kind"), f"{maker} started this. Next: the Reviewer, once there's a pull request")
    elif kind == "review_requested":
        said = f"{pr} has to be tested again with the latest work. Next: the Reviewer" if event.get("retest") else \
            f"the review of {pr} was asked for, round {event.get('round')}. Next: the Reviewer"
    elif kind == "verdict":
        turn = next_after(event, events, ticket, profile)
        said = f"the Reviewer passed {pr}. Next: the Project Manager merges it" if event.get("verdict") == "PASS" \
            else f"{pr} didn't pass its last round either. Next: the owner decides" if turn == "owner" and profile.step_up \
            else f"the Reviewer found a problem in {pr} that needs a decision. Next: the Architect" if turn != "maker" \
            else f"the Reviewer asked for a fix in {pr}. Next: {maker}"
    elif kind == "retested":
        said = f"the Reviewer tested {pr} again with the latest work. Next: the Project Manager merges it"
    elif kind == "architect_call":
        said = {"drop": "the Architect dropped this ticket. Nobody is next",
                "split": f"the Architect is splitting this ticket. Next: {maker}",
                "accept_with_followup": "the Architect accepts this, with the rest in another ticket. "
                                        "Next: the Reviewer checks it against that",
                }.get(event.get("call"), f"the Architect chose another approach. Next: {maker} {fresh}")
        said += f". The other ticket is {event['followup']}" if event.get("followup") else ""
    elif kind == "merged":
        said = f"{pr} is merged into {event.get('into')}, so this ticket is done. " \
               "Next: the Project Manager carries on with the rest of the idea"
    elif kind == "ticket_done":
        said = f"the Release bot finished this without a pull request ({event.get('note')}). " \
               "Next: the Project Manager carries on with the rest of the idea"
    elif kind == "ticket_cancelled":
        said = f"this ticket was cancelled ({event.get('reason')}). Nothing is deleted. Nobody is next"
    elif kind == "dropped":
        said = "the idea was cancelled, and this ticket with it. Nothing is deleted. Nobody is next"
    else:
        return None
    return f"Save point: {said}."


# ---------------------------------------------------------------- Linear


class LinearError(Exception):
    """reachable is False when trying the next command is pointless."""

    def __init__(self, message, reachable=True):
        super().__init__(message)
        self.reachable = reachable


def linear(settings, *command, body=None):
    where = ("--workspace", settings.workspace) if settings.workspace else ()
    try:
        done = subprocess.run(["orca", "linear", *command, *where, "--json"], input=body, capture_output=True, text=True,
                              timeout=LINEAR_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise LinearError(f"Linear didn't answer within {LINEAR_TIMEOUT} seconds", reachable=False) from None
    except OSError as error:
        raise LinearError(f"Orca couldn't be run ({error.strerror or error})", reachable=False) from None
    try:
        answer = json.loads(done.stdout)
    except ValueError:
        answer = None
    if not isinstance(answer, dict) or done.returncode or answer.get("ok") is not True:
        error = answer.get("error") if isinstance(answer, dict) else None
        detail = error.get("message") if isinstance(error, dict) else None
        detail = detail or " ".join((done.stderr or done.stdout or "").split())[:200]
        code = error.get("code") if isinstance(error, dict) else None
        raise LinearError(f"Linear refused ({detail or 'no details'})", reachable=code not in HOPELESS)
    return answer.get("result")


def mirror(profile, before, event):
    """Show one new line in Linear. Returns warnings."""
    if profile.linear is None:
        return []
    board, warnings, events = Board(before), [], [*before, event]
    changes = [(key, state, comment(event, key, events, profile, board.tickets[key]["pr"], board.tickets[key]["setup"]))
               for key, state in board.apply(event)]
    earlier = main_states(profile, before)
    changes += [(key, state, None) for key, state in main_states(profile, events).items() if earlier.get(key) != state]
    for key, state, text in changes:
        commands = [(("status", "set", key, "--to", profile.linear.states[state]), None)]
        if text:
            commands.append((("comment", "add", key, "--body-file", "-"), text))
        for command, body in commands:
            try:
                linear(profile.linear, *command, body=body)
            except LinearError as error:
                warnings.append(f"{key} isn't fully updated in Linear: {error}")
                if not error.reachable:
                    return warnings
    return warnings


def sync(profile, read):
    """Correct the tickets that are behind in Linear. Returns what to say, and whether it all worked.
    read gives the ledger's events. Bots go on recording meanwhile, so it's read again before each change."""
    def states():
        events = read()
        return {key: ticket["state"] for key, ticket in Board(events).tickets.items()} | main_states(profile, events)

    settings = profile.linear
    if settings is None:
        return ["This project's tickets aren't in Linear. Nothing to do"], True
    tickets, mains = states(), Board(read()).mains
    if not tickets:
        return ["The ledger has no tickets yet. Nothing to do"], True
    try:
        result = linear(settings, "list-issues", "--team", settings.team)
    except LinearError as error:
        return [f"{error}. Nothing was changed"], False
    issues = result.get("issues") if isinstance(result, dict) else None
    if not isinstance(issues, list):
        return ["Linear's answer couldn't be understood. Nothing was changed"], False
    meta = result.get("meta") if isinstance(result.get("meta"), dict) else {}
    if result.get("truncated") or meta.get("partial") or meta.get("hasMore") or meta.get("workspaceErrors"):
        return ["Linear returned only part of the team's tickets. Nothing was changed"], False
    now = {}
    for issue in issues:
        state = issue.get("state") if isinstance(issue, dict) else None
        if isinstance(state, dict) and isinstance(state.get("name"), str):
            now[issue.get("identifier")] = state
    if not now.keys() & tickets.keys():     # a wrong team gives an empty list, not an error
        where = f"team {settings.team} of workspace {settings.workspace}" if settings.workspace else \
            f"team {settings.team} of the workspace Orca has selected"
        return [f"Linear has none of the ledger's {len(tickets)} tickets in {where}. Check team and workspace under "
                "[linear] in the profile against `orca linear team list --workspace all --json`. Nothing was changed"], False
    names = {step: name.casefold() for step, name in settings.states.items()}
    said, fine = [], True
    for key, state in tickets.items():
        wanted = settings.states[state]
        if key not in now:
            if state not in CLOSED:
                said.append(f"{key} isn't in that Linear team")
                fine = False
            continue
        name = now[key]["name"]
        current = name.casefold()
        if current == wanted.casefold():
            continue
        # Closed in Linear, or started there: the ledger may have missed something. Never move it back.
        # A main ticket is the exception: only the ledger says where that one is.
        closed = current in (names["merged"], names["cancelled"]) \
            or now[key].get("type") in ("completed", "canceled", "cancelled", "duplicate")
        ahead = state == "ready" and current in (names["building"], names["fixing"], names["review"])
        if (closed or ahead) and key not in mains:
            said.append(f"{key} is {name} in Linear but {state} in the ledger. Left alone")
            continue
        if states().get(key) != state:
            said.append(f"{key} moved on in the meantime. Left alone")
            continue
        try:
            linear(settings, "status", "set", key, "--to", wanted)
            said.append(f"{key}: {name} → {wanted}")
        except LinearError as error:
            said.append(f"{key} isn't updated in Linear: {error}")
            fine = False
            if not error.reachable:
                break
    return said or ["Linear matches the ledger"], fine


# ---------------------------------------------------------------- commands


def add(args):
    event, before = checked(args.line), []

    def build(events):
        if event["event"] in ("review_started", "verdict") and event.get("ticket"):
            bind_review(event, events, args)
        elif event["event"] == "readers_drawn":
            bind_draw(event, events, args)
        if event["event"] == "ticket_done" and not Board(events).tickets.get(event["ticket"], {}).get("setup"):
            raise LedgerError(f"Not recorded, ticket_done: {event['ticket']} isn't a set-up ticket. "
                              "Any other ticket is finished by merging its pull request")
        if event["event"] in ("ticket_marked", "ticket_raised") and Board(events).tickets.get(event["ticket"], {}).get("design") != event["design"]:
            raise LedgerError(f"Not recorded, {event['event']}: {event['design']} has no ticket {event['ticket']}. "
                              "Record `tickets_created` first")
        check_main(event, events)
        before.extend(events)
        return event

    event = append(args.ledger, build)
    if event["event"] == "review_started" and event.get("provider"):
        print("Review provider for this round is " + cc.PROVIDER_NAMES[event["provider"]]
              + (". Its readers run on Codex" if event.get("reader_provider") else ""))
    if event["event"] == "readers_drawn":
        if not event["drawn"] and reader_provider(before, event["pr"], event["head"]):
            print("Nobody is drawn: Codex wrote this code, and all its readers run on Codex this round")     # D-115
        else:
            print("On Codex this round: " + (", ".join(event["drawn"]) or "no reader, because Codex wrote some of this code"))
    print(f"Recorded {event['event']}", flush=True)     # Linear can take a while, and the line is safe already
    if args.profile:
        try:
            warnings = mirror(cc.load_profile(args.profile), before, event)
        except Exception as error:      # noqa: BLE001  the line is recorded; its copy must never undo that
            warnings = [f"Linear isn't updated ({error})"]
        for warning in warnings:
            print(f"Warning: {warning}. The line is recorded, so carry on", file=sys.stderr)
    return 0


def mend(args):
    lines = repair(args.ledger)
    if not lines:
        print("Nothing to repair")
        return 0
    print(f"Moved {len(lines)} unreadable line{'s' * (len(lines) > 1)} to ledger.damaged.jsonl. "
          "Check what each one was, and record it again if it happened:")
    for line in lines:
        print(f"  {line}")
    return 0


def match(args):
    profile = cc.load_profile(args.profile)
    text = args.ledger.read_bytes().decode("utf-8", "replace")
    if any(line.strip() and parse_line(line) is None for line in text.split("\n")):
        raise LedgerError("A line in the ledger can't be read. Run `ledger.py repair` first")
    said, fine = sync(profile, lambda: load(args.ledger))
    print("\n".join(said))
    return 0 if fine else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("add", help="record one save point")
    command.add_argument("ledger", type=Path)
    command.add_argument("line", help="the JSON, without ts")
    command.add_argument("--profile", help="also update the ticket in Linear")
    command.set_defaults(run=add)
    command = commands.add_parser("repair", help="move unreadable lines out")
    command.add_argument("ledger", type=Path)
    command.set_defaults(run=mend)
    command = commands.add_parser("sync", help="correct tickets that are behind in Linear")
    command.add_argument("profile")
    command.add_argument("ledger", type=Path)
    command.set_defaults(run=match)
    args = parser.parse_args(argv)
    try:
        return args.run(args)
    except (LedgerError, cc.PolicyError, OSError) as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
