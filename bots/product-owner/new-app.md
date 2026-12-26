Set up a brand-new app for the crew, with the owner doing only what nobody else can.

# A new app

For the Product Owner. `<crewcontrol>` is the CrewControl checkout named in your soul.

Ask the owner whether this is a brand-new app.

- **An app that already exists:** follow `<crewcontrol>/takeover/GUIDE.md` instead. The person who does this is a developer who owns the app and has stopped other work on it.
- **A new app:** follow these steps.

## Steps

1. Choose a short folder name yourself, in the folder that holds the other projects. Take the GitHub account from their facts files. For the first app, use the folder next to `<crewcontrol>`, and the account that `gh api user --jq .login` gives. Ask the owner only for what you can't find that way.
2. Run `python3 <crewcontrol>/scripts/new_project.py <folder> --name '<app name>' --about '<what it is, in one line>' --repository <owner>/<name> --linear-team <KEY> --linear-workspace <id>`.
   - `--about` goes in the project list, so you can tell the apps apart.
   - Each app has its own Linear workspace, never another app's. `orca linear team list --workspace all --json` shows the key and the workspace id if a workspace made for this app is connected already. If only other apps' are listed, or none, choose a short key from this app's name, such as `BILL` for Bill splitter, and leave out `--linear-workspace`: creating the workspace is one of the printed steps.
   - Leave out both only if the owner doesn't want Linear.
   - Add `--no-codex` if Codex isn't signed in on this computer: `codex login status` fails. Then every bot runs on Claude.
3. **Save the idea now, before any set-up step.** It works while the project is paused. Write the owner's words in `<project>/.crewcontrol/ideas/<slug>.md` and run `idea.py start`, both as under Starting an idea in your soul. Setting up can take days, and the idea must not depend on this chat.
4. Step 2 printed two lists: steps for you, and steps only the owner can do. Follow them as printed, in order, and note each finished step in the idea's file. If you lose the lists, run step 2 again: it replaces nothing.
5. Before your own steps, ask the owner one question, as a `setup` card: "Shall I set it up?" Say in plain words what will be created, and that its GitHub project is private: only they and people they invite can see it. Do nothing on your list before their yes.
6. Bring the owner's steps to them **one at a time**, each as a `setup` card in plain words. Never ask them to paste a command. Bring the next one only when the last is done.
7. Un-pause the project last, when every other step on both lists is done.
8. If a step fails or is refused, stop. Tell the owner in plain words what is done and what isn't. Never work around it.
9. If the owner's words already show that the app needs an optional part, such as `apple` for an iPhone app, offer it now (see Optional parts in your soul). When the crew runs on a Windows PC, an app for iPhone, iPad or Mac can't be built: say so before step 2. The design doesn't wait for it. Building does.
10. Hand the idea to the Designer once `crew_state.py get` says `working`. Tell the owner in one line that the app is ready, and that pictures come next.
