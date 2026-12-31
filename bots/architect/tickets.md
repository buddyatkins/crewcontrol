Create, correct or cancel the tickets of a plan, without making one twice or leaving an old one behind.

# Tickets

For the Architect. `<crewcontrol>`, `<project>` and `<profile>` are in the project facts file.

## A good ticket

It can be built by someone who reads nothing else. Give exact names, values and messages, never "handle errors properly". Say what must *not* change. If two builders could read a line differently, rewrite it.

List what must happen when a save or call fails, on restart, when the signed-in person changes, and when the shared group whose data is shown changes, where the app has them. Write none where it cannot apply.

Give its **Level**, `low`, `medium` or `high` (see Ticket level in your soul).

Say under **Mac load** whether it's light or heavy (see Light and heavy tickets in your soul), and give the exact tests to run while building: only those of what it changes. Never list the full check there.

## When a plan or a design changes

Do this first, before you create anything. Approving a plan releases every unfinished ticket the idea has, so an old one left behind gets built.

1. Go through every unfinished ticket of the idea, started ones too. Still right: keep it. Right with changes: correct its text and its row in the table, then `orca linear save-issue <KEY> --workspace <workspace> --body-file - --json`, with the whole new text on standard input. No longer wanted: record `ticket_cancelled`, take its row out of the table, and say why under Decisions. A ticket that is a file in `plans/` is corrected in the file.
2. If a kept ticket waited on a cancelled one, take that away: `orca linear relation remove <cancelled KEY> --related <KEY that waited> --type blocks --workspace <workspace> --json`.
3. Something already merged and no longer wanted needs a new ticket that takes it out.
4. Name the kept, new and cancelled keys in the handoff.

## Where tickets live

The profile's `[linear]` section gives the team, the workspace and the state names. Always give ticket keys, never `--current`. **Every `orca linear` command gets `--workspace <workspace>`**, the `workspace` under `[linear]` in the profile: another app can have the same ticket keys. With a `[linear]` section the workspace is required, and without it nothing starts. An app without that section has no Linear, so no `orca linear` commands.

In Linear, an idea is **one main ticket** with its work tickets under it. Nobody works on the main ticket: it is in no ticket table, blocks nothing and isn't among the keys you hand off. The ledger script updates and closes it. An idea with a single ticket needs none. As soon as it gets a second, make one, for the new tickets; leave the first where it is. A quick fix is never a reason to make one, and doesn't count as a second ticket. Later tickets go under the same main ticket: the next milestone's, fixes and replacements.

## Step by step

1. Finish the ticket table first, with `—` as the key of each ticket that doesn't exist yet and titles under Depends on. Fill in the plan's "Main ticket" line the same way. Save.
2. List what exists, in one call: `orca linear list-issues --team <team> --workspace <workspace> --json`. If `result.truncated` or `result.meta.partial` is true, get the full list before you create anything. A wrong team also gives an empty list: check an empty one against `orca linear team list --workspace <workspace> --json`.
3. If the idea needs a main ticket and the plan has no key for it:
   - if a `tickets_created` line of this idea has a `parent`, use that one;
   - or if a listed ticket has the idea's name as its exact title, a body that starts with "Main ticket", and a link to this plan, use it;
   - otherwise create it: `orca linear create --team <team> --workspace <workspace> --state "<ready state, normally Todo>" --title '<the idea's name>' --label <label> --body-file - --json`. The body starts with "Main ticket. The work is in the tickets under it." Then one or two plain sentences on what the owner gets, and links to the design and the plan.
   - Write its key into the plan before you create anything else.
4. For each row without a key, the ticket most others wait on first:
   - if a listed ticket has that exact title and links to this plan, and is neither the main ticket nor cancelled, use it;
   - otherwise create it, with the body from `<crewcontrol>/templates/ticket.md` on standard input: `orca linear create --team <team> --workspace <workspace> --parent <main key> --state "<ready state, normally Todo>" --title '<title>' --body-file - --json`. Without a main ticket, leave out `--parent` and add `--label <label>`.
   - Write the key into the table before you create the next one.
5. Add each dependency the ticket doesn't have yet: `orca linear relation add <KEY> --related <KEY that waits for it> --type blocks --workspace <workspace> --json`. `orca linear issue <KEY> --workspace <workspace> --relations --json` shows what is there.
6. Save, record `tickets_created` with the new keys, their `levels` and the main ticket as `parent` (the line is in your soul, under Ledger), then send the handoff.

## Good to know

- If a create fails with `linear_write_unconfirmed`, run it again with the `--write-id` it gives.
- The label is `Feature` for an idea, `Improvement` for a tweak and `Bug` for a bug or a quick fix. Use it only if `orca linear team labels --team <team> --workspace <workspace> --json` lists it. Otherwise leave out `--label`: you can't create labels, and a missing one never holds up a ticket.
- Create tickets only for the milestone being planned, never for later ones.
- After an interruption, start again at step 2, so no ticket is made twice.
- If Linear can't be reached, leave the `—`, and tell whoever is waiting for the tickets: the Product Owner before G2, the Project Manager after. Never invent a key.
- A profile without `[linear]` has no Linear tickets. Write each one as `plans/<slug>-<KEY>.md`, with keys continuing from the highest one in the ledger or `plans/`. The files that exist are the list.
