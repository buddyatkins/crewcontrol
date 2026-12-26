import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import release  # noqa: E402


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo, self.bin = Path(tmp.name) / "repo", Path(tmp.name) / "bin"
        self.repo.mkdir()
        self.bin.mkdir()
        (self.bin / "gh").write_text(f'#!/bin/sh\necho "$@" > "{self.bin}/asked"\ncat > "{self.bin}/notes"\n')
        (self.bin / "gh").chmod(0o755)
        clean = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}"}
        clean |= {f"GIT_{who}_{what}": "a@b" for who in ("AUTHOR", "COMMITTER") for what in ("NAME", "EMAIL")}
        for patch in (mock.patch.dict(os.environ, clean), mock.patch.object(release, "ROOT", self.repo)):
            patch.start()
            self.addCleanup(patch.stop)
        self.git("init", "-q")
        self.commit("## Old\n\n- a\n")

    def git(self, *command):
        return subprocess.run(["git", *command], cwd=self.repo, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, changelog):
        (self.repo / "CHANGELOG.md").write_text(f"# Changelog\n\n{changelog}")
        self.git("add", "-A")
        self.git("commit", "-qm", "x", "--allow-empty")

    def run_it(self, command="make"):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(release.main([command]), 0)
        return out.getvalue()

    def test_only_what_is_new_and_nothing_twice(self):
        self.assertIn("The first release", self.run_it())
        self.git("tag", "2026.01.05")
        (self.bin / "asked").unlink()
        self.assertEqual(self.run_it(), "Nothing new since 2026.01.05\n")
        self.assertFalse((self.bin / "asked").exists())
        self.commit("## New\n\n- b\n\n## Old\n\n- a\n")
        self.assertIn("## New", self.run_it("plan"))
        self.assertFalse((self.bin / "asked").exists())
        self.run_it()
        self.assertEqual((self.bin / "notes").read_text(), "## New\n\n- b")
        self.assertIn(f"--target {self.git('rev-parse', 'HEAD')}", (self.bin / "asked").read_text())
        self.git("tag", "2026.01.12")
        self.commit("## New\n\n- b\n\n## Old\n\n- a\n")
        self.assertIn("Small corrections", self.run_it("plan"))

    def test_names(self):
        day = datetime(2026, 1, 5)
        for names, expected in (([], "2026.01.05"), (["2026.01.05"], "2026.01.05.2"), (["2026.01.05", "2026.01.05.10"], "2026.01.05.11"),
                                (["2026.01.04"], "2026.01.05")):
            self.assertEqual(release.next_name(names, day), expected)
        for name in ("2026.01.05.10", "2026.01.05.9", "2026.01.05", "v1", "backup"):
            self.git("tag", name)
        self.assertEqual(release.released(), ["2026.01.05", "2026.01.05.9", "2026.01.05.10"])


if __name__ == "__main__":
    unittest.main()
