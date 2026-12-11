"""Item bonuses and level-scaled feature labels (2.196.0).
  table    ITEM_BONUSES in index.html is the table that this file derives from the 2014 items of 5etools, and the
           spell attack / save DC list of the build names each 2014 item that has such a bonus
  apply    in the page: an item gives nothing while it is only carried, nothing while it is equipped and not attuned,
           and its bonus when it is equipped and attuned (saving throws, ability checks, proficiency bonus, ability
           scores, spell save DC). The hint names an item that is not active, and its button makes the item active.
           The last release (PREV) must fail the saving throw check.
  scale    the label of a level-scaled feature against the 5etools class tables (Sneak Attack, Martial Arts,
           Unarmored Movement, Rage Damage) and the feature text (Arcane Recovery and the rest), on the feature card
           and on the Limited Features row. A row keeps its Used count when the label changes.
`python3 tests/test_items.py emit` prints the table to paste between /*@GEN*/ and /*@END*/.
Needs the 5etools data (~/My Drive/5etools/data or FIVETOOLS_DATA), `pip install playwright`, `playwright install chromium`.
Usage: python3 tests/test_items.py [table] [apply] [scale] | emit"""
import asyncio
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
URL = (ROOT / "index.html").as_uri()
DATA = Path(os.environ.get("FIVETOOLS_DATA", Path.home() / "My Drive/5etools/data"))
PREV = "e717ba4"   # 2.195.0, the last build with no item bonus to a saving throw
RULESET_2024 = {"XPHB", "XDMG", "XMM", "XSCREEN", "XSAC", "ABH", "FRAIF", "FRHOF", "NF", "LFL", "EFA"}
ABILS = ("str", "dex", "con", "int", "wis", "cha")
# A bonus that 5etools tags and that is not a constant effect of the worn item (checked against each item's text):
# a card of the Deck of Wonder, the Rod of Alertness planted in the ground, saving throws against magic only.
SV_SKIP = {"Deck of Wonder", "Rod of Alertness", "Leather Golem Armor"}
# The text gives the bonus to ability checks and 5etools tags only the saving throws.
CK_EXTRA = {"Harkon's Bite": 1}
fails = []

def check(label, cond, extra: object = ""):
    print(("PASS " if cond else "FAIL ") + label + ((" :: " + str(extra)) if extra and not cond else ""))
    if not cond:
        fails.append(label)

def load(rel):
    return json.loads((DATA / rel).read_text(encoding="utf-8"))

def published():
    pub = {b["id"].upper(): b.get("published", "") for b in load("books.json")["book"]}
    pub.update({b["id"].upper(): b.get("published", "") for b in load("adventures.json")["adventure"]})
    return pub

def items_2014():
    pub = published()
    def is24(it):
        src = it.get("source", "").upper()
        return it.get("edition") == "one" or src in RULESET_2024 or pub.get(src, "") >= "2024-09-01"
    return [it for it in load("items.json")["item"] if not is24(it)]

def num(v):
    return int(str(v).replace("+", "").strip())

def expected_bonuses():
    """name (lowercase) -> {sv, ck, pb, st:{ability: score}, ad:{ability: [amount, cap]}}. Only a constant effect of an
    item that the character wears or holds: no potion, no book that is read one time, no choice of ability."""
    out = {}
    for it in items_2014():
        name, e = it["name"], {}
        if it.get("bonusSavingThrow") and name not in SV_SKIP:
            e["sv"] = num(it["bonusSavingThrow"])
        if it.get("bonusAbilityCheck"):
            e["ck"] = num(it["bonusAbilityCheck"])
        if name in CK_EXTRA:
            e["ck"] = CK_EXTRA[name]
        if it.get("bonusProficiencyBonus"):
            e["pb"] = num(it["bonusProficiencyBonus"])
        ab = it.get("ability") or {}
        if isinstance(ab.get("static"), dict) and it.get("type") != "P":
            e["st"] = {k: v for k, v in ab["static"].items() if k in ABILS}
        add = {k: v for k, v in ab.items() if k in ABILS and isinstance(v, int)}
        text = json.dumps(it.get("entries", ""))
        if add and it.get("reqAttune") and re.search(r"increases by \d+, to a maximum of 20", text):
            e["ad"] = {k: [v, 20] for k, v in add.items()}
        elif add and name == "Orb of the Veil":   # "increases by 2, as does your maximum for that score"
            e["ad"] = {k: [v, 0] for k, v in add.items()}
        if e:
            out[name.lower()] = e
    return dict(sorted(out.items()))

def expected_spell_items():
    return {it["name"]: (num(it.get("bonusSpellAttack") or 0), num(it.get("bonusSpellSaveDc") or 0))
            for it in items_2014() if it.get("bonusSpellAttack") or it.get("bonusSpellSaveDc")}

def page_table(name):
    s = (ROOT / "index.html").read_text(encoding="utf-8")
    m = re.search(r"const " + name + r" = /\*@GEN\*/(.*?)/\*@END\*/;", s)
    assert m, name + " is not in index.html"
    return json.loads(m.group(1))

def blob():
    s = (ROOT / "index.html").read_text(encoding="utf-8")
    m = re.search(r'<script id="source-data" type="application/json">(.*?)</script>', s, re.S)
    assert m
    return json.loads(m.group(1))

def prev_file():
    out = Path(tempfile.gettempdir()) / f"sheet-{PREV}.html"
    if not out.exists():
        out.write_bytes(subprocess.run(["git", "show", f"{PREV}:index.html"], cwd=ROOT, capture_output=True, check=True).stdout)
    return out.as_uri()

def table():
    want, got = expected_bonuses(), page_table("ITEM_BONUSES")
    check(f"ITEM_BONUSES is the table from the 5etools items ({len(want)} items)", got == want,
          {"missing": sorted(set(want) - set(got)), "extra": sorted(set(got) - set(want)), "differ": [k for k in want if k in got and got[k] != want[k]]})
    for must in ("ring of protection", "cloak of protection", "stone of good luck", "ioun stone, mastery", "gauntlets of ogre power", "belt of dwarvenkind"):
        check(f"the table has {must}", must in want)
    check("no potion in the table", not any(k.startswith("potion") for k in want))
    exp, have = expected_spell_items(), {x["n"]: (x.get("atk", 0), x.get("dc", 0)) for x in blob()["spellBonusItems"]}
    check(f"each 2014 item with a spell attack or save DC bonus is in the build ({len(exp)})", all(have.get(k) == v for k, v in exp.items()),
          [k for k, v in exp.items() if have.get(k) != v])

SETUP = """() => { document.getElementById('classlevel').value = %s;
  genMode = 'manual'; ['str','dex','con','int','wis','cha'].forEach((k, i) => { manualScores[k] = [10,14,14,16,12,8][i]; });
  compute(); return ['str','dex','con','int','wis','cha'].map(k => finalScore(k)); }"""
SNAP = """() => ({ pb: document.getElementById('pb').textContent, saves: ['str','dex','con','int','wis','cha'].map(k => document.getElementById('savetot-' + k).textContent),
  ath: document.getElementById('sktot-athletics').textContent, init: document.getElementById('init').textContent,
  passive: document.getElementById('passive').textContent, scores: ['str','dex','con','int','wis','cha'].map(k => finalScore(k)),
  dc: document.getElementById('spelldc').textContent, atk: document.getElementById('spellatk').textContent,
  hints: [...document.querySelectorAll('#buff-hints .buff-line')].map(e => e.dataset.item),
  spellHints: [...document.querySelectorAll('.buff-hint .buff-line')].map(e => e.dataset.item) })"""
ROW = "name => { for(let i = 0; i < NINV; i++){ const n = document.getElementById('invname-' + i); if(n && n.value === name) return i; } return -1; }"
EQUIP = "async name => { const i = (" + ROW + ")(name); const cb = document.getElementById('invequip-' + i); cb.click(); await new Promise(r => setTimeout(r, 150)); }"
ATTUNE = """async name => { const s = ['0','1','2'].map(k => document.getElementById('attune-' + k)).find(e => !e.value); s.value = name;
  s.dispatchEvent(new Event('change', {bubbles: true})); await new Promise(r => setTimeout(r, 150)); return s.value; }"""

async def boot(browser, url=URL):
    ctx = await browser.new_context(viewport={"width": 1300, "height": 900})
    page = await ctx.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)[:300]))
    await page.goto(url)
    await page.wait_for_function("typeof _initDone !== 'undefined' && _initDone === true", timeout=120000)
    await page.evaluate("dismissIntro()")
    return ctx, page, errs

async def scores_ok(page, cl):
    got = await page.evaluate(SETUP % json.dumps(cl))
    return got == [10, 14, 14, 16, 12, 8]

async def apply(browser):
    ctx, page, errs = await boot(browser)
    if not await scores_ok(page, "Wizard 7"):
        check("apply: the test can set the ability scores", False, await page.evaluate(SNAP))
        await ctx.close()
        return
    await page.evaluate("document.getElementById('spellability').value = 'int'; compute()")
    base = await page.evaluate(SNAP)
    check("base: Wizard 7, Int 16 gives DC 14 and +6", (base["dc"], base["atk"], base["pb"]) == ("14", "+6", "+3"), base)
    for name in ("Ring of Protection", "Stone of Good Luck", "Ioun Stone, Mastery", "Gauntlets of Ogre Power", "Belt of Dwarvenkind", "+1 Arcane Grimoire"):
        await page.evaluate("n => { addInvItem(n); compute(); }", name)
    s = await page.evaluate(SNAP)
    check("carried only: no bonus", {k: s[k] for k in ("pb", "saves", "ath", "scores", "dc")} == {k: base[k] for k in ("pb", "saves", "ath", "scores", "dc")}, s)
    check("carried only: the hint names all six items", len(s["hints"]) == 6, s["hints"])
    check("carried only: the spell sheet names the grimoire", s["spellHints"] == ["+1 Arcane Grimoire"], s["spellHints"])
    await page.evaluate(EQUIP, "Ring of Protection")
    s = await page.evaluate(SNAP)
    check("equipped and not attuned: no bonus, and the hint stays", s["saves"] == base["saves"] and "Ring of Protection" in s["hints"], s)
    await page.evaluate(ATTUNE, "Ring of Protection")
    s = await page.evaluate(SNAP)
    check("Ring of Protection, attuned: +1 on each saving throw", s["saves"] == ["+1", "+3", "+3", "+7", "+5", "+0"] or s["saves"] == [f"{'+' if int(b) + 1 >= 0 else ''}{int(b) + 1}" for b in base["saves"]], (base["saves"], s["saves"]))
    check("Ring of Protection, attuned: out of the hint", "Ring of Protection" not in s["hints"], s["hints"])
    # the hint's button: equip and attune in one step
    await page.evaluate("showPage('inv')")
    await page.click('#buff-hints .buff-line[data-item="Stone of Good Luck"] button')
    await page.wait_for_timeout(200)
    s2 = await page.evaluate(SNAP)
    check("the hint's button makes the Stone of Good Luck active: +1 more on saves, +1 on checks and initiative",
          [int(x) for x in s2["saves"]] == [int(x) + 1 for x in s["saves"]] and int(s2["ath"]) == int(base["ath"]) + 1 and int(s2["init"]) == int(base["init"]) + 1
          and int(s2["passive"]) == int(base["passive"]) + 1, (s, s2))
    await page.evaluate("showPage('spells')")
    await page.click('.buff-hint .buff-line[data-item="+1 Arcane Grimoire"] button')
    await page.wait_for_timeout(200)
    s3 = await page.evaluate(SNAP)
    check("the spell sheet's button makes the grimoire active: DC 15, +7", (s3["dc"], s3["atk"]) == ("15", "+7") and not s3["spellHints"], s3)
    full = await page.evaluate("() => ['0','1','2'].every(k => document.getElementById('attune-' + k).value)")
    check("three items fill the attunement slots", full)
    await page.evaluate("showPage('inv')")
    await page.click('#buff-hints .buff-line[data-item="Gauntlets of Ogre Power"] button')
    await page.wait_for_timeout(200)
    s4 = await page.evaluate(SNAP)
    check("no free slot: the gauntlets stay out, Strength stays 10", s4["scores"][0] == 10 and "Gauntlets of Ogre Power" in s4["hints"], s4)
    # free the slots and try the score and proficiency items
    await page.evaluate("""() => { ['0','1','2'].forEach(k => { const e = document.getElementById('attune-' + k); e.value = ''; e.dispatchEvent(new Event('change', {bubbles: true})); }); }""")
    await page.wait_for_timeout(200)
    for name in ("Gauntlets of Ogre Power", "Belt of Dwarvenkind", "Ioun Stone, Mastery"):
        await page.evaluate("showPage('inv')")
        await page.click(f'#buff-hints .buff-line[data-item="{name}"] button')
        await page.wait_for_timeout(200)
    s5 = await page.evaluate(SNAP)
    check("Gauntlets of Ogre Power: Strength 19", s5["scores"][0] == 19, s5["scores"])
    check("Belt of Dwarvenkind: Constitution 16", s5["scores"][2] == 16, s5["scores"])
    check("Ioun Stone, Mastery: proficiency bonus +4, and the DC follows (15)", s5["pb"] == "+4" and s5["dc"] == "15", s5)
    check("Athletics follows the new Strength (+4)", s5["ath"] == "+4", s5["ath"])
    await page.evaluate("""() => { manualScores.con = 19; manualScores.str = 20; compute(); }""")
    s6 = await page.evaluate(SNAP)
    check("the belt stops at 20, and the gauntlets do not lower a 20", s6["scores"][2] == 20 and s6["scores"][0] == 20, s6["scores"])
    check("apply: no page error", not errs, errs)
    await ctx.close()
    # control: the last release gives the ring nothing
    ctx, page, _ = await boot(browser, prev_file())
    await scores_ok(page, "Wizard 7")
    before = await page.evaluate("() => document.getElementById('savetot-wis').textContent")
    await page.evaluate("n => { addInvItem(n); compute(); }", "Ring of Protection")
    await page.evaluate(EQUIP, "Ring of Protection")
    await page.evaluate(ATTUNE, "Ring of Protection")
    after = await page.evaluate("() => document.getElementById('savetot-wis').textContent")
    check("control: the last release adds nothing for an attuned Ring of Protection", before == after, (before, after))
    await ctx.close()

def strip_tags(t):
    return re.sub(r"\{@\w+ ([^|}]+)[^}]*\}", r"\1", t)

def class_col(cls, col):
    j = load(f"class/class-{cls.lower()}.json")
    c = next(x for x in j["class"] if x["name"] == cls and x["source"] == "PHB")
    for g in c["classTableGroups"]:
        for i, lab in enumerate(g.get("colLabels", [])):
            if strip_tags(lab) == col:
                return [r[i] for r in g["rows"]]
    raise KeyError(col)

def feature_text(cls, name, sub=None):
    j = load(f"class/class-{cls.lower()}.json")
    for key in ("classFeature", "subclassFeature"):
        for f in j.get(key, []):
            if f["name"] == name and f.get("className") == cls and f.get("classSource") in ("PHB", "TCE") and (sub is None or f.get("subclassShortName") == sub):
                return strip_tags(json.dumps(f["entries"], ensure_ascii=False))
    raise KeyError(name)

def expected_scale():
    """(class, feature title, level, ability mods) -> label. Table columns come from the data, the other formulas
    from the wording that the asserts below find in the feature text."""
    sneak, arts = class_col("Rogue", "Sneak Attack"), class_col("Monk", "Martial Arts")
    move, rage = class_col("Monk", "Unarmored Movement"), class_col("Barbarian", "Rage Damage")
    half_up = "equal to or less than half your %s level (rounded up)"
    assert half_up % "wizard" in feature_text("Wizard", "Arcane Recovery")
    assert half_up % "druid" in feature_text("Druid", "Natural Recovery", "Land")
    assert "your paladin level × 5" in feature_text("Paladin", "Lay on Hands")
    assert "1d10 + your fighter level" in feature_text("Fighter", "Second Wind")
    assert "d8 at 5th level, a d10 at 10th level, and a d12 at 15th level" in feature_text("Bard", "Bardic Inspiration")
    assert "equal to or lower than your cleric level" in feature_text("Cleric", "Divine Intervention")
    assert "three times your monk level" in feature_text("Monk", "Wholeness of Body", "Open Hand")
    assert "equals 1 + your warlock level" in feature_text("Warlock", "Healing Light", "Celestial")
    assert "five times your cleric level" in feature_text("Cleric", "Channel Divinity: Preserve Life", "Life")
    assert "five times your artificer level" in feature_text("Artificer", "Eldritch Cannon", "Artillerist")
    assert "twice your wizard level + your Intelligence modifier" in feature_text("Wizard", "Arcane Ward", "Abjuration")
    assert "your Charisma modifier + your warlock level (minimum of 1)" in feature_text("Warlock", "Dark One's Blessing", "Fiend")
    assert "When you reach 14th level, the extra damage increases to 2d8" in feature_text("Cleric", "Divine Strike", "Life")
    ws = feature_text("Druid", "Wild Shape")
    assert '["2nd", "1/4"' in ws and '["4th", "1/2"' in ws and '["8th", "1"' in ws
    cf = feature_text("Druid", "Circle Forms", "Moon")
    assert "as high as 1 " in cf and "Starting at 6th level" in cf and "druid level divided by 3, rounded down" in cf
    out = []
    for lv in range(1, 21):
        d = lambda cell: f"{cell['toRoll'][0]['number']}d{cell['toRoll'][0]['faces']}"   # noqa: E731
        out += [("Wizard", "Arcane Recovery", lv, f"{math.ceil(lv / 2)} lvls"),
                ("Rogue", "Sneak Attack", lv, d(sneak[lv - 1])),
                ("Monk", "Martial Arts", lv, d(arts[lv - 1])),
                ("Barbarian", "Rage", lv, f"+{rage[lv - 1]['value']} dmg"),
                ("Paladin", "Lay on Hands", lv, f"{lv * 5} HP"),
                ("Fighter", "Second Wind", lv, f"1d10+{lv}"),
                ("Bard", "Bardic Inspiration", lv, "d12" if lv >= 15 else "d10" if lv >= 10 else "d8" if lv >= 5 else "d6")]
        if move[lv - 1]["value"]:
            out.append(("Monk", "Unarmored Movement", lv, f"+{move[lv - 1]['value']} ft"))
        if lv >= 2:
            out += [("Druid", "Natural Recovery", lv, f"{math.ceil(lv / 2)} lvls"),
                    ("Druid", "Wild Shape", lv, "CR " + ("1" if lv >= 8 else "1/2" if lv >= 4 else "1/4"))]
        if 10 <= lv < 20:
            out.append(("Cleric", "Divine Intervention", lv, f"{lv}%"))
    return out

SCALE = """rows => rows.map(([cls, title, lv]) => { document.getElementById('classlevel').value = cls + ' ' + lv; return featScale(title); })"""

async def scale(browser):
    ctx, page, errs = await boot(browser)
    want = expected_scale()
    got = await page.evaluate(SCALE, [list(r[:3]) for r in want])
    bad = [(w, g) for w, g in zip(want, got, strict=True) if w[3] != g]
    check(f"featScale agrees with the 5etools tables and text ({len(want)} values)", not bad, bad[:8])
    ok = await scores_ok(page, "Wizard 7")
    check("scale: the test can set the ability scores", ok)
    r = await page.evaluate("""async () => { const out = {};
      document.getElementById('features').value = 'Arcane Recovery. You can regain some of your magical energy.\\n\\nSneak Attack. Extra damage.';
      addLimitedRow('Arcane Recovery', 1, '1/Day', ''); compute();
      const row = () => { for(let i = 0; i < NLIMITED; i++){ const v = document.getElementById('lfname-' + i).value; if(/^Arcane Recovery/.test(v)) return i; } return -1; };
      const titles = () => [...document.querySelectorAll('#feat-cards .feat-card-title')].map(e => e.textContent);
      out.row7 = document.getElementById('lfname-' + row()).value; out.cards7 = titles();
      out.features = document.getElementById('features').value.includes('lvls');
      document.getElementById('lfused-' + row()).value = '1';
      document.getElementById('classlevel').value = 'Wizard 9'; compute();
      out.row9 = document.getElementById('lfname-' + row()).value; out.used9 = document.getElementById('lfused-' + row()).value; out.cards9 = titles();
      out.idx = lfIndexByName('Arcane Recovery') === row(); out.rows = [...Array(NLIMITED).keys()].filter(i => /^Arcane Recovery/.test(document.getElementById('lfname-' + i).value)).length;
      addLimitedRow('Arcane Recovery', 1, '1/Day', ''); compute();
      out.rowsAfterAdd = [...Array(NLIMITED).keys()].filter(i => /^Arcane Recovery/.test(document.getElementById('lfname-' + i).value)).length;
      document.getElementById('classlevel').value = 'Fighter 3'; compute();
      out.rowFighter = document.getElementById('lfname-' + row()).value; out.cardsFighter = titles();
      return out; }""")
    check("Wizard 7: the row reads Arcane Recovery (4 lvls)", r["row7"] == "Arcane Recovery (4 lvls)", r)
    check("Wizard 7: the feature card reads Arcane Recovery (4 lvls), and a card of another class has no label", r["cards7"] == ["Arcane Recovery (4 lvls)", "Sneak Attack"], r["cards7"])
    check("the Features text itself holds no label", r["features"] is False)
    check("Wizard 9: the row and the card read (5 lvls), and the row keeps its Used count", r["row9"] == "Arcane Recovery (5 lvls)" and r["used9"] == "1" and r["cards9"][0] == "Arcane Recovery (5 lvls)", r)
    check("the row is found by its plain name, and a second add makes no second row", r["idx"] and r["rows"] == 1 and r["rowsAfterAdd"] == 1, r)
    check("no wizard level: the label goes", r["rowFighter"] == "Arcane Recovery" and r["cardsFighter"][0] == "Arcane Recovery", r)
    check("scale: no page error", not errs, errs)
    await ctx.close()

async def main():
    args = sys.argv[1:]
    if "emit" in args:
        print(json.dumps(expected_bonuses(), ensure_ascii=False, separators=(",", ":")))
        return
    names = [a for a in args if a in ("table", "apply", "scale")] or ["table", "apply", "scale"]
    if "table" in names:
        table()
    if "apply" in names or "scale" in names:
        async with async_playwright() as p:
            b = await p.chromium.launch(args=["--mute-audio"])
            if "apply" in names:
                await apply(b)
            if "scale" in names:
                await scale(b)
            await b.close()
    print("FAILED: " + ", ".join(fails) if fails else "all passed")
    sys.exit(1 if fails else 0)

if __name__ == "__main__":
    asyncio.run(main())
