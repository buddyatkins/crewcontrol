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

## Where it's online

Nowhere yet. Hosting comes with the first plan, and the owner chooses it. Until the profile has its `[environments]` filled in:

- **The Release bot has two jobs here:** its set-up tickets, and taking a cancelled feature back out of `<staging>`. The first set-up ticket adds `ci.yml`, because nothing can be merged without checks. The last ones fill in `[environments]` and replace this section.
- **The Monitor has none.** There is nothing to watch.
- **A finished feature stops in `<staging>`.** After that merge, the Project Manager records `merged` and `staged`, then has the final OK card sent without waiting for staging evidence. The card says in plain words that nothing goes live. After the owner's 👍, stop there: no release.

<Replace this section once it's online: the address of each copy, where it's hosted, and a link to `ops/environments.md`.>

## Exceptions

None. Write down here anything this project does differently from the normal rules.
