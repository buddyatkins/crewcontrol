<!-- Two parts. Part 1, the "It's live" card: written by the Project Manager after the Monitor's 30-minute watch window ends with an all clear; brought to the owner by the Product Owner, with no buttons. Plain language. Part 2, the release pull request body: written by the Release bot after the owner's 👍 on the final card (G3), when it opens the pull request from develop into main. Its first section is plain language and is reused word for word in the card; the technical section is for the crew. -->

# Part 1 · "It's live" card

# It's live: <name>

**What changed for your users**
<What people can now see or do, in their words. One bullet per change they would notice. No piece names, no technical terms.>
- <…>
- <…>

**How the first 30 minutes went:** <plain watch result, e.g. "We watched it closely for 30 minutes: no new errors, nothing got slower, and the app stayed up the whole time.">
<If the Monitor's "All clear" lists small things, say what users might notice and that it's being fixed in the normal way. Don't call it a clean watch then. If few people used the app meanwhile, say so.>

**Anything to know**
<Things the owner might be asked about or should tell people. "Nothing." if none.>
- <e.g. "People who were signed in will see the new look the next time they open the app.">
- <Anything deferred from the acceptance pack, and when it's coming.>

<No buttons. If the owner wants to change something, they start a new idea with the Product Owner.>

---

## Example

# It's live: Dark mode

**What changed for your users**
- Everyone can now switch the whole app to dark mode from Settings.
- The app remembers each person's choice, even after they close it.
- People can choose "Match my computer" to follow their computer's light or dark setting.

**How the first 30 minutes went:** We watched it closely for 30 minutes: no new errors, pages loaded just as fast as before, and the app stayed up the whole time.

**Anything to know**
- People who already had the app open will see the new option the next time they open Settings.
- The emails we send are still light only. Dark versions are next on the list.

---

# Part 2 · Release pull request body

<!-- Title: "Release: <name(s)> (<YYYY-MM-DD>)". Base main, head develop. One release can carry more than one design only if every design on develop has its G3 👍. -->

## What's changing for users
<Plain language, same rules as the card. The Project Manager copies this into "It's live".>
- <…>

## Technical
| | |
|---|---|
| Designs included | <name> — [design doc](<specs/<slug>.md>) · G3 👍 <YYYY-MM-DD> <one row per design on develop> |
| Release commit (develop) | `<full 40-character SHA of develop's head>` |
| Live checks on staging | Passed at `<same SHA>` — <link to the staging deploy run> |
| Stored data changes | <none \| yes: what changes, and how it works with both the old and new app> |
| Backup | <none: no stored data changes \| made by the pipeline before it deploys. After the run, add where it went, from the run's log, and the time UTC> |
| How to undo | Rollback workflow, production. <Anything special, or "Standard: puts back the previous version; data changes are compatible with it."> |
| Follow-ups | <deferred items with ticket links, or "None"> |

After merge: confirm the production deploy run passed, its backup included if stored data changed, then `@Monitor` to start the 30-minute watch window.

---

## Example

## What's changing for users
- Everyone can now switch the whole app to dark mode from Settings.
- The app remembers each person's choice, even after they close it.
- People can choose "Match my computer" to follow their computer's light or dark setting.

## Technical
| | |
|---|---|
| Designs included | Dark mode — [design doc](specs/dark-mode.md) · G3 👍 2026-12-17 |
| Release commit (develop) | `4f1c2a9e8b7d6c5f4e3a2b1c0d9e8f7a6b5c4d3e` |
| Live checks on staging | Passed at `4f1c2a9e8b7d6c5f4e3a2b1c0d9e8f7a6b5c4d3e` — <link to run> |
| Stored data changes | Yes: adds a nullable `theme` column to `user_settings`. The old app ignores it; the new app treats missing as "light". |
| Backup | Made by the pipeline: `s3://acme-app-backups/production/2026-12-18T14-02Z.dump` at 14:02 UTC |
| How to undo | Standard: puts back the previous version; the new column is ignored by it. |
| Follow-ups | Dark email templates — <ticket link> |
