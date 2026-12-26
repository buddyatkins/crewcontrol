Get Xcode and a simulator working on this Mac.

# Setting up: iPhone, iPad and Mac apps

**Only on a Mac.** On a Windows PC the script refuses this part, and there is no way round it.

Look first, and leave out what is there already. If `~/.crewcontrol/xcode/on` exists, Xcode works already, and these commands are refused: go straight to Record it.

| Look | Fine when |
|---|---|
| `ls -d /Applications/Xcode.app` | it's there |
| `xcode-select -p` | it names a folder inside `Xcode.app` |
| `xcodebuild -version` | it prints a version, and says nothing about a license |
| `xcrun simctl list devices available` | it lists at least one iPhone, when the app is for iPhone |

**The owner's part,** one card at a time, only for what is missing:

1. **Get Xcode.** Open the App Store, search for "Xcode", press Get, and sign in with their own Apple account. It's free. It's several gigabytes, so it can take an hour or more, and the Mac needs plenty of free space. If the App Store says that macOS is too old, stop: updating the Mac is their decision.
2. **Open Xcode once.** Press Agree. When it asks which platforms to install, choose iOS for an iPhone or iPad app. Wait until it has finished, then close Xcode.
3. **Only if `xcode-select -p` names another folder:** in Xcode, open Settings, then Locations, and choose the newest Xcode beside Command Line Tools. The Mac asks for their password there. They type it themselves.

Putting the app on their own iPhone or in the App Store needs more, such as Apple's paid developer account. That isn't part of this. It comes up with its own card when it's wanted.

**Check it:** all four lines of the table are fine.

**Record it:** `python3 <crewcontrol>/scripts/components.py set <profile> apple on`.

**Turning it off:** record `no`, and only when the app has no Apple part any more. Xcode stays on the Mac. It's theirs.
