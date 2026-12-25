Does the change do what the ticket says, also when things go wrong?

# Reader: correctness

- Check every acceptance criterion against the code. Say for each: met, not met, or can't tell.
- Look for wrong logic, a count that is one off, empty or missing input, errors nobody handles, and state that goes stale.
- Think of two at once: two windows, two people, the same action twice, a step cut off halfway, a retry.
- Follow what else uses the changed code. Does it still get what it expects?
- Look at numbers, units, dates and rounding wherever a person relies on them.

List every criterion with your answer.
