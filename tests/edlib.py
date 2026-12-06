"""Edit helper for index.html, which no editor handles well: the file is 17 MB and the baked data is one line.
Each function reads and writes with newline="" (the default newline translation rewrites the whole file) and stops when
an anchor is not there exactly one time, so a wrong edit fails before it writes.
    from edlib import apply, regen, rewrite_json          (with tests/ on sys.path)
    apply("index.html", [(old, new), ...])                exact text replaces, each anchor exactly once
    regen("RACE_FIXES", table)                            const NAME = /*@GEN*/…/*@END*/;  written as one line of JSON
    rewrite_json("FEATURE_PICKS", fn)                     const NAME = /*@JSON*/…/*@END*/; fn(table) changes it, one row per line
Review the result with `git diff -U0 | grep '^[+-]' | cut -c1-170`, which keeps the data line out of the terminal."""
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
