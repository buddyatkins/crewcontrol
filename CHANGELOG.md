# Changelog

Newest first. Each entry names the decisions it applies.

## 2027-01-01 · OpenAI can do the small checks on what it coded, if you choose it (D-115)

- With `codex_readers_for_codex = true` under `[models]`, the readers of a ticket that Codex coded run on OpenAI models too, never on one that wrote it. Claude still gives the verdict. It saves most of what those reviews take from Claude's plan, and the small checks may miss a bit more. Off by default.
- **Do this:** run `./setup --yes`, because the instructions of the Reviewer changed. To switch it on, follow [the guide](docs/codex.md#codex-reads-what-it-coded-d-115).

## 2027-01-01 · Failed checks are counted however large the change (D-114)

- A change with more than 250 commits no longer blocks every start on its ticket, for example after the newest `develop` was merged into a feature. The versions of its own branch are looked up one by one, because GitHub doesn't list them all. The limit on tries stays the same.
- **Do this:** run `./crew-view` again if the page is open.

## 2027-01-01 · A free builder place is noticed (D-113)

- A ticket that could have started, while a builder place stood empty, is now reported to the Project Manager, who starts it beside the others. Before, one busy ticket could make all the others wait. Tickets that depend on unfinished work, are on hold or wait for you aren't reported.
- **Do this:** run `./setup --yes`, because the instructions of the Project Manager changed. Run `./crew-view` again if the page is open.

## 2026-12-31 · Clearer rules for waiting, cards and tickets (D-112)

- A worker that asks now ends its turn and is woken by the answer, and the coordinator answers instead of replacing it. A Blocked card says what you lose by leaving it, and why the team can't settle it. Tickets say what happens when something fails or the signed-in person changes, and the judge reports the minutes it spent.
- **Do this:** run `./setup --yes`, because the instructions of the Builder and the Reviewer changed.

## 2026-12-31 · The app is tried in the simulator you chose (D-111)

- Trying an app on "iphone" or "ipad" no longer opens whichever device Apple picks. It opens the simulator set in the app's picture settings, and otherwise says what can be used.
- **Do this:** for each app that needs Xcode, have the simulators for iPhone and iPad added to those settings. Until then, a try that names no exact simulator is refused.

## 2026-12-29 · Failed checks are counted in large changes too (D-110)

- A change with more than 100 commits no longer blocks every start on its ticket. Failed versions are counted up to the 250 commits that GitHub lists. In a change of any size, failures of other work that was merged into it no longer count.
- **Do this:** run `./crew-view` again if the page is open.

## 2026-12-29 · Readers drawn at random run on OpenAI, if you choose it (D-108)

- With `random_codex_readers = 2` under `[models]`, a script draws two readers for every review round and runs them on the matching OpenAI model. The judge stays as it is, and Codex never reads its own code because of the draw. Off by default.
- A reader on Codex can't open GitHub, so the Reviewer now puts the pull request's description in its brief.
- **Do this:** run `./setup --yes`, because the instructions of the Reviewer changed. To switch the draw on, follow [the guide](docs/codex.md#readers-drawn-at-random-d-108).

## 2026-12-29 · An approved part frees the staging place (D-107)

- In an app that isn't online yet, the next finished feature can go to staging once you've said yes to a part of the one before it, while its next part is built. That next part takes the place again when it's there, and needs its own final OK. What you reopened or cancelled, or what was undone, keeps the place.
- **Do this:** run `./setup --yes`, because the instructions of the Project Manager changed. Run `./crew-view` again if the page is open.

## 2026-12-29 · Every bot keeps its own chat small (D-106)

- Every bot's chat is now shortened by itself at about 145,000 tokens. Before, the Product Owner, Designer, Architect and Reviewer had no limit. Long command output goes to a file, and long reading to a helper with a chat of its own.
- **Do this:** run `./setup --yes`. Then close Orca and open it again at a quiet moment, so that open chats take on the limit.

## 2026-12-29 · The easy team first, if you choose it (D-105)

- With `step_up = true` under `[models]`, the easy team builds rounds 1 and 2 of every ticket. After the Architect's look the medium, high and strongest team get a round each, and only then does it come to you. Reviews stay as strong as they were. Off by default.
- **Do this:** to switch it on, take out any `builder_worker` lines that give two levels the same worker, and refresh the bots' instructions with `./setup --yes`. Run `./crew-view` again if the page is open.

## 2026-12-28 · Review verdicts check the latest target commit (D-102)

- The Reviewer can post a Codex verdict tested with the latest target commit even when other work landed there since the pull request was last updated. The Reviewer checks both commits before and after posting.

## 2026-12-28 · Crew view shows each ticket once

- When two plans list the same ticket, it appears under the plan that created it if possible. Crew view skips comparison tables without a Title column.
- **Do this:** run `./crew-view` again if the page is open.

## 2026-12-28 · Crew view shows what each robot runs on

- A robot's shoulder shows the mark of Claude or ChatGPT. Its tool gets better with the level: a hammer on low, a rocket hammer on high. Point at a robot to read it in words (D-104).
- **Do this:** run `./crew-view` again if the page is open.

## 2026-12-28 · Corrections at capacity (D-103)

- A follow-up can use its ticket’s verified place even when an emergency quick fix has put the crew over capacity. New ordinary tickets still wait.

## 2026-12-27 · Optional Codex review at the Claude limit (D-102)

- [Opt in](docs/codex.md) for independent Codex readers and judge on Codex tickets without Xcode. The Claude Reviewer runs the full check and posts the verdict. Crew view shows who checked each ticket. Off by default.

## 2026-12-27 · Optional Codex coding (D-101)

- [Switch one app on](docs/codex.md) to have Codex code tickets marked as needing no Xcode. Codex commits locally. The Claude Builder publishes over HTTPS. Claude checks the work and takes over if a ticket needs Xcode after all. Crew view shows who coded each ticket.
- Off by default. Refresh the Architect, Builder and Reviewer instructions with `./setup --yes`. With the Xcode lock, verify the Codex starter before enabling the profile setting.

## 2026-12-26 · Every test asks first whether the computer has room (proposed)

- A small program answers, without AI, from what is running and how busy the whole computer is. Reviews go first. A builder is told "not now, keep coding", for about 15 minutes at most. Tests of less than 10 seconds need no answer (D-100).
- **It's off until you switch it on,** and until then the crew tests by today's rules. Tell the agent "Switch on the gate for tests". "Switch off" brings back the queue as it was.
- The queue now writes down when each run started, how long it waited and how busy the computer was, so that before and after can be compared.
- **Do this:** run `./setup --yes`, because the instructions of the Project Manager and the Builder changed.

## 2026-12-26 · An update of the crew's rules doesn't take the staging slot

- A pull request that changes only the crew's block list in an app, with no feature behind it, no longer stops the next feature from going to staging, and the roll call and crew view show it as finished. No `staged` line is needed. Everything else takes the slot as before (D-099).
- **Do this:** run `./setup --yes`, because the instructions of the Project Manager changed.

## 2026-12-26 · No false alarm about an app's block list

- Whether an app has the newest list of blocked actions is now read from GitHub, where the workers get it, and not from the app's folder on this computer (D-097).

## 2026-12-26 · The crew updates itself

- Improvements are collected and go out together, as a release on GitHub, every Monday or when the owner says so. There's none when nothing is new, or when the tests fail (D-098).
- Once an hour each crew looks for a new release, and takes it when the crew is quiet, or after a day. It never overwrites changes of your own. The Product Owner tells you only when something stays in the way (D-097).
- **Do this once:** tell the agent "Update the crew", and then "Set up the crew". It switches the automatic updates on.

## 2026-12-26 · Plan usage may be 11 minutes old

- The crew no longer pauses for a moment every five minutes because "plan usage is unknown". That one figure may now be up to 11 minutes old when the crew decides, and the snapshot says when Orca read it. Every other reading keeps its 5 minutes, and the cap stays the same (D-096).

## 2026-12-26 · The crew can run on a Windows PC

- It runs in Ubuntu inside Windows (WSL2), with Orca in Windows. The guide is `docs/windows.md` (D-094).
- **Not tried on a real PC yet,** only tested on Linux. Apps for iPhone, iPad and Mac, and crew view on an iPhone, still need a Mac.
- An optional part can say on which systems it works. The parts for Apple apps aren't offered on a PC.
- The block list refuses more ways to push to a shared branch, to merge and to change a GitHub project, and the programs of Windows. It still catches slips only.
- **Do this, also on a Mac:** run `./setup --yes` for the new block list, and `python3 scripts/install_bots.py block <project folder>` for each app. Commit the file that writes.

## 2026-12-26 · Less work for the processor: one look at the screens, and an end for runs that hang

- The judge walks a ticket's screens on one device, looks at the others once, and reads the tested lines from the full check. The full check, the whole feature's walk and every check of safety and private data stay as they were (D-095).
- A heavy run is stopped after 60 minutes with the programs it started. `--minutes` gives it less or more time: 10 for the judge's own tests, 180 for a full check that runs as one command. Containers stay on, so whoever starts one names it and removes it.
- The crew's fence refuses a `find` through the whole disk or home folder, and the rules forbid every other such search.

## 2026-12-26 · A simulator that starts has the queue to itself

- A start waits until other heavy runs have ended, and none begins until the simulator has settled. Both waits have a limit, and whoever reaches it goes on and says so (D-092).
- Trying the app several times in a row works again. Apple's service refused the later tries, because they all had the same session name.

## 2026-12-26 · Signing the crew's helper waits for Apple's question at the right moment

- The first real signing put everything back, because Apple's service asks when the helper opens a project, not when it connects. Both commands for the approval now do that (D-089).
- Signing leaves today's permission for the crew's copy of the app alone until the helper is allowed, and gives it back for 24 hours if it gets lost.
- They keep what happened in a file in `.local/`, so the owner doesn't have to copy the window.
- Part 2 of the short test knows a signed helper as the crew's own.
- The tests' stand-in for Apple's service has a name of its own. Under the real name it could stop a real turn.

## 2026-12-26 · Each ticket gets a level, and the level picks the models

- The Architect rates each ticket low, medium or high by how hard it is. Easier ones are built and reviewed by cheaper models, so more fit in the same plan (D-091, step 1).
- A ticket that fails its review moves up a level, and a fresh, stronger worker takes over. A change that touches sign-in, private data or stored data is always on high.
- The Reviewer now runs on Sonnet and only runs the review. A new worker, the judge, tries to break the change, runs the full check and gives the verdict, always on Opus.
- In a later round only the readers that are still needed look again. A finished feature always gets a high review.
- A ticket without a rating counts as high, so work that is under way carries on.
- **Do this for an existing app, at the same moment, with the crew stopped:** in its settings, take `builder_workers` and every `reader_…` line out of `[models]`, and change `reviewer` to `claude claude-sonnet-5-6 medium`. The lines for each level are in `examples/profile.toml`; without them the standard models count. Settings in the old form are refused, and nothing starts.
- **Then** run `./setup --yes`, because the instructions of the Architect, the Builder and the Reviewer changed, and set the Reviewer in Orca to Sonnet 5.6 with medium effort.
- Not tried live yet.

## 2026-12-26 · Crew view shows how busy the Mac is

- Three small dials beside the spend, on the iPhone too: processor, memory and disk. Point at them, or tap, for the last hour (D-093).
- A dial turns red only when the Mac really runs short, and the panel says of what.
- **To see it:** run `./crew-view` again.

## 2026-12-26 · Optional parts, so the crew fits any kind of app

- What only some apps need is now an optional part in `components/`: looking at a website, building Apple apps, a rough page early, and the lock for Xcode. An app has none until its owner says yes (D-090).
- The Product Owner notices what fits, asks, and guides the owner through the set-up one step at a time. Any bot can suggest a part to it.
- A rough page early works for any app with a screen. Tickets then say "Screen: yes" or "no".
- The rules for Xcode, simulators and Swift are out of the workers' and the Reviewer's general instructions. Only an app with those parts gets them.
- **Do this:** run `./setup --yes`, because the instructions of the Product Owner, the Architect and the Reviewer changed.
- **Do this for an existing Apple app, at the same moment:** `python3 scripts/components.py set <profile> apple on`, and with the Xcode lock also `one-xcode on`. Without it, its workers don't get those rules.
- Not tried live yet, and not on a website.

## 2026-12-26 · Apple's approval for the crew's helper can last

- One command signs the helper with the owner's developer certificate, puts it in, and has Apple's service allow it and the crew's copy of the app without an end date. If anything fails, it puts the helper from before back. Nothing changes until the owner runs it (D-089).
- **It protects less than the daily approval.** Another program signed the same way would be let in too. `--back` returns to the strict way.
- The command for the unsigned helper now really renews an approval that still counts. Before, it said it was done and had renewed nothing.

## 2026-12-26 · An idea with only set-up work ends when that is done

- When all of an idea's tickets are set-up tickets, all done and without a pull request, the roll call, the idea list and crew view show it as finished. Before, it stayed "ready for staging" with nothing to put there, and bots were woken for it again and again.
- A card of it that waits for the owner, or an answer nobody acted on, still shows. A new ticket opens it again.
- It isn't finished while a newly approved plan has no tickets, or when a piece that would have built something was cancelled and nothing took its place. Then the Project Manager asks about it.
- An idea that was live before and then gets only set-up work is live again afterwards.

## 2026-12-26 · The security rule counts in the Screens first trial too

- The trial's rules still asked for the security reader on every code change, and they win over the Reviewer's instructions. Now D-086 counts there too.

## 2026-12-26 · Paused on purpose looks different from stale

- Work that the crew holds on purpose shows as "Paused" in crew view, in a calm color, with the reason and since when. It's never red, and nobody is woken about it (D-088).
- `scripts/hold.py` records a hold on tickets, a feature or the whole project, with a time to look again. After that time whoever set it is reminded, and two hours later the hold covers nothing.
- An incident, a question for the owner and work that is really stuck show as before.
- **Do this:** run `./setup --yes`, because the instructions of the Product Owner, the Project Manager, the Builder and the Architect changed.
- Not tried live yet (T21).

## 2026-12-26 · Correctness on Codex whenever the Xcode lock allows it

- While the Xcode lock is on, a reader can run on another model, and it goes back by itself when the lock is off (D-087).
- The reader for tests runs with low effort.
- **Do this in an existing profile with the lock:** add `[models.with_xcode_lock]`, as in `examples/profile.toml`.

## 2026-12-26 · Cheaper readers, and security where it matters

- Four of the Reviewer's five readers run on Sonnet 5.6, with medium effort, or low for maintainability. Correctness runs on Codex `gpt-6.3-astra`, medium effort (D-086).
- The security reader looks only at changes that touch something sensitive, such as sign-in, private data or server calls, and at every finished feature.
- **Do this in an existing profile:** change its five `reader_` lines to match `examples/profile.toml`. With the Xcode lock, leave `reader_correctness` on Claude until Codex runs inside the fence (D-083).

## 2026-12-26 · Two screens under way at once

- In the Screens first trial, a second ticket for another screen may start once the first is in review. Still only one agent uses Xcode at a time (D-085).
- A ticket for a screen that can start goes before every other one, and one place is kept for it.

## 2026-12-26 · A check leaves your simulators and Apple's agent service alone

- The clean-up around an app check shuts down only a simulator that the check itself started, and Apple's agent service only when it came for the crew's own work. Before, it ended whatever came on meanwhile (D-081).
- What stays on for that reason is named in the check's output, also a simulator that came on a second time.
- No turn begins when macOS doesn't say what is running.

## 2026-12-26 · Screens first, not switched on

- The rules for a try-out are here: the Architect marks which tickets need Xcode, only those get the seat, and the owner sees pictures of a screen early (D-082).
- Codex agents of the crew can run inside the fence too. That takes one setting in Orca, which nobody has changed yet (D-083).
- The crew's Claude agents get the fence and the block rules in their own workspaces. The app and the owner's own chats in its folder stay as they are, and one command switches it on, proves it and undoes it (D-084).
- Outside the fence only what an app's facts name may run. An agent can't change its own settings, only the app's own folder of workspaces can be listed, and undoing it leaves every open chat its shell (D-084).
- Nothing changes for the crew until both are switched on.

## 2026-12-25 · One agent at a time in Xcode, not switched on

- The parts for a strict rule are here: a seat for the whole Mac with a line, a helper, a fence, a door and a watch (D-081). A short test decides whether they're used.
- The test doesn't start while something heavy runs, never stops anybody else's work, and counts only what it really measured.
- Nothing changes for the crew until then.

## 2026-12-25 · Crew view on your iPhone

- Say "show crew view on my iPhone" and scan the code that opens on the Mac. It can go on the Home Screen like an app (D-080).
- It only shows. It's off until you ask, and `./crew-view phone off` ends the link for good.
- Tried on a simulated iPhone. Not tried yet: a real one, and Tailscale for away from home.

## 2026-12-25 · Only the side that changed

- An app whose checks run on this Mac can be divided into sides, such as server and app. A ticket's full check then runs only the side it changes. The whole feature gets everything before it goes to staging, and so does anything that goes there directly, a quick fix and a release (D-079).
- A script decides from the changed files. The result on the pull request says what ran, and a pass of one side is refused into staging and production.
- Nothing changes for an app until its sides are written down.
- **After this update,** a passed check from before it has to be posted once more before a merge into staging or production. The Reviewer runs the same command, and the tests don't run again.
- The queue stops a run that tests in a simulator without `--exclusive`, or in two at once.
- Not tried live yet (T20).

## 2026-12-25 · Crew view: the Reviewer looks the papers over

- Inspectors that found a problem queue at the Reviewer's desk and hand over their papers. The Reviewer goes over each with a magnifying glass until it has decided. Meanwhile they act it out, or climb on each other's shoulders (D-078).
- Inspectors that are done move now and then, and the words under the title say how far the review is.
- A reader that was done could go back to "still reading", because Orca forgets it. Crew view now remembers.

## 2026-12-25 · Lighter testing

- A worker tests only what its own ticket changes. The Reviewer runs the full check at the end of each review, once per version (D-077).
- Tickets are light or heavy. Light ones are built side by side, heavy ones one at a time.
- App builds and simulators use the same queue as full checks. When tests fail while the Mac is overloaded, that's no failure and no pass: the check runs again, alone.
- Every full check's log now ends with how busy the Mac was.
- Not tried live yet (T19).

## 2026-12-25 · Long chats

- The Architect gets its own chat for each idea or bug, so one idea's planning no longer fills up another's (D-075).
- The Project Manager, Builder, Release bot and Monitor keep one chat, and read the crew's record again before every important step.
- Those four chats are shortened automatically at about 145,000 tokens, and every bot is told to check its instructions and the record after that (D-076). Run `./setup --yes` to get this.
- Not tried live yet: a chat that fills up (T17), and two ideas planned at once (T18).

## 2026-12-25 · Crew view: the five little inspectors

- The Reviewer's readers are small robots now. They play on its left while they read, and run to the right when they're done, with a green or red light. A red one says what it found, and brings the note back to the builder (D-074).
- After an update, run `./crew-view` again to see them.

## 2026-12-25 · Five readers and a score for every change

- The Reviewer now has five specialist readers: correctness, tests, maintainability, design and docs, and security. Each change gets the ones it needs (D-073).
- A script scores every change without AI: tested lines, complexity and copied code. The limits are in the profile, under `[quality]`.
- **Do this in an existing profile:** delete the `reviewer_second` line. The five readers have defaults.

## 2026-12-25 · New models

- The Product Owner, Designer, Release and the Builder's workers run on Opus 5.6, medium effort. The Architect and the Reviewer run on Opus 5.6, high effort, instead of Fable (D-072).
- Without Codex, the second opinions come from Sonnet, so they still use a different model.

## 2026-12-25 · Crew view is part of CrewControl

- Say "show crew view" to the Product Owner, or to the agent in this folder, and the live page opens (D-060). The guides say how.
- A shared copy can hold crew view's pictures (D-071).

## 2026-12-24 · Crew view: the Originals

- Each job has a fourth robot, an old wind-up one, that about one ticket in a hundred meets (D-069). Add `?rare` to the page's address to see them.
- Now and then a busy robot does something unexpected for a few seconds (D-070). Add `?antics` to the address to see it happen often.

## 2026-12-24 · Crew view: the robots are live, and it ships with the crew

- The page is now the full-page robot version (D-040).
- It shows the crew's own roll call, so it can't disagree with the Project Manager (D-043): how long each bot has worked, what's quiet or stale, bugs, quick fixes, cancelled and undone work, and a crew that is wrapping up or stopped.
- It says "Going live" only when that's proven.
- `./crew-view` starts it on any Mac with the crew installed (D-060).
- Each bot has a robot face for Orca, and the page uses the bots' own names (D-061).
- A picture of crew view opens the README and its own guide.
- One Linear project per feature (D-042) was dropped before it was applied. Each app gets its own workspace (D-055).

## 2026-12-24 · Crew view: how it links to the real work

- Decided: one Linear project per feature, run by the bots (D-042). Not applied yet.
- Proposed: the page shows only what Orca, GitHub and the crew's record prove (D-043). The plan is in `docs/crew-view/links.md`, updated for the save points work. Nothing is built.
- Added the idea of packaging CrewControl to share (I-044).

## 2026-12-24 · Crew view: six looks to choose from

- Added a design board with six styles, `docs/crew-view/mockups/looks-1.html` (I-043). The page itself is unchanged.
- Round two: ten more looks in block print and pixel art, `docs/crew-view/mockups/looks-2.html`. Much lighter on the computer.
- Round three: eight looks led by the Shop floor robots, with clean lines, walking and a handover, `docs/crew-view/mockups/looks-3.html`.
- Round four: one blended robot style, three robots per role, light and dark modes and six backgrounds, `docs/crew-view/mockups/looks-4.html`.
- Full-page version with the 24 robots, smooth walking and handovers, and an Auto/Light/Dark switch, in `docs/crew-view/mockups/page-2-src/` (D-040). It waits for the owner's approval; the page itself is unchanged.

## 2026-12-24 · Crew view: a relay

- Figures hand the work over (D-039). A clipboard stands for the ticket: the one who has it runs to the next step, the next one takes it, and the first hops off. The release line does the same.
- Compared three versions in `docs/crew-view/mockups/handoffs-1.html`.

## 2026-12-23 · Crew view is a real page

- Built the approved design as a live page in `crew_view/` (D-030, D-033, D-035). It shows Now and Project from the project's own records, moves as things change, and opens the right chat in Orca.
- Facts with no source are left out rather than guessed. The list is in `docs/crew-view/README.md`.
- `scripts/snapshot.py` also reads merge conflicts and dates from GitHub, for the page only.

## 2026-12-24 · Crew view knows the Product Owner

- Cards from the Product Owner show its name and open the chat of that idea (D-041). The new design and question cards have their own labels.
- An idea shows as being designed before it has a doc.

## 2026-12-24 · Taking over an app you already have

Not used on a real app yet.

- A developer who owns an app can bring it to the crew, after stopping other work on it. An agent looks first, asks for two yeses and organizes its tasks in Linear. Nothing is deleted (D-068).
- It's a separate part, in `takeover/`. Starting a new app works as before.

## 2026-12-24 · A tune-up of the whole crew

A check of every instruction, script and guide, then the fixes, then a second check by others. Not tried with live bots yet.

What you'll notice:

- **Changing your mind stops the old work,** also while it's being built. Before, pieces of the old version could still be built after you approved the new one (D-062).
- **Your own words are saved before anything else happens,** so a restart can't lose them (D-063).
- **An approved feature goes live before the next one takes its place** on the private copy. Before, the next one could block its release (D-064).
- **No card says "we'll go ahead on Friday" any more.** Nothing ever acted on that. Cards say what waits for you and what carries on (D-066).
- The final card has the link to try, what to sign in with, and what was decided for you. The plan card says what it costs in money. An app that isn't online gets a card that says so.
- You sign in once to each copy of an app with its test account. No bot handles the password.

How the bots work:

- The Reviewer holds a change back only for something that can really hurt someone, and says what, for whom and how to see it (D-065).
- The instructions now also say what good work looks like, not only the steps: for a design, a plan, a ticket, a review and a walk through the app.
- The Designer looks at the existing app before drawing a new part of it.
- Rare procedures have files of their own, and coding workers read their rules themselves (D-067).
- A conflict with newer work no longer uses up a review round. A cancelled check no longer counts as a failed one.
- The half-hourly check for waiting reviews leaves out changes that aren't ready.

The scripts:

- A typing mistake in an app's settings wakes the Project Manager. Before, the crew went quiet.
- `./setup` also reports an app that can't start because of its Linear settings.
- A build check needs a ticket. Bad files no longer crash the policy.
- A waiting undo is no longer dropped when a newer release comes in. An old pipeline run can't put old code on the private copy.
- New tests compare every command, ledger line and file named in the instructions with the code.

The runbook now holds only what you need. The guides say up front that the bots have full access to your Mac, and that putting an app online usually costs money.

## 2026-12-24 · A clearer README

- The README starts with what the crew does, how to get it and what to say to it. The files come last.
- The policy's commands and rules moved to `docs/policy.md`. The rules haven't changed.

## 2026-12-24 · Free to use

- CrewControl has the MIT license: anyone may use, change and share it.

## 2026-12-24 · Handoffs that led nowhere

- The Project Manager changes a limit, or pauses and un-pauses a project, when you ask for it. It changes only that setting (D-057).
- A review of all eight instructions closed the places where a bot waited for nobody: a whole feature that fails its check, a quick fix that was tested again, "Help me" on a set-up step, a cancelled set-up ticket, and your report that the app is broken when nothing is wrong.
- "Stop now" also reaches the Architect while it writes fix tickets.
- The Monitor's first daily check of the week also does the weekly report, and asks Release to check that staging still matches production. Nothing started either of them before.
- GitHub's rules no longer block a new feature branch or a quick fix. Checks aren't required when a `feature/*` branch is created, or on `hotfix/*`.
- Merge and worker commands in the instructions are complete now. The example profile uses `main`.
- Bots read an app's code and run its scripts from a fresh copy, because the project folder itself isn't updated after set-up (D-058).
- The pipeline makes the backup before a release, and now really stops if it fails. Before, the template would have gone live without it. The Release bot checks for it before and after (D-058).
- A live check that hangs is now undone like one that fails, and an old pipeline run can't put old code over a newer release.
- Not tried with live bots yet.

## 2026-12-24 · Set up the crew on any Mac

- The crew can be installed from its repository (D-056). Open it in Orca and say "Set up the crew". `./setup` shows what's done and the one next step.
- New guides: `SETUP.md` for the person, `AGENTS.md` for the agent, and `docs/crew.md` with the crew on one page. `crew.toml` is now the one list of bots and who messages whom.
- The Product Owner is the first bot you make. It offers the other seven.
- Shared files no longer hold one computer's paths or rules. A computer's own block rules go in `.local/blocked-actions.json`. The example profile is now `examples/profile.toml`.
- Each app gets its own Linear workspace, with one main ticket per idea and its work tickets under it (D-055). No Linear projects, and no labels to make. A profile that still names a Linear project is refused, with a note on what to change.
- Codex is optional: `new_project.py --no-codex` puts every bot on Claude.
- The Orca settings now go by their real names. Only three need changing on a new Orca.
- The runbook says how to move the crew to another computer, and how to give it to someone else.
- `scripts/share_copy.py` makes a clean copy for someone else. It leaves out the private files and the history, and stops if it finds a private detail, a file it can't search, or no list of private words. Share the copy's GitHub address, because updates need it.
- `./setup` leaves a bot that isn't ours alone until you say yes, and reports automations that point to an old folder.
- Not tried yet: the whole path on a Mac that never had Orca, moving an app, and the new Linear set-up with the live crew.

## 2026-12-24 · Save points, stop and start

- Every handoff is now a save point (D-044). If the computer stops at any moment, the crew finds where each idea and ticket was and carries on. A roll call every 10 minutes finds what has stalled, without using AI.
- You can tell the Product Owner to wrap up, stop now or start up (D-045). While the crew is off, nobody responds to problems in the live app.
- The Product Owner chases work until the plan is approved, and the Project Manager after that (D-046).
- Bugs go straight in, with no design approval (D-047). Your final OK before a fix goes live stays.
- An idea can be cancelled at any stage, and is cleaned up (D-048).
- Every bot uses Linear, through this computer's one sign-in (D-049). Linear is a copy: the ledger and GitHub decide.
- New projects only, for now, with a script that sets up the local side (D-050). Taking over an existing app is next (I-013).
- New scripts: `ledger.py`, `roll_call.py`, `crew_state.py`, `save_docs.py` and `new_project.py`. New template: `project.md`. The profile has a new `[linear]` section and a `stall_minutes` limit.
- After an undo, the Architect always gets the fix (D-051). Milestones are planned one at a time (D-052). A quick fix doesn't wait in line (D-053). The two dead ends after the Architect's call are closed (D-054).
- The Release bot's set-up of a new app has save points too, and starts with the automatic checks (D-050).
- Three reviews, on paper and in simulation, found 33 problems, some of them twice, and led to D-051 to D-054 and many smaller changes. A second check of the fixes found 17 rarer ones, also fixed. They're summed up in `docs/decisions.md`.
- Not tested live yet: T13 to T16, a real power cut, real updates to Linear, and putting a real new project online.

## 2026-12-24 · One contact: the Product Owner

- New eighth bot, the Product Owner (D-041). It is the only one that talks to the owner, with one chat per idea. It approves plans that match the design, and settles small questions.
- `scripts/idea.py` records which chat an idea belongs to, and lists where every idea stands. `scripts/card.py` has two new kinds, `design` and `question`.

## 2026-12-24 · Every review is asked for

- The Builder now asks for the first review too, not only re-reviews (D-038). A practice change had waited overnight because nothing woke the Reviewer.
- The review sweep is on for the practice project. GitHub event rules are gone from the runbook: Orca refuses them for our bots.
- The Builder starts tickets in its own run.
- T9 partly passed: pressing a card's button wakes the bot. T11 passed on the second try: a small feature went from request to merged with nobody relaying.
- The Architect no longer makes an orchestration run that nobody uses. The Project Manager settles follow-ups before it asks for the whole-feature check.

## 2026-12-23 · Merge rehearsal

- T10 passed: a refusal, a retest and a merge into `develop`, with nobody relaying (D-025).
- The block list now also covers `master`, which some projects use for production.
- The souls say that `main` and `develop` mean the profile's branches. The Reviewer now cleans up after its second-opinion worker.

## 2026-12-23 · No monthly dollar limit

- Dropped the monthly dollar ceiling (D-037). Spend is still shown. The Claude and Codex plan limits stay.

## 2026-12-23 · Live readings

- Two sessions built a live reader at the same time. They're now one, `scripts/snapshot.py` (D-036): it keeps the plain-words summary and adds stricter checks. It uses only the required checks, notices a change on staging that nobody recorded, tells builders from reviewers, and doesn't let a copied repository's branch pass for ours.
- The Builder names workspaces after their tickets.

## 2026-12-23 · Crew view: switching between the views

- Added a mockup that joins Now and Project into one page, with three ways of switching to compare.
- The owner chose Slide (D-035).

## 2026-12-23 · Every card is recorded

- Added `scripts/card.py`, which records each card when it's sent and when it's answered (D-034). All seven souls use it.
- The souls no longer send cards with a command that works only in Slack threads. Added phase 0 test T9 to check the replacement.
- Crew view's fitted design is approved (D-033).

## 2026-12-23 · Crew view fitted to CrewControl

- New mockups for both views, with all seven crews, a release line from staging to live, and incidents (D-033).
- The header shows only cards from the owner's Needs you list.
- Rewrote the crew view design, data and question documents to match. The approved originals are kept.
- Logged the missing record of cards sent and answered (I-041).

## 2026-12-23 · The crew can read its own status, and the block list is on

- Added `scripts/snapshot.py` (W7): one command reads spend, plan usage, workers, open changes, reviews, staging and incidents. Anything it can't read counts as blocked.
- Bots take a fresh reading before every policy check. The Architect records new tickets in the ledger (`tickets_created`), because a ticket the ledger doesn't know can't start.
- Bots have full access with a block list (D-032), which replaces pre-approved messages (D-031).

## 2026-12-23 · Second live test: review, fix, re-review

- T8 passed between the Builder and the Reviewer, so D-024 is accepted and phase 0's exit check is met.
- The bots run with full access, by the owner's choice. A short block list is proposed (D-032).

## 2026-12-23 · First live test: bots can message each other

- T7 passed between the Designer and the Architect, so D-023 is accepted.
- Messages between those two bots are pre-approved (D-031). The souls now say to type the plain `orca` command, because only that form is pre-approved.
- The installer no longer overwrites a backup made earlier the same day.

## 2026-12-23 · Owner approved all open decisions

- D-025 to D-029 are accepted. D-023 and D-024 are approved and marked `Testing` until T7 and T8 pass.
- D-011 to D-014 and D-017 to D-019 are accepted too, as recommended. No decisions are waiting for the owner.

## 2026-12-23 · Design draft 4: lessons from earlier use

- Bots hand off by direct message, and the `crew` room is only a record (D-023).
- Fixed a stall: nothing woke the Reviewer after a fix. The Builder now asks for a re-review, with a 30-minute sweep as backup (D-024).
- Changes are tested with the latest work, and retested if other work lands first. The policy refuses the merge otherwise (D-025).
- The Architect steps in after two failed reviews instead of three, and a fresh builder takes the last round (D-026).
- At most two heavy test runs at once, through a shared queue (D-027).
- New looks start with at least four directions (D-028), and tickets stay under about 1,000 lines (D-029).
- Added the approved crew view design (D-030). It isn't in shared copies.
- Logged the remaining ideas (I-032 to I-039).

## 2026-12-18 · Design draft 3: environments, releases and monitoring

- `main` is production and `develop` is staging, with feature branches off `develop` and quick fixes off `main`. G3 now happens on staging (D-015).
- Added the Monitor bot: scripted live checks, alerts, AI walk-throughs and a 30-minute watch window (D-016).
- Added the Release bot for set-up, shipping, undo and quick fixes (D-017). Only one feature waits on staging at a time (D-018). Undo is automatic, and quick fixes need one tap (D-019).
- Added the deploy contract, pipeline templates in `templates/ci/` and the environment sheet (D-020). Staging uses fake data and test-mode services (D-021).
- The policy now enforces the release rules (D-022).
- New cards: It's live, Incident, Quick fix and Set-up step.
- Logged the remaining gap-review items in the ideas inbox (I-002 to I-009).

## 2026-12-18 · Design draft 2 and runnable kit

- Recast the flow around the owner as product owner: three thumbs-ups, plain language, and no code review (D-004, D-008).
- Added the Project Manager bot, which replaces the Director. The Architect writes tickets and the Project Manager runs them (D-005).
- Added the escalation ladder: 3 rounds, then the Architect, then a Blocked card (D-006).
- Added the Architect's critic loop (D-007) and the size tracks (D-009).
- Added feature branches and guarded merges. Fixed the draft-1 claim that GitHub could require your approval on your own pull requests (D-010).
- Added the decision log, ideas inbox, build plan and runbook.
- Added the bot souls (`bots/`), which replace `prompts/`, and the handoff templates (`templates/`).
- Upgraded the policy engine to v2: five crews, models per role, a plan-percentage cap, round limits, a merge check and snapshot input.
- Added `scripts/install_bots.py` to propose the five bots and install their souls.

## 2026-12-17 · Design draft 1

- First design for CrewControl on Orca: Designer, Architect, Builder and Reviewer bots, with handoffs, a policy plugin and rollout phases (D-001, D-002, D-003).
- Updated the prompts, and added the watcher prompt.

## Before 2026-12-17 · Preview

- Offline policy preview (`crewcontrol.py`), draft prompts and the example profile.
