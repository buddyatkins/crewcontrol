"""An invented project, Harbor, for --demo and the tests. Nothing here is real."""
from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import crewcontrol as cc  # noqa: E402
from crew_view import mac, model, sources  # noqa: E402

MIN = 60
DAY = 24 * 60 * MIN
STEP = 7            # seconds between moments of the demo
WHY = "waiting for the one-agent screen rule"
PROFILE = {
    "project": "Harbor", "repository": "example/harbor", "paused": False,
    "crews": dict.fromkeys(("design", "plan", "manage", "build", "review", "release", "monitor"), True),
    "spend": {"stale_after_seconds": 300, "plan_usage_cap_percent": {"claude": 80, "codex": 80}},
    "limits": {"max_builders": 3, "max_open_prs": 6, "max_review_rounds": 2, "max_ci_attempts": 3, "max_heavy_runs": 2},
    "merge": {"who_merges": "crew"},
    # Codex builds the easy ones here, so that the demo shows both marks
    "models": {"low": {"builder_worker": "codex gpt-6.3-astra low"}},
    "environments": {"staging": {"url": "https://staging.harbor.example"}, "production": {"url": "https://harbor.example"}},
}

# slug: (name, tickets already merged, [title of an open ticket, positions it waits for])
PLANS = {
    "filters": ("Filters", ["Filter by owner", "Filter by date", "Save a filter"], []),
    "accounts": ("Accounts", ["Sign up", "Sign in", "Sign out", "Reset a password", "Change email", "Add a photo",
                              "Remember this device", "Welcome email", "Password rules"], []),
    "look": ("Look", ["Colors and type", "Buttons", "Icons", "App frame"], []),
    "import": ("Import", ["Import home"], [
        ("Read shared links", []), ("Fetch pages safely", [0]), ("Import from photos", [0]), ("Paste plain text", [0]),
        ("Find the title", [1]), ("Pull out pictures", [1]), ("Read photo text", [2]), ("Spot duplicates", [4]),
        ("Preview an import", [4, 7]), ("Undo an import", [8])]),
    "library": ("Library", [], [("Library home", []), ("Sort by name", [0]), ("Folders", [0]), ("Star favorites", [0])]),
    "search": ("Search", ["Search box", "Search by title", "Sort results", "Result page", "Clear filters"], [
        ("Rank search results", []), ("Save recent searches", []), ("Fix common typos", [0]), ("Highlight matches", [0]),
        ("Group by type", [0]), ("Show recent list", [1]), ("Pin a search", [1]), ("Suggest as you type", [0, 2])]),
    "reports": ("Reports", ["Report page"], [
        ("Export a report", []), ("Draw report charts", []), ("Pick a date range", [1]), ("Print a report", [0]),
        ("Email a report", [0])]),
}
# How hard the Architect rated them. The others are high
LEVELS = {"Rank search results": "medium", "Draw report charts": "medium", "Export a report": "low", "Read shared links": "low"}
# merged this morning: title -> slug
LATELY = {"Welcome email": "accounts", "App frame": "look", "Report page": "reports", "Clear filters": "search",
          "Password rules": "accounts"}


def sha(text):
    return "".join(f"{ord(c):02x}" for c in text)[:40].ljust(40, "0")


class Day:
    """Harbor's day so far. Each method adds what the bots, GitHub and Orca would show."""

    def __init__(self, now):
        self.now, self.events, self.prs, self.building = now, [], {}, {}
        self.profile, self.problem, self.silent, self.dead, self.idle = PROFILE, None, {}, set(), {}
        self.readers = {}           # title -> {subject: its result, or None while it reads}
        self.talking = {("design", "Sharing"): now - 25 * MIN, ("plan", "Offline"): now - 18 * MIN}    # chats at work
        self.keys, self.designs, number, commit = {}, [], 100, 1
        for slug, (name, merged, open_) in PLANS.items():
            rows = []
            for title in merged + [t for t, _ in open_]:
                number += 1
                self.keys[title] = f"HAR-{number}"
                rows.append({"key": f"HAR-{number}", "title": title, "after": []})
            for row, (_, after) in zip(rows[len(merged):], open_):
                row["after"] = [rows[len(merged) + i]["key"] for i in after]
            self.designs.append({"slug": slug, "name": name, "tickets": rows, "changed": now - 9 * DAY})
        self.designs += [{"slug": "sharing", "name": "Sharing", "tickets": [], "changed": now},
                         {"slug": "offline", "name": "Offline", "tickets": [], "changed": now - DAY},
                         {"slug": "billing", "name": "Billing", "tickets": [], "changed": now - DAY}]
        self.linear = [{"key": row["key"], "title": row["title"], "url": f"https://example.com/{row['key']}",
                        "state": "completed" if row["title"] in PLANS[d["slug"]][1] else "unstarted",
                        "created": self.stamp(8 * DAY)} for d in self.designs for row in d["tickets"]]
        self.linear += [{"key": f"HAR-{n}", "title": f"Upkeep {n}", "url": None, "created": self.stamp(5 * DAY),
                         "state": "completed" if n % 4 else "backlog"} for n in range(1, 60)]
        for slug in PLANS:
            self.log(8 * DAY, "g1_approved", slug)
            self.log(8 * DAY, "g2_approved", slug)
        for d in self.designs[:len(PLANS)]:
            self.log(8 * DAY, "tickets_created", d["slug"], tickets=[row["key"] for row in d["tickets"]], by="architect",
                     levels={row["key"]: LEVELS[row["title"]] for row in d["tickets"] if row["title"] in LEVELS})
            for row in d["tickets"]:
                if row["title"] in PLANS[d["slug"]][1] and row["title"] not in LATELY:
                    self.log(7 * DAY, "merged", d["slug"], ticket=row["key"], pr=int(row["key"][4:]), head=sha(row["title"]),
                             into=f"feature/{d['slug']}")
        self.log(25 * MIN, "idea_started", "sharing", title="Sharing", chat="c-1")
        self.log(18 * MIN, "g1_approved", "offline")
        for i, (title, slug) in enumerate(LATELY.items()):
            commit += 1
            self.log((130 - i * 25) * MIN, "merged", slug, ticket=self.keys[title], pr=900 + i, head=sha(title),
                     into=f"feature/{slug}")
        for kind in ("staged", "g3_approved"):
            self.log(2 * DAY + 90 * MIN, kind, "filters", sha=sha("filters"))
        self.log(2 * DAY + 60 * MIN, "released", "filters", designs=["filters"], sha=sha("filters"))
        self.log(2 * DAY, "all_clear", "filters", env="production", sha=sha("filters"))
        self.log(2 * DAY, "live_announced", "filters")

    def stamp(self, ago):
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.now - ago))

    def log(self, ago, kind, design=None, /, **fields):
        self.events.append({"ts": self.stamp(ago), "event": kind, "design": design, **fields})

    def slug(self, title):
        return next(d["slug"] for d in self.designs for row in d["tickets"] if row["title"] == title)

    def start(self, title, ago=0, kind="build"):
        self.building[title] = self.now - ago
        key = self.keys[title]
        self.log(ago, "ticket_started", self.slug(title), ticket=key, kind=kind, branch=key.lower(), dispatch=f"w-{key}")

    def plan(self, ago, slug, title, name=None, **fields):
        """The Architect adds a ticket."""
        key = self.keys[title] = f"HAR-{200 + len(self.keys)}"
        design = next((d for d in self.designs if d["slug"] == slug), None)
        if design is None:
            self.designs.append(design := {"slug": slug, "name": name, "tickets": [], "changed": self.now - ago})
        design["tickets"].append({"key": key, "title": title, "after": []})
        self.log(ago, "tickets_created", slug, tickets=[key], by="architect", **fields)

    def push(self, title, checks="pending", ago=0, base=None):
        """The builder pushes a version: the first one opens the pull request."""
        slug = self.slug(title)
        old = self.prs.get(title)
        version = old["version"] + 1 if old else 1
        self.prs[title] = {
            "number": old["number"] if old else 400 + int(self.keys[title][4:]), "title": f"{self.keys[title]}: {title}", "body": "",
            "open": True, "base": base or f"feature/{slug}", "head_branch": f"{slug}/{self.keys[title].lower()}",
            "head_sha": sha(f"{version}{title}"), "base_sha": sha("base"), "checks": checks, "conflict": False,
            "failed_versions": old["failed_versions"] if old else 0, "opened_at": self.stamp(ago),
            "pushed_at": self.stamp(ago), "version": version, "slug": slug}
        if title not in self.building:
            self.start(title, ago + 20 * MIN)
        self.idle[title] = self.building.pop(title)       # its builder waits to hear how it went

    def checks(self, title, result):
        self.prs[title]["checks"] = result
        self.prs[title]["failed_versions"] += result == "failing"
        if result == "failing":
            self.building[title] = self.now

    def review(self, title, ago=0):
        pr = self.prs[title]
        pr["checks"] = "passing"
        for kind in ("review_requested", "review_started"):
            self.log(ago, kind, pr["slug"], pr=pr["number"], head=pr["head_sha"], ticket=self.keys[title])
        self.talking["review", self.keys[title]] = self.now - ago
        self.readers[title] = dict.fromkeys(model.SUBJECTS)

    def read(self, title, **results):
        """Some of the Reviewer's readers are done."""
        self.readers[title].update(results)

    def verdict(self, title, result, ago=0):
        pr = self.prs[title]
        self.log(ago, "verdict", pr["slug"], ticket=self.keys[title], pr=pr["number"], head=pr["head_sha"],
                 base_sha=pr["base_sha"], verdict=result, round=1)
        self.talking.pop(("review", self.keys[title]), None)
        self.readers.pop(title, None)
        if result != "PASS":
            self.building[title] = self.now - ago

    def merge(self, title):
        pr = self.prs.pop(title)
        self.idle.pop(title, None)
        self.log(0, "merged", pr["slug"], pr=pr["number"], ticket=self.keys[title], head=pr["head_sha"], into=pr["base"])

    def hold(self, ago, planned, reason, *titles, **fields):
        """Work held on purpose: the reason, and how long it was to take."""
        name = f"hold-{1 + sum(e['event'] == 'hold_started' for e in self.events)}"
        self.log(ago, "hold_started", self.slug(titles[0]) if titles else fields.pop("design", None), hold=name, reason=reason,
                 tickets=[self.keys[title] for title in titles], until=self.stamp(ago - planned), by="ProjectManager", **fields)
        for title in titles:
            self.talking.pop(("review", self.keys[title]), None)
        return name

    def agent(self, about, since, silent=0, working=True):
        return {"state": "working" if working else "done", "stateStartedAt": int(since * 1000), "prompt": about,
                "updatedAt": int((self.now - silent) * 1000)}

    def readings(self):
        places, workers = [], []
        for title, at in (self.idle | self.building).items():
            key, dead = self.keys[title], title in self.dead
            silent = self.silent.get(title, self.now - at if dead else 0)
            places.append({"worktreeId": f"harbor::{key}", "branch": key.lower(), "bot": "Builder", "createdAt": int(at * 1000),
                           "lastActivityAt": int(at * 1000), "agents": [self.agent(key, at, silent, title in self.building and not dead)]})
            workers.append({"dispatch": f"w-{key}", "liveness": "exited" if dead else "live",
                            "working": title in self.building and not dead,
                            "names": [key.lower()], "bot": "Builder"})
        for title, results in self.readers.items():
            for subject, result in results.items():
                one = self.agent(self.keys[title], self.now - 2 * MIN, 0, result is None)
                places.append({"worktreeId": f"harbor::review-{self.prs[title]['number']}-{subject}", "bot": "Reviewer",
                               "createdAt": int(self.now * 1000),
                               "agents": [one | {"lastAssistantMessage": result and f"Result: {result}"}]})
        bots = {crew: [self.agent(about, since) for (who, about), since in self.talking.items() if who == crew]
                or [self.agent("", self.now - 2 * MIN, 2 * MIN, False)] for crew in model.BOTS}
        ledger = sources.Lines(self.events)
        ledger.problem = self.problem
        return {"ledger": ledger, "designs": self.designs, "linear": self.linear, "spend": "1240.2",
                "github": {"prs": [dict(pr) for pr in self.prs.values()], "into_staging": [], "merged": []},
                "orca": {"workspaces": places, "building": [p for p, w in zip(places, workers) if w["working"]],
                         "workers": workers, "bots": bots}, "health": {}}


def morning(now):
    """A busy day under way, with nothing waiting on the owner."""
    day = Day(now)
    day.log(6 * MIN, "staged", "accounts", pr=390, sha=sha("accounts"))
    day.talking["watch", "Accounts"] = now - 6 * MIN
    day.push("Rank search results", ago=5 * MIN)
    day.push("Export a report", "passing", 70 * MIN)
    day.review("Export a report", 65 * MIN)
    day.verdict("Export a report", "FIX", 40 * MIN)
    day.push("Export a report", "passing", 14 * MIN)
    day.review("Export a report", 12 * MIN)
    day.read("Export a report", correctness="fine", design="fine")
    day.building.pop("Export a report", None)
    day.push("Draw report charts", "passing", 60 * MIN)
    day.review("Draw report charts", 45 * MIN)
    day.verdict("Draw report charts", "FIX", 21 * MIN)
    for ago in (95, 50):
        day.push("Save recent searches", "passing", ago * MIN)
        day.verdict("Save recent searches", "FIX", (ago - 41) * MIN)
    day.building.pop("Save recent searches")
    day.idle.pop("Save recent searches")
    day.talking["plan", day.keys["Save recent searches"]] = now - 9 * MIN
    day.start("Read shared links", 23 * MIN)
    day.events.sort(key=lambda e: e["ts"])
    return day


def ask(day, card, kind, title, by="ProductOwner", design=None, ticket=None, **fields):
    day.log(0, "card_sent", design, card=card, kind=kind, title=title, by=by, ticket=ticket, **fields)


def moments(day):
    """What happens next, one thing at a time. Each is also a state the tests can stop at."""
    key = day.keys
    yield "busy", lambda: None
    yield "blocked", lambda: ask(day, "blocked-1", "blocked", "Pick allowed sites", design="import",
                                 ticket=key["Read shared links"], recommends="Top 50 sites")
    yield "architect-decides", lambda: (day.log(0, "architect_call", "search", ticket=key["Save recent searches"],
                                                call="change_approach"), day.start("Save recent searches", kind="retry"),
                                        day.talking.pop(("plan", key["Save recent searches"]), None))
    yield "nearly-read", lambda: day.read("Export a report", tests="fine", security="fine", maintainability="fine")
    yield "passed", lambda: day.verdict("Export a report", "PASS")
    yield "merged", lambda: day.merge("Export a report")
    yield "check-failed", lambda: day.checks("Rank search results", "failing")
    yield "answered", lambda: (day.log(0, "card_answered", "import", card="blocked-1", answer="Top 50 sites"),
                               day.start("Read shared links"))
    yield "opened", lambda: day.push("Read shared links")
    yield "fixed", lambda: (day.push("Draw report charts"), day.push("Rank search results"))
    yield "try", lambda: ask(day, "try-2", "try", "Accounts is ready", design="accounts")
    yield "reviewing", lambda: (day.review("Draw report charts"), day.review("Read shared links"))
    yield "reading", lambda: (day.read("Read shared links", correctness="fine", tests="problem: Nobody tests an empty link"),
                              day.read("Draw report charts", design="fine"))
    yield "read", lambda: (day.read("Read shared links", design="fine", maintainability="fine",
                                    security="problem: A link can open a private page"),
                           day.read("Draw report charts", security="fine", tests="fine"))
    yield "checking", lambda: None                   # the Reviewer looks their papers over
    yield "paused", lambda: day.hold(0, 60 * MIN, WHY, "Rank search results")
    yield "carried-on", lambda: day.log(0, "hold_ended", "search", hold="hold-1", by="ProjectManager")
    yield "sent-back", lambda: day.verdict("Read shared links", "FIX")
    yield "approved", lambda: (day.log(0, "card_answered", "accounts", card="try-2", answer="Ship it"),
                               day.log(0, "g3_approved", "accounts"), day.talking.pop(("watch", "Accounts"), None))
    yield "going", lambda: (day.log(0, "merged", "accounts", pr=950, head=sha("release"), into="main"),
                            day.talking.update({("release", "Accounts"): day.now}))
    yield "watching", lambda: (day.log(0, "released", "accounts", designs=["accounts"], pr=950, sha=sha("accounts")),
                               day.talking.pop(("release", "Accounts"), None),
                               day.talking.update({("watch", "Accounts"): day.now}))
    yield "incident", lambda: (day.log(0, "incident_opened", "accounts", incident="i1", severity="P0", env="production",
                                       sha=sha("accounts")),
                               ask(day, "incident-3", "incident", "Sign-in stopped working", design="accounts"))
    yield "undone", lambda: (day.log(0, "rolled_back", "accounts", env="production", to=sha("filters"),
                                     **{"from": sha("accounts")}, incident="i1"),
                             day.talking.update({("plan", "Accounts"): day.now}))
    yield "closed", lambda: (day.log(0, "card_closed", "accounts", card="incident-3", reason="Fixed"),
                             day.log(0, "incident_closed", "accounts", incident="i1", resolution="rolled_back"),
                             day.plan(0, "accounts", "Keep people signed in"), day.start("Keep people signed in"),
                             day.talking.pop(("plan", "Accounts"), None), day.talking.pop(("watch", "Accounts"), None))


# ---------------------------------------------------------------- moments that aren't part of the day


def bug(day):
    day.log(40 * MIN, "idea_started", "wrong-dates", title="Wrong dates in reports", chat="c-2")
    day.log(38 * MIN, "bug_accepted", "wrong-dates", by="product_owner")
    day.plan(30 * MIN, "wrong-dates", "Show the right date", "Wrong dates in reports")
    day.start("Show the right date", 12 * MIN)


def quick(day):
    """A quick fix for something live goes ahead of everything, and straight into the live app."""
    day.plan(30 * MIN, "filters", "Mend the date filter", quick_fix=True)
    day.start("Mend the date filter", 28 * MIN)
    day.push("Mend the date filter", "passing", 10 * MIN, base="main")
    day.review("Mend the date filter", 8 * MIN)


def tight(day):
    """Only the Mac is short of memory. The crew doesn't notice."""


def quiet(day):
    day.silent["Read shared links"] = 14 * MIN


def stale(day):
    """Its builder died, and nobody noticed."""
    key = day.keys["Read shared links"]
    day.events = [e for e in day.events if (e["event"], e.get("ticket")) != ("ticket_started", key)]
    day.start("Read shared links", 60 * MIN)
    day.dead.add("Read shared links")


def paused(day):
    """Two pieces held on purpose, beside one that is really stuck."""
    stale(day)
    day.push("Rank search results", "passing", 80 * MIN)
    day.hold(40 * MIN, 120 * MIN, WHY, "Rank search results", "Save recent searches")
    day.talking.pop(("plan", day.keys["Save recent searches"]), None)


def overdue(day):
    """A pause that takes longer than planned."""
    day.push("Rank search results", "passing", 130 * MIN)
    day.hold(100 * MIN, 60 * MIN, WHY, "Rank search results")


def held(day):
    """The whole project on hold, while one builder still finishes."""
    for title in ("Export a report", "Draw report charts"):
        day.readers.pop(title, None)
        day.building.pop(title, None)
    day.talking = {}
    day.hold(20 * MIN, 120 * MIN, "the Mac is being updated", project=True)


def wrapup(day):
    day.log(4 * MIN, "crew_state", state="wrapping_up")
    day.building.pop("Draw report charts")


def stopped(day):
    day.log(30 * MIN, "wrapped_up", note="Everything is saved")
    day.log(29 * MIN, "crew_state", state="stopped")
    day.building, day.idle, day.talking = {}, {}, {}


def cancel(day):
    day.log(3 * MIN, "cancel_requested", "library", reason="Folders come first")


def unhosted(day):
    """An app that isn't online yet ends at the owner's thumbs-up."""
    day.profile = {name: value for name, value in PROFILE.items() if name != "environments"}
    day.events = [e for e in day.events if e["event"] not in ("released", "all_clear", "live_announced")]


def broken(day):
    day.problem = "Line 41 of the crew's record can't be read. The rest is shown"


SCENES = {"bug": bug, "quick": quick, "quiet": quiet, "stale": stale, "paused-beside-stale": paused, "overdue": overdue,
          "project-paused": held, "wrapup": wrapup, "stopped": stopped,
          "cancel": cancel, "unhosted": unhosted, "ledger": broken, "tight": tight}


def picture_of(day, now, memory=None):
    midnight = time.mktime(time.localtime(now)[:3] + (0, 0, 0, 0, 0, -1))
    return model.build(day.readings(), cc.parse_profile(day.profile), int(now * 1000), int(midnight * 1000), memory)[0]


def at(name, now):
    """The picture at one moment."""
    day, memory = morning(now), {}
    if name in SCENES:
        SCENES[name](day)
        return picture_of(day, now, memory)
    for moment, happen in moments(day):
        happen()
        if moment == name:
            return picture_of(day, now, memory)
    raise KeyError(name)


def this_mac(now, short=False):
    """An invented Mac's last hour, busier when a build runs. short: its memory has run out."""
    minute, past = int(now // 60), []
    for at in range(minute - 59, minute + 1):
        building = at % 23 < 9
        past.append([at * 60_000, (71 if building else 24) + at * 7 % 13,
                     min(96, 62 + (at - minute + 59) * 3 // 5) if short else 55 + (5 if building else 0) + at % 3, 54])
    _, cpu, memory, disk = past[-1]
    return mac.told({"cpu": cpu, "memory": memory, "disk": disk}, (memory / 100 * 32 * mac.GIB, 32 * mac.GIB),
                    (540 * 10**9, 460 * 10**9, 10**12), past, {"memory": "Xcode"} if short else {})


class Demo:
    """Stands in for the server's Watcher."""

    def __init__(self, moment="play"):
        self.playing, self.version, self.lock = moment == "play", 1, threading.Lock()
        self.short = moment == "tight"
        self.picture = None if self.playing else at(moment, time.time())

    def play(self):
        while True:
            day, memory = morning(time.time()), {}
            for _, happen in moments(day):
                day.now = time.time()
                happen()
                with self.lock:
                    self.picture, self.version = picture_of(day, time.time(), memory), self.version + 1
                time.sleep(STEP)

    def run(self):
        if self.playing:
            threading.Thread(target=self.play, daemon=True).start()

    def state(self):
        with self.lock:
            return {"version": self.version, "now": int(time.time() * 1000), "picture": self.picture,
                    "mac": this_mac(time.time(), self.short)}

    def open(self, what, name):
        return "This is the demo, so there's no chat to open"
