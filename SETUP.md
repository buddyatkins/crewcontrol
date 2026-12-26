# Set up the crew

From a blank Mac to eight working bots. You do the few things only you can. An AI agent in Orca does the rest.

**On a Windows PC?** Start with [Set up the crew on a Windows PC](docs/windows.md). It sends you back here for the rest. It's new, and nobody has tried it on a real PC yet.

## What you need

| | |
|---|---|
| A Mac, or a [Windows PC](docs/windows.md) | The crew works only while it's on, signed in and awake, with Orca open. Apps for iPhone, iPad and Mac need a Mac. |
| [Orca](https://orca.dev) | The app the crew lives in. |
| A Claude Max plan, or a Team premium seat | Claude does most of the work, and it uses a lot of your plan. The free plan isn't enough. |
| A GitHub account | Your apps are kept there, in private. |
| Codex (optional) | Checks the plans, and does one of the five readings of every change. Without it, another Claude does that. |
| Linear (optional) | A board where you can follow the work. |
| The crew's GitHub address | On the crew's page on GitHub, press the green **Code** button and copy the HTTPS address. Updates come through it, so a loose folder isn't enough. |

The crew also needs Python 3.11 or newer, GitHub's `gh` command and, on a Mac, Apple's developer tools. You don't have to get these first: the agent leads you through whatever is missing in step 1.

## The steps

**1. Install Claude Code and Orca.** (On a PC, the [Windows guide](docs/windows.md) has this step.)

1. Open **Terminal** on your Mac, paste this line and press Return. It installs [Claude Code](https://code.claude.com/docs/en/setup).
   ```sh
   curl -fsSL https://claude.ai/install.sh | bash
   ```
   Then paste this line too. It lets your Mac find Claude Code by its name. It shows nothing when it works.
   ```sh
   echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc
   ```
2. Open a new Terminal window, type `claude` and press Return. Sign in through the browser window that opens.
3. Install [Orca](https://orca.dev) and open it.
4. In Orca, choose **Add project**, then **Clone from URL**, and paste the crew's GitHub address. If the Mac offers to install developer tools, press Install, wait, and try again. If Orca says git is missing, type `xcode-select --install` in Terminal first.
   Were you given a private copy? Do [this](#a-private-copy) before item 4.
5. Start a Claude chat in this project and say: **"Set up the crew."**

The agent checks what's missing and gives you one thing to do at a time. It can do most installs for you if you say yes. Tell it when each step is done. If you have to close Orca on the way, open it again and go back to the same chat.

**2. Create one bot by hand.**
In Orca's sidebar, open **Bots** and choose **New bot**. Name it exactly `ProductOwner`, as one word. The agent gives you a text for **Identity**: paste it exactly as it is, because the crew knows its own bot by that line. It tells you what to choose in the other boxes too. Press **Create**.
The bot may say hello or ask you something. Don't answer it yet: the first thing it gets from you is the text in step 3.
If you see **Skip** next to New bot, don't press it: it turns bots off. If that happens, turn them on again under **Settings → Bots → Enable bots**.

**3. Let it offer the other seven.**
The agent gives you a text to paste in the ProductOwner's chat. Seven cards appear. Press **Create bot** on each one, and don't change the names.
Go back to the agent and say you're done. It gives all eight their instructions, and a list of actions that are blocked.

If you already have a bot with one of the eight names, the agent tells you. Rename yours, or let the crew have it. Nothing of yours is replaced without your yes, and its old instructions are kept.

**4. Change three settings in Orca.**

| Settings → | Setting | Change to | Why |
|---|---|---|---|
| Agents | **Keep computer awake** | On | A sleeping computer stops the crew. Keep the lid open too. |
| Chat UI | **Resume chats when usage limits reset** | Off | Otherwise work starts again without you |
| Artifacts | **Allow publishing public artifact links** | Off | So nothing is made public by accident |

A new Orca already has the next three right. If you've used Orca before, check them:

| Settings → | Setting | Should be |
|---|---|---|
| Agents | **Agent permissions** | Full access |
| AI Provider Accounts | **Switch accounts automatically** | Off. While it's on, you can't turn off the second setting above. |
| Chat UI | **Resume running chats on restart** | On |

One on the Mac itself (for a PC, see [the Windows guide](docs/windows.md#5-make-the-bots-and-the-rest)): **System Settings → General → Login Items**. Add Orca, so the crew comes back once you sign in after a power cut.

**5. Connect Linear, if you want it.**
Skip this, or do it later for each app. Each app gets its own workspace in Linear. Make one there, then connect it in Orca under **Settings → Integrations → Linear**. You can connect several. If something else is needed, the Product Owner tells you when you start the app.

**6. Give the bots their robot faces, if you like.**
They are the robots you see in crew view. The pictures are in this folder, under `crew_view/faces/`, one with each bot's name. In Orca, open a bot's settings and choose its picture there.

**7. Tell the Product Owner about your first app.**
Open a **new** chat with it and say what you want, in your own words. It asks you before it puts anything online.

## How to tell it worked

- The agent says the crew is ready. You can ask it to check again at any time.
- In a new chat, ask the Product Owner: "What can you do for me?" It answers in plain words, as your one contact.
- Say **"Show crew view"** to the agent. You get a live page with your crew at work. Before your first app, it offers a demo.

"Ready" means everything is installed. Your first app is the real test, so start small.

Who does what is in [docs/crew.md](docs/crew.md). What you can say from day to day is in the [runbook](docs/runbook.md#everyday-use).

## Later

**Updates come by themselves.** Improvements go out together, usually on Mondays, after they passed their tests. Once an hour the crew looks for such a release on GitHub. It waits for a quiet moment, a day at most. You notice nothing. If something stays in the way, the Product Owner tells you.

- **Now:** tell the agent "Update the crew."
- **Off, or on again:** tell the agent "Switch off automatic updates", or "on".
- **Good to know:** whoever looks after the crew's page on GitHub can change what your crew does on your computer. Only leave this on if you trust them.

This only works if you added the crew by its address. The old instructions are kept as a backup.

**Move to another computer.** Tell the Product Owner "wrap up" first. Then do the steps above on the new one. An app for iPhone, iPad or Mac can't go on from a PC.

| Comes along | Stays behind |
|---|---|
| The crew itself: this folder | Your chats with the bots, and what they remember |
| Your apps' code, designs and plans on GitHub | Your list of apps and their settings: `.local/` in this folder |
| Your tickets in Linear | Your approvals, your own words about each idea, and how far it got: `.crewcontrol/` in each app's folder |

To carry on with an app you already started, the last two on the right must be copied by hand. Ask the agent to follow [Moving](docs/runbook.md#moving). It's easiest when no idea is under way. Never run the crew for the same app on both computers.

**Move this folder on the same computer.** Ask the agent for this too. The bots and the regular checks have to learn the new place.

**Remove it.** Tell the Product Owner "stop now". Ask the agent to remove the crew's automations. Then delete the eight bots in Orca, and this folder. Your apps, GitHub and Linear stay as they are.

## A private copy

If the crew's address is private, your computer has to be signed in to GitHub before you can get it. On a PC, the Windows guide has done that already. On a Mac, get the file that ends in `_macOS_universal.pkg` from [this page](https://github.com/cli/cli/releases/latest) and open it. Then type `gh auth login` in Terminal and answer: GitHub.com, HTTPS, Yes, Login with a web browser.

## What to know before you start

- **An app you already have** needs a developer who owns it and has stopped other work on it. [Taking it over](takeover/GUIDE.md) needs its code on GitHub, with no submodules and a main branch that isn't `develop`, and only tasks in Linear come along. This part is new and hasn't been used on a real app yet.
- **While it's off, nobody watches your live app.** That goes for a sleeping computer too.
- **It acts as you.** Everything the bots do on GitHub and Linear carries your name.
- **The bots have full access to your computer.** The list of blocked actions catches slips. It isn't a security wall.
- **Putting an app online usually costs money each month,** paid to a hosting company. The crew asks before anything costs money. Until your app is online, you see pictures, not a working link.
- **The limits on spending your Claude plan are instructions, for now.** The bots check them before they act, but Orca doesn't enforce them yet.
- **The record of your approvals is only on this computer.** If the computer is lost, so is the record.
- **GitHub may want a paid plan** to protect the main version of a private app.
- **Not everything has been tried for real.** The crew hasn't run on a real Windows PC yet. Building and checking a small feature has. Going live, power cuts, stopping and starting, bugs and cancelling have only been reviewed and simulated.
