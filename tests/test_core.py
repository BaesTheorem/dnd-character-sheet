"""Rules and data paths that had no test before the audit of 2026-12-28: rests, Arcane Recovery, experience,
multiclass spell slots, point buy, the imports (MPMB form data, D&D Beyond JSON), the Foundry export, and
duplicate, Simulacrum and delete in the character list.
Usage: python3 tests/test_core.py"""
import asyncio
import json
import sys

import test_choices as tc
from playwright.async_api import async_playwright

V = "(id) => $(id).value"
SETUP = """([cls, slots]) => { $("classlevel").value = cls; $("hitdice").value = "5d6"; $("hd-total").value = "5"; $("hd-used").value = "3";
  for(let L=1;L<=9;L++){ $("slot"+L).value = ""; $("slot"+L+"u").value = ""; }
  for(const L in slots){ $("slot"+L).value = String(slots[L][0]); $("slot"+L+"u").value = String(slots[L][1]); }
  for(let i=0;i<NLIMITED;i++){ $("lfname-"+i).value = ""; $("lfused-"+i).value = ""; $("lfmax-"+i).value = ""; $("lfrec-"+i).value = ""; }
  addLimitedRow("Arcane Recovery", 1, "long rest"); addLimitedRow("Second Wind", 1, "short rest"); addLimitedRow("Lucky", 3, "long rest");
  $("lfused-"+lfIndexByName("Second Wind")).value = "1"; $("lfused-"+lfIndexByName("Lucky")).value = "2"; }"""
STATE = """() => { const u = {}; for(let L=1;L<=9;L++) if($("slot"+L+"u").value) u[L] = +$("slot"+L+"u").value;
  return {hp: $("hpcur").value, max: $("hpmax").value, tmp: $("hptmp").value, hd: $("hd-used").value, exh: $("exhaustion").value, used: u,
    sw: $("lfused-"+lfIndexByName("Second Wind")).value, lucky: $("lfused-"+lfIndexByName("Lucky")).value, ar: $("lfused-"+lfIndexByName("Arcane Recovery")).value,
    open: $("rest-modal").classList.contains("open"), body: $("rest-body").innerText}; }"""
XFDF = """<?xml version="1.0" encoding="UTF-8"?><xfdf xmlns="http://ns.adobe.com/xfdf/"><fields>
<field name="PC Name"><value>Brakka Stone</value></field><field name="Class and Levels"><value>Fighter 3</value></field>
<field name="Race"><value>Hill Dwarf</value></field><field name="Str"><value>16</value></field><field name="Con"><value>15</value></field>
<field name="Str ST Prof"><value>Yes</value></field><field name="Ath Prof"><value>Yes</value></field><field name="HP Max"><value>31</value></field>
<field name="Attack.1.Weapon"><value>Warhammer</value></field><field name="Attack.1.To Hit"><value>5</value></field>
<field name="Attack.1.Damage"><value>1d8+3</value></field><field name="Attack.1.Damage Type"><value>bludgeoning</value></field>
<field name="Adventuring Gear Row 1"><value>Rope</value></field><field name="Adventuring Gear Amount 1"><value>2</value></field>
</fields></xfdf>"""
DDB = {"data": {"name": "Ilse Varn", "username": "tester", "currentXp": 900, "race": {"fullName": "Wood Elf"},
       "classes": [{"level": 3, "definition": {"name": "Ranger"}, "subclassDefinition": {"name": "Hunter"}}],
       "stats": [{"id": i, "value": v} for i, v in enumerate([10, 16, 14, 8, 15, 12], 1)], "bonusStats": [{"id": 2, "value": 1}], "overrideStats": [{"id": 5, "value": 18}],
       "baseHitPoints": 22, "removedHitPoints": 5, "currencies": {"gp": 40},
       "inventory": [{"quantity": 20, "definition": {"name": "Arrow", "weight": 0.05}}],
       "classSpells": [{"spells": [{"prepared": True, "definition": {"name": "Hunter's Mark", "level": 1}}]}]}}
SLOTS = "() => characterSlots().map(c => ({...c, d: JSON.parse(csGet(c.key))}))"

async def main():
    check = tc.check
    async with async_playwright() as pw:
        b = await pw.chromium.launch(); page = await tc.boot(b, tc.ROOT / "index.html")
        ev = page.evaluate
        click = lambda sel: ev("(s) => document.querySelector(s).click()", sel)

        # ---- long rest
        await ev(SETUP, ["Wizard 5", {"1": [4, 3], "2": [3, 2], "3": [2, 1]}])
        await ev("""() => { $("hpmax").value = "30"; if($("hpmax-base")) $("hpmax-base").value = "30"; $("hpcur").value = "10"; $("hptmp").value = "4"; $("exhaustion").value = "2"; compute(); }""")
        s0 = await ev(STATE); check("setup holds: 30 max HP, 10 HP, 3 of 5 Hit Dice used, slots used", s0["max"] == "30" and s0["hp"] == "10" and s0["hd"] == "3" and s0["used"] == {"1": 3, "2": 2, "3": 1}, s0)
        await click("#btn-longrest"); o = await ev(STATE)
        check("long rest: the overview opens and changes nothing before the button", o["open"] and o["hp"] == "10" and o["used"] == s0["used"] and "regain" in o["body"] and "2 → 1" in o["body"], o)
        await click("#rest-primary"); s = await ev(STATE)
        check("long rest: HP go to the maximum and temporary HP go away", s["hp"] == "30" and s["tmp"] == "", s)
        check("long rest: all spell slots come back", s["used"] == {}, s)
        check("long rest: half of the Hit Dice come back (2 of 5, so 3 used becomes 1)", s["hd"] == "1", s)
        check("long rest: exhaustion decreases by one level", s["exh"] == "1", s)
        check("long rest: short-rest and long-rest features reset", s["sw"] == "" and s["lucky"] == "", s)
        await click("#rest-primary"); await ev("() => { const p = document.querySelector('.prep-overlay.open, #prep-overlay.open'); if(p && typeof closePrepOverlay === 'function') closePrepOverlay(); }")
        check("long rest: Done closes the window", not (await ev(STATE))["open"])
        await ev("""() => { $("hd-total").value = "1"; $("hd-used").value = "1"; }"""); await click("#btn-longrest"); await click("#rest-primary")
        check("long rest: a character with 1 Hit Die gets it back (the minimum is 1)", (await ev(V, "hd-used")) in ("0", ""), await ev(V, "hd-used")); await click("#rest-primary")

        # ---- short rest, Hit Dice, Arcane Recovery
        await ev(SETUP, ["Wizard 5", {"1": [4, 3], "2": [3, 2], "3": [2, 1]}]); await ev("""() => { $("hpcur").value = "10"; $("exhaustion").value = ""; compute(); }""")
        cm = await ev("() => parseInt($('mod-con').textContent.replace(/[^\\-0-9]/g, ''), 10) || 0")
        await click("#btn-shortrest"); await click("#rest-primary"); s = await ev(STATE)
        check("short rest: only the short-rest feature resets", s["sw"] == "" and s["lucky"] == "2", s)
        check("short rest: spell slots, HP and Hit Dice stay", s["used"] == {"1": 3, "2": 2, "3": 1} and s["hp"] == "10" and s["hd"] == "3", s)
        await click("[data-rest-roll]"); s = await ev(STATE); gain = int(s["hp"]) - 10
        check("Hit Die: one die is used and the HP gain is 1d6 plus the Constitution modifier", s["hd"] == "4" and max(0, 1 + cm) <= gain <= 6 + cm, [s["hd"], gain, cm])
        await click("[data-rest-roll]"); s = await ev(STATE)
        check("Hit Die: with none left, the button goes away", s["hd"] == "5" and await ev("() => !document.querySelector('[data-rest-roll]')") and "No Hit Dice left" in s["body"], s)
        await ev("""() => { $("hpcur").value = "29"; $("hd-used").value = "0"; }"""); await click("#rest-primary"); await click("#btn-shortrest"); await click("#rest-primary"); await click("[data-rest-roll]")
        check("Hit Die: HP do not go above the maximum", (await ev(V, "hpcur")) in ("30", "29") and int(await ev(V, "hpcur")) <= 30 and (cm < 0 or await ev(V, "hpcur") == "30"), await ev(V, "hpcur"))
        check("Arcane Recovery: a level 5 wizard can pick a combined level of 3", "up to 3" in (await ev(STATE))["body"], (await ev(STATE))["body"])
        await click('[data-arc-inc="2"]'); await click('[data-arc-inc="1"]')
        dis = await ev("() => [...document.querySelectorAll('[data-arc-inc]')].map(b => b.disabled)")
        check("Arcane Recovery: at the cap, no more slots can be added", all(dis) and len(dis) == 3, dis)
        await click("[data-arc-apply]"); s = await ev(STATE)
        check("Arcane Recovery: the picked slots come back and the others stay", s["used"] == {"1": 2, "2": 1, "3": 1}, s)
        check("Arcane Recovery: its daily use is marked and the picker goes away", s["ar"] == "1" and "Once-per-day use spent" in s["body"] and await ev("() => !document.querySelector('[data-arc-apply]')"), s)
        await click("#rest-primary")
        await ev(SETUP, ["Warlock 3", {"2": [2, 2]}]); await ev("() => compute()"); pre = await ev(STATE); await click("#btn-shortrest"); await click("#rest-primary"); s = await ev(STATE)
        check("short rest: a single-class warlock gets all Pact Magic slots back", pre["used"] == {"2": 2} and s["used"] == {}, [pre["used"], s["used"]]); await click("#rest-primary")
        await ev(SETUP, ["Warlock 3, Wizard 2", {"1": [3, 2]}]); await ev("() => compute()"); pre = await ev(STATE); await click("#btn-shortrest"); await click("#rest-primary"); s = await ev(STATE)
        check("short rest: a multiclass warlock keeps the slot row and gets a reminder", s["used"] == pre["used"] and "by hand" in s["body"], s); await click("#rest-primary")

        # ---- experience, multiclass slots, point buy
        xp = await ev("() => [0, 299, 300, 899, 900, 6500, 354999, 355000, 999999].map(xpToLevel)")
        check("XP: the level thresholds of the Player's Handbook", xp == [1, 1, 2, 2, 3, 5, 19, 20, 20], xp)
        r = await ev("""() => { levelMethod = "xp"; $("xp").value = "100"; $("xp-add").value = "250"; addXp(); const a = $("xp").value; $("xp-add").value = "-500"; addXp(); return [a, $("xp").value, $("xp-add").value]; }""")
        check("XP: Add puts the amount on the total, and the total does not go below 0", r == ["350", "0", ""], r)
        mc = await ev("""() => ["Wizard 3, Paladin 4", "Wizard 3, Paladin 4, Warlock 5", "Artificer 3", "Ranger 5, Cleric 1", "Fighter 9", "Bard 12, Sorcerer 12"].map(s => { $("classlevel").value = s; return [multiclassCasterLevel(), mcSlots()]; })""")
        check("multiclass: full casters count each level, half casters half (down), an artificer half (up), a warlock nothing",
              [m[0] for m in mc] == [5, 5, 2, 3, 0, 24], [m[0] for m in mc])
        check("multiclass: the slot row is the row of the combined level (5: 4/3/2, 0: none, above 20: the row of 20)",
              mc[0][1] == {"1": 4, "2": 3, "3": 2} and mc[4][1] == {} and mc[5][1] == {"1": 4, "2": 3, "3": 3, "4": 3, "5": 3, "6": 2, "7": 2, "8": 1, "9": 1}, [mc[0][1], mc[4][1], mc[5][1]])
        pb = await ev("""() => { const out = [pbSpent({}), pbSpent({str:15, dex:15, con:15}), pbSpent({str:14, dex:14, con:14, int:8, wis:8, cha:8}), POINTBUY_BUDGET];
          baseVals = {str:15, dex:15, con:15, int:8, wis:8, cha:8}; stepPointBuy("int", 1); out.push(baseVals.int); stepPointBuy("str", 1); out.push(baseVals.str);
          stepPointBuy("wis", -1); out.push(baseVals.wis); stepPointBuy("str", -1); stepPointBuy("int", 1); out.push([baseVals.str, baseVals.int]); return out; }""")
        check("point buy: costs (15 is 9 points, 14 is 7) and a budget of 27", pb[:4] == [0, 27, 21, 27], pb)
        check("point buy: no step above the budget, above 15 or below 8, and a freed point can be used", pb[4:] == [8, 15, 8, [14, 9]], pb)

        # ---- imports land in a new character and leave the open one alone
        await ev("""() => { $("classlevel").value = "Wizard 5"; $("charname").value = "Open One"; compute(); save(); flushSave(); }"""); n0 = len(await ev(SLOTS))
        x = tc.OUT / "core-mpmb.xfdf"; x.write_text(XFDF, encoding="utf-8"); await page.set_input_files("#intg-sheet-file", str(x))
        await page.wait_for_function("() => document.querySelector('#intg-open-import')", timeout=10000)
        sl = await ev(SLOTS); m = next((c["d"] for c in sl if c["name"] == "Brakka Stone"), None)
        check("MPMB form data: a new character with the name, class, race, HP and ability scores of the form",
              bool(m) and len(sl) == n0 + 1 and m["classlevel"] == "Fighter 3" and m["race"] == "Hill Dwarf" and m["hpmax"] == "31" and m["manualScores"]["str"] == "16" and m["manualScores"]["con"] == "15" and m["manualScores"]["dex"] == "", m)
        check("MPMB form data: save and skill proficiency, the attack row and the gear row", bool(m) and m.get("savep-str") is True and m.get("skp-athletics") is True and not m.get("savep-dex")
              and [m.get("atkname-0"), m.get("atkbonus-0"), m.get("atkdmg-0")] == ["Warhammer", "5", "1d8+3 bludgeoning"] and [m.get("invname-0"), m.get("invqty-0")] == ["Rope", "2"], m)
        await ev("(t) => { $('intg-import-result').innerHTML = ''; $('intg-ddb-json').value = t; }", json.dumps(DDB)); await click("#intg-ddb-import")
        sl = await ev(SLOTS); d = next((c["d"] for c in sl if c["name"] == "Ilse Varn"), None)
        check("D&D Beyond JSON: class with subclass, race, XP, coins, and scores with the bonus and the override",
              bool(d) and len(sl) == n0 + 2 and d["classlevel"] == "Ranger (Hunter) 3" and d["race"] == "Wood Elf" and d["xp"] == "900" and d["gp"] == "40" and d["manualScores"] == {"str": "10", "dex": "17", "con": "14", "int": "8", "wis": "18", "cha": "12"}, d)
        check("D&D Beyond JSON: maximum HP is base plus Constitution modifier for each level, and current HP is less the damage", bool(d) and d["hpmax"] == "28" and d["hpcur"] == "23", d and [d["hpmax"], d["hpcur"]])
        check("D&D Beyond JSON: the item and the prepared spell", bool(d) and [d["invname-0"], d["invqty-0"], d["invwt-0"]] == ["Arrow", "20", "0.05"] and d["spellEntriesByInst"]["0"]["1"] == [{"name": "Hunter's Mark", "prep": True}], d)
        for bad in ('{"data": {"id": 5}}', "not json", ""):
            await ev("(t) => { $('intg-import-result').innerHTML = ''; $('intg-ddb-json').value = t; }", bad); await click("#intg-ddb-import")
        y = tc.OUT / "core-other.xfdf"; y.write_text('<?xml version="1.0"?><xfdf><fields><field name="Invoice"><value>7</value></field></fields></xfdf>'); await page.set_input_files("#intg-sheet-file", str(y)); await page.wait_for_timeout(400)
        check("imports: text that is not a character, and a form of a different document, make no character", len(await ev(SLOTS)) == n0 + 2 and await ev("() => !document.querySelector('#intg-open-import')"), len(await ev(SLOTS)))
        check("imports: the open character did not change", await ev(V, "charname") == "Open One" and await ev(V, "classlevel") == "Wizard 5")

        # ---- Foundry export
        await ev("""() => { window.__dl = null; download = (t, n) => { window.__dl = [t, n]; }; }"""); await click("#intg-foundry"); dl = await ev("() => window.__dl")
        a = json.loads(dl[0]) if dl else {}; sysd = a.get("system", {})
        check("Foundry export: a file named for the character that holds an actor of type character with the six abilities",
              bool(dl) and dl[1] == "fvtt-Actor-Open One.json" and a.get("name") == "Open One" and a.get("type") == "character" and sorted(sysd.get("abilities", {})) == ["cha", "con", "dex", "int", "str", "wis"], [dl and dl[1], a.get("name"), a.get("type"), list(sysd)])
        hpv = (sysd.get("attributes", {}).get("hp") or {})
        check("Foundry export: the HP of the sheet", str(hpv.get("max")) == await ev(V, "hpmax") and str(hpv.get("value")) == await ev(V, "hpcur"), hpv)

        # ---- duplicate, Simulacrum, delete
        await ev("""() => { $("hpmax").value = "31"; if($("hpmax-base")) $("hpmax-base").value = "31"; $("hpcur").value = "31"; addInvItem("Longsword", 1); $("gp").value = "12"; compute(); save(); flushSave(); }""")
        cur = "characterSlots().find(c => c.key === KEY)"
        await ev(f"() => duplicateSlot({cur})"); sl = await ev(SLOTS); src = next(c for c in sl if c["name"] == "Open One"); cp = next((c for c in sl if c["name"] == "Open One (copy)"), None)
        check("duplicate: a new character with the same data and its own identity", bool(cp) and cp["key"] != src["key"] and cp["d"]["hpmax"] == "31" and cp["d"]["gp"] == "12" and cp["d"]["dupId"] and cp["d"]["dupId"] != src["d"].get("dupId") and not cp["sim"], cp)
        await ev(f"() => simulacrumSlot({cur})"); sl = await ev(SLOTS); src = next(c for c in sl if c["name"] == "Open One"); sim = next((c for c in sl if c["name"] == "Open One (Simulacrum)"), None)
        check("Simulacrum: half of the maximum HP (31 gives 15), and current HP the same", bool(sim) and sim["d"]["hpmax"] == "15" and sim["d"]["hpcur"] == "15" and sim["d"]["hpMode"] == "manual", sim and [sim["d"]["hpmax"], sim["d"]["hpcur"]])
        check("Simulacrum: no equipment and no coins, and a link to its source", bool(sim) and sim["sim"] and sim["simOf"] == src["dupId"] != "" and sim["d"]["gp"] == "" and not any(v for k, v in sim["d"].items() if k.startswith("invname-")), sim and [sim["simOf"], src["dupId"]])
        check("Simulacrum: the source keeps its HP, item and coins", src["d"]["hpmax"] == "31" and src["d"]["gp"] == "12" and any("Longsword" in str(v) for k, v in src["d"].items() if k.startswith("invname-")), src["d"]["hpmax"])
        n = len(sl); await ev("() => { window.__asked = 0; confirm = () => { window.__asked++; return false; }; deleteSlot(characterSlots().find(c => c.name === 'Open One (copy)')); }")
        check("delete: Cancel in the question keeps the character", len(await ev(SLOTS)) == n and await ev("() => window.__asked") == 1)
        await ev("() => { confirm = () => true; deleteSlot(characterSlots().find(c => c.name === 'Open One (copy)')); }"); sl = await ev(SLOTS)
        check("delete: OK removes that character only", len(sl) == n - 1 and not any(c["name"] == "Open One (copy)" for c in sl) and await ev(V, "charname") == "Open One", [c["name"] for c in sl])
        check("no page error", page.errs == [], page.errs)
        await b.close()
    print("\n" + ("ALL PASS" if not tc.fails else f"{len(tc.fails)} FAILED"))
    return 1 if tc.fails else 0

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
