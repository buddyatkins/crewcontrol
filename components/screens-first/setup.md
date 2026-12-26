Let the owner see a rough page early.

# Setting up: a rough page early

**The owner's part:** one question. "Only for the next idea, or for every new one?" Recommend trying it on the next idea.

**The crew's part:**

1. The crew has to be able to take a picture of a page. That comes with `browser` for a website and with `apple` for an Apple app: set that up first. For any other kind of app, such as Android, the Architect names the command that opens the app with invented data and the one that saves a picture, and has a worker try both once.
2. **It starts with an idea that has no tickets yet.** An idea that is being built keeps the way it began with, because every ticket of an idea needs the mark.

**Check it:** a picture of any page of the app was made that way, with invented data. For an app without code yet, its first page is the check.

**Record it:** `python3 <crewcontrol>/scripts/components.py set <profile> screens-first on --ideas <slug>`, with the slugs of all the ideas it counts for, separated by commas. Leave out `--ideas` for every idea from now on. For another kind of app, add `--note '<the two commands>'`.

**After the first idea,** ask the owner once whether the early pictures helped, and whether to go on with it.

**Turning it off:** record `no` once the ideas it counts for are finished. For one idea less, record it again with the others.
