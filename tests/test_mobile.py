"""The phone layout turns on by itself (2.195.0): html.mobile comes from the screen alone, and the toolbar has no
Mobile button. The checks, for each device: html.mobile is as expected, the Universal dashboard is off on a phone and on
at a desk, and a phone page has no sideways overflow. Also: a preference that an older build stored ("on" or "off")
changes nothing and is removed, and a window that changes width changes layout.
The devices are Playwright's descriptors (WebKit for Apple, Chromium for the rest). Real Android Chrome swaps
screen.width and screen.height in landscape and iOS does not, so the Android landscape cases set the screen themselves.
The control: the last release before this change (PREV) must fail the Android landscape case and the stored "off"
case, so those two checks can fail.
Needs `pip install playwright` and `playwright install chromium webkit`.
Usage: python3 tests/test_mobile.py [devices] [prefs] [resize] [control]"""
import asyncio
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
URL = (ROOT / "index.html").as_uri()
PREV = "86806f8"   # 2.194.0, the last build with the Mobile button
MV_KEY = "dnd_sheet_mobileview"
fails = []

def check(label, cond, extra: object = ""):
    print(("PASS " if cond else "FAIL ") + label + ((" :: " + str(extra)) if extra and not cond else ""))
    if not cond:
        fails.append(label)

def prev_file():
    out = Path(tempfile.gettempdir()) / f"sheet-{PREV}.html"
    if not out.exists():
        out.write_bytes(subprocess.run(["git", "show", f"{PREV}:index.html"], cwd=ROOT, capture_output=True, check=True).stdout)
    return out.as_uri()

STATE = """() => ({ mobile: document.documentElement.classList.contains("mobile"),
  ucs: document.body.classList.contains("ucs-layout"), btn: !!document.getElementById("btn-mobile"),
  iw: innerWidth, sw: screen.width, sh: screen.height,
  over: document.documentElement.scrollWidth - innerWidth, pref: localStorage.getItem("dnd_sheet_mobileview") })"""

# name, engine, descriptor or None, context options that replace the descriptor's, phone layout expected
CASES = [
    ("iPhone 13 portrait", "webkit", "iPhone 13", {}, True),
    ("iPhone 13 landscape", "webkit", "iPhone 13 landscape", {}, True),
    ("iPhone SE portrait", "webkit", "iPhone SE", {}, True),
    ("iPhone 15 Pro Max landscape", "webkit", "iPhone 15 Pro Max landscape", {}, True),
    ("Pixel 7 portrait", "chromium", "Pixel 7", {}, True),
    ("Pixel 7 landscape (screen as Android reports it)", "chromium", "Pixel 7 landscape", {"screen": {"width": 915, "height": 412}}, True),
    ("Galaxy S24 landscape (screen as Android reports it)", "chromium", "Galaxy S24 landscape", {"screen": {"width": 780, "height": 360}}, True),
    ("iPad Mini portrait (768 wide)", "webkit", "iPad Mini", {}, True),
    ("iPad Mini landscape (1024 wide)", "webkit", "iPad Mini landscape", {}, False),
    ("iPad Pro 11 landscape", "webkit", "iPad Pro 11 landscape", {}, False),
    ("desk 1300", "chromium", None, {"viewport": {"width": 1300, "height": 900}}, False),
    ("desk 900 window", "chromium", None, {"viewport": {"width": 900, "height": 800}, "screen": {"width": 1440, "height": 900}}, False),
    ("desk 700 window", "chromium", None, {"viewport": {"width": 700, "height": 800}, "screen": {"width": 1440, "height": 900}}, True),
    ("desk 480 window", "chromium", None, {"viewport": {"width": 480, "height": 800}, "screen": {"width": 1440, "height": 900}}, True),
]

async def boot(browser, opts, url=URL, pref=None):
    ctx = await browser.new_context(**opts)
    page = await ctx.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    if pref is not None:
        await page.add_init_script(f"try{{ if(!sessionStorage.getItem('_t')){{ sessionStorage.setItem('_t','1'); localStorage.setItem('{MV_KEY}','{pref}'); }} }}catch(e){{}}")
    await page.goto(url)
    await page.wait_for_function("typeof _initDone !== 'undefined' && _initDone === true", timeout=90000)
    await page.evaluate("dismissIntro()")
    await page.wait_for_timeout(400)
    return ctx, page, errs

async def devices(p, engines):
    for name, eng, desc, over, want in CASES:
        opts = dict(p.devices[desc]) if desc else {}
        opts.update(over)
        ctx, page, errs = await boot(engines[eng], opts)
        s = await page.evaluate(STATE)
        check(f"{name}: phone layout {'on' if want else 'off'}", s["mobile"] is want, s)
        check(f"{name}: Universal dashboard {'off' if want else 'on'}", s["ucs"] is (not want), s)
        check(f"{name}: no Mobile button", not s["btn"])
        if want:
            check(f"{name}: no sideways overflow", s["over"] <= 0, s)
        check(f"{name}: no page error", not errs, errs)
        await ctx.close()

async def prefs(p, engines):
    desk = {"screen": {"width": 1440, "height": 900}}
    for pref, w, want in (("off", 700, True), ("on", 1300, False), ("off", 1300, False), ("on", 700, True)):
        ctx, page, _ = await boot(engines["chromium"], {**desk, "viewport": {"width": w, "height": 800}}, pref=pref)
        s = await page.evaluate(STATE)
        check(f'stored "{pref}" at {w}: phone layout {"on" if want else "off"}', s["mobile"] is want, s)
        check(f'stored "{pref}" at {w}: the old preference is removed', s["pref"] is None, s)
        await ctx.close()

async def resize(p, engines):
    ctx, page, errs = await boot(engines["chromium"], {"viewport": {"width": 1300, "height": 900}, "screen": {"width": 1440, "height": 900}})
    seen = []
    for w in (1300, 700, 1300, 821, 820):
        await page.set_viewport_size({"width": w, "height": 900})
        await page.wait_for_timeout(300)
        s = await page.evaluate(STATE)
        seen.append((w, s["mobile"], s["ucs"]))
    check("a window that changes width changes layout", seen == [(1300, False, True), (700, True, False), (1300, False, True), (821, False, True), (820, True, False)], seen)
    check("resize: no page error", not errs, errs)
    await ctx.close()

async def control(p, engines):
    old = prev_file()
    opts = dict(p.devices["Pixel 7 landscape"])
    opts["screen"] = {"width": 915, "height": 412}
    ctx, page, _ = await boot(engines["chromium"], opts, url=old)
    s = await page.evaluate(STATE)
    check("control: the old build gives an Android phone in landscape the desk layout", s["mobile"] is False, s)
    await ctx.close()
    ctx, page, _ = await boot(engines["chromium"], {"viewport": {"width": 700, "height": 800}, "screen": {"width": 1440, "height": 900}}, url=old, pref="off")
    s = await page.evaluate(STATE)
    check('control: the old build obeys a stored "off" at 700', s["mobile"] is False and s["btn"], s)
    await ctx.close()

async def main():
    parts = {"devices": devices, "prefs": prefs, "resize": resize, "control": control}
    names = [a for a in sys.argv[1:] if a in parts] or list(parts)
    async with async_playwright() as p:
        engines = {"chromium": await p.chromium.launch(), "webkit": await p.webkit.launch()}
        for n in names:
            await parts[n](p, engines)
        for b in engines.values():
            await b.close()
    print("FAILED: " + ", ".join(fails) if fails else "all passed")
    sys.exit(1 if fails else 0)

if __name__ == "__main__":
    asyncio.run(main())
