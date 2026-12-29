<!-- Written by the review's judge once per pull request head (by the Reviewer itself only when it didn't merge, was over a limit or failed a retest); posted on the pull request, then recorded in the ledger by the Reviewer, then sent to the next bot as a direct message (links, not pasted logs). A new head needs a new verdict. Post only a finished one: a review that was cut off starts again. -->

## Verdict: <PASS | FIX | BLOCK> · <TEAM-123> · Round <n> of <2, or 5 with `step_up`> <found in a retest: add "· Found in a retest" and keep the round number of the PASS. Only the full check failed: add "· Failed the full check" and keep the round number>

- **PR:** <link>  ·  **Head:** `<full 40-character SHA>`  ·  **Base:** `<feature/<slug> | develop | main>`  ·  **Tested with base at:** `<full SHA of the newest commit on the base>`
- **Ticket:** <link>  ·  **Level:** <low | medium | high | stuck>  ·  **Judge:** <agent, model, effort>  <after an Architect call: write "Round 3 (after Architect call <link>)", or with `step_up` "Round <3, 4 or 5> of 5 (after Architect call <link>)">

### Blockers
<FIX/BLOCK only. Something that can realistically cause harm, or an acceptance criterion that isn't met. Each must be fixable without asking a follow-up question. If you can't fill in all three parts, it's a note: put it in a comment on the pull request, not here. "None." on PASS.>
1. `<path/to/file.ext>:<line>` — <what goes wrong, and for whom> · **See it:** <steps, input or failing check> → **Fix:** <concrete change>
2. <…>

### Readers
<One row for each reader the change needed. No security reader: one line, "security: not needed", and why. If one was refused or couldn't run, write "read by the judge" and why. No readers: say that it didn't merge or was over a limit, and that nobody has read the change yet.>
| Subject | Model | Blockers confirmed | Rejected, and why |
|---|---|---|---|
| <correctness / tests / maintainability / design / security> | <agent, model, effort> | <n, or "none"> | <finding: not reachable / already handled at file:line / misread> |

### Score
- **Result:** <within the limits | over: which>  ·  **Tested lines:** <n of m changed lines, or "not measured">
- **To confirm:** <each copied block or Swift function the score listed: blocker n, or why it's fine. "None.">
- **Not measured:** <what the score says nothing about, and who judged it>

### Tests run
| Check | Result | Evidence |
|---|---|---|
| Full check: <everything, or which side only> | <pass / fail / not run: blockers were found first> <if the first run failed on an overloaded Mac: which tests, and that the second run, alone, counts> | <link to log or CI run> |
| <each way you tried to break it, also what held> | <…> | <screenshot or note link> |
| <app that isn't online, integration verdict only: each acceptance example, on a local copy> | <works / doesn't> | <screenshot in .crewcontrol/evidence/<slug>/> |

### Scope drift
<Changes outside the ticket's owned files or acceptance criteria. The design's own specs/ and plans/ files in its first ticket don't count. "None." if clean.>
- <file or behavior> — <in scope? needs Architect?>

### Next
<Pick exactly one line.>
- FIX in round 1 → @Builder (@Release for a set-up ticket) fix the blockers above on this PR, then ask for a re-review; next verdict is round 2 of <2, or 5 with `step_up`>.
- `step_up` only, FIX in round 3 or 4 → @Builder (@Release for a set-up ticket) fix the blockers above on this PR, then ask for a re-review; next verdict is round <n + 1> of 5.
- FIX because the full check failed → @Builder (@Release for a set-up ticket) fix the failed tests above on this PR, then ask for a re-review; the round number stays the same, and it counts as a failed check.
- FIX found in a retest → @Builder (@Release for a set-up ticket) fix the blockers above on this PR, then ask for a re-review; the round number stays the same.
- PASS → @ProjectManager ready to merge at `<SHA>` once checks pass.
- Round 2 without PASS, or BLOCK on a design-level problem → @Architect needs a technical call: <one-line question>.
- Round 3 (after Architect call) without PASS, or with `step_up` round 5 → @ProjectManager needs the owner: <one line>.
- A whole feature into `develop`, whatever the result → @ProjectManager <ready to merge at `<SHA>` once checks pass, or: needs fix tickets from the Architect>.
- Taking a feature out of `develop`, whatever the result → @Release <ready to merge at `<SHA>` once checks pass, or: fix the blockers above>.
