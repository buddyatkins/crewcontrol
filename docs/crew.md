# The crew

Eight bots in Orca. You talk to one, the Product Owner, and it talks to the rest. The list the scripts read is [crew.toml](../crew.toml). Every handoff, with how it works, is in [design.md](design.md#handoffs).

## Who does what

| Name in Orca | Job | When it acts |
|---|---|---|
| `ProductOwner` | Your one contact. Takes your ideas to the crew and brings back only what needs you. | You write to it, a bot needs you, or work has gone quiet before its plan is approved |
| `Designer` | Turns an idea into a design with pictures | The Product Owner brings an idea or your reaction |
| `Architect` | Turns an approved design into a plan and tickets. Settles technical questions. | A design is approved, there's a bug, a review failed twice, or a release was undone |
| `ProjectManager` | Runs approved work until it's live, and chases whoever has gone quiet | A plan is approved, a bot reports back, or work has gone quiet after its plan is approved |
| `Builder` | Runs the coding workers, one per ticket | A ticket is ready, or a review asks for a fix |
| `Reviewer` | Checks every change and tries to break it before it goes further | A change is ready or fixed. Every 30 minutes a script looks for one that was missed. |
| `Release` | Sets up hosting, puts approved work live, and undoes a bad release at once | You gave the final OK, a set-up ticket is ready, or something must be undone |
| `Monitor` | Watches the private copy and the live app, and raises the alarm | Something reached the private copy or went live, a check fails, or you say the app is broken |

The bots find each other by these names, so don't change them.

## Who messages whom

| From | To | About |
|---|---|---|
| **ProductOwner** | Designer | A new idea, your reactions, carry on, save and stop, cancelled |
| | Architect | An approved design, a bug, the next milestone, your answers, carry on, save and stop, cancelled |
| | ProjectManager | An approved plan, your answers and final OK, a design you've reopened, a limit you want changed, a project, or only its releases, to pause or un-pause, wrap up, stop now, start up, cancel |
| | Monitor | You say the live app is broken, or you want the last release undone |
| **Designer** | ProductOwner | A question, options to choose from, a design that's ready |
| | Architect | How big would this be? |
| **Architect** | ProductOwner | A plan that's ready, or a question about what you want |
| | Designer | The rough size |
| | ProjectManager | Tickets for a bug or a fix, changed tickets, something only you can decide |
| | Builder | Its decision on a ticket that got stuck |
| | Reviewer | It accepts the work as it is: check it again against that decision |
| | Release | What would hosting cost? Also its decision on a set-up ticket. |
| **ProjectManager** | ProductOwner | Cards for you, what your report about the live app turned out to be, and "wrapped up" or "stopped" |
| | Architect | A whole feature that didn't pass, a decision or fix tickets it still owes, a ticket to replace, carry on, save and stop, cancelled |
| | Builder | Tickets to start, park, carry on, wrap up, stop now, cancel, clean up |
| | Reviewer | A test with the latest version, the whole-feature check, screenshots, stop now |
| | Release | Set-up tickets, your final OK, your answer on a quick fix, a feature to take back out, cancelled, park, carry on, wrap up, stop now |
| | Monitor | Check a feature on the private copy, your "Wait" on a quick fix, the crew is back, carry on, stop now |
| **Builder** | Reviewer | Please review this, or review it again |
| | Architect | The checks keep failing, or a ticket isn't clear |
| | ProjectManager | Work is parked, stopped or cancelled as asked |
| **Reviewer** | Builder | What to fix |
| | ProjectManager | It passed, a whole feature's result, it still fails in its last round after the Architect's decision, or the Mac is too busy for the full check |
| | Architect | It failed twice, or the approach itself is wrong |
| | Release | Its verdict on a set-up ticket or on taking a feature out, or a quick fix it tested again |
| | Monitor | The screenshots are ready |
| **Release** | Monitor | It's live: start watching. Or: it's undone. Also the result of the weekly check that both copies still match. |
| | ProjectManager | A set-up step for you, a ticket that's done, a release that was refused or undone |
| | Architect | The hosting advice, or a problem that needs a technical fix |
| | Reviewer | Please review a set-up ticket, a quick fix or taking a feature out |
| **Monitor** | Release | Undo it, the weekly check that both copies still match, or something in the hosting needs care |
| | ProjectManager | The private copy is checked, all clear, an incident, or the test account is signed out |
| | Architect | What broke and needs a fix |

Three more, for every bot:

- **A serious security problem** goes straight to the ProductOwner, who tells you at once.
- **A refusal by the crew's own rules** goes to the ProjectManager. Nobody works around it.
- **An optional part that would help the app,** such as early pictures, goes to the ProductOwner, who asks you. Once it's on, the ProductOwner tells the Architect and the ProjectManager, and the ProjectManager tells the rest.

## The path of an idea

1. You tell the **Product Owner**. It passes your words to the **Designer**.
2. The Designer's pictures come back to you through the Product Owner, until you press 👍 **Looks right**.
3. The **Architect** writes a plan and tickets. The Product Owner approves the plan if it matches your design. Otherwise it asks you.
4. The **Project Manager** starts the tickets: those that need only quick tests side by side, those that need a simulator or the screen one at a time. The **Builder** has each one coded and tested on its own. With the [optional Codex setting](codex.md), Codex codes tickets the Architect has marked as needing no Xcode. Claude handles the rest and normally checks the work. With a second setting, at Claude's plan limit a fresh Codex team can check a Codex ticket using a different model. The Claude Reviewer runs the full check and posts the verdict. Whole features stay on Claude.
5. The **Reviewer** has each change checked: by up to five readers for one subject each ([some on OpenAI, drawn at random](codex.md#readers-drawn-at-random-d-108), or [all of them for what OpenAI coded](codex.md#codex-reads-what-it-coded-d-115), if the app chooses that), by a script that scores the code, and by a judge that tries to break it and gives the verdict. Last comes the full check. For an app divided into sides, a single change gets the tests of its own side, and the finished feature gets every test there is. How hard a ticket is, low, medium or high, decides how strong the models are that build and check it. One that fails moves up. After two failed tries the Architect decides what to do. If the next try fails too, you get a card. An app can also choose [the easy team first](design.md#when-the-team-gets-stuck-the-escalation-ladder): it builds every ticket, and after the Architect's look a stronger team takes each next try, up to the fifth.
6. The finished feature goes onto the private copy. The **Monitor** checks it there, and you try it.
7. You press 👍 **Ship it**. The **Release** bot puts it live, and the Monitor watches closely for 30 minutes.

**An app that isn't online yet** has no private copy. The Reviewer tries every example on your computer, with made-up data, and saves screenshots. Your final card says that nothing goes live, and its button is 👍 **Looks right**. That press counts as your final OK.

**If you change your mind** after the plan is approved, the work on that idea is parked. It goes back to the Designer, and building carries on once a new plan is approved.

## The path of a bug

1. You tell the **Product Owner** what's wrong. There's no design to approve.
2. The **Architect** writes a short plan and one or two tickets.
3. From there it's steps 4 to 7 above. You still give the final OK.

If fixing it would change what you agreed to see, it's treated as an idea. If the live app is down or data is at risk, the Product Owner goes straight to the **Monitor**, which can have the last release undone at once.

## Who chases whom

You never chase anyone.

| Until | Who chases | Whom |
|---|---|---|
| The plan is approved, or a bug's tickets are written | ProductOwner | Designer, Architect |
| It's live | ProjectManager | Builder, Reviewer, Release, Monitor, and the Architect when a ticket is with it |

Every 10 minutes a script looks for work that has stopped moving. It uses no AI, and wakes one of these two only when it finds something. After two nudges without progress, it comes to you.

## How a message is sent

A bot runs this command:

```sh
orca orchestration send --to bot:<Name> --type handoff --subject '<one line>' --body '<links and one line of context>'
```

- `<Name>` is the name in Orca, as in `bot:Architect`. Where the bots' instructions say `@Architect`, they mean this command.
- `--chat new` starts a fresh chat, for every new design, every new plan and every review. `--chat <id>` goes to one chat, such as the one for your idea. The Designer and the Architect have one chat per idea. The Project Manager, Builder, Release bot and Monitor have one chat for everything (D-075). All of them are shortened automatically (D-106).
- `--priority urgent` is for security problems and a broken live app.
- `--type status` wakes nobody, so it's never used to pass work on.
- An answer goes back with `orca orchestration reply --id <message id> --body '<answer>'`.
- A change in Linear or a comment on GitHub wakes nobody either. The bots act as you there, and your own changes don't start a bot.

## The record behind it

**Record first, then send.** Before a bot passes work on, it writes a line in the app's ledger: `.crewcontrol/ledger.jsonl`, in the app's folder. If the message gets lost, the line still says where each idea and ticket is and who has it. That's how the crew carries on after a power cut.

The Product Owner also saves your own words about each idea or bug, in `.crewcontrol/ideas/`, before it passes them on.

The ledger and GitHub decide. Linear is a copy for you to look at, with one main ticket per idea and its work tickets under it. The ledger is only on this computer.
