<!-- Written by the Release bot during project set-up; saved as ops/environments.md and committed. Updated on every change to hosting, URLs, secrets, services or monitoring. The weekly drift check is dated in the Monitor's weekly report, not here. Technical, for the crew. Never put a secret value here: names and locations only. -->

# Environments: <project name>

**Last updated:** <YYYY-MM-DD> by Release

## Hosting
| | |
|---|---|
| Provider | <name> — <dashboard link> |
| Account owner | <the owner's account; billing in their name> |
| Plan | <plan name and what it includes> |
| Region | <region> |
| Runtime / database | <e.g. "web service, Postgres 16, Redis"> |

## The two copies
| | Production | Staging |
|---|---|---|
| URL | <https://…> (repo variable `PRODUCTION_URL`) | <https://…> (repo variable `STAGING_URL`) |
| Branch that deploys here | `main`, on every merge | `develop`, on every merge |
| Pipeline | `.github/workflows/deploy-production.yml` | `.github/workflows/deploy-staging.yml` |
| GitHub environment | `production` (deploys from `main` only) | `staging` (deploys from `develop` and `main`) |
| Host service / project name | <…> | <…> |
| Database | <name/instance>, real data | <name/instance>, fake seed data only (<how it's seeded>) |
| Public? | Yes | No: <how it's private: password page, IP allow-list, host access control> · `noindex` header / robots.txt disallow |

**Feature and hotfix branches** (`feature/*`, `hotfix/*`) deploy nowhere. `ci.yml` runs on every pull request.

## How undo works
- **Command:** `scripts/rollback <staging|production>`, run by `.github/workflows/rollback.yml`, or automatically by `deploy-production.yml` when live checks fail after a deploy.
- **What it does on this host:** <e.g. "re-promotes the previous successful deploy via the host API; no rebuild">
- **What it does not do:** restore data. Data changes are backward compatible, so the previous version runs on the current data. Restoring a backup is a separate, manual step (below).
- **By hand:** only after the app's first release, for staging too. GitHub starts `rollback.yml` only once it is on `main`.
- **Which version is live:** <how to see the live commit of each copy, e.g. the host's deploy list>
- **Time to undo:** <about n minutes>
- **Last tested:** <YYYY-MM-DD, on staging \| production>

## Backups
| | |
|---|---|
| What | <database(s), uploaded files> |
| Where | <provider and location, e.g. bucket or host backup page> |
| How often | <host's automatic schedule> + `deploy-production.yml` runs `scripts/backup production` before every release that changes stored data, and stops if it fails |
| Release trigger | Files changed under `DATA_CHANGE_PATHS` (default <paths>), or `ALWAYS_BACKUP=true` |
| Kept for | <n days> |
| How to restore | <numbered steps, or the host's restore page; who may do it (Release only, after an incident)> |
| Data changes run | Only inside `scripts/deploy`. The host's own automatic deploys are off: <where that is set> |
| Last restore test | <YYYY-MM-DD, into a scratch database \| never: ticket <link>> |

## Services in test mode on staging
| Service | Production | Staging | How staging is kept safe |
|---|---|---|---|
| Payments | <provider>, live mode | <provider>, test mode | Test keys only; test cards |
| Email | <provider>, live | <sandbox / capture inbox> | Nothing reaches real addresses |
| Text messages | <provider>, live | <test credentials / disabled> | <…> |
| <other> | <…> | <…> | <…> |

## Test account
<Used by the live checks, the Monitor's walk-throughs and the owner on staging. Exists on both copies; never a real user. The live checks sign in with the secret. The bots never handle the password: the owner signs in once to each copy, as this account, in Orca's browser, from a Set-up step card, and the bots use that session.>
| | Production | Staging |
|---|---|---|
| Username | <e.g. monitor+prod@…> | <e.g. monitor+staging@…> |
| Password | Environment secret `TEST_ACCOUNT_PASSWORD` in `production` | Environment secret `TEST_ACCOUNT_PASSWORD` in `staging`; owner's copy: <where the owner keeps it, e.g. their password manager> |
| Signed in for the bots, in Orca's browser | <YYYY-MM-DD, by the owner \| not yet: <card link>> | <YYYY-MM-DD, by the owner \| not yet: <card link>> |
| Can it pay / send? | Test-mode only: <how enforced, e.g. flagged account, no card on file> | Test mode |

## Monitoring
| Layer | Tool | Where it looks | Alerts go to |
|---|---|---|---|
| Live checks | `.github/workflows/live-checks.yml` → `scripts/smoke` | Production, every 15 min; each copy after each deploy | Workflow failure → Orca automation → Monitor |
| Can a bot run it from a fresh copy? | `scripts/health`: yes, always. `scripts/smoke`: <no: it needs `TEST_ACCOUNT_PASSWORD` or installed packages \| yes: it needs neither> | — | — |
| Errors | <error tracker> — <project link> | Both copies, tagged by environment | Orca webhook automation → Monitor |
| Uptime | <uptime service> — <link> | Production <and staging> health URL | Orca webhook automation → Monitor |
| Walk-throughs | Monitor, real browser, test account | After each release; daily | Monitor report |
| Certificates and domain | <registrar / host> | Expiry dates: certificate <date>, domain <date> | Monitor weekly line |

## Secrets (names and locations only)
<Never values. One row per secret. Production and staging always use separate values.>
| Name | Used by | Production location | Staging location | Rotated |
|---|---|---|---|---|
| `<HOST_API_KEY>` | `scripts/deploy`, `rollback`, `backup` | GitHub env `production` | GitHub env `staging` | <date> |
| `TEST_ACCOUNT_PASSWORD` | `scripts/smoke` | GitHub env `production` | GitHub env `staging` | <date> |
| `<DATABASE_URL>` | the app | Host dashboard, production service | Host dashboard, staging service | <date> |
| `<PAYMENTS_SECRET_KEY>` | the app | Host dashboard (live key) | Host dashboard (test key) | <date> |

## Costs per month
| Item | Provider | $/month | Paid by |
|---|---|---|---|
| Hosting, both copies | <…> | <…> | Owner's card |
| Database / storage | <…> | <…> | <…> |
| Error tracker | <…> | <…> | <…> |
| Uptime service | <…> | <…> | <…> |
| Domain | <…> | <$/year ÷ 12> | <…> |
| **Total** | | **<…>** | |

## Change log
| Date | Change | By |
|---|---|---|
| <YYYY-MM-DD> | <e.g. "Set up both copies", "Rotated host key", "Updated staging's Postgres to match production"> | Release |
