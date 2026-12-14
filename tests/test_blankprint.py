"""Quick Print Blank Sheet (2.193.0): the choice between the Classic sheet and the Universal sheet.
Universal loads this same file in a hidden frame with ?blankprint, and that copy prints a blank character. The checks:
the chooser, each path, that the frame prints only itself and is removed after, that the open character and ALL stored
data (localStorage and the IndexedDB character store) are the same after, on file:// and served over http (where the
frame shares storage with the page), and the frame's print: the blank sheet's 8 pages, on letter landscape since 2.194.0.
window.print is replaced in every frame by a stub that writes a line to the console and fires afterprint.
Before 2.193.0 there is no chooser, so every check of the chooser fails on that build.
Needs `pip install playwright` and `playwright install chromium`.
Usage: python3 tests/test_blankprint.py [file] [hosted] [render]"""
import asyncio
import json
import re
import subprocess
import sys
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
FILE_URL = (ROOT / "index.html").as_uri()
PORT = 8766
fails = []

def check(label, cond, extra: object = ""):
    print(("PASS " if cond else "FAIL ") + label + ((" :: " + str(extra)) if extra and not cond else ""))
    if not cond:
        fails.append(label)

STUB = """(() => {
  window.print = function(){
    const b = document.body, n = document.getElementById("charname");
    console.log("PRINTED " + JSON.stringify({ blank: /blankprint/.test(location.search), theme: b.dataset.theme, dark: b.classList.contains("dark"),
      name: n ? n.value : null, classicImgs: document.querySelectorAll("#blank-print img").length, saves: typeof _suppressSave !== "undefined" ? _suppressSave : null }));
    if(!window.__noAfter) setTimeout(() => window.dispatchEvent(new Event("afterprint")), 100);
  };
})();"""

SNAP = """async () => {
  const ls = {}; for(let i = 0; i < localStorage.length; i++){ const k = localStorage.key(i); if(k !== 'dnd-sheet-purge-day') ls[k] = localStorage.getItem(k); }   // the page's own daily purge stamp is not the frame's write
  const idbs = await idbCharsAll();
  return JSON.stringify({ls, idb: idbs});
}"""

async def open_sheet(ctx, url):
    page = await ctx.new_page()
    errs, prints = [], []
    page.on("pageerror", lambda e: errs.append(str(e)[:300]))
    page.on("console", lambda m: prints.append(json.loads(m.text[8:])) if m.text.startswith("PRINTED ") else None)
    await page.goto(url, wait_until="load", timeout=180000)
    await page.wait_for_function("typeof _initDone !== 'undefined' && _initDone === true", timeout=180000)
    await page.evaluate("dismissIntro()")
    return page, errs, prints

async def choose(page, kind):
    await page.evaluate("document.getElementById('btn-print-blank').click()")
    await page.wait_for_selector("#blankkind-modal", timeout=5000)
    if kind == "escape":
        await page.keyboard.press("Escape")
    else:
        await page.click(f"#blankkind-modal .blankkind-opt[data-kind='{kind}']")

async def universal_run(page, prints, where):
    before_snap = await page.evaluate(SNAP)
    await choose(page, "ucs")
    try:
        await page.wait_for_function("!!document.getElementById('blank-frame')", timeout=5000)
        framed = True
    except Exception:
        framed = False
    check(f"{where}: Universal adds the hidden frame", framed)
    for _ in range(240):
        if any(p["blank"] for p in prints):
            break
        await page.wait_for_timeout(500)
    fp = [p for p in prints if p["blank"]]
    check(f"{where}: the frame printed one time", len(fp) == 1, prints)
    if fp:
        check(f"{where}: the frame printed a blank, light Universal sheet that does not save", fp[0]["theme"] == "ucs" and not fp[0]["dark"] and fp[0]["name"] == "" and fp[0]["saves"] is True, fp[0])
    check(f"{where}: the page itself did not print", not [p for p in prints if not p["blank"]], prints)
    try:
        await page.wait_for_function("!document.getElementById('blank-frame')", timeout=10000)
        gone = True
    except Exception:
        gone = False
    check(f"{where}: the frame is removed after the print", gone)
    await page.wait_for_timeout(1500)
    after = await page.evaluate("({name: document.getElementById('charname').value, theme: document.body.dataset.theme, dark: document.body.classList.contains('dark')})")
    check(f"{where}: the open character is unchanged", after["name"] == "Zxblank" and after["theme"] == "classic", after)
    after_snap = await page.evaluate(SNAP)
    same = before_snap == after_snap
    diff: object = ""
    if not same:
        b, a = json.loads(before_snap), json.loads(after_snap)
        diff = {s: sorted(k for k in set(b[s]) | set(a[s]) if b[s].get(k) != a[s].get(k)) for s in ("ls", "idb")}
    check(f"{where}: localStorage and the character store are the same after", same, diff)

async def setup_character(page):
    # A named character in the Classic theme with the dark pref on: the frame must print neither the name nor the look.
    await page.evaluate("""() => { const n = document.getElementById('charname'); n.value = 'Zxblank'; n.dispatchEvent(new Event('input', {bubbles:true}));
      theme = 'classic'; applyThemeSetting(); darkMode = true; applyDarkSetting(); compute(); save(); }""")
    await page.wait_for_timeout(1500)

async def part_file(b):
    ctx = await b.new_context(viewport={"width": 1300, "height": 900})
    await ctx.add_init_script(STUB)
    page, errs, prints = await open_sheet(ctx, FILE_URL)
    await setup_character(page)
    # Escape closes the chooser and prints nothing
    await choose(page, "escape")
    await page.wait_for_timeout(500)
    check("file: Escape closes the chooser without a print", not prints and not await page.evaluate("!!document.getElementById('blankkind-modal')"), prints)
    # Classic: the official art, printed by the page
    await choose(page, "classic")
    for _ in range(40):
        if prints:
            break
        await page.wait_for_timeout(250)
    check("file: Classic prints the three official pages from the page", len(prints) == 1 and not prints[0]["blank"] and prints[0]["classicImgs"] == 3, prints)
    await page.wait_for_timeout(500)
    check("file: the Classic pages are removed after the print", not await page.evaluate("!!document.getElementById('blank-print')"))
    prints.clear()
    await universal_run(page, prints, "file")
    # a second run works too (the first frame and listener are gone)
    prints.clear()
    await universal_run(page, prints, "file, second run")
    check("file: no page errors", not errs, errs)
    await ctx.close()

async def part_hosted(b):
    server = subprocess.Popen([sys.executable, str(Path(__file__).with_name("serve.py")), "--root", str(ROOT), "--port", str(PORT)])
    try:
        await asyncio.sleep(1.5)
        ctx = await b.new_context(viewport={"width": 1300, "height": 900}, service_workers="block")
        await ctx.add_init_script(STUB)
        page, errs, prints = await open_sheet(ctx, f"http://127.0.0.1:{PORT}/index.html?web")
        await setup_character(page)
        await universal_run(page, prints, "hosted")
        check("hosted: no page errors", not errs, errs)
        await ctx.close()
    finally:
        server.terminate()

async def part_render(b):
    # The frame's own print, as a top-level page: the same 8 landscape pages as a blank sheet (prefer_css_page_size: else Chrome ignores the @page size).
    ctx = await b.new_context(viewport={"width": 1300, "height": 900})
    await ctx.add_init_script("window.__noAfter = true;" + STUB)
    page, errs, prints = await open_sheet(ctx, FILE_URL + "?blankprint")
    for _ in range(40):
        if prints:
            break
        await page.wait_for_timeout(250)
    check("render: ?blankprint prints by itself", len(prints) == 1 and prints[0]["blank"], prints)
    pdf = await page.pdf(format="Letter", prefer_css_page_size=True)
    n = len(re.findall(rb"/Type\s*/Page[^s]", pdf))
    check("render: the blank Universal print has 8 pages", n == 8, n)
    boxes = set(re.findall(rb"/MediaBox\s*\[\s*([^\]]*?)\s*\]", pdf))
    check("render: every sheet is letter landscape", boxes == {b"0 0 792 612"}, boxes)
    check("render: no page errors", not errs, errs)
    await ctx.close()

async def main(parts):
    async with async_playwright() as pw:
        b = await pw.chromium.launch(headless=True, args=["--mute-audio"])
        if "file" in parts:
            await part_file(b)
        if "hosted" in parts:
            await part_hosted(b)
        if "render" in parts:
            await part_render(b)
        await b.close()
    print(f"{'FAILED: ' + str(len(fails)) if fails else 'ALL PASS'}")
    sys.exit(1 if fails else 0)

if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:] or ["file", "hosted", "render"]))
