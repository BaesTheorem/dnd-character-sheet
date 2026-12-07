"""Tag rendering tests: the plain text the sheet shows for a 5etools {@tag}.
Three judges, strongest first:
1. 5etools' own renderer (Renderer.stripTags), run in a sandboxed headless page with the network blocked.
   Needs a local 5etools mirror (FIVETOOLS_ROOT, default ~/My Drive/5etools); skipped when there is none.
2. Parity: build-data.py render_tags (Python) and index.html etTags (JavaScript) must agree on every tag.
3. A fixed list of tags with the expected text, which runs anywhere.
4. Entry types (2.182.0): every formula entry, list item and heading that ends in its own mark in the 2014 data,
   rendered by Python and by JavaScript, against 5etools' own renderer. The control is the baker of the last release
   before the fix, read from git.
5. Item tables (2.184.0): the text, granted spells, advantage lines, Armor Class bonuses and names of the baked items
   against the 2014 entries of the 5etools item files, for the main data, each per-book copy and the in-page loader.
   The control is the data and the loader of the last release before the correction, read from git.
6. Upcast (2.192.1): the dice of each baked spell at each slot level against 5etools' scaling prompt for the spell's
   2014 entry, and a rule that stops at a slot level (Hail of Thorns, to a maximum of 6d10). The control is 2.192.0.
Needs `pip install playwright` and `playwright install chromium`.
Usage: python3 tests/test_tags.py [items]"""
import asyncio, collections, difflib, glob, importlib.util, json, os, re, subprocess, sys
from pathlib import Path
from playwright.async_api import async_playwright

from brewlib import no_brew  # the brew books of 2.192.0: no 5etools entry judges them (tests/test_brew.py does)

ROOT = Path(__file__).resolve().parents[1]
ET = Path(os.path.expanduser(os.environ.get("FIVETOOLS_ROOT", "~/My Drive/5etools")))
_argv, sys.argv = sys.argv, ["build-data.py"]
_spec = importlib.util.spec_from_file_location("build_data", ROOT / "build-data.py")
bd = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(bd)
sys.argv = _argv
LEAF = re.compile(r"\{@(\w+)(?: ([^{}]*))?\}")

FIXED = {   # the tag -> what a reader must see
    "{@scaledamage 4d6|1-9|1d6}": "1d6",                      # Guiding Bolt: the dice ADDED per slot level, not the base
    "{@scaledamage 8d6|3-9|1d6}": "1d6",
    "{@scaledice 5d8|1-9|2d8}": "2d8",                        # Sleep
    "{@scaledice 2d6|1,3,5,7,9|1d6|psi|extra amount}": "extra amount",
    "{@damage 4d6}": "4d6", "{@dice 1d20+5|+5}": "+5", "{@damage 2d6;3d6}": "2d6/3d6",
    "{@quickref difficult terrain||3}": "difficult terrain", "{@quickref Cover||3||half cover}": "half cover",
    "{@quickref Vision and Light|PHB|2||heavily obscured}": "heavily obscured",
    "{@book tool|phb|5|tools}": "tool", "{@adventure \"Diseases,\"|ToA|2}": "\"Diseases,\"",
    "{@classFeature Divine Sense|Paladin||1}": "Divine Sense", "{@classFeature Action Surge|Fighter|PHB|2|PHB|a surge}": "a surge",
    "{@subclassFeature Arcane Ward|Wizard|PHB|Abjuration|PHB|2|PHB|ward}": "ward", "{@subclass Alchemist|Artificer|TCE|TCE}": "Alchemist",
    "{@deity Azuth|Forgotten Realms|SCAG}": "Azuth", "{@card Fool|Deck of Many Things|DMG}": "Fool",
    "{@item longsword|phb|a sword}": "a sword", "{@item longsword|phb}": "longsword", "{@spell fireball}": "fireball",
    "{@creature goblin||goblins}": "goblins", "{@condition blinded}": "blinded", "{@filter Warlock Spells|spells|level=1;2|class=Warlock}": "Warlock Spells",
    "{@chance 50}": "50 percent", "{@chance 10|10 percent chance}": "10 percent chance",
    "{@hit 5}": "+5", "{@hit -1}": "-1", "{@hit +3}": "+3", "{@d20 8}": "+8", "{@dc 15}": "DC 15",
    "{@atk mw}": "Melee Weapon Attack:", "{@atk rs}": "Ranged Spell Attack:", "{@atk mw,rw}": "Melee or Ranged Weapon Attack:", "{@atk ms,rs}": "Melee or Ranged Spell Attack:",
    "{@recharge 5}": "(Recharge 5-6)", "{@recharge 6}": "(Recharge 6)", "{@recharge}": "(Recharge 6)",
    "{@h}8 ({@damage 1d8 + 4}) piercing damage": "Hit: 8 (1d8 + 4) piercing damage",
    "{@hitYourSpellAttack} to hit": "your spell attack modifier to hit", "{@dcYourSpellSave}": "your spell save DC",
    "{@b {@dice 1d6}} extra": "1d6 extra", "{@note see {@spell wish}}": "see wish", "{@skill Stealth}": "Stealth", "{@sense darkvision}": "darkvision",
}
DELIBERATE = (   # where the sheet differs from 5etools on purpose: (tag names, how to bring 5etools' text to the sheet's form)
    ({"recharge"}, lambda s: s.replace("–6)", "-6)")),      # a plain hyphen, as in every stat block already baked
    ({"atk", "atkr"}, lambda s: " ".join(s.split())),            # 5etools prints "Melee  or Ranged" with two spaces
)

fails = []
def check(label, cond, extra=None):
    print(("PASS " if cond else "FAIL ") + label + ((" :: " + str(extra)[:600]) if (extra is not None and not cond) else ""))
    if not cond: fails.append(label)

def data_tags():
    seen = collections.Counter()
    for path in glob.glob(str(ET / "data" / "**" / "*.json"), recursive=True):
        if "/generated/" in path: continue
        try: txt = open(path, encoding="utf-8").read()
        except OSError: continue
        if "{@" not in txt: continue
        try: stack = [json.loads(txt)]
        except ValueError: continue
        while stack:
            x = stack.pop()
            if isinstance(x, str):
                if "{@" in x:
                    for m in LEAF.finditer(x): seen[m.group(0)] += 1
            elif isinstance(x, list): stack.extend(x)
            elif isinstance(x, dict): stack.extend(x.values())
    return seen

async def in_chunks(page, expr, items, size=5000):
    out = []
    for i in range(0, len(items), size): out.extend(await page.evaluate(expr, items[i:i + size]))
    return out

def dice_sum(expr):   # "4d6+1d6" / "2d8 + 1d6" -> {6: 5} / {8: 2, 6: 1}: enough to compare two dice expressions
    out = collections.Counter()
    for n, d in re.findall(r"(\d+)d(\d+)", expr): out[int(d)] += int(n)
    return dict(out)

PREV_UPCAST = "9c89968"   # 2.192.0, the last release that read no last slot level from a scaling rule (Hail of Thorns rolled 9d10)
UPCAST_ROWS = """(names) => { const out = {}; names.forEach(n => { const d = spellData(n), up = (DATA.spellUpcast || {})[n];
    if(!d || !d.dmg || !d.dmg.dice || d.dmg.scale || !up) return; const row = {};
    for(let L = d.level; L <= 9; L++) row[L] = L > up.at ? upcastAt(d.dmg.dice, up, L, d) : d.dmg.dice; out[n] = { base: d.dmg.dice, level: d.level, row }; }); return out; }"""
UPCAST_CAP = """() => { const text = {higher: "At Higher Levels. If you cast this spell using a spell slot of 2nd level or higher, the damage increases by 1d10 for each slot level above 1st (to a maximum of 6d10)."};
    return [upcastAt("1d10", {up: "1d10", at: 1, top: 6}, 9, {higher: ""}), upcastAt("1d10", {up: "1d10", at: 1}, 9, text), upcastAt("1d10", {up: "1d10", at: 1}, 4, text),
            upcastAt("8d6", {up: "1d6", at: 3}, 9, {higher: "the damage increases by 1d6 for each slot level above 3rd."})]; }"""

def prev_index(rev):   # a sync helper: git runs outside the event loop
    f = ROOT / "tmp" / "test-out" / f"tags-{rev}.html"
    if not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:index.html"], capture_output=True, check=True).stdout.decode("utf-8"), encoding="utf-8")
    return f

async def upcast_rows(browser, path, names):   # a build's dice at each slot level, and its answers for the capped cases
    page = await browser.new_page()
    await page.goto(path.as_uri(), wait_until="load", timeout=180000)
    await page.wait_for_function("typeof _initDone !== 'undefined' && _initDone === true", timeout=120000)
    rows = await page.evaluate(UPCAST_ROWS, names); cap = await page.evaluate(UPCAST_CAP)
    await page.close()
    return rows, cap

async def upcast_table(browser, oracle):
    """Every baked spell with a scaling tag: the sheet's dice at each slot level against 5etools' own scaling prompt for
    the spell's 2014 entry. Until 2.192.1 a 2024 reprint also counted as agreement, so the 2024 Hail of Thorns (no
    maximum) hid the 2014 rule (to a maximum of 6d10). The control is 2.192.0, which must fail for that spell alone."""
    src = collections.defaultdict(list)
    for path in sorted(glob.glob(str(ET / "data" / "spells" / "spells-*.json"))):
        for sp in json.load(open(path, encoding="utf-8")).get("spell", []):
            if bd.is_2024(sp): continue
            m = re.search(r"(?:\b(\w+) )?\{@scaledamage ([^{}]*)\}", json.dumps(sp.get("entriesHigherLevel") or ""))
            if m and m.group(1) != "to": src[sp["name"]].append(m.group(2))   # "increases TO" spells are fixed tiers: judged in test_textfix.py
    mine, cap = await upcast_rows(browser, ROOT / "index.html", sorted(src))
    was, cap_was = await upcast_rows(browser, prev_index(PREV_UPCAST), sorted(src))
    bodies = sorted({b for bs in src.values() for b in bs})
    opts = dict(zip(bodies, await oracle.evaluate("(bs) => bs.map(b => Renderer.parseScaleDice('@scaledamage', b).prompt.options)", bodies), strict=True))
    def wrong_of(rows):
        wrong = []
        for name, m in rows.items():
            ok = False
            for body in src[name]:   # a reprint can tag the rule differently: any 2014 source that agrees is enough
                o = {int(k): v for k, v in opts[body].items()}; base = body.split("|")[0]
                if dice_sum(base) != dice_sum(m["base"]): continue   # this tag scales another of the spell's damage lines
                def extra(lvl, o=o): ks = [k for k in o if k <= lvl]; return o[max(ks)] if ks else ""
                if all(dice_sum(m["row"][str(lvl)]) == dice_sum(m["base"] + "+" + extra(lvl)) for lvl in range(max(m["level"], min(o)), 10)): ok = True; break
            if not ok and any(dice_sum(b.split("|")[0]) == dice_sum(m["base"]) for b in src[name]): wrong.append((name, m["row"], src[name]))
        return wrong
    wrong, wrong_was = wrong_of(mine), wrong_of(was)
    check(f"rolled upcast damage matches the 2014 entry of 5etools at every slot level ({len(mine)} spells)", not wrong and len(mine) > 60, wrong[:4])
    check("upcast dice stop at the last slot level of the rule, read from the table or from the text (to a maximum of 6d10), and only there", cap == ["6d10", "6d10", "4d10", "14d6"], cap)
    check("control: 2.192.0 fails both upcast checks, for Hail of Thorns alone (9d10 from a 9th-level slot)",
          [w[0] for w in wrong_was] == ["Hail of Thorns"] and cap_was == ["9d10", "9d10", "4d10", "14d6"], ([w[0] for w in wrong_was], cap_was))

async def spell_tables(browser):
    """2014 rules only: every baked spell's damage, upcast entry and attack-roll flag against its 2014 source entry."""
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    m = re.search(r'<script[^>]*id="source-data"[^>]*>', html)
    assert m, "no #source-data block"
    D = json.loads(html[m.end():html.index("</script>", m.end())])
    src = collections.defaultdict(list)
    for path in sorted(glob.glob(str(ET / "data" / "spells" / "spells-*.json"))):
        for sp in json.load(open(path, encoding="utf-8")).get("spell", []):
            if not bd.is_2024(sp): src[sp["name"]].append(sp)
    chosen = {}
    for bsp in D["spells"]:   # the baked spell's own source entry: the 2014 one whose text it carries
        c = src.get(bsp["name"], [])
        same = [x for x in c if bd.entries_to_text(x.get("entries", [])) == bsp["text"]]
        if same or len(c) == 1: chosen[bsp["name"]] = (same or c)[0]
    names = sorted(chosen)
    check(f"every baked spell is found in a 2014 source ({len(names)} of {len(D['spells'])})", len(names) == len(D["spells"]), [x["name"] for x in D["spells"] if x["name"] not in chosen][:6])
    page = await browser.new_page()
    await page.goto((ROOT / "index.html").as_uri(), wait_until="load", timeout=180000)
    await page.wait_for_function("typeof etSpellDmg === 'function'", timeout=120000)
    js = dict(zip(names, await page.evaluate("(sps) => sps.map(sp => ({ dmg: etSpellDmg(sp), up: etSpellUpcastOf(sp), atk: !!sp.spellAttack }))", [chosen[n] for n in names]), strict=True))
    await page.close()
    drift = [(n, js[n]["dmg"], bd.spell_dmg(chosen[n])) for n in names if js[n]["dmg"] != bd.spell_dmg(chosen[n])] + [(n, js[n]["up"], bd.spell_upcast(chosen[n])) for n in names if js[n]["up"] != bd.spell_upcast(chosen[n])]
    check("spell damage and upcast extractors: Python and JavaScript agree on every 2014 spell", not drift, drift[:4])
    top = {x["name"]: x for x in D["spells"]}
    def lag(old, new):   # the loader drops a cantrip tier that has no dice (Green-Flame Blade at level 1): the baked value keeps it
        return bool(old and new and old.get("scale") and new.get("scale") and all(old["scale"].get(k) == v for k, v in new["scale"].items()))
    bad = [(n, top[n].get("dmg"), js[n]["dmg"]) for n in names if top[n].get("dmg") != js[n]["dmg"] and not lag(top[n].get("dmg"), js[n]["dmg"])]
    check("baked spell damage is the 2014 value for every spell", not bad, bad[:5])
    up = {n: js[n]["up"] for n in names if js[n]["up"]}
    check("baked upcast table is exactly the 2014 one", D["spellUpcast"] == up, (sorted(set(D["spellUpcast"]) ^ set(up))[:8], [(n, D["spellUpcast"][n], up[n]) for n in up if n in D["spellUpcast"] and D["spellUpcast"][n] != up[n]][:4]))
    # The attack-roll list is keyed by name and is the ONLY place a spell's flag lives, so it must also cover the spells
    # that only a per-book copy holds (a book that starts disabled). 2.171.1 judged the main list alone and removed one.
    book = {}
    for d in (D["_meta"].get("raw") or {}).values():
        for bsp in d.get("spells", []):
            if bsp["name"] not in top: book.setdefault(bsp["name"], bsp)
    own = {}
    for n, bsp in book.items():
        c = src.get(n, []); same = [x for x in c if bd.entries_to_text(x.get("entries", [])) == bsp["text"]]
        if same or len(c) == 1: own[n] = (same or c)[0]
    check(f"every spell that only a per-book copy holds is found in a 2014 source ({len(own)} of {len(book)})", len(own) == len(book), sorted(set(book) - set(own))[:6])
    atk = sorted([n for n in names if js[n]["atk"]] + [n for n, e in own.items() if e.get("spellAttack")])
    check("baked attack-roll list is exactly the 2014 one, for the spells of every copy the build holds", sorted(D["attackSpells"]) == atk, sorted(set(D["attackSpells"]) ^ set(atk))[:8])
    gone = (D["_meta"].get("dropped2024") or {})
    kept = {"attackSpells": set(atk), "spellUpcast": set(up)}
    wrong = [(k, n) for k in kept for n in gone.get(k, []) if n in kept[k]]
    check("the removal lists name nothing that the 2014 tables keep", not wrong, wrong[:6])

# ---- entry types -----------------------------------------------------------------------------------------------------
# 5etools has entry types that are a line of their own: a formula ("abilityDc": "Spell save DC = 8 + your proficiency
# bonus + your Charisma modifier") and a list item with a name ("item": "Forbiddance. The vampire can't enter a
# residence without an invitation…"). Until 2.182.0 the sheet's renderer wrote the name alone for a formula and for an
# item with one paragraph. A heading that ends in its own mark ("Who Turned Out the Lights?") takes no period.
PREV_BAKER = "9c82296"   # 2.181.0, the last release with the old entry renderer
NAME_END = '.,!?;:"'
NOT_TEXT = ("table", "image", "gallery")           # the sheet shows no table and no picture inside a text
CHROME = ("inset", "insetReadaloud", "quote")      # 5etools adds its own text here: a collapse control, a page number, quotation marks
def entry_nodes():
    """each such entry of the 2014 part of the 5etools data, one time"""
    def wanted(x):
        t = x.get("type")
        if t in ("abilityDc", "abilityAttackMod", "abilityGeneric"): return True
        if t in ("item", "itemSub", "itemSpell") and (x.get("entry") or x.get("entries")) and isinstance(x.get("name"), str): return True
        return t == "entries" and isinstance(x.get("name"), str) and x["name"][-1:] in tuple(NAME_END) and bool(x.get("entries"))
    seen = {}
    for path in sorted(glob.glob(str(ET / "data" / "**" / "*.json"), recursive=True)):
        if "/generated/" in path: continue
        try: d = json.load(open(path, encoding="utf-8"))
        except (OSError, ValueError): continue
        stack = [(d, False)]
        while stack:
            x, old = stack.pop()
            if isinstance(x, list): stack.extend((v, old) for v in x)
            elif isinstance(x, dict):
                old = old or bd.is_2024(x)
                if not old and wanted(x): seen.setdefault(json.dumps(x, sort_keys=True, ensure_ascii=False), x)
                stack.extend((v, old) for v in x.values())
    return list(seen.values())

def holds(n, types):
    if isinstance(n, list): return any(holds(v, types) for v in n)
    if isinstance(n, dict): return n.get("type") in types or any(holds(v, types) for v in n.values())
    return False

# 5etools writes HTML. Its text is compared with no white space (a list is <ul><li> there and "• " lines here), and
# with the sheet's plain hyphen in "(Recharge 5-6)" (see DELIBERATE).
squash = lambda s: re.sub(r"\s+", "", s.replace("• ", "").replace("–", "-"))
ORACLE_ENTRY = """(ns) => ns.map(n => { try {
    const plain = x => typeof x === "string" ? Renderer.stripTags(x) : Array.isArray(x) ? x.map(plain)
        : (x && typeof x === "object") ? Object.fromEntries(Object.entries(x).map(([k, v]) => [k, (k === "type" || k === "style" || k === "attributes") ? v : plain(v)])) : x;
    const st = [""]; Renderer.get().recursiveRender(plain(n), st, {depth: 2, styleHint: "classic"}, {styleHint: "classic"});
    const d = document.createElement("div"); d.innerHTML = st.join(""); return d.textContent; } catch (e) { return "\\u0000" + e.message; } })"""

async def entry_types(browser, oracle):
    nodes = entry_nodes(); kinds = collections.Counter(n["type"] for n in nodes)
    py = [bd.entries_to_text(n) for n in nodes]
    page = await browser.new_page()
    await page.goto((ROOT / "index.html").as_uri(), wait_until="load", timeout=180000)
    await page.wait_for_function("typeof etText === 'function'", timeout=120000)
    js = await in_chunks(page, "(ns) => ns.map(n => etText(n))", nodes, 2000)
    await page.close()
    diff = [(n.get("name"), p[:100], j[:100]) for n, p, j in zip(nodes, py, js) if p != j]
    check(f"entry types: Python and JavaScript write the same text for all {len(nodes)} formula entries, list items and marked headings of the 2014 data", len(nodes) > 5000 and not diff, diff[:3])
    ref = await in_chunks(oracle, ORACLE_ENTRY, nodes, 1000)
    errs = sum(1 for r in ref if r.startswith("\u0000"))
    judged = [(n, p, r) for n, p, r in zip(nodes, py, ref) if not r.startswith("\u0000") and not holds(n, NOT_TEXT + CHROME) and p != bd.render_tags(n.get("name") or "")]   # a list item with no text of its own is its bare name here
    wrong = [(n["type"], n.get("name"), squash(p)[-70:], squash(r)[-70:]) for n, p, r in judged if squash(p) != squash(r)]
    forms = sum(1 for n, p, r in judged if n["type"].startswith("ability"))
    check(f"entry types: the text matches 5etools' own renderer on {len(judged)} entries ({forms} formulas; {errs} more that the renderer could not draw without the site)",
          len(judged) > 0.95 * len(nodes) and forms >= 20 and errs < 0.01 * len(nodes) and not wrong, (len(judged), errs, wrong[:4]))
    src = subprocess.run(["git", "-C", str(ROOT), "show", f"{PREV_BAKER}:build-data.py"], capture_output=True, check=True).stdout.decode("utf-8")
    tmp = ROOT / "tmp" / "test-out"; tmp.mkdir(parents=True, exist_ok=True); (tmp / "build_data_prev.py").write_text(src, encoding="utf-8")
    argv, sys.argv = sys.argv, ["build-data.py"]
    try:
        spec = importlib.util.spec_from_file_location("build_data_prev", tmp / "build_data_prev.py"); old = importlib.util.module_from_spec(spec); spec.loader.exec_module(old)
    finally:
        sys.argv = argv; (tmp / "build_data_prev.py").unlink()
    was = sum(1 for n, p, r in judged if squash(old.entries_to_text(n)) != squash(r))
    check(f"control: the renderer of 2.181.0 differs from 5etools on {was} of these entries", was > 5000, was)

# ---- item tables -----------------------------------------------------------------------------------------------------
# 2014 rules only. Until 2.184.0 five item tables held values of the 2024 reprints: the text of 52 items (the Medallion
# of Thoughts read 5 charges, the 2014 rule is 3), the granted spells of 14, the advantage line of 8, the Armor Class
# bonus of the Scarab of Protection, and 22 keys of items that only the 2024 books have (or whose 2014 text gives the
# table nothing). item_judge() takes one copy of the data and names each value that does not come from a 2014 entry of
# the 5etools item files. The control is the data of the last release before the correction.
PREV_ITEMS = "6369c23"   # 2.183.0
ITEM_TABLES = ("itemText", "itemAdvText", "itemSpells", "acItems", "magicWeapons")
def blob_of(html):
    m = re.search(r'<script[^>]*id="source-data"[^>]*>', html)
    return json.loads(html[m.end():html.index("</script>", m.end())])
_items = None
def item_source():   # ({name: [entries]}, {lowercase name: [entries]}) of the item files
    global _items
    if _items is None:
        by, lc = collections.defaultdict(list), collections.defaultdict(list)
        for fn, key in (("items-base.json", "baseitem"), ("items.json", "item")):
            for it in json.load(open(ET / "data" / fn, encoding="utf-8")).get(key, []):
                if it.get("name"): by[it["name"]].append(it); lc[it["name"].lower()].append(it)
        _items = (by, lc)
    return _items
def item_one(fn, it):   # what one baker function writes for one source entry
    bd.SRC_TAG = it.get("source"); return fn({"baseitem": []}, {"item": [it]}).get(it["name"])
def _int(v):
    try: return int(str(v).replace("+", "").strip())
    except Exception: return None
# Which edition is a text from? Two measures, because the tables also hold 2014 text that an older renderer wrote: it
# dropped the heading of an inner block ("Regaining Charges.") and a word of some tags ("save 13", "a 20 chance").
# 1. the likeness of the whole text to each entry, with and without the inner headings (Staff of Striking needs the second form);
# 2. how many of its sentences an entry holds word for word (Wind Fan has none in either edition, so measure 1 decides it).
_nz = lambda s: re.sub(r"[^a-z0-9]+", "", str(s or "").lower())
def _bare(e):
    if isinstance(e, list): return [_bare(x) for x in e]
    if isinstance(e, dict): return {k: _bare(v) for k, v in e.items() if not (k == "name" and e.get("type") in ("entries", "section", "inset"))}
    return e
_forms_cache = {}
def _forms(it):
    if id(it) not in _forms_cache: _forms_cache[id(it)] = (bd.entries_to_text(it.get("entries", [])), bd.entries_to_text(_bare(it.get("entries", []))))
    return _forms_cache[id(it)]
def _like(t, cands, forms=_forms):
    return max((difflib.SequenceMatcher(None, _nz(t)[:900], _nz(f)[:900], autojunk=False).ratio() for c in cands for f in forms(c)), default=0)
def _held(t, cands):
    ss = [x for x in (_nz(p) for p in re.split(r"(?<=[.!?:])\s+|\n+", str(t or ""))) if len(x) >= 20]
    return max((sum(1 for s in ss if s in _nz(_forms(c)[0])) for c in cands), default=0)
def text_is_2024(t, c14, c24): return _like(t, c24) > _like(t, c14) or _held(t, c24) > _held(t, c14)
def item_judge(D):
    """{table: {name: reason}}. `stray` = an item of the 2024 books only. For a name that both editions print, the value
    must come from a 2014 entry."""
    by, lc = item_source(); out = collections.defaultdict(dict)
    e14 = lambda n, src=by: [x for x in src.get(n, []) if not bd.is_2024(x)]
    e24 = lambda n, src=by: [x for x in src.get(n, []) if bd.is_2024(x)]
    named = lambda tab, key: [e.get(key) for e in (D.get(tab) or []) if isinstance(e, dict)]
    names = {t: list(D.get(t) or {}) for t in ("itemText", "itemAdvText", "itemSpells", "packs")}
    names.update({t: list(D.get(t) or []) for t in ("attuneItems", "magicItems", "itemNames", "containers")})
    names.update({"acItems": named("acItems", "n"), "spellBonusItems": named("spellBonusItems", "n"), "armor": named("armor", "name"), "weapons": named("weapons", "name")})
    for tab, ns in names.items():
        for n in ns:
            if e24(n) and not e14(n): out[tab][n] = "stray"
    for k in (D.get("magicWeapons") or {}):
        if e24(k, lc) and not e14(k, lc): out["magicWeapons"][k] = "stray"
    twin = lambda tab, n: n not in out[tab] and e24(n)
    for n, t in (D.get("itemText") or {}).items():
        if twin("itemText", n) and t not in [_forms(x)[0][:1600] for x in e14(n)] and text_is_2024(t, e14(n), e24(n)): out["itemText"][n] = "2024 text"
    for n, v in (D.get("itemAdvText") or {}).items():
        if not twin("itemAdvText", n): continue
        v14 = [x for x in (item_one(bd.build_item_adv_text, i) for i in e14(n)) if x]; v24 = [x for x in (item_one(bd.build_item_adv_text, i) for i in e24(n)) if x]
        one = lambda s: (s,)
        if v not in v14 and (not v14 or _like(v, v24, one) >= _like(v, v14, one)): out["itemAdvText"][n] = "2024 text"
    for n, v in (D.get("itemSpells") or {}).items():
        if twin("itemSpells", n) and v not in [item_one(bd.build_item_spells, i) for i in e14(n)]: out["itemSpells"][n] = "not the 2014 list"
    for e in (D.get("acItems") or []):
        n = e.get("n")
        if n != "Shield" and twin("acItems", n) and e.get("b") not in [_int(i.get("bonusAc")) for i in e14(n)]: out["acItems"][n] = "not the 2014 bonus"
    for e in (D.get("spellBonusItems") or []):
        n = e.get("n")
        if twin("spellBonusItems", n) and (e.get("atk") or 0, e.get("dc") or 0) not in [(_int(i.get("bonusSpellAttack")) or 0, _int(i.get("bonusSpellSaveDc")) or 0) for i in e14(n)]: out["spellBonusItems"][n] = "not the 2014 bonus"
    for e in (D.get("weapons") or []):
        n = e.get("name")
        if twin("weapons", n) and (e.get("dmg"), e.get("versatile") or "", sorted(e.get("props") or [])) not in [(i.get("dmg1", ""), i.get("dmg2", ""), sorted(bd.WPROP.get(p, p) for p in (i.get("property") or []))) for i in e14(n)]: out["weapons"][n] = "not the 2014 values"
    for e in (D.get("armor") or []):
        n = e.get("name"); body = lambda i: (i.get("type") or "").split("|")[0]
        if twin("armor", n) and (e.get("ac"), e.get("type")) not in [((i.get("ac") or 0) + ((_int(i.get("bonusAc")) or 0) if body(i) in ("LA", "MA", "HA") and i.get("rarity") not in (None, "none") else 0), body(i)) for i in e14(n)]: out["armor"][n] = "not the 2014 values"
    def pack(i): bd.SRC_TAG = i.get("source"); return bd.build_packs({"item": [i]}).get(i["name"])
    for n, v in (D.get("packs") or {}).items():
        if twin("packs", n) and v not in [pack(i) for i in e14(n)]: out["packs"][n] = "not the 2014 contents"
    return {t: v for t, v in out.items() if v}

LOADER_JS = """async () => { const base = "http://mirror.test"; await fetchBookCatalog(base); const b = await fetch5etoolsBook(base, "DMG"), o = {};
    ["acItems", "spellBonusItems", "itemText", "itemAdvText", "itemSpells", "magicWeapons", "attuneItems", "magicItems", "itemNames", "armor", "weapons", "packs", "containers"].forEach(k => { o[k] = b[k]; });
    return o; }"""
ROWS_JS = """(pairs) => { const row = (n, t) => { if(!t) return null; const r = limitedFromText(n, t); if(!r) return null; const dc = itemFixedDC(t);
        return {label: dc != null ? `${r.name} (save DC ${dc})` : r.name, max: String(r.max), rec: r.rec}; };
    const same = [], other = {relabel: 0, gone: 0, equal: 0};
    for(const n in pairs){ const a = row(n, pairs[n][0]), b = row(n, pairs[n][1]);
        if(a && b && a.label === b.label && (a.max !== b.max || a.rec !== b.rec)) same.push([n, a.max, b.max]);
        else if(a && !b) other.gone++; else if(a && b && a.label !== b.label) other.relabel++; else if(a && b) other.equal++; }
    return {same, other, list: ITEM_USES_2014}; }"""
async def item_tables(browser):
    """2014 rules only: each item table against the 2014 entries of the 5etools item files."""
    D = no_brew(blob_of((ROOT / "index.html").read_text(encoding="utf-8")))   # a brew item can share a name with a 2024 item ("Bolt", a crossbow of Book 1)
    old_html = subprocess.run(["git", "-C", str(ROOT), "show", f"{PREV_ITEMS}:index.html"], capture_output=True, check=True).stdout.decode("utf-8")
    OLD = blob_of(old_html)
    now, was = item_judge(D), item_judge(OLD)
    sizes = ", ".join(f"{len(D.get(t) or [])} {label}" for t, label in (("itemText", "texts"), ("itemSpells", "spell lists"), ("itemAdvText", "advantage lines"), ("acItems", "Armor Class bonuses"), ("magicWeapons", "magic weapons")))
    check(f"item tables: no value comes from a 2024 entry ({sizes}, and the item names, weapons, armor and packs)", not now and len(D.get("itemText") or {}) > 1000, {t: list(v.items())[:4] for t, v in now.items()})
    counts = {t: len(v) for t, v in was.items()}
    check("control: 2.183.0 holds 73 texts, 14 spell lists, 8 advantage lines, 1 Armor Class bonus and 1 magic weapon that are not 2014",
          counts == {"itemText": 73, "itemSpells": 14, "itemAdvText": 8, "acItems": 1, "magicWeapons": 1}, counts)
    raws, raws_old = D["_meta"].get("raw") or {}, OLD["_meta"].get("raw") or {}
    bad = {bk: j for bk, d in raws.items() if (j := item_judge(d))}
    bad_old = {bk: j for bk, d in raws_old.items() if (j := item_judge(d))}
    check(f"item tables: the same holds for each of the {len(raws)} per-book copies", len(raws) >= 50 and not bad, list(bad.items())[:2])
    check(f"control: {len(bad_old)} per-book copies of 2.183.0 hold 4 Armor Class entries that are not 2014",
          len(bad_old) >= 45 and all(sorted(j) == ["acItems"] and len(j["acItems"]) == 4 for j in bad_old.values()), list(bad_old.items())[:1])
    by, lc = item_source()
    e14 = lambda n, src: [x for x in src.get(n, []) if not bd.is_2024(x)]
    tab = lambda X, t: ({e["n"]: e["b"] for e in X.get(t) or []} if t == "acItems" else (X.get(t) or {}))
    derive = {"itemText": lambda i: item_one(bd.build_item_text, i), "itemAdvText": lambda i: item_one(bd.build_item_adv_text, i),
              "itemSpells": lambda i: item_one(bd.build_item_spells, i), "acItems": lambda i: _int(i.get("bonusAc")), "magicWeapons": lambda i: None}
    gone = D["_meta"].get("dropped2024") or {}; other, wrong, lists, n_set, n_cut = [], [], [], 0, 0
    for t in ITEM_TABLES:
        a, b = tab(OLD, t), tab(D, t)
        changed = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
        if changed != sorted(was.get(t, {})): other.append((t, sorted(set(changed) ^ set(was.get(t, {})))[:6]))
        for k in changed:
            vals = [v for v in (derive[t](i) for i in e14(k, lc if t == "magicWeapons" else by)) if v]
            if (b.get(k) not in vals) if vals else (k in b): wrong.append((t, k))
            if k not in b and k not in (gone.get(t) or []): lists.append((t, k, "not named"))
            n_set += k in b; n_cut += k not in b
        lists += [(t, k, "kept") for k in (gone.get(t) or []) if k in b]
    check("item tables: the correction changed the values that the control names, and no other", not other, other)
    check(f"item tables: each of the {n_set} corrected values is the one the baker writes for the 2014 entry, and the {n_cut} keys with no 2014 value are gone", not wrong and n_set == 64 and n_cut == 33, (n_set, n_cut, wrong[:6]))
    check("item tables: the removal lists name each removed key and no key that a table keeps", not lists, lists[:6])

    tmp = ROOT / "tmp" / "test-out"; tmp.mkdir(parents=True, exist_ok=True); prev = tmp / f"tags-{PREV_ITEMS}.html"; prev.write_text(old_html, encoding="utf-8")
    async def loader(path):   # the build's own loader reads the Dungeon Master's Guide from the mirror
        ctx = await browser.new_context(); errs = []
        async def mirror(route):
            f = ET / "data" / route.request.url.split("/data/", 1)[-1].split("?")[0]
            if f.is_file(): await route.fulfill(path=str(f), content_type="application/json", headers={"Access-Control-Allow-Origin": "*"})
            else: await route.fulfill(status=404, body="", headers={"Access-Control-Allow-Origin": "*"})
        await ctx.route("http://mirror.test/**", mirror)
        page = await ctx.new_page(); page.on("pageerror", lambda e: errs.append(str(e)[:200]))
        await page.goto(path.as_uri(), wait_until="load", timeout=180000)
        await page.wait_for_function("typeof _initDone !== 'undefined' && _initDone === true", timeout=120000)
        return ctx, page, await page.evaluate(LOADER_JS), errs
    ctx, page, book, errs = await loader(ROOT / "index.html")
    j = item_judge(book)
    check(f"loader: the Dungeon Master's Guide as this build reads it from the mirror has no 2024 value ({len(book['itemText'])} texts, {len(book['acItems'])} Armor Class bonuses, {len(book['spellBonusItems'])} spell bonus items)",
          not j and not errs and len(book["itemText"]) > 100 and len(book["acItems"]) > 30 and len(book["spellBonusItems"]) > 30, (j, errs))
    key = lambda l: sorted((e["n"], e["b"]) for e in l)
    check("loader: its Armor Class list is the list the baker writes", key(book["acItems"]) == key(bd.build_ac_items()), sorted(set(key(book["acItems"])) ^ set(key(bd.build_ac_items())))[:6])
    pairs = {n: [OLD["itemText"][n], D["itemText"].get(n)] for n in was["itemText"]}
    rows = await page.evaluate(ROWS_JS, pairs)
    check(f"item uses: the list in the code names each corrected item whose Limited Features row keeps its label and changes its numbers (Medallion of Thoughts, 5 charges to 3). The page corrects the other rows by itself: {rows['other']['relabel']} get a new label, {rows['other']['gone']} go, {rows['other']['equal']} do not change",
          [x[0] for x in rows["same"]] == rows["list"] and ["Medallion of Thoughts", "5", "3"] in rows["same"], rows)
    await ctx.close()
    ctx, page, book_old, errs = await loader(prev)
    j = item_judge(book_old)
    check("control: the loader of 2.183.0 reads 4 Armor Class entries that are not 2014 from the same mirror", sorted(j) == ["acItems"] and len(j["acItems"]) == 4 and "Scarab of Protection" in j["acItems"], j)
    await ctx.close()

async def main():
    have_mirror = (ET / "js" / "render.js").is_file()
    if sys.argv[1:] == ["items"]:   # one part alone
        if not have_mirror: print("no 5etools mirror: skipped"); return
        async with async_playwright() as pw:
            b = await pw.chromium.launch(headless=True); await item_tables(b); await b.close()
        print("\nFAILED:" if fails else "\nALL PASS", fails if fails else ""); sys.exit(1 if fails else 0)
    seen = data_tags() if have_mirror else collections.Counter()
    tags = sorted(set(seen) | set(FIXED))
    print(f"tags under test: {len(tags)}" + (f" ({sum(seen.values())} uses in the 5etools data)" if have_mirror else " (no 5etools mirror: the fixed list only)"))
    py = {t: bd.render_tags(t) for t in tags}
    bad = {t: (py[t], want) for t, want in FIXED.items() if py[t] != want}
    check("Python: the fixed list renders as expected", not bad, bad)

    async with async_playwright() as pw:
        b = await pw.chromium.launch(headless=True)
        page = await b.new_page(); errs = []
        page.on("pageerror", lambda e: errs.append(str(e)[:200]))
        await page.goto((ROOT / "index.html").as_uri(), wait_until="load", timeout=180000)
        await page.wait_for_function("typeof etTags === 'function'", timeout=120000)
        js = dict(zip(tags, await in_chunks(page, "(ts) => ts.map(t => etTags(t))", tags), strict=True))
        bad = {t: (js[t], want) for t, want in FIXED.items() if js[t] != want}
        check("JavaScript: the fixed list renders as expected", not bad and not errs, (bad, errs))
        diff = [(t, py[t], js[t]) for t in tags if py[t] != js[t]]
        check(f"Python and JavaScript agree on all {len(tags)} tags", not diff, diff[:5])
        cases = [{"name": "A", "level": 5, "source": "T", "entriesHigherLevel": ["increases by {@scaledamage 6d6|5-7|1d6|psi} for each"]},
                 {"name": "B", "level": 2, "source": "T", "entriesHigherLevel": ["increases by {@scaledamage 1d8|2,4,6,8|1d8} for every two slot levels above 2nd."]},
                 {"name": "C", "level": 3, "source": "T", "entriesHigherLevel": ["using a spell slot of 5th or 6th level, the bonus increases to +2 and the extra damage increases to {@scaledamage 1d4|3-9|2d4}. When you use a spell slot of 7th level or higher, the extra damage increases to {@scaledamage 1d4|3-9|3d4}."]},
                 {"name": "D", "level": 1, "source": "T", "entriesHigherLevel": ["no dice here"]},
                 {"name": "E", "level": 1, "source": "T", "entriesHigherLevel": ["the damage increases by {@scaledamage 1d10|1-6|1d10} for each slot level above 1st (to a maximum of {@damage 6d10})."]}]
        want = {"A": {"up": "1d6", "at": 5, "top": 7}, "B": {"up": "1d8", "at": 2, "step": 2}, "C": {"at": 3, "tiers": [[5, "2d4"], [7, "3d4"]]}, "E": {"up": "1d10", "at": 1, "top": 6}}
        jsup = await page.evaluate("(sp) => etSpellUpcast({spell: sp}, 'T')", cases)
        pyup = {c["name"]: u for c in cases if (u := bd.spell_upcast(c))}
        check("upcast extractor: per level, per two levels, fixed tiers and a last slot level (2.192.1), the same in JavaScript and Python", jsup == want == pyup, (jsup, pyup))
        await page.close()

        if have_mirror:
            ctx = await b.new_context(); await ctx.route("**/*", lambda r: r.abort())   # the mirror's scripts get no network
            page = await ctx.new_page(); await page.set_content("<!doctype html><title>oracle</title>")
            await page.add_script_tag(content='globalThis.VetoolsConfig = {get: (group, key) => (group === "styleSwitcher" && key === "style") ? "classic" : null};')   # the site's setting for the 2014 wording
            for f in ("parser.js", "utils.js", "render.js"):
                await page.add_script_tag(content=(ET / "js" / f).read_text(encoding="utf-8"))
            ref = dict(zip(tags, await in_chunks(page, "(ts) => ts.map(t => { try { return Renderer.stripTags(t); } catch (e) { return '\\u0000' + e.message; } })", tags), strict=True))
            def expected(t):
                name = LEAF.match(t).group(1); s = ref[t]
                for names, fix in DELIBERATE:
                    if name in names: s = fix(s)
                return s
            wrong = collections.defaultdict(list)
            for t in tags:
                if "{@" in t[2:] and not LEAF.fullmatch(t): continue   # the fixed list has a few multi-tag strings: judged above
                if py[t] != expected(t): wrong[LEAF.match(t).group(1)].append((t, py[t], expected(t)))
            check(f"matches 5etools' own renderer on every tag in the data ({len(seen)} distinct, {len({LEAF.match(t).group(1) for t in seen})} kinds)",
                  not wrong, {k: v[:2] for k, v in list(wrong.items())[:6]})
            await upcast_table(b, page)
            await spell_tables(b)
            await item_tables(b)
            await entry_types(b, page)
            ctl = bd.render_tags("{@scaledamage 4d6|1-9|1d6}") == ref.get("{@scaledamage 4d6|1-9|1d6}") == "1d6"
            check("control: the oracle itself answers 1d6 for Guiding Bolt's tag", ctl, ref.get("{@scaledamage 4d6|1-9|1d6}"))
        await b.close()
    print("\nFAILED:" if fails else "\nALL PASS", fails if fails else "")
    sys.exit(1 if fails else 0)
asyncio.run(main())
