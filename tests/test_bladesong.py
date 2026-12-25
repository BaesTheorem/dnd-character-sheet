"""Bladesong on and off (2.205.0): the chip in the Conditions box, the phone badge and what the sheet adds while it runs.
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

def prev_file():
    out = Path(tempfile.gettempdir()) / f"sheet-{PREV}.html"
    if not out.exists():
        out.write_bytes(subprocess.run(["git", "show", f"{PREV}:index.html"], cwd=ROOT, capture_output=True, check=True).stdout)
    return out.as_uri()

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
  const b = document.querySelector('#cond-active [data-bsong]'), mk = document.querySelector('#sktot-acrobatics > .advmark');
  return { chip: b ? b.textContent.trim() : null, pressed: b ? b.getAttribute('aria-pressed') : null, ac: document.getElementById('ac-calc').textContent,
    speed: document.getElementById('speed').value, adv: mk ? mk.title : '', used: document.getElementById('lfused-' + lfIndexByName('Bladesong')).value,
    rows, saved: collect().bladesong === true, status: document.getElementById('status').textContent, undo: (document.querySelector('#undo-bar .undo-msg') || {}).textContent || '' }; }"""
ASK = """async pick => { document.querySelector('#cond-active [data-bsong]').click(); await new Promise(r => setTimeout(r, 200));
  const m = document.getElementById('bsong-modal'), text = m ? m.textContent : ''; if(m && pick) document.getElementById('bsong-' + pick).click();
  await new Promise(r => setTimeout(r, 250)); return {text, open: !!document.getElementById('bsong-modal'), on: bladesongOn, allow: bladesongAllow}; }"""
CLICK = "async () => { document.querySelector('#cond-active [data-bsong]').click(); await new Promise(r => setTimeout(r, 200)); }"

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
        check("control: 2.204.1 has no Bladesong control", await page.evaluate("document.querySelector('[data-bsong]') === null"))
        await page.context.close()

        page, errs = await boot(br)
        await page.evaluate("() => { document.getElementById('classlevel').value = 'Fighter 5'; compute(); }")
        check("no control for a Fighter", await page.evaluate("document.querySelector('[data-bsong]') === null"))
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
        await page.evaluate("() => { const d = collect(); bladesongOn = false; applyAll(d); }")
        back = await page.evaluate(SNAP)
        check("load: a saved Bladesong still runs", back["pressed"] == "true" and back["ac"] == on["ac"], back)
        # concentration save line
        st = await page.evaluate("""async () => { concSpell = 'Haste'; compute(); document.getElementById('hp-delta').value = '4'; applyHpDelta(false);
          const s = document.getElementById('status').textContent; concSpell = ''; compute(); return s; }""")
        check("damage line names the bonus on the concentration save", "DC 10" in st and f"Bladesong adds +{bonus}" in st, st)
        await page.evaluate(CLICK); end = await page.evaluate(SNAP)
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
        await page.evaluate("() => { const d = collect(); bladesongOn = false; bladesongAllow = ''; applyAll(d); compute(); }"); sh4 = await page.evaluate(SNAP)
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
        t0 = await page.evaluate("(document.querySelector('#m-badges [data-bsong]') || {}).textContent || ''")
        await page.evaluate("async () => { document.querySelector('#m-badges [data-bsong]').click(); await new Promise(r => setTimeout(r, 300)); }")
        t1 = await page.evaluate("[bladesongOn, document.querySelector('#m-badges [data-bsong]').getAttribute('aria-pressed'), (window.__mplayTest && window.__mplayTest.err && window.__mplayTest.err()) || '']")
        check("phone: the badge starts the Bladesong", t0.strip() == "Start Bladesong" and t1[0] is True and t1[1] == "true" and not t1[2], (t0, t1))
        check("no page error (phone)", not errs, errs)
        await br.close()
    print("\nFAILED: " + ", ".join(fails) if fails else "\nall passed")
    sys.exit(1 if fails else 0)

if __name__ == "__main__":
    asyncio.run(main())
