"""A homebrew item built on a sourcebook item (2.209.0): the Base item field of the Homebrew Studio.
The oracle is the baked item data: a homebrew item with a base must show on the sheet the numbers that the base itself
shows there. The test drives the Studio's own form, puts the item in the inventory and reads the sheet.
Needs `pip install playwright` and `playwright install chromium`.
Usage: python3 tests/test_basehb.py"""
import asyncio
import subprocess
import sys

import test_choices as tc
from playwright.async_api import async_playwright

PREV = "54482e6"   # 2.208.0
OPEN = "() => { openHbStudio(); document.querySelector('[data-hbtype=items]').click(); hbOpenItemForm(null); }"
SET = """(o) => { for(const [id, v] of Object.entries(o)){ const e = $(id); if(typeof v === "boolean") e.checked = v; else e.value = v; e.dispatchEvent(new Event("change", {bubbles:true})); } }"""
FORM = """() => ({type: $('hbi-type').value, wb: $('hbi-wbonus').value, rider: $('hbi-rider').value, ac: $('hbi-ac').value, grant: $('hbi-grant').value, text: $('hbi-text').value, attune: $('hbi-attune').checked,
  info: $('hbi-base-info').hidden ? '' : $('hbi-base-info').textContent, wpn: [...document.querySelectorAll('.hbi-wpn')].every(e => e.offsetParent !== null), base: $('hbi-base').value})"""
SAVE = "() => { $('hbi-save').click(); return $('hb-item-form').style.display === 'none'; }"
# one item at a time in the inventory, equipped: its attack row, weight and AC
SHEET = """([name, armor, attune]) => { for(let i=NINV-1;i>=0;i--) if($("invname-"+i).value) deleteInvRow(i); hands = {main:"", off:""}; for(let i=0;i<NATTACKS;i++){ const e = $("atkname-"+i); if(e){ e.value = ""; delete e.dataset.weapon; } }
  $("armorsel").value = ""; ["0","1","2"].forEach(k => $("attune-"+k).value = ""); addInvItem(name, 1); compute();
  let i = 0; while(($("invname-"+i).value||"") !== name) i++; const box = $("invequip-"+i); box.checked = true; box.dispatchEvent(new Event("change", {bubbles:true})); compute();
  if(attune){ refreshEquippedPickers(); $("attune-0").value = name; $("attune-0").dispatchEvent(new Event("change", {bubbles:true})); compute(); }
  if(armor){ refreshEquippedPickers(); $("armorsel").value = name; $("armorsel").dispatchEvent(new Event("change", {bubbles:true})); compute(); }
  let atk = null; for(let k=0;k<NATTACKS;k++){ const e = $("atkname-"+k); if(e && e.dataset.weapon) atk = [e.value, $("atkbonus-"+k).value, $("atkdmg-"+k).value, $("atkdmg-"+k).dataset.thrown||""]; }
  return {atk, wt: rowUnit(i), ac: $("ac-calc").textContent, attuned: $("attune-0").value, armor: $("armorsel").value, monk: !!(weaponByName(name) && isMonkWeapon(weaponByName(name))), ammo: ammoKindFor(name)}; }"""

async def main():
    check = tc.check
    async with async_playwright() as pw:
        b = await pw.chromium.launch(); page = await tc.boot(b, tc.ROOT / "index.html")
        await page.evaluate("() => { $('classlevel').value = 'Fighter 5'; genMode = 'manual'; Object.assign(manualScores, {str:16, dex:14, con:12, int:10, wis:10, cha:10}); compute(); }")
        async def make(name, base, **more):
            await page.evaluate(OPEN); await page.evaluate(SET, {"hbi-base": base}); form = await page.evaluate(FORM)
            await page.evaluate(SET, {"hbi-name": name, **{"hbi-" + k: v for k, v in more.items()}}); return form, await page.evaluate(SAVE)
        async def sheet(name, armor=False, attune=False): return await page.evaluate(SHEET, [name, armor, attune])

        f, ok = await make("Silver-tipped Spear", "spear", text="The head is silvered.")
        check("Spear as the base: the form becomes a weapon, shows the weapon fields and the numbers of a spear",
              ok and f["base"] == "Spear" and f["type"] == "Weapon" and f["wpn"] and all(x in f["info"] for x in ("1d6 piercing", "1d8 versatile", "20/60", "3 lb")) , f)
        mine, own = await sheet("Silver-tipped Spear"), await sheet("Spear")
        check("the sheet shows the attack, throw, weight and monk rule of a Spear, under the item's own name",
              bool(own["atk"]) and mine["atk"] == ["Silver-tipped Spear", *own["atk"][1:]] and mine["wt"] == own["wt"] == 3 and mine["monk"] and own["monk"], [mine, own])
        kept = await page.evaluate("() => { const lc = 'silver-tipped spear', src = homebrewSources.find(s => s.items[lc]); return [src.items[lc].base, normHbItem(JSON.parse(JSON.stringify(src.items[lc]))).base, previewCardHtml('Silver-tipped Spear')]; }")
        check("the item keeps its base through an export and import, and its card names it", kept[:2] == ["Spear", "Spear"] and "1d6 piercing" in kept[2] and "silvered" in kept[2], kept)

        f, _ = await make("Emberfang", "+1 Longsword", rider="1d6 fire", attune=True)
        check("+1 Longsword as the base fills Weapon bonus 1", f["wb"] == "1", f)
        off, on, own = await sheet("Emberfang"), await sheet("Emberfang", attune=True), await sheet("+1 Longsword"); plain = await sheet("Longsword")
        check("with attunement: plain longsword numbers until attuned, then the bonus and the extra damage",
              off["atk"][1:3] == plain["atk"][1:3] and on["attuned"] == "Emberfang" and on["atk"][1] == own["atk"][1] and on["atk"][2].startswith(own["atk"][2]) and "+1d6 fire" in on["atk"][2] and off["wt"] == plain["wt"], [off, on, own, plain])
        await make("Whisper", "Shortbow"); w = await sheet("Whisper")
        check("a bow with another name uses arrows", w["ammo"] == "arrow", w)

        await make("Oathmail", "Chain Mail", ac="1"); mine, own = await sheet("Oathmail", armor=True), await sheet("Chain Mail", armor=True)
        check("armor: in the armor list, AC of Chain Mail + 1, its weight", mine["armor"] == "Oathmail" and own["armor"] == "Chain Mail" and int(mine["ac"]) == int(own["ac"]) + 1 and mine["wt"] == own["wt"], [mine, own])
        f, _ = await make("Bulwark", "Shield", ac="1", attune=True); off, on, own = await sheet("Bulwark"), await sheet("Bulwark", attune=True), await sheet("Shield")
        check("shield: +2 with no attunement, +3 when attuned, and the form does not count the +2 again", f["ac"] == "" and off["ac"] == own["ac"] and int(on["ac"]) == int(own["ac"]) + 1, [f, off, on, own])
        f, _ = await make("Moonfield Plate", "+1 Chain Mail"); check("+1 armor fills AC bonus 1", f["type"] == "Armor" and f["ac"] == "1", f)

        f, _ = await make("Grey Mantle", "Cloak of Protection"); check("another item: text, AC bonus and attunement fill the form", f["type"] == "Wondrous Item" and f["ac"] == "1" and f["attune"] and len(f["text"]) > 20 and not f["wpn"], f)
        # a second base replaces what the first one filled, and leaves what the player typed
        await page.evaluate(OPEN); await page.evaluate(SET, {"hbi-base": "Cloak of Protection"}); await page.evaluate(SET, {"hbi-text": "Mine."}); await page.evaluate(SET, {"hbi-base": "Dagger"}); f = await page.evaluate(FORM)
        check("a change of base: old fills go, the player's own text stays", f["type"] == "Weapon" and f["ac"] == "" and not f["attune"] and f["text"] == "Mine.", f)
        await page.evaluate(SET, {"hbi-name": "Nope", "hbi-base": "Zorblax"}); saved = await page.evaluate(SAVE); f = await page.evaluate(FORM)
        check("a name that no book has: the form says so and does not save", not saved and "Zorblax" in f["info"], f)
        await page.evaluate(SET, {"hbi-base": ""}); saved = await page.evaluate(SAVE); check("no base: an item saves as before", saved and await page.evaluate("() => !('base' in hbEnabledItem('nope'))"))
        # reopening, and an item with the name of its own base
        await make("Spear", "Spear", wbonus="2"); mine = await sheet("Spear")
        check("a homebrew Spear on a Spear has its own +2 and does not loop", mine["atk"][1] == "+8" and mine["wt"] == 3, mine)
        await page.evaluate("() => hbOpenItemForm('silver-tipped spear')"); f = await page.evaluate(FORM); check("Edit shows the base again and changes nothing", f["base"] == "Spear" and f["text"] == "The head is silvered." and f["wpn"], f)

        # ---- every value of the base can change ----
        rd = """(n) => { const lc = n.toLowerCase(), s = homebrewSources.find(s => s.items[lc]); return JSON.parse(JSON.stringify(s.items[lc])); }"""
        await make("Reaver", "Spear", dmg="2D6", dtype="cold", vers="", range="30/90", wcat="martial", wt="5", **{"p-7": False, "p-2": True, "p-8": True})   # thrown off; heavy and two-handed on
        m, it = await sheet("Reaver"), await page.evaluate(rd, "Reaver")
        w = await page.evaluate("() => { const w = weaponByName('Reaver'); return [w.props, w.cat, _isTwoH(w)]; }")
        check("a spear with other numbers: the row, properties, category, monk rule and weight are the item's own",
              m["atk"][2].startswith("2d6+3 cold") and "versatile" not in m["atk"][2] and "range 30/90" in m["atk"][2] and m["atk"][3] == "" and w == [["heavy", "two-handed"], "martial", True] and m["wt"] == 5 and not m["monk"], [m, w])
        check("the item stores only what differs from the base, and an import keeps it", set(it["ov"]) == {"dmg", "dmgType", "versatile", "range", "cat", "props"} and it["weight"] == 5
              and await page.evaluate("(it) => JSON.stringify(normHbItem(it).ov) === JSON.stringify(it.ov) && normHbItem(it).weight === 5", it), it)
        await page.evaluate("() => hbOpenItemForm('reaver')"); ok = await page.evaluate(SAVE); check("Edit and Save with no change leaves the item as it was", ok and await page.evaluate(rd, "Reaver") == it, await page.evaluate(rd, "Reaver"))
        await page.evaluate("() => hbOpenItemForm('reaver')"); await page.evaluate(SET, {"hbi-dmg": "3d4", "hbi-wt": "7"}); await page.evaluate(SAVE)
        live = await page.evaluate("() => { let k = 0; while($('atkname-'+k).value !== 'Reaver') k++; let i = 0; while($('invname-'+i).value !== 'Reaver') i++; return [$('atkdmg-'+k).value, rowUnit(i)]; }")
        check("an edit reaches the attack row and the weight of the copy that is already carried", live[0].startswith("3d4+3 cold") and live[1] == 7, live)
        await page.evaluate("() => hbOpenItemForm('reaver')"); await page.evaluate(SET, {"hbi-base": "Longsword"}); f = await page.evaluate("() => [$('hbi-dmg').value, $('hbi-vers').value, $('hbi-wcat').value, $('hbi-rarity').value]")
        check("a change of base keeps the player's damage and takes the rest", f[:2] == ["3d4", "1d10"], f)
        await page.evaluate(OPEN); await page.evaluate(SET, {"hbi-name": "Bad", "hbi-base": "Spear", "hbi-dmg": "lots"}); bad = await page.evaluate(SAVE)
        await page.evaluate(SET, {"hbi-dmg": "1d6", "hbi-abil": "strong"}); bad2 = await page.evaluate(SAVE); check("damage or ability scores that cannot be read are not saved", not bad and not bad2)

        await make("Ghostmail", "Chain Mail", aac="15", atype="MA", astr="", astealth=False, wt="20"); m = await sheet("Ghostmail", armor=True); a = await page.evaluate("() => armorByName('Ghostmail')")
        check("armor: own AC, type (Dex counts now), no Strength requirement, no Stealth disadvantage", m["ac"] == "17" and m["wt"] == 20 and a["type"] == "MA" and a["strength"] == "" and a["stealth"] is False, [m, a])
        await make("Buckler", "Shield", sac="1", wt="2"); m, none = await sheet("Buckler"), await sheet("Torch"); check("shield: own AC", int(m["ac"]) == int(none["ac"]) + 1 and m["wt"] == 2, [m, none])

        bon = "() => { const b = itemBonusState(); return [b.sv, b.ck, b.pb, b.st, b.ad, defenseChips().map(c => c.raw)]; }"
        async def worn(name, attune=False): await sheet(name, attune=attune); return await page.evaluate(bon)
        await make("Grey Mantle II", "Cloak of Protection"); check("a copy of a Cloak of Protection has its saving throw bonus, when attuned", (await worn("Grey Mantle II", True))[0] == 1 and (await worn("Grey Mantle II"))[0] == 0)
        await make("Lucky Band", "Cloak of Protection", sv="2", ck="1", pb="1", abil="STR 21, con +2 (max 20)", adv="Resistance: fire\nYou have advantage on Dexterity (Stealth) checks.", attune=False); g = await worn("Lucky Band")
        check("own saving throw, check, proficiency and ability bonuses, resistance and advantage", g[:5] == [2, 1, 1, {"str": 21}, [["con", 2, 20]]] and "Resistance: fire" in g[5]
              and await page.evaluate("() => itemSkillAdvEntries().some(e => e.targets[0] === 'skill:stealth' && /Lucky Band/.test(e.note))"), g)
        await make("Bag of Tricks and Socks", "Bag of Holding"); await make("Bag of Lead", "Bag of Holding", cont=False)
        check("a Bag of Holding base makes a weightless container, and the box can be cleared", await page.evaluate("() => [weightlessContainerSet().has('bag of tricks and socks'), weightlessContainerSet().has('bag of lead')]") == [True, False])
        # the oracle: a base that nobody changed gives the numbers of the base, for each weapon, armor, bonus item and container
        diff = await page.evaluate("""() => { const names = [...new Set([...DATA.weapons, ...DATA.armor].map(x => x.name).concat(Object.keys(DATA.magicWeapons), Object.keys(ITEM_BONUSES), DATA.containers))].filter(n => hbBaseInfo(n)), out = [], fill = hbFillBaseList; let n = 0;
          const src = homebrewSources.find(s => s.items.spear); hbOpenItemForm(null);
          for(const nm of names){ $("hbi-base").value = ""; hbApplyBase(); $("hbi-base").value = nm; hbApplyBase(); const b = hbBaseInfo(nm), r = hbReadOv(b); n++;
            if(r.bad || r.ov) out.push([nm, r]); const bo = hbNormBonuses({sv:$("hbi-sv").value, ck:$("hbi-ck").value, pb:$("hbi-pb").value, ...hbAbilFromText($("hbi-abil").value)}), want = hbNormBonuses(ITEM_BONUSES[nm.toLowerCase()]);
            if(JSON.stringify(bo) !== JSON.stringify(want)) out.push([nm, bo, want]); if($("hbi-wt").value !== String(officialItemWeight(nm) ?? "")) out.push([nm, "wt"]); }
          return [n, out.slice(0, 5), out.length]; }""")
        check("each weapon, armor, bonus item and container as a base: nothing differs until the player changes it", diff[0] > 150 and diff[2] == 0, diff)
        await make("Shot", "Spear", dmg="1d10", dtype="fire")
        card = await page.evaluate("() => previewCardHtml('Shot')"); check("the card shows the item's own numbers", "1d10 fire" in card and "Base item: Spear" in card, card)
        await page.evaluate("() => hbOpenItemForm('shot')"); await page.wait_for_timeout(100)
        for n, w, h in (("basehb-form", 1300, 1500), ("basehb-phone", 390, 1900)):
            await page.set_viewport_size({"width": w, "height": h}); await page.locator("#hb-item-form").screenshot(path=str(tc.OUT / f"{n}.png"))
        check("no sideways scroll in the form on a phone", await page.evaluate("() => { const e = $('hb-item-form'); return e.scrollWidth <= e.clientWidth + 1; }"))
        await page.set_viewport_size({"width": 1300, "height": 900})
        check("no page error", page.errs == [], page.errs)
        await page.evaluate("() => { document.querySelector('#hb-item-form').scrollIntoView(); }"); await page.screenshot(path=str(tc.OUT / "basehb.png"))
        old = await tc.boot(b, tc.OUT / "basehb-prev.html"); await old.evaluate(OPEN)
        await old.evaluate("() => { $('hbi-name').value = 'Silver-tipped Spear'; $('hbi-type').value = 'Weapon'; $('hbi-save').click(); }")
        was = await old.evaluate("() => [!!$('hbi-base'), weaponByName('Silver-tipped Spear')]"); check("control: 2.208.0 has no base field, and the spear is no weapon", was == [False, None], was)
        await b.close()
    print("\n" + ("ALL PASS" if not tc.fails else f"{len(tc.fails)} FAILED"))
    return 1 if tc.fails else 0

if __name__ == "__main__":
    (tc.OUT / "basehb-prev.html").write_bytes(subprocess.run(["git", "-C", str(tc.ROOT), "show", f"{PREV}:index.html"], check=True, capture_output=True).stdout)
    sys.exit(asyncio.run(main()))
