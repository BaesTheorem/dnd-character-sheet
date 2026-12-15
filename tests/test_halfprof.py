"""Half of the proficiency bonus on a check, and the features that add to initiative (2.200.0).
Up to 2.199.1 the sheet applied none of these rules:
  1. Jack of All Trades (Bard 2): half the bonus, rounded down, on each ability check with no proficiency.
  2. Remarkable Athlete (Champion 7): half the bonus, rounded up, on Strength, Dexterity and Constitution checks.
  3. Kefnet's Blessing (a race trait of Plane Shift: Amonkhet): half the bonus, rounded down, on Intelligence checks.
  4. Hare-Trigger (Harengon): the whole bonus on initiative, which is a Dexterity check.
  5. Groupthink (The Many 10, a warlock patron of The Griffon's Saddlebag): a bonus of half the proficiency bonus on
     Intelligence checks, Perception and Intelligence saves.
  6. Five subclass features that add to initiative: Rakish Audacity (Swashbuckler 3, Charisma modifier), Tactical Wit
     (War Magic 2) and Temporal Awareness (Chronurgy Magic 2, Intelligence modifier), Dread Ambusher (Gloom Stalker 3,
     Wisdom modifier) and Aura of the Sentinel (Oath of the Watchers 7, the proficiency bonus). Four of them say "you
     can", so a negative modifier does not apply.
Rules 1 to 3 say "that doesn't already include (use) your proficiency bonus", and the Player's Handbook halves the bonus
only one time for one roll, so those three never add up. Rule 5 has no such clause: the test reads that from the text,
and the bonus then applies with proficiency too.
The oracle is the data: the 5etools files (FIVETOOLS_DATA, default ~/My Drive/5etools/data) for rules 1 to 4 and for the
proficiency bonus of each level (the Character Advancement table), and the page's own block for rule 5, which is in no
5etools file. The expected numbers come from that and from the build, never from the sheet's half proficiency code.
Each character with a rule must be WRONG on the release before (PREV).
The last part is a guard: each text of a book that halves the proficiency bonus belongs to a rule in KNOWN, and each
text that gives a bonus to initiative belongs to a rule in KNOWN_INIT.
Needs `pip install playwright` and `playwright install chromium`.
Usage: python3 tests/test_halfprof.py"""
import asyncio
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
URL = (ROOT / "index.html").as_uri()
PREV = "8a64ff5"   # 2.199.1, the last build with no half proficiency
DATA_DIR = Path(os.environ.get("FIVETOOLS_DATA", Path.home() / "My Drive" / "5etools" / "data"))
fails = []

HALF = re.compile(r"half[^.]{0,60}proficiency bonus", re.I)
RULES_2024 = {"XPHB", "XDMG", "XMM"}
# each rule of the data that halves the proficiency bonus, and what the sheet does with it
KNOWN = {
    "Jack of All Trades": "check",
    "Remarkable Athlete": "check",
    "Kefnet's Blessing": "check",
    "Groupthink": "check and save",
    "Rune Magic": "a number of runes, no check",
    "Rune Shaper": "the feat that holds Rune Magic",
    "Channel Divinity: Harness Divine Power": "a limit on a slot level, no check",
}
INIT = re.compile(r"[^.]*initiative[^.]*", re.I)   # one sentence that names initiative
# each rule of the data that adds a number to initiative, and what the sheet does with it
KNOWN_INIT = {
    "Alert": "+5, FEAT_INIT",
    "Hare-Trigger": "the proficiency bonus",
    "Rakish Audacity": "FEATURE_INIT", "Tactical Wit": "FEATURE_INIT", "Temporal Awareness": "FEATURE_INIT",
    "Dread Ambusher": "FEATURE_INIT", "Aura of the Sentinel": "FEATURE_INIT",
    "Ambush": "a superiority die on one roll, the player adds it",
    "Avatar of Battle": "the Mystic of Unearthed Arcana: +2 for each ally, nothing for the character",
}
ABILS = {"strength": "str", "dexterity": "dex", "constitution": "con", "intelligence": "int", "wisdom": "wis", "charisma": "cha"}
ABIL_RE = "(?:" + "|".join(ABILS) + ")"
SKILL_CHECK = re.compile(ABIL_RE + r" \(([A-Za-z ]+)\) checks?", re.I)   # "Wisdom (Perception) checks": one skill, not the ability
SAVES = re.compile("(" + "|".join(ABILS) + r") saving throws?", re.I)
NO_PROF = re.compile(r"doesn['’]t already (?:include|use) your proficiency bonus")
LISTS = ("races", "subraces", "classes", "subclasses", "backgrounds", "feats", "optionalFeatures")
PROF, EXP = ["athletics", "history"], ["stealth"]   # set on each character, so each build has the three states
_page: dict[str, Any] = {}

def check(label, cond, extra: object = ""):
    print(("PASS " if cond else "FAIL ") + label + ((" :: " + str(extra)) if extra and not cond else ""))
    if not cond:
        fails.append(label)

def prev_file():
    out = Path(tempfile.gettempdir()) / f"sheet-{PREV}.html"
    if not out.exists():
        out.write_bytes(subprocess.run(["git", "show", f"{PREV}:index.html"], cwd=ROOT, capture_output=True, check=True).stdout)
    return out.as_uri()

def load(rel: str) -> Any:
    return json.loads((DATA_DIR / rel).read_text(encoding="utf-8"))

def page_data() -> dict[str, Any]:
    if not _page:
        src = (ROOT / "index.html").read_text(encoding="utf-8")
        m = re.search(r'<script id="source-data" type="application/json">(.*?)</script>', src, re.S)
        assert m, "no source-data block"
        _page.update(json.loads(m.group(1)))
    return _page

def text_of(node: Any) -> str:
    if isinstance(node, str):
        return node
    if isinstance(node, list):
        return " ".join(text_of(x) for x in node)
    if isinstance(node, dict):
        return " ".join(text_of(v) for k, v in node.items() if k in ("entries", "items", "entry"))
    return ""

def oracle() -> dict[str, Any]:
    """The rules as the data states them: level, rounding, checks and saves of each, and the bonus of each level."""
    out: dict[str, Any] = {"pb": {}}

    def tables(node: Any):
        if isinstance(node, dict):
            if node.get("type") == "table" and "Proficiency Bonus" in (node.get("colLabels") or []):
                cols = node["colLabels"]
                for row in node["rows"]:
                    out["pb"][int(row[cols.index("Level")])] = int(row[cols.index("Proficiency Bonus")])
            for v in node.values():
                tables(v)
        elif isinstance(node, list):
            for v in node:
                tables(v)

    phb = load("book/book-phb.json")
    tables(phb)
    rounds_down = "round down if you end up with a fraction" in json.dumps(phb, ensure_ascii=False)
    check("data: the Player's Handbook rounds each division down when a rule does not say", rounds_down)
    jack = next(f for f in load("class/class-bard.json")["classFeature"] if f["name"] == "Jack of All Trades" and f["source"] == "PHB")
    athlete = next(f for f in load("class/class-fighter.json")["subclassFeature"] if f["name"] == "Remarkable Athlete" and f["source"] == "PHB")
    races = load("races.json")
    kefnet = next(text_of(e) for r in races["subrace"] for e in r.get("entries", []) if isinstance(e, dict) and e.get("name") == "Kefnet's Blessing")
    hare = next(text_of(e) for r in races["race"] if r["name"] == "Harengon" for e in r.get("entries", []) if isinstance(e, dict) and e.get("name") == "Hare-Trigger")
    warlock = next(c for c in page_data()["classes"] if c["name"] == "Warlock")
    many = next(s for s in warlock["subclasses"] if s["name"] == "The Many")
    group = next(f for f in many["features"] if f["name"] == "Groupthink")

    def rule(name: str, text: str, level: int, cls: str, sub: str) -> dict[str, Any]:
        up = bool(re.search(r"round(ed)? up", text))
        stated = up or bool(re.search(r"round(ed)? down", text))
        check(f"data: {name} rounds {'up' if up else 'down'}" + ("" if stated else " (it does not say, so the general rule applies)"), stated or rounds_down, text[:160])
        skills = [re.sub(r"[^a-z]", "", s.lower()) for s in SKILL_CHECK.findall(text)]
        rest = SKILL_CHECK.sub(" ", text)
        saves = [ABILS[a.lower()] for a in SAVES.findall(rest)]
        rest = SAVES.sub(" ", rest)
        named = [k for w, k in ABILS.items() if re.search(w + r"[^.]{0,40} check", rest, re.I)]
        every = bool(re.search(r"any ability check", rest))
        check(f"data: {name} names its checks ({'each ability' if every else ', '.join(named + skills)})", every or bool(named), text[:160])
        return {"name": name, "level": level, "cls": cls, "sub": sub, "up": up, "abil": None if every else named, "skills": skills, "saves": saves,
                "always": not NO_PROF.search(text)}

    out["rules"] = [rule("Jack of All Trades", text_of(jack), jack["level"], "Bard", ""),
                    rule("Remarkable Athlete", text_of(athlete), athlete["level"], "Fighter", "Champion"),
                    rule("Kefnet's Blessing", kefnet, 0, "", ""),
                    rule("Groupthink", group["text"], group["level"], "Warlock", "The Many")]
    out["hare"] = bool(re.search(r"add your proficiency bonus to your initiative rolls", hare))
    out["init"] = []
    for rel, cls, name in (("class/class-rogue.json", "Rogue", "Rakish Audacity"), ("class/class-wizard.json", "Wizard", "Tactical Wit"),
                           ("class/class-wizard.json", "Wizard", "Temporal Awareness"), ("class/class-ranger.json", "Ranger", "Dread Ambusher"),
                           ("class/class-paladin.json", "Paladin", "Aura of the Sentinel")):
        f = next(x for x in load(rel)["subclassFeature"] if x["name"] == name and x.get("source") not in RULES_2024)
        sent = next((s for s in INIT.findall(text_of(f)) if re.search(r"bonus|add", s)), "")
        m = re.search(r"(?:equal to|add) your (" + "|".join(ABILS) + r") modifier", sent, re.I)
        add = ABILS[m.group(1).lower()] if m else ("pb" if re.search(r"equal to your proficiency bonus", sent) else "")
        check(f"data: {name} ({cls}, {f['subclassShortName']}, level {f['level']}) adds {'the proficiency bonus' if add == 'pb' else 'the ' + add + ' modifier'} to initiative",
              bool(add) and f["className"] == cls, sent)
        out["init"].append({"name": name, "level": f["level"], "cls": cls, "sub": f["subclassShortName"], "add": add,
                            "optional": bool(re.search(r"You can (?:give yourself a bonus|add your)", sent))})
    check("data: four of the five initiative features say \"you can\", and Aura of the Sentinel gives its bonus outright",
          [r["name"] for r in out["init"] if not r["optional"]] == ["Aura of the Sentinel"], [(r["name"], r["optional"]) for r in out["init"]])
    r = out["rules"]
    check("data: the Character Advancement table gives a bonus for each of 20 levels, from +2 to +6",
          sorted(out["pb"]) == list(range(1, 21)) and out["pb"][1] == 2 and out["pb"][20] == 6, out["pb"])
    check("data: Jack of All Trades is a Bard feature of level 2, rounded down, for each ability, with no proficiency",
          r[0]["level"] == 2 and not r[0]["up"] and r[0]["abil"] is None and not r[0]["always"] and not r[0]["saves"], r[0])
    check("data: Remarkable Athlete is a Champion feature of level 7, rounded up, for Strength, Dexterity and Constitution, with no proficiency",
          r[1]["level"] == 7 and r[1]["up"] and r[1]["abil"] == ["str", "dex", "con"] and not r[1]["always"] and not r[1]["saves"], r[1])
    check("data: Kefnet's Blessing is for Intelligence, rounded down, with no proficiency", r[2]["abil"] == ["int"] and not r[2]["up"] and not r[2]["always"], r[2])
    check("data: Groupthink is a feature of The Many at level 10, for Intelligence checks, Perception and Intelligence saves, and its text has no proficiency clause",
          r[3]["level"] == 10 and r[3]["abil"] == ["int"] and r[3]["skills"] == ["perception"] and r[3]["saves"] == ["int"] and r[3]["always"] and not r[3]["up"], r[3])
    check("data: Hare-Trigger adds the proficiency bonus to initiative", out["hare"], hare)
    return out

def hit(pat: re.Pattern[str], s: str) -> bool:
    """A text that halves the proficiency bonus, or (pat is INIT) a sentence that gives a number to initiative."""
    if pat is HALF:
        return bool(HALF.search(s))
    return any(re.search(r"\bbonus\b|\badd\b", x) and re.search(r"initiative", x) for x in INIT.findall(s))

def half_owners_5etools(pat: re.Pattern[str] = HALF) -> set[str]:
    """Owners of each 2014 text that halves the proficiency bonus, in the files whose entries a character can have."""
    owners: set[str] = set()

    def walk(node: Any, owner: str, src: str):
        if isinstance(node, dict):
            name = node.get("name")
            if isinstance(name, str) and ("entries" in node or "source" in node):
                owner, src = name, str(node.get("source", src))
            for v in node.values():
                walk(v, owner, src)
        elif isinstance(node, list):
            for v in node:
                walk(v, owner, src)
        elif isinstance(node, str) and hit(pat, node) and src not in RULES_2024:
            owners.add(owner)

    files = ["feats.json", "races.json", "backgrounds.json", "optionalfeatures.json"] + sorted(str(p.relative_to(DATA_DIR)) for p in (DATA_DIR / "class").glob("class-*.json"))
    for rel in files:
        walk(load(rel), "", "")
    return owners

def half_owners_page(pat: re.Pattern[str] = HALF) -> set[str]:
    """The same owners in the page's own data: the merged lists and every book."""
    data = page_data()
    owners: set[str] = set()

    def walk(node: Any, owner: str):
        if isinstance(node, dict):
            name = node.get("name")
            own = name if isinstance(name, str) else owner
            for v in node.values():
                walk(v, own)
        elif isinstance(node, list):
            for v in node:
                walk(v, owner)
        elif isinstance(node, str) and hit(pat, node):
            owners.add(owner)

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
    return owners

# one character from the builder. cfg: race, cls, lvl, sub, card (one more Features block)
BUILD = """(cfg) => {
  characterCreated = false; charClasses = []; charRaceChoices = null; charBgChoices = null; charCustomBg = null; charLangDue = null; asiChoices = []; optFeats = [];
  tceOff = {};
  ["features", "proficiencies", "classlevel", "race", "background"].forEach(id => { $(id).value = ""; }); genProf = []; genFeatures = [];
  openWizard();
  const rs = $("wiz-race"); rs.value = cfg.race; rs.dataset.src = ""; renderRaceList(); raceHint(); wizStep = 0; renderWizStep();
  genMode = "manual"; manualScores = cfg.scores || {str: "15", dex: "14", con: "13", int: "10", wis: "12", cha: "8"};
  wizStep = 2; renderWizStep(); wizClasses.length = 0; addClassToBuild(cfg.cls); wizClasses[0].level = cfg.lvl; wizClasses[0].sub = cfg.sub || "";
  syncBuildToSheet(); renderBuilder();
  wizStep = 0; renderWizStep(); createCharacter();
  document.querySelectorAll(".modal.open").forEach(m => m.classList.remove("open")); toolPickMatches = [];
  if(cfg.card) setFeatBlocks(featBlocksRaw().concat([cfg.card]));
  compute();
  return {made: characterCreated && $("classlevel").value.indexOf(cfg.cls + " " + cfg.lvl) === 0}; }"""

# a sheet that a player typed: the class text and no Features text. cfg: text, card
TYPED = """(cfg) => {
  characterCreated = false; charClasses = []; charRaceChoices = null; charBgChoices = null; charCustomBg = null; charLangDue = null; asiChoices = []; optFeats = [];
  ["features", "proficiencies", "classlevel", "race", "background"].forEach(id => { $(id).value = ""; }); genProf = []; genFeatures = [];
  genMode = "manual"; manualScores = cfg.scores || {str: "15", dex: "14", con: "13", int: "10", wis: "12", cha: "8"};
  $("classlevel").value = cfg.text; if(cfg.card) setFeatBlocks([cfg.card]);
  compute(); return {made: true}; }"""

# the same three proficiency states on each character, then what the sheet shows
READ = """([prof, exp]) => {
  SKILLS.forEach(([k]) => { $("skp-" + k).checked = prof.includes(k) || exp.includes(k); $("ske-" + k).checked = exp.includes(k); }); compute();
  const num = el => { const c = el.cloneNode(true); c.querySelectorAll(".advmark").forEach(x => x.remove()); const m = /^([+-]?\\d+)$/.exec(c.textContent.trim()); return m ? +m[1] : null; };
  const tri = k => document.querySelector('#skills .sk-tri[data-key="' + k + '"], #skill-clusters .sk-tri[data-key="' + k + '"]');
  const rolls = []; const on = e => rolls.push({label: e.detail.res.label, mod: e.detail.res.mod, sub: e.detail.res.sub || ""});
  document.addEventListener("dnd-sheet:roll", on);
  $("mod-str").click(); $("mod-int").click(); $("sktot-arcana").click(); $("savetot-int").click();
  document.removeEventListener("dnd-sheet:roll", on);
  const t = tri("arcana"), bs = t ? getComputedStyle(t, "::before") : null;
  return { level: charLevel(), pb: profBonus(), classlevel: $("classlevel").value, blocks: featureBlocks().map(b => b.name),
    mods: Object.fromEntries(ABILITIES.map(([k]) => [k, modOf(k)])),
    skills: Object.fromEntries(SKILLS.map(([k, , ab]) => [k, {ab, tot: num($("sktot-" + k)), title: $("sktot-" + k).title || "", mark: (tri(k) || {dataset: {}}).dataset.half || "", tip: (tri(k) || {}).title || ""}])),
    saves: Object.fromEntries(ABILITIES.map(([k]) => [k, {tot: num($("savetot-" + k)), prof: $("savep-" + k).checked, title: $("savetot-" + k).title || ""}])),
    init: num($("init")), initTitle: $("init").title || "", passive: +$("passive").textContent, rolls,
    box: t ? t.clientWidth : 0, markWidth: bs ? bs.width : "", markFill: bs ? bs.backgroundColor : "", accent: t ? getComputedStyle(t).getPropertyValue("--accent").trim() : "" }; }"""

BARD, FIGHTER, MANY = "Jack of All Trades", "Remarkable Athlete", "Groupthink"
LORE = {"race": "Human", "cls": "Bard", "sub": "College of Lore"}
MIND = {"str": "8", "dex": "14", "con": "12", "int": "16", "wis": "15", "cha": "17"}   # the mental modifiers are above 0
# (label, how to make it, the rules that the character has, Hare-Trigger)
CASES: list[tuple[str, str, dict[str, Any], list[str], bool]] = [
    ("Human Bard 1", "build", {"race": "Human", "cls": "Bard", "lvl": 1}, [], False),
    ("Human Bard 2", "build", {"race": "Human", "cls": "Bard", "lvl": 2}, [BARD], False),
    ("Human Bard 5, College of Lore", "build", {**LORE, "lvl": 5}, [BARD], False),
    ("Human Bard 9", "build", {**LORE, "lvl": 9}, [BARD], False),
    ("Human Bard 13", "build", {**LORE, "lvl": 13}, [BARD], False),
    ("Human Bard 17", "build", {**LORE, "lvl": 17}, [BARD], False),
    ("Human Fighter 6, Champion", "build", {"race": "Human", "cls": "Fighter", "lvl": 6, "sub": "Champion"}, [], False),
    ("Human Fighter 7, Champion", "build", {"race": "Human", "cls": "Fighter", "lvl": 7, "sub": "Champion"}, [FIGHTER], False),
    ("Human Fighter 7, Battle Master", "build", {"race": "Human", "cls": "Fighter", "lvl": 7, "sub": "Battle Master"}, [], False),
    ("Human Fighter 13, Champion", "build", {"race": "Human", "cls": "Fighter", "lvl": 13, "sub": "Champion"}, [FIGHTER], False),
    ("Harengon Bard 5", "build", {**LORE, "race": "Harengon", "lvl": 5}, [BARD], True),
    ("Harengon Fighter 4", "build", {"race": "Harengon", "cls": "Fighter", "lvl": 4, "sub": "Champion"}, [], True),
    ("Human Warlock 9, The Many", "build", {"race": "Human", "cls": "Warlock", "lvl": 9, "sub": "The Many"}, [], False),
    ("Human Warlock 10, The Many", "build", {"race": "Human", "cls": "Warlock", "lvl": 10, "sub": "The Many"}, [MANY], False),
    ("Human Warlock 17, The Many", "build", {"race": "Human", "cls": "Warlock", "lvl": 17, "sub": "The Many"}, [MANY], False),
    ("Human Warlock 10, The Fiend", "build", {"race": "Human", "cls": "Warlock", "lvl": 10, "sub": "The Fiend"}, [], False),
    ("typed: Bard 5", "typed", {"text": "Bard 5"}, [BARD], False),
    ("typed: Fighter 7 (Champion)", "typed", {"text": "Fighter 7 (Champion)"}, [FIGHTER], False),
    ("typed: Fighter 6 (Champion)", "typed", {"text": "Fighter 6 (Champion)"}, [], False),
    ("typed: Fighter 7 (Battle Master)", "typed", {"text": "Fighter 7 (Battle Master)"}, [], False),
    ("typed: Fighter 11 (Champion), Bard 2", "typed", {"text": "Fighter 11 (Champion), Bard 2"}, [BARD, FIGHTER], False),
    ("typed: Warlock 10 (The Many)", "typed", {"text": "Warlock 10 (The Many)"}, [MANY], False),
    ("typed: Warlock 9 (The Many)", "typed", {"text": "Warlock 9 (The Many)"}, [], False),
    ("typed: Warlock 10 (The Many), Bard 2", "typed", {"text": "Warlock 10 (The Many), Bard 2"}, [BARD, MANY], False),
    ("Fighter 5 with the names in the text of a card", "typed",
     {"text": "Fighter 5", "card": "Tavern story. The bard has Jack of All Trades, and a Remarkable Athlete has Kefnet's Blessing, a Hare-Trigger and Groupthink."}, [], False),
    ("Fighter 5 with a card named Jack of All Trades", "typed", {"text": "Fighter 5", "card": "Jack of All Trades. A gift of the table."}, [BARD], False),
    ("Fighter 5 with a card named Kefnet's Blessing", "typed", {"text": "Fighter 5", "card": "Kefnet's Blessing. A trait of the Ibis-Headed Aven."}, ["Kefnet's Blessing"], False),
    ("Fighter 5 with a card named Groupthink", "typed", {"text": "Fighter 5", "card": "Groupthink. A gift of the table."}, [MANY], False),
    ("Human Rogue 3, Swashbuckler", "build", {"race": "Human", "cls": "Rogue", "lvl": 3, "sub": "Swashbuckler", "scores": MIND}, ["Rakish Audacity"], False),
    ("Human Rogue 3, Swashbuckler, Charisma 8", "build", {"race": "Human", "cls": "Rogue", "lvl": 3, "sub": "Swashbuckler"}, ["Rakish Audacity"], False),
    ("Human Rogue 3, Thief", "build", {"race": "Human", "cls": "Rogue", "lvl": 3, "sub": "Thief", "scores": MIND}, [], False),
    ("Human Wizard 2, War Magic", "build", {"race": "Human", "cls": "Wizard", "lvl": 2, "sub": "War Magic", "scores": MIND}, ["Tactical Wit"], False),
    ("Human Wizard 2, Chronurgy Magic", "build", {"race": "Human", "cls": "Wizard", "lvl": 2, "sub": "Chronurgy Magic", "scores": MIND}, ["Temporal Awareness"], False),
    ("Human Ranger 3, Gloom Stalker", "build", {"race": "Human", "cls": "Ranger", "lvl": 3, "sub": "Gloom Stalker", "scores": MIND}, ["Dread Ambusher"], False),
    ("Human Paladin 6, Oath of the Watchers", "build", {"race": "Human", "cls": "Paladin", "lvl": 6, "sub": "Oath of the Watchers", "scores": MIND}, [], False),
    ("Human Paladin 7, Oath of the Watchers", "build", {"race": "Human", "cls": "Paladin", "lvl": 7, "sub": "Oath of the Watchers", "scores": MIND}, ["Aura of the Sentinel"], False),
    ("Harengon Paladin 7, Oath of the Watchers", "build", {"race": "Harengon", "cls": "Paladin", "lvl": 7, "sub": "Oath of the Watchers", "scores": MIND},
     ["Aura of the Sentinel"], True),
    ("typed: Rogue 7 (Swashbuckler)", "typed", {"text": "Rogue 7 (Swashbuckler)", "scores": MIND}, ["Rakish Audacity"], False),
    ("typed: Rogue 2 (Swashbuckler)", "typed", {"text": "Rogue 2 (Swashbuckler)", "scores": MIND}, [], False),
    ("typed: Wizard 2 (War)", "typed", {"text": "Wizard 2 (War)", "scores": MIND}, ["Tactical Wit"], False),
    ("typed: Paladin 7 (Watchers)", "typed", {"text": "Paladin 7 (Watchers)", "scores": MIND}, ["Aura of the Sentinel"], False),
    ("typed: Rogue 3 (Swashbuckler), Bard 2", "typed", {"text": "Rogue 3 (Swashbuckler), Bard 2", "scores": MIND}, [BARD, "Rakish Audacity"], False),
    ("Fighter 5 with the initiative names in the text of a card", "typed",
     {"text": "Fighter 5", "scores": MIND, "card": "Tavern story. A rogue with Rakish Audacity, Tactical Wit, Temporal Awareness and a Dread Ambusher under an Aura of the Sentinel."}, [], False),
    ("Fighter 5 with a card named Tactical Wit", "typed", {"text": "Fighter 5", "scores": MIND, "card": "Tactical Wit. A gift of the table."}, ["Tactical Wit"], False),
]

def expected(got: dict[str, Any], orc: dict[str, Any], has: list[str], hare: bool, pb: int) -> dict[str, Any]:
    """What the rules give this character, from the page's ability modifiers and its proficiency states."""
    mine = [r for r in orc["rules"] if r["name"] in has]
    feats = sum(pb if r["add"] == "pb" else max(0, got["mods"][r["add"]]) if r["optional"] else got["mods"][r["add"]] for r in orc["init"] if r["name"] in has)

    def amt(r: dict[str, Any]) -> int:
        return (math.ceil if r["up"] else math.floor)(pb / 2)

    def half(ab: str) -> int:   # with no proficiency: the largest of the rules, never a sum
        return max([amt(r) for r in mine if not r["always"] and (r["abil"] is None or ab in r["abil"])] or [0])

    def bonus(ab: str, skill: str) -> int:   # with or without proficiency
        return sum(amt(r) for r in mine if r["always"] and (r["abil"] is None or ab in r["abil"] or skill in r["skills"]))

    skills = {}
    for k, s in got["skills"].items():
        mod = got["mods"][s["ab"]]
        skills[k] = mod + (2 * pb if k in EXP else pb if k in PROF else half(s["ab"])) + bonus(s["ab"], k)
    saves = {k: got["mods"][k] + (pb if s["prof"] else 0) + sum(amt(r) for r in mine if r["always"] and k in r["saves"]) for k, s in got["saves"].items()}
    return {"skills": skills, "saves": saves, "init": got["mods"]["dex"] + (pb if hare else half("dex")) + feats, "passive": 10 + skills["perception"],
            "str": got["mods"]["str"] + half("str") + bonus("str", ""), "int": got["mods"]["int"] + half("int") + bonus("int", ""), "arcana": skills["arcana"],
            "half": half, "bonus": bonus}

async def run(b, url: str) -> dict[str, Any]:
    page = await b.new_page(viewport={"width": 1300, "height": 900})
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)[:300]))
    await page.goto(url, wait_until="load", timeout=180000)
    await page.wait_for_function("typeof _initDone !== 'undefined' && _initDone === true", timeout=180000)
    await page.wait_for_timeout(2500)
    await page.evaluate("dismissIntro()")
    res: dict[str, Any] = {"errs": errs, "cases": {}}
    for label, how, cfg, _has, _hare in CASES:
        made = await page.evaluate(BUILD if how == "build" else TYPED, cfg)
        res["cases"][label] = (made["made"], await page.evaluate(READ, [PROF, EXP]))
    await page.context.close()
    return res

def judge(tag: str, res: dict[str, Any], orc: dict[str, Any]) -> tuple[set[str], set[str]]:
    """Print the checks of one build when tag is 'new'. Return the characters whose numbers are right, and the
    characters whose numbers are the same with and without their rules (a build with no rule gets those right too)."""
    right: set[str] = set()
    plain: set[str] = set()
    for label, _how, _cfg, has, hare in CASES:
        made, got = res["cases"][label]
        pb = orc["pb"].get(got["level"] or 0, 0)
        want = expected(got, orc, has, hare, pb)
        base = expected(got, orc, [], False, pb)
        if all(want[k] == base[k] for k in ("skills", "saves", "init", "passive", "str", "int", "arcana")):
            plain.add(label)
        bad = {k: (got["skills"][k]["tot"], v) for k, v in want["skills"].items() if got["skills"][k]["tot"] != v}
        bad_sv = {k: (got["saves"][k]["tot"], v) for k, v in want["saves"].items() if got["saves"][k]["tot"] != v}
        rolls = {r["label"]: r for r in got["rolls"]}
        roll_ok = (rolls.get("Strength check", {}).get("mod") == want["str"] and rolls.get("Intelligence check", {}).get("mod") == want["int"]
                   and rolls.get("Arcana", {}).get("mod", rolls.get("Arcana (INT)", {}).get("mod")) == want["arcana"]
                   and rolls.get("Intelligence save", {}).get("mod") == want["saves"]["int"])
        if made and got["pb"] == pb and not bad and not bad_sv and got["init"] == want["init"] and got["passive"] == want["passive"] and roll_ok:
            right.add(label)
        if tag != "new":
            continue
        check(f"new: {label}: the character exists and its bonus is {pb:+d}", made and got["pb"] == pb, (made, got["pb"], got["level"], got["classlevel"]))
        check(f"new: {label}: each of the 18 skills (half {want['half']('str'):+d} Strength, {want['half']('int'):+d} Intelligence, bonus {want['bonus']('int', ''):+d} Intelligence)",
              not bad, bad)
        check(f"new: {label}: each of the 6 saves", not bad_sv, bad_sv)
        check(f"new: {label}: initiative {want['init']:+d}", got["init"] == want["init"], (got["init"], got["initTitle"]))
        check(f"new: {label}: passive Perception {want['passive']}", got["passive"] == want["passive"], got["passive"])
        check(f"new: {label}: the dice roller adds the same to a plain Strength check, a plain Intelligence check, Arcana and the Intelligence save", roll_ok, got["rolls"])
        marks = sorted(k for k, s in got["skills"].items() if s["mark"])
        want_marks = sorted(k for k, s in got["skills"].items() if k not in PROF + EXP and want["half"](s["ab"]))
        check(f"new: {label}: the half mark is on {len(want_marks)} skills and on no skill with proficiency", marks == want_marks, (marks, want_marks))
        named = all(any(h in got["skills"][k][f] for h in has) for k in want_marks for f in ("title", "tip"))
        check(f"new: {label}: the number and the mark of such a skill name the feature", named, {k: got["skills"][k] for k in want_marks[:2]})
        adds = [r["name"] for r in orc["init"] if r["name"] in has and want["init"] != got["mods"]["dex"]]
        if adds:
            check(f"new: {label}: the hover text of initiative names {', '.join(adds)}", all(n in got["initTitle"] for n in adds), got["initTitle"])
    return right, plain

def px(v: str) -> float:
    m = re.fullmatch(r"([\d.]+)px", v or "")
    return float(m.group(1)) if m else -1.0

def rgb(hexcolor: str) -> str:
    h = hexcolor.lstrip("#")
    return "rgb(" + ", ".join(str(int(h[i:i + 2], 16)) for i in (0, 2, 4)) + ")" if re.fullmatch(r"[0-9a-fA-F]{6}", h) else ""

async def main():
    if not DATA_DIR.exists():
        print(f"no 5etools data at {DATA_DIR}")
        sys.exit(2)
    orc = oracle()
    async with async_playwright() as pw:
        b = await pw.chromium.launch(headless=True, args=["--mute-audio"])
        new, old = await run(b, URL), await run(b, prev_file())
        await b.close()
    check("new: no page error", not new["errs"], new["errs"])
    right, _ = judge("new", new, orc)
    check(f"new: each of the {len(CASES)} characters has the numbers of the rules", len(right) == len(CASES), sorted({c[0] for c in CASES} - right))
    old_right, plain = judge("prev", old, orc)
    check(f"prev: the {len(plain)} characters whose numbers no rule changes were right and each of the {len(CASES) - len(plain)} others was wrong (control)",
          old_right == plain and len(plain) < len(CASES) / 2, (sorted(old_right - plain), sorted(plain - old_right)))

    def case(label: str) -> dict[str, Any]:
        return new["cases"][label][1]

    lore = case("Human Bard 5, College of Lore")
    check("new: the half mark is drawn: the left half of the box, in the accent color",
          lore["box"] > 0 and abs(px(lore["markWidth"]) - lore["box"] / 2) <= 0.5 and lore["markFill"] == rgb(lore["accent"]),
          (lore["box"], lore["markWidth"], lore["markFill"], lore["accent"]))
    sub = next((r["sub"] for r in lore["rolls"] if r["label"] == "Strength check"), "")
    check("new: the roll of a plain check says where the extra comes from", "Jack of All Trades" in sub, lore["rolls"])
    multi = case("typed: Fighter 11 (Champion), Bard 2")
    check("new: Fighter 11 (Champion), Bard 2: two rules on one check do not add up (Athletics has proficiency, Acrobatics +3, Arcana +2 over the modifier)",
          multi["skills"]["acrobatics"]["tot"] - multi["mods"]["dex"] == 3 and multi["skills"]["arcana"]["tot"] - multi["mods"]["int"] == 2
          and multi["init"] - multi["mods"]["dex"] == 3, (multi["skills"]["acrobatics"], multi["skills"]["arcana"], multi["init"], multi["pb"]))
    hare = case("Harengon Bard 5")
    check("new: Harengon Bard 5: initiative adds the whole bonus and no half on top", hare["init"] - hare["mods"]["dex"] == orc["pb"][5]
          and "Hare-Trigger" in hare["initTitle"], (hare["init"], hare["mods"]["dex"], hare["initTitle"]))
    many = case("Human Warlock 10, The Many")
    pb10, sk, md = orc["pb"][10], many["skills"], many["mods"]
    check(f"new: Warlock 10, The Many: History has proficiency and the bonus ({pb10 + pb10 // 2:+d}), Arcana and Perception have the bonus ({pb10 // 2:+d}), Insight has nothing",
          sk["history"]["tot"] - md["int"] == pb10 + pb10 // 2 and sk["arcana"]["tot"] - md["int"] == pb10 // 2
          and sk["perception"]["tot"] - md["wis"] == pb10 // 2 and sk["insight"]["tot"] == md["wis"], (sk["history"], sk["arcana"], sk["perception"], sk["insight"]))
    sub = next((r["sub"] for r in many["rolls"] if r["label"] == "Intelligence check"), "")
    check("new: Warlock 10, The Many: the numbers and the roll name Groupthink, and no skill has the half mark",
          all(MANY in t for t in (sk["history"]["title"], sk["arcana"]["title"], sk["perception"]["title"], many["saves"]["int"]["title"], sub))
          and not any(s["mark"] for s in sk.values()) and MANY not in sk["insight"]["title"] and MANY not in many["saves"]["wis"]["title"],
          (sk["history"]["title"], sk["arcana"]["title"], many["saves"]["int"]["title"], sub))
    both = case("typed: Warlock 10 (The Many), Bard 2")
    check("new: Warlock 10 (The Many), Bard 2: Arcana has the half of Jack of All Trades and the Groupthink bonus (+4), Insight has the half (+2)",
          both["skills"]["arcana"]["tot"] - both["mods"]["int"] == 4 and both["skills"]["insight"]["tot"] - both["mods"]["wis"] == 2 and both["pb"] == orc["pb"][12],
          (both["skills"]["arcana"], both["skills"]["insight"], both["pb"]))
    swash, low = case("Human Rogue 3, Swashbuckler"), case("Human Rogue 3, Swashbuckler, Charisma 8")
    check("new: Swashbuckler 3: initiative is the Dexterity modifier and the Charisma modifier, and a Charisma modifier below 0 adds nothing",
          swash["mods"]["cha"] > 0 and swash["init"] == swash["mods"]["dex"] + swash["mods"]["cha"] and low["mods"]["cha"] < 0 and low["init"] == low["mods"]["dex"]
          and low["initTitle"] == "", (swash["init"], swash["mods"], low["init"], low["mods"], low["initTitle"]))
    watch = case("Harengon Paladin 7, Oath of the Watchers")
    check("new: Harengon Paladin 7, Oath of the Watchers: Hare-Trigger and Aura of the Sentinel each add the bonus",
          watch["init"] - watch["mods"]["dex"] == 2 * orc["pb"][7], (watch["init"], watch["mods"]["dex"], watch["initTitle"]))
    for where, owners in (("5etools", half_owners_5etools()), ("the page", half_owners_page())):
        check(f"data: each text of {where} that halves the proficiency bonus belongs to a known rule ({len(owners)} owners)",
              bool(owners) and owners <= set(KNOWN), sorted(owners - set(KNOWN)))
    for where, owners in (("5etools", half_owners_5etools(INIT)), ("the page", half_owners_page(INIT))):
        check(f"data: each text of {where} that gives a bonus to initiative belongs to a known rule ({len(owners)} owners)",
              bool(owners) and owners <= set(KNOWN_INIT), sorted(owners - set(KNOWN_INIT)))
    print(f"{'FAILED: ' + str(len(fails)) if fails else 'all passed'}")
    sys.exit(1 if fails else 0)

asyncio.run(main())
