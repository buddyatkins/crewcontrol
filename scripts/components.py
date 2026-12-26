#!/usr/bin/env python3
"""The optional parts of CrewControl: which there are, which fit an app, and which its owner wants. Uses no AI.

    python3 scripts/components.py list [<profile>]
    python3 scripts/components.py look <profile>
    python3 scripts/components.py rules <profile>
    python3 scripts/components.py set <profile> <name> agreed|on|later|no [--ideas <slug>,<slug>] [--note '<text>']

Each folder in components/ is one part. `list` shows them all, with the owner's answers for this app. `look` goes through
the names of the files in the app's staging branch, and shows the parts that fit and that the owner wasn't asked about.
`rules` prints the file to read for each part that's on. Those three change nothing.

`set` records the owner's answer in the app's facts file, under Components: `agreed` while it's being set up, `on` once
its check worked, `later` for "not now", `no` for "no" or turned off. `on` is refused while something it needs is missing,
and any other answer while a part that's on needs it. Only the Product Owner uses it, on the owner's own words.
Exits 0 when done, 1 when refused, 2 when something can't be read.
"""

import argparse
import fnmatch
import os
import re
import subprocess
import sys
import tempfile
import tomllib
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import crewcontrol as cc  # noqa: E402
import projects  # noqa: E402

FOLDER = ROOT / "components"
TEMPLATE = ROOT / "templates" / "project.md"
HEADING = "## Components"
ANSWERS = ("agreed", "on", "later", "no")
SHOWN = {"agreed": "agreed, being set up", "on": "on", "later": "not now", "no": "no"}
SLUG = r"[a-z0-9]+(?:-[a-z0-9]+)*"
LINE = re.compile(rf"- (?P<name>{SLUG}): (?P<answer>{'|'.join(ANSWERS)}), (?P<day>\d{{4}}-\d\d-\d\d)"
                  rf"(?:, only for (?P<ideas>{SLUG}(?:, {SLUG})*))?(?:\. Note: (?P<note>.+))?")
NOT_THE_APP = ("specs/", "plans/", "docs/", "node_modules/", "vendor/")     # drawings and other people's code
KEYS = {"title": str, "offer": str, "fits": str, "signs": list, "needs": list, "needs_one_of": list, "ideas": bool,
        "proof": str, "platforms": list}
SYSTEMS = {"macos": "a Mac", "linux": "Linux"}     # what `platforms` may name


class ComponentError(ValueError):
    """Something can't be read."""


class Refused(Exception):
    """The answer can't be recorded like this."""


@dataclass(frozen=True)
class Component:
    name: str
    title: str
    offer: str                  # what the owner hears
    fits: str                   # when a bot should think of it
    signs: tuple = ()           # names of files in an app that hint at it
    needs: tuple = ()           # parts that have to be on first
    needs_one_of: tuple = ()    # one of these, or a note that says how it's done instead
    ideas: bool = False         # it can count for some ideas only
    proof: str = ""             # a file that's there exactly while it works
    platforms: tuple = ()       # the only systems it works on. Without it, all of them


@dataclass(frozen=True)
class Answer:
    answer: str
    day: str
    ideas: tuple = ()
    note: str = ""


def catalog(folder=None):
    """{name: Component}, every part there is."""
    found = {}
    for path in sorted((folder or FOLDER).glob("*/component.toml")):
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise ComponentError(f"{path} can't be read ({error})") from None
        wrong = [key for key, value in data.items() if not isinstance(value, KEYS.get(key, ()))]
        if wrong or not {"title", "offer", "fits"} <= set(data):
            raise ComponentError(f"{path} needs title, offer and fits, and takes only {', '.join(KEYS)}")
        if not set(data.get("platforms", [])) <= set(SYSTEMS):
            raise ComponentError(f"{path}: platforms can name {' and '.join(SYSTEMS)}")
        name = path.parent.name
        found[name] = Component(name, **{key: tuple(value) if isinstance(value, list) else value for key, value in data.items()})
    return found


# ---------------------------------------------------------------- the facts file


def facts_of(profile):
    return projects.folder_of(profile) / ".crewcontrol" / "project.md"


def split(text):
    """(before, the section's own text, after). The section is None when it isn't there."""
    start = re.search(rf"^{HEADING}[ \t]*$", text, re.MULTILINE)
    if not start:
        return text, None, ""
    end = re.compile(r"^## ", re.MULTILINE).search(text, start.end())
    stop = end.start() if end else len(text)
    return text[:start.start()], text[start.end():stop], text[stop:]


def read_line(line):
    read = LINE.fullmatch(line.rstrip())
    if not read:        # it may be the owner's word, so never pass over it
        raise ComponentError(f"this line under Components can't be read: {line}")
    ideas = tuple(read["ideas"].split(", ")) if read["ideas"] else ()
    return read["name"], Answer(read["answer"], read["day"], ideas, read["note"] or "")


def answers_in(text):
    """{name: Answer}, from the text of a facts file."""
    return dict(read_line(line) for line in (split(text)[1] or "").splitlines() if line.startswith("- "))


def written(name, answer):
    ideas = f", only for {', '.join(answer.ideas)}" if answer.ideas else ""
    return f"- {name}: {answer.answer}, {answer.day}{ideas}" + (f". Note: {answer.note}" if answer.note else "")


def new_section(profile):
    """What the template says there, filled in for this app."""
    words = split(TEMPLATE.read_text(encoding="utf-8"))[1]
    if words is None:
        raise ComponentError(f"{TEMPLATE} has no {HEADING}")
    return words.strip().replace("<crewcontrol>", str(ROOT)).replace("<profile>", str(profile))


def with_answers(text, answers, profile):
    """The facts with these answers. Everything else stays as it is."""
    before, old, after = split(text)
    if old is None:
        first = re.search(r"^## ", text, re.MULTILINE)
        cut = first.start() if first else len(text)
        before, after, words = text[:cut], text[cut:], new_section(profile)
    else:
        words = "\n".join(line for line in old.splitlines() if not line.startswith("- ")).strip()
    lines = "\n".join(written(name, answers[name]) for name in sorted(answers))
    return f"{before.rstrip()}\n\n{HEADING}\n\n{words}\n\n{lines}\n\n{after}".rstrip() + "\n"


def save(path, text):
    """Whole or not at all: every bot reads this file."""
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=".project-")
    try:
        with open(handle, "w", encoding="utf-8") as out:
            out.write(text)
        os.chmod(name, path.stat().st_mode & 0o777)
        os.replace(name, path)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


# ---------------------------------------------------------------- what may be recorded


def works_here(part):
    return not part.proof or Path(part.proof).expanduser().exists()


def fits_this_system(part):
    return not part.platforms or ("macos" if cc.on_a_mac() else "linux") in part.platforms


def ways(part, parts):
    """Of the parts of which this one needs one, those that work here."""
    return tuple(name for name in part.needs_one_of if fits_this_system(parts[name]))


def only_elsewhere(part):
    return f"only works on {' or '.join(SYSTEMS[name] for name in part.platforms)}, so not on {cc.here()}"


def lacks(part, answer, answers):
    """Which part has to be on before this one, in words, or None."""
    on = {name for name, known in answers.items() if known.answer == "on"}
    first = [name for name in part.needs if name not in on]
    if first:
        return f"{part.name} needs {' and '.join(first)} first"
    if part.needs_one_of and not on & set(part.needs_one_of) and not answer.note:
        return f"{part.name} needs {' or '.join(part.needs_one_of)} first, or a --note that says how it's done in this app"
    return None


def refusal(parts, answers, name, answer):
    """Why this answer can't be recorded, or None."""
    part, before = parts[name], answers.get(name)
    if answer.ideas and not part.ideas:
        return f"{name} counts for the whole app, not for some ideas"
    if answer.answer in ("agreed", "on") and not fits_this_system(part):
        return f"{name} {only_elsewhere(part)}"
    # A part that can't work here is no help to another one, whatever was recorded on another computer.
    answers = {other: known for other, known in answers.items() if other not in parts or fits_this_system(parts[other])}
    if answer.answer == "on":
        why = lacks(replace(part, needs_one_of=ways(part, parts)), answer, answers)
        return why or (None if works_here(part) else
                       f"{name} doesn't work on {cc.here()} yet: {part.proof} isn't there. See its setup.md")
    after = {**answers, name: answer}
    broken = [other for other, known in answers.items() if known.answer == "on" and other != name and other in parts
              and lacks(parts[other], known, after) and not lacks(parts[other], known, answers)]
    if broken:
        return f"{' and '.join(broken)} needs {name}, and is on. Turn that off first"
    if part.proof and works_here(part) and before and before.answer == "on":
        return f"{name} still works on {cc.here()}: {part.proof} is there. Follow the last part of its setup.md first"
    return None


# ---------------------------------------------------------------- what fits


def files_of(profile):
    """The names of the files in the app's newest code, or None when there is none yet."""
    branches, folder = cc.load_profile(profile).branches, projects.folder_of(profile)
    for branch in (branches.staging, branches.production):
        done = subprocess.run(["git", "-C", str(folder), "ls-tree", "-r", "-z", "--name-only", f"origin/{branch}"],
                              capture_output=True, text=True, errors="replace", timeout=60)
        if done.returncode == 0:
            return [name for name in done.stdout.split("\0")
                    if name and not name.startswith(NOT_THE_APP) and "/node_modules/" not in name]
    return None


def sign_in(part, files):
    """The first file that hints at this part, or None."""
    return next((name for name in files if any(fnmatch.fnmatchcase(name, sign) for sign in part.signs)), None)


# ---------------------------------------------------------------- the commands


def show(parts, answers):
    for name, part in parts.items():
        known = answers.get(name)
        state = f"{SHOWN[known.answer]}, {known.day}" if known else "not asked"
        only = f", only for {', '.join(known.ideas)}" if known and known.ideas else ""
        print(f"{name}: {state}{only}\n    {part.title}. Fits when: {part.fits}")
        if not fits_this_system(part):
            print(f"    It {only_elsewhere(part)}")
        if known and known.note:
            print(f"    Note: {known.note}")


def look(profile, parts, answers):
    for name in (name for name, known in answers.items() if known.answer == "agreed"):
        if name in parts and not fits_this_system(parts[name]):
            print(f"{name}: agreed, but it {only_elsewhere(parts[name])}")
        else:
            print(f"{name}: agreed and not finished. Carry on with {FOLDER / name / 'setup.md'}")
    files = files_of(profile)
    if files is None:
        print("There's no code to look at yet. Go by what the owner said")
        return
    fitting = [(part, sign_in(part, files)) for part in parts.values() if part.name not in answers]
    for part, sign in fitting:
        if sign and not fits_this_system(part):
            print(f"{part.name}: don't offer it. The app has {sign}, but this part {only_elsewhere(part)}")
    fitting = [(part, sign) for part, sign in fitting if sign and fits_this_system(part)]
    for part, sign in fitting:
        needs = " and ".join(part.needs) or " or ".join(ways(part, parts))
        print(f"{part.name}: fits, because of {sign}\n    Offer: {part.offer}" + (f"\n    Needs: {needs}" if needs else ""))
    if not fitting:
        print("Nothing new fits")


def rules(parts, answers):
    on = [(name, known) for name, known in answers.items() if known.answer == "on" and name in parts]
    for name, known in on:
        if not fits_this_system(parts[name]):
            print(f"{name} is on, but it {only_elsewhere(parts[name])}. Leave out what needs it, and tell the Product Owner")
            continue
        only = f" (only for {', '.join(known.ideas)})" if known.ideas else ""
        print(f"{FOLDER / name / 'rules.md'}{only}" + (f"\n    Note: {known.note}" if known.note else ""))
    if not on:
        print("This app has no optional parts")


def ideas_in(text):
    slugs = tuple(dict.fromkeys(one.strip() for one in text.split(",") if one.strip()))
    if not slugs or any(not re.fullmatch(SLUG, slug) for slug in slugs):
        raise Refused("--ideas takes the ideas' slugs, such as dark-mode,accounts")
    return slugs


def record(profile, facts, text, parts, answers, args):
    if args.name not in parts:
        raise Refused(f"there is no part {args.name}. There are {', '.join(parts)}")
    before = answers.get(args.name)
    answer = Answer(args.answer, date.today().isoformat(), ideas_in(args.ideas) if args.ideas is not None else (),
                    " ".join((args.note or "").split()))
    if args.note is None and before:
        answer = replace(answer, note=before.note)
    why = refusal(parts, answers, args.name, answer)
    if why:
        raise Refused(why)
    save(facts, with_answers(text, {**answers, args.name: answer}, profile))
    print("Recorded", written(args.name, answer).removeprefix("- "))


def run(args):
    parts = catalog()
    if args.profile is None:
        show(parts, {})
        return
    profile = args.profile.expanduser().resolve()
    facts = facts_of(profile)
    text = facts.read_text(encoding="utf-8")
    answers = answers_in(text)
    if args.command == "list":
        show(parts, answers)
    elif args.command == "look":
        look(profile, parts, answers)
    elif args.command == "rules":
        rules(parts, answers)
    else:
        record(profile, facts, text, parts, answers, args)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list").add_argument("profile", type=Path, nargs="?")
    for name in ("look", "rules"):
        commands.add_parser(name).add_argument("profile", type=Path)
    one = commands.add_parser("set")
    one.add_argument("profile", type=Path)
    one.add_argument("name")
    one.add_argument("answer", choices=ANSWERS)
    one.add_argument("--ideas", help="the slugs it counts for, with commas. Without it, every idea")
    one.add_argument("--note", help="what whoever uses it has to know in this app. It stays until you give another one")
    try:
        run(parser.parse_args(argv))
    except Refused as why:
        print(f"Not recorded: {why}", file=sys.stderr)
        return 1
    except (cc.PolicyError, OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
