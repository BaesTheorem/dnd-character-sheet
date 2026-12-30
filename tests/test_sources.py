"""Step "0 Sources" of the builder (2.218.0): the books and optional rules of a character before Race, the books that
start disabled for a new character, and the cut of a disabled book out of the merged lists.
Usage: python3 tests/test_sources.py"""
import asyncio
import json
import os
import sys
from pathlib import Path

import test_choices as tc
import test_named as tn
from playwright.async_api import async_playwright

STRIX = "Strixhaven: A Curriculum of Chaos"
COUNTS = """() => ({off: disabledBooks().size, rec: charSrcOff.length, races: DATA.races.length, feats: DATA.feats.length, spells: DATA.spells.length, monsters: DATA.monsters.length, items: DATA.itemNames.length, magic: DATA.magicItems.length, bgs: DATA.backgrounds.length,
  owlin: DATA.races.filter(r => /Owlin/.test(r.name)).length, init: DATA.feats.filter(f => f.name === "Strixhaven Initiate").length, barbs: DATA.spells.filter(s => s.name === "Silvery Barbs").length, wiz: (DATA.classSpells.Wizard || []).filter(s => s.n === "Silvery Barbs").length,
  yeti: DATA.monsters.filter(m => m.name === "Yeti Tyke").length, classes: DATA.classes.length, subs: DATA.classes.reduce((a, c) => a + (c.subclasses || []).length, 0)})"""
BOX = "(sel) => { const b = document.querySelector(sel); return b ? b.checked : null; }"

def tn_data():
    return Path(os.environ.get("FIVETOOLS_DATA") or Path.home() / "My Drive/5etools/data")

async def main():
    check = tc.check
    src = (tc.ROOT / "index.html").read_text()
    i = src.find('"disabled":['); shipped = json.loads(src[i + 11:src.find("]", i) + 1])
    async with async_playwright() as pw:
        b = await pw.chromium.launch(); page = await tc.boot(b, tc.ROOT / "index.html"); ev = page.evaluate
        page.on("dialog", lambda d: asyncio.ensure_future(d.dismiss()))
        async def flip(sel, on):
            box = page.locator(sel)
            await (box.check() if on else box.uncheck()); await page.wait_for_timeout(600)

        # ---- the defaults of a new character
        cs = await ev(COUNTS); off = await ev("() => charSrcOff.slice().sort()")
        check("defaults: the list in the code of the books that the file ships disabled is the list of the file", sorted(await ev("() => [...SHIPPED_OFF]")) == sorted(shipped) and len(shipped) == 34, shipped)
        check("defaults: a blank sheet that did not open the builder is as the shipped file, with Strixhaven", off == sorted(shipped) and cs["off"] == 34 and [cs["owlin"], cs["init"], cs["barbs"]] == [1, 1, 1], [off, cs])
        await ev("(b) => { NEW_CHAR_OFF.push(b); openWizard(); }", STRIX); c0 = await ev(COUNTS); off = await ev("() => charSrcOff.slice().sort()")
        check("defaults: the builder opened for a new character disables Strixhaven with the shipped books", off == sorted(shipped + [STRIX]) and c0["off"] == 35, off)
        check("defaults: the race, the feat and the spell of Strixhaven are then out of the lists", [c0["owlin"], c0["init"], c0["barbs"], c0["wiz"]] == [0, 0, 0, 0], c0)
        check("defaults: an entry that a shipped disabled book shares with an adventure stays (Yeti Tyke), and the classes stay", c0["yeti"] == 1 and c0["classes"] >= 13, c0)
        d = await ev("() => collect()"); check("defaults: the saved character records the books and the defaults mark", STRIX in d["disabledSources"] and d["srcDefRev"] == 1, [d.get("srcDefRev")])
        await ev("() => { $('wizard').classList.remove('open'); }")

        # ---- the step
        await ev("() => openWizard()")
        st = await ev("""() => ({step: wizStep, shown: [...document.querySelectorAll('.wiz-step')].filter(s => !s.hidden).map(s => s.dataset.step), dots: [...document.querySelectorAll('.wiz-dot')].map(d => d.textContent + (d.classList.contains('active') ? '*' : '')),
          back: $('wiz-back').style.visibility, next: $('wiz-next').textContent, books: document.querySelectorAll('#wiz-sources .csrc-book').length, on: document.querySelectorAll('#wiz-sources .csrc-book:checked').length, loaded: loadedBooks().length,
          tce: document.querySelectorAll('#wiz-tce .tce-cb').length, rules: TCE_RULES.length, opts: [...document.querySelectorAll('#wizard .wiz-opt')].map(o => o.dataset.for + '=' + o.checked), aw: !!document.querySelector('#wiz-sources .csrc-aw')})""")
        check("step 0: a new character opens the builder at the books and optional rules, before Race, with no Back button", st["step"] == -1 and st["shown"] == ["-1"] and st["back"] == "hidden" and st["next"] == "Next", st)
        check("step 0: the steps read 0 Sources, 1 Race ... 7 Name, and Sources is the active one", st["dots"] == ["0 Sources*", "1 Race", "2 Ability", "3 Class", "4 Skills", "5 Equipment", "6 Background", "7 Name"], st["dots"])
        check("step 0: it lists each loaded book, with a check mark on each enabled one, and the Ancestral Weapons module", st["books"] == st["loaded"] and st["on"] == st["loaded"] - 35 and st["aw"], st)
        check("step 0: it has each optional rule: Encumbrance, the three item filters (all off, as in Settings) and each rule of Tasha's", st["opts"] == ["set-variant-enc=false", "set-renaissance=false", "set-modern=false", "set-futuristic=false"] and st["tce"] == st["rules"] > 10, st)
        check("step 0: Strixhaven has no check mark, in the step and in Settings", await ev(BOX, '#wiz-sources .csrc-book[data-book^="Strix"]') is False and await ev(BOX, '#char-sources .csrc-book[data-book^="Strix"]') is False)
        call = "() => { const c = document.querySelector('.wiz-callout'), r = c.getBoundingClientRect(), l = $('wiz-sources').getBoundingClientRect(); return [c.innerText, r.height > 0 && r.bottom <= l.top && r.top >= 0]; }"
        t = await ev(call); check("step 0: a notice above the list says that the defaults are enabled and where to customize them later", "usual defaults are already enabled" in t[0] and "Settings → Character Settings" in t[0] and t[1], t)
        await flip('#wiz-sources .csrc-book[data-book^="Strix"]', True); c1 = await ev(COUNTS)
        check("step 0: a check mark on Strixhaven puts its race, feat and spell in the lists, and the builder stays on the step", [c1["owlin"], c1["init"], c1["barbs"], c1["wiz"]] == [1, 1, 1, 1] and c1["off"] == 34 and await ev("() => wizOpen() && wizStep === -1"), c1)
        check("step 0: Settings shows the same check mark, and the saved character has the book enabled", await ev(BOX, '#char-sources .csrc-book[data-book^="Strix"]') is True and STRIX not in (await ev("() => collect()"))["disabledSources"])
        await page.locator("#wiz-next").click(); r = await ev("() => [wizStep, [...document.querySelectorAll('#wiz-race option')].some(o => o.value === 'Owlin'), $('wiz-back').style.visibility]")
        check("step 0: Next goes to Race, and the race list has the race of the book", r == [0, True, "visible"], r)
        await page.locator("#wiz-back").click(); check("step 0: Back from Race goes to the step", await ev("() => wizStep") == -1)
        await flip('#wiz-sources .csrc-book[data-book^="Strix"]', False); c2 = await ev(COUNTS); await page.locator(".wiz-dot[data-goto='0']").click()
        r = await ev("() => [wizStep, [...document.querySelectorAll('#wiz-race option')].some(o => o.value === 'Owlin'), [...document.querySelectorAll('#wiz-race option')].length > 100]")
        check("step 0: with the check mark removed the content goes out again, and the race list follows", c2 == c0 and r == [0, False, True], [c2, r])
        await page.locator(".wiz-dot[data-goto='-1']").click()
        await flip('#wiz-sources .csrc-book[data-book^="Mythic"]', True); c3 = await ev(COUNTS); await flip('#wiz-sources .csrc-book[data-book^="Mythic"]', False); c4 = await ev(COUNTS)
        check("books: a shipped disabled book comes in with a check mark and goes out with no mark, and the lists are as before", c3["races"] > c0["races"] and c3["monsters"] > c0["monsters"] and c4 == c0, [c0, c3, c4])
        await flip("#wiz-sources .csrc-book[data-book^=\"Tasha's\"]", False); c5 = await ev(COUNTS); tce = await ev("() => [tashaEnabled(), document.querySelectorAll('#wiz-tce .tce-cb').length, getComputedStyle(document.querySelector('#wizard .tce-allbtns')).display]")
        check("books: Tasha's disabled takes its feats and spells out, keeps each class and subclass, and hides its optional rules in the step", c5["feats"] < c0["feats"] and c5["spells"] < c0["spells"] and c5["classes"] == c0["classes"] and c5["subs"] == c0["subs"] and tce == [False, 0, "none"], [c5, tce])
        await flip("#wiz-sources .csrc-book[data-book^=\"Tasha's\"]", True); c6 = await ev(COUNTS); check("books: Tasha's enabled again gives the lists and the rules back", c6 == c0 and await ev("() => document.querySelectorAll('#wiz-tce .tce-cb').length") == st["rules"], c6)

        # ---- the optional rules
        await flip('#wizard .wiz-opt[data-for="set-variant-enc"]', True); await flip('#wizard .wiz-opt[data-for="set-modern"]', True)
        r = await ev("() => [variantEncumbrance, $('set-variant-enc').checked, showModern, $('set-modern').checked, showRenaissance, collect().variantEncumbrance]")
        check("rules: Encumbrance and an item filter set in the step are the settings of the character", r[:5] == [True, True, True, True, False], r)
        rid = await ev("() => document.querySelector('#wiz-tce .tce-cb').dataset.id"); await flip("#wiz-tce .tce-cb >> nth=0", False)
        r = await ev("(id) => [!!tceOff[id], tceOn(id), document.querySelector('#tce-toggles .tce-cb[data-id=\"' + id + '\"]').checked]", rid); check("rules: a rule of Tasha's that the step sets to off is off, in Settings too", r == [True, False, False], r)
        await page.locator("#wizard .tce-all-off").click(); n0 = await ev("() => [Object.keys(tceOff).length, document.querySelectorAll('#wiz-tce .tce-cb:checked').length, document.querySelectorAll('#tce-toggles .tce-cb:checked').length]")
        await page.locator("#wizard .tce-all-on").click(); n1 = await ev("() => [Object.keys(tceOff).length, document.querySelectorAll('#wiz-tce .tce-cb:checked').length, document.querySelectorAll('#tce-toggles .tce-cb:checked').length]")
        check("rules: Disable all and Enable all of the step set each rule, in both places", n0 == [st["rules"], 0, 0] and n1 == [0, st["rules"], st["rules"]], [n0, n1])
        await page.locator("#set-variant-enc").evaluate("e => { e.checked = false; e.dispatchEvent(new Event('change', {bubbles:true})); }"); await page.locator(".wiz-dot[data-goto='0']").click(); await page.locator(".wiz-dot[data-goto='-1']").click()
        check("rules: a change in Settings shows in the step the next time it opens", await ev(BOX, '#wizard .wiz-opt[data-for="set-variant-enc"]') is False)

        # ---- who gets the defaults
        d = await ev("() => collect()"); made = dict(d, created=True, disabledSources=sorted(shipped)); made.pop("srcDefRev", None)
        await ev("(d) => { $('wizard').classList.remove('open'); applyAll(d); }", made); c = await ev(COUNTS)
        check("who: a character that the builder made before this version keeps Strixhaven", c["owlin"] == 1 and c["off"] == 34 and STRIX not in await ev("() => charSrcOff"), c)
        await ev("() => openWizard()"); r = await ev("() => [wizStep, $('wiz-back').style.visibility]"); await page.locator("#wiz-back").click()
        check("who: an Edit opens at Race as before, and Back goes to the books and rules", r == [0, "visible"] and await ev("() => wizStep") == -1, r)
        t = await ev(call); check("who: in an Edit the notice names the current sources, not the defaults", "current sources" in t[0] and "defaults" not in t[0] and "Settings → Character Settings" in t[0], t)
        blank = dict(d, created=False, disabledSources=sorted(shipped), srcDefRev=1)
        await ev("(d) => { $('wizard').classList.remove('open'); applyAll(d); openWizard(); }", blank); c = await ev(COUNTS)
        check("who: a new character whose player put the check mark back on Strixhaven keeps it after a load and a second visit to the builder", c["owlin"] == 1 and c["off"] == 34, c)
        old = dict(blank); old.pop("srcDefRev"); await ev("(d) => { $('wizard').classList.remove('open'); applyAll(d); }", old); ca = await ev(COUNTS); await ev("() => openWizard()"); c = await ev(COUNTS)
        check("who: a character with no class yet from before this version keeps the book at the load and gets the default when the builder opens, one time", ca["owlin"] == 1 and c["owlin"] == 0 and c["off"] == 35 and (await ev("() => collect()"))["srcDefRev"] == 1, [ca, c])
        # ---- Tasha's off on a built character: its rule cards leave, the replaced features return, and the other way round
        T = "Tasha's Cauldron of Everything"
        await ev("() => { $('wizard').classList.remove('open'); }")
        TOG = "async ([n, on]) => { await toggleBook(n, on); return $('status').textContent; }"
        SEE = """() => ({names: featureBlocks().map(b => b.name), tce: featBlocksRaw().filter(b => /\\(TCE, /.test(b)).length, feat: $('features').value.split(/\\n\\n+/).sort().join('|'), gen: genFeatures.slice().sort().join('|'),
          lim: [...Array(NLIMITED).keys()].map(i => $('lfname-' + i).value).filter(Boolean).sort()})"""
        if not await ev("() => tashaEnabled()"): await ev(TOG, [T, True])
        await ev("() => { tceOff = {}; }")
        for cls, lvl, base, rule, row in (("Ranger", 10, ["Natural Explorer", "Favored Enemy", "Primeval Awareness", "Hide in Plain Sight"], ["Deft Explorer", "Favored Foe", "Primal Awareness", "Nature's Veil"], ["Favored Foe", "Nature's Veil"]),
                                          ("Cleric", 8, [], ["Harness Divine Power", "Blessed Strikes"], ["Harness Divine Power"]), ("Barbarian", 7, [], ["Primal Knowledge", "Instinctive Pounce"], [])):
            made = await ev(tn.BUILD, {"race": "Human", "cls": cls, "lvl": lvl, "tceOff": {}}); a = await ev(SEE)
            msg = await ev(TOG, [T, False]); o = await ev(SEE); saved = await ev("() => [collect().genTce.length, collect().disabledSources.some(isTasha)]"); msg2 = await ev(TOG, [T, True]); z = await ev(SEE)
            check(f"tasha, built {cls}: with the book on the sheet has the rule cards and not the features they replace", made["made"] and a["tce"] >= 2 and set(rule) <= set(a["names"]) and not set(base) & set(a["names"]) and set(row) <= set(a["lim"]), a)
            check(f"tasha, built {cls}: with the book off no rule card or uses row stays, and each replaced feature is back", o["tce"] == 0 and not set(rule) & set(o["names"]) and set(base) <= set(o["names"]) and not set(row) & set(o["lim"]) and saved == [0, True] and "optional rules" in msg, [o["names"], o["lim"], saved, msg])
            check(f"tasha, built {cls}: with the book on again Features, the build's record and the uses rows are as before", z["feat"] == a["feat"] and z["gen"] == a["gen"] and z["lim"] == a["lim"] and "optional rules" in msg2, [set(z["names"]) ^ set(a["names"]), a["lim"], z["lim"], msg2])
        await ev(tn.BUILD, {"race": "Human", "cls": "Ranger", "lvl": 10, "tceOff": {"ranger-favored-foe": True}}); a = await ev(SEE); await ev(TOG, [T, False]); await ev(TOG, [T, True]); z = await ev(SEE)
        check("tasha: a rule that the player set to off stays off through off and on", "Favored Foe" not in z["names"] and "Favored Enemy" in z["names"] and z["feat"] == a["feat"], z["names"])
        # an Edit after the book went off: no card of a rule, no card two times, and the picks of the rules are gone
        await ev(tn.BUILD, {"race": "Human", "cls": "Ranger", "lvl": 10, "tceOff": {}})
        await ev("() => { openWizard(); wizClasses[0].classChoices = Object.assign({}, wizClasses[0].classChoices, {deftCanny: 'Survival'}); createCharacter(); }")
        p0 = await ev("() => [$('ske-survival').checked, /Canny/.test($('features').value)]")
        await ev(TOG, [T, False]); await ev("() => { openWizard(); createCharacter(); }"); r = await ev(SEE); p1 = await ev("() => [$('ske-survival').checked, /Canny|Primal Awareness spells/.test($('features').value)]")
        check("tasha: an Edit with the book off writes no rule card and no card two times", r["tce"] == 0 and len(r["feat"].split("|")) == len(set(r["feat"].split("|"))) and "Favored Enemy" in r["names"], r["names"])
        check("tasha: the skill and the cards that a pick of a rule gave are gone after that Edit", p0 == [True, True] and p1 == [False, False], [p0, p1])
        await ev(TOG, [T, True]); await ev(tn.BUILD, {"race": "Human", "cls": "Barbarian", "lvl": 3, "tceOff": {}})
        await ev("() => { openWizard(); wizClasses[0].classChoices = Object.assign({}, wizClasses[0].classChoices, {primalKnowledge3: 'Nature'}); createCharacter(); }"); p0 = await ev("() => $('skp-nature').checked")
        await ev("() => { openWizard(); createCharacter(); }"); again = await ev("() => $('skp-nature').checked"); await ev(TOG, [T, False]); await ev("() => { openWizard(); createCharacter(); }"); p1 = await ev("() => $('skp-nature').checked")
        check("tasha: a Primal Knowledge skill stays through an Edit with the rule on and goes with the rule off", [p0, again, p1] == [True, True, False], [p0, again, p1])
        # a character that an older build saved with the book off and the cards still there
        await ev(TOG, [T, True]); await ev(tn.BUILD, {"race": "Human", "cls": "Ranger", "lvl": 10, "tceOff": {}}); d = await ev("() => collect()"); d["disabledSources"].append(T)
        await ev("(d) => applyAll(d)", d); r = await ev(SEE); check("tasha: a character saved with the book off and its rule cards still there is corrected at the load", r["tce"] == 0 and "Favored Enemy" in r["names"], r["names"])
        # Customizing Your Origin: a new build, a built character, the switch of the one rule, and an Edit
        await ev(TOG, [T, True])
        ORIG = """([race, abil, prof, lang]) => { characterCreated = false; charClasses = []; charRaceChoices = null; tashaOrigin = null; asiChoices = []; tceOff = {}; genFeatures = []; genProf = []; genTicks = []; charSkillPicks = null;
          ['features', 'proficiencies', 'classlevel', 'race', 'background'].forEach(id => { $(id).value = ''; });
          openWizard(); const rs = $('wiz-race'); rs.value = race; rs.dataset.src = ''; renderRaceList(); raceHint(); wizStep = 0; renderWizStep();
          const put = (sel, vals) => document.querySelectorAll(sel).forEach((s, i) => { if(vals[i]){ s.value = vals[i]; s.dispatchEvent(new Event('change', {bubbles: true})); } });
          put('.rc-abil', abil); put('.rc-prof', prof); put('.rc-lang', lang);
          genMode = 'manual'; manualScores = {str: '10', dex: '10', con: '10', int: '10', wis: '10', cha: '10'}; wizStep = 1; renderWizStep();
          wizStep = 2; renderWizStep(); wizClasses.length = 0; addClassToBuild('Fighter'); syncBuildToSheet(); renderBuilder(); wizStep = 0; renderWizStep(); }"""
        FIN = "() => { createCharacter(); document.querySelectorAll('.modal.open').forEach(m => m.classList.remove('open')); toolPickMatches = []; }"
        SC = "() => ABKEYS.filter(k => finalScore(k) !== 10).map(k => k + (finalScore(k) - 10)).join(' ')"
        HAVE = "() => [$('skp-perception').checked, $('skp-arcana').checked, langTokens(($('proficiencies').value.match(/Languages:(.*)/) || ['', ''])[1]).map(s => s.trim()).sort().join(',')]"
        races = await ev("() => ['Elf (High)', 'Half-Elf', 'Dwarf (Mountain)'].filter(n => DATA.races.some(r => r.name === n))"); check("origin: the races of the checks are in the data", len(races) == 3, races)
        elf = ["Elf (High)", ["str", "con"], ["arcana"], ["Giant", "Orc"]]
        await ev(ORIG, elf); await ev(TOG, [T, False]); r = await ev("() => { wizStep = 0; renderWizStep(); return [$('wiz-race').value, document.querySelectorAll('.rc-abil').length, document.querySelectorAll('.rc-prof').length, document.querySelectorAll('.rc-lang').length]; }")
        check("origin, new character: a book toggled in the builder keeps the selected race, and with Tasha's off the Race step has no placement of scores or skills, and one language", r == ["Elf (High)", 0, 0, 1], r)
        await ev("() => { wizStep = 1; renderWizStep(); }"); await ev(FIN); r = [await ev(SC), await ev(HAVE)]; check("origin, new character: with Tasha's off the elf has Dexterity +2, Intelligence +1, Perception and Elvish", r[0] == "dex2 int1" and r[1][0] and not r[1][1] and "Elvish" in r[1][2], r)
        for race, abil, custom, std in ((elf[0], elf[1], "str2 con1", "dex2 int1"), ("Half-Elf", ["str", "con", "dex"], "str2 dex1 con1", "dex1 con1 cha2"), ("Dwarf (Mountain)", ["int", "wis"], "int2 wis2", "str2 con2")):
            await ev(TOG, [T, True]); await ev(ORIG, [race, abil, [], []]); await ev(FIN); a = await ev(SC); await ev(TOG, [T, False]); o = await ev(SC); d = await ev("() => collect()"); await ev("(d) => applyAll(d)", d); l = await ev(SC)
            await ev(TOG, [T, True]); z = await ev(SC); check(f"origin, built {race}: the scores follow the book (off: where the race puts them; a load keeps them; on again: the player's placement)", [a, o, l, z] == [custom, std, std, custom], [a, o, l, z])
        async def rule(on): await ev("(on) => { const b = document.querySelector('#tce-toggles .tce-cb[data-id=\"origin-asi\"]'); b.checked = on; b.dispatchEvent(new Event('change', {bubbles: true})); }", on)
        await rule(False); o = await ev(SC); await rule(True); z = await ev(SC); check("origin: the switch of the one rule does the same", [o, z] == ["str2 con2", "int2 wis2"], [o, z])
        await ev(ORIG, elf); await ev(FIN); a = [await ev(SC), await ev(HAVE)]; await ev(TOG, [T, False]); await ev("() => openWizard()"); await ev(FIN); o = [await ev(SC), await ev(HAVE)]
        check("origin: an Edit with the book off gives the skill and the language of the race again and takes the customized skill away", a[0] == "str2 con1" and a[1][:2] == [False, True] and o[0] == "dex2 int1" and o[1][:2] == [True, False] and "Elvish" in o[1][2], [a, o])
        await ev(TOG, [T, True]); await ev(ORIG, elf); await ev(FIN); await ev("() => openWizard()"); await ev(TOG, [T, False]); await ev(FIN); o = await ev(SC); check("origin: the book toggled off inside an Edit, then the builder closed: the scores follow", o == "dex2 int1", o)
        await ev("() => { tceOff = {}; }")
        # the options that the book adds to the lists of a class
        OPT = """() => ({fs: ['Fighter', 'Paladin', 'Ranger'].map(c => fsOptionsFor(c)), of: ['Invocation', 'Metamagic', 'Maneuver', 'Rune', 'Arcane Shot'].map(t => optfeatList(t).map(o => o.name))})"""
        off = await ev(OPT); await ev("() => { optFeats = [{type: 'Maneuver', name: 'Ambush'}]; }"); kept = await ev("() => [optfeatList('Maneuver').some(o => o.name === 'Ambush'), fsOptionsFor('Fighter', 'Interception').includes('Interception')]")
        await ev("() => { optFeats = []; }"); await ev(TOG, [T, True]); on = await ev(OPT)   # the oracle: the book of each option in the 5etools file
        full = json.loads((tn_data() / "optionalfeatures.json").read_text())["optionalfeature"]; tce = {f["name"] for f in full if f["source"] == "TCE"}; other = {f["name"] for f in full if f["source"] in ("PHB", "XGE")}
        gone = {n for k in ("fs", "of") for x, y in zip(on[k], off[k], strict=True) for n in x if n not in y}; left = {n for k in ("fs", "of") for i, y in enumerate(off[k]) for n in y if not (k == "of" and i == 3)}
        check("tasha: with the book off the fighting styles, invocations, metamagic and maneuvers of the book are not offered, and each other option is (oracle: optionalfeatures.json)", len(gone) > 15 and gone <= tce and not left & (tce - other) and off["of"][3] == on["of"][3], [sorted(gone - tce), sorted(left & (tce - other))])
        check("tasha: an option that the character took already stays in the list, so the player can remove it", kept == [True, True], kept)
        check("no script error", page.errs == [], page.errs)
        await b.close()
    print("\n" + ("ALL PASS" if not tc.fails else f"{len(tc.fails)} FAILED"))
    return 1 if tc.fails else 0

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
