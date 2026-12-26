"""How busy this Mac is: its processor, memory and disk, now and over the last hour. It only reads."""
from __future__ import annotations

import ctypes
import re
import shutil
import subprocess
import threading
import time
from collections import deque
from pathlib import PurePosixPath

EVERY = 10                      # seconds between readings
KEEP = 60                       # minutes of history
FLAT_OUT, FOR = 95, 10 * 60     # percent, seconds. A shorter burst is what a processor is for
DISK_LOW = 20 * 10**9           # bytes free. Below this, builds and updates start to fail
GAP = 60                        # seconds without a reading: the Mac slept
DISK = "/System/Volumes/Data"
GIB = 2**30


class Memory(ctypes.Structure):
    """vm_statistics64, from the Mac's mach/vm_statistics.h."""
    _fields_ = [(name, kind) for kind, names in (
        (ctypes.c_uint32, "free active inactive wired"),
        (ctypes.c_uint64, "zeroed reactivated pageins pageouts faults copied lookups hits purges"),
        (ctypes.c_uint32, "purgeable speculative"),
        (ctypes.c_uint64, "decompressed compressed swapins swapouts"),
        (ctypes.c_uint32, "compressor throttled files apps"),
        (ctypes.c_uint64, "in_compressor")) for name in names.split()]


class Mac:
    """The Mac's own counters, read without starting a program."""

    def __init__(self):
        self.c = ctypes.CDLL(None)
        self.c.mach_host_self.restype = ctypes.c_uint32
        self.host = self.c.mach_host_self()
        self.total, self.page = self.number("hw.memsize", ctypes.c_uint64), self.number("hw.pagesize", ctypes.c_uint64)

    def number(self, name, kind=ctypes.c_int32):
        value = kind()
        size = ctypes.c_size_t(ctypes.sizeof(value))
        if self.c.sysctlbyname(name.encode(), ctypes.byref(value), ctypes.byref(size), None, ctypes.c_size_t(0)):
            raise OSError(name)
        return value.value

    def ask(self, call, flavor, into):
        count = ctypes.c_uint32(ctypes.sizeof(into) // 4)
        if call(ctypes.c_uint32(self.host), flavor, ctypes.byref(into), ctypes.byref(count)):
            raise OSError("The Mac didn't answer")
        return into

    def ticks(self):
        """(busy, all) since the Mac started. The order is user, system, idle, nice."""
        got = list(self.ask(self.c.host_statistics, 3, (ctypes.c_uint32 * 4)()))
        return sum(got) - got[2], sum(got)

    def memory(self):
        """(used, all) in bytes, counted as Activity Monitor does: without files that are only kept at hand."""
        got = self.ask(self.c.host_statistics64, 4, Memory())
        return max(0, got.apps - got.purgeable + got.wired + got.compressor) * self.page, self.total

    def pressed(self):
        """The Mac's own word that memory runs short. A full memory alone is normal."""
        return self.number("kern.memorystatus_vm_pressure_level") >= 2

    def disk(self):
        """(used, free, all) in bytes."""
        got = shutil.disk_usage(DISK)
        return got.total - got.free, got.free, got.total


def app_of(path):
    """What people call the program: the app it belongs to, or its own name. Never the folder."""
    app = re.search(r"/([^/]+)\.app/", path)
    name = app[1] if app else PurePosixPath(path).name.lstrip("-")
    return "a virtual machine" if "VirtualMachine" in name else name[:30]


def biggest(column):
    """The app that uses most of the memory (rss) or the processor (%cpu), with all its helpers."""
    try:
        said = subprocess.run(["ps", "-Axo", f"{column}=,comm="], capture_output=True, text=True, errors="replace",
                              timeout=10, env={"LC_ALL": "C", "PATH": "/bin:/usr/bin"}).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    sums = {}
    for line in said.splitlines():
        amount, _, path = line.strip().partition(" ")
        try:
            name = app_of(path.strip())
            sums[name] = sums.get(name, 0) + float(amount)
        except ValueError:
            continue
    return max(sums, key=sums.get) if sums else None


def told(use, memory, disk, past, short):
    """What the page gets. use: percent of each. short: {which: the app that uses most, or None}."""
    words = {"cpu": "The processor is flat out", "memory": "Short of memory", "disk": "The disk is almost full"}
    says = {"cpu": f"{use['cpu']}%", "memory": f"{memory[0] / GIB:.0f} of {memory[1] / GIB:.0f} GB",
            "disk": f"{disk[1] / 10**9:.0f} GB free"}
    return {**{name: {"use": use[name], "says": says[name], "short": name in short} for name in words},
            "past": past, "warn": [words[name] + (f". {short[name][0].upper()}{short[name][1:]} uses the most" if short[name] else "")
                                   for name in words if name in short]}


class Meter:
    def __init__(self, mac=Mac, biggest=biggest):
        self.make, self.mac, self.biggest = mac, None, biggest
        self.before, self.read_at = None, None
        self.recent, self.minutes, self.last = deque(), {}, None

    def read(self, now=None):
        now = time.time() if now is None else now
        self.mac = self.mac or self.make()
        ticks, before = self.mac.ticks(), self.before
        slept = self.read_at is None or not 0 <= now - self.read_at <= GAP
        self.before, self.read_at = ticks, now
        if slept:
            self.recent.clear()
        if before is None or slept:     # how busy it is can only be told from two readings
            return
        ran = (ticks[1] - before[1]) % 2**32
        cpu = min(100, 100 * ((ticks[0] - before[0]) % 2**32) / ran) if ran else 0
        memory, disk = self.mac.memory(), self.mac.disk()
        use = [cpu, 100 * memory[0] / memory[1], 100 * disk[0] / disk[2]]

        self.recent.append((now, cpu))
        while now - self.recent[0][0] > FOR:
            self.recent.popleft()
        minute = int(now // 60)
        self.minutes.setdefault(minute, []).append(use)
        self.minutes = {at: got for at, got in self.minutes.items() if minute - KEEP < at <= minute}
        past = [[at * 60_000, *(round(sum(one) / len(got)) for one in zip(*got))] for at, got in sorted(self.minutes.items())]

        short = {}
        if now - self.recent[0][0] > FOR - 2 * EVERY and sum(c for _, c in self.recent) / len(self.recent) >= FLAT_OUT:
            short["cpu"] = self.biggest("%cpu")
        if self.mac.pressed():
            short["memory"] = self.biggest("rss")
        if disk[1] < DISK_LOW:
            short["disk"] = None
        self.last = told(dict(zip(("cpu", "memory", "disk"), map(round, use))), memory, disk, past, short)

    def now(self):
        """The newest reading, or None when there is none to trust."""
        return self.last if self.read_at and abs(time.time() - self.read_at) <= GAP else None

    def run(self):
        def loop():
            while True:
                try:
                    self.read()
                except Exception:       # the page works without it, and then shows no dials
                    self.last = None
                time.sleep(EVERY)
        threading.Thread(target=loop, daemon=True).start()
