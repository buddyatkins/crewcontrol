#!/usr/bin/env python3
"""Make a release: a finished version of CrewControl that every crew installs by itself. Uses no AI.

    python3 scripts/release.py plan   what the next release would hold. Changes nothing
    python3 scripts/release.py make   put it online. .github/workflows/release.yml runs this, after the tests

A release holds everything on main since the one before. Its name is the date, and its notes are the new parts of
CHANGELOG.md. With nothing new there is no release. Exits 0, or 2 when something is wrong.
"""

import argparse
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = re.compile(r"\d{4}\.\d{2}\.\d{2}(?:\.\d+)?")     # 2026.12.28, and 2026.12.28.2 for the second that day


def said(*command, text=None):
    return subprocess.run(command, cwd=ROOT, input=text, check=True, capture_output=True, text=True).stdout.strip()


def order(name):
    return [int(part) for part in name.split(".")]


def released():
    """The names of the releases, the oldest first."""
    return sorted(filter(NAME.fullmatch, said("git", "tag", "--list").split()), key=order)


def next_name(names, day):
    today = day.strftime("%Y.%m.%d")
    numbers = [(order(name) + [1])[3] for name in names if name == today or name.startswith(f"{today}.")]
    return f"{today}.{max(numbers) + 1}" if numbers else today


def sections(changelog):
    return [part.strip() for part in re.split(r"^(?=## )", changelog, flags=re.MULTILINE) if part.startswith("## ")]


def notes(last):
    """The parts of the changelog that the last release didn't have."""
    before = sections(said("git", "show", f"{last}:CHANGELOG.md")) if last else []
    new = [part for part in sections(said("git", "show", "HEAD:CHANGELOG.md")) if part not in before]
    if not last:
        return "The first release. CHANGELOG.md has everything so far."
    return "\n\n".join(new) or "Small corrections."


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("plan", "make"))
    args = parser.parse_args(argv)
    try:
        names, commit = released(), said("git", "rev-parse", "HEAD")
        last = names[-1] if names else None
        if last and said("git", "rev-list", "--count", f"{last}..HEAD") == "0":
            print(f"Nothing new since {last}")
            return 0
        name, text = next_name(names, datetime.now(timezone.utc)), notes(last)
        if args.command == "make":
            said("gh", "release", "create", name, "--target", commit, "--title", name, "--notes-file", "-", text=text)
        print(f"{name}\n\n{text}")
        return 0
    except subprocess.CalledProcessError as error:
        print(f"{' '.join(error.cmd[:3])}: {error.stderr.strip()}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
