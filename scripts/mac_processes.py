"""What runs on this Mac, asked from macOS itself. Nothing is started for it.

`ps` and `lsof` are programs, and starting one can take many seconds on a very busy Mac. The watch over the seat has to
notice a second user of Xcode within 5 seconds, so it can't wait for that (D-081). Not every direct way is quick either:
the list that `ps` itself asks for (KERN_PROC) waited as long as `ps` in a simulator's first start, and the calls used
here didn't. A whole command comes from an older call, so whoever is in a hurry asks for it only where it matters.
"""

import ctypes
import os
import struct
import sys

LIBC = ctypes.CDLL(None, use_errno=True)
KERN, ARGMAX, PROCARGS2 = 1, 8, 49                  # <sys/sysctl.h>
FACTS, FACTS_SIZE = 13, 64                          # PROC_PIDT_SHORTBSDINFO in <sys/proc_info.h>
MORE, MORE_SIZE, BEGAN_AT = 3, 136, 120          # PROC_PIDTBSDINFO
FOLDERS, FOLDER_AT, FOLDER_SIZE = 9, 152, 2352      # PROC_PIDVNODEPATHINFO
WHO, WHO_SIZE, WHO_AT = 17, 56, 16                 # PROC_PIDUNIQIDENTIFIERINFO
WORK, WORK_SIZE, WORK_AT = 4, 96, 16               # PROC_PIDTASKINFO
PATH = 4096


def _numbers():
    """The numbers of all processes, or nothing if macOS doesn't say."""
    for _ in range(5):          # there may be more by the time of the second question
        room = LIBC.proc_listallpids(None, 0) + 200
        found = (ctypes.c_int * room)()
        count = LIBC.proc_listallpids(found, ctypes.sizeof(found))
        if 0 < count < room:
            return [number for number in found[:count] if number > 0]
    return []


def _facts(number):
    """(its parent, program), or None for one that has ended, also when its parent hasn't noticed yet."""
    buffer = ctypes.create_string_buffer(FACTS_SIZE)
    if LIBC.proc_pidinfo(number, FACTS, ctypes.c_uint64(0), buffer, FACTS_SIZE) != FACTS_SIZE:
        return None
    return struct.unpack_from("<I", buffer, 4)[0], buffer.raw[16:32].split(b"\0")[0].decode(errors="replace").strip()


def path_of(number):
    """Where its program is, or None when macOS doesn't say."""
    path = ctypes.create_string_buffer(PATH)
    return os.fsdecode(path.value) if LIBC.proc_pidpath(number, path, PATH) > 0 else None


def _longest():
    limit, size = ctypes.c_int(0), ctypes.c_size_t(4)
    LIBC.sysctl((ctypes.c_int * 2)(KERN, ARGMAX), 2, ctypes.byref(limit), ctypes.byref(size), None, ctypes.c_size_t(0))
    return limit.value or 1 << 20


def _command(number, buffer):
    """The whole command, or None, as for somebody else's process."""
    size = ctypes.c_size_t(len(buffer))
    if LIBC.sysctl((ctypes.c_int * 3)(KERN, PROCARGS2, number), 3, buffer, ctypes.byref(size), None, ctypes.c_size_t(0)) \
            or size.value <= 4:
        return None
    count, said = struct.unpack_from("<i", buffer)[0], ctypes.string_at(ctypes.byref(buffer, 4), size.value - 4)
    words = said[said.find(b"\0"):].lstrip(b"\0").split(b"\0", count)[:count]       # before it, the path once more
    return b" ".join(words).decode(errors="replace") if any(words) else None


def processes(whole=None):
    """[(process, its parent, program, whole command)] for everything on this computer, or nothing if it can't be read.
    whole: says for (program, where it is) whether the whole command is needed. The others have only where they are."""
    buffer, found = ctypes.create_string_buffer(_longest()), []
    for number in _numbers():
        facts = _facts(number)
        if not facts:
            continue
        parent, name = facts
        path = path_of(number)
        said = _command(number, buffer) if whole is None or whole(name, path or "") else None
        found.append((number, parent, name, said or path or f"({name})"))
    return found


def living(number):
    """Whether it still runs. One that ended, but that its parent hasn't noticed yet, doesn't."""
    return _facts(number) is not None


def began(number):
    """When it was started: (seconds, microseconds). With its number, that's one process and no other. None when it's gone."""
    buffer = ctypes.create_string_buffer(MORE_SIZE)
    if LIBC.proc_pidinfo(number, MORE, ctypes.c_uint64(0), buffer, MORE_SIZE) != MORE_SIZE:
        return None
    return struct.unpack_from("<QQ", buffer, BEGAN_AT)


def this_start():
    """What macOS calls the time since it was last started. After a restart it's another one. None when it doesn't say."""
    said, size = ctypes.create_string_buffer(64), ctypes.c_size_t(64)
    try:
        failed = LIBC.sysctlbyname(b"kern.bootsessionuuid", said, ctypes.byref(size), None, ctypes.c_size_t(0))
    except AttributeError:      # it isn't a Mac
        return None
    return None if failed else said.value.decode(errors="replace") or None


def origin(number):
    """(its own mark, the mark of the process that started it), or None when it's gone. macOS never gives a mark twice until
    it's restarted, and the second one stays when the parent ends, though the parent's number then becomes 1."""
    buffer = ctypes.create_string_buffer(WHO_SIZE)
    if LIBC.proc_pidinfo(number, WHO, ctypes.c_uint64(0), buffer, WHO_SIZE) != WHO_SIZE:
        return None
    return struct.unpack_from("<QQ", buffer, WHO_AT)


def responsible_for(number):
    """The number of the app or background program that macOS holds responsible for this one. It stays when everything
    between them, or that app itself, has ended. None when macOS doesn't say."""
    try:
        found = LIBC.responsibility_get_pid_responsible_for_pid(ctypes.c_int(number))
    except AttributeError:      # Apple doesn't document it, so it may go away
        return None
    return found if found > 0 else None


class Family:
    """A process with everything it started, also what went into the background and so belongs to macOS now. Two things
    prove it: the mark of who started a program stays when that one ends, and so does who is responsible for it. The marks
    alone miss a program whose starter came and went between two looks."""

    def __init__(self, number, door=None):
        """door: the process that macOS started for this one alone, if there is one. It's responsible for all of them."""
        who = origin(number)
        self.marks = {who[0]} if who else set()
        self.door = door if door and responsible_for(door) == door else None

    def look(self):
        """The numbers of those that are there now, without the door and whoever asks."""
        there = {number: who for number in _numbers() if (who := origin(number))}
        before = None
        while before != len(self.marks):
            before = len(self.marks)
            self.marks |= {mark for mark, starter in there.values() if starter in self.marks}
        return {number for number, (mark, _) in there.items() if number not in (self.door, os.getpid()) and (
            mark in self.marks or self.door and responsible_for(number) == self.door) and living(number)}

    def leave(self):
        """Nothing to undo on a Mac. On Linux there is."""


def work_of(number):
    """The seconds of processor time it has used so far. None when macOS doesn't say."""
    buffer, base = ctypes.create_string_buffer(WORK_SIZE), (ctypes.c_uint32 * 2)()
    if LIBC.proc_pidinfo(number, WORK, ctypes.c_uint64(0), buffer, WORK_SIZE) != WORK_SIZE or LIBC.mach_timebase_info(base):
        return None
    return sum(struct.unpack_from("<QQ", buffer, WORK_AT)) * base[0] / base[1] / 1e9


def folder_of(number):
    """The folder a process works in, or None when macOS doesn't say, as for somebody else's."""
    buffer = ctypes.create_string_buffer(FOLDER_SIZE)
    if LIBC.proc_pidinfo(number, FOLDERS, ctypes.c_uint64(0), buffer, FOLDER_SIZE) != FOLDER_SIZE:
        return None
    return os.fsdecode(buffer.raw[FOLDER_AT:FOLDER_AT + 1024].split(b"\0")[0]) or None


if sys.platform == "linux":         # the same questions, answered by Linux. Those about Xcode stay a Mac's
    from linux_processes import (Family, began, facts as _facts, folder_of, living, numbers as _numbers,  # noqa: E402,F401,F811
                                 path_of, processes, work_of)
