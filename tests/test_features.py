"""Class-feature tests (2.177.0): the builder gives each fixed language, skill and saving throw of a class or subclass
feature, and asks for each choice a feature gives one time (a language, a skill, Expertise, a saving throw, a tool,
an option). The app holds these in one table, FEATURE_PICKS.

The oracle is the 5eTools data (FIVETOOLS_DATA, default ~/My Drive/5etools/data):
  * each row of the table names a 2014 feature. The feature must exist at that level, and its text must hold each
    name and number of the row.
  * a scan of all 2014 class and subclass features finds the sentences that give a language, a skill, a saving throw,
    Expertise or a tool of the player's choice. Each such feature of a baked class must be in the table or in
    NOT_IN_TABLE with the reason.
  * each row is then built in the page: the builder asks, the test picks, and the sheet must show the result.
The control is the release before the table (PREV in test_choices.py) and MUST fail.

Spell picks (2.178.0): a row of kind "spell" is a spell the player chooses one time (the bonus cantrip of a Land druid,
Magical Secrets, Mystic Arcanum). The oracle for the rows is the additionalSpells data of the class files ("choose"
filters) and the feature text. The oracle for the offered lists is spells/sources.json with the spell files. The
control for these checks is 2.177.0 (PREV_SPELL).

Infusions (2.179.0): the builder asks an artificer for the infusions. The oracle is the "Infusions Known" column of the
2014 artificer table and the infusions of optionalfeatures.json (name, level, "requires attunement").

Proficiency picks (2.188.0): a row of kind "weapon" is a weapon type the player chooses (the kensei weapons, the weapon
of a Bladesinger). The oracle for the offered weapons is items-base.json: the category, the melee or ranged type and the
property codes of each 2014 weapon. A row with `alt` is the other tool of a feature that gives a fixed tool "if you
already have this proficiency" (the four artificer specialists): the builder asks only a character who has the tool from
another source. A race with a tool "of your choice" (toolProficiencies {"any": n} in races.json) gets the tool dialog
after the build. The control for these checks is 2.187.0 (PREV_PROF).
Usage: python3 tests/test_features.py [table] [coverage] [sweep] [cases] [spells] [infusions] [profs]"""
import asyncio
import copy
import glob
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from brewlib import BOOKS as BREW_BOOKS
from playwright.async_api import async_playwright
from test_choices import (
    DATA_DIR,
    JS_BUILD,
    OUT,
    PREV,
    ROOT,
    boot,
    check,
    fails,
    is_2024,
)

PREV_SPELL = "6d7d9ea"   # 2.177.0, the release before the spell picks
PREV_PROF = "31cb059"   # 2.187.0, the release before the weapon picks, the alternative tools and the any-tool grant
GRANT_REV = 5   # the newest grant revision of this build (RACELANG_REV in index.html)
WORDS = {2: "two", 3: "three", 5: "five"}
ORDINAL = {6: "6th", 11: "11th", 17: "17th"}
# what the feature text must say for each pool of a weapon row (FC_WEAPON_POOLS in index.html)
POOL_TEXT = {"oneHand": ["one type of one-handed melee weapon of your choice"], "kenseiMelee": ["one melee weapon", "lacks the heavy and special properties"],
             "kenseiRanged": ["one ranged weapon", "lacks the heavy and special properties", "the longbow is also a valid choice"],
             "kensei": ["another type of weapon", "either melee or ranged", "following the criteria above"]}
SCHOOLS = {"A": "Abjuration", "C": "Conjuration", "D": "Divination", "E": "Enchantment", "V": "Evocation", "I": "Illusion", "N": "Necromancy", "T": "Transmutation"}
ABILITY = {"str": "strength", "dex": "dexterity", "con": "constitution", "int": "intelligence", "wis": "wisdom", "cha": "charisma"}

def js_json(html, name):
    m = re.search(r"const " + re.escape(name) + r" = /\*@JSON\*/(.*?)/\*@END\*/;", html, re.DOTALL)
    if not m: raise SystemExit(f"{name} is not in index.html")
    return json.loads(m.group(1))

# ---- oracle: the text of each 2014 feature ----------------------------------------------------------------------------
def _strip(s): return re.sub(r"\{@\w+ ([^}|]+)[^}]*\}", r"\1", s)

def _text(e):
    out = []
    def walk(x):
        if isinstance(x, str): out.append(_strip(x))
        elif isinstance(x, list):
            for v in x: walk(v)
        elif isinstance(x, dict):
            if x.get("type") in ("refOptionalfeature", "refClassFeature", "refSubclassFeature"): return
            if "name" in x and x.get("type") in ("entries", "inset", "options"): out.append("[" + _strip(str(x["name"])) + "]")
            for k in ("entries", "items", "entry", "rows", "colLabels"):
                if k in x: walk(x[k])
    walk(e); return " ".join(out)

def features():
    """{(class, subclass name or "", level, feature name): [text, ...]} for each 2014 class and subclass feature"""
    out = {}
    for f in sorted(glob.glob(str(DATA_DIR / "class" / "class-*.json"))):
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        names = {(s["className"], s["shortName"], s["source"]): s["name"] for s in d.get("subclass", []) if not is_2024(s)}
        for x in d.get("classFeature", []):
            if not is_2024(x): out.setdefault((x["className"], "", x["level"], x["name"]), []).append(_text(x.get("entries", [])))
        for x in d.get("subclassFeature", []):
            n = names.get((x["className"], x.get("subclassShortName"), x.get("subclassSource")))
            if n and not is_2024(x): out.setdefault((x["className"], n, x["level"], x["name"]), []).append(_text(x.get("entries", [])))
    return out

def row_problems(key, r, idx, html):
    """what the 2014 text of the row's feature does not confirm ([] = the row agrees with the source)"""
    cls, _, sub = key.partition("|")
    texts = idx.get((cls, sub, r.get("fl", r["l"]), r["f"]))   # fl = the level of the feature, when the row is a later pick of it
    if not texts: return ["no 2014 feature of that name at that level"]
    def one(t):
        t = t.lower(); p = []; g = r.get("give", {}); kind = r.get("kind")
        need = g.get("lang", []) + g.get("skill", []) + g.get("expert", []) + (r["from"] if isinstance(r.get("from"), list) else [])
        need += [r[k] for k in ("first", "tool") if r.get(k)]
        for n in need:
            if any(w not in t for w in re.findall(r"[a-z']+", n.lower())): p.append(f"the text does not name {n}")
        for k in g.get("save", []):
            if ABILITY[k] not in t and "all saving throws" not in t: p.append(f"the text gives no {k} saving throw")
        if r.get("n", 1) > 1 and WORDS[r["n"]] not in t: p.append(f"the text does not say {WORDS[r['n']]}")
        if (kind == "lang" or r.get("orLang")) and "language" not in t and "speak, read, and write" not in t: p.append("no language in the text")
        if kind == "skill" and "skill" not in t: p.append("no skill in the text")
        if kind == "save" and "saving throw" not in t: p.append("no saving throw in the text")
        if kind == "tool" and not ("artisan's tools" in t if r.get("cat") else "gaming set" in t if r.get("from") == "@gaming" else "your choice" in t): p.append("no tool choice in the text")
        if (kind == "expert" or r.get("double") or g.get("expert")) and "proficien" not in t: p.append("no proficiency in the text")
        if r.get("none") and "already proficient" not in t: p.append("the text has no \"already proficient\" case")
        if r.get("alt"):
            if f"proficiency with {r['alt'].lower()}" not in t: p.append(f"the text does not give {r['alt']}")
            if not re.search(r"if you already have this (tool )?proficiency, you gain proficiency with one other type of artisan's tools of your choice", t): p.append("the text has no \"if you already have this proficiency\" case")
        if kind == "weapon":
            p += [f"the text does not say {w!r}" for w in POOL_TEXT[r["pool"]] if w not in t]
            if r.get("fl") and ORDINAL[r["l"]] not in t: p.append(f"the text does not name the {ORDINAL[r['l']]} level")
            if r.get("monk") and "monk weapons for you" not in t: p.append("the text does not make the weapons monk weapons")
            if r.get("line") and f"[{r['line'].lower()}]" not in t: p.append(f"the feature has no part with the name {r['line']}")
            if "proficiency with" not in t: p.append("no weapon proficiency in the text")
        if kind == "note" and r.get("p", "").lower() not in t: p.append("the text does not name " + r.get("p", ""))
        if kind == "spell":
            lo, hi = r["sl"]
            if hi == 0 and "cantrip" not in t: p.append("no cantrip in the text")
            if hi > 0 and "spell" not in t: p.append("no spell in the text")
            if lo == 0 and hi > 0 and "or a cantrip" not in t: p.append("the text does not permit a cantrip")
            if lo == hi > 0 and (f"choose one {hi}th-level spell" if r.get("arcanum") else f"{hi}th") not in t: p.append(f"the text does not name the {hi}th level")
            if r.get("cls") and r["cls"].lower() not in t: p.append(f"the text does not name the {r['cls']} list")
            if not r.get("cls") and not re.search(r"from any (class|spell list)", t): p.append("the text does not say \"any class\"")
            if r.get("school") and r["school"].lower() not in t: p.append(f"the text does not name {r['school']}")
            if bool(r.get("count")) != ("spells known column" in t): p.append("the count flag does not agree with the text")
            if bool(r.get("arcanum")) != ("arcanum" in t and "without expending a spell slot" in t and "long rest" in t): p.append("the arcanum flag does not agree with the text")
        for k in ("on", "off"):
            if r.get(k) and f'id:"{r[k]}"' not in html: p.append(f"no optional class feature {r[k]} in the app")
        return p
    return min((one(t) for t in texts), key=len)

# ---- oracle: the spells a class or subclass lets the player choose one time (additionalSpells "choose" filters) --------
def _choose(o, lvl, out):
    if isinstance(o, dict):
        if "choose" in o:
            f = dict(p.split("=") for p in o["choose"].split("|") if p); lv = [int(x) for x in f.get("level", "0;9").split(";")]   # an empty filter = a spell of each level
            out += [(lvl, min(lv), max(lv), f.get("class"), SCHOOLS.get(f.get("school", "")))] * o.get("count", 1)
        else:
            for v in o.values(): _choose(v, lvl, out)
    elif isinstance(o, list):
        for v in o: _choose(v, lvl, out)

def spell_choices():
    """({"Class|Subclass": [(class level, lowest spell level, highest, class list, school), …]}, keys whose alternative
    blocks do not agree). A subclass has the choice from the level that gives the subclass."""
    out = {}; odd = []
    for f in sorted(glob.glob(str(DATA_DIR / "class" / "class-*.json"))):
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        gain = {c["name"]: min((int(x["classFeature"].split("|")[3]) for x in c["classFeatures"] if isinstance(x, dict) and x.get("gainSubclassFeature")), default=0) for c in d.get("class", []) if not is_2024(c)}
        for x in d.get("class", []) + d.get("subclass", []):
            if is_2024(x) or not x.get("additionalSpells"): continue
            sub = "className" in x; key = f"{x['className']}|{x['name']}" if sub else x["name"]; blocks = []
            for b in x["additionalSpells"]:
                got = []
                for kind in ("known", "prepared", "innate", "expanded"):
                    for lvl, v in (b.get(kind) or {}).items(): _choose(v, max(int(re.sub(r"\D", "", lvl) or 0), gain[x["className"]] if sub else 0), got)
                blocks.append(sorted(got, key=str))
            if not blocks[0]: continue
            if any(b != blocks[0] for b in blocks): odd.append(key)
            out[key] = blocks[0]
    return out, odd

def table_spell_rows(table):
    """the same shape from the spell rows of the table (Mystic Arcanum is not in additionalSpells: its text is the oracle)"""
    out = {}
    for key, rows in table.items():
        got = [(r["l"], r["sl"][0], r["sl"][1], r.get("cls"), r.get("school")) for r in rows if r.get("kind") == "spell" and not r.get("arcanum") for _ in range(r.get("n", 1))]
        if got: out[key] = sorted(got, key=str)
    return out

def spell_lists():
    """{lower-case spell name: (printed name, level, school, {class})} for the 2014 spells and the 2014 class lists"""
    out = {}
    for f in sorted(glob.glob(str(DATA_DIR / "spells" / "spells-*.json"))):
        for s in json.loads(Path(f).read_text(encoding="utf-8")).get("spell", []):
            if not is_2024(s): out.setdefault((s["name"].lower(), s["source"]), [s["name"], s["level"], SCHOOLS[s["school"]], set()])
    for src, spells in json.loads((DATA_DIR / "spells" / "sources.json").read_text(encoding="utf-8")).items():
        for name, v in spells.items():
            e = out.get((name.lower(), src))
            if e: e[3].update(c["name"] for k in ("class", "classVariant") for c in v.get(k, []) if not is_2024(c))
    by = {}
    for (n, _), e in out.items():
        if n in by: by[n][3].update(e[3])
        else: by[n] = e
    return by

def spells_known(cls, lvl):
    """the Spells Known number of a 2014 class at a level, from the class table"""
    d = json.loads((DATA_DIR / "class" / f"class-{cls.lower()}.json").read_text(encoding="utf-8")); c = next(x for x in d["class"] if x["name"] == cls and not is_2024(x))
    for g in c["classTableGroups"]:
        labels = [_strip(str(x)) for x in g.get("colLabels", [])]
        if "Spells Known" in labels: return g["rows"][lvl - 1][labels.index("Spells Known")]
    raise SystemExit(f"no Spells Known column for {cls}")

def infusion_facts():
    """(the Infusions Known number of each level, {infusion: [lowest artificer level, the item needs attunement]}) for 2014"""
    d = json.loads((DATA_DIR / "class" / "class-artificer.json").read_text(encoding="utf-8")); c = next(x for x in d["class"] if x["name"] == "Artificer" and not is_2024(x)); known = []
    for g in c["classTableGroups"]:
        labels = [_strip(str(x)) for x in g.get("colLabels", [])]
        if "Infusions Known" in labels: known = [r[labels.index("Infusions Known")] for r in g["rows"]]
    inf = {}
    for x in json.loads((DATA_DIR / "optionalfeatures.json").read_text(encoding="utf-8"))["optionalfeature"]:
        if "AI" in x.get("featureType", []) and not is_2024(x):
            pr = x.get("prerequisite") or []
            inf[x["name"]] = [max((p["level"]["level"] for p in pr if "level" in p), default=1), any("requires attunement" in i for p in pr for i in p.get("item", []))]
    return known, inf

# ---- coverage: a sentence that gives a language, a skill, a saving throw, Expertise or a tool of the player's choice --
SCAN = re.compile(r"gains? proficiency (in|with) [^.]{0,120}(skills?\b|saving throws?|your choice)"
                  r"|proficiency (in|with) [^.]{0,80}(skills?\b|saving throws?)"
                  r"|(skills?|languages?|tools|supplies|gaming set) of your choice|your choice of [^.]{0,60}(supplies|tools|kit)"
                  r"|speak, read, and write|learn (one|two|three) [^.]{0,30}languages?|associated language|you know druidic|learned thieves' cant"
                  r"|proficiency bonus is doubled|choose (one|two) (more )?of your (skill )?proficiencies", re.IGNORECASE)
# Features the scan finds that the table does not hold, each with the reason. Key: "Class|Subclass|level|Feature".
NOT_IN_TABLE = {}
_R = lambda reason, *keys: NOT_IN_TABLE.update({k: reason for k in keys})
_R("barbarianChoicesFor asks for the Primal Knowledge skills", "Barbarian||3|Primal Knowledge")
_R("rangerChoicesFor asks for the Canny skill and the favored terrain; the table adds the languages", "Ranger||1|Natural Explorer")
_R("the choice is made again on each use or each rest, not one time",
   "Cleric|Knowledge Domain|2|Channel Divinity: Knowledge of the Ages", "Wizard|School of Transmutation|6|Transmuter's Stone")
# a sentence that lets the player choose a type of weapon to be proficient with
WEAPON_SCAN = re.compile(r"proficiency with one type of [^.]{0,40}weapon of your choice|types? of weapons? to be your", re.IGNORECASE)

def scan(idx, baked):
    """{feature key: first sentence found} for the features of the baked classes and subclasses"""
    found = {}
    for (cls, sub, lvl, name), texts in idx.items():
        if cls not in baked or (sub and sub not in baked[cls]): continue
        for t in texts:
            m = SCAN.search(t)
            if m: found.setdefault(f"{cls}|{sub}|{lvl}|{name}", t[max(0, t.rfind(".", 0, m.start()) + 1): t.find(".", m.end()) + 1].strip()[:200])
    return found

def weapon_facts():
    """{lower-case name: (category, melee, property codes)} for each 2014 simple or martial weapon of items-base.json"""
    out = {}
    for it in json.loads((DATA_DIR / "items-base.json").read_text(encoding="utf-8")).get("baseitem", []):
        if it.get("weaponCategory") in ("simple", "martial") and not is_2024(it):
            out[it["name"].lower()] = (it["weaponCategory"], str(it.get("type", "")).split("|")[0] == "M", {str(p.get("uid") if isinstance(p, dict) else p).split("|")[0] for p in it.get("property", [])})
    return out

# the rule of each pool, on the property codes of the source data (2H two-handed, H heavy, S special)
POOLS = {"oneHand": lambda n, m, p: m and "2H" not in p,
         "kenseiMelee": lambda n, m, p: m and not ({"H", "S"} & p),
         "kenseiRanged": lambda n, m, p: not m and (not ({"H", "S"} & p) or n == "longbow"),
         "kensei": lambda n, m, p: not ({"H", "S"} & p) or n == "longbow"}

def gaming_sets():
    out = set()
    for f in ("items.json", "items-base.json"):
        d = json.loads((DATA_DIR / f).read_text(encoding="utf-8"))
        for it in d.get("item", []) + d.get("baseitem", []):
            if str(it.get("type", "")).split("|")[0] == "GS" and not is_2024(it): out.add(it["name"].lower())
    return out

# ---- the page ---------------------------------------------------------------------------------------------------------
# builds one class entry, ticks the first class skills, answers each table pick with its first free option, creates the
# character, and reports what the sheet holds
JS_ROW = r"""async ([cls, lvl, sub, opt, tce]) => {
  Object.keys(tce || {}).forEach(k => { if(tce[k]) delete tceOff[k]; else tceOff[k] = true; });
  const w = wizClasses[0]; w.classChoices = {};
  if(opt){ const g = ((subOf(w)||{}).featChoices||[]).find(x => x.options.includes(opt)); if(g) w.subOpts[g.label] = opt; }
  wizStep = 3; renderWizStep(); const cbs = [...document.querySelectorAll(".wiz-skill-cb")], max = (findBy(DATA.classes, cls).skillChoose||{}).count || 0;
  cbs.filter(c => !c.disabled).slice(0, max).forEach(c => { c.checked = true; }); updateWizSkillLimit(); snapSkillsDraft();   /* what a click on a box keeps: the Skills step is drawn again for the Expertise picks */ const classSkills = cbs.filter(c => c.checked).map(c => c.value);
  $("wiz-bg").value = "Acolyte";   // two more skills (Insight, Religion), so that a build has a proficiency for each Expertise pick
  wizStep = 2; renderWizStep();
  const asked = pendingFor(wizClasses).filter(p => p.kind === "fc").map(p => p.label);
  for(let guard = 0; guard < 40; guard++){
    const s = document.querySelector('#wiz-pending .wiz-pend-row:not(.wiz-made-row) select[data-id^="fc:"], #wiz-pending .wiz-pend-row:not(.wiz-made-row) select[data-key^="tool:fc:"]'); if(!s) break;
    const o = [...s.options].find(x => x.value && !x.disabled); if(!o) break;
    s.value = o.value; s.dispatchEvent(new Event("change", {bubbles:true}));
  }
  wizStep = 3; renderWizStep();   // Expertise picks are on the Skills step since 2.186.0
  for(let guard = 0; guard < 40; guard++){
    const s = document.querySelector('#wiz-expertise .wiz-pend-row:not(.wiz-made-row) select'); if(!s) break;
    const o = [...s.options].find(x => x.value && !x.disabled); if(!o) break;
    s.value = o.value; s.dispatchEvent(new Event("change", {bubbles:true}));
  }
  wizStep = 2; renderWizStep();
  const picks = Object.assign({}, w.classChoices), made = [...document.querySelectorAll("#wiz-pending .wiz-made-row select[data-val], #wiz-expertise .wiz-made-row select[data-val]")].map(s => [s.dataset.id || s.dataset.key, s.value]);
  createCharacter();
  return {asked, picks, made, classSkills, rows: fcRows(charClasses[0]).map(r => Object.assign({}, r, {keys: [...Array(r.n||1)].map((_, k) => fcKey(r, k))})),
    langs: sheetLanguages(), prof: $("proficiencies").value.split("\n"), feats: $("features").value.split(/\n\n+/).filter(b => b.length < 200),
    skp: SKILLS.filter(s => $("skp-"+s[0]).checked).map(s => s[1]), ske: SKILLS.filter(s => $("ske-"+s[0]).checked).map(s => s[1]),
    sp0: (spellEntriesOf(0)[0]||[]).map(r => r.name).filter(Boolean), spL: [1,2,3,4,5,6,7,8,9].flatMap(l => (spellEntriesOf(0)[l]||[]).filter(r => r.prep).map(r => r.name)),
    always: [...alwaysPreparedNames(sEl(0,"spellclass").value)], granted: grantedSpellRows().map(r => [r.kind, r.source, r.spell, r.use]),
    lim: [...Array(NLIMITED)].map((_, i) => $("lfname-"+i).value).filter(Boolean), lv: Object.fromEntries(Object.values(picks).filter(v => spellData(v)).map(v => [v, spellData(v).level])),
    saves: ABILITIES.filter(a => $("savep-"+a[0]).checked).map(a => a[1]), left: pendingFor(charClasses).filter(p => p.kind === "fc").map(p => p.label), status: ($("status")||{}).textContent || ""};
}"""
JS_RESET = r"""() => { for(let i = 0; i < NLIMITED; i++) clearLfRow(i); genFcSpells = []; document.querySelectorAll('#saves input[type="checkbox"], #skills input[type="checkbox"]').forEach(c => { c.checked = false; }); $("wiz-skills").innerHTML = ""; wizDraft = {}; $("background").value = ""; }"""

def expected(r, out, skills, langs):
    """the problems of one built row ([] = the sheet shows the row)"""
    p = []; g = r.get("give", {}); picks = [out["picks"].get(k) for k in r.get("keys", [])] if r.get("kind") else []
    for n in g.get("lang", []):
        if n not in out["langs"]: p.append(f"no {n} on the Languages line")
    for n in g.get("skill", []) + g.get("expert", []):
        if n not in out["skp"]: p.append(f"{n} not ticked")
    for n in g.get("expert", []):
        if n not in out["ske"]: p.append(f"no Expertise in {n}")
    for k in g.get("save", []):
        if ABILITY[k].title() not in out["saves"]: p.append(f"no {k} save")
    if not r.get("kind"): return p
    if any(not v for v in picks): return p + [f"a pick was not made: {picks}"]
    kind = r["kind"]
    for v in picks:
        if kind == "lang" or (r.get("orLang") and v not in skills):
            if v not in out["langs"] or v not in langs: p.append(f"language {v} not on the sheet")
        elif kind == "skill":
            if v == r.get("none"): continue
            if v not in out["skp"] or (r.get("double") and v not in out["ske"]): p.append(f"skill {v} not ticked")
        elif kind == "expert":
            if v != r.get("tool") and v not in out["ske"]: p.append(f"no Expertise in {v}")
        elif kind == "save":
            if v not in out["saves"]: p.append(f"no {v} save")
        elif kind == "tool" and not any(l.startswith("Tools:") and v in l and r["owner"] in l for l in out["prof"]): p.append(f"no Tools line with {v}")
        elif kind == "weapon" and not any(l.startswith("Weapons:") and v in l and l.endswith(f"({r['owner']})") for l in out["prof"]): p.append(f"no Weapons line with {v}")
        elif kind == "spell":
            if r.get("arcanum"):
                if ["Class", r["f"], v, "1/Long Rest"] not in out["granted"] or f"Mystic Arcanum ({v})" not in out["lim"] or v in out["sp0"] + out["spL"]: p.append(f"{v} is not a granted spell with a Limited Features row")
            elif out["lv"].get(v) == 0:
                if v not in out["sp0"]: p.append(f"cantrip {v} is not in the cantrip rows")
            elif v not in out["spL"] and v.lower() not in out["always"]: p.append(f"spell {v} is not known or prepared at all times")
    named = [v for v in picks if v != r.get("none")]   # "no other skill" leaves no line
    if r.get("line"):   # the picks of each row with this name are on one line
        mine = [b for b in out["feats"] if b.startswith(r["line"] + ": ") and b.endswith(f" ({r['owner']} {r.get('fl', r['l'])}).")]
        if len(mine) != 1 or any(v not in mine[0][len(r["line"]) + 2:].split(" (")[0].split(", ") for v in named): p.append(f"no one Features line {r['line']!r} with {named}: {mine}")
        return p
    line = f"{r.get('p') or r['f']}: {', '.join(named)} ({r['owner']} {r['l']})."
    if named and line not in out["feats"]: p.append(f"no Features line {line!r}")
    return p

async def build(page, cls, lvl, sub, opt="", tce=None):
    await page.evaluate(JS_RESET); await page.evaluate(JS_BUILD, [cls, lvl, sub])
    return await page.evaluate(JS_ROW, [cls, lvl, sub, opt, tce or {}])

async def run_sweep(page, table):
    skills = await page.evaluate("() => SKILLS.map(s => s[1])"); langs = await page.evaluate("() => DATA.languages.slice()")
    rows = 0; bad = []
    for key, trs in table.items():
        cls, _, sub = key.partition("|"); lvl = max(r["l"] for r in trs); mine = (table.get(cls, []) if sub else []) + trs   # a subclass build also holds the rows of its class
        rules = sorted({r[k] for r in mine for k in ("on", "off") if r.get(k)})
        for state in ([False, True] if rules else [None]):   # rows that need an optional class feature of Tasha's: one build without the features, one with them
            tce = {k: state for k in rules}; live = [r for r in mine if r["l"] <= lvl and not ((r.get("on") and not state) or (r.get("off") and state)) and not r.get("alt")]   # an `alt` row is for a character who has the tool: run_profs builds one
            out = await build(page, cls, lvl, sub, next((r["opt"] for r in trs if r.get("opt")), ""), tce)
            if len(out["rows"]) != len(live): bad.append((key, "rows", len(out["rows"]), len(live)))
            want = sum(r.get("n", 1) for r in live if r.get("kind"))
            if len(out["asked"]) != want: bad.append((key, "asked", out["asked"]))
            if out["left"]: bad.append((key, "left", out["left"]))
            if len(out["made"]) != want or any(v != out["picks"].get(k) for k, v in out["made"]): bad.append((key, "made", out["made"]))
            for r in out["rows"]:
                rows += 1; p = expected(r, out, skills, langs)
                if p: bad.append((key, r["f"], p))
    if bad: (OUT / "features-sweep.json").write_text(json.dumps(bad, indent=1, ensure_ascii=False), encoding="utf-8")
    check(f"each row of the table, built in the page: asked, picked, shown again, and on the sheet ({rows} rows)", rows >= 50 and not bad, bad[:8])
    out = await build(page, "Ranger", 14, "", "", {"ranger-favored-foe": True, "ranger-deft-explorer": True})
    check("a ranger with Favored Foe and Deft Explorer: two Canny languages, no favored-enemy rows", len(out["asked"]) == 2 and all("Deft Explorer" in a for a in out["asked"]), out["asked"])
    await page.evaluate("() => { tceOff = {}; }")

async def run_cases(page, get_prev, table):
    prev = await get_prev()
    # the two secret languages come from the class, because the pickers no longer offer them
    for cls, lang in (("Druid", "Druidic"), ("Rogue", "Thieves' Cant")):
        new = await build(page, cls, 1, ""); await prev.evaluate(JS_BUILD, [cls, 1, ""])
        old = await prev.evaluate("() => { createCharacter(); return $('proficiencies').value; }")
        check(f"{cls} 1 knows {lang}; control: 2.176.0 gives none", lang in new["langs"] and lang not in old, (new["langs"], old[-80:]))
    check("control: 2.176.0 has no table", await prev.evaluate("() => typeof FEATURE_PICKS") == "undefined")
    # Kensei: one of the two supplies, not both
    new = await build(page, "Monk", 3, "Way of the Kensei"); await prev.evaluate(JS_BUILD, ["Monk", 3, "Way of the Kensei"])
    old = await prev.evaluate("() => { createCharacter(); return $('proficiencies').value.split('\\n').filter(l => /Kensei/.test(l)); }")
    mine = [l for l in new["prof"] if "Kensei" in l and l.startswith("Tools:")]
    check("Kensei: one of calligrapher's or painter's supplies; control: 2.176.0 gives both", mine == ["Tools: Calligrapher's Supplies (Way of the Kensei)"] and len(old) == 1 and "Painter" in old[0] and "Calligrapher" in old[0], (mine, old))
    diff = await page.evaluate("() => { const o = {}; DATA.classes.forEach(c => (c.subclasses||[]).forEach(s => (s.features||[]).forEach(f => { o[c.name + '|' + s.name + '|' + f.name] = JSON.stringify(scanFeatureProf(f.text)); }))); return o; }")
    was = await prev.evaluate("() => { const o = {}; DATA.classes.forEach(c => (c.subclasses||[]).forEach(s => (s.features||[]).forEach(f => { o[c.name + '|' + s.name + '|' + f.name] = JSON.stringify(scanFeatureProf(f.text)); }))); return o; }")
    brew_subs = set(await page.evaluate("(books) => books.flatMap(bk => Object.values((DATA._meta.raw[bk] || {}).subclasses || {}).flat().map(s => s.name))", list(BREW_BOOKS)))
    changed = sorted(k for k in diff if diff[k] != was.get(k) and k.split("|")[1] not in brew_subs)   # the subclasses of the brew books (2.192.0) are new
    check("the armor, weapon and tool scan changed for the Kensei feature only", changed == ["Monk|Way of the Kensei|Path of the Kensei"], changed)
    # Expertise needs the proficiency
    await page.evaluate(JS_RESET); await page.evaluate(JS_BUILD, ["Rogue", 1, ""])
    r = await page.evaluate(r"""() => { const w = wizClasses[0]; w.classChoices = {"fc:c:exp1:0": "Arcana", "fc:c:exp1:1": "Thieves' Tools"}; createCharacter();
      return {ske: $("ske-arcana").checked, skp: $("skp-arcana").checked, left: pendingFor(charClasses).filter(p => p.kind === "fc").map(p => p.label), cc: charClasses[0].classChoices, status: $("status").textContent,
        line: $("features").value.split(/\n\n+/).filter(b => /^Expertise: /.test(b))}; }""")
    check("Expertise in a skill the character lacks is not applied and is asked again", r["ske"] is False and r["skp"] is False and len(r["left"]) == 1 and "fc:c:exp1:0" not in r["cc"]
          and r["line"] == ["Expertise: Thieves' Tools (Rogue 1)."] and "Arcana" in r["status"], r)
    # Edit Character replaces a changed pick
    await build(page, "Cleric", 1, "Knowledge Domain")
    r = await page.evaluate(r"""() => { const before = {langs: sheetLanguages(), skp: SKILLS.filter(s => $("skp-"+s[0]).checked).map(s => s[1])};
      openWizard(); wizStep = 2; renderWizStep();
      const set = (id, v) => { const s = document.querySelector(`#wiz-pending select[data-id="${id}"]`); setPick(s, v); s.dispatchEvent(new Event("change", {bubbles:true})); };
      set("fc:s:skill:0", "Medicine"); set("fc:s:lang:0", "Orc"); createCharacter();
      return {before, langs: sheetLanguages(), skp: SKILLS.filter(s => $("skp-"+s[0]).checked).map(s => s[1]), ske: SKILLS.filter(s => $("ske-"+s[0]).checked).map(s => s[1]),
        lines: $("features").value.split(/\n\n+/).filter(b => /^Blessings of Knowledge: /.test(b)), saved: [collect().genTicks, collect().genLangs]}; }""")
    b = r["before"]
    first = next(n for n in b["skp"] if n in ("Arcana", "Nature"))   # the first Blessings of Knowledge skill that the build picked
    check("Edit Character: a changed skill and a changed language replace the first picks", first not in r["skp"] and first not in r["ske"] and "Medicine" in r["ske"] and len(r["ske"]) == 2
          and "Orc" in r["langs"] and b["langs"][0] not in r["langs"] and len(r["langs"]) == len(b["langs"]) and len(r["lines"]) == 2 and len(r["saved"][0]) == 4 and len(r["saved"][1]) == 2, r)
    # a saved character keeps its record across a reload
    r = await page.evaluate("() => { const d = JSON.parse(JSON.stringify(collect())); applyAll(d); return [genTicks.length, genLangs.length, pendingFor(charClasses).filter(p => p.kind === 'fc').length]; }")
    check("a reload keeps the record of what the table ticked and added", r == [4, 2, 0], r)
    # a skill a feature gives cannot be picked again as a class skill
    js = "() => { wizStep = 3; renderWizStep(); return [...document.querySelectorAll('.wiz-skill-cb')].filter(c => c.disabled).map(c => c.value); }"
    await page.evaluate(JS_RESET); await page.evaluate(JS_BUILD, ["Monk", 3, "Way of Mercy"]); r = await page.evaluate(js)
    await prev.evaluate(JS_BUILD, ["Monk", 3, "Way of Mercy"]); old = await prev.evaluate(js)
    check("Way of Mercy: Insight is greyed in the class skill step; control: 2.176.0 offers it", r == ["insight"] and old == [], (r, old))
    await page.evaluate("() => { closeWizard(); }")
    # a character that 2.176.0 made gets the fixed grants one time, at load
    await prev.evaluate(JS_BUILD, ["Rogue", 15, "Scout"]); old = json.loads(await prev.evaluate("() => { createCharacter(); return JSON.stringify(collect()); }"))
    r = await page.evaluate(r"""(d) => { applyAll(d); const st = () => ({langs: sheetLanguages(), nat: [$("skp-nature").checked, $("ske-nature").checked], sur: [$("skp-survival").checked, $("ske-survival").checked], wis: $("savep-wis").checked, rev: collect().grantRev});
      const a = st(); $("ske-nature").checked = false; $("savep-wis").checked = false; applyAll(JSON.parse(JSON.stringify(collect()))); return [a, st(), pendingFor(charClasses).filter(p => p.kind === "fc").length]; }""", old)
    check("an old rogue (Scout 15) has no Thieves' Cant, no Scout skills and no Wisdom save", "Thieves' Cant" not in old.get("proficiencies", "") and not old.get("skp-nature") and not old.get("savep-wis") and old.get("grantRev") == 1, {k: old.get(k) for k in ("proficiencies", "skp-nature", "savep-wis", "grantRev")})
    check("loaded: the language, both skills with Expertise and the save are there, and the 4 Expertise picks are asked", r[0] == {"langs": ["Thieves' Cant"], "nat": [True, True], "sur": [True, True], "wis": True, "rev": GRANT_REV} and r[2] == 4, r)
    check("the repair runs one time: a box the player clears stays clear", r[1]["nat"] == [True, False] and r[1]["wis"] is False and r[1]["rev"] == GRANT_REV, r[1])

JS_SELECTS = r"""() => Object.fromEntries([...document.querySelectorAll("#wiz-pending select[data-id^='fc:']")].map(s => [s.dataset.id, {label: s.closest(".wiz-pend-row").querySelector(".lbl2").textContent.trim(),
  spell: s.classList.contains("cc-spell"), options: [...s.options].filter(o => o.value).map(o => o.value), groups: [...s.querySelectorAll("optgroup")].map(g => g.label)}]))"""
JS_SET = r"""(picks) => { picks.forEach(([id, v]) => { const s = document.querySelector(`#wiz-pending select[data-id="${id}"]`); s.value = v; s.dispatchEvent(new Event("change", {bubbles:true})); });
  return {cc: Object.assign({}, wizClasses[0].classChoices), counts: [...document.querySelectorAll("#wiz-spells .sp-pick-grp")].map(e => e.textContent.trim()), locked: [...document.querySelectorAll("#wiz-spells .pick-locked summary")].map(e => e.textContent.trim())}; }"""
JS_SHEET = r"""() => { const SE = spellEntriesOf(0), rows = {}; for(let l = 0; l <= 9; l++){ const n = (SE[l]||[]).filter(r => (r.name||"").trim()).map(r => r.name + (r.prep ? "*" : "")); if(n.length) rows[l] = n; }
  const lim = []; for(let i = 0; i < NLIMITED; i++){ const n = ($("lfname-"+i).value||"").trim(); if(n) lim.push(n + " " + $("lfmax-"+i).value + "/" + $("lfrec-"+i).value); }
  return {rows, n0: (SE[0]||[]).length, lim, granted: grantedSpellRows().map(r => [r.kind, r.source, r.spell, r.use]), shown: [...document.querySelectorAll("#granted-spells tr")].map(t => t.textContent.trim().slice(0, 60)),
    always: [...alwaysPreparedNames(sEl(0,"spellclass").value)], lines: $("features").value.split(/\n\n+/).filter(b => b.length < 200), gen: collect().genFcSpells || null,
    left: pendingFor(charClasses).filter(p => p.kind === "fc").map(p => p.label)}; }"""
JS_EDIT = r"""(picks) => { openWizard(); wizStep = 2; renderWizStep(); picks.forEach(([id, v]) => { const s = document.querySelector(`#wiz-pending select[data-id="${id}"]`); s.value = v; s.dispatchEvent(new Event("change", {bubbles:true})); }); createCharacter(); }"""

async def run_spells(page, get_prev, table):
    old = await get_prev(PREV_SPELL); L = spell_lists(); has = set(await page.evaluate("() => DATA.spells.map(s => s.name.toLowerCase())"))
    def want(lo, hi, cls=None, school=None):   # the 2014 spells of the baked books that a filter permits
        return sorted(e[0] for n, e in L.items() if n in has and lo <= e[1] <= hi and (cls in e[3] if cls else e[3]) and (not school or e[2] == school))
    async def fresh(p, cls, lvl, sub):
        if p is page: await p.evaluate(JS_RESET)
        await p.evaluate(JS_BUILD, [cls, lvl, sub]); return await p.evaluate(JS_SELECTS)
    # the lists: each select offers the spells that the filter of the source data permits
    lists = [("Druid", 2, "Circle of the Land", "fc:s:cantrip:0", (0, 0, "Druid")), ("Cleric", 1, "Nature Domain", "fc:s:cantrip:0", (0, 0, "Druid")), ("Cleric", 1, "Death Domain", "fc:s:cantrip:0", (0, 0, None, "Necromancy")),
             ("Cleric", 17, "Arcana Domain", "fc:s:cantrip:1", (0, 0, "Wizard")), ("Cleric", 17, "Arcana Domain", "fc:s:am7:0", (7, 7, "Wizard")), ("Cleric", 17, "Arcana Domain", "fc:s:am8:0", (8, 8, "Wizard")), ("Warlock", 17, "", "fc:c:arc6:0", (6, 6, "Warlock")),
             ("Warlock", 17, "", "fc:c:arc9:0", (9, 9, "Warlock")), ("Bard", 10, "", "fc:c:ms10:1", (0, 5)), ("Bard", 18, "", "fc:c:ms18:0", (0, 9)), ("Bard", 6, "College of Lore", "fc:s:ams:0", (0, 3))]
    bad = []; n = 0
    for cls, lvl, sub, sid, flt in lists:
        new = await fresh(page, cls, lvl, sub); was = await fresh(old, cls, lvl, sub); got = sorted(new.get(sid, {}).get("options", [])); exp = want(*flt); n += len(exp)
        if got != exp or not exp or sid in was: bad.append((cls, sub, sid, sorted(set(got) ^ set(exp))[:8], sid in was))
    check(f"each spell pick offers the spells its 2014 filter permits ({len(lists)} picks, {n} spells); control: 2.177.0 asks for none", not bad and n > 800, bad)
    new = await fresh(page, "Bard", 18, ""); g = new["fc:c:ms18:0"]["groups"]
    check("a pick with more than one spell level groups its options by level", g == ["Cantrips"] + [f"Level {i}" for i in range(1, 10)] and (await fresh(page, "Warlock", 11, ""))["fc:c:arc6:0"]["groups"] == [], g)
    check("the labels say what a pick asks for", new["fc:c:ms18:0"]["label"] == "Bard: Magical Secrets, choose a cantrip or a spell of any level (1 of 2)" and new["fc:c:ms10:0"]["label"] == "Bard: Magical Secrets, choose a cantrip or a spell of level 5 or lower (1 of 2)"
          and (await fresh(page, "Cleric", 1, "Death Domain"))["fc:s:cantrip:0"]["label"] == "Death Domain: Reaper, choose a necromancy cantrip", [v["label"] for v in new.values() if v["spell"]])
    # a Land druid: the cantrip is known at all times, has its own row, and "Edit Character" replaces it
    await fresh(page, "Druid", 2, "Circle of the Land"); r = await page.evaluate(JS_SET, [["fc:s:cantrip:0", "Guidance"]])
    await page.evaluate("() => createCharacter()"); a = await page.evaluate(JS_SHEET); await page.evaluate(JS_EDIT, [["fc:s:cantrip:0", "Druidcraft"]]); b = await page.evaluate(JS_SHEET)
    known = await page.evaluate("() => cantripCount('Druid', 2)")
    check("Land druid: the builder locks the cantrip, the sheet holds it in a row of its own, and the Features card names it", r["locked"] == ["Guidance always known"] and a["rows"] == {"0": ["Guidance"]} and a["n0"] == known + 1
          and "Bonus Cantrip: Guidance (Circle of the Land 2)." in a["lines"] and a["gen"] == ["guidance"] and a["left"] == [], (r, a))
    check("Edit Character: a changed cantrip replaces the first one", b["rows"] == {"0": ["Druidcraft"]} and b["gen"] == ["druidcraft"] and "Bonus Cantrip: Druidcraft (Circle of the Land 2)." in b["lines"] and not any("Guidance" in x for x in b["lines"]), b)
    r = await page.evaluate("() => { const d = JSON.parse(JSON.stringify(collect())); applyAll(d); return [genFcSpells, pendingFor(charClasses).filter(p => p.kind === 'fc').length, (spellEntriesOf(0)[0]||[]).map(x => x.name)]; }")
    check("a reload keeps the pick, its row and the record", r[0] == ["druidcraft"] and r[1] == 0 and r[2][0] == "Druidcraft" and len(r[2]) == known + 1, r)
    await old.evaluate(JS_BUILD, ["Druid", 2, "Circle of the Land"]); o = await old.evaluate("() => { createCharacter(); return [(spellEntriesOf(0)[0]||[]).length, pendingFor(charClasses).filter(p => p.kind === 'fc').length]; }")
    check("control: 2.177.0 gives a Land druid no row and no question for the cantrip", o == [known, 0], o)
    # Magical Secrets are part of the Spells Known number; the picks of a Lore bard are not
    kn = {lv: spells_known("Bard", lv) for lv in (6, 10, 14, 18)}
    for lv, secrets in ((10, 2), (14, 4), (18, 6)):
        await fresh(page, "Bard", lv, ""); r = await page.evaluate(JS_SET, []); await old.evaluate(JS_BUILD, ["Bard", lv, ""]); o = await old.evaluate(JS_SET, [])
        check(f"Bard {lv}: the spell list asks for {kn[lv] - secrets} of the {kn[lv]} spells known, and the class decisions for {secrets}; control: 2.177.0 asks for {kn[lv]} from the bard list",
              any(c.startswith(f"Spells known — 0/{kn[lv] - secrets} + {secrets} from Magical Secrets") for c in r["counts"]) and f"Spells known — 0/{kn[lv]}" in o["counts"], (r["counts"], o["counts"]))
    await fresh(page, "Bard", 10, ""); r = await page.evaluate(JS_SET, [["fc:c:ms10:0", "Fireball"], ["fc:c:ms10:1", "Healing Word"]]); sel = await page.evaluate(JS_SELECTS)
    await page.evaluate("() => createCharacter()"); a = await page.evaluate(JS_SHEET)
    check("Bard 10: the two picks are known spells on the sheet, and the builder locks a pick that is on the bard list", a["rows"] == {"1": ["Healing Word*"], "3": ["Fireball*"]} and "Healing Word always known" in r["locked"]
          and "Fireball always known" in r["locked"] and "Magical Secrets: Fireball, Healing Word (Bard 10)." in a["lines"], (r, a))
    check("a spell that one pick took is greyed in the other picks", "Fireball" in sel["fc:c:ms10:1"]["options"] and await page.evaluate("""() => { openWizard(); wizStep = 2; renderWizStep();
      const o = [...document.querySelector('#wiz-pending select[data-id="fc:c:ms10:1"]').options].find(x => x.value === "Fireball"); closeWizard(); return o.disabled && /already chosen/.test(o.textContent); }"""))
    await fresh(page, "Bard", 6, "College of Lore"); r = await page.evaluate(JS_SET, [["fc:s:ams:0", "Counterspell"], ["fc:s:ams:1", "Eldritch Blast"]]); await page.evaluate("() => createCharacter()"); a = await page.evaluate(JS_SHEET)
    check(f"Lore bard 6: the two picks do not lower the {kn[6]} spells known; a cantrip pick goes to the cantrip rows", f"Spells known — 0/{kn[6]}" in r["counts"] and a["rows"] == {"0": ["Eldritch Blast"], "3": ["Counterspell*"]}, (r["counts"], a["rows"]))
    await page.evaluate(JS_EDIT, [["fc:s:ams:0", "Fly"]]); b = await page.evaluate(JS_SHEET)
    check("Edit Character: a changed spell replaces the first one", b["rows"] == {"0": ["Eldritch Blast"], "3": ["Fly*"]} and sorted(b["gen"]) == ["eldritch blast", "fly"], b)
    # Arcane Mastery: prepared at all times, on the cleric list, free of the prepared number
    await fresh(page, "Cleric", 17, "Arcana Domain"); picks = [["fc:s:am6:0", "Chain Lightning"], ["fc:s:am7:0", "Teleport"], ["fc:s:am8:0", "Maze"], ["fc:s:am9:0", "Wish"], ["fc:s:cantrip:0", "Fire Bolt"], ["fc:s:cantrip:1", "Mage Hand"]]
    await page.evaluate(JS_SET, picks); await page.evaluate("() => createCharacter()"); a = await page.evaluate(JS_SHEET)
    r = await page.evaluate("""() => { const names = ["Chain Lightning", "Teleport", "Maze", "Wish"], list = (classSpellList("Cleric")||[]).map(s => s.n), t = $("spells");
      const kv = Object.assign({}, baseVals), km = Object.assign({}, manualScores);   // the prepared number needs an ability score
      ABILITIES.forEach(a => { baseVals[a[0]] = 10; manualScores[a[0]] = "10"; }); baseVals.wis = 20; manualScores.wis = "20"; compute();
      const st = () => ({listed: names.every(n => list.includes(n)), locked: names.filter(n => t.querySelector(`button.sp-free.on.locked[data-sp="${n}"]`)).length, count: $("prepcount").textContent.trim()});
      const a = st(); ABILITIES.forEach(k => { baseVals[k[0]] = kv[k[0]]; manualScores[k[0]] = km[k[0]]; }); compute(); return a; }""")
    check("Arcana cleric 17: the four spells are on the cleric sheet, prepared at all times and free of the prepared number; the two wizard cantrips have rows", {"chain lightning", "teleport", "maze", "wish"} <= set(a["always"]) and r["listed"]
          and r["locked"] == 4 and re.match(r"0 / 22 \+14 free", r["count"]) and a["rows"]["0"] == ["Fire Bolt", "Mage Hand"] and a["left"] == [], (a["always"], r, a["rows"]))
    # Mystic Arcanum: not a known spell. A granted spell with one use for each long rest
    await fresh(page, "Warlock", 13, "The Fiend"); await page.evaluate(JS_SET, [["fc:c:arc6:0", "Mass Suggestion"], ["fc:c:arc7:0", "Forcecage"]]); await page.evaluate("() => createCharacter()"); a = await page.evaluate(JS_SHEET)
    check("Warlock 13: each arcanum is a granted spell with a Limited Features row, and no known spell", a["granted"] == [["Class", "Mystic Arcanum (6th level)", "Mass Suggestion", "1/Long Rest"], ["Class", "Mystic Arcanum (7th level)", "Forcecage", "1/Long Rest"]]
          and [x for x in a["lim"] if "Arcanum" in x] == ["Mystic Arcanum (Mass Suggestion) 1/LR", "Mystic Arcanum (Forcecage) 1/LR"] and a["rows"] == {} and a["shown"][0] == "From Class Features"
          and "Mystic Arcanum (6th level): Mass Suggestion (Warlock 11)." in a["lines"] and a["gen"] == [], a)
    await page.evaluate(JS_EDIT, [["fc:c:arc6:0", "Eyebite"]]); b = await page.evaluate(JS_SHEET)
    check("Edit Character: a changed arcanum replaces the granted spell and the Limited Features row", [g[2] for g in b["granted"]] == ["Eyebite", "Forcecage"] and sorted(x for x in b["lim"] if "Arcanum" in x) == ["Mystic Arcanum (Eyebite) 1/LR", "Mystic Arcanum (Forcecage) 1/LR"], b)
    await old.evaluate(JS_BUILD, ["Warlock", 17, "The Fiend"]); d = json.loads(await old.evaluate("() => { createCharacter(); return JSON.stringify(collect()); }"))
    r = await page.evaluate("(d) => { applyAll(d); refreshLimitedFeatures(); const lim = []; for(let i = 0; i < NLIMITED; i++){ const n = $('lfname-'+i).value; if(/Arcanum/.test(n)) lim.push(n + ' ' + $('lfmax-'+i).value); } return [lim, pendingFor(charClasses).filter(p => p.kind === 'fc').map(p => p.label)]; }", d)
    check("a warlock that 2.177.0 made: one row with no number becomes four rows, and the sheet asks for the four spells", [k for k in d if k.startswith("lfname-") and d[k] == "Mystic Arcanum"] != []
          and sorted(r[0]) == [f"Mystic Arcanum ({n}th level) 1" for n in (6, 7, 8, 9)] and len(r[1]) == 4 and all("Mystic Arcanum" in x for x in r[1]), r)
    js = """() => { charClasses = []; for(let i = 0; i < NLIMITED; i++) clearLfRow(i); $("features").value = "Mystic Arcanum. You can cast your arcanum spell once without expending a spell slot. You must finish a long rest before you can do so again.";
      refreshLimitedFeatures(); const o = []; for(let i = 0; i < NLIMITED; i++){ const n = $("lfname-"+i).value; if(n) o.push(n + " " + $("lfrec-"+i).value); } $("features").value = ""; for(let i = 0; i < NLIMITED; i++) clearLfRow(i); return o; }"""
    r = await page.evaluate(js); o = await old.evaluate(js)
    check("a sheet with no built warlock keeps the row that the feature text gives (same as 2.177.0)", r == o == ["Mystic Arcanum LR"], (r, o))
    await page.evaluate("() => { closeWizard(); }")

JS_INF = r"""() => ({pend: pendingFor(wizClasses).filter(p => p.type === "Infusion").map(p => p.label), head: ((document.querySelector('#wiz-optfeats details[data-type="Infusion"] summary')||{}).textContent || "").trim(),
  btn: [...document.querySelectorAll('#wiz-optfeats details[data-type="Infusion"] .inf-pick')].map(b => [b.dataset.inf, b.disabled]), known: infusions.map(x => x.known)})"""

async def run_infusions(page, get_prev):
    old = await get_prev(PREV_SPELL); known, inf = infusion_facts(); js = "() => ({known: INFUSIONS_KNOWN, list: Object.fromEntries(ARTIFICER_INFUSIONS.map(o => [o.name, [o.lvl, !!o.attune]]))})"
    app = await page.evaluate(js); was = await old.evaluate(js)
    check("the Infusions Known number of each artificer level = the 2014 class table", len(known) == 20 and app["known"] == known, (app["known"], known))
    diff = sorted(n for n in set(inf) | set(app["list"]) if inf.get(n) != app["list"].get(n)); odiff = sorted(n for n in inf if inf[n] != was["list"].get(n))
    check(f"each infusion, its lowest level and its attunement = optionalfeatures.json ({len(inf)} infusions); control: 2.177.0 has Enhanced Arcane Focus with no attunement", len(inf) == 16 and not diff and odiff == ["Enhanced Arcane Focus"], (diff, odiff))
    async def fresh(p, lvl):
        await p.evaluate("() => { infusions = []; }"); await p.evaluate(JS_BUILD, ["Artificer", lvl, ""])
    bad = []
    for lvl in (1, 2, 5, 6, 10, 14, 20):
        await fresh(page, lvl); r = await page.evaluate(JS_INF); n = known[lvl - 1]
        want = [[name, inf[name][0] > lvl] for name in sorted(inf, key=lambda k: (inf[k][0], k))] if n else []
        if r["pend"] != ([f"Artificer: Infusions ({n} to choose)"] if n else []) or r["btn"] != want or (n and f"0/{n}" not in r["head"]): bad.append((lvl, r))
    check("the builder asks an artificer for the infusions of the level, and offers each infusion the level permits", not bad, bad)
    await fresh(old, 2); o = await old.evaluate("() => [pendingFor(wizClasses).map(p => p.label).filter(l => /Infusion/.test(l)), !!document.querySelector('#wiz-optfeats .inf-pick')]")
    check("control: 2.177.0 does not ask", o == [[], False], o)
    await fresh(page, 2)
    for _ in range(4):   # a click on a known infusion takes it back, so each click goes to the first one that is not known
        await page.evaluate("() => { document.querySelector('#wiz-optfeats details[data-type=\"Infusion\"] .inf-up:not(.chosen) > .inf-pick:not([disabled])').click(); }")
    r = await page.evaluate(JS_INF)
    check("four picks at 2nd level: the decision is made, the number shows 4/4 and each other infusion is locked", r["pend"] == [] and "4/4" in r["head"] and len(r["known"]) == 4
          and all(d for name, d in r["btn"] if name not in r["known"]) and not any(d for name, d in r["btn"] if name in r["known"]), r)
    first = r["known"][0]
    await page.evaluate("(n) => { [...document.querySelectorAll('#wiz-optfeats .inf-pick')].find(b => b.dataset.inf === n).click(); }", first); r2 = await page.evaluate(JS_INF)
    check("a second click takes the infusion back", first not in r2["known"] and r2["pend"] == ["Artificer: Infusions (1 to choose)"], r2)
    await page.evaluate("(n) => { [...document.querySelectorAll('#wiz-optfeats .inf-pick')].find(b => b.dataset.inf === n).click(); createCharacter(); }", first)
    s = await page.evaluate("() => ({card: $('inf-known').textContent, rows: document.querySelectorAll('#inf-rows tr').length, left: pendingFor(charClasses).filter(p => p.type === 'Infusion').length, saved: collect().infusions.map(x => x.known)})")
    check("the sheet holds the four infusions after the build", s["card"] == "4/4" and s["rows"] >= 4 and s["left"] == 0 and len(s["saved"]) == 4, s)
    r = await page.evaluate("() => { openWizard(); wizStep = 2; renderWizStep(); wizClasses[0].level = 6; syncBuildToSheet(); renderBuilder(); const o = (" + JS_INF + ")(); closeWizard(); return o; }")
    check("a level-up to 6th level in the builder asks for two more and unlocks the 6th-level infusions", r["pend"] == ["Artificer: Infusions (2 to choose)"] and "4/6" in r["head"]
          and all(not d for name, d in r["btn"] if inf[name][0] == 6) and all(d for name, d in r["btn"] if inf[name][0] > 6), r)
    # the card on the Features tab: hidden below artificer level 2, where the class table gives no infusions
    cardjs = """(typed) => { const shown = () => $('infusions-inner').style.display !== 'none', out = {}; infusions = []; charClasses = [];
      for (const t of typed) { $('classlevel').value = t; compute(); out[t] = [shown(), infCaps().known]; }
      $('classlevel').value = 'Artificer 1'; infusions = [Object.assign(blankInfusion(), {known: 'Enhanced Defense'})]; renderInfusions(); compute(); out.kept = shown();
      infusions = []; renderInfusions(); compute(); out.gone = shown(); return out; }"""
    typed = {"Artificer 1": [False, 0], "Artificer 2": [True, 4], "Wizard 5 / Artificer 1": [False, 0], "Wizard 5 / Artificer 2": [True, 4], "Artificer (Alchemist) 6": [True, 6], "Wizard 5": [False, None]}
    def card_bad(r): return [t for t, (vis, n) in typed.items() if r[t][0] != vis or (n is not None and r[t][1] != n)]
    r = await page.evaluate(cardjs, list(typed)); o = await old.evaluate(cardjs, list(typed))
    check("the Infusions card shows from artificer level 2 (hand-typed levels), with the limits of the artificer level", card_bad(r) == [], r)
    check("a known infusion keeps the card below level 2, and the card goes when it is removed", r["kept"] and not r["gone"], r)
    check("control: 2.177.0 shows the card at artificer level 1", o["Artificer 1"][0] and o["Wizard 5 / Artificer 1"][0], o)
    built = {}
    for lvl in (1, 2):
        await fresh(page, lvl)
        built[lvl] = await page.evaluate("() => { createCharacter(); return [$('infusions-inner').style.display !== 'none', featureBlocks().some(b => /^infus/i.test(b.title || b.name || ''))]; }")
    check("a built artificer: no card and no infusion feature in Features at 1st level, both at 2nd", built == {1: [False, False], 2: [True, True]}, built)
    await page.evaluate("() => { infusions = []; renderInfusions(); }")

# ---- proficiency picks (2.188.0) ---------------------------------------------------------------------------------------
# one class entry in a builder with no race and no background (JS_BUILD keeps the race and the background of the build before)
JS_PBUILD = r"""([cls, lvl, sub, race]) => { characterCreated = false; charClasses = []; preparedByInst = [{}]; spellEntriesByInst = [defaultSpellEntries()]; genSpells = {}; wizSpells = {};
  if(typeof optFeats !== "undefined") optFeats = []; $("features").value = ""; $("proficiencies").value = ""; $("classlevel").value = ""; genProf = []; genFeatures = []; infusions = [];
  $("toolmodal").classList.remove("open"); document.querySelectorAll('#skills input[type="checkbox"]').forEach(c => { c.checked = false; });
  openWizard(); $("wiz-race").value = race || ""; $("wiz-race").dataset.src = ""; renderRaceList(); raceHint(); $("wiz-bg").value = "";
  wizStep = 2; renderWizStep(); wizClasses.length = 0; addClassToBuild(cls); wizClasses[0].level = lvl; if(sub) wizClasses[0].sub = sub; syncBuildToSheet(); renderBuilder(); }"""
JS_PEND = r"""() => [...document.querySelectorAll("#wiz-pending .wiz-pend-row:not(.wiz-made-row) .lbl2")].map(e => e.textContent.trim())"""
JS_MADE = r"""() => [...document.querySelectorAll("#wiz-pending .wiz-made-row")].map(r => [r.querySelector(".lbl2").textContent.trim(), (r.querySelector("select")||{}).value || ""])"""
# answers one row of the Class step (made = a row of "Choices made") and returns its options, a star on each greyed one
JS_PSET = r"""([re, v, made]) => { const r = [...document.querySelectorAll("#wiz-pending .wiz-pend-row" + (made ? ".wiz-made-row" : ":not(.wiz-made-row)"))].find(x => new RegExp(re).test(x.querySelector(".lbl2").textContent));
  if(!r) return null; const s = r.querySelector("select"), o = [...s.options].filter(x => x.value).map(x => x.value + (x.disabled ? "*" : "")); s.value = v; s.dispatchEvent(new Event("change", {bubbles:true})); return o; }"""
JS_PSHEET = r"""() => ({prof: $("proficiencies").value.split("\n"), feats: $("features").value.split(/\n\n+/).filter(b => b.length < 200), left: pendingFor(charClasses).filter(p => p.kind === "fc").map(p => p.label),
  flag: getComputedStyle($("decisions-flag")).display !== "none" ? $("decisions-flag").textContent : "", modal: $("toolmodal").classList.contains("open"),
  ask: [...document.querySelectorAll("#tool-list > div")].map(d => [d.querySelector("span").textContent.trim(), [...d.querySelectorAll("option")].map(o => o.value)])})"""
JS_MONK = r"""(names) => Object.fromEntries(names.map(n => { const w = weaponByName(n); return [n, [isMonkWeapon(w), weaponAtkAbility(w)]]; }))"""
JS_SCORES = r"""() => { ABILITIES.forEach(a => { baseVals[a[0]] = 10; manualScores[a[0]] = "10"; }); baseVals.dex = 18; manualScores.dex = "18"; baseVals.str = 8; manualScores.str = "8"; compute(); }"""

def class_weapons(cls):
    """lower-case names of the weapons a 2014 class is proficient with at level 1 (single weapons, not the two categories)"""
    d = json.loads((DATA_DIR / "class" / f"class-{cls.lower()}.json").read_text(encoding="utf-8")); c = next(x for x in d["class"] if x["name"] == cls and not is_2024(x))
    return {re.sub(r"s$", "", _strip(w).lower()) for w in c["startingProficiencies"].get("weapons", []) if isinstance(w, str)}

async def run_profs(page, get_prev, table, idx):
    old = await get_prev(PREV_PROF)
    # ---- weapon rows: the weapons each pool offers
    facts = weapon_facts(); held = await page.evaluate("() => DATA.weapons.filter(w => w.cat === 'simple' || w.cat === 'martial').map(w => [w.name, w.cat, !!w.melee])")
    odd = [h for h in held if h[0].lower() not in facts or facts[h[0].lower()][:2] != (h[1], h[2])]
    check(f"each simple or martial weapon of the build is a 2014 weapon of items-base.json with the same category and the same melee or ranged type ({len(held)})", len(held) >= 37 and not odd, odd)
    pools = sorted({r["pool"] for rows in table.values() for r in rows if r.get("kind") == "weapon"})
    got = await page.evaluate("(pools) => Object.fromEntries(pools.map(p => [p, fcWeaponList({pool:p}).map(w => w.name).sort()]))", pools)
    want = {p: sorted(h[0] for h in held if POOLS[p](h[0].lower(), facts[h[0].lower()][1], facts[h[0].lower()][2])) for p in pools}
    check(f"each weapon pool offers the weapons that the property codes of the source data permit ({', '.join(f'{p} {len(want[p])}' for p in pools)})",
          pools == ["kensei", "kenseiMelee", "kenseiRanged", "oneHand"] and got == want and all(len(v) >= 6 for v in want.values()), {p: sorted(set(got[p]) ^ set(want[p])) for p in pools})
    check("control: the pools differ where the rules differ (a Greatclub is a kensei weapon and not a one-handed weapon, a Lance the reverse, the Longbow is a ranged kensei weapon, a Heavy Crossbow and a Net are not)",
          "Greatclub" in want["kenseiMelee"] and "Greatclub" not in want["oneHand"] and "Lance" in want["oneHand"] and "Lance" not in want["kenseiMelee"] and "Longbow" in want["kenseiRanged"]
          and "Heavy Crossbow" not in want["kensei"] and "Net" not in want["kensei"] and not (set(want["kenseiMelee"]) & set(want["kenseiRanged"])) and sorted(want["kenseiMelee"] + want["kenseiRanged"]) == want["kensei"], want)
    check("control: 2.187.0 has no weapon rows", await old.evaluate("() => typeof FC_WEAPON_POOLS") == "undefined")
    # ---- Kensei
    await page.evaluate(JS_PBUILD, ["Monk", 6, "Way of the Kensei", ""]); asked = await page.evaluate(JS_PEND)
    await old.evaluate(JS_PBUILD, ["Monk", 6, "Way of the Kensei", ""]); was = await old.evaluate(JS_PEND)
    check("Kensei 6: the builder asks for a melee weapon, a ranged weapon and the weapon of level 6; control: 2.187.0 asks for none",
          sum("kensei weapon" in a for a in asked) == 3 and not any("kensei weapon" in a for a in was), (asked, was))
    o1 = await page.evaluate(JS_PSET, ["melee kensei", "Longsword", False]); o2 = await page.evaluate(JS_PSET, ["ranged kensei", "Longbow", False]); o3 = await page.evaluate(JS_PSET, ["level 6", "Whip", False])
    check("Kensei: the three lists are the three pools, and the list of level 6 greys the two weapons already chosen",
          sorted(o1) == want["kenseiMelee"] and sorted(o2) == want["kenseiRanged"] and sorted(x.rstrip("*") for x in o3) == want["kensei"] and sorted(x for x in o3 if x.endswith("*")) == ["Longbow*", "Longsword*"], (o1, o2, o3))
    await page.evaluate(JS_PSET, ["supplies", "Painter's Supplies", False]); made = await page.evaluate(JS_MADE)
    await page.evaluate("() => createCharacter()"); await page.evaluate(JS_SCORES); s = await page.evaluate(JS_PSHEET)
    names = ["Longsword", "+1 Longsword", "Whip", "Longbow", "Greatsword", "Battleaxe", "Greatclub"]; ab = await page.evaluate(JS_MONK, names)
    await old.evaluate("() => createCharacter()"); await old.evaluate(JS_SCORES); ab0 = await old.evaluate(JS_MONK, names); s0 = await old.evaluate(JS_PSHEET)
    check("Kensei: the sheet has one Weapons line of the subclass and one Kensei Weapons line with the three picks, the picks show under Choices made, and nothing is left",
          "Weapons: Longsword, Longbow, Whip (Way of the Kensei)" in s["prof"] and "Kensei Weapons: Longsword, Longbow, Whip (Way of the Kensei 3)." in s["feats"] and s["left"] == []
          and [m[1] for m in made if "kensei weapon" in m[0]] == ["Longsword", "Longbow", "Whip"], (s["prof"], s["feats"][-3:], s["left"], made))
    check("Kensei: a chosen weapon is a monk weapon, so a Longsword attacks with Dexterity 18 and not Strength 8. A weapon that was not chosen stays as it was",
          ab["Longsword"] == [True, "dex"] and ab["+1 Longsword"] == [True, "dex"] and ab["Longbow"][0] is True and ab["Whip"][0] is True and ab["Greatsword"] == [False, "str"] and ab["Battleaxe"] == [False, "str"] and ab["Greatclub"] == [False, "str"], ab)
    check("control: in 2.187.0 the same monk has no Weapons line of the subclass and swings the Longsword with Strength", ab0["Longsword"] == [False, "str"] and not any("Kensei" in l and l.startswith("Weapons:") for l in s0["prof"]), (ab0, s0["prof"]))
    d = json.loads(await old.evaluate("() => JSON.stringify(collect())"))
    r = await page.evaluate("(d) => { applyAll(d); return [pendingFor(charClasses).filter(p => p.kind === 'fc').map(p => p.label), getComputedStyle($('decisions-flag')).display !== 'none' ? $('decisions-flag').textContent : '']; }", d)
    check("a Kensei that 2.187.0 made opens with the three weapon picks in the banner", sum("kensei weapon" in a for a in r[0]) == 3 and "decisions to make" in r[1], r)
    await page.evaluate(JS_PBUILD, ["Monk", 3, "Way of the Kensei", ""]); await page.evaluate(JS_PSET, ["melee kensei", "Club", False]); await page.evaluate(JS_PSET, ["ranged kensei", "Dart", False])
    await page.evaluate("() => createCharacter()"); ab = await page.evaluate(JS_MONK, ["Club", "Greatclub", "Dart", "Darts", "Sling"])
    check("Kensei with a Club and a Dart: the Dart is a monk weapon now (also a row with the name Darts), a Greatclub and a Sling are not", ab["Dart"][0] is True and ab["Darts"][0] is True and ab["Greatclub"][0] is False and ab["Sling"][0] is False and ab["Club"][0] is True, ab)
    # ---- Bladesinging
    await page.evaluate(JS_PBUILD, ["Wizard", 2, "Bladesinging", ""]); asked = await page.evaluate(JS_PEND); await old.evaluate(JS_PBUILD, ["Wizard", 2, "Bladesinging", ""]); was = await old.evaluate(JS_PEND)
    o = await page.evaluate(JS_PSET, ["one-handed", "Rapier", False]); has = sorted(n + "*" for n in want["oneHand"] if n.lower() in class_weapons("Wizard"))
    await page.evaluate("() => createCharacter()"); s = await page.evaluate(JS_PSHEET)
    check("Bladesinging 2: the builder asks for a one-handed melee weapon (control: 2.187.0 does not), offers the pool, and greys the weapons that the wizard class gives in the source data (Dagger, Quarterstaff)",
          sum("one-handed melee weapon" in a for a in asked) == 1 and not any("weapon" in a for a in was) and sorted(x.rstrip("*") for x in o) == want["oneHand"] and sorted(x for x in o if x.endswith("*")) == has == ["Dagger*", "Quarterstaff*"], (asked, was, o, has))
    check("Bladesinging: the sheet has the weapon on a Weapons line of the subclass and on a Features line, and nothing is left",
          "Weapons: Rapier (Bladesinging)" in s["prof"] and "Training in War and Song (Bladesinging): Rapier (Bladesinging 2)." in s["feats"] and s["left"] == [], (s["prof"], s["feats"], s["left"]))
    await old.evaluate("() => createCharacter()"); d = json.loads(await old.evaluate("() => JSON.stringify(collect())"))
    r = await page.evaluate("(d) => { applyAll(d); return [pendingFor(charClasses).filter(p => p.kind === 'fc').map(p => p.label), getComputedStyle($('decisions-flag')).display !== 'none' ? $('decisions-flag').textContent : '']; }", d)
    check("a Bladesinger that 2.187.0 made opens with the weapon pick in the banner", sum("one-handed melee weapon" in a for a in r[0]) == 1 and "to make" in r[1], r)
    # ---- the other tool of an artificer specialist
    alts = {k.partition("|")[2]: r for k, rows in table.items() for r in rows if r.get("alt")}
    check("the table holds the other tool for the four artificer specialists of the 2014 class", sorted(alts) == ["Alchemist", "Armorer", "Artillerist", "Battle Smith"], sorted(alts))
    bad = []
    for sub, r in alts.items():
        other = next(t for t in ("Smith's Tools", "Alchemist's Supplies") if t != r["alt"]); row = f"{sub}: {r['f']}, choose another type of artisan's tools"
        await page.evaluate(JS_PBUILD, ["Artificer", 3, sub, ""]); p0 = await page.evaluate(JS_PEND)
        await page.evaluate(JS_PSET, ["Artificer: choose Artisan's tools", other, False]); p1 = await page.evaluate(JS_PEND)          # another tool: no row
        await page.evaluate(JS_PSET, ["Artificer: Artisan's tools", r["alt"], True]); p2 = await page.evaluate(JS_PEND)                # the tool of the specialist, set under "Choices made": the row is there
        o = await page.evaluate(JS_PSET, ["another type of artisan's tools", "Mason's Tools", False]) or []
        await page.evaluate("() => createCharacter()"); s = await page.evaluate(JS_PSHEET)
        ok = (row not in p0 and row not in p1 and row in p2 and r["alt"] + "*" in o and "Tinker's Tools*" in o and "Mason's Tools" in o
              and f"Tools: Mason's Tools ({sub})" in s["prof"] and f"Tools: {r['alt']} ({sub})" in s["prof"] and f"{r['f']}: Mason's Tools ({sub} 3)." in s["feats"] and not any("another type" in a for a in s["left"]))
        await old.evaluate(JS_PBUILD, ["Artificer", 3, sub, ""]); await old.evaluate(JS_PSET, ["Artificer: choose Artisan's tools", r["alt"], False]); w = await old.evaluate(JS_PEND); wm = await old.evaluate(JS_MADE)
        if not ok or any("another type" in a for a in w) or any("Artisan's tools" in m[0] for m in wm): bad.append((sub, p0, p1, p2, o[:4], s["prof"], s["left"], w, wm))
    check("each specialist: no question with another tool, the question when the artificer has the specialist's tool (changed under Choices made), that tool and the tool of the class greyed, the pick on a Tools line and a Features line. "
          "Control: 2.187.0 asks nothing and does not show the tool pick of the class again", not bad, bad[:1])
    await page.evaluate(JS_PBUILD, ["Artificer", 3, "Armorer", ""]); await page.evaluate(JS_PSET, ["Artificer: choose Artisan's tools", "Smith's Tools", False]); await page.evaluate("() => createCharacter()"); s = await page.evaluate(JS_PSHEET)
    check("the question that the builder did not get an answer for is in the banner of the sheet", any("another type of artisan's tools" in a for a in s["left"]) and "another type of artisan's tools" in s["flag"], (s["left"], s["flag"]))
    r = await page.evaluate(r"""() => { const p = $("proficiencies"); p.value = p.value.split("\n").map(l => l.replace(", Smith's Tools (Artificer)", " (Artificer)")).join("\n"); return pendingFor(charClasses).filter(q => q.kind === "fc").map(q => q.label); }""")
    check("the banner reads the sheet: with no Smith's Tools on a line of another source, the question is gone", not any("another type" in a for a in r), r)
    await page.evaluate(JS_PBUILD, ["Artificer", 3, "Battle Smith", ""]); await page.evaluate(JS_PSET, ["Artificer: choose Artisan's tools", "Cobbler's Tools", False])
    r = await page.evaluate(r"""() => { $("wiz-bg").value = "Guild Artisan"; wizStep = 5; renderWizStep(); const s = document.querySelector("#wiz-bg-own .bg-tool"), a = pendingFor(wizClasses).filter(p => p.kind === "fc").length;
      setPick(s, "Smith's Tools"); s.dispatchEvent(new Event("change", {bubbles:true})); const b = pendingFor(wizClasses).filter(p => p.kind === "fc").map(p => p.label); createCharacter();
      return [a, b, pendingFor(charClasses).filter(p => p.kind === "fc").map(p => p.label), $("proficiencies").value.split("\n").filter(l => /^Tools/.test(l))]; }""")
    check("a background that gives the specialist's tool counts too: the question comes when the Guild Artisan takes Smith's Tools, and the banner keeps it after the build",
          r[0] == 0 and len(r[1]) == 1 and "another type" in r[1][0] and r[1] == r[2] and "Tools: Smith's Tools (Guild Artisan)" in r[3], r)
    r = await page.evaluate(r"""() => { openWizard(); wizStep = 2; renderWizStep(); const s = [...document.querySelectorAll("#wiz-pending .wiz-pend-row:not(.wiz-made-row) select")].find(x => /fc:s:alt/.test(x.dataset.key || ""));
      s.value = "Weaver's Tools"; s.dispatchEvent(new Event("change", {bubbles:true})); createCharacter(); openWizard(); wizStep = 2; renderWizStep();
      const made = [...document.querySelectorAll("#wiz-pending .wiz-made-row select")].filter(x => /fc:s:alt/.test(x.dataset.key || "")).map(x => x.value); createCharacter();
      return [made, $("proficiencies").value.split("\n").filter(l => /\(Battle Smith\)$/.test(l) && /^Tools/.test(l)), pendingFor(charClasses).filter(p => p.kind === "fc").length]; }""")
    check("Edit Character: the answer shows under Choices made, and a second save keeps one line for each tool of the specialist", r == [["Weaver's Tools"], ["Tools: Smith's Tools (Battle Smith)", "Tools: Weaver's Tools (Battle Smith)"], 0], r)
    # ---- a race with a tool of the player's choice
    src = json.loads((DATA_DIR / "races.json").read_text(encoding="utf-8"))
    any_src = sorted({x["name"] for x in src["race"] if not is_2024(x) and any(isinstance(b, dict) and b.get("any") for b in x.get("toolProficiencies", []))})
    races = await page.evaluate(r"""() => DATA.races.filter(r => ((r.prof||{}).tools||[]).some(t => /^\d+ (tools? )?of your choice$/i.test(t))).map(r => r.name)""")
    tools = await page.evaluate("() => DATA.tools.concat(TOOL_VEHICLES)"); held = set(await page.evaluate("() => DATA.races.map(r => r.name)")); need = [n for n in any_src if n in held]
    check(f"races.json gives {len(any_src)} 2014 races a tool of the player's choice ({', '.join(any_src)}). The build holds {len(need)} of them, each with that grant ({len(races)} races of the build have it)",
          len(need) >= 3 and set(need) <= set(races), (any_src, need, races))
    bad = []
    for race in races:
        await page.evaluate(JS_PBUILD, ["Fighter", 1, "", race]); await page.evaluate("() => createCharacter()"); s = await page.evaluate(JS_PSHEET)
        line0 = [l for l in s["prof"] if l.startswith("Tools:")]
        r = await page.evaluate("() => { const s = document.querySelector('#tool-list .tool-pick'); if(!s) return null; s.value = \"Navigator's Tools\"; applyToolChoices(); return $('proficiencies').value.split('\\n').filter(l => /^Tools:/.test(l)); }")
        if not (s["modal"] and len(s["ask"]) == 1 and s["ask"][0][0] == "Any tool" and sorted(s["ask"][0][1]) == sorted(tools) and r == [f"Tools: Navigator's Tools ({race})"] and len(line0) == 1 and "of your choice" in line0[0]): bad.append((race, s["modal"], s["ask"][:1], line0, r))
    check("each of them: the dialog after the build asks for \"Any tool\", offers each tool of the data and the two kinds of vehicle one time, and the pick replaces the words on the Tools line", not bad, bad[:2])
    await old.evaluate(JS_PBUILD, ["Fighter", 1, "", "Warforged"]); await old.evaluate("() => createCharacter()"); s0 = await old.evaluate(JS_PSHEET)
    check("control: 2.187.0 opens no dialog for a warforged and leaves \"1 of your choice\" on the Tools line", s0["modal"] is False and "Tools: 1 of your choice (Warforged)" in s0["prof"], (s0["modal"], s0["prof"]))
    d = json.loads(await old.evaluate("() => JSON.stringify(collect())"))
    r = await page.evaluate("(d) => { $('toolmodal').classList.remove('open'); applyAll(d); resolveToolChoices(); return [$('toolmodal').classList.contains('open'), document.querySelectorAll('#tool-list .tool-pick').length]; }", d)
    check("the warforged of 2.187.0 gets the question when the tool dialog runs in this build", r == [True, 1], r)
    r = await page.evaluate(r"""() => { $("toolmodal").classList.remove("open"); const n = t => scanToolPicks(t).map(m => [t.slice(m.start, m.end), m.count, !!m.any, m.kinds.length]);
      return [n("Languages: Common, 1 of your choice\nSkills: choose 1\nTools: Thieves' Tools (Rogue)"), n("Tools: Thieves' Tools, 2 of your choice (X)"), n("1 tool of your choice"), n("1 artisan's tools of your choice"), n("Languages: 1 of your choice")]; }""")
    check("the words count on a Tools line and in a single tool grant, not on a Languages line, and a grant of one kind of tool stays a pick of that kind",
          r == [[], [["2 of your choice", 2, True, 3]], [["1 tool of your choice", 1, True, 3]], [["1 artisan's tools of your choice", 1, False, 1]], []], r)
    check("no page error in 2.187.0", old.errs == [], old.errs)

async def main(which):
    html = (ROOT / "index.html").read_text(encoding="utf-8"); table = js_json(html, "FEATURE_PICKS"); idx = features()
    if "table" in which:
        bad = {f"{k} / {r['f']} {r['l']}": p for k, rows in table.items() for r in rows for p in [row_problems(k, r, idx, html)] if p}
        n = sum(len(v) for v in table.values())
        check(f"each row of FEATURE_PICKS agrees with the 2014 feature it names ({n} rows)", n >= 50 and not bad, bad)
        check("each pick row has an id, and each give row has none", all(("id" in r) == ("kind" in r) for rows in table.values() for r in rows))
        dup = [k for k, rows in table.items() if len({r["id"] for r in rows if "id" in r}) != sum(1 for r in rows if "id" in r)]
        check("no two rows of a class or subclass share an id", dup == [], dup)
        broken = copy.deepcopy(table); broken["Cleric|Nature Domain"][0]["from"][0] = "Arcana"; broken["Rogue"][3]["l"] = 14
        check("control: a wrong skill and a wrong level fail the row check", row_problems("Cleric|Nature Domain", broken["Cleric|Nature Domain"][0], idx, html) != [] and row_problems("Rogue", broken["Rogue"][3], idx, html) != [])
        wrong = [dict(table["Druid|Circle of the Land"][0], cls="Wizard"), dict(table["Bard"][-1], count=False), dict(table["Warlock"][0], sl=[7, 7]), dict(table["Bard|College of Lore"][-1], arcanum=True)]
        keys = ["Druid|Circle of the Land", "Bard", "Warlock", "Bard|College of Lore"]
        check("control: a spell row with a wrong list, count flag, level or arcanum flag fails the row check", all(row_problems(k, r, idx, html) for k, r in zip(keys, wrong, strict=True)), [row_problems(k, r, idx, html) for k, r in zip(keys, wrong, strict=True)])
    async with async_playwright() as pw:
        b = await pw.chromium.launch(); page = await boot(b, ROOT / "index.html"); prev = {}
        async def get_prev(rev=PREV):
            if rev not in prev:
                p = OUT / f"features-{rev}.html"
                p.write_bytes(subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:index.html"], check=True, capture_output=True).stdout)   # noqa: ASYNC221 (one git read before the page work)
                prev[rev] = await boot(b, p)
            return prev[rev]
        baked = await page.evaluate("() => Object.fromEntries(DATA.classes.map(c => [c.name, (c.subclasses||[]).map(s => s.name)]))")
        if "table" in which:
            r = await page.evaluate(r"""() => { const bad = [];
              Object.keys(FEATURE_PICKS).forEach(k => { const [c, s] = k.split("|"), cls = findBy(DATA.classes, c);
                if(!cls || (s && !(cls.subclasses||[]).some(x => x.name === s))) bad.push(k);
                FEATURE_PICKS[k].forEach(r => { const g = r.give || {};
                  (g.skill||[]).concat(g.expert||[], (r.kind === "skill" && Array.isArray(r.from)) ? r.from : []).forEach(n => { if(!SKILL_KEY[n.toLowerCase()]) bad.push(k + ": skill " + n); });
                  (g.lang||[]).concat(r.first ? [r.first] : []).forEach(n => { if(!DATA.languages.includes(n)) bad.push(k + ": language " + n); });
                  if(r.kind === "save") r.from.forEach(n => { if(!ABILITIES.some(a => a[1] === n)) bad.push(k + ": save " + n); });
                  if(r.kind === "tool" && Array.isArray(r.from)) r.from.forEach(n => { if(!DATA.tools.includes(n)) bad.push(k + ": tool " + n); });
                  if(r.opt && !((cls.subclasses.find(x => x.name === s)||{}).featChoices||[]).some(g => g.options.includes(r.opt))) bad.push(k + ": option " + r.opt); }); });
              return {bad, gaming: FC_LISTS["@gaming"]().map(n => n.toLowerCase()).sort()}; }""")
            check("each class, subclass, skill, language, tool and option of the table exists in the baked data", r["bad"] == [], r["bad"])
            want, odd = spell_choices(); want = {k: v for k, v in want.items() if k.partition("|")[0] in baked and (not k.partition("|")[2] or k.partition("|")[2] in baked[k.partition("|")[0]])}
            have = table_spell_rows(table)
            check(f"the spell rows of the table = the spell choices of the 2014 class files ({len(want)} classes and subclasses)", len(want) >= 6 and have == want and not odd, {"table only": {k: v for k, v in have.items() if want.get(k) != v}, "data only": {k: v for k, v in want.items() if have.get(k) != v}, "blocks differ": odd})
            r2 = await page.evaluate(r"""() => { const bad = [], schools = new Set(DATA.spells.map(s => s.school));
              Object.keys(FEATURE_PICKS).forEach(k => FEATURE_PICKS[k].forEach(r => { if(r.kind !== "spell") return;
                if(r.cls && !(DATA.classSpells[r.cls]||[]).length) bad.push(k + ": list " + r.cls); if(r.school && !schools.has(r.school)) bad.push(k + ": school " + r.school);
                if(!fcSpellList(r).length) bad.push(k + ": no spell for " + r.id); })); return bad; }""")
            check("each class list and school of a spell row exists in the baked data, and each row offers a spell", r2 == [], r2)
            L = spell_lists(); lists = await page.evaluate("() => DATA.classSpells"); has = set(await page.evaluate("() => DATA.spells.map(s => s.name.toLowerCase())"))
            src = {c: sorted((e[0], e[1]) for n, e in L.items() if n in has and c in e[3]) for c in lists}; got = {c: sorted((x["n"], x["l"]) for x in v) for c, v in lists.items()}
            diff = {c: sorted(set(got[c]) ^ set(src[c]))[:8] for c in lists if got[c] != src[c]}
            check(f"each baked class spell list = the 2014 list of the source data, for the spells the sheet holds ({sum(len(v) for v in got.values())} entries)", sum(len(v) for v in got.values()) > 1300 and not diff, diff)
            gs = gaming_sets(); check("the gaming sets the app offers = the 2014 items of type GS that the sheet holds", bool(r["gaming"]) and set(r["gaming"]) <= gs, (r["gaming"], sorted(gs)))
        if "coverage" in which:
            found = scan(idx, baked); held = {f"{k.partition('|')[0]}|{k.partition('|')[2]}|{r['l']}|{r['f']}" for k, rows in table.items() for r in rows}
            miss = {k: v for k, v in found.items() if k not in held and k not in NOT_IN_TABLE}
            check(f"each 2014 feature that gives a language, a skill, a saving throw, Expertise or a tool choice is in the table or has a reason ({len(found)} found, {len(held & set(found))} in the table)", len(found) >= 50 and not miss, miss)
            stale = sorted(k for k in NOT_IN_TABLE if k not in found)
            check("each reason names a feature the scan finds", stale == [], stale)
            seen = {f"{k.partition('|')[0]}|{k.partition('|')[2]}|{r['l']}|{r['f']}" for k, rows in table.items() for r in rows if r.get("give") or r.get("kind") in ("lang", "skill", "expert", "save", "tool")}
            lost = sorted(k for k in seen if k not in found)
            check("the scan finds each feature of the table (it can see what the table holds)", lost == [], lost)
            wfound = {f"{c}|{s}|{l}|{n}" for (c, s, l, n), texts in idx.items() if c in baked and (not s or s in baked[c]) and any(WEAPON_SCAN.search(t) for t in texts)}
            wheld = {f"{k.partition('|')[0]}|{k.partition('|')[2]}|{r.get('fl', r['l'])}|{r['f']}" for k, rows in table.items() for r in rows if r.get("kind") == "weapon"}
            check(f"the 2014 features that let the player choose a type of weapon are the features with a weapon row ({len(wfound)})", len(wfound) == 2 and wfound == wheld, (sorted(wfound), sorted(wheld)))
        if "sweep" in which: await run_sweep(page, table)
        if "cases" in which: await run_cases(page, get_prev, table)
        if "spells" in which: await run_spells(page, get_prev, table)
        if "infusions" in which: await run_infusions(page, get_prev)
        if "profs" in which: await run_profs(page, get_prev, table, idx)
        check("no page error in the new build", page.errs == [], page.errs)
        await b.close()
    print("\n" + ("ALL PASS" if not fails else f"{len(fails)} FAILED: " + "; ".join(fails)))
    return 1 if fails else 0

if __name__ == "__main__":
    ALL = ["table", "coverage", "sweep", "cases", "spells", "infusions", "profs"]
    sys.exit(asyncio.run(main([a for a in sys.argv[1:] if a in ALL] or ALL)))
