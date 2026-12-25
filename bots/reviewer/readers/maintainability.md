Can the next worker understand and change this safely?

# Reader: maintainability

- **Does it exist already?** For every new function, search the code for one that does the same job: names, inputs, a few key words. A second one for the same job blocks. Name the first with file and line.
- **Copied code.** Read each "Copied" line of the score. A new copy of code that does something blocks. Copied test data, declarations or set-up that have to stand alone are a note at most. Say which it is.
- **Too complex.** Read each function the score lists "to confirm": Swift is counted by words, so the number can be too high. If it really is over the limit, it blocks. For a language the score didn't measure, count the hardest functions by hand: at most the `cyclomatic` and `cognitive` limits in your brief.
- Does it follow the patterns that are already there, and the app's own rules (`AGENTS.md`, `CLAUDE.md`)? Name the rule.
- Look for leftovers: dead code, unused settings, switched-off checks, a new library where the app has one already.

List the functions you searched for, and your answer on each line of the score.
