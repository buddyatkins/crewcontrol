#!/usr/bin/env python3
"""Save an idea's design and plan on GitHub before any code exists. Uses no AI.

    python3 scripts/save_docs.py <project folder> <slug>

Commits the idea's files to the branch design/<slug> and pushes it. Those are:

    specs/<slug>.md, everything in specs/<slug>/, plans/<slug>.md,
    plans/<slug>-brief.md and plans/<slug>-<TICKET KEY>.md

The folder you work in isn't touched: not its files, its index or its branch. The
branch ends up with exactly the files that are in the folder now, so a deleted file
goes from the branch too (its history keeps it). Two bots can run this at once.
When GitHub has newer documents, saved from another computer, it refuses and says how to get them.

A new branch starts from --base (default develop), or else GitHub's default branch.
Exits 0 when everything is saved on GitHub, 1 when it's only saved on this computer,
2 when nothing could be saved.
"""

import argparse
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from idea import SLUG  # noqa: E402

TICKET_KEY = r"[A-Z][A-Z0-9_]*-[0-9]+"
TIMEOUT = 60        # seconds for anything that uses the network
TRIES = 5           # when another bot saves the same idea on this computer at the same moment


class SaveError(Exception):
    pass


class Moved(Exception):
    """The branch changed on this computer while we were working on it."""


class MovedOnGitHub(Moved):
    pass


class Repo:
    def __init__(self, folder):
        self.folder = folder
        # A git hook or another tool may point these at a different repository.
        self.env = {k: v for k, v in os.environ.items()
                    if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX")}
        self.env["GIT_TERMINAL_PROMPT"] = "0"

    def run(self, *args, data=None, index=None):
        """The finished git command, whatever its exit code."""
        env = {**self.env, "GIT_INDEX_FILE": str(index)} if index else self.env
        given = {"input": data} if data is not None else {"stdin": subprocess.DEVNULL}
        try:
            return subprocess.run(["git", *args], cwd=self.folder, env=env, timeout=TIMEOUT,
                                  capture_output=True, encoding="utf-8", errors="surrogateescape", **given)
        except subprocess.TimeoutExpired:
            return subprocess.CompletedProcess(args, 124, "", f"git {args[0]} took longer than {TIMEOUT} seconds")

    def git(self, *args, **options):
        done = self.run(*args, **options)
        if done.returncode:
            raise SaveError(f"git {args[0]} failed: {reason_in(done.stderr)}")
        return done.stdout.strip()

    def commit(self, ref):
        """The commit a ref points to, or None."""
        done = self.run("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
        return done.stdout.strip() if done.returncode == 0 else None

    def refs(self, *names):
        """Those of these refs that exist: name -> (commit, the folder that has it checked out or "")."""
        found = {}
        for line in self.git("for-each-ref", "--format=%(objectname) %(refname):%(worktreepath)", *names).splitlines():
            commit, _space, rest = line.partition(" ")
            name, _colon, folder = rest.partition(":")      # a ref's name can't have a colon in it
            found[name] = commit, folder
        return {name: found[name] for name in names if name in found}

    def contains(self, newer, older):
        return self.run("merge-base", "--is-ancestor", older, newer).returncode == 0


def reason_in(text):
    """The line of git's output that says why."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    telling = [line for line in lines if line.startswith(("fatal:", "! ["))]
    return (telling or lines or ["no reason given"])[-1]


def owned(path, slug):
    """Does this path belong to the idea? dark doesn't own plans/dark-mode.md."""
    name = re.escape(slug)
    return bool(re.fullmatch(rf"specs/{name}(\.md|/.+)|plans/{name}(-brief|-{TICKET_KEY})?\.md", path, re.DOTALL))


def files_of(folder, slug):
    """The idea's files in the project folder now, as sorted paths."""
    paths = [folder / "specs" / f"{slug}.md", *(folder / "plans").glob("*.md")]
    mockups = folder / "specs" / slug
    if not mockups.is_symlink():
        paths += [Path(where) / name for where, _folders, names in os.walk(mockups) for name in names]
    found = [path.relative_to(folder).as_posix() for path in paths
             if path.name != ".DS_Store" and path.is_file() and not path.is_symlink()]
    return sorted(path for path in found if owned(path, slug))


def on_github(repo, branch, base, here):
    """What GitHub has now: (branch commit, commit to start from, None) or (None, None, why not)."""
    if "origin" not in repo.git("remote").split():
        return None, None, "this project has no GitHub repository yet"
    wanted = [f"refs/heads/{branch}", f"refs/heads/{base}", "HEAD"]
    done = repo.run("ls-remote", "origin", *wanted)
    if done.returncode:
        return None, None, f"GitHub can't be reached ({reason_in(done.stderr)})"
    heads = {}
    for line in done.stdout.splitlines():
        commit, ref = line.split("\t", 1)
        heads[ref] = commit
    # Only the first of these that exists is needed, so only that one is ever fetched.
    ref = next((ref for ref in wanted if ref in heads), None)
    if ref and heads[ref] not in here and not repo.commit(heads[ref]):
        # --refmap= leaves the project's own record of origin alone
        done = repo.run("fetch", "--quiet", "--no-tags", "--no-write-fetch-head", "--refmap=", "origin", ref)
        if done.returncode or not repo.commit(heads[ref]):
            return None, None, f"GitHub can't be reached ({reason_in(done.stderr)})"
    theirs = heads.get(wanted[0])
    return theirs, None if theirs or not ref else heads[ref], None


def starting_point(repo, ours, theirs, others):
    """The commits to build on. Two when this computer and GitHub each have something new."""
    if ours and theirs and ours != theirs:
        if repo.contains(theirs, ours):
            return [theirs]
        return [ours] if repo.contains(ours, theirs) else [theirs, ours]
    start = ours or theirs or next(filter(None, others), None) or repo.commit("HEAD")
    if not start:
        raise SaveError("This project has no commits yet. Make its first commit, then save again")
    return [start]


def documents(repo, commit, slug):
    """The idea's files in a commit: path -> content id."""
    found = {}
    for line in repo.git("ls-tree", "-r", "-z", commit, "--", "specs", "plans").split("\0"):
        if line:
            facts, path = line.split("\t", 1)
            if owned(path, slug):
                found[path] = facts.split()[2]
    return found


def check_newer(repo, branch, theirs, known, online, now):
    """Refuse to replace what another computer saved and this folder doesn't have."""
    newer = sorted(path for path in online | known
                   if online.get(path) != known.get(path) and now.get(path) != online.get(path))
    if not newer:
        return
    lines = [f"Nothing was saved. GitHub has newer documents than this folder: {', '.join(newer)}",
             "Keep a copy of anything you changed in them, get the newer ones, run this again, "
             "and only then put your changes back:"]
    fetched = [path for path in newer if path in online]
    if fetched:
        at = ["git", "-C", str(repo.folder)]
        lines += ["  " + shlex.join([*at, "fetch", "origin", branch]),
                  "  " + shlex.join([*at, "restore", "--source", theirs, "--", *fetched])]
    gone = [path for path in newer if path not in online]
    if gone:
        lines.append(f"  Removed there: {', '.join(gone)}. Remove them here too")
    raise SaveError("\n".join(lines))


def write_tree(repo, start, before, now):
    """The starting point's files with the idea's files replaced. Returns (tree, changed paths)."""
    gone = [path for path in before if path not in now]
    changed = [path for path in now if before.get(path) != now[path]]
    lines = [f"0 {'0' * len(start)}\t{path}\0" for path in gone]
    lines += [f"100644 {now[path]}\t{path}\0" for path in changed]
    if not lines:
        return f"{start}^{{tree}}", []
    with tempfile.TemporaryDirectory() as folder:
        index = Path(folder) / "index"
        repo.git("read-tree", start, index=index)
        repo.git("update-index", "-z", "--index-info", data="".join(lines), index=index)
        return repo.git("write-tree", index=index), changed + gone


def save(repo, slug, base):
    """Commit and push once. Returns (exit code, message). Raises Moved when it should be tried again."""
    branch = f"design/{slug}"
    ref = f"refs/heads/{branch}"
    files = files_of(repo.folder, slug)
    if not files:
        raise SaveError(f"There are no files for {slug} in specs/ or plans/, so nothing was changed. Check the name")
    backup = f"refs/remotes/origin/{branch}"
    starts = [f"refs/remotes/origin/{base}", "refs/remotes/origin/HEAD",
              *dict.fromkeys(f"refs/heads/{name}" for name in (base, "main", "master"))]
    refs = repo.refs(ref, backup, *starts)
    here = {name: commit for name, (commit, _folder) in refs.items()}
    folder = refs[ref][1] if ref in refs else None
    if folder:
        raise SaveError(f"{branch} is open in {folder}. Switch that folder to another branch, then save again")

    theirs, their_base, problem = on_github(repo, branch, base, here.values())
    # Read again when they differ: another bot in this folder may have saved it a moment ago.
    ours = here.get(ref) if theirs in (None, here.get(ref)) else repo.commit(ref)
    parents = starting_point(repo, ours, theirs, [their_base, *map(here.get, starts)])
    now = dict(zip(files, repo.git("hash-object", "-w", "--", *files).split(), strict=True))
    before = documents(repo, parents[0], slug)
    if theirs and theirs != ours and parents[0] == theirs:      # it has something this computer never saw
        shared = repo.run("merge-base", ours, theirs).stdout.strip() if ours else None
        check_newer(repo, branch, theirs, documents(repo, shared, slug) if shared else {}, before, now)
    tree, changed = write_tree(repo, parents[0], before, now)
    if changed or len(parents) > 1:
        given = [word for parent in parents for word in ("-p", parent)]
        tip = repo.git("commit-tree", tree, *given, "-F", "-", data=f"Design and plan: {slug}\n")
    else:
        tip = parents[0]
        if not ours and not theirs and not problem:
            return 0, f"Already saved: {slug} is in the project's main files"
    if tip != ours and repo.run("update-ref", ref, tip, ours or "0" * len(tip)).returncode:
        raise Moved("another bot saved the same idea at the same time")
    count = f"{len(changed)} file{'' if len(changed) == 1 else 's'}"
    if problem:
        if not changed and here.get(backup) == tip:
            return 0, f"Already saved on {branch}"
        return 1, (f"Saved on this computer only: {branch} isn't backed up, because {problem}. "
                   "Run this again when that's fixed")
    if tip == theirs:
        return 0, f"Already saved on {branch}"
    done = repo.run("push", "--quiet", "origin", f"{tip}:{ref}")
    if done.returncode:
        if repo.run("ls-remote", "origin", ref).stdout.split("\t")[0] != (theirs or ""):
            raise MovedOnGitHub("it keeps changing on GitHub")
        return 1, (f"Saved on this computer only: {branch} isn't backed up, because GitHub refused it "
                   f"({reason_in(done.stderr)})")
    return 0, f"Saved {count} on {branch}" if changed else f"Saved on {branch}"


def save_docs(project, slug, base="develop"):
    if not SLUG.fullmatch(slug):
        raise SaveError("The slug is lowercase words joined by hyphens, such as dark-mode")
    if not project.is_dir():
        raise SaveError(f"{project} isn't a folder")
    if not (project / ".git").exists():
        raise SaveError(f"{project} isn't the top folder of a git project")
    repo = Repo(project)
    problems = []
    while len(problems) < TRIES and [type(p) for p in problems].count(MovedOnGitHub) < 2:
        try:
            return save(repo, slug, base)
        except Moved as problem:
            problems.append(problem)
            time.sleep(0.2 * len(problems))
    return 1, f"design/{slug} may not be backed up: {problems[-1]}. Run this again"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project", type=Path)
    parser.add_argument("slug")
    parser.add_argument("--base", default="develop", help="the branch a new design branch starts from (default develop)")
    args = parser.parse_args(argv)
    try:
        code, message = save_docs(args.project, args.slug, args.base)
    except (SaveError, OSError) as error:
        print(error, file=sys.stderr)
        return 2
    print(message, file=sys.stderr if code else sys.stdout)
    return code


if __name__ == "__main__":
    sys.exit(main())
