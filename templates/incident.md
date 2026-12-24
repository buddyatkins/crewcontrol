<!-- Written by the Monitor as soon as it calls a P0 or P1 on the live app, and saved to .crewcontrol/incidents/<YYYY-MM-DD>-<short-name>.md. A P2 is a bug ticket, a P3 a line in the daily health report, and a problem on staging is never an incident. The Monitor sends its link to the Project Manager by direct message, and updates it as things change.
Part 1 is plain language: the Project Manager sends it as the Incident card, and the Product Owner brings it to the owner. Part 2 is technical, for the crew. Fill in Part 1 first; write "We're still checking" rather than wait. -->

# Part 1 · In plain words (this becomes the Incident card)

# Something broke: <what users saw, in one plain sentence>

**What your users saw:** <what happened from their side, since when, and roughly how many people. No technical terms.>

**What we've done:** <"We put back the previous version at <time>, and everything is working again." \| what's being done right now>

**Was anyone's information affected?** <"No. Nobody's information was lost or changed." \| "We're still checking." \| what was affected, plainly, and what we're doing about it>

**What's next:** <e.g. "We'll fix the problem and bring <feature> back to staging for you to try again. Nothing else for you to do.">

<Only if a choice is needed, e.g. undo couldn't fix it:>
**Your options**
- **A. <option>** (recommended) — <what you'd get> · <cost or delay>
- **B. <option>** — <what you'd get> · <cost or delay>

**Until you choose:** <what stays broken, and what carries on. We won't do either until you pick.>

**[Got it]**  <or, when a choice is needed:>  **[A (recommended)]**  ·  **[B]**

---

# Part 2 · For the crew (Monitor)

## Incident: <short technical title> · <P0 | P1> · <open | undone, investigating | fixed | closed>

<P0: the app is down, or stored data is at risk. P1: a main feature is broken for users. Both: undo at once if the last release caused it, or a quick fix if undoing can't help.>

| | |
|---|---|
| Environment | production |
| Started | <YYYY-MM-DD HH:MM UTC> <how known: first failing check / first error event> |
| Detected by | <live checks run <link> \| error tracker alert <link> \| uptime alert \| AI walk-through \| watch window> |
| What's failing | <the user journey or endpoint, and how: error, wrong result, timeout> |
| Scope | <all users \| some: who> · <rough count or rate, e.g. "38% of checkout requests return 500"> |
| Release suspected | <commit SHA and release PR link, deployed at HH:MM UTC \| none: started without a deploy> |
| Data affected? | <no \| unknown, checking \| yes: what, how many records, since when> |

### Evidence
<Links, not pasted logs. Include one before/after comparison if the watch window caught it.>
- <live-check run, failing step and message>
- <error tracker issue: count, first seen, top stack frame>
- <screenshot or walk-through note>

### Action taken
| Time (UTC) | Who | Action | Result |
|---|---|---|---|
| <HH:MM> | Monitor | Undo requested from Release (<P0/P1>) | — |
| <HH:MM> | Release | Rollback workflow, production <run link> | <done: back on `<SHA>` \| failed: why> |
| <HH:MM> | Monitor | Live checks after undo <run link> | <pass \| fail> |

### Next
<What happens next and who has it: "Undone: `<slug>`" sent to the Architect, for fix tickets / "Quick fix needed: `<incident id>`" sent to the Architect, because undoing didn't help / watching for 30 more minutes, then close.>

### Closed
<When closed: time, cause in one line, fix link, what will stop it happening again, and whether the owner was told.>

---

## Example

# Something broke: the Settings page stopped opening for some people

**What your users saw:** For about 7 minutes after dark mode went live this afternoon, many people who opened Settings saw an error page instead.

**What we've done:** We put back the previous version at 2:23 pm, and Settings is working again for everyone. Dark mode is switched off for now.

**Was anyone's information affected?** No. Nobody's information was lost or changed.

**What's next:** We're fixing the problem. When it's ready, dark mode comes back to staging for you to try again before it goes live. Nothing for you to do until then.

**[Got it]**

---

## Incident: settings page 500 after release · P1 · undone, investigating

| | |
|---|---|
| Environment | production |
| Started | 2026-12-18 14:19 UTC, first failing live-check step |
| Detected by | Watch window, confirmed by live checks run <link> |
| What's failing | Opening Settings returns a 500 for users who never chose a theme |
| Scope | Some users: about 60% of Settings page views since 14:19 |
| Release suspected | `4f1c2a9e8b7d6c5f4e3a2b1c0d9e8f7a6b5c4d3e`, release PR <link>, deployed 14:11 UTC |
| Data affected? | No. Nothing is written on the failing path; theme column is empty for affected users. |

### Evidence
- Live checks run <link>: step "open settings" failed, HTTP 500
- Error tracker issue <link>: `TypeError: cannot read 'mode' of null`, 412 events, first seen 14:19
- Before release: 0 errors on Settings in the previous 24 hours

### Action taken
| Time (UTC) | Who | Action | Result |
|---|---|---|---|
| 14:21 | Monitor | Undo requested from Release (P1) | — |
| 14:23 | Release | Rollback workflow, production <link> | Done: back on `9a8b7c6d5e4f3a2b1c0d9e8f7a6b5c4d3e2f1a0b` |
| 14:26 | Monitor | Live checks after undo <link> | Pass |

### Next
"Undone: `dark-mode`" sent to the Architect: settings code must treat a missing theme as "light". Dark mode goes back on staging for a fresh 👍 after the fix.
