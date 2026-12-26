Get an app's pages open in Orca's browser on this computer, with invented data.

# Setting up: looking at a website

**The owner's part:** none. If a page can only be seen after signing in, a made-up test user is used, never the owner's own account.

**The crew's part.** An app without code yet can't be tried: record it as on with the note "not tried yet", and the first ticket with a page finds out the commands and does the check. Otherwise the Product Owner asks the Architect, who answers with:

1. the command that starts the app on this computer, and its address, such as `http://localhost:3000`;
2. how it gets invented data, and how the test user signs in there;
3. what only one run at a time may use, such as a port or the database.

**Check it** before it's on. The Architect has a worker do this in a fresh workspace, and answers with the picture's path:

1. Start the app with that command.
2. `orca browser tab create --url <address>`, then `orca browser screenshot`.
3. Look at the picture. It shows the app, not an error or an empty page. Then stop the app and close the tab.

**Record it:** `python3 <crewcontrol>/scripts/components.py set <profile> browser on --note '<start command, address, and what only one run may use>'`.

**Turning it off:** record `no`. Nothing has to be undone.
