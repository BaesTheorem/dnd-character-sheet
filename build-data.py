#!/usr/bin/env python3
"""
Build a trimmed source-data subset for the character sheet from a local 5eTools copy.

It reads content from a local 5eTools data folder and writes a trimmed source-data.json that the sheet
consumes.

Which book to extract defaults to the 2014 Player's Handbook ("PHB"); pass another 5eTools source code
to extract that book instead. The in-browser loader (Settings -> Source books) is the equivalent for
loading any book live; this is the offline/CLI baker.

Set the source folder via the FIVETOOLS_DATA env var, or it defaults to ~/My Drive/5etools/data.
Re-run this if the 5eTools data updates.  Usage:
    python3 build-data.py            # Player's Handbook (2014)
    python3 build-data.py XGE        # Xanathar's Guide to Everything
    SOURCE_BOOK=TCE python3 build-data.py
"""
import json, os, re, sys

SRC = os.environ.get("FIVETOOLS_DATA", os.path.expanduser("~/My Drive/5etools/data"))
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "source-data.json")
# 5eTools source code of the book to extract (CLI arg wins, then env var, default 2014 PHB; 2024 book is "XPHB")
SRC_TAG = (sys.argv[1] if len(sys.argv) > 1 else os.environ.get("SOURCE_BOOK", "PHB")).upper()
BOOK_NAMES = {"PHB": "Player's Handbook (2014)"}   # friendly names; others fall back to books.json then the code
DATA_VERSION = 33  # bump when the extracted data SHAPE changes; the app discards stored data of an older version
# v13: subclass featChoices + opt/optGroup, class mcReq/mcProf. v14: subclass `choosers`. v15: `futuristic` list. v16: tool/instrument lists exclude magic items. v17: `modern` list. v18: race `flavor` (lore) from fluff-races.json. v19/v20 (spellBonusItems etc.) were applied to the committed sheet WITHOUT a build-data.py rebuild — this script is BEHIND the baked #source-data on those fields; do NOT run a full rebuild without reconciling them first. v21/v22: race `ancestry` = {kind, choices:[{dragon,dmgType,shape,save}], breath:{die,scale}} (Draconic Ancestry → breath weapon + resistance; v22 added the breath progression + Fizban Chromatic/Gem/Metallic variants). v23: race `naturalWeapons`=[{name,die,dmgType,ability}] (claws/horns/bite → feature-attack rows). NOTE: subclass/feat attacks (Soulknife, Armorer, Sun Soul, Polearm Master…) are NOT data — they live in the FEATURE_ATTACKS registry in index.html's app JS. v24: `magicWeapons` {name:{base,bonus,rider}} (equipped named magic weapon → Attacks row) + itemText now also fed for charged magic items (Limited Features). v25 (itemText charged-item expansion) and v26 (per-spell `dmg` field) were ALSO applied to the baked sheet WITHOUT a build-data.py rebuild — same "BEHIND" caveat as v19/v20. v27: `itemSpells` {name:[{n,u}]} = magic-item spell grants (from 5etools `attachedSpells`) → the "Granted Spells" table; build_item_spells() mirrors it here, but the script is still behind on the v19–v26 reconciliation, so do NOT run a full rebuild without reconciling. v28: `attackSpells` [names] = every spell needing an attack roll (5etools `spellAttack`) → the Spell Sniper attack-cantrip filter; build_attack_spells() mirrors it (same BEHIND caveat). v29: `spellUpcast` {name:{up,at}} = per-slot-level damage scaling (from 5etools `@scaledamage`) → the Granted Spells upcast picker; build_spell_upcast() mirrors it. v30: `itemAdvText` {name:text} = a magic item's (dis)advantage sentences → the live "From equipped items" Defenses line (scanned at runtime by scanDefenses); build_item_adv_text() mirrors it (same BEHIND caveat). v31: the in-browser loader (index.html etBook) now ALSO extracts magicWeapons/itemSpells/attackSpells/spellUpcast/itemAdvText (ports of build_magic_weapons/build_variant_weapons/build_item_spells/build_attack_spells/build_spell_upcast/build_item_adv_text) — so a live source load reaches parity with this script. Note the loader is per-source (it filters magicWeapons/attackSpells by the loaded book), whereas this script extracts some of them globally across all 5etools files, so this script's output is a superset for a single book. v32: loader also extracts race `ancestry` (Draconic Ancestry breath weapon, dragon_ancestry port) + `naturalWeapons` (claws/horns/bite, natural_weapons port) — loader↔build-data.py parity now COMPLETE. v33: `optionalFeatures` {name:text} = de-baked invocation/maneuver/metamagic/fighting-style rules text (from optionalfeatures.json EI/MV:B/MM/FS:*); the JS loader (etOptionalFeatures) produces it so the verbatim WotC text lives in the DATA layer, not app code (OPTIONAL_FEATURES + FIGHTING_STYLES consts are now mechanics-only). build_optional_features() mirrors it here (per-source, like the loader). Mirror HTML's DATA_VERSION.
TOOL_TYPES = {"AT", "GS", "INS", "T"}  # artisan's tools, gaming sets, instruments, tools

SCHOOL = {"A":"Abjuration","C":"Conjuration","D":"Divination","E":"Enchantment",
          "V":"Evocation","I":"Illusion","N":"Necromancy","T":"Transmutation"}
DMG = {"S":"slashing","P":"piercing","B":"bludgeoning","R":"radiant","F":"fire",
       "C":"cold","L":"lightning","A":"acid","O":"force","Y":"psychic","T":"thunder","N":"necrotic"}
SIZE = {"T":"Tiny","S":"Small","M":"Medium","L":"Large","H":"Huge","G":"Gargantuan"}
WPROP = {"A":"ammunition","F":"finesse","H":"heavy","L":"light","LD":"loading","R":"reach",
         "S":"special","T":"thrown","2H":"two-handed","V":"versatile"}

# ---- 5eTools {@tag ...} markup -> plain text ----
# Each tag has its own rule for WHICH field a reader sees, so there is no generic "third field" fallback:
# that fallback printed the chapter number of {@quickref difficult terrain||3} and the base damage of
# {@scaledamage 4d6|1-9|1d6}. The rules below are 5etools' own (js/render.js, Renderer.tag.*._getStripped and
# attackTagToFull), and tests/test_tags.py checks them against Renderer.stripTags for every tag in the data.
# Two deliberate differences: "(Recharge 5-6)" keeps a plain hyphen, and "Melee or Ranged" keeps one space.
# etTags() in index.html is the same table in JavaScript. Change both together.
_tag = re.compile(r"\{@(\w+)(?: ([^{}]*))?\}")
_ABIL = {"str":"Strength","dex":"Dexterity","con":"Constitution","int":"Intelligence","wis":"Wisdom","cha":"Charisma"}
_ORD = {"1":"First","2":"Second","3":"Third","4":"Fourth","5":"Fifth"}
# cross-reference tags: field 0 is the name, and THIS field is the display text when the tag has one
_DISPLAY_AT = {t: 2 for t in ("action background boon charoption class condition creature creatureFluff cult deck disease "
    "facility feat hazard item itemProperty itemMastery language legroup object optfeature psionic race raceFluff recipe "
    "reward vehicle vehupgrade sense skill spell status table trap variantrule cite").split()}
_DISPLAY_AT.update({"card": 3, "deity": 3, "subclass": 4, "quickref": 4, "classFeature": 5, "subclassFeature": 7})
_VAR = re.compile(r"<\$([^$]+)\$>")
_VAR_TEXT = {"name": "(name)", "short_name": "(short name)", "title_short_name": "(short title name)", "dc": "({} DC)",
    "spell_dc": "({} spellcasting DC)", "to_hit": "({} to-hit)", "damage_mod": "({} damage modifier)",
    "damage_avg": "(damage average)", "size_mult": "(size multiplier)"}

def _tag_vars(s):   # <$to_hit__dex$> -> "(DEX to-hit)": template stat blocks carry these in place of numbers
    def r(m):
        mode, _, detail = m.group(1).partition("__")
        t = _VAR_TEXT.get(mode)
        return m.group(0) if t is None else t.format(detail.upper())
    return _VAR.sub(r, s) if "<$" in s else s

def _tag_attack(body, roll=False):   # {@atk mw,rw} -> "Melee or Ranged Weapon Attack:"
    groups = [list(g.strip()) for g in body.lower().split(",") if g.strip()]
    if len(groups) > 1:   # a letter shared with a later group is said once, by the later group
        seen = set(groups[-1])
        for i in range(len(groups) - 2, -1, -1):
            kept = [c for c in groups[i] if c not in seen]; seen.update(groups[i]); groups[i] = kept
    def one(g):
        kind = "Melee " if "m" in g else "Ranged " if "r" in g else "Magical " if "g" in g else "Area " if "a" in g else ""
        how = "Weapon " if "w" in g else "Spell " if "s" in g else "Power " if "p" in g else ""
        return (kind + how).strip()
    return " ".join((" or ".join(one(g) for g in groups) + " Attack" + (" Roll" if roll else "")).split()) + ":"

_NUM = re.compile(r"[+-]?\d+(?:\.\d+)?")
def _tag_signed(s):   # "5" -> "+5", "-1" -> "-1"; anything that is not a number stays as written
    t = s.strip()
    if not _NUM.fullmatch(t): return s
    return t if t[0] in "+-" else "+" + t

def _tag_text(tag, body):
    body = _tag_vars(body)
    p = body.split("|")
    f = lambda i: p[i] if len(p) > i else ""
    if tag == "h": return "Hit: "                                  # monster damage-line marker
    if tag == "m": return "Miss: "
    if tag == "hom": return "Hit or Miss: "
    if tag in ("atk", "atkr"): return _tag_attack(body, tag == "atkr")
    if tag in ("damage", "dice", "autodice"): return f(1) or p[0].replace(";", "/")
    if tag in ("scaledamage", "scaledice"): return f(4) or f(2) or p[0]   # base|slot levels|added per level|mode|display: the reader sees what is ADDED per level
    if tag in ("hit", "d20", "initiative"): return f(1) or _tag_signed(p[0])
    if tag == "dc": return "DC " + (f(1) or p[0])
    if tag == "recharge":
        n = p[0].strip() or "6"
        return f"(Recharge {n}-6)" if n.isdigit() and int(n) < 6 else f"(Recharge {n})"
    if tag == "chance": return f(1) or p[0] + " percent"
    if tag == "ability":
        if f(1): return f(1)
        bits = p[0].split(); score = int(bits[1]) if len(bits) > 1 and re.fullmatch(r"-?\d+", bits[1]) else 0
        mod = (score - 10) // 2
        return f"{score} ({'+' if mod >= 0 else ''}{mod})"
    if tag in ("savingThrow", "skillCheck"): return f(1) or p[0]
    if tag == "coinflip": return p[0] or "flip a coin"
    if tag == "hitYourSpellAttack": return p[0] or "your spell attack modifier"
    if tag == "dcYourSpellSave": return p[0] or "your spell save DC"
    if tag == "actSave": return _ABIL.get(body.strip().lower(), body) + " Saving Throw:"
    if tag == "actSaveSuccess": return "Success:"
    if tag == "actSaveFail": return (_ORD.get(p[0].strip(), p[0]) + " Failure:") if p[0].strip() else "Failure:"
    if tag == "actSaveFailBy": return f"Failure by {p[0]} or More:"
    if tag == "actSaveSuccessOrFail": return "Failure or Success:"
    if tag == "actTrigger": return "Trigger:"
    if tag == "actResponse": return "Response\u2014" if "d" in body else "Response:"
    if tag == "area":
        fl = f(2)
        return p[0] if "x" in fl else ("Area " if "u" in fl else "area ") + p[0]
    if tag == "homebrew":
        new, old = p[0], f(1)
        if new and old: return f'{new} [this is a homebrew addition, replacing the following: "{old}"]'
        return f"{new} [this is a homebrew addition]" if new else f"[the following text has been removed due to homebrew: {old}]"
    at = _DISPLAY_AT.get(tag)
    if at is not None and len(p) > at and p[at].strip(): return p[at]
    return p[0]   # every other tag, and a cross-reference with no display text: its first field

def render_tags(s):
    if not isinstance(s, str): return s
    prev = None
    while prev != s:
        prev = s
        s = _tag.sub(lambda m: _tag_text(m.group(1), m.group(2) or ""), s)
    return s

# An entry is a string, a list, or an object with a "type". Most objects hold their text in "entries". Three kinds
# do not, and until 2.182.0 they came out as the bare name ("Spell", "• Bite"):
#   abilityDc / abilityAttackMod / abilityGeneric: the formula line of a class feature. It has no text in the data,
#     so the line is built the way 5etools builds it for a 2014 book (js/render.js _renderAbilityDc, "classic" style).
#   item / itemSub / itemSpell with one "entry": a list item with a bold lead-in ("Bite. Your mouth transforms…").
#     5etools adds the period only after a name that has no end mark of its own (_renderItemSubtypes_isAddPeriod).
# etText() in index.html is the same function in JavaScript. Change both together (tests/test_tags.py compares them).
_NAME_END = '.,!?;:"'
def _attr_choose(atts):   # 5etools Parser.attrChooseToFull: ["int"] -> "Intelligence modifier"
    full = [_ABIL.get(a, a) for a in atts or []]
    if len(full) == 1: return full[0] + (" ability" if atts[0] == "spellcasting" else "") + " modifier"
    return " or ".join(full) + " modifier (your choice)"

def entries_to_text(e):
    if isinstance(e, str): return render_tags(e)
    if isinstance(e, list): return "\n".join(t for t in (entries_to_text(x) for x in e) if t)
    if isinstance(e, dict):
        t = e.get("type")
        if t == "list":
            return "\n".join("• " + entries_to_text(i) for i in e.get("items", []))
        if t == "table": return ""
        name = render_tags(e.get("name")) if isinstance(e.get("name"), str) else ""
        if t == "abilityDc": return f"{name} save DC = 8 + your proficiency bonus + your {_attr_choose(e.get('attributes'))}"
        if t == "abilityAttackMod": return f"{name} attack modifier = your proficiency bonus + your {_attr_choose(e.get('attributes'))}"
        if t == "abilityGeneric":
            return ((name + " = " if name else "") + entries_to_text(e.get("text") or "")
                    + (" " + _attr_choose(e["attributes"]) if e.get("attributes") else "")).strip()
        if t in ("item", "itemSub", "itemSpell") and e.get("entry"):
            body = entries_to_text(e["entry"])
            if not (name and body): return name or body
            dot = t != "itemSpell" and e.get("nameDot") is not False and name[-1] not in _NAME_END
            return f"{name}{'.' if dot else ''} {body}"
        inner = entries_to_text(e.get("entries", []))
        if name and inner: return f"{name}{'' if (name[-1] in _NAME_END or e.get('nameDot') is False) else '.'} {inner}"   # a heading that ends in its own mark takes no period
        return name or inner
    return ""

def render_prof_list(lst):
    out = []
    for x in lst or []:
        out.append(render_tags(x) if isinstance(x, str) else render_tags(x.get("proficiency", "")) or "")
    return [x for x in out if x]

def load(*parts):
    return json.load(open(os.path.join(SRC, *parts)))
def is_src(x): return x.get("source") == SRC_TAG       # belongs to the book we're extracting
# Known 2024 ("One D&D") source codes (mirror index.html's RULESET_2024). Belt-and-suspenders next to the date rule.
_R2024 = {"XPHB", "XDMG", "XMM", "XSCREEN", "XSAC", "ABH", "FRAIF", "FRHOF", "NF", "LFL", "EFA"}
_pub_cache = None
def _published(code):                                  # 5eTools publish date for a source code, from books.json + adventures.json
    global _pub_cache
    if _pub_cache is None:
        _pub_cache = {}
        for fn in ("books.json", "adventures.json"):
            try: data = load(fn)
            except Exception: continue
            for b in data.get("book", []) + data.get("adventure", []):
                c = b.get("id") or b.get("source")
                if c: _pub_cache[c] = b.get("published", "")
    return _pub_cache.get(code, "") or _pub_cache.get((code or "").upper(), "")
def is_2024(x):                                        # XPHB/XDMG/2024 entry — out of scope for this 2014-rules sheet
    # NOTE: 5eTools leaves `edition` UNSET on many 2024 reprints (e.g. XDMG's "Bag of Tricks"), so the old edition-only
    # check silently missed them and their 2024 text overwrote the 2014 version on a name collision. Also key on the
    # source code + publish date (the 2024 PHB launch), mirroring index.html's isBook2024, so the guard actually fires.
    ed = (x.get("edition") or "").lower()
    if ed: return ed == "one" or "2024" in ed
    src = x.get("source") or ""
    if src.upper() in _R2024: return True
    return _published(src) >= "2024-09-01"
def book_name(code):                                   # friendly title for _meta.book
    if code in BOOK_NAMES: return BOOK_NAMES[code]
    try:
        for b in load("books.json").get("book", []):
            if (b.get("id") or b.get("source")) == code: return b.get("name", code)
    except Exception: pass
    return code

# ---- Races (+ subraces) ----
def _traits(entries):
    return [{"name": t.get("name",""), "text": entries_to_text(t.get("entries",[]))}
            for t in entries if isinstance(t, dict) and t.get("name")]

_NW_DMG = "acid|bludgeoning|cold|fire|force|lightning|necrotic|piercing|poison|psychic|radiant|slashing|thunder"
_NW_AB = {"strength":"str","dexterity":"dex","constitution":"con","wisdom":"wis","intelligence":"int","charisma":"cha"}
_NW_WORD = r"claws?|bite|horns?|hoo(?:f|ves)|talons?|fangs?|maw|ram|tail|tusks?|gore|beak"
def natural_weapons(traits):
    """Racial natural-weapon attacks [{name,die,dmgType,ability}] parsed from trait prose
    ("you can use your claws to make unarmed strikes… 1d6 + your Strength modifier slashing").
    Name = trait name if it's a body-part word, else the body part from the sentence."""
    out = {}
    for t in traits:
        nm, tx = t.get("name", ""), t.get("text", "")
        tx = "\n".join(l for l in tx.split("\n") if not l.startswith("• "))   # a list holds options to pick from (a Shifter's Longtooth fangs): a choice is not a grant
        if not re.search(r"unarmed strike|natural weapon|simple melee weapon", tx, re.I):
            continue
        for sent in re.split(r'(?<=[.;])\s+', tx):
            m = re.search(r'(\d+d\d+)', sent)
            ty = re.search(r'\b(' + _NW_DMG + r')\s+damage', sent, re.I)
            if not (m and ty and re.search(r'unarmed strike|natural weapon|on a hit|with (?:it|them|this)', sent, re.I)):
                continue
            ab = re.search(r'your\s+(Strength|Dexterity|Constitution|Wisdom|Intelligence|Charisma)\s+modifier', tx, re.I)
            name = nm if re.search(_NW_WORD, nm, re.I) else None
            if not name:
                bw = re.search(_NW_WORD, sent, re.I) or re.search(_NW_WORD, tx, re.I)
                name = bw.group(0).title() if bw else nm
            out.setdefault(name, {"name": name, "die": m.group(1), "dmgType": ty.group(1).lower(),
                                  "ability": _NW_AB.get((ab.group(1).lower() if ab else "strength"), "str")})
            break
    return list(out.values())

def _speed(r):
    sp = r.get("speed")
    return sp if isinstance(sp, int) else (sp or {}).get("walk", 30)

def _speed_extra(r):     # non-walk movement modes (fly/swim/climb/burrow); True = equal to walking speed
    sp = r.get("speed")
    if not isinstance(sp, dict): return ""
    walk, out = sp.get("walk", 30), []
    for mode in ("fly", "swim", "climb", "burrow"):
        v = sp.get(mode)
        if v is None or v is False: continue
        out.append(f"{mode} {walk if v is True else v} ft.")
    return ", ".join(out)

def _race_spell_names(r):   # concrete cantrip/innate spell names a race grants (for the Racial Spells reminder)
    names = []
    for blk in r.get("additionalSpells") or []:
        for k in ("known", "innate", "prepared"):
            if blk.get(k): _collect_spell_names(blk[k], names)
    seen, out = set(), []
    for n in (_titlecase(_clean(x)) for x in names):
        if n and n not in seen: seen.add(n); out.append(n)
    return out

def race_langs(r):
    out = []
    for blk in r.get("languageProficiencies") or []:
        for k, v in blk.items():
            if v is True: out.append(k[:1].upper() + k[1:])
            elif isinstance(v, int) and v:
                kind = {"anyStandard": " (standard)", "anyExotic": " (exotic)", "any": ""}.get(k, " (" + k + ")")
                out.append(f"{v} language{'s' if v > 1 else ''} of your choice{kind}")
    return out

def lang_choose(r):                                 # number of free language choices a race grants
    n = 0
    for blk in r.get("languageProficiencies") or []:
        if not isinstance(blk, dict): continue
        for k, v in blk.items():
            if k in ("any", "anyStandard", "anyExotic") and isinstance(v, int): n += v
            elif k == "choose" and isinstance(v, dict): n += v.get("count", 1)
    return n

def feat_grants(r):                                 # number of feats a race/subrace grants (Variant Human = 1)
    n = 0
    for fg in (r.get("feats") or []):
        if isinstance(fg, dict):
            if "any" in fg: n += fg.get("any") or 1
            elif "anyFromCategory" in fg: n += (fg["anyFromCategory"].get("count") or 1)
            else: n += 1                            # specific granted feat
        elif fg: n += 1
    return n

def _merge_prof(a, b):   # union two prof blocks (base race + subrace), preserving order, dedup
    out = {}
    for k in ("skills", "tools", "languages", "weapons", "armor", "other"):
        merged = list((a or {}).get(k, [])) + list((b or {}).get(k, []))
        if merged: out[k] = list(dict.fromkeys(merged))
    ch = (a or {}).get("skillChoose") or (b or {}).get("skillChoose")
    if ch: out["skillChoose"] = ch
    return out

def _race_fluff(entries):
    """Flatten a race's fluff lore into [{name,text}] sections (loose intro paragraphs collapse into one leading "" section)."""
    out, intro = [], []
    def walk(lst):
        for e in (lst if isinstance(lst, list) else [lst]):
            if isinstance(e, str):
                t = render_tags(e)
                if t: intro.append(t)
            elif isinstance(e, dict):
                if e.get("type") == "quote": continue
                if e.get("name") and e.get("entries"):
                    t = entries_to_text(e["entries"])
                    if t: out.append({"name": e["name"], "text": t})
                elif e.get("entries"):
                    walk(e["entries"])
    walk(entries)
    if intro: out.insert(0, {"name": "", "text": "\n\n".join(intro)})
    return out

def _race_flavor_map():
    """(name, book) -> [{name,text}] flavor sections, from the fluff-races file (if present). Every book is in it:
    a subrace with no lore of its own shows its parent's, and the parent can be in another book."""
    try: fl = load("fluff-races.json")
    except Exception: return {}
    return {(f["name"], f.get("source")): _race_fluff(f.get("entries", []))
            for f in fl.get("raceFluff", []) if f.get("entries")}

# 5eTools stores a subrace as what differs from its parent race, and its site merges the two with these rules
# (Renderer.race._getMergedSubrace). Until 2.185.0 this file extracted each half and added the results, which is a
# different rule: a parent trait that the subrace replaces stayed (a Dispater tiefling kept Infernal Legacy), a field
# that the subrace overrides was summed (a Mark of Storm half-elf got the half-elf's Charisma bonus and its own), and
# the parent came from the race NAME alone, so a book that prints the race again supplied the wrong one.
_SUBRACE_DROP = ("subraces", "srd", "srd52", "basicRules", "basicRules2024", "_versions", "hasFluff", "hasFluffImages", "reprintedAs")
def subrace_name(race_name, sub_name):                 # "Elf (Kaladesh)" + "Vahadar" -> "Elf (Kaladesh; Vahadar)"
    if not sub_name: return race_name
    m = re.match(r"^(.*?)\((.*?)\)$", race_name or "")
    return f"{m.group(1)}({m.group(2)}; {sub_name})" if m else f"{race_name} ({sub_name})"
def merge_subrace(race, sr):
    """The race entry that a subrace makes with its parent, as 5eTools itself builds it."""
    cpy, sr = json.loads(json.dumps(race)), json.loads(json.dumps(sr))
    for k in _SUBRACE_DROP: cpy.pop(k, None)
    ow = dict(sr.get("overwrite") or {})
    if any(isinstance(e, dict) and str((e.get("data") or {}).get("overwrite") or "").lower().strip() == "languages" for e in sr.get("entries") or []):
        ow["languageProficiencies"] = True             # a subrace that prints its own Languages trait has its own language list. 5eTools sets the flag on the human with the Mark of Finding and not on the half-orc, which then also keeps Orc
    cpy["name"] = subrace_name(cpy.get("name"), sr.pop("name", None))
    sr.pop("raceName", None); sr.pop("raceSource", None)
    if sr.get("ability") is not None:                  # records merge index by index: Dwarf {con 2} + Hill {wis 1} = {con 2, wis 1}
        if ow.get("ability") or not cpy.get("ability"): cpy["ability"] = [{} for _ in sr["ability"]]
        if len(cpy["ability"]) != len(sr["ability"]): raise ValueError(f"{cpy['name']}: the race and the subrace have ability lists of different lengths")
        for k, o in enumerate(sr.pop("ability")): cpy["ability"][k].update(o)
    if sr.get("entries") is not None:                  # a trait with data.overwrite takes the place of the parent trait of that name
        ents = cpy.setdefault("entries", [])
        for ent in sr.pop("entries"):
            target = (ent.get("data") or {}).get("overwrite") if isinstance(ent, dict) else None
            at = next((k for k, e in enumerate(ents) if isinstance(e, dict) and str(e.get("name") or "").lower().strip() == str(target).lower().strip()), None) if target else None
            if at is None: ents.append(ent)
            else: ents[at] = ent
    for k in ("traitTags", "languageProficiencies"):
        if sr.get(k) is not None: cpy[k] = sr[k] if ow.get(k) else (cpy.get(k) or []) + sr[k]; del sr[k]
    if sr.get("skillProficiencies") is not None:
        mine, theirs = cpy.get("skillProficiencies"), sr.pop("skillProficiencies")
        if not mine or ow.get("skillProficiencies"): cpy["skillProficiencies"] = theirs
        else:
            if len(mine) > 1 or len(theirs) > 1: raise ValueError(f"{cpy['name']}: a skill choice list with more than one record does not merge")
            mine[0].update(theirs[0])
    cpy.update(sr)                                     # each other field of the subrace replaces the parent's (speed, darkvision, resist, additionalSpells, ...)
    return {k: v for k, v in cpy.items() if v is not None}   # a field that the subrace sets to null is gone

def _race_out(r, fl):
    """One race of the sheet from one 5eTools race entry: a plain race, or a subrace already merged with its parent."""
    ro = {"name": r["name"], "ability": list(r.get("ability") or []),
          "size": "/".join(SIZE.get(s, s) for s in r.get("size", [])) or "Medium",
          "speed": _speed(r), "speedExtra": _speed_extra(r), "traits": _traits(r.get("entries", [])), "featGrants": feat_grants(r), "prof": prof_block(r), "resist": damage_resist(r),
          "darkvision": r.get("darkvision") or 0, "langChoose": lang_choose(r), "spells": _race_spell_names(r), "flavor": fl}
    for k, v in ro["prof"].items():                    # a merged race can name a language two times (the parent's Common and the subrace's)
        if isinstance(v, list): ro["prof"][k] = list(dict.fromkeys(v))
    rexp, anc = _extract_spells(r)[1], dragon_ancestry(r)
    if rexp: ro["expanded"] = rexp   # e.g. dragonmark "Spells of the Mark"
    if anc: ro["ancestry"] = anc     # full {kind, choices, breath}: the ancestry picker and the breath-weapon attack (Draconblood and Ravenite print their own table)
    nw = natural_weapons(ro["traits"])   # claws/horns/bite… → feature-attack rows
    if nw: ro["naturalWeapons"] = nw
    if isinstance(r.get("lineage"), str): ro["lineage"] = r["lineage"]   # a race of the newer format (lineage_race gave it its languages)
    if "NPC Race" in (r.get("traitTags") or []): ro["npc"] = True         # a monster entry of the Dungeon Master's Guide: the race picker does not show it
    return ro

def lineage_race(r):
    """A race of the newer race format prints no language list: its book gives one rule for each such race, Common and
    one other language. 5etools marks the race with a `lineage` string and adds the list in its code
    (Renderer.race.mergeSubraces), before a subrace merges with it. The mirror of etLineageRace in index.html."""
    if not isinstance(r.get("lineage"), str) or r.get("edition") not in (None, "classic") or r.get("languageProficiencies") is not None: return r
    return dict(r, languageProficiencies=[{"common": True, "anyStandard": 1}])

def race_pool(raw):
    """{(name, source): entry} for each 2014 race, with a `_copy` entry filled from the entry it copies. A 2024 race
    never goes in: it shares races.json with the 2014 ones."""
    every = {(str(r.get("name", "")).lower(), str(r.get("source", "")).lower()): r for r in raw.get("race", [])}
    return {(r["name"], r.get("source")): lineage_race(resolve_copy(r, every)) for r in raw.get("race", []) if not is_2024(r)}

def subrace_copy(s, raw):
    """A `_copy` subrace filled from the subrace it copies (Amonkhet's human copies the PHB variant human). The copied
    entry is named by its own name and book and by its parent's."""
    c = s.get("_copy")
    if not c: return s
    src = next((x for x in raw.get("subrace", []) if x is not s and x.get("name") == c.get("name") and x.get("source") == c.get("source")
                and x.get("raceName") == c.get("raceName") and (x.get("raceSource") or "PHB") == (c.get("raceSource") or "PHB")), None)
    if src is None: return s
    return resolve_copy(dict(s, _copy=dict(c, name="\x00", source="\x00")), {("\x00", "\x00"): src})

def merged_races(raw):
    """[(entry, book, parent)]: each 2014 race of races.json as a whole 5etools entry. entry = the race, or the subrace
    merged with its parent. parent = the parent entry of a named subrace, None for a race. The mirror of etMergedRaces
    in index.html."""
    out, pool = [], race_pool(raw)
    subs = [s for s in map(lambda x: subrace_copy(x, raw), raw.get("subrace", [])) if not is_2024(s) and s.get("raceName")]
    for (name, source), r in pool.items():
        plain = next((s for s in subs if not s.get("name") and (s.get("source") or source) == source and s["raceName"] == name and (s.get("raceSource") or "PHB") == source), None)
        out.append((merge_subrace(r, plain) if plain else r, source, None))   # an unnamed subrace is the standard form of its race
    for s in subs:
        if not s.get("name"): continue
        parent = pool.get((s["raceName"], s.get("raceSource") or "PHB"))   # the parent by name AND book: MPMM prints Aasimar and Shifter again, and their subraces belong to the older book
        if parent is None: continue
        out.append((merge_subrace(parent, s), s.get("source") or parent.get("source"), parent))   # a subrace with no book of its own is in its parent's
    return out

def build_races(raw):
    out, flavor = [], _race_flavor_map()
    for m, source, parent in merged_races(raw):
        if source != SRC_TAG: continue
        if parent is None: out.append(_race_out(m, flavor.get((m["name"], SRC_TAG), []))); continue
        fl = flavor.get((m["name"], SRC_TAG))
        if fl is None: fl = flavor.get((parent["name"], parent.get("source")), [])   # a subrace with no lore of its own shows its parent's
        so = _race_out(m, fl)
        so["subraceOf"], so["psrc"] = parent["name"], parent.get("source")   # psrc: the parent's book. It also tells the app that this entry is whole (resolveSubraces adds nothing to it)
        out.append(so)
    for o in out:
        if "custom lineage" in o["name"].lower(): o["variableSkillDarkvision"] = True   # TCE: skill OR darkvision
    return out

def skills_from(spo):
    fixed, choose = [], None
    for blk in spo or []:
        for k, v in blk.items():
            if k == "choose" and isinstance(v, dict):
                choose = {"from": v.get("from", []), "count": v.get("count", 1)}
            elif v is True:
                fixed.append(k)
            elif k == "any" and isinstance(v, int):
                choose = {"from": [], "count": v}
    return fixed, choose

# ---- Shared proficiency normalization (races / backgrounds / feats / classes) ----
def _clean(s):           # strip 5eTools {@item ...|...} markup, the |source suffix, and #level tags
    return render_tags(str(s)).split("|")[0].split("#")[0].strip()
def _titlecase(s):
    return " ".join((w[:1].upper() + w[1:]) if w else w for w in str(s).split(" "))
def _chooser_option_blocks(entries):   # every `options` block referencing sub-features → (options, count). The caller decides which are real "choose one" choosers (see build_classes).
    out = []
    def walk(e):
        if isinstance(e, list):
            for x in e: walk(x)
        elif isinstance(e, dict):
            if e.get("type") == "options":
                refs = []
                for o in e.get("entries", []) or []:
                    if isinstance(o, dict):
                        ref = (o.get("subclassFeature") if o.get("type") == "refSubclassFeature"
                               else o.get("optionalfeature") if o.get("type") == "refOptionalfeature" else None)   # match JS: only typed refs
                        if ref: refs.append(str(ref).split("|")[0].strip())
                if refs: out.append((refs, e.get("count")))
            for x in e.get("entries", []) or []: walk(x)
    walk(entries)
    return out
def normalize_subclass(sub):   # mirror of JS normalizeSubclass: derive opt/optGroup tags + featChoices from features + choosers
    feats, choosers = sub.get("features", []), sub.get("choosers", [])
    ref_names = set()
    for c in choosers:
        for n in c.get("options", []): ref_names.add(n)
    for f in feats:
        if f.get("name") in ref_names:
            f["opt"] = f["name"]
            g = next((c for c in choosers if c["level"] == f.get("level", 1)), None)
            f["optGroup"] = g["name"] if g else f.get("optGroup", "")
        else:
            f.pop("opt", None); f.pop("optGroup", None)
    present = lambda c: [n for n in c.get("options", []) if any(f.get("name") == n for f in feats)]
    groups = {}
    for c in sorted(choosers, key=lambda c: c["level"]):
        groups.setdefault("|".join(sorted(present(c))), []).append(c)
    fc = []
    for g in groups.values():
        opts = present(g[0])
        if opts: fc.append({"label": g[0]["name"], "options": opts, "levels": [c["level"] for c in g]})
    sub["featChoices"] = fc
_ANY_LABELS = {"any": "of your choice", "anyStandard": "standard language of your choice",
    "anyExotic": "exotic language of your choice", "anyArtisansTool": "artisan's tools of your choice",
    "anyTool": "tools of your choice", "anyMusicalInstrument": "musical instrument of your choice",
    "anyGamingSet": "gaming set of your choice", "anyInstrument": "instrument of your choice",
    "anySkill": "skill of your choice"}
def _pretty(tok):        # render a 5eTools proficiency token readably ("anyGamingSet" -> "any gaming set")
    t = str(tok)
    if t in _ANY_LABELS: return _ANY_LABELS[t]
    if t.startswith("any"): return "any " + " ".join(w.lower() for w in re.findall(r"[A-Z][a-z]*|[a-z]+", t[3:]))
    return _titlecase(_clean(t))
def _norm_prof(arr):     # -> list of display strings: fixed proficiencies + "choose N (...)" phrases
    out = []
    for blk in arr or []:
        if isinstance(blk, str): out.append(_titlecase(_clean(blk))); continue
        if not isinstance(blk, dict): continue
        for k, v in blk.items():
            if k == "choose":
                for ch in (v if isinstance(v, list) else [v]):
                    if not isinstance(ch, dict): continue
                    cnt = ch.get("count", ch.get("amount", 1))
                    frm = [_pretty(x) for x in ch.get("from", [])]
                    out.append(f"choose {cnt} ({', '.join(frm)})" if frm else f"choose {cnt}")
            elif v is True: out.append(_titlecase(_clean(k)))
            elif isinstance(v, int) and v: out.append(f"{v} {_ANY_LABELS.get(k, _pretty(k))}")
    return out
# Class starting tools come from the human-readable `tools` prose (not the structured toolProficiencies): only the
# prose preserves "X or Y" either/or choices, which the structured form flattens into two independent grants. Emits
# canonical tokens the sheet's tool-picker resolves:
#   "Herbalism Kit"                                            (concrete)
#   "3 musical instrument of your choice"                      (single kind, N picks)
#   "1 artisan's tools or musical instrument of your choice"   (either/or — ONE pick spanning both kinds)
_TOOL_NUMWORD = {"a": 1, "an": 1, "any": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
def _tool_kind(phrase):
    p = phrase.lower()
    if "artisan" in p: return "artisan's tools"
    if "instrument" in p: return "musical instrument"
    return None
def _tool_count(phrase):
    for w in re.findall(r"\d+|[a-z]+", phrase.lower()):
        if w.isdigit(): return int(w)
        if w in _TOOL_NUMWORD: return _TOOL_NUMWORD[w]
    return 1
def _norm_class_tools(lst):
    out = []
    for raw in lst or []:
        s = _clean(raw); low = s.lower()
        if "artisan" not in low and "instrument" not in low and "of your choice" not in low:
            out.append(_titlecase(s)); continue                       # concrete tool (Herbalism Kit, Thieves' Tools)
        kinds = []
        for part in re.split(r"\bor\b", s, flags=re.I):               # "X or Y" → choice across kinds
            k = _tool_kind(part)
            if k and k not in kinds: kinds.append(k)
        if len(kinds) >= 2: out.append("1 " + " or ".join(kinds) + " of your choice")   # either/or = one pick
        elif len(kinds) == 1: out.append(f"{_tool_count(s)} {kinds[0]} of your choice")
        else: out.append(_titlecase(s))
    return out
def prof_block(obj):     # structured skills (for checkboxes) + display lists for the Proficiencies box
    sk_fixed, sk_choose = skills_from(obj.get("skillProficiencies"))
    out = {}
    if sk_fixed: out["skills"] = sk_fixed
    if sk_choose: out["skillChoose"] = sk_choose
    for key, dest in (("toolProficiencies", "tools"), ("languageProficiencies", "languages"),
                      ("weaponProficiencies", "weapons"), ("armorProficiencies", "armor")):
        v = _norm_prof(obj.get(key))
        if v: out[dest] = v
    stl = _norm_prof(obj.get("skillToolLanguageProficiencies"))
    if stl: out["other"] = stl
    return out
def feat_ability(arr):   # {fixed:{abbr:n}, choose:{from,amount}} | None
    fixed, choose = {}, None
    for blk in arr or []:
        if not isinstance(blk, dict): continue
        if isinstance(blk.get("choose"), dict):
            choose = {"from": blk["choose"].get("from", []), "amount": blk["choose"].get("amount", 1)}
        else:
            for k, v in blk.items():
                if isinstance(v, int): fixed[k] = fixed.get(k, 0) + v
    return {"fixed": fixed, "choose": choose} if (fixed or choose) else None
def feat_saves(arr):     # {fixed:[abbr], choose:{from}} | None  (e.g. Resilient)
    fixed, choose = [], None
    for blk in arr or []:
        if not isinstance(blk, dict): continue
        if isinstance(blk.get("choose"), dict): choose = {"from": blk["choose"].get("from", [])}
        else:
            for k, v in blk.items():
                if v is True: fixed.append(k)
    return {"fixed": fixed, "choose": choose} if (fixed or choose) else None
def damage_resist(obj):  # damage resistances as display strings (e.g. Dwarf poison, Tiefling fire)
    out = []
    for r in obj.get("resist") or []:
        if isinstance(r, str): out.append(_titlecase(r))
        elif isinstance(r, dict):
            if isinstance(r.get("choose"), dict):
                frm = [_titlecase(x) for x in r["choose"].get("from", [])]
                out.append(f"choose {r['choose'].get('count',1)} ({', '.join(frm)})")
            elif r.get("resist"): out.append(_titlecase(", ".join(r["resist"]) if isinstance(r["resist"], list) else str(r["resist"])))
    return out

def _anc_find(pred, o):
    if isinstance(o, dict):
        if pred(o): return o
        for v in o.values():
            t = _anc_find(pred, v)
            if t: return t
    elif isinstance(o, list):
        for x in o:
            t = _anc_find(pred, x)
            if t: return t
    return None

def _breath_progression(txt):   # base dice + die size + scaling thresholds from the Breath Weapon prose
    m = re.search(r'(\d+)d(\d+)', txt or "")
    if not m: return None
    base, die = int(m.group(1)), int(m.group(2))
    levels = [int(x) for x in re.findall(r'(\d+)(?:st|nd|rd|th)\s+level', txt or "") if int(x) > 1][:3]
    return {"die": die, "scale": [[1, base]] + [[L, base + 1 + i] for i, L in enumerate(levels)]}

def _breath_shape_save(txt):    # shape + save from prose (Fizban variants: uniform across ancestries)
    sm = re.search(r'(\d+)[- ]?foot\s+(line|cone)', txt or "", re.I)
    shape = f"{sm.group(1)} ft. {sm.group(2).lower()}" if sm else ""
    sv = re.search(r'(Strength|Dexterity|Constitution|Intelligence|Wisdom|Charisma)\s+saving throw', txt or "", re.I)
    return shape, (sv.group(1)[:3].title() if sv else "Dex")

def dragon_ancestry(r):
    """Full Draconic Ancestry object {kind, choices:[{dragon,dmgType,shape,save}], breath:{die,scale}}
    so the sheet can offer an ancestry picker and derive the breath-weapon attack + resistance.
    Handles PHB (3-col table → shape+save per row; 2d6 @1/6/11/16) AND Fizban Chromatic/Gem/Metallic
    (2-col table + uniform shape/save from the Breath Weapon prose; 1d10 @1/5/11/17). None if no table."""
    entries = r.get("entries", [])
    tbl = _anc_find(lambda o: o.get("type") == "table" and "ancestry" in str(o.get("caption", "")).lower(), entries)
    if not tbl: return None
    bw = _anc_find(lambda o: o.get("name") == "Breath Weapon" and o.get("entries"), entries)
    bw_txt = entries_to_text(bw.get("entries", [])) if bw else ""
    breath = _breath_progression(bw_txt) or {"die": 6, "scale": [[1, 2], [6, 3], [11, 4], [16, 5]]}
    cols = len(tbl.get("colLabels") or [])
    choices = []
    if cols >= 3:                                                          # PHB: Dragon | Damage Type | Breath Weapon
        for row in tbl.get("rows", []):
            if len(row) < 3: continue
            dragon, dmg, cell = _clean(str(row[0])).strip(), _titlecase(_clean(str(row[1])).strip()), _clean(str(row[2])).strip()
            m = re.search(r'\(([A-Za-z]+)\.?\s*save\)', cell)
            save = (m.group(1)[:3].title() if m else "Dex")
            shape = re.sub(r'\s*\([^)]*\)\s*$', '', cell).strip()
            if dragon and dmg: choices.append({"dragon": dragon, "dmgType": dmg, "shape": shape, "save": save})
    else:                                                                  # Fizban: Dragon | Damage Type (shape+save from prose)
        sh, sv = _breath_shape_save(bw_txt)
        for row in tbl.get("rows", []):
            if len(row) < 2: continue
            dragon, dmg = _clean(str(row[0])).strip(), _titlecase(_clean(str(row[1])).strip())
            if dragon and dmg: choices.append({"dragon": dragon, "dmgType": dmg, "shape": sh, "save": sv})
    return {"kind": "draconic", "choices": choices, "breath": breath} if choices else None

def bg_equipment(b):                                # starting items + gold a background provides
    items, gold, bare = [], 0.0, 0.0
    for group in (b.get("startingEquipment") or []):
        if not isinstance(group, dict): continue
        entries = group["_"] if "_" in group else (next(iter(group.values())) if group else [])  # all of "_", else first choice
        for e in entries:
            if isinstance(e, str):
                nm = e.split("|")[0].strip()
                if nm: items.append({"n": nm, "q": 1})
            elif isinstance(e, dict):
                if e.get("containsValue"): gold += e["containsValue"] / 100.0   # copper → gp
                if e.get("value") and not e.get("item"): bare += e["value"] / 100.0   # coins with no pouch ("and 1 sp": Haunted One, Hermit, Investigator, Plaintiff)
                nm = (render_tags(e.get("displayName") or e.get("special") or "") or (e.get("item") or "").split("|")[0]).strip()   # a "special" line can hold a tag: render it, do not cut it at the tag's "|"
                if nm: items.append({"n": nm, "q": e.get("quantity", 1) or 1})
    if bare:                                       # the Equipment line names the coins too: it wins (Investigator: "and 10 gp", the data says 10 cp)
        line = next((i.get("entry") for e in b.get("entries", []) if isinstance(e, dict) and e.get("type") == "list"
                     for i in e.get("items", []) if isinstance(i, dict) and str(i.get("name", "")).startswith("Equipment")), "")
        m = re.search(r"(\d+)\s*(gp|sp|cp)\s*$", render_tags(line) if isinstance(line, str) else "")
        if m: bare = int(m.group(1)) * {"gp": 1, "sp": 0.1, "cp": 0.01}[m.group(2)]
    gold += bare
    return {"items": items, "gold": int(gold) if gold == int(gold) else round(gold, 2)}

# 5eTools does not copy these keys from the parent of a `_copy` entry (unless `_preserve` names them).
_COPY_SKIP = {"page", "otherSources", "srd", "srd52", "basicRules", "freeRules2024", "reprintedAs", "hasFluff", "hasFluffImages", "hasToken", "_versions"}
def resolve_copy(e, pool, depth=0):
    """A `_copy` entry with the fields of its parent: {(name, source) lowercased: entry} is the pool. A variant background
    ("Variant Noble (Knight)") holds only what differs from its parent, so without this it is an empty shell: no skills,
    no tools, no feature, no equipment. Array mods: replaceArr and insertArr (the two that backgrounds use), appendArr
    and prependArr, and replaceTxt (a race that swaps a word in the text it copies)."""
    c = e.get("_copy")
    if not c or depth > 5: return e
    parent = pool.get((str(c.get("name", "")).lower(), str(c.get("source", "")).lower()))
    if parent is None: return e
    parent = resolve_copy(parent, pool, depth + 1); keep = c.get("_preserve") or {}
    out = {k: json.loads(json.dumps(v)) for k, v in parent.items() if k not in _COPY_SKIP or k in keep}
    out.update({k: v for k, v in e.items() if k != "_copy"})
    for prop, mods in (c.get("_mod") or {}).items():
        for m in (mods if isinstance(mods, list) else [mods]):
            arr = out.get(prop)
            if not isinstance(arr, list) or not isinstance(m, dict): continue
            items = m.get("items"); items = items if isinstance(items, list) else [items]
            mode = m.get("mode")
            if mode == "replaceArr":
                r = m.get("replace")
                i = r.get("index") if isinstance(r, dict) else next((j for j, x in enumerate(arr) if (x.get("name") if isinstance(x, dict) else x) == r), None)
                if isinstance(i, int) and 0 <= i < len(arr): arr[i:i + 1] = items
            elif mode == "insertArr": i = m.get("index", len(arr)); arr[i:i] = items
            elif mode == "appendArr": arr.extend(items)
            elif mode == "prependArr": arr[0:0] = items
            elif mode == "replaceTxt":                 # in each plain string of the list, and in the entries of each record
                rx, to = re.compile(str(m.get("replace", "")), re.I if "i" in str(m.get("flags") or "") else 0), str(m.get("with", ""))
                def swap(v):
                    if isinstance(v, str): return rx.sub(lambda _: to, v)
                    if isinstance(v, list): return [swap(x) for x in v]
                    return {k: swap(x) for k, x in v.items()} if isinstance(v, dict) else v
                props = m.get("props") or [None, "entries", "headerEntries", "footerEntries"]
                for k, x in enumerate(arr):
                    if isinstance(x, str): arr[k] = swap(x) if None in props else x
                    elif isinstance(x, dict):
                        for p in props:
                            if p and x.get(p): x[p] = swap(x[p])
    return out

def _table_lines(t):                                # a roll table as text lines: "Fey Mark (d8)", then "1: text" per row
    cap = render_tags(t.get("caption") or "") if isinstance(t.get("caption"), str) else ""
    cols = [render_tags(c) if isinstance(c, str) else "" for c in (t.get("colLabels") or [])]
    die = cols[0] if cols and re.fullmatch(r"d\d+", cols[0] or "") else ""
    out = [f"{cap} ({die})" if cap and die else cap] if cap else []
    def cell(c):
        if isinstance(c, str): return render_tags(c)
        if isinstance(c, dict) and isinstance(c.get("roll"), dict):
            r = c["roll"]; return str(r["exact"]) if "exact" in r else f"{r.get('min')}-{r.get('max')}"
        return entries_to_text(c)
    for row in t.get("rows") or []:
        if isinstance(row, dict): row = row.get("row") or []
        cs = [cell(c) for c in row]
        if cs: out.append(cs[0] + ": " + " | ".join(x for x in cs[1:] if x) if len(cs) > 1 else cs[0])
    return out

def _block_text(entries):                           # entries_to_text, but a table keeps its rows (a background's roll tables)
    lines = []
    for x in entries or []:
        if isinstance(x, dict) and x.get("type") == "table": lines += _table_lines(x)
        else:
            t = entries_to_text(x)
            if t: lines.append(t)
    return "\n".join(lines)

def _bg_extra_block(e):                             # a named block of a background that is part of the character (Fey Mark, Harrowing Event, Criminal Specialty)
    n = e.get("name") if isinstance(e, dict) and e.get("type") == "entries" else None
    if not isinstance(n, str) or n.startswith("Feature:") or n == "Suggested Characteristics": return False
    return not (n.endswith("Guild Spells") or n.startswith("Building a "))   # the guild spells are applied as spells; "Building a … Character" is advice to the player

def build_backgrounds(raw):
    out = []
    pool = {(str(b.get("name", "")).lower(), str(b.get("source", "")).lower()): b for b in raw.get("background", [])}
    for b in raw.get("background", []):
        if not is_src(b): continue
        b = resolve_copy(b, pool)
        fixed, choose = skills_from(b.get("skillProficiencies"))
        feat = next((e for e in b.get("entries", []) if isinstance(e, dict)
                     and str(e.get("name","")).startswith("Feature:")), None)
        bg = {"name": b["name"], "skills": fixed, "skillChoose": choose, "prof": prof_block(b),
              "feature": {"name": feat["name"].replace("Feature: ","") if feat else "",
                          "text": entries_to_text(feat.get("entries",[])) if feat else ""},
              "equip": bg_equipment(b)}
        extra = [{"name": render_tags(e["name"]), "text": _block_text(e.get("entries", []))} for e in b.get("entries", []) if _bg_extra_block(e)]
        if extra: bg["extra"] = extra
        sp, exp = _extract_spells(b)   # Ravnica guild backgrounds grant a guild-spells list via additionalSpells.expanded
        if sp: bg["spells"] = sp
        if exp: bg["expanded"] = exp
        out.append(bg)
    return out

def _collect_spell_names(v, out):
    # additionalSpells value may be a string, array, or nested object (Sun Soul: {resource:{"2":[...]}}); skip choose/filter directives
    if isinstance(v, str):
        if "=" not in v: out.append(v)
    elif isinstance(v, list):
        for x in v: _collect_spell_names(x, out)
    elif isinstance(v, dict):
        for k, val in v.items():
            if k in ("choose", "all"): continue
            _collect_spell_names(val, out)

def _extract_spells(obj):
    # Parse an entity's additionalSpells into (spells, expanded), mirroring the subclass logic:
    # prepared/known/innate = always-granted ("#c" marks a cantrip → level 0); expanded = added-to-your-list.
    _lvl = lambda lv, nm: 0 if "#c" in str(nm).lower() else (int(str(lv).lstrip("sS")) if str(lv).lstrip("sS").isdigit() else 0)
    spells, expanded, seen = [], [], set()
    for blk in obj.get("additionalSpells") or []:
        for grp in ("prepared", "known", "innate"):
            for lv, val in (blk.get(grp) or {}).items():
                names = []; _collect_spell_names(val, names)
                for nm in names:
                    n = _titlecase(_clean(nm)); spl = _lvl(lv, nm); key = (n.lower(), spl)
                    if key in seen: continue
                    seen.add(key); spells.append({"n": n, "l": spl})
        for lv, val in (blk.get("expanded") or {}).items():
            names = []; _collect_spell_names(val, names)
            for nm in names:
                expanded.append({"n": _titlecase(_clean(nm)), "l": _lvl(lv, nm)})
    return spells, expanded

def _subclass_choosers(raw_feats):
    choosers = []                                   # features offering a "choose one" set (Totem Spirit, …)
    _raw_ch = []                                     # (name, level, options, count) for every options block
    for cf in raw_feats:
        for refs, cnt in _chooser_option_blocks(cf.get("entries", [])):
            _raw_ch.append((cf.get("name"), cf.get("level",1), refs, cnt))
    _set_count = {}                                  # a set spanning 2+ features is a PERSISTENT choose-one (e.g. Storm Herald's Desert/Sea/Tundra across Storm Aura/Soul/Raging Storm)
    for _,_,refs,_c in _raw_ch:
        k = tuple(sorted(refs)); _set_count[k] = _set_count.get(k,0)+1
    for nm, lv, refs, cnt in _raw_ch:
        firm = cnt is not None and cnt < len(refs)              # explicit "choose N of M" (Totem Spirit, Maneuvers)
        persistent = _set_count[tuple(sorted(refs))] >= 2      # same option-set recurs → one-time choice that carries forward
        # no count and referenced by a single feature = "gain ALL of these" (e.g. Soulknife's Psionic Power / Soul Blades) → NOT a chooser
        if firm or persistent: choosers.append({"name": nm, "level": lv, "options": refs})
    return choosers

def _subclass_features(raw_feats):
    sfeats = [{"name": f.get("name",""), "level": f.get("level",1), "text": entries_to_text(f.get("entries",[]))} for f in raw_feats]
    sfeats.sort(key=lambda x: (x["level"], x["name"]))
    return sfeats

def _build_subclass(s, short, raw_feats):
    choosers = _subclass_choosers(raw_feats)
    sfeats = _subclass_features(raw_feats)
    _lvl = lambda lv: int(str(lv).lstrip("sS")) if str(lv).lstrip("sS").isdigit() else 0   # "s1"→1 (expanded-spell level keys)
    sspells = []; sexpanded = []; _seen_sp = set()
    for blk in s.get("additionalSpells") or []:
        for grp in ("prepared", "known", "innate"):   # merge ALL grant types — one block can grant a prepared spell AND a known cantrip (e.g. Star Map: Guiding Bolt + Guidance), so never short-circuit between them
            for lv, val in (blk.get(grp) or {}).items():
                names = []; _collect_spell_names(val, names)   # val may be array or nested object (e.g. Sun Soul resource:{2:[...]})
                for nm in names:
                    n = _titlecase(_clean(nm))
                    spl = 0 if "#c" in str(nm).lower() else _lvl(lv)   # the level key is the ACQUISITION level, not the spell level; the "#c" marker flags a cantrip (spell level 0)
                    key = (n.lower(), spl)
                    if key in _seen_sp: continue
                    _seen_sp.add(key); sspells.append({"n": n, "l": spl})
        for lv, val in (blk.get("expanded") or {}).items():   # Warlock patron expanded lists
            names = []; _collect_spell_names(val, names)
            for nm in names:
                sexpanded.append({"n": _titlecase(_clean(nm)), "l": _lvl(lv)})
    sub = {"name": s["name"], "short": short, "features": sfeats, "choosers": choosers, "spells": sspells, "expanded": sexpanded, "featChoices": []}
    normalize_subclass(sub)
    return sub

def build_classes():
    """Returns (classes, subclasses, subAug) — mirroring the JS etClasses.

    A book routinely adds a subclass to a class it does NOT define (EGW's Chronurgy Magic
    belongs to the PHB Wizard), and 5eTools splits class/subclass/feature entries across
    per-class files. So pool every class file first and key subclasses by className, rather
    than only walking the subclasses of classes defined in this book — that older shape
    dropped every cross-book subclass on the floor, and a book like EGW, which defines no
    class at all, extracted to nothing. mergeBook attaches `subclasses` to whichever class
    is already loaded, and stashes `subAug` until its base subclass shows up.
    """
    all_class, all_sub, all_subfeat, all_classfeat = [], [], [], []
    for fn in sorted(os.listdir(os.path.join(SRC, "class"))):
        if not fn.startswith("class-") or not fn.endswith(".json"): continue
        data = load("class", fn)
        all_class += data.get("class", [])
        all_sub += data.get("subclass", [])
        all_subfeat += data.get("subclassFeature", [])
        all_classfeat += data.get("classFeature", [])
    # THIS book's subclass features, grouped by (className, shortName) — NOT filtered by
    # subclassSource, so a book that ADDS options to another book's subclass is captured too.
    feats_by_sub = {}
    for f in all_subfeat:
        if not is_src(f) or not f.get("className") or not f.get("subclassShortName") or not f.get("name"): continue
        feats_by_sub.setdefault((f["className"], f["subclassShortName"]), []).append(f)
    defined_here, sub_map = set(), {}
    for s in all_sub:
        if not is_src(s) or not s.get("className"): continue
        short = s.get("shortName", s["name"])
        key = (s["className"], short)
        defined_here.add(key)
        arr = sub_map.setdefault(s["className"], [])
        if any(x["short"] == short for x in arr): continue
        arr.append(_build_subclass(s, short, feats_by_sub.get(key, [])))
    # Feature groups whose subclass isn't defined in THIS book → augmentations, attached at merge time.
    sub_aug = {}
    for (cn, short), raw_feats in feats_by_sub.items():
        if (cn, short) in defined_here: continue
        sub_aug.setdefault(cn, {})[short] = {"features": _subclass_features(raw_feats),
                                             "choosers": _subclass_choosers(raw_feats)}
    out = []
    if True:
        for c in all_class:
            if not is_src(c): continue
            sp = c.get("startingProficiencies", {})
            sk_fixed, sk_choose = skills_from(sp.get("skills"))
            cls_prof = prof_block({"armorProficiencies": sp.get("armor"), "weaponProficiencies": sp.get("weapons")})
            ct = _norm_class_tools(sp.get("tools"))   # canonical tool tokens (preserves "artisan's tools OR instrument")
            if ct: cls_prof["tools"] = ct
            subs = sub_map.get(c["name"], [])
            sub_lvl = None
            for f in c.get("classFeatures", []):
                if isinstance(f, dict) and f.get("gainSubclassFeature") and f.get("classFeature"):
                    parts = str(f["classFeature"]).split("|")
                    if len(parts) > 3 and str(parts[3]).isdigit(): sub_lvl = int(parts[3])
                    break
            se = c.get("startingEquipment", {}) or {}
            equip = {"items": [render_tags(x) for x in (se.get("default") or []) if isinstance(x, str)],
                     "gold": render_tags(se.get("goldAlternative", ""))}
            feats_c = [{"name": f.get("name", ""), "level": f.get("level", 1),
                        "text": entries_to_text(f.get("entries", []))}
                       for f in all_classfeat
                       if f.get("source") == SRC_TAG and f.get("className") == c["name"]
                       and f.get("classSource", SRC_TAG) == SRC_TAG and f.get("name")]
            feats_c.sort(key=lambda x: (x["level"], x["name"]))
            mc = c.get("multiclassing", {}) or {}              # multiclass prereq + limited proficiencies gained when multiclassing in
            pg = mc.get("proficienciesGained")
            mc_prof = prof_block({"armorProficiencies": pg.get("armor"), "weaponProficiencies": pg.get("weapons"),
                                  "toolProficiencies": pg.get("tools"), "skillProficiencies": pg.get("skills")}) if pg else None
            out.append({"name": c["name"],
                        "hd": c.get("hd", {}).get("faces"),
                        "saves": c.get("proficiency", []),
                        "skillChoose": sk_choose, "skillsFixed": sk_fixed, "prof": cls_prof,
                        "armor": render_prof_list(sp.get("armor")), "weapons": render_prof_list(sp.get("weapons")),
                        "casterAbility": c.get("spellcastingAbility"),
                        "casterProgression": c.get("casterProgression"),
                        "cantrips": c.get("cantripProgression"),   # cantrips known per level (None if class has no cantrips)
                        "spellsKnown": c.get("spellsKnownProgression"),   # spells-known per level for known casters
                        "equip": equip, "features": feats_c,
                        "mcReq": mc.get("requirements"), "mcProf": mc_prof,
                        "subclassTitle": c.get("subclassTitle",""), "subclassLevel": sub_lvl, "subclasses": subs})
    return out, sub_map, sub_aug

def build_feats(raw):
    out = []
    for f in raw.get("feat", []):
        if not is_src(f): continue
        out.append({"name": f["name"], "text": entries_to_text(f.get("entries", [])),
                    "ability": feat_ability(f.get("ability")), "saves": feat_saves(f.get("savingThrowProficiencies")),
                    "prof": prof_block(f)})
    return out

def build_items(raw, items=None):
    weapons, armor = [], []
    for it in raw.get("baseitem", []):
        if not is_src(it): continue
        if it.get("weapon"):
            weapons.append({"name": it["name"], "cat": "martial" if it.get("weaponCategory")=="martial" else "simple",
                            "melee": it.get("type") == "M",
                            "dmg": it.get("dmg1",""), "dmgType": DMG.get(it.get("dmgType",""), it.get("dmgType","")),
                            "versatile": it.get("dmg2",""),
                            "props": [WPROP.get(p, p) for p in (it.get("property") or [])],
                            "range": it.get("range","")})
        elif it.get("armor") or it.get("type","") in ("LA","MA","HA","S"):
            armor.append({"name": it["name"], "ac": it.get("ac"), "type": it.get("type",""),
                          "stealth": bool(it.get("stealth")), "strength": it.get("strength")})
    # named magic armors (Elven Chain, Dwarven Plate, ...) live in items.json, not baseitem
    for it in (items or {}).get("item", []):
        if not is_src(it): continue
        ty = (it.get("type") or "").split("|")[0]
        if ty in ("LA","MA","HA") and it.get("ac") is not None:
            ba = it.get("bonusAc")
            bonus = int(str(ba).replace("+","")) if ba else 0   # e.g. Elven Chain ac 13 + bonusAc +1 -> base 14
            armor.append({"name": it["name"], "ac": it.get("ac") + bonus, "type": ty,
                          "stealth": bool(it.get("stealth")), "strength": it.get("strength")})
    return weapons, armor

def spell_dmg(s):   # {type, dice} or {type, scale:{level: dice}} for the Damage column (etSpellDmg in index.html is the same code)
    typ = (s.get("damageInflict") or [None])[0]
    sld = s.get("scalingLevelDice")
    if (s.get("level") or 0) == 0 and sld:
        arr = sld if isinstance(sld, list) else [sld]
        ch = next((e for e in arr if re.search("damage", e.get("label") or "", re.I)), arr[0])
        sc = {str(k): v for k, v in ((ch or {}).get("scaling") or {}).items() if re.match(r"\d+d\d+", str(v))}
        if sc: return {"type": typ, "scale": sc}
    m = re.search(r"\{@damage (\d+d\d+)", json.dumps(s.get("entries") or []))
    return {"type": typ, "dice": m.group(1)} if m else None

def build_spells():
    spells = []
    for fn in os.listdir(os.path.join(SRC, "spells")):
        if not re.match(rf"spells-{SRC_TAG.lower()}\.json$", fn): continue
        for s in load("spells", fn).get("spell", []):
            if not is_src(s): continue
            comp = s.get("components", {})
            mat = comp["m"].get("text", "") if isinstance(comp.get("m"), dict) else ""
            dur0 = (s.get("duration") or [{}])[0]
            spells.append({"name": s["name"], "level": s.get("level", 0),
                           "school": SCHOOL.get(s.get("school",""), s.get("school","")),
                           "time": entries_to_text(s.get("time", [])) if isinstance(s.get("time"), str) else
                                   "; ".join(f"{t.get('number','')} {t.get('unit','')}" for t in s.get("time", [])),
                           "range": render_range(s.get("range", {})),
                           "components": "".join(k.upper() for k in ("v","s","m") if comp.get(k)),
                           "duration": render_duration(s.get("duration", [])),
                           "text": entries_to_text(s.get("entries", [])),
                           "higher": entries_to_text(s.get("entriesHigherLevel", [])),
                           "ritual": bool(s.get("meta", {}).get("ritual")),
                           "conc": bool(dur0.get("concentration")), "material": mat})
            dmg = spell_dmg(s)
            if dmg: spells[-1]["dmg"] = dmg
    spells.sort(key=lambda x: (x["level"], x["name"]))
    return spells

# The two tables below are keyed by spell NAME across every spell file, so each must skip the 2024 reprints itself:
# without that, Poison Spray became an attack-roll spell and Hunger of Hadar gained 2024 upcast dice.
def build_attack_spells():   # names of every spell that requires a spell attack roll (5etools spellAttack) → Spell Sniper cantrip filter
    names = set()
    for fn in sorted(os.listdir(os.path.join(SRC, "spells"))):
        if not re.match(r"spells-[a-z0-9]+\.json$", fn): continue
        for s in load("spells", fn).get("spell", []):
            if is_2024(s): continue
            if s.get("spellAttack") and s.get("name"): names.add(s["name"])
    return sorted(names)

def build_optional_features():   # v33: {name: text} for invocations/maneuvers/metamagic/fighting-styles — de-baked WotC rules text lives in the DATA layer, not app code (mirror of the JS etOptionalFeatures loader)
    out = {}
    try: ofs = load("optionalfeatures.json").get("optionalfeature", [])
    except Exception: return out
    for o in ofs:
        if not is_src(o) or not o.get("name"): continue
        txt = entries_to_text(o.get("entries", []))
        if txt: out[o["name"]] = txt
    return out

def build_condition_text():   # {name: text} for the PHB conditions — verbatim rules text for the Conditions panel (CONDITIONS in app JS holds mechanics only)
    out = {}
    try: conds = load("conditionsdiseases.json").get("condition", [])
    except Exception: return out
    for c in conds:
        if c.get("source") != "PHB" or not c.get("name"): continue
        txt = entries_to_text(c.get("entries", []))
        if txt: out[c["name"]] = txt
    return out

# TCE optional class features + Customizing Your Origin, keyed by the app's TCE_RULES ids (labels can carry
# "(Class)" disambiguators, and cleric/paladin Harness Divine Power is named "Channel Divinity: Harness Divine
# Power" in the data, so an explicit map beats label-derivation).
_TCE_TEXT_SOURCES = [
    ("barb-primal-knowledge", "barbarian", "Primal Knowledge"), ("barb-instinctive-pounce", "barbarian", "Instinctive Pounce"),
    ("bard-magical-inspiration", "bard", "Magical Inspiration"), ("bard-versatility", "bard", "Bardic Versatility"),
    ("cleric-harness-divine", "cleric", "Channel Divinity: Harness Divine Power"), ("cleric-cantrip-versatility", "cleric", "Cantrip Versatility"),
    ("druid-wild-companion", "druid", "Wild Companion"), ("druid-cantrip-versatility", "druid", "Cantrip Versatility"),
    ("fighter-martial-versatility", "fighter", "Martial Versatility"),
    ("monk-dedicated-weapon", "monk", "Dedicated Weapon"), ("monk-ki-fueled", "monk", "Ki-Fueled Attack"),
    ("monk-quickened-healing", "monk", "Quickened Healing"), ("monk-focused-aim", "monk", "Focused Aim"),
    ("paladin-harness-divine", "paladin", "Channel Divinity: Harness Divine Power"), ("paladin-martial-versatility", "paladin", "Martial Versatility"),
    ("ranger-deft-explorer", "ranger", "Deft Explorer"), ("ranger-favored-foe", "ranger", "Favored Foe"),
    ("ranger-primal-awareness", "ranger", "Primal Awareness"), ("ranger-spellcasting-focus", "ranger", "Spellcasting Focus"),
    ("ranger-martial-versatility", "ranger", "Martial Versatility"), ("ranger-natures-veil", "ranger", "Nature's Veil"),
    ("rogue-steady-aim", "rogue", "Steady Aim"),
    ("sorc-versatility", "sorcerer", "Sorcerous Versatility"), ("sorc-magical-guidance", "sorcerer", "Magical Guidance"),
    ("warlock-eldritch-versatility", "warlock", "Eldritch Versatility"),
    ("wizard-cantrip-formulas", "wizard", "Cantrip Formulas"),
]
def build_tce_text():   # {TCE_RULES id: verbatim text} for the Tasha's optional-rule toggles + generated feature blocks
    out = {}
    for rid, cls, fname in _TCE_TEXT_SOURCES:
        try: cf = load(f"class/class-{cls}.json")
        except Exception: continue
        hits = [f for f in cf.get("classFeature", []) if f.get("name") == fname and f.get("source") == "TCE"]
        if hits:
            txt = entries_to_text(hits[0].get("entries", []))
            if txt: out[rid] = txt
    try:   # Blessed Strikes is a per-domain TCE subclassFeature; the body text is shared (drop the per-variant scaffolding header)
        cf = load("class/class-cleric.json")
        bs = [f for f in cf.get("subclassFeature", []) if f.get("name") == "Blessed Strikes" and f.get("source") == "TCE"]
        if bs:
            t = entries_to_text(bs[0].get("entries", []))
            out["cleric-blessed-strikes"] = t.split("\n", 1)[1].strip() if t.lower().startswith("8th-level") else t
    except Exception: pass
    try:   # Customizing Your Origin lives in variantrules.json (the TCE book chapter just references it)
        vr = load("variantrules.json").get("variantrule", [])
        r = next(x for x in vr if x.get("name") == "Customizing Your Origin" and x.get("source") == "TCE")
        def find(name, node):
            if isinstance(node, dict):
                if node.get("name") == name: return node
                for v in (node.get("entries") or []):
                    q = find(name, v)
                    if q: return q
            elif isinstance(node, list):
                for v in node:
                    q = find(name, v)
                    if q: return q
        for rid, sub in [("origin-asi", "Ability Score Increases"), ("origin-lang", "Languages"), ("origin-prof", "Proficiencies")]:
            n = find(sub, r)
            if n:
                txt = entries_to_text(n.get("entries", []))
                if txt: out[rid] = txt
    except Exception: pass
    return out

# {name: how the spell's damage dice grow with the slot level} from 5etools @scaledamage → the upcast damage picker.
# Three shapes of rule (etSpellUpcast in index.html is the same code in JavaScript; change both together):
#   {up:"1d6", at:1}            1d6 more for each slot level above 1st                    (Guiding Bolt)
#   {up:"1d8", at:2, step:2}    1d8 more for every TWO slot levels above 2nd              (Spiritual Weapon)
#   {at:3, tiers:[[5,"2d4"],[7,"3d4"]]}   the dice BECOME 2d4 at a 5th-level slot, 3d4 at 7th  (Elemental Weapon)
_SCALEDAMAGE = re.compile(r"(?:\b(\w+) )?\{@scaledamage\s+([^|]+)\|([^|]+)\|([^|}]+)")   # word before | base | slot levels | added per step
_SLOT_TIER = re.compile(r"spell slot of (\d+)(?:st|nd|rd|th)[^.{]*?\bto \{@scaledamage\s+[^|]+\|[^|]+\|([^|}]+)")
def _slot_levels(rng):   # "1-9" -> [1..9]; "2,4,6,8" -> [2,4,6,8]
    out = set()
    for part in rng.split(","):
        a, _, b = part.strip().partition("-")
        if a.strip().isdigit(): out.update(range(int(a), (int(b) if b.strip().isdigit() else int(a)) + 1))
    return sorted(out)
def spell_upcast(sp):
    txt = json.dumps(sp.get("entriesHigherLevel") or "")
    m = _SCALEDAMAGE.search(txt)
    if not m: return None
    lv = _slot_levels(m.group(3)); at = lv[0] if lv else (sp.get("level") or 1)
    if m.group(1) == "to":   # "the extra damage increases to …": dice at that slot, not an addition per level
        tiers = [[int(a), b.strip()] for a, b in _SLOT_TIER.findall(txt)]
        return {"at": at, "tiers": tiers} if tiers else None
    out = {"up": m.group(4).strip(), "at": at}
    gaps = {lv[i + 1] - lv[i] for i in range(len(lv) - 1)}
    if len(gaps) == 1 and gaps != {1}: out["step"] = gaps.pop()
    if lv and lv[-1] + out.get("step", 1) <= 9: out["top"] = lv[-1]   # "1-6": the dice stop growing at that slot level (Hail of Thorns, to a maximum of 6d10)
    return out
def build_spell_upcast(spell_names):
    out = {}
    keep = set(spell_names)
    for fn in sorted(os.listdir(os.path.join(SRC, "spells"))):
        if not re.match(r"spells-[a-z0-9]+\.json$", fn): continue
        for s in load("spells", fn).get("spell", []):
            nm = s.get("name")
            if nm not in keep or nm in out or is_2024(s): continue
            up = spell_upcast(s)
            if up: out[nm] = up
    return out

# ---- Bestiary (monster stat blocks for the Companions & Forms page) ----
ALIGN = {"L":"lawful","N":"neutral","C":"chaotic","G":"good","E":"evil","U":"unaligned","A":"any alignment"}
def _mon_size(s):
    sizes = s if isinstance(s, list) else [s]
    return "/".join(SIZE.get(x, x) for x in sizes) or "Medium"
def _mon_type(t):
    if isinstance(t, str): return t
    if isinstance(t, dict):
        base = t.get("type", "")
        if isinstance(base, dict): base = " or ".join(base.get("choose") or [])   # {"choose": ["celestial", "fiend"]} -> "celestial or fiend"
        tags = t.get("tags", [])
        tg = ", ".join(x if isinstance(x, str) else x.get("tag","") for x in tags)
        return base + (f" ({tg})" if tg else "")
    return ""
def _is_beast(t):
    return (t == "beast") or (isinstance(t, dict) and t.get("type") == "beast")
def _mon_align(a):
    if not a: return ""
    out = []
    def add(x):
        if isinstance(x, str): out.append(ALIGN.get(x, x))
        elif isinstance(x, list): [add(y) for y in x]
        elif isinstance(x, dict):
            if x.get("special"): out.append(x["special"])
            elif x.get("alignment"): add(x["alignment"])
    add(a)
    return " ".join(p for p in out if p)
def _mon_ac(ac):
    if not ac: return None, ""
    a = ac[0]
    if isinstance(a, dict): return a.get("ac"), ", ".join(render_tags(x) for x in (a.get("from") or []) if isinstance(x, str))   # "{@item plate armor|phb}" -> "plate armor"
    return a, ""
def _spd1(v):
    if isinstance(v, dict): return f"{v.get('number','')} ft." + (f" {v['condition']}" if v.get("condition") else "")
    return f"{v} ft."
def _mon_speed(sp):
    if isinstance(sp, (int, float)): return f"{sp} ft."
    if not isinstance(sp, dict): return ""
    parts = []
    if "walk" in sp: parts.append(_spd1(sp["walk"]))
    for k in ("burrow","climb","fly","swim"):
        if k in sp: parts.append(f"{k} " + _spd1(sp[k]))
    return ", ".join(parts)
def _mon_kv(d):                                # {"dex":"+6","con":"+13"} -> "Dex +6, Con +13"
    if not isinstance(d, dict): return ""
    cap = lambda k: k[:1].upper() + k[1:]
    out = []
    for k, v in d.items():
        if k == "other" and isinstance(v, list):   # a skill block can hold a choice: "plus one of the following: Arcana +7, History +7, or Nature +7"
            for o in v:
                one = o.get("oneOf") if isinstance(o, dict) else None
                if not isinstance(one, dict): continue
                ks = [f"{cap(s)} {one[s]}" for s in sorted(one)]
                out.append("plus one of the following: " + (", ".join(ks[:-1]) + ", or " + ks[-1] if len(ks) > 2 else " or ".join(ks)))
            continue
        if k == "special" and isinstance(v, str): out.append(render_tags(v)); continue
        if isinstance(v, (dict, list)): continue   # a shape this function does not know: leave it out
        out.append(f"{cap(k)} {v}")
    return ", ".join(out)
def _mon_dmg(arr):                             # resist / immune / vulnerable lists (strings or {resist:[],note})
    out = []
    for x in arr or []:
        if isinstance(x, str): out.append(x)
        elif isinstance(x, dict):
            key = next((k for k in ("resist","immune","vulnerable") if k in x), None)
            names = ", ".join(i for i in (x.get(key) or []) if isinstance(i, str)) if key else ""
            note = x.get("note", "")
            out.append((names + (" " + note if note else "")).strip())
    return "; ".join(p for p in out if p)
def _mon_senses(senses, passive):
    parts = list(senses or [])
    if passive is not None: parts.append(f"passive Perception {passive}")
    return ", ".join(parts)
def cr_num(cr):
    if isinstance(cr, dict): cr = cr.get("cr", "0")
    if isinstance(cr, (int, float)): return float(cr)
    s = str(cr)
    if "/" in s:
        try: a, b = s.split("/"); return float(a) / float(b)
        except Exception: return 0.0
    try: return float(s)
    except Exception: return 0.0
def cr_pb(n):
    import math
    return 2 if n < 5 else 2 + math.floor((n - 1) / 4)
def _mon_block(arr):                           # trait/action/reaction/legendary -> [{name,text}]
    out = []
    for e in arr or []:
        if not isinstance(e, dict): continue
        out.append({"name": render_tags(e.get("name", "")), "text": entries_to_text(e.get("entries", []))})   # "Fire Breath {@recharge 5}" -> "Fire Breath (Recharge 5-6)"
    return out
def _mon_spellcasting(sc):
    if not sc: return ""
    chunks = []
    def names(lst):   # a spell can be an object ({"entry", "hidden"}): a hidden one is named in the header text only
        out = []
        for x in lst if isinstance(lst, list) else []:
            if isinstance(x, dict):
                if x.get("hidden"): continue
                x = x.get("entry") or ""
            x = render_tags(x)
            if x: out.append(x)
        return ", ".join(out)
    for blk in sc:
        chunks.append(entries_to_text(blk.get("headerEntries", [])))
        for grp in ("will","daily","spells"):
            g = blk.get(grp)
            if isinstance(g, list):
                n = names(g)
                if n: chunks.append("At will: " + n)
            elif isinstance(g, dict):
                for lvl, info in g.items():
                    n = names(info["spells"] if isinstance(info, dict) and info.get("spells") else info)
                    if n: chunks.append(f"{lvl}: {n}")
        chunks.append(entries_to_text(blk.get("footerEntries", [])))
    return "\n".join(c for c in chunks if c)
def _monster_img_map():
    # name(lower) -> first internal art path (relative to /img/), from the bestiary fluff file.
    fn = os.path.join(SRC, "bestiary", f"fluff-bestiary-{SRC_TAG.lower()}.json")
    if not os.path.exists(fn): return {}
    out = {}
    for fl in json.load(open(fn)).get("monsterFluff", []):
        if fl.get("source") != SRC_TAG: continue
        for im in fl.get("images", []) or []:
            h = im.get("href") or {}
            if h.get("type") == "internal" and h.get("path"):
                out[fl["name"].lower()] = h["path"]; break
    return out

def build_monsters():
    fn = os.path.join(SRC, "bestiary", f"bestiary-{SRC_TAG.lower()}.json")
    if not os.path.exists(fn): return []
    imgs = _monster_img_map()
    out = []
    for m in json.load(open(fn)).get("monster", []):
        if not is_src(m) or m.get("_copy"): continue
        ac, acnote = _mon_ac(m.get("ac"))
        hp = m.get("hp", {}) or {}
        crn = cr_num(m.get("cr", 0))
        img = imgs.get(m["name"].lower())
        rec = ({"img": img} if img else {})
        out.append({"name": m["name"], "size": _mon_size(m.get("size","M")), "type": _mon_type(m.get("type","")),
            "beast": _is_beast(m.get("type","")), "align": _mon_align(m.get("alignment")),
            "ac": ac, "acNote": acnote, "hp": hp.get("average"), "hpFormula": hp.get("formula",""),
            "speed": _mon_speed(m.get("speed", {})),
            "str": m.get("str"), "dex": m.get("dex"), "con": m.get("con"),
            "int": m.get("int"), "wis": m.get("wis"), "cha": m.get("cha"),
            "save": _mon_kv(m.get("save")), "skill": _mon_kv(m.get("skill")),
            "senses": _mon_senses(m.get("senses"), m.get("passive")),
            "resist": _mon_dmg(m.get("resist")), "immune": _mon_dmg(m.get("immune")),
            "vuln": _mon_dmg(m.get("vulnerable")), "condImmune": ", ".join(x for x in (m.get("conditionImmune") or []) if isinstance(x,str)),
            "languages": ", ".join(render_tags(x) for x in (m.get("languages") or []) if isinstance(x, str)),
            "cr": str(m.get("cr","")) if not isinstance(m.get("cr"), dict) else str(m["cr"].get("cr","")), "crNum": crn, "pb": cr_pb(crn),
            "traits": _mon_block(m.get("trait")), "actions": _mon_block(m.get("action")),
            "reactions": _mon_block(m.get("reaction")), "legendary": _mon_block(m.get("legendary")),
            "spellcasting": _mon_spellcasting(m.get("spellcasting")), **rec})
    out.sort(key=lambda x: x["name"])
    return out

# Items that grant a flat AC bonus (shield, rings/cloaks/bracers of protection, etc.) for the
# Armor section's bonus-item pickers. The PHB only has the Shield, so this pulls from the wider data.
def build_ac_items():
    out, seen = [{"n": "Shield", "b": 2}], {"Shield"}
    try: items = load("items.json").get("item", [])
    except Exception: return out
    for it in items:
        if is_2024(it): continue                       # skip 2024 reprints/originals — this is a 2014-rules sheet
        b = it.get("bonusAc")
        if not b: continue
        if (it.get("type") or "").split("|")[0] in ("LA", "MA", "HA"): continue   # body armor → Armor dropdown
        name = it.get("name", "")
        if name in seen: continue
        try: bonus = int(str(b).replace("+", "").strip())
        except Exception: continue
        seen.add(name); out.append({"n": name, "b": bonus})
    out.sort(key=lambda x: x["n"])
    return out

# Per-class spell lists (cantrips + levels 1-9) for EVERY class.
# Drives the per-row spell dropdowns (learn-spells classes) and the pre-filled list (full casters).
def build_class_spells():
    levels = {}
    for fn in os.listdir(os.path.join(SRC, "spells")):
        if not re.match(rf"spells-{SRC_TAG.lower()}\.json$", fn): continue
        for s in load("spells", fn).get("spell", []):
            if is_src(s): levels[s["name"]] = s.get("level", 0)
    try: src = load("spells", "sources.json").get(SRC_TAG, {})
    except Exception: return {}
    out = {}
    for name, info in src.items():
        lv = levels.get(name)
        if lv is None: continue                       # leveled book spells (cantrips included)
        for c in info.get("class", []):
            # c["source"] is the book that GRANTED access, not the spell's book — don't filter on it (e.g. TCE grants PHB spells to Artificer)
            out.setdefault(c["name"], []).append({"n": name, "l": lv})
        # classVariant = this book adds an existing-class spell (e.g. XGE adds Toll the Dead to Cleric/Wizard/Warlock)
        for c in info.get("classVariant", []):
            out.setdefault(c["name"], []).append({"n": name, "l": lv})
    for cn in out:
        seen = set(); out[cn] = [x for x in out[cn] if not (x["n"] in seen or seen.add(x["n"]))]
        out[cn].sort(key=lambda x: (x["l"], x["n"]))
    return out

def item_index(items_base, items):   # (lowercased name, lowercased source) → raw entity, across every book (for _copy / baseItem refs)
    idx = {}
    for coll, key in ((items_base, "baseitem"), (items, "item"), (items, "itemGroup")):
        for it in coll.get(key, []):
            if isinstance(it, dict) and it.get("name"): idx.setdefault((it["name"].lower(), str(it.get("source", "")).lower()), it)
    return idx

def item_weight(it, idx, depth=0):   # own weight, else the _copy source's, else the baseItem's (5eTools items inherit both)
    if it.get("weight") is not None: return it["weight"]
    if depth > 5: return None
    c = it.get("_copy")
    if isinstance(c, dict):
        y = idx.get((str(c.get("name", "")).lower(), str(c.get("source", "")).lower()))
        if y is not None:
            w = item_weight(y, idx, depth + 1)
            if w is not None: return w
    bi = it.get("baseItem")
    if bi:
        n, _, src = str(bi).partition("|")
        y = idx.get((n.lower(), (src or "phb").lower()))
        if y is not None: return item_weight(y, idx, depth + 1)
    return None

def build_item_weights(items_base, items):   # {lowercased name: weight in lb} for inventory auto-weight
    # 2.174.2: an item without its own `weight` takes it through `_copy` (the Awakened / Exalted Vestiges copy the dormant
    # one) or `baseItem` (a named staff on a quarterstaff). Reading only the item's own field left 27 catalog items blank.
    idx, w = item_index(items_base, items), {}
    for coll, key in ((items_base, "baseitem"), (items, "item")):
        for it in coll.get(key, []):
            if is_src(it) and it.get("name"):
                v = item_weight(it, idx)
                if v is not None: w[it["name"].lower()] = v
    return w

def build_item_variant_affixes():   # {"prefix|suffix" (lowercase): weight multiplier} for magic-variant names typed into the inventory
    # A 5eTools magic variant names its items prefix + base item + suffix ("+1 Longsword", "Mithral Breastplate", "Chain Mail
    # Barding") and they weigh what the base item weighs; Barding is the one variant with a multiplier (weightMult 2).
    try: mv = load("magicvariants.json").get("magicvariant", [])
    except Exception: return {}
    out = {}
    for v in mv:
        inh = v.get("inherits", {})
        if not is_src(inh) or is_2024(inh): continue
        pre, suf = (inh.get("namePrefix") or "").lower(), (inh.get("nameSuffix") or "").lower()
        if not (pre or suf): continue
        out[pre + "|" + suf] = inh.get("weightMult") or v.get("weightMult") or 1
    return out

def build_item_names(items_base, items):   # every item name (base + magic) for the inventory autocomplete
    names = set()
    for coll, key in ((items_base, "baseitem"), (items, "item")):
        for it in coll.get(key, []):
            if is_src(it) and it.get("name"): names.add(it["name"])
    return sorted(names)
def build_by_age(items_base, items, age):   # item names tagged with a given tech age → filtered out unless that age is enabled
    names = set()
    for coll, key in ((items_base, "baseitem"), (items, "item")):
        for it in coll.get(key, []):
            if is_src(it) and it.get("name") and it.get("age") == age: names.add(it["name"])
    return sorted(names)

def build_futuristic(items_base, items):   # laser/antimatter weapons, powered armor
    return build_by_age(items_base, items, "futuristic")

def build_modern(items_base, items):       # pistols/rifles/shotguns/dynamite
    return build_by_age(items_base, items, "modern")

def build_renaissance(items_base, items):  # muskets/pistols/bombs/gunpowder
    return build_by_age(items_base, items, "renaissance")

LIMITED_SIGNAL = re.compile(r"\brest\b|\bdawn\b|\bcharges\b|\bper day\b|\bexpend", re.I)
def build_item_text(items_base, items):   # descriptions of magic items that look like they have limited daily uses (Bag of Tricks, etc.)
    out = {}
    for coll, key in ((items_base, "baseitem"), (items, "item")):
        for it in coll.get(key, []):
            if not is_src(it) or not it.get("name"): continue
            if not (it.get("rarity") in MAGIC_RARITY or it.get("wondrous") or it.get("reqAttune")): continue
            txt = entries_to_text(it.get("entries", []))
            if txt and LIMITED_SIGNAL.search(txt): out[it["name"]] = txt[:1600]   # keep enough to reach a late "regains charges at dawn" clause
    return out

_ADV_SIGNAL = re.compile(r"\b(?:advantage|disadvantage)\b", re.I)
def build_item_adv_text(items_base, items):   # v30: just the (dis)advantage sentences from a magic item's text → the live "From equipped items" Defenses line
    out = {}
    for coll, key in ((items_base, "baseitem"), (items, "item")):
        for it in coll.get(key, []):
            if not is_src(it) or not it.get("name") or it["name"] in out: continue
            if not (it.get("rarity") in MAGIC_RARITY or it.get("wondrous") or it.get("reqAttune")): continue
            txt = entries_to_text(it.get("entries", []))
            sents = [s.strip() for s in re.split(r"(?<=[.;])\s+", txt) if _ADV_SIGNAL.search(s)]
            if sents: out[it["name"]] = " ".join(sents)[:600]
    return out

def build_containers(items_base, items):   # weightless containers (Bag of Holding, Heward's Handy Haversack, ...)
    out = set()
    for coll, key in ((items_base, "baseitem"), (items, "item")):
        for it in coll.get(key, []):
            cc = it.get("containerCapacity")
            if is_src(it) and it.get("name") and cc and cc.get("weightless"): out.add(it["name"])
    return sorted(out)

def build_attune_items(items_base, items):   # items that require attunement, for the Attuned Items picker
    out = set()
    for coll, key in ((items_base, "baseitem"), (items, "item")):
        for it in coll.get(key, []):
            if is_src(it) and it.get("name") and it.get("reqAttune"): out.add(it["name"])
    return sorted(out)

MAGIC_RARITY = {"common", "uncommon", "rare", "very rare", "legendary", "artifact", "unknown (magic)"}
def build_magic_items(items_base, items):   # magic items (rarity / wondrous / attunement), so the Equipped box can appear on them
    out = set()
    for coll, key in ((items_base, "baseitem"), (items, "item")):
        for it in coll.get(key, []):
            if not is_src(it) or not it.get("name"): continue
            if it.get("rarity") in MAGIC_RARITY or it.get("wondrous") or it.get("reqAttune"): out.add(it["name"])
    return sorted(out)

def _itemspell_clean(s):   # 5etools spell ref → display Title Case
    s = str(s).split("|")[0].split("#")[0].strip()
    s = re.sub(r"\s*\(.*?\)\s*$", "", s)
    if not s: return ""
    small = {"of","the","a","an","and","to","from","with","in","on"}
    return " ".join(w.capitalize() if (i == 0 or w.lower() not in small) else w.lower() for i, w in enumerate(s.split()))

def _itemspell_use(bucket, key):
    m = re.match(r"\d+", str(key)); n = int(m.group()) if m else 1
    if bucket == "charges": return "1 charge" if n == 1 else f"{n} charges"
    if bucket == "daily":   return f"{n}/day"
    if bucket == "rest":    return f"{n}/rest"
    if bucket == "limited": return f"{n} uses"
    return ""

def _parse_attached_spells(att):   # 5etools attachedSpells → [{"n": SpellName, "u": useLabel}]
    out, seen = [], set()
    def add(name, u):
        nm = _itemspell_clean(name)
        if not nm: return
        k = (nm.lower(), u)
        if k in seen: return
        seen.add(k); out.append({"n": nm, "u": u})
    if isinstance(att, list):
        for s in att: add(s, "")
    elif isinstance(att, dict):
        for s in (att.get("will") or []):   add(s, "at will")
        for s in (att.get("ritual") or []): add(s, "ritual")
        for bucket in ("charges", "daily", "rest", "limited"):
            blk = att.get(bucket) or {}
            if isinstance(blk, dict):
                for key, arr in blk.items():
                    for s in (arr or []): add(s, _itemspell_use(bucket, key))
        res = att.get("resource") or {}
        if isinstance(res, dict):
            for arr in res.values():
                for s in (arr or []): add(s, "")
    return out

def build_item_spells(items_base, items):   # magic items that let you cast a spell → {name: [{n,u}]} (from 5etools attachedSpells)
    out = {}
    for coll, key in ((items_base, "baseitem"), (items, "item")):
        for it in coll.get(key, []):
            if not is_src(it) or not it.get("name") or not it.get("attachedSpells"): continue
            if not (it.get("rarity") in MAGIC_RARITY or it.get("wondrous") or it.get("reqAttune")): continue   # same universe as the magic-item picker
            rows = _parse_attached_spells(it["attachedSpells"])
            if rows: out[it["name"]] = rows
    return out

def build_magic_weapons(items):   # named magic weapons → {name_lc: {base, bonus, rider}} so an equipped one becomes an Attacks row
    out = {}
    for it in items.get("item", []):
        if is_2024(it): continue                       # skip 2024 reprints/originals — this is a 2014-rules sheet
        nm, bi = it.get("name"), it.get("baseItem")
        if not nm or not bi or it.get("type") not in ("M", "R"): continue
        m = re.search(r'\+(\d+)', str(it.get("bonusWeapon") or "")); bonus = int(m.group(1)) if m else 0
        txt = entries_to_text(it.get("entries", []))
        rid = re.search(r'extra (\d+d\d+)\s+([a-z]+) damage', txt, re.I)   # damage rider (Mace of Disruption → +2d6 radiant)
        out[nm.lower()] = {"base": re.sub(r'\|.*$', '', str(bi)).strip().title(), "bonus": bonus,
                           "rider": (f"+{rid.group(1)} {rid.group(2).lower()}" if rid else "")}
    return out

def _variant_rider(entries):
    rid = re.search(r'extra (\d+d\d+)\s+([A-Za-z]+) damage', entries_to_text(entries) or "", re.I)
    return f"+{rid.group(1)} {rid.group(2).lower()}" if rid else ""
def _variant_matches(cond, b):
    for k, val in cond.items():
        bv = b.get(k)
        if k == "type":
            if str(bv).split("|")[0] != str(val).split("|")[0]: return False
        elif k == "name":
            if b.get("name") != val: return False
        elif bv != val: return False
    return True
def build_variant_weapons(items_base):   # magic-variant templates × base weapons → named magic weapons (Flame Tongue Longsword, Vicious Greataxe, …)
    try: mv = load("magicvariants.json").get("magicvariant", [])
    except Exception: return {}
    bases = [b for b in items_base.get("baseitem", []) if is_src(b) and b.get("weapon")]
    out = {}
    for v in mv:
        inh = v.get("inherits", {}); pre, suf = inh.get("namePrefix"), inh.get("nameSuffix")
        m = re.search(r'\+(\d+)', str(inh.get("bonusWeapon") or "")); bonus = int(m.group(1)) if m else 0
        rider = _variant_rider(inh.get("entries", []))
        if bonus == 0 and not rider and not (pre or suf): continue
        for b in bases:
            req = v.get("requires") or []
            if not any(_variant_matches(c, b) for c in req): continue
            exc = v.get("excludes")
            if exc and _variant_matches(exc, b): continue
            body = b["name"].replace(inh["nameRemove"], "") if inh.get("nameRemove") else b["name"]
            full = (pre or "") + body + (suf or "")   # 5etools: the removal, then prefix AND suffix ("Dragonkin Longsword +2")
            out.setdefault(full.lower(), {"base": b["name"], "bonus": bonus, "rider": rider})
    return out

def build_packs(items):   # equipment packs → {name: [{name, qty}]} so the sheet can disambiguate contents
    out = {}
    for it in items.get("item", []):
        if not is_src(it): continue
        pc = it.get("packContents")
        if not pc: continue
        contents = []
        for e in pc:
            if isinstance(e, str): contents.append({"name": render_tags(e.split("|")[0]), "qty": 1})
            elif isinstance(e, dict):
                if e.get("special"): contents.append({"name": e["special"], "qty": e.get("quantity", 1)})
                elif e.get("item"): contents.append({"name": render_tags(e["item"].split("|")[0]), "qty": e.get("quantity", 1)})
        if contents: out[it["name"]] = contents
    return out

def build_languages():
    try: raw = load("languages.json")
    except Exception: return []
    return sorted({l["name"] for l in raw.get("language", []) if is_src(l) and l.get("name")})

def is_mundane_tool(it):   # a real tool/instrument you can be proficient with — not a magic item (+N/wondrous/attunement) sharing a tool type
    nm = it.get("name", "")
    if not nm or it.get("wondrous") or it.get("reqAttune") or it.get("rarity") in MAGIC_RARITY or it.get("bonusWeapon") or it.get("bonusAc") or it.get("bonusSpellAttack"): return False
    if re.match(r"^\+\d", nm): return False   # "+1 Rhythm-Maker's Drum"
    return True

def build_tools(items_base, items):   # AT/INS live in items-base.json; GS/T (thieves' tools, kits, gaming sets) live in items.json
    out = set()
    for it in list(items_base.get("baseitem", [])) + list(items.get("item", [])):
        if is_src(it) and it.get("type", "").split("|")[0] in TOOL_TYPES and is_mundane_tool(it): out.add(it["name"])
    return sorted(out)

def build_tool_cats(items_base, items):   # tools split by category so a generic "of your choice" grant can offer concrete picks
    artisan, instrument = set(), set()
    for it in list(items_base.get("baseitem", [])) + list(items.get("item", [])):
        if not is_src(it) or not is_mundane_tool(it): continue
        t = it.get("type", "").split("|")[0]
        if t == "AT": artisan.add(it["name"])
        elif t == "INS": instrument.add(it["name"])
    return {"artisan": sorted(artisan), "instrument": sorted(instrument)}

def render_range(r):
    if not isinstance(r, dict): return str(r)
    d = r.get("distance", {})
    if r.get("type") == "point" and d: return f"{d.get('amount','')} {d.get('type','')}".strip()
    return r.get("type", "")

def render_duration(d):
    if not d: return ""
    x = d[0]
    if x.get("type") == "timed":
        dur = x.get("duration", {})
        return f"{'Concentration, up to ' if x.get('concentration') else ''}{dur.get('amount','')} {dur.get('type','')}"
    return x.get("type", "")

def main():
    races = load("races.json")
    out = {
        "_meta": {"book": book_name(SRC_TAG), "dataVersion": DATA_VERSION,
                  "source": f"D&D 5e {SRC_TAG} via local 5eTools — personal use, do not redistribute"},
        "races": build_races(races),
        "backgrounds": build_backgrounds(load("backgrounds.json")),
        "classes": None,   # filled below (build_classes also yields the cross-book subclass maps)
        "feats": build_feats(load("feats.json")),
        "spells": build_spells(),
        "classSpells": build_class_spells(),
        "monsters": build_monsters(),
        "acItems": build_ac_items(),
    }
    # `subclasses` / `subAug` carry this book's subclasses for classes it doesn't define
    # (EGW → the PHB Wizard); mergeBook attaches them to whichever class is already loaded.
    out["classes"], out["subclasses"], out["subAug"] = build_classes()
    items_base = load("items-base.json")
    try: items = load("items.json")
    except Exception: items = {}
    weapons, armor = build_items(items_base, items)
    out["weapons"], out["armor"] = weapons, armor
    out["tools"] = build_tools(items_base, items)
    out["toolCats"] = build_tool_cats(items_base, items)
    out["languages"] = build_languages()
    out["packs"] = build_packs(items)
    out["itemWeights"] = build_item_weights(items_base, items)
    out["itemVariantAffixes"] = build_item_variant_affixes()   # v2.174.2: weights for typed magic-variant names (base item weight × multiplier)
    out["itemNames"] = build_item_names(items_base, items)
    out["futuristic"] = build_futuristic(items_base, items)
    out["modern"] = build_modern(items_base, items)
    out["renaissance"] = build_renaissance(items_base, items)
    out["containers"] = build_containers(items_base, items)
    out["attuneItems"] = build_attune_items(items_base, items)
    out["magicItems"] = build_magic_items(items_base, items)
    out["itemText"] = build_item_text(items_base, items)
    out["itemSpells"] = build_item_spells(items_base, items)   # v27: magic-item spell grants → "Granted Spells" table
    out["attackSpells"] = build_attack_spells()                # v28: spell-attack-roll names → Spell Sniper cantrip filter
    out["spellUpcast"] = build_spell_upcast([s["name"] for s in out["spells"]])   # v29: per-slot-level damage scaling → upcast picker
    out["itemAdvText"] = build_item_adv_text(items_base, items)   # v30: item (dis)advantage sentences → live Defenses item line
    out["magicWeapons"] = {**build_variant_weapons(items_base), **build_magic_weapons(items)}   # variant templates (Flame Tongue ×bases) + concrete named magic weapons → Attacks rows
    out["optionalFeatures"] = build_optional_features()        # v33: de-baked invocation/maneuver/metamagic/fighting-style rules text → DATA layer
    out["conditionText"] = build_condition_text()              # verbatim PHB condition rules → Conditions panel
    out["tceText"] = build_tce_text()                          # verbatim TCE optional-rule text → Tasha's toggles + generated feature blocks
    json.dump(out, open(OUT, "w"), separators=(",", ":"), ensure_ascii=False)
    sz = os.path.getsize(OUT)
    print(f"wrote {OUT}  ({sz/1024:.0f} KB)")
    for k, v in out.items():
        if isinstance(v, list): print(f"  {k}: {len(v)}")
    build_sheet(out)
    return out

def build_sheet(data):
    """Bake the extracted data into a personal single-file copy of the sheet (gitignored)."""
    here = os.path.dirname(os.path.abspath(__file__))
    app = os.path.join(here, "Character Sheet.html")
    out = os.path.join(here, "Character Sheet (Source Data).html")
    if not os.path.exists(app):
        print("  (skip build_sheet: Character Sheet.html not found)"); return
    html = open(app).read()
    blob = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
    new = re.sub(r'(<script id="source-data" type="application/json">).*?(</script>)',
                 lambda m: m.group(1) + blob + m.group(2), html, count=1, flags=re.S)
    if new == html:
        print("  (skip build_sheet: no #source-data block in Character Sheet.html yet)"); return
    open(out, "w").write(new)
    print(f"  baked -> {out}  ({os.path.getsize(out)/1024:.0f} KB)")

if __name__ == "__main__":
    main()
