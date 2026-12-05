"""Class-choice tests (2.176.0): the builder asks for every choice that changes a subclass's spells, offers the
optional-feature lists (invocations, metamagic, maneuvers, arcane shots, runes), and groups languages the way the
2014 rules do.

The oracle is the 5eTools data itself (FIVETOOLS_DATA, default ~/My Drive/5etools/data):
  * a subclass whose `additionalSpells` holds several blocks grants ONE of them (The Genie's kind, Circle of the
    Land's land, Divine Soul's affinity, ...). SUBCLASS_SPELL_GROUPS in index.html must equal the table computed here.
  * `languages.json` gives the Standard and Exotic tables of the 2014 Player's Handbook, the secret languages, and the
    languages that only monsters speak. LANGUAGE_TYPES must equal them. A language picker has two lists (2.177.0):
    the Standard table, and "GM approval" for each other language a character can learn.
The "before" build is read from git (BASE, the release before the fix) and MUST fail the behavior checks.
Needs `pip install playwright` and `playwright install chromium`.
Usage: python3 tests/test_choices.py [registry] [genie] [groups] [optfeats] [languages] [migrate] [emit]
       `emit` prints the generated tables as the JS lines to paste into index.html."""
import asyncio
import glob
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tmp" / "test-out"; OUT.mkdir(parents=True, exist_ok=True)   # tmp/ is gitignored
BASE = "48cc1ca"   # 2.175.0, the last release before the builder asked for these choices
PREV = "7430d0a"   # 2.176.0, the control for the checks that 2.177.0 added
DATA_DIR = Path(os.environ.get("FIVETOOLS_DATA", Path.home() / "My Drive" / "5etools" / "data"))
SRC_2024 = {"XPHB", "XDMG", "XMM", "XSCREEN", "XSAC", "ABH", "FRAIF", "FRHOF", "NF", "LFL", "EFA"}

fails = []
def check(label, cond, extra=None):
    print(("PASS " if cond else "FAIL ") + label + ((" :: " + str(extra)[:700]) if (extra is not None and not cond) else ""))
    if not cond: fails.append(label)

def is_2024(x):
    return x.get("edition") == "one" or str(x.get("source", "")).upper() in SRC_2024 or str(x.get("classSource", "")).upper() in SRC_2024

# ---- oracle 1: subclass spell groups ---------------------------------------------------------------------------------
# What the choice is called on the sheet. The data has no name for it, so each label is the name of the table or
# feature that states the choice in the book; `feature` must exist in the data for that subclass (asserted below).
GROUP_LABELS = {
    "Warlock|The Genie":            {"label": "Genie Kind",                 "feature": "The Genie"},
    "Druid|Circle of the Land":     {"label": "Land",                       "feature": "Circle Spells"},
    "Sorcerer|Divine Soul":         {"label": "Divine Magic affinity",      "feature": "Divine Magic"},
    "Barbarian|Path of the Giant":  {"label": "Giant Power cantrip",        "feature": "Giant Power"},
    "Fighter|Arcane Archer":        {"label": "Arcane Archer Lore cantrip", "feature": "Arcane Archer Lore"},
    "Sorcerer|Lunar Sorcery":       None,   # one named block ("Full Moon"): the phase changes each long rest, nothing to pick at creation
    "Bard|College of Lore":         None,   # one named block, no alternatives
}

def spell_names():
    """lowercase → printed name, 2014 spells only"""
    out = {}
    for f in sorted(glob.glob(str(DATA_DIR / "spells" / "spells-*.json"))):
        for s in json.loads(Path(f).read_text(encoding="utf-8")).get("spell", []):
            if not is_2024(s): out.setdefault(s["name"].lower(), s["name"])
    return out

def _names(v, out):
    """concrete spell names inside an additionalSpells value (string, list or nested object); choose/all directives are skipped"""
    if isinstance(v, str): out.append(v)
    elif isinstance(v, list):
        for x in v: _names(x, out)
    elif isinstance(v, dict):
        for k, x in v.items():
            if k not in ("choose", "all"): _names(x, out)

def _clean(n): return re.sub(r"#c\b", "", n.split("|")[0]).strip().lower()

def expected_groups():
    """{"Class|Subclass": {label, level, groups:{option:[spell, …]}, also?}} from the class files"""
    canon = spell_names(); out = {}; problems = []
    for f in sorted(glob.glob(str(DATA_DIR / "class" / "class-*.json"))):
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        sub_lvl = {c["name"]: min((int(str(x).split("|")[-1]) if isinstance(x, str) else int(str(x.get("classFeature", "1")).split("|")[-1]))
                                  for x in c.get("classFeatures", []) if isinstance(x, dict) and x.get("gainSubclassFeature"))
                   for c in d.get("class", []) if not is_2024(c) and any(isinstance(x, dict) and x.get("gainSubclassFeature") for x in c.get("classFeatures", []))}
        feats = {(x.get("className"), x.get("subclassShortName"), x.get("name")) for x in d.get("subclassFeature", []) if not is_2024(x)}
        for sc in d.get("subclass", []):
            if is_2024(sc): continue
            blocks = sc.get("additionalSpells") or []
            key = f'{sc["className"]}|{sc["name"]}'
            # "the whole <Class> list is yours too" (Divine Soul): an expanded block made of all:level=N|class=X directives
            also = set()
            for b in blocks:
                for v in (b.get("expanded") or {}).values():
                    for x in (v if isinstance(v, list) else [v]):
                        if isinstance(x, dict) and isinstance(x.get("all"), str):
                            m = re.search(r"class=([A-Za-z]+)", x["all"])
                            if m: also.add(m.group(1))
            if len(blocks) < 2 and not (blocks and blocks[0].get("name")):
                if also and sc["className"] not in ("Fighter", "Rogue"):   # Eldritch Knight / Arcane Trickster have no list of their own (SPELL_LIST_FROM)
                    out[key] = {"also": sorted(also)[0]}
                continue
            meta = GROUP_LABELS.get(key, "missing")
            if meta is None: continue
            if meta == "missing": problems.append(f"no label for {key}"); continue
            if (sc["className"], sc["shortName"], meta["feature"]) not in feats: problems.append(f"{key}: feature {meta['feature']} not in the data")
            per = {}; lvls = {}
            for b in blocks:
                got = []
                for kind in ("prepared", "known", "innate", "expanded"):
                    for lv, v in (b.get(kind) or {}).items():
                        ns = []; _names(v, ns)
                        for n in ns:
                            c = _clean(n); got.append(c)
                            if kind != "expanded": lvls.setdefault(c, {}).setdefault(len(per), set()).add(int(re.sub(r"\D", "", str(lv)) or 0))
                name = b.get("name") or canon.get(got[0], got[0].title())
                per[name] = got
            everywhere = set.intersection(*[set(v) for v in per.values()])
            groups = {g: sorted({canon.get(n, n.title()) for n in v if n not in everywhere}) for g, v in per.items()}
            for n, by in lvls.items():   # the sheet filters by name, so one spell must not arrive at two different levels in two groups
                if len({tuple(sorted(s)) for s in by.values()}) > 1: problems.append(f"{key}: {n} has different levels per group")
            acq = [min(min(s) for s in by.values()) for n, by in lvls.items() if n not in everywhere and by]
            level = max(sub_lvl.get(sc["className"], 1), min(acq)) if acq else sub_lvl.get(sc["className"], 1)
            ent = {"label": meta["label"], "level": level, "groups": groups}
            if also: ent["also"] = sorted(also)[0]
            out[key] = ent
    assert not problems, problems
    return out

# ---- oracle 2: language tables of the 2014 Player's Handbook ---------------------------------------------------------
_BESTIARY = {}
def _creature(name, src):
    """the bestiary entry behind a {@creature name|source} tag (the Monster Manual when the tag names no source)"""
    if "index" not in _BESTIARY: _BESTIARY["index"] = json.loads((DATA_DIR / "bestiary" / "index.json").read_text(encoding="utf-8"))
    f = next((v for k, v in _BESTIARY["index"].items() if k.upper() == (src or "MM").upper()), None)
    if not f: return None
    if f not in _BESTIARY: _BESTIARY[f] = {m["name"].lower(): m for m in json.loads((DATA_DIR / "bestiary" / f).read_text(encoding="utf-8"))["monster"]}
    return _BESTIARY[f].get(name.lower())

def _is_monster_language(entries):
    """True when no 2014 entry of the language has a type and each typical speaker is a creature that is not a human.
    The Monster Manual languages pass (Gnoll, Sahuagin, Worg). Bothii fails: its speakers are Uthgardt humans."""
    for e in entries:
        speakers = e.get("typicalSpeakers") or []
        if e.get("type") or not speakers: return False
        for s in speakers:
            m = re.fullmatch(r"\{@creature ([^}|]+)\|?([^}|]*)[^}]*\}", s.strip())
            if not m: return False
            t = (_creature(m.group(1), m.group(2)) or {}).get("type")
            tags = [x if isinstance(x, str) else x.get("tag", "") for x in t.get("tags", [])] if isinstance(t, dict) else []
            if "human" in [x.lower() for x in tags]: return False
    return True

def expected_languages():
    """{"standard":[…], "exotic":[…], "secret":[…], "monster":[…]}: the PHB rows of languages.json by type, and the
    languages that only monsters speak (any 2014 book)"""
    out = {"standard": [], "exotic": [], "secret": []}; by = {}
    for l in json.loads((DATA_DIR / "languages.json").read_text(encoding="utf-8"))["language"]:
        if l.get("source") == "PHB" and l.get("type") in out: out[l["type"]].append(l["name"])
        if not is_2024(l): by.setdefault(l["name"], []).append(l)
    out["monster"] = [n for n, es in by.items() if _is_monster_language(es)]
    return {k: sorted(v) for k, v in out.items()}

def _strip_tags(s):
    return re.sub(r"\{@\w+ ([^}|]+)[^}]*\}", r"\1", s)

def _lang_entry(b):
    """the printed "Languages" line of a background, tags removed"""
    found = []
    def walk(e):
        if isinstance(e, dict):
            if str(e.get("name", "")).rstrip(":") in ("Languages", "Language") and "entry" in e: found.append(_strip_tags(json.dumps(e["entry"], ensure_ascii=False)).strip('"'))
            for v in e.values(): walk(v)
        elif isinstance(e, list):
            for v in e: walk(v)
    walk(b.get("entries", []))
    return found[0] if found else ""

def expected_bg_languages():
    """Facts about a 2014 background's languages that the flattened proficiency strings of the sheet do not carry:
       other  = the language its list calls "other", read from the printed Languages line ({"Golgari Agent": "Kraul"}),
       single = backgrounds whose data adds a free standard language to a list the text gives as ONE language,
       either = "X, or one of your choice if you already speak X": the data gives the two as alternatives."""
    names = sorted({l["name"] for l in json.loads((DATA_DIR / "languages.json").read_text(encoding="utf-8"))["language"]})
    other, single, either = {}, [], {}
    for b in json.loads((DATA_DIR / "backgrounds.json").read_text(encoding="utf-8"))["background"]:
        if is_2024(b): continue
        alts = b.get("languageProficiencies") or []
        if len(alts) == 2 and list(alts[1]) == ["anyStandard"] and len(alts[0]) == 1 and list(alts[0].values()) == [True]:
            name = [n for n in names if n.lower() == list(alts[0])[0]]
            assert len(name) == 1 and re.search(r"\bor one of your choice if you already speak " + name[0], _lang_entry(b)), (b["name"], alts)
            either[b["name"]] = name[0]
        for lp in alts:
            frm = [str(x).lower() for x in ((lp.get("choose") or {}).get("from") or [])]
            if not frm: continue
            text = _lang_entry(b)
            if "other" in frm:
                cands = [n for n in names if re.search(r"\b" + re.escape(n) + r"\b", text) and n.lower() not in frm]
                assert len(cands) == 1, (b["name"], text, cands)
                other[b["name"]] = cands[0]
            if lp.get("anyStandard") and re.match(r"(One of your choice|Choose one)\b", text): single.append(b["name"])
    return {"other": dict(sorted(other.items())), "single": sorted(set(single)), "either": dict(sorted(either.items()))}

def js_table(html, name):
    m = re.search(r"const " + re.escape(name) + r" = /\*@GEN\*/(.*?)/\*@END\*/;", html, re.S)
    return json.loads(m.group(1)) if m else None

def emit():
    dumps = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"))
    print("  const SUBCLASS_SPELL_GROUPS = /*@GEN*/" + dumps(expected_groups()) + "/*@END*/;")
    print("  const LANGUAGE_TYPES = /*@GEN*/" + dumps(expected_languages()) + "/*@END*/;")
    print("  const BG_LANGUAGE_FACTS = /*@GEN*/" + dumps(expected_bg_languages()) + "/*@END*/;")


# ---- oracle 3: per-option spells, straight from the class files (not from the generated table) ----------------------
def _sub(cls_file, cls, name):
    d = json.loads((DATA_DIR / "class" / cls_file).read_text(encoding="utf-8"))
    sc = [x for x in d["subclass"] if x["name"] == name and x["className"] == cls and not is_2024(x)][0]
    return d, sc

def option_spells(cls_file, cls, name, kinds, upto=99):
    """{option: sorted printed names} of the listed kinds, for grant keys ≤ upto ("s3" = spell level 3, "5" = class level 5)"""
    canon = spell_names(); _, sc = _sub(cls_file, cls, name); out = {}
    for b in sc["additionalSpells"]:
        got = []
        for kind in kinds:
            for lv, v in (b.get(kind) or {}).items():
                if int(re.sub(r"\D", "", str(lv)) or 0) > upto: continue
                ns = []; _names(v, ns); got += [canon.get(_clean(n), _clean(n).title()) for n in ns]
        out[b.get("name") or got[0]] = sorted(set(got))
    return out

def elemental_gift_types():
    """{"Efreeti": "fire", …} from the printed Elemental Gift feature"""
    d, _ = _sub("class-warlock.json", "Warlock", "The Genie")
    f = [x for x in d["subclassFeature"] if x["name"] == "Elemental Gift" and x.get("subclassShortName") == "Genie" and not is_2024(x)][0]
    return {m.group(2).title(): m.group(1).lower() for m in re.finditer(r"\b([a-z]+) \((dao|djinni|efreeti|marid)\)", _strip_tags(json.dumps(f["entries"])))}

def invocations_known():
    """[n at level 1 … 20] from the Warlock class table"""
    d = json.loads((DATA_DIR / "class" / "class-warlock.json").read_text(encoding="utf-8"))
    c = [x for x in d["class"] if not is_2024(x)][0]
    for g in c["classTableGroups"]:
        cols = [_strip_tags(x) for x in g.get("colLabels", [])]
        if "Invocations Known" in cols: return [int(r[cols.index("Invocations Known")]) for r in g["rows"]]
    raise AssertionError("no Invocations Known column")

def bg_lang_counts():
    """{name: {number of languages the player picks, one per printing}} for every 2014 background that lets the player pick one"""
    facts = expected_bg_languages(); out = {}
    for b in json.loads((DATA_DIR / "backgrounds.json").read_text(encoding="utf-8"))["background"]:
        if is_2024(b) or not b.get("languageProficiencies"): continue
        lp = b["languageProficiencies"][0]
        n = int(lp.get("anyStandard", 0)) + int(lp.get("anyExotic", 0)) + int(lp.get("any", 0)) + (int((lp["choose"]).get("count", 1)) if lp.get("choose") else 0)
        if b["name"] in facts["single"]: n -= int(lp.get("anyStandard", 0))
        if n: out.setdefault(b["name"], set()).add(n)
    return out

# ---- the pages ----------------------------------------------------------------------------------------------------
from playwright.async_api import async_playwright   # noqa: E402

async def boot(browser, path):
    page = await (await browser.new_context(viewport={"width": 1300, "height": 900})).new_page(); page.errs = []
    page.on("pageerror", lambda e: page.errs.append(str(e)[:300]))
    await page.goto(Path(path).as_uri(), wait_until="load", timeout=180000)
    await page.wait_for_function("typeof _initDone !== 'undefined' && _initDone === true", timeout=120000)
    await page.evaluate("dismissIntro()")
    return page

# every scenario also runs on the BASE build, so it reads only what both builds have and reports facts, not verdicts
JS_BUILD = r"""([cls, lvl, sub]) => { characterCreated = false; charClasses = []; preparedByInst = [{}]; spellEntriesByInst = [defaultSpellEntries()]; genSpells = {}; wizSpells = {};
  if(typeof optFeats !== "undefined") optFeats = []; $("features").value = ""; $("proficiencies").value = ""; $("classlevel").value = "";
  openWizard(); wizStep = 2; renderWizStep(); wizClasses.length = 0; addClassToBuild(cls); wizClasses[0].level = lvl; if(sub) wizClasses[0].sub = sub; syncBuildToSheet(); renderBuilder(); }"""
JS_CHOOSE = r"""([re, val]) => { const s = [...document.querySelectorAll("#wiz-pending select.wiz-pend-opt")].find(x => new RegExp(re, "i").test(x.dataset.group || ""));
  if(!s) return null; const opts = [...s.options].map(o => o.value).filter(Boolean); s.value = val; s.dispatchEvent(new Event("change", {bubbles:true})); return opts; }"""
JS_OFFERED = r"""() => [...document.querySelectorAll("#wiz-spells .sp-pick-cb")].map(c => c.value)"""
JS_PICK = r"""(name) => { const c = [...document.querySelectorAll("#wiz-spells .sp-pick-cb")].find(x => x.value === name); if(!c) return false; c.checked = true; c.dispatchEvent(new Event("change", {bubbles:true})); return true; }"""
JS_ROWS = r"""() => { const SE = spellEntriesOf(0), o = {}; for(let l=0;l<=9;l++){ const n = (SE[l]||[]).filter(r => (r.name||"").trim()).map(r => r.name); if(n.length) o[l] = n; } return o; }"""

async def genie_facts(page, kind):
    await page.evaluate(JS_BUILD, ["Warlock", 6, "The Genie"])
    f = {"pending": await page.evaluate("() => pendingFor(wizClasses).map(p => p.label)"), "before": await page.evaluate(JS_OFFERED)}
    f["options"] = await page.evaluate(JS_CHOOSE, ["kind", kind])
    f["offered"] = await page.evaluate(JS_OFFERED)
    f["picked"] = [await page.evaluate(JS_PICK, n) for n in ("Fireball", "Burning Hands")] if kind == "Efreeti" else []
    await page.evaluate("createCharacter()")
    f["rows"] = await page.evaluate(JS_ROWS)
    f["features"] = await page.evaluate("() => $('features').value")
    f["chips"] = await page.evaluate("() => defenseChips().map(c => c.raw || c.text || '')")
    f["sheetL1"] = await page.evaluate("() => classSpellNamesAt('Warlock', 1) || []")
    return f

def genie_ok(f, kind, per_kind, gift):
    """the facts a correct build shows for one kind (levels 1-3: a 6th-level warlock has 3rd-level slots)"""
    mine = set(per_kind[kind]); others = set().union(*[set(v) for k, v in per_kind.items() if k != kind]) - mine
    off = set(f["offered"]); res = []
    res.append(("asks for the kind", any("kind" in p.lower() for p in f["pending"]) and sorted(f["options"] or []) == sorted(per_kind)))
    res.append(("offers no kind's spells before the pick", not ((set().union(*[set(v) for v in per_kind.values()]) - set.intersection(*[set(v) for v in per_kind.values()])) & set(f["before"]))))
    res.append((f"offers the {kind} list", mine <= off))
    res.append(("offers no other kind's spells", not (others & off)))
    res.append((f"sheet list holds the {kind} level 1 spells only", not (others & set(f["sheetL1"])) and (mine & set(per_kind[kind])) and all(n in f["sheetL1"] for n in option_l1[kind])))
    res.append(("records the kind in Features", f"Genie Kind: {kind}" in f["features"]))
    res.append((f"Elemental Gift resistance is {gift[kind]}", any(c.lower() == "resistance: " + gift[kind] for c in f["chips"])))
    if kind == "Efreeti": res.append(("Fireball lands in the level 3 rows", all(f["picked"]) and "Fireball" in f["rows"].get("3", []) and "Fireball" not in f["rows"].get("1", [])))
    return res

option_l1 = {}

async def run_genie(page, base):
    per_kind = option_spells("class-warlock.json", "Warlock", "The Genie", ("expanded",), upto=3)
    per_kind = {k: [n for n in v if n != "Wish"] for k, v in per_kind.items()}
    option_l1.update({k: v for k, v in option_spells("class-warlock.json", "Warlock", "The Genie", ("expanded",), upto=1).items()})
    gift = elemental_gift_types()
    check("oracle: four kinds, four damage types", sorted(per_kind) == ["Dao", "Djinni", "Efreeti", "Marid"] and sorted(gift) == sorted(per_kind), (per_kind.keys(), gift))
    for kind in per_kind:
        for label, ok in genie_ok(await genie_facts(page, kind), kind, per_kind, gift): check(f"genie {kind}: {label}", ok)
    bad = [label for label, ok in genie_ok(await genie_facts(base, "Efreeti"), "Efreeti", per_kind, gift) if not ok]
    check("control: the BASE build fails the Genie checks", len(bad) >= 4, bad)

async def run_groups(page, base):
    js_always = "(key) => (typeof subAlwaysFor === 'function') ? [...subAlwaysFor(key, wizClasses).spells] : [...alwaysPreparedNames(key)]"
    land = option_spells("class-druid.json", "Druid", "Circle of the Land", ("prepared",), upto=5)
    for opt in ("Arctic", "Forest", "Underdark"):
        await page.evaluate(JS_BUILD, ["Druid", 5, "Circle of the Land"])
        none = await page.evaluate(js_always, "Druid")
        opts = await page.evaluate(JS_CHOOSE, ["land", opt])
        got = sorted(await page.evaluate(js_always, "Druid"))
        check(f"land {opt}: the 8 lands are the choice, and nothing is prepared before it", sorted(opts or []) == sorted(land) and none == [], (opts, none))
        check(f"land {opt}: always prepared = the {opt} spells of druid levels 3 and 5", got == sorted(n.lower() for n in land[opt]), (got, land[opt]))
    await base.evaluate(JS_BUILD, ["Druid", 5, "Circle of the Land"]); await base.evaluate("createCharacter()")
    n_base = len(await base.evaluate("() => [...alwaysPreparedNames('Druid')]"))
    check("control: the BASE build prepares the spells of every land", n_base > 4, n_base)
    soul = option_spells("class-sorcerer.json", "Sorcerer", "Divine Soul", ("known",))
    for opt, names in soul.items():
        await page.evaluate(JS_BUILD, ["Sorcerer", 1, "Divine Soul"]); await page.evaluate(JS_CHOOSE, ["affinity", opt]); await page.evaluate("createCharacter()")
        rows = (await page.evaluate(JS_ROWS)).get("1", [])
        check(f"divine soul {opt}: the one affinity spell", [r for r in rows if r in sum(soul.values(), [])] == names, rows)
    await page.evaluate(JS_BUILD, ["Sorcerer", 1, "Divine Soul"])
    off = set(await page.evaluate(JS_OFFERED)); cleric1 = set(await page.evaluate("() => DATA.classSpells.Cleric.filter(s => s.l <= 1).map(s => s.n)"))
    check("divine soul: the picker offers the cleric cantrips and level 1 spells", len(cleric1) > 20 and (cleric1 - set(sum(soul.values(), []))) <= off, sorted(cleric1 - off)[:6])
    for cls, sub, rx in (("Barbarian", "Path of the Giant", "cantrip"), ("Fighter", "Arcane Archer", "cantrip")):
        two = option_spells("class-" + cls.lower() + ".json", cls, sub, ("known", "innate"))
        for opt in two:
            await page.evaluate(JS_BUILD, [cls, 3, sub]); await page.evaluate(JS_CHOOSE, [rx, opt]); await page.evaluate("createCharacter()")
            c0 = (await page.evaluate(JS_ROWS)).get("0", [])
            check(f"{sub}: {opt} alone", [n for n in c0 if n in two] == [opt], c0)
    # the same generator, a different fault: spells of levels the character did not reach counted as prepared
    await page.evaluate(JS_BUILD, ["Cleric", 1, "Life Domain"]); await page.evaluate("() => { createCharacter(); $('score-wis').value = 16; compute(); updatePrepState(0); }")
    count = await page.evaluate("() => (sEl(0,'prepcount')||{}).innerText")
    check("life cleric 1: no prepared spell counted (2 free)", re.match(r"0 / \d+ \+2 free", count or "") is not None, count)
    await base.evaluate(JS_BUILD, ["Cleric", 1, "Life Domain"]); await base.evaluate("() => { createCharacter(); $('score-wis').value = 16; compute(); updatePrepState(0); }")
    count_b = await base.evaluate("() => (sEl(0,'prepcount')||{}).innerText")
    check("control: the BASE build counts 8 spells the cleric does not have", (count_b or "").startswith("8 /"), count_b)
    await page.evaluate(JS_BUILD, ["Sorcerer", 3, "Aberrant Mind"]); await page.evaluate("createCharacter()")
    rows = await page.evaluate(JS_ROWS); ab = option_spells("class-sorcerer.json", "Sorcerer", "Aberrant Mind", ("known",), upto=3)
    want = sorted(sum(ab.values(), [])); have = sorted(n for l in ("0", "1", "2", "3", "4", "5") for n in rows.get(l, []))
    lvl = await page.evaluate("(ns) => ns.map(n => spellData(n).level)", want)
    check("aberrant mind 3: the spells of sorcerer levels 1 and 3, each in the row of its spell level", len(want) == 5 and have == want and all(n in rows.get(str(l), []) for n, l in zip(want, lvl)), rows)

async def run_optfeats(page, base):
    inv = invocations_known()
    app = await page.evaluate("() => OPTFEAT_TYPES.find(t => t.type === 'Invocation').known.slice(1)")
    check("invocations known per level = the Warlock class table", app == inv, (app, inv))
    await page.evaluate(JS_BUILD, ["Warlock", 5, "The Fiend"])
    f = await page.evaluate(r"""() => { const o = {}; const box = document.querySelector("#wiz-optfeats");
      o.section = !!box && /Eldritch Invocations/.test(box.innerText); o.n = box ? box.querySelectorAll(".of-take").length : 0;
      o.pending = pendingFor(wizClasses).map(p => p.label);
      ["Agonizing Blast", "Devil's Sight", "Mask of Many Faces"].forEach(n => { const b = box && [...box.querySelectorAll(".of-take")].find(x => x.dataset.name === n); if(b) b.click(); });
      o.taken = optFeats.map(x => x.name); o.pendingAfter = pendingFor(wizClasses).map(p => p.label);
      o.count = box ? (box.querySelector("summary")||{}).innerText : ""; return o; }""")
    check("builder shows the invocation list", f["section"] and f["n"] > 30, f)
    check("builder lists the invocations as a pending decision", any("Invocations" in p and str(inv[4]) in p for p in f["pending"]), f["pending"])
    check("three picks satisfy a 5th-level warlock", f["taken"] == ["Agonizing Blast", "Devil's Sight", "Mask of Many Faces"] and not any("Invocations" in p for p in f["pendingAfter"]) and f"{inv[4]}/{inv[4]}" in f["count"], f)
    await page.evaluate("createCharacter()")
    kept = await page.evaluate("() => ({taken: optFeats.map(x => x.name), saved: (collect().optFeats||[]).map(x => x.name), tab: /known 3\\/3/.test(document.querySelector('#optfeat-inner').innerText)})")
    check("the picks are on the sheet and in the saved character", kept["taken"] == kept["saved"] and len(kept["saved"]) == 3 and kept["tab"], kept)
    for cls, sub, lvl, label in (("Sorcerer", "Wild Magic", 3, "Metamagic"), ("Fighter", "Battle Master", 3, "Maneuvers"), ("Fighter", "Arcane Archer", 3, "Arcane Shot"), ("Fighter", "Rune Knight", 3, "Runes")):
        await page.evaluate(JS_BUILD, [cls, lvl, sub])
        t = await page.evaluate("() => (document.querySelector('#wiz-optfeats')||{}).innerText || ''")
        check(f"builder shows {label} for {sub}", label in t, t[:80])
    await page.evaluate(JS_BUILD, ["Fighter", 3, "Champion"])
    check("no list for a subclass without one", (await page.evaluate("() => (document.querySelector('#wiz-optfeats')||{}).innerText || ''")) == "")
    await base.evaluate(JS_BUILD, ["Warlock", 5, "The Fiend"])
    b = await base.evaluate("() => ({box: !!document.querySelector('#wiz-optfeats'), text: /nvocation/.test(document.querySelector('#wizard').innerText), pend: pendingFor(wizClasses).some(p => /nvocation/.test(p.label))})")
    check("control: the BASE builder has no invocation list", not b["box"] and not b["text"] and not b["pend"], b)

JS_BG = r"""(name) => { wizStep = 5; renderWizStep(); $("wiz-bg").value = name; $("wiz-bg").dispatchEvent(new Event("change", {bubbles:true}));
  return [...document.querySelectorAll(".bg-lang")].map(s => ({groups: [...s.querySelectorAll("optgroup")].map(g => ({label: g.label, names: [...g.children].map(o => o.value)})), all: [...s.options].map(o => o.value).filter(Boolean)})); }"""

async def run_languages(page, base, get_prev):
    types = expected_languages(); facts = expected_bg_languages()
    await page.evaluate(JS_BUILD, ["Fighter", 1, ""])
    sage = await page.evaluate(JS_BG, "Sage")
    loaded = sorted(await page.evaluate("() => DATA.languages.slice()"))
    check("sage: two pickers", len(sage) == 2, len(sage))
    g = sage[0]["groups"] if sage else []
    hidden = set(types["secret"]) | set(types["monster"]); offered = set(sage[0]["all"]) if sage else set()
    check("two lists: Standard languages, then GM approval", [x["label"] for x in g] == ["Standard languages", "GM approval"], [x["label"] for x in g])
    check("list 1 = the Standard table of the PHB", bool(g) and sorted(g[0]["names"]) == types["standard"], g[:1])
    check("list 2 = every other loaded language that is not secret and not a monster language", len(g) > 1 and sorted(g[1]["names"]) == sorted(set(loaded) - set(types["standard"]) - hidden), g[1:2])
    check("Draconic and the other Exotic rows are in the GM approval list (2014 rules)", len(g) > 1 and set(types["exotic"]) <= set(g[1]["names"]), g[1:2])
    check("no secret or monster language is offered (the baked data holds the 2 secret ones and more than 10 monster ones)",
          bool(offered) and not (offered & hidden) and set(types["secret"]) <= set(loaded) and len(set(loaded) & set(types["monster"])) > 10, sorted(offered & hidden))
    keep = await page.evaluate(r"""() => ["Druidic", "Gith", "Elvish"].map(n => { const d = document.createElement("select"); d.innerHTML = langOptionsHTML({kind:"any"}, n); return [d.value, [...d.options].filter(o => o.value === n).length]; })""")
    check("a character who has a language the lists do not offer keeps it in the picker", keep == [["Druidic", 1], ["Gith", 1], ["Elvish", 1]], keep)
    prev = await get_prev(); await prev.evaluate(JS_BUILD, ["Fighter", 1, ""]); p = await prev.evaluate(JS_BG, "Sage")
    check("control: 2.176.0 has more than two lists and offers the secret and the monster languages", bool(p) and len(p[0]["groups"]) > 2 and {"Druidic", "Gnoll"} <= set(p[0]["all"]), p and [x["label"] for x in p[0]["groups"]])
    for bg, other in facts["other"].items():
        d = json.loads((DATA_DIR / "backgrounds.json").read_text(encoding="utf-8"))["background"]
        frm = [x for x in [b for b in d if b["name"] == bg and not is_2024(b)][0]["languageProficiencies"][0]["choose"]["from"]]
        want = sorted([x.title() for x in frm if x != "other"] + [other]); got = await page.evaluate(JS_BG, bg)
        check(f"{bg}: one picker with its own list ({other} for \"other\")", len(got) == 1 and sorted(got[0]["all"]) == want, got and got[0]["all"])
    counts = bg_lang_counts()
    page_counts = await page.evaluate("() => DATA.backgrounds.map(b => [b.name, bgLangSlots(b).length])")
    bad = [(n, k, sorted(counts.get(n, {0}))) for n, k in page_counts if k not in counts.get(n, {0})]
    seen = sum(1 for n, k in page_counts if n in counts)
    check(f"every background asks for as many languages as its data gives ({seen} compared)", seen > 30 and not bad, bad[:6])
    r = await page.evaluate(r"""() => { const out = {}; ["Kalashtar","Simic Hybrid","Loxodon","Vedalken"].forEach(n => { const r = findBy(DATA.races, n); out[n] = r ? raceOtherLang(r) : null; }); return out; }""")
    for bg, lang in facts["either"].items():
        n0 = await page.evaluate("(bg) => { $('proficiencies').value = 'Languages: Common'; return bgLangSlots(findBy(DATA.backgrounds, bg)).length; }", bg)
        n1 = await page.evaluate("([bg, lang]) => { $('proficiencies').value = 'Languages: Common, ' + lang; const n = bgLangSlots(findBy(DATA.backgrounds, bg)).length; $('proficiencies').value = ''; return n; }", [bg, lang])
        check(f"{bg}: a free language only for a character who already speaks {lang}", (n0, n1) == (0, 1), (n0, n1))
    check("a race's \"Other\" language comes from its Languages trait", r == {"Kalashtar": "Quori", "Simic Hybrid": "Vedalken", "Loxodon": "Loxodon", "Vedalken": "Vedalken"}, r)
    await page.evaluate(r"""() => { const s = document.querySelector(".bg-lang"); }""")
    got = await page.evaluate(JS_BG, "Golgari Agent")
    line = await page.evaluate(r"""() => { const s = document.querySelector(".bg-lang"); s.value = "Kraul"; s.dispatchEvent(new Event("change", {bubbles:true})); createCharacter();
      return $("proficiencies").value.split("\n").find(l => /^Languages:/.test(l)) || ""; }""")
    check("the sheet gets the picked language and no \"choose 1 (…)\" text", "Kraul" in line and "choose" not in line and "Other" not in line, line)
    await base.evaluate(JS_BUILD, ["Fighter", 1, ""])
    b = await base.evaluate(JS_BG, "Sage"); bg2 = await base.evaluate(JS_BG, "Golgari Agent")
    check("control: the BASE build has one flat list and no picker for a background's own list", bool(b) and b[0]["groups"] == [] and bg2 == [], (b[0]["groups"][:1] if b else None, len(bg2)))

async def run_migrate(page, base):
    """characters saved by the BASE build, loaded by this build (applyAll): the marks an older build left are cleaned once"""
    async def old(cls, lvl, sub):
        await base.evaluate(JS_BUILD, [cls, lvl, sub]); return await base.evaluate("() => { createCharacter(); return JSON.stringify(collect()); }")
    cleric = json.loads(await old("Cleric", 1, "Life Domain"))
    check("old cleric carries 10 prepared marks and no revision", len(cleric["preparedByInst"][0]) == 10 and "grantRev" not in cleric, list(cleric["preparedByInst"][0]))
    r = await page.evaluate("(d) => { applyAll(d); $('score-wis').value = 16; compute(); updatePrepState(0); return {marks: Object.keys(preparedByInst[0]), count: (sEl(0,'prepcount')||{}).innerText, rev: collect().grantRev, always: [...alwaysPreparedNames('Cleric')]}; }", cleric)
    check("loaded: marks gone, the 2 domain spells free, nothing counted", r["marks"] == [] and re.match(r"0 / \d+ \+2 free", r["count"] or "") and r["rev"] == 2 and len(r["always"]) == 2, r)   # revision 2 since 2.177.0 (the fixed class-feature grants)
    soul = json.loads(await old("Sorcerer", 1, "Divine Soul"))
    r = await page.evaluate("(d) => { applyAll(d); const SE = spellEntriesOf(0); return {l1: (SE[1]||[]).filter(x => x.name).map(x => x.name), pend: pendingFor(charClasses).map(p => p.label)}; }", soul)
    aff = sum(option_spells("class-sorcerer.json", "Sorcerer", "Divine Soul", ("known",)).values(), [])
    check("old divine soul: the five affinity rows leave, the choice is asked", not (set(r["l1"]) & set(aff)) and any("affinity" in p for p in r["pend"]), r)
    ab = json.loads(await old("Sorcerer", 3, "Aberrant Mind"))
    r = await page.evaluate("(d) => { applyAll(d); const SE = spellEntriesOf(0), o = {}; for(let l=1;l<=9;l++){ const n = (SE[l]||[]).filter(x => x.name).map(x => x.name); if(n.length) o[l] = n; } return o; }", ab)
    check("old aberrant mind 3: rows above spell level 2 are gone", set(r) <= {"1", "2"} and len(r.get("1", [])) >= 2 and len(r.get("2", [])) == 2, r)
    # a mark the PLAYER makes later must survive the next load (the cleanup runs once)
    await page.evaluate(JS_BUILD, ["Druid", 5, "Circle of the Land"]); await page.evaluate(JS_CHOOSE, ["land", "Forest"])
    keep = await page.evaluate("() => { createCharacter(); preparedOf(0)['Hold Person'] = true; const d = JSON.parse(JSON.stringify(collect())); applyAll(d); return !!preparedOf(0)['Hold Person']; }")
    check("a spell the player prepares later stays prepared after a reload", keep is True)

async def main(which):
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    if "registry" in which:
        check("SUBCLASS_SPELL_GROUPS = the table computed from the class files", js_table(html, "SUBCLASS_SPELL_GROUPS") == expected_groups())
        check("LANGUAGE_TYPES = the PHB rows of languages.json", js_table(html, "LANGUAGE_TYPES") == expected_languages())
        check("BG_LANGUAGE_FACTS = the printed Languages lines of backgrounds.json", js_table(html, "BG_LANGUAGE_FACTS") == expected_bg_languages())
    if which:
        base_path = OUT / "choices-base.html"
        base_path.write_bytes(subprocess.run(["git", "-C", str(ROOT), "show", f"{BASE}:index.html"], check=True, capture_output=True).stdout)
        async with async_playwright() as pw:
            b = await pw.chromium.launch()
            page = await boot(b, ROOT / "index.html"); base = await boot(b, base_path); prev = []
            async def get_prev():   # the 2.176.0 build, loaded only for the checks that need it
                if not prev:
                    prev_path = OUT / "choices-prev.html"
                    prev_path.write_bytes(subprocess.run(["git", "-C", str(ROOT), "show", f"{PREV}:index.html"], check=True, capture_output=True).stdout)
                    prev.append(await boot(b, prev_path))
                return prev[0]
            if "registry" in which:
                miss = await page.evaluate("() => { const out = []; Object.keys(SUBCLASS_SPELL_GROUPS).forEach(k => { const [c, s] = k.split('|'), cls = findBy(DATA.classes, c); if(!(cls && cls.subclasses.some(x => x.name === s))) out.push(k); Object.values(SUBCLASS_SPELL_GROUPS[k].groups||{}).flat().forEach(n => { if(!spellData(n)) out.push(n); }); }); return out; }")
                check("every subclass and spell of the table exists in the baked data", miss == [], miss)
            for name, fn in (("genie", run_genie), ("groups", run_groups), ("optfeats", run_optfeats), ("migrate", run_migrate)):
                if name in which: await fn(page, base)
            if "languages" in which: await run_languages(page, base, get_prev)
            check("no page error in the new build", page.errs == [], page.errs)
            await b.close()
    print("\n" + ("ALL PASS" if not fails else f"{len(fails)} FAILED: " + "; ".join(fails)))
    return 1 if fails else 0

if __name__ == "__main__":
    if sys.argv[1:] == ["emit"]: emit(); sys.exit(0)
    ALL = ["registry", "genie", "groups", "optfeats", "languages", "migrate"]
    sys.exit(asyncio.run(main([a for a in sys.argv[1:] if a in ALL] or ALL)))
