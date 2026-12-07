"""Add a 5etools homebrew book to #source-data as a loaded source (the Griffon's Saddlebag books, 2.192.0).

Usage, from the repo root:
  python3 tests/splice_brew.py BREW.json --name "Book name" [--dry] [--save-raw FILE]

The page's own loader converts the brew. A headless copy of index.html reads the 5etools mirror (FIVETOOLS_ROOT,
default ~/My Drive/5etools) at http://mirror.test, with the entries of the brew added to the category files, and
fetch5etoolsBook returns the book in the sheet's schema, as if the book were on a 5etools server. Two things come
from outside that call. The loader applies a magic variant only to base weapons of the same book, and a brew has none:
the brew's variants go on the PHB base weapons (etVariantWeapons, as the PHB extraction does for the official variants),
with their name affixes for item weights (build_item_variant_affixes in build-data.py). The loader keeps the text of a
magic item only when it names charges or daily uses, and the build's main item text table has the text of nearly each
official magic item (the hover card reads it): each magic item of the brew gets its text (etText, cut at 1600 characters).

The book then goes in the way doLoadBook and mergeBook put a loaded book in: the per-book copy in _meta.raw, the
name at the end of _meta.books (not in bakedBooks, so it lists under "Other sources" like the Wayfinder's Guide, and
a rebuild lets its entries sit beside an official entry of the same name), and its entries in the main lists. An
update gives an older copy the book through additiveMergeSources: a new book name, a new per-book copy, and each
entry the copy lacks. That merge keys the main lists by lowercase name, so an entry of the brew that has the name of
an entry the build already holds would replace the official one in every updated copy. The script stops on such a
name (exit 1) and lists them. --over BOOK permits the names that an earlier brew book of the build holds: the later
book wins, as it does when the page merges its books (Book 2 reprints the saddlebag artifact of Book 1).

INVARIANTS
- Nothing in the blob changes except the new book: entries are added, never replaced (exit 1 on a name collision),
  and the entries the build holds keep their order.
- The blob is written byte-safe: json.dumps(ensure_ascii=False, separators=(",", ":")) of the parsed blob must equal
  the original text before any change, or the script stops.
"""

from __future__ import annotations

import argparse
import asyncio
import itertools
import json
import os
import re
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ET = Path(os.path.expanduser(os.environ.get("FIVETOOLS_ROOT", "~/My Drive/5etools")))
INDEX = ROOT / "index.html"
BLOB_RE = re.compile(r'(<script[^>]*id="source-data"[^>]*>)(.*?)(</script>)', re.DOTALL)

# category file of the mirror -> {its array key: the brew's key}
INJECT = {
    "races.json": {"race": "race", "subrace": "subrace"},
    "fluff-races.json": {"raceFluff": "raceFluff"},
    "backgrounds.json": {"background": "background"},
    "feats.json": {"feat": "feat"},
    "items-base.json": {"baseitem": "baseitem"},
    "items.json": {"item": "item", "itemGroup": "itemGroup"},
    "languages.json": {"language": "language"},
    "optionalfeatures.json": {"optionalfeature": "optionalfeature"},
    "magicvariants.json": {"magicvariant": "magicvariant"},
}
NAMED = ["races", "backgrounds", "feats", "spells", "weapons", "armor", "monsters"]   # mergeBook: keyed by name
KEYED = ["acItems", "spellBonusItems"]                                                  # keyed by .n, localeCompare order
STRINGS = ["languages", "tools", "itemNames", "futuristic", "modern", "renaissance", "containers", "attuneItems",
           "magicItems", "attackSpells"]                                               # union, then .sort()
MAPS = ["packs", "itemWeights", "itemText", "itemSpells", "spellUpcast", "itemAdvText", "magicWeapons",
        "optionalFeatures", "itemVariantAffixes"]                                      # Object.assign

EXTRACT_JS = """async ([code, variants]) => {
  const base = "http://mirror.test"; await fetchBookCatalog(base);
  const d = await fetch5etoolsBook(base, code);
  const ib = await (await fetch(base + "/data/items-base.json")).json(), items = await (await fetch(base + "/data/items.json")).json();
  const full = {};   // each magic item's description: the loader keeps only items with charges or daily uses, the build's main table has them all
  [[ib, "baseitem"], [items, "item"]].forEach(([coll, key]) => (coll[key] || []).forEach(it => {
    if(it.source !== code || !it.name || !(ET_MAGIC_RARITY.has(it.rarity) || it.wondrous || it.reqAttune)) return;
    const txt = etText(it.entries || []); if(txt) full[it.name] = txt.slice(0, 1600); }));
  d.itemText = Object.assign(full, d.itemText || {});
  let tags = 0;   // a tag the loader leaves in a field it does not render (a monster's speed note) becomes its display text
  const walk = v => { if(typeof v === "string"){ if(v.includes("{@")){ tags++; return etTags(v); } return v; }
    if(Array.isArray(v)) return v.map(walk);
    if(v && typeof v === "object"){ for(const k in v) v[k] = walk(v[k]); } return v; };
  return JSON.stringify({d: walk(d), vw: etVariantWeapons(ib, {magicvariant: variants}, "PHB"), tags});
}"""
ORDER_JS = "names => names.slice().sort((a, b) => a.localeCompare(b))"


def blob_parts(html: str) -> tuple[re.Match[str], dict]:
    m = BLOB_RE.search(html)
    if not m:
        sys.exit("no #source-data block in index.html")
    d = json.loads(m.group(2))
    if dump(d) != m.group(2):
        sys.exit("the blob does not round-trip byte for byte; stop before any change")
    return m, d


def dump(d: object) -> str:
    return json.dumps(d, ensure_ascii=False, separators=(",", ":"))


def brew_codes(brew: dict) -> list[str]:
    return [s["json"] for s in brew.get("_meta", {}).get("sources", []) if s.get("json")]


def served(rel: str, brew: dict, code: str) -> bytes | None:
    """The mirror's file at data/<rel>, with the brew's entries added; None = 404."""
    lc = code.lower()
    if rel == f"bestiary/bestiary-{lc}.json":
        return dump({"monster": brew.get("monster", [])}).encode()
    if rel == f"bestiary/fluff-bestiary-{lc}.json":
        return dump({"monsterFluff": brew.get("monsterFluff", [])}).encode()
    if rel == "class/index.json":
        idx = json.loads((ET / "data" / rel).read_text(encoding="utf-8"))
        idx["brew-" + lc] = f"class-brew-{lc}.json"
        return dump(idx).encode()
    if rel == f"class/class-brew-{lc}.json":
        return dump({k: brew.get(k, []) for k in ("class", "subclass", "classFeature", "subclassFeature")}).encode()
    if rel == "spells/index.json":
        idx = json.loads((ET / "data" / rel).read_text(encoding="utf-8"))
        if brew.get("spell"):
            idx[code] = f"spells-brew-{lc}.json"
        return dump(idx).encode()
    if rel == f"spells/spells-brew-{lc}.json":
        return dump({"spell": brew.get("spell", [])}).encode()
    if rel == "spells/sources.json":   # class lists of the brew's spells, from their own classes field
        src = json.loads((ET / "data" / rel).read_text(encoding="utf-8"))
        own: dict = {}
        for sp in brew.get("spell", []):
            cl = [c for c in (sp.get("classes") or {}).get("fromClassList", []) if c.get("name")]
            if cl:
                own[sp["name"]] = {"class": [{"name": c["name"], "source": c.get("source", "PHB")} for c in cl]}
        if own:
            src[code] = own
        return dump(src).encode()
    f = ET / "data" / rel
    if not f.is_file():
        return None
    if rel in INJECT:
        d = json.loads(f.read_text(encoding="utf-8"))
        for key, bkey in INJECT[rel].items():
            if brew.get(bkey):
                d[key] = d.get(key, []) + brew[bkey]
        return dump(d).encode()
    return f.read_bytes()


async def extract(brew: dict, code: str) -> tuple[dict, dict, list[str]]:
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        ctx = await browser.new_context()
        errs: list[str] = []

        async def mirror(route):
            rel = urllib.parse.unquote(route.request.url.split("/data/", 1)[-1].split("?")[0])
            body = served(rel, brew, code)
            cors = {"Access-Control-Allow-Origin": "*"}
            if body is None:
                await route.fulfill(status=404, body="", headers=cors)
            else:
                await route.fulfill(status=200, body=body, content_type="application/json", headers=cors)
        await ctx.route("http://mirror.test/**", mirror)
        page = await ctx.new_page()
        page.on("pageerror", lambda e: errs.append(str(e)[:300]))
        await page.goto(INDEX.as_uri(), wait_until="load", timeout=180000)
        await page.wait_for_function("typeof _initDone !== 'undefined' && _initDone === true", timeout=120000)
        got = json.loads(await page.evaluate(EXTRACT_JS, [code, brew.get("magicvariant", [])]))
        await browser.close()
    if got["tags"]:
        print(f"rendered {got['tags']} strings that still held a tag")
    return got["d"], got["vw"], errs


async def locale_order(names: list[str]) -> list[str]:
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()
        out = await page.evaluate(ORDER_JS, names)
        await browser.close()
    return out


def variant_affixes(brew: dict) -> dict:
    """build_item_variant_affixes for the brew's own variants: {"prefix|suffix": weight multiplier}."""
    out = {}
    for v in brew.get("magicvariant", []):
        inh = v.get("inherits", {})
        pre, suf = (inh.get("namePrefix") or "").lower(), (inh.get("nameSuffix") or "").lower()
        if pre or suf:
            out[pre + "|" + suf] = inh.get("weightMult") or v.get("weightMult") or 1
    return out


def book_of(raw: dict, vw: dict, brew: dict) -> dict:
    """The per-book copy: the loader's output, its global AC and spell-bonus lists cut to the book's own items, plus
    the brew's variants on the PHB weapons and their weight affixes."""
    own = {it.get("name") for it in brew.get("item", []) + brew.get("baseitem", [])}
    for k in KEYED:
        raw[k] = [x for x in raw.get(k, []) if x.get("n") in own]
    raw["magicWeapons"] = {**vw, **raw.get("magicWeapons", {})}
    aff = variant_affixes(brew)
    if aff:
        raw["itemVariantAffixes"] = {**aff, **raw.get("itemVariantAffixes", {})}
    return raw


def rename_named(blob: dict, book: dict, abbr: str) -> list[str]:
    """An entry of a name list (a monster, a race) whose name the build already holds gets the brew's abbreviation,
    "Ghost Dragon (TGS2)", as "Warforged (UA)" has: both stay choosable and the update merge replaces neither."""
    out = []
    for cat in NAMED:
        have = {str(x.get("name", "")).lower() for x in blob.get(cat, []) if isinstance(x, dict)}
        for x in book.get(cat, []):
            if str(x.get("name", "")).lower() in have:
                new = f"{x['name']} ({abbr})"
                out.append(f"{cat}: {x['name']} -> {new}")
                x["name"] = new
    return out


def entry_key(x: object) -> str:
    """The key the merges use: a name list by lowercase name, an AC or spell-bonus list by .n, a string list by the string."""
    if isinstance(x, dict):
        return x["n"] if "n" in x else str(x.get("name", "")).lower()
    return str(x)


def over_keys(blob: dict, books: list[str]) -> set[tuple[str, str]]:
    """(category, key) of each entry that the per-book copies of these earlier books hold."""
    out = set()
    for bk in books:
        raw = blob["_meta"]["raw"].get(bk)
        if not isinstance(raw, dict):
            sys.exit(f"--over {bk!r}: the build has no such book")
        for cat, v in raw.items():
            if isinstance(v, dict) and cat in MAPS:
                out |= {(cat, k) for k in v}
            elif isinstance(v, list):
                out |= {(cat, entry_key(x)) for x in v}
    return out


def collisions(blob: dict, book: dict) -> list[tuple[str, str]]:
    """(category, key) of each entry of the book whose key the build already holds (the update merge would replace it)."""
    out = []
    for cat in NAMED + KEYED + ["itemNames", "magicItems", "attuneItems"]:   # the last three: one item name for two items
        have = {entry_key(x) for x in blob.get(cat, [])}
        out += [(cat, entry_key(x)) for x in book.get(cat, []) if entry_key(x) in have]
    for cat in MAPS:
        have = blob.get(cat) or {}
        out += [(cat, k) for k in (book.get(cat) or {}) if k in have]
    for cn, subs in (book.get("subclasses") or {}).items():
        cls = next((c for c in blob.get("classes", []) if c.get("name") == cn), None)
        if cls is None:
            out.append(("subclasses", f"no class {cn} in the build"))
            continue
        shorts = {s.get("short") for s in cls.get("subclasses", [])}
        names = {s.get("name") for s in cls.get("subclasses", [])}
        out += [("subclasses", f"{cn} {s.get('short')}") for s in subs if s.get("short") in shorts or s.get("name") in names]
    return out


def u16(s: str) -> bytes:
    return s.encode("utf-16-be")   # the order of JS .sort() on strings: UTF-16 code units


def add_in_order(cur: list[str], add: list[str]) -> list[str]:
    """mergeBook unions and sorts. A sorted list takes the new names in their places; a list the build keeps in runs (a
    later book's names after the sorted rest, "Zulkoon", "Abracadabrus") takes them at the end, as the update merge
    does. Either way the entries the build holds keep their order."""
    if all(u16(x) <= u16(y) for x, y in itertools.pairwise(cur)):
        return sorted(cur + add, key=u16)
    return cur + sorted(add, key=u16)


async def merge(blob: dict, book: dict, name: str) -> list[str]:
    """mergeBook(blob, book, name) for a book with no collision: only additions. Returns notes."""
    notes = []
    for cat in NAMED:
        add = book.get(cat) or []
        if add:
            blob.setdefault(cat, []).extend(add)
            notes.append(f"{cat} +{len(add)}")
    for cn, subs in (book.get("subclasses") or {}).items():
        cls = next(c for c in blob["classes"] if c.get("name") == cn)
        cls.setdefault("subclasses", []).extend(subs)
        notes.append(f"{cn} subclasses +{len(subs)}")
    for cat in KEYED:
        add = book.get(cat) or []
        if add:
            cur = blob.setdefault(cat, [])
            have = [x["n"] for x in cur]
            if await locale_order(have) == have:   # mergeBook sorts the whole list by localeCompare
                byn = {x["n"]: x for x in cur + add}
                blob[cat] = [byn[n] for n in await locale_order([x["n"] for x in cur + add])]
            else:
                byn = {x["n"]: x for x in add}
                blob[cat] = cur + [byn[n] for n in await locale_order(list(byn))]
                notes.append(f"{cat}: the build's list is in runs, the book's entries go at the end")
            notes.append(f"{cat} +{len(add)}")
    for cat in STRINGS:
        add = [x for x in (book.get(cat) or []) if x not in set(blob.get(cat, []))]
        if add:
            blob[cat] = add_in_order(blob.setdefault(cat, []), add)
            notes.append(f"{cat} +{len(add)}")
    for cat in MAPS:
        add = book.get(cat) or {}
        if add:
            blob.setdefault(cat, {}).update(add)
            notes.append(f"{cat} +{len(add)}")
    tc = book.get("toolCats") or {}
    for k in ("artisan", "instrument"):
        add = [x for x in tc.get(k, []) if x not in set(blob.get("toolCats", {}).get(k, []))]
        if add:
            blob["toolCats"][k] = add_in_order(blob["toolCats"].setdefault(k, []), add)
            notes.append(f"toolCats.{k} +{len(add)}")
    if book.get("classSpells") or book.get("classes") or book.get("subAug"):
        sys.exit("the book has class spells, classes or subclass additions: extend merge() first")
    meta = blob["_meta"]
    meta["books"].append(name)
    meta["raw"][name] = book
    return notes


def main() -> None:
    ap = argparse.ArgumentParser(description="Add a 5etools homebrew book to #source-data as a loaded source.")
    ap.add_argument("brew", type=Path)
    ap.add_argument("--name", required=True, help="the book's name in the sheet (Settings, Enabled sources)")
    ap.add_argument("--dry", action="store_true", help="report only; write nothing")
    ap.add_argument("--save-raw", type=Path, help="write the per-book copy to this file")
    ap.add_argument("--over", action="append", default=[], help="an earlier brew book of the build whose entries this book may replace")
    a = ap.parse_args()
    brew = json.loads(a.brew.read_text(encoding="utf-8"))
    codes = brew_codes(brew)
    if len(codes) != 1:
        sys.exit(f"expected one source in the brew, found {codes}")
    html = INDEX.read_text(encoding="utf-8")
    m, blob = blob_parts(html)
    if a.name in blob["_meta"].get("books", []):
        sys.exit(f"{a.name!r} is already a book of the build")
    raw, vw, errs = asyncio.run(extract(brew, codes[0]))
    if errs:
        sys.exit("script errors in the page: " + "; ".join(errs))
    book = book_of(raw, vw, brew)
    if a.save_raw:
        a.save_raw.write_text(dump(book), encoding="utf-8")
    counts = {k: len(v) for k, v in book.items() if isinstance(v, (list, dict)) and len(v)}
    subs = sum(len(v) for v in (book.get("subclasses") or {}).values())
    print(f"{a.name} [{codes[0]}]: {counts}; subclasses {subs}")
    left = re.findall(r"\{@\w+[^}]*\}", dump(book))
    print(f"unrendered tags: {len(left)}" + (f" e.g. {left[:5]}" if left else ""))
    abbr = brew["_meta"]["sources"][0].get("abbreviation") or codes[0]
    for line in rename_named(blob, book, abbr):
        print("renamed " + line)
    hits = collisions(blob, book)
    mine = over_keys(blob, a.over)
    for cat, key in (h for h in hits if h in mine):
        print(f"replaces the entry of {' or '.join(a.over)}: {cat}: {key}")
    hits = [h for h in hits if h not in mine]
    if hits:
        print(f"{len(hits)} names that the build already holds:\n  " + "\n  ".join(f"{c}: {k}" for c, k in hits))
        sys.exit(1)
    print("no name collisions")
    notes = asyncio.run(merge(blob, book, a.name))
    print("merge: " + ", ".join(notes))
    if a.dry:
        return
    new = html[:m.start(2)] + dump(blob) + html[m.end(2):]
    with open(INDEX, "w", encoding="utf-8", newline="") as fh:
        fh.write(new)
    print(f"wrote index.html (+{len(new) - len(html)} bytes)")


if __name__ == "__main__":
    main()
