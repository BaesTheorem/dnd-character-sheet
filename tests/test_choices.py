"""Class-choice tests (2.176.0): the builder asks for every choice that changes a subclass's spells, offers the
optional-feature lists (invocations, metamagic, maneuvers, arcane shots, runes), and groups languages the way the
2014 rules do.

The oracle is the 5eTools data itself (FIVETOOLS_DATA, default ~/My Drive/5etools/data):
  * a subclass whose `additionalSpells` holds several blocks grants ONE of them (The Genie's kind, Circle of the
    Land's land, Divine Soul's affinity, ...). SUBCLASS_SPELL_GROUPS in index.html must equal the table computed here.
  * `languages.json` gives the Standard and Exotic tables of the 2014 Player's Handbook, the secret languages, and the
    languages that only monsters speak. LANGUAGE_TYPES must equal them. A language picker has two lists (2.177.0):
    the Standard table, and "GM approval" for each other language a character can learn.
  * `backgrounds.json` gives the choices of a 2014 background (2.180.0): the skills it lets the player pick, the tools it
    lets the player pick, and the tool sets of a House Agent (one row of its table). BG_TOOL_SETS must equal that table.
  * `feats.json` gives the picks of a feat (2.181.0): skills (FEAT_SKILLS), and languages, tools, weapons and Expertise
    (FEAT_CHOICES). The feat dialog asks for each one, and the sheet follows the picks.
The "before" build is read from git (BASE, the release before the fix) and MUST fail the behavior checks.
Needs `pip install playwright` and `playwright install chromium`.
Usage: python3 tests/test_choices.py [registry] [genie] [groups] [optfeats] [languages] [migrate] [backgrounds] [feats] [oldtext] [origin] [equip] [traits] [featspells] [emit]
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
PREV_BG = "49c684d"   # 2.179.0, the control for the background checks that 2.180.0 added
PREV_FEAT = "e4efac2"   # 2.180.0, the control for the feat checks that 2.181.0 added
PREV_TEXT = "9c82296"   # 2.181.0, the control for the Genie damage type line and the prerequisite warnings that 2.182.0 added
PREV_OLD = "d5f50ad"   # 2.182.0, the control for the repair of the text that older builds left on a character (2.183.0)
GRANT_REV = 5   # the newest grant revision of this build (RACELANG_REV in index.html): a loaded character and a new sheet are at it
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

def _tool_entry(b, by, depth=0):
    """the printed "Tool Proficiencies" line of a background, tags removed. A `_copy` entry: the line that its `_mod`
       puts in, or else the line of the entry it copies"""
    found = []
    def walk(e):
        if isinstance(e, dict):
            if str(e.get("name", "")).rstrip(":") in ("Tool Proficiencies", "Tool Proficiency") and "entry" in e: found.append(_strip_tags(json.dumps(e["entry"], ensure_ascii=False)).strip('"'))
            for v in e.values(): walk(v)
        elif isinstance(e, list):
            for v in e: walk(v)
    walk({k: v for k, v in b.items() if k != "fluff"})
    if found or "_copy" not in b or depth > 4: return found[0] if found else ""
    parent = by.get((b["_copy"]["name"], b["_copy"].get("source")))
    return _tool_entry(parent, by, depth + 1) if parent else ""

def expected_bg_languages():
    """Facts about a 2014 background's languages that the flattened proficiency strings of the sheet do not carry:
       other  = the language its list calls "other", read from the printed Languages line ({"Golgari Agent": "Kraul"}),
       single = backgrounds whose data adds a free standard language to a list the text gives as ONE language,
       either = "X, or one of your choice if you already speak X": the data gives the two as alternatives,
       toolOrLang = backgrounds whose printed Tool Proficiencies line ends with "or an additional language": the data
                    holds the tools of the pick only (2.189.0)."""
    names = sorted({l["name"] for l in json.loads((DATA_DIR / "languages.json").read_text(encoding="utf-8"))["language"]})
    other, single, either, tool_or_lang = {}, [], {}, []
    every = [b for b in json.loads((DATA_DIR / "backgrounds.json").read_text(encoding="utf-8"))["background"] if not is_2024(b)]
    by = {(b["name"], b.get("source")): b for b in every}
    for b in _bg2014():
        line = _tool_entry(by[(b["name"], b.get("source"))], by)
        if not re.search(r"language", line, re.I): continue
        tp = b.get("toolProficiencies") or []   # the language takes the place of the one tool pick: the data must hold one pick and nothing more
        assert re.search(r", or an additional language$", line) and len(tp) == 1 and list(tp[0]) == ["choose"] and int(tp[0]["choose"].get("count", 1)) == 1, (b["name"], line, tp)
        tool_or_lang.append(b["name"])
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
    return {"other": dict(sorted(other.items())), "single": sorted(set(single)), "either": dict(sorted(either.items())), "toolOrLang": sorted(set(tool_or_lang))}

EQUIP_KIND = {"toolArtisan": "artisan", "instrumentMusical": "instrument", "setGaming": "gaming"}

def _equip_entry(b, by, depth=0):
    """the printed "Equipment" line of a background, tags removed (the line of the `_mod` of a `_copy` entry, or else the line of its parent)"""
    found = []
    def walk(e):
        if isinstance(e, dict):
            if str(e.get("name", "")).rstrip(":") == "Equipment" and "entry" in e: found.append(_strip_tags(json.dumps(e["entry"], ensure_ascii=False)).strip('"'))
            for v in e.values(): walk(v)
        elif isinstance(e, list):
            for v in e: walk(v)
    walk({k: v for k, v in b.items() if k != "fluff"})
    if found or "_copy" not in b or depth > 4: return found[0] if found else ""
    parent = by.get((b["_copy"]["name"], b["_copy"].get("source")))
    return _equip_entry(parent, by, depth + 1) if parent else ""

def expected_bg_equip():
    """{background: [slot, …]}: the equipment of a 2014 background that the player chooses (2.190.0). A slot is a list
       of options, and an option is {"n": item, "q": number} or {"t": kind} (one item of that kind: "artisan",
       "instrument", "gaming", "weapon"). "more" holds the other items of an option with more than one item. The sources are the `startingEquipment` of backgrounds.json: a group with
       more than one key is an either-or, and an `equipmentType` entry is one item of a kind. The first option of an
       either-or is the item that the baked data holds. A variant whose printed Equipment line gives a weapon of the
       player's choice where its parent gives an instrument has the kind "weapon" (the Gladiator)."""
    all_bg = [b for b in json.loads((DATA_DIR / "backgrounds.json").read_text(encoding="utf-8"))["background"] if not is_2024(b)]
    by = {(b["name"], b.get("source")): b for b in all_bg}
    def equip(b, depth=0):
        if "startingEquipment" in b or "_copy" not in b or depth > 4: return b.get("startingEquipment") or []
        parent = by.get((b["_copy"]["name"], b["_copy"].get("source")))
        return equip(parent, depth + 1) if parent else []
    def option(es):
        assert len(es) == 1, es
        e = es[0]
        if isinstance(e, str): return {"n": e.split("|")[0].strip(), "q": 1}
        if "equipmentType" in e: return {"t": EQUIP_KIND[e["equipmentType"]]}
        return {"n": (_strip_tags(e.get("displayName") or e.get("special") or "") or (e.get("item") or "").split("|")[0]).strip(), "q": e.get("quantity", 1) or 1}
    out = {}
    for b in all_bg:
        slots = []
        for g in equip(b):
            if len(g) > 1: slots.append([option(g[k]) for k in sorted(g)])
            else: slots += [[option([e])] for e in g.get("_", []) if isinstance(e, dict) and "equipmentType" in e]
        line = _equip_entry(b, by)
        kinds = [i for i, sl in enumerate(slots) if len(sl) == 1 and sl[0].get("t")]
        if "_copy" in b and re.search(r"\bweapon\b[^()]*\(one of your choice\)", line):
            assert len(kinds) == 1 and "instrument" not in line, (b["name"], line, slots)
            slots[kinds[0]] = [{"t": "weapon"}]
        if "_copy" in b and re.search(r"\(one of your choice\) or a mule and cart\b", line):   # the Guild Merchant: the two items in the place of the tools
            assert len(kinds) == 1 and slots[kinds[0]] == [{"t": "artisan"}], (b["name"], line, slots)
            slots[kinds[0]] = [{"t": "artisan"}, {"n": "Mule", "q": 1, "more": [{"n": "Cart", "q": 1}]}]
        if slots:
            assert out.get(b["name"], slots) == slots, b["name"]
            out[b["name"]] = slots
    return dict(sorted(out.items()))

# ---- oracle 4: the choices of a background -------------------------------------------------------------------------
ANY_TOOL = {"anyGamingSet": "gaming", "anyMusicalInstrument": "instrument", "anyArtisansTool": "artisan", "gaming set": "gaming", "musical instrument": "instrument"}
ANY_TEXT = {"anyGamingSet": "gaming set of your choice", "anyMusicalInstrument": "musical instrument of your choice", "anyArtisansTool": "artisan's tools of your choice"}

def _bg2014():
    """each 2014 background, with the proficiency fields a `_copy` entry takes from its parent"""
    all_bg = [b for b in json.loads((DATA_DIR / "backgrounds.json").read_text(encoding="utf-8"))["background"] if not is_2024(b)]
    by = {(b["name"], b.get("source")): b for b in all_bg}
    def field(b, key, depth=0):
        if key in b or "_copy" not in b or depth > 4: return b.get(key)
        parent = by.get((b["_copy"]["name"], b["_copy"].get("source")))
        return field(parent, key, depth + 1) if parent else None
    return [dict(b, **{k: field(b, k) for k in ("skillProficiencies", "toolProficiencies", "languageProficiencies")}) for b in all_bg]

def expected_bg_copies():
    """{variant: [skills, tool keys, feature name]} for each 2014 background that is a `_copy` of another one. The
       feature is the one its `_mod` puts in, or the feature of the parent."""
    all_bg = [b for b in json.loads((DATA_DIR / "backgrounds.json").read_text(encoding="utf-8"))["background"] if not is_2024(b)]
    by = {(b["name"], b.get("source")): b for b in all_bg}; res = {b["name"]: b for b in _bg2014()}
    def feature(b):
        if "_copy" in b:
            mods = (b["_copy"].get("_mod") or {}).get("entries") or []
            for m in (mods if isinstance(mods, list) else [mods]):
                it = m.get("items"); names = [x.get("name", "") for x in (it if isinstance(it, list) else [it]) if isinstance(x, dict)]
                if any(n.startswith("Feature:") for n in names): return [n for n in names if n.startswith("Feature:")][0][len("Feature: "):]
            return feature(by[(b["_copy"]["name"], b["_copy"].get("source"))])
        return [e["name"] for e in b.get("entries", []) if isinstance(e, dict) and str(e.get("name", "")).startswith("Feature:")][0][len("Feature: "):]
    out = {}
    for b in all_bg:
        if "_copy" not in b: continue
        r = res[b["name"]]; sp = (r.get("skillProficiencies") or [{}])[0]; tp = (r.get("toolProficiencies") or [{}])[0]
        out[b["name"]] = [sorted(k for k, v in sp.items() if v is True), sorted(k for k in tp if k != "choose"), feature(b)]
    return out

def expected_bg_skill_choices():
    """{background: [number of picks, the skills of its list]} for each 2014 background that lets the player pick skills from a list"""
    out = {}
    for b in _bg2014():
        c = ((b.get("skillProficiencies") or [{}])[0]).get("choose")
        if c: out.setdefault(b["name"], [int(c.get("count", 1)), sorted(c["from"])])
    return out

def expected_bg_tool_slots():
    """{background: [[kinds, named tools], one for each tool the player picks]} from the tool block of each 2014 background.
       A background with more than one block (the houses of a House Agent) is not here: expected_bg_tool_sets has it."""
    out = {}
    for b in _bg2014():
        tps = b.get("toolProficiencies") or []
        if len(tps) != 1: continue
        slots = []
        for k, v in tps[0].items():
            if k == "choose":
                frm = v["from"]
                slots += [[sorted({ANY_TOOL[x] for x in frm if x in ANY_TOOL}), sorted(x for x in frm if x not in ANY_TOOL)]] * int(v.get("count", 1))
            elif k in ANY_TOOL: slots += [[[ANY_TOOL[k]], []]] * int(v)
        out.setdefault(b["name"], sorted(slots))
    return out

def _row_tool_keys(text):
    """the tool keys of one row of a "... Tool Proficiencies" table: {"alchemist's supplies", "anyGamingSet", …}"""
    keys = set()
    for body in re.findall(r"\{@\w+ ([^}]*)\}", text):
        name = body.split("|")[0].strip().lower()
        if name in ("gaming set", "musical instrument"): keys.add("anyGamingSet" if name == "gaming set" else "anyMusicalInstrument")
        elif name == "vehicles (sea and air)": keys |= {"vehicles (water)", "vehicles (air)"}
        else: keys.add(name)
    return keys

def expected_bg_tool_sets(html):
    """{background: {label, sets: [[row name, tools]]}} for each baked 2014 background whose data holds more than one
       tool block. The row names come from the printed table, and each row must match one block. The tool names are
       written the way the sheet writes them (its tool list and its baked proficiency strings give the capitals)."""
    blob = json.loads(re.search(r'<script id="source-data" type="application/json">(.*?)</script>', html, re.S).group(1))
    disp = {t.lower(): t for t in blob["tools"]}
    for b in blob["backgrounds"]:
        for t in (b.get("prof") or {}).get("tools") or []: disp.setdefault(t.lower(), t)
    baked = {b["name"] for b in blob["backgrounds"]}; out = {}
    for b in _bg2014():
        alts = b.get("toolProficiencies") or []
        if len(alts) < 2 or b["name"] not in baked: continue
        tables = []
        def walk(e, found):
            if isinstance(e, dict):
                if e.get("type") == "table" and "tool" in str(e.get("caption", "")).lower(): found.append(e)
                for v in e.values(): walk(v, found)
            elif isinstance(e, list):
                for v in e: walk(v, found)
        walk(b.get("entries", []), tables); assert len(tables) == 1, (b["name"], len(tables))
        sets = []
        for row in tables[0]["rows"]:
            alt = [a for a in alts if set(a) == _row_tool_keys(row[1])]; assert len(alt) == 1, (b["name"], row)
            sets.append([row[0], [(f"{v} {ANY_TEXT[k]}" if k in ANY_TEXT else disp[k]) for k, v in alt[0].items()]])
        assert len({json.dumps(s[1]) for s in sets}) == len(alts), (b["name"], "a tool block has no row")
        out[b["name"]] = {"label": tables[0]["colLabels"][0], "sets": sets}
    return out

def baker_backgrounds(html):
    """(number compared, names that differ): the background entries build-data.py makes from backgrounds.json, against
       the baked ones. A second run of the baker must give the data the page ships."""
    import importlib.util
    argv = sys.argv; sys.argv = ["build-data.py", "PHB"]
    try:
        spec = importlib.util.spec_from_file_location("build_data", ROOT / "build-data.py"); bd = importlib.util.module_from_spec(spec); spec.loader.exec_module(bd)
    finally: sys.argv = argv
    raw = bd.load("backgrounds.json")
    blob = json.loads(re.search(r'<script id="source-data" type="application/json">(.*?)</script>', html, re.S).group(1))
    baked = {b["name"]: b for b in blob["backgrounds"]}; n = 0; bad = []
    for tag in sorted({b["source"] for b in raw["background"] if not is_2024(b)}):
        bd.SRC_TAG = tag
        for b in bd.build_backgrounds(raw):
            if b["name"] not in baked or b["name"] == "Custom Background": continue
            n += 1
            if json.dumps(b, sort_keys=True) != json.dumps(baked[b["name"]], sort_keys=True): bad.append(f"{tag}: {b['name']}")
    return n, bad

def js_table(html, name):
    m = re.search(r"const " + re.escape(name) + r" = /\*@GEN\*/(.*?)/\*@END\*/;", html, re.S)
    return json.loads(m.group(1)) if m else None

def emit():
    dumps = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"))
    print("  const SUBCLASS_SPELL_GROUPS = /*@GEN*/" + dumps(expected_groups()) + "/*@END*/;")
    print("  const LANGUAGE_TYPES = /*@GEN*/" + dumps(expected_languages()) + "/*@END*/;")
    print("  const BG_LANGUAGE_FACTS = /*@GEN*/" + dumps(expected_bg_languages()) + "/*@END*/;")
    print("  const BG_EQUIP_PICKS = /*@GEN*/" + dumps(expected_bg_equip()) + "/*@END*/;")
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    print("  const BG_TOOL_SETS = /*@GEN*/" + dumps(expected_bg_tool_sets(html)) + "/*@END*/;")
    print("  const FEAT_SKILLS = /*@GEN*/" + dumps(expected_feat_skills(html)) + "/*@END*/;")
    print("  const FEAT_CHOICES = /*@GEN*/" + dumps(expected_feat_choices(html)) + "/*@END*/;")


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

def genie_types():
    """{feature: (level, {"Efreeti": "fire", …})} for each printed Genie feature that names a damage type for each kind"""
    d, _ = _sub("class-warlock.json", "Warlock", "The Genie"); out = {}
    for f in d["subclassFeature"]:
        if f.get("subclassShortName") != "Genie" or is_2024(f): continue
        m = {k.title(): t.lower() for t, k in re.findall(r"\b([a-z]+) \((dao|djinni|efreeti|marid)\)", _strip_tags(json.dumps(f.get("entries") or "")))}
        if m: out[f["name"]] = (f["level"], m)
    return out

def invocation_prereqs():
    """{name: {"level": n, "pact": "Blade", "spell": ["eldritch blast"]}} for the 2014 invocations in optionalfeatures.json"""
    out = {}
    for o in json.loads((DATA_DIR / "optionalfeatures.json").read_text(encoding="utf-8"))["optionalfeature"]:
        if "EI" not in (o.get("featureType") or []) or is_2024(o) or o["name"] in out: continue
        pr = {}
        for p in o.get("prerequisite") or []:
            if "level" in p: pr["level"] = p["level"]["level"] if isinstance(p["level"], dict) else p["level"]
            if "pact" in p: pr["pact"] = p["pact"]
            if "spell" in p: pr["spell"] = [s.split("#")[0] for s in p["spell"]]
        out[o["name"]] = pr
    return out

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
    special = set(facts["other"]) | set(facts["single"]) | set(facts["either"])
    for b in _bg2014():   # a `_copy` entry has the languages of its parent
        assert not ("_copy" in b and b["_copy"]["name"] in special), ("a variant of a background with a language fact", b["name"])
        if not b.get("languageProficiencies"): continue
        lp = b["languageProficiencies"][0]
        n = int(lp.get("anyStandard", 0)) + int(lp.get("anyExotic", 0)) + int(lp.get("any", 0)) + (int((lp["choose"]).get("count", 1)) if lp.get("choose") else 0)
        if b["name"] in facts["single"]: n -= int(lp.get("anyStandard", 0))
        if n: out.setdefault(b["name"], set()).add(n)
    return out

# ---- oracle 5: the choices of a feat ---------------------------------------------------------------------------------
def _feats2014(html):
    """the feats.json entry (2014 printing) of each feat the build holds"""
    blob = json.loads(re.search(r'<script id="source-data" type="application/json">(.*?)</script>', html, re.S).group(1))
    names = {f["name"] for f in blob["feats"]}; out = {}
    for f in json.loads((DATA_DIR / "feats.json").read_text(encoding="utf-8"))["feat"]:
        if f["name"] in names and not is_2024(f): out.setdefault(f["name"], f)
    return out

def expected_feat_skills(html):
    """{feat: {count, from?, tools?}}: a feat that lets the player pick skill proficiencies. from = its list, when the
       list is not each skill. tools = a pick can be a tool (Skilled: "any combination of three skills or tools")."""
    out = {}
    for name, f in _feats2014(html).items():
        for sp in f.get("skillProficiencies") or []:
            ch = sp.get("choose")
            if not ch: continue
            row = {"count": int(ch.get("count", 1))}
            if len(ch.get("from") or []) < 18: row["from"] = [x.title() for x in ch["from"]]
            out[name] = row
        for st in f.get("skillToolLanguageProficiencies") or []:
            for ch in st.get("choose") or []:
                assert sorted(ch["from"]) == ["anySkill", "anyTool"], (name, ch)
                out[name] = {"count": int(ch.get("count", 1)), "tools": True}
    return dict(sorted(out.items()))

def expected_feat_choices(html):
    """{feat: {expertise, languages, tools, weapons}}: how many of each a feat lets the player pick, besides its skills.
       A feat with a fixed language or tool and no free pick has no row."""
    out = {}
    for name, f in _feats2014(html).items():
        row = {}
        for key, field in (("languages", "languageProficiencies"), ("tools", "toolProficiencies")):
            v = f.get(field) or []
            if len(v) == 1 and list(v[0]) == ["any"]: row[key] = int(v[0]["any"])
        wp = f.get("weaponProficiencies") or []
        if len(wp) == 1 and (wp[0].get("choose") or {}).get("fromFilter"): row["weapons"] = int(wp[0]["choose"].get("count", 1))
        ex = f.get("expertise") or []
        if len(ex) == 1 and list(ex[0]) == ["anyProficientSkill"]: row["expertise"] = int(ex[0]["anyProficientSkill"])
        if row: out[name] = dict(sorted(row.items()))
    return dict(sorted(out.items()))

# a baked feat with a proficiency choice that another part of the sheet asks for: the tool dialog, the save picker
FEAT_CHOICE_ELSEWHERE = {"Artificer Initiate": "toolProficiencies", "Resilient": "savingThrowProficiencies"}
def feat_choice_gaps(html):
    """baked 2014 feats whose data holds a proficiency choice that no table and no other picker covers: must be []"""
    covered = set(expected_feat_skills(html)) | set(expected_feat_choices(html)); out = []
    for name, f in _feats2014(html).items():
        for key in ("languageProficiencies", "toolProficiencies", "skillProficiencies", "expertise", "weaponProficiencies", "armorProficiencies", "skillToolLanguageProficiencies", "savingThrowProficiencies"):
            s = json.dumps(f.get(key) or "")
            if ("choose" in s or '"any' in s) and name not in covered and FEAT_CHOICE_ELSEWHERE.get(name) != key: out.append((name, key))
    return out

# ---- the pages ----------------------------------------------------------------------------------------------------
from playwright.async_api import async_playwright   # noqa: E402

async def boot(browser, path):
    page = await (await browser.new_context(viewport={"width": 1300, "height": 900})).new_page(); page.errs = []
    page.on("pageerror", lambda e: page.errs.append(str(e)[:300]))
    await page.goto(Path(path).as_uri(), wait_until="load", timeout=180000)
    await page.wait_for_function("typeof _initDone !== 'undefined' && _initDone === true", timeout=120000)
    await page.evaluate("dismissIntro()")
    # 2.218.0: the builder disables Strixhaven for a new character. The files that use this boot test the content of each
    # shipped book, so they empty the list of those defaults for the page. tests/test_sources.py puts the book back in the list and tests the default.
    await page.evaluate("() => { if(typeof NEW_CHAR_OFF !== 'undefined') NEW_CHAR_OFF.length = 0; }")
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

async def run_genie(page, base, get_prev):
    per_kind = option_spells("class-warlock.json", "Warlock", "The Genie", ("expanded",), upto=3)
    per_kind = {k: [n for n in v if n != "Wish"] for k, v in per_kind.items()}
    option_l1.update({k: v for k, v in option_spells("class-warlock.json", "Warlock", "The Genie", ("expanded",), upto=1).items()})
    gift = elemental_gift_types()
    check("oracle: four kinds, four damage types", sorted(per_kind) == ["Dao", "Djinni", "Efreeti", "Marid"] and sorted(gift) == sorted(per_kind), (per_kind.keys(), gift))
    for kind in per_kind:
        for label, ok in genie_ok(await genie_facts(page, kind), kind, per_kind, gift): check(f"genie {kind}: {label}", ok)
    bad = [label for label, ok in genie_ok(await genie_facts(base, "Efreeti"), "Efreeti", per_kind, gift) if not ok]
    check("control: the BASE build fails the Genie checks", len(bad) >= 4, bad)
    # 2.182.0: the Genie Kind line names the damage type that the kind gives Genie's Wrath (level 1) and Elemental Gift (level 6)
    types = genie_types(); order = sorted(types, key=lambda n: types[n][0])
    check("oracle: Genie's Wrath (level 1) and Elemental Gift (level 6) name a damage type for each of the four kinds, and the two agree",
          order == ["Genie's Wrath", "Elemental Gift"] and [types[n][0] for n in order] == [1, 6] and types["Genie's Wrath"][1] == types["Elemental Gift"][1] == gift, types)
    JS_LINE = "() => $('features').value.split(/\\n\\n+/).find(b => /^Genie Kind/.test(b)) || ''"
    async def kind_line(pg, lvl, kind):
        await pg.evaluate(JS_BUILD, ["Warlock", lvl, "The Genie"]); await pg.evaluate(JS_CHOOSE, ["kind", kind]); await pg.evaluate("createCharacter()")
        return await pg.evaluate(JS_LINE)
    for lvl in (3, 6):
        names = [n for n in order if types[n][0] <= lvl]
        for kind in per_kind:
            want = f"Genie Kind: {kind} (The Genie 1). Damage type: {gift[kind]} ({', '.join(names)})."
            line = await kind_line(page, lvl, kind)
            check(f"genie {kind} at level {lvl}: the Genie Kind line names the damage type of {' and '.join(names)}", line == want, (line, want))
    was = await kind_line(await get_prev(PREV_TEXT), 6, "Efreeti")
    check("control: the 2.181.0 build wrote the kind with no damage type", was == "Genie Kind: Efreeti (The Genie 1).", was)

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

JS_WARNED = r"""(sel) => [...document.querySelectorAll(sel + " .of-up")].filter(d => [...d.querySelectorAll(".of-up-why")].some(s => /⚠/.test(s.textContent)))
  .map(d => d.querySelector(".of-up-name").textContent).sort()"""
JS_SPELL = r"""(name) => { const c = [...document.querySelectorAll("#wiz-spells .sp-pick-cb")].find(x => x.value === name); if(!c) return false; c.checked = true; c.dispatchEvent(new Event("change", {bubbles:true})); return true; }"""
JS_BOON = r"""(name) => { const s = [...document.querySelectorAll("#wiz-pending select.wiz-pend-cc")].find(x => x.dataset.id === "pactBoon"); if(!s) return false; s.value = name; s.dispatchEvent(new Event("change", {bubbles:true})); return s.value === name; }"""

async def run_prereqs(page, get_prev):
    """2.182.0: the list marks every prerequisite the character does not meet (level, pact boon, spell), not the level alone."""
    pre = invocation_prereqs()
    rows = await page.evaluate("() => Object.fromEntries(OPTIONAL_FEATURES.filter(o => o.type === 'Invocation').map(o => [o.name, o.pr || {}]))")
    check(f"the prerequisite of each invocation in the list = optionalfeatures.json ({len(rows)} invocations)", len(rows) > 40 and all(rows[n] == pre.get(n) for n in rows), [(n, rows[n], pre.get(n)) for n in rows if rows[n] != pre.get(n)][:4])
    LV = 5
    def unmet(blast=False, hex_=False, boon=None, curse=False):
        return sorted(n for n, p in rows.items() if p.get("level", 0) > LV or (p.get("pact") and p["pact"] != boon)
                      or ("eldritch blast" in (p.get("spell") or []) and not blast) or ("hex/curse" in (p.get("spell") or []) and not (hex_ or curse)))
    await page.evaluate(JS_BUILD, ["Warlock", LV, "The Fiend"])
    got = await page.evaluate(JS_WARNED, "#wiz-optfeats")
    check(f"prerequisites, 5th-level Fiend warlock with no pick: {len(unmet())} invocations are marked (level, each pact boon, Eldritch Blast, Hex)", got == unmet() and len(got) > len([n for n, p in rows.items() if p.get("level", 0) > LV]) + 10, (sorted(set(got) ^ set(unmet()))))
    check("prerequisites: the picker offers Eldritch Blast and Hex", await page.evaluate(JS_SPELL, "Eldritch Blast"))
    got = await page.evaluate(JS_WARNED, "#wiz-optfeats")
    check("prerequisites: the Eldritch Blast pick clears the mark of the invocations that need it", got == unmet(blast=True) and "Agonizing Blast" not in got and "Agonizing Blast" in unmet(), sorted(set(got) ^ set(unmet(blast=True))))
    check("prerequisites: the builder asks for the Pact Boon", await page.evaluate(JS_BOON, "Pact of the Blade"))
    got = await page.evaluate(JS_WARNED, "#wiz-optfeats")
    check("prerequisites: Pact of the Blade clears the mark of its invocations and of no other boon's", got == unmet(blast=True, boon="Blade") and "Thirsting Blade" not in got and "Book of Ancient Secrets" in got, sorted(set(got) ^ set(unmet(blast=True, boon="Blade"))))
    hexed = await page.evaluate(JS_SPELL, "Hex"); got = await page.evaluate(JS_WARNED, "#wiz-optfeats")
    check("prerequisites: the Hex pick clears the mark of Maddening Hex", hexed and got == unmet(blast=True, boon="Blade", hex_=True) and "Maddening Hex" not in got, sorted(set(got) ^ set(unmet(blast=True, boon="Blade", hex_=True))))
    await page.evaluate("createCharacter()")
    got = await page.evaluate(JS_WARNED, "#optfeat-inner")
    check("prerequisites: the Features tab of the created character shows the same marks", got == unmet(blast=True, boon="Blade", hex_=True), sorted(set(got) ^ set(unmet(blast=True, boon="Blade", hex_=True))))
    await page.evaluate(JS_BUILD, ["Warlock", LV, "The Hexblade"])
    got = await page.evaluate(JS_WARNED, "#wiz-optfeats")
    check("prerequisites: Hexblade's Curse meets the curse prerequisite with no Hex spell", got == unmet(curse=True) and "Maddening Hex" not in got and "Relentless Hex" in got, sorted(set(got) ^ set(unmet(curse=True))))
    prev = await get_prev(PREV_TEXT); await prev.evaluate(JS_BUILD, ["Warlock", LV, "The Fiend"])
    was = await prev.evaluate(JS_WARNED, "#wiz-optfeats")
    check("control: the 2.181.0 build marked the level prerequisite only", was == sorted(n for n, p in rows.items() if p.get("level", 0) > LV) and "Agonizing Blast" not in was, sorted(set(was) ^ set(n for n, p in rows.items() if p.get("level", 0) > LV)))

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

# ---- the choices of a background (2.180.0) ---------------------------------------------------------------------------
JS_BGOWN = r"""(name) => { wizStep = 5; renderWizStep(); $("wiz-bg").value = name; $("wiz-bg").dispatchEvent(new Event("change", {bubbles:true}));
  const sk = c => (SKILLS.find(s => s[0] === c.value) || [0, c.value])[1].toLowerCase();
  return {set: $("bg-toolset") ? [...$("bg-toolset").options].map(o => o.value).filter(Boolean) : null,
    tools: [...document.querySelectorAll(".bg-tool")].map(s => [...s.options].map(o => o.value).filter(Boolean)),
    skills: [...document.querySelectorAll(".bg-skill-cb")].map(sk), off: [...document.querySelectorAll(".bg-skill-cb")].filter(c => c.disabled).map(sk),
    on: [...document.querySelectorAll(".bg-skill-cb:checked")].map(sk), hint: ($("bg-skill-hint")||{}).textContent || "", langs: [...document.querySelectorAll(".bg-lang")].map(s => s.value)}; }"""
JS_BGSET = r"""([sel, i, val]) => { const e = document.querySelectorAll(sel)[i]; if(!e) return false; if(e.type === "checkbox") e.checked = val; else e.value = val; e.dispatchEvent(new Event("change", {bubbles:true})); return true; }"""
JS_BGTICK = r"""(names) => { names.forEach(n => { const c = [...document.querySelectorAll(".bg-skill-cb")].find(x => (SKILLS.find(s => s[0] === x.value) || [0, ""])[1].toLowerCase() === n); if(c && !c.disabled){ c.checked = true; c.dispatchEvent(new Event("change", {bubbles:true})); } }); }"""
JS_BGSHEET = r"""() => { const open = $("toolmodal").classList.contains("open"), rows = [...document.querySelectorAll("#tool-list > div")].map(d => ({label: d.querySelector("span").textContent, opts: [...d.querySelectorAll("option")].map(o => o.value), off: [...d.querySelectorAll("option:disabled")].map(o => o.value)}));
  const o = {tools: $("proficiencies").value.split("\n").filter(l => /^Tools:/.test(l)), skillLine: $("proficiencies").value.split("\n").filter(l => /^Skills:/.test(l)), skills: SKILLS.filter(([k]) => $("skp-" + k).checked).map(s => s[1].toLowerCase()),
    saved: charBgChoices, open, rows: open ? rows : []}; return o; }"""
JS_BGDONE = r"""() => { const had = $("toolmodal").classList.contains("open"); if(had) applyToolChoices(); return $("proficiencies").value.split("\n").filter(l => /^Tools:/.test(l)); }"""
JS_BGNEW = r"""([cls, bg]) => { characterCreated = false; charClasses = []; charBgChoices = null; charRaceChoices = null; preparedByInst = [{}]; spellEntriesByInst = [defaultSpellEntries()]; genSpells = {}; wizSpells = {}; genTicks = []; genProf = [];
  $("features").value = ""; $("proficiencies").value = ""; $("classlevel").value = ""; $("background").value = ""; $("race").value = ""; $("toolmodal").classList.remove("open");
  document.querySelectorAll('#skills input[type="checkbox"]').forEach(c => { c.checked = false; });
  openWizard(); wizStep = 2; renderWizStep(); wizClasses.length = 0; addClassToBuild(cls); wizClasses[0].level = 1; syncBuildToSheet(); renderBuilder();
  if(bg){ wizStep = 5; renderWizStep(); $("wiz-bg").value = bg; $("wiz-bg").dispatchEvent(new Event("change", {bubbles:true})); } }"""

async def run_backgrounds(page, get_prev, html):
    old = await get_prev(PREV_BG); kinds = await page.evaluate('() => ({gaming: FC_LISTS["@gaming"](), instrument: DATA.toolCats.instrument, artisan: DATA.toolCats.artisan})')
    baked = await page.evaluate("() => DATA.backgrounds.map(b => b.name)")
    items = json.loads((DATA_DIR / "items.json").read_text(encoding="utf-8"))["item"]
    gs = sorted({i["name"] for i in items if str(i.get("type", "")).split("|")[0] == "GS" and not is_2024(i)})
    check("the gaming sets of the builder = the 2014 gaming sets of items.json", sorted(kinds["gaming"]) == gs and len(gs) >= 4, (kinds["gaming"], gs))

    # -- the tool set of a House Agent: one house, and only its tools --
    sets = expected_bg_tool_sets(html)["House Agent"]["sets"]; named = sorted({t for _, ts in sets for t in ts if "of your choice" not in t}); bad = []
    for house, tools in sets:
        await page.evaluate(JS_BGNEW, ["Fighter", "House Agent"]); await page.evaluate(JS_BGSET, ["#bg-toolset", 0, house]); p = await page.evaluate(JS_BGOWN, "House Agent")
        want_slots = [sorted(kinds["gaming" if "gaming" in t else "instrument"]) for t in tools if "of your choice" in t]
        picks = [s[1] for s in p["tools"]]
        for i, v in enumerate(picks): await page.evaluate(JS_BGSET, [".bg-tool", i, v])
        r = await page.evaluate("() => { createCharacter(); return (" + JS_BGSHEET + ")(); }"); left = picks[:]
        line = "Tools: " + ", ".join(left.pop(0) if "of your choice" in t else t for t in tools) + " (House Agent)"
        if [sorted(s) for s in p["tools"]] != want_slots or r["tools"] != [line] or r["open"] or (r["saved"] or {}).get("toolSet") != house: bad.append((house, p["tools"], r))
    check(f"House Agent: each of the {len(sets)} houses gives its own tools and no other tool, and a gaming set or an instrument of the house is a pick", len(sets) == 13 and not bad, bad[:2])
    await old.evaluate(JS_BGNEW, ["Fighter", "House Agent"]); o = await old.evaluate("() => { createCharacter(); $('toolmodal').classList.remove('open'); return $('proficiencies').value; }")
    check("control: 2.179.0 has no house picker and gives the tools of each house", sum(1 for t in named if t in o) == len(named) and len(named) >= 14 and not await old.evaluate("() => !!document.getElementById('bg-toolset')"), o)
    await page.evaluate(JS_BGNEW, ["Fighter", "House Agent"]); r = await page.evaluate("() => { createCharacter(); return (" + JS_BGSHEET + ")(); }")
    check("House Agent with no house: one line that says so, and no tool of a house", len(r["tools"]) == 1 and "house" in r["tools"][0].lower() and not any(t in r["tools"][0] for t in named) and not r["open"], r)

    # -- a variant background has the fields of its parent --
    copies = {n: v for n, v in expected_bg_copies().items() if n in baked}; js = "() => DATA.backgrounds.map(b => [b.name, [(b.skills||[]).slice().sort(), ((b.prof||{}).tools||[]).map(t => t.toLowerCase()), (b.feature||{}).name || '', ((b.feature||{}).text || '').length, ((b.equip||{}).items||[]).length]])"
    new = dict(await page.evaluate(js)); was = dict(await old.evaluate(js)); bad = []
    for name, (skills, tools, feat) in copies.items():
        g = new[name]; named = [t for t in tools if t not in ANY_TEXT]
        if g[0] != skills or not all(any(t == x for x in g[1]) for t in named) or sum(1 for x in g[1] if "of your choice" in x and "choose" not in x) != sum(1 for t in tools if t in ANY_TEXT) or g[2] != feat or g[3] < 80 or g[4] < 1: bad.append((name, g, [skills, tools, feat]))
    empty = [n for n in copies if was[n][0] == [] and was[n][2] == "" and was[n][4] == 0]
    check(f"each variant background has the skills and the tools of its parent, its own feature with text, and equipment ({len(copies)} variants); control: 2.179.0 has {len(empty)} of them with no feature and no equipment",
          len(copies) >= 11 and not bad and len(empty) >= 10, (bad[:2], empty))
    raw = json.loads((DATA_DIR / "backgrounds.json").read_text(encoding="utf-8"))
    js = "(raw) => { const o = {}; ['PHB', 'EGW'].forEach(src => etBackgrounds(raw, src).forEach(b => { o[b.name] = [(b.skills||[]).slice().sort(), ((b.prof||{}).tools||[]).length, (b.feature||{}).name || '', ((b.equip||{}).items||[]).length]; })); return o; }"
    ld = await page.evaluate(js, raw); lo = await old.evaluate(js, raw)
    lbad = [(n, ld.get(n), new[n]) for n in copies if n in ld and (ld[n][0] != new[n][0] or ld[n][1] != len(new[n][1]) or ld[n][2] != new[n][2] or ld[n][3] != new[n][4])]
    check("the loader for a 5eTools server gives each variant the same skills, tools, feature and equipment as the baked data; control: the loader of 2.179.0 gives none",
          sum(1 for n in copies if n in ld) >= 11 and not lbad and all(lo[n][0] == [] and lo[n][2] == "" for n in copies if n in lo and not n.startswith("Variant Guild")), lbad[:2])
    await page.evaluate(JS_BGNEW, ["Fighter", "Variant Noble (Knight)"]); r = await page.evaluate("() => { createCharacter(); const o = (" + JS_BGSHEET + ")(); $('toolmodal').classList.remove('open'); o.feat = /Retainers \\(Variant Noble \\(Knight\\)\\)\\./.test($('features').value); return o; }")
    await old.evaluate(JS_BGNEW, ["Fighter", "Variant Noble (Knight)"]); o = await old.evaluate("() => { createCharacter(); $('toolmodal').classList.remove('open'); return [SKILLS.filter(([k]) => $('skp-' + k).checked).length, $('proficiencies').value.split('\\n').filter(l => /^Tools:/.test(l)).length]; }")
    check("Variant Noble (Knight) on the sheet: History and Persuasion, the gaming set of a Noble, and the Retainers feature; control: 2.179.0 gives no skill and no tool",
          sorted(r["skills"]) == ["history", "persuasion"] and r["feat"] and len(r["tools"]) == 1 and o == [0, 0], (r, o))

    # -- skills a background lets the player pick --
    exp = expected_bg_skill_choices(); mine = {n: v for n, v in exp.items() if n in baked and n != "Custom Background"}; bad = []; obad = []
    for name, (count, frm) in mine.items():
        await page.evaluate(JS_BGNEW, ["Fighter", name]); p = await page.evaluate(JS_BGOWN, name)
        await page.evaluate(JS_BGTICK, frm[:count]); p2 = await page.evaluate(JS_BGOWN, name)
        r = await page.evaluate("() => { createCharacter(); const o = (" + JS_BGSHEET + ")(); $('toolmodal').classList.remove('open'); return o; }")
        if (sorted(p["skills"]) != frm or p["on"] or sorted(p2["on"]) != frm[:count] or sorted(p2["off"]) != frm[count:] or f"({count}/{count} chosen)" not in p2["hint"]
                or not set(frm[:count]) <= set(r["skills"]) or set(frm[count:]) & set(r["skills"]) or r["skillLine"] or sorted((r["saved"] or {}).get("skills") or []) != sorted(await page.evaluate("(n) => n.map(x => SKILL_KEY[x] || x)", frm[:count]))):
            bad.append((name, p, p2, r))
        await old.evaluate(JS_BGNEW, ["Fighter", name]); o = await old.evaluate("() => { const has = !!document.querySelector('.bg-skill-cb'); createCharacter(); $('toolmodal').classList.remove('open'); return [has, $('proficiencies').value.split('\\n').filter(l => /^Skills: choose/.test(l)).length]; }")
        if o != [False, 1]: obad.append((name, o))
    check(f"each background with a skill list asks for its picks, stops at the number of the data, and ticks the picks ({len(mine)} backgrounds)", len(mine) >= 7 and not bad, bad[:1])
    check("control: 2.179.0 has no picker and leaves a \"Skills: choose N\" line", not obad, obad)
    await page.evaluate(JS_BGNEW, ["Wizard", ""]); await page.evaluate("() => { wizStep = 3; renderWizStep(); }")
    await page.evaluate("() => { ['arcana', 'investigation'].forEach(n => { const c = [...document.querySelectorAll('.wiz-skill-cb')].find(x => x.value === n); c.checked = true; c.dispatchEvent(new Event('change', {bubbles:true})); }); }")
    p = await page.evaluate(JS_BGOWN, "Cloistered Scholar")
    check("a skill the class took is not a background pick (a wizard with Arcana, Cloistered Scholar)", p["off"] == ["arcana"] and sorted(p["skills"]) == ["arcana", "nature", "religion"], p)
    await page.evaluate(JS_BGTICK, ["religion"]); r = await page.evaluate("() => { createCharacter(); const o = (" + JS_BGSHEET + ")(); o.ticks = genTicks.slice(); return o; }")
    check("the pick is ticked with the class skills and the fixed skill of the background", sorted(r["skills"]) == ["arcana", "history", "investigation", "religion"] and "skp-religion" in r["ticks"], r)
    e = await page.evaluate("() => { openWizard(); wizStep = 3; renderWizStep(); const cls = [...document.querySelectorAll('.wiz-skill-cb:checked')].map(c => c.value); return cls; }"); p = await page.evaluate(JS_BGOWN, "Cloistered Scholar")
    check("Edit Character: the pick shows on the Background step, and the class step does not count it as a class skill", "religion" not in e and p["on"] == ["religion"], (e, p))
    await page.evaluate(JS_BGSET, [".bg-skill-cb:checked", 0, False]); await page.evaluate(JS_BGTICK, ["nature"]); r = await page.evaluate("() => { createCharacter(); return (" + JS_BGSHEET + ")(); }")
    check("a changed pick: the old skill is not ticked, the new one is", "religion" not in r["skills"] and "nature" in r["skills"] and (r["saved"] or {}).get("skills") == ["nature"], r)

    # -- tools a background lets the player pick --
    slots = expected_bg_tool_slots(); got = await page.evaluate("() => DATA.backgrounds.filter(b => !BG_TOOL_SETS[b.name]).map(b => [b.name, bgToolGrants(b, '').map(g => [g.kinds.slice().sort(), g.names.map(n => n.toLowerCase()).sort()]).sort()])")
    seen = [n for n, _ in got if n in slots]; bad = [(n, g, slots.get(n, [])) for n, g in got if n != "Custom Background" and json.dumps(sorted(g)) != json.dumps(slots.get(n, []))]
    check(f"each background asks for the tools its data lets the player pick: the kinds, the named tools and the number ({len(seen)} backgrounds compared, {sum(1 for n in seen if slots[n])} with a pick)", len(seen) >= 30 and not bad, bad[:3])
    await page.evaluate(JS_BGNEW, ["Fighter", "Far Traveler"]); p = await page.evaluate(JS_BGOWN, "Far Traveler")
    check("Far Traveler: one pick that offers each musical instrument and each gaming set", len(p["tools"]) == 1 and sorted(p["tools"][0]) == sorted(kinds["instrument"] + kinds["gaming"]), p)
    await page.evaluate(JS_BGSET, [".bg-tool", 0, "Dragonchess Set"]); r = await page.evaluate("() => { createCharacter(); return (" + JS_BGSHEET + ")(); }")
    check("the sheet gets the picked tool and no \"choose 1 (…)\" text, and the dialog does not open", r["tools"] == ["Tools: Dragonchess Set (Far Traveler)"] and not r["open"], r)
    await old.evaluate(JS_BGNEW, ["Fighter", "Far Traveler"]); o = await old.evaluate("() => { createCharacter(); const open = $('toolmodal').classList.contains('open'), rows = [...document.querySelectorAll('#tool-list span')].map(s => s.textContent); if(open) applyToolChoices(); return [open, rows, $('proficiencies').value.split('\\n').filter(l => /^Tools:/.test(l))]; }")
    check("control: 2.179.0 asks only for an instrument and leaves \"choose 1 (…)\" on the sheet", o[0] and o[1] == ["Musical instrument"] and "choose 1 (" in o[2][0] and "Gaming Set" in o[2][0], o)
    await page.evaluate(JS_BGNEW, ["Fighter", "Urban Bounty Hunter"]); p = await page.evaluate(JS_BGOWN, "Urban Bounty Hunter"); await page.evaluate(JS_BGSET, [".bg-tool", 0, "Lute"])
    off = await page.evaluate("() => [...document.querySelectorAll('.bg-tool')[1].options].filter(o => o.disabled).map(o => o.value)")
    check("Urban Bounty Hunter: two picks, and an instrument in one pick closes the instruments of the other (one of each kind)", len(p["tools"]) == 2 and sorted(off) == sorted(kinds["instrument"]), (len(p["tools"]), off[:5]))
    r = await page.evaluate("() => { createCharacter(); return (" + JS_BGSHEET + ")(); }"); done = await page.evaluate(JS_BGDONE)
    check("one pick of two: the sheet keeps the other one open, and the dialog after the build asks for it with the kinds that are left",
          r["tools"] == ["Tools: Lute, choose 1 (Gaming Set, Thieves' Tools) (Urban Bounty Hunter)"] and r["open"] and len(r["rows"]) == 1 and sorted(r["rows"][0]["opts"]) == sorted(kinds["gaming"] + ["Thieves' Tools"]) and not r["rows"][0]["off"]
          and len(done) == 1 and "choose" not in done[0] and done[0].startswith("Tools: Lute, "), (r, done))

    # -- the picks stay through a step change, a save and an Edit --
    await page.evaluate(JS_BGNEW, ["Fighter", "House Agent"]); await page.evaluate(JS_BGSET, ["#bg-toolset", 0, "Deneith"]); await page.evaluate(JS_BGSET, [".bg-tool", 0, "Dragonchess Set"])
    p = await page.evaluate("() => { wizStep = 4; renderWizStep(); wizStep = 5; renderWizStep(); return [$('bg-toolset').value, document.querySelector('.bg-tool').value]; }")
    check("a step change keeps the house and its tool pick", p == ["Deneith", "Dragonchess Set"], p)
    r = await page.evaluate("() => { createCharacter(); const d = JSON.parse(JSON.stringify(collect())); applyAll(d); openWizard(); createCharacter(); return (" + JS_BGSHEET + ")(); }")
    check("after a save, a load and an Edit with no visit to the Background step, the sheet holds the same tools", r["tools"] == ["Tools: Dragonchess Set, Vehicles (land) (House Agent)"] and (r["saved"] or {}).get("toolSet") == "Deneith" and not r["open"], r)
    p = await page.evaluate("() => { openWizard(); wizStep = 5; renderWizStep(); return [$('bg-toolset').value, document.querySelector('.bg-tool').value]; }")
    await page.evaluate(JS_BGSET, ["#bg-toolset", 0, "Cannith"]); r = await page.evaluate("() => { createCharacter(); return (" + JS_BGSHEET + ")(); }")
    check("Edit Character shows the house and the pick, and a new house replaces the tools", p == ["Deneith", "Dragonchess Set"] and r["tools"] == ["Tools: Alchemist's Supplies, Tinker's Tools (House Agent)"], (p, r))
    js = """() => { const s = [...document.querySelectorAll('.bg-lang')]; s[0].value = 'Elvish'; s[0].dispatchEvent(new Event('change', {bubbles:true})); s[1].value = 'Dwarvish'; s[1].dispatchEvent(new Event('change', {bubbles:true}));
      wizStep = 4; renderWizStep(); wizStep = 5; renderWizStep(); return [...document.querySelectorAll('.bg-lang')].map(x => x.value); }"""
    await page.evaluate(JS_BGNEW, ["Fighter", "Sage"]); p = await page.evaluate(js); await old.evaluate(JS_BGNEW, ["Fighter", "Sage"]); o = await old.evaluate(js)
    check("a step change keeps the language picks of a background; control: 2.179.0 loses them", p == ["Elvish", "Dwarvish"] and o == ["", ""], (p, o))
    await old.evaluate(JS_BGNEW, ["Fighter", "House Agent"]); hero = json.loads(await old.evaluate("() => { createCharacter(); $('toolmodal').classList.remove('open'); return JSON.stringify(collect()); }"))
    r = await page.evaluate("(d) => { applyAll(d); openWizard(); wizStep = 5; renderWizStep(); const s = $('bg-toolset'), was = s.value; s.value = 'Sivis'; s.dispatchEvent(new Event('change', {bubbles:true})); createCharacter(); const o = (" + JS_BGSHEET + ")(); o.was = was; return o; }", hero)
    check("a House Agent of 2.179.0, loaded and edited: the house is asked, and its two tools replace the long list", r["was"] == "" and r["tools"] == ["Tools: Calligrapher's Supplies, Forgery Kit (House Agent)"], r)

    # -- the same scan serves the dialog after the build: a race's list, and a class pick that is not complete --
    dwarf = [x for x in json.loads((DATA_DIR / "races.json").read_text(encoding="utf-8"))["race"] if x["name"] == "Dwarf" and not is_2024(x)][0]["toolProficiencies"][0]["choose"]["from"]
    await page.evaluate(JS_BGNEW, ["Fighter", ""]); r = await page.evaluate("() => { $('wiz-race').value = 'Dwarf (Hill)'; wizStep = 0; renderWizStep(); createCharacter(); return (" + JS_BGSHEET + ")(); }"); done = await page.evaluate(JS_BGDONE)
    check("a hill dwarf: the dialog offers the three tools of the race, none closed, and the sheet gets one of them",
          r["open"] and len(r["rows"]) == 1 and sorted(x.lower() for x in r["rows"][0]["opts"]) == sorted(dwarf) and not r["rows"][0]["off"] and len(done) == 1 and "choose" not in done[0] and done[0].split(": ")[1].split(" (")[0].lower() in dwarf, (r, done))
    js = """() => { const s = document.querySelectorAll('.wiz-pend-tool'), n = s.length; s[0].value = 'Lute'; s[0].dispatchEvent(new Event('change', {bubbles:true})); createCharacter();
      const open = $('toolmodal').classList.contains('open'), rows = document.querySelectorAll('#tool-list select').length; if(open) applyToolChoices(); return [n, open, rows, $('proficiencies').value.split('\\n').filter(l => /^Tools:/.test(l))]; }"""
    await page.evaluate(JS_BGNEW, ["Bard", ""]); r = await page.evaluate(js); await old.evaluate(JS_BGNEW, ["Bard", ""]); o = await old.evaluate(js)
    check("a bard with one instrument of three picked: the dialog asks for the other two; control: 2.179.0 gives one instrument",
          r[0] == 3 and r[1] and r[2] == 2 and len(r[3]) == 1 and len(r[3][0].split(",")) == 3 and "of your choice" not in r[3][0] and o[1] is False and o[3] == ["Tools: Lute (Bard)"], (r, o))
    await page.evaluate("() => { $('toolmodal').classList.remove('open'); closeWizard(); }")

async def run_migrate(page, base):
    """characters saved by the BASE build, loaded by this build (applyAll): the marks an older build left are cleaned once"""
    async def old(cls, lvl, sub):
        await base.evaluate(JS_BUILD, [cls, lvl, sub]); return await base.evaluate("() => { createCharacter(); return JSON.stringify(collect()); }")
    cleric = json.loads(await old("Cleric", 1, "Life Domain"))
    check("old cleric carries 10 prepared marks and no revision", len(cleric["preparedByInst"][0]) == 10 and "grantRev" not in cleric, list(cleric["preparedByInst"][0]))
    r = await page.evaluate("(d) => { applyAll(d); $('score-wis').value = 16; compute(); updatePrepState(0); return {marks: Object.keys(preparedByInst[0]), count: (sEl(0,'prepcount')||{}).innerText, rev: collect().grantRev, always: [...alwaysPreparedNames('Cleric')]}; }", cleric)
    check("loaded: marks gone, the 2 domain spells free, nothing counted", r["marks"] == [] and re.match(r"0 / \d+ \+2 free", r["count"] or "") and r["rev"] == GRANT_REV and len(r["always"]) == 2, r)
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

# ---- text that older builds left on a character (2.183.0) ---------------------------------------------------------------
def bg_choose_lists():
    """{background: (count, [language])}: the 2014 backgrounds whose data gives a list to pick from. Builds before 2.176.0 wrote
       the list on the sheet as text ("choose 1 (Elvish, Giant, Other)"). "other" is the language of the printed Languages line."""
    other = expected_bg_languages()["other"]; names = {l["name"].lower(): l["name"] for l in json.loads((DATA_DIR / "languages.json").read_text(encoding="utf-8"))["language"]}; out = {}
    for b in json.loads((DATA_DIR / "backgrounds.json").read_text(encoding="utf-8"))["background"]:
        if is_2024(b): continue
        for lp in b.get("languageProficiencies") or []:
            frm = [str(x).lower() for x in ((lp.get("choose") or {}).get("from") or [])]
            if frm: out[b["name"]] = (int(lp["choose"].get("count", 1)), sorted(other[b["name"]] if x == "other" else names[x] for x in frm))
    return out

def race_other_text():
    """{race: the printed Languages trait} for each 2014 race whose data has a language it does not name ("other": true)"""
    out = {}
    def trait(e):
        if isinstance(e, dict):
            if str(e.get("name", "")).rstrip(":") in ("Languages", "Language"): return _strip_tags(json.dumps(e.get("entries") or e.get("entry") or "", ensure_ascii=False))
            for v in e.values():
                t = trait(v)
                if t: return t
        elif isinstance(e, list):
            for v in e:
                t = trait(v)
                if t: return t
        return ""
    for r in json.loads((DATA_DIR / "races.json").read_text(encoding="utf-8"))["race"]:
        if not is_2024(r) and (r.get("languageProficiencies") or [{}])[0].get("other"): out.setdefault(r["name"], trait(r.get("entries", [])))
    return out

JS_OLDNEW = r"""([cls, lvl, sub, race, bg, tce]) => { characterCreated = false; charClasses = []; preparedByInst = [{}]; spellEntriesByInst = [defaultSpellEntries()]; genSpells = {}; wizSpells = {};
  if(typeof optFeats !== "undefined") optFeats = []; if(typeof charBgChoices !== "undefined") charBgChoices = null; if(typeof charRaceChoices !== "undefined") charRaceChoices = null; charCustomBg = null;
  if(typeof charLangDue !== "undefined") charLangDue = null; asiChoices = [];
  $("features").value = ""; $("proficiencies").value = ""; $("classlevel").value = ""; $("race").value = ""; $("background").value = ""; $("wiz-race").value = ""; $("wiz-bg").value = "";
  tceOff = tce || {};   // {"origin-lang": true} = Tasha's custom languages off: the race keeps the languages of its data
  document.querySelectorAll(".wiz-skill-cb, .bg-skill-cb, .rc-skill-cb, .cbg-skill-cb").forEach(c => { c.checked = false; });
  openWizard(); wizStep = 2; renderWizStep(); wizClasses.length = 0; addClassToBuild(cls); wizClasses[0].level = lvl; if(sub) wizClasses[0].sub = sub; syncBuildToSheet(); renderBuilder();
  if(race){ $("wiz-race").value = race; wizStep = 0; renderWizStep(); }
  if(bg){ wizStep = 5; renderWizStep(); $("wiz-bg").value = bg; $("wiz-bg").dispatchEvent(new Event("change", {bubbles:true})); }
  createCharacter(); if($("toolmodal")) $("toolmodal").classList.remove("open"); if(typeof toolPickMatches !== "undefined") toolPickMatches = [];
  return JSON.stringify(collect()); }"""
JS_SHEET = r"""() => { const blocks = _splitBlocks($("features").value), flag = $("decisions-flag"), asi = $("asi-flag"), c = collect();
  return {lang: ($("proficiencies").value.split("\n").find(l => /^\s*Languages:/i.test(l)) || "").replace(/^\s*Languages:\s*/i, ""), prof: $("proficiencies").value, features: $("features").value, blocks, gen: genFeatures.slice(),
    rev: c.grantRev, due: c.langDue || null, flag: flag.style.display === "none" ? "" : flag.textContent, step: flag.style.display === "none" ? null : +flag.dataset.step,
    asi: asi.style.display === "none" ? "" : asi.textContent, status: $("status").textContent, slots: asiChoices.map(s => ({feat: s.feat || "", ask: s.askPicks || 0, done: asiSlotComplete(s)}))}; }"""
JS_OLDLOAD = "(d) => { applyAll(JSON.parse(d)); return (" + JS_SHEET + ")(); }"
TITLE_ONLY = re.compile(r"^(.+) \((.+) (\d+)\)\.$")   # a card with a title and no text

async def run_oldtext(page, base, get_prev):
    """Characters that older builds made, loaded by this build. The text those builds left is repaired one time (grantRev 3)."""
    ctl = await get_prev(PREV_OLD)
    async def old(pg, *a): return await pg.evaluate(JS_OLDNEW, list(a))
    async def load(pg, d): return await pg.evaluate(JS_OLDLOAD, d if isinstance(d, str) else json.dumps(d))
    lang_of = lambda d: next((l for l in json.loads(d)["proficiencies"].split("\n") if l.startswith("Languages:")), "")

    # 1. a background's list, written as text on the Languages line by builds before 2.176.0
    lists = bg_choose_lists(); seen = 0; bad = []
    for bg, (count, names) in sorted(lists.items()):
        d = await old(base, "Barbarian", 1, "", "", bg, None); was = lang_of(d)
        if not re.search(r"choose \d+ \(", was): bad.append((bg, "the old build wrote no list", was)); continue
        r = await load(page, d); seen += 1
        if re.search(r"choose|of your choice|Other", r["lang"]) or (r["due"] or {}).get("bg") != count or bg not in r["flag"] or r["step"] != 5 or r["rev"] != GRANT_REV: bad.append((bg, r["lang"], r["due"], r["flag"], r["step"])); continue
        await page.evaluate("() => $('decisions-flag').click()")   # the banner opens the builder on the Background step, with the picker of the list
        got = await page.evaluate("() => ({step: wizStep, opts: [...document.querySelectorAll('.bg-lang')].map(s => [...s.options].map(o => o.value).filter(Boolean)), bg: $('wiz-bg').value})")
        mine = [o for o in got["opts"] if sorted(o) == names]
        if got["step"] != 5 or got["bg"] != bg or len(mine) != count: bad.append((bg, "picker", got)); continue
        r2 = await page.evaluate("(names) => { const s = [...document.querySelectorAll('.bg-lang')].filter(x => !x.value && [...x.options].some(o => o.value === names[0])); s.forEach((x, i) => { x.value = names[i]; x.dispatchEvent(new Event('change', {bubbles:true})); }); createCharacter(); if($('toolmodal')) $('toolmodal').classList.remove('open'); return (" + JS_SHEET + ")(); }", names)
        if not all(n in [x.strip() for x in r2["lang"].split(",")] for n in names[:count]) or r2["due"] is not None or bg in r2["flag"]: bad.append((bg, "after the pick", r2["lang"], r2["due"], r2["flag"]))
    check(f"a background's list that an older build wrote as text: the text goes, the banner names the pick, its click opens the picker of the 5etools list, and the pick lands on the line ({seen} backgrounds)", seen == len(lists) >= 8 and not bad, bad[:4])
    golgari = await old(base, "Barbarian", 1, "", "", "Golgari Agent", None)
    c = await load(ctl, golgari)
    check("control: 2.182.0 leaves the list on the line and shows no banner for it", "choose 1 (Elvish, Giant, Other)" in c["lang"] and "Golgari" not in c["flag"], (c["lang"], c["flag"]))
    await load(page, golgari)
    r = await page.evaluate("() => { openWizard(); createCharacter(); if($('toolmodal')) $('toolmodal').classList.remove('open'); return (" + JS_SHEET + ")(); }")
    check("the banner stays when the builder runs with the Background step not opened", (r["due"] or {}).get("bg") == 1 and "Golgari Agent: 1 language to choose" in r["flag"] and "choose" not in r["lang"], (r["due"], r["flag"], r["lang"]))
    r = await page.evaluate("() => { openWizard(); wizStep = 5; renderWizStep(); const n = document.querySelectorAll('.bg-lang').length; createCharacter(); if($('toolmodal')) $('toolmodal').classList.remove('open'); return Object.assign((" + JS_SHEET + ")(), {n}); }")
    check("the banner stays when the picker opened and stayed empty", r["n"] == 1 and (r["due"] or {}).get("bg") == 1 and "Golgari Agent" in r["flag"], (r["n"], r["due"], r["flag"]))
    j = json.loads(golgari); j["created"] = False; r = await load(page, j)
    check("a sheet that the builder did not make keeps such text (no builder has its pick)", "choose 1 (Elvish, Giant, Other)" in r["lang"] and r["due"] is None, (r["lang"], r["due"]))
    j = json.loads(golgari); j["proficiencies"] = j["proficiencies"].replace("choose 1 (Elvish, Giant, Other)", "Common, choose 1 (Abyssal, Giant), Elvish"); r = await load(page, j)
    toks = await page.evaluate("() => { addLanguages(['Dwarvish']); return sheetLanguages(); }")
    check("text that the background does not own stays whole, also when a language joins the line", toks == ["Common", "choose 1 (Abyssal, Giant)", "Elvish", "Dwarvish"] and r["due"] is None, (toks, r["due"]))

    # 2. "Other": a race of builds before 2.176.0, with the custom languages of Tasha's off
    texts = race_other_text(); loaded = await base.evaluate("() => DATA.races.filter(r => ((r.prof||{}).languages||[]).some(s => /^other$/i.test(s))).map(r => r.name)"); seen = 0; bad = []
    for race in loaded:
        d = await old(base, "Barbarian", 1, "", race, "", {"origin-lang": True}); was = lang_of(d)
        if "Other" not in was: bad.append((race, "the old build wrote no Other", was)); continue
        r = await load(page, d); got = [x.strip() for x in r["lang"].split(",")]; base_race = race.split(" (")[0]; seen += 1
        new = [x for x in got if x not in [y.strip() for y in was.replace("Languages:", "").split(",")]]
        if "Other" in got or len(new) != 1 or not re.search(r"\b" + re.escape(new[0]) + r"\b", texts.get(base_race, "")) or new[0] == "Common": bad.append((race, was, r["lang"], texts.get(base_race, "")[:80]))
    check(f"\"Other\" on the Languages line becomes the language that the race's printed Languages trait names ({seen} races: {', '.join(loaded)})", seen == len(loaded) >= 5 and not bad, bad[:4])
    kal = await old(base, "Barbarian", 1, "", "Kalashtar", "", {"origin-lang": True}); c = await load(ctl, kal)
    check("control: 2.182.0 leaves \"Other\" on the line", "Other" in c["lang"], c["lang"])
    legacy = await base.evaluate("() => { $('proficiencies').value = ''; applyRace('Kalashtar'); const l = $('proficiencies').value.split('\\n').find(x => /^Languages:/.test(x)); $('proficiencies').value = ''; return l; }")   # the line of a race that the old build applied with no picks
    j = json.loads(kal); j["proficiencies"] = "\n".join(legacy if l.startswith("Languages:") else l for l in j["proficiencies"].split("\n")); j["tceOff"] = {"origin-lang": True}; r = await load(page, j)
    check("a race's \"language of your choice\" text goes too, and the banner opens the Race step", "of your choice" in legacy and r["lang"] == "Common, Quori" and r["due"] == {"race": 1, "bg": 0} and "Kalashtar: 1 language to choose" in r["flag"] and r["step"] == 0, (legacy, r["lang"], r["due"], r["flag"], r["step"]))
    r = await page.evaluate("() => { $('decisions-flag').click(); const s = [...document.querySelectorAll('#wiz-race-choices .rc-lang[data-pick]')], st = wizStep; s.forEach(x => { x.value = 'Elvish'; x.dispatchEvent(new Event('change', {bubbles:true})); }); createCharacter(); if($('toolmodal')) $('toolmodal').classList.remove('open'); return Object.assign((" + JS_SHEET + ")(), {n: s.length, st}); }")
    check("the Race step has the picker, and the pick ends the banner", r["n"] == 1 and r["st"] == 0 and "Elvish" in r["lang"] and r["due"] is None and "Kalashtar" not in r["flag"], (r["n"], r["st"], r["lang"], r["due"], r["flag"]))

    # 3. the subclass cards with a title and no text (stubs of the 2024 class, written before 2.176.0)
    stubs = await base.evaluate("() => { const o = []; DATA.classes.forEach(c => (c.subclasses||[]).forEach(s => { const n = (s.features||[]).filter(f => !(f.text||'').trim() && (f.level||1) <= 3).length; if(n) o.push([c.name, s.name, n]); })); return o; }")
    seen = 0; bad = []; title = lambda b: b.split(" (")[0]
    for cls, sub, n in stubs:
        d = await old(base, cls, 3, sub, "", "", None); j = json.loads(d)
        before = [b.strip() for b in re.split(r"\n\n+", j["features"]) if b.strip()]; empty = [b for b in before if (m := TITLE_ONLY.match(b)) and m.group(2) == sub]
        if len(empty) != n: bad.append((sub, "the old build wrote", len(empty), "empty cards, the data has", n)); continue
        r = await load(page, d); seen += 1
        left = [b for b in r["blocks"] + r["gen"] if (m := TITLE_ONLY.match(b)) and m.group(2) == sub]
        if left or [title(b) for b in r["blocks"]] != [title(b) for b in before if b not in empty] or len(r["gen"]) != len(j["genFeatures"]) - n: bad.append((sub, left[:2], len(r["blocks"]), len(before), n))
    check(f"each empty subclass card of an older build goes, and each card with text stays in its place ({seen} subclasses, {sum(x[2] for x in stubs)} cards)", seen == len(stubs) >= 40 and not bad, bad[:4])
    life = await old(base, "Cleric", 3, "Life Domain", "", "", None); c = await load(ctl, life)
    check("control: 2.182.0 keeps the empty cards", sum(1 for b in c["blocks"] if (m := TITLE_ONLY.match(b)) and m.group(2) == "Life Domain") == 2, [b for b in c["blocks"] if TITLE_ONLY.match(b)])

    # 4. a feat's "choose" text (builds before 2.181.0): the text on the sheet shows that the pick is open
    f180 = await get_prev(PREV_FEAT)
    async def feat_old(name): await f180.evaluate(JS_FEATNEW, [4, True]); await f180.evaluate(JS_FEAT, [0, name]); return await f180.evaluate("() => { $('asimodal').classList.remove('open'); return JSON.stringify(collect()); }")
    for name, text in (("Linguist", "3 of your choice"), ("Prodigy", "Tools: 1 of your choice (Prodigy)"), ("Weapon Master", "Weapons: choose 4 (Weapon Master)")):
        d = await feat_old(name); was = json.loads(d)["proficiencies"]; r = await load(page, d); c = await load(ctl, d)
        check(f"{name} of an older build: its text goes, and the feat banner asks for the picks",
              text in was and not re.search(r"of your choice|choose \d", r["prof"]) and r["slots"] == [{"feat": name, "ask": 1, "done": False}] and "to assign" in r["asi"], (was[-90:], r["prof"][-90:], r["slots"], r["asi"][:40]))
        check(f"control: 2.182.0 keeps the text of {name}", text in c["prof"], c["prof"][-90:])
    for name in ("Skilled", "Skill Expert"):
        d = await feat_old(name); was = json.loads(d)["proficiencies"]; r = await load(page, d)
        check(f"{name} of an older build: the \"choose\" line of its skill pick goes, and the feat banner asks for the skill", re.search(r"choose \d", was) and not re.search(r"choose \d", r["prof"]) and r["slots"][0]["done"] is False and "to assign" in r["asi"], (was[-90:], r["prof"][-90:], r["slots"]))
    d = await feat_old("Linguist"); j = json.loads(d); j["proficiencies"] = j["proficiencies"].replace("Languages: 3 of your choice", "Languages: Elvish, Dwarvish, Giant"); r = await load(page, j)
    check("a feat whose text the player replaced by hand owes nothing", r["slots"] == [{"feat": "Linguist", "ask": 0, "done": True}] and r["lang"] == "Elvish, Dwarvish, Giant", (r["slots"], r["lang"]))
    d = await feat_old("Linguist"); await load(page, d)
    await page.evaluate(JS_FEAT, [0, "Linguist"])
    for i, n in enumerate(("Elvish", "Dwarvish", "Giant")): await page.evaluate(JS_FEATPICK, [0, "languages", i, n])
    r = await page.evaluate("() => { $('asimodal').classList.remove('open'); return (" + JS_SHEET + ")(); }")
    check("the feat dialog then takes the three picks of that Linguist", sorted(x.strip() for x in r["lang"].split(",")) == ["Dwarvish", "Elvish", "Giant"] and r["slots"][0]["done"] is True, (r["lang"], r["slots"]))

    # 5. the line of a "choose one" pick with no damage type (2.176.0 to 2.181.0)
    g181 = await get_prev(PREV_TEXT); per_kind = genie_types()["Genie's Wrath"][1]; bad = []   # {"Efreeti": "fire", …} from the printed feature
    for kind in sorted(per_kind):
        for lvl in (3, 6):
            await g181.evaluate(JS_BUILD, ["Warlock", lvl, "The Genie"]); await g181.evaluate(JS_CHOOSE, ["kind", kind])
            d = await g181.evaluate("() => { createCharacter(); return JSON.stringify(collect()); }")
            await page.evaluate(JS_BUILD, ["Warlock", lvl, "The Genie"]); await page.evaluate(JS_CHOOSE, ["kind", kind])
            want = await page.evaluate("() => { createCharacter(); return _splitBlocks($('features').value).filter(b => /^Genie Kind/.test(b)); }")
            r = await load(page, d); got = [b for b in r["blocks"] if b.startswith("Genie Kind")]; gen = [b for b in r["gen"] if b.startswith("Genie Kind")]
            if not (len(want) == 1 and got == want == gen and f"Damage type: {per_kind[kind]} (" in got[0] and [b for b in json.loads(d)["features"].split("\n\n") if b.startswith("Genie Kind")] == [f"Genie Kind: {kind} (The Genie 1)."]): bad.append((kind, lvl, got, want))
    check("a Genie Kind line of an older build gets the damage type of the kind, the same line that a new build writes (4 kinds, levels 3 and 6)", len(per_kind) == 4 and not bad, bad[:3])

    # 6. one time, and nothing for a character that this build made
    r1 = await load(page, golgari); again = await page.evaluate("() => { const j = () => { const d = collect(); delete d.savedAt; return JSON.stringify(d); }, d = j(); applyAll(JSON.parse(d)); return [d === j(), collect().grantRev]; }")
    check("the repair runs one time: a second load changes nothing", again == [True, GRANT_REV] and (r1["due"] or {}).get("bg") == 1, again)
    await page.evaluate(JS_BUILD, ["Cleric", 3, "Knowledge Domain"])   # its language and skill picks write one-line cards
    made = await page.evaluate(r"""() => { [...document.querySelectorAll("#wiz-pending select")].forEach(s => { const o = [...s.options].find(x => x.value && !x.disabled); if(o && !s.value){ s.value = o.value; s.dispatchEvent(new Event("change", {bubbles:true})); } });
      [...document.querySelectorAll("#wiz-pending select")].forEach(s => { const o = [...s.options].find(x => x.value && !x.disabled); if(o && !s.value){ s.value = o.value; s.dispatchEvent(new Event("change", {bubbles:true})); } });
      createCharacter(); if($('toolmodal')) $('toolmodal').classList.remove('open'); const d = collect(); return JSON.stringify(d); }""")
    j = json.loads(made); picks = [b for b in j["features"].split("\n\n") if (m := TITLE_ONLY.match(b.strip())) and m.group(2) == "Knowledge Domain"]
    j["grantRev"] = 2; r = await load(page, j)
    check("a character of this build keeps each line: the one-line cards of its subclass picks are not empty cards", len(picks) >= 1 and r["features"] == j["features"] and r["gen"] == j["genFeatures"] and r["prof"] == j["proficiencies"] and r["due"] is None and r["rev"] == GRANT_REV, (picks, r["features"] == j["features"], r["gen"] == j["genFeatures"], r["due"]))
    fresh = await page.evaluate("() => { applyAll(null); return collect().grantRev; }")
    check(f"a new sheet starts at revision {GRANT_REV}", fresh == GRANT_REV, fresh)

# ---- the feat dialog (2.181.0) -----------------------------------------------------------------------------------------
JS_FEATNEW = r"""([lvl, create]) => { characterCreated = false; charClasses = []; preparedByInst = [{}]; spellEntriesByInst = [defaultSpellEntries()]; genSpells = {}; wizSpells = {};
  if(typeof optFeats !== "undefined") optFeats = []; $("features").value = ""; $("proficiencies").value = ""; $("classlevel").value = ""; $("race").value = ""; $("wiz-race").value = ""; $("wiz-bg").value = "";
  $("asimodal").classList.remove("open"); openWizard(); wizStep = 2; renderWizStep(); wizClasses.length = 0; addClassToBuild("Fighter"); wizClasses[0].level = lvl; syncBuildToSheet(); renderBuilder();
  document.querySelectorAll(".wiz-skill-cb, .bg-skill-cb, .rc-skill-cb, .cbg-skill-cb").forEach(c => { c.checked = false; });   // the picks of the part before this one are not this character's
  if(create){ createCharacter(); $("toolmodal").classList.remove("open"); toolPickMatches = []; } return asiChoices.length; }"""
JS_FEAT = r"""([slot, feat]) => { if(!$("asimodal").classList.contains("open")) openAsiModal();
  const ty = document.querySelector(`#asi-list .asi-type-r[data-i="${slot}"][value="feat"]`); if(ty && !ty.checked){ ty.checked = true; ty.dispatchEvent(new Event("change", {bubbles:true})); }
  const r = [...document.querySelectorAll(`#asi-list .asi-feat-radio[data-i="${slot}"]`)].find(x => x.value === feat); if(!r) return false;
  r.checked = true; r.dispatchEvent(new Event("change", {bubbles:true})); return true; }"""
JS_FEATPICK = r"""([slot, kind, j, value]) => { const q = kind === "skill" ? `.asi-featskill[data-i="${slot}"][data-j="${j}"]` : kind === "abil" ? `.asi-featabil[data-i="${slot}"]` : `.asi-featpick[data-i="${slot}"][data-k="${kind}"][data-j="${j}"]`;
  const sel = document.querySelector("#asi-list " + q); if(!sel) return {ok:false, missing:true};
  const o = [...sel.options].find(x => x.value === value); if(!o || o.disabled) return {ok:false, disabled:!!(o && o.disabled)};
  sel.value = value; sel.dispatchEvent(new Event("change", {bubbles:true})); return {ok:true}; }"""
JS_FEATSTATE = r"""(slot) => { const s = asiChoices[slot], q = x => [...document.querySelectorAll("#asi-list " + x)], line = ($("proficiencies").value.split("\n").find(l => /^\s*Languages:/i.test(l)) || "");
  const one = x => ({k: x.dataset.k || "skill", j: +x.dataset.j, v: x.value, groups: [...x.querySelectorAll("optgroup")].map(g => g.label), opts: [...x.options].filter(o => o.value).map(o => o.value), off: [...x.options].filter(o => o.disabled).map(o => o.value),
    byGroup: Object.fromEntries([...x.querySelectorAll("optgroup")].map(g => [g.label, [...g.children].map(o => o.value)]))});
  return {complete: asiSlotComplete(s), prof: $("proficiencies").value, langs: line.replace(/^\s*Languages:\s*/i, "").split(",").map(x => x.trim()).filter(Boolean),
    labels: q(".asi-body").map(b => (b.querySelector("label")||{}).textContent).filter(Boolean),
    picks: q(`.asi-featpick[data-i="${slot}"]`).map(one), skills: q(`.asi-featskill[data-i="${slot}"]`).map(one),
    ticks: SKILLS.filter(([k]) => $("skp-"+k).checked).map(([k]) => k), exp: SKILLS.filter(([k]) => $("ske-"+k).checked).map(([k]) => k),
    slot: JSON.parse(JSON.stringify(s)), summary: $("asi-summary").textContent, pending: asiChoices.filter(x => !asiSlotComplete(x)).length}; }"""

def weapon_categories():
    """{weapon name: "simple" | "martial"} from the base items of the 2014 books"""
    out = {}
    for it in json.loads((DATA_DIR / "items-base.json").read_text(encoding="utf-8"))["baseitem"]:
        if it.get("weaponCategory") in ("simple", "martial") and not is_2024(it): out.setdefault(it["name"], it["weaponCategory"])
    return out

async def run_feats(page, get_prev, html):
    f14 = _feats2014(html); prev = await get_prev(PREV_FEAT)
    async def start(pg, lvl=4, create=True): return await pg.evaluate(JS_FEATNEW, [lvl, create])
    async def feat(pg, slot, name): return await pg.evaluate(JS_FEAT, [slot, name])
    async def pick(pg, slot, kind, j, value): return await pg.evaluate(JS_FEATPICK, [slot, kind, j, value])
    async def state(pg, slot=0): return await pg.evaluate(JS_FEATSTATE, slot)
    of = lambda st, k: [p for p in st["picks"] if p["k"] == k]
    no_text = lambda st: not re.search(r"of your choice|choose \d", st["prof"])

    # Linguist: three languages
    n = await start(page); await feat(page, 0, "Linguist"); st = await state(page)
    want = f14["Linguist"]["languageProficiencies"][0]["any"]; langs = of(st, "languages")
    check(f"Linguist: the dialog has {want} language selects with the two lists, and the slot is open until each one has a pick",
          n == 1 and len(langs) == want == 3 and all(p["groups"] == ["Standard languages", "GM approval"] for p in langs) and st["complete"] is False and no_text(st), [n, [p["groups"] for p in langs], st["complete"], st["prof"]])
    await pick(page, 0, "languages", 0, "Elvish"); await pick(page, 0, "languages", 1, "Dwarvish"); st = await state(page)
    again = await pick(page, 0, "languages", 2, "Elvish")
    check("Linguist: a language of one select is not offered again in the others", st["complete"] is False and {"Elvish", "Dwarvish"} <= set(of(st, "languages")[2]["off"]) and again == {"ok": False, "disabled": True}, [of(st, "languages")[2]["off"], again])
    await pick(page, 0, "languages", 2, "Giant"); st = await state(page)
    check("Linguist: the Languages line holds the three picks one time each, with no \"of your choice\" text", st["complete"] is True and sorted(st["langs"]) == ["Dwarvish", "Elvish", "Giant"] and no_text(st), [st["langs"], st["complete"]])
    await pick(page, 0, "languages", 0, "Orc"); st = await state(page)
    check("Linguist: a pick that changes takes the old language off the line", sorted(st["langs"]) == ["Dwarvish", "Giant", "Orc"], st["langs"])
    await feat(page, 0, "Alert"); st = await state(page)
    check("another feat in the slot takes the three languages back", st["langs"] == [] and st["slot"].get("gave") is None, [st["langs"], st["slot"].get("gave")])
    await start(prev); await feat(prev, 0, "Linguist"); p = await state(prev)
    check("control: 2.180.0 has no language select for Linguist, writes \"3 of your choice\" and calls the slot complete", p["picks"] == [] and p["langs"] == ["3 of your choice"] and p["complete"] is True, [p["picks"], p["langs"], p["complete"]])

    # Prodigy: a skill, a tool, a language, and Expertise in a skill the character has
    await start(page); await feat(page, 0, "Prodigy"); st = await state(page); src = f14["Prodigy"]
    check("Prodigy: the dialog asks for the skill, the language, the tool and the Expertise that feats.json gives",
          src["languageProficiencies"] == [{"any": 1}] and src["toolProficiencies"] == [{"any": 1}] and src["expertise"] == [{"anyProficientSkill": 1}]
          and [len(of(st, k)) for k in ("languages", "tools", "expertise")] == [1, 1, 1] and len(st["skills"]) == 1 and no_text(st), [st["labels"], st["prof"]])
    tools = of(st, "tools")[0]; all_tools = sorted(await page.evaluate("() => DATA.tools.slice()"))
    check("Prodigy: the tool select offers each tool of the data by kind, and the two kinds of vehicle",
          tools["groups"] == ["Tools", "Artisan's tools", "Musical instrument", "Gaming set"] and sorted(set(tools["opts"]) - {"Vehicles (land)", "Vehicles (water)"}) == all_tools and {"Vehicles (land)", "Vehicles (water)"} <= set(tools["opts"]), tools["groups"])
    check("Prodigy: Expertise offers nothing while the character has no skill", of(st, "expertise")[0]["opts"] == [] and st["ticks"] == [], [of(st, "expertise")[0]["opts"], st["ticks"]])
    await pick(page, 0, "skill", 0, "arcana"); await page.evaluate("() => { $('skp-stealth').checked = true; renderAsiList(); }"); st = await state(page)
    check("Prodigy: Expertise offers the skills the character is proficient in, and no other skill", sorted(of(st, "expertise")[0]["opts"]) == sorted(st["ticks"]) == ["arcana", "stealth"], [of(st, "expertise")[0]["opts"], st["ticks"]])
    await pick(page, 0, "tools", 0, "Lute"); await pick(page, 0, "languages", 0, "Elvish"); await pick(page, 0, "expertise", 0, "arcana"); st = await state(page)
    check("Prodigy: the sheet gets the tool line, the language and the Expertise tick, and no \"choose\" text",
          st["complete"] is True and "Tools: Lute (Prodigy)" in st["prof"].split("\n") and st["langs"] == ["Elvish"] and st["exp"] == ["arcana"] and no_text(st), [st["prof"], st["exp"], st["complete"]])
    await pick(page, 0, "tools", 0, "Dice Set"); await pick(page, 0, "expertise", 0, "stealth"); st = await state(page)
    lines = st["prof"].split("\n")
    check("Prodigy: a new tool pick replaces the line, and a new Expertise pick moves the tick", "Tools: Dice Set (Prodigy)" in lines and not any("Lute" in l for l in lines) and st["exp"] == ["stealth"], [lines, st["exp"]])
    await page.evaluate("() => { $('ske-arcana').checked = true; renderAsiList(); }"); st = await state(page)
    check("Expertise that another source gave is not offered a second time", "arcana" in of(st, "expertise")[0]["off"], of(st, "expertise")[0]["off"])
    await page.evaluate("() => { $('ske-arcana').checked = false; }")
    await start(prev); await feat(prev, 0, "Prodigy"); p = await state(prev)
    check("control: 2.180.0 writes \"Skills: choose 1\", \"Tools: 1 of your choice (Prodigy)\" and \"1 of your choice\" for Prodigy and has no select for them",
          p["picks"] == [] and "Tools: 1 of your choice (Prodigy)" in p["prof"] and "Skills: choose 1 (" in p["prof"] and p["langs"] == ["1 of your choice"], [p["prof"], p["langs"]])

    # Skill Expert: no stale "choose" line, and Expertise in the skill the feat gives
    await start(page); await feat(page, 0, "Skill Expert"); await pick(page, 0, "skill", 0, "stealth"); st = await state(page)
    check("Skill Expert: Expertise offers the skill the feat gave, and the sheet has no \"choose 1\" line", of(st, "expertise")[0]["opts"] == ["stealth"] and no_text(st) and f14["Skill Expert"]["expertise"] == [{"anyProficientSkill": 1}], [of(st, "expertise"), st["prof"]])
    await pick(page, 0, "expertise", 0, "stealth"); await pick(page, 0, "abil", 0, "dex"); st = await state(page)
    check("Skill Expert: the slot is complete with the ability, the skill and the Expertise", st["complete"] is True and st["exp"] == ["stealth"] and "stealth" in st["ticks"], [st["complete"], st["exp"]])
    await start(prev); await feat(prev, 0, "Skill Expert"); p = await state(prev)
    check("control: 2.180.0 leaves \"Skills: choose 1 (…) (Skill Expert)\" on the sheet", "(Skill Expert)" in p["prof"] and "Skills: choose 1 (" in p["prof"], p["prof"])

    # Skilled: three skills or tools
    await start(page); await feat(page, 0, "Skilled"); st = await state(page)
    text = json.dumps(f14["Skilled"]["entries"]); veh = {"Vehicles (land)", "Vehicles (water)"}
    check("Skilled: each of the three selects offers the skills, the tools of the data and the two kinds of vehicle its text names",
          len(st["skills"]) == 3 and all(s["groups"] == ["Skills", "Tools", "Artisan's tools", "Musical instrument", "Gaming set"] and len(s["byGroup"]["Skills"]) == 18 and veh <= set(s["opts"]) for s in st["skills"])
          and "vehicle (land);vehicle (water)" in text and no_text(st), [st["skills"][0]["groups"] if st["skills"] else None, st["prof"]])
    await pick(page, 0, "skill", 0, "arcana"); await pick(page, 0, "skill", 1, "history"); await pick(page, 0, "skill", 2, "Thieves' Tools"); st = await state(page)
    check("Skilled: two skills and a tool tick the two skills and write the tool line", st["complete"] is True and {"arcana", "history"} <= set(st["ticks"]) and "Tools: Thieves' Tools (Skilled)" in st["prof"].split("\n"), [st["ticks"], st["prof"]])
    saved = await page.evaluate("() => { const d = JSON.parse(JSON.stringify(collect())); applyAll(d); return {skills: asiChoices[0].featSkills, complete: asiSlotComplete(asiChoices[0]), gave: asiChoices[0].gave || null}; }")
    check("a feat keeps its picks through a save and a load", saved["skills"] == ["arcana", "history", "Thieves' Tools"] and saved["complete"] is True and (saved["gave"] or {}).get("tools") == "Tools: Thieves' Tools (Skilled)", saved)
    await start(prev); await feat(prev, 0, "Skilled"); p = await state(prev)
    for j, k in enumerate(["arcana", "history", "stealth"]): await pick(prev, 0, "skill", j, k)
    pl = await prev.evaluate("() => { const before = asiSlotComplete(asiChoices[0]); const d = JSON.parse(JSON.stringify(collect())); applyAll(d); return {before, after: asiSlotComplete(asiChoices[0]), skills: asiChoices[0].featSkills || null, prof: $('proficiencies').value}; }")
    check("control: 2.180.0 offers no tool for Skilled, keeps the \"choose 3\" line, and loses the three skill picks at load",
          all(s["groups"] == [] and len(s["opts"]) == 18 for s in p["skills"]) and "Proficiencies: choose 3 (" in pl["prof"] and pl["before"] is True and pl["after"] is False and not pl["skills"], [pl, p["skills"][0]["groups"] if p["skills"] else None])

    # Weapon Master: four weapons, each simple or martial
    await start(page); await feat(page, 0, "Weapon Master"); st = await state(page); cats = weapon_categories(); w = of(st, "weapons")
    count = f14["Weapon Master"]["weaponProficiencies"][0]["choose"]["count"]; nweap = await page.evaluate("() => DATA.weapons.length")
    bad = [(nm, g) for g, names in (w[0]["byGroup"].items() if w else []) for nm in names if cats.get(nm) != {"Simple weapons": "simple", "Martial weapons": "martial"}.get(g)]
    check(f"Weapon Master: {count} selects, and each weapon is in the list of its category in items-base.json ({len(w[0]['opts']) if w else 0} weapons)",
          len(w) == count == 4 and w[0]["groups"] == ["Simple weapons", "Martial weapons"] and len(w[0]["opts"]) == nweap > 30 and not bad and no_text(st), [len(w), bad[:5], st["prof"]])
    for j, nm in enumerate(["Longbow", "Rapier", "Scimitar", "Whip"]): await pick(page, 0, "weapons", j, nm)
    twice = await pick(page, 0, "weapons", 1, "Longbow"); await pick(page, 0, "abil", 0, "dex"); st = await state(page)
    check("Weapon Master: the sheet gets one line with the four weapons, and a weapon is not offered two times",
          st["complete"] is True and "Weapons: Longbow, Rapier, Scimitar, Whip (Weapon Master)" in st["prof"].split("\n") and twice == {"ok": False, "disabled": True}, [st["prof"], twice, st["complete"]])
    await start(prev); await feat(prev, 0, "Weapon Master"); p = await state(prev)
    check("control: 2.180.0 writes \"Weapons: choose 4 (Weapon Master)\" and has no weapon select", "Weapons: choose 4 (Weapon Master)" in p["prof"] and p["picks"] == [], p["prof"])

    # a character that 2.180.0 made: the repair of 2.183.0 takes its text off, and the slot owes the picks to the dialog (run_oldtext has the 2.182.0 control)
    await start(prev, 6); await feat(prev, 0, "Linguist"); await feat(prev, 1, "Skilled")
    for j, k in enumerate(["arcana", "history", "stealth"]): await pick(prev, 1, "skill", j, k)
    old = await prev.evaluate("() => { $('asimodal').classList.remove('open'); return JSON.parse(JSON.stringify(collect())); }")
    r = await page.evaluate("""(d) => { $("asimodal").classList.remove("open"); applyAll(d); const line = ($("proficiencies").value.split("\\n").find(l => /^Languages:/.test(l)) || "");
      return {complete: asiChoices.map(asiSlotComplete), line, skills: asiChoices[1].featSkills, stale: $("proficiencies").value.includes("Proficiencies: choose 3 ("), pend: asiChoices.filter(s => !asiSlotComplete(s)).length}; }""", old)
    check("a character 2.180.0 made: the \"3 of your choice\" text of Linguist goes and the slot owes its picks, the \"choose 3\" line of Skilled goes, and the skill picks of Skilled load",
          r["complete"] == [False, True] and r["line"] == "" and r["skills"] == ["arcana", "history", "stealth"] and r["stale"] is False and r["pend"] == 1, r)
    await page.evaluate("() => openAsiModal()"); await pick(page, 0, "languages", 0, "Elvish"); st = await state(page)
    check("that character picks one language in the dialog: the language is on the line and the slot owes the other two",
          st["langs"] == ["Elvish"] and st["complete"] is False and featleft(st) == 2 and "Proficiencies: choose 3 (" not in st["prof"], [st["langs"], st["complete"], st["prof"]])

    # in the builder: the picks stay through the build and through Edit Character
    await start(page, 4, False)
    await page.evaluate("() => { const b = document.querySelector('#wiz-pending .wiz-pend-asi'); b.click(); }")
    await feat(page, 0, "Linguist")
    for j, nm in enumerate(["Elvish", "Dwarvish", "Giant"]): await pick(page, 0, "languages", j, nm)
    row = await page.evaluate("() => { $('asi-done').click(); const t = [...document.querySelectorAll('#wiz-pending .wiz-pend-row')].map(x => x.textContent).find(x => /Feats/.test(x)) || ''; createCharacter(); $('toolmodal').classList.remove('open'); toolPickMatches = []; return t; }")
    st = await state(page)
    check("builder: Linguist with its three languages is \"assigned\" in the pending list, and the build keeps the languages one time each",
          "all 1 assigned" in row and sorted(st["langs"]) == ["Dwarvish", "Elvish", "Giant"] and st["complete"] is True, [row, st["langs"]])
    await page.evaluate("() => { openWizard(); createCharacter(); $('toolmodal').classList.remove('open'); toolPickMatches = []; }"); st = await state(page)
    check("builder: Edit Character keeps them, with no copy and no \"of your choice\" text", sorted(st["langs"]) == ["Dwarvish", "Elvish", "Giant"] and no_text(st) and st["complete"] is True, [st["langs"], st["prof"]])

    # the feat of a race (Variant Human) owes its picks too
    r = await page.evaluate("""() => { characterCreated = false; charClasses = []; $("features").value = ""; $("proficiencies").value = ""; $("classlevel").value = ""; $("race").value = "";
      openWizard(); wizStep = 2; renderWizStep(); wizClasses.length = 0; addClassToBuild("Fighter"); wizClasses[0].level = 1; syncBuildToSheet(); renderBuilder();
      $("wiz-race").value = "Human (Variant)"; wizStep = 0; renderWizStep();
      const x = [...document.querySelectorAll(".rc-feat-radio")].find(o => o.value === "Linguist"); x.checked = true; x.dispatchEvent(new Event("change", {bubbles:true}));
      createCharacter(); $("toolmodal").classList.remove("open"); toolPickMatches = []; const i = asiChoices.findIndex(s => s.source === "race");
      return {i, feat: asiChoices[i].feat, complete: asiSlotComplete(asiChoices[i]), prof: $("proficiencies").value}; }""")
    check("Variant Human with Linguist from the Race step: the slot is an open decision after the build, and the sheet has no \"3 of your choice\"", r["feat"] == "Linguist" and r["complete"] is False and "3 of your choice" not in r["prof"], r)
    await page.evaluate("() => openAsiModal()")
    for j, nm in enumerate(["Elvish", "Dwarvish", "Giant"]): await pick(page, r["i"], "languages", j, nm)
    st = await state(page, r["i"])
    check("Variant Human: the three picks in the dialog close the decision", st["complete"] is True and {"Elvish", "Dwarvish", "Giant"} <= set(st["langs"]), [st["langs"], st["complete"]])
    await page.evaluate("() => { $('asimodal').classList.remove('open'); $('race').value = ''; $('wiz-race').value = ''; }")

def featleft(st):
    """how many language selects of the state have no pick"""
    return sum(1 for p in st["picks"] if p["k"] == "languages" and not p["v"])

# ---- origin picks (2.189.0): a language in the place of a tool, a proficiency from two sources, an Edit that takes back --
PREV_ORIGIN = "65ca6d9"   # 2.188.0, the control for these checks
GUILD_MERCHANT = "Variant Guild Artisan (Guild Merchant)"
# one class entry, a race and no background in an empty builder. It runs on 2.188.0 too (typeof guards the newer state)
JS_OSTART = r"""([race, cls]) => { characterCreated = false; charClasses = []; charRaceChoices = null; charBgChoices = null; charCustomBg = null; charLangDue = null; asiChoices = [];
  if(typeof genOrigLangs !== "undefined") genOrigLangs = null; if(typeof charSkillPicks !== "undefined") charSkillPicks = null;
  $("features").value = ""; $("proficiencies").value = ""; $("classlevel").value = ""; $("race").value = ""; $("background").value = ""; genProf = []; genFeatures = []; genLangs = []; genTicks = []; $("toolmodal").classList.remove("open");
  document.querySelectorAll('#skills input[type="checkbox"]').forEach(c => { c.checked = false; });
  openWizard(); $("wiz-race").value = race || ""; $("wiz-race").dataset.src = ""; renderRaceList(); raceHint(); $("wiz-bg").value = "";
  wizStep = 2; renderWizStep(); wizClasses.length = 0; addClassToBuild(cls); wizClasses[0].level = 1; syncBuildToSheet(); renderBuilder(); }"""
JS_OSTEP = r"""(n) => { wizStep = n; renderWizStep(); }"""
JS_OBG = r"""(name) => { wizStep = 5; renderWizStep(); const s = $("wiz-bg"); s.value = name; s.dispatchEvent(new Event("change", {bubbles:true})); }"""
JS_OSET = r"""([sel, i, v]) => { const s = document.querySelectorAll(sel)[i]; if(!s) return null; s.value = v; s.dispatchEvent(new Event("change", {bubbles:true})); return s.value; }"""
JS_OSKILLS = r"""(ks) => { wizStep = 3; renderWizStep(); ks.forEach(k => { const c = document.querySelector('.wiz-skill-cb[value="' + k + '"]'); if(c){ c.checked = true; c.dispatchEvent(new Event("change", {bubbles:true})); } }); }"""
JS_OCLOSE = r"""() => { createCharacter(); const m = $("toolmodal").classList.contains("open"); $("toolmodal").classList.remove("open"); return m; }"""
JS_OSTATE = r"""() => ({lang: ($("proficiencies").value.split("\n").find(l => /^Languages:/.test(l)) || "").replace(/^Languages:\s*/, "").split(", ").filter(Boolean),
  tools: $("proficiencies").value.split("\n").filter(l => /^Tools:/.test(l)), skills: [...document.querySelectorAll('#skills input[id^="skp-"]:checked')].map(c => c.id.slice(4)).sort(),
  flag: getComputedStyle($("decisions-flag")).display !== "none" ? $("decisions-flag").textContent : "", due: charLangDue, saved: charBgChoices})"""
JS_ODUPS = r"""() => [...document.querySelectorAll(".bg-dup")].map(s => [s.dataset.kind, s.dataset.id, s.value])"""
JS_OSLOT = r"""() => { const s = document.querySelector(".bg-tool"); return s ? {label: s.options[0].textContent, groups: [...s.querySelectorAll("optgroup")].map(g => g.label), opts: [...s.options].map(o => o.value).filter(Boolean), v: s.value} : null; }"""
# the tools that bgDupSlots finds for each class with each background (no race), and the skills for each race with each background (a Fighter)
JS_OTOOLMAP = r"""() => { const out = {}; DATA.classes.forEach(c => { wizClasses.length = 0; addClassToBuild(c.name); wizClasses[0].level = 1;
  DATA.backgrounds.forEach(b => { if(BG_TOOL_SETS[b.name] || b.name === "Custom Background") return; $("wiz-bg").value = b.name; const d = bgDupSlots(b, "").filter(x => x.kind === "tool").map(x => x.id); if(d.length) out[c.name + "|" + b.name] = d.sort(); }); }); return out; }"""
JS_OSKILLMAP = r"""(races) => { const out = {}; races.forEach(r => { $("wiz-race").value = r; $("wiz-race").dataset.src = ""; renderRaceList(); raceHint();
  DATA.backgrounds.forEach(b => { if(b.name === "Custom Background") return; $("wiz-bg").value = b.name; const d = bgDupSlots(b, "").filter(x => x.kind === "skill").map(x => x.id); if(d.length) out[r + "|" + b.name] = d.sort(); }); }); return out; }"""

def expected_tool_dups(html):
    """{"Class|Background": [tool, …]}: the tools that a 2014 class gives outright and a 2014 background with one tool block gives outright also"""
    blob = json.loads(re.search(r'<script id="source-data" type="application/json">(.*?)</script>', html, re.S).group(1))
    baked = {b["name"] for b in blob["backgrounds"]}; cls = {}
    for f in sorted(glob.glob(str(DATA_DIR / "class" / "class-*.json"))):
        for c in json.loads(Path(f).read_text(encoding="utf-8")).get("class", []):
            if is_2024(c) or c["name"] not in {x["name"] for x in blob["classes"]}: continue
            tp = (c.get("startingProficiencies") or {}).get("toolProficiencies") or []
            cls.setdefault(c["name"], {k for t in tp for k, v in t.items() if v is True})
    out = {}
    for b in _bg2014():
        tps = b.get("toolProficiencies") or []
        if len(tps) != 1 or b["name"] not in baked: continue
        fixed = {k for k, v in tps[0].items() if v is True}
        for c, tools in cls.items():
            both = sorted(fixed & tools)
            if both: out[f'{c}|{b["name"]}'] = both
    return out

def expected_skill_dups(html):
    """({"Race|Background": [skill key, …]}, races): the skills that a 2014 race of races.json gives outright (a race the page
       holds under the same name, with one 2014 entry of that name in the file: the Tortle has two, and they differ) and
       a 2014 background gives outright also"""
    blob = json.loads(re.search(r'<script id="source-data" type="application/json">(.*?)</script>', html, re.S).group(1))
    baked_r = {r["name"] for r in blob["races"]}; baked_b = {b["name"] for b in blob["backgrounds"]}; key = lambda s: "sleight" if s == "sleight of hand" else ("animal" if s == "animal handling" else s)
    races = {}; every = [r for r in json.loads((DATA_DIR / "races.json").read_text(encoding="utf-8"))["race"] if not is_2024(r)]
    for r in every:
        if r["name"] not in baked_r or sum(x["name"] == r["name"] for x in every) != 1: continue
        sp = r.get("skillProficiencies") or []
        fixed = {key(k) for k, v in (sp[0] if len(sp) == 1 else {}).items() if v is True}
        if fixed: races[r["name"]] = fixed
    out = {}
    for b in _bg2014():
        sp = b.get("skillProficiencies") or []
        if len(sp) != 1 or b["name"] not in baked_b: continue
        fixed = {key(k) for k, v in sp[0].items() if v is True}
        for r, sk in races.items():
            both = sorted(fixed & sk)
            if both: out[f'{r}|{b["name"]}'] = both
    return out, sorted(races)

async def run_origin(page, get_prev, html):
    old = await get_prev(PREV_ORIGIN)
    async def flow(p, steps):
        """run [fn, arg] steps in one page and return the result of each"""
        return [await p.evaluate(fn, arg) if arg is not None else await p.evaluate(fn) for fn, arg in steps]
    # -- a language in the place of the tool (Guild Merchant)
    facts = expected_bg_languages()
    check("origin: the source has one background with 'or an additional language' on its tool line, the Guild Merchant", facts["toolOrLang"] == [GUILD_MERCHANT], facts["toolOrLang"])
    std = expected_languages()["standard"]
    async def merchant(p):
        r = {}
        await p.evaluate(JS_OSTART, ["Human", "Fighter"]); await p.evaluate(JS_OBG, GUILD_MERCHANT); r["slot"] = await p.evaluate(JS_OSLOT)
        r["set"] = await p.evaluate(JS_OSET, [".bg-tool", 0, "Giant"]); r["modal"] = await p.evaluate(JS_OCLOSE); r["one"] = await p.evaluate(JS_OSTATE)
        await p.evaluate("openWizard()"); await p.evaluate(JS_OSTEP, 5); r["shown"] = (await p.evaluate(JS_OSLOT) or {}).get("v")
        await p.evaluate(JS_OSET, [".bg-tool", 0, "Navigator's Tools"]); await p.evaluate(JS_OCLOSE); r["two"] = await p.evaluate(JS_OSTATE)
        return r
    m, m0 = await merchant(page), await merchant(old)
    check("origin: the Guild Merchant's tool slot offers its tools and each language of the Standard table", m["slot"] and "Navigator's Tools" in m["slot"]["opts"] and set(std) <= set(m["slot"]["opts"]) and "language" in m["slot"]["label"], m["slot"] and m["slot"]["label"])
    check("origin: 2.188.0 offers no language in that slot (control)", m0["slot"] and "Giant" not in m0["slot"]["opts"], m0["slot"] and m0["slot"]["label"])
    check("origin: a language in the slot goes on the Languages line, with no Tools line of the background and no tool dialog",
          m["set"] == "Giant" and "Giant" in m["one"]["lang"] and not any(GUILD_MERCHANT in t for t in m["one"]["tools"]) and m["modal"] is False, (m["one"]["lang"], m["one"]["tools"], m["modal"]))
    check("origin: Edit Character shows the language in the slot. A change to a tool writes the tool and takes the language back",
          m["shown"] == "Giant" and "Giant" not in m["two"]["lang"] and any(t == f"Tools: Navigator's Tools ({GUILD_MERCHANT})" for t in m["two"]["tools"]), (m["shown"], m["two"]["lang"], m["two"]["tools"]))
    # -- an Edit takes back a language that the build gives no more
    async def take(p):
        r = {}
        await p.evaluate(JS_OSTART, ["Human", "Fighter"]); await p.evaluate(JS_OSTEP, 0); await p.evaluate(JS_OSET, [".rc-lang", 0, "Elvish"]); await p.evaluate(JS_OBG, "Acolyte")
        await p.evaluate(JS_OSET, [".bg-lang", 0, "Giant"]); await p.evaluate(JS_OSET, [".bg-lang", 1, "Goblin"]); await p.evaluate(JS_OCLOSE); r["first"] = (await p.evaluate(JS_OSTATE))["lang"]
        await p.evaluate("() => { const p = $('proficiencies'); p.value = p.value.replace(/^Languages: .*/m, m => m + ', Draconic'); }")
        await p.evaluate("openWizard()"); await p.evaluate(JS_OCLOSE); r["same"] = (await p.evaluate(JS_OSTATE))["lang"]
        await p.evaluate("openWizard()"); await p.evaluate(JS_OSTEP, 0); await p.evaluate(JS_OSET, [".rc-lang", 0, "Dwarvish"]); await p.evaluate(JS_OSTEP, 5); await p.evaluate(JS_OSET, [".bg-lang", 1, "Orc"])
        await p.evaluate(JS_OCLOSE); r["changed"] = (await p.evaluate(JS_OSTATE))["lang"]
        await p.evaluate("openWizard()"); await p.evaluate(JS_OBG, "Soldier"); await p.evaluate(JS_OCLOSE); r["soldier"] = (await p.evaluate(JS_OSTATE))["lang"]
        return r
    t, t0 = await take(page), await take(old)
    check("origin: an Edit with no change keeps each language, also one the player wrote", sorted(t["same"]) == sorted(t["first"] + ["Draconic"]), (t["first"], t["same"]))
    check("origin: a race pick and a background pick that change in an Edit leave the Languages line", sorted(t["changed"]) == ["Common", "Draconic", "Dwarvish", "Giant", "Orc"], t["changed"])
    check("origin: 2.188.0 keeps the old picks on the line (control)", {"Elvish", "Goblin"} <= set(t0["changed"]), t0["changed"])
    check("origin: another background in an Edit takes back the languages of the first one", sorted(t["soldier"]) == ["Common", "Draconic", "Dwarvish"] and {"Giant", "Orc"} <= set(t0["soldier"]), (t["soldier"], t0["soldier"]))
    await page.evaluate(JS_OSTART, ["Human", "Fighter"]); await page.evaluate(JS_OSTEP, 0); await page.evaluate(JS_OSET, [".rc-lang", 0, "Elvish"]); await page.evaluate(JS_OBG, "Acolyte")
    await page.evaluate(JS_OSET, [".bg-lang", 0, "Giant"]); await page.evaluate(JS_OSET, [".bg-lang", 1, "Goblin"]); await page.evaluate(JS_OCLOSE); await page.evaluate("genOrigLangs = null")
    await page.evaluate("openWizard()"); await page.evaluate(JS_OSTEP, 0); await page.evaluate(JS_OSET, [".rc-lang", 0, "Orc"]); await page.evaluate(JS_OCLOSE); o = (await page.evaluate(JS_OSTATE))["lang"]
    check("origin: a character from an older version (no record of the last build): the saved picks stand in, and a changed pick leaves", sorted(o) == ["Common", "Giant", "Goblin", "Orc"], o)
    # -- a proficiency from two sources: the oracle
    await page.evaluate(JS_OSTART, ["", "Fighter"]); tools = await page.evaluate(JS_OTOOLMAP); want_t = expected_tool_dups(html)
    check(f"origin: for each class with each background, the tool slots are the tools that the two give outright in the source ({len(want_t)} pairs, Rogue with Criminal in them)",
          tools == want_t and want_t.get("Rogue|Criminal") == ["thieves' tools"] and len(want_t) >= 5, {k: (tools.get(k), want_t.get(k)) for k in set(tools) ^ set(want_t) or [k for k in want_t if tools.get(k) != want_t[k]]})
    want_s, races = expected_skill_dups(html)
    await page.evaluate(JS_OSTART, ["", "Fighter"]); skills = await page.evaluate(JS_OSKILLMAP, races)
    check(f"origin: for each race with each background, the skill slots are the skills that the two give outright in the source ({len(races)} races with a fixed skill, {len(want_s)} pairs)",
          skills == want_s and len(want_s) >= 10, {k: (skills.get(k), want_s.get(k)) for k in list(set(skills) ^ set(want_s))[:8]})
    check("origin: 2.188.0 has no slot for a proficiency from two sources (control)", await old.evaluate("typeof bgDupSlots") == "undefined")
    # -- the flow of a Rogue with the Criminal background
    await page.evaluate(JS_OSTART, ["Human", "Rogue"]); await page.evaluate(JS_OSKILLS, ["deception", "stealth", "perception", "acrobatics"]); await page.evaluate(JS_OBG, "Criminal")
    d = await page.evaluate(JS_ODUPS); await page.evaluate(JS_OCLOSE); s1 = await page.evaluate(JS_OSTATE)
    check("origin: a Rogue with Deception and Stealth from the class and the Criminal background gets three slots: the two skills and thieves' tools", d == [["skill", "deception", ""], ["skill", "stealth", ""], ["tool", "thieves' tools", ""]], d)
    check("origin: with no answer the sheet is as before and the banner shows the three", s1["skills"] == ["acrobatics", "deception", "perception", "stealth"] and (s1["due"] or {}).get("dup") == 3 and "Thieves' Tools (Criminal)" in s1["tools"][-1], (s1["skills"], s1["due"], s1["tools"]))
    await page.evaluate("openWizard()"); await page.evaluate(JS_OSTEP, 5)
    await page.evaluate(JS_OSET, ['.bg-dup[data-kind="skill"]', 0, "insight"]); await page.evaluate(JS_OSET, ['.bg-dup[data-kind="skill"]', 1, "-"]); await page.evaluate(JS_OSET, [".bg-dup-tool", 0, "Disguise Kit"]); await page.evaluate(JS_OSET, [".bg-tool", 0, "Dice Set"])
    await page.evaluate(JS_OCLOSE); s2 = await page.evaluate(JS_OSTATE)
    check("origin: the answers go on the sheet: the other skill is ticked, the other tool is on the line of the background, 'No other' adds nothing, and the banner entry goes",
          s2["skills"] == ["acrobatics", "deception", "insight", "perception", "stealth"] and s2["tools"][-1] == "Tools: Dice Set, Disguise Kit (Criminal)" and not (s2["due"] or {}).get("dup") and "proficienc" not in s2["flag"], (s2["skills"], s2["tools"], s2["due"]))
    await page.evaluate("openWizard()"); await page.evaluate(JS_OCLOSE); s3 = await page.evaluate(JS_OSTATE)
    check("origin: an Edit with no change keeps the answers", (s3["skills"], s3["tools"]) == (s2["skills"], s2["tools"]), (s3["skills"], s3["tools"]))
    await page.evaluate("openWizard()"); await page.evaluate(JS_OSTEP, 3); shown = await page.evaluate("() => [...document.querySelectorAll('.wiz-skill-cb:checked')].map(c => c.value).sort()")
    await page.evaluate("() => { const c = document.querySelector('.wiz-skill-cb[value=\"deception\"]'); c.checked = false; c.dispatchEvent(new Event('change', {bubbles:true})); }"); await page.evaluate(JS_OCLOSE); s4 = await page.evaluate(JS_OSTATE)
    check("origin: the Skills step of an Edit shows the four class picks, not each ticked skill", shown == ["acrobatics", "deception", "perception", "stealth"], shown)
    check("origin: when the class gives Deception no more, the skill chosen in its place goes", "insight" not in s4["skills"] and "deception" in s4["skills"], s4["skills"])
    # -- the other source is the race; a character from an older version
    await page.evaluate(JS_OSTART, ["Human", "Druid"]); await page.evaluate(JS_OBG, "Hermit"); dd = await page.evaluate(JS_ODUPS)
    check("origin: a Druid with the Hermit background gets a slot for the herbalism kit", dd == [["tool", "herbalism kit", ""]], dd)
    await page.evaluate(JS_OSTART, ["Human", "Rogue"]); await page.evaluate(JS_OSKILLS, ["deception", "stealth", "perception", "acrobatics"]); await page.evaluate(JS_OBG, "Criminal"); await page.evaluate(JS_OCLOSE)
    await page.evaluate("() => { charSkillPicks = null; charLangDue = null; }"); await page.evaluate("openWizard()"); await page.evaluate(JS_OSTEP, 5); od = await page.evaluate(JS_ODUPS); await page.evaluate(JS_OCLOSE); so = await page.evaluate(JS_OSTATE)
    check("origin: a character from an older version (its class picks are not known) gets the tool slot only, and the banner shows it after an Edit", od == [["tool", "thieves' tools", ""]] and (so["due"] or {}).get("dup") == 1 and "1 other proficiency to choose" in so["flag"] + "".join(await page.evaluate("() => originDue().map(x => x.label)")), (od, so["due"]))
    # -- no skill boxes of the last builder session
    async def stale(p):
        await p.evaluate(JS_OSTART, ["Human", "Rogue"]); await p.evaluate(JS_OSKILLS, ["deception", "stealth", "perception", "acrobatics"]); await p.evaluate(JS_OCLOSE)
        await p.evaluate(JS_OSTART, ["Human", "Fighter"]); await p.evaluate(JS_OCLOSE); a = (await p.evaluate(JS_OSTATE))["skills"]
        await p.evaluate(JS_OSTART, ["Human", "Rogue"]); await p.evaluate(JS_OSKILLS, ["deception", "stealth", "perception", "acrobatics"])
        await p.evaluate("() => { wizStep = 2; renderWizStep(); wizClasses.length = 0; addClassToBuild('Wizard'); wizClasses[0].level = 1; syncBuildToSheet(); renderBuilder(); }"); await p.evaluate(JS_OCLOSE)
        return a, (await p.evaluate(JS_OSTATE))["skills"]
    (f1, w1), (f0, w0) = await stale(page), await stale(old)
    check("origin: a new Fighter built with no visit to the Skills step has no skill of the Rogue built before it; 2.188.0 gives it the four (control)", f1 == [] and len(f0) == 4, (f1, f0))
    check("origin: a class changed after the Skills step does not keep the picks of the first class; 2.188.0 keeps them (control)", w1 == [] and len(w0) == 4, (w1, w0))
    check("origin: no page error in the control build", old.errs == [], old.errs)

# ---- equipment picks of a background (2.190.0) ----------------------------------------------------------------------
PREV_EQUIP = "511c0e8"   # 2.189.0, the control for these checks
JS_EINV = r"""() => [...document.querySelectorAll('input[id^="invname-"]')].filter(e => e.value).map(e => (($("invqty-" + e.id.slice(8)) || {}).value || "1") + " " + e.value)"""
JS_EPICKERS = r"""() => [...document.querySelectorAll(".bg-equip")].map(s => ({v: s.value, first: s.options[0].textContent, groups: [...s.querySelectorAll("optgroup")].map(g => g.label), opts: [...s.options].map(o => o.value).filter(Boolean)}))"""
JS_ETABLE = r"""() => { const names = new Set(DATA.itemNames.map(x => String(x.name || x).toLowerCase())), out = {badFirst: [], unknown: [], n: 0};
  DATA.backgrounds.forEach(b => { const slots = BG_EQUIP_PICKS[b.name]; if(!slots) return; out.n++;
    slots.forEach(sl => { const a = sl[0]; if(a.n != null && !(b.equip.items || []).some(i => i.n === a.n && (i.q || 1) === a.q)) out.badFirst.push(b.name);
      sl.forEach(o => { if(o.t) (o.t === "weapon" ? DATA.weapons.map(w => w.name) : toolKindNames(o.t)).forEach(n => { if(!names.has(n.toLowerCase())) out.unknown.push(n); });
        (o.more || []).concat(o.more ? [o] : []).forEach(x => { if(!names.has(x.n.toLowerCase())) out.unknown.push(x.n); }); }); }); });
  return out; }"""

async def run_equip(page, get_prev, html):
    old = await get_prev(PREV_EQUIP); table = expected_bg_equip()
    t = await page.evaluate(JS_ETABLE)
    check(f"equip: for each baked background with a pick ({t['n']}), the first item of an either-or is in the baked items, and each item of a kind is an item of the data", t["n"] >= 20 and t["badFirst"] == [] and t["unknown"] == [], t)
    async def build(p, bg, picks, new=True):
        """a new Human Fighter with the background: [the pickers, what the build put in the inventory]"""
        await p.evaluate(JS_OSTART, ["Human", "Fighter"]); await p.evaluate("() => { wizEquip = 'gold'; }")   # no class equipment: its picks are the state of the page, not of the build
        before = await p.evaluate(JS_EINV); await p.evaluate(JS_OBG, bg)
        shown = await p.evaluate(JS_EPICKERS) if new else []
        for i, v in picks: await p.evaluate(JS_OSET, [".bg-equip", i, v])
        await p.evaluate(JS_OCLOSE); after = await p.evaluate(JS_EINV)
        for x in before: after.remove(x)
        return shown, after
    def minus(a, b):
        a = list(a)
        for x in b: a.remove(x)
        return sorted(a)
    for bg, picks, gain, lose, why in (
        ("Entertainer", [(0, "Lute")], ["1 Lute"], [], "an Entertainer gets the instrument"),
        ("Variant Entertainer (Gladiator)", [(0, "Trident")], ["1 Trident"], [], "a Gladiator gets the weapon"),
        (GUILD_MERCHANT, [(0, "i:1")], ["1 Cart", "1 Mule"], [], "a Guild Merchant gets the mule and the cart"),
        ("Folk Hero", [(0, "Smith's Tools")], ["1 Smith's Tools"], [], "a Folk Hero gets the tools"),
        ("Far Traveler", [(0, "Dice Set")], ["1 Dice Set"], [], "a Far Traveler gets the gaming set"),
        ("Acolyte", [(0, "i:1")], ["1 prayer wheel"], ["1 prayer book"], "an Acolyte gets the prayer wheel and no prayer book"),
        ("Charlatan", [(0, "i:2")], ["1 deck of marked cards"], ["10 stoppered bottles filled with colored liquid"], "a Charlatan gets the cards and no bottles"),
        ("Acolyte", [], [], [], "an Acolyte with no change gets the items of the older version"),
        ("Entertainer", [], [], [], "an Entertainer with no pick gets the items of the older version"),
        ("Sage", [], [], [], "a Sage has no picker and gets the items of the older version")):
        _, was = await build(old, bg, [], new=False); shown, now = await build(page, bg, picks)
        ok = len(shown) == len(table.get(bg, [])) and minus(now + lose, was) == sorted(gain)
        check(f"equip: {why} ({bg})", ok, (shown, was, now))
    shown, _ = await build(page, "Variant Entertainer (Gladiator)", [])
    check("equip: the Gladiator's picker gives the simple and the martial weapons, the trident and the net with them", len(shown) == 1 and shown[0]["groups"] == ["Simple weapons", "Martial weapons"] and {"Trident", "Net"} <= set(shown[0]["opts"]) and "Lute" not in shown[0]["opts"], shown)
    await build(page, "Entertainer", [(0, "Lute")]); inv = await page.evaluate(JS_EINV)
    await page.evaluate("openWizard()"); await page.evaluate(JS_OSTEP, 5); n = len(await page.evaluate(JS_EPICKERS)); await page.evaluate(JS_OCLOSE)
    check("equip: an Edit shows no equipment picker and changes no inventory row", n == 0 and await page.evaluate(JS_EINV) == inv, (n, inv))

# ---- race traits in Features, the languages a race gives, the Score column (2.191.0) ---------------------------------
PREV_TRAITS = "8416e4c"   # 2.190.0, the control for these checks
JS_THEADS = r"""() => _splitBlocks($("features").value).map(b => { const d = b.indexOf(". "); return d >= 0 ? b.slice(0, d) : b; })"""
JS_TRACE = r"""(race) => { openWizard(); $("wiz-race").value = race; $("wiz-race").dataset.src = ""; renderRaceList(); raceHint(); createCharacter(); $("toolmodal").classList.remove("open"); }"""
JS_TEDIT = r"""() => { openWizard(); createCharacter(); $("toolmodal").classList.remove("open"); return $("features").value; }"""
JS_TBLOCK = r"""([title, text]) => { const t = $("features"); t.value = _splitBlocks(t.value).map(b => b.indexOf(title + ". ") === 0 ? text : b).filter(Boolean).join("\n\n"); }"""
JS_TKNOWN = r"""(race) => { $("wiz-race").value = race; $("wiz-race").dataset.src = ""; renderRaceList(); raceHint(); wizStep = 0; renderWizStep(); const p = document.querySelector("#wiz-race-choices .rc-lang-known"); return p ? p.textContent : ""; }"""
JS_TSCORE = r"""() => { wizStep = 1; renderWizStep(); document.querySelector('.mode-btn[data-mode="manual"]').click(); const set = (sel, v) => { const e = document.querySelector(sel); e.value = v; e.dispatchEvent(new Event("input", {bubbles:true})); };
  const read = () => { const e = $("hood-total-str"); return e ? e.textContent : null; }, out = [];
  set("#score-str", 15); out.push(read()); set('.ab-bonus[data-ab="str"][data-cat="misc"]', 2); out.push(read()); set('.ab-bonus[data-ab="str"][data-cat="misc"]', 0); set("#score-str", 8); out.push(read());
  return {out, head: [...document.querySelectorAll(".hood-grid-head span")].map(x => x.textContent), racial: document.querySelector('.ab-bonus[data-ab="str"][data-cat="racial"]').value}; }"""

def expected_traits(name, source):
    """the names of the traits of one race in races.json, without the ones the sheet does not show as blocks"""
    r = [x for x in json.loads((DATA_DIR / "races.json").read_text(encoding="utf-8"))["race"] if x["name"] == name and x["source"] == source][0]
    return [e["name"] for e in r["entries"] if isinstance(e, dict) and e.get("name")]

async def run_traits(page, get_prev, html):
    old = await get_prev(PREV_TRAITS); want = expected_traits("Changeling", "MPMM"); tab = expected_traits("Tabaxi", "MPMM")
    async def note_first(p):   # the builder runs on a sheet whose Features box has the player's text
        await p.evaluate(JS_OSTART, ["Changeling", "Fighter"]); await p.evaluate("""() => { $("features").value = "My own note. Text of the player."; wizEquip = "gold"; }"""); await p.evaluate(JS_OCLOSE)
        return await p.evaluate(JS_THEADS)
    was = await note_first(old); now = await note_first(page)
    check("traits: a Changeling built on a sheet with text in Features gets each trait of races.json (Shapechanger), and the text stays (the older version: no trait)",
          "Shapechanger" in want and all(t in now for t in want) and "My own note" in now and not any(t in was for t in want), (was, now))
    async def swap(p):
        await p.evaluate(JS_OSTART, ["Changeling", "Fighter"]); await p.evaluate("() => { wizEquip = 'gold'; }"); await p.evaluate(JS_OCLOSE); await p.evaluate(JS_TRACE, "Tabaxi")
        return await p.evaluate(JS_THEADS)
    was = await swap(old); now = await swap(page)
    check("traits: an Edit from Changeling to Tabaxi takes Shapechanger back and gives the traits of the Tabaxi (the older version keeps the old traits)",
          "Shapechanger" not in now and all(t in now for t in tab) and "Shapechanger" in was and "Feline Agility" not in was, (was, now))
    await page.evaluate(JS_OSTART, ["Changeling", "Fighter"]); await page.evaluate("() => { wizEquip = 'gold'; }"); await page.evaluate(JS_OCLOSE)
    a = await page.evaluate("""() => $("features").value"""); b = await page.evaluate(JS_TEDIT); c = await page.evaluate(JS_TEDIT)
    check("traits: an Edit with no change leaves Features as it is, two times", a == b == c and a.count("Shapechanger. ") == 1, (a[:200], b[:200]))
    await page.evaluate(JS_TBLOCK, ["Size", ""]); await page.evaluate(JS_TBLOCK, ["Shapechanger", "Shapechanger. My short form."]); await page.evaluate(JS_TEDIT); d = await page.evaluate(JS_TEDIT); h = await page.evaluate(JS_THEADS)
    check("traits: a trait block that the player removed stays out, and one that the player wrote again stays as written", "Size" not in h and h.count("Shapechanger") == 1 and "Shapechanger. My short form." in d and "Creature Type" in h, h)
    data = await page.evaluate("() => JSON.stringify(collect())"); await page.evaluate("(d) => applyAll(JSON.parse(d))", data); await page.evaluate(JS_TEDIT); h2 = await page.evaluate(JS_THEADS)
    check("traits: the record of the race blocks is in the saved character: after a load the removed block stays out", h2 == h, (h, h2))
    await old.evaluate("openWizard()"); await page.evaluate("() => { characterCreated = false; openWizard(); }")
    was = await old.evaluate(JS_TKNOWN, "Changeling"); now = await page.evaluate(JS_TKNOWN, "Changeling"); dwarf = await page.evaluate(JS_TKNOWN, "Tabaxi")
    check("traits: the Race step names Common before the language picker of a Changeling and a Tabaxi (the older version: no line)", was == "" and "Common" in now and "one more language" in now and "Common" in dwarf, (was, now, dwarf))
    await page.evaluate(JS_TKNOWN, "Human"); await old.evaluate(JS_TKNOWN, "Human")
    was = await old.evaluate(JS_TSCORE); now = await page.evaluate(JS_TSCORE); r = int(now["racial"] or 0)
    check("traits: the Score column of the Ability Scores step follows the base score and a bonus as they change, with the modifier (the older version has no column)",
          was["out"] == [None, None, None] and now["head"][-1] == "Score" and now["out"] == [f"{15 + r}{(15 + r - 10) // 2:+d}", f"{17 + r}{(17 + r - 10) // 2:+d}", f"{8 + r}{(8 + r - 10) // 2:+d}"], (was, now))

PREV_FEATSPELL = "7e1a347"   # 2.206.1, the control for these checks
# a new character with a race feat, chosen on the Race step (step 0); then the Class step
JS_FS_NEW = r"""([cls, lvl, race, feat, spell, variant, spells]) => { characterCreated = false; charClasses = []; preparedByInst = [{}]; freeByInst = [{}]; spellEntriesByInst = [defaultSpellEntries()]; genSpells = {}; genFeatSpells = []; wizSpells = {}; asiChoices = [];
  $("features").value = ""; $("proficiencies").value = ""; $("classlevel").value = ""; $("race").value = ""; $("asimodal").classList.remove("open"); $("wizard").classList.remove("open"); openWizard();
  if(race){ $("wiz-race").value = race; $("wiz-race").dispatchEvent(new Event("change", {bubbles:true}));
    const fire = (el, v) => { if(!el) throw new Error("no control for " + v); if(v === true) el.checked = true; else el.value = v; el.dispatchEvent(new Event("change", {bubbles:true})); };
    fire([...document.querySelectorAll(".rc-feat-radio")].find(x => x.value === feat), true);
    if(variant) fire(document.querySelector(".rc-featvariant"), variant);
    if(spell) fire(document.querySelector(".rc-featspell:not([data-pick])"), spell);
    (spells||[]).forEach((s, i) => fire(document.querySelector(`.rc-featspell[data-pick="${i}"]`), s)); }
  wizStep = 2; renderWizStep(); wizClasses.length = 0; addClassToBuild(cls); wizClasses[0].level = lvl; syncBuildToSheet(); renderBuilder(); }"""
JS_FS_STATE = r"""() => ({locked: [...document.querySelectorAll("#wiz-spells .pick-locked")].map(x => [x.querySelector("summary").childNodes[0].textContent.trim(), x.querySelector(".pick-why").textContent, x.querySelector("input").checked && x.querySelector("input").disabled]),
  open: [...document.querySelectorAll("#wiz-spells .sp-pick-cb")].map(c => c.value), counts: [...document.querySelectorAll("#wiz-spells .sp-pick-count")].map(c => c.textContent),
  levels: [...document.querySelectorAll("#wiz-spells .sp-lvl")].map(x => x.textContent)})"""
JS_FS_SHEET = r"""() => { const n = {}, add = x => { x = (x||"").trim(); if(x) n[x] = (n[x]||0) + 1; }; spellEntriesByInst.forEach(SE => Object.values(SE||{}).forEach(a => (a||[]).forEach(r => add(r.name)))); preparedByInst.forEach(P => Object.keys(P||{}).forEach(k => { if(P[k]) add(k); })); return n; }"""

async def run_featspells(page, get_prev):
    """2.207.0: the spells of a feat show as checked and locked in the spell section of the Class step"""
    async def new(pg, *a): await pg.evaluate(JS_FS_NEW, list(a) + [None] * (7 - len(a))); return await pg.evaluate(JS_FS_STATE)
    async def save(pg): await pg.evaluate("() => { createCharacter(); $('toolmodal').classList.remove('open'); toolPickMatches = []; }"); return await pg.evaluate(JS_FS_SHEET)
    async def edit(pg): await pg.evaluate("() => { openWizard(); wizStep = 2; renderWizStep(); }"); return await pg.evaluate(JS_FS_STATE)
    fey = [["Misty Step", "from Fey Touched", True], ["Bless", "from Fey Touched", True]]
    has = lambda st, want: sorted(st["locked"]) == sorted(want) and not ({w[0] for w in want} & set(st["open"]))

    st = await new(page, "Wizard", 1, "Human (Variant)", "Fey Touched", "Bless")
    check("new level 1 wizard, Fey Touched on the Race step: Misty Step (level 2) and the chosen spell are checked, locked and named, and count for nothing",
          has(st, fey) and st["counts"] == ["0/3", "0/6"] and st["levels"] == ["Level 1", "Level 2"], st)
    picked = [await page.evaluate(JS_PICK, n) for n in ("Shield", "Sleep")]
    sheet = await save(page)
    check("...the build puts each of them on the sheet one time, beside the picks", all(picked) and all(sheet.get(n) == 1 for n in ("Misty Step", "Bless", "Shield", "Sleep")), sheet)
    st = await edit(page)
    check("...Edit Character shows them again, and the picks stay picks", has(st, fey) and {"Shield", "Sleep"} <= set(st["open"]) and st["counts"][1].startswith("2 "), st)
    check("...and a second save changes nothing", await save(page) == sheet, sheet)

    st = await new(page, "Sorcerer", 3, "Human (Variant)", "Shadow Touched", "False Life")
    check("Shadow Touched on a sorcerer: Invisibility and False Life", has(st, [["Invisibility", "from Shadow Touched", True], ["False Life", "from Shadow Touched", True]]), st["locked"])
    st = await new(page, "Paladin", 2, "Human (Variant)", "Telekinetic")
    check("Telekinetic on a paladin: Mage Hand shows, and no other cantrip is offered", has(st, [["Mage Hand", "from Telekinetic", True]]) and "Light" not in st["open"] and "Bless" in st["open"], st["locked"])
    st = await new(page, "Fighter", 1, "Human (Variant)", "Fey Touched", "Bless")
    check("a class with no spells has no spell section", st["locked"] == [] and st["open"] == [], st)
    st = await new(page, "Wizard", 3, "Human (Variant)", "Magic Initiate", None, "Cleric", ["Light", "Guidance", "Cure Wounds"])
    check("Magic Initiate: the two cantrips and the spell of the other class", has(st, [[n, "from Magic Initiate", True] for n in ("Light", "Guidance", "Cure Wounds")]), st["locked"])

    # a class feat, chosen in the ASI dialog while the builder is open, after its spell was picked by hand
    for cls, count in (("Wizard", "0/12"), ("Cleric", None)):
        st = await new(page, cls, 4); mine = st["locked"] == []
        own = await page.evaluate(JS_PICK, "Misty Step") if cls == "Wizard" else True
        await page.evaluate(JS_FEAT, [0, "Fey Touched"])
        await page.evaluate("""() => { const s = document.querySelector('#asi-list .asi-featspell[data-i="0"]'); s.value = "Bless"; s.dispatchEvent(new Event("change", {bubbles:true})); $("asimodal").classList.remove("open"); }""")
        st = await page.evaluate(JS_FS_STATE); sheet = await save(page)
        check(f"{cls} 4, Fey Touched in the ASI dialog: the picker follows at once, the earlier pick of the spell is free again",
              mine and own and has(st, fey) and (count is None or st["counts"][1] == count), [own, st["locked"], st["counts"]])
        check(f"{cls} 4: both spells are on the sheet one time after the build", sheet.get("Misty Step") == 1 and sheet.get("Bless") == 1, sheet)
        if cls == "Cleric":
            got = await page.evaluate("() => { genMode = 'manual'; manualScores.wis = 14; compute(); return {prep: ['Misty Step','Bless'].map(n => !!preparedOf(0)[n]), count: $('prepcount').textContent}; }")
            check("Cleric 4: Bless and Misty Step are prepared, and neither one counts against the limit", got["prep"] == [True, True] and got["count"].startswith("0 / 6") and "free" in got["count"], got)
            await page.evaluate("() => { manualScores.wis = ''; compute(); }")
        st = await edit(page); check(f"{cls} 4: Edit Character shows them", has(st, fey), st["locked"])
        await page.evaluate(JS_FEAT, [0, "Alert"]); await page.evaluate("$('asimodal').classList.remove('open')"); st = await page.evaluate(JS_FS_STATE)
        check(f"{cls} 4: another feat in the slot opens the spells of the class list again", st["locked"] == [] and ("Misty Step" if cls == "Wizard" else "Bless") in st["open"], st["locked"])
        sheet = await save(page); check(f"{cls} 4: ...and takes them off the sheet", not sheet.get("Misty Step") and not sheet.get("Bless"), sheet)

    await new(page, "Cleric", 1, "Human (Variant)", "Telekinetic"); sheet = await save(page); row = await page.evaluate("() => (spellEntriesOf(0)[0]||[]).filter(r => r.name === 'Mage Hand').length")
    check("Telekinetic on a cleric: Mage Hand has a cantrip row on the sheet", row == 1 and sheet.get("Mage Hand") == 1, [row, sheet])

    # a file of an older build: the player picked the feat's spell too, so the pick and the feat own one row
    await new(page, "Wizard", 4); await page.evaluate(JS_PICK, "Shield"); await page.evaluate(JS_FEAT, [0, "Fey Touched"]); await page.evaluate("$('asimodal').classList.remove('open')"); await save(page)
    await page.evaluate("() => { genSpells.Wizard.rows.push({l:2, name:'Misty Step'}); }"); await edit(page); sheet = await save(page)
    check("a row that an older build recorded as a pick AND as the feat's spell stays on the sheet after an Edit", await page.evaluate("() => (spellEntriesOf(0)[2]||[]).filter(r => r.name === 'Misty Step').length") == 1 and sheet.get("Misty Step") == 1 and sheet.get("Shield") == 1, sheet)

    prev = await get_prev(PREV_FEATSPELL); st = await new(prev, "Wizard", 1, "Human (Variant)", "Fey Touched", "Bless")
    check("control: 2.206.1 shows neither spell for the new wizard", st["locked"] == [] and "Misty Step" not in st["open"], st["locked"])
    await save(prev); st = await edit(prev)
    check("control: 2.206.1 offers Bless as an open pick on Edit", st["locked"] == [] and "Bless" in st["open"], st["locked"])

async def main(which):
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    if "registry" in which:
        check("SUBCLASS_SPELL_GROUPS = the table computed from the class files", js_table(html, "SUBCLASS_SPELL_GROUPS") == expected_groups())
        check("LANGUAGE_TYPES = the PHB rows of languages.json", js_table(html, "LANGUAGE_TYPES") == expected_languages())
        check("BG_LANGUAGE_FACTS = the printed Languages lines of backgrounds.json", js_table(html, "BG_LANGUAGE_FACTS") == expected_bg_languages())
        eq = expected_bg_equip()
        check("BG_EQUIP_PICKS = the either-or groups and the items of a kind in the startingEquipment of backgrounds.json (the Gladiator: a weapon, the Guild Merchant: a mule and a cart)",
              js_table(html, "BG_EQUIP_PICKS") == eq and eq.get("Variant Entertainer (Gladiator)") == [[{"t": "weapon"}]] and eq.get(GUILD_MERCHANT, [[]])[0][1:] == [{"n": "Mule", "q": 1, "more": [{"n": "Cart", "q": 1}]}], eq.get(GUILD_MERCHANT))
        sets = expected_bg_tool_sets(html)
        check("BG_TOOL_SETS = the tool table of each background with more than one tool block (House Agent: 13 houses)", js_table(html, "BG_TOOL_SETS") == sets and len(sets.get("House Agent", {}).get("sets", [])) == 13, sets)
        n, bad = baker_backgrounds(html)
        check(f"build-data.py gives each baked background of its source file the entry the page holds, the `_copy` variants too ({n} compared)", n >= 55 and not bad, bad)
        check("FEAT_SKILLS = the skill choices of the baked feats in feats.json", js_table(html, "FEAT_SKILLS") == expected_feat_skills(html), expected_feat_skills(html))
        check("FEAT_CHOICES = the language, tool, weapon and Expertise picks of the baked feats in feats.json", js_table(html, "FEAT_CHOICES") == expected_feat_choices(html), expected_feat_choices(html))
        check("each baked feat with a proficiency choice has a picker: a table row, the tool dialog or the save picker", feat_choice_gaps(html) == [], feat_choice_gaps(html))
    if which:
        base_path = OUT / "choices-base.html"
        base_path.write_bytes(subprocess.run(["git", "-C", str(ROOT), "show", f"{BASE}:index.html"], check=True, capture_output=True).stdout)
        async with async_playwright() as pw:
            b = await pw.chromium.launch()
            page = await boot(b, ROOT / "index.html"); base = await boot(b, base_path); prev = {}
            async def get_prev(rev=PREV):   # an older build (default 2.176.0), loaded only for the checks that need it
                if rev not in prev:
                    prev_path = OUT / f"choices-{rev}.html"
                    prev_path.write_bytes(subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:index.html"], check=True, capture_output=True).stdout)
                    prev[rev] = await boot(b, prev_path)
                return prev[rev]
            if "registry" in which:
                miss = await page.evaluate("() => { const out = []; Object.keys(SUBCLASS_SPELL_GROUPS).forEach(k => { const [c, s] = k.split('|'), cls = findBy(DATA.classes, c); if(!(cls && cls.subclasses.some(x => x.name === s))) out.push(k); Object.values(SUBCLASS_SPELL_GROUPS[k].groups||{}).flat().forEach(n => { if(!spellData(n)) out.push(n); }); }); return out; }")
                check("every subclass and spell of the table exists in the baked data", miss == [], miss)
            if "genie" in which: await run_genie(page, base, get_prev)
            for name, fn in (("groups", run_groups), ("optfeats", run_optfeats), ("migrate", run_migrate)):
                if name in which: await fn(page, base)
            if "optfeats" in which: await run_prereqs(page, get_prev)
            if "languages" in which: await run_languages(page, base, get_prev)
            if "backgrounds" in which: await run_backgrounds(page, get_prev, html)
            if "feats" in which: await run_feats(page, get_prev, html)
            if "oldtext" in which: await run_oldtext(page, base, get_prev)
            if "origin" in which: await run_origin(page, get_prev, html)
            if "equip" in which: await run_equip(page, get_prev, html)
            if "traits" in which: await run_traits(page, get_prev, html)
            if "featspells" in which: await run_featspells(page, get_prev)
            check("no page error in the new build", page.errs == [], page.errs)
            await b.close()
    print("\n" + ("ALL PASS" if not fails else f"{len(fails)} FAILED: " + "; ".join(fails)))
    return 1 if fails else 0

if __name__ == "__main__":
    if sys.argv[1:] == ["emit"]: emit(); sys.exit(0)
    ALL = ["registry", "genie", "groups", "optfeats", "languages", "migrate", "backgrounds", "feats", "oldtext", "origin", "equip", "traits", "featspells"]
    sys.exit(asyncio.run(main([a for a in sys.argv[1:] if a in ALL] or ALL)))
