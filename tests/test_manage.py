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
DRAG = """async ([from, to, frac, sel]) => { sel = sel || '.inv-cols'; const dt = new DataTransfer(), h = document.querySelector(sel + ' tr[data-r="' + from + '"] .invdrag'), t = document.querySelector(sel + ' tr[data-r="' + to + '"] td');
  const b = t.closest("tr").getBoundingClientRect(), y = b.top + b.height * (frac == null ? 0.5 : frac);
  const f = (el, type) => el.dispatchEvent(new DragEvent(type, {bubbles:true, cancelable:true, dataTransfer:dt, clientX:b.left + 20, clientY:y}));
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
        mark = await ev(DRAG, [4, 0, 0.2]); r = await ev(NAMES); check("rows: a drag onto a plain row takes the item out of the container", r[0] == ["Torch", ""] and "drop-target" in mark, [mark, r])
        check("rows: no row keeps a drag mark", await ev("() => document.querySelectorAll('.inv-cols tr.drop-target, .inv-cols tr.drop-into, .invtable tr.dragging').length") == 0)
        # Drop zones (2.216.0): the pointer position on the target row decides the result.
        keep = await ev("() => [getInvData(), [...userContainers]]")
        await ev("""() => { growInvTo(8); const a = getInvData().map(() => ({name:"", qty:"", unit:"", cont:"", equip:false, note:""})); ["Dagger", "Backpack", "Torch", "Bedroll", "Pouch", "Crowbar", "Lamp"].forEach((n, i) => { a[i].name = n; a[i].qty = "1"; }); a[2].cont = a[3].cont = "Backpack"; userContainers = new Set(["pouch"]); setInvData(a); }""")
        h = await ev("() => document.querySelector('.inv-cols tr[data-r=\"1\"]').getBoundingClientRect().height"); check("zones: the inventory rows have a height, so the pointer position counts", h > 10, h)
        mark = await ev(DRAG, [5, 1, 0.15]); r = await ev(NAMES)
        check("zones: the top of a container row puts the item above the container, not in it", r[:3] == [["Dagger", ""], ["Crowbar", ""], ["Backpack", ""]] and "drop-target" in mark and "drop-into" not in mark, [mark, r])
        mark = await ev(DRAG, [1, 2, 0.7]); r = await ev(NAMES)
        check("zones: the lower part of a container row puts the item in it, as the first item", r[:3] == [["Dagger", ""], ["Backpack", ""], ["Crowbar", "Backpack"]] and "drop-into" in mark, [mark, r])
        mark = await ev(DRAG, [0, 3, 0.8]); r = await ev(NAMES)
        check("zones: the bottom half of a plain row puts the item below it, with a line below, and the item goes into the container of that row", r[:5] == [["Backpack", ""], ["Crowbar", "Backpack"], ["Torch", "Backpack"], ["Dagger", "Backpack"], ["Bedroll", "Backpack"]] and "drop-after" in mark and "drop-target" not in mark, [mark, r])
        mark = await ev(DRAG, [3, 5, 0.2]); r = await ev(NAMES)
        check("zones: an item from a container that lands above a different container is in no container", r[3:6] == [["Bedroll", "Backpack"], ["Dagger", ""], ["Pouch", ""]] and "drop-target" in mark, [mark, r])
        mark = await ev(DRAG, [5, 2, 0.2]); r = await ev(NAMES)
        check("zones: a container that lands beside an item in a container goes into that container", r[:4] == [["Backpack", ""], ["Crowbar", "Backpack"], ["Pouch", "Backpack"], ["Torch", "Backpack"]], [mark, r])
        await ev(DRAG, [5, 2, 0.7]); r0 = await ev(NAMES); check("zones: an item goes into the container that is in a container", r0[2:4] == [["Pouch", "Backpack"], ["Dagger", "Pouch"]], r0)
        m1 = await ev(DRAG, [0, 3, 0.5]); m2 = await ev(DRAG, [0, 2, 0.7]); r = await ev(NAMES)
        check("zones: a container cannot go into its own contents, at each depth, and the row shows no mark", r == r0 and "drop-" not in m1 and "drop-" not in m2, [m1, m2, r])
        m1 = await ev(DRAG, [3, 3, 0.5]); check("zones: a drop on the same row changes nothing and shows no mark", await ev(NAMES) == r0 and "drop-" not in m1, m1)
        mark = await ev(DRAG, [0, 6, 0.8]); r = await ev(NAMES)
        check("zones: a moved container takes the contents of the container in it too", r == [["Lamp", ""], ["Backpack", ""], ["Crowbar", "Backpack"], ["Pouch", "Backpack"], ["Dagger", "Pouch"], ["Torch", "Backpack"], ["Bedroll", "Backpack"]] and "drop-after" in mark, [mark, r])
        mark = await ev(DRAG, [0, 1, 0.1]); r = await ev(NAMES); check("zones: a drop above the row directly below changes nothing", r[0] == ["Lamp", ""] and r[1] == ["Backpack", ""], [mark, r])
        await page.locator('.inv-cols tr[data-r="6"] .invdrag').drag_to(page.locator('.inv-cols tr[data-r="1"]'), target_position={"x": 80, "y": 3}); r = await ev(NAMES)
        check("zones: a real pointer drag to the top edge of a container puts the item above it", r[:3] == [["Lamp", ""], ["Bedroll", ""], ["Backpack", ""]], r)
        await page.locator('.inv-cols tr[data-r="1"] .invdrag').drag_to(page.locator('.inv-cols tr[data-r="2"]'), target_position={"x": 80, "y": 20}); r = await ev(NAMES)
        check("zones: a real pointer drag to the lower part of a container puts the item in it", r[:3] == [["Lamp", ""], ["Backpack", ""], ["Bedroll", "Backpack"]], r)
        check("zones: no row keeps a drag mark", await ev("() => document.querySelectorAll('.inv-cols tr.drop-target, .inv-cols tr.drop-after, .inv-cols tr.drop-into, .invtable tr.dragging').length") == 0)
        xk = await ev("() => [getXeqData(), [...xeqUserContainers]]")
        await ev("""() => { growXeqTo(5); const a = getXeqData().map(() => ({name:"", qty:"", loc:"", cont:""})); ["Tent", "Chest", "Saddle", "Anvil"].forEach((n, i) => { a[i].name = n; }); xeqUserContainers = new Set(["chest"]); setXeqData(a); const t = document.querySelector('.xeq-cols'); if(!t.getBoundingClientRect().height){ const pg = t.closest('.page'); if(pg && pg.id) showPage(pg.id.replace(/^page-/, '')); } }""")
        XN = "() => getXeqData().filter(r => r.name).map(r => [r.name, r.cont || ''])"
        h = await ev("() => document.querySelector('.xeq-cols tr[data-r=\"1\"]').getBoundingClientRect().height"); check("zones: the Extra Equipment rows have a height", h > 10, h)
        m1 = await ev(DRAG, [3, 1, 0.15, ".xeq-cols"]); r1 = await ev(XN); m2 = await ev(DRAG, [3, 2, 0.7, ".xeq-cols"]); r2 = await ev(XN); m3 = await ev(DRAG, [0, 3, 0.8, ".xeq-cols"]); r3 = await ev(XN)
        check("zones: Extra Equipment uses the same rules (above a container, into it, and below a row in it)", r1 == [["Tent", ""], ["Anvil", ""], ["Chest", ""], ["Saddle", ""]] and "drop-target" in m1 and r2 == [["Tent", ""], ["Anvil", ""], ["Chest", ""], ["Saddle", "Chest"]] and "drop-into" in m2 and r3 == [["Anvil", ""], ["Chest", ""], ["Saddle", "Chest"], ["Tent", "Chest"]] and "drop-after" in m3, [m1, r1, m2, r2, m3, r3])
        await ev("([d, u, x, xu]) => { while(d.length < NINV) d.push({}); while(x.length < NXEQ) x.push({}); userContainers = new Set(u); setInvData(d); xeqUserContainers = new Set(xu); setXeqData(x); }", [keep[0], keep[1], xk[0], xk[1]])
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
        # ---- default containers (2.217.0) and the scores of the ASI window in the builder
        r = await ev("""() => { showPage("inv"); growInvTo(6); const a = getInvData().map(() => ({name:"", qty:"", unit:"", cont:"", equip:false, note:""})); ["Chest", "Sack", "Pouch", "Crowbar", "Torch"].forEach((n, i) => { a[i].name = n; a[i].qty = "1"; }); userContainers = new Set(); setInvData(a);
          return [[0, 1, 2, 3].map(isContainerRow), ["Chest", "Sack", "Pouch"].map(n => DATA.itemNames.includes(n)), ["chest", "sack", "pouch"].some(n => weightlessContainerSet().has(n))]; }""")
        check("containers (2.217.0): Chest, Sack and Pouch are containers with no setup, a Crowbar is not, and their contents keep their weight", r == [[True, True, True, False], [True, True, True], False], r)
        mark = await ev(DRAG, [4, 2, 0.7]); r = await ev(NAMES); check("containers: a drag puts an item in a Pouch", ["Torch", "Pouch"] in r and "drop-into" in mark, [mark, r])
        STRIP = "() => [...document.querySelectorAll('#asi-list .asi-score')].map(d => d.textContent).join(' ')"
        await ev("() => { genMode = 'manual'; ABKEYS.forEach(k => { manualScores[k] = '10'; }); }")
        await ev(tc.JS_FS_NEW, ["Fighter", 4, "Human (Variant)", "Fey Touched", None, None, None])
        await ev("() => { const s = document.querySelector('.rc-featabil'); s.value = 'int'; s.dispatchEvent(new Event('change', {bubbles:true})); openAsiModal(); }"); s0 = await ev(STRIP)
        check("ASI window in the builder (2.217.0): the scores have the +1 of the half-feat of the race, with no visit to the Ability Scores step", "Int11" in s0 and "Cha10" in s0, s0)
        await ev("() => { const r = document.querySelector('.asi-type-r[value=asi]'); r.checked = true; r.dispatchEvent(new Event('change', {bubbles:true})); const a = document.querySelector('.asi-ab[data-which=ab1]'); a.value = 'str'; a.dispatchEvent(new Event('change', {bubbles:true})); }"); s1 = await ev(STRIP)
        check("ASI window in the builder: a change in the window keeps that +1 and adds its own", "Int11" in s1 and "Str11" in s1, s1)
        await ev("() => { const r = document.querySelector('.asi-type-r[value=feat]'); r.checked = true; r.dispatchEvent(new Event('change', {bubbles:true})); const f = [...document.querySelectorAll('.asi-feat-radio')].find(x => x.value === 'Actor'); f.checked = true; f.dispatchEvent(new Event('change', {bubbles:true})); }"); s2 = await ev(STRIP)
        check("ASI window in the builder: a half-feat of a class slot and the half-feat of the race both count", "Int11" in s2 and "Cha11" in s2 and "Str10" in s2, s2)
        await ev("() => { $('asimodal').classList.remove('open'); createCharacter(); $('toolmodal').classList.remove('open'); toolPickMatches = []; openAsiModal(); }"); s3 = await ev(STRIP); sc = await ev("() => [finalScore('int'), finalScore('cha'), bonusVals.feat.int, bonusVals.feat.cha]")
        check("ASI window: the finished character has the same scores, each +1 one time", "Int11" in s3 and "Cha11" in s3 and sc == [11, 11, 1, 1], [s3, sc])
        # ---- a spell that another class has gets a mark in the list of this class, and stays a free pick (2.220.0; 2.219.0 locked it)
        ROW = """([key, n]) => { const el = [...document.querySelectorAll('#wiz-spells .sp-pick-cb')].find(e => e.dataset.caster === key && e.value === n); if(!el) return null; const r = el.closest('.pick-item');
          return {on: el.checked, off: el.disabled, locked: r.classList.contains('pick-locked'), why: (r.querySelector('.pick-via') || {}).textContent || ''}; }"""
        CLICK = "([key, n]) => { const el = [...document.querySelectorAll('#wiz-spells .sp-pick-cb')].find(e => e.dataset.caster === key && e.value === n); el.checked = !el.checked; el.dispatchEvent(new Event('change', {bubbles:true})); }"
        CNT = "(key) => [...document.querySelectorAll('#wiz-spells .sp-pick-count')].filter(c => c.dataset.caster === key).map(c => c.textContent)"
        free = {"on": False, "off": False, "locked": False, "why": ""}; mark = dict(free, why="known via Wizard")
        await ev("() => { $('asimodal').classList.remove('open'); genMode = 'manual'; ABKEYS.forEach(k => { manualScores[k] = '14'; }); }"); await ev(tc.JS_FS_NEW, ["Wizard", 3, None, None, None, None, None])
        await ev("() => { addClassToBuild('Sorcerer'); wizClasses[1].level = 3; syncBuildToSheet(); renderBuilder(); }")
        r0 = await ev(ROW, ["Sorcerer", "Magic Missile"]); await ev(CLICK, ["Wizard", "Magic Missile"]); await ev(CLICK, ["Wizard", "Fire Bolt"])
        r1 = await ev(ROW, ["Sorcerer", "Magic Missile"]); r2 = await ev(ROW, ["Sorcerer", "Fire Bolt"]); w = await ev(ROW, ["Wizard", "Magic Missile"]); cn = await ev(CNT, "Sorcerer")
        check("multiclass spells (2.220.0): a spell and a cantrip picked as a wizard get the mark \"known via Wizard\" in the sorcerer list, and the rows stay free picks with no lock", r0 == free and r1 == mark and r2 == mark and w == dict(free, on=True) and cn[0].startswith("0/") and cn[1].startswith("0/"), [r0, r1, r2, w, cn])
        await ev("() => renderBuilder()"); check("multiclass spells: a new draw of the step keeps the mark", await ev(ROW, ["Sorcerer", "Magic Missile"]) == mark)
        await ev(CLICK, ["Sorcerer", "Magic Missile"]); r3 = await ev(ROW, ["Sorcerer", "Magic Missile"]); w = await ev(ROW, ["Wizard", "Magic Missile"]); cn = await ev(CNT, "Sorcerer"); pk = await ev("() => wizSpells.Sorcerer.spells")
        check("multiclass spells: the marked spell is also a pick of the sorcerer when the player selects it: it counts, and each list names the other class", r3 == dict(mark, on=True) and w == {"on": True, "off": False, "locked": False, "why": "known via Sorcerer"} and cn[1].startswith("1/") and pk == ["Magic Missile"], [r3, w, cn, pk])
        await ev(CLICK, ["Wizard", "Magic Missile"]); r4 = await ev(ROW, ["Sorcerer", "Magic Missile"]); w = await ev(ROW, ["Wizard", "Magic Missile"])
        check("multiclass spells: the spell removed from the wizard loses the mark in the sorcerer list, and the wizard list keeps the mark of the sorcerer", r4 == dict(free, on=True) and w == dict(free, why="known via Sorcerer"), [r4, w])
        sp = await ev("""() => { createCharacter(); $('toolmodal').classList.remove('open'); toolPickMatches = []; const on = i => { const o = []; Object.values(spellEntriesByInst[i] || {}).forEach(a => (a || []).forEach(r => { if(r.name) o.push(r.name); })); return o; };
          return [on(0), on(findSheetForClass('Sorcerer'))]; }""")
        check("multiclass spells: the finished character has each spell on the sheet of the class that picked it", "Fire Bolt" in sp[0] and "Magic Missile" not in sp[0] and sp[1] == ["Magic Missile"], sp)
        # all spell sheets on the one Spells page (2.221.0). Before 2.220.0 the Universal layout had no way to the second sheet.
        TABS = "() => [...document.querySelectorAll('#ucs-tabbar .ucs-tab, #pagetabs .ptab')].filter(t => t.getBoundingClientRect().height).map(t => t.textContent + (t.classList.contains('active') ? '*' : ''))"
        BOXES = """() => { const o = []; for(let i=0;i<spellSheets;i++){ const pg = $('page-' + sx(i, 'spells')), r = pg.getBoundingClientRect(); o.push({cls: sEl(i, 'spellclass').value, top: Math.round(r.top + scrollY), h: Math.round(r.height), w: Math.round(r.width), left: Math.round(r.left),
          shown: [...pg.querySelectorAll('input')].filter(x => x.value && x.getBoundingClientRect().height > 0).map(x => x.value)}); } return o; }"""
        await ev("() => showPage('spells')"); t = await ev(TABS); bx = await ev(BOXES); lay = await ev("() => document.body.classList.contains('ucs-layout')")
        check("spell sheets (2.221.0): the Universal layout has one Spells tab and no tab for a second sheet", lay and [x for x in t if x.startswith("Spells")] == ["Spells*"], t)
        check("spell sheets: the Spells page shows the wizard sheet and, below it, the sorcerer sheet with its spell, in the same column and with no overlap", len(bx) == 2 and [x["cls"] for x in bx] == ["Wizard", "Sorcerer"] and bx[0]["h"] > 100 and bx[1]["h"] > 100 and bx[1]["top"] >= bx[0]["top"] + bx[0]["h"]
              and bx[0]["left"] == bx[1]["left"] and bx[0]["w"] == bx[1]["w"] and "Fire Bolt" in bx[0]["shown"] and "Magic Missile" in bx[1]["shown"], bx)
        rail = await ev("() => { const r = $('ucs-skills').getBoundingClientRect(), p = $('page-spells__1').getBoundingClientRect(); return [Math.round(r.right), Math.round(p.left)]; }"); check("spell sheets: the second sheet is in the page column, to the right of the skills column", rail[1] >= rail[0], rail)
        await ev("() => { showPage('inv'); showPage('spells__1'); }"); v = await ev("() => [$('page-spells').classList.contains('active'), $('page-spells__1').classList.contains('active'), Math.round($('page-spells__1').getBoundingClientRect().top), activeSpellInst()]"); t = await ev(TABS)
        check("spell sheets: a jump to the second sheet opens the Spells page at that sheet", v[0] and v[1] and -5 <= v[2] <= 140 and v[3] == 1 and "Spells*" in t, [v, t])
        await ev("() => showPage('inv')"); v = await ev("() => [$('page-spells').classList.contains('active'), $('page-spells__1').classList.contains('active'), $('page-spells__1').getBoundingClientRect().height, activeSpellInst()]"); check("spell sheets: a different tab hides each spell sheet", v == [False, False, 0, -1], v)
        d = await ev("() => collect()"); await ev("(d) => applyAll(d)", d); await ev("() => showPage('spells')"); b2 = await ev(BOXES)
        check("spell sheets: a load of the character gives the same page", [x["cls"] for x in b2] == ["Wizard", "Sorcerer"] and b2[1]["top"] >= b2[0]["top"] + b2[0]["h"] and "Magic Missile" in b2[1]["shown"] and await ev("() => document.querySelectorAll('#spell-pages > .page').length") == 2, b2)
        await ev("() => setSpellSheets(1)")   # a new character: no sheet of the last one
        await ev(tc.JS_FS_NEW, ["Cleric", 1, None, None, None, None, None]); sub = await ev("() => { const c = findBy(DATA.classes, 'Cleric'), s = (c.subclasses || []).find(x => /Life/.test(x.name)); wizClasses[0].sub = s.name; addClassToBuild('Paladin'); wizClasses[1].level = 2; syncBuildToSheet(); renderBuilder(); return [s.name, wizCasters().map(c => c.key)]; }")
        key = next(k for k in sub[1] if k.startswith("Paladin")); r = await ev(ROW, [key, "Bless"]); r5 = await ev(ROW, [key, "Shield of Faith"])
        check("multiclass spells: a spell that the subclass of one class gives outright has the mark in the list of the other class (Bless of the Life domain, for a paladin), and stays a free pick", bool(r) and r == dict(free, why=r["why"]) and r["why"].startswith("prepared via Cleric") and r5 == free, [sub, r, r5])
        await ev("() => { wizClasses.length = 1; syncBuildToSheet(); renderBuilder(); createCharacter(); $('toolmodal').classList.remove('open'); toolPickMatches = []; showPage('spells'); }"); t = await ev(TABS)
        check("spell sheets: a character with one spellcasting class has the one sheet on the page", [x for x in t if x.startswith("Spells")] == ["Spells*"] and await ev("() => document.querySelectorAll('#spell-pages > .page').length") == 1, t)
        await b.close()
    print("\n" + ("ALL PASS" if not tc.fails else f"{len(tc.fails)} FAILED"))
    return 1 if tc.fails else 0

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
