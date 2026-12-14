"""The saved file, and the work of one load and one recompute (2.198.2).
    python3 tests/test_savefile.py [index] [save] [portrait] [key] [memo] [load] [--build old.html]
index     a file whose baked source index lacks a book still has that book after a rebuild of the sources
save      the Save file has no copy of the derived index, the rest of its data block is what 2.198.1 wrote, and it opens
portrait  the open character's picture is in a Save 2 times, and the saved file shows it (Universal and Classic)
key       the storage key of a file is the value that the old hash loop gives
memo      a recompute builds each lookup table one time, and gives the same sheet with the memo off
load      a load parses the data block one time and the roster one time (a saved file, and the plain build)
`--build` runs another build. 2.198.1 (git show 7b6cf68:index.html) must FAIL each part but `key`: the old loop is the
oracle of that part, so an old build passes it.
One more part runs only by name, because it needs a file of yours:
  copy    SHEET_COPY=/path/to/a/saved/sheet.html: the copy's own Update runs against this working tree. The new file
          must then keep each book through a rebuild and give the same sheet for each character with the memo off.
          The file is copied first. The original is never written. The output has names: keep it out of the repo.
Needs `pip install playwright` and `playwright install chromium`."""
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import traceback
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tmp" / "test-out" / "savefile"   # tmp/ is gitignored
PREV = "7b6cf68"   # 2.198.1, the last release before this work
READY = "(() => { try { return _initDone === true } catch (e) { return false } })()"
BIG = 5_000_000   # a JSON pass over more characters than this is a pass through the data block

COUNT = """(() => { window.__parse = []; window.__big = []; const P = JSON.parse, S = JSON.stringify;
  JSON.parse = function (t, r) { if (typeof t === 'string' && t.length >= 2000) { window.__parse.push(t.length); if (t.length >= %d) window.__big.push(t.length); } return P.call(JSON, t, r); };
  JSON.stringify = function (v, r, s) { const o = S.call(JSON, v, r, s); if (typeof o === 'string' && o.length >= %d) window.__big.push(o.length); return o; };
})();""" % (BIG, BIG)

SAVE = """async () => { const b = await buildSheetHtml(), a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([b.html], {type: 'text/html'})); a.download = 'saved.html'; document.body.appendChild(a); a.click(); a.remove(); return b.count; }"""

STATE = "({index: DATA.sources.length, books: DATA._meta.books.length, spells: DATA.spells.length, brew: homebrewSources.length})"

PICK = """() => { const raw = DATA._meta.raw, n = b => ['spells', 'races', 'feats', 'monsters'].reduce((t, c) => t + ((raw[b] || {})[c] || []).length, 0);
  const victim = DATA._meta.books.slice(1).sort((a, b) => n(b) - n(a))[0];
  return {victim, index: JSON.stringify(DATA.sources.filter(s => s.name !== victim))}; }"""

REBUILD = """() => { rebuildFromSources(); const out = {books: DATA._meta.books.length, index: DATA.sources.length};
  for (const k of Object.keys(DATA)) { if (k === '_meta' || k === 'sources' || k === 'homebrew') continue; const v = DATA[k];
    out[k] = Array.isArray(v) ? v.length : (v && typeof v === 'object' ? Object.keys(v).length : 1); }
  return out; }"""

PORTRAIT = """async (classic) => { const c = document.createElement('canvas'); c.width = 240; c.height = 320; const g = c.getContext('2d');
  for (let y = 0; y < 320; y += 8) for (let x = 0; x < 240; x += 8) { g.fillStyle = 'hsl(' + ((x * 7 + y * 13) % 360) + ',70%,' + (30 + (x + y) % 40) + '%)'; g.fillRect(x, y, 8, 8); }
  portraitData = {data: c.toDataURL('image/png'), name: 'test.png', type: 'image/png'}; renderPortrait(); await persistPortrait(portraitData);
  document.getElementById('charname').value = 'Portrait Test';
  if (classic) { if (typeof renderThemeOptions === 'function') renderThemeOptions(); const s = document.getElementById('set-theme'); s.value = 'classic'; s.dispatchEvent(new Event('change', {bubbles: true})); }
  save(); flushSave(); return portraitData.data; }"""

SHOWN = """() => { const im = document.getElementById('portrait-img'), cl = document.querySelector('.cl-port-img'), data = (portraitData && portraitData.data) || '';
  return {name: document.getElementById('charname').value, data, img: !!data && !im.hidden && im.getAttribute('src') === data,
    minis: [...document.querySelectorAll('#mini-embed .mp')].map(e => e.style.backgroundImage.indexOf('data:image') >= 0),
    classic: document.body.classList.contains('classic-layout'), slot: !!data && !!cl && !cl.hidden && cl.getAttribute('src') === data}; }"""

KEYS = """() => { const old = s => { let h = 5381; for (let i = 0; i < s.length; i++) h = ((h * 33) ^ s.charCodeAt(i)) >>> 0; return h.toString(36); };
  let seed = 12345, bad = 0; const rnd = () => (seed = (Math.imul(seed, 1103515245) + 12345) >>> 0) / 4294967296;
  for (let n = 0; n < 3000; n++) { let s = ''; for (let i = Math.floor(rnd() * 300); i > 0; i--) s += String.fromCharCode(Math.floor(rnd() * 65536)); if (old(s) !== _hashStr(s)) bad++; }
  const long = ('\\u00e9\\ud83d\\ude00 portrait ' + String.fromCharCode(65535, 0, 55357)).repeat(250000);
  return {key: BASE_KEY, want: 'dnd-sheet-file-' + old(_EMBEDDED), chars: _EMBEDDED.length, bad, long: old(long) === _hashStr(long), control: old(long) !== old(long + 'x')}; }"""

MEMO_SETUP = """() => { _suppressSave = true; const e = document.getElementById('classlevel'); e.value = 'Fighter 5'; e.dispatchEvent(new Event('input', {bubbles: true}));
  const src = homebrewSources.find(s => Object.values(s.items || {}).some(i => i.aw && i.attune)); if (!src) return null;
  const it = Object.values(src.items).find(i => i.aw && i.attune); addInvItem(it.name); compute();
  const sel = document.getElementById('attune-0'); if (![...sel.options].some(o => o.value === it.name)) sel.add(new Option(it.name, it.name));
  sel.value = it.name; sel.dispatchEvent(new Event('change', {bubbles: true}));
  const ov = awEnsureOverride(it); ov.points = (ov.points || 0) + 2; compute();
  return {item: it.name.toLowerCase(), attuned: [...attunedNames()], source: JSON.stringify(it).length}; }"""

BUILDS = """() => { const name = typeof hbActiveItemsNow === 'function' ? 'hbActiveItemsNow' : 'hbActiveItems', o = window[name]; let n = 0;
  window[name] = function () { n++; return o.apply(this, arguments); };
  try { compute(); } finally { window[name] = o; }
  return n; }"""

SIG = """const sig = () => { const v = []; document.querySelectorAll('input, textarea, select').forEach(e => v.push((e.id || e.className) + '=' + ((e.type === 'checkbox' || e.type === 'radio') ? e.checked : e.value)));
  return v.join('\\n') + '\\n##' + document.body.innerText; };"""

ON_OFF = "() => { " + SIG + """ if (typeof computePass !== 'function') return null;
  computePass(); const off = sig(); compute(); const on = sig(); compute(); const again = sig();
  const e = document.getElementById('classlevel'), was = e.value; e.value = 'Fighter 6'; compute(); const other = sig(); e.value = was; compute();
  return {same: off === on, stable: on === again, control: other !== on, size: on.length, idle: _pass === null && _passDepth === 0}; }"""

EDGES = """(lc) => { const src = homebrewSources.find(s => (s.items || {})[lc]).items[lc], before = JSON.stringify(src);
  const a = hbActiveItems(), b = hbActiveItems(), p = awOverrides[lc].points; awOverrides[lc].points = p + 1; const c = hbActiveItems(); awOverrides[lc].points = p;
  const o = window.computePass; let threw = false; window.computePass = function () { hbActiveItems(); throw new Error('a test error'); };
  try { compute(); } catch (e) { threw = true; } window.computePass = o;
  const odd = {a: 1, b: 'x', c: [1, undefined, () => 1, NaN, {d: undefined, e: null, f: Infinity}], g: undefined, h: () => 2, i: {j: [[]], k: -1.5, l: true}};
  const same = v => JSON.stringify(plainClone(v)) === JSON.stringify(JSON.parse(JSON.stringify(v))), items = homebrewSources.flatMap(s => Object.values(s.items || {})), copy = plainClone(src);
  return {fresh: a !== b && a[lc] !== b[lc], follows: b[lc].aw.points === p && c[lc].aw.points === p + 1, source: JSON.stringify(src) === before,
    threw, idle: _pass === null && _passDepth === 0, odd: same(odd), items: items.length > 0 && items.every(same), apart: copy !== src && copy.aw !== src.aw}; }"""

LOADS = """() => { const n = id => document.getElementById(id).textContent.length, c = len => window.__parse.filter(x => x === len).length;
  return {data: c(n('source-data')), roster: c(n('embedded-roster')), sizes: [n('source-data'), n('embedded-roster'), n('embedded-data')]}; }"""

COPY_REBUILD = """() => { const raw = DATA._meta.raw || {}, off = new Set(DATA._meta.disabled || []), books = DATA._meta.books.slice(), index = DATA.sources.map(s => s.name);
  const names = () => ({itemText: Object.keys(DATA.itemText || {}), monsters: (DATA.monsters || []).map(m => m.name), spells: (DATA.spells || []).map(s => s.name), races: (DATA.races || []).map(r => r.name)});
  const live = {};   // each name that the per-book copy of an enabled book holds: a rebuild must keep these
  books.forEach(b => { if (off.has(b) || !raw[b]) return; Object.keys(names()).forEach(c => { const v = raw[b][c]; if (!v) return;
    (Array.isArray(v) ? v.map(e => e && e.name) : Object.keys(v)).forEach(n => (live[c] = live[c] || new Set()).add(n)); }); });
  const a = names(); rebuildFromSources(); refreshAfterData(); const b = names(), lost = {}, other = {};
  for (const c of Object.keys(a)) { const has = new Set(b[c]), gone = a[c].filter(n => !has.has(n)); lost[c] = gone.filter(n => live[c] && live[c].has(n)).length; other[c] = gone.length - lost[c]; }
  return {lost, other, books: books.length, absent: books.filter(n => index.indexOf(n) < 0).length, off: off.size, bare: books.filter(n => !raw[n]).length,
    chars: (JSON.parse(document.getElementById('embedded-roster').textContent || 'null') || {chars: []}).chars.length}; }"""

COPY_CHAR = "(i) => { " + SIG + """ _suppressSave = true; const c = JSON.parse(document.getElementById('embedded-roster').textContent).chars[i];
  applyAll(JSON.parse(JSON.stringify(c.data))); compute();
  const o = window.hbActiveItemsNow; let n = 0; window.hbActiveItemsNow = function () { n++; return o.apply(this, arguments); };
  computePass(); const off = sig(), offBuilds = n; n = 0; compute(); const on = sig(), onBuilds = n; compute(); const again = sig(); window.hbActiveItemsNow = o;
  return {name: document.getElementById('charname').value || '(no name)', cls: document.getElementById('classlevel').value, same: off === on, stable: on === again, offBuilds, onBuilds}; }"""

fails = []
made = {}   # (build, classic) -> (file, picture, html): one Save with a picture serves three parts


def check(label, ok, got=None):
    print(("PASS " if ok else "FAIL  ") + label + ("" if ok or got is None else " :: " + str(got)[:500]))
    if not ok:
        fails.append(label)


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def prev_file():
    """2.198.1 from git, as a file."""
    p = OUT / "prev.html"
    if not p.exists():
        p.write_bytes(subprocess.run(["git", "show", f"{PREV}:index.html"], cwd=ROOT, capture_output=True, check=True).stdout)
    return p


def island(html, name):
    """(start, end) of the text in the script element with this id."""
    m = re.search(r'<script[^>]*id="' + name + r'"[^>]*>', html)
    assert m, f"no script element {name}"
    return m.end(), html.index("</script>", m.end())


def block(html, name):
    a, z = island(html, name)
    return json.loads(html[a:z])


async def fresh(pw, url, init=None):
    """A page of the file at `url` in a new browser with empty storage: (browser, page, page errors)."""
    b = await pw.chromium.launch(headless=True, args=["--mute-audio"])
    ctx = await b.new_context(viewport={"width": 1300, "height": 900}, accept_downloads=True)
    page = await ctx.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)[:300]))
    if init:
        await page.add_init_script(init)
    await page.goto(url, wait_until="load", timeout=180000)
    await ready(page)
    return b, page, errs


async def ready(page):
    await page.wait_for_function(READY, timeout=180000, polling=100)
    await page.wait_for_timeout(1500)   # the portrait and the roster repair come after init


async def save_to(page, dest):
    """Run the app's Save and keep the file. Returns its text."""
    async with page.expect_download(timeout=180000) as di:
        await page.evaluate(SAVE)
    await (await di.value).save_as(str(dest))
    return read(dest)


async def portrait_file(pw, build, classic):
    """A Save of one character with a picture, made by `build`. Cached for the run."""
    key = (str(build), classic)
    if key not in made:
        b, page, _ = await fresh(pw, build.as_uri())
        data = await page.evaluate(PORTRAIT, classic)
        await page.wait_for_timeout(700)
        dest = OUT / f"portrait-{'classic' if classic else 'universal'}.html"
        made[key] = (dest, data, await save_to(page, dest))
        await b.close()
    return made[key]


async def t_index(pw, build):
    b, page, _ = await fresh(pw, build.as_uri())
    pick = await page.evaluate(PICK)
    healthy = await page.evaluate(REBUILD)
    await b.close()
    html = read(build)
    a, z = island(html, "source-data")
    d = json.loads(html[a:z])
    d["sources"] = json.loads(pick["index"])   # what a Save of an old build baked, after an update merge added a book
    stale = OUT / "stale.html"
    write(stale, html[:a] + json.dumps(d, ensure_ascii=False, separators=(",", ":")) + html[z:])
    b, page, errs = await fresh(pw, stale.as_uri())
    names = await page.evaluate("DATA.sources.map(s => s.name)")
    check("index: a baked index that lacks a book has the book again after the load", pick["victim"] in names, len(names))
    got = await page.evaluate(REBUILD)
    check("index: a rebuild of the sources keeps each book of that file", got == healthy, {k: (healthy.get(k), got.get(k)) for k in healthy if healthy.get(k) != got.get(k)})
    check("index: no page error", not errs, errs[:2])
    await b.close()
    b, page, _ = await fresh(pw, prev_file().as_uri())
    old = await page.evaluate(REBUILD)
    await b.close()
    check("index: a rebuild of a file with no baked index gives the counts of 2.198.1", healthy == old, {k: (old.get(k), healthy.get(k)) for k in old if old.get(k) != healthy.get(k)})


async def blank_save(pw, build, name):
    b, page, errs = await fresh(pw, build.as_uri(), COUNT)
    state = await page.evaluate(STATE)
    await page.evaluate("window.__big.length = 0")
    html = await save_to(page, OUT / name)
    big = await page.evaluate("window.__big.slice()")
    await b.close()
    return html, big, state, errs


async def t_save(pw, build):
    html, big, state, errs = await blank_save(pw, build, "save.html")
    old_html, old_big, _, _ = await blank_save(pw, prev_file(), "save-prev.html")
    new, old = block(html, "source-data"), block(old_html, "source-data")
    check("save: the file has no copy of the derived index", "sources" not in new, f"{len(json.dumps(new.get('sources'))) / 1e6:.1f} M characters")
    want = {k: v for k, v in old.items() if k != "sources"}
    check("save: the rest of the data block is what 2.198.1 wrote, in the same order", new == want and list(new) == list(want), [k for k in want if new.get(k) != want[k]][:8] + sorted(set(new) - set(want)))
    check("save: 4 passes through the data block (2.198.1: 8)", len(big) <= 4, (len(big), len(old_big)))
    print(f"     save: the file of a blank sheet is {len(old_html) / 1e6:.1f} MB at 2.198.1 and {len(html) / 1e6:.1f} MB from this build")
    b, page, errs2 = await fresh(pw, (OUT / "save.html").as_uri())
    after = await page.evaluate(STATE)
    check("save: the saved file opens with each book, spell and homebrew source", after == state, (state, after))
    check("save: no page error", not errs and not errs2, (errs + errs2)[:2])
    await b.close()


async def t_portrait(pw, build):
    for classic in (False, True):
        tag = "Classic" if classic else "Universal"
        dest, data, html = await portrait_file(pw, build, classic)
        n = html.count(data[data.index(",") + 1:][:400])
        check(f"portrait: a {tag} Save holds the picture 2 times (the character and its library entry)", n == 2, n)
        b, page, errs = await fresh(pw, dest.as_uri())
        for when in ("opens", "opens again from the browser's own store"):
            r = await page.evaluate(SHOWN)
            ok = r["name"] == "Portrait Test" and r["data"] == data and r["img"] and len(r["minis"]) >= 2 and all(r["minis"]) and (not classic or (r["classic"] and r["slot"]))
            check(f"portrait: the saved {tag} file {when} with the picture and the cut-outs", ok, {k: v for k, v in r.items() if k != "data"})
            await page.reload()
            await ready(page)
        check(f"portrait: no page error ({tag})", not errs, errs[:2])
        await b.close()


async def t_key(pw, build):
    dest, _, _ = await portrait_file(pw, build, False)
    b, page, errs = await fresh(pw, dest.as_uri())
    r = await page.evaluate(KEYS)
    check("key: the storage key of a saved file is the value of the old loop", r["key"] == r["want"] and r["chars"] > 2000, r)
    check("key: 3,000 strings over the full range of characters and one of 5 M characters give the old values", r["bad"] == 0 and r["long"] and r["control"], r)
    check("key: no page error", not errs, errs[:2])
    await b.close()


async def t_memo(pw, build):
    b, page, errs = await fresh(pw, build.as_uri())
    made_it = await page.evaluate(MEMO_SETUP)
    if not made_it:
        check("memo: the build ships an Ancestral Weapon to test with", False)
        await b.close()
        return
    builds = await page.evaluate(BUILDS)
    check("memo: a recompute builds the table of homebrew items one time", builds == 1, builds)
    r = await page.evaluate(ON_OFF)
    if r is None:
        check("memo: the build has the memo for one pass", False)
        await b.close()
        return
    check("memo: the sheet is the same with the memo off (and the comparison sees a change of level)", r["same"] and r["stable"] and r["control"] and r["size"] > 5000, r)
    e = await page.evaluate(EDGES, made_it["item"])
    check("memo: a read after the recompute builds the table again and follows a change", e["fresh"] and e["follows"] and r["idle"], e)
    check("memo: an error in a recompute ends the memo", e["threw"] and e["idle"], e)
    check("memo: the copy of a tuned weapon is what a JSON copy gives, apart from the source item, which stays as it was", e["odd"] and e["items"] and e["apart"] and e["source"], e)
    check("memo: no page error", not errs, errs[:2])
    await b.close()


async def t_load(pw, build):
    dest, _, _ = await portrait_file(pw, build, False)
    b, page, errs = await fresh(pw, dest.as_uri(), COUNT)
    first = await page.evaluate(LOADS)
    await page.reload()
    await ready(page)
    again = await page.evaluate(LOADS)
    check("load: the first open of a saved file parses the data block one time and the roster one time", (first["data"], first["roster"]) == (1, 1), first)
    check("load: each later open does the same", (again["data"], again["roster"]) == (1, 1), again)
    check("load: no page error", not errs, errs[:2])
    await b.close()
    b, page, _ = await fresh(pw, build.as_uri(), COUNT)   # the plain build draws the conditions panel before the data is ready
    plain = await page.evaluate(LOADS)
    check("load: the plain build parses the data block one time", plain["data"] == 1, plain)
    await b.close()


async def t_copy(pw, build):
    """A real saved copy, from the SHEET_COPY variable. See the usage text."""
    src = os.environ.get("SHEET_COPY", "")
    if not src:
        print("SKIP copy: set SHEET_COPY to the path of a saved sheet file")
        return
    import perf   # the Save measurement of tests/perf.py
    import test_textfix as tf   # the Update of an old copy
    work = OUT / "copy"
    work.mkdir(parents=True, exist_ok=True)
    try:
        mine = work / "copy.html"
        shutil.copyfile(src, mine)
        b = await pw.chromium.launch(headless=True, args=["--mute-audio"])
        await tf.press_update(b, mine, work / "updated.html", build=build.read_bytes())
        html = read(work / "updated.html")
        d = block(html, "source-data")
        baked = [s["name"] for s in d.get("sources") or []]
        print(f"     copy: the copy's own Update wrote {len(html) / 1e6:.1f} MB. Its baked index has {len(baked)} entries and lacks {len([n for n in d['_meta']['books'] if n not in baked]) if baked else 0} of {len(d['_meta']['books'])} books")
        ctx = await b.new_context(user_agent=tf.UA, viewport={"width": 1300, "height": 900})
        page = await tf.boot(ctx, (work / "updated.html").as_uri())
        r = await page.evaluate(COPY_REBUILD)
        check("copy: after the load, the index has each book of the file", r["absent"] == 0, r)
        check("copy: a rebuild of the sources keeps each name that the copy of an enabled book holds", not any(r["lost"].values()), r["lost"])
        print(f"     copy: {r['off']} of {r['books']} books are off and {r['bare']} have no per-book copy. The rebuild drops what only those hold: {r['other']}")
        bad = 0
        for i in range(r["chars"]):
            c = await page.evaluate(COPY_CHAR, i)
            ok = c["same"] and c["stable"] and c["onBuilds"] <= 1
            bad += not ok
            print(f"     {i + 1:>2}. {c['name'][:28]:<28} {c['cls'][:30]:<30} table builds in a recompute: {c['offBuilds']} with the memo off, {c['onBuilds']} with it on{'' if ok else '   <-- DIFFERENT SHEET' if not c['same'] else '   <-- NOT STABLE'}")
        check(f"copy: each of the {r['chars']} characters gives the same sheet with the memo off", bad == 0 and r["chars"] > 0, bad)
        await page.evaluate("window.__big = []")
        s = await page.evaluate(perf.SAVE)
        print(f"     copy: a Save from this build is {s['html'] / 1e6:.1f} MB for {s['chars']} characters: source data {s['source'] / 1e6:.1f} MB (index {s['sources'] / 1e6:.1f}), "
              f"roster {s['roster'] / 1e6:.1f} MB (portraits {s['portraits'] / 1e6:.1f}), copies of the open portrait: {s['copies']}")
        check("copy: the Save from the updated copy has no index and 2 copies of the open portrait at most", s["sources"] <= 4 and s["copies"] <= 2, (s["sources"], s["copies"]))
        check("copy: no page error", not page.errs, page.errs[:2])   # pyright: ignore[reportAttributeAccessIssue] - tf.boot puts the list on the page
        await b.close()
    finally:
        shutil.rmtree(work, ignore_errors=True)   # the copies hold a player's characters


TESTS = {"index": t_index, "save": t_save, "portrait": t_portrait, "key": t_key, "memo": t_memo, "load": t_load}
BY_NAME = {"copy": t_copy}   # needs a file of yours


async def main():
    args = sys.argv[1:]
    build = ROOT / "index.html"
    if "--build" in args:
        i = args.index("--build")
        build = Path(args[i + 1]).resolve()
        del args[i:i + 2]
    OUT.mkdir(parents=True, exist_ok=True)
    try:
        async with async_playwright() as pw:
            for n in args or list(TESTS):
                print(f"--- {n}")
                try:
                    await {**TESTS, **BY_NAME}[n](pw, build)
                except Exception as e:   # noqa: BLE001 - one part that stops must not hide the result of the others
                    traceback.print_exc(limit=3)
                    check(f"{n}: ran to completion", False, repr(e)[:300])
    finally:
        shutil.rmtree(OUT, ignore_errors=True)   # each saved file is 20 MB and more
    print("\nFAILED:" if fails else "\nALL PASS", fails if fails else "")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    asyncio.run(main())
