"""Edit helper for index.html, which no editor handles well: the file is 17 MB and the baked data is one line.
Each function reads and writes with newline="" (the default newline translation rewrites the whole file) and stops when
an anchor is not there exactly one time, so a wrong edit fails before it writes.
    from edlib import apply, regen, rewrite_json          (with tests/ on sys.path)
    apply("index.html", [(old, new), ...])                exact text replaces, each anchor exactly once
    regen("RACE_FIXES", table)                            const NAME = /*@GEN*/…/*@END*/;  written as one line of JSON
    rewrite_json("FEATURE_PICKS", fn)                     const NAME = /*@JSON*/…/*@END*/; fn(table) changes it, one row per line
Review the result with `git diff -U0 | grep '^[+-]' | cut -c1-170`, which keeps the data line out of the terminal.
The data block of a file that the sheet saved can hold a smaller form (plans/save-file-one-copy.md):
    read_block(html)                                      the block of a page text as an object, from any of the three forms
    spells_in(html)                                       the number of spells in that block, or -1 when it holds no data
    pack_block(data, gz=False)                            the text of form S, or of form G: the reference writer of the tests
    with_block(html, text)                                the page text with `text` as its data block"""
import base64
import gzip
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def _read(p):
    with open(p, encoding="utf-8", newline="") as f: return f.read()

def _write(p, s):
    with open(p, "w", encoding="utf-8", newline="") as f: f.write(s)

def apply(rel, edits):
    """Replace each `old` with its `new` in the file `rel` (a path from the repo root)."""
    p = ROOT / rel; s = _read(p)
    for i, (old, new) in enumerate(edits):
        n = s.count(old)
        assert n == 1, f"edit {i} in {rel}: anchor found {n} times: {old[:90]!r}"
        s = s.replace(old, new)
    _write(p, s); print(f"{rel}: {len(edits)} edits")

def _table(name, mark):
    p = ROOT / "index.html"; s = _read(p)
    rx = re.compile(r"(const " + re.escape(name) + r" = /\*@" + mark + r"\*/)(.*?)(/\*@END\*/;)", re.S)
    found = list(rx.finditer(s)); assert len(found) == 1, f"{name}: {len(found)} tables with the /*@{mark}*/ mark"
    return p, s, found[0]

def regen(name, table):
    """Write `table` as the generated table `const NAME = /*@GEN*/…/*@END*/;`."""
    p, s, m = _table(name, "GEN")
    _write(p, s[:m.start(2)] + json.dumps(table, ensure_ascii=False, separators=(",", ":")) + s[m.end(2):]); print("regenerated", name)

def fmt_table(table):
    """A {key: [row, ...]} table with one row per line, the form that a /*@JSON*/ table keeps in the page."""
    d = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"))
    return "{\n" + ",\n".join("    " + d(k) + ":[" + (",\n      " if len(v) > 1 else "").join(d(r) for r in v) + "]" for k, v in table.items()) + "\n  }"

def rewrite_json(name, fn):
    """Load the table `const NAME = /*@JSON*/…/*@END*/;`, let fn change it (in place, or by its return value) and write it back."""
    p, s, m = _table(name, "JSON")
    table = json.loads(m.group(2)); table = fn(table) or table
    _write(p, s[:m.start(2)] + fmt_table(table) + s[m.end(2):]); print("rewrote", name, len(table), "keys")


# ---- The forms of the data block (plans/save-file-one-copy.md) ----
# Plain: the block itself, and the only form of the published index.html. Form S: {"$t": [strings], "$d": block}, where a
# string of $d that starts with U+0001 is a token (the rest is an index into $t in base 36) and a real string with that
# first character has one more in front. Form G: {"$z": base64 of the gzip of the text of form S}.
BLOCK_RE = re.compile(r'(<script[^>]*id="source-data"[^>]*>)(.*?)(</script>)', re.S)
_DUMP = {"ensure_ascii": False, "separators": (",", ":")}
_B36 = "0123456789abcdefghijklmnopqrstuvwxyz"


def unpack_block(o):
    """The plain block for a parsed block of any form."""
    if isinstance(o, dict) and isinstance(o.get("$z"), str):
        o = json.loads(gzip.decompress(base64.b64decode(o["$z"])).decode("utf-8"))
    if not (isinstance(o, dict) and isinstance(o.get("$t"), list) and "$d" in o):
        return o
    t = o["$t"]

    def real(v):
        if isinstance(v, str):
            return v if v[:1] != "\x01" else v[1:] if v[1:2] == "\x01" else t[int(v[1:], 36)]
        if isinstance(v, list):
            return [real(x) for x in v]
        if isinstance(v, dict):
            return {k: real(x) for k, x in v.items()}
        return v
    return real(o["$d"])


def read_block(html):
    """The data block of the page text `html` as an object."""
    m = BLOCK_RE.search(html)
    assert m, "no #source-data block"
    return unpack_block(json.loads(m.group(2)))


def block_form(html):
    """ "plain", "S" or "G": the form of the data block in the page text `html`."""
    m = BLOCK_RE.search(html)
    assert m, "no #source-data block"
    head = m.group(2)[:8]
    return "G" if head.startswith('{"$z":') else "S" if head.startswith('{"$t":') else "plain"


def spells_in(html):
    """The number of spells in the data block of the page text `html`, or -1 when the block holds no data. A test that
    asks "is this file a full sheet?" compares this number with the open sheet's own. The size of the file is no such
    sign, because the form of the block sets it."""
    data = read_block(html) if BLOCK_RE.search(html) else None
    spells = data.get("spells") if isinstance(data, dict) else None
    return len(spells) if isinstance(spells, list) else -1


def _b36(n):
    out = ""
    while True:
        n, r = divmod(n, 36)
        out = _B36[r] + out
        if not n:
            return out


def pack_block(data, gz=False, least=40):
    """The text of form S of `data` (gz=True: of form G). The page has its own writer: this one is the outside writer
    that the tests give to the page's reader. A string goes into the table when it has `least` characters or more and
    occurs more than one time."""
    count: dict[str, int] = {}

    def walk(v):
        if isinstance(v, str):
            if len(v) >= least:
                count[v] = count.get(v, 0) + 1
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, dict):
            for x in v.values():
                walk(x)
    walk(data)
    at = {s: i for i, s in enumerate(s for s, n in count.items() if n > 1)}

    def tok(v):
        if isinstance(v, str):
            i = at.get(v)
            return "\x01" + _b36(i) if i is not None else "\x01" + v if v[:1] == "\x01" else v
        if isinstance(v, list):
            return [tok(x) for x in v]
        if isinstance(v, dict):
            return {k: tok(x) for k, x in v.items()}
        return v
    text = json.dumps({"$t": list(at), "$d": tok(data)}, **_DUMP)
    if not gz:
        return text
    return json.dumps({"$z": base64.b64encode(gzip.compress(text.encode("utf-8"), 6)).decode("ascii")}, **_DUMP)


def with_block(html, text):
    """The page text `html` with `text` as its data block."""
    m = BLOCK_RE.search(html)
    assert m, "no #source-data block"
    return html[:m.start(2)] + text + html[m.end(2):]
