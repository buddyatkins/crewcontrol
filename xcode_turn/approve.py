#!/usr/bin/env python3
"""The owner's part of the test of Xcode: allow the crew's helper and its folder for 24 hours (D-081).

    python3 xcode_turn/approve.py <settings.toml>

The owner runs this in a terminal of their own. It asks for the Mac's password once. macOS asks for it, not
this script, which never sees it. The password is used for exactly these commands:

    sudo xcrun mcp-server allow-folder <the fixed copy> --for-24-hours
    sudo xcrun mcp-server approve <the helper's request> --for-24-hours
    sudo xcrun mcp-server deny <the helper's or the folder's own permission from before>

The last one only when an older permission still counts, because Apple's service asks nothing until that is gone.
Then it checks, without the password, that the approval also holds after Apple's service was restarted, and that it really
lasts for another 24 hours. Both permissions end by themselves then.

This is for the unsigned helper. A signed one has sign_helper.py (D-089).
"""

import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_helper  # noqa: E402
import seat  # noqa: E402
from helper_client import Helper, HelperError, SeatTaken  # noqa: E402

SERVER = ["/usr/bin/xcrun", "mcp-server"]
SUDO = ["/usr/bin/sudo"]
TRIES = 5               # Apple's service refuses a request that nobody answers for about a minute
ANSWER = 50             # seconds
ASKED = 60              # seconds it gets to say how it is
LATE = (3, 3, 0)        # seconds to wait after each look at Apple's log
FRESH = 23 * 3600       # a permission that lasts at least this many seconds from now was just given
APPLES_ZERO = 978307200         # Apple counts seconds from 2001, everybody else from 1970
KNOWN = {"id", "trust", "signed", "teamIdentifier", "signingIdentifier", "subtreeRoot", "expiration"}    # in what lasts
# In Apple's own log, for one permission: what is said when the helper gets in, and when the folder is allowed
LETS_IN = r"agent access permitted \(([^)]*)\) \| grant: %s\b"
ALLOWS = r"folder (?:allowed|approved) \(([^)]*)\).* \| grant: %s\b"
XCODE = "/Applications/Xcode.app/Contents/MacOS/Xcode"


class Stopped(Exception):
    """What the owner reads when it can't go on."""


def server(*command, sudo=False, seconds=None, stderr=None):
    done = subprocess.run([*(SUDO if sudo else []), *SERVER, *command], stdout=subprocess.PIPE, stderr=stderr, text=True,
                          timeout=seconds)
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


def under_name(entry, name):
    """Everything an entry has under this name, however deep."""
    if isinstance(entry, dict):
        for key, value in entry.items():
            if key == name:
                yield value
            yield from under_name(value, name)
    elif isinstance(entry, list):
        for value in entry:
            yield from under_name(value, name)


def is_the_signed_helper(entry, copy, team):
    """Apple knows a signed program by its team and its own name alone, not by its place or content."""
    signed = list(under_name(entry, "signed"))
    return bool(team and signed) and not list(under_name(entry, "unsigned")) and paths(entry) <= {str(copy.helper)} and all(
        isinstance(one, dict) and one.get("teamIdentifier") == team
        and one.get("signingIdentifier") == build_helper.IDENTIFIER for one in signed)


def is_the_unsigned_helper(entry, copy):
    return paths(entry) == {str(copy.helper)} and not list(under_name(entry, "signed"))


def permissions(data):
    """Every one that was given. Something without a name in the answer's list is kept too, as a stranger."""
    return [entry for under, entry in entries(data) if "permission" in under and not is_request(under)]


def of_the_helper(data, copy, team=None):
    """What Apple's service has written down for the helper that is there now: signed with a team, or not. Then it's about
    exactly this content, so one for an older build isn't meant."""
    team = team or build_helper.team_of(copy.helper)
    if team:
        return [entry for entry in permissions(data) if is_the_signed_helper(entry, copy, team)]
    now = hashlib.sha256(copy.helper.read_bytes()).hexdigest()
    return [entry for entry in permissions(data) if isinstance(entry, dict) and is_the_unsigned_helper(entry, copy)
            and {str(one).lower() for one in under_name(entry, "sha256")} <= {now}]


def of_the_folder(data, copy):
    return [entry for entry in permissions(data) if paths(entry) == {str(copy.copy)}]


def ends(entry):
    """When a permission ends, in seconds since 1970. None when no end is named, which doesn't prove that it lasts."""
    found = [value for value in under_name(entry, "expiration") if value is not None]
    if not found:
        return None
    if not all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in found):
        raise Stopped("Apple's service says in a new way when a permission ends, so this can't be checked.")
    return min(found) + APPLES_ZERO


def good(found, lasting):
    """Whether one of these permissions has another 24 hours to go. lasting: whether one has no end that is named. Only
    doubt() says whether that one really lasts."""
    return any(end is None if lasting else end is not None and end >= time.time() + FRESH for end in map(ends, found))


def has_an_end(found, what):
    """Without one, nobody can say how long an unsigned helper is allowed."""
    if any(ends(entry) is None for entry in found):
        raise Stopped(f"Apple's service names no end for {what}, so this can't tell how long that counts. Nothing says that it "
                      "lasts. Look at it with: xcrun mcp-server status")


def apples_log():
    """What Apple's service and its command wrote about permissions in the last 24 hours. Nothing if it can't be read."""
    try:
        said = server("show-logs", seconds=ASKED, stderr=subprocess.DEVNULL)[1].strip().splitlines()
        path = Path(said[-1])
        text = path.read_text(errors="replace")
        if path.parent.name == "XcodeService" and path.suffix == ".log":
            path.unlink()       # it was only made for this
        return text
    except (OSError, IndexError, subprocess.TimeoutExpired):
        return ""


def doubt(copy, team):
    """What unclear() says. Apple's log may be some seconds late, so it's read again before anything but a yes counts."""
    for pause in LATE:
        try:
            why = unclear(copy, team)
        except Stopped as error:
            why = error
        if not why:
            return ""
        time.sleep(pause)
    if isinstance(why, Stopped):
        raise why
    return why


def unclear(copy, team):
    """Why nobody can be sure that both permissions last, or "". Two things of Apple's have to agree: what is written down
    names no end and nothing unknown, and the log says "always" for exactly these two. One that plainly ends is an error."""
    data, log = status(), apples_log()
    for found, what, words, always in (
            (of_the_helper(data, copy, team), "the helper", LETS_IN, "already approved, always allow"),
            (of_the_folder(data, copy), "the crew's copy of the app", ALLOWS, "always")):
        open_end = [entry for entry in found if ends(entry) is None]
        if not open_end:
            raise Stopped(f"It works, but Apple's service doesn't allow {what} for good.")
        names = {key for entry in open_end for key in keys(entry)}
        said = [one for entry in open_end for one in re.findall(words % re.escape(str(entry.get("id"))), log)[-1:]]
        if any(re.search(r"\buntil\b|\bhours?\b", one) for one in said):
            raise Stopped(f"It works, but Apple's log says that {what} is only allowed for a time: {', '.join(said)}.")
        if names - KNOWN:
            return f"Apple's service says something new about {what}: {', '.join(sorted(names - KNOWN))}."
        if always not in said:
            return f"Apple's log doesn't say \"{always}\" for {what}" + (f", but \"{said[-1]}\"." if said else ".")
    return ""


def keys(entry):
    """Every name in an entry, however deep."""
    if isinstance(entry, dict):
        return set(entry).union(*map(keys, entry.values()))
    return set().union(*map(keys, entry)) if isinstance(entry, list) else set()


def clock(when):
    return time.strftime("%H:%M on %B %-d", time.localtime(when))


def is_request(under):
    return "pending" in under or "request" in under


def requests(data):
    return [entry for under, entry in entries(data) if is_request(under)]


def strangers(data, copy, team=None):
    """Permissions for anything but exactly the helper and exactly its folder. A signed one only counts as the helper's
    with a team, because it could be used by another program too."""
    return [entry for entry in permissions(data)
            if not (paths(entry) == {str(copy.copy)} or is_the_unsigned_helper(entry, copy)
                    or is_the_signed_helper(entry, copy, team))]


def everyone_allowed(data):
    """Apple's switch that lets every program in without a question."""
    if isinstance(data, dict):
        return any(("alwaysallowall" in name.lower() and value is not False) or everyone_allowed(value)
                   for name, value in data.items())
    return isinstance(data, list) and any(map(everyone_allowed, data))


def in_words(found, team):
    """What Apple's service said, without naming the owner's own team: they may show this to somebody."""
    return json.dumps(found).replace(team or "\0", "(your own team)")


def check_permissions(copy, now, team=None):
    data = status()
    if everyone_allowed(data):
        raise Stopped(f"Every program is allowed to use Xcode {now}. Tell the crew before you go on.")
    others = strangers(data, copy, team)
    if others and all(is_the_signed_helper(entry, copy, name) for entry in others
                      for name in list(under_name(entry, "teamIdentifier"))[:1] or [None]):
        raise Stopped(f"A signed helper of the crew is still allowed to use Xcode {now}. Run sign_helper.py with --back "
                      "first, which takes that away.")
    if others:
        raise Stopped(f"Something else than the crew's helper is allowed to use Xcode {now}. Tell the crew before you "
                      f"go on: {in_words(others, team)}")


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


def deny(found, what):
    """Take these permissions away. One that doesn't go and still counts is an error."""
    for entry in found:
        if not isinstance(entry.get("id"), str):
            raise Stopped(f"Apple's service gives no id for {what}, so it can't be changed.")
        server("deny", entry["id"], sudo=True)
    left = [entry for entry in permissions(status()) if entry.get("id") in [one["id"] for one in found]
            and (ends(entry) or time.time() + 1) > time.time()]
    if left:
        raise Stopped(f"Apple's service didn't take back the permission of {what}. Was the password right?")


def allow_folder(copy, lasting=False):
    """Allow the fixed copy, and make sure that the new end is really there."""
    how = "--always" if lasting else "--for-24-hours"
    for again in (False, True):
        check_files(copy)
        if server("allow-folder", str(copy.copy), how, sudo=True)[0]:
            raise Stopped("The folder wasn't allowed. Was the password right?" + (
                " Its permission from before is gone too. Running this again brings it back." if again else ""))
        found = of_the_folder(status(), copy)
        if good(found, lasting):
            return
        if not again:       # the older one stood in the way, also one that lasts from a signing that failed
            deny(found, "the folder")
    if not lasting:
        has_an_end(found, "the folder")
    raise Stopped("Apple's service allowed the folder, but not for the time that was asked.")


def renew(helper, copy, team=None):
    """The helper's own approval: lasting for a signed one, else for another 24 hours. Apple's service asks only when none
    counts, so an older one goes first. Without that this looked done and wasn't (D-089)."""
    lasting = bool(team)
    old = of_the_helper(status(), copy, team)
    if not lasting:
        has_an_end(old, "the helper")
    if old and not good(old, lasting):
        deny(old, "the helper")
        server("stop")      # it may still remember the one from before
    else:
        old = []
    try:
        approve(helper, copy, team)     # returns at once when it's allowed already
        found = of_the_helper(status(), copy, team)
        if not lasting and found and not good(found, False):
            has_an_end(found, "the helper")
        if not good(found, lasting):
            raise Stopped("The helper was let in, but Apple's service didn't write down " + (
                "a lasting approval." if lasting else "another 24 hours for it."))
    except (Stopped, HelperError) as error:
        if old and not of_the_helper(status(), copy, team):
            raise Stopped(f"{error} The approval from before is gone too, so the crew can't draw pictures until this has "
                          "worked. Run it again.") from None
        raise


def approve(helper, copy, team=None):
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
                ours = team and is_the_signed_helper(waiting[0], copy, team) or is_the_unsigned_helper(waiting[0], copy)
                if len(waiting) > 1 or not ours or not isinstance(waiting[0].get("id"), str):
                    raise Stopped("Something else than the crew's helper is asking for Xcode, so nothing was allowed: "
                                  + in_words(waiting, team))
                if team and not is_the_signed_helper(waiting[0], copy, team):
                    raise Stopped("Apple's service doesn't see that the helper is signed, so it can't get a lasting approval.")
                check_files(copy)
                print("   Apple's question came. Allowing the helper " + ("for good." if team else "for 24 hours."), flush=True)
                if server("approve", waiting[0]["id"], "--always" if team else "--for-24-hours", sudo=True)[0]:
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
    try:
        return with_first_place(arguments[0])
    except (Stopped, HelperError, build_helper.SettingsError, OSError) as error:
        print(f"\nNot done yet. {error}", file=sys.stderr)
        return 1


def with_first_place(settings):
    """The owner's command, while nobody of the crew gets the seat between its steps."""
    copy = build_helper.load(settings)
    with seat.ahead_of_all(copy.folder) as mine:
        if not mine:
            raise Stopped("The crew is using Xcode right now, or waits for it. Try again later.")
        return allow(copy)


def allow(copy):
    helper = None
    try:
        if not sys.stdin.isatty():
            raise Stopped("Run this in a terminal, because macOS asks for your password there.")
        check_files(copy)
        if build_helper.record(copy) or build_helper.team_of(copy.helper):
            raise Stopped("The helper is signed, and this command is for the unsigned one. Use sign_helper.py instead.")
        if copy.helper.read_bytes() != build_helper.compiled(copy):
            raise Stopped("The helper isn't the version that belongs to these files.")
        if xcode_is_open():
            raise Stopped("Xcode is open. Close it with Cmd-Q, then run this again.")
        check_permissions(copy, "already")
        helper = Helper(copy.helper)
        print("1. Allowing the crew's own copy of the app for 24 hours. macOS asks for your Mac password now. "
              "Nothing shows while you type it.", flush=True)
        allow_folder(copy)
        print("2. Allowing the helper for 24 hours.", flush=True)
        renew(helper, copy)
        helper.close()
        check_permissions(copy, "now")
        print("3. Checking that it also works without you. This takes a minute or two.", flush=True)
        server("stop")
        check(copy)
        server("stop")
        data = status()
        if not good(of_the_helper(data, copy), False) or not good(of_the_folder(data, copy), False):
            raise Stopped("It works, but not for another 24 hours. Tell the crew.")
        end = min(filter(None, map(ends, of_the_helper(data, copy) + of_the_folder(data, copy))), default=None)
    except (Stopped, HelperError, build_helper.SettingsError, OSError) as error:
        why = "The crew is using Xcode right now." if isinstance(error, SeatTaken) else error
        print(f"\nNot done yet. {why}", file=sys.stderr)
        return 1
    finally:
        if helper and helper.process.poll() is None:
            helper.close()
        subprocess.run([*SUDO, "-k"])       # the password isn't remembered for the next command
    print("\nAll done. The crew can use it without you" + (f" until {clock(end)}" if end else "") + ". Leave the Mac plugged in "
          "and open. Locking the screen is fine.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
