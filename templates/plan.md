<!-- Written by the Architect after G1; saved as plans/<slug>.md for the crew. Technical. Revised through the critic loop before the plan brief goes to the owner. Keep it complete enough that a fresh start can continue from it. For a bug, use only the header, Bug, Tickets, Checking and undoing, and any Risks. When the plan changes, a cancelled ticket leaves the table, and Decisions says why. -->

# Plan: <name>

**Design doc:** [specs/<slug>.md](../specs/<slug>.md) <or "none, bug">  ·  **Size:** <tweak | feature | foundation; "bug" for a bug>  ·  **Target branch:** <`feature/<slug>`, or `develop` for a tweak or bug with one ticket>

**Where it stands:** <drafting | critic loop n | writing the brief | creating tickets | sent> · <the next step, in one line>

## Bug
<Bugs only.>
- **The owner's words:** "<…>"
- **Fixed when:** When I <…>, I see <…>.
- **Cause:** <what is wrong, where, and how you know>

## Architecture
<Components touched or added, their interfaces, and data model changes.>

```mermaid
flowchart LR
  A[<component>] --> B[<component>]
```

## Decisions
| # | Decision | Rejected alternatives | Raised by | How settled |
|---|---|---|---|---|
| D1 | <what we're doing> | <what we're not, and why> | <Architect / critic loop n> | <agreed / Architect's call: reason> |

## Risks
| Risk | Containment |
|---|---|
| <what could go wrong; the worst one first> | <test, flag, rollback, isolation> |

## Checking and undoing
**Changes stored data:** <no | yes: which files, and why the old and the new version both work with it>

| Ticket | Checked on staging by | Undone by |
|---|---|---|
| <title> | <what somebody does there, and sees> | <undoing the release \| an extra step: …> |

## Scope
- **In:** <…>
- **Out:** <explicitly not doing; match the design doc's Out of scope plus any technical exclusions>

## Tickets
<Every acceptance example must appear in the last column at least once. No file appears in two open tickets. Mac load is light when quick tests prove the ticket, and heavy when it needs a simulator, a browser or the screen: aim for many light ones, and few heavy ones that hold up nobody. When an optional part or the project facts ask for the mark Screen or Xcode, the column has that name instead, with "no" or "yes, for …". Split any ticket likely to change more than about 1,000 lines. The ticket most others wait on goes first. Fill in every column before creating tickets; the key is — until the ticket exists, and is written here as soon as it does. Level is how hard the ticket is, not how long: low copies a pattern in one obvious place, medium is normal work, high is anything new, tricky or sensitive. A set-up ticket has —. The title is the ticket's exact title. The main ticket is never a row in the table.>

**Main ticket:** <TEAM-100, — until it exists, or "none, a single ticket">

| Key | Title | Level | Mac load | Worked by | Depends on | Owned files | Serves acceptance example |
|---|---|---|---|---|---|---|---|
| <TEAM-123, or —> | <outcome> | <low \| medium \| high> | <light \| heavy: why> | <Builder \| Release for set-up> | <keys, titles until the keys exist, or —> | `<path/or/area>` | <#1, #3> |

## Milestones
<Foundation only. Each milestone gets its own G2 and G3. Only the one being planned has tickets; later ones say —. Mark the last one. The first milestone's tickets are under Tickets. Each later one gets its own `## Milestone two` part, with `### Tickets of milestone two` and the same columns.>
| Milestone | Tickets | Owner sees at the end | Last? |
|---|---|---|---|
| One | <keys, or —> | <plain description> | <yes \| no> |

## Critic loop log
<Up to 3 loops; stop early when the critic raises no blockers. Critic model: <model>. Add each loop as soon as it ends; one that isn't here runs again after an interruption.>
| Loop | Blockers raised | Resolution |
|---|---|---|
| 1 | <what goes wrong, and for whom> | <changed plan: … / Architect's call: …> |
