"""The Universal print on landscape sheets (2.194.0): the dashboard on page 1, then one landscape sheet for each tab.
The checks, for a built character (the landing picture's Ranger 5), a blank sheet and a phone: every sheet of the PDF is
letter landscape, the page count, page 1 holds the whole dashboard and page 2 starts the spells, the print-only
write-in rows (Inventory 30, Limited Features 8, Attacks 6, Extra Equipment 30), and that after the print the
layout, the classes, the @page rule and the rows are as they were. Classic and the mini print stay portrait.
The state during the print comes from a beforeprint listener added after load, so it runs after the app's own.
page.pdf() needs prefer_css_page_size=True: without it Chrome ignores the @page size.
Needs `pip install playwright`, `playwright install chromium` and pdftotext (poppler).
Usage: python3 tests/test_landscape.py [build] [blank] [phone] [classic] [mini]"""
import asyncio
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
URL = (ROOT / "index.html").as_uri()
# The scripted character of the landing picture (design/landing-shot.py): a Wood Elf Ranger 5 with 23 items.
_shot = re.search(r'BUILD = """(.*?)"""', (ROOT / "design/landing-shot.py").read_text(), re.S)
assert _shot, "design/landing-shot.py has no BUILD script"
BUILD = _shot.group(1).replace("\\\\", "\\")
LANDSCAPE, PORTRAIT = b"0 0 792 612", b"0 0 612 792"
fails = []

def check(label, cond, extra: object = ""):
    print(("PASS " if cond else "FAIL ") + label + ((" :: " + str(extra)) if extra and not cond else ""))
    if not cond:
        fails.append(label)

STATE = """() => ({ paper: !!window.__ucsPaper, ucsPrint: document.body.classList.contains("ucs-print"),
  style: !!document.getElementById("ucs-print-page"), mobile: document.documentElement.classList.contains("mobile"),
  active: document.body.classList.contains("ucs-layout"),
  inv: document.querySelectorAll("#inv tr:not(.pf-hide)").length, lim: document.querySelectorAll("#limited tr:not(.pf-hide)").length,
  atk: document.querySelectorAll("#attacks tr").length, xeq: document.querySelectorAll("#xeq tr").length,
  pad: document.querySelectorAll("tr.pf-pad").length, cont: document.querySelectorAll(".pf-cont").length })"""

async def sheet(b, w=1300, h=900, mobile=False, build=False, prep=""):
    ctx = await b.new_context(viewport={"width": w, "height": h}, is_mobile=mobile, has_touch=mobile)
    page = await ctx.new_page(); errs = []
    page.on("pageerror", lambda e: errs.append(str(e)[:300]))
    await page.goto(URL, wait_until="load", timeout=180000)
    await page.wait_for_function("typeof _initDone !== 'undefined' && _initDone === true", timeout=180000)
    await page.evaluate("dismissIntro()")
    if build:
        await page.evaluate(BUILD); await page.wait_for_timeout(1200)
    if prep:
        await page.evaluate(prep); await page.wait_for_timeout(400)
    await page.evaluate("st => window.addEventListener('beforeprint', () => { window.__lpSnap = (" + STATE + ")(); })", None)
    return ctx, page, errs

async def printed(page):
    before = await page.evaluate(STATE)
    pdf = await page.pdf(prefer_css_page_size=True, print_background=True)
    await page.wait_for_timeout(300)
    during, after = await page.evaluate("window.__lpSnap || null"), await page.evaluate(STATE)
    boxes = re.findall(rb"/MediaBox\s*\[\s*([^\]]*?)\s*\]", pdf)
    return pdf, boxes, before, during, after

def page_text(pdf, n):
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(pdf); f.flush()
        r = subprocess.run(["pdftotext", "-f", str(n), "-l", str(n), "-layout", f.name, "-"], capture_output=True, text=True, check=True)
    return re.sub(r"\s+", " ", r.stdout).lower()

def common(tag, boxes, during, after, errs, pages=8):
    check(f"{tag}: every sheet is letter landscape", boxes and all(x == LANDSCAPE for x in boxes), set(boxes))
    check(f"{tag}: {pages} pages", len(boxes) == pages, len(boxes))
    check(f"{tag}: during the print the paper layout is on (flag, class, @page rule)", during and during["paper"] and during["ucsPrint"] and during["style"], during)
    check(f"{tag}: during the print the scaffold is active and the phone layout is off", during and during["active"] and not during["mobile"], during)
    check(f"{tag}: write-in rows during the print: Inventory 30, Limited 8, Attacks 6+, Extra Equipment 30",
          during and during["inv"] == 30 and during["lim"] == 8 and during["atk"] >= 6 and during["xeq"] == 30, during)
    check(f"{tag}: after the print no flag, class, @page rule or print-only row remains",
          not after["paper"] and not after["ucsPrint"] and not after["style"] and after["pad"] == 0 and after["cont"] == 0, after)
    check(f"{tag}: no page errors", not errs, errs)

async def part_build(b):
    ctx, page, errs = await sheet(b, build=True)
    pdf, boxes, before, during, after = await printed(page)
    common("build", boxes, during, after, errs)
    check("build: the scaffold is active again after the print", after["active"] and not after["mobile"], after)
    check("build: the lists are the same length after the print", (after["inv"], after["lim"], after["atk"], after["xeq"]) == (before["inv"], before["lim"], before["atk"], before["xeq"]), (before, after))
    p1, p2 = page_text(pdf, 1), page_text(pdf, 2)
    want = ["vessa thornwick", "combat", "saving throws", "senses", "proficiencies and languages", "skills", "survival", "attacks", "limited features"]
    check("build: page 1 holds the whole dashboard", all(w in p1 for w in want), [w for w in want if w not in p1])
    check("build: page 2 is the Spells sheet (the dashboard did not spill)", "spell slots" in p2 and "saving throws" not in p2 and "survival" not in p2, p2[:200])
    await ctx.close()

async def part_blank(b):
    ctx, page, errs = await sheet(b)
    _, boxes, _, during, after = await printed(page)
    common("blank", boxes, during, after, errs)
    await ctx.close()

async def part_phone(b):
    ctx, page, errs = await sheet(b, w=390, h=844, mobile=True, build=True)
    pdf, boxes, before, during, after = await printed(page)
    check("phone: before the print the phone layout is on and the scaffold is off", before["mobile"] and not before["active"], before)
    common("phone", boxes, during, after, errs)
    check("phone: after the print the phone layout is back and the scaffold is off", after["mobile"] and not after["active"], after)
    await ctx.close()

async def part_classic(b):
    ctx, page, errs = await sheet(b, prep="() => { theme = 'classic'; applyThemeSetting(); if(window._ucsSync) window._ucsSync(); }")
    _, boxes, _, during, after = await printed(page)
    check("classic: every sheet is letter portrait", boxes and all(x == PORTRAIT for x in boxes), set(boxes))
    check("classic: no paper layout during the print", during and not during["paper"] and not during["ucsPrint"] and not during["style"], during)
    check("classic: no page errors", not errs, errs)
    await ctx.close()

async def part_mini(b):
    # The mini print hides the sheet (body.mini-printing); the class alone is enough to test that it stays portrait.
    ctx, page, errs = await sheet(b, prep="() => document.body.classList.add('mini-printing')")
    _, boxes, _, during, _ = await printed(page)
    check("mini: every sheet is letter portrait", boxes and all(x == PORTRAIT for x in boxes), set(boxes))
    check("mini: no paper layout during the print", during and not during["paper"] and not during["style"], during)
    check("mini: no page errors", not errs, errs)
    await ctx.close()

async def main(parts):
    async with async_playwright() as pw:
        b = await pw.chromium.launch(headless=True, args=["--mute-audio"])
        for name in parts:
            await globals()["part_" + name](b)
        await b.close()
    print(f"{'FAILED: ' + str(len(fails)) if fails else 'ALL PASS'}")
    sys.exit(1 if fails else 0)

if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:] or ["build", "blank", "phone", "classic", "mini"]))
