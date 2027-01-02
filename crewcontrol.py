#!/usr/bin/env python3
"""CrewControl policy engine, v2.

Decides whether a crew worker may start, whether a pull request may merge, and
confirms that an undo (rollback) may always go ahead. Offline and
deterministic: it reads a profile (TOML) and a snapshot (JSON) and never calls
Orca, GitHub or Codeburn. scripts/snapshot.py takes the readings.
Python 3.11+, standard library only.

Library use (for the Orca plugin):
    profile = parse_profile(tomllib.load(...))      # or load_profile(path)
    snapshot = parse_snapshot(json.load(...))       # or load_snapshot(path)
    decision = evaluate(profile, snapshot, StartRequest("build", ticket="APP-1"), now)
    decision.eligible, decision.reasons
    # also MergeRequest(pr=57) and RollbackRequest("production")

Exit codes: 0 allowed, 1 refused, 2 invalid input. Rollback always exits 0.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

CREWS = ("design", "plan", "manage", "build", "review", "release", "monitor")
# How hard a ticket is (D-091). The Architect rates it with one of the first three. "stuck" is only for the extra round
# after the Architect's call. Everything without a rating counts as "high".
RATINGS = ("low", "medium", "high")
LEVELS = (*RATINGS, "stuck")
AGENTS = ("claude", "codex")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
MERGERS = ("crew", "owner")
VERDICTS = ("PASS", "FIX", "BLOCK")
CHECK_STATES = ("passing", "failing", "pending")
CHECKS_COVER = ("everything", "part")
# takeover/local_checks.py posts this status, and scripts/snapshot.py reads from its words what was run.
LOCAL_CHECKS = "crewcontrol/local-checks"
PASSED_EVERYTHING = "Passed everything"
LIVE_CHECK_STATES = ("pass", "fail", "pending")
SEVERITIES = ("P0", "P1", "P2", "P3")
SERIOUS = ("P0", "P1")
ENVIRONMENTS = ("staging", "production")
CREW_STATES = ("working", "wrapping_up", "stopped")

# Defaults from docs/design.md, "Models at a glance".
DEFAULT_MODELS = {
    "product_owner": "claude claude-opus-5-6 medium",
    "designer": "claude claude-opus-5-6 medium",
    "architect": "claude claude-opus-5-6 high",
    "architect_critic": "codex gpt-6.2-astra high",
    "project_manager": "claude sonnet medium",
    "builder": "claude sonnet medium",
    "reviewer": "claude claude-sonnet-5-6 medium",
    "release": "claude claude-opus-5-6 medium",
    "monitor": "claude sonnet medium",
    "monitor_watcher": "claude sonnet low",
}
WORKER = "builder_worker"
CODEX_WORKERS = {
    "low": "codex gpt-6.2-sol medium",
    "medium": "codex gpt-6.2-sol xhigh",
    "high": "codex gpt-6.3-astra high",
    "stuck": "codex gpt-6.3-astra high",
}
CODEX_CHECKERS = ("gpt-6.3-astra", "gpt-6.2-astra")
CLAUDE_READER = "claude claude-sonnet-5-6 high"
# The Reviewer's own workers: the judge gives the verdict (bots/reviewer/judge.md), and the read-only specialists each
# have a guide in bots/reviewer/readers/.
JUDGE = "judge"
READERS = ("reader_correctness", "reader_tests", "reader_maintainability", "reader_design", "reader_security")
SUBJECTS = tuple(role.removeprefix("reader_") for role in READERS)     # what the ledger calls them
# What a reader that is drawn runs on (D-108), by what Claude would use for it. Opus has one, whatever its effort.
CODEX_MATCHES = {
    "sonnet low": "codex gpt-6.2-sol medium",
    "sonnet medium": "codex gpt-6.2-sol high",
    "sonnet high": "codex gpt-6.2-sol xhigh",
    "opus": "codex gpt-6.3-astra high",
}
LEVEL_ROLES = (WORKER, JUDGE, *READERS)     # their model depends on the ticket's level
_HIGH = {
    WORKER: "claude claude-opus-5-6 medium",
    JUDGE: "claude claude-opus-5-6 high",
    "reader_correctness": "codex gpt-6.3-astra high",
    "reader_tests": "claude claude-sonnet-5-6 medium",
    "reader_maintainability": "claude claude-sonnet-5-6 low",
    "reader_design": "claude claude-sonnet-5-6 high",
    "reader_security": "claude claude-sonnet-5-6 high",
}
_MEDIUM = {
    WORKER: "claude claude-sonnet-5-6 high",
    JUDGE: "claude claude-opus-5-6 medium",
    "reader_correctness": "codex gpt-6.3-astra medium",
    "reader_tests": "claude claude-sonnet-5-6 low",
    "reader_maintainability": "claude claude-sonnet-5-6 low",
    "reader_design": "claude claude-sonnet-5-6 medium",
    "reader_security": "claude claude-sonnet-5-6 medium",
}
DEFAULT_LEVELS = {
    "low": _MEDIUM | {WORKER: "claude claude-sonnet-5-6 low", "reader_correctness": "claude claude-sonnet-5-6 medium"},
    "medium": _MEDIUM,
    "high": _HIGH,
    "stuck": _HIGH | {WORKER: "claude claude-opus-5-6 high"},
}

# There while the Xcode lock is on (xcode_turn/switch.py, D-084). A Codex outside the fence would keep the seat closed.
XCODE_LOCK = Path.home() / ".crewcontrol" / "xcode" / "on"


def on_a_mac():
    """Xcode, simulators and Apple's own calls are only there."""
    return sys.platform == "darwin"


def here():
    """What a message calls this computer."""
    return "this Mac" if on_a_mac() else "this computer"


# Which roles each crew can start. The first one is the default for `check`.
CREW_ROLES = {
    "design": ("designer",),
    "plan": ("architect", "architect_critic"),
    "manage": ("project_manager", "product_owner"),
    "build": (WORKER, "builder"),
    "review": ("reviewer", JUDGE, *READERS),
    "release": ("release",),
    "monitor": ("monitor", "monitor_watcher"),
}
# While the crew is wrapping up these crews start nothing. Neither does a build
# worker, unless its ticket already has an open pull request.
NEW_WORK_CREWS = ("design", "plan")
# During an open P0 or P1 incident these roles start even when the project is
# paused, the crew is stopped or a plan limit is reached: watching and undoing
# must never be blocked.
INCIDENT_ROLES = ("monitor", "monitor_watcher", "release")
CREW_NAMES = {
    "design": "Design work",
    "plan": "Planning",
    "manage": "Project management",
    "build": "Building",
    "review": "Reviewing",
    "release": "Releasing",
    "monitor": "Monitoring",
}
PROVIDER_NAMES = {"claude": "Claude", "codex": "Codex"}

DEFAULT_STALE_SECONDS = 300
# The plan usage figure alone may be this old when it decides, whatever the age of the snapshot it came in (D-096).
PLAN_USAGE_STALE_SECONDS = 11 * 60
DEFAULT_REVIEW_ROUNDS = 2
STEPS_AFTER_CALL = 3    # with step_up: a round each for medium, high and stuck (D-105)
DEFAULT_CI_ATTEMPTS = 3
DEFAULT_HEAVY_RUNS = 2
DEFAULT_STALL_MINUTES = 20
DEFAULT_BRANCHES = {"production": "main", "staging": "develop",
                    "feature_prefix": "feature/", "hotfix_prefix": "hotfix/"}
DEFAULT_RELEASE = {"releases_paused": False, "hotfix_needs_owner": True,
                   "watch_minutes": 30, "live_check_minutes": 15}
DEFAULT_QUALITY = {"changed_lines_tested_percent": 80, "cyclomatic": 10, "cognitive": 15, "copied_lines": 5}
DEFAULT_LINEAR_STATES = {"ready": "Todo", "building": "In Progress", "fixing": "In Progress",
                         "review": "In Review", "merged": "Done", "cancelled": "Canceled"}
CLOCK_SKEW_SECONDS = 60
SHA = re.compile(r"[0-9a-f]{40}([0-9a-f]{24})?")

PROFILE_KEYS = {
    "": {"project", "repository", "paused", "crews", "spend", "limits", "models", "merge",
         "branches", "release", "environments", "linear", "quality"},
    "crews": set(CREWS),
    "spend": {"plan_usage_cap_percent", "stale_after_seconds"},
    "limits": {"max_builders", "max_open_prs", "max_review_rounds", "max_ci_attempts",
               "max_heavy_runs", "stall_minutes"},
    "models": set(DEFAULT_MODELS) | {*LEVELS, "with_xcode_lock", "codex_without_xcode", "codex_review_at_cap", "step_up",
                                     "random_codex_readers", "codex_readers_for_codex"},
    "models.with_xcode_lock": set(READERS),
    **{f"models.{level}": set(LEVEL_ROLES) for level in LEVELS},
    "merge": {"who_merges"},
    "branches": set(DEFAULT_BRANCHES),
    "release": set(DEFAULT_RELEASE),
    "environments": set(ENVIRONMENTS),
    "environments.staging": {"url", "health_url"},
    "environments.production": {"url", "health_url"},
    "quality": set(DEFAULT_QUALITY) | {"coverage_reports", "coverage_folders"},
    "linear": {"team", "workspace", "states"},
    "linear.states": set(DEFAULT_LINEAR_STATES),
}


class PolicyError(ValueError):
    """Invalid profile, snapshot or request. The CLI exits with 2."""


# ---------------------------------------------------------------- profile


@dataclass(frozen=True)
class Model:
    agent: str
    name: str
    effort: str

    def __str__(self):
        return f"{self.agent} {self.name} {self.effort}"


@dataclass(frozen=True)
class Environment:
    url: str
    health_url: str | None = None


@dataclass(frozen=True)
class Branches:
    production: str = "main"
    staging: str = "develop"
    feature_prefix: str = "feature/"
    hotfix_prefix: str = "hotfix/"

    def is_feature(self, name):
        return _prefixed(name, self.feature_prefix)

    def is_hotfix(self, name):
        return _prefixed(name, self.hotfix_prefix)


def _prefixed(name, prefix):
    return bool(name) and name.startswith(prefix) and len(name) > len(prefix)


@dataclass(frozen=True)
class Linear:
    """Where the project's tickets are shown in Linear."""
    team: str
    workspace: str | None  # the id; None: whichever one Orca has selected
    states: dict  # step -> the team's name for it


@dataclass(frozen=True)
class Quality:
    """The limits scripts/code_score.py holds a change to. No decision here uses them."""
    changed_lines_tested_percent: int = 80
    cyclomatic: int = 10
    cognitive: int = 15
    copied_lines: int = 5
    coverage_reports: tuple = ()  # files the app's checks write, Cobertura XML or lcov
    coverage_folders: tuple = ()  # where the tested-lines limit holds


@dataclass(frozen=True)
class Profile:
    project: str
    paused: bool
    crews: dict
    plan_usage_cap_percent: dict  # provider -> Decimal
    stale_after_seconds: int
    max_builders: int
    max_open_prs: int
    max_review_rounds: int
    max_ci_attempts: int
    max_heavy_runs: int  # used by scripts/heavy_run.py, not by a decision here
    models: dict  # role -> Model
    levels: dict  # level -> role -> Model, for LEVEL_ROLES
    who_merges: str
    branches: Branches = field(default_factory=Branches)
    releases_paused: bool = False
    hotfix_needs_owner: bool = True
    watch_minutes: int = 30
    live_check_minutes: int = 15
    environments: dict = field(default_factory=dict)  # "staging"/"production" -> Environment
    repository: str | None = None
    stall_minutes: int = DEFAULT_STALL_MINUTES  # used by scripts/roll_call.py, not by a decision here
    quality: Quality = field(default_factory=Quality)
    linear: Linear | None = None  # None: tickets aren't shown in Linear
    codex_without_xcode: bool = False
    codex_review_at_cap: bool = False
    random_codex_readers: int = 0  # how many of a round's readers are drawn to run on Codex (D-108)
    codex_readers_for_codex: bool = False  # Codex reads the tickets it coded, and Claude judges them (D-115)
    drawn: dict = field(default_factory=dict)  # level -> reader -> its matching Codex Model (D-108, D-115)
    step_up: bool = False  # the easy team codes first, and the team steps up from the round after the Architect's look

    @property
    def rounds_after_call(self):
        """How often a ticket may still fail after the Architect's call, before the owner decides."""
        return STEPS_AFTER_CALL if self.step_up else 1

    @property
    def rounds(self):
        """The n in "round 1 of n". Without step_up the one round after the call isn't in it."""
        return self.max_review_rounds + (STEPS_AFTER_CALL if self.step_up else 0)

    def builders(self):
        return {self.levels[level][WORKER].agent for level in LEVELS} | ({"codex"} if self.codex_without_xcode else set())

    def model_for(self, role, level="high"):
        return self.levels[level][role] if role in LEVEL_ROLES else self.models[role]

    def model_table(self):
        table = dict(self.models)
        table |= {f"{level}.{role}": model for level, models in self.levels.items() for role, model in models.items()}
        if self.codex_without_xcode:
            table |= {f"{level}.without_xcode": parse_model(value, WORKER) for level, value in CODEX_WORKERS.items()}
        table |= {f"{level}.{role}.drawn": model for level, models in self.drawn.items() for role, model in models.items()}
        return table


def _table(data, name):
    if not isinstance(data, dict):
        raise PolicyError(f"[{name}] must be a section")
    unknown = sorted(set(data) - PROFILE_KEYS[name])
    if unknown:
        where = f" in [{name}]" if name else ""
        raise PolicyError(f"Unknown setting '{unknown[0]}'{where}")
    return data


def _text(value, where):
    if not isinstance(value, str) or not value.strip():
        raise PolicyError(f"{where} must be non-empty text")
    return value.strip()


def _switch(value, where):
    if type(value) is not bool:
        raise PolicyError(f"{where} must be true or false (no quotes)")
    return value


def _whole(value, where, minimum):
    if type(value) is not int or value < minimum:
        raise PolicyError(f"{where} must be a whole number of at least {minimum}")
    return value


def _percent(value, where):
    if type(value) not in (int, float) or not 0 <= value <= 100:
        raise PolicyError(f"{where} must be a number from 0 to 100")
    return Decimal(str(value))


def _money(value, where):
    try:
        amount = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        raise PolicyError(f"{where} must be a dollar amount like \"412.50\"") from None
    if not amount.is_finite() or amount < 0:
        raise PolicyError(f"{where} must be a dollar amount of zero or more")
    return amount


def _https(value, where):
    text = _text(value, where)
    if not text.startswith("https://") or len(text) == len("https://") or any(c.isspace() for c in text):
        raise PolicyError(f"{where} must be a web address starting with https://")
    return text


def _branch(value, where):
    text = _text(value, where)
    if any(c.isspace() for c in text):
        raise PolicyError(f"{where} must be a branch name without spaces")
    return text


def _paths(value, where):
    if not isinstance(value, list):
        raise PolicyError(f'{where} must be a list like ["server/coverage.xml"]')
    for path in value:
        _text(path, where)
        if path.startswith(("/", "~")) or ".." in path.split("/"):
            raise PolicyError(f"{where} must be paths inside the app's folder, not '{path}'")
    return tuple(path.strip().rstrip("/") for path in value)


def parse_quality(data):
    quality = _table(data, "quality")
    numbers = {key: _whole(quality.get(key, default), f"quality.{key}", 0 if key.endswith("percent") else 1)
               for key, default in DEFAULT_QUALITY.items()}
    if numbers["changed_lines_tested_percent"] > 100:
        raise PolicyError("quality.changed_lines_tested_percent must be a whole number from 0 to 100")
    paths = {key: _paths(quality.get(key, []), f"quality.{key}") for key in ("coverage_reports", "coverage_folders")}
    if bool(paths["coverage_reports"]) != bool(paths["coverage_folders"]):
        raise PolicyError("[quality] needs coverage_reports and coverage_folders together, or neither")
    return Quality(**numbers, **paths)


def parse_model(value, where):
    """Parse "<agent> <model> <effort>", for example "claude opus high"."""
    hint = f'{where} must look like "claude opus high" (agent, model, effort)'
    if not isinstance(value, str) or len(value.split()) != 3:
        raise PolicyError(hint)
    agent, name, effort = value.split()
    if agent not in AGENTS:
        raise PolicyError(f"{where}: agent must be one of {', '.join(AGENTS)}, not '{agent}'")
    if effort not in EFFORTS:
        raise PolicyError(f"{where}: effort must be one of {', '.join(EFFORTS)}, not '{effort}'")
    return Model(agent, name, effort)


def claude_check(role, level, stand_in=None):
    """Independent checks for Codex work, including after a change of provider."""
    if stand_in and stand_in.agent == "claude":
        return stand_in
    default = DEFAULT_LEVELS[level][role]
    return parse_model(default if default.startswith("claude ") else CLAUDE_READER, role)


def codex_match(model, where, setting="random_codex_readers"):
    """The Codex model that matches this reader's (D-108, D-115). One that is on Codex already keeps its model."""
    if model.agent == "codex":
        return model
    found = CODEX_MATCHES.get("opus" if "opus" in model.name else f"sonnet {model.effort}" if "sonnet" in model.name else None)
    if found is None:
        raise PolicyError(f"With {setting} {where} must be Sonnet with low, medium or high effort, or Opus: "
                          f"'{model}' has no matching Codex model")
    return parse_model(found, where)


def parse_profile(data, xcode_lock=False):
    """Validate a profile dict (from TOML) and return a Profile. Raises PolicyError.
    xcode_lock: the readers in [models.with_xcode_lock] stand in for those that run on Codex."""
    _table(data, "")
    for key in ("project", "paused", "crews", "spend", "limits"):
        if key not in data:
            raise PolicyError(f"Missing setting '{key}'")

    crews = _table(data["crews"], "crews")
    missing = [crew for crew in CREWS if crew not in crews]
    extra = sorted(set(crews) - set(CREWS))
    if missing or extra:
        raise PolicyError(f"[crews] must list exactly {', '.join(CREWS)}")
    crews = {crew: _switch(crews[crew], f"crews.{crew}") for crew in CREWS}

    models_in = data.get("models", {})
    if isinstance(models_in, dict) and "reviewer_second" in models_in:
        raise PolicyError("models.reviewer_second is now five readers: delete that line from [models]. To choose their "
                          f"models, set {', '.join(READERS)} for each level, as in examples/profile.toml")
    old = sorted(set(models_in) & {"builder_workers", *READERS}) if isinstance(models_in, dict) else ()
    if old:
        raise PolicyError(f"models.{old[0]} now depends on the ticket's level: take {', '.join(old)} out of [models], set "
                          "reviewer as in examples/profile.toml, and copy its sections [models.low] to [models.stuck]")
    models_in = _table(models_in, "models")
    models = {role: parse_model(models_in.get(role, default), f"models.{role}")
              for role, default in DEFAULT_MODELS.items()}
    levels = {}
    for level, defaults in DEFAULT_LEVELS.items():
        given = _table(models_in.get(level, {}), f"models.{level}")
        levels[level] = {role: parse_model(given.get(role, default), f"models.{level}.{role}")
                         for role, default in defaults.items()}
    draws = _whole(models_in.get("random_codex_readers", 0), "models.random_codex_readers", 0)
    # Before anything below puts a reader of Codex on Claude: one that is drawn keeps the model the profile names.
    reads_own = _switch(models_in.get("codex_readers_for_codex", False), "models.codex_readers_for_codex")
    setting = "random_codex_readers" if draws else "codex_readers_for_codex"
    drawn = {level: {role: codex_match(roles[role], f"models.{level}.{role}", setting) for role in READERS}
             for level, roles in levels.items()} if draws or reads_own else {}

    stand_ins = {role: parse_model(value, f"models.with_xcode_lock.{role}") for role, value in
                 _table(models_in.get("with_xcode_lock", {}), "models.with_xcode_lock").items()}
    split = _switch(models_in.get("codex_without_xcode", False), "models.codex_without_xcode")
    fallback = _switch(models_in.get("codex_review_at_cap", False), "models.codex_review_at_cap")
    step_up = _switch(models_in.get("step_up", False), "models.step_up")
    if step_up:
        for lower, higher in zip(LEVELS, LEVELS[1:]):
            if levels[lower][WORKER] == levels[higher][WORKER]:
                raise PolicyError(f"With step_up each team needs its own {WORKER}, but models.{lower} and models.{higher} "
                                  "have the same one. Take those lines out to use the standard ones")
    if fallback and not split:
        raise PolicyError("codex_review_at_cap needs codex_without_xcode")
    if reads_own and not split:
        raise PolicyError("codex_readers_for_codex needs codex_without_xcode")
    if split:
        if models["architect_critic"].agent == "codex":
            models["architect_critic"] = parse_model(CLAUDE_READER, "architect_critic")
        for role, model in models.items():
            if model.agent != "claude":
                raise PolicyError(f"models.{role} must use Claude with codex_without_xcode")
        for level, roles in levels.items():
            if roles[WORKER].agent != "claude":
                raise PolicyError(f"models.{level}.{WORKER} must use Claude for tickets that may need Xcode")
            for role in (*READERS, JUDGE):
                if roles[role].agent == "codex":
                    roles[role] = claude_check(role, level, stand_ins.get(role))

    if xcode_lock:      # it's only Codex that the lock keeps out
        levels = {level: {role: stand_ins.get(role, model) if model.agent == "codex" else model
                          for role, model in of_level.items()} for level, of_level in levels.items()}

    if isinstance(data["spend"], dict) and "monthly_cap_usd" in data["spend"]:
        raise PolicyError("The monthly dollar limit was dropped: delete monthly_cap_usd from [spend]")
    spend = _table(data["spend"], "spend")
    caps_in = spend.get("plan_usage_cap_percent")
    if caps_in is None:
        raise PolicyError("Missing setting 'plan_usage_cap_percent' in [spend]")
    if isinstance(caps_in, dict):
        unknown = sorted(set(caps_in) - set(AGENTS))
        if unknown:
            raise PolicyError(f"Unknown agent '{unknown[0]}' in [spend.plan_usage_cap_percent]")
        caps = {agent: _percent(v, f"spend.plan_usage_cap_percent.{agent}")
                for agent, v in caps_in.items()}
    else:
        caps = {agent: _percent(caps_in, "spend.plan_usage_cap_percent") for agent in AGENTS}
    for role, model in {**models, **{f"{level}.{role}": model for level, of_level in levels.items()
                                     for role, model in of_level.items()}}.items():
        if model.agent not in caps:
            raise PolicyError(f"spend.plan_usage_cap_percent needs a {model.agent} limit "
                              f"(models.{role} uses {model.agent})")

    if draws and "codex" not in caps:
        raise PolicyError("random_codex_readers needs a Codex plan limit in spend.plan_usage_cap_percent")
    if split and ("codex" not in caps or caps["codex"] > 80):
        raise PolicyError("codex_without_xcode needs a Codex plan limit of 80 percent or less")
    limits = _table(data["limits"], "limits")
    for key in ("max_builders", "max_open_prs"):
        if key not in limits:
            raise PolicyError(f"Missing setting '{key}' in [limits]")

    merge_in = data.get("merge", {})
    if isinstance(merge_in, dict) and "main_branch" in merge_in:
        raise PolicyError("merge.main_branch has moved: set production = \"...\" under [branches]")
    merge = _table(merge_in, "merge")
    who = merge.get("who_merges", "crew")
    if who == "project_manager":
        raise PolicyError('merge.who_merges "project_manager" is now called "crew"')
    if who not in MERGERS:
        raise PolicyError(f"merge.who_merges must be one of {', '.join(MERGERS)}")

    branches_in = _table(data.get("branches", {}), "branches")
    branches = Branches(**{key: _branch(branches_in.get(key, default), f"branches.{key}")
                           for key, default in DEFAULT_BRANCHES.items()})
    if branches.production == branches.staging:
        raise PolicyError("branches.production and branches.staging must be different branches")
    if branches.feature_prefix == branches.hotfix_prefix:
        raise PolicyError("branches.feature_prefix and branches.hotfix_prefix must be different")
    for key in ("production", "staging"):
        name = getattr(branches, key)
        if branches.is_feature(name) or branches.is_hotfix(name):
            raise PolicyError(f"branches.{key} can't start with the feature or hotfix prefix")

    release = _table(data.get("release", {}), "release")
    settings = {key: release.get(key, default) for key, default in DEFAULT_RELEASE.items()}
    for key in ("releases_paused", "hotfix_needs_owner"):
        _switch(settings[key], f"release.{key}")
    for key in ("watch_minutes", "live_check_minutes"):
        _whole(settings[key], f"release.{key}", 1)

    environments = {}
    for env, entry in _table(data.get("environments", {}), "environments").items():
        _table(entry, f"environments.{env}")
        if "url" not in entry:
            raise PolicyError(f"Missing setting 'url' in [environments.{env}]")
        health = entry.get("health_url")
        environments[env] = Environment(
            url=_https(entry["url"], f"environments.{env}.url"),
            health_url=None if health is None else _https(health, f"environments.{env}.health_url"))

    linear = None
    if "linear" in data:
        if isinstance(data["linear"], dict) and "project" in data["linear"]:
            raise PolicyError("Linear projects aren't used any more: each app has its own Linear workspace. In [linear], "
                              "delete project, and set team and workspace to what "
                              "`orca linear team list --workspace all --json` shows for this app")
        linear_in = _table(data["linear"], "linear")
        if "team" not in linear_in:
            raise PolicyError("Missing setting 'team' in [linear]")
        workspace = linear_in.get("workspace")
        states = _table(linear_in.get("states", {}), "linear.states")
        linear = Linear(
            team=_text(linear_in["team"], "linear.team"),
            workspace=None if workspace is None else _text(workspace, "linear.workspace"),
            states={step: _text(states.get(step, default), f"linear.states.{step}")
                    for step, default in DEFAULT_LINEAR_STATES.items()})

    repository = data.get("repository")
    return Profile(
        project=_text(data["project"], "project"),
        paused=_switch(data["paused"], "paused"),
        crews=crews,
        plan_usage_cap_percent=caps,
        stale_after_seconds=_whole(spend.get("stale_after_seconds", DEFAULT_STALE_SECONDS),
                                   "spend.stale_after_seconds", 1),
        max_builders=_whole(limits["max_builders"], "limits.max_builders", 1),
        max_open_prs=_whole(limits["max_open_prs"], "limits.max_open_prs", 1),
        max_review_rounds=_whole(limits.get("max_review_rounds", DEFAULT_REVIEW_ROUNDS),
                                 "limits.max_review_rounds", 1),
        max_ci_attempts=_whole(limits.get("max_ci_attempts", DEFAULT_CI_ATTEMPTS),
                               "limits.max_ci_attempts", 1),
        max_heavy_runs=_whole(limits.get("max_heavy_runs", DEFAULT_HEAVY_RUNS),
                              "limits.max_heavy_runs", 1),
        stall_minutes=_whole(limits.get("stall_minutes", DEFAULT_STALL_MINUTES),
                             "limits.stall_minutes", 1),
        quality=parse_quality(data.get("quality", {})),
        linear=linear,
        models=models,
        levels=levels,
        codex_without_xcode=split,
        codex_review_at_cap=fallback,
        random_codex_readers=draws,
        codex_readers_for_codex=reads_own,
        drawn=drawn,
        step_up=step_up,
        who_merges=who,
        branches=branches,
        environments=environments,
        **settings,
        repository=None if repository is None else _text(repository, "repository"),
    )


def load_profile(path, xcode_lock=None):
    """The profile, with the models that count now. xcode_lock: None looks whether the lock is on."""
    try:
        with open(path, "rb") as source:
            data = tomllib.load(source)
    except OSError as error:
        raise PolicyError(f"Can't read profile {path} ({error.strerror})") from None
    except UnicodeDecodeError:
        raise PolicyError("Profile isn't plain text (UTF-8)") from None
    except (ValueError, RecursionError) as error:       # also endless nesting
        raise PolicyError(f"Profile is not valid TOML ({error})") from None
    return parse_profile(data, XCODE_LOCK.exists() if xcode_lock is None else xcode_lock)


# ---------------------------------------------------------------- snapshot


@dataclass(frozen=True)
class Ticket:
    review_rounds: int | None        # rounds behind it: scripts/ledger.py, rounds_used
    ci_attempts: int | None
    architect_call_recorded: bool
    cancelled: bool = False
    quick_fix: bool = False  # fixes a serious incident in the live app
    reopened: bool = False   # its idea is changing, and the new plan isn't approved yet
    rating: str | None = None        # the Architect's, or what a review raised it to; None = not rated
    worker_level: str | None = None  # the level its newest worker was started for
    needs_xcode: bool | None = None
    worker_provider: str | None = None
    coded_on_codex: bool = False
    codex_wrote: bool = False        # some of its code, whatever setting chose that worker
    codex_checker: str | None = None
    codex_writers: tuple = ()        # the Codex models that wrote it, when codex_checker is known (D-115)
    review_provider: str | None = None
    reader_provider: str | None = None  # "codex": this round's readers run there, and the judge on review_provider (D-115)
    builder_workspace: str | None = None  # counted in builders_without_pr (D-103)
    design: str | None = None
    block_unanswered: bool = False   # its last verdict is a BLOCK, with no Architect's call after it


@dataclass(frozen=True)
class PullRequest:
    number: int
    base: str | None
    head_sha: str | None
    verdict: str | None
    verdict_sha: str | None
    checks: str | None
    ticket: str | None = None
    design: str | None = None
    head_branch: str | None = None
    base_sha: str | None = None         # newest commit on the target branch
    tested_base_sha: str | None = None  # target-branch commit it was last tested with
    capacity_ticket: str | None = None  # ledger proof for capacity only (D-103)
    takes_out: bool = False             # takes its design back out of staging
    listed_readers: tuple | None = None  # subjects its latest draw was made for
    drawn_readers: tuple | None = None  # subjects drawn to run on Codex for this head; None = no draw recorded (D-108)
    checks_cover: str | None = None     # "everything", or "part": only the side of the app it changes


@dataclass(frozen=True)
class Design:
    g3_approved: bool | None = None      # the owner's "Ship it"
    part_approved: bool | None = None    # what's on staging has that, and the next part is on its way. Only for the slot
    on_staging: bool | None = None       # merged into staging, not yet released
    hotfix_approved: bool | None = None  # the owner's one-tap thumbs-up for a quick fix
    cancelled: bool | None = None        # the owner cancelled it; only taking it out may still merge
    undone: bool | None = None           # its release was undone; it needs a fix on staging first
    shipping: bool | None = None         # its release is merged into production, not confirmed live yet
    reopened: bool | None = None         # the owner is changing it; it waits for a newly approved plan


@dataclass(frozen=True)
class Staging:
    sha: str | None = None          # commit staging is running
    live_checks: str | None = None  # "pass", "fail", "pending" for that commit


@dataclass(frozen=True)
class Snapshot:
    taken_at: datetime | None
    spend_usd: Decimal | None  # shown to the owner; no decision uses it
    plan_usage_percent: dict  # provider -> Decimal | None
    builders_without_pr: int | None
    open_prs: int | None
    tickets: dict = field(default_factory=dict)  # key -> Ticket
    prs: dict = field(default_factory=dict)  # number -> PullRequest
    designs: dict = field(default_factory=dict)  # slug -> Design
    staging: Staging = field(default_factory=Staging)
    incident_open: str | None = None  # highest open severity; None = none open, or unknown
    incident_known: bool = False      # False when the snapshot has no incident_open key
    crew_state: str | None = None     # one of CREW_STATES; None = unknown, which blocks
    plan_usage_read_at: dict = field(default_factory=dict)  # provider -> when Orca read that figure | None


def parse_time(value, where):
    """Parse an ISO 8601 timestamp that includes a time zone."""
    try:
        moment = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        raise PolicyError(f"{where} must be an ISO 8601 time like 2026-12-18T15:00:00Z") from None
    if moment.tzinfo is None:
        raise PolicyError(f"{where} must include a time zone, for example a trailing Z")
    return moment


def _maybe(obj, key, check, where):
    """Missing or null means unknown (None); anything else must pass check."""
    value = obj.get(key)
    return None if value is None else check(value, where)


def _number(value, where):
    if type(value) not in (int, float, Decimal):
        raise PolicyError(f"{where} must be a number of zero or more, or null")
    number = Decimal(str(value))  # str() keeps 12.5 from becoming 12.4999...
    if not number.is_finite() or number < 0:
        raise PolicyError(f"{where} must be a number of zero or more, or null")
    return number


def _choice(options):
    def check(value, where):
        if value not in options:
            raise PolicyError(f"{where} must be one of {', '.join(options)}, or null")
        return value
    return check


def _sha(value, where):
    if not isinstance(value, str) or not SHA.fullmatch(value.lower()):
        raise PolicyError(f"{where} must be a full commit SHA, or null")
    return value.lower()


def _subjects(value, where):
    if not isinstance(value, list) or not all(isinstance(one, str) and one in SUBJECTS for one in value):
        raise PolicyError(f"{where} must be a list of {', '.join(SUBJECTS)}")
    return tuple(value)


def _names(value, where):
    if not isinstance(value, list) or not all(isinstance(one, str) for one in value):
        raise PolicyError(f"{where} must be a list of names")
    return tuple(value)


def _object(value, where):
    if not isinstance(value, dict):
        raise PolicyError(f"{where} must be a JSON object")
    return value


def parse_snapshot(data):
    """Validate a snapshot dict (from JSON) and return a Snapshot. Raises PolicyError.

    Missing or null readings become None, which the policy treats as blocked.
    The one exception is incident_open, where null means no open incident and
    only a missing key means unknown.
    Wrongly typed values are invalid input. Unknown keys are ignored.
    """
    _object(data, "The snapshot")
    if "spend_usd" in data and isinstance(data["spend_usd"], str):
        spend = _money(data["spend_usd"], "spend_usd")
    else:
        spend = _maybe(data, "spend_usd", _number, "spend_usd")
    usage = _object(data.get("plan_usage_percent") or {}, "plan_usage_percent")
    usage = {agent: _maybe(usage, agent, _number, f"plan_usage_percent.{agent}") for agent in AGENTS}
    read_at = _object(data.get("plan_usage_read_at") or {}, "plan_usage_read_at")
    read_at = {agent: _maybe(read_at, agent, parse_time, f"plan_usage_read_at.{agent}") for agent in AGENTS}

    tickets = {}
    for key, entry in _object(data.get("tickets") or {}, "tickets").items():
        where = f"tickets.{key}"
        _object(entry, where)
        tickets[key] = Ticket(
            review_rounds=_maybe(entry, "review_rounds", lambda v, w: _whole(v, w, 0), f"{where}.review_rounds"),
            ci_attempts=_maybe(entry, "ci_attempts", lambda v, w: _whole(v, w, 0), f"{where}.ci_attempts"),
            architect_call_recorded=bool(_maybe(entry, "architect_call_recorded", _switch,
                                                f"{where}.architect_call_recorded")),
            cancelled=bool(_maybe(entry, "cancelled", _switch, f"{where}.cancelled")),
            quick_fix=bool(_maybe(entry, "quick_fix", _switch, f"{where}.quick_fix")),
            reopened=bool(_maybe(entry, "reopened", _switch, f"{where}.reopened")),
            rating=_maybe(entry, "rating", _choice(RATINGS), f"{where}.rating"),
            design=_maybe(entry, "design", _text, f"{where}.design"),
            block_unanswered=bool(_maybe(entry, "block_unanswered", _switch, f"{where}.block_unanswered")),
            needs_xcode=_maybe(entry, "needs_xcode", _switch, f"{where}.needs_xcode"),
            worker_provider=_maybe(entry, "worker_provider", _choice(AGENTS), f"{where}.worker_provider"),
            coded_on_codex=bool(_maybe(entry, "coded_on_codex", _switch, f"{where}.coded_on_codex")),
            codex_wrote=bool(_maybe(entry, "codex_wrote", _switch, f"{where}.codex_wrote")),
            codex_checker=_maybe(entry, "codex_checker", _choice(CODEX_CHECKERS), f"{where}.codex_checker"),
            codex_writers=_maybe(entry, "codex_writers", _names, f"{where}.codex_writers") or (),
            review_provider=_maybe(entry, "review_provider", _choice(AGENTS), f"{where}.review_provider"),
            reader_provider=_maybe(entry, "reader_provider", _choice(("codex",)), f"{where}.reader_provider"),
            builder_workspace=_maybe(entry, "builder_workspace", _text, f"{where}.builder_workspace"),
            worker_level=_maybe(entry, "worker_level", _choice(LEVELS), f"{where}.worker_level"),
        )

    prs = {}
    pr_list = data.get("prs") or []
    if not isinstance(pr_list, list):
        raise PolicyError("prs must be a JSON list")
    for index, entry in enumerate(pr_list):
        where = f"prs[{index}]"
        _object(entry, where)
        number = _whole(entry.get("number"), f"{where}.number", 1)
        if number in prs:
            raise PolicyError(f"Pull request #{number} appears twice in prs")
        prs[number] = PullRequest(
            number=number,
            base=_maybe(entry, "base", _text, f"{where}.base"),
            head_sha=_maybe(entry, "head_sha", _sha, f"{where}.head_sha"),
            verdict=_maybe(entry, "verdict", _choice(VERDICTS), f"{where}.verdict"),
            verdict_sha=_maybe(entry, "verdict_sha", _sha, f"{where}.verdict_sha"),
            checks=_maybe(entry, "checks", _choice(CHECK_STATES), f"{where}.checks"),
            ticket=_maybe(entry, "ticket", _text, f"{where}.ticket"),
            design=_maybe(entry, "design", _text, f"{where}.design"),
            head_branch=_maybe(entry, "head_branch", _text, f"{where}.head_branch"),
            base_sha=_maybe(entry, "base_sha", _sha, f"{where}.base_sha"),
            tested_base_sha=_maybe(entry, "tested_base_sha", _sha, f"{where}.tested_base_sha"),
            capacity_ticket=_maybe(entry, "capacity_ticket", _text, f"{where}.capacity_ticket"),
            takes_out=bool(_maybe(entry, "takes_out", _switch, f"{where}.takes_out")),
            listed_readers=_maybe(entry, "listed_readers", _subjects, f"{where}.listed_readers"),
            drawn_readers=_maybe(entry, "drawn_readers", _subjects, f"{where}.drawn_readers"),
            checks_cover=_maybe(entry, "checks_cover", _choice(CHECKS_COVER), f"{where}.checks_cover"),
        )

    designs = {}
    for slug, entry in _object(data.get("designs") or {}, "designs").items():
        _object(entry, f"designs.{slug}")
        designs[slug] = Design(**{key: _maybe(entry, key, _switch, f"designs.{slug}.{key}")
                                  for key in ("g3_approved", "part_approved", "on_staging", "hotfix_approved", "cancelled",
                                              "undone", "shipping", "reopened")})

    staging = data.get("staging")
    staging = {} if staging is None else _object(staging, "staging")
    staging = Staging(sha=_maybe(staging, "sha", _sha, "staging.sha"),
                      live_checks=_maybe(staging, "live_checks", _choice(LIVE_CHECK_STATES),
                                         "staging.live_checks"))

    return Snapshot(
        taken_at=_maybe(data, "taken_at", parse_time, "taken_at"),
        spend_usd=spend,
        plan_usage_percent=usage,
        plan_usage_read_at=read_at,
        builders_without_pr=_maybe(data, "builders_without_pr", lambda v, w: _whole(v, w, 0),
                                   "builders_without_pr"),
        open_prs=_maybe(data, "open_prs", lambda v, w: _whole(v, w, 0), "open_prs"),
        tickets=tickets,
        prs=prs,
        designs=designs,
        staging=staging,
        # Here null has a meaning: no open incident. Only a missing key is unknown.
        incident_open=_maybe(data, "incident_open", _choice(SEVERITIES), "incident_open"),
        incident_known="incident_open" in data,
        crew_state=_maybe(data, "crew_state", _choice(CREW_STATES), "crew_state"),
    )


def load_snapshot(path):
    """Read a snapshot from a file path, or from stdin when path is "-"."""
    try:
        if str(path) == "-":
            text = sys.stdin.read()
        else:
            text = Path(path).read_text(encoding="utf-8")
        data = json.loads(text, parse_float=Decimal)
    except OSError as error:
        raise PolicyError(f"Can't read snapshot {path} ({error.strerror})") from None
    except (ValueError, RecursionError) as error:       # also bytes that aren't UTF-8, and endless nesting
        raise PolicyError(f"Snapshot is not valid JSON ({error})") from None
    return parse_snapshot(data)


# ---------------------------------------------------------------- decisions


@dataclass(frozen=True)
class StartRequest:
    crew: str
    role: str | None = None  # defaults to the crew's main role
    ticket: str | None = None
    feature: str | None = None
    opening_review: bool = False  # only while recording review_started under the ledger lock


@dataclass(frozen=True)
class MergeRequest:
    pr: int


@dataclass(frozen=True)
class RollbackRequest:
    env: str  # "staging" or "production"


@dataclass(frozen=True)
class Decision:
    eligible: bool
    reasons: tuple
    details: dict = field(default_factory=dict)

    def to_dict(self):
        return {"eligible": self.eligible, "reasons": list(self.reasons), **self.details}


PAUSED = "Paused by the owner"
STOPPED = "The crew is stopped. Nothing starts or merges until the owner starts it up again"
STATE_UNKNOWN = "Whether the crew is working, wrapping up or stopped is unknown"


def _halted(snapshot):
    """The reason nothing at all may start or merge, or None."""
    return {"stopped": STOPPED, None: STATE_UNKNOWN}.get(snapshot.crew_state)


def _percent_text(value):
    return f"{value.normalize():f}%"


def _duration(seconds):
    seconds = int(seconds)
    for unit, size in (("day", 86400), ("hour", 3600), ("minute", 60)):
        if seconds >= size:
            count = seconds // size
            return f"{count} {unit}{'s' if count != 1 else ''}"
    return f"{seconds} second{'s' if seconds != 1 else ''}"


def staleness(profile, snapshot, now):
    """Return a reason if the snapshot is missing a time, too old or from the future."""
    if snapshot.taken_at is None:
        return "The latest status reading has no time on it, so it can't be trusted"
    age = (now - snapshot.taken_at).total_seconds()
    if age < -CLOCK_SKEW_SECONDS:
        return "The latest status reading is dated in the future, so it can't be trusted"
    if age > profile.stale_after_seconds:
        return (f"The latest status reading is {_duration(age)} old "
                f"(limit {_duration(profile.stale_after_seconds)}), so it's out of date")
    return None


def _plan_usage_late(read_at, now):
    """Why this figure is too old to decide with, or None. Its own age counts, not the snapshot's."""
    if read_at is None:
        return "has no time on it, so it can't be trusted"
    age = (now - read_at).total_seconds()
    if age < -CLOCK_SKEW_SECONDS:
        return "is dated in the future, so it can't be trusted"
    if age > PLAN_USAGE_STALE_SECONDS:
        return f"is {_duration(age)} old (limit {_duration(PLAN_USAGE_STALE_SECONDS)}), so it's out of date"
    return None


def _plan_reasons(profile, snapshot, agent, now, *, enforce_cap=True):
    reasons = []
    used, limit = snapshot.plan_usage_percent.get(agent), profile.plan_usage_cap_percent[agent]
    name = PROVIDER_NAMES[agent]
    if used is None:
        reasons.append(f"{name} plan usage is unknown")
    elif late := _plan_usage_late(snapshot.plan_usage_read_at.get(agent), now):
        reasons.append(f"{name} plan usage {late}")
    elif enforce_cap and used >= limit:
        reasons.append(f"{name} plan usage ({_percent_text(used)}) has reached its limit "
                       f"({_percent_text(limit)})")
    return reasons


def _capacity_reasons(profile, snapshot, key):
    """One quick fix may start beyond both limits: the live app can't wait for ordinary work."""
    reasons = []
    builders, prs = snapshot.builders_without_pr, snapshot.open_prs
    ticket = snapshot.tickets.get(key)
    quick_fix = bool(ticket and ticket.quick_fix)
    confirmed = sum(pr.capacity_ticket == key for pr in snapshot.prs.values()) if key else 0
    if quick_fix and confirmed:
        return []  # D-053 keeps its existing emergency exception

    # D-103. A correction adds no open work, even after an emergency start.
    # Builders with an open PR are already outside the builder count.
    if builders is not None and prs is not None:
        if prs and confirmed == 1:
            return []
        if builders and ticket and ticket.builder_workspace:
            return []
    if builders is None:
        reasons.append("The number of builders at work is unknown")
    elif builders >= profile.max_builders + quick_fix:
        reasons.append(f"All builder slots are in use ({builders} of {profile.max_builders})")
    if prs is None:
        reasons.append("The number of finished pieces waiting for review or merge is unknown")
    elif not quick_fix and builders is not None and prs + builders >= profile.max_open_prs:
        reasons.append(f"Too much work is waiting for review or merge ({prs} waiting plus "
                       f"{builders} being built, limit {profile.max_open_prs})")
    return reasons


def _round_reasons(profile, snapshot, key):
    ticket = snapshot.tickets.get(key)
    if ticket is None:
        return [f"There's no record of ticket {key} in the latest status reading"]
    if ticket.cancelled:
        return [f"Ticket {key} was cancelled"]
    reasons = []
    called = ticket.architect_call_recorded
    for used, limit, what in ((ticket.review_rounds, profile.max_review_rounds, "review rounds"),
                              (ticket.ci_attempts, profile.max_ci_attempts, "automated check attempts")):
        if used is None:
            reasons.append(f"The number of {what} for ticket {key} is unknown")
        elif called and used >= limit + profile.rounds_after_call:
            reasons.append(f"Ticket {key} still isn't passing after the Architect's decision "
                           f"({used} {what}), so it needs the owner")
        elif not called and used >= limit:
            reasons.append(f"Ticket {key} has used all {limit} {what}, "
                           "so it's waiting for the Architect's decision")
    blocked = any(pr.ticket == key and pr.verdict == "BLOCK" for pr in snapshot.prs.values())
    if blocked and (not called or profile.step_up and ticket.block_unanswered and not reasons):
        reasons.append(f"The reviewer found a design-level problem with ticket {key}, "
                       "so it's waiting for the Architect's decision")
    return reasons


def resolve_role(request):
    roles = CREW_ROLES.get(request.crew)
    if roles is None:
        raise PolicyError(f"Unknown crew '{request.crew}'. Choose from {', '.join(CREWS)}")
    role = request.role or roles[0]
    if role not in roles:
        raise PolicyError(f"The {request.crew} crew can start {', '.join(roles)}, not '{role}'")
    return role


def _rating(ticket):
    return "high" if ticket is None or ticket.quick_fix or ticket.rating is None else ticket.rating


def level_of(ticket):
    """The level a ticket is on now (D-091): one up for each failed review, and "stuck" after the Architect's call.
    Whatever has no ticket, such as a finished feature, is high."""
    if ticket and ticket.architect_call_recorded:
        return "stuck"
    return RATINGS[min(RATINGS.index(_rating(ticket)) + (ticket.review_rounds or 0 if ticket else 0), len(RATINGS) - 1)]


def worker_level_of(profile, ticket):
    """The team that codes a ticket now. With step_up (D-105) its own level doesn't matter: the easy team until the
    Architect's look, then one team up each round. The review keeps to level_of."""
    if not profile.step_up:
        return level_of(ticket)
    step = (ticket.review_rounds or 0 if ticket else 0) - profile.max_review_rounds + 1
    return LEVELS[min(max(step, 0), len(LEVELS) - 1)]


def _serious_incident(snapshot, stale):
    """The open P0 or P1 severity, if a fresh snapshot reports one."""
    if stale is None and snapshot.incident_open in SERIOUS:
        return snapshot.incident_open
    return None


def _draw(snapshot, request, subject):
    """(the subjects drawn for the version under review, why nobody can tell). Only the record counts (D-108)."""
    if not request.ticket and not request.feature:
        return (), ["Say what is reviewed, so that its draw can be found: add --ticket <KEY>, or --feature <slug>"]
    found = [pr for pr in snapshot.prs.values() if (pr.ticket == request.ticket if request.ticket else
                                                    pr.ticket is None and pr.design == request.feature)]
    if len(found) != 1:
        return (), [f"The latest status reading has {len(found) or 'no'} open pull requests for this, so its draw can't be found"]
    if found[0].drawn_readers is None:
        return (), ["No draw of the readers is recorded for this version. Record readers_drawn, and take a fresh snapshot "
                    "before starting any of them"]
    if subject not in (found[0].listed_readers or ()):
        return (), [f"The recorded draw doesn't list {subject}. Record readers_drawn again with every reader of this review, "
                    "and take a fresh snapshot. What was drawn stays"]
    return found[0].drawn_readers, []


def _own_reader(profile, ticket, role, level):
    """The Codex reader of a ticket that Codex coded (D-115): the matching model, unless that one wrote some of it or
    isn't known, as after switching off. Then the independent model of D-102."""
    model = profile.drawn.get(level, {}).get(role)
    if model and ticket.codex_writers and model.name not in ticket.codex_writers:
        return model
    return Model("codex", ticket.codex_checker, "high" if level in ("high", "stuck") else "medium")


CHANGING = "is on hold: the owner is changing the idea, and the new plan isn't approved yet"


def evaluate_start(profile, snapshot, request, now):
    """May this worker start? Pure: same inputs, same answer."""
    role = resolve_role(request)
    ticket = snapshot.tickets.get(request.ticket)
    level = worker_level_of(profile, ticket) if role == WORKER else level_of(ticket)
    model = profile.model_for(role, level)
    if role == WORKER and profile.codex_without_xcode and ticket and ticket.needs_xcode is False:
        model = parse_model(CODEX_WORKERS[level], WORKER)
    reviewed = ()
    if role in (*READERS, JUDGE):
        # A whole feature can contain earlier Codex work even after the switch is undone.
        reviewed = (ticket,) if ticket else snapshot.tickets.values()
        if not request.ticket and request.feature:
            # Missing or unrecognised feature: keep the conservative answer.
            group = [t for t in reviewed if t.design == request.feature]
            if group:
                reviewed = group + [t for t in reviewed if t.design is None]
        if model.agent == "codex" and any(t.coded_on_codex for t in reviewed):
            model = claude_check(role, level)
    review_errors = []
    if role in (*READERS, JUDGE) and ticket and not request.feature:
        # D-102. The first reader and the judge must see the same provider, even after a restart. The one exception is
        # recorded too: with reader_provider the readers are on Codex and the judge on Claude (D-115).
        pinned = ticket.review_provider
        independent = (profile.codex_without_xcode and ticket.coded_on_codex and ticket.worker_provider == "codex"
                       and ticket.needs_xcode is False and ticket.codex_checker is not None)
        choosing = profile.codex_review_at_cap and pinned is None and independent
        if pinned == "codex" and not independent:
            review_errors = ["The Codex review can no longer continue safely. Stop this round"]
        elif choosing and not request.opening_review:
            review_errors = ["Record review_started for this head and take a fresh snapshot before starting workers"]
        elif pinned == "codex" or choosing:
            used = snapshot.plan_usage_percent.get("claude")
            if used is None or _plan_usage_late(snapshot.plan_usage_read_at.get("claude"), now):
                review_errors = _plan_reasons(profile, snapshot, "claude", now)
            elif pinned == "codex" or used >= profile.plan_usage_cap_percent["claude"]:
                effort = "high" if role == JUDGE or level in ("high", "stuck") else "medium"
                model = Model("codex", ticket.codex_checker, effort)
        if role in READERS and pinned != "codex" and not review_errors:
            if pinned and ticket.reader_provider == "codex":
                if independent:
                    model = _own_reader(profile, ticket, role, level)
                else:
                    review_errors = ["This round's readers run on Codex, and that can no longer continue safely. "
                                     "The judge reads this subject"]
            elif pinned is None and independent and (profile.codex_readers_for_codex or ticket.reader_provider == "codex"):
                review_errors = ["Record review_started for this head and take a fresh snapshot before starting workers"]
    if role in READERS and profile.random_codex_readers and not review_errors \
            and not any(t.coded_on_codex or t.codex_wrote for t in reviewed):     # D-102 only reviews what Codex wrote
        subject = role.removeprefix("reader_")
        drawn, review_errors = _draw(snapshot, request, subject)
        if subject in drawn:
            model = profile.drawn[level][role]
    details = {"project": profile.project, "crew": request.crew, "role": role, "model": str(model)}
    if role in (*READERS, JUDGE) and ticket and model.agent == "codex" and ticket.coded_on_codex:
        details.update(fresh_worker=True, note="Start a fresh Codex reader. The judge stays on Claude"
                       if ticket.reader_provider == "codex" and ticket.review_provider == "claude" else
                       "Start a fresh Codex worker. The Claude Reviewer runs the full check and posts")
    if role in LEVEL_ROLES:
        details["level"] = level
    if profile.step_up and role in LEVEL_ROLES and ticket and ticket.review_rounds is not None \
            and ticket.review_rounds < profile.rounds:
        details["round"] = f"{ticket.review_rounds + 1} of {profile.rounds}"
    if role == WORKER and ticket and level != (ticket.worker_level or (LEVELS[0] if profile.step_up else _rating(ticket))):
        details["fresh_worker"] = True
        details["note"] = (f"The {level} team codes it now" if profile.step_up else f"It moved up to {level}") + \
            ": start a fresh worker, not the one that had it"
    if role == WORKER and ticket and model.agent != (ticket.worker_provider or "claude") and (
            ticket.worker_provider or profile.codex_without_xcode and ticket.worker_level):
        details["fresh_worker"] = True
        details["note"] = f"The provider changed. Stop the old worker and start a fresh {PROVIDER_NAMES[model.agent]} worker"
    if request.ticket:
        details["ticket"] = request.ticket

    stale = staleness(profile, snapshot, now)
    # Watching and undoing an incident must never be blocked by a pause, a stop or plan limits.
    incident = _serious_incident(snapshot, stale) if role in INCIDENT_ROLES else None
    if incident:
        details["incident"] = incident
        details["note"] = (f"Open {incident} incident: a pause, a stopped crew and plan limits "
                           "don't apply to watching or undoing")
    if profile.paused and not incident:
        return Decision(False, (PAUSED,), details)

    reasons = []
    if not profile.crews[request.crew]:
        reasons.append(f"{CREW_NAMES[request.crew]} is switched off")
    if request.crew == "build" and not profile.crews["review"]:
        reasons.append("Building can't start while reviewing is switched off")
    if stale:
        return Decision(False, (*reasons, stale), details)
    halted = None if incident else _halted(snapshot)
    if halted:
        return Decision(False, (halted,), details)

    wrapping_up = snapshot.crew_state == "wrapping_up"
    if wrapping_up and request.crew in NEW_WORK_CREWS:
        reasons.append("The crew is wrapping up, so nothing new starts")
    if not incident:
        reasons += review_errors or _plan_reasons(profile, snapshot, model.agent, now)
    if ticket and ticket.reopened and role in (WORKER, "release") and not incident:
        reasons.append(f"Ticket {request.ticket} {CHANGING}")
    if role in LEVEL_ROLES and role != WORKER and request.ticket and ticket is None:
        reasons.append(f"There's no record of ticket {request.ticket} in the latest status reading")
    if role == WORKER:
        fixing = request.ticket and any(pr.ticket == request.ticket for pr in snapshot.prs.values())
        if wrapping_up and not fixing:
            reasons.append("The crew is wrapping up, so only a ticket with an open pull request may continue")
        if request.ticket:
            reasons += _round_reasons(profile, snapshot, request.ticket)
        else:       # its rules can't be checked
            reasons.append("Say which ticket this worker is for: add --ticket <KEY>")
        reasons += _capacity_reasons(profile, snapshot, request.ticket)
    return Decision(not reasons, tuple(reasons), details)


def _review_reasons(pr, whole=True):
    """A PASS verdict on the current head, tested with the latest target branch, and passing checks."""
    reasons = []
    if pr.verdict != "PASS":
        latest = f" (latest verdict: {pr.verdict})" if pr.verdict else ""
        reasons.append(f"This change hasn't passed review{latest}")
    elif pr.head_sha is None or pr.verdict_sha != pr.head_sha:
        reasons.append("Review passed an earlier version of this change; "
                       "the latest version hasn't been reviewed")
    if pr.base_sha is None or pr.tested_base_sha is None:
        reasons.append("It's unknown whether this was tested together with the latest finished work")
    elif pr.base_sha != pr.tested_base_sha:
        reasons.append("Other work has landed since this was tested; "
                       "it needs testing again with the latest version")
    return reasons + _checks_reasons(pr, whole)


def _checks_reasons(pr, whole=True):
    """whole: only a check of the whole app counts. A ticket going into its feature branch needs less (D-079)."""
    if pr.checks != "passing":
        return [f"Automated checks aren't passing ({pr.checks or 'unknown'})"]
    if whole and pr.checks_cover != "everything":
        return ["Only one side of the app was checked, and this merge needs a check of everything"
                if pr.checks_cover == "part" else
                "It's unknown whether the checks covered the whole app, and this merge needs that"]
    return []


def _from(pr):
    return f"'{pr.head_branch}'" if pr.head_branch else "an unknown branch"


def frees_slot_early(profile):
    """Without releases to wait for, the owner's final thumbs-up frees the staging slot."""
    return profile.releases_paused or "production" not in profile.environments


def _staging_slot_reasons(profile, snapshot, pr, staging):
    """One design at a time is on staging, until its release is merged into production.
    Otherwise the approved one couldn't be released without the next one's thumbs-up."""
    if pr.design is None:
        return ["This change isn't linked to a design, so the staging slot can't be checked"]
    waiting, approved, leaving, undone, unknown = [], [], [], [], []
    for slug, design in sorted(snapshot.designs.items()):
        if slug == pr.design:
            continue
        if design.on_staging is None:
            unknown.append(slug)
        elif design.on_staging and design.cancelled:
            leaving.append(slug)
        elif design.on_staging and design.undone:
            undone.append(slug)
        elif design.on_staging and design.g3_approved is not True and design.part_approved is not True:
            waiting.append(slug)
        elif design.on_staging and not design.shipping and not frees_slot_early(profile):
            approved.append(slug)
    already_there = snapshot.designs.get(pr.design, Design()).on_staging is True
    reasons = []
    if waiting:
        reasons.append(f"Another feature is waiting on {staging} for your thumbs-up "
                       f"({', '.join(waiting)})")
    if leaving:
        reasons.append(f"A cancelled feature has to be taken out of {staging} first ({', '.join(leaving)})")
    # Work already there beside one of these can't wait for it, or the two would block each other.
    if approved and not already_there:
        reasons.append(f"An approved feature is on {staging} until its release is merged into "
                       f"{profile.branches.production} ({', '.join(approved)})")
    if undone and not already_there:
        reasons.append(f"A feature whose release was undone is on {staging}, waiting for its fix "
                       f"({', '.join(undone)})")
    if unknown:
        reasons.append(f"It's unknown whether these designs are on {staging}, so the staging "
                       f"slot can't be checked ({', '.join(unknown)})")
    return reasons


def _release_reasons(profile, snapshot, pr):
    """Staging into production: the Release bot ships what the owner approved."""
    production, staging = profile.branches.production, profile.branches.staging
    reasons = []
    if profile.who_merges == "owner":
        reasons.append(f"The owner merges releases into {production} personally (set in the profile)")
    if profile.releases_paused:
        reasons.append("Releases are paused by the owner (set in the profile)")
    if snapshot.crew_state == "wrapping_up":
        reasons.append("The crew is wrapping up, and a release needs the crew to stay and watch it "
                       f"for {profile.watch_minutes} minutes")
    if not snapshot.incident_known:
        reasons.append("Whether there's an open incident is unknown")
    elif snapshot.incident_open in SERIOUS:
        reasons.append(f"There's an open serious incident ({snapshot.incident_open}); "
                       "only a quick fix can ship")
    for slug, design in sorted(snapshot.designs.items()):
        if design.on_staging is None:
            reasons.append(f"It's unknown whether the {slug} design is on {staging}")
        elif design.on_staging and design.cancelled:
            reasons.append(f"The {slug} design was cancelled and has to be taken out of {staging} first")
        elif design.on_staging and design.undone:
            reasons.append(f"The {slug} design's release was undone, so its fix has to be on {staging} first")
        elif design.on_staging and design.g3_approved is not True:
            reasons.append(f"The owner hasn't given the final thumbs-up (\"Ship it\") "
                           f"for the {slug} design, which is on {staging}")
    live = snapshot.staging
    if pr.head_sha is None or live.sha != pr.head_sha:
        where = "staging's version is unknown" if live.sha is None else "staging runs a different version"
        reasons.append(f"Staging's live checks haven't passed on this exact version yet ({where})")
    elif live.live_checks != "pass":
        state = {"fail": "they failed", "pending": "they're still running"}.get(
            live.live_checks, "their result is unknown")
        reasons.append(f"Staging's live checks haven't passed on this exact version yet ({state})")
    return reasons + _checks_reasons(pr)


def _hotfix_reasons(profile, snapshot, pr):
    """A quick fix straight into production, outside the normal release."""
    reasons = _review_reasons(pr)
    if profile.hotfix_needs_owner:
        if pr.design is None:
            reasons.append("This quick fix isn't linked to a design, so there's no thumbs-up to check")
        elif snapshot.designs.get(pr.design, Design()).hotfix_approved is not True:
            reasons.append(f"The owner hasn't given the one-tap thumbs-up for the {pr.design} quick fix")
    return reasons


def evaluate_merge(profile, snapshot, request, now):
    """May this pull request merge? Pure. Follows the branch flow in docs/design.md."""
    pr = snapshot.prs.get(request.pr)
    details = {"project": profile.project, "pr": request.pr}
    if pr is not None:
        details["base"] = pr.base
        details["head_branch"] = pr.head_branch
    if profile.paused:
        return Decision(False, (PAUSED,), details)
    stale = staleness(profile, snapshot, now)
    if stale:
        return Decision(False, (stale,), details)
    halted = _halted(snapshot)
    if halted:
        return Decision(False, (halted,), details)
    if pr is None:
        return Decision(False, (f"There's no record of pull request #{request.pr} "
                                "in the latest status reading",), details)

    branches = profile.branches
    production, staging = branches.production, branches.staging
    design = snapshot.designs.get(pr.design, Design())
    # Taking a feature back out of staging frees the slot, so it never waits for it.
    takes_out = pr.takes_out and pr.base == staging and design.on_staging is True and design.cancelled is True
    ticket = snapshot.tickets.get(pr.ticket)
    # The live app's quick fix, and bringing it back into staging, go on when the design is cancelled.
    quick_fix = pr.base == production and branches.is_hotfix(pr.head_branch) and ticket and ticket.quick_fix
    brings_back = pr.base == staging and pr.head_branch == production
    if design.cancelled and not (takes_out or quick_fix or brings_back):
        return Decision(False, (f"The {pr.design} design was cancelled",), details)
    if ticket and ticket.cancelled:
        return Decision(False, (f"Ticket {pr.ticket} was cancelled",), details)
    if (design.reopened or ticket and ticket.reopened) and not (takes_out or quick_fix or brings_back):
        changing = f"The {pr.design} design" if design.reopened else f"Ticket {pr.ticket}"
        return Decision(False, (f"{changing} {CHANGING}",), details)
    if branches.is_feature(pr.base):
        reasons = _review_reasons(pr, whole=False)
    elif pr.base == staging:
        if pr.head_branch == production:
            reasons = _checks_reasons(pr)  # bringing a quick fix back after it shipped
        elif pr.head_branch is None:
            reasons = [f"The branch this change comes from is unknown, so it can't go into {staging}"]
        elif pr.head_branch == staging or branches.is_hotfix(pr.head_branch):
            reasons = [f"Merges into {staging} may come from a feature branch, a tweak or "
                       f"{production}; this one comes from {_from(pr)}"]
        else:
            reasons = _review_reasons(pr)
            if not takes_out:
                reasons += _staging_slot_reasons(profile, snapshot, pr, staging)
    elif pr.base == production:
        if pr.head_branch == staging:
            reasons = _release_reasons(profile, snapshot, pr)
        elif branches.is_hotfix(pr.head_branch):
            reasons = _hotfix_reasons(profile, snapshot, pr)
        else:
            reasons = [f"Only a release from {staging} or a quick fix from "
                       f"{branches.hotfix_prefix}… can go into {production}; "
                       f"this one comes from {_from(pr)}"]
    else:
        target = f"'{pr.base}'" if pr.base else "an unknown branch"
        reasons = [f"Merges may only go into a feature branch, {staging} or {production}; "
                   f"this one targets {target}"]
    return Decision(not reasons, tuple(reasons), details)


UNDO = "Undo is always allowed"
NO_READING = "There's no status reading; undo goes ahead anyway"


def evaluate_rollback(profile, snapshot, request, now):
    """Undo is always allowed, even when paused or stopped, or the readings are stale or missing.

    Pure. profile and snapshot may be None when they couldn't be read. The
    reasons carry context only; the decision is always eligible.
    """
    if request.env not in ENVIRONMENTS:
        raise PolicyError(f"Environment must be one of {', '.join(ENVIRONMENTS)}")
    details = {"env": request.env}
    notes = [UNDO]
    if profile is not None:
        details["project"] = profile.project
        env = profile.environments.get(request.env)
        if env is not None:
            details["url"] = env.url
        if profile.paused:
            notes.append("The project is paused; undo goes ahead anyway")
        if profile.releases_paused:
            notes.append("Releases are paused; undo goes ahead anyway")
    if snapshot is None:
        notes.append(NO_READING)
    else:
        stale = staleness(profile, snapshot, now) if profile is not None else None
        if stale:
            notes.append(f"{stale}; undo goes ahead anyway")
        if snapshot.crew_state == "stopped":
            notes.append("The crew is stopped; undo goes ahead anyway")
        if snapshot.incident_open:
            notes.append(f"Open incident: {snapshot.incident_open}")
    return Decision(True, tuple(notes), details)


def evaluate(profile, snapshot, request, now=None):
    """Single decision function. now defaults to the current time (UTC)."""
    now = now or datetime.now(timezone.utc)
    if isinstance(request, StartRequest):
        return evaluate_start(profile, snapshot, request, now)
    if isinstance(request, MergeRequest):
        return evaluate_merge(profile, snapshot, request, now)
    if isinstance(request, RollbackRequest):
        return evaluate_rollback(profile, snapshot, request, now)
    raise PolicyError(f"Unknown request {request!r}")


# ---------------------------------------------------------------- command line

COMMANDS = ("check", "merge", "rollback", "models")


def build_parser():
    parser = argparse.ArgumentParser(prog="crewcontrol.py", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True,
                                metavar="{check,merge,rollback,models}")

    output = argparse.ArgumentParser(add_help=False)
    output.add_argument("--json", action="store_true", help="print machine-readable JSON")
    reading = argparse.ArgumentParser(add_help=False)
    reading.add_argument("--snapshot", required=True, help="snapshot JSON file, or - for stdin")
    reading.add_argument("--now", help="ISO 8601 time to judge staleness against (default: now)")

    check = sub.add_parser("check", parents=[reading, output], help="may this worker start?")
    check.add_argument("profile")
    check.add_argument("crew", choices=CREWS)
    check.add_argument("--role", help="role to start (default: the crew's main role)")
    scope = check.add_mutually_exclusive_group()
    scope.add_argument("--feature", help="slug for a whole feature review, to include its coding history")
    scope.add_argument("--ticket", help="ticket key; it gives the level. A build worker needs one, and so does the "
                                        "judge or a reader on a ticket")

    merge = sub.add_parser("merge", parents=[reading, output], help="may this pull request merge?")
    merge.add_argument("profile")
    merge.add_argument("--pr", type=int, required=True, help="pull request number")

    rollback = sub.add_parser("rollback", parents=[output],
                              help="may this copy of the app be undone? (always yes)")
    rollback.add_argument("profile")
    rollback.add_argument("--env", required=True, choices=ENVIRONMENTS, help="which copy to undo")
    rollback.add_argument("--snapshot", help="snapshot JSON file, or - for stdin (optional)")
    rollback.add_argument("--now", help="ISO 8601 time to judge staleness against (default: now)")

    models = sub.add_parser("models", parents=[output], help="print the role to model table")
    models.add_argument("profile")
    return parser


def _print_decision(decision, headline, always_list=False):
    print(f"{'Allowed' if decision.eligible else 'Refused'}: {headline}")
    lines = decision.reasons if always_list or not decision.eligible else ()
    if decision.eligible and "note" in decision.details:
        lines = (decision.details["note"], *lines)
    for line in lines:
        print(f"  - {line}")


def _run_rollback(args):
    """Undo never fails: unreadable inputs become notes, never refusals."""
    problems, profile, snapshot = [], None, None
    try:
        profile = load_profile(args.profile)
    except PolicyError as error:
        problems.append(f"The profile couldn't be read ({error}); undo goes ahead anyway")
    if args.snapshot:
        try:
            snapshot = load_snapshot(args.snapshot)
        except PolicyError as error:
            problems.append(f"The status reading couldn't be read ({error}); undo goes ahead anyway")
    try:
        now = parse_time(args.now, "--now") if args.now else datetime.now(timezone.utc)
    except PolicyError:
        now = datetime.now(timezone.utc)
    decision = evaluate(profile, snapshot, RollbackRequest(args.env), now)
    unread = args.snapshot and snapshot is None  # already explained in problems
    notes = [note for note in decision.reasons[1:] if not (unread and note == NO_READING)]
    decision = Decision(True, (UNDO, *problems, *notes), decision.details)
    if args.json:
        print(json.dumps(decision.to_dict(), indent=2))
    else:
        name = f"{profile.project} " if profile else ""
        url = f" ({decision.details['url']})" if "url" in decision.details else ""
        _print_decision(decision, f"{name}undo on {args.env}{url}", always_list=True)
    return 0


def _run(args):
    if args.command == "rollback":
        return _run_rollback(args)
    profile = load_profile(args.profile)
    if args.command == "models":
        table = profile.model_table()
        if args.json:
            print(json.dumps({role: str(model) for role, model in table.items()}, indent=2))
        else:
            width = max(map(len, table))
            print(f"{'Role':<{width}}  {'Agent':<6}  {'Model':<18}  Effort")
            for role, model in table.items():
                print(f"{role:<{width}}  {model.agent:<6}  {model.name:<18}  {model.effort}")
        return 0

    now = parse_time(args.now, "--now") if args.now else datetime.now(timezone.utc)
    snapshot = load_snapshot(args.snapshot)
    if args.command == "check":
        request = StartRequest(args.crew, args.role, args.ticket, args.feature)
        decision = evaluate(profile, snapshot, request, now)
        d = decision.details
        level = f", {d['level']}" if "level" in d else ""
        level += f", round {d['round']}" if "round" in d else ""
        ticket = f" for {d['ticket']}" if "ticket" in d else ""
        headline = f"{profile.project} {args.crew} crew, {d['role']}{level}{ticket} ({d['model']})"
    else:
        decision = evaluate(profile, snapshot, MergeRequest(args.pr), now)
        d = decision.details
        source = f" from {d['head_branch']}" if d.get("head_branch") else ""
        into = f" into {d['base']}" if d.get("base") else ""
        headline = f"{profile.project} pull request #{args.pr}{source}{into}"
    if args.json:
        print(json.dumps(decision.to_dict(), indent=2))
    else:
        _print_decision(decision, headline)
    return 0 if decision.eligible else 1


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv and argv[0] not in COMMANDS and not argv[0].startswith("-"):
        print("crewcontrol.py: the v1 form '<profile> <crew> --spent ...' was removed. Use\n"
              "  crewcontrol.py check <profile> <crew> --snapshot <file>\n"
              "See docs/snapshot.md.", file=sys.stderr)
        return 2
    args = build_parser().parse_args(argv)
    try:
        return _run(args)
    except PolicyError as error:
        if args.json:
            print(json.dumps({"eligible": False, "reasons": [], "error": str(error)}, indent=2))
        print(f"crewcontrol.py: invalid input: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
