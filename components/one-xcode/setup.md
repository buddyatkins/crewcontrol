Switch on the lock that lets one agent at a time use Xcode.

# Setting up: one agent at a time in Xcode

**Only on a Mac,** like Xcode itself.

**Say this to the owner first,** in plain words:

- It covers the whole Mac, also the crew's work on other apps. Only one app can use it.
- While an agent has its turn, a build of their own in one of the crew's workspaces of this app is stopped. Their own folder of the app isn't touched.
- macOS may say once that a background item was added. That's part of the lock.
- The crew has to be quiet for a few minutes, so it's a "Wrap up" first and a "Start up" after.
- It is new, and it was made for one app on one Mac.

**Before it can be switched on:**

1. The Architect writes for the app's `facts.json` which checks need Xcode, and the commands that may run with it: `checks.xcode` and `checks.with_xcode`, as in `<crewcontrol>/takeover/survey.md`. An app without checks on this Mac can't have the lock. The Release bot puts them in.
2. No role in the profile runs on Codex. A reader on Codex gets a Claude model under `[models.with_xcode_lock]`, as in `<crewcontrol>/examples/profile.toml`.
3. Record the owner's yes: `python3 <crewcontrol>/scripts/components.py set <profile> one-xcode agreed`.
4. The crew is wrapped up.

**The owner's part.** The bots can't do this themselves, because the lock closes around them. Ask the owner to open a new chat in the CrewControl folder, and to paste "Switch on the Xcode lock for <app name>".

**That chat's part:** the workspaces folder is the app's own one in `~/orca/workspaces`.

1. `python3 <crewcontrol>/xcode_turn/switch.py look <profile> --workspaces <folder>` changes nothing and names what is in the way. Sort that out, and look again until nothing is.
2. `python3 <crewcontrol>/xcode_turn/switch.py on <profile> --workspaces <folder>`.
3. **Check it:** `python3 <crewcontrol>/xcode_turn/switch.py try <profile> --workspaces <folder>`. If anything fails, `python3 <crewcontrol>/xcode_turn/switch.py off`, and say what failed.
4. **Other apps on this Mac:** run one browser test or build of each, and see that it still works.
5. **Record it:** `python3 <crewcontrol>/scripts/components.py set <profile> one-xcode on`. The script refuses that while the lock isn't there.
6. Tell the owner that it's done, and to say "Start up" to the Product Owner.

**Turning it off:** wrap up, then in a chat in the CrewControl folder `python3 <crewcontrol>/xcode_turn/switch.py off`, then record `no`. `checks.with_xcode` can come out of the facts after that, not before.
