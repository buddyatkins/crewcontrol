# CrewControl on Orca

Draft 8 · 2026-12-24 · Visual companion: [design.html](design.html) · Decisions: [decisions.md](decisions.md) · Runbook: [runbook.md](runbook.md) · Set-up: [SETUP.md](../SETUP.md) · The crew on one page: [crew.md](crew.md)

## Summary

CrewControl turns Orca into a small software team for an owner who is **not** a software engineer. You talk to one bot, the **Product Owner**. It speaks for you to a staffed team that does the rest:

- a Designer turns your idea into pictures and a design;
- an Architect designs how to build it and writes the tickets;
- a Project Manager runs the work;
- Builders write the code;
- Reviewers check it;
- a Release bot puts it live;
- a Monitor watches it in production.

You usually give two thumbs-ups: the design and the finished result. The last one comes after you've tried the feature yourself on a live practice copy of the app. You hear from the Product Owner in between only when something needs you.

If the computer stops at any moment, the crew picks up from its last [save point](#save-points). You can also tell it to wrap up, stop now or start up. An app that already exists is taken over by a separate pipeline ([takeover.md](takeover.md), D-068).

The crew is installed from its repository: open it in Orca and tell an agent "Set up the crew" ([Setting up](#setting-up)).

Orca already supplies most of the machinery: bots, direct messages between them, event automations, orchestration runs, worktrees and plugin hooks. CrewControl supplies three things.

1. **Crew souls.** One `SOUL.md` per bot: its lane, inputs, outputs and what it never does.
2. **Handoff templates.** The documents that move work between stages, including the plain-language ones you see.
3. **Policy.** Crew-state, plan-limit, capacity, review-round, merge and release rules. The bots check them before they act. An Orca plugin that enforces them is planned, but not built yet.

## Part 1 · How it works for you

### Your role

You run the business. You decide *what* gets made and whether the result is right. The team decides *how*.

**You have one contact: the Product Owner.** Open a chat with it for each idea. It takes your words to the team, brings back designs and questions one at a time, settles small things for you, and can always tell you where everything stands. No other bot asks you anything.

| You do | You never have to |
|---|---|
| Shape ideas in a chat with the Product Owner, in text and visuals | Read code or review pull requests |
| Press 👍 **Looks right** on the design | Choose between technical designs |
| Look at a plan only when it changes what you get, grows, costs money or has a real question | Referee arguments between builders and reviewers |
| Try the finished thing on staging and press 👍 **Ship it** | Know what a branch, SHA or test is |
| Answer a **Blocked** card when the team truly can't decide | Watch the work happen |
| Say "wrap up", "stop now" or "start up", or raise a limit | Deploy, undo a bad release or watch error logs |
| Report a bug in your own words, with no design to approve | Chase a bot that has gone quiet |
| Cancel an idea, or change your mind about it, at any stage | Work out where things were after a power cut |
| Create accounts or pay for services when a card asks | |

**Who chases whom.** You never chase anyone. Until the plan is approved, the Product Owner chases the Designer and the Architect. After that, the Project Manager chases everyone: the Builder, the Reviewer, the Release bot, the Monitor, and the Architect when a ticket is with it. The Product Owner can still see everything, but it doesn't micromanage building (D-046).

**Plain-language rule.** Every message to you, from every bot, follows these rules:

- It describes what you will see and get, never how it's built.
- It contains no code, file names or jargon.
- When a choice is needed, it gives two or three options with a recommendation, and says what waits and what carries on.
- Silence is never a yes. No card says the crew will go ahead by itself. A question small enough to have a default is settled by the Product Owner, not asked (D-066).

### The pipeline

| # | Stage | Who | Produces | Your gate |
|---|---|---|---|---|
| 1 | Design | Designer, with you through the Product Owner | Design doc with mockups | **G1** 👍 Looks right |
| 2 | Plan | Architect, with its own critic | Technical plan and tickets, plus a one-page **plan brief** for you | **G2** The Product Owner approves it if it matches your design. Otherwise it asks you. |
| 3 | Build | Project Manager runs it; Builder codes | One pull request per ticket | Automatic (policy) |
| 4 | Review | Reviewer ⇄ Builder | A verdict on every pull request; two tries, then the Architect steps in | Only if blocked |
| 5 | Staging | Project Manager merges the feature into staging; Monitor checks it there | A **staging link** you can click, plus an acceptance pack | **G3** 👍 Ship it |
| 6 | Release | Release bot | The update goes live, with a backup first and plain release notes | Automatic after G3 |
| 7 | Watch | Monitor | Live checks for 30 minutes after release, then around the clock | Only if something breaks |
| — | Oversight | You | A plain answer whenever you ask | **G0** Wrap up, stop now, start up, cancel, limits |

The Architect's technical decisions are **not** yours to approve. The plan brief says in plain words what you'll get, how big it is and anything only you can answer.

**What the Product Owner may approve for you.** It approves a plan only when all of these are true. Otherwise you get a card with just the part that needs you.

- It covers every example in the design you approved, and leaves nothing out.
- Nothing you see or use changes beyond the design.
- It's no bigger than you were told.
- It costs no money and needs no new account.
- No stored data could be lost.
- It has no open question, or only small ones.

It may also settle small questions that the design already answers, or that you'd barely notice and could easily change later. It lists those on the final card. These always come to you: designs, the final OK, going live, money, limits, your users' data, dropping something, and anything that can't be undone.

### Sizes: from a color change to a new product

The Designer tags every design doc with a size, which sets how much ceremony the work gets. This is separate from a **ticket's level** (`low`, `medium`, `high`), which says how hard one ticket is and picks the models that build and review it (see [Levels](#levels)).

| | Tweak (`small`) | Feature (`regular`) | Foundation (`large`) |
|---|---|---|---|
| Examples | Color, copy, spacing | A new screen, setting or flow | A new product, a big rebuild |
| Design doc | A few lines and a screenshot | Full doc with mockups | Full doc, mockups, phased |
| Architect | One pass, one or two tickets | Plan plus up to 3 critic loops | Plan plus critic loops, split into milestones, planned one at a time |
| Your thumbs-ups | G1, then G3 | G1, then G3 | G1, then G3 per milestone. Plans that cost money or grow come to you too. |
| Acceptance | Before/after screenshot and a staging link | Acceptance pack and a staging link | Acceptance pack and staging link per milestone |
| Release | Same as features: staging, then live | Staging, then live | Live per milestone. The first milestone includes setting up both copies of the app. |

**Milestones.** You approve a foundation's design once. Tickets are written only for the milestone being planned. When one is live, the Product Owner asks the Architect for the next, until the last (D-052).

**Tickets and branches.** A tweak or bug with one ticket targets `develop`. With two, it gets a `feature/<slug>` branch, like a feature.

A bug isn't one of these sizes, because it has no design doc. See [Bugs and cancelling](#bugs-and-cancelling).

### Bugs and cancelling

**Bugs go straight in.** Tell the Product Owner what's wrong. It decides whether it's a bug, and you don't approve a design (D-047).

| What you report | What happens |
|---|---|
| It used to work, or an approved design or your earlier words say it should work that way | **A bug.** The Product Owner passes your words to the Architect, which writes a short plan with acceptance examples in place of a design doc, and one or two tickets. There is no plan brief and no critic. Then the normal path: build, review, staging. |
| Fixing it would change what you agreed to see | **A design change.** It goes to the Designer and needs your 👍. |
| The live app is down, or data is at risk | **An incident.** The Product Owner passes your words straight to the Monitor. See [When something breaks in production](#when-something-breaks-in-production). |

You still give the final OK (G3) before a bug fix goes live. Small problems that the Monitor finds by itself go to the Architect as bug tickets, as before.

**Cancel an idea at any stage.** Tell the Product Owner. It checks that you mean it, records it, and closes the idea's open questions. From then on nothing of that idea starts or merges. What happens next depends on the stage (D-048).

| Stage | What the team does |
|---|---|
| Design or plan, before the plan is approved | The Designer and the Architect stop. |
| Being built | The Project Manager has the Builder stop its workers and close the open pull requests with a comment. Branches stay and nothing is deleted. |
| On staging | The Release bot takes it back out. Nothing goes live until it has. |
| Already live | Removing it is a new idea. |

### Changing your mind

Tell the Product Owner what should be different, at any stage. Before you've said yes to the design, it simply goes back to the Designer. After that yes but before the plan is approved, the Product Owner records `design_reopened`, asks the Architect to save and stop, and sends the design update. After the plan's approval, building included, the old work stops first (D-062):

1. The Product Owner records `design_reopened`, tells the Project Manager "Design reopened: `<slug>`", and sends your words to the Designer as a design update.
2. The Project Manager posts the Builder "Park: `<slug>`", and the Release bot too if a set-up ticket of the idea is under way. If the Architect still owes a call or fix tickets, it tells it to save and stop. It leaves the idea alone until a new plan is approved (`g2_approved`).
3. You give the changed design a new 👍. The Architect then goes through every unfinished ticket: it keeps and corrects it, or records `ticket_cancelled` before it sends the plan. Something already merged and no longer wanted gets a ticket that takes it out.
4. Once the plan is approved, kept tickets that had started go on with "Carry on: `<KEY>`", and new ones start as usual.

Once it's live, a change is a new idea. The Architect goes through the tickets the same way for any plan it revises.

### Who makes the tickets? Do we need a project manager?

**The Architect writes the tickets. A Project Manager runs them.**

- **Writing tickets is engineering work.** Splitting a design into pieces that can be built separately, in the right order, without two builders editing the same file takes technical judgment. That belongs to the Architect, as part of the plan, and gets checked in the Architect's critic loops.
- **Running tickets is project management.** Someone has to:
  - start work in the right order and within limits;
  - notice stalls and get stuck work moving;
  - count review rounds;
  - merge finished pieces;
  - write the Blocked card when the team is stuck.

  Without a Project Manager, that job falls to you. The Architect shouldn't do it either: it should be free for the next design.

The Project Manager is a light, cheap bot (Sonnet). It runs everything between Builder and Reviewer without the Product Owner. When something needs you, it prepares the card and the Product Owner brings it to you.

### When the team gets stuck: the escalation ladder

Builder and Reviewer settle problems themselves. The ladder makes sure you hear about a problem only after the team has really tried.

**What blocks a change** (D-065). A blocker can realistically cause harm: you can't do what the ticket promises, data is lost or shown to the wrong person, or something that worked breaks. An unmet acceptance criterion always blocks. The verdict says what goes wrong, for whom and how to see it; without that it's a note. A gap in a test blocks only if a real bug could get through.

1. **Rounds 1–2: Builder ⇄ Reviewer.** If round 1 isn't a pass, the Reviewer returns `FIX` with concrete fixes. The same pull request is fixed and reviewed again. A ticket on level low or medium moves up one level first, and a fresh, stronger worker makes the fix. On level high the same worker does (D-091). Each verdict is numbered "round *n* of 2".
2. **After round 2: Architect decides.** If round 2 still isn't a pass, everyone stops patching and the Reviewer brings in the Architect. The Architect looks at the whole approach, not just the open problems, and makes the technical call:
   - change the approach;
   - split the ticket;
   - accept it with a follow-up ticket;
   - or drop the piece.

   If the call changes the work, a **fresh builder** gets one more round, on the strongest level: the one who was stuck doesn't carry on. If the Architect accepts the work as it is, the Reviewer checks the same version again, against that call (D-054).
3. **You get a Blocked card** only if one of these is true:
   - it is still failing after the Architect's call;
   - the problem is a *product* question that changes what you'd see or get;
   - a fix would go beyond the approved plan's size or spend.

   The Project Manager writes the card and the Product Owner brings it to you: what's stuck, why it matters to you, options with a recommendation, and what keeps moving while it waits. If the last round failed, the Architect turns your answer into a new ticket, and the old one is cancelled.

The same ladder applies to failing automated checks (`max_ci_attempts`, default 3). A version that only failed the [full check](#who-tests-what) counts there, not as a failed review. A `BLOCK` verdict skips straight to step 2. A critical security finding also goes to you at once as a security alert.

The round after the Architect's call is labelled "Round 3 (after Architect call)".

**The easy team first (D-105).** An app can choose this with `step_up = true` under `[models]`. The round then picks the coding worker, whatever the ticket's level, quick fixes included:

| Round | Coding worker | If it isn't a pass |
|---|---|---|
| 1 | `low` | The same worker fixes it |
| 2 | `low` | The Architect decides, once per ticket |
| 3 | `medium`, fresh | On to round 4 |
| 4 | `high`, fresh | On to round 5 |
| 5 | `stuck`, fresh | Blocked card to you |

- The review keeps to the ticket's own level, as in the steps above, and to "stuck" from the Architect's call on. Every new version after the call gets all of its readers.
- A `BLOCK` goes to the Architect at once, also after an earlier call. After a call the ticket goes on at round 3, or at the next round if it was further.
- Failed checks don't change the team. After the call there may be three more of them instead of one.
- Verdicts are numbered "round *n* of 5". `crewcontrol.py check` prints the round and the worker.

A `FIX` found in a retest, on a version that had already passed, isn't a failed review (D-065). It says "Found in a retest", keeps its round number, and the same worker fixes it.

### Two copies of your app

Every project runs as two identical copies on the same hosting.

| | **Production** | **Staging** |
|---|---|---|
| Who uses it | Your real users | You and the team |
| Updated when | You say "ship it" | A finished feature is ready for you to try |
| Data | Real | Fake, made up for testing. Real user data is never copied here. |
| Payments, emails, texts | Real | Test mode. Nothing is charged or sent to real people. |
| Visible to the public | Yes | No. Private link, hidden from search engines. |

A new project has neither copy until the Release bot has set up its hosting. Its first ticket is the automatic checks, because nothing can be merged without them. Until the hosting is there, a finished feature is merged into `develop` and stops there. With no copy online, the Reviewer walks every acceptance example on a local copy with invented data during the integration verdict, and saves screenshots in `.crewcontrol/evidence/<slug>/`. There is no Monitor step. The Project Manager builds your final card from those screenshots. It says plainly that nothing goes live, its button is 👍 **Looks right**, and it's recorded as the final OK all the same.

**Test accounts.** A Set-up step card asks you to sign in once to each copy, as its test account, in Orca's browser. The Monitor uses that session, and no bot ever handles the password. If it's signed out, the Monitor tells the Project Manager, who has the card sent again. This hasn't been tried yet.

A change travels like this: **built and reviewed in its own workspace → staging, where you try it → production, where users get it.** Only one new feature sits on staging at a time, so what you try is exactly what goes live. The place is free once the approved release has merged into `main`, not at your 👍 (D-064). Other finished features wait their turn, already built and checked.

### When something breaks in production

The Monitor watches the live app all the time, and closely for 30 minutes after every release.

| How bad | What the team does | What you hear |
|---|---|---|
| **P0 · Down, or data at risk** | Undoes the release at once, automatically, then works out why | An **Incident** card straight away: what broke, that it's been undone, what's next |
| **P1 · A main feature is broken** | Undoes the release first. If undoing can't fix it, ships a quick fix. | An Incident card. A quick fix needs one tap from you. |
| **P2 · Something small is wrong** | Logs a fix ticket. It goes through the normal flow. | Nothing, unless you ask |
| **P3 · No user impact** (a warning sign) | Notes it | Nothing, unless you ask |

Problems found on staging are never incidents. They go back to the team as fixes.

Undoing a release always puts back the last version that worked. Nobody needs your permission to do that. You can also ask for it: tell the Product Owner "undo the last release".

**After an undo, the feature gets fixed.** The Architect writes normal fix tickets if the undo worked, or a quick fix if it didn't. You're never offered the broken version again (D-051).

### Stopping, starting and power cuts

| You say | What happens | You hear |
|---|---|---|
| **"Wrap up"** | Nothing new starts. Work that is already in review finishes its current step. The rest is saved and parked. It aims to take 30 minutes; whatever is left then is parked too. | "It's safe to stop", and where each idea stands |
| **"Stop now"** | Workers save what they have and stop, reviews included. Nothing is finished first. | Where each idea stands |
| **"Start up"** | The crew carries on from its save points. Anything that doesn't move gets a nudge. | Where each idea stands |
| *Nothing: the power went* | When the computer is back, the roll call finds what stopped and gets it moving. That should take 20 to 40 minutes, or up to 80 for designs, plans and reviews. | Only what needs you |

A step that was cut off may start again from its beginning. Steps that were finished aren't repeated.

**While the crew is off, nobody responds to problems in your live app.** The Product Owner reminds you each time. One thing still works, because it doesn't run on this computer: if a release fails its checks right after going live, the deploy pipeline undoes it.

**If something serious breaks while the crew is stopped but the computer is on,** the Monitor and the Release bot may still work, and undoing a release still works. A quick fix can't go live until you say "start up".

### What you see

Everything reaches you from the Product Owner, in the idea's own chat, one question per idea at a time. Each is also an Orca **Needs you** item. Ask "what needs me?" in any of its chats for the full list.

| Card | When | Buttons |
|---|---|---|
| Design | The Designer has something ready for you | 👍 Looks right · Not quite… |
| Plan | Only when it needs you | 👍 Looks right · Not quite…, or options |
| Blocked | Escalation ladder step 3 | Option A (recommended) · B · C |
| Acceptance pack | The feature is on staging and passed its checks there | 👍 Ship it · Not quite… |
| Acceptance pack, app not online | The whole feature passed review, with screenshots of every example. Says nothing goes live | 👍 Looks right · Not quite… |
| It's live | The release passed its 30-minute watch | None |
| Incident | Something broke in production | Got it · Option A / B when a choice is needed |
| Quick fix | An urgent fix is ready to go live | 👍 Ship the fix · Wait |
| Set-up step | A new project needs an account, a payment, a domain or a test-account sign-in from you | Done · Help me |
| Status update | When you ask | None |
| Security alert | A critical finding, at once | Pause · Got it |

**Not quite…** opens a short text box. The Product Owner routes your note as follows:

- if the build missed the design, to the Architect, as fix tickets;
- if you've changed your mind about what you want, to the Designer, as a design update, after [stopping the old work](#changing-your-mind);
- if you want to drop it, to the Project Manager, as a [cancelled idea](#bugs-and-cancelling).

## Part 2 · The crews

Each crew is one Orca bot. They hand work to each other by direct message. All eight also sit in one bot group room called `crew`, which keeps a readable record. Bots keep long-lived memory, so they don't re-read the whole project each time.

A chat can only hold so much, so no chat is ever the record (D-075). The Product Owner, Designer and Architect have one chat per idea, and every review gets a new one. The Project Manager, Builder, Release bot and Monitor each keep one chat for everything, so that two chats never do the same work. Before an important step, or when earlier messages are missing, they read the crew state, the ledger and GitHub again. What fits in none of those, nor in Linear, goes in the team file. Every bot's chat is shortened automatically at about 145,000 tokens. Two things fill it more slowly: a command's output over 12,000 characters goes to a file instead of the chat, and long reading goes to a helper that only reads and answers in a few lines (D-106). After a chat was shortened, Orca sends its soul again with the next message. Until then a note tells the bot to read the record, and its soul if it can't see it in full (D-076).

All eight, and their workers, use Linear through the connection in Orca on this computer. None needs a connector of its own (D-049). Each app has its own Linear workspace (D-055).

Their names, jobs and who messages whom are listed once, in [crew.toml](../crew.toml). The scripts read it, and [crew.md](crew.md) explains it.

A soul is loaded in every chat, so a procedure that comes up only now and then has its own file, which the bot reads at that moment (D-067). Everything about stopping, incidents, undoing, releases and approvals stays in the souls.

| File in `bots/` | What it holds |
|---|---|
| `product-owner/new-app.md` | Setting up a new app |
| `product-owner/components.md` | Offering and setting up an [optional part](#optional-parts) |
| `architect/tickets.md` | Creating tickets |
| `project-manager/roll-call.md` | What to do for each stuck step |
| `release/set-up.md` | Project set-up, and each set-up ticket |
| `shared/worker.md` | The coding worker's rules, and what its brief contains |

The scripts and these files are read straight from the repository, so a change to one reaches the live crew at once. A soul changes only with `./setup --yes`.

### Product Owner

- **Job.** Be your one contact, and speak for you to the crew.
- **Duties.**
  - Save your exact words, what it learned and your later answers in `.crewcontrol/ideas/<slug>.md`, before the first handoff, for ideas and bugs alike. The handoff links it, and after an interruption it resends from it (D-063).
  - Turn your idea into a clear request, and hand it to the Designer in your own words.
  - Show you the Designer's pictures and options unchanged, and bring your reactions back exactly.
  - Check each design against what you asked for, and each plan against the design.
  - Approve plans that match, and settle small questions ([the rules](#the-pipeline)).
  - Bring you every card, one question per idea at a time, and record your answers.
  - Tell you where everything stands, from a fresh reading.
  - Decide whether something is a bug, and send bugs straight to the Architect.
  - Notice when an [optional part](#optional-parts) would help your app, ask you, and guide you through setting it up.
  - Chase the Designer and the Architect until the plan is approved.
  - Pass on "wrap up", "stop now", "start up", "cancel" and "undo the last release", and tell you when it's done.
  - Ask the Architect for the next milestone when one is live.
  - When you change your mind after a plan's approval, [stop the old work](#changing-your-mind) and have the design updated.
- **Chats.** One chat per idea. `scripts/idea.py` records which chat an idea belongs to, so the crew's questions come back to the right one. Things that belong to no idea go to its Home Chat.
- **Never.** Designs, plans, writes tickets or code, merges, or gets between the Builder and the Reviewer. It can look at their work, but once a plan is approved it leaves the chasing to the Project Manager.
- **Model.** Opus 5.6, medium effort.
- **Permission.** Full access, with the block list (see [Policy](#policy)).

### Designer

- **Job.** Turn your idea into a design doc and pictures. It works with you through the Product Owner.
- **How it works with you.**
  - It asks one question at a time.
  - It shows mockups early and often, side by side.
  - For a new look, it explores widely first. It shows at least four rough directions with the same content and narrows them with you. It then builds one you can click through, does a usefulness pass and a looks pass, and tries it with a realistic amount of content before G1.
  - Unless the app is new, it looks at the app before it draws, so the pictures match what's there.
  - It writes down what you liked and rejected, in your words, so rejected ideas don't come back.
  - It finishes with a plain-words read-back for G1.
  - It says plainly whether an idea is a tweak, a feature or a foundation, and asks the Architect for a rough size if unsure.
- **In.** Your words, sketches, screenshots and reference sites, passed on by the Product Owner.
- **Out.** `specs/<slug>.md` from the [design doc template](#design-doc), plus mockups in `specs/<slug>/`: HTML pages, images or Mermaid flows.
- **Never.** Decides technical approach, writes product code, creates tickets or starts workers.
- **Orca features.**
  - Visuals: HTML pages, which the Product Owner shows you as they are. Pencil, if it's on this computer, for higher-fidelity mockups.
  - Branching and side questions: `/plan`, `/fork`, `/btw`.
- **Model.** Opus 5.6, medium effort.
- **Permission.** Full access, with the block list (see [Policy](#policy)). Its instructions limit its edits to `specs/` and the `.crewcontrol/` ledger.

### Architect

- **Job.** Design everything needed to deliver the design doc, check its own work, write the complete ticket set and explain the result in plain language.
- **Self-review loop.**
  1. Draft the plan.
  2. An independent critic reviews it: a fresh read-only worker, on a different model from the Architect, in its own workspace made from the newest `develop`.
  3. The critic checks:
     - Does every acceptance example in the design doc have a ticket that delivers it?
     - Can each ticket be built and checked on its own?
     - Does any file have more than one owner?
     - Is any ticket too big, or holding up most of the others?
     - Is a ticket heavy that could be light, or called light when it needs the screen?
     - Is every risk contained?
     - Is this the simplest design that works?
     - Can every data change run with both the old and the new app, and can each piece be undone?
     - Does the brief hide a real product trade-off?
  4. Revise. Repeat up to 3 times, or stop sooner when the critic has no blockers.
  5. The Architect decides any remaining disagreements and records them in the plan.
- **In.** An approved design doc (G1) and a [fresh copy](#where-things-are-saved) of the app's code. Or a bug, in your words: that gets a short plan with acceptance examples and one or two tickets, with no brief and no critic.
- **Out.**
  - `plans/<slug>.md` (technical, for the crew).
  - `plans/<slug>-brief.md` (the plain-language [plan brief](#plan-brief)), sent to the Product Owner.
  - Linear tickets with `blocks` relations, under one [main ticket](#tickets-in-linear) per idea.
- **Changing course.** When it revises a plan, or a design changed, it goes through every unfinished ticket of the idea before it sends the plan (D-062).
- **Small tickets.** A ticket should change no more than about 1,000 lines, not counting generated files. Bigger ones are split before work starts, because big changes get stuck in review. This is a rule for the bots, not something the policy enforces.
- **Many light tickets, few heavy ones** (D-077). A light ticket is proven with quick tests. A heavy one needs a simulator, a browser or the screen. The Architect puts rules, data and server work in light ones, collects the UI tests in few heavy ones, and lets as little as possible wait for those. The ticket and the plan's table say which it is.
- **Release safety in every plan.** Any change to stored data must work with both the old and the new version of the app, so a release can always be undone. The plan says how each piece is checked on staging and how it would be undone.
- **New projects.** The first milestone of a foundation includes the project set-up tickets for the Release bot, marked as set-up. The first is the automatic checks. The others cover hosting, both copies of the app, the deploy pipeline and monitoring.
- **Never.** Writes product code, starts builders, or asks you a technical question.
- **Also.** It is step 2 of the escalation ladder: it makes technical calls when Builder and Reviewer are stuck. After every undo it writes the fix tickets.
- **Model.** Opus 5.6, high effort. The critic runs on Codex `gpt-6.2-astra`, or on Sonnet 5.6 with high effort without Codex, read-only.
- **Permission.** Full access, with the block list (see [Policy](#policy)).

### Project Manager

- **Job.** Run the approved ticket set to done, and manage every handoff between the building bots.
- **Duties.**
  - Start ready tickets in order, within policy limits, by messaging the Builder. Light tickets side by side, heavy ones one at a time.
  - Track every ticket through the ledger and GitHub, and keep Linear matching.
  - Find each ticket's last save point, and chase whoever has it, from plan approval until it's live.
  - Run the wrap-up, the stop, the start-up and the clean-up of a cancelled idea.
  - Merge a ticket's pull request into the feature branch once it has a `PASS` on its current head, passing checks, and a test run with the latest version of that branch.
  - When the feature is complete, open its pull request into `develop`, and merge it once the Reviewer passes it and the staging slot is free. Staging updates itself.
  - Park an idea whose design was reopened, until its new plan is approved.
  - Assemble the acceptance pack, with the staging link, from the Reviewer's and the Monitor's evidence. For an app that isn't online, from the Reviewer's screenshots.
  - See the pattern: a third retest, more fix tickets than planned ones or the same refusal twice goes to the Architect, not another nudge.
  - After your 👍, hand the release to the Release bot.
  - Prepare the cards that need you, and send them to the Product Owner.
- **In.** G2 approval, bug tickets, the roll call, PASS verdicts, escalations, policy refusals, Monitor and Release reports, and your answers from the Product Owner.
- **Never.** Writes code, overrides a verdict, makes technical calls (that is the Architect), merges to `main`, or deploys.
- **Model.** Sonnet, medium effort.
- **Permission.** Full access, with the block list (see [Policy](#policy)). It may merge, after the policy check.

### Builder

- **Job.** Code ready tickets, with one worker and one worktree per ticket.
- **Workers.** Each gets a brief written for someone who knows nothing about the app, and reads its rules in `bots/shared/worker.md`.
- **Testing while building.** A worker tests only what its own ticket changes. It never runs the full check, and uses a simulator or UI tests only if its ticket is about them. App builds and simulators go through the shared queue.
- **After a failed review.** It runs the policy check again. If the ticket moved up a [level](#levels), a fresh, stronger worker takes over on the same pull request. Otherwise the same worker fixes it.
- **After a fix.** It asks the Reviewer for a re-review every time. After a second failed review it stops, waits for the Architect's call, and starts a fresh worker.
- **Saving and restarting.** Workers commit after each working step. The Builder is the only bot that can stop, retry or message its workers, so the Project Manager asks it to. It first tries to continue a stopped worker, and starts a new one only when the old one has surely stopped. The new worker continues from the saved work, or starts the ticket again.
- **In.** Start requests from the Project Manager, `FIX` verdicts, failing checks, and technical calls from the Architect.
- **Out.** One pull request per ticket, targeting the feature branch (`develop` for a tweak or bug with one ticket, `main` for a quick fix), with the tests of its own change, the ticket key, the full head SHA and what was seen for each criterion. Checks that run on GitHub have passed.
- **Never.** Merges, deploys, edits another ticket's owned files, or changes the plan without the Architect.
- **Orca features.**
  - `xcode_turn/workspace.py new` makes the worktree, then `orchestration worker-start --task … --worktree path:… --keep-open --agent … --model … --effort …` (D-084)
  - If the checks run on GitHub, each worker watches its own to the end and reports a failure.
  - `send --to dispatch:<id>` sends a fix back to the same worker, when its level and provider still match. Each follow-up returns a new dispatch ID; all of them are released at clean-up.
- **Model.** Sonnet, medium effort, as coordinator. Its workers' model follows from the ticket's [level](#levels).
- **Permission.** Full access. Claude uses the block list. Codex uses [guarded GitHub commands](codex.md). Worker rules keep edits inside the worktree.

### Reviewer

- **Job.** Run the review of every pull request: start its readers and its judge, keep the record, and pass on one verdict per head. At the end, produce the evidence for your acceptance pack.
- **In.**
  - A review request from the Builder for every new pull request, and a re-review request after every fix.
  - A retest request from the Project Manager when other work has landed.
  - A sweep every 30 minutes, in case something was missed. A script checks first and wakes the Reviewer only if something is waiting. It leaves out cancelled work, and a version whose checks are failing or still running, unless its review was asked for.
- **The judge.** By default a worker on the level's Opus gives the verdict, after the readers have reported (D-091). It tries to break the change, checks every finding of the readers against the cited code, and runs the full check. The Reviewer itself runs on Sonnet, and never writes, softens or changes a verdict. The only `FIX` it gives itself needs no judgement: the change doesn't merge, the score is over a limit, or a retest failed. If the judge can't run, there's no verdict. Its rules are in `bots/reviewer/judge.md`.
- **Raises the level.** If a change does more than its rating allows, the Reviewer raises it before the readers start: to high for sign-in, permissions, keeping accounts apart, private data or how data is stored, and from low to medium for any other security area.
- **Tests the real combination.** The judge tests each change merged with the latest version of its target branch, not on its own.
- **The judge tries to break it,** and blocks only on what [can do harm](#when-the-team-gets-stuck-the-escalation-ladder). If a check fails because of the computer or an outside service, it tries once more, and then gives no verdict. The Reviewer tells the Project Manager.
- **One look at the screens of a ticket.** The judge walks what the ticket needs on one device, looks at the others once, and repeats only what failed or changed. For a tweak, a bug or a quick fix it walks the acceptance examples on each device where the change shows, because no whole feature comes later. It takes the tested lines from the full check. Checks of safety and private data, the full check and the walk through a whole feature stay complete (D-095).
- **The full check comes last,** once per version, when reading and trying have found nothing that blocks. See [Who tests what](#who-tests-what).
- **Out.**
  - A verdict per head from the [verdict template](#verdict), with its round number, sent to the Builder.
  - On `PASS`, it messages the Project Manager instead.
  - On round 2 without a pass, it messages the Architect. With `step_up`, rounds 3 and 4 go back to the Builder.
  - For the whole feature's pull request into `develop`, an **integration verdict**: the full check on the whole feature, and a check that nothing else in the app broke.
  - For an app that isn't online, a walk through every acceptance example on a local copy, with screenshots, as part of the integration verdict. For one that's online, the Monitor owns the checklist and the Reviewer may add screenshots from staging.
- **Up to five readers.** Read-only workers, each in its own workspace made from the pull request's branch, look at one subject each: correctness, tests, maintainability, design and docs, and security. Outside D-101 and the lock, from level medium, correctness runs on Codex, so not every check has the same blind spots. A change gets the ones it needs. Correctness and tests look at every code change, and maintainability at none on level low. In a later round only the readers with an open blocker, or whose subject the fix touches, look again. After a ticket moved up, all of its new level's readers do. Security looks at the changes that touch sign-in or permissions, keeping households or accounts apart, private data, calls to a server or another service, text or files from outside, AI calls, secrets, packages, or the rules and build files the crew works by, and at every finished feature as a whole (D-086). A change to text alone gets one reader. If one is refused or can't run, the judge reads that subject itself and says so.
- **A score, without AI.** `scripts/code_score.py` measures what the change adds against the profile's `[quality]` limits: changed lines that a test runs (at least 80%), branches in a function (at most 10), how hard a function is to follow (at most 15), and copied blocks (5 lines or more). Tested lines and Python functions over a limit block by themselves. Copied code and Swift functions are confirmed by the maintainability reader, because counting alone can be wrong there. It says what it couldn't measure. The script and the limits are outside the app's code, so a change can't loosen its own check. The coverage report itself comes from the app's tests, so the tests reader looks for code that was left out of it.
- **What matters most in an app** can be written in `<project>/.crewcontrol/review.md`: what always blocks there. Every reader and the judge start with it.
- **Never.** Edits product code, approves or merges. Adds tests only in designated test folders.
- **Model.** Sonnet 5.6, medium effort, as coordinator. The judge normally uses Opus 5.6. Its effort and the readers' models follow from the ticket's [level](#levels).
- **Permission.** Full access, with the block list (see [Policy](#policy)). Its instructions keep it read-only by default.

### Release

- **Job.** Own both copies of the app and everything that puts code live.
- **Duties.**
  - Set up each new project: hosting, staging and production, the deploy pipeline, backups, and the [deploy contract](#the-deploy-contract). It writes `ops/environments.md` from its template, fills in the profile's addresses, and has the Monitor's automations made once the app is live.
  - Treat each set-up ticket like any other: record when it starts, ask for reviews and take its own `FIX` verdicts. One with no code, such as an account you opened, is recorded as done.
  - Recommend a hosting provider and its monthly cost. That goes in the plan brief.
  - Ask you, through the Project Manager, for any account, payment or domain it can't create itself. Each request is a step-by-step **Set-up step** card.
  - After your G3 👍: open the release pull request from `develop` into `main` with plain release notes, merge, and confirm the pipeline's backup (when stored data changed) and the deploy finished.
  - Undo a bad release at once when the Monitor or the pipeline asks. No approval is needed.
  - Run the quick-fix lane: merge a reviewed fix into `main` after your one tap, then bring `main`'s fix back into `develop`. The fix isn't finished until that's done.
  - Keep the pipeline healthy: flaky deploys, expiring certificates, and the deploy secrets' locations (never their values).
- **In.** `@Release` from the Project Manager after G3 or with a set-up ticket, rollback requests from the Monitor, and production deploy failures.
- **Out.**
  - Release pull requests and release notes.
  - Ledger events: `released`, `rolled_back`, `hotfix_released` and `ticket_done`.
  - `@Monitor` to start the watch window.
- **Never.** Writes feature code, skips staging (except a reviewed quick fix), releases without your G3 👍, or puts a secret value in a file, ticket or message.
- **Model.** Opus 5.6, medium effort.
- **Rules it adds.**
  - One release at a time, and none during an open watch window.
  - Restoring data from a backup needs your 👍 through the Project Manager.
  - A weekly check that staging hasn't drifted from production, when the Monitor asks for it.
- **Permission.** Full access, with the block list (see [Policy](#policy)). It may merge, and an urgent undo never waits on a prompt. Deploy credentials live in GitHub's environment secrets, not with the bot.

### Monitor

- **Job.** Watch staging and production, test them the way a user would, and raise the alarm early.
- **How it watches.** In four layers, cheapest first.
  1. **Scripted live checks.** A small test of the key user journeys runs after every deploy and every 15 minutes on production. It is a GitHub workflow that costs no AI, and the Monitor wakes only when it fails.
  2. **Alerts.** An error tracker and an uptime service send their alerts to the Monitor through an Orca webhook automation.
  3. **AI walk-throughs.** After every release, and once a day, it walks the main journeys and the release's acceptance examples in a real browser, using a test account. It looks for anything broken, slow or odd.
  4. **Watch window.** For 30 minutes after each production release, it compares errors, uptime and speed with the time before the release.
- **Out.**
  - Evidence that the feature works on staging, for the acceptance pack.
  - After a full watch window with no P0 or P1, "All clear on `<full sha>`" to `@ProjectManager`, with any small things in the same message (D-065). The Project Manager sends the **It's live** card.
  - On trouble, a severity call:
    - **P0 or P1:** `@Release` to undo the release, `@ProjectManager` for the Incident card, and `@Architect` after every undo: for normal fix tickets if it worked, or a quick fix if it didn't.
    - **P2:** a bug ticket through the Architect.
  - A daily health line, there when you ask. Weekly: speed trends, cost, certificate and domain expiry, and security notices about the app's building blocks. The first daily check of the week does the weekly work too, and asks Release for its drift check. The result goes in the weekly report.
- **Testing in production.** It never touches real users or their data:
  - it uses only the test account, through the sign-in you made in Orca's browser;
  - payments stay in test mode;
  - no emails or texts go to real people;
  - it never runs load tests.
- **Never.** Changes code, settings or data. Deploys. Its only power is to ask for an undo.
- **Helpers.** Short-lived read-only watcher workers (`bots/shared/watcher.md`) do the narrow watching jobs.
- **Model.** Sonnet, medium effort. Watchers run on Sonnet at low effort.
- **Permission.** Full access, with the block list (see [Policy](#policy)). Its instructions keep it read-only.

### Who tests what

The Mac's processor is the limit when several builders work at once, so each test has one place (D-077).

| When | Who | What |
|---|---|---|
| Building | The ticket's worker | Quick tests of what its own ticket changes. A simulator or UI tests only for a heavy ticket, which is about them |
| Review | The Reviewer's judge | Reads and tries the change first. If nothing blocks, it runs the **full check**: every end-to-end test, on the change merged with the newest target branch |
| Other work landed before the merge | Reviewer | The full check again, on the new combination |
| Whole feature, before staging | The Reviewer's judge | The full check again, unless exactly the same code passed already |

- **Nothing merges without a passed full check.** It's part of the review, so a review never waits for somebody else to.
- **One side or everything** (D-079). An app whose checks run on this Mac can be divided into sides, such as server, app and documents. A ticket on its way into its feature branch then gets only the check of the side it changes. The contract between the sides is compared every time.
  - Everything runs when a ticket changes more than one side, the contract, the set-up, the checks themselves, or a file that no side names.
  - Everything runs, from nothing, on the whole feature before it goes into `develop`, on a tweak or bug that goes there directly, on a quick fix and on a release.
  - `local_checks.py` decides from the changed files, never a bot or a ticket. The posted result says what ran. A pass of one side never counts as a pass of everything, and the policy refuses it into `develop` and `main`.
  - The price: a break on the other side shows up on the whole feature, not in the ticket. An app without sides gets everything every time.
- **Once per version.** A version that goes back for another reason doesn't get one. The same code isn't run twice. For an app whose checks run on this Mac, the next check gives a change that just passed 5 minutes to be merged, and then tests with it.
- **Failed the full check.** The same worker fixes it if its level and provider still match. It counts as a failed check (`max_ci_attempts`), not as a failed review.
- **One queue.** Full checks, app builds and simulators all go through `scripts/heavy_run.py`: at most `max_heavy_runs` at once. `--exclusive` keeps two runs of one app off the same simulator or screen. A run that tests in a simulator without it, or in two at once, is stopped. While a simulator starts, until it has settled, no other heavy run begins, and the start waits for those that are going on. Both waits end after 8 to 10 minutes (D-092). A run that hangs is stopped after 60 minutes, or after the time its caller gave it. The steps of `local_checks.py` have their own limit, and a full check that runs as one command gets 180 minutes (D-095). Containers stay on, so whoever started one removes it.
- **Every test asks for room first,** once the gate is switched on (D-100). A test that takes less than 10 seconds is the only exception, and the queue itself says which one that is. A script answers, from what is running, who waits and the load of the whole computer. A review waits in line and goes first. Only a run that already holds the Xcode seat or the app's lock goes before it, because others wait for that. A builder hears "not now", goes on coding and asks again, for about 15 minutes at most. The Project Manager only says which one ticket is urgent. The bots' rules about it count only while it's on. If the gate breaks, the queue works as it did without it.
- **An overloaded Mac.** When tests fail while the Mac is overloaded, that is no failure and no pass. The check runs once more, alone, and that result counts. If the Mac is still too busy, there's no verdict, and the Project Manager holds new builders back until the check has run.

### Models at a glance

| Role | Model | Effort |
|---|---|---|
| Product Owner | Opus 5.6 | medium |
| Designer | Opus 5.6 | medium |
| Architect | Opus 5.6 | high |
| Architect's critic | Codex `gpt-6.2-astra`, or Sonnet 5.6 without Codex | high, read-only |
| Project Manager | Sonnet | medium |
| Builder (coordinator) | Sonnet | medium |
| Reviewer (coordinator) | Sonnet 5.6 | medium |
| Release | Opus 5.6 | medium |
| Monitor | Sonnet | medium |
| Monitor's watchers | Sonnet | low |

#### Levels

The coding workers, the judge and the readers have no fixed model. It follows from the ticket's level (D-091).

| | Low | Medium | High | Stuck |
|---|---|---|---|---|
| Coding worker | Sonnet 5.6 low | Sonnet 5.6 high | Opus 5.6 medium | Opus 5.6 high |
| Judge, for the verdict | Opus 5.6 medium | Opus 5.6 medium | Opus 5.6 high | Opus 5.6 high |
| Reader: correctness | Sonnet 5.6 medium | Codex `gpt-6.3-astra` medium | Codex `gpt-6.3-astra` high | Codex `gpt-6.3-astra` high |
| Reader: tests | Sonnet 5.6 low | Sonnet 5.6 low | Sonnet 5.6 medium | Sonnet 5.6 medium |
| Reader: maintainability | none | Sonnet 5.6 low | Sonnet 5.6 low | Sonnet 5.6 low |
| Reader: design and docs | Sonnet 5.6 medium | Sonnet 5.6 medium | Sonnet 5.6 high | Sonnet 5.6 high |
| Reader: security | the ticket moves up instead | Sonnet 5.6 medium | Sonnet 5.6 high | Sonnet 5.6 high |

Without Codex, or while the Xcode lock is on (D-087), correctness runs on Sonnet 5.6 with high effort.

**[Optional Codex coding](codex.md) (D-101).** Only a current Architect mark of no selects Codex. Low uses `gpt-6.2-sol` medium, medium uses `gpt-6.2-sol` xhigh, high and stuck use `gpt-6.3-astra` high. Codex commits locally and the Claude Builder publishes. Claude handles other tickets, planning, coordination and normally the checks. Recheck the provider and its plan on fixes. Stop the previous worker before changing provider. Record each provider in the ledger for crew view.

**[Optional review at the Claude limit](codex.md) (D-102).** A fresh reading at the cap can select Codex for a new round on a D-101 ticket coded entirely by Codex and still marked no. Fresh readers and judge use a different model from every writer. A round keeps one provider, subject to its own plan limit. The Claude Reviewer runs the queued full check and posts the judge's verdict for the exact commits. Finished features stay on Claude.

**[Codex reads what it coded](codex.md#codex-reads-what-it-coded-d-115) (D-115).** With `codex_readers_for_codex`, the readers of a D-101 ticket coded entirely by Codex run on Codex below Claude's cap too, never on a model that wrote it. The judge stays on Claude. The ledger keeps it for the round. Whole features and mixed work stay on Claude.

**[Readers drawn at random](codex.md#readers-drawn-at-random-d-108) (D-108).** With `random_codex_readers`, a script draws that many of each review round's readers, whole features included, and they run on the matching OpenAI model. The ledger keeps the draw for the round. The judge stays as it is, and code that Codex wrote gets no draw.

- **The Architect rates each ticket** by how hard it is, not by how long. **Low:** one obvious place, copies a pattern the app already has, easy to check. **Medium:** normal work with a clear plan. **High:** a new pattern, several parts of the app at once, tricky timing or syncing, sign-in, private data or data changes. Not sure: the higher one.
- **With `step_up`** (D-105) the coding worker follows the [round](#when-the-team-gets-stuck-the-escalation-ladder) instead of the level. The rest of this list still holds for the review.
- **It only goes up.** Each failed review moves a ticket up one level, to high at most. After the Architect's call it is on "stuck". The review moves up with it. A failed retest or full check doesn't move it.
- **The Architect or the Reviewer can raise it earlier,** when the work turns out harder or touches more than the rating allows.
- **Always high:** a quick fix, a finished feature, and a ticket without a rating.
- `crewcontrol.py check` works out the level and prints it with the model. No bot does that itself. The profile's `[models.low]`, `[models.medium]`, `[models.high]` and `[models.stuck]` can change the models.

## Part 3 · Under the hood

### Handoffs

Orca bots act as you. **Your own Linear changes never start a bot rule, and your own GitHub comments, reviews and labels don't either.** The Architect's tickets therefore can't wake anyone through Linear. Handoffs use mechanisms that do fire. The main one is a **direct message**:

`orca orchestration send --to bot:<Name> --type handoff --subject '<one line>' --body '<links>'`

- `--type status` wakes nobody, so it's never used to hand off.
- Review requests add `--chat new`, so each review starts with a clean memory.
- Messages to the Architect about an idea go to that idea's own chat, titled "Plan: `<slug>`". The first one starts it (D-075).
- **Record first, then send.** The ledger line is written before the message goes. A message that a bot read but didn't act on is never sent again, so the line is what survives.
- `@Name` in the souls and in this document means "message that bot". Which bot may message which is in [crew.toml](../crew.toml), and in words in [crew.md](crew.md#who-messages-whom).
- A one-line copy goes in the `crew` room as a record. Nothing depends on the room.

| Handoff | Mechanism | Why it fires |
|---|---|---|
| You ⇄ Product Owner | One chat per idea, plus its Home Chat | Direct ask |
| Product Owner ⇄ Designer | The idea in your words, then options, questions and reactions both ways. A new Designer chat for each idea. | Direct message |
| Product Owner → Architect | After G1: `@Architect` with the design doc link. One Architect chat for each idea. | Direct message |
| Architect → Product Owner | Plan and brief ready, or a question about what you want | Direct message, to the idea's chat |
| Product Owner → Project Manager | After G2, with your answer to a card, or with a limit to change or a project to pause or un-pause, in your exact words | Direct message |
| Product Owner → Architect, you changed your mind before the plan's approval | "Save and stop: `<slug>`", after `design_reopened` is recorded | Direct message |
| Product Owner → Project Manager, you changed your mind after it | "Design reopened: `<slug>`", after `design_reopened` is recorded | Direct message |
| Project Manager → Builder, and Release for a set-up ticket under way, a reopened design | "Park: `<slug>`". After the new approval, "Carry on: `<KEY>`" for kept tickets that had started, and "Cancel: `<KEY>`" for dropped ones | Direct message |
| Product Owner → Architect, a bug | "Bug: …" with your words, after `bug_accepted` is recorded | Direct message |
| Architect → Project Manager, a bug | The bug's tickets are ready | Direct message |
| Product Owner → Architect, next milestone | A milestone is live and it wasn't the last | Direct message |
| Project Manager → Builder | `@Builder` with the ready tickets | Direct message |
| Project Manager → Release, set-up | `@Release` with a set-up ticket, your "Done" or "Help me" on its card, or a set-up ticket that was cancelled | Direct message |
| Builder → Reviewer, first review | Review request with the pull request link, full head SHA and ticket | Direct message. Opening one fires nothing, because the bots have no GitHub connector. |
| Builder → Reviewer, after a fix | Re-review request with the pull request link, full head SHA and round | Direct message. Pushing the fix doesn't fire anything, because it's done as you. |
| Project Manager ⇄ Reviewer, before a merge | Retest with the latest version, when other work has landed | Direct message |
| Nobody → Reviewer | Sweep every 30 minutes, after a script finds something waiting | Schedule |
| Nobody → Product Owner | Roll call every 10 minutes, when something before the plan's approval has stalled | Schedule, after a script finds a stall |
| Nobody → Project Manager | Roll call every 10 minutes, when something after the plan's approval has stalled | Schedule, after a script finds a stall |
| Product Owner → Project Manager, wrap up or stop now | The new crew state is recorded, then `@ProjectManager` | Direct message |
| Project Manager → Builder, wrap up or stop now | Which workers finish their step, and which save and stop | Direct message |
| Project Manager → Architect, stop now or a reopened design | Save and stop, if fix tickets were asked for and haven't arrived, or, for a reopened design, a call is still owed | Direct message |
| Project Manager → Release, wrap up or stop now | A set-up ticket under way; at "stop now", a release too | Direct message |
| Project Manager → Monitor, stop now | Stop an open watch window, and say what it shows | Direct message |
| Project Manager → Reviewer, stop now | Stop the review, its readers and its judge | Direct message |
| Project Manager → Product Owner | Wrapped up: everything is saved and parked. Or: stopped. | Direct message |
| Product Owner → Project Manager, start up | The crew is `working` again, then `@ProjectManager` | Direct message |
| Project Manager → Monitor, start up | The crew is back: check the live app first | Direct message |
| Product Owner → Designer or Architect, wrap up or stop now | Save and stop, for ideas whose plan isn't approved | Direct message |
| Product Owner → Monitor | You say the live app is down or data is at risk: your exact words. Or: "undo the last release". | Urgent direct message |
| Product Owner → Designer or Architect, a cancelled idea before the plan's approval | Stop: the idea is dropped | Direct message |
| Product Owner → Project Manager, a cancelled idea after it | `cancel_requested` is recorded, then `@ProjectManager`, which has the Builder stop workers and close pull requests | Direct message |
| Checks on GitHub → Builder | The worker watches its checks and reports a failure | Worker report |
| Reviewer → Builder | `FIX` verdict with `@Builder`, also when only the full check failed | Direct message |
| Reviewer → Project Manager | `PASS` verdict with `@ProjectManager` | Direct message |
| Reviewer → Project Manager, whole feature | The integration verdict, whatever the result | Direct message |
| Project Manager → Architect, whole feature | It didn't pass: "Fix tickets needed", with the verdict link | Direct message |
| Project Manager → Architect | A call or fix tickets it still owes, a ticket to replace after your answer, or a cancelled ticket | Direct message |
| Reviewer → Architect | Second failed review: `@Architect` | Direct message |
| Architect → Project Manager | "Needs the owner": `@ProjectManager` | Direct message |
| Builder ⇄ Architect | Checks still failing after `max_ci_attempts` and no Architect's call yet, or an unclear ticket: `@Architect`. A corrected ticket comes back, and doesn't count as an escalation call. | Direct message |
| Architect → Project Manager | A call that splits, drops or adds tickets | Direct message |
| Architect → Builder, or Release for a set-up ticket | A technical call, for one more round, or rounds 3 to 5 with `step_up` | Direct message |
| Architect → Reviewer | A call that accepts the work: check the same version against it | Direct message |
| Release ⇄ Reviewer | A set-up ticket, a quick fix to retest, or a feature to take out; the verdict goes back | Direct message |
| Reviewer → Monitor | Acceptance screenshots from staging are added | Direct message |
| Release → Architect | An undo or a deploy that failed, a data change that can't be undone, or drift it can't fix | Direct message |
| Release → Project Manager | A set-up step for you or a ticket done; a release refused; an undo done; a feature taken out; a quick fix copied back | Direct message |
| Builder → Project Manager | Parked, stopped or cancelled as asked, or checks still failing after the Architect's extra round, or its extra rounds with `step_up` | Reply, or direct message |
| Monitor → Release, no incident | A certificate or domain that's about to expire, a pipeline problem, or "Weekly drift check". Release answers that one with the result. | Direct message |
| Project Manager ⇄ Reviewer | Asks for acceptance evidence; Reviewer replies with the link | Direct message |
| Designer ⇄ Architect | Rough size, if unsure | Direct message |
| Project Manager → Release | After G3: `@Release` with the design and the `develop` commit to ship | Direct message |
| Release → Monitor | After deploy: `@Monitor` to start the watch window | Direct message |
| Monitor → Project Manager | All clear, an incident, or what your report about the live app turned out to be | Direct message |
| Monitor → Project Manager, signed out | "Signed out: `<staging or production>`". The Project Manager has the Release bot's sign-in card sent again, then asks the Monitor again | Direct message |
| Monitor → Release | Undo request, with severity | Direct message |
| Monitor → Architect | After every undo: whether it worked, and what to fix. Also small bugs, and examples that fail on staging. | Direct message |
| Scripted checks → Monitor | Failed live-check workflow | GitHub workflow-failure event. Confirm its name with `orca automations trigger-options`. |
| Error tracker or uptime service → Monitor | Alert | Orca webhook automation |
| Project Manager ⇄ Monitor | Asks for staging evidence on a staged feature; Monitor replies with the link | Direct message |
| Architect ⇄ Release | Before a foundation's plan brief: asks for the hosting recommendation and monthly cost | Direct message |
| Project Manager → Release | A dropped feature: take it back out of `develop`. Or: your quick-fix 👍 is recorded. | Direct message |
| Project Manager → Release and Monitor | You answered "Wait" on a quick fix: don't merge it, and keep watching | Direct message |
| Project Manager → Product Owner, no card | What your report about the live app turned out to be, or that an idea to cancel is already live | Direct message |
| Project Manager → Product Owner | Blocked, Acceptance, It's live, Incident, Quick fix and Set-up step cards | Direct message, to the idea's chat |
| Product Owner → you | Designs, questions and every card | **Needs you**, asked in the idea's chat |
| Any bot → Product Owner | A critical security finding | Urgent direct message, to its Home Chat |
| Any bot → Product Owner | "Optional part: `<name>`": one that would help this app, with the reason | Direct message |
| Product Owner → Architect, Project Manager | "Optional parts changed". The Project Manager passes it on to the Builder, Reviewer and Release | Direct message |
| Any bot → Project Manager | A refusal by Orca or the policy | Direct message |

Handoffs pass **links to files**, never pasted documents.

### Save points

Every handoff is a save point (D-044). If everything stops, the records on disk and on GitHub say how far each idea and ticket got, who has it and what restarts it.

- **The ledger and GitHub decide.** Linear mirrors them, so you and the bots can read the state there. A Linear failure never blocks work that has its tickets. Only writing new tickets waits for it.
- **Your answer to a card is a save point too.** It's recorded before anyone acts on it, so it isn't lost if the message about it is.
- **Restarting a step from its beginning is fine.** Nothing tries to resume a worker mid-thought.
- **Designs and plans are saved to GitHub too,** on a `design/<slug>` branch, by `scripts/save_docs.py`. The first ticket's pull request brings them in.

**Where a ticket can be:**

| Step | Meaning | Who has it | What restarts it |
|---|---|---|---|
| `not_started` | The ticket exists | Project Manager | Sending it to the Builder when its turn comes, or when a builder place is free for it |
| `building` | A worker started; no open pull request yet | Builder | Continuing or restarting the worker |
| `waiting_review` | Pull request open; nobody has started reviewing this version, or a retest was asked for | Reviewer | Asking the Reviewer again |
| `in_review` | The review started; no verdict yet | Reviewer | Asking for the review again, from its beginning |
| `fixing` | `FIX` on this version, with rounds left | Builder | Sending the verdict to the worker again |
| `with_architect` | A round or check limit, or a `BLOCK`, with no call yet | Architect | Asking the Architect again. After the last round, a Blocked card |
| `rebuilding` | The Architect made its call; no new version yet | Builder | Starting the fresh worker |
| `passed` | `PASS` on this version | Project Manager | A retest if needed, then the merge |
| `merged` | In the feature branch, or in `develop` for a tweak. A set-up ticket with no code counts as merged once it's done. | – | – |
| `cancelled` | The ticket or its idea was dropped | – | – |

The Release bot has its own set-up tickets, so for those read "Release" where the table says "Builder".

**Where an idea can be:**

| Step | Who has it |
|---|---|
| Designing, or back there because you changed your mind | Designer |
| Waiting for you (an open card) | You |
| Planning, after G1 or once a bug is accepted | Architect |
| Plan waiting for approval | Product Owner |
| Building, after G2 or once a bug's tickets are written | Project Manager |
| Ready for staging: every ticket is finished | Project Manager |
| On staging | Monitor for the evidence, then you to try it. With no copy online, the Project Manager for the final card, then you |
| Approved | Release. A project with no production copy yet is finished here. |
| Released | Monitor, until the all clear |
| Quick fix is live, but not back in `develop` yet | Release |
| Undone | Architect, for fix tickets |
| Cancelling | Project Manager, or the Release bot if it's on staging |
| A milestone is live, and more are to come | Product Owner, who asks the Architect for the next one |
| Only set-up work, all of it done and no pull request for it | Nobody. Nothing of it can go to staging, so it's finished, or live as before. Not while a card of it waits, a newer plan has no tickets, a cancelled piece has no replacement or another milestone follows. |
| Live, or dropped | Nobody. It's closed. |

A ticket that isn't finished keeps its own line, even when its idea is already on staging or live.

#### The roll call

`scripts/roll_call.py` prints one line for each unfinished idea and ticket: its last save point, who has it, since when, and what restarts it. It only reads, and uses no AI. Two automations run it every 10 minutes, one for the Product Owner and one for the Project Manager. Each wakes its bot only when that bot has something to chase.

- **When it's a stall.** Nothing has happened for `stall_minutes` (default 20). Designing and planning get 45 minutes and a review 60, because they take longer.
- **When it isn't.** A card is waiting for you, even if it's for a ticket this one depends on; you're changing the idea, and its new plan isn't approved yet; you answered "Wait" on a quick fix less than 2 hours ago; an approved release is held up by a serious incident; a worker is running (for up to 2 hours), the ticket or feature is waiting its turn, or the crew isn't working. A ticket waiting its turn is still reported once a builder place has been free for it for `stall_minutes`, when its plan shows that everything it depends on is merged and in the code it starts from, and the computer isn't too busy (D-113).
- **On hold.** Work that has to wait on purpose is recorded with `scripts/hold.py`: tickets, a feature or the whole project, with a reason and a time to look again (D-088). It isn't a stall, and its time on hold doesn't count. Crew view shows it as paused. Past its time, the roll call wakes whoever set it, and two hours later it covers nothing. It never covers an incident or its quick fix, a question for you, or a release that's going live.
- **A mistake in the settings.** If a profile can't be read, nothing of that project starts, and the roll call wakes the Project Manager to correct it.
- **Look twice.** After a restart, Orca itself continues the chats that were interrupted. So a stall counts only when it was already seen at the same save point at least 5 minutes earlier. The first look starts again if the checks were interrupted for more than 15 minutes, or if the worker or the crew changed state. Otherwise two workers could end up in one worktree.
- **Can't tell means don't touch.** A worker whose state Orca can't confirm is left alone. If GitHub or Orca can't be reached, the roll call says so and wakes nobody.
- **Nudge, then you.** The bot records `nudged`, then sends one message. After two nudges at the same step with no progress, the roll call says it needs you. Once you have a card for it, it stays quiet, and is raised again after 24 hours.
- **No nagging.** The same stall wakes its bot again after 20 minutes, then 40, then 80.

### Stopping and starting

The crew is always in one of three states: `working`, `wrapping_up` or `stopped`. The state is a line in the project's ledger, so each project has its own. What you say covers every project unless you name one. Only the Product Owner changes it, on your own words, with `scripts/crew_state.py`. What each state allows is in [Policy](#policy).

- **Wrap up.** The Product Owner sets `wrapping_up` and tells the Project Manager. It also asks the Designer and the Architect to save and stop on ideas whose plan isn't approved.
  1. Tickets with an open pull request finish their current step. One that needs the Architect is parked as it is.
  2. The other workers commit, push their branch and stop.
  3. After 30 minutes, the Project Manager parks whatever is left. A release that's already going live is the exception: it's watched to the end first.
  4. The Project Manager records `wrapped_up`. The Product Owner sets `stopped` and tells you it's safe to turn the computer off.
- **Stop now.** The Product Owner sets `stopped`. Workers commit, and push only if they have no open pull request, because every push to one needs new checks and a new review. Then the Builder stops them. The Reviewer stops its own readers and judge. If fix tickets were asked for and haven't arrived, the Project Manager has the Architect save and stop too. If a release is going live at that moment, the Product Owner tells you. **Pause** on a security alert means the same.
- **Start up.** The Product Owner takes a roll call, sets `working`, tells you where things stand, and restarts the Designer and the Architect. The Project Manager then:
  1. repairs the ledger if a line was cut off, and compares it with GitHub;
  2. corrects tickets that are behind in Linear;
  3. has the Monitor check the live app;
  4. takes a roll call, waits 5 minutes and looks again;
  5. sends one message for each step without a live worker or an active chat.
- **Power cut.** The state is still `working`, so the two roll-call automations do the same without you.

A hold is something else: chosen work waits while the crew stays `working`. See [The roll call](#the-roll-call).

A bot woken while the crew isn't working starts nothing new. The save point keeps the work. The exceptions are the Monitor and the Release bot during a P0 or P1 incident, if the computer is still on. Don't count on that: with the computer off, nobody is watching.

### Branches, environments and releases

| Branch | What it is | Deploys to | Made from |
|---|---|---|---|
| `main` | What users have | **Production**, automatically on every merge | — |
| `develop` | What's on staging | **Staging**, automatically on every merge | `main`, once |
| `feature/<slug>` | One design's work in progress | Nothing | `develop` |
| `hotfix/<slug>` | An urgent production fix | Nothing until merged | `main` |
| `design/<slug>` | A safe copy of the design doc and plan, until the first ticket brings them in | Nothing | `develop` |

The path of a feature:

1. **Tickets → feature branch.** Ticket pull requests target `feature/<slug>`. The Project Manager merges each one after a `PASS` on its current head and passing checks, one at a time.
   - **Tested with the latest work.** If other work landed after the review, the Reviewer retests the two together first. A retest isn't a review round.
2. **Feature → `develop` (staging).** When all tickets are in, the Project Manager opens one pull request from `feature/<slug>` into `develop`.
   - The Reviewer gives it an integration verdict: the whole test suite, whatever its tickets were tested with, and a check that nothing else broke.
   - The Project Manager merges it once the staging slot is free: one design at a time, until its release has merged into `main`. Two exceptions, where your G3 frees it: the app has no production copy yet, or releases are paused (D-064). Then it stays free while the feature's next milestone is built, until that one is on staging and needs its own G3. Not if the feature was reopened, cancelled or undone since it went to staging (D-107). A pull request with nothing but the crew's block list, and no feature behind it, doesn't take the slot (D-099).
   - Staging deploys automatically, and the scripted live checks run against it.
3. **Try it → G3.** The Monitor checks the acceptance examples on staging. The Project Manager then prepares the acceptance pack with the staging link, and the Product Owner brings it to you.
   - **Not quite…** turns into fix tickets on the same feature, which return to staging the same way.
   - If you drop the feature instead, the Release bot takes it back out of `develop`. It does this with a pull request that undoes the feature's changes. It must be titled "Take out `<slug>`", and works only for an idea that was cancelled. That pull request gets an integration verdict, and a `dropped` ledger event frees the staging slot.
4. **Release.** After your 👍, the Release bot opens a pull request from `develop` into `main`, with plain release notes. If stored data changes, it first checks that the pipeline will back it up. It merges once:
   - checks pass;
   - the same commit passed its live checks on staging;
   - every design on `develop` has your 👍.

   Production deploys automatically, after the pipeline's backup if stored data changes. If the live checks fail right after deploy, the pipeline undoes the release by itself. If the deploy itself fails halfway, the Release bot first checks the app's health and which version is live. It undoes only if the new version is live or the app is unhealthy.
5. **Watch.** The Monitor's 30-minute watch window, then **It's live**.

A tweak or bug with one ticket skips step 1: its pull request targets `develop` directly and follows the same steps from there. With two tickets it gets a feature branch.

**Quick-fix lane.** For a P0 or P1 incident, first undo the release. If undoing can't fix it, for example because an outside service changed, the Architect writes a fix ticket and the Builder works on `hotfix/<slug>` from `main`. The fix goes live after:

- a `PASS` and passing checks;
- your one-tap 👍.

The Release bot then merges `main` back into `develop`, so the fix isn't lost. If the two conflict, it doesn't force it, and tells the Architect and the Project Manager (I-047).

A quick fix goes ahead of every other ticket, and one may start beyond `max_builders` (D-053). If you answer "Wait", nothing goes live, and you're asked again after 2 hours.

**GitHub rules.**
- `main` and `develop`: pull requests only, required checks, no force-push, no deleting.
- `feature/*`: required checks, but not when the branch is created. GitHub would refuse the new branch.
- `hotfix/*`: no required checks. Workers push to it directly, and the rules for `main` guard its pull request.
- Branches don't have to be up to date before a merge. That would force a new review each time other work lands. The crew retests instead.
- GitHub may refuse these rules on a private repository without a paid plan. Then you're asked whether to pay or to go on without them; the crew's own merge check still applies. The repository is never made public to get them.
- GitHub can't require an approving review here. Every pull request is opened under your account, and GitHub doesn't let authors approve their own. The policy's merge check is the extra guard.

**Staging matches production.** Same hosting, same set-up, same deploy pipeline, built from the same commit that will ship. The differences are deliberate:

- a separate database with fake data;
- separate secrets;
- payment, email and text services in test or sandbox mode;
- a private link, hidden from search engines.

**Data safety.**
- The pipeline backs up before every production release that changes stored data. If the backup fails, it stops there: nothing goes live and no data changes. The Release bot checks for this step before it merges, and confirms the backup in the run's log afterwards (D-058).
- Every data change works with both the old and the new app, so an undo never strands data.
- Real user data is never copied to staging.

#### The deploy contract

Every project, whatever its hosting, provides the same five commands. The pipeline and the bots only ever use these, so CrewControl works the same on any host. Bots run only `scripts/health` themselves, because it needs no secrets or installed packages. For the others they start a workflow or read its result.

| Command | Does |
|---|---|
| `scripts/deploy <staging\|production>` | Deploy the current commit. Changes to stored data run only in here |
| `scripts/smoke <url>` | Run the scripted live checks against a copy of the app; exit 0 if healthy |
| `scripts/rollback <staging\|production>` | Put back the previous version that worked |
| `scripts/backup <staging\|production>` | Back up stored data; print where the backup went |
| `scripts/health <url>` | One quick check: is it up? |

The Release bot writes these for each host during project set-up. `ops/environments.md` records:

- where everything lives and the URLs;
- how undo works;
- where the backups go;
- which services are in test mode on staging;
- where each secret is kept (never the value).

#### Pipelines

CrewControl ships starting templates in `templates/ci/` for GitHub Actions.

| Workflow | Runs on | Steps |
|---|---|---|
| `ci.yml` | Every pull request | Build, tests, lint and a dependency security scan. These are the required checks. |
| `deploy-staging.yml` | Push to `develop` | Deploy to staging, live checks, automatic undo if they fail. Records the result on that exact commit. |
| `deploy-production.yml` | Push to `main` | Backup when data-change paths changed since the last release that passed (a failed backup stops the deploy), deploy, live checks, automatic undo if they fail |
| `live-checks.yml` | Every 15 minutes, and on demand | Live checks against production. A failure wakes the Monitor. |
| `rollback.yml` | On demand (Release bot) | Undo production or staging. Works only after the app's first release, because GitHub starts it only once it's on `main`. |

Both deploys skip a version that's no longer the newest, and a waiting undo or deploy is queued rather than replaced. Neither has been run on GitHub yet.

### Artifacts

#### Design doc

`specs/<slug>.md`, written by the Designer and approved at G1. It is a product brief: what and why, never how.

- What we're making, in one sentence
- Who it's for and why it matters
- Size: tweak, feature or foundation
- What you'll see: screens, states (empty, loading, error) and flows, with mockup links
- What it should do, in plain sentences
- Look and feel: colors, brand, tone
- Out of scope
- **How we'll know it's done:** acceptance examples written as "When I …, I see …". These become the acceptance pack's checklist.
- Open questions, which must be empty or explicitly deferred before G1

#### Plan

`plans/<slug>.md`, written by the Architect and read by the crew.

- Architecture: components, interfaces and the data model, with a Mermaid diagram
- Decisions and rejected alternatives, including the critic's points and how each was settled
- Risks, and how each is contained
- Checking and undoing: how each piece is checked on staging and undone, and which files change stored data
- Scope and explicit out-of-scope
- Ticket table: key, title, level, Mac load, depends on, owned files, and which acceptance example it serves
- Milestones, for foundation work

#### Plan brief

`plans/<slug>-brief.md`, written by the Architect at G2. One page, in plain language. The Product Owner checks it against the design, and shows you the parts that need you.

- What you'll get, matched point by point to the design doc
- What will look or behave differently
- How big it is: number of pieces, and rough time, from how long earlier pieces took
- What it costs you in money: nothing new, or how much a month, for what and from when
- A question only you can answer, if any. One question a card, about the product.
- Anything from the design doc that won't be done, and why

#### Ticket

Linear issue body. Keep the human part short and put agent detail in a collapsible section.

- One-line outcome
- Acceptance criteria as a checklist
- Owned files or areas. No two open tickets own the same file.
- Depends on, using Linear `blocks` relations
- Mac load: light, or heavy and why
- Tests to run while building: only those of what the ticket changes
- Level: low, medium or high, for how hard it is. This picks the models that build and review it.
- Expected change, under about 1,000 lines
- Links to the design doc and the plan
- `>>> Agent notes` for implementation hints

#### Tickets in Linear

Each app has its own Linear workspace, with the one team it comes with (D-055). There are no Linear projects, and no labels to make.

- **One main ticket per idea,** with the idea's name as its title. The Architect makes it with the idea's first tickets, and every work ticket goes under it, the next milestone's too. A tweak or bug with a single ticket has none. If a second ticket comes later, a main ticket is made for the new ones.
- **Nobody works on the main ticket.** It's never started, counted, chased or stalled. `scripts/ledger.py` keeps its state in Linear: building once its first ticket starts, Done when the idea is finished, cancelled when it's dropped. Finished means live or, for a project without hosting, your final OK.
- **Labels.** `Feature`, `Improvement` or `Bug` on the main ticket, or on the single ticket. Bots can't create labels, so one that's missing is skipped.
- **The right workspace.** Two apps can both have a ticket `APP-1`. So a profile with a `[linear]` section must name the app's own workspace, and every `orca linear` command the crew runs names it too. If it's missing, or another app has the same one, nothing starts. Only an app without Linear leaves the whole section out.

#### Verdict

Written by the judge and posted once per pull request head: in full as a pull request comment, and as one line plus a link in the `crew` room.

- `PASS`, `FIX` or `BLOCK`, pinned to the full head SHA, with **round *n* of 2**, or of 5 with `step_up`, and the ticket's level
- The target-branch commit it was tested with
- Blockers, each with what goes wrong, for whom, how to see it, file:line and a concrete fix
- The readers' findings that held up when checked against the code. Rejected ones are listed briefly with the reason.
- Tests run, and a pointer to their evidence
- Scope drift against the ticket, if any

#### Blocked card

Written by the Project Manager for you.

- What's stuck, in one sentence, in terms of what you'd see
- Why it matters to you
- Options A, B and C, with a recommendation. Each says what you'd get and any cost or delay.
- What keeps moving while it waits
- What happens if you do nothing: what waits, what you lose by leaving it, and why the team can't settle it

#### Acceptance pack

Assembled by the Project Manager. The Monitor supplies its checks of each acceptance example on staging, and the Reviewer may add screenshots.

- What's ready, in one sentence
- Screenshots, with before and after for tweaks
- Each acceptance example from the design doc, or from the plan for a bug, shown working
- Anything deferred, with the follow-up ticket
- The staging link, and the test account to sign in with
- What the Product Owner decided for you, if anything
- For an app that isn't online, no link: it says that nothing goes live

#### Release notes and the cards after release

- **It's live:** what changed for your users, in plain words, plus the watch result. Sent by the Project Manager.
- **Incident:** what users saw, that it's been undone (or what's being done), whether any data was affected, and what's next. Sent by the Project Manager from the Monitor's report.
- **Quick fix:** what the fix changes, why it can't wait, and what happens if you tap Wait. Wait keeps the fix ready and asks again in 2 hours.
- **Set-up step:** what to create or pay for, why, the cost, and numbered steps with screenshots where possible.

### Where things are saved

In each project:

| What | Where | Committed |
|---|---|---|
| Design docs and mockups | `specs/<slug>.md`, `specs/<slug>/` | Yes, first on `design/<slug>` |
| Plans and plan briefs | `plans/<slug>.md`, `plans/<slug>-brief.md` | Yes, first on `design/<slug>` |
| Tickets | Linear. What a ticket says is kept there; how far it has got comes from the ledger and GitHub. A project without Linear keeps them as `plans/<slug>-<KEY>.md`. | — |
| Your own words about each idea or bug, what the Product Owner learned and your later answers | `.crewcontrol/ideas/<slug>.md` | No |
| Project facts: folder, profile, ledger, branches, where it's online | `.crewcontrol/project.md` | No |
| Verdicts | Pull request comments | — |
| Cards sent to you | `.crewcontrol/cards/<slug>/`, and shown in **Needs you** | No |
| Screenshots and evidence | `.crewcontrol/evidence/<slug>/` | No |
| Ledger of every save point: cards and your answers, approvals, ticket starts, review requests, verdicts, Architect calls, merges and crew states | `.crewcontrol/ledger.jsonl` | No |
| Lines the repair took out of the ledger | `.crewcontrol/ledger.damaged.jsonl` | No |
| What the last roll call saw | `.crewcontrol/roll-call-<bot>.json` | No |
| Team file: lanes, shared rules, decisions, run budgets | `.crewcontrol/team.md` | No |
| Environment sheet: hosting, URLs, undo, backups, secret locations (no values) | `ops/environments.md` | Yes |
| Deploy contract and pipelines | `scripts/deploy` etc., `.github/workflows/` | Yes |
| Monitor reports and incidents | `.crewcontrol/incidents/` | No |

Add `.crewcontrol/` to the project's `.gitignore`.

**The app's code is read from a fresh copy (D-058).** Finished work lands on GitHub, and the project folder's own code isn't updated after set-up. So a bot that reads the code or runs the app's scripts first runs `scripts/fresh_code.py`. It fetches, refreshes a read-only copy of `develop` (or of `main`, with `--production`) and prints its folder, which is in `.crewcontrol/code/`. Nobody edits or commits there. Designs, plans and `.crewcontrol/` stay in the project folder. Builders and reviewers work in their own worktrees, made after a fetch.

**The ledger is only on this computer.** GitHub and Linear hold copies of its main facts, but not all of them. Backing it up elsewhere is an open idea (I-045).

**Every save point is written the same way.** Bots add lines with `scripts/ledger.py`, which puts the time on each one, checks it and makes sure it's on the disk. Then it updates the ticket in Linear, and the idea's main ticket when that changes too, if the project's profile has a `[linear]` section. `tickets_created` names the main ticket as `parent`. These lines are new:

| Event | Recorded by | When |
|---|---|---|
| `crew_state` | Product Owner, through `scripts/crew_state.py` | You say wrap up, stop now or start up |
| `wrapped_up` | Project Manager | Everything is parked and safe |
| `bug_accepted` | Product Owner | Something is a bug. It takes the place of G1 and G2. |
| `next_milestone` | Product Owner | A milestone is live and the next one should be planned |
| `design_reopened` | Product Owner | You changed your mind after saying yes to the design, building or the final card included. The approvals no longer count. |
| `ticket_started` | Builder, or the Release bot for set-up | A worker has started a ticket, or taken a fix |
| `ticket_done` | Release bot | A set-up ticket with no code is finished |
| `review_requested` | Whoever asks | Just before asking the Reviewer, retests included |
| `review_started` | Reviewer | Before the first worker. On D-101 tickets the script records the provider for this round and copies it to the verdict. It also records when only the readers run on Codex (D-115) |
| `readers_drawn` | Reviewer | Before the first reader, in an app with `random_codex_readers`. The script draws who runs on Codex this round (D-108) |
| `cancel_requested` | Product Owner, before telling the Project Manager | You cancel an idea that's being built or on staging. It blocks that idea's starts and merges until it's dropped. |
| `ticket_cancelled` | Project Manager or Architect | A ticket won't be built. The Architect records it when it revises a plan. |
| `dropped` | Product Owner before G2, Project Manager while building, Release bot once on staging | An idea is cancelled |
| `live_announced` | Product Owner | The **It's live** card is sent |
| `nudged` | The bot that chases | Just before chasing a stalled step |
| `hold_started`, `hold_extended`, `hold_ended` | Project Manager or Product Owner, through `scripts/hold.py` | Work waits on purpose, needs longer, or goes on |
| `ledger_repaired` | `scripts/ledger.py repair` | A damaged line was moved out |

**Every card leaves a trace.** A card that waits for you is recorded in the ledger when it's sent and when you answer, through `scripts/card.py`. That's how crew view knows what needs you. Orca lets a bot list only its own questions, so nothing else can show them all.

### Policy

#### What it checks

- **Pause beats everything.** A project paused in its profile counts as stopped and starts nothing. "Start up" doesn't lift that; the profile has to change. The Project Manager does that, on your exact words (D-057).
- **The crew's state** decides what may start or carry on (the table below). If the state is unknown, the answer is no.
- **Per-crew switches.** Design, plan, manage, build, review, release and monitor can each be turned off. Builds require review to be on.
- **Plan limits.** A percentage-of-plan cap for Claude and one for Codex, from `orca account list --json`. Reaching one blocks new work on that plan. Unknown or stale readings count as blocked. There's no dollar limit (D-037).
- **Changing a limit, or stopping only releases** (`releases_paused`). Only you can. The Project Manager changes that one setting in the profile, on your exact words from the Product Owner (D-057).
- **Capacity.** `max_builders`, and `max_open_prs` counting builders that don't have a pull request yet. A correction reuses its ticket’s verified place even above either limit (D-103). One quick fix may start beyond `max_builders`.
- **Computer load.** `max_heavy_runs` (default 2) full checks, app builds or simulator runs at once on this computer, across every crew and project. `scripts/heavy_run.py` makes the rest wait their turn, and with the gate for tests on, nothing new starts above a load of 3 for each core (D-100). It works only for what is started through it, so the souls and the workers' rules require that.
- **Code limits.** `[quality]` in the profile. The policy doesn't decide on them: the Reviewer's score does, and for an app whose checks run on this Mac the checks fail over a limit.
- **Review rounds.** `max_review_rounds` (default 2) and `max_ci_attempts` (default 3). Past the limit, a new worker start for that ticket is refused until the Architect records a call. A `FIX` found in a retest doesn't count, and one that only failed the full check counts as a check attempt instead. A check run that was cancelled or went stale counts as nothing, though it still blocks a merge. With `step_up`, three more of each are allowed after the call instead of one (D-105).
- **Merge rules.**
  - Nothing cancelled is merged, whether it's a ticket or a whole idea.
  - Nothing of a reopened idea is merged until a new plan is approved, and no worker or set-up step starts on its tickets. Taking it out of staging, a quick fix to the live app and copying that fix back still go ahead (D-062).
  - Every reviewed merge, quick fixes included, must have been tested with the newest commit on its target branch.
  - Into `feature/*`: `PASS` on the current head and passing checks. Here a check of only the changed side is enough (D-079).
  - Into `develop` or `main`, from anywhere: the checks covered the whole app. If that's unknown, the answer is no.
  - Into `develop` from a feature or tweak: also the staging slot must be free (D-064). From `main` (after a quick fix): passing checks.
  - Into `main` from `develop`: releases not paused, no open P0 or P1 incident, every design on `develop` approved at G3, no cancelled feature still on `develop`, no undone release still waiting for its fix there, and staging's live checks passed on that exact commit.
  - Into `main` from `hotfix/*`: `PASS`, passing checks and your quick-fix 👍.
- **Undo is always allowed,** even when paused or stopped.
- **Stale state means paused.** If the policy can't get fresh readings, it refuses.

**What each crew state allows:**

| | Working | Wrapping up | Stopped |
|---|---|---|---|
| New design, plan or critic; a new ticket or a retry with no open pull request | Yes | No | No |
| Fix round on a ticket with an open pull request, reviews, retests | Yes | Yes | No |
| Merge into a feature branch or staging | Yes | Yes | No |
| Release from staging to production | Yes | No, it needs a 30-minute watch | No |
| Quick fix with your 👍 | Yes | Yes | No |
| Monitor, its watchers and the Release bot during an open P0 or P1 | Yes | Yes | Yes |
| Undo | Always | Always | Always |

An idea with a `cancel_requested` starts and merges nothing in any state, until it's dropped. The one exception is the Release bot's pull request that takes it back out of staging.

"Yes" means the state doesn't block it. Every other rule above still applies.

#### How it is enforced

**Planned, not built yet.** For now the limits are instructions: each bot runs `crewcontrol.py` before it starts or merges anything, and stops when it says no. This is the plan: a CrewControl Orca plugin with the `trusted-worker` profile registers hooks.

| Hook | Action |
|---|---|
| `agent.launch.before` | Covers every agent start: tabs, CLI, automations, orchestration and bots. Refuses with a reason when the policy says no. |
| `workspace.create.before` | Refuses new worktrees past capacity. |
| `agent.tool.before` | Refuses `gh pr create` past `max_open_prs`, and `gh pr merge` that breaks the merge rule. **Claude Code only.** Other agents just report the call, which is one reason the Project Manager and the workers run on Claude. |

Hooks are set with `"onError": "deny"`, so a crash or timeout blocks rather than allows. A hook must answer within 2 s, so the plugin keeps a **cached snapshot** instead of computing on demand. The snapshot refreshes on `agent.status.changed` and `workspace.created/removed` events and on a timer. A snapshot older than its time limit counts as stale, which means deny.

| Reading | Source |
|---|---|
| Plan usage % and reset time | `orca account list --json` → `result.rateLimits.<provider>` |
| Dollar spend, shown but not limited | Codeburn (Mac-wide) |
| Live workers | `orca orchestration worker-list --json` (`--include-remote`) |
| Open pull requests and checks | One GitHub query |
| Crew state, verdicts, review rounds, Architect calls, your 👍 | A small ledger file the bots add to with `scripts/ledger.py`, at `.crewcontrol/ledger.jsonl` |
| Staging commit and its live-check result, open incidents | GitHub deployment and workflow status, and the ledger |
| Agent states | `orca agent list --json` |

The plugin will also add a plain status bar item, for example "Dark mode · 3 of 5 done · Needs you: 0 · Plan 41%". It will also add a sidebar panel showing each design's stage, its cards and the last refusal reasons.

`crewcontrol.py` stays the single decision function, and the plugin will call it on each refresh. It has these commands:

- `check` (may this start?)
- `merge` (may this pull request merge, by the branch flow above?)
- `rollback` (always yes)
- `models`

They read the project profile and a snapshot of readings, which `scripts/snapshot.py` takes in a few seconds. See [snapshot.md](snapshot.md) and [policy.md](policy.md).

**Block list.** Claude bots have full access, so `bots/shared/blocked-actions.json` refuses the actions that are hard to undo: deleting a GitHub project or changing who can see it, overwriting or deleting shared work, pushing straight to `main` or `develop`, merging (except the Project Manager and Release bots), and changing GitHub secrets or another bot's settings. `./setup --yes` installs it (D-032). It also refuses other ways to write the same thing: an option between `git` and `push` other than `-C`, a repository option before `gh`'s `merge`, the same change through `gh api`, and starting the programs of Windows from Ubuntu (D-094). It still catches slips only: a plain `git push` while on `main`, or a command inside `bash -c`, gets through. A computer can add rules of its own in `.local/blocked-actions.json`, for example to protect another project's files (D-056). One exception: `new_project.py publish` may push the first version of a new project, to a private GitHub project that is still empty (D-050).

**Incidents.** During an open P0 or P1 incident, the Monitor, its watchers and the Release bot may start even when paused, stopped or past a plan limit, so watching and undoing are never blocked.

#### What it cannot enforce

- Lanes and read-only reviewers. Prompts, permission modes and required checks make these likely, not guaranteed.
- Merges by agents other than Claude Code, or merges made in the GitHub UI.
- Agents on SSH or WSL hosts. This is about the planned plugin: its hooks don't reach them yet. On a Windows PC the whole crew runs on a WSL host, so the plugin would stop nothing there. The block list is something else: Claude Code's own rules, which it reads on the computer it runs on.
- Restored saved sessions, which aren't hooked. After a restart, Orca may continue an old chat even if the crew was stopped. The souls tell a bot to check the crew's state before it does anything.

### Required Orca settings

The person's version, with what a new Orca starts with, is in [SETUP.md](../SETUP.md).

| Setting | Value | Why |
|---|---|---|
| Settings → Agents → Agent permissions | Full access, plus the block list for each bot | The default. Nobody has to press Allow; the actions that are hard to undo are refused (D-032) |
| Settings → AI Provider Accounts → Switch accounts automatically | Off | Otherwise a limit just moves work to the next account. While it's on, the next setting can't be off. |
| Settings → Chat UI → Resume chats when usage limits reset | Off, or included in the policy | On by default. It resumes spending without asking. |
| Settings → Chat UI → Resume running chats on restart | On | The default. Chats that were cut off continue after a restart. |
| Settings → Artifacts → Allow publishing public artifact links | Off, unless specs may be public | On by default |
| GitHub rules on `main`, `develop` and `feature/*` | As in [Branches, environments and releases](#branches-environments-and-releases) | Approvals can't be required |
| GitHub environments `staging` and `production` | Separate secrets for each | Staging must never hold production keys |
| Settings → Agents → Keep computer awake, or a paired server | On | Off by default. Bots only work while their host is awake |

### Oversight

- **One view.** The CrewControl panel (planned) and the Activity Center (experimental).
- **Crew view.** A live page with the crew, the tickets and the feature on its way to live. `./crew-view` starts it, only when you ask (D-060). It draws from the same roll call as the Project Manager (D-043). It only reads, and nothing here depends on it. When you ask, your iPhone can watch too, through a private link (D-080). Three small dials show how busy the Mac is (D-093). Each robot wears the mark of Claude or ChatGPT on its shoulder, and holds a better tool the stronger its model is set (D-104).
- **Status updates.** Ask the Product Owner. It takes a fresh reading each time.
- **Roll call.** Every idea and ticket, its last save point and who has it. See [Save points](#save-points).
- **Linear.** The same tickets on a board you can open any time. It's a copy, so it can lag behind.
- **Alerts.** Critical security findings go straight to you: the finding first, one to three bullets, no secret values.
- **Workflow review, on request.** Use Codeburn and `orca account list` to find where tokens go, then tune models, effort, batch size and crew size.
- **Audit.** `orca search` over transcripts, bot run history, pull requests, Linear history and the ledger.

### Setting up

The crew installs from its repository (D-056). Someone clones it on a Mac, opens it in Orca and tells an agent "Set up the crew". [SETUP.md](../SETUP.md) is the person's guide, and [AGENTS.md](../AGENTS.md) the agent's.

**On a Windows PC** (D-094, not tried on a real one yet) the crew runs in Ubuntu inside Windows (WSL2). Orca's window is in Windows, and this folder, the apps, the tools, the sign-ins and all eight bots are on Orca's WSL host. Apple apps, crew view on an iPhone and its dials need a Mac. [windows.md](windows.md) is the guide.

- **`./setup`** shows what's done, and ends with exactly one next step, marked You or Agent. It changes nothing, so it's safe to run any number of times. `./setup --yes` also gives the bots that exist their souls and block list, and backs up the old ones.
- **The person makes the first bot, `ProductOwner`, by hand,** because Orca refuses an offer from outside a bot's chat. That bot offers the other seven, and the person presses **Create bot** on each card. Nothing goes round that card.
- **Souls hold no real path.** `{{CREWCONTROL}}` stands for this folder, and is filled in when a soul is installed.
- **Someone else's bots are left alone.** If a bot with one of the eight names isn't ours, `./setup` names it. Its instructions are replaced only after a yes, with `./setup --yes --replace <Name>`.
- **Sharing.** `scripts/share_copy.py` makes a clean copy, without the private files and the history. The other person gets its GitHub address, because updating needs it.
- **Updating goes by itself** (D-097). An automation runs `scripts/update.py` every hour, without AI. It takes the newest release on GitHub, when no bot or worker is busy or after a day, and only on top of an unchanged copy. Then it runs that version's own `./setup --yes`. The Product Owner speaks up only when something stays in the way. "Switch off automatic updates" ends it.
- **Releases** (D-098). Improvements collect on `main`, and only through pull requests whose tests passed. Every Monday GitHub runs the tests once more and makes a release of what is new. The owner can also ask for one at any time.
- **Moving the folder** needs `./setup --yes`, and new automations, because those hold full paths ([runbook](runbook.md#moving)).
- **What stays on the old computer:** chats, the bots' memory, `.local/` and each project's `.crewcontrol/`.

### Optional parts

What only some apps need is an optional part, so the crew stays the same for every kind of app (D-090). An app has none until its owner says yes.

| Part | For | What it adds |
|---|---|---|
| `browser` | Websites and web apps | How the crew looks at a page and takes pictures of it |
| `apple` | iPhone, iPad and Mac apps. Only on a Mac | Xcode, simulators and Swift |
| `screens-first` | Any app with a screen | A rough page early, with pictures for you. Work without a screen doesn't wait for it |
| `one-xcode` | Apple apps where agents get in each other's way. Only on a Mac | One agent at a time in Xcode, on the whole Mac |

1. **Notice.** The Product Owner looks for what fits when an idea starts, from the names of the app's files. Any bot can suggest one to it.
2. **Ask.** One question, in plain words: what you get, what you have to do, what it costs. A part the crew can't go on without is asked about at once. A useful one waits until nothing else is open, one a week at most.
3. **Set up.** The crew does its part, and brings you yours one step at a time.
4. **Check.** It's on only once its check worked. Then every bot and worker on that app reads its rules.

Your answers stand in the app's facts file, under Components. After "Not now" or "No" it isn't offered again, unless you ask or the crew can't go on without it. Say so to turn one off. A part that can't work on this computer isn't offered (`platforms`, D-094). [components/README.md](../components/README.md) says how to add a new one.

### Repository layout

```
crewcontrol/
  SETUP.md               the person's guide: from a blank Mac to a running crew
  AGENTS.md, CLAUDE.md   for an AI agent that opens the repository
  README.md, CHANGELOG.md, LICENSE
  setup                  what's done and what's next; runs scripts/setup_crew.py
  crew.toml              every bot: name, soul folder, role, job, who it messages
  bots/                  souls, copied into ~/.orca/bots/<bot>/SOUL.md by ./setup --yes
    product-owner/ designer/ architect/ project-manager/ builder/ reviewer/ release/ monitor/   SOUL.md each
    product-owner/new-app.md, product-owner/components.md, architect/tickets.md, project-manager/roll-call.md, release/set-up.md
                         reviewer/readers.md and reviewer/readers/: the readers' rules and their five guides
                         reviewer/judge.md: the rules of the worker that gives the verdict
                         procedures read when needed
    shared/worker.md     the coding worker's rules
    shared/watcher.md    brief for read-only watcher workers
    shared/blocked-actions.json   the block list
  components/            the optional parts: a folder each, with component.toml, setup.md and rules.md
  templates/             design-doc, plan, plan-brief, ticket, verdict, blocked-card,
                         acceptance-pack, status-update, security-alert, release-notes,
                         incident, quick-fix, setup-step, environments, project
    ci/                  GitHub Actions starting templates and deploy-contract stubs
  plugin/                planned, not built yet: orca-plugin.json, worker, panel
  scripts/setup_crew.py  the checks behind ./setup
  scripts/install_bots.py   proposes the bots, installs souls and the block list
  scripts/share_copy.py  makes a clean copy to give to someone else
  scripts/heavy_run.py   shared queue for tests, full checks, app builds and simulators
  scripts/room.py        whether there's room for one more: the gate for tests, and what is urgent
  scripts/room_report.py compares the tests before and after the gate was switched on
  scripts/code_score.py  scores a change against the app's limits; swift_score.py counts Swift for it
  scripts/review_waiting.py   precheck for the review sweep
  scripts/snapshot.py    takes the live readings
  scripts/card.py        records the cards you get and your answers
  scripts/idea.py        which chat an idea belongs to, and where every idea stands
  scripts/ledger.py      adds a save point, repairs the ledger, keeps Linear matching
  scripts/roll_call.py   finds every last save point, and what has stalled
  scripts/crew_state.py  working, wrapping up or stopped
  scripts/hold.py        work held on purpose, with a reason and a time to look again
  scripts/save_docs.py   saves a design and its plan to GitHub
  scripts/this_computer.py  what differs on a Windows PC
  scripts/update.py      takes a new release of CrewControl by itself
  scripts/release.py     makes a release; .github/workflows/release.yml runs it
  scripts/projects.py    which apps are on this computer, and whether each has a Linear workspace of its own
  scripts/fresh_code.py  a read-only copy of the app's newest code, for the bots that read it
  scripts/components.py  the optional parts: which fit an app, and which its owner wants
  scripts/new_project.py sets up the local side of a new project, and publishes it to GitHub
  crewcontrol.py         policy decision function
  examples/              profile and snapshot
  docs/                  design.md, design.html, crew.md, windows.md, decisions.md, ideas.md, runbook.md, snapshot.md, policy.md
  tests/
```

`prompts/` was retired in favour of `bots/`. Orca writes `SOUL.md` only when it is missing and overwrites the generated `AGENTS.md`, `CLAUDE.md` and `bot.json`, so only `SOUL.md` is version-controlled.

## Rollout

The order the crew itself is built and proven in. They aren't steps you have to pass: setting up an app doesn't wait for them.

| Phase | Deliverable | Exit test |
|---|---|---|
| 0 | Settings hardened, and the things to test (below) checked | Results recorded in this doc |
| 1 | Read-only plugin: snapshot, status bar and panel, no hooks | The panel matches reality for a week |
| 2 | Designer, Architect (with critic loop) and Project Manager, plus templates and the `crew` room | A real feature reaches G2 with a plan brief you understood without help |
| 3 | Builder plus enforcing hooks, `max_builders = 1` | A start past a limit is refused with a reason |
| 4 | Reviewer, its readers, escalation ladder, staging and the acceptance pack | A feature goes from G2 to an acceptance card with a staging link, without you relaying anything |
| 5 | Release and Monitor bots, both environments, pipelines, live checks | A feature goes from G3 to "It's live", and a deliberately broken test release on staging is undone automatically |
| 6 | Scale: paired always-on server, more builders, cloud VM sandboxes | Spend per shipped feature is stable |

## Defaults

How the crew works unless you change it. The reasons are in [decisions.md](decisions.md).

1. **Who writes the code.** Claude workers by default (D-011). An app can opt into Codex coding without the Xcode seat (D-101). The planned plugin can only stop Claude mid-task. See the [remaining gaps](codex.md).
2. **How spending is capped.** A percentage-of-plan limit for Claude and Codex is the hard stop. There's no monthly dollar limit (D-012, D-037).
3. **Where the team runs.** Your Mac, or a Windows PC with WSL (D-094), kept awake, to start. It moves to an always-on server at phase 5 (D-013).
4. **Who presses Merge.** The Project Manager merges into staging, and the Release bot ships to production right after your 👍 (D-014, D-017).
5. **Quick fixes.** One tap from you before a fix goes live. Undoing a release never needs you (D-019).
6. **One feature on staging at a time**, to start (D-018). Once you're shipping several features a week, feature switches are the next step: features go live hidden, and you turn them on.

7. **One contact.** You talk only to the Product Owner (D-041). It chases work until the plan is approved, and the Project Manager after that (D-046).
8. **Every handoff is a save point.** If the computer stops, work picks up from there. Starting a step again is fine (D-044).
9. **Bugs go straight in,** with no design approval (D-047).
10. **An idea can be cancelled at any stage** (D-048).
11. **Every bot uses Linear** (D-049), with one workspace per app (D-055).
12. **Existing apps come in by a separate pipeline** ([takeover.md](takeover.md), D-068).

Turning the crew off and on is in D-045, and installing it in D-056.

Still to come, once per project: **hosting**. The Release bot recommends a provider, with its monthly cost, in the first plan brief.

## Things to test in phase 0

These are technical checks the crew runs. They aren't decisions for you.

1. **Direct messages.** Does a handoff message from one bot wake another? The whole handoff design depends on this. Confirmed between two bots on 2026-12-23 (T7).
2. **Room handoffs.** Does a bot's own `@Member` line wake that member? Nice to know, but nothing depends on it now.
3. **Approve command.** Orca 1.4.316 has `orchestration approve`, for when you let coordinators approve workers' permission prompts. Not tried yet.
4. **Previews.** Can the Reviewer run the app and take screenshots for every project type you use, with the Orca browser or HTML preview?
5. **Test accounts.** Can a bot use the sign-in you made for a test account in Orca's browser? The results are in [decisions.md](decisions.md#phase-0-test-results).

## Risks

| Risk | Mitigation |
|---|---|
| Nothing enforces the limits yet | The bots check the policy before they act. The plugin is planned. Orca's plugins are Alpha, so it will refuse when it fails (`onError: deny`). |
| Tool hook only blocks Claude Code | Capacity is also enforced at launch and worktree creation. The merging bot runs on Claude. |
| Bots act as you everywhere, with full access | Block list, least connectors, required checks |
| Review loops never converge | Small tickets, a clear bar for what blocks, two rounds, then the Architect and a fresh builder (three with `step_up`, each stronger), then a Blocked card |
| A change is opened or fixed and nobody reviews it | The Builder always asks for the review, and the sweep catches a miss within about 40 minutes |
| Two changes pass alone but break together | Each is tested with the latest version, and again if other work lands before the merge |
| Too many test runs overload the computer | Workers test only their own change, heavy tickets go one at a time, and `max_heavy_runs` with the shared queue covers app builds too |
| A worker starts something heavy outside the queue | Its rules forbid it, but nothing stops it. A failure on an overloaded Mac never counts as a failed check. |
| You get asked technical questions anyway | The plain-language rule is in every soul. The Product Owner is the only bot that writes to you. |
| Work from a rejected design gets built | Parking the idea, and the Architect going through every unfinished ticket (D-062) |
| A bot skips a procedure file | The soul says in bold to read it first. A test checks that every file named exists. |
| The computer stops in the middle of work | Every handoff is recorded before it's sent, workers save as they go, and the roll call restarts what stopped |
| Two workers end up in one worktree after a restart | The roll call looks twice. The Builder starts nothing where it can't confirm the old worker stopped. |
| The live app breaks while the crew is off | The Product Owner says so each time you stop the crew. No release goes live during a wrap-up, and the pipeline undoes one that fails right after going live. |
| The ledger is damaged or lost | Lines are checked and written straight to disk, and a damaged line can be repaired. There's no copy off this computer yet (I-045). |
| A cancelled feature goes live by accident | GitHub is checked as well as the ledger, and no release goes ahead while it's still on `develop` |
| Save points have been reviewed and simulated, but not tried with live bots | T13 to T16 on the practice project first. See [the reviews](decisions.md#reviews-before-the-first-live-run). |
| Linear shows something out of date | It's only a copy. Start-up corrects it. |
| Two apps' tickets have the same number | The profile names the app's workspace, and every Linear command uses it |
| The repository folder moves, and the automations fail quietly | The [runbook](runbook.md#moving) says how to make them again. `./setup` reports the ones that point to an old folder. |
| A design change slips in as a bug | The Product Owner's test: if it changes what you agreed to see, it isn't a bug. You still try it before it goes live. |
| The Product Owner approves a plan it misread | It may only approve plans that match your design, and it says so in the record. You still try the result before anything goes live. |
| Something gets lost on the way to the Designer and back | Your words are quoted exactly and pictures are shown unchanged |
| Plan brief hides a real trade-off | The critic checks the brief against the plan. Product-level trade-offs must appear as questions. |
| Review bottleneck | Review batches. Add a second reviewer only when the queue persists. |
| Long messages lose detail | Pass links, not content |
| Prompt injection via tickets, pull requests or Slack | Treat them as data. The block list refuses the worst actions, but it isn't a security wall. |
| A bad release reaches users | Staging first, live checks, automatic undo, 30-minute watch window |
| Staging drifts from production | Same pipeline and same commit. The Release bot checks for drift weekly, when the Monitor asks. |
| A staging key can also reach production | Use hosts with keys limited to one project, or separate accounts. The Release bot notes this in `ops/environments.md`. |
| Monitoring touches real users | Test account only, test-mode payments, no load tests |
| A data change can't be undone | Backup first. Data changes must work with both the old and new app. |
| Too many alerts | Scripted checks wake the Monitor only on failure. Small issues go into the daily line. |

## Sources

- Orca docs at github.com/stablyai/orca `docs/site/content/docs`, especially the bots, CLI orchestration, automations and plugin host API pages
- Live CLI checks on Orca 1.4.312: `orca automations trigger-options`, `orca account list --json` and `orca --help`
- CLI checks on Orca 1.4.316
