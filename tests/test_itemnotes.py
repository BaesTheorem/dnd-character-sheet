"""Notes on inventory rows (2.210.0): the note button, the hover card, and the note staying with its row through every
operation that moves, removes, saves or loads rows.
Usage: python3 tests/test_itemnotes.py"""
import asyncio
import sys

import test_choices as tc
from playwright.async_api import async_playwright

SEED = """() => { ["Longsword","Backpack","Zorblax's Key","Torch"].forEach(n => addInvItem(n, 1)); compute(); }"""
ROWS = "() => getInvData().filter(r => r.name).map(r => [r.name.split(',')[0], r.note])"
CARD = "() => { const p = $('preview-card-pop'); return p && p.style.display !== 'none' ? p.innerText : ''; }"

async def main():
    check = tc.check
    async with async_playwright() as pw:
        b = await pw.chromium.launch(); page = await tc.boot(b, tc.ROOT / "index.html")
        await page.evaluate(SEED); await page.evaluate("() => showPage('inv')")
        ix = lambda n: page.evaluate("(n) => getInvData().findIndex(r => r.name.startsWith(n))", n)
        async def note(n, text):
            await page.locator(f"#invnote-{await ix(n)}").click(); await page.locator("#inv-note-text").fill(text); await page.locator("#inv-note-done").click()
        async def hover(sel):
            await page.mouse.move(2, 2); await page.locator(sel).hover(); return await page.evaluate(CARD)
        rows = await page.evaluate("() => [document.querySelectorAll('.invtable .inv-note').length, NINV]"); check("a note button on every row", rows[0] == rows[1] and rows[0] >= 4, rows)
        await note("Longsword", "Knotted.\n<b>Frayed</b> end"); await note("Zorblax", "Opens the crypt")
        i = await ix("Longsword"); c = await hover(f"#invname-{i}")
        check("the hover card of a sourcebook item has the note, as plain text, above the item's data", "<b>Frayed</b> end" in c and 0 < c.find("Knotted.") < c.lower().find("weight"), c)
        z = await ix("Zorblax"); c = await hover(f"#invname-{z}"); check("an item that no book has gets a card for its note", "Zorblax's Key" in c and "Opens the crypt" in c, c)
        c = await hover(f"#invnote-{z}"); check("hover on the button shows the same card", "Opens the crypt" in c, c)
        c = await hover(f"#invname-{await ix('Torch')}"); check("an item with no note shows no note", c and await page.evaluate("() => !document.querySelector('#preview-card-pop .pc-note')"), c)
        t = await ix("Torch"); st = await page.evaluate("([a, b]) => [a, b].map(i => $('invnote-'+i).classList.contains('has-note'))", [i, t]); check("the button shows which rows have a note", st == [True, False], st)

        want = {"Longsword": "Knotted.\n<b>Frayed</b> end", "Backpack": "", "Zorblax's Key": "Opens the crypt", "Torch": ""}
        same = lambda r: dict(r) == want
        await page.evaluate("(z) => moveInvRow(z, 0)", z); r = await page.evaluate(ROWS); check("a moved row keeps its note", same(r) and r[0][0] == "Zorblax's Key", r)
        await page.evaluate("() => { const i = getInvData().findIndex(r => r.name.startsWith('Longsword')); invEnterNewRow(i); }"); r = await page.evaluate("() => [getInvData().filter(r => !r.name).map(r => r.note), getInvData().length]"); check("a new row starts with no note", r[0] and not any(r[0]), r)
        await page.evaluate("() => applyEquipmentText(equipmentTextLines())"); check("the Classic equipment editor keeps notes", same(await page.evaluate(ROWS)))
        d = await page.evaluate("() => collect()"); await page.evaluate("(d) => { applyAll({...d, invNotes: undefined}); }", d); gone = await page.evaluate(ROWS)
        await page.evaluate("(d) => applyAll(d)", d); check("save and load keep notes, and a character without notes shows none", same(await page.evaluate(ROWS)) and not any(n for _, n in gone), [gone, d.get("invNotes")])
        hits = await page.evaluate("() => _searchItems().filter(x => /crypt/.test(x.text)).map(x => [x.text, x.page])"); check("Search finds a note", hits == [["Zorblax's Key: Opens the crypt", "inv"]], hits)
        await page.evaluate("() => { showPage('inv'); }"); await page.locator(f"#invdel-{await ix('Zorblax')}").click(); r = await page.evaluate(ROWS)
        check("delete takes the note with the row, and the next row does not get it", len(r) == 3 and not any("crypt" in n for _, n in r), r)
        await page.locator("#undo-btn").click(); await page.wait_for_timeout(200); check("Undo brings the note back", same(await page.evaluate(ROWS)), await page.evaluate(ROWS))

        i = await ix("Longsword"); await page.locator(f"#invnote-{i}").click(); await page.locator("#inv-note-text").press("Escape")
        f = await page.evaluate("() => [!$('inv-note-pop'), document.activeElement.id]"); check("Escape closes the editor and the focus returns to the button", f == [True, f"invnote-{i}"], f)
        await page.locator(f"#invnote-{i}").click(); await page.screenshot(path=str(tc.OUT / "itemnotes.png")); await page.mouse.click(5, 5); check("a click outside closes it", await page.evaluate("() => !$('inv-note-pop')"))
        await hover(f"#invname-{i}"); await page.screenshot(path=str(tc.OUT / "itemnotes-card.png"))
        await note("Longsword", "  "); check("an emptied note is gone", await page.evaluate("(i) => !rowNote(i) && !$('invnote-'+i).classList.contains('has-note')", i))
        await page.evaluate("() => { growInvTo(NINV+1); }"); await page.locator("#invnote-" + str(await page.evaluate("() => NINV-1"))).click(); check("a row with no name asks for the name", await page.evaluate("() => !$('inv-note-pop') && document.activeElement.id === 'invname-'+(NINV-1)"))
        check("no page error", page.errs == [], page.errs)

        ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True); ph = await ctx.new_page()
        await ph.goto((tc.ROOT / "index.html").as_uri(), wait_until="load", timeout=180000); await ph.wait_for_function("typeof _initDone !== 'undefined' && _initDone === true", timeout=120000)
        await ph.evaluate("dismissIntro()"); await ph.evaluate(SEED); await ph.evaluate("() => { characterCreated = true; compute(); showPage('inv'); }"); await ph.wait_for_timeout(500)
        k = await ph.evaluate("() => getInvData().findIndex(r => r.name.startsWith('Zorblax'))"); await ph.locator(f"#invnote-{k}").tap(); await ph.locator("#inv-note-text").fill("Opens the crypt")
        m = await ph.evaluate("(k) => { const p = $('inv-note-pop').getBoundingClientRect(), b = $('invnote-'+k).getBoundingClientRect(), n = $('invname-'+k).getBoundingClientRect(); return {in: p.left >= 0 && p.right <= innerWidth && p.top >= 0 && p.bottom <= innerHeight, btn: Math.min(b.width, b.height), name: n.width, side: document.documentElement.scrollWidth <= innerWidth}; }", k)
        await ph.screenshot(path=str(tc.OUT / "itemnotes-phone.png")); check("phone: the editor is on the screen, the button is at least 24 px, no sideways scroll", m["in"] and m["btn"] >= 24 and m["side"] and m["name"] > 100, m)
        await ph.locator("#inv-note-done").tap(); await ph.locator(f"#invname-{k}").tap(); await ph.wait_for_timeout(200); c = await ph.evaluate(CARD); check("phone: a tap on the name shows the note", "crypt" in c, c)
        await b.close()
    print("\n" + ("ALL PASS" if not tc.fails else f"{len(tc.fails)} FAILED"))
    return 1 if tc.fails else 0

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
