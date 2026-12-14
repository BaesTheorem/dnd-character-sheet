"""Limited Features counts, false limited-use rows and false Defenses chips (2.197.1).
Three faults, found while building a Lore bard at level 7:
  1. counts: the Bardic Inspiration and Divine Sense rows kept the Charisma modifier of the moment of the build, so an
     Ability Score Improvement chosen after it did not change the count.
  2. rows: the word scan of feature text gave a row to features with no uses ("prepare each day" read as a daily
     recharge; Font of Inspiration and other features that only name a rest).
  3. defenses: Countercharm and Zealous Presence showed as standing advantages, but each lasts one round after an action.
The feature texts come from the page's own class data (the 2014 class files of 5etools, baked). Each new check must
FAIL on the release before the fix (PREV), and each positive control must pass on both builds.
Needs `pip install playwright` and `playwright install chromium`.
Usage: python3 tests/test_limited.py"""
import asyncio
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
URL = (ROOT / "index.html").as_uri()
PREV = "88bfc65"   # 2.197.0, the last build with the three faults
fails = []

FALSE_ROWS = ["Font of Inspiration", "Sorcerous Restoration", "Weapon Bond", "Ranger's Companion",
              "Infuse Item", "Tales from Beyond", "Medic", "Divine Domain", "Sacred Oath", "Circle Spells"]
REAL_ROWS = ["Divine Intervention", "Tides of Chaos", "Stroke of Luck"]   # controls: real limited-use features keep their row
FALSE_DEFS = ["Countercharm", "Zealous Presence"]
REAL_DEFS = ["Danger Sense", "Steel Will", "Feral Instinct"]               # controls: standing advantages keep their chip

def check(label, cond, extra: object = ""):
    print(("PASS " if cond else "FAIL ") + label + ((" :: " + str(extra)) if extra and not cond else ""))
    if not cond:
        fails.append(label)

def prev_file():
    out = Path(tempfile.gettempdir()) / f"sheet-{PREV}.html"
    if not out.exists():
        out.write_bytes(subprocess.run(["git", "show", f"{PREV}:index.html"], cwd=ROOT, capture_output=True, check=True).stdout)
    return out.as_uri()

COUNTS = """async () => {
  dismissIntro(); const out = {};
  for(const [cls, lvl, name] of [["Bard", 5, "Bardic Inspiration"], ["Paladin", 3, "Divine Sense"]]){
    document.getElementById('classlevel').value = cls + ' ' + lvl; genMode = 'manual';
    manualScores = {str:'10', dex:'10', con:'10', int:'10', wis:'10', cha:'12'}; compute();
    fillLimitedFeatures(cls, lvl, null);
    const before = document.getElementById('lfmax-' + lfIndexByName(name)).value;
    manualScores.cha = '18'; compute();
    const i = lfIndexByName(name); out[name] = [before, i < 0 ? null : document.getElementById('lfmax-' + i).value];
    clearLfRow(i); }
  return out; }"""

FEAT = """name => { const all = (DATA.classes||[]).flatMap(c => (c.features||[]).concat((c.subclasses||[]).flatMap(s => s.features||[])));
  const f = all.find(x => x.name === name); return f ? f.text : null; }"""

ROWS = """async ([name, text, stale]) => {
  document.getElementById('classlevel').value = 'Fighter 1';
  for(let i = 0; i < NLIMITED; i++) clearLfRow(i);
  if(stale) addLimitedRow(name, '', 'SR', '');                               // a row that an older build wrote
  document.getElementById('features').value = name + ' (Test 1). ' + text;
  refreshLimitedFeatures(); return lfIndexByName(name) >= 0; }"""

async def run(b, url, tag) -> dict[str, Any]:
    page = await (await b.new_context(viewport={"width": 1300, "height": 900})).new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)[:200]))
    await page.goto(url, wait_until="load", timeout=180000)
    await page.wait_for_function("typeof _initDone !== 'undefined' && _initDone === true", timeout=180000)
    await page.wait_for_timeout(2500)
    res: dict[str, Any] = {"errs": errs}
    res["counts"] = await page.evaluate(COUNTS)
    texts = {n: await page.evaluate(FEAT, n) for n in FALSE_ROWS + REAL_ROWS + FALSE_DEFS + REAL_DEFS}
    missing = [n for n, t in texts.items() if not t]
    check(f"{tag}: every feature text is in the class data", not missing, missing)
    res["rows"] = {n: await page.evaluate(ROWS, [n, texts[n] or "", False]) for n in FALSE_ROWS + REAL_ROWS}
    res["stale"] = {n: await page.evaluate(ROWS, [n, texts[n] or "", True]) for n in FALSE_ROWS}
    res["defs"] = {n: await page.evaluate("t => scanDefenses(t).filter(l => /^(Adv|Disadv)\\./.test(l))", texts[n] or "") for n in FALSE_DEFS + REAL_DEFS}
    await page.context.close()
    return res

async def main():
    async with async_playwright() as pw:
        b = await pw.chromium.launch(headless=True)
        new, old = await run(b, URL, "new"), await run(b, prev_file(), "prev")
        await b.close()
    check("new: no page error", not new["errs"], new["errs"])
    for name, (before, after) in new["counts"].items():
        check(f"new: {name} count follows Charisma 12 -> 18 (1 -> 4 or 2 -> 5)", after == str(int(before) + 3), (before, after))
    check("prev: a count frozen at the build (control, must fail there)",
          any(a != str(int(b0) + 3) for b0, a in old["counts"].values()), old["counts"])
    for n in FALSE_ROWS:
        check(f"new: no row for {n}", not new["rows"][n])
        check(f"new: an old row of {n} is removed", not new["stale"][n])
    check("prev: false rows (control, must fail there)", sum(old["rows"][n] for n in FALSE_ROWS) >= 5,
          [n for n in FALSE_ROWS if old["rows"][n]])
    for n in REAL_ROWS:
        check(f"both: {n} keeps its row (positive control)", new["rows"][n] and old["rows"][n])
    for n in FALSE_DEFS:
        check(f"new: no Defenses advantage from {n}", not new["defs"][n], new["defs"][n])
    check("prev: Countercharm chip (control, must fail there)", bool(old["defs"]["Countercharm"]))
    for n in REAL_DEFS:
        check(f"both: {n} keeps its chip (positive control)", bool(new["defs"][n]) and bool(old["defs"][n]))
    print(f"{'FAILED: ' + str(len(fails)) if fails else 'all passed'}")
    sys.exit(1 if fails else 0)

asyncio.run(main())
