#!/usr/bin/env python3
"""Compile the helper, the one program Apple's Xcode service gets an approval for (D-081).

    python3 xcode_turn/build_helper.py <settings.toml> --to <file>

Compiles helper.swift together with this Mac's own fixed values, checks that a second build gives
exactly the same file, and prints its fingerprint. Apple's approval belongs to that fingerprint and that
place, so an existing file is only replaced with --replace.

A helper that the owner signed (sign_helper.py, D-087) has another fingerprint than the build it was made of. Both are
written down beside it, in signed.json, and nothing about the owner is.

It's a small Swift program, not an app build, and it starts nothing.
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
BRIDGE = "/Applications/Xcode.app/Contents/Developer/usr/bin/mcpbridge"
IDENTIFIER = "crewcontrol.xcode-helper"
CODESIGN = ["/usr/bin/codesign"]
KEYS = {"folder", "project", "settings_file", "settings", "bundle_ids", "launch_arguments"}


class SettingsError(Exception):
    pass


@dataclass(frozen=True)
class Copy:
    """The crew's fixed copy of the app, and what the helper insists on."""
    folder: Path            # everything for Xcode: the seat, the helper, and the copy itself in "copy"
    project: str            # inside the copy
    settings_file: str      # inside the copy, ignored by git: the copy's own identity and server address
    settings: str           # its exact content
    bundle_ids: tuple       # the app's own names, as these settings make them
    launch_arguments: tuple

    seat = property(lambda self: self.folder / "seat.lock")
    record = property(lambda self: self.folder / "signed.json")     # what the signed helper is, while there is one
    helper = property(lambda self: self.folder / "helper")
    copy = property(lambda self: self.folder / "copy")
    project_path = property(lambda self: self.copy / self.project)
    settings_path = property(lambda self: self.copy / self.settings_file)


def load(path):
    """The [copy] table of a settings file. It names the app, so it stays on this Mac, in .local/."""
    try:
        table = tomllib.loads(Path(path).read_text())["copy"]
    except (OSError, tomllib.TOMLDecodeError, KeyError) as error:
        raise SettingsError(f"can't read [copy] in {path} ({error})") from error
    if set(table) - KEYS or KEYS - {"launch_arguments"} - set(table):
        raise SettingsError(f"[copy] in {path} needs exactly these: {', '.join(sorted(KEYS))}")
    lists = [table["settings"], table["bundle_ids"], table.get("launch_arguments", [])]
    words = [table["folder"], table["project"], table["settings_file"]]
    if not all(isinstance(value, list) and all(isinstance(word, str) for word in value) for value in lists) \
            or not all(isinstance(word, str) and word for word in words):
        raise SettingsError(f"[copy] in {path}: folder, project and settings_file are text, the others lists of text")
    if any(Path(word).is_absolute() or ".." in Path(word).parts for word in words[1:]):
        raise SettingsError(f"[copy] in {path}: project and settings_file are inside the copy")
    if not table["settings"] or not table["bundle_ids"]:
        raise SettingsError(f"[copy] in {path}: settings and bundle_ids can't be empty")
    folder = Path(table["folder"]).expanduser()
    if not folder.is_absolute():
        raise SettingsError(f"[copy] in {path}: folder is a full path, or starts with ~")
    if folder.resolve() != folder:
        raise SettingsError(f"[copy] in {path}: folder leads somewhere else, to {folder.resolve()}")
    return Copy(folder, table["project"], table["settings_file"], "\n".join(table["settings"]) + "\n",
                tuple(table["bundle_ids"]), tuple(lists[2]))


def fixed_values(copy, bridge=BRIDGE):
    """The Swift file with this Mac's values. JSON's text is also Swift's, apart from its \\u and \\/ forms."""
    def swift(value):
        if isinstance(value, tuple):
            return "[" + ", ".join(map(swift, value)) + "]"
        text = json.dumps(str(value), ensure_ascii=False)
        if any(ord(letter) < 32 and letter != "\n" for letter in str(value)):
            raise SettingsError("a setting has a character that can't be used")
        return text

    return "\n".join([
        "enum Fixed {",
        f"  static let seat = {swift(copy.seat)}",
        f"  static let bridge = {swift(bridge)}",
        f"  static let project = {swift(copy.project_path)}",
        f"  static let settingsFile = {swift(copy.settings_path)}",
        f"  static let settings = {swift(copy.settings)}",
        f"  static let bundleIDs: Set<String> = {swift(copy.bundle_ids)}",
        f"  static let launchArguments: Set<String> = {swift(copy.launch_arguments)}",
        "}", ""])


def compiled(copy, bridge=BRIDGE):
    """The program's content. Built in a folder of its own, always under the same names."""
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        (folder / "main.swift").write_bytes((HERE / "helper.swift").read_bytes())
        (folder / "Fixed.swift").write_text(fixed_values(copy, bridge))
        done = subprocess.run(["swiftc", "-O", "-swift-version", "5", "-module-name", "helper", "main.swift",
                               "Fixed.swift", "-o", "helper"], cwd=folder, capture_output=True, text=True)
        if done.returncode:
            raise SettingsError(f"the helper didn't compile:\n{done.stderr.strip()}")
        # The hardened runtime: macOS then ignores DYLD_INSERT_LIBRARIES and the like, which would load other
        # code into the approved program. No certificate, so it's still an unsigned program for Apple. sign_helper.py
        # signs this very file once more, with the owner's.
        done = subprocess.run(["codesign", "--force", "--sign", "-", "--options", "runtime", "--identifier",
                               IDENTIFIER, "helper"], cwd=folder, capture_output=True, text=True)
        if done.returncode:
            raise SettingsError(f"the helper couldn't be sealed:\n{done.stderr.strip()}")
        return (folder / "helper").read_bytes()


def fingerprint(content):
    return hashlib.sha256(content).hexdigest()


def team_of(program):
    """The developer team that signed this program, or None for an unsigned one."""
    done = subprocess.run([*CODESIGN, "-dvv", str(program)], capture_output=True, text=True)
    found = re.search(r"(?m)^TeamIdentifier=(\S+)$", done.stderr)      # an unsigned one says "not set"
    return found[1] if found else None


def record(copy):
    """{"helper": [fingerprints that may be there], "unsigned": the build it was made of}, or None without a signed helper."""
    try:
        said = json.loads(copy.record.read_text())
        if isinstance(said["unsigned"], str) and isinstance(said["helper"], list):
            return said
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError):
        pass
    raise SettingsError(f"{copy.record} can't be read, so nobody can say which helper was signed")


def problem(copy):
    """Why this helper may not be used, or None. Looked at before every turn (D-087). Apple's approval of a signed helper
    says nothing about its content, so this does. An unsigned one that was changed isn't approved any more anyway."""
    try:
        said = record(copy)
    except SettingsError as error:
        return str(error)
    if said is None:
        return "the helper is signed, but nothing here says that the owner signed this one" if team_of(copy.helper) else None
    if copy.helper.is_symlink() or fingerprint(copy.helper.read_bytes()) not in said["helper"]:
        return "the helper isn't the one that the owner signed"
    return None


def belongs(copy):
    """Whether the helper is the one that these files make, signed or not."""
    said, built, there = record(copy), compiled(copy), copy.helper.read_bytes()
    if said is None:
        return there == built
    return said["unsigned"] == fingerprint(built) and fingerprint(there) in said["helper"]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("settings", help="the file with [copy], on this Mac only")
    parser.add_argument("--to", type=Path, required=True, help="where the program goes")
    parser.add_argument("--replace", action="store_true", help="replace one that's there. It needs a new approval")
    args = parser.parse_args(argv)
    try:
        copy = load(args.settings)
        if args.to == copy.helper and args.to.exists() and record(copy) and belongs(copy):
            print(f"{args.to}\nsigned, and made of these files")
            return 0
        content = compiled(copy)
        if content != compiled(copy):
            raise SettingsError("two builds gave two different files, so the fingerprint can't be checked")
        if args.to.exists() and args.to.read_bytes() != content and not args.replace:
            raise SettingsError(f"{args.to} is a different version. Use --replace, and get a new approval")
    except SettingsError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if not args.to.exists() or args.to.read_bytes() != content:
        args.to.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        args.to.unlink(missing_ok=True)     # a new file, never new content in a program that runs
        args.to.write_bytes(content)
        args.to.chmod(0o500)
        if args.to == copy.helper:
            copy.record.unlink(missing_ok=True)     # it was about the one before
    print(f"{args.to}\nsha256 {fingerprint(content)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
