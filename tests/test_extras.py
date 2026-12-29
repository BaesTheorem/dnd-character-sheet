"""The last areas with no test after the audit of 2026-12-28: the 3D dice engine and the dice themes, saved (custom)
dice, companion art from the 5etools server, the Ancestral Weapon builder, and the load of a book from the 5etools
server. The test answers each request to the server itself (http://mirror.test), with a small data set of its own.
Usage: python3 tests/test_extras.py"""
import asyncio
import json
import sys

import test_choices as tc
import test_portraitview as tp
from playwright.async_api import async_playwright

BASE = "http://mirror.test"
SPELL = {"name": "Mirror Zap", "source": "TST", "page": 1, "level": 1, "school": "V", "time": [{"number": 1, "unit": "action"}], "range": {"type": "point", "distance": {"type": "feet", "amount": 30}},
         "components": {"v": True}, "duration": [{"type": "instant"}], "entries": ["A spark deals 1d6 lightning damage."]}
FILES = {"/data/books.json": {"book": [{"name": "Test Tome", "id": "TST", "source": "TST", "published": "2015-01-01"}, {"name": "Later Rules", "id": "XPHB", "source": "XPHB", "published": "2024-09-17"},
                                        {"name": "Player's Handbook (2014)", "id": "PHB", "source": "PHB", "published": "2014-08-19"}]},
         "/data/spells/index.json": {"TST": "spells-tst.json"}, "/data/spells/spells-tst.json": {"spell": [SPELL]},
         "/data/spells/sources.json": {"TST": {"Mirror Zap": {"class": [{"name": "Wizard", "source": "PHB"}]}}}, "/data/class/index.json": {}}

async def main():
    check = tc.check
    async with async_playwright() as pw:
        b = await pw.chromium.launch(); page = await tc.boot(b, tc.ROOT / "index.html"); ev = page.evaluate
        up = [True]; asked = []; art = tp.png(40, 50)
        async def serve(route):
            path = route.request.url[len(BASE):].split("?")[0]; asked.append(path)
            if not up[0]: await route.abort()
            elif path in FILES: await route.fulfill(status=200, content_type="application/json", body=json.dumps(FILES[path]), headers={"Access-Control-Allow-Origin": "*"})
            elif path.startswith("/img/") and "Missing" not in path: await route.fulfill(status=200, content_type="image/png", body=art, headers={"Access-Control-Allow-Origin": "*"})
            else: await route.fulfill(status=404, body="", headers={"Access-Control-Allow-Origin": "*"})
        await page.route(BASE + "/**", serve)
        outside = []; page.on("request", lambda r: outside.append(r.url) if r.url.startswith("http") and not r.url.startswith(BASE) and "//localhost:" not in r.url else None)
        answers = []; page.on("dialog", lambda d: asyncio.ensure_future(d.accept(answers.pop(0)) if d.type == "prompt" and answers and answers[0] is not None else (d.dismiss() if d.type == "prompt" else d.accept())))
        await ev("""() => { window.__st = []; const f = flashStatus; flashStatus = (m, ms) => { window.__st.push(m); f(m, ms); }; $("server-url").value = "http://mirror.test"; }""")
        st = lambda: ev("() => window.__st.splice(0).join(' | ')")

        # ---- the 3D dice engine and the themes
        E = "__diceTest.engine"
        e0 = await ev(f"() => [{E}.supported(), __diceTest.instant(), DiceRoller.prefs().threeD]")
        check("3D dice: this browser can draw them, and they are on by default", e0 == [True, False, True], e0)
        await ev("""() => { window.__seq = [3, 4]; __diceTest.setRoller(d => { const v = window.__seq.shift(); return Math.min(d, v == null ? 1 : v); }); DiceRoller.roll(2, 6); }""")
        mid = await ev("() => [__diceTest.last().total, __diceTest.engineActive(), !!document.getElementById('dice-card')]")
        await page.wait_for_function("() => document.getElementById('dice-card')", timeout=20000); card = await ev("() => document.querySelector('#dice-card .dc-total').textContent")
        check("3D dice: the result is known before the dice move, and the result card comes only after they stop", mid == [7, True, False] and card == "7", [mid, card])
        fc = await ev(f"() => [4, 6, 8, 10, 12, 20].map(d => {E}.faceCount ? {E}.faceCount(d) : d)"); await page.wait_for_function("() => !__diceTest.engineActive()", timeout=20000)
        check("3D dice: the engine stops after a roll and each die has its count of faces", not await ev("() => __diceTest.engineActive()") and all(isinstance(n, int) and n >= 4 for n in fc), fc)
        await ev("() => { const c = document.getElementById('dice-card'); if(c) c.remove(); window.__seq = [5]; DiceRoller.roll(1, 7); }"); now = await ev("() => [!!document.getElementById('dice-card'), __diceTest.last().total, __diceTest.engineActive()]")
        check("3D dice: a die with no 3D shape (d7) gives its result at once", now == [True, 5, False], now)
        await ev("() => { document.getElementById('dice-card').remove(); document.body.classList.add('no-animations'); window.__seq = [2, 2]; DiceRoller.roll(2, 6); }"); now = await ev("() => [!!document.getElementById('dice-card'), __diceTest.instant()]"); await ev("() => document.body.classList.remove('no-animations')")
        check("3D dice: the Disable animations setting gives the result at once", now == [True, True], now)
        th = await ev(f"""() => {E}.builtinThemes.map(t => {{ const c = document.createElement("canvas"); c.width = c.height = 64; const x = c.getContext("2d"); let err = ""; try{{ t.paint(x); }}catch(e){{ err = String(e); }}
          const px = x.getImageData(0, 0, 64, 64).data; let ink = 0; for(let i = 3; i < px.length; i += 4) if(px[i] > 0) ink++; return [t.id, err, ink > 1000, /^#|^rgb/.test(t.ink), !!{E}.themeById(t.id)]; }})""")
        check(f"dice themes: each of the {len(th)} themes paints a face with no error and has a number colour", len(th) == 12 and all(t[1] == "" and t[2] and t[3] and t[4] for t in th), [t for t in th if t[1] or not t[2]])
        check("dice themes: each font is known, and an unknown theme or font is not", await ev(f"() => {E}.fonts.every(f => !!{E}.fontById(f.id)) && !{E}.themeById('no-such') && !{E}.fontById('no-such')"))
        for t in ("opal", "steel"):
            await ev("(t) => { const s = document.querySelector('[data-dice=theme]'); s.value = t; s.dispatchEvent(new Event('change', {bubbles:true})); const c = document.getElementById('dice-card'); if(c) c.remove(); window.__seq = [6]; DiceRoller.roll(1, 20); }", t)
            await page.wait_for_function("() => document.getElementById('dice-card')", timeout=20000)
        d = await ev("() => collect().dice"); check("dice themes: a roll works in a gem theme and in a metal theme, and the theme is saved with the character", d["theme"] == "steel" and page.errs == [], [d, page.errs])

        # ---- saved dice
        SAVE = "() => document.querySelector('[data-dice-act=save]').click()"
        await ev("""() => { localStorage.removeItem("dnd-sheet-dice-custom"); const f = document.querySelector('[data-dice=font]'); f.value = "serif"; f.dispatchEvent(new Event("change", {bubbles:true})); const k = document.querySelector('[data-dice=ink]'); k.value = "#ff8800"; k.dispatchEvent(new Event("input", {bubbles:true})); k.dispatchEvent(new Event("change", {bubbles:true})); }""")
        answers[:] = [None]; await ev(SAVE); await page.wait_for_timeout(150); check("saved dice: Cancel in the name question saves nothing", await ev("() => JSON.parse(localStorage.getItem('dnd-sheet-dice-custom') || '[]').length") == 0)
        answers[:] = ["Table Steel"]; await ev(SAVE); await page.wait_for_timeout(150); c = await ev("() => JSON.parse(localStorage.getItem('dnd-sheet-dice-custom') || '[]')")
        p = await ev("() => { const p = DiceRoller.prefs(); return [p.theme, [...document.querySelectorAll('[data-dice=theme] optgroup[label=\"Saved dice\"] option')].map(o => o.textContent).filter((v, i, a) => a.indexOf(v) === i), document.querySelector('[data-dice-act=del]').hidden]; }")
        check("saved dice: a name saves the theme, the font and the colour, selects the new die, and lists it under Saved dice", len(c) == 1 and [c[0]["name"], c[0]["base"], c[0]["font"], c[0]["ink"]] == ["Table Steel", "steel", "serif", "#ff8800"] and p == [c[0]["id"], ["Table Steel"], False], [c, p])
        t = await ev(f"(id) => {{ const t = {E}.themeById(id); return t && [t.ink, typeof t.paint]; }}", c[0]["id"] if c else ""); await ev("() => { const x = document.getElementById('dice-card'); if(x) x.remove(); window.__seq = [9]; DiceRoller.roll(1, 20); }"); await page.wait_for_function("() => document.getElementById('dice-card')", timeout=20000)
        check("saved dice: the engine draws the saved die with its colour, and a roll works", t == ["#ff8800", "function"] and await ev("() => collect().dice.theme") == c[0]["id"] and page.errs == [], [t, page.errs])
        await ev("() => document.querySelector('[data-dice-act=del]').click()"); await page.wait_for_timeout(150); p = await ev("() => [DiceRoller.prefs().theme, JSON.parse(localStorage.getItem('dnd-sheet-dice-custom') || '[]').length, document.querySelectorAll('[data-dice=theme] optgroup').length]")
        check("saved dice: Delete removes it and goes back to the theme it came from", p == ["steel", 0, 0], p)

        # ---- companion art from the server
        names = await ev("() => DATA.monsters.filter(m => m.img && !/^data:/.test(m.img)).slice(0, 2).map(m => [m.name, m.img])")
        await ev("([a]) => { companions.length = 0; companions.push({name:'', portrait:null}); applyMonsterToCompanion(companions[0], a); }", [names[0][0]])
        await page.wait_for_function("() => companions[0].portrait", timeout=10000); c = await ev("() => [companions[0].portrait.slice(0, 22), companions[0].autoPortrait, companions[0]._autoImgFor, companions[0].name]")
        want = "/img/" + "/".join(__import__("urllib.parse").parse.quote(s, safe="") for s in names[0][1].split("/"))
        check("companion art: a stat block with art gets its picture from the server, at the path of the data with each part encoded", c == ["data:image/png;base64,", True, names[0][0], names[0][0]] and want in asked, [c, want, asked[-2:]])
        await ev("([b]) => applyMonsterToCompanion(companions[0], b)", [names[1][0]]); first = await ev("() => companions[0].portrait"); await page.wait_for_function("(n) => companions[0]._autoImgFor === n && !!companions[0].portrait", arg=names[1][0], timeout=10000)
        check("companion art: a new stat block drops the old automatic picture and gets its own", first is None and await ev("() => companions[0].autoPortrait") is True, first and first[:30])
        await ev("([a]) => { companions[0].portrait = 'data:image/png;base64,MINE'; companions[0].autoPortrait = false; applyMonsterToCompanion(companions[0], a); }", [names[0][0]]); await page.wait_for_timeout(400)
        check("companion art: a picture that the player added stays", await ev("() => companions[0].portrait") == "data:image/png;base64,MINE")
        up[0] = False; await ev("([b]) => { companions.push({name:'', portrait:null}); applyMonsterToCompanion(companions[1], b); }", [names[1][0]]); await page.wait_for_timeout(500); up[0] = True
        check("companion art: with no server, the companion has its numbers and no picture, and no error", await ev("() => [companions[1].portrait, !!companions[1].hp]") == [None, True] and page.errs == [], page.errs)

        # ---- the Ancestral Weapon builder
        await ev("""() => { $("classlevel").value = "Fighter 3"; compute(); homebrewSources.length = 0; openAwBuilder(); }""")
        savebtn = await ev("() => { const b = [...document.querySelectorAll('#aw-builder button')].find(x => /save/i.test(x.textContent)); return b ? b.id : null; }")
        await ev("() => awSaveBuild()"); m1 = await st(); await ev("() => { $('aw-name').value = 'Oathkeeper'; awSaveBuild(); }"); m2 = await st()
        check("Ancestral Weapon: no name, then no base weapon: each is refused with its message", "Name the weapon" in m1 and "Pick a base weapon" in m2 and await ev("() => $('aw-builder').classList.contains('open')"), [m1, m2, savebtn])
        await ev("""() => { $("aw-base").value = "Longsword"; $("aw-base").dispatchEvent(new Event("input", {bubbles:true})); $("aw-base").dispatchEvent(new Event("change", {bubbles:true})); _awBuild.baseWeapon = "Longsword"; $("aw-points").value = "5"; $("aw-points").dispatchEvent(new Event("input", {bubbles:true})); _awBuild.points = 5; }""")
        r = await ev("""() => { const out = []; const t = n => { awToggleUpgrade(n); out.push(window.__st.splice(0).join("")); };
          t("Enhanced Weapon (level 2)"); t("Marksman"); t("Spell Link (level 1)"); t("Enhanced Weapon (level 1)"); t("Duelist (level 1)"); t("Magical Core (level 1)"); t("Darkvision"); return [out, _awBuild.upgrades.slice(), $("aw-budget").textContent, $("aw-budget").classList.contains("over"), $("aw-summary").textContent]; }""")
        check("Ancestral Weapon: an upgrade of a higher tier, of a ranged weapon, or of a spellcaster is refused, and the third limited upgrade too",
              r[0][:3] == ["needs character level 5+", "needs a ranged weapon", "spellcasters only"] and r[0][3] == "" and r[0][4] == "" and "limited cap" in r[0][5] and r[1] == ["Enhanced Weapon (level 1)", "Duelist (level 1)", "Darkvision"], r[:2])
        check("Ancestral Weapon: the budget line counts the points (8 of 5, over budget) and the limited upgrades, and the summary shows the effects", "8 / 5 SP spent" in r[2] and "over budget" in r[2] and "2/2 limited" in r[2] and r[3] and "+1 attack" in r[4] and "darkvision 60 ft" in r[4], r[2:])
        await ev("() => { awToggleUpgrade('Darkvision'); awSaveBuild(); }"); msg = await st(); it = await ev("() => { const i = homebrewSources[0].items.oathkeeper; return i && [i.rarity, i.attune, i.aw.baseWeapon, i.aw.magicBonus, i.aw.upgrades, getInvData().some(r => r.name === 'Oathkeeper'), $('aw-builder').classList.contains('open')]; }")
        check("Ancestral Weapon: Save makes a Rare item that needs attunement, with a +1 bonus, and puts it in the inventory", it == ["Rare", True, "Longsword", 1, ["Enhanced Weapon (level 1)", "Duelist (level 1)"], True, False] and "Saved Ancestral Weapon" in msg, [it, msg])
        await ev("""() => { openAwBuilder(0, "oathkeeper"); }"""); ed = await ev("() => [$('aw-name').value, $('aw-base').value, $('aw-points').value, _awBuild.upgrades.length]"); await ev("() => { $('aw-name').value = 'Oathbreaker'; awSaveBuild(); }")
        k = await ev("() => [Object.keys(homebrewSources[0].items), getInvData().filter(r => /^Oath/.test(r.name)).map(r => r.name)]")
        check("Ancestral Weapon: an edit shows the stored build, and a new name replaces the item in the source (the inventory row keeps the name it had)", ed == ["Oathkeeper", "Longsword", "5", 2] and k[0] == ["oathbreaker"], [ed, k])
        o = await ev("""() => { awPageToggleUpgrade(0, "oathbreaker", "Bully"); awPageToggleUpgrade(0, "oathbreaker", "Marksman"); const m = window.__st.splice(0).join(""); const src = homebrewSources[0].items.oathbreaker, mine = awCharItem(src);
          return [m, src.aw.upgrades.length, mine.aw.upgrades, collect().awOverrides ? Object.keys(collect().awOverrides).length : -1]; }""")
        check("Ancestral Weapon: an upgrade that a character buys on the weapon page goes on that character's copy and not on the source item", o[0].endswith("needs a ranged weapon") and o[1] == 2 and o[2] == ["Enhanced Weapon (level 1)", "Duelist (level 1)", "Bully"] and o[3] == 1, o)
        n = await ev("""() => { const d = {items: {"moonbrand": {name:"Moonbrand", type:"Weapon", rarity:"Uncommon", aw:{baseWeapon:"Dagger", points:1, upgrades:["Bully"]}}, "plain": {name:"Plain", type:"Weapon"}},
          awUpgrades: {"Test Ward": {n:"Test Ward", t:1, c:1, text:"A ward for the test."}}}; return [importAwContent(d), Object.keys(homebrewSources[0].items).sort(), !!awUp("Test Ward"), awText("Test Ward")]; }""")
        check("Ancestral Weapon: an import brings in only the weapons of the file, with an upgrade and its text that the sheet did not have", n == [1, ["moonbrand", "oathbreaker"], True, "A ward for the test."], n)
        en = await ev("""() => { setAwEnabled(false); const a = [awEnabled, localStorage.getItem("dnd-sheet-aw-enabled")]; setAwEnabled(true); return [a, awEnabled, window.__st.splice(0).join(" | ")]; }""")
        check("Ancestral Weapon: the module switch is stored and says what it did", en[0] == [False, "0"] and en[1] is True and "disabled" in en[2] and "enabled" in en[2], en)

        # ---- a book from the server
        await ev("() => populateBookSelect()"); await page.wait_for_function("() => [...$('book-select').options].some(o => o.value)", timeout=10000); opts = await ev("() => [...$('book-select').options].map(o => o.value).filter(Boolean)")
        check("book load: the picker offers a 2014 book of the server that is not loaded, and no 2024 book and no loaded book", opts == ["TST"], opts)
        await ev("() => loadBookFromServer()"); check("book load: with no book picked, it says so", "Pick a book first" in await st())
        n0 = await ev("() => loadedBooks().length"); await ev("() => { $('book-select').value = 'TST'; loadBookFromServer(); }"); busy = await ev("() => [$('btn-loadbook').disabled, $('btn-loadbook').textContent]")
        await page.wait_for_function("() => window.__st.some(m => /Test Tome/.test(m))", timeout=120000); msg = await st()
        r = await ev("() => { const d = spellData('Mirror Zap'); return [loadedBooks().includes('Test Tome'), loadedBooks().length, d && d.level, d && /1d6 lightning/.test(JSON.stringify(d)), !!DATA._meta.raw['Test Tome'], DATA._meta.fiveE.includes('Test Tome'), $('btn-loadbook').disabled, !!spellData('Fireball')]; }")
        check("book load: the button shows that it works, then the book is loaded with its spell, and the other books stay", busy == [True, "Loading…"] and r == [True, n0 + 1, 1, True, True, True, False, True] and "Test Tome loaded" in msg, [busy, r, msg])
        check("book load: the spell is on the class list that the server names", await ev("() => classSpellNameSet('Wizard').has('mirror zap') && !classSpellNameSet('Cleric').has('mirror zap')"))
        up[0] = False; await ev("() => populateBookSelect()"); await page.wait_for_function("() => $('book-select').disabled", timeout=10000); t = await ev("() => $('book-select').options[0].textContent")
        ok = await ev("() => reloadAllBooks()"); msg = await st(); up[0] = True
        check("book load: with no server, the picker says to start it, and a reload fails with a message and keeps the data", "Start your 5etools server" in t and ok is False and "Reload failed" in msg and await ev("() => !!spellData('Mirror Zap') && !!spellData('Fireball')"), [t, ok, msg])
        check("no request left this computer, and no page error", outside == [] and page.errs == [], [outside[:3], page.errs])
        await b.close()
    print("\n" + ("ALL PASS" if not tc.fails else f"{len(tc.fails)} FAILED"))
    return 1 if tc.fails else 0

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
