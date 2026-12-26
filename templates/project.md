<!-- Filled in by scripts/new_project.py and saved as <project>/.crewcontrol/project.md. Every bot reads it before any work. Keep it to facts; the crew's rules are in the souls. -->

# <name>: facts for the crew

- Project: <project folder> (GitHub: <repository>)
- Profile: <profile>
- CrewControl checkout: <crewcontrol>
- Ledger: <ledger>
- Tickets: <tickets>
- Branches: `<production>` is what real users have. `<staging>` is the private copy where finished features are tried.
- The app's code: `python3 <crewcontrol>/scripts/fresh_code.py --profile <profile>` prints the folder of a fresh, read-only copy of `<staging>`. Add `--production` for `<production>`. The code in the project folder itself isn't kept up to date. Nobody edits or commits in the copies.
- Specs and plans are saved on the branch `design/<slug>`. The first ticket's worker brings them into its own pull request.

## Components

Optional parts of CrewControl that the owner said yes to, or no. Before any work, run `python3 <crewcontrol>/scripts/components.py rules <profile>` and read each file it prints. Those rules win over your other instructions where the two differ, never over the block list, a limit or an approval. Give their full paths to every worker and reader you start.

`python3 <crewcontrol>/scripts/components.py list <profile>` shows the others. If one that isn't on would help this app, or the work can't go on without it, tell the Product Owner once: "Optional part: `<name of the part>`", with the reason. Never set one up unasked. On "Optional parts changed", read this again. The Project Manager passes that on to the Builder, the Reviewer and the Release bot.

## Where it's online

Nowhere yet. Hosting comes with the first plan, and the owner chooses it. Until the profile has its `[environments]` filled in:

- **The Release bot has two jobs here:** its set-up tickets, and taking a cancelled feature back out of `<staging>`. The first set-up ticket adds `ci.yml`, because nothing can be merged without checks. The last ones fill in `[environments]` and replace this section.
- **The Monitor has none.** There is nothing to watch.
- **The Reviewer tries it instead.** Before the last merge into `<staging>` it walks every acceptance example on a local copy with invented data, and saves screenshots in `.crewcontrol/evidence/<slug>/`.
- **A finished feature stops in `<staging>`.** After that merge, the Project Manager records `merged` and `staged`, and skips the Monitor. It builds the final card from the Reviewer's screenshots. The card says in plain words that nothing goes live, and its button is "👍 Looks right". That is the owner's final OK all the same. After it, stop there: no release.

<Replace this section once it's online: the address of each copy, where it's hosted, and a link to `ops/environments.md`.>

## Exceptions

None. Write down here anything this project does differently from the normal rules.
