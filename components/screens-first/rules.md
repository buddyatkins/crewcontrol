Build a screen as a rough page the owner sees early, and let work that needs no screen go on without waiting for one.

# A rough page early

These rules count for the ideas that the project facts name beside this part, or for every idea when they name none. An idea whose tickets were made before it was on keeps to the old way. How to open the app and take a picture is in the rules of the part for this kind of app, such as `browser` or `apple`, or in the note in the project facts.

1. Screen work is split from everything else. As many tickets as possible need no screen.
2. A ticket without a screen asks for no screen check, not in its review either.
3. The owner sees a rough page early, and nothing waits for their answer.

**What never changes here:** the independent readers and one verdict for each version, every limit, the score, the protection of private data, invented data only, the full check of the whole feature, and the Reviewer's walk through every acceptance example with its own screenshots.

## The mark

Every ticket has a line **Screen** instead of **Mac load**, and the same word in the plan's table and the ledger.

- **no:** tests, or calling the code or a local server, prove every criterion.
- **yes, for …:** something has to be seen or touched. It says what, and names the screen.

If a ticket marked no can't be proven without a screen, the ticket is wrong: stop, and it goes back to the Architect. Nobody writes "not seen on screen" and leaves it to the review. A wrong mark never makes the full check smaller, because that goes by the changed files.

## Architect

- Mark every ticket, right after `tickets_created` and before the handoff: `{"design": "<slug>", "event": "ticket_marked", "ticket": "<key>", "screen": "yes", "for": "<what has to be seen, and on which screen>", "by": "architect"}`. With no, leave out `for`: `{"design": "<slug>", "event": "ticket_marked", "ticket": "<key>", "screen": "no", "by": "architect"}`. A changed mark is a new line, and you correct the ticket and the plan too.
- **No:** each criterion names its test, or what to call and what comes back.
- **The first ticket of a screen is the rough page,** in the real app, with invented data. The next ones finish the same screen in normal-sized steps. Each depends on the one before, and has its own pull request, review and check.
- A change that could break the screens from shared code, such as a renamed function, belongs in a ticket marked yes, with the files that have to follow.
- A ticket that comes back because it needs a screen after all: change its mark, or move that part to the screen's next ticket. This is no escalation call.

## Project Manager

- **No:** start every one that is ready, side by side, as far as the policy allows. None waits for a ticket marked yes unless the plan says so.
- **Yes:** at most two open at once, over all ideas with this mark. Open means started and not merged yet.
  - **Different screens:** the second may start as soon as the first is in review. A ticket that changes two screens counts for both.
  - **The same screen:** one after the other. Start the next once the one before is merged, and tell the Builder "Same screen as `<KEY>`".
  - The first one's review and fixes come before the second ticket.
- **A ticket marked yes that can start goes before every other ticket.** Keep one place free for it within `max_builders` and `max_open_prs`: while one marked yes still has to start and fewer than two are open, start others only up to one below each limit. With a limit of 1, just let it go first.
- A ticket without a mark doesn't start: ask the Architect for it.

## Builder

- **One worker for a whole screen.** On "Same screen as `<KEY>`", don't release that ticket's worker after its merge, and keep its workspace. Run the policy check for the new ticket as always. Create its task. Then `orca orchestration send --to dispatch:<newest id> --subject 'Next ticket <KEY>' --body '<the brief, or its link>'`. The brief says: in the same folder, fetch, then start a new branch named after the new key from the newest target branch. Record `ticket_started` with kind `build`, that branch and the new dispatch ID.
- If that worker is gone or doesn't take it, start a fresh one as usual. Its brief links the screen's notes and last pictures (see Early pictures).
- When a ticket moves up a level, a fresh worker takes over, as always. It then keeps the screen.
- Never reuse a Codex worker for a screen that needs Xcode. If the policy check prints another model for the next ticket than this worker has, start a fresh one for it.
- Release the worker and its workspace after the screen's last ticket is merged.
- Every brief gives the mark, `<project>` and the idea's slug.
- When a worker says that early pictures are ready, look that they are there, then `@ProductOwner` in the idea's own chat: "Early look: `<KEY>`", with the folder. The worker goes on meanwhile.

## The worker on a ticket marked no

- No app build, preview, simulator, browser or screenshot.
- Prove each criterion with a test, or by calling the code or a local server.
- If one can't be proven like that, stop and put which, and why, in your final report.

## The worker on a ticket marked yes

1. **First, open the newest target branch** before you change anything. If it's broken already, ask the coordinator with `orca orchestration ask`.
2. Write the page and the invented data, and a list of what you want to look at. Commit.
3. Take a picture after each group of related edits, and look at it. Two or three rounds.
4. All sizes and devices, dark mode and the largest text come once, at the end of the step.
5. Free the browser or simulator as soon as you have what you need, and always before you ask for a review.
6. Your pictures help you. They're no proof: the Reviewer takes its own.

### Early pictures

- With the first rough page, as soon as it opens and before its pull request, and after each step that visibly changed it, copy the pictures to `<project>/.crewcontrol/evidence/<slug>/early/`. Give each a name with the ticket, the device and the first 7 characters of its commit. This folder is the one place outside your worktree where you may write.
- **Invented data only.** Look at each picture for real names, addresses or photos before you copy it. They never go into a repository.
- Keep `notes.md` there: what the page shows now, what's next, and what you tried that didn't work. Whoever takes over starts with it.
- Tell the coordinator with `orca orchestration send --type handoff --subject 'Early pictures <KEY>' --body '<folder>'`, and carry on. Wait for nobody.

## Product Owner

- On "Early look: `<KEY>`", look at the pictures first. If one shows something real or private, don't send it, and tell the Project Manager.
- Show them to the owner in the idea's own chat, as a plain message: "This is how it looks now. Nothing to approve, building goes on." **Never a card.** Then record `{"design": "<slug>", "event": "early_look", "ticket": "<key>", "pictures": "<folder>", "by": "product_owner"}`.
- Nothing waits for it. No answer means nothing, and don't ask again.
- **A 👍 or "looks good" on it is no approval.** Never record `g1_approved`, `g2_approved` or `g3_approved` from it.
- A small correction: `@ProjectManager`, in the owner's exact words, for the Builder. It goes into the step being built, or the next one.
- A change of the design takes the usual way, with a new 👍. Building goes on until you record `design_reopened`.

## Reviewer

- **Compare the marks first:** the ticket, the plan and the newest `ticket_marked` line in the ledger say the same, and that line is the Architect's. A difference is a blocker, for the Architect.
- **A ticket marked no:** the same readers, the same score, the same "try to break it". Try it by calling the code or a local server, without opening the app, and tell each reader so.
  - A criterion that only a screen can prove is a blocker. Give that one to the Architect, not to the Builder.
  - Read a change to shared code for what could stop the app from building or opening.
- **A ticket marked yes:** open it yourself and take your own pictures. The builder's prove nothing.
- **The whole feature:** the full check runs everything, and you walk every acceptance example on the screen.

**Readers:** "not seen on screen" on a ticket marked no is a blocker, not a note.

## Release

A set-up ticket has a mark too, and the same rules.
