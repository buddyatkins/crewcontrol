"""Turn readings into the picture the page draws. Pure: no clock, files or network.

Where each idea and ticket is, who has it and whether it's stuck comes from
scripts/roll_call.py, which also wakes the Project Manager, so the two can't
disagree. This only finds the words, adds what Orca shows of who is at work, and
puts it in the page's order.

- What needs the owner is an open card in the ledger, never a guess.
- A fact with no source is left out, never filled in.
- Nothing is called stale while the crew is stopped or a source is down.
- Work on hold is paused, never stale or stuck, until its hold runs out (scripts/hold.py).

Times in the picture are milliseconds, as browsers count them.
"""
from __future__ import annotations

import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import card  # noqa: E402
import crewcontrol as cc  # noqa: E402
import idea  # noqa: E402
import ledger  # noqa: E402
import roll_call  # noqa: E402
import snapshot  # noqa: E402
from crew_view import sources  # noqa: E402

BUILD, CHECK, REVIEW, MERGE = range(4)
KINDS = {"design": "Design", "plan": "Approve", "question": "Decide", "blocked": "Decide", "try": "Try it", "quick-fix": "Quick fix", "setup": "Set up",
         "incident": "Incident", "security": "Security"}
BOTS = {"owner": "ProductOwner", "design": "Designer", "plan": "Architect", "manage": "ProjectManager", "build": "Builder",
        "review": "Reviewer", "release": "Release", "watch": "Monitor"}
CREWS = {bot: crew for crew, bot in BOTS.items()}
SWITCHES = {"watch": "monitor", "owner": "manage"}         # the profile's own word for a crew, where it differs
QUIET = 10 * 60_000                     # no sign of life for this long: an early hint, which wakes nobody
ODD = "A line of the crew's record can't be used. The rest is shown"
MANY = 20                               # more odd lines than this, and something else is wrong
REFUSED = 30 * 60_000                   # how long a refused start is still worth showing

SAY = {
    "not_started": "Not started yet", "building": "Being built", "waiting_review": "Waiting for a reviewer",
    "in_review": "Being reviewed", "fixing": "Being fixed after review", "with_architect": "The Architect is deciding",
    "rebuilding": "Being redone", "passed": "Passed review", "merged_not_recorded": "Merged, not recorded yet",
    "check_github": "Checking what became of it", "merged": "Finished", "cancelled": "Cancelled",
    "designing": "Being designed", "planning": "Being planned", "plan_waiting": "The plan waits for approval",
    "ready_for_staging": "Built, not on staging yet", "on_staging": "On staging", "approved": "Approved, not live yet",
    "released": "Live, being watched", "announcing": "Live", "live": "Live", "finished": "Finished",
    "undone": "Undone, needs a fix", "merge_back": "Live, but the quick fix isn't in the next version yet",
    "next_milestone": "Live, more to come", "cancelling": "Being cancelled", "dropped": "Cancelled",
    "incident": "Something broke", "answered": "You answered, nothing followed yet",
}
WAITS = {       # the roll call's reasons that need other words here
    "the crew is in an unknown state": "Nobody knows if the crew should work", "see its tickets": None,
    "nothing is released while an incident is open": "Nothing goes live while something is broken",
    "releases are paused in the profile": "Releases are paused",
}
BACK_OUT = ("on_staging", "approved", "released", "undone", "ready_for_staging", "merged_not_recorded", "cancelling")


def ms(value):
    moment = value if isinstance(value, datetime) else snapshot.moment(value)
    return int(moment.timestamp() * 1000) if moment else None


def text(value):
    return value if isinstance(value, str) and value.strip() else None


def named(slug):
    words = slug.replace("-", " ").replace("_", " ").strip()
    return words[:1].upper() + words[1:]


# ---------------------------------------------------------------- features and their tickets


def features_of(designs, events):
    """Every design that has a doc, a plan or a ledger line, in the order the ledger first names them."""
    mains = getattr(ledger.Board(e for e in events if e["event"] == "tickets_created"), "mains", {})
    found = {d["slug"]: {**d, "tickets": [t for t in d["tickets"] if t["key"] not in mains], "documented": True}
             for d in designs}
    # Two plans can list one ticket, when one only says how the other's work is cut. It's drawn once: where it was created.
    created = {key: event.get("design") for event in events if event["event"] == "tickets_created"
               for key in (event.get("tickets") if isinstance(event.get("tickets"), list) else []) if text(key)}
    listed = {}
    for slug, feature in found.items():
        for t in feature["tickets"]:
            listed.setdefault(t["key"], []).append(slug)
    home = {key: created[key] if created.get(key) in slugs else slugs[0] for key, slugs in listed.items()}
    for slug, feature in found.items():
        feature["tickets"] = [t for t in feature["tickets"] if home[t["key"]] == slug]
    order = {}
    for event in events:
        for slug in event.get("designs") if isinstance(event.get("designs"), list) else []:
            if text(slug):
                found.setdefault(slug, {"slug": slug, "name": None, "tickets": [], "changed": 0})
        slug = text(event.get("design"))
        if not slug:
            continue
        if event["event"] == "idea_started" and slug not in found:      # an idea has a title before it has a doc
            found[slug] = {"slug": slug, "name": text(event.get("title")), "tickets": [], "changed": ms(event.get("ts")) or 0}
        order.setdefault(slug, len(order))
        feature = found.setdefault(slug, {"slug": slug, "name": None, "tickets": [], "changed": 0})
        keys = event.get("tickets") if event["event"] == "tickets_created" else [event.get("ticket")]
        for key in keys if isinstance(keys, list) else []:
            if text(key) and key not in mains and not any(t["key"] == key for f in found.values() for t in f["tickets"]):
                feature["tickets"].append({"key": key, "title": "", "after": []})
    names = set()
    for feature in found.values():
        name = feature["name"] or named(feature["slug"])
        feature["name"] = name if name not in names else f"{name} ({feature['slug']})"
        names.add(feature["name"])
    return dict(sorted(found.items(), key=lambda item: order.get(item[0], len(order))))


# ---------------------------------------------------------------- who is at work, as Orca shows it


READER = re.compile(r"review-(\d+)-(correctness|tests|security|maintainability|design)(?:-\d+)?", re.IGNORECASE)
JUDGE = re.compile(r"review-\d+-judge(?:-\d+)?", re.IGNORECASE)      # gives the verdict: the Reviewer's work, not a reader's
STARTING = 3 * 60_000           # ms in which a new reader's workspace may still be empty
SUBJECTS = ("correctness", "tests", "security", "maintainability", "design")
RESULT = re.compile(r"^\W*result\W+(fine|problem)\b\W*(.*)$", re.IGNORECASE | re.MULTILINE)


# Orca joins the lines of a message, so the report itself can follow on the same line
REPORT = re.compile(r"\s+(?:[-–—*#>`\d.]+\s*)*(?:blockers?|notes?|findings?)\b\W*\s[·|:\[(`]|\s+I(?:['’]ve| have| found| read| reviewed| checked)\b|\s[·|]\s|\s+[-–—*#>]*\*\*|\s\[|\s#", re.IGNORECASE)


def reader_of(workspace):
    """(pull request, subject) when one of the Reviewer's readers works here, or None. Its name says so."""
    for name in (workspace.get("displayName"), str(workspace.get("worktreeId")).split("/")[-1].split("::")[-1]):
        match = READER.fullmatch(name or "")
        if match:
            return int(match[1]), match[2].lower()
    return None


def judged_in(workspace):
    return any(JUDGE.fullmatch(name or "") for name in (
        workspace.get("displayName"), str(workspace.get("worktreeId")).split("/")[-1].split("::")[-1]))


def reading(subject, agents):
    """How far a reader is. Its last message starts with its result (bots/reviewer/readers.md)."""
    last = max(agents, key=lambda a: a.get("updatedAt") or a.get("stateStartedAt") or 0, default=None)
    state, says = "working", None
    if last and last.get("state") == "done":
        match = RESULT.search(last.get("lastAssistantMessage") or "")
        state = match[1].lower() if match else "done"
        if state == "problem":
            says = " ".join(REPORT.split(match[2], maxsplit=1)[0].replace("`", "").split()).rstrip(" .…*-–—")
            says = (says if len(says) <= 70 else says[:70].rsplit(" ", 1)[0] + "…") or None
    return {"subject": subject, "state": state, "says": says}


def mentions(said, name):
    """Does a text name this idea? One plain word, such as search, counts only where it's clearly a name."""
    if not text(name):
        return False
    name = re.escape(name.strip())
    if re.search(r"[\W_]", name.replace("\\", "")):
        return bool(re.search(rf"(?<!\w){name}(?!\w)", said, re.IGNORECASE))
    return bool(re.search(rf"(?:^|feature/|[`\"'“‘(]|: ){name}(?:$|[`\"'”’):])", said, re.IGNORECASE | re.MULTILINE))


class Calls(roll_call.RollCall):
    """The roll call itself, made quicker: it looks through the whole ledger for each ticket."""

    def __init__(self, *readings):
        super().__init__(*readings)
        self.kept, self.near, self.by_ticket, self.shared = {}, None, {}, []
        for line, event in enumerate(self.events):
            if event["event"] in ledger.ASIDE:
                continue
            key = event.get("ticket")
            # A line that names another ticket can't be this one's, unless it's one of these.
            alone = isinstance(key, str) and not event.get("card") and event["event"] not in ("dropped", "tickets_created")
            (self.by_ticket.setdefault(key, []) if alone else self.shared).append((line, event))

    def lines(self, wanted):
        return super().lines(wanted) if self.near is None else [(i, e) for i, e in self.near if wanted(e)]

    def ticket_lines(self, key):
        if key not in self.kept:
            self.near = sorted(self.shared + self.by_ticket.get(key, []), key=lambda entry: entry[0])
            try:
                self.kept[key] = super().ticket_lines(key)
            finally:
                self.near = None
        return self.kept[key]


class Crew:
    """The bots' chats and the builders' workspaces. known: is that reading fresh enough to go by?"""

    def __init__(self, orca, known, now):
        self.known, self.now = known, now
        self.chats = {crew: list(agents) for crew, agents in ((orca or {}).get("bots") or {}).items()}
        self.bots = set(self.chats)
        self.on = {}            # ticket -> the agents in its workspace
        self.alone, self.here = True, lambda said: False      # the only app here? and does a text name this app?

    def alive(self, agents):
        """The latest sign of life, or None."""
        return max((a.get("updatedAt") or a.get("stateStartedAt") or 0 for a in agents), default=0) or None

    def busy(self, agents):
        return [a for a in agents if a.get("state") == "working" and self.now - (self.alive([a]) or self.now) <= QUIET]

    def since(self, agents):
        return min((a["stateStartedAt"] for a in agents if a.get("stateStartedAt")), default=None)

    def said(self, agent):
        return f"{(agent.get('activity') or {}).get('title') or ''}\n{agent.get('prompt') or ''}"

    def ours(self, agent):
        """Is it surely about this app? The bots work for every app on this Mac."""
        return any(agent is one for agents in self.on.values() for one in agents) or self.here(self.said(agent))

    def placed(self, crew):
        chats = self.chats.get(crew, [])
        return chats if self.alone else [a for a in chats if self.ours(a)]

    def elsewhere(self, crew):
        """Is it busy in a chat that could be about another app?"""
        return not self.alone and any(not self.ours(a) for a in self.busy(self.chats.get(crew, [])))

    def names(self, agent, row):
        said = self.said(agent)
        if not row["ticket"] and not self.alone:
            return any(mentions(said, name) for name in (row["idea"], row["title"]))
        if not row["ticket"]:
            return any(name and name.lower() in said.lower() for name in (row["idea"], row["title"]))
        return bool(roll_call.names_ticket(said, row["ticket"])) or bool(row["pr"]) and bool(
            re.search(rf"(?:#|\bpull request |\bpr )#?{row['pr']}(?!\d)", said, re.IGNORECASE))

    def on_it(self, row, crew, only):
        """The agents that could be on it, and whether it's certain. One chat can hold several tickets,
        and then nobody can tell which one it's on. only: it's all this crew has."""
        if crew == "build" and self.on.get(row["ticket"]):
            return self.on[row["ticket"]], True
        chats = self.placed(crew)
        named = [a for a in chats if self.names(a, row)]
        if self.busy(named):
            return named, True
        return (chats, only) if self.busy(chats) else (self.chats.get(crew, []), False)


def read_before(workspace, memory, now):
    """How far a reader was when Orca still showed it: soon after it's done, Orca drops it and keeps only its workspace.
    `memory` holds what it said. Never seen, and not new any more: it's finished, but nobody knows how it went."""
    subject, agents = reader_of(workspace)[1], workspace.get("agents") or []
    name = f"read:{workspace.get('worktreeId')}:{workspace.get('createdAt')}"
    if agents:
        memory[name] = reading(subject, agents)
    elif name not in memory or memory[name]["state"] == "working":
        young = now - (workspace.get("createdAt") or 0) < STARTING
        return name, {"subject": subject, "state": "working" if young else "done", "says": None}
    return name, memory[name]


# ---------------------------------------------------------------- what each robot runs on

ROLES = {"owner": "product_owner", "design": "designer", "plan": "architect", "manage": "project_manager", "build": "builder",
         "review": "reviewer", "release": "release", "watch": "monitor"}
STRENGTH = {"low": 0, "medium": 1}      # every other effort and level is 2: the robot holds its best tool
VERSION = re.compile(r"-(\d+)-(\d+)$")


def in_words(model):
    """Claude Opus 5.6, medium effort"""
    name = VERSION.sub(r" \1.\2", model.name).removeprefix("claude-").replace("-", " ")
    name = f"Claude {name[:1].upper()}{name[1:]}" if model.agent == "claude" else f"ChatGPT ({model.name})"
    return f"{name}, {model.effort} effort"


def runs(model, level=None):
    """What the page shows of a model: how good the robot's tool is, whose mark it wears, and the words. A bot goes by
    its effort. A ticket's builder and Reviewer go by the ticket's level (D-091), because that also picks the model."""
    return {"level": STRENGTH.get(level or model.effort, 2), "ai": model.agent,
            "says": in_words(model) + (f". Level: {'highest' if level == 'stuck' else level}" if level else "")}


def builds_with(profile, events, key, level, needs):
    """The model of a ticket's builder. A ticket without Xcode can be Codex's (D-101). Once it started, the ledger decides."""
    model = profile.model_for(cc.WORKER, level)
    said = next((agent for agent in list(ledger.coding_history(events).get(key, ()))[-1:] if agent), None)
    agent = said or ("codex" if profile.codex_without_xcode and needs is False else model.agent)
    if agent == model.agent:
        return model
    return cc.parse_model(cc.CODEX_WORKERS[level] if agent == "codex" else cc.DEFAULT_LEVELS[level][cc.WORKER], cc.WORKER)


def reviews_with(profile, events, key, level, pr):
    """The model of a ticket's judge. Claude checks what Codex wrote, unless this round began with Codex (D-102)."""
    model = profile.model_for(cc.JUDGE, level)
    split = any(e["event"] == "ticket_started" and e.get("ticket") == key and e.get("provider") == "codex"
                and e.get("codex_without_xcode") is True for e in events)
    if not split:
        return model
    checker = ledger.codex_checker(events, key)
    if pr and checker and ledger.round_provider(events, pr["number"], pr["head_sha"]) == "codex":
        return cc.Model("codex", checker, "high")
    return cc.claude_check(cc.JUDGE, level) if model.agent == "codex" else model


# ---------------------------------------------------------------- the whole picture


def build(readings, profile, now, midnight, memory=None):
    """The picture, and where each ticket's builder is: (dict, {ticket: workspace id}).

    readings: ledger, designs, github, orca, linear, spend (None when never read), health:
    {source: {"ok", "at", "why"}}, and alone: is this the only app on this Mac? memory: when
    something without a time of its own was first seen; pass the same dict each time.

    A line that can be read but not used is left out and reported, so it can't blank the page."""
    memory = {} if memory is None else memory
    odd = memory.pop(ODD, set())
    written = readings.get("ledger")
    lines = list(written or [])

    def attempt(count, remembered):
        ledger_ = sources.Lines(sources.unusable(e) if repr(e) in odd else e for e in lines[:count])
        ledger_.problem = getattr(written, "problem", None) or (ODD if any(repr(e) in odd for e in lines) else None)
        return draw({**readings, "ledger": None if written is None else ledger_}, profile, now, midnight, remembered)

    def fails(count):
        try:
            attempt(count, dict(memory))
        except Exception:       # noqa: BLE001  whatever it is, the search below finds the line
            return True
        return False

    while True:
        try:
            found = attempt(len(lines), memory)
            break
        except Exception:       # noqa: BLE001
            if len(odd) >= MANY or fails(0):
                raise           # it isn't the ledger
            good, bad = 0, len(lines)
            while bad - good > 1:
                middle = (good + bad) // 2
                good, bad = (good, middle) if fails(middle) else (middle, bad)
            if repr(lines[bad - 1]) in odd:
                raise
            odd.add(repr(lines[bad - 1]))
    if odd:
        memory[ODD] = odd
    return found


def draw(readings, profile, now, midnight, memory):
    used = set()

    def seen(name):
        used.add(name)
        return memory.setdefault(name, now)

    def recall(workspace):
        name, was = read_before(workspace, memory, now)
        used.add(name)
        return was

    problem = getattr(readings.get("ledger"), "problem", None)
    events = [e for e in readings.get("ledger") or [] if isinstance(e.get("event"), str)]
    github, orca, health = readings.get("github"), readings.get("orca"), readings.get("health") or {}
    linear = {issue["key"]: issue for issue in readings.get("linear") or []}
    branches, hosted = profile.branches, "production" in profile.environments

    def fine(source):
        return health.get(source, {}).get("ok", True)

    # The roll call: one row for each idea and ticket the ledger knows
    workers = (orca or {}).get("workers")
    moment = datetime.fromtimestamp(now / 1000, timezone.utc)
    call = Calls(events, github, workers, profile, moment)
    rows, board = [row for row in call.rows() if row["step"] != "hold"], call.board     # a late hold is no work of its own
    holds = {h.id: h for h in call.holds}
    mains = getattr(board, "mains", {})
    by_ticket = {row["ticket"]: row for row in rows if row["ticket"]}
    main, quick = {}, {}        # slug -> its own row, and its quick fix's when there's something else too
    for row in rows:
        if not row["ticket"] and "incident" not in row:
            (quick if row.get("fix") and row["idea"] in main else main)[row["idea"]] = row
    state = call.state if readings.get("ledger") is not None or fine("the ledger") else None
    crew = Crew(orca, orca is not None and fine("Orca"), now)
    judged = state == "working" and not problem and crew.known and workers is not None \
        and (not profile.repository or github is not None) and all(map(fine, ("GitHub", "the ledger")))

    features = {slug: f for slug, f in features_of(readings.get("designs") or [], events).items()
                if f.get("documented") or f["tickets"] or slug in call.ideas}
    owner = {t["key"]: slug for slug, f in features.items() for t in f["tickets"]}

    # Pull requests, and the ticket each belongs to
    pr_design = {snapshot.whole(e.get("pr")): e["design"] for e in events
                 if text(e.get("design")) and e["event"] != "released"}
    opened, attempts, by_number = dict(call.open_prs), {}, dict(board.owner)
    by_number |= {pr["number"]: key for key, pr in opened.items()}
    known = [*owner, *(key for key in board.tickets if key not in owner)]
    merged_prs = None if github is None else call.into_staging

    def ticket_of(pr):
        head = pr["head_branch"]
        if {pr.get("base"), head} == {branches.production, branches.staging} \
                or pr.get("base") == branches.staging and branches.is_feature(head) \
                or snapshot.titled_take_out(pr, events, branches):
            return None         # a whole feature, a release or a take-out, not a ticket
        key = by_number.get(pr["number"]) or snapshot.find_ticket([head], known, pr["title"], pr.get("body")) \
            or f"#{pr['number']}"
        return None if key in mains else key

    for pr in sorted((github or {}).get("prs", ()), key=lambda pr: pr["number"]):
        key = ticket_of(pr)
        if not key:
            continue
        by_number[pr["number"]] = key
        attempts[key] = attempts.get(key, 0) + (pr["failed_versions"] or 0)
        if pr["open"] and key not in board.tickets:
            opened[key] = pr
            slug = snapshot.branch_design(branches, pr["base"], pr["head_branch"]) or pr_design.get(pr["number"])
            if key not in owner and slug in features:
                owner[key] = slug
                features[slug]["tickets"].append({"key": key, "title": "", "after": []})

    pr_titles = {}
    for pr in [*(merged_prs or ()), *(github or {}).get("prs", ())]:
        tidy = snapshot.TITLE_KEY.sub("", pr["title"], count=1).lstrip(" :-–—")
        pr_titles[by_number.get(pr["number"]) or ticket_of({"base": branches.staging, **pr})] = tidy

    # What's finished, and when. Linear is a copy, so it's asked only about tickets the ledger doesn't know.
    done = {key: None for key, issue in linear.items() if issue["state"] == "completed" and key not in board.tickets}
    done |= {key: None for key, t in board.tickets.items() if t["state"] == "merged"}
    merges = []
    for event in events:
        if event["event"] in ("merged", "ticket_done"):
            key, number = text(event.get("ticket")), snapshot.whole(event.get("pr"))
            key = key or by_number.get(number)
            if key and key not in mains:
                if key in done or key not in board.tickets:
                    done[key] = ms(event.get("ts"))
                if event["event"] == "merged":
                    merges.append((key, number, ms(event.get("ts"))))
    for pr in merged_prs or ():
        key = ticket_of({**pr, "base": branches.staging})
        if key in owner and key not in board.tickets:
            done[key] = done.get(key) or ms(pr["merged_at"])
    gone = {key for key, issue in linear.items() if issue["state"] == "canceled" and key not in board.tickets}
    gone |= {key for key, t in board.tickets.items() if t["state"] == "cancelled"}
    gone -= set(opened)
    done = {key: at for key, at in done.items() if key not in opened}

    # Who is building what
    places, active, moved, readers = {}, set(), {}, {}
    for workspace in (orca or {}).get("workspaces", ()):
        if workspace.get("isArchived"):
            continue
        agents = workspace.get("agents") or []
        reads = reader_of(workspace)
        if reads:
            crew.chats.setdefault("review", []).extend(agents)
            number, subject = reads
            old = readers.setdefault(number, {}).get(subject)
            if old is None or (old.get("createdAt") or 0) < (workspace.get("createdAt") or 0):
                readers[number][subject] = workspace
            continue
        if judged_in(workspace):
            crew.chats.setdefault("review", []).extend(agents)
            continue
        if workspace.get("bot") not in snapshot.BUILDER_BOTS:
            crew.chats.setdefault(CREWS.get(workspace["bot"], ""), []).extend(agents)
            continue
        branch = (workspace.get("branch") or "").removeprefix("refs/heads/")
        number = (workspace.get("linkedPR") or {}).get("number")
        key = workspace.get("linkedLinearIssue") or by_number.get(number) \
            or next((k for k, pr in opened.items() if pr["head_branch"] == branch), None) \
            or snapshot.find_ticket([branch, workspace.get("displayName"),
                                     str(workspace.get("worktreeId")).split("/")[-1]], known)
        if not key or key in mains:
            continue
        crew.on.setdefault(key, []).extend(agents)
        crew.chats.setdefault("build", []).extend(agents)
        at_work = any(workspace.get("worktreeId") == b.get("worktreeId") for b in orca.get("building") or ()) \
            or any(agent.get("state") == "working" for agent in agents)
        if at_work or key not in places or key not in active \
                and (workspace.get("lastActivityAt") or 0) > (moved.get(key) or 0):
            places[key] = workspace.get("worktreeId")
            moved[key] = workspace.get("createdAt") if at_work else \
                workspace.get("lastActivityAt") or workspace.get("createdAt")
        if at_work:
            active.add(key)

    # The bots work for every app on this Mac, so a chat may be about another one
    crew.alone = readings.get("alone") is not False
    folder = (orca or {}).get("folder") or ""
    app = [name for name in (folder, profile.repository, *(pr["head_branch"] for pr in (github or {}).get("prs", ()))) if name]
    app += [e["branch"] for e in events if text(e.get("branch"))]
    app = {name for name in app if name not in (branches.production, branches.staging) and re.search(r"[\W_]", name)}
    app |= {name for name in (Path(folder).name, (profile.repository or "").split("/")[-1]) if re.search(r"[\W_]", name)}
    called = {name for slug, f in features.items() for name in (slug, f["name"])} \
        | {i.title for i in call.ideas.values() if text(i.title)}

    def here(said):
        """Does it name this app? Every app has a pull request #7, so a number needs no other app's ticket beside it."""
        if re.search(rf"(?<!\w){re.escape(profile.project)}(?!\w)", said) \
                or any(mentions(said, name) for name in (*app, *called)):
            return True
        keys = {key.upper() for key in re.findall(rf"\b{snapshot.ANY_CASE}\b", said)}
        if keys & {key.upper() for key in known}:
            return True
        numbers = {int(n) for n in re.findall(r"(?:#|\bpull request |\bpr )#?(\d{1,9})\b", said, re.IGNORECASE)}
        return bool(numbers & set(by_number)) and not re.search(rf"\b{snapshot.KEY}\b", said)

    seen_before = {}

    def remembered(said):
        if said not in seen_before:
            seen_before[said] = here(said)
        return seen_before[said]

    crew.here = remembered

    # Work the ledger doesn't know gets a row by the same rules. Nobody chases it, so it's never stale.
    extra = {}
    for key in dict.fromkeys([*opened, *(k for k in places if k in owner or k in active)]):
        ticket = board.tickets.get(key)
        if key in by_ticket or key in done or key in gone or ticket and ticket["design"] in call.ideas:
            continue
        slug = owner.get(key) or ""
        board.tickets.setdefault(key, board.new(slug))
        if key in opened:
            call.open_prs[key] = opened[key]
        row = call.ticket(call.ideas.get(slug) or roll_call.Idea(slug), key)
        if row["step"] == "not_started":
            row |= {"step": "building", "holder": "Builder"}
        call.put_on_hold(row)
        call.judge(row)
        row |= {"stalled": False, "since": row["since"] if call.ticket_lines(key) else None}
        extra[key] = by_ticket[key] = row
    unplanned = [key for key in extra if key not in owner]

    # The words
    plans = {t["key"]: t for f in features.values() for t in f["tickets"]}

    def title_of(key):
        return plans.get(key, {}).get("title") or linear.get(key, {}).get("title") or pr_titles.get(key) or key

    def why(reason):
        """The roll call's reason to wait, for the owner to read."""
        if reason in (None, *WAITS):
            return WAITS.get(reason)
        for name, words in (*((key, title_of(key)) for key in re.findall(rf"\b{snapshot.KEY}\b", reason)),
                            *((slug, features[slug]["name"]) for slug in features if reason.startswith(slug + " "))):
            reason = reason.replace(name, words)
        reason = reason.replace("waiting for the owner:", "waiting for you:").replace("the owner", "you")
        return reason[:1].upper() + reason[1:]

    def crew_of(row):
        return "you" if row["holder"] == roll_call.OWNER else CREWS.get(row["holder"])

    def said(row):
        step = row["step"]
        words = SAY.get(step) or str(step).replace("_", " ").strip().capitalize() or "Not known"
        idea_ = call.ideas.get(row["idea"])
        if row["ticket"] or idea_ is None:
            return words
        if step == "next_milestone" and not hosted:
            return "Finished, more to come"
        if step == "released" and not hosted:
            return "Finished, being watched"
        if step == "building" and row.get("fix"):
            return "Its quick fix is being built"
        if step == "building" and not parts[row["idea"]]:
            return "Approved, needs its tickets"
        if step == "building" and not any(k in done or by_ticket.get(k, {}).get("step") not in
                                                                (None, "not_started") for k in parts[row["idea"]]):
            return "Approved, not started yet"
        if step == "merged_not_recorded" and row["holder"] == "ProjectManager":
            return "On staging, not recorded yet"
        return "Going live" if row["idea"] in going and row is going[row["idea"]] else words

    # A release has really started once something was merged into the live branch after the thumbs-up.
    parts = {slug: [t["key"] for t in f["tickets"] if t["key"] not in gone] for slug, f in features.items()}
    going = {}
    for row in (*main.values(), *quick.values()):
        began = call.ideas[row["idea"]].entered
        if row["step"] == "approved" and (row.get("fix") or any(
                e["event"] == "merged" and e.get("into") == branches.production and e.get("design") == row["idea"]
                for e in events[began + 1:])) \
                or row["step"] == "merged_not_recorded" and row["holder"] == "Release" and not row.get("fix"):
            going[row["idea"]] = row

    # Who holds what, and is it moving?
    whole = {row["idea"] for row in main.values() if row["step"] == "building" and any(
        r["idea"] == row["idea"] and r["step"] not in ledger.CLOSED for r in by_ticket.values())}

    def grouped(row):
        """An idea that is judged by its tickets."""
        return not row["ticket"] and row["step"] == "building" and row["idea"] in whole

    active_rows = [row for row in (*rows, *extra.values()) if not row["finished"] and not grouped(row)]
    held = {}
    for row in active_rows:
        if row["wait"] is None:
            held.setdefault(crew_of(row), []).append(row)

    def blocked_by(row):
        if row["step"] != "not_started":
            return None
        first = [k for k in plans.get(row["ticket"], {}).get("after", ()) if k in plans and k not in done and k not in gone]
        return f"Comes after {title_of(first[0])}" if first else None

    def checking(row):
        pr = opened.get(row["ticket"])
        return bool(pr) and pr["checks"] == "pending" and row["step"] == "waiting_review" and row["holder"] != "Reviewer"

    def health_of(row):
        """How it's going, since when, and why it waits."""
        if row["finished"]:
            return None, None, None
        if row["stalled"]:
            if not judged:
                return None, None, None
            began = row["asked"] + roll_call.OWNER_FOR if row["asked"] else row["last"] and row["last"] + (
                roll_call.LIVE_FOR if row["running"] else row["patience"])
            return "stale", min(ms(began) or ms(row["since"]) or now, now), None
        mine, wait = crew_of(row), why(row["wait"])
        agents, certain = crew.on_it(row, mine, not row["hold"] and len(held.get(mine, ())) == 1)
        if crew.known and (wait is None or row["hold"] or str(row["wait"]).startswith("the crew is ")):
            at_work = crew.busy(agents)
            if at_work and certain:
                return "working", crew.since(at_work), None
            worker = row["worker"]
            if not agents and worker and worker["liveness"] == "live" and worker["working"]:
                return "working", ms(row["since"]), None
        if row["hold"]:
            return "paused", ms(holds[row["hold"]].start), holds[row["hold"]].reason
        wait = wait or blocked_by(row) or ("Its checks are running" if checking(row) else None)
        if wait:
            return "waiting", ms(row["asked"]), wait
        if crew.known and state == "working" and mine and row["step"] != "released" \
                and not crew.busy(agents) and (crew.on.get(row["ticket"]) or not crew.elsewhere(mine)):
            last = max(crew.alive(agents) or 0, ms(row["last"]) or 0 if row["ticket"] not in extra else 0,
                       (moved.get(row["ticket"]) or 0) if mine == "build" else 0)
            if last and now - last > QUIET:
                return "quiet", last, None
        return None, None, None

    healths = {row["id"]: health_of(row) for row in active_rows}

    def facts(row):
        how, since, wait = healths.get(row["id"], (None, None, None))
        return {"step": row["step"], "say": said(row), "holder": crew_of(row), "health": how, "healthSince": since,
                "wait": wait, "late": how == "paused" and late(row["hold"])}

    def late(name):
        """Is this pause taking longer than planned?"""
        return holds[name].overdue(moment)

    # Tickets under way
    live = []
    rated, started_for, needs = snapshot.ratings(events), snapshot.worker_levels(events), ledger.seat_needs(events)

    def under_way(key, row):
        """Where an open ticket stands on the line. The step is the roll call's."""
        step, pr = row.get("after") or row["step"], opened.get(key)
        lines = [e for _, e in call.ticket_lines(key)]
        mine = [{**e, "ticket": key} for e in lines if e["event"] in ("verdict", "architect_call")]
        failures, called = ledger.failed_versions(mine, key), [e for e in mine if e["event"] == "architect_call"]
        used = ledger.rounds_used(mine, key, profile)
        cf, checks = attempts.get(key, 0), pr and pr["checks"]
        fresh = step == "rebuilding" or bool(called)
        entry = {"back": len(failures) + cf, "cf": cf, "fix": False, "architect": False, "fresh": fresh, "stuck": None,
                 "helper": None, "held": None, "note": None, "src": REVIEW if failures or not cf else CHECK}
        ours = row["holder"] in ("Builder", "Release")
        if step == "building":
            entry["stage"] = BUILD
        elif step in ("fixing", "rebuilding"):
            entry |= {"stage": BUILD, "fix": pr is not None}
        elif step == "with_architect":
            entry |= {"stage": BUILD} | ({"held": "The last try failed"} if row.get("for_owner") else {"architect": True})
        elif step == "waiting_review" and checks == "failing" and ours:
            entry |= {"stage": BUILD, "fix": True, "src": CHECK}
        elif step == "waiting_review" and checks == "pending" and ours:
            entry["stage"] = CHECK
        elif step in ("waiting_review", "in_review"):
            again = any(e["event"] == "review_requested" and e.get("retest") is True for e in lines[-1:])
            entry |= {"stage": REVIEW, "note": None if step == "in_review" else
                      "Waiting for a retest" if again else "Waiting for a reviewer"}
        elif step in ("passed", "merged_not_recorded", "check_github"):
            entry["stage"] = MERGE
        else:
            entry["stage"] = REVIEW if pr else BUILD
        if step == "passed" and pr:
            tested = next((snapshot.full_sha(e.get("base_sha")) for e in reversed(lines)
                           if e["event"] in ("verdict", "retested")
                           and snapshot.full_sha(e.get("head")) == pr["head_sha"]), None)
            if tested and pr["base_sha"] and tested != pr["base_sha"]:
                entry["note"] = "Needs a retest with newer work"
        pushed = pr and (ms(pr.get("pushed_at")) or ms(pr.get("opened_at")))
        since = max(ms(row["since"]) or 0, pushed or 0) or (moved.get(key) if pr is None else None)
        entry["since"] = since or seen("since:" + key + str(entry["stage"]))
        entry |= facts(row)
        if row["step"] == "waiting_review":
            entry["say"] = {BUILD: "Checks failed, being fixed", CHECK: "Checks running"}.get(entry["stage"], entry["note"])
        if entry["stage"] == BUILD and row["step"] == "with_architect" and row.get("for_owner"):
            entry["say"] = "The last try failed"
        if pr and pr.get("conflict") and entry["stage"] != BUILD and entry["health"] != "paused":
            entry |= {"stuck": "Merge conflict", "since": seen("conflict:" + key),
                      "helper": "Builder fixing" if key in active else None}
        elif entry["health"] == "stale" and entry["stage"] == BUILD and row["holder"] == "Builder" \
                and (row["worker"] is None or row["worker"]["liveness"] == "exited"):
            entry["stuck"] = "No builder on it"
        number = row["pr"] or pr and pr["number"]
        entry["readers"] = []
        if entry["stage"] == REVIEW and crew.known:
            judged_at = max((ms(e.get("ts")) or 0 for e in lines if e["event"] == "verdict"), default=0)     # an earlier round's
            here_now = readers.get(number, {})
            entry["readers"] = [recall(here_now[subject]) for subject in SUBJECTS
                                if subject in here_now and (here_now[subject].get("createdAt") or now) > judged_at]
        url = f"https://github.com/{profile.repository}/pull/{number}" if number and profile.repository else None
        marks = board.tickets[key]
        stands = cc.Ticket(review_rounds=used, ci_attempts=cf, architect_call_recorded=bool(called),
                           quick_fix=bool(marks["quick_fix"]), rating=rated.get(key))
        level = cc.level_of(stands)
        entry["round"] = used + 1 if profile.step_up else None      # None: one more than its failed reviews
        # What its builder was started with, also when the ticket has moved up since.
        building = started_for.get(key, cc.worker_level_of(profile, stands))
        entry["runs"] = {"build": runs(builds_with(profile, events, key, building, needs.get(key)), building),
                         "review": runs(reviews_with(profile, events, key, level, pr), level)}
        return entry | {"id": key, "pr": url, "place": key in places,
                        "kind": "quick" if marks["quick_fix"] else "setup" if marks["setup"] else "ticket"}

    for key in dict.fromkeys([*owner, *by_ticket]):
        row = by_ticket.get(key)
        if row and row["step"] not in ledger.CLOSED and (row.get("after") or row["step"]) != "not_started":
            live.append(under_way(key, row))
            if key not in owner and key not in unplanned:
                unplanned.append(key)

    # The features themselves
    approved = {e.get("design") for e in events if e["event"] == "g2_approved"} \
        | {slug for slug, i in call.ideas.items() if i.may_build}
    designs = snapshot.design_states(events)
    moving = {t["id"] for t in live}

    histories = ledger.coding_history(events)
    checks = {}
    for event in events:
        if (event["event"] in ("review_started", "verdict") and event.get("provider") in cc.AGENTS
                and isinstance(event.get("ticket"), str)):
            checks.setdefault(event["ticket"], {})[event["provider"]] = None

    def ticket(row, slug):
        key, why_held = row["key"], None
        if slug is not None and key not in done and key not in moving:
            idea_ = call.ideas.get(slug)
            if slug in main and main[slug]["step"] == "cancelling" and key not in by_ticket:
                why_held = "Being cancelled"
            elif key in idea_.unapproved if idea_ and key in board.tickets else \
                    slug not in approved and features[slug].get("documented"):
                why_held = "Plan not approved yet"
            elif key in by_ticket and by_ticket[key]["hold"]:
                why_held = f"Paused: {holds[by_ticket[key]['hold']].reason}"
        agents = dict.fromkeys(agent for agent in histories.get(key, ()) if agent)
        providers = " + ".join(cc.PROVIDER_NAMES[agent] for agent in agents)
        checked = " + ".join(cc.PROVIDER_NAMES[agent] for agent in checks.get(key, {}))
        return {"id": key, "title": title_of(key), "codedBy": providers, "checkedBy": checked, "done": key in done, "at": done.get(key),
                "after": [k for k in row["after"] if k not in gone and k not in mains and k != key],
                "url": linear.get(key, {}).get("url"), "held": why_held}

    def cleared(slug):
        """When its last release came through its watch, or None while it isn't live."""
        idea_ = call.ideas.get(slug)
        if idea_ is None or not hosted or main[slug]["step"] in BACK_OUT or designs.get(slug, {}).get("undone"):
            return None
        shipped = idea_.release if idea_.release is not None else idea_.fix_release if idea_.fix_release >= 0 else None
        if shipped is None or main[slug]["step"] == "merge_back" and not idea_.clear:
            return None
        return next((ms(call.time(i)) for i, e in enumerate(events) if i > shipped and e["event"] == "all_clear"), None)

    def rolled_up(slug):
        """An idea being built goes as well as its tickets do."""
        mine = [healths[row["id"]] for row in active_rows if row["ticket"] and row["idea"] == slug]
        for how in ("working", "stale", "quiet", "paused", "waiting"):
            found = [entry for entry in mine if entry[0] == how]
            if found:
                return min(found, key=lambda entry: entry[1] or now)
        return None, None, None

    drawn, live_at = [], {}
    for slug, feature in features.items():
        row, idea_ = main.get(slug), call.ideas.get(slug)
        tickets = [ticket(t, slug) for t in feature["tickets"] if t["key"] not in gone]
        if row and row["step"] == "dropped" and not any(t["id"] in moving for t in tickets):
            continue            # nothing of it is left to show
        built = bool(tickets) and all(t["done"] for t in tickets)
        live_at[slug] = cleared(slug)
        bugs = [e["event"] for e in events if e.get("design") == slug and e["event"] in ("g1_approved", "bug_accepted")]
        entry = {"name": feature["name"], "slug": slug, "tickets": tickets, "open": not tickets,
                 "live": bool(live_at[slug]), "at": live_at[slug],
                 "back": bool(live_at[slug]) and not built and bool(tickets) and not (idea_ and idea_.more),
                 "step": None, "say": "Not recorded yet", "holder": None, "health": None, "healthSince": None, "wait": None,
                 "late": False, "kind": "bug" if bugs[-1:] == ["bug_accepted"] or idea_ and idea_.phase is None and idea_.fix else "idea",
                 "cancelling": bool(row) and row["step"] == "cancelling", "more": bool(idea_ and idea_.more),
                 "undone": bool(row) and row["step"] == "undone" or designs.get(slug, {}).get("undone") is True}
        if row:
            entry |= facts(row)
            if row["step"] == "finished":
                entry["at"] = ms(row["since"])
            if grouped(row):
                entry |= dict(zip(("health", "healthSince", "wait"), rolled_up(slug)))
                entry["late"] = entry["health"] == "paused" and any(
                    r["hold"] and r["idea"] == slug and late(r["hold"]) for r in by_ticket.values())
        drawn.append(entry)
    if unplanned:
        drawn.append({"name": "Upkeep", "slug": "", "upkeep": True, "open": False, "live": False, "at": None,
                      "back": False, "tickets": [ticket({"key": k, "title": "", "after": []}, None) for k in unplanned],
                      "step": None, "say": "Upkeep", "holder": None, "health": None, "healthSince": None, "wait": None,
                      "late": False, "kind": "idea", "cancelling": False, "undone": False, "more": False})
    names = {f["slug"]: f["name"] for f in drawn}

    # The release line holds one feature. The rest wait for the place.
    broken = {}
    for event in events:
        if event["event"] == "incident_opened" and event.get("env") == "production" and event.get("severity") != "P2":
            broken[event.get("incident")] = event
        elif event["event"] == "incident_closed":
            broken.pop(event.get("incident"), None)
    trying = {c.get("design"): ms(c.get("ts")) for c in call.open_cards if c.get("kind") == "try"}
    moving_out = []     # (which goes first, since, slug, place on the line, row)
    for row in (*quick.values(), *main.values()):
        slug, step, since = row["idea"], row["step"], ms(row["since"])
        step = row.get("after") or step
        if slug not in names:
            continue
        if step == "undone":
            moving_out.append((0, since or 0, slug, 3, row))
        elif step == "on_staging":
            moving_out.append((3, trying[slug] or 0, slug, 1, row) if slug in trying else (4, since or 0, slug, 0, row))
        elif not hosted:
            continue            # it ends at Finished
        elif step == "released" or step == "merge_back" and not call.ideas[slug].clear:
            moving_out.append((1, since or 0, slug, 3, row))
        elif step == "approved" or slug in going and row is going[slug]:
            moving_out.append((2, since or 0, slug, 2, row))
    moving_out.sort(key=lambda entry: entry[:3])
    built = sorted((ms(row["since"]) or 0, slug) for slug, row in main.items() if slug in names and (
        row["step"] == "ready_for_staging" or row["step"] == "merged_not_recorded" and row["holder"] == "ProjectManager"))
    queue = list(dict.fromkeys(names[slug] for slug in (*(entry[2] for entry in moving_out[1:]), *(s for _, s in built))
                               if slug != (moving_out[0][2] if moving_out else None)))
    release = None
    if moving_out:
        _, since, slug, place, row = moving_out[0]
        undoing = "done" if place == 3 and "undone" in (row["step"], row.get("after")) else \
            "now" if broken and place == 3 else None
        release = {"feature": names[slug], "since": since or None, "queue": queue, "undoing": undoing, "step": place,
                   "proven": place == 3 or slug in going, **{k: v for k, v in facts(row).items() if k != "step"}}
        if place == 1 or undoing == "now":
            release["say"] = "On staging, for you to try" if place == 1 else "Something broke"
    newest = max(((at, slug) for slug, at in live_at.items() if at), default=None)

    # What needs the owner
    everything = {t["id"]: t for f in drawn for t in f["tickets"]}
    follows = {}
    for t in everything.values():
        for before in t["after"]:
            follows.setdefault(before, []).append(t["id"])

    def behind(key):
        found, todo = set(), [key]
        while todo:
            for other in follows.get(todo.pop(), ()):
                if other not in found and not everything[other]["done"]:
                    found.add(other)
                    todo.append(other)
        return found

    settles = {"plan": "g2_approved", "try": "g3_approved", "quick-fix": "hotfix_approved"}
    decisions = []
    for sent in card.open_cards(events):
        kind, slug, key = sent.get("kind"), text(sent.get("design")), text(sent.get("ticket"))
        slug = slug or owner.get(key)
        later = events[next(i for i, e in enumerate(events) if e is sent) + 1:]
        if any(e["event"] == settles.get(kind) and e.get("design") == slug for e in later):
            continue            # approved, but nobody closed the card
        name = features[slug]["name"] if slug in features else None
        decision = {"id": sent.get("card"), "kind": KINDS.get(kind, "Decide"), "title": sent.get("title") or "A question",
                    "by": CREWS.get(text(sent.get("by")), "owner"), "suggest": sent.get("recommends"), "feature": name,
                    "ticket": key, "since": ms(sent.get("ts")), "holds": [], "n": 0, "what": "", "note": None, "at": None,
                    "chat": idea.chat_of(events, slug) if slug and sent.get("by") == "ProductOwner" else None}
        if kind == "plan" and slug in features:
            rows = [t for t in everything.values() if owner.get(t["id"]) == slug and not t["done"]]
            decision["holds"] = [t["id"] for t in rows]
            decision["n"] = sum(all(everything.get(k, {"done": True})["done"] for k in t["after"]) for t in rows)
            decision["what"] = "ticket ready to start" if decision["n"] == 1 else "tickets ready to start"
        elif kind in ("blocked", "setup") and key:
            held = behind(key) | ({key} if key in everything and key not in moving else set())
            decision["holds"], decision["n"] = sorted(held), len(held)
            decision["what"] = "ticket waits on it" if len(held) == 1 else "tickets wait on it"
        elif kind == "try":
            decision["at"], decision["n"] = "rel", len(queue)
            decision["what"] = "feature waits for staging" if len(queue) == 1 else "features wait for staging"
        elif kind == "incident":
            decision["at"] = "rel" if release and release["undoing"] else None
            decision["note"] = None if sent.get("recommends") else "No need to act"
            decision["what"] = "undone, back to normal" if release and release["undoing"] == "done" else ""
        if not decision["n"] and kind != "incident":
            decision["what"] = ""
        decisions.append(decision)

    # What the Designer and the Architect are on
    asked = {d["feature"] for d in decisions if d["kind"] == "Approve"}
    drafts = [(ms(main[s]["last"]) or 0 if s in main else f["changed"] * 1000, f["name"]) for s, f in features.items()
              if (main[s]["step"] == "designing" if s in main else f.get("documented") and not f["tickets"])]
    planning = [features[s]["name"] for s, row in main.items()
                if s in names and row["step"] in ("planning", "plan_waiting") and names[s] not in asked]

    def switch(name):
        if not profile.crews.get(SWITCHES.get(name, name), True):
            return "off"
        return "paused" if state == "stopped" else "on"

    def bot(name):
        """One robot. What's stale comes first: it needs somebody."""
        if not crew.known:
            return {"state": "unknown", "since": None, "chat": name in crew.bots}
        mine = [healths[row["id"]] for row in active_rows if crew_of(row) == name]
        at = {how: [since for found, since, _ in mine if found == how and since] for how in ("stale", "working", "quiet")}
        at_work = crew.busy(crew.placed(name))
        if not drawn:           # nothing here to work on, so only a chat that names this app counts
            at_work = [agent for agent in at_work if crew.ours(agent)]
        how, since = "unknown" if crew.elsewhere(name) else "idle", None
        if at["stale"]:
            how, since = "stale", min(at["stale"])
        elif at_work or at["working"]:
            how, since = "working", min([crew.since(at_work) or now, *at["working"]])
        elif at["quiet"]:
            how, since = "quiet", max(at["quiet"])
        elif paused := [healths[row["id"]][1] for row in active_rows if crew_of(row) == name and row["step"] != "not_started"
                        and healths[row["id"]][0] == "paused"]:
            how, since = "paused", min(paused)      # all it has is on hold
        return {"state": how, "since": since, "chat": name in crew.bots}

    def incident():
        """The oldest one still open."""
        row = next((row for row in rows if "incident" in row), None)
        if row is None:
            return None
        line = next(i for i, e in enumerate(events) if e["event"] == "incident_opened" and e.get("incident") == row["incident"])
        later = events[line:]
        title = next((text(e.get("title")) for e in reversed(later) if e["event"] == "card_sent"
                      and e.get("kind") == "incident" and e.get("design") in (None, row["idea"])), None)
        undone = any(e["event"] == "rolled_back" and e.get("incident") in (None, row["incident"]) for e in later)
        return {"title": title or "Something broke", "since": ms(row["since"]),
                "say": "Undone, back to normal" if undone else why(row["wait"]) or "The Monitor has it"}

    def stuck(row):
        name = title_of(row["ticket"]) if row["ticket"] else (incident() or {}).get("title") if "incident" in row \
            else names.get(row["idea"], row["title"])
        what = next((t["say"] for t in live if t["id"] == row["ticket"]), None) or said(row)
        return {"id": row["id"], "what": f"{name}: {what[:1].lower()}{what[1:]}", "holder": crew_of(row),
                "since": healths[row["id"]][1], "crew": crew_of(row)}

    everything_held = next((h for h in call.holds if not h.design and not h.tickets and h.active(moment)), None) \
        if state in ("working", "wrapping_up") else None
    refused = events[-1] if events and events[-1]["event"] == "policy_refused" else None
    refused = refused and now - (ms(refused.get("ts")) or 0) < REFUSED and text(refused.get("reason"))
    upkeep = [i for key, i in linear.items() if key not in owner and key not in gone and key not in mains]
    picture = {
        "project": profile.project, "buildMax": profile.max_builders, "prMax": profile.max_open_prs,
        "rounds": profile.rounds, "checks": profile.max_ci_attempts, "watch": profile.watch_minutes,
        "state": state or "unknown", "hosted": hosted, "bots": {name: bot(name) for name in BOTS},
        "crews": {name: switch(name) for name in BOTS},
        "runs": {name: runs(profile.model_for(role)) for name, role in ROLES.items()},
        "design": max(drafts)[1] if drafts else None,
        "plan": planning[0] if planning else None,
        "paused": everything_held and {"why": everything_held.reason, "since": ms(everything_held.start),
                                       "late": late(everything_held.id)},
        "release": release, "queue": queue, "incident": incident(), "ledger_problem": problem,
        "stale": sorted((stuck(row) for row in active_rows if healths[row["id"]][0] == "stale"), key=lambda s: s["since"]),
        "lastLive": {"name": names[newest[1]], "at": newest[0]} if newest else None,
        "spend": None if readings.get("spend") is None else round(float(readings["spend"])),
        "down": [{"source": name, "since": h["at"], "why": h["why"]} for name, h in health.items() if not h["ok"]],
        "today": sum((at or 0) >= midnight for _, _, at in merges),
        "added": sum((ms(i["created"]) or 0) >= midnight for key, i in linear.items() if key not in gone and key not in mains),
        "features": drawn, "live": live, "decisions": decisions,
        "latest": [{"id": key, "title": everything[key]["title"] if key in everything else title_of(key),
                    "feature": names.get(owner.get(key), "Upkeep"), "since": at}
                   for key, _, at in reversed(merges) if at][:3],
        "merges": [at for _, _, at in merges if at][-200:],
        "upkeep": {"done": sum(i["key"] in done for i in upkeep), "open": sum(i["key"] not in done for i in upkeep)},
        "refused": refused or None,
    }
    if not crew.known:              # what the readers said is still true when Orca answers again
        used |= {name for name in memory if str(name).startswith("read:")}
    for name in set(memory) - used:
        del memory[name]
    return picture, places
