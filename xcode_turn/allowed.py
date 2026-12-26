"""What the door runs outside the crew's fence, once the strict rule is on (D-084).

Only three things: the full check of an app this crew works on, a command with the seat for Xcode that the app's own facts
name, and a turn with one of the settings files in .local/. Any other command goes back inside the fence.

The facts are `<app>/.crewcontrol/takeover/facts.json`. Named there are the check commands, and the list
checks.with_xcode: one simple command each. A `*` as its last word stands for any further words, and one inside a word for
any text there.
"""

import fnmatch
import json
import shlex
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import projects  # noqa: E402

LOCAL = ROOT / ".local"
SWITCH = "marks"        # beside the seat
# These run whatever they are told to, so what comes after them has to be named too.
RUNS_ANYTHING = {"bash", "sh", "zsh", "dash", "env", "python3", "python", "node", "ruby", "perl", "nohup", "nice", "time", "xargs"}


def counts(seat_dir, from_door):
    return bool(from_door) and (Path(seat_dir) / SWITCH).exists()


def words_of(line):
    """The words of one simple command, without a comment at its end. None when it's more than that."""
    try:
        reading = shlex.shlex(line, posix=True, punctuation_chars=True)
        reading.whitespace_split = True
        words = list(reading)
    except ValueError:
        return None
    return None if not words or any(set(word) <= set("();<>|&") for word in words) else words


def list_problem(lines):
    """What's wrong with checks.with_xcode, or None."""
    if not isinstance(lines, list) or not all(isinstance(line, str) and line.isprintable() for line in lines):
        return "checks.with_xcode is a list of commands"
    for line in lines:
        words = words_of(line)
        if not words or "*" in words[0]:
            return f"checks.with_xcode: {line!r} isn't one simple command. Put several into a script, and name that"
        if Path(words[0]).name in RUNS_ANYTHING and (len(words) < 2 or "*" in words[1] or not words[1].startswith("/")):
            return f"checks.with_xcode: {line!r} could run anything. After {words[0]} comes the full path of a script"
    return None


def named(facts):
    """[words] of every command that the facts name for checks and tests."""
    checks = facts.get("checks") or {}
    sides = checks.get("sides") or {}
    lines = [(facts.get("commands") or {}).get("check"), sides.get("always"), sides.get("without_xcode"),
             *(part.get("check") for part in (sides.get("parts") or {}).values())]
    more = checks.get("with_xcode") or []
    if list_problem(more):
        raise ValueError(list_problem(more))
    return [words for line in (*lines, *more) if line and (words := words_of(line))]


def fits(command, words):
    """Whether this command is the one with these words."""
    if words[-1] == "*":
        words, command = words[:-1], command[:len(words) - 1]
    return len(words) == len(command) and all(fnmatch.fnmatchcase(said, word.replace("[", "[[]").replace("?", "[?]"))
                                              for said, word in zip(command, words))


def app_of(profile):
    """The folder of the crew's app with this profile, or None."""
    wanted = Path(profile).expanduser().resolve()
    return next((folder for folder, known in projects.listed(LOCAL) if known == wanted), None)


def is_an_app(folder):
    return Path(folder).expanduser().resolve() in {known for known, _ in projects.listed(LOCAL)}


def refusal(profile, command):
    """Why this command can't have the seat, or None."""
    app = app_of(profile)
    if not app:
        return f"{profile} isn't the profile of one of this crew's apps"
    path = app / ".crewcontrol" / "takeover" / "facts.json"
    try:
        lines = named(json.loads(path.read_text()))
    except (OSError, ValueError, AttributeError) as error:
        return f"what may run with it can't be read in {path} ({error})"
    if any(fits(command, words) for words in lines):
        return None
    return (f"{shlex.join(command)[:200]} isn't one of the commands that run with it: "
            f"{'; '.join(' '.join(words) for words in lines) or 'none is named'}. If the ticket needs another one, tell the "
            "coordinator. The Architect decides about checks.with_xcode in the app's facts")


def turn_problem(settings):
    """Why no turn may use this settings file, or None."""
    path = Path(settings).expanduser()
    if path.resolve().parent == LOCAL.resolve() and not path.is_symlink():
        return None
    return f"the settings file for pictures has to be in {LOCAL}"
