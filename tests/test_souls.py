"""What the bots' files and the templates tell a bot to run, record or open really exists."""
import itertools
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import ledger  # noqa: E402

BOT_FILES = sorted([*(ROOT / "bots").rglob("*.md"), *(ROOT / "components").rglob("*.md")])
FILES = BOT_FILES + sorted((ROOT / "templates").rglob("*.md"))
HERE = r"(?:<crewcontrol>|\{\{CREWCONTROL\}\})"
COMMAND = re.compile(rf"python3 {HERE}/([\w/-]+\.py)((?:\\\n|[^`\n])*)")
PATH = re.compile(rf"{HERE}/([\w./<>*-]*[\w/>*])")
EVENT = re.compile(r'\{[^{}\n]*"event"[^\n]*?\}(?=[`\s\'|]|$)')
FIELD = re.compile(r'"(\w+)":\s*("[^"]*"|\[[^\]]*\]|[^,}\]]+)')
# What a placeholder stands for, by its field. Any other one is a few words.
SAMPLES = {"design": "dark-mode", "designs": "dark-mode"} | dict.fromkeys(("head", "sha", "base_sha", "from"), "a" * 40) \
    | dict.fromkeys(("ticket", "tickets", "setup", "followup", "parent"), "APP-1") | {"step": "planning", "readers": "tests"}
EXTRA = {"design", "event", "action"}       # action: which start or merge was refused, for people


def places(files, pattern):
    """(where, match) for every match in these files."""
    for path in files:
        text = path.read_text(encoding="utf-8")
        for match in pattern.finditer(text):
            yield f"{path.relative_to(ROOT)}:{text.count(chr(10), 0, match.start()) + 1}", match


def values(kind, field, written):
    """Everything an example's value can stand for."""
    sample = {"rolled_back": "b" * 40, "nudged": "Builder"}.get(kind) if field == "to" else SAMPLES.get(field, "some words")
    if written.startswith("["):
        return [[sample]]
    if not written.startswith('"'):
        number = [3] if written.startswith("<n") else [True, False] if written.startswith("<true") else [json.loads(written)]
        return number + [None] * ("or null" in written)
    text = written[1:-1]
    if text.startswith("<"):
        return [sample] + [None] * ("or null" in text)
    return re.sub("<[^>]*>", "x", text).split("|")


class Souls(unittest.TestCase):
    def test_every_script_command_and_flag_exists(self):
        helps, found = {}, 0

        def help_of(*words):
            if words not in helps:
                done = subprocess.run([sys.executable, str(ROOT / words[0]), *words[1:], "--help"], capture_output=True,
                                      text=True, stdin=subprocess.DEVNULL, timeout=30)
                helps[words] = done.stdout + done.stderr
            return helps[words]

        for where, match in places(FILES, COMMAND):
            script, rest = match[1], re.split(r"\s--\s", match[2])[0]       # after -- comes somebody else's command
            found += 1
            with self.subTest(where, command=match[0]):
                self.assertTrue((ROOT / script).is_file(), f"there is no {script}")
                text, first = help_of(script), (rest.split() or [""])[0]
                commands = re.search(r"^\s+\{([\w,-]+)\}", text, re.MULTILINE) or re.search(r"\{([\w,-]+)\} \.\.\.", text)
                if commands and first:
                    self.assertIn(first, commands[1].split(","))
                    text = help_of(script, first)
                for flag in re.findall(r"(?<!\S)\[?(--[\w-]+)", rest):
                    self.assertRegex(text, rf"{flag}(?![\w-])")
        self.assertGreater(found, 20)

    def test_the_ledger_takes_every_example_line(self):
        found = 0
        for where, match in places(FILES, EVENT):
            fields = FIELD.findall(match[0])
            kind = json.loads(dict(fields)["event"])
            if kind in ledger.OWN_SCRIPT:
                continue
            found += 1
            options = [[(name, value) for value in values(kind, name, written)] for name, written in fields]
            for chosen in map(dict, itertools.product(*options)):
                if kind == "review_requested" and chosen.get("ticket", "") is None:
                    chosen["integration"] = True        # the souls say so next to the example
                with self.subTest(where, line=chosen):
                    ledger.checked(json.dumps(chosen))
                    known = EXTRA | set(ledger.FIELDS[kind]) | set(ledger.OPTIONAL.get(kind, {}))
                    self.assertEqual(set(chosen) - known, set(), "the ledger doesn't know these")
        self.assertGreater(found, 30)

    def test_every_field_to_add_to_a_line_exists(self):
        known = EXTRA.union(*ledger.FIELDS.values(), *ledger.OPTIONAL.values())
        for where, match in places(BOT_FILES, re.compile(r'`"(?!self")(\w+)": [^`\n]*`')):
            with self.subTest(where):
                self.assertIn(match[1], known)

    def test_every_crewcontrol_path_exists(self):
        found = 0
        for where, match in places(BOT_FILES, PATH):
            if re.search("[<*]", match[1]):
                continue        # a placeholder
            found += 1
            with self.subTest(where):
                self.assertTrue((ROOT / match[1]).exists(), f"there is no {match[1]}")
        self.assertGreater(found, 30)

    def test_every_soul_has_the_same_rules_for_a_small_chat(self):
        souls = sorted((ROOT / "bots").glob("*/SOUL.md"))
        self.assertEqual(len(souls), 8)
        for start in ("**Keep this chat small.**", "**When this chat is shortened,**"):
            lines = {line.removeprefix("- ") for soul in souls for line in soul.read_text(encoding="utf-8").splitlines()
                     if line.removeprefix("- ").startswith(start)}
            having = [soul for soul in souls if start in soul.read_text(encoding="utf-8")]
            self.assertEqual((len(lines), having), (1, souls), start)


if __name__ == "__main__":
    unittest.main()
