"""Race data tests (2.185.0, 2.187.0): each race of the build is the race that the 2014 source gives after the subrace merge.
5etools stores a subrace as what differs from its parent, and its site merges the two (Renderer.race._getMergedSubrace).
Until 2.185.0 the sheet read each half and added the results, and it took the parent by name alone, so the 2024 Dwarf,
Elf, Halfling, Human, Tiefling and Aasimar gave their traits to the 2014 subraces.
The judges, strongest first:
  merge      5etools' own scripts and its own data loader (DataUtil.race.loadJSON), run in a headless page that gets
             the mirror's files and no network. The baker's merge (build-data.py merged_races) and the page loader's
             merge (index.html etMergedRaces) must agree with it on the 16 fields the sheet reads, for every 2014 race.
             Two stated differences, each held to its rule: a lineage race (5etools writes a Languages trait and
             ability choices in its code, the sheet keeps the data of the book for those two and takes the language
             list), and a subrace that prints its own Languages trait (the sheet gives it its own language list).
  books      the baker and the page loader write the same race list for each book, and each per-book list of the build
             is that list. The control is the data and the loader of 2.184.0, read from git.
  shipped    the main list is the list a rebuild makes from the per-book lists, the carrier for older copies resolves
             to the per-book lists, and the page takes the carrier off on open.
  table      RACE_FIXES (what an old character keeps from a race) against the two builds' data.
  character  a Fighter of each changed race from the 2.184.0 builder, opened in this build, against one made here.
  update     a 2.184.0 copy runs its own Update (its older merge code writes the new file), then the file is opened.
  stored     a browser that stored the 2.184.0 library.
  lineage    2.187.0. A race of the newer race format (a `lineage` string in races.json: a tabaxi, a fairy) gives the
             languages of the human, the list that 5etools' code gives it. The monster entries of the Dungeon Master's
             Guide (the trait tag "NPC Race") are marked and the race picker does not show them. A language picker
             that the builder leaves empty is in the banner. A character of 2.186.1 gets Common and the open pick
             one time, and a 2.186.1 copy that runs its own Update gets the new lists. The control is 2.186.1.
  tools      2.188.0. A race with a tool of the player's choice (toolProficiencies with "any", "anyArtisansTool" or a
             "choose" list in races.json) has one picker for each pick on the Race step. The oracle is the merged race
             list of 5etools' own loader. The pick is saved, so Edit Character writes the Tools line of the race one
             time. Until 2.188.0 the dialog after the build held the pick, and each Edit added a copy of the line.
             The control is 2.187.0.
Needs the repo's history, `pip install playwright`, `playwright install chromium` and, for merge, books and tools, a
local 5etools mirror (FIVETOOLS_ROOT, default ~/My Drive/5etools).
Usage: python3 tests/test_races.py [merge] [books] [shipped] [table] [character] [update] [stored] [lineage] [tools]"""
import asyncio
import collections
import json
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import test_choices as tc  # a character from the builder (JS_OLDNEW), the table reader
PORT = 8768   # each test file has its own port, so the files can run at the same time
import test_textfix as tf  # the update of an older copy (press_update), the page boot

ET = Path(os.path.expanduser(os.environ.get("FIVETOOLS_ROOT", "~/My Drive/5etools")))
OUT = ROOT / "tmp" / "test-out"; OUT.mkdir(parents=True, exist_ok=True)   # tmp/ is gitignored
PREV = "5365a23"   # 2.184.0, the last release with the old race tables
PREV_REV = 3       # its text revision
MID = "694d980"    # 2.185.0, the release that corrected the race tables: what it changed is counted against this build of it
PREV_LIN = "c718b2c"   # 2.186.1, the last release where a lineage race gave no language and the race picker showed the monster entries
PREV_TOOL = "31cb059"  # 2.187.0, the last release where the dialog after the build held the tool pick of a race
REV = 5            # the text revision of this build (TEXT_REV in index.html)
FIELDS = ["entries", "ability", "speed", "darkvision", "resist", "size", "languageProficiencies", "skillProficiencies", "toolProficiencies",
          "weaponProficiencies", "armorProficiencies", "feats", "additionalSpells", "immune", "vulnerable", "conditionImmune"]
BREW = {"Feathren", "Etherean", "Geleton"}   # 2.192.0: the races of the two Griffon's Saddlebag books, after the 130 of the official books
NO_LIST = {"The Wild Beyond the Witchlight"}   # the build holds no race list for this book: its two races are the ones Monsters of the Multiverse prints again

fails = []
def check(label, cond, extra=None):
    print(("PASS " if cond else "FAIL ") + label + ((" :: " + str(extra)[:900]) if (extra is not None and not cond) else ""))
    if not cond: fails.append(label)

canon = lambda v: json.dumps(v, sort_keys=True, ensure_ascii=False)
blob = lambda html: json.loads(tf.blob_of(html))
bare = lambda r: {k: v for k, v in r.items() if not k.startswith("_")}
_bd = None
def baker():
    global _bd
    if _bd is None: _bd = tf.baker()
    return _bd

def book_codes(D):
    """{book name of the build: its 5etools code}"""
    bd = baker(); names = {}
    for fn in ("books.json", "adventures.json"):
        j = bd.load(fn)
        for b in j.get("book", []) + j.get("adventure", []): names[b["name"]] = b.get("id") or b.get("source")
    out = {bk: names.get(bk) or next((c for c, n in bd.BOOK_NAMES.items() if n == bk), None) for bk in D["_meta"]["books"]}
    return {bk: c for bk, c in out.items() if c}

async def mirror_page(browser, path):
    """a build, opened from its file, that can read the 5etools mirror at http://mirror.test and nothing else"""
    ctx = await browser.new_context(); errs = []
    async def mirror(route):
        f = ET / "data" / route.request.url.split("/data/", 1)[-1].split("?")[0]
        if f.is_file(): await route.fulfill(path=str(f), content_type="application/json", headers={"Access-Control-Allow-Origin": "*"})
        else: await route.fulfill(status=404, body="", headers={"Access-Control-Allow-Origin": "*"})
    await ctx.route("http://mirror.test/**", mirror)
    page = await ctx.new_page(); page.on("pageerror", lambda e: errs.append(str(e)[:300]))
    await page.goto(Path(path).as_uri(), wait_until="load", timeout=180000)
    await page.wait_for_function("typeof _initDone !== 'undefined' && _initDone === true", timeout=120000)
    return ctx, page, errs

# ---- merge: 5etools' own scripts ---------------------------------------------------------------------------------------
ORACLE_JS = """async (fields) => { const j = await DataUtil.race.loadJSON(); return j.race.map(r => { const o = {name: r.name, source: r.source, edition: r.edition || null};
    fields.forEach(f => { if(r[f] !== undefined) o[f] = r[f]; }); return o; }); }"""
MERGED_JS = """async () => { const base = "http://mirror.test"; await fetchBookCatalog(base);
    const raw = await (await fetch(base + "/data/races.json")).json();
    return etMergedRaces(raw).map(x => [x.r, x.src, x.parent ? [x.parent.name, x.parent.source] : null]); }"""
async def oracle_races(browser):
    ctx = await browser.new_context(); errs = []
    async def serve(route):
        u = route.request.url.split("?")[0]
        if u.endswith("/blank.html"): return await route.fulfill(status=200, content_type="text/html", body="<!doctype html><title>oracle</title>")
        f = ET / "data" / u.split("/data/", 1)[1] if "/data/" in u else None
        if f and f.is_file(): return await route.fulfill(path=str(f), content_type="application/json")
        await route.fulfill(status=404, body="")
    await ctx.route("**/*", serve)   # the mirror's scripts get its own data files and nothing else
    page = await ctx.new_page(); page.on("pageerror", lambda e: errs.append(str(e)[:300]))
    await page.goto("http://mirror.test/blank.html")
    await page.add_script_tag(content='globalThis.VetoolsConfig = {get: (group, key) => (group === "styleSwitcher" && key === "style") ? "classic" : null};')   # the site's setting for the 2014 wording
    for f in ("parser.js", "utils.js", "render.js"): await page.add_script_tag(content=(ET / "js" / f).read_text(encoding="utf-8"))
    got = await page.evaluate(ORACLE_JS, FIELDS); await ctx.close()
    return got, errs

_mid = None
def mid_blob():   # the data of 2.185.0, from git
    global _mid
    if _mid is None: _mid = blob(tf.old_html(MID))
    return _mid

def prev_file(name):   # a file of the control release, from git
    return subprocess.run(["git", "-C", str(ROOT), "show", f"{PREV}:{name}"], capture_output=True, check=True).stdout.decode("utf-8")

def own_languages(raw):
    """(name, book) of each merged subrace that prints its own Languages trait over a parent with a language list, where
    the 5etools data does not also set overwrite.languageProficiencies. 5etools then adds the two lists (a half-orc
    with the Mark of Finding speaks Common, Orc and Goblin). The sheet gives the subrace its own list."""
    bd = baker(); pool = bd.race_pool(raw); out = {}
    for s in (bd.subrace_copy(x, raw) for x in raw.get("subrace", [])):
        if bd.is_2024(s) or not s.get("raceName"): continue
        p = pool.get((s["raceName"], s.get("raceSource") or "PHB"))
        own = any(isinstance(e, dict) and str((e.get("data") or {}).get("overwrite") or "").lower().strip() == "languages" for e in s.get("entries") or [])
        if p and own and s.get("languageProficiencies") and p.get("languageProficiencies") and not (s.get("overwrite") or {}).get("languageProficiencies"):
            out[(bd.subrace_name(p["name"], s.get("name")), s.get("source") or p.get("source"))] = s["languageProficiencies"]
    return out

def judge_merge(mine, theirs, raw):
    """mine = [(entry, book, parent)] from one of the sheet's two merges. -> the facts the checks read"""
    bd = baker(); has_sub = {(s.get("raceName"), s.get("raceSource") or "PHB") for s in raw.get("subrace", []) if s.get("raceName")}
    by = {(m["name"], src): (m, par) for m, src, par in mine}
    lone = [k for k in by if k not in theirs and not (by[k][1] is None and k in has_sub)]   # a race with named subraces is on the sheet as itself too. 5etools shows only its subraces
    lack = sorted(k for k, r in theirs.items() if k not in by and not bd.is_2024(r))
    wrong, lang, lineage = [], {}, 0
    for k, (m, _par) in by.items():
        t = theirs.get(k)
        if t is None: continue
        lin = m.get("lineage") not in (None, True); lineage += lin
        for f in FIELDS:
            a, b = m.get(f), t.get(f)
            if lin and f == "entries":      # 5etools adds one Languages trait to a lineage race before the subrace merge
                extra = [e for e in (b or []) if isinstance(e, dict) and e.get("name") == "Languages" and e not in (a or [])]
                if len(extra) == 1: b = [e for e in b if e is not extra[0]]
            if lin and f == "ability" and a is None: continue   # ...and ability choices where the book's data has none. The language list that it adds there is the sheet's too (2.187.0)
            if canon(a) == canon(b): continue
            if f == "languageProficiencies": lang[k] = a
            else: wrong.append((k, f, canon(a)[:160], canon(b)[:160]))
    return {"n": len(by), "both": sum(1 for k in by if k in theirs), "lone": lone, "lack": lack, "wrong": wrong, "lang": lang, "lineage": lineage}

async def t_merge(pw, new, old):
    if not (ET / "js" / "render.js").is_file(): print("SKIP merge: no 5etools mirror at", ET); return
    bd = baker(); raw = bd.load("races.json")
    b = await pw.chromium.launch(headless=True)
    got, errs = await oracle_races(b); theirs = {(r["name"], r["source"]): r for r in got}
    check(f"oracle: 5etools' own loader merges races.json into {len(got)} races with no script error", len(got) > 200 and not errs and len(theirs) == len(got), (len(got), errs))
    py = bd.merged_races(raw)
    ctx, page, perrs = await mirror_page(b, ROOT / "index.html")
    js = [(r, src, tuple(par) if par else None) for r, src, par in await page.evaluate(MERGED_JS)]
    await ctx.close()
    pykey = [(canon(m), src, (par["name"], par.get("source")) if par else None) for m, src, par in py]
    jskey = [(canon(m), src, par) for m, src, par in js]
    diff = [(a[1], json.loads(a[0]).get("name")) for a, c in zip(pykey, jskey, strict=False) if a != c]
    check(f"merge: the baker and the page loader make the same {len(py)} whole entries from races.json, in the same order", len(py) == len(js) > 200 and not diff and not perrs, (len(py), len(js), diff[:6], perrs))
    expect = own_languages(raw); held = set()
    for label, mine in (("baker", py), ("page loader", [(m, src, par) for m, src, par in js])):
        j = judge_merge(mine, theirs, raw)
        check(f"merge ({label}): each 2014 race that 5etools makes is one the sheet makes, and each one of the sheet is 5etools' or a race with subraces ({j['both']} in both)", j["both"] > 200 and not j["lone"] and not j["lack"], (j["lone"][:6], j["lack"][:6]))
        check(f"merge ({label}): the 16 fields the sheet reads are 5etools' own for each of the {j['both']} races ({j['lineage']} are lineage races, judged without the Languages trait and the ability choices that 5etools writes in its code)", not j["wrong"] and j["lineage"] >= 40, j["wrong"][:4])
        check(f"merge ({label}): the language list differs from 5etools' for the {len(expect)} subraces that print their own Languages trait, and for no other race. Each has the list of its own data",
              set(j["lang"]) == set(expect) and all(canon(j["lang"][k]) == canon(expect[k]) for k in expect) and len(expect) >= 1, (sorted(j["lang"]), sorted(expect)))
        held = set(j["lang"])
    D = blob(new); baked = {r["name"] for d in D["_meta"]["raw"].values() for r in d.get("races", [])}
    in_build = sorted(k[0] for k in held if k[0] in baked)
    check("merge: in the books of the build that rule changes one race, the half-orc with the Mark of Finding (Common and Goblin, no Orc)", in_build == ["Half-Orc (Variant; Mark of Finding)"], in_build)
    # control: the oracle can say no. The merge of 2.184.0's baker (git) fails the same judge.
    src = prev_file("build-data.py")
    check("control: the baker of 2.184.0 has no subrace merge (it read each half and added the results)", "def merge_subrace" not in src and "def merged_races" not in src)
    spoiled = [(dict(m, speed=25) if m.get("name") == "Elf (Wood)" else m, s, p) for m, s, p in py]
    j = judge_merge(spoiled, theirs, raw)
    check("control: a Wood Elf with a walking speed of 25 fails the judge (5etools says 35)", [w[:2] for w in j["wrong"]] == [(("Elf (Wood)", "PHB"), "speed")] and theirs[("Elf (Wood)", "PHB")]["speed"] == 35, j["wrong"][:3])
    bare_lin = [({k: v for k, v in m.items() if k != "languageProficiencies"} if m.get("name") == "Tabaxi" and s == "MPMM" else m, s, p) for m, s, p in py]
    j = judge_merge(bare_lin, theirs, raw)
    check("control: a tabaxi with no language list fails the judge (5etools gives a lineage race Common and one standard language)",
          set(j["lang"]) == set(expect) | {("Tabaxi", "MPMM")} and canon(theirs[("Tabaxi", "MPMM")]["languageProficiencies"]) == canon([{"common": True, "anyStandard": 1}]), sorted(set(j["lang"]) - set(expect)))
    await b.close()

# ---- books: the per-book race lists -------------------------------------------------------------------------------------
BOOKS_JS = """async (codes) => { const base = "http://mirror.test"; await fetchBookCatalog(base);
    const J = async f => (await fetch(base + "/data/" + f)).json(), races = await J("races.json"), fluff = await J("fluff-races.json"), out = {};
    for(const bk in codes) out[bk] = etRaces(races, codes[bk], fluff);
    return out; }"""
FACTS = {   # race: what the 2014 source gives, as (label, how to read it from an entry of the sheet)
    "Dwarf (Mountain)": ("no Dwarven Toughness, darkvision 60", lambda r: "Dwarven Toughness" not in [t["name"] for t in r["traits"]] and r["darkvision"] == 60),
    "Elf (Wood)": ("walks 35 feet, no skill choice", lambda r: r["speed"] == 35 and not (r.get("prof") or {}).get("skillChoose")),
    "Half-Elf (Variant; Mark of Storm)": ("Charisma +2 and Dexterity +1", lambda r: r["ability"] == [{"cha": 2, "dex": 1}]),
    "Human (Mark of Handling)": ("no feat, Medium", lambda r: not r.get("featGrants") and r["size"] == "Medium"),
    "Tiefling (Dispater)": ("no Infernal Legacy", lambda r: "Infernal Legacy" not in [t["name"] for t in r["traits"]] and "Legacy of Dis" in [t["name"] for t in r["traits"]]),
    "Aasimar (Protector)": ("no Celestial Revelation, has Radiant Soul", lambda r: "Celestial Revelation" not in [t["name"] for t in r["traits"]] and "Radiant Soul" in [t["name"] for t in r["traits"]]),
    "Dragonborn (Draconblood)": ("no damage resistance", lambda r: not r.get("resist") and "Damage Resistance" not in [t["name"] for t in r["traits"]]),
    "Elf (Mark of Shadow)": ("casts Minor Illusion and Invisibility", lambda r: sorted(r.get("spells") or []) == ["Invisibility", "Minor Illusion"]),
}
def effect(r):
    """what a race gives a character, without the shape of the data: the ability bonuses as sums and choices, no lore
    text, no key for the parent's book, no empty list"""
    o = {k: v for k, v in bare(r).items() if k not in ("flavor", "psrc") and v not in ([], "", 0, None)}
    fixed, choices = collections.Counter(), []
    for rec in r.get("ability") or []:
        for k, v in rec.items():
            if isinstance(v, int): fixed[k] += v
            else: choices.append(canon({k: v}))
    o["ability"] = [sorted(fixed.items()), sorted(choices)]
    return canon(o)

def rebuilt(D):
    """{name: (book, entry)}: the main race list as a rebuild makes it. The enabled books in order, the later book wins."""
    m = D["_meta"]; off = set(m.get("disabled") or []); out = collections.OrderedDict()
    for bk in m["books"]:
        if bk in off: continue
        for r in (m["raw"].get(bk) or {}).get("races", []): out[r["name"]] = (bk, r)
    return out

async def t_books(pw, new, old):
    if not (ET / "data" / "races.json").is_file(): print("SKIP books: no 5etools data at", ET); return
    bd = baker(); raw = bd.load("races.json"); D, P = blob(new), blob(old)
    codes = book_codes(D)
    b = await pw.chromium.launch(headless=True)
    ctx, page, errs = await mirror_page(b, ROOT / "index.html"); js = await page.evaluate(BOOKS_JS, codes); await ctx.close()
    bad, n = [], 0
    for bk, code in codes.items():
        bd.SRC_TAG = code   # pyright: ignore[reportAttributeAccessIssue]  the baker reads one book at a time
        py = bd.build_races(raw)
        if [r["name"] for r in py] != [r["name"] for r in js[bk]]: bad.append((bk, "names")); continue
        for a, c in zip(py, js[bk], strict=True):
            n += 1
            d = [k for k in sorted(set(a) | set(c)) if k != "spellUses" and canon(a.get(k)) != canon(c.get(k))]   # spellUses: the rows of an innate spell, which only the page loader writes
            if d: bad.append((bk, a["name"], d))
    check(f"books: the baker and the page loader write the same race list for each of {len(codes)} books ({n} races)", len(codes) >= 50 and n >= 170 and not bad and not errs, (bad[:6], errs))
    lists = {bk: d.get("races") or [] for bk, d in D["_meta"]["raw"].items()}
    held = {bk: L for bk, L in lists.items() if L and bk in codes}
    off = [(bk, r["name"]) for bk, L in held.items() for r, w in zip(L, js[bk], strict=False) if canon(r) != canon(w)] + [(bk, "length") for bk, L in held.items() if len(L) != len(js[bk])]
    none = sorted(bk for bk in codes if js[bk] and not lists.get(bk))
    total = sum(len(L) for L in held.values())
    check(f"books: each of the {len(held)} per-book race lists of the build is the list the page loader reads from the mirror ({total} races). One book with races has no list: {min(NO_LIST)}",
          len(held) == 18 and total == 172 and not off and set(none) == NO_LIST, (off[:6], none))
    main = {r["name"]: r for r in D["races"]}; was = {r["name"]: r for r in P["races"]}; mid = {r["name"]: r for r in mid_blob()["races"]}
    said = {n: (label, fn(main[n]), fn(was[n])) for n, (label, fn) in FACTS.items()}
    check("books: eight named races hold the 2014 value (" + "; ".join(f"{n}: {v[0]}" for n, v in said.items()) + ")", all(v[1] for v in said.values()), {n: v[1] for n, v in said.items()})
    check("control: 2.184.0 held the wrong value for each of the eight", not any(v[2] for v in said.values()), {n: v[2] for n, v in said.items()})
    # control: the same judge on the data of 2.184.0
    old_lists = {bk: d.get("races") or [] for bk, d in P["_meta"]["raw"].items() if (d.get("races") and bk in codes)}
    stale = sorted({(bk, r["name"]) for bk, L in old_lists.items() for r in L if canon(r) != canon(next((w for w in js[bk] if w["name"] == r["name"]), None))})
    rule = rebuilt(D)
    moved = [n for n in mid if canon(bare(mid[n])) != canon(bare(was[n]))]; value = [n for n in moved if effect(mid[n]) != effect(was[n])]
    check(f"control: {len(stale)} entries of the per-book lists of 2.184.0 are not what the loader reads, and {len(moved)} of its {len(was)} main races differ from the ones of 2.185.0: {len(value)} in a value, {len(moved) - len(value)} in the shape of the data alone (one record for the ability bonuses, no empty list of innate spell rows, the new key for the parent's book)",
          len(stale) >= 60 and [n for n in main if n not in BREW] == list(was) == list(mid) and len(was) == 130 and len(moved) == 68 and len(value) == 55, (len(stale), len(moved), len(value)))
    ctx, page, errs = await mirror_page(b, OUT / f"races-{PREV}.html")
    oldjs = await page.evaluate("""async () => { const base = "http://mirror.test"; await fetchBookCatalog(base);
        const J = async f => (await fetch(base + "/data/" + f)).json(), L = etRaces(await J("races.json"), "ERLW", await J("fluff-races.json")), g = n => L.find(r => r.name === n) || {};
        return { storm: g("Half-Elf (Variant; Mark of Storm)").ability, handling: g("Human (Mark of Handling)").featGrants || 0 }; }""")
    await ctx.close()
    check("control: the loader of 2.184.0 reads a half-elf with the Mark of Storm as two ability records (the half-elf's and its own) from the same mirror", len(oldjs["storm"] or []) == 2 and rule["Half-Elf (Variant; Mark of Storm)"][1]["ability"] == [{"cha": 2, "dex": 1}], oldjs)
    await b.close()

# ---- shipped: the main list, the carrier, the open page ------------------------------------------------------------------
SHIPPED_JS = """() => { const norm = r => JSON.stringify(Object.keys(r).filter(k => k.charAt(0) !== "_").sort().map(k => [k, r[k]]));
    const before = DATA.races.map(r => [r.name, norm(r)]), raw = DATA._meta.raw || {};
    const out = { code: TEXT_REV, rev: DATA._meta.textRev, carrier: "bookRaces" in DATA, races: DATA.races.length, pass: refreshRaceTables(DATA, JSON.parse($("source-data").textContent), false),
        books: Object.keys(raw).filter(b => (raw[b].races || []).length).length, total: Object.values(raw).reduce((a, b) => a + (b.races || []).length, 0) };
    bakeSourceData(); out.baked = /"bookRaces"/.test($("source-data").textContent); out.bakedRev = JSON.parse($("source-data").textContent)._meta.textRev;
    rebuildFromSources(); hbApplyToData(); tagSourcesFromRaw(DATA);
    const after = DATA.races.map(r => [r.name, norm(r)]);
    out.diff = before.filter((x, i) => !after[i] || after[i][0] !== x[0] || after[i][1] !== x[1]).map(x => x[0]); out.after = after.length;
    return out; }"""
async def t_shipped(pw, new, old):
    D = blob(new); rule = rebuilt(D); m = D["_meta"]
    names = [r["name"] for r in D["races"]]
    off = [n for n, r in zip(names, D["races"], strict=True) if n not in rule or canon(r) != canon(rule[n][1])]
    check(f"shipped: the {len(names)} main races are the races a rebuild makes from the per-book lists (the enabled books in order, the later book wins)", len(names) == 133 and names == list(rule) and not off, off[:6])
    car = D.get("bookRaces") or {}; main = {r["name"]: r for r in D["races"]}
    back = {bk: [main.get(x) if isinstance(x, str) else x for x in L] for bk, L in car.items()}
    lists = {bk: d["races"] for bk, d in m["raw"].items() if d.get("races") and bk in car}
    nref = sum(isinstance(x, str) for L in car.values() for x in L); nobj = sum(isinstance(x, dict) for L in car.values() for x in L)
    check(f"shipped: the carrier for older copies names {len(car)} books and resolves to their per-book lists ({nref} names of main entries, {nobj} whole entries)",
          len(car) == 18 and canon(back) == canon(lists) and nref + nobj == 172 and nref > nobj and m.get("textRev") == REV, (len(car), nref, nobj, m.get("textRev")))
    b = await pw.chromium.launch(headless=True); page = await tf.boot(await b.new_context(), (ROOT / "index.html").as_uri())
    r = await page.evaluate(SHIPPED_JS)
    check(f"shipped: the open page holds no carrier, its data is at revision {REV}, a second pass changes nothing, and a file saved from it has no carrier",
          r["code"] == REV and r["rev"] == REV and r["carrier"] is False and r["pass"] is False and r["baked"] is False and r["bakedRev"] == REV and r["races"] == 133 and r["books"] == 21 and r["total"] == 179 and not page.errs, (r, page.errs))
    check("shipped: a rebuild from the per-book lists in the page gives the same 133 races", r["after"] == 133 and r["diff"] == [], r["diff"][:8])
    await b.close()

# ---- table: what an old character keeps -----------------------------------------------------------------------------------
def text_hash(s):   # the same hash as textHash() in index.html: FNV-1a over the UTF-16 units, in base 36
    h = 2166136261; u = s.encode("utf-16-le")
    for i in range(0, len(u), 2):
        h ^= u[i] | (u[i + 1] << 8); h = (h * 16777619) & 0xFFFFFFFF
    out = ""
    while True:
        h, r = divmod(h, 36); out = "0123456789abcdefghijklmnopqrstuvwxyz"[r] + out
        if not h: return out
uniq = lambda L: list(dict.fromkeys(L or []))
spell_line = lambda names: "Racial Spells. Granted by your race: " + ", ".join(names) + ". Add them to your Spells page."
def expected_fixes(P, D):
    """{race: {t, s}} from the main races of the two builds: t = each trait block that the old build wrote and this build
    does not write (its title and the hash of the block), s = each innate spell row that is gone"""
    was = {r["name"]: r for r in P["races"]}; out = {}
    for r in D["races"]:
        o = was.get(r["name"])
        if not o: continue
        now = {t["name"]: t["text"] for t in r["traits"]}; t, e = {}, {}
        for tr in o["traits"]:
            if now.get(tr["name"]) != tr["text"]: t.setdefault(tr["name"], []).append(text_hash((tr["name"] + ". " + tr["text"]).strip()))
        if uniq(o.get("spells")) and uniq(o.get("spells")) != uniq(r.get("spells")): t["Racial Spells"] = [text_hash(spell_line(uniq(o["spells"])))]
        if t: e["t"] = {k: uniq(v) for k, v in t.items()}
        s = [x for x in uniq(su["n"] for su in o.get("spellUses") or []) if x not in {su["n"] for su in r.get("spellUses") or []}]
        if s: e["s"] = s
        if e: out[r["name"]] = e
    return out

async def t_table(pw, new, old):
    T = tc.js_table(new, "RACE_FIXES") or {}; want = expected_fixes(blob(old), blob(new))
    got = {n: {k: v for k, v in e.items() if k != "p"} for n, e in T.items()}; got = {n: e for n, e in got.items() if e}
    ntitles = sum(len(e.get("t", {})) for e in want.values())
    check(f"table: RACE_FIXES names each trait block that 2.184.0 wrote and this build does not ({ntitles} blocks of {len(want)} races) and each innate spell row that is gone, and nothing else",
          canon(got) == canon(want) and len(want) >= 40, (sorted(set(got) ^ set(want))[:6], [n for n in want if n in got and canon(got[n]) != canon(want[n])][:4]))
    lines = [(n, l) for n, e in T.items() for l in e.get("p", [])]
    check(f"table: each of its {len(lines)} proficiency lines ends with the name of its race, and the table holds no trait text", len(lines) >= 15 and all(l.endswith(f"({n})") for n, l in lines)
          and max(len(h) for e in T.values() for hs in e.get("t", {}).values() for h in hs) <= 7, lines[:3])
    b = await pw.chromium.launch(headless=True); page = await tf.boot(await b.new_context(), (ROOT / "index.html").as_uri())
    same = await page.evaluate("(ss) => ss.map(s => textHash(s))", ["", "Darkvision. You can see.", "Größe – “x” 🎲"])
    check("table: the hash of the test is the hash of the page (also for text outside ASCII)", same == [text_hash(s) for s in ["", "Darkvision. You can see.", "Größe – “x” 🎲"]], same)
    await b.close()

# ---- character: a character of each changed race ------------------------------------------------------------------------------
CLEAR = "() => { for(let i = 0; i < NLIMITED; i++) clearLfRow(i); const g = $('gen-item-limited'); if(g) g.value = ''; }"   # one page makes many characters: no row of the last one may stay
LIVE = """() => ({ hp: $("hpmax").value, speed: $("speed").value, senses: senseChips().map(c => c.text).sort(), racial: JSON.stringify(bonusVals.racial),
    skills: SKILLS.map(s => s[0]).filter(k => ($("skp-" + k) || {}).checked), prof: $("proficiencies").value.split("\\n").filter(l => l.trim()),
    blocks: _splitBlocks($("features").value).map(b => b.trim()).filter(Boolean).sort(), features: $("features").value,
    def: defenseChips().map(c => c.raw).sort(),
    asi: asiChoices.map(s => (s.source || "") + ":" + (s.feat || "")),
    rows: Array.from({length: NLIMITED}, (_, i) => [($("lfname-" + i).value || "").trim(), $("lfmax-" + i).value, $("lfrec-" + i).value]).filter(r => r[0]).map(r => r.join(" | ")).sort() })"""
LOAD = "(d) => { applyAll(JSON.parse(d)); compute(); return (" + LIVE + ")(); }"
SAME = ("hp", "speed", "senses", "skills", "prof", "blocks", "def", "rows")   # what an old character must share with a new one
async def t_character(pw, new, old):
    P = blob(old); mid = {r["name"]: r for r in mid_blob()["races"]}; was = {r["name"]: r for r in P["races"]}
    races = [n for n in mid if canon(bare(mid[n])) != canon(bare(was[n]))]   # the races that 2.185.0 changed
    b = await pw.chromium.launch(headless=True)
    op = await tc.boot(b, OUT / f"races-{PREV}.html"); np = await tc.boot(b, ROOT / "index.html")
    seen, raw_diff, left, keep = {}, [], {}, {}
    for race in races:
        args = ["Fighter", 4, "Champion", race, "", {}]
        await op.evaluate(CLEAR); od = await op.evaluate(tc.JS_OLDNEW, args); ol = await op.evaluate(LIVE)
        await np.evaluate(CLEAR); await np.evaluate(tc.JS_OLDNEW, args); nl = await np.evaluate(LIVE)
        await np.evaluate(CLEAR); ll = await np.evaluate(LOAD, od)
        seen[race] = (ol, nl, ll); keep[race] = od
        if any(ol[k] != nl[k] for k in SAME): raw_diff.append(race)
        d = [k for k in SAME if ll[k] != nl[k]]
        if d: left[race] = d
    FIND = "Half-Orc (Variant; Mark of Finding)"   # the one race where a pick of the player is in the old value: not repaired, by design
    f = seen.get(FIND, ({}, {}, {}))
    check(f"character (control): a Fighter 4 from the 2.184.0 builder differs from one made here for {len(raw_diff)} of the {len(races)} changed races (the other races changed in the shape of the data, or in a value that this character does not show)",
          len(races) == 68 and len(raw_diff) >= 50, (len(races), len(raw_diff)))
    check(f"character: opened in this build, the old character of each of the {len(races) - 1} other races has the Features blocks, proficiency lines, Limited Features rows, Max HP, speed, senses, skills and defenses of a new one",
          sorted(left) == [FIND] and not op.errs and not np.errs, ({k: v for k, v in left.items() if k != FIND}, op.errs[:2], np.errs[:2]))
    check("character: the half-orc with the Mark of Finding keeps what the player has from the old race (Intimidation and the Orc language). Its Features blocks, rows, Max HP and speed follow the new race",
          sorted(left.get(FIND, [])) == ["prof", "skills"] and sorted(set(f[2].get("skills", [])) - set(f[1].get("skills", []))) == ["intimidation"]
          and [l for l in f[2].get("prof", []) if l.startswith("Languages:")] == ["Languages: Common, Orc, Goblin"] and [l for l in f[1].get("prof", []) if l.startswith("Languages:")] == ["Languages: Common, Goblin"],
          (left.get(FIND), [l for l in f[2].get("prof", []) if l.startswith("Languages:")], [l for l in f[1].get("prof", []) if l.startswith("Languages:")]))
    md = seen["Dwarf (Mountain)"]; title = lambda L: [x.split(". ")[0] for x in L]
    check("character: a Mountain Dwarf loses the Dwarven Toughness block, and Max HP goes from 32 to 28 (1 for each level). The other dwarf blocks and the sense stay",
          "Dwarven Toughness" in title(md[0]["blocks"]) and "Dwarven Toughness" not in title(md[2]["blocks"]) and "Dwarven Resilience" in title(md[2]["blocks"]) and (md[0]["hp"], md[2]["hp"], md[1]["hp"]) == ("32", "28", "28")
          and md[2]["senses"] == ["Darkvision 60 ft."], (md[0]["hp"], md[2]["hp"], md[2]["senses"]))
    ap = seen["Aasimar (Protector)"]
    check("character: an Aasimar (Protector) loses the Celestial Revelation block and its Limited Features row, and keeps Radiant Soul",
          "Celestial Revelation" in title(ap[0]["blocks"]) and "Celestial Revelation" not in title(ap[2]["blocks"]) and "Radiant Soul" in title(ap[2]["blocks"])
          and any(r.startswith("Celestial Revelation") for r in ap[0]["rows"]) and not any(r.startswith("Celestial Revelation") for r in ap[2]["rows"]) and ap[2]["rows"] == ap[1]["rows"], (ap[0]["rows"], ap[2]["rows"]))
    # a block that the player changed is the player's own, and a second pass changes nothing
    own = json.loads(keep["Dwarf (Mountain)"]); blk = next(x for x in own["features"].split("\n\n") if x.startswith("Dwarven Toughness. "))
    own["features"] = own["features"].replace(blk, blk + " My table doubles this.")
    await np.evaluate(CLEAR); mine = await np.evaluate(LOAD, json.dumps(own))
    check("character: a Dwarven Toughness block that the player changed stays, and Max HP stays with it (the sheet reads the block's title)",
          any(x.endswith("My table doubles this.") for x in mine["blocks"]) and mine["hp"] == "32", (mine["hp"], [x[-40:] for x in mine["blocks"] if x.startswith("Dwarven")]))
    twice = await np.evaluate("""(d) => { const a = JSON.parse(d); healCharacterText(a); const once = JSON.stringify(a), n = healRaceTraits(a);
        const c = JSON.parse(d); c.race = "Zz No Such Race"; const before = JSON.stringify(c.features); healCharacterText(c);
        return { rev: a.textRev, again: n, same: JSON.stringify(a) === once, other: JSON.stringify(c.features) === before }; }""", keep["Dwarf (Mountain)"])
    check(f"character: the repair sets revision {REV}, a second pass changes nothing, and a character whose race the table does not name keeps each block", twice == {"rev": REV, "again": 0, "same": True, "other": True}, twice)
    await b.close()

# ---- update: an older copy updates itself ---------------------------------------------------------------------------------
RACES_JS = """() => { const norm = r => JSON.stringify(Object.keys(r).filter(k => k.charAt(0) !== "_").sort().map(k => [k, r[k]])), raw = DATA._meta.raw || {};
    return { code: TEXT_REV, rev: DATA._meta.textRev, carrier: "bookRaces" in DATA, main: DATA.races.filter(r => !r._hb).map(r => [r.name, norm(r)]),
        lists: Object.fromEntries(Object.keys(raw).filter(b => (raw[b].races || []).length).map(b => [b, raw[b].races.map(r => [r.name, norm(r)])])),
        hp: $("hpmax").value, race: $("race").value, name: $("charname").value, titles: _splitBlocks($("features").value).map(b => b.split(". ")[0]),
        crev: charTextRev, saved: JSON.parse(csGet(KEY) || "{}").textRev, disabled: (DATA._meta.disabled || []).slice() }; }"""
async def t_update(pw, new, old):
    work = OUT / "races-update"; work.mkdir(exist_ok=True); (work / "old.html").write_text(old, encoding="utf-8")
    D, P = blob(new), blob(old)
    b = await pw.chromium.launch(headless=True)
    try:
        want_page = await tf.boot(await b.new_context(), (ROOT / "index.html").as_uri()); want = await want_page.evaluate(RACES_JS)
        async def run(tag, prep):
            upd = work / f"updated-{tag}.html"
            await tf.press_update(b, work / "old.html", upd, build=(ROOT / "index.html").read_bytes(), prep=prep)
            made = blob(upd.read_text(encoding="utf-8"))
            page = await tf.boot(await b.new_context(user_agent=tf.UA), upd.as_uri())
            return made, await page.evaluate(RACES_JS), page
        async def dwarf(pg):   # a Mountain Dwarf from the old copy's own builder
            await pg.evaluate(tc.JS_OLDNEW, ["Fighter", 4, "Champion", "Dwarf (Mountain)", "", {}])
            await pg.evaluate("""() => { const e = $("charname"); e.value = "Old Dwarf"; e.dispatchEvent(new Event("input", {bubbles: true})); flushSave(); }""")
            await pg.wait_for_timeout(1200); await pg.evaluate("flushSave()")
        made, r, page = await run("plain", dwarf)
        stale = sum(1 for d in made["_meta"]["raw"].values() for x in d.get("races", []) if x["name"] == "Dwarf (Mountain)" and any(t["name"] == "Dwarven Toughness" for t in x["traits"]))
        top = next(x for x in made["races"] if x["name"] == "Dwarf (Mountain)")
        check("update (control): the merge of 2.184.0 takes the corrected main races and carries the per-book lists along as a key it does not know. It leaves its own per-book lists and its revision as they were",
              made["_meta"].get("textRev") == PREV_REV and stale >= 1 and "bookRaces" in made and not any(t["name"] == "Dwarven Toughness" for t in top["traits"]), (made["_meta"].get("textRev"), stale, "bookRaces" in made))
        check(f"update: the new file opens at revision {REV} with no carrier, and its main races and its {len(r['lists'])} per-book lists are the ones of this build",
              r["code"] == REV and r["rev"] == REV and r["carrier"] is False and r["main"] == want["main"] and r["lists"] == want["lists"] and len(r["lists"]) == 21 and not page.errs,
              (r["rev"], r["carrier"], [a[0] for a, w in zip(r["main"], want["main"], strict=False) if a != w][:6], [bk for bk in want["lists"] if r["lists"].get(bk) != want["lists"][bk]][:6], page.errs))
        check("update: the Mountain Dwarf of the old copy opens with no Dwarven Toughness block and Max HP 28, and the repair is saved",
              r["name"] == "Old Dwarf" and r["race"] == "Dwarf (Mountain)" and "Dwarven Toughness" not in r["titles"] and "Dwarven Resilience" in r["titles"] and r["hp"] == "28" and r["crev"] == REV and r["saved"] == REV, (r["name"], r["hp"], r["titles"][:12], r["crev"], r["saved"]))
        # a copy whose owner changed the book choice: the main list must follow THAT choice, not the build's
        books = P["_meta"]["books"]; off = set(P["_meta"].get("disabled") or [])
        owners = collections.defaultdict(list)
        for bk in books:
            for x in (P["_meta"]["raw"].get(bk) or {}).get("races", []): owners[x["name"]].append(bk)
        flip = next(((n, bks) for n, bks in owners.items() if len(bks) > 1 and bks[-1] not in off and any(q in off for q in bks[:-1])), None)
        if flip is None: flip = next(((n, bks) for n, bks in owners.items() if len([q for q in bks if q not in off]) > 1), None)
        assert flip, "no race that two shown books print"
        name, bks = flip; on = [q for q in bks if q not in off]; drop = on[-1]   # hide the book that wins for this race
        async def hide(pg):
            await pg.evaluate("(bk) => toggleBook(bk, false)", drop); await pg.wait_for_timeout(800); await pg.evaluate("flushSave()")
        _, r2, page2 = await run("choice", hide)
        m2 = dict(D["_meta"], disabled=sorted(set(D["_meta"].get("disabled") or []) | {drop})); rule = rebuilt(dict(D, _meta=m2))
        norm = lambda x: json.dumps(sorted([k, v] for k, v in bare(x).items()), ensure_ascii=False, separators=(",", ":"))
        got = dict(r2["main"]); whole = lambda x: not (x.get("subraceOf") and not x.get("psrc"))   # the page adds the parent's fields to a subrace with no parent-book key (the four Wayfinder's Guide warforged)
        bad = [n for n, (_bk, x) in rule.items() if whole(x) and got.get(n) != norm(x)]
        moved = [n for n, (bk, _x) in rule.items() if bk != rebuilt(D).get(n, (None,))[0]]
        gone = set(rebuilt(D)) - set(rule)   # the races that no shown book prints when the book is hidden
        check(f"update: a copy that hides {drop} keeps that choice. Each main race that a shown book prints is the entry of the last shown book ({len(moved)} races then come from another book: {name} from {rule.get(name, ('no book',))[0]}), and a race that only the hidden book prints goes out of the main list ({len(gone)} races, 2.218.0; its per-book list stays)",
              drop in r2["disabled"] and r2["rev"] == REV and r2["carrier"] is False and r2["lists"] == want["lists"] and gone and set(dict(want["main"])) - set(got) == gone and not set(got) - set(dict(want["main"])) and not bad and len(moved) >= 5 and name in moved and not page2.errs,
              (r2["disabled"][-3:], bad[:6], len(moved), page2.errs))
    finally:
        await b.close(); shutil.rmtree(work, ignore_errors=True)

# ---- stored: a library in the browser's storage -----------------------------------------------------------------------------
async def t_stored(pw, new, old):
    P, D = blob(old), blob(new)
    lean = {k: v for k, v in P.items() if k != "monsters"}; lean["_meta"] = {k: v for k, v in P["_meta"].items() if k != "raw"}
    mine = {"name": "Zz Player's Own Race", "ability": [{"str": 1}], "size": "Medium", "speed": 30, "traits": [{"name": "Own Trait", "text": "Mine."}], "prof": {}, "resist": [], "darkvision": 0, "spells": [], "flavor": []}
    lean["races"] = lean["races"] + [mine]
    held = ["Player's Handbook (2014)", "Eberron: Rising from the Last War", "Volo's Guide to Monsters"]
    raw = {bk: {"races": P["_meta"]["raw"][bk]["races"]} for bk in held}
    payload = json.dumps(lean, ensure_ascii=False, separators=(",", ":")); server = None
    with socket.socket() as k:
        k.settimeout(0.5); up = k.connect_ex(("127.0.0.1", PORT)) == 0
    if not up:
        server = await asyncio.create_subprocess_exec(sys.executable, str(ROOT / "tests" / "serve.py"), "--root", str(ROOT), "--port", str(PORT)); await asyncio.sleep(1.5)
    try:
        b = await pw.chromium.launch(headless=True); ctx = await b.new_context(service_workers="block")
        page = await ctx.new_page(); await page.goto(f"http://127.0.0.1:{PORT}/version.json")
        fit = await page.evaluate("([p, r]) => { try { localStorage.setItem('dnd-sheet-sources', p); localStorage.setItem('dnd-sheet-sources-raw', r); return true; } catch (e) { return String(e.name); } }", [payload, json.dumps(raw)])
        if fit is not True:
            print(f"SKIP stored: the old library ({len(payload):,} chars) does not fit this browser's storage ({fit})"); await b.close(); return
        page = await tf.boot(ctx, f"http://127.0.0.1:{PORT}/?web")
        s = await page.evaluate("""() => { const norm = r => JSON.stringify(Object.keys(r).filter(k => k.charAt(0) !== "_").sort().map(k => [k, r[k]]));
            const st = JSON.parse(localStorage.getItem('dnd-sheet-sources') || 'null'), sr = JSON.parse(localStorage.getItem('dnd-sheet-sources-raw') || 'null') || {}, raw = DATA._meta.raw || {};
            const tough = L => (L || []).filter(r => r.name === "Dwarf (Mountain)" && r.traits.some(t => t.name === "Dwarven Toughness")).length;
            return { rev: DATA._meta.textRev, carrier: "bookRaces" in DATA, main: DATA.races.filter(r => !r._hb).map(r => [r.name, norm(r)]), rawBooks: Object.keys(raw).sort(),
                     lists: Object.fromEntries(Object.keys(raw).map(b => [b, (raw[b].races || []).map(r => [r.name, norm(r)])])),
                     st: st && [st._meta.textRev, "bookRaces" in st, tough(st.races), st.races.some(r => r.name === "Zz Player's Own Race")], sr: Object.keys(sr).map(b => tough(sr[b].races)) }; }""")
        norm = lambda r: json.dumps(sorted([k, v] for k, v in bare(r).items()), ensure_ascii=False, separators=(",", ":"))
        clean = await tf.boot(await b.new_context(), (ROOT / "index.html").as_uri())   # this build with no stored library
        want = dict((await clean.evaluate(RACES_JS))["main"]); got = dict(s["main"])
        bad = [n for n in want if n not in BREW and got.get(n) != want[n]]
        check("stored: the races of the Griffon's Saddlebag books (2.192.0) are not in a stored library of 2.184.0, because the stored library wins at boot and holds no brew book (a known limit)",
              set(want) - set(got) == BREW, sorted(set(want) - set(got)))
        lists_ok = all([x[1] for x in s["lists"][bk]] == [norm(r) for r in D["_meta"]["raw"][bk]["races"]] for bk in held)
        check("stored: a library of 2.184.0 in the browser's storage opens with the main races of this build and with the race lists of this build in the three per-book copies it holds. The player's own race stays",
              s["rev"] == REV and s["carrier"] is False and not bad and len(want) == 133 and len(got) == 131 and "Zz Player's Own Race" in got and s["rawBooks"] == sorted(held) and lists_ok and not page.errs, (s["rev"], bad[:6], len(got), s["rawBooks"], lists_ok, page.errs))
        tough = lambda L: sum(1 for r in L if r["name"] == "Dwarf (Mountain)" and any(t["name"] == "Dwarven Toughness" for t in r["traits"]))
        check("stored: the corrected library is written back with no carrier, so this runs once (control: the stored library gave the Mountain Dwarf Dwarven Toughness in the main list and in the Player's Handbook copy)",
              s["st"] == [REV, False, 0, True] and s["sr"] == [0, 0, 0] and tough(lean["races"]) == 1 and tough(raw["Player's Handbook (2014)"]["races"]) == 1, (s["st"], s["sr"]))
        await b.close()
    finally:
        if server: server.terminate()

# ---- lineage: the language rule of the newer race format, the monster entries, an empty language picker (2.187.0) --------
def lineage_names(raw):
    """{(name, book code)} from races.json: each 2014 race with a lineage string, and each named subrace of such a race
    (under the name the merge gives it). The rule of the test is the key in the source data, not a list of names."""
    bd = baker(); lin = {(r["name"], r["source"]) for r in raw["race"] if isinstance(r.get("lineage"), str) and not bd.is_2024(r)}
    out = set(lin)
    for s in raw.get("subrace", []):
        par = (s.get("raceName"), s.get("raceSource") or "PHB")
        if s.get("name") and par in lin and not bd.is_2024(s): out.add((bd.subrace_name(par[0], s["name"]), s.get("source") or par[1]))
    return out

# a level 1 character from the builder, with one language for the race's first picker ("" = the picker stays empty). It runs on 2.186.1 too
JS_LANGNEW = r"""([cls, race, lang, bg]) => { characterCreated = false; charClasses = []; preparedByInst = [{}]; spellEntriesByInst = [defaultSpellEntries()]; genSpells = {}; wizSpells = {};
  optFeats = []; charBgChoices = null; charRaceChoices = null; charCustomBg = null; charLangDue = null; asiChoices = [];
  $("features").value = ""; $("proficiencies").value = ""; $("classlevel").value = ""; $("race").value = ""; $("background").value = ""; $("wiz-race").value = ""; $("wiz-bg").value = "";
  openWizard(); wizStep = 2; renderWizStep(); wizClasses.length = 0; addClassToBuild(cls); wizClasses[0].level = 1; syncBuildToSheet(); renderBuilder();
  $("wiz-race").value = race; wizStep = 0; renderWizStep();
  const picks = [...document.querySelectorAll("#wiz-race-choices .rc-lang[data-pick]")]; if(lang && picks[0]) setPick(picks[0], lang);
  if(bg){ wizStep = 5; renderWizStep(); $("wiz-bg").value = bg; $("wiz-bg").dispatchEvent(new Event("change", {bubbles:true})); }
  createCharacter(); $("toolmodal").classList.remove("open"); toolPickMatches = []; compute();
  return {data: JSON.stringify(collect()), picks: picks.length}; }"""
JS_RACELIST = """() => { openWizard(); const names = [...document.querySelectorAll("#wiz-race-list .wiz-rce")].map(b => b.dataset.race), act = document.querySelector("#wiz-race-list .wiz-rce.active");
  $("wizard").classList.remove("open"); return {names, active: act ? act.dataset.race : ""}; }"""
JS_BANNERPICK = """(lang) => { $("decisions-flag").click(); const s = document.querySelector("#wiz-race-choices .rc-lang[data-pick]"), at = {open: $("wizard").classList.contains("open"), step: wizStep, shown: !document.querySelector('.wiz-step[data-step="0"]').hidden, picker: !!s};
  if(s) setPick(s, lang); createCharacter(); compute(); return at; }"""
async def t_lineage(pw, new, old):
    if not (ET / "data" / "races.json").is_file(): print("SKIP lineage: no 5etools data at", ET); return
    bd = baker(); raw = bd.load("races.json"); D = blob(new); oldlin = tf.old_html(PREV_LIN); PL = blob(oldlin)
    codes = book_codes(D); by_code = {c: bk for bk, c in codes.items()}; rule = rebuilt(D)
    lists = {bk: {r["name"]: r for r in d.get("races") or []} for bk, d in D["_meta"]["raw"].items()}
    was = {bk: {r["name"]: r for r in d.get("races") or []} for bk, d in PL["_meta"]["raw"].items()}
    main = {r["name"]: r for r in D["races"]}; human = main["Human"]; langs, n = human["prof"]["languages"], human["langChoose"]
    src_h = next(r for r in raw["race"] if r["name"] == "Human" and r["source"] == "PHB")["languageProficiencies"]
    code = (ET / "js" / "render.js").read_text(encoding="utf-8") if (ET / "js" / "render.js").is_file() else None
    check("lineage: 5etools' code gives a lineage race the language list that its data gives the human (Common and one standard language)",
          canon(src_h) == canon([{"common": True, "anyStandard": 1}]) and n == 1 and len(langs) == 2 and (code is None or 'race.languageProficiencies = race.languageProficiencies || [{"common": true, "anyStandard": 1}]' in code), (src_h, langs, n))
    exp = lineage_names(raw); inb = [(nm, by_code[c]) for nm, c in sorted(exp) if c in by_code and lists.get(by_code[c])]
    gives = lambda r: r is not None and (r.get("prof") or {}).get("languages") == langs and r.get("langChoose") == n and isinstance(r.get("lineage"), str)
    bad = [x for x in inb if not gives(lists[x[1]].get(x[0]))]
    marked = {(nm, bk) for bk, L in lists.items() for nm, r in L.items() if r.get("lineage") is not None}
    top = sorted(nm for nm in main if main[nm].get("lineage") is not None); want_top = sorted(nm for nm, bk in inb if rule.get(nm, (None,))[0] == bk)
    check(f"lineage: races.json marks {len(exp)} races and subraces with a lineage. The build holds {len(inb)} of them in {len({bk for _, bk in inb})} per-book lists, and each gives the languages of the human and carries the mark. No other entry carries it. {len(top)} are main races",
          len(exp) >= 50 and len(inb) >= 45 and not bad and marked == set(inb) and top == want_top and len(top) >= 40 and all(gives(main[nm]) for nm in top), (bad[:6], sorted(marked ^ set(inb))[:6]))
    none = [x for x in inb if (was[x[1]].get(x[0]) or {}).get("langChoose") or ((was[x[1]].get(x[0]) or {}).get("prof") or {}).get("languages") or "lineage" in (was[x[1]].get(x[0]) or {})]
    check(f"control: 2.186.1 gave none of the {len(inb)} a language", not none and all(x[0] in was[x[1]] for x in inb), none[:6])
    npc = {(r["name"], r["source"]) for r in raw["race"] if "NPC Race" in (r.get("traitTags") or []) and not bd.is_2024(r)}
    want_npc = {(nm, by_code.get(c)) for nm, c in npc}; got_npc = {(nm, bk) for bk, L in lists.items() for nm, r in L.items() if "npc" in r}
    top_npc = sorted(nm for nm in main if "npc" in main[nm]); want_top_npc = sorted(nm for nm, bk in want_npc if rule.get(nm, (None,))[0] == bk)
    check(f"lineage: races.json gives {len(npc)} entries the trait tag \"NPC Race\", all in one book. Each is marked in that book's list of the build, and no other entry is. {len(top_npc)} of them are main races ({', '.join(top_npc)}): a later book prints a player race for each other name",
          len(npc) == 16 and len({c for _, c in npc}) == 1 and got_npc == want_npc and top_npc == want_top_npc and len(top_npc) == 8 and all(main[nm]["npc"] is True for nm in top_npc), (sorted(got_npc ^ want_npc)[:6], top_npc))
    check("control: no race of 2.186.1 has that mark", not any("npc" in r for L in was.values() for r in L.values()) and not any("npc" in r for r in PL["races"]))
    (OUT / f"races-{PREV_LIN}.html").write_text(oldlin, encoding="utf-8")
    b = await pw.chromium.launch(headless=True, args=["--mute-audio"])
    try:
        op = await tc.boot(b, OUT / f"races-{PREV_LIN}.html"); np = await tc.boot(b, ROOT / "index.html")
        # the race picker
        ol, nl = await op.evaluate(JS_RACELIST), await np.evaluate(JS_RACELIST)
        check(f"lineage: the race picker shows {len(nl['names'])} races and none of the {len(top_npc)} monster entries (control: 2.186.1 shows {len(ol['names'])}, with each of them)",
              len(nl["names"]) == len(main) - len(top_npc) == 125 and not set(nl["names"]) & set(top_npc) and len(ol["names"]) == 130 and set(top_npc) <= set(ol["names"]), (len(nl["names"]), len(ol["names"])))
        await np.evaluate(JS_LANGNEW, ["Barbarian", "Skeleton", "", ""]); sk = await np.evaluate(JS_RACELIST)
        check("lineage: a character that is a skeleton still has its race in the picker, and no other monster entry", "Skeleton" in sk["names"] and sk["active"] == "Skeleton" and set(sk["names"]) & set(top_npc) == {"Skeleton"} and len(sk["names"]) == 126, (sk["active"], len(sk["names"])))
        # the builder
        async def make(page, *args):
            r = await page.evaluate(JS_LANGNEW, list(args)); s = await page.evaluate(tc.JS_SHEET); s["picks"] = r["picks"]; s["data"] = r["data"]; return s
        t1 = await make(np, "Barbarian", "Tabaxi", "Elvish", "")
        check("lineage: a tabaxi from the builder has one language picker. With Elvish picked, the Languages line is Common, Elvish and the banner has nothing", t1["picks"] == 1 and t1["lang"] == "Common, Elvish" and t1["due"] is None and t1["flag"] == "", (t1["picks"], t1["lang"], t1["due"], t1["flag"]))
        t2 = await make(np, "Barbarian", "Tabaxi", "", "")
        check("lineage: with the picker left empty, the line is Common and the banner shows the pick (Tabaxi: 1 language to choose) and opens the Race step",
              t2["lang"] == "Common" and t2["due"] == {"race": 1, "bg": 0, "dup": 0} and "Tabaxi: 1 language to choose" in t2["flag"] and t2["step"] == 0, (t2["lang"], t2["due"], t2["flag"], t2["step"]))
        at = await np.evaluate(JS_BANNERPICK, "Giant"); t3 = await np.evaluate(tc.JS_SHEET)
        check("lineage: a click on the banner opens the builder on the Race step with the picker. With Giant picked there, the line is Common, Giant and the banner is gone",
              at == {"open": True, "step": 0, "shown": True, "picker": True} and t3["lang"] == "Common, Giant" and t3["due"] is None and t3["flag"] == "", (at, t3["lang"], t3["due"], t3["flag"]))
        h1 = await make(np, "Barbarian", "Human", "", ""); h2 = await make(np, "Barbarian", "Human", "Dwarvish", "Sage"); oh = await make(op, "Barbarian", "Human", "", ""); ot = await make(op, "Barbarian", "Tabaxi", "", "")
        check("lineage: an empty language picker of an older race is in the banner too (Human: 1 language to choose), and so are the two empty pickers of a background (Sage: 2 languages to choose, the Background step)",
              h1["due"] == {"race": 1, "bg": 0, "dup": 0} and "Human: 1 language to choose" in h1["flag"] and h2["lang"] == "Common, Dwarvish" and h2["due"] == {"race": 0, "bg": 2, "dup": 0} and "Sage: 2 languages to choose" in h2["flag"] and h2["step"] == 5, (h1["due"], h1["flag"], h2["due"], h2["flag"], h2["step"]))
        check("control: the builder of 2.186.1 says nothing about the human's empty picker, and gives a tabaxi no picker and no Languages line",
              oh["picks"] == 1 and oh["lang"] == "Common" and oh["due"] is None and oh["flag"] == "" and ot["picks"] == 0 and ot["lang"] == "" and ot["flag"] == "", (oh["picks"], oh["flag"], ot["picks"], ot["lang"]))
        # a character of 2.186.1, opened here
        load = lambda d: np.evaluate(tc.JS_OLDLOAD, d)
        m1 = await load(ot["data"]); kept = await np.evaluate("() => JSON.stringify(collect())")
        check("lineage: the tabaxi of 2.186.1 opens with Common on the Languages line, the open pick in the banner (the Race step) and a notice. The character is at grant revision 5",
              m1["lang"] == "Common" and m1["due"] == {"race": 1, "bg": 0} and "Tabaxi: 1 language to choose" in m1["flag"] and m1["step"] == 0 and m1["rev"] == 5 and "Common added to the languages (Tabaxi)" in m1["status"] and "1 language pick to make for the race" in m1["status"],
              (m1["lang"], m1["due"], m1["flag"], m1["rev"], m1["status"]))
        m2 = await load(kept)
        check("lineage: the repair runs one time: the saved character opens again with one Common and one open pick", m2["lang"] == "Common" and m2["due"] == {"race": 1, "bg": 0} and m2["rev"] == 5, (m2["lang"], m2["due"]))
        typed = json.loads(ot["data"]); typed["proficiencies"] = (typed["proficiencies"] + "\nLanguages: Elvish").strip()
        m3 = await load(json.dumps(typed)); rc = await np.evaluate("() => charRaceChoices && charRaceChoices.languages")
        check("lineage: a tabaxi whose player wrote Elvish on the line gets Common and no banner: the language is the answer to the race's rule, and the builder shows it as the pick",
              m3["lang"] == "Common, Elvish" and m3["due"] is None and m3["flag"] == "" and rc == ["Elvish"], (m3["lang"], m3["due"], m3["flag"], rc))
        oe = await make(op, "Barbarian", "Elf (High)", "Dwarvish", ""); m4 = await load(oe["data"])
        paper = json.loads(ot["data"]); paper["created"] = False; m5 = await load(json.dumps(paper))
        check("lineage: a character of an older race keeps its line as it is, and so does a sheet of a tabaxi that the builder did not make",
              m4["lang"] == oe["lang"] and "Dwarvish" in m4["lang"] and m4["due"] is None and m4["rev"] == 5 and m5["lang"] == "" and m5["due"] is None, (oe["lang"], m4["lang"], m4["due"], m5["lang"], m5["due"]))
        check("lineage: no page error in the two builds", not op.errs and not np.errs, (op.errs[:2], np.errs[:2]))
        # a 2.186.1 copy runs its own Update
        work = OUT / "races-lineage"; work.mkdir(exist_ok=True); (work / "old.html").write_text(oldlin, encoding="utf-8")
        async def tabaxi(pg):
            await pg.evaluate(JS_LANGNEW, ["Barbarian", "Tabaxi", "", ""])
            await pg.evaluate("""() => { const e = $("charname"); e.value = "Old Tabaxi"; e.dispatchEvent(new Event("input", {bubbles: true})); flushSave(); }""")
            await pg.wait_for_timeout(1200); await pg.evaluate("flushSave()")
        upd = work / "updated.html"
        await tf.press_update(b, work / "old.html", upd, build=(ROOT / "index.html").read_bytes(), prep=tabaxi)
        made = blob(upd.read_text(encoding="utf-8")); mp = by_code["MPMM"]
        stale = next(r for r in made["_meta"]["raw"][mp]["races"] if r["name"] == "Tabaxi"); fresh = next(r for r in made["races"] if r["name"] == "Tabaxi")
        check("update (control): the merge of 2.186.1 takes the new main races and carries the per-book lists along. Its own per-book lists and its revision stay as they were (the tabaxi of its Monsters of the Multiverse list has no language)",
              made["_meta"].get("textRev") == REV - 1 and not (stale.get("prof") or {}).get("languages") and gives(fresh) and "bookRaces" in made, (made["_meta"].get("textRev"), stale.get("prof"), fresh.get("prof")))
        want_page = await tf.boot(await b.new_context(), (ROOT / "index.html").as_uri()); want = await want_page.evaluate(RACES_JS)
        page = await tf.boot(await b.new_context(user_agent=tf.UA), upd.as_uri()); r = await page.evaluate(RACES_JS); s = await page.evaluate(tc.JS_SHEET)
        check(f"update: the new file opens at revision {REV} with no carrier, and its main races and its {len(r['lists'])} per-book lists are the ones of this build",
              r["code"] == REV and r["rev"] == REV and r["carrier"] is False and r["main"] == want["main"] and r["lists"] == want["lists"] and len(r["lists"]) == 21 and not page.errs,
              (r["rev"], r["carrier"], [a[0] for a, w in zip(r["main"], want["main"], strict=False) if a != w][:6], [bk for bk in want["lists"] if r["lists"].get(bk) != want["lists"][bk]][:6], page.errs))
        check("update: the tabaxi of the old copy opens with Common and the open pick in the banner",
              r["name"] == "Old Tabaxi" and r["race"] == "Tabaxi" and s["lang"] == "Common" and s["due"] == {"race": 1, "bg": 0} and "Tabaxi: 1 language to choose" in s["flag"] and s["rev"] == 5, (r["name"], s["lang"], s["due"], s["flag"], s["rev"]))
        shutil.rmtree(work, ignore_errors=True)
    finally:
        await b.close()

# ---- tools: the tool pick of a race -----------------------------------------------------------------------------------
def tool_slots(tp):
    """one entry for each tool pick that a toolProficiencies value of races.json leaves to the player:
    "any", "artisan", "instrument", or the sorted names of a list"""
    out = []
    for blk in tp or []:
        for k, v in blk.items():
            if k == "any": out += ["any"] * v
            elif k == "anyArtisansTool": out += ["artisan"] * v
            elif k == "anyMusicalInstrument": out += ["instrument"] * v
            elif k == "choose": out += [sorted(x.lower() for x in v["from"])] * v.get("count", 1)
    return out

# one class entry and a race in an empty builder. It runs on 2.187.0 too
JS_TSTART = r"""([race, cls, lvl, sub]) => { characterCreated = false; charClasses = []; charRaceChoices = null; charBgChoices = null; charCustomBg = null; charLangDue = null; asiChoices = []; optFeats = [];
  $("features").value = ""; $("proficiencies").value = ""; $("classlevel").value = ""; $("race").value = ""; $("background").value = ""; genProf = []; genFeatures = []; $("toolmodal").classList.remove("open"); toolPickMatches = [];
  openWizard(); $("wiz-race").value = race; $("wiz-race").dataset.src = ""; renderRaceList(); raceHint(); $("wiz-bg").value = "";
  wizStep = 2; renderWizStep(); wizClasses.length = 0; addClassToBuild(cls); wizClasses[0].level = lvl; if(sub) wizClasses[0].sub = sub; syncBuildToSheet(); renderBuilder(); }"""
JS_TSTATE = r"""() => ({lines: $("proficiencies").value.split("\n").filter(l => /^Tools:/.test(l)), modal: $("toolmodal").classList.contains("open"), saved: (charRaceChoices || {}).tools || null,
  rc: [...document.querySelectorAll("#wiz-race-choices .rc-tool")].map(s => ({v: s.value, opts: [...s.options].filter(o => o.value).map(o => o.value), off: [...s.options].filter(o => o.disabled).map(o => o.value)})),
  cls: [...document.querySelectorAll("#wiz-pending .wiz-pend-tool")].map(s => [...s.options].filter(o => o.disabled).map(o => o.value)),
  pend: [...document.querySelectorAll("#wiz-pending .wiz-pend-row:not(.wiz-made-row) .lbl2")].map(e => e.textContent.trim())})"""
JS_TPICK = r"""([i, v]) => { const s = document.querySelectorAll("#wiz-race-choices .rc-tool")[i]; if(!s) return false; s.value = v; s.dispatchEvent(new Event("change", {bubbles:true})); return s.value === v; }"""
JS_TDIALOG = r"""(v) => { const s = document.querySelector("#tool-list .tool-pick"); if(!s || !$("toolmodal").classList.contains("open")) return false; s.value = v; applyToolChoices(); return true; }"""
JS_TSLOTS = r"""() => DATA.races.map(r => [r.name, raceToolSlots(r).map(s => s.m.any ? "any" : ((!s.m.names.length && s.m.kinds.length === 1) ? s.m.kinds[0] : s.m.names.map(n => n.toLowerCase()).sort()))])"""
async def t_tools(pw, new, old):
    if not (ET / "js" / "render.js").is_file(): print("SKIP tools: no 5etools mirror at", ET); return
    D = blob(new); codes = book_codes(D); rule = rebuilt(D); oldtool = tf.old_html(PREV_TOOL); (OUT / f"races-{PREV_TOOL}.html").write_text(oldtool, encoding="utf-8")
    b = await pw.chromium.launch(headless=True, args=["--mute-audio"])
    try:
        got, errs = await oracle_races(b); theirs = {(r["name"], r["source"]): r for r in got if r.get("edition") != "one"}
        op = await tc.boot(b, OUT / f"races-{PREV_TOOL}.html"); np = await tc.boot(b, ROOT / "index.html")
        mine = dict(await np.evaluate(JS_TSLOTS)); known = {nm: theirs[(nm, codes.get(bk))] for nm, (bk, _) in rule.items() if (nm, codes.get(bk)) in theirs}
        want = {nm: tool_slots(o.get("toolProficiencies")) for nm, o in known.items()}; bad = sorted(nm for nm in known if mine.get(nm) != want[nm]); pick = sorted(nm for nm in known if want[nm])
        kinds = sorted({json.dumps(s) if isinstance(s, list) else s for nm in pick for s in want[nm]})
        check(f"tools: 5etools' merged list holds {len(known)} of the {len(rule)} main races of the build. For each, the Race step has the tool pickers that its toolProficiencies give: {len(pick)} races have a pick ({', '.join(pick)})",
              not errs and len(known) >= 100 and not bad and len(pick) >= 8 and "any" in kinds and "artisan" in kinds and any(k.startswith("[") for k in kinds), (errs, bad[:6], [(nm, mine.get(nm), want[nm]) for nm in bad[:3]], kinds))
        extra = sorted(nm for nm, s in mine.items() if s and nm not in known)
        check(f"tools: each other race of the build with a tool pick is from a file that is not in 5etools' race list ({', '.join(extra) or 'none'})", all(rule[nm][0] not in codes or (nm, codes[rule[nm][0]]) not in theirs for nm in extra), extra)
        check("control: 2.187.0 has no tool picker on the Race step", await op.evaluate("() => typeof raceToolSlots") == "undefined")
        # a pick on the Race step
        dwarf = want["Dwarf (Hill)"][0]; await np.evaluate(JS_TSTART, ["Dwarf (Hill)", "Fighter", 1, ""]); s0 = await np.evaluate(JS_TSTATE)
        await op.evaluate(JS_TSTART, ["Dwarf (Hill)", "Fighter", 1, ""]); o0 = await op.evaluate(JS_TSTATE)
        check("tools: a hill dwarf has one picker on the Race step with the three tools of the source (control: 2.187.0 has none)",
              len(s0["rc"]) == 1 and sorted(x.lower() for x in s0["rc"][0]["opts"]) == dwarf and len(dwarf) == 3 and s0["rc"][0]["v"] == "" and o0["rc"] == [], (s0["rc"], dwarf, o0["rc"]))
        await np.evaluate(JS_TPICK, [0, "Brewer's Supplies"]); await np.evaluate("() => createCharacter()"); s1 = await np.evaluate(JS_TSTATE)
        check("tools: with Brewer's Supplies picked, the sheet has the Tools line of the race with that tool, the pick is saved, and the dialog stays closed",
              s1["lines"] == ["Tools: Brewer's Supplies (Dwarf (Hill))"] and s1["saved"] == ["Brewer's Supplies"] and s1["modal"] is False, s1)
        await np.evaluate("() => openWizard()"); s2 = await np.evaluate(JS_TSTATE); await np.evaluate("() => createCharacter()"); s3 = await np.evaluate(JS_TSTATE)
        await np.evaluate("() => openWizard()"); await np.evaluate(JS_TPICK, [0, "Mason's Tools"]); await np.evaluate("() => createCharacter()"); s4 = await np.evaluate(JS_TSTATE)
        check("tools: Edit Character shows the pick, a second save keeps one line, and another pick replaces the line",
              s2["rc"][0]["v"] == "Brewer's Supplies" and s3["lines"] == s1["lines"] and s3["modal"] is False and s4["lines"] == ["Tools: Mason's Tools (Dwarf (Hill))"] and s4["modal"] is False, (s2["rc"][0]["v"], s3["lines"], s4["lines"]))
        # a pick in the dialog after the build
        await np.evaluate(JS_TSTART, ["Dwarf (Hill)", "Fighter", 1, ""]); await np.evaluate("() => createCharacter()"); d0 = await np.evaluate(JS_TSTATE)
        await np.evaluate(JS_TDIALOG, "Mason's Tools"); d1 = await np.evaluate(JS_TSTATE); await np.evaluate("() => openWizard()"); d2 = await np.evaluate(JS_TSTATE)
        await np.evaluate("() => createCharacter()"); d3 = await np.evaluate(JS_TSTATE)
        check("tools: with the picker left empty, the dialog after the build asks. Edit Character then shows that pick on the Race step, and the save keeps one line and opens no dialog",
              d0["modal"] is True and len(d0["lines"]) == 1 and "choose 1" in d0["lines"][0] and d1["lines"] == ["Tools: Mason's Tools (Dwarf (Hill))"] and d2["rc"][0]["v"] == "Mason's Tools"
              and d3["lines"] == d1["lines"] and d3["modal"] is False and d3["saved"] == ["Mason's Tools"], (d0, d1["lines"], d2["rc"][0]["v"], d3["lines"], d3["modal"]))
        # the fault of the older builds, and a character that carries its copies
        await op.evaluate("() => createCharacter()"); await op.evaluate(JS_TDIALOG, "Smith's Tools"); await op.evaluate("() => openWizard()"); await op.evaluate("() => createCharacter()"); o1 = await op.evaluate(JS_TSTATE)
        await op.evaluate(JS_TDIALOG, "Smith's Tools"); o2 = await op.evaluate(JS_TSTATE)
        check("control: in 2.187.0 an Edit after the pick adds the words of the grant again and opens the dialog again, and the second pick leaves two copies of the line",
              o1["modal"] is True and len(o1["lines"]) == 2 and o2["lines"] == ["Tools: Smith's Tools (Dwarf (Hill))"] * 2, (o1, o2["lines"]))
        d = await op.evaluate(r"""() => { const p = $("proficiencies"); p.value += "\nTools: Dice Set"; return JSON.stringify(collect()); }""")
        await np.evaluate("(d) => { applyAll(JSON.parse(d)); compute(); openWizard(); }", d); c0 = await np.evaluate(JS_TSTATE); await np.evaluate("() => createCharacter()"); c1 = await np.evaluate(JS_TSTATE)
        check("tools: that character, opened here: Edit Character shows Smith's Tools on the Race step, and the save leaves one line of the race. The player's own Tools line stays",
              c0["rc"][0]["v"] == "Smith's Tools" and len(c0["lines"]) == 3 and sorted(c1["lines"]) == ["Tools: Dice Set", "Tools: Smith's Tools (Dwarf (Hill))"] and c1["modal"] is False, (c0["rc"][0]["v"], c0["lines"], c1["lines"], c1["modal"]))
        # the kinds of grant
        tools = sorted(await np.evaluate("() => DATA.tools.concat(TOOL_VEHICLES)")); art = sorted(await np.evaluate("() => toolKindNames('artisan')")); bad = []
        for race, kind, v in (("Warforged", "any", "Navigator's Tools"), ("Human (Mark of Making)", "artisan", "Tinker's Tools")):
            await np.evaluate(JS_TSTART, [race, "Fighter", 1, ""]); a = await np.evaluate(JS_TSTATE); await np.evaluate(JS_TPICK, [0, v]); await np.evaluate("() => createCharacter()"); z = await np.evaluate(JS_TSTATE)
            if not (want[race] == [kind] and len(a["rc"]) == 1 and sorted(a["rc"][0]["opts"]) == (tools if kind == "any" else art) and z["lines"] == [f"Tools: {v} ({race})"] and z["modal"] is False): bad.append((race, a["rc"], z))
        check(f"tools: a warforged picks from each tool of the data and the two kinds of vehicle ({len(tools)}), a human with the Mark of Making from the artisan's tools ({len(art)}), and each pick is the Tools line of the race",
              not bad and len(tools) > len(art) >= 15, bad[:1])
        # the pick and the other pickers of the builder
        await np.evaluate(JS_TSTART, ["Dwarf (Hill)", "Artificer", 3, "Battle Smith"]); await np.evaluate("() => { wizStep = 0; renderWizStep(); }"); await np.evaluate(JS_TPICK, [0, "Smith's Tools"])
        await np.evaluate("() => { wizStep = 2; renderWizStep(); }"); g = await np.evaluate(JS_TSTATE)
        check("tools: a tool picked for the race is greyed in the tool picker of the class, and a Battle Smith who has Smith's Tools from the race gets the question for another type of artisan's tools",
              g["cls"] and all("Smith's Tools" in off for off in g["cls"]) and any("another type of artisan's tools" in p for p in g["pend"]), (g["cls"], g["pend"]))
        await np.evaluate(r"""() => { const s = [...document.querySelectorAll("#wiz-pending .wiz-pend-tool")].find(x => !/fc:/.test(x.dataset.key || "")); s.value = "Mason's Tools"; s.dispatchEvent(new Event("change", {bubbles:true})); wizStep = 0; renderWizStep(); }""")
        g2 = await np.evaluate(JS_TSTATE)
        check("tools: a tool picked for the class is greyed in the picker of the race", g2["rc"] and "Mason's Tools" in g2["rc"][0]["off"] and g2["rc"][0]["v"] == "Smith's Tools", g2["rc"])
        # another race in an Edit
        await np.evaluate(JS_TSTART, ["Dwarf (Hill)", "Fighter", 1, ""]); await np.evaluate(JS_TPICK, [0, "Brewer's Supplies"]); await np.evaluate("() => createCharacter()")
        await np.evaluate(r"""() => { openWizard(); $("wiz-race").value = "Elf (High)"; $("wiz-race").dataset.src = ""; renderRaceList(); raceHint(); createCharacter(); }"""); e = await np.evaluate(JS_TSTATE)
        check("tools: an Edit that makes the dwarf a high elf takes the Tools line of the dwarf off the sheet and keeps no pick", want["Elf (High)"] == [] and e["lines"] == [] and e["saved"] == [] and e["modal"] is False, e)
        check("tools: no page error in the two builds", np.errs == [] and op.errs == [], (np.errs, op.errs))
    finally:
        await b.close()

TESTS = {"merge": t_merge, "books": t_books, "shipped": t_shipped, "table": t_table, "character": t_character, "update": t_update, "stored": t_stored, "lineage": t_lineage, "tools": t_tools}
async def main():
    names = sys.argv[1:] or list(TESTS)
    new = (ROOT / "index.html").read_text(encoding="utf-8"); old = tf.old_html(PREV)
    (OUT / f"races-{PREV}.html").write_text(old, encoding="utf-8")
    async with async_playwright() as pw:
        for n in names:
            print(f"--- {n}")
            try: await TESTS[n](pw, new, old)
            except Exception as e:   # noqa: BLE001  a part that raises is one failed check, and the other parts still run
                import traceback
                traceback.print_exc(limit=4); check(f"{n}: ran to completion", False, repr(e)[:300])
    print("\nFAILED:" if fails else "\nALL PASS", fails if fails else "")
    sys.exit(1 if fails else 0)
if __name__ == "__main__": asyncio.run(main())
