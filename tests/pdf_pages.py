"""Page count of the blank sheet's PDF, for this build and for the last commit.
A print rule that goes wrong adds or drops a page (the usual sign is one more blank first sheet), and page.pdf() shows
that where a screenshot does not. The two builds render in the same run at a 1300 px viewport, so the comparison does
not depend on a remembered number. prefer_css_page_size: each build prints at its own @page size, as a real print does
(the Universal sheet is letter landscape since 2.194.0; without it Chrome prints every build on portrait letter). Never call emulate_media("screen") before page.pdf(): it replaces the print media.
Exit code 1 when the two counts differ. A layout change that is meant to move the count is correct to fail here once.
Needs the repo's history, `pip install playwright` and `playwright install chromium`.
Usage: python3 tests/pdf_pages.py [revision]     (default HEAD)"""
import asyncio
import re
import subprocess
import sys
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tmp" / "test-out"

async def pages(b, path):
    ctx = await b.new_context(viewport={"width": 1300, "height": 900}); page = await ctx.new_page()
    await page.goto(Path(path).as_uri(), wait_until="load", timeout=180000)
    await page.wait_for_function("typeof _initDone !== 'undefined' && _initDone === true", timeout=120000)
    await page.evaluate("dismissIntro()")
    pdf = await page.pdf(format="Letter", prefer_css_page_size=True); await ctx.close()
    return len(re.findall(rb"/Type\s*/Page[^s]", pdf))

async def count(old):
    async with async_playwright() as pw:
        b = await pw.chromium.launch(headless=True, args=["--mute-audio"])
        new, prev = await pages(b, ROOT / "index.html"), await pages(b, old)
        await b.close()
    return new, prev

def main():
    rev = sys.argv[1] if len(sys.argv) > 1 else "HEAD"
    OUT.mkdir(parents=True, exist_ok=True); old = OUT / "pdf-prev.html"
    old.write_bytes(subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:index.html"], check=True, capture_output=True).stdout)
    new, prev = asyncio.run(count(old))
    print(f"{'PASS' if new == prev else 'FAIL'} pdf: this build {new} pages, {rev} {prev} pages")
    sys.exit(0 if new == prev else 1)

if __name__ == "__main__":
    main()
