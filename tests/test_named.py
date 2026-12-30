"""A feature applies only to a character that has it (2.199.1).
Up to 2.199.0 three rules looked for the NAME of a feature as a word anywhere in the Features text:
  1. Tough (+2 hit points for each level): a Lizardfolk has "tough, scaly skin", and the Bear totem makes a barbarian
     "tough enough", so each got the hit points of the feat.
  2. Actor (advantage on Deception and Performance): the routine table of the Entertainer background says "Actor".
  3. Potent Spellcasting (Wisdom on cantrip damage): the text of Blessed Strikes names the feature that it replaces.
The oracle is the page's own book data (5etools, baked): the test finds each text of ANOTHER feature that holds one of
the three names, in every book, and puts it on a plain character. Then it builds the four characters with the builder.
Each new check must FAIL on the release before the fix (PREV), and each positive control must pass on both builds.
The last part is a guard for the rules that still look for a phrase: no other feature of a book has that phrase.
Needs `pip install playwright` and `playwright install chromium`.
Usage: python3 tests/test_named.py"""
import asyncio
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
URL = (ROOT / "index.html").as_uri()
PREV = "2fd7175"   # 2.199.0, the last build with the three faults
fails = []

NAMES = {"Tough": r"\btough\b", "Actor": r"\bactor\b", "Potent Spellcasting": r"potent spellcasting"}
GRANTS = {("Tough", "Wildspace Adaptation")}   # a text that gives the feat outright: "You gain the Tough feat"
# rules that still read the Features text for a phrase. Each phrase must stay out of the text of every other feature.
PHRASES = ["dungeon delver", "one with the word", "gnome cunning", "dwarven toughness", "draconic resilience", "dragon hide",
           "savage attacks", "tavern brawler", "dual wielder", "polearm master", "empowered evocation", "agonizing blast",
           "elemental affinity"]
LISTS = ("races", "subraces", "classes", "subclasses", "backgrounds", "feats", "optionalFeatures")

def check(label, cond, extra: object = ""):
    print(("PASS " if cond else "FAIL ") + label + ((" :: " + str(extra)) if extra and not cond else ""))
    if not cond:
        fails.append(label)

def prev_file():
    out = Path(tempfile.gettempdir()) / f"sheet-{PREV}.html"
    if not out.exists():
        out.write_bytes(subprocess.run(["git", "show", f"{PREV}:index.html"], cwd=ROOT, capture_output=True, check=True).stdout)
    return out.as_uri()

def book_texts() -> list[tuple[str, str]]:
    """Each (owner name, text) of the lists that the sheet can write into Features, from the merged lists and from every book."""
    src = (ROOT / "index.html").read_text(encoding="utf-8")
    m = re.search(r'<script id="source-data" type="application/json">(.*?)</script>', src, re.S)
    assert m, "no source-data block"
    data = json.loads(m.group(1))
    found: dict[tuple[str, str], None] = {}

    def walk(node: Any, owner: str):
        if isinstance(node, dict):
            name = node.get("name")
            own = name if isinstance(name, str) else owner
            for v in node.values():
                walk(v, own)
        elif isinstance(node, list):
            for v in node:
                walk(v, owner)
        elif isinstance(node, str) and len(node) > 30:
            found[(owner, node)] = None

    def lists(bag: dict[str, Any]):
        for key in LISTS:
            v = bag.get(key)
            if isinstance(v, dict):
                v = [{"name": k, "text": t} for k, t in v.items() if isinstance(t, str)]
            if v:
                walk(v, "")

    lists(data)
    for bag in data["_meta"]["raw"].values():
        lists(bag)
    return list(found)

def foreign(texts: list[tuple[str, str]], pattern: str) -> list[tuple[str, str]]:
    """The texts that hold the pattern while their owner is another feature."""
    return [(o, t) for o, t in texts if re.search(pattern, t, re.I) and not re.search(pattern, o, re.I)]

READ = """(lvl) => ({
  tough: hpFeatureBonus(lvl).parts.some(p => p.label === "Tough"), bonus: hpFeatureBonus(lvl).total, hpmax: +$("hpmax").value,
  actor: featureAdvEntries().some(e => /\\(Actor\\)/.test(e.note || "")),
  potent: spellDamageAdds({name: "Sacred Flame", level: 0, school: "Evocation", dmg: {type: "radiant", dice: "2d8"}}).sources.indexOf("Potent Spellcasting") >= 0,
  wis: modOf("wis"), blocks: featureBlocks().map(b => b.name) })"""

# one character from the builder. cfg: race, cls, lvl, sub, pick (an option of the subclass), bg, tceOff, feat (the class slot), card (one more Features block)
BUILD = """(cfg) => {
  characterCreated = false; charClasses = []; charRaceChoices = null; charBgChoices = null; charCustomBg = null; charLangDue = null; asiChoices = []; optFeats = [];
  tceOff = cfg.tceOff || {};
  ["features", "proficiencies", "classlevel", "race", "background"].forEach(id => { $(id).value = ""; }); genProf = []; genFeatures = [];
  openWizard();
  const rs = $("wiz-race"); rs.value = cfg.race; rs.dataset.src = ""; renderRaceList(); raceHint(); wizStep = 0; renderWizStep();
  genMode = "manual"; manualScores = {str: "15", dex: "14", con: "13", int: "10", wis: "14", cha: "8"};
  wizStep = 2; renderWizStep(); wizClasses.length = 0; addClassToBuild(cfg.cls); wizClasses[0].level = cfg.lvl; wizClasses[0].sub = cfg.sub || "";
  if(cfg.pick){ const cd = DATA.classes.find(c => c.name === cfg.cls), sd = cd.subclasses.find(s => s.name === cfg.sub), so = {};
    (sd.featChoices || []).forEach(g => { const o = (g.options || []).map(o => o.name || o).find(n => n === cfg.pick); if(o) so[g.label] = o; }); wizClasses[0].subOpts = so; }
  syncBuildToSheet(); renderBuilder();
  if(cfg.bg){ wizStep = 5; renderWizStep(); const bg = $("wiz-bg"); bg.value = cfg.bg; bg.dispatchEvent(new Event("change", {bubbles: true})); renderWizStep(); }
  wizStep = 0; renderWizStep(); createCharacter();
  document.querySelectorAll(".modal.open").forEach(m => m.classList.remove("open")); toolPickMatches = [];
  if(cfg.feat){ const s = asiChoices.find(s => s.source !== "race"); s.type = "feat"; s.feat = cfg.feat; applyAsiBonuses(); updateAsiFlag(); }
  if(cfg.card) setFeatBlocks(featBlocksRaw().concat([cfg.card === "FEAT" ? "Feat: Tough. " + DATA.feats.find(f => f.name === "Tough").text : cfg.card]));
  compute();
  return {made: characterCreated && $("classlevel").value.indexOf(cfg.cls + " " + cfg.lvl) === 0}; }"""

# the text of another feature on the character that BUILD left: one more Features block, as the builder writes a block
PUT = """([owner, text]) => { const keep = window.__base || (window.__base = featBlocksRaw()); setFeatBlocks(keep.concat([owner + ". " + text])); compute(); }"""

FALSE_BUILDS = [   # (what must stay off, the build)
    ("tough", {"race": "Lizardfolk", "cls": "Fighter", "lvl": 4}),
    ("tough", {"race": "Human", "cls": "Barbarian", "lvl": 4, "sub": "Path of the Totem Warrior", "pick": "Bear"}),
    ("potent", {"race": "Human", "cls": "Cleric", "lvl": 8, "sub": "Light Domain"}),
    ("actor", {"race": "Human", "cls": "Fighter", "lvl": 4, "bg": "Entertainer"}),
]
REAL_BUILDS = [    # (what must be on, the build): the positive controls. The card "FEAT" is the feat's block with its text from the data
    ("tough", "the Tough feat in the class slot", {"race": "Human", "cls": "Fighter", "lvl": 4, "feat": "Tough"}),
    ("tough", "a Features card named Tough", {"race": "Lizardfolk", "cls": "Fighter", "lvl": 4, "card": "Tough"}),
    ("tough", "a block as the feat dialog writes it", {"race": "Human", "cls": "Fighter", "lvl": 4, "card": "FEAT"}),
    ("actor", "the Actor feat in the class slot", {"race": "Human", "cls": "Fighter", "lvl": 4, "bg": "Entertainer", "feat": "Actor"}),
    ("potent", "a Light cleric with Blessed Strikes off", {"race": "Human", "cls": "Cleric", "lvl": 8, "sub": "Light Domain",
                                                           "tceOff": {"cleric-blessed-strikes": True}}),
]

async def run(b, url: str, tag: str, texts: dict[str, list[tuple[str, str]]]) -> dict[str, Any]:
    page = await b.new_page(viewport={"width": 1300, "height": 900})
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)[:300]))
    await page.goto(url, wait_until="load", timeout=180000)
    await page.wait_for_function("typeof _initDone !== 'undefined' && _initDone === true", timeout=180000)
    await page.wait_for_timeout(2500)
    await page.evaluate("dismissIntro()")
    res: dict[str, Any] = {"errs": errs, "false": [], "real": [], "texts": {}}
    for want, cfg in FALSE_BUILDS:
        made = await page.evaluate(BUILD, cfg)
        res["false"].append((want, cfg, made["made"], await page.evaluate(READ, cfg["lvl"])))
    for want, label, cfg in REAL_BUILDS:
        made = await page.evaluate(BUILD, cfg)
        res["real"].append((want, label, made["made"], await page.evaluate(READ, cfg["lvl"])))
    await page.evaluate(BUILD, {"race": "Human", "cls": "Fighter", "lvl": 4})   # a plain character for the book texts
    base = await page.evaluate(READ, 4)
    check(f"{tag}: a plain fighter has none of the three (control)", not (base["tough"] or base["actor"] or base["potent"]) and base["wis"] > 0, base)
    await page.evaluate("window.__base = null")
    for name, rows in texts.items():
        key = {"Tough": "tough", "Actor": "actor", "Potent Spellcasting": "potent"}[name]
        out = []
        for owner, text in rows:
            await page.evaluate(PUT, [owner, text])
            out.append((owner, (await page.evaluate(READ, 4))[key]))
        res["texts"][name] = out
    await page.context.close()
    return res

async def main():
    texts = book_texts()
    hold = {name: foreign(texts, pat) for name, pat in NAMES.items()}
    check("data: the sweep finds texts of other features that hold a name (control: 4 or more for Tough, 1 or more for each)",
          len(hold["Tough"]) >= 4 and all(hold.values()), {k: len(v) for k, v in hold.items()})
    async with async_playwright() as pw:
        b = await pw.chromium.launch(headless=True, args=["--mute-audio"])
        new, old = await run(b, URL, "new", hold), await run(b, prev_file(), "prev", hold)
        await b.close()
    check("new: no page error", not new["errs"], new["errs"])
    for want, cfg, made, got in new["false"]:
        who = " ".join(str(cfg[k]) for k in ("race", "cls", "lvl", "sub", "pick", "bg") if k in cfg)
        check(f"new: {who}: the builder made the character", made)
        check(f"new: {who}: no {want}", not got[want], got)
        if want == "tough":
            check(f"new: {who}: no hit points from a feature", got["bonus"] == 0, got["bonus"])
    check("prev: each of the four characters had the feature (control, must fail there)",
          all(got[want] for want, _c, _m, got in old["false"]), [(w, g[w]) for w, _c, _m, g in old["false"]])
    for (want, label, made, got), (_w, _l, made0, got0) in zip(new["real"], old["real"], strict=True):
        check(f"both: {label}: {want} applies (positive control)", made and made0 and got[want] and got0[want], (got, got0))
    slot = next(g for w, lab, _m, g in new["real"] if w == "tough" and "slot" in lab)
    check("new: Tough in the slot gives 2 hit points for each of 4 levels", slot["bonus"] == 8, slot["bonus"])
    for name, rows in new["texts"].items():
        on = sorted({o for o, hit in rows if hit})
        want_on = sorted({o for o, _t in hold[name] if (name, o) in GRANTS})
        check(f"new: {name}: of {len(rows)} book texts, only a text that gives the feat applies it", on == want_on, on)
    for name, rows in old["texts"].items():
        check(f"prev: {name}: each of the {len(rows)} book texts applied it (control, must fail there)", all(hit for _o, hit in rows),
              [o for o, hit in rows if not hit])
    for phrase in PHRASES:
        others = sorted({o for o, _t in foreign(texts, re.escape(phrase))})
        check(f"data: no other feature of a book holds the phrase '{phrase}'", not others, others[:6])
    print(f"{'FAILED: ' + str(len(fails)) if fails else 'all passed'}")
    sys.exit(1 if fails else 0)

if __name__ == "__main__":
    asyncio.run(main())
