"""The Griffon's Saddlebag, Books 1 and 2, ship as loaded and enabled sources (2.192.0). tests/splice_brew.py put them in.
Parts, by name (default: all):
  shipped  The blob: each book is at the end of _meta.books with its per-book copy, it is not a "5etools source"
           (bakedBooks, fiveE) and not disabled, each entry of the copy is in the main lists, each magic item has its
           description, and each entry that 2.191.1 held is still there and the same (the splice only adds). The page: both books are loaded, enabled
           and listed under "Other sources" with a ticked box, their races, subclasses, monsters and magic weapons
           resolve, and a rebuild from the per-book copies keeps them, with the Book 2 text for the artifact that both
           books print. The control is 2.191.1, which has neither book.
  names    The name of a magic variant with a prefix AND a suffix, as 5etools makes it ("Dragonkin Longsword +2"). The
           page loader (etVariantWeapons) and the baker (build_variant_weapons) agree on the variants of Book 1 and on
           the official ones, and the official names are the ones that 2.191.1 made. The control is the loader of
           2.191.1, which keyed such a variant by its prefix alone (all three bonuses on one name).
  update   A 2.191.1 copy and a 2.171.0 copy, each with a character, run their own Update against this build. The file
           that each one writes has both books, enabled for that character.
  live     (by name only, after a deploy) the same, from the real site with no stand-in; the file is this version.
Needs the repo's history, playwright with chromium, the 5etools mirror (FIVETOOLS_ROOT, default ~/My Drive/5etools)
and the brew file of Book 1 (BREW_DIR, default ~/Documents/5etools-2014/homebrew).
Usage: python3 tests/test_brew.py [shipped] [names] [update] [live]"""
import asyncio
import json
import os
import shutil
import sys
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import test_textfix as tf  # the page boot, the update of an older copy (press_update), the baker
from brewlib import BOOKS as _BOOKS

ET = Path(os.path.expanduser(os.environ.get("FIVETOOLS_ROOT", "~/My Drive/5etools")))
BREW = Path(os.path.expanduser(os.environ.get("BREW_DIR", "~/Documents/5etools-2014/homebrew")))
OUT = ROOT / "tmp" / "test-out" / "brew"
PREV = "a06290f"   # 2.191.1, the last release without the books
LATER = {("spellUpcast", "Hail of Thorns")}   # changed by data after the splice, in 2.192.1 (tests/test_tags.py judges the upcast table)
BOOKS = list(_BOOKS)
ARTIFACT = "The Griffon's Saddlebag"   # printed in both books; the later book wins
NAMED = ["races", "backgrounds", "feats", "spells", "weapons", "armor", "monsters", "classes"]
MAPS = ["itemWeights", "itemText", "itemSpells", "itemAdvText", "magicWeapons", "itemVariantAffixes", "packs", "spellUpcast", "optionalFeatures"]

fails = []
def check(label, cond, extra=None):
    print(("PASS " if cond else "FAIL ") + label + ((" :: " + str(extra)[:900]) if (extra is not None and not cond) else ""))
    if not cond: fails.append(label)

canon = lambda v: json.dumps(v, sort_keys=True, ensure_ascii=False)

def prev_file(rev):   # a sync helper: git runs outside the event loop
    OUT.mkdir(parents=True, exist_ok=True); f = OUT / f"build-{rev}.html"
    if not f.exists(): f.write_text(tf.old_html(rev), encoding="utf-8")
    return f

# ---- shipped ---------------------------------------------------------------------------------------------------------
def blob_checks(N, O):
    m = N["_meta"]
    check("shipped: the two books are the last two of the book list, each with its per-book copy, not a 5etools source and not disabled",
          m["books"][-2:] == BOOKS and all(isinstance(m["raw"].get(bk), dict) for bk in BOOKS)
          and not set(BOOKS) & set(m.get("bakedBooks", []) + m.get("fiveE", []) + m.get("disabled", [])), m["books"][-3:])
    miss = []
    for bk in BOOKS:
        r = m["raw"][bk]
        for cat in ("races", "monsters", "armor"):
            have = {x["name"] for x in N.get(cat, [])}; miss += [(bk, cat, x["name"]) for x in r.get(cat, []) if x["name"] not in have]
        for cn, subs in (r.get("subclasses") or {}).items():
            have = {(s.get("short"), s.get("name")) for c in N["classes"] if c["name"] == cn for s in c.get("subclasses", [])}
            miss += [(bk, cn, s["name"]) for s in subs if (s.get("short"), s.get("name")) not in have]
        for cat in ("itemNames", "magicItems", "attuneItems"):
            have = set(N.get(cat, [])); miss += [(bk, cat, n) for n in r.get(cat, []) if n not in have]
        for cat in MAPS:
            miss += [(bk, cat, k) for k in (r.get(cat) or {}) if k not in (N.get(cat) or {})]
        for cat in ("acItems", "spellBonusItems"):
            have = {x["n"] for x in N.get(cat, [])}; miss += [(bk, cat, x["n"]) for x in r.get(cat, []) if x["n"] not in have]
    counts = {bk: (len(m["raw"][bk].get("races", [])), sum(len(v) for v in m["raw"][bk].get("subclasses", {}).values()), len(m["raw"][bk].get("monsters", []))) for bk in BOOKS}
    check(f"shipped: each entry of the two per-book copies is in the main lists (races, subclasses, monsters: {counts})",
          not miss and counts == {BOOKS[0]: (1, 12, 13), BOOKS[1]: (2, 12, 97)}, (miss[:8], counts))
    gone = []
    for cat in NAMED:   # the entries of 2.191.1 come first, in their order; a class keeps its subclasses first and takes the new ones after them
        a = O.get(cat, []); z = N.get(cat, [])[:len(a)]
        if cat == "classes": z = [dict(y, subclasses=y["subclasses"][:len(x["subclasses"])]) if "subclasses" in x else y for x, y in zip(a, z, strict=False)]
        gone += [(cat, x["name"]) for i, x in enumerate(a) if i >= len(z) or canon(x) != canon(z[i])]
    for cat in MAPS:
        new = N.get(cat) or {}; gone += [(cat, k) for k, v in (O.get(cat) or {}).items() if canon(new.get(k)) != canon(v)]
    for cat in ("itemNames", "magicItems", "attuneItems", "containers", "languages", "tools"):
        held = set(O.get(cat, [])); gone += [(cat, "order")] if [x for x in N.get(cat, []) if x in held] != O.get(cat, []) else []
    for cat in ("acItems", "spellBonusItems"):
        new = {x["n"]: x for x in N.get(cat, [])}; gone += [(cat, x["n"]) for x in O.get(cat, []) if canon(new.get(x["n"])) != canon(x)]
    gone = [g for g in gone if g not in LATER]
    om = O["_meta"]; same_meta = {k: v for k, v in m.items() if k not in ("books", "raw")} == {k: v for k, v in om.items() if k not in ("books", "raw")}
    check("shipped: each entry that 2.191.1 held is still there and the same, the string lists keep their order, and the rest of _meta is the same (the splice only adds)",
          not gone and same_meta and m["books"][:-2] == om["books"] and all(canon(m["raw"][bk]) == canon(v) for bk, v in om["raw"].items()), (gone[:8], same_meta))
    texts = {bk: sum(1 for n in m["raw"][bk]["magicItems"] if n in N["itemText"] and n in m["raw"][bk]["itemText"]) for bk in BOOKS}
    check(f"shipped: each magic item of the books has its description in the main table and in the book's copy ({texts}), as nearly each official magic item has (the hover card reads the main table)",
          texts == {bk: len(m["raw"][bk]["magicItems"]) for bk in BOOKS} and all(len(N["itemText"][n]) <= 1600 for bk in BOOKS for n in m["raw"][bk]["itemText"]), texts)
    check("shipped: the Ghost Dragon of Book 2 has its own name beside the official one, and the artifact has the Book 2 text",
          [x["name"] for x in N["monsters"] if x["name"].startswith("Ghost Dragon")] == ["Ghost Dragon", "Ghost Dragon (TGS2)"]
          and N["itemText"][ARTIFACT] == m["raw"][BOOKS[1]]["itemText"][ARTIFACT] != m["raw"][BOOKS[0]]["itemText"][ARTIFACT])

PAGE_JS = """(books) => { const m = DATA._meta || {}, raw = m.raw || {}, off = disabledBooks(), g = groupedSourceNames();
    renderCharSourceToggles();
    const box = n => { const e = Array.from(document.querySelectorAll("#char-sources input.csrc-book")).find(x => x.dataset.book === n); return e ? e.checked : null; };
    const has = (cat, n) => (DATA[cat] || []).some(x => x.name === n);
    const out = {};
    books.forEach(bk => { const r = raw[bk] || {}, subsMissing = [];
        Object.entries(r.subclasses || {}).forEach(([cn, L]) => { const c = (DATA.classes || []).find(x => x.name === cn);
            L.forEach(s => { if(!c || !(c.subclasses || []).some(y => y.name === s.name)) subsMissing.push(cn + ": " + s.name); }); });
        out[bk] = { loaded: loadedBooks().includes(bk), disabled: off.has(bk), other: g.other.includes(bk), box: box(bk), held: !!raw[bk],
            missing: [...(r.races || []).filter(x => !has("races", x.name)).map(x => x.name), ...(r.monsters || []).filter(x => !has("monsters", x.name)).map(x => x.name), ...subsMissing] }; });
    const w = n => { const x = weaponByName(n); return x ? [x.name, x.magicBonus || 0] : null; };
    const bolt = bakedItemInfo("Bolt");
    out._ = { weapons: ["Dragonkin Longsword +2", "Dragonkin Longsword +3", "Dragon Edge Rapier +1"].map(w), weight: [itemWeight("Dragonkin Longsword +2"), itemWeight("Longsword")],
        bolt: bolt ? [bolt.text.slice(0, 36), !!bolt.mw, bolt.attune] : null };
    return out; }"""
REBUILD_JS = """([books, art]) => { const raw = DATA._meta.raw;
    const own = () => books.map(bk => [...(raw[bk].races || []).filter(r => !(DATA.races || []).some(x => x.name === r.name)).map(r => r.name),
        ...(raw[bk].monsters || []).filter(r => !(DATA.monsters || []).some(x => x.name === r.name)).map(r => r.name),
        ...Object.entries(raw[bk].subclasses || {}).flatMap(([cn, L]) => L.filter(s => !((DATA.classes || []).find(c => c.name === cn) || {subclasses: []}).subclasses.some(y => y.name === s.name)).map(s => cn + ": " + s.name))]);
    rebuildFromSources(); hbApplyToData(); tagSourcesFromRaw(DATA);
    const src = n => ((DATA.races || []).find(x => x.name === n) || {})._srcName || null;
    return { lost: own(), text: DATA.itemText[art] === raw[books[1]].itemText[art], src: [src("Feathren"), src("Etherean")] }; }"""

async def t_shipped(pw):
    new_html, old = (ROOT / "index.html").read_text(encoding="utf-8"), prev_file(PREV)
    blob_checks(json.loads(tf.blob_of(new_html)), json.loads(tf.blob_of(old.read_text(encoding="utf-8"))))
    b = await pw.chromium.launch(headless=True)
    got = {}
    for tag, f in (("new", ROOT / "index.html"), ("old", old)):
        ctx = await b.new_context(); page = await tf.boot(ctx, f.as_uri()); got[tag] = await page.evaluate(PAGE_JS, BOOKS)
        if tag == "new": got["rebuild"] = await page.evaluate(REBUILD_JS, [BOOKS, ARTIFACT]); got["errs"] = page.errs
        await ctx.close()
    await b.close()
    n, o = got["new"], got["old"]
    check("shipped: the page lists both books under Other sources, loaded and enabled, with a ticked box for the character",
          all(n[bk] == {"loaded": True, "disabled": False, "other": True, "box": True, "held": True, "missing": []} for bk in BOOKS), {bk: n[bk] for bk in BOOKS})
    check("shipped: the brew magic weapons resolve with their bonus, and the weight of the base weapon; the card of Bolt (a crossbow of Book 1) has its description, its weapon line and attunement",
          n["_"]["weapons"] == [["Dragonkin Longsword +2", 2], ["Dragonkin Longsword +3", 3], ["Dragon Edge Rapier +1", 1]] and n["_"]["weight"][0] == n["_"]["weight"][1] is not None
          and n["_"]["bolt"] == ["This heavy crossbow is made of metal", True, True], n["_"])
    check("control: 2.191.1 has neither book, none of the weapons and no card for Bolt", not any(o[bk]["loaded"] or o[bk]["held"] for bk in BOOKS) and o["_"]["weapons"] == [None, None, None] and o["_"]["bolt"] is None, o)
    r = got["rebuild"]
    check("shipped: a rebuild from the per-book copies keeps every race, monster and subclass of the books, with the source name on the races, and the Book 2 text of the artifact",
          r["lost"] == [[], []] and r["text"] is True and r["src"] == BOOKS, r)
    check("shipped: no page errors", not got["errs"], got["errs"])

# ---- names -----------------------------------------------------------------------------------------------------------
VARIANTS_JS = "([ib, mv]) => etVariantWeapons(ib, {magicvariant: mv}, 'PHB')"

async def t_names(pw):
    ib = json.loads((ET / "data" / "items-base.json").read_text(encoding="utf-8"))
    official = json.loads((ET / "data" / "magicvariants.json").read_text(encoding="utf-8"))["magicvariant"]
    brew = json.loads((BREW / "Griffons-Saddlebag-Book-1.json").read_text(encoding="utf-8"))["magicvariant"]
    b = await pw.chromium.launch(headless=True); got = {}
    for tag, f in (("new", ROOT / "index.html"), ("old", prev_file(PREV))):
        ctx = await b.new_context(); page = await tf.boot(ctx, f.as_uri())
        got[tag] = {"official": await page.evaluate(VARIANTS_JS, [ib, official]), "brew": await page.evaluate(VARIANTS_JS, [ib, brew]), "errs": page.errs}
        await ctx.close()
    await b.close()
    bd = tf.baker(); load = bd.load
    def baked(mv):
        bd.load = lambda *p: {"magicvariant": mv} if p == ("magicvariants.json",) else load(*p)   # pyright: ignore[reportAttributeAccessIssue]  the baker reads its variants through load()
        try: return bd.build_variant_weapons(ib)
        finally: bd.load = load   # pyright: ignore[reportAttributeAccessIssue]
    n, o = got["new"], got["old"]
    dk = {k: v["bonus"] for k, v in n["brew"].items() if k.startswith("dragonkin longsword")}
    check("names: a variant with a prefix and a suffix gets both, as 5etools names it (Dragonkin Longsword +1, +2, +3)",
          dk == {"dragonkin longsword +1": 1, "dragonkin longsword +2": 2, "dragonkin longsword +3": 3}, dk)
    odk = {k: v["bonus"] for k, v in o["brew"].items() if k.startswith("dragonkin longsword")}
    check("control: the loader of 2.191.1 put the three on one name, the prefix alone, with the first bonus", odk == {"dragonkin longsword": 1}, odk)
    check(f"names: the official variants give the same {len(n['official'])} names and values as in 2.191.1", n["official"] == o["official"] and len(n["official"]) > 100, len(n["official"]))
    check("names: the baker and the page loader agree on the official variants and on those of Book 1",
          canon(baked(official)) == canon(n["official"]) and canon(baked(brew)) == canon(n["brew"]), (len(baked(official)), len(baked(brew)), len(n["brew"])))
    check("names: no page errors", not n["errs"] and not o["errs"], (n["errs"], o["errs"]))

# ---- update ----------------------------------------------------------------------------------------------------------
SEED_JS = """() => { const set = (id, v) => { const e = document.getElementById(id); e.value = v; e.dispatchEvent(new Event('input', {bubbles:true})); };
    set('charname', 'Saddlebag Tester'); set('classlevel', 'Fighter 4'); flushSave(); }"""
AFTER_JS = """(books) => { renderCharSourceToggles();
    const box = n => { const e = Array.from(document.querySelectorAll("#char-sources input.csrc-book")).find(x => x.dataset.book === n); return e ? e.checked : null; };
    const has = (cat, n) => (DATA[cat] || []).some(x => x.name === n), sub = (cn, n) => ((DATA.classes || []).find(c => c.name === cn) || {subclasses: []}).subclasses.some(s => s.name === n);
    const w = weaponByName("Dragonkin Longsword +2");
    return { ver: APP_SEMVER, name: document.getElementById("charname").value, books: books.map(bk => [loadedBooks().includes(bk), disabledBooks().has(bk), (charSrcOff || []).includes(bk), box(bk)]),
        races: ["Feathren", "Etherean", "Geleton"].filter(n => has("races", n)), subs: [["Druid", "The Unbroken Circle"], ["Fighter", "Couatl Herald"]].filter(([c, n]) => sub(c, n)).length,
        ghost: (DATA.monsters || []).filter(x => /^Ghost Dragon/.test(x.name)).map(x => x.name), weapon: w ? w.magicBonus : null,
        official: JSON.stringify(Object.fromEntries(Object.entries((DATA.monsters || []).find(x => x.name === "Ghost Dragon") || {}).filter(([k]) => k.charAt(0) !== "_"))) }; }"""

async def t_update(pw, live=False):
    OUT.mkdir(parents=True, exist_ok=True); tag = "live update" if live else "update"
    build = (ROOT / "index.html").read_bytes()
    official = {k: v for k, v in next(x for x in json.loads(tf.blob_of(build.decode("utf-8")))["monsters"] if x["name"] == "Ghost Dragon").items() if not k.startswith("_")}
    b = await pw.chromium.launch(headless=True)
    async def seed(page):
        await page.evaluate(SEED_JS); await page.wait_for_timeout(1200); await page.evaluate("flushSave()")
    for rev, label in ((PREV, "2.191.1"), (tf.BASE, "2.171.0")):
        upd = OUT / f"updated-{rev}.html"
        await tf.press_update(b, prev_file(rev), upd, build=None if live else build, prep=seed)
        ctx = await b.new_context(user_agent=tf.UA); page = await tf.boot(ctx, upd.as_uri())
        r = await page.evaluate(AFTER_JS, BOOKS); errs = page.errs; await ctx.close()
        check(f"{tag}: a {label} copy runs its own Update; the character keeps its name and has both books loaded, enabled and ticked",
              r["name"] == "Saddlebag Tester" and r["books"] == [[True, False, False, True]] * 2 and (not live or r["ver"] == tf.VERSION), (r["ver"], r["name"], r["books"]))
        check(f"{tag}: in the {label} copy the races, the subclasses and the Dragonkin weapon of the books resolve, and the official Ghost Dragon is the one of this build beside the Book 2 one",
              r["races"] == ["Feathren", "Etherean", "Geleton"] and r["subs"] == 2 and r["weapon"] == 2 and r["ghost"] == ["Ghost Dragon", "Ghost Dragon (TGS2)"]
              and json.loads(r["official"]) == official, {k: r[k] for k in ("races", "subs", "weapon", "ghost")})
        check(f"{tag}: no page errors in the file the {label} copy wrote", not errs, errs)
    await b.close()
    shutil.rmtree(OUT, ignore_errors=True)

TESTS = {"shipped": t_shipped, "names": t_names, "update": t_update}
BY_NAME = {"live": lambda pw: t_update(pw, live=True)}   # needs the network and a deployed build

async def main():
    names = sys.argv[1:] or list(TESTS); TESTS.update(BY_NAME)
    async with async_playwright() as pw:
        for n in names:
            print(f"--- {n}")
            try: await TESTS[n](pw)
            except Exception as e:   # noqa: BLE001  a part that raises is one failed check, and the other parts still run
                import traceback
                traceback.print_exc(limit=3); check(f"{n}: ran to completion", False, repr(e)[:300])
    print("\nFAILED:" if fails else "\nALL PASS", fails if fails else "")
    sys.exit(1 if fails else 0)

if __name__ == "__main__": asyncio.run(main())
