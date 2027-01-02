# Policy snapshot format

`crewcontrol.py check`, `merge` and `rollback` decide from two inputs: the project's profile (TOML, the owner's settings) and a **snapshot** (JSON, the latest readings). The policy never fetches anything itself. `scripts/snapshot.py` gathers the readings from Orca, GitHub, Codeburn and the ledger and writes the snapshot ([below](#taking-a-reading)). [`examples/snapshot.example.json`](../examples/snapshot.example.json) is a complete example.

Pass a snapshot with `--snapshot path/to/snapshot.json`, or `--snapshot -` to read it from stdin.

## Taking a reading

```sh
python3 scripts/snapshot.py <profile> <project>/.crewcontrol/ledger.jsonl
```

- It writes `snapshot.json` next to the ledger, or to `--out`, replacing the file in one step. It also prints the status in plain words.
- The ledger must be in the project's main folder, the one Orca lists as its main workspace. `plans/` and `specs/` are read from there too.
- It takes about two seconds, only reads, uses no AI, and uses the logins `orca`, `gh` and `codeburn` already have.
- It exits 0 when everything was read, 1 when something is unknown and 2 on bad input. The file is written for 0 and 1. Unknown readings are listed in its `problems`, and the policy refuses what depends on them.
- A ticket can start once it's in the ledger (`tickets_created`, written by the Architect) or in a plan's ticket table.

How it settles the unclear cases ([D-036](decisions.md)):

| Case | What it does |
|---|---|
| A ledger line can't be read, or there's no ledger | Everything from the ledger is unknown, including whether the crew is working, so nothing starts or merges |
| An empty ledger, or one with no `crew_state` line | The crew is working |
| The latest `crew_state` line is badly written, or a repair moved out a damaged line that was one or could have been (its event can't be read) | The crew's state is unknown until it's set again. An older line isn't used instead |
| A cancelled design (`cancel_requested` or `dropped`) | Earlier thumbs-ups for it no longer count, its tickets can't start and its pull requests can't merge. A later `g2_approved` revives it. So does `tickets_created`, unless its plan was still waiting for approval or the tickets are a quick fix. The quick fix itself goes on: its tickets can start, its pull request can go into production, and it can be brought back into staging. A ticket with its own `ticket_cancelled` comes back only when `tickets_created` lists it again |
| Whether a cancelled design is still in staging | It is if the ledger or GitHub shows any of its merges into staging, even without a `staged` line, until it goes live or a take-out is merged. A `dropped` line only counts as taking it out when it has the stage `staging` and the take-out's own pull request number |
| Taking a feature out of staging | A pull request into staging titled exactly "Take out `<slug>`" (backticks optional), for a design that is cancelled and still in staging. It can't come from a feature branch or belong to a ticket. It isn't builder work, so it doesn't count in `open_prs` |
| A design whose final OK was withdrawn (`design_reopened`) | Still on staging, without a final thumbs-up |
| A part the owner approved, and then `next_milestone` | `g3_approved` is false again, so nothing of the next part can be released on the old thumbs-up. `part_approved` keeps the slot as free as the thumbs-up made it, until the design's next `staged`, or until it is reopened, cancelled or undone, on staging or live. If one of those came since its last `staged`, `next_milestone` doesn't set it, whatever was approved in between (D-107) |
| A retest that was asked for (`review_requested` with `"retest": true`) | The earlier `PASS` on that version doesn't count until a newer `PASS` or `retested` line comes back |
| Several verdicts on one pull request | The newest one on the current version. A late one on an older version changes nothing |
| A bug (`bug_accepted`, then `tickets_created`) | Treated like any design. The policy never asks for a design or plan approval, only the final one |
| A verdict with a bad result or a short SHA | That pull request's verdict is unknown |
| Which ticket a pull request belongs to | The ledger, then the linked Orca workspace, then a `Ticket:` line in its description, then a key at the start of its title, then its branch |
| Which workers are builders | Unfinished workers in the project's workspaces, except in the main folder and workspaces that belong to another bot. A recorded builder dispatch still counts after a provider change or workspace rename. For workers without a recorded start, the agent and workspace help distinguish builders from readers. An unmatched builder still counts |
| Automated checks | Required checks decide. If the repository has none marked required, every check counts. No checks at all is unknown. A cancelled check counts as failing on the current version, so nothing merges, but not as a failed attempt: a newer push cancels the checks before it |
| A failed retest: a `FIX` or `BLOCK` on a version that already had a `PASS` | The pass no longer counts, but it isn't a review round |
| A release merged into production, not recorded as `released` yet | Its approved designs are `shipping`, so the staging slot is free. A quick fix's merge doesn't count |
| A branch from someone else's copy of the repository | Named `owner:branch`, so it can't pass for `develop` or a quick fix |
| Merged into staging but not in the ledger, since the last release | That design's `on_staging` is unknown |
| Merged into staging, and GitHub shows it changed only the crew's block list (`.claude/settings.json`) | It takes no slot and needs no `staged` line, unless anything points to a feature behind it: a ticket, a plan, a card, a feature branch. Without the plans, the workspaces or the project's own folder among them that can't be told, so it's unknown (D-099) |
| An open incident without a valid severity | Counts as `P0` |
| A release that was undone | The designs of the version undone are back on staging, `undone` and without a thumbs-up, until their own fix is `staged`. A quick fix doesn't end that. If that version has no `released` line because its deploy failed, only the design on the `rolled_back` line. Never any other, and nothing for a quick fix, which counts as shipped once its own pull request is `merged` |

## Rules

- **Missing or `null` means unknown, and unknown means blocked.** A start or merge that depends on a missing reading is refused with a reason. One exception: for `incident_open`, `null` means no open incident, and only a missing key means unknown.
- **Undo is never blocked.** `rollback` is allowed with a stale, missing or unreadable snapshot.
- **Wrong types are invalid input** (exit code 2), for example a negative count, text where a number belongs, or a short SHA.
- **Stale means blocked.** If `taken_at` is older than the profile's `spend.stale_after_seconds` (default 300) compared with `--now`, or the current time if `--now` is omitted, every start and merge is refused. A `taken_at` more than 60 seconds in the future is refused too. One `taken_at` covers every reading in the file. The plan usage has a second limit of its own: 11 minutes from `plan_usage_read_at` to the decision, whatever the age of the snapshot (D-096).
- Unknown keys are ignored, so a newer collector can add fields without breaking older policy code.

## Fields

| Field | Type | Source | Used for |
|---|---|---|---|
| `taken_at` | ISO 8601 time with a time zone, e.g. `"2026-12-18T15:00:00Z"` | Collector clock | Staleness |
| `crew_state` | `"working"`, `"wrapping_up"`, `"stopped"`, or `null` | Ledger: the latest `crew_state` line | What may start and merge ([below](#crew-states)) |
| `spend_usd` | Decimal string (preferred) or number, ≥ 0, or `null` | Codeburn, Mac-wide, this month | Shown to the owner. No decision uses it |
| `plan_usage_percent` | Object: `claude`, `codex` → number or `null` | `orca account list --json` → `result.rateLimits.<provider>`: the fullest of the session, weekly and monthly windows. Older than 11 minutes is unknown, whatever `stale_after_seconds` says (D-096). Fable's own weekly window isn't included | Plan usage cap for the provider of the role being started |
| `plan_usage_read_at` | Object: `claude`, `codex` → ISO 8601 time or `null` | The same answer: `updatedAt`, when Orca read that figure | The figure's own age, judged at the decision. Over 11 minutes, or without a time, refuses the start |
| `builders_without_pr` | Whole number ≥ 0, or `null` | `orca orchestration worker-list --json`, for this project's builders, minus those whose recorded dispatch and open pull request belong to the same ticket | `max_builders`, `max_open_prs` |
| `open_prs` | Whole number ≥ 0, or `null` | `gh api graphql`, counting only builder pull requests: tickets, tweaks and quick fixes. Feature-into-staging, release and merge-back pull requests don't count. | `max_open_prs` |
| `designs` | Object: design slug → design (below) | Ledger, GitHub | Staging slot, releases, quick fixes |
| `staging` | Object (below), or missing | `develop` and its `crewcontrol/staging-live-checks` status on GitHub, plus `live_checks` and `rolled_back` in the ledger | Releases |
| `incident_open` | `"P0"`, `"P1"`, `"P2"`, `"P3"`, or `null` for none open. **Missing means unknown.** | Ledger (Monitor's severity calls) | Releases; lets Monitor and Release start during P0/P1 |
| `tickets` | Object: ticket key → ticket (below) | Ledger (`tickets_created`, verdicts, Architect calls), plans and GitHub | Review round and check attempt limits |
| `prs` | List of open pull requests (below) | `gh api graphql`, ledger | Merge rule; recognising fix rounds |

### Ticket

| Field | Type | Meaning |
|---|---|---|
| `review_rounds` | Whole number ≥ 0, or `null` | Versions so far that failed review. One that had passed and fails a retest doesn't count, and nor does one that only failed the full check (`"check_failed": true` in its verdict): that's in `ci_attempts`. With `step_up` (D-105) the Architect's call moves it to at least `max_review_rounds`, and a version that fails again after a call counts again |
| `ci_attempts` | Whole number ≥ 0, or `null` | Versions so far whose automated checks failed, in its open and closed pull requests. Running the same version again doesn't count, cancelled checks don't either, and versions replaced by a force-push aren't seen. All commits of a pull request are read, up to the 250 that GitHub lists. Beyond that, the versions pushed to its branch and the branch's own line are looked up by name (D-114). Unknown when a page, a commit's checks or the list of pushes is incomplete. A commit that a merge brought in and that was never the newest of this branch doesn't count (D-110) |
| `rating` | `"low"`, `"medium"`, `"high"`; missing or `null` counts as `"high"` | How hard the Architect says it is (`levels` in `tickets_created`), or what `ticket_raised` made of it. Picks the models |
| `design` | Slug or `null` | Which tickets belong to a whole feature check with `--feature` |
| `needs_xcode` | Boolean or `null` | Only false selects Codex in an app with D-101 enabled. The current Architect mark after ticket creation decides. |
| `builder_workspace` | Text or absent | The workspace counted in `builders_without_pr` where the ticket’s latest recorded dispatch is running. A dispatch recorded for two tickets proves neither. Branch names, workspace names and linked issues cannot change the match. |
| `worker_provider` | `claude`, `codex` or `null` | Provider on the latest coding dispatch in `ticket_started`. A changed provider needs a fresh worker. |
| `coded_on_codex` | Boolean | A Codex dispatch recorded with `codex_without_xcode = true` keeps checks on Claude after a handoff or undo, except for a round already assigned under D-102 and the readers of one under D-115. Projects choosing their own Codex worker without this option retain their readers. |
| `codex_wrote` | `true`/`false`; missing or `null` counts as `false` | Codex has coded on it, whatever setting chose that. A start marked `codex_without_xcode` counts, and so does one without a provider if the profile lets Codex code or Codex had coded before. Its readers are then never drawn (D-108). |
| `codex_checker` | Model name or `null` | A model different from all D-101 writers, from the levels of their dispatches. Unknown or mixed coding history rules out fallback. |
| `codex_writers` | List of model names | The models that wrote it, from the levels of its D-101 dispatches. Empty when that is unknown or mixed. None of them reads it (D-115). |
| `review_provider` | `claude`, `codex` or `null` | From the open pull request's head and recorded review round. D-102 pins it before the first reader. |
| `reader_provider` | `codex` or `null` | `codex`: the readers of this round run there, while the judge follows `review_provider` (D-115). From the latest `review_started` with a round for this head. Without one, from the round that is still going on, and then a reader of Codex's own ticket waits until the start is recorded. |
| `worker_level` | `"low"`, `"medium"`, `"high"`, `"stuck"`, or `null` | The level its newest worker was started for (`level` in `ticket_started`). If the ticket is on another one now, a fresh worker takes over |
| `architect_call_recorded` | `true`/`false`; missing or `null` counts as `false` | The Architect has recorded a decision for this ticket |
| `block_unanswered` | `true`/`false`; missing or `null` counts as `false` | Its last verdict is a `BLOCK`, with no Architect's call after it. Only counts with `step_up` |
| `cancelled` | `true`/`false`; missing or `null` counts as `false` | The ticket or its design was cancelled, or the Architect decided to drop it. It can't start or merge |
| `reopened` | `true`/`false`; missing or `null` counts as `false` | The owner is changing its idea, and the new plan isn't approved yet. It can't start or merge |
| `quick_fix` | `true`/`false`; missing or `null` counts as `false` | It fixes a P0 or P1 in the live app (`tickets_created` with `"quick_fix": true`), so one may start beyond the limits |

### Design

| Field | Type | Meaning |
|---|---|---|
| `g3_approved` | `true`/`false` or `null` | The owner's final thumbs-up ("Ship it") |
| `part_approved` | `true`/`false`; missing or `null` counts as `false` | The owner approved the part that is on staging, and the next one is on its way. Counts for the staging slot only, never for a release |
| `on_staging` | `true`/`false` or `null` | Merged into the staging branch and not yet released. Released or never-merged designs are `false`. |
| `hotfix_approved` | `true`/`false` or `null` | The owner's one-tap thumbs-up for the version the quick fix is on now |
| `cancelled` | `true`/`false`; missing or `null` counts as `false` | The owner cancelled it. Only taking it out of staging may still merge |
| `undone` | `true`/`false`; missing or `null` counts as `false` | Its release was undone and its fix isn't on staging yet |
| `shipping` | `true`/`false`; missing or `null` counts as `false` | Its release is merged into production, but isn't recorded as live yet |
| `reopened` | `true`/`false`; missing or `null` counts as `false` | The owner changed their mind (`design_reopened`), and no new plan is approved yet |

For the others, missing or `null` is unknown. The collector lists every design it knows, with `on_staging: false` once released, because an unknown `on_staging` blocks staging merges and releases.

### Staging

| Field | Type | Meaning |
|---|---|---|
| `sha` | Full commit SHA or `null` | The commit staging is running |
| `live_checks` | `"pass"`, `"fail"`, `"pending"` or `null` | Scripted live checks on that commit |

### Pull request

| Field | Type | Meaning |
|---|---|---|
| `number` | Whole number ≥ 1, unique | Pull request number |
| `base` | Text or `null` | Target branch: a feature branch, or the profile's staging or production branch |
| `head_branch` | Text or `null` | Source branch, for example `feature/dark-mode`, `develop` or `hotfix/login` |
| `head_sha` | Full commit SHA (40 or 64 hex) or `null` | Current head |
| `verdict` | `"PASS"`, `"FIX"`, `"BLOCK"` or `null` | Latest Reviewer verdict |
| `verdict_sha` | Full commit SHA or `null` | Head the verdict was given on |
| `checks` | `"passing"`, `"failing"`, `"pending"` or `null` | Required checks on the current head |
| `checks_cover` | `"everything"`, `"part"` or `null` | What the passing checks ran. `"part"` is one side of the app: enough into a feature branch only. Read from the words of the `crewcontrol/local-checks` status. Checks on GitHub always count as everything. `null`: they aren't passing, or the status doesn't say |
| `base_sha` | Full commit SHA or `null` | Newest commit on the target branch now. Not GitHub's `baseRefOid`, which goes out of date |
| `tested_base_sha` | Full commit SHA or `null` | Target-branch commit the change was last tested with: `base_sha` in the latest `PASS` verdict or `retested` ledger line for this head |
| `capacity_ticket` | Ticket key or absent | For capacity only, the unique ticket the ledger links to this open pull request number. Until a number is recorded, the exact branch from the latest `ticket_started` may identify a single ticket. Titles, descriptions and workspace links never decide this. Forks and conflicting records give no credit. |
| `ticket` | Text or `null` | Ticket key. Omit for feature, release and back-merge pull requests. |
| `design` | Text or `null` | Design slug, the key into `designs`. Needed into staging and for quick fixes. |
| `listed_readers` | List of subjects, or `null` | The readers that draw was made for. Any other is refused until `readers_drawn` is recorded again |
| `drawn_readers` | List of subjects, or `null` | Which readers of `head_sha` were drawn to run on Codex, from `readers_drawn` in the ledger (D-108). `[]`: none, because Codex wrote some of the code. `null`: no draw for this head, and no reader starts while the profile has `random_codex_readers` |
| `takes_out` | `true`/`false`; missing or `null` counts as `false` | It takes its cancelled design back out of staging |

## How the policy reads it

### Crew states

| | `working` | `wrapping_up` | `stopped` |
|---|---|---|---|
| New work: the design crew, the plan crew (critic included), and a build worker without an open pull request for its ticket | Yes | No | No |
| A build worker whose ticket has an open pull request, and the review crew | Yes | Yes | No |
| The Builder, the Project Manager, the Product Owner, the Release bot, the Monitor and its watchers | Yes | Yes | No |
| Merge into a feature branch or staging | Yes | Yes | No |
| Release: staging into production | Yes | No, someone has to watch it afterwards | No |
| Quick fix into production | Yes | Yes | No |
| Monitor, watchers and Release bot during an open P0 or P1 | Yes | Yes | Yes |
| Undo | Always | Always | Always |

"Yes" means the crew's state doesn't stop it. Every other rule below still applies. Missing or `null` is unknown, and refused like `stopped`. A profile with `paused = true` is refused like `stopped` too, with its own reason.

### Commands

**`check <profile> <crew>`** refuses a start when any of these hold. A paused profile refuses with that reason alone, and so does a crew that's stopped or whose state is unknown, except for the incident case below.

- The crew is switched off, or the crew is `build` and `review` is off.
- The snapshot is stale or has no `taken_at`.
- The crew is wrapping up and this is new work ([crew states](#crew-states)).
- `plan_usage_percent` for the role's agent (`claude` or `codex`) is unknown, more than 11 minutes old, or at or over that agent's cap.
- Build workers only (`--role builder_worker`, the default for `build`):
  - Either count is unknown, or a new start would take a place when `builders_without_pr` is at or above `max_builders` or `open_prs + builders_without_pr` is at or above `max_open_prs`. With known counts a ticket with its own counted builder or one confirmed open pull request may continue even above both limits. A ticket with `quick_fix: true` may go one beyond `max_builders` and isn't held up by `max_open_prs`, but an unknown count still refuses it.
  - `--ticket` is left out, because the ticket's rules can't be checked then.
  - The ticket is missing from `tickets`, cancelled or `reopened` (this one goes for the Release bot's set-up tickets too); or, before an Architect call, `review_rounds` ≥ `max_review_rounds` or `ci_attempts` ≥ `max_ci_attempts`; or, after an Architect call, either count is ≥ its limit + 1 (one more round, then it needs the owner), or its limit + 3 with `step_up`; or the ticket's pull request has a `BLOCK` verdict and no Architect call is recorded, or with `step_up` none after that verdict.

**Incidents.** When a fresh snapshot has `incident_open` at `P0` or `P1`, the `monitor`, `monitor_watcher` and `release` roles may start even if the profile is paused, the crew is stopped, its state is unknown or a plan cap is reached, because watching and undoing an incident must never be blocked. Their crew switch and the staleness check still apply. `release.releases_paused` never blocks a start; it only blocks the release merge.

**`merge <profile> --pr N`** allows a merge only when the profile isn't paused, the crew is working or wrapping up, the snapshot is fresh, pull request N is in `prs`, and the rule for its branches holds. "Reviewed" means `verdict` is `PASS`, `verdict_sha` equals `head_sha`, and `tested_base_sha` equals `base_sha`. If other work has landed since the test, or either value is unknown, the merge is refused until a retest. "Checks" means `checks` is `passing`.

A pull request whose ticket is cancelled is refused. So is one whose design is cancelled, except the one that takes it out of staging, its quick fix into production (a `quick_fix` ticket, from a hotfix branch), and bringing that back into staging. The same goes for a ticket or design that is `reopened`.

| Into (`base`) | From (`head_branch`) | Needs |
|---|---|---|
| A feature branch (`branches.feature_prefix`) | Anything | Reviewed and checks |
| Staging (`branches.staging`) | Production (`branches.production`): bringing a quick fix back | Checks |
| Staging | Any other branch except staging itself and hotfix branches: a feature or tweak | Reviewed, checks, a `design`, and a free staging slot: no other design has `on_staging: true` (an unknown `on_staging` counts as taken). One that is approved and `shipping` doesn't count. Without a production copy (`[environments.production]`), or with `release.releases_paused`, `g3_approved: true` or `part_approved: true` is enough. An undone or approved design doesn't hold up another design that is already on staging |
| Staging | A pull request with `takes_out: true`, for a cancelled design with `on_staging: true` | Reviewed and checks. No free slot needed, because it frees one |
| Production | Staging: a release | The crew isn't wrapping up; `merge.who_merges` is `"crew"`; `release.releases_paused` is false; `incident_open` is known and not `P0` or `P1`; every design with `on_staging: true` has `g3_approved: true` and is neither cancelled nor undone, and no design's `on_staging` is unknown; `staging.sha` equals the pull request's `head_sha` and `staging.live_checks` is `"pass"`; checks. No review verdict is needed. |
| Production | A hotfix branch (`branches.hotfix_prefix`): a quick fix | Reviewed and checks, plus `designs[design].hotfix_approved` is `true` when `release.hotfix_needs_owner` is true. Not blocked by `releases_paused`, incidents or `who_merges`. |

Anything else into production, an unknown `head_branch` into staging or production, and any other base branch are refused.

**`rollback <profile> --env staging|production`** always allows the undo and exits 0, even when paused or stopped, when releases are paused, or when the snapshot (`--snapshot`, optional) is stale, missing or unreadable, or the profile can't be read. Its reasons give context only, starting with "Undo is always allowed".
