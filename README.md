# CrewControl

**An AI software team for people who aren't software engineers, built on [Orca](https://github.com/stablyai/orca).**

![Crew view: robots carrying tickets from Build to Merge, above a feature on its way to going live](crew_view/preview.png)

*Crew view, the live page of the crew at work, showing its invented demo. Start it with `./crew-view demo`.*

You tell one bot, the Product Owner, what you want. Seven more design it, plan it, build it, check it, put it live and watch it. You never read code.

- **One contact.** Only the Product Owner talks to you, in plain words.
- **Usually two thumbs-ups.** You approve the design, then the finished result.
- **Made to be interrupted.** Every handoff is a save point, so the crew can pick up where it left off.

[Get started](#get-started) · [How it works](#how-it-works) · [Day to day](#day-to-day) · [Where it stands](#where-it-stands) · [Guides](#guides) · [For engineers and agents](#for-engineers-and-agents)

## Get started

You need a Mac or a Windows PC, [Orca](https://orca.dev), Claude Code with a Claude Max plan or a Team premium seat (on Pro, two of the bots cost extra), and a GitHub account. [SETUP.md](SETUP.md) shows how to install Claude Code and Orca: do that first. **On a PC,** follow [the Windows guide](docs/windows.md) instead of step 1 below. It's new and hasn't been tried on a real PC, and apps for iPhone, iPad and Mac can't be built there.

1. In Orca, choose **Add project**, then **Clone from URL**, and paste the address of the crew's folder on GitHub (its repository). The green **Code** button there gives it. Updates come through that address, so a loose copy of the folder isn't enough.
2. Start a Claude chat in it and say: **"Set up the crew."** The agent does the work and gives you one step at a time.
3. When it says the crew is ready, open a new chat with the Product Owner and describe your first app.

SETUP.md also has how to update, move or remove the crew.

## How it works

| Step | Who | Your part |
|---|---|---|
| 1. Design | Designer | React to pictures until you press 👍 **Looks right** |
| 2. Plan | Architect | Usually nothing. You're asked if the plan changes what you get, costs money or has a real question. |
| 3. Build | Project Manager, Builder | Nothing |
| 4. Check | Reviewer | Nothing, unless the team is truly stuck |
| 5. Try it | Monitor checks it first | Try it on a private copy of the app, then press 👍 **Ship it** |
| 6. Go live | Release | Nothing |
| 7. Watch | Monitor | Nothing, unless something breaks |

Steps 5 to 7 need hosting, which the crew helps you set up. Without it, you get pictures of the finished feature and a card that says nothing goes live. Bugs skip the design step.

[The crew on one page](docs/crew.md) says what each bot does and who talks to whom.

## Day to day

Tell the Product Owner, in your own words:

| You want to | Say something like |
|---|---|
| Start something new | "I want an app that splits bills" |
| Report a bug | "The total is wrong when I add a tip" |
| Know what's happening | "Where does everything stand?" |
| Watch the crew at work | "Show crew view", or "Show crew view on my iPhone" (with a Mac) |
| Change your mind, even while it's being built | "Make it a list, not a calendar" |
| Drop an idea | "Cancel the dark mode idea" |
| Turn the computer off later | "Wrap up" |
| Stop right away | "Stop now" |
| Carry on | "Start up" |
| Take back a release | "Undo the last release" |

The [runbook](docs/runbook.md#everyday-use) has the full list.

## Where it stands

- **An app you already have** can be [taken over](takeover/GUIDE.md) by a developer who owns it and has stopped other work on it. Its code must be on GitHub, with no submodules and a main branch that isn't `develop`, and only tasks in Linear come along. This part is new and hasn't been used on a real app yet.
- **Partly proven.** Building and checking a small feature has worked for real. Going live, power cuts, stopping and starting, bugs and cancelling have only been reviewed and simulated.
- **The bots have full access to your computer.** A list of blocked actions catches slips. It isn't a security wall.
- **Putting an app online usually costs money each month,** paid to a hosting company. Until then you see pictures, not a working link.
- **The limits on spending your Claude plan are instructions for now.** The bots check them before they act, but Orca doesn't enforce them yet.
- **Windows is untried.** The part for a PC was built and tested on Linux, not on a real PC yet.
- **It works only while your computer is on and awake, with Orca open.** The rest of the time, nobody watches your live app.
- **Crew view is new.** It has been tried on a practice app and an invented one, in Chrome. It hasn't followed a real feature from design to live yet.

Read [What to know before you start](SETUP.md#what-to-know-before-you-start) before you rely on it.

## Guides

| Guide | What's in it |
|---|---|
| [SETUP.md](SETUP.md) | Installing, updating, moving and removing the crew |
| [docs/windows.md](docs/windows.md) | Setting up on a Windows PC |
| [docs/crew.md](docs/crew.md) | The crew on one page |
| [docs/runbook.md](docs/runbook.md) | Setting up an app, putting it online, everyday use, moving and sharing |
| [crew_view/README.md](crew_view/README.md) | Crew view, the live page: starting it, and what it shows |
| [docs/design.md](docs/design.md) | How the whole flow works. Source of truth. Also [as a picture](docs/design.html). |
| [docs/decisions.md](docs/decisions.md) | Every decision, why, and how to change the flow |
| [docs/ideas.md](docs/ideas.md) | Ideas not decided yet |
| [CHANGELOG.md](CHANGELOG.md) | What changed, and when |

## For engineers and agents

AI agents working in this repository start with [AGENTS.md](AGENTS.md).

| Path | What |
|---|---|
| `setup` | Shows what's done and what's next. `./setup --yes` also gives the crew's bots their instructions. |
| `scripts/update.py` | Takes a new version of the crew by itself, every hour |
| [crew.toml](crew.toml) | The list of bots the scripts read |
| `bots/` | Each bot's instructions (`SOUL.md` and a few procedures read when needed), and the list of blocked actions |
| [components/](components/README.md) | The optional parts: what only some apps need, such as websites or iPhone apps. The Product Owner offers them. |
| `templates/` | The documents and cards that move work along, and the deploy pipelines |
| `crewcontrol.py` | The policy: may this start, may this merge. [docs/policy.md](docs/policy.md) has the commands and rules. |
| [docs/snapshot.md](docs/snapshot.md) | The readings the policy decides from |
| `scripts/` | The tools the bots and `./setup` run, listed below |
| `crew-view`, `crew_view/` | Crew view, the live page. `./crew-view` starts it. |
| `examples/` | An example profile and snapshot |

<details>
<summary><b>Every script</b></summary>

| Script | What |
|---|---|
| **Setting up** | |
| `setup_crew.py` | The checks behind `./setup` |
| `install_bots.py` | Proposes the bots to Orca, and installs their instructions and the block list |
| `new_project.py` | Sets up the local side of a new app, and prints what's left to do. `publish` puts the empty app on GitHub. |
| `components.py` | Which optional parts fit an app, and which its owner wants |
| `projects.py` | Which apps are on this computer, for the other scripts |
| `this_computer.py` | What differs on a Windows PC, for the other scripts |
| `share_copy.py` | Makes a clean copy to give to someone else, without the private files and the history |
| **Keeping track** | |
| `ledger.py` | Records each step in the app's ledger, and copies it to Linear |
| `idea.py` | Which Product Owner chat an idea belongs to, and where every idea stands |
| `card.py` | Records the cards you get and your answers |
| `crew_state.py` | Whether the crew is working, wrapping up or stopped |
| `hold.py` | Work held on purpose: why, and when to look again |
| `roll_call.py` | Where everything was last saved, who has it, and what has stalled |
| `review_waiting.py` | Finds missed reviews |
| `code_score.py` | Scores a change: tested lines, complexity, copied code |
| `snapshot.py` | Reads what the crew is doing, spending and waiting on |
| **Doing the work** | |
| `save_docs.py` | Saves a design and its plan to GitHub |
| `fresh_code.py` | Gets an up-to-date copy of an app's code for the bots to read |
| `heavy_run.py` | Queues full checks, app builds and simulators, so they don't overload the computer |

</details>

The scripts need Python 3.11 or newer, with no packages to install. Run the tests with

```sh
python3 -m unittest discover -s tests
```

To change how the crew works, start with an idea in [docs/ideas.md](docs/ideas.md). The steps are at the top of [docs/decisions.md](docs/decisions.md#how-to-change-the-flow).

## License

[MIT](LICENSE). You may use, change and share it, as long as the license goes along.
