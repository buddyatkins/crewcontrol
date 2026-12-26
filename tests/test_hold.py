"""Work held on purpose: paused for the owner, no stall for the roll call, and never a way to hide stuck work (D-088)."""
import contextlib
import io
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from crew_view import model, sample
from tests import test_crew_view as view
from tests import test_roll_call as calls
from tests.test_roll_call import A, B, NOW, PM, PO, event, github, pr, verdict, worker

import hold  # noqa: E402
import ledger  # noqa: E402
import review_waiting  # noqa: E402
import roll_call  # noqa: E402
import snapshot  # noqa: E402

WHY = "waiting for the new sign-in"
OTHER = [event("tickets_created", 280, design="export", tickets=["T-9"]),
         event("ticket_started", 200, design="export", ticket="T-9", kind="build", branch="t-9", dispatch="ctx_9")]


def held(minutes=60, planned=120, name="hold-1", **fields):
    return event("hold_started", minutes, **{"hold": name, "project": False, "tickets": ["T-1"], "reason": WHY,
                                             "until": calls.at(minutes - planned), "by": PM} | fields)


def feature(**fields):
    return held(**{"tickets": []} | fields)


def project(**fields):
    return held(**{"tickets": [], "design": None, "project": True, "by": PO} | fields)


def ended(minutes, name="hold-1"):
    return event("hold_ended", minutes, hold=name, by=PM)


def extended(minutes, planned, name="hold-1"):
    return event("hold_extended", minutes, hold=name, until=calls.at(minutes - planned), by=PM)


class RollCall(calls.Case):
    def assertHeld(self, row):
        self.assertEqual((row["hold"], row["stalled"], row["needs_owner"]), ("hold-1", False, False))
        self.assertIn(WHY, row["wait"])

    def test_a_held_ticket_and_stuck_work_beside_it(self):
        rows = self.rows([*STARTED_BOTH, held()])
        self.assertHeld(rows["dark/T-1"])
        self.assertTrue(rows["export/T-9"]["stalled"])
        self.assertEqual([r for r in rows if r.startswith("hold/")], [])

    def test_a_held_feature(self):
        for events in (calls.STARTED, calls.DONE, calls.STAGED, calls.APPROVED, calls.PLANNED[:1], calls.PLANNED[:2]):
            rows = self.rows([*events, *OTHER, feature()])
            with self.subTest(rows["dark"]["step"]):
                self.assertFalse(any(row["stalled"] for name, row in rows.items() if name.startswith("dark")))
                self.assertTrue(rows["export/T-9"]["stalled"])

    def test_a_held_project(self):
        rows = self.rows([*STARTED_BOTH, project()])
        self.assertEqual([name for name, row in rows.items() if row["stalled"]], [])
        self.assertHeld(rows["export/T-9"])

    def test_the_time_on_hold_does_not_count(self):
        events = [*calls.PLANNED, event("ticket_started", 70, ticket="T-1", kind="build", dispatch="ctx_1"), held(60)]
        self.assertFalse(self.ticket([*events, ended(5)])["stalled"])       # 10 minutes before, 5 after
        self.assertTrue(self.ticket([*events, ended(11)])["stalled"])       # 21 minutes in all
        both = [*events, held(50, name="hold-2"), ended(5), ended(5, "hold-2")]
        self.assertFalse(self.ticket(both)["stalled"])
        self.assertTrue(self.ticket([*events, held(50, name="hold-2"), ended(12), ended(12, "hold-2")])["stalled"])

    def test_after_it_ended_everything_is_as_before(self):
        row = self.ticket([*calls.STARTED, held(100), ended(30)])
        self.assertStuck(row, "building", "Builder")
        self.assertIsNone(row["hold"])

    def test_a_worker_that_goes_on_after_a_long_hold_is_moving(self):
        for busy in (worker(), worker(working=False)):
            row = self.ticket([*calls.STARTED, held(190, 200), ended(10)], workers=[busy])
            self.assertEqual((row["hold"], row["moving"]), (None, True))
        row = self.ticket([*calls.ASKED, event("review_started", 200, pr=7, head=A), held(190, 200), ended(10)], pr(), workers=[worker()])
        self.assertTrue(row["moving"])

    def test_any_reader_at_work_keeps_a_review_going(self):
        readers = [worker(working=False, dispatch="r1", names=["review-7-tests"]), worker(dispatch="r2", names=["review-7-design"])]
        for some in (readers, readers[::-1]):
            row = self.ticket([*calls.ASKED, event("review_started", 70, pr=7, head=A), held()], pr(), workers=some)
            self.assertEqual((row["step"], row["hold"], row["moving"]), ("in_review", None, True))

    def test_nudges_from_before_still_count(self):
        nudges = [event("nudged", minutes, ticket="T-1", step="building", to="Builder") for minutes in (170, 140)]
        self.assertTrue(self.ticket([*calls.STARTED, *nudges, held(100), ended(30)])["needs_owner"])

    def test_past_its_time_whoever_set_it_is_reminded(self):
        for one, bot in ((held(100, 60), PM), (feature(minutes=100, planned=60, by=PO), PO)):
            rows = self.rows([*calls.STARTED, one])
            self.assertHeld(rows["dark/T-1"])
            self.assertStuck(rows["hold/hold-1"], "hold", bot, bot)
            self.assertIn("hold.py extend", rows["hold/hold-1"]["restart"])
            self.assertFalse(rows["hold/hold-1"]["needs_owner"])

    def test_the_reminder_wakes_only_that_bot_and_stops_when_extended(self):
        def look(events):
            seen = None
            for minutes in (10, 0):
                now = NOW - timedelta(minutes=minutes)
                rows = roll_call.roll_call(events, github(), [], self.profile, now, seen)
                seen = json.loads(json.dumps(roll_call.remember(rows, seen, now, 0)))
            return [(row["id"], row["chaser"]) for row in rows if row["flagged"]]
        late = [*calls.STARTED, held(100, 60)]
        self.assertEqual(look(late), [("hold/hold-1", PM)])
        self.assertEqual(look([*late, extended(35, 60)]), [])
        self.assertEqual(look([*late, ended(12)]), [("dark/T-1", PM)])     # now the work itself

    def test_a_forgotten_hold_hides_nothing_for_long(self):
        rows = self.rows([*calls.STARTED, held(190, 65)])       # it lapsed 5 minutes ago
        self.assertFalse(rows["dark/T-1"]["stalled"])
        self.assertIn("covers nothing any more", rows["hold/hold-1"]["restart"])
        rows = self.rows([*calls.STARTED, held(190, 40)])
        self.assertStuck(rows["dark/T-1"], "building", "Builder")
        self.assertTrue(rows["hold/hold-1"]["stalled"])
        self.assertHeld(self.ticket([*calls.STARTED, held(190, 40), extended(5, 60)]))      # extended after all

    def test_a_hold_whose_work_is_finished_reminds_nobody(self):
        self.assertNotIn("hold/hold-1", self.rows([*calls.DONE, held(170, 60)]))

    def test_a_worker_still_finishing_is_judged_as_usual(self):
        row = self.ticket([*calls.STARTED, held(150)], workers=[worker()], now=NOW - timedelta(minutes=100))
        self.assertEqual((row["hold"], row["moving"]), (None, True))
        self.assertHeld(self.ticket([*calls.STARTED, held()], workers=[worker(working=False)]))
        self.assertHeld(self.ticket([*calls.STARTED, held()], workers=[worker("exited")]))

    def test_an_incident_and_its_quick_fix_never_wait(self):
        opened = event("incident_opened", 90, design="signin", incident="i1", severity="P1", env="production", sha=A)
        fix = event("tickets_created", 80, design="signin", tickets=["T-5"], quick_fix=True, incident="i1")
        unnamed = [event("incident_opened", 90, design=None, incident="i2", severity="P1", env="production", sha=A),
                   event("tickets_created", 80, design="signin", tickets=["T-5"], quick_fix=True)]
        self.assertTrue(self.rows([*calls.STARTED, *unnamed, project()])["signin/T-5"]["stalled"])
        for one in (project(), held(tickets=["T-5"], design="signin")):
            rows = self.rows([*calls.STARTED, opened, one])
            self.assertStuck(rows["incident/i1"], "incident", "Monitor")
            rows = self.rows([*calls.STARTED, opened, fix, one])
            self.assertTrue(rows["signin/T-5"]["stalled"])
            closed = event("incident_closed", 70, design="signin", incident="i1", resolution="other")
            self.assertFalse(self.rows([*calls.STARTED, opened, fix, closed, one])["signin/T-5"]["stalled"])

    def test_what_goes_on_whatever_is_held(self):
        cancel = event("cancel_requested", 70, reason="no")
        going = event("merged", 65, pr=9, head=A, into=self.profile.branches.production)
        for events, step in (([*calls.STARTED, cancel], "cancelling"), (calls.RELEASED, "released"),
                             ([*calls.RELEASED, event("all_clear", 62, design=None, sha=B, designs=["dark"])], "announcing"),
                             ([*calls.APPROVED, going], "approved")):
            for one in (feature(), project()):
                row = self.idea([*events, one])
                self.assertEqual((row["step"], row["hold"], row["stalled"]), (step, None, True))

    def test_a_question_for_the_owner_stays_theirs(self):
        card = event("card_sent", 70, card="b-1", kind="blocked", ticket="T-1", title="Pick sites", by=PO)
        row = self.ticket([*calls.STARTED, card, project()])
        self.assertEqual((row["holder"], row["hold"]), ("the owner", None))
        self.assertIn("Pick sites", row["wait"])

    def test_a_stopped_crew_is_stopped_not_on_hold(self):
        row = self.ticket([*calls.STARTED, held(), event("crew_state", 50, design=None, state="stopped")])
        self.assertEqual((row["hold"], row["wait"]), (None, "the crew is stopped"))

    def test_the_next_ticket_waits_behind_a_held_one(self):
        events = [*calls.PLANNED[:2], event("tickets_created", 280, tickets=["T-1", "T-2"]), *calls.PLANNED[3:], calls.STARTED[-1]]
        rows = self.rows([*events, held()])
        self.assertIn("comes after T-1, which is on hold", rows["dark/T-2"]["wait"])
        rows = self.rows([*events, held(60, 24 * 60), extended(-20 * 60, 24 * 60)], now=NOW + timedelta(hours=24))
        self.assertHeld(rows["dark/T-1"])
        self.assertIn("has been on hold for over a day", rows["dark/T-2"]["restart"])

    def test_holds_change_nothing_else_the_ledger_says(self):
        for events in (calls.STARTED, calls.ASKED, calls.STAGED, calls.APPROVED):
            more = [*events, held(), extended(50, 60), ended(40)]
            for read in (snapshot.design_states, lambda e: ledger.Board(e).tickets, lambda e: ledger.main_states(self.profile, e)):
                self.assertEqual(read(more), read(events))

    def test_odd_lines_are_left_out(self):
        for wrong in ({"until": "soon"}, {"until": None}, {"tickets": [], "design": None}, {"hold": None}, {"tickets": "T-1", "design": None},
                      {"reason": None}, {"until": "9999-12-31T23:59:59Z"}, {"until": calls.at(-3000)}, {"by": None}, {"tickets": [1, "T-1"]}, {"design": ["dark"]}, {"ts": "yesterday"}, {"ts": calls.at(-60)}):
            with self.subTest(wrong):
                self.assertStuck(self.ticket([*calls.STARTED, held() | wrong]), "building", "Builder")


STARTED_BOTH = [*calls.STARTED, *OTHER]


class Sweep(unittest.TestCase):
    """The Reviewer isn't woken for a version that is on hold."""

    def waiting(self, *events):
        one = {"number": 7, "title": "T-1: Dark", "body": "", "headRefOid": A, "headRefName": "t-1", "baseRefName": "feature/dark",
               "isDraft": False, "updatedAt": calls.at(200)}
        return review_waiting.waiting([one], events, calls.profile().branches, NOW)

    def test_held_versions(self):
        self.assertEqual(self.waiting(*calls.STARTED), [7])
        for one in (held(), feature(), project()):
            self.assertEqual(self.waiting(*calls.STARTED, one), [])
            self.assertEqual(self.waiting(*calls.STARTED, one, ended(5)), [7])
        self.assertEqual(self.waiting(*calls.STARTED, held(190, 40)), [7])

    def test_an_unknown_fix_for_the_live_app_is_reviewed(self):
        one = {"number": 8, "title": "Fix sign-in", "body": "", "headRefOid": B, "headRefName": "hotfix/x", "baseRefName": "main",
               "isDraft": False, "updatedAt": calls.at(200)}
        self.assertEqual(review_waiting.waiting([one], [*calls.STARTED, project()], calls.profile().branches, NOW), [8])

    def test_an_incidents_quick_fix_is_reviewed(self):
        opened = event("incident_opened", 190, incident="i1", severity="P1", env="production", sha=A)
        fix = event("tickets_created", 185, tickets=["T-1"], quick_fix=True, incident="i1")
        self.assertEqual(self.waiting(opened, fix, project()), [7])


class Page(view.ModelCase):
    def at(self, name):
        return sample.at(name, view.NOW / 1000)

    def test_a_paused_piece_beside_a_stale_one(self):
        picture = self.at("paused-beside-stale")
        names = {t["id"]: t["title"] for f in picture["features"] for t in f["tickets"]}
        found = {names[t["id"]]: t for t in picture["live"]}
        for title in ("Rank search results", "Save recent searches"):
            one = found[title]
            self.assertEqual((one["health"], one["wait"], one["late"], one["stuck"]), ("paused", sample.WHY, False, None))
            self.assertEqual((view.NOW - one["healthSince"]) // view.MINUTE, 40)
        self.assertEqual(found["Read shared links"]["health"], "stale")
        self.assertEqual([s["what"] for s in picture["stale"]], ["Read shared links: being built"])
        self.assertIsNone(picture["paused"])

    def test_longer_than_planned_is_still_not_red(self):
        picture = self.at("overdue")
        [one] = [t for t in picture["live"] if t["health"] == "paused"]
        self.assertTrue(one["late"])
        self.assertEqual(picture["stale"], [])

    def test_a_paused_project(self):
        picture = self.at("project-paused")
        self.assertEqual((picture["paused"]["why"], picture["paused"]["late"], picture["state"]), ("the Mac is being updated", False, "working"))
        self.assertEqual({t["health"] for t in picture["live"]}, {"paused", "working"})
        self.assertEqual(picture["stale"], [])

    def test_the_demo_shows_a_pause_that_ends(self):
        self.assertIn("paused", [t["health"] for t in self.at("paused")["live"]])
        self.assertNotIn("paused", [t["health"] for t in self.at("carried-on")["live"]])

    def line(self, kind, minutes, /, **fields):
        return view.ago(kind, minutes, **fields)

    def held(self, minutes=60, planned=120, **fields):
        until = datetime.fromtimestamp(view.NOW / 1000 - (minutes - planned) * 60, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return self.line("hold_started", minutes, **{"hold": "hold-1", "tickets": ["T-1"], "project": False, "reason": WHY,
                                                     "until": until, "by": PM} | fields)

    def dead(self, *events, **readings):
        made = self.line("tickets_created", 300, tickets=["T-1"], by="architect")
        return self.draw(made, view.started(90), *events, **{"orca": view.orca(workers=[view.worker(liveness="exited")])} | readings)

    def test_back_to_normal_by_itself(self):
        self.assertEqual(self.dead(self.held())["live"][0]["health"], "paused")
        self.assertEqual(self.dead(self.held(), self.line("hold_ended", 30, hold="hold-1", by=PM))["live"][0]["health"], "stale")
        self.assertEqual(self.dead(self.held(190, 40))["live"][0]["health"], "stale")        # forgotten

    def test_a_worker_still_finishing_shows_as_working(self):
        busy = view.orca(view.place(agents=[view.agent()]), workers=[view.worker()])
        self.assertEqual(self.dead(self.held(), orca=busy)["live"][0]["health"], "working")

    def test_an_incident_during_a_hold_shows_as_ever(self):
        opened = self.line("incident_opened", 50, incident="i1", severity="P1", env="production", sha=A)
        picture = self.dead(opened, self.held(tickets=[], design=None, project=True, by=PO))
        self.assertTrue(picture["incident"])
        self.assertIn("incident/i1", [s["id"] for s in picture["stale"]])
        self.assertEqual(picture["incident"], self.dead(opened)["incident"])

    def test_a_question_for_the_owner_shows_as_ever(self):
        card = self.line("card_sent", 40, card="b-1", kind="blocked", title="Pick a color", ticket="T-1", by=PM)
        picture = self.dead(card, self.held())
        self.assertEqual((picture["live"][0]["holder"], picture["live"][0]["health"]), ("you", "waiting"))
        self.assertEqual(len(picture["decisions"]), 1)

    def test_a_stopped_crew_shows_as_stopped(self):
        picture = self.dead(self.held(tickets=[], design=None, project=True, by=PO), self.line("crew_state", 30, state="stopped"))
        self.assertEqual((picture["paused"], picture["live"][0]["health"]), (None, "waiting"))


class Command(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.ledger = Path(folder.name) / "ledger.jsonl"
        self.ledger.write_text("".join(json.dumps(e) + "\n" for e in STARTED_BOTH))

    def run_it(self, command, *args):
        out, self.error = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(self.error):
            code = hold.main([command, str(self.ledger), *args])
        self.said = out.getvalue().strip()
        return code

    def start(self, *what, by=PM, time="2h", reason=WHY):
        return self.run_it("start", "--by", by, "--for", time, "--reason", reason, *what)

    def test_start_extend_end(self):
        self.assertEqual((self.start("--ticket", "T-1"), self.said), (0, "hold-1"))
        self.assertEqual((self.start("--ticket", "T-1", "--ticket", "T-9"), self.said), (0, "hold-2"))
        self.assertEqual(self.run_it("extend", "hold-1", "--by", PM, "--for", "3h"), 0)
        self.run_it("list")
        self.assertEqual([(h["hold"], h["covers"], h["overdue"]) for h in json.loads(self.said)],
                         [("hold-1", "T-1", False), ("hold-2", "T-1, T-9", False)])
        self.assertEqual(self.run_it("end", "hold-1", "--by", PO), 0)       # the Product Owner may end any
        self.assertEqual(self.run_it("end", "hold-1", "--by", PM), 2)       # it's over
        lines = [e for e in ledger.load(self.ledger) if e["event"] in ledger.HOLDS]
        self.assertEqual([(e["event"], e["design"]) for e in lines],
                         [("hold_started", "dark"), ("hold_started", None), ("hold_extended", "dark"), ("hold_ended", "dark")])

    def test_only_the_product_owner_holds_the_project(self):
        self.assertEqual(self.start("--project"), 2)
        self.assertIn("owner's own words", self.error.getvalue())
        self.assertEqual(self.start("--project", by=PO), 0)
        self.assertEqual(self.run_it("end", "hold-1", "--by", PM), 2)
        self.assertEqual(self.run_it("extend", "hold-1", "--by", PM, "--for", "1h"), 2)

    def test_refusals_write_nothing(self):
        before = self.ledger.read_text()
        for fields in (dict(time="25h"), dict(time="0h"), dict(time="soon"), dict(reason=" "), dict(reason="x" * 81)):
            self.assertEqual(self.start("--ticket", "T-1", **fields), 2, fields)
        for what in ((), ("--ticket", "T-77"), ("--design", "nothing"), ("--ticket", "T-1", "--design", "dark")):
            self.assertEqual(self.start(*what), 2, what)
        self.assertEqual(self.ledger.read_text(), before)
        self.assertEqual((self.start("--ticket", "T-1", "--ticket", "T-9"), self.start("--ticket", "T-9", "--ticket", "T-1")), (0, 2))
        self.assertEqual((self.start("--design", "dark"), self.start("--design", "dark")), (0, 2))

    def test_the_quick_fix_for_an_incident_cannot_be_held(self):
        for more in (event("incident_opened", 90, incident="i1"), event("tickets_created", 80, tickets=["T-5"], quick_fix=True, incident="i1")):
            with self.ledger.open("a") as file:
                file.write(json.dumps(more) + "\n")
        self.assertEqual(self.start("--ticket", "T-5"), 2)
        self.assertIn("never waits", self.error.getvalue())

    def test_no_other_way_to_write_one(self):
        with self.assertRaisesRegex(ledger.LedgerError, "hold.py start"):
            ledger.checked(json.dumps({"design": "dark", "event": "hold_started"}))
        ledger.checked(json.dumps({"design": None, "event": "nudged", "ticket": None, "step": "hold", "to": PM}))


if __name__ == "__main__":
    unittest.main()
