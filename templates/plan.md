<!-- Written by the Architect after G1; saved as plans/<slug>.md for the crew. Technical. Revised through the critic loop before the plan brief goes to the owner. Keep it complete enough that a fresh start can continue from it. For a bug, use only the header, Bug, Tickets and any Risks. -->

# Plan: <name>

**Design doc:** [specs/<slug>.md](../specs/<slug>.md) <or "none, bug">  ·  **Size:** <small | regular | large>  ·  **Target branch:** <`feature/<slug>`, or `develop` for a tweak or a one-ticket bug>

**Where it stands:** <drafting | critic loop n | writing the brief | creating tickets | sent> · <the next step, in one line>

## Bug
<Bugs only.>
- **The owner's words:** "<…>"
- **Fixed when:** When I <…>, I see <…>.
- **Cause:** <what is wrong, and where>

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
| <what could go wrong> | <test, flag, rollback, isolation> |

## Scope
- **In:** <…>
- **Out:** <explicitly not doing; match the design doc's Out of scope plus any technical exclusions>

## Tickets
<Every acceptance example must appear in the last column at least once. No file appears in two open tickets. Split any ticket likely to change more than about 1,000 lines. The ticket most others wait on goes first. Fill in every column before creating tickets; the key is — until the ticket exists, and is written here as soon as it does. The title is the ticket's exact title. The main ticket is never a row in the table.>

**Main ticket:** <TEAM-100, — until it exists, or "none, a single ticket">

| Key | Title | Size | Worked by | Depends on | Owned files | Serves acceptance example |
|---|---|---|---|---|---|---|
| <TEAM-123, or —> | <outcome> | <small \| regular \| large> | <Builder \| Release for set-up> | <keys, titles until the keys exist, or —> | `<path/or/area>` | <#1, #3> |

## Milestones
<Foundation only. Each milestone gets its own G2 and G3. Only the one being planned has tickets; later ones say —. Mark the last one.>
| Milestone | Tickets | Owner sees at the end | Last? |
|---|---|---|---|
| One | <keys, or —> | <plain description> | <yes \| no> |

## Critic loop log
<Up to 3 loops; stop early when the critic raises no blockers. Critic model: <model>. Add each loop as soon as it ends; one that isn't here runs again after an interruption.>
| Loop | Blockers raised | Resolution |
|---|---|---|
| 1 | <coverage gap, shared file, uncontained risk, over-design…> | <changed plan: … / Architect's call: …> |
