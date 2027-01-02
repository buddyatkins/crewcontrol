"""D-115: Codex reads the tickets it coded, and Claude judges them. The profile, commits and readings are invented."""
import contextlib
import io
import json
import re
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from tests.test_snapshot import A, B, D, ROOT, cc, github, pr, reader, readings
import ledger

KEY, SLUG = "T-1", "dark-mode"
ON = "codex_without_xcode = true\ncodex_readers_for_codex = true"
OFF = "codex_without_xcode = true"
CAP = "\ncodex_review_at_cap = true"
RECORD = "Record review_started for this head"


class ReadsOwn(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.ledger, self.profile = Path(folder.name) / "ledger.jsonl", Path(folder.name) / "app.toml"
        self.enterContext(mock.patch.object(cc, "XCODE_LOCK", Path(folder.name) / "lock"))
        self.usage, self.read_at, self.pulls = {"claude": 10, "codex": 10}, {}, [pr()]
        self.settings(ON)
        self.ticket()

    def ticket(self, level="low", *coders, mark="no"):
        """A ticket of this level, coded by these (provider, level). Starts the ledger again."""
        self.ledger.write_text("")
        self.record("tickets_created", tickets=[KEY], by="architect", levels={KEY: "high" if level == "stuck" else level})
        self.record("ticket_marked", ticket=KEY, by="architect", screen=mark, **({"for": "the menu"} if mark == "yes" else {}))
        for provider, team in coders or [("codex", level)]:
            self.coded(provider, team)
        if level == "stuck":
            self.record("architect_call", ticket=KEY, call="change_approach")

    def coded(self, provider, level="low"):
        self.record("ticket_started", ticket=KEY, kind="build", branch="t-1", dispatch="d", level=level, provider=provider,
                    **({"codex_without_xcode": True} if provider == "codex" else {}))

    def settings(self, lines):
        text = (ROOT / "examples/profile.toml").read_text().replace("paused = true", "paused = false")
        self.profile.write_text(text.replace("[models]\n", f"[models]\n{lines}\n"))

    def record(self, kind, code=0, /, **fields):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            done = ledger.main(["add", str(self.ledger), json.dumps({"design": SLUG, "event": kind} | fields),
                                "--profile", str(self.profile)])
        self.assertEqual(done, code, out.getvalue())
        return out.getvalue()

    def snapshot(self):
        profile, now = cc.load_profile(self.profile), datetime.now(timezone.utc)
        times = dict.fromkeys(cc.AGENTS, now.isoformat()) | self.read_at
        raw, _ = reader.assemble(profile, readings(ledger=reader.read_ledger(self.ledger), github=github(*self.pulls),
                                                   usage=self.usage, usage_read_at=times), now)
        reader.save(raw, self.ledger.with_name("snapshot.json"))
        return raw

    def begin(self, code=0, head=A, turn=1):
        """The Reviewer's start of a round, or of a new version in it. Says what the ledger keeps."""
        self.snapshot()
        said = self.record("review_started", code, ticket=KEY, pr=7, head=head, round=turn)
        if code:
            return said
        line = ledger.load(self.ledger)[-1]
        return line["provider"], line.get("reader_provider")

    def verdict(self, result="FIX", head=A, turn=1, **fields):
        self.record("verdict", ticket=KEY, pr=7, head=head, base_sha=D, verdict=result, round=turn, **fields)

    def command(self, *words, code=0):
        self.snapshot()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            done = cc.main([words[0], str(self.profile), *words[1:], "--snapshot", str(self.ledger.with_name("snapshot.json"))])
        self.assertEqual(done, code, out.getvalue())
        return out.getvalue()

    def check(self, role, *scope, code=0):
        return self.command("check", "review", "--role", role, *(scope or ("--ticket", KEY)), code=code)

    def model(self, role, *scope):
        return re.search(r"\((\S+ \S+ \S+)\)", self.check(role, *scope))[1]

    def companies(self, *scope):
        """(the readers', the judge's)"""
        readers = {self.model(role, *scope).split()[0] for role in cc.READERS}
        self.assertEqual(len(readers), 1)
        return readers.pop(), self.model("judge", *scope).split()[0]

    # ---- the setting

    def test_off_or_missing_changes_nothing(self):
        for line in (OFF, OFF + "\ncodex_readers_for_codex = false"):
            self.settings(line)
            profile = cc.load_profile(self.profile)
            self.assertEqual((profile.codex_readers_for_codex, profile.drawn), (False, {}))
            self.ticket()
            self.assertEqual(self.companies(), ("claude", "claude"))        # also before the record, as today
            self.usage = {"claude": None, "codex": None}                    # which needs no reading either
            self.assertEqual(self.begin(), ("claude", None))
            self.assertNotIn("reader_provider", self.ledger.read_text())
            self.usage = {"claude": 10, "codex": 10}
            self.assertEqual(self.companies(), ("claude", "claude"))
            for role in (*cc.READERS, cc.JUDGE):
                self.assertEqual(self.model(role), str(profile.levels["low"][role]))

    def test_wrong_settings(self):
        for lines, words in (("codex_readers_for_codex = true", "needs codex_without_xcode"),
                             (OFF + "\ncodex_readers_for_codex = 1", "codex_readers_for_codex must be true or false")):
            self.settings(lines)
            with self.assertRaisesRegex(cc.PolicyError, words):
                cc.load_profile(self.profile)
        data = cc.tomllib.loads((ROOT / "examples/profile.toml").read_text())
        data["models"].update(codex_without_xcode=True, codex_readers_for_codex=True)
        data["models"]["low"]["reader_tests"] = "claude haiku low"
        with self.assertRaisesRegex(cc.PolicyError, "With codex_readers_for_codex models.low.reader_tests"):
            cc.parse_profile(data)

    # ---- who reads, and who judges

    def test_every_level(self):
        sol = "codex gpt-6.2-sol "
        high = ["codex gpt-6.2-astra high", sol + "high", sol + "medium", sol + "xhigh", sol + "xhigh"]
        for level, wanted in {"low": ["codex gpt-6.3-astra medium"] * 5, "medium": ["codex gpt-6.3-astra medium"] * 5,
                              "high": high, "stuck": high}.items():
            with self.subTest(level=level):
                self.ticket(level)
                self.assertEqual(self.begin(), ("claude", "codex"))
                self.assertEqual([self.model(role) for role in cc.READERS], wanted)
                self.assertEqual(self.model("judge"), str(cc.load_profile(self.profile).levels[level]["judge"]))
                self.assertNotIn(cc.CODEX_WORKERS[level].split()[1], " ".join(wanted))
                self.assertIn("The judge stays on Claude", self.check("reader_tests"))

    def test_no_reader_is_a_model_that_wrote_any_of_it(self):
        self.ticket("high", ("codex", "low"), ("codex", "high"))
        self.begin()
        self.assertEqual({self.model(role) for role in cc.READERS}, {"codex gpt-6.2-astra high"})
        self.ticket("low")
        self.begin()
        self.record("ticket_raised", ticket=KEY, level="high", reason="sign-in", by="reviewer")
        self.assertEqual({self.model(role) for role in cc.READERS}, {"codex gpt-6.3-astra high"})

    def test_what_claude_wrote_all_or_some_of(self):
        for coders in ([("claude", "low")], [("codex", "low"), ("claude", "low")], [("claude", "low"), ("codex", "low")]):
            self.ticket("low", *coders)
            self.assertEqual(self.companies(), ("claude", "claude"))
            self.usage = {"claude": None, "codex": None}        # recorded as today, without any reading
            self.assertEqual(self.begin(), ("claude", None))
            self.usage = {"claude": 10, "codex": 10}
            self.assertEqual(self.companies(), ("claude", "claude"))

    def test_a_ticket_that_needs_xcode(self):
        self.ticket("low", mark="yes")
        self.assertEqual(self.begin(), ("claude", None))
        self.assertEqual(self.companies(), ("claude", "claude"))

    def test_the_draw_is_still_for_what_claude_wrote(self):
        self.settings(ON + "\nrandom_codex_readers = 5")
        self.ticket("low", ("claude", "low"))
        self.begin()
        draw = {"ticket": KEY, "pr": 7, "head": A, "round": 1, "readers": list(cc.SUBJECTS)}
        self.record("readers_drawn", **draw)
        self.assertEqual(self.model("reader_tests"), "codex gpt-6.2-sol medium")
        self.ticket()
        self.begin()
        said = self.record("readers_drawn", **draw)
        self.assertIn("all its readers run on Codex this round", said)
        self.assertNotIn("no reader", said)
        self.assertEqual(ledger.load(self.ledger)[-1]["drawn"], [])
        self.usage = {"claude": 10, "codex": 80}                # Claude reads this one
        self.ticket()
        self.begin()
        self.assertIn("no reader, because Codex wrote some of this code", self.record("readers_drawn", **draw))
        self.usage = {"claude": 10, "codex": 10}
        self.ticket()
        self.begin()
        self.record("readers_drawn", **draw)
        self.assertEqual(self.model("reader_tests"), "codex gpt-6.3-astra medium")

    def test_a_whole_feature_stays_on_claude(self):
        self.begin()
        self.assertEqual(self.companies("--feature", SLUG), ("claude", "claude"))

    # ---- the plans' limits

    def test_claude_at_its_limit(self):
        self.usage = {"claude": 80, "codex": 10}
        self.assertIn("Claude plan usage (80%) has reached its limit", self.begin(code=2))
        self.settings(ON + CAP)                                 # D-102 as it was: one company for everything
        self.assertEqual(self.begin(), ("codex", None))
        self.assertEqual({self.model(role) for role in cc.READERS}, {"codex gpt-6.3-astra medium"})
        self.assertEqual(self.model("judge"), "codex gpt-6.3-astra high")
        self.assertIn("The Claude Reviewer runs the full check", self.check("reader_tests"))

    def test_claude_reaches_its_limit_during_the_round(self):
        self.settings(ON + CAP)
        self.assertEqual(self.begin(), ("claude", "codex"))
        self.usage = {"claude": 80, "codex": 10}
        self.assertTrue(self.model("reader_tests").startswith("codex"))
        self.assertIn("Claude plan usage (80%) has reached its limit", self.check("judge", code=1))

    def test_codex_at_its_limit(self):
        self.usage = {"claude": 10, "codex": 80}
        self.assertEqual(self.begin(), ("claude", None))        # from the start: Claude reads this round
        self.usage = {"claude": 10, "codex": 10}
        self.assertEqual(self.companies(), ("claude", "claude"))
        self.ticket()
        self.begin()
        self.usage = {"claude": 10, "codex": 80}                # during the round: the judge reads that subject
        self.assertIn("Codex plan usage (80%) has reached its limit", self.check("reader_tests", code=1))
        self.assertTrue(self.model("judge").startswith("claude"))

    def test_missing_and_late_readings(self):
        late = (datetime.now(timezone.utc) - timedelta(minutes=12)).isoformat()
        for agent in cc.AGENTS:
            for used, read_at, words in ((None, {}, "usage is unknown"), (10, {agent: late}, "out of date")):
                self.ticket()
                self.usage, self.read_at = {"claude": 10, "codex": 10} | {agent: used}, read_at
                self.assertIn(words, self.begin(code=2))
                self.usage, self.read_at = {"claude": 10, "codex": 10}, {}
                self.begin()
                self.usage, self.read_at = {"claude": 10, "codex": 10} | {agent: used}, read_at
                self.assertIn(words, self.check("reader_tests" if agent == "codex" else "judge", code=1))
                self.usage, self.read_at = {"claude": 10, "codex": 10}, {}

    # ---- one round, one company for its readers

    def test_no_reader_before_the_record(self):
        for role in cc.READERS:
            self.assertIn(RECORD, self.check(role, code=1))
        self.begin()
        self.pulls = [pr(head_sha=B)]
        self.assertIn(RECORD, self.check("reader_tests", code=1))

    def test_a_restart_and_a_new_version_keep_the_company(self):
        self.begin()
        self.usage = {"claude": 10, "codex": 80}                # a new round would choose Claude now
        self.assertEqual(self.begin(), ("claude", "codex"))
        self.record("review_started", pr=7, head=A)             # the reminder before a full check
        self.verdict(check_failed=True)
        self.pulls = [pr(head_sha=B)]
        self.assertEqual(self.begin(head=B), ("claude", "codex"))
        self.usage = {"claude": 10, "codex": 10}
        self.assertEqual(self.companies(), ("codex", "claude"))

    def test_switching_on_during_a_round(self):
        self.settings(OFF)
        self.begin()
        self.settings(ON)
        self.assertEqual(self.companies(), ("claude", "claude"))
        self.assertEqual(self.begin(), ("claude", None))
        self.verdict()
        self.pulls = [pr(head_sha=B)]
        self.assertEqual(self.begin(head=B, turn=2), ("claude", "codex"))
        self.assertEqual(self.companies(), ("codex", "claude"))

    def test_switching_off_during_a_round(self):
        for level in cc.LEVELS:
            self.settings(ON)
            self.ticket(level)
            self.pulls = [pr()]
            self.begin()
            self.settings(OFF)
            self.assertEqual(self.companies(), ("codex", "claude"))
            self.assertNotIn(cc.CODEX_WORKERS[level].split()[1], self.model("reader_tests"))
            self.assertEqual(self.begin(), ("claude", "codex"))
            self.verdict()
            self.pulls = [pr(head_sha=B)]
            self.assertEqual(self.begin(head=B, turn=2), ("claude", None))
            self.assertEqual(self.companies(), ("claude", "claude"))

    def test_a_round_that_isnt_only_codexs_any_more(self):
        self.begin()
        self.coded("claude")
        self.assertIn("The judge reads this subject", self.check("reader_tests", code=1))
        self.assertTrue(self.model("judge").startswith("claude"))

    def test_claude_takes_it_over_within_the_round(self):
        def xcode():
            self.record("ticket_marked", ticket=KEY, by="architect", screen="yes", **{"for": "the menu"})
        for setting in (ON, OFF, ON + CAP):
            for change in (xcode, lambda: self.coded("claude"), lambda: (xcode(), self.coded("claude"))):
                self.settings(ON)
                self.ticket()
                self.pulls = [pr()]
                self.begin()
                self.verdict(check_failed=True)
                self.settings(setting)
                change()
                self.assertEqual(self.begin(), ("claude", "codex"))         # a restart on the same version
                self.pulls = [pr(head_sha=B)]
                self.assertEqual(self.companies(), ("claude", "claude"))    # as without the setting
                self.assertEqual(self.begin(head=B), ("claude", None))
                self.assertEqual(self.companies(), ("claude", "claude"))
                self.record("ticket_marked", ticket=KEY, by="architect", screen="no")
                self.assertEqual(self.begin(head=B), ("claude", None))      # and it stays there for the round
                self.assertEqual(self.companies(), ("claude", "claude"))

    def test_switched_off_with_a_new_version_that_isnt_recorded(self):
        self.begin()
        self.settings(OFF)
        self.verdict(check_failed=True)
        self.pulls = [pr(head_sha=B)]
        for role in cc.READERS:
            self.assertIn(RECORD, self.check(role, code=1))
        self.check("judge")
        self.assertEqual(self.begin(head=B), ("claude", "codex"))
        self.assertEqual(self.companies(), ("codex", "claude"))
        self.verdict(head=B)                                    # the round is over, so the setting counts
        self.pulls = [pr(head_sha=D)]
        self.assertEqual(self.companies(), ("claude", "claude"))

    # ---- the record, the verdict and the merge

    def test_nobody_supplies_it_by_hand(self):
        said = self.record("review_started", 2, ticket=KEY, pr=7, head=A, round=1, reader_provider="codex")
        self.assertIn("the policy chooses the readers' provider", said)

    def test_the_merge_takes_the_verdict(self):
        self.pulls = [pr(base_sha=D)]
        self.begin()
        self.command("merge", "--pr", "7", code=1)
        self.verdict("PASS", readers={"tests": "codex", "correctness": "codex"})
        self.assertEqual(ledger.load(self.ledger)[-1]["provider"], "claude")
        self.command("merge", "--pr", "7")
        self.assertEqual(self.snapshot()["tickets"][KEY]["review_provider"], "claude")
        for change in ({"head_sha": B}, {"base_sha": B}, {"checks": "failing"}):
            self.pulls = [pr(**({"base_sha": D} | change))]
            self.command("merge", "--pr", "7", code=1)


if __name__ == "__main__":
    unittest.main()
