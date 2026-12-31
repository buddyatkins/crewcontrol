Use Xcode one agent at a time, with the seat.

# One agent at a time in Xcode

For whoever builds or reviews. It counts while the file `~/.crewcontrol/xcode/on` exists. "Xcode" means an app build, a preview, a simulator, the Mac app or Apple's agent service.

- Such a run takes `--xcode --ticket <KEY>` instead of `--exclusive`, and `--xcode --feature <slug>` for the review of a whole feature. A fix adds `--line fix`, and a review `--line check`. Xcode's tools don't start in any other way.
- **A refusal is never something to go round.** Stop and say so in your final report.
- Only the commands that the app's facts name run with the seat. A refusal shows them. Without the seat, a command in the queue stays as limited as your own.
- **Swift needs one more word:** `swift build --disable-sandbox` and `swift test --disable-sandbox`, never `make` or a script that leaves it out. "sandbox_apply: Operation not permitted" means that it's missing, not that a test failed. They need no seat.
- `local_checks.py` takes the seat by itself. A reviewer ends its own turn before it starts the full check, or the check waits for it.
- **When the app's tickets have the Screen mark** (the part `screens-first`), the seat looks it up. A ticket marked no, or not marked, is refused, for whoever builds it and whoever reviews it.

**Pictures,** of a page from Apple's previews or of the running app, if the note beside this part in the project facts names a settings file:

1. `python3 <crewcontrol>/xcode_turn/turn.py start <settings file> --profile <profile> --ticket <KEY>` waits in line, so run it in the background.
2. `python3 <crewcontrol>/xcode_turn/turn.py picture <turn> <file> --device <device>` uses your last commit. "Build once for several tries" doesn't count for these. Run a picture and `try` in the background too: when a simulator has to start, it first waits up to 10 minutes for other heavy work.
3. **The running app:** `python3 <crewcontrol>/xcode_turn/turn.py try <turn> run --device iphone` (or `ipad`) starts your last commit in a simulator, and `picture` in the answer is the file with its screenshot. `iphone` and `ipad` work only if the app's second picture settings file names them under `[simulators]`; otherwise the refusal lists what to use. For another screen, `try <turn> do "t <x> <y>"` taps and answers with a new one.
4. `python3 <crewcontrol>/xcode_turn/turn.py end <turn>` as soon as you have what you need, and always before you ask for a review. Think and write without it.

**Without a picture settings file,** a command that the app's facts name stays allowed with the seat, also one that calls `simctl`. If none takes pictures, say so in your final report.
