"""Write the race lists of #source-data again from what the page loader reads from the 5etools mirror.
Run it after a change to the race code of the loader (etRaces, etRaceOut, etMergedRaces in index.html). The build
holds each race up to three times, and the three must agree (tests/test_races.py checks them):
  per-book lists   _meta.raw[book].races: the loader's own output for each book that has a 5etools code and a list
  main list        races: the list a rebuild makes from the per-book lists (the enabled books in order, the later book wins)
  carrier          bookRaces = {book: [name or entry]}: the per-book lists a second time, for a copy that an older build
                   updates (refreshRaceTables). A name stands for the main entry of that name.
It also sets _meta.textRev to TEXT_REV of the code. An older copy takes the new lists only when that revision is higher
than its own, so a change of the lists needs a higher TEXT_REV first. The script stops when the lists change and the
revision does not.
Needs `pip install playwright`, `playwright install chromium` and a local 5etools mirror (FIVETOOLS_ROOT).
Usage: python3 tests/splice_races.py [--dry]      --dry prints what would change and writes nothing"""
import asyncio
import json
import re
import sys
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import test_races as tr  # the mirror page, the per-book reader, the rebuild rule

dump = lambda v: json.dumps(v, ensure_ascii=False, separators=(",", ":"))

async def loader_lists(codes):
    async with async_playwright() as pw:
        b = await pw.chromium.launch(headless=True)
        ctx, page, errs = await tr.mirror_page(b, ROOT / "index.html")
        out = await page.evaluate(tr.BOOKS_JS, codes)
        await ctx.close(); await b.close()
    assert not errs, errs
    return out

def main():
    dry = "--dry" in sys.argv[1:]
    p = ROOT / "index.html"
    with open(p, encoding="utf-8", newline="") as f: html = f.read()
    m = re.search(r'<script[^>]*id="source-data"[^>]*>', html); rev = re.search(r"const TEXT_REV = (\d+)", html)
    assert m and rev, "no #source-data block, or no TEXT_REV in the code"
    a = m.end(); z = html.index("</script>", a)
    text = html[a:z]; D = json.loads(text)
    assert dump(D) == text, "the data block does not round-trip: a write would change more than the races"
    code_rev = int(rev.group(1)); meta = D["_meta"]
    js = asyncio.run(loader_lists(tr.book_codes(D)))
    changed = {}
    for bk, d in meta["raw"].items():
        old = d.get("races") or []
        if not old or bk not in js: continue   # a book with no list in the build, or with no 5etools code, stays as it is
        new = js[bk]
        assert [r["name"] for r in new] == [r["name"] for r in old], f"{bk}: the loader reads other race names than the build holds"
        n = sum(1 for x, y in zip(old, new, strict=True) if tr.canon(x) != tr.canon(y))
        if n: changed[bk] = n; d["races"] = new
    rule = tr.rebuilt(D); names = [r["name"] for r in D["races"]]
    assert names == list(rule), "the main list and a rebuild name other races, or in another order"
    main_changed = [n for n, r in zip(names, D["races"], strict=True) if tr.canon(r) != tr.canon(rule[n][1])]
    D["races"] = [rule[n][1] for n in names]
    top = {r["name"]: r for r in D["races"]}; car = {}
    for bk, d in meta["raw"].items():
        if d.get("races") and bk in js: car[bk] = [r["name"] if tr.canon(top.get(r["name"])) == tr.canon(r) else r for r in d["races"]]
    car_changed = tr.canon(D.get("bookRaces")) != tr.canon(car)
    D["bookRaces"] = car
    nref = sum(isinstance(x, str) for L in car.values() for x in L); nobj = sum(isinstance(x, dict) for L in car.values() for x in L)
    print(f"per-book lists: {sum(changed.values())} entries changed in {len(changed)} of {len(car)} books", dict(sorted(changed.items())) if changed else "")
    print(f"main list: {len(main_changed)} of {len(names)} entries changed", main_changed[:12], "..." if len(main_changed) > 12 else "")
    print(f"carrier: {len(car)} books, {nref} names of main entries, {nobj} whole entries" + (" (changed)" if car_changed else ""))
    moved = bool(changed or main_changed or car_changed)
    if moved and (meta.get("textRev") or 0) >= code_rev:
        sys.exit(f"STOP: the lists changed and the data is at revision {meta.get('textRev')}, the same as TEXT_REV. Raise TEXT_REV in index.html first, or an older copy keeps its old lists.")
    print(f"revision: _meta.textRev {meta.get('textRev')} -> {code_rev}")
    meta["textRev"] = code_rev
    out = dump(D)
    if dry or out == text: print("nothing written" + (" (--dry)" if dry else ": the build is up to date")); return
    with open(p, "w", encoding="utf-8", newline="") as f: f.write(html[:a] + out + html[z:])
    print(f"wrote index.html ({len(out) - len(text):+,} characters of data)")

if __name__ == "__main__":
    main()
