#!/usr/bin/env python3
"""The owner's part of the test of Xcode: allow the crew's helper and its folder for 24 hours (D-081).

    python3 xcode_turn/approve.py <settings.toml>

The owner runs this in a terminal of their own. It asks for the Mac's password once. macOS asks for it, not
this script, which never sees it. The password is used for exactly these two commands:

    sudo xcrun mcp-server allow-folder <the fixed copy> --for-24-hours
    sudo xcrun mcp-server approve <the helper's request> --for-24-hours

Then it checks, without the password, that the approval also holds after Apple's service was restarted.
Both permissions end by themselves after 24 hours.
"""

import json
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_helper  # noqa: E402
from helper_client import Helper, HelperError, SeatTaken  # noqa: E402

SERVER = ["/usr/bin/xcrun", "mcp-server"]
SUDO = ["/usr/bin/sudo"]
TRIES = 5               # Apple's service refuses a request that nobody answers for about a minute
ANSWER = 50             # seconds
ASKED = 60              # seconds it gets to say how it is
XCODE = "/Applications/Xcode.app/Contents/MacOS/Xcode"


class Stopped(Exception):
    """What the owner reads when it can't go on."""


def server(*command, sudo=False, seconds=None):
    done = subprocess.run([*(SUDO if sudo else []), *SERVER, *command], stdout=subprocess.PIPE, text=True, timeout=seconds)
    return done.returncode, done.stdout


def status():
    try:
        code, said = server("status", "--format", "json", seconds=ASKED)
    except subprocess.TimeoutExpired:
        raise Stopped(f"Apple's service didn't say how it is within {ASKED} seconds.") from None
    try:
        return json.loads(said)
    except ValueError:
        raise Stopped(f"Apple's service didn't say how it is (exit code {code}).") from None


def entries(data, under=""):
    """Every thing in a list or with an id in Apple's answer, with the names it is found under. The answer's
    exact shape isn't documented, so nothing that looks like a permission is left out."""
    if isinstance(data, dict):
        if "id" in data:
            yield under, data
            return
        for name, value in data.items():
            yield from entries(value, f"{under}/{name}".lower())
    elif isinstance(data, list):
        yield from ((under, value) for value in data)


def paths(entry):
    """Every path an entry names."""
    if isinstance(entry, dict):
        return set().union(*map(paths, entry.values()))
    if isinstance(entry, list):
        return set().union(*map(paths, entry))
    if isinstance(entry, str) and entry.startswith(("/", "file:")):
        path = unquote(entry.removeprefix("file://"))
        return {path.rstrip("/") or "/"}        # a folder may be written with a slash at the end
    return set()


def is_request(under):
    return "pending" in under or "request" in under


def requests(data):
    return [entry for under, entry in entries(data) if is_request(under)]


def strangers(data, copy):
    """Permissions for anything but exactly the helper and exactly its folder."""
    return [entry for under, entry in entries(data) if "permission" in under and not is_request(under)
            and paths(entry) not in ({str(copy.helper)}, {str(copy.copy)})]


def everyone_allowed(data):
    """Apple's switch that lets every program in without a question."""
    if isinstance(data, dict):
        return any(("alwaysallowall" in name.lower() and value is not False) or everyone_allowed(value)
                   for name, value in data.items())
    return isinstance(data, list) and any(map(everyone_allowed, data))


def check_permissions(copy, now):
    data = status()
    if everyone_allowed(data):
        raise Stopped(f"Every program is allowed to use Xcode {now}. Tell the crew before you go on.")
    if strangers(data, copy):
        raise Stopped(f"Something else than the crew's helper is allowed to use Xcode {now}. Tell the crew before you "
                      f"go on: {json.dumps(strangers(data, copy))}")


def check_files(copy):
    """Right before each use of the password: what gets allowed is really there, and leads nowhere else."""
    for path in (copy.helper, copy.copy, copy.project_path, copy.settings_path):
        if not path.exists() or path.is_symlink() or path.resolve() != path:
            raise Stopped(f"{path} isn't there, or leads somewhere else.")
    if copy.settings_path.read_bytes() != copy.settings.encode():
        raise Stopped("The crew's copy of the app doesn't have its own settings.")


def xcode_is_open():
    done = subprocess.run(["/bin/ps", "-Axo", "comm="], capture_output=True, text=True)
    return XCODE in done.stdout.splitlines()


def approve(helper, copy):
    """Connect, and let the owner's password answer Apple's question about exactly this helper."""
    for _ in range(TRIES):
        helper.send("connect")
        end = time.monotonic() + ANSWER
        while time.monotonic() < end:
            try:
                helper.wait(1)
                return
            except HelperError as error:
                if not str(error).startswith("no answer within"):
                    break       # refused, or the connection ended
            waiting = requests(status())
            if waiting:
                if len(waiting) > 1 or paths(waiting[0]) != {str(copy.helper)} \
                        or not isinstance(waiting[0].get("id"), str):
                    raise Stopped("Something else than the crew's helper is asking for Xcode, so nothing was allowed: "
                                  + json.dumps(waiting))
                check_files(copy)
                print("2. Apple's question came. Allowing the helper for 24 hours.", flush=True)
                if server("approve", waiting[0]["id"], "--for-24-hours", sudo=True)[0]:
                    raise Stopped("The helper wasn't allowed. Was the password right?")
                try:
                    helper.wait(10)
                    return
                except HelperError:
                    break       # allowed, but this connection was given up. The next one gets through
        helper.ask("disconnect")
    raise Stopped("Apple's service never let the helper in.")


def check(copy):
    """The helper gets in and opens the project, with nobody there to answer a question."""
    helper = Helper(copy.helper)
    try:
        helper.ask("connect", ANSWER)
        helper.ask("open", 120)
        helper.tool("XcodeCloseWorkspace")
    finally:
        helper.close()


def main(argv=None):
    arguments = sys.argv[1:] if argv is None else argv
    if len(arguments) != 1:
        print(__doc__)
        return 2
    helper = None
    try:
        copy = build_helper.load(arguments[0])
        if not sys.stdin.isatty():
            raise Stopped("Run this in a terminal, because macOS asks for your password there.")
        check_files(copy)
        if copy.helper.read_bytes() != build_helper.compiled(copy):
            raise Stopped("The helper isn't the version that belongs to these files.")
        if xcode_is_open():
            raise Stopped("Xcode is open. Close it with Cmd-Q, then run this again.")
        check_permissions(copy, "already")
        helper = Helper(copy.helper)
        print("1. Allowing the crew's own copy of the app for 24 hours. macOS asks for your Mac password now. "
              "Nothing shows while you type it.", flush=True)
        check_files(copy)
        if server("allow-folder", str(copy.copy), "--for-24-hours", sudo=True)[0]:
            raise Stopped("The folder wasn't allowed. Was the password right?")
        approve(helper, copy)
        helper.close()
        check_permissions(copy, "now")
        print("3. Checking that it also works without you. This takes a minute or two.", flush=True)
        server("stop")
        check(copy)
        server("stop")
    except (Stopped, HelperError, build_helper.SettingsError, OSError) as error:
        why = "The crew is using Xcode right now." if isinstance(error, SeatTaken) else error
        print(f"\nNot done yet. {why}", file=sys.stderr)
        return 1
    finally:
        if helper and helper.process.poll() is None:
            helper.close()
        subprocess.run([*SUDO, "-k"])       # the password isn't remembered for the next command
    print("\nAll done. The test can run without you. Leave the Mac plugged in and open. Locking the screen is fine.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
