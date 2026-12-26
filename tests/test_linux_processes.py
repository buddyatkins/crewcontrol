"""What Linux says about its processes, for a crew on a Windows PC (D-094)."""

import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import linux_processes as linux  # noqa: E402


@unittest.skipUnless(sys.platform == "linux", "asks Linux for its processes")
class Processes(unittest.TestCase):
    def test_one_process(self):
        with tempfile.TemporaryDirectory() as folder:
            child = subprocess.Popen(["sleep", "30"], cwd=folder)
            try:
                time.sleep(0.2)
                self.assertEqual(linux.facts(child.pid), (os.getpid(), "sleep"))
                self.assertEqual(linux.folder_of(child.pid), str(Path(folder).resolve()))
                self.assertEqual(linux.began(child.pid), linux.began(child.pid))
                self.assertIsInstance(linux.work_of(child.pid), float)
                self.assertIn((child.pid, os.getpid(), "sleep", "sleep 30"), linux.processes())
            finally:
                child.kill()
            time.sleep(0.2)
            self.assertFalse(linux.living(child.pid))       # it ended, and nobody asked for its result yet
            child.wait()
            self.assertEqual((linux.facts(child.pid), linux.began(child.pid), linux.work_of(child.pid)), (None, None, None))

    def test_a_family_keeps_what_its_starter_left_behind_and_nobody_else(self):
        other = subprocess.Popen(["sleep", "30"])
        child = subprocess.Popen(["/bin/sh", "-c", "sleep 0.5; (sleep 30 & echo $!); sleep 30"], stdout=subprocess.PIPE, text=True)
        left = None
        try:
            family = linux.Family(child.pid)
            left = int(child.stdout.readline())
            time.sleep(0.2)
            found = family.look()
            self.assertLessEqual({child.pid, left}, found)
            self.assertNotIn(other.pid, found)
            os.kill(left, 9)
            time.sleep(0.2)
            family.leave()
            self.assertFalse(Path(f"/proc/{left}").exists())        # nobody else would ask for its result
            left = None
        finally:
            for number in filter(None, (left, child.pid, other.pid)):
                os.kill(number, 9)
            child.wait(), other.wait(), child.stdout.close()


if __name__ == "__main__":
    unittest.main()
