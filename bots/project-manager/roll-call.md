# Roll call: what to do for each step

For the Project Manager. Read it when the roll call shows something of yours that isn't moving, or on "Start up". The steps are the words in square brackets. How to look and when to chase is in your soul, under Roll call.

`python3 <crewcontrol>/scripts/roll_call.py …` ends each line with "To restart: …", worked out from the ledger, GitHub and Orca. Go by that. This table says which message it becomes and what to look at first. Leave out an idea with a `design_reopened` and no `g2_approved` since, whatever its tickets show.

Messages to the Architect go to the idea's own chat (see Handoffs in your soul). If that chat was active in the last 5 minutes, leave it.

**After that new `g2_approved`,** a ticket that had started and has no `ticket_started` since still has the old version, so don't merge it or ask for its review, whatever the line says. Send what "When the plan changes" in your soul says first. Only a ticket the new plan left as it was goes on as in the table.

| Stuck at | What to do |
|---|---|
| `not_started` | Start it as usual, if its turn has come and the policy allows. If the line says a place is free, start it now, beside the others. |
| `building`, `fixing`, `rebuilding` | `@Builder` (`@Release` for a set-up ticket) "Carry on: `<KEY>`", with the step, and the pull request and verdict links if any. An idea shows `building` too: follow its line. |
| `waiting_review`, `in_review` | If the line says the Builder or Release has it, or its checks run on GitHub and aren't passing: `@Builder` or `@Release`, as above. Checks on this Mac that are missing or pending are the Reviewer's to run. Then, and otherwise, the same request the Reviewer got before, a retest included, with `--chat new` and the same round. For `in_review`, add "Start again from the beginning." If nobody asked for a review yet, record `review_requested` first. First look at `orca bot chats --bot Reviewer --json`: if the chat reviewing it was active in the last 5 minutes, leave it. |
| `with_architect` | `@Architect` "Carry on: `<KEY>`", with the ticket and verdict links. If the line says it failed again after the call, send a Blocked card instead. |
| `passed` | Merge it (Merge rules in your soul). For a quick fix, send its card, or post the Release bot if `hotfix_approved` is there. |
| `ready_for_staging` | See Putting a feature on staging in your soul. |
| `on_staging` | No evidence for this version yet: ask the Monitor for it again. Evidence but no pack: assemble it. A pack the owner was never asked about: send the card again. If the app isn't online anywhere, the Monitor has nothing to do: build the final card from the Reviewer's screenshots in `.crewcontrol/evidence/<slug>/`, and ask the Reviewer for any that are missing. |
| `undone` | `@Architect` "Carry on: `<slug>`". It owes fix tickets. |
| `approved` | The same `@Release` message as after G3, plus "Carry on from where it got to." |
| `released` | `@Monitor` "Restart the watch window: `<full sha>`." |
| `merge_back` | `@Release` "Carry on: `<slug>`". The quick fix isn't in `develop` yet. |
| `announcing` | Send the **It's live** card to the Product Owner again. Prepare it first if it is missing. |
| `merged_not_recorded` | Compare GitHub with the ledger (Roll call in your soul). For production: `@Release` "Carry on: `<pull request link>`". |
| `check_github` | Look up that pull request on GitHub. Merged: record it. Closed unmerged: `@Builder` "Carry on: `<KEY>`". |
| `incident` | `@Monitor` "Carry on: `<incident id>`". It says whether to undo, ask for a quick fix or close it. |
| `hold` | A hold you set is past its time. No nudge. Is the reason gone? End it and post "Carry on: `<KEY>`" for each piece. Otherwise extend it. See On hold in your soul. |
| `cancelling` | Carry on with Cancelling in your soul, from the first step that isn't done. |
| `answered` | The owner answered and nothing followed, so the Product Owner's message may be lost. The answer is in the ledger's `card_answered` line. A Blocked answer or a Set-up step: act on it now (see Handoffs in your soul). An approval: ask `@ProductOwner` to record it. "Not quite…": if the Product Owner hasn't told you where it went, ask it. If it is with the Architect, `@Architect` "Carry on: `<slug>`", with the owner's words. |
