Look at a page in a browser on this computer, and take pictures of it.

# Looking at a website

For whoever builds or reviews something that is seen in a browser. How the app starts is in the note beside this part in the project facts, or in the ticket.

- **Start the app through the queue:** `python3 <crewcontrol>/scripts/heavy_run.py <profile> --exclusive --wait -- <command>`, in the background. `--exclusive` keeps two workers off the same port and database. Stop it as soon as you're done, because others wait for it. Tests against a server that is already running take `--wait` too.
- **Invented data only,** and the test user. Never the owner's own account, and never the live app.
- **Look in Orca's browser,** in your own workspace, one command at a time:
  1. `orca browser tab create --url <address>`
  2. `orca browser viewport --width 390 --height 844 --mobile` for a phone, `--width 820 --height 1180` for a tablet, `--width 1440 --height 900` for a computer
  3. `orca browser wait --help` shows how to wait until the page is there
  4. `orca browser screenshot` prints where the picture is. `orca browser full-screenshot` takes the whole page
  5. `orca browser set media --help` shows how to see dark mode
  6. `orca browser console` for errors that nobody sees on the page
- Use it as a person would: click, type, press Tab, go back, reload. Try an empty, a busy and a failed state.
- Close your tab when you're done.
- **Automated browser tests** are heavy: only the ones your ticket names, and through the queue. They run without a window.
- **"sandbox initialization failed", or the browser crashes at once:** the Xcode lock is on for another app on this Mac, and a browser can't have a sandbox of its own inside it. Start the test browser with `--no-sandbox` (in Playwright, `chromiumSandbox: false`). Do that only for the app on this computer, never for pages from the internet.
