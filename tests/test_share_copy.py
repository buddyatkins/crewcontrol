import hashlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import share_copy  # noqa: E402


class ShareCopyTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name).resolve()
        self.root, self.copy = self.temp / "crew", self.temp / "copy"
        self.root.mkdir()
        self.git(self.root, "init", "-q", "-b", "main")
        self.git(self.root, "config", "user.name", "Robin Real")
        self.git(self.root, "config", "user.email", "robin@real.example")
        self.write("README.md", "The crew\n")
        self.write("setup", "#!/bin/bash\n").chmod(0o755)
        self.write("docs/secret.md", "Robin Real wrote this\n")
        self.write(".gitattributes", "/docs/secret.md export-ignore\n/.gitattributes export-ignore\n")
        self.write(".git/info/exclude", ".local/\n")
        self.words = self.write(".local/private-words.txt", "Secret App\n\n")
        self.commit()
        user = mock.patch("share_copy.getpass.getuser", return_value="robinuser")
        user.start()
        self.addCleanup(user.stop)

    def git(self, folder, *command):
        return subprocess.run(["git", "-C", str(folder), *command], check=True, capture_output=True, text=True).stdout

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def commit(self):
        self.git(self.root, "add", "-A")
        self.git(self.root, "commit", "-qm", "work")

    def share(self, **options):
        return share_copy.share(self.copy, self.root, **options)

    def refused(self, says, **options):
        with self.assertRaisesRegex(share_copy.ShareError, says):
            self.share(**options)
        self.assertFalse(self.copy.exists())

    def test_a_clean_copy_has_no_history_names_or_left_out_files(self):
        self.write("README.md", "The crew, again\n")
        self.commit()
        self.assertIn("Nothing is online yet", self.share())
        self.assertEqual(self.git(self.copy, "ls-files").split(), ["README.md", "setup"])
        self.assertEqual(self.git(self.copy, "log", "--format=%an %ae %cn %ce %s %ad", "--date=format:%z"),
                         "CrewControl crewcontrol@localhost CrewControl crewcontrol@localhost CrewControl +0000\n")
        self.assertTrue((self.copy / "setup").stat().st_mode & 0o100)
        self.assertEqual(self.git(self.copy, "remote"), "")

    def test_a_later_copy_is_brought_up_to_date(self):
        self.share()
        self.assertIn("up to date already", self.share())
        self.git(self.root, "rm", "-q", "setup")
        self.write("new.md", "New\n")
        self.commit()
        self.share()
        self.assertEqual(self.git(self.copy, "ls-files").split(), ["README.md", "new.md"])
        self.assertEqual(self.git(self.copy, "log", "--format=%s").split("\n")[0], "Update CrewControl")

    def test_a_picture_goes_along_only_as_it_was_looked_at(self):
        picture = self.root / "face.webp"
        picture.write_bytes(b"\x89PNG\0one")
        self.commit()
        self.refused("face.webp: not plain text")
        self.write("scripts/pictures.sha256", f"{hashlib.sha256(picture.read_bytes()).hexdigest()}  face.webp\n")
        self.commit()
        self.share()
        self.assertEqual((self.copy / "face.webp").read_bytes(), picture.read_bytes())
        shutil.rmtree(self.copy)
        picture.write_bytes(b"\x89PNG\0two")
        self.commit()
        self.refused("face.webp: not plain text")

    def test_private_details_stop_it_before_anything_is_written(self):
        for text, says in ((str(Path.home() / "x"), "home folder"), ("by ROBINUSER", "user name"),
                           ("robin real", "user.name"), ("robinreal/app", "user.name"),
                           ("robin@real.example", "user.email"), ("help@real.example", "address in git"),
                           ("/Users" + "/someone/x", "home folder"), ("%2FUsers" + "%2Fsomeone", "home folder"),
                           ("someone@" + "firm.co.uk", "email address"), ("see ABC" + "-12", "ticket number"),
                           ("https://linear.app" + "/firm/issue/x", "Linear address"),
                           *((start + "a1B2" * 9, "a key") for start in (
                               "ghp" + "_", "KEY_ghp" + "_", "lin_api" + "_", "sk" + "-", "sk_live" + "_", "sk_test" + "_",
                               "rk_live" + "_", "AI" + "za", "glpat" + "-", "npm" + "_", "xoxb" + "-", "xoxp" + "-")),
                           ("AK" + "IA" + "AB12" * 4, "a key"), ("AS" + "IA" + "AB12" * 4, "a key"),
                           *((f"-----BEGIN {kind}PRIVATE" + " KEY-----", "a key") for kind in ("", "RSA ", "OPENSSH ", "SSH2 ")),
                           *((app, "Secret App") for app in ("the secret app", "SecretApp2", "my-secret-app",
                                                             "secret\u00a0app", "secret&nbsp;app", "secret\n> app", "secret_app"))):
            with self.subTest(text):
                self.write("README.md", f"One\n{text}\n")
                self.commit()
                self.refused(rf"README\.md:2: .*{says}")

    def test_a_short_private_word_counts_on_its_own(self):
        self.words.write_text("Qx\nZ\n\u5f20\u4f1f\n\u2605\n")
        self.write("README.md", "Aqxb, buzz, fuzzy\n")
        self.commit()
        self.assertIn("clean copy", self.share())
        shutil.rmtree(self.copy)
        for text, word in (("by QX.", "Qx"), ("my_qx_app", "Qx"), ("plan z", "Z"), ("\u6211\u662f\u5f20\u4f1f\u5417", "\u5f20\u4f1f"),
                           ("a \u2605 b", "\u2605")):
            with self.subTest(text):
                self.write("README.md", f"One\n{text}\n")
                self.commit()
                self.refused(rf'README\.md:2: "{word}"')

    def test_a_file_name_counts_and_so_does_a_file_that_cannot_be_searched(self):
        self.write("docs/TheSecretApp.md", "x")
        (self.root / "picture.png").write_bytes(b"\x89PNG\0")
        (self.root / "notes.txt").write_bytes("Secret App".encode("utf-16"))
        self.git(self.root, "add", "-f", "picture.png")
        self.commit()
        for says in (r"docs/TheSecretApp\.md: .*Secret App", r"picture\.png: not plain text", r"notes\.txt: not plain"):
            self.refused(says)

    def test_made_up_examples_are_fine(self):
        self.write("README.md", "APP-1, T-2, git@github.com, you@example.com, a@b.example, /Users/<name>, task-list, [A-Z0-9]\n")
        self.commit()
        self.assertIn("clean copy", self.share())

    def test_only_the_copyright_line_may_carry_a_name(self):
        def found(name, text):
            return share_copy.findings([(name, text.encode(), False)], {"Robin": "a name"})
        line = "MIT License\n\nCopyright (c) 2026 Robin Doe\n"
        self.assertEqual(found("LICENSE", line), [])
        self.assertEqual(found("LICENSE", line + "Ask Robin\n"), ["LICENSE:4: a name"])
        self.assertEqual(found("README.md", line), ["README.md:3: a name"])

    def test_it_stops_without_a_list_unless_told_to_go_on(self):
        self.words.unlink()
        self.refused("no list of private words.*--no-list")
        self.assertIn("clean copy", self.share(no_list=True))

    def test_a_temporary_copy_uses_the_main_folders_list(self):
        self.write("README.md", "The secret app\n")
        self.commit()
        self.git(self.root, "worktree", "add", "-q", str(self.temp / "tree"))
        with self.assertRaisesRegex(share_copy.ShareError, "Secret App"):
            share_copy.share(self.copy, self.temp / "tree")

    def test_uncommitted_work_is_not_left_behind_silently(self):
        for name in ("README.md", "docs/new.md"):
            with self.subTest(name):
                self.write(name, "Changed\n")
                self.refused(f"aren't committed(.|\n)*{name}")
                self.commit()

    def test_other_folders_are_never_touched(self):
        self.copy.mkdir()
        (self.copy / "mine.txt").write_text("mine")
        with self.assertRaisesRegex(share_copy.ShareError, "already has something"):
            self.share()
        self.git(self.copy, "init", "-q")
        with self.assertRaisesRegex(share_copy.ShareError, "isn't a copy made"):
            self.share()
        self.assertEqual((self.copy / "mine.txt").read_text(), "mine")
        for inside in (self.root, self.root / "copy", self.temp):
            with self.assertRaisesRegex(share_copy.ShareError, "outside CrewControl"):
                share_copy.share(inside, self.root)

    def test_what_python_leaves_in_the_copy_is_no_change(self):
        self.write(".gitignore", "__pycache__/\n")
        self.commit()
        self.share()
        for folder in ("__pycache__", "scripts/__pycache__"):
            (self.copy / folder).mkdir(parents=True)
            (self.copy / folder / "x.cpython-314.pyc").write_bytes(b"x")
        self.assertIn("up to date already", self.share())
        self.write("README.md", "New\n")
        self.commit()
        self.assertIn("clean copy", self.share())
        self.assertEqual(self.git(self.copy, "ls-files").split(), [".gitignore", "README.md", "setup"])
        (self.copy / "scripts" / "mine.py").write_text("mine")
        with self.assertRaisesRegex(share_copy.ShareError, "changes of its own"):
            self.share()

    def test_a_long_list_is_cut_short_with_a_count(self):
        self.write("README.md", "Secret App\n" * 300)
        self.commit()
        with self.assertRaises(share_copy.ShareError) as stop:
            self.share()
        lines = str(stop.exception).splitlines()
        self.assertEqual(len(lines), 1 + share_copy.SHOWN + 1)
        self.assertEqual(lines[-1], "  and 280 more, 300 in all")

    def test_changes_made_in_the_copy_are_kept(self):
        self.share()
        (self.copy / "README.md").write_text("Theirs\n")
        with self.assertRaisesRegex(share_copy.ShareError, "changes of its own"):
            self.share()
        self.assertEqual((self.copy / "README.md").read_text(), "Theirs\n")


if __name__ == "__main__":
    unittest.main()
