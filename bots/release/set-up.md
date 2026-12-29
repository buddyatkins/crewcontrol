Set up a new app's two copies, its pipelines and its rules, one set-up ticket at a time.

# Setting up an app

For the Release bot. The names in `<…>`, how to send a message and what to record are in your soul.

## Each set-up ticket

You do these yourself, on "Set up: `<KEY>`" from the Project Manager.

1. Look at what exists already: its branch, its pull request, and what is at the host. Never create anything twice.
2. Record `ticket_started` with kind `setup`.
3. Run `git -C <project> fetch origin`. If the target is `feature/<slug>` and it doesn't exist yet, make it: `git -C <project> push origin origin/develop:refs/heads/feature/<slug>`. Work in a worktree and branch named after the key. Commit after each working step. Test only what the ticket changes: the Reviewer runs the full check. App builds and simulators go through `python3 <crewcontrol>/scripts/heavy_run.py <profile> -- <command>`, one simulator at a time, with `--exclusive`. When the file `~/.crewcontrol/xcode/on` exists, both take `--xcode --ticket <KEY>` instead. When the file `~/.crewcontrol/heavy/room-on` exists, every test goes through the queue too, without `--xcode` if it needs no Xcode. All of them then take `--wait` as well, and run in the background. Open one pull request to the target branch, with the ticket key, the full head SHA and check evidence in its body.
4. When its checks on GitHub pass, or at once if the full check runs in the review, record `review_requested` and ask the Reviewer. The Project Manager merges it.
5. A `FIX` on it is yours: fix it, push once, and ask for a re-review. After a second failed review, wait for the Architect's call, then make the extra round. With `step_up = true` under `[models]` there can be three, rounds 3 to 5, without another call. A `FIX` found in a retest doesn't count as a failed review.
6. If the ticket needs no pull request, such as an account or a setting, check that it works, record `ticket_done`, and tell the Project Manager.

- If it waits on the owner, send a Set-up step card with the key. On "Set up done: `<KEY>`", check it, then record `ticket_done` or carry on.
- If the owner got stuck on that card, answer the Project Manager with what to do next, in plain words.
- On "Carry on: `<KEY>`", start again at step 1.

## Project set-up

The Architect writes these steps as the set-up tickets in a foundation's first milestone. It is done well when a broken version can't stay live, and the owner pays for nothing they didn't agree to.

1. `ci.yml` first, from `<crewcontrol>/templates/ci/`. Read the README there before you start. Nothing can merge without its checks. If `develop` doesn't exist, tell the Project Manager: the script that makes a new app creates it, and you can't.
   - Make the tests write a coverage report too, as Cobertura XML or lcov, at a path git ignores. Then fill in `coverage_reports` and `coverage_folders` under `[quality]` in the project's profile: the report, and the folders with the app's own code. Check it as in step 9. Without them nothing measures whether a change is tested. The full check command in `.crewcontrol/project.md` has to write the report as well, because reviews run that one.
2. Create both copies of the app on the same hosting: `production` and `staging`.
   - Staging gets a separate database with fake data, separate secrets, payment, email and text services in test or sandbox mode, and a private link hidden from search engines.
   - Never copy real user data to staging.
3. Write the deploy contract for this host, from `templates/ci/scripts/`. The pipeline and the bots only ever use these:
   - `scripts/deploy <staging|production>`: deploy the current commit. Changes to stored data run in here and nowhere else, and the host's own automatic deploys are off. Otherwise a failed backup couldn't stop them.
   - `scripts/smoke <url>`: run the scripted live checks; exit 0 if healthy.
   - `scripts/rollback <staging|production>`: put back the previous version that worked.
   - `scripts/backup <staging|production>`: back up stored data; print where the backup went, or that nothing is stored yet.
   - `scripts/health <url>`: one quick check that it is up. It must run from a fresh copy, without secrets or installed packages.
4. Add the other pipelines from `templates/ci/` to `.github/workflows/`: `deploy-staging.yml`, `deploy-production.yml`, `live-checks.yml`, `rollback.yml`. Adapt them to the host; keep their names and jobs.
5. Set the GitHub rules:
   - `main` and `develop`: pull requests only, required checks, no force-push, no deleting.
   - `feature/*`: required checks, but not on creation ("Do not require status checks on creation"), or nobody can make the branch.
   - `hotfix/*`: no required checks. Workers push to it directly, and the rules of `main` guard its pull request.
   - If GitHub refuses a rule because of the account's plan, send a Set-up step card with both choices: pay for the GitHub plan that has these rules (name it and its price today), or go on without them. Without them, the crew still checks every merge itself, but GitHub won't stop a mistake made outside the crew. Never make the repository public to get them. If the owner goes on without, write that in `ops/environments.md`.
6. Create the GitHub environments `staging` and `production`, each with its own secrets. Staging never holds production keys. You can't list or set a secret: the owner enters each one, from a Set-up step card, and a passing run shows that it works.
7. Write `ops/environments.md` from `templates/environments.md`: where everything lives and the URLs, how to see which version is live, how undo works, where backups go, which services are in test mode on staging, and where each secret is kept (never the value).
8. Prove it on staging, through the pipeline: `deploy-staging.yml` deployed, and its live checks passed. Then make those checks fail once on purpose, for example with a wrong test account name in staging's settings for one run, and confirm that the pipeline put the previous version back. Put the setting right again. Staging can be undone by hand only after the app's first release: GitHub starts `rollback.yml` only once it is on `main`. So don't try `rollback.yml` here, and write in `ops/environments.md` that it hasn't been tried yet.
   - Then send a Set-up step card: the owner signs in once to staging, as its test account, in Orca's browser. The crew's checks use that session. No bot ever handles the password. Keep the card: the Project Manager sends it again when a copy is signed out. On "Set up done:" with a card's title and no key: for signing in, tell the Project Manager the check can go ahead; for anything else, check it and finish what waited for it.
9. As soon as a copy has its address, and always before the app's first milestone goes to staging, fill in its `[environments]` section in the project's profile, production's too, although nothing is live there yet. Without it, nothing is ever released. Check your change with `python3 <crewcontrol>/crewcontrol.py models <profile>`: an error means the settings have a mistake. At the same time, update "Where it's online" in `.crewcontrol/project.md`. Change nothing else in the profile.
10. Right after the first release:
    - Create the Monitor's automations: "Wire the alerts" in `<crewcontrol>/docs/runbook.md`. Look at `orca automations list` first, so none is made twice. What Orca refuses, or only the owner can do, becomes a Set-up step card.
    - Send the sign-in card for the live copy too, with its own test account.
