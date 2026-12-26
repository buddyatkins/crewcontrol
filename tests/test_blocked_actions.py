"""What the block list refuses, and what the crew must still be able to do.

This uses a small MODEL of Claude Code's matcher (`forms` and `refused`), not the real one. Every git, gh and Windows
line of the tables gave the same answer in the real Claude Code 2.1.355, with stub programs and nothing real in reach.
The real one also looks at a command without its folder, `.exe` and quotes. Its documentation doesn't promise that, and
says a full path isn't stopped, so another version can differ. After a change to the list, try the new lines in the real
one too.
"""

import re
import shlex
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "takeover")]

import install_bots  # noqa: E402
import take_over  # noqa: E402

WRAPPERS = {"command", "env", "nohup", "sudo", "time"}
SHA = "0123456789abcdef0123456789abcdef01234567"

# Refused for every bot, the Project Manager and Release included.
NEVER = r"""
git push origin main
git push origin develop
git push origin master
git push origin HEAD:main
git push origin HEAD:refs/heads/main
git push origin refs/heads/main
git -C /app push origin refs/heads/develop
git push origin "main"
git push "origin" 'main'
git push --force origin topic
git push -f origin topic
git push -fu origin topic
git push -uf origin topic
git -C /app push -fu origin topic
git push origin +topic
git push --delete origin topic
git push origin :topic
git push --mirror origin
git push --all origin
git push origin --branches
git -c a=b push origin main
git -c a=b -C /app push origin main
git -C /app -c a=b push origin main
git --no-pager push origin main
git -P push origin main
/usr/bin/git push origin main
cd /app && git push origin main
A=b git push origin main
env A=b git push origin main
gh repo delete o/r --yes
gh repo edit o/r --visibility public
gh repo archive o/r --yes
gh repo rename new --repo o/r
gh api -X DELETE repos/o/r
gh api -X delete repos/o/r
gh api -Xdelete repos/o/r
gh api repos/o/r --method=delete
gh api repos/o/r/merges -f base=main -f head=topic
gh api graphql -f query='mutation { mergeBranch(input: {}) { clientMutationId } }'
gh api graphql -f query='mutation { deleteRef(input: {}) { clientMutationId } }'
gh api graphql -f query='mutation { updateRefs(input: {}) { clientMutationId } }'
gh api graphql -f query='mutation { archiveRepository(input: {}) { clientMutationId } }'
gh api graphql -f query='mutation { updateRepository(input: {}) { clientMutationId } }'
gh secret set KEY
gh pr merge 5 --admin
gh -R o/r pr merge 5
gh --repo=o/r pr merge 5
gh pr -R o/r merge 5 --admin
gh pr --repo o/r merge 5
powershell.exe -Command "git push origin main"
powershell.exe
pwsh -c ls
pwsh.exe -EncodedCommand AAAA
cmd.exe /c dir
wsl.exe -e git push origin main
git.exe push origin main
git.exe status
gh.exe pr merge 5
/mnt/c/Windows/System32/cmd.exe /c dir
/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe -c ls
"/mnt/c/Program Files/Git/cmd/git.exe" push origin topic
/mnt/c/Program\ Files/Git/cmd/git.exe push origin topic
orca bot set Builder --model x
""".strip().splitlines()

# Refused, except for the Project Manager and Release.
MERGES = f"""
gh pr merge 5
gh pr merge 5 --repo o/r --merge --match-head-commit {SHA}
gh api -X PUT repos/o/r/pulls/5/merge
gh api graphql -f query='mutation {{ mergePullRequest(input: {{}}) {{ clientMutationId }} }}'
gh api graphql -f query='mutation {{ enablePullRequestAutoMerge(input: {{}}) {{ clientMutationId }} }}'
""".strip().splitlines()

# What the crew's instructions tell it to run, and the ordinary work around it.
ALLOWED = """
git push
git push origin topic
git push -u origin topic
git push -u origin HEAD
git push --follow-tags origin topic
git push origin HEAD:refs/heads/feature/fix-full-page
git push origin HEAD:refs/heads/hotfix/a
git -C /app push origin origin/develop:refs/heads/feature/a
git -C /app fetch origin
git -C /app show origin/feature/a:package.json
git -C /app log --oneline --no-merges origin/develop..origin/main
git -C /app worktree add --detach /try origin/develop
git -C /app worktree remove --force /try
git -C /try checkout --detach origin/develop
git -c core.quotepath=off status
git --no-pager log -5 main
git fetch origin
git merge origin/develop
git read-tree -u --reset HEAD
git commit -m "Say why a push to main is refused"
gh api user --jq .login
gh api repos/o/r/commits/main --jq .sha
gh api graphql -f query='{ repository(owner: "o", name: "r") { pullRequest(number: 5) { mergeable mergeStateStatus autoMergeRequest { enabledAt } } } }'
gh pr create --repo o/r --base develop --head topic --title "Merge two lists"
gh pr list --repo o/r --state merged --limit 50 --json number,headRefName,mergeCommit
gh pr comment 5 --repo o/r --body-file -
gh pr checks 5 --watch
gh pr close 5 --repo o/r --comment 'Cancelled by the owner. The branch is kept.'
gh run watch 7 --repo o/r --exit-status
gh run cancel 7 --repo o/r
gh workflow run rollback.yml --repo o/r --ref main -f env=production -f reason=x
gh variable list --repo o/r
gh repo view o/r
orca bot chats --bot Architect --json
python3 scripts/new_project.py publish /app
./setup
""".strip().splitlines()

# Known holes, so nobody thinks the list closes them. If one gets refused some day, move it up.
NOT_COVERED = """
git push
bash -c "git push origin main"
GIT push origin main
""".strip().splitlines()


def forms(command):
    """The ways a command is looked at: each part as written, and without folder, .exe, quotes and wrappers."""
    # Quoted text and escaped characters stay whole; what's left is split at the shell's separators.
    pieces = re.findall(r"""'[^']*'|"(?:\\.|[^"\\])*"|\\.|[;&|()\n]+|[^'"\\;&|()\n]+""", command, re.DOTALL)
    parts = [""]
    for piece in pieces:
        if re.fullmatch(r"[;&|()\n]+", piece):
            parts.append("")
        else:
            parts[-1] += piece
    found = {command}
    for part in filter(None, map(str.strip, parts)):
        found.add(part)
        words = shlex.split(part)
        while words and (words[0] in WRAPPERS or re.match(r"\w+=", words[0])):
            words.pop(0)
        if words:
            found.add(" ".join(words))
            found.add(" ".join([re.sub(r"\.exe$", "", words[0].rsplit("/", 1)[-1]), *words[1:]]))
    return found


def matches(rule, form):
    body = re.fullmatch(r"Bash\((.*)\)", rule, re.DOTALL)
    if not body:
        return False
    pattern = body[1]
    if pattern.endswith(" *") and pattern.count("*") == 1 and form == pattern[:-2]:
        return True
    return re.fullmatch(".*".join(map(re.escape, pattern.split("*"))), form, re.DOTALL) is not None


def refused(command, rules):
    return [rule for rule in rules if any(matches(rule, form) for form in forms(command))]


class BlockedActionsTest(unittest.TestCase):
    def setUp(self):
        # This computer's own rules don't belong in the answer.
        own = mock.patch.object(install_bots, "personal_blocks", lambda: [])
        own.start()
        self.addCleanup(own.stop)

    def test_refused_for_every_bot(self):
        for who in (None, "Builder", "ProjectManager", "Release"):
            for command in NEVER:
                with self.subTest(command, who=who):
                    self.assertTrue(refused(command, install_bots.blocked_actions(who)))

    def test_only_the_project_manager_and_release_merge(self):
        for command in MERGES:
            for who, may in ((None, False), ("Builder", False), ("ProjectManager", True), ("Release", True)):
                with self.subTest(command, who=who):
                    self.assertEqual(not refused(command, install_bots.blocked_actions(who)), may)

    def test_the_crews_own_work_goes_on(self):
        for command in ALLOWED:
            with self.subTest(command):
                self.assertEqual(refused(command, install_bots.blocked_actions()), [])

    def test_known_holes(self):
        for command in NOT_COVERED:
            with self.subTest(command):
                self.assertEqual(refused(command, install_bots.blocked_actions()), [])

    def test_a_production_branch_with_another_name(self):
        rules = take_over.block_rules("live")
        for command in ("git push origin live", "git push origin HEAD:live", "git push origin refs/heads/live",
                        "git -C /app push origin refs/heads/live", 'git push origin "live"', "git push origin main"):
            with self.subTest(command):
                self.assertTrue(refused(command, rules))
        self.assertEqual(refused("git push origin topic", rules), [])

    def test_no_powershell_rule(self):
        # On Windows, Bash deny rules switch Claude Code's PowerShell tool off. A `PowerShell(...)` rule, a deny one
        # included, keeps it on.
        rules = install_bots.blocked_actions()
        self.assertEqual([rule for rule in rules if rule.startswith("PowerShell")], [])
        self.assertEqual(len(rules), len(set(rules)))


if __name__ == "__main__":
    unittest.main()
