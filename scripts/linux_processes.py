"""What mac_processes.py says, on Linux, where the crew runs on a Windows PC (D-094). Linux keeps it in files, under /proc.

Only what a run without Xcode needs. The rest of mac_processes.py is about Xcode, and that runs only on a Mac.
"""

import ctypes
import os
from pathlib import Path

PROC = Path("/proc")
ADOPT = 36          # PR_SET_CHILD_SUBREAPER in <sys/prctl.h>


def numbers():
    return [int(one.name) for one in PROC.iterdir() if one.name.isdigit()]


def _stat(number):
    """(program, the rest of the fields), or None when it's gone. The program can have spaces and brackets in it."""
    try:
        said = (PROC / str(number) / "stat").read_bytes().decode(errors="replace")
    except OSError:
        return None
    return said[said.index("(") + 1:said.rindex(")")], said[said.rindex(")") + 2:].split()


def facts(number):
    """(its parent, program), or None for one that has ended, also when its parent hasn't noticed yet."""
    found = _stat(number)
    return None if not found or found[1][0] in "ZX" else (int(found[1][1]), found[0])


def _link(number, name):
    try:
        return os.readlink(PROC / str(number) / name)
    except OSError:
        return None


def path_of(number):
    return _link(number, "exe")


def folder_of(number):
    return _link(number, "cwd")


def processes(whole=None):
    found = []
    for number in numbers():
        known = facts(number)
        if not known:
            continue
        path, said = path_of(number), None
        if whole is None or whole(known[1], path or ""):
            try:
                said = (PROC / str(number) / "cmdline").read_bytes().rstrip(b"\0").replace(b"\0", b" ").decode(errors="replace")
            except OSError:
                pass
        found.append((number, *known, said or path or f"({known[1]})"))
    return found


def living(number):
    return facts(number) is not None


def began(number):
    """Counted in ticks since the computer started, and only good to tell one process from another."""
    found = _stat(number)
    return (int(found[1][19]), 0) if found else None


def work_of(number):
    found = _stat(number)
    return (int(found[1][11]) + int(found[1][12])) / os.sysconf("SC_CLK_TCK") if found else None


class Family:
    """A process with everything it started, also what went into the background. Linux gives those whose own starter ended
    to this process, because it asks for them here. What this process had started before isn't part of it."""

    def __init__(self, number, door=None):
        """door: only a Mac has one."""
        self.number = number
        ctypes.CDLL(None).prctl(ADOPT, 1, 0, 0, 0)
        self.others = {one for one, parent in self._parents().items() if parent == os.getpid() and one != number}

    @staticmethod
    def _parents():
        return {number: known[0] for number in numbers() if (known := facts(number))}

    def look(self):
        """The numbers of those that are there now."""
        parents, found, todo = self._parents(), set(), [os.getpid()]
        while todo:
            above = todo.pop()
            new = {one for one, parent in parents.items() if parent == above and one not in self.others} - found
            found |= new
            todo += new
        return found

    def leave(self):
        """Take in nobody any more. Those that ended meanwhile count as there until somebody asks for their result."""
        ctypes.CDLL(None).prctl(ADOPT, 0, 0, 0, 0)
        for number in numbers():
            found = _stat(number)
            if found and found[1][0] == "Z" and int(found[1][1]) == os.getpid() and number not in self.others | {self.number}:
                try:
                    os.waitpid(number, os.WNOHANG)
                except ChildProcessError:
                    pass
