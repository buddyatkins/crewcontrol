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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_helper  # noqa: E402
from helper_client import Helper, HelperError, SeatTaken  # noqa: E402

SERVER = ["/usr/bin/xcrun", "mcp-server"]
SUDO = ["/usr/bin/sudo"]
TRIES = 5               # Apple's service refuses a request that nobody answers for about a minute
ANSWER = 50             # seconds
XCODE = "/Applications/Xcode.app/Contents/MacOS/Xcode"


class Stopped(Exception):
    """What the owner reads when it can't go on."""


def server(*command, sudo=False):
    done = subprocess.run([*(SUDO if sudo else []), *SERVER, *command], stdout=subprocess.PIPE, text=True)
    return done.returncode, done.stdout


def status():
    code, said = server("status", "--format", "json")
    try:
        return json.loads(said)
    except ValueError:
        raise Stopped(f"Apple's service didn't say how it is (exit code {code}).") from None


def entries(data, under=""):
    """Every {"id": ...} in Apple's answer, with the names it is found under. Its exact shape isn't documented."""
    if isinstance(data, dict):
        if isinstance(data.get("id"), str):
            yield under, data
            return
        for name, value in data.items():
            yield from entries(value, f"{under}/{name}".lower())
    elif isinstance(data, list):
        for value in data:
            yield from entries(value, under)


def mentions(entry, path):
    return str(path) in json.dumps(entry, ensure_ascii=False).replace("\\/", "/")


def requests(data):
    return [entry for under, entry in entries(data) if "pending" in under]


def strangers(data, copy):
    """Permissions that are neither the helper's nor its folder's."""
    return [entry for under, entry in entries(data)
            if "permission" in under and "pending" not in under and not mentions(entry, copy.folder)]


def xcode_is_open():
    done = subprocess.run(["/bin/ps", "-Axo", "comm="], capture_output=True, text=True)
    return XCODE in done.stdout.splitlines()


def approve(helper, copy):
    """Connect, and let the owner's password answer Apple's question. True when it had to be answered."""
    for _ in range(TRIES):
        helper.send("connect")
        end = time.monotonic() + ANSWER
        while time.monotonic() < end:
            try:
                helper.wait(1)
                return
            except HelperError as error:
                if "no answer" not in str(error):
                    break       # refused, or the connection ended
            waiting = requests(status())
            ours = [entry for entry in waiting if mentions(entry, copy.helper)]
            if waiting and not ours:
                raise Stopped(f"Something else is asking for Xcode, not the crew's helper: {json.dumps(waiting)}")
            if ours:
                print("2. Apple's question came. Allowing the helper for 24 hours.", flush=True)
                if server("approve", ours[0]["id"], "--for-24-hours", sudo=True)[0]:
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
        if copy.helper.read_bytes() != build_helper.compiled(copy):
            raise Stopped("The helper isn't the version that belongs to these files.")
        if xcode_is_open():
            raise Stopped("Xcode is open. Close it with Cmd-Q, then run this again.")
        if strangers(status(), copy):
            raise Stopped("Something else is already allowed to use Xcode. Tell the crew before you go on.")
        helper = Helper(copy.helper)
        print("1. Allowing the crew's own copy of the app for 24 hours. macOS asks for your Mac password now. "
              "Nothing shows while you type it.", flush=True)
        if server("allow-folder", str(copy.copy), "--for-24-hours", sudo=True)[0]:
            raise Stopped("The folder wasn't allowed. Was the password right?")
        approve(helper, copy)
        helper.close()
        if strangers(status(), copy):
            raise Stopped("Something else than the crew's helper is allowed now. Tell the crew before you go on: "
                          + json.dumps(strangers(status(), copy)))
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
