"""What "Edit Character" does to each character of a real saved copy, with no change made in the builder.
The copy's own Update runs against a build (the working tree, or --build path.html). Then each character of its roster
loads, the builder opens and closes, and the script prints what changed on the sheet: the lines of the Proficiencies
box, the ticked skills and saving throws, the number of feature blocks, the banner, and if the tool dialog opened.
An Edit with no change must leave a character as it is, so read each printed line. Run it for the release before and
for the working tree, and compare the two outputs: a line in the second one only is the work of the change.
The copy is opened from a work folder that the script removes, because it holds a player's characters. The output has
their names: keep it out of the repo.
Needs `pip install playwright` and `playwright install chromium`.
Usage: SHEET_COPY="/path/to/a saved sheet.html" python3 tests/edit_copy.py [--build path.html]"""
import asyncio, os, shutil, sys
from pathlib import Path
from playwright.async_api import async_playwright
import test_textfix as tf

ROOT = Path(__file__).resolve().parents[1]
JS_COUNT = r"""() => { try{ return JSON.parse(document.getElementById("embedded-roster").textContent).chars.length; }catch(e){ return 0; } }"""
JS_EDIT = r"""(i) => { const c = JSON.parse(document.getElementById("embedded-roster").textContent).chars[i]; applyAll(JSON.parse(JSON.stringify(c.data)));
  const snap = () => ({prof: $("proficiencies").value.split("\n"), ticks: [...document.querySelectorAll('#skills input[type="checkbox"]:checked, #saves input[type="checkbox"]:checked')].map(x => x.id).sort(),
    feats: _splitBlocks($("features").value).length, flag: getComputedStyle($("decisions-flag")).display !== "none" ? $("decisions-flag").textContent.replace(/\s+/g, " ") : ""});
  const a = snap(); let modal = false, err = "";
  if(characterCreated){ try{ openWizard(); createCharacter(); modal = $("toolmodal").classList.contains("open"); $("toolmodal").classList.remove("open"); }catch(e){ err = String(e).slice(0, 300); } }
  return {name: $("charname").value || "(no name)", cls: $("classlevel").value, built: characterCreated, a, b: snap(), modal, err}; }"""

async def main():
    src = os.environ.get("SHEET_COPY", ""); args = sys.argv[1:]
    if not src: print(__doc__); sys.exit(2)
    build = Path(args[1]).resolve() if args[:1] == ["--build"] else ROOT / "index.html"
    work = tf.OUT / "edit-copy"; work.mkdir(exist_ok=True)
    try:
        mine = work / "copy.html"; shutil.copyfile(src, mine)
        async with async_playwright() as pw:
            b = await pw.chromium.launch(headless=True, args=["--mute-audio"])
            await tf.press_update(b, mine, work / "updated.html", build=build.read_bytes())
            ctx = await b.new_context(user_agent=tf.UA); page = await tf.boot(ctx, (work / "updated.html").as_uri())
            n = await page.evaluate(JS_COUNT); print(f"build {await page.evaluate('APP_SEMVER')}: {n} characters")
            for i in range(n):
                r = await page.evaluate(JS_EDIT, i); a, z = r["a"], r["b"]; out = []
                out += [f"  - {l}" for l in a["prof"] if l not in z["prof"]] + [f"  + {l}" for l in z["prof"] if l not in a["prof"]]
                if a["prof"] != z["prof"] and sorted(a["prof"]) == sorted(z["prof"]): out.append("  the lines of the box changed their order")
                out += [f"  tick off: {t}" for t in a["ticks"] if t not in z["ticks"]] + [f"  tick on: {t}" for t in z["ticks"] if t not in a["ticks"]]
                if a["feats"] != z["feats"]: out.append(f"  feature blocks: {a['feats']} -> {z['feats']}")
                if a["flag"] != z["flag"]: out.append(f"  banner: {a['flag'][:150]!r} -> {z['flag'][:150]!r}")
                if r["modal"]: out.append("  the tool dialog opened")
                if r["err"]: out.append("  ERROR " + r["err"])
                print(f"{i + 1:>2}. {r['name'][:28]:<28} {r['cls'][:30]:<30} " + ("not built in the builder" if not r["built"] else ("no change" if not out else "")))
                for l in out: print(l[:220])
            if page.errs: print("PAGE ERRORS", page.errs)
            await b.close()
    finally:
        shutil.rmtree(work, ignore_errors=True)

if __name__ == "__main__": asyncio.run(main())
