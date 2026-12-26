#!/usr/bin/env python3
"""Set up a new project for the crew. Uses no AI.

    python3 scripts/new_project.py <folder> --name "Bill splitter" --repository owner/name \\
        --linear-team BILL --linear-workspace <id>
    python3 scripts/new_project.py publish <folder> --profile <profile>

The first one works on this computer only. It writes:
    <folder>/.crewcontrol/           an empty ledger, and project.md with the facts every bot reads
    <folder>/.gitignore              .crewcontrol/ added
    <folder>/.claude/settings.json   the block list added, for the coding workers
    .local/<name>.toml               the profile, paused until you switch it on
    .local/projects.md               a row, so the Product Owner knows the project

Then it prints the steps that are left, and who does them. A file that's already there
is never replaced, so it's safe to run again. It refuses in a temporary copy of
CrewControl (a git worktree), where .local/ would be lost. Without --linear-team, tickets are files
in plans/. With --no-codex, every bot runs on Claude. Exits 0 when done, 2 when refused.

`publish` puts the project on GitHub for the first time, after the owner's yes: a private
repository, a first commit with only the set-up files, and the production and staging
branches. The block list refuses pushes to those branches, and this is the one exception,
so it only ever works on an empty private repository. If it was cut off halfway, run it
again. Exits 0 when done, 1 when it got partway, 2 when refused with nothing changed online.
"""

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tomllib
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import crewcontrol  # noqa: E402
import install_bots  # noqa: E402
import projects  # noqa: E402
from save_docs import Repo, SaveError, reason_in  # noqa: E402

# The only files `publish` puts online. Anything else goes through a pull request.
SETTINGS = ".claude/settings.json"
SET_UP_FILES = re.compile(r"(readme|license|licence)(\.(md|txt|rst))?|\.gitignore|\.gitattributes|\.claude/settings\.json",
                          re.IGNORECASE)
# What a new project's folder may contain as well. Anything else means there's an app here.
FINE = re.compile(rf"{SET_UP_FILES.pattern}|\.git|\.ds_store|\.claude|\.crewcontrol", re.IGNORECASE)
REPOSITORY = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+")
PROJECTS = """# Projects the crew works on

The Product Owner starts here. Each project has a facts file: read it before any work, and link it in every handoff.

| Project | What it is | Facts |
|---|---|---|
"""
ROLL_CALL = "something that is yours needs a push. Do what your soul says for the roll-call automation."
PRECHECK_SECONDS = 120      # it asks GitHub and Orca; Orca's own limit is 60


CLAUDE_INSTEAD = "claude claude-sonnet-5-6 high"     # not the Architect's or the judge's model, so other eyes still look


class SetupError(Exception):
    pass


class Unfinished(Exception):
    """Something went wrong after the first change online."""


def slug_of(name):
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    slug = "-".join(re.findall(r"[a-z0-9]+", plain))
    if not slug:
        raise SetupError("The name needs at least one letter or number from a to z")
    return slug


def one_line(value, what):
    value = value.strip()
    if not value or not value.isprintable():
        raise SetupError(f"{what} must be one line of text")
    return value


def fill(text, section, key, value):
    """Set one value in the profile, keeping its comment. A commented-out setting is switched on."""
    shown = json.dumps(value, ensure_ascii=False)
    lines, current, header = text.splitlines(), "", None
    for number, line in enumerate(lines):
        found = re.fullmatch(r"(# ?)?\[([a-z_.]+)\]\s*(#.*)?", line)
        if found:
            current, header = found[2], number
            continue
        setting = re.fullmatch(rf'(?:# ?)?{key}\s*=\s*("[^"]*"|[^\s#]+)(\s*#.*)?', line)
        if setting and current == section:
            lines[number] = f"{key} = {shown}{setting[2] or ''}"
            if header is not None:
                lines[header] = re.sub(r"^# ?", "", lines[header])
            return "\n".join(lines) + "\n"
    if f"[{section}]" in lines:     # the section is there without this setting
        lines.insert(lines.index(f"[{section}]") + 1, f"{key} = {shown}")
    else:
        lines += ["", f"[{section}]", f"{key} = {shown}"]
    return "\n".join(lines) + "\n"


def new_profile(args):
    """The text of the profile, from the example's defaults."""
    settings = {
        ("", "project"): args.name,
        ("", "repository"): args.repository,
        ("", "paused"): True,
        # One project finding its feet: one builder at a time, every crew on.
        **{("crews", crew): True for crew in crewcontrol.CREWS},
        ("limits", "max_builders"): 1,
        ("limits", "max_open_prs"): 2,
        ("branches", "production"): args.production,
        ("branches", "staging"): args.staging,
    }
    if args.linear_team:
        settings["linear", "team"] = args.linear_team
    if args.linear_workspace:
        settings["linear", "workspace"] = args.linear_workspace
    if args.no_codex:
        settings |= {("models", role): CLAUDE_INSTEAD for role, model in crewcontrol.DEFAULT_MODELS.items()
                     if model.startswith("codex ")}
        settings |= {(f"models.{level}", role): CLAUDE_INSTEAD for level, models in crewcontrol.DEFAULT_LEVELS.items()
                     for role, model in models.items() if model.startswith("codex ")}
    text = (ROOT / "examples" / "profile.toml").read_text(encoding="utf-8")
    text = text.replace("# CrewControl profile for Example app", f"# CrewControl profile for {args.name}")
    for (section, key), value in settings.items():
        text = fill(text, section, key, value)
    data = tomllib.loads(text)
    crewcontrol.parse_profile(data)
    for (section, key), value in settings.items():
        found = data
        for part in section.split(".") if section else ():
            found = found[part]
        if found[key] != value:
            raise SetupError(f"{key} couldn't be set in the profile. Check examples/profile.toml")
    return text


def project_facts(values):
    """templates/project.md, filled in."""
    text = (ROOT / "templates" / "project.md").read_text(encoding="utf-8")
    text = re.sub(r"\A<!--.*?-->\s*", "", text, flags=re.DOTALL)
    return re.sub(r"<([a-z ]+)>", lambda found: values.get(found[1], found[0]), text)


def tickets_line(linear):
    if linear and linear.workspace:
        return (f"in Linear, team `{linear.team}`, workspace `{linear.workspace}`. Always give the ticket key, and add "
                f"`--workspace {linear.workspace}` to every `orca linear` command: another app can have the same keys.")
    if linear:
        return f"in Linear, team `{linear.team}`. Use `orca linear`, and always give the ticket key."
    return ("there is no Linear here, by the owner's choice. Write each ticket as `plans/<slug>-<KEY>.md` in the project folder, "
            "from `templates/ticket.md`.")


def write_new(path, text):
    """Write a file unless it exists. Says which."""
    if path.exists():
        print(f"Kept     {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print(f"Created  {path}")


def add_ignore(path):
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if {".crewcontrol/", ".crewcontrol", "/.crewcontrol/", "/.crewcontrol"} & set(text.split("\n")):
        print(f"Kept     {path}")
        return
    gap = "\n" if text and not text.endswith("\n") else ""
    path.write_text(f"{text}{gap}.crewcontrol/\n", encoding="utf-8")
    print(f"Added    .crewcontrol/ to {path}")


def add_row(path, name, about, facts):
    """Add the project under the last row of the table."""
    text = path.read_text(encoding="utf-8") if path.exists() else PROJECTS
    if re.search(rf"(?<!\S){re.escape(str(facts))}(?!\S)", text):
        print(f"Kept     {path}")
        return
    lines = text.splitlines()
    rows = [number for number, line in enumerate(lines) if line.startswith("|")]
    if not rows:
        lines += ["", "| Project | What it is | Facts |", "|---|---|---|"]
    cells = " | ".join(cell.replace("|", "\\|") for cell in (name, about, str(facts)))
    lines.insert(rows[-1] + 1 if rows else len(lines), f"| {cells} |")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Added    {name} to {path}")


def check(folder, profile_path, args):
    """Refuse anything that isn't a new project, before a single file is written."""
    facts = folder / ".crewcontrol" / "project.md"
    if folder.exists() and not folder.is_dir():
        raise SetupError(f"{folder} isn't a folder")
    if facts.exists():      # set up before, so its code is the crew's own
        if f"- Profile: {profile_path}\n" not in facts.read_text(encoding="utf-8"):
            raise SetupError(f"{folder} is already set up with a different profile. See {facts}")
        return
    if folder.is_dir():
        code = sorted(entry.name for entry in folder.iterdir() if not FINE.fullmatch(entry.name))
        if code:
            raise SetupError(f"{folder} already has something in it ({', '.join(code[:3])}). To take over an existing "
                             "app, see takeover/GUIDE.md. For a new one, only a README, a license or a .gitignore is fine")
    if profile_path.exists() and crewcontrol.load_profile(profile_path).repository != args.repository:
        raise SetupError(f"{profile_path} belongs to another project. Choose a different --name")


def check_linear(local, profile_path, team, workspace):
    """Each app has its own Linear workspace, so refuse one that another app on this computer uses."""
    for path in sorted(local.glob("*.toml")):
        if path == profile_path:
            continue
        try:
            other = crewcontrol.load_profile(path)
        except (crewcontrol.PolicyError, OSError, ValueError) as error:
            print(f"Note     {path} can't be read, so nobody checked that it uses another Linear workspace ({error})")
            continue
        used = other.linear
        if used is None:
            continue
        if workspace and used.workspace == workspace:
            raise SetupError(f"{other.project} already uses that Linear workspace, and each app needs its own. "
                             f"Make one for this app, or leave out --linear-workspace to get the steps. See {path}")
        if used.team.casefold() == team.casefold() and not workspace:
            raise SetupError(f"{other.project} already uses the Linear team {used.team}. Choose another key, from this "
                             f"app's name. See {path}")
        if used.team.casefold() == team.casefold() and not used.workspace:
            raise SetupError(f"{other.project} uses a Linear team {used.team} too, and its profile doesn't say in which "
                             f"workspace. Add workspace under [linear] in {path} first")


def python_command():
    """A full path to this Python that survives an update, when there is one."""
    found = shutil.which("python3")
    return found if found and Path(found).resolve() == Path(sys.executable).resolve() else sys.executable


def automations(slug, name, profile, ledger):
    """The review sweep and the two roll calls, as commands to paste."""
    facts = ledger.with_name("project.md")

    def command(kind, bot, every, script, *rest, prompt):
        precheck = shlex.join([python_command(), str(ROOT / "scripts" / script), str(profile), str(ledger), *rest])
        return shlex.join(["orca", "automations", "create", "--name", f"{slug}-{kind}", "--bot", bot,
                           "--trigger", f"*/{every} * * * *", "--precheck", precheck,
                           "--precheck-timeout", str(PRECHECK_SECONDS), "--prompt", prompt])
    return [
        command("review-sweep", "Reviewer", 30, "review_waiting.py",
                prompt=f"Sweep, {name}: review open pull requests whose current version has no verdict and "
                       f"no review under way in the ledger. Project facts: {facts}"),
        command("roll-call", "ProjectManager", 10, "roll_call.py", "--for", "ProjectManager", "--stalled",
                prompt=f"Roll call, {name}: {ROLL_CALL} Project facts: {facts}"),
        command("roll-call-ideas", "ProductOwner", 10, "roll_call.py", "--for", "ProductOwner", "--stalled",
                prompt=f"Roll call, {name}: {ROLL_CALL} Project facts: {facts}"),
    ]


def add_to_orca(folder):
    return shlex.join(["orca", "repo", "add", "--path", str(folder)])


def next_steps(folder, slug, profile_path, profile):
    """What's left, for the Product Owner to follow. Nothing depends on a later step."""
    ledger = folder / ".crewcontrol" / "ledger.jsonl"
    publish = shlex.join([python_command(), str(ROOT / "scripts" / "new_project.py"), "publish", str(folder),
                          "--profile", str(profile_path)])
    live, staging = profile.branches.production, profile.branches.staging
    linear, crew = profile.linear, []
    if linear and linear.workspace:
        owner = [(f"Nothing, if this shows team {linear.team} in workspace {linear.workspace}. If it doesn't, connect that "
                  "workspace to Orca, under Settings > Integrations > Linear:",
                  ["orca linear team list --workspace all --json"])]
    elif linear:
        owner = [(f"In Linear, make a workspace only for this app. It comes with a team: in the team's settings, make its "
                  f"key {linear.team}. Then connect the workspace to Orca, under Settings > Integrations > Linear. "
                  "Skip this only if a workspace made for THIS app is listed here:", ["orca linear team list --workspace all"])]
        line = tickets_line(crewcontrol.Linear(linear.team, "<id>", linear.states))
        crew = [(f"Look up the id of the workspace made for THIS app, never another app's. "
                 f'Then add workspace = "<id>" under [linear] in {profile_path}, and '
                 f"make this the Tickets line in {ledger.with_name('project.md')}, with the id filled in:\n"
                 f"     - Tickets: {line}", ["orca linear team list --workspace all --json"])]
    else:
        owner = [("Nothing, if they don't want Linear: the tickets are files in plans/. If they do, add [linear] to "
                  f"{profile_path} and change Tickets in project.md before anything else.", [])]
    crew += [
        (f"Put the project on GitHub: a private repository, {profile.repository}, with the branches {live} and "
         f"{staging}. It refuses if there's anything in that repository already.", [publish]),
        ("Add the project to Orca. Without this, no build can start. Only after the step before: Orca refuses a folder "
         "that isn't a git repository yet, and that step makes it one. It's safe to repeat.", [add_to_orca(folder)]),
        ("Turn on the automations. They check without AI, and wake a bot only when there's something to do. Look at the "
         "list first, and leave out each one whose name is on it already: a second one would do everything twice.",
         ["orca automations list --json"] + automations(slug, profile.project, profile_path, ledger)),
        (f"Last, change paused = true to paused = false in {profile_path}. Until then nothing starts.", []),
    ]
    lines = ["", "Nothing was created online. What's left, in this order:"]
    number = 0
    for heading, steps in (("Only the owner can do these", owner),
                           ("The Product Owner does these after the owner's yes", crew)):
        lines += ["", heading]
        for words, commands in steps:
            number += 1
            lines += ["", f"{number}. {words}", *(f"     {command}" for command in commands)]
    lines += ["", "Later, with the first plan: the first ticket is the Release bot's, and adds the automatic checks and "
              "GitHub's rules for the branches. Nothing can be merged without those checks. Hosting comes after it. "
              "Anything that costs money comes to the owner as a Set-up step card."]
    return "\n".join(lines)


def set_up(args):
    args.name = one_line(args.name, "The name")
    about = one_line(args.about, "--about")
    slug = slug_of(args.name)
    if not REPOSITORY.fullmatch(args.repository):
        raise SetupError("--repository looks like owner/name, such as acme/bill-splitter")
    if args.linear_workspace is not None and args.linear_team is None:
        raise SetupError("--linear-workspace needs --linear-team, the letters in front of the ticket numbers")
    if args.linear_team is not None:
        args.linear_team = one_line(args.linear_team, "--linear-team")
    if args.linear_workspace is not None:
        args.linear_workspace = one_line(args.linear_workspace, "--linear-workspace")
    folder = args.folder.expanduser().resolve()
    local = args.local.expanduser().resolve()
    profile_path = local / f"{slug}.toml"
    crew_folder = folder / ".crewcontrol"
    check(folder, profile_path, args)
    if args.linear_team:
        check_linear(local, profile_path, args.linear_team, args.linear_workspace)
    text = new_profile(args)
    try:
        install_bots.missing_blocks(folder)
    except ValueError:
        raise SetupError(f"{folder}/.claude/settings.json can't be read. Fix or remove it first") from None

    write_new(profile_path, text)
    profile = crewcontrol.load_profile(profile_path)
    linear = profile.linear
    if args.linear_team and (not linear or linear.team != args.linear_team
                             or args.linear_workspace not in (None, linear.workspace)):
        print(f"Note     the Linear settings you gave aren't in {profile_path}, which was there already. "
              "Change [linear] there, and Tickets in project.md")
    if args.no_codex and any(model.agent == "codex" for model in profile.model_table().values()):
        print(f"Note     {profile_path} was there already, and still uses Codex. Under [models] there, change each codex "
              f'line to "{CLAUDE_INSTEAD}"')
    write_new(crew_folder / "ledger.jsonl", "")
    write_new(crew_folder / "project.md", project_facts({
        "name": profile.project, "project folder": str(folder), "repository": profile.repository or args.repository,
        "profile": str(profile_path), "crewcontrol": str(ROOT), "ledger": str(crew_folder / "ledger.jsonl"),
        "tickets": tickets_line(linear), "production": profile.branches.production,
        "staging": profile.branches.staging}))
    add_ignore(folder / ".gitignore")
    print(f"Added    {install_bots.add_blocks(folder)} blocked actions to {folder / '.claude' / 'settings.json'}")
    add_row(local / "projects.md", profile.project, about, crew_folder / "project.md")
    print(next_steps(folder, slug, profile_path, profile))


def origin_of(repo):
    """The addresses this folder fetches from and pushes to, or [] without a connection."""
    if not (repo.folder / ".git").exists():     # git would look in the folders above
        return []
    return [address for key in ("url", "pushurl")
            for address in repo.run("config", "--get-all", f"remote.origin.{key}").stdout.split()]


def new_origin(repository):
    """The address to connect to, the way this computer's gh does it."""
    kind = subprocess.run(["gh", "config", "get", "git_protocol"], capture_output=True, text=True, timeout=60,
                          stdin=subprocess.DEVNULL)
    return (f"git@github.com:{repository}.git" if kind.stdout.strip() == "ssh"
            else f"https://github.com/{repository}.git")


def on_github(repository):
    """Is the repository there? Refuses one that isn't private, and anything it can't be sure of."""
    env = {k: v for k, v in os.environ.items() if k not in ("GH_HOST", "GH_REPO")}
    done = subprocess.run(["gh", "repo", "view", repository, "--json", "nameWithOwner,visibility"],
                          capture_output=True, text=True, timeout=60, env=env, stdin=subprocess.DEVNULL)
    if done.returncode:
        if "Could not resolve to a Repository" in done.stderr:
            return False
        raise SetupError(f"Can't check {repository} on GitHub: {reason_in(done.stderr)}")
    found = json.loads(done.stdout)
    if found["nameWithOwner"].lower() != repository.lower():
        raise SetupError(f"{repository} is called {found['nameWithOwner']} on GitHub now. Correct the profile first")
    if found["visibility"] != "PRIVATE":
        raise SetupError(f"{repository} isn't private, so nothing was put there")
    return True


def branches_online(repo, address):
    """Every branch and tag on GitHub: name -> commit."""
    done = repo.run("ls-remote", address)
    if done.returncode:
        raise SetupError(f"Can't see what's on GitHub: {reason_in(done.stderr)}")
    refs = (line.split("\t", 1) for line in done.stdout.splitlines())
    return {name: commit for commit, name in refs if name != "HEAD"}


def check_settings(text, where):
    """The block list is the only thing in the settings that may go online: the rest can hold keys."""
    try:
        settings = json.loads(text)
        extra = sorted(set(settings) - {"permissions", "$schema"})
        extra += [f"permissions.{key}" for key in sorted(set(settings.get("permissions", {})) - {"deny"})]
    except (ValueError, TypeError, AttributeError):
        raise SetupError(f"{where} can't be read") from None
    if extra:
        raise SetupError(f"{where} has more in it than the block list ({', '.join(extra)}), and that may be private. "
                         "Move it to .claude/settings.local.json, which stays on this computer")


def set_up_files(folder):
    """The files for the first commit. Refuses when one of them may hold something private."""
    settings = folder / SETTINGS
    if not settings.is_file() or settings.is_symlink() or settings.parent.is_symlink():
        raise SetupError(f"{folder} has no block list ({SETTINGS}). Run new_project.py for it again")
    check_settings(settings.read_text(encoding="utf-8"), settings)
    return sorted([SETTINGS, *(entry.name for entry in folder.iterdir()
                               if entry.is_file() and not entry.is_symlink() and SET_UP_FILES.fullmatch(entry.name))])


def check_history(repo, head):
    """Refuse a commit when it, or any before it, has more than set-up files."""
    fields = iter(repo.git("log", "--format=", "--raw", "--no-abbrev", "--no-renames", "-z", "-m", head).split("\0"))
    code, settings = set(), set()
    for facts in fields:
        if not facts.strip():
            continue
        path = next(fields)
        _old_mode, mode, _old, content, _status = facts.strip().lstrip(":").split()
        if not SET_UP_FILES.fullmatch(path) or mode not in ("100644", "100755", "000000"):
            code.add(path)
        elif path.lower() == SETTINGS and mode != "000000":
            settings.add(content)
    if code:
        raise SetupError(f"{repo.folder} already has code in its history ({', '.join(sorted(code)[:3])}). To take over "
                         "an existing app, see takeover/GUIDE.md")
    for content in sorted(settings):
        check_settings(repo.git("cat-file", "blob", content), f"{SETTINGS} in the history of {repo.folder}")


def check_folder(repo, repository, production, staging):
    """Refuse a folder that isn't a new project. Returns its newest commit, or None before the first one."""
    folder = repo.folder
    for address in origin_of(repo):
        if address.lower().removesuffix(".git") not in (f"https://github.com/{repository}".lower(),
                                                        f"git@github.com:{repository}".lower(),
                                                        f"ssh://git@github.com/{repository}".lower()):
            raise SetupError(f"{folder} is connected to a different repository than the profile's, {repository}")
    head = repo.commit("HEAD") if (folder / ".git").exists() else None
    if not head:
        return None
    if repo.git("branch", "--show-current") not in (production, staging) or \
            head != repo.commit(f"refs/heads/{production}") or \
            repo.commit(f"refs/heads/{staging}") not in (None, head):
        raise SetupError(f"{folder} already has work on another branch than {production}")
    check_history(repo, head)
    return head


def first_commit(repo, production, head, files):
    """Commit the set-up files that aren't committed yet. Returns the commit to publish."""
    folder = repo.folder
    if not (folder / ".git").exists():
        repo.git("init", "--quiet", f"--initial-branch={production}")
    elif not head:
        repo.git("symbolic-ref", "HEAD", f"refs/heads/{production}")
    elif repo.git("branch", "--show-current") != production:
        repo.git("switch", "--quiet", production)       # the same commit, so no file changes
    repo.git("add", "--force", "--", *files)            # some people ignore .claude/ everywhere
    if repo.run("diff", "--cached", "--quiet", "--", *files).returncode:
        repo.git("commit", "--quiet", "-m", "Set up the crew", "--", *files)
        try:
            check_history(repo, "HEAD")
        except SetupError as error:     # a git hook can add files to a commit
            repo.git("update-ref", *([f"refs/heads/{production}", head] if head else ["-d", f"refs/heads/{production}"]))
            raise SetupError(f"The commit was taken back, and nothing was put online. {error}") from None
        print("Committed " + ", ".join(files))
    left = sorted(entry.name for entry in folder.iterdir() if not FINE.fullmatch(entry.name))
    if left:
        print(f"Left out  {', '.join(left)}: that goes in through a pull request")
    return repo.commit("HEAD")


def publish(folder, profile_path):
    folder, profile_path = folder.expanduser().resolve(), profile_path.expanduser().resolve()
    profile = crewcontrol.load_profile(profile_path)
    repository, production, staging = profile.repository, profile.branches.production, profile.branches.staging
    problem = projects.linear_problem(profile_path, profile)
    if problem:
        raise SetupError(problem)
    if not repository or not REPOSITORY.fullmatch(repository):
        raise SetupError(f"{profile_path} needs repository = \"owner/name\"")
    facts = folder / ".crewcontrol" / "project.md"
    if not facts.exists() or f"- Profile: {profile_path}\n" not in facts.read_text(encoding="utf-8"):
        raise SetupError(f"{folder} wasn't set up with {profile_path}. Run new_project.py for it first")

    # Look at everything first. Nothing changes until all of this is fine.
    repo = Repo(folder)
    head = check_folder(repo, repository, production, staging)
    connected = origin_of(repo)
    address = "origin" if connected else new_origin(repository)
    exists = on_github(repository)
    online = branches_online(repo, address) if exists else {}
    main, trial = f"refs/heads/{production}", f"refs/heads/{staging}"
    record = folder / ".crewcontrol" / "published.json"
    pushed = json.loads(record.read_text(encoding="utf-8")) if record.exists() else None
    ours = pushed["commit"] if pushed and pushed["repository"] == repository else None
    if online and (not ours or online not in ({main: ours}, {main: ours, trial: ours})):
        names = ", ".join(name.removeprefix("refs/heads/") for name in sorted(online)[:3])
        raise SetupError(f"{repository} already has something in it ({names}). This only works on an empty "
                         "repository. Use a new repository name")
    if online and ours != head:
        raise SetupError(f"{folder} has changed since {production} was put on GitHub. Use a pull request for that")

    files = [] if online else set_up_files(folder)
    commit = head if online else first_commit(repo, production, head, files)
    if not connected:
        repo.git("remote", "add", "origin", address)
    try:
        if not exists:
            made = subprocess.run(["gh", "repo", "create", repository, "--private"], capture_output=True, text=True,
                                  timeout=60, stdin=subprocess.DEVNULL)
            if made.returncode:
                raise Unfinished(f"GitHub didn't create {repository}: {reason_in(made.stderr)}")
            print(f"Created   {repository} on GitHub, private")
            if not on_github(repository) or branches_online(repo, "origin"):
                raise Unfinished(f"{repository} isn't the empty private repository it should be. Nothing was put in it")
        # Write down what is being pushed first, so a second try can tell its own work from someone else's.
        record.write_text(json.dumps({"repository": repository, "commit": commit}) + "\n", encoding="utf-8")
        for name, ref in ((production, main), (staging, trial)):    # GitHub makes the first one its default
            if ref in online:
                continue
            done = repo.run("push", "--quiet", "--no-follow-tags", "origin", f"{commit}:{ref}")
            if done.returncode:
                raise Unfinished(f"GitHub refused the branch {name}: {reason_in(done.stderr)}")
            print(f"Pushed    {name}")
        repo.git("fetch", "--quiet", "origin")
        if repo.commit(trial) != commit:
            repo.git("branch", "--quiet", "--force", staging, commit)   # it was at an earlier set-up commit, or missing
        for name in (production, staging):
            repo.git("branch", "--quiet", f"--set-upstream-to=origin/{name}", name)
        if repo.git("branch", "--show-current") != staging:
            repo.git("switch", "--quiet", staging)
    except (Unfinished, SetupError, SaveError, OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        raise Unfinished(f"{error}. Run this again to finish") from None
    print(f"{repository} is on GitHub, with {production} and {staging}. From here on, changes go through pull requests")
    print(f"Next, add it to Orca, or no build can start:\n     {add_to_orca(folder)}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["publish"]:
        return main_publish(argv[1:])
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path, help="the project's folder; created if it's missing")
    parser.add_argument("--name", required=True, help='what you call it, such as "Bill splitter"')
    parser.add_argument("--repository", required=True, help="where it is, or will be, on GitHub: owner/name")
    parser.add_argument("--about", default="A new app", help="what it is, in one line, for the project list")
    parser.add_argument("--linear-team", help="the Linear team's key, from the app's name, such as BILL")
    parser.add_argument("--linear-workspace", metavar="ID",
                        help="the id of the app's own Linear workspace, from `orca linear team list --workspace all --json`")
    parser.add_argument("--no-codex", action="store_true", help="run every bot on Claude, without a Codex subscription")
    parser.add_argument("--production", default="main", help="the branch real users have (default main)")
    parser.add_argument("--staging", default="develop", help="the branch for trying things (default develop)")
    parser.add_argument("--local", type=Path, default=ROOT / ".local",
                        help="where profiles and the project list are kept (default .local here)")
    args = parser.parse_args(argv)
    main_folder = install_bots.main_copy()
    if main_folder:
        print("This is a temporary copy of CrewControl, and the app's settings would be lost when it's removed. "
              f"Run this in {main_folder}", file=sys.stderr)
        return 2
    try:
        set_up(args)
    except (SetupError, crewcontrol.PolicyError, OSError) as error:
        print(error, file=sys.stderr)
        return 2
    return 0


def main_publish(argv):
    parser = argparse.ArgumentParser(prog="new_project.py publish",
                                     description="Put a new project on GitHub for the first time, after the owner's yes.")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--profile", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        publish(args.folder, args.profile)
    except Unfinished as error:
        print(error, file=sys.stderr)
        return 1
    except (SetupError, SaveError, crewcontrol.PolicyError, OSError, ValueError, KeyError,
            subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
