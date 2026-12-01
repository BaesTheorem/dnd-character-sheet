"""Item weight tests (2.174.2): every item whose 5eTools data gives a weight gets it in the inventory.
The oracle is the 5eTools data itself (FIVETOOLS_DATA, default ~/My Drive/5etools/data), resolved the way 5eTools
does it: the item's own `weight`, else its `_copy` source's, else its `baseItem`'s; 2024 entries never count.
The "before" build is read from git (BASE, the release before the fix) and MUST fail the coverage check.
Needs `pip install playwright` and `playwright install chromium`.
Usage: python3 tests/test_weights.py [coverage] [lookup] [rebuild] [update]"""
import asyncio
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tmp" / "test-out"; OUT.mkdir(parents=True, exist_ok=True)   # tmp/ is gitignored
BASE = "86f7a3e"   # 2.174.1, the last release that read only an item's own weight field
DATA_DIR = Path(os.environ.get("FIVETOOLS_DATA", Path.home() / "My Drive" / "5etools" / "data"))

fails = []
def check(label, cond, extra=None):
    print(("PASS " if cond else "FAIL ") + label + ((" :: " + str(extra)[:500]) if (extra is not None and not cond) else ""))
    if not cond: fails.append(label)

def blob_of(html):
    m = re.search(r'<script[^>]*id="source-data"[^>]*>', html); assert m, "no #source-data block"
    return html[m.end():html.index("</script>", m.end())]

def old_html():
    return subprocess.run(["git", "-C", str(ROOT), "show", f"{BASE}:index.html"], capture_output=True, check=True).stdout.decode("utf-8")

def baker():
    spec = importlib.util.spec_from_file_location("bd", ROOT / "build-data.py")
    assert spec is not None and spec.loader is not None, "cannot load build-data.py"
    bd = importlib.util.module_from_spec(spec)
    argv = sys.argv; sys.argv = ["build-data.py"]
    try: spec.loader.exec_module(bd)
    finally: sys.argv = argv
    return bd

def expected_weights(bd):
    """{lowercased name: {2014 weights}} straight from the 5eTools files"""
    items = json.loads((DATA_DIR / "items.json").read_text(encoding="utf-8"))
    base = json.loads((DATA_DIR / "items-base.json").read_text(encoding="utf-8"))
    idx = bd.item_index(base, items); out = {}
    for x in base["baseitem"] + items["item"]:
        if not isinstance(x, dict) or not x.get("name") or bd.is_2024(x): continue
        w = bd.item_weight(x, idx)
        if w is not None: out.setdefault(x["name"].lower(), set()).add(w)
    return out

def coverage(blob, exp):
    names = {n.lower(): n for n in blob.get("itemNames", [])}; w = blob.get("itemWeights", {})
    missing = sorted(names[n] for n in names if n in exp and n not in w)
    wrong = sorted((names[n], w[n], sorted(exp[n])) for n in names if n in exp and n in w and w[n] not in exp[n])
    return missing, wrong

async def t_coverage(pw, new, old):
    bd = baker(); exp = expected_weights(bd)
    missing, wrong = coverage(json.loads(blob_of(new)), exp)
    check(f"coverage: every catalog item with a 2014 weight in the data has that weight ({sum(1 for n in json.loads(blob_of(new))['itemNames'] if n.lower() in exp)} items)", not missing, missing[:20])
    check("coverage: no shipped weight is a 2024 or other non-2014 value (Explorer's Pack 59, Bag of Holding 15)", not wrong, wrong[:10])
    om, _ = coverage(json.loads(blob_of(old)), exp)
    check(f"control: the previous release fails the same check ({len(om)} items missing, e.g. the Awakened Vestiges)", len(om) >= 20 and "Grovelthrash (Awakened)" in om, om[:5])
    nb = json.loads(blob_of(new))
    raw_ok = all(isinstance(b, dict) and "itemWeights" in b for b in nb["_meta"]["raw"].values())
    egw = nb["_meta"]["raw"].get("Explorer's Guide to Wildemount", {})
    check("coverage: the per-book raw copies carry the new weights too, so a rebuild from raw keeps them", raw_ok and "grovelthrash (awakened)" in egw.get("itemWeights", {}))

async def boot(b, url):
    page = await (await b.new_context(viewport={"width": 1300, "height": 900})).new_page(); page.errs = []
    page.on("pageerror", lambda e: page.errs.append(str(e)[:300]))
    await page.goto(url, wait_until="load", timeout=180000)
    await page.wait_for_function("typeof _initDone !== 'undefined' && _initDone === true", timeout=120000)
    return page

LOOKUPS = {"Grovelthrash (Awakened)": 2, "Devlin's Staff of Striking": 4, "Horn of Silent Alarm": 2, "+1 Longsword": 3, "Mithral Breastplate": 20,
           "Chain Mail Barding": 110, "Flame Tongue Longsword": 3, "Darts": 0.25, "10 darts": 2.5, "Arrows (20)": 1, "Explorer's Pack": 59,
           "+1 Dragonhide Belt": None, "Zz Not An Item": None}

async def t_lookup(pw, new, old):
    b = await pw.chromium.launch(headless=True); page = await boot(b, (ROOT / "index.html").as_uri())
    got = await page.evaluate("(names) => Object.fromEntries(names.map(n => [n, itemWeight(n)]))", list(LOOKUPS))
    check("lookup: own, _copy and baseItem weights, magic-variant names (Barding x2), plurals and counts; no weight where the data has none", got == LOOKUPS, got)
    r = await page.evaluate("""async () => { dismissIntro(); showPage('inv');
        const i = 0, nm = $("invname-" + i), set = v => { nm.value = v; nm.dispatchEvent(new Event("input", {bubbles:true})); };
        const commit = () => nm.dispatchEvent(new Event("change", {bubbles:true}));
        set("Dagger"); const a = $("invwt-" + i).value;
        "Longsword".split("").forEach((_, k, arr) => set(arr.slice(0, k + 1).join(""))); const b = $("invwt-" + i).value;   // typed letter by letter
        set("Longsword (rusty)"); const c1 = $("invwt-" + i).value; commit(); const c2 = $("invwt-" + i).value;               // no data: kept while typing, dropped on commit
        set("Dagger"); const w = $("invwt-" + i); w.value = "5"; w.dispatchEvent(new Event("input", {bubbles:true})); set("Mace"); commit(); const d = $("invwt-" + i).value;
        return [a, b, c1, c2, d]; }""")
    check("lookup: a row's weight follows its name (typed letter by letter), a name with no data drops the old item's weight on commit, and a weight you typed stays", r == ["1", "3", "3", "", "5"], r)
    check("lookup: no page errors", not page.errs, page.errs)
    await b.close()

async def t_rebuild(pw, new, old):
    b = await pw.chromium.launch(headless=True); page = await boot(b, (ROOT / "index.html").as_uri())
    r = await page.evaluate("() => { rebuildFromSources(); return [itemWeight('Grovelthrash (Awakened)'), itemWeight('Charred Wand of Magic Missiles'), itemWeight('+2 Breastplate')]; }")
    check("rebuild: a rebuild from the per-book raw copies keeps book, adventure-only and variant weights", r == [2, 1, 20], r)
    await b.close()

async def t_update(pw, new, old):
    """A copy of the previous release updates: ITS merge code folds this build's data into its own, and the result is
    written into this build's shell (the local-file updater). Raw copies are add-only in merges, so the new weights live
    only in the merged top level there; the load-time union must carry them through a rebuild."""
    (OUT / "weights-old.html").write_text(old, encoding="utf-8")
    b = await pw.chromium.launch(headless=True); pa = await boot(b, (OUT / "weights-old.html").as_uri())
    merged = await pa.evaluate("(fresh) => JSON.stringify(mergeUpdatedSources(JSON.parse(fresh), JSON.parse($('source-data').textContent)))", blob_of(new))
    m = json.loads(merged)
    check("update: the old build's merge brings the new weights and the variant table into the merged data",
          m["itemWeights"].get("grovelthrash (awakened)") == 2 and "+1 |" in m.get("itemVariantAffixes", {}))
    a = new.index(blob_of(new)); upd = new[:a] + merged + new[a + len(blob_of(new)):]
    (OUT / "weights-updated.html").write_text(upd, encoding="utf-8")
    pb = await boot(b, (OUT / "weights-updated.html").as_uri())
    r = await pb.evaluate("() => { const before = [itemWeight('Grovelthrash (Awakened)'), itemWeight('+1 Longsword')]; rebuildFromSources(); return before.concat([itemWeight('Grovelthrash (Awakened)'), itemWeight('+1 Longsword')]); }")
    check("update: the updated file has the weights, also after a rebuild from its older raw copies", r == [2, 3, 2, 3], r)
    ctl = await pb.evaluate("() => { _bakedWeightTables = null; rebuildFromSources(); return [itemWeight('Grovelthrash (Awakened)'), itemWeight('+1 Longsword')]; }")
    check("control: without the load-time union that rebuild loses them", ctl == [None, None], ctl)
    check("update: no page errors", not pa.errs and not pb.errs, (pa.errs, pb.errs))
    await b.close()

TESTS = {"coverage": t_coverage, "lookup": t_lookup, "rebuild": t_rebuild, "update": t_update}

async def main():
    names = sys.argv[1:] or list(TESTS)
    new = (ROOT / "index.html").read_text(encoding="utf-8"); old = old_html()
    async with async_playwright() as pw:
        for n in names:
            print(f"--- {n}")
            try: await TESTS[n](pw, new, old)
            except Exception as e:  # noqa: BLE001 - a crash in one test is recorded as a failed check; the run goes on to the next test
                import traceback
                traceback.print_exc(limit=3); check(f"{n}: ran to completion", False, repr(e)[:300])
    print("\nFAILED:" if fails else "\nALL PASS", fails if fails else "")
    sys.exit(1 if fails else 0)
asyncio.run(main())
