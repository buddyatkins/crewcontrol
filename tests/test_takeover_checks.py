import contextlib
import json
import os
import re
import signal
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "takeover")]
import heavy_run  # noqa: E402
import local_checks  # noqa: E402
import room  # noqa: E402
import snapshot  # noqa: E402

XCODE_ONLY = "needs a Mac: checks with Xcode are refused anywhere else"
REPOSITORY = "acme/recipe-box"
GH = """#!{python}
import json, sys
from pathlib import Path
home = Path({home!r})
args = sys.argv[2:]
if "POST" in args:
    fields = dict(a.split("=", 1) for a in args if "=" in a)
    with open(home / "posts.jsonl", "a") as file:
        file.write(json.dumps({{**fields, "sha": args[2].rsplit("/", 1)[1]}}) + "\\n")
    print("{{}}")
else:
    print((home / ("pr-" + args[0].rsplit("/", 1)[1] + ".json")).read_text())
"""


class LocalChecksTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        (self.home / "bin").mkdir()
        fake = self.home / "bin" / "gh"
        fake.write_text(GH.format(python=sys.executable, home=str(self.home)))
        fake.chmod(0o755)
        self.env = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
                    "HOME": str(self.home), "PATH": f"{self.home / 'bin'}{os.pathsep}{os.environ['PATH']}",
                    "GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@example.com",
                    "GIT_COMMITTER_NAME": "T", "GIT_COMMITTER_EMAIL": "t@example.com"}
        self.origin, self.work, self.app = self.home / "origin.git", self.home / "work", self.home / "recipe box"
        self.git(self.home, "init", "--quiet", "--bare", "-b", "develop", str(self.origin))
        self.git(self.home, "clone", "--quiet", str(self.origin), str(self.work))
        self.commit("base", {"list.txt": "one\n", ".gitignore": ".crewcontrol/\n"})
        self.git(self.work, "push", "--quiet", "origin", "HEAD:develop")
        self.git(self.home, "clone", "--quiet", str(self.origin), str(self.app))
        self.head = self.pull_request(7, {"feature.txt": "new\n"})
        profile = (ROOT / "examples" / "profile.toml").read_text()
        (self.home / "profile.toml").write_text(profile)
        self.takeover = self.app / ".crewcontrol" / "takeover"
        self.takeover.mkdir(parents=True)
        (self.takeover / "state.json").write_text(json.dumps(
            {"repository": REPOSITORY, "finished": {"profile": str(self.home / "profile.toml")}}))
        self.facts("test -f feature.txt")

    def git(self, folder, *args):
        return subprocess.run(["git", *args], cwd=folder, env=self.env, check=True, capture_output=True,
                              text=True).stdout.strip()

    def commit(self, message, files):
        for name, text in files.items():
            (self.work / name).parent.mkdir(parents=True, exist_ok=True)
            (self.work / name).write_text(text)
        self.git(self.work, "add", "-A")
        self.git(self.work, "commit", "--quiet", "-m", message)
        return self.git(self.work, "rev-parse", "HEAD")

    def pull_request(self, number, files, source=REPOSITORY):
        self.git(self.work, "checkout", "--quiet", "-B", f"feature-{number}", "origin/develop")
        head = self.commit(f"feature {number}", files)
        self.git(self.work, "push", "--quiet", "origin", f"HEAD:refs/pull/{number}/head")
        self.pr_says(number, head, source)
        return head

    def pr_says(self, number, head, source=REPOSITORY, base="develop"):
        (self.home / f"pr-{number}.json").write_text(json.dumps(
            {"state": "open", "head": {"sha": head, "repo": {"full_name": source}}, "base": {"ref": base}}))

    def facts(self, check, install="true", where="local", exclusive=(), **checks):
        (self.takeover / "facts.json").write_text(json.dumps(
            {"commands": {"install": install, "check": check}, "checks": {"where": where, **checks},
             "exclusive": list(exclusive)}))

    def start(self, *rest, number=7, **env):
        return subprocess.Popen([sys.executable, str(ROOT / "takeover" / "local_checks.py"), str(self.app),
                                 "--pr", str(number), "--busy", "1e9", "--settle", "0", "--merge-wait", "0", *rest],
                                env={**self.env, **env},
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def run_checks(self, *rest, **options):
        process = self.start(*rest, **options)
        out, err = process.communicate(timeout=60)
        self.assertEqual(out.count("\n"), 1, out + err)
        return process.returncode, out

    def posts(self):
        path = self.home / "posts.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def states(self):
        return [post["state"] for post in self.posts()]

    def assert_clean(self):
        self.assertEqual(len(self.git(self.app, "worktree", "list").splitlines()), 1)
        self.assertEqual(list(self.home.glob(".crewcontrol/local-checks/*/run-*/")), [])
        self.assertEqual(self.git(self.app, "status", "--porcelain"), "")

    def crew_reads(self, post):
        state = post["state"].upper()
        return snapshot.check_state({"statusCheckRollup": {"contexts": {"pageInfo": {"hasNextPage": False}, "nodes": [
            {"__typename": "StatusContext", "context": post["context"], "state": state, "isRequired": False}]}}})

    def crew_reads_cover(self, post):
        return snapshot.checks_cover({"statusCheckRollup": {"contexts": {"pageInfo": {"hasNextPage": False}, "nodes": [
            {"__typename": "StatusContext", "context": post["context"], "state": post["state"].upper(),
             "description": post["description"], "isRequired": False}]}}})

    def log(self):
        return (self.app / ".crewcontrol/evidence/local-checks" / f"pr-7-{self.head[:7]}.log").read_text()

    def test_pass_and_what_the_crew_reads(self):
        code, out = self.run_checks()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.states(), ["pending", "success"])
        base = self.git(self.work, "rev-parse", "--short=7", "origin/develop")
        for post in self.posts():
            self.assertEqual((post["sha"], post["context"]), (self.head, local_checks.CONTEXT))
            self.assertIn(f"develop {base}", post["description"])
        self.assertEqual([self.crew_reads(post) for post in self.posts()], ["pending", "passing"])
        self.assert_clean()

    def test_it_checks_the_merge_result(self):
        self.git(self.work, "checkout", "--quiet", "-B", "develop", "origin/develop")
        self.commit("more", {"later.txt": "x\n"})
        self.git(self.work, "push", "--quiet", "origin", "HEAD:develop")
        self.facts("test -f later.txt && test -f feature.txt")
        self.assertEqual(self.run_checks()[0], 0)

    def test_a_failed_check_and_a_failed_install(self):
        for check, install, words in (("false", "true", "Checks failed"), ("true", "exit 3", "Install failed")):
            self.facts(check, install)
            self.assertEqual(self.run_checks()[0], 1)
            self.assertIn(words, self.posts()[-1]["description"])
            self.assertEqual(self.crew_reads(self.posts()[-1]), "failing")
        self.assert_clean()

    def test_a_conflict(self):
        self.git(self.work, "checkout", "--quiet", "-B", "develop", "origin/develop")
        self.commit("theirs", {"feature.txt": "other\n"})
        self.git(self.work, "push", "--quiet", "origin", "HEAD:develop")
        self.assertEqual(self.run_checks()[0], 1)
        self.assertEqual(self.states(), ["failure"])
        self.assertIn("Conflicts with develop", self.posts()[0]["description"])

    def test_the_score_blocks_and_is_saved_for_the_review(self):
        branchy = "def f(x):\n" + "".join(f"    if x == {n}:\n        return {n}\n" for n in range(11))
        self.head = self.commit("too branchy", {"a.py": branchy})
        self.git(self.work, "push", "--quiet", "origin", "HEAD:refs/pull/7/head")
        self.pr_says(7, self.head)
        code, out = self.run_checks()
        self.assertEqual(code, 1, out)
        self.assertIn("code score failed", out)
        self.assertEqual((self.posts()[-1]["state"], self.states()), ("failure", ["pending", "failure"]))
        score = self.app / ".crewcontrol/evidence/local-checks" / f"pr-7-{self.head[:7]}.score.txt"
        self.assertIn(str(score), out)
        self.assertIn("cyclomatic 12, limit 10", score.read_text())
        self.assert_clean()
        # Another limit is another check, so the same code runs again.
        profile = self.home / "profile.toml"
        profile.write_text(profile.read_text().replace("cyclomatic = 10", "cyclomatic = 12"))
        for _ in range(2):
            code, out = self.run_checks()
            self.assertEqual(code, 0, out)
            self.assertIn(f"Score: {score}", out)
        self.assertEqual(self.states()[2:], ["pending", "success", "success"])

    def test_refusals(self):
        self.pr_says(7, self.head, "someone/recipe-box")
        code, out = self.run_checks()
        self.assertEqual(code, 2)
        self.assertIn("fork", out)
        self.pr_says(7, self.head)
        self.facts("true", where="github")
        self.assertEqual(self.run_checks()[0], 2)
        self.assertEqual(self.posts(), [])

    def test_a_computer_problem_is_not_a_failed_check(self):
        for check in ("exit 75", "no-such-command-here", "kill -KILL $$",
                      "echo 'write: No space left on device'; exit 1"):
            self.facts(check)
            code, out = self.run_checks()
            self.assertEqual(code, 1, out)
            self.assertIn("then run this again", out)
            self.assertEqual((self.posts()[-1]["state"], self.posts()[-1]["description"]),
                             ("pending", local_checks.NOT_RUN))
        self.assertNotIn("failure", self.states())
        self.assertFalse((self.takeover / "local-checks.jsonl").exists())
        self.assert_clean()

    def test_checks_with_xcode_are_refused_off_a_mac(self):
        for check, more in (("true", {"xcode": True}), ("xcodebuild test -scheme App", {})):
            self.facts(check, **more)
            with mock.patch.object(local_checks.crewcontrol, "on_a_mac", lambda: True):
                local_checks.settings(self.app)
            with mock.patch.object(local_checks.crewcontrol, "on_a_mac", lambda: False), \
                    self.assertRaisesRegex(local_checks.Refused, "only on a Mac"):
                local_checks.settings(self.app)
        missing = "make: xcodebuild: No such file or directory"      # a script of the app's own used it
        for mac, words in ((True, "install what's missing"), (False, "only on a Mac")):
            with mock.patch.object(local_checks.crewcontrol, "on_a_mac", lambda: mac):
                self.assertIn(words, local_checks.machine_problem(127, missing))

    def test_a_command_that_ended_when_asked_isnt_waited_for(self):
        """On Linux it counts as there until somebody asks for its result, which took 10 seconds more."""
        child = subprocess.Popen(["sleep", "60"], start_new_session=True)
        self.addCleanup(child.wait)
        self.addCleanup(child.kill)
        began = time.monotonic()
        local_checks.end_group(child)
        self.assertLess(time.monotonic() - began, 4)
        self.assertEqual(child.wait(), -signal.SIGTERM)

    def test_the_same_code_is_not_run_twice(self):
        count = self.home / "count"
        self.facts(f"echo x >> '{count}'")
        self.run_checks()
        self.assertEqual(self.run_checks()[0], 0)
        self.assertEqual((count.read_text(), self.states()), ("x\n", ["pending", "success", "success"]))
        self.run_checks("--again")
        self.assertEqual(count.read_text(), "x\nx\n")
        self.facts(f"echo y >> '{count}'")
        self.run_checks()
        self.assertEqual(count.read_text(), "x\nx\ny\n")

    def test_a_dry_run_posts_nothing(self):
        self.assertEqual(self.run_checks("--dry-run")[0], 0)
        self.assertEqual(self.posts(), [])
        self.assertIn("$ test -f feature.txt", self.log())

    def test_only_listed_variables_reach_the_commands(self):
        self.facts("env", env=["WANTED"])
        others = {name: "s3cret" for name in ("GH_TOKEN", "GH_PAT", "DATABASE_URL", "AWS_ACCESS_KEY_ID", "OTHER")}
        self.assertEqual(self.run_checks(**others, WANTED="listed", LC_ALL="C")[0], 0)
        log = self.log()
        self.assertNotIn("s3cret", log)
        for line in ("CI=1", "WANTED=listed", "LC_ALL=C", f"HOME={self.home}"):
            self.assertIn(f"{line}\n", log)
        self.facts("env", env=["A=b"])
        self.assertEqual(self.run_checks()[0], 2)

    def test_a_failure_inside_a_pipe_counts(self):
        self.facts("false | cat")
        self.assertEqual(self.run_checks()[0], 1)
        self.assertEqual(self.states()[-1], "failure")

    def test_a_pass_is_not_posted_once_the_head_or_base_moved(self):
        later = json.dumps({"state": "open", "head": {"sha": "f" * 40, "repo": {"full_name": REPOSITORY}},
                            "base": {"ref": "develop"}})
        self.git(self.work, "checkout", "--quiet", "-B", "develop", "origin/develop")
        self.commit("newer", {"newer.txt": "x\n"})
        for check, words in ((f"echo '{later}' > '{self.home / 'pr-7.json'}'", "the pull request moved"),
                             (f"git -C '{self.work}' push --quiet origin develop", "develop moved")):
            self.pr_says(7, self.head)
            self.facts(check)
            code, out = self.run_checks()
            self.assertEqual(code, 1, out)
            self.assertIn(words, out)
            self.assertEqual(self.states()[-1], "pending")
            self.assertIn("Run again", self.posts()[-1]["description"])
        self.assertNotIn("success", self.states())
        self.assertEqual({post["sha"] for post in self.posts()}, {self.head})

    def test_a_command_over_the_time_limit_is_stopped(self):
        pid = self.home / "pid"
        self.facts(f"trap '' TERM; sleep 60 & echo $! > '{pid}'; wait", minutes=0.02)
        code, out = self.run_checks()
        self.assertEqual(code, 1, out)
        self.assertIn("time limit", out)
        self.assert_gone(int(pid.read_text()))
        self.assertEqual(self.posts()[-1]["description"], local_checks.NOT_RUN)
        self.assert_clean()

    def test_read_only_folders_left_behind_are_removed(self):
        self.facts("mkdir -p cache/deep && touch cache/deep/file && chmod -R a-w cache")
        for _ in range(2):
            self.assertEqual(self.run_checks("--again")[0], 0)
            self.assert_clean()

    def test_what_is_printed_is_plain_text(self):
        state = {"repository": REPOSITORY, "finished": {"profile": "/nowhere/\x1b[31mred\x07\nnext"}}
        (self.takeover / "state.json").write_text(json.dumps(state))
        code, out = self.run_checks()
        self.assertEqual(code, 2)
        self.assertTrue(out.rstrip("\n").isprintable(), repr(out))
        self.assertNotIn("[31m", out)

    def test_a_check_that_outlives_a_killed_script_keeps_its_locks(self):
        started, go = self.home / "started", self.home / "go"
        check = f"echo \"$PWD\" >> '{started}'; while [ ! -e '{go}' ]; do sleep 0.1; done"
        for exclusive in (["port 5432"], []):
            started.unlink(missing_ok=True)
            go.unlink(missing_ok=True)
            self.facts(check, exclusive=exclusive)
            first = self.start("--again")
            self.wait_for(started)
            first.kill()
            first.communicate()
            second = self.start("--again")
            # Exclusive: the second waits. Otherwise it takes another folder and leaves the first one's alone.
            if exclusive:
                self.assertIn("Waiting", second.stderr.readline())
                time.sleep(0.5)
            else:
                for _ in range(600):
                    if len(started.read_text().splitlines()) == 2:
                        break
                    time.sleep(0.1)
            folders = started.read_text().splitlines()
            self.assertEqual(len(set(folders)), 1 if exclusive else 2, folders)
            self.assertTrue(Path(folders[0]).is_dir())
            go.touch()
            out, err = second.communicate(timeout=30)
            self.assertEqual(second.returncode, 0, out + err)

    def wait_for(self, path):
        for _ in range(300):
            if path.exists() and path.read_text().endswith("\n"):
                return path.read_text()
            time.sleep(0.1)
        self.fail(f"{path.name} never appeared")

    def assert_gone(self, pid):
        for _ in range(100):
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            time.sleep(0.1)
        self.fail("a child is still running")

    def test_stopping_cleans_up_and_leaves_nothing_running(self):
        pid = self.home / "pid"
        self.facts(f"sleep 60 & echo $! > '{pid}'; wait")
        for number in (signal.SIGTERM, signal.SIGINT):
            pid.unlink(missing_ok=True)
            process = self.start()
            child = int(self.wait_for(pid))
            process.send_signal(number)
            out, _ = process.communicate(timeout=30)
            self.assertEqual(process.returncode, 1, out)
            self.assert_gone(child)
            self.assertEqual(self.posts()[-1]["description"], local_checks.NOT_RUN)
            self.assert_clean()

    def test_leftovers_of_a_killed_run_are_cleaned_at_the_next(self):
        pid = self.home / "pid"
        self.facts(f"echo $PPID $$ > '{pid}'; sleep 60")
        process = self.start()
        self.wait_for(pid)
        process.kill()
        process.communicate()
        group = os.getpgid(int(pid.read_text().split()[0]))
        os.killpg(group, signal.SIGKILL)
        self.assertEqual(len(self.git(self.app, "worktree", "list").splitlines()), 2)
        self.facts("true")
        self.assertEqual(self.run_checks()[0], 0)
        self.assert_clean()

    def test_an_exclusive_app_runs_one_check_at_a_time(self):
        self.pull_request(8, {"other.txt": "x\n"})
        busy = self.home / "busy"
        self.facts(f"mkdir '{busy}' && sleep 1 && rmdir '{busy}'", exclusive=["port 5432"])
        both = [self.start(number=number) for number in (7, 8)]
        for process in both:
            out, err = process.communicate(timeout=60)
            self.assertEqual(process.returncode, 0, out + err)


    def results(self):
        return [json.loads(line)["result"] for line in (self.takeover / "local-checks.jsonl").read_text().splitlines()]

    def test_a_failure_on_an_overloaded_computer_is_no_result_and_the_next_run_is_alone(self):
        self.facts("false")
        code, out = self.run_checks("--busy", "0")
        self.assertEqual(code, 1, out)
        self.assertIn("overloaded", out)
        self.assertEqual((self.posts()[-1]["state"], self.posts()[-1]["description"]), ("pending", local_checks.NOT_RUN))
        self.assertEqual(self.results(), ["overloaded"])
        # The next one waits for every place in the queue, and only then counts.
        slots = self.home / ".crewcontrol" / "heavy"
        busy = heavy_run.take(slots / "slot-2.lock")
        process = self.start()
        time.sleep(3)
        self.assertIsNone(process.poll())
        busy.close()
        out, err = process.communicate(timeout=60)
        self.assertEqual(process.returncode, 1, out + err)
        self.assertEqual((self.posts()[-1]["state"], self.results()), ("failure", ["overloaded", "failure"]))
        self.assert_clean()

    def test_every_step_goes_as_a_review_and_only_the_first_asks_for_room(self):
        self.facts("true")
        self.assertEqual(self.run_checks()[0], 0)
        lines = (self.home / ".crewcontrol" / "heavy" / "answers.jsonl").read_text().splitlines()
        self.assertEqual([(one["who"], one["kind"], one["answer"]) for one in map(json.loads, lines)],
                         [("review-7", "review", "go"), ("review-7", "review", "over")] * 2)
        steps = []

        def step(_profile, options, *_rest):
            steps.append("--carries-on" in options)
            return 0
        with mock.patch.dict(os.environ, self.env), mock.patch.object(local_checks, "run_step", step):
            self.assertEqual(local_checks.check(self.app, 7, True, True, [], merge_wait=0, seat_dir=self.home / "seat")[0], 0)
        self.assertEqual(steps, [False, True])

    def test_a_check_takes_its_turn_in_the_apps_line(self):
        slots, lock, turns = self.home / "slots", self.home / "app.lock", []
        slots.mkdir()
        (slots / room.SWITCH).touch()

        def check():
            with local_checks.app_turn("someone/app", [], local_checks.asks_for_room(7)) as held:
                turns.append(held is not None)
        with mock.patch.object(heavy_run, "SLOTS_DIR", slots), mock.patch.object(heavy_run, "app_lock", lambda _name: lock), \
                room.Line(room.app_line(lock), room.NORMAL, time.time() - 5) as earlier:
            self.assertTrue(earlier())
            waits = threading.Thread(target=check)
            waits.start()
            time.sleep(0.7)
            self.assertEqual(turns, [])
            earlier.__exit__()
            waits.join(10)
        self.assertEqual(turns, [True])

    def test_the_check_of_an_urgent_ticket_goes_first_in_the_apps_line(self):
        slots, lock, order, waits = self.home / "slots", self.home / "app.lock", [], []
        with mock.patch("sys.stdout"):
            room.main(["--slots-dir", str(slots), "on"])
            room.main(["--slots-dir", str(slots), "urgent", "APP-9", "--pr", "9"])

        def check(number):
            with local_checks.app_turn("someone/app", [], local_checks.asks_for_room(number)):
                order.append(number)
        with mock.patch.object(heavy_run, "SLOTS_DIR", slots), mock.patch.object(heavy_run, "app_lock", lambda _name: lock):
            held = heavy_run.take(lock)
            for number in (8, 9):
                waits.append(threading.Thread(target=check, args=(number,)))
                waits[-1].start()
                end = time.monotonic() + 10
                while len(list(room.app_line(lock).glob("*.wait"))) < len(waits) and time.monotonic() < end:
                    time.sleep(0.05)
            held.close()
            for one in waits:
                one.join(10)
        self.assertEqual(order, [9, 8])

    def test_the_seat_is_asked_for_as_urgent_only_when_it_is(self):
        self.facts("true", exclusive=["the simulator"])
        for on, line in ((False, "check"), (True, "urgent")):
            slots, lines = self.home / f"slots-{on}", []
            with mock.patch("sys.stdout"):
                room.main(["--slots-dir", str(slots), "on" if on else "off"])
                room.main(["--slots-dir", str(slots), "urgent", "APP-9", "--pr", "7"])

            @contextlib.contextmanager
            def seat(_folder, _what, _stopped, _door, line):
                lines.append(line)
                yield None
            nothing = local_checks.EVERYTHING, {"install": None, "check": "true"}, True
            with mock.patch.dict(os.environ, self.env), mock.patch.object(heavy_run, "SLOTS_DIR", slots), \
                    mock.patch.object(room, "load", lambda: 1), mock.patch.object(local_checks, "xcode_seat", seat), \
                    mock.patch.object(local_checks, "what_to_run", lambda *_: nothing), \
                    mock.patch.object(local_checks, "run_step", lambda *_: 0):
                local_checks.check(self.app, 7, True, True, [], merge_wait=0, seat_dir=self.home / "seat")
            self.assertEqual(lines, [line])

    def test_it_waits_for_the_load_before_the_seat_and_is_first_in_the_apps_line_with_it(self):
        slots, happened = self.home / "slots", []
        with mock.patch("sys.stdout"):
            room.main(["--slots-dir", str(slots), "on"])

        @contextlib.contextmanager
        def seat(*_):
            happened.append("the seat")
            yield mock.Mock(**{"fileno.return_value": 0})

        @contextlib.contextmanager
        def app_turn(_repository, _stopped, asking):
            happened.append(("the app's lock", asking.rank()))
            yield None
        everything = local_checks.EVERYTHING, {"install": None, "check": "true"}, True
        self.facts("true", exclusive=["the simulator"])
        with mock.patch.dict(os.environ, self.env), mock.patch.object(heavy_run, "SLOTS_DIR", slots), \
                mock.patch.object(room, "wait_for_the_load", lambda *_: happened.append("the load")), \
                mock.patch.object(local_checks, "xcode_seat", seat), mock.patch.object(local_checks, "app_turn", app_turn), \
                mock.patch.object(local_checks, "what_to_run", lambda *_: everything), \
                mock.patch.object(local_checks, "run_step", lambda *_: 0):
            local_checks.check(self.app, 7, True, True, [], merge_wait=0, seat_dir=self.home / "seat")
        self.assertEqual(happened, ["the load", "the seat", ("the app's lock", room.HOLDS)])

    def test_the_record_says_the_highest_load(self):
        self.assertEqual(self.run_checks()[0], 0)
        entry = json.loads((self.takeover / "local-checks.jsonl").read_text().splitlines()[-1])
        said = [int(one) for one in re.findall(r"^heavy_run: .*\(highest load (\d+),", self.log(), re.MULTILINE)]
        self.assertTrue(said)
        self.assertEqual(entry["highest"], max(said))

    def test_overload_never_turns_a_failure_into_a_pass(self):
        self.facts("false")
        for _ in range(3):
            self.assertEqual(self.run_checks("--busy", "0")[0], 1)
        self.assertEqual(set(self.states()), {"pending"})
        self.facts("true")
        self.assertEqual(self.run_checks("--busy", "0")[0], 0)      # a pass is a pass, however busy it was

    def test_the_same_code_waiting_its_turn_is_run_once(self):
        count = self.home / "count"
        self.facts(f"echo x >> '{count}'; sleep 2", exclusive=["port 5432"])
        both = [self.start() for _ in range(2)]
        for process in both:
            out, err = process.communicate(timeout=60)
            self.assertEqual(process.returncode, 0, out + err)
        self.assertEqual(count.read_text(), "x\n")

    def test_the_next_one_waits_for_the_merge_and_tests_with_it(self):
        other = self.pull_request(8, {"other.txt": "x\n"})
        started = self.home / "started"
        self.facts(f"echo x >> '{started}'; ls", exclusive=["port 5432"])
        self.assertEqual(self.run_checks(number=8)[0], 0)
        process = self.start("--merge-wait", "60")
        self.assertIn("pull request 8 just passed", process.stderr.readline())
        self.assertEqual(started.read_text(), "x\n")
        self.git(self.work, "push", "--quiet", "origin", f"{other}:refs/heads/develop")
        closed = json.loads((self.home / "pr-8.json").read_text()) | {"state": "closed"}
        (self.home / "pr-8.json").write_text(json.dumps(closed))
        out, err = process.communicate(timeout=60)
        self.assertEqual(process.returncode, 0, out + err)
        self.assertIn(f"develop {other[:7]}", out)
        self.assertIn("other.txt\n", self.log())
        self.assertEqual(started.read_text(), "x\nx\n")

    def test_a_version_replaced_while_it_waited_is_not_run(self):
        self.facts("true", exclusive=["port 5432"])
        with local_checks.locked(self.home / ".crewcontrol/locks/local-checks-acme__recipe-box.lock", []):
            process = self.start()
            self.assertIn("Waiting", process.stderr.readline())
            self.git(self.work, "checkout", "--quiet", "--detach", self.head)
            newer = self.commit("newer", {"feature.txt": "newer\n"})
            self.git(self.work, "push", "--quiet", "origin", "HEAD:refs/pull/7/head")
            self.pr_says(7, newer)
        out, err = process.communicate(timeout=60)
        self.assertEqual(process.returncode, 1, out + err)
        self.assertIn("moved while this waited", out)
        self.assertNotIn("success", self.states())

    SIDES = {"always": "echo ran-always", "everything": ["app/contract.json", "Makefile"], "parts": {
        "server": {"paths": ["server/"], "check": "echo ran-server"}, "app": {"paths": ["app/"], "check": "echo ran-app"},
        "documents": {"paths": ["docs/", "*.md"], "check": None}}}

    def sided(self, files, base="feature/x", **sides):
        """A new version of pull request 7 with these files, for an app with sides."""
        self.facts("echo ran-everything", sides={**self.SIDES, **sides})
        self.git(self.work, "push", "--quiet", "--force", "origin", "origin/develop:refs/heads/feature/x")
        self.git(self.work, "checkout", "--quiet", "-B", "side", "origin/develop")
        self.head = self.commit("side", files)
        self.git(self.work, "push", "--quiet", "--force", "origin", "HEAD:refs/pull/7/head")
        self.pr_says(7, self.head, base=base)

    def ran(self):
        return [line[4:] for line in self.log().splitlines() if line.startswith("ran-")]

    def test_a_ticket_gets_only_the_side_it_changes(self):
        for files, ran, said in (({"server/a.py": "a = 1\n"}, ["always", "server"], "Passed server only"),
                                 ({"app/a.txt": "1", "docs/a.md": "1"}, ["always", "app"], "Passed app only"),
                                 ({"docs/b.md": "1", "README.md": "1"}, ["always"], "Passed documents only"),
                                 ({"server/prompt.md": "1"}, ["always", "server"], "Passed server only")):
            with self.subTest(files):
                self.sided(files)
                code, out = self.run_checks()
                self.assertEqual(code, 0, out + self.log())
                self.assertEqual(self.ran(), ran)
                self.assertTrue(self.posts()[-1]["description"].startswith(said), self.posts()[-1])
                self.assertIn(said, out)
                self.assertEqual(self.crew_reads_cover(self.posts()[-1]), "part")
        self.assert_clean()

    def test_everything_runs_when_one_side_isnt_proven_enough(self):
        for files, base in (({"server/a.py": "a = 1\n", "app/a.txt": "1"}, "feature/x"), ({"app/contract.json": "1"}, "feature/x"),
                            ({"server/a.py": "a = 2\n", "Makefile": "x"}, "feature/x"), ({"unknown.txt": "1"}, "feature/x"), ({".claude/rules.md": "1"}, "feature/x"),
                            ({"server/a.py": "a = 3\n"}, "develop")):
            with self.subTest(files, base=base):
                self.sided(files, base)
                code, out = self.run_checks()
                self.assertEqual((code, self.ran()), (0, ["everything"]), out)
                self.assertEqual(self.crew_reads_cover(self.posts()[-1]), "everything")

    def test_a_file_moved_or_deleted_counts_where_it_was(self):
        repo = local_checks.Repo(self.work)
        self.commit("first", {"server/a.py": "a = 1\n" * 20, "docs/a.md": "1"})
        self.git(self.work, "mv", "server/a.py", "docs/a.py")
        self.git(self.work, "rm", "--quiet", "docs/a.md")
        self.git(self.work, "commit", "--quiet", "-m", "moved")
        self.assertEqual(sorted(local_checks.changed_files(repo, "HEAD~1", "HEAD^{tree}")),
                         ["docs/a.md", "docs/a.py", "server/a.py"])

    def test_a_pass_of_one_side_is_never_reused_as_everything(self):
        self.sided({"server/a.py": "a = 1\n"})
        self.assertEqual(self.run_checks()[0], 0)
        self.assertIn("same code as an earlier run", (self.run_checks(), self.posts()[-1]["description"])[1])
        self.assertEqual(self.crew_reads_cover(self.posts()[-1]), "part")
        self.pr_says(7, self.head, base="develop")      # the same code, now on its way to staging
        self.assertEqual(self.run_checks()[0], 0)
        self.assertEqual(self.ran(), ["everything"])
        self.pr_says(7, self.head, base="feature/x")    # the other way round is fine, and says what it was
        self.assertIn("Passed everything earlier", self.run_checks()[1])
        self.assertEqual(self.crew_reads_cover(self.posts()[-1]), "everything")

    def test_a_later_failure_of_one_side_undoes_an_earlier_pass_of_everything(self):
        self.sided({"server/a.py": "a = 1\n"}, "develop")
        self.assertEqual(self.run_checks()[0], 0)
        self.sided({"server/a.py": "a = 1\n"}, always="false")
        self.assertEqual(self.run_checks("--again")[0], 1)
        self.assertIn("(ran server)", self.posts()[-1]["description"])
        self.pr_says(7, self.head, base="develop")
        self.assertNotIn("earlier", self.run_checks()[1])

    def test_sides_that_cant_be_trusted_are_refused(self):
        self.assertIsNone(local_checks.sides_problem(None))
        self.assertIsNone(local_checks.sides_problem(self.SIDES))
        parts = self.SIDES["parts"]
        for wrong in ({}, [], self.SIDES | {"always": None}, self.SIDES | {"everything": []}, self.SIDES | {"parts": {}},
                      self.SIDES | {"parts": {"server": parts["server"]}}, self.SIDES | {"parts": parts | {"check": parts["app"]}},
                      *(self.SIDES | {"parts": parts | {"app": {"paths": paths, "check": "true"}}}
                        for paths in ([], ["*"], ["/"], ["**/"], ["app/**"], ["/app"], ["../app/"], "app/"))):
            self.assertIsNotNone(local_checks.sides_problem(wrong), wrong)
        self.facts("true", sides={})
        code, out = self.run_checks()
        self.assertEqual((code, self.posts()), (2, []), out)

    # an app built with Xcode (D-081)

    XCODE = {"always": "echo ran-always", "contract": ["app/Kit/Sources/API/openapi.json"], "everything": ["Makefile"],
             "without_xcode": "echo ran-without", "parts": {
                 "server": {"paths": ["server/"], "check": "echo ran-server", "xcode": False},
                 "kit": {"paths": ["app/Kit/Sources/Core/", "app/Kit/Sources/API/", "app/Kit/Tests/"],
                         "check": "echo ran-kit", "xcode": False},
                 "app": {"paths": ["app/Main/", "app/Kit/Sources/Device/", "app/Kit/Package.swift"],
                         "check": "echo ran-app", "includes": ["kit"]},
                 "documents": {"paths": ["docs/"], "check": None, "xcode": False}}}

    def picked(self, *changed, partly=True, sides=None, xcode=True):
        covers, commands, seat = local_checks.what_to_run({"install": "i", "check": "c"}, sides or self.XCODE, partly, changed,
                                                          xcode)
        return covers, [name for name in commands if name != "install"], seat

    def test_what_runs_for_each_kind_of_ticket(self):
        self.assertIsNone(local_checks.sides_problem(self.XCODE, True))
        core, contract, rest = "app/Kit/Sources/Core/a.swift", "app/Kit/Sources/API/openapi.json", local_checks.NO_SCREENS
        everything, without = ("everything", ["check"], True), (rest, ["always", "without_xcode"], False)
        for changed, expected in (
                ([core], ("kit", ["always", "kit"], False)), (["server/a"], ("server", ["always", "server"], False)),
                (["app/Kit/Tests/a.swift", "docs/a"], ("kit", ["always", "kit"], False)),
                (["docs/a"], ("documents", ["always"], False)),
                ([core, "server/a"], without), ([contract], without), ([contract, "server/a"], without), ([contract, core], without),
                (["app/Main/a"], ("app", ["always", "app"], True)), (["app/Main/a", core], ("app", ["always", "app"], True)),
                (["app/Kit/Sources/Device/a"], ("app", ["always", "app"], True)),
                (["app/Kit/Package.swift", core], ("app", ["always", "app"], True)),
                (["app/Main/a", "server/a"], everything), (["app/Main/a", contract], everything),
                (["app/Main/a", core, "server/a"], everything), (["Makefile"], everything), (["Makefile", core], everything),
                (["scripts/a"], everything), (["app/Kit/Sources/New/a"], everything), ([".claude/a"], everything), ([], everything)):
            with self.subTest(changed):
                self.assertEqual(self.picked(*changed), expected)
                self.assertEqual(self.picked(*changed, partly=False), everything)

    def test_a_file_that_two_sides_name_runs_everything_even_if_one_includes_the_other(self):
        parts = self.XCODE["parts"]
        wide = self.XCODE | {"parts": parts | {"kit": parts["kit"] | {"paths": ["app/Kit/"]}}}
        self.assertIsNone(local_checks.sides_problem(wide, True))
        self.assertEqual(self.picked("app/Kit/Package.swift", sides=wide)[0], "everything")
        self.assertEqual(self.picked("app/Kit/Other/a", sides=wide)[0], "kit")

    def test_a_forgotten_word_means_it_needs_xcode(self):
        parts = {name: {key: value for key, value in part.items() if key != "xcode"}
                 for name, part in self.XCODE["parts"].items()}
        sides = self.XCODE | {"parts": parts}
        self.assertIsNone(local_checks.sides_problem(sides, True))
        self.assertEqual(self.picked("server/a", sides=sides), ("server", ["always", "server"], True))
        self.assertEqual(self.picked("docs/a", sides=sides)[2], True)
        self.assertEqual(self.picked("server/a", "app/Kit/Tests/a", sides=sides)[0], "everything")

    def test_todays_facts_never_need_the_seat(self):
        for changed, covers in ((["server/a"], "server"), (["app/a", "docs/a"], "app"), (["server/a", "app/a"], "everything")):
            self.assertEqual(self.picked(*changed, sides=self.SIDES, xcode=False)[::2], (covers, False))
        self.sided({"server/a.py": "a = 1\n"})
        self.assertEqual(self.run_checks()[0], 0)
        self.assertFalse((self.home / ".crewcontrol" / "xcode").exists())

    def test_new_words_that_cant_be_trusted_are_refused(self):
        parts, good = self.XCODE["parts"], self.XCODE

        def with_part(name, **change):
            return good | {"parts": parts | {name: parts[name] | change}}
        for wrong in (good | {"without_xcode": ""}, good | {"contract": []}, good | {"other": "x"},
                      {key: value for key, value in good.items() if key != "without_xcode"},
                      with_part("app", includes=[]), with_part("app", includes=["app"]), with_part("app", includes=["nobody"]),
                      with_part("app", includes="kit"), with_part("app", includes=["documents"]), with_part("kit", includes=["app"]),
                      with_part("documents", includes=["kit"]), with_part("app", xcode="no"), with_part("app", other=1),
                      good | {"parts": parts | {"app": parts["app"] | {"xcode": False}, "kit": parts["kit"] | {"xcode": True}}}):
            self.assertIsNotNone(local_checks.sides_problem(wrong, True), wrong)
        self.assertIn("checks.xcode", local_checks.sides_problem(good, False))
        self.assertIn("checks.xcode", local_checks.sides_problem(self.SIDES | {"parts": self.SIDES["parts"] | {
            "app": {"paths": ["app/"], "check": "x", "xcode": True}}}, False))
        self.facts("true", xcode="yes")
        self.assertEqual(self.run_checks()[0], 2)

    @unittest.skipUnless(sys.platform == "darwin", XCODE_ONLY)
    def test_the_parts_without_screens_never_count_as_everything(self):
        self.sided({"server/a.py": "a = 1\n", "app/Kit/Tests/a.txt": "1"})
        self.facts("echo ran-everything", sides=self.XCODE, xcode=True)
        code, out = self.run_checks(*self.seat())
        self.assertEqual((code, self.ran()), (0, ["always", "without"]), out)
        self.assertEqual(self.crew_reads_cover(self.posts()[-1]), "part")
        self.assertFalse(self.seat_folder.exists())         # it never asked for the seat
        self.pr_says(7, self.head, base="develop")
        self.assertEqual(self.run_checks(*self.seat())[0], 0)
        self.assertEqual(self.ran(), ["everything"])
        self.assertEqual(self.crew_reads_cover(self.posts()[-1]), "everything")

    def seat(self):
        """Not the folder of the home here: a seat there would look for Apple's real service, and stop it."""
        self.seat_folder = self.home / "seat"
        return "--seat-dir", str(self.seat_folder)

    @unittest.skipUnless(sys.platform == "darwin", XCODE_ONLY)
    def test_a_check_that_needs_xcode_waits_for_the_seat_and_one_that_doesnt_goes_on(self):
        self.sided({"app/Main/a.txt": "1"})
        self.git(self.work, "checkout", "--quiet", "-B", "other", "origin/develop")
        kit = self.commit("kit", {"app/Kit/Tests/a.txt": "1"})
        self.git(self.work, "push", "--quiet", "origin", "HEAD:refs/pull/8/head")
        self.pr_says(8, kit, base="feature/x")
        self.facts("true", sides=self.XCODE, xcode=True, exclusive=["simulator"])
        options = self.seat()
        with heavy_run.seat_module().take(self.seat_folder, "somebody else"):
            process = self.start(*options)
            self.assertIn("somebody else has the seat", process.stderr.readline())
            self.assertEqual(self.run_checks(*options, number=8)[0], 0)     # the app's turn is free for it
            self.assertIsNone(process.poll())
        out, err = process.communicate(timeout=60)
        self.assertEqual(process.returncode, 0, out + err)
        entry = json.loads((self.takeover / "local-checks.jsonl").read_text().splitlines()[-1])
        self.assertEqual((entry["covers"], entry["xcode"], entry["waited"] > 1), ("app", True, True))
        with heavy_run.seat_module().take(self.seat_folder, "the next one") as free:
            self.assertTrue(free)

    @unittest.skipUnless(sys.platform == "darwin", XCODE_ONLY)
    def test_the_seat_stays_taken_while_the_check_runs_even_if_this_script_is_killed(self):
        started, go, seat = self.home / "started", self.home / "go", heavy_run.seat_module()
        self.sided({"app/Main/a.txt": "1"})
        parts = self.XCODE["parts"]
        waits = f"echo x > '{started}'; while [ ! -e '{go}' ]; do sleep 0.1; done"
        self.facts("true", sides=self.XCODE | {"parts": parts | {"app": parts["app"] | {"check": waits}}}, xcode=True)
        process = self.start(*self.seat())
        self.wait_for(started)
        process.kill()
        process.communicate()
        self.assertIsNone(seat.take(self.seat_folder, "a second one"))
        go.touch()
        for _ in range(100):
            file = seat.take(self.seat_folder, "the next one")
            if file:
                break
            time.sleep(0.1)
        self.assertIsNotNone(file)
        file.close()

    @unittest.skipUnless(sys.platform == "darwin", XCODE_ONLY)
    def test_the_seat_is_free_while_a_check_waits_for_a_merge(self):
        other = self.pull_request(8, {"docs/a": "x\n"})
        self.git(self.work, "push", "--quiet", "--force", "origin", "origin/develop:refs/heads/feature/x")
        self.pr_says(8, other, base="feature/x")
        self.sided({"app/Main/a.txt": "1"})
        self.facts("true", sides=self.XCODE, xcode=True, exclusive=["simulator"])
        options, module = self.seat(), heavy_run.seat_module()
        self.assertEqual(self.run_checks(*options, number=8)[0], 0)
        with module.take(self.seat_folder, "somebody else"):        # so that it finds the pass once it has the seat, too
            process = self.start(*options, "--merge-wait", "60")
            self.assertIn("pull request 8 just passed", process.stderr.readline())
        for _ in range(5):
            with module.take(self.seat_folder, "the next one") as free:
                self.assertTrue(free)
            time.sleep(0.1)
        closed = json.loads((self.home / "pr-8.json").read_text()) | {"state": "closed"}
        (self.home / "pr-8.json").write_text(json.dumps(closed))
        out, err = process.communicate(timeout=60)
        self.assertEqual(process.returncode, 0, out + err)

    @unittest.skipUnless(sys.platform == "darwin", XCODE_ONLY)
    def test_a_pass_that_comes_while_it_waits_for_the_seat_doesnt_keep_the_seat_either(self):
        self.sided({"app/Main/a.txt": "1"})
        self.facts("true", sides=self.XCODE, xcode=True, exclusive=["simulator"])
        options, module = self.seat(), heavy_run.seat_module()
        with module.take(self.seat_folder, "somebody else"):
            process = self.start(*options, "--merge-wait", "60")
            self.assertIn("somebody else has the seat", process.stderr.readline())
            self.git(self.work, "checkout", "--quiet", "-B", "other", "origin/develop")
            kit = self.commit("kit", {"app/Kit/Tests/a.txt": "1"})
            self.git(self.work, "push", "--quiet", "origin", "HEAD:refs/pull/8/head")
            self.pr_says(8, kit, base="feature/x")
            self.assertEqual(self.run_checks(*options, number=8)[0], 0)
        self.assertIn("pull request 8 just passed", process.stderr.readline())
        with module.take(self.seat_folder, "the next one") as free:
            self.assertTrue(free)
        (self.home / "pr-8.json").write_text(json.dumps({"state": "closed", "head": {"sha": kit, "repo": {"full_name": REPOSITORY}},
                                                         "base": {"ref": "feature/x"}}))
        out, err = process.communicate(timeout=60)
        self.assertEqual(process.returncode, 0, out + err)

    def stand_in(self):
        """A part marked as needing no Xcode, whose check builds with it all the same."""
        tool = self.home / "xcodebuild"
        (self.home / "main.c").write_text("#include <unistd.h>\nint main(void) { sleep(8); return 0; }\n")
        subprocess.run(["cc", "-o", str(tool), str(self.home / "main.c")], check=True)
        self.sided({"server/a.py": "a = 1\n"})
        parts = self.XCODE["parts"]
        self.facts("true", xcode=True, sides=self.XCODE | {
            "parts": parts | {"server": parts["server"] | {"check": f"'{tool}' build"}}})

    @unittest.skipUnless(sys.platform == "darwin", XCODE_ONLY)
    @unittest.skipUnless(shutil.which("cc"), "needs a compiler for the stand-in")
    def test_a_wrong_word_about_xcode_is_no_failed_check(self):
        self.stand_in()
        options = self.seat()
        self.seat_folder.mkdir()
        (self.seat_folder / "on").touch()
        code, out = self.run_checks(*options)
        self.assertEqual((code, self.states()[-1]), (1, "pending"), out)
        self.assertIn("without the seat", out)
        self.assertIn("`checks.xcode`", out)        # an app without the new words has that one wrong

    @unittest.skipUnless(Path("/usr/bin/sandbox-exec").exists(), "needs macOS")
    def test_inside_the_fence_a_failed_test_is_failed_and_a_refusal_is_not(self):
        options = self.seat()
        self.seat_folder.mkdir()
        (self.seat_folder / "marks").touch()
        (self.home / f"crew-xcrun-{os.getuid()}{str(self.home).replace('/', '-')}").touch()     # or the fence looks for Xcode's tools
        refused = "/usr/bin/sandbox-exec -p '(version 1)(allow default)' true"
        for check, state in (("echo '1 failed'; false", "failure"), (refused, "pending"), ("/bin/launchctl version | cat", "pending"),
                             (f"{refused}; seq 5000; echo '1 failed'; exit 2", "pending"), ("true", "success")):
            self.facts(check)
            code, out = self.run_checks(*options, "--again", TMPDIR=str(self.home))
            self.assertEqual((self.states()[-1], code), (state, int(state != "success")), out)
            self.assertEqual("fence" in out, state == "pending", out)
            self.assertEqual(heavy_run.INSIDE_FENCE in self.log(), state != "success")

    @unittest.skipUnless(sys.platform == "darwin", XCODE_ONLY)
    @unittest.skipUnless(shutil.which("cc"), "needs a compiler for the stand-in")
    def test_a_check_through_the_door_is_held_to_the_seat_before_it_is_switched_on(self):
        self.stand_in()
        code, out = self.run_checks(*self.seat(), CREW_FROM_DOOR="1")
        self.assertEqual((code, self.states()[-1]), (1, "pending"), out)

    @unittest.skipUnless(sys.platform == "darwin", XCODE_ONLY)
    def test_every_feature_may_get_a_part_and_always_gets_everything_as_a_whole(self):
        for feature in ("feature/x", "feature/any-other-idea"):
            self.sided({"app/Kit/Tests/a.txt": feature})
            self.git(self.work, "push", "--quiet", "--force", "origin", f"origin/develop:refs/heads/{feature}")
            self.pr_says(7, self.head, base=feature)
            self.facts("echo ran-everything", sides=self.XCODE, xcode=True)
            self.assertEqual(self.run_checks(*self.seat())[0], 0)
            self.assertEqual(self.ran(), ["always", "kit"])
            self.pr_says(7, self.head, base="develop")
            self.assertEqual(self.run_checks(*self.seat())[0], 0)
            self.assertEqual(self.ran(), ["everything"])

    def test_nothing_starts_while_an_earlier_turn_doesnt_end(self):
        self.sided({"app/Main/a.txt": "1"})
        self.facts("true", sides=self.XCODE, xcode=True)
        seat = heavy_run.seat_module()
        with mock.patch.object(seat, "clean", side_effect=seat.NotClean("process 1")), self.assertRaises(local_checks.NotRun):
            with local_checks.xcode_seat(self.home / "seat", "a check", []):
                self.fail("it started")
        with seat.take(self.home / "seat", "the next one") as free:
            self.assertTrue(free)


if __name__ == "__main__":
    unittest.main()
