#!/usr/bin/env python3
"""Save each bot's picture for Orca, drawn from the page's own robots. Only needed after a robot changes.

    python3 crew_view/faces/make.py [--sheet <file.png>]    # --sheet also saves one picture of all eight
"""
import argparse
import base64
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def chrome(*options):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as own:
        return subprocess.run([CHROME, "--headless", "--disable-gpu", "--allow-file-access-from-files", f"--user-data-dir={own}",
                               "--virtual-time-budget=8000", *options, (HERE / "make.html").as_uri()],
                              capture_output=True, text=True, timeout=60).stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sheet", type=Path)
    args = parser.parse_args()
    found = re.search(r'<script type="application/json" id="shots">(.*?)</script>', chrome("--dump-dom"), re.DOTALL)
    if not found:
        print("Chrome didn't draw the pictures", file=sys.stderr)
        return 1
    for name, data in json.loads(found[1]).items():
        (HERE / f"{name}.png").write_bytes(base64.b64decode(data.partition(",")[2]))
    if args.sheet:
        chrome("--window-size=1340,620", f"--screenshot={args.sheet.resolve()}")
    print(f"Saved in {HERE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
