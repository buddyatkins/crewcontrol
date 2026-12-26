Put the crew's checks, a practice copy and safe releases around an app that already exists, without breaking what works.

# Setting up an app that was taken over

For the Release bot, and for the Architect who writes the set-up tickets. It replaces "Project set-up" in `<crewcontrol>/bots/release/set-up.md`. "Each set-up ticket" there still holds, and so does everything this file points to by step number. `<app facts>` below is `<project>/.crewcontrol/takeover/facts.json`, and `app.md` is beside it.

## Never

- **Replace hosting, a pipeline or checks that work.** Wrap them.
- Merge into production, a quick fix included, before "Releases" below is done.
- Open, copy or print a `.env` file. The developer enters each secret, from a Set-up step card.
- Go on when something here can't be met. Stop, and tell the Architect and the Project Manager what's missing and what it means. The app then stays as it is, and `releases_paused` stays on.

## Which tickets

| The app | Set-up tickets |
|---|---|
| Not hosted: a Mac or phone app, a tool, a library, a local server | "Checks and rules" only |
| Hosted | "Checks and rules" and "Practice copy" in the first milestone, "Releases" in the next one |
| Hosted, but the developer doesn't want to pay for a second copy, or the host can't give one | "Checks and rules" only. Treat it as not hosted: they release as they do today |

"Checks and rules" blocks every other ticket. The first feature's own tickets wait for nothing else here.

## Checks and rules

The first ticket, one pull request.

1. **The agent settings.** The takeover put the block list in `.claude/settings.json` already. Look at what else is there, and in the settings of other agents: a hook or permission that pushes, merges or approves by itself comes out, and the pull request says so.
2. **The app's own agent files** (`AGENTS.md`, `CLAUDE.md` and the like): correct only the lines `rules.md` marks as replaced, such as "push to main". Add one line: the crew's ticket and plan win where they differ. Leave the rest.
3. **The checks**, by `checks.where` in `<app facts>`:

**`github`: keep them.**
- They must run on every pull request into `develop`, `feature/**` and production. Widen `branches`, and take out a `paths` filter that would leave a pull request without checks. This pull request shows whether it works.
- They must not deploy, change real data or send anything.
- The merge check counts every check on a pull request, unless GitHub's rules mark some as required. Then only those count. So mark the ones in `checks.names` as required. If GitHub's plan has no rules, an extra check that often fails has to be fixed first.

**`none`: add them.** Use `ci.yml` from `<crewcontrol>/templates/ci/`, and read the README there. If the app can't be built or tested on GitHub's Linux machines, use `local` instead.

**`local`: they run on this Mac.** `python3 <crewcontrol>/takeover/local_checks.py <project> --pr <n>` runs `install` and `check` from `<app facts>` on what the merge would give, and posts the result as `crewcontrol/local-checks`. Nothing goes on GitHub. Prove it on this pull request. After that the Reviewer runs it, at the end of each review. A check that can't run because of the Mac, such as a locked screen, should end with exit code 75: then it doesn't count as failed.

- **Sides**, only with `local`, and only if the plan asks for it: `checks.sides` in `<app facts>`, as in `<crewcontrol>/takeover/survey.md`. A ticket then gets only the check of the side it changes. Prove each command on its own in a fresh copy, and that a changed contract that isn't updated on both sides fails `always`. If you aren't sure where a file belongs, name it nowhere: then everything runs. For an app built with Xcode, `checks.xcode` and the words that go with it are explained there too. Before you write `"xcode": false`, prove that the command starts no app build and no simulator.
- **The score.** If the checks write a coverage report, as Cobertura XML or lcov, fill in `coverage_reports` and `coverage_folders` under `[quality]` in the profile, for the folders whose code is tested today. If they don't, leave both empty: the tests reader then judges it. Check the profile with `python3 <crewcontrol>/crewcontrol.py models <profile>`.
- **When checks fail today, start with those that pass**, or this ticket can't be merged either. With `github` or `none`, take the failing ones out of the pull request checks for now. With `local`, shorten `check` in `<app facts>` to what passes. If nothing passes, installing the app's packages is enough to begin with.
  - Name each one that was left out in the pull request. The Architect gives each a ticket, the build first: it repairs the cause, and puts the check back in the same pull request. With `local` it gets a set-up ticket of its own right after that one, without a pull request: you put the check back in `<app facts>`.
- **GitHub's rules:** step 5 of the normal set-up, with this app's check names. Rules that are there stay.
- **When a merged ticket changes how the app is checked or run,** this one included, correct `commands` and `checks` in `<app facts>`, and the lines about them under Exceptions in `.crewcontrol/project.md`. Change nothing else there.

## Not hosted

No copies, no pipelines, no `ops/environments.md`, no `[environments]`. A finished feature stops in `develop`, as the project's facts say, and the owner's 👍 is the end of it. The owner makes releases the way they do today.

With "Checks and rules", also write `<project>/.crewcontrol/try.md`: how the owner opens the newest `develop` on their own computer. Numbered steps, with the exact commands, tried by you first. The final card links to it.

- It uses a folder of its own, never `<project>` or the crew's copies: `git -C <project> worktree add --detach <try folder> origin/develop` the first time, then `git -C <project> fetch origin` and `git -C <try folder> checkout --detach origin/develop`.
- It uses its own data and port, and for a Mac or phone app its own name and app ID. Otherwise it could overwrite the one they use every day. If that isn't possible yet, say so at the top, and let them go by the pictures.
- A phone app opens in the simulator. Their own phone needs signing: that is a later ticket, if they want it.
- A tool or a library: two or three examples to run, with what they should see.

## Practice copy

Nothing here touches the live app.

1. **Write down what is there**, in `ops/environments.md` from `<crewcontrol>/templates/environments.md`: the host, how a version goes live, which version is live now, backups, how to go back, and what each push and merge sets off. If the live version isn't the newest commit of production, stop: tell the Architect, because the first release would bring unknown changes.
2. If the host makes a copy for every branch or pull request, check what data it uses. If that is the live data, it has to be off, or have data of its own, before you go on.
3. Make `staging` on the same host, next to what's there: its own database, invented data, its own secrets, test mode for payments, email and texts, and a private link. Prove that it's separate: save something in it, and see that it isn't in the live app.
4. Write the five commands of the deploy contract (step 3 of the normal set-up) around what the app uses today, and add `deploy-staging.yml`. Use the app's own branch names. If the app has a script with one of those five names already, give that one another name in the same pull request, with everything that calls it.
5. Fill in `[environments.staging]` in the profile before the milestone goes into `develop`, check it with `python3 <crewcontrol>/crewcontrol.py models <profile>`, and update "Where it's online" in `.crewcontrol/project.md`. **Leave `[environments.production]` out for now.** Without it nothing is released, and the owner's 👍 is the end of a feature.
6. Once the milestone is in `develop`, the Project Manager tells you. Then do step 8 of the normal set-up: prove that a broken version is put back, write the date in `ops/environments.md`, and send the sign-in card.

## Releases

For the next milestone. All of this comes before the first release. Make two tickets of it: step 1, with its pull request, then the rest, without one. A ticket with a pull request counts as done once that is merged, and nobody would chase the rest.

First look in `ops/environments.md` for the proof of the practice copy (its step 6). If it isn't there, do that now.

1. **Keep the host, change only who starts a release.** `scripts/deploy production` does what the app does today.
   - A workflow that puts merges live becomes `deploy-production.yml` in the same pull request, never a second one beside it.
   - If the host does it by itself, that has to be off just before the first release, or it goes live twice and without a backup. Send a Set-up step card, with how to turn it on again.
   - Add `live-checks.yml` and `rollback.yml`.
2. **A backup of the live data, less than a day old, that you have seen**: its date, size and place, not its contents.
3. **A way back that is known:** which earlier versions the host still has, and the exact steps to put one live. Write both in `ops/environments.md`, with the date you looked.
4. A test account on the live app, made by the owner and used by nobody else. Send its sign-in card.
5. Ask `@Monitor` "First look: note what is already wrong", with the live address and the project facts.
6. **Last, `[environments.production]`** in the profile. Check it as above, and update "Where it's online".
7. Tell the Project Manager "Ready for releases", with a Set-up step card for the owner: from now on the crew puts versions live, after their 👍 each time. `releases_paused` comes off only with their yes, passed on by the Product Owner. It's never your change.

The first release takes everything that waits in `develop`. Keep it small, with no change to stored data. Then do step 10 of the normal set-up.

**Before the first change to stored data, payments or sign-in**, prove a restore: put a backup into a temporary private database, and check that the app starts on it. It holds real people's data, so it needs the owner's yes, nobody looks through it, and the owner deletes it the same day. Write the date in `ops/environments.md`. Until then, refuse such a release.
