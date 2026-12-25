#!/usr/bin/env python3
"""Score a change against the app's [quality] limits. Uses no AI, and runs none of the app's code.

    python3 scripts/code_score.py <profile> <checkout> --base <commit> [--head <commit>] [--without-coverage] [--json]

It scores what <head> (default HEAD) adds on top of <base>. Run the app's tests in that checkout
first: the reports named in coverage_reports are read from it. Everything else is read from git.
--without-coverage is for before the full check: tested lines are left out, and listed as not measured.

Blocks: changed lines without a test, and new or worse Python functions that are too complex.
To confirm by a reader: the same for Swift, and copied code. What nothing measured is listed too.

Exits 0 within the limits, 1 over them, 2 when it can't score.
"""

import argparse
import ast
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import crewcontrol  # noqa: E402
import swift_score  # noqa: E402

# Files that hold code. Data, docs and settings aren't scored.
CODE = {".py", ".swift", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte", ".kt", ".java", ".go", ".rs",
        ".rb", ".php", ".cs", ".c", ".h", ".cc", ".cpp", ".hpp", ".m", ".mm", ".dart", ".scala", ".ex", ".exs", ".sh", ".sql"}
COMMENT = re.compile(r"(#(?!include)|//|/?\*|--\s|<!--)")
IMPORT = re.compile(r"(import|from|using|use|require|package|#include|@testable import|export \* from)\b")
HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
SHOWN = 20
MAX_FILE = 1_000_000    # bytes: a bigger one is generated


class ScoreError(Exception):
    pass


class Repo:
    def __init__(self, folder):
        self.folder = Path(folder).resolve()

    def git(self, *args, data=None):
        try:
            done = subprocess.run(["git", "-c", "core.quotepath=off", "-C", str(self.folder), *args], input=data,
                                  capture_output=True, timeout=300)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise ScoreError(f"git didn't answer ({error})") from None
        if done.returncode:
            why = done.stderr.decode(errors="replace").strip().splitlines()
            raise ScoreError(f"git {args[0]} failed ({why[-1] if why else 'no reason given'})")
        return done.stdout

    def commit(self, name):
        return self.git("rev-parse", "--verify", "--quiet", "--end-of-options", f"{name}^{{commit}}").decode().strip()

    def files(self, commit):
        """path -> blob id, for regular files."""
        found = {}
        for entry in self.git("ls-tree", "-r", "-z", commit).split(b"\0"):
            if entry:
                about, path = entry.split(b"\t", 1)
                mode, _kind, blob = about.decode().split()
                if mode.startswith("100"):
                    found[path.decode(errors="surrogateescape")] = blob
        return found

    def texts(self, blobs):
        """blob id -> text, leaving out what isn't text or is too big."""
        blobs = list(dict.fromkeys(blobs))
        if not blobs:
            return {}
        out, found, at = self.git("cat-file", "--batch", data="\n".join(blobs).encode() + b"\n"), {}, 0
        for blob in blobs:
            end = out.index(b"\n", at)
            size = int(out[at:end].split()[2])
            raw, at = out[end + 1:end + 1 + size], end + size + 2
            if size <= MAX_FILE and b"\0" not in raw:
                found[blob] = raw.decode("utf-8", errors="replace")
        return found

    def changes(self, base, head):
        """[(old path or None, new path)] of files that are there after the change."""
        fields, changed = self.git("diff", "--name-status", "-z", "-M", base, head).decode(
            errors="surrogateescape").split("\0"), []
        fields = iter(fields)
        for status in fields:
            if not status:
                break
            old = next(fields)
            new = next(fields) if status[0] in "RC" else old
            if status[0] not in "DT":
                changed.append((None if status[0] == "A" else old, new))
        return changed

    def added(self, base, head, old, new):
        """The numbers of the lines this change added or rewrote."""
        paths = [new] if old in (None, new) else [old, new]
        diff = self.git("--literal-pathspecs", "diff", "--no-ext-diff", "--no-textconv", "--no-color", "-M", "-U0", base,
                        head, "--", *paths).decode(errors="replace")
        lines = set()
        for line in diff.split("\n"):
            hunk = HUNK.match(line)
            if hunk:
                lines.update(range(int(hunk[1]), int(hunk[1]) + int(hunk[2] or 1)))
        return lines


# ---------------------------------------------------------------- complexity

FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
LOOPS = (ast.For, ast.AsyncFor, ast.While)


def cyclomatic(statements):
    """Branches, counted the way Ruff's C901 does. Add 1 for the function itself."""
    total = 0
    for node in statements:
        if isinstance(node, (ast.If, *LOOPS)):
            total += 1 + cyclomatic(node.body) + cyclomatic(node.orelse)
        elif isinstance(node, (ast.Try, ast.TryStar)):
            total += bool(node.orelse) + cyclomatic(node.body) + cyclomatic(node.orelse) + cyclomatic(node.finalbody)
            total += sum(1 + cyclomatic(handler.body) for handler in node.handlers)
        elif isinstance(node, ast.Match):
            total += sum(cyclomatic(case.body) for case in node.cases) + len(node.cases)
            last = node.cases[-1]
            total -= last.guard is None and isinstance(last.pattern, ast.MatchAs) and last.pattern.pattern is None
        elif isinstance(node, FUNCTIONS):
            total += 1 + cyclomatic(node.body)
        elif isinstance(node, (ast.With, ast.AsyncWith, ast.ClassDef)):
            total += cyclomatic(node.body)
    return total


def cognitive(node, nesting=0, name=None):
    """How hard it is to follow, by the SonarSource rules: a branch costs more the deeper it sits."""
    def inside(nodes, deeper=0):
        return sum(cognitive(child, nesting + deeper, name) for child in nodes)

    if isinstance(node, ast.If):
        total = 1 + nesting + inside([node.test]) + inside(node.body, 1)
        while len(node.orelse) == 1 and isinstance(node.orelse[0], ast.If):     # elif
            node = node.orelse[0]
            total += 1 + inside([node.test]) + inside(node.body, 1)
        return total + (1 + inside(node.orelse, 1) if node.orelse else 0)
    if isinstance(node, LOOPS):
        head = [node.test] if isinstance(node, ast.While) else [node.target, node.iter]
        return 1 + nesting + inside(head) + inside(node.body, 1) + (1 + inside(node.orelse, 1) if node.orelse else 0)
    if isinstance(node, ast.ExceptHandler):
        return 1 + nesting + inside(node.body, 1)
    if isinstance(node, ast.Match):
        return 1 + nesting + inside([node.subject]) + sum(
            inside([case.guard] if case.guard else []) + inside(case.body, 1) for case in node.cases)
    if isinstance(node, ast.IfExp):
        return 1 + nesting + inside([node.test]) + inside([node.body, node.orelse], 1)
    if isinstance(node, (*FUNCTIONS, ast.Lambda)):
        return inside(node.body if isinstance(node.body, list) else [node.body], 1)
    total = isinstance(node, ast.BoolOp) + (
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == name)
    return total + inside(ast.iter_child_nodes(node))


def python_functions(text):
    """[(name, first line, last line, cyclomatic, cognitive)]. A function inside another counts with it."""
    found = []

    def look(body, prefix):
        for node in body:
            if isinstance(node, FUNCTIONS):
                found.append((prefix + node.name, node.lineno, node.end_lineno, 1 + cyclomatic(node.body),
                              sum(cognitive(child, 0, node.name) for child in node.body)))
            elif isinstance(node, ast.ClassDef):
                look(node.body, f"{prefix}{node.name}.")
            else:
                for field in ("body", "orelse", "finalbody"):
                    inner = getattr(node, field, None)
                    if isinstance(inner, list):
                        look(inner, prefix)
    look(ast.parse(text).body, "")
    return found


def swift_functions(text):
    tokens, found = swift_score.tokens(swift_score.clean(text)), []
    for name, line, body in swift_score.functions(tokens):
        hard, branches = swift_score.measure(name, body)
        found.append((name, line, body[-1][1] if body else line, branches, hard))
    return found


MEASURES = {".py": python_functions, ".swift": swift_functions}


def worst_before(functions):
    """name -> its highest scores, because overloads share a name."""
    before = {}
    for name, _first, _last, branches, hard in functions:
        old = before.get(name, (0, 0))
        before[name] = max(old[0], branches), max(old[1], hard)
    return before


def too_complex(path, text, old_text, added, limits):
    """Functions this change made or touched that are over a limit, and weren't as bad before."""
    measure, found = MEASURES[PurePosixPath(path).suffix], []
    try:
        before = worst_before(measure(old_text)) if old_text else {}
    except (SyntaxError, ValueError, RecursionError, IndexError):
        before = {}
    for name, first, last, branches, hard in measure(text):
        if added.isdisjoint(range(first, last + 1)):
            continue
        old = before.get(name, (0, 0))
        over = [f"{kind} {value}, limit {limit}" for kind, value, limit, was in (
            ("cyclomatic", branches, limits.cyclomatic, old[0]), ("cognitive", hard, limits.cognitive, old[1]))
            if value > limit and value > was]
        if over:
            found.append(f"{path}:{first} {name}: {' and '.join(over)}")
    return found


# ---------------------------------------------------------------- copied code


def lines_of(text):
    """[(line number, the line)] that say something: no blanks, comments, imports or lone brackets."""
    return [(number, line) for number, line in enumerate(map(str.strip, text.split("\n")), 1)
            if re.search(r"\w", line) and not COMMENT.match(line) and not IMPORT.match(line)]


def copied(texts, added, size):
    """New blocks of `size` lines or more that are somewhere else too. texts: path -> text, of all code."""
    kept = {path: lines_of(text) for path, text in texts.items()}
    wanted = {}     # a block -> where this change added it
    for path in added:
        lines = kept.get(path, [])
        for i in range(len(lines) - size + 1):
            block = lines[i:i + size]
            if all(number in added[path] for number, _ in block):
                wanted.setdefault(tuple(line for _, line in block), []).append((path, i))
    others = {block: [] for block in wanted}
    for path, lines in kept.items():
        words = [line for _, line in lines]
        for i in range(len(words) - size + 1):
            block = tuple(words[i:i + size])
            if block in others:
                others[block].append((path, i))
    hits = {}
    for block, places in wanted.items():
        for path, i in places:
            other = next(((p, j) for p, j in others[block] if p != path or abs(i - j) >= size), None)
            if other:
                hits[path, i] = other
    found, seen = [], set()
    for (path, i), (other, j) in sorted(hits.items()):
        if (path, i) in seen:
            continue
        length = 0
        while hits.get((path, i + length)) == (other, j + length):      # one long copy, not many short ones
            seen.add((path, i + length))
            length += 1
        end = i + length + size - 2
        place = (path, kept[path][i][0], kept[path][end][0])
        twin = (other, kept[other][j][0], kept[other][j + length + size - 2][0])
        if (*twin, *place) not in seen:       # both halves are new: say it once
            seen.add((*place, *twin))
            found.append(f"{path}:{place[1]}-{place[2]} is the same as {other}:{twin[1]}-{twin[2]}")
    return found


# ---------------------------------------------------------------- tested lines


def cobertura(root, _folder):
    sources = [source.text.strip() for source in root.iter("source") if source.text]
    for node in root.iter("class"):
        hits = {int(line.get("number")): int(line.get("hits")) > 0 for line in node.findall("./lines/line")}
        name = node.get("filename") or ""
        yield [name, *(f"{source.rstrip('/')}/{name}" for source in sources)], hits


def lcov(text):
    name, hits = None, {}
    for line in text.splitlines():
        key, _, value = line.partition(":")
        if key == "SF":
            name, hits = value.strip(), {}
        elif key == "DA":
            number, count = value.split(",")[:2]
            hits[int(number)] = int(count) > 0
        elif line.strip() == "end_of_record" and name:
            yield [name], hits


def covered_lines(folder, report, tracked):
    """tracked path -> {line: was it run by a test}, from one report."""
    path = (folder / report)
    if report in tracked:
        raise ScoreError(f"{report} is saved in git, so it doesn't show what the tests did just now")
    if path.is_symlink() or not path.resolve().is_relative_to(folder) or not path.is_file():
        return None
    try:
        text = path.read_text(encoding="utf-8")
        entries = list(cobertura(ET.fromstring(text), folder) if text.lstrip().startswith("<") else lcov(text))
    except (OSError, ValueError, TypeError, ET.ParseError) as error:
        raise ScoreError(f"{report} can't be read ({error})") from None
    found, above = {}, [folder, *(folder / parent for parent in PurePosixPath(report).parents)]
    for names, hits in entries:
        for name in names:
            places = [Path(name)] if name.startswith("/") else [parent / name for parent in above]
            places = [place.resolve() for place in places]
            match = next((str(place.relative_to(folder)) for place in places
                          if place.is_relative_to(folder) and str(place.relative_to(folder)) in tracked), None)
            if match:
                lines = found.setdefault(match, {})
                for number, ran in hits.items():
                    lines[number] = lines.get(number, False) or ran
                break
    return found


def within(path, folders):
    return any(PurePosixPath(path).is_relative_to(folder) for folder in folders)


def tested(folder, added, tracked, limits):
    """(what to say, blockers, not measured)."""
    code = sorted(path for path in added if added[path])
    if not limits.coverage_reports:
        return "not measured", [], ["Tested lines: the profile names no coverage_reports"] if code else []
    reports = {report: covered_lines(folder, report, tracked) for report in limits.coverage_reports}
    lines, blockers, missing = {}, [], [name for name, report in reports.items() if report is None]
    for report in reports.values():
        for path, hits in (report or {}).items():
            into = lines.setdefault(path, {})
            for number, ran in hits.items():
                into[number] = into.get(number, False) or ran
    must = [path for path in code if within(path, limits.coverage_folders)]
    if missing and must:
        blockers.append(f"No tested lines to read: {', '.join(missing)} wasn't made by the checks")
    elif [path for path in must if path not in lines]:
        blockers.append("Not in any coverage report: " + ", ".join(path for path in must if path not in lines))
    ran = [lines[path][number] for path in must if path in lines for number in added[path] if number in lines[path]]
    untested = {path: sorted(n for n in added[path] if lines[path].get(n) is False) for path in must if path in lines}
    unmeasured = [path for path in code if path not in must]
    notes = [f"Tested lines, outside coverage_folders: {len(unmeasured)} changed code files"] if unmeasured else []
    if not ran:
        return "no changed lines to measure", blockers, notes
    share = 100 * sum(ran) / len(ran)
    said = f"{sum(ran)} of {len(ran)} changed lines ({share:.0f}%), at least {limits.changed_lines_tested_percent}%"
    if share < limits.changed_lines_tested_percent:
        where = "; ".join(f"{path}: {', '.join(map(str, some[:SHOWN]))}" for path, some in untested.items() if some)
        blockers.append(f"Too few changed lines are tested: {said}. Untested lines: {where}")
    return said, blockers, notes


# ---------------------------------------------------------------- all of it


def score(folder, base, head, limits, coverage=True):
    repo = Repo(folder)
    head = repo.commit(head)
    base = repo.git("merge-base", repo.commit(base), head).decode().strip()
    after, before = repo.files(head), repo.files(base)
    changed = [(old, new) for old, new in repo.changes(base, head)
               if new in after and PurePosixPath(new).suffix.lower() in CODE]
    added = {new: repo.added(base, head, old, new) for old, new in changed}
    code = {path: blob for path, blob in after.items() if PurePosixPath(path).suffix.lower() in CODE}
    blobs = repo.texts([*code.values(), *(before[old] for old, _ in changed if old in before)])
    texts = {path: blobs[blob] for path, blob in code.items() if blob in blobs}

    blockers, confirm, unmeasured, others = [], [], [], set()
    for old, new in changed:
        kind = PurePosixPath(new).suffix.lower()
        if not added[new]:
            continue
        if kind not in MEASURES or new not in texts:
            others.add(kind)
            continue
        try:
            found = too_complex(new, texts[new], blobs.get(before.get(old)), added[new], limits)
        except (SyntaxError, ValueError, RecursionError, IndexError) as error:
            unmeasured.append(f"Complexity of {new}: it couldn't be read ({type(error).__name__})")
            continue
        (blockers if kind == ".py" else confirm).extend(found)
    if others:
        unmeasured.append(f"Complexity of {', '.join(sorted(others))} files")
    said, untested, notes = tested(repo.folder, added, after, limits) if coverage else \
        ("not measured", [], ["Tested lines: the full check measures them"] if changed else [])
    copies = copied(texts, added, limits.copied_lines)
    return {"base": base, "head": head, "passed": not (blockers or untested), "changed_code_files": len(changed),
            "tested": said, "blockers": untested + blockers, "to_confirm": confirm + [f"Copied: {c}" for c in copies],
            "not_measured": unmeasured + notes}


def shown(result):
    lines = [f"Score of {result['head'][:7]} on top of {result['base'][:7]}: "
             f"{'within the limits' if result['passed'] else 'OVER THE LIMITS'}",
             f"  Changed code files: {result['changed_code_files']}. Tested: {result['tested']}."]
    for title, key in (("Blockers", "blockers"), ("To confirm by reading the code", "to_confirm"),
                       ("Not measured", "not_measured")):
        if result[key]:
            lines += [f"{title}:", *(f"  - {item}" for item in result[key])]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("profile")
    parser.add_argument("checkout", type=Path)
    parser.add_argument("--base", required=True, help="the target branch's commit")
    parser.add_argument("--head", default="HEAD")
    parser.add_argument("--without-coverage", action="store_true", help="leave tested lines to the full check")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = score(args.checkout, args.base, args.head, crewcontrol.load_profile(args.profile).quality,
                       coverage=not args.without_coverage)
    except (ScoreError, crewcontrol.PolicyError) as error:
        print(f"Can't score: {error}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2) if args.json else shown(result))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
