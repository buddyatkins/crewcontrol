"""Real local worktree and transport, invented ticket, no account or network."""
import json
import shutil
import subprocess
import sys
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

from tests.test_codex_workers import CREATED, NO, START
from tests.test_xcode_codex import STARTER, ROOT
from tests.test_xcode_fence import WithDoor
from tests.test_snapshot import reader, readings, NOW, cc, github, pr, verdict

FENCE = ROOT / "xcode_turn/fence"
GUARD = ROOT / "scripts/codex_worker.py"


@unittest.skipUnless(shutil.which("git"), "needs git")
@unittest.skipUnless(Path("/usr/bin/sandbox-exec").exists(), "needs macOS")
class Handoff(WithDoor):
    def setUp(self):
        super().setUp()
        self.bin = self.home / "bin"
        self.bin.mkdir()
        self.crew = self.home / "crew work"
        self.crew.mkdir()
        self.git = shutil.which("git")
        self.app = self.home / "example app"
        self.app.mkdir()
        self.work = self.crew / "t-1"
        self.remote = self.home / "remote.git"
        self.variables = {k: self.variables[k] for k in ("HOME", "TMPDIR")}
        self.variables.update(PATH=f"{self.bin}:{Path(self.git).parent}:/usr/bin:/bin", GIT_CONFIG_NOSYSTEM="1")
        self.invoke(self.git, "init", "-q", "-b", "develop")
        self.invoke(self.git, "init", "-q", "--bare", self.remote)
        self.invoke(self.git, "config", "user.name", "Example")
        self.invoke(self.git, "config", "user.email", "example@example.invalid")
        self.invoke(self.git, "commit", "-qm", "Start", "--allow-empty")
        self.invoke(self.git, "remote", "add", "origin", "https://github.com/acme/example-app.git")
        self.invoke(self.git, "worktree", "add", "-q", "-b", "t-1", self.work)
        self.meta = self.app / ".crewcontrol"
        self.meta.mkdir()
        (self.folder / "folders").write_text(json.dumps([str(self.crew), str(self.meta)]))
        (self.folder / "path").write_text("/usr/bin:/bin")
        (self.bin / "codex").write_text('#!/bin/bash\nexec "$@"\n')
        (self.bin / "codex").chmod(0o755)

    def invoke(self, *args, cwd=None, body=None):
        done = subprocess.run(args, cwd=cwd or self.app, env=self.variables, timeout=40,
                              text=True, capture_output=True, input=body, stdin=subprocess.DEVNULL if body is None else None)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.strip()

    def worker(self, *args):
        return self.invoke(STARTER, *args, cwd=self.work)

    def test_worker_can_verify_certificates_without_the_keychain(self):
        self.assertEqual(self.worker(sys.executable, "-c",
                                    "import os,ssl; print(os.getenv('SSL_CERT_FILE')); "
                                    "assert ssl.create_default_context().cert_store_stats()['x509_ca'] > 0"),
                         "/etc/ssl/cert.pem")

    def test_git_dependencies_and_example_environment(self):
        self.worker(self.git, "init", "-q", "sample")
        self.worker(self.git, "clone", "-q", "--no-local", self.app, "dependency")
        self.assertTrue((self.work / "dependency/.git/config").exists())
        (self.work / ".env.example").write_text("EXAMPLE=demo")
        self.worker(self.git, "add", ".env.example")
        for name in ("config", "hooks/pre-push", "worktrees/t-1/config.worktree"):
            self.worker(sys.executable, "-c", """import sys
try:
    open(sys.argv[1], 'a').close()
except PermissionError:
    sys.exit(0)
sys.exit(1)""", self.app / ".git" / name)

    @unittest.skipUnless(shutil.which("npm") and shutil.which("node"), "needs npm for a Git dependency")
    def test_install_from_local_git(self):
        # A package containing only a manifest. The installer can use only a local Git transport.
        package = self.home / "sample"
        self.worker(self.git, "init", "-q", package)
        (package / "package.json").write_text('{"name":"sample","version":"1.0.0"}')
        self.worker(self.git, "-C", package, "add", "package.json")
        self.worker(self.git, "-C", package, "-c", "user.name=Example", "-c", "user.email=example@example.invalid",
                    "commit", "-qm", "Sample")
        (self.work / "package.json").write_text(json.dumps({"name": "demo", "version": "1.0.0",
                                                          "dependencies": {"sample": "git+" + package.as_uri()}}))
        node = shutil.which("node")
        self.variables["PATH"] += ":" + str(Path(node).parent)
        self.variables["GIT_ALLOW_PROTOCOL"] = "file"
        self.worker(node, shutil.which("npm"), "install", "--offline", "--ignore-scripts", "--no-fund", "--no-audit",
                    "--userconfig=" + str(self.home / "user"), "--globalconfig=" + str(self.home / "global"))
        self.assertTrue((self.work / "node_modules/sample/package.json").is_file())

    def ticket(self):
        profile = self.home / "app.toml"
        profile.write_text((ROOT / "examples/profile.toml").read_text().replace("paused = true", "paused = false")
                           .replace("# codex_without_xcode", "codex_without_xcode"))
        facts = self.meta / "project.md"
        facts.write_text(f"- Profile: {profile}\n")
        (self.home / "projects.md").write_text(f"| Example | {facts} |\n")
        events = [CREATED, NO]
        loaded = cc.load_profile(profile, xcode_lock=True)
        raw, _ = reader.assemble(loaded, readings(ledger=events), NOW)
        decision = cc.evaluate(loaded, cc.parse_snapshot(raw), cc.StartRequest("build", cc.WORKER, "T-1"), NOW)
        self.assertTrue(decision.eligible, decision.reasons)
        self.assertEqual(decision.details["model"], "codex gpt-6.2-sol medium")
        (self.meta / "ledger.jsonl").write_text("".join(json.dumps(e) + "\n" for e in [*events, START]))
        for flag in ("on", "marks"):
            (self.folder / flag).touch()
        self.plans(claude=1)
        return [sys.executable, GUARD, profile, "T-1"]

    def plans(self, claude):
        plan = {"status": "ok", "session": {"usedPercent": 1}, "updatedAt": time.time() * 1000}
        limits = {"codex": plan, "claude": plan | {"session": {"usedPercent": claude}}}
        reply = {"ok": True, "result": {"rateLimits": limits}}
        (self.bin / "orca").write_text(f"#!/bin/sh\necho '{json.dumps(reply)}'\n")
        (self.bin / "orca").chmod(0o755)

    def test_from_worker_through_claude_publication(self):
        guard = self.ticket()
        self.worker(*guard)
        self.worker(sys.executable, "-c", "open('answer.py', 'w').write('def twice(x): return x * 2')")
        self.worker(self.git, "add", "answer.py")
        self.worker(self.git, "commit", "-qm", "T-1: double a number")
        self.worker(*guard)
        self.worker(sys.executable, ROOT / "scripts/heavy_run.py", "--ticket", "T-1", guard[2], "--",
                    sys.executable, "-c", "import os; assert os.getenv('CREW_CODEX') == '1'; "
                    "from answer import twice; assert twice(21) == 42")
        head = self.worker(self.git, "rev-parse", "HEAD")
        self.worker(*guard)

        # As with an in-tree hook manager, the app names a folder the worker can change.
        self.invoke(self.git, "config", "core.hooksPath", str(self.work / "hooks"))
        self.worker("/bin/bash", "-c", """mkdir hooks
echo '#!/bin/sh
touch "$HOME/hook-ran"' >hooks/pre-push
chmod +x hooks/pre-push""")
        # The publisher must not inherit the app's settings, includes or the shell's Git overrides.
        extra = self.work / "extra"
        self.worker("/bin/bash", "-c", """echo '[filter "sample"]
    clean = forbidden
[core]
    sshCommand = forbidden
[credential]
    helper = forbidden
[url "https://example.invalid/"]
    insteadOf = https://github.com/' >extra""")
        self.invoke(self.git, "config", "include.path", extra)
        self.invoke(self.git, "config", "core.fsmonitor", "forbidden")
        self.variables.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.hooksPath", GIT_CONFIG_VALUE_0=str(self.work / "hooks"),
                              GIT_SSH_COMMAND="forbidden", GIT_ASKPASS="forbidden")
        self.local_publication()
        self.invoke(FENCE, *guard, "push", "--head", head, cwd=self.work)
        self.assertEqual(self.invoke(FENCE, *guard, "open", "--head", head, "--base", "develop",
                                   "--title", "Double", cwd=self.work), "create")
        self.assertEqual(self.invoke(FENCE, *guard, "update", "--head", head, cwd=self.work), "edit")
        self.assertEqual(self.invoke(self.git, "rev-parse", "refs/heads/t-1", cwd=self.remote), head)
        self.assertFalse((self.home / "hook-ran").exists())

    def local_publication(self):
        # Only the final transport is replaced. Never contact a remote during this test.
        wrapper = self.bin / "git"
        wrapper.write_text(f"""#!{sys.executable}
import os, subprocess, sys
assert os.getenv("GIT_ALLOW_PROTOCOL") == "https"
assert os.getenv("GIT_SSH_COMMAND") == "false" and "GIT_ASKPASS" not in os.environ
settings = subprocess.check_output([{self.git!r}, "config", "--list"], text=True)
assert "forbidden" not in settings and "example.invalid/" not in settings
assert "core.hookspath=/dev/null" in settings and "core.fsmonitor=false" in settings
assert "credential.helper=!gh auth git-credential" in settings
args = sys.argv[1:]
if "push" in args:
    assert args[-2] == "origin"
    args[-2] = {str(self.remote)!r}
    os.environ["GIT_ALLOW_PROTOCOL"] = "file"
os.execv({self.git!r}, [{self.git!r}, *args])
""")
        wrapper.chmod(0o755)
        # A stand-in for gh checks the environment it and any Git child see.
        gh = self.bin / "gh"
        gh.write_text("""#!/bin/sh
set -e
test "$1" = pr
test "$(git remote get-url origin)" = https://github.com/acme/example-app.git
echo "$2"
""")
        gh.chmod(0o755)

    def test_builder_publishes_first_commit_and_fix_at_the_claude_cap(self):
        guard = self.ticket()
        profile = guard[2]
        profile.write_text(profile.read_text().replace("# codex_review_at_cap", "codex_review_at_cap"))
        self.plans(claude=int(cc.load_profile(profile, xcode_lock=True).plan_usage_cap_percent["claude"]))
        self.local_publication()
        for version in ("initial", "fixed"):
            self.worker(sys.executable, "-c", f"open('answer.txt', 'w').write('{version}')")
            self.worker(self.git, "add", "answer.txt")
            self.worker(self.git, "commit", "-qm", version)
            head = self.worker(self.git, "rev-parse", "HEAD")
            self.invoke(FENCE, *guard, "push", "--head", head, cwd=self.work)
            self.assertEqual(self.invoke(self.git, "rev-parse", "refs/heads/t-1", cwd=self.remote), head)
            if version == "initial":
                self.assertEqual(self.invoke(FENCE, *guard, "open", "--head", head, "--base", "develop",
                                             "--title", "Answer", cwd=self.work), "create")
                with (self.meta / "ledger.jsonl").open("a") as log:
                    log.write(json.dumps(verdict("FIX", head=head, round=1, provider="codex")) + "\n")
                    log.write(json.dumps(START | {"kind": "fix", "level": "medium", "dispatch": "fix"}) + "\n")
            else:
                self.assertEqual(self.invoke(FENCE, *guard, "update", "--head", head, cwd=self.work), "edit")

    def test_independent_review_through_the_queue_and_claude_comment(self):
        profile = self.ticket()[2]
        profile.write_text(profile.read_text().replace("# codex_review_at_cap", "codex_review_at_cap"))
        loaded = cc.load_profile(profile, xcode_lock=True)
        self.worker(sys.executable, "-c", "open('double.py','w').write('def double(n): return n * 2')")
        self.worker(self.git, "add", "double.py")
        self.worker(self.git, "commit", "-qm", "Double")
        head, base = (self.worker(self.git, "rev-parse", name) for name in ("HEAD", "develop"))
        log, status = self.meta / "ledger.jsonl", self.meta / "snapshot.json"
        version = dict(design="dark-mode", ticket="T-1", pr=7, head=head, round=1)

        def record(kind, **fields):
            return self.invoke(FENCE, sys.executable, ROOT / "scripts/ledger.py", "add", log,
                               json.dumps(dict(version, event=kind, **fields)), "--profile", profile)

        def refresh():
            now = datetime.now(timezone.utc)
            raw, _ = reader.assemble(loaded, readings(ledger=reader.read_ledger(log), usage={"claude": 80, "codex": 20},
                usage_read_at=dict.fromkeys(cc.AGENTS, now.isoformat()),
                github=github(pr(head_sha=head, base_sha=base, head_branch="t-1"))), now)
            reader.save(raw, status)
            return cc.parse_snapshot(raw)

        record("review_requested")
        refresh()
        self.assertIn("Codex", record("review_started"))
        for role in ("reader_correctness", "reader_tests", "judge"):
            refresh()
            decision = self.invoke(FENCE, sys.executable, ROOT / "crewcontrol.py", "check", profile, "review",
                                   "--role", role, "--ticket", "T-1", "--snapshot", status)
            self.assertIn("codex gpt-6.3-astra " + ("high" if role == "judge" else "medium"), decision)
            work = self.crew / role
            self.invoke(self.git, "worktree", "add", "--detach", work, head)
            self.assertEqual(self.invoke(STARTER, self.git, "rev-parse", "HEAD", cwd=work), head)
            self.assertIn("return n * 2", self.invoke(STARTER, self.git, "diff", base, head, cwd=work))

        result = self.invoke(FENCE, sys.executable, ROOT / "scripts/heavy_run.py", profile, "--review", "--minutes", "180",
                             "--", sys.executable, "-c", "from double import double; assert double(21)==42; print('passed')",
                             cwd=work)
        self.assertIn("passed", result)
        body = f"## Verdict: PASS · T-1 · Round 1 of 2\n**Head:** `{head}` · **Tested with base at:** `{base}`\n"
        gh = self.bin / "gh"
        node = {"state": "OPEN", "headRefOid": head, "baseRef": {"target": {"oid": base}}}
        info = json.dumps({"data": {"repository": {"pullRequest": node}}})
        gh.write_text(f"""#!/bin/sh
case "$*" in
  "api graphql -f query="*"baseRef{{target{{oid}}}}"*" -f owner=acme -f name=example-app -F number=7") echo '{info}' ;;
  "pr comment 7 --repo acme/example-app --body-file -") cat >"$HOME/comment"; echo "posted" ;;
  *) exit 1 ;;
esac
""")
        gh.chmod(0o755)
        self.assertEqual(self.invoke(FENCE, sys.executable, ROOT / "scripts/post_verdict.py", profile, "T-1", "7", "1",
                                     head, base, body=body), "posted")
        self.assertEqual((self.home / "comment").read_text(), body)
        record("verdict", verdict="PASS", base_sha=base, level="low")
        self.assertEqual(reader.read_ledger(log)[-1]["provider"], "codex")
        decision = cc.evaluate(loaded, refresh(), cc.MergeRequest(7))
        self.assertTrue(decision.eligible, decision.reasons)
