#!/usr/bin/env python3
"""Read what the crew is doing right now and write it as a policy snapshot. Uses no AI.

    python3 scripts/snapshot.py <profile> <ledger.jsonl> [--out FILE]

Reads GitHub, Orca, Codeburn and the project's ledger, plans and specs, writes
snapshot.json next to the ledger (or to --out), and prints the same status in
plain words. It only reads; the file is the one thing it changes. See
docs/snapshot.md.

A reading that fails is written as unknown, which the policy treats as blocked.
Exits 0 when everything was read, 1 when something is unknown, 2 on bad input.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import crewcontrol as cc  # noqa: E402
import projects  # noqa: E402
from ledger import (HOLDS, Board, by_codex, codex_checker, codex_writers, coding_history, drawn_for, reader_provider,  # noqa: E402
                    round_provider, rounds_used, seat_needs, unanswered_block)

TIMEOUT = 45                # seconds for one command
STAGING_CONTEXT = "crewcontrol/staging-live-checks"     # set by templates/ci/deploy-staging.yml
KEY = r"[A-Z][A-Z0-9]*-\d+"
ANY_CASE = r"[A-Za-z][A-Za-z0-9]*-\d+"
BODY_KEY = re.compile(rf"^\W*ticket:\W*(?:https?://\S*?/issue/)?({ANY_CASE})\b", re.IGNORECASE | re.MULTILINE)
TITLE_KEY = re.compile(rf"\W*({KEY})\b")
BRANCH_KEY = re.compile(rf"(?:^|/)({ANY_CASE})(?=-|$)")
TAKE_OUT = re.compile(r"\s*Take out (`?)([A-Za-z0-9][\w-]*)\1\s*")      # the title set in bots/release/SOUL.md
KIND = re.compile(r'"event"\s*:\s*"([a-z0-9_]*)')
ABOUT_AN_IDEA = re.compile(r'"design"\s*:\s*"[a-z0-9]')
RULES_FILES = (".claude/settings.json",)      # all that CrewControl writes into an app's repository after its set-up
REVIEW_LINES = ("review_requested", "review_started", "verdict", "retested")
WINDOWS = ("session", "weekly", "monthly")
READERS = re.compile(r"review-\d+-(second|correctness|tests|maintainability|design|security|judge)(-\d+)?|critic-.+-\d+",
                     re.IGNORECASE)     # workspaces of the Reviewer's own workers and of critics
BUILDER_BOTS = (None, "Builder")    # who owns a workspace a builder works in
DETAIL_BATCH = 10           # pull requests per GitHub request
COMMITS_LISTED = 250        # GitHub never lists more of a pull request's commits, and doesn't say that it stopped
ASKED_AT_ONCE = 50          # commits looked up by name in one GitHub request
LINE_ROUNDS = 10            # how often a large pull request's own line is followed for another 100 commits


class SourceError(Exception):
    """A source couldn't be read. The message is for people."""


def run_json(command, name):
    # Without these, Orca lists only the caller's own workers instead of all of them.
    env = {key: value for key, value in os.environ.items()
           if key not in ("ORCA_TERMINAL_HANDLE", "ORCA_AGENT_SESSION_ID")}
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=TIMEOUT, env=env)
    except FileNotFoundError:
        raise SourceError(f"{name} isn't installed or can't be found") from None
    except subprocess.TimeoutExpired:
        raise SourceError(f"{name} didn't answer within {TIMEOUT} seconds") from None
    except OSError as error:
        raise SourceError(f"{name} couldn't be run ({error.strerror})") from None
    if done.returncode:
        detail = " ".join((done.stderr or done.stdout).split())[:200]
        raise SourceError(f"{name} reported an error: {detail or 'no details'}")
    try:
        return json.loads(done.stdout)
    except ValueError:
        raise SourceError(f"{name} gave an answer that couldn't be understood") from None


def full_sha(value):
    """A full commit SHA in lower case, or None. Bots type these by hand."""
    text = value.strip().lower() if isinstance(value, str) else ""
    return text if cc.SHA.fullmatch(text) else None


def whole(value):
    if isinstance(value, str) and value.strip().lstrip("#").isdigit():
        value = int(value.strip().lstrip("#"))
    return value if type(value) is int and value > 0 else None


def moment(value):
    try:
        return cc.parse_time(value, "time")
    except cc.PolicyError:
        return None


# ---------------------------------------------------------------- Codeburn


def read_spend():
    data = run_json(["codeburn", "status", "--format", "json"], "Codeburn")
    try:
        if data["currency"] != "USD":
            raise SourceError(f"Codeburn reports {data['currency']}, not US dollars")
        cost = data["month"]["cost"]
    except (KeyError, TypeError):
        raise SourceError("Codeburn's answer has no monthly spend") from None
    if type(cost) not in (int, float) or not 0 <= cost < float("inf"):
        raise SourceError("Codeburn's monthly spend isn't a number")
    return str(cost)


# ---------------------------------------------------------------- Orca


def orca(*command):
    answer = run_json(["orca", *command, "--json"], "Orca")
    if not isinstance(answer, dict) or answer.get("ok") is not True or not isinstance(answer.get("result"), dict):
        raise SourceError("Orca gave an answer that couldn't be understood")
    return answer["result"]


def plan_usage(limits, now, agents=cc.AGENTS):
    """(the fullest window of each subscription in use, when Orca read it, problems). None when unknown or old."""
    usage, read_at, problems = dict.fromkeys(cc.AGENTS), dict.fromkeys(cc.AGENTS), []
    for agent in agents:
        entry = (limits or {}).get(agent) or {}
        used = [window["usedPercent"] for window in (entry.get(name) for name in WINDOWS)
                if isinstance(window, dict) and type(window.get("usedPercent")) in (int, float)]
        updated = entry.get("updatedAt")
        age = now.timestamp() - updated / 1000 if type(updated) in (int, float) else None
        if entry.get("status") != "ok" or not used:
            problems.append(f"Orca doesn't know the {cc.PROVIDER_NAMES[agent]} plan usage")
        elif age is None or age > cc.PLAN_USAGE_STALE_SECONDS:
            problems.append(f"Orca's {cc.PROVIDER_NAMES[agent]} plan usage is out of date")
        else:
            usage[agent] = max(used)
            read_at[agent] = datetime.fromtimestamp(updated / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return usage, read_at, problems


def agents_of(profile):
    """The subscriptions this profile's bots run on. A project can use Claude alone."""
    used = {model.agent for model in profile.model_table().values()}
    return tuple(agent for agent in cc.AGENTS if agent in used)


def running_workers():
    """Every worker with an unfinished job, on this Mac and connected servers."""
    found = {}
    for state in ("active", "retained"):    # a worker someone kept open is "retained" while it works
        cursor, seen = None, set()
        while True:
            more = ("--cursor", cursor) if cursor else ()
            result = orca("orchestration", "worker-list", "--full", "--include-remote", "--limit", "100",
                          "--terminal-state", state, *more)
            if (result.get("scope") or {}).get("source") != "all" or not isinstance(result.get("workers"), list):
                raise SourceError("Orca didn't list every worker")
            for worker in result["workers"]:
                if worker.get("dispatchStatus") not in ("completed", "failed"):
                    found[worker.get("dispatchId")] = worker
            page = result.get("page") or {}
            cursor = page.get("nextCursor")
            if not cursor:
                if page.get("hasMore"):
                    raise SourceError("Orca didn't list every worker")
                break
            if cursor in seen:
                raise SourceError("Orca kept repeating its list of workers")
            seen.add(cursor)
    return list(found.values())


def worker_place(worker):
    return (((worker.get("projection") or {}).get("workspace") or {}).get("id")
            or (worker.get("resource") or {}).get("worktreeId"))


def builder_workspaces(workspaces, workers, project, agents, ledger=()):
    """The project's workspaces where a builder is at work now, one entry each."""
    agents = {agents} if isinstance(agents, str) else agents
    main = [w for w in workspaces if w.get("isMainWorktree") and w.get("path")
            and Path(w["path"]).resolve() == project]
    if not main:
        raise SourceError(f"Orca doesn't know the project folder {project}")
    repo = main[0].get("repoId")
    by_id = {w.get("worktreeId"): w for w in workspaces}
    recorded = {e["dispatch"] for e in ledger or () if e.get("event") == "ticket_started"
                and isinstance(e.get("dispatch"), str) and e["dispatch"].strip()}
    building = {}
    for worker in workers:
        place = worker_place(worker)
        workspace = by_id.get(place)
        # Only infer a worker's role while its start is missing. A recorded
        # builder stays counted through a workspace rename or provider change.
        if worker.get("dispatchId") not in recorded:
            runs_on = ((worker.get("projection") or {}).get("provider") or {}).get("id")
            names = (str(place).split("/")[-1], (workspace or {}).get("displayName"))
            if any(READERS.fullmatch(name or "") for name in names):
                continue
            if (runs_on and runs_on not in agents and (workspace or {}).get("bot") != "Builder"
                    and not any(re.fullmatch(KEY, (n or "").split("::")[-1], re.I) for n in names)):
                continue
        if workspace is None:
            # Another computer's workspace, or one just made. Its id starts with the project's.
            if place and str(place).split("::")[0] == repo:
                building[place] = {"worktreeId": place}
            continue
        # Nobody builds in the main folder; other bots' workspaces are reviews and checks.
        if workspace.get("repoId") == repo and not workspace.get("isMainWorktree") \
                and workspace.get("bot") in BUILDER_BOTS:
            building[place] = workspace
    return list(building.values())


def read_workspaces():
    result = orca("worktree", "ps", "--limit", "1000")
    if result.get("truncated") or not isinstance(result.get("worktrees"), list):
        raise SourceError("Orca didn't list every workspace")
    return result["worktrees"]


# ---------------------------------------------------------------- GitHub


LIST = """query($owner:String!,$name:String!,$staging:String!,$ref:String!,$after:String){
 repository(owner:$owner,name:$name){
  open:pullRequests(states:OPEN,first:100,after:$after){pageInfo{hasNextPage endCursor} nodes{number}}
  closed:pullRequests(states:CLOSED,first:50,orderBy:{field:UPDATED_AT,direction:DESC}){
   nodes{number title headRefName isCrossRepository}}
  staged:pullRequests(states:MERGED,baseRefName:$staging,first:50,orderBy:{field:UPDATED_AT,direction:DESC}){
   nodes{number title headRefName isCrossRepository mergedAt changedFiles files(first:5){nodes{path changeType}}}}
  staging:object(expression:$ref){... on Commit{oid status{context(name:"%s"){state}}}}
 }}""" % STAGING_CONTEXT

COMMIT = """oid committedDate parents(first:1){nodes{oid}}
  statusCheckRollup{contexts(first:50){pageInfo{hasNextPage} nodes{__typename
   ... on StatusContext{context state description isRequired(pullRequestNumber:%d)}
   ... on CheckRun{name status conclusion startedAt isRequired(pullRequestNumber:%d)
    checkSuite{workflowRun{event workflow{name}}}}}}}"""

COMMITS = "totalCount pageInfo{hasPreviousPage startCursor} nodes{commit{%s}}" % COMMIT

DETAIL = """number title body state createdAt mergeable headRefName headRefOid baseRefName isCrossRepository headRepositoryOwner{login}
 baseRef{target{oid}}
 commits(last:100){%s}""" % COMMITS

OLDER = """query($owner:String!,$name:String!,$before:String!){repository(owner:$owner,name:$name){
 pullRequest(number:%%d){headRefOid commits(last:100,before:$before){%s}}}}""" % COMMITS


def graphql(query, **variables):
    command = ["gh", "api", "graphql", "-f", f"query={query}"]
    for name, value in variables.items():
        command += ["-f", f"{name}={value}"]
    data = run_json(command, "GitHub")
    repository = (data.get("data") or {}).get("repository") if isinstance(data, dict) else None
    if not repository or data.get("errors"):
        raise SourceError("GitHub didn't return the project's repository")
    return repository


def branch_name(pr):
    """A fork's branch keeps its owner's name, so it can't pass for one of ours."""
    if not pr["isCrossRepository"]:
        return pr["headRefName"]
    owner = (pr.get("headRepositoryOwner") or {}).get("login") or "unknown"
    return f"{owner}:{pr['headRefName']}"


def check_state(commit):
    """passing, failing, cancelled, pending, or None when there are no checks. Required checks
    decide when the repository has any; otherwise every check does."""
    contexts = (commit.get("statusCheckRollup") or {}).get("contexts")
    if not contexts:
        return None
    latest = {}
    for node in contexts["nodes"]:
        if node["__typename"] == "StatusContext":
            state = {"SUCCESS": "passing", "PENDING": "pending", "EXPECTED": "pending"}.get(node["state"], "failing")
            latest[("status", node["context"])] = ("", state, node["isRequired"])
            continue
        if node["status"] != "COMPLETED":
            state = "pending"
        else:
            state = {"SUCCESS": "passing", "NEUTRAL": "passing", "SKIPPED": "passing", "CANCELLED": "cancelled",
                     "STALE": "cancelled"}.get(node["conclusion"], "failing")
        run = (node.get("checkSuite") or {}).get("workflowRun") or {}
        key = (node["name"], (run.get("workflow") or {}).get("name"), run.get("event"))
        started = node.get("startedAt") or "~"      # not started yet is the newest
        if key not in latest or started >= latest[key][0]:
            latest[key] = (started, state, node["isRequired"])
    checks = list(latest.values())
    states = {state for _, state, required in checks if required} or {state for _, state, _ in checks}
    for state in ("failing", "cancelled"):
        if state in states:
            return state
    if contexts["pageInfo"]["hasNextPage"]:
        return None     # some weren't read
    return next((state for state in ("pending", "passing") if state in states), None)


def checks_unread(commit):
    """Does a commit have more checks than were read? One that failed may be among them."""
    contexts = (commit.get("statusCheckRollup") or {}).get("contexts")
    return bool(contexts and contexts["pageInfo"]["hasNextPage"])


def checks_cover(commit):
    """What passing checks covered: everything, part of the app, or None when that can't be told.
    Only the checks on the owner's Mac can cover a part, and their status says which."""
    contexts = (commit.get("statusCheckRollup") or {}).get("contexts")
    if check_state(commit) != "passing" or contexts["pageInfo"]["hasNextPage"]:
        return None
    own = [node for node in contexts["nodes"]
           if node["__typename"] == "StatusContext" and node["context"] == cc.LOCAL_CHECKS]
    said = [node.get("description") or "" for node in own]
    if all(words.startswith(cc.PASSED_EVERYTHING + " ") for words in said):
        return "everything"
    return "part" if all(re.match(r"Passed \S.* only on ", words) for words in said) else None


def older_commits(repository, node):
    """The commits before the newest 100, from as many more requests as that takes."""
    owner, name = owner_and_name(repository)
    listed, older = node["commits"], []
    total, number = listed["totalCount"], node["number"]
    while listed["pageInfo"]["hasPreviousPage"]:
        page = graphql(OLDER % (number, number, number), owner=owner, name=name,
                       before=listed["pageInfo"]["startCursor"])["pullRequest"]
        listed = page["commits"]
        if page["headRefOid"] != node["headRefOid"] or listed["totalCount"] != total \
                or not listed["nodes"] or len(older) >= total:
            raise SourceError(f"Pull request #{number} changed while it was read")
        older = [commit["commit"] for commit in listed["nodes"]] + older
    return older


def pushed_versions(repository, node):
    """Every commit that was ever the newest of this pull request's branch, from GitHub's list of pushes."""
    pushes = run_json(["gh", "api", "--paginate", "-X", "GET", f"repos/{repository}/activity",
                       "-f", f"ref=refs/heads/{node['headRefName']}", "-F", "per_page=100"], "GitHub")
    nothing, opened = "0" * 40, moment(node["createdAt"])
    versions = {push["after"] for push in pushes}
    # Whole only if every push follows another one, back to a branch made before the pull request was opened.
    # A branch that was renamed later has no pushes under its old name.
    made = [moment(push["timestamp"]) for push in pushes if push["before"] == nothing]
    if node["headRefOid"] not in versions or not all(push["before"] in versions | {nothing} for push in pushes) \
            or not opened or not any(when and when <= opened for when in made):
        raise SourceError(f"GitHub doesn't list every push to pull request #{node['number']}")
    return versions - {nothing}         # the branch was deleted, which is no version


def own_line(commits, head):
    """The commits from the newest one back along first parents. What a merge brought in isn't on it."""
    parents = {commit["oid"]: [parent["oid"] for parent in commit["parents"]["nodes"]] for commit in commits}
    line = set()
    while head in parents and head not in line:
        line.add(head)
        head = next(iter(parents[head]), None)
    return line


def look_up(repository, node, fields, *compared):
    """More about a pull request whose commits aren't all listed: its own part of the answer, and the repository's.
    compared: (a branch of it, commits to compare with that branch)."""
    owner, name = owner_and_name(repository)
    compare = " ".join("%s{target{oid} %s}" % (branch, " ".join(f'c{i}:compare(headRef:"{sha}"){{aheadBy}}'
                                                    for i, sha in enumerate(shas))) for branch, shas in compared if shas)
    answer = graphql("query($owner:String!,$name:String!){repository(owner:$owner,name:$name){"
                     f"pullRequest(number:{node['number']}){{headRefOid {compare}}} {fields}}}}}", owner=owner, name=name)
    if answer["pullRequest"]["headRefOid"] != node["headRefOid"]:
        raise SourceError(f"Pull request #{node['number']} changed while it was read")
    return answer["pullRequest"], answer


def in_batches(shas):
    shas = sorted(shas)
    return [shas[i:i + ASKED_AT_ONCE] for i in range(0, len(shas), ASKED_AT_ONCE)]


def doubtful_versions(commits):
    """Commit -> its state, for those that failed or may have: some of their checks weren't read."""
    return {commit["oid"]: state for commit in commits
            if (state := check_state(commit)) == "failing" or checks_unread(commit)}


def doubtful_in_large(repository, node):
    """The same for a pull request with more commits than GitHub lists, for its own versions only: what was pushed to
    its branch, and the branch's own line. Each is looked up by name (D-114)."""
    head, fields = node["headRefOid"], COMMIT % (node["number"], node["number"])
    newest = {commit["commit"]["oid"]: commit["commit"] for commit in node["commits"]["nodes"]}
    if head not in newest:
        raise SourceError(f"GitHub doesn't list the newest commit of pull request #{node['number']}")
    known, pushed = dict(newest), pushed_versions(repository, node)
    for batch in in_batches(pushed - known.keys()):
        _, answer = look_up(repository, node, " ".join(
            f'v{i}:object(oid:"{sha}"){{... on Commit{{{fields}}}}}' for i, sha in enumerate(batch)))
        known |= {sha: answer[f"v{i}"] for i, sha in enumerate(batch)}
        if any(known[sha]["oid"] != sha for sha in batch):
            raise SourceError("GitHub gave an answer that couldn't be understood")
    # The line goes on below what is known until it reaches the branch that the pull request goes into.
    for _ in range(LINE_ROUNDS):
        line = own_line(known.values(), head)
        ends = {parent["oid"] for sha in line for parent in known[sha]["parents"]["nodes"]} - line
        if not ends:
            break           # the repository's first commit
        end, = ends
        if not look_up(repository, node, "", ("baseRef", [end]))[0]["baseRef"]["c0"]["aheadBy"]:
            break
        _, answer = look_up(repository, node, f'line:object(oid:"{end}"){{... on Commit{{'
                                              f'history(first:100){{nodes{{{fields}}}}}}}}}')
        known |= {commit["oid"]: commit for commit in answer["line"]["history"]["nodes"]}
    else:
        raise SourceError(f"The own commits of pull request #{node['number']} are too many to follow")
    doubtful = doubtful_versions(known[sha] for sha in pushed | line)
    # As in a shorter list: not what a force-push replaced, nor what the other branch has already.
    for batch in in_batches(doubtful.keys() - newest.keys()):
        found, _ = look_up(repository, node, "", ("baseRef", batch), ("headRef", batch))
        if found["headRef"]["target"]["oid"] != head:       # pushed to after it was closed: it says nothing about then
            raise SourceError(f"The branch of pull request #{node['number']} has moved on")
        for i, sha in enumerate(batch):
            if found["headRef"][f"c{i}"]["aheadBy"] or not found["baseRef"][f"c{i}"]["aheadBy"]:
                del doubtful[sha]
    return doubtful


def failed_versions(repository, node):
    """How many versions of a pull request failed their checks, or None when that can't be told. Never too few.

    GitHub's list also holds the commits of other branches merged into this one, with the checks of their own pull
    requests. Those that were never this branch's newest aren't counted. Telling them apart takes one more request for
    every 100 pushes, only when a commit off the branch's own line failed or has unread checks (D-110)."""
    commits = [commit["commit"] for commit in node["commits"]["nodes"]]
    more = node["commits"]["pageInfo"]["hasPreviousPage"]
    try:
        if node["commits"]["totalCount"] > COMMITS_LISTED:
            failed = doubtful_in_large(repository, node)
            return len(failed) if set(failed.values()) <= {"failing"} else None
        if more:
            commits = older_commits(repository, node) + commits
        if len({commit["oid"] for commit in commits}) != node["commits"]["totalCount"] \
                or more and commits[-1]["oid"] != node["headRefOid"]:
            return None         # some are missing
        failed = doubtful_versions(commits)
        if failed and failed.keys() - (line := own_line(commits, commits[-1]["oid"])):
            own = line | pushed_versions(repository, node)
            failed = {sha: state for sha, state in failed.items() if sha in own}
    except (SourceError, KeyError, TypeError, IndexError, AttributeError):
        return None         # the rest of the pull request is still known
    return len(failed) if set(failed.values()) <= {"failing"} else None


def read_pull_request(node, repository):
    commits = node["commits"]["nodes"]
    states = [check_state(commit["commit"]) for commit in commits]
    current = commits and commits[-1]["commit"]["oid"] == node["headRefOid"]
    return {
        "number": node["number"], "title": node["title"], "body": node.get("body"), "open": node["state"] == "OPEN",
        "base": node["baseRefName"], "head_branch": branch_name(node), "head_sha": full_sha(node["headRefOid"]),
        # baseRefOid is where the pull request was last updated, not the branch's newest commit.
        "base_sha": full_sha(((node.get("baseRef") or {}).get("target") or {}).get("oid")),
        # Nothing merges on a cancelled check, but a newer push cancels the one before it, so it's no failed attempt.
        "checks": ("failing" if states[-1] == "cancelled" else states[-1]) if current else None,
        "checks_cover": checks_cover(commits[-1]["commit"]) if current else None,
        "failed_versions": failed_versions(repository, node),       # one failed version is one attempt
        # For crew view only. The policy doesn't use these.
        "opened_at": node.get("createdAt"), "conflict": node.get("mergeable") == "CONFLICTING",
        "pushed_at": commits[-1]["commit"].get("committedDate") if commits else None,
    }


def owner_and_name(repository):
    if not repository or repository.count("/") != 1:
        raise SourceError("The profile has no GitHub repository, so GitHub wasn't read")
    return repository.split("/")


def read_pull_requests(repository, numbers):
    """These pull requests, with their checks."""
    owner, name = owner_and_name(repository)

    def details(batch):
        fields = " ".join(f"p{n}:pullRequest(number:{n}){{{DETAIL % (n, n)}}}" for n in batch)
        answer = graphql("query($owner:String!,$name:String!){repository(owner:$owner,name:$name){"
                         + fields + "}}", owner=owner, name=name)
        return [read_pull_request(answer[f"p{n}"], repository) for n in batch]

    batches = [numbers[i:i + DETAIL_BATCH] for i in range(0, len(numbers), DETAIL_BATCH)]
    try:
        with ThreadPoolExecutor(4) as pool:
            return [pr for batch in pool.map(details, batches) for pr in batch]
    except (KeyError, TypeError, IndexError):
        raise SourceError("GitHub gave an answer that couldn't be understood") from None


def only_rules(node):
    """Does GitHub show that a pull request changed nothing but the crew's own rules? False when it can't be told."""
    files = (node.get("files") or {}).get("nodes") or []
    return len(files) == node.get("changedFiles") and bool(files) and all(
        file and file.get("path") in RULES_FILES and file.get("changeType") in ("ADDED", "MODIFIED")
        for file in files)      # a renamed file could have been the app's, and the crew never deletes its own


def read_github(repository, staging):
    owner, name = owner_and_name(repository)
    numbers, after, first = [], {}, None
    try:
        while True:
            page = graphql(LIST, owner=owner, name=name, staging=staging, ref=f"refs/heads/{staging}", **after)
            first = first or page
            numbers += [node["number"] for node in page["open"]["nodes"]]
            if not page["open"]["pageInfo"]["hasNextPage"]:
                break
            after = {"after": page["open"]["pageInfo"]["endCursor"]}
        numbers += [node["number"] for node in first["closed"]["nodes"]]
        prs = read_pull_requests(repository, numbers)
        merged = [{"number": node["number"], "title": node["title"], "head_branch": branch_name(node),
                   "merged_at": node["mergedAt"], "only_rules": only_rules(node)} for node in first["staged"]["nodes"]]
        tip = first["staging"] or {}
        context = (tip.get("status") or {}).get("context") or {}
    except (KeyError, TypeError, IndexError):
        raise SourceError("GitHub gave an answer that couldn't be understood") from None
    # A pull request can close between the two requests; "open" is what it was last.
    return {"prs": prs, "into_staging": merged, "staging_sha": full_sha(tip.get("oid")),
            "staging_checks": {"SUCCESS": "pass", "PENDING": "pending", "EXPECTED": "pending", "FAILURE": "fail",
                               "ERROR": "fail"}.get(context.get("state"))}


# ---------------------------------------------------------------- the project's own files


def read_ledger(path):
    """Every event, in the order written. One unreadable line makes the whole ledger
    unknown: it could be the incident or failed review that should stop the work."""
    for attempt in range(3):
        try:
            text = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            raise SourceError("The project has no ledger yet") from None
        except (OSError, UnicodeDecodeError):
            raise SourceError("The ledger couldn't be read") from None
        events, bad = [], None
        for number, line in enumerate(text.splitlines(), 1):
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except ValueError:
                event = None
            if not isinstance(event, dict) or not isinstance(event.get("event"), str):
                bad = number
                break
            events.append(event)
        if bad is None:
            return events
        time.sleep(0.2)     # a bot may be halfway through writing it
    raise SourceError(f"Line {bad} of the ledger can't be read")


RULE = re.compile(r"\s*\|[\s|:-]*-[\s|:-]*")         # the line under a table's header
# A "Depends on" cell that says all of it: nothing, or keys and no other words.
CLEAR = re.compile(rf"[\s`*]*(?:—|–|-|none|{KEY}(?:[\s`*]*(?:,|and|&|\+)[\s`*]*{KEY})*)[\s`*.]*", re.IGNORECASE)


TICKETS = re.compile(r"tickets(\s+of\s.*)?", re.IGNORECASE)        # a heading over a ticket table


def ticket_table(text, later=False):
    """The rows of a plan's "## Tickets" table, in order. Another table in that part, without titles, only tells about them.
    later: also a later milestone's, under "### Tickets" or "### Tickets of …"."""
    rows, columns, inside, lines = [], None, False, text.splitlines()
    for line, below in zip(lines, [*lines[1:], ""]):
        heading = re.match(r"(#{1,6})\s+(.*)", line)
        level = len(heading[1]) if heading else 0
        if level and later and TICKETS.fullmatch(heading[2].strip()) and level > 1:
            inside, columns = level, None
        elif level and inside and level <= inside:
            inside = False
        elif level == 2:
            inside = 2 if line.strip().lower() == "## tickets" else False
        elif inside and line.lstrip().startswith("|"):
            cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
            if columns is None or RULE.fullmatch(below):
                columns = [cell.lower() for cell in cells]
                continue
            row = dict(zip(columns, cells))
            key = re.search(rf"\b{KEY}\b", cells[0])
            if key and "title" in columns and not any(known["key"] == key.group() for known in rows):
                title = row.get("title", "").replace("`", "").strip("* ")
                after = row.get("depends on", "")
                rows.append({"key": key.group(), "title": "" if title.startswith("<") else title,
                             "after": re.findall(rf"\b{KEY}\b", after), "clear": bool(CLEAR.fullmatch(after))})
    return rows


def read_dependencies(project):
    """(design, ticket) -> the tickets it depends on, as its plan says. Left out when the plan doesn't say for sure."""
    found = {}
    for path in sorted((Path(project) / "plans").glob("*.md")):
        if not path.stem.endswith("-brief"):
            for row in ticket_table(path.read_text(encoding="utf-8", errors="replace"), later=True):
                if row["clear"]:
                    found[path.stem, row["key"]] = tuple(row["after"])
    return found


def read_plans(project):
    """Ticket key -> design, from the ticket tables, and the slugs of every design."""
    tickets, slugs = {}, set()
    for path in sorted((project / "plans").glob("*.md")):
        if path.stem.endswith("-brief"):
            continue
        slugs.add(path.stem)
        in_tickets = False
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("## "):
                in_tickets = line.strip().lower() == "## tickets"
            elif in_tickets and line.lstrip().startswith("|"):
                key = re.search(rf"\b{KEY}\b", line.split("|")[1])
                if key:
                    tickets[key.group()] = path.stem
    slugs |= {path.stem for path in (project / "specs").glob("*.md")}
    return tickets, slugs


# ---------------------------------------------------------------- putting it together


def shipped_designs(released):
    """The designs a `released` line put live."""
    listed, slug = released.get("designs"), released.get("design")
    shipped = [s for s in listed if isinstance(s, str)] if isinstance(listed, list) else []
    return shipped or [slug] * (isinstance(slug, str) and bool(slug.strip()))


def record_release(event, releases):
    """Remember what each version put live, and return the designs an undo of production sends
    back to staging: those of the version undone, else only the line's own, never any other.
    A quick fix never waited on staging, so undoing one sends nothing back. releases starts as {}."""
    kind, sha, slug = event["event"], full_sha(event.get("sha")), event.get("design")
    if kind == "released":
        releases[sha] = shipped_designs(event)
    elif kind == "hotfix_approved":
        releases["approved", whole(event.get("pr"))] = slug
    elif kind == "merged" and isinstance(slug, str) and releases.get(("approved", whole(event.get("pr")))) == slug:
        releases["quick fix", slug] = []        # shipped: until it's released, an undo is about this
    elif kind == "staged" and isinstance(slug, str):
        releases.pop(("quick fix", slug), None)     # an old one says nothing about a later undo
    elif kind == "hotfix_released":
        releases[sha] = releases.pop(("quick fix", slug if isinstance(slug, str) else None), [])
    elif kind == "rolled_back" and event.get("env") == "production":
        sha = full_sha(event.get("from"))
        if sha is not None and sha in releases:
            return releases[sha]
        if isinstance(slug, str) and slug.strip():      # its deploy failed, so there's no `released`
            return releases.pop(("quick fix", slug), [slug])
    return []


NEW_DESIGN = {"g3_approved": False, "part_approved": False, "on_staging": False, "hotfix_approved": False,
              "cancelled": False, "undone": False, "reopened": False}


def slot_approved(design):
    """Has the owner approved what this design has on staging? Only for the staging slot: a release needs g3_approved."""
    return design["g3_approved"] or design["part_approved"]


def design_states(events):
    """Slug -> the thumbs-up, staging, cancelled, undone and reopened facts, replayed from the ledger."""
    designs, releases, staged, unplanned = {}, {}, set(), set()     # unplanned: waiting for its plan's approval
    holding = set()     # reopened, cancelled or undone since it was last staged: no `next_milestone` frees its slot

    def of(slug):
        return designs.setdefault(slug, dict(NEW_DESIGN))

    for event in events:
        slug, kind = event.get("design"), event["event"]
        slug = slug if isinstance(slug, str) and slug.strip() else None
        for one in record_release(event, releases):
            # Still on staging, but broken until its fix is there too.
            if one in staged:
                of(one).update(on_staging=True, g3_approved=False, part_approved=False, undone=True)
                holding.add(one)
        if kind == "released":
            for one in shipped_designs(event):
                of(one).update(on_staging=False, part_approved=False, undone=False)
        if not slug:
            continue
        design = of(slug)
        if kind in ("design_reopened", "g2_approved", "bug_accepted", "dropped"):
            design["reopened"] = kind == "design_reopened"      # until a new plan is approved
        if kind in ("design_reopened", "cancel_requested", "dropped") \
                or kind == "rolled_back" and event.get("env") != "production":
            holding.add(slug)       # a later thumbs-up may be a late one, so only new work on staging ends this
            design["part_approved"] = False
        if kind == "staged":        # new work on staging needs a new thumbs-up
            staged.add(slug)
            holding.discard(slug)
            design.update(on_staging=True, g3_approved=False, part_approved=False, undone=False)
        elif kind == "g3_approved":
            design["g3_approved"] = True
        elif kind in ("design_reopened", "next_milestone"):     # what's on staging stays there
            # An approved part keeps its OK for the staging slot, and for nothing else (D-107).
            design["part_approved"] = design["on_staging"] and slug not in holding and slot_approved(design)
            design["g3_approved"] = False
            unplanned.add(slug)
        elif kind == "dropped":     # nothing the owner approved for it counts any more
            design.update(g3_approved=False, hotfix_approved=False, cancelled=True)
            if takes_effect(event, events):
                staged.discard(slug)
                design.update(on_staging=False, undone=False)
        elif kind == "cancel_requested":
            design.update(g3_approved=False, hotfix_approved=False, cancelled=True)
        elif kind == "g1_approved":
            unplanned.add(slug)
        elif kind == "bug_accepted":
            unplanned.discard(slug)
        elif kind == "g2_approved" or kind == "tickets_created" and slug not in unplanned \
                and event.get("quick_fix") is not True:
            unplanned.discard(slug)
            design["cancelled"] = False     # the owner wants it after all
        elif kind in ("hotfix_approved", "hotfix_released"):
            design["hotfix_approved"] = kind == "hotfix_approved"
        elif kind == "rolled_back" and event.get("env") == "production":
            design["hotfix_approved"] = False
    return designs


def shipping_designs(events, production):
    """The designs whose release is merged into production, though nobody recorded yet that it's live.
    From then on the next one can go to staging: this release can't pick it up any more."""
    owner, quick, staged, release = Board(events).owner, set(), {}, -1
    for line, event in enumerate(events):
        number = whole(event.get("pr"))
        if event["event"] == "staged" and isinstance(event.get("design"), str):
            staged[event["design"]] = line
        elif event["event"] == "hotfix_approved":
            quick.add(number)
        elif event["event"] == "merged" and event.get("into") == production and number not in owner \
                and number not in quick:
            release = line
    return {slug for slug, design in design_states(events).items()
            if design["on_staging"] and slot_approved(design) and staged.get(slug, release) < release}


def titled_take_out(pr, events, branches):
    """The design a pull request says it takes out of staging, open or merged, or None. Being
    titled "Take out `<slug>`" isn't enough: ticket and feature work never counts."""
    title, head = TAKE_OUT.fullmatch(pr.get("title") or ""), pr.get("head_branch") or ""
    if not title or pr.get("base", branches.staging) != branches.staging or branches.is_feature(head) \
            or head == branches.production or BODY_KEY.search(pr.get("body") or ""):
        return None
    tickets = set()
    for event in events:
        if isinstance(event.get("ticket"), str):
            if whole(event.get("pr")) == pr["number"] or head and event.get("branch") == head:
                return None
            tickets.add(event["ticket"].upper())
        if event["event"] == "tickets_created" and isinstance(event.get("tickets"), list):
            tickets |= {key.upper() for key in event["tickets"] if isinstance(key, str)}
    named = BRANCH_KEY.search(head)     # finds revert-8 in GitHub's own revert-8-me/t-1-button, which is no ticket
    return None if named and named.group(1).upper() in tickets else title.group(2)


def take_out_of(pr, events, merged_prs, branches):
    """The cancelled design this pull request takes back out of staging, or None when it's
    an ordinary pull request. Pure; arguments as for in_staging."""
    slug = titled_take_out(pr, events, branches)
    if slug and design_states(events).get(slug, NEW_DESIGN)["cancelled"] \
            and in_staging(events, merged_prs, slug, branches):
        return slug
    return None


def rules_merges(events, merged_prs, branches, tickets):
    """Pull request -> its names in the ledger, for each merge into staging that changed only the crew's rules and has no
    feature behind it. It takes no staging slot. Pure. Anything recorded for it besides reviews and such merges, such as
    a ticket, a plan, a card or a `staged` line, makes it ordinary work."""
    names = {pr["number"]: set() for pr in merged_prs or () if pr.get("only_rules") is True
             and pr["head_branch"] != branches.production and not branch_design(branches, pr["head_branch"])
             and not TAKE_OUT.fullmatch(pr["title"] or "") and not find_ticket([pr["head_branch"]], tickets, pr["title"])}
    ordinary = set()
    for event in events:
        kind, number, several = event["event"], whole(event.get("pr")), event.get("designs")
        if kind in ("nudged", "policy_refused") or kind in HOLDS and not event.get("tickets"):
            continue        # moves no work
        slugs = {slug for slug in [event.get("design"), *(several if isinstance(several, list) else ())]
                 if isinstance(slug, str)}
        if number in names:
            names[number] |= slugs
        if event.get("ticket") or not (kind in REVIEW_LINES or kind == "merged" and number in names
                                       and event.get("into") == branches.staging):
            ordinary |= slugs | {number}
    return {number: slugs for number, slugs in names.items() if number not in ordinary and not slugs & ordinary}


def takes_effect(dropped, events):
    """Did this `dropped` line take code out of staging? Only the Release bot's does: it names
    the take-out's own pull request, never one that brought work in."""
    number = whole(dropped.get("pr"))
    return number is not None and dropped.get("stage", "staging") == "staging" and not any(
        whole(e.get("pr")) == number and (e["event"] == "staged" or isinstance(e.get("ticket"), str)) for e in events)


def in_staging(events, merged_prs, slug, branches):
    """Is this design's code in the staging branch, not live and not taken out again? True or False.

    It's there when the ledger or GitHub shows any of its merges, whether or not `staged` was
    recorded. A `dropped` line alone doesn't take it out. merged_prs: pull requests merged into
    staging, as read_github's "into_staging" gives them, or None when GitHub wasn't read.
    """
    github = {pr["number"]: pr for pr in merged_prs or ()
              if pr.get("base", branches.staging) == branches.staging and pr["head_branch"] != branches.production}
    taken_out = {number for number, pr in github.items() if titled_take_out(pr, events, branches) == slug}
    taken_out |= {whole(e.get("pr")) for e in events if e["event"] == "dropped" and e.get("design") == slug
                  and takes_effect(e, events)
                  and not branches.is_feature(github.get(whole(e.get("pr")), {}).get("head_branch"))}
    first = clock = datetime.min.replace(tzinfo=timezone.utc)
    changes, mine, seen, releases = [], set(), set(), {}     # changes: (when, line, is it there now)
    for line, event in enumerate(events):
        clock = moment(event.get("ts")) or clock
        first = first if line else clock
        kind, number = event["event"], whole(event.get("pr"))
        if kind == "tickets_created" and event.get("design") == slug and isinstance(event.get("tickets"), list):
            mine |= {key.upper() for key in event["tickets"] if isinstance(key, str)}
        undone = record_release(event, releases)
        if kind == "released" and slug in shipped_designs(event):
            changes.append((clock, line, False))
        elif slug in undone and any(there for _, _, there in changes):
            changes.append((clock, line, True))
        elif kind == "dropped" and event.get("design") == slug and number in taken_out:
            changes.append((clock, line, False))
        elif event.get("design") == slug and number not in taken_out and not event.get("merge_back") and (
                kind == "staged" or kind == "merged" and event.get("into") in (branches.staging, "staging")):
            when = moment(github[number]["merged_at"]) if number in github else None
            changes.append((min(when or clock, clock), line, True))     # it can be recorded late, never early
            seen.add(number)
    owner = {whole(e.get("pr")): e["design"] for e in events
             if whole(e.get("pr")) and isinstance(e.get("design"), str) and e["event"] not in ("released", "dropped")}
    for number, pr in github.items():
        when, key = moment(pr["merged_at"]) or clock, find_ticket([pr["head_branch"]], mine, pr["title"])
        if number in taken_out:
            changes.append((when, len(events), False))
        elif number not in seen and when > first and not titled_take_out(pr, events, branches) and slug == (
                branch_design(branches, pr["head_branch"]) or owner.get(number) or (slug if key in mine else None)):
            changes.append((when, len(events), True))
    return max(changes, default=(None, None, False), key=lambda change: change[:2])[2]


def cancelled_tickets(events):
    """Tickets cancelled one by one or by the Architect. Creating one again brings it back."""
    tickets = set()
    for event in events:
        kind, ticket = event["event"], event.get("ticket")
        if kind == "ticket_cancelled" or (kind, event.get("call")) == ("architect_call", "drop"):
            tickets |= {ticket} if isinstance(ticket, str) else set()
        elif kind == "tickets_created" and isinstance(event.get("tickets"), list):
            tickets -= {key for key in event["tickets"] if isinstance(key, str)}
    return tickets


def ratings(events):
    """Ticket -> its rating (D-091). Only a new rating by the Architect can lower it."""
    found = {}
    for event in events:
        if event["event"] == "tickets_created" and isinstance(event.get("levels"), dict):
            found |= {key: level for key, level in event["levels"].items() if level in cc.RATINGS}
        elif event["event"] == "ticket_raised" and event.get("level") in cc.RATINGS and isinstance(event.get("ticket"), str):
            before = found.get(event["ticket"], "high")
            found[event["ticket"]] = max(before, event["level"], key=cc.RATINGS.index)
    return found


def worker_levels(events):
    """Ticket -> the level its newest worker was started for, as far as the ledger says."""
    return {e["ticket"]: e["level"] for e in events if e["event"] == "ticket_started" and isinstance(e.get("ticket"), str)
            and e.get("level") in cc.LEVELS}


def maybe_crew_state(line):
    """Was this damaged line a crew_state line, or could it have been? It can be cut off halfway through a word."""
    if '"crew_state' in line:
        return True
    kinds = KIND.findall(line)
    if kinds:
        return any("crew_state".startswith(kind) for kind in kinds)
    return not ABOUT_AN_IDEA.search(line)       # a crew_state line belongs to no idea


def crew_state(events):
    """working, wrapping_up or stopped, from the latest crew_state line. Without one the
    crew is working. None when the latest one can't be understood, or a repair moved
    out a damaged line that was one or could have been, which blocks work until the state is set again."""
    for event in reversed(events):
        if event["event"] == "ledger_repaired" and isinstance(event.get("lines"), list) \
                and any(maybe_crew_state(str(line)) for line in event["lines"]):
            return None
        if event["event"] == "crew_state":
            return event.get("state") if event.get("state") in cc.CREW_STATES else None
    return "working"


def incident_state(events):
    """Highest severity still open, or None. An odd one counts as the worst: releases stop, the Monitor can work."""
    still_open = {}
    for event in events:
        if event["event"] == "incident_opened":
            still_open[event.get("incident")] = event.get("severity")
        elif event["event"] == "incident_closed":
            still_open.pop(event.get("incident"), None)
    return min((s if s in cc.SEVERITIES else "P0" for s in still_open.values()), default=None)


def staging_state(github, events):
    sha, checks = github["staging_sha"], github["staging_checks"]
    if sha is None:
        return {"sha": None, "live_checks": None}
    for event in reversed(events or []):
        if event["event"] == "rolled_back" and event.get("env") == "staging":
            if full_sha(event.get("from")) == sha:      # undone by hand: it runs the older version
                sha, checks = full_sha(event.get("to")), None
            break
    said = None
    for event in events or []:
        if event["event"] == "live_checks" and event.get("env") == "staging" and sha \
                and full_sha(event.get("sha")) == sha:
            said = {"pass": "pass", "fail": "fail"}.get(event.get("result"))
    if "fail" in (checks, said):
        return {"sha": sha, "live_checks": "fail"}      # the pipeline and the Monitor must agree
    return {"sha": sha, "live_checks": checks or said}


def find_ticket(texts, known, title="", body=""):
    """The ticket a pull request or workspace belongs to."""
    match = BODY_KEY.search(body or "") or TITLE_KEY.match(title or "")
    if match:
        return match.group(1).upper()
    for text in texts:
        for key in known:
            if re.search(rf"(?<![A-Za-z0-9]){re.escape(key)}(?![A-Za-z0-9])", text or "", re.IGNORECASE):
                return key
    for text in texts:
        match = BRANCH_KEY.search(text or "")
        if match:
            return match.group(1).upper()
    return None


def branch_design(branches, *names):
    for name in names:
        for prefix in (branches.feature_prefix, branches.hotfix_prefix, "tweak/"):
            if name and name.startswith(prefix) and len(name) > len(prefix):
                return name[len(prefix):]
    return None


def assemble(profile, readings, now):
    """Turn raw readings into a snapshot. Pure. A reading that failed is None."""
    branches, problems = profile.branches, []
    github, events = readings["github"], readings["ledger"]
    planned, slugs = readings["plans"] or ({}, set())
    # An idea's main ticket only groups the others, so nothing here may take it for work.
    mains = set(Board(e for e in events or () if e["event"] == "tickets_created").mains)
    known = dict(planned)
    pr_ticket, pr_design = {}, {}
    owners, starts, dispatches = {}, {}, {}
    for event in events or []:
        ticket, number = event.get("ticket"), whole(event.get("pr"))
        design = event.get("design") if isinstance(event.get("design"), str) else None
        if event["event"] == "tickets_created" and isinstance(event.get("tickets"), list):
            known |= {key: known.get(key) or design for key in event["tickets"] if isinstance(key, str)}
        if isinstance(ticket, str) and ticket.strip():
            known[ticket] = known.get(ticket) or design
            if event["event"] == "ticket_started":
                starts[ticket] = event
                dispatch = event.get("dispatch")
                if isinstance(dispatch, str) and dispatch.strip():
                    dispatches.setdefault(dispatch, set()).add(ticket)
            if number:
                owners.setdefault(number, set()).add(ticket)
                if ticket not in mains:
                    pr_ticket[number] = ticket
        if number and design and event["event"] != "released":
            pr_design[number] = design

    known = {key: design for key, design in known.items() if key not in mains}

    workspaces = readings["workspaces"] or []
    linked, for_an_idea = {}, set()
    for workspace in workspaces:
        number, key = (workspace.get("linkedPR") or {}).get("number"), workspace.get("linkedLinearIssue")
        if number and isinstance(key, str) and workspace.get("repoId") == readings.get("repo_id"):
            if key in mains:
                for_an_idea.add(number)
            else:
                linked[number] = key

    designs = design_states(events or [])
    merged_prs = github["into_staging"] if github else None
    for slug, design in designs.items():        # a `dropped` line doesn't take the code out
        if design["cancelled"]:
            design["on_staging"] = in_staging(events, merged_prs, slug, branches)

    # A ticket with a recorded PR number cannot also claim a place by branch.
    numbered = set().union(*owners.values())

    # Pull requests
    prs, open_prs, open_tickets, attempts = [], 0, set(), {}
    for pr in (github or {}).get("prs", ()):
        base, head = pr["base"], pr["head_branch"]
        route = {base, head} == {branches.production, branches.staging}
        whole_feature = base == branches.staging and branches.is_feature(head)
        # The Release bot taking a cancelled feature back out of staging. Not builder work either.
        removed = take_out_of(pr, events or [], merged_prs, branches)
        ticket = None
        if not (route or whole_feature or removed):
            ticket = pr_ticket.get(pr["number"]) or linked.get(pr["number"]) \
                or find_ticket([head], known, pr["title"], pr.get("body"))
        ticket = None if ticket in mains else ticket
        if ticket:
            known.setdefault(ticket, None)
            before = attempts.get(ticket, 0)
            failed = pr["failed_versions"]
            attempts[ticket] = None if before is None or failed is None else before + failed
        if not pr["open"]:
            continue
        design = None if route else (removed or branch_design(branches, base, head) or pr_design.get(pr["number"])
                                     or known.get(ticket))
        if ticket and design and not known.get(ticket):
            known[ticket] = design
        if not (route or whole_feature or removed):
            open_prs += 1
        entry = {key: pr[key] for key in ("number", "title", "base", "base_sha", "head_branch", "head_sha", "checks",
                                     "checks_cover")}
        draw = drawn_for(events or [], pr["number"], pr["head_sha"])
        entry |= {"ticket": ticket, "design": design, "verdict": None, "verdict_sha": None, "tested_base_sha": None,
                  "takes_out": bool(removed), "listed_readers": draw.get("readers"), "drawn_readers": draw.get("drawn")}
        # Capacity uses only the ledger. A conflicting number cannot fall
        # back to a branch. Keep the ordinary review and merge lookup separate.
        if not (route or whole_feature or removed) and ":" not in (head or ""):
            keys = owners.get(pr["number"])
            if keys is None:
                keys = {key for key, start in starts.items() if head and start.get("branch") == head}
                if keys & numbered:
                    keys = set()
            if len(keys) == 1 and keys.isdisjoint(mains):
                entry["capacity_ticket"] = next(iter(keys))
                open_tickets.update(keys)
        for event in events or []:
            if whole(event.get("pr")) != pr["number"]:
                continue
            if event["event"] == "review_requested" and event.get("retest") is True \
                    and full_sha(event.get("head")) in (pr["head_sha"], None):
                entry["tested_base_sha"] = None     # the pass counts again once the retest is back
            late = entry["verdict"] and entry["verdict_sha"] == pr["head_sha"] \
                and full_sha(event.get("head")) not in (pr["head_sha"], None)
            if event["event"] == "verdict" and not late:    # one on an older version changes nothing now
                verdict = event.get("verdict") if event.get("verdict") in cc.VERDICTS else None
                entry["verdict"], entry["verdict_sha"] = verdict, full_sha(event.get("head"))
                if verdict is None or entry["verdict_sha"] is None:
                    problems.append(f"The latest verdict on pull request #{pr['number']} is badly written")
            if full_sha(event.get("head")) == pr["head_sha"] and (
                    event["event"] == "retested" or (event["event"], event.get("verdict")) == ("verdict", "PASS")):
                entry["tested_base_sha"] = full_sha(event.get("base_sha"))
        prs.append(entry)

    # Tickets
    tickets, cancelled = {}, cancelled_tickets(events or [])
    quick = {key for e in events or [] if e["event"] == "tickets_created" and e.get("quick_fix") is True
             and isinstance(e.get("tickets"), list) for key in e["tickets"] if isinstance(key, str)}
    rated, started_for = ratings(events or []), worker_levels(events or [])
    needs, history = seat_needs(events or []), coding_history(events or [])
    wrote = by_codex(events or [], profile)
    split_work = {e["ticket"] for e in events or [] if e["event"] == "ticket_started"
                  and e.get("provider") == "codex" and e.get("codex_without_xcode") is True
                  and isinstance(e.get("ticket"), str)}
    reviews = {pr["ticket"]: round_provider(events or [], pr["number"], pr["head_sha"]) for pr in prs if pr["ticket"]}
    own_readers = {pr["ticket"]: reader_provider(events or [], pr["number"], "head", pr["head_sha"])
                   for pr in prs if pr["ticket"]}
    for key in known:
        tickets[key] = {
            "review_rounds": None if events is None else rounds_used(events, key, profile),
            "ci_attempts": None if github is None else attempts.get(key, 0),
            "architect_call_recorded": any(e["event"] == "architect_call" and e.get("ticket") == key
                                           for e in events or []),
            "block_unanswered": unanswered_block(events or [], key),
            # A quick fix mends the live app, so it goes on when its design is cancelled.
            "cancelled": key in cancelled or key not in quick and designs.get(known[key], NEW_DESIGN)["cancelled"],
            "quick_fix": key in quick,
            "rating": rated.get(key),
            "worker_level": started_for.get(key),
            "design": known[key] or None,
            "needs_xcode": needs.get(key),
            "worker_provider": history[key][-1] if key in history else None,
            "coded_on_codex": key in split_work,
            "codex_wrote": key in wrote,
            "codex_checker": codex_checker(events, key) if key in split_work else None,
            "codex_writers": sorted(codex_writers(events, key)) if key in split_work else [],
            "review_provider": reviews.get(key),
            "reader_provider": own_readers.get(key),
            "reopened": key not in quick and bool(designs.get(known[key], NEW_DESIGN)["reopened"]),
        }

    # The crew
    state = None if events is None else crew_state(events)
    if events is not None and state is None:
        problems.append("The latest crew_state line in the ledger can't be read, so the Product Owner has to set it again")

    # Designs
    versions = {(pr["number"], pr["head_sha"]) for pr in prs}
    approved = {e.get("design") for e in events or [] if e["event"] == "hotfix_approved"
                and (whole(e.get("pr")), full_sha(e.get("head"))) in versions}
    for slug, design in designs.items():        # the owner approved one exact version
        design["hotfix_approved"] = design["hotfix_approved"] and slug in approved
    for slug in slugs | {d for d in known.values() if d} | {pr["design"] for pr in prs if pr["design"]}:
        designs.setdefault(slug, dict(NEW_DESIGN))
    if events is None:
        designs = {slug: dict.fromkeys(NEW_DESIGN) for slug in designs}
    elif github:
        recorded = {whole(e.get("pr")) for e in events if e["event"] == "staged"
                    or e["event"] == "dropped" and takes_effect(e, events)}
        merges = {whole(e.get("pr")): (line, e.get("design")) for line, e in enumerate(events)
                  if e["event"] == "merged" and e.get("into") == branches.staging}
        staged = {e.get("design"): line for line, e in enumerate(events) if e["event"] == "staged"}
        # One `staged` line covers everything of its idea that was merged and recorded before it.
        recorded |= {number for number, (line, slug) in merges.items() if line < staged.get(slug, -1)}
        since = [moment(e.get("ts")) for e in events if e["event"] == "released"][-1:] \
            or [moment(e.get("ts")) for e in events][:1]
        # Without the plans, the workspaces or the project's own among them, a feature behind it could go unseen.
        rules = {} if None in (readings["plans"], readings["workspaces"], readings.get("repo_id")) else \
            rules_merges(events, merged_prs, branches, known)
        for pr in github["into_staging"]:
            merged = moment(pr["merged_at"])
            if pr["number"] in recorded or pr["head_branch"] == branches.production \
                    or not since or (since[0] and merged and merged <= since[0]):
                continue
            slug = branch_design(branches, pr["head_branch"]) or pr_design.get(pr["number"]) \
                or known.get(find_ticket([pr["head_branch"]], known, pr["title"])) or f"#{pr['number']}"
            if designs.get(slug, NEW_DESIGN)["cancelled"] \
                    or designs.get(titled_take_out(pr, events, branches), NEW_DESIGN)["cancelled"]:
                continue        # already looked at, whatever the ledger says
            if pr["number"] in rules and pr["number"] not in linked.keys() | for_an_idea and not rules[pr["number"]] & slugs:
                continue        # only the crew's rules: nothing of the app is on staging
            designs.setdefault(slug, dict(NEW_DESIGN))["on_staging"] = None
            problems.append(f"Pull request #{pr['number']} went into {branches.staging}, but the ledger has no "
                            + ("`staged` line after it" if pr["number"] in merges else "`merged` and `staged` lines for it"))

    shipping = shipping_designs(events or [], branches.production)
    designs = {slug: design | {"shipping": None if events is None else slug in shipping}
               for slug, design in designs.items()}

    # Builders
    builders = None
    if readings["building"] is not None and github is not None:
        builders = 0
        # Only a unique, latest dispatch can connect a running builder to a
        # ticket. Use that same proof to avoid counting its open PR twice.
        by_workspace = {}
        for worker in readings.get("workers") or ():
            dispatch, place = worker.get("dispatchId"), worker_place(worker)
            keys = dispatches.get(dispatch, set())
            if place and len(keys) == 1:
                key = next(iter(keys))
                if starts[key].get("dispatch") == dispatch:
                    by_workspace.setdefault(place, set()).add(key)
        for workspace in readings["building"]:
            place = workspace.get("worktreeId")
            keys = by_workspace.get(place, set())
            key = next(iter(keys)) if len(keys) == 1 else None
            if key in open_tickets:
                continue
            builders += 1
            if key in tickets:
                tickets[key]["builder_workspace"] = place

    snapshot = {
        "taken_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "crew_state": state,
        "spend_usd": readings["spend"],
        "plan_usage_percent": readings["usage"] or {agent: None for agent in cc.AGENTS},
        "plan_usage_read_at": readings.get("usage_read_at") or {agent: None for agent in cc.AGENTS},
        "builders_without_pr": builders,
        "open_prs": None if github is None else open_prs,
        "staging": staging_state(github, events) if github else {"sha": None, "live_checks": None},
        "designs": designs, "tickets": tickets, "prs": prs,
    }
    if events is not None:
        snapshot["incident_open"] = incident_state(events)      # a missing key means unknown
    return snapshot, problems


def collect(profile, ledger, now=None):
    """Read every source at once and return the snapshot."""
    now = now or datetime.now(timezone.utc)     # before reading, so nothing is newer than it says
    ledger = Path(ledger).expanduser().resolve()
    project = ledger.parent.parent      # <project>/.crewcontrol/ledger.jsonl
    if not ledger.parent.is_dir():
        raise cc.PolicyError(f"There's no folder {ledger.parent}")
    jobs = {
        "spend": read_spend,
        "limits": lambda: orca("account", "list").get("rateLimits"),
        "workspaces": read_workspaces,
        "workers": running_workers,
        "github": lambda: read_github(profile.repository, profile.branches.staging),
        "ledger": lambda: read_ledger(ledger),
        "plans": lambda: read_plans(project),
    }
    readings, problems = {}, []
    with ThreadPoolExecutor(len(jobs)) as pool:
        waiting = {name: pool.submit(job) for name, job in jobs.items()}
        for name, job in waiting.items():
            try:
                readings[name] = job.result()
            except SourceError as error:
                readings[name] = None
                problems.append(str(error))
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
                readings[name] = None
                problems.append(f"The {name} reading couldn't be understood ({type(error).__name__})")

    readings["usage"] = readings["building"] = readings["repo_id"] = None
    if readings["limits"] is not None:
        # Judge its age now: Orca refreshes it while we wait.
        readings["usage"], readings["usage_read_at"], unknown = plan_usage(
            readings["limits"], datetime.now(timezone.utc), agents_of(profile))
        problems += unknown
    if readings["workspaces"] is not None:
        readings["repo_id"] = next((w.get("repoId") for w in readings["workspaces"] if w.get("isMainWorktree")
                                    and w.get("path") and Path(w["path"]).resolve() == project), None)
        if readings["workers"] is not None:
            try:
                readings["building"] = builder_workspaces(readings["workspaces"], readings["workers"], project,
                                                          profile.builders(), readings["ledger"])
            except SourceError as error:
                problems.append(str(error))
    snapshot, more = assemble(profile, readings, now)
    snapshot["project"] = profile.project
    snapshot["problems"] = list(dict.fromkeys(problems + more))
    cc.parse_snapshot(snapshot)     # never hand the policy something it can't read
    return snapshot


def save(snapshot, path):
    """Replace the file in one step, so a reader never sees half of it."""
    path = Path(path)
    text = json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n"
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(text)
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise


def describe(profile, snapshot):
    """The status in plain words, for the owner."""
    def share(value, limit):
        return f"unknown (limit {limit})" if value is None else f"{value} of {limit}"

    spent = snapshot["spend_usd"]
    crew = {"working": "working", "wrapping_up": "wrapping up, nothing new starts",
            "stopped": "stopped"}.get(snapshot["crew_state"], "unknown, so nothing starts or merges")
    lines = [
        f"{profile.project}{' (paused)' if profile.paused else ''}",
        f"Crew: {'stopped, paused in the profile' if profile.paused else crew}",
        f"Spent this month, whole computer: {'unknown' if spent is None else f'${Decimal(spent):,.2f}'}",
    ]
    for agent in cc.AGENTS:
        used, limit = snapshot["plan_usage_percent"].get(agent), profile.plan_usage_cap_percent.get(agent)
        if limit is None or agent not in agents_of(profile):
            continue
        full = " (limit reached)" if used is not None and used >= limit else ""
        lines.append(f"{cc.PROVIDER_NAMES[agent]} plan used: {'unknown' if used is None else f'{used}%'} of {limit}%{full}")
    lines.append(f"Being built, not submitted yet: {share(snapshot['builders_without_pr'], profile.max_builders)}")
    lines.append(f"Open changes: {share(snapshot['open_prs'], profile.max_open_prs)}")
    for pr in snapshot["prs"]:
        current = pr["verdict_sha"] and pr["verdict_sha"] == pr["head_sha"]
        review = {"PASS": "passed review", "FIX": "needs a fix", "BLOCK": "blocked in review"}.get(pr["verdict"])
        review = review if review and current else "waiting for review"
        if pr["verdict"] == "PASS" and current and pr["tested_base_sha"] != pr["base_sha"]:
            review = "passed review, needs a retest"
        checks = {"passing": "checks passing", "failing": "checks failing",
                  "pending": "checks running"}.get(pr["checks"], "no automated checks")
        lines.append(f"  #{pr['number']} {pr['title']}: {review}, {checks}")
    for slug, design in snapshot["designs"].items():
        if design["on_staging"]:
            state = "cancelled, to be taken out" if design["cancelled"] \
                else "undone, waiting for its fix" if design["undone"] \
                else "approved" if design["g3_approved"] \
                else "approved, the next part is still to come" if design["part_approved"] else "waiting for your thumbs-up"
            lines.append(f"On staging: {slug}, {state}")
    lines.append(f"Open incident: {(snapshot['incident_open'] or 'none') if 'incident_open' in snapshot else 'unknown'}")
    return "\n".join(lines + [f"Unknown: {problem}" for problem in snapshot["problems"]])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("profile")
    parser.add_argument("ledger")
    parser.add_argument("--out", help="where to write it (default: snapshot.json next to the ledger)")
    args = parser.parse_args(argv)
    try:
        profile = cc.load_profile(args.profile)
        snapshot = collect(profile, args.ledger)
        problem = None if profile.paused else projects.linear_problem(args.profile, profile)
        if problem:     # the policy then starts and merges nothing, except for an incident
            snapshot["crew_state"] = "stopped"
        save(snapshot, args.out or Path(args.ledger).expanduser().parent / "snapshot.json")
    except (cc.PolicyError, OSError) as error:
        print(f"snapshot.py: {error}", file=sys.stderr)
        return 2
    print(describe(profile, snapshot) + (f"\nNothing starts: {problem}" if problem else ""))
    return 1 if snapshot["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
