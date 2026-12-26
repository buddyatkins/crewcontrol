#!/usr/bin/env python3
"""The owner's command: sign the crew's helper, so that Apple's approval for it lasts (D-089).

    python3 xcode_turn/sign_helper.py <settings.toml>             sign it, put it in, allow it and its folder for good, check
    python3 xcode_turn/sign_helper.py <settings.toml> --back      back to strict: the unsigned helper, for 24 hours

The owner runs this in a terminal of their own, with Xcode closed. macOS asks for the Mac's password, not this script,
which never sees it. It may also ask whether `codesign` may use the signing key. The answer is "Allow", never
"Always Allow".

What it does, in this order. Before step 3 nothing of the crew's has changed:
  1. builds the helper anew and signs that, beside the one that's in use
  2. asks for the password
  3. puts the signed one in its place, and keeps the one from before beside it
  4. allows the signed helper and the crew's own copy of the app, both for good. Apple's service asks about the helper when it
     opens that copy. So the copy comes last while its permission from before still counts, and first when none does
  5. restarts Apple's service, and checks that the helper opens the project, that no end is written down for either, and that
     Apple's own log says "always" for both. If Apple's words are unknown, it says NOT SURE and what to look at

If anything fails after step 3, it puts the helper from before back, whose approval of 24 hours wasn't touched, and takes
the new approval away. If the copy's permission got lost on the way, it allows that again for 24 hours.
It keeps the seat for Xcode from the start to the end, and doesn't start while somebody has it.

What a signed approval is worth: Apple's service knows a signed program by the owner's team and the program's name. It looks
at neither its place nor its content. So another program that gets signed the same way would be let in too. The owner chose
this knowingly. build_helper.problem() looks before every turn that the helper is the one that was signed here.

Which certificate it is stays on this Mac, in .local/ beside the settings file, and is never printed. What this command said
and what Apple's service answered is in .local/ too, without the certificate and the team, so nobody has to copy the window.
"""

import argparse
import contextlib
import json
import os
import re
import signal
import subprocess
import sys
import time
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import approve  # noqa: E402
import build_helper  # noqa: E402
import seat  # noqa: E402
from approve import Stopped, say, server, status  # noqa: E402
from helper_client import Helper, HelperError, SeatTaken  # noqa: E402

SECURITY = ["/usr/bin/security"]
KIND = "Apple Development"
ENOUGH = 15 * 60        # seconds the copy's permission from before has to last, so that the helper can be allowed with it
SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)


def in_words(error):
    """What the owner reads. An error that nobody thought of keeps its kind, for the crew."""
    ours = (Stopped, HelperError, build_helper.SettingsError, seat.NotClean, OSError)
    return str(error) if isinstance(error, ours) else f"Something unforeseen happened ({type(error).__name__}: {error})."


# which certificate

def identity_file(settings):
    settings = Path(settings).resolve()
    if settings.parent.name != ".local":
        raise Stopped("The settings file has to be in .local/, because the certificate is written down beside it.")
    return settings.with_name(settings.stem + "-signing.toml")


def identity(settings):
    """{"certificate": its fingerprint, "team": ...} as written down, or {}."""
    path = identity_file(settings)
    try:
        return tomllib.loads(path.read_text())
    except FileNotFoundError:
        return {}
    except (OSError, tomllib.TOMLDecodeError):
        raise Stopped(f"{path} can't be read.") from None


def write(path, text):
    """All of it or nothing, and only for the owner's eyes."""
    new = path.with_name(path.name + ".new")
    new.unlink(missing_ok=True)
    with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
        file.write(text)
    os.replace(new, path)


def certificate(settings):
    """The certificate that was used before, or the only one there is."""
    done = subprocess.run([*SECURITY, "find-identity", "-v", "-p", "codesigning"], capture_output=True, text=True)
    valid = sorted(set(re.findall(rf'(?m)^\s*\d+\)\s+([0-9A-F]{{40}})\s+"{KIND}[:"]', done.stdout)))
    known = identity(settings).get("certificate")
    approve.hide(known, identity(settings).get("team"), *valid)
    if known in valid:
        return known
    if len(valid) != 1:
        raise Stopped(f"This Mac has {len(valid)} valid signing certificates of the kind \"{KIND}\", and it takes exactly one. "
                      "Tell the crew.")
    return valid[0]     # the one from before may have run out, and a new one of the same team does as well


def sign(content, copy, name):
    """The signed program as a file beside the helper, and the team that signed it."""
    new = copy.folder / "helper.new"
    new.unlink(missing_ok=True)
    new.write_bytes(content)
    new.chmod(0o700)
    done = subprocess.run([*build_helper.CODESIGN, "--force", "--sign", name, "--options", "runtime", "--timestamp=none",
                           "--identifier", build_helper.IDENTIFIER, str(new)], capture_output=True, text=True)
    if done.returncode:
        raise Stopped("The helper wasn't signed. If macOS asked about the signing key, the answer is \"Allow\".")
    team = build_helper.team_of(new)
    approve.hide(team)
    wanted = f'anchor apple generic and certificate leaf = H"{name}" and identifier "{build_helper.IDENTIFIER}"'
    sound = subprocess.run([*build_helper.CODESIGN, "--verify", "--strict", f"-R={wanted}", str(new)], capture_output=True)
    facts = subprocess.run([*build_helper.CODESIGN, "-dvv", str(new)], capture_output=True, text=True).stderr
    if not team or sound.returncode or not re.search(r"flags=\S*\([^)]*\bruntime\b", facts):
        raise Stopped("The helper was signed, but not in the way that Apple's service needs.")
    new.chmod(0o500)
    return new, team


# putting it in, and back

class Swap:
    """Which helper is in its place. Until all of it has worked, helper.before is the one that was there, and the record
    fits both and keeps the one of before under "was". So it can be put back after a power cut too."""

    def __init__(self, copy):
        self.copy, self.before = copy, copy.folder / "helper.before"

    def unfinished(self):
        return "was" in (build_helper.record(self.copy) or {})

    def put(self, new, unsigned):
        old, fresh = (build_helper.fingerprint(path.read_bytes()) for path in (self.copy.helper, new))
        was = build_helper.record(self.copy)
        self.before.unlink(missing_ok=True)
        os.link(self.copy.helper, self.before)
        write(self.copy.record, json.dumps({"helper": [fresh, old], "unsigned": unsigned, "was": was}) + "\n")
        os.replace(new, self.copy.helper)

    def back(self):
        if self.unfinished():
            was = build_helper.record(self.copy)["was"]
            if self.before.exists():        # not when an earlier try to put it back was cut off right after this
                os.replace(self.before, self.copy.helper)
            if was:
                write(self.copy.record, json.dumps(was) + "\n")
            else:
                self.copy.record.unlink()
        self.before.unlink(missing_ok=True)     # two names of the same file stay two when one is renamed to the other

    def done(self, unsigned):
        """With the record written, all of it counts. What comes after that can't fail any more."""
        if unsigned:
            write(self.copy.record, json.dumps({"helper": [build_helper.fingerprint(self.copy.helper.read_bytes())],
                                                "unsigned": unsigned}) + "\n")
        else:
            self.copy.record.unlink(missing_ok=True)
        with contextlib.suppress(OSError):
            self.before.unlink(missing_ok=True)


def nothing_stops_it():
    for number in SIGNALS:
        signal.signal(number, signal.SIG_IGN)


def ours(data, copy, team):
    """What Apple's service has for the signed helper: approvals, and questions nobody answered yet."""
    return [entry for under, entry in approve.entries(data)
            if approve.is_the_signed_helper(entry, copy, team) and not approve.was_refused(under)]


def take_away(copy, team):
    """No signed program is let in any more. Gives what the owner has to type if that fails."""
    found = ours(status(), copy, team)
    for entry in found:
        server("deny", str(entry.get("id")), sudo=True)
    left = [entry for entry in ours(status(), copy, team)] if found else []
    return [f"sudo xcrun mcp-server deny {entry.get('id')}" for entry in left]


def folder_again(copy):
    """The folder's permission got lost on the way. Apple's service asks nothing for a new one, so it can be given here."""
    try:
        approve.allow_folder(copy)
        say("- The permission of the crew's own copy of the app was gone. It's allowed again, for 24 hours.")
    except Exception as error:
        say(f"- The permission of the crew's own copy of the app is gone, and it couldn't be allowed again: {in_words(error)}")


def put_back(copy, swap, team, folder_changed):
    """After a failure: the helper of before, and nothing left of the signed one's approval. Says what is really true."""
    say("\nPutting everything back. macOS may ask for the password once more.")
    typed, signed = None, False
    try:
        # Was the one from before signed too? Then it needs that same approval.
        signed = bool((build_helper.record(copy) or {}).get("was"))
        typed = [] if signed else take_away(copy, team)
    except Exception as error:
        say(f"- The new approval couldn't be looked at: {in_words(error)}")
    try:
        swap.back()
        server("stop")
    except Exception as error:
        say(f"- The helper from before couldn't be put back: {in_words(error)} Tell the crew. Nobody can use Xcode until then.")
        return
    say("- The helper from before is in its place again.")
    if typed:
        say("- The signed helper is still allowed. To end that, type this:\n    " + "\n    ".join(typed))
    elif typed is None:
        say("- Nobody could check whether the signed helper is still allowed. Tell the crew, so that they look.")
    elif not signed:
        say("- The signed helper isn't allowed any more.")
    try:
        data = status()
        if folder_changed and approve.counts(approve.of_the_helper(data, copy)):
            if not approve.counts(approve.of_the_folder(data, copy)):
                folder_again(copy)
                data = status()
            elif None in map(approve.ends, approve.of_the_folder(data, copy)):
                say("- The crew's own copy of the app is now allowed without an end. That can stay.")
        given = [[end for end in map(approve.ends, found) if end is None or end > time.time()]
                 for found in (approve.of_the_helper(data, copy), approve.of_the_folder(data, copy))]
        if not all(given):
            say("- Its approval or its folder's doesn't count any more, so the crew can't draw pictures. " + (
                "Run this command again." if signed else "For 24 hours more, run approve.py instead of this command."))
            return
        say("- Its approval from before is still there. Trying it, which takes a minute or two.")
        approve.check(copy)
        server("stop")
    except Exception as error:
        say(f"- It couldn't be shown that the helper from before still works: {in_words(error)} Tell the crew before they go on.")
        return
    until = [end for ends in given if None not in ends for end in [max(ends)]]
    say("- It works" + (f", until {approve.clock(min(until))}" if until else "") + ". The crew can go on as before.")


# the two commands

def ready(copy):
    """Everything that can be looked at before anything is asked of the owner."""
    if not sys.stdin.isatty():
        raise Stopped("Run this in a terminal, because macOS asks for your password there.")
    approve.check_files(copy)
    if approve.xcode_is_open():
        raise Stopped("Xcode is open. Close it with Cmd-Q, then run this again.")


def password(number):
    say(f"{number}. macOS asks for your Mac password now. Nothing shows while you type it.")
    if subprocess.run([*approve.SUDO, "-v"]).returncode:
        raise Stopped("macOS didn't take the password.")


def works(copy, number):
    say(f"{number}. Checking that it also works without you. This takes a minute or two.")
    for last in (False, True):      # on a busy Mac the first opening may take too long
        server("stop")
        try:
            approve.check(copy)
            break
        except HelperError:
            if last:
                raise
    server("stop")


def sign_it(settings, copy, undo):
    unsigned = build_helper.compiled(copy)
    mark, said = build_helper.fingerprint(unsigned), build_helper.record(copy)
    there = copy.helper.read_bytes()
    if (build_helper.problem(copy) if said else there != unsigned):
        raise Stopped("The helper isn't one that the crew made from these files.")
    name, team, swap, new = certificate(settings), build_helper.team_of(copy.helper), Swap(copy), None
    if not team or said["unsigned"] != mark:
        if swap.unfinished():       # a run before this one was cut off
            swap.back()
        say("1. Signing the crew's helper. If macOS asks whether codesign may use your signing key, choose \"Allow\", never "
            "\"Always Allow\". Probably it doesn't ask.")
        new, team = sign(unsigned, copy, name)
        write(identity_file(settings), f'certificate = "{name}"\nteam = "{team}"\n')
    else:
        say("1. The helper is signed already.")
    approve.check_permissions(copy, "already", team)
    password(2)
    folder = []
    if new or swap.unfinished():
        undo.append(lambda: put_back(copy, swap, team, folder))
    if new:
        say("3. Putting the signed helper in its place. The one from before stays beside it until all of this has worked.")
        swap.put(new, mark)
    else:
        say("3. The signed helper is in its place already.")
    server("stop")
    say(f"4. Allowing the helper and the crew's own copy of the app, both for good. {approve.A_WINDOW}")
    helper = Helper(copy.helper)

    def the_folder():
        folder.append(True)
        approve.allow_folder(copy, lasting=True)
    try:
        # A new permission for the folder may cost the one from before. So that comes last, unless the helper can't open it.
        folder_first = not approve.counts(approve.of_the_folder(status(), copy), ENOUGH)
        if folder_first:
            the_folder()
        approve.renew(helper, copy, team)
        if not folder_first:
            the_folder()
    finally:
        helper.close()
    works(copy, 5)
    approve.check_permissions(copy, "now", team)
    unsure = approve.doubt(copy, team)
    if build_helper.problem(copy):
        raise Stopped("The helper changed meanwhile.")
    shown = server("status")[1].replace(team, "(your own team)").rstrip() if unsure else ""
    nothing_stops_it()      # from here on it's done, and a closed window must not take half of it back
    swap.done(mark)
    undo.clear()
    if unsure:
        return 1, (f"\nNOT SURE. The signed helper is in its place, and the crew can use it now. But nobody can tell yet whether "
                   f"Apple's approval lasts. {unsure}\nThis is what Apple's service says now:\n\n{shown}\n\nShow this to the "
                   "crew. Tomorrow at this time, look again with: xcrun mcp-server status\nIf the helper and the crew's copy are "
                   "still listed then and the crew can still draw pictures, it lasts. If not, --back returns to the approval for "
                   "24 hours.")
    return 0, ("\nAll done. The signed helper is in its place, and Apple's approval for it and for the crew's own copy of the app has "
            "no end date. You don't need to do this every day any more.")


def back_to_strict(settings, copy, undo):
    """Once it has begun, it only goes on towards strict: a signed approval is never given back."""
    unsigned, there = build_helper.compiled(copy), copy.helper.read_bytes()
    team = build_helper.team_of(copy.helper) or identity(settings).get("team")
    approve.hide(team)
    approve.check_permissions(copy, "already", team)
    say("1. The crew's helper was built again, without a signature.")
    password(2)
    undo.append(lambda: say("\nYou are halfway back. Run this again with --back. Until then the crew may not be able to draw "
                            "pictures."))
    say("3. Taking away the lasting approvals, and putting the unsigned helper in its place.")
    typed = take_away(copy, team) if team else []
    if typed:
        raise Stopped("Apple's service still allows the signed helper. Type this, then run --back again:\n    "
                      + "\n    ".join(typed))
    if there != unsigned:
        new = copy.folder / "helper.new"
        new.unlink(missing_ok=True)
        new.write_bytes(unsigned)
        new.chmod(0o500)
        os.replace(new, copy.helper)
    Swap(copy).done(None)
    approve.deny([entry for entry in approve.of_the_folder(status(), copy) if approve.ends(entry) is None], "the folder")
    server("stop")
    say(f"4. Allowing the crew's own copy of the app and the unsigned helper for 24 hours. {approve.A_WINDOW}")
    helper = Helper(copy.helper)
    try:
        approve.allow_folder(copy)
        approve.renew(helper, copy)
    finally:
        helper.close()
    works(copy, 5)
    approve.check_permissions(copy, "now")
    data = status()
    found = approve.of_the_helper(data, copy), approve.of_the_folder(data, copy)
    if not all(approve.good(one, False) and None not in map(approve.ends, one) for one in found):
        raise Stopped("It works, but Apple's service doesn't have both approvals for another 24 hours.")
    nothing_stops_it()
    undo.clear()
    end = approve.clock(min(map(approve.ends, found[0] + found[1])))
    return 0, (f"\nAll done. The unsigned helper is back, and is allowed until {end}. "
            "After that, run approve.py once for each day of pictures.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("settings", help="the file with [copy], in .local/ on this Mac")
    parser.add_argument("--back", action="store_true", help="the unsigned helper again, for 24 hours")
    args = parser.parse_args(argv)
    undo, before = [], {}

    def stop(_number, _frame):
        raise Stopped("It was stopped.")
    try:
        identity_file(args.settings)
        approve.keep_words(args.settings)
        copy = build_helper.load(args.settings)
        ready(copy)
        with seat.ahead_of_all(copy.folder) as mine:
            if not mine:
                raise Stopped("The crew is using Xcode right now, or waits for it. Nothing was changed. Try again later.")
            try:
                before = {number: signal.signal(number, stop) for number in SIGNALS}
                code, done = (back_to_strict if args.back else sign_it)(args.settings, copy, undo)
            except Exception as error:      # also one that nobody thought of, or the helper from before wouldn't come back
                nothing_stops_it()
                why = "Somebody took the seat for Xcode in between." if isinstance(error, SeatTaken) else in_words(error)
                say(f"\nNOT DONE. {why}")
                if not undo:
                    say("The helper is the same one as before.")
                (copy.folder / "helper.new").unlink(missing_ok=True)
                for step in reversed(undo):
                    step()
                with contextlib.suppress(Exception):
                    approve.note_apples_log()
                say("\nNOT DONE, for the reason above. Tell the crew. All of this is written down for them, so you don't need to "
                    "copy anything.")
                return 1
            finally:
                subprocess.run([*approve.SUDO, "-k"])       # the password isn't remembered for the next command
                for number, was in before.items():
                    signal.signal(number, was)
    except Exception as error:
        say(f"\nNOT DONE. {in_words(error)}")
        return 1
    say(done)
    return code


if __name__ == "__main__":
    sys.exit(main())
