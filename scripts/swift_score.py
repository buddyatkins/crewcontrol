"""Cognitive and cyclomatic complexity of Swift functions, for code_score.py. Reads source as text and runs none of it.

Cognitive follows the SonarSource rules, with guard counted like if. Cyclomatic is 1 + each if, guard, for,
while, repeat, non-default case, catch, &&, || and ternary. It counts words, it isn't a compiler: quotes and
question marks inside a regex literal can make a number too high. So a person or a reader confirms it.
"""
import re

TOKEN = re.compile(r"[A-Za-z_$][A-Za-z0-9_]*|`[^`]*`|\d[\d_.a-fA-FxXoObB]*|&&|\|\||\?\?|->|==|!=|<=|>=|\.\.[.<]|\S")


def clean(src):
    """Drop comments and string text, keeping the code inside \\( ) interpolations and every newline."""
    out, i, n = [], 0, len(src)
    stack = []  # ["str", hashes, multi] or ["interp", paren_depth]
    while i < n:
        c = src[i]
        if stack and stack[-1][0] == "str":
            _, hashes, multi = stack[-1]
            close = ('"""' if multi else '"') + "#" * hashes
            escape = "\\" + "#" * hashes
            if src.startswith(close, i):
                stack.pop()
                out.append('"')
                i += len(close)
            elif src.startswith(escape + "(", i):
                stack.append(["interp", 1])
                out.append(" (")
                i += len(escape) + 1
            elif src.startswith(escape, i):
                i += len(escape) + 1
            else:
                if c == "\n":
                    out.append(c)
                i += 1
            continue
        if src.startswith("//", i):
            while i < n and src[i] != "\n":
                i += 1
            continue
        if src.startswith("/*", i):
            depth, i = 1, i + 2
            while i < n and depth:
                if src.startswith("/*", i):
                    depth, i = depth + 1, i + 2
                elif src.startswith("*/", i):
                    depth, i = depth - 1, i + 2
                else:
                    if src[i] == "\n":
                        out.append("\n")
                    i += 1
            continue
        opening = re.compile(r'(#*)("""|")').match(src, i)
        if opening:
            stack.append(["str", len(opening.group(1)), opening.group(2) == '"""'])
            out.append('"')
            i = opening.end()
            continue
        if stack and c == "(":
            stack[-1][1] += 1
        elif stack and c == ")":
            stack[-1][1] -= 1
            if not stack[-1][1]:
                stack.pop()
        out.append(c)
        i += 1
    return "".join(out)


def tokens(src):
    result = []
    for number, line in enumerate(src.split("\n"), 1):
        for m in TOKEN.finditer(line):
            result.append((m.group(), number, m.start() == 0 or line[m.start() - 1].isspace()))
    return result


def matching(toks, i):
    depth = 0
    for j in range(i, len(toks)):
        depth += {"{": 1, "}": -1}.get(toks[j][0], 0)
        if not depth:
            return j
    return len(toks) - 1


def functions(toks):
    i = 0
    while i < len(toks):
        word = toks[i][0]
        prev = toks[i - 1][0] if i else ""
        is_func = word == "func" or (word in ("init", "subscript") and prev != "."
                                     and i + 1 < len(toks) and toks[i + 1][0] in "(?<")
        if not (is_func or word == "var"):
            i += 1
            continue
        name = toks[i + 1][0] if word in ("func", "var") else word
        depth, j = 0, i + 1
        while j < len(toks):
            t = toks[j][0]
            depth += {"(": 1, "[": 1, ")": -1, "]": -1}.get(t, 0)
            if not depth and t == "{":
                break
            if not depth and (t in ("=", "}") and not (is_func and t == "=")):
                j = None
                break
            if not depth and word == "var" and toks[j][1] != toks[i][1]:
                j = None
                break
            j += 1
        if j is None or j >= len(toks):
            i += 1
            continue
        end = matching(toks, j)
        yield name, toks[i][1], toks[j + 1:end]
        i = end + 1


def measure(name, body):
    cognitive, cyclomatic = 0, 1
    braces = []  # (kind, nests)
    pending = []  # (kind, paren depth, brace depth)
    braces_closed = None
    last_op = {0: None}
    parens = 0
    ternaries = []
    for i, (t, line, spaced) in enumerate(body):
        prev = body[i - 1][0] if i else ""
        nxt = body[i + 1][0] if i + 1 < len(body) else ""
        nesting = sum(nests for _, nests in braces) + len(ternaries)
        if i and line != body[i - 1][1]:
            if t not in ("&&", "||") and prev not in ("&&", "||", "(", "!"):
                last_op[parens] = None
            ternaries = [d for d in ternaries if d < parens or t == ":"]
        if t in ("(", "["):
            parens += 1
            last_op[parens] = None
        elif t in (")", "]"):
            parens -= 1
            ternaries = [d for d in ternaries if d <= parens]
        elif t in (",", ";", "=", "return"):
            last_op[parens] = None
            if t != "=" and t != "return":
                ternaries = [d for d in ternaries if d < parens]
        elif t in ("&&", "||"):
            cyclomatic += 1
            if last_op.get(parens) != t:
                cognitive += 1
                last_op[parens] = t
        elif t == "?" and spaced and prev != "?":
            cyclomatic += 1
            cognitive += 1 + nesting
            ternaries.append(parens)
        elif prev == "." or (t in ("if", "guard", "for", "while", "switch", "catch", "repeat")
                             and (nxt == ":" or prev in ("(", ","))):
            continue  # a member name or an argument label such as `run(x, for: y)`
        elif t in ("if", "guard", "for", "while", "switch", "catch", "repeat"):
            if t == "while" and prev == "}" and braces_closed == "repeat":
                continue
            cyclomatic += t != "switch"
            cognitive += 1 if (t == "if" and prev == "else") else 1 + nesting
            pending.append((t, parens, len(braces)))
            last_op[parens] = None
        elif t == "else":
            if pending and pending[-1][0] == "guard":
                continue
            cognitive += 1
            if nxt != "if":
                pending.append(("else", parens, len(braces)))
        elif t == "case" and braces and braces[-1][0] == "switch":
            cyclomatic += 1
        elif t in ("break", "continue") and nxt and body[i + 1][1] == line and re.match(r"[A-Za-z_]", nxt) \
                and nxt not in ("case", "default"):
            cognitive += 1
        elif t == name and nxt == "(":
            cognitive += 1
        elif t == "{":
            if pending and pending[-1][1:] == (parens, len(braces)):
                braces.append((pending.pop()[0], 1))
            else:
                braces.append(("plain", 0) if prev in ("do", "defer") else ("closure", 1))
            last_op[parens] = None
            ternaries = []
        elif t == "}":
            braces_closed = braces.pop()[0] if braces else None
            last_op[parens] = None
            ternaries = []
    return cognitive, cyclomatic
