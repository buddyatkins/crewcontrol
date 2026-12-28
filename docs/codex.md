# Let Codex code tickets without Xcode

This is optional for each app (D-101). The Builder takes a fresh reading and asks the policy before assigning work. Only a current **no** from the Architect in the ledger selects Codex. The latest mark after ticket creation counts, whether called `screen` or `xcode`. An absent, unrecognised or mismatched mark leaves the worker on Claude. A broken ledger stops starts.

| Level | Coding if marked no | Otherwise |
|---|---|---|
| Low | `gpt-6.2-sol` medium | Profile's low Claude worker |
| Medium | `gpt-6.2-sol` xhigh | Profile's medium Claude worker |
| High or stuck | `gpt-6.3-astra` high | Profile's Claude worker at that level |

Design, planning including the critic, coordination, readers and judge use Claude. The two plans have separate limits. At the limit the start waits. Both providers share the builder count. Each `ticket_started` records the provider and level so you can compare fixes at the same level. Open a ticket in crew view to see who coded it. Both names appear after a handoff. Old entries without a provider stay blank.

**If a ticket needs Xcode after all**, the Builder stops the Codex worker, confirms it stopped and gets the Architect to correct the mark, ticket and plan. The Builder checks again, then starts a fresh Claude worker with the saved work. The seat waits for the Claude start record. The old Codex worker cannot take the seat even with the new mark. The full check still decides from the changed files.

## Switching on

Times below are estimates. Allow longer for any work already in progress to finish.

1. **Maintainer.** Use the reviewed, tested change on the main copy or its release (D-098). With the owner's agreement, refresh the bot instructions with `./setup --yes` if the update hasn't done so. Check that Architect, Builder and Reviewer have them. The profile switch is still off. No Orca restart for this part.
2. **Owner and maintainer, with the Mac's Xcode lock only.** Ask the Product Owner to wrap up and wait until work is quiet. Save other open work. In Orca → Settings → Agents → Codex, save the previous **Command** (usually empty). Enter the full path to `xcode_turn/codex` in the permanent CrewControl folder. The real Codex must be on the normal search path. Quit Orca completely and reopen it. Allow a few minutes for all chats to reconnect. The lock stays on.
3. **Maintainer, with the lock only.** Allow a few minutes before resuming. In a new Codex chat in an app worker workspace on the crew's folder list, run `python3 <crewcontrol>/scripts/codex_worker.py --probe`. Expect “Codex is fenced without a seat” and no blocking agent. This asks macOS about the actual process and runs the seat's check for outside agents. It starts no Xcode work. In a new Codex chat outside the crew folders, `/bin/launchctl version` should still work. If either fails, leave the switch off. Ask the owner about any old chats the probe names. Never close another person's work. Repeat after updates to Orca. For a future lock installation follow the lock guide and pass `--codex-is-fenced` to `switch.py on` only after verifying the starter as in D-083.
4. **Maintainer, on the owner's instruction.** In the app profile keep `codex = 80` under `[spend.plan_usage_cap_percent]` (a lower limit also holds). Keep the usual Claude coding models. Under the existing `[models]` add one line, `codex_without_xcode = true`. Leave the lock's stand-ins in place for undo. The edit takes seconds. With no Xcode lock skip steps 2 and 3. On a Windows PC use Ubuntu inside Windows. That path has no Mac fence and hasn't been tried on a real PC.
5. **Maintainer.** Take a new reading with `python3 scripts/snapshot.py <profile> <project>/.crewcontrol/ledger.jsonl`. Check a marked no and a yes or unmarked ticket with `python3 crewcontrol.py check <profile> build --ticket <KEY> --snapshot <project>/.crewcontrol/snapshot.json`. The first should name Codex, the other Claude. Replace `build` with `review --role reader_correctness` and then `review --role judge` to see Claude. Do not start refused work. These read-only checks of the choices can run while wrapped up. **Owner** asks the Product Owner to start up again if wrapped up. Check the first actual dispatch and review in the ledger. This is the first end-to-end proof.

**Why a restart.** In Orca 1.4.324 the installed launcher uses a dedicated process for a new chat with a custom command. The shared server can start in the home folder and receive a workspace later. A workspace file alone cannot fence it. An existing chat can reattach. Restarting clears old sessions in the usual case, and the probe checks what survived. Dedicated processes take more memory. A personal Codex chat inside a listed crew folder gets the fence too. No step above turns off the lock or exempts a shared process. Where the starter is already set and both checks pass, no further restart is needed. Before a first restart, the ledger, crew view and Claude work can run with the option off. A project without a lock on a computer with no active lock can use the option immediately.

## Undo

Remove `codex_without_xcode = true` or set it to `false`. It takes effect at the next reading. It doesn't kill running work. Have the Builder stop outstanding Codex workers and recheck before continuing them on Claude. Checks of existing Codex work stay on Claude. Leave the starter in place with the lock. No restart for this undo. Restoring the old global Command is a separate decision for the owner. Only after retiring the lock as in D-083, restore the saved Command and restart before moving or deleting the starter.

## What can still go wrong

The proposed Orca plugin's tool hook is Claude-only and isn't deployed here. Claude's installed deny rules are separate. Codex has full access. The scripts below catch mistakes when used. A direct command outside them can still cause harm. A repository's branch rules only protect it if actually enabled and enforced for the account doing the work.

| Protection | What covers Codex | What stays open |
|---|---|---|
| Blocked commands | Same worker rules. The publication script constructs three operations and checks the crew's Bash patterns including local additions. The Mac fence blocks Xcode tools and escape routes from D-081. | Codex doesn't enforce Claude's settings. Direct shell commands, scripts, external tools, GitHub administration, Orca changes and wide searches have no equivalent general block. |
| Secrets | No real data. Worker and reviewer check the change. The Mac starter refuses common environment, SSH, AWS and key files. The push check rejects suspicious filenames in new commits. | No content scanner or general read barrier. Other files, environment variables, credential helpers, logs and messages can expose secrets. |
| Protected pushes | The script checks the app worktree and origin, denies production, staging, common protected names and feature targets, and pushes only to the recorded ticket branch without force. GitHub branch rules where enabled. | A direct push or API write can bypass the script. Verify server rules and bypass privileges separately. |
| Merging | Only the Project Manager and Release may merge. Policy checks verdict, tested version and checks. The worker script has no merge operation. | Codex has no tool-level merge ban. Direct GitHub operations depend on server rules. |
| Tests (D-100) | Same queue, tiny exemption, exit 79, final wait, evidence and independent full check. The Mac door allows fenced Codex only queued commands without the seat. | Direct tests can miss the queue on either provider. Its own failure modes remain as in D-100. |
| Stopping at a limit | Fresh checks for the real provider, including fixes. Codex also rechecks at the start of work, before testing, publishing and handoff. Unknown or stale plan usage refuses work. | No mid-command interruption. Readings can lag by 11 minutes. A worker ignoring the script can keep going. |

The Mac restrictions apply inside the starter's fence. They are not a defence against a determined agent editing the crew itself or starting work through another service (D-084). The installed Codex reported a trial session hook as untrusted. No hook trust or permission setting is changed here.
