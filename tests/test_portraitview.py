"""The portrait box (2.211.0): a click on the picture opens it in full, and one gear holds Replace, Download and Remove.
Usage: python3 tests/test_portraitview.py"""
import asyncio
import base64
import struct
import sys
import zlib

import test_choices as tc
from playwright.async_api import async_playwright


def png(w, h):
    ch = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    rows = b"".join(b"\0" + bytes(v for x in range(w) for v in (40 + x * 180 // w, 60 + y * 150 // h, 130)) for y in range(h))
    return b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + ch(b"IDAT", zlib.compress(rows)) + ch(b"IEND", b"")

SET = "async (u) => { portraitData = {data:u, name:'p.png', type:'image/png'}; renderPortrait(); await $('portrait-img').decode(); if(window._ucsSync) window._ucsSync(); }"
VIEW = """() => { const v = $('img-view'); if(!v) return null; const i = v.querySelector('img'), r = i.getBoundingClientRect(); return {w: Math.round(r.width), h: Math.round(r.height), nw: i.naturalWidth, nh: i.naturalHeight, zoom: v.classList.contains('can-zoom'), full: v.classList.contains('full'), sameSrc: i.src === portraitData.data}; }"""
VIS = "(s) => { const e = document.querySelector(s); return !!e && e.getClientRects().length > 0; }"

async def main():
    check = tc.check
    url = lambda w, h: "data:image/png;base64," + base64.b64encode(png(w, h)).decode()
    async with async_playwright() as pw:
        b = await pw.chromium.launch(); page = await tc.boot(b, tc.ROOT / "index.html")
        async def picks(click):   # did this click open the file picker?
            got = []; h = lambda _: got.append(1); page.on("filechooser", h); await click(); await page.wait_for_timeout(250); page.remove_listener("filechooser", h); return bool(got)
        check("empty box: no gear, and a click uploads", not await page.evaluate(VIS, "#portrait-gear") and await picks(lambda: page.locator("#portrait").click()))
        await page.evaluate(SET, url(700, 1024)); await page.locator("#portrait-view").hover()
        check("with a picture: one gear, and hover does not cover the picture with options", await page.evaluate(VIS, "#portrait-gear") and not await page.evaluate(VIS, "#portrait-menu"))
        OP = "(s) => +getComputedStyle(document.querySelector(s)).opacity"
        on = await page.evaluate(OP, "#portrait-gear"); await page.mouse.move(700, 600); await page.wait_for_timeout(300); off = await page.evaluate(OP, "#portrait-gear")
        check("the gear shows only while the pointer is on the picture (2.215.0)", on == 1 and off == 0, [on, off])
        await page.locator("#portrait-view").focus(); await page.keyboard.press("Tab"); tabs = 1; await page.wait_for_timeout(300)
        kb = [await page.evaluate("() => document.activeElement.id"), await page.evaluate(OP, "#portrait-gear")]; await page.keyboard.press("Enter"); await page.evaluate("() => document.activeElement.blur()"); await page.wait_for_timeout(300)
        opened = [await page.evaluate(VIS, "#portrait-menu"), await page.evaluate(OP, "#portrait-gear")]; await page.keyboard.press("Escape"); await page.wait_for_timeout(300)
        check("the keyboard reaches the gear and shows it, and it stays while its options are open with the pointer away", kb == ["portrait-gear", 1] and opened == [True, 1] and await page.evaluate(OP, "#portrait-gear") == 0, [kb, opened, tabs])
        await page.locator("#portrait-view").hover()
        await page.screenshot(path=str(tc.OUT / "portrait-box.png"), clip={"x": 0, "y": 60, "width": 560, "height": 300})
        await page.locator("#portrait-view").click(); v = await page.evaluate(VIEW)
        check("a click opens the stored picture, whole, in its own proportions", v and v["sameSrc"] and v["nw"] == 700 and v["h"] <= 900 and v["zoom"] and abs(v["w"] / v["h"] - 700 / 1024) < .01, v)
        await page.screenshot(path=str(tc.OUT / "portrait-view.png"))
        await page.locator("#img-view img").click(); v = await page.evaluate(VIEW); check("a second click shows it pixel for pixel", v["full"] and (v["w"], v["h"]) == (700, 1024), v)
        top = await page.evaluate("() => { const v = $('img-view'); v.scrollTop = 0; const a = v.querySelector('img').getBoundingClientRect().top; v.scrollTop = 9999; return [a, v.querySelector('img').getBoundingClientRect().bottom <= innerHeight]; }"); check("full size: scroll reaches both ends", top[0] >= 0 and top[1], top)
        await page.locator("#img-view img").click(); check("a third click fits it again", not (await page.evaluate(VIEW))["full"])
        await page.keyboard.press("Escape"); check("Escape closes it", await page.evaluate(VIEW) is None)
        await page.locator("#portrait-view").click(); await page.mouse.click(8, 500); check("a click beside it closes it", await page.evaluate(VIEW) is None)
        await page.locator("#portrait-view").click(); await page.locator(".img-view-x").click(); check("the close button closes it", await page.evaluate(VIEW) is None)
        await page.locator("#portrait-view").focus(); await page.keyboard.press("Enter"); check("Enter on the picture opens it, and no element of the Core page only acts as a button", bool(await page.evaluate(VIEW)) and await page.evaluate("() => !document.querySelector('#page-core [role=button], #portrait [role=button]')")); await page.keyboard.press("Escape")
        check("the focus returns to the picture", await page.evaluate("() => document.activeElement.id") == "portrait-view")

        await page.locator("#portrait-gear").click(); t = await page.evaluate("() => [...document.querySelectorAll('#portrait-menu button')].filter(x => x.getClientRects().length).map(x => x.textContent)")
        check("the gear shows the three options and no viewer", t == ["Replace image", "Download image", "Remove"] and await page.evaluate(VIEW) is None, t); await page.screenshot(path=str(tc.OUT / "portrait-menu.png"), clip={"x": 0, "y": 60, "width": 560, "height": 300})
        await page.keyboard.press("Escape"); check("Escape closes the options", not await page.evaluate(VIS, "#portrait-menu"))
        await page.locator("#portrait-gear").click(); check("Replace opens the file picker", await picks(lambda: page.locator("#portrait-replace").click()) and not await page.evaluate(VIS, "#portrait-menu"))
        await page.locator("#portrait-gear").click()
        async with page.expect_download() as d: await page.locator("#portrait-dl").click()
        check("Download gives the file", bool(await d.value))
        await page.evaluate(SET, url(60, 80)); await page.locator("#portrait-view").click(); v = await page.evaluate(VIEW); check("a small picture is not stretched", (v["w"], v["h"]) == (60, 80) and not v["zoom"], v); await page.keyboard.press("Escape")
        await page.locator("#portrait-gear").click(); await page.locator("#portrait-rm").click(); check("Remove empties the box and hides the gear", await page.evaluate("() => !portraitData") and not await page.evaluate(VIS, "#portrait-gear"))
        await page.evaluate("async () => { portraitData = {data:'data:image/heic;base64,AAAA', name:'p.heic', type:'image/heic'}; renderPortrait(); await new Promise(r => setTimeout(r, 200)); }"); await page.locator("#portrait-empty").click()
        check("a picture that the browser cannot show: a click gives the options", await page.evaluate(VIS, "#portrait-menu") and await page.evaluate(VIEW) is None); await page.keyboard.press("Escape")

        await page.evaluate(SET, url(700, 1024)); await page.evaluate("() => { renderThemeOptions(); const s = $('set-theme'); s.value = 'classic'; s.dispatchEvent(new Event('change', {bubbles:true})); showPage('bg'); }"); await page.wait_for_timeout(600)
        await page.mouse.move(5, 5); await page.wait_for_timeout(300); cl0 = await page.evaluate("() => +getComputedStyle(document.querySelector('.cl-port .port-gear')).opacity"); await page.locator(".cl-port-img").hover(); await page.wait_for_timeout(300)
        check("Classic: the gear shows only while the pointer is on the picture", cl0 == 0 and await page.evaluate("() => +getComputedStyle(document.querySelector('.cl-port .port-gear')).opacity") == 1, cl0)
        await page.locator(".cl-port-img").click(); ok = bool(await page.evaluate(VIEW)); await page.keyboard.press("Escape"); hidden = not await page.evaluate(VIS, ".cl-port-menu"); await page.locator(".cl-port .port-gear").click()
        check("Classic: the same, a click views and the gear gives the options", ok and hidden and await page.evaluate(VIS, ".cl-port-menu") and await page.evaluate(VIEW) is None); await page.screenshot(path=str(tc.OUT / "portrait-classic.png"))
        await page.emulate_media(media="print"); check("the gear does not print", not await page.evaluate(VIS, ".cl-port .port-gear") and not await page.evaluate(VIS, "#portrait-gear")); await page.emulate_media(media="screen")
        check("no page error", page.errs == [], page.errs)

        ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True); ph = await ctx.new_page()
        await ph.goto((tc.ROOT / "index.html").as_uri(), wait_until="load", timeout=180000); await ph.wait_for_function("typeof _initDone !== 'undefined' && _initDone === true", timeout=120000)
        await ph.evaluate("dismissIntro()"); await ph.evaluate(SET, url(700, 1024)); await ph.wait_for_timeout(300)
        MP = """() => { const b = $('m-port'), r = b.getBoundingClientRect(), i = b.firstChild.getBoundingClientRect(), w = $('m-who').getBoundingClientRect(); return {shown: !b.hidden && b.getClientRects().length > 0, w: r.width, h: r.height, pic: Math.round(i.width), nat: b.firstChild.naturalWidth, inside: r.left >= 0 && r.right < w.left + 1 && r.top >= 0, name: Math.round(w.width), err: String(window.__mplayTest.err() || '')}; }"""
        await ph.evaluate("() => { $('charname').value = 'Vex'; characterCreated = true; compute(); }"); play = await ph.evaluate("() => document.body.classList.contains('mplay') && !document.body.classList.contains('mfull')"); m = await ph.evaluate(MP)
        check("phone play view (2.213.0): the picture is in the top bar, left of the name, in a 44 px target", play and m["shown"] and m["w"] >= 44 and m["h"] >= 44 and m["pic"] == 36 and m["nat"] == 700 and m["inside"] and m["name"] > 150 and not m["err"], [play, m])
        await ph.screenshot(path=str(tc.OUT / "portrait-phone-play.png"), clip={"x": 0, "y": 0, "width": 390, "height": 160})
        await ph.locator("#m-port").tap(); v = await ph.evaluate(VIEW); check("phone play view: a tap opens the full picture", bool(v) and v["sameSrc"] and v["w"] <= 390, v); await ph.locator(".img-view-x").tap()
        await ph.evaluate("() => { hidePortrait = true; applyPortraitSetting(); }"); off = (await ph.evaluate(MP))["shown"]; await ph.evaluate("() => { hidePortrait = false; applyPortraitSetting(); }")
        check("phone play view: the Hide-portrait setting hides it, and it comes back", not off and (await ph.evaluate(MP))["shown"])
        await ph.evaluate("async () => { save(); flushSave(); await persistPortrait(portraitData); }"); await ph.reload(wait_until="load", timeout=180000); await ph.wait_for_function("typeof _initDone !== 'undefined' && _initDone === true", timeout=120000)
        await ph.wait_for_function("() => { const b = document.getElementById('m-port'); return b && !b.hidden && b.firstChild.naturalWidth > 0; }", timeout=15000); m = await ph.evaluate(MP)
        check("phone play view: after a new start, the picture comes from the store and shows", m["shown"] and m["nat"] == 700, m)
        await ph.evaluate("() => { portraitData = {data:'data:image/heic;base64,AAAA', name:'p.heic', type:'image/heic'}; renderPortrait(); }"); await ph.wait_for_timeout(300); heic = (await ph.evaluate(MP))["shown"]
        await ph.evaluate("() => { portraitData = null; renderPortrait(); }"); gone = (await ph.evaluate(MP))["shown"]; await ph.evaluate("dismissIntro()"); await ph.evaluate(SET, url(700, 1024)); await ph.wait_for_timeout(300)
        check("phone play view: no button for a picture that the browser cannot show, or for no picture", not heic and not gone and (await ph.evaluate(MP))["shown"], [heic, gone])
        shown = await ph.evaluate(VIS, "#portrait-img")
        if not shown: await ph.evaluate("() => { const e = document.querySelector('.m-editrow'); if(e) e.click(); }"); await ph.wait_for_timeout(400); shown = await ph.evaluate(VIS, "#portrait-img")
        check("phone: the gear is visible with no hover", await ph.evaluate("() => +getComputedStyle($('portrait-gear')).opacity") == 1)
        await ph.locator("#portrait-gear").tap(); m = await ph.evaluate(VIS, "#portrait-menu"); await ph.screenshot(path=str(tc.OUT / "portrait-phone.png")); await ph.locator("#portrait-view").tap(position={"x": 12, "y": 12}); v = await ph.evaluate(VIEW)
        g = await ph.evaluate("() => $('portrait-gear').getBoundingClientRect().width"); check("phone: gear, options, and a tap views the picture inside the screen", shown and m and g >= 36 and v and v["w"] <= 390 and v["h"] <= 844, [shown, m, g, v]); await ph.screenshot(path=str(tc.OUT / "portrait-phone-view.png"))
        await b.close()
    print("\n" + ("ALL PASS" if not tc.fails else f"{len(tc.fails)} FAILED"))
    return 1 if tc.fails else 0

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
