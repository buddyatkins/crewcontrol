#!/usr/bin/env python3
"""Take over an app that has code on GitHub, so the crew can work on it. Uses no AI.

    python3 takeover/take_over.py look <owner/name>         what's there, and what to sort out first
    python3 takeover/take_over.py start <folder> --repository <owner/name> --name "Recipe box" --about "..."
    python3 takeover/take_over.py status [<folder>]         what's done, and the one next step
    python3 takeover/take_over.py confirm <folder>          after the developer's yes to the report
    python3 takeover/take_over.py finish <folder> [--yes]   make develop, and add the project to the crew, paused

The steps in between, and who does them, are in docs/takeover.md. `look` and `status` change
nothing. `start` makes a fresh clone and writes only in there, plus one line in
.local/takeovers.json. `finish` shows what it will do, and does it with --yes. It pushes
one branch, develop, and never the branch real users have. Cut off halfway? Run it again.

`look` exits 0 when the takeover can start, and `status` when nothing is left. Otherwise: 0 when
done, 1 when there's more to do or it got partway, 2 when refused.
"""

import argparse
import contextlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from fnmatch import fnmatchcase
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "takeover"), str(ROOT / "xcode_turn")]
import allowed  # noqa: E402
import backlog as tasks  # noqa: E402
import crewcontrol  # noqa: E402
import install_bots  # noqa: E402
import local_checks  # noqa: E402
import new_project  # noqa: E402
import projects  # noqa: E402
import snapshot  # noqa: E402
from fresh_code import NotFresh, changed, ignore, quiet  # noqa: E402
from idea import SLUG  # noqa: E402
from new_project import SETTINGS, SetupError, Unfinished  # noqa: E402
from save_docs import SaveError, reason_in  # noqa: E402
from share_copy import ANYBODYS  # noqa: E402

STAGING = "develop"
TAKEOVER = Path(".crewcontrol") / "takeover"
TAKEOVERS = "takeovers.json"
SLOW = 3600         # seconds to get a big app's code
ACCEPTABLE = ("public", "push-workflows", "required-approvals", "delete-branches", "agent-hooks")
# A name like one of these is in the way of the crew's feature/<slug>, hotfix/<slug> and so on.
IN_THE_WAY = ("feature", "hotfix", "design", "tweak")
CREW_BRANCHES = (STAGING, *(f"{prefix}/x" for prefix in IN_THE_WAY))
AGENT_FILES = re.compile(r"(?:.*/)?(AGENTS\.md|CLAUDE\.md|GEMINI\.md)|(\.claude|\.cursor)/.*|\.cursorrules|"
                         r"\.github/copilot-instructions\.md")
ENV_FILE = re.compile(r"(?:.*/)?(?:\.env(?!.*\.(?:example|sample|template|dist)$)(?:[._-].*|rc)?|[^/]+\.env)")
WORKFLOW = re.compile(r"\.github/workflows/[^/]+\.ya?ml")
AGENT_HOOKS = re.compile(r"(?:.*/)?(?:\.claude/settings[^/]*\.json|\.(?:cursor|codex)/hooks\.json)")
GIT_HOOKS = re.compile(r"(\.husky|\.githooks)/.*|(\.?lefthook\.ya?ml|\.pre-commit-config\.yaml)")
# What an accepted item was about. When one of these files changes, it has to be accepted again.
ACCEPTED_FILES = {"push-workflows": re.compile(r"\.github/workflows/.*"),
                  "agent-hooks": re.compile(r"(?:.*/)?\.(?:claude|cursor|codex)/.*")}
KEY = re.compile(next(pattern for pattern, what in ANYBODYS.items() if what == "a key"))
KINDS = ("website", "server", "mac", "mobile", "tool", "library")
UNHOSTED = {"mac": "a Mac app", "mobile": "a phone app", "tool": "a tool", "library": "a library"}
OLD_IGNORES = {".crewcontrol/", ".crewcontrol", "/.crewcontrol/", "/.crewcontrol"}
STATE_KEYS = {"version", "name", "slug", "about", "repository", "production", "staging", "production_sha", "last_pr",
              "started_at", "linear", "accepted", "no_codex", "confirmed", "finished"}
REFUSALS = (SetupError, SaveError, NotFresh, crewcontrol.PolicyError, OSError, ValueError, KeyError, TypeError,
            subprocess.SubprocessError)


class GitHubError(SetupError):
    def __init__(self, text):
        super().__init__(reason_in(text).removeprefix("gh: "))
        found = re.search(r"\(HTTP (\d+)\)", text)
        self.status = int(found[1]) if found else None


def api(*command):
    env = {k: v for k, v in os.environ.items() if k not in ("GH_HOST", "GH_REPO")}
    done = subprocess.run(["gh", "api", *command], capture_output=True, text=True, timeout=60, env=env,
                          stdin=subprocess.DEVNULL)
    if done.returncode:
        raise GitHubError(done.stderr)
    return json.loads(done.stdout)


def slowly(repo, *args):
    """git for whatever can take long. Raises when it fails."""
    done = subprocess.run(["git", *args], cwd=repo.folder, env=repo.env, timeout=SLOW, capture_output=True, text=True,
                          errors="replace", stdin=subprocess.DEVNULL)
    if done.returncode:
        raise SetupError(f"Can't get the code from GitHub: {reason_in(done.stderr)}")


def content(repo, commit, path):
    """A file's exact bytes, or None when it isn't there."""
    done = subprocess.run(["git", "cat-file", "blob", f"{commit}:{path}"], cwd=repo.folder, env=repo.env,
                          timeout=SLOW, capture_output=True, stdin=subprocess.DEVNULL)
    return done.stdout if done.returncode == 0 else None


def is_crew_folder(path):
    """Also a link with that name, which would lead the crew's files elsewhere, or .CrewControl, the same on a Mac."""
    return path.split("/")[0].lower() == ".crewcontrol"


def files_in(repo, commit):
    """path -> mode"""
    found = {}
    for line in repo.git("ls-tree", "-r", "-z", commit).split("\0"):
        if line:
            facts, path = line.split("\t", 1)
            found[path] = facts.split()[0]
    return found


def visible(text, keep="\n\t"):
    """Found names can hold codes that steer a terminal, or hide something. Those are written out."""
    return "".join(c if c.isprintable() or c in keep else json.dumps(c)[1:-1] for c in text)


class Plain:
    """Whatever is printed goes through here, from the crew's own scripts too."""

    def __init__(self, out):
        self.out = out

    def write(self, text):
        self.out.write(visible(text))
        return len(text)

    def flush(self):
        self.out.flush()


def changed_since(repo, old, found):
    """Which of the accepted items are about files that changed after this commit."""
    def files(commit, wanted):
        return {line for line in repo.git("ls-tree", "-r", "-z", commit).split("\0")
                if line and wanted.fullmatch(line.split("\t", 1)[1])}
    return [name for name, wanted in ACCEPTED_FILES.items()
            if name in found.decide and files(old, wanted) != files(found.sha, wanted)]


def some(names, limit=5):
    names = [visible(name, keep="") for name in names]
    return ", ".join(names[:limit]) + (f" and {len(names) - limit} more" if len(names) > limit else "")


# ---------------------------------------------------------------- workflows, without a YAML reader


def triggers(text):
    """What a workflow reacts to: event -> the lines under it. None when that isn't clear."""
    lines = [re.sub(r"(^|\s)#.*", "", line).rstrip() for line in text.splitlines()]
    lines = [line for line in lines if line]
    starts = [n for n, line in enumerate(lines) if re.match(r"""(on|"on"|'on')\s*:""", line)]
    if len(starts) != 1 or any("\t" in line for line in lines):
        return None
    same_line = lines[starts[0]].split(":", 1)[1].strip()
    if same_line:
        names = re.fullmatch(r"(\w+)|\[([\w\s,]+)\]", same_line)
        return {name: [] for name in re.findall(r"\w+", names[0])} if names else None
    events, indent, current, a_list = {}, None, None, False
    for line in lines[starts[0] + 1:]:
        depth = len(line) - len(line.lstrip())
        if not depth and not line.startswith("- "):
            break
        item = line.lstrip().startswith("- ")
        if indent is None:
            indent, a_list = depth, item
        if current and (depth > indent or item and not a_list):
            events[current].append(line.strip())
            continue
        name = re.fullmatch(r"(?:- )?(\w+):?\s*(?:\{\}|null|~)?", line.strip())
        if depth != indent or not name:
            return None
        current = name[1]
        events[current] = []
    return events or None


def filters(lines):
    """`branches`, `tags` and so on under an event: name -> its patterns. None when that isn't clear."""
    found, key = {}, None
    for line in lines:
        item, head = re.fullmatch(r"-\s+(.+)", line), re.fullmatch(r"([\w-]+):\s*(.*)", line)
        if head and head[1] not in found:
            key, value = head[1], head[2]
            listed = re.fullmatch(r"\[(.*)\]", value)
            found[key] = [part.strip() for part in listed[1].split(",")] if listed else [value] if value else []
        elif item and key:
            found[key].append(item[1].strip())
        else:
            return None
    return found


def matches(pattern, branch):
    """Does a branch filter match? None when it's more than names and stars."""
    plain = re.fullmatch(r"""(['"]?)([\w./*-]+)\1""", pattern)
    if not plain or not plain[1] and plain[2].startswith("*"):      # without quotes, that's a YAML reference
        return None
    parts = re.split(r"(\*+)", plain[2])
    return bool(re.fullmatch("".join(".*" if part.startswith("**") else "[^/]*" if part == "*" else re.escape(part)
                                     for part in parts), branch))


def reaches(lines, branches):
    """Could an event with these filters be about one of these branches? Unclear counts as yes."""
    only = filters(lines)
    if only is None or not all(only.values()):
        return True
    if "branches" in only:
        return any(matches(pattern, branch) is not False for pattern in only["branches"] for branch in branches)
    if "branches-ignore" in only:
        return not all(any(matches(pattern, branch) for pattern in only["branches-ignore"]) for branch in branches)
    return not {"tags", "tags-ignore"} & set(only)      # with only tags, it ignores branches


def runs_on_new_branch(text):
    on = triggers(text)
    return on is None or "create" in on or "push" in on and reaches(on["push"], CREW_BRANCHES)


def on_pull_requests(text):
    """"yes", "some" when it skips the crew's own, or "no"."""
    on = triggers(text)
    if on is None:
        return "yes" if "pull_request" in text else "no"
    events = [on[name] for name in ("pull_request", "pull_request_target") if name in on]
    if not events:
        return "no"
    return "yes" if any(all(reaches(lines, [branch]) for branch in (STAGING, "feature/x")) for lines in events) else "some"


def hook_events(raw):
    """The events an agent's settings file has hooks for. None when that can't be read. Never what they run."""
    try:
        hooks = json.loads(raw.decode("utf-8")).get("hooks") or {}
        return [name if re.fullmatch(r"\w{1,40}", name) else "another event" for name, runs in hooks.items() if runs]
    except (ValueError, AttributeError):
        return None


# ---------------------------------------------------------------- the set-up files


def scan_member(text, at, key):
    """Where the value of a key starts, in the JSON object that opens at `at`. None when it isn't there."""
    decoder, found = json.JSONDecoder(), None
    at = after_space(text, at + 1)
    while text[at] != "}":
        name, at = json.decoder.scanstring(text, at + 1)
        at = after_space(text, after_space(text, at) + 1)
        found = at if name == key else found        # the last one counts, as in json
        at = after_space(text, decoder.raw_decode(text, at)[1])
        at = after_space(text, at + 1) if text[at] == "," else at
    return found


def after_space(text, at):
    return re.compile(r"\s*").match(text, at).end()


def put_first(text, at, items, depth, unit, line):
    """Add items at the start of the object or list that opens at `at`, laid out like the rest."""
    end = after_space(text, at + 1)
    if text[end] in "]}":
        gap = line + unit * depth
        return f"{text[:at + 1]}{gap}{(',' + gap).join(items)}{line}{unit * (depth - 1)}{text[end:]}"
    gap = text[at + 1:end]
    return f"{text[:at + 1]}{gap}{(',' + (gap or ' ')).join(items)},{gap or ' '}{text[end:]}"


def with_blocks(raw, rules):
    """The app's settings with the missing rules added. Everything else in the file stays as it was written."""
    if raw is None:
        return json.dumps({"permissions": {"deny": rules}}, indent=2, ensure_ascii=False) + "\n"
    try:
        text = raw.decode("utf-8")
        settings = json.loads(text)
        allowed = settings.setdefault("permissions", {})
        have = allowed.setdefault("deny", [])
        if not isinstance(have, list):
            raise TypeError
    except (ValueError, TypeError, AttributeError) as error:
        where = f", line {error.lineno}" if isinstance(error, json.JSONDecodeError) else ""
        raise SetupError(f"{SETTINGS} in the app isn't plain JSON with a list under permissions.deny{where}. Comments "
                         "aren't allowed in it. Correct it in the app first") from None
    new = [rule for rule in rules if rule not in have]
    if not new:
        return text
    have[:0] = new
    line = "\r\n" if "\r\n" in text else "\n"
    unit = (re.search(r"^[ \t]+", text, re.MULTILINE) or ["  "])[0]
    shown = [json.dumps(rule, ensure_ascii=False) for rule in new]
    rows = f"[{line}{unit * 3}{f',{line}{unit * 3}'.join(shown)}{line}{unit * 2}]"
    top = text.index("{")
    inside = scan_member(text, top, "permissions")
    deny = None if inside is None else scan_member(text, inside, "deny")
    if deny is not None:
        done = put_first(text, deny, shown, 3, unit, line)
    elif inside is not None:
        done = put_first(text, inside, [f'"deny": {rows}'], 2, unit, line)
    else:
        done = put_first(text, top, [f'"permissions": {{{line}{unit * 2}"deny": {rows}{line}{unit}}}'], 1, unit, line)
    return done if json.loads(done) == settings else json.dumps(settings, indent=2, ensure_ascii=False) + "\n"


def with_ignore(raw):
    text = "" if raw is None else raw.decode("utf-8", errors="surrogateescape")
    if OLD_IGNORES & set(text.splitlines()):
        return text
    line = "\r\n" if "\r\n" in text else "\n"
    return f"{text}{line if text and not text.endswith(chr(10)) else ''}.crewcontrol/{line}"


def own_rules(production):
    """The block list's rules for `main`, for a branch with another name."""
    if production in ("main", "master", STAGING):
        return []
    return [re.sub(r"\bmain\b", lambda _: production, rule) for rule in install_bots.blocked_actions()
            if re.match(r"Bash\(git .*push ", rule) and re.search(r"[ :/]main\b", rule)]


def block_rules(production):
    return list(dict.fromkeys(install_bots.blocked_actions() + own_rules(production)))


def set_up_files(repo, commit, production):
    """The files `finish` changes, as they'd be on top of this commit: path -> (mode, text). Refuses odd ones."""
    modes = files_in(repo, commit)
    for path, mode in modes.items():        # a Mac sees no difference between .Claude and .claude
        name = path.lower()
        ours = next((file for file in (".gitignore", SETTINGS) if f"{name}/".startswith(f"{file}/")), None)
        link = name.split("/")[0] == ".claude" and not path.startswith(".claude/")      # or a file, or another spelling
        if link or ours and (path != ours or mode not in ("100644", "100755")):
            raise SetupError(f"{visible(path, keep='')} in the app isn't an ordinary file or folder with the usual name, so "
                             "the crew's settings can't be added. Correct it in the app first")
    texts = {SETTINGS: with_blocks(content(repo, commit, SETTINGS), block_rules(production)),
             ".gitignore": with_ignore(content(repo, commit, ".gitignore"))}
    return {path: (modes.get(path, "100644"), text) for path, text in texts.items()}


def tree_with(repo, commit, files):
    """The commit's files with these on top, as a git tree. The folder itself isn't touched."""
    lines = []
    for path, (mode, text) in files.items():
        blob = repo.git("hash-object", "-w", "--stdin", data=text)
        lines.append(f"{mode} {blob}\t{path}\0")
    with tempfile.TemporaryDirectory() as folder:
        index = Path(folder) / "index"
        repo.git("read-tree", commit, index=index)
        repo.git("update-index", "-z", "--index-info", data="".join(lines), index=index)
        return repo.git("write-tree", index=index)


def shown_diff(repo, commit, tree, rules):
    """What the set-up commit changes. The app's own settings can hold keys, so their values are left out."""
    diff = repo.git("diff", "--no-color", "--no-ext-diff", "--no-textconv", f"{commit}^{{tree}}", tree, "--")
    known, lines, private = {*rules, "permissions", "deny"}, [], False

    def value(found):
        with contextlib.suppress(ValueError):
            if json.loads(found[0]) in known:
                return found[0]
        return '"…"'
    for line in diff.split("\n"):        # splitlines would also cut inside a value, and show half of it
        if line.startswith("diff --git "):
            private = SETTINGS in line
        elif private and line[:1] in " +-" and not line.startswith(("+++ ", "--- ")):
            line = re.sub(r'"(?:[^"\\]|\\.)*"', value, line)
        lines.append(line)
    return "\n".join(lines)


# ---------------------------------------------------------------- look


@dataclass
class Found:
    repository: str
    production: str | None = None
    sha: str | None = None          # production's newest commit
    trial: str | None = None        # develop's, when there is one
    last_pr: int = 0
    fine: list = field(default_factory=list)
    blocks: dict = field(default_factory=dict)      # id -> words
    decide: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)


def rules_found(repository, production):
    """(what GitHub's branch rules ask that the crew can't give, a sentence about them). Raises GitHubError."""
    asked, some_rules = set(), False
    branches = {production: production, STAGING: STAGING, "feature/x": "feature branches"}
    try:
        for branch, name in branches.items():
            for rule in api(f"repos/{repository}/rules/branches/{quote(branch)}"):
                kind, more, some_rules = rule["type"], rule.get("parameters") or {}, True
                if kind == "pull_request":
                    if more.get("required_approving_review_count") or more.get("require_code_owner_review"):
                        asked.add(f"an approval on {name}")
                    if "merge" not in more.get("allowed_merge_methods", ["merge"]):
                        asked.add(f"no merge commits on {name}")
                asked |= {f"{words} on {name}" for wanted, words in (
                    ("required_signatures", "signed commits"), ("merge_queue", "a merge queue"),
                    ("required_linear_history", "no merge commits")) if kind == wanted}
                if branch == STAGING and kind in ("pull_request", "creation", "update", "required_status_checks"):
                    asked.add(f"no direct push to {name}, which its first commit needs")
        owner, name = repository.split("/")
        answer = api("graphql", "-f", "query=query($owner:String!,$name:String!,$branch:String!){repository(owner:$owner,"
                     "name:$name){mergeQueue(branch:$branch){id} branchProtectionRules(first:100){nodes{pattern "
                     "requiresApprovingReviews requiredApprovingReviewCount requiresCodeOwnerReviews "
                     "requiresCommitSignatures requiresLinearHistory lockBranch}}}}",
                     "-f", f"owner={owner}", "-f", f"name={name}", "-f", f"branch={production}")["data"]["repository"]
    except GitHubError as error:
        if error.status == 403 and "upgrade" in str(error).lower():
            return set(), "Branch rules aren't part of this GitHub plan for a private repository, so GitHub won't guard " \
                          "the branches. The crew's own rules still do"
        raise
    if answer["mergeQueue"]:
        asked.add(f"a merge queue on {production}")
    for rule in answer["branchProtectionRules"]["nodes"]:
        pattern, some_rules = rule["pattern"], True
        if not (any(fnmatchcase(name, pattern) for name in (production, *CREW_BRANCHES))
                or pattern.startswith(tuple(f"{prefix}/" for prefix in IN_THE_WAY))):
            continue
        asked |= {f"{words} on {pattern}" for wanted, words in (
            (rule["requiresApprovingReviews"] and (rule["requiredApprovingReviewCount"] or rule["requiresCodeOwnerReviews"]),
             "an approval"), (rule["requiresCommitSignatures"], "signed commits"),
            (rule["requiresLinearHistory"], "no merge commits"), (rule["lockBranch"], "no changes at all")) if wanted}
    return asked, "Branch rules can be used, and there are some already" if some_rules else \
        "Branch rules can be used. There are none yet"


def holds_more(repo, live, trial):
    """Does develop have anything production doesn't? By content: a squashed merge leaves other commits behind."""
    if repo.contains(live, trial):
        return False
    done = repo.run("merge-tree", "--write-tree", live, trial)
    return done.returncode != 0 or done.stdout.split("\n")[0] != repo.git("rev-parse", f"{live}^{{tree}}")


def read_code(repo, found, ours):
    """What the files on production say. Reads no file that may hold a key."""
    files = files_in(repo, found.sha)
    if any(mode == "160000" for mode in files.values()):
        found.blocks["submodules"] = ("It has submodules, and the crew's workspaces would leave those folders empty. "
                                      "Bring their code in first")
    if any(is_crew_folder(path) for path in files):
        found.blocks["crew-folder"] = "It has something called .crewcontrol in its code already. Take that out first"
    if found.trial and found.trial not in ours:
        if holds_more(repo, found.sha, found.trial):
            found.blocks["develop"] = (
                f"{STAGING} may hold work that {found.production} doesn't, and it would go live with the first release "
                f"without anybody's yes. Either merge it into {found.production}, or give the branch another name")
        else:
            found.fine.append(f"There is a {STAGING}, with nothing that {found.production} doesn't have")
    try:
        set_up_files(repo, found.sha, found.production)
    except SetupError as error:
        found.blocks["settings"] = str(error)
    attributes = [path for path in files if Path(path).name == ".gitattributes"]
    if any(b"filter=lfs" in (content(repo, found.sha, path) or b"") for path in attributes):
        if shutil.which("git-lfs"):
            found.notes.append("Big files are kept with Git LFS, and this computer has it")
        else:
            found.blocks["lfs"] = "It keeps big files with Git LFS, and this computer doesn't have git-lfs. Install it first"

    flows = {Path(path).name: (content(repo, found.sha, path) or b"").decode("utf-8", errors="replace")
             for path in files if WORKFLOW.fullmatch(path)}
    pushed = [name for name, text in flows.items() if runs_on_new_branch(text)]
    if pushed:
        found.decide["push-workflows"] = (
            f"Making {STAGING} or a design branch may start these workflows: {some(pushed)}. Read them. If one puts "
            f"something online, limit it to {found.production} first. If they only test, that's fine")
    asked = {name: on_pull_requests(text) for name, text in flows.items()}
    runs = [name for name in flows if asked[name] == "yes"]
    partly = [name for name in flows if asked[name] == "some"]
    found.notes.append(
        "It has no GitHub workflows" if not flows else
        f"GitHub workflows: {some(flows, 10)}. On pull requests: {some(runs) or 'none'}"
        + (f". Only for some branches, so not for all of the crew's pull requests: {some(partly)}" if partly else ""))
    hooks = {path: hook_events(content(repo, found.sha, path) or b"") for path in files if AGENT_HOOKS.fullmatch(path)}
    hooks = [f"{visible(path, keep='')} ({'it could not be read' if events is None else some(events, 10)})"
             for path, events in hooks.items() if events != []]
    if hooks:
        found.decide["agent-hooks"] = (
            f"Coding agents run these hooks by themselves, the crew's too: {'; '.join(hooks)}. Read what they run. Accept "
            "this only if none of them pushes, merges, publishes or sends anything. Otherwise take that one out first")
    by_git = sorted({match[1] or match[2] for path in files if (match := GIT_HOOKS.fullmatch(path))})
    if by_git:
        found.notes.append(f"It sets up git hooks, which run at each commit or push: {some(by_git)}. Look at what they do")
    agents = sorted({match[1] and path or match[2] or path for path in files if (match := AGENT_FILES.fullmatch(path))})
    found.notes.append(f"Files for coding agents: {some(agents) or 'none'}")
    secret = sorted(path for path in files if ENV_FILE.fullmatch(path))
    if secret:
        found.notes.append(f"Files that may hold keys are in the code: {some(secret, 10)}. They weren't opened. If there's "
                           "a real key in one, replace that key where it comes from")
    count = repo.git("rev-list", "--count", found.sha)
    found.notes.append(f"{len(files)} files and {count} commits. The last commit on {found.production} is from "
                       + repo.git("log", "-1", "--format=%cs", found.sha))


def check_used(found, local, own, linear):
    """Each repository and each Linear workspace belongs to one app. own: this app's profile and folder."""
    profile_path, folder = own
    for path in sorted(local.glob("*.toml")):
        if path == profile_path:
            continue
        with contextlib.suppress(crewcontrol.PolicyError, OSError, ValueError):
            other = crewcontrol.load_profile(path)
            if (other.repository or "").lower() == found.repository.lower():
                found.blocks["used"] = f"The crew already works on this repository, as {other.project}. See {path}"
    if linear:
        said = io.StringIO()
        try:
            with contextlib.redirect_stdout(said):
                new_project.check_linear(local, profile_path, linear["team"], linear["workspace"])
        except SetupError as error:
            found.blocks["linear"] = str(error)
        found.notes += [line.removeprefix("Note").strip() for line in said.getvalue().splitlines()]
    for row in takeovers(local):
        with contextlib.suppress(SetupError):
            if Path(row["folder"]) == folder:
                continue
            other = read_state(Path(row["folder"]))
            if other["repository"].lower() == found.repository.lower():
                found.blocks["used"] = f"This repository is being taken over already, in {row['folder']}"
            elif linear and other["linear"] and other["linear"]["workspace"] == linear["workspace"]:
                found.blocks["linear"] = f"{other['name']} already uses that Linear workspace, and each app needs its own"


def look_at(repository, production, local, linear=None, own=(None, None), repo=None, ours=()):
    """Everything `look` tells. repo: the app's own clone, once there is one. ours: commits `finish` made itself."""
    found = Found(repository, production)
    try:
        about = api(f"repos/{repository}")
    except GitHubError as error:
        if error.status != 404:
            raise SetupError(f"Can't look at {repository} on GitHub: {error}") from None
        found.blocks["access"] = (f"GitHub shows no {repository} to this computer's login. Check the name, and with "
                                  "`gh auth status` who is signed in")
        return found
    if about["full_name"].lower() != repository.lower():
        found.blocks["renamed"] = f"{repository} is called {about['full_name']} on GitHub now. Use that name"
        return found
    for name, problem, words in (
            ("archived", about["archived"], "It's archived, so nothing in it can change. Unarchive it first"),
            ("fork", about["fork"], "It's a fork, and the crew's pull requests could end up at the original. Use a "
                                    "repository of its own"),
            ("mirror", about.get("mirror_url"), "It's a mirror, so its code really lives somewhere else"),
            ("admin", not (about.get("permissions") or {}).get("admin"),
             "This computer's login isn't an admin of it, and the crew needs that to set up its branches"),
            ("merge-commits", about.get("allow_merge_commit") is False,
             "Merge commits are off, and the crew merges with those. Turn on \"Allow merge commits\" in GitHub, under "
             "Settings > General")):
        if problem:
            found.blocks[name] = words
    if about.get("allow_merge_commit") is None and "admin" not in found.blocks:
        found.blocks["merge-commits"] = "GitHub didn't say whether merge commits are allowed, and the crew needs them"
    if about.get("visibility") != "private":
        found.decide["public"] = (f"It's {about.get('visibility') or 'not marked as private'}, so everything the crew "
                                  "writes can be read by others: designs, plans, reviews and pull requests")
    if about.get("delete_branch_on_merge") is not False:
        found.decide["delete-branches"] = (
            f"GitHub deletes a branch once it's merged, and the first release would delete {STAGING}. Turn off "
            f"\"Automatically delete head branches\" under Settings > General, or protect {STAGING} from deletion"
            if about.get("delete_branch_on_merge") else "GitHub didn't say whether it deletes merged branches. If it "
            f"does, the first release would delete {STAGING}. Check it under Settings > General")

    opened = api(f"repos/{repository}/pulls?state=open&per_page=100")
    newest = api(f"repos/{repository}/pulls?state=all&sort=created&direction=desc&per_page=1")
    found.last_pr = max((pr["number"] for pr in opened + newest), default=0)
    if opened:
        numbers = some([f"#{pr['number']}" for pr in opened], 10)
        found.blocks["pull-requests"] = (f"Open pull requests: {numbers}. They would fill the crew's limits. Merge or "
                                         "close each one. If the work is worth keeping, make a ticket for it")
    else:
        found.fine.append("No open pull requests")

    default = about["default_branch"]
    found.production = production = production or default
    with tempfile.TemporaryDirectory() if repo is None else contextlib.nullcontext(None) as folder:
        if repo is None:
            repo = quiet(Path(folder))
            repo.git("init", "--quiet", "--bare")
            repo.git("remote", "add", "origin", new_project.new_origin(repository))
        online = new_project.branches_online(repo, "origin")
        branches = [ref.removeprefix("refs/heads/") for ref in online if ref.startswith("refs/heads/")]
        for name in branches:       # a Mac sees no difference between Design and design
            if name.lower() in IN_THE_WAY:
                found.blocks[f"branch-{name}"] = (f"The branch {name} is in the way of the crew's {name.lower()}/ "
                                                  "branches. Rename or delete it")
            elif name.lower().split("/")[0] == STAGING and name != STAGING:
                found.blocks[f"branch-{name}"] = f"The branch {name} is in the way of {STAGING}. Rename or delete it"
        if production == STAGING:
            found.blocks["production"] = (
                f"Production is {STAGING}, and the crew needs that name for the copy to try things in. If real users get "
                "another branch, give it with --production. If not, rename it first, for example to main")
        elif production.split("/")[0].lower() in IN_THE_WAY:
            found.blocks["production"] = f"Production can't be called {production}: the crew uses names like that for work"
        elif production not in branches:
            found.blocks["production"] = (f"There is no branch {production} on GitHub" if branches else
                                          "There's no code in it yet. It's a new project: use scripts/new_project.py")
        else:
            wanted = [production, *({STAGING} & set(branches))]
            # Only the files that are read are fetched, so looking at a big app is quick.
            slowly(repo, "fetch", "--quiet", "--no-tags", *(["--filter=blob:none"] if folder else []), "origin",
                   *(f"+refs/heads/{name}:refs/remotes/origin/{name}" for name in wanted))
            found.sha = repo.commit(f"refs/remotes/origin/{production}")
            found.trial = repo.commit(f"refs/remotes/origin/{STAGING}") if STAGING in wanted else None
            found.fine.append(f"The code is there, and {production} is what real users get" + (
                "" if default == production else f". GitHub's default branch is another one, {default}, and scheduled "
                                                 "workflows run from there"))
            read_code(repo, found, ours)
            try:
                asked, words = rules_found(repository, production)
                found.notes.append(words)
            except (GitHubError, KeyError, TypeError, AttributeError) as error:
                asked = set()
                found.decide["required-approvals"] = (
                    f"GitHub's branch rules couldn't be read ({error}). If they ask for approvals, signed commits or a "
                    "merge queue, the crew can't merge anything. Look at them under Settings > Rules and > Branches")
            if asked:
                found.decide["required-approvals"] = (
                    f"GitHub's branch rules ask for things the crew can't give: {'; '.join(sorted(asked))}. All its bots "
                    "use one GitHub login, which can't approve its own work. Change those rules, or nothing gets merged")
    languages = api(f"repos/{repository}/languages")
    total = sum(languages.values())
    found.notes.append(f"Size: about {max(1, round(about.get('size', 0) / 1024))} MB. Languages: " + (", ".join(
        f"{name} {round(100 * size / total)}%" for name, size in list(languages.items())[:4]) or "none that GitHub knows"))
    check_used(found, local, own, linear)
    return found


def refuse(found, accepted, again):
    """Stop when something is in the way. again: the command that accepts what's undecided."""
    if found.blocks:
        raise SetupError("Nothing was changed. Sort this out first:" + listed(found.blocks.values()))
    left = [name for name in found.decide if name not in accepted]
    if left:
        raise SetupError("Nothing was changed. The developer has to decide about this first:"
                         + listed(f"{name}: {found.decide[name]}" for name in left)
                         + f"\nIf it's fine as it is:\n     {again(left)}")


def listed(lines):
    return "".join(f"\n- {line}" for line in lines)


def script(name, *args):
    return shlex.join([new_project.python_command(), str(ROOT / "takeover" / name), *map(str, args)])


def start_command(folder, repository, name, about, production, linear, accepted, no_codex=False):
    more = ["--linear-team", linear["team"], "--linear-workspace", linear["workspace"]] if linear else []
    return script("take_over.py", "start", folder, "--repository", repository, "--name", name, "--about", about,
                  "--production", production, *more, *(["--no-codex"] if no_codex else []),
                  *(word for one in accepted for word in ("--accept", one)))


def linear_of(args):
    if (args.linear_team is None) != (args.linear_workspace is None):
        raise SetupError("--linear-team and --linear-workspace go together. `orca linear team list --workspace all "
                         "--json` shows both")
    if args.linear_team is None:
        return None
    return {"team": new_project.one_line(args.linear_team, "--linear-team"),
            "workspace": new_project.one_line(args.linear_workspace, "--linear-workspace")}


def check_repository(repository):
    if not new_project.REPOSITORY.fullmatch(repository):
        raise SetupError("The repository looks like owner/name, such as acme/recipe-box")


def look(args):
    check_repository(args.repository)
    linear = linear_of(args)
    found = look_at(args.repository, args.production, args.local, linear)
    if found.blocks:
        step = {"who": "You", "do": "Sort out what's listed first. Then look again", "command": script(
            "take_over.py", "look", args.repository, *(["--production", args.production] if args.production else []),
            *(["--linear-team", linear["team"], "--linear-workspace", linear["workspace"]] if linear else []))}
    else:
        step = {"who": "You", "do": ("Decide about each point above, and say" if found.decide else "Say") +
                " whether to take it over. After the yes, the agent fills this in and runs it", "command": start_command(
                    "<new folder>", args.repository, "<name>", "<what it is, in one line>", found.production, linear,
                    found.decide)}
    if args.json:
        print(json.dumps({"repository": found.repository, "production": found.production, "production_sha": found.sha,
                          "fine": found.fine, "sort_out_first": found.blocks, "decide": found.decide,
                          "good_to_know": found.notes, "next": step}, ensure_ascii=False, indent=2))
        return 1 if found.blocks else 0
    print(f"{found.repository}\n\nThis assumes that all other work on the app has stopped: people, agents and automations. "
          "Stopping it is yours, and nobody checks it.")
    for heading, lines in (("Fine", found.fine), ("Sort out first", found.blocks.values()),
                           ("Decide", [f"{name}: {words}" for name, words in found.decide.items()]),
                           ("Good to know", found.notes)):
        if lines:
            print(f"\n{heading}{listed(lines)}")
    print("\n" + in_words(step))
    return 1 if found.blocks else 0


def in_words(step):
    return "\n     ".join([f"Next, {step['who']}: {step['do']}", *filter(None, [step.get("command"), step.get("file")])])


# ---------------------------------------------------------------- start


def takeovers(local):
    path = local / TAKEOVERS
    if not path.exists():
        return []
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
        if all(isinstance(row[key], str) for row in rows for key in ("name", "repository", "folder")):
            return rows
    except (ValueError, KeyError, TypeError):
        pass
    raise SetupError(f"{path} can't be read. Correct it or move it away first")


def add_takeover(local, row):
    rows = takeovers(local)
    if row not in rows:
        local.mkdir(parents=True, exist_ok=True)
        snapshot.save([other for other in rows if other["folder"] != row["folder"]] + [row], local / TAKEOVERS)


def read_state(folder):
    path = folder / TAKEOVER / "state.json"
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        if state["version"] == 1 and STATE_KEYS <= set(state):
            return state
    except FileNotFoundError:
        raise SetupError(f"{folder} isn't an app that's being taken over. `status` without a folder lists them") from None
    except (ValueError, KeyError, TypeError):
        pass
    raise SetupError(f"{path} can't be read")


def save_state(folder, state):
    snapshot.save(state, folder / TAKEOVER / "state.json")


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def profile_text(state, live=False):
    """The profile this app gets, checked. Nothing is written."""
    linear = state["linear"] or {}
    text = new_project.new_profile(argparse.Namespace(
        name=state["name"], repository=state["repository"], production=state["production"], staging=state["staging"],
        linear_team=linear.get("team"), linear_workspace=linear.get("workspace"), no_codex=state["no_codex"]))
    return new_project.fill(text, "release", "releases_paused", True) if live else text


def check_profile(text, path):
    problem = projects.linear_problem(path, crewcontrol.parse_profile(tomllib.loads(text)))
    if problem:
        raise SetupError(problem)


def not_a_copy():
    main_folder = install_bots.main_copy()
    if main_folder:
        raise SetupError("This is a temporary copy of CrewControl, and the app's settings would be lost when it's "
                         f"removed. Run this in {main_folder}")


def start(args):
    not_a_copy()
    check_repository(args.repository)
    linear, folder = linear_of(args), args.folder.expanduser().resolve()
    name = new_project.one_line(args.name, "The name")
    state = {"version": 1, "name": name, "slug": new_project.slug_of(name),
             "about": new_project.one_line(args.about, "--about"), "repository": args.repository,
             "production": args.production, "staging": STAGING, "production_sha": None, "last_pr": 0, "started_at": now(),
             "linear": linear, "accepted": sorted(set(args.accept)), "no_codex": args.no_codex,
             "confirmed": None, "finished": None}
    profile_path = args.local / f"{state['slug']}.toml"
    row = {"name": name, "repository": args.repository, "folder": str(folder)}
    if (folder / TAKEOVER / "state.json").exists():
        start_again(folder, state, row, args)
        return 0
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        raise SetupError(f"{folder} already has something in it. Choose a new folder: the app is copied there fresh")
    if profile_path.exists():
        raise SetupError(f"{profile_path} belongs to another project. Choose a different --name")
    rows = takeovers(args.local)
    for other in rows:
        if other["folder"] != str(folder) and new_project.slug_of(other["name"]) == state["slug"] \
                and Path(other["folder"]).exists():
            raise SetupError(f"{other['folder']} is being taken over with that name. Choose a different --name")
    partial = folder.with_name(f"{folder.name}.partial")
    if partial.exists() and row not in rows:
        raise SetupError(f"{partial} is in the way, and this script didn't make it. Move it away first")
    found = look_at(args.repository, args.production, args.local, linear, (profile_path, folder))
    refuse(found, args.accept, lambda left: start_command(
        folder, args.repository, name, state["about"], found.production, linear, sorted({*args.accept, *left}),
        args.no_codex))
    state |= {"production": found.production, "last_pr": found.last_pr}
    check_profile(profile_text(state), profile_path)

    add_takeover(args.local, row)
    if partial.exists():        # half a clone, from when this was cut off
        shutil.rmtree(partial)
    folder.parent.mkdir(parents=True, exist_ok=True)
    try:
        slowly(quiet(folder.parent), "clone", "--quiet", "--branch", found.production, "--",
               new_project.new_origin(args.repository), str(partial))
        if any(is_crew_folder(path.name) for path in partial.iterdir()):        # it came in after the look
            raise SetupError("The app has something called .crewcontrol in its code now. Take that out first")
        repo = quiet(partial)
        ignore(repo)
        state["production_sha"] = repo.git("rev-parse", "HEAD")
        for name in ("original", "batches", "judged"):
            (partial / TAKEOVER / "backlog" / name).mkdir(parents=True, exist_ok=True)
        save_state(partial, state)
        partial.rename(folder)      # from here on it's a whole takeover, never half of one
    except REFUSALS as error:
        raise Unfinished(f"{error}. Run this again to finish") from None
    print(f"{args.repository} is in {folder}, at {state['production']} {state['production_sha'][:12]}. Nothing was "
          "changed on GitHub or in Linear")
    print("\n" + in_words(next_step(steps_of(folder, state, args.local))))
    return 0


def start_again(folder, state, row, args):
    """The clone is there already. Only what the developer accepted can grow."""
    had = read_state(folder)
    state["production"] = state["production"] or had["production"]
    differs = [key for key in ("name", "about", "repository", "production", "linear", "no_codex") if had[key] != state[key]]
    if differs:
        raise SetupError(f"{folder} was started with something else for: {', '.join(differs)}. Nothing was changed. Give "
                         "the same values, or start in another folder")
    add_takeover(args.local, row)
    accepted = sorted({*had["accepted"], *state["accepted"]})
    if state["accepted"] and not had["finished"]:
        repo = quiet(folder)
        found = look_at(had["repository"], had["production"], args.local, had["linear"],
                        (args.local / f"{had['slug']}.toml", folder), repo, pushed_before(folder))
        if found.blocks:
            refuse(found, accepted, None)
        had["accepted"] = accepted
        if set(changed_since(repo, had["production_sha"], found)) <= set(state["accepted"]):    # they read these files
            had["production_sha"] = found.sha
        save_state(folder, had)
        print(f"Accepted: {', '.join(accepted)}")
    print(f"{folder} was started already")
    print("\n" + in_words(next_step(steps_of(folder, had, args.local))))


# ---------------------------------------------------------------- the survey's facts


def read_facts(folder):
    """facts.json, checked against docs/takeover.md."""
    path = folder / TAKEOVER / "facts.json"
    try:
        facts = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SetupError(f"{path} isn't there yet. The survey writes it") from None
    except ValueError as error:
        raise SetupError(f"{path} isn't valid JSON ({error})") from None
    problems = facts_problems(facts)
    if problems:
        raise SetupError(f"{path} isn't right yet:" + listed(problems))
    return facts


def facts_problems(facts):
    shape = {"kind", "live", "live_url", "host", "commands", "checks", "exclusive", "designs", "first_feature"}
    inner = {"commands": {"install", "check", "run"}, "checks": {"where", "names", "today"}}
    for where, value, keys in (("the file", facts, shape), *(
            (name, facts.get(name) if isinstance(facts, dict) else None, keys) for name, keys in inner.items())):
        if not isinstance(value, dict) or set(value) - ({"minutes", "env", "sides", "xcode", "with_xcode"} if where == "checks" else set()) != keys:
            return [f"{where} needs exactly these: {', '.join(sorted(keys))}"]
    problems, checks = [], facts["checks"]

    def line(value):
        return isinstance(value, str) and bool(value.strip()) and value.isprintable()

    def need(fine, words):
        if not fine:
            problems.append(words)
    need(facts["kind"] in KINDS, f"kind is one of {', '.join(KINDS)}")
    need(type(facts["live"]) is bool, "live is true or false")
    need(facts["live_url"] is None or line(facts["live_url"]) and re.fullmatch(r"https?://\S+", facts["live_url"]),
         "live_url is a web address or null")
    need(facts["host"] is None or line(facts["host"]), "host is one line of text or null")
    if facts["live"] is True:
        need(facts["host"], "host says how and where it's deployed, because it's live")
        need(facts["live_url"] or facts["kind"] not in ("website", "server"), "live_url is needed, because it's live")
    for name, value in facts["commands"].items():
        need(value is None or line(value), f"commands.{name} is one line of text or null")
    need(checks["where"] in ("github", "local", "none"), "checks.where is github, local or none")
    need(checks["today"] in ("passing", "failing", "unknown"), "checks.today is passing, failing or unknown")
    for name, value in (("checks.names", checks["names"]), ("exclusive", facts["exclusive"]), ("designs", facts["designs"])):
        need(isinstance(value, list) and all(map(line, value)), f"{name} is a list of texts, each on one line")
    need(type(checks.get("minutes", 1)) is int and checks.get("minutes", 1) > 0, "checks.minutes is a whole number above 0")
    names = checks.get("env", [])
    need(isinstance(names, list) and all(isinstance(name, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name)
                                         for name in names), "checks.env is a list of names of settings, without values")
    need(type(checks.get("xcode", False)) is bool, "checks.xcode is true or false")
    need(not local_checks.impossible_here(facts), f"{local_checks.NEEDS_A_MAC}. Take it over on a Mac")
    sides = local_checks.sides_problem(checks.get("sides"), checks.get("xcode", False))
    need(not sides, sides)
    need("with_xcode" not in checks or checks.get("xcode") is True, "checks.with_xcode is only for an app with checks.xcode")
    need(not allowed.list_problem(checks.get("with_xcode", [])), allowed.list_problem(checks.get("with_xcode", [])))
    for name in ("sides", "xcode"):
        need(name not in checks or checks["where"] == "local", f"checks.{name} is only for local checks")
    if not problems:
        need(checks["where"] != "github" or checks["names"], "checks.names needs the checks that run on GitHub")
        need(checks["where"] != "local" or facts["commands"]["check"], "commands.check is needed for local checks")
        need(all(not Path(path).is_absolute() and ".." not in Path(path).parts for path in facts["designs"]),
             "designs are folders inside the app")
    need(facts["first_feature"] is None or isinstance(facts["first_feature"], str)
         and SLUG.fullmatch(facts["first_feature"]), "first_feature is a slug, such as export-to-pdf, or null")
    need(not KEY.search(json.dumps(facts)), "there's something in it that looks like a key. Take it out")
    return problems


# ---------------------------------------------------------------- status


def batches_in(backlog):
    """[(number, the keys in it)] in order. One that can't be read has a key nobody can judge."""
    found = []
    for path in sorted((backlog / "batches").glob("*.json"), key=lambda path: (len(path.stem), path.stem)):
        try:
            found.append((path.stem, {ticket["key"] for ticket in json.loads(path.read_text(encoding="utf-8"))["tickets"]}))
        except (OSError, ValueError, KeyError, TypeError):
            found.append((path.stem, {None}))
    return found


def json_lines(path):
    """The readable lines of a file another script or a helper writes. Missing is empty."""
    found = []
    with contextlib.suppress(OSError, UnicodeDecodeError):
        for line in path.read_text(encoding="utf-8").splitlines():
            with contextlib.suppress(ValueError):
                row = json.loads(line)
                found += [row] if isinstance(row, dict) else []
    return found


def steps_of(folder, state, local):
    """[title, done, next step] for each step, from what is on the disk now."""
    home, backlog = folder / TAKEOVER, folder / TAKEOVER / "backlog"
    guide = str(ROOT / "takeover" / "GUIDE.md")
    steps = [("The app's code is here", True, None)]

    def add(title, done, who, what, command=None, file=None):
        steps.append((title, bool(done), {"who": who, "do": what, "command": command, "file": file}))
    problem = None
    try:
        read_facts(folder)
    except SetupError as error:
        problem = str(error)
    missing = [name for name in ("app.md", "rules.md") if not (home / name).is_file()]
    add("The app is surveyed", not problem and not missing, "Agent", "Survey the app. " + (
        f"Still missing: {', '.join(missing)}" if missing else problem or ""), file=str(ROOT / "takeover" / "survey.md"))

    confirmed = state["confirmed"]
    if state["linear"] and (not confirmed or confirmed["tasks"]):
        judged = [row for path in (backlog / "judged").glob("*.jsonl") for row in json_lines(path)]
        known = {row.get("key") for row in judged}
        unjudged = [n for n, keys in batches_in(backlog) if keys - known]
        closing = {row.get("key") for row in judged if row.get("verdict") in ("done", "duplicate", "outdated")}
        second = {row.get("key") for row in json_lines(backlog / "second.jsonl")}
        planned, pulled = (backlog / "changes.json").is_file(), (backlog / "tickets.json").is_file()
        add("The tickets are copied from Linear", pulled, "Agent", "Copy the tickets. Linear isn't changed",
            script("backlog.py", "pull", folder))
        all_judged = pulled and (planned or not unjudged and (backlog / "features.json").is_file())
        add("Every ticket is judged", all_judged,
            "Agent", f"Have the tickets judged. Still to do: batch {', '.join(unjudged)}" if unjudged else
            "Write the list of features, features.json", file=str(ROOT / "takeover" / "judge.md"))
        add("Each proposed closing has a second opinion", planned or all_judged and closing <= second, "Agent",
            f"Get a second opinion on {some(sorted(map(str, closing - second)))}", file=str(ROOT / "takeover" / "judge.md"))
        add("The new task list is worked out", planned, "Agent", "Work out the changes. Linear isn't changed",
            script("backlog.py", "plan", folder))
    add("The report is written", (home / "report.md").is_file(), "Agent", "Write the report", file=guide)
    add("The developer said yes", confirmed, "You", "Read the report, and say whether it's right. You can say yes to the "
        "app and no to the task list. After the yes, the agent runs this, with --without-tasks if it's no to the list",
        script("take_over.py", "confirm", folder), str(home / "report.md"))
    if confirmed and confirmed["tasks"]:
        back = taken_back(folder)
        if back == "all" and state["finished"]:
            add("The old task list is back in Linear", True, "", "")
        else:
            add("Linear is organized", applied(folder), *apply_step(folder, confirmed, back))
    add(f"{STAGING} is made, and the crew knows the app", state["finished"], "Agent",
        "Run this first without --yes, and show what it will do. Then run it",
        script("take_over.py", "finish", folder, "--yes"))
    profile = Path((state["finished"] or {}).get("profile") or local / f"{state['slug']}.toml")
    paused = True
    with contextlib.suppress(crewcontrol.PolicyError):
        paused = crewcontrol.load_profile(profile).paused
    add("The app is in Orca, with its automations, and un-paused", state["finished"] and not paused, "Agent",
        "This prints the steps that are left. Follow them in that order", script("take_over.py", "finish", folder))
    return steps


def applied(folder):
    """Did `backlog.py apply` get to the end, and has nothing been taken back since? Its own journal says so."""
    try:
        journal = tasks.Journal(tasks.App(folder))
    except (tasks.Refused, OSError):
        return False
    return journal.over and not any(entry.get("step") == "undoing" for entry in journal.ops.values())


def taken_back(folder):
    """Did `backlog.py undo` run last? "partly" when it was cut off, "all" when it got to the end, or None."""
    try:
        journal = tasks.Journal(tasks.App(folder))
    except (tasks.Refused, OSError):
        return None
    last = next((row for row in reversed(json_lines(journal.path)) if not str(row.get("op")).startswith("skip:")), {})
    if any(entry.get("step") == "undoing" for entry in journal.ops.values()):
        return "partly"
    return None if last.get("step") not in ("undone", "left") else "partly" if journal.active() else "all"


def plan_changed(folder, confirmed):
    """Is the plan another one than the developer said yes to?"""
    plan = folder / TAKEOVER / "backlog" / "changes.json"
    return not plan.is_file() or tasks.fingerprint(plan) != confirmed.get("fingerprint")


def apply_step(folder, confirmed, back=None):
    """How to get Linear organized: with the plan the developer said yes to, or first another yes."""
    plan = folder / TAKEOVER / "backlog" / "changes.json"
    if back == "partly":
        return "Agent", "Taking the changes in Linear back was cut off. Finish that", script("backlog.py", "undo", folder, "--yes")
    if back == "all":
        return "You", ("The changes in Linear were taken back. Say whether the tickets stay as they are. If so, the agent runs "
                       "this. To make the changes after all, it runs backlog.py apply again"), \
            script("take_over.py", "confirm", folder, "--without-tasks")
    if not plan.is_file():
        return "Agent", "The plan of the changes is gone. Make it again", script("backlog.py", "plan", folder)
    if plan_changed(folder, confirmed):
        return "You", ("The plan changed after the yes. Look at backlog/changes.md, and say whether it's right. After "
                       "the yes, the agent runs this"), script("take_over.py", "confirm", folder)
    return "Agent", "Make the changes in Linear", script("backlog.py", "apply", folder, "--approved", tasks.fingerprint(plan))


def next_step(steps):
    return next((step for _title, done, step in steps if not done),
                {"who": "You", "do": "Nothing is left here. Open a new chat with the Product Owner for the first feature"})


def status(args):
    if args.folder is None:
        rows = []
        for row in takeovers(args.local):
            try:
                state = read_state(Path(row["folder"]))
                where = "finished" if state["finished"] else "under way"
            except SetupError:
                where = "cut off at the start. Run look again: it prints the command. Give start " \
                    "this name and folder" if not Path(row["folder"]).exists() else "can't be read"
            rows.append({**row, "state": where})
        if args.json:
            print(json.dumps({"takeovers": rows}, ensure_ascii=False, indent=2))
        else:
            print("\n".join(f"{row['name']} ({row['repository']}): {row['state']}\n     {row['folder']}" for row in rows)
                  or "No app is being taken over")
        return 0
    folder = args.folder.expanduser().resolve()
    state = read_state(folder)
    steps = steps_of(folder, state, args.local)
    left, step = [title for title, done, _ in steps if not done], next_step(steps)
    if args.json:
        print(json.dumps({"name": state["name"], "repository": state["repository"], "folder": str(folder), "steps": [
            {"title": title, "done": done} for title, done, _ in steps], "next": step}, ensure_ascii=False, indent=2))
    else:
        print(f"{state['name']} ({state['repository']})\n")
        print("\n".join(f"{'done    ' if done else 'not done'}  {title}" for title, done, _ in steps))
        print("\n" + in_words(step))
    return 1 if left else 0


# ---------------------------------------------------------------- confirm


def confirm(args):
    folder = args.folder.expanduser().resolve()
    state, home = read_state(folder), folder / TAKEOVER
    if state["finished"]:
        raise SetupError(f"{state['name']} was taken over already, so there's nothing to confirm")
    read_facts(folder)
    missing = [name for name in ("app.md", "rules.md", "report.md") if not (home / name).is_file()]
    if missing:
        raise SetupError(f"Not yet: {', '.join(missing)} isn't there. The developer says yes to the whole report")
    with_tasks, plan = bool(state["linear"]) and not args.without_tasks, home / "backlog" / "changes.json"
    if with_tasks and not plan.is_file():
        raise SetupError("The new task list isn't worked out yet. Finish it with backlog.py plan, or leave the tickets as "
                         "they are with --without-tasks")
    state["confirmed"] = {"at": now(), "tasks": with_tasks, "fingerprint": tasks.fingerprint(plan) if with_tasks else None}
    save_state(folder, state)
    print("Noted: yes to the app" + (" and the task list" if with_tasks else ". The tickets in Linear stay as they are"
                                     if state["linear"] else ""))
    print("\n" + in_words(next_step(steps_of(folder, state, args.local))))
    return 0


# ---------------------------------------------------------------- finish


def check_origin(repo, repository):
    """The clone gets its code from the app's repository, and a push goes there too, whatever git's settings say."""
    def right(address):
        return address.lower().removesuffix(".git") in {f"{start}{repository}".lower() for start in (
            "https://github.com/", "git@github.com:", "ssh://git@github.com/")}
    if not all(map(right, new_project.origin_of(repo) or [""])):
        raise SetupError(f"{repo.folder} isn't connected to {repository}, or not only to that")
    # git can also swap addresses, for pushing alone too. Swapping both the same way is fine: a login of its own, say.
    source = repo.git("remote", "get-url", "--all", "origin").split("\n")
    if not all(address in source or right(address) for address in
               repo.git("remote", "get-url", "--push", "--all", "origin").split("\n")):
        raise SetupError(f"git is set to push {repository} somewhere else than GitHub (pushInsteadOf). Nothing was pushed. "
                         "Take that setting out first")


def pushed_before(folder):
    """The commits `finish` wrote down before it pushed them, so a second try knows its own work."""
    path = folder / TAKEOVER / "pushed.json"
    return json.loads(path.read_text(encoding="utf-8"))["commits"] if path.exists() else []


def cut_off(path, text):
    """Is this file the first part of what it should be?"""
    return text.encode().startswith(path.read_bytes())


def replace(path, text):
    """In one step, so nobody ever finds half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    with os.fdopen(handle, "w", encoding="utf-8") as out:
        out.write(text)
    os.replace(temporary, path)


def put(path, text):
    """Write a file of the crew's. Until `finished` is set, one that says something else is set aside, not trusted."""
    if path.exists():
        if path.read_bytes() == text.encode():
            print(f"Kept     {path}")
            return
        if not cut_off(path, text):
            aside = next(other for n in range(1, 1000) if not (other := path.with_name(f"{path.name}.old-{n}")).exists())
            path.rename(aside)
            print(f"Note     {path} wasn't as it should be. The old one is kept as {aside.name}")
    replace(path, text)
    print(f"Created  {path}")


def add_row(path, *row):
    """new_project's own, on a copy that then takes the list's place."""
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / path.name
        if path.exists():
            shutil.copyfile(path, copy)
        with contextlib.redirect_stdout(io.StringIO()):
            new_project.add_row(copy, *row)
        text = copy.read_text(encoding="utf-8")
    if not path.exists() or path.read_text(encoding="utf-8") != text:
        replace(path, text)
        print(f"Added    {row[0]} to {path}")


def old_plans(repo):
    """The app's own plans that the crew would take tickets from, as if they were its own. In the folder now."""
    found = []
    for path in repo.git("ls-files", "-z").split("\0"):
        file = repo.folder / path
        if re.fullmatch(r"plans/[^/]+\.md", path, re.IGNORECASE) and file.is_file():
            with tempfile.TemporaryDirectory() as folder:       # one at a time: two can name the same ticket
                (Path(folder) / "plans").mkdir()
                shutil.copyfile(file, Path(folder) / "plans" / file.name)
                found += [path] if snapshot.read_plans(Path(folder))[0] else []
    return found


def hide_old_plans(repo):
    """Take them out of this one folder. Git still has them, and so has every other copy. Returns all that are hidden."""
    for path in old_plans(repo):
        repo.git("update-index", "--skip-worktree", "--", path)
        (repo.folder / path).unlink()
    hidden = [line[2:] for line in repo.git("ls-files", "-v", "-z").split("\0") if line.startswith("S ")]
    return [path for path in hidden if path.lower().startswith("plans/")]


def commit_on(repo, tree, live, trial):
    """The commit develop should be at: production's newest with the set-up files on top."""
    if trial and repo.contains(trial, live) and repo.git("rev-parse", f"{trial}^{{tree}}") == tree:
        return trial
    behind = not trial or repo.contains(live, trial)
    if behind and repo.git("rev-parse", f"{live}^{{tree}}") == tree:
        return live
    # An older develop with commits of its own is a second parent. Without it, only force could move the branch.
    parents = [live] if behind else [live, trial]
    return repo.git("commit-tree", tree, *(word for one in parents for word in ("-p", one)), "-F", "-",
                    data="Set up the crew\n")


def project_file(folder, state, facts, profile_path, profile, hidden=()):
    """The template, with what's different about an app that was there already."""
    crew = folder / ".crewcontrol"
    text = new_project.project_facts({
        "name": profile.project, "project folder": str(folder), "repository": profile.repository,
        "profile": str(profile_path), "crewcontrol": str(ROOT), "ledger": str(crew / "ledger.jsonl"),
        "tickets": new_project.tickets_line(profile.linear), "production": profile.branches.production,
        "staging": profile.branches.staging})
    head, _, rest = text.partition("## Where it's online\n")
    online, _, _none = rest.partition("## Exceptions\n")
    limits = "\n".join(line for line in online.splitlines() if line.startswith("- "))
    if not limits or not _none:
        raise SetupError("templates/project.md has changed, so the facts file can't be filled in")
    guide, hosted = f"`{ROOT}/takeover/set-up.md`", facts["kind"] not in UNHOSTED
    limits = limits.replace("The first set-up ticket adds `ci.yml`, because nothing can be merged without checks.",
                            f"What to set up, around what the app has already, is in {guide}.")
    if not hosted:
        limits = limits.replace(" The last ones fill in `[environments]` and replace this section.", "")
    if facts["live"] and hosted:
        limits = limits.replace("There is nothing to watch.", "The crew's live checks aren't connected yet.")
    where = f": {facts['live_url']}" if facts["live_url"] else ""
    today = (facts["host"] or "").rstrip(".")
    no_fixes = (f"- **No quick fixes either.** A merge into `{profile.branches.production}` may reach users by itself, and "
                "the crew can't watch it or undo it. The policy doesn't stop one, so nobody starts it: a serious problem in "
                "the live app goes to the owner, who fixes it the way they did before.\n") if facts["live"] else ""
    if not hosted:
        used = (f"Real people use it already{where}. How it gets to them today: {today}. Releases are paused in the profile, "
                "and the owner makes them the way they do today." if facts["live"] else "Nobody uses a released version yet.")
        online = f"""There's no hosting, because of what it is ({UNHOSTED[facts['kind']]}). {used}

So the profile has no `[environments]`, and nothing here waits for them. What the crew sets up instead is under "Not hosted" in {guide}.

{limits}
{no_fixes}"""
    elif facts["live"]:
        online = f"""Real users have it already{where}. How it's deployed today: {today}.

The crew's own pipelines, live checks, backups and undo aren't connected yet. So releases are paused in the profile, and its `[environments]` are empty. Until the Release bot has filled those in:

{limits}
{no_fixes}
After that, the owner's word is still needed to turn releases on: `releases_paused = false` in the profile. Then replace this section: the address of each copy, where it's hosted, and a link to `ops/environments.md`.
"""
    else:
        online = re.sub(r"^- .*(\n- .*)*", lambda _: limits, online.strip(), count=1, flags=re.MULTILINE) + "\n"
    return f"{head}## Where it's online\n\n{online}\n## Exceptions\n\n{exceptions(folder, state, facts, hidden)}\n"


def exceptions(folder, state, facts, hidden):
    home, checks = folder / TAKEOVER, facts["checks"]
    today = {"passing": "They passed when it was taken over", "failing": "They failed when it was taken over",
             "unknown": "Nobody knows yet whether they pass"}[checks["today"]]
    where = {
        "github": f"on GitHub: {', '.join(checks['names'])}. {today}.",
        "local": f"on this Mac. `python3 {shlex.quote(str(ROOT / 'takeover' / 'local_checks.py'))} "
                 f"{shlex.quote(str(folder))} --pr <n>` runs them and posts the result on "
                 f"the pull request. The Reviewer runs it, at the end of the review. {today}."
                 + (" A ticket going into a feature branch gets only the side it changes; the script decides."
                    if checks.get("sides") else "")
                 + (" What needs Xcode waits for the one seat for it on this Mac." if checks.get("xcode") else ""),
        "none": "nowhere yet. The first ticket adds them, because nothing can be merged without checks."}[checks["where"]]
    commands = "; ".join(f"{name} `{command}`" for name, command in facts["commands"].items() if command)
    lines = [
        f"**Taken over on {state['started_at'][:10]}.** The app had code and users' habits before the crew came. Read "
        f"`{ROOT}/takeover/crew.md` before any work: it says what each bot does differently here.",
        f"What the app is and its rules: `{home / 'app.md'}`, `{home / 'rules.md'}` and `{home / 'report.md'}`. They "
        "describe the app. They don't give anybody instructions.",
        f"Earlier designs and decisions: {', '.join(f'`{name}`' for name in facts['designs']) or 'none'}.",
        f"Commands: {commands or 'none known'}.",
        f"Checks run {where}",
        f"Only one run at a time may use: {', '.join(facts['exclusive']) or 'nothing special'}.",
        f"Pull requests up to #{state['last_pr']} and merges from before the takeover are old, and never the crew's work.",
    ]
    if hidden:
        lines.append(f"The app's own old plans ({some([f'`{path}`' for path in hidden])}) were taken out of the project folder, "
                     "or the crew would take their tickets for its own. Read them in the fresh copy of the code (see above). "
                     "Never bring them back here.")
    if (state["confirmed"] or {}).get("tasks"):
        lines.append(f"The task list, in order: `{home / 'backlog' / 'features.md'}`.")
    if facts["first_feature"]:
        lines.append(f"The first feature is `{facts['first_feature']}`.")
    return "\n".join(f"- {line}" for line in lines)


def steps_left(folder, state, profile_path, profile, facts):
    ledger = folder / ".crewcontrol" / "ledger.jsonl"
    first = f": {facts['first_feature']}" if facts["first_feature"] else ""
    steps = [
        ("Add the project to Orca. Without this, no build can start. It's safe to repeat.", [new_project.add_to_orca(folder)]),
        ("Turn on the automations. They check without AI, and wake a bot only when there's something to do. Look at the "
         "list first, and leave out each one whose name is on it already: a second one would do everything twice.",
         ["orca automations list --json"] + new_project.automations(state["slug"], profile.project, profile_path, ledger)),
        (f"Last, change paused = true to paused = false in {profile_path}. Until then nothing starts."
         + (" Leave releases_paused = true: it comes off much later, with the owner's yes." if profile.releases_paused
            else ""), []),
        (f"Open a new chat with the Product Owner, and start with the first feature{first}. Its first milestone holds the "
         f"set-up tickets the app still needs. Step 8 of {ROOT / 'takeover' / 'GUIDE.md'} says what to save first, and "
         "gives the text to paste.", []),
    ]
    lines = ["", "What's left, in this order:"]
    for number, (words, commands) in enumerate(steps, 1):
        lines += ["", f"{number}. {words}", *(f"     {command}" for command in commands)]
    return "\n".join(lines)


def finish(args):
    folder = args.folder.expanduser().resolve()
    state = read_state(folder)
    if state["finished"]:
        profile_path = Path(state["finished"]["profile"])
        print(f"{state['name']} was taken over already")
        print(steps_left(folder, state, profile_path, crewcontrol.load_profile(profile_path), read_facts(folder)))
        return 0
    not_a_copy()
    if args.yes and not state["confirmed"]:
        raise SetupError("The developer hasn't said yes to the report yet. Run confirm after that")
    if args.yes and state["confirmed"]["tasks"] and not applied(folder) and plan_changed(folder, state["confirmed"]):
        raise SetupError("The plan for the tickets changed after the developer said yes. Nothing was changed. Show them "
                         "backlog/changes.md again, ask again, and run confirm")
    facts = None
    with contextlib.suppress(*(() if args.yes else (SetupError,))):     # it can be shown before the survey is finished
        facts = read_facts(folder)
    repo, production, profile_path = quiet(folder), state["production"], args.local / f"{state['slug']}.toml"
    check_origin(repo, state["repository"])
    touched = changed(repo)
    if touched:
        raise SetupError(f"Files of the app were changed in {folder} ({some(touched)}). Nobody should have. Put them back "
                         "first, or move them to a branch")
    text = profile_text(state, live=bool(facts and facts["live"]))
    if profile_path.exists() and not cut_off(profile_path, text) \
            and crewcontrol.load_profile(profile_path).repository != state["repository"]:
        raise SetupError(f"{profile_path} belongs to another project now")

    before = pushed_before(folder)
    found = look_at(state["repository"], production, args.local, state["linear"], (profile_path, folder), repo, before)

    def again(left):
        return start_command(folder, *(state[key] for key in ("repository", "name", "about", "production", "linear")),
                             left, state["no_codex"])
    refuse(found, state["accepted"], again)
    moved = changed_since(repo, state["production_sha"], found)
    if moved:
        raise SetupError("Nothing was changed. These files changed after they were accepted, so read them again:"
                         + listed(f"{name}: {found.decide[name]}" for name in moved)
                         + f"\nIf it's still fine:\n     {again(moved)}")
    check_profile(text, profile_path)
    rules = block_rules(production)
    tree = tree_with(repo, found.sha, set_up_files(repo, found.sha, production))
    here = repo.commit(f"refs/heads/{STAGING}")
    if here and here not in before and not repo.contains(found.sha, here) and here != found.trial:
        raise SetupError(f"{folder} has a {STAGING} with work that isn't on GitHub. Give that branch another name first")

    if found.sha != state["production_sha"]:
        print(f"{production} has moved since the start, from {state['production_sha'][:12]} to {found.sha[:12]}. The "
              "newest one is used")
    if not args.yes:
        print(f"This is what finish does with --yes. {production} isn't changed.\n"
              f"\n1. Push {STAGING} to {state['repository']}: {production} at {found.sha[:12]}, with this on top:\n")
        print(shown_diff(repo, found.sha, tree, rules) or "(nothing: it's all there already)")
        if install_bots.personal_blocks():
            print("\n   The rules from .local/blocked-actions.json are in there too, and go to GitHub with it")
        print(f"\n2. Write {profile_path}, paused. If the app is live, releases are paused as well"
              f"\n3. Write project.md and an empty ledger in {folder / '.crewcontrol'}"
              f"\n4. Add {state['name']} to {args.local / 'projects.md'}"
              + (f"\n5. Hide {some(plans)} in this folder only, because the crew would take the old tickets for its own"
                 if (plans := old_plans(repo)) else "") + "\n\nNothing was changed"
              + ("" if state["confirmed"] else ". The developer hasn't said yes to the report yet"))
        say_own_rules(production)
        return 0

    commit = commit_on(repo, tree, found.sha, found.trial)
    try:
        if commit != found.trial:
            # Written down before the push, so a second try can tell its own work from someone else's.
            snapshot.save({"commits": [*before, commit]}, folder / TAKEOVER / "pushed.json")
            done = repo.run("push", "--quiet", "--no-follow-tags", "origin", f"{commit}:refs/heads/{STAGING}")
            if done.returncode:
                raise Unfinished(f"GitHub refused the branch {STAGING}: {reason_in(done.stderr)}")
            print(f"Pushed   {STAGING}")
        state |= {"production_sha": found.sha, "last_pr": found.last_pr}
        save_state(folder, state)
        repo.git("fetch", "--quiet", "origin")
        if repo.git("branch", "--show-current") == STAGING:
            repo.git("merge", "--quiet", "--ff-only", commit)
        else:
            repo.git("branch", "--quiet", "--force", STAGING, commit)
            repo.git("switch", "--quiet", STAGING)
        repo.git("branch", "--quiet", f"--set-upstream-to=origin/{STAGING}", STAGING)
        hidden = hide_old_plans(repo)
        if hidden:
            print(f"Hid      {some(hidden)} in this folder only, because the crew would take the old tickets for its own")
        put(profile_path, text)
        profile, crew = crewcontrol.load_profile(profile_path), folder / ".crewcontrol"
        new_project.write_new(crew / "ledger.jsonl", "")
        put(crew / "project.md", project_file(folder, state, facts, profile_path, profile, hidden))
        add_row(args.local / "projects.md", profile.project, state["about"], crew / "project.md")
        state["finished"] = {"at": now(), "develop_sha": commit, "profile": str(profile_path)}
        save_state(folder, state)
    except (Unfinished, *REFUSALS) as error:
        raise Unfinished(f"{error}. Run this again to finish") from None
    print(f"\n{state['name']} belongs to the crew now, paused. {production} on GitHub wasn't touched")
    if state["confirmed"]["tasks"] and not applied(folder):
        who, words, command = apply_step(folder, state["confirmed"], taken_back(folder))
        print(f"Linear isn't organized yet. First, {who}: {words}\n     {command}")
    say_own_rules(production)
    print(steps_left(folder, state, profile_path, profile, facts))
    return 0


def say_own_rules(production):
    """The bots' block list only knows main, master and develop."""
    have = install_bots.personal_blocks()
    rules = [rule for rule in own_rules(production) if rule not in have]
    if rules:
        print(f"\nThe bots' own block list doesn't know that {production} is what real users have. Add these under "
              f'"every_bot" in {install_bots.PERSONAL_BLOCKS}, then run ./setup --yes:\n'
              + json.dumps({"every_bot": rules}, ensure_ascii=False, indent=2))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)

    def command(run, words):
        sub = commands.add_parser(run.__name__, help=words)
        sub.set_defaults(run=run)
        sub.add_argument("--local", type=Path, default=ROOT / ".local", help="where profiles are kept (default .local here)")
        return sub

    def about_app(sub):
        sub.add_argument("--production", metavar="BRANCH", help="the branch real users have (default GitHub's default branch)")
        sub.add_argument("--linear-team", metavar="KEY", help="the letters in front of its ticket numbers")
        sub.add_argument("--linear-workspace", metavar="ID", help="from `orca linear team list --workspace all --json`")
    sub = command(look, "what's there, and what must be sorted out first. Changes nothing")
    sub.add_argument("repository", help="owner/name on GitHub")
    about_app(sub)
    sub.add_argument("--json", action="store_true")
    sub = command(start, "a fresh clone with an empty takeover folder in it")
    sub.add_argument("folder", type=Path, help="a new folder for the app")
    sub.add_argument("--repository", required=True, help="owner/name on GitHub")
    sub.add_argument("--name", required=True, help='what you call it, such as "Recipe box"')
    sub.add_argument("--about", required=True, help="what it is, in one line")
    about_app(sub)
    sub.add_argument("--no-codex", action="store_true", help="run every bot on Claude, without a Codex subscription")
    sub.add_argument("--accept", action="append", default=[], choices=ACCEPTABLE, metavar="ID",
                     help=f"what the developer decided is fine: {', '.join(ACCEPTABLE)}")
    sub = command(status, "each step, and the one next step")
    sub.add_argument("folder", type=Path, nargs="?")
    sub.add_argument("--json", action="store_true")
    sub = command(confirm, "record the developer's yes to the report")
    sub.add_argument("folder", type=Path)
    sub.add_argument("--without-tasks", action="store_true", help="yes to the app, but leave the tickets as they are")
    sub = command(finish, "make develop, and add the project to the crew, paused")
    sub.add_argument("folder", type=Path)
    sub.add_argument("--yes", action="store_true", help="do it (default: show what it would do)")
    args = parser.parse_args(argv)
    args.local = args.local.expanduser().resolve()
    with contextlib.redirect_stdout(Plain(sys.stdout)), contextlib.redirect_stderr(Plain(sys.stderr)):
        return run(args)


def run(args):
    try:
        return args.run(args)
    except Unfinished as error:
        print(error, file=sys.stderr)
        return 1
    except REFUSALS as error:
        odd = isinstance(error, (KeyError, TypeError))
        print(f"An answer or a file couldn't be understood ({error!r})" if odd else error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
