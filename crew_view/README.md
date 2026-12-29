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
| `./crew-view phone` | Lets your iPhone watch too. See below. |
| `./crew-view demo` | An invented crew at work. Nothing in it is real. |

The page keeps running in the background until you stop it or the computer restarts. It never starts by itself. After an update of the crew, run `./crew-view` again: it then shows the newest version.

Only this computer can open the page, unless you switch on watching from your iPhone. For an agent: add `--json` to any of these.

**On a Windows PC** (new, not tried on a real one yet) it opens in the browser of Windows. If it doesn't, open the address yourself. The page may stop when Ubuntu goes quiet: start it again. Watching from an iPhone and the three dials only work on a Mac.

## On your iPhone

1. Ask an agent: **"Show crew view on my iPhone."** Or type `./crew-view phone --open`. A page with a code opens on this Mac.
2. Open the iPhone's Camera, point it at the code and tap the link.
3. To keep it: in Safari, tap the button left of the address, then Share, View More and **Add to Home Screen**. On an older iPhone, Share is at the bottom of the screen. It then opens like an app.

- **It only shows.** Chats and questions open on your Mac. The iPhone shows the Now view, without Project.
- **Your Mac has to be on and awake,** with crew view running. After a restart of the Mac, start crew view again. The link and the icon stay the same.
- **At home,** the iPhone has to be on the same Wi-Fi as the Mac.
- **Away from home,** you need Tailscale, a separate app that connects your own devices privately. Install it on the Mac and the iPhone, and sign in to the same account on both. Then open the code page again: it shows a second code that works anywhere. This part hasn't been tried with a real Tailscale yet.
- **Keep the link to yourself.** Whoever has it and can reach your Mac can watch. At home the page isn't encrypted, so use it on Wi-Fi you trust.
- **To end it,** type `./crew-view phone off`. The old link never works again.

## What a robot runs on

**The mark on its shoulder** is Claude's or ChatGPT's: whose model does the work.

**Its tool** shows how strong that model is set. Low is the plain tool, medium a better one, high the best.

| Robot | Low | Medium | High |
|---|---|---|---|
| Product Owner | A paddle | In a frame | With a rosette |
| Designer | A fine brush | A wide one | A huge one with three colours |
| Architect | A plan of a house | Of offices | Of a castle |
| Project Manager | A sign | With an arrow | With two arrows |
| Builder | A hammer | A big one with two faces | A rocket hammer. It flares up with every blow |
| Builder with fresh eyes | A flame | A big one | A blaze with sparks |
| Reviewer | No pile | A pile of paper beside it | A tower of paper |
| Release | A flag | A bigger one | A giant one |
| Monitor | A lamp, or a small telescope | With rays, or a bigger telescope | A full beam, or the biggest telescope |

A Builder and a Reviewer go by the level of their ticket, so two Builders can hold different hammers. With the easy team first (`step_up`), a Builder goes by its team instead. The others go by their own setting. The Reviewer's pile only shows while it works. Point at a robot to read exactly what it runs on.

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

## How busy the Mac is

The three dials beside the spend are the Mac's processor, memory and disk, in that order. Point at them to see the last hour. On the iPhone, tap them: they show the Mac, not the phone.

| A red dial | It means |
|---|---|
| Processor | At 95% or more for ten minutes. Work goes on, but slower. |
| Memory | The Mac itself says it's running short. Closing a big app helps. |
| Disk | Less than 20 GB free |

A dial can be almost full without being red. That's normal for memory, and for the processor during a build. The hour starts when crew view starts, and has a hole where the Mac slept. In a narrow window the dials are left out.

## Working, quiet, paused, stale

| | |
|---|---|
| Working | Someone is busy with it now |
| Quiet | No sign of life for 10 minutes. That can be fine, such as during a long test. |
| Paused | The crew holds it on purpose. The page says why and since when. "Overdue" means it takes longer than planned, and whoever paused it is reminded. Two hours later it counts as usual again. |
| Stale | It has taken too long without progress. The crew chases it by itself. You can open the chat to see why. |

Work that waits for you, for its turn or for other work is none of these. The page says what it waits for. While the crew is stopped, nothing is stale.

## When something is missing

The page keeps showing the last thing it knew, and says what it can't read.

| It says | Do this |
|---|---|
| Orca isn't answering | Open Orca. The page picks it up by itself. |
| Orca or GitHub isn't installed or can't be found | Ask an agent: "Set up the crew." It finds what's missing. |
| GitHub isn't signed in | In a terminal (on a PC, the Ubuntu window), type `gh auth login` and follow it |
| Too many requests to Linear | Nothing. It waits at least 15 minutes and tries again. |
| Linear isn't connected | In Orca: Settings → Integrations → Linear. The page looks again within 15 minutes. |
| The app hasn't been added to Orca, or isn't on GitHub yet | Nothing, while the app is still being set up |
| A mistake in the settings | Ask an agent to correct it. The message says where it is. |
| The page lost its connection | Run `./crew-view` again |
| The iPhone can't reach your Mac | Wake the Mac, check that both are on the same Wi-Fi, and run `./crew-view` again |
| There are no apps yet | Tell the Product Owner about your first app. Until then, try the demo. |

An app without GitHub or Linear is fine. The page then leaves those out.

If the page doesn't start, the reason is in `.local/crew-view/`, in the file that ends in `.log`.
