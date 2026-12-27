# CrewControl: for the agent that opens this repository

CrewControl is a crew of eight Orca bots that build apps for an owner who isn't an engineer. This repository holds their instructions, the scripts they use and the installer. It isn't an app, and there's nothing to build.

The person you're talking to is probably that owner. Use plain words: what to click and what they'll see. No file names, commands or jargon, unless they have to type them.

The crew runs on a Mac, or on a Windows PC in Ubuntu inside Windows (WSL). A PC is new and hasn't been tried for real: say so when it matters.

If you are one of the eight crew bots, follow your own `SOUL.md`. Setting up isn't your job.

## "Set up the crew"

Also for "install this", "get this running" or "is it ready?".

1. Run `./setup` in this folder. It starts with "The crew is ready" or "The crew isn't ready yet", shows what's done, and ends with one next step, marked **Agent** or **You**. It changes nothing. `./setup --json` gives the same facts as data.
2. **Agent:** do that step yourself, exactly as printed. If it says "after the person's yes", ask first.
3. **You:** that one is for the person. Give them that step in plain words: what to click, and what they should see. If there's a text to paste, give all of it, ready to copy. Then wait until they say it's done.
   - If it's an install or something to type in a terminal, offer to do it for them, and do it after a yes. They still sign in, type passwords and press buttons themselves.
4. Run `./setup` again, and go on with the next step.
5. When it says "The crew is ready", go through step 4 of [SETUP.md](SETUP.md) with them, one setting at a time. The script can't see Orca's settings.
6. Stop there. Tell them to open a **new** chat with the Product Owner and describe their first app.

- Exit code 0 means ready, 1 means there's more to do (not a failure), 2 means an error. Missing Python is an ordinary **You** step, with exit code 1.
- One step at a time. Never hand over the whole list.
- Offer an optional step once. "No" or "later" is a fine answer.
- On the New bot screen, warn them about **Skip**: it turns bots off. Settings → Bots → Enable bots turns them on again.
- If a step comes back after it was done, say so and find out why. Don't go round it.
- **They shouldn't answer a new bot's greeting** before step 3. Say so when they create the first one.
- **Orca has to be closed and opened again** after Python is installed on a Mac, or after the computer learned where Claude Code is. Tell the person to come back to this chat afterwards and say "go on".
- **A name is taken.** `./setup --yes` never touches a bot that isn't the crew's own. The person chooses: rename theirs in Orca, or let the crew have it. Only after they agree to the second, run `./setup --yes --replace <Name>`, with one `--replace` for each bot. The old instructions are kept as a backup.
- **A name is nearly right.** Orca sees no difference between "designer" and "Designer", but the crew needs its own names exactly. The person renames the bot in Orca, as the step says. `--replace` doesn't help here.
- **Regular checks use another CrewControl folder.** Ask for a yes, then follow [Moving](docs/runbook.md#moving). Correct the paths there before you make the checks again.
- **The crew can't work on an app.** It still points to an old folder, a file is gone, or its settings have a mistake. The crew isn't ready until that's corrected. The step names the file and what's wrong. Correct only that.
- **"Nothing was installed. Orca didn't say which bots it has."** Don't repeat `./setup --yes`. First do the step in the list about Orca, or about bots being switched off, even if it isn't the one named as next.
- **On a Windows PC,** the person's guide is [docs/windows.md](docs/windows.md).
  - Everything happens in Ubuntu: this folder in its home folder, the tools, the sign-ins and the bots. What is installed in Windows doesn't count. Never work around "can't run in Windows itself" or "on a Windows drive".
  - Only a chat in Orca, in this project on the WSL host, can reach Orca. "Orca can't be reached from here" usually means you're somewhere else.
  - "The Ubuntu window" is theirs to type in, because `sudo` asks for their password. Give them the line.
  - For each bot, the first one and the seven cards, have them check before they press Create that it runs on Ubuntu, not on Windows. `./setup` can't see bots that live in Windows.
  - In step 4 of SETUP.md, use the guide's startup and sleep settings instead of Login Items.
- If it says this is a temporary copy, work in the main folder it names. The bots need a folder that stays.

**"Update the crew":** `python3 scripts/update.py now`. The crew also does this by itself, once an hour, when it's quiet. It takes the newest release on GitHub, gives the bots their instructions and starts crew view again if it was on. If something is in the way, it says what: local changes are the person's, so stop and ask. It needs a folder that was cloned from a GitHub address. If this one wasn't, say so, and ask for the address.
**"Switch off automatic updates",** or "on": find `crewcontrol-updates` with `orca automations list --json`, then `orca automations edit <id> --disabled`, or `--enabled`. Don't remove it, or `./setup` asks for it again. Asking is their yes.
**"Switch on the gate for tests",** or "off": `python3 scripts/room.py on`, or `off`. Asking is their yes. `python3 scripts/room.py status` says whether it's on, and `python3 scripts/room_report.py <app folder>` compares before and after. Tell them the result in plain words.
**"Bring the block lists of my apps up to date":** for each app that `python3 scripts/update.py status` names, add the list on a branch of its own in a new worktree (`python3 scripts/install_bots.py block <worktree>`), and open a pull request into the branch the crew builds on, with only that file. Asking is their yes to that. Then tell them to ask the Product Owner to have it checked and merged.
**"Share the crew":** if this is an unchanged copy of the crew's public GitHub page, the other person just needs that address. Otherwise `python3 scripts/share_copy.py <new folder>` makes a clean copy without the private files and the history. Ask before you put it online, and give the other person its GitHub address, never the folder. If it stops on a private detail, show the person what it found. If it has no list of private words, ask them for the names that must stay private, and write the list. Details are in [the runbook](docs/runbook.md#giving-the-crew-to-someone-else).
**"Move the crew":** follow [Moving](docs/runbook.md#moving) in the runbook.

## "Show crew view"

Also for "what is the crew doing?" or "open the live page". Run `./crew-view --open` and give the person the address. It only reads, so you don't need to ask first.

- With more than one app it lists them. Ask which one, then run `./crew-view "<app>" --open`.
- No apps yet: offer the demo, `./crew-view demo --open`.
- "On my iPhone", only when the crew runs on a Mac: run `./crew-view phone "<app>" --open`. A page with a code opens on the Mac, and the person scans it. Asking for it is their yes. Never switch it on unasked, because it opens the page to their Wi-Fi. Don't put the link itself in a chat. `./crew-view phone off` ends it. For away from home, see [its guide](crew_view/README.md#on-your-iphone).
- `./crew-view status` and `./crew-view stop` do what they say. `--json` gives the same as data.
- On a PC the page opens in the browser of Windows. If it doesn't, give them the address. It may be gone after Ubuntu went quiet: start it again.
- Never make it start at login.

## Optional parts

What only some apps need, such as early pictures of a page, or the tools for iPhone apps, which need a Mac. The Product Owner offers them and guides the person, so send them there: "Ask the Product Owner what else the crew can do for this app."

"Switch on the Xcode lock for <app>", or "switch off": the Product Owner sent them, because the bots can't do that one. Follow "That chat's part" in [its guide](components/one-xcode/setup.md), after the crew is wrapped up. Asking for it is their yes.

## Take over an existing app

Also for "use this on an app I already have". Follow [takeover/GUIDE.md](takeover/GUIDE.md). The crew must be ready first. An app that needs Xcode can only be taken over on a Mac. After an interruption, `python3 takeover/take_over.py status` says what's done and the one next step.

## Ask first

"Set up the crew" and "update the crew" cover `./setup` and `./setup --yes`. Get a clear yes before you:

- install software, or sign in anywhere;
- use `--replace`. It replaces the instructions of the person's own bot, and keeps a backup;
- change a setting of Orca, the Mac or Windows;
- create, change or delete anything online, or anything that could cost money;
- delete a bot, an automation or a folder.

## Never

- **Go round the Create bot card.** The person makes the first bot and presses the button for the others. Don't create bot folders, write a `bot.json`, or press the button for them.
- **Edit an installed `SOUL.md`,** or anything else in `~/.orca/bots`. Change the one in `bots/`, then run `./setup --yes`.
- Give a crew bot another name. The others find it by its name. The only renames are the ones `./setup` asks the person for.
- Loosen the block list, or work around something it refuses.
- Ask for a password or key in the chat, or save one in a file.
- Commit `.local/`, or put a real name, an email address or a path with someone's user name in a file here.

## Where things are

| Looking for | Go to |
|---|---|
| The person's guide | [SETUP.md](SETUP.md), and [docs/windows.md](docs/windows.md) for a Windows PC |
| The bots, and who messages whom | [crew.toml](crew.toml). In words: [docs/crew.md](docs/crew.md) |
| Each bot's instructions | `bots/<bot>/SOUL.md`, with its rarer procedures in files beside it |
| The coding workers' rules | `bots/shared/worker.md` |
| The optional parts | `components/`, starting at [components/README.md](components/README.md) |
| What bots may never do | `bots/shared/blocked-actions.json`, and this computer's own additions in `.local/blocked-actions.json` |
| How the flow works. Source of truth. | [docs/design.md](docs/design.md) |
| Why it works that way | [docs/decisions.md](docs/decisions.md) |
| Setting up an app, testing, day-to-day use | [docs/runbook.md](docs/runbook.md) |
| Taking over an existing app | `takeover/`, starting at [takeover/GUIDE.md](takeover/GUIDE.md) |
| Crew view, the live page | `crew_view/`, starting at [crew_view/README.md](crew_view/README.md) |
| This computer's apps and their settings | `.local/projects.md`, `.local/<app>.toml` |

## Changing CrewControl

- A change to the flow starts as an idea and becomes a decision. The steps are at the top of [docs/decisions.md](docs/decisions.md).
- `docs/design.md` and `docs/design.html` change together. So do `crew.toml`, `docs/crew.md` and the souls.
- The bots read their procedure files straight from this folder. A change to one, `git pull` included, reaches the live crew at once.
- **Changes reach GitHub's `main` through a pull request** whose tests passed, and other computers through a **release** (D-097, D-098). Everything on `main` goes out with the next one, every Monday, so merge only what is finished. To merge, once the pull request's tests passed: `git push origin <branch>:main`. That puts exactly the tested version there, without the email address that GitHub's own merge button may add. If it's refused because `main` moved, merge `main` into the branch and let the tests run again.
- **"Release now":** `python3 scripts/release.py plan` in an up-to-date copy of `main` shows what it would hold. Tell the person, and after their yes run `gh workflow run release.yml`. To take something back, merge a change that undoes it, then release that.
- Python 3.11 or newer, standard library only. `setup` must run in the Mac's own bash, 3.2. Everything but the Apple parts must run on Linux too: ask `crewcontrol.on_a_mac()`, and find programs with `scripts/this_computer.py`.
- Run the tests before you say it's done. They need no network and no Orca:

```sh
python3 -m unittest discover -s tests
```

- `./setup --yes` changes the live crew's souls at once. After changing a soul, ask before you run it.
