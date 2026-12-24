# CrewControl

An AI software team for an owner who isn't a software engineer, built on [Orca](https://github.com/stablyai/orca). You talk to one bot, the Product Owner. It gets a Designer to draw up your idea and an Architect to plan it. A Project Manager runs the work, Builders code and Reviewers check. You usually give two thumbs-ups: the design and the finished result. If the computer stops at any moment, the crew picks up from its last save point. It takes on new projects only, for now.

## Set it up

You need a Mac, [Orca](https://orca.dev), Claude Code with a paid Claude plan, and a GitHub account.

1. In Orca, add this repository as a project with **Clone from URL**. Updates need its GitHub address, so a loose copy of the folder isn't enough.
2. Start a chat in it and say: **"Set up the crew."**

The agent does the work and gives you one step at a time. [SETUP.md](SETUP.md) has every step, what to expect, and the honest limits.

## Where things are

| Path | What |
|---|---|
| [SETUP.md](SETUP.md) | For you: from a blank Mac to a running crew. Also updating, moving and removing it. |
| [docs/crew.md](docs/crew.md) | The crew on one page: who does what, and who talks to whom |
| [AGENTS.md](AGENTS.md) | For an AI agent that opens this repository |
| `setup` | Shows what's done and what's next. `./setup --yes` also gives the crew's bots their instructions, and leaves your own bots alone. |
| [crew.toml](crew.toml) | The list of bots the scripts read |
| [docs/design.md](docs/design.md) | The design: how the flow works. Source of truth. |
| [docs/design.html](docs/design.html) | The same design as a picture |
| [docs/decisions.md](docs/decisions.md) | Every decision, why, and how to change the flow |
| [docs/ideas.md](docs/ideas.md) | Ideas for changing the flow, not yet decided |
| [docs/runbook.md](docs/runbook.md) | Setting up an app, the tests, the phases, day-to-day use, and moving the crew |
| [docs/snapshot.md](docs/snapshot.md) | The readings the policy decides from |
| `bots/<bot>/SOUL.md` | The eight bots' instructions. `./setup --yes` puts them into Orca. |
| `templates/` | Project facts, design doc, plan, plan brief, ticket, verdict and the cards you see |
| `crewcontrol.py` | Policy: may this start, may this merge, undo is always allowed |
| `scripts/snapshot.py` | Reads what the crew is doing, spending and waiting on, without using AI |
| `scripts/setup_crew.py` | The checks behind `./setup` |
| `scripts/install_bots.py` | Proposes the bots to Orca, and installs their souls and the block list |
| `scripts/idea.py` | Which Product Owner chat an idea belongs to, and where every idea stands |
| `scripts/ledger.py` | Records each step in the project's ledger, and copies it to Linear |
| `scripts/roll_call.py` | Where every idea and ticket was last saved, who has it, and what has stalled, without using AI |
| `scripts/crew_state.py` | Whether the crew is working, wrapping up or stopped |
| `scripts/save_docs.py` | Saves a design and its plan to GitHub |
| `scripts/new_project.py` | Sets up the local side of a new project, and prints what's left to do. `publish` puts the empty project on GitHub. |
| `scripts/share_copy.py` | Makes a clean copy to give to someone else, without the private files and the history. Puts nothing online. |
| `scripts/heavy_run.py` | Shared queue, so full test runs don't overload the computer |
| `scripts/review_waiting.py` | Checks for missed reviews without using AI |
| `examples/` | Example profile and snapshot |
| [CHANGELOG.md](CHANGELOG.md) | What changed, when |

## Try the policy

This is for engineers and agents. You don't need it to use the crew. Use Python 3.11 or newer. No dependencies. From the repository root run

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

The example profile is paused, so `check` and `merge` return 1 and `rollback` still returns 0. Readings come from a snapshot file (`--snapshot path`, or `-` for stdin), described in [docs/snapshot.md](docs/snapshot.md). `check` and `merge` never fetch anything; `scripts/snapshot.py <profile> <ledger>` takes a live reading for them. A snapshot older than the profile's limit is refused, so the commands above pin the clock with `--now`. Leave `--now` off to judge against the current time. To experiment, copy the files into an ignored local directory, set `paused = false`, and edit the copies.

```sh
mkdir -p .local
cp examples/profile.toml .local/project.toml
cp examples/snapshot.example.json .local/snapshot.json
```

The v1 form `crewcontrol.py <profile> <crew> --spent ... --builders ... --prs ...` has been removed. Put those readings in a snapshot and use `check`.

## Policy

`crewcontrol.py` is the single decision function the Orca plugin will call. `parse_profile`, `parse_snapshot` and `evaluate(profile, snapshot, request, now)` are pure, so the same inputs always give the same answer. The rules follow [docs/design.md](docs/design.md#policy).

- **Pause beats everything.** A paused profile refuses every start and merge, with that reason alone. The exceptions are undo and an open serious incident (below).
- **Crew state.** `crew_state` in the snapshot is `working`, `wrapping_up` or `stopped`. `scripts/crew_state.py` sets it, on the owner's word.
  - Stopped refuses every start and merge, with the same two exceptions as pause.
  - Wrapping up refuses new designs, plans, critics and releases. A build worker may start only for a ticket that already has an open pull request. Reviews, merges into a feature branch or staging, and approved quick fixes go on.
  - Unknown refuses, like any other missing reading.
- **Crew switches.** `design`, `plan`, `manage`, `build`, `review`, `release` and `monitor` can each be turned off. Builds also need review on. To drain a queue, turn build off and keep review on.
- **Plan limits.** A start is refused when plan usage for the agent the role runs on (`claude` or `codex`), is unknown or at its cap. Dollars spent are shown, but never block.
- **Incidents.** While a P0 or P1 incident is open, the Monitor, its watchers and the Release bot may start even when paused, stopped or past a plan limit, so watching and undoing are never blocked. Their crew switch and fresh readings still apply. `releases_paused` never blocks a start.
- **Fresh readings.** A snapshot older than `spend.stale_after_seconds`, or with no time, refuses every start and merge.
- **Capacity.** For build workers: `max_builders` counts builders without an open pull request, and `max_open_prs` counts open builder pull requests (tickets, tweaks, quick fixes; not staging, release or merge-back pull requests) plus those builders. A fix round on a ticket that already has an open pull request doesn't count against capacity. One quick fix may start beyond `max_builders`.
- **Computer load.** `max_heavy_runs` (default 2) isn't a decision here. `scripts/heavy_run.py` reads it and makes extra full test runs wait.
- **Stalls.** `stall_minutes` (default 20) isn't a decision here either. `scripts/roll_call.py` reads it to tell when a step has stopped moving. Design and planning get 45 minutes and reviews 60.
- **Review rounds.** With `--ticket`, a build worker is refused once the ticket reaches `max_review_rounds` (default 2) or `max_ci_attempts` (default 3), or gets a `BLOCK` verdict, until the Architect records a call. After the call it gets one more round, then it needs the owner. A cancelled ticket never starts or merges.
- **Merges** follow the branches in `[branches]` (defaults `main`, `develop`, `feature/`, `hotfix/`):
  - Every reviewed merge below must also have been tested with the newest commit on its target branch. If other work has landed since, it's refused until a retest.
  - Into a feature branch: a `PASS` verdict on the current head and passing checks.
  - Into staging (`develop`) from a feature or tweak: also a linked design and a free staging slot, meaning no other design is on staging waiting for your thumbs-up. From production (bringing a quick fix back): passing checks only.
  - Into production (`main`) from staging, a release: `merge.who_merges = "crew"`, releases not paused, no open P0 or P1 incident, your thumbs-up for every design on staging, staging's live checks passed on this exact commit, passing checks, and no cancelled feature still on staging.
  - Into production from `hotfix/…`, a quick fix: `PASS` on the current head, passing checks and your one-tap thumbs-up (unless `release.hotfix_needs_owner = false`).
  - Anything else is refused.
- **Undo is always allowed.** `rollback` says yes even when paused or stopped, or when the readings are stale or missing, so the plugin and the bots have one place to ask.

The optional `[linear]` section names the app's own Linear workspace and its team, where the tickets are shown. Both are required, and nothing starts while the workspace is missing or belongs to another app. Without the section, nothing is copied to Linear. What Linear shows never affects a decision.

Models are `"<agent> <model> <effort>"` per role, with defaults from the design doc, including `release`, `monitor` and `monitor_watcher`. Builder workers are chosen by ticket size. Model availability isn't checked. The preview can't reserve capacity across processes, stop workers or merge anything. The example profile is illustrative and doesn't change the project's live settings.

## Changing the flow

Ideas go in [docs/ideas.md](docs/ideas.md). Decisions go in [docs/decisions.md](docs/decisions.md), which also explains the steps. `docs/design.md` and `docs/design.html` change together, and every change gets a changelog line and a commit naming its decision.

## License

[MIT](LICENSE). You may use, change and share it, as long as the license goes along.
