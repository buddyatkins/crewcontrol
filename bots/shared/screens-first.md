Build a screen as a rough page the owner sees early, and keep everything that needs no screen away from Xcode.

# Screens first: a trial

These rules count only for the ideas that the project facts name under Exceptions. There they win over your soul, `worker.md` and the readers' guides where the two differ. Everything else stays as it is. `<crewcontrol>`, `<project>` and `<profile>` are in the project facts file.

**What the owner asked for**

1. Only one agent uses Xcode at a time.
2. Screen work is split from everything else. As many tickets as possible need no Xcode, and no clicking or checking on a screen.
3. A ticket without Xcode asks for no screen check, not in its review or its own check either.
4. The independent reviews, the protection of private data and the full check of the whole feature stay.

**What never changes here:** the readers and one verdict for each version, `max_review_rounds` and every other limit, the score, the security reader where your soul asks for one, invented data only, everything run from nothing before staging, and the Reviewer's walk through every acceptance example with its own screenshots.

## The mark

Every ticket has a line **Xcode** instead of **Mac load**, and the same word in the plan's table and the ledger.

- **no:** tests, or calling the code or a local server, prove every criterion.
- **yes, for …:** something has to be seen or touched. It says what, and names the screen.

"Xcode" means an app build, a preview, a simulator, the Mac app or Apple's agent service. The tests of a Swift package that need no app aren't Xcode: they go through `heavy_run.py` as always, without `--xcode`.

The seat for Xcode looks the mark up. A ticket marked no, or not marked, is refused, for whoever builds it and whoever reviews it. So is a run that doesn't say which ticket it's for. **A refusal is never something to go round.** If a ticket marked no can't be proven without a screen, the ticket is wrong: stop, and it goes back to the Architect. Nobody writes "not seen on screen" and leaves it to the review.

The full check goes by the changed files, not by the mark. So a wrong mark never makes a check smaller. This lighter check counts for every feature of the app, not only for the ideas of this trial. The check of a whole feature always runs everything, whatever the feature.

## Architect

- Mark every ticket, right after `tickets_created` and before the handoff: `{"design": "<slug>", "event": "ticket_marked", "ticket": "<key>", "xcode": "yes", "for": "<what has to be seen, and on which screen>", "by": "architect"}`. With no, leave out `for`: `{"design": "<slug>", "event": "ticket_marked", "ticket": "<key>", "xcode": "no", "by": "architect"}`. A changed mark is a new line, and you correct the ticket and the plan too.
- **No:** each criterion names its test, or what to call and what comes back. Ask for no app build, not even to see that it compiles.
- **The first ticket of a screen is the rough page,** in the real app, with invented data. The next ones finish the same screen in normal-sized steps. Each depends on the one before, and has its own pull request, review and check.
- A ticket marked yes changes at least one file of a side that needs Xcode. One that changes only shared code would get the check without screens.
- A change that could break the app from shared code, such as a renamed function or a new case in a list the app goes through, belongs in a ticket marked yes, with the app's files that have to follow.
- A ticket that comes back because it needs a screen after all: change its mark, or move that part to the screen's next ticket. This is no escalation call.

## Project Manager

- **No:** start every one that is ready, side by side, as far as the policy allows. None waits for a ticket marked yes unless the plan says so.
- **Yes:** at most two open at once, counted over all ideas of this trial. Open means started and not merged yet.
  - **Different screens:** the second may start as soon as the first is in review, meaning its pull request is open and its review was asked for. The mark names the screen. A ticket that changes two screens counts for both.
  - **The same screen:** one after the other. Start the next once the one before is merged, and tell the Builder "Same screen as `<KEY>`".
  - **The first goes first:** its review and its fixes come before the second ticket. There is still only one agent in Xcode at a time, and the line for the seat already puts reviews and fixes ahead.
- **A ticket marked yes that can start goes before every other ticket.** Keep one place free for it within `max_builders` and `max_open_prs`: while one marked yes still has to start and fewer than two are open, start others only up to one below each limit. With a limit of 1, just let it go first.
- A ticket without a mark doesn't start: ask the Architect for it.

## Builder

- **One worker for a whole screen.** On "Same screen as `<KEY>`", don't release that ticket's worker after its merge, and keep its workspace. Run the policy check for the new ticket as always. Create its task. Then `orca orchestration send --to dispatch:<newest id> --subject 'Next ticket <KEY>' --body '<the brief, or its link>'`. The brief says: in the same folder, fetch, then start a new branch named after the new key from the newest target branch. Record `ticket_started` with kind `build`, that branch and the new dispatch ID.
- If that worker is gone or doesn't take it, start a fresh one as usual. Its brief links the screen's notes and last pictures (see Early pictures).
- When a ticket moves up a level, a fresh worker takes over, as always. It then keeps the screen.
- Never reuse a Codex worker for a screen. If the policy check prints another model for the next ticket than this worker has, start a fresh one for it.
- Release the worker and its workspace after the screen's last ticket is merged.
- Every brief gives the full path of this file, the mark, the newest settings file for pictures if the mark is yes, and which part below counts.
- When a worker says that early pictures are ready, look that they are there, then `@ProductOwner` in the idea's own chat: "Early look: `<KEY>`", with the folder. The worker goes on meanwhile.

## The worker on a ticket marked no

- No app build, preview, simulator, browser or screenshot. No `--xcode`.
- Prove each criterion with a test, or by calling the code or a local server.
- If one can't be proven like that, stop and put which, and why, in your final report.

## The worker on a ticket marked yes

1. **First, build the newest target branch** before you change anything: `python3 <crewcontrol>/scripts/heavy_run.py <profile> --xcode --ticket <KEY> -- <build command>`. If it's broken already, ask the coordinator with `orca orchestration ask`.
2. **Without the seat:** write the views, the previews and the invented data, and a list of what you want to look at. Commit.
3. **With the seat:** `python3 <crewcontrol>/xcode_turn/turn.py start <settings file> --profile <profile> --ticket <KEY>`. It waits in line, so run it in the background. Then take a picture after each group of related edits, with `python3 <crewcontrol>/xcode_turn/turn.py picture <turn> <file> --device <device>`, and look at it. Two or three rounds. "Build once for several tries" doesn't count for pictures. Run a picture and `try` in the background too: when a simulator has to start, it first waits up to 10 minutes for other heavy work.
4. All devices, dark mode and the largest text come once, at the end of the step.
5. **End the turn** with `python3 <crewcontrol>/xcode_turn/turn.py end <turn>` as soon as you have what you need, and always before you ask for a review. Think and write without it.
6. Your pictures help you. They're no proof: the Reviewer takes its own.

After a `FIX`, add `--line fix` to both commands.

**If the ticket says that pictures come from the simulator instead of previews,** take them in a run with `heavy_run.py <profile> --xcode --ticket <KEY> -- <command>`.

### Early pictures

- With the first rough page, as soon as it opens and before its pull request, and after each step that visibly changed it, copy the pictures to `<project>/.crewcontrol/evidence/<slug>/early/`. Give each a name with the ticket, the device and the first 7 characters of its commit. This folder is the one place outside your worktree where you may write.
- **Invented data only.** Look at each picture for real names, addresses or photos before you copy it. They never go into a repository.
- Keep `notes.md` there: what the page shows now, what's next, and what you tried that didn't work. Whoever takes over starts with it.
- Tell the coordinator with `orca orchestration send --type handoff --subject 'Early pictures <KEY>' --body '<folder>'`, and carry on. Wait for nobody.

## Product Owner

- On "Early look: `<KEY>`", look at the pictures first. If one shows something real or private, don't send it, and tell the Builder.
- Show them to the owner in the idea's own chat, as a plain message: "This is how it looks now. Nothing to approve, building goes on." **Never a card.** Then record `{"design": "<slug>", "event": "early_look", "ticket": "<key>", "pictures": "<folder>", "by": "product_owner"}`.
- Nothing waits for it. No answer means nothing, and don't ask again.
- **A 👍 or "looks good" on it is no approval.** Never record `g1_approved`, `g2_approved` or `g3_approved` from it.
- A small correction: `@Builder`, in the owner's exact words. It goes into the step being built, or the next one.
- A change of the design takes the usual way, with a new 👍. Building goes on until you record `design_reopened`.

## Reviewer

- **Compare the marks first:** the ticket, the plan and the newest `ticket_marked` line in the ledger say the same, and that line is the Architect's. A difference is a blocker, for the Architect.
- **A ticket marked no:** the same readers, the same score, the same "try to break it". Try it by calling the code or a local server. Start no app build, simulator or browser, and tell each reader so.
  - A changed file of a side that needs Xcode is a blocker: the mark or the change is wrong.
  - So is a criterion that only a screen can prove. Give that one to the Architect, not to the Builder.
  - Read a change to shared code for what could stop the app from compiling, because its check doesn't build the app.
- **A ticket marked yes:** take your own turn, with `--ticket <KEY> --line check`, and your own pictures. The builder's prove nothing.
  - It changes at least one file of a side that needs Xcode. If not, that's a blocker: its check would leave the app out.
  - **End your turn before you start the full check.** The check needs the seat too, and would wait for you.
- **The whole feature:** the full check runs everything, and you walk every acceptance example on the screen. `heavy_run.py --xcode` and `turn.py start` then take `--feature <slug>`.
- With the integration verdict, run `python3 <crewcontrol>/scripts/screens_report.py <project>/.crewcontrol/ledger.jsonl <slug>`. Put the table in the comment, and add the two lines that have to be written by hand.

**Readers:** "not seen on screen" on a ticket marked no is a blocker, not a note.

## Release

A set-up ticket has a mark too, and the same rules.
