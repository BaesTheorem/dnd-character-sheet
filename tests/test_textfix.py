"""Rules-text correction tests: the shipped data, and the repair of copies made before the fix.
The "before" build is read from git (BASE, the last release with the old tag renderer), so this needs the repo's
history. Needs `pip install playwright` and `playwright install chromium`.
Usage: python3 tests/test_textfix.py [shipped] [parity] [character] [update] [restore] [stored] [rev2] [items]
`rev2` judges the second text revision (2.182.0): formula lines, list items, markup in names, spell lists of stat
blocks. Its "before" build is PREV, the last release at revision 1.
Two more run only by name, because they need the network or a file of yours:
  live   after a deploy: the real site serves this build, and a 2.171.0 copy that updates from it opens correct
  copy   SHEET_COPY=/path/to/a/saved/sheet.html: the copy's own Update runs against this working tree (SHEET_LIVE=1:
         against the real site), then every character in the new file is repaired and searched for passages the
         repair did not reach. The file is copied first. The original is never written."""
import asyncio, collections, glob, importlib.util, json, os, re, shutil, socket, subprocess, sys, time
from pathlib import Path
from playwright.async_api import async_playwright

from brewlib import no_brew  # the brew books of 2.192.0 (tests/test_brew.py judges them)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tmp" / "test-out"; OUT.mkdir(parents=True, exist_ok=True)   # tmp/ is gitignored
BASE = "c41768e"   # 2.171.0
LOST = "eccde6f"   # 2.171.1
PREV = "9c82296"   # 2.181.0, the last release at text revision 1
PREV_ITEMS = "6369c23"   # 2.183.0, the last release with 2024 values in the item tables
PREV_RACES = "5365a23"   # 2.184.0, the last release with the old race tables
REV = 5            # the text revision of this build (TEXT_REV in index.html)
ET_DATA = Path(os.path.expanduser(os.environ.get("FIVETOOLS_DATA", "~/My Drive/5etools/data")))
SRC_2024 = {"XPHB", "XDMG", "XMM", "XSCREEN", "XSAC", "ABH", "FRAIF", "FRHOF", "NF", "LFL", "EFA"}   # the same list as tests/test_choices.py
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
PORT = 8767   # each test file has its own port, so the files can run at the same time
LIVE = "https://baestheorem.github.io/dnd-character-sheet/"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36"
WRONG = ("increases by 4d6 for each slot level above 1st", "ignore 3 and 3", "area into 3.", "roll an additional 5d8")

fails = []
def check(label, cond, extra=None):
    print(("PASS " if cond else "FAIL ") + label + ((" :: " + str(extra)[:500]) if (extra is not None and not cond) else ""))
    if not cond: fails.append(label)

def blob_of(html):
    m = re.search(r'<script[^>]*id="source-data"[^>]*>', html)
    assert m, "no #source-data block"
    a = m.end()
    return html[a:html.index("</script>", a)]

def old_html(rev=BASE):
    return subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:index.html"], capture_output=True, check=True).stdout.decode("utf-8")

WEIGHT_TABLES = ("itemWeights", "itemVariantAffixes")   # grown by data in 2.174.2, not by the text repair (tests/test_weights.py judges them)
CLASS_LISTS = "classSpells"   # the main lists grew by seven entries in 2.178.0; they hold names and levels, no text (tests/test_features.py compares each list with the source data)
VARIANT_BG = set()   # the `_copy` backgrounds: empty shells in the old build, filled by data in 2.180.0 (tests/test_choices.py compares each one with the source data). main() reads the names from the old build
ITEM_FIX = {}   # {table: names}: the item values that 2.184.0 corrected by data (tests/test_tags.py judges each one). main() reads the names from the two builds
def no_item_fix(d):   # the same data without those values, in the main tables and in each per-book copy
    for src in [d] + [v for v in ((d.get("_meta") or {}).get("raw") or {}).values() if isinstance(v, dict)]:
        for t, names in ITEM_FIX.items():
            v = src.get(t)
            if isinstance(v, dict):
                for n in names: v.pop(n, None)
            elif isinstance(v, list): src[t] = [e for e in v if (e.get("n") if isinstance(e, dict) else e) not in names]
    if isinstance(d.get("_meta"), dict): d["_meta"].pop("dropped2024", None)
    return d
RACE_FIX = {}   # {book, or "" for the main list: names}: the races that 2.185.0 corrected by data (tests/test_races.py judges each one). main() reads the names from the two builds
def no_race_fix(d):   # the same data without those races, in the main list and in each per-book copy, and without the carrier for older copies
    keep = lambda L, names: [r for r in L if r.get("name") not in names]
    if isinstance(d.get("races"), list): d["races"] = keep(d["races"], RACE_FIX.get("", ()))
    m = d.get("_meta")
    if isinstance(m, dict) and isinstance(m.get("raw"), dict):
        d["_meta"] = dict(m, raw={bk: (dict(v, races=keep(v["races"], RACE_FIX.get(bk, ()))) if isinstance(v, dict) and isinstance(v.get("races"), list) else v) for bk, v in m["raw"].items()})
    d.pop("bookRaces", None)
    return d
def no_bg_growth(d):   # the same data without the 2.186.0 background growth (the extra blocks, the coins), in the main list and in each per-book copy
    def bare(L):
        for b in L if isinstance(L, list) else []:
            if isinstance(b, dict):
                b.pop("extra", None)
                if isinstance(b.get("equip"), dict): b["equip"]["gold"] = None
    bare(d.get("backgrounds"))
    for v in ((d.get("_meta") or {}).get("raw") or {}).values():
        if isinstance(v, dict): bare(v.get("backgrounds"))
    return d
def no_upcast_top(d):   # the same data without the last slot level that 2.192.1 put in the upcast table (Hail of Thorns; tests/test_tags.py judges it)
    if isinstance(d.get("spellUpcast"), dict):
        d["spellUpcast"] = {k: ({f: x for f, x in u.items() if f != "top"} if isinstance(u, dict) else u) for k, u in d["spellUpcast"].items()}
    return d
def strip(d):   # leave only what the text repair is responsible for: no table, no revision, no spell tables (test_tags.py judges those), no weight tables, no class spell lists, no variant backgrounds, no corrected race, no brew book (test_brew.py)
    d = no_brew(no_race_fix(no_item_fix(dict(d)))); d.pop("textFixes", None); d.pop("spellUpcast", None); d.pop("attackSpells", None); d.pop(CLASS_LISTS, None)
    for k in WEIGHT_TABLES: d.pop(k, None)
    bare = lambda b: {k: (dict(v, gold=None) if k == "equip" and isinstance(v, dict) else v) for k, v in b.items() if k != "extra"}   # 2.186.0 data growth, not text repair: the extra blocks and the coins of a background
    solid = lambda bgs: [bare(b) for b in bgs if b["name"] not in VARIANT_BG]
    d["backgrounds"] = solid(d["backgrounds"])
    d["_meta"] = {k: v for k, v in d["_meta"].items() if k not in ("textRev", "dropped2024")}
    if isinstance(d["_meta"].get("raw"), dict):
        d["_meta"]["raw"] = {bk: ({k: (solid(v) if k == "backgrounds" else v) for k, v in bv.items() if k not in WEIGHT_TABLES} if isinstance(bv, dict) else bv) for bk, bv in d["_meta"]["raw"].items()}
    d["spells"] = [{k: v for k, v in sp.items() if k != "dmg"} for sp in d["spells"]]
    return d

async def boot(ctx, url, wait="typeof _initDone !== 'undefined' && _initDone === true"):
    page = await ctx.new_page(); page.errs = []
    page.on("pageerror", lambda e: page.errs.append(str(e)[:300]))
    await page.goto(url, wait_until="load", timeout=180000)
    await page.wait_for_function(wait, timeout=120000); await page.wait_for_timeout(1500)
    return page

async def t_shipped(pw, new, old):
    b = await pw.chromium.launch(headless=True); page = await boot(await b.new_context(), (ROOT / "index.html").as_uri())
    r = await page.evaluate("""() => { const gb = spellData("Guiding Bolt"), f = (DATA.feats || []).find(x => x.name === "Sharpshooter"), en = spellData("Entangle"), sl = spellData("Sleep");
        return { higher: gb.higher, d1: spellDamage(gb, 1), d2: spellDamage(gb, 2), d4: spellDamage(gb, 4), up: DATA.spellUpcast["Guiding Bolt"], sharp: f.text, entangle: en.text, sleep: sl.higher,
                 rev: DATA._meta.textRev, want: TEXT_REV, pass: healSourceText(), table: textFixMap() ? textFixMap().size : 0 }; }""")
    check("shipped: Guiding Bolt's text says 1d6 per slot level", "the damage increases by 1d6 for each slot level above 1st" in r["higher"], r["higher"])
    check("shipped: the rolled damage adds 1d6 per slot level (4d6, 5d6, 7d6)", (r["d1"], r["d2"], r["d4"]) == ("4d6 radiant", "5d6 radiant", "7d6 radiant") and r["up"] == {"up": "1d6", "at": 1}, r)
    check("shipped: Sharpshooter, Entangle and Sleep read correctly", "ignore half cover and three-quarters cover." in r["sharp"] and "into difficult terrain." in r["entangle"] and "roll an additional 2d8" in r["sleep"], (r["sharp"][:200], r["entangle"][:160], r["sleep"]))
    check("shipped: the data is at the current text revision, so no repair pass runs", r["rev"] == r["want"] == REV and r["pass"] is False and r["table"] > 200 and not page.errs, r)
    want = {"Spiritual Weapon": "1d8 1d8 2d8 2d8 3d8 3d8 4d8 4d8", "Flame Blade": "3d6 3d6 4d6 4d6 5d6 5d6 6d6 6d6",        # one die more for every TWO slot levels
            "Spirit Shroud": "1d8 1d8 2d8 2d8 3d8 3d8 4d8", "Elemental Weapon": "1d4 1d4 2d4 2d4 3d4 3d4 3d4",             # ...and fixed tiers at 5th and 7th
            "Guiding Bolt": "4d6 5d6 6d6 7d6 8d6 9d6 10d6 11d6 12d6", "Fireball": "8d6 9d6 10d6 11d6 12d6 13d6 14d6"}
    dice = """(names) => Object.fromEntries(names.map(n => { const d = spellData(n), up = DATA.spellUpcast[n], out = [];
        for(let L = d.level; L <= 9; L++) out.push(L > up.at ? upcastAt(d.dmg.dice, up, L, d) : d.dmg.dice); return [n, out.join(" ")]; }))"""
    got = await page.evaluate(dice, list(want))
    check("shipped: dice at every slot level, for per-level, per-two-levels and fixed-tier spells", got == want, got)
    stale = await page.evaluate("""(names) => { const keep = JSON.stringify(DATA.spellUpcast);
        ["Spiritual Weapon", "Flame Blade", "Spirit Shroud"].forEach(n => { delete DATA.spellUpcast[n].step; }); DATA.spellUpcast["Elemental Weapon"] = {up: "2d4", at: 3};   // the entries as builds before 2.171.1 wrote them
        const out = (""" + dice + """)(names); DATA.spellUpcast = JSON.parse(keep); return out; }""", list(want))
    check("shipped: the same dice from data extracted before the fix (the rule's own wording fills in)", stale == want, stale)
    r14 = await page.evaluate("""() => ({ inflict: spellDamage(spellData("Inflict Wounds"), 1), circle: spellDamage(spellData("Circle of Death"), 6), chill: spellData("Chill Touch").dmg.scale["1"],
        conjure: spellData("Conjure Animals").dmg || null, hadar: DATA.spellUpcast["Hunger of Hadar"] || null, poison: DATA.attackSpells.includes("Poison Spray"), firebolt: DATA.attackSpells.includes("Fire Bolt"),
        jim: DATA.attackSpells.includes("Jim's Magic Missile") })""")
    check("shipped: 2014 damage, not 2024 (Inflict Wounds 3d10, Circle of Death 8d6, Chill Touch 1d8; no dice for Conjure Animals; Poison Spray is a save; a spell of a book that starts disabled keeps its attack roll)",
          r14 == {"inflict": "3d10 necrotic", "circle": "8d6 necrotic", "chill": "1d8", "conjure": None, "hadar": None, "poison": False, "firebolt": True, "jim": True}, r14)
    raw = blob_of(new); table = json.dumps(json.loads(raw)["textFixes"], ensure_ascii=False, separators=(",", ":"))
    left = {w: raw.replace(table, "").count(w) for w in WRONG}; had = {w: blob_of(old).count(w) for w in WRONG}
    check("shipped: the known wrong sentences are gone from every copy in the data (control: the old build had them)", not any(left.values()) and all(had.values()), (left, had))
    await b.close()

HEAL = """(oldJson) => { const keep = DATA; let out, ms, again;
        try { DATA = JSON.parse(oldJson); const t = performance.now(); const ran = healSourceText(); ms = performance.now() - t; out = JSON.stringify(DATA); again = healSourceText(true); again = JSON.stringify(DATA) === out; }
        finally { DATA = keep; }
        return { out, ms, again }; }"""
async def t_parity(pw, new, old):
    b = await pw.chromium.launch(headless=True); page = await boot(await b.new_context(), (ROOT / "index.html").as_uri())
    res = await page.evaluate(HEAL, blob_of(old))
    healed = json.loads(res["out"]); want = strip(json.loads(blob_of(new)))
    check("repair: every string of the old build's data, repaired in the page, equals the shipped data", strip(healed) == want and healed["_meta"].get("textRev") == REV)
    check(f"repair: a second pass changes nothing; one pass took {res['ms']:.0f} ms", res["again"] and res["ms"] < 1500, res["ms"])
    await b.close()

async def t_character(pw, new, old):
    O, N = json.loads(blob_of(old)), json.loads(blob_of(new))
    def feat(D, n): return next(x for x in D["feats"] if x["name"] == n)["text"]
    def cfeat(D, cls, n): return next(f for c in D["classes"] if c["name"] == cls for f in c["features"] if f["name"] == n)
    # the first creature trait the fix changes
    mi, tj = next((i, j) for i, m in enumerate(O["monsters"]) for j, t in enumerate(m.get("traits") or []) if t["text"] != N["monsters"][i]["traits"][j]["text"])
    mon = O["monsters"][mi]["name"]; tn = O["monsters"][mi]["traits"][tj]["name"]; tn_new = N["monsters"][mi]["traits"][tj]["name"]   # revision 2 also renders markup in a trait's name
    ls_o, ls_n = cfeat(O, "Ranger", "Land's Stride"), cfeat(N, "Ranger", "Land's Stride")
    blocks_old = [f"Sharpshooter. {feat(O, 'Sharpshooter')}", f"Land's Stride (Ranger {ls_o['level']}). {ls_o['text']}", "House rule. We split the loot into 3. No exceptions."]
    blocks_new = [f"Sharpshooter. {feat(N, 'Sharpshooter')}", f"Land's Stride (Ranger {ls_n['level']}). {ls_n['text']}", blocks_old[2]]
    data = {"charname": "Frozen", "features": "\n\n".join(blocks_old), "genFeatures": blocks_old[:2], "notes": "Remember: into 3. and ignore 3 and 3.",
            "companions": [{"name": "Pet", "monster": mon, "traits": f"{tn}. {O['monsters'][mi]['traits'][tj]['text']}", "actions": ""}],
            "lfname-0": "Land's Stride", "lfDesc": [ls_o["text"]]}
    check("character (control): the old build's feat and feature text really was wrong", blocks_old[0] != blocks_new[0] and blocks_old[1] != blocks_new[1] and "ignore 3 and 3" in blocks_old[0])
    b = await pw.chromium.launch(headless=True); page = await boot(await b.new_context(), (ROOT / "index.html").as_uri())
    r = await page.evaluate("(d) => { const rev = healCharacterText(d); const once = JSON.stringify(d); const rev2 = healCharacterText(d); return { d, rev, same: JSON.stringify(d) === once, rev2 }; }", data)
    d = r["d"]
    check("character: feature cards are corrected and a player's own block is left alone", d["features"] == "\n\n".join(blocks_new), d["features"][:300])
    check("character: the generated-block list still matches the cards, so Edit Character replaces them", d["genFeatures"] == blocks_new[:2])
    check("character: a companion's stat block and a limited-feature tooltip are corrected", d["companions"][0]["traits"] == f"{tn_new}. {N['monsters'][mi]['traits'][tj]['text']}" and d["lfDesc"][0] == ls_n["text"], (mon, tn))
    check("character: free text is never touched, and the repair runs once", d["notes"] == data["notes"] and r["rev"] == REV and r["rev2"] == REV and r["same"] and d["textRev"] == REV)
    await b.close()

async def press_update(b, src, dest, build=None, prep=None):
    """Open the saved copy `src`, run its own Update and keep the file it writes as `dest`. That file comes from the
    copy's OWN merge code, so it is what a player who holds that copy gets. build = an index.html (bytes) to serve in
    place of the site. None = the real site."""
    ctx = await b.new_context(accept_downloads=True, user_agent=UA)
    if build is not None:
        async def serve(route):
            u = route.request.url
            if "version.json" in u: await route.fulfill(status=200, content_type="application/json", headers={"access-control-allow-origin": "*"}, body=json.dumps({"version": "v9999 (2026-11-22)", "semver": "9.9.9", "size": len(build)}))
            elif u.split("?")[0].endswith("index.html"): await route.fulfill(status=200, content_type="text/html; charset=utf-8", headers={"access-control-allow-origin": "*"}, body=build)
            else: await route.abort()
        await ctx.route("https://baestheorem.github.io/**", serve); await ctx.route("https://raw.githubusercontent.com/**", serve)
    page = await boot(ctx, src.as_uri(), wait="typeof compute === 'function'")
    page.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
    await page.evaluate("typeof dismissIntro === 'function' && dismissIntro()")
    if prep: await prep(page)
    async with page.expect_download(timeout=600000) as di:
        await page.evaluate("updateApp()")
    d = await di.value; await d.save_as(str(dest)); await ctx.close()

async def t_update(pw, new, old, live=False):
    """A 2.171.0 copy updates itself (its own, older, merge code writes the new file). The new file must open correct.
    live=True: it updates from the real site, with no stand-in."""
    tag = "live update" if live else "update"
    work = OUT / ("textfix-live" if live else "textfix"); work.mkdir(exist_ok=True); (work / "old.html").write_text(old, encoding="utf-8")
    O = json.loads(blob_of(old)); sharp = next(x for x in O["feats"] if x["name"] == "Sharpshooter")["text"]
    b = await pw.chromium.launch(headless=True)
    async def seed(page):
        await page.evaluate("""(block) => { const set = (id, v) => { const e = document.getElementById(id); e.value = v; e.dispatchEvent(new Event('input', {bubbles:true})); };
            set('charname', 'Old Copy Hero'); set('classlevel', 'Fighter 4'); set('features', block); genFeatures = [block]; flushSave(); }""", f"Sharpshooter. {sharp}")
        await page.wait_for_timeout(1200); await page.evaluate("flushSave()")
    upd = work / "updated.html"
    await press_update(b, work / "old.html", upd, build=None if live else (ROOT / "index.html").read_bytes(), prep=seed)
    made = json.loads(blob_of(upd.read_text(encoding="utf-8")))
    stale_raw = sum(1 for bk in (made["_meta"].get("raw") or {}).values() for x in bk.get("spells", []) if "increases by 4d6 for each slot level above 1st" in (x.get("higher") or ""))
    check(f"{tag} (control): the older build's merge leaves the per-book copies stale and carries the table along", stale_raw >= 1 and "textFixes" in made and "textRev" not in made["_meta"], (stale_raw, "textFixes" in made, made["_meta"].get("textRev")))
    ctx = await b.new_context(user_agent=UA); page = await boot(ctx, upd.as_uri())
    r = await page.evaluate("""() => { const raw = DATA._meta.raw || {}; let rawGb = null, stale = 0;
        for(const bk in raw) (raw[bk].spells || []).forEach(x => { if(x.name === "Guiding Bolt") rawGb = x.higher; if(/increases by 4d6 for each slot level above 1st/.test(x.higher || "")) stale++; });
        return { ver: APP_SEMVER, higher: spellData("Guiding Bolt").higher, rawGb, stale, rev: DATA._meta.textRev, inflict: spellData("Inflict Wounds").dmg.dice, hadar: DATA.spellUpcast["Hunger of Hadar"] || null, poison: DATA.attackSpells.includes("Poison Spray"), jim: DATA.attackSpells.includes("Jim's Magic Missile"),
                 sw: [2, 3, 4].map(L => upcastAt("1d8", DATA.spellUpcast["Spiritual Weapon"], L, spellData("Spiritual Weapon"))).join(" "),
                 hail: [6, 9].map(L => upcastAt("1d10", DATA.spellUpcast["Hail of Thorns"], L, spellData("Hail of Thorns"))).join(" "), features: document.getElementById("features").value, name: document.getElementById("charname").value,
                 gen: genFeatures, crev: charTextRev, saved: JSON.parse(csGet(KEY) || "{}").textRev, sharp: DATA.feats.find(x => x.name === "Sharpshooter").text }; }""")
    if live: check(f"{tag}: the file the old copy wrote is this build ({VERSION})", r["ver"] == VERSION, r["ver"])
    shells = sum(1 for bk in (made["_meta"].get("raw") or {}).values() for x in bk.get("backgrounds", []) if not (x.get("feature") or {}).get("name") and x["name"] != "Custom Background")
    v = await page.evaluate("""() => { const whole = b => !!(b && b.feature && b.feature.name), raw = DATA._meta.raw || {}; let shells = 0, n = 0;
        for(const bk in raw) (raw[bk].backgrounds || []).forEach(b => { n++; if(!whole(b) && b.name !== "Custom Background") shells++; });
        const k = DATA.backgrounds.find(b => b.name === "Variant Noble (Knight)");
        return { top: [k.skills.join("+"), k.feature.name], shells, n, wiz: DATA.classSpells.Wizard.some(s => s.n === "Frost Fingers") }; }""")
    check(f"{tag}: a variant background has the fields of its parent in the main data and in the per-book copy, where the older build's merge left {shells} empty ones (2.180.0); the wizard list holds Frost Fingers (2.178.0)",
          shells >= 10 and v["top"] == ["history+persuasion", "Retainers"] and v["shells"] == 0 and v["n"] > 40 and v["wiz"], (shells, v))
    check(f"{tag}: the new file opens with the spell text right in the main data AND in the per-book copy", "increases by 1d6" in r["higher"] and r["rawGb"] and "increases by 1d6" in r["rawGb"] and r["stale"] == 0 and r["rev"] == REV, (r["higher"], r["rawGb"], r["stale"]))
    check(f"{tag}: 2014 spell damage reaches the new file through the older build's merge (Inflict Wounds 3d10, no 2024 upcast or attack flag, Spiritual Weapon per two levels, Hail of Thorns stops at 6d10)",
          r["inflict"] == "3d10" and r["hadar"] is None and r["poison"] is False and r["jim"] is True and r["sw"] == "1d8 1d8 2d8" and r["hail"] == "6d10 6d10", (r["inflict"], r["hadar"], r["poison"], r["jim"], r["sw"], r["hail"]))
    check(f"{tag}: the character's frozen feat card is corrected, still matches its generated block, and the repair is saved", r["name"] == "Old Copy Hero" and r["features"] == f"Sharpshooter. {r['sharp']}" and r["gen"] == [r["features"]] and "ignore half cover and three-quarters cover" in r["features"] and r["crev"] == REV and r["saved"] == REV, (r["features"][:200], r["crev"], r["saved"]))
    check(f"{tag}: no page errors", not page.errs, page.errs)
    await b.close()
    shutil.rmtree(work, ignore_errors=True)

async def t_restore(pw, new, old):
    """2.171.1 removed the attack roll of Jim's Magic Missile (a spell of a book that starts disabled) and put the name in
    its removal list. A 2.171.1 copy that updates must have the flag again."""
    NAME = "Jim's Magic Missile"; work = OUT / "textfix-restore"; work.mkdir(exist_ok=True)
    prev = subprocess.run(["git", "-C", str(ROOT), "show", f"{LOST}:index.html"], capture_output=True, check=True).stdout.decode("utf-8")
    (work / "old.html").write_text(prev, encoding="utf-8"); P = json.loads(blob_of(prev))
    check("restore (control): the 2.171.1 build did not have the flag and its removal list named the spell", NAME not in P["attackSpells"] and NAME in P["_meta"]["dropped2024"]["attackSpells"])
    b = await pw.chromium.launch(headless=True)
    try:
        await press_update(b, work / "old.html", work / "updated.html", build=(ROOT / "index.html").read_bytes())
        made = json.loads(blob_of((work / "updated.html").read_text(encoding="utf-8"))); gone = (made["_meta"].get("dropped2024") or {}).get("attackSpells") or []
        check("restore: a 2.171.1 copy that updates has the flag again, its removal list no longer names the spell, and Poison Spray stays a save",
              NAME in made["attackSpells"] and NAME not in gone and "Poison Spray" not in made["attackSpells"] and "Poison Spray" in gone, (NAME in made["attackSpells"], gone))
    finally:
        await b.close(); shutil.rmtree(work, ignore_errors=True)

async def t_live(pw, new, old):
    """After a deploy: the site serves this build, and a 2.171.0 copy that updates from the site opens correct."""
    b = await pw.chromium.launch(headless=True); ctx = await b.new_context(service_workers="block", user_agent=UA)
    page = await boot(ctx, LIVE + "?web")
    r = await page.evaluate("""() => { const gb = spellData("Guiding Bolt"); return { ver: APP_SEMVER, higher: gb.higher, dmg: [1, 2, 4].map(L => spellDamage(gb, L)).join(", ") }; }""")
    check(f"live: the site serves {VERSION}, and Guiding Bolt reads and rolls 1d6 per slot level",
          r["ver"] == VERSION and "increases by 1d6 for each slot level above 1st" in r["higher"] and r["dmg"] == "4d6 radiant, 5d6 radiant, 7d6 radiant" and not page.errs, (r, page.errs))
    await b.close()
    await t_update(pw, new, old, live=True)

# Every passage of the correction table, searched for in every string of a character. `before` = the character as the
# file holds it, `after` = the same data through healCharacterText. A passage left in `after` is in a place the repair
# does not reach: a player's own text (correct to leave), or a generated field the repair must learn.
SCAN = """() => {
    const FIX = textFixMap(), olds = []; if(FIX) FIX.forEach((pairs, name) => pairs.forEach(p => olds.push([name, p[0], p[1].indexOf(p[0]) >= 0 ? p[1] : null])));
    const scan = (node, field, hits) => {
        if(typeof node === "string"){
            if(node.length >= 12) for(const o of olds) if(node.indexOf(o[1]) >= 0 && !(o[2] && node.indexOf(o[2]) >= 0)) hits.push([field, o[0], o[1].slice(0, 70)]);   // a new piece can hold its old piece: text with the new piece is repaired
            if(node.indexOf("{@") >= 0) hits.push([field, "(markup)", node.slice(Math.max(0, node.indexOf("{@") - 20), node.indexOf("{@") + 50)]);
        }
        else if(Array.isArray(node)) node.forEach(v => scan(v, field, hits));
        else if(node && typeof node === "object") for(const k in node) scan(node[k], field || k, hits); };
    let roster = null; try{ roster = JSON.parse(document.getElementById("embedded-roster").textContent); }catch(e){}
    const chars = ((roster && roster.chars) || []).map(c => { const d = JSON.parse(JSON.stringify((c && c.data) || {})), before = [], after = [];
        scan(d, "", before); const rev0 = d.textRev || 0; healCharacterText(d); scan(d, "", after);
        return { name: d.charname || "(no name)", rev0, before, after }; });
    const raw = DATA._meta.raw || {}; let stale = 0;
    for(const bk in raw) (raw[bk].spells || []).forEach(x => { if(/increases by 4d6 for each slot level above 1st/.test(x.higher || "")) stale++; });
    const open = []; scan(collect(), "", open);
    return { ver: APP_SEMVER, table: olds.length, rev: DATA._meta.textRev, higher: spellData("Guiding Bolt").higher, stale, chars, open, openName: document.getElementById("charname").value,
             saved: JSON.parse(csGet(KEY) || "{}").textRev }; }"""

async def t_copy(pw, new, old):
    """A real saved copy, from the SHEET_COPY variable. See the usage text."""
    src = os.environ.get("SHEET_COPY", "")
    if not src: print("SKIP copy: set SHEET_COPY to the path of a saved sheet file"); return
    live = bool(os.environ.get("SHEET_LIVE")); work = OUT / "textfix-copy"; work.mkdir(exist_ok=True)
    try:
        mine = work / "copy.html"; shutil.copyfile(src, mine)
        was = re.search(r'const APP_SEMVER = "([^"]*)"', mine.read_text(encoding="utf-8")); b = await pw.chromium.launch(headless=True)
        await press_update(b, mine, work / "updated.html", build=None if live else (ROOT / "index.html").read_bytes())
        ctx = await b.new_context(user_agent=UA); page = await boot(ctx, (work / "updated.html").as_uri())
        r = await page.evaluate(SCAN)
        print(f"     copy: build {was.group(1) if was else '?'} updated itself to {r['ver']} ({'real site' if live else 'this working tree'}); {len(r['chars'])} characters; table of {r['table']} passages")
        for i, c in enumerate(r["chars"], 1):
            fields = sorted({h[0] for h in c["before"]})
            print(f"     {i:>2}. {c['name'][:30]:<30} old passages: {len(c['before']):>3} in {fields or '-'}; left after the repair: {len(c['after'])}")
            for h in c["after"]: print(f"           LEFT in {h[0]} (filed under {h[1]!r}): {h[2]!r}")
        check("copy: the updated file opens at this build with the source text corrected in every copy", r["ver"] == VERSION and "increases by 1d6" in r["higher"] and r["stale"] == 0 and r["rev"] == REV and not page.errs, (r["ver"], r["higher"], r["stale"], r["rev"], page.errs))
        check("copy: after the repair, no passage of the table is left in any character (read each LEFT line: a player's own text is correct to leave)", not any(c["after"] for c in r["chars"]), sum(len(c["after"]) for c in r["chars"]))
        check("copy: the character that opens is repaired on screen and the repair is saved", not r["open"] and r["saved"] == REV, (r["openName"], r["open"][:5], r["saved"]))
        await b.close()
    finally:
        shutil.rmtree(work, ignore_errors=True)   # the copies hold a player's characters

async def t_stored(pw, new, old):
    """A browser that stored source data before the fix (same data version, so the stored copy wins at boot)."""
    O = json.loads(blob_of(old)); lean = {k: v for k, v in O.items() if k != "monsters"}; lean["_meta"] = {k: v for k, v in O["_meta"].items() if k != "raw"}
    lean["spells"] = lean["spells"] + [{"name": "Zz Player's Own Spell", "level": 1, "school": "Evocation", "time": "1 action", "range": "Self", "components": "V", "duration": "instant", "text": "Mine.", "higher": "", "ritual": False, "conc": False, "material": ""}]
    payload = json.dumps(lean, ensure_ascii=False, separators=(",", ":"))
    server = None
    with socket.socket() as k:
        k.settimeout(0.5); up = k.connect_ex(("127.0.0.1", PORT)) == 0
    if not up:
        server = subprocess.Popen([sys.executable, str(ROOT / "tests" / "serve.py"), "--root", str(ROOT), "--port", str(PORT)]); time.sleep(1.5)
    try:
        b = await pw.chromium.launch(headless=True); ctx = await b.new_context(service_workers="block")
        page = await ctx.new_page(); await page.goto(f"http://127.0.0.1:{PORT}/version.json")
        fit = await page.evaluate("(p) => { try { localStorage.setItem('dnd-sheet-sources', p); return true; } catch (e) { return String(e.name); } }", payload)
        if fit is not True:
            print(f"SKIP stored: the old data ({len(payload):,} chars) does not fit this browser's storage ({fit}), which is also why few real browsers hold a stored copy"); await b.close(); return
        page = await boot(ctx, f"http://127.0.0.1:{PORT}/?web")
        r = await page.evaluate("""() => { const st = JSON.parse(localStorage.getItem('dnd-sheet-sources') || 'null');
            return { own: !!spellData("Zz Player's Own Spell"), higher: spellData("Guiding Bolt").higher, inflict: spellData("Inflict Wounds").dmg.dice, hadar: DATA.spellUpcast["Hunger of Hadar"] || null,
                     rev: DATA._meta.textRev, storedRev: st && st._meta && st._meta.textRev, storedHigher: st && (st.spells.find(x => x.name === "Guiding Bolt") || {}).higher,
                     storedOwn: !!(st && st.spells.find(x => x.name === "Zz Player's Own Spell")), storedInflict: st && st.spells.find(x => x.name === "Inflict Wounds").dmg.dice }; }""")
        check("stored data: the build's corrections are folded in on open (text and 2014 damage) and the player's own entry stays",
              r["own"] and "increases by 1d6" in r["higher"] and r["inflict"] == "3d10" and r["hadar"] is None and r["rev"] == REV and not page.errs, (r, page.errs))
        check("stored data: the corrected copy is written back, so this runs once", r["storedRev"] == REV and "increases by 1d6" in (r["storedHigher"] or "") and r["storedOwn"] and r["storedInflict"] == "3d10", r)
        v = await page.evaluate("""() => { const st = JSON.parse(localStorage.getItem('dnd-sheet-sources') || 'null'), k = DATA.backgrounds.find(b => b.name === "Variant Noble (Knight)") || {}, sk = st && st.backgrounds.find(b => b.name === "Variant Noble (Knight)");
            return { knight: [(k.skills || []).join("+"), (k.feature || {}).name], wiz: DATA.classSpells.Wizard.some(s => s.n === "Frost Fingers"), order: DATA.classSpells.Wizard.every((s, i, a) => !i || (a[i - 1].l || 0) <= (s.l || 0)),
                     stored: [sk && sk.feature && sk.feature.name, !!(st && st.classSpells.Wizard.some(s => s.n === "Frost Fingers"))] }; }""")
        was = next(x for x in O["backgrounds"] if x["name"] == "Variant Noble (Knight)")
        check("stored data: a variant background gets the fields of its parent, each class list gets the adventure spells that the library holds, and both are written back (control: the stored data had neither)",
              v["knight"] == ["history+persuasion", "Retainers"] and v["wiz"] and v["order"] and v["stored"] == ["Retainers", True] and not was["feature"]["name"] and not any(s["n"] == "Frost Fingers" for s in O["classSpells"]["Wizard"]), v)
        await b.close()
    finally:
        if server: server.terminate()

# ---- revision 2 (2.182.0) --------------------------------------------------------------------------------------------
# Until 2.182.0 the renderer dropped three kinds of 5etools entry: a formula line (abilityDc, abilityAttackMod: "Spell
# save DC = 8 + …" came out as the one word "Spell"), a list item with one paragraph (item, itemSub with `entry`: the
# Vampire Weaknesses were names with no rule) and markup in a name or a note ("Fire Breath {@recharge 5}"). A stat
# block's spell list also held a backslash and an n where each line ends. The "before" build here is PREV.
SKIP_KEYS = {"homebrew", "textFixes", "awText", "sources"}   # what healSourceText does not read
def marks(d):
    """the marks of the old renderer in a data tree: strings with markup, with an object placeholder, and spell lists that hold a backslash and an n"""
    out = collections.Counter()
    def walk(n, key):
        if isinstance(n, str):
            if "{@" in n: out["markup"] += 1
            if "[object Object]" in n: out["object"] += 1
            if key == "spellcasting" and "\\n" in n: out["backslash"] += 1
        elif isinstance(n, list):
            for v in n: walk(v, key)
        elif isinstance(n, dict):
            for k, v in n.items():
                if k not in SKIP_KEYS: walk(v, k)
    walk(d, ""); return {k: out[k] for k in ("markup", "object", "backslash")}

def baker():
    argv, sys.argv = sys.argv, ["build-data.py"]
    spec = importlib.util.spec_from_file_location("build_data", ROOT / "build-data.py"); bd = importlib.util.module_from_spec(spec); spec.loader.exec_module(bd)
    sys.argv = argv; return bd

def source_lines(bd):
    """What the 5etools files say, rendered by the baker (tests/test_tags.py judges that renderer against 5etools' own):
    (class, feature, line) for each formula entry of a 2014 class or subclass feature, and (creature, block, line) for
    each list item with one paragraph in a Monster Manual stat block."""
    is24 = lambda x: x.get("edition") == "one" or str(x.get("source", "")).upper() in SRC_2024 or str(x.get("classSource", "")).upper() in SRC_2024
    def nodes(n):
        if isinstance(n, list):
            for v in n: yield from nodes(v)
        elif isinstance(n, dict):
            yield n
            for v in n.values(): yield from nodes(v)
    formulas, items = [], []
    for path in sorted(glob.glob(str(ET_DATA / "class" / "class-*.json"))):
        d = json.load(open(path, encoding="utf-8"))
        for f in d.get("classFeature", []) + d.get("subclassFeature", []):
            if is24(f): continue
            for n in nodes(f.get("entries")):
                if n.get("type") in ("abilityDc", "abilityAttackMod"): formulas.append((f["className"], f["name"], bd.entries_to_text(n)))
    for m in json.load(open(ET_DATA / "bestiary" / "bestiary-mm.json", encoding="utf-8"))["monster"]:
        for field in ("trait", "action", "reaction", "legendary"):
            for blk in m.get(field) or []:
                for n in nodes(blk.get("entries")):
                    if n.get("type") in ("item", "itemSub") and n.get("entry") and n.get("name"): items.append((m["name"], bd.render_tags(blk.get("name", "")), bd.entries_to_text(n)))
    return formulas, items

def held(D, formulas, items):
    """-> (formula lines the data holds, formula lines it lacks, list lines it holds, list lines it lacks), for the features and blocks the data has"""
    feats = collections.defaultdict(list)
    for c in D["classes"]:
        for f in c.get("features", []): feats[(c["name"], f["name"])].append(f.get("text") or "")
        for s in c.get("subclasses", []):
            for f in s.get("features", []): feats[(c["name"], f["name"])].append(f.get("text") or "")
    mons = {}
    for m in D["monsters"]: mons.setdefault(m["name"], m)
    blocks = lambda m, name: [b.get("text") or "" for k in ("traits", "actions", "reactions", "legendary") for b in (m.get(k) or []) if b.get("name") == name]
    fy, fn, iy, im = [], [], [], []
    for cls, feat, line in formulas:
        ts = feats.get((cls, feat))
        if ts: (fy if any(line in t for t in ts) else fn).append((cls, feat, line))
    for mon, blk, line in items:
        ts = blocks(mons[mon], blk) if mon in mons else []
        if ts: (iy if any(line in t for t in ts) else im).append((mon, blk, line[:80]))
    return fy, fn, iy, im

def changed_texts(O, N, keys):
    """(name, old text, new text) for each named thing under the given collections whose `text` differs between two builds of the data"""
    out = []
    def walk(a, b):
        if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
            for x, y in zip(a, b): walk(x, y)
        elif isinstance(a, dict) and isinstance(b, dict):
            if isinstance(a.get("name"), str) and a.get("name") == b.get("name") and isinstance(a.get("text"), str) and isinstance(b.get("text"), str) and a["text"] != b["text"]:
                out.append((a["name"], a["text"], b["text"]))
            for k in a:
                if k in b and k not in SKIP_KEYS: walk(a[k], b[k])
    for k in keys: walk(O.get(k), N.get(k))
    return list(dict.fromkeys(out))

COMPANIONS = """() => { const seen = new Set(), out = [];
    (DATA.monsters || []).forEach(m => { const lc = (m.name || "").toLowerCase(); if(!lc || seen.has(lc)) return; seen.add(lc);
        const c = blankCompanion(); c.portrait = "x"; applyMonsterToCompanion(c, m.name);   // a portrait that is set stops the art fetch
        out.push({monster: c.monster, ac: c.ac, languages: c.languages, skill: c.skill, traits: c.traits, actions: c.actions}); });
    return out; }"""
# a character from the builder (the same steps as tests/test_choices.py), as the data a file would hold
BUILD = r"""([cls, lvl, sub]) => { characterCreated = false; charClasses = []; preparedByInst = [{}]; spellEntriesByInst = [defaultSpellEntries()]; genSpells = {}; wizSpells = {};
  if(typeof optFeats !== "undefined") optFeats = []; $("features").value = ""; $("proficiencies").value = ""; $("classlevel").value = "";
  openWizard(); wizStep = 2; renderWizStep(); wizClasses.length = 0; addClassToBuild(cls); wizClasses[0].level = lvl; if(sub) wizClasses[0].sub = sub; syncBuildToSheet(); renderBuilder();
  createCharacter(); const d = collect(); return { features: d.features, genFeatures: d.genFeatures, lfDesc: d.lfDesc || [], textRev: d.textRev, sub: (charClasses[0] || {}).sub || "" }; }"""
BUILDS = [("Bard", 3, "College of Creation"), ("Warlock", 3, None), ("Monk", 17, "Way of the Ascendant Dragon"), ("Fighter", 3, "Battle Master"), ("Fighter", 3, "Arcane Archer"),
          ("Druid", 6, "Circle of Stars"), ("Barbarian", 3, "Path of the Beast"), ("Cleric", 1, None), ("Wizard", 1, None), ("Sorcerer", 1, None), ("Paladin", 2, None), ("Ranger", 3, "Drakewarden")]
split_blocks = lambda t: re.split(r"\n[ \t]*\n+", t or "")
block_title = lambda b: b.split("\n", 1)[0].split(". ", 1)[0]

async def t_rev2(pw, new, old):
    prev = old_html(PREV); P, N = json.loads(blob_of(prev)), json.loads(blob_of(new))
    work = OUT / "textfix-rev2"; work.mkdir(exist_ok=True); (work / "prev.html").write_text(prev, encoding="utf-8")
    try:
        # 1. the shipped data
        mp, mn = marks(P), marks(N)
        check("rev 2 shipped: no string holds markup, an object placeholder or a backslash-n spell list (control: the 2.181.0 data held all three)",
              mn == {"markup": 0, "object": 0, "backslash": 0} and mp["markup"] > 1000 and mp["object"] >= 3 and mp["backslash"] > 300, (mn, mp))
        if (ET_DATA / "class").is_dir():
            formulas, items = source_lines(baker())
            fy, fn, iy, im = held(N, formulas, items); py, pn, qy, qm = held(P, formulas, items)
            check(f"rev 2 shipped: each formula line of a 2014 class feature in the 5etools files is in the feature's text ({len(fy)} lines; control: the 2.181.0 data held {len(py)})", len(fy) >= 25 and not fn and not py, (fn[:4], py[:2]))
            check(f"rev 2 shipped: each list item of a Monster Manual stat block has its rule ({len(iy)} lines; control: the 2.181.0 data held {len(qy)})", len(iy) >= 40 and not im and len(qy) < len(iy) // 4, (im[:4], len(qy)))
        else: print("SKIP rev 2 source lines: no 5etools data at", ET_DATA)
        b = await pw.chromium.launch(headless=True); page = await boot(await b.new_context(viewport={"width": 1300, "height": 900}), (ROOT / "index.html").as_uri())
        await page.evaluate("dismissIntro()")
        # 2. the data of the last revision 1 build, repaired in the page
        res = await page.evaluate(HEAL, blob_of(prev)); healed = json.loads(res["out"]); want = json.loads(blob_of(new))
        for d in (healed, want): d.pop("textFixes", None); d["_meta"].pop("textRev", None); no_item_fix(d); no_race_fix(d); no_bg_growth(d); no_brew(d); no_upcast_top(d)   # the item tables changed by data in 2.184.0, the race tables in 2.185.0, the backgrounds in 2.186.0, the brew books came in 2.192.0, the upcast table's last slot level in 2.192.1
        diff = [k for k in want if healed.get(k) != want[k]]
        check(f"rev 2 repair: the 2.181.0 data, repaired in the page, equals the shipped data in every field; a second pass changes nothing; one pass took {res['ms']:.0f} ms", healed == want and res["again"] and res["ms"] < 1500, (diff, res["ms"]))
        # 3. every stat block as a companion: the old build's companion, repaired, against a companion made now
        old_page = await boot(await b.new_context(viewport={"width": 1300, "height": 900}), (work / "prev.html").as_uri())
        await old_page.evaluate("dismissIntro()")
        comps = await old_page.evaluate(COMPANIONS)
        r = await page.evaluate("""(old) => { const fresh = (""" + COMPANIONS + """)(), by = new Map(fresh.map(c => [c.monster, c]));
            const d = {companions: JSON.parse(JSON.stringify(old))}; healCharacterText(d); const once = JSON.stringify(d); delete d.textRev; healCharacterText(d);
            const F = ["ac", "languages", "skill", "traits", "actions"], bad = []; let changed = 0, n = 0;
            d.companions.forEach((c, i) => { const f = by.get(c.monster); if(!f) return; n++;
                if(F.some(k => old[i][k] !== f[k])) changed++;
                F.forEach(k => { if(c[k] === f[k]) return; let at = 0; while(at < c[k].length && c[k][at] === f[k][at]) at++;
                    bad.push([c.monster, k, c[k].slice(Math.max(0, at - 40), at + 60), f[k].slice(Math.max(0, at - 40), at + 60)]); }); });
            return { n, changed, nbad: bad.length, bad: bad.slice(0, 8), twice: JSON.stringify(d) === once }; }""", comps)
        check(f"rev 2 character: each of {r['n']} stat blocks as a companion of the 2.181.0 build, repaired, equals the companion this build makes ({r['changed']} differed before the repair); a second repair changes nothing",
              r["n"] > 1000 and r["changed"] > 300 and r["nbad"] == 0 and r["twice"], (r["nbad"], r["bad"], r["twice"]))
        # 4. every class, race, feat and background text that revision 2 changed, as a feature card and as a limited-feature tooltip
        pairs = [p for p in changed_texts(no_race_fix(dict(P)), no_brew(no_race_fix(dict(N))), ("classes", "races", "feats", "backgrounds", "optionalFeatures")) if "\n\n" not in p[1] and ". " not in p[0]]   # a race that 2.185.0 corrected is repaired by race, not by text (tests/test_races.py)
        data = {"features": "\n\n".join(f"{n}. {o}" for n, o, w in pairs), "lfDesc": [o for n, o, w in pairs]}
        data.update({f"lfname-{i}": n for i, (n, o, w) in enumerate(pairs)})
        d = await page.evaluate("(d) => { healCharacterText(d); return d; }", data)
        got = split_blocks(d["features"]); bad = [(n, g[-120:], w[-120:]) for (n, o, w), g in zip(pairs, got) if g != f"{n}. {w}"]
        bad2 = [n for (n, o, w), g in zip(pairs, d["lfDesc"]) if g != w]
        check(f"rev 2 character: each of {len(pairs)} changed class, race, feat and background texts is repaired as a feature card and as a limited-feature tooltip", len(pairs) >= 30 and len(got) == len(pairs) and not bad and not bad2, (len(got), bad[:3], bad2[:5]))
        # 5. characters from the old build's builder
        changed, wrong, loose, subs = [], [], [], []
        for cls, lvl, sub in BUILDS:
            was = await old_page.evaluate(BUILD, [cls, lvl, sub]); now = await page.evaluate(BUILD, [cls, lvl, sub])
            fixed = await page.evaluate("(d) => { healCharacterText(d); return d; }", was)
            by = {block_title(x): x for x in split_blocks(now["features"])}
            for ob, hb in zip(split_blocks(was["features"]), split_blocks(fixed["features"])):
                if ob == hb: continue
                t = block_title(hb); changed.append(re.sub(r"\s*\([^()]*\)$", "", t))
                if t in by and hb != by[t]: wrong.append((cls, t, hb[-160:], by[t][-160:]))
            loose += [(cls, g[:60]) for g in fixed["genFeatures"] if isinstance(g, str) and g not in fixed["features"]]
            if sub and was["sub"] != sub: subs.append((cls, sub, was["sub"]))
        need = {"Spellcasting", "Pact Magic", "Ki", "Combat Superiority", "Arcane Shot Options"}
        check(f"rev 2 character: {len(BUILDS)} characters from the 2.181.0 builder, repaired: each changed card equals the card this build's builder writes ({len(changed)} cards), and the generated-block list still matches the cards",
              need <= set(changed) and not wrong and not loose and not subs, (sorted(need - set(changed)), wrong[:2], loose[:3], subs))
        check("rev 2: no page error in this build or in the 2.181.0 build", not page.errs and not old_page.errs, (page.errs, old_page.errs))
        # 6. a 2.181.0 copy updates itself (its own merge code writes the new file)
        pm_old = next(f for c in P["classes"] if c["name"] == "Warlock" for f in c["features"] if f["name"] == "Pact Magic")
        pm_new = next(f for c in N["classes"] if c["name"] == "Warlock" for f in c["features"] if f["name"] == "Pact Magic")
        block = f"Pact Magic (Warlock {pm_old['level']}). {pm_old['text']}"
        async def seed(pg):
            await pg.evaluate("""(block) => { const set = (id, v) => { const e = document.getElementById(id); e.value = v; e.dispatchEvent(new Event('input', {bubbles:true})); };
                set('charname', 'Revision One Hero'); set('classlevel', 'Warlock 3'); set('features', block); genFeatures = [block];
                companions = ["Knight", "Mage", "Vampire", "Adult Red Dragon"].map(n => { const c = blankCompanion(); c.portrait = "x"; applyMonsterToCompanion(c, n); c.portrait = null; return c; });
                flushSave(); }""", block)
            await pg.wait_for_timeout(1200); await pg.evaluate("flushSave()")
        await press_update(b, work / "prev.html", work / "updated.html", build=(ROOT / "index.html").read_bytes(), prep=seed)
        made = json.loads(blob_of((work / "updated.html").read_text(encoding="utf-8")))
        raw_marks = marks(made["_meta"].get("raw") or {}); top_marks = marks({k: v for k, v in made.items() if k != "_meta"})
        check("rev 2 update (control): the 2.181.0 build's merge takes the corrected main data and leaves its per-book copies and its revision as they were",
              made["_meta"].get("textRev") == 1 and raw_marks["markup"] > 300 and raw_marks["backslash"] > 300 and top_marks == {"markup": 0, "object": 0, "backslash": 0}, (made["_meta"].get("textRev"), raw_marks, top_marks))
        up = await boot(await b.new_context(user_agent=UA), (work / "updated.html").as_uri())
        r = await up.evaluate("""() => { const F = ["ac", "languages", "skill", "traits", "actions"];
            const fresh = n => { const c = blankCompanion(); c.portrait = "x"; applyMonsterToCompanion(c, n); return F.map(k => c[k]); };
            return { ver: APP_SEMVER, rev: DATA._meta.textRev, raw: JSON.stringify(DATA._meta.raw || {}), features: document.getElementById("features").value, gen: genFeatures, name: document.getElementById("charname").value,
                     comp: companions.map(c => F.map(k => c[k])), want: companions.map(c => fresh(c.monster)), names: companions.map(c => c.monster), crev: charTextRev, saved: JSON.parse(csGet(KEY) || "{}").textRev }; }""")
        after = marks(json.loads(r["raw"])); card = f"Pact Magic (Warlock {pm_new['level']}). {pm_new['text']}"
        check(f"rev 2 update: the new file opens at revision {REV} with its per-book copies repaired", r["rev"] == REV and after == {"markup": 0, "object": 0, "backslash": 0} and not up.errs, (r["rev"], after, up.errs))
        check("rev 2 update: the character's Pact Magic card has its two formula lines, its four companions equal fresh ones, and the repair is saved",
              r["name"] == "Revision One Hero" and r["features"] == card and r["gen"] == [card] and "Spell save DC = 8 + your proficiency bonus + your Charisma modifier" in card and "\nSpell\nSpell\n" in block
              and r["names"] == ["Knight", "Mage", "Vampire", "Adult Red Dragon"] and r["comp"] == r["want"] and r["crev"] == REV and r["saved"] == REV,
              (r["features"][-200:], [i for i, (a, w) in enumerate(zip(r["comp"], r["want"])) if a != w], r["crev"], r["saved"]))
        await b.close()
    finally:
        shutil.rmtree(work, ignore_errors=True)

# ---- item tables (2.184.0) -----------------------------------------------------------------------------------------------
# Until 2.184.0 five item tables held values of the 2024 reprints (tests/test_tags.py names each one against the 5etools
# item files). Here: what a player who holds an older copy gets, through the copy's own Update and from stored data.
# The "before" build is PREV_ITEMS.
HELD = ["Medallion of Thoughts", "Wand of Web", "Cube of Force", "Scarab of Protection", "Wand of Fear", "Periapt of Health", "Enspelled Staff (Level 1)", "Chime of Opening"]
AC_2024 = ("Scarab of Protection", "Repulsion Shield", "Shield of the Cavalier", "Quarterstaff of the Acrobat")
SEED_ITEMS = """(items) => { const el = id => document.getElementById(id), set = (id, v) => { const e = el(id); e.value = v; e.dispatchEvent(new Event('input', {bubbles:true})); };
    set('charname', 'Item Holder'); set('classlevel', 'Fighter 4');
    items.forEach(n => addInvItem(n)); compute();   // the inventory is one list that grows a row at a time
    for(let i = 0; i < NINV; i++){ const nm = el('invname-' + i), cb = el('invequip-' + i); if(nm && cb && items.includes(nm.value)){ cb.checked = true; cb.dispatchEvent(new Event('change', {bubbles:true})); } }
    ["Scarab of Protection", "Medallion of Thoughts", "Wand of Fear"].forEach((n, k) => { const s = el('attune-' + k); if(![...s.options].some(o => o.value === n)) s.add(new Option(n, n)); s.value = n; s.dispatchEvent(new Event('change', {bubbles:true})); });
    compute(); refreshLimitedFeatures(); flushSave(); }"""
STATE_ITEMS = """() => { const el = id => document.getElementById(id), rows = {};
    for(let i = 0; i < NLIMITED; i++){ const e = el('lfname-' + i), n = ((e && e.value) || '').trim(); if(n) rows[n] = el('lfmax-' + i).value + ' / ' + el('lfrec-' + i).value; }
    const raw = DATA._meta.raw || {}, T = DATA.itemText || {}, bad = /^(Scarab of Protection|Repulsion Shield|Shield of the Cavalier|Quarterstaff of the Acrobat)$/;
    return { rows, ac: acItemsState().bonus, spells: grantedSpellRows().filter(r => r.kind === "Item").map(r => r.source + ": " + r.spell + (r.use ? " (" + r.use + ")" : "")).sort(),
             equipped: [...document.querySelectorAll('.invequip')].filter(c => c.checked).map(c => el('invname-' + c.dataset.r).value).sort(),
             med: (T["Medallion of Thoughts"] || "").slice(0, 28), staff: "Enspelled Staff (Level 1)" in T, adv: ["Periapt of Health", "Talisman of Pure Good"].filter(n => n in (DATA.itemAdvText || {})),
             topAc: (DATA.acItems || []).filter(e => bad.test(e.n)).length, rawAc: Object.values(raw).reduce((n, d) => n + (d.acItems || []).filter(e => bad.test(e.n)).length, 0),
             own: T["Zz Player's Own Item"] || null, rev: DATA._meta.textRev, crev: charTextRev, saved: JSON.parse(csGet(KEY) || "{}").textRev, code: TEXT_REV, name: el('charname').value }; }"""
async def t_items(pw, new, old):
    prev = old_html(PREV_ITEMS); P = json.loads(blob_of(prev))
    work = OUT / "textfix-items"; work.mkdir(exist_ok=True); (work / "prev.html").write_text(prev, encoding="utf-8")
    server = None
    try:
        b = await pw.chromium.launch(headless=True); before = {}
        # 1. a 2.183.0 copy with a character who holds the items updates itself (its own merge code writes the new file)
        async def seed(pg):
            await pg.evaluate(SEED_ITEMS, HELD); await pg.wait_for_timeout(1200)
            before.update(await pg.evaluate(STATE_ITEMS)); await pg.evaluate("flushSave()")
        await press_update(b, work / "prev.html", work / "updated.html", build=(ROOT / "index.html").read_bytes(), prep=seed)
        rb = before.get("rows", {})
        check("items (control): the character of 2.183.0 has 5 charges on the Medallion of Thoughts, save DC 13 on the Wand of Web, 10 charges and a save DC on the Cube of Force, a row for a 2024 staff, +1 Armor Class from the Scarab of Protection, and the Fear and Knock spells",
              rb.get("Medallion of Thoughts (save DC 13)") == "5 / Dawn" and rb.get("Wand of Web (save DC 13)") == "7 / Dawn" and rb.get("Cube of Force (save DC 17)") == "10 / Dawn" and "Enspelled Staff (Level 1)" in rb
              and before["ac"] == 1 and "Wand of Fear: Fear (3 charges)" in before["spells"] and "Chime of Opening: Knock" in before["spells"] and before["adv"] == ["Periapt of Health", "Talisman of Pure Good"], before)
        made = json.loads(blob_of((work / "updated.html").read_text(encoding="utf-8")))
        raw_ac = sum(1 for d in (made["_meta"].get("raw") or {}).values() for e in d.get("acItems", []) if e["n"] in AC_2024)
        check("items update (control): the 2.183.0 build's merge takes the corrected main tables and removes the keys of the removal lists, and it leaves its per-book copies and its revision as they were",
              made["_meta"].get("textRev") == 2 and raw_ac >= 180 and made["itemText"]["Medallion of Thoughts"].startswith("The medallion has 3 charges") and "Enspelled Staff (Level 1)" not in made["itemText"]
              and not any(e["n"] in AC_2024 for e in made["acItems"]) and "Chime of Opening" not in made["itemSpells"] and "niko's mace" not in made["magicWeapons"] and "Periapt of Health" not in made["itemAdvText"],
              (made["_meta"].get("textRev"), raw_ac, made["itemText"].get("Medallion of Thoughts", "")[:40]))
        up = await boot(await b.new_context(user_agent=UA), (work / "updated.html").as_uri())
        r = await up.evaluate(STATE_ITEMS); ra = r["rows"]
        check(f"items update: the new file runs this build's code (text revision {REV}, the old copy ran {before.get('code')}), its data is at revision {REV}, and no per-book copy holds a 2024 Armor Class entry",
              r["code"] == REV and before.get("code") == 2 and r["rev"] == REV and r["rawAc"] == 0 and r["topAc"] == 0 and not up.errs, (r["code"], before.get("code"), r["rev"], r["rawAc"], up.errs))
        check("items update: the character's rows follow the 2014 text (3 charges on the Medallion of Thoughts, save DC 15 on the Wand of Web, 36 charges and no save DC on the Cube of Force, no row for the 2024 staff), and the repair is saved",
              r["name"] == "Item Holder" and ra.get("Medallion of Thoughts (save DC 13)") == "3 / Dawn" and ra.get("Wand of Web (save DC 15)") == "7 / Dawn" and "Wand of Web (save DC 13)" not in ra
              and ra.get("Cube of Force") == "36 / Dawn" and "Cube of Force (save DC 17)" not in ra and "Enspelled Staff (Level 1)" not in ra and r["crev"] == REV and r["saved"] == REV, (ra, r["crev"], r["saved"]))
        check("items update: the Scarab of Protection adds no Armor Class, the Wand of Fear casts Command and no Fear spell, the Chime of Opening and the Cube of Force cast no spell, and the Periapt of Health has no advantage line",
              r["ac"] == 0 and "Wand of Fear: Command (1 charge)" in r["spells"] and not any(s.startswith(("Wand of Fear: Fear", "Chime of Opening", "Cube of Force")) for s in r["spells"]) and r["adv"] == [], (r["ac"], r["spells"], r["adv"]))
        # 2. a browser that stored the 2.183.0 data (same data version, so the stored copy wins at boot)
        lean = {k: v for k, v in P.items() if k != "monsters"}; lean["_meta"] = {k: v for k, v in P["_meta"].items() if k != "raw"}
        lean["itemText"] = dict(lean["itemText"], **{"Zz Player's Own Item": "Mine. It has 2 charges and regains them at dawn."})
        raw = {bk: {"acItems": d["acItems"]} for bk, d in list(P["_meta"]["raw"].items())[:3] if d.get("acItems")}
        payload = json.dumps(lean, ensure_ascii=False, separators=(",", ":"))
        with socket.socket() as k:
            k.settimeout(0.5); live = k.connect_ex(("127.0.0.1", PORT)) == 0
        if not live:
            server = subprocess.Popen([sys.executable, str(ROOT / "tests" / "serve.py"), "--root", str(ROOT), "--port", str(PORT)]); time.sleep(1.5)
        ctx = await b.new_context(service_workers="block"); page = await ctx.new_page(); await page.goto(f"http://127.0.0.1:{PORT}/version.json")
        fit = await page.evaluate("([p, r]) => { try { localStorage.setItem('dnd-sheet-sources', p); localStorage.setItem('dnd-sheet-sources-raw', r); return true; } catch (e) { return String(e.name); } }", [payload, json.dumps(raw)])
        if fit is not True: print(f"SKIP items stored: the old data ({len(payload):,} chars) does not fit this browser's storage ({fit})")
        else:
            page = await boot(ctx, f"http://127.0.0.1:{PORT}/?web")
            s = await page.evaluate("""() => { const st = JSON.parse(localStorage.getItem('dnd-sheet-sources') || 'null'), sr = JSON.parse(localStorage.getItem('dnd-sheet-sources-raw') || 'null') || {};
                const bad = /^(Scarab of Protection|Repulsion Shield|Shield of the Cavalier|Quarterstaff of the Acrobat)$/, base = JSON.parse(document.getElementById('source-data').textContent);
                const same = t => Object.keys(base[t]).filter(n => n in DATA[t] && JSON.stringify(DATA[t][n]) !== JSON.stringify(base[t][n])).length;
                return { stored: DATA === undefined ? null : (DATA._meta.books || []).length, diff: [same("itemText"), same("itemAdvText"), same("itemSpells")], own: DATA.itemText["Zz Player's Own Item"] || null,
                         gone: ["Enspelled Staff (Level 1)", "Wave", "Dread Helm"].filter(n => n in DATA.itemText).concat(["Chime of Opening"].filter(n => n in DATA.itemSpells), ["Periapt of Health"].filter(n => n in DATA.itemAdvText), Object.keys(DATA.magicWeapons).filter(n => n === "niko's mace")),
                         topAc: DATA.acItems.filter(e => bad.test(e.n)).length, rawBooks: Object.keys(DATA._meta.raw || {}).length, rawAc: Object.values(DATA._meta.raw || {}).reduce((n, d) => n + (d.acItems || []).filter(e => bad.test(e.n)).length, 0),
                         rev: DATA._meta.textRev, st: st && [st._meta.textRev, (st.itemText["Medallion of Thoughts"] || "").slice(0, 28), "Enspelled Staff (Level 1)" in st.itemText, st.acItems.filter(e => bad.test(e.n)).length, st.itemText["Zz Player's Own Item"] ? 1 : 0],
                         sr: Object.values(sr).reduce((n, d) => n + (d.acItems || []).filter(e => bad.test(e.n)).length, 0) }; }""")
            check("items stored: the stored data takes the build's value for each item that both have, loses the removed keys in the main tables and in its per-book copies, and keeps the player's own entry",
                  s["diff"] == [0, 0, 0] and s["own"] and s["gone"] == [] and s["topAc"] == 0 and s["rawBooks"] == 3 and s["rawAc"] == 0 and s["rev"] == REV and not page.errs, (s, page.errs))
            check("items stored: the corrected copy is written back, so this runs once (control: the stored data held 5 charges, the 2024 staff and 4 Armor Class entries in each per-book copy)",
                  s["st"] == [REV, "The medallion has 3 charges.", False, 0, 1] and s["sr"] == 0 and P["itemText"]["Medallion of Thoughts"].startswith("The medallion has 5 charges") and "Enspelled Staff (Level 1)" in P["itemText"]
                  and sum(1 for d in raw.values() for e in d["acItems"] if e["n"] in AC_2024) == 12, s)
        await b.close()
    finally:
        if server: server.terminate()
        shutil.rmtree(work, ignore_errors=True)

TESTS = {"shipped": t_shipped, "parity": t_parity, "character": t_character, "update": t_update, "restore": t_restore, "stored": t_stored, "rev2": t_rev2, "items": t_items}
BY_NAME = {"live": t_live, "copy": t_copy}   # need the network, or a file of yours

async def main():
    names = sys.argv[1:] or list(TESTS); TESTS.update(BY_NAME)
    new = (ROOT / "index.html").read_text(encoding="utf-8"); old = old_html()
    was, now = json.loads(blob_of(old_html(PREV_ITEMS))), json.loads(blob_of(new))
    for t in ("itemText", "itemAdvText", "itemSpells", "acItems", "magicWeapons"):
        flat = lambda v: {e["n"]: e["b"] for e in v} if isinstance(v, list) else (v or {})
        pairs = [(was.get(t), now.get(t))] + [(d.get(t), (now["_meta"]["raw"].get(bk) or {}).get(t)) for bk, d in was["_meta"]["raw"].items()]
        ITEM_FIX[t] = {n for a, b in pairs for n in set(flat(a)) | set(flat(b)) if flat(a).get(n) != flat(b).get(n)}
    prev = json.loads(blob_of(old_html(PREV_RACES))); by = lambda L: {r["name"]: r for r in L or []}
    for bk, (a, b) in [("", (prev.get("races"), now.get("races")))] + [(bk, ((prev["_meta"]["raw"].get(bk) or {}).get("races"), (now["_meta"]["raw"].get(bk) or {}).get("races"))) for bk in set(prev["_meta"]["raw"]) | set(now["_meta"]["raw"])]:
        RACE_FIX[bk] = {n for n in set(by(a)) | set(by(b)) if by(a).get(n) != by(b).get(n)}
    VARIANT_BG.update(b["name"] for b in json.loads(blob_of(old))["backgrounds"] if not (b.get("feature") or {}).get("name") and b["name"] != "Custom Background")
    async with async_playwright() as pw:
        for n in names:
            print(f"--- {n}")
            try: await TESTS[n](pw, new, old)
            except Exception as e:
                import traceback
                traceback.print_exc(limit=3); check(f"{n}: ran to completion", False, repr(e)[:300])
    print("\nFAILED:" if fails else "\nALL PASS", fails if fails else "")
    sys.exit(1 if fails else 0)
if __name__ == "__main__": asyncio.run(main())
