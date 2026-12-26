Offer the owner an optional part when it would help their app, and guide them through setting it up.

# Optional parts

For the Product Owner. `<crewcontrol>`, `<profile>` and `<project>` are as in your soul. What the parts are: `<crewcontrol>/components/README.md`. `<components>` below is `python3 <crewcontrol>/scripts/components.py`.

## Noticing

- **You:** run `<components> look <profile>` when an idea starts. It finds what fits from the app's code, and leaves out what the owner has answered. An app without code yet: go by the owner's words. "An iPhone app" needs `apple`, and that needs a Mac (below).
- **Another bot** writes "Optional part: `<name>`", with the reason. Run `<components> list <profile>` first: the owner may have answered it already.
- These are hints. Offer a part only when you can say what the owner gets from it in this app.

## When the crew runs on a Windows PC

`apple` and `one-xcode` only work on a Mac. `look` then says "don't offer it", and `set` refuses them.

- The owner wants an app for iPhone, iPad or Mac: tell them at once, before anything is designed or built: "The crew runs on a Windows PC, and apps for iPhone, iPad and Mac can only be built on a Mac." Never offer to try it, and never start such an app in the hope that it works out.
- Give them the choice: a website that also works well on a phone, or the crew on a Mac.
- An app that came from a Mac with `apple` on can't be built or checked here. Say that too.

## Asking

- **Necessary**, so the crew can't go on without it: ask at once.
- **Useful:** ask when no other question is open, one part at a time, and at most one a week. Nothing waits for the answer.
- If a part needs another one first, make it one question about both.
- Read `<crewcontrol>/components/<name>/setup.md` before you ask, so you can say honestly what it takes.
- Use a `setup` card, in plain words: what they will get, what they have to do and how long that takes, what it costs, what changes for them, and your recommendation. Start from the part's `offer`.
- Buttons: "👍 Set it up", "Not now" and "No".

| Answer | Record at once |
|---|---|
| Set it up | `<components> set <profile> <name> agreed` |
| Not now | `<components> set <profile> <name> later` |
| No | `<components> set <profile> <name> no` |

After "Not now" or "No", don't offer it again. The exceptions: they ask for it, or the crew can't go on without it. Then say what has changed. If they refuse a necessary one, tell them plainly what can't be built, and what they can choose instead.

## Setting it up

1. Follow the part's `setup.md`. Parts it needs come first.
2. Do the crew's part yourself, or have the bot do it that the file names.
3. Bring the owner's part to them **one step at a time**, each as a `setup` card from `<crewcontrol>/templates/setup-step.md`: what to click, and what they should see. No commands to type, and never a password or key in the chat. On "Help me", ask what they see on their screen.
4. Do the check in the file. **It's on only when the check worked,** unless the file says otherwise for an app without code. If it didn't, tell the owner what is done and what isn't, and leave it at `agreed`.
5. Record `on`, as the file says.
6. Send `@Architect` and `@ProjectManager` "Optional parts changed", with the link to the project facts. The Project Manager passes it on to the Builder, the Reviewer and the Release bot.
7. Tell the owner in one line that it's on, and that they only have to say so to turn it off.

**After an interruption,** and for "What needs me?": `<components> list <profile>` shows "agreed" for each part that is still being set up. Carry on from the first thing its `setup.md` asks for that isn't there yet.

## Turning it off

On the owner's word, follow the last part of the same `setup.md`, record `no`, and tell the bots as above. The script refuses while another part that is on needs it: then ask about both.
