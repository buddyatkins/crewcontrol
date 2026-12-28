"""Codex agents that work in a crew folder without the fence (D-083).

The starter beside this file, `codex`, puts them inside. It depends on one setting in Orca, and an update could
drop that. So before each turn the seat asks here, and nobody gets it while such an agent runs.
"""

import contextlib
import ctypes
import json
import os
import re
from pathlib import Path

STARTER = Path(__file__).resolve().parent / "codex"
CODEX = re.compile(r"codex(-.+|\.js)?$")
RUNS_SCRIPTS = re.compile(r"(node|bun|deno|(ba|z|da)?sh|[Pp]ython[\d.]*)$")
# Orca gives this only to a Codex that serves several chats. It runs in the home folder, whatever folders they are in.
# The word is Orca's, so an update can change it.
FOR_SEVERAL_CHATS = "thread_unload_delay_secs"
NAMES_A_FOLDER = re.compile(r"\s(?:-C|--cd|--add-dir)[ =]?(?=\S)")
LONGEST = 1024      # letters in a path


def is_codex(row):
    """Codex itself, or a script of that name. The starter isn't one yet: a moment later it is the real one."""
    _, _, program, command = row
    if CODEX.match(program):
        return True
    first, second = (command.split(None, 2) + ["", ""])[:2]
    if CODEX.match(os.path.basename(first)):
        return True
    return bool(RUNS_SCRIPTS.match(os.path.basename(first)) and CODEX.match(os.path.basename(second))
                and not second.endswith("/xcode_turn/codex"))


def seat_denied(process):
    """The Codex starter adds this denial. An unreadable answer never grants a seat."""
    # Missing executables can look denied even outside a fence. Check a service name instead.
    result = permission(process, b"local.crewcontrol.no-seat", b"mach-lookup", 2)
    return bool(result) if result in (0, 1) else None


def fenced(process, may_open=False):
    """Whether macOS keeps this process from starting launchctl and open, but not everything. A mark in its
    surroundings could be forgotten or copied, so macOS itself is asked. may_open: a fence that lets `open` through is
    one too."""
    return (permission(process, b"/bin/launchctl") == 1 and (may_open or permission(process, b"/usr/bin/open") == 1)
            and permission(process, b"/bin/ls") == 0)


def permission(process, name, operation=b"process-exec*", kind=1):
    try:
        check = ctypes.CDLL("/usr/lib/libsandbox.1.dylib").sandbox_check
    except (OSError, AttributeError):
        return None
    check.argtypes, check.restype = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int], ctypes.c_int

    return check(process, operation, kind, ctypes.c_char_p(name))  # 1 for a path, 2 for a global name


def inside(path, folders):
    """Whether it is one of the folders, or in one. Compares the folders themselves, as the starter does."""
    for one in (Path(path), *Path(path).parents):
        for folder in folders:
            with contextlib.suppress(OSError):
                if os.path.samefile(one, folder):
                    return True
    return False


def list_is_broken(folder):
    """The starter can't read a broken list of folders either, and then starts Codex without the fence."""
    try:
        found = json.loads((Path(folder) / "folders").read_text())
    except FileNotFoundError:
        return False
    except (OSError, ValueError):
        return True
    return not (isinstance(found, list) and all(isinstance(one, str) for one in found))


def told_to_work_in(command, at, folders):
    """The crew's folder that Codex's own options name, or None. The command comes without its quotes, so where a name
    with spaces ends isn't known: every length is tried."""
    for option in NAMES_A_FOLDER.finditer(command):
        rest = command[option.end():option.end() + LONGEST]
        for end in [space.start() for space in re.finditer(" ", rest)] + [len(rest)]:
            named = os.path.join(at or "/", rest[:end])
            if os.path.isdir(named) and inside(os.path.realpath(named), folders):
                return named
    return None


def outside(table, folders, works_in, living, *, old_fences=False):
    """[what to say about it] for each Codex agent that has to be inside the fence and isn't. None when this Mac
    tells of no single one where it works."""
    found = []
    rows = [row for row in table if is_codex(row) and fenced(row[0]) == old_fences]
    if old_fences:
        rows = [row for row in rows if seat_denied(row[0]) is not True]
    at = works_in(rows)
    rows = [row for row in rows if living(row[0])]
    if rows and not at:
        return None
    for process, _, _, command in rows:
        where = at.get(process)
        if FOR_SEVERAL_CHATS in command:
            what = "serves several chats at once"
        elif where is None:
            what = "in a folder that this Mac doesn't tell"
        elif inside(where, folders):
            what = f"in {where}"
        elif named := told_to_work_in(command, where, folders):
            what = f"told to work in {named}"
        else:
            continue
        found.append(f"process {process} {what}")
    return found


# Nothing here can tell the owner's Codex from the crew's for sure: the owner may work in a crew folder too. A bot does
# what a message says, so no message may ask for an end.
WHOSE = ("Don't end any Codex: it may be the owner's. The Project Manager brings this to the Product Owner, who asks the "
         "owner")


def problem(folder, table, folders, works_in, living):
    """Why nobody may have the seat now, or nothing."""
    if not table:
        return "this Mac doesn't say what is running, so nobody knows whether Codex runs without the fence"
    if list_is_broken(folder):
        return f"the list of the crew's folders can't be read ({Path(folder) / 'folders'})"
    found = outside(table, folders, works_in, living)
    if found is None:
        return ("Codex runs without the fence, and this Mac doesn't say in which folder, so nobody knows whether it's the "
                f"crew's. Try again. If it stays like this: {WHOSE}")
    if found:
        return (f"Codex runs without the fence: {', '.join(found)}. {WHOSE} to close it if it's theirs, and checks that "
                f"Orca's Command setting for Codex is still {STARTER}")
    return ""
