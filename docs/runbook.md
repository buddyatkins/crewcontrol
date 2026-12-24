# Runbook

Step by step, from nothing to a running crew. Each phase ends with an exit check, and the next phase starts only when that check passes. Record results in [decisions.md](decisions.md) (phase 0 tests).

The steps marked **(you)** need you in Orca's app. Everything else can be done by an agent in this repo.

## Phase 0 · Harden and test

### 0.1 Set up the crew (you, with an agent)

Follow [SETUP.md](../SETUP.md). Open this repository in Orca, tell an agent "Set up the crew", and do the steps it gives you. It covers the sign-ins, the eight bots, their instructions and Orca's settings.

`./setup` shows at any time what's done and what's next. [0.4](#04-the-eight-bots) is what it does for the bots.

**Exit check:** `./setup` starts with "The crew is ready".

### 0.2 Check this repo works

```sh
python3 -m unittest discover -s tests
```

All tests should pass.

### 0.3 Set up a new project

New projects only, for now. Taking over an app that already exists comes later (I-013), and the script refuses a folder with code in it. A README, a license or a `.gitignore` is fine. A GitHub repository that exists already must be private and completely empty.

You can ask the Product Owner for a new app instead of running this yourself. It follows the same steps.

```sh
python3 scripts/new_project.py <project folder> --name "Bill splitter" \
  --about "Splits a bill between friends" --repository owner/name \
  --linear-team APP --linear-workspace <id>
```

- **Linear** (0.5). Each app has its own workspace. If this app's is connected already, `orca linear team list --workspace all --json` shows its key and id. If not, choose a key and leave out `--linear-workspace`: the script then prints the steps for it. Nothing starts until the workspace's id is in the profile. Leave out both only if you don't want Linear.
- **No Codex?** Add `--no-codex`. Claude then gives the second opinions too.
- **Other branch names?** If the main branches aren't called `main` and `develop`, add `--production` and `--staging`.

Running it again doesn't change a profile that's already there.

It creates nothing online. On this computer it writes:

- an empty ledger and a facts file, `project.md`, in `<project folder>/.crewcontrol/`;
- the profile, `.local/<project>.toml`;
- a row in `.local/projects.md`, where the Product Owner starts;
- the block list, for the coding workers (0.4).

It never replaces a file, so you can run it again. Then it prints what's left, in order, with every command filled in:

| Who | What |
|---|---|
| Only you | Make the app's Linear workspace and connect it to Orca (0.5). The crew can't do that. |
| The Product Owner, after your yes | Fill in the Linear workspace's id, if it was new. Put the project on GitHub, add it to Orca, then turn on the automations (0.7). Last, switch the project on with `paused = false` |

**Putting it on GitHub** is one command:

```sh
python3 scripts/new_project.py publish <project folder> --profile .local/<project>.toml
```

It creates the private repository, commits only the set-up files (README, license, `.gitignore`, `.gitattributes`, block list), and makes the production and staging branches. The block list refuses pushes to those two branches, and this is the one exception (D-050). So it refuses a repository that is public, has anything in it, or isn't the one in the profile. It never overwrites anything. It also refuses if `.claude/settings.json` has anything in it besides the block list, because that could be a key. If it was cut off halfway, run it again.

**Adding it to Orca** is `orca repo add --path <project folder>`. Do it after putting it on GitHub: Orca refuses a folder that isn't a git repository yet. Without it, every build is refused.

The first ticket is the Release bot's. It adds the automatic checks (`ci.yml`) and GitHub's rules for the branches. Nothing can be merged without those checks. Hosting, and anything that costs money, comes to you as a **Set-up step** card.

| In the project on GitHub | Set to |
|---|---|
| Rules for `main` and `develop` | Pull requests only, require passing checks, block force-push and deletion |
| Rules for `feature/*` | Require passing checks, but not when the branch is created |
| Rules for `hotfix/*` | No required checks. Workers push to it directly, and the rules for `main` guard its pull request. |
| Any rule with checks | Leave "Require branches to be up to date before merging" off |
| Environments | `staging` and `production`, each with its own secrets |

Check the profile, `.local/<project>.toml`:

- plan usage caps;
- limits. It starts with one builder at a time. `max_heavy_runs` is how many full test runs this computer can take at once;
- models. `python3 crewcontrol.py models .local/<project>.toml` lists them.

Keep `paused = true` until phase 3. While a project is paused its crew counts as stopped, and the roll calls wake nobody.

### 0.4 The eight bots

`./setup` leads you through this (0.1). The bots are listed in [crew.toml](../crew.toml), and [crew.md](crew.md) says who does what.

1. **(you)** Make the `ProductOwner` with **New bot** in Orca. The first bot can't be offered: Orca refuses `--offer` outside a bot's chat (confirmed 2026-12-23).
2. **(you)** Paste the text from `./setup` in its chat. It runs one `orca bot create --offer …` command per bot. `python3 scripts/install_bots.py plan` prints them, with the default models. Add a profile to use that project's.
3. **(you)** Press **Create bot** on each card.
4. The agent runs `./setup --yes`. It installs the souls, with this folder's path filled in, and the block list (D-032). Souls that were there are backed up first.

**Bots that aren't the crew's** are never overwritten. If one has a crew name, rename it in Orca. Or, if its owner agrees, let the crew have it: `./setup --yes --replace <Name>`, repeated for each bot. Its old soul is kept as a backup. `install_bots.py install --yes` takes `--replace` too. Orca ignores capitals in names and the crew doesn't, so a crew bot called "designer" must be renamed to exactly "Designer".

**Nothing is installed** from a temporary copy of this repository (a git worktree), or when Orca doesn't say which bots it has. Use the main folder, with Orca open.

`python3 scripts/install_bots.py check` should say "up to date" for every bot. Leave the bots on Full access: they never stop to ask, and the block list refuses the actions that are hard to undo.

**Changed a soul?** Change it in `bots/`, never in Orca's folder, and run `./setup --yes`.

**Rules for this computer only** go in `.local/blocked-actions.json`, for example to protect another project's folder. Bots and projects get them on top of the shared list. They also end up in each project's `.claude/settings.json`, which goes to GitHub. So write a folder with `~/`, never as a full path: a full path has your user name in it.

```json
{"every_bot": ["Edit(~/path/to/another/project/**)"]}
```

Each project needs the block list too, because the Builder's coding workers don't get it from the bot. `new_project.py` adds it. If the list changes later, add it again, and commit the file it writes to the project:

```sh
python3 scripts/install_bots.py block <project folder>
```

### 0.5 Connect Linear (you, optional)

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

### 0.6 Open the `crew` room (you, optional)

Create a bot group room named `crew` with all eight bots. It keeps a record you can read. Handoffs are direct messages and don't depend on it.

### 0.7 Turn on the review sweep and the roll calls

Do this once for every project. `new_project.py` (0.3) prints all three commands with the paths filled in. If you write them yourself, use full paths, including the one to `python3` (3.11 or newer).

The checks use no AI. Each one wakes its bot only when it finds something.

**The review sweep.** The Builder messages the Reviewer for each new pull request and each fix. This sweep catches anything missed, every 30 minutes.

Don't add rules for GitHub events. Orca refuses them for a bot without its own GitHub connector, and the crew doesn't need one (D-038).

```sh
orca automations create --name <project>-review-sweep --bot Reviewer \
  --trigger "*/30 * * * *" \
  --precheck "<python3> <crewcontrol>/scripts/review_waiting.py <profile> <ledger>" \
  --precheck-timeout 120 \
  --prompt "Sweep: review open pull requests whose current version has no verdict and no review under way in the ledger. Project facts: <project>/.crewcontrol/project.md"
```

**The two roll calls.** Every 10 minutes they compare each idea and ticket with its last save point. They wake the Product Owner for work before a plan is approved, the next milestone's included, and the Project Manager for everything after it. A step has to look stuck twice, at least 5 minutes apart, because after a restart Orca first continues the interrupted chats by itself. If the same step stays stuck, the next wake comes after 20 minutes, then 40, then 80.

```sh
orca automations create --name <project>-roll-call --bot ProjectManager \
  --trigger "*/10 * * * *" \
  --precheck "<python3> <crewcontrol>/scripts/roll_call.py <profile> <ledger> --for ProjectManager --stalled" \
  --precheck-timeout 120 \
  --prompt "Roll call, <project>: something that is yours needs a push. Do what your soul says for the roll-call automation. Project facts: <project>/.crewcontrol/project.md"
orca automations create --name <project>-roll-call-ideas --bot ProductOwner \
  --trigger "*/10 * * * *" \
  --precheck "<python3> <crewcontrol>/scripts/roll_call.py <profile> <ledger> --for ProductOwner --stalled" \
  --precheck-timeout 120 \
  --prompt "Roll call, <project>: something that is yours needs a push. Do what your soul says for the roll-call automation. Project facts: <project>/.crewcontrol/project.md"
```

The checks ask GitHub and Orca, so they get 120 seconds. Orca's normal limit is 60, and a check that runs out of time wakes nobody.

Check all three with `orca automations list`: they should be enabled, with a next run. Running one by hand skips its check and always wakes the bot.

### 0.8 Run the phase 0 tests

| Test | How |
|---|---|
| T1 · room handoff | In `crew`, ask the Designer to post `@Architect ping test` on its own line. Don't post anything yourself. Does the Architect answer? Optional: nothing depends on it. |
| T2 · label handoff | Have one bot add the label `bot:Reviewer` to a test pull request. Does the Reviewer wake? |
| T3 · approve command | `orca orchestration --help`, and look for `approve` |
| T4 · previews | Ask the Reviewer to run the app and screenshot one screen with the Orca browser |
| T5 · workflow failure | Run `orca automations trigger-options` and find the event for a failed workflow run. Make a test workflow fail. Does it wake the Monitor? |
| T6 · webhook | Create a webhook automation for the Monitor, then send it a test alert |
| T7 · direct message | Ask the Designer to run `orca orchestration send --to bot:Architect --type handoff --subject 'Ping test' --body 'Reply to this message.'` Does the Architect wake and reply? |
| T8 · re-review | Have a worker push a second commit to a test pull request, then have the Builder send the re-review request. Does the Reviewer start a new chat for the new version? |
| T9 · cards | Ask the Project Manager in its own chat to send you a test Set-up step card and record it. Does it show in **Needs you**? Press a button. Does the bot wake, and does `python3 <crewcontrol>/scripts/card.py open <ledger>` go from one card to none? |
| T13 · pull the plug | On the practice project, while a ticket is being built: force-quit Orca (⌥⌘Esc), open it again and touch nothing for 40 minutes. Does the ticket continue or start again by itself, with **one** worker? `orca orchestration worker-list --json` shows the workers. Then do it once for real: hold the power button until the Mac goes dark, switch it on and sign in. |
| T14 · stop and start | While a ticket is being built, tell the Product Owner "wrap up". Does it say when it's safe to stop, and where each idea stands? Quit Orca, open it again and say "start up". Then do the same with "stop now", once during a build and once during a review. Is anything lost or done twice? |
| T15 · a bug | Tell the Product Owner about something in the practice app that used to work. Does the fix reach `develop` with no design to approve, and does it still ask for your final OK? |
| T16 · cancel | While an idea is being built, tell the Product Owner to cancel it. Do its workers stop and its pull requests close, with the branches still there? |

**Exit:** T7, T8 and T9 pass. If any fails, stop: the handoffs in design.md need a new mechanism (log a decision). The others only change details.

T13 to T16 need a ticket that is being built, so run them in phase 3, on the practice project. Don't leave the crew working on its own until T13 passes.

## Phase 1 · Dashboard

1. Take a live reading. It needs the ledger that `new_project.py` created (0.3).

```sh
python3 scripts/snapshot.py .local/<project>.toml <project>/.crewcontrol/ledger.jsonl
```

It prints the status and writes `snapshot.json` next to the ledger, in [the snapshot format](snapshot.md).

2. Build the read-only Orca plugin, with a status bar item and a panel. It has no hooks yet.

**Exit:** for a week, the panel matches what you see in Orca and GitHub.

## Phase 2 · Design and Plan

1. Tell the Product Owner about a **tweak**. For example: "I want the header blue instead of grey."
2. It brings you a short design. Give it a thumbs-up. It approves the plan itself if that matches the design.
3. Then do a **feature**: the full G1 → critic loops → G2.
4. Until phase 3, the Project Manager tracks the tickets but doesn't start builders. You can let it start one by unpausing builds in the profile once you're comfortable.

**Exit:** a real feature reaches G2, and you only talked to the Product Owner.

## Phase 3 · Build

1. Build the enforcing plugin hooks.
2. Set `paused = false`, `max_builders = 1`. Every policy check needs a fresh reading from `scripts/snapshot.py`, or it refuses.
3. Test it: try to start a second builder. It must be refused, with a reason in the panel.
4. Run T13 to T16 on the practice project (0.8).

**Exit:** an over-limit start is refused with a reason, and T13 passes: after a power cut, work carries on with one worker per ticket.

## Phase 4 · Review and acceptance

1. Turn on review, with the Codex second opinion.
2. Let one feature run from G2 to its acceptance pack. Don't relay anything between bots yourself.
3. Check the ladder: the round counts appear in verdicts, and the Architect gets pulled in after round 2, with a fresh builder for round 3.
4. Check the queue: start three full test runs through `scripts/heavy_run.py`. The third waits.
5. Check the merge guard: land one change while another waits to merge. The second is refused until it's retested.

**Exit:** a feature goes from G2 to an acceptance card without you relaying anything.

## Phase 5 · Release and monitor

1. **(you)** Pick the first project, set up as in 0.3, and tell the Product Owner what you want. The Release bot proposes hosting, with its monthly cost, in the first plan brief. Give it a 👍.
2. The Release bot does the set-up tickets in the first milestone, one at a time, from `templates/ci/`:
   1. the automatic checks and GitHub's rules for the branches;
   2. hosting;
   3. the five deploy-contract scripts and the pipelines;
   4. both copies of the app, with their secrets, backups and monitoring.

   As each copy goes online, it fills in `[environments]` in the profile and updates `project.md` and `ops/environments.md`. Anything that needs your account or card comes as a **Set-up step** card. Press Done when you've done it, and the ticket carries on.
3. **Wire the alerts.** The Release bot does this once production is online. The first one needs a GitHub connector on the Monitor (you add it in the bot's settings); without it Orca refuses the rule. Look at `orca automations list` first, so none is made twice.

```sh
orca automations create --name <project>-monitor-live-checks --bot Monitor \
  --on "<workflow-failure event from T5> in=<repo>" \
  --prompt "Live checks failed, <project>. Follow your soul: judge severity, ask Release to undo if P0/P1. Project facts: <project>/.crewcontrol/project.md"
orca automations create --name <project>-monitor-daily --bot Monitor --trigger daily --time 09:00 \
  --prompt "Daily walk-through of production, <project>, with the test account. Report to ProjectManager. If this week's report isn't there yet, do the weekly work too. Project facts: <project>/.crewcontrol/project.md"
```

   The daily check runs on a plain schedule, with no script in front, so it always wakes the Monitor. The first one each week also covers the weekly work: the Monitor's report, and Release's check that staging still matches production, whose result goes in that report. That needs no automation of its own.

   Connect the error tracker and the uptime service to a Monitor webhook automation (T6).
4. **Rehearse the undo.** Push a deliberately broken change to staging and confirm it's undone automatically. Staging can be undone by hand only after the app's first release, because GitHub starts that workflow only once it's on `main`. Until then the automatic undo is the only one. Then release one real feature and watch the 30-minute window end in **It's live**. After that, tell the Product Owner "undo the last release". Does the version before it come back, and does the Architect get asked for the fix?

**Exit:** a feature goes from G3 to "It's live", and the broken test release was undone without anyone stepping in.

## Phase 6 · Scale

- Move the bots to an always-on paired server.
- Raise `max_builders` one step at a time.
- Consider feature switches (I-003) once several features a week are waiting for staging.

**Exit:** spend per shipped feature is stable.

## Everyday use

| You want to | Do this |
|---|---|
| Start something new | Open a chat with the Product Owner. One chat per idea works best. |
| Know what's happening, or what needs you | Ask the Product Owner, in any chat |
| Report a bug | Tell the Product Owner what's wrong, in your own words. There's no design to approve. You still give the final OK before the fix goes live. |
| Cancel something | Tell the Product Owner, at any stage. It checks that you mean it, then has the work stopped and cleaned up. Nothing is deleted. If it's on staging, the Release bot takes it back out. If it's already live, taking it out is a new idea. |
| Wrap up, to turn the computer off later | Tell the Product Owner "wrap up". Nothing new starts, work in review finishes its current step, and the rest is saved. It aims for 30 minutes. Wait until it says it's safe to stop. |
| Stop now | Tell the Product Owner "stop now". Everyone saves what they have and stops. A review that was under way starts again from the beginning later. |
| Start up | Open Orca and tell the Product Owner "start up". It tells you where each idea stands. The crew looks twice, 5 minutes apart, and restarts whatever isn't moving by itself. |
| Carry on after a power cut | Switch the Mac on, sign in, and open Orca if it didn't open by itself. That's all. The roll calls get things moving, usually within 40 minutes. A step that was cut off may start again. If a record was cut off while it was being written, the Product Owner may ask you one question again. |
| Keep one project stopped | Tell the Product Owner to pause that project. The Project Manager sets `paused = true` in its profile, and nothing else. "Start up" doesn't change that: say "un-pause it" when you want it back. Undo still works. |
| Change a limit | Tell the Product Owner which one, and to what. The Project Manager changes only that setting, on your exact words. |
| Stop releases only | Tell the Product Owner to pause releases. The Project Manager sets `releases_paused = true` in the project's profile, and nothing else. Work continues up to staging. Undo and quick fixes still work. Say "resume releases" when you want them back. |
| Undo the last release | Tell the Product Owner "undo the last release". No other steps, and it works even while the crew is stopped. The version before it comes back. The crew then fixes the feature, and it comes back to you for a new final OK. |
| Build something big | Tell the Product Owner, as with any idea. It's built in milestones. You give each one's final OK. You only see a milestone's plan when it raises a real question for you. When one is live, the next is planned without you asking. |
| Change your mind on the final card | Say what should be different. It goes back to the design, and nothing goes live until you give a new final OK. |
| See where the tokens go | Tell the Product Owner. The Project Manager reads Codeburn's spend by session and project, and plan usage from `orca account list --json`, then proposes changes to models, effort, batch size and crew size. Nothing changes until you agree. |
| Change how the crew works | Add it to [ideas.md](ideas.md) |

**While the crew is off, nobody responds to problems in your live app.** That goes for wrap up, stop now and a power cut.

Leave **Resume running chats on restart** on in Orca (Settings → Chat UI). Without it, every interrupted chat has to wait for the roll call.

## Moving

For the agent. The person's side is in [SETUP.md](../SETUP.md#later). Nobody has done this yet, so check each step.

Full paths are written in four places: the bots' souls, `.local/projects.md`, each app's `.crewcontrol/project.md`, and the automations. An automation with an old path fails quietly and wakes nobody, so stalled work is no longer noticed. `./setup` finds the review sweep and the roll calls that use another CrewControl folder, and gives the commands to remove them. Ask for the person's yes first. If that other folder is still in use, find out which of the two the crew should run from before you remove anything.

**To another Mac**

1. On the old Mac, the person tells the Product Owner "wrap up", and waits until it says it's safe to stop. That also puts unfinished work on GitHub.
2. On the old Mac, after the person's yes, remove the crew's automations. `orca automations list` shows them, and `orca automations remove <id>` takes one away.
3. On the new Mac, follow [SETUP.md](../SETUP.md) until the crew is ready. Connect the same Linear workspaces.
4. Get each app from GitHub into its folder. Then copy over this folder's `.local/` and each app's `.crewcontrol/`. Git doesn't carry either.
5. Change the old paths in `.local/projects.md` and in each `.crewcontrol/project.md`. Do this before step 6, which refuses an app whose `project.md` names another profile. Until it's done, `./setup` says the crew can't work on the app.
6. For each app, run `orca repo add --path <project folder>`. Then run `new_project.py` (0.3) again with the same folder, name and repository. It keeps every file and prints the automations with the new paths. Create those, and the Monitor's (phase 5) if the app is live.
7. The old chats are gone. For each unfinished idea, the person opens a chat with the Product Owner and names the idea, so the crew's questions come to that chat.
8. Run `./setup`. It should start with "The crew is ready". Then the person says "start up".

**This folder, to another place on the same Mac**

The chats stay, and so do the apps' own folders.

1. The person tells the Product Owner "wrap up", and waits until it says it's safe to stop.
2. Move the folder, with its `.local/`. Add it to Orca again in the new place, and carry on in a chat there.
3. Run `./setup --yes`. It puts the new path in the souls.
4. In each app's `.crewcontrol/project.md`, change the old CrewControl path, on every line that has it. Do this before step 5, even if `./setup` names the automations first.
5. Run `./setup`. After the person's yes, remove the automations it lists. For each app, run `new_project.py` (0.3) again with the same folder, name and repository, and create the three automations it prints. The Monitor's can stay.
6. Run `./setup` again. It should start with "The crew is ready", and say that the regular checks run from this folder. Then the person says "start up".

## Giving the crew to someone else

Don't give them this repository or its address. A clone brings the whole history along, and that may hold private details. Files marked `export-ignore` in `.gitattributes` are left out of an export only, not out of a clone.

Make a clean copy, from committed work:

```sh
python3 scripts/share_copy.py <new folder>
```

It leaves out the private files and the history, and signs with nobody's name. It puts nothing online. It stops, and copies nothing, when it finds:

- this computer's home folder or user name, or git's name or email;
- anybody's key, email address, home folder or ticket number;
- a word from `.local/private-words.txt`, also inside a longer word;
- a file that isn't plain text, such as a picture, because it can't be searched;
- work that isn't committed, new files included.

Make `.local/private-words.txt` first, with one on each line: your names, your company, your other apps. Without it the script stops. Nothing to keep private? Add `--no-list`. In a git worktree it uses the main folder's list.

Put that folder on GitHub if the person agrees. The other person always gets its GitHub address, never the loose folder: "Update the crew" is a `git pull`, and that needs the address. They follow SETUP.md. For a new version, run it again with the same folder and push. They get it with "Update the crew".
