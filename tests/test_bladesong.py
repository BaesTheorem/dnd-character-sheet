"""Bladesong and Rage on and off (2.205.0, 2.206.0): the chip in the Conditions box, the phone badge and what the sheet adds while it runs.
The oracle is the 2014 Bladesong and Song of Victory text of 5etools (class-wizard.json, source TCE): each number that a
check uses is read from that text first. The last release (PREV) must show no control, so a check that cannot fail is caught.
Needs the 5etools data (~/My Drive/5etools/data or FIVETOOLS_DATA), `pip install playwright`, `playwright install chromium`.
Usage: python3 tests/test_bladesong.py"""
import asyncio
import json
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
PREV = "592a8c3"   # 2.204.1, the last build with no Bladesong control
fails = []

def check(label, cond, extra: object = ""):
    print(("PASS " if cond else "FAIL ") + label + ((" :: " + str(extra)) if extra and not cond else ""))
    if not cond:
        fails.append(label)

def rule():
    """The rule numbers, from the TCE text: {speed, min, skill, uses_pb, sov_level, feature text}."""
    feats = json.loads((DATA / "class/class-wizard.json").read_text(encoding="utf-8"))["subclassFeature"]
    get = lambda n: next(f for f in feats if f["name"] == n and f["source"] == "TCE" and f.get("subclassShortName") == "Bladesinging")
    bs, sov = get("Bladesong"), get("Song of Victory")
    t = re.sub(r"\{@\w+ ([^}|]+)[^}]*\}", r"\1", json.dumps(bs["entries"]))
    return {"speed": int(re.search(r"walking speed increases by (\d+) feet", t).group(1)),
            "min": int(re.search(r"bonus to your AC equal to your Intelligence modifier \(minimum of \+(\d+)\)", t).group(1)),
            "skill": re.search(r"advantage on Dexterity \((\w+)\) checks", t).group(1).lower(),
            "uses_pb": "number of times equal to your proficiency bonus" in t, "conc": "maintain concentration" in t,
            "stops": all(w in t for w in ("medium or heavy armor", "shield", "incapacitated")),
            "sov_level": sov["level"], "sov_melee": "melee weapon attacks while your Bladesong is active" in json.dumps(sov["entries"])}

def prev_file(rev=PREV):
    out = Path(tempfile.gettempdir()) / f"sheet-{rev}.html"
    if not out.exists():
        out.write_bytes(subprocess.run(["git", "show", f"{rev}:index.html"], cwd=ROOT, capture_output=True, check=True).stdout)
    return out.as_uri()

PREV_RAGE = "63224c3"   # 2.205.2: no Rage control, and the Acrobatics chip of the Bladesong shows while it is off

def flat(e):
    """The plain text of a 5etools entry list."""
    if isinstance(e, str):
        return re.sub(r"\{@\w+ ([^}|]+)[^}]*\}", r"\1", e)
    if isinstance(e, list):
        return " ".join(flat(x) for x in e)
    return flat(e.get("items") or e.get("entries") or "") if isinstance(e, dict) else ""

def texts():
    """The Bladesong and Rage feature texts, and the Rage Damage of barbarian level 9, from the 2014 data."""
    w = json.loads((DATA / "class/class-wizard.json").read_text(encoding="utf-8"))["subclassFeature"]
    b = json.loads((DATA / "class/class-barbarian.json").read_text(encoding="utf-8"))
    bs = next(f for f in w if f["name"] == "Bladesong" and f["source"] == "TCE")
    rg = next(f for f in b["classFeature"] if f["name"] == "Rage" and f["source"] == "PHB")
    cls = next(c for c in b["class"] if c["source"] == "PHB")
    grp = next(g for g in cls["classTableGroups"] if "Rage Damage" in g["colLabels"])
    return {"bs": flat(bs["entries"]), "rage": flat(rg["entries"]), "dmg9": grp["rows"][8][grp["colLabels"].index("Rage Damage")]["value"]}

RSETUP = """([text, uses]) => { document.getElementById('classlevel').value = 'Barbarian 9';
  genMode = 'manual'; ['str','dex','con','int','wis','cha'].forEach((k, i) => { manualScores[k] = [16, 10, 14, 10, 10, 10][i]; });
  speedBase = 30; document.getElementById('hpcur').value = '40'; document.getElementById('features').value = 'Rage. ' + text;
  growLimTo(2); document.getElementById('lfname-0').value = 'Rage'; document.getElementById('lfmax-0').value = String(uses);
  document.getElementById('lfrec-0').value = 'Long Rest'; document.getElementById('lfused-0').value = ''; compute(); }"""
RSNAP = """() => { const rows = {}; for(let i = 0; i < NATTACKS; i++){ const n = document.getElementById('atkname-' + i); if(n && n.value) rows[n.value] = document.getElementById('atkdmg-' + i).value; }
  const b = document.querySelector('#cond-active [data-tog=rage]'), mk = id => { const m = document.querySelector('#' + id + ' > .advmark'); return m ? m.title : ''; };
  return { chip: b ? b.textContent.trim() : null, pressed: b ? b.getAttribute('aria-pressed') : null, ath: mk('sktot-athletics'), sv: mk('savetot-str'), dexsv: mk('savetot-dex'),
    def: document.getElementById('def-chips').textContent, used: document.getElementById('lfused-' + lfIndexByName('Rage')).value, rows, conc: concSpell,
    undo: (document.querySelector('#undo-bar .undo-msg') || {}).textContent || '', saved: collect().rage }; }"""
RCLICK = "async () => { document.querySelector('#cond-active [data-tog=rage]').click(); await new Promise(r => setTimeout(r, 200)); }"
RASK = """async pick => { document.querySelector('#cond-active [data-tog=rage]').click(); await new Promise(r => setTimeout(r, 200));
  const m = document.getElementById('tog-modal'), text = m ? m.textContent : ''; if(m && pick) document.getElementById('tog-' + pick).click();
  await new Promise(r => setTimeout(r, 250)); return {text, on: togOn('rage'), active: rageActive()}; }"""

async def rage(br):
    X = texts(); d = X["dmg9"]
    check("oracle: the PHB Rage text gives each rule", all(p in X["rage"] for p in ("advantage on Strength checks and Strength saving throws", "melee weapon attack using Strength",
          "resistance to bludgeoning, piercing, and slashing", "aren't wearing heavy armor", "can't cast them or concentrate on them", "knocked unconscious")) and d == 3, X["rage"][:200])
    page, _ = await boot(br, prev_file(PREV_RAGE))
    await page.evaluate(RSETUP, [X["rage"], 4])
    old_marks = await page.evaluate("!!document.querySelector('#sktot-athletics > .advmark')")
    check("control: 2.205.2 has no Rage control and marks Athletics at all times", old_marks and await page.evaluate("document.querySelector('[data-tog=rage]') === null && document.querySelector('[data-rage]') === null"))
    await page.evaluate("([t]) => { document.getElementById('classlevel').value = 'Wizard (Bladesinging) 6'; document.getElementById('features').value = 'Bladesong. ' + t; compute(); }", [X["bs"]])
    check("control: 2.205.2 shows the Acrobatics chip while the Bladesong is off", "Acrobatics" in await page.evaluate("document.getElementById('def-chips').textContent"))
    await page.context.close()

    page, errs = await boot(br)
    await page.evaluate("([t]) => { document.getElementById('classlevel').value = 'Wizard (Bladesinging) 6'; speedBase = 30; document.getElementById('hpcur').value = '20'; document.getElementById('features').value = 'Bladesong. ' + t; compute(); }", [X["bs"]])
    c0 = await page.evaluate("document.getElementById('def-chips').textContent")
    await page.evaluate(CLICK)
    c1 = await page.evaluate("[document.getElementById('def-chips').textContent, (document.querySelector('#sktot-acrobatics > .advmark') || {}).title || '']")
    check("Bladesong off: no Acrobatics chip in Defenses", "Acrobatics" not in c0, c0)
    check("Bladesong on: the mark is on the Acrobatics line", "Bladesong" in c1[1], c1)
    await page.evaluate(CLICK)

    await page.evaluate(RSETUP, [X["rage"], 4]); await page.evaluate(ADD, "Greataxe"); await page.evaluate(ADD, "Longbow")
    off = await page.evaluate(RSNAP)
    check("Rage off: a start chip, no marks, no resistance chip", off["chip"] == "Start Rage" and not off["ath"] and not off["sv"] and "ludgeoning" not in off["def"], off)
    check("Rage off: the melee row names the Rage Damage", off["rows"].get("Greataxe", "").startswith("1d12+3 slashing") and f"+{d} raging" in off["rows"]["Greataxe"] and "raging" not in off["rows"].get("Longbow", ""), off["rows"])
    await page.evaluate("() => { concSpell = 'Haste'; compute(); }")
    await page.evaluate(RCLICK); on = await page.evaluate(RSNAP)
    check("Rage on: advantage on Athletics and the Strength save, not on the Dexterity save", "Rage" in on["ath"] and "Rage" in on["sv"] and not on["dexsv"], on)
    check("Rage on: Rage Damage in the melee number, not on the bow", on["rows"].get("Greataxe", "").startswith(f"1d12+{3 + d} slashing") and "raging" not in on["rows"]["Greataxe"] and on["rows"].get("Longbow") == off["rows"].get("Longbow"), on["rows"])
    check("Rage on: resistance chip, one use spent, concentration ended, state saved", "ludgeoning" in on["def"] and on["used"] == "1" and on["conc"] == "" and on["saved"] is True, on)
    await page.evaluate("() => { document.getElementById('cond-stunned').checked = true; compute(); }"); st = await page.evaluate(RSNAP)
    check("Stunned does not end the Rage", st["pressed"] == "true", st)
    await page.evaluate("() => { document.getElementById('cond-stunned').checked = false; document.getElementById('cond-unconscious').checked = true; compute(); }"); un = await page.evaluate(RSNAP)
    check("Unconscious ends the Rage, with Undo", un["pressed"] == "false" and "Ended Rage (Unconscious)" in un["undo"], un)
    await page.evaluate("() => { document.getElementById('cond-unconscious').checked = false; compute(); }")
    await page.evaluate(RCLICK); await page.evaluate("() => { document.getElementById('hp-delta').value = '99'; applyHpDelta(false); }"); z = await page.evaluate(RSNAP)
    check("0 hit points ends the Rage", z["pressed"] == "false" and "Ended Rage (0 hit points)" in z["undo"], z)
    await page.evaluate("() => { document.getElementById('hpcur').value = '40'; compute(); }")
    await page.evaluate(RCLICK); await page.evaluate(RCLICK); end = await page.evaluate(RSNAP)
    check("end: marks, damage and chip go back", not end["ath"] and "ludgeoning" not in end["def"] and end["rows"].get("Greataxe") == off["rows"].get("Greataxe") and end["saved"] is None, end)
    await page.evaluate(ADD, "Plate Armor"); await page.wait_for_timeout(300)
    armor = await page.evaluate("""() => { const a = document.getElementById('armorsel'); a.value = "Plate Armor"; a.dispatchEvent(new Event('change', {bubbles: true}));
      document.getElementById('lfused-' + lfIndexByName('Rage')).value = ''; compute(); return a.value; }""")
    still = await page.evaluate(RSNAP)
    check("heavy armor does not end a Rage by itself, and nothing runs now", still["pressed"] == "false", still)
    q = await page.evaluate(RASK, "no")
    check("heavy armor: the sheet asks, and Cancel leaves it off", armor == "Plate Armor" and "heavy armor" in q["text"] and not q["on"], (armor, q))
    q = await page.evaluate(RASK, "yes"); await page.evaluate("compute()"); pl = await page.evaluate(RSNAP)
    check("Start it anyway: the Rage runs in the armor", q["on"] and q["active"] and pl["pressed"] == "true" and "Rage" in pl["ath"], (q, pl))
    check("no page error (rage)", not errs, errs)
    await page.context.close()


SETUP = """([lvl, int_]) => { document.getElementById('classlevel').value = 'Wizard (Bladesinging) ' + lvl;
  genMode = 'manual'; ['str','dex','con','int','wis','cha'].forEach((k, i) => { manualScores[k] = [10, 14, 10, int_, 10, 10][i]; });
  speedBase = 30; document.getElementById('hpcur').value = '20';
  document.getElementById('features').value = 'Bladesong. You can invoke a secret elven magic.' + (lvl >= 14 ? '\\n\\nSong of Victory. Melee damage.' : '');
  growLimTo(2); const i = 0; document.getElementById('lfname-' + i).value = 'Bladesong'; document.getElementById('lfmax-' + i).value = '2';
  document.getElementById('lfrec-' + i).value = 'Long Rest'; document.getElementById('lfused-' + i).value = '';
  compute(); return modOf('int'); }"""
ADD = """async name => { addInvItem(name); let i = -1;
  for(let k = 0; k < NINV; k++){ const n = document.getElementById('invname-' + k); if(n && n.value === name) i = k; }
  compute(); document.getElementById('invequip-' + i).click(); await new Promise(r => setTimeout(r, 200)); return i; }"""
SNAP = """() => { const rows = {}; for(let i = 0; i < NATTACKS; i++){ const n = document.getElementById('atkname-' + i); if(n && n.value) rows[n.value] = document.getElementById('atkdmg-' + i).value; }
  const b = document.querySelector('#cond-active [data-tog=bladesong]'), mk = document.querySelector('#sktot-acrobatics > .advmark');
  return { chip: b ? b.textContent.trim() : null, pressed: b ? b.getAttribute('aria-pressed') : null, ac: document.getElementById('ac-calc').textContent,
    speed: document.getElementById('speed').value, adv: mk ? mk.title : '', used: document.getElementById('lfused-' + lfIndexByName('Bladesong')).value,
    rows, saved: collect().bladesong === true, status: document.getElementById('status').textContent, undo: (document.querySelector('#undo-bar .undo-msg') || {}).textContent || '' }; }"""
ASK = """async pick => { document.querySelector('#cond-active [data-tog=bladesong]').click(); await new Promise(r => setTimeout(r, 200));
  const m = document.getElementById('tog-modal'), text = m ? m.textContent : ''; if(m && pick) document.getElementById('tog-' + pick).click();
  await new Promise(r => setTimeout(r, 250)); return {text, open: !!document.getElementById('tog-modal'), on: togOn('bladesong'), allow: togState.bladesong}; }"""
CLICK = "async () => { document.querySelector('#cond-active [data-tog=bladesong]').click(); await new Promise(r => setTimeout(r, 200)); }"

async def boot(browser, url=URL, **ctx):
    c = await browser.new_context(viewport=ctx.pop("viewport", {"width": 1300, "height": 900}), **ctx)
    page = await c.new_page(); errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    await page.goto(url); await page.wait_for_function("typeof _initDone !== 'undefined' && _initDone === true", timeout=120000)
    await page.evaluate("dismissIntro()"); await page.wait_for_timeout(2500)
    return page, errs

async def main():
    R = rule()
    check("oracle: the TCE text gives each rule number", R["uses_pb"] and R["conc"] and R["stops"] and R["sov_melee"] and R["sov_level"] == 14, R)
    async with async_playwright() as pw:
        br = await pw.chromium.launch()
        # control: the last release shows no control for the same character
        page, _ = await boot(br, prev_file())
        await page.evaluate(SETUP, [6, 16])
        check("control: 2.204.1 has no Bladesong control", await page.evaluate("document.querySelector('[data-tog=bladesong]') === null"))
        await page.context.close()

        page, errs = await boot(br)
        await page.evaluate("() => { document.getElementById('classlevel').value = 'Fighter 5'; compute(); }")
        check("no control for a Fighter", await page.evaluate("document.querySelector('[data-tog=bladesong]') === null"))
        im = await page.evaluate(SETUP, [6, 16]); bonus = max(R["min"], im)
        off = await page.evaluate(SNAP)
        check("off: the chip offers a start", off["chip"] == "Start Bladesong" and off["pressed"] == "false", off)
        check("off: no advantage on Acrobatics, nothing saved", not off["adv"] and not off["saved"], off)
        await page.evaluate(CLICK); on = await page.evaluate(SNAP)
        check("on: AC + Intelligence modifier", int(on["ac"]) == int(off["ac"]) + bonus, (off["ac"], on["ac"]))
        check(f"on: walking speed + {R['speed']} ft", on["speed"] == f"{30 + R['speed']} ft", on["speed"])
        check("on: advantage on " + R["skill"], "Bladesong" in on["adv"] and R["skill"] == "acrobatics", on["adv"])
        check("on: one use spent, state saved, chip pressed", on["used"] == "1" and on["saved"] and on["pressed"] == "true", on)
        check("on: the Undo bar offers the start", "Started Bladesong" in on["undo"], on["undo"])
        # reload path: the saved state comes back through applyAll
        await page.evaluate("() => { const d = collect(); togState = {}; applyAll(d); }")
        back = await page.evaluate(SNAP)
        check("load: a saved Bladesong still runs", back["pressed"] == "true" and back["ac"] == on["ac"], back)
        # concentration save line
        st = await page.evaluate("""async () => { concSpell = 'Haste'; compute(); document.getElementById('hp-delta').value = '4'; applyHpDelta(false);
          const s = document.getElementById('status').textContent; concSpell = ''; compute(); return s; }""")
        check("damage line names the bonus on the concentration save", "DC 10" in st and f"Bladesong adds +{bonus}" in st, st)
        chips = "[...document.querySelectorAll('#def-chips .def-chip')].map(c => [c.textContent.trim(), c.title])"
        c_on = await page.evaluate(chips)
        edge = await page.evaluate("getComputedStyle([...document.querySelectorAll('#def-chips .def-chip')].find(c => c.textContent.includes('concentration saves'))).borderTopColor")
        check("on: the chip has the green outline of a benefit", edge == "rgb(46, 158, 79)", edge)
        check("on: Defenses shows the bonus on concentration saves", [f"+{bonus} on concentration saves", "Bladesong"] in c_on, c_on)
        # the outline and icon color of a disadvantage: green when the attacker has it, red when the character has it
        col = await page.evaluate("""() => { const sp = DEF_ITEM_SPECIAL['cloak of displacement'];
          document.getElementById('defmanual').value = sp + '\\nDisadv. on Str saves'; compute();
          const g = w => { const c = [...document.querySelectorAll('#def-chips .def-chip')].find(c => c.textContent.includes(w)); return [getComputedStyle(c).borderTopColor, c.querySelector('polygon').getAttribute('fill')]; };
          const r = [g('attacks against you'), g('Str saves')]; document.getElementById('defmanual').value = ''; compute(); return r; }""")
        check("Cloak of Displacement line is green, the character's own disadvantage stays red", col == [["rgb(46, 158, 79)", "#2e9e4f"], ["rgb(192, 57, 43)", "#c0392b"]], col)
        await page.evaluate(CLICK); end = await page.evaluate(SNAP)
        c_off = await page.evaluate(chips)
        check("end: the concentration chip goes away", not any("concentration" in c[0] for c in c_off), c_off)
        check("end: AC, speed and the mark go back, the use stays spent", end["ac"] == off["ac"] and end["speed"] == off["speed"] and not end["adv"] and end["used"] == "1" and not end["saved"], end)
        # minimum of +1
        await page.evaluate("() => { manualScores.int = 8; compute(); }"); low0 = await page.evaluate(SNAP)
        await page.evaluate(CLICK); low = await page.evaluate(SNAP)
        check(f"Intelligence 8: the bonus is the minimum, +{R['min']}", int(low["ac"]) == int(low0["ac"]) + R["min"] and low["used"] == "2", (low0["ac"], low["ac"]))
        await page.evaluate(CLICK); q = await page.evaluate(ASK, "no"); none = await page.evaluate(SNAP)
        check("no use left: the sheet asks, and Cancel leaves it off", "No use is left" in q["text"] and not q["on"] and not q["open"] and none["pressed"] == "false", (q, none))
        # down: 0 hit points ends it, and Undo brings it back
        await page.evaluate("() => { manualScores.int = 16; document.getElementById('lfused-' + lfIndexByName('Bladesong')).value = ''; compute(); }")
        await page.evaluate(CLICK)
        await page.evaluate("() => { document.getElementById('hp-delta').value = '99'; applyHpDelta(false); }")
        down = await page.evaluate(SNAP)
        check("0 hit points ends it, with Undo", down["pressed"] == "false" and "Ended Bladesong (0 hit points)" in down["undo"], down)
        no = await page.evaluate(ASK, "no")
        check("at 0 hit points the sheet asks, and Cancel leaves it off", "0 hit points" in no["text"] and not no["on"], no)
        await page.evaluate("() => { document.getElementById('hpcur').value = '20'; document.getElementById('lfused-' + lfIndexByName('Bladesong')).value = ''; compute(); }")
        # shield: ends it and blocks a start
        await page.evaluate(CLICK); await page.evaluate(ADD, "Shield"); sh = await page.evaluate(SNAP)
        check("a shield ends it", sh["pressed"] == "false" and "Bladesong ended: a shield" in sh["status"], sh)
        q = await page.evaluate(ASK, "no"); sh2 = await page.evaluate(SNAP)
        check("with a shield the sheet asks, and Cancel spends no use", "A shield is equipped" in q["text"] and sh2["pressed"] == "false" and sh2["used"] == "1", (q, sh2))
        q = await page.evaluate(ASK, "yes"); await page.evaluate("compute()"); sh3 = await page.evaluate(SNAP)
        check("Start it anyway: it runs with the shield on and stays on", q["on"] and q["allow"] == "a shield" and sh3["pressed"] == "true" and sh3["used"] == "2", (q, sh3))
        await page.evaluate("() => { const d = collect(); togState = {}; applyAll(d); compute(); }"); sh4 = await page.evaluate(SNAP)
        check("load: the ruling comes back with the state", sh4["pressed"] == "true", sh4)
        check("no page error (level 6)", not errs, errs)
        await page.context.close()

        # Song of Victory at 14, and not at 13
        for lvl in (13, 14):
            page, errs = await boot(br)
            im = await page.evaluate(SETUP, [lvl, 16]); await page.evaluate(ADD, "Rapier")
            a = await page.evaluate(SNAP); await page.evaluate(CLICK); b = await page.evaluate(SNAP)
            dex = 2
            if lvl >= R["sov_level"]:
                check("level 14 off: the row names the Song of Victory bonus", a["rows"].get("Rapier", "").startswith(f"1d8+{dex} piercing") and f"+{im} in Bladesong" in a["rows"]["Rapier"], a["rows"])
                check("level 14 on: melee damage + Intelligence modifier", b["rows"].get("Rapier", "").startswith(f"1d8+{dex + im} piercing") and "in Bladesong" not in b["rows"]["Rapier"], b["rows"])
            else:
                check("level 13: the damage does not change", a["rows"].get("Rapier") == b["rows"].get("Rapier") and "Bladesong" not in a["rows"].get("Rapier", "x"), (a["rows"], b["rows"]))
            check(f"no page error (level {lvl})", not errs, errs)
            await page.context.close()

        # phone: the badge of the play frame
        page, errs = await boot(br, viewport={"width": 390, "height": 664}, is_mobile=True, has_touch=True)
        await page.evaluate(SETUP, [6, 16]); await page.wait_for_timeout(300)
        t0 = await page.evaluate("(document.querySelector('#m-badges [data-tog=bladesong]') || {}).textContent || ''")
        await page.evaluate("async () => { document.querySelector('#m-badges [data-tog=bladesong]').click(); await new Promise(r => setTimeout(r, 300)); }")
        t1 = await page.evaluate("[togOn('bladesong'), document.querySelector('#m-badges [data-tog=bladesong]').getAttribute('aria-pressed'), (window.__mplayTest && window.__mplayTest.err && window.__mplayTest.err()) || '']")
        check("phone: the badge starts the Bladesong", t0.strip() == "Start Bladesong" and t1[0] is True and t1[1] == "true" and not t1[2], (t0, t1))
        hp = await page.evaluate("async () => { document.querySelector('#m-stats [data-m=hp]').click(); await new Promise(r => setTimeout(r, 200)); return document.getElementById('m-hp').textContent; }")
        check("phone: the hit point panel shows the concentration bonus", "on concentration saves" in hp, hp)
        check("no page error (phone)", not errs, errs)
        await rage(br)
        await br.close()
    print("\nFAILED: " + ", ".join(fails) if fails else "\nall passed")
    sys.exit(1 if fails else 0)

if __name__ == "__main__":
    asyncio.run(main())
