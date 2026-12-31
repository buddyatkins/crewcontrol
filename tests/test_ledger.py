import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import card  # noqa: E402
import crewcontrol as cc  # noqa: E402
import ledger  # noqa: E402
import snapshot  # noqa: E402
from tests.test_policy import base_profile  # noqa: E402

A, B = "a" * 40, "b" * 40
GOOD = {
    "g1_approved": {"doc": "specs/x.md", "by": "owner"},
    "g2_approved": {"brief": "plans/x-brief.md", "milestone": None, "by": "product_owner"},
    "g3_approved": {"milestone": None, "by": "owner"},
    "hotfix_approved": {"pr": 7, "head": A, "incident": None, "by": "owner"},
    "settled": {"question": "Which?", "answer": "That", "by": "product_owner"},
    "bug_accepted": {"by": "product_owner"},
    "design_reopened": {"by": "product_owner", "reason": "Wants it green"},
    "next_milestone": {"by": "product_owner"},
    "tickets_created": {"tickets": ["T-1", "T-2"], "by": "architect"},
    "ticket_raised": {"ticket": "T-1", "level": "high", "reason": "it touches sign-in", "by": "reviewer"},
    "ticket_marked": {"ticket": "T-1", "xcode": "yes", "for": "the page", "by": "architect"},
    "early_look": {"ticket": "T-1", "pictures": ".crewcontrol/evidence/x/early/", "by": "product_owner"},
    "architect_call": {"ticket": "T-1", "call": "split", "followup": "T-3"},
    "ticket_started": {"ticket": "T-1", "kind": "build", "branch": "t-1", "dispatch": "ctx_1"},
    "ticket_done": {"ticket": "T-9", "by": "release", "note": "The account is made"},
    "review_requested": {"ticket": "T-1", "pr": 7, "head": A, "round": 1},
    "review_started": {"pr": 7, "head": A},
    "readers_drawn": {"ticket": "T-1", "pr": 7, "head": A, "round": 1, "readers": ["correctness", "tests"]},
    "verdict": {"ticket": "T-1", "pr": 7, "head": A, "base_sha": B, "verdict": "PASS", "round": 1},
    "retested": {"pr": 7, "head": A, "base_sha": B},
    "merged": {"pr": 7, "head": A, "into": "feature/x"},
    "staged": {"pr": 8, "sha": A},
    "released": {"pr": 9, "sha": A, "designs": ["x"], "backup": None},
    "rolled_back": {"env": "production", "from": A, "to": B, "reason": "slow", "incident": None},
    "hotfix_released": {"pr": 9, "sha": A, "incident": None},
    "ticket_cancelled": {"ticket": "T-1", "reason": "idea cancelled"},
    "cancel_requested": {"reason": "Not needed"},
    "live_announced": {},
    "dropped": {"pr": None, "stage": "build"},
    "nudged": {"ticket": None, "step": "designing", "to": "Designer"},
    "wrapped_up": {"design": None, "note": "All parked"},
    "live_checks": {"env": "staging", "sha": A, "result": "pass", "run": "https://x"},
    "incident_opened": {"incident": "i", "severity": "P0", "env": "production", "sha": A, "report": "i.md"},
    "incident_closed": {"incident": "i", "resolution": "hotfix"},
    "all_clear": {"env": "production", "sha": A},
    "policy_refused": {"action": "merge", "reason": "No"},
}


def line(kind, /, **fields):
    return {"design": "x", "event": kind} | GOOD[kind] | fields


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.ledger = self.folder / "ledger.jsonl"
        self.damaged = self.folder / "ledger.damaged.jsonl"

    def run_ledger(self, *command):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ledger.main([str(part) for part in command])
        return code, out.getvalue(), err.getvalue()

    def add(self, event, *more):
        return self.run_ledger("add", self.ledger, event if isinstance(event, str) else json.dumps(event), *more)

    def events(self):
        return snapshot.read_ledger(self.ledger)        # the strict reader


class Add(Case):
    def test_every_event_in_its_documented_shape_is_recorded_with_the_time(self):
        self.assertEqual(set(GOOD), set(ledger.FIELDS))
        self.add(line("tickets_created", tickets=["T-9"], setup=["T-9"]))
        profile = self.folder / "draws.toml"        # only the draw needs one
        profile.write_text((ROOT / "examples/profile.toml").read_text().replace("# random_codex_readers", "random_codex_readers"))
        for kind in GOOD:
            with self.subTest(kind):
                more = ("--profile", profile) if kind == "readers_drawn" else ()
                self.assertEqual(self.add(line(kind, extra="kept"), *more)[0], 0)
                event = self.events()[-1]
                self.assertEqual({k: event[k] for k in line(kind)}, line(kind))
                self.assertEqual(event["extra"], "kept")
                self.assertIsNotNone(snapshot.moment(event["ts"]))

    def test_every_required_field_is_required(self):
        for kind, fields in ledger.FIELDS.items():
            for name in [*fields, *(["design"] if kind != "wrapped_up" else [])]:
                with self.subTest(kind=kind, name=name):
                    event = line(kind)
                    del event[name]
                    code, _, error = self.add(event)
                    self.assertEqual(code, 2)
                    self.assertIn(f"{name} is missing", error)
        self.assertFalse(self.ledger.exists())

    def test_levels_are_strict(self):
        self.assertEqual(self.add(line("tickets_created", tickets=["T-1", "T-2"], levels={"T-1": "low", "T-2": "high"}))[0], 0)
        for event in (line("tickets_created", levels={"T-1": "stuck"}), line("tickets_created", levels={"T-1": ["low"]}),
                      line("tickets_created", levels=["low"]), line("tickets_created", levels={}),
                      line("tickets_created", levels={"T-77": "low"}), line("ticket_raised", level="low"),
                      line("ticket_raised", level="stuck"), line("ticket_raised", by="builder"),
                      line("ticket_raised", ticket="T-77"), line("ticket_started", level="tiny"), line("verdict", level="tiny")):
            with self.subTest(event):
                self.assertEqual(self.add(event)[0], 2)
        self.assertEqual(len(self.events()), 1)

    def test_approvals_verdicts_and_versions_are_strict(self):
        for event in (line("g1_approved", by="product_owner"), line("g1_approved", by="Owner"),
                      line("g3_approved", by="product_owner"), line("hotfix_approved", by="product_owner"),
                      line("g2_approved", by="architect"), line("bug_accepted", by="owner"),
                      line("verdict", verdict="pass"), line("verdict", verdict="LGTM"), line("verdict", ticket=None),
                      line("verdict", head=A[:7]), line("verdict", head=A.upper()), line("verdict", base_sha=None),
                      line("verdict", round=0), line("verdict", pr="7"), line("verdict", pr=True),
                      line("merged", head="HEAD"), line("staged", sha=A + "0"), line("released", designs=[]),
                      line("tickets_created", tickets=[]), line("tickets_created", tickets="T-1"),
                      line("ticket_started", kind="start"), line("dropped", stage="live"),
                      line("nudged", step="sleeping"), line("nudged", to="Bob"), line("g1_approved", design="My Idea"),
                      line("g1_approved", design=None), line("wrapped_up", design="x"),
                      line("tickets_created", by="project_manager"), line("tickets_created", setup=["T-3"]),
                      line("tickets_created", setup=[]), line("tickets_created", quick_fix="yes"),
                      line("g2_approved", last="no"), line("merged", merge_back="yes"),
                      line("review_requested", retest="yes"), line("ticket_started", dispatch=None),
                      line("next_milestone", by="owner"), line("design_reopened", reason=""),
                      line("nudged", design=None), line("dropped", stage="staging")):
            with self.subTest(event):
                self.assertEqual(self.add(event)[0], 2)
        self.assertFalse(self.ledger.exists())

    def test_a_take_out_is_dropped_with_its_pull_request(self):
        self.assertIn("pr must be", self.add(line("dropped", stage="staging", pr=None))[2])
        self.assertEqual(self.add(line("dropped", stage="staging", pr=90))[0], 0)

    def test_a_whole_feature_has_no_ticket(self):
        self.assertEqual(self.add(line("verdict", ticket=None, integration=True))[0], 0)
        self.assertEqual(self.add(line("review_requested", ticket=None, integration=True))[0], 0)
        self.assertEqual(self.add(line("review_requested", ticket=None))[0], 2)

    def test_the_optional_facts_are_recorded(self):
        for event in (line("tickets_created", setup=["T-2"], quick_fix=True, milestone="One"),
                      line("g2_approved", milestone="One", last=False), line("merged", merge_back=True),
                      line("review_requested", retest=True), line("nudged", design=None, step="incident", to="Monitor"),
                      line("ticket_started", kind="setup", branch=None, dispatch=None)):
            self.assertEqual(self.add(event)[0], 0, event)
        start = line("ticket_started", kind="setup")
        del start["dispatch"], start["branch"]
        self.add(start)
        self.assertEqual((self.events()[-1]["dispatch"], self.events()[-1]["branch"]), (None, None))

    def test_a_main_ticket_is_never_taken_for_a_work_ticket(self):
        self.assertIn("can't be in tickets too", self.add(line("tickets_created", parent="T-1"))[2])
        self.assertIn("parent must be a ticket key", self.add(line("tickets_created", parent="the idea"))[2])
        self.assertEqual(self.add(line("tickets_created", parent="T-100"))[0], 0)
        self.assertEqual(self.add(line("tickets_created", tickets=["T-3"], parent="T-100"))[0], 0)
        for kind in ("ticket_started", "ticket_cancelled", "review_requested", "verdict", "architect_call", "nudged"):
            with self.subTest(kind):
                self.assertIn("T-100 is the main ticket of x", self.add(line(kind, ticket="T-100"))[2])
        for wrong, words in (({"tickets": ["T-4", "T-100"]}, "is the main ticket of x"),
                             ({"tickets": ["T-4"], "parent": "T-101"}, "the main ticket of x is T-100, not T-101"),
                             ({"tickets": ["T-4"], "parent": "T-100", "design": "y"}, "is the main ticket of x"),
                             ({"tickets": ["T-4"], "parent": "T-1", "design": "y"}, "T-1 is a work ticket")):
            self.assertIn(words, self.add(line("tickets_created", **wrong))[2])
        self.assertEqual(len(self.events()), 2)
        board = ledger.Board(self.events())
        self.assertEqual((list(board.tickets), board.mains), (["T-1", "T-2", "T-3"], {"T-100": "x"}))

    def test_an_undo_is_always_recorded(self):
        self.add(line("tickets_created", parent="T-100"))
        for odd in ({"ticket": ["T-1", "T-2"]}, {"ticket": {"key": "T-1"}}, {"ticket": "T-100"}, {"card": [], "head": [A]}):
            with self.subTest(odd):
                code, _, said = self.add(line("rolled_back", **odd))
                self.assertEqual((code, self.events()[-1]["event"]), (0, "rolled_back"), said)
                self.assertFalse([v for v in self.events()[-1].values() if isinstance(v, (list, dict))])
        ledger.append(self.ledger, lambda _: line("architect_call", call=["drop"]))     # written by hand, long ago
        self.assertEqual(self.add(line("ticket_started"))[0], 0)

    def test_a_main_ticket_cancelled_before_it_was_recorded_can_come_back(self):
        self.add(line("ticket_cancelled", ticket="T-100"))
        self.assertEqual(self.add(line("tickets_created", parent="T-100"))[0], 0)
        self.assertNotIn("T-100", ledger.Board(self.events()).tickets)

    def test_only_a_set_up_ticket_is_done_without_a_pull_request(self):
        self.add(line("tickets_created", setup=["T-2"]))
        code, _, error = self.add(line("ticket_done", ticket="T-1"))
        self.assertEqual(code, 2)
        self.assertIn("isn't a set-up ticket", error)
        self.assertEqual(self.add(line("ticket_done", ticket="T-2"))[0], 0)
        self.assertEqual(ledger.Board(self.events()).tickets["T-2"]["state"], "merged")

    def test_refuses_what_it_does_not_know_and_what_other_scripts_write(self):
        for text in ("{", "[]", "3", '{"event": "aproved"}', '{"design": "x"}', '{"event": ["merged"]}',
                     '{"design": "x", "event": "merged", "pr": NaN}'):
            self.assertEqual(self.add(text)[0], 2, text)
        for kind, script in ledger.OWN_SCRIPT.items():
            code, _, error = self.add({"design": None, "event": kind})
            self.assertEqual(code, 2)
            self.assertIn(script, error)

    def test_the_time_is_always_its_own(self):
        self.add(line("merged", ts="1999-01-01T00:00:00Z"))
        self.assertNotIn("1999", self.events()[0]["ts"])

    def test_odd_line_endings_in_text_do_not_break_other_readers(self):
        self.add(line("policy_refused", reason="one\u2028two\x85three\nfour"))
        self.assertEqual(self.events()[0]["reason"], "one\u2028two\x85three\nfour")

    def test_a_full_disk_leaves_no_half_line(self):
        self.add(line("merged"))
        before = self.ledger.read_bytes()
        with mock.patch("ledger.os.fsync", side_effect=OSError(28, "No space left")):
            self.assertEqual(self.add(line("merged"))[0], 2)
        self.assertEqual(self.ledger.read_bytes(), before)


class PowerCut(Case):
    """A line can be cut off at any byte."""

    def setUp(self):
        super().setUp()
        self.first = ledger.encode({"ts": "2026-12-24T10:00:00Z"} | line("tickets_created"))
        self.last = ledger.encode({"ts": "2026-12-24T10:05:00Z"} | line("settled", answer="Café 👍"))

    def test_cut_off_anywhere_nothing_is_merged_hidden_or_lost(self):
        for cut in range(1, len(self.last)):
            half = self.last[:cut]
            with self.subTest(cut=cut):
                self.damaged.unlink(missing_ok=True)
                self.ledger.write_bytes(self.first + half)
                self.assertEqual(self.add(line("merged"))[0], 0)
                pieces = self.ledger.read_bytes().split(b"\n")
                self.assertEqual(pieces[1], half)
                self.assertEqual(json.loads(pieces[2])["event"], "merged")
                whole_line = cut == len(self.last) - 1      # only its line ending was lost
                if not whole_line:
                    with mock.patch("snapshot.time.sleep"), self.assertRaises(snapshot.SourceError):
                        self.events()
                code, out, _ = self.run_ledger("repair", self.ledger)
                self.assertEqual(code, 0)
                kinds = [e["event"] for e in self.events()]
                if whole_line:
                    self.assertEqual(kinds, ["tickets_created", "settled", "merged"])
                    self.assertFalse(self.damaged.exists())
                else:
                    self.assertEqual(kinds, ["tickets_created", "merged", "ledger_repaired"])
                    self.assertEqual(self.damaged.read_bytes(), half + b"\n")
                    text = half.decode("utf-8", "backslashreplace")
                    self.assertEqual(self.events()[-1]["lines"], [text])
                    self.assertIn(text, out)

    def test_a_card_and_an_idea_survive_a_cut_off_line_too(self):
        self.ledger.write_bytes(self.first + self.last[:20])
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(card.main(["send", str(self.ledger), "--kind", "setup", "--by", "Release",
                                        "--title", "Buy it"]), 0)
        self.assertEqual(self.ledger.read_bytes().split(b"\n")[1], self.last[:20])
        self.run_ledger("repair", self.ledger)
        self.assertEqual([e["event"] for e in self.events()], ["tickets_created", "card_sent", "ledger_repaired"])

    def test_damage_at_the_start_in_the_middle_and_as_the_only_line(self):
        for name, data, left in (("start", b'"ts": 1}\n' + self.first, 2), ("middle", self.first + b"\0\0\0\n" + self.last, 3),
                                 ("only", b'{"ts', 1), ("not an event", b'{"ts": "x"}\n[1]\n' + self.first, 2),
                                 ("not text", b"\xff\xfe\n" + self.first, 2)):
            with self.subTest(name):
                self.ledger.write_bytes(data)
                self.assertEqual(self.run_ledger("repair", self.ledger)[0], 0)
                self.assertEqual(len(self.events()), left)

    def test_repairing_twice_changes_nothing_more(self):
        self.ledger.write_bytes(self.first + b"half\n" + self.last)
        self.run_ledger("repair", self.ledger)
        once = self.ledger.read_bytes(), self.damaged.read_bytes()
        code, out, _ = self.run_ledger("repair", self.ledger)
        self.assertEqual((code, out), (0, "Nothing to repair\n"))
        self.assertEqual((self.ledger.read_bytes(), self.damaged.read_bytes()), once)

    def test_a_repair_cut_short_loses_nothing_and_can_run_again(self):
        self.ledger.write_bytes(self.first + b"half\n")
        before = self.ledger.read_bytes()
        with mock.patch("ledger.os.replace", side_effect=OSError(5, "stopped")):
            self.assertEqual(self.run_ledger("repair", self.ledger)[0], 2)
        self.assertEqual(self.ledger.read_bytes(), before)
        self.assertEqual(self.damaged.read_bytes(), b"half\n")
        self.run_ledger("repair", self.ledger)
        self.assertEqual(self.damaged.read_bytes(), b"half\n")
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), ["ledger.damaged.jsonl", "ledger.jsonl"])

    def test_a_repaired_ledger_is_safe_on_the_disk(self):
        self.ledger.write_bytes(b'{"event": "x"}\n{"half')
        with mock.patch("ledger.folder_to_disk") as saved, mock.patch("ledger.os.replace", wraps=os.replace) as put:
            saved.side_effect = lambda _: self.assertTrue(put.called)
            ledger.repair(self.ledger)
        saved.assert_called_once_with(self.ledger.resolve().parent)

    def test_old_hand_written_lines_are_left_exactly_as_they_were(self):
        old = b'{"event":"g1_approved","design":"x","ts":"yesterday"}\r\n{"event": "odd"}\n'
        self.ledger.write_bytes(old + b"half")
        self.run_ledger("repair", self.ledger)
        self.assertTrue(self.ledger.read_bytes().startswith(old))

    def test_a_line_added_while_the_ledger_is_being_repaired_is_kept(self):
        self.ledger.write_bytes(self.first + b"half\n")
        real, waiting = os.replace, []

        def slow_replace(source, target):
            waiting.append(threading.Thread(target=ledger.append, args=(self.ledger, lambda events: line("merged"))))
            waiting[0].start()
            waiting[0].join(0.3)        # it now waits for the old file
            real(source, target)

        with mock.patch("ledger.os.replace", slow_replace):
            ledger.repair(self.ledger)
        waiting[0].join(10)
        self.assertEqual([e["event"] for e in self.events()], ["tickets_created", "ledger_repaired", "merged"])

    def test_bots_adding_at_once_all_get_their_line(self):
        runs = [subprocess.Popen([sys.executable, str(ROOT / "scripts/ledger.py"), "add", str(self.ledger),
                                  json.dumps(line("merged", pr=n))], stdout=subprocess.DEVNULL) for n in range(1, 9)]
        self.assertEqual({run.wait(30) for run in runs}, {0})
        self.assertEqual({e["pr"] for e in self.events()}, set(range(1, 9)))


FAKE = """#!%s
import json, os, sys
with open(os.environ["FAKE_LOG"], "a") as log:
    body = sys.stdin.read() if "--body-file" in sys.argv else None
    log.write(json.dumps([sys.argv[1:], body]) + "\\n")
answer = json.load(open(os.environ["FAKE_ANSWERS"]))
for start, (code, reply) in answer.items():
    if " ".join(sys.argv[1:]).startswith(start):
        print(reply if isinstance(reply, str) else json.dumps(reply))
        sys.exit(code)
print(json.dumps({"ok": True, "result": {}}))
""" % sys.executable


class LinearCase(Case):
    linear = {"team": "T", "workspace": "w-1", "states": {"fixing": "Rework"}}

    def setUp(self):
        super().setUp()
        tools = self.folder / "bin"
        tools.mkdir()
        (tools / "orca").write_text(FAKE)
        (tools / "orca").chmod(0o755)
        self.log, self.answers = self.folder / "log", self.folder / "answers"
        self.answers.write_text("{}")
        patch = mock.patch.dict(os.environ, {"PATH": f"{tools}:{os.environ['PATH']}", "FAKE_LOG": str(self.log),
                                             "FAKE_ANSWERS": str(self.answers)})
        patch.start()
        self.addCleanup(patch.stop)
        self.profile = cc.parse_profile(base_profile() | {"linear": self.linear})
        patch = mock.patch("ledger.cc.load_profile", lambda path: self.profile)
        patch.start()
        self.addCleanup(patch.stop)

    def record(self, *events):
        """Lines that were there already."""
        for event in events:
            ledger.append(self.ledger, lambda _: event)

    def calls(self):
        found = [json.loads(text) for text in self.log.read_text().splitlines()] if self.log.exists() else []
        self.log.unlink(missing_ok=True)
        return found

    def shown(self, event):
        """What adding a line did in Linear: {ticket: state}, {ticket: comment}. Each command names the workspace."""
        code, _, warnings = self.add(event, "--profile", "p.toml")
        self.assertEqual((code, warnings), (0, ""))
        states, comments = {}, {}
        for command, body in self.calls():
            if command[1] == "status":
                self.assertEqual(command[:3] + [command[4], *command[6:]],
                                 ["linear", "status", "set", "--to", "--workspace", "w-1", "--json"])
                states[command[3]] = command[5]
            else:
                self.assertEqual(command[:3] + command[4:], ["linear", "comment", "add", "--body-file", "-", "--workspace", "w-1", "--json"])
                self.assertNotIn(command[3], comments)
                comments[command[3]] = body
        return states, comments


class Mirror(LinearCase):
    def test_each_step_sets_the_state_and_says_who_is_next(self):
        path = [
            (line("tickets_created", tickets=["T-1"]), "Todo", "Project Manager"),
            (line("ticket_started"), "In Progress", "Reviewer"),
            (line("review_requested"), "In Review", "Next: the Reviewer"),
            (line("review_started"), "In Review", None),
            (line("verdict", verdict="FIX"), "Rework", "Next: the Builder"),
            (line("ticket_started", kind="fix"), "Rework", "Next: the Reviewer"),
            (line("verdict", verdict="FIX", head=B, round=2), "Rework", "Next: the Architect"),
            (line("architect_call", call="change_approach"), "Rework", "Next: the Builder"),
            (line("verdict", head="c" * 40, round=3), "In Review", "Project Manager merges it"),
            (line("retested"), "In Review", "Project Manager merges it"),
            (line("merged"), "Done", "Project Manager"),
        ]
        for event, state, who in path:
            with self.subTest(event=event["event"], kind=event.get("kind"), verdict=event.get("verdict")):
                states, comments = self.shown(event)
                self.assertEqual(states, {"T-1": state})
                if who is None:
                    self.assertEqual(comments, {})
                    continue
                self.assertTrue(comments["T-1"].startswith("Save point: "))
                self.assertIn(who, comments["T-1"])
                if event.get("pr"):
                    self.assertIn("#7", comments["T-1"])

    def test_a_fix_found_in_a_retest_goes_back_to_the_builder(self):
        other = [line("verdict", verdict="FIX", head="c" * 40), line("verdict", verdict="FIX", head=B), line("architect_call")]
        self.record(line("tickets_created", tickets=["T-1"]), *other, line("verdict"))
        self.assertIn("Next: the Builder", self.shown(line("verdict", verdict="FIX"))[1]["T-1"])

    def test_a_version_that_only_failed_the_full_check_is_no_failed_review(self):
        failed, first = line("verdict", verdict="FIX", check_failed=True), line("verdict", verdict="FIX", head=B)
        self.assertEqual(ledger.failed_versions([first, failed], "T-1"), {(7, B)})
        self.assertFalse(ledger.out_of_rounds([first, failed], "T-1", 2))
        self.assertTrue(ledger.out_of_rounds([first, failed | {"check_failed": False}], "T-1", 2))
        # A design-level problem is one, whatever the check said.
        self.assertEqual(ledger.failed_versions([failed | {"verdict": "BLOCK"}], "T-1"), {(7, A)})
        self.record(line("tickets_created", tickets=["T-1"]), first)
        self.assertIn("Next: the Builder", self.shown(failed)[1]["T-1"])

    def test_a_set_up_ticket_is_the_release_bots(self):
        self.record(line("tickets_created", tickets=["T-1"], setup=["T-1"]))
        for event, state, who in ((line("ticket_started", kind="setup"), "In Progress", "the Release bot started this"),
                                  (line("verdict", verdict="FIX"), "Rework", "Next: the Release bot"),
                                  (line("architect_call"), "Rework", "Next: the Release bot"),
                                  (line("ticket_done", ticket="T-1"), "Done", "The account is made")):
            states, comments = self.shown(event)
            self.assertEqual(states, {"T-1": state})
            self.assertIn(who, comments["T-1"])
            self.assertNotIn("Builder", comments["T-1"])

    def test_a_retest_and_an_accepted_ticket_go_to_the_reviewer(self):
        self.record(line("review_requested"), line("verdict", verdict="BLOCK"))
        for event in (line("architect_call", call="accept_with_followup"), line("review_requested", retest=True)):
            states, comments = self.shown(event)
            self.assertEqual(states, {"T-1": "In Review"})
            self.assertIn("Next: the Reviewer", comments["T-1"])
        self.assertIn("tested again", comments["T-1"])

    def test_it_stops_asking_when_linear_is_rate_limited(self):
        self.record(line("tickets_created", tickets=[f"T-{n}" for n in range(1, 41)]))
        refused = {"ok": False, "error": {"code": "linear_rate_limited", "message": "Try again later"}}
        self.answers.write_text(json.dumps({"linear": [1, refused]}))
        self.assertIn("Try again later", self.add(line("dropped"), "--profile", "p")[2])
        self.assertEqual(len(self.calls()), 1)

    def test_a_block_goes_to_the_architect_at_once(self):
        self.assertIn("Next: the Architect", self.shown(line("verdict", verdict="BLOCK"))[1]["T-1"])

    def test_cancelling(self):
        self.record(line("tickets_created", tickets=["T-1", "T-2", "T-3"]), line("review_requested"), line("merged"))
        self.assertEqual(self.shown(line("ticket_cancelled", ticket="T-2"))[0], {"T-2": "Canceled"})
        self.record(line("tickets_created", design="other", tickets=["T-9"]))
        states, comments = self.shown(line("dropped"))      # T-1 is merged, T-2 cancelled, T-9 another idea's
        self.assertEqual(states, {"T-3": "Canceled"})
        self.assertIn("cancelled", comments["T-3"])
        self.record(line("ticket_started", ticket="T-4"))
        self.assertEqual(self.shown(line("architect_call", ticket="T-4", call="drop"))[0], {"T-4": "Canceled"})

    def test_a_finished_ticket_never_goes_back(self):
        self.record(line("review_requested"), line("merged"))
        self.assertEqual(self.shown(line("verdict", verdict="FIX")), ({}, {}))
        self.assertEqual(self.shown(line("tickets_created", tickets=["T-1", "T-2"]))[0], {"T-2": "Todo"})

    def test_a_cancelled_ticket_can_name_its_replacement_later(self):
        self.record(line("tickets_created", tickets=["T-1", "T-3"], setup=["T-3"]), line("ticket_done", ticket="T-3"),
                    line("ticket_cancelled", reason="Not needed"))
        self.assertEqual(ledger.set_up_only(self.events()), {"x": ("cancelled", False)})
        self.assertEqual(self.add(line("ticket_cancelled", reason="replaced by T-3"))[0], 0)
        self.assertEqual(ledger.set_up_only(self.events()), {"x": ("done", False)})

    def test_lines_about_no_ticket_are_not_shown(self):
        self.assertEqual(self.shown(line("merged", pr=99)), ({}, {}))
        self.assertEqual(self.shown(line("verdict", ticket=None, integration=True, pr=8)), ({}, {}))
        self.assertEqual(self.shown(line("g1_approved")), ({}, {}))
        self.assertEqual(self.shown(line("nudged", ticket="T-1")), ({}, {}))

    def test_a_linear_failure_is_a_warning_and_the_line_stays(self):
        refused = {"ok": False, "error": {"code": "x", "message": "No state called Rework"}}
        self.answers.write_text(json.dumps({"linear status": [1, refused]}))
        code, _, warning = self.add(line("ticket_started"), "--profile", "p")
        self.assertEqual((code, len(self.events())), (0, 1))
        self.assertIn("No state called Rework", warning)
        self.assertEqual(len(self.calls()), 2)      # the comment is still tried
        self.answers.write_text(json.dumps({"linear": [0, "not json"]}))
        self.assertIn("Warning", self.add(line("ticket_started"), "--profile", "p")[2])

    def test_no_orca_a_slow_one_and_a_broken_profile_are_warnings_too(self):
        for problem in (FileNotFoundError(2, "No such file"), subprocess.TimeoutExpired("orca", 20)):
            with mock.patch("ledger.subprocess.run", side_effect=problem) as run:
                code, _, warning = self.add(line("ticket_started"), "--profile", "p")
            self.assertEqual((code, run.call_count), (0, 1))        # it doesn't wait for every command
            self.assertIn("Warning", warning)
            self.assertIn("timeout", run.call_args.kwargs)
        with mock.patch("ledger.cc.load_profile", side_effect=cc.PolicyError("Unknown setting 'x'")):
            code, _, warning = self.add(line("merged"), "--profile", "p")
        self.assertEqual(code, 0)
        self.assertIn("Unknown setting", warning)
        self.assertEqual(self.events()[-1]["event"], "merged")

    def test_without_a_linear_section_nothing_is_called(self):
        self.profile = cc.parse_profile(base_profile())
        self.assertEqual(self.shown(line("ticket_started")), ({}, {}))

    def test_a_refused_line_changes_nothing_in_linear(self):
        self.assertEqual(self.add(line("ticket_started", kind="x"), "--profile", "p")[0], 2)
        self.assertEqual(self.calls(), [])


class MainTicket(LinearCase):
    """Its state in Linear follows the idea. T-100 is the main ticket of x."""
    LIVE = {"environments": {"production": {"url": "https://x.example"}}}

    def hosted(self):
        self.profile = cc.parse_profile(base_profile() | {"linear": self.linear} | self.LIVE)

    def main(self, *events):
        """The states the main ticket got, one per line added. It never gets a comment."""
        found = []
        for event in events:
            states, comments = self.shown(event)
            self.assertNotIn("T-100", comments)
            found.append(states.get("T-100"))
        return found

    BUILT = [line("tickets_created", parent="T-100"), line("g2_approved"), line("ticket_started"),
             line("review_requested"), line("verdict"), line("merged"), line("ticket_started", ticket="T-2"),
             line("merged", ticket="T-2", pr=6), line("merged", pr=8, into="develop"), line("staged")]

    def test_from_the_first_start_to_live(self):
        self.hosted()
        self.assertEqual(self.main(*self.BUILT), ["Todo", None, "In Progress", *[None] * 7])
        self.assertEqual(self.main(line("g3_approved"), line("released"), line("all_clear"), line("live_announced")),
                         [None, None, None, "Done"])
        # More work on it opens it again, and an undo does too.
        self.assertEqual(self.main(line("rolled_back"), line("tickets_created", tickets=["T-3"], parent="T-100")),
                         ["In Progress", None])

    def test_without_hosting_the_final_ok_is_the_end(self):
        self.assertEqual(self.main(*self.BUILT, line("g3_approved"))[-2:], [None, "Done"])

    def test_not_done_while_a_milestone_is_left(self):
        self.record(line("tickets_created", tickets=["T-1"], parent="T-100"),
                    line("g2_approved", milestone="One", last=False), line("ticket_started"), line("merged", ticket="T-1"),
                    line("merged", pr=8, into="develop"), line("staged"))
        later = [line("g3_approved"), line("next_milestone"), line("tickets_created", tickets=["T-2"], parent="T-100"),
                 line("g2_approved", milestone="Two", last=True), line("ticket_started", ticket="T-2"),
                 line("merged", ticket="T-2", pr=9), line("staged", pr=10)]
        self.assertEqual(self.main(*later), [None] * 7)
        self.assertEqual(self.main(line("g3_approved")), ["Done"])

    def test_dropped_with_the_idea_and_back_again(self):
        self.record(*self.BUILT[:3])
        self.assertEqual(self.main(line("cancel_requested")), [None])
        states, comments = self.shown(line("dropped"))
        self.assertEqual(states, {"T-1": "Canceled", "T-2": "Canceled", "T-100": "Canceled"})
        self.assertEqual(self.main(line("tickets_created", design="y", tickets=["T-8"])), [None])
        self.assertEqual(self.main(line("tickets_created", tickets=["T-9"], parent="T-100")), ["In Progress"])

    def test_a_quick_fix_beside_a_finished_idea_changes_nothing(self):
        self.record(*self.BUILT, line("g3_approved"))
        self.assertEqual(self.main(line("tickets_created", tickets=["T-7"], parent="T-100", quick_fix=True),
                                   line("ticket_started", ticket="T-7")), [None, None])

    def test_a_failure_is_only_a_warning(self):
        self.record(*self.BUILT[:2])
        refused = {"ok": False, "error": {"code": "x", "message": "No such state"}}
        self.answers.write_text(json.dumps({"linear": [1, refused]}))
        code, _, warning = self.add(line("ticket_started"), "--profile", "p")
        self.assertEqual((code, self.events()[-1]["event"]), (0, "ticket_started"))
        self.assertIn("T-100 isn't fully updated", warning)

    def test_as_the_bots_run_it(self):
        """Started as a program, not imported."""
        profile = self.folder / "p.toml"
        text = (ROOT / "examples/profile.toml").read_text()
        profile.write_text(text.replace("# [linear]", "[linear]").replace("# team =", "team ="))
        done = subprocess.run([sys.executable, str(ROOT / "scripts/ledger.py"), "add", str(self.ledger),
                               json.dumps(line("tickets_created", parent="T-100")), "--profile", str(profile)],
                              capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertIn(["linear", "status", "set", "T-100", "--to", "Todo", "--json"], [c for c, _ in self.calls()])


class Sync(LinearCase):
    def setUp(self):
        super().setUp()
        self.record(line("tickets_created", tickets=["T-1", "T-2", "T-3", "T-4", "T-5"]),
                    line("review_requested"), line("merged"),
                    line("ticket_started", ticket="T-2"), line("review_requested", ticket="T-3", pr=9),
                    line("ticket_cancelled", ticket="T-5"))

    def sync(self, states=None, **result):
        issues = [{"identifier": key, "state": state if isinstance(state, dict) else {"name": state}}
                  for key, state in (states or {}).items()]
        self.answers.write_text(json.dumps({"linear list-issues": [0, {
            "ok": True, "result": {"issues": issues, "truncated": False, "meta": {"partial": False}} | result}]}))
        code, out, error = self.run_ledger("sync", "p", self.ledger)
        calls = [command for command, _ in self.calls()]
        self.assertEqual([c for c in calls if c[1] == "list-issues"],
                         [["linear", "list-issues", "--team", "T", *(("--workspace", "w-1") if self.profile.linear.workspace else ()),
                           "--json"]])
        return code, out + error, {c[3]: c[5] for c in calls if c[1] == "status"}

    def test_corrects_only_what_is_behind_with_one_read(self):
        code, out, changed = self.sync({"T-1": "In Review", "T-2": "Todo", "T-3": "in review", "T-4": "Todo",
                                        "T-5": "Todo", "T-99": "Todo"})
        self.assertEqual((code, changed), (0, {"T-1": "Done", "T-2": "In Progress", "T-5": "Canceled"}))
        self.assertIn("T-1: In Review → Done", out)

    def test_a_ticket_that_moved_on_meanwhile_is_left_alone(self):
        real = ledger.linear

        def slow(settings, *command, body=None):
            answer = real(settings, *command, body=body)
            if command[0] == "list-issues":
                self.record(line("merged", ticket="T-3", pr=9))
            return answer
        with mock.patch("ledger.linear", slow):
            code, out, changed = self.sync({"T-1": "Done", "T-2": "Todo", "T-3": "Todo", "T-4": "Todo"})
        self.assertEqual((code, changed), (0, {"T-2": "In Progress"}))
        self.assertIn("T-3 moved on", out)

    def test_never_moves_a_closed_or_started_ticket_back(self):
        code, out, changed = self.sync({"T-1": "Done", "T-2": "Done", "T-3": "Canceled", "T-4": "In Progress",
                                        "T-5": {"name": "Shipped", "type": "completed"}})
        self.assertEqual((code, changed), (0, {}))
        self.assertEqual(out.count("Left alone"), 4)

    def test_says_so_when_the_list_is_empty_or_cut_short(self):
        code, out, changed = self.sync()
        self.assertEqual((code, changed), (1, {}))
        self.assertIn("none of the ledger's 5 tickets in team T of workspace w-1", out)
        self.assertIn("orca linear team list", out)
        behind = {"T-1": "Todo"}
        for result in ({"truncated": True}, {"meta": {"partial": True}}, {"issues": None}):
            with self.subTest(result):
                code, out, changed = self.sync(behind, **result)
                self.assertEqual((code, changed), (1, {}))
                self.assertIn("Nothing was changed", out)

    def test_says_which_tickets_are_missing(self):
        code, out, _ = self.sync({"T-1": "Done", "T-2": "In Progress", "T-3": "In Review"})
        self.assertEqual(code, 1)
        self.assertIn("T-4 isn't in that Linear team", out)
        self.assertNotIn("T-5", out)

    def test_when_only_other_tickets_are_there(self):
        code, out, changed = self.sync({"T-98": "Todo", "T-99": "Done"})
        self.assertEqual((code, changed), (1, {}))
        self.assertIn("none of the ledger's 5 tickets", out)
        self.assertNotIn("T-98", out)

    def test_the_main_ticket_is_corrected_too(self):
        self.record(line("tickets_created", tickets=["T-6"], parent="T-100"))
        good = {"T-1": "Done", "T-2": "In Progress", "T-3": "In Review", "T-4": "Todo", "T-5": "Canceled", "T-6": "Todo"}
        self.assertEqual(self.sync(good | {"T-100": "Todo"})[2], {"T-100": "In Progress"})
        # Undone while Linear was down: only the ledger says where a main ticket is.
        self.assertEqual(self.sync(good | {"T-100": "Done"})[2], {"T-100": "In Progress"})
        self.assertIn("T-100 isn't in that Linear team", self.sync(good)[1])

    def test_without_a_workspace_in_the_profile(self):
        self.profile = cc.parse_profile(base_profile() | {"linear": {"team": "T"}})
        code, _, changed = self.sync({"T-1": "Done", "T-2": "Todo", "T-3": "In Review", "T-4": "Todo"})
        self.assertEqual((code, changed), (0, {"T-2": "In Progress"}))
        self.assertIn("the workspace Orca has selected", self.sync()[1])

    def test_a_damaged_ledger_is_repaired_first(self):
        with self.ledger.open("a") as handle:
            handle.write('{"half')
        code, _, error = self.run_ledger("sync", "p", self.ledger)
        self.assertEqual((code, self.calls()), (2, []))
        self.assertIn("repair", error)


if __name__ == "__main__":
    unittest.main()
