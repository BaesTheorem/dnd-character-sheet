"""Sheet tools with no test before the audit of 2026-12-28: values pinned by hand (overrides), the version history
and its restore, the import window for characters of a saved file, row order by function and by drag, containers
from the right-click menu, and the Level Up button.
Usage: python3 tests/test_manage.py"""
import asyncio
import json
import sys

import test_choices as tc
from playwright.async_api import async_playwright

NAMES = "() => getInvData().filter(r => r.name).map(r => [r.name, r.cont || ''])"
DRAG = """async ([from, to]) => { const dt = new DataTransfer(), h = document.querySelector('.inv-cols tr[data-r="' + from + '"] .invdrag'), t = document.querySelector('.inv-cols tr[data-r="' + to + '"] td');
  const f = (el, type) => el.dispatchEvent(new DragEvent(type, {bubbles:true, cancelable:true, dataTransfer:dt}));
  f(h, "dragstart"); await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); const src = h.closest("tr").classList.contains("dragging"); f(t, "dragover"); const mark = t.closest("tr").className + (src ? " SRC" : ""); f(t, "drop"); f(h, "dragend"); return mark; }"""
SLOTS = "() => characterSlots().map(c => c.name).sort()"

async def main():
    check = tc.check
    async with async_playwright() as pw:
        b = await pw.chromium.launch(); page = await tc.boot(b, tc.ROOT / "index.html"); ev = page.evaluate
        dialogs = []; page.on("dialog", lambda d: (dialogs.append(d.message), asyncio.ensure_future(d.dismiss() if d.type == "confirm" else d.accept())))   # No to each question: the offer to Save a file after an import is not part of this test

        # ---- overrides
        await ev("""() => { $("classlevel").value = "Fighter 5"; compute(); }"""); calc = await ev("() => $('pb').textContent")
        await page.locator("#pb").dblclick(); await page.keyboard.type("+7"); await page.keyboard.press("Enter")
        o = await ev("() => [$('pb').textContent, $('pb').classList.contains('ov'), $('pb').title, overrides.pb, $('pb').dataset.calc]")
        check("override: a double-click, a value and Enter pin the proficiency bonus, and the calculated value stays visible in the tip", calc == "+3" and o[0] == "+7" and o[1] and "Calculated +3" in o[2] and o[3] == "+7" and o[4] == "+3", [calc, o])
        await ev("""() => { $("classlevel").value = "Fighter 9"; compute(); }"""); o = await ev("() => [$('pb').textContent, $('pb').dataset.calc]"); check("override: the pinned value stays when the calculated value changes", o == ["+7", "+4"], o)
        d = await ev("() => collect()"); await ev("(d) => { overrides = {}; applyAll(d); }", d); check("override: save and load keep it", await ev("() => $('pb').textContent") == "+7" and d["overrides"] == {"pb": "+7"}, d.get("overrides"))
        await page.locator("#pb").dblclick(); await page.keyboard.type("+9"); await page.keyboard.press("Escape"); o = await ev("() => [$('pb').textContent, overrides.pb]"); check("override: Escape leaves the value as it was", o == ["+7", "+7"], o)
        await page.locator("#pb").dblclick(); await page.keyboard.press("Backspace"); await page.keyboard.press("Enter")
        o = await ev("() => [$('pb').textContent, $('pb').classList.contains('ov'), Object.keys(overrides)]"); check("override: an emptied field goes back to the calculated value", o == ["+4", False, []], o)
        await ev("""() => { overrides = {"pb":"+8", "init":"+5"}; compute(); resetAllOverrides(); }"""); await page.wait_for_timeout(200)
        if await ev("() => !!$('notice-yes')"): await ev("() => $('notice-yes').click()")
        o = await ev("() => [$('pb').textContent, Object.keys(overrides)]"); check("override: the reset removes each pinned value", o == ["+4", []], [o, dialogs])

        # ---- rows: order, containers, drag, the right-click menu
        await ev("""() => { ["Backpack", "Torch", "Dagger", "Rations (1 day)", "Crowbar"].forEach(n => addInvItem(n, 1)); compute(); showPage("inv"); }""")
        await ev("() => moveInvRow(2, 0)"); r = await ev(NAMES); check("rows: a moved row goes to its new place", [n for n, _ in r] == ["Dagger", "Backpack", "Torch", "Rations (1 day)", "Crowbar"], r)
        i = await ev("() => getInvData().findIndex(r => r.name === 'Crowbar')"); await ev("(i) => { const e = $('invname-' + i), r = e.getBoundingClientRect(); e.dispatchEvent(new MouseEvent('contextmenu', {bubbles:true, cancelable:true, clientX:r.left + 5, clientY:r.top + 5})); }", i); t = await ev("() => [...document.querySelectorAll('#ctx-menu .ctx-item')].map(b => b.textContent)")
        check("menu: a right-click on an item offers to make it a container", t == ["Make a container"], t)
        await ev("() => document.querySelector('#ctx-menu .ctx-item').click()"); c = await ev("() => [userContainers.has('crowbar'), !!$('ctx-menu'), isContainerRow(getInvData().findIndex(r => r.name === 'Crowbar'))]"); check("menu: the item becomes a container and the menu closes", c == [True, False, True], c)
        d = await ev("() => collect()"); await ev("(d) => { userContainers = new Set(); applyAll(d); }", d); check("menu: save and load keep the container", await ev("() => userContainers.has('crowbar')"))
        i = await ev("() => getInvData().findIndex(r => r.name === 'Crowbar')"); await ev("(i) => { const e = $('invname-' + i), r = e.getBoundingClientRect(); e.dispatchEvent(new MouseEvent('contextmenu', {bubbles:true, cancelable:true, clientX:r.left + 5, clientY:r.top + 5})); }", i); t = await ev("() => [...document.querySelectorAll('#ctx-menu .ctx-item')].map(b => b.textContent)"); await page.mouse.click(5, 5)
        check("menu: the second time it offers the reverse, and a click beside the menu closes it", t == ["No longer a container"] and not await ev("() => !!$('ctx-menu')"), t)
        i = await ev("() => getInvData().findIndex(r => r.name === 'Backpack')"); await ev("(i) => { const e = $('invname-' + i), r = e.getBoundingClientRect(); e.dispatchEvent(new MouseEvent('contextmenu', {bubbles:true, cancelable:true, clientX:r.left + 5, clientY:r.top + 5})); }", i)
        check("Backpack (2.214.0): it is a container with no setup, and it has no menu to change that", await ev("(i) => isContainerRow(i) && !userContainers.has('backpack') && !weightlessContainerSet().has('backpack')", i) and not await ev("() => !!$('ctx-menu')"))
        w0 = await ev("() => { compute(); return $('totalwt').textContent || $('totalwt').value; }")
        mark = await ev(DRAG, [2, 1]); r = await ev(NAMES)
        check("rows: a drag fades the source row, marks a container as the target, and puts the item in it", "drop-into" in mark and "SRC" in mark and ["Torch", "Backpack"] in r and [n for n, _ in r][:3] == ["Dagger", "Backpack", "Torch"], [mark, r])
        mark = await ev(DRAG, [1, 4]); r = await ev(NAMES)
        check("rows: a dragged container takes its contents with it", [n for n, _ in r] == ["Dagger", "Rations (1 day)", "Crowbar", "Backpack", "Torch"] and ["Torch", "Backpack"] in r, [mark, r])
        w1 = await ev("() => { compute(); return $('totalwt').textContent || $('totalwt').value; }"); check("Backpack: an item in it keeps its weight in the total", w0 == w1 and w0 not in ("", "0"), [w0, w1])
        pk = await ev("""() => resolveEquipOption("an explorer's pack").map(e => e.name + " x" + e.qty)""")
        check("packs (2.214.0): the items of an explorer's pack get the names of the item list, with capital letters", pk == ["Backpack x1", "Bedroll x1", "Mess Kit x1", "Tinderbox x1", "Torch x10", "Rations (1 day) x10", "Waterskin x1", "Hempen Rope (50 feet) x1"], pk)
        allp = await ev("""() => { const bad = [], none = []; for(const k in DATA.packs) DATA.packs[k].forEach(c => { const n = packItemName(c.name); if(!/^[A-Z0-9]/.test(n)) bad.push(n); if(!DATA.itemNames.includes(n)) none.push(n); }); return [bad, none.sort()]; }""")
        check("packs: each item of each pack starts with a capital letter, and an item that the list does not have gets capital letters too", allp[0] == [] and "Little Bag of Sand" in allp[1] and "10 Feet of String" in allp[1] and "Holy Symbol" in allp[1], allp)
        mark = await ev(DRAG, [4, 0]); r = await ev(NAMES); check("rows: a drag onto a plain row takes the item out of the container", r[0] == ["Torch", ""] and "drop-target" in mark, [mark, r])
        check("rows: no row keeps a drag mark", await ev("() => document.querySelectorAll('.inv-cols tr.drop-target, .inv-cols tr.drop-into, .invtable tr.dragging').length") == 0)
        await ev("""() => { showPage("core"); growAtkTo(3); setAtkData([{name:"A", bonus:"+1", dmg:"1d4"}, {name:"B", bonus:"+2", dmg:"1d6"}, {name:"C", bonus:"+3", dmg:"1d8"}]); }""")
        AT = "() => { const o = []; for(let i=0;i<NATTACKS;i++) if($('atkname-'+i).value) o.push($('atkname-'+i).value + ' ' + $('atkbonus-'+i).value + ' ' + $('atkdmg-'+i).value); return o; }"
        a0 = await ev(AT); await ev("() => moveAtkRow(0, 2)"); a1 = await ev(AT)
        check("rows: an attack row moves with its bonus and damage", a0 == ["A +1 1d4", "B +2 1d6", "C +3 1d8"] and a1 == ["B +2 1d6", "C +3 1d8", "A +1 1d4"], [a0, a1])
        await ev("""() => { for(let i=0;i<NLIMITED;i++) $("lfname-"+i).value = ""; addLimitedRow("One", 1, "long rest"); addLimitedRow("Two", 2, "short rest"); $("lfused-"+lfIndexByName("Two")).value = "1"; moveLimRow(lfIndexByName("Two"), 0); }""")
        l = await ev("() => getLimData().filter(r => r.name).map(r => [r.name, String(r.max), String(r.used || '')])"); check("rows: a limited feature moves with its uses", l == [["Two", "2", "1"], ["One", "1", ""]], l)

        # ---- the Level Up button
        await ev(tc.JS_BUILD, ["Fighter", 1, None]); await ev("""() => { charClasses = wizClasses.map(c => Object.assign({}, c)); characterCreated = true; closeWizard(); levelMethod = "xp"; $("xp").value = "299"; compute(); renderXpTracker(); }""")
        s = await ev("() => [$('btn-levelup').hidden, $('xp-status').textContent, charClasses.map(c => [c.name, c.level])]"); check("Level Up: the button is hidden below the XP of the next level", s[0] is True and "299 / 300" in s[1] and s[2] == [["Fighter", 1]], s)
        await ev("""() => { $("xp").value = "900"; renderXpTracker(); }"""); check("Level Up: the button shows when the XP is sufficient", await ev("() => $('btn-levelup').hidden") is False)
        await ev("() => $('btn-levelup').click()"); w = await ev("() => [$('wizard').classList.contains('open'), $('wizard').querySelector('.modal-head h2').textContent, wizLevelTarget, wizStep, $('status').textContent]")
        check("Level Up: it opens the class builder with the level that 900 XP gives (3), two levels to assign", w[:4] == [True, "Level Up", 3, 2] and "assign 2 levels" in w[4], w)
        await ev("() => closeWizard()"); check("Level Up: a closed builder forgets the target", await ev("() => wizLevelTarget") is None)
        await ev("""() => { levelMethod = "milestone"; renderXpTracker(); }"""); s = await ev("() => [$('xp').style.display, $('btn-levelup').hidden]"); await ev("() => levelUp()"); t = await ev("() => wizLevelTarget"); await ev("() => closeWizard()")
        check("Level Up: with milestones, the XP field is hidden and one level is offered", s == ["none", False] and t == 2, [s, t])
        await ev("""() => { charClasses[0].level = 20; levelUp(); }"""); check("Level Up: level 20 is the limit", "level cap" in await ev("() => $('status').textContent") and not await ev("() => $('wizard').classList.contains('open')"))
        await ev("""() => { charClasses[0].level = 1; characterCreated = false; levelUp(); }"""); check("Level Up: a sheet with no character says to make one", "Create a character" in await ev("() => $('status').textContent")); await ev("() => { characterCreated = true; levelMethod = 'xp'; }")

        # ---- the import window for the characters of a file
        await ev("""() => { $("charname").value = "Home"; save(); flushSave(); }"""); base = await ev(SLOTS)
        roster = {"chars": [{"data": {"charname": "Asha", "classlevel": "Rogue 4", "hpmax": "27"}, "portrait": None}, {"data": {"charname": "Borin", "race": "Dwarf"}}, {"data": {"charname": "Cael", "classlevel": "Bard 2"}}]}
        await ev("(t) => startCharImport(t)", json.dumps(roster)); w = await ev("() => [$('charimport').classList.contains('open'), [...document.querySelectorAll('#imp-list .imp-row')].map(r => r.querySelector('.imp-name').textContent + '|' + r.querySelector('.imp-sub').textContent), $('imp-count').textContent, $('imp-do').textContent]")
        check("import window: it lists each character of the file, all selected", w == [True, ["Asha|Rogue 4", "Borin|Dwarf", "Cael|Bard 2"], "3 of 3 selected", "Import 3 characters"], w)
        await page.locator("#imp-none").click(); n = await ev("() => [$('imp-count').textContent, $('imp-do').disabled]"); await page.locator("#imp-list .imp-cb").nth(0).check(); await page.locator("#imp-list .imp-cb").nth(2).check()
        check("import window: Select none disables Import, and a selection of two shows in the button", n == ["0 of 3 selected", True] and await ev("() => $('imp-do').textContent") == "Import 2 characters", n)
        await page.locator("#imp-do").click(); await page.wait_for_timeout(300); s = await ev(SLOTS)
        check("import window: only the selected characters come in, and the open character stays", s == sorted(base + ["Asha", "Cael"]) and await ev("() => $('charname').value") == "Home" and not await ev("() => $('charimport').classList.contains('open')"), s)
        await ev("() => { window.__st = []; const f = flashStatus; flashStatus = (m, ms) => { window.__st.push(m); f(m, ms); }; }")
        await ev("(t) => startCharImport(t)", json.dumps(roster)); await page.locator("#imp-do").click(); await page.wait_for_timeout(300); s2 = await ev(SLOTS); st = " ".join(await ev("() => window.__st"))
        check("import window: a second import adds only the character that is new, and names the copies it left out", s2 == sorted(s + ["Borin"]) and "Imported 1 character" in st and "2 already in your library" in st, [s2, st])
        await ev("(t) => startCharImport(t)", json.dumps({"charname": "Solo", "classlevel": "Monk 1"})); one = await ev("() => [...document.querySelectorAll('#imp-list .imp-name')].map(e => e.textContent)"); await page.locator("#imp-cancel").click()
        check("import window: a file of one character lists it, and Cancel imports nothing", one == ["Solo"] and await ev(SLOTS) == s2 and not await ev("() => $('charimport').classList.contains('open')"), one)
        dialogs.clear(); await ev("(t) => startCharImport(t)", json.dumps({"races": [], "classes": [], "spells": []})); await ev("(t) => startCharImport(t)", "<html><body>nothing</body></html>"); await page.wait_for_timeout(200)
        check("import window: a sourcebook file and a page with no character each get their own message, and the window stays closed", len(dialogs) == 2 and "sourcebook data file" in dialogs[0] and "Couldn't find any characters" in dialogs[1] and not await ev("() => $('charimport').classList.contains('open')"), dialogs)

        # ---- version history and restore
        await ev("""async () => { $("charname").value = "Before"; $("classlevel").value = "Fighter 1"; compute(); save(); flushSave(); await writeVersion(csGet(KEY), {kind:"auto", level:1, label:"Test point"}); $("charname").value = "After"; save(); flushSave(); }""")
        v = await ev("() => idbVersAll().then(l => l.map(x => [x.kind, x.label || '', JSON.parse(x.data).charname]))"); check("versions: a version holds the character as it was", ["auto", "Test point", "Before"] in v, v)
        await ev("() => { buildVerModal().classList.add('open'); renderVersionList(); }"); await page.wait_for_function("() => document.querySelector('#ver-list button[data-ver]')", timeout=5000)
        vid = await ev("() => idbVersAll().then(l => l.find(x => x.label === 'Test point').id)"); await ev("(id) => document.querySelector('#ver-list button[data-ver=\"' + id + '\"]').click()", vid)
        await page.wait_for_function("() => document.getElementById('notice-yes')", timeout=5000); t = await ev("() => $('notice-modal').innerText"); await ev("() => $('notice-no').click()")
        check("versions: Restore asks first, and No changes nothing", "restore this version?" in t.lower() and await ev("() => $('charname').value") == "After" and await ev("() => JSON.parse(csGet(KEY)).charname") == "After", t[:120])
        await ev("(id) => document.querySelector('#ver-list button[data-ver=\"' + id + '\"]').click()", vid); await page.wait_for_function("() => document.getElementById('notice-yes')", timeout=5000)
        async with page.expect_navigation(wait_until="load", timeout=180000): await ev("() => $('notice-yes').click()")
        await page.wait_for_function("typeof _initDone !== 'undefined' && _initDone === true", timeout=120000)
        check("versions: Yes puts the old state back after a reload", await ev("() => $('charname').value") == "Before", await ev("() => $('charname').value"))
        v = await ev("() => idbVersAll().then(l => l.map(x => [x.kind, JSON.parse(x.data).charname]))"); check("versions: the state that the restore replaced is a version too, so the restore can be reversed", ["restore", "After"] in v, v)
        check("versions: the other characters are still there", await ev(SLOTS) == sorted([n for n in s2 if n != "Home"] + ["Before"]), await ev(SLOTS))
        check("no page error", page.errs == [], page.errs)
        await b.close()
    print("\n" + ("ALL PASS" if not tc.fails else f"{len(tc.fails)} FAILED"))
    return 1 if tc.fails else 0

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
