#!/usr/bin/env python3
"""Put the helper and the fixed copy of the app in their place, before the owner allows them (D-081).

    python3 xcode_turn/prepare.py <settings.toml> --from <the app's repository> --at <commit>

Makes the folder from the settings, with two things in it: the compiled helper, and a copy of the app at
that commit with its own name and server address. The copy has no address to push to. Starts nothing of Xcode.
Running it again changes nothing, unless the helper or the copy is a different one: then it stops.
"""

import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_helper  # noqa: E402
from build_helper import SettingsError  # noqa: E402


def git(folder, *command):
    done = subprocess.run(["git", "-C", str(folder), *command], capture_output=True, text=True)
    if done.returncode:
        raise SettingsError(f"git {command[0]} didn't work: {done.stderr.strip()}")
    return done.stdout.strip()


READY_MADE = "Ready-made code instead of a build plug-in, only for the crew's copy"      # what ready_made.py commits


def is_ready_made(folder, commit):
    """Whether what is checked out is this whole commit of the app with ready-made code on top."""
    try:
        return git(folder, "log", "-1", "--format=%s") == READY_MADE and git(folder, "rev-parse", "HEAD~1") == commit
    except SettingsError:
        return False


def make_copy(copy, source, commit):
    """The app at that commit, whole and unchanged, plus its own settings file."""
    commit = git(source, "rev-parse", "--verify", f"{commit}^{{commit}}")
    if not copy.copy.exists():
        git(source, "clone", "-q", "--no-hardlinks", "--no-checkout", str(source), str(copy.copy))
        git(copy.copy, "remote", "remove", "origin")
        git(copy.copy, "checkout", "-q", "--detach", commit)
    if git(copy.copy, "rev-parse", "HEAD") != commit or git(copy.copy, "status", "--porcelain"):
        raise SettingsError(f"{copy.copy} is there already, at another version or changed")
    if not copy.project_path.exists():
        raise SettingsError(f"the app has no {copy.project}")
    git(copy.copy, "check-ignore", copy.settings_file)     # or it would show as a change of the app
    if copy.settings_path.exists() and copy.settings_path.read_text() != copy.settings:
        raise SettingsError(f"{copy.settings_path} is there already, with something else in it")
    copy.settings_path.write_text(copy.settings)
    return commit


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("settings", help="the file with [copy], on this Mac only")
    parser.add_argument("--from", dest="source", type=Path, required=True, help="a folder with the app's repository")
    parser.add_argument("--at", dest="commit", required=True)
    args = parser.parse_args(argv)
    try:
        copy = build_helper.load(args.settings)
        copy.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        commit = make_copy(copy, args.source.resolve(), args.commit)
    except (SettingsError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    print(f"{copy.copy}\nat {commit}")
    return build_helper.main([args.settings, "--to", str(copy.helper)])


if __name__ == "__main__":
    sys.exit(main())
