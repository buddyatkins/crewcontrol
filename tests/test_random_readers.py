"""D-108: some of a review's readers are drawn to run on Codex. The profile, commits and readings are invented."""
import contextlib
import io
import json
import re
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from tests import test_crew_view
from tests.test_snapshot import A, B, C, D, ROOT, cc, github, pr, reader, readings
import ledger

KEY, SLUG = "T-1", "dark-mode"
NAMED = ["correctness", "tests", "maintainability", "design"]
MODELS = {"low": ("sonnet low", "gpt-6.2-sol medium"), "medium": ("sonnet medium", "gpt-6.2-sol high"),
          "high": ("sonnet high", "gpt-6.2-sol xhigh"), "stuck": ("claude-opus-5-6 medium", "gpt-6.3-astra high")}


class Drawing(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.ledger = Path(folder.name) / "ledger.jsonl"
        self.profile = Path(folder.name) / "app.toml"
        self.usage, self.read_at, self.pulls = {"claude": 10, "codex": 10}, {}, [pr()]
        self.lock = Path(folder.name) / "lock"
        self.enterContext(mock.patch.object(cc, "XCODE_LOCK", self.lock))
        self.settings("random_codex_readers = 2")
        self.record("tickets_created", tickets=[KEY], by="architect", levels={KEY: "medium"})
        self.coded()
        self.record("review_started", pr=7, head=A)

    def settings(self, line, more=""):
        text = (ROOT / "examples/profile.toml").read_text().replace("paused = true", "paused = false")
        self.profile.write_text(text.replace("[models]\n", f"[models]\n{line}\n") + more)

    def record(self, kind, code=0, /, **fields):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            done = ledger.main(["add", str(self.ledger), json.dumps({"design": SLUG, "event": kind} | fields),
                                "--profile", str(self.profile)])
        self.assertEqual(done, code, out.getvalue())
        return out.getvalue()

    def coded(self, provider="claude", ticket=KEY, **fields):
        self.record("ticket_started", ticket=ticket, kind="build", branch="t-1", dispatch="d", level="medium",
                    **({"provider": provider} if provider else {}), **fields)

    def draw(self, *subjects, code=0, **fields):
        said = self.record("readers_drawn", code, **({"ticket": KEY, "pr": 7, "head": A, "round": 1,
                                                     "readers": list(subjects or NAMED)} | fields))
        return said if code else ledger.load(self.ledger)[-1]["drawn"]

    def verdict(self, result="FIX", **fields):
        self.record("verdict", **({"ticket": KEY, "pr": 7, "head": A, "base_sha": D, "verdict": result, "round": 1} | fields))

    def check(self, role, *scope, code=0):
        """What the Reviewer sees: a fresh snapshot, then the real command."""
        profile, now = cc.load_profile(self.profile), datetime.now(timezone.utc)
        times = dict.fromkeys(cc.AGENTS, now.isoformat()) | self.read_at
        raw, _ = reader.assemble(profile, readings(ledger=reader.read_ledger(self.ledger), github=github(*self.pulls),
                                                   usage=self.usage, usage_read_at=times), now)
        status = self.ledger.with_name("snapshot.json")
        reader.save(raw, status)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            done = cc.main(["check", str(self.profile), "review", "--role", role, "--snapshot", str(status),
                            *(scope or ("--ticket", KEY))])
        self.assertEqual(done, code, out.getvalue())
        return out.getvalue()

    def model(self, role, *scope):
        return re.search(r"\((\S+ \S+ \S+)\)", self.check(role, *scope))[1]

    def on_codex(self, *scope, subjects=NAMED):
        return [subject for subject in subjects if self.model(f"reader_{subject}", *scope).startswith("codex")]

    # ---- the setting

    def test_off_nothing_changes(self):
        usual = cc.parse_profile(self.data())
        for line in ("", "random_codex_readers = 0"):
            self.settings(line)
            self.assertEqual(cc.load_profile(self.profile).model_table(), usual.model_table())
            for role in (*cc.READERS, cc.JUDGE):
                self.assertEqual(self.model(role), str(usual.levels["medium"][role]))
            self.assertIn("draws no readers", self.draw(code=2))

    def data(self, count=0, **levels):
        data = reader.cc.tomllib.loads((ROOT / "examples/profile.toml").read_text())
        data["models"]["random_codex_readers"] = count
        for level, roles in levels.items():
            data["models"][level].update(roles)
        return data

    def test_wrong_settings(self):
        for count in (-1, True, "2", 1.5):
            with self.assertRaisesRegex(cc.PolicyError, "random_codex_readers must be a whole number"):
                cc.parse_profile(self.data(count))
        for model in ("claude sonnet max", "claude haiku low"):
            with self.assertRaisesRegex(cc.PolicyError, "models.low.reader_tests .*no matching Codex model"):
                cc.parse_profile(self.data(2, low={"reader_tests": model}))
        data = self.data(2) | {"spend": {"plan_usage_cap_percent": {"claude": 80}}}
        for level in cc.LEVELS:
            data["models"][level]["reader_correctness"] = "claude sonnet high"
        data["models"]["architect_critic"] = "claude sonnet high"
        with self.assertRaisesRegex(cc.PolicyError, "needs a Codex plan limit"):
            cc.parse_profile(data)

    def test_the_matching_model_at_every_level(self):
        example = {"low": ("high", "medium", "medium", "high", "high"),
                   "medium": ("astra medium", "medium", "medium", "high", "high"),
                   "high": ("astra high", "high", "medium", "xhigh", "xhigh"),
                   "stuck": ("astra high", "high", "medium", "xhigh", "xhigh")}
        profile = cc.parse_profile(self.data(2))
        for level, wanted in example.items():
            for role, model in zip(cc.READERS, wanted):
                model = f"codex gpt-6.3-{model}" if "astra" in model else f"codex gpt-6.2-sol {model}"
                self.assertEqual(str(profile.drawn[level][role]), model, (level, role))
        levels = {level: {"reader_tests": f"claude {claude}"} for level, (claude, _) in MODELS.items()}
        profile = cc.parse_profile(self.data(2, **levels))
        for level, (_, codex) in MODELS.items():
            self.assertEqual(str(profile.drawn[level]["reader_tests"]), f"codex {codex}")
        # Whoever asks which plans and programs this app uses hears about them too.
        self.assertEqual(profile.model_table()["low.reader_tests.drawn"].agent, "codex")

    def test_the_level_picks_the_model_and_the_judge_stays(self):
        self.draw("tests")
        for level, model in (("medium", "gpt-6.2-sol medium"), ("high", "gpt-6.2-sol high")):
            if level == "high":
                self.record("ticket_raised", ticket=KEY, level="high", reason="sign-in", by="reviewer")
            self.assertEqual(self.model("reader_tests"), f"codex {model}")
            self.assertEqual(self.model("judge"), str(cc.load_profile(self.profile).levels[level]["judge"]))

    def test_a_reader_the_profile_has_on_codex(self):
        self.settings("random_codex_readers = 1", '\n[models.with_xcode_lock]\nreader_correctness = "claude sonnet high"\n')
        with mock.patch.object(ledger.random, "sample", return_value=["tests"]):
            self.draw()
        self.assertEqual(self.model("reader_correctness"), "codex gpt-6.3-astra medium")     # not drawn: as without a draw
        self.lock.touch()
        self.assertEqual(self.model("reader_correctness"), "claude sonnet high")
        self.verdict()
        self.pulls = [pr(head_sha=B)]
        self.draw("correctness", head=B, round=2)
        self.assertEqual(self.model("reader_correctness"), "codex gpt-6.3-astra high")       # drawn: the profile's own

    # ---- the draw

    def test_two_of_those_that_start_and_all_when_there_are_fewer(self):
        with mock.patch.object(ledger.random, "sample", wraps=ledger.random.sample) as sample:
            drawn = self.draw()
            sample.assert_called_once_with(NAMED, 2)
        self.assertEqual(len(set(drawn)), 2)
        self.assertEqual(sorted(self.on_codex()), sorted({*drawn, "correctness"}))      # that one is on Codex anyway
        for number, subjects in ((8, ["tests"]), (9, ["design", "tests"])):
            self.assertEqual(self.draw(*subjects, pr=number), subjects)

    def test_a_restart_and_a_new_version_in_the_round_keep_the_draw(self):
        first = self.draw()
        with mock.patch.object(ledger.random, "sample", side_effect=AssertionError("drawn again")):
            self.assertEqual(self.draw(), first)
            self.pulls = [pr(head_sha=B)]
            self.assertIn("No draw of the readers is recorded", self.check("reader_tests", code=1))
            self.assertEqual(self.draw(head=B), first)
            self.verdict(head=B, check_failed=True)
            self.assertEqual(self.draw("tests", "design", head=C), first)
            self.assertEqual(self.draw(head=C), first)
        self.pulls = [pr(head_sha=C)]
        self.assertEqual(sorted(self.on_codex()), sorted({*first, "correctness"}))

    def test_a_new_round_is_a_new_draw_and_no_second_try(self):
        with mock.patch.object(ledger.random, "sample", side_effect=[["tests"], ["design"], ["correctness"]]):
            self.assertEqual(self.draw(), ["tests"])
            self.assertIn('Record it with "round": 1', self.draw(round=2, code=2))
            self.verdict()
            self.assertEqual(self.draw(head=B, round=2), ["design"])
            self.assertIn('Record it with "round": 2', self.draw(head=B, round=1, code=2))      # an earlier one neither
            self.record("architect_call", ticket=KEY, call="change_approach")       # after failed checks, without a verdict
            self.assertEqual(self.draw(head=C, round=3), ["correctness"])
        self.pulls = [pr(head_sha=B)]
        self.assertEqual(self.on_codex(subjects=["tests", "design"]), ["design"])

    def test_a_wrong_round_number_blocks_nothing_for_long(self):
        for number, wrong in ((7, 12), (8, 1)):         # too high in round 1, and too low in round 2
            with mock.patch.object(ledger.random, "sample", side_effect=[["tests"], ["design"], ["correctness"]]):
                self.assertEqual(self.draw(pr=number, round=wrong), ["tests"])
                if number == 8:
                    self.verdict(pr=number)
                    self.assertEqual(self.draw(pr=number, head=B, round=wrong), ["tests"])
                self.assertIn(f'Record it with "round": {wrong}', self.draw(pr=number, head=B, round=2, code=2))
                self.assertEqual(self.draw(pr=number, head=B, round=wrong), ["tests"])      # what it says works
                self.verdict(pr=9)                      # another pull request's
                self.assertIn("Not drawn", self.draw(pr=number, head=B, round=2, code=2))
                self.verdict(pr=number, head=B, round=2)
                self.assertEqual(self.draw(pr=number, head=C, round=3), ["design"])
                self.verdict(pr=number, head=C, round=3)
                self.assertEqual(self.draw(pr=number, head=D, round=2), ["correctness"])    # an earlier one, after a verdict

    def test_a_reader_that_isnt_listed_waits_until_it_is(self):
        self.draw("correctness", "tests")
        self.assertIn("doesn't list security", self.check("reader_security", code=1))
        with mock.patch.object(ledger.random, "sample", side_effect=AssertionError("drawn again")):
            self.assertEqual(self.draw("correctness", "tests", "security"), ["correctness", "tests"])
        self.assertEqual(self.on_codex(subjects=["correctness", "tests", "security"]), ["correctness", "tests"])

    def test_the_line_is_checked(self):
        for wrong in ({"drawn": ["tests"]}, {"readers": []}, {"readers": ["tests", "tests"]}, {"readers": ["judge"]},
                      {"readers": "tests"}, {"readers": [["tests"]]}):
            self.assertIn("Not recorded", self.draw(code=2, **wrong))
        out = io.StringIO()
        line = {"design": SLUG, "event": "readers_drawn", "ticket": KEY, "pr": 7, "head": A, "round": 1, "readers": NAMED}
        with contextlib.redirect_stderr(out):
            self.assertEqual(ledger.main(["add", str(self.ledger), json.dumps(line)]), 2)
        self.assertIn("needs --profile", out.getvalue())

    # ---- when a reader may not start

    def test_without_a_draw_no_reader_starts(self):
        for role in cc.READERS:
            self.assertIn("No draw of the readers is recorded for this version", self.check(role, code=1))
        self.check("judge")
        self.check("reviewer")
        self.draw()
        self.assertIn("--feature <slug>", self.check("reader_tests", "--feature", "", code=1))
        self.pulls.append(pr(8, title="T-1: More"))
        self.assertIn("2 open pull requests", self.check("reader_tests", code=1))

    def test_codexs_limit_and_an_unknown_reading(self):
        with mock.patch.object(ledger.random, "sample", return_value=["tests"]):
            self.draw("tests", "design")
        late = (datetime.now(timezone.utc) - timedelta(minutes=12)).isoformat()
        for used, read_at, words in ((80, {}, "has reached its limit"), (None, {}, "usage is unknown"),
                                     (10, {"codex": late}, "out of date")):
            self.usage, self.read_at = {"claude": 10, "codex": used}, read_at
            self.assertIn(words, self.check("reader_tests", code=1))
            self.check("reader_design")
            self.check("judge")

    # ---- Codex never reads its own work because of a draw

    def test_what_codex_wrote(self):
        self.draw("tests", "design")
        self.assertEqual(self.on_codex(subjects=["tests", "design"]), ["tests", "design"])
        self.coded("codex")                                     # a fix, in the same round
        self.assertEqual(self.on_codex(subjects=["tests", "design"]), [])
        self.assertEqual(self.draw("tests", "design"), [])
        self.coded("claude")                                    # Claude has it now, but Codex's code is still there
        self.assertEqual(self.draw("tests", "design"), [])
        self.assertEqual(self.on_codex(subjects=["tests", "design"]), [])
        self.assertEqual(self.on_codex(), ["correctness"])      # the profile's own choice, as before

    def test_an_old_start_that_names_no_provider(self):
        self.coded(None)
        self.assertEqual(self.draw("tests"), ["tests"])
        text = self.profile.read_text()
        self.profile.write_text(re.sub("builder_worker = .*", 'builder_worker = "codex gpt-6.2-sol high"', text))
        self.assertEqual(self.draw("tests"), [])
        self.assertTrue(self.model("reader_tests").startswith("claude"))

    def test_a_start_that_is_marked_or_may_be_codexs(self):
        self.settings("random_codex_readers = 2\ncodex_without_xcode = true")
        self.coded(None)                                        # D-101 is on, so it may be Codex's
        self.assertEqual(self.draw("tests"), [])
        self.assertTrue(self.model("reader_tests").startswith("claude"))
        self.settings("random_codex_readers = 2")               # and off again
        self.assertEqual(self.draw("tests", pr=8), ["tests"])
        self.coded(None, codex_without_xcode=True)              # the mark says it
        self.assertEqual(self.draw("tests", pr=10), [])
        self.assertTrue(self.model("reader_tests").startswith("claude"))
        self.record("tickets_created", tickets=["T-2"], by="architect")
        self.coded(None, "T-2")                                 # Codex has coded here before, so it may be Codex's
        self.assertEqual(self.draw("tests", ticket="T-2", pr=9), [])

    def test_a_whole_feature(self):
        self.record("tickets_created", tickets=["T-2"], by="architect")
        self.record("tickets_created", tickets=["T-9"], by="architect", design="login")
        self.coded("codex", "T-9", design="login")              # another idea's
        self.pulls = [pr(20, title="Dark mode", base="develop", head_branch=f"feature/{SLUG}")]
        whole = {"ticket": None, "pr": 20}
        self.assertIn("No draw", self.check("reader_security", "--feature", SLUG, code=1))
        self.assertEqual(self.draw("security", "design", **whole), ["design", "security"])
        self.assertEqual(self.model("reader_security", "--feature", SLUG), "codex gpt-6.2-sol xhigh")
        self.assertEqual(self.model("judge", "--feature", SLUG), "claude claude-opus-5-6 high")
        self.coded("codex", "T-2")
        self.assertEqual(self.on_codex("--feature", SLUG, subjects=["security", "design"]), [])
        self.assertEqual(self.draw("security", "design", **whole), [])

    def test_a_round_that_codex_reviews_has_no_draw(self):
        self.settings("random_codex_readers = 2\ncodex_without_xcode = true\ncodex_review_at_cap = true")
        self.record("ticket_marked", ticket=KEY, by="architect", screen="no")
        self.ledger.write_text("".join(line + "\n" for line in self.ledger.read_text().splitlines()
                                       if '"ticket_started"' not in line and '"review_started"' not in line))
        self.coded("codex", codex_without_xcode=True)
        self.usage = {"claude": 80, "codex": 10}
        with self.ledger.open("a") as out:      # test_codex_review.py covers how it gets there
            out.write(json.dumps({"ts": ledger.stamp(), "design": SLUG, "event": "review_started", "ticket": KEY, "pr": 7,
                                  "head": A, "round": 1, "provider": "codex"}) + "\n")
        self.assertEqual(self.draw(), [])
        for role in cc.READERS:
            self.assertEqual(self.model(role), "codex gpt-6.3-astra medium")
        self.assertEqual(self.model("judge"), "codex gpt-6.3-astra high")

    # ---- the record

    def test_the_verdict_says_who_read_what(self):
        self.draw()
        self.verdict("PASS", readers={"correctness": "claude", "tests": "codex", "design": "judge"})
        self.assertEqual(ledger.load(self.ledger)[-1]["readers"]["tests"], "codex")
        for wrong in ({"tests": "gpt"}, {"judge": "claude"}, ["tests"], {"tests": ["codex"]}):
            self.record("verdict", 2, ticket=KEY, pr=7, head=A, base_sha=D, verdict="PASS", round=1, readers=wrong)

    def test_crew_view_and_the_board_dont_mind_the_line(self):
        before = [event for event in ledger.load(self.ledger)]
        self.draw()
        after = ledger.load(self.ledger)
        self.assertEqual(ledger.Board(before).tickets, ledger.Board(after).tickets)
        views = [test_crew_view.ModelCase().draw(*events, prs=[pr()]) for events in (before, after)]
        self.assertEqual(*views)
        self.assertEqual(views[1]["live"][0]["id"], KEY)


if __name__ == "__main__":
    unittest.main()
