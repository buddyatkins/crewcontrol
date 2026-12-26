#!/usr/bin/env python3
"""Show what's left before the crew works on this computer. Uses no AI.

    ./setup          what's done, and the one next step
    ./setup --yes    first give the bots that exist their instructions and safety rules
    ./setup --json   the same facts, for an agent
    ./setup --yes --replace Designer
                     also take over a bot with that name that isn't the crew's

It never creates a bot, never signs in anywhere, and shows no account names. Whatever it
couldn't find out is shown as "couldn't check". Exits 0 when the crew is ready, 1 when
there is more to do, 2 when something is wrong with this folder.
"""

import argparse
import contextlib
import io
import json
import os
import re
import shlex
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from functools import partial
from pathlib import Path

if sys.platform == "win32":
    print("CrewControl can't run in Windows itself: open it in Ubuntu, inside Windows (WSL), as SETUP.md says.", file=sys.stderr)
    sys.exit(2)

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
try:
    import crewcontrol
    import install_bots
    import projects
    import this_computer
    import update
    from install_bots import BOTS, CONTACT, ask, bots_in, result_of
    from new_project import python_command
except (ValueError, KeyError, OSError) as error:    # crew.toml, mostly
    print(f"This copy of CrewControl is damaged: {error}", file=sys.stderr)
    sys.exit(2)

ORCA_APPS = (Path("/Applications/Orca.app"), Path.home() / "Applications" / "Orca.app")
AGAIN = "Run ./setup again. If it stays like this, restart Orca."
OLDEST_PYTHON = (3, 11)
CLAUDE_HOME = Path.home() / ".local" / "bin" / "claude"     # where Claude's installer puts it
CREW_CHECK = re.compile(r"(/.+)/scripts/(?:review_waiting|roll_call|update)\.py")


@dataclass
class Step:
    id: str
    title: str
    state: str              # done, todo, optional, or blocked: it waits for another step
    who: str = "you"        # you or agent
    do: str | None = None


# ---------------------------------------------------------------- words that differ between a Mac and a PC


def terminal():
    """On a PC, "a terminal" could be one of Windows, and nothing here works in that."""
    return "a terminal" if crewcontrol.on_a_mac() else "the Ubuntu window"


def get_python():
    """The launcher, ./setup, says the same when it finds no Python at all."""
    if crewcontrol.on_a_mac():
        return ("Download the macOS installer from https://www.python.org/downloads/macos/ and open it. "
                "Then close Orca and open it again.")
    return ("Run in the Ubuntu window: sudo apt update && sudo apt install -y python3   It asks for your Ubuntu password. "
            "Then run ./setup again. If Python is still too old, so is this Ubuntu: the crew needs Ubuntu 24.04 or newer.")


def restart_orca():
    """So that new chats find what was just installed. Inside Windows, Orca's part in Ubuntu reads that once, when it starts,
    and goes on after Orca's window is closed. Only stopping Ubuntu is sure to end it."""
    if not this_computer.in_wsl():
        return "close Orca and open it again"
    name = shlex.quote(os.environ.get("WSL_DISTRO_NAME") or "Ubuntu")
    return ("restart Ubuntu, because closing Orca isn't enough. This stops everything that's at work in Ubuntu, this chat too. "
            "If the crew is at work, first tell the Product Owner: wrap up. Then open PowerShell from the Start menu and run: "
            f"wsl --terminate {name}   In Orca, go to Settings > Remote Orca servers and press Start or Connect beside Ubuntu. "
            "Come back to this chat and say: go on")


def after_restart():
    text = restart_orca()
    return f"{text[0].upper()}{text[1:]}" + ("" if this_computer.in_wsl() else ". Then run ./setup again")


def look_where_it_runs():
    """Orca may offer to make a bot in Windows, and there it finds none of the crew's tools."""
    return ("look at the line that says where the bot runs. If it names Windows or this computer, press Change and choose "
            "Ubuntu. A bot can't be moved afterwards")


def github_sign_in():
    by_hand = "" if crewcontrol.on_a_mac() else (" If no browser opens, go to https://github.com/login/device yourself and "
                                                 "type the code that the Ubuntu window shows.")
    return (f"In {terminal()}, type gh auth login and press Enter. Answer: GitHub.com, HTTPS, Yes, "
            f"Login with a web browser. Then follow the browser.{by_hand}")


# ---------------------------------------------------------------- asking other programs


def dig(data, *keys):
    for key in keys:
        data = data.get(key) if isinstance(data, dict) else None
    return data


def ask_gh():
    """Only the account in use matters. An older gh can't be asked for just that one."""
    command = ["gh", "auth", "status", "--hostname", "github.com"]
    answer = ask([*command, "--active"])
    return ask(command) if answer and "unknown flag" in answer[2] else answer


def python_version(path):
    """(3, 14), or None when it didn't say. Apple's stand-in counts as none, because it only opens a pop-up."""
    if crewcontrol.on_a_mac() and path == "/usr/bin/python3" and not has_apple_tools():
        return (0,)
    answer = ask([path, "-I", "-c", "import sys; print('%d.%d' % sys.version_info[:2])"])
    return version_of(answer[1]) if answer else None


def python_here():
    """The version of plain `python3`, which is what the bots call. (0,) when there is none."""
    found = this_computer.which("python3")
    return python_version(found) if found else (0,)


def own_shell():
    return os.environ.get("SHELL") or ("/bin/zsh" if crewcontrol.on_a_mac() else "/bin/bash")


def new_chats():
    """What a chat that Orca starts later finds: {"python": its version, "claude": is it there}, each None when unknown.
    Orca takes the PATH from the person's own shell, asked like this."""
    env = {k: v for k, v in os.environ.items() if k in ("HOME", "USER", "LOGNAME", "SHELL", "TMPDIR", "LANG")}
    answer = ask([own_shell(), "-ilc", "command -v python3; command -v claude; echo crew-end"],
                 {**env, "PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "TERM": "dumb"})
    if not answer or "crew-end" not in answer[1]:
        return {"python": None, "claude": None}
    lines = [line.strip() for line in answer[1].partition("crew-end")[0].split("\n")]

    def path_of(program):
        """Its path, "" when it isn't there, or None when the shell said something else, such as an alias."""
        paths = [line for line in lines if line.startswith("/") and line.endswith(f"/{program}")]
        if paths and this_computer.on_windows_drive(paths[-1]):
            return ""
        return paths[-1] if paths else None if any(program in line for line in lines) else ""

    python, claude = path_of("python3"), path_of("claude")
    return {"python": python_version(python) if python else None if python is None else (0,),
            "claude": None if claude is None else bool(claude)}


def ask_everything(orca):
    """Every outside question at once, so the slowest one decides how long this takes."""
    commands = {
        "claude": [this_computer.which("claude") or str(CLAUDE_HOME), "auth", "status"],
        "codex": ["codex", "login", "status"],
    }
    if has_git():       # Apple's stand-in would open a pop-up
        commands |= {
            "git_name": ["git", "config", "user.name"],
            "git_email": ["git", "config", "user.email"],
        }
    if orca:
        commands |= {
            "version": [orca, "--version"],
            "status": [orca, "status", "--json"],
            "bots": [orca, "bot", "list", "--json"],
            "accounts": [orca, "account", "list", "--json"],
            "automations": [orca, "automations", "list", "--json"],
            "linear": [orca, "linear", "team", "list", "--workspace", "all", "--json"],
        }
    questions = {"gh": ask_gh, "python": python_here, "new_chats": new_chats,
                 **{name: partial(ask, command) for name, command in commands.items()}}
    with ThreadPoolExecutor(len(questions)) as pool:
        return dict(zip(questions, pool.map(lambda question: question(), questions.values())))


# ---------------------------------------------------------------- the checks


def has_apple_tools():
    done = ask(["xcode-select", "-p"])
    return bool(done) and done[0] == 0


def has_git():
    found = this_computer.which("git")
    return has_apple_tools() if crewcontrol.on_a_mac() and found == "/usr/bin/git" else bool(found)


def find_orca():
    """(the orca command or None, is the app here). On a PC the app is in Windows, out of sight."""
    if not crewcontrol.on_a_mac():
        found = this_computer.orca()
        return found, bool(found)
    inside = [app / "Contents" / "Resources" / "bin" / "orca" for app in ORCA_APPS if app.is_dir()]
    found = shutil.which("orca") or next((str(path) for path in inside if path.exists()), None)
    return found, bool(inside or found)


def version_of(text):
    found = re.match(r"\s*v?(\d+(?:\.\d+)+)", text or "")
    return tuple(int(part) for part in found[1].split(".")) if found else None


def older(one, other):
    size = max(len(one), len(other))
    return one + (0,) * (size - len(one)) < other + (0,) * (size - len(other))


def python_step(said):
    here, new = said["python"], said["new_chats"]["python"]
    needs = f"The crew needs {'.'.join(map(str, OLDEST_PYTHON))} or newer"
    shown = {version: ".".join(map(str, version)) for version in (here, new) if version}
    if here is None:
        return Step("python", f"Python: couldn't check its version. {needs}", "todo", "you",
                    f"Run ./setup again. If it stays like this: {get_python()}")
    if older(here, OLDEST_PYTHON) and new and not older(new, OLDEST_PYTHON):
        return Step("python", f"Python {shown[new]} is installed, but Orca doesn't use it yet", "todo", "you",
                    after_restart())
    for version in (here, new):
        if version and older(version, OLDEST_PYTHON):
            title = f"The bots would use Python {shown[version]}, which is too old" if any(version) else \
                "The bots can't find Python"
            return Step("python", f"{title}. {needs}", "todo", "you", get_python())
    return Step("python", f"Python {shown[here]} is there"
                + ("" if new else ". Couldn't check whether new chats in Orca find it too"), "done")


def folder_step():
    main = install_bots.main_copy()
    if main:
        return Step("folder", "This is a temporary copy of CrewControl. The bots need the main folder", "todo", "agent",
                    f"cd {shlex.quote(str(main))} && ./setup")
    if this_computer.on_windows_drive(ROOT):
        return Step("folder", "CrewControl is on a Windows drive. The crew's files can get damaged there, because Windows "
                    "doesn't keep two bots from writing at the same time", "todo", "you",
                    "Get CrewControl again, this time inside Ubuntu. Run in the Ubuntu window: cd ~ && git clone "
                    "<CrewControl's GitHub address>   Then add that new folder to Orca, and say there: Set up the crew")
    home = Path.home().resolve()
    if any(ROOT.is_relative_to(place) for place in (Path("/tmp"), Path("/private/tmp"), Path("/private/var/folders"),
                                                    home / "Downloads", home / ".Trash")):
        return Step("folder", "CrewControl is in a folder that gets cleaned up. The bots stop working when it's gone",
                    "optional", "you", "Move the CrewControl folder to a place where it can stay, add it to Orca again, "
                                       "and say there: Set up the crew")
    return Step("folder", "CrewControl is in a folder that stays", "done")


def orca_step(orca, installed, said):
    wanted = install_bots.CREW["orca"]
    if not installed and not crewcontrol.on_a_mac():
        return Step("orca", "Orca can't be reached from here", "todo", "you",
                    "Install Orca in Windows, from https://orca.dev, and open it. Add the CrewControl folder that's inside "
                    "Ubuntu to it, on the WSL host. Then open a chat in that project and say there: Set up the crew. "
                    "It has to be a chat in Orca, because an Ubuntu window of your own can't reach Orca")
    if not installed:
        return Step("orca", "Orca isn't installed", "todo", "you", "Get it from https://orca.dev and open it")
    if not orca:
        return Step("orca", "Orca is installed, but its command wasn't found", "todo", "you",
                    "Open Orca. Then Settings > General > Command line: turn on the orca command")
    status, _code = result_of(said["status"])
    reachable = dig(status, "runtime", "reachable")     # the exit code is 0 even when Orca is stopped
    if reachable is False and not dig(status, "app", "running"):
        if not crewcontrol.on_a_mac():
            return Step("orca", "Orca isn't running", "todo", "you", "Open Orca in Windows. If Ubuntu doesn't connect "
                        "by itself, go to Settings > Remote Orca servers and press Start or Connect beside Ubuntu. Then run ./setup again")
        return Step("orca", "Orca isn't running", "todo", "agent", "orca open" if shutil.which("orca") else
                    f"{shlex.quote(orca)} open")
    if reachable is not True:
        return Step("orca", "Orca: couldn't check. It didn't answer", "todo", "you",
                    "Open Orca, or restart it if it's open. Then run ./setup again")
    shown = dig(status, "runtime", "appVersion")
    have = version_of(shown if isinstance(shown, str) else None) or version_of((said["version"] or (1, "", ""))[1])
    if not have:
        return Step("orca", f"Orca is running. Couldn't check its version, and the crew needs {wanted}", "todo", "you",
                    f"In Orca's menu: Check for Updates. You need {wanted} or newer")
    number = ".".join(map(str, have))
    if older(have, version_of(wanted)):
        return Step("orca", f"Orca {number} is too old. The crew needs {wanted} or newer", "todo", "you",
                    "In Orca's menu: Check for Updates")
    if crewcontrol.on_a_mac() and not shutil.which("orca"):
        return Step("orca", "Orca is running, but the orca command isn't switched on", "todo", "you",
                    "In Orca: Settings > General > Command line: turn on the orca command")
    return Step("orca", f"Orca {number} is running", "done")


def git_steps(said):
    if not has_git():
        return [Step("git", "git isn't installed", "todo", "you",
                     "Run in the Ubuntu window: sudo apt update && sudo apt install -y git   It asks for your Ubuntu password"
                     if not crewcontrol.on_a_mac() else
                     "Run this in a terminal and press Install in the window that opens: xcode-select --install")]
    steps = [Step("git", "git is installed", "done")]
    answers = said["git_name"], said["git_email"]
    if not all(answers):
        steps.append(Step("git-name", "The name git puts on your work: couldn't check", "optional", "agent", AGAIN))
    elif any(code or not name.strip() for code, name, _err in answers):
        mac = crewcontrol.on_a_mac()        # Ubuntu's git refuses to save anything without a name
        steps.append(Step("git-name", "git doesn't know your name. Without it, saved work carries this Mac's account name" if mac else
                          "git doesn't know your name. Without it, the crew can't save its work", "optional" if mac else "todo", "you",
                          'git config --global user.name "Your name" && git config --global user.email "you@example.com"'))
    return steps


def github_step(said):
    if not this_computer.which("gh") and not crewcontrol.on_a_mac():
        return Step("github", "The GitHub command isn't installed", "todo", "you",
                    "Run in the Ubuntu window: sudo apt update && sudo apt install -y gh   It asks for your Ubuntu password. "
                    f"{github_sign_in()}")
    if not this_computer.which("gh"):
        return Step("github", "The GitHub command isn't installed", "todo", "you",
                    "Go to https://github.com/cli/cli/releases/latest, download the file that ends in _macOS_universal.pkg "
                    f"and open it. {github_sign_in()}")
    answer = said["gh"]
    if answer and answer[0] == 0:
        return github_permission(answer[1] + answer[2])
    if says_signed_out(answer):
        return Step("github", "Not signed in to GitHub", "todo", "you", github_sign_in())
    # gh calls a good sign-in invalid when there's no internet, so don't repeat what it says.
    return Step("github", "GitHub: couldn't check the sign-in", "todo", "you",
                f"Check the internet connection and run ./setup again. If that doesn't help: {github_sign_in()}")


def github_permission(text):
    """The crew adds each app's automatic checks to GitHub, and that takes the permission called workflow."""
    fix = f"In {terminal()}: gh auth refresh -h github.com -s workflow. Then follow the browser."
    lines = [line for line in text.splitlines() if "token scopes:" in line.lower()]
    allowed = ["'workflow'" in line for line in lines if "'" in line]
    if allowed and all(allowed):
        return Step("github", "Signed in to GitHub", "done")
    if allowed and not any(allowed):
        return Step("github", "Signed in to GitHub, but not allowed to add automatic checks to an app", "todo", "you", fix)
    return Step("github", "Signed in to GitHub. Couldn't check whether it may add automatic checks to an app", "optional",
                "you", f"Only if GitHub refuses them later. {fix}")


def says_signed_out(answer):
    return bool(answer) and "not logged in" in (answer[1] + answer[2]).lower()


def orca_account(said, agent):
    """Orca can hold its own sign-ins, next to the one on this computer."""
    return bool(dig(result_of(said.get("accounts"))[0], agent, "accounts"))


def orca_reads_usage(said, agent):
    """It only can with a sign-in that works. Good enough when the agent itself doesn't answer."""
    return dig(result_of(said.get("accounts"))[0], "rateLimits", agent, "status") == "ok"


def path_fix():
    """Claude's installer doesn't change PATH itself. This is the line from its help page, for the person's shell."""
    line = """echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/"""
    shell = Path(own_shell()).name
    if shell == "zsh":
        return f"Run in {terminal()}: {line}.zshrc   Then {restart_orca()}."
    if shell == "bash" and not crewcontrol.on_a_mac():
        return f"Run in {terminal()}: {line}.bashrc   Then {restart_orca()}."
    if shell == "bash":     # it reads only the first of these that exists
        files = [name for name in (".bash_profile", ".bash_login", ".profile") if (Path.home() / name).exists()]
        return f"Run in a terminal: {line}{(files or ['.bash_profile'])[0]}   Then {restart_orca()}."
    return f"Add ~/.local/bin to the PATH of your shell, {shell}. Then {restart_orca()}."


def claude_step(said):
    if not this_computer.which("claude") and CLAUDE_HOME.exists():
        if said["new_chats"]["claude"]:
            return Step("claude", "Claude Code is installed, but Orca doesn't use it yet", "todo", "you",
                        after_restart())
        return Step("claude", f"Claude Code is installed, but {'your Mac' if crewcontrol.on_a_mac() else 'Ubuntu'} doesn't find it by its name", "todo", "you", path_fix())
    if not this_computer.which("claude"):
        return Step("claude", "Claude Code isn't installed", "todo", "you",
                    f"Run in {terminal()}: curl -fsSL https://claude.ai/install.sh | bash   Then run ./setup again")
    try:
        signed_in = json.loads(said["claude"][1])["loggedIn"]
    except (TypeError, ValueError, KeyError):
        signed_in = None
    if signed_in is True or orca_account(said, "claude") or (signed_in is None and orca_reads_usage(said, "claude")):
        return Step("claude", "Signed in to Claude", "done")
    if signed_in is False:
        return Step("claude", "Not signed in to Claude", "todo", "you", f"Run in {terminal()}: claude auth login")
    return Step("claude", "Claude: couldn't check the sign-in", "todo", "you",
                f"Run ./setup again. If that doesn't help, run in {terminal()}: claude auth login")


def codex_step(said):
    without = "Or do without: Claude then gives the second opinion too"
    if not this_computer.which("codex"):
        inside = "" if crewcontrol.on_a_mac() else ", the one for Linux, install it in the Ubuntu window"
        return Step("codex", "Codex, for second opinions, isn't installed", "optional", "you",
                    f"Get it from https://developers.openai.com/codex{inside} and sign in. {without}")
    answer = said["codex"]
    signed_out = says_signed_out(answer)
    if (answer and answer[0] == 0) or orca_account(said, "codex") or (not signed_out and orca_reads_usage(said, "codex")):
        return Step("codex", "Signed in to Codex, for second opinions", "done")
    if signed_out:
        return Step("codex", "Not signed in to Codex, for second opinions", "optional", "you",
                    f"Run in {terminal()}: codex login. {without}")
    return Step("codex", "Codex: couldn't check the sign-in", "optional", "you", f"Run in {terminal()}: codex login status. {without}")


def offer_prompt(bots_dir):
    """For the contact bot's chat. The bot may not have its instructions yet, so everything it needs is here."""
    plan = [python_command(), str(ROOT / "scripts" / "install_bots.py")]
    if bots_dir != install_bots.DEFAULT_BOTS_DIR:
        plan += ["--bots-dir", str(bots_dir)]
    first = f"to do this on each one: {look_where_it_runs()}. Then tell me " if this_computer.in_wsl() else ""
    return (f"Please propose the rest of my crew. First run this. It only prints commands:\n\n"
            f"{shlex.join([*plan, 'plan'])}\n\n"
            "Then run every `orca bot create --offer` command it printed, one at a time, exactly as printed. "
            "Skip the lines that start with #. Each command puts a card in this chat. Don't change anything else, "
            "and don't create a bot any other way. If a command fails, show me its exact message and go on with the "
            f"next one. When all the cards are here, tell me {first}to press Create bot on each one, and then to go back to "
            "the chat where I'm setting up the crew.")


def bot_steps(said, bots_dir, orca_ready):
    """Names that are taken, the contact bot, the others, their instructions, and their models."""
    listed = bots_in(said.get("bots"))
    switched_off = result_of(said.get("bots"))[1] == "bots_disabled"
    folders = install_bots.installed_dirs(bots_dir, listed)
    names = {bot["name"] for bot in listed.values()} if listed is not None else set(folders)
    agents = {bot["name"]: bot.get("agent") for bot in (listed or {}).values()}
    theirs = [name for name in BOTS if name in folders and not install_bots.is_ours(name, folders[name])]
    found = {name: folder for name, folder in folders.items() if name in BOTS and name not in theirs}
    near = install_bots.lookalikes(names)
    if CONTACT not in names and CONTACT not in near:      # it's named by hand, so "Product Owner" is likely
        near |= {CONTACT: name for name in names if re.sub(r"[\W_]", "", name).lower() == CONTACT.lower()
                 and name in folders and install_bots.is_ours(CONTACT, folders[name])}
    lost = [name for name in BOTS if name in names and name not in folders]
    missing = [name for name in BOTS if name not in names and name not in near]
    waiting = "blocked" if not orca_ready else "todo"
    look_first = f"{look_where_it_runs()}." if this_computer.in_wsl() else ""
    steps = name_steps(theirs, near, folders, waiting)

    if switched_off:
        contact = Step("contact", "Bots are switched off in Orca", waiting, "you",
                       "In Orca: Settings > Bots > Enable bots. Then run ./setup again")
    elif CONTACT in found and listed is None:
        contact = Step("contact", f"The {CONTACT} bot: couldn't check with Orca. It does have a folder", waiting, "agent",
                       AGAIN)
    elif CONTACT in found:
        contact = Step("contact", f"The {CONTACT} bot is there", "done")
    elif CONTACT in lost:
        contact = Step("contact", f"The {CONTACT} bot's folder isn't in {bots_dir}", "blocked")
    elif CONTACT in missing:
        contact = Step("contact", f"The {CONTACT} bot isn't there yet", waiting, "you",
                       "In Orca, open Bots in the sidebar and press New bot. Not Skip: that switches bots off. Fill in:\n"
                       f"Name: {CONTACT}\nIdentity, exactly this: {install_bots.purpose(BOTS[CONTACT][0])}\n"
                       "Link to a project: None (standalone)\nAgent: Claude Code\n"
                       f"{f'First {look_first} ' if look_first else ''}Then press Create. If the bot says hello, don't answer yet.")
    else:
        contact = Step("contact", f"The {CONTACT} bot. Its name is taken", "blocked")

    count = f"{len(found)} of {len(BOTS)} bots"
    if switched_off:
        crew = Step("crew", "The other bots", "blocked")
    elif lost:
        crew = Step("crew", f"{count}. Orca has {', '.join(lost)} too, but not in {bots_dir}", waiting, "agent",
                    "Find the bots' folders and run: ./setup --bots-dir <the folder they are in>")
    elif CONTACT not in found:
        crew = Step("crew", f"The other {len(BOTS) - 1} bots. The {CONTACT} proposes the ones that are missing", "blocked")
    elif missing:
        crew = Step("crew", f"{count}. Still missing: {', '.join(missing)}", waiting, "you",
                    (f"Paste the text below in the {CONTACT}'s chat. On each card, first {look_first} Then press Create bot:" if look_first else
                     f"Paste this in the {CONTACT}'s chat, then press Create bot on each card:") + f"\n\n{offer_prompt(bots_dir)}")
    elif len(found) < len(BOTS):
        crew = Step("crew", f"{count}. The other names are taken", "blocked")
    elif listed is None:
        crew = Step("crew", f"The crew: couldn't check with Orca. {count} have a folder", waiting, "agent", AGAIN)
    else:
        crew = Step("crew", f"All {len(BOTS)} bots are there", "done")

    return [*steps, contact, crew, soul_step(found, bots_dir, listed is not None), model_step(found, agents)]


def name_steps(theirs, near, folders, waiting):
    """Bots that aren't the crew's, or are nearly named right. The person decides: they may be somebody's own work."""
    if not theirs and not near:
        return []
    misspelled = [name for ours, name in near.items() if name in folders and install_bots.is_ours(ours, folders[name])]
    lines = [f'Rename your own bot "{name}" to something else. Or, if the crew may have it, tell the agent, who runs: '
             f"./setup --yes --replace {name}. Its old instructions are kept as a backup." for name in theirs]
    if CONTACT in theirs:       # made by hand, so it may well be the crew's, with another text under Identity
        lines[theirs.index(CONTACT)] = (
            f'"{CONTACT}" has another text under Identity than the crew\'s. If you just made it for the crew, that\'s fine: '
            f"say yes to the agent, who runs: ./setup --yes --replace {CONTACT}. That puts the crew's text in, and keeps the "
            "old one as a backup. If it's a bot of your own, rename it to something else.")
    for ours, name in near.items():
        lines.append(f'Rename "{name}" to exactly {ours}.' if name in misspelled else
                     f'Rename your own bot "{name}" to something else. Orca sees no difference between {name} and {ours}.')

    def quoted(names):
        return ", ".join(f'"{name}"' for name in names)

    taken = [*theirs, *(name for name in near.values() if name not in misspelled)]
    titles = [f"The crew needs the name of a bot you already have: {quoted(taken)}"] if taken else []
    titles += [f"The name of a crew bot isn't written exactly right: {quoted(misspelled)}"] if misspelled else []
    return [Step("names", ". ".join(titles), waiting, "you",
                 "In Orca, under Bots:\n" + "\n".join(lines) if len(lines) > 1 else f"In Orca, under Bots: {lines[0]}")]


def soul_step(found, bots_dir, orca_answered):
    states = {name: install_bots.state_of(name, found) for name in BOTS if name in found}
    fine = [name for name, state in states.items() if state == "up to date"]
    unreadable = [name for name, state in states.items() if state == "settings can't be read"]
    title = f"Instructions and safety rules: {len(fine)} of {len(BOTS)} bots have the latest"
    if not orca_answered:       # `./setup --yes` would install nothing
        return Step("souls", title, "blocked")
    if unreadable:
        return Step("souls", f"{title}. The settings of {', '.join(unreadable)} can't be read", "todo", "agent",
                    f"Fix {found[unreadable[0]] / '.claude' / 'settings.json'}, then run ./setup --yes")
    if len(fine) < len(states):
        if install_bots.main_copy() and bots_dir == install_bots.DEFAULT_BOTS_DIR:
            return Step("souls", title, "blocked")
        extra = "" if bots_dir == install_bots.DEFAULT_BOTS_DIR else f" --bots-dir {shlex.quote(str(bots_dir))}"
        return Step("souls", title, "todo", "agent", f"./setup --yes{extra}")
    return Step("souls", title, "done" if len(fine) == len(BOTS) else "blocked")


def model_step(found, agents):
    """Orca shows which agent a bot runs on. It doesn't show the model or the effort."""
    if not found:
        return Step("models", "The bots' models", "blocked")
    models = crewcontrol.load_profile(install_bots.DEFAULT_PROFILE).models
    wrong = [name for name in BOTS if name in found and agents.get(name) not in (None, models[BOTS[name][1]].agent)]
    name = wrong[0] if wrong else CONTACT
    want = models[BOTS[name][1]]
    command = shlex.join(["orca", "bot", "set", "--bot", name, "--agent", want.agent, "--model", want.name,
                          "--effort", want.effort])
    if wrong:
        return Step("models", f"On another agent than the crew's default: {', '.join(wrong)}", "optional", "agent",
                    f"Only if that wasn't on purpose: {command}")
    return Step("models", "The bots' models: couldn't check, because Orca doesn't show them", "optional", "agent",
                f"The cards propose the right ones. The {CONTACT} was made by hand, so to be sure: {command}")


def automation_steps(said, crew_ready, apps):
    """An automation with an old path fails without a word, and then nobody notices work that got stuck.
    new_project.py prints the new ones, but only once the app's own paths are right, so that goes first."""
    if said.get("automations") is None and not crew_ready:
        return []
    listed = dig(result_of(said.get("automations"))[0], "automations")
    if not isinstance(listed, list):
        return [Step("automations", "The crew's regular checks: couldn't check", "optional", "agent", AGAIN)]
    elsewhere, here = {}, 0
    for automation in listed:
        command = dig(automation, "precheck", "command")
        try:
            words = shlex.split(command) if isinstance(command, str) else []
        except ValueError:
            words = command.split()
        for found in filter(None, map(CREW_CHECK.fullmatch, words)):
            folder = Path(found[1])
            if folder.resolve() == ROOT:
                here += 1
            else:
                elsewhere.setdefault(folder, []).append(automation)
            break
    if install_bots.main_copy() or not (elsewhere or here):
        return []
    if not elsewhere:
        return [Step("automations", f"The crew's regular checks run from this folder: {here}", "done")]
    places = ", ".join(f"{folder}{'' if folder.is_dir() else ' (gone)'}" for folder in elsewhere)
    count = sum(map(len, elsewhere.values()))
    which = "\n".join(f"{automation.get('name')}: orca automations remove {automation.get('id')}"
                      for group in elsewhere.values() for automation in group)
    return [Step("automations", f"{count} of the crew's regular checks use{'s' * (count == 1)} another CrewControl folder: "
                 f"{places}", "todo" if crew_ready and apps.state != "todo" else "blocked", "agent",
                 "After the person's yes, remove these and create them again with the commands that new_project.py prints "
                 f"(docs/runbook.md, Moving):\n{which}")]


def update_steps(said, crew_ready):
    """The automation that keeps this folder up to date. Switched off in Orca is the person's own choice."""
    listed = dig(result_of(said.get("automations"))[0], "automations")
    if not crew_ready or install_bots.main_copy() or not isinstance(listed, list) or not update.repository():
        return []
    script = str(ROOT / "scripts" / "update.py")
    ours = [automation for automation in listed if script in (dig(automation, "precheck", "command") or "")]
    if any(automation.get("enabled") is not False for automation in ours):
        return [Step("updates", "The crew updates itself", "done")]
    if ours:
        return [Step("updates", "The crew's automatic updates are switched off", "optional", "agent",
                     f"Only if the person wants them: orca automations edit {ours[0].get('id')} --enabled")]
    return [Step("updates", "The crew doesn't update itself yet", "todo", "agent",
                 "Tell the person: from now on the crew looks for a new version every hour and installs it by itself, so whoever "
                 "looks after CrewControl on GitHub can change what the crew does on this computer. If that's all right, run "
                 f"this. If it isn't, add --disabled to it:\n{update.automation()}")]


def linear_step(said):
    connect = "In Orca: Settings > Integrations > Linear. You can also do this later, for each app"
    result, code = result_of(said.get("linear"))
    teams = dig(result, "teams")
    if isinstance(teams, list) and teams:
        spaces = len({dig(team, "workspace", "id") for team in teams})
        broken = ". Another one couldn't be read" if dig(result, "meta", "workspaceErrors") else ""
        return Step("linear", f"Linear is connected: {spaces} workspace{'s' * (spaces != 1)}{broken}", "done")
    if code == "linear_not_connected" or (teams == [] and not dig(result, "meta", "workspaceErrors")):
        return Step("linear", "Linear isn't connected", "optional", "you", connect)
    return Step("linear", "Linear: couldn't check", "optional", "you", connect)


MOVED, LOST, WRONG = "moved", "lost", "wrong"
APP_TITLES = {
    MOVED: "CrewControl was moved, and {} still points to the old folder",
    LOST: "The crew can't find the files of {}",
    WRONG: "The crew can't work on {}, because of a mistake in the settings",
}


def app_problem(facts, local):
    """What stops the crew from working on this app: (kind, what to do), or None. The crew's scripts refuse such an app
    without telling the person."""
    try:
        text = facts.read_text(encoding="utf-8")
    except OSError:
        return LOST, f"{facts} isn't there. Correct the path in .local/projects.md, or remove the row"
    profile = projects.profile_in(text)
    if profile is None:
        return WRONG, f'{facts} has no line "- Profile: <path>"'
    if profile.parent.name == ".local" and profile.parent.resolve() != local.resolve():
        return MOVED, (f"{facts} still points to {profile.parent.parent}. Change the old paths in it to the ones here "
                       "(docs/runbook.md, Moving)")
    if not profile.exists():
        return LOST, f"{profile} isn't there. {facts} points to it"
    try:
        settings = crewcontrol.load_profile(profile)
    except crewcontrol.PolicyError as error:
        return WRONG, f"{profile}: {error}"
    # A paused app may still be waiting for its Linear workspace.
    problem = None if settings.paused else projects.linear_problem(profile, settings)
    return (WRONG, problem) if problem else None


def project_step(local):
    path = local / "projects.md"
    rows = [line for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("|")] if path.exists() else []
    problems = {}
    for row in rows[2:]:        # after the heading and the line under it
        name, facts = projects.facts_of(row) or ("?", None)
        problem = app_problem(facts.expanduser(), local) if facts else (WRONG, f"{path} has an empty row")
        if problem:
            problems[name] = problem
    if problems:
        titles = [title.format(", ".join(names)) for kind, title in APP_TITLES.items()
                  if (names := [name for name, problem in problems.items() if problem[0] == kind])]
        return Step("projects", ". ".join(titles), "todo", "agent",
                    "Correct this:\n" + "\n".join(problem[1] for problem in problems.values()))
    count = max(len(rows) - 2, 0)
    if count:
        return Step("projects", f"{count} app{'s' * (count != 1)} set up", "done")
    return Step("projects", "No apps yet", "optional", "you",
                f'Open a chat with the {CONTACT} and say: "I have an idea for a new app." Then tell it your idea.')


def look(bots_dir, local):
    orca, installed = find_orca()
    said = ask_everything(orca)
    first = orca_step(orca, installed, said)
    bots = bot_steps(said, bots_dir, first.state == "done")
    apps = project_step(local)
    crew_ready = all(step.state == "done" for step in bots if step.id == "crew")
    return [python_step(said), folder_step(), first, *git_steps(said), github_step(said), claude_step(said),
            codex_step(said), *bots, apps, *automation_steps(said, crew_ready, apps), *update_steps(said, crew_ready),
            linear_step(said),
            Step("settings", "Orca's settings: couldn't check, because Orca doesn't show them", "optional", "you",
                 "Go through the short list in SETUP.md, step 4, once")]


def pick_next(steps):
    """What an agent can do goes first, so the person is asked as little as possible."""
    todo = [step for step in steps if step.state == "todo"]
    first = [step for step in todo if step.who == "agent"] or todo
    if first:
        return first[0]
    return next((step for step in steps if step.id == "projects" and step.state == "optional"), None)


# ---------------------------------------------------------------- showing it


def show(steps, following):
    ready = all(step.state in ("done", "optional") for step in steps)
    lines = ["The crew is ready" if ready else "The crew isn't ready yet"]
    for state, heading, mark in (("done", "Done", "✓"), ("todo", "To do", "•"), ("blocked", "Waits for the steps above", "…"),
                                 ("optional", "Optional", "○")):
        group = [step for step in steps if step.state == state]
        if group:
            lines += ["", heading]
        for step in group:
            lines.append(f"  {mark} {step.title}")
            if step.do and step is not following:
                lines.append(f"      {'You' if step.who == 'you' else 'Agent'}: {step.do.splitlines()[0]}")
    if not following:
        following = Step("", "Nothing left to set up", "done", "you", f"Tell the {CONTACT} what you want to make or fix next.")
    lines += ["", f"Next step · {'You' if following.who == 'you' else 'Agent'} · {following.title}", "", following.do]
    return "\n".join(lines)


def install(bots_dir, replace):
    """Give the crew's bots their instructions. Returns what happened, in plain lines, or None if it went wrong."""
    if install_bots.main_copy() and bots_dir == install_bots.DEFAULT_BOTS_DIR:
        return ["Nothing was installed. This is a temporary copy, and the bots would lose their files when it's removed."]
    orca, _installed = find_orca()
    listed = bots_in(ask([orca, "bot", "list", "--json"])) if orca else None
    if listed is None:
        return ["Nothing was installed. Orca didn't say which bots it has."]
    folders = install_bots.installed_dirs(bots_dir, listed)
    unneeded = install_bots.nothing_to_replace(replace, folders)
    before = {name: install_bots.state_of(name, folders) for name in BOTS}
    flags = [flag for name in replace for flag in ("--replace", name)]
    with contextlib.redirect_stdout(io.StringIO()):
        if install_bots.main(["--bots-dir", str(bots_dir), "install", "--yes", *flags], listed) == 2:
            return None
    lines = [f"{name}: has the latest instructions and safety rules now" for name in BOTS
             if before[name] != "up to date" and install_bots.state_of(name, folders) == "up to date"]
    lines += [f"{name}: left alone, because it isn't the crew's own bot" for name in BOTS
              if install_bots.state_of(name, folders) == install_bots.NOT_OURS]
    lines += [f"{folder}: left alone, because Orca has no bot for it" for folder in install_bots.left_behind(bots_dir, listed)]
    return [*unneeded, *(lines or ["Nothing to change."])]


def main(argv=None):
    parser = argparse.ArgumentParser(prog="./setup", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--yes", action="store_true", help="install the bots' instructions and safety rules")
    parser.add_argument("--json", action="store_true", help="print the list for an agent")
    parser.add_argument("--bots-dir", type=Path, default=install_bots.DEFAULT_BOTS_DIR,
                        help="where Orca keeps its bots (default ~/.orca/bots)")
    parser.add_argument("--local", type=Path, default=ROOT / ".local",
                        help="where the project list is kept (default .local here)")
    parser.add_argument("--replace", action="append", default=[], choices=BOTS, metavar="NAME",
                        help="with --yes: take over your own bot that has this name. Its instructions are backed up")
    args = parser.parse_args(argv)
    if args.replace and not args.yes:
        parser.error("--replace only works together with --yes")
    bots_dir = args.bots_dir.expanduser().absolute()
    try:
        if args.yes:
            changed = install(bots_dir, args.replace)
            if changed is None:
                return 2
            print("\n".join([*changed, ""]), file=sys.stderr if args.json else sys.stdout)
        steps = look(bots_dir, args.local.expanduser())
    except (crewcontrol.PolicyError, OSError, ValueError) as error:
        print(f"Set-up stopped: {error}", file=sys.stderr)
        return 2
    ready = all(step.state in ("done", "optional") for step in steps)
    following = pick_next(steps)
    if args.json:
        print(json.dumps({"ready": ready, "steps": [asdict(step) for step in steps],
                          "next": following.id if following else None}, indent=2, ensure_ascii=False))
    else:
        print(show(steps, following))
    return 0 if ready else 1


if __name__ == "__main__":
    sys.exit(main())
