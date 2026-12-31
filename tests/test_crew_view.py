import dataclasses
import http.client
import json
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from crew_view import model, sample, server, sources
from crew_view.sources import snapshot
from tests.test_snapshot import A, B, C, D, PROFILE as NO_APP, event, github, pr, verdict

cc, ledger, roll_call = sources.cc, model.ledger, model.roll_call
PROFILE = dataclasses.replace(NO_APP, environments={
    name: cc.Environment(url=f"https://{name}.example", health_url=None) for name in ("staging", "production")})
LIVE = PROFILE.branches.production
NOW = model.ms("2026-12-23T15:00:00Z")
MIDNIGHT = model.ms("2026-12-23T00:00:00Z")
MINUTE = 60_000
DESIGN = {"slug": "dark-mode", "name": "Dark mode", "changed": 1, "tickets": [
    {"key": "T-1", "title": "Work", "after": []}, {"key": "T-2", "title": "Next", "after": ["T-1"]},
    {"key": "T-3", "title": "Last", "after": ["T-2"]}]}
G2 = event("g2_approved")


def place(key="t-1", **fields):
    return {"worktreeId": f"r::{key}", "branch": f"refs/heads/{key}", "bot": "Builder", "createdAt": NOW - 60 * MINUTE,
            "lastActivityAt": NOW - 60 * MINUTE, "agents": []} | fields


def orca(*places, working=True, workers=(), **bots):
    return {"workspaces": list(places), "building": list(places) if working else [], "workers": list(workers), "bots": bots}


def ago(kind, minutes, /, **fields):
    return event(kind, **fields) | {"ts": sample.time.strftime("%Y-%m-%dT%H:%M:%SZ", sample.time.gmtime(NOW / 1000 - minutes * 60))}


def agent(about="", minutes=5, silent=0, state="working"):
    """Someone in Orca: at it for so many minutes, and silent for the last few."""
    return {"state": state, "stateStartedAt": NOW - minutes * MINUTE, "updatedAt": NOW - silent * MINUTE, "prompt": about}


def worker(key="t-1", liveness="live", working=True):
    return {"dispatch": f"w-{key}", "liveness": liveness, "working": working, "names": [key], "bot": "Builder"}


def started(minutes, key="T-1", kind="build"):
    return ago("ticket_started", minutes, ticket=key, kind=kind, branch=key.lower(), dispatch=f"w-{key.lower()}")


class ModelCase(unittest.TestCase):
    def draw(self, *events, prs=(), at=NOW, memory=None, **readings):
        self.picture, self.places = model.build(
            {"ledger": [G2, *events], "designs": [DESIGN], "github": github(*prs), "orca": orca(), "linear": [],
             "spend": "10", "health": {}} | readings, PROFILE, at, MIDNIGHT, memory)
        return self.picture

    def ticket(self, *events, **readings):
        live = self.draw(*events, **readings)["live"]
        return live[0] if live else None

    def feature(self, *events, **readings):
        return self.draw(*events, **readings)["features"][0]


class Tickets(ModelCase):
    def stage(self, *events, **readings):
        return self.ticket(*events, **readings)["stage"]

    def test_follows_the_line(self):
        started = event("review_started", pr=7, head=A)
        self.assertIsNone(self.ticket())
        self.assertEqual(self.stage(orca=orca(place())), model.BUILD)
        self.assertEqual(self.stage(prs=[pr(checks="pending")]), model.CHECK)
        self.assertEqual(self.stage(started, prs=[pr()]), model.REVIEW)
        self.assertEqual(self.stage(started, verdict(), prs=[pr()]), model.MERGE)
        self.assertIsNone(self.ticket(event("merged", pr=7, ticket="T-1")))
        self.assertTrue(self.picture["features"][0]["tickets"][0]["done"])

    def test_a_merge_without_a_ticket_is_found_by_its_pull_request(self):
        self.draw(verdict(), event("merged", pr=7))
        self.assertEqual((self.picture["today"], self.picture["latest"][0]["title"]), (1, "Work"))

    def test_waiting_for_a_reviewer_isnt_being_reviewed(self):
        self.assertEqual(self.ticket(prs=[pr()])["note"], "Waiting for a reviewer")
        self.assertIsNone(self.ticket(event("review_started", pr=7, head=A), prs=[pr()])["note"])

    def test_sent_back(self):
        back = self.ticket(verdict("FIX"), prs=[pr()])
        self.assertEqual((back["stage"], back["fix"], back["back"], back["src"]), (0, True, 1, model.REVIEW))
        failed = self.ticket(prs=[pr(checks="failing", failed_versions=1)])
        self.assertEqual((failed["stage"], failed["fix"], failed["cf"], failed["src"]), (0, True, 1, model.CHECK))
        again = self.ticket(verdict("FIX"), prs=[pr(head_sha=B, checks="pending")])
        self.assertEqual((again["stage"], again["fix"], again["back"]), (model.CHECK, False, 1))

    def test_one_version_is_one_round(self):
        self.assertEqual(self.ticket(verdict("FIX"), verdict("FIX"), prs=[pr()])["back"], 1)

    def test_the_architect_decides_then_a_fresh_builder(self):
        twice = [verdict("FIX"), verdict("FIX", head=B)]
        call = event("architect_call", ticket="T-1", call="change_approach")
        self.assertTrue(self.ticket(*twice, prs=[pr(head_sha=B)])["architect"])
        self.assertTrue(self.ticket(verdict("BLOCK"), prs=[pr()])["architect"])
        self.assertTrue(self.ticket(prs=[pr(checks="failing", failed_versions=3)])["architect"])
        fresh = self.ticket(*twice, call, prs=[pr(head_sha=B)])
        self.assertEqual((fresh["architect"], fresh["fresh"], fresh["fix"]), (False, True, True))
        last = self.ticket(*twice, call, verdict("FIX", head=C), prs=[pr(head_sha=C)])
        self.assertEqual((last["held"], last["fix"]), ("The last try failed", False))

    def test_the_architects_other_answers(self):
        twice = [verdict("FIX"), verdict("FIX", head=B)]
        accepted = event("architect_call", ticket="T-1", call="accept_with_followup")
        self.assertEqual(self.ticket(*twice, accepted, prs=[pr(head_sha=B)])["stage"], model.REVIEW)    # judged once more
        self.draw(event("architect_call", ticket="T-1", call="drop"))
        self.assertEqual([t["id"] for t in self.picture["features"][0]["tickets"]], ["T-2", "T-3"])

    def test_the_reviewers_readers(self):
        def reader(subject, says=None, number=7, minutes=5, name=None, **fields):
            one = agent("Read T-1", state="done" if says is not None else "working") | {"lastAssistantMessage": says}
            return place(name or f"review-{number}-{subject}", bot="Reviewer", createdAt=NOW - minutes * MINUTE, agents=[one]) | fields

        def readers(*places, events=(), memory=None):
            picture = self.draw(started(60), *events, ago("review_requested", 20, pr=7, head=A, ticket="T-1"),
                                ago("review_started", 10, pr=7, head=A, ticket="T-1"), prs=[pr()], orca=orca(*places), memory=memory)
            return [(r["subject"], r["state"], r["says"]) for t in picture["live"] for r in t["readers"]]
        self.assertEqual(readers(), [])
        self.assertEqual(readers(reader("design", "Result: fine\n\nnote · a.py:3"), reader("tests"),
                                 reader("security", "**Result: problem: A `link` opens\ta private page.**\nblocker · b.py"),
                                 reader("correctness", "I stopped halfway"), reader("tests", number=8), reader("else")),
                         [("correctness", "done", None), ("tests", "working", None),
                          ("security", "problem", "A link opens a private page.**".rstrip("*.")), ("design", "fine", None)])
        for said, shown in (("Setup can erase the shared database **Blocker** · [try.md:37](x)", "Setup can erase the shared database"),
                            ("A ticket can expose private data - **Blocker** · [CLAUDE.md:111](x)", "A ticket can expose private data"),
                            ("Search shows an error blocker · `a.py:3` · x", "Search shows an error"),
                            ("The docs describe old rules `blocker` · `a.md:3` · x", "The docs describe old rules"),
                            ("Opening could break I've finished reviewing", "Opening could break"),
                            ("Notes disappear after saving", "Notes disappear after saving"),
                            ("word " * 40, "word " * 13 + "word…"), ("", None)):
            with self.subTest(said):
                self.assertEqual(readers(reader("tests", f"Result: problem: {said}")), [("tests", "problem", shown)])
        # the judge is the Reviewer's own work: no reader, and no builder either
        judge = reader("judge", bot=None)
        self.assertEqual(readers(judge, reader("tests")), [("tests", "working", None)])
        self.assertTrue(model.judged_in(judge))
        # the newest one counts, and none from before the last verdict
        self.assertEqual(readers(reader("tests", "Result: fine", minutes=30), reader("tests", minutes=5, name="review-7-tests-2")),
                         [("tests", "working", None)])
        judged = ago("verdict", 25, ticket="T-1", pr=7, head=B, base_sha=C, verdict="FIX", round=1)
        self.assertEqual(readers(reader("tests", "Result: problem", minutes=30), reader("security", minutes=5), events=[judged]),
                         [("security", "working", None)])
        # Orca forgets a reader soon after it's done. What it said still counts
        said, gone, memory = reader("tests", "Result: problem: Nobody tests it"), {"agents": []}, {}
        readers(said, reader("design"), memory=memory)
        self.draw(started(60), prs=[pr()], orca=None, memory=memory)
        self.assertEqual(readers(said | gone, reader("design") | gone, memory=memory),
                         [("tests", "problem", "Nobody tests it"), ("design", "done", None)])
        self.assertEqual(readers(reader("tests", minutes=1) | gone), [("tests", "working", None)])

    def test_newer_work_needs_a_retest(self):
        self.assertIsNotNone(self.ticket(verdict(), prs=[pr(base_sha=C)])["note"])
        retested = event("retested", pr=7, head=A, base_sha=C)
        self.assertIsNone(self.ticket(verdict(), retested, prs=[pr(base_sha=C)])["note"])

    def test_merge_conflict(self):
        stuck = self.ticket(verdict(), prs=[pr(conflict=True)])
        self.assertEqual((stuck["stuck"], stuck["helper"]), ("Merge conflict", None))

    def test_whole_features_and_releases_arent_tickets(self):
        self.draw(prs=[pr(base="develop", head_branch="feature/dark-mode", title="Dark mode"),
                       pr(8, base=LIVE, head_branch="develop", title="Release")])
        self.assertEqual(self.picture["live"], [])

    def test_work_outside_a_plan_is_upkeep(self):
        self.draw(prs=[pr(base="develop", head_branch="tidy", title="Tidy up")])
        self.assertEqual(self.picture["features"][-1]["name"], "Upkeep")
        self.assertEqual(self.picture["features"][-1]["tickets"][0]["id"], "#7")

    def test_nothing_starts_before_its_plan_is_approved(self):
        picture, _ = model.build({"ledger": [event("g1_approved")], "designs": [DESIGN]}, PROFILE, NOW, MIDNIGHT)
        self.assertEqual({t["held"] for t in picture["features"][0]["tickets"]}, {"Plan not approved yet"})
        self.assertEqual(picture["plan"], "Dark mode")


class RunsOn(ModelCase):
    """What each robot runs on (D-104)."""
    profile = dataclasses.replace(PROFILE, levels=PROFILE.levels | {
        "low": PROFILE.levels["low"] | {cc.WORKER: cc.Model("codex", "gpt-6.3-astra", "low")}})

    def ticket(self, *events, **readings):
        picture, _ = model.build({"ledger": [G2, *events], "designs": [DESIGN], "github": github(pr()), "orca": orca(),
                                  "linear": [], "spend": "10", "health": {}} | readings, self.profile, NOW, MIDNIGHT)
        return picture["live"][0]["runs"]

    def rated(self, level):
        return event("tickets_created", design="dark-mode", tickets=["T-1", "T-2", "T-3"], levels={"T-1": level})

    def test_a_bot_goes_by_its_effort(self):
        for name, runs in self.draw()["runs"].items():
            used = PROFILE.model_for(model.ROLES[name])
            self.assertEqual((runs["ai"], runs["level"]), (used.agent, {"low": 0, "medium": 1}.get(used.effort, 2)), name)
        self.assertEqual(set(self.picture["runs"]), set(model.BOTS))

    def test_a_ticket_goes_by_its_level(self):
        for level, tool in (("low", 0), ("medium", 1), ("high", 2)):
            self.assertEqual({kind: runs["level"] for kind, runs in self.ticket(self.rated(level)).items()},
                             {"build": tool, "review": tool}, level)
        self.assertEqual(self.ticket()["build"]["level"], 2)        # without a rating it's high

    def test_whose_mark(self):
        easy, hard = self.ticket(self.rated("low"))["build"], self.ticket(self.rated("high"))["build"]
        self.assertEqual((easy["ai"], hard["ai"]), ("codex", "claude"))
        self.assertEqual(easy["says"], "ChatGPT (gpt-6.3-astra), low effort. Level: low")

    def test_the_builder_shows_what_it_was_started_with(self):
        runs = self.ticket(self.rated("high"), event("ticket_started", ticket="T-1", kind="build", branch="t-1",
                                                     dispatch="w-t-1", level="low"))
        self.assertEqual((runs["build"]["level"], runs["review"]["level"]), (0, 2))

    def split(self, *events, mark="no"):
        """A crew that lets Codex build what needs no Xcode (D-101)."""
        self.profile = dataclasses.replace(PROFILE, codex_without_xcode=True)
        return self.ticket(self.rated("low"), event("ticket_marked", ticket="T-1", xcode=mark, by="architect",
                                                    **({"for": "tests"} if mark == "yes" else {})), *events)

    def start(self, provider):
        return event("ticket_started", ticket="T-1", kind="build", branch="t-1", dispatch="w-t-1", level="low",
                     provider=provider, codex_without_xcode=provider == "codex")

    def test_codex_builds_what_needs_no_xcode(self):
        self.assertEqual(self.split()["build"]["ai"], "codex")
        self.assertEqual(self.split(mark="yes")["build"]["ai"], "claude")
        started = self.split(self.start("codex"))
        self.assertEqual((started["build"]["ai"], started["review"]["ai"]), ("codex", "claude"))
        self.assertIn(cc.CODEX_WORKERS["low"].split()[1], started["build"]["says"])

    def test_the_ledger_goes_before_the_settings(self):
        self.assertEqual(self.split(self.start("claude"))["build"]["ai"], "claude")
        self.assertEqual(self.split(self.start("codex"), self.start("claude"))["build"]["ai"], "claude")

    def test_a_review_that_codex_began(self):
        began = event("review_started", ticket="T-1", pr=7, head=A, round=1, provider="codex")
        self.assertEqual(self.split(self.start("codex"), began)["review"]["ai"], "codex")

    def test_in_words(self):
        self.assertEqual(model.in_words(cc.Model("claude", "claude-opus-5-6", "medium")), "Claude Opus 5.6, medium effort")


class Releases(ModelCase):
    def step(self, *events, **fields):
        release = self.draw(*events, **fields)["release"]
        return release and (release["step"], release["undoing"])

    def test_from_staging_to_live(self):
        day = [event("staged"), event("card_sent", card="try-1", kind="try", title="Dark mode is ready", by="ProjectManager"),
               event("g3_approved"), event("released", designs=["dark-mode"], sha=C)]
        self.assertEqual([self.step(*day[:n]) for n in range(5)],
                         [None, (0, None), (1, None), (2, None), (3, None)])
        self.assertIsNone(self.step(*day, event("all_clear", env="production", sha=C)))
        self.assertEqual(self.picture["lastLive"]["name"], "Dark mode")
        self.assertTrue(self.picture["features"][0]["back"])        # it still has open tickets

    def test_something_breaks(self):
        broke = [event("staged"), event("released", designs=["dark-mode"], sha=C),
                 event("incident_opened", incident="i", severity="P0", env="production")]
        undone = event("rolled_back", env="production", **{"from": C}, to=D)
        self.assertEqual(self.step(*broke), (3, "now"))
        self.assertEqual(self.step(*broke, undone), (3, "done"))
        self.assertEqual(self.picture["incident"]["say"], "Undone, back to normal")
        closed = [*broke, undone, event("incident_closed", incident="i")]
        self.assertEqual(self.step(*closed), (3, "done"))       # until its fix is on the way
        self.assertIsNone(self.picture["incident"])
        fixed = self.feature(*closed, event("tickets_created", tickets=["T-9"]))
        self.assertEqual((fixed["step"], fixed["undone"], fixed["live"]), ("building", True, False))

    def test_a_built_feature_waits_for_staging(self):
        other = {"slug": "look", "name": "Look", "changed": 1, "tickets": [{"key": "T-9", "title": "Icons", "after": []}]}
        self.draw(event("staged"), event("merged", ticket="T-9", pr=9, design="look"), designs=[DESIGN, other])
        self.assertEqual((self.picture["release"]["feature"], self.picture["queue"]), ("Dark mode", ["Look"]))

    def test_a_ticket_in_two_plans_is_drawn_once_where_it_was_created(self):
        cut = {"slug": "a-new-cut", "name": "A new cut", "changed": 1, "tickets": [
            {"key": key, "title": "Told again", "after": []} for key in ("T-2", "T-8")]}
        for lines, home in (((event("tickets_created", tickets=["T-2"]),), "Dark mode"), ((), "A new cut")):
            with self.subTest(home=home):
                drawn = self.draw(*lines, designs=[cut, DESIGN])["features"]
                self.assertEqual([f["name"] for f in drawn for t in f["tickets"] if t["id"] == "T-2"], [home])
                self.assertIn("T-8", [t["id"] for f in drawn if f["name"] == "A new cut" for t in f["tickets"]])

    def test_dropped(self):
        self.assertIsNone(self.step(event("staged"), event("dropped", pr=1)))


class Decisions(ModelCase):
    def card(self, kind="blocked", **fields):
        return event("card_sent", **({"card": f"{kind}-1", "kind": kind, "title": "A question", "by": "ProjectManager"} | fields))

    def test_only_cards_need_the_owner(self):
        self.draw(verdict("FIX"), verdict("BLOCK", head=B), prs=[pr(head_sha=B, conflict=True)])
        self.assertEqual(self.picture["decisions"], [])

    def test_counts_everything_behind_it(self):
        [asked] = self.draw(self.card(ticket="T-1"), prs=[pr()])["decisions"]
        self.assertEqual((asked["n"], asked["holds"], asked["what"]), (2, ["T-2", "T-3"], "tickets wait on it"))

    def test_answered(self):
        self.assertEqual(self.draw(self.card(), event("card_answered", card="blocked-1", answer="Yes"))["decisions"], [])

    def test_the_product_owner_asks_in_the_ideas_chat(self):
        started = event("idea_started", design="export", title="Export to PDF", chat="c-9")
        asked = self.card("design", by="ProductOwner", design="export")
        [asked] = self.draw(started, asked)["decisions"]
        self.assertEqual((asked["kind"], asked["by"], asked["chat"], asked["feature"]), ("Design", "owner", "c-9", "Export to PDF"))
        self.assertEqual(self.picture["design"], "Export to PDF")           # it has no doc yet
        self.assertIsNone(self.draw(started, event("dropped", design="export"))["design"])
        chats = {"chats": [{"id": "home", "home": True}, {"id": "c-9"}]}
        with mock.patch.object(snapshot, "orca", lambda *_: chats), mock.patch.object(server, "tell_orca", lambda *c: c[3]):
            self.assertEqual((server.open_chat("ProductOwner", chat="c-9"), server.open_chat("ProductOwner", chat="old")), ("c-9", "home"))

    def test_approved_without_closing_the_card(self):
        asked = self.card("plan", by="Architect")
        self.assertEqual(self.draw(asked)["decisions"][0]["n"], 1)
        self.assertEqual(self.draw(asked, event("g2_approved"))["decisions"], [])

    def test_paused_and_off(self):
        crews = {**PROFILE.crews, "design": False}
        profile = dataclasses.replace(PROFILE, paused=True, crews=crews)
        picture, _ = model.build({}, profile, NOW, MIDNIGHT)
        self.assertEqual((picture["crews"]["design"], picture["crews"]["build"]), ("off", "paused"))

    def test_a_missing_source_is_said_not_hidden(self):
        self.draw(health={"GitHub": {"ok": False, "at": 5, "why": "No network"}, "Orca": {"ok": True, "at": 9, "why": None}})
        self.assertEqual(self.picture["down"], [{"source": "GitHub", "since": 5, "why": "No network"}])


class Sample(unittest.TestCase):
    def test_every_moment_draws(self):
        now = NOW / 1000
        day = sample.morning(now)
        for name, happen in sample.moments(day):
            happen()
            with self.subTest(name):
                self.assertTrue(json.dumps(sample.picture_of(day, now)))

    def test_the_moments_show_what_they_are_for(self):
        def at(name):
            return sample.at(name, NOW / 1000)
        self.assertEqual(at("busy")["stale"], [])
        self.assertIn("bug", [f["kind"] for f in at("bug")["features"]])
        self.assertIn("quick", [t["kind"] for t in at("quick")["live"]])
        self.assertIn("quiet", [t["health"] for t in at("quiet")["live"]])
        self.assertEqual([s["what"] for s in at("stale")["stale"]], ["Read shared links: being built"])
        self.assertEqual([at(name)["state"] for name in ("wrapup", "stopped")], ["wrapping_up", "stopped"])
        self.assertTrue(any(f["cancelling"] for f in at("cancel")["features"]))
        self.assertEqual([at(name)["release"]["say"] for name in ("approved", "going", "watching")],
                         ["Approved, not live yet", "Going live", "Live, being watched"])
        self.assertEqual((at("unhosted")["hosted"], at("unhosted")["features"][0]["step"]), (False, "finished"))
        self.assertTrue(at("ledger")["ledger_problem"])
        with self.assertRaises(KeyError):
            at("nothing")


class RollCall(ModelCase):
    """The page and the check that wakes the Project Manager must agree."""

    def made(self, *keys, minutes=300, **fields):
        return ago("tickets_created", minutes, tickets=list(keys or ("T-1",)), by="architect", **fields)

    def test_every_moment_agrees_row_by_row(self):
        now = NOW / 1000
        day, memory = sample.morning(now), {}
        for name, happen in [*sample.moments(day), *((name, None) for name in sample.SCENES)]:
            if happen:
                happen()
                one = day
            else:
                sample.SCENES[name](one := sample.morning(now))
            picture, readings = sample.picture_of(one, now, memory), one.readings()
            rows = roll_call.roll_call([*readings["ledger"]], readings["github"], readings["orca"]["workers"],
                                       cc.parse_profile(one.profile), datetime.fromtimestamp(now, timezone.utc))
            rows = [r for r in rows if r["step"] != "hold"]        # a reminder for whoever set it, no work of its own
            with self.subTest(name):
                steps = {t["id"]: t["step"] for t in picture["live"]}
                self.assertEqual(steps, {r["ticket"]: r["step"] for r in rows if r["ticket"] and not r["finished"]
                                         and r["step"] != "not_started"})
                self.assertEqual({f["slug"]: f["step"] for f in picture["features"] if f["step"]},
                                 {r["idea"]: r["step"] for r in rows if not r["ticket"] and "incident" not in r})
                if not one.problem:
                    self.assertEqual({s["id"] for s in picture["stale"]}, {r["id"] for r in rows if r["stalled"]})

    def test_working_quiet_stale(self):
        def health(silent, minutes=60, liveness="live"):
            places = orca(place(agents=[agent(minutes=30, silent=silent)]), workers=[worker(liveness=liveness)])
            ticket = self.ticket(self.made(), started(minutes), orca=places)
            return ticket["health"], (NOW - ticket["healthSince"]) // MINUTE, self.picture["bots"]["build"]["state"]
        self.assertEqual(health(1), ("working", 30, "working"))
        self.assertEqual(health(12), ("quiet", 12, "quiet"))        # the roll call leaves it alone for two hours
        self.assertEqual(self.picture["stale"], [])
        self.assertEqual(health(12, 150), ("stale", 30, "stale"))
        self.assertEqual(health(60, 60, "exited"), ("stale", 40, "stale"))
        self.assertEqual(self.picture["live"][0]["stuck"], "No builder on it")
        [entry] = self.picture["stale"]
        self.assertEqual((entry["id"], entry["what"], entry["crew"]), ("dark-mode/T-1", "Work: being built", "build"))

    def dead(self, *events, **readings):
        return self.draw(self.made(), started(90), *events, **{"orca": orca(workers=[worker(liveness="exited")])} | readings)

    def test_nothing_is_stale_when_it_cant_be_known(self):
        self.assertEqual(len(self.dead()["stale"]), 1)
        down = {"ok": False, "at": 5, "why": "No network"}
        for name in ("GitHub", "Orca", "the ledger"):
            with self.subTest(name):
                self.assertEqual(self.dead(health={name: down})["stale"], [])
                self.assertIsNone(self.picture["live"][0]["health"])
        self.assertEqual(self.dead(health={"Linear": down})["stale"][0]["holder"], "build")
        self.assertEqual(self.dead(github=None)["stale"], [])
        self.assertEqual(self.dead(orca=None)["stale"], [])
        self.assertEqual({b["state"] for b in self.picture["bots"].values()}, {"unknown"})

    def test_nothing_is_stale_while_the_crew_is_stopped(self):
        for state, words in (("stopped", "The crew is stopped"), ("wrapping_up", "The crew is wrapping up")):
            picture = self.dead(ago("crew_state", 60, state=state))
            self.assertEqual((picture["state"], picture["stale"]), (state, []))
            self.assertEqual((picture["live"][0]["health"], picture["live"][0]["wait"]), ("waiting", words))
        paused, _ = model.build({}, dataclasses.replace(PROFILE, paused=True), NOW, MIDNIGHT)
        self.assertEqual(paused["state"], "stopped")

    def test_waiting_isnt_quiet(self):
        idle = orca(place(agents=[agent(silent=30, state="done")]), workers=[worker(working=False)])
        card = ago("card_sent", 40, card="blocked-1", kind="blocked", title="Pick a color", ticket="T-1", by="ProjectManager")
        asked = self.ticket(self.made("T-1", "T-2"), started(50), card, orca=idle)
        self.assertEqual((asked["holder"], asked["health"], asked["wait"]), ("you", "waiting", "Waiting for you: Pick a color"))
        turn = self.draw(self.made("T-1", "T-2"), started(50), orca=idle)
        self.assertEqual([b["state"] for b in turn["bots"].values()].count("quiet"), 1)      # only the builder
        checks = self.ticket(self.made(), started(50), prs=[pr(checks="pending")], orca=idle)
        self.assertEqual((checks["stage"], checks["health"]), (model.CHECK, "waiting"))

    def test_several_tickets_in_one_chat(self):
        made, on = self.made("T-1", "T-2"), [started(15), started(14, "T-2")]
        picture = self.draw(made, *on, orca=orca(build=[agent("Carry on")]))
        self.assertEqual((picture["bots"]["build"]["state"], [t["health"] for t in picture["live"]]), ("working", [None, None]))
        picture = self.draw(made, *on, orca=orca(build=[agent("Carry on with T-2")]))
        self.assertEqual([t["health"] for t in picture["live"]], [None, "working"])

    def test_a_chat_can_be_about_another_app(self):
        def look(prompt, alone=False, silent=0, state="working", **readings):
            events = [ago("idea_started", 30, title="Dark mode", chat="c")] if readings.get("designs") != [] else []
            chats = orca(plan=[agent(prompt, silent=silent, state=state)])
            planning = [ago("g1_approved", 12)] * bool(events)
            self.picture, _ = model.build({"ledger": [*events, *planning], "orca": {**chats, "folder": "/p/our-app"},
                                           "github": github(*[pr(12)] * bool(events)), "alone": alone, "designs": []} | readings, PROFILE, NOW, MIDNIGHT)
            return self.picture["bots"]["plan"]["state"], *(f["health"] for f in self.picture["features"])
        for other in ("Plan the billing page", "Re-review PR #158", "Z-4: pull request 12", "make it dark"):
            self.assertEqual(look(other), ("unknown", None), other)
        for ours in ("Dark mode: the plan", "plan dark-mode", "See /p/our-app/specs", "Look at pull request 12", "feature/dark-mode"):
            self.assertEqual(look(ours), ("working", "working"), ours)
        self.assertEqual(look("Plan the billing page", state="done", silent=11), ("quiet", "quiet"))
        self.assertEqual(look("Plan the billing page", alone=True), ("working", "working"))
        self.assertEqual(look("Plan the billing page", alone=True, designs=[]), ("idle",))      # an empty app
        self.assertEqual(look("Plan the billing page", designs=[]), ("unknown",))
        self.assertFalse(model.mentions("Please look at the search again", "look"))
        self.assertTrue(model.mentions("your owner's agent: Look", "look"))

    def test_one_odd_line_never_blanks_the_page(self):
        good, memory = [self.made(), started(5)], {}
        for odd in (ago("card_sent", 4, card="x-1", kind="question", title="?", by=["ProjectManager"]),
                    ago("idea_started", 4, title=["Dark"], chat="c"), ago("nudged", 4, step={}, ticket=["T-1"]),
                    ago("card_answered", 4, card=["x"], answer="Yes")):
            with self.subTest(odd["event"]):
                picture = self.draw(*good, odd, orca=orca(workers=[worker()]), memory=memory)
                self.assertEqual(([t["id"] for t in picture["live"]], picture["stale"]), (["T-1"], []))
        self.assertIsNotNone(self.picture["ledger_problem"])
        with mock.patch.object(model, "draw", side_effect=TypeError), self.assertRaises(TypeError):
            self.draw(*good)            # not the ledger's fault, so it's said as before

    def test_the_quick_roll_call_is_the_same(self):
        day = sample.morning(NOW / 1000)
        for _, happen in sample.moments(day):
            happen()
        readings = day.readings()
        given = ([*readings["ledger"], ago("policy_refused", 1, reason="x", ticket="T-1")], readings["github"],
                 readings["orca"]["workers"], cc.parse_profile(day.profile), datetime.fromtimestamp(NOW / 1000, timezone.utc))
        self.assertEqual(model.Calls(*given).rows(), roll_call.RollCall(*given).rows())

    def test_kinds(self):
        def kind(**fields):
            return self.ticket(self.made(**fields), started(5), orca=orca(workers=[worker()]))["kind"]
        self.assertEqual([kind(), kind(setup=["T-1"]), kind(quick_fix=True)], ["ticket", "setup", "quick"])
        bug = model.build({"ledger": [ago("bug_accepted", 9), self.made("T-9", minutes=8)]}, PROFILE, NOW, MIDNIGHT)[0]
        self.assertEqual((bug["features"][0]["kind"], bug["features"][0]["tickets"][0]["held"]), ("bug", None))

    def test_a_merge_nobody_recorded(self):
        merged = {"number": 7, "title": "T-1: Work", "body": "", "base": "feature/dark-mode", "head_branch": "t-1",
                  "head_sha": A, "merged_at": "2026-12-23T14:55:00Z"}
        found = self.ticket(self.made(), started(60), github=github(merged=[merged]))
        self.assertEqual((found["step"], found["stage"], found["holder"]), ("merged_not_recorded", model.MERGE, "manage"))

    def test_the_ledger_wins_over_linear(self):
        said = [{"key": "T-1", "title": "Work", "url": None, "state": "completed", "created": None}]
        self.assertEqual(self.ticket(self.made(), started(5), linear=said)["id"], "T-1")
        self.assertFalse(self.picture["features"][0]["tickets"][0]["done"])

    def test_cancelling_and_dropped(self):
        asked = [self.made(), started(5), ago("cancel_requested", 3, reason="Not now")]
        self.assertTrue(self.feature(*asked)["cancelling"])
        self.assertEqual(self.picture["live"], [])
        self.assertEqual(self.draw(*asked, ago("dropped", 1, pr=None, stage="build"))["features"], [])

    def test_going_live_needs_proof(self):
        waiting = [self.made(), ago("merged", 60, ticket="T-1", pr=7, head=A, into="feature/dark-mode"),
                   ago("staged", 50, pr=8, sha=C), ago("g3_approved", 9)]
        release = self.draw(*waiting)["release"]
        self.assertEqual((release["proven"], release["say"]), (False, "Approved, not live yet"))
        release = self.draw(*waiting, ago("merged", 3, pr=9, head=C, into=LIVE))["release"]
        self.assertEqual((release["proven"], release["say"]), (True, "Going live"))
        shipped = {"number": 9, "title": "Release", "body": "", "base": LIVE, "head_branch": "develop", "head_sha": C,
                   "merged_at": "2026-12-23T14:55:00Z"}
        self.assertTrue(self.draw(*waiting, github=github(merged=[shipped]))["release"]["proven"])

    def test_a_project_that_isnt_online_ends_at_finished(self):
        day = [ago("tickets_created", 90, tickets=["T-1"]), ago("merged", 60, ticket="T-1", pr=7, head=A, into="develop"),
               ago("staged", 50, pr=7, sha=C), ago("g3_approved", 9)]
        picture, _ = model.build({"ledger": [G2, *day], "github": github(), "orca": orca()}, NO_APP, NOW, MIDNIGHT)
        self.assertEqual((picture["hosted"], picture["release"], picture["lastLive"]), (False, None, None))
        self.assertEqual((picture["features"][0]["say"], picture["features"][0]["live"]), ("Finished", False))

    def test_an_idea_with_only_set_up_work_ends_at_finished(self):
        over = [self.made(setup=["T-1"]), ago("ticket_done", 200, ticket="T-1", by="release", note="Made")]
        found = self.feature(*over)
        self.assertEqual((found["step"], found["say"], found["health"], found["live"], found["at"]),
                         ("finished", "Finished", None, False, NOW - 200 * MINUTE))
        self.assertEqual((self.picture["stale"], self.picture["queue"], self.picture["release"]), ([], [], None))
        sent = ago("card_sent", 100, card="question-1", kind="question", title="Which plan?", by="ProductOwner")
        found = self.feature(*over, sent)
        self.assertEqual((found["holder"], found["health"], len(self.picture["decisions"])), ("you", "waiting", 1))
        answer = ago("card_answered", 90, card="question-1", answer="The big one")
        self.assertEqual((self.feature(*over, sent, answer)["step"], len(self.picture["stale"])), ("answered", 1))
        self.assertEqual(self.feature(*over, self.made("T-2", minutes=10))["step"], "building")

    def test_another_milestone(self):
        more = [event("g2_approved", milestone="M1"), self.made(), ago("staged", 90, pr=7, sha=C), ago("g3_approved", 80),
                ago("released", 70, designs=["dark-mode"], sha=C), ago("all_clear", 40, env="production", sha=C),
                ago("live_announced", 39)]
        found = self.feature(*more, designs=[])
        self.assertEqual((found["step"], found["more"], found["live"], found["back"]), ("next_milestone", True, True, False))

    def test_the_next_feature_doesnt_wait_for_an_approved_part(self):
        """In an app that isn't online, the page says the same as the policy (D-107)."""
        look = [event("g2_approved", design="look", milestone="One"), ago("staged", 90, design="look", pr=5, sha=C)]
        built = [G2, self.made(), ago("merged", 95, ticket="T-1", pr=7, head=A, into="feature/dark-mode")]

        def dark(*more):
            picture, _ = model.build({"ledger": [*built, *look, *more], "github": github(), "orca": orca()}, NO_APP, NOW, MIDNIGHT)
            self.release = picture["release"]
            return next(f for f in picture["features"] if f["slug"] == "dark-mode")
        self.assertEqual((dark()["step"], dark()["health"]), ("ready_for_staging", "waiting"))
        self.assertIn("on staging first", dark()["wait"])
        approved = [ago("g3_approved", 5, design="look"), ago("next_milestone", 4, design="look")]
        self.assertEqual((dark(*approved)["step"], dark(*approved)["wait"], self.release), ("ready_for_staging", None, None))
        again = dark(*approved, ago("staged", 3, design="look", pr=6, sha=C))
        self.assertIn("on staging first", again["wait"])
        self.assertIsNotNone(self.release)

    def test_a_quick_fix_goes_back_into_staging(self):
        fix = [self.made(quick_fix=True, design="look"), ago("hotfix_released", 60, design="look", pr=7, sha=C),
               ago("all_clear", 10, design="look", env="production", sha=C)]
        look = next(f for f in self.draw(*fix, designs=[])["features"] if f["slug"] == "look")
        self.assertEqual((look["step"], look["holder"]), ("merge_back", "release"))
        self.assertIsNone(self.picture["release"])

    def test_main_tickets_are_never_work(self):
        if "mains" not in vars(ledger.Board()):
            self.skipTest("these scripts don't know main tickets yet")
        issue = {"title": "The idea", "url": None, "state": "started", "created": "2026-12-23T12:00:00Z"}
        self.draw(self.made(parent="T-50"), linear=[{"key": "T-50", **issue}], orca=orca(place("t-50")), designs=[])
        self.assertEqual([t["id"] for t in self.picture["features"][0]["tickets"]], ["T-1"])
        self.assertEqual((self.picture["live"], self.picture["added"], self.picture["upkeep"]["open"]), ([], 0, 0))

    def test_a_step_nobody_told_the_page_about(self):
        row = roll_call.RollCall.row
        def odd(*args, **more):
            return row(*args, **more) | {"step": "warming_up", "wait": "the kettle is on"}
        with mock.patch.object(roll_call.RollCall, "row", odd):
            picture = self.draw(self.made(), started(5), orca=orca(workers=[worker()]))
        self.assertEqual((picture["live"][0]["say"], picture["live"][0]["wait"]), ("Warming up", "The kettle is on"))

    def test_a_new_project(self):
        for profile in (PROFILE, dataclasses.replace(NO_APP, repository=None)):
            picture, _ = model.build({"ledger": sources.Lines()}, profile, NOW, MIDNIGHT)
            self.assertEqual((picture["state"], picture["features"], picture["stale"], picture["incident"]),
                             ("working", [], [], None))

    def test_no_repository_can_still_be_stale(self):
        profile = dataclasses.replace(NO_APP, repository=None)
        idea = [ago("idea_started", 120, title="Dark mode", chat="c")]
        picture, _ = model.build({"ledger": idea, "orca": orca()}, profile, NOW, MIDNIGHT)
        self.assertEqual((picture["stale"][0]["holder"], picture["bots"]["design"]["state"]), ("design", "stale"))


class OnlyTheCrewsRules(ModelCase):
    def test_merged_they_are_finished_and_dont_go_stale(self):
        lines = [ago(kind, 300, design="crew-rules", pr=3, head=A, **more) for kind, more in (
            ("review_requested", {}), ("review_started", {}), ("verdict", {"verdict": "PASS"}), ("merged", {"into": "develop"}))]
        for only, said, health in ((True, "Finished", None), (False, "Approved, needs its tickets", "stale")):
            with self.subTest(only_rules=only):
                merge = {"number": 3, "title": "Newer block list", "head_branch": "someone/crew-rules",
                         "merged_at": lines[-1]["ts"], "only_rules": only}
                hub = github(into_staging=[merge]) | {"merged": []}
                feature = next(f for f in self.draw(*lines, github=hub, orca=orca(ProductOwner=[]))["features"]
                               if f["slug"] == "crew-rules")
                self.assertEqual((feature["say"], feature["health"]), (said, health))


class Sources(unittest.TestCase):
    def test_reads_plans_and_design_docs(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in ("specs", "plans"):
                (Path(folder) / name).mkdir()
            (Path(folder) / "specs" / "look.md").write_text("<!-- note -->\n# The look\n")
            for name in ("look-brief", "dark-T-1"):
                (Path(folder) / "plans" / f"{name}.md").write_text("# Not a plan\n")
            (Path(folder) / "plans" / "dark.md").write_text(
                "# Plan: Dark mode\n\n## Tickets\n| Key | Title | Size | Depends on |\n|---|---|---|---|\n"
                "| T-1 | Colors | small | — |\n| [T-2](x) | A \\| B | small | T-1, T-9 |\n\n## Critic loop log\n| T-3 | x |\n")
            found = {d["slug"]: d for d in sources.read_designs(folder)}
        self.assertEqual((sorted(found), found["look"]["name"], found["dark"]["name"]), (["dark", "look"], "The look", "Dark mode"))
        self.assertEqual([(t["key"], t["after"]) for t in found["dark"]["tickets"]], [("T-1", []), ("T-2", ["T-1", "T-9"])])

    def test_only_the_table_with_titles_lists_tickets(self):
        rows = sources.ticket_table(
            "## Tickets\n\n| Key | Title | Depends on |\n|---|---|---|\n| T-1 | Colors | — |\n| T-2 | Icons | T-1 |\n\n"
            "| Now | Then |\n|---|---|\n| T-2: all at once | Cut in two |\n| T-3 waits for T-2 | T-2 waits |\n\n"
            "| Key | Level | Title | Depends on |\n| :-- | --- | --- | --: |\n| T-4 | low | Words | T-2 |\n")
        self.assertEqual([(t["key"], t["title"], t["after"]) for t in rows],
                         [("T-1", "Colors", []), ("T-2", "Icons", ["T-1"]), ("T-4", "Words", ["T-2"])])

    def linear(self, answer, teams=("T",), **settings):
        profile, asked = mock.Mock(linear=mock.Mock(spec=["team", *settings], team="T", **settings)), []

        def orca(*command):
            asked.append(command)
            if isinstance(answer, Exception):
                raise answer
            return answer
        with mock.patch.object(snapshot, "orca", orca):
            return sources.read_linear(profile, set(teams)), asked

    def test_linear(self):
        issue = {"identifier": "T-1", "title": "Work", "state": {"type": "started"}, "createdAt": "x"}
        found, asked = self.linear({"issues": [issue]}, workspace="w-1")
        self.assertEqual((found[0]["key"], asked), ("T-1", [("linear", "list-issues", "--team", "T", "--workspace", "w-1")]))
        self.assertEqual(self.linear({"issues": []})[1][0][-1], "T")
        self.assertEqual(self.linear({}, teams=()), ([], []))
        self.assertEqual(sources.read_linear(mock.Mock(linear=None), {"T"}), [])
        with self.assertRaises(snapshot.SourceError):
            self.linear({"truncated": True, "issues": []})
        with self.assertRaises(sources.TooMany):
            self.linear(snapshot.SourceError('Orca reported an error: {"code": "linear_rate_limited"}'))
        with self.assertRaises(snapshot.SourceError) as other:
            self.linear(snapshot.SourceError("Orca didn't answer within 45 seconds"))
        self.assertNotIsInstance(other.exception, sources.TooMany)

    def test_a_broken_line_doesnt_hide_the_rest(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(sources.time, "sleep"):
            path = Path(folder) / "ledger.jsonl"
            self.assertEqual(sources.read_ledger(path), [])         # a new project
            with self.assertRaises(snapshot.SourceError):
                sources.read_ledger(Path(folder) / "none" / "ledger.jsonl")
            path.write_text(json.dumps(G2) + "\n")
            self.assertIsNone(sources.read_ledger(path).problem)
            for broken in ('{"event": "merged", "ti', '{"event": "merged", "ticket": ["T-1"]}',
                           '{"event": "card_sent", "card": "x", "by": ["a"]}', "[1]"):
                path.write_text("\n".join((json.dumps(G2), broken, json.dumps(event("staged")))) + "\n")
                lines = sources.read_ledger(path)
                picture, _ = model.build({"ledger": lines, "orca": orca(), "github": github()}, PROFILE, NOW, MIDNIGHT)
                self.assertIn("Line 2", picture["ledger_problem"])
                self.assertEqual((picture["release"]["step"], picture["stale"]), (0, []))
            path.write_text('{"event": "crew_sta')
            picture, _ = model.build({"ledger": sources.read_ledger(path)}, PROFILE, NOW, MIDNIGHT)
            self.assertEqual(picture["state"], "unknown")       # it could have been the line that stopped the crew

    def test_no_repository_yet(self):
        self.assertIsNone(sources.read_github(mock.Mock(repository=None)))

    def test_orca_gives_the_roll_call_its_workers(self):
        home = {"botHome": True, "worktreeId": "folder:1", "agents": [agent()]}
        spaces = [{"worktreeId": "r::/p", "repoId": "r", "path": "/p", "isMainWorktree": True}, {**place(), "repoId": "r"},
                  {**home, "bot": "Reviewer"}, {**home, "bot": "someone-else"}]
        with mock.patch.object(snapshot, "read_workspaces", return_value=spaces), \
                mock.patch.object(snapshot, "running_workers", return_value=[
                    {"dispatchId": "w", "projection": {"workspace": {"id": "r::t-1"}, "liveness": {"verdict": "live"}}}]):
            found = sources.read_orca(PROFILE, "/p")
        self.assertEqual((found["workers"][0]["liveness"], list(found["bots"]), len(found["workspaces"])), ("live", ["review"], 1))

    def test_picks_the_chat_about_the_ticket(self):
        chats = [{"id": "home", "home": True, "lastActivityAt": 1}, {"id": "old", "title": "Review T-1", "lastActivityAt": 2},
                 {"id": "new", "title": "Review T-2", "lastActivityAt": 3}, {"id": "gone", "title": "T-1", "closed": True}]
        self.assertEqual([server.pick_chat(chats, [word]) for word in ("T-1", "T-2", "T-7", None)], ["old", "new", "home", "home"])
        self.assertIsNone(server.pick_chat([], ["T-1"]))


class Server(unittest.TestCase):
    def setUp(self):
        self.watcher = server.Watcher(PROFILE, "/tmp")
        self.http = ThreadingHTTPServer(("127.0.0.1", 0), None)
        self.port = self.http.server_address[1]
        self.http.RequestHandlerClass = server.handler(self.watcher, self.port)
        threading.Thread(target=self.http.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()

    def tearDown(self):
        self.http.shutdown()
        self.http.server_close()

    def ask(self, method, path, body=None, **headers):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request(method, path, body, headers)
        answer = connection.getresponse()
        text = answer.read()
        connection.close()
        return answer.status, text

    def test_serves_only_its_own_files_to_its_own_address(self):
        for path in server.FILES:
            self.assertEqual(self.ask("GET", path)[0], 200)
        self.assertEqual(self.ask("GET", "/../server.py")[0], 404)
        self.assertEqual(self.ask("GET", "/state", Host="evil.example")[0], 403)

    def test_a_click_opens_only_what_the_page_shows(self):
        ours = {"Origin": f"http://127.0.0.1:{self.port}", "Content-Type": "application/json"}
        self.watcher.picture = {"live": [{"id": "T-1"}], "decisions": []}
        self.watcher.places = {"T-1": "r::t-1", "T-2": "r::t-2"}
        ran = []

        def orca(*command):
            ran.append(command)

        with mock.patch.object(server, "tell_orca", orca):
            click = lambda what, name, headers=ours: self.ask("POST", "/open", json.dumps({"what": what, "name": name}), **headers)[0]
            self.assertEqual(click("builder", "T-1", {**ours, "Origin": "https://evil.example"}), 403)
            self.assertEqual(click("builder", "T-1", {"Content-Type": "application/json"}), 403)
            self.assertEqual([click("builder", "T-2"), click("builder", "--help"), click("crew", "Builder"), click("card", "x")], [409] * 4)
            self.assertEqual(ran, [])
            self.assertEqual(click("builder", "T-1"), 200)
        self.assertEqual(ran, [("worktree", "activate", "--worktree", "id:r::t-1")])

    def test_keeps_the_last_good_answer(self):
        good = {name: (said, 1, (lambda value: lambda: value)(value)) for (name, (said, _, _)), value in zip(
            self.watcher.jobs.items(), ([G2], [DESIGN], orca(place()), github(), [], "10"))}
        self.watcher.jobs = good
        for name in good:
            self.watcher.read(name)
        self.assertEqual(len(self.watcher.picture["live"]), 1)

        def down():
            raise snapshot.SourceError("Orca didn't answer")

        self.watcher.jobs["orca"] = ("Orca", 1, down)
        with mock.patch("builtins.print"):
            self.watcher.read("orca")
        self.assertEqual(len(self.watcher.picture["live"]), 1)
        self.assertEqual(self.watcher.picture["down"][0]["source"], "Orca")
        self.assertIsNotNone(self.watcher.picture["down"][0]["since"])


if __name__ == "__main__":
    unittest.main()
