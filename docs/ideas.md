# Ideas inbox

Ideas for changing the CrewControl flow itself: new roles, new steps, different gates, new cards, anything. One line is enough. Nothing here is decided. When an idea is ready, it becomes a `Proposed` entry in [decisions.md](decisions.md) and moves to Done below.

How to add one: write it here yourself, or say "add this to the CrewControl ideas" in any chat.

## Open

| # | Idea | Added | Notes |
|---|---|---|---|
| I-001 | Run CrewControl's own changes through its Designer, so flow ideas get mockups and a design doc like any feature | 2026-12-18 | Possible once phase 2 works |
| I-002 | Phone apps: App Store and Play Store submission, and test builds you install on your phone | 2026-12-18 | Needed only if you build phone apps |
| I-003 | Feature switches: features go live hidden and you turn them on, so several can wait on staging at once | 2026-12-18 | The upgrade path from D-018 |
| I-004 | Priority list (roadmap) across ideas: you rank, the Project Manager follows | 2026-12-18 | From the gap review |
| I-005 | Brand and style guide the Designer always follows | 2026-12-18 | From the gap review |
| I-006 | Living "what the app does today" doc and a weekly "what shipped" note | 2026-12-18 | From the gap review |
| I-007 | Automatic look-back after each feature that tunes the souls | 2026-12-18 | From the gap review |
| I-008 | Usage measurement: did people use the new feature? | 2026-12-18 | From the gap review |
| I-009 | Legal basics: privacy policy and terms | 2026-12-18 | From the gap review |
| I-010 | Several projects at once: one crew room per project, bots that know which project they're in, and priorities across projects | 2026-12-18 | **High.** The design assumes one project. |
| I-011 | A separate GitHub account for the crew, so bot work shows as the crew and not you, can be revoked in one step, and may let bot events wake other bots | 2026-12-18 | **High.** Test in phase 0; could simplify the handoffs (D-002). |
| I-012 | A practice project for rehearsing CrewControl changes and new souls before they touch a real app | 2026-12-18 | **High.** |
| I-013 | Taking over an existing app: a survey first (what's there, how well tested, risks, how it's hosted), before any feature work | 2026-12-18 | **Next.** The crew takes only new projects until this is designed (D-050). |
| I-014 | When you're away: quiet hours, only "down" incidents wake you, what waits and what proceeds, an optional backup approver | 2026-12-18 | **High.** |
| I-015 | When a plan limit is reached in the middle of a feature: stop cleanly, and carry on when the limit resets | 2026-12-18 | **High.** What remains of a bigger idea. Power cuts, restarts and stuck bots are decided (D-044, D-045). |
| I-016 | Hosting and outside-service bills: watch and cap them like AI spend | 2026-12-18 | **High.** Today's caps cover AI only. |
| I-017 | Owning the keys: every account in your name, two-factor sign-in, recovery codes stored safely, domain auto-renew, an account-lockout plan | 2026-12-18 | **High.** |
| I-018 | Restore drills: regularly prove backups can actually be restored, plus an occasional incident fire drill | 2026-12-18 | Medium |
| I-019 | Every "how we'll know it's done" line becomes a permanent automated test, so the safety net grows with each feature | 2026-12-18 | Medium |
| I-020 | Release timing: no releases late at night, on Fridays or when you're unreachable; optional release windows | 2026-12-18 | Medium |
| I-021 | Words and pictures: final copy, images, icons, illustrations, and checking licences for fonts and images | 2026-12-18 | Medium |
| I-022 | Works for everyone: accessibility (screen readers, contrast) and phones, tablets and browsers, checked by Reviewer and Monitor | 2026-12-18 | Medium |
| I-023 | Hearing from users: bug reports and requests flow to the team; a public status page during incidents | 2026-12-18 | Medium |
| I-024 | Upkeep budget: a set share of effort for updates, clean-up and paying down shortcuts | 2026-12-18 | Medium. Still open: fixing bugs is decided (D-047), upkeep isn't. |
| I-025 | Changing your mind mid-build: a clean way to change a feature after its plan is approved, without starting over | 2026-12-18 | Medium. Cancelling is decided (D-048), and so is changing your mind on the final card (D-044). |
| I-026 | "Is this even possible?" checks: a short Architect investigation before a design is finished | 2026-12-18 | Medium |
| I-027 | Security extras: a quick threat check per feature, secret scanning, protection against spam and abuse | 2026-12-18 | Medium |
| I-028 | Privacy in practice: deleting a user's data on request, keeping data only as long as needed | 2026-12-18 | Medium. Pairs with I-009. |
| I-029 | Launch basics: domain email that doesn't land in spam, help pages, first-time user onboarding | 2026-12-18 | Later |
| I-030 | Crew upkeep: tidy bot memories, version the souls, upgrade every project when CrewControl changes | 2026-12-18 | Later |
| I-031 | Exit plan: keep the code and docs clear enough that a human developer could take over | 2026-12-18 | Later |
| I-032 | One coordinator instead of two: the Project Manager starts the workers itself, and the Builder soul becomes the workers' rules | 2026-12-23 | **High.** Changes D-005. |
| I-033 | A clear bar for "must be fixed before merging": it can realistically cause harm, and the reviewer says what goes wrong, for whom and how | 2026-12-23 | **High.** |
| I-034 | GitHub branch rules on a private repository need a paid GitHub plan. An existing private repository refuses them today. | 2026-12-23 | **High.** Runbook 0.3 assumes they work. |
| I-035 | Safe notes: the crew's team file kept outside any folder that can be deleted | 2026-12-23 | **High.** What remains of a bigger idea. A new chat per design is decided (D-041), and designs and plans are now saved to GitHub (D-044). Pairs with I-045. |
| I-036 | One reviewer per change, with a second only for security-sensitive work | 2026-12-23 | Two reviews of every change cost more |
| I-037 | Cheaper models for small tickets | 2026-12-23 | The profile uses Opus high for every size |
| I-038 | Keep working with the laptop lid closed, or say clearly that the crew stops | 2026-12-23 | Work is designed to pick up again when the Mac wakes (D-044), but it still stops while it sleeps. |
| I-045 | Back up the ledger, the crew's own record, somewhere off this computer | 2026-12-24 | **High.** Today only Linear and GitHub hold copies of its main facts. If this computer is lost, your approvals and the crew's notes go with it. |
| I-046 | Make a moved project's automations again by itself | 2026-12-24 | They hold full paths, so after a move they fail quietly. `./setup` now reports the ones that point to an old folder. Making them again is still done by hand (runbook, Moving). |

## Done

| # | Idea | Became |
|---|---|---|
| I-015 (most of it) | Safe stopping points, resume steps, and a regular check that the Project Manager and the rest are moving | D-044, D-045 |
| I-025 (part) | Cancelling a feature at any stage | D-048 |
| I-035 (part) | A new chat per design; designs and plans saved off this computer | D-041, D-044 |
| I-041 | Record every card sent and answered | D-034 |
| I-039 | Fit crew view to CrewControl | D-033 |
| — | Releasing, staging, undo and quick fixes (gap review items 1–4) | D-015 to D-022 |
| — | Whole-app testing before release (gap review item 6) | Integration verdict on feature → `develop`, D-015 |
| I-040 | Pre-approve routine safe commands for each bot | Not needed: full access with a block list, D-032 |
