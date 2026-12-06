"""Load a build of the sheet in a headless browser and print what one or more JS files return.
Each file holds one arrow function, for example `() => DATA.races.length`. It runs in the page after the data has
loaded, so it can call the app's own functions (DATA is a script-scoped `let`, not on `window`). The result prints as
JSON. --build takes another file, which makes a comparison with an older release two calls:
    git show <revision>:index.html > tmp/test-out/old.html
    python3 tests/probe.py --build tmp/test-out/old.html a.js ; python3 tests/probe.py a.js
A file:// page has no download gate, so no `?web` is needed. Each function gets 75 seconds.
Needs `pip install playwright` and `playwright install chromium`.
Usage: python3 tests/probe.py [--build path.html] a.js [b.js ...]"""
import asyncio
import json
import sys
from pathlib import Path

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]

async def run(build, files):
    bad = False
    async with async_playwright() as pw:
        b = await pw.chromium.launch(headless=True, args=["--mute-audio"])
        ctx = await b.new_context(viewport={"width": 1300, "height": 900}); page = await ctx.new_page(); errs = []
        page.on("pageerror", lambda e: errs.append(str(e)[:400]))
        await page.goto(build.as_uri(), wait_until="load", timeout=180000)
        await page.wait_for_function("typeof _initDone !== 'undefined' && _initDone === true", timeout=120000)
        await page.evaluate("dismissIntro()")
        for f in files:
            try:
                r = await asyncio.wait_for(page.evaluate(f.read_text(encoding="utf-8")), 75)
                print(json.dumps(r, indent=1, ensure_ascii=False))
            except (PlaywrightError, TimeoutError) as e:
                bad = True; print("JS ERROR in", f, "::", str(e)[:1500])
        if errs: bad = True; print("PAGE ERRORS", errs)
        await b.close()
    return bad

def main():
    args = sys.argv[1:]; build = ROOT / "index.html"
    if args and args[0] == "--build": build = Path(args[1]).resolve(); args = args[2:]
    if not args: print(__doc__); sys.exit(2)
    sys.exit(1 if asyncio.run(run(build, [Path(a) for a in args])) else 0)

if __name__ == "__main__":
    main()
