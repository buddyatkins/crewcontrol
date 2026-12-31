# Runbook

Setting up the crew and your apps, putting an app online, everyday use, moving and sharing.

The steps marked **(you)** need you in Orca's app. Everything else can be done by an agent in this repo.

## Setting up the crew

Follow [SETUP.md](../SETUP.md), or on a Windows PC [windows.md](windows.md) first. Open this repository in Orca, tell an agent "Set up the crew", and do the steps it gives you. It covers the sign-ins, the eight bots, their instructions and Orca's settings. `./setup` shows at any time what's done and what's next, and starts with "The crew is ready" once it is. `python3 -m unittest discover -s tests` checks that the repository itself works.

For [optional Codex coding without the Xcode seat](codex.md), see the switch, the safety limits and how to undo it.

### The eight bots

`./setup` leads you through this. The bots are listed in [crew.toml](../crew.toml), and [crew.md](crew.md) says who does what.

1. **(you)** Make the `ProductOwner` with **New bot** in Orca. The first bot can't be offered: Orca refuses `--offer` outside a bot's chat (confirmed 2026-12-23).
2. **(you)** Paste the text from `./setup` in its chat. It runs one `orca bot create --offer …` command per bot. `python3 scripts/install_bots.py plan` prints them, with the default models. Add a profile to use that project's.
3. **(you)** Press **Create bot** on each card.
4. The agent runs `./setup --yes`. It installs the souls, with this folder's path filled in, the block list (D-032) and the chat settings (D-076, D-106). Souls that were there are backed up first.

**Bots that aren't the crew's** are never overwritten. If one has a crew name, rename it in Orca. Or, if its owner agrees, let the crew have it: `./setup --yes --replace <Name>`, repeated for each bot. Its old soul is kept as a backup. `install_bots.py install --yes` takes `--replace` too. Orca ignores capitals in names and the crew doesn't, so a crew bot called "designer" must be renamed to exactly "Designer".

**Nothing is installed** from a temporary copy of this repository (a git worktree), or when Orca doesn't say which bots it has. Use the main folder, with Orca open.

`python3 scripts/install_bots.py check` should say "up to date" for every bot. Leave the bots on Full access: they never stop to ask, and the block list refuses the actions that are hard to undo.

**Changed a soul?** Change it in `bots/`, never in Orca's folder, and run `./setup --yes`.

**Rules for this computer only** go in `.local/blocked-actions.json`, for example to protect another project's folder. Bots and projects get them on top of the shared list. They also end up in each project's `.claude/settings.json`, which goes to GitHub. So write a folder with `~/`, never as a full path: a full path has your user name in it.

```json
{"every_bot": ["Edit(~/path/to/another/project/**)"]}
```

Each project needs the block list too, because the Builder's coding workers don't get it from the bot. `new_project.py` adds it. If an update makes the list longer, the Product Owner tells the owner once, with the words to say. Then add it again, and commit the file it writes to the project:

```sh
python3 scripts/install_bots.py block <project folder>
```

Commit nothing else with it. Then it takes no staging slot once it's merged, and needs no ticket and no `staged` line (D-099).

### Automatic updates

`./setup` has the agent make one automation, `crewcontrol-updates` (D-097). It runs `scripts/update.py check` at 17 minutes past every hour. No AI, and it wakes the Product Owner only when the owner has to know something.

- `python3 scripts/update.py status` says which version is here and what's in the way of a newer one. `orca automations runs --id <id>` shows what each check said.
- It takes only the newest release, and only when that is part of GitHub's `main`. It never overwrites: with changes of its own, saved or not, or on another branch, this folder stays as it is.
- It waits until no bot or worker is busy, for a day at most.

### Releases

For whoever looks after CrewControl on GitHub (D-098).

1. **Collect.** Each improvement comes to `main` as a pull request. GitHub refuses the merge until the tests passed. The tests about Xcode only run on a Mac, so run those there first.
2. **Release.** Every Monday at 14:00 UTC, GitHub runs the tests on `main` once more and makes a release, named after the date, with the new parts of the changelog. Nothing new, or a failed test, means no release.
3. **Out.** Every crew takes it within about an hour, once it's quiet, or after a day.

- **Not waiting for Monday:** on GitHub, **Actions → Release → Run workflow**. Or tell the agent "Release now".
- **Skipping one:** on GitHub, **Actions → Release → ⋯ → Disable workflow**. Enable it again afterwards.
- **A bad release:** merge a change that undoes it, and release that. Deleting a release doesn't take it back from a computer that has it.
- GitHub stops the schedule after 60 days without any activity, and sends an email.

## Setting up an app

This is for new projects, and the script refuses a folder with code in it. For an app that already exists, see [Taking over an app](#taking-over-an-app). A README, a license or a `.gitignore` is fine. A GitHub repository that exists already must be private and completely empty.

You can ask the Product Owner for a new app instead of running this yourself. It follows the same steps.

```sh
python3 scripts/new_project.py <project folder> --name "Bill splitter" \
  --about "Splits a bill between friends" --repository owner/name \
  --linear-team APP --linear-workspace <id>
```

- **Linear** ([below](#connect-linear-you-optional)). Each app has its own workspace. If this app's is connected already, `orca linear team list --workspace all --json` shows its key and id. If not, choose a key and leave out `--linear-workspace`: the script then prints the steps for it. Nothing starts until the workspace's id is in the profile. Leave out both only if you don't want Linear.
- **No Codex?** Add `--no-codex`. Claude then checks the plans and does all five readings too.
- **Other branch names?** If the main branches aren't called `main` and `develop`, add `--production` and `--staging`.

Running it again doesn't change a profile that's already there.

It creates nothing online. On this computer it writes:

- an empty ledger and a facts file, `project.md`, in `<project folder>/.crewcontrol/`;
- the profile, `.local/<project>.toml`;
- a row in `.local/projects.md`, where the Product Owner starts;
- the block list, for the coding workers ([above](#setting-up-the-crew)).

It never replaces a file, so you can run it again. Then it prints what's left, in order, with every command filled in:

| Who | What |
|---|---|
| Only you | Make the app's Linear workspace and connect it to Orca ([below](#connect-linear-you-optional)). The crew can't do that. |
| The Product Owner, after your yes | Fill in the Linear workspace's id, if it was new. Put the project on GitHub, add it to Orca, then turn on the automations ([below](#the-review-sweep-and-the-roll-calls)). Last, switch the project on with `paused = false` |

**Putting it on GitHub** is one command:

```sh
python3 scripts/new_project.py publish <project folder> --profile .local/<project>.toml
```

It creates the private repository, commits only the set-up files (README, license, `.gitignore`, `.gitattributes`, block list), and makes the production and staging branches. The block list refuses pushes to those two branches, and this is the one exception (D-050). So it refuses a repository that is public, has anything in it, or isn't the one in the profile. It never overwrites anything. It also refuses if `.claude/settings.json` has anything in it besides the block list, because that could be a key. If it was cut off halfway, run it again.

**Adding it to Orca** is `orca repo add --path <project folder>`. Do it after putting it on GitHub: Orca refuses a folder that isn't a git repository yet. Without it, every build is refused.

The first ticket is the Release bot's. It adds the automatic checks (`ci.yml`) and GitHub's rules for the branches. Nothing can be merged without those checks. Hosting, and anything that costs money, comes to you as a **Set-up step** card ([Putting an app online](#putting-an-app-online)).

| In the project on GitHub | Set to |
|---|---|
| Rules for `main` and `develop` | Pull requests only, require passing checks, block force-push and deletion |
| Rules for `feature/*` | Require passing checks, but not when the branch is created |
| Rules for `hotfix/*` | No required checks. Workers push to it directly, and the rules for `main` guard its pull request. |
| Any rule with checks | Leave "Require branches to be up to date before merging" off |
| Environments | `staging` and `production`, each with its own secrets |

GitHub may refuse these rules on a private repository unless the account has a paid plan. Then the Release bot sends a **Set-up step** card: pay for GitHub Pro, or go on without the rules. The crew's own merge check still applies without them. Never make the repository public to get them.

Check the profile, `.local/<project>.toml`:

- plan usage caps;
- limits. It starts with one builder at a time. `max_heavy_runs` is how many tests, full checks, app builds and simulator runs this computer takes at once;
- models. `python3 crewcontrol.py models .local/<project>.toml` lists them.

The project stays paused until the last set-up step. While it's paused its crew counts as stopped, and the roll calls wake nobody. From then on the crew builds, one builder at a time. The limits are instructions for now; nothing enforces them yet.

### Connect Linear (you, optional)

Do this per app, now or when you start one. Every bot uses Linear through the `orca linear` command and the connection in Orca. No bot needs a Linear connector.

1. In Linear, make **one workspace for this app**. It comes with a first team.
2. In that team's settings, choose its key, such as `APP`. It goes in front of every ticket number.
3. Connect the workspace in Orca: **Settings → Integrations → Linear**. Orca can be connected to several at once.
4. An agent looks up the workspace's id and puts both in the profile:

```sh
orca linear team list --workspace all --json
```

```toml
[linear]
team = "APP"
workspace = "<id>"
```

There are no Linear projects or labels to make (D-055). A profile that still has `project` under `[linear]` is refused, and the message says what to do.

- **What you'll see.** One main ticket per idea, with its work tickets under it. A tweak or bug with a single ticket has no main ticket. The bots use Linear's own labels, Feature, Improvement and Bug, when they're there.
- **The workspace id matters** once more than one is connected. Two apps can both have a ticket `APP-1`, and the id says which is meant.
- **State names.** Linear's standard ones are enough: Todo, In Progress, In Review, Done and Canceled. If the team uses other names, put them under `[linear.states]` in the profile.
- **It shows as you.** Everything the bots do in Linear carries your name.
- **Linear is a copy.** The ledger and GitHub decide. If Linear is down, work carries on, and the tickets are corrected later.
- **No Linear?** Leave `[linear]` out of the profile. Tickets are then files in the project's `plans/` folder.

To check it, ask the Project Manager: "Which Linear team and workspace does this app use, and can you see them?"

The bots need no other connectors to start with.

### The review sweep and the roll calls

Three automations for every app. `new_project.py` prints the commands with the paths filled in, so use those. Run it again with the same folder, name and repository to see them once more. The checks use no AI, and each one wakes its bot only when it finds something.

- **The review sweep,** every 30 minutes. The Builder messages the Reviewer for each new pull request and each fix; the sweep catches anything missed, once its checks have passed. Don't add rules for GitHub events: Orca refuses them for a bot without its own GitHub connector, and the crew doesn't need one (D-038).
- **Two roll calls,** every 10 minutes. They compare each idea and ticket with its last save point. One wakes the Product Owner for work before a plan is approved, the next milestone's included, and the other the Project Manager for everything after it. A step has to look stuck twice, at least 5 minutes apart, because after a restart Orca first continues the interrupted chats by itself. If the same step stays stuck, the next wake comes after 20 minutes, then 40, then 80. Work on hold wakes nobody until the hold is past its time.

Each check asks GitHub and Orca, so it gets 120 seconds. Orca's normal limit is 60, and a check that runs out of time wakes nobody. Check all three with `orca automations list`: they should be enabled, with a next run. Running one by hand skips its check and always wakes the bot.

### The `crew` room (you, optional)

Create a bot group room named `crew` with all eight bots. It keeps a record you can read. Handoffs are direct messages and don't depend on it.

## Taking over an app

For an app that already exists. Follow [takeover/GUIDE.md](../takeover/GUIDE.md). The crew must be ready first, and the person doing it is a developer who owns the app and has stopped other work on it. After an interruption, `python3 takeover/take_over.py status` says what's done and what's next. It's new and hasn't been used on a real app yet.

## Putting an app online

A new app has no home on the internet until this is done. Until then the crew builds and checks features, tries them on your computer with made-up data, and your final card says that nothing goes live. Hosting usually costs money each month.

1. Tell the Product Owner what you want. The Release bot proposes hosting, with its monthly cost, in the first plan brief. You say yes or no there.
2. The Release bot does the set-up tickets in the first milestone, one at a time, from `templates/ci/`:
   1. the automatic checks and GitHub's rules for the branches;
   2. hosting;
   3. the five deploy-contract scripts and the pipelines;
   4. both copies of the app, with their secrets, backups and monitoring.

   As each copy goes online, it fills in `[environments]` in the profile and updates `project.md` and `ops/environments.md`. Anything that needs your account or card comes as a **Set-up step** card. Press Done when you've done it, and the ticket carries on.

### Test accounts

The Monitor uses your app the way a user would, with a test account on each copy. A **Set-up step** card asks you to sign in once, as the test account, in Orca's browser: to the private copy when it's set up, and to the live app after its first release. The crew's checks use that sign-in, and no bot ever handles the password. If it's signed out, the Monitor tells the Project Manager, who has the card sent again.

This hasn't been tried yet. Check that the Monitor can use your sign-in before you rely on it.

### Wire the alerts

The Release bot does this once production is online. The first command needs a GitHub connector on the Monitor (you add it in the bot's settings); without it Orca refuses the rule. Look at `orca automations list` first, so none is made twice.

```sh
orca automations create --name <project>-monitor-live-checks --bot Monitor \
  --on "<workflow-failure event> in=<repo>" \
  --prompt "Live checks failed, <project>. Follow your soul: judge severity, ask Release to undo if P0/P1. Project facts: <project>/.crewcontrol/project.md"
orca automations create --name <project>-monitor-daily --bot Monitor --trigger daily --time 09:00 \
  --prompt "Daily walk-through of production, <project>, with the test account. Report to ProjectManager. If this week's report isn't there yet, do the weekly work too. Project facts: <project>/.crewcontrol/project.md"
```

`orca automations trigger-options` lists the event for a failed workflow run. That it wakes the Monitor hasn't been tried yet.

The daily check runs on a plain schedule, with no script in front, so it always wakes the Monitor. The first one each week also covers the weekly work: the Monitor's report, and Release's check that staging still matches production, whose result goes in that report. That needs no automation of its own.

Connect the error tracker and the uptime service to a Monitor webhook automation.

### Rehearse the undo

Before real users depend on the app, push a deliberately broken change to staging and confirm it's undone automatically. Staging can be undone by hand only after the app's first release, because GitHub starts that workflow only once it's on `main`. Until then the automatic undo is the only one. Then release one real feature and watch the 30-minute window end in **It's live**. After that, tell the Product Owner "undo the last release". Does the version before it come back, and does the Architect get asked for the fix?

## Before you leave the crew on its own

Stopping, power cuts, bugs and cancelling have never been tried with live bots. Try them on a practice app first, and don't leave the crew working unattended until the first one passes.

1. **Power cut.** While a ticket is being built, force-quit Orca (⌥⌘Esc on a Mac, Task Manager on a PC), open it again and touch nothing for 40 minutes. The ticket should carry on with **one** worker: `orca orchestration worker-list --json` shows them. Then do it once for real: hold the power button until the computer goes dark, switch it on and sign in.
2. **Stop and start.** While a ticket is being built, tell the Product Owner "wrap up". It should say when it's safe to stop, and where each idea stands. Quit Orca, open it and say "start up". Then try "stop now", during a build and during a review. Nothing should be lost or done twice.
3. **A bug.** Report something that used to work. The fix should reach `develop` with no design to approve, and still ask for your final OK.
4. **Cancel.** Cancel an idea while it's being built. Its workers should stop and its pull requests close, with the branches still there.

## Everyday use

| You want to | Do this |
|---|---|
| Start something new | Open a chat with the Product Owner. One chat per idea works best. |
| Know what's happening, or what needs you | Ask the Product Owner, in any chat |
| Watch the crew at work | Tell the Product Owner "show crew view". You get a live page, which stays on until you say "close crew view" or the computer restarts. It only reads, and uses no AI. To watch from your phone, which needs the crew on a Mac, say "show crew view on my iPhone" and scan the code. |
| Report a bug | Tell the Product Owner what's wrong, in your own words. There's no design to approve. You still give the final OK before the fix goes live. |
| Change your mind | Say what should be different, while it's being built or on the final card. Work on that idea is parked, it goes back to the design, and nothing goes on until a new plan is approved. |
| Cancel something | Tell the Product Owner, at any stage. It checks that you mean it, then has the work stopped and cleaned up. Nothing is deleted. If it's on staging, the Release bot takes it back out. If it's already live, taking it out is a new idea. |
| Wrap up, to turn the computer off later | Tell the Product Owner "wrap up". Nothing new starts, work in review finishes its current step, and the rest is saved. It aims for 30 minutes. Wait until it says it's safe to stop. |
| Stop now | Tell the Product Owner "stop now". Everyone saves what they have and stops. A review that was under way starts again from the beginning later. |
| Start up | Open Orca and tell the Product Owner "start up". It tells you where each idea stands. The crew looks twice, 5 minutes apart, and restarts whatever isn't moving by itself. |
| Carry on after a power cut | Switch the computer on, sign in, and open Orca if it didn't open by itself. That's all on a Mac. On a PC, also [start Ubuntu in Orca](windows.md#after-a-restart). The roll calls get things moving, usually within 40 minutes, or up to 80 for designs, plans and reviews. A step that was cut off may start again. If a record was cut off while it was being written, the Product Owner may ask you one question again. |
| Keep one project stopped | Tell the Product Owner to pause that project. The Project Manager sets `paused = true` in its profile, and nothing else. "Start up" doesn't change that: say "un-pause it" when you want it back. Undo still works. |
| Change a limit | Tell the Product Owner which one, and to what. The Project Manager changes only that setting, on your exact words. |
| Stop releases only | Tell the Product Owner to pause releases. The Project Manager sets `releases_paused = true` in the project's profile, and nothing else. Work continues up to staging. Undo and quick fixes still work. Say "resume releases" when you want them back. |
| Undo the last release | Tell the Product Owner "undo the last release". No other steps, and it works even while the crew is stopped. The version before it comes back. The crew then fixes the feature, and it comes back to you for a new final OK. |
| Build something big | Tell the Product Owner, as with any idea. It's built in milestones. You give each one's final OK. You only see a milestone's plan when it raises a real question for you. When one is live, the next is planned without you asking. |
| See where the tokens go | Tell the Product Owner. The Project Manager reads Codeburn's spend by session and project, and plan usage from `orca account list --json`, then proposes changes to models, effort, batch size and crew size. Nothing changes until you agree. |
| Change how the crew works | Add it to [ideas.md](ideas.md) |

**While the crew is off, nobody responds to problems in your live app.** That goes for wrap up, stop now and a power cut.

Leave **Resume running chats on restart** on in Orca (Settings → Chat UI). Without it, every interrupted chat has to wait for the roll call.

### The gate for tests

Off until you switch it on (D-100). Until then the bots follow today's rules: the new ones say themselves that they count only while it's on. Tell the agent in this folder:

- **"Switch on the gate for tests",** or "off". Both count from the next test on, and nothing that is running is stopped.
- **"Compare the tests before and after the gate".** It runs `python3 scripts/room_report.py <app folder>`, best after two working days with it on. It counts only the time when the gate was really off or on, and shows rates, because the two sides are seldom equally long. The app's full checks were recorded before the gate too, so there's no need to wait a day before you switch it on.
- **"Is the gate for tests on?"** It runs `python3 scripts/room.py status`.

If builders are often told "not now" while the computer has little to do, look at the load in `~/.crewcontrol/heavy/answers.jsonl`. The numbers are at the top of `scripts/room.py`.

## Moving

For the agent. The person's side is in [SETUP.md](../SETUP.md#later). Nobody has done this yet, so check each step.

Full paths are written in four places: the bots' souls, `.local/projects.md`, each app's `.crewcontrol/project.md`, and the automations. An automation with an old path fails quietly and wakes nobody, so stalled work is no longer noticed. `./setup` finds the review sweep and the roll calls that use another CrewControl folder, and gives the commands to remove them. Ask for the person's yes first. If that other folder is still in use, find out which of the two the crew should run from before you remove anything.

**To another computer**

From a Mac to a Windows PC, or back, nobody has tried. An app for iPhone, iPad or Mac can't be built or checked on a PC. Paths differ too: a home folder is `/home/<name>` in Ubuntu.

1. On the old computer, the person tells the Product Owner "wrap up", and waits until it says it's safe to stop. That also puts unfinished work on GitHub.
2. On the old computer, after the person's yes, remove the crew's automations. `orca automations list` shows them, and `orca automations remove <id>` takes one away.
3. On the new computer, follow [SETUP.md](../SETUP.md) until the crew is ready. Connect the same Linear workspaces.
4. Get each app from GitHub into its folder. Then copy over this folder's `.local/` and each app's `.crewcontrol/`. Git doesn't carry either.
5. Change the old paths in `.local/projects.md` and in each `.crewcontrol/project.md`. Do this before step 6, which refuses an app whose `project.md` names another profile. Until it's done, `./setup` says the crew can't work on the app.
6. For each app, run `orca repo add --path <project folder>`. Then run `new_project.py` ([Setting up an app](#setting-up-an-app)) again with the same folder, name and repository. It keeps every file and prints the automations with the new paths. Create those, and the Monitor's ([Wire the alerts](#wire-the-alerts)) if the app is live.
7. The old chats are gone. For each unfinished idea, the person opens a chat with the Product Owner and names the idea, so the crew's questions come to that chat.
8. Run `./setup`. It should start with "The crew is ready". Then the person says "start up".

**This folder, to another place on the same computer**

The chats stay, and so do the apps' own folders.

1. The person tells the Product Owner "wrap up", and waits until it says it's safe to stop.
2. Move the folder, with its `.local/`. Add it to Orca again in the new place, and carry on in a chat there.
3. Run `./setup --yes`. It puts the new path in the souls.
4. In each app's `.crewcontrol/project.md`, change the old CrewControl path, on every line that has it. Do this before step 5, even if `./setup` names the automations first.
5. Run `./setup`. After the person's yes, remove the automations it lists. For each app, run `new_project.py` ([Setting up an app](#setting-up-an-app)) again with the same folder, name and repository, and create the three automations it prints. The Monitor's can stay.
6. Run `./setup` again. It should start with "The crew is ready", and say that the regular checks run from this folder. Then the person says "start up".

## Giving the crew to someone else

**If you got the crew from its public GitHub page, just give them that address.** The rest of this section is for a changed copy of your own.

Don't give them your own repository or its address. A clone brings the whole history along, and that may hold private details. Files marked `export-ignore` in `.gitattributes` are left out of an export only, not out of a clone.

Make a clean copy, from committed work:

```sh
python3 scripts/share_copy.py <new folder>
```

It leaves out the private files and the history, and signs with nobody's name. It puts nothing online. It stops, and copies nothing, when it finds:

- this computer's home folder or user name, or git's name or email;
- anybody's key, email address, home folder or ticket number;
- a word from `.local/private-words.txt`, also inside a longer word;
- a file that isn't plain text, because it can't be searched. Pictures listed in `scripts/pictures.sha256` may go along, because somebody looked at them. For a new or changed picture, look for anything private in it, then update its line: `shasum -a 256 <picture>`;
- work that isn't committed, new files included.

Make `.local/private-words.txt` first, with one on each line: your names, your company, your other apps. Without it the script stops. Nothing to keep private? Add `--no-list`. In a git worktree it uses the main folder's list.

Put that folder on GitHub if the person agrees. The other person always gets its GitHub address, never the loose folder: updates come through it, by themselves too. They follow SETUP.md. For a new version, run it again with the same folder, push to `main`, and make a release. They get it by themselves. A new repository may need its Actions switched on for that.
