"""Content tools with no test before the audit of 2026-12-28: homebrew spells and creatures in the Homebrew Studio,
the export and import of a homebrew source, the export and the delete of sourcebooks, and the import of a filled
PDF form (the official sheet).
Usage: python3 tests/test_content.py"""
import asyncio
import base64
import io
import json
import sys
import zipfile
import zlib

import test_choices as tc
from playwright.async_api import async_playwright

SET = """(o) => { for(const [id, v] of Object.entries(o)){ const e = $(id); if(typeof v === "boolean") e.checked = v; else e.value = v; e.dispatchEvent(new Event("input", {bubbles:true})); e.dispatchEvent(new Event("change", {bubbles:true})); } }"""
SRC = "() => { const s = homebrewSources[_hbCurId]; return {name: s.name, spells: s.spells || {}, monsters: s.monsters || {}}; }"
SLOTS = "() => characterSlots().map(c => ({name: c.name, d: JSON.parse(csGet(c.key))}))"

def pdf():
    """A small PDF with form fields in three places: plain objects, a hex string in UTF-16, and a compressed object
    stream. One text field has no value and stands before a field that has one."""
    stm = zlib.compress(b"<< /T (HPMax) /V (38) >>\n<< /T (ST Strength) /V (+5) >>\n<< /T (Athletics) /V (+5) >>\n<< /T (Stealth ) /V (+2) >>\n<< /T (Wpn Name) /V (Maul \\(silvered\\)) >>\n<< /T (Wpn1 AtkBonus) /V (+5) >>\n<< /T (Wpn1 Damage) /V (2d6+3 bludgeoning) >>")
    name16 = (b"\xfe\xff" + "Zoë Ardent".encode("utf-16-be")).hex().upper().encode()
    return (b"%PDF-1.6\n1 0 obj\n<< /T (CharacterName) /V <" + name16 + b"> >>\nendobj\n"
            b"2 0 obj\n<< /T (ClassLevel) /V (Barbarian 3) /Kids [ << /T (Inner) >> ] >>\nendobj\n"
            b"3 0 obj\n<< /T (Background) >>\nendobj\n4 0 obj\n<< /T (Race ) /V (Half-Orc) >>\nendobj\n"
            b"5 0 obj\n<< /T (STR) /V (16) >>\nendobj\n6 0 obj\n<< /T (DEX) /V (14) >>\nendobj\n7 0 obj\n<< /T (ProfBonus) /V (+2) >>\nendobj\n"
            b"8 0 obj\n<< /T (Check Box 11) /V /Yes >>\nendobj\n9 0 obj\n<< /T (Equipment) /V (Greataxe\\nRope) >>\nendobj\n10 0 obj\n<< /T (GP) /V (15) >>\nendobj\n"
            b"11 0 obj\n<< /Type /ObjStm /N 7 /First 0 /Filter /FlateDecode /Length " + str(len(stm)).encode() + b" >>\nstream\n" + stm + b"\nendstream\nendobj\n"
            b"12 0 obj\n<< /Length 30 >>\nstream\n(( << /T (Fake) /V (no) >> ((\nendstream\nendobj\n%%EOF\n")

async def main():
    check = tc.check
    async with async_playwright() as pw:
        b = await pw.chromium.launch(); page = await tc.boot(b, tc.ROOT / "index.html"); ev = page.evaluate
        asks = []; answer = [True]; page.on("dialog", lambda d: (asks.append(d.message), asyncio.ensure_future(d.accept() if answer[0] else d.dismiss())))
        outside = []; page.on("request", lambda r: outside.append(r.url) if r.url.startswith("http") and "//localhost:" not in r.url else None)   # the sheet asks the 5etools server of this computer for its book list
        await ev("""() => { window.__dl = []; download = (data, name, mime) => { window.__dl.push({name, mime, text: typeof data === "string" ? data : null, b64: typeof data === "string" ? null : btoa(Array.from(data, c => String.fromCharCode(c)).join(""))}); };
          window.__st = []; const f = flashStatus; flashStatus = (m, ms) => { window.__st.push(m); f(m, ms); }; }""")
        st = lambda: ev("() => window.__st.splice(0).join(' | ')")

        # ---- homebrew spell
        await ev("""() => { openHbStudio(); $("hb-src-new").click(); document.querySelector("[data-hbtype=spells]").click(); $("hb-new-spell").click(); }"""); src0 = (await ev(SRC))["name"]
        await ev("() => $('hbf-save').click()"); check("homebrew spell: a spell with no name is not saved", "Name the spell" in await st() and (await ev(SRC))["spells"] == {})
        await ev(SET, {"hbf-name": "Thornlash", "hbf-level": "2", "hbf-school": await ev("() => [...$('hbf-school').options].map(o => o.value).filter(Boolean)[0]"), "hbf-time": "1 action", "hbf-range": "30 feet", "hbf-duration": "Concentration, up to 1 minute",
                       "hbf-v": True, "hbf-s": True, "hbf-m": True, "hbf-material": "a thorn", "hbf-conc": True, "hbf-text": "A vine deals 2d8 piercing damage.", "hbf-higher": "1d8 more for each slot level above 2nd."})
        await ev("() => $('hbf-save').click()"); sp = (await ev(SRC))["spells"].get("thornlash")
        check("homebrew spell: Save puts the spell in the source with each field", bool(sp) and [sp["name"], sp["level"], sp["components"], sp["conc"], sp["ritual"], sp["material"], sp["range"]] == ["Thornlash", 2, "VSM", True, False, "a thorn", "30 feet"] and "Saved" in await st(), sp)
        d = await ev("() => { const d = spellData('thornlash'); return d && [d.level, /2d8 piercing/.test(JSON.stringify(d))]; }"); check("homebrew spell: the sheet finds it by name", d == [2, True], d)
        await ev("() => $('hb-new-spell').click()"); await ev(SET, {"hbf-name": "THORNLASH", "hbf-level": "1"}); await ev("() => $('hbf-save').click()")
        check("homebrew spell: a second spell with the same name is refused", "already exists" in await st() and (await ev(SRC))["spells"]["thornlash"]["level"] == 2); await ev("() => $('hbf-cancel').click()")
        await ev("() => hbOpenForm('thornlash')"); v = await ev("() => [$('hbf-name').value, $('hbf-level').value, $('hbf-conc').checked, $('hbf-text').value]"); await ev(SET, {"hbf-name": "Thornwhip", "hbf-level": "3"}); await ev("() => $('hbf-save').click()"); s = (await ev(SRC))["spells"]
        check("homebrew spell: an edit shows the stored fields, and a new name replaces the old entry", v == ["Thornlash", "2", True, "A vine deals 2d8 piercing damage."] and list(s) == ["thornwhip"] and s["thornwhip"]["level"] == 3 and await ev("() => !spellData('thornlash')"), [v, list(s)])
        await ev("() => { $('hb-src-enabled').checked = false; $('hb-src-enabled').dispatchEvent(new Event('change', {bubbles:true})); }"); off = await ev("() => !spellData('thornwhip')")
        await ev("() => { $('hb-src-enabled').checked = true; $('hb-src-enabled').dispatchEvent(new Event('change', {bubbles:true})); }"); check("homebrew spell: a source that is not enabled gives the sheet no spell", off and await ev("() => !!spellData('thornwhip')"))

        # ---- homebrew creature
        await ev("""() => { document.querySelector("[data-hbtype=creatures]").click(); $("hb-new-creature").click(); }""")
        await ev(SET, {"hbc-name": "Bog Hound", "hbc-size": "Large", "hbc-type": "monstrosity", "hbc-ac": "14", "hbc-hp": "45", "hbc-hpf": "6d10+12", "hbc-speed": "40 ft., swim 30 ft.", "hbc-str": "17", "hbc-dex": "13", "hbc-con": "15", "hbc-cr": "5",
                       "hbc-save": "Dex +4", "hbc-traits": "Keen Smell. Advantage on Perception checks that use smell.\n\nIt does not sleep.", "hbc-actions": "Bite: Melee Weapon Attack: +6 to hit, 2d6+3 piercing damage."})
        await page.locator("#hbc-save").click(); await page.locator("#hbc-save").fill("Dex +4, Con +5")
        check("homebrew creature: a click in the Saving throws field does not save the creature (2.213.0)", (await ev(SRC))["monsters"] == {} and await ev("() => document.querySelectorAll('#hbc-save').length") == 1, (await ev(SRC))["monsters"])
        await page.locator("#hbc-savebtn").click(); m = (await ev(SRC))["monsters"].get("bog hound")
        check("homebrew creature: the Save creature button saves it with each field", bool(m) and [m["size"], m["type"], m["ac"], m["hp"], m["hpFormula"], m["str"], m["int"], m["save"], m["cr"]] == ["Large", "monstrosity", 14, 45, "6d10+12", 17, None, "Dex +4, Con +5", "5"], m)
        check("homebrew creature: challenge 5 gives a proficiency bonus of +3, and the text becomes named traits and actions",
              bool(m) and m["pb"] == 3 and m["traits"] == [{"name": "Keen Smell", "text": "Advantage on Perception checks that use smell."}, {"name": "Trait", "text": "It does not sleep."}] and m["actions"][0]["name"] == "Bite", m and [m["pb"], m["traits"], m["actions"]])
        pick = await ev("() => [!!monsterByName('bog hound'), [...$('monster-options').options].some(o => o.value === 'Bog Hound')]"); check("homebrew creature: the companion picker offers it", pick == [True, True], pick)
        await ev("() => $('hb-new-creature').click()"); await ev(SET, {"hbc-name": "bog hound"}); await page.locator("#hbc-savebtn").click(); check("homebrew creature: a second creature with the same name is refused", "already exists" in await st()); await ev("() => $('hbc-cancel').click()")

        # ---- homebrew source: export, delete, import
        await ev("() => $('hb-src-export').click()"); dl = await ev("() => window.__dl.splice(0)"); out = json.loads(dl[0]["text"]) if dl and dl[0]["text"] else {}
        check("homebrew source: the export is one JSON file named for the source, with the spell and the creature", len(dl) == 1 and dl[0]["name"] == src0 + " (homebrew).json" and out.get("_meta", {}).get("homebrew") is True and list(out.get("spells", {})) == ["thornwhip"] and list(out.get("monsters", {})) == ["bog hound"], [dl and dl[0]["name"], list(out)])
        answer[0] = False; await ev("() => hbDeleteCreature('Bog Hound')"); kept = "bog hound" in (await ev(SRC))["monsters"]; answer[0] = True; await ev("() => { hbDeleteCreature('Bog Hound'); hbDeleteSpell('Thornwhip'); }"); s = await ev(SRC)
        check("homebrew source: delete asks first, Cancel keeps the entry, OK removes it from the source and the sheet", kept and s["spells"] == {} and s["monsters"] == {} and await ev("() => !spellData('thornwhip') && !monsterByName('bog hound')") and len(asks) == 3, [kept, s, asks])
        await ev("() => $('hb-src-export').click()"); check("homebrew source: an empty source makes no file", await ev("() => window.__dl.length") == 0 and "no content to export" in await st())
        f = tc.OUT / "content-homebrew.json"; f.write_text(json.dumps(out)); g = tc.OUT / "content-book.json"; g.write_text(json.dumps({"races": [], "classes": [], "spells": []})); h = tc.OUT / "content-list.json"; h.write_text(json.dumps({"spells": [{"name": "Glimmer", "level": 0, "text": "Light."}, {"level": 1}]}))
        await page.set_input_files("#hb-import-file", [str(f), str(g), str(h)]); await page.wait_for_function("() => window.__st.some(m => /Imported/.test(m))", timeout=10000); msg = await st(); s = await ev(SRC)
        check("homebrew source: an import brings the file back, takes a plain list, and leaves out a sourcebook file and a spell with no name",
              sorted(s["spells"]) == ["glimmer", "thornwhip"] and list(s["monsters"]) == ["bog hound"] and "2 spells" in msg and "1 monster" in msg and "1 skipped" in msg and await ev("() => !!spellData('thornwhip') && !!monsterByName('bog hound')"), [msg, sorted(s["spells"])])
        d = await ev("() => JSON.parse(localStorage.getItem(HOMEBREW_KEY)).map(s => [s.name, Object.keys(s.spells || {}).length])"); check("homebrew source: the browser store holds it for the next start", [src0, 2] in d, d)
        await ev("() => closeHbStudio()")

        # ---- sourcebooks: export and delete
        books = await ev("() => loadedBooks().filter(n => DATA._meta.raw && DATA._meta.raw[n])"); pick = books[:2]
        await ev("(n) => exportBooksAsJson(n)", pick); dl = await ev("() => window.__dl.splice(0)"); z = zipfile.ZipFile(io.BytesIO(base64.b64decode(dl[0]["b64"]))) if dl and dl[0]["b64"] else None
        inner = [json.loads(z.read(n)) for n in z.namelist()] if z else []
        check("sourcebooks: the export is one zip with one JSON file for each book, and the zip passes its own checksums",
              bool(z) and dl[0]["name"] == "Sourcebooks (2 books).zip" and z.testzip() is None and len(inner) == 2 and [i["_meta"]["book"] for i in inner] == pick and all(isinstance(i.get("spells"), list) for i in inner), [dl and dl[0]["name"], z and z.namelist()])
        await ev("() => exportBooksAsJson(['No Such Book'])"); check("sourcebooks: a book with no data of its own makes no file", await ev("() => window.__dl.length") == 0 and "No per-book data" in await st())
        asks.clear(); n0 = await ev("() => loadedBooks().length"); answer[0] = False; await ev("(n) => deleteBook(n)", pick[0]); check("sourcebooks: delete asks first, and Cancel keeps the book", await ev("() => loadedBooks().length") == n0 and len(asks) == 1 and pick[0] in asks[0]); answer[0] = True
        lacking = await ev("() => loadedBooks().filter(n => !(DATA._meta.raw && DATA._meta.raw[n])).length")
        await ev("() => { window.__reload = 0; reloadAllBooks = async () => { window.__reload++; return false; }; }"); await ev("(n) => deleteBook(n)", pick[0]); msg = await st()
        if lacking: check("sourcebooks: when a book that stays has no data of its own and the server gives none, nothing is deleted", await ev("() => loadedBooks().length") == n0 and "Couldn't delete cleanly" in msg and await ev("() => window.__reload") == 1, msg)
        await ev("() => { DATA._meta.books = DATA._meta.books.filter(n => DATA._meta.raw && DATA._meta.raw[n]); }"); n1 = await ev("() => loadedBooks().length")
        only = await ev("""(n) => { const raw = DATA._meta.raw, mine = new Set((raw[n].spells || []).map(s => s.name)); for(const k in raw) if(k !== n) (raw[k].spells || []).forEach(s => mine.delete(s.name)); const a = [...mine]; return a.length ? a[0] : null; }""", pick[0])
        had = await ev("(s) => s ? !!spellData(s) : null", only); await ev("(n) => deleteBook(n)", pick[0]); await page.wait_for_function("() => window.__st.some(m => /deleted/.test(m))", timeout=120000); await st()
        r = await ev("([n, s]) => [loadedBooks().includes(n), !!DATA._meta.raw[n], loadedBooks().length, s ? !!spellData(s) : null, !!spellData('Fireball') || !!spellData('Fire Bolt')]", [pick[0], only])
        check("sourcebooks: OK removes the book and its data, and the other books stay", r[:3] == [False, False, n1 - 1] and r[4] and (not had or r[3] is False), [r, only, had])
        check("sourcebooks: no request left this computer", outside == [], outside[:3])

        # ---- the PDF form of the official sheet
        n0 = len(await ev(SLOTS)); p = tc.OUT / "content-sheet.pdf"; p.write_bytes(pdf()); await page.set_input_files("#intg-sheet-file", str(p)); await page.wait_for_function("() => document.querySelector('#intg-open-import')", timeout=15000)
        sl = await ev(SLOTS); c = next((x["d"] for x in sl if x["name"] == "Zoë Ardent"), None)
        check("PDF import: a new character from the fields of the file, with the name read from UTF-16 hex", bool(c) and len(sl) == n0 + 1 and c["classlevel"] == "Barbarian 3" and c["race"] == "Half-Orc", [x["name"] for x in sl])
        check("PDF import: a field with no value does not take the value of the next field", bool(c) and c["background"] == "", c and c["background"])
        check("PDF import: the fields of the compressed object stream come in (HP, attack with an escaped parenthesis)", bool(c) and c["hpmax"] == "38" and [c.get("atkname-0"), c.get("atkbonus-0"), c.get("atkdmg-0")] == ["Maul (silvered)", "5", "2d6+3 bludgeoning"], c and [c.get("hpmax"), c.get("atkname-0")])
        check("PDF import: scores, and proficiency from a bonus that is the modifier plus the proficiency bonus (Strength save and Athletics yes, Stealth no)",
              bool(c) and c["manualScores"]["str"] == "16" and c["manualScores"]["dex"] == "14" and c.get("savep-str") is True and c.get("skp-athletics") is True and not c.get("skp-stealth") and not c.get("savep-dex"), c and c["manualScores"])
        check("PDF import: equipment lines and coins, and nothing from the text of a stream that is not an object stream", bool(c) and [c.get("invname-0"), c.get("invname-1")] == ["Greataxe", "Rope"] and c.get("gp") == "15" and "Fake" not in json.dumps(c), c and c.get("invname-0"))
        await ev("() => { $('intg-import-result').innerHTML = ''; }"); q = tc.OUT / "content-empty.pdf"; q.write_bytes(b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"); await page.set_input_files("#intg-sheet-file", str(q)); await page.wait_for_timeout(500)
        check("PDF import: a PDF with no form fields makes no character", len(await ev(SLOTS)) == n0 + 1 and await ev("() => !document.querySelector('#intg-open-import')"))
        check("no page error", page.errs == [], page.errs)
        await b.close()
    print("\n" + ("ALL PASS" if not tc.fails else f"{len(tc.fails)} FAILED"))
    return 1 if tc.fails else 0

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
