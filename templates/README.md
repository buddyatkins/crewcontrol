<!-- Index of CrewControl handoff templates; follows docs/design.md ("Artifacts" and "What you see"). -->

# Handoff templates

Designs, plans and briefs are saved to GitHub with `scripts/save_docs.py` before they're sent, on the branch `design/<slug>`.

Every card that waits for an answer is recorded with `scripts/card.py` when it's sent and when it's answered.

Owner-facing templates (design doc, plan brief, Blocked card, acceptance pack, status update, It's live, Incident card, quick fix, set-up step) follow the plain-language rule: what the owner will see and get, no code, file names or jargon, and choices as 2–3 options with a recommendation, saying what waits and what carries on. Silence is never a yes (D-066).

| Template | Who writes it | Who reads it | When | Where it's saved |
|---|---|---|---|---|
| [project.md](project.md) | `scripts/new_project.py`, once per project; the Release bot updates it when the app goes online | Every bot, before any work | When a new project is set up | `.crewcontrol/project.md` in the project |
| [design-doc.md](design-doc.md) | Designer, with the owner through the Product Owner | Owner (G1), Architect | Design stage, approved at G1 | `specs/<slug>.md`, mockups in `specs/<slug>/` |
| [plan.md](plan.md) | Architect (checked by its critic) | Crew: critic, Project Manager, Builder, Reviewer | After G1, before G2 | `plans/<slug>.md` |
| [plan-brief.md](plan-brief.md) | Architect | Owner | G2, after the critic loops | `plans/<slug>-brief.md`, shown by the Product Owner when it needs the owner |
| [ticket.md](ticket.md) | Architect | Project Manager, Builder, Reviewer | With the plan, one per ticket. A bug gets one or two, with a short plan and no brief. | Linear issue body, or `plans/<slug>-<KEY>.md` if the project isn't in Linear |
| [verdict.md](verdict.md) | Reviewer | Builder, Project Manager or Architect (per verdict) | Once per pull request head | Pull request comment, plus a direct message to the next bot |
| [blocked-card.md](blocked-card.md) | Project Manager | Owner | Escalation ladder step 3 | `.crewcontrol/cards/<slug>/`, shown by the Product Owner |
| [acceptance-pack.md](acceptance-pack.md) | Project Manager, from the Monitor's checks and the Reviewer's screenshots | Owner | All tickets for a design or milestone merged (G3). For an app that isn't online, from the Reviewer's screenshots, with no link to try | `.crewcontrol/cards/<slug>/`, shown by the Product Owner |
| [status-update.md](status-update.md) | Product Owner | Owner | When the owner asks | `.crewcontrol/cards/<slug>/`, shown by the Product Owner |
| [security-alert.md](security-alert.md) | Whichever bot finds it, usually the Reviewer | Owner, copied to Project Manager | At once, on a critical security finding | `.crewcontrol/cards/<slug>/`, shown by the Product Owner |
| [release-notes.md](release-notes.md) | Release bot (pull request body); Project Manager ("It's live" card) | Crew (technical section); owner (card) | Release PR after G3; card after the 30-minute watch window passes | Release pull request body; card in `.crewcontrol/cards/<slug>/`, shown by the Product Owner |
| [incident.md](incident.md) | Monitor (one report for P0 or P1, its plain part first); Project Manager sends that part as the Incident card | Release, Architect, Project Manager; owner (card) | As soon as the Monitor calls a P0 or P1 | Report in `.crewcontrol/incidents/`; card in `.crewcontrol/cards/<slug>/`, shown by the Product Owner |
| [quick-fix.md](quick-fix.md) | Project Manager, from the incident and the Reviewer's PASS | Owner | A reviewed `hotfix/*` fix is ready and undo couldn't help | `.crewcontrol/cards/<slug>/`, shown by the Product Owner |
| [setup-step.md](setup-step.md) | Release bot drafts; Project Manager sends | Owner | A project needs something only the owner can do: an account, a payment, a domain, or signing in as the test account | `.crewcontrol/cards/<slug>/`, shown by the Product Owner |
| [environments.md](environments.md) | Release bot | Crew (Release, Monitor, Architect) | Project set-up; on every change | `ops/environments.md` (committed, no secret values) |

**[ci/](ci/README.md)** holds GitHub Actions starting templates (`ci.yml`, `deploy-staging.yml`, `deploy-production.yml`, `live-checks.yml`, `rollback.yml`) and stubs for the five deploy-contract commands in `ci/scripts/`. The Release bot copies them into each project's `.github/workflows/` and `scripts/` at set-up; [ci/README.md](ci/README.md) lists the GitHub settings they need.
