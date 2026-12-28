"""Read everything crew view shows. Only reads; uses no AI, passwords or keys.

GitHub, Orca, Codeburn and the ledger are read by scripts/snapshot.py and
scripts/roll_call.py, the same code the policy and the bots' checks use. This adds
what only the page needs: the titles and order of the tickets in each plan, the
bots' chats, Linear, and a ledger that can still be drawn with a broken line in it.
"""
from __future__ import annotations

import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import crewcontrol as cc  # noqa: E402
import ledger  # noqa: E402
import roll_call  # noqa: E402
import snapshot  # noqa: E402

KEY = re.compile(rf"\b{snapshot.KEY}\b")
REFUSED = re.compile(r"rate.?limit|too many requests|\b429\b|linear_(?:not_connected|auth_expired|invalid_workspace)", re.IGNORECASE)
BOTS = {"ProductOwner": "owner", "Designer": "design", "Architect": "plan", "ProjectManager": "manage", "Builder": "build",
        "Reviewer": "review", "Release": "release", "Monitor": "watch"}
ONE = ("design", "ticket", "card", "pr", "head", "sha", "from", "incident", "branch", "dispatch", "kind", "step", "by")
HEADING = re.compile(r"^#\s+(?:Plan:\s*)?([^<\n]+?)\s*$", re.MULTILINE)
RULE = re.compile(r"\s*\|[\s|:-]*-[\s|:-]*")         # the line under a table's header


def heading(text):
    match = HEADING.search(text)
    return match.group(1) if match else None


def ticket_table(text):
    """The rows of a plan's "## Tickets" table, in order. Another table in that part, without titles, only tells about them."""
    rows, columns, inside, lines = [], None, False, text.splitlines()
    for line, below in zip(lines, [*lines[1:], ""]):
        if line.startswith("## "):
            inside = line.strip().lower() == "## tickets"
        elif inside and line.lstrip().startswith("|"):
            cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
            if columns is None or RULE.fullmatch(below):
                columns = [cell.lower() for cell in cells]
                continue
            row = dict(zip(columns, cells))
            key = KEY.search(cells[0])
            if key and "title" in columns and not any(known["key"] == key.group() for known in rows):
                title = row.get("title", "").replace("`", "").strip("* ")
                rows.append({"key": key.group(), "title": "" if title.startswith("<") else title,
                             "after": KEY.findall(row.get("depends on", ""))})
    return rows


def read_designs(project):
    """Every design with a design doc or a plan: slug, name, tickets, when its doc last changed."""
    designs = {}
    for folder in ("specs", "plans"):
        for path in sorted((Path(project) / folder).glob("*.md")):
            if path.stem.endswith("-brief") or not ledger.SLUG.fullmatch(path.stem):      # one ticket's own notes
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            design = designs.setdefault(path.stem, {"slug": path.stem, "name": None, "tickets": [], "changed": 0})
            design["name"] = design["name"] or heading(text)
            design["changed"] = max(design["changed"], path.stat().st_mtime)
            if folder == "plans":
                design["tickets"] = ticket_table(text)
    return list(designs.values())


class TooMany(snapshot.SourceError):
    """It refused, or asked for fewer questions. Asking again soon only makes it worse."""


def refusal(error, name):
    said = str(error)
    return TooMany(said.replace("Orca reported an error", f"{name} refused")) if REFUSED.search(said) else error


class Lines(list):
    """The ledger's readable lines, and what's wrong with the others, or None."""
    problem = None


def parse(line):
    """The event on a line, or None. One name can't be a list: everything looks things up by these."""
    try:
        event = json.loads(line)
    except (ValueError, RecursionError):
        return None
    if not isinstance(event, dict) or not isinstance(event.get("event"), str) \
            or any(isinstance(event.get(name), (list, dict)) for name in ONE):
        return None
    return event


def unusable(line):
    """What `ledger.py repair` would leave in its place. It could have been the line that stopped the crew."""
    return {"event": "ledger_repaired", "design": None,
            "lines": [line if isinstance(line, str) else json.dumps(line, default=str)]}


def read_ledger(path):
    """Every readable line, in order. A broken one is reported and doesn't hide the rest."""
    path = Path(path)
    for attempt in range(3):
        try:
            text = path.read_bytes().decode("utf-8", "replace")
        except FileNotFoundError:
            if path.parent.is_dir():
                return Lines()      # a new project
            raise snapshot.SourceError("The project isn't set up yet: it has no .crewcontrol folder") from None
        except OSError:
            raise snapshot.SourceError("The ledger couldn't be read") from None
        found, bad = Lines(), []
        for number, line in enumerate(text.split("\n"), 1):
            if line.strip():
                event = parse(line)
                if event is None:
                    bad.append(number)
                    event = unusable(line)
                found.append(event)
        if not bad:
            return found
        if attempt < 2:
            time.sleep(0.2)         # a bot may be halfway through writing it
    found.problem = (f"Line {bad[0]} of the crew's record can't be read" if len(bad) == 1 else
                     f"{len(bad)} lines of the crew's record can't be read") + ". The rest is shown"
    return found


def read_github(profile):
    """Pull requests and the newest merges, or None when the project has no repository yet."""
    if not profile.repository:
        return None
    try:
        with ThreadPoolExecutor(2) as pool:
            merged = pool.submit(roll_call.read_merged, profile.repository)
            return snapshot.read_github(profile.repository, profile.branches.staging) | {"merged": merged.result()}
    except snapshot.SourceError as error:
        raise refusal(error, "GitHub") from None


def read_linear(profile, teams):
    """Every ticket of the project's team, in one question for each team. teams: what the tickets'
    keys say. The profile's own team wins; without any tickets there's nothing to ask."""
    settings, issues = profile.linear, []
    if settings is None or not teams:
        return issues
    workspace = getattr(settings, "workspace", None)
    where = ("--workspace", workspace) if workspace else ()
    for team in [settings.team] if settings.team else sorted(teams):
        try:
            result = snapshot.orca("linear", "list-issues", "--team", team, *where)
        except snapshot.SourceError as error:
            raise refusal(error, "Linear") from None
        meta = result.get("meta") if isinstance(result.get("meta"), dict) else {}
        if result.get("truncated") or meta.get("partial") or meta.get("hasMore") or meta.get("workspaceErrors") \
                or not isinstance(result.get("issues"), list):
            raise snapshot.SourceError("Linear returned only part of the list")
        for issue in result["issues"]:
            issues.append({"key": issue["identifier"], "title": issue["title"], "url": issue.get("url"),
                           "state": (issue.get("state") or {}).get("type"), "created": issue.get("createdAt")})
    return issues


def read_orca(profile, project):
    """The project's workspaces and which have a builder at work, its workers as the roll call wants
    them, and each bot's chats. A bot works for every project, so its chats can be about another one."""
    project = Path(project).resolve()
    workspaces, workers = snapshot.read_workspaces(), snapshot.running_workers()
    building = snapshot.builder_workspaces(workspaces, workers, project, profile.builders())
    main = next(w for w in workspaces if w.get("isMainWorktree") and w.get("path")
                and Path(w["path"]).resolve() == project)
    ours = [w for w in workspaces if w.get("repoId") == main["repoId"] and not w.get("isMainWorktree")]
    return {"folder": str(project), "workspaces": ours, "building": building, "workers": roll_call.workers_here(workers, workspaces, project),
            "bots": {BOTS[w["bot"]]: w.get("agents") or [] for w in workspaces if w.get("botHome") and w.get("bot") in BOTS}}
