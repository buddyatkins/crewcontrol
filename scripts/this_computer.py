"""What differs on a Windows PC, where the crew runs in Ubuntu inside Windows (WSL). Uses no AI.

Ubuntu there also sees the Windows drives, as /mnt/c, and the programs of Windows. Those are never the crew's own.
"""

import os
import re
import shutil
from pathlib import Path

import crewcontrol

SCREEN_READER = ("/usr/bin", "/bin")        # Ubuntu's own `orca` is there. It reads the screen aloud


def in_wsl(kernel=Path("/proc/sys/kernel/osrelease")):
    if crewcontrol.on_a_mac():
        return False
    try:
        return bool(os.environ.get("WSL_DISTRO_NAME")) or "microsoft" in kernel.read_text(encoding="utf-8").lower()
    except OSError:
        return False


def on_windows_drive(path):
    """Locks and permissions don't hold there, and the crew's files need both."""
    return in_wsl() and bool(re.match(r"/mnt/[a-z](/|$)", str(path)))


def which(name):
    """shutil.which, without the programs of Windows and without Ubuntu's screen reader."""
    if crewcontrol.on_a_mac():
        return shutil.which(name)
    places = [place for place in os.environ.get("PATH", os.defpath).split(os.pathsep)
              if place and not on_windows_drive(place) and not (name == "orca" and place in SCREEN_READER)]
    return shutil.which(name, path=os.pathsep.join(places))


def orca():
    """The orca command, or None. Orca gives it to its own chats, and says there where it is."""
    said = os.environ.get("ORCA_CLI_COMMAND", "")
    if not crewcontrol.on_a_mac() and said.endswith("/orca") and not on_windows_drive(said) and os.access(said, os.X_OK):
        return said
    return which("orca")
