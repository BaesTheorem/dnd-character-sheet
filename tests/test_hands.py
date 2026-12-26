"""Main hand and off hand (2.197.0): the pickers on the Attacks card and the two-weapon fighting math.
The oracle is the 2014 weapon data of 5etools (damage die, damage type, the light and two-handed properties) and the
PHB rules that the checks name: the bonus attack adds no ability modifier unless it is negative, the Two-Weapon
Fighting style adds it, Dueling needs "no other weapons", Dual Wielder gives +1 AC and drops the light requirement.
The last release (PREV) must have no pickers, so a check that cannot fail is caught.
Needs the 5etools data (~/My Drive/5etools/data or FIVETOOLS_DATA), `pip install playwright`, `playwright install chromium`.
Usage: python3 tests/test_hands.py"""
import asyncio
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
URL = (ROOT / "index.html").as_uri()
DATA = Path(os.environ.get("FIVETOOLS_DATA", Path.home() / "My Drive/5etools/data"))
PREV = "bd3be11"   # 2.196.1, the last build with no hand pickers
TYPES = {"P": "piercing", "S": "slashing", "B": "bludgeoning"}
fails = []

def check(label, cond, extra: object = ""):
    print(("PASS " if cond else "FAIL ") + label + ((" :: " + str(extra)) if extra and not cond else ""))
    if not cond:
        fails.append(label)

def weapons():
    """name -> {die, type, light, twoH} for the PHB weapons the test uses."""
    out = {}
    for it in json.loads((DATA / "items-base.json").read_text(encoding="utf-8"))["baseitem"]:
        if it.get("source") == "PHB" and it.get("dmg1"):
            props = [p if isinstance(p, str) else p.get("uid", "") for p in it.get("property", [])]
            props = [p.split("|")[0] for p in props]
            out[it["name"]] = {"die": it["dmg1"], "type": TYPES.get(it.get("dmgType"), ""), "light": "L" in props, "twoH": "2H" in props}
    return out

def prev_file():
    out = Path(tempfile.gettempdir()) / f"sheet-{PREV}.html"
    if not out.exists():
        out.write_bytes(subprocess.run(["git", "show", f"{PREV}:index.html"], cwd=ROOT, capture_output=True, check=True).stdout)
    return out.as_uri()

def dmg(w, mod):
    return w["die"] + (f"+{mod}" if mod > 0 else str(mod) if mod < 0 else "") + " " + w["type"]

SETUP = """([str, dex]) => { document.getElementById('classlevel').value = 'Fighter 5';
  genMode = 'manual'; ['str','dex','con','int','wis','cha'].forEach((k, i) => { manualScores[k] = [str, dex, 10, 10, 10, 10][i]; });
  compute(); return [finalScore('str'), finalScore('dex')]; }"""
ADD = """async ([name, qty]) => { addInvItem(name); let i = -1;
  for(let k = 0; k < NINV; k++){ const n = document.getElementById('invname-' + k); if(n && n.value === name) i = k; }
  document.getElementById('invqty-' + i).value = String(qty); compute();
  document.getElementById('invequip-' + i).click(); await new Promise(r => setTimeout(r, 150)); return i; }"""
EQUIP = """async name => { for(let k = 0; k < NINV; k++){ const n = document.getElementById('invname-' + k);
  if(n && n.value === name){ document.getElementById('invequip-' + k).click(); await new Promise(r => setTimeout(r, 150)); } } }"""
HAND = """async ([k, v]) => { const s = document.getElementById('hand-' + k); s.value = v;
  s.dispatchEvent(new Event('change', {bubbles: true})); await new Promise(r => setTimeout(r, 150)); return s.value; }"""
FEAT = "t => { document.getElementById('features').value = t; compute(); }"
SNAP = """() => { const rows = {}; for(let i = 0; i < NATTACKS; i++){ const n = document.getElementById('atkname-' + i); if(n && n.value)
    rows[n.value] = [document.getElementById('atkbonus-' + i).value, document.getElementById('atkdmg-' + i).value, document.getElementById('atkdmg-' + i).dataset.thrown || '']; }
  const opt = id => [...document.getElementById(id).options].map(o => o.value);
  return { rows, shown: document.getElementById('hands-row').style.display !== 'none', main: opt('hand-main'), off: opt('hand-off'),
    offDisabled: document.getElementById('hand-off').disabled, offEmpty: (document.getElementById('hand-off').options[0] || {}).textContent || '',
    hint: document.getElementById('hands-hint').textContent, ac: document.getElementById('ac-calc').textContent,
    bonus: [...document.querySelectorAll('#action-econ .ae-col')].filter(c => /Bonus/.test(c.querySelector('h3').textContent)).map(c => c.textContent).join(''),
    hands: JSON.parse(JSON.stringify(hands)) }; }"""

async def boot(browser, url=URL):
    ctx = await browser.new_context(viewport={"width": 1300, "height": 900})
    page = await ctx.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)[:300]))
    await page.goto(url)
    await page.wait_for_function("typeof _initDone !== 'undefined' && _initDone === true", timeout=120000)
    await page.evaluate("dismissIntro()")
    return ctx, page, errs

async def run(browser):
    W = weapons()
    ss, dg, rp, gs = W["Shortsword"], W["Dagger"], W["Rapier"], W["Greatsword"]
    check("oracle: shortsword and dagger are light, rapier is not, greatsword is two-handed",
          ss["light"] and dg["light"] and not rp["light"] and gs["twoH"], W)
    ctx, page, errs = await boot(browser)
    check("the test can set the ability scores", await page.evaluate(SETUP, [16, 14]) == [16, 14])
    s = await page.evaluate(SNAP)
    check("no equipped weapon: the pickers are hidden", not s["shown"], s)
    await page.evaluate(ADD, ["Shortsword", 1])
    s = await page.evaluate(SNAP)
    check("one shortsword: the pickers show, and the main hand offers it", s["shown"] and "Shortsword" in s["main"], s)
    await page.evaluate(HAND, ["main", "Shortsword"])
    s = await page.evaluate(SNAP)
    check("one shortsword in the main hand: the off hand cannot hold the same one", "Shortsword" not in s["off"], s["off"])
    await page.evaluate("() => { for(let k = 0; k < NINV; k++){ const n = document.getElementById('invname-' + k); if(n && n.value === 'Shortsword') document.getElementById('invqty-' + k).value = '2'; } compute(); }")
    await page.evaluate(HAND, ["off", "Shortsword"])
    s = await page.evaluate(SNAP)
    off = s["rows"].get("Shortsword (off hand)")
    check("two shortswords: the off-hand row has the attack bonus and no ability modifier on damage (Str 16, PB +3)",
          off is not None and off[0] == "+6" and off[1] == dmg(ss, 0), s["rows"])
    check("the main-hand row keeps the modifier", s["rows"].get("Shortsword", ["", ""])[1] == dmg(ss, 3), s["rows"])
    check("the Bonus Action list names the off-hand attack", "Off-hand attack: Shortsword" in s["bonus"], s["bonus"])
    await page.evaluate(FEAT, "Fighting Style: Two-Weapon Fighting. text")
    s = await page.evaluate(SNAP)
    check("Two-Weapon Fighting style: the off-hand damage adds the modifier", s["rows"]["Shortsword (off hand)"][1] == dmg(ss, 3), s["rows"])
    await page.evaluate(FEAT, "Fighting Style: Dueling. text")
    s = await page.evaluate(SNAP)
    check("Dueling gives nothing while the off hand holds a weapon",
          s["rows"]["Shortsword"][1] == dmg(ss, 3) and s["rows"]["Shortsword (off hand)"][1] == dmg(ss, 0), s["rows"])
    await page.evaluate(HAND, ["off", ""])
    s = await page.evaluate(SNAP)
    check("off hand empty: the row goes, and Dueling adds 2", "Shortsword (off hand)" not in s["rows"] and s["rows"]["Shortsword"][1] == dmg(ss, 5), s["rows"])
    check("off hand empty: no off-hand bonus action", "Off-hand attack" not in s["bonus"], s["bonus"])
    await page.evaluate(FEAT, "")
    await page.evaluate(SETUP, [8, 8])
    await page.evaluate(HAND, ["off", "Shortsword"])
    s = await page.evaluate(SNAP)
    check("a negative modifier stays on the off-hand damage (Str 8, Dex 8)", s["rows"]["Shortsword (off hand)"][1] == dmg(ss, -1), s["rows"])
    await page.evaluate(SETUP, [16, 14])
    # a second weapon, a thrown one
    await page.evaluate(ADD, ["Dagger", 1])
    await page.evaluate(HAND, ["off", "Dagger"])
    s = await page.evaluate(SNAP)
    d = s["rows"].get("Dagger (off hand)", ["", "", ""])
    check("dagger in the off hand: its own row, and one off-hand row only",
          d[1].startswith(dmg(dg, 0)) and "Shortsword (off hand)" not in s["rows"], s["rows"])
    check("the throw of the off-hand dagger has no modifier", d[2].startswith(dmg(dg, 0) + ","), d)
    check("the plain Dagger row stays, with the modifier", s["rows"].get("Dagger", ["", ""])[1].startswith(dmg(dg, 3)), s["rows"])
    # save and load
    await page.evaluate("() => { const d = collect(); applyAll(d); compute(); }")
    s2 = await page.evaluate(SNAP)
    check("after a load: the hands and the rows are the same", s2["rows"] == s["rows"] and s2["hands"] == {"main": "Shortsword", "off": "Dagger"}, s2)
    # unequip and equip again
    await page.evaluate(EQUIP, "Dagger")
    s = await page.evaluate(SNAP)
    check("the off-hand weapon unequipped: no off-hand row", not any("off hand" in k for k in s["rows"]), s["rows"])
    await page.evaluate(EQUIP, "Dagger")
    s = await page.evaluate(SNAP)
    check("equipped again: the weapon is back in the off hand", "Dagger (off hand)" in s["rows"], s["rows"])
    # Dual Wielder
    await page.evaluate(ADD, ["Rapier", 1])
    await page.evaluate(HAND, ["main", "Rapier"])
    s = await page.evaluate(SNAP)
    ac0 = int(s["ac"])
    check("rapier and dagger with no feat: the hint asks for light weapons, and no bonus action shows",
          "light" in s["hint"] and "Off-hand attack" not in s["bonus"], s)
    await page.evaluate(FEAT, "Dual Wielder. text")
    s = await page.evaluate(SNAP)
    check("Dual Wielder: +1 AC and the bonus action", int(s["ac"]) == ac0 + 1 and "Off-hand attack: Dagger" in s["bonus"], s)
    await page.evaluate(HAND, ["off", ""])
    s = await page.evaluate(SNAP)
    check("Dual Wielder with an empty off hand: no AC bonus", int(s["ac"]) == ac0, s["ac"])
    # two-handed
    await page.evaluate(HAND, ["off", "Dagger"])
    await page.evaluate(ADD, ["Greatsword", 1])
    await page.evaluate(HAND, ["main", "Greatsword"])
    s = await page.evaluate(SNAP)
    check("a two-handed weapon in the main hand: the off hand is closed and its row is gone",
          s["offDisabled"] and s["offEmpty"] == "Two-handed weapon" and not any("off hand" in k for k in s["rows"]) and s["hands"]["off"] == "", s)
    check("no page error", not errs, errs)
    await ctx.close()
    ctx, page, errs = await boot(browser, prev_file())
    check("control: the last release has no hand pickers", await page.evaluate("() => !document.getElementById('hand-main') && typeof effHands === 'undefined'"))
    await ctx.close()

PREV_DUP = "a74fdb1"   # 2.205.1, the last build where two rows of one weapon shared one Equip state
DUP = """async () => { document.getElementById('classlevel').value = 'Fighter 5'; compute();
  addInvItem('Dagger'); addInvItem('Handaxe'); let a=-1,b=-1;
  for(let k=0;k<NINV;k++){ const n=document.getElementById('invname-'+k); if(n.value==='Dagger') a=k; if(n.value==='Handaxe') b=k; }
  const n=document.getElementById('invname-'+b); n.value='Dagger'; n.dispatchEvent(new Event('input',{bubbles:true})); n.dispatchEvent(new Event('change',{bubbles:true}));
  const w=()=>new Promise(r=>setTimeout(r,200)), st=()=>[document.getElementById('invequip-'+a).checked, document.getElementById('invequip-'+b).checked, [...Array(NATTACKS).keys()].filter(i=>document.getElementById('atkname-'+i).value==='Dagger').length], out=[];
  await w(); out.push(st());
  document.getElementById('invequip-'+a).click(); await w(); out.push(st());
  document.getElementById('invequip-'+b).click(); await w(); out.push(st());
  document.getElementById('invequip-'+a).click(); await w(); out.push(st());
  const d=collect(); applyAll(d); compute(); await w(); out.push(st());
  document.getElementById('invequip-'+b).click(); await w(); out.push(st());
  return out; }"""

async def dup_rows(browser):
    """Two inventory rows of the same weapon: each has its own Equip box, and the Attacks row stays while one is equipped."""
    want = [[False, False, 0], [True, False, 1], [True, True, 1], [False, True, 1], [False, True, 1], [False, False, 0]]
    ctx, page, errs = await boot(browser)
    got = await page.evaluate(DUP)
    check("two rows of one weapon: each Equip box is its own (equip A, equip B, clear A, save and load, clear B)", got == want and not errs, (got, errs))
    await ctx.close()
    out = Path(tempfile.gettempdir()) / f"sheet-{PREV_DUP}.html"
    if not out.exists():
        out.write_bytes(prev_bytes(PREV_DUP))
    ctx, page, errs = await boot(browser, out.as_uri())
    old = await page.evaluate(DUP)
    check("control: 2.205.1 changes both boxes together", old[1][:2] == [True, True], old)
    await ctx.close()

def prev_bytes(rev):
    return subprocess.run(["git", "show", f"{rev}:index.html"], cwd=ROOT, capture_output=True, check=True).stdout

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--mute-audio"])
        await run(b)
        await dup_rows(b)
        await b.close()
    print("FAILED: " + ", ".join(fails) if fails else "all passed")
    sys.exit(1 if fails else 0)

if __name__ == "__main__":
    asyncio.run(main())
