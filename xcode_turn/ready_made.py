#!/usr/bin/env python3
"""Put code that a build plug-in makes into the fixed copy as ordinary files, and take the plug-in out (D-081).

    python3 xcode_turn/ready_made.py make <settings.toml>    in a folder of its own. The fixed copy isn't touched
    python3 xcode_turn/ready_made.py put  <settings.toml>    the result of `make`, into the fixed copy

Apple's service refuses a plug-in until the owner has trusted it in Xcode, and it has no option for that. The app's
own build does. So `make` lets the app's normal build make the code, and commits it on top of the app's commit, in
.local/ready-made/. Then it builds a second copy of that without any option for plug-ins, as Apple's service would,
and compares. Every build goes through the seat and the queue. The same app gives the same commit each time.

`put` keeps a backup of the fixed copy first, brings the commit into it, and backs up the result. The folder itself
stays, because that's what the owner approved. It ends with an error if the approval isn't the same afterwards.

It never trusts anything: Xcode's and the package manager's own records have to be the same after `make`.
What to build and to change comes from [ready_made] in the settings' second file, <settings>-turn.toml.
"""

import argparse
import json
import plistlib
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "scripts")]
import approve  # noqa: E402
import prepare  # noqa: E402
import seat  # noqa: E402
import short_test  # noqa: E402
from build_helper import SettingsError  # noqa: E402

PLACE = HERE.parent / ".local" / "ready-made"
TRUST = Path.home() / "Library/org.swift.swiftpm/security"
KEYS = {"build", "made", "into", "manifest", "replace", "resolve", "check", "built"}


def load(path):
    copy, table, test = short_test.load(path)
    more = Path(path).with_name(Path(path).stem + "-turn.toml")
    found = tomllib.loads(more.read_text()).get("ready_made", {})
    if set(found) != KEYS:
        raise SettingsError(f"[ready_made] in {more} needs exactly these: {', '.join(sorted(KEYS))}")
    return copy, table, test, found


def run(folder, test, words, log):
    """One command, through the seat and the queue."""
    command = [sys.executable, short_test.QUEUE, test["profile"], "--xcode", "--", *words]
    with open(log, "a") as file:
        file.write(f"$ {' '.join(command)}\n")
        file.flush()
        done = subprocess.run(command, cwd=folder, stdout=file, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    if done.returncode:
        raise SettingsError(f"{' '.join(words)} didn't work. See {log}")


def clone(source, commit, folder, copy):
    prepare.git(source, "clone", "-q", "--no-hardlinks", "--no-checkout", str(source), str(folder))
    prepare.git(folder, "remote", "remove", "origin")
    prepare.git(folder, "checkout", "-q", "--detach", commit)
    (folder / copy.settings_file).write_text(copy.settings)


def one(folder, pattern):
    found = sorted(folder.glob(pattern))
    if len(found) != 1:
        raise SettingsError(f"{len(found)} places fit {pattern}, not one")
    return found[0]


def trust():
    """Everything Xcode and the package manager have written down about what is trusted."""
    set_by_hand = [line for line in short_test.said_by("/usr/bin/defaults", "read", "com.apple.dt.Xcode").splitlines()
                   if "Fingerprint" in line]
    return short_test.fingerprint(TRUST) if TRUST.exists() else None, set_by_hand


def make(settings):
    copy, table, test, ready = load(settings)
    source, before = Path(test["source"]).expanduser(), trust()
    if PLACE.exists():
        shutil.rmtree(PLACE)
    PLACE.mkdir(parents=True)
    app, check, log = PLACE / "app", PLACE / "check", PLACE / "log.txt"
    commit = prepare.git(source, "rev-parse", "--verify", f"{test['commit']}^{{commit}}")
    clone(source, commit, app, copy)
    print("The app's normal build makes the code", flush=True)
    run(app, test, ready["build"], log)
    made = one(app, ready["made"])
    into = app / ready["into"]
    shutil.copytree(made, into)
    manifest = app / ready["manifest"]
    text = manifest.read_text()
    for old, new in ready["replace"]:
        if text.count(old) != 1:
            raise SettingsError(f"{ready['manifest']} has this {text.count(old)} times, not once: {old!r}")
        text = text.replace(old, new)
    manifest.write_text(text)
    for command in ready["resolve"]:
        run(app, test, command, log)
    prepare.git(app, "add", "-A")
    prepare.git(app, "add", "-f", ready["into"])
    date = prepare.git(app, "log", "-1", "--format=%cI", commit)
    done = subprocess.run(["git", "-C", str(app), "-c", "user.name=Crew", "-c", "user.email=crew@example.com", "-c",
                           "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", "commit", "-qm", prepare.READY_MADE, "--date", date],
                          env={"PATH": "/usr/bin:/bin", "GIT_COMMITTER_DATE": date, "HOME": str(PLACE)}, capture_output=True, text=True)
    if done.returncode:
        raise SettingsError(f"git commit didn't work: {done.stderr}")
    new = prepare.git(app, "rev-parse", "HEAD")
    print("The result is built without the plug-in, in another folder", flush=True)
    clone(app, new, check, copy)
    for command in ready["check"]:
        run(check, test, command, log)
    changed = prepare.git(check, "status", "--porcelain")
    if changed:
        raise SettingsError(f"building it changes files of its own: {changed}")
    if trust() != before:
        raise SettingsError("Xcode's or the package manager's records about trust changed. Look before you go on")
    built = {}
    for pattern in ready["built"]:
        for path in sorted(check.glob(pattern)):
            facts = plistlib.loads(path.read_bytes())
            built[str(path.relative_to(check))] = {name: value for name, value in facts.items()
                                                   if name == "CFBundleIdentifier" or "://" in str(value)}
    if len(built) != len(ready["built"]):
        raise SettingsError(f"not every app that was to be built is there: {built}")
    allowed = set(table["expected"].values())
    for path, facts in built.items():
        if set(map(str, facts.values())) != allowed:
            raise SettingsError(f"{path} was built with {facts}, not with {sorted(allowed)}")
    result = {"app's commit": commit, "commit": new, "changed": prepare.git(app, "diff", "--stat", commit, new).splitlines(),
              "code": {path.name: short_test.fingerprint(path) for path in sorted(into.iterdir())}, "built": built}
    for folder in (app, check):     # gigabytes, and apps that macOS would know about
        for path in {folder / Path(pattern).parts[0] for pattern in (ready["made"], *ready["built"])}:
            shutil.rmtree(path, ignore_errors=True)
    (PLACE / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


def back_up(copy, name):
    """A whole copy beside the others, compared. One that is there already has to be the same."""
    place = HERE.parent / ".local" / name
    if not place.exists():
        place.mkdir(parents=True)
        subprocess.run(["/bin/cp", "-Rpc", str(copy.copy), str(copy.helper), str(place)], check=True, capture_output=True, timeout=300)
    if short_test.fingerprint(place / "copy") != short_test.fingerprint(copy.copy):
        raise SettingsError(f"{place} isn't the same as the fixed copy")
    print(f"Backed up in {place}")


def put(settings):
    copy = load(settings)[0]
    result = json.loads((PLACE / "result.json").read_text())
    before, folder, helper = approve.status(), copy.copy.stat().st_ino, copy.helper.read_bytes()
    approve.check_files(copy)
    if approve.xcode_is_open():
        raise SettingsError("Xcode is open")
    mine = seat.take(copy.folder, "putting ready-made code into the copy")
    if not mine:
        raise SettingsError("somebody has the seat")
    with mine:
        if (copy.folder / "as-it-was").exists():
            raise SettingsError("a test isn't undone yet")
        if prepare.is_ready_made(copy.copy, result["app's commit"]):
            if prepare.git(copy.copy, "rev-parse", "HEAD") != result["commit"]:
                raise SettingsError("the fixed copy has other ready-made code already. Bring the original back first")
        else:
            if prepare.git(copy.copy, "rev-parse", "HEAD") != result["app's commit"] or prepare.git(copy.copy, "status", "--porcelain"):
                raise SettingsError("the fixed copy isn't the app at its commit")
            back_up(copy, "backup-original")
            prepare.git(copy.copy, "-c", "protocol.file.allow=always", "fetch", "-q", "--no-tags", "--no-write-fetch-head",
                        str(PLACE / "app"), result["commit"])
            prepare.git(copy.copy, "checkout", "-q", "--detach", result["commit"])
        if prepare.git(copy.copy, "status", "--porcelain"):
            raise SettingsError("the fixed copy has changes of its own")
        back_up(copy, "backup-ready-made")
    approve.check_files(copy)
    if copy.copy.stat().st_ino != folder or copy.helper.read_bytes() != helper:
        raise SettingsError("the folder or the helper isn't the one that was approved")
    if approve.status() != before:
        raise SettingsError("the approval isn't the same as before")
    print(f"{copy.copy}\nat {result['commit']}. The approval is as it was")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("make", "put"))
    parser.add_argument("settings")
    args = parser.parse_args(argv)
    try:
        {"make": make, "put": put}[args.what](args.settings)
    except (SettingsError, short_test.Stop, approve.Stopped, OSError, subprocess.SubprocessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
