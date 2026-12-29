"""Evasion shows as a chip in Defenses (2.208.0).
The oracle is the page's own book data: each class or subclass feature with the name Evasion gives the class, the level
and the option group. The builder makes a character one level below and one at that level. PREV must show no chip.
Needs `pip install playwright` and `playwright install chromium`.
Usage: python3 tests/test_defenses.py"""
import asyncio
import subprocess
import sys

import edlib
import test_choices as tc
from playwright.async_api import async_playwright

PREV = "31936ff"   # 2.207.0
CHIPS = "() => { compute(); return [...document.querySelectorAll('#def-chips .def-chip')].filter(c => /evasion/i.test(c.textContent)).map(c => [c.textContent.trim(), c.title, c.className]); }"

def sources(html):
    """[(class, subclass, level, option group)] of each Evasion feature in the merged class list"""
    out = []
    for c in edlib.read_block(html)["classes"]:
        out += [(c["name"], "", f["level"], "") for f in c.get("features", []) if f["name"] == "Evasion"]
        for s in c.get("subclasses", []):
            out += [(c["name"], s["name"], f["level"], f.get("optGroup", "")) for f in s.get("features", []) if f["name"] == "Evasion"]
    return sorted(set(out))

async def made(page, cls, lvl, sub, group, take=True):
    await page.evaluate(tc.JS_BUILD, [cls, lvl, sub or None])
    if group and take: await page.evaluate("g => { wizClasses[0].subOpts = {[g]: 'Evasion'}; }", group)
    await page.evaluate("() => { createCharacter(); $('toolmodal').classList.remove('open'); toolPickMatches = []; }")
    return await page.evaluate(CHIPS)

async def main():
    check = tc.check; src = sources((tc.ROOT / "index.html").read_text(encoding="utf-8"))
    check("oracle: Monk 7, Rogue 7, Hunter 15 and Expert Sidekick 7 have Evasion", [(c, n) for c, _, n, _ in src] == [("Expert Sidekick", 7), ("Monk", 7), ("Ranger", 15), ("Rogue", 7)], src)
    async with async_playwright() as pw:
        b = await pw.chromium.launch(); page = await tc.boot(b, tc.ROOT / "index.html")
        for cls, sub, lvl, group in src:
            low, at = await made(page, cls, lvl - 1, sub, group), await made(page, cls, lvl, sub, group)
            check(f"{cls} {sub} {lvl - 1}: no Evasion chip", low == [], low)
            check(f"{cls} {sub} {lvl}: one green Evasion chip that names its source", len(at) == 1 and "def-chip-good" in at[0][2] and bool(at[0][1]), at)
            if group:
                no = await made(page, cls, lvl, sub, group, take=False); check(f"{cls} {sub} {lvl} without the option: no chip", no == [], no)
        both = await page.evaluate("() => { $('features').value = ''; charClasses = []; $('classlevel').value = 'Rogue 7, Monk 7'; }") or await page.evaluate(CHIPS)
        check("a hand-typed Rogue 7, Monk 7 has one chip with the two sources", len(both) == 1 and "Monk" in both[0][1] and "Rogue" in both[0][1], both)
        text = await page.evaluate("() => { $('classlevel').value = 'Fighter 9'; $('features').value = 'Swagger (Fighter 3). It looks like evasion, but it is not.'; }") or await page.evaluate(CHIPS)
        check("the word in the text of another feature gives no chip", text == [], text)
        check("no page error", page.errs == [], page.errs)
        old = await tc.boot(b, tc.OUT / "defenses-prev.html"); was = await made(old, "Rogue", 7, "", "")
        check(f"control: {PREV} shows no Evasion chip", was == [], was)
        await b.close()
    print("\n" + ("ALL PASS" if not tc.fails else f"{len(tc.fails)} FAILED"))
    return 1 if tc.fails else 0

if __name__ == "__main__":
    (tc.OUT / "defenses-prev.html").write_bytes(subprocess.run(["git", "-C", str(tc.ROOT), "show", f"{PREV}:index.html"], check=True, capture_output=True).stdout)
    sys.exit(asyncio.run(main()))
