#!/usr/bin/env python3
"""An up-to-date copy of an app's code, for bots that read it or run its scripts. Uses no AI.

    python3 scripts/fresh_code.py --profile <profile>                 what is being tried (develop)
    python3 scripts/fresh_code.py --profile <profile> --production    what real users have (main)

Gets the newest version from GitHub and prints one thing: the folder it's in, which is
<project>/.crewcontrol/code/develop or <project>/.crewcontrol/code/production. The project
folder's own files and branch aren't touched, and git ignores the copies.

The copies are for reading. A changed file or a commit of its own is never thrown away: then
nothing is refreshed, and it says why. New files that git doesn't know stay where they are.
A copy that a power cut left half-done is kept under another name, and a new one is made.

Exits 0 when the folder is up to date, and 1 when it isn't, with the reason.
"""

import argparse
import contextlib
import fcntl
import json
import os
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import crewcontrol as cc  # noqa: E402
import projects  # noqa: E402
from save_docs import Repo, SaveError, reason_in  # noqa: E402

WAIT = 150          # seconds for another bot that is refreshing this app. Longer than its git may take
TRIES = 4           # when another git command holds the same file for a moment
OLD_LOCK = 600      # seconds. No git command here takes this long, so whoever left it is gone


class NotFresh(Exception):
    pass


def quiet(folder):
    """git in this folder, without the app's own hooks: getting the code must not run any of it."""
    repo = Repo(folder)
    count = int(repo.env.get("GIT_CONFIG_COUNT") or 0)
    repo.env |= {"GIT_CONFIG_COUNT": str(count + 1), f"GIT_CONFIG_KEY_{count}": "core.hooksPath",
                 f"GIT_CONFIG_VALUE_{count}": os.devnull, "LC_ALL": "C"}
    return repo


@contextlib.contextmanager
def held(path):
    """One refresh of an app at a time."""
    with path.open("a") as handle:
        until = time.monotonic() + WAIT
        while True:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= until:
                    raise NotFresh("Another bot is still refreshing this app's code. Try again in a minute") from None
                time.sleep(0.2)
        yield


def ignore(repo):
    """Every app's .gitignore has .crewcontrol/. If someone took it out, ignore it on this computer only."""
    if repo.run("check-ignore", "--quiet", ".crewcontrol/code").returncode != 1:
        return
    exclude = Path(repo.git("rev-parse", "--path-format=absolute", "--git-path", "info/exclude"))
    exclude.parent.mkdir(parents=True, exist_ok=True)
    text = exclude.read_text(encoding="utf-8") if exclude.exists() else ""
    gap = "\n" if text and not text.endswith("\n") else ""
    exclude.write_text(f"{text}{gap}.crewcontrol/\n", encoding="utf-8")


def fetch(repo, branch, folder):
    """Get everything new from GitHub. Returns the branch's newest commit."""
    if "origin" not in repo.git("remote").split():
        raise NotFresh(f"{repo.folder} isn't on GitHub yet, so there's no code to get")
    ref = f"refs/remotes/origin/{branch}"
    wanted = f"+refs/heads/{branch}:{ref}"
    # The branch by name as well, so it's an error when GitHub doesn't have it (any more). The last try gets only
    # that one: an old branch that's in the way of a new one's name spoils the rest.
    for again, refs in enumerate([[wanted, "+refs/heads/*:refs/remotes/origin/*"]] * (TRIES - 1) + [[wanted]]):
        done = repo.run("fetch", "--quiet", "--no-tags", "origin", *refs)
        if done.returncode == 0:
            return repo.git("rev-parse", "--verify", f"{ref}^{{commit}}")
        if "ref" not in done.stderr or "couldn't find remote ref" in done.stderr:
            break       # another try won't help
        time.sleep(0.5 * (again + 1))
    if "couldn't find remote ref" in done.stderr:
        raise NotFresh(f"GitHub has no branch {branch} for this app yet")
    last = quiet(folder).commit("HEAD") if usable(repo, folder) else None
    raise NotFresh(f"The newest code couldn't be fetched from GitHub ({reason_in(done.stderr)})." + (
        f" The copy from last time is still in {folder}, at {last[:12]}, and may be out of date" if last else ""))


def common(repo):
    done = repo.run("rev-parse", "--path-format=absolute", "--show-toplevel", "--git-common-dir")
    lines = done.stdout.splitlines()
    return [Path(line).resolve() for line in lines] if done.returncode == 0 and len(lines) == 2 else [None, None]


def usable(repo, folder):
    """Is this one of the project's own copies? Without its link, git would answer for the project folder around it."""
    if not folder.is_dir() or folder.is_symlink():
        return False
    top, home = common(quiet(folder))
    return top == folder.resolve() and home == common(repo)[1] and bool(quiet(folder).commit("HEAD"))


def changed(copy, new_files=False):
    """Files that differ from the commit the copy is at."""
    done = copy.run("status", "--porcelain", "-z", "--no-renames", f"--untracked-files={'all' if new_files else 'no'}")
    if done.returncode:
        raise NotFresh(f"{copy.folder} can't be checked: {reason_in(done.stderr)}")
    return [entry[3:] for entry in done.stdout.split("\0") if entry]


def index_lock(copy):
    return Path(copy.git("rev-parse", "--path-format=absolute", "--git-path", "index.lock"))


def read_note(path):
    try:
        note = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return note if isinstance(note, dict) else {}


def write_note(path, **note):
    """What this script last put in the copy, and whether it was in the middle of that."""
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    with os.fdopen(handle, "w", encoding="utf-8") as out:
        json.dump(note, out)
        out.flush()
        os.fsync(out.fileno())
    os.replace(temporary, path)


def set_aside(folder):
    """Move a copy that can't be used out of the way. Nobody can tell what in it matters, so nothing is deleted."""
    stamp, number = f"{datetime.now():%Y-%m-%d-%H%M%S}", 1
    while (kept := folder.with_name(f"{folder.name}-old-{stamp}{f'-{number}' * (number > 1)}")).exists():
        number += 1
    folder.rename(kept)
    link = kept / ".git"
    if not kept.is_symlink() and link.is_file():
        link.rename(kept / "old-git-link")      # it would point at the new copy
    print(f"The copy in {folder} was cut off or damaged. It's kept as {kept}", file=sys.stderr)


def check_own_work(copy, note):
    """Refuse when a refresh would throw something away."""
    files = changed(copy)
    if files:
        shown = ", ".join(files[:3]) + (f" and {len(files) - 3} more" if len(files) > 3 else "")
        raise NotFresh(f"{copy.folder} wasn't refreshed, because files in it were changed ({shown}). It's only for "
                       "reading. Nothing was lost: move the changes to a branch of their own, then run this again")
    head = copy.commit("HEAD")
    if copy.run("symbolic-ref", "--quiet", "HEAD").returncode == 0:     # on a branch, which keeps its commits
        return
    if head != note.get("commit") and not copy.git("for-each-ref", "--count=1", "--contains", head, "refs/remotes/origin"):
        raise NotFresh(f"{copy.folder} wasn't refreshed, because it has a commit that isn't on GitHub ({head[:12]}). It's "
                       "only for reading. Nothing was lost: give the commit a branch of its own, then run this again")


def switch(copy, commit, note):
    """Move an existing copy to the newest commit. False when only a new copy will do."""
    detached = copy.run("symbolic-ref", "--quiet", "HEAD").returncode != 0
    if detached and copy.commit("HEAD") == commit:
        return True
    write_note(note, commit=copy.commit("HEAD"), going_to=commit)
    for again in range(TRIES):
        # An ignored file, such as a build, isn't overwritten either.
        done = copy.run("checkout", "--quiet", "--detach", "--no-overwrite-ignore", commit)
        if done.returncode == 0:
            return True
        lock = index_lock(copy)
        with contextlib.suppress(FileNotFoundError):
            if time.time() - lock.stat().st_mtime > OLD_LOCK:
                return False
        if "index.lock" not in done.stderr:
            break
        time.sleep(0.5 * (again + 1))
    if done.returncode != 124 and not changed(copy):        # git refused before it changed anything
        write_note(note, commit=copy.commit("HEAD"))
    names = [line.strip() for line in done.stderr.splitlines() if line.startswith("\t")]
    if names:
        raise NotFresh(f"{copy.folder} wasn't refreshed, because the new version has files that somebody already made "
                       f"there ({', '.join(names[:3])}). It's only for reading. Move them away, then run this again")
    raise NotFresh(f"{copy.folder} couldn't be refreshed: {reason_in(done.stderr)}")


def refresh(project, branch, name):
    """The folder with the newest version of a branch."""
    if not (project / ".git").exists():
        raise NotFresh(f"{project} isn't a git project yet, so there's no code to get")
    code = project / ".crewcontrol" / "code"
    code.mkdir(parents=True, exist_ok=True)
    folder, note, repo = code / name, code / f".{name}.json", quiet(project)
    with held(code / ".lock"):
        ignore(repo)
        commit = fetch(repo, branch, folder)
        if usable(repo, folder):
            copy, last = quiet(folder), read_note(note)
            half = "going_to" in last and (index_lock(copy).exists() or changed(copy, new_files=True))
            if not half:
                check_own_work(copy, last)
                if switch(copy, commit, note):
                    write_note(note, commit=commit)
                    return folder
        if folder.is_symlink() or folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
            set_aside(folder)
        write_note(note, commit=commit, going_to=commit)
        # --force: git may still have the folder on its list after somebody removed it.
        done = repo.run("worktree", "add", "--quiet", "--force", "--detach", str(folder), commit)
        if done.returncode:
            raise NotFresh(f"The code couldn't be put in {folder}: {reason_in(done.stderr)}")
        write_note(note, commit=commit)
    return folder


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--production", action="store_true", help="what real users have, instead of what is being tried")
    args = parser.parse_args(argv)
    try:
        branches = cc.load_profile(args.profile).branches
        branch, name = (branches.production, "production") if args.production else (branches.staging, "develop")
        print(refresh(projects.folder_of(args.profile), branch, name))
    except (NotFresh, SaveError, cc.PolicyError, OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
