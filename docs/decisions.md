# Decision log

Every decision about how CrewControl works goes here, newest last. The design ([design.md](design.md)) says what the flow *is*; this log says *why*, and when it changed.

"You" and "the owner" in the entries below are the person CrewControl was first built for, and the tests ran on that person's Mac.

## How to change the flow

1. **Capture.** Drop the idea in [ideas.md](ideas.md). One line is enough.
2. **Shape.** Talk it through. Decide what changes for you, for the crews and for the policy.
3. **Decide.** Add an entry below with status `Proposed`. It becomes `Accepted` with your 👍. If it replaces an earlier entry, mark that one `Superseded by D-xxx`.
4. **Apply.** Update `docs/design.md` and `docs/design.html` together, then the souls in `bots/`, the `templates/` and the policy in `crewcontrol.py`, as needed.
5. **Record.** Add a line to [CHANGELOG.md](../CHANGELOG.md) and commit, with the decision number in the commit message.

Statuses: `Proposed` (waiting for your 👍) · `Accepted` · `Testing` (accepted, but depends on a phase 0 check) · `Superseded`.

## Entry format

```
### D-xxx · Title
Status · date · decided by
What we decided, in one or two sentences.
Why. Alternatives considered.
Affects: design sections, souls, templates, policy.
```

---

### D-001 · Build on Orca's own features first
Accepted · 2026-12-17 · owner

The flow uses the features Orca already has: bots, group rooms, event automations, orchestration runs, worktrees and plugin hooks. CrewControl adds only crew souls, handoff templates and policy.

Why: Orca already has most of what a staffed team needs, and custom glue would drift from it.

Affects: design.md Summary.

### D-002 · Handoffs use room @mentions and GitHub events, not Linear
Testing · 2026-12-17 · lead agent · room @mentions replaced by direct messages in D-023, GitHub events by D-038

Bots hand off by @mentioning the next bot in the `crew` group room, and through GitHub events (`pr_opened from=me`, `ci_failed`). Linear changes are never used as a trigger.

Why: Orca bots act as you, and your own Linear changes never start a bot rule. This was checked against `orca automations trigger-options` on Orca 1.4.312.

Depends on phase 0 test T1: does a bot's own `@Member` line wake the member?

Affects: design.md Handoffs, every soul.

### D-003 · Limits are enforced by an Orca plugin, not by prompts
Accepted · 2026-12-17 · lead agent

A CrewControl plugin hooks `agent.launch.before`, `workspace.create.before` and `agent.tool.before`. It decides from a cached snapshot, with `onError: deny`; a stale snapshot means deny. `crewcontrol.py` is the single decision function.

Why: prompts make limits likely, not guaranteed. Hooks must answer within 2 s, hence the cache.

The plugin isn't built yet.

Affects: design.md Policy.

### D-004 · The owner is the product owner
Accepted · 2026-12-18 · owner

You decide *what* gets made and whether the result is right. The team decides *how*. You never read code, review pull requests or choose between technical designs. Every message to you is in plain language and offers options with a recommendation.

Why: you're not a software engineer, and the crews exist to do that work.

Affects: design.md Part 1, every soul, owner-facing templates.

### D-005 · The Architect writes tickets; a Project Manager runs them
Accepted · 2026-12-18 · owner

The Architect splits the design into tickets as part of the plan. A new Project Manager bot does the rest:

- starts the tickets in order and tracks them;
- counts review rounds;
- merges finished pieces;
- writes every card you see after design.

It replaces the old Director role.

Why: writing tickets takes engineering judgment, while running them is project management. Without a Project Manager, running them falls to you.

Affects: design.md crews, `bots/project-manager/`, `prompts/director.md` (retired).

### D-006 · Escalation ladder: 3 rounds, then the Architect, then you
Accepted · 2026-12-18 · owner · round limit changed to 2 in D-026

1. The Builder and Reviewer get up to 3 fix rounds.
2. Then the Architect makes the technical call, and the Builder gets one more round.
3. You get a Blocked card only if:
   - the work still fails after the Architect's call;
   - it's a product question;
   - or the fix goes beyond the approved size or spend.

Failing checks follow the same limit (`max_ci_attempts = 3`).

Why: you asked that the team resolve problems itself and come to you only after 3–4 rounds.

Affects: design.md escalation ladder, Builder, Reviewer, Architect and Project Manager souls, policy round limits.

### D-007 · The Architect reviews its own plan with an independent critic
Accepted · 2026-12-18 · owner

A read-only critic on a different model checks the plan, up to 3 loops, before you see it. Tweaks get one pass without a critic.

Why: you give a thumbs-up, not a technical review, so the technical review has to happen inside the team.

Affects: design.md Architect, `bots/architect/`, `templates/plan.md`.

### D-008 · Three thumbs-ups: design, plan brief, acceptance
Accepted · 2026-12-18 · owner

- **G1** "This is what I want."
- **G2** 👍 "Matches what I asked for," given on a one-page plan brief.
- **G3** 👍 "Ship it," given after seeing the feature working in an acceptance pack.

You never approve pull requests.

Affects: design.md pipeline, templates.

### D-009 · Work comes in three sizes
Accepted · 2026-12-18 · owner

The size sets how much ceremony a piece of work gets.

- **Tweak:** one combined G1 and G2.
- **Feature:** the full flow.
- **Foundation:** split into milestones.

Why: ideas range from a color change to a new product.

Affects: design.md Sizes, Designer and Architect souls.

### D-010 · One feature branch per design, with guarded merges
Superseded by D-015 · 2026-12-18 · lead agent

Ticket pull requests merge into `feature/<slug>` once the Reviewer passes them and checks pass. The feature branch merges to `main` only after your G3 👍. Required checks and the plugin's merge check guard both.

Why: every pull request is opened under your account, and GitHub doesn't let authors approve their own, so a required approving review can't work.

Affects: design.md Branches and merging, policy merge rule.

### D-011 · Who writes the code
Superseded in part by D-101 · accepted · 2026-12-23 · owner

Claude workers, with Codex as a read-only second-opinion reviewer. The alternative was Codex workers.

Why: the plugin's tool hook can only stop Claude Code agents mid-task.

### D-012 · How spending is capped
Superseded in part by D-037, which drops the dollar ceiling · 2026-12-23 · owner

Both limits.

- A percentage-of-plan cap from `orca account list` is the live hard stop.
- A monthly dollar ceiling from Codeburn is the backstop.

### D-013 · Where the team runs
Accepted · 2026-12-23 · owner

This Mac, kept awake, to start. Move to an always-on paired server at phase 5.

### D-014 · Who presses Merge
Accepted · 2026-12-23 · owner

The crew. The Project Manager merges into staging, and the Release bot ships to production right after your 👍 (D-017). The alternative was that you press Merge in GitHub yourself.

Profile field: `[merge] who_merges`.

### D-015 · Two environments: `main` is production, `develop` is staging
Accepted · 2026-12-18 · owner

- `main` deploys straight to production through CI/CD.
- `develop` deploys to a live staging copy on the same infrastructure.
- Feature branches come off `develop`; quick fixes come off `main`.
- A feature goes from its branch to `develop` (staging), where you try it. After your 👍 it goes from `develop` to `main` (production).
- G3 now happens on staging: "Tried it. Ship it."

Why: you asked for it. It also closes two gaps: you get somewhere to try features before they go live, and nothing can reach users without passing staging first.

Supersedes D-010's "feature branch merges to `main`".

Affects: design.md (Branches, environments and releases), Project Manager, Builder, Reviewer, policy merge rules.

### D-016 · A Monitor watches staging and production
Accepted · 2026-12-18 · owner

A Monitor bot, with short-lived watcher helpers, watches in four layers:

- scripted live checks every 15 minutes and after each deploy;
- error-tracker and uptime alerts;
- AI walk-throughs in a real browser after each release and daily;
- a 30-minute watch window after each release.

It never touches real users' data, and its only power is to ask for an undo.

Why: you asked for a team that watches and tests in production, especially after deployment.

Affects: design.md Monitor, `bots/monitor/`, templates.

### D-017 · A Release bot owns environments and shipping
Accepted · 2026-12-23 · owner

A seventh bot does the shipping:

- sets up hosting, both environments, pipelines, backups and the deploy contract;
- ships `develop` to `main` after G3;
- undoes bad releases;
- runs the quick-fix lane.

Why: putting code live is its own skill, with its own risks. The Project Manager runs work but shouldn't hold deploy power. The alternative is to fold this into the Builder, which mixes writing code with shipping it.

### D-018 · Only one feature waits on staging at a time
Accepted · 2026-12-23 · owner

Only one design waits on staging for your 👍 at once. Other finished features wait on their own branches, already built and reviewed.

Why: what you try is exactly what ships, and "Not quite…" never holds up another feature that's already on staging. When throughput grows, switch to feature switches (I-003).

### D-019 · Undo is automatic; quick fixes need one tap
Accepted · 2026-12-23 · owner

- A failed live check right after deploy undoes the release automatically.
- The Monitor can also ask the Release bot to undo, with no approval needed.
- A quick fix (`hotfix/<slug>` from `main`) goes live after a Reviewer `PASS`, passing checks and your one-tap 👍.

Why: undoing restores a version you already approved, so it's always safe. A fix is new code.

### D-020 · The deploy contract: five commands per project
Accepted · 2026-12-18 · lead agent

Every project provides `scripts/deploy`, `smoke`, `rollback`, `backup` and `health`. The pipelines (`templates/ci/`) and bots only ever call these.

Why: CrewControl stays the same whatever the hosting; only the five scripts change.

### D-021 · Staging uses fake data and test-mode services
Accepted · 2026-12-18 · lead agent

Staging has:

- its own database with fake data;
- separate secrets;
- test-mode payments, email and texts;
- a private, unindexed link.

Real user data is never copied to staging. Data changes must work with both the old and new app, and production releases that change data are backed up first.

Why: staging must match production in how it runs, never in whose data it holds. An undo must never strand data.

### D-022 · Release rules enforced by policy
Accepted · 2026-12-18 · lead agent

The policy adds three rules:

- **Into `develop`:** needs a free staging slot.
- **From `develop` into `main`:** needs every staged design approved at G3, staging's live checks passed on that exact commit, no open P0 or P1 incident, and releases not paused.
- **Undo:** always allowed, even when paused.

Affects: `crewcontrol.py`, design.md Policy.

### D-023 · Bots hand off by direct message
Accepted · 2026-12-23 · owner

Every handoff is a direct message to the next bot (`orca orchestration send --to bot:<Name> --type handoff`). The `crew` room keeps a one-line record, and nothing depends on it.

Why: it had already worked in daily use. Room @mentions have never been tested. Test T7 confirmed it between two bots on 2026-12-23.

Replaces the room @mentions in D-002. Affects: design.md Handoffs, every soul, runbook, verdict template.

### D-024 · Every fix gets an explicit re-review request, with a sweep as backup
Accepted · 2026-12-23 · owner

After pushing a fix, the Builder messages the Reviewer. Every 30 minutes a script looks for anything missed, and wakes the Reviewer only if something is waiting.

Why: the design relied on `github.pr_pushed`, which never fires for work done under the owner's account. Work would have stalled after the first `FIX`.

Affects: Builder and Reviewer souls, runbook 0.7, `scripts/review_waiting.py`, ledger event `review_started`.

### D-025 · A change is tested with the latest work before it merges
Accepted · 2026-12-23 · owner

The Reviewer tests each change merged with the newest version of its target branch. If other work lands before the merge, the Reviewer retests the two together. A retest isn't a review round. The policy refuses a merge when the test is out of date or unknown.

Why: two changes can each pass alone and break together. Releases aren't covered by this rule: staging's live checks on the exact commit already guard them.

Affects: `crewcontrol.py`, snapshot fields `base_sha` and `tested_base_sha`, ledger event `retested`, Reviewer, Project Manager and Release souls, verdict template.

### D-026 · The Architect steps in after two failed reviews, and a fresh builder takes over
Accepted · 2026-12-23 · owner · what follows the Architect's call added in D-054

Round 1 goes back to the same builder. If round 2 fails, everyone stops patching. The Architect looks at the whole approach and makes the call, and a fresh builder gets one last round. After that it's a Blocked card.

Why: fresh eyes alone don't clear most stuck changes. With nobody to make the technical call, it goes to the owner. Combining the two is our own idea and isn't proven yet.

Changes D-006's three rounds to two. `max_ci_attempts` stays at 3. Affects: `max_review_rounds` default, design.md escalation ladder, four souls, templates.

### D-027 · Two heavy test runs at once
Accepted · 2026-12-23 · owner · extended by D-077

At most `max_heavy_runs` (default 2) full test runs or app builds run at once on the computer, across every crew and project. The rest wait their turn.

Why: many builders at once can overload a Mac. Limits on builders and spending don't prevent that. The queue works only for checks started through it, so the souls require it.

Affects: profile `[limits]`, `scripts/heavy_run.py`, Builder, Reviewer and Project Manager souls.

### D-028 · New looks are explored widely before one is chosen
Accepted · 2026-12-23 · owner

For a new look, the Designer shows at least four rough directions with the same content, narrows them with you and makes one clickable. It then improves usefulness, then looks, and tries it with a realistic amount of content before G1. Your likes and rejections are written down in your words. Tweaks skip this.

Why: it's how good looks have been settled before.

Affects: Designer soul, design doc template.

### D-029 · Tickets stay under about 1,000 changed lines
Accepted · 2026-12-23 · owner

The Architect splits bigger tickets before work starts. The Builder stops and asks for a split if one grows well past that. Generated files don't count.

Why: large changes are the ones that get stuck. The exact number is a judgement, so it's a rule for the bots and not enforced by the policy.

Affects: Architect and Builder souls, critic checks, ticket and plan templates.

### D-030 · Crew view lives in CrewControl
Accepted · 2026-12-23 · owner

Crew view is a planned page that shows the crews at work. Its design is kept with CrewControl, but isn't in shared copies. Nothing depends on it.

### D-031 · Messages between crew bots are pre-approved
Superseded by D-032 · 2026-12-23 · owner

Bots can message each other and answer without a permission press. Everything else still asks, including messages to bots outside the crew or on another computer.

Why: in test T7 both bots stopped until the owner pressed Allow, once for 12 minutes. The rule matches only the plain `orca` command, so the souls tell bots to type it that way.

The catch: one bot can set another to work without the owner seeing it first. G1, G2 and G3 don't change.

The other five bots get the same rules when they're created, if the owner agrees.

Affects: `bots/shared/messaging-permissions.json`, every soul, runbook 0.4.

### D-032 · Bots have full access, with a short list of blocked actions
Accepted · 2026-12-23 · owner · rules for one computer only moved to a file of their own by D-056, list made stronger by D-094

Bots never stop to ask for permission. A block list refuses the few actions that are hard to undo:

- delete a GitHub project, or change who can see it;
- overwrite or delete shared work, or push straight to staging or production (`develop`, `main` or `master`);
- merge, unless it's the Project Manager or the Release bot;
- change passwords and keys stored on GitHub, or another bot's settings;
- edit the owner's other project's files with the file-editing tool.

Why: approving each command was tiring, and with full access only a bot's instructions keep it to its job. Tests in a throwaway copy showed the list holds even with full access, and that normal pushes still work.

Limits: the list catches slips. It isn't a security wall, because a command can be written another way. Coding workers get it only from the project they work in, so add it there too. The Release bot needs the owner's help, or another route, to create `develop` in a new project.

Replaces D-031 and the per-bot permissions. Affects: `bots/shared/blocked-actions.json`, `scripts/install_bots.py`, runbook 0.4, design.md.

### D-033 · Crew view follows a feature all the way to live
Accepted · 2026-12-23 · owner

Crew view keeps the look you approved and now matches CrewControl:

- All seven crews are shown. Only the ones with work have words.
- A release line under the tickets carries each finished feature through staging, your try, going live and the watch.
- The header shows only cards from your Needs you list. An incident turns it red.
- A ticket shows "round 2 of 2", then the Architect deciding, then a fresh builder's last try.
- On the Dial, a feature is finished when it's live, not when its last ticket is done.

Why: the approved design stopped at Merge and knew three crews. In CrewControl, the part that needs you most comes after that.

How the bots record cards is D-034.

Affects: crew view only, which isn't built yet.

### D-034 · Every card is recorded when it's sent and when it's answered
Accepted · 2026-12-23 · owner

Each card that waits for you leaves one line in the ledger when it's sent and one when you answer, or when it no longer matters. The bots do this with `scripts/card.py`, never by hand.

Why: crew view must show exactly what needs you, without guessing. On Orca 1.4.316 a bot can list only its own questions, so the page can't ask Orca. A script gives every card an id, a time and a short title, and stops the same question being open twice.

It relies on the bots remembering to run it. The policy doesn't enforce that.

Also corrected: the souls sent cards with `orca bot reply --choice`, which works only in a Slack thread. They now ask in their own chat. Whether that shows in Needs you is test T9.

Affects: all seven souls, `scripts/card.py`, ledger events `card_sent`, `card_answered` and `card_closed`. `blocked_card` is gone.

### D-035 · Switching views slides sideways and keeps the header still
Accepted · 2026-12-23 · owner

When you switch crew view between Now and Project, the top bar and header stay put. Below them, one view slides out as the other slides in, in about half a second. If your Mac is set to reduce motion, the page fades instead.

Why: the owner chose it after comparing three ways in a mockup. What needs you never moves.

Rejected: Gather, where the tickets fly into the ring (recommended by the design work, slower), and a plain fade for everyone.

Affects: crew view only, which isn't built yet.

### D-036 · Live readings are taken fresh, and anything unreadable blocks
Accepted · 2026-12-23 · owner

`scripts/snapshot.py` reads Orca, GitHub, Codeburn and the project's own records in one go, and writes the readings the policy decides from. The bots run it just before each policy check. It only reads, and uses no AI.

- **A source that's down blocks, and says so.** Its readings are unknown, and the policy refuses with a reason. The file lists each problem in plain words.
- **One damaged line in the ledger makes the whole ledger unknown,** because it could be the incident or failed review that should stop the work.
- **GitHub checks the ledger.** If a change went into staging and nobody recorded it, releases wait until it's recorded.
- **After a release is undone, it needs a new 👍** before it can go live again. It takes the staging slot back.
- **Failed checks are counted from GitHub:** each version of a change whose checks failed is one attempt. Running the same version again doesn't count.
- **When several plan limits apply** (five hours, a week, a month), the fullest one counts. The separate weekly limit for Fable isn't watched.
- **An open incident without a valid severity counts as the worst kind,** so releases stop and the Monitor can still work.

Why: until now readings were typed by hand, so every check refused. Rejected: guessing or reusing the last reading when a source is down.

Affects: `scripts/snapshot.py`, `docs/snapshot.md`, the Builder, Project Manager, Release and Monitor souls.

### D-037 · No monthly dollar limit
Accepted · 2026-12-23 · owner

The monthly dollar ceiling is dropped. Work no longer stops because of dollars spent. This month's spend is still shown, and nothing depends on it.

The limits on how full the Claude and Codex plans may get (80% in the example) stay. This replaces the dollar part of D-012.

Affects: design.md Policy, `crewcontrol.py`, `examples/profile.toml`, the Project Manager soul, crew view's header. A profile that still has `monthly_cap_usd` is refused with a note to delete the line.

### D-038 · The Builder asks for every review; GitHub events aren't used
Accepted · 2026-12-24 · lead agent · confirmed by T11

The Builder messages the Reviewer for each new pull request, the same way it already does for each fix. The 30-minute sweep stays as the backup, and is turned on for every project (runbook 0.7). Workers watch their own checks and report failures to the Builder. The Builder starts each ticket as a task in its own run, and the Architect no longer makes a run of its own, which went unused every time.

Why: a practice ticket waited more than eight hours for a first review. The souls relied on `github.pr_opened`, but Orca 1.4.316 refuses GitHub rules for a bot without its own GitHub connector, and the crew has none. The sweep would have caught it, but had not been turned on for the practice project. Separately, Orca refused to let the Builder start a task in the Architect's run.

Rejected: giving the bots a GitHub connector. It needs the owner to set it up and gives the bots more access, for something a message already does.

Confirmed by T11: two new pull requests got their first review from the Builder's request, with nobody relaying.

Affects: Architect, Builder, Project Manager and Reviewer souls, the plan and ticket templates, `bots/shared/watcher.md`, design.md Handoffs, runbook 0.7. The Monitor's live-check alert (runbook phase 5) has the same limit and is still open.

### D-039 · In crew view, work is handed over in a relay
Accepted · 2026-12-24 · owner

On the Now view a clipboard stands for the ticket. When a ticket moves on, the one who has it runs to the next step, the next one hops on and takes the clipboard, and the first hops off. Figures no longer swap places or fade into each other.

- **Sent back:** the clipboard gets a red cross, and the Reviewer runs it back to the Builder. Approved: a green tick.
- **The release line** works the same way, with the feature on the clipboard.
- **The small builder that waited at Build is gone.** Its chat opens from the ticket's card.

Rejected, after watching all three side by side in `handoffs-1.html`: hatches in the line, where people climb in and out (slower), and everyone dozing at their own step (crowded with several tickets).

Affects: `crew_view/page/`, `docs/crew-view/`, idea I-042.

### D-040 · Crew view gets a crew of 24 robots, in light and dark
Accepted · 2026-12-24 · owner

The figures become robots in one style, blended from the three looks the owner liked most: Shop floor's machine bodies, Clocked on's limbs and personality, and Night shift's half-lit shading. Layout and information stay the same.

- **Three robots for each role.** They share the role's colour, prop and theme, and differ in shape, face and how they travel.
- **Light mode** on cool white (`#f7f9fb`), **dark mode** on charcoal (`#292a2f`). The robots are the same drawings in both.
- **Motion has to be smooth.** Jerky, frame-by-frame movement was rejected.

Rejected on the way: pixel art, cut paper, animals, people, beige backgrounds. The boards are `looks-1.html` to `looks-4.html`.

The owner approved the full-page version on 2026-12-24, and it is now the real page.

Affects: `crew_view/page/`, `docs/crew-view/`, idea I-043.

### D-041 · One contact: the Product Owner
Accepted · 2026-12-24 · owner · who chases stalls amended by D-046, bugs by D-047

The owner talks to one bot, the Product Owner, and opens a chat with it for each idea. It takes the idea to the Designer and the Architect, brings their questions back one at a time, and hands approved plans to the Project Manager. No other bot messages the owner. The Project Manager still runs everything between Builder and Reviewer, and the Product Owner only looks at that.

- **It approves plans for the owner** when they match the approved design: nothing missing, nothing extra the owner would see, no bigger, no cost, no data at risk, no real question open. The ledger line says `"by": "product_owner"`. Otherwise the owner gets a card.
- **It settles small questions** the design already answers, or that are barely noticeable and easy to change. It lists them on the final card.
- **Always the owner's:** designs, the final OK, going live, money, limits, users' data, dropping something, and anything that can't be undone.
- **Every design gets its own 👍,** tweaks included, before it's planned. The combined design-and-plan card is gone.
- **Every question is a recorded card,** designs included (new kinds `design` and `question`), so "what needs me?" has one true answer.

Why: for the currency change the owner had to find and answer three different bots, and the plan sat for 15 minutes unseen, almost as long as the build. In the owner's words: "I want one point of interaction that I can go to."

Rejected: the Designer as the one contact (design talks interrupted by everything else), the Project Manager (its chat is full of crew messages), and the owner approving every plan.

Replaces: the Project Manager as the owner's contact after G2, and G2 as an owner gate. Security alerts now go through the Product Owner too.

Not proven yet: two ideas at once in two chats, and a crew question landing in the right chat (T12).

Affects: every soul, `scripts/idea.py`, `scripts/card.py`, `scripts/install_bots.py`, `crewcontrol.py` (model and role), design.md, design.html, runbook, templates.

### D-042 · One Linear project per feature, run by the bots
Superseded by D-055 on 2026-12-24, before it was applied · owner

Each feature gets its own Linear project, and its tickets live there. The bots create and update it. The owner doesn't manage tickets by hand: Linear is the crew's tool.

Why: a ticket has only one project, so tickets group themselves without a hand-kept list. Alternative: labels, which are easier to forget.

Affects, once applied: Architect and Project Manager souls, `templates/ticket.md`, `crew_view/sources.py`, design.md, runbook. Not applied yet; it goes with D-043.

### D-043 · Crew view shows only what the systems and the crew's record prove
Accepted · 2026-12-24 · owner · step 1 is built

Orca and GitHub prove what they can. The ledger, written through `scripts/ledger.py` (D-044), keeps handovers, approvals, verdicts, incidents and cards. The page draws from the same roll call that wakes the Project Manager. The page shows how long each bot has been working and when it has gone quiet or stale, even though the Project Manager should catch it first. It must also run on someone else's computer. The plan is in `docs/crew-view/links.md`, which isn't in shared copies.

Why: most of the page rests on ledger lines bots write by hand. Four approved features in the practice project would show as going live with no release started.

Affects: `crew_view/`, `scripts/card.py`, the Product Owner's soul, `templates/ci/`, docs/crew-view.

### D-044 · Every handoff is a save point
Accepted · 2026-12-24 · owner

If the computer or the server stops at any moment, the work can be picked up again. Each handoff leaves a line in the project's records, and that line is the save point. The Project Manager finds each ticket's last save point and gets it moving.

- **Record first, then send.** A bot writes the line before it sends the message. If the message is lost, the record still shows whose turn it is.
- **The ledger and GitHub decide.** Linear is a copy that you and the bots can read. A problem with Linear never stops work that has its tickets.
- **A roll call every 10 minutes.** A script, `scripts/roll_call.py`, compares each idea and ticket with its last save point. It uses no AI, and wakes a bot only when something has stalled.
- **What counts as stuck.** Nothing has happened for 20 minutes, 45 for design and planning, or 60 for a review.
- **Your answers are save points too.** When you answer a card, the answer is recorded first, so it isn't lost.
- **Look twice.** After a restart, Orca itself tries to continue the chats that were cut off. So nothing is chased the first time it looks stuck, only when it is still stuck at least 5 minutes later. If the checks were interrupted, or a worker or the crew changed state in between, the first look starts again. Otherwise two workers could end up in the same workspace.
- **Two nudges, then you.** If a step is chased twice and still doesn't move, the roll call says it needs the owner. Once you have a card for it, it stays quiet, and is raised again after 24 hours.
- **No nagging.** The same stall wakes a bot again only after 20, then 40, then 80 minutes. Waiting for your answer isn't a stall.
- **Changing your mind is a save point.** If you change your mind on the final card, that's recorded, the earlier final OK no longer counts, and the idea goes back to the Designer.
- **Workers save as they go,** after each working step. A new worker decides whether to continue from that or start the ticket again.

Why: the owner wants to be able to lose power at any moment and carry on. Handoffs are the natural places to save, because the work changes hands there anyway.

Rejected:
- Relying on Orca's own resume alone. A message that a bot read but didn't act on is never sent again, and a dead worker isn't covered.
- Picking up at the exact point inside a ticket. The owner accepts starting that step again.

Not proven yet: a power cut in the middle of a build (T13).

Changed after three reviews on 2026-12-24 ([below](#reviews-before-the-first-live-run)): the longer waits, the quiet rules, and what resets the first look.

Affects: every soul, `scripts/ledger.py`, `scripts/roll_call.py`, `scripts/save_docs.py`, `scripts/snapshot.py`, design.md Save points, runbook.

### D-045 · Wrap up, stop now, start up
Accepted · 2026-12-24 · lead agent · from the owner's request to be able to turn the crew off and on

You tell the Product Owner one of three things, and it passes it on:

- **Wrap up.** Nothing new starts. Work that is already in review finishes its current step, and the rest is saved and parked. So is a piece that needs the Architect. It aims to take 30 minutes; the Project Manager parks whatever is left then. If a release is already going live, it's watched to the end first. The Product Owner tells you when it's safe to turn the computer off, and where each idea stands.
- **Stop now.** Workers save what they have and stop, reviews included. Nothing is finished first.
- **Start up.** The Product Owner tells you where things stand, and the crew carries on from the save points. The Project Manager looks, waits 5 minutes, looks again, and restarts every step that nobody is working on.

**While the crew is off, nobody responds to problems in your live app.** The Product Owner says so each time. One safety net remains, because it doesn't run on this computer: if a release fails its checks right after going live, the deploy pipeline still undoes it.

If the crew is stopped but the computer is on, the Monitor and the Release bot may still work on a serious problem, and undoing still works. A quick fix can't go live until you say "start up".

No release goes live during a wrap-up, because each one needs a 30-minute watch afterwards. Undoing a release is always allowed.

Why: a planned stop should leave everything tidy, and starting again should take one sentence. A power cut needs no command: the crew was still working, so the roll call picks things up when the computer is back.

Not proven yet: a full round of wrap up, stop and start up (T14).

If the record of a stop is damaged and has to be repaired, the crew's state counts as unknown. Nothing starts until it's recorded again.

Affects: Product Owner, Project Manager, Builder and Reviewer souls, `scripts/crew_state.py`, `crewcontrol.py`, `scripts/snapshot.py`, design.md Policy, runbook.

### D-046 · Who chases whom
Accepted · 2026-12-24 · owner

The Product Owner chases work only until the plan is approved: the Designer and the Architect. After that the Project Manager chases everyone: the Builder, the Reviewer, the Release bot, the Monitor, and the Architect when a ticket is with it. For a bug, the change comes when its tickets are written.

Why: the owner doesn't want the Product Owner to micromanage building. With one chaser at each stage, nothing is chased twice and nothing is left out.

Amends D-041, which left this open: the Product Owner's instructions told it to ask whoever was holding things up, at any stage. It can still look at everything and tell you where it stands.

Affects: Product Owner and Project Manager souls, `scripts/roll_call.py`, design.md Your role, runbook.

### D-047 · Bugs go straight in
Accepted · 2026-12-24 · owner

A bug needs no design and no design approval. The Product Owner decides that something is a bug and sends it to the Architect in your words. The Architect writes a short plan with acceptance examples, in place of a design doc, and one or two tickets. The normal path follows: build, review, staging.

- **What counts as a bug:** it used to work, or an approved design or something you said earlier says it should work that way.
- **What doesn't:** if fixing it changes what you agreed to see, it's a design change and needs your 👍 as usual.
- **Small problems the Monitor finds by itself** still go straight to the Architect, as before.
- **Urgent problems:** if the live app is down or data is at risk, the Product Owner passes your words straight to the Monitor instead.

**Your final OK before a fix goes live stays.** You didn't ask to drop it, so it hasn't changed.

Why: you already agreed how the thing should work, so asking again only slows the fix down.

Amends D-041, where every piece of work got its own design 👍.

Not proven yet: a bug from your words to staging (T15).

Affects: Product Owner, Architect and Project Manager souls, ledger event `bug_accepted`, `scripts/idea.py`, design.md Bugs and cancelling.

### D-048 · An idea can be cancelled at any stage
Accepted · 2026-12-24 · owner

Tell the Product Owner to cancel an idea, whatever stage it's at. It checks that you mean it, closes the idea's open questions, and has the work cleaned up. Once a cancellation is recorded, nothing of that idea starts or merges:

- **Before the plan is approved:** the Designer and the Architect stop.
- **While it's being built:** the Project Manager has the workers stopped and the open changes closed. Nothing is deleted, so the work can be found again.
- **On staging:** the Release bot takes it back out, as before. GitHub is checked too, so this works even if the power went before the crew recorded that it was on staging.
- **Already live:** removing it is a new idea.

Nothing goes live while a cancelled feature is still on staging, and a cancelled piece can't be merged.

Why: until now only an idea on staging had a clean way out.

Not proven yet: cancelling in the middle of a build (T16).

Affects: Product Owner, Project Manager, Builder and Release souls, ledger events `cancel_requested`, `dropped` and `ticket_cancelled`, design.md Bugs and cancelling.

### D-049 · Every bot uses Linear
Accepted · 2026-12-24 · owner · the recommended set-up and the open question below are superseded by D-055

Every bot can read and update tickets, through the Linear sign-in already on this computer. No bot needs its own connection. Until now only the Architect could write there and the Project Manager could read.

Recommended set-up: one Linear team for all the crew's apps, and one project in it per app. Each project's profile names both.

**Not settled then:** crew view's design had one Linear project per *feature* (D-042), and the two don't fit together. D-055 settled it.

Linear stays a copy. As each step is recorded, the script updates the ticket to match. If Linear is down, work carries on and the tickets are corrected later. Only writing new tickets has to wait.

Why: you and every bot can see where a ticket is in the same place. One sign-in means nothing extra to set up for each bot.

The catch: everything the bots do in Linear shows as you. All bots also share one hourly allowance of requests, so they read the whole list at once and not ticket by ticket.

Affects: every soul, `scripts/ledger.py`, the `[linear]` section of the profile, design.md, runbook 0.5.

### D-050 · New projects first
Accepted · 2026-12-24 · owner · creating a Linear team is replaced by D-055, new projects only by D-068

For now the crew takes on only new projects. Taking over an app that already exists comes next (I-013).

`scripts/new_project.py` sets up the files a new project needs on this computer, and refuses a folder that already has an app in it. Hosting, accounts and the two copies of the app still come later, with the first plan.

The Product Owner asks the owner once, "Shall I set it up?", and then does the steps itself, un-pausing last. The owner only does what nobody else can, such as creating the Linear team.

One exception to the block list (D-032), decided by the lead agent: `new_project.py publish` may put the first version online straight into production and staging. It works only on a private GitHub project that is still empty, so there is nothing to overwrite. After that the block list applies as usual.

The Release bot does the rest of the set-up, as tickets with save points of their own:

- **Automatic checks come first,** because nothing can be merged without them. Then hosting, and watching the live app once there is one.
- **A step with no code can be finished too,** such as opening an account. When you press Done on its card, the Product Owner passes it on.
- **Until hosting is there,** features stop on the staging branch and nothing goes live.

Not proven yet: putting a real project online with `publish`, and a real hosting set-up.

Why: the owner chose to start there. An existing app needs a survey first, and that isn't designed yet.

Affects: `scripts/new_project.py`, `templates/project.md`, Product Owner, Project Manager and Release souls, ledger events `tickets_created`, `ticket_started` and `ticket_done`, runbook, ideas I-013.

### D-051 · After an undo, the Architect gets the fix
Accepted · 2026-12-24 · lead agent

When a release is undone, the Monitor always tells the Architect. If the undo worked, the Architect writes normal fix tickets. If it didn't help, it writes a quick fix.

- You're never offered the broken version again. The feature comes back to you only after new tickets are built and on staging.
- Only the features in the undone release are reopened. Older ones that are already live stay finished.
- "Undo the last release" goes from the Product Owner to the Monitor, which opens an incident and asks the Release bot.

Why: a review showed that after a successful undo nobody was asked to fix the feature, and the crew was told to offer it to you again unfixed. An undo could also reopen an older feature that had nothing wrong with it.

Adds to D-019. Affects: Product Owner, Monitor, Release and Architect souls, ledger event `rolled_back`, `scripts/roll_call.py`, `scripts/snapshot.py`, design.md When something breaks.

### D-052 · Milestones are planned one at a time
Accepted · 2026-12-24 · lead agent

A big idea is still approved once as a design. Tickets are written only for the milestone being planned. When a milestone is live and it wasn't the last, the Product Owner asks the Architect for the next one.

Each milestone's plan is approved under the same rules as any plan (D-041), and you give a final OK for each.

Why: a review showed that nobody started the second milestone. With all tickets written up front, work on later milestones was chased before its plan was approved.

Adds to D-009. Affects: Product Owner and Architect souls, ledger events `next_milestone`, `g2_approved` and `tickets_created`, `scripts/roll_call.py`, design.md Sizes.

### D-053 · A quick fix doesn't wait in line
Accepted · 2026-12-24 · lead agent

A quick fix for a serious live problem goes before every other ticket. It is the live version plus the smallest fix. If an undone release is still in `main`, the quick fix takes it out first, so it can't go live again by accident. The undone feature still needs its own fix. One may start even when the most builders allowed are already working.

It isn't finished until it's also back in staging and the watch window is clear. If you answer "Wait", you're asked again after 2 hours.

Why: with one builder allowed, the usual start, an urgent fix had to wait for an ordinary ticket to finish. And if the power went at the wrong moment, nobody would have copied the fix back into staging.

Adds to D-019. Changes the capacity rule in D-003's policy. Affects: `crewcontrol.py`, `scripts/roll_call.py`, Project Manager, Builder and Release souls, design.md Quick-fix lane.

### D-054 · What happens after the Architect's call
Accepted · 2026-12-24 · lead agent

- **If the Architect accepts the work with a follow-up,** the Reviewer checks the same version again, against the Architect's call. It still needs a pass to be merged.
- **If the extra round fails too,** you get a Blocked card. The Architect turns your answer into a new ticket, and the old one is cancelled.

Why: a review found two dead ends. Accepted work kept its failed review and couldn't be merged. After the last round, the policy refused that ticket for good, so your answer couldn't be carried out.

Adds to D-026. Affects: Architect, Reviewer and Project Manager souls, `scripts/roll_call.py`, `scripts/review_waiting.py`, design.md escalation ladder.

### D-055 · One Linear workspace per app
Accepted · 2026-12-24 · owner

Each app gets its own Linear workspace. Linear gives it a first team by itself, and the crew uses that one. There are no Linear projects and no labels to make. Orca can be connected to several workspaces at once.

- **One main ticket per idea,** with the idea's name as its title. Its work tickets go under it, the next milestone's too. A tweak or bug with a single ticket has none.
- **Nobody works on the main ticket.** It only groups the others. The ledger script moves it along: building when the first ticket starts, done when the idea is finished, cancelled when the idea is dropped.
- **Labels are Linear's own:** Feature, Improvement and Bug. The bots can't create labels, so a missing one is skipped and never holds up work.
- **The profile names the team and the workspace.** Two apps can both have a ticket `APP-1`, so every Linear command the crew runs says which workspace it means. If the workspace is missing, or another app has the same one, nothing starts for that app. An app without Linear leaves out the whole `[linear]` section.
- **A profile that still names a Linear project is refused,** with a note on what to do instead.

Why: a project had to be made by hand for every app, with a name that matched exactly. A wrong name gave an empty list and no error. With a workspace per app there is nothing to match, and each app's board shows only that app.

The catch: you connect each new workspace to Orca yourself, once per app. Linear is still only a copy, and everything still shows as you.

Rejected: one team with a project per app (D-049), and a project per feature (D-042, for crew view). The main ticket now does the grouping.

Replaces the recommended set-up in D-049, and the Linear step in D-050. That every bot uses Linear, and that Linear is a copy, stays.

Not proven yet: main tickets and two connected workspaces with the live crew.

Affects: Architect soul and every soul's Linear lines, `crewcontrol.py`, `scripts/ledger.py`, `scripts/new_project.py`, `scripts/roll_call.py`, `scripts/snapshot.py`, the `[linear]` section of the profile, `templates/plan.md`, `templates/ticket.md`, design.md Tickets in Linear, runbook 0.5.

### D-056 · The crew installs from its repository
Accepted · 2026-12-24 · lead agent · from the owner's request to be able to set the crew up on another computer · "Mac only" amended by D-094, which adds a Windows PC

Someone gets the repository on a Mac, opens it in Orca and tells an agent "Set up the crew". The agent does what it can. The person does only what nobody else can: sign in, make the first bot, press Create bot for the other seven, and change three settings.

- **`./setup` says what's done and what the one next step is.** It can be run any number of times and changes nothing. `./setup --yes` also gives the bots their instructions and the block list.
- **The Product Owner is the first bot,** made by hand. It offers the other seven. Before this, the Designer was.
- **The Create bot card stays.** The crew never makes a bot without the person pressing the button.
- **One list of bots,** `crew.toml`, for the scripts, the docs and a test that compares it with the bots' instructions.
- **Nothing personal in the shared files.** The instructions no longer hold a real folder path: it's filled in when they're installed. Rules that suit only one computer go in `.local/blocked-actions.json`, with folders written as `~/…`, because these rules also reach each app's GitHub project.
- **Other bots are left alone.** If a bot with one of the eight names isn't ours, its instructions are replaced only after a yes, with `./setup --yes --replace <Name>`.
- **Sharing goes through a clean copy.** `scripts/share_copy.py` leaves out the private files and the history, and stops if it finds a private detail. The other person gets the copy's GitHub address, never a loose folder, because updating is a `git pull`.
- **Codex is optional.** Without it, Claude also gives the second opinions, on another of its models than the bot being checked.

Why: the crew's set-up was spread over a runbook, and the instructions held one computer's paths and rules, so it could only be installed there.

What doesn't travel: chats, what the bots remember, `.local/`, and each app's own record in `.crewcontrol/`. Moving an app that's under way means copying the last two by hand (runbook, Moving).

Rejected: writing the bots' folders directly, which would skip the person's yes and depend on how Orca keeps its files; and one script that does everything, because Orca lets only a bot offer a bot.

Limits: Mac only. The set-up can't see Orca's settings or the bots' models, so it asks the person to check. `.gitattributes` leaves private files out of an export, but not out of a clone, so someone else gets the clean copy. After a move, `./setup` reports automations that point to the old folder, but making them again is done by hand (I-046).

Not proven yet: the whole path on a Mac that has never had Orca, and moving an app to another computer.

Replaces the old runbook 0.1 and 0.4. Moves the one-computer rules out of D-032's shared list. Affects: `setup`, `scripts/setup_crew.py`, `scripts/install_bots.py`, `scripts/share_copy.py`, `crew.toml`, `bots/shared/blocked-actions.json`, Product Owner soul, `SETUP.md`, `AGENTS.md`, `CLAUDE.md`, `docs/crew.md`, `.gitattributes`, design.md Setting up, runbook.

### D-057 · The Project Manager changes a limit or a pause, on the owner's words
Accepted · 2026-12-24 · lead agent

Only the owner can change a limit, pause and un-pause a project in its settings, or stop and resume only its releases (`releases_paused`). They tell the Product Owner, which passes on their exact words. The Project Manager then changes only that one setting in the project's profile, and notes it in the team file. It never changes one on its own.

One exception: when the Product Owner sets up a new app, it un-pauses it itself, as the last step the owner said yes to (D-050).

Why: a review of the bots' instructions found that the Project Manager was sent the owner's answer but was also told never to raise a limit. So nobody made the change, and the work stayed refused. Nobody was told to un-pause a project either.

Rejected: the owner editing the profile, because it's a settings file; and the Product Owner doing it, because the Project Manager runs the work after the plan's approval and deals with the refusals.

Affects: Product Owner and Project Manager souls, `docs/crew.md`, design.md Policy and Handoffs, runbook.

### D-058 · The app's code is read from a fresh copy
Accepted · 2026-12-24 · lead agent

A bot that reads an app's code or runs its scripts first runs `scripts/fresh_code.py --profile <profile>`. It fetches from GitHub, refreshes a read-only copy of the staging branch and prints its folder. `--production` does the same for the production branch. The Architect uses it to plan. The Monitor and Release use the production one for the live app.

- Nobody edits or commits in these copies.
- Designs, plans and `.crewcontrol/` stay in the project folder.
- The Architect's critic, the builders and the Reviewer's second opinion each get their own workspace. It's made after a fetch, from the branch they need.
- An undo never waits for a copy.
- **From a copy, bots run only `scripts/health`.** It must work without secrets or installed packages. The pipeline runs `scripts/smoke`, and bots read the result there. A bot may run it only if it needs neither.
- **The pipeline makes the backup, never a bot.** If the backup fails, the pipeline stops before the deploy, and changes to stored data run only inside the deploy. "No backup, no release" means that the Release bot checks for a working backup step before it merges, and confirms in the run's log that the backup succeeded. That holds for a first release too, once anything is stored.
- **A deploy that fails halfway isn't undone blindly.** The Release bot first checks the app's health and which version is live. It undoes only if the new version is live or the app is unhealthy. Otherwise an undo could go back one version too far. A failure after the deploy finished is still undone at once.
- **Staging can be undone by hand only after the app's first release.** GitHub starts `rollback.yml` only once it's on `main`. Until then the pipeline's own undo is the only one.

Why: a rehearsal of a first app found that the project folder is never updated after set-up. The Architect and its critic would have planned from an empty app, and `scripts/health` and `scripts/backup` would not have been found. Later tickets would have missed the work of earlier ones.

Backups and live checks need secrets that are kept in GitHub, not with the bots. Checking the pipeline template for this found that a failed backup did not stop the deploy, and that a release after a failed one could skip its backup. Both are fixed.

Rejected: updating the project folder itself. It holds the designs and plans being written, and several bots use it at once. Also rejected: giving the Release bot the production secrets so that it can make the backup.

Not tried yet with live bots.

Affects: `scripts/fresh_code.py`, Architect, Builder, Reviewer, Release and Monitor souls, `templates/project.md`, `templates/environments.md`, `templates/release-notes.md`, `templates/ci/`, design.md Where things are saved, Data safety and The deploy contract.

### D-060 · Crew view ships with CrewControl, and one command starts it
Accepted · 2026-12-24 · lead agent · from the owner's request to package it

`./crew-view` finds the app in the crew's own list, starts the page in the background and gives its address. The owner can also tell an agent "show crew view". Without an app there's a demo.

- **It never starts by itself.** The owner asks for it (2026-12-24).
- **Its guide ships with it,** in `crew_view/README.md`. The design history in `docs/crew-view` stays behind, because it holds real ticket titles.
- **It reads less when nobody is looking,** so the crew keeps its share of Linear's hourly allowance.

Why: someone else shouldn't need to know a path or a port to see their crew.

Affects: `crew-view`, `crew_view/`, README.md, SETUP.md, AGENTS.md, design.md Oversight, the runbook and the Product Owner's soul.

### D-061 · The bots in Orca get the robots' faces
Accepted · 2026-12-24 · owner

Each bot has one main robot: the one in crew view's top bar. The same robot's face is the bot's picture in Orca, and the page calls each bot by its own name. The other two robots of each family still appear on tickets.

The pictures are in `crew_view/faces/`, made by `make.py` from the page's own drawings, so they ship with the crew.

Rejected: one robot per bot everywhere (several tickets at once would look the same), and Orca's own mascots on the page.

Not done yet: putting the pictures on the bots in Orca. No Orca command was found for it, so it's done in Orca's window.

Affects: `crew_view/faces/`, `crew_view/page/now.js`, SETUP.md.

### D-062 · Changing course stops the old work
Accepted · 2026-12-24 · lead agent, asked by the owner to improve the instructions

When a plan is revised or a design changes, the Architect goes through every unfinished ticket of the idea. It keeps and corrects a ticket, or cancels it before it sends the plan. Something already merged and no longer wanted gets a ticket that takes it out.

If the owner changes their mind after the plan was approved, building included, the Product Owner records `design_reopened` and tells the Project Manager "Design reopened: `<slug>`". The Builder parks the idea's workers, and nothing goes on until a new plan is approved.

Before the plan is approved, a change of mind after the design's 👍 is recorded the same way, and the Architect saves and stops. The policy refuses starts and merges of a reopened idea, except taking it out again and a quick fix to the live app.

Why: approving a plan releases every unfinished ticket of the idea. In a trial, tickets from the rejected version were started again after the new plan's approval. And a change of mind during building stopped nothing, because only one on the final card was recorded.

Settles most of I-025. Affects: Product Owner, Architect, Project Manager, Builder and Release souls, design.md, `scripts/roll_call.py`, `scripts/snapshot.py`, `crewcontrol.py`.

### D-063 · The owner's words are saved before anything else
Accepted · 2026-12-24 · lead agent

The Product Owner writes the owner's exact words, what it learned and later answers in `.crewcontrol/ideas/<slug>.md` before the first handoff. Bugs too.

Why: until the Designer wrote them down, the words existed only in one chat. A roll call starts in a new chat, so after an interruption the Product Owner was told to send the original handoff again without having it.

Affects: Product Owner, Designer and Architect souls, design.md Where things are saved.

### D-064 · The place on staging is free once the release is out
Accepted · 2026-12-24 · lead agent · refines D-018

The next feature goes to staging when the approved one has merged into `main`, not at the 👍. Two exceptions: the app has no production copy yet, or releases are paused.

Why: a release takes everything on `develop`. If the next feature got there first, the approved release was refused until the owner had approved that one too.

Affects: `crewcontrol.py`, `scripts/roll_call.py`, Project Manager soul, design.md Branches, environments and releases.

### D-065 · What blocks a change
Accepted · 2026-12-24 · lead agent

A blocker can realistically cause harm: a user can't do what the ticket promises, data is lost or shown to the wrong person, or something that worked breaks. An unmet acceptance criterion always blocks. The Reviewer writes what goes wrong, for whom and how to see it. Without that, it's a note. A gap in a test blocks only if a real bug could get through.

- A `FIX` found in a retest isn't a failed review. The version had passed, and other work changed underneath it.
- `all_clear` means no P0 or P1 in a full watch window. Small things are listed with it.
- A check run that was cancelled, because a newer push replaced it, isn't a failed attempt. It still blocks a merge.

Why: reviews spent rounds on things that hurt nobody. A conflict with newer work used up a round and sent plain merges to the Architect. A watch window that found something small never ended, and held up the next release.

Settles I-033. Affects: Reviewer, Builder, Project Manager and Monitor souls, `templates/verdict.md`, `scripts/ledger.py`, `scripts/snapshot.py`, design.md.

### D-066 · Silence is never a yes
Accepted · 2026-12-24 · lead agent

No card says that the crew will go ahead by itself after a while. A card says what waits and what carries on. A question small enough to have a default is settled by the Product Owner, not asked.

Why: the cards promised "we go with A on Friday", and nothing ever acted on that. An owner who trusted it waited for work that never started.

Rejected for now: deadlines that really act, with one-off automations. They are in the ideas inbox.

Affects: Product Owner soul, `templates/blocked-card.md`, `plan-brief.md` and `incident.md`, design.md Cards.

### D-067 · Rare procedures have files of their own
Accepted · 2026-12-24 · lead agent

A soul keeps what the bot needs in most chats. A procedure that comes up now and then has its own file next to it, and the soul says when to read it: setting up a new app, creating tickets, the roll call's table and Release's project set-up. The rules for coding workers are in `bots/shared/worker.md`, which each worker reads itself. Everything about stopping, incidents, undoing, releases and approvals stays in the souls.

Why: a soul is loaded in every chat. The longest had grown to 4,800 words, which costs plan and makes any single rule easier to miss. Workers got their rules retold by the Builder, so they could lose something on the way.

Risk: a bot that skips the file. The line in the soul says to read it before anything else. A test checks that every file named exists, and that the commands and ledger lines in souls, files and templates match the code.

Affects: Product Owner, Architect, Project Manager, Builder and Release souls, `bots/shared/worker.md`, tests.

### D-068 · Taking over an existing app is a separate pipeline
Accepted · 2026-12-24 · owner · replaces the "new projects only" part of D-050

Everything for it is in `takeover/`, starting at `takeover/GUIDE.md`. It turns an app with code on GitHub, and usually tickets in Linear, into an ordinary project that joins the crew paused. It looks first and writes outside a fresh clone only after the developer's yes. The task list is organized, nothing is deleted, and a ticket is closed only on proof that a second reader agreed with. The design is [takeover.md](takeover.md).

Why: the owner said it's a side feature that must not interfere with what exists, so the policy, ledger, souls and new-app flow don't change. Stopping other work on the app is up to the app's owner, and the person setting it up is a developer.

Not tried on a real app yet.

Settles I-013. Affects: `takeover/`, `bots/product-owner/new-app.md`, the refusal texts in `scripts/new_project.py`, `AGENTS.md`, `README.md`, `SETUP.md`, design.md, runbook.

### D-069 · A rare fourth robot for each job
Accepted · 2026-12-24 · owner

Each family gets a fourth robot that shows up very rarely. They are "the Originals": the first model of each robot, an old wind-up tin toy with a key turning in its back. The key turns while it works or walks, whirls when it's happy, and has run down when it's stuck.

- **How rare:** about one ticket in a hundred, for each job. A ticket that meets one keeps it. If two tickets on screen would both meet the same one, only the first does. The Designer has no tickets of its own, so its Original only shows with `?rare`.
- **They mean nothing.** An Original does the same work and shows the same facts, so nobody misses anything by not knowing.
- **To see them:** add `?rare` to the page's address, before any `#`. The top bar then shows the Original of all eight bots, and each job on the line shows its own.

The nine drawings, the idea of the Originals and the one in a hundred were the agent's choice; the owner asked for a set that shows up very rarely. The number is one line in `crew_view/page/robots.js`.

The pictures of the bots in Orca (D-061) stay as they are, and so does the top bar without `?rare`.

Rejected: gold robots, because amber on the page means "needs you".

### D-070 · Now and then a robot does something unexpected
Accepted · 2026-12-24 · owner

Once in a while a robot that is busy plays a short scene of about five seconds, such as throwing its hammer up and catching it, and then carries on.

- **How often:** one every 4 to 9 minutes on the whole page, never two at once.
- **Never misleading:** only a robot that is working does it. One that is stuck, quiet, stale, resting or asking you something never does.
- **Not for everyone:** it stays off when the Mac is set to reduce motion.
- **To see them:** add `?antics` to the page's address, before any `#`. They then play one after another. `?rare&antics` works too.

The scenes and how often they come were the agent's choice; the owner asked for rare animations that pop up every once in a while. The number is one line in `crew_view/page/robots.js`.

Affects: `crew_view/page/robots.js`, `crew_view/page/crew-lib.js`, `crew_view/page/crew/`, `crew_view/README.md`. Extends D-040.

### D-071 · A shared copy may hold pictures that were looked at
Accepted · 2026-12-25 · lead agent · from the owner's request to make crew view part of CrewControl

`scripts/share_copy.py` refuses any file it can't search for private details, so crew view's pictures stopped every shared copy. A picture may now go along if its fingerprint is in `scripts/pictures.sha256`. Somebody looks at the picture before adding it. If it changes, the copy stops until it's looked at again.

Rejected: letting every picture through, because a screenshot can show a real name; and leaving the pictures out, because the README and the bots' faces need them.

Affects: `scripts/share_copy.py`, `scripts/pictures.sha256`, runbook. Extends D-056.

### D-072 · Opus 5.6 replaces Opus high and Fable
Accepted · 2026-12-25 · owner

Every role that ran on Opus with high effort now runs on Opus 5.6 with medium effort: Product Owner, Designer, Release and the Builder's workers. The Architect and the Reviewer move from Fable to Opus 5.6, and stay on high effort. The profiles name the exact version, `claude-opus-5-6`, so a newer Opus is used only after a change here.

Without Codex, the critic and the second opinion now run on Sonnet with high effort. Opus is now the Architect's and the Reviewer's own model, and those checks need a different one.

Affects: design.md Models at a glance, `crewcontrol.py`, `examples/profile.toml`, `scripts/new_project.py`, SETUP.md.

### D-073 · Five readers and a score for every change
Accepted · 2026-12-25 · owner

The Reviewer's one second opinion becomes five read-only readers with one subject each: correctness, tests, maintainability, design and docs, and security. A change gets the ones it needs. Correctness, tests and security read every code change. The Reviewer still tries to break the change, checks each finding and gives the one verdict.

`scripts/code_score.py` scores what a change adds, without AI, against `[quality]` in the profile: 80% of changed lines tested, at most 10 branches and 15 for how hard a function is to follow, and copied blocks of 5 lines. The first ones block by themselves, for Python and wherever there is a coverage report. Copied code and Swift are confirmed by a reader. Only what a change adds or makes worse counts, so an app that was taken over isn't stuck on its old code.

A missing or weakened protection of private data or safety always blocks, however unlikely the harm. In later rounds, a new problem in code no fix touched blocks only if it's serious. An app can say what matters most to it in `.crewcontrol/review.md`.

Why: the owner had this in an app before the crew came, and wants it for every app. One reader with every subject misses more than five with one each. Numbers find what a tired reader skips.

Rejected: installing a tool for each language, because the crew needs nothing but Python; blocking on every copied block, because declarations and test data repeat for good reasons; and keeping `reviewer_second` beside the five, because it would read everything twice. A profile that still has it is refused, with what to do.

Cost: more of the Claude and Codex plans for each review, and a longer one. The first live review used four readers and found three real blockers (2026-12-25).

Affects: design.md Reviewer and Models at a glance, Reviewer soul, `bots/reviewer/readers.md` and its guides, `worker.md`, verdict template, both set-up files, `crewcontrol.py`, `code_score.py`, `local_checks.py`, profile.

### D-074 · The five readers are little robots beside the Reviewer
Accepted · 2026-12-25 · owner

In crew view, each of the Reviewer's readers is a small robot with a light on its head. While it reads, its light is yellow and it plays with the others on the Reviewer's left, like children do. When it's done it runs over to the right: green is fine, red found a problem. Only a red one says something by itself. Pointing at any of them shows who it is and how it's doing. When the ticket goes back, the red ones run to the builder and hand over the note.

- **Where it comes from:** Orca knows which readers are at work. Each reader starts its last message with `Result: fine` or `Result: problem: <a few plain words>`. One that doesn't is shown as finished, without a colour.
- **Not the verdict:** a red light is what that reader found. The Reviewer still checks it, and may reject it.
- **Playing means reading:** they stand still when the Reviewer is quiet or stale, and when the Mac is set to reduce motion.
- **With many tickets** the red ones don't speak by themselves; pointing still works.

Rejected by the owner: traffic lights on a pole, names that are always shown, and "fine" said out loud. A growing tower needs rows that are too tall.

Affects: `crew_view/page/inspectors.js`, `now.js`, `live.js`, `crew_view/model.py`, `crew_view/sample.py`, `bots/reviewer/readers.md`. Extends D-040 and D-073.

### D-075 · Long chats: the Architect gets one per idea, the coordinators rely on the record
Accepted · 2026-12-25 · owner

A chat can only hold so much. Designs and reviews already start in a new chat, but the Architect, Project Manager, Builder, Release bot and Monitor get nearly everything in their Home Chat, across every idea. Nothing says what they do when it fills up.

- **The Architect gets a new chat for each idea or bug.** The first message about it, whoever sends it, starts the chat with `--chat new` and the subject "Plan: `<slug>`". Later ones go to the same chat, found by its title, as with the Designer today. If it's closed or missing, the sender starts a new one the same way. An undo names its idea, so it goes there too. Quick fixes, new bugs from the Monitor, and anything else that belongs to no idea yet still go to the Home Chat.
- **The Project Manager, Builder, Release bot and Monitor keep one chat.** They get one shared rule instead: a chat is never the record. Before starting, merging, releasing or undoing anything, and whenever earlier messages are missing or shortened, they read the crew state, the ledger and GitHub again, and go by those.
- **What matters is written down when it happens.** Something the next step needs that has no place in the ledger, GitHub or Linear goes in the project's team file, in one line.

**For the owner:** nothing to click, and no new questions. More Architect chats show up in Orca.

Why: planning is the work that reads most and is easiest to separate, because the design, plan and tickets are all saved. The save points (D-044) already let a bot carry on without its chat after a power cut. A full chat is the same problem, only quieter.

Rejected:
- **A new chat per idea for all of them.** The Project Manager decides the order of merges, the Builder keeps one run per project and counts its workers, and the Release bot must not ship in one chat while it undoes in another. Two chats of the same bot could do the same work twice.
- **A new chat for every message.** Each one loads the bot's whole instructions and reads the project again.
- **Bots compacting their own chats.** We found no Orca command for it, and a summary can drop an exact version or a "don't merge yet". If a chat is shortened automatically, the bot goes back to the record.
- **Bots watching how full their chat is.** We know of no dependable way for them to see it.

Not proven yet: what Orca does when a chat fills up, whether the bot's instructions survive it, and when Orca starts a new Home Chat (T17); and whether messages about one idea reach the right Architect chat (T18). If T17 shows that instructions get lost, the second point isn't enough, and those four need a planned fresh start at a quiet moment.

Affects: every soul, `bots/project-manager/roll-call.md`, design.md (The crews, Handoffs), design.html, crew.md. Extends D-041 and D-044.

### D-076 · The one-chat bots' chats are kept short
Accepted · 2026-12-25 · owner · extended to all eight by D-106

The Project Manager, Builder, Release bot and Monitor have their chat shortened automatically at about 145,000 tokens. The setting for that is `autoCompactWindow` = 180,000 in the bot's own settings, because Claude Code starts 35,000 to 40,000 tokens early. Right after any bot's chat was shortened, a hook in the same settings tells it to read the record again, and its soul too if it can't see it in full. `./setup --yes` installs both, and keeps a lower limit somebody chose.

Why: within six hours the Project Manager and the Builder were at 192,000 and 195,000 tokens, and nothing had shortened them. The owner wants them smaller. A chat that was just shortened already holds about 75,000 with its soul, so this leaves about 70,000 for work. Orca itself sends the full soul again after a shortening: it did in all seven chats that carried on after one. But it comes with a message, not at once. In one chat a background job woke the bot first, and the soul came six minutes later. The hook covers that gap, and Orca doesn't tell the bot to check the record.

Rejected: 120,000, which we tried first: the Project Manager's chat was shortened by hand, and again by itself at 81,000 less than two minutes later; Claude's minimum of 100,000, because getting the soul and reading the record again would then come round too often; the same limit for the Architect and the Reviewer, whose chats hold one job each and need the room; and new Home Chats, because we found no command that starts one.

Not proven yet: that a bot shortened in the middle of a job keeps to its soul and the record (T17). A chat that is already open takes on the limit when it is resumed, not before.

Affects: `scripts/install_bots.py`, design.md The crews, runbook. Extends D-075.

### D-077 · Workers test their own change, the review runs the full check, and the Mac sets the pace
Accepted · 2026-12-25 · owner · extended by D-079

A worker tests only what its own ticket changes. The Reviewer runs the full check, as the last step of the review. The Architect plans many light tickets and few heavy ones, and the Project Manager runs the light ones side by side and the heavy ones one at a time.

- **Who starts the full check, and when.** The Reviewer, once reading and trying have found nothing that blocks. It needs nobody else for it, so a review never waits for a result that nobody is making. A version that goes back for another reason costs no run, and the run comes just before the merge, so other work rarely lands in between.
- **Once per version.** `local_checks.py` looks again when its turn comes: the same code that passed meanwhile isn't run, a version that was replaced isn't either, and newer work on the target branch is tested with it. A pull request that just passed gets up to 5 minutes to be merged first, or every merge would make the next run worthless.
- **App builds and simulators** go through the same queue as the full check, for workers, the Reviewer and the Release bot. `--exclusive` also keeps two runs of one app off the same simulator or screen.
- **Light or heavy** is a line in the ticket and a column in the plan. Heavy means it can't be proven without a simulator, a browser or the screen. It decides only the order of work. The queue is what limits the load, so a wrong label can't overload the Mac.
- **A version that only failed the full check** counts as a failed check (`max_ci_attempts`), not as a failed review. Before, those failures were found and counted while building. Counting them as reviews would send tickets to the Architect after two.
- **An overloaded Mac.** `heavy_run.py` measures the load. If the checks fail while it's above 8 for each core, nothing is posted as failed or passed. The next run of that code waits until it can run alone, and its result counts. The same test failing both times is a real failure. If the Mac is still too busy, there's no verdict, and the Project Manager holds new builders back.

Why: the owner said that the Mac's processor is the bottleneck. Measured that day on one app: a full check took 7 to 9 minutes with one builder and 12 to 13 with three, when it failed twice on existing simulator tests at a load above 110. The two busiest workers started about 50 app builds and simulator runs that the queue never saw. Two of eight full checks were spent on versions that reading then sent back.

What stays: nothing merges without a passed full check on the exact combination, every change gets its independent review and score, and no limit in a profile changes.

Rejected:
- **The Builder or the Project Manager starts the full check** when a pull request opens. It would run on versions that the review sends back, and again after every merge in between.
- **The full check first, then the readers,** as before. It finds a broken change sooner, but spends the Mac's time to save the plan's.
- **Running a failed test again until it passes.** That hides real faults. There is one second run, of everything, and it's named in the verdict.
- **The policy refusing a second heavy ticket.** The queue already limits the load, and it would need a new reading.

For the owner to choose, not built in: running only the affected parts for each ticket (I-055), and blocking app builds outside the queue with a rule in the block list.

Not proven yet: the limit of 8 for each core, because the load of a healthy full check was never measured (each run's log now shows it); that workers keep to the queue; and how much time it saves (T19).

Affects: `bots/shared/worker.md`, Builder, Reviewer, Architect and Project Manager souls, `bots/release/set-up.md`, `takeover/crew.md`, ticket, plan and verdict templates, `heavy_run.py`, `local_checks.py`, `code_score.py`, `ledger.py`, design.md Who tests what. Extends D-027 and D-073.

### D-078 · The red inspectors queue at the Reviewer's desk
Accepted · 2026-12-25 · owner

In crew view, the readers that found a problem queue at the Reviewer's desk with their papers. When all have read, the first hands its paper over. The Reviewer lays it on the desk, bends down and goes over it line by line with a magnifying glass, looks up at whoever brought it, reads on and hands it back. That one goes to the end of the queue, and the next steps up, until there's a verdict. Meanwhile the first one acts out what's wrong, falls over, or climbs on another's shoulders. Only its words show. The words under the title say where the review is: "3 of 5 done reading", "Checking 2 claims" or "Trying it out".

Why: the owner took this step for frozen, and the red lights for failed reviews. It can last long, because the Reviewer tests each claim itself. The Reviewer's own move has to make that clear, whatever the little ones do.

- **One clock:** the Reviewer's loop (`check`) sets the time, and the queue follows it, so a paper is never in two places.
- **Only while it's true:** nothing moves when the Reviewer is quiet or stale, or when the Mac is set to reduce motion.
- **What a reader said is remembered** until the verdict, because Orca drops a reader soon after it's done. After a restart of the page that is lost, and the reader is shown as finished, without a colour.
- **With five tickets or more** the words under the title stay as they were.

Rejected by the owner: papers that float up to the Reviewer's eye, which was built first, and a Reviewer that walks along the row.

Affects: `crew_view/page/inspectors.js`, `now.js`, `robots.js`, `crew-lib.js`, `crew/review.js`, `style.css`, `crew_view/model.py`, `crew_view/sample.py`. Extends D-074.

### D-079 · A ticket is checked on the side it changes, and the whole feature on everything
Accepted · 2026-12-25 · owner

An app whose checks run on this Mac can be divided into sides, such as server, app and documents. The full check of a ticket on its way into its feature branch then runs only the side it changes. Everything runs, from nothing, on the whole feature before it goes into staging. The same goes for whatever goes into staging directly, for a quick fix and for a release.

- **What the owner agreed to.** A break on the other side can show up later, on the whole feature instead of in the ticket. They were told that, and said "Do all of it".
- **The script decides, from the changed files.** `local_checks.py` compares the target branch with the merged result, so deleted files count, and a moved one counts in both places. No option asks for less, and the sides come from the takeover's `facts.json`, never from the pull request.
- **When in doubt, everything.** More than one side, the contract, a file no side names (so the set-up and the checks too), or any target that isn't a feature branch.
- **The contract is compared every time,** by the command `always`. A server change that alters the contract also has to change the contract file, and that file means everything.
- **A pass of one side never passes for more.** The record keeps the exact commands. The posted result starts with "Passed everything" or "Passed app only". `scripts/snapshot.py` reads that, and the policy refuses anything but everything into staging and production, unknown included. A pass of everything does count for one side. A failure counts against both.
- **An app without sides** keeps its full check for every ticket.

**One simulator at a time.** D-077's queue was got round on its first day. A review put two simulators into a script of its own, side by side, and started that script as one run, without `--exclusive`. The queue counted one heavy run, and the load reached about 1,000. Two other reviews ran Swift builds and tests outside the queue. So the rule now names scripts, packages and devices, and `heavy_run.py` looks every few seconds at what its command started: tests in a simulator without `--exclusive`, or in two at once, are stopped. The full check that `local_checks.py` runs is left alone.

What stays: every ticket gets its independent review, its score and a passed check on the exact combination. No limit in a profile changes.

Rejected:
- **The ticket or the Reviewer names the side.** A wrong word would skip tests without anybody noticing.
- **Two sides run one after the other.** The full check runs them side by side, which is faster.
- **A status of its own for a partial pass.** An old failed one would stay on the pull request and block it.
- **Letting a run without a simulator skip the app's turn.** Each merge makes the other passes on that branch out of date, so runs side by side would mostly be repeated.

Not built: a hard block on builds and simulators outside the queue (I-057). Without it, a build that never goes through `heavy_run.py` is still only against the rules. Nor does the queue see a simulator that a command opens without Xcode's tests, or the copies Xcode makes when it tests in parallel.

Not proven yet: how much time it saves, and how often a break shows up only on the whole feature (T20).

Affects: `local_checks.py`, `take_over.py`, `heavy_run.py`, `snapshot.py`, `crewcontrol.py`, Reviewer, Architect and Project Manager souls, `bots/shared/worker.md`, `bots/release/set-up.md`, `takeover/crew.md`, `takeover/set-up.md`, `takeover/survey.md`, verdict template, design.md Who tests what and Policy. Changes D-077 for apps with sides. From I-055.

### D-080 · Crew view on the owner's iPhone, through a private link
Accepted · 2026-12-25 · lead agent · from the owner's request to watch from an iPhone

`./crew-view phone` lets a phone open the same page. The Mac shows a code to scan, and the page can go on the Home Screen like an app.

- **Off until the owner asks.** Then it stays on for that app, so the icon keeps working, until `./crew-view phone off`. That throws the link away.
- **A separate port, with a long random key in the address.** Without the key it answers nothing. The key is in a file only the owner's account can read, and is never printed in a chat.
- **The phone can only look.** Chats are in Orca on the Mac, so a click there would open something nobody sees.
- **At home over Wi-Fi, elsewhere through Tailscale** if the owner installs it. At home the page isn't encrypted.

Rejected: a native app, which the owner doesn't need; a public web address, which would put the crew's work on the internet; and a password, which is more to type and no safer than the key.

Not proven yet: a real iPhone, and Tailscale. The Project view has no phone layout.

Affects: `crew-view`, `crew_view/`, AGENTS.md, README.md, the runbook, design.md Oversight and the Product Owner's soul. Extends D-060.

### D-081 · One agent at a time in Xcode, held by five layers
Accepted, being built · 2026-12-25 · owner

Only one agent on this Mac may use Xcode at a time, whatever the app or the crew: Apple's agent service, an app build, a simulator or the Mac app. The owner asked for a rule that is as strict as this Mac allows, saw what it can't do, and chose it: "go with the strict one-agent rule".

- **The seat.** One lock for the whole Mac. macOS holds it, so it's free again when its holder crashes. Every turn starts and ends by looking for work that was left behind.
- **The line.** A check that a merge waits for goes first, then a fix, then new screen work.
- **The helper.** A small compiled program, and the only one Apple's service gets an approval for. It takes the seat itself, starts nothing but Apple's connection, and lets through only a list of tools for one fixed copy of the app. That copy has a name and a server address of its own, compiled into the helper, so a picture never comes from the owner's app or its server.
- **The fence.** A macOS rule around an agent's shell commands. Xcode's tools can't be started inside it, not from a script either. Nor can `open`, `launchctl`, `osascript`, `shortcuts` and `automator`, which would start something outside it. A program that asks macOS itself to open something, or that sends another app a command, is refused too. The Product Owner's bot may do both, and use `open` and `osascript`, for crew view.
- **The door.** Allowed work is handed to a small program outside the fence, which runs it through the queue. What a run without the seat leaves in the background can't build either, also after the run and while the seat is free: the door stays until the last of it has ended, for an hour at most, and stops a build that begins. macOS says what belongs to the run. A script in the background that asks the queue for the seat may go on.
- **The watch.** While somebody has the seat, app builds and simulators in the crew's folders that don't belong to it are stopped and reported. With the Simulator app or Xcode open, a new simulator may be the owner's. Then it stays on, and the watch says so. If it was the crew's own after all, it stays on for good and takes memory. One that was surely the crew's stays in the list, and is shut down once both apps are closed.
- **The order of the locks is fixed:** the seat, then the app's turn, then a place in the queue. So no two runs wait for each other.

What it can't do, and the owner accepted: something started outside the fence, through a new Orca terminal, can run for up to 5 seconds before the watch stops it. An agent that goes round it on purpose isn't stopped by this either.

**Build plug-ins, for the test.** Apple's service doesn't build an app with a package plug-in until the owner has trusted that plug-in in Xcode, and nobody else may decide that. So `xcode_turn/ready_made.py` lets the app's normal build make the code, puts it into the fixed copy as ordinary files and takes the plug-in out of that copy. The app itself stays as it is. It's enough for the short test only: an agent's own commit would bring the plug-in back.

**The previews' simulators stay.** Apple's service makes a simulator of its own for each kind of device, and its first start is slow and heavy. So those the crew's turns made are kept, switched off, and remembered in the crew's folder. The short test's own simulator stays in the same way. `turn.py remove-simulators` deletes exactly those. In the short test one uncounted picture for each kind of device comes first. The load of that first start stands on its own line in the report, and the limit of 80 counts for everything else.

**One heavy thing after the other.** A turn waits until the load is below 20, for at most 5 minutes. Before its first build, the turn waits until Apple's service has read the project, for at most a minute. The service has no answer for that, so the turn looks at two things: whether the app's packages are there, and whether the service has had nothing to do for 3 seconds. When the app has to be built from nothing, it's built before a simulator of the previews starts. A turn's first build that fails is tried once more, after at least 10 seconds of the same wait. The answer and the report say that there were two tries. The report also says how long all these waits took, because that's their price in real work.

**A turn chooses the app's scheme, and reads back that it's chosen.** The fixed copy has no saved choice, so Apple's service picks one by itself. In the test of 2026-12-26 it picked a wrong one, very likely a package's, and no page of that turn could be drawn. When the scheme can't be chosen or read back, the turn doesn't begin, and it says why. A page that is refused because of the scheme says so in the test's report.

**A build that isn't certain counts as a second try.** When Apple's service gives an answer about the build that isn't a known success or failure, the turn goes on, and the answer and the report name it.

**Two programs never fetch the app's packages at once.** The question for the build settings fetches them, and so does Apple's service while it reads the project. In the same test they broke each other's. So a turn asks for the build settings only when the service is ready. When it isn't after a minute, nothing is drawn, and the agent asks again.

**Two simulators never start at once, and each start waits for a calm Mac.** The previews' iPhone and iPad may stay on together. The simulator that the app is tried in runs without the others: the turn first switches off those it started itself, and never anybody else's, nor one that was on before the turn. The reason is the test of 2026-12-26. With the two of the previews on, the load was about 8 to 13, but starting a third one beside them took it to 108. Strictly one at a time was the other choice. Then every change between iPhone and iPad pictures would have cost an estimated 60 to 90 seconds.

**Xcode's small programs end with the turn.** Some, such as `ibtoold`, go into the background and outlive a build that was stopped. The clean-up ends those that the turn started. The proof is macOS's own mark of who started a program, or that macOS holds the turn's own service responsible for it and it began while that service ran. One that can't be proven stays, and so do all of them while Xcode is open or somebody else builds. The clean-up looks a second time after a second, and the next turn's clean-up once more.

**DeviceHub is closed after a turn,** Apple's window with the simulators, which its service opens by itself. That happens only when macOS says that the turn's own service opened it. One that was open before stays, and so does one while Xcode is open. It's only asked to quit, never forced. While it doesn't quit, it's named as left over and the next turn doesn't begin.

**The clean-up ends only what the crew certainly started,** because the owner may use the same things.
- *A simulator, during a check:* only one that the check's own command named, by its number or a name that fits no other, and that came on after that command. macOS doesn't say who asked for a simulator, so this is the nearest thing to a proof. If the owner starts the very same one in that moment, without the Simulator app or Xcode open, it's taken for the check's. Any other stays on, and the check says so. So does one that went off and came on again since.
- *Apple's agent service:* only one that came during a turn of the crew's, by macOS's own mark. Any other stays on. A check goes on beside it, because it doesn't use that service. A turn with pictures doesn't begin, because there two users can't be told apart.
- *The previews' simulators:* a check doesn't touch them. Only a turn draws previews.

**The watch asks macOS itself what runs.** It used the program `ps`, and on a very busy Mac that alone took up to 12 seconds, so the 5 seconds couldn't be kept. Measured side by side for 150 seconds with first starts of simulators and a load of up to 91: at most 2.0 seconds between two looks, against 5.3 with `ps`. An empty answer from macOS counts as a look that didn't happen, not as a quiet Mac, and without a list no turn begins.

**What Apple's service starts for a turn belongs to the turn,** but only when its number proves it: the one real service, started by macOS during this turn, started it in or for the fixed copy, while a request of the turn was open and nobody else was connected. Two agents connected to the service at the same moment can't be told apart there, so everything it newly starts then counts as a stranger's and is stopped.

**The test stops a turn in the middle of its own build.** Apple's service starts compilers of its own while it reads the project. So a stop counts only after the turn has asked for its build, and with a compiler that began after that.

**A pass mark needs a smallest number of tries.** With fewer it's "not measured", unless what was seen is enough to fail it.

**Not every page can be drawn.** Apple's service rewrites a page for its preview. A button that is handed a function by its name, as in `Button("Go", action: go)`, then doesn't compile, and whether a picture still comes is a race. `Button("Go") { go() }` works.

Rejected:
- **Only a rule in the instructions.** D-077's queue was got round on its first day (D-079).
- **The seat without the fence.** Simpler, but any script could start a build for some seconds.
- **A second Mac or a virtual machine.** The only real wall, at the price of money or memory.
- **A hook that rewrites commands, or Claude's own sandbox.** The block list would judge the rewritten command, and an agent can run a command again outside that sandbox.

Not proven yet: everything about Apple's service, and the fence around a real worker. A short test on a separate copy of an app comes first. Nothing of this is switched on before the owner has seen its result, and the instructions and design.md change only then.

Affects: `xcode_turn/`, `heavy_run.py`, `local_checks.py`. Extends D-077 and D-079. From I-057.

### D-082 · Screens first: work without a screen needs no Xcode, and the owner sees a rough page early
Accepted, as a trial for one feature · 2026-12-25 · owner

Hidden parts used to be built first and the screen last, so the owner waited hours for something to look at. For one feature the crew now works the other way round, by rules in one file, `bots/shared/screens-first.md`. One line in the app's project facts switches them on, and taking it out switches them off.

- **A mark on each ticket:** "Xcode: no" or "Xcode: yes, for …", in the ticket, the plan and the ledger (`ticket_marked`). The seat asks the ledger. A ticket marked no doesn't get in, for its building or its review. Nor does one without a mark, once its idea has any. An idea without marks works as before, one agent at a time.
- **Nobody gets the seat without saying for what,** once the file `marks` lies beside it: `--ticket`, or `--feature` for the review of a whole feature.
- **The check goes by the changed files, not by the mark** (D-079). An app's facts can say which sides need Xcode, and which side includes another. Two sides without Xcode, or the contract with them, get everything but the screens. A forgotten word means "needs Xcode". **This counts for every feature of that app,** not only for the trial's: a ticket that changes nothing for a screen gets no app build before it's merged into its feature branch. The owner asked for all of the app's open tickets to be split this way. A whole feature, whatever its name, always gets everything on its way to staging.
- **The full check takes the seat first,** then the app's turn, then a place in the queue. A check without a screen waits for none of the first.
- **One worker builds a whole screen,** a rough page with invented data first, then in normal-sized steps with a review each.
- **An early look is a plain message with pictures.** It's recorded, but every reader of the ledger passes over it: it's no approval, no sign of progress and no answer to a card.
- **What stays:** the independent readers, every limit, the protection of private data, and everything on the whole feature before staging.

The price: a contract or shared-code change that breaks the app shows up in the next ticket with Xcode, or on the whole feature.

**Switching it on,** in this order, at a quiet moment:
1. The app's facts with the new words. From then on its checks take the seat. The list `checks.with_xcode` (D-084) comes only after the version that knows it is live, because older code refuses the word. The Architect writes it, and Release puts it into the facts.
2. The strict rule of D-081, all in one quiet step with no builder running: the list of the crew's folders, the files `on` and `marks` beside the seat, and this line in `worker.md` and in the Reviewer's instructions, which still say `--exclusive` for a simulator: "With the seat on, an app build, a simulator or the Mac app takes `--xcode --ticket <KEY>` instead of `--exclusive`." Without the facts from step 1, every check that builds the app is stopped. Without the line, so is work outside the trial. The list belongs here and nowhere earlier: from the moment it names the app's workspaces, each app check stops the builds there that have no seat. `switch.py on` makes it (D-084).
3. The line in the app's project facts that names the rules.

**Undoing it,** in this order:
1. The line in the project facts.
2. The files `marks` and `on` and the list, with `switch.py off`. The line in `worker.md` and the Reviewer's instructions can stay, because it goes by the file `on`.
3. The old facts, `checks.with_xcode` included. With `on` still there, the app's checks would be stopped and "couldn't run".
4. Only then an older `local_checks.py` or `take_over.py`, which refuse the new words.

`ledger.ASIDE` and what reads it stay for good, in `ledger.py`, `roll_call.py` and crew view: older code takes the lines `ticket_marked` and `early_look` for progress, so a stalled idea looks busy and an answer of the owner that nobody acted on disappears.

Rejected:
- **An early look as a card.** An open card says that the owner has something to do.
- **The mark decides the check.** A wrong word would skip tests without anybody noticing.
- **New rules in every bot's instructions at once.** The trial has to show first that they help.

Not proven yet: whether one Orca worker can take several tickets in a row, and all of it on a real feature. `scripts/screens_report.py` gives the numbers.

Affects: `local_checks.py`, `take_over.py`, `ledger.py`, `roll_call.py`, `crew_view/model.py`, `xcode_mark.py`, `screens_report.py`, `bots/shared/screens-first.md`, ticket and plan templates, the takeover's guides. Extends D-079 and D-081.

### D-083 · Codex agents of the crew run inside the fence too
Accepted, built and not switched on · 2026-12-25 · owner

Some of the crew's readers run on Codex, with full access. The fence of D-081 wraps only the commands of Claude's agents. The owner agreed to change how Orca starts Codex, once the short test of D-081 has passed, on two promises: their own Codex chats keep working as they do now, and it can be undone.

- **The starter,** `xcode_turn/codex`. Orca's Command setting for Codex names it. In a crew folder, or with `-C`, `--cd` or `--add-dir` naming one, it starts the whole of Codex inside the fence, and `CREW_MAY_OPEN` changes nothing there. Anywhere else it becomes the real Codex: same process, words, surroundings and result.
- **The crew's folders** are the ones the watch uses: `~/.crewcontrol`, and the list in `~/.crewcontrol/xcode/folders`.
- **The seat looks before every turn,** and after it. While a Codex agent works in a crew folder without the fence, or was told to by one of those options, nobody gets the seat, and the message says which one it is. It isn't stopped, and the message asks nobody to end it: nothing can tell for sure that it isn't the owner's. The Project Manager brings it to the Product Owner, who asks the owner. macOS itself is asked whether a process is fenced, not a mark that could be copied.
- **It fails to the safe side.** An update of Orca may drop the setting, the list may be broken, or one Codex may serve several chats at once from the home folder: each keeps the seat closed.
- **Where it doesn't.** A Codex for several chats is known only by one word that Orca gives it, `thread_unload_delay_secs`. If an update of Orca changes that word, it isn't seen, so look after every update. An agent in a folder that isn't on the crew's list, such as an Orca worker's, stays outside the fence and unseen. So does a session that is resumed from another folder, or a Codex that is told its folder only after it started.
- **It looks only when the strict rule is on** (the file `on` beside the seat).

**Switching it on,** before `switch.py on` (D-084), which then looks whether it holds. The list of the crew's folders isn't needed yet, and nobody makes it by hand: it comes in that one quiet step.
1. In Orca's settings, under Agents, give Codex the full path of `xcode_turn/codex` in CrewControl's main folder as its Command. A path with a space in it wasn't tried. Write down first what was there. Empty is the normal state.
2. Quit Orca and open it again at a quiet moment. A chat that was already running keeps its old Codex until then.
3. Check it: one Codex chat in `~/.crewcontrol`, which always counts as a crew folder, can't run `launchctl version` ("Operation not permitted"), and one in a folder of the owner can.

**Undoing it:** take `marks` and `on` away, put back what was in the Command setting, and open Orca again. Only then delete or move the starter: while the setting names a file that isn't there, no Codex chat starts, the owner's included.

What changes for the owner's chats: Orca can let several Codex chats share one program. With any command of one's own it doesn't, so each chat has its own, which takes a little more memory. That was read in Orca 1.4.316, not tried. Two more things to tell the owner before it's switched on:
- A chat of their own in a folder on the crew's list, or told to work in one, is fenced too. It can't open Xcode or other programs there.
- If Codex is ever installed where neither the path nor `/opt/homebrew/bin`, `/usr/local/bin` or `~/.local/bin` has it, no Codex chat starts.

Rejected:
- **Codex's own limits.** Orca starts the crew's agents with full access, which overrules them.
- **Stopping an agent that is outside.** It could be in the middle of a review, and the seat staying closed is enough.

Not proven yet: all of it with the real Orca and the real Codex. Tested with a stand-in. A Codex agent that starts outside the fence *during* a turn is seen only at the turn's end; until then the watch stops what it builds.

Affects: `xcode_turn/codex`, `xcode_turn/codex_agents.py`, `xcode_turn/seat.py`. Extends D-081.

### D-084 · The crew's own Claude agents carry the fence and the block rules, and the app stays as it is
Accepted, built and not switched on · 2026-12-26 · Architect

The block rules for Xcode were first meant for the app's own settings. There they would count for the owner's chats in the app's folder too. Now the crew gives them, together with the fence, only to its own Claude agents. No setting of Orca changes.

- **Where they are.** Claude reads `.claude/settings.local.json` in the folder it works in. The crew writes that file into each worker's own workspace and each bot's own folder: the rules of `bots/shared/xcode-rules.json`, and `~/.crewcontrol/xcode/crew_shell` as the program that every shell command goes through. That is a copy, which nobody inside the fence can change. Git never sees the file. The app's main folder is refused.
- **Before the worker starts.** `xcode_turn/workspace.py new` lets Orca make the workspace without an agent, writes the file, and prints the path. Then the worker is started there, with `--keep-open`, because otherwise a worker in a workspace that was there already closes when it's done. `--worktree new-child` does both at once, so its worker would start without the fence.
- **Proven again at every seat.** Before each turn, and after it, the seat looks at every Claude that runs in a crew folder. Its file has to be word for word the one that was written. Any difference, a variable such as `BASH_ENV` or `PATH` in the app's other settings, or being told not to read that file closes the seat. The rules and the fence also refuse an agent that writes straight into its own settings. A way round that is among the gaps below. It isn't stopped, and the message asks nobody to end it.
- **The door asks macOS** whether its caller is inside a fence. A caller that isn't gets nothing, and neither does work that didn't come through the door. The mark `CREW_FENCED` alone isn't enough.
- **The door runs little.** With `marks` there, only three things run outside the fence: the full check of one of the crew's apps, a turn with a settings file in `.local/`, and with the seat a command that the app's facts name, either as a check or in `checks.with_xcode`. Everything else in the queue goes back inside the fence. The Architect keeps that list, and keeps it short. A script on it needs its full path, outside the workspaces, or any worker could change it. `workspace.py` goes through the door too, and only for the crew's apps and folders.
- **Swift inside the fence** needs `--disable-sandbox`, because macOS allows no fence inside a fence. `worker.md` says so, and so does the fence itself.
- **One switch.** `crew_shell` uses the fence only while the file `on` exists. A chat that is open keeps the setting until it starts again, even after the file was taken out. So taking `on` away frees all of them at once.
- **An open chat never loses its shell.** If CrewControl's folder, the fence or the file `on` isn't there, `crew_shell` runs the command as if it weren't there itself. The seat stays closed then. `off` leaves the copy where it is.
- **One command for all of it:** `xcode_turn/switch.py`, with `look`, `on`, `try` and `off`. `on` takes only the folder of this app directly in `~/orca/workspaces`, with nothing of another repository in it, and prints what will count as the crew's before it does anything. It refuses while something is in the way or an agent is open in one of the workspaces, and takes everything back if it fails halfway or is stopped. While it's on, it writes everything anew. `try` proves the lock in every bot's folder and every workspace of the app, with commands that only print a version or help.

**Switching it on** is step 2 of D-082. `switch.py on` makes the list of folders, the settings, the door and both files. Before it, in this order: this version is live, the new souls are installed, and the app's facts have `checks.with_xcode`. `on` refuses without that list.

**Undoing it** is step 2 there too: `switch.py off`. `checks.with_xcode` comes out of the facts after that, and before any older code. The souls and the lines in `worker.md` can stay, because they go by the file `on`. The small program `crew_shell` stays too, for chats from that time: don't delete `~/.crewcontrol/xcode/crew_shell` while one is open. After going back to older code, run `./setup --yes`, because the new instructions name `workspace.py`.

**Gaps that stay.** This keeps the crew's agents from using Xcode by mistake or by habit. It doesn't hold against one that works on getting out:
- What runs with the seat, and the app's full check, runs the worker's own code outside the fence: its tests, its build scripts, its Makefile. Changed on purpose, those could do anything. The watch stops only what uses Xcode without belonging to that turn.
- An agent can write to CrewControl's own scripts, the app's facts and its check script. The door then runs the changed ones. The seat compares the agents' settings and `crew_shell`, not all of that.
- An agent can move the whole `.claude` folder away and back, or delete it, and so change its settings after all. The seat is closed while the file is another one or gone. A chat that was open stayed inside the fence when this was tried. One that starts meanwhile has no fence, and that wasn't tried.
- What an app's `.mcp.json` starts is started by Claude itself, outside the fence. So the seat stays closed while that file, in the workspace or above it, names a program. Helpers that the owner added for themselves, or that come with a plugin, aren't looked at.
- A variable that once was in an agent's settings stays in its open chat after the file is right again. The look can't see it. Only a new chat is free of it.
- While nobody has the seat, a build that got round the fence isn't stopped at once. A look every 30 seconds was proposed and isn't built: nobody else is in Xcode then, and the next turn finds such a build before it starts. What a run in the queue leaves behind is watched for an hour. After that only the next turn finds it.
- A price more than a gap: a script that a reviewer or worker wrote for itself no longer gets the seat, because only named commands do. Without the seat it runs inside the fence, where a simulator or an app build is refused. What is needed again and again goes on the list.
- A build of the owner's own in one of the app's workspaces is stopped while somebody has the seat.
- During a turn with pictures, a simulator that somebody else starts is still shut down while neither Xcode nor Simulator is open.
- If somebody deletes `~/.crewcontrol` by hand while chats are open, their commands fail until `switch.py off` or a new chat.

**Until Codex has its starter (D-083)** no role in the app's profile may be on Codex, and `switch.py on` checks that. A Codex of the crew would keep the seat closed as long as it's open. So does any Codex chat of the owner's in Orca, because Orca starts those in a way that doesn't tell which folders they work in. That is safe, but Xcode work waits meanwhile.

Rejected:
- **The rules in the app's own settings.** They would bind the owner's chats too.
- **Another command for Claude in Orca's settings,** as for Codex. It isn't needed, and it would touch every chat of the owner's.
- **Only the rules, without the fence.** They judge the words of a command, so a script gets round them.

What changes for the owner: a Claude chat of their own in one of the app's *workspaces* counts as the crew's. One in the app's main folder doesn't.

And macOS may say once that a background item was added: that's the door. It's in the Mac's list of things to start at login, so that it's there after a restart. It runs nothing until a crew command asks for it.

Tried with the real Claude Code 2.1.355: which of the files counts in a worktree, that the main folder isn't affected, and that an open chat follows a change within 3 seconds, and that the rules and the fence refuse Xcode's tools. Tried with the real Orca: making a workspace without an agent. Not tried: a real Orca worker in such a workspace, all of it switched on, and the door after a restart of the Mac.

Affects: `xcode_turn/claude_agents.py`, `crew_shell`, `workspace.py`, `switch.py`, `seat.py`, `door.py` and `turn.py`, `xcode_mark.py`, `heavy_run.py`, `local_checks.py`, `bots/shared/xcode-rules.json`, `worker.md`, and the instructions of the Architect, Builder, Release and Reviewer. Extends D-081 to D-083.

### D-085 · Two screen tickets may be open at once, for different screens
Accepted, for the trial of D-082 · 2026-12-26 · owner

The owner wants a ticket for a screen under way whenever one can start. With one at a time, nothing was built for a screen while the last such ticket waited for its review.

- **At most two tickets marked "Xcode: yes" are open at once,** over all ideas of the trial, and only for different screens. The second may start once the first is in review. Two of the same screen stay one after the other, the next after the merge.
- **Still one agent in Xcode at a time** (D-081). The review and the fixes of the first go before the second ticket. The line for the seat had that order already.
- **A screen ticket that can start goes before every other ticket,** and one place within the limits is kept for it.
- **The trial covers every idea that the app's project facts name,** no longer one feature.

The price: other tickets get one place less while a screen ticket still has to start, and the second screen may have to take in what the first one changed.

No script counts the two or keeps the place. The Project Manager goes by the rule.

Affects: `bots/shared/screens-first.md`. Changes D-082.

### D-086 · Cheaper readers, and security where it matters
Accepted · 2026-12-26 · owner

The Reviewer's readers for tests, design and security run on Sonnet 5.6 with medium effort, and maintainability on Sonnet 5.6 with low effort. Correctness runs on Codex `gpt-6.3-astra` with medium effort. The security reader looks only at changes that touch sign-in or permissions, keeping households or accounts apart, private data, calls to a server or another service, text or files from outside, AI calls, secrets, packages, or the rules and build files the crew works by, and at every finished feature as a whole. The same goes for quick fixes and later rounds.

Why: on the first app, over about a day, review took 40% of the crew's Claude use. In 34 security readings the Reviewer upheld a problem in 9, and only one problem was found by no other reader. The owner chose the models.

Watch: the design reader found six of 39 must-fix problems that no other reader did, while it ran on Opus. If problems start to slip through to the finished feature, it's the first one to put back. A finished feature is now the first time security reads most of its code, so its brief says so.

**With the strict rule for Xcode** (D-084), no role of the app may be on Codex until Codex has its starter (D-083). Until then such an app keeps `reader_correctness` on Claude, on what it had. Afterwards it gets the line from `examples/profile.toml`.

Affects: `crewcontrol.py`, `examples/profile.toml`, the Reviewer's soul, `bots/reviewer/readers.md`, `templates/verdict.md`, design.md, design.html, SETUP.md. Changes D-073.

### D-087 · Another reader stands in while the Xcode lock is on
Accepted · 2026-12-26 · owner

Correctness runs on Codex `gpt-6.3-astra` normally, and on Sonnet 5.6 with high effort while the Xcode lock is on. The section `[models.with_xcode_lock]` in the app's profile names such stand-ins, for the Reviewer's readers only. Whether the lock is on is looked up each time the profile is read, so nobody has to change anything when it goes on or off. The reader for tests goes to low effort.

Why: the lock allows no Codex outside the fence (D-084), and the owner wants Codex for correctness whenever it can be. A Codex reader that still runs when the lock goes on is in the way of `switch.py on`, as before.

The Reviewer takes a reader's model from what `check` prints, not from the profile. Once Codex runs inside the fence (D-083), take the section out: then Codex reads with the lock on too.

Affects: `crewcontrol.py`, `xcode_turn/switch.py`, `examples/profile.toml`, the Reviewer's soul, policy.md, design.md. Changes D-084 and D-086.

### D-088 · Work held on purpose is paused, not stale
Accepted · 2026-12-26 · owner

The Project Manager or the Product Owner can put work on hold, with a reason and a time to look again. Crew view shows it as **Paused**, in a calm color, with the reason and since when. It's in no list of stale work, the roll call and the review sweep leave it alone, and the time on hold doesn't count as time without progress.

- **What it covers:** named tickets, one feature or the whole project. Three ledger lines, `hold_started`, `hold_extended` and `hold_ended`, written only by `scripts/hold.py`.
- **Who:** the Project Manager for tickets and features, the Product Owner for ideas too, and for the whole project only on the owner's own words. Only whoever set a hold, or the Product Owner, changes it. It isn't a crew state: stopping and starting the crew stays with the owner's words (D-045).
- **It can't be forgotten.** Each hold runs 24 hours at most before it needs extending. Past its time, the page says "overdue" and the roll call wakes whoever set it. Two hours later it covers nothing, and the work counts as usual.
- **What it never covers:** an incident and its quick fix, a question for the owner, cancelling, a release that is already going live and what follows it, and a worker that is still busy. Everything else beside it is judged as usual.
- A ticket that hasn't started waits behind a held one of the same idea, for a day at most, as it does behind one that waits for the owner.

Why: the crew held work on purpose, but nothing recorded it. So the page called it stale, in red, and the roll call kept waking bots about it. Stretching the time before something counts as stale would have hidden work that is really stuck.

The policy doesn't enforce a hold: the bots keep to it by their instructions.

Not proven yet: that the live bots record a hold each time, and end it (T21).

Affects: `scripts/hold.py`, `ledger.py`, `roll_call.py`, `review_waiting.py`, crew view, the Product Owner's, Project Manager's, Builder's and Architect's souls, `roll-call.md`, design.md, design.html, runbook.md. Changes D-043.

### D-089 · The crew's helper is signed, so Apple's approval lasts, and the owner knows what that costs
Accepted, built. The first try with the real key failed safely, and the correction isn't tried yet · 2026-12-26 · owner

Apple's service lets an unsigned program in for 24 hours at most. So the owner would have had to approve the crew's helper (D-081) again every day, and pictures would have stopped whenever that was forgotten. The owner was told plainly that a signed approval protects less, and chose it: "Sign it anyway".

**What got weaker.**
- Apple's service remembers an unsigned program by its place and its exact content. A signed one it remembers by the developer team and the program's name alone. That was read in Xcode 27.3, and Apple doesn't document it.
- On a Mac where Apple's signing tool may use the key without a question, as Xcode sets it up, any program that runs as the owner can sign another program the same way. That one would then be let in as the helper, without a question and without an end. Our limits, one app and one folder, are inside our helper, so it wouldn't have them.
- What still limits such a program is Apple's own permission for folders. It covers only the crew's own copy of the app.
- The seat, the fence, the door and the watch stay as they are. They keep the crew's agents from using Xcode by mistake or habit. Against an agent that works on getting out they never held (D-084), and now Apple's approval doesn't either.

**How it's built.**
- **One command for the owner,** `xcode_turn/sign_helper.py`. It builds and signs the helper beside the one in use, puts it in its place, allows it and the crew's copy for good, restarts Apple's service, and checks both approvals and that the project opens. It says "All done" only when Apple's service has both written down without an end, and Apple's own activity log says "always" for exactly these two. If the words are unknown, it says that it can't tell and shows them, and the signed helper stays in use.
- **It doesn't start while somebody has the seat or waits for it,** and nobody of the crew gets the seat until it's over.
- **If it fails, the helper from before goes back,** with its own approval, which nothing touched. The new approval is taken away again. This can't be promised in every case: Apple's service has to take the approval back, and what it does with two approvals at once isn't documented. The command tries the old helper and says what is true. After a power cut, running it again goes on from there.
- **Before every turn** the helper has to be exactly the one that was signed. Its fingerprint is in the crew's folder, which nobody inside the fence can write to. That finds a changed helper. It can't find another program that was signed the same way.
- **Who signed is only on this Mac,** in `.local/`, and is never printed.
- The helper's program itself didn't change, and neither did its limits.

**The unsigned helper's own command said "All done" too early.** Apple's service asks nothing while an approval still counts, so `approve.py` renewed nothing before the old one had ended. Now it takes the older approval away first, and checks the new end. An approval without a named end counts as an error there, never as one that lasts. So it can be run at any time of the day. If it fails right after that, today's approval is gone too, and it says so.

**The first real signing failed, on the same day.** The commands waited for Apple's question right after connecting. Apple's service only asks when a program first opens a project, as its own log says, so nothing was asked and no approval came. The command put the unsigned helper back, and the crew could go on. The tests hadn't found it, because their stand-in for Apple's service was written from what the code expected.
- Now both commands open the crew's copy of the app, which brings the question, and answer it while the opening waits. If they can't find the question, they ask the owner to allow the helper in Apple's window. They never answer a question that isn't surely the helper's.
- The unsigned helper's approval is taken away only after the project has opened once with it. Whether Apple's service will ask after that can't be seen before.
- When signing, the folder is allowed for good only after the helper, as long as its permission from before still counts. A new one may cost the older one, and until then nothing of today's is touched. When none counts it goes first, because the helper can't open the copy without it. If the folder's permission still gets lost, the command allows it again for 24 hours.
- What Apple's service lists as denied, or as an attempt to open a project, doesn't count as allowed.
- The stand-in now follows the lines of a real log, which are written beside it, and the shape of `status` that Apple's own types in Xcode read and write.
- Both commands keep what they said and what Apple's service answered in a file in `.local/`, without the certificate and the team. The owner had closed the window, so nobody could read why it had failed.
- **Never seen for real yet:** which of its lists Apple's service fills when, answering it with `approve`, and everything about a signed approval. Each of these stops safely and is written down.

**What ends a signed approval.** For certain: `sudo xcrun mcp-server deny <id>`, `clear-permissions` and `reset-all`. Only expected, from what Apple's service writes down: a new version of the helper, a renewed certificate of the same team, or an update of Xcode or macOS doesn't end it. What happens when the certificate runs out isn't known.

**Back to strict:** `sign_helper.py <settings.toml> --back`. It takes the lasting approvals away, puts the unsigned helper back and allows it for 24 hours. From then on `approve.py` is needed for each day with pictures. By hand it's `deny` for both ids in `xcrun mcp-server status`, `build_helper.py --replace`, and `approve.py`. Going back to older code needs `--back` first, because older code doesn't know a signed helper.

Rejected:
- **Unsigned, with one command a day.** The strictest, and it was recommended. The owner didn't want the daily step.
- **Making the key ask each time.** Closer to today's strictness, but macOS would then also ask whenever Xcode signs an app for a real iPhone or iPad.

Affects: `xcode_turn/sign_helper.py`, `approve.py`, `build_helper.py`, `turn.py`, `seat.py`, `short_test.py`. Changes D-081.

### D-090 · What only some apps need is an optional part, and the Product Owner offers it
Accepted, not tried live · 2026-12-26 · owner · `platforms` and a Windows PC added by D-094

The owner wants the crew to be usable by anyone, for any coding project. Its flow was general already, but the rules for early pictures and one agent at a time were written for Apple apps, and every worker read about simulators and Swift. Now such things are optional parts, in `components/`. The bots notice when one would help, the Product Owner asks the owner, and guides them through setting it up.

- **Four parts to begin with:** `browser` (looking at a website), `apple` (Xcode, simulators, Swift), `screens-first` (D-082, for any app with a screen) and `one-xcode` (the lock of D-081 to D-084).
- **A part is a folder** with what the owner hears, how to set it up, check it and turn it off, and the rules while it's on. The script and the bots find a new one by themselves.
- **Nothing is on without the owner's yes.** The answer stands in the app's facts file, under Components: `agreed`, `on`, `later` or `no`. A part is `on` only once its check worked. `scripts/components.py` writes it, and refuses a part whose needs aren't met. For the lock it looks whether the lock is really there.
- **Noticing.** The Product Owner runs `components.py look` for each idea, which goes by the names of the app's files. Any bot can tell it "Optional part: `<name>`". The facts file says so to all of them.
- **Asking.** A part the crew can't go on without is asked about at once. A useful one waits until no other question is open, one a week at most. After "Not now" or "No" it isn't offered again, unless the owner asks or it becomes necessary.
- **Workers get only what fits.** `worker.md` and the Reviewer's instructions name the command that prints the rules of the parts that are on.
- **The mark is called Screen now.** `ticket_marked` takes `"screen"`, and still `"xcode"` for the ideas of the trial. Both mean the same to the lock.

**The trial of D-082 goes on as it is.** Its three ideas keep `bots/shared/screens-first.md` until they are finished, because the marks and the way of working can't change halfway. After that the app takes the part `screens-first`, the line in its facts goes, and so does that file.

**The lock stays Mac-wide.** While it's on, the crew's work on every app runs inside the fence. Tried in the fence on 2026-12-26: a test browser with a sandbox of its own crashes, one started with `--no-sandbox` works, and so does Orca's browser command. The rules of `browser` say so. Fencing only the app that uses Xcode was rejected for now: the same bots work on every app, so there would be a way round the lock.

Rejected:
- **Switching parts on by themselves when they fit.** Some need a download, a password or a quiet crew, and the owner should know what changes.
- **A question about all parts when an app is set up.** Four questions before the first idea, about things that may never be needed.
- **A part for Android.** Nobody could try it here. `screens-first` takes a note with the app's own two commands instead.

Still not general: complexity is measured only for Python and Swift, and the crew needs a Mac with Orca.

Not proven yet: a real owner set up by the live Product Owner, and all of it on a website (T22).

Affects: `components/`, `scripts/components.py`, `product-owner/components.md`, the Product Owner's, Architect's and Reviewer's souls, `worker.md`, `new-app.md`, project, ticket and plan templates, `ledger.py`, `xcode_mark.py`, `screens_report.py`, `switch.py`, the takeover's guide, design.md, design.html, crew.md, README, AGENTS.md. Extends D-081 to D-085.

### D-091 · Each ticket gets a level, and the level picks the models
Accepted for step 1 · 2026-12-26 · owner's idea. D-101 accepts part of step 2. The rest and step 3 are proposals. Not tried on a ticket yet

The Architect rates every ticket **low**, **medium** or **high** by how hard it is, not by how long. The rating picks the coding worker, the readers and who gives the verdict. A ticket that fails its review moves up. It replaces the ticket size (small, regular, large), which picks only the worker and has the same model on all three today.

**The rating**

- **Low:** one obvious place, copies a pattern the app already has, easy to check. Wording, colors, spacing, a simple setting.
- **Medium:** normal work with a clear plan, the way the app already does things.
- **High:** a new pattern, several parts of the app at once, tricky timing or syncing, sign-in, private data or data changes. Every quick fix to the live app is high.
- Not sure: the higher one. The change can raise the level, never lower it: a "low" ticket that turns out to touch sign-in or private data becomes high.

**The models**

| | Low | Medium | High | Stuck |
|---|---|---|---|---|
| Coding worker | Sonnet 5.6 low | Sonnet 5.6 high | Opus 5.6 medium | Opus 5.6 high |
| Verdict | Opus 5.6 medium | Opus 5.6 medium | Opus 5.6 high | Opus 5.6 high |
| Reader: correctness | Sonnet 5.6 medium | Codex `gpt-6.3-astra` medium, or Sonnet 5.6 high | Codex `gpt-6.3-astra` high, or Sonnet 5.6 high | as high |
| Reader: tests | Sonnet 5.6 low | Sonnet 5.6 low | Sonnet 5.6 medium | as high |
| Reader: maintainability | none | Sonnet 5.6 low | Sonnet 5.6 low | as high |
| Reader: design and docs | only if the change touches it, as medium | Sonnet 5.6 medium | Sonnet 5.6 high | as high |
| Reader: security, by the rule of D-086 | the ticket moves up instead | Sonnet 5.6 medium | Sonnet 5.6 high | as high |

"Stuck" is never a rating. Where there are two, the second is for when Codex isn't there or the Xcode lock is on (D-087).

**Moving up**

| Rated | After the first failed review | After the second, and the Architect's call |
|---|---|---|
| Low | medium, fresh worker | stuck, fresh worker |
| Medium | high, fresh worker | stuck, fresh worker |
| High | the same worker fixes it | stuck, fresh worker |

- The review moves up with the ticket. After a move, the new level's readers all run once. Otherwise a later round runs only the readers that found a blocker, and any whose subject the fix touches.
- What doesn't count as a failed review today (a retest, a failed full check) doesn't move a ticket up either. If the ticket itself is wrong, it goes to the Architect, not to a stronger model.
- The limits stay: two rounds, the Architect's call, one more round, then the owner.
- **A finished feature always gets a high review,** whatever its tickets had.

**The Reviewer becomes a coordinator, like the Builder.** We found no way in Orca to choose a bot's model for one chat, only for the workers it starts. So the Reviewer runs on Sonnet with medium effort, starts the readers, keeps the record and passes the result on. A new worker, the **judge**, runs on the level's Opus. It checks the findings, tries to break the change, runs the full check and writes the one verdict.

**With another provider**

- With both plans, the profile names the preferred one. It does the work, and the other does the Architect's critic and the correctness reader. We suggest Claude.
- With one plan, those two checks run on another model of the same provider.
- When the preferred plan reaches its cap, new tickets may start on the other one. The owner switches this on; it's off to begin with.
- Codex coding workers would be: low `Sol 6.2` medium, medium `Sol 6.2` xhigh, high and stuck `gpt-6.3-astra` high. Low effort isn't used on either: on the benchmark it loses 8 points or more, to save about $0.24 a task or less. The exact name of Sol has to be checked first.

**In three steps, each with its own 👍**

1. The rating, the levels, moving up, fewer readers in later rounds, and the judge. Claude does the coding.
2. The preferred provider, and going over to the other plan at the cap. Codex can code only where it runs inside the fence (D-083), or where there is no Xcode lock.
3. A crew without Claude, only if somebody needs it. The bots and some of the limits are built around Claude (D-011), so this is a project of its own.

Why: the owner wants to run more tickets at once for the same plan. On the first app, in the first nine hours of 2026-12-26, review took 46% of the crew's use at list prices and the coding workers 16%. On the Artificial Analysis Coding Agent Index, the coding settings compare like this:

| Setting | Score | Cost per task |
|---|---|---|
| Sonnet 5.6 low | 48.4 | $0.51 |
| Sonnet 5.6 high | 53.6 | $1.00 |
| Opus 5.6 low | 57.4 | $1.56 |
| Opus 5.6 medium | 57.6 | $1.64 |
| Opus 5.6 high | 58.7 | $2.07 |

The scores and costs are read off the chart, so they're approximate. We estimate that a low review costs about 40% less than a full one does today. All savings here are estimates.

Watch, for each level, after about 20 tickets:

- **Cost per merged ticket, and how many pass the first review.** Medium pays off while the cheaper worker causes fewer than about one extra failed review in seven tickets, low fewer than about one in eight. If low misses that, those tickets start at medium.
- **Problems found in the finished feature that a ticket's review should have caught.** Failed reviews don't show these. If a level lets more through, its review is strengthened first.

Rejected: six complete teams of bots, because that is over 80 settings to keep right, and most bots work across many tickets; the Project Manager rating tickets, because the Architect knows the code and sets the size already; moving up only in round 3, because a round costs more than the cheaper worker saves; Opus with low effort, because it saves about 5%; and a verdict from Sonnet, because a cheap worker needs a stronger last check.

The owner settled two questions on 2026-12-26:

- **The Architect stays on high effort for now,** because it sets every rating. Medium would save about 4% of the crew's use. We look at it again with the first numbers.
- **Without Codex, the Architect's critic runs on Sonnet 5.6 with high effort,** never on the Architect's own model.

Step 1 affects: `crewcontrol.py`, `examples/profile.toml`, `scripts/new_project.py`, `scripts/ledger.py`, `scripts/snapshot.py`, `xcode_turn/switch.py`, crew view, the Architect's, Builder's and Reviewer's souls, `bots/architect/tickets.md`, `bots/reviewer/readers.md`, the new `bots/reviewer/judge.md`, `bots/shared/worker.md`, the rules of `screens-first`, the ticket, plan and verdict templates, design.md, design.html, policy.md, snapshot.md, crew.md. It changes D-026, D-072, D-073, D-086 and D-087.

### D-092 · A simulator that starts has the queue to itself
Accepted, built and not seen in real use yet · 2026-12-26 · owner

While a simulator starts, until it has settled, no other heavy run of the queue begins. And the start waits until the runs that are going on have ended.

Why: a start needs most of a computer for about 40 seconds. Measured alone, 14 times, it took the load to between 43 and 115 on 10 cores. On a day with builds and tests beside it the load went to 700, a picture took over 6 minutes, and an unrelated check failed as overloaded and had to run again. The queue counted runs, and a start inside one of them wasn't seen.

- **Every way a simulator starts:** a turn's pictures and tries, tests in the queue, and the full check. A turn knows when it starts one. A command in the queue can start one from any script, so there a small program stands before Apple's `xcodebuild` and `xcrun`. It waits before tests in a simulator, or before one is switched on, and then becomes Apple's own program. Everything else goes straight on. A simulator that comes on without it, such as from a tool called by its full path, can't be held up. It still keeps new runs waiting.
- **Settled** means that the simulator used less than 2 cores for 5 seconds, 20 seconds after it came on at the earliest and 2 minutes after at the latest.
- **Both waits end.** A start waits 8 minutes at most for other runs, and then a turn still waits for a calm Mac, 10 minutes together at most. Everybody else waits 10 minutes at most for a start. If none has come on after 10 minutes, as when a long build comes first, others may begin until it does. Whoever goes on because the time is up says so.
- **Nobody waits for each other.** The order is always the seat, the app's lock, the queue. A start first closes the gate and then looks at who is running. A new run first takes its place and then looks at the gate. If it's closed, it gives its place back before it waits. So does one that waits to run alone. Two runs that both want a start don't count for each other while one of them waits.
- **A run that is killed or crashes frees everything,** because all of it are locks that macOS lets go of with the process. A command that was still waiting then ends, and starts nothing.
- **The full check's time limit** stands still while it waits. So do a turn's 30 minutes, but if somebody waits for the seat, a turn ends after 60 minutes in any case.
- **Each try of the app has a session name of its own.** Apple's service refuses a name that was used shortly before, and the crew always gave the same one. It still ends only its own session.

What it costs: a turn keeps the seat while a running check ends, and other runs wait about a minute or two for each start, longer when tests are built first.

What it doesn't do: work outside the queue, such as the agents themselves, still counts towards the load. The full check's own parts run side by side as before, also while its simulator starts.

Rejected: keeping a simulator on between turns. Pictures, tries and tests each use one of their own, so it would have saved one or two of five starts, for a lot of memory on a computer that had little left. It stays possible later.

Affects: `scripts/heavy_run.py`, `xcode_turn/start_quietly`, `turn.py`, `local_checks.py`, `screens-first.md`, `components/one-xcode/rules.md`, design.md, design.html. Changes D-081.

### D-093 · Crew view shows how busy the Mac is
Accepted · 2026-12-26 · owner

Three small dials beside the spend: processor, memory and disk. Pointing at them opens the last hour. On the iPhone they stand beside Now and Project, and a tap opens the same. They show the Mac the crew runs on, never the phone.

- **Red only when it matters.** Memory: when macOS itself says it runs short, because a full memory is normal on a Mac. Processor: ten minutes at 95% or more, because a build may use all of it for a while. Disk: less than 20 GB free. The panel then says what's short, and for memory and the processor which app uses the most.
- **Read by the page's own server,** every 10 seconds, from the Mac's counters. It keeps the hour in memory only, so the charts start empty. After sleep there's a hole.
- **It only shows.** No bot acts on it, and it changes nothing about how many builders run.

Rejected: bars or graphs that are always visible, and a sentence without numbers. The owner wanted it small.

In a window narrower than 1,000 points that isn't a phone, the dials are left out, so the crew keeps its room.

Affects: `crew_view/mac.py`, `crew_view/page/mac.js`, `server.py`, `now.js`, `sample.py`, crew view's README, design.md and design.html. Extends D-060 and D-080.

### D-094 · The crew can run on a Windows PC, in Ubuntu inside Windows
Testing · 2026-12-26 · the owner chose to try WSL, the details are the lead agent's · tested on Linux only, never on a real PC (T23)

The core of the crew runs on a Windows PC inside WSL2, with Ubuntu 24.04 or newer. Orca is installed in Windows. This folder, the apps, Claude Code, the sign-ins and all eight bots are in Ubuntu, on Orca's WSL host. Building Apple apps, crew view on an iPhone and its dials (D-093) stay Mac only.

Why WSL: the scripts, the locks and the bots' commands are made for a Unix system. In Ubuntu they stay the same, so there's one crew to look after, not two. Orca supports a WSL distro as a host, and a bot there uses the Claude Code that is signed in there.

- **Set-up knows where it is.** `./setup` gives advice for Ubuntu, leaves out the programs of Windows and Ubuntu's screen reader, which is also called `orca`, and refuses a folder on a Windows drive, because locks and permissions don't hold there. In Windows itself, `setup` and `crew-view` say in one sentence where to go.
- **Optional parts name their `platforms`.** `apple` and `one-xcode` say `macos`. Elsewhere they aren't offered and can't be recorded as agreed or on, and their rules are left out for an app that came from a Mac. Taking over an app that needs Xcode is refused.
- **Signals between bots keep their words,** such as "Mac load" and "The Mac is too busy for the full check". The bots look for them.
- **What runs is asked from Linux itself** (`scripts/linux_processes.py`), as it is from macOS, so a run that hangs is stopped there too, with all it started (D-095).
- **Line endings are fixed** in `.gitattributes`, because bash refuses those of Windows.

**A stronger block list, on every computer.** It now also refuses:

- a push with another option than `-C` before it (`git -c … push`, `git --… push`), of all branches at once, with `-f` joined to another letter, or to the full name of a shared branch;
- a merge with the repository named first (`gh -R … pr merge`), archiving or renaming a project, and the same changes through `gh api`;
- `powershell`, `pwsh`, `cmd`, `wsl`, `git.exe`, `gh.exe` and any `.exe` under `/mnt`. From Ubuntu they would act with the sign-ins of Windows, past the other rules.

There is no rule for Claude Code's PowerShell tool: on Windows, our Bash rules switch that tool off, and a rule that names it would keep it on.

Its limits: it still catches slips and isn't a wall. A plain `git push` while on a shared branch, `bash -c "…"` and a command in capitals get through. That a full path or `.exe` is caught was seen in Claude Code 2.1.355, but its documentation doesn't promise it. A bot can also still read and change files on the Windows drives.

Rejected:

- **Windows itself.** The locks, the shell scripts and the way processes are stopped would all need a second version, and the bots' instructions a second set of commands.
- **A remote host,** with the PC only as a window. It needs a second computer that is always on, which costs money or is a Mac anyway. It stays the plan for phase 5 (D-013).

Must be proven on a real PC (T23):

1. The whole path in `docs/windows.md`, by someone who isn't an engineer.
2. The seven offered bots land on the WSL host, and `./setup` finds all eight.
3. Orca's settings of step 4 count for the chats on the WSL host.
4. The regular checks still run after Orca has stopped its idle part in Ubuntu, about five minutes after the last use, and after a restart of Windows. Orca's source says a due check wakes it.
5. The block list holds there, for a bot and for a coding worker.
6. Pictures with Orca's browser, crew view in the browser of Windows, and the limits on heavy work. Those were measured on a Mac, and Ubuntu doesn't see how busy Windows is.

Affects: `scripts/this_computer.py`, `scripts/linux_processes.py`, `scripts/mac_processes.py`, `setup`, `crew-view`, `crew_view/`, `crewcontrol.py`, `scripts/setup_crew.py`, `install_bots.py`, `components.py`, `heavy_run.py`, `takeover/`, `components/`, `bots/shared/blocked-actions.json`, `product-owner/components.md`, `new-app.md`, `.gitattributes`, the tests on GitHub, `docs/windows.md`, SETUP.md, README, AGENTS.md, runbook, design.md, design.html. Amends D-032, D-056 and D-090.

### D-095 · One look at the screens, an end for runs that hang, and no search of the whole disk
Proposed · 2026-12-26 · the owner wants the crew efficient again, because the processor is what everybody waits for

Three things used it for nothing, all seen on one afternoon.

- **A review of one ticket looks at its screens once.** The judge walks what the ticket needs on one device, looks at the other devices once, and repeats only what failed or changed. A tweak, a bug or a quick fix has no whole feature after it, so there the judge walks the acceptance examples on each device where the change shows. It reads the tested lines from the full check. Before, one review took seven runs in a row in the queue, 28 minutes, partly to repeat walks on other devices.
- **What stays as complete as it was:** the full check of each ticket and of the whole feature, the walk through every acceptance example of a whole feature, and every check of food safety, other safety and private data.
- **A heavy run has a time limit:** 60 minutes from its own start, or what `--minutes` says. Then it's stopped with the programs it started, and its place is free. Waiting for a turn or for a simulator's start doesn't count. The steps of `local_checks.py` keep only their own limit. For an app without it the whole full check is one command here, so the judge gives that one 180 minutes.
- **Why no limit helped before:** only the steps of the full check had one. Two tests that a judge wrote itself never ended. The judge had started them in the background, so the limit of its own shell only ended the command that waited for them. They held both places for half an hour.
- **A run stopped for its time never says that the Mac was overloaded,** because that means "run it once more".
- **Why 60:** the longest normal run seen took about 30 minutes, and a busy Mac can double that. A limit that everybody gets must never cut off normal work, so it's only the last resort. It would not have helped that afternoon. What helps is that the judge gives every test of its own `--minutes 10`, and the workers one that could go on for good.
- **No search of the whole disk or home folder.** One `find /` took 3 to 4 of 10 cores for over three minutes, after its command was gone. The crew's fence now refuses such a `find` and says what to do instead. The rules of the workers, the judge and the readers say the same for every other way.
- **Nobody reads a running command's own output file from inside a command,** because that can go on for good.

What it doesn't do: a container belongs to Docker, not to the run, so it stays on. Whoever starts one names it and removes it. The stop looks twice, also for programs that were started meanwhile. One in the background whose own starter ended at once can still be missed, but only if the run didn't come through the crew's fence. Neither holds a place any more. The fence works only while the Xcode lock is on, sees only `find` typed as a command, not one inside a script, and refuses a text that has such a command at the start of a line.

Rejected: stopping a run that prints nothing or uses much processor time. A long build or test does both.

Not proven yet: how many runs a review with screens takes now.

Affects: `scripts/heavy_run.py`, `xcode_turn/fence`, `judge.md`, `readers.md`, `worker.md`, `takeover/survey.md`, design.md, design.html. Changes D-081 and D-091.

### D-096 · Plan usage may be 11 minutes old
Accepted · 2026-12-26 · owner

The crew goes by a plan usage figure that is up to 11 minutes old **at the moment of the decision**. An older one, one without a time, or none, still stops the step. Nothing else changes: every other reading keeps `stale_after_seconds`, 5 minutes by default, and the cap stays at the percentage in the profile.

The snapshot now says when Orca read each figure, and the decision counts from there. Before, the figure was judged only when the snapshot was taken, with 5 minutes, and could then be used for another 5.

Why: the crew asks Orca for each snapshot. Orca then renews a figure whose last check is 5 minutes old or more, and otherwise gives the one it has. That check ends a few seconds after the time on the figure. So for a few seconds the figure was over 5 minutes old, and Orca didn't renew it yet. The crew said "plan usage is unknown" and paused the step, though a second try a minute later worked.

How old it normally gets: 5 minutes and a few seconds when it's read, and at most 5 more until the snapshot itself is too old. That's a little over 10, so 11 is enough.

What can still stop a step: Orca waits 10 seconds for a renewal and then gives the old figure. After a quiet time that one can be far older than 11 minutes. It's rare, and the next reading is right again. If it does turn up, the smallest cure is for `snapshot.py` to ask Orca once more before it says that the figure is out of date. A higher limit wouldn't help.

Rejected: a longer `stale_after_seconds`, because it counts for the reviews and the counts too. A new line in the profile, because every app would need it and nobody has a reason to choose another number.

Affects: `crewcontrol.py`, `scripts/snapshot.py`, `examples/`, docs/snapshot.md, docs/policy.md.

### D-097 · The crew updates itself
Accepted · 2026-12-26 · owner

Every computer with the crew gets new versions by itself. An Orca automation runs `scripts/update.py check` every hour, without AI. `./setup` has the agent make it, after telling the person what it means.

- **Only a release** (D-098), and only one that is part of GitHub's `main`.
- **Never over somebody's own work.** With local changes, saved or not, or on another branch, the folder stays as it is.
- **At a quiet moment:** when no bot of the crew and no worker is busy. After a day it goes ahead, as "Update the crew" always did.
- **The new version sets itself up.** The update runs that version's own `./setup --yes`, and starts crew view again if it was on. If the computer stops halfway, the next check finishes it.
- **Quiet unless it matters.** The Product Owner tells the owner when something was in the way for three days, when the crew isn't ready after an update at the second try, or when an app's own block list is older than the crew's. The first two at most once a week, the last once for each update.

Why: the owner goes on improving CrewControl and has it on more than one computer. "Update the crew" only helps when somebody thinks of it.

What it means: whoever can make a release decides what the bots do on every one of those computers, with full access. So the person is told before it's switched on, and can switch it off.

Rejected: every change on `main` at once, because one bad merge would reach everybody within the hour. Cloud or login services of the computer itself, because Orca's automations already run where the bots do. Changing the apps' block lists as well, because those are in the apps' repositories and go through review.

Not proven yet: a real update on a Windows PC (T23).

Affects: `scripts/update.py`, `scripts/setup_crew.py`, AGENTS.md, SETUP.md, windows.md, runbook.md, design.md, design.html.

### D-098 · Improvements go out together, as a release
Accepted · 2026-12-26 · owner

- **The gate.** GitHub's `main` only takes pull requests whose tests passed. Nobody has to approve them, because one person looks after CrewControl. A rule on GitHub refuses every commit without passed tests, the owner's too, and nobody can delete `main` or rewrite it.
- **The stack.** What is merged waits on `main`. The owner's own Mac runs it already, so it gets tried before others have it.
- **The release.** Every Monday GitHub tests `main` once more and makes a release of what is new. Nothing new, or a failed test, means none. The owner can start one at any time.

Why: the owner wants to improve CrewControl often without disturbing the other computers each time, and with a moment in between to notice a mistake.

Rejected: a yes from the owner for every release, because then a forgotten click means no updates. Two branches, as the apps have, because one branch with releases does the same with less to keep in step.

Limits: GitHub runs the tests on Linux only. The tests about Xcode run on the owner's Mac, before a merge.

Affects: `scripts/release.py`, `.github/workflows/`, `scripts/update.py`, AGENTS.md, SETUP.md, runbook.md, design.md, design.html.

### D-099 · An update of the crew's rules doesn't take the staging slot
Accepted · 2026-12-26 · owner

A pull request into staging takes no slot, and is finished once it's merged, when both are true:

- **GitHub shows that it changed only `.claude/settings.json`,** the block list that `install_bots.py block` writes. What a bot says about it doesn't count.
- **Nothing shows a feature behind it:** no ticket, plan, design, card or `staged` line, and no feature, tweak or quick fix branch. A hold without tickets doesn't count, because it moves no work.

If either can't be told, the merge is treated as before: unknown, so the slot counts as taken. A `staged` line keeps its meaning, so nobody writes one for such an update.

**The file reaches production without a final OK of its own.** It goes live with the next release, also when it was merged after that feature's 👍, and it no longer stops a release.

Why: an app's new block list was reviewed and merged without a ticket. With no `staged` line after it, the crew couldn't tell what was on staging and would have refused the next feature. The roll call asked the Architect for tickets.

Rejected: recording `staged`, because then it takes the slot and waits for a final 👍 on something the owner can't see. Recording `dropped`, because nothing was taken out. A new ledger line for it, because then a bot's word would free the slot. Counting `AGENTS.md` or documents too, because those belong to the app.

The roll call and crew view show it as finished, with no line written by hand. `idea.py list` sees only the ledger, so it says "merged, a change without an idea behind it".

Limits: the file counts, not what's in it. An app's own settings in `.claude/settings.json` pass as the block list too, and only the review before the merge looks at them. Deleting the file doesn't pass. GitHub gives the newest 50 merges into staging. After 50 later ones the roll call would show such an update as open again. Before its own merge it still waits for a free slot, like any other pull request.

Affects: `scripts/snapshot.py`, `scripts/roll_call.py`, `scripts/idea.py`, the Project Manager's soul, docs/snapshot.md, docs/policy.md, docs/design.md, docs/runbook.md.

### D-100 · Every test asks first whether the computer has room
Accepted · 2026-12-26 · owner

Every test on this computer first asks a small program for room, except tiny ones. It answers from what is running, who waits and how busy the whole computer is. It uses no AI. It's a part of the queue, `heavy_run.py`, not a second one.

Why: the queue counted only its own runs. It never looked at how busy the computer was, and many of the builders' smaller tests asked nobody. Loads of 65 to 220 on 10 cores were seen on one day. Tests then ran into their time limits and were repeated.

**Who gets what answer**

- **A review waits in line and goes first.** That's the full check, whatever is started from a workspace called `review-…`, and every run with `--review`.
- **A builder is put off:** exit code 79 and one line, "heavy_run: not now, because …". Nothing was run. The queue uses 79 for nothing else, and neither do the shell and `timeout`. The line says that no test failed. 75 stays "couldn't run", 124 "out of time".
- **For 15 minutes at most,** counted from the first "not now" in that workspace to its next run. After that it waits in line like a review, ahead of everybody who asked later and holds no lock, reviews too. So on a day when the load never falls, whoever asked first goes first. 15 minutes is about two full checks, whose middle was 7.5 minutes.
- **With nothing left to code** a builder adds `--wait`, so no AI has to ask again and again. It must still test before it hands over.
- **The Project Manager names one urgent ticket,** `room.py urgent <KEY> --pr <N>`. Its tests and reviews go first in every line: for a place, for the app's lock and for the Xcode seat. Only a run that already holds a lock goes before it. That counts for what asks from then on, not for what stands in a line already. Its turns with pictures keep their usual place in the line for the seat. It ends by itself after 4 hours, so a forgotten one does no harm.

**When there's room**

- **A free place** of `max_heavy_runs`, as before. All tests share these places. On the busier of two days the crew's own runs, small tests included, filled about one of the two on average, so more places weren't needed.
- **A load below 3 for each core,** 30 on this Mac. Of the checks without simulators whose first step showed a load of 30 or less, 3 of 30 later went past 80, from where a failure counts as the computer's fault (D-077). Above 30 it was 5 of 7. Those are few, so the number is to be looked at again with the new record.
- **What just began counts already.** The load is an average that shows only 63% of something new after a minute. So each run that began lately adds one full computer to it, less with every second. Without that, several would start in the same quiet moment. Only the first in line may start, so two never decide at once.

**What is tiny:** less than 10 seconds. No bot has to judge it: each test goes through the queue the first time, and the queue then says "it's tiny. Run exactly this directly next time". Of the direct test calls measured, a third were that short, and together they took about 1% of the time.

**Nobody waits for good, and nobody waits for each other**

- A load that never falls, also when other programs cause it, holds a review for 10 minutes at most and a builder for its 15. Then they start one after the other, a minute apart. Nobody waits longer than 3 minutes for that minute, because a turn with pictures can take a place again and again. For half an hour after such a wait the next ones wait only 2 minutes for the load, unless somebody saw it fall meanwhile.
- After that only the places count, as before the gate. A run that hangs in one is stopped by its time limit.
- The order of the locks stays the same: the seat for Xcode, the app's lock, a place. A builder is put off before it takes one of them. Whoever holds the seat or the app's lock already isn't put off, and goes before everybody who holds neither, urgent runs included, because others may wait for it. Otherwise it could stand behind one that only waits for the load.
- A review waits for the load before it takes the seat or the app's lock, so others can use them meanwhile. With one in its hand it waits only 2 minutes for the load.
- There is now also a line for the app's lock. Before, whoever happened to look first got it.
- A later step of a full check goes before everybody, whoever holds a lock included, and doesn't wait for the load: it made that load itself, and it may hold what others wait for.
- A place in line is a lock, so it's free when its run is killed, crashes, or the computer restarts. One that is only frozen is passed over after 30 seconds.
- `--alone`, `--exclusive`, the seat, the wait for a simulator's start, the fence and the time limits work as before. A turn with pictures takes its place directly, as before. It has the seat, so it would go first anyway.

**When the gate itself breaks,** the queue goes on as it did before the gate: only the places count, and one line says so. A damaged note counts as none. A builder is only put off when the time of its first question could be written down. Without a figure for the load, only the places count. If not even a place can be taken, such as in a folder that can't be written, the test runs without one. Better one too many than none ever again.

**The record,** `answers.jsonl` beside the places, has the time, the workspace's name, builder or review, the load, the answer, how long it waited, and how the run ended. No commands, paths or secrets. It's kept while the gate is off too. `scripts/room_report.py` compares both sides. It counts only what began while the gate was really off or on, takes all steps of a full check as one run, and shows rates and the hours with data. Before the gate, the builders' smaller tests didn't go through the queue, so for them the sides aren't about the same tests. The full checks have their own record from before, so no day of waiting is needed.

**Off until the owner says so.** Merging changes nothing for the crew, here or elsewhere. The bots' new rules count only while the file `~/.crewcontrol/heavy/room-on` exists, and say so themselves. Without that condition, every small test would have shared the places with the full checks from the merge on, with nobody going first. `room.py on` and `off` take effect with the next test. A file in the folder of the queue is the switch, so when the folder is lost, it's off.

What it doesn't do: a test that a bot starts directly, against its instructions, isn't stopped (I-057). The load of the agents themselves counts, but nothing here lowers it. In WSL the load says nothing about Windows (D-094).

Rejected:
- **A bot that decides,** or asking the Project Manager. Each answer would take time and cost part of the plan.
- **A list of what is tiny,** by tool or folder. The same command can take 3 seconds in one app and 3 minutes in another.
- **Stopping a "tiny" test after 10 seconds.** That throws away work and looks like a failure.
- **Letting every builder wait, as before.** The owner wants them to go on coding.
- **Pausing runs that are going on** when a review comes. Their own time limits would then fail them.

Not proven yet: all of it in real use, whether bots keep coding after "not now", and whether 30 and 15 minutes are right (T24).

Affects: `scripts/room.py`, `scripts/room_report.py`, `scripts/heavy_run.py`, `takeover/local_checks.py`, `xcode_turn/seat.py`, `turn.py`, `short_test.py`, `worker.md`, `judge.md`, the Project Manager's and the Builder's soul, `bots/release/set-up.md`, `takeover/crew.md`, `components/browser/rules.md`, AGENTS.md, runbook.md, policy.md, design.md, design.html. Extends D-027, D-077, D-092 and D-095.

### D-101 · Codex codes tickets that need no Xcode
Extended by D-102 · accepted · 2026-12-27 · owner

An app can opt into the [Codex coding rules](codex.md). The latest Architect mark on this ticket must say no. Anything else stays on the profile's Claude worker. A change of provider means a fresh worker, including on a fix. Claude plans and checks the work. Every start checks its own plan and both kinds of worker count against the same limits. The ledger records each provider and crew view shows them together.

Why. The owner wants to use the OpenAI plan for coding that can run beside screen work. A guess from a title or a missing mark would let an unproven ticket through. Reaching a cap never changes provider. The crew's planned tool hook cannot stop a Codex command, so the worker checks its mark, fence and plan again and hands over local commits. Only the Claude Builder publishes through a checked HTTPS destination. The starter blocks common GitHub credentials. Other credentials and services remain a gap. The Mac's door recognises a separate denial in the Codex fence and serves it only tests without the seat.

Orca 1.4.324 uses a dedicated process for new chats with a custom command. Existing sessions can reattach. Keep the starter and quiet restart of D-083 and verify both kinds of chat. The lock and its check for shared processes stay on. A real rollout remains to be tried.

Affects the profile, policy, snapshot, Builder, Architect, worker rules, ledger, crew view and Xcode fence and queue. From I-058. Extends D-083, D-087 and D-091. Changes D-011 only for apps that opt in.

### D-102 · Independent Codex reviews at the Claude limit
Accepted · 2026-12-27 · owner

With D-101 an app may opt into [Codex review at the Claude limit](codex.md). The first start fixes the provider for the round. Only an up-to-date reading at the limit allows a new Codex round. Every reader and judge starts fresh on a different model from the writers. The Claude Builder may publish a Codex handoff at the limit with a fresh reading, since this starts no worker. The Claude Reviewer handles GitHub and the queued full check. The judge alone decides. Claude checks whole features, mixed work and anything that might need the seat.

Why. The owner wants reviews to continue when Claude reaches its plan limit. Switching providers between readers could split a review. Guessing from missing readings or using the writer's own model would weaken the checks.

From I-059. Extends D-101. Affects the policy, Reviewer, ledger and crew view. Merge rules stay the same.

Extended by D-115 · accepted · 2027-01-01 · owner

### D-103 · A correction uses the ticket's existing place
Accepted · 2026-12-28 · owner

A ticket with one confirmed open pull request or its own counted running builder may continue even when the crew is over either limit. Builders with open pull requests already sit outside the builder count. A new ordinary ticket waits at either limit. The emergency exception in D-053 stays as it was, and a quick fix can continue in its extra place.

For a builder, the ticket's latest recorded dispatch must still be running in the counted workspace. A dispatch recorded for two tickets proves neither. Branch and workspace names cannot give or take away a builder's place. Count the builder and an open pull request just once when both belong to the same ticket.

For an open pull request, the ledger must link its number to exactly one ticket. Only before a number is recorded may the exact branch from the ticket's latest start prove ownership. Conflicting links and forks prove nothing. The title and description have no say, even when they mention another ticket. Unknown counts give no new exemption.

Why. An emergency quick fix can put the crew over capacity. A correction adds no open work and lets the crew finish a ticket to free up a place.

From I-060. Affects the snapshot and the policy for starting build workers.

### D-104 · Crew view shows what each robot runs on
Accepted · 2026-12-28 · owner

The mark of Claude or ChatGPT is the robot's shoulder. Its own tool gets better with the level: plain on low, better on medium, the best on high. On high a Builder swings a rocket hammer, and Release has a giant flag. Pointing at a robot says it in words.

- **A ticket's Builder and Reviewer go by the ticket's level** (D-091), because that picks their model too. "Stuck" looks like high. The Builder shows the level its worker was started with, also when the ticket has moved up since.
- **The other bots go by their effort.** Everything above medium counts as high.
- **Single tickets can move to Codex** (D-101, D-102). The mark follows what the ledger says who builds or checks that ticket. Before the start it shows what the settings would pick.
- It comes from the app's settings and the ledger, not from the running chat. After a change of the settings, work that is still going on shows the new model.

Why: the level decides quality and cost, and nothing on the page showed it.

Rejected: a glow, stripes, rings, words, capes and other extras on every robot. They looked stuck on, or drew more attention than the work.

Affects: `crew_view/`, its README, design.md, design.html. Extends D-060, D-091, D-101 and D-102.

### D-105 · The easy team first, and one team up from round 3
Accepted · 2026-12-29 · owner

An app can choose this with `step_up = true` under `[models]`. The round then picks the coding worker, whatever the ticket's level: `low` in rounds 1 and 2, `medium` in round 3, `high` in round 4 and `stuck` in round 5. Each new team starts with a fresh worker. Only when round 5 fails does the owner get a Blocked card. Without the setting nothing changes.

- **The Architect still looks once, after round 2,** and can split, drop, accept or change the approach. Rounds 3 and 4 don't go back there. A `BLOCK` does, at once, also after an earlier call.
- **After a call the ticket goes on at round 3,** also when the call came in round 1, for a `BLOCK` or for failed checks. If it was further already, it goes on at the next round. Work the Architect accepted and that fails again has used a round.
- **The review isn't lighter.** The judge and the readers follow the ticket's own level as before, and "stuck" after the Architect's call. Every new version after the call gets all the readers of that level, as in today's round 3.
- **Failed checks** don't change the team. After the call three more are allowed instead of one, so that they don't end the ladder early.
- **Quick fixes too.** They start with the easy team like everything else. Their review stays high.
- **Set-up tickets** have the same five rounds, but the Release bot makes them all itself.
- **With Codex coding on** (D-101) the Codex worker of the same step does the work. High and stuck are the same Codex model, so round 5 is only a fresh worker there.
- **Every step has to be a step.** A profile where two neighbouring levels have the same `builder_worker` is refused while this is on.

**Switching it on or off in the middle.** The count comes from the ledger, so no ticket loses it. A running worker finishes what it is on, and the next start follows the new rule. A ticket in round 2 that needs a new worker gets the easy one. One in round 3 after the Architect's call goes on to rounds 4 and 5 if it fails, where it would have gone to the owner. A Blocked card that is already out keeps waiting for its answer. Before switching off, let tickets in rounds 4 and 5 finish. The old rule has no such rounds, so a ticket still in one needs the owner at once: the roll call asks for a Blocked card even while its worker is busy with the fix, and the policy can refuse a restart of that worker.

Why: the owner wants the cheapest team to try everything, and to pay for a stronger one only where that fails. The price is more rounds on hard tickets. Watch how many tickets pass in rounds 1 and 2, and what each merged ticket costs.

Rejected: a lighter review for work of the easy team, because a cheap worker needs a strong check; calling the Architect after every round, because the approach was looked at once; and overriding the workers of `medium` and `high` in the profile, because then no team ever steps up.

Affects: `crewcontrol.py`, `scripts/ledger.py`, `scripts/snapshot.py`, `scripts/roll_call.py`, crew view, `examples/profile.toml`, the Architect's, Builder's, Reviewer's, Project Manager's and Release bot's instructions, the verdict template, design.md, design.html, codex.md, crew.md, policy.md, snapshot.md. Extends D-026, D-054 and D-091 for apps that choose it.

### D-106 · Every bot keeps its own chat small
Accepted · 2026-12-29 · owner

Every bot's chat is shortened automatically at about 145,000 tokens, not only the four with one chat. And less goes in.

- **The limit for all eight.** `autoCompactWindow` = 180,000, as in D-076, now also for the Product Owner, Designer, Architect and Reviewer.
- **Long output stays out.** `bashOutputMaxChars` = 12,000 in each bot's settings. Claude Code saves longer output of a command in a file, and the chat gets the first lines and the path. Nothing is lost. The usual limit is 30,000.
- **Helpers read.** When an answer takes reading several files, a long log or a long history, the bot gives the question to a helper with a chat of its own, which only reads and answers in a few lines. What a bot decides on, it still reads itself: procedures, crew state, ledger, verdicts, the owner's words.
- **What a summary keeps** is in every soul: the job and its next step, IDs and commits, what it waits for, every "not yet", and what the owner said that isn't written down.

`./setup --yes` installs it, and keeps a lower number somebody chose. The coding workers have no such limits: they run in the app's folders.

Why: measured on the owner's Mac, 25 to 29 December. The four bots without a limit reached 292,000 to 368,000 tokens, and the owner shortened chats by hand, 21 times in the Product Owner's alone. The four with a limit stayed near 147,000. Between 52% and 78% of all command output came in pieces over 8,000 characters. No bot had used a helper to read, only for web pages and one question about Claude Code.

This replaces a point of D-076, which left out the Architect and the Reviewer because their chats hold one job and need the room. In practice an Architect's chat went through up to 15 shortenings anyway, each at a far higher level.

Rejected: a lower limit, because a chat that was just shortened already holds 60,000 to 80,000, so it would shorten all the time; bots shortening their own chat at a good moment, because neither Claude Code nor Orca 1.4.324 has a way for a bot to start it; Claude Code's own shortening of idle chats, because it is meant for its own apps and didn't happen in the Product Owner's chat; and a new chat now and then for the four coordinators, because two chats could do the same work (D-075).

Not proven yet: how much the helpers save, since each one uses some of the plan itself; and that a review or a plan shortened halfway goes on without a gap (T17). Look at both after a few days.

Affects: `scripts/install_bots.py`, every soul, design.md The crews, crew.md, runbook. From I-062. Extends D-075 and D-076.

### D-107 · An approved part frees the staging place while the next part is built
Accepted · 2026-12-29 · owner

Once the owner has said yes to a part (milestone) of a feature, `next_milestone` no longer takes the place on staging back. The next finished feature can go there while the following part is built.

- **Only as far as the 👍 frees the place** (D-064): in an app without a production copy, or while releases are paused. In an app that is online, the place is free once the release has merged into `main`, as before.
- **The old 👍 counts for nothing else.** The next part takes the place again as soon as it's `staged`, and needs its own final OK. A release still needs that OK too.
- **What the owner reopened or cancelled, and what was undone or broke staging, holds the place once `next_milestone` is recorded,** whichever came first. A later OK doesn't free it then, because it may be a late answer about the old work. Only new work on staging, with its own OK, does. Until `next_milestone`, a 👍 frees the place as before.

The rule is worked out from the ledger as it is, so nothing has to be recorded again.

Why: an app that wasn't online yet got stuck. The approved part counted as waiting for a 👍 until the feature's next part was approved, and that part needed a feature that was waiting for the place.

Rejected: leaving the final OK standing after `next_milestone`, because a release would then go by an old 👍. Recording `next_milestone` later, because the next part would be planned later for no reason.

Limit: if the app goes online between two parts, its first release waits until the next part is approved too, as before.

Affects: `crewcontrol.py`, `scripts/snapshot.py`, `scripts/roll_call.py`, Project Manager soul, design.md Branches, environments and releases, design.html, policy.md, snapshot.md. Refines D-052 and D-064.

### D-108 · Readers drawn at random run on OpenAI's matching model
Accepted · 2026-12-29 · owner

For every review round, a number of its readers are drawn at random and run on the OpenAI model that matches what Claude would use. An app chooses this with `random_codex_readers` under `[models]`. The owner's number is two. Off by default, and then nothing changes. The rules and the table of models are in [codex.md](codex.md#readers-drawn-at-random-d-108).

- **A script draws, once a round,** among the readers that really start, and the ledger keeps it. An AI that picks isn't chance, and a second draw could be a second try. So another round number draws only after a verdict or the Architect's call.
- **`check` goes by the record.** Without one for the version under review, no reader starts, and nor does one that the record doesn't list.
- **Independence comes first.** Code that Codex wrote is never read by Codex because of the draw.
- **The judge stays on the model the profile gives it,** checks every finding as before, and reads a subject itself when its reader is refused.

Why: the owner wants two of the small checks on the equivalent OpenAI model, chosen at random for every review. Another company's model has other blind spots, and with the reader changing each time, both can be compared on every subject.

Rejected: a fixed pair in the profile, because the owner asked for a new draw every time. Drawing by a formula from the pull request's number, because it could be worked out beforehand. Loosening the fence so that a Codex reader can open GitHub. In the first real reviews with readers behind it `gh` was refused, and what they missed was the pull request's description, which the Reviewer can put in the brief.

Crew view keeps showing the readers, without which of them run on Codex.

Watch: whether Codex's readers find what Claude's miss, and how many of their blockers the judge rejects. Two readers of every review now use the Codex plan.

Affects: `crewcontrol.py`, `scripts/ledger.py`, `scripts/snapshot.py`, `examples/profile.toml`, the Reviewer's instructions, `bots/reviewer/readers.md`, codex.md, design.md, design.html, crew.md, policy.md, snapshot.md. Extends D-073, D-086 and D-087.

### D-110 · Failed versions are counted in large pull requests too, and only a pull request's own
Accepted · 2026-12-29 · lead agent

A pull request with more than 100 commits had an unknown number of failed versions for good, so nothing could start on its ticket. Now all its commits are read, page by page. The limits stay as they are.

- **Reading up to 100 commits takes no extra request.** Beyond that it's one for every further 100.
- **Unknown beats too low.** The count is unknown when a page can't be read, the pull request changed meanwhile, commits are missing, or a commit has more checks than were read and none that failed. GitHub lists at most 250 commits and doesn't say that it stopped. Only its total shows it, so beyond 250 the count stays unknown (changed by D-114).
- **A version of another pull request doesn't count here,** whatever the size. GitHub's list also holds what other branches brought in by a merge, and a check belongs to a commit, not to a pull request. A failed commit is left out only if it's off the branch's own line (first parents) and GitHub's list of pushes shows that it was never the newest of this branch. That list has to be whole, back to before the pull request was opened. Otherwise the count is unknown. It's one more request for every 100 pushes, made only when a commit off that line failed or has unread checks.
- **What this no longer counts:** a failed version of the same ticket on another branch, once that branch is merged in, if that branch has no pull request that is read (open, or among the 50 closed ones changed last). Before, it counted here from the merge on.

Why: bringing two large branches together makes such a pull request, and each of its merged tickets may have failed once on its own. Smaller ones counted such failures as their own attempts.

Rejected: first parents alone, because pulling the same branch from another computer puts its own versions on the merged side. GitHub's list of pull requests for a commit, because it names every one that holds the commit, not the one whose version it was.

Affects: `scripts/snapshot.py`, snapshot.md. Refines D-036.

### D-111 · The app is tried only in a simulator that is certain
Accepted · 2026-12-31 · owner

`try <turn> run` with `iphone` or `ipad`, in any case, opens the simulator that the app's settings name under `[simulators]`. A simulator's exact name works when only one available simulator has it, and an identifier works as before. Otherwise it's refused, with what can be used, and nothing is opened.

Why: the word went to Apple's service as it was typed. It then opened an iPhone of its own choice, and refused a model's name that more than one simulator has.

Rejected: taking the model from the settings' `[devices]`, because several simulators can stand for one model.

Affects: `xcode_turn/turn.py`. Extends D-081.

### D-112 · Clearer rules for waiting, cards, tickets and reviews
Accepted · 2026-12-31 · owner

- A worker asks with `orca orchestration ask`, ends its turn and is woken by the answer, also when parked. A stop alert for a worker with an open question means it is waiting.
- A Blocked card says what waits, what the owner loses by leaving it, and why the team can't settle it. It still names no day on which the team goes ahead.
- Habits become rules in the files: no clean-up in the same command as real work; one short command per reader, with its brief in a file of its own under `.crewcontrol/briefs/`; no `simctl` under the Xcode lock, where a try in a turn gives the picture of the running app.
- A ticket lists what happens on failure, restart and a change of signed-in person or shared group, and the worker checks that change before review.
- The judge reports the minutes spent on its own tries, in the queue and on the full check.

Why: `ask` returns at once from a worker, so "then wait" was wrong. The rest was left to memory or missing.

Affects: the Builder's and Reviewer's instructions, `bots/shared/worker.md`, `judge.md`, `readers.md`, `tickets.md`, the rules of `apple`, `one-xcode` and `screens-first`, `bots/shared/screens-first.md`, the Blocked card template, design.md.

### D-113 · The roll call reports a free builder place
Accepted · 2027-01-01 · owner

- A ticket that waits its turn is reported to the Project Manager as stuck once it could have started for `stall_minutes`: its plan's "Depends on" names nothing, or only merged tickets whose work is in the code it starts from, the computer isn't too busy, the crew works, it isn't held or with the owner, and the policy allows the start within `max_builders` and `max_open_prs`.
- The screen rules count: a screen ticket only while no other is open, and one place kept for a screen ticket that has to start. Where the ledger has marks, an unmarked ticket isn't reported.
- Another idea's work counts once it reached staging before this idea's branch began, and wasn't dropped, cancelled or undone.
- Anything unknown, such as a "Depends on" cell with other words, means no report. The ticket keeps its old wait text.

Why: one busy ticket made every other one wait its turn, so places stood empty for hours.

Rejected: a dependency field in the ledger, because the plans already say it. Reporting a second screen ticket, because the mark's words don't say for sure that the screen is a different one. The staging slot needs no check: it holds up merges, not starts.

Affects: `scripts/roll_call.py`, `scripts/snapshot.py` (which now reads the plan's ticket table for crew view too), the Project Manager's roll-call file, design.md.

### D-114 · Failed versions are counted beyond 250 commits too
Accepted · 2027-01-01 · owner

Merging the newest `develop` into a feature branch can make a pull request of more than 250 commits. GitHub doesn't list them all, so its failed versions stayed unknown and nothing could start on its ticket (D-110). Now they are counted without that list. The limits, and what counts as an attempt, stay as they are.

- **Its own versions are looked up by name:** every version pushed to its branch, and the branch's own line (first parents) back to the branch it goes into. So a failed commit in the middle of one push still counts when it's on that line.
- **The same commits stay out as in a smaller one:** what a merge brought in and was never pushed here, what the target branch already has, and what a force-push replaced. GitHub compares each failed version with both branches to tell.
- **Still unknown when it can't be told:** the list of pushes isn't whole or the branch was renamed, an answer is missing, checks went unread, the head changed meanwhile, a version older than the newest 100 commits failed and the branch of a closed pull request has moved on or is gone, or the own line is too long to follow (ten rounds of up to 100 commits).
- **Few requests:** usually two more, one for the pushes and one for the end of the line. Another for every 50 pushed versions, every further stretch of the line and every 50 failed versions that aren't among the newest 100 commits.
- **Up to 250 commits nothing changes.**

Why: the merge is ordinary work, and it stopped the ticket for good.

Rejected: reading the whole list through GitHub's comparison of two branches, because that is a request for every 100 commits at each reading, nearly all of them other people's. Going by the pushes alone, because a failed version of a branch this one was built on would then count below 250 commits and not above.

Affects: `scripts/snapshot.py`, snapshot.md. Extends D-110.

### D-115 · Codex does the small checks on what it coded, and Claude keeps the last word
Accepted · 2027-01-01 · owner

An app can choose this with `codex_readers_for_codex = true` under `[models]`, beside D-101. All readers of a ticket that Codex coded then run on Codex, below Claude's limit too. The judge stays on Claude. Off by default, and then nothing changes. The rules and the models are in [codex.md](codex.md#codex-reads-what-it-coded-d-115).

- **Never a model that wrote it.** A reader gets the match of D-108. If that model wrote some of the ticket, it gets the independent model of D-102. Same company, but never the writer checking itself.
- **Readers and judge differ on purpose.** D-102 keeps them on one provider so that a restart can't split a review by accident. Here the split is chosen once, recorded in `review_started` as `reader_provider`, and kept for the round. `provider` stays the judge's, so the verdict, its posting and the merge work as for any review by Claude.
- **Only what Codex coded alone.** Whole features, mixed work and tickets that may need Xcode keep Claude's readers: the owner chose this for the pieces OpenAI built, and the whole feature gets a look from the other company.
- **At Claude's limit D-102 decides as before.** Without D-102 the round doesn't start, because nobody could judge.
- **At Codex's limit a new round has Claude's readers,** as without the setting. Otherwise one judge would have to read every subject alone. During a round the judge reads what is refused, as in D-108.
- **Within a round the readers change company in one case only:** a new version that Claude wrote some of, or that may need Xcode. Claude reads it, as it reads all mixed work, and the rest of that round.
- **A missing or late reading refuses the start,** because a guess could go past a limit.

Why: reviews of what Codex coded ran on Claude alone, so they used up one plan while the other had room. The owner accepts that the small checks may miss a bit more, as long as Claude gives the verdict.

Rejected: the judge on Codex too, because then nobody outside the company would check the code. The matching model in every case, because at low and medium it is the one that wrote the code. Deciding for each reader by the setting of the moment, because a restart could then change the company halfway.

Watch: how many problems the judge or the whole feature's review finds that the readers should have caught, compared with tickets read by Claude.

Affects: `crewcontrol.py`, `scripts/ledger.py`, `scripts/snapshot.py`, `examples/profile.toml`, the Reviewer's instructions, codex.md, design.md, design.html, crew.md, policy.md, snapshot.md. Extends D-101, D-102 and D-108.

## Phase 0 test results

| Test | Question | Result | Date |
|---|---|---|---|
| T1 | Does a bot's own `@Member` line in a group room wake that member? | Not run | |
| T2 | Does a `bot:<name>` label added by another bot wake that bot? | No, according to `trigger-options` on 1.4.316: your own labels start nothing. Not tried live. | 2026-12-23 |
| T3 | Does `orca orchestration approve` exist on the installed version? | Yes, on 1.4.316, when you let coordinators approve workers' permission prompts. Not tried. (Missing on 1.4.312.) | 2026-12-23 |
| T4 | Can the Reviewer run the app and take screenshots for each project type? | Not run | |
| T5 | Which GitHub event fires when a scheduled workflow fails, and does it wake a bot for runs we caused? | Not run | |
| T6 | Does an Orca webhook automation wake the Monitor from an error-tracker alert? | Not run | |
| T7 | Does a direct handoff message from one bot wake another? | Yes. The Designer messaged the Architect, which woke and answered. Each side first waited for the owner's permission. With D-031 in place a repeat ran both ways with no permission pause reported. | 2026-12-23 |
| T8 | Does a re-review request start a new Reviewer chat for the new version? | Yes. On a practice pull request with a planted mistake, the Reviewer said `FIX`, the Builder's worker fixed it, the Builder asked for a re-review, and a new Reviewer chat passed the new version. It took under five minutes, with nobody relaying. Not covered: the 30-minute sweep automation, the GitHub event rules and a merge. | 2026-12-23 |
| T9 | Does a card a bot sends in its own chat show in Needs you, and does your answer wake it? | Partly. The answer wakes the bot: the owner pressed 👍 on the Project Manager's card and it was recorded within seconds. The owner saw the cards in the bots' chats; whether they also show in the Needs you list isn't confirmed. | 2026-12-24 |
| T10 | Can the crew merge a reviewed change by its own rules? | Yes. The policy refused the practice change because other work had landed since its test. The Project Manager asked for a retest by itself, the Reviewer passed it, and it merged about a minute after the start. The Builder cleaned up. Not covered: a staging copy, the acceptance pack, G3 and a release. | 2026-12-23 |
| T11 | Can a change go from the owner's request to merged with only their 👍? | Yes, on the second try. A small feature (choosing a currency) went from request to a finished, checked version in 18 minutes of work after the plan's 👍, with nobody relaying. The Reviewer found a real fault outside the ticket (a 12.5% tip failed), and the Architect, Builder and Reviewer fixed it before the owner was asked. Every review started from a request. The first try stalled on the first review (D-038). Not covered: a staging copy, Release, Monitor, and a change that fails review twice. | 2026-12-24 |
| T12 | Can the owner run two ideas at once through the Product Owner, one chat each? | Not run | |
| T13 | If the power goes in the middle of a build, does the work carry on by itself once the computer is back, with one worker per ticket? | Not run | |
| T14 | Do wrap up, stop now and start up work, with nothing lost and nothing done twice? | Not run | |
| T15 | Does a bug go from the owner's words to staging without a design approval? | Not run | |
| T16 | Does cancelling an idea in the middle of a build stop its workers and close its open changes, with nothing deleted? | Not run | |
| T17 | When a coordinator's chat fills up, does the bot keep its instructions and carry on from the record, with nothing done twice? | Not run | |
| T18 | With two ideas being planned at once, does each message reach the right Architect chat? | Not run | |
| T19 | With several builders at once, does each version get one full check, do app builds stay in the queue, and does the load stay below the limit? | Partly. On the first day a review ran two simulators in one run, and the load reached about 1,000. Corrected in D-079, not tried again yet. | 2026-12-25 |
| T20 | With sides, how long does a ticket's check take, and how often does the whole feature fail on a side its tickets didn't run? | Not run | |
| T21 | When work has to wait on purpose, does the bot record a hold, end it, and have the work carried on? | Not run | |
| T22 | Does the live Product Owner offer a fitting part, guide the owner through it, and does a website get early pictures with `browser` and `screens-first`? | Not run | |
| T23 | Does the crew work on a real Windows PC, from set-up to a merged feature, also after an idle stop and a restart? | Not run. Tested on Linux only. | |
| T24 | With the gate for tests on, do builders keep coding after "not now" and still test before they hand over, do reviews wait less, and are fewer tests repeated? | Not run | |

## Reviews before the first live run

Three independent reviews of D-044 to D-050, on paper and in simulation. No live bot took part. What they found led to the changes in D-044, D-045, D-048 and D-050 to D-054.

| Review | Question | Result | Date |
|---|---|---|---|
| Walk-through | Does every flow work from start to finish if each bot follows its instructions? | Partly. Bugs, wrapping up, power cuts and cancelling mostly held together. A new app couldn't get live, and 14 problems were found. Main changes: set-up steps are tracked, an undo leads to a fix, "undo the last release" reaches someone, the next milestone is started, "stop now" reaches the Reviewer, and quick fixes don't wait. | 2026-12-24 |
| Shutdown | If everything stops at any step, is the right bot told the right thing? | Yes for a normal run: seven kinds of work, cut off at 251 points. No where flows overlap: 10 problems. Main changes: an undo touches only its own release, a cancelled feature can't go live, milestones and set-up steps are understood, a short outage starts the first look again, and waiting for you no longer causes nagging. | 2026-12-24 |
| Code | Do the scripts and the policy do what these decisions say? | Not always: 9 problems. Main changes: a cancelled piece can't be merged, a pull request's title can't get it past the staging rules, a damaged "stop" no longer reads as "working", `publish` can't put secrets online, and an old copy of a design can't replace a newer one. | 2026-12-24 |

The same three reviewers then checked the fixes. All 33 problems were fixed, apart from small remainders in three. They found 17 rarer ones, one of them twice, mostly undos, quick fixes and new apps meeting each other, and those are fixed too. In the shutdown simulation, 4,354 cases across 13 kinds of work told one bot, with the right step.

**Still not tested live:** T13 to T16, a real power cut, how Orca really continues chats after a restart, real updates to Linear, and putting a real new project online with `publish`.
