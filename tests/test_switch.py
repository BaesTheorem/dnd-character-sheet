"""Character switch from Manage Characters.
    python3 tests/test_switch.py [--build old.html]
Three checks on a library of three characters, each in Chromium, WebKit and Firefox:
  switch  a click on a card opens that character
  lost    the reload comes back at the OLD address (the fault is injected), and the page must open the chosen character
  back    the Back button after a switch opens the character of that address
`--build` runs a different build. The release before the fix (git show 7de7b1c:index.html) must FAIL lost and back."""
import shutil
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
READY = "typeof __old === 'undefined' && typeof _initDone !== 'undefined' && _initDone === true"
# The fault: a reload that keeps the address the page had before the click.
FAULT = """try{ const u = sessionStorage.getItem('__fault'); if(u){ sessionStorage.removeItem('__fault'); history.replaceState(null, '', u); } }catch(e){}"""
SEED = """() => { document.getElementById('charname').value = 'Alpha'; save();
  csSet(BASE_KEY + '::bbb', JSON.stringify({charname:'Bravo', savedAt:Date.now()}));
  csSet(BASE_KEY + '::ccc', JSON.stringify({charname:'Charlie', savedAt:Date.now()})); }"""
STATE = "({slot: SLOT, name: document.getElementById('charname').value, hash: location.hash})"

def ready(pg):
    pg.wait_for_function(READY, timeout=120000)
    pg.evaluate("typeof dismissIntro === 'function' && dismissIntro()")

def click_card(pg, name, fault=False):
    pg.evaluate("""([name, fault]) => { window.__old = 1; if(fault) sessionStorage.setItem('__fault', location.href);
        openCharMgr();
        const card = [...document.querySelectorAll('#charmgr .cm-card')].find(c => c.querySelector('.cm-name').textContent.trim() === name);
        card.querySelector('.cm-meta').click(); }""", [name, fault])
    try: pg.wait_for_function(READY, timeout=20000)   # no load follows a click on the card of the open character
    except Exception: pg.evaluate("delete window.__old; try{ sessionStorage.removeItem('__fault'); }catch(e){}")
    ready(pg)
    return pg.evaluate(STATE)

def run(engine, build):
    prof = tempfile.mkdtemp(); out = []
    with sync_playwright() as p:
        ctx = getattr(p, engine).launch_persistent_context(prof, headless=True, viewport={"width": 1300, "height": 900})
        ctx.add_init_script(FAULT)
        pg = ctx.pages[0]; errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:160]))
        pg.goto(build.as_uri()); ready(pg)
        pg.evaluate(SEED); pg.wait_for_timeout(600)
        def check(label, got, slot, name):
            ok = got["slot"] == slot and got["name"] == name and got["hash"] == ("#slot=" + slot if slot else got["hash"] if got["hash"] in ("", "#") else "?")
            out.append(ok); print(f"  {'ok  ' if ok else 'FAIL'} {engine} {label}: {got}")
        check("switch to Bravo", click_card(pg, "Bravo"), "bbb", "Bravo")
        check("switch to Charlie", click_card(pg, "Charlie"), "ccc", "Charlie")
        check("switch to the default", click_card(pg, "Alpha"), "", "Alpha")
        check("lost: Alpha to Bravo", click_card(pg, "Bravo", fault=True), "bbb", "Bravo")
        check("lost: Bravo to Charlie", click_card(pg, "Charlie", fault=True), "ccc", "Charlie")
        check("lost: Charlie to the default", click_card(pg, "Alpha", fault=True), "", "Alpha")
        click_card(pg, "Bravo")
        pg.evaluate("window.__old = 1"); pg.go_back()
        try: pg.wait_for_function(READY, timeout=15000)   # a build that does not follow the address never loads again
        except Exception: pg.evaluate("delete window.__old")
        check("back: to the default", pg.evaluate(STATE), "", "Alpha")
        pg.reload(); ready(pg)
        check("a plain reload stays", pg.evaluate(STATE), "", "Alpha")
        if errs: out.append(False); print("  FAIL page errors", errs[:3])
        ctx.close()
    shutil.rmtree(prof, ignore_errors=True)
    return out

def main():
    build = ROOT / "index.html"
    if "--build" in sys.argv: build = Path(sys.argv[sys.argv.index("--build") + 1]).resolve()
    res = []
    for engine in ("chromium", "webkit", "firefox"): res += run(engine, build)
    print(f"switch: pass {sum(res)} fail {len(res) - sum(res)}")
    sys.exit(0 if all(res) else 1)

if __name__ == "__main__":
    main()
