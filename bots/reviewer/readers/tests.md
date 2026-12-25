Would the tests notice if this change were broken?

# Reader: tests

- For every new or changed path, its error cases and limits included, find the test that runs it, and check that it looks at the outcome.
- Name tests that would still pass if the code were broken: no real check, a copy of the code under test, or a stand-in for the very thing that's tested.
- The full check runs after you, so the score doesn't have the tested lines yet. Work out from the code which changed lines no test runs. A line that a test runs isn't a line that a test checks.
- Name each criterion the pull request marks "not seen on screen", and say whether a test or only the Reviewer can prove it.
- Name tests that can fail by chance: waiting a fixed time, the real clock, the network, or depending on order.
- Look for a test or check that was removed, skipped or made easier, and for code marked to be left out of the coverage. Without the ticket saying so, that blocks.

A gap in the tests blocks only if a real bug could get through it, if an acceptance criterion has no proof, or if the test itself is unsafe: it uses real people's data, a real key, or something outside its own test data.

List the paths that no test checks.
