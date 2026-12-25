import contextlib
import copy
import functools
import io
import json
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "takeover")]
import backlog  # noqa: E402

SHA = "a" * 40
STATES = {"Triage": "triage", "Backlog": "backlog", "Todo": "unstarted", "In Progress": "started", "Shipped": "completed",
          "Dropped": "canceled", "Duplicate": "duplicate"}
CODE = {"src/export.py": "one\ntwo\nthree\n"}


real_run = subprocess.run


class Cut(BaseException):
    """The computer went off."""


class World:
    """A Linear workspace behind a fake orca, a fake gh and a fake git. Everything runs in this process."""

    def __init__(self):
        self.tickets, self.next, self.lock = {}, 900, threading.Lock()
        self.calls, self.writes, self.cut, self.fail = [], 0, None, {}
        self.auto_duplicate, self.quota, self.deaf, self.partial = True, False, False, {}
        self.pulls, self.gh_works, self.clock, self.busy, self.most_busy = [], True, 0, 0, 0
        self.ignores_parent_filter, self.capped, self.moved, self.mixed = False, 200, {}, False

    def add(self, key, title=None, state="Todo", parent=None, priority=0, updated=1, **more):
        self.tickets[key] = {"title": title or f"Ticket {key}", "state": state, "parent": parent, "priority": priority,
                             "labels": [], "description": f"Text of {key}", "comments": [], "duplicate_of": None,
                             "blocked_by": [], "archived": False, "created": "2026-01-01T00:00:00.000Z",
                             "updated": f"2026-02-{updated:02d}T00:00:00.000Z"} | more

    def picture(self):
        """What undo has to bring back: everything but comments, dates and main tickets that were cancelled."""
        return {key: {name: part for name, part in t.items() if name not in ("comments", "updated")}
                for key, t in self.tickets.items() if not (t["description"].startswith(backlog.MAIN) and t["state"] == "Dropped")}

    def mains(self):
        return [key for key, t in self.tickets.items() if t["description"].startswith(backlog.MAIN)]

    # What Orca really answers, taken from a real workspace. It never says which ticket another one is under.

    @staticmethod
    @functools.lru_cache(None)
    def uuid(text):
        return str(uuid.uuid5(uuid.NAMESPACE_URL, text))

    def shown(self, key):
        t = self.tickets[key]
        return {"id": self.uuid(key), "identifier": key, "title": t["title"], "url": f"https://linear.example/{key}",
                "description": t["description"],
                "state": {"name": t["state"], "type": STATES[t["state"]], "color": "#fff", "id": self.uuid(t["state"])},
                "team": {"id": self.uuid("team"), "name": "Recipes", "key": "APP", "color": "#fff"},
                "project": None, "cycle": None, "assignee": None,
                "labels": [{"id": self.uuid(label), "name": label, "color": "#fff"} for label in t["labels"]],
                "priority": t["priority"], "priorityLabel": backlog.PRIORITY[t["priority"]].capitalize(), "estimate": None,
                "dueDate": None, "branchName": f"someone/{key.lower()}", "createdAt": t["created"], "updatedAt": t["updated"]}

    def under(self, key, depth):
        """The children, each with its own inside it. At the last level Orca only says that there may be more."""
        found = []
        for child in [k for k, t in self.tickets.items() if t["parent"] == key]:
            deeper = self.under(child, depth - 1) if depth > 1 else []
            found.append(self.shown(child) | ({"children": deeper} if deeper else {}) | {"mayHaveMore": depth == 1})
        return found

    def related(self, key):
        def one(kind, direction, relationship, other):
            return {"id": self.uuid(f"{key}{other}"), "type": kind, "direction": direction, "relationship": relationship,
                    "relatedIssue": {"id": self.uuid(other), "identifier": other, "title": self.tickets[other]["title"],
                                     "url": f"https://linear.example/{other}"}}
        t = self.tickets[key]
        return [one("blocks", "inbound", "blockedBy", other) for other in t["blocked_by"]] \
            + [one("blocks", "outbound", "blocks", k) for k, other in self.tickets.items() if key in other["blocked_by"]] \
            + ([one("duplicate", "outbound", "duplicateOf", t["duplicate_of"])] if t["duplicate_of"] else []) \
            + [one("duplicate", "inbound", "duplicatedBy", k) for k, other in self.tickets.items() if other["duplicate_of"] == key]

    # ---- the commands

    def run(self, command, **options):
        if command[0] == "git":
            name = command[-1].partition(":")[2]
            found = CODE.get(name)
            return SimpleNamespace(returncode=0 if found else 128, stdout=(found or "").encode(), stderr=b"")
        if command[0] == "gh":
            return SimpleNamespace(returncode=0 if self.gh_works else 1, stdout=json.dumps(self.pulls), stderr="")
        assert command[:2] == ["orca", "linear"] and command[-3:] == ["--workspace", "w-1", "--json"], command
        with self.lock:
            self.busy += 1
            self.most_busy = max(self.busy, self.most_busy)
        try:
            with self.lock:
                self.calls.append(command[2:-3])
                return self.answer(command[2:-3], options.get("input") or "")
        finally:
            with self.lock:
                self.busy -= 1

    def answer(self, command, body):
        words = " ".join(command)
        for start, errors in self.fail.items():
            if words.startswith(start) and errors:
                return self.refuse(errors.pop(0))
        if command[0] in ("team", "list-issues", "issue"):
            result = self.read(command)
            return result if isinstance(result, SimpleNamespace) else self.good(result)
        if self.cut == ("before", self.writes):
            self.cut = None
            raise Cut
        result = self.write(command, body)
        if isinstance(result, SimpleNamespace):
            return result
        self.writes += 1
        if self.cut == ("after", self.writes - 1):
            self.cut = None
            raise Cut
        return self.good(result)

    @staticmethod
    def good(result):
        return SimpleNamespace(returncode=0, stdout=json.dumps({"ok": True, "result": result}), stderr="")

    @staticmethod
    def refuse(code, **more):
        return SimpleNamespace(returncode=1, stderr="", stdout=json.dumps(
            {"ok": False, "error": {"code": code, "message": f"refused: {code}"} | more}))

    def missing(self):
        return self.refuse("linear_network_error", message="Entity not found: Issue")

    @staticmethod
    def option(command, name):
        return command[command.index(name) + 1] if name in command else None

    def read(self, command):
        if command[:2] == ["team", "states"]:
            return {"team": {"id": self.uuid("team"), "name": "Recipes", "key": "APP", "workspace": {"id": "w-1", "name": "R"}},
                    "states": [{"id": self.uuid(n), "name": n, "type": t, "color": "#fff", "position": i}
                               for i, (n, t) in enumerate(STATES.items())], "meta": {"workspaceId": "w-1", "returned": len(STATES)}}
        if command[0] == "list-issues":
            keys = [k for k, t in self.tickets.items() if (k.startswith("APP-") or self.mixed)
                    and ("--include-archived" in command or not t["archived"])]
            above = self.option(command, "--parent-id")
            if above and not self.ignores_parent_filter:
                keys = [k for k in keys if self.tickets[k]["parent"] == (None if above == "null" else above)]
            return {"issues": [self.shown(key) | {"workspace": {"id": "w-1", "name": "R"}} for key in keys], "truncated": False,
                    "meta": {"limit": None, "returned": len(keys), "hasMore": False, "orderBy": "updatedAt", "workspaceId": "w-1",
                             "partial": False, "workspaceErrors": []}} | self.partial
        key = self.moved.get(command[1], command[1])
        if key not in self.tickets:
            return self.missing()
        t, depth = self.tickets[key], int(self.option(command, "--depth") or 2)

        def number(items):
            return sum(1 + number(item.get("children", [])) for item in items)
        children = self.under(key, depth)
        every, children = number(children), children[:self.capped]
        parts = {"comments": copy.deepcopy(t["comments"]), "children": children, "relations": self.related(key), "attachments": []}
        full = every > self.capped
        sections = {name: {"returned": len(part), "cap": 100, "capReached": False, "hasMore": False} for name, part in parts.items()}
        sections["comments"] |= {"cap": 500, "capReached": bool(t.get("cut")), "hasMore": bool(t.get("cut"))}
        sections["children"] = {"returned": min(every, self.capped), "cap": self.capped, "capReached": full,
                                "mayHaveMore": full or bool(children)}
        return {"issue": self.shown(key) | {"creator": {"id": self.uuid("me"), "displayName": "Someone", "avatarUrl": None}},
                "meta": {"requested": {"id": key, "current": False, "workspaceId": "w-1", "depth": depth, "include": {
                             name: f"--{name}" in command for name in (*parts, "activity")}},
                         "resolved": {"id": self.uuid(key), "identifier": key, "workspaceId": "w-1", "workspaceName": "R"},
                         "partial": False, "includeErrors": [], "sections": sections},
                **{name: part for name, part in parts.items() if f"--{name}" in command}}

    @staticmethod
    def said(name, body):
        return {"id": name, "body": body, "bodyTruncated": False, "createdAt": "2026-03-01T00:00:00.000Z",
                "updatedAt": "2026-03-01T00:00:00.000Z", "parentId": None,
                "user": {"id": "u", "displayName": "Someone", "avatarUrl": None}}

    def write(self, command, body):
        def option(name):
            return self.option(command, name)
        if self.deaf:
            return {}
        self.clock += 1
        if command[0] == "create":
            if self.quota:
                return self.refuse("linear_error", message="Usage limit exceeded")
            self.next += 1
            key = f"APP-{self.next}"
            self.add(key, option("--title"), option("--state"), description=body)
            return {"issue": {"identifier": key}}
        key = command[1] if command[0] == "save-issue" else command[2]
        if key not in self.tickets or self.option(command, "--parent-id") not in (None, "null", *self.tickets):
            return self.missing()
        ticket = self.tickets[key]
        ticket["updated"] = f"2026-03-01T00:00:{self.clock % 60:02d}.000Z"
        if command[:2] == ["comment", "add"]:
            ticket["comments"].append(self.said(f"c{self.clock}", body))
        elif command[:2] == ["status", "set"]:
            assert option("--to") in STATES
            ticket["state"] = option("--to")
        elif command[:2] == ["priority", "set"]:
            ticket["priority"] = backlog.PRIORITY.index(option("--to"))
        elif command[0] == "save-issue":
            assert command[2:3] == ["--parent-id"] and len(command) == 4
            ticket["parent"] = None if command[3] == "null" else command[3]
        elif command[0] == "relation":
            assert option("--type") == "duplicate-of"
            ticket["duplicate_of"] = option("--related") if command[1] == "add" else None
            if command[1] == "add" and self.auto_duplicate:
                ticket["state"] = "Duplicate"
        else:
            raise AssertionError(command)
        return {}


def judged(key, verdict="keep", **more):
    base = {"key": key, "verdict": verdict, "feature": "export" if verdict == "keep" else None, "why": f"Because {key}",
            "evidence": [] if verdict == "keep" else ["src/export.py:2"], "of": None, "priority": None, "flags": [], "question": None}
    return base | more


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.app = Path(folder.name) / "recipe-box"
        self.base = self.app / ".crewcontrol" / "takeover"
        self.backlog = self.base / "backlog"
        self.base.mkdir(parents=True)
        self.state()
        self.world = World()
        self.slept = []
        for patch in (mock.patch("backlog.subprocess.run", lambda *a, **k: self.world.run(*a, **k)),
                      mock.patch("backlog.time.sleep", self.slept.append), mock.patch("ledger.to_disk", lambda handle: None)):
            patch.start()
            self.addCleanup(patch.stop)

    def state(self, **more):
        (self.base / "state.json").write_text(json.dumps({
            "version": 1, "name": "Recipe box", "slug": "recipe-box", "repository": "acme/recipe-box", "production_sha": SHA,
            "last_pr": 41, "linear": {"team": "APP", "workspace": "w-1"}, "confirmed": None, "finished": None} | more))

    def confirm(self, tasks=True, **more):
        plan = self.backlog / "changes.json"
        yes = {"at": "2026-12-24T10:00:00Z", "tasks": tasks, "fingerprint": backlog.fingerprint(plan) if plan.exists() else None}
        self.state(confirmed=yes, **more)

    def do(self, command, *more, code=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            result = backlog.main([command, str(self.app), *more])
        if code is not None:
            self.assertEqual(result, code, out.getvalue())
        return out.getvalue()

    def tickets(self):
        return {t["key"]: t for t in json.loads((self.backlog / "tickets.json").read_text())}

    def batches(self):
        return {p.stem: p.read_text() for p in (self.backlog / "batches").iterdir()}

    def judge(self, *lines, features=None, second=None):
        """Put each line in the file of its batch."""
        folder = self.backlog / "judged"
        folder.mkdir(exist_ok=True)
        files = {}
        for number, text in self.batches().items():
            keys = [t["key"] for t in json.loads(text)["tickets"]]
            files[number] = [line for line in lines if line["key"] in keys]
        for number, found in files.items():
            (folder / f"{number}.jsonl").write_text("".join(json.dumps(line) + "\n" for line in found))
        if features is not None:
            (self.backlog / "features.json").write_text(json.dumps(features, indent=1))
        if second is None:
            second = {line["key"]: True for line in lines if line["verdict"] != "keep"}
        (self.backlog / "second.jsonl").write_text("".join(
            json.dumps({"key": key, "agree": agree, "why": f"Checked {key}"}) + "\n" for key, agree in second.items()))

    def fingerprint(self):
        return re.search(r"Fingerprint: (\w+)", self.do("plan", code=0))[1]

    def story(self):
        """One of everything."""
        w = self.world
        w.add("APP-1", "Export", priority=2)
        w.add("APP-2", "Export to PDF", parent="APP-1")
        w.add("APP-3", "Export to paper")
        w.add("APP-4", "Printing", state="In Progress")
        w.add("APP-5", "Done long ago", state="Backlog")
        w.add("APP-6", "Export as PDF")
        w.add("APP-7", "PDF again", state="Triage")
        w.add("APP-8", "For the old site", priority=3, parent="APP-5", comments=[w.said("old", "Not sure")])
        w.add("APP-9", "Search")
        w.add("APP-10", "Search by name", parent="APP-4", priority=1)
        w.add("APP-11", "Maybe done")
        w.add("APP-12", "Finished", state="Shipped")
        self.do("pull", code=0)
        self.lines = (judged("APP-1"), judged("APP-2", priority=2), judged("APP-3", priority=4, question="Which size?"),
                   judged("APP-4", flags=["started"]), judged("APP-5", "done"), judged("APP-6", "duplicate", of="APP-2"),
                   judged("APP-7", "duplicate", of="APP-6"), judged("APP-8", "outdated"), judged("APP-9", feature="search"),
                   judged("APP-10", feature="search", priority=3), judged("APP-11", "done"))
        self.judge(*self.lines,
                   features=[{"slug": "export", "title": "Export", "summary": "Get recipes out", "parent": "APP-1"},
                             {"slug": "search", "title": "Find a recipe", "summary": "Find things @bob", "parent": None},
                             {"slug": "later", "title": "Later", "summary": "Nothing yet", "parent": None}],
                   second={"APP-5": True, "APP-6": True, "APP-7": True, "APP-8": True, "APP-11": False})

    def in_order(self, main="APP-901"):
        """The end state of the story after apply."""
        t = self.world.tickets
        self.assertEqual({k: v["state"] for k, v in t.items() if k != main},
                         {"APP-1": "Todo", "APP-2": "Todo", "APP-3": "Todo", "APP-4": "In Progress", "APP-5": "Shipped",
                          "APP-6": "Duplicate", "APP-7": "Duplicate", "APP-8": "Dropped", "APP-9": "Todo", "APP-10": "Todo",
                          "APP-11": "Todo", "APP-12": "Shipped"})
        self.assertEqual({k: v["parent"] for k, v in t.items() if v["parent"]},
                         {"APP-2": "APP-1", "APP-3": "APP-1", "APP-4": "APP-1", "APP-8": "APP-5", "APP-9": main, "APP-10": main})
        self.assertEqual({k: v["priority"] for k, v in t.items() if v["priority"]},
                         {"APP-1": 2, "APP-2": 2, "APP-3": 4, "APP-8": 3, "APP-10": 1})
        self.assertEqual({k: v["duplicate_of"] for k, v in t.items() if v["duplicate_of"]}, {"APP-6": "APP-2", "APP-7": "APP-2"})
        self.assertEqual({k: len(v["comments"]) for k, v in t.items() if v["comments"]},
                         {"APP-5": 1, "APP-6": 1, "APP-7": 1, "APP-8": 2})
        self.assertEqual(self.world.mains(), [main])


class Pull(Case):
    def test_copies_everything_and_describes_the_open_tickets(self):
        w = self.world
        w.add("APP-1", "Export", labels=["Bug"], comments=[w.said("c", "Yes")], blocked_by=["APP-3"])
        w.add("APP-2", "Export to PDF", parent="APP-1", state="In Progress")
        w.add("APP-3", "export", state="Shipped")
        w.add("APP-4", "Old", state="Dropped", archived=True)
        w.add("APP-5", "Long", cut=True)
        w.pulls = [{"number": 7, "title": "APP-2: a start", "body": "", "headRefName": "x"},
                   {"number": 8, "title": "Something", "body": "Ticket: APP-2", "headRefName": "x"},
                   {"number": 9, "title": "Else", "body": "see APP-1", "headRefName": "me/app-5-long"}]
        out = self.do("pull", code=0)
        self.assertIn("5 tickets in all: 3 open", out)
        self.assertIn("4 tickets of this team aren't archived. A free Linear plan may refuse", out)
        self.assertIn("read these in Linear: APP-5", out)
        self.assertEqual({p.stem for p in (self.backlog / "original").iterdir()}, set(w.tickets))
        found = self.tickets()
        self.assertEqual(set(found), {"APP-1", "APP-2", "APP-5"})
        one = found["APP-1"]
        self.assertEqual((one["labels"], one["comments"], one["children"], one["blocked_by"], one["same_title"], one["had_pr"]),
                         (["Bug"], 1, ["APP-2"], ["APP-3"], ["APP-3"], []))
        self.assertEqual((found["APP-2"]["had_pr"], found["APP-5"]["had_pr"]), ([7, 8], [9]))
        self.assertEqual((found["APP-2"]["parent"], found["APP-2"]["state_type"]), ("APP-1", "started"))
        self.assertTrue(found["APP-5"]["incomplete"])
        self.assertFalse(one["incomplete"])
        self.assertEqual([c[1] for c in w.calls if c[0] == "issue"].count("APP-3"), 0)
        self.assertEqual(w.writes, 0)

    def test_carries_on_after_a_cut_and_never_overwrites(self):
        for number in range(1, 21):
            self.world.add(f"APP-{number}")
        self.world.fail = {"issue APP-9 ": ["linear_network_error"]}
        self.assertIn("carries on", self.do("pull", code=1))
        self.assertFalse((self.backlog / "tickets.json").exists())
        first = {p.name: p.read_text() for p in (self.backlog / "original").iterdir()}
        self.assertTrue(first)
        self.world.calls.clear()
        self.do("pull", code=0)
        self.assertEqual(sum(c[0] == "issue" for c in self.world.calls), 20 - len(first))
        for name, text in first.items():
            after = json.loads((self.backlog / "original" / name).read_text())
            self.assertIn("parent", after)          # added once it's known
            self.assertEqual({name: after[name] for name in json.loads(text)}, json.loads(text))

    def test_refuses_a_partial_list_and_a_wrong_team(self):
        self.world.add("APP-1")
        for partial in ({"truncated": True}, {"meta": {"partial": True}}, {"meta": {"hasMore": True}}, {"issues": None},
                        {"meta": {"workspaceErrors": ["x"]}}):
            with self.subTest(partial):
                self.world.partial = partial
                self.do("pull", code=2)
                self.assertFalse((self.backlog / "tickets.json").exists())
        self.world.partial = {}
        self.world.fail = {"team states": ["linear_not_found"]}
        self.assertIn("no states for team APP", self.do("pull", code=2))

    def test_waits_when_linear_says_it_is_too_much(self):
        self.world.add("APP-1")
        self.world.fail = {"issue APP-1": ["linear_rate_limited", "linear_rate_limited"]}
        self.do("pull", code=0)
        self.assertTrue(any(wait > 5 for wait in self.slept))
        self.world.add("APP-2")
        self.world.fail = {"issue APP-2": ["linear_rate_limited"] * 9}
        self.do("pull", code=1)
        self.assertEqual(len(self.world.fail["issue APP-2"]), 5)

    def test_unknown_pull_requests_are_never_taken_for_none(self):
        self.world.add("APP-1")
        self.world.gh_works = False
        self.assertIn("couldn't be read", self.do("pull", code=0))
        self.assertIsNone(self.tickets()["APP-1"]["had_pr"])
        self.world.gh_works, self.world.pulls = True, [{"number": 1, "title": "x", "body": None, "headRefName": "x"}]
        with mock.patch("backlog.MOST_PULL_REQUESTS", 1):
            self.assertIn("may be more than 1", self.do("pull", code=0))
        self.assertIsNone(self.tickets()["APP-1"]["had_pr"])

    def parents(self):
        return {key: "?" if t["parent_unknown"] else t["parent"] for key, t in self.tickets().items()}

    def test_works_out_every_parent_although_linear_never_names_one(self):
        w = self.world
        w.add("APP-1", "Top")
        w.add("APP-2", parent="APP-1")
        w.add("APP-3", parent="APP-2")
        w.add("APP-4", "Finished", state="Shipped")
        w.add("APP-5", "Finished below", state="Shipped", parent="APP-4", archived=True)
        w.add("APP-6", parent="APP-4")
        w.add("APP-7", parent="APP-5")
        w.add("APP-8", state="Shipped", parent="APP-1")
        self.do("pull", code=0)
        right = {"APP-1": None, "APP-2": "APP-1", "APP-3": "APP-2", "APP-6": "APP-4", "APP-7": "APP-5"}
        self.assertEqual(self.parents(), right)
        self.assertEqual(self.tickets()["APP-1"]["children"], ["APP-2"])
        kept = json.loads((self.backlog / "original" / "APP-7.json").read_text())
        self.assertEqual((kept["parent"], "parent" in kept["full"]["issue"]), ("APP-5", False))
        w.calls.clear()
        self.do("pull", code=0)     # the second time, only those that were a parent before are asked
        self.assertEqual(self.parents(), right)
        self.assertLessEqual(len([c for c in w.calls if "--parent-id" in c]), 1 + 2 * backlog.READERS)
        w.tickets["APP-7"]["parent"], w.tickets["APP-3"]["parent"] = "APP-6", None
        self.do("pull", code=0)     # what was read before isn't believed when somebody moved a ticket
        self.assertEqual(self.parents(), right | {"APP-7": "APP-6", "APP-3": None})

    def test_a_parent_with_more_children_than_orca_shows(self):
        self.world.capped = 3
        self.world.add("APP-1")
        for number in range(2, 9):
            self.world.add(f"APP-{number}", parent="APP-1")
        self.do("pull", code=0)
        self.assertEqual(set(self.parents().values()), {None, "APP-1"})
        self.assertFalse(self.tickets()["APP-1"]["incomplete"])

    def test_a_parent_that_cannot_be_found_is_never_taken_for_none(self):
        self.world.add("APP-1")
        self.world.add("APP-2", parent="TEAM-7")        # in another team
        out = self.do("pull", code=0)
        self.assertIn("couldn't be worked out which ticket this one is under, so it stays where it is: APP-2", out)
        self.assertEqual(self.parents(), {"APP-1": None, "APP-2": "?"})
        self.judge(judged("APP-1"), judged("APP-2", priority=2),
                   features=[{"slug": "export", "title": "Export", "summary": "x", "parent": "APP-1"}])
        approved = self.fingerprint()
        self.assertIn("| APP-2 | Ticket APP-2 | not known | left where it is |", (self.backlog / "changes.md").read_text())
        self.assertIn("under a ticket that couldn't be found", (self.backlog / "features.md").read_text())
        self.confirm()
        self.do("apply", "--approved", approved, code=0)
        self.assertEqual((self.world.tickets["APP-2"]["parent"], self.world.tickets["APP-2"]["priority"]), ("TEAM-7", 2))

    def test_tickets_of_another_team_are_refused(self):
        self.world.add("APP-1")
        self.world.add("APPLE" + "-2")
        self.world.mixed = True
        self.assertIn("-2, which isn't a ticket of team APP", self.do("pull", code=2))

    def test_when_linear_does_not_filter_by_parent(self):
        self.world.ignores_parent_filter = True
        self.world.add("APP-1")
        self.world.add("APP-2", parent="APP-1")
        self.do("pull", code=0)
        self.assertEqual(self.parents()["APP-2"], "?")

    def test_a_ticket_that_is_gone_does_not_look_like_linear_being_away(self):
        self.world.add("APP-1")
        self.world.add("APP-2")
        real = self.world.read
        self.world.read = lambda command: real([*command[:1], "APP-404", *command[2:]] if command[:2] == ["issue", "APP-1"] else command)
        self.assertIn("refused to show APP-1", self.do("pull", code=1))
        self.assertEqual(set(self.tickets()), {"APP-1", "APP-2"})

    def test_batches_are_stable_likeliest_first_and_keep_families(self):
        for number in range(1, 41):
            self.world.add(f"APP-{number}", updated=number % 28 + 1)
        self.world.tickets["APP-33"]["state"] = "In Progress"
        self.world.tickets["APP-12"]["priority"] = 1
        self.world.tickets["APP-2"]["parent"] = "APP-33"
        self.do("pull", code=0)
        first = self.batches()
        keys = {n: [t["key"] for t in json.loads(text)["tickets"]] for n, text in first.items()}
        self.assertEqual(keys["1"][:3], ["APP-33", "APP-2", "APP-12"])
        self.assertEqual(sorted(k for found in keys.values() for k in found), sorted(self.world.tickets))
        self.assertTrue(all(len(found) <= backlog.BATCH_MOST for found in keys.values()))
        self.world.add("APP-50", priority=1)
        self.world.tickets["APP-1"]["priority"] = 1
        self.do("pull", code=0)
        after = self.batches()
        self.assertEqual({n: after[n] for n in first}, first)
        self.assertEqual([t["key"] for t in json.loads(after[str(len(first) + 1)])["tickets"]], ["APP-50"])

    def test_300_tickets_in_reasonable_time(self):
        for number in range(1, 301):
            self.world.add(f"APP-{number}", state="Todo" if number <= 200 else "Shipped")
        start = time.monotonic()
        self.do("pull", code=0)
        lines = [judged(f"APP-{n}", "outdated" if n % 4 == 0 else "keep", priority=3) for n in range(1, 201)]
        self.judge(*lines, features=[{"slug": "export", "title": "Export", "summary": "x", "parent": None}])
        print_ = self.fingerprint()
        self.confirm()
        self.do("apply", "--approved", print_, code=0)
        self.do("undo", "--yes", code=0)
        self.assertLess(time.monotonic() - start, 30)
        self.assertLessEqual(self.world.most_busy, backlog.READERS)


class Check(Case):
    def setUp(self):
        super().setUp()
        for number in range(1, 6):
            self.world.add(f"APP-{number}", parent="APP-1" if number == 2 else None)
        self.do("pull", code=0)
        self.features = [{"slug": "export", "title": "Export", "summary": "x", "parent": None},
                         {"slug": "search", "title": "Search", "summary": "x", "parent": None}]

    def look(self, changes=None, features=None, second=None, extra=()):
        lines = [(changes or {}).get(f"APP-{n}", judged(f"APP-{n}")) for n in range(1, 6)]
        self.judge(*filter(None, lines), *extra, features=features or self.features, second=second)
        return self.do("check")

    def test_all_good(self):
        self.look({"APP-3": judged("APP-3", "duplicate", of="APP-4", evidence=["APP-4"]), "APP-4": judged("APP-4", "duplicate", of="APP-5")})
        self.do("check", code=0)

    def test_says_what_is_still_to_do(self):
        self.assertIn("APP-2, APP-3", self.look({"APP-2": None, "APP-3": None}))
        self.do("check", code=1)
        self.assertIn("second opinion: APP-3", self.look({"APP-3": judged("APP-3", "done")}, second={}))
        self.do("check", code=1)
        self.do("plan", code=1)
        self.assertFalse((self.backlog / "changes.json").exists())

    def test_each_mistake_is_named_with_its_line(self):
        def bad(**more):
            return {"APP-3": judged("APP-3", **more)}
        for changes, words in (
                (bad(verdict="finished"), "verdict 'finished' must be"),
                (bad(why=" "), "needs a why"),
                (bad(verdict="done", evidence=[]), "closing it needs evidence"),
                (bad(evidence=["src/export.py"]), "must be a file and a line"),
                (bad(evidence=["src/export.py:4"]), "has 3 lines, so not line 4"),
                (bad(evidence=["src/export.py:0"]), "not line 0"),
                (bad(evidence=["src/gone.py:1"]), "isn't in the production version"),
                (bad(verdict="done", evidence=["APP-4"]), "must be a file and a line"),
                (bad(feature=None), "needs a feature"),
                (bad(feature="nope"), "no feature 'nope'"),
                (bad(priority=7), "priority must be"),
                (bad(flags=["huge"]), "flags can only be"),
                (bad(question=3), "question must be"),
                (bad(verdict="duplicate"), "of must name"),
                (bad(verdict="duplicate", of="APP-99"), "isn't an open ticket"),
                (bad(verdict="duplicate", of="APP-3"), "round in a circle: APP-3 → APP-3"),
                (bad(verdict="duplicate", of="APP-4") | {"APP-4": judged("APP-4", "duplicate", of="APP-3")}, "in a circle"),
                (bad(verdict="duplicate", of="APP-4") | {"APP-4": judged("APP-4", "done")}, "APP-4 is to be closed too"),
                ({"APP-1": judged("APP-1", "done")}, "can't be closed while APP-2 under it stays open")):
            with self.subTest(words):
                out = self.look(changes)
                self.assertRegex(out, r"judged/1\.jsonl:\d: APP-\d: .*" + re.escape(words))
                self.do("check", code=2)
                self.do("plan", code=2)

    def test_a_ticket_that_was_not_read_in_full_stays_open(self):
        self.world.add("APP-6", cut=True)
        self.do("pull", code=0)
        self.look(extra=[judged("APP-6", "done")])
        self.assertIn("not all of it could be read", self.do("check", code=2))
        self.look(extra=[judged("APP-6")])
        self.do("check", code=0)

    def test_the_code_is_looked_up_in_git(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch("backlog.subprocess.run", real_run):
            def git(*command):
                return real_run(["git", "-C", folder, "-c", "user.name=T", "-c", "user.email=t@example.com", *command],
                                check=True, capture_output=True, text=True).stdout.strip()
            git("init", "-q")
            (Path(folder) / "src").mkdir()
            (Path(folder) / "src" / "a b.py").write_text("1\n2\n")
            git("add", ".")
            git("commit", "-qm", "x")
            (Path(folder) / "src" / "a b.py").write_text("1\n2\n3\n")      # only on the disk
            code = backlog.Code(SimpleNamespace(folder=Path(folder), state={"production_sha": git("rev-parse", "HEAD")}))
            self.assertIsNone(code.problem("src/a b.py:1-2"))
            for wrong in ("src/a b.py:3", "src:1", "src/none.py:1", "../x:1", "src/a b.py"):
                self.assertIsNotNone(code.problem(wrong), wrong)

    def test_mistakes_in_features(self):
        def one(**more):
            return [self.features[0] | more, self.features[1]]
        for features, words in ((one(parent="APP-99"), "isn't an open ticket"),
                                (one(slug="Not Good"), "needs a slug"), (one(title="--x"), "needs a title"),
                                (one(summary=""), "needs a summary"),
                                ([*self.features, self.features[0]], "is there twice"),
                                ([f | {"parent": "APP-3"} for f in self.features], "the parent of both")):
            with self.subTest(words):
                self.assertRegex(self.look(features=features), r"features\.json:\d+: .*" + re.escape(words))
                self.do("check", code=2)
        self.assertIn("so it can't be in search", self.look({"APP-3": judged("APP-3", feature="search")}, one(parent="APP-3")))
        self.assertIn("but it's to be closed", self.look({"APP-3": judged("APP-3", "done")}, one(parent="APP-3")))
        self.assertIn("would end up under itself", self.look(features=one(parent="APP-2")))

    def test_mistakes_in_the_files(self):
        self.look()
        path = self.backlog / "judged" / "1.jsonl"
        good = path.read_text()
        for extra, words in (("{half\n", "1.jsonl:6: this isn't a JSON object"),
                             (json.dumps(judged("APP-3")) + "\n", "judged twice, also in judged/1.jsonl:"),
                             (json.dumps(judged("APP-77")) + "\n", "APP-77 isn't in batch 1")):
            path.write_text(good + extra)
            self.assertIn(words, self.do("check", code=2))
        path.write_text(good)
        (self.backlog / "judged" / "9.jsonl").write_text(good)
        self.assertIn("no batch with that number", self.do("check", code=2))
        (self.backlog / "judged" / "9.jsonl").unlink()
        for line, words in (({"key": "APP-3", "agree": "yes", "why": "x"}, "needs agree"),
                            ({"key": "APP-88", "agree": True, "why": "x"}, "isn't an open ticket")):
            (self.backlog / "second.jsonl").write_text(json.dumps(line) + "\n")
            self.assertIn("second.jsonl:1: ", self.do("check", code=2))
            self.assertIn(words, self.do("check", code=2))


class Plan(Case):
    def test_shows_the_developer_and_the_crew_everything(self):
        self.world.pulls = [{"number": 5, "title": "APP-3 first try", "body": "", "headRefName": "x"}]
        self.story()
        first = self.fingerprint()
        self.assertEqual(self.fingerprint(), first)
        changes, features = ((self.backlog / name).read_text() for name in ("changes.md", "features.md"))
        self.assertIn("| APP-3 | Export to paper | — | APP-1 | none → low |", changes)
        self.assertIn("| APP-2 | Export to PDF | APP-1 | APP-1 | none → high |", changes)
        self.assertIn("| APP-10 | Search by name | APP-4 | a new main ticket | urgent |", changes)
        self.assertRegex(changes, r"\*\*APP-7\*\* PDF again → \*\*APP-2\*\*\n  - Why: Because APP-7\n  - Evidence: src/export.py:2")
        self.assertRegex(changes, r"second reader disagreed: 1\n\n- \*\*APP-11\*\*")
        self.assertIn("Which size?", changes)
        self.assertRegex(changes, r"One main ticket for each of these.*\n\n- Find a recipe\n")
        self.assertNotIn("@bob", changes)
        self.assertRegex(features, r"APP-3 .*New ticket: had #5")
        self.assertRegex(features, r"APP-2 .*\| Reuse \|")
        self.assertLess(features.index("1. Export"), features.index("2. Find a recipe"))
        self.assertIn("Main ticket: not made yet", features)
        self.assertRegex(features, r"In no feature[\s\S]*APP-11")
        self.assertEqual(self.world.writes, 0)

    def test_a_ticket_with_unknown_pull_requests_is_not_reused(self):
        self.world.gh_works = False
        self.story()
        self.fingerprint()
        self.assertRegex((self.backlog / "features.md").read_text(), r"APP-2 .*New ticket: pull requests unknown")

    def test_status_names_the_next_step(self):
        self.assertIn("pull", self.do("status", code=1))
        self.story()
        self.assertIn("plan", self.do("status", code=1))
        first = self.fingerprint()
        self.assertIn("show the developer", self.do("status", code=1))
        self.confirm(tasks=False)
        self.do("status", code=0)
        self.confirm()
        self.assertIn(f"--approved {first}", self.do("status", code=1))
        self.do("apply", "--approved", first, code=0)
        self.assertIn("in order", self.do("status", code=0))
        self.assertEqual((self.backlog / "journal.jsonl").read_text().count('"event": "finished"'), 1)
        self.do("undo", "--yes", code=0)
        self.assertIn("taken back", self.do("status", code=0))

    def test_without_linear_there_is_nothing_to_do(self):
        self.state(linear=None)
        for command in ("pull", "check", "plan", "status"):
            self.assertIn("no Linear", self.do(command, code=0))
        self.assertEqual(self.world.calls, [])


class Apply(Case):
    def setUp(self):
        super().setUp()
        self.story()
        self.print = self.fingerprint()
        self.confirm()
        self.before = self.world.picture()

    def apply(self, code=0):
        return self.do("apply", "--approved", self.print, code=code)

    def test_puts_the_list_in_order_and_back(self):
        self.apply()
        self.in_order()
        main = self.world.tickets["APP-901"]
        self.assertTrue(main["description"].startswith(backlog.MAIN))
        self.assertEqual((main["title"], main["state"]), ("Find a recipe", "Todo"))
        self.assertNotIn("@bob", main["description"])
        self.assertIn("Main ticket: APP-901", (self.backlog / "features.md").read_text())
        writes = self.world.writes
        self.apply()
        self.assertEqual(self.world.writes, writes)
        self.do("pull", code=2)
        self.do("plan", code=2)
        self.assertIn("would be taken back", self.do("undo", code=0))
        self.assertEqual(self.world.writes, writes)
        self.do("undo", "--yes", code=0)
        self.assertEqual(self.world.picture(), self.before)
        self.assertEqual(self.world.tickets["APP-901"]["state"], "Dropped")
        self.assertIn("nothing to take back", self.do("undo", "--yes", code=0))
        self.apply()        # and once more: comments aren't doubled, and it gets a main ticket of its own
        self.world.tickets.pop("APP-901")
        self.in_order("APP-902")

    def test_cancels_a_duplicate_when_the_relation_does_not(self):
        self.world.auto_duplicate = False
        self.apply()
        self.assertEqual({self.world.tickets[k]["state"] for k in ("APP-6", "APP-7")}, {"Dropped"})
        self.do("undo", "--yes", code=0)
        self.assertEqual(self.world.picture(), self.before)

    def test_refuses_without_the_yes_or_with_another_plan(self):
        self.assertIn("fingerprint is different", self.do("apply", "--approved", "0" * 12, code=2))
        for confirmed in (None, {"at": "x", "tasks": False}):
            self.state(confirmed=confirmed)
            self.assertIn("hasn't said yes", self.apply(code=2))
        self.assertEqual(self.world.writes, 0)

    def cut_everywhere(self, start, work, right, then=None):
        """Pull the plug around every single write, then run it again."""
        clean = copy.deepcopy({k: v for k, v in vars(self.world).items() if k != "lock"})
        journal = self.backlog / "journal.jsonl"
        lines = journal.read_bytes() if journal.exists() else b""
        work()
        total = self.world.writes - start
        self.assertGreater(total, 8)
        for number in range(total):
            for moment in ("before", "after"):
                with self.subTest(write=number, moment=moment):
                    vars(self.world).update(copy.deepcopy(clean))
                    journal.write_bytes(lines)
                    self.world.cut = (moment, start + number)
                    with self.assertRaises(Cut):
                        work()
                    with journal.open("ab") as handle:
                        handle.write(b'{"op": "state:APP-1", "st')     # and half a line as well
                    self.assertNotIn("left alone", work() or "")
                    right()
                    self.assertEqual(self.world.writes, start + total)
                    if then:
                        then()

    def back(self):
        self.do("undo", "--yes", code=0)
        self.assertEqual(self.world.picture(), self.before)

    def test_apply_survives_a_cut_around_every_write(self):
        self.cut_everywhere(0, self.apply, self.in_order, self.back)

    def test_a_second_round_survives_a_cut_around_every_write(self):
        self.apply()
        self.back()

        def right():
            self.assertEqual(self.world.mains(), ["APP-901", "APP-902"])
            self.assertEqual({self.world.tickets[key]["parent"] for key in ("APP-9", "APP-10")}, {"APP-902"})
        self.cut_everywhere(self.world.writes, self.apply, right, self.back)

    def test_undo_right_after_a_cut_in_apply(self):
        clean = copy.deepcopy({k: v for k, v in vars(self.world).items() if k != "lock"})
        for number in range(15):
            for moment in ("before", "after"):
                with self.subTest(write=number, moment=moment):
                    vars(self.world).update(copy.deepcopy(clean))
                    (self.backlog / "journal.jsonl").unlink(missing_ok=True)
                    self.world.cut = (moment, number)
                    with self.assertRaises(Cut):
                        self.apply()
                    self.back()

    def test_undo_survives_a_cut_around_every_write(self):
        self.apply()

        def right():
            self.assertEqual(self.world.picture(), self.before)
            self.assertEqual(len(self.world.mains()), 1)
            self.assertEqual(len(self.world.tickets["APP-901"]["comments"]), 1)
        self.cut_everywhere(self.world.writes, lambda: self.do("undo", "--yes", code=0), right)

    def test_tickets_that_somebody_changed_are_left_alone(self):
        t = self.world.tickets
        t["APP-5"]["comments"].append(self.world.said("n", "Not done at all!"))
        t["APP-8"]["title"] = "For the new site"
        t["APP-3"]["state"] = "In Progress"
        t["APP-9"]["updated"] = "2026-12-01T00:00:00.000Z"      # nothing that matters
        out = self.apply()
        for key, why in (("APP-5", "a comment is new"), ("APP-8", "title"), ("APP-3", "state")):
            self.assertRegex(out, rf"{key} was left alone: .*{why}")
        self.assertEqual((t["APP-5"]["state"], t["APP-8"]["state"], t["APP-3"]["parent"]), ("Backlog", "Todo", None))
        self.assertEqual(t["APP-9"]["parent"], "APP-901")
        self.assertIn("Left alone", self.do("status", code=0))

    def test_only_the_plan_the_developer_saw_is_carried_out(self):
        first = self.print
        self.judge(*(judged(f"APP-{n}", "done") if n == 9 else line for n, line in enumerate(self.lines, 1)))
        self.print = self.fingerprint()
        self.assertNotEqual(self.print, first)
        self.assertIn("hasn't said yes to this plan", self.apply(code=2))
        out = self.do("status", code=1)
        self.assertNotIn("The developer said yes", out)
        self.assertIn("isn't the plan the developer said yes to", out)
        self.assertIn("fingerprint is different", self.do("apply", "--approved", first, code=2))
        self.state(confirmed={"at": "2026-12-24T10:00:00Z", "tasks": True})      # from before fingerprints were kept
        self.assertIn("hasn't said yes to this plan", self.apply(code=2))
        self.assertNotIn("The developer said yes", self.do("status", code=1))
        self.assertEqual(self.world.writes, 0)
        self.confirm()
        self.apply()

    def test_a_double_stays_open_when_the_ticket_that_covers_it_is_gone(self):
        for how in ("Dropped", "Duplicate", None):
            with self.subTest(how):
                self.world.tickets["APP-2"]["state"] = how or "Todo"
                self.world.moved = {} if how else {"APP-2": "APP-404"}
                out = self.apply()
                self.assertRegex(out, "APP-6 was left alone: APP-2, which would cover it, ")
                self.assertEqual([self.world.tickets[k]["state"] for k in ("APP-6", "APP-7")], ["Todo", "Triage"])
                self.assertEqual(self.world.tickets["APP-6"]["comments"], [])

    def test_an_edited_comment_or_a_new_open_child_keeps_a_ticket_open(self):
        t = self.world.tickets
        t["APP-8"]["comments"][0]["body"] = "Still needed!"
        self.world.add("APP-60", parent="APP-6")
        self.world.add("APP-61", parent="APP-7", state="Shipped")
        out = self.apply()
        self.assertIn("APP-8 was left alone: a comment is new or was edited", out)
        self.assertIn("APP-6 was left alone: APP-60 under it is open", out)
        self.assertIn("APP-5 was left alone: APP-8 under it is open", out)       # because that one stayed
        self.assertEqual([t[k]["state"] for k in ("APP-5", "APP-6", "APP-7", "APP-8")], ["Backlog", "Todo", "Duplicate", "Todo"])

    def test_a_ticket_that_was_moved_or_deleted_holds_nothing_up(self):
        w = self.world
        w.tickets["TEAM-3"] = w.tickets.pop("APP-3")
        w.moved = {"APP-3": "TEAM-3"}
        w.tickets.pop("APP-8")
        out = self.apply()
        self.assertIn("APP-3 was left alone: it's TEAM-3 now, in another team", out)
        self.assertIn("APP-8 was left alone: it isn't in Linear any more", out)
        self.assertEqual((w.tickets["APP-5"]["state"], w.tickets["APP-9"]["parent"]), ("Shipped", "APP-901"))
        self.assertIn('"finished"', (self.backlog / "journal.jsonl").read_text())
        self.assertIn("in order", self.do("status", code=0))
        w.tickets.pop("APP-6")
        self.assertIn("APP-6 was left alone: it isn't in Linear any more", self.do("undo", "--yes", code=0))
        self.assertEqual(w.tickets["APP-5"]["state"], "Backlog")

    def test_nothing_goes_under_a_main_ticket_that_is_closed_or_gone(self):
        self.world.tickets["APP-1"]["state"] = "Dropped"
        self.assertIn("APP-3 was left alone: the main ticket APP-1 is closed", self.apply())
        self.assertEqual((self.world.tickets["APP-3"]["parent"], self.world.tickets["APP-9"]["parent"]), (None, "APP-901"))
        self.assertIn("in order", self.do("status", code=0))

    def test_undo_waits_until_the_crew_is_paused(self):
        self.apply()
        writes = self.world.writes
        for paused, words in ((False, "The crew is working"), (None, "can't be read")):
            load = mock.Mock(side_effect=backlog.cc.PolicyError("x")) if paused is None else \
                mock.Mock(return_value=SimpleNamespace(paused=paused))
            self.confirm(finished={"at": "x", "profile": "/x.toml"})
            with mock.patch("backlog.cc.load_profile", load):
                self.assertIn(words, self.do("undo", "--yes", code=2))
        self.assertEqual(self.world.writes, writes)
        with mock.patch("backlog.cc.load_profile", return_value=SimpleNamespace(paused=True)):
            self.back()

    def test_undo_leaves_the_crews_tickets_alone(self):
        self.apply()
        path = self.app / ".crewcontrol" / "ledger.jsonl"
        path.write_text(json.dumps({"design": "search", "event": "tickets_created", "tickets": ["APP-9", "APP-8"],
                                    "parent": "APP-901", "by": "architect"}) + "\n{half")
        self.assertIn("repair", self.do("undo", "--yes", code=2))
        path.write_text(path.read_text().split("\n")[0] + "\n")
        out = self.do("undo", "--yes", code=0)
        for key in ("APP-8", "APP-9", "APP-901"):
            self.assertEqual(out.count(f"{key} was left alone: it's a ticket of the crew now"), 1)
        t = self.world.tickets
        self.assertEqual((t["APP-8"]["state"], t["APP-9"]["parent"], t["APP-901"]["state"]), ("Dropped", "APP-901", "Todo"))
        self.assertEqual((t["APP-5"]["state"], t["APP-10"]["parent"]), ("Backlog", "APP-4"))

    def test_a_ticket_that_somebody_moved_is_left_alone(self):
        t = self.world.tickets
        t["APP-3"]["parent"], t["APP-10"]["parent"], t["APP-4"]["parent"] = "APP-9", None, "APP-12"
        out = self.apply()
        for key in ("APP-3", "APP-10", "APP-4"):
            self.assertIn(f"{key} was left alone: its place under another ticket was changed", out)
        self.assertEqual([t[key]["parent"] for key in ("APP-3", "APP-10", "APP-4", "APP-9")], ["APP-9", None, "APP-12", "APP-901"])

    def test_a_move_that_linear_ignores_is_noticed(self):
        real = self.world.write
        self.world.write = lambda command, body: {} if command[0] == "save-issue" else real(command, body)
        self.assertIn("(parent), but it can't be seen there", self.apply(code=2))

    def test_undo_leaves_what_somebody_changed_since(self):
        self.apply()
        t = self.world.tickets
        t["APP-8"]["state"] = "In Progress"
        t["APP-9"]["parent"] = "APP-3"
        self.world.add("APP-950", parent="APP-901")
        out = self.do("undo", "--yes", code=0)
        self.assertIn("APP-8 was left alone", out)
        self.assertIn("APP-9 was left alone", out)
        self.assertIn("APP-901 was left alone: APP-950 is still under it", out)
        self.assertEqual((t["APP-8"]["state"], t["APP-9"]["parent"], t["APP-901"]["state"]), ("In Progress", "APP-3", "Todo"))
        self.assertEqual(t["APP-5"]["state"], "Backlog")

    def test_a_full_workspace_holds_up_only_the_main_tickets(self):
        self.world.quota = True
        out = self.apply(code=1)
        self.assertIn("archive finished tickets", out)
        t = self.world.tickets
        self.assertEqual((t["APP-5"]["state"], t["APP-3"]["parent"], t["APP-9"]["parent"]), ("Shipped", "APP-1", None))
        self.assertIn("Main ticket: not made yet", (self.backlog / "features.md").read_text())
        self.assertIn("main ticket for Find a recipe", self.do("status", code=1))
        self.assertIn('"finished"', (self.backlog / "journal.jsonl").read_text())
        self.world.quota = False
        self.apply()
        self.in_order()

    def test_stops_cleanly_when_linear_is_away(self):
        self.world.fail = {"status set APP-5": ["linear_network_error"]}
        self.assertIn("carries on from here", self.apply(code=1))
        self.assertNotIn("finished", (self.backlog / "journal.jsonl").read_text())
        self.apply()
        self.in_order()

    def test_one_refused_ticket_does_not_stop_the_others(self):
        self.world.fail = {"status set APP-5": ["linear_error"]}
        self.assertIn("Not done, APP-5", self.apply(code=1))
        self.assertEqual(self.world.tickets["APP-9"]["parent"], "APP-901")
        self.apply()
        self.in_order()

    def test_stops_at_the_first_change_that_cannot_be_seen(self):
        self.world.deaf = True
        self.assertIn("can't be seen there", self.apply(code=2))
        self.assertEqual(self.world.writes, 1)

    def test_an_unconfirmed_write_is_repeated_with_its_id(self):
        real, given = self.world.write, "12345678-1234-1234-1234-123456789abc"
        sent = []

        def write(command, body):
            if command[0] in ("create", "comment"):
                sent.append(command)
                if "--write-id" not in command:
                    return self.world.refuse(backlog.UNCONFIRMED, data={"writeId": given})
                self.assertEqual(command[command.index("--write-id") + 1], given)
            return real(command, body)
        self.world.write = write
        self.apply()
        self.in_order()
        self.assertEqual(len(sent), 10)

    def test_says_so_when_linear_closed_a_ticket_that_stays(self):
        real = self.world.write

        def write(command, body):
            if command[0] == "save-issue":
                self.world.tickets["APP-1"]["state"] = "Shipped"
            return real(command, body)
        self.world.write = write
        self.assertIn("although they were to stay open: APP-1", self.apply())


class Cover(Case):
    def setUp(self):
        super().setUp()
        self.story()
        self.world.add("APP-90", "New export")
        self.confirm()

    def test_closes_old_tickets_and_undo_opens_them(self):
        before = self.world.picture()
        self.do("cover", "APP-3", "APP-9", "--by", "APP-90", code=0)
        t = self.world.tickets["APP-3"]
        self.assertEqual((t["state"], t["duplicate_of"], len(t["comments"])), ("Duplicate", "APP-90", 1))
        self.assertIn("APP-90 covers this", t["comments"][0]["body"])
        writes = self.world.writes
        self.do("cover", "APP-3", "APP-9", "--by", "APP-90", code=0)
        self.assertEqual(self.world.writes, writes)
        self.do("undo", "--yes", code=0)
        self.assertEqual(self.world.picture(), before)

    def test_survives_a_cut_around_every_write(self):
        clean = copy.deepcopy({k: v for k, v in vars(self.world).items() if k != "lock"})
        for number in range(2):
            for moment in ("before", "after"):
                with self.subTest(write=number, moment=moment):
                    vars(self.world).update(copy.deepcopy(clean))
                    (self.backlog / "journal.jsonl").unlink(missing_ok=True)
                    before = self.world.picture()
                    self.world.cut = (moment, number)
                    with self.assertRaises(Cut):
                        self.do("cover", "APP-3", "--by", "APP-90")
                    self.do("cover", "APP-3", "--by", "APP-90", code=0)
                    self.assertEqual((self.world.writes, self.world.tickets["APP-3"]["state"]), (2, "Duplicate"))
                    self.do("undo", "--yes", code=0)
                    self.assertEqual(self.world.picture(), before)

    def test_refuses_the_crews_own_tickets_and_unknown_ones(self):
        (self.app / ".crewcontrol" / "ledger.jsonl").write_text(json.dumps(
            {"design": "x", "event": "tickets_created", "tickets": ["APP-3"], "by": "architect"}) + "\n")
        for old, by, words in (("APP-3", "APP-90", "ticket of the crew"), ("APP-90", "APP-3", "isn't one of the old"),
                               ("APP-9", "APP-9", "cover itself"), ("APP-9", "APP-12345", "can't be read")):
            with self.subTest(old=old, by=by):
                    self.assertIn(words, self.do("cover", old, "--by", by, code=2))
        self.assertEqual(self.world.writes, 0)


class Answers(unittest.TestCase):
    """Orca's exact answers aren't documented, so the likely shapes all have to work."""

    def test_relations(self):
        for answer in ({"relations": [{"type": "duplicate", "relatedIssue": {"identifier": "APP-2"}}]},
                       {"relations": {"nodes": [{"type": "duplicate", "issue": {"identifier": "APP-1"},
                                                 "relatedIssue": {"identifier": "APP-2"}}]}},
                       {"relations": {"duplicateOf": {"identifier": "APP-2"}}},
                       {"relations": {"duplicate-of": [{"identifier": "APP-2"}]}},
                       {"relations": [{"type": "duplicate-of", "identifier": "APP-2"}]},
                       {"inverseRelations": [{"type": "duplicated_by", "issue": {"identifier": "APP-2"}}]}):
            with self.subTest(answer):
                found = backlog.look({"issue": {"identifier": "APP-1", "state": {"name": "Todo", "type": "x"}}} | answer)
                self.assertEqual(found["relations"], {("duplicate-of", "APP-2")})

    def test_a_link_to_a_picture_changes_by_itself(self):
        views = [backlog.look({"identifier": "APP-1", "state": {"name": "Todo", "type": "x"},
                               "description": f"![x](https://uploads.linear.app/a/b?signature={n}) end"}) for n in (1, 2)]
        self.assertEqual(views[0], views[1])

    def test_an_answer_that_makes_no_sense_is_refused(self):
        for answer in (None, {}, {"identifier": "APP-1"}, {"state": {"name": "x", "type": "x"}}):
            with self.subTest(answer), self.assertRaises(backlog.Refused):
                backlog.look(answer)


if __name__ == "__main__":
    unittest.main()
