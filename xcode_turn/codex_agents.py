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
FOR_SEVERAL_CHATS = "thread_unload_delay_secs"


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


def fenced(process):
    """Whether macOS keeps this process from starting launchctl, but not everything. A mark in its surroundings
    could be forgotten or copied, so macOS itself is asked."""
    try:
        check = ctypes.CDLL("/usr/lib/libsandbox.1.dylib").sandbox_check
    except (OSError, AttributeError):
        return False
    check.argtypes, check.restype = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int], ctypes.c_int

    def refused(program):
        return check(process, b"process-exec*", 1, ctypes.c_char_p(program)) == 1      # 1: the next word is a path
    return refused(b"/bin/launchctl") and not refused(b"/bin/ls")       # one that is gone is refused everything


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


def outside(table, folders, works_in, living):
    """[what to say about it] for each Codex agent that has to be inside the fence and isn't."""
    found = []
    rows = [row for row in table if is_codex(row) and not fenced(row[0])]
    at = works_in(rows)
    for row in rows:
        shared = FOR_SEVERAL_CHATS in row[3]
        where = at.get(row[0])
        if not (shared or where is None or inside(where, folders)) or not living(row[0]):
            continue
        found.append(f"process {row[0]} " + ("serves several chats at once" if shared else
                                             f"in {where}" if where else "in a folder that this Mac doesn't tell"))
    return found


def problem(folder, table, folders, works_in, living):
    """Why nobody may have the seat now, or nothing."""
    if not table:
        return "this Mac doesn't say what is running, so nobody knows whether Codex runs without the fence"
    if list_is_broken(folder):
        return f"the list of the crew's folders can't be read ({Path(folder) / 'folders'})"
    found = outside(table, folders, works_in, living)
    if found:
        return (f"Codex runs without the fence: {', '.join(found)}. The Project Manager has to end it, and check "
                f"that Orca's Command setting for Codex is still {STARTER}")
    return ""
