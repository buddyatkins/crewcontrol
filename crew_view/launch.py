#!/usr/bin/env python3
"""Show the crew at work on a live page. Uses no AI.

    ./crew-view            start the page for your app, or say where it already is
    ./crew-view "<app>"    the same, when there's more than one app. Part of the name is enough
    ./crew-view status     which pages are running
    ./crew-view stop       stop them all, or one: ./crew-view stop "<app>"
    ./crew-view demo       an invented crew, playing a day in a loop
    ./crew-view phone      watch from your iPhone too, or one app: ./crew-view phone "<app>"
    ./crew-view phone off  only this Mac again. The link on the iPhone stops working for good

The page runs in the background until you stop it or the Mac restarts. It answers only
this Mac, and with "phone" also whoever has the private link. --open opens it in the browser, --json prints the same facts for an agent.
Exits 0 when it's done, 1 when there's nothing to show yet or you have to choose, 2 when
something is wrong.
"""

import argparse
import hashlib
import http.client
import json
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import time
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path

if sys.platform == "win32":
    print("CrewControl can't run in Windows itself: open it in Ubuntu, inside Windows (WSL), as SETUP.md says.", file=sys.stderr)
    sys.exit(2)
import fcntl  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import crewcontrol as cc  # noqa: E402
import this_computer  # noqa: E402
from crew_view import phone  # noqa: E402

SERVER = ROOT / "crew_view" / "server.py"
FIRST_PORT, PORTS = 8378, 100       # the first one to try, and how many after it
START_SECONDS, STOP_SECONDS = 20, 5
PORT_TAKEN = 3                      # server.py's exit code for it
COMMANDS = ("start", "stop", "status", "demo", "phone")
DEMO = "the demo"
KEEP = "ORCA_USER_DATA_PATH"        # says where Orca is. The rest is about the chat that ran this


class LaunchError(Exception):
    """What went wrong, in plain words."""

    def __init__(self, say, code=2, **facts):
        super().__init__(say)
        self.code, self.facts = code, facts


@dataclass
class App:
    name: str
    project: Path | None = None
    profile: Path | None = None
    problem: str | None = None

    @property
    def key(self):
        """The name of its files in .local/crew-view/."""
        slug = "-".join(re.findall(r"[a-z0-9]+", self.name.lower()))[:40] or "app"
        return f"{slug}-{hashlib.sha256(str(self.project).encode()).hexdigest()[:8]}"


# ---------------------------------------------------------------- the apps on this computer


def app_of(name, facts):
    """An app from its facts file. The project's folder is the one that holds .crewcontrol/."""
    app = App(name, facts.parent.parent)
    try:
        text = facts.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        app.problem = f"{facts} isn't there or can't be read. Correct the path in .local/projects.md, or remove the row"
        return app
    found = re.search(r"^- Profile: `?(.+?)`?\s*$", text, re.MULTILINE)
    if not found:
        app.problem = f'{facts} has no line "- Profile: <path>"'
        return app
    app.profile = Path(found[1]).expanduser()
    try:
        cc.load_profile(app.profile)
    except cc.PolicyError as error:
        app.problem = f"{app.profile}: {error}"
    return app


def apps_in(local):
    """The rows of projects.md, as new_project.py writes them."""
    try:
        lines = (local / "projects.md").read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError):
        raise LaunchError(f"{local / 'projects.md'} can't be read") from None
    apps = []
    for row in [line for line in lines if line.startswith("|")][2:]:    # after the heading and the line under it
        cells = [cell.strip().replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", row.strip())[1:-1]]
        if not cells or not cells[-1]:
            continue
        link = re.fullmatch(r"\[.*\]\((.+)\)", cells[-1])
        apps.append(app_of(cells[0], Path((link[1] if link else cells[-1]).strip("`")).expanduser()))
    return apps


def matching(names, wanted):
    """The places of the names that fit: exactly, or else containing it."""
    exact = [n for n, name in enumerate(names) if name.casefold() == wanted.casefold()]
    return exact or [n for n, name in enumerate(names) if wanted.casefold() in name.casefold()]


def choose(apps, wanted):
    if not apps:
        raise LaunchError(f"There are no apps yet{elsewhere()}. Once the Product Owner has set up your first app, this shows "
                          "its crew.\nTo see an invented crew at work: ./crew-view demo", 1, apps=[])
    fits = matching([app.name for app in apps], wanted) if wanted else range(len(apps))
    if len(fits) == 1:
        app = apps[fits[0]]
        if app.problem:
            raise LaunchError(f"{app.name} can't be shown, because of a mistake in its settings.\n{app.problem}")
        return app
    say = "Which app?" if fits else f'There\'s no app called "{wanted}". These are there:'
    names = [apps[n].name for n in fits or range(len(apps))]
    raise LaunchError("\n".join([say, *(f'  ./crew-view "{name}"' for name in names)]), 1, apps=names)


def elsewhere():
    """A git worktree is a temporary copy. The list of apps is in the main folder."""
    link = ROOT / ".git"
    if link.is_file():
        main, found, _ = link.read_text(encoding="utf-8").strip().removeprefix("gitdir: ").partition("/.git/worktrees/")
        if found:
            return f" in this temporary copy of CrewControl. The main one is {main}"
    return ""


# ---------------------------------------------------------------- the copies that are running


def fingerprint():
    """Changes when the code does. A copy that's running still has the old code."""
    found = hashlib.sha256()
    files = [ROOT / "crewcontrol.py", *(ROOT / "scripts").glob("*.py"), *(ROOT / "crew_view").rglob("*")]
    for path in sorted(files):
        if path.is_file() and path.suffix in (".py", ".js", ".css", ".html"):
            found.update(f"{path.relative_to(ROOT)}\0".encode() + path.read_bytes() + b"\0")
    return found.hexdigest()


@contextmanager
def one_at_a_time(folder):
    """Two agents may run this at the same moment."""
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def records_in(folder):
    """What's written down about each copy: {file: record}. A damaged one counts as gone."""
    found = {}
    for path in sorted(folder.glob("*.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            if type(record["pid"]) is int and record["pid"] > 1 and type(record["port"]) is int \
                    and re.fullmatch(r"[0-9a-f]{16}", record["copy"]) and isinstance(record["app"], str):
                found[path] = record
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return found


def command_of(pid):
    """The command a process was started with, or "" when it's gone. Linux keeps it in a file, and may have no ps."""
    if cc.on_a_mac():
        said = subprocess.run(["/bin/ps", "-ww", "-o", "command=", "-p", str(pid)], capture_output=True).stdout
    else:
        try:
            said = Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ")
        except OSError:
            return ""
    return said.decode(errors="replace").strip()


def is_ours(record):
    """Is that process still the copy we started? Numbers are used again, so its command must carry our mark."""
    command = command_of(record["pid"])
    return "server.py" in command and command.endswith(f" --copy {record['copy']}")


def answers(record, seconds=3):
    """Does our copy, and not another program, answer on its port?"""
    connection = http.client.HTTPConnection("127.0.0.1", record["port"], timeout=seconds)
    try:
        connection.request("GET", "/")
        answer = connection.getresponse()
        return answer.status == 200 and answer.getheader("X-Crew-View") == record["copy"]
    except (OSError, http.client.HTTPException):
        return False
    finally:
        connection.close()


def end(record):
    """Stop a copy, and only ever that. False when it won't."""
    for how in (signal.SIGTERM, signal.SIGKILL):
        if not is_ours(record):
            return True
        with suppress(ProcessLookupError):
            os.kill(record["pid"], how)
        until = time.monotonic() + STOP_SECONDS
        while time.monotonic() < until:
            if not is_ours(record):
                wait_for_port(record, until)
                return True
            time.sleep(0.05)
    return False


def wait_for_port(record, until):
    """On Linux a process loses its command a moment before its ports. A new copy would find them taken, and move on."""
    for port in filter(None, (record["port"], record.get("phone"))):
        while in_use(port) and time.monotonic() < until:
            time.sleep(0.02)


def in_use(port):
    """Binding isn't enough to know: a program that listens on every address doesn't get in the way of that."""
    with socket.socket() as probe:
        probe.settimeout(1)
        try:
            probe.connect(("127.0.0.1", port))
        except ConnectionRefusedError:
            return False
        except OSError:
            return True
    return True


def environment():
    return {key: value for key, value in os.environ.items()
            if key == KEEP or not key.startswith(("ORCA_", "CLAUDE"))}


def phone_port(path, first):
    """The port in the phone's link. It stays the same while it can, because an icon on the phone has it."""
    settings = phone.read(path)
    if not settings:
        return None
    for port in (settings["port"], *range(first + PORTS, min(first + 2 * PORTS, 65536))):
        if port and not in_use(port):
            if port != settings["port"]:
                phone.write(path, port, settings["key"])
            return port
    raise LaunchError("There's no free port for the iPhone. Try another with --port")


def launch(path, name, target, ports, first):
    """Start a copy on the first port that works, detached from this terminal. Returns its record."""
    log = path.with_suffix(".log")
    for port in ports:
        if in_use(port):
            continue
        for_phone = phone_port(path.with_suffix(".phone"), first)
        record = {"app": name, "port": port, "copy": secrets.token_hex(8), "target": target, "log": str(log),
                  "code": fingerprint(), "phone": for_phone}
        with log.open("wb") as out:
            child = subprocess.Popen([sys.executable, str(SERVER), *target, "--local", str(path.parent.parent), "--port", str(port),
                                      *(["--phone", str(path.with_suffix(".phone"))] if for_phone else []), "--copy", record["copy"]],
                                     stdin=subprocess.DEVNULL, stdout=out, stderr=out, cwd="/", env=environment(),
                                     start_new_session=True)
        record["pid"] = child.pid
        path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")      # before waiting, so it's never lost
        until = time.monotonic() + START_SECONDS
        while child.poll() is None and time.monotonic() < until:
            if answers(record, 1):
                return record
            time.sleep(0.05)
        code = child.poll()
        if code is None:
            child.kill()
            child.wait()
        path.unlink()
        if code != PORT_TAKEN:
            said = log.read_text(encoding="utf-8", errors="replace").strip().splitlines()
            raise LaunchError(f"The page for {name} didn't start. "
                              f"{said[-1].rpartition('error: ')[2] if said else 'It gave no reason'}")
    raise LaunchError(f"The page for {name} didn't start: no free port from {ports[0]} on. Try another with --port")


# ---------------------------------------------------------------- the commands


def show(record, state=None):
    facts = {"app": record["app"], "url": f"http://127.0.0.1:{record['port']}", "pid": record["pid"], "log": record["log"]}
    if record.get("phone"):         # not the link itself, which would end up in chats
        facts["phone"] = f"{facts['url']}/phone"
    return facts | ({"state": state} if state else {})


def start(folder, name, key, target, first):
    """The page for one app: the one that's running, or a new one."""
    path = folder / f"{key}.json"
    record, state = records_in(folder).get(path), "started"
    settings = phone.read(path.with_suffix(".phone")) or {}
    ports = list(range(first, min(first + PORTS, 65536)))
    if record and is_ours(record):
        if record.get("target") == target and record.get("code") == fingerprint() \
                and record.get("phone") == settings.get("port") and answers(record):
            return show(record, "running")
        if not end(record):
            raise LaunchError(f"An older copy of the page for {name} won't stop (process {record['pid']})")
        state, ports = "restarted", [record["port"], *ports]        # the same port, so an open page finds it again
    return show(launch(path, name, target, ports, first), state)


def open_in_browser(url):
    """False when no browser could be asked. Inside Windows, that's the browser of Windows."""
    quiet = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if cc.on_a_mac():
        with suppress(OSError):
            subprocess.run(["open", url], **quiet)
        return True
    if not this_computer.in_wsl():
        return False
    for program in ("wslview", shutil.which("explorer.exe") or "/mnt/c/Windows/explorer.exe"):
        with suppress(OSError, subprocess.TimeoutExpired):
            done = subprocess.run([program, url], timeout=15, **quiet)
            if done.returncode == 0 or program != "wslview":        # explorer.exe never says 0, also when it worked
                return True
    return False


def say_started(page):
    lines = [f"Crew view for {page['app']} is at {page['url']}"]
    lines += {"started": [], "running": ["It was running already."],
              "restarted": ["It was started again."]}[page["state"]]
    if "phone" in page:
        lines += [f"Your iPhone can watch too. The code to scan is at {page['phone']}",
                  "Only this Mac again: ./crew-view phone off"]
    return "\n".join([*lines, "Stop it with: ./crew-view stop"])


def phone_off(folder, wanted, apps, first):
    """Forget the link, and start the pages that had it again without it."""
    records = {path: record for path, record in records_in(folder).items() if is_ours(record)}
    names = {app.key: app.name for app in apps} | {"demo": DEMO} | {path.stem: one["app"] for path, one in records.items()}
    paths = sorted(folder.glob("*.phone"))
    if wanted:
        paths = [paths[n] for n in matching([names.get(path.stem, path.stem) for path in paths], wanted)]
    for path in paths:
        path.unlink()
        if record := records.get(path.with_suffix(".json")):
            start(folder, record["app"], path.stem, record["target"], first)
    off = [names.get(path.stem, path.stem) for path in paths]
    return {"ok": True, "off": off, "say": f"Only this Mac can watch now: {', '.join(off)}. The link on the iPhone has stopped "
            "working." if off else "Watching from an iPhone was off already"}


def status(folder, apps):
    pages, code = [], fingerprint()
    for record in records_in(folder).values():
        if is_ours(record):
            pages.append(show(record, "not answering" if not answers(record) else
                              "running" if record.get("code") == code else "older version"))
    notes = {"running": "", "older version": " (an older version. Run ./crew-view again)",
             "not answering": " (doesn't answer. Run ./crew-view again)"}
    lines = [f"{page['app']}: {page['url']}{notes[page['state']]}" for page in pages]
    return {"ok": True, "say": "\n".join(lines) or "No page is running. Start it with: ./crew-view", "pages": pages,
            "apps": [app.name for app in apps]}


def stop(folder, wanted, apps):
    records = {path: record for path, record in records_in(folder).items() if is_ours(record)}
    paths = list(records)
    if wanted:
        running = [record["app"] for record in records.values()]
        fits = matching(running, wanted)
        if any(app.name.casefold() == wanted.casefold() for app in apps):       # that app, not one with a longer name
            fits = [n for n in fits if running[n].casefold() == wanted.casefold()]
        if len(fits) > 1:
            names = [records[paths[n]]["app"] for n in fits]
            raise LaunchError("\n".join(["Which one?", *(f'  ./crew-view stop "{name}"' for name in names)]), 1, apps=names)
        paths = [paths[n] for n in fits]
    for path in paths:
        if not end(records[path]):
            raise LaunchError(f"The page for {records[path]['app']} won't stop (process {records[path]['pid']})")
    for path in folder.glob("*.json"):      # what's left behind by copies that are gone
        if path in paths or path not in records:
            path.unlink()
    names = [records[path]["app"] for path in paths]
    nothing = f'No page is running for "{wanted}"' if wanted else "No page was running"
    return {"ok": True, "say": f"Stopped: {', '.join(names)}" if names else nothing, "stopped": names}


def run(args):
    local = args.local.expanduser().resolve()
    folder = local / "crew-view"
    command, rest = (args.words[0], args.words[1:]) if args.words and args.words[0] in COMMANDS else ("start", args.words)
    wanted = " ".join(rest).strip()
    if command == "status":
        return status(folder, apps_in(local))
    if command == "stop":
        if not folder.is_dir():
            return {"ok": True, "say": "No page was running", "stopped": []}
        apps = []
        with suppress(LaunchError):
            apps = apps_in(local)
        with one_at_a_time(folder):
            return stop(folder, wanted, apps)
    for_phone = command == "phone"
    if for_phone and rest[:1] != ["off"] and not cc.on_a_mac():
        raise LaunchError("Watching from an iPhone only works when the crew runs on a Mac.")
    if for_phone and rest[:1] == ["off"]:
        apps = []
        with suppress(LaunchError):
            apps = apps_in(local)
        with one_at_a_time(folder):
            return phone_off(folder, " ".join(rest[1:]).strip(), apps, args.port)
    if for_phone and rest[:1] == ["demo"]:
        command, wanted = "demo", " ".join(rest[1:]).strip()
    if command == "demo":
        name, key, target = DEMO, "demo", ["--demo", wanted or "play"]
    else:
        app = choose(apps_in(local), wanted)
        if not app.project.is_dir():
            raise LaunchError(f"{app.name} can't be shown: there's no folder {app.project}")
        name, key, target = app.name, app.key, [str(app.profile), str(app.project)]
    with one_at_a_time(folder):
        settings = folder / f"{key}.phone"
        if for_phone and not phone.read(settings):
            phone.write(settings, 0)        # the port is chosen when it starts
        page = start(folder, name, key, target, args.port)
    say = say_started(page)
    if args.open and not open_in_browser(page["phone"] if for_phone else page["url"]):
        say += "\nNo browser could be opened from here. Open that address in your browser yourself."
    return {"ok": True, "say": say, **page}


def port(text):
    number = int(text)
    if not 1024 <= number <= 65535:
        raise ValueError
    return number


def main(argv=None):
    parser = argparse.ArgumentParser(prog="./crew-view", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("words", nargs="*", metavar="app or command", help='an app\'s name, or status, stop, demo, phone. For an app '
                        'with one of those names: ./crew-view start "<app>"')
    parser.add_argument("--open", action="store_true", help="open the page in the browser")
    parser.add_argument("--json", action="store_true", help="print the facts for an agent")
    parser.add_argument("--port", type=port, default=FIRST_PORT, help=f"the first port to try (default {FIRST_PORT})")
    parser.add_argument("--local", type=Path, default=ROOT / ".local",
                        help="where the list of apps is kept (default .local here)")
    args = parser.parse_intermixed_args(argv)
    code = 0
    try:
        facts = run(args)
    except LaunchError as error:
        facts, code = {"ok": False, "say": str(error), **error.facts}, error.code
    except (OSError, subprocess.SubprocessError) as error:
        facts, code = {"ok": False, "say": f"Crew view couldn't do that: {error}"}, 2
    if args.json:
        print(json.dumps(facts, indent=2, ensure_ascii=False))
    else:
        print(facts["say"], file=sys.stderr if code == 2 else sys.stdout)
    return code


if __name__ == "__main__":
    sys.exit(main())
