<!-- Read by the Release bot at project set-up; follows docs/design.md ("Branches, environments and releases", "The deploy contract", "Pipelines"). Technical, for the crew. -->

# CI and deploy templates

Starting templates for GitHub Actions and the five deploy-contract commands. The Release bot copies them into each new project during set-up (the first milestone of a foundation), fills in the host-specific parts, and records everything in `ops/environments.md` (from [../environments.md](../environments.md)).

## Copy into the project

| From `templates/ci/` | To, in the project | Then |
|---|---|---|
| `ci.yml` | `.github/workflows/ci.yml` | Add `scripts/ci-build`, `ci-test`, `ci-lint`, `ci-audit` (and optional `ci-setup`); add a toolchain action if needed |
| `deploy-staging.yml` | `.github/workflows/deploy-staging.yml` | Add host secrets to the `env:` block |
| `deploy-production.yml` | `.github/workflows/deploy-production.yml` | Add host secrets to the `env:` block; set `DATA_CHANGE_PATHS` |
| `live-checks.yml` | `.github/workflows/live-checks.yml` | Nothing; keep the workflow name "Live checks" |
| `rollback.yml` | `.github/workflows/rollback.yml` | Add host secrets to the `env:` block |
| `scripts/deploy`, `smoke`, `rollback`, `backup`, `health` | `scripts/` | Implement each for the host (keep them executable) |

Every stub exits non-zero with "NOT IMPLEMENTED", and every workflow fails if a hook is missing. An unconfigured project fails loudly; it never looks green. Before the first release, the Release bot makes staging's live checks fail once on purpose and watches `deploy-staging.yml` undo it.

## The deploy contract

The pipelines and the bots only ever use these five commands, so CrewControl works the same on any host. Bots run only `health` themselves. The others need secrets that only the pipeline has, so bots start a workflow or read its result.

| Command | Does | Exit 0 means | Called by |
|---|---|---|---|
| `scripts/deploy <staging\|production>` | Deploy the current commit, its data changes included | The new version is live and serving | `deploy-staging.yml`, `deploy-production.yml` |
| `scripts/smoke <url>` | Scripted live checks of the key journeys, with the test account | Every check passed | Both deploy workflows, `live-checks.yml`. A bot only if it needs no secrets or installed packages |
| `scripts/rollback <staging\|production>` | Put back the previous version that worked (code only, not data) | The previous version is live | Both deploy workflows on failed live checks, `rollback.yml` |
| `scripts/backup <staging\|production>` | Back up stored data; last stdout line `backup: <location>` | The backup is complete | `deploy-production.yml` when data changes. Never a bot |
| `scripts/health <url>` | One quick "is it up?" request | The app answers healthy | After every rollback; the Release bot and the Monitor, from a fresh copy |

Rules for every implementation: `set -euo pipefail`; credentials only from environment variables; never print a secret value; smoke and health have no side effects on real users or data, never charge or send anything real, and never load-test.

**`scripts/health` runs anywhere.** The Release bot and the Monitor run it on a Mac, from a fresh read-only copy of the code (`fresh_code.py`). So it needs no secrets, no installed packages and no build, and writes no files. The address it asks must answer without a password, on staging too, and say only whether the app is up.

**Data changes happen only inside `scripts/deploy`.** Turn off the host's own automatic deploys from GitHub, and never run migrations in another workflow. Otherwise they could run before the backup, or without one.

## What each workflow does

| Workflow | Runs on | Steps | Signals |
|---|---|---|---|
| `ci.yml` ("CI") | Every pull request | `build`, `test`, `lint`, `dependency-scan` as four jobs | Required checks; the worker watches them and reports a failure to the Builder |
| `deploy-staging.yml` | Push to `develop` | Deploy → live checks → undo staging if they fail | Deployment status on `staging`; commit status `crewcontrol/staging-live-checks` on the SHA |
| `deploy-production.yml` | Push to `main` | Backup if data changes, and stop if it fails → deploy → live checks → undo production and fail if they fail | Deployment status on `production`; a failed run is the Release bot's signal |
| `live-checks.yml` ("Live checks") | Every 15 min, and on demand | Live checks on production | A failed run wakes the Monitor (Orca automation on workflow failure) |
| `rollback.yml` | On demand (Release bot) | Rollback → health | Job summary; `gh workflow run rollback.yml --repo <repository> --ref main -f env=production -f reason="<incident link>"` |

**Backup trigger.** `deploy-production.yml` backs up when any file under the repository variable `DATA_CHANGE_PATHS` (space-separated; default `migrations db/migrate prisma/migrations supabase/migrations`) changed since the last run of it that passed, when `ALWAYS_BACKUP` is `true`, or when no run has passed yet. If the backup fails, or doesn't say where it went, the deploy doesn't run: stored data is untouched and the old version stays live. Before a release that changes stored data, the Release bot checks that this step is there and covers the changed files. Afterwards it confirms in the run's log that the backup succeeded.

Keep `set -euo pipefail` in any step with a `|`. GitHub's default shell doesn't have `pipefail`, so a failed command before the `|` would count as passed.

**Time limits.** The backup, deploy, live-check and undo steps each have their own limit, and together they stay under the job's. Keep it that way when you change one. When a step runs out of time it fails, so the undo and the warning still happen. When the whole job runs out of time, GitHub cancels it and nothing is undone.

**Only the newest version is deployed.** `deploy-production.yml` stops before the backup if `main` has moved on since its commit, so running an old run again can't put old code over a newer release. `deploy-staging.yml` checks the same for `develop`. A run that stops there shows as failed, and says that nothing was deployed. `rollback.yml` doesn't check this, because an undo is meant to go back.

**No undo on a failed deploy step.** Automatic undo follows failed live checks only. If `scripts/deploy` itself fails, hangs or is cancelled, the new version may not be live, so "previous version" isn't well defined; the job fails, and the Release bot checks `scripts/health` and which version is live. It undoes only if the new version is live or the app is unhealthy.

**`rollback.yml` works only after the first release.** GitHub starts a workflow on demand only once its file is on the default branch, `main`. Until then staging can't be undone by hand. Only the undo inside `deploy-staging.yml` works.

## GitHub settings

### Variables and secrets

| Kind | Name | Where | Value |
|---|---|---|---|
| Repository variable | `PRODUCTION_URL`, `STAGING_URL` | Settings → Secrets and variables → Actions → Variables | The two app URLs |
| Repository variable | `DATA_CHANGE_PATHS` | Same | The project's migrations folder(s) |
| Repository variable | `ALWAYS_BACKUP` (optional) | Same | `true` to back up before every production deploy |
| Environment variable | `TEST_ACCOUNT_USER` | Each environment | That copy's test account username |
| Environment secret | `TEST_ACCOUNT_PASSWORD` | Each environment | That copy's test account password, entered by the owner. The bots never see it: the owner signs in once to each copy as its test account in Orca's browser, and their checks use that session |
| Environment secret | Host credentials, e.g. `HOST_API_KEY` | Each environment, same name, different value | From the host; entered by the owner through a Set-up step card, never sent in chat |

### Environments

| Environment | Deployment branches | Secrets |
|---|---|---|
| `staging` | `develop` and `main` (so `rollback.yml`, run from `main`, can reach it) | Staging-only values. Never a production key. |
| `production` | `main` only | Production values |

Don't add required reviewers or wait timers: the owner's 👍 is enforced by the CrewControl policy at merge time, and undo must never wait. Don't add custom deployment protection rules either: they can't be combined with `deployment: false`, which `live-checks.yml` and `rollback.yml` use.

### Branch rules (rulesets)

| Branches | Rules |
|---|---|
| `main`, `develop` | Require a pull request before merging (0 approvals: GitHub doesn't let authors approve their own, and every PR is opened under the owner's account); require status checks `build`, `test`, `lint`, `dependency-scan`; block force pushes; restrict deletions |
| `feature/*` | Require status checks `build`, `test`, `lint`, `dependency-scan`, with "Do not require status checks on creation" on. Otherwise GitHub refuses the new branch, because nothing has checked it yet. |
| `hotfix/*` | No required checks. Workers push to it directly, and checks run only on a pull request. The rules of `main` guard that one. |

**If GitHub refuses a rule because of the account's plan** (branch rules on a private repository can need a paid one), the Release bot sends a Set-up step card with both choices: pay for the plan that has them, or go on without. Without them, the CrewControl merge check still guards every merge the crew makes, but nothing stops a mistake made outside the crew. Never make the repository public to get the rules.

Leave "Require branches to be up to date before merging" off everywhere. It would force a new version, and so a new review, each time other work lands. The CrewControl merge check asks for a retest instead.

Don't make `crewcontrol/staging-live-checks` a required check on `main`: a quick-fix pull request from `hotfix/*` never went to staging, so it would be blocked. The CrewControl merge check enforces "staging passed on this exact commit" for `develop` → `main` instead.

### Other repository settings
- Default branch: `main`. Scheduled workflows only run on the default branch.
- Actions → General → Workflow permissions: read-only by default. Each workflow asks for what it needs (`contents: read`; `deploy-staging.yml` adds `statuses: write`).
- On public repositories, GitHub turns off scheduled workflows after 60 days without repository activity. The Monitor's weekly line checks that "Live checks" ran recently.
