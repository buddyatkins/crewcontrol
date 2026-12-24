<!-- Written by the Reviewer once per pull request head; posted on the pull request, then recorded in the ledger, then sent to the next bot as a direct message (links, not pasted logs). A new head needs a new verdict. Post only a finished one: a review that was cut off starts again. -->

## Verdict: <PASS | FIX | BLOCK> · <TEAM-123> · Round <n> of 2

- **PR:** <link>  ·  **Head:** `<full 40-character SHA>`  ·  **Base:** `<feature/<slug> | develop | main>`  ·  **Tested with base at:** `<full SHA of the newest commit on the base>`
- **Ticket:** <link>  <after an Architect call: write "Round 3 (after Architect call <link>)">

### Blockers
<FIX/BLOCK only. Each must be fixable without asking a follow-up question. "None." on PASS.>
1. `<path/to/file.ext>:<line>` — <what is wrong> → **Fix:** <concrete change>
2. <…>

### Second-opinion findings (verified against the code)
- `<file>:<line>` — <finding> — <confirmed how>

### Second-opinion findings rejected
- <finding> — <reason: not reachable / already handled at file:line / misread>

### Tests run
| Check | Result | Evidence |
|---|---|---|
| `<command>` | <pass / fail> | <link to log or CI run> |
| <break-it attempt / manual check> | <…> | <screenshot or note link> |

### Scope drift
<Changes outside the ticket's owned files or acceptance criteria. The design's own specs/ and plans/ files in its first ticket don't count. "None." if clean.>
- <file or behavior> — <in scope? needs Architect?>

### Next
<Pick exactly one line.>
- FIX in round 1 → @Builder (@Release for a set-up ticket) fix the blockers above on this PR, then ask for a re-review; next verdict is round 2 of 2.
- PASS → @ProjectManager ready to merge at `<SHA>` once checks pass.
- Round 2 without PASS, or BLOCK on a design-level problem → @Architect needs a technical call: <one-line question>.
- Round 3 (after Architect call) without PASS → @ProjectManager needs the owner: <one line>.
- A whole feature into `develop`, whatever the result → @ProjectManager <ready to merge at `<SHA>` once checks pass, or: needs fix tickets from the Architect>.
- Taking a feature out of `develop`, whatever the result → @Release <ready to merge at `<SHA>` once checks pass, or: fix the blockers above>.
