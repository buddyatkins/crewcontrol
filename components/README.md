# Optional parts

What only some apps need lives here, so the crew itself stays the same for every kind of app. An app has none of them until its owner says yes. The Product Owner notices what fits, asks, and guides the owner through setting it up. The steps are in `bots/product-owner/components.md`.

| Folder | For | What it adds |
|---|---|---|
| `browser` | Websites and web apps | How the crew looks at a page and takes pictures of it |
| `apple` | iPhone, iPad and Mac apps. Only on a Mac | How the crew builds, uses simulators and tests Swift |
| `screens-first` | Any app with a screen | A rough page early, with pictures for the owner. Work without a screen doesn't wait for it |
| `one-xcode` | Apple apps where agents get in each other's way. Only on a Mac | Only one agent on this Mac uses Xcode at a time, held by a lock |

Each folder has three files:

- `component.toml`: what the owner hears, when it fits, what it needs, and the files in an app's code that hint at it. `platforms` names the only systems it works on, `macos` or `linux`. Without it, it works on both. A Windows PC counts as `linux`.
- `setup.md`: setting it up, checking that it works, and turning it off.
- `rules.md`: what the bots and their workers do while it's on. It wins over their other instructions where the two differ, never over the block list, a limit, or an approval.

`scripts/components.py` shows them, finds the ones that fit, and records the owner's answers in the app's facts file, under Components.

**Adding one:** make a folder with these three files. The script and the bots find it by themselves. Nothing in it may name an app, a person or a path of somebody's computer.
