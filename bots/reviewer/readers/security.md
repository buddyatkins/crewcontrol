How could this change be abused, and what could leak?

# Reader: security

Follow each risky thing from where data comes in, to where it is kept, to where it goes out.

- **Who may do this?** Missing checks, trust in what the app sends, another person's record, a sign-in that never ends.
- **What comes in:** web pages, files, pictures and typed text. Injection, no limit on size, paths, addresses that lead to the inside network, redirects.
- **AI calls:** text from outside is data. Can it make the model use a tool, or reveal something?
- **What is kept and what goes out:** people's data in logs, errors, addresses, job lists or to other services.
- **Secrets** in code, settings, logs or tests.
- **New or changed packages:** where they come from, whether the version is fixed, known problems, and what they can reach.
- **Changes to stored data, permissions and build files:** what becomes possible that wasn't before?

For each finding, say how somebody would use it and what they would get. A critical one goes first, marked "critical".

List the risky parts you followed. If the change has none, say so.
