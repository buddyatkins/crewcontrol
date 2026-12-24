"""The apps on this computer: where each one's folder is, and whether its Linear settings are its own. Uses no AI.

For the other scripts. projects.md, next to the profiles, lists each app's facts file,
and the facts file names its profile.
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import crewcontrol as cc  # noqa: E402


def listed(local):
    """(project folder, profile) for each app in projects.md, the oldest first. Skips a row that can't be followed."""
    try:
        lines = (Path(local) / "projects.md").read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError):
        return
    for line in lines:
        cells = [cell.strip().replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", line.strip())[1:-1]]
        if not line.startswith("|") or not cells:
            continue
        link = re.fullmatch(r"\[.*\]\((.+)\)", cells[-1])
        facts = Path((link[1] if link else cells[-1]).strip("`"))
        try:
            facts = facts.expanduser()
            found = re.search(r"^- Profile: `?(.+?)`?\s*$", facts.read_text(encoding="utf-8"), re.MULTILINE)
        except (OSError, ValueError, RuntimeError):     # the heading and the line under it end up here too
            continue
        if found:
            yield facts.resolve().parent.parent, Path(found[1]).expanduser().resolve()


def folder_of(profile_path):
    """The project folder that belongs to a profile."""
    profile_path = Path(profile_path).expanduser().resolve()
    for folder, profile in listed(profile_path.parent):
        if profile == profile_path:
            return folder
    raise cc.PolicyError(f"{profile_path.parent / 'projects.md'} has no app with the profile {profile_path}")


def linear_problem(profile_path, profile):
    """Why this app can't start yet, or None. Every app needs a Linear workspace of its own, unless it has no Linear.

    When two apps name the same one, the app that was there first keeps working."""
    linear = profile.linear
    if linear is None:
        return None
    profile_path = Path(profile_path).expanduser().resolve()
    find = ("Look up the id of the workspace made for this app with `orca linear team list --workspace all --json`, and "
            f"put it in workspace under [linear] in {profile_path}")
    if not linear.workspace or not linear.workspace.strip("0-") or linear.workspace.startswith("<"):
        return f"{profile.project} has no Linear workspace in its settings yet. {find}"
    for _folder, path in listed(profile_path.parent):
        if path == profile_path:
            break
        try:
            other = cc.load_profile(path)
        except (cc.PolicyError, ValueError):
            continue
        if other.linear and other.linear.workspace == linear.workspace:
            return (f"{profile.project} names the same Linear workspace as {other.project}, and each app needs its own. "
                    f"{find}")
    return None
