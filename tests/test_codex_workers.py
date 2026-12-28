"""Provider selection from real ledger shapes and stand-ins, without a worker or an account."""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from tests.test_policy import base_profile
from tests.test_snapshot import NOW, cc, event, github, pr, reader, readings, verdict
from tests import test_crew_view, test_xcode_fence
import ledger
import xcode_mark

KEY = "T-1"
CREATED = event("tickets_created", tickets=[KEY], levels={KEY: "low"})
NO = event("ticket_marked", ticket=KEY, by="architect", xcode="no")
YES = NO | {"xcode": "yes", "for": "the menu"}
START = event("ticket_started", ticket=KEY, provider="codex", codex_without_xcode=True, kind="build", branch="t-1", level="low", dispatch="d")


class Routing(unittest.TestCase):
    def setUp(self):
        self.data = base_profile()
        self.data["models"]["codex_without_xcode"] = True

    def decide(self, *events, role=cc.WORKER, ticket=KEY, lock=False, **fields):
        profile = cc.parse_profile(self.data, xcode_lock=lock)
        raw, _ = reader.assemble(profile, readings(ledger=[CREATED, *events], **fields), NOW)
        request = cc.StartRequest("build" if role == cc.WORKER else "review", role, ticket)
        return cc.evaluate(profile, cc.parse_snapshot(raw), request, NOW)

    def test_only_a_current_no_from_the_architect(self):
        for events in [(), (YES,), (NO, YES), (NO, CREATED), (NO, NO | {"by": "builder"}), (NO, NO | {"screen": "no"}),
                       (NO, NO | {"design": "other"}), (NO, NO | {"xcode": "maybe"})]:
            with self.subTest(events=events):
                self.assertEqual(self.decide(*events).details["model"], "claude claude-sonnet-5-6 low")
        for mark in (NO, event("ticket_marked", ticket=KEY, by="architect", screen="no")):
            self.assertEqual(self.decide(YES, mark, lock=True).details["model"], "codex gpt-6.2-sol medium")
        del self.data["models"]["codex_without_xcode"]
        self.assertEqual(self.decide(NO).details["model"], "claude claude-sonnet-5-6 low")

    def test_fixes_and_stuck_follow_the_new_level_and_provider(self):
        for level, model in cc.CODEX_WORKERS.items():
            start = [CREATED | {"levels": {KEY: "high" if level == "stuck" else level}}, NO]
            if level == "stuck":
                start.append(event("architect_call", ticket=KEY, call="change_approach"))
            result = self.decide(*start)
            self.assertTrue(result.eligible, result.reasons)
            self.assertEqual((result.details["level"], result.details["model"]), (level, model))
        fix = self.decide(NO, START, verdict("FIX"), github=github(pr()))
        self.assertEqual(fix.details["model"], "codex gpt-6.2-sol xhigh")
        self.assertTrue(fix.details["fresh_worker"])
        self.assertNotIn("fresh_worker", self.decide(NO, START).details)
        self.assertTrue(self.decide(NO, START, YES).details["fresh_worker"])
        self.assertTrue(self.decide(NO, START | {"provider": "claude"}).details["fresh_worker"])
        del self.data["models"]["codex_without_xcode"]
        self.assertTrue(self.decide(NO, START).details["fresh_worker"])

    def test_checks_stay_on_claude_even_after_undo_or_a_takeover(self):
        self.data["models"]["medium"]["judge"] = "codex example high"
        for enabled in (True, False):
            self.data["models"]["codex_without_xcode"] = enabled
            for role in (*cc.READERS, cc.JUDGE):
                for key in (KEY, None):
                    d = self.decide(NO, START, YES, START | {"provider": "claude"}, verdict("FIX"), role=role, ticket=key)
                    self.assertTrue(d.details["model"].startswith("claude "), d)

    def test_whole_feature_after_undo_only_keeps_claude_for_codex_work(self):
        p = cc.parse_profile(base_profile())
        events = [CREATED, NO, START, event("tickets_created", design="other", tickets=["T-2"])]
        raw, _ = reader.assemble(p, readings(ledger=events), NOW)
        for feature, provider in (("dark-mode", "claude"), ("other", "codex"), ("unknown", "claude")):
            request = cc.StartRequest("review", "reader_correctness", feature=feature)
            self.assertTrue(cc.evaluate(p, cc.parse_snapshot(raw), request, NOW).details["model"].startswith(provider))

    def test_existing_codex_profiles_keep_their_readers(self):
        del self.data["models"]["codex_without_xcode"]
        self.data["models"]["low"]["builder_worker"] = "codex example medium"
        self.data["models"]["low"]["reader_correctness"] = "codex example high"
        ordinary = {k: v for k, v in START.items() if k != "codex_without_xcode"}
        self.assertEqual(self.decide(NO, ordinary, role="reader_correctness").details["model"], "codex example high")

    def test_undo_keeps_live_builders_in_the_count_and_view(self):
        from crew_view import sources
        p = cc.parse_profile(base_profile())
        project = Path.cwd()
        main = {"repoId": "r", "isMainWorktree": True, "path": str(project)}
        spaces = [main, {"repoId": "r", "worktreeId": "r::/t-1"}]
        workers = [{"dispatchId": "w", "projection": {"workspace": {"id": "r::/t-1"}, "provider": {"id": "codex"}}}]
        building = reader.builder_workspaces(spaces, workers, project, p.builders())
        raw, _ = reader.assemble(p, readings(ledger=[CREATED, NO, START], building=building), NOW)
        self.assertEqual(raw["builders_without_pr"], 1)
        with mock.patch.object(sources.snapshot, "read_workspaces", return_value=spaces), \
                mock.patch.object(sources.snapshot, "running_workers", return_value=workers):
            self.assertEqual(sources.read_orca(p, project)["building"], spaces[1:])

    def test_the_real_plan_and_the_capacity_count_both_kinds_of_builder(self):
        p = cc.parse_profile(self.data, xcode_lock=True)
        self.assertEqual(reader.agents_of(p), cc.AGENTS)
        self.assertEqual(p.builders(), set(cc.AGENTS))
        self.assertTrue(all(m.agent == "claude" for m in p.models.values()))
        project = Path.cwd()
        spaces = [{"repoId": "r", "isMainWorktree": True, "path": str(project)}]
        ids = ["r::/t-1", "r::/t-2", "r::/review-7-tests"]
        spaces += [{"worktreeId": i, "repoId": "r"} for i in ids]
        workers = [{"projection": {"workspace": {"id": i}, "provider": {"id": agent}}}
                   for i, agent in zip(ids, ("claude", "codex", "claude"))]
        self.assertEqual(reader.builder_workspaces(spaces, workers, project, p.builders()), spaces[1:3])
        for mark, agent in ((NO, "codex"), (YES, "claude")):
            self.assertFalse(self.decide(mark, usage={agent: 80}).eligible)
            self.assertTrue(self.decide(mark, usage={agent: 79}).eligible)
            self.assertFalse(self.decide(mark, usage_read_at={}).eligible)
        self.assertFalse(self.decide(NO, usage={"codex": 80}, github=github(pr())).eligible)
        self.assertTrue(self.decide(NO, role="reader_correctness", usage={"claude": 1}).eligible)

    def test_profile_errors(self):
        self.data["models"]["codex_without_xcode"] = "true"
        with self.assertRaises(cc.PolicyError):
            cc.parse_profile(self.data)
        self.data["models"]["codex_without_xcode"] = True
        for cap in ({"claude": 80}, {"claude": 80, "codex": 81}):
            self.data["spend"]["plan_usage_cap_percent"] = cap
            with self.assertRaises(cc.PolicyError):
                cc.parse_profile(self.data)

    def test_ledger_view_and_seat_during_a_handoff(self):
        record = {k: v for k, v in START.items() if k != "ts"}
        ledger.checked(json.dumps(record))
        with self.assertRaises(ledger.LedgerError):
            ledger.checked(json.dumps(record | {"provider": "another"}))
        events = [CREATED, NO, START, YES]
        self.assertIn("Codex", xcode_mark.ticket_refusal(KEY, events))
        events.append(START | {"provider": "claude", "kind": "fix"})
        self.assertIsNone(xcode_mark.ticket_refusal(KEY, events))
        view = test_crew_view.ModelCase().draw(*events)
        self.assertEqual(view["features"][0]["tickets"][0]["codedBy"], "Codex + Claude")


@unittest.skipUnless(Path("/usr/bin/sandbox-exec").exists(), "needs macOS")
class Door(test_xcode_fence.WithDoor):
    def test_only_the_codex_fence_denies_the_seat(self):
        import codex_agents
        self.assertIs(codex_agents.seat_denied(os.getpid()), False)
        for agent, expected in (("0", "False"), ("1", "True")):
            check = ("import os,sys;sys.path.insert(0,sys.argv[1]);import codex_agents;"
                     "print(codex_agents.seat_denied(os.getpid()))")
            reply = subprocess.run([test_xcode_fence.FENCE, sys.executable, "-c", check,
                                    str(test_xcode_fence.ROOT / "xcode_turn")], env={**self.variables, "CREW_CODEX": agent},
                                   cwd=self.home, text=True, capture_output=True, timeout=30)
            self.assertEqual(reply.stdout.strip(), expected, reply.stderr)

    def test_claude_can_use_all_four_scripts_with_marks(self):
        (self.folder / "marks").touch()
        (self.folder / "path").write_text("/usr/bin:/bin")
        for script in ("workspace.py", "turn.py", "local_checks.py"):
            with self.subTest(script=script):
                request = 'import sys;sys.path.insert(0,sys.argv[1]);import door;sys.exit(door.ask(sys.argv[2],["--help"]))'
                done = subprocess.run([test_xcode_fence.FENCE, sys.executable, "-c", request,
                                       str(test_xcode_fence.ROOT / "xcode_turn"), script], env=self.variables, cwd=self.home,
                                      text=True, capture_output=True, timeout=30)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertIn("usage:", done.stdout)
        run = self.queue("--xcode", command=("true",))
        self.assertIn("say what it's for, with --ticket", run.communicate(timeout=30)[1])

    def test_codex_keeps_its_restrictions_through_the_queue(self):
        (self.folder / "marks").touch()
        (self.folder / "path").write_text("/usr/bin:/bin")
        self.variables["CREW_CODEX"] = "1"
        for option in ("--xcode", "--xc", "--seat-fd=3"):
            run = self.queue(option, command=("true",))
            self.assertRegex(run.communicate(timeout=30)[1], "Codex cannot take|another place for the seat")
        check = ("import sys,os;sys.path.insert(0,sys.argv[1]);import codex_agents as c;"
                 "print(c.fenced(os.getpid()),c.seat_denied(os.getpid()),os.getenv('SSL_CERT_FILE'))")
        run = self.queue(command=(sys.executable, "-c", check, str(test_xcode_fence.ROOT / "xcode_turn")))
        out, err = run.communicate(timeout=30)
        self.assertEqual(out.strip(), "True True /etc/ssl/cert.pem", err)


class Publication(unittest.TestCase):
    def setUp(self):
        import codex_worker
        self.guard = codex_worker
        data = base_profile()
        data["models"]["codex_without_xcode"] = True
        self.profile = cc.parse_profile(data)
        self.events = [CREATED, NO, START]

    def test_mid_task_checks(self):
        import time
        with mock.patch.object(reader, "orca") as orca:
            window = {"usedPercent": 79}
            orca.return_value = {"rateLimits": {"codex": {"status": "ok", "session": window, "updatedAt": time.time() * 1000}}}
            self.guard.check(self.profile, self.events, KEY)
            for line in (YES, event("crew_state", state="stopped"), event("ticket_cancelled", ticket=KEY)):
                with self.assertRaises(cc.PolicyError):
                    self.guard.check(self.profile, [*self.events, line], KEY)
            window["usedPercent"] = 80
            with self.assertRaisesRegex(cc.PolicyError, "limit"):
                self.guard.check(self.profile, self.events, KEY)
            orca.return_value = {}
            with self.assertRaisesRegex(cc.PolicyError, "unknown"):
                self.guard.check(self.profile, self.events, KEY)

    def test_publication_needs_a_fresh_claude_reading_even_with_review_fallback(self):
        import time
        from dataclasses import replace
        enabled = replace(self.profile, codex_review_at_cap=True)
        now = time.time()
        plan = {"status": "ok", "session": {"usedPercent": 100}, "updatedAt": now * 1000}
        with mock.patch.object(reader, "orca") as orca:
            for reading in ({}, plan | {"updatedAt": (now - 1000) * 1000}, plan | {"updatedAt": (now + 1000) * 1000}):
                orca.return_value = {"rateLimits": {"claude": reading}}
                with self.assertRaisesRegex(cc.PolicyError, "Claude plan usage"):
                    self.guard.check(enabled, self.events, KEY, "claude")
            orca.return_value = {"rateLimits": dict.fromkeys(cc.AGENTS, plan)}
            with self.assertRaisesRegex(cc.PolicyError, "limit"):
                self.guard.check(self.profile, self.events, KEY, "claude")
            with self.assertRaisesRegex(cc.PolicyError, "limit"):
                self.guard.check(enabled, self.events, KEY)
            self.guard.check(enabled, self.events, KEY, "claude")

    def test_worker_rejects_an_ordinary_fence_under_the_lock(self):
        with mock.patch.object(cc, "XCODE_LOCK") as lock, mock.patch.object(cc, "on_a_mac", return_value=True), \
                mock.patch.dict(os.environ, CREW_FENCED="1", clear=True), mock.patch.object(self.guard.codex_agents, "fenced", return_value=True), \
                mock.patch.object(self.guard.codex_agents, "seat_denied", return_value=False):
            lock.exists.return_value = True
            with self.assertRaisesRegex(cc.PolicyError, "starter"):
                self.guard.check_fence()

    def test_worker_requires_the_keychain_denial_and_no_returning_token(self):
        with mock.patch.object(cc, "XCODE_LOCK"), mock.patch.object(cc, "on_a_mac", return_value=True), \
                mock.patch.dict(os.environ, CREW_FENCED="1", clear=True), mock.patch.object(self.guard.codex_agents, "fenced", return_value=True), \
                mock.patch.object(self.guard.codex_agents, "seat_denied", return_value=True), \
                mock.patch.object(self.guard.codex_agents, "permission", return_value=1) as permission:
            self.guard.check_fence()
            with mock.patch.dict(os.environ, GH_TOKEN="dummy"), self.assertRaisesRegex(cc.PolicyError, "sign-in"):
                self.guard.check_fence()
            permission.return_value = 0
            with self.assertRaisesRegex(cc.PolicyError, "starter"):
                self.guard.check_fence()

    def test_codex_cannot_use_the_builders_publication(self):
        with mock.patch.object(cc, "on_a_mac", return_value=True), \
                mock.patch.object(self.guard.codex_agents, "seat_denied", return_value=True):
            with self.assertRaisesRegex(cc.PolicyError, "Claude Builder"):
                self.guard.check_fence(publishing=True)

    def test_older_fenced_chats_are_identified_during_the_probe(self):
        import seat
        import tempfile
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(seat, "crew_folders", return_value=[folder]), \
                mock.patch.object(seat.heavy_run, "processes", return_value=[(99, 1, "codex", "codex app-server")]), \
                mock.patch.object(seat, "works_in", return_value={99: folder}), mock.patch.object(seat, "living", return_value=True), \
                mock.patch.object(cc, "XCODE_LOCK"), mock.patch.object(self.guard.codex_agents, "fenced", return_value=True), \
                mock.patch.object(self.guard.codex_agents, "seat_denied", return_value=False):
            with self.assertRaisesRegex(cc.PolicyError, "older Codex chats.*process 99"):
                self.guard.probe()

    def test_publication_and_block_list(self):
        import argparse
        guard, app = self.guard, Path.cwd()
        args = argparse.Namespace(ticket=KEY, verb="push", title="Work", base="develop", head="a" * 40)
        origin = r"^remote\.origin\.(push)?url$"
        answers = {"--show-current": "t-1", origin: "remote.origin.url https://github.com/acme/example-app.git",
                   "HEAD": args.head, "--remotes=origin": "file.py"}
        with mock.patch.object(guard, "git", side_effect=lambda *words: answers[words[-1]]), \
                mock.patch.object(guard.install_bots, "personal_blocks", return_value=[]) as local, \
                mock.patch.object(guard, "attach_ticket"):
            command = guard.publication(args, self.profile, self.events, app, {})
            self.assertEqual(guard.allowed(command), ["git", "push", "--no-follow-tags", "origin", args.head + ":refs/heads/t-1"])
            for denied in (["gh", "pr", "merge", "1"], ["git", "push", "origin", "main"], ["gh", "secret", "list"]):
                with self.assertRaises(cc.PolicyError):
                    guard.allowed(denied)
            local.return_value = ["Bash(git push *)"]
            with self.assertRaises(cc.PolicyError):
                guard.allowed(command)
            for branch in ("main", "develop", "master", "feature/dark-mode", "other", "+head:main", "refs/heads/main"):
                with self.assertRaises(cc.PolicyError):
                    guard.publication(args, self.profile, [*self.events, START | {"branch": branch}], app, {})
            for key, bad in ((origin, "remote.origin.url https://github.com/acme/other.git"), ("--remotes=origin", "src/.env\0app.py")):
                with mock.patch.dict(answers, {key: bad}), self.assertRaises(cc.PolicyError):
                    guard.publication(args, self.profile, self.events, app, {})
            with mock.patch.dict(answers, {origin: "remote.origin.url git@github.com:acme/example-app.git"}), self.assertRaisesRegex(cc.PolicyError, "HTTPS"):
                guard.publication(args, self.profile, self.events, app, {})
            with mock.patch.dict(answers, {"HEAD": "b" * 40}), self.assertRaisesRegex(cc.PolicyError, "handed over"):
                guard.publication(args, self.profile, self.events, app, {})
            for verb, action in (("open", "create"), ("update", "edit")):
                args.verb = verb
                self.assertEqual(guard.publication(args, self.profile, self.events, app, {})[:3], ["gh", "pr", action])
