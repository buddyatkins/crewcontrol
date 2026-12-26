<!-- Written by the Architect, one per row of the plan's ticket table. It is the body of a Linear issue. The idea's main ticket doesn't use this: see bots/architect/tickets.md. Only if the project's profile has no [linear] section, save it as plans/<slug>-<KEY>.md instead. Human part short; agent detail goes in the collapsed "Agent notes" section. -->

**Outcome:** <one line: what is true when this ticket is done>

**Acceptance criteria**
- [ ] <observable result; mirror the design doc's "When I …, I see …" where it applies. For a bug: what the owner should see instead>
- [ ] <…>
- [ ] <what must stay as it is>
- [ ] The full check passes in the review

**Owned files / areas:** `<path/or/glob>`, `<…>`
<No other open ticket may own these. Touching anything else is scope drift. The first ticket also brings in the design and plan files, below.>

**Depends on:** <TEAM-122, … or "none"> <set as Linear `blocks` relations>

**Mac load:** <light | heavy: what needs the simulator, browser or screen> <light: quick tests of its own code prove it. Heavy ones are built one at a time.>
**Screen:** <no | yes, for <what has to be seen or touched, and on which screen>> <Only when an optional part or the project facts ask for this mark, by this name or as Xcode. It then takes the place of the Mac load line. Leave it out otherwise.>
**Tests while building:** `<only the tests of what this ticket changes>`, `<lint/typecheck of the same>`, <heavy only: the UI tests it's about, or what to try by hand> <never the full check: the Reviewer runs that>

**Level:** <low | medium | high: why, in a few words> <how hard it is, not how long. It picks the models that build and review it. Leave it out for a set-up ticket.>
**Expected change:** about <n> lines <aim for under 1,000, not counting generated files; split the ticket if it will be well over>

**Serves:** acceptance example <#n> <or "bug", with the owner's words in quotes> · [Design doc](<link to specs/<slug>.md on the branch design/<slug>; leave out for a bug>) · [Plan](<link to plans/<slug>.md on the branch design/<slug>>)

+++ Agent notes

<Linear renders this as a collapsible section (`+++ title` … `+++` in markdown; typed as `>>>` in the editor). If it shows as plain text, treat the "Agent notes" heading as collapsed-by-convention.>

- **Approach:** <suggested implementation, entry points, patterns to follow>
- **Interfaces:** <signatures, data shapes or contracts other tickets rely on>
- **Gotchas:** <known traps, edge cases, security notes>
- **Tests to add:** <where, and which mistake each one would catch; tests only in designated test folders>
- **Who builds it:** <the Builder, or "the Release bot" for a set-up ticket>
- **Branch / PR:** target `<feature/<slug>, develop for a tweak or bug with one ticket, or hotfix/<slug> for a quick fix>`; PR body includes the ticket key, full head SHA and check evidence
- **First ticket only:** <keep this line on the plan's first ticket, delete it on the others> bring in the design and plan files from `origin/design/<slug>`, unchanged, as the first commit. They belong in this PR and aren't scope drift.
- **No pull request:** <set-up tickets with nothing to commit only, such as an account or a setting; delete it on the others> finished when <what is true>. The Release bot records `ticket_done`.
- **Save as you go:** commit after each working step. Small local commits survive a shutdown. Push as often as you like before the PR is open; after that, push only a complete fix.
- **Save-point comments:** the ledger script adds a comment here at each handoff, so don't repeat those. Add one yourself only when you stop partway:
  `Save point: <what works> · Next: <the next step> · Commit: <full SHA>, <pushed | on this computer only>`
  with `orca linear comment add <KEY> --workspace <workspace> --body-file - --json` <fill in the key and the profile's Linear workspace>. If Linear fails, carry on: the ledger and GitHub decide. <Without Linear, put the same line in the last commit's message.>

+++
