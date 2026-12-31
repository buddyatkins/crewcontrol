Build, test and look at an Apple app without overloading the Mac.

# Building iPhone, iPad and Mac apps

For whoever builds or reviews. Everything here goes through the queue, `python3 <crewcontrol>/scripts/heavy_run.py <profile> -- <command>`: building the app or a Swift package, a simulator, a UI test, the Mac app.

- A run that uses a simulator or the screen gets `--exclusive` before the `--`.
- **One simulator at a time.** Never start two in one run, with `&`, with two devices in one command or with parallel testing: add `-parallel-testing-enabled NO`. An iPhone and an iPad are two runs, or one script that finishes and shuts down the first before it starts the second.
- A script counts as one run, whatever it starts. Build in one run, without `--exclusive`, and test in the next.
- A run that breaks this is stopped with "heavy_run: stopped, because…". Correct the command. It says nothing about the change.
- Shut down the simulator you started when you're done. Never one that was on before.
- The tests of a Swift package that need no app are light: they need no simulator and no `--exclusive`.
- **Pictures** come from a simulator: build and start the app in one run, then `xcrun simctl io <device> screenshot <file>` in the same run. Invented data only. Under the one-Xcode lock, do not call `simctl` yourself; take pictures as components/one-xcode/rules.md says.
- **An app divided into sides** (`checks.sides` in its facts): a ticket for a screen changes at least one file of a side that needs Xcode. If it doesn't, its check leaves the app out.
