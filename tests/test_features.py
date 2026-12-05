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
Usage: python3 tests/test_features.py [table] [coverage] [sweep] [cases]"""
import asyncio
import copy
import glob
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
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

WORDS = {2: "two", 3: "three", 5: "five"}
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
    texts = idx.get((cls, sub, r["l"], r["f"]))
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
        if kind == "note" and r.get("p", "").lower() not in t: p.append("the text does not name " + r.get("p", ""))
        for k in ("on", "off"):
            if r.get(k) and f'id:"{r[k]}"' not in html: p.append(f"no optional class feature {r[k]} in the app")
        return p
    return min((one(t) for t in texts), key=len)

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
_R("scanFeatureProf gives the fixed tool; a character who already has it adds the other tool by hand",
   "Artificer|Alchemist|3|Tool Proficiency", "Artificer|Armorer|3|Tools of the Trade", "Artificer|Artillerist|3|Tool Proficiency", "Artificer|Battle Smith|3|Tool Proficiency")

def scan(idx, baked):
    """{feature key: first sentence found} for the features of the baked classes and subclasses"""
    found = {}
    for (cls, sub, lvl, name), texts in idx.items():
        if cls not in baked or (sub and sub not in baked[cls]): continue
        for t in texts:
            m = SCAN.search(t)
            if m: found.setdefault(f"{cls}|{sub}|{lvl}|{name}", t[max(0, t.rfind(".", 0, m.start()) + 1): t.find(".", m.end()) + 1].strip()[:200])
    return found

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
  cbs.filter(c => !c.disabled).slice(0, max).forEach(c => { c.checked = true; }); updateWizSkillLimit(); const classSkills = cbs.filter(c => c.checked).map(c => c.value);
  $("wiz-bg").value = "Acolyte";   // two more skills (Insight, Religion), so that a build has a proficiency for each Expertise pick
  wizStep = 2; renderWizStep();
  const asked = pendingFor(wizClasses).filter(p => p.kind === "fc").map(p => p.label);
  for(let guard = 0; guard < 40; guard++){
    const s = document.querySelector('#wiz-pending .wiz-pend-row:not(.wiz-made-row) select[data-id^="fc:"], #wiz-pending .wiz-pend-row:not(.wiz-made-row) select[data-key^="tool:fc:"]'); if(!s) break;
    const o = [...s.options].find(x => x.value && !x.disabled); if(!o) break;
    s.value = o.value; s.dispatchEvent(new Event("change", {bubbles:true}));
  }
  const picks = Object.assign({}, w.classChoices), made = [...document.querySelectorAll("#wiz-pending .wiz-made-row select[data-val]")].map(s => [s.dataset.id || s.dataset.key, s.value]);
  createCharacter();
  return {asked, picks, made, classSkills, rows: fcRows(charClasses[0]).map(r => Object.assign({}, r, {keys: [...Array(r.n||1)].map((_, k) => fcKey(r, k))})),
    langs: sheetLanguages(), prof: $("proficiencies").value.split("\n"), feats: $("features").value.split(/\n\n+/).filter(b => b.length < 200),
    skp: SKILLS.filter(s => $("skp-"+s[0]).checked).map(s => s[1]), ske: SKILLS.filter(s => $("ske-"+s[0]).checked).map(s => s[1]),
    saves: ABILITIES.filter(a => $("savep-"+a[0]).checked).map(a => a[1]), left: pendingFor(charClasses).filter(p => p.kind === "fc").map(p => p.label), status: ($("status")||{}).textContent || ""};
}"""
JS_RESET = r"""() => { document.querySelectorAll('#saves input[type="checkbox"], #skills input[type="checkbox"]').forEach(c => { c.checked = false; }); $("wiz-skills").innerHTML = ""; wizDraft = {}; $("background").value = ""; }"""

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
    named = [v for v in picks if v != r.get("none")]   # "no other skill" leaves no line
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
            tce = {k: state for k in rules}; live = [r for r in mine if r["l"] <= lvl and not ((r.get("on") and not state) or (r.get("off") and state))]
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
    mine = [l for l in new["prof"] if "Kensei" in l]
    check("Kensei: one of calligrapher's or painter's supplies; control: 2.176.0 gives both", mine == ["Tools: Calligrapher's Supplies (Way of the Kensei)"] and len(old) == 1 and "Painter" in old[0] and "Calligrapher" in old[0], (mine, old))
    diff = await page.evaluate("() => { const o = {}; DATA.classes.forEach(c => (c.subclasses||[]).forEach(s => (s.features||[]).forEach(f => { o[c.name + '|' + s.name + '|' + f.name] = JSON.stringify(scanFeatureProf(f.text)); }))); return o; }")
    was = await prev.evaluate("() => { const o = {}; DATA.classes.forEach(c => (c.subclasses||[]).forEach(s => (s.features||[]).forEach(f => { o[c.name + '|' + s.name + '|' + f.name] = JSON.stringify(scanFeatureProf(f.text)); }))); return o; }")
    changed = sorted(k for k in diff if diff[k] != was.get(k))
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
    check("loaded: the language, both skills with Expertise and the save are there, and the 4 Expertise picks are asked", r[0] == {"langs": ["Thieves' Cant"], "nat": [True, True], "sur": [True, True], "wis": True, "rev": 2} and r[2] == 4, r)
    check("the repair runs one time: a box the player clears stays clear", r[1]["nat"] == [True, False] and r[1]["wis"] is False and r[1]["rev"] == 2, r[1])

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
    async with async_playwright() as pw:
        b = await pw.chromium.launch(); page = await boot(b, ROOT / "index.html"); prev = []
        async def get_prev():
            if not prev:
                p = OUT / "features-prev.html"
                p.write_bytes(subprocess.run(["git", "-C", str(ROOT), "show", f"{PREV}:index.html"], check=True, capture_output=True).stdout)   # noqa: ASYNC221 (one git read before the page work)
                prev.append(await boot(b, p))
            return prev[0]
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
            gs = gaming_sets(); check("the gaming sets the app offers = the 2014 items of type GS that the sheet holds", bool(r["gaming"]) and set(r["gaming"]) <= gs, (r["gaming"], sorted(gs)))
        if "coverage" in which:
            baked = await page.evaluate("() => Object.fromEntries(DATA.classes.map(c => [c.name, (c.subclasses||[]).map(s => s.name)]))")
            found = scan(idx, baked); held = {f"{k.partition('|')[0]}|{k.partition('|')[2]}|{r['l']}|{r['f']}" for k, rows in table.items() for r in rows}
            miss = {k: v for k, v in found.items() if k not in held and k not in NOT_IN_TABLE}
            check(f"each 2014 feature that gives a language, a skill, a saving throw, Expertise or a tool choice is in the table or has a reason ({len(found)} found, {len(held & set(found))} in the table)", len(found) >= 50 and not miss, miss)
            stale = sorted(k for k in NOT_IN_TABLE if k not in found)
            check("each reason names a feature the scan finds", stale == [], stale)
            seen = {f"{k.partition('|')[0]}|{k.partition('|')[2]}|{r['l']}|{r['f']}" for k, rows in table.items() for r in rows if r.get("give") or r.get("kind") in ("lang", "skill", "expert", "save", "tool")}
            lost = sorted(k for k in seen if k not in found)
            check("the scan finds each feature of the table (it can see what the table holds)", lost == [], lost)
        if "sweep" in which: await run_sweep(page, table)
        if "cases" in which: await run_cases(page, get_prev, table)
        check("no page error in the new build", page.errs == [], page.errs)
        await b.close()
    print("\n" + ("ALL PASS" if not fails else f"{len(fails)} FAILED: " + "; ".join(fails)))
    return 1 if fails else 0

if __name__ == "__main__":
    ALL = ["table", "coverage", "sweep", "cases"]
    sys.exit(asyncio.run(main([a for a in sys.argv[1:] if a in ALL] or ALL)))
