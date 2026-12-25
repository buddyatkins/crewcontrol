#!/usr/bin/env python3
"""Make a clean copy of CrewControl to give to someone else. Puts nothing online.

    python3 scripts/share_copy.py <folder>    # a new folder, or an earlier copy to bring up to date
    python3 scripts/share_copy.py <folder> --no-list    # without a list of private words

The copy is its own git repository without this one's history, and leaves out the files
marked export-ignore in .gitattributes. It holds committed work only. Before anything is
written, the files are searched for this computer's own details (the home folder, the user
name, git's name and email), for anybody's keys, email addresses, home folders and tickets,
and for the words in .local/private-words.txt, one on each line. Those are found inside
longer words too, and however they are joined: "my app" also finds My-App and myapp2.
Finding one stops it, and so does a file that isn't plain text, because it can't be searched.
Only pictures that somebody looked at may go along: their fingerprints are in scripts/pictures.sha256.
Only the copyright line in LICENSE may carry a name: that one is there to be read.
"""

import argparse
import getpass
import hashlib
import html
import io
import os
import re
import subprocess
import sys
import tarfile
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
AUTHOR = "CrewControl"
EMAIL = "crewcontrol@localhost"
# The copy's commits carry nobody's name, and not where on earth they were made.
NOBODY = {"GIT_AUTHOR_NAME": AUTHOR, "GIT_AUTHOR_EMAIL": EMAIL, "GIT_COMMITTER_NAME": AUTHOR,
          "GIT_COMMITTER_EMAIL": EMAIL, "TZ": "UTC"}
WORDS = Path(".local") / "private-words.txt"
PICTURES = "scripts/pictures.sha256"      # as shasum -a 256 writes it
SHOWN = 20
# Private on any computer. The made-up ones in our own examples and tests are let through.
ANYBODYS = {
    r"/(?:Users|home)/\w[\w.-]*": "somebody's home folder",
    r"(?<![\w.+-])(?!git@)[\w.+-]+@(?!example\.)(?:[\w-]+\.)+(?!example\b)[A-Za-z]{2,}": "an email address",
    r"linear\.app/[\w-]{2,}/(?:issue|team|project|view|document|initiative)": "a Linear address",
    r"\b(?!(?:APP|TEAM|UTF|SHA|ISO|Z0)-)[A-Z][A-Z0-9]+-\d+\b": "a ticket number (for an example, use APP-1)",
    r"(?<![A-Za-z0-9])(?:(?:gh[a-z]_|github_pat_|lin_[a-z]+_|sk-|[sr]k_(?:live|test)_|xox[a-z]-|xapp-|glpat-)[\w-]{16,}|"
    r"(?:AKIA|ASIA)[A-Z0-9]{16}|AIza[\w-]{30,}|npm_[A-Za-z0-9]{30,})|BEGIN [A-Z0-9 ]*PRIVATE KEY": "a key",
}


class ShareError(Exception):
    pass


def git(folder, *command, check=True, text=True):
    done = subprocess.run(["git", "-C", str(folder), *command], capture_output=True, text=text, timeout=60,
                          env={**os.environ, **NOBODY})
    if check and done.returncode:
        problem = done.stderr if text else done.stderr.decode(errors="replace")
        raise ShareError(f"git {command[0]} failed: {' '.join(problem.split())[:200]}")
    return done.stdout


def listed(lines):
    """A list to read, not hundreds of lines."""
    more = [f"and {len(lines) - SHOWN} more, {len(lines)} in all"] if len(lines) > SHOWN else []
    return "".join(f"\n  {line}" for line in [*lines[:SHOWN], *more])


def private_words(root, no_list=False):
    """What must not travel: pattern -> how to call it, so the word itself needn't be repeated."""
    def setting(key):
        return git(root, "config", key, check=False).strip()

    def joined(words):      # my app, My-App, my_app, myapp
        parts = re.findall(r"[^\W_]+", words)
        if not parts:       # only signs
            return re.escape(words.strip())
        pattern = r"[\W_]{0,4}".join(map(re.escape, parts))
        # One or two letters are in half of all words, so those count only on their own. Not in Chinese, say, which
        # has names that short and no spaces around them.
        short = len("".join(parts)) < 3 and pattern.isascii()
        return rf"(?<![^\W_]){pattern}(?![^\W_])" if short else pattern

    email = setting("user.email")
    domain = email.rpartition("@")[2]
    found = {re.escape(str(Path.home())): "this computer's home folder",
             rf"(?<![A-Za-z0-9]){re.escape(getpass.getuser())}(?![A-Za-z0-9])": "your user name",
             joined(setting("user.name")): "git's user.name", re.escape(email): "git's user.email",
             re.escape(domain) if "." in domain else "": "the address in git's user.email"}
    # A temporary copy (a git worktree) has no .local of its own.
    main = Path(git(root, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()).parent
    lists = [folder / WORDS for folder in dict.fromkeys((root, main)) if (folder / WORDS).is_file()]
    if not lists and not no_list:
        raise ShareError(f"There's no list of private words, so nothing was copied. Make {main / WORDS}, with one on "
                         "each line: your names, your company, your other apps. Nothing to keep private? Add --no-list")
    for own in lists:
        found |= {joined(line): f'"{line.strip()}", from {WORDS.name}'
                  for line in own.read_text(encoding="utf-8").splitlines()}
    return {pattern: called for pattern, called in found.items() if pattern}


def travelling(root):
    """The committed files that go along: [(name, content, may be run)]."""
    archive = git(root, "archive", "--format=tar", "HEAD", text=False)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        members = tar.getmembers()
        odd = [m.name for m in members if not (m.isfile() or m.isdir())]
        if odd:
            raise ShareError(f"Only ordinary files can go along, not {odd[0]}")
        return [(m.name, tar.extractfile(m).read(), bool(m.mode & 0o100)) for m in members if m.isfile()]


def looked_at(files):
    """The pictures somebody checked by eye: {(name, fingerprint)}."""
    lines = next((content.decode() for name, content, _run in files if name == PICTURES), "").splitlines()
    return {(name.strip(), mark) for mark, _, name in (line.partition(" ") for line in lines)}


def findings(files, words):
    found, pictures = [], looked_at(files)
    patterns = [(re.compile(pattern, re.IGNORECASE), called) for pattern, called in words.items()]
    patterns += [(re.compile(pattern), called) for pattern, called in ANYBODYS.items()]
    for name, content, _run in files:
        try:
            text = content.decode()
        except UnicodeDecodeError:
            text = "\0"
        if "\0" in text:
            if (name, hashlib.sha256(content).hexdigest()) in pictures:
                text = ""       # its name is still searched
            else:
                found.append(f"{name}: not plain text, so it can't be searched. A picture? Look at it, then list it in {PICTURES}")
        if name == "LICENSE":
            text = re.sub(r"(?m)^Copyright \(c\) .*$", "", text, count=1)
        text = unquote(html.unescape(f"{name}\n{text}"))      # %2F is a slash, &nbsp; a space
        for pattern, called in patterns:
            lines = dict.fromkeys(text.count("\n", 0, match.start()) for match in pattern.finditer(text))
            found += [f"{name}{f':{number}' if number else ''}: {called}" for number in lines]
    return found


def check_target(folder, root):
    if folder == root or root in folder.parents or folder in root.parents:
        raise ShareError("Choose a folder outside CrewControl")
    if not folder.exists() or (folder.is_dir() and not any(folder.iterdir())):
        return False
    if not (folder / ".git").is_dir():
        raise ShareError(f"{folder} already has something in it. Choose a new folder")
    authors = set(git(folder, "log", "--all", "--format=%ae", check=False).split("\n")) - {""}
    if authors != {EMAIL}:
        raise ShareError(f"{folder} isn't a copy made by this script. Choose a new folder")
    # -uall names every file, so one of theirs can't hide in a folder. Python makes __pycache__ by itself.
    own = [line for line in git(folder, "status", "--porcelain", "--ignored", "-uall").splitlines()
           if "__pycache__/" not in line]
    if own:
        raise ShareError(f"{folder} has changes of its own. Save them somewhere else first")
    return True


def share(folder, root=ROOT, no_list=False):
    folder = folder.expanduser().resolve()
    earlier = check_target(folder, root)
    waiting = git(root, "status", "--porcelain", "--untracked-files=all").splitlines()
    if waiting:
        raise ShareError("There are changes or new files that aren't committed yet. Commit them first, so the copy "
                         "has them:" + listed(waiting))
    files = travelling(root)
    found = findings(files, private_words(root, no_list))
    if found:
        raise ShareError("Nothing was copied, because these would give away private details:" + listed(found))
    if earlier:
        git(folder, "rm", "-r", "--quiet", ".")
    else:
        folder.mkdir(parents=True, exist_ok=True)
        git(folder, "init", "--quiet", "--initial-branch=main")
    for name, content, run in files:
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        path.chmod(0o755 if run else 0o644)
    git(folder, "add", "--force", "--", *(name for name, _content, _run in files))     # and nothing else that's there
    if not git(folder, "diff", "--cached", "--name-only").strip():
        return f"{folder} was up to date already"
    git(folder, "-c", "commit.gpgsign=false", "commit", "--quiet", "--no-verify", "--message", "Update CrewControl" if earlier else "CrewControl")
    return f"{folder} has a clean copy, {len(files)} files. Nothing is online yet"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--no-list", action="store_true", help=f"go on without {WORDS}")
    args = parser.parse_args(argv)
    try:
        print(share(args.folder, no_list=args.no_list))
    except (ShareError, OSError, subprocess.TimeoutExpired) as error:
        print(error, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
