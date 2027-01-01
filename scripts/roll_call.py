#!/usr/bin/env python3
"""Every unfinished idea and ticket: its last save point, who has it, and what gets it moving. Uses no AI.

    python3 scripts/roll_call.py <profile> <ledger.jsonl> [--for ProductOwner|ProjectManager] [--json]
    python3 scripts/roll_call.py <profile> <ledger.jsonl> --for <bot> --stalled

Reads the project's ledger, GitHub and Orca, and changes nothing. The word in
square brackets is the step to use in a `nudged` line. Exits 0, 1 when GitHub or
Orca couldn't be read, 2 when the ledger or the profile couldn't.

`--stalled` is the check before a roll-call automation: it exits 0 to wake that
bot and 1 when there's nothing to do. Orca continues interrupted chats itself
after a restart, so only what was already stuck at the same save point at least
5 minutes ago counts, and it starts again when the checks were interrupted, the
crew's state changed or the worker's did. For the same save point it wakes again
after 20, 40 and then every 80 minutes. A ticket that could start now, with a
place free for it, is stuck once it was seen like that for stall_minutes. Work on hold (hold.py) isn't stuck; a hold that
is past its time wakes whoever set it. It remembers what it saw in
roll-call-<bot>.json next to the ledger. A mistake in the profile wakes the
Project Manager, unless the crew is stopped or the project paused.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import card  # noqa: E402
import crewcontrol as cc  # noqa: E402
import heavy_run  # noqa: E402
import hold  # noqa: E402
import ledger  # noqa: E402
import projects  # noqa: E402
import snapshot as reader  # noqa: E402

PO, PM = "ProductOwner", "ProjectManager"
OWNER = "the owner"
LIVE_FOR = timedelta(hours=2)           # how long a running worker is left alone
REVIEW_FOR = timedelta(minutes=60)      # same as ABANDONED in review_waiting.py
LOOK_AGAIN = timedelta(minutes=5)
LOOK_WITHIN = timedelta(minutes=15)     # a longer gap: the computer may have been off
THINK_FOR = timedelta(minutes=45)       # designing, planning and set-up work show no worker
OWNER_FOR = timedelta(hours=24)         # how long something stuck stays quiet once the owner was asked
ASK_AGAIN = timedelta(hours=2)          # after "Wait" on a quick fix
WAKE_GAPS = [timedelta(minutes=m) for m in (20, 40, 80)]        # between wakes for one save point
EARLY = timedelta(minutes=1)            # a 10-minute check that comes a little early still counts
WRAP_UP_FOR = timedelta(minutes=30)     # then whatever is left is parked
WAKE_AGAIN = timedelta(minutes=9)       # a 10-minute check that comes a little early still counts
MAX_NUDGES = 2
MERGED_LIMIT = 100

NOISE = ("nudged", "policy_refused")                            # not progress
NOT_AN_ACTION = (*NOISE, "idea_started", "card_closed")         # doesn't show an answer was acted on
PROGRESS = ("g1_approved", "g2_approved", "g3_approved", "bug_accepted", "tickets_created", "architect_call", "verdict",
            "retested", "merged", "staged", "released", "rolled_back", "hotfix_approved", "hotfix_released",
            "all_clear", "live_announced", "cancel_requested", "dropped", "card_answered", "ticket_done",
            "design_reopened", "next_milestone", "incident_opened")
TICKET_WORK = ("ticket_started", "review_requested", "review_started", "verdict", "retested", "architect_call",
               "merged", "ticket_done", "ticket_cancelled")
MAKES_AN_IDEA = (*TICKET_WORK, "idea_started", "g1_approved", "g2_approved", "g3_approved", "bug_accepted",
                 "tickets_created", "staged", "hotfix_approved", "hotfix_released", "cancel_requested", "settled",
                 "card_sent", "design_reopened", "next_milestone")
CLOSED_IDEA = ("live", "finished", "dropped")
OWNERS_CARDS = ("design", "question", "plan")       # the Product Owner acts on these answers itself
NEWS_CARDS = ("incident", "security")               # an open one doesn't hold up the idea

WORDS = {
    "not_started": "not started yet", "building": "being built", "waiting_review": "waiting for review",
    "in_review": "being reviewed", "fixing": "needs a fix after review",
    "with_architect": "needs a decision from the Architect", "rebuilding": "being redone after the Architect's call",
    "passed": "passed review, not merged yet", "merged_not_recorded": "merged, not recorded",
    "designing": "being designed", "planning": "being planned", "plan_waiting": "plan waiting for approval",
    "ready_for_staging": "every ticket is finished, not on staging yet", "on_staging": "on staging, to be tried",
    "approved": "approved, not live yet", "released": "live, being watched", "announcing": "tell the owner it's live",
    "undone": "undone, needs a fix", "merge_back": "live, but the quick fix isn't in the next version yet",
    "next_milestone": "live, the next milestone isn't begun", "incident": "still open", "hold": "on hold for longer than planned",
    "check_github": "nobody knows what became of its pull request",
    "cancelling": "being cancelled", "answered": "the owner answered, nothing followed",
}


# ---------------------------------------------------------------- reading


def workers_here(workers, workspaces, project):
    """This project's workers, in the few words the roll call needs."""
    repo = next((w.get("repoId") for w in workspaces if w.get("isMainWorktree") and w.get("path")
                 and Path(w["path"]).resolve() == project), None)
    by_id, found = {w.get("worktreeId"): w for w in workspaces}, []
    for worker in workers:
        shown = worker.get("projection") or {}
        place = (shown.get("workspace") or {}).get("id") or (worker.get("resource") or {}).get("worktreeId")
        owner, _, path = str(place or "").partition("::")
        workspace = by_id.get(place) or {}
        elsewhere = repo and owner != repo
        verdict = (shown.get("liveness") or {}).get("verdict")
        found.append({
            "dispatch": worker.get("dispatchId"),
            "liveness": verdict if verdict in ("live", "exited") else "unverifiable",
            "working": (shown.get("stage") or {}).get("activity") == "working",
            # Without a name it can still be found by its dispatch.
            "names": [] if elsewhere or workspace.get("isMainWorktree") else
                     [str(name) for name in (Path(path).name, workspace.get("branch"), workspace.get("displayName"),
                                             workspace.get("linkedLinearIssue")) if name],
            "bot": workspace.get("bot"),
        })
    return found


def read_merged(repository):
    """The newest merged pull requests. A merge can be on GitHub and not in the ledger."""
    rows = reader.run_json(["gh", "pr", "list", "--repo", repository, "--state", "merged", "--limit",
                            str(MERGED_LIMIT), "--json", "number,title,body,headRefName,headRefOid,baseRefName,"
                            "mergedAt,isCrossRepository"], "GitHub")
    return [{"number": row["number"], "title": row["title"], "body": row["body"], "base": row["baseRefName"],
             "head_branch": row["headRefName"], "head_sha": row["headRefOid"], "merged_at": row["mergedAt"]}
            for row in rows if not row["isCrossRepository"]]


def read_all(profile, project):
    """GitHub and Orca, read at once. Returns (github, workers, problems)."""
    jobs = {"workers": reader.running_workers, "workspaces": reader.read_workspaces}
    if profile.repository:      # a new project may not have one yet
        jobs["github"] = lambda: reader.read_github(profile.repository, profile.branches.staging)
        jobs["merged"] = lambda: read_merged(profile.repository)
    found, problems = {}, []
    with ThreadPoolExecutor(len(jobs)) as pool:
        waiting = {name: pool.submit(job) for name, job in jobs.items()}
        for name, job in waiting.items():
            try:
                found[name] = job.result()
            except reader.SourceError as error:
                problems.append(str(error))
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
                problems.append(f"The {name} reading couldn't be understood ({type(error).__name__})")
    github = found["github"] | {"merged": found["merged"]} if "github" in found and "merged" in found else None
    workers = None
    if "workers" in found and "workspaces" in found:
        workers = workers_here(found["workers"], found["workspaces"], project)
    return github, workers, list(dict.fromkeys(problems))


# ---------------------------------------------------------------- the ideas


class Idea:
    def __init__(self, slug):
        self.slug = self.title = slug
        self.phase, self.entered = None, 0      # entered: the line that began this phase
        self.designed = False                   # its next tickets wait for g2_approved
        self.may_build = False
        self.reopened = False                   # its course is changing: it's left alone until a new g2_approved
        self.resumed = -1                       # that g2_approved
        self.unapproved = set()                 # tickets of a plan that isn't approved yet
        self.more = False                       # another milestone comes after this one
        self.cancel = None                      # the line that asked to cancel it
        self.dropped = False
        self.release = self.sha = None          # the line that put it live, and the version
        self.announced = False
        self.approved = self.planned = -1       # the last g3_approved, and the last tickets that were no quick fix
        # A quick fix runs beside the phase, and never changes it.
        self.fix = None                         # building, released or undone, and the line that began it
        self.fix_tickets, self.fix_incidents = set(), set()
        self.fix_release, self.fix_sha = -1, None
        self.clear = self.merged_back = False   # after its release: the watch is over, and it's in staging too

    def go(self, phase, line):
        self.phase, self.entered = phase, line

    def phase_for(self, profile):
        """Without a production copy, the owner's final OK is the end of it."""
        if self.phase == "approved" and "production" not in profile.environments and self.cancel is None:
            return "next_milestone" if self.more else "finished"
        return self.phase

    def fix_over(self, line):
        if self.fix and self.fix[0] == "released" and self.clear and self.merged_back:
            self.fix = None
            if self.phase is None:
                self.go("live", line)


def replay(events, production):
    """Every idea and ticket from the ledger alone, in the order they began."""
    ideas, board, releases, incidents, shipped = {}, ledger.Board(), {}, {}, -1
    for line, event in enumerate(events):
        kind, slug = event["event"], event.get("design")
        if kind in ledger.ASIDE:
            continue
        settled = board.apply(event)
        undone = reader.record_release(event, releases)
        slug = slug if isinstance(slug, str) and slug.strip() else None

        def of(name):
            return ideas.setdefault(name, Idea(name))

        if kind == "released":
            for idea in map(of, reader.shipped_designs(event)):
                idea.go("released", line)
                idea.release, idea.sha = line, reader.full_sha(event.get("sha"))
                idea.may_build = idea.announced = False
                idea.designed = idea.more       # later tickets are the next milestone, or a bug
        elif kind == "all_clear":
            sha = reader.full_sha(event.get("sha"))
            watched = [(i.release, i.sha, i, False) for i in ideas.values() if i.phase == "released"] \
                + [(i.fix_release, i.fix_sha, i, True) for i in ideas.values() if i.fix and i.fix[0] == "released"]
            newest = max((release for release, version, _, _ in watched if version == sha), default=None)
            for release, _, idea, fix in watched:       # a good version also clears the ones before it
                if release > newest if newest is not None else idea.slug != slug:
                    continue
                if fix:
                    idea.clear = True
                    idea.fix_over(line)
                else:
                    idea.go("announcing" if not idea.announced else "next_milestone" if idea.more else "live", line)
        elif kind == "merged" and event.get("merge_back") is True:
            for idea in ideas.values():     # production carries every quick fix so far
                if idea.fix and idea.fix[0] == "released":
                    idea.merged_back = True
                    idea.fix_over(line)
        elif kind == "rolled_back" and event.get("env") == "production":
            sha = reader.full_sha(event.get("from"))
            fixes = [i for i in ideas.values() if sha and i.fix_sha == sha]
            if not undone and not fixes and slug in ideas and (ideas[slug].fix or [None])[0] == "building" \
                    and any(board.tickets[key]["state"] == "merged" for key in ideas[slug].fix_tickets):
                fixes = [ideas[slug]]       # its deploy failed
            for idea in fixes:
                idea.fix = ("undone", line)
            for idea in [ideas[name] for name in undone or (() if fixes else [slug]) if name in ideas]:
                since = max(idea.release if idea.release is not None and idea.sha == sha else idea.approved,
                            incidents.get(event.get("incident"), -1), shipped)
                late = idea.planned > since     # the undo was recorded after its fix tickets
                if idea.phase == "dropped" or late and (idea.phase != "plan_waiting" or idea.announced):
                    continue
                idea.go("building" if late else "undone", line)
                idea.may_build, idea.designed = True, False     # fixes need no new plan
                if late:
                    idea.unapproved = set()
        elif slug and (slug in ideas or kind in MAKES_AN_IDEA and event.get("kind") not in NEWS_CARDS):
            mine = {key: t for key, t in board.tickets.items() if t["design"] == slug}
            left = {key for key, t in mine.items() if t["state"] not in ledger.CLOSED and not t["quick_fix"]}
            idea = of(slug)
            if kind == "tickets_created" and event.get("quick_fix") is True or kind.startswith("hotfix_"):
                fix_of_idea(idea, kind, event, line, {key for key, _ in settled},
                            set(mine) <= {board.owner.get(ledger.whole(event.get("pr")))})
            else:
                step_of_idea(idea, kind, event, line, [key for key, _ in settled], left)
            if idea.fix and idea.fix[0] == "building" and idea.phase and idea.fix_tickets \
                    and all(board.tickets[key]["state"] == "cancelled" for key in idea.fix_tickets):
                idea.fix = None         # with no other phase, somebody has to say what now
        if kind == "incident_opened":
            incidents[event.get("incident")] = line
        elif kind == "merged" and event.get("into") == production and ledger.whole(event.get("pr")) not in board.owner:
            shipped = line      # a release, not a quick fix
    return ideas, board


def fix_of_idea(idea, kind, event, line, settled, only):
    """only: this quick fix is all the idea has."""
    if kind == "tickets_created" and settled:
        if not idea.fix or idea.fix[0] != "building":
            idea.fix_tickets, idea.fix_incidents = set(), set()
        idea.fix = ("building", line)
        idea.fix_tickets |= settled
    elif kind == "hotfix_released":
        if idea.phase == "building" and only and not idea.fix:
            idea.go(None, line)         # its ticket wasn't marked as a quick fix
        idea.fix = ("released", line)
        idea.fix_release, idea.fix_sha = line, reader.full_sha(event.get("sha"))
        idea.clear = idea.merged_back = False
    elif idea.phase is None and not idea.fix:
        idea.go("building", line)
    idea.fix_incidents.add(event.get("incident"))


def step_of_idea(idea, kind, event, line, settled, left):
    """left: its unfinished tickets that are no quick fix."""
    if kind == "idea_started":
        idea.title = event.get("title") or idea.title
        if idea.phase in (None, "dropped"):
            idea.go("designing", line)
    elif kind in ("g1_approved", "design_reopened"):
        idea.designed, idea.may_build, idea.unapproved = True, False, left
        idea.reopened = idea.reopened or kind == "design_reopened"
        if kind == "g1_approved":
            idea.cancel, idea.dropped = None, False
        idea.go("planning" if kind == "g1_approved" else "designing", line)
    elif kind == "bug_accepted":
        idea.designed, idea.may_build, idea.cancel, idea.dropped = False, False, None, False
        idea.unapproved, idea.reopened = set(), False
        idea.go("planning", line)
    elif kind == "next_milestone":      # what's left of the last one goes on
        idea.designed, idea.may_build = True, False
        idea.go("planning", line)
    elif kind == "g2_approved":
        idea.may_build, idea.cancel, idea.dropped, idea.unapproved = True, None, False, set()
        idea.resumed = line if idea.reopened else idea.resumed
        idea.reopened = False
        idea.more = bool(event.get("milestone")) and event.get("last") is not True
        idea.go("building", line)
    elif kind == "tickets_created":
        idea.may_build = idea.may_build or not idea.designed    # without an approved design it's a bug
        if idea.may_build:
            idea.cancel = None      # wanted after all
        else:
            idea.unapproved |= set(settled)
        if settled:
            idea.planned = line
            idea.fix = None if idea.fix and idea.fix[0] == "undone" else idea.fix
            if idea.may_build or not (idea.reopened and idea.phase == "designing"):     # else it's the old plan's, late
                idea.go("building" if idea.may_build else "plan_waiting", line)
    elif kind == "staged":
        idea.go("on_staging", line)
    elif kind == "g3_approved":
        if idea.phase != "undone":      # that thumbs-up was for the broken version
            idea.approved = line
            idea.go("approved", line)
            idea.may_build, idea.designed = False, idea.more
    elif kind == "live_announced":
        idea.announced = True
        if idea.phase == "announcing":
            idea.go("next_milestone" if idea.more else "live", line)
    elif kind == "cancel_requested":
        idea.cancel = line
        idea.fix = None if idea.fix and idea.fix[0] == "building" else idea.fix
    elif kind == "dropped":
        idea.go("dropped", line)
        idea.designed = idea.designed or not idea.may_build     # a late plan still needs its approval
        idea.cancel, idea.dropped, idea.reopened = None, True, False
        idea.fix = None if idea.fix and idea.fix[0] == "building" else idea.fix
    elif idea.phase is None and idea.fix:
        pass        # a quick fix is all it is
    elif kind in TICKET_WORK and idea.phase is None:
        idea.may_build = True
        idea.go("building", line)
    elif idea.phase is None:
        idea.go("designing", line)


# ---------------------------------------------------------------- the roll call


def names_ticket(text, key):
    return re.search(rf"(?<![A-Za-z0-9]){re.escape(key)}(?![A-Za-z0-9])", text or "", re.IGNORECASE)


def at_work(workers):
    return any(w["liveness"] == "live" and w["working"] for w in workers)


class RollCall:
    """Works out one row for each idea and ticket. Pure."""

    def __init__(self, events, github, workers, profile, now, room=None, free=None):
        """room: gives (the policy's snapshot, snapshot.read_dependencies' answer), or None when nobody can tell.
        free: ticket row id -> since when a place has been free for it."""
        self.events, self.github, self.workers, self.profile, self.now = events, github, workers, profile, now
        self.room, self.free = room, free or {}
        self.branches = profile.branches
        self.ideas, self.board = replay(events, self.branches.production)
        self.times, latest = [], None
        for event in events:        # a time that can't be read, or lies ahead, is the one before it
            moment = reader.moment(event.get("ts"))
            latest = moment if moment and moment <= now + timedelta(minutes=1) else latest
            self.times.append(latest)
        states = [(i, e) for i, e in enumerate(events) if e["event"] == "crew_state"]
        self.back_to_work = max((i for i, e in states if e.get("state") == "working"), default=-1)
        self.state = "stopped" if profile.paused else reader.crew_state(events)
        self.cards = {e.get("card"): e for e in events if e["event"] == "card_sent"}
        self.open_cards = [c for c in card.open_cards(events) if c.get("kind") not in NEWS_CARDS]
        self.sent = [(i, e) for i, e in enumerate(events) if e["event"] == "card_sent"]
        self.answered = {e.get("card"): i for i, e in enumerate(events) if e["event"] == "card_answered"}
        # Merged into staging: read_github's longer list, with what read_merged knows on top.
        self.holds, self.urgent = hold.read(events, now), hold.urgent(events)
        self.into_staging = [*(github or {}).get("into_staging", ()),
                             *(p for p in (github or {}).get("merged", ()) if p["base"] == self.branches.staging)]
        self.recorded = {ledger.whole(e.get("pr")) for e in events
                         if e["event"] in ("merged", "staged", "released", "hotfix_released")}
        self.open_prs, self.merged_prs = self.match_pull_requests()
        self.set_up_only = ledger.set_up_only(events)
        self.rules = reader.rules_merges(events, self.into_staging, self.branches, self.board.tickets)

    # ---- finding things

    def match_pull_requests(self):
        """Ticket -> its open pull request, and its merged one that the ledger lacks."""
        started = {e.get("branch"): e.get("ticket") for e in self.events if e["event"] == "ticket_started"}
        found, staging = ({}, {}), None if self.github is None else self.into_staging
        for place, prs in zip(found, ([p for p in (self.github or {}).get("prs", ()) if p["open"]],
                                      (self.github or {}).get("merged", ()))):
            for pr in sorted(prs, key=lambda pr: pr["number"]):
                base, head = pr["base"], pr["head_branch"]
                if {base, head} == {self.branches.production, self.branches.staging} \
                        or base == self.branches.staging and self.branches.is_feature(head) \
                        or (reader.take_out_of(pr, self.events, staging, self.branches) if place is found[0] else
                            reader.titled_take_out(pr, self.events, self.branches)):
                    continue
                key = self.board.owner.get(pr["number"]) or started.get(head) \
                    or reader.find_ticket([head], self.board.tickets, pr["title"], pr.get("body"))
                if key in self.board.tickets and (place is found[0] or pr["number"] not in self.recorded):
                    place[key] = pr
        return found

    def lines(self, wanted):
        return [(i, e) for i, e in enumerate(self.events) if e["event"] not in ledger.ASIDE and wanted(e)]

    def ticket_lines(self, key):
        """The ticket's own lines since it was last cancelled, if it was brought back."""
        design = self.board.tickets[key]["design"]
        numbers = {n for n, owner in self.board.owner.items() if owner == key}
        numbers |= {self.open_prs[key]["number"]} if key in self.open_prs else set()
        lines = self.lines(lambda e: e.get("ticket") == key
                           or e.get("card") and self.cards.get(e["card"], {}).get("ticket") == key
                           or e.get("ticket") is None and ledger.whole(e.get("pr")) in numbers
                           or e["event"] == "dropped" and e.get("design") == design
                           or e["event"] == "tickets_created" and isinstance(e.get("tickets"), list)
                           and key in e["tickets"])
        ended = max((i for i, e in lines if e["event"] in ("dropped", "ticket_cancelled")
                     or (e["event"], e.get("call")) == ("architect_call", "drop")), default=-1)
        return [(i, e) for i, e in lines if i > ended]

    def workers_on(self, dispatch, key=None, number=None):
        """Every worker on a ticket or a pull request."""
        def on_it(worker):
            if worker["dispatch"] and worker["dispatch"] == dispatch:
                return True
            if key and worker["bot"] in reader.BUILDER_BOTS and any(names_ticket(n, key) for n in worker["names"]):
                return True
            return bool(number) and any(re.search(rf"(?<![a-z0-9])(?:pr|review)-?{number}(?!\d)", n, re.IGNORECASE)
                                        for n in worker["names"])
        return [w for w in self.workers or () if on_it(w)]

    def worker_for(self, dispatch, key=None, number=None):
        """The worker on a ticket or a pull request. A running one counts before a dead one."""
        found = self.workers_on(dispatch, key, number)
        order = ("live", "unverifiable", "exited")
        return min(found, key=lambda w: (order.index(w["liveness"]), w["dispatch"] != dispatch), default=None)

    def time(self, line):
        return self.times[line] if 0 <= line < len(self.times) else None

    # ---- one row

    def row(self, idea, step, lines, holder, chaser, restart, since, **more):
        """Everything but whether it's stuck. since: a line number or a time."""
        since = self.time(since) if type(since) is int else since
        started = None if more.pop("parked", False) else self.time(self.back_to_work)
        activity = [t for t in (since, started, *(self.time(i) for i, _ in lines),
                                *more.pop("also", ())) if t]
        return {"idea": idea.slug, "title": idea.title, "ticket": None, "step": step, "holder": holder,
                "chaser": chaser, "since": since, "last": max(activity, default=None), "restart": restart,
                "pr": None, "head": None, "worker": None, "wait": None, "running": False, "asked": None,
                "hold": None, "at_work": False, "going": False, "free_since": None,      # going: already on its way to the users
                "patience": timedelta(minutes=self.profile.stall_minutes),
                "nudges": self.nudges(step, lines, more.get("ticket"), idea.resumed)} | more

    def nudges(self, step, lines, ticket, resumed=-1):
        """How often this step was chased since it last got anywhere, or since its idea's new plan
        was approved (resumed). A new version is progress. Asking for the same review again, or
        starting another worker, isn't."""
        heads, start = set(), max(self.back_to_work, resumed)
        for i, event in lines:
            head = event.get("head")
            fresh = event["event"] in ("review_requested", "review_started") and head not in heads
            if event["event"] in PROGRESS or fresh \
                    or (event["event"], event.get("kind")) == ("ticket_started", "build"):
                start = max(start, i)
            heads.add(head)
        return sum(i > start and e["event"] == "nudged" and (e.get("step"), e.get("ticket")) == (step, ticket)
                   for i, e in lines)

    def with_cards(self, row, lines, mine):
        """An open card means the owner has it. An answer nobody acted on is a save point of its own."""
        row = self.once_asked(row, lines)
        if row["asked"]:
            return row
        waiting = [(i, c) for i, c in self.sent if c in self.open_cards and mine(c)]
        if waiting:
            line, sent = waiting[-1]
            asked = self.time(line)
            if sent.get("kind") == "blocked" and not row["ticket"] and asked and self.now - asked >= OWNER_FOR:
                return row | {"asked": asked}       # it may be about something else in the idea, such as its quick fix
            return row | {"holder": OWNER, "asked": asked, "wait": f"waiting for the owner: {sent.get('title')}"}
        answers = [(i, e) for i, e in lines if e["event"] == "card_answered" and mine(self.cards.get(e.get("card"), {}))]
        if not answers:
            return row
        line, answer = answers[-1]
        if self.cards[answer["card"]].get("kind") == "quick-fix" and row["step"] == "passed" and row["holder"] == PM \
                and str(answer.get("answer")).strip().lower().startswith("wait"):
            soon = self.time(line) is not None and self.now - self.time(line) < ASK_AGAIN
            return row | {"wait": "the owner said to wait with the quick fix"} if soon else row
        if any(i > line and e["event"] not in NOT_AN_ACTION for i, e in lines):
            return row
        nudges = self.nudges(ledger.ANSWERED, lines, row["ticket"])
        if nudges >= MAX_NUDGES:        # it may have needed nothing, so don't ask for ever
            return row
        asked = self.cards[answer["card"]]
        changing = row["idea"] in self.ideas and self.ideas[row["idea"]].reopened
        holder = PO if changing or asked.get("kind") in OWNERS_CARDS else PM
        act = "Act on it: record the approval if it was one, and pass it on" if holder == PO else \
            "Ask the Architect for a ticket that replaces it and follows the answer, then record `ticket_cancelled` " \
            "for this one" if row["step"] == "with_architect" else \
            "Act on it. If it was an approval, ask the Product Owner to record it"
        said = str(answer.get("answer"))
        said = said if len(said) <= 200 else said[:200] + "…"
        return row | {"step": ledger.ANSWERED, "holder": holder, "chaser": holder, "since": self.time(line),
                      "wait": None, "running": False, "nudges": nudges, "after": row["step"],
                      "patience": timedelta(minutes=self.profile.stall_minutes),
                      "restart": f"The owner answered \"{said}\" to \"{asked.get('title')}\" ({answer['card']}). {act}"}

    def once_asked(self, row, lines):
        """Chased twice, the owner is asked. Quiet for a day after that card, then raised again."""
        if row["nudges"] < MAX_NUDGES or row["wait"]:
            return row
        chased = max(i for i, e in lines if e["event"] == "nudged" and e.get("step") == row["step"])
        news = () if row["step"] == "incident" else NEWS_CARDS
        about = [(i, c) for i, c in self.sent if c.get("design") == row["idea"] and c.get("kind") not in news
                 and c.get("ticket") in (None, row["ticket"])]
        if any(self.answered.get(c.get("card"), -1) > chased for _, c in about):
            return row | {"nudges": 0}
        asked = [(i, c) for i, c in about if i > chased or c in self.open_cards]
        if not asked:
            return row
        line, sent = asked[-1]
        since = self.time(max(line, chased))
        if since is None or self.now - since >= OWNER_FOR:
            return row | {"asked": since or self.now}
        return row | {"holder": OWNER, "asked": since, "wait": f"waiting for the owner: {sent.get('title')}"}

    # ---- tickets

    def ask_the_builder(self, worker, dispatch, setup):
        """What gets a worker going again. Only the Builder can touch its workers."""
        if setup:
            return "It's a set-up ticket: ask Release to carry on with it"
        if self.workers is None:
            return "Orca couldn't be read, so look at the worker first. Start nothing yet"
        if worker is None:
            last = f" (the last one was {dispatch})" if dispatch else ""
            return f"No worker is on it{last}. Ask the Builder to carry on with it"
        name = worker["dispatch"]
        return {
            "live": f"Its worker {name} is still running but has saved nothing. Ask the Builder to check on it, "
                    "and not to start another",
            "exited": f"Its worker {name} is dead. Ask the Builder to wake it with "
                      f"`orca orchestration send --to dispatch:{name}`, or else to stop it and start it again "
                      f"with `--retry-of {name}`",
            "unverifiable": f"Orca can't tell whether its worker {name} is alive. Don't stop it or start another. "
                            "Ask the Builder to look again with `orca orchestration worker-list --json`",
        }[worker["liveness"]]

    def ticket(self, idea, key):
        state, lines = self.board.tickets[key]["state"], self.ticket_lines(key)

        def last(kind, **fields):
            return max((i for i, e in lines if e["event"] == kind
                        and all(e.get(name) == value for name, value in fields.items())), default=-1)

        ticket = self.board.tickets[key]
        started, called = last("ticket_started"), last("architect_call")
        maker = "Release" if ticket["setup"] else "Builder"
        dispatch = self.events[started].get("dispatch") if started >= 0 else None
        pr = self.open_prs.get(key)
        known = ticket["pr"]
        if self.github is None and known:       # all there is to go on is the ledger
            heads = [e.get("head") for _, e in lines if e.get("head") and ledger.whole(e.get("pr")) == known]
            pr = {"number": known, "head_sha": reader.full_sha(heads[-1]) if heads else None, "base": None,
                  "checks": None, "failed_versions": None}
        number = pr["number"] if pr else None
        worker = self.worker_for(dispatch, key)
        more = {"ticket": key, "pr": number, "head": pr["head_sha"] if pr else None, "worker": worker,
                "at_work": at_work(self.workers_on(dispatch, key, number))}
        parked = self.workers is not None and (worker is None or worker["liveness"] == "exited")

        def row(step, holder, restart, since, chaser=PM, **extra):
            if holder == "Builder" and parked:      # starting the crew doesn't bring its worker back
                extra["parked"] = True
            if holder == "Release" and ticket["setup"]:
                extra["patience"] = THINK_FOR
            made = self.row(idea, step, lines, holder, chaser, restart, since, **more | extra)
            return self.with_cards(made, lines, lambda c: c.get("ticket") == key)

        def running(since):
            """Is a worker on this step? One that is running may still be waiting for the message."""
            return worker is not None and (worker["liveness"] == "unverifiable" or worker["liveness"] == "live"
                                           and (worker["working"] or started > since))

        ask = self.ask_the_builder(worker, dispatch, ticket["setup"])
        if state in ledger.CLOSED:
            return row(state, None, None, lines[-1][0] if lines else -1)
        if pr is None:
            merged = self.merged_prs.get(key) or next((p for p in (self.github or {}).get("merged", ())
                                                       if p["number"] == known), None)
            closed = {p["number"] for p in (self.github or {}).get("prs", ()) if not p["open"]}
            if merged:
                live = merged["base"] == self.branches.production or self.branches.is_hotfix(merged["head_branch"])
                into, head = merged["base"] or "<branch>", merged["head_sha"] or "<full sha>"
                text = f"GitHub shows pull request #{merged['number']} is merged. Don't build it again. " \
                       f"{'Ask Release to record' if live else 'Record'} `merged` with pr {merged['number']}, " \
                       f"head {head} and into {into}"
                text += ", then `hotfix_released` once the live checks pass" if live else \
                    ", and `staged`" if into == self.branches.staging else ""
                return row("merged_not_recorded", "Release" if live else PM, text,
                           reader.moment(merged["merged_at"]) or max(started, 0), pr=merged["number"],
                           head=merged["head_sha"])
            if self.github and known and known not in closed:
                return row("check_github", PM, f"Check #{known} on GitHub; its state is unknown. If it's merged, record "
                           "`merged`. If it was closed without merging, have the ticket carried on",
                           lines[-1][0] if lines else 0, pr=known)
            if called > started:
                return row("rebuilding", maker, f"The Architect's call is recorded. {ask}", called,
                           running=running(called))
            if started >= 0 or worker or known:
                note = f"Pull request #{known} was closed without merging. " if known else ""
                return row("building", maker, note + ask, started if started >= 0 else lines[-1][0] if lines else 0,
                           running=running(-1) or worker is not None and worker["liveness"] == "live",
                           also=(self.time(idea.entered),) if started < 0 else ())
            others = [self.time(i) for i, e in enumerate(self.events)
                      if e["event"] in TICKET_WORK and not ticket["quick_fix"]]
            return row("not_started", PM, "It's a quick fix: send it to the Builder now, ahead of everything"
                       if ticket["quick_fix"] else f"Send it to {'Release' if ticket['setup'] else 'the Builder'}, "
                                                   "if everything it depends on is merged",
                       lines[0][0] if lines else idea.entered, also=(*others, self.time(idea.entered)))

        head = pr["head_sha"]

        def at_head(kind):
            return max((i for i, e in lines if e["event"] == kind and ledger.whole(e.get("pr")) == number
                        and reader.full_sha(e.get("head")) == head), default=-1)

        verdict, asked, began = at_head("verdict"), at_head("review_requested"), at_head("review_started")
        call = self.events[called].get("call") if called >= 0 else None
        if verdict >= 0 and called > max(verdict, asked) and call == "accept_with_followup":
            return row("waiting_review", "Reviewer", f"The Architect accepted #{number} as it is. Record "
                       f"`review_requested`, then ask the Reviewer to judge {head} against that call", called)
        again = self.asked_again(verdict, asked, at_head("retested"), called)
        job = f"{again or 'review'} #{number} at {head}"
        if again:
            verdict = -1
        short = (head or "")[:7]
        tries = self.profile.max_ci_attempts
        if self.profile.step_up and 0 <= called < max(asked, began, verdict):    # they went on after the call (D-105)
            tries += self.profile.rounds_after_call
        out_of_checks = pr["checks"] == "failing" and (pr["failed_versions"] or 0) >= tries
        if verdict >= 0 and self.events[verdict].get("verdict") == "PASS":
            if pr["base"] == self.branches.production:
                approved = any(e["event"] == "hotfix_approved" and ledger.whole(e.get("pr")) == number
                               and reader.full_sha(e.get("head")) == head for e in self.events)
                return row("passed", "Release" if approved else PM,
                           f"The quick fix is approved. Ask Release to merge #{number}" if approved else
                           f"Send the Product Owner the Quick fix card for #{number}", verdict)
            waits = self.staging_taken(idea) if pr["base"] == self.branches.staging else None
            return row("passed", PM, f"Merge #{number} at {short}. If other work has landed since, ask the Reviewer for "
                                     "a retest first", verdict, wait=waits)
        if verdict >= 0 or out_of_checks:
            event = verdict if verdict >= 0 else max(asked, began)
            if called > event:
                return row("rebuilding", maker, f"The Architect's call is recorded. {ask}", max(called, started),
                           running=running(called))
            mine = [e for _, e in lines]
            turn = ("owner" if called >= 0 else "architect") if out_of_checks else \
                ledger.next_after(self.events[verdict], mine, key, self.profile)
            if turn != "maker":
                why = f"checks keep failing on #{number}" if out_of_checks else \
                    f"#{number} didn't pass review, round {ledger.rounds_used(mine, key, self.profile)}"
                text = f"Ask the Architect again for a call: {why}"
                if turn == "owner":
                    text = f"It failed again after the Architect's call ({why}). Send the Product Owner a Blocked card"
                return row("with_architect", "Architect", text, event if event >= 0 else max(started, 0),
                           for_owner=turn == "owner")
            text = f"Ask the Builder to send the verdict on #{number} to its worker again"
            if ticket["setup"] or started > verdict or worker is None or worker["liveness"] != "live":
                text = f"{ask}. It needs the verdict on #{number}"
            return row("fixing", maker, text, max(verdict, started), running=running(verdict))
        reviewer = self.worker_for(None, number=number)
        if began > asked:
            busy = any(w and w["liveness"] == "live" for w in (worker, reviewer))
            return row("in_review", "Reviewer", f"Ask the Reviewer to {job} again, from the beginning", began,
                       running=busy, patience=REVIEW_FOR)
        if asked >= 0:
            return row("waiting_review", "Reviewer", f"Ask the Reviewer again to {job}", asked)
        if pr["checks"] in ("failing", "pending"):
            return row("waiting_review", maker, f"Nobody has asked for a review of #{number}: its checks are "
                                                    f"{pr['checks']}. {ask}", max(started, 0), running=running(-1))
        return row("waiting_review", "Reviewer", f"Nobody has asked for a review of #{number} yet. Record "
                                                 f"`review_requested`, then ask the Reviewer to review it at {head}",
                   max(started, 0), running=running(-1))

    def asked_again(self, verdict, asked, retested, called=-1):
        """What the Reviewer still owes a version that has a verdict, or None."""
        if verdict < 0 or asked < max(verdict, retested):
            return None
        return "retest" if self.events[asked].get("retest") is True else \
            "judge against the Architect's call" if called > verdict else None

    # ---- ideas

    def staging_taken(self, idea):
        """Same rule as the policy (_staging_slot_reasons): the slot is free once a release is merged into
        production, and work already there doesn't wait for a design that is approved or undone."""
        states = reader.design_states(self.events)
        shipping, early = reader.shipping_designs(self.events, self.branches.production), cc.frees_slot_early(self.profile)
        there = states.get(idea.slug, {}).get("on_staging")
        taken = [slug for slug, d in states.items() if d["on_staging"] and slug != idea.slug and (
                 d["cancelled"] or not (there if d["undone"] else
                                        reader.slot_approved(d) and (early or slug in shipping or there)))]
        return f"{taken[0]} is on staging first" if taken else None

    def without_its_fix(self, idea):
        """The idea's lines, less those of a quick fix, which show nothing about the rest."""
        quick = {key for key, t in self.board.tickets.items() if t["quick_fix"]}
        return self.lines(lambda e: e.get("design") == idea.slug and not (
            e.get("quick_fix") is True or e.get("merge_back") is True or e["event"].startswith("hotfix_")
            or (e.get("ticket") or self.cards.get(e.get("card"), {}).get("ticket")
                or self.board.owner.get(ledger.whole(e.get("pr")))) in quick
            or e["event"] == "all_clear" and reader.full_sha(e.get("sha")) == idea.fix_sha))

    def unread_answer(self, idea):
        """An answer about an idea whose only other row is its quick fix, or None."""
        lines = self.without_its_fix(idea) if idea.phase else self.lines(lambda e: e.get("design") == idea.slug)
        row = self.row(idea, "building", lines, PM, PM, None, idea.entered) | {"nudges": 0}
        row = self.with_cards(row, lines, lambda c: c.get("design") == idea.slug and not c.get("ticket"))
        return row if row["step"] == ledger.ANSWERED else None

    def idea(self, idea, tickets):
        lines = self.without_its_fix(idea)
        feature = self.branches.feature_prefix + idea.slug
        staging, production = self.branches.staging, self.branches.production

        def row(step, holder, restart, chaser=PM, since=None, cards=True, **more):
            made = self.row(idea, step, lines, holder, chaser, restart, idea.entered if since is None else since, **more)
            return self.with_cards(made, lines, lambda c: c.get("design") == idea.slug and not c.get("ticket")) \
                if cards else self.once_asked(made, lines)

        phase = idea.phase_for(self.profile)
        left = [t["ticket"] for t in tickets if t["step"] not in ledger.CLOSED]
        if phase in ("on_staging", "live", "finished") and idea.cancel is None and not left \
                and self.came_late(idea, lines):
            phase = "building"
        if idea.cancel is not None or phase == "dropped":
            inside = reader.in_staging(self.events, None if self.github is None else self.into_staging, idea.slug,
                                       self.branches)
            if inside or phase != "dropped":
                done = {ledger.whole(e.get("pr")) for _, e in lines if e["event"] == "dropped"}
                out = [p["number"] for p in self.into_staging if p["number"] not in done
                       and reader.titled_take_out(p, self.events, self.branches) == idea.slug]
                text = f"It's out of {staging}. Ask Release to record `dropped` with pr {out[-1]}" \
                    if out and not inside else f"It's still in {staging}. Ask Release to take it out and record " \
                    "`dropped` with that pull request" \
                    if inside else "Have the Builder stop its workers and close its open pull requests, record " \
                    f"`ticket_cancelled` for {', '.join(left)}, then `dropped`" if left else "Record `dropped`"
                return row("cancelling", "Release" if inside or out else PM, text, since=idea.cancel, cards=False)
        if phase in CLOSED_IDEA:
            return row(phase, None, None, None, cards=False)
        if phase == "designing":
            return row("designing", "Designer", "Ask the Designer to carry on with the design", PO,
                       patience=THINK_FOR)
        if phase == "planning":
            return row("planning", "Architect", "Ask the Architect to carry on with the plan" if idea.designed else
                       "Ask the Architect to carry on with the bug's tickets", PO, patience=THINK_FOR)
        if phase == "plan_waiting" or phase == "building" and left and set(left) <= idea.unapproved:
            return row("plan_waiting", PO, "It was dropped, and got tickets afterwards. Record `dropped` again, unless the "
                       "owner wants it after all" if idea.dropped else
                       "Check the plan, then record `g2_approved` or take it to the owner", PO)
        if phase == "undone":
            return row("undone", "Architect", "Its release was undone. Ask the Architect for fix tickets. If it said "
                       "there's nothing to fix, record `staged` for it again")
        if phase == "next_milestone":
            return row("next_milestone", PO, "Record `next_milestone` and ask the Architect", PO)
        if phase == "on_staging" and not self.profile.environments:
            return row("on_staging", PM, "This app isn't online anywhere yet, so the Monitor has nothing to check. Send the "
                       "Product Owner the final OK card")
        if phase == "on_staging":
            return row("on_staging", "Monitor", "Ask the Monitor for the staging evidence. If it's already in "
                       f"`.crewcontrol/evidence/{idea.slug}/`, send the Product Owner the acceptance pack")
        if phase == "approved":
            merged = [p for p in (self.github or {}).get("merged", ())
                      if p["base"] == production and p["head_branch"] == staging and p["number"] not in self.recorded
                      and self.after(p["merged_at"], idea.entered)]
            if merged:
                return row("merged_not_recorded", "Release", f"GitHub shows release #{merged[0]['number']} is merged. "
                           "Ask Release to check it went live, record `released` and tell the Monitor",
                           since=reader.moment(merged[0]["merged_at"]))
            return row("approved", "Release", f"Ask Release to carry on putting `{staging}` live",
                       wait=self.release_blocked(idea, lines), going=self.going_live(idea, lines))
        if phase == "released":
            return row("released", "Monitor", f"Ask the Monitor to restart the watch of {idea.sha}",
                       patience=timedelta(minutes=self.profile.watch_minutes + self.profile.stall_minutes))
        if phase == "announcing":
            return row("announcing", PM, "Send the Product Owner the It's live card. It records `live_announced`")

        # Being built
        if not tickets:
            about = {ledger.whole(e.get("pr")) for _, e in lines if e["event"] not in NOISE}
            if about and about <= {number for number, names in self.rules.items() if idea.slug in names}:
                return row("finished", None, None, None, cards=False)       # only the crew's rules, and they're merged
            return row("building", PM, "The plan is approved but has no tickets. Ask the Architect to create them")
        if left:
            return row("building", PM, "See its tickets", cards=True)
        if all(t["step"] == "cancelled" for t in tickets):
            return row("building", PM, "Every ticket was cancelled. Ask the Architect what takes their place, or the "
                                       "Product Owner whether the idea is dropped")
        merges = [(i, e) for i, e in lines if e["event"] == "merged" and not e.get("merge_back")]
        into = {branch: max((i for i, e in merges if e.get("into") == branch), default=-1)
                for branch in (staging, production)}
        done = max((i for i, e in merges), default=idea.entered)
        if into[production] >= idea.entered and into[production] > max(idea.release or -1, idea.fix_release):
            return row("approved", "Release", "The quick fix is merged. Ask Release to check it went live, record "
                                              "`hotfix_released` and tell the Monitor", since=into[production], going=True)
        staged = max((i for i, e in lines if e["event"] == "staged"), default=-1)
        if into[staging] > staged:
            return row("merged_not_recorded", PM, f"It's merged into {staging}, but `staged` isn't recorded. Record it, "
                                                  "then ask the Monitor for the staging evidence", since=into[staging])
        merged = [p for p in (self.github or {}).get("merged", ())
                  if p["base"] == staging and p["head_branch"] == feature and p["number"] not in self.recorded]
        if merged:
            pr = merged[0]
            return row("merged_not_recorded", PM, f"GitHub shows pull request #{pr['number']} is merged into {staging}. "
                       f"Record `merged` with pr {pr['number']}, head {pr['head_sha']} and into {staging}, then `staged`, "
                       "then ask the Monitor for the staging evidence", since=reader.moment(pr["merged_at"]))
        freed = [self.time(i) for i, e in enumerate(self.events) if e["event"] in ("g3_approved", "released", "dropped")
                 or e["event"] == "merged" and e.get("into") == production]
        whole_pr = next((p for p in (self.github or {}).get("prs", ()) if p["open"] and p["base"] == staging
                         and p["head_branch"] == feature), None)
        if idea.slug in self.set_up_only and not whole_pr and not self.shown_on_github(idea, feature, tickets):
            return self.set_up_done(idea, lines, row)
        text, extra = f"Open the pull request from {feature} into {staging}, record `review_requested`, then ask the " \
                      "Reviewer for the integration verdict", {}
        if whole_pr:
            number, head = whole_pr["number"], whole_pr["head_sha"]
            here = [(i, e) for i, e in lines if ledger.whole(e.get("pr")) == number
                    and reader.full_sha(e.get("head")) == head]
            place = {e["event"]: i for i, e in here}
            again = self.asked_again(place.get("verdict", -1), place.get("review_requested", -1),
                                     place.get("retested", -1))
            verdict = self.events[place["verdict"]].get("verdict") if "verdict" in place and not again else None
            begun = [e["event"] for _, e in here if e["event"] in ("review_requested", "review_started")][-1:]
            extra = {"pr": number, "head": head}
            text = f"Ask the Reviewer for {'a retest of' if again else 'the integration verdict on'} #{number} at {head}"
            if verdict == "PASS":
                text = f"Merge #{number} into {staging}, then record `merged` and `staged`. If other work has landed " \
                       "since, ask the Reviewer for a retest first"
            elif verdict:
                text = f"The whole feature didn't pass (#{number}). Ask the Architect for fix tickets"
            elif begun == ["review_started"]:
                worker = self.worker_for(None, number=number)
                text += " again, from the beginning"
                extra |= {"patience": REVIEW_FOR, "running": bool(worker) and worker["liveness"] == "live",
                          "at_work": at_work(self.workers_on(None, number=number))}
        return row("ready_for_staging", PM, text, since=done, wait=self.staging_taken(idea), also=freed, **extra)

    def shown_on_github(self, idea, feature, tickets):
        """A pull request of one of its tickets, or any other into its branch, that the ledger lacks. One that was closed
        without merging brings nothing."""
        return any(t["ticket"] in self.open_prs or t["ticket"] in self.merged_prs for t in tickets) \
            or any(p["open"] and p["base"] == feature for p in (self.github or {}).get("prs", ())) \
            or any(p["base"] == feature and p["number"] not in self.recorded
                   and (idea.release is None or self.after(p["merged_at"], idea.release))
                   for p in (self.github or {}).get("merged", ()))

    def set_up_done(self, idea, lines, row):
        """All it had was set-up work, and that's done. It's over, unless something is missing or a card of it still waits."""
        def its_own(sent):
            return sent.get("design") == idea.slug and not sent.get("ticket")

        def any_of_it(sent):        # a finished ticket has no row left to show its card
            return sent.get("design") == idea.slug or self.board.tickets.get(sent.get("ticket"), {}).get("design") == idea.slug
        how, live = self.set_up_only[idea.slug]
        since = idea.entered if how == "no_tickets" else max((i for i, e in lines if e["event"] == "ticket_done"), default=idea.entered)
        text = {"no_tickets": "The plan is approved but has no tickets. Ask the Architect to create them",
                "cancelled": "Its set-up work is done, but the rest was cancelled and nothing took its place. Ask the Architect "
                             "what does, or the Product Owner whether the idea is dropped. If a ticket replaces it, record "
                             "`ticket_cancelled` for the old one again, with the reason \"replaced by <KEY>\"",
                "done": "Its set-up work is done, and nothing of it goes to staging. Only a card of it is still open: ask the "
                        "Product Owner to remind the owner"}[how]
        left = row("building", PM, text, since=since, cards=False)
        for mine in (its_own, any_of_it):
            if mine is any_of_it and not any(map(mine, self.open_cards)):
                continue            # its answers show on the ticket's own row
            made = self.with_cards(left | {"nudges": 0}, lines, mine)
            if made["wait"] or made["asked"] or made["step"] == ledger.ANSWERED:
                return self.with_cards(left, lines, mine)
        if how != "done":
            return self.with_cards(left, lines, its_own)
        if live and not self.watched(idea):
            return row("released", "Monitor", f"Ask the Monitor to restart the watch of {idea.sha}", since=since,
                       patience=timedelta(minutes=self.profile.watch_minutes + self.profile.stall_minutes))
        if live and not idea.announced:
            return row("announcing", PM, "Send the Product Owner the It's live card. It records `live_announced`", since=since)
        if idea.more:
            return row("next_milestone", PO, "Record `next_milestone` and ask the Architect", PO, since=since)
        return row("live" if live else "finished", None, None, None, since=since, cards=False)

    def watched(self, idea):
        """Did its last release, or a later one, come through its watch?"""
        later = list(enumerate(self.events))[idea.release:]
        good = {reader.full_sha(e.get("sha")) for _, e in later if e["event"] in ("released", "hotfix_released")}
        return any(e["event"] == "all_clear" and reader.full_sha(e.get("sha")) in good for _, e in later)

    def quick_fix(self, idea, tickets, alone):
        """Its own row, beside whatever else the idea is at. alone: there's nothing else."""
        phase, line = idea.fix
        staging, production = self.branches.staging, self.branches.production
        lines = self.lines(lambda e: e.get("design") == idea.slug)
        if not alone:       # what happens to the rest of the idea says nothing about this
            lines = [(i, e) for i, e in lines if i >= line and (
                e["event"] in ("nudged", "hotfix_approved", "hotfix_released", "rolled_back", "all_clear", "merged")
                or e.get("quick_fix"))]

        def row(step, holder, restart, since=line, **more):
            made = self.row(idea, step, lines, holder, PM, restart, since, **more) | {"fix": True, "alone": alone}
            made["title"] += "" if alone else ", quick fix"
            return self.once_asked(made, lines)

        if phase == "undone":
            return row("undone", "Architect", "The quick fix was undone. Ask the Architect for another one")
        if phase == "released" and not idea.merged_back:
            watch = "" if idea.clear else ". Its watch isn't finished either: ask the Monitor where that stands"
            back = [p for p in self.into_staging if p["head_branch"] == production and p.get("head_sha")
                    and self.after(p["merged_at"], line)]
            if back:
                return row("merged_not_recorded", "Release", f"GitHub shows pull request #{back[-1]['number']} is merged. "
                           f"Ask Release to record `merged` with pr {back[-1]['number']}, head {back[-1]['head_sha']}, "
                           f"into {staging} and `\"merge_back\": true`{watch}",
                           since=reader.moment(back[-1]["merged_at"]))
            return row("merge_back", "Release", f"Ask Release to merge {production} into {staging}, so the quick fix isn't "
                                                f"lost, and record `merged` with `\"merge_back\": true`{watch}")
        if phase == "released":
            return row("released", "Monitor", f"Ask the Monitor to restart the watch of {idea.fix_sha}",
                       patience=timedelta(minutes=self.profile.watch_minutes + self.profile.stall_minutes))
        if any(t["step"] not in ledger.CLOSED for t in tickets):
            return row("building", PM, "See its tickets")
        merged = [i for i, e in lines if i > line and e["event"] == "merged" and e.get("into") == production]
        if not merged and all(t["step"] == "cancelled" for t in tickets if t["ticket"] in idea.fix_tickets):
            return row("building", PM, "The quick fix was cancelled. Ask the Architect what takes its place")
        return row("approved", "Release", "The quick fix is merged. Ask Release to check it went live, record "
                                          "`hotfix_released` and tell the Monitor", max(merged, default=line), going=True)

    def came_late(self, idea, lines):
        """Did one of its tickets merge after the rest went to staging or live?"""
        staging = self.branches.staging
        merges = [(i, e) for i, e in lines if e["event"] == "merged" and not e.get("merge_back")]
        staged = max((i for i, e in lines if e["event"] == "staged"), default=-1)
        carried = max([staged, *(i for i, e in merges if e.get("into") == staging)])
        return any(i > (max(staged, idea.release or -1) if e.get("into") == staging else carried) for i, e in merges
                   if e.get("into") != self.branches.production and ledger.whole(e.get("pr")) in self.board.owner)

    def going_live(self, idea, lines):
        return any(i > idea.entered and e["event"] == "merged" and e.get("into") == self.branches.production
                   for i, e in lines) or idea.slug in reader.shipping_designs(self.events, self.branches.production)

    def release_blocked(self, idea, lines):
        if self.profile.releases_paused:
            return "releases are paused in the profile"
        if self.going_live(idea, lines):
            return None
        if reader.incident_state(self.events) in ("P0", "P1"):
            return "nothing is released while an incident is open"
        # A release takes everything on staging. The policy refuses it until each one is ready, and each has its own row.
        other = next((slug for slug, d in reader.design_states(self.events).items() if slug != idea.slug
                      and d["on_staging"] and (d["cancelled"] or d["undone"] or not d["g3_approved"])), None)
        return f"the release would take {other} along, which isn't approved" if other else None

    def incidents(self):
        """Each open P0 or P1. Its quick fix is chased instead, once there is one."""
        still_open = {}
        for line, event in enumerate(self.events):
            if event["event"] == "incident_opened" and event.get("severity") not in ("P2", "P3"):
                still_open[event.get("incident")] = line, event
            elif event["event"] == "incident_closed":
                still_open.pop(event.get("incident"), None)
        fixes = [i for i in self.ideas.values() if i.fix and i.fix[0] in ("building", "released") and (
            i.fix[0] == "released" or any(self.board.tickets[key]["state"] != "cancelled" for key in i.fix_tickets))]
        found = []
        for name, (line, event) in still_open.items():
            idea = Idea(event.get("design"))
            idea.title = f"Incident {name}"
            fixing = any(name is not None and name in i.fix_incidents or i.slug == event.get("design") for i in fixes)
            lines = [(i, e) for i, e in enumerate(self.events) if i >= line and (
                e.get("incident") == name or e["event"] == "nudged" and e.get("step") == "incident")]
            row = self.row(idea, "incident", lines, "Monitor", PM, "Ask the Monitor where it stands: undo it, ask for a "
                           "quick fix, or record `incident_closed`", line, incident=name,
                           wait="its quick fix is on the way" if fixing else None)
            found.append(self.once_asked(row, lines))
        return found

    def after(self, text, line):
        moment, then = reader.moment(text), self.time(line)
        return moment is not None and (then is None or moment > then)

    # ---- all of them

    def rows(self):
        found = []
        for idea in self.ideas.values():
            tickets = [self.ticket(idea, key) for key, t in self.board.tickets.items() if t["design"] == idea.slug]
            quick = [t for t in tickets if self.board.tickets[t["ticket"]]["quick_fix"]]
            rest = [t for t in tickets if t not in quick or not idea.fix and t["step"] not in ledger.CLOSED]
            top = self.idea(idea, rest) if idea.phase or not idea.fix else None
            alone = top is None or top["step"] in CLOSED_IDEA
            answer = self.unread_answer(idea) if idea.fix and alone else None
            if answer or top and not (idea.fix and alone):
                found.append(answer or top)
            if idea.fix:
                found.append(self.quick_fix(idea, quick, alone and not answer))
            if top is None:
                top = found[-1]
            for ticket in tickets:
                if top["step"] == "cancelling" and ticket in rest:
                    continue        # it goes with the idea
                if top["step"] in CLOSED_IDEA and ticket["step"] in ledger.CLOSED:
                    continue
                if idea.reopened and ticket["ticket"] in idea.unapproved and ticket["step"] not in ledger.CLOSED:
                    ticket["wait"] = "its idea is changing, and waits for the new plan's approval"
                    ticket["parking"] = True        # a worker that still runs holds up a wrap-up
                elif ticket["step"] == "not_started" and ticket["ticket"] in idea.unapproved:
                    ticket["wait"] = ticket["wait"] or "its plan isn't approved yet"
                found.append(ticket)
        for row in found:
            self.put_on_hold(row)
        self.take_turns(found)
        found += self.incidents() + self.late_holds(found)
        for row in found:
            self.judge(row)
        for top in found:
            if top["ticket"] is None and top["step"] == "building":
                mine = [r for r in found if r["ticket"] and r["idea"] == top["idea"] and r["step"] not in ledger.CLOSED
                        and (not self.ideas[r["idea"]].fix
                             or self.board.tickets[r["ticket"]]["quick_fix"] == bool(top.get("fix")))]
                if mine and top["wait"] is None:        # judged by its tickets, never on its own
                    top["stalled"], top["moving"] = False, any(r["moving"] for r in mine)
                    top["wait"] = None if top["moving"] else "see its tickets"
        return found

    def put_on_hold(self, row):
        """Held work waits, and the time it was on hold is no time without progress. What a hold never covers,
        and a worker that is still finishing, are judged as usual."""
        quick = {row["ticket"]} if row["ticket"] else self.ideas[row["idea"]].fix_tickets if row.get("fix") else set()
        if row["step"] in (*ledger.CLOSED, *CLOSED_IDEA, *hold.GOES_ON) or row["going"] or quick & self.urgent:
            return
        about, busy = (row["idea"], row["ticket"]), row["running"] and row["at_work"]
        if row["last"]:
            counted = [h for h in self.holds if not (busy and h.active(self.now))]
            row["last"] += hold.time_held(counted, *about, row["last"], self.now)
        held = None if busy else hold.on(self.holds, *about, self.now)
        if held and self.state in ("working", "wrapping_up") and row["holder"] != OWNER and not row.get("parking"):
            row["hold"], row["wait"] = held.id, f"on hold on purpose ({held.id}, {held.reason})"

    def late_holds(self, rows):
        """Each hold that is past its time, for whoever set it. One that covers nothing unfinished is over by itself."""
        found = []
        for held in self.holds:
            if not held.overdue(self.now) or not any(
                    row["step"] not in (*ledger.CLOSED, *CLOSED_IDEA) and held.covers(row["idea"], row["ticket"]) for row in rows):
                continue
            idea = Idea(held.design)
            idea.title = f"The hold on {held.about()}"
            text = f"It was set because: {held.reason}. End it with `hold.py end` and have the work carried on, or run " \
                   f"`hold.py extend` if it still needs time. Its id is {held.id}" + (
                       "" if held.active(self.now) else ". It covers nothing any more, so the work counts as usual")
            found.append(self.row(idea, "hold", [], held.by, held.by, text, held.until, late_hold=held.id,
                                  patience=timedelta(0), parked=True) | {"nudges": 0})
        return found

    def take_turns(self, rows):
        """Tickets start one after another, so only the next one can be late. A quick fix waits for none."""
        quick = {key for key, t in self.board.tickets.items() if t["quick_fix"]}
        tickets = sorted((r for r in rows if r["ticket"] and r["step"] not in ledger.CLOSED),
                         key=lambda r: r["ticket"] not in quick)
        busy = next((r for r in tickets if r["wait"] is None and (r["step"] != "not_started" or r["ticket"] in quick)),
                    None)
        with_owner = {}     # idea -> its ticket that waits for the owner or is on hold; later ones may need it
        unstarted = []      # those with nothing against them but their turn
        for row in tickets:
            if row["ticket"] in quick:
                continue
            if row["step"] != "not_started" or row["wait"]:
                if row["holder"] == OWNER or row["hold"]:
                    with_owner.setdefault(row["idea"], row)
                continue
            first = with_owner.get(row["idea"])
            held = first and next((h for h in self.holds if h.id == first["hold"]), None)
            began, why = (held.start, "is on hold") if held else (first and first["asked"], "waits for the owner")
            unstarted.append(row)
            if busy:
                row["wait"] = f"its turn comes after {busy['ticket']}"
            elif first and began and self.now - began < OWNER_FOR:
                row["wait"] = f"it comes after {first['ticket']}, which {why}"
            elif first:
                row["restart"] = f"{first['ticket']} has {'been on hold' if held else 'waited for the owner'} for over a day. If this one doesn't need " \
                                 f"it: {row['restart'][0].lower()}{row['restart'][1:]}"
            busy = busy or (None if row["wait"] else row)
        self.free_places(unstarted, rows)

    def in_start_code(self, design, key, states):
        """Is a merged ticket's work in the code a ticket of this design starts from? False when nothing says so."""
        ticket = self.board.tickets.get(key)
        if not ticket or ticket["state"] != "merged":
            return False
        other = ticket["design"]
        if other != design and (states.get(other, {}).get("cancelled") or states.get(other, {}).get("undone")):
            return False

        def last(wanted):
            return max((i for i, e in enumerate(self.events) if wanted(e)), default=-1)

        gone = last(lambda e: e["event"] == "dropped" and e.get("design") == other)
        merged = last(lambda e: e["event"] == "merged" and self.board.owner.get(ledger.whole(e.get("pr"))) == key)
        if merged < 0:      # set-up work without a pull request leaves no code to wait for
            return ticket["setup"] and last(lambda e: e["event"] == "ticket_done" and e.get("ticket") == key) > gone
        if merged < gone:
            return False
        into = self.events[merged].get("into")
        if into == self.branches.feature_prefix + design:
            return True
        # From another branch it must have reached staging before this design's own branch was made.
        arrived = merged if into == self.branches.staging else next(
            (i for i, e in enumerate(self.events) if i > merged and e["event"] == "staged" and e.get("design") == other), None)
        begun = next((i for i, e in enumerate(self.events)
                      if e["event"] == "ticket_started" and e.get("design") == design), None)
        return arrived is not None and (begun is None or arrived < begun)

    def free_places(self, unstarted, rows):
        """A ticket that could start now doesn't wait its turn while the limits leave a place free. Only what is
        known counts: its plan says what it depends on, all of that is merged, and the policy allows the start."""
        if self.room is None or self.state != "working" or not unstarted:
            return
        marks = ledger.marks(self.events)
        screens = sum(marks.get(r["ticket"]) == "yes" and r["step"] not in (*ledger.CLOSED, "not_started")
                      for r in rows if r["ticket"])
        unstarted = [r for r in unstarted if not self.board.tickets[r["ticket"]]["setup"]]
        # Screens first: at most two screen tickets open, and one place stays free for the next (screens-first.md).
        reserve = screens < 2 and any(marks.get(r["ticket"]) == "yes" for r in unstarted)
        unstarted.sort(key=lambda r: marks.get(r["ticket"]) != "yes")
        status, after = self.room() if unstarted else (None, None)
        if status is None:      # one failed reading, or a busy moment, doesn't start the wait again
            for row in unstarted:
                row["free_since"] = self.free.get(f"{row['idea']}/{row['ticket']}")
            return
        states, taken = reader.design_states(self.events), 0
        for row in unstarted:
            key, mark = row["ticket"], marks.get(row["ticket"])
            needs = after.get((row["idea"], key))
            if needs is None or not all(self.in_start_code(row["idea"], k, states) for k in needs) \
                    or marks and mark is None:
                continue
            # Nothing says for sure that two screen tickets are for different screens, so one at a time is reported.
            if mark == "yes" and screens:
                continue
            limits = self.profile
            if reserve and mark != "yes":
                limits = replace(limits, max_builders=max(1, limits.max_builders - 1),
                                 max_open_prs=max(1, limits.max_open_prs - 1))
            now_open = status if status.builders_without_pr is None else \
                replace(status, builders_without_pr=status.builders_without_pr + taken)
            if not cc.evaluate(limits, now_open, cc.StartRequest("build", ticket=key), self.now).eligible:
                continue
            taken += 1
            screens += mark == "yes"
            if row["wait"] is None:     # its turn has come anyway
                continue
            row["free_since"] = self.free.get(f"{row['idea']}/{key}", self.now)
            since = max([row["free_since"], *(self.time(i) for i, e in enumerate(self.events)
                         if e["event"] == "nudged" and e.get("ticket") == key and self.time(i))])
            if self.now - since >= row["patience"]:
                row.update(wait=None, since=since, last=since, restart="A place is free for it and everything it "
                           "depends on is merged. Send it to the Builder now, beside the others")

    def judge(self, row):
        closed = row["step"] in (*ledger.CLOSED, *CLOSED_IDEA)
        age = self.now - row["last"] if row["last"] else None
        running = row["running"] and (age is None or age < LIVE_FOR)
        recent = age is not None and age < row["patience"]
        row["finished"] = closed
        row["moving"] = not closed and row["wait"] is None and (running or recent)
        # A ticket whose worker was stopped is parked, however recent that is.
        row["active"] = (row["moving"] or row.pop("parking", False) and running) \
            and row["chaser"] == PM and row["step"] != "not_started" \
            and (running or row["step"] not in ("building", "rebuilding", "with_architect", "undone", "incident"))
        if self.state != "working" and not closed and row["wait"] is None:
            row["wait"] = "the crew is " + {"stopped": "stopped", "wrapping_up": "wrapping up"}.get(
                self.state, "in an unknown state")
        row["stalled"] = not closed and row["wait"] is None and not row["moving"]
        row["needs_owner"] = row["stalled"] and row["nudges"] >= MAX_NUDGES
        if row["needs_owner"]:
            ask = "Tell the owner what is stuck" if row["chaser"] == PO else "Send the Product Owner a Blocked card"
            if row["asked"]:
                ask = f"They were asked on {row['asked']:%Y-%m-%d} and nothing followed. " + (
                    "Remind them" if row["chaser"] == PO else "Ask the Product Owner to remind them")
            row["restart"] = f"Needs the owner: it was chased {row['nudges']} times and nothing changed. {ask}. " \
                             f"What it was waiting for: {row['restart']}"
        row["id"] = f"incident/{row['incident']}" if "incident" in row else \
            f"hold/{row['late_hold']}" if "late_hold" in row else \
            f"{row['idea']}/quick-fix" if row.get("fix") and not row["alone"] else \
            "/".join(filter(None, (row["idea"], row["ticket"])))
        row["save_point"] = f"{row['step']} {row['head'] or '-'} {row['last'].isoformat() if row['last'] else '-'}"


def roll_call(events, github, workers, profile, now, seen=None, room=None):
    """One row for each idea and ticket, finished ones too. Pure.

    github: snapshot.read_github's answer plus "merged", or None. workers: from
    workers_here, or None. seen: what remember() returned at the last look. room: see
    RollCall; without it no ticket is said to have a free place. A row
    is `flagged` when it's stalled now and was stalled at the same save point then,
    unless its bot was woken for that lately."""
    free = {}
    if uninterrupted(seen, now, crew_changes(events), 2 * LOOK_WITHIN):     # one look may have failed
        for name, entry in entries(seen, "free").items():
            first = reader.moment(entry.get("first"))
            if first and first <= now:
                free[name] = first
    rows = RollCall(events, github, workers, profile, now, room, free).rows()
    earlier = still_fresh(seen, now, crew_changes(events))
    for row in rows:
        first = earlier.get(row["id"]) if row["stalled"] else None
        row["flagged"] = bool(first) and first[0] == looks_like(row) and now - first[1] >= LOOK_AGAIN \
            and not woken_lately(row, seen, now)
    return rows


def crew_changes(events):
    return sum(event["event"] == "crew_state" for event in events)


def looks_like(row):
    """What must be the same at two looks. A worker that just died may be on its way back."""
    return f"{row['save_point']} {row['worker']['liveness'] if row['worker'] else '-'}"


def entries(seen, name):
    found = seen.get(name) if isinstance(seen, dict) else None
    return {key: entry for key, entry in found.items() if isinstance(entry, dict)} if isinstance(found, dict) else {}


def uninterrupted(seen, now, crew, within=LOOK_WITHIN):
    """Was the last look a moment ago, in the same crew state? If not, the computer may have been
    off, and Orca may only now be continuing its chats."""
    checked = reader.moment(seen.get("checked")) if isinstance(seen, dict) else None
    return checked is not None and timedelta(0) <= now - checked <= within and seen.get("crew") == crew


def still_fresh(seen, now, crew):
    """id -> (what it looked like, first seen), or nothing after an interruption."""
    found = {}
    for name, entry in entries(seen, "stalled").items() if uninterrupted(seen, now, crew) else ():
        first = reader.moment(entry.get("first"))
        if first and first <= now:
            found[name] = (entry.get("save_point"), first)
    return found


def woken_lately(row, seen, now):
    """Its bot knows. The gap grows, but it never stops: a wake can get lost."""
    entry = entries(seen, "woken").get(row["id"], {})
    at, times = reader.moment(entry.get("at")), ledger.whole(entry.get("times"))
    if not at or not times or entry.get("save_point") != row["save_point"]:
        return False
    gap = OWNER_FOR if row["asked"] else WAKE_GAPS[min(times, len(WAKE_GAPS)) - 1]
    return timedelta(0) <= now - at < gap - EARLY


def remember(rows, seen, now, crew=0, woke=()):
    """What to keep for the next look. woke: the ids of the rows a bot is woken for now."""
    earlier, stalled, woken = still_fresh(seen, now, crew), {}, {}
    before = entries(seen, "woken") if uninterrupted(seen, now, crew) else {}
    free = {row["id"]: {"first": row["free_since"].isoformat()} for row in rows if row.get("free_since")}
    for row in rows:
        if not row["stalled"]:
            continue
        point, first = earlier.get(row["id"], (None, now))
        first = first if point == looks_like(row) else now
        stalled[row["id"]] = {"save_point": looks_like(row), "first": first.isoformat()}
        last = before.get(row["id"], {})
        same = last.get("save_point") == row["save_point"]
        if row["id"] in woke:
            times = 1 + (ledger.whole(last.get("times")) or 0 if same else 0)
            woken[row["id"]] = {"save_point": row["save_point"], "at": now.isoformat(), "times": times}
        elif same:
            woken[row["id"]] = last
    return (seen if isinstance(seen, dict) else {}) | {"checked": now.isoformat(), "crew": crew, "stalled": stalled,
                                                       "woken": woken, "free": free}


# ---------------------------------------------------------------- saying it


def age(moment, now):
    if moment is None:
        return "since an unknown time"
    minutes = max(0, int((now - moment).total_seconds() // 60))
    spent = f"{minutes} min" if minutes < 120 else f"{minutes // 60} hours" if minutes < 2880 else \
        f"{minutes // 1440} days"
    return f"since {moment.astimezone(timezone.utc):%Y-%m-%d %H:%M} UTC, {spent}"


def describe(row, now):
    name = f"{row['ticket'] or row['title']}" + (f" ({row['idea']})" if row["idea"] else "")
    if row["finished"]:
        return f"{name}: {row['step']}"
    number = f", pull request #{row['pr']}" if row["pr"] else ""
    worker = row["worker"]
    alive = "" if not worker else ", worker " + {
        "live": "running", "exited": "dead", "unverifiable": "can't be checked"}[worker["liveness"]]
    status = f"Not stuck: {row['wait']}" if row["wait"] else "Moving" if row["moving"] else "NOT MOVING"
    return f"{name}: {WORDS[row['step']]} [{row['step']}]{number}{alive}. {row['holder']} has it, " \
           f"{age(row['since'], now)}. {status}. To restart: {row['restart']}"


def as_json(row):
    return {key: value.isoformat() if isinstance(value, datetime) else
            int(value.total_seconds() // 60) if isinstance(value, timedelta) else value for key, value in row.items()}


# ---------------------------------------------------------------- commands


def memory_of(path, bot):
    """One for each bot: both checks run at the same moment."""
    return path.parent / f"roll-call-{bot}.json"


def wake_for_the_crew(save_point, asked, events, memory, now):
    """Wake the Product Owner for something that holds up everything? Remembers that it was."""
    row = {"id": "crew", "save_point": save_point, "stalled": True, "worker": None, "asked": now if asked else None}
    seen = load_seen(memory)
    wake = not woken_lately(row, seen, now)
    reader.save(remember([row], seen, now, crew_changes(events), ["crew"] if wake else ()), memory)
    return wake


def state_lost(args, events, memory, now):
    """Nobody can tell whether the crew should work, so only the owner can say. Nothing moves until then."""
    if args.bot != PO:
        print("The latest crew_state line can't be read. The Product Owner is asked to set it again")
        return 1
    line = max(i for i, e in enumerate(events) if e["event"] in ("crew_state", "ledger_repaired"))
    asked = any(e.get("kind") == "question" for e in card.open_cards(events[line:]))
    wake = wake_for_the_crew(str(line), asked, events, memory, now)
    print("Nobody knows whether the crew should work: the line that said so was damaged. Ask the owner, then record it "
          "with `crew_state.py set`. Until then everything waits" if wake else "The owner still has to say whether the "
                                                                             "crew should work")
    return 0 if wake else 1


def broken_settings(args, error):
    """No other check can start with this profile, so the Project Manager, who edits it, is told."""
    path = args.ledger.expanduser().resolve()
    if args.bot != PM or not path.exists():
        return 2
    events = ledger.load(path)
    try:
        with open(args.profile, "rb") as source:
            paused = tomllib.load(source).get("paused") is True     # the mistake may be on another line
    except (OSError, ValueError, RecursionError):
        paused = False
    if paused or reader.crew_state(events) == "stopped":
        return 2
    message = f"The project's settings have a mistake, so nothing starts: {error}. Correct that line in {args.profile}"
    wake = wake_for_the_crew(message, False, events, memory_of(path, args.bot), datetime.now(timezone.utc))
    print(message)
    return 0 if wake else 1


def room_for(bot, profile, path, now):
    """What a free place is judged by, read only when a ticket waits its turn. Tickets are the Project Manager's."""
    def read():
        try:
            if (heavy_run.load() or 0) >= heavy_run.BUSY:
                return None, None       # no builder starts while the computer is too busy
            status = cc.parse_snapshot(reader.collect(profile, path, now))
            if status.builders_without_pr is None or status.open_prs is None \
                    or any(status.plan_usage_percent.get(agent) is None for agent in profile.builders()):
                return None, None
            return status, reader.read_dependencies(path.parent.parent)
        except (cc.PolicyError, reader.SourceError, OSError, ValueError, KeyError, TypeError, AttributeError):
            return None, None       # unknown, so nothing is said to be ready
    return read if bot == PM else None


def load_seen(path):
    try:
        seen = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return seen if isinstance(seen, dict) else {}


def stalled(args, profile, path, now):
    """The check before an automation. 0 wakes the bot."""
    memory = memory_of(path, args.bot)
    if not path.exists():
        print("The project has no ledger yet")
        return 1
    try:
        events = reader.read_ledger(path)
    except reader.SourceError as error:
        print(f"{error}. Run `python3 {ROOT}/scripts/ledger.py repair {path}`")
        return 0 if args.bot == PM else 1
    state = "stopped" if profile.paused else reader.crew_state(events)
    if state not in ("working", "wrapping_up"):
        if state is None:
            return state_lost(args, events, memory, now)
        print("The crew is stopped")
        return 1
    if args.problem:        # the Product Owner sets up each app, and hears about this once a day
        print(f"Nothing starts: {args.problem}")
        return 0 if args.bot == PO and wake_for_the_crew(args.problem, True, events, memory, now) else 1
    seen = load_seen(memory)
    if state == "wrapping_up":
        call = RollCall(events, None, None, profile, now)
        asked = max(i for i, e in enumerate(events) if e["event"] == "crew_state")
        parked = max((i for i, e in enumerate(events) if e["event"] == "wrapped_up"), default=-1)
        if args.bot == PO:
            quiet = parked > asked and (call.time(parked) is None or now - call.time(parked) >= LOOK_AGAIN)
            print("Everything is parked, but the crew isn't stopped yet. Run `crew_state.py set <ledger> stopped`, then "
                  "tell the owner it's safe to switch off" if quiet else "The crew is still wrapping up")
            return 0 if quiet else 1
        if parked > asked:
            print("Everything is parked")
            return 1
        since = call.time(asked)
        if since is None or now - since >= WRAP_UP_FOR:
            woken = reader.moment(seen.get("woken_to_park"))
            if woken and timedelta(0) <= now - woken < WAKE_AGAIN:
                print("Still wrapping up. The Project Manager was woken for it a moment ago")
                return 1
            reader.save(seen | {"woken_to_park": now.isoformat()}, memory)
            print("The crew has been wrapping up for 30 minutes. Park what is left, then record `wrapped_up`")
            return 0
    github, workers, problems = read_all(profile, path.parent.parent)
    if problems:
        print("Can't tell what is stuck: " + "; ".join(problems))
        return 1
    rows = roll_call(events, github, workers, profile, now, seen, room_for(args.bot, profile, path, now))
    if state == "wrapping_up":
        active = [row["id"] for row in rows if row["active"]]
        print(f"Still finishing: {', '.join(active)}" if active else
              "Nothing is active any more. Check that everything is saved, then record `wrapped_up`")
        return 1 if active else 0
    found = [row for row in rows if row["flagged"] and row["chaser"] == args.bot]
    reader.save(remember(rows, seen, now, crew_changes(events), [row["id"] for row in found]), memory)
    print("\n".join(describe(row, now) for row in found) or "Nothing is stuck")
    return 0 if found else 1


def listing(args, profile, path, now):
    events = reader.read_ledger(path)
    if args.problem:
        profile = replace(profile, paused=True)     # nothing starts until it's put right
    github, workers, problems = read_all(profile, path.parent.parent)
    rows = roll_call(events, github, workers, profile, now,
                     load_seen(memory_of(path, args.bot)) if args.bot else None,
                     room_for(args.bot, profile, path, now))
    state = "stopped" if profile.paused else reader.crew_state(events)
    left = [row for row in rows if not row["finished"] and args.bot in (None, row["chaser"])]
    closed = [row for row in rows if row["finished"] and not row["ticket"]]
    if args.json:
        print(json.dumps({"crew_state": state, "problems": [*problems, *filter(None, [args.problem])], "rows": [as_json(row) for row in left],
                          "finished": {row["idea"]: row["step"] for row in closed}}, ensure_ascii=False, indent=2))
        return 1 if problems else 0
    print(f"{profile.project}: the crew is {(state or 'in an unknown state').replace('_', ' ')}"
          + (f". Nothing starts: {args.problem}" if args.problem else ""))
    for row in left:
        print(describe(row, now))
    if not left:
        print("Nothing is unfinished" + (f" for {args.bot}" if args.bot else ""))
    if closed and not args.bot:
        print("Closed: " + ", ".join(f"{row['idea']} ({row['step']})" for row in closed))
    for problem in problems:
        print(f"Unknown: {problem}")
    return 1 if problems else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("profile")
    parser.add_argument("ledger", type=Path)
    parser.add_argument("--for", dest="bot", choices=(PO, PM), help="only what this bot chases")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--stalled", action="store_true", help="exit 0 when this bot has something to chase")
    args = parser.parse_args(argv)
    if args.stalled and not args.bot:
        parser.error("--stalled needs --for")
    try:
        try:
            profile, path = cc.load_profile(args.profile), args.ledger.expanduser().resolve()
        except cc.PolicyError as error:
            code = broken_settings(args, error) if args.stalled else 2
            if code != 2:
                return code
            raise
        args.problem = None if profile.paused else projects.linear_problem(args.profile, profile)
        return (stalled if args.stalled else listing)(args, profile, path, datetime.now(timezone.utc))
    except (cc.PolicyError, reader.SourceError, OSError) as error:
        print(f"roll_call.py: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
