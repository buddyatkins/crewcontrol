#!/usr/bin/env python3
"""Crew view: a live page showing what one project's crews are doing. Uses no AI.

    python3 crew_view/server.py <profile> <project folder> [--port 8378]
    python3 crew_view/server.py --demo

./crew-view starts this in the background and finds the profile and folder itself.
It answers only this Mac, and only reads. A click can open a chat or a workspace in
Orca, and nothing else. With --phone it also answers a phone that has the private link,
which can look and not click. --demo plays an invented project through a day. Exits 2 when
it can't start, 3 when only the port is the problem. See README.md here.
"""
from __future__ import annotations

import argparse
import hmac
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "scripts")]
import crewcontrol as cc  # noqa: E402
import roll_call  # noqa: E402
import snapshot  # noqa: E402
from crew_view import launch, mac, model, phone, sources  # noqa: E402

FILES = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"), "/dial.css": ("dial.css", "text/css"),
         "/icon.png": ("../faces/Builder.png", "image/png"),
         **{f"/{name}.js": (f"{name}.js", "text/javascript") for name in (
             "crew-lib", "theme", "robots", "inspectors", "now", "dial", "mac", "live",
             *(f"crew/{kind}" for kind in ("owner", "design", "plan", "manage", "build", "fresh", "review", "release",
                                            "watch")))}}
HEADERS = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
           "Referrer-Policy": "no-referrer",       # a phone's address holds its key
           "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                                      "img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'"}
PATIENCE = 15                   # seconds a picture waits for a slow source, at the start or after a gap
UNSEEN = 120                    # seconds without a page asking before the readings slow down
UNSEEN_GITHUB = 600             # GitHub gives an account 5,000 points an hour, and the bots need them too
REDRAW = 30                     # seconds. Time alone changes the picture: work turns quiet or stale
GAP = 120                       # seconds in which nothing happened here. The Mac slept, or this stood still
FACTS = {"ledger", "orca", "github"}        # what "stale" is worked out from
LOG_LIMIT = 200_000             # bytes. After that the log starts again
REFUSED = 15 * 60               # the first wait after "too many requests". It doubles each time, up to 16 times this
PLACES = ("/opt/homebrew/bin", "/usr/local/bin", str(Path.home() / ".local" / "bin"),
          *(str(apps / "Orca.app" / "Contents" / "Resources" / "bin")
            for apps in (Path("/Applications"), Path.home() / "Applications")))
SOMEONE = re.compile(rf"(?<![A-Za-z0-9.])(?:{re.escape(str(Path.home()))}(?![\w.-])|(?:/mnt/[a-z])?/(?:Users|home)/[^/\s\"'\\]+)")
SECRET = re.compile(r"\b(?:gh[a-z]_|github_pat_|lin_[a-z]+_|sk-|xox[a-z]-)[\w-]{8,}|(?<=Bearer )[\w.~+/-]{8,}")


def clean(text):
    """Without whose Mac this is, and without anything that looks like a key."""
    return SECRET.sub("(hidden)", SOMEONE.sub("~", text))


def cleaned(value):
    if isinstance(value, dict):
        return {key: cleaned(one) for key, one in value.items()}
    if isinstance(value, (list, tuple)):
        return [cleaned(one) for one in value]
    return clean(value) if isinstance(value, str) else value


def log(*words):
    """./crew-view gives its copies a file to write to. It must not grow for as long as the Mac is on."""
    if log.short:
        out = os.fstat(1)
        if stat.S_ISREG(out.st_mode) and out.st_size > LOG_LIMIT:
            os.ftruncate(1, 0)
            os.lseek(1, 0, os.SEEK_SET)
    print(*words, flush=True)


log.short = False


def plain(why):
    """An error, for someone who doesn't use these programs themselves."""
    if "gh auth login" in why:
        return f"GitHub isn't signed in on {cc.here()}"
    if "runtime_unavailable" in why or "runtime_timeout" in why:
        return "Orca isn't answering. Is it open?"
    if "doesn't know the project folder" in why:
        return "This app hasn't been added to Orca yet"
    if "Could not resolve to a Repository" in why:
        return f"This app isn't on GitHub yet, or {cc.here()}'s GitHub account can't see it"
    said = re.search(r'"message"\s*:\s*"([^"]+)', why)       # Orca reports its errors as data
    if said or "{" in why:
        why = why.partition(":")[0] + (f": {said[1]}" if said else "")
    return clean(why)


def find_programs():
    """A program started from an app, not from a terminal, doesn't have the folders orca and gh are in."""
    have = [place for place in os.environ.get("PATH", "/usr/bin:/bin:/usr/sbin:/sbin").split(os.pathsep) if place]
    os.environ["PATH"] = os.pathsep.join([*have, *(place for place in PLACES if place not in have)])


def stamp(path):
    try:
        found = Path(path).stat()
        return found.st_mtime_ns, found.st_size
    except (OSError, TypeError):
        return None


def alive(pid):
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


class Watcher:
    """Reads each source on its own timer and keeps the last good answer."""

    def __init__(self, profile, project, settings=None, local=None):
        """settings: the profile's file, to notice when it changes. local: the folder with the list of apps."""
        self.profile, self.project = profile, Path(project).resolve()
        self.settings, self.stamp = settings, stamp(settings)
        self.lock, self.readings, self.health, self.tried = threading.Lock(), {}, {}, set()
        self.look, self.started = threading.Condition(), time.monotonic()
        self.seen = time.time()         # when a page last asked
        self.epoch, self.ticks = 0, (time.time(), time.monotonic())     # epoch: goes up after every gap
        self.drawing, self.changed, self.drawn_at, self.broke = threading.Lock(), True, None, None
        self.pace = {}                  # source: seconds between readings when it was last read
        self.local, self.listed, self.alone = local, None, True
        self.copies, self.counted_at = 1, None
        self.refused, self.not_before = {}, {}
        self.memory, self.picture, self.places, self.version = {}, None, {}, 0
        self.meter = mac.Meter()        # beside the picture: a dial that moves is no reason to draw it again
        # name: (what people call it, seconds between readings, how to read it)
        self.jobs = {
            "ledger": ("the ledger", 3, lambda: sources.read_ledger(self.project / ".crewcontrol" / "ledger.jsonl")),
            "designs": ("the plans", 5, lambda: sources.read_designs(self.project)),
            "orca": ("Orca", 6, lambda: sources.read_orca(self.profile, self.project)),
            "github": ("GitHub", 120, lambda: sources.read_github(self.profile)),
            "linear": ("Linear", 45, self.read_linear),
            "spend": ("Codeburn", 300, snapshot.read_spend),
        }

    def read_linear(self):
        """The plans and the ledger say which team is this project's. Without tickets there's nothing to ask."""
        keys = [t["key"] for f in model.features_of(self.readings.get("designs") or [],
                                                    self.readings.get("ledger") or []).values() for t in f["tickets"]]
        return sources.read_linear(self.profile, {key.rsplit("-", 1)[0] for key in keys if sources.KEY.fullmatch(key)})

    def skipped(self):
        """What this project doesn't have, or this Mac needn't have. It isn't read, and isn't missing either."""
        have = {"github": self.profile.repository, "linear": self.profile.linear, "spend": shutil.which("codeburn")}
        return {name for name, value in have.items() if not value}

    def reload(self):
        """The profile changes while this runs: the last step of setting up an app is to un-pause it there."""
        now = stamp(self.settings)
        if now == self.stamp:
            return
        try:
            profile = cc.load_profile(self.settings)
        except cc.PolicyError as error:
            why = plain(str(error))
            with self.lock:
                self.health["the settings"] = {"ok": False, "at": int(time.time() * 1000), "why": why}
                self.changed = True
        else:
            with self.lock:
                self.profile, self.changed = profile, True
                self.health.pop("the settings", None)
        self.stamp = now

    def look_around(self):
        """Is this the only app, and how many copies of this are running? Both change while this runs."""
        if self.local is None:
            return
        listed = stamp(self.local / "projects.md")
        if listed != self.listed:
            try:
                alone = all(app.project.resolve() == self.project for app in launch.apps_in(self.local))
            except launch.LaunchError:
                alone = True
            with self.lock:
                self.changed |= alone != self.alone
                self.listed, self.alone = listed, alone
        if self.counted_at is None or time.monotonic() - self.counted_at > 60:
            self.counted_at = time.monotonic()
            self.copies = max(1, sum(path.stem != "demo" and alive(record["pid"])
                                     for path, record in launch.records_in(self.local / "crew-view").items()))

    def notice(self):
        """After a gap, everything known is old, but the clock went on. That must not look like stale work."""
        with self.look:
            before, self.ticks = self.ticks, (time.time(), time.monotonic())
            wall, ran = self.ticks[0] - before[0], self.ticks[1] - before[1]
            if ran > GAP or abs(wall - ran) > 30:
                self.start_afresh()

    def start_afresh(self):
        """Draw nothing until the facts are read again, or say they aren't."""
        with self.look:
            self.epoch += 1
            with self.lock:
                self.tried -= FACTS
                self.started, self.changed = time.monotonic(), True
            self.look.notify_all()

    def read(self, name):
        self.notice()
        if name == "ledger":
            if self.settings:
                self.reload()
            self.look_around()
        said, _, job = self.jobs[name]
        if name in self.skipped():
            with self.lock:
                self.changed |= name in self.readings or said in self.health
                self.readings.pop(name, None)
                self.health.pop(said, None)
            return self.draw()
        why, got, wait, epoch, began = None, None, 0, self.epoch, time.time()
        try:
            got = job()
        except snapshot.SourceError as error:
            why = plain(str(error))
            if isinstance(error, sources.TooMany):
                # Not connected isn't about how often it's asked, so that doesn't wait longer each time.
                again = 0 if "linear_" in str(error) else min(self.refused.get(name, 0), 4)
                wait = REFUSED * 2 ** again
                why += time.strftime(". The next try is at %H:%M", time.localtime(time.time() + wait))
        except Exception as error:      # one source being down must not stop the others
            why = f"The answer couldn't be understood ({type(error).__name__})"
        self.notice()
        with self.lock:
            if wait:
                self.refused[name], self.not_before[name] = self.refused.get(name, 0) + 1, time.time() + wait
            elif why is None:
                self.refused.pop(name, None)
            before = self.health.get(said, {})
            at = before.get("at")
            if why is None:
                self.changed |= name not in self.readings or got != self.readings[name] \
                    or getattr(got, "problem", None) != getattr(self.readings[name], "problem", None)
                # An answer from before a gap is as old as its question.
                self.readings[name], at = got, int((time.time() if epoch == self.epoch else began) * 1000)
            elif before.get("why") != why:
                log(time.strftime("%H:%M:%S"), f"Can't read {said}:", why)
            self.changed |= before.get("why", "") != why
            self.health[said] = {"ok": why is None, "at": at, "why": why}
            self.pace[name] = self.every(name)
            if epoch == self.epoch:
                self.tried.add(name)
        self.draw()

    def health_now(self, now, waiting):
        """The health, without trusting an answer that should have been replaced long ago."""
        health = dict(self.health)
        for name, (said, _, _) in self.jobs.items():
            known = health.get(said)
            if known and not known["ok"]:
                continue
            if name in waiting:
                health[said] = {"ok": False, "at": (known or {}).get("at"), "why": "It hasn't answered yet"}
            elif known and abs(now - known["at"] / 1000) > 3 * max(self.every(name), self.pace.get(name, 0)) + 45:
                health[said] = {**known, "ok": False, "why": "It hasn't answered for a while"}
        return health

    def draw(self):
        """One picture at a time, from the newest readings, without holding up the page that asks for one."""
        with self.drawing:
            with self.lock:
                now, ran = time.time(), time.monotonic()
                refused = {name for name, until in self.not_before.items() if until > now}
                waiting = set(self.jobs) - self.tried - self.skipped() - {"spend"} - refused
                if waiting and ran - self.started < PATIENCE:
                    return
                if not self.changed and self.drawn_at is not None and ran - self.drawn_at < REDRAW:
                    return
                self.changed, self.drawn_at = False, ran
                epoch, profile = self.epoch, self.profile
                readings = {**self.readings, "health": self.health_now(now, waiting), "alone": self.alone}
            midnight = time.mktime(time.localtime(now)[:3] + (0, 0, 0, 0, 0, -1))
            picture, places = model.build(readings, profile, int(now * 1000), int(midnight * 1000), self.memory)
            with self.lock:
                self.broke = None
                if epoch != self.epoch:     # the Mac slept meanwhile
                    self.changed = True
                elif picture != self.picture:
                    self.picture, self.places, self.version = picture, places, self.version + 1

    def read_safely(self, name):
        try:
            self.read(name)
        except Exception as error:      # say so on the page instead of going quiet
            why = type(error).__name__
            with self.lock:
                if self.broke == why:
                    return
                self.broke = why
                log("The picture couldn't be drawn:", why)
                if self.picture:
                    self.picture = {**self.picture, "down": [
                        {"source": "the readings", "since": int(time.time() * 1000), "why": why}]}
                    self.version += 1

    def watched(self):
        return time.time() - self.seen < UNSEEN

    def every(self, name):
        """Seconds between readings. With no page open, once a minute for what's on this Mac, and 5 or 10 for the
        rest. Copies for several apps share one GitHub account, so each asks less often."""
        every = self.jobs[name][1] * (self.copies if name == "github" else 1)
        if self.watched():
            return every
        return 60 if every < 10 else max(every, UNSEEN_GITHUB if name == "github" else 300)

    def due(self, name, read_at):
        return max(read_at + self.every(name), self.not_before.get(name, 0))

    def rest(self, name, epoch=None):
        """Wait until it's time to read this again. A gap makes the facts due at once."""
        read_at, ran, epoch = time.time(), time.monotonic(), self.epoch if epoch is None else epoch
        with self.look:
            while True:
                now = time.time()
                since = min(read_at, now - (time.monotonic() - ran))        # the clock may have been put back
                due = self.not_before.get(name, 0) if name in FACTS and epoch != self.epoch else self.due(name, since)
                if due <= now:
                    return
                self.look.wait(min(due - now, 30))      # in short stretches, because these stand still while the Mac sleeps

    def run(self):
        self.meter.run()

        def loop(name):
            while True:
                epoch = self.epoch
                self.read_safely(name)
                self.rest(name, epoch)

        first = [threading.Thread(target=self.read_safely, args=(name,)) for name in ("ledger", "designs")]
        for thread in first:
            thread.start()
        for thread in first:
            thread.join()
        for name in self.jobs:
            threading.Thread(target=loop, args=(name,), daemon=True).start()

    def state(self):
        with self.look:
            back, self.seen = not self.watched(), time.time()
        self.notice()
        if back:        # someone looks again: whatever is late is read at once
            self.start_afresh()
        with self.lock:
            return {"version": self.version, "now": int(time.time() * 1000), "picture": self.picture,
                    "mac": self.meter.now()}

    # ------------------------------------------------------------ the only thing a click can do

    def open(self, what, name):
        """Open a crew's chat, a ticket's builder, or the chat a card was asked in. Returns an error or None.

        The browser sends only a kind and a name, and both must be ones the page already shows."""
        with self.lock:
            picture, places = self.picture or {}, self.places
        if what == "crew" and name in model.BOTS:
            return open_chat(model.BOTS[name])
        if what == "builder" and any(t["id"] == name for t in picture.get("live", ())):
            if name in places:
                return tell_orca("worktree", "activate", "--worktree", f"id:{places[name]}")
            return open_chat("Builder", name)
        if what == "reviewer" and any(t["id"] == name for t in picture.get("live", ())):
            return open_chat("Reviewer", name)
        if what == "card":
            asked = next((d for d in picture.get("decisions", ()) if d["id"] == name), None)
            if asked:
                return open_chat(model.BOTS[asked["by"]], asked["title"], asked["ticket"], chat=asked.get("chat"))
        if what == "stale":
            late = next((s for s in picture.get("stale", ()) if s["id"] == name), None)
            if late and late.get("holder") in model.BOTS:
                return open_chat(model.BOTS[late["holder"]], *reversed(name.split("/")))       # idea/ticket
            if late:
                return "That one waits for you" if late.get("holder") == "you" else "Nobody has that one now"
        return "That isn't on the page any more"


def tell_orca(*command):
    try:
        done = subprocess.run(["orca", *command, "--json"], capture_output=True, text=True, timeout=20)
        answer = json.loads(done.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return "Orca didn't answer"
    if answer.get("ok"):
        return None
    error = answer.get("error") or {}
    if error.get("code") in ("runtime_unavailable", "runtime_timeout"):
        return plain(error["code"])
    return clean(str(error.get("message") or "Orca refused"))[:160]


def mentions(chat, word):
    said = " ".join(str(chat.get(k) or "") for k in ("title", "lastAsked", "lastSaid"))
    if sources.KEY.fullmatch(word):         # T-1 isn't T-12
        return bool(roll_call.names_ticket(said, word))
    return word.lower() in said.lower()


def pick_chat(chats, words):
    """The newest chat that mentions one of the words, or the bot's main chat, or its newest."""
    chats = sorted((c for c in chats if not c.get("closed")), key=lambda c: c.get("lastActivityAt") or 0, reverse=True)
    for word in filter(None, words):
        for chat in chats:
            if mentions(chat, word):
                return chat["id"]
    return next((c["id"] for c in chats if c.get("home")), chats[0]["id"] if chats else None)


def open_chat(bot, *words, chat=None):
    try:
        chats = snapshot.orca("bot", "chats", "--bot", bot).get("chats") or []
    except snapshot.SourceError as error:
        return plain(str(error))
    if not any(c.get("id") == chat and not c.get("closed") for c in chats):
        chat = pick_chat(chats, words)
    return tell_orca("bot", "chats", "open", chat, "--bot", bot, "--focus") if chat else f"{bot} has no open chat"


class Server(ThreadingHTTPServer):
    request_queue_size = 64     # a phone asks for all the page's files at once. The usual 5 made it wait

    def handle_error(self, request, address):
        log("A question from the page went wrong:", type(sys.exception()).__name__)


def handler(watcher, port, copy="", settings=None):
    """copy: ./crew-view's own mark for this copy, so it can tell it from another program on the port.
    settings: the phone's key and port, when watching from a phone is on."""
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        def handle(self):
            try:
                super().handle()
            except ConnectionError:     # the page was closed before its answer came
                pass

        def finish(self):
            try:
                super().finish()
            except ConnectionError:
                pass

        def answer(self, code, body, kind="application/json"):
            body = body if isinstance(body, bytes) else json.dumps(cleaned(body)).encode()
            self.send_response(code)
            for name, value in {**HEADERS, "Content-Type": f"{kind}; charset=utf-8",
                                "Content-Length": str(len(body)), "X-Crew-View": copy}.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.headers.get("Host") not in hosts:       # another site pointing its name at this Mac
                return self.answer(403, {"error": "Wrong address"})
            path = self.path.split("?")[0]
            if path == "/phone" and settings:       # has the key, so only this Mac gets it
                return self.answer(200, phone.page(settings), "text/html")
            return self.give(path)

        def give(self, path):
            if path == "/state":
                return self.answer(200, watcher.state())
            if path in FILES:
                name, kind = FILES[path]
                return self.answer(200, (HERE / "page" / name).read_bytes(), kind)
            return self.answer(404, {"error": "Not found"})

        def do_POST(self):
            if self.headers.get("Host") not in hosts or self.headers.get("Origin") not in {f"http://{h}" for h in hosts} \
                    or self.headers.get("Content-Type") != "application/json":
                return self.answer(403, {"error": "Only this page can do that"})
            if self.path != "/open":
                return self.answer(404, {"error": "Not found"})
            try:
                size = int(self.headers.get("Content-Length") or 0)
                asked = json.loads(self.rfile.read(size)) if 0 < size <= 1000 else None
                what, name = asked["what"], asked["name"]
            except (ValueError, KeyError, TypeError):
                return self.answer(400, {"error": "Not understood"})
            error = watcher.open(what, name) if isinstance(what, str) and isinstance(name, str) else "Not understood"
            return self.answer(409 if error else 200, {"error": error})

        def log_message(self, *args):
            pass

    return Handler


def phone_handler(watcher, settings):
    """For the whole network, so it gives nothing without the key, and a click does nothing at all."""
    key = settings["key"].encode()

    class PhoneHandler(handler(watcher, settings["port"])):
        timeout = 15        # a silent stranger doesn't keep a connection

        def do_GET(self):
            said, slash, rest = self.path.split("?")[0].removeprefix("/").partition("/")
            if not hmac.compare_digest(said.encode(errors="replace"), key) or not slash:
                return self.answer(404, {"error": "Not found"})
            return self.give("/" + rest)

        def do_POST(self):
            return self.answer(403, {"error": "Chats open on your Mac"})

    return PhoneHandler


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("profile", nargs="?", help="the project's profile (.toml)")
    parser.add_argument("project", nargs="?", type=Path, help="the project's main folder")
    parser.add_argument("--port", type=int, default=8378)
    parser.add_argument("--demo", nargs="?", const="play", metavar="MOMENT",
                        help="play an invented project instead, or stay at one moment of it, such as busy or try")
    parser.add_argument("--phone", type=Path, metavar="FILE", help="the key and port for watching from a phone")
    parser.add_argument("--copy", default="", help=argparse.SUPPRESS)       # ./crew-view recognises its copies by this
    parser.add_argument("--local", type=Path, default=HERE.parent / ".local",
                        help="where the list of apps is kept (default .local here)")
    args = parser.parse_args(argv)
    log.short = bool(args.copy)
    find_programs()
    if args.demo:
        from crew_view import sample
        try:
            watcher = sample.Demo(args.demo)
        except KeyError:
            parser.error(f"there's no moment called {args.demo}")
    else:
        if not args.profile or not args.project:
            parser.error("give a profile and a project folder, or --demo")
        try:
            watcher = Watcher(cc.load_profile(args.profile), args.project, args.profile, args.local)
        except cc.PolicyError as error:
            print(f"The profile can't be used: {error}", file=sys.stderr)
            return 2
        if not args.project.is_dir():
            print(f"There's no folder {args.project}", file=sys.stderr)
            return 2
    settings, port = phone.read(args.phone) if args.phone else None, args.port
    if args.phone and not settings:
        print("The settings for watching from a phone can't be read", file=sys.stderr)
        return 2
    try:
        server = Server(("127.0.0.1", port), handler(watcher, port, args.copy, settings))
        if settings:
            port = settings["port"]
            threading.Thread(target=Server(("0.0.0.0", port), phone_handler(watcher, settings)).serve_forever, daemon=True).start()
    except OSError as error:
        print(f"Port {port} can't be used ({error.strerror}). Try another with --port", file=sys.stderr)
        return 3
    watcher.run()
    print(f"Crew view is at http://127.0.0.1:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
