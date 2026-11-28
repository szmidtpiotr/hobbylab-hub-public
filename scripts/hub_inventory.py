"""JavaScript scanner shared by the hub tests and scripts/parity_hub2.py.

The hub frontend is plain ES modules with no build step, so these helpers
read the source text directly. They classify every character (code, string,
template text, regex, comment) so that braces and quotes inside strings or
comments never confuse the matching of brackets.
"""

import re
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=256)
def js_kinds(src: str) -> list[str]:
    """Classify every character: 'c' code, 's' string/template/regex text, 'm' comment.

    Cached by source text (the parity checker scans many near-identical copies);
    the returned list is shared and must be treated as read-only.
    """
    kinds = ["c"] * len(src)

    def regex_allowed(i: int) -> bool:
        j = i - 1
        while j >= 0 and (src[j].isspace() or kinds[j] == "m"):
            j -= 1
        if j < 0 or src[j] in "(,=:[!&|?{};+-*%<>~^":
            return True
        word = re.search(r"(\w+)$", src[max(0, j - 10):j + 1])
        return bool(word) and word.group(1) in ("return", "typeof", "case", "in", "of")

    def code(i: int, top: bool = False) -> int:
        """Scan code; inside a `${` stop after its closing brace."""
        n, depth = len(src), 1
        while i < n:
            ch, nxt = src[i], src[i + 1:i + 2]
            if ch == "/" and nxt in ("/", "*"):
                end = src.find("\n" if nxt == "/" else "*/", i + 2)
                end = n if end < 0 else end + (0 if nxt == "/" else 2)
                kinds[i:end] = ["m"] * (end - i)
                i = end
            elif ch == "/" and regex_allowed(i):
                j, in_class = i + 1, False
                while j < n and (src[j] != "/" or in_class):
                    if src[j] == "\\":
                        j += 1
                    elif src[j] in "[]":
                        in_class = src[j] == "["
                    j += 1
                kinds[i + 1:j] = ["s"] * (j - i - 1)
                i = j + 1
            elif ch in "'\"":
                j = i + 1
                while j < n and src[j] != ch:
                    j += 2 if src[j] == "\\" else 1
                kinds[i + 1:j] = ["s"] * (min(j, n) - i - 1)
                i = j + 1
            elif ch == "`":
                i = template(i + 1)
            else:
                if not top and ch in "{}":
                    depth += 1 if ch == "{" else -1
                    if depth == 0:
                        kinds[i] = "s"
                        return i + 1
                i += 1
        return i

    def template(i: int) -> int:
        n = len(src)
        while i < n:
            if src[i] == "\\":
                kinds[i:i + 2] = ["s", "s"]
                i += 2
            elif src[i] == "`":
                return i + 1
            elif src[i:i + 2] == "${":
                kinds[i:i + 2] = ["s", "s"]
                i = code(i + 2)
            else:
                kinds[i] = "s"
                i += 1
        return i

    code(0, top=True)
    return kinds


def js_closing(src: str, kinds: list[str], open_at: int) -> int:
    """Index of the bracket that closes the one at `open_at` (code characters only)."""
    pairs, stack = {"{": "}", "(": ")", "[": "]"}, []
    for i in range(open_at, len(src)):
        if kinds[i] != "c":
            continue
        if src[i] in pairs:
            stack.append(pairs[src[i]])
        elif src[i] in "})]":
            assert stack and stack.pop() == src[i], f"unbalanced brackets near offset {i}"
            if not stack:
                return i
    raise AssertionError("unclosed bracket")


JS_KEY = re.compile(r"""(?:async\s+)?(?:'([^']+)'|"([^"]+)"|([A-Za-z_$][\w$]*))\s*[:(]""")


def js_own_keys(src: str, kinds: list[str], start: int, end: int) -> list[tuple[str, int]]:
    """Own top-level keys (name, line) of the object literal src[start] == '{'; spreads skipped."""
    keys, depth, at_entry = [], 0, True
    for i in range(start + 1, end):
        if kinds[i] != "c":
            continue
        ch = src[i]
        if depth == 0 and at_entry and not ch.isspace():
            at_entry = False
            found = JS_KEY.match(src, i)
            if found:
                keys.append((next(g for g in found.groups() if g), src.count("\n", 0, i) + 1))
        if ch in "{([":
            depth += 1
        elif ch in "})]":
            depth -= 1
        elif ch == "," and depth == 0:
            at_entry = True
    return keys


def js_action_tables(path: Path) -> list[tuple[str, list[tuple[str, int]]]]:
    """Every action table of one hub module: (label, [(action name, line), ...])."""
    return js_action_tables_of(path.read_text(encoding="utf-8"))


def js_action_tables_of(src: str) -> list[tuple[str, list[tuple[str, int]]]]:
    """Same as js_action_tables, from the module's source text."""
    kinds = js_kinds(src)
    tables = []
    # `export const actions = {`, `boardActions`, hub.js's `const ACTIONS = {`.
    for m in re.finditer(r"^(?:export )?const (ACTIONS|\w*[Aa]ctions)\s*=\s*\{", src, re.M):
        tables.append((m.group(1), m.end() - 1))
    # `export function makeActions() { ... return {` (and `const base = {` in boxes.js).
    for fn in re.finditer(r"^export function (\w*[Aa]ctions)\([^)]*\)\s*\{", src, re.M):
        body_start = fn.end() - 1
        body_end = js_closing(src, kinds, body_start)
        for obj in re.finditer(r"^  (?:return|const \w+ =)\s*\{", src[body_start:body_end], re.M):
            tables.append((fn.group(1), body_start + obj.end() - 1))
    return [(name, js_own_keys(src, kinds, at, js_closing(src, kinds, at))) for name, at in tables]
