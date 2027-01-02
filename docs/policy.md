# Policy

For engineers and agents. You don't need this to use the crew.

`crewcontrol.py` answers three questions: may this start, may this merge, and may this be undone (always yes). This page has the commands and the exact rules. How the policy fits the flow is in [design.md](design.md#policy), and the readings it decides from are in [snapshot.md](snapshot.md).

## Try it

Use Python 3.11 or newer. No dependencies. From the repository root run

```sh
python3 crewcontrol.py models examples/profile.toml
python3 crewcontrol.py check examples/profile.toml build --ticket APP-101 \
  --snapshot examples/snapshot.example.json --now 2026-12-18T15:02:00Z
python3 crewcontrol.py merge examples/profile.toml --pr 57 \
  --snapshot examples/snapshot.example.json --now 2026-12-18T15:02:00Z
python3 crewcontrol.py merge examples/profile.toml --pr 59 \
  --snapshot examples/snapshot.example.json --now 2026-12-18T15:02:00Z
python3 crewcontrol.py rollback examples/profile.toml --env production
python3 -m unittest discover -s tests
```

`models` prints which agent, model and effort each role uses. `check` asks whether a crew worker may start, and `merge` asks whether a pull request may merge. Pull request 57 is a ticket going into its feature branch, and 59 is a release from `develop` into `main`. `rollback` confirms that undoing a copy of the app (`--env staging` or `production`) may go ahead, which it always may. All print plain-English reasons, or `{"eligible": ..., "reasons": [...]}` with `--json`. Exit codes: 0 allowed, 1 refused, 2 invalid input. `rollback` always exits 0.

The example profile is paused, so `check` and `merge` return 1 and `rollback` still returns 0. Readings come from a snapshot file (`--snapshot path`, or `-` for stdin), described in [docs/snapshot.md](snapshot.md). `check` and `merge` never fetch anything; `scripts/snapshot.py <profile> <ledger>` takes a live reading for them. A snapshot older than the profile's limit is refused, so the commands above pin the clock with `--now`. Leave `--now` off to judge against the current time. To experiment, copy the files into an ignored local directory, set `paused = false`, and edit the copies.

```sh
mkdir -p .local
cp examples/profile.toml .local/project.toml
cp examples/snapshot.example.json .local/snapshot.json
```

The v1 form `crewcontrol.py <profile> <crew> --spent ... --builders ... --prs ...` has been removed. Put those readings in a snapshot and use `check`.

## The rules

`crewcontrol.py` is the single decision function the Orca plugin will call. `parse_profile`, `parse_snapshot` and `evaluate(profile, snapshot, request, now)` are pure, so the same inputs always give the same answer. The rules follow [docs/design.md](design.md#policy).

- **Pause beats everything.** A paused profile refuses every start and merge, with that reason alone. The exceptions are undo and an open serious incident (below).
- **Crew state.** `crew_state` in the snapshot is `working`, `wrapping_up` or `stopped`. `scripts/crew_state.py` sets it, on the owner's word.
  - Stopped refuses every start and merge, with the same two exceptions as pause.
  - Wrapping up refuses new designs, plans, critics and releases. A build worker may start only for a ticket that already has an open pull request. Reviews, merges into a feature branch or staging, and approved quick fixes go on.
  - Unknown refuses, like any other missing reading.
- **Crew switches.** `design`, `plan`, `manage`, `build`, `review`, `release` and `monitor` can each be turned off. Builds also need review on. To drain a queue, turn build off and keep review on.
- **[Codex coding](codex.md).** With `codex_without_xcode = true` under `[models]`, only a current Architect mark of no selects Codex. Both providers count as builders. A provider change requires a fresh worker. Claude checks by default. With [D-102](codex.md) a fresh Claude reading at the cap can select independent Codex readers and judge for a whole ticket round. Their own plan cap still applies. With [`codex_readers_for_codex`](codex.md#codex-reads-what-it-coded-d-115) (default false) the readers of such a ticket run on Codex below Claude's cap too, and the judge on Claude. `review_started` has to be recorded first, and fixes it for the round (D-115).
- **[Readers drawn at random](codex.md#readers-drawn-at-random-d-108).** With `random_codex_readers` under `[models]` (default 0), a reader starts only when the draw for the pull request's current head is recorded and lists it, and `check … review --role reader_<subject>` needs `--ticket` or `--feature` to find it. A drawn reader gets the matching Codex model and Codex's plan limit. If Codex wrote any of the code, no draw is needed or used (D-108).
- **Plan limits.** A start is refused when plan usage for the agent the role runs on (`claude` or `codex`), is unknown or at its cap. Dollars spent are shown, but never block.
- **Incidents.** While a P0 or P1 incident is open, the Monitor, its watchers and the Release bot may start even when paused, stopped or past a plan limit, so watching and undoing are never blocked. Their crew switch and fresh readings still apply. `releases_paused` never blocks a start.
- **Fresh readings.** A snapshot older than `spend.stale_after_seconds`, or with no time, refuses every start and merge. The plan usage in it has a time of its own: over 11 minutes old at the moment of the decision, it refuses the start, whatever the age of the snapshot (D-096).
- **Capacity.** For build workers: `max_builders` counts builders without an open pull request, and `max_open_prs` counts open builder pull requests (tickets, tweaks, quick fixes; not staging, release or merge-back pull requests) plus those builders. A correction adds no place if the snapshot identifies its own running builder or open pull request. It may continue above either limit when both counts are known. Unclear matches get no credit (D-103). One quick fix may start beyond `max_builders`.
- **Computer load.** `max_heavy_runs` (default 2) isn't a decision here. `scripts/heavy_run.py` reads it and makes extra tests, full checks, app builds and simulator runs wait. Once the gate for tests is on, it also looks at how busy the computer is, and puts a builder off (D-100). It stops a run that tests in a simulator without `--exclusive`, or in two at once.
- **Code limits.** `[quality]` isn't a decision here either. `scripts/code_score.py` holds a change to it: `changed_lines_tested_percent` (default 80), `cyclomatic` (10), `cognitive` (15) and `copied_lines` (5). `coverage_reports` and `coverage_folders` say where tested lines are read, and which folders need them. Set both or neither.
- **Stalls.** `stall_minutes` (default 20) isn't a decision here either. `scripts/roll_call.py` reads it to tell when a step has stopped moving. Design and planning get 45 minutes and reviews 60.
- **Review rounds.** A build worker needs `--ticket`. It's refused once the ticket reaches `max_review_rounds` (default 2) or `max_ci_attempts` (default 3), or gets a `BLOCK` verdict, until the Architect records a call. After the call it gets one more round, then it needs the owner. With `step_up = true` under `[models]` (D-105) it gets three more rounds and three more check attempts, and a `BLOCK` after an earlier call needs a call of its own. A cancelled ticket never starts or merges, and one whose idea the owner is changing waits for the new plan's approval. A `FIX` found in a retest isn't a round. One that only failed the full check (`check_failed`) isn't either: its failed result on the pull request is a check attempt. Checks that a newer push cancelled aren't an attempt.
- **Changed ideas.** While an idea is reopened and its new plan isn't approved, no worker or release-role start on its tickets and no merge of it is allowed. The exceptions are the pull request that takes a cancelled idea out of staging, a quick fix to the live app and copying that fix back. An open serious incident lifts the refusal to start the Release bot.
- **Merges** follow the branches in `[branches]` (defaults `main`, `develop`, `feature/`, `hotfix/`):
  - Every reviewed merge below must also have been tested with the newest commit on its target branch. If other work has landed since, it's refused until a retest.
  - Into a feature branch: a `PASS` verdict on the current head and passing checks. Checks of only the side it changes are enough here (`checks_cover` in the snapshot).
  - Into staging or production, from anywhere: `checks_cover` is `"everything"`. `"part"` and unknown are refused.
  - Into staging (`develop`) from a feature or tweak: also a linked design and a free staging slot, meaning no other design is on staging. The slot is free once a release is merged into `main`, not at your thumbs-up. Your thumbs-up is enough when the app has no production copy or releases are paused, and `next_milestone` doesn't take it back, unless the feature was reopened, cancelled or undone since it went to staging (D-107). A merged update of only the crew's block list doesn't take the slot (D-099). From production (bringing a quick fix back): passing checks only.
  - Into production (`main`) from staging, a release: `merge.who_merges = "crew"`, releases not paused, no open P0 or P1 incident, your thumbs-up for every design on staging, staging's live checks passed on this exact commit, passing checks, and no cancelled feature or undone release still on staging.
  - Into production from `hotfix/…`, a quick fix: `PASS` on the current head, passing checks and your one-tap thumbs-up (unless `release.hotfix_needs_owner = false`).
  - Anything else is refused.
- **Undo is always allowed.** `rollback` says yes even when paused or stopped, or when the readings are stale or missing, so the plugin and the bots have one place to ask.

The optional `[linear]` section names the app's own Linear workspace and its team, where the tickets are shown. Both are required, and nothing starts while the workspace is missing or belongs to another app. Without the section, nothing is copied to Linear. What Linear shows never affects a decision.

Models are `"<agent> <model> <effort>"` per role, with defaults from the design doc, including `release`, `monitor` and `monitor_watcher`. The coding worker (`builder_worker`), the Reviewer's `judge` and its five `reader_…` roles depend on the ticket's level, so each has a line under `[models.low]`, `[models.medium]`, `[models.high]` and `[models.stuck]`. The level is the ticket's `rating`, one higher for each failed review and `stuck` once the Architect's call is recorded. A quick fix, a ticket without a rating and anything without a ticket is `high`. With `step_up = true` the coding worker follows the round instead: `low` until the Architect's look, then `medium`, `high` and `stuck`. The judge and the readers keep to the level. A profile where two neighbouring levels have the same `builder_worker` is then refused, because the team wouldn't step up. `check … --ticket <KEY>` prints the level and the model, and says when a fresh worker has to take over from the one that had the ticket. A profile that still has these roles directly under `[models]` is refused, with what to change. While the Xcode lock is on, a reader named in `[models.with_xcode_lock]` runs on the model given there, and `check` and `models` show that one. Model availability isn't checked. The preview can't reserve capacity across processes, stop workers or merge anything. The example profile is illustrative and doesn't change the project's live settings.
