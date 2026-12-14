"""Old copies of the library leave the browser's storage (purgeStaleLibraries).
    python3 tests/test_purge.py [--build old.html]
The store gets the open library (Alpha, Bravo) and eight other libraries (three to remove, five to keep). The pass must remove only a library in which
every character is covered by the open one, with its thumbnails and portraits, and must keep the rest.
The open file is the plain build, so its library is dnd-sheet-2014-v1 and each seeded library is another one.
`--build` runs a different build: 2.197.2 (git show ca281a4:index.html) has no pass and must FAIL."""
import shutil
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
READY = "typeof _initDone !== 'undefined' && _initDone === true"
SEED = """async () => {
  const T = Date.now() - 864e5, OLD = Date.now() - 90 * 864e5, ch = (o) => JSON.stringify(o);
  document.getElementById('charname').value = 'Alpha'; save();
  const me = JSON.parse(csGet(KEY)); me.savedAt = T; csSet(KEY, ch(me)); window.__alpha = me.verId;
  csSet(BASE_KEY + '::bbb', ch({charname:'Bravo', savedAt:T}));
  const lib = async (id, recs) => { for(const [slot, d] of recs){ const k = 'dnd-sheet-file-' + id + (slot ? '::' + slot : '');
      await idbCharsPut(k, ch(d)); await idbCharsPut(k + '_thumb', 'thumb'); await idbPortraitPut(k, {data:'x'}); } };
  await lib('older', [['', {charname:'Alpha', verId:me.verId, savedAt:T - 5}], ['s1', {charname:'Bravo', savedAt:T - 5}], ['s2', {}]]);   // each one covered
  await lib('same',  [['', {charname:'Renamed', verId:me.verId, savedAt:T}]]);                         // the same character and time
  await lib('newer', [['', {charname:'Alpha', verId:me.verId, savedAt:T + 5}], ['s1', {charname:'Bravo', savedAt:T - 5}]]);   // work after the open copy
  await lib('else',  [['', {charname:'Bravo', savedAt:T - 5}], ['s1', {charname:'Zulu', savedAt:T - 5}]]);   // a character found nowhere else
  await lib('otherid', [['', {charname:'Alpha', verId:'not-mine', savedAt:T - 5}]]);                   // the same name, another character
  await lib('ancestor', [['', {charname:'Bravo', savedAt:OLD}], ['s1', {charname:'Dropped', savedAt:OLD}]]);   // an old copy of this library, one character dropped since
  await lib('stranger', [['', {charname:'Dropped', savedAt:OLD}]]);                                    // old, but no character of this library
  await idbCharsPut('dnd-sheet-file-broken', '{not json');                                             // cannot be judged
  await idbCharsPut('dnd-ver::::v1', ch({char:me.verId, t:1, data:'{}'}));
}"""
STATE = """() => new Promise(res => idb().then(db => { const tx = db.transaction(['chars', 'portraits']);
  const a = tx.objectStore('chars').getAllKeys(), b = tx.objectStore('portraits').getAllKeys();
  tx.oncomplete = () => res({chars: a.result.filter(k => k.indexOf(BASE_KEY) !== 0 && (k.indexOf('dnd-ver::') !== 0 || k === 'dnd-ver::::v1')).sort(), portraits: b.result.sort(), mine: a.result.filter(k => k.indexOf(BASE_KEY) === 0).length}); }))"""
KEEP = ["newer", "newer::s1", "else", "else::s1", "otherid", "stranger"]
WANT_CHARS = sorted(["dnd-sheet-file-" + k + x for k in KEEP for x in ("", "_thumb")] + ["dnd-sheet-file-broken", "dnd-ver::::v1"])
WANT_PORTRAITS = sorted("dnd-sheet-file-" + k for k in KEEP)

def run(engine, build):
    prof = tempfile.mkdtemp(); out = []
    def check(label, ok, got=""):
        out.append(bool(ok)); print(f"{'PASS' if ok else 'FAIL '} {engine} {label} {'' if ok else got}")
    with sync_playwright() as p:
        ctx = getattr(p, engine).launch_persistent_context(prof, headless=True, viewport={"width": 1300, "height": 900})
        pg = ctx.pages[0]; errs = []
        pg.on("pageerror", lambda e: "access control checks" in str(e) or errs.append(str(e)[:160]))   # WebKit reports the update check that a reload stopped
        pg.goto(build.as_uri()); pg.wait_for_function(READY, timeout=120000)
        pg.evaluate("localStorage.setItem('dnd-sheet-purge-day', new Date().toISOString().slice(0, 10))")   # the timed pass of this load stays out
        pg.reload(); pg.wait_for_function(READY, timeout=120000)
        pg.evaluate(SEED); pg.wait_for_timeout(400)
        before = pg.evaluate(STATE)
        if not pg.evaluate("typeof purgeStaleLibraries === 'function'"):
            check("the build has the pass", False); ctx.close(); return out
        dry = pg.evaluate("purgeStaleLibraries(true)")
        check("a count-only pass deletes nothing", pg.evaluate(STATE) == before and dry["purged"] == 3, dry)
        res = pg.evaluate("purgeStaleLibraries()"); after = pg.evaluate(STATE)
        check("three libraries removed, five kept", res["purged"] == 3 and res["kept"] == 5, res)
        check("the other records that stay", after["chars"] == WANT_CHARS, after["chars"])
        check("portraits follow their characters", after["portraits"] == WANT_PORTRAITS, after["portraits"])
        check("the open library is whole", after["mine"] == before["mine"] and pg.evaluate("characterSlots().length") == 2, after["mine"])
        check("a second pass removes nothing", pg.evaluate("purgeStaleLibraries()")["purged"] == 0)
        pg.evaluate("localStorage.removeItem('dnd-sheet-purge-day')"); pg.evaluate("idbCharsPut('dnd-sheet-file-late', '{}')")
        pg.reload(); pg.wait_for_function(READY, timeout=120000)
        pg.wait_for_function("localStorage.getItem('dnd-sheet-purge-day')", timeout=20000)
        check("the load starts the pass one time each day", "dnd-sheet-file-late" not in pg.evaluate(STATE)["chars"])
        check("no page error", not errs, errs[:2])
        ctx.close()
    shutil.rmtree(prof, ignore_errors=True)
    return out

def main():
    build = ROOT / "index.html"
    if "--build" in sys.argv: build = Path(sys.argv[sys.argv.index("--build") + 1]).resolve()
    res = []
    for engine in ("chromium", "webkit", "firefox"): res += run(engine, build)
    print(f"purge: pass {sum(res)} fail {len(res) - sum(res)}")
    sys.exit(0 if all(res) else 1)

if __name__ == "__main__":
    main()
