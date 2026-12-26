#!/usr/bin/env python3
"""The owner's part of the test of Xcode: allow the crew's helper and its folder for 24 hours (D-081).

    python3 xcode_turn/approve.py <settings.toml>

The owner runs this in a terminal of their own. It asks for the Mac's password once. macOS asks for it, not
this script, which never sees it. The password is used for exactly these commands:

    sudo xcrun mcp-server allow-folder <the fixed copy> --for-24-hours
    sudo xcrun mcp-server approve <the helper's request> --for-24-hours
    sudo xcrun mcp-server deny <the helper's or the folder's own permission from before>

The last one only when an older permission still counts, because Apple's service asks nothing until that is gone. Before it
takes one away, it opens the crew's copy once with it, so that nothing else can be in the way.

Apple's service asks when the helper first opens a project, not when it connects. It may also show a window. This command
answers the question by itself, and asks the owner to use the window only if it can't find the question.

Then it checks, without the password, that the approval also holds after Apple's service was restarted, and that it really
lasts for another 24 hours. Both permissions end by themselves then.

This is for the unsigned helper. A signed one has sign_helper.py (D-089). Both keep what they said and what Apple's service
answered in .local/, in a file beside the settings that only the owner can read, without the certificate and the team.
"""

import contextlib
import hashlib
import json
import os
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
TRIES = 3               # Apple's service refuses to open a project when nobody answers its question for about a minute
ANSWER = 50             # seconds for connecting
OPENS = 120             # seconds for opening the project, with Apple's question and that minute in it
WINDOW = 15             # seconds until the owner is asked to use the window, if the question can't be found
ASKED = 60              # seconds it gets to say how it is
LATE = (3, 3, 0)        # seconds to wait after each look at Apple's log
FRESH = 23 * 3600       # a permission that lasts at least this many seconds from now was just given
APPLES_ZERO = 978307200         # Apple counts seconds from 2001, everybody else from 1970
KNOWN = {"id", "trust", "signed", "teamIdentifier", "signingIdentifier", "subtreeRoot", "expiration"}    # in what lasts
# In Apple's own log, for one permission: what is said when the helper gets in, and when the folder is allowed
LETS_IN = r"agent access permitted \(([^)]*)\) \| grant: %s\b"
ALLOWS = r"folder (?:allowed|approved) \(([^)]*)\).* \| grant: %s\b"
# Who signed something: a team, or "Apple Development: a name (the team)". And the fingerprint of a certificate
SIGNER = re.compile(r'("teamIdentifier": ")[^"]*'
                    r'|(signed by: )(?!crewcontrol)(?:[^|(\n]*: [^|(\n]*(?:\([^)\n]*\)\s?)*|\S+)'
                    r'|\b[0-9A-F]{40}\b')
XCODE = "/Applications/Xcode.app/Contents/MacOS/Xcode"
A_WINDOW = "If a window asks whether it may use Xcode, wait a moment: this answers it by itself."


class Stopped(Exception):
    """What the owner reads when it can't go on."""


# what was said, for the crew

class Words:
    """A file in .local/ with what the command said and what Apple's service answered. Nobody has to copy the window then."""
    path, hidden, seen = None, (), None


def keep_words(settings):
    """From here on, write them down. Only in .local/, which git leaves alone."""
    settings = Path(settings).resolve()
    Words.path = settings.with_name(settings.stem + "-approval.log") if settings.parent.name == ".local" else None
    Words.hidden, Words.seen = (), None
    note(f"--- {time.strftime('%Y-%m-%d')} {Path(sys.argv[0]).name}")


def hide(*secrets):
    """The certificate and the team never get into the file."""
    Words.hidden += tuple(filter(None, secrets))


def note(what):
    if not Words.path:
        return
    for secret in Words.hidden:
        what = what.replace(secret, "(hidden)")
    what = SIGNER.sub(r"\1\2(hidden)", what)
    with contextlib.suppress(OSError):
        with open(os.open(Words.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600), "a") as file:
            os.fchmod(file.fileno(), 0o600)     # it may be there already, and readable for others
            file.write(f"{time.strftime('%H:%M:%S')} {what.strip()}\n")


def say(what, to=None):
    note(what)
    with contextlib.suppress(OSError):      # the window may be closed. Putting things back goes on
        print(what, file=to or sys.stdout, flush=True)


def note_apples_log():
    """After a failure: the last that Apple's service itself wrote about the crew's helper and the permissions."""
    if Words.path:
        lines = [line for line in apples_log().splitlines() if "crewcontrol-xcode-helper" in line or "permissions |" in line]
        note("the end of Apple's log:\n" + "\n".join(lines[-20:]))


def server(*command, sudo=False, seconds=None, stderr=subprocess.PIPE):
    done = subprocess.run([*(SUDO if sudo else []), *SERVER, *command], stdout=subprocess.PIPE, stderr=stderr, text=True,
                          timeout=seconds)
    if done.stderr:
        with contextlib.suppress(OSError):
            print(done.stderr, end="", file=sys.stderr, flush=True)
    if command[0] != "status":
        said = done.stdout[-500:] + (done.stderr or "")[-500:]
        note(f"asked Apple's service: {' '.join(command)}. Exit code {done.returncode}. {said}")
    return done.returncode, done.stdout


def status():
    try:
        code, said = server("status", "--format", "json", seconds=ASKED)
    except subprocess.TimeoutExpired:
        raise Stopped(f"Apple's service didn't say how it is within {ASKED} seconds.") from None
    try:
        data = json.loads(said)
    except ValueError:
        note(f"Apple's service said this instead of how it is: {said[-500:]}")
        raise Stopped(f"Apple's service didn't say how it is (exit code {code}).") from None
    if data != Words.seen:
        Words.seen = data
        note(f"Apple's service has: {json.dumps(data)}")
    return data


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
    return [entry for under, entry in entries(data) if "permission" in under and not is_request(under) and not was_refused(under)]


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


def counts(found, seconds=0):
    """Whether one of these permissions still counts, and will for this many seconds."""
    return any(end is None or end > time.time() + seconds for end in map(ends, found))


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
        note(f"Apple's log about {what}: {said}")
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


def was_refused(under):
    """Apple's service also lists what it refused, and who tried to open a project. Neither lets anybody in."""
    return "denied" in under or "attempt" in under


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
    counts, so an older one goes first, at the last moment. That it would ask can't be seen before."""
    lasting = bool(team)
    old, taken = of_the_helper(status(), copy, team), False
    if not lasting:
        has_an_end(old, "the helper")
    try:
        for again in (False, True) if lasting else (False,):
            if again:
                say("   Apple's service allowed the helper only for a time. That goes away again, and it's asked once more. "
                    "If a window asks you, please leave it alone.")
            if old and not good(old, lasting):
                if not again and any((ends(entry) or 0) > time.time() for entry in old):
                    say("   Trying first that everything else works, while the approval from before still counts.")
                    connect(helper)
                    helper.ask("open", OPENS)
                    helper.tool("XcodeCloseWorkspace")
                deny(old, "the helper")
                taken = True
                server("stop")      # it may still remember the one from before
            let_in(helper, copy, team)
            old = written_down(copy, team, lasting)
            if good(old, lasting):
                return
        if not lasting:
            has_an_end(old, "the helper")
        raise Stopped("The helper was let in, but Apple's service didn't write down " + (
            "a lasting approval." if lasting else "another 24 hours for it."))
    except (Stopped, HelperError) as error:
        if taken and not of_the_helper(status(), copy, team):
            raise Stopped(f"{error} The approval from before is gone too, so the crew can't draw pictures until this has "
                          "worked. Run it again.") from None
        raise


def written_down(copy, team, lasting):
    """The helper's approval, which may come into Apple's list a moment after the helper was let in."""
    for pause in LATE:
        found = of_the_helper(status(), copy, team)
        if good(found, lasting):
            break
        time.sleep(pause)
    return found


def connect(helper):
    """A new connection. Apple's service answers this one at once, whether the helper is allowed or not."""
    helper.ask("disconnect")
    helper.ask("connect", ANSWER)


def let_in(helper, copy, team=None):
    """Open the project, which is when Apple's service asks, and let the owner's password answer that question."""
    why = ""
    for _ in range(TRIES):
        try:
            connect(helper)
            helper.send("open")
            answer(helper, copy, team)
            helper.tool("XcodeCloseWorkspace")
            return
        except HelperError as error:        # refused, or the connection ended
            why = error
            note(f"the helper wasn't let in: {error}")
    raise Stopped(f"Apple's service never let the helper in. {why}")


def answer(helper, copy, team):
    """Wait until the project is open, and answer Apple's question about exactly this helper on the way."""
    began, allowed, told = time.monotonic(), False, False
    while True:
        try:
            helper.wait(1)
            return
        except HelperError as error:
            if not str(error).startswith("no answer within") or time.monotonic() > began + OPENS:
                raise
        waiting = [] if allowed else requests(status())
        if waiting and is_our_request(waiting, copy, team):
            check_files(copy)
            say("   Apple's question came. Allowing the helper " + ("for good." if team else "for 24 hours."))
            allowed = not server("approve", waiting[0]["id"], "--always" if team else "--for-24-hours", sudo=True)[0]
            if not allowed:
                try:
                    helper.wait(5)      # the owner was faster, in the window
                    return
                except HelperError:
                    raise Stopped("The helper wasn't allowed. Was the password right?") from None
        elif not allowed and not told and time.monotonic() > began + WINDOW:
            told = True
            say("   Apple's question can't be found from here. If a window asks whether \"crewcontrol-xcode-helper\" may use "
                "Xcode, please allow it there" + (", for good if you can choose." if team else "."))


def is_our_request(waiting, copy, team):
    """Whether this is one question, about exactly this helper. It may also name the project that the helper wants to open.
    One that names nobody is left to the owner, because the window says who asks."""
    one = waiting[0]
    elsewhere = {path for path in paths(one) if path != str(copy.copy) and (
        not path.startswith(f"{copy.copy}/") or ".." in path)}
    folders = [entry for entry in waiting if paths(entry) == {str(copy.copy)} and not list(under_name(entry, "trust"))]
    if folders and len(waiting) == 2:
        other = next((entry for entry in waiting if entry not in folders), None)
        if other and is_our_request([other], copy, team):
            raise Stopped("Apple's service asks about the crew's helper and about the crew's own copy of the app at the same "
                          "time. Both questions are the crew's own, but this command can only answer one, so nothing was allowed.")
    if len(waiting) == 1 and not elsewhere and not any(list(under_name(one, name)) for name in ("signed", "unsigned")):
        return False
    who = [{"trust": trust} for trust in under_name(one, "trust")] or [one]
    signed = [is_the_signed_helper(each, copy, team) for each in who]
    ours = elsewhere <= {str(copy.helper)} and all(
        yes or is_the_unsigned_helper(each, copy) for yes, each in zip(signed, who))
    if len(waiting) > 1 or not ours or not isinstance(one.get("id"), str):
        raise Stopped("Something else than the crew's helper is asking for Xcode, so nothing was allowed: "
                      + in_words(waiting, team))
    if team and not all(signed):
        raise Stopped("Apple's service doesn't see that the helper is signed, so it can't get a lasting approval.")
    return True


def check(copy):
    """The helper gets in and opens the project, with nobody there to answer a question."""
    helper = Helper(copy.helper)
    try:
        helper.ask("connect", ANSWER)
        helper.ask("open", OPENS)
        helper.tool("XcodeCloseWorkspace")
    finally:
        helper.close()


def main(argv=None):
    arguments = sys.argv[1:] if argv is None else argv
    if len(arguments) != 1:
        print(__doc__)
        return 2
    keep_words(arguments[0])
    try:
        return with_first_place(arguments[0])
    except (Stopped, HelperError, build_helper.SettingsError, OSError) as error:
        say(f"\nNot done yet. {error}", sys.stderr)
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
        say("1. Allowing the crew's own copy of the app for 24 hours. macOS asks for your Mac password now. "
            "Nothing shows while you type it.")
        allow_folder(copy)
        say(f"2. Allowing the helper for 24 hours. {A_WINDOW}")
        renew(helper, copy)
        helper.close()
        check_permissions(copy, "now")
        say("3. Checking that it also works without you. This takes a minute or two.")
        server("stop")
        check(copy)
        server("stop")
        data = status()
        if not good(of_the_helper(data, copy), False) or not good(of_the_folder(data, copy), False):
            raise Stopped("It works, but not for another 24 hours. Tell the crew.")
        end = min(filter(None, map(ends, of_the_helper(data, copy) + of_the_folder(data, copy))), default=None)
    except (Stopped, HelperError, build_helper.SettingsError, OSError) as error:
        why = "The crew is using Xcode right now." if isinstance(error, SeatTaken) else error
        note_apples_log()
        say(f"\nNot done yet. {why}", sys.stderr)
        return 1
    finally:
        if helper and helper.process.poll() is None:
            helper.close()
        subprocess.run([*SUDO, "-k"])       # the password isn't remembered for the next command
    say("\nAll done. The crew can use it without you" + (f" until {clock(end)}" if end else "") + ". Leave the Mac plugged in "
        "and open. Locking the screen is fine.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
