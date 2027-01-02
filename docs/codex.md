# Let Codex code tickets without Xcode

This is optional for each app (D-101). The Builder takes a fresh reading and asks the policy before assigning work. Only a current **no** from the Architect in the ledger selects Codex. The latest mark after ticket creation counts, whether called `screen` or `xcode`. An absent, unrecognised or mismatched mark leaves the worker on Claude. A broken ledger stops starts.

| Level | Coding if marked no | Otherwise |
|---|---|---|
| Low | `gpt-6.2-sol` medium | Profile's low Claude worker |
| Medium | `gpt-6.2-sol` xhigh | Profile's medium Claude worker |
| High or stuck | `gpt-6.3-astra` high | Profile's Claude worker at that level |

Design, planning including the critic, and coordination use Claude. Readers and judge use Claude by default. [The readers can use Codex too](#codex-reads-what-it-coded-d-115), if you choose it. The two plans have separate limits. At the limit the start waits. Both providers share the builder count. Each `ticket_started` records the provider and level so you can compare fixes at the same level. Open a ticket in crew view to see who coded it. Both names appear after a handoff. Old entries without a provider stay blank.

**The Claude Builder publishes the code.** The Builder fetches the current references and provides the ticket, verdicts and safe extracts from failed checks. Codex commits locally and returns the full commit, proposed title, complete pull request body and evidence. The Builder checks them and runs the guarded push, open or update from the ticket workspace. The push sends just that commit to the recorded branch, without force or automatic tags. The Builder checks the head and target and follows checks. Parking and cancellation keep Codex work local. This also applies to fixes and quick fixes.

**What runs with the Builder's access.** The guard uses a temporary bare Git repository. It checks both ends of the workspace link and shares objects and branch references with the app. It reads the literal origin addresses without following includes, then builds its own HTTPS destination from the profile. Git and GitHub CLI run there with hooks and filesystem monitors off. They get no project filters, URL rewrites, SSH commands or custom credential helpers. Only the Builder's existing GitHub CLI sign-in is used for Git. A required Git hook or custom filter will not run. If a repository depends on one, leave this option off until there is an independent check for it.

**If a ticket needs Xcode after all**, the Builder stops the Codex worker, confirms it stopped and gets the Architect to correct the mark, ticket and plan. The Builder checks again, then starts a fresh Claude worker with the saved work. The seat waits for the Claude start record. The old Codex worker cannot take the seat even with the new mark. The full check still decides from the changed files.

**With `step_up`** (D-105) the level in this table is the round's, not the ticket's: low in rounds 1 and 2, then medium, high and stuck. High and stuck are the same Codex model, so round 5 is a fresh worker on the same model as round 4.

## Switching on

Times are estimates. Allow extra time for running work to finish. **Prepare steps 1 to 3 before asking for a wrap-up.** Landing and activation can be separate short pauses. Keep the profile switch off through step 5.

1. **Owner and maintainer, no interruption.** Read the gaps below. There is no guarantee against a direct merge, push or API write from a process that obtains another credential. If the repository has no enforced branch rules, assume there is no server backstop. Get the owner's explicit acceptance of this risk or leave the switch off. Check the real Codex is on the normal search path. Note the current **Command** in Orca → Settings → Agents → Codex. Leave it alone for now.
2. **Maintainer, no interruption.** With the reviewed scripts run `python3 <crewcontrol>/scripts/codex_worker.py <profile> --check-origin`. Expect both addresses to match the app over HTTPS. The check takes seconds and prints no address. SSH is unsupported. Check that the Builder already uses GitHub CLI for this repository. On a refusal stop and consult the owner. Don't change the remote or sign in. Identify a marked no and a yes or unmarked ticket for step 7 and check the plan limits and Claude models in step 6.
3. **Maintainer, with the Mac lock.** Use an idle, listed worker workspace without any open work. If none is available, create a separate one from a fenced Claude chat with `python3 <crewcontrol>/xcode_turn/workspace.py new <project> --name codex-probe --base-branch origin/<staging>`. Use the app's staging branch and a name that isn't taken. This prints the path and prepares the fence without starting a worker. Check it with `python3 <crewcontrol>/xcode_turn/workspace.py check <path>`. This can also be done while wrapped up. Leave the workspace available for the next check. Never use the owner's main checkout for the probe.
4. **Owner and maintainer, quiet landing.** Ask the Product Owner to wrap up. Once quiet, land the reviewed, tested version in the permanent copy (D-098). The Mac reads the door and queue scripts anew on each call. With the owner's agreement refresh the bot instructions with `./setup --yes` if the update hasn't done so. Check Architect, Builder and Reviewer. Allow a few minutes. If activation will be later and the starter isn't in use, the owner can ask the Product Owner to start up now and wrap up again just before the restart. If the starter is in use already, verify it in step 5 before resuming.
5. **Owner and maintainer, with the Mac lock.** Save open work. The owner sets **Command** to the full path of `xcode_turn/codex` in the permanent CrewControl folder, quits Orca completely and reopens it once. Allow a few minutes to reconnect. Leave the lock on. In Orca select the workspace from step 3, open a **new Codex chat** and ask a short question. **Codex answers the question** using the existing sign-in. Then have that chat run `python3 <crewcontrol>/scripts/codex_worker.py --probe`. Expect “Codex is fenced without a seat” and no blocking agent. The probe checks the real Mac fence, a Keychain service denial, common sign-in variables and outside agents. Ask the owner to save and close older chats it reports by process and folder, then repeat. Never close another person's chat. In a new personal Codex chat outside the crew folders, `/bin/launchctl version` should work. Check the app's normal dependency setup in the probe workspace without any GitHub sign-in. If it takes time the owner may resume Claude work after both fence checks pass, leaving the option off until the dependency check passes. Never copy a sign-in or pass it through the queue. Repeat the checks after Orca updates.
6. **Maintainer, on the owner's instruction.** Leave the owner's plan limits unchanged. Keep Claude coding models and the lock's stand-ins. Under the existing `[models]` add `codex_without_xcode = true`. The edit takes seconds.
7. **Maintainer, then owner.** Take a fresh reading with `python3 scripts/snapshot.py <profile> <project>/.crewcontrol/ledger.jsonl`. Check a marked no and a yes or unmarked ticket with `python3 crewcontrol.py check <profile> build --ticket <KEY> --snapshot <project>/.crewcontrol/snapshot.json`. Expect Codex then Claude. Replace `build` with `review --role reader_correctness` and then `review --role judge` to see Claude. These choices can be checked while wrapped up, usually in a minute. Do not start refused work. If still wrapped up, the owner asks the Product Owner to start up again. Confirm the first real dispatch, local handoff, Builder publication and Claude review. This is the first end-to-end proof.

**When a restart matters.** In Orca 1.4.324 a custom command gives new chats dedicated processes. The shared server can start at home and learn its workspace later. Existing chats can reattach. A workspace setting alone cannot fence them. If this starter is already installed and both checks pass with no older processes left, skip the restart. Before then the ledger, crew view and Claude work can run with the option off. On a computer without a lock skip steps 3 and 5 only with the owner's acceptance that there may be **no Mac restrictions at all**. On a Windows PC use Ubuntu inside Windows. That path hasn't been tried on a real PC. For future lock installations follow D-083 and the lock guide. Pass `--codex-is-fenced` to both `switch.py look` and `switch.py on` only after verifying the starter.

## Optional review at the Claude limit (D-102)

Only for an app already using D-101. With a fresh Claude reading **at or above its own cap**, a new ticket review may use Codex. Below that, Claude checks. An unknown or stale Claude reading stops the start. Every Codex start also needs fresh Codex usage below the owner's configured cap. The Claude Builder can still publish the first commit and fixes at the Claude cap because publishing starts no worker. An unknown or stale Claude reading still stops publication. If the Claude coordinators themselves can no longer run, work waits.

Every coding start including fixes must show D-101, Codex and a known level. The current mark must still say no. Claude checks mixed or uncertain work, tickets needing the seat and finished features. For a `gpt-6.2-sol` writer use `gpt-6.3-astra`. If any writer used `gpt-6.3-astra`, use `gpt-6.2-astra`. Readers use medium effort at low and medium, high otherwise. The judge always uses high. Each dispatch starts fresh.

The Reviewer takes a snapshot and records `review_started` with the ticket and round before dispatch. The script saves one provider for the round, including after interruptions and failed full checks. A round already begun on Claude waits for Claude if it reaches the limit. A Codex round stays on Codex when Claude recovers. The next round chooses again. Look for `provider` on the start and verdict and **Review by** on the ticket in crew view.

Codex workers use local evidence only. The Claude Reviewer runs the same queued full check for the judge and posts its result as usual. The judge decides. The Reviewer passes the verdict unchanged to `scripts/post_verdict.py`, which checks the recorded round and checks GitHub before and after posting. The pull request must be open, its head must match the reviewed commit and the newest commit on its target branch must match the tested base. A change during the write can leave an old comment. Never record it for a different version. All the usual merge checks still apply. The limits on Codex protections below apply here too.

### Switch review on or off

1. Confirm D-101 is already on and verified, including the starter where the lock is on. For this update alone allow a short gap without worker starts or review handoffs while updating the permanent copy. No wrap-up, lock change or Orca restart. With the owner's agreement run `./setup --yes`, then `python3 scripts/install_bots.py check`. Confirm the Reviewer is current. Use its refreshed instructions for new reviews. If crew view is running, run `./crew-view` again to load the new version.
2. On the owner's instruction, add `codex_review_at_cap = true` under the existing `[models]` beside `codex_without_xcode = true`. Leave the plan limits unchanged. No interruption for the edit. On the next eligible review verify the recorded provider against the reading and compare each start receipt with the policy. Check the verdict, both commits and the result on GitHub.
3. To undo review fallback remove just `codex_review_at_cap = true` or set it to `false`. New rounds use Claude immediately. Let any open Codex rounds finish on their recorded provider before also disabling D-101.

## Codex reads what it coded (D-115)

Only for an app already using D-101. With `codex_readers_for_codex = true` under `[models]`, the small checks of a ticket that Codex coded run on Codex too, and **the judge stays on Claude**. It saves most of what such a review takes from Claude's plan. The price: Codex checks Codex, so the small checks may miss a bit more.

| The ticket is now | Written by | Readers run on | Judge |
|---|---|---|---|
| Low or medium | `gpt-6.2-sol` | `gpt-6.3-astra` medium | Claude, as without the setting |
| High or stuck | `gpt-6.3-astra` | Correctness `gpt-6.2-astra` high, tests `gpt-6.2-sol` high, maintainability `gpt-6.2-sol` medium, design and security `gpt-6.2-sol` xhigh | Claude, as without the setting |

This is with the standard models. Each reader gets the match from [the table below](#readers-drawn-at-random-d-108), unless that model wrote some of the ticket. Then it gets the independent model and effort of D-102. So a low ticket that a review raises to high is read by `gpt-6.3-astra` high, and one that both models wrote by `gpt-6.2-astra`. A profile with a reader that has no match is refused.

- **Only tickets that Codex coded from start to finish** and that are still marked as needing no Xcode. What Claude wrote, mixed work and whole features keep their readers as they are. `random_codex_readers` goes on for what Claude wrote.
- **Fixed for the round.** `review_started` records it as `reader_provider`. A restart, a raised level, a changed setting or a new version that is still Codex's alone never moves the readers of a round to the other company. Switched on or off, it counts from the next round.
- **Claude at its limit when a round starts:** with D-102 everything goes to Codex, judge included, exactly as before. Without it, the review waits, because nobody could judge. Reached during the round, the readers finish and the judge waits.
- **Codex at its limit when a round starts:** Claude reads that round, as without the setting. Reached during the round, a reader is refused and the judge reads that subject.
- **A missing or late reading of either plan** refuses the start of a round.
- **If a ticket stops being Codex's alone during a round,** or needs Xcode after all, Claude reads the next version and the rest of that round. Readers still to start on the version already being read are refused, and the judge reads those subjects.

What a Codex reader can reach is the same as for a drawn one, below.

**Switching on.** Update first, and refresh the Reviewer's instructions with `./setup --yes`: an older CrewControl refuses the whole profile over the new line. Then add `codex_readers_for_codex = true` directly under `[models]`, beside `codex_without_xcode = true`. To undo it, delete the line or set it to `false`: the next round starts as before. Let a round that began with it finish before you also switch off D-101, or its remaining readers are refused. Delete the line **before** you go back to an older version.

## Readers drawn at random (D-108)

An app can have some of each review's readers run on Codex, whoever they are. It needs neither D-101 nor D-102. With `random_codex_readers = 2` under `[models]`, a script draws two for every review round, among the readers that the review really starts. With fewer readers it takes them all. Whole features count as reviews too. The judge stays as it is.

| Claude would use | Drawn, it runs on |
|---|---|
| Sonnet low | `gpt-6.2-sol` medium |
| Sonnet medium | `gpt-6.2-sol` high |
| Sonnet high | `gpt-6.2-sol` xhigh |
| Opus | `gpt-6.3-astra` high |

The table is `CODEX_MATCHES` in `crewcontrol.py`. A reader with any other Claude model has no match, and the profile is refused while the draw is on.

- **A reader the profile has on Codex already** keeps that model when it's drawn, also while the Xcode lock is on. Not drawn, it runs on what it would without a draw: that same model, or Claude's stand-in from `[models.with_xcode_lock]` while the lock is on. So without the lock, more readers than the number can be on Codex.
- **The draw is recorded** as `readers_drawn` in the ledger. A restart or a new version within the round keeps it. Another round number draws again, but only after a verdict on the pull request or the Architect's call since the last draw. Until then the refusal names the number to use. So a wrong number costs at most one round its new draw. While nothing is recorded for the version under review, no reader starts. Nor does one that isn't in the recorded list. Recording the list again adds it, and nobody is drawn again.
- **Codex never reads its own code because of the draw.** If it wrote any of the ticket, or of any ticket in a whole feature, nobody is drawn. A start marked `codex_without_xcode` counts as Codex's. So does one without a recorded provider, if the profile lets Codex code or Codex had coded on the app before. A round that Codex reviews under D-102 has no draw.
- **At Codex's plan limit,** or without a fresh reading, a drawn reader is refused, and the judge reads that subject.
- **Comparing them.** The verdict in the ledger says in `readers` who read each subject: `claude`, `codex` or `judge`. The verdict on the pull request has the exact model and how many of its blockers held.

**What a Codex reader can reach.** Behind the starter it reads the code, the ticket and the project folder, and reports as usual. `gh` is refused, so the Reviewer puts the pull request's description and earlier verdicts in its brief. It has no seat in Xcode and needs none. [What can still go wrong](#what-can-still-go-wrong) counts for it too.

**Switching on.** With the Xcode lock, first have Codex's starter in place and checked (steps 3 to 5 above). **Update first, then add the line:** a CrewControl without D-108 refuses the whole profile over it, and nothing starts. So land the update in the permanent copy, and refresh the Reviewer's instructions with `./setup --yes`. Then, between two reviews, add `random_codex_readers = 2` directly under `[models]`, above every `[models.…]` section. Take out lines that put a reader on Codex by hand, or that reader stays there when it isn't drawn. To undo it, delete the line: the next reader starts as before. Delete it **before** you go back to an older version.

## Undo

After switching off D-102 and D-115 if used, remove `codex_without_xcode = true` or set it to `false`. The next reading stops new assignments under this rule. Running workers still count towards capacity and remain visible in crew view. Have the Builder stop them, retain their local commits and recheck before continuing on Claude. The Builder records `"codex_without_xcode": true` on each such Codex start. That keeps checks of those tickets on Claude after a handoff or undo. A profile that independently names Codex as a worker keeps its own readers.

No restart for this undo. Leave the starter in place with the lock. **Every Codex started through it in a listed folder** still has the restrictions below even with the option off, including personal chats. Nested starts inside a fence are refused. Only after retiring the lock as in D-083 should the owner restore the saved Command and restart before moving or deleting the starter.

## What can still go wrong

The proposed Orca plugin's tool hook is Claude-only and isn't deployed here. Claude's installed deny rules are separate. The Mac fence denies access to particular files, programs and services. It cannot tell a GitHub API request from an ordinary HTTPS download. Keeping the OpenAI sign-in and dependency downloads working rules out simply denying all file and network access.

| Protection | What covers Codex | What stays open |
|---|---|---|
| Blocked commands | Same worker rules. The Builder's script constructs three operations and checks the crew's Bash patterns including local additions. The Mac fence blocks Xcode and the escape routes from D-081. | No general Claude deny rules for Codex. Other shell commands, tools, Orca changes and wide searches can escape these checks. |
| Secrets | The starter drops common GitHub tokens and helper variables. The fence refuses `gh`, SSH, `security`, Git credential helper programs, common Keychain services and files, `gh/hosts.yml`, `.git-credentials`, `.netrc`, SSH keys, `.env` variants except `.env.example`, `.pem` (except common public root bundles), `.key`, `.p8`, `.p12` and `credentials.json`. The push checks filenames. | No content scanner. OpenAI's `~/.codex/auth.json` must remain accessible to file-based Codex. Keychain-only OpenAI sign-in may fail. Configs, logs, shell startup files, other stores or inherited variables may contain credentials. File write denials can break packages shipping test keys or certificates and private dependencies may fail. |
| Protected pushes | Codex has no GitHub duties. Its Mac fence refuses the publishing script and common sign-ins. The Builder verifies the ticket worktree, HTTPS origin, branch and handed-over commit. The script excludes protected names, feature targets and automatic tags. | A custom helper, token in Git configuration, other service or unguarded process can still allow direct writes. The script does not enforce GitHub policy. |
| Merging | Only the Project Manager and Release may merge after policy checks. The publishing script cannot merge. The same Mac credential restrictions apply to direct API calls. | No universal network or merge ban. A separate credential or service could permit a merge. Review cannot undo one. |
| Tests (D-100) | Same queue, tiny exemption, exit 79, final wait, evidence and independent full check. The Mac door permits only queued commands without a seat and restores the Codex restrictions around them. | Direct tests can miss the queue on either provider. Its own failure modes remain as in D-100. |
| Stopping at a limit | Fresh checks for the actual provider including fixes. Codex rechecks before work, tests and handoff. The Builder needs a fresh Claude reading to publish. Only D-102 allows publication at the Claude limit. Unknown or stale usage refuses work. | No mid-command interruption. Readings can lag by 11 minutes. A worker ignoring the script can keep going. |

The restrictions help with mistakes. They cannot isolate a determined agent sharing the owner's account, crew files and services (D-084). The starter and queued commands use the public roots at `/etc/ssl/cert.pem` with the Keychain still closed. The lock's folder list identifies the app's shared Git settings and hooks to protect. Separate dependency repositories can create their own. Without that entry the fence conservatively protects all Git settings and hooks.

On a Mac the installed Codex reached OpenAI through the fence and received HTTP 401 with a dummy key. Tests cloned a local Git repository and installed a Git dependency offline. A disposable ticket went from policy selection to a local commit, queued test and guarded push to a local repository. The in-tree push hook stayed silent. The agent, GitHub CLI and account readings were stand-ins. No real sign-in, GitHub publication, Xcode or signing was tested. The installed Codex reported a trial session hook as untrusted. No hook trust or permission setting is changed here.
