# Crew view

![The Now view, showing the invented demo](preview.png)

A live page that shows what your crew is doing. Watching it uses no AI, and it only reads. A click can open a chat in Orca, and nothing else.

- **Now**: every piece of work and who has it, from Build to Merge, and the feature on its way to your users.
- **Project**: every feature, what's done and what comes next.
- **What needs you**: the questions the crew has for you.

## Start and stop

Ask an agent in the CrewControl project: **"Show crew view."** Or type this in a terminal, in the CrewControl folder:

| | |
|---|---|
| `./crew-view` | Starts the page and prints its address. If it's running already, it only prints the address. |
| `./crew-view "Bill splitter"` | The same, when you have more than one app. Part of the name is enough. |
| `./crew-view --open` | Also opens it in your browser |
| `./crew-view status` | Which pages are running |
| `./crew-view stop` | Stops them all. Add an app's name to stop one. |
| `./crew-view demo` | An invented crew at work. Nothing in it is real. |

The page keeps running in the background until you stop it or the Mac restarts. It never starts by itself. After an update of the crew, run `./crew-view` again: it then shows the newest version.

Only this Mac can open the page. For an agent: add `--json` to any of these.

## The Originals

Once in a while a ticket meets a wind-up robot with a key in its back. That's one of the Originals, the rare fourth robot of each job. It does the same work as the others. To see them, add `?rare` to the page's address: `http://127.0.0.1:8379/?rare`, with your own page's number.

Every few minutes a busy robot also does something unexpected for a few seconds, then carries on. It means nothing about the work. To see it happen often, add `?antics`, or `?rare&antics` for both.

## The five little inspectors

Beside the Reviewer stand its readers, small robots that each check one subject.

| You see | It means |
|---|---|
| On the left, playing, yellow light | Still reading |
| On the right, green light | Found nothing that has to be fixed |
| On the right, red light, holding a paper | Found a problem, and queues at the Reviewer's desk |
| The Reviewer bent over a paper on its desk, with a magnifying glass | It's checking whether that problem is real. The one who brought it acts it out, and its words show. The papers take turns until the Reviewer has decided, which can take a while. |
| On the right, no colour | Finished, but the page doesn't know how it went |
| Red ones running back along the line | The ticket goes back, and they bring the builder the note |

Under the title it says how far the review is, such as "Checking 2 claims". A red light isn't a failed review: only the Reviewer decides that.

Point at one to see which it is. Not every change needs all five.

## Working, quiet, stale

| | |
|---|---|
| Working | Someone is busy with it now |
| Quiet | No sign of life for 10 minutes. That can be fine, such as during a long test. |
| Stale | It has taken too long without progress. The crew chases it by itself. You can open the chat to see why. |

Work that waits for you, for its turn or for other work is none of these. The page says what it waits for. While the crew is stopped, nothing is stale.

## When something is missing

The page keeps showing the last thing it knew, and says what it can't read.

| It says | Do this |
|---|---|
| Orca isn't answering | Open Orca. The page picks it up by itself. |
| Orca or GitHub isn't installed or can't be found | Ask an agent: "Set up the crew." It finds what's missing. |
| GitHub isn't signed in | In a terminal, type `gh auth login` and follow it |
| Too many requests to Linear | Nothing. It waits at least 15 minutes and tries again. |
| Linear isn't connected | In Orca: Settings → Integrations → Linear. The page looks again within 15 minutes. |
| The app hasn't been added to Orca, or isn't on GitHub yet | Nothing, while the app is still being set up |
| A mistake in the settings | Ask an agent to correct it. The message says where it is. |
| The page lost its connection | Run `./crew-view` again |
| There are no apps yet | Tell the Product Owner about your first app. Until then, try the demo. |

An app without GitHub or Linear is fine. The page then leaves those out.

If the page doesn't start, the reason is in `.local/crew-view/`, in the file that ends in `.log`.
