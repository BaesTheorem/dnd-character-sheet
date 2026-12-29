"""The saved file, and the work of one load and one recompute (2.198.2). The size of a stored picture (2.199.0).
    python3 tests/test_savefile.py [index] [save] [portrait] [shrink] [key] [memo] [load] [pack] [write] [--build old.html]
index     a file whose baked source index lacks a book still has that book after a rebuild of the sources
save      the Save file has no copy of the derived index, the rest of its data block is what 2.198.1 wrote, and it opens
portrait  the open character's picture is in a Save 2 times, and the saved file shows it (Universal and Classic)
shrink    a large picture is stored at 2048 px on its long side (Chromium and WebKit), a small, animated or cut-out
          one keeps what it has, and a Save does that one time for the pictures an older build stored
key       the storage key of a file is the value that the old hash loop gives
memo      a recompute builds each lookup table one time, and gives the same sheet with the memo off
load      a load parses the data block one time and the roster one time (a saved file, and the plain build). The saved
          file holds form G: the gzip reader of the browser reads it one time, and fflate reads it where the browser
          has no such reader, or where that reader gives no result, a text that is not JSON or an error
pack      the smaller forms of the data block (plans/save-file-one-copy.md): the page reads the plain form, form S and
          form G to the same block, at each place that reads it, and the build before it (PACK_PREV) reads only the plain
          form. The outside writer of the two smaller forms is tests/edlib.py
write     each writer of a file (Save, the blank sheet, the export of one character, the file of an update) writes
          form G, the file opens with the same data, a fault of the gzip gives form S, and a fault of the pack or of
          the reader gives the plain block. The release before (WRITE_PREV) must FAIL each check of this part but four:
          "no page error", "control", the script end tag and "Import files…" (that release has the last two)
`--build` runs another build. 2.198.1 (git show 7b6cf68:index.html) must FAIL each part but `key`: the old loop is the
oracle of that part, so an old build passes it.
One more part runs only by name, because it needs a file of yours:
  copy    SHEET_COPY=/path/to/a/saved/sheet.html: the copy's own Update runs against this working tree. The new file
          must then keep each book through a rebuild and give the same sheet for each character with the memo off.
          The file is copied first. The original is never written. The output has names: keep it out of the repo.
Needs `pip install playwright` and `playwright install chromium`."""
import asyncio
import base64
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

from playwright.async_api import TimeoutError as PwTimeout
from playwright.async_api import async_playwright

import edlib
import test_blankprint as BP
import test_textfix as TF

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


# A picture with detail in each pixel, so that its file is large. `clear` cuts the top and the left edge out.
NOISE = """([w, h, kind, clear]) => { const c = document.createElement('canvas'); c.width = w; c.height = h; const g = c.getContext('2d'), im = g.createImageData(w, h), d = im.data; let s = 12345;
  for (let i = 0, p = 0; i < d.length; i += 4, p++) { s = (s * 1103515245 + 12345) >>> 0; const n = (s >>> 16) & 63, x = p % w, y = (p / w) | 0;
    d[i] = ((x >> 5) * 37 + n) & 255; d[i + 1] = ((y >> 5) * 53 + n) & 255; d[i + 2] = (((x + y) >> 4) * 11 + n) & 255; d[i + 3] = (clear && (x < 200 || y < 200)) ? 0 : 255; }
  g.putImageData(im, 0, 0); return c.toDataURL(kind, 0.92); }"""
MOVES = "R0lGODlhCAAIAIEAAMgeHgAAAAAAAAAAACH/C05FVFNDQVBFMi4wAwEAAAAh+QQAHgAAACwAAAAACAAIAAAIDwABCBxIsKDBgwgTKkwYEAAh+QQBHgABACwAAAAACAAIAIEeHsgAAAAAAAAAAAAIDwABCBxIsKDBgwgTKkwYEAA7"   # a GIF of 2 frames
PIC = """async () => { const p = portraitData; if (!p) return {fit: 0, w: 0, h: 0, len: 0, data: ''};
  const im = new Image(), ok = await new Promise(r => { im.onload = () => r(true); im.onerror = () => r(false); im.src = p.data; }); let corner = null, mid = null;
  if (ok) { const c = document.createElement('canvas'); c.width = im.naturalWidth; c.height = im.naturalHeight; const g = c.getContext('2d'); g.drawImage(im, 0, 0);
    corner = g.getImageData(2, 2, 1, 1).data[3]; mid = g.getImageData(c.width >> 1, c.height >> 1, 1, 1).data[3]; }
  const st = await idbPortraitGet(KEY), el = document.getElementById('portrait-img');
  return {name: p.name, type: p.type, fit: p.fit || 0, len: p.data.length, w: ok ? im.naturalWidth : 0, h: ok ? im.naturalHeight : 0, corner, mid,
    stored: !!st && st.data === p.data && (st.fit || 0) === (p.fit || 0), shown: el.getAttribute('src') === p.data && !el.hidden, thumb: !!slotThumb(KEY), data: p.data}; }"""
# Two characters whose pictures are in the store as an older build left them, and a count of the large canvas encodes.
OLD_PICS = """async ([one, two]) => { portraitData = {data: one, name: 'old.jpg', type: 'image/jpeg'}; renderPortrait(); await persistPortrait(portraitData);
  document.getElementById('charname').value = 'First'; save(); flushSave();
  const d = collect(); delete d.portrait; d.charname = 'Second'; const k2 = BASE_KEY + '::' + newSlotId();
  csSet(k2, JSON.stringify(d)); await idbPortraitPut(k2, {data: two, name: 'two.png', type: 'image/png'}); storeThumb(k2, await makeThumb(two, THUMB_MAX));
  window.__enc = 0; const T = HTMLCanvasElement.prototype.toDataURL;
  HTMLCanvasElement.prototype.toDataURL = function () { if (Math.max(this.width, this.height) > 400) window.__enc++; return T.apply(this, arguments); };
  return k2; }"""


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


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
    p = OUT / f"savefile-prev-{PREV}.html"   # its own name: test_ux keeps another release
    if not p.exists():
        p.write_bytes(subprocess.run(["git", "show", f"{PREV}:index.html"], cwd=ROOT, capture_output=True, check=True).stdout)
    return p


def git_page(rev, name):
    """The index.html of the revision `rev`, as a file of the output folder."""
    p = OUT / name
    if not p.exists():
        p.write_bytes(subprocess.run(["git", "show", f"{rev}:index.html"], cwd=ROOT, capture_output=True, check=True).stdout)
    return p


def guard(path):
    """The exit code of tests/plain_block.sh for a page file: 0 plain, 1 a smaller form, 2 no data block."""
    return subprocess.run(["bash", str(ROOT / "tests" / "plain_block.sh"), str(path)], cwd=ROOT, capture_output=True, check=False).returncode


def hook_commit(block_text):
    """A commit in a new repository that holds the pre-commit hook, the guard and a small index.html with this data
    block: (exit code of the commit, number of commits after it). The repository is in the temporary folder of the
    system, outside this one."""
    work = Path(tempfile.mkdtemp(prefix="sheet-hook-"))
    try:
        (work / "tests").mkdir()
        (work / ".githooks").mkdir()
        shutil.copy(ROOT / "tests" / "plain_block.sh", work / "tests" / "plain_block.sh")
        shutil.copy(ROOT / ".githooks" / "pre-commit", work / ".githooks" / "pre-commit")
        write(work / "index.html", '<!doctype html><script id="source-data" type="application/json">' + block_text + "</script>\n")
        git = ["git", "-c", "core.hooksPath=.githooks", "-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", "init", "-q"], cwd=work, capture_output=True, check=True)
        subprocess.run([*git, "add", "-A"], cwd=work, capture_output=True, check=True)
        code = subprocess.run([*git, "commit", "-q", "-m", "a test commit"], cwd=work, capture_output=True, check=False).returncode
        n = subprocess.run(["git", "rev-list", "--all", "--count"], cwd=work, capture_output=True, text=True, check=False).stdout.strip()
        return code, int(n or 0)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def island(html, name):
    """(start, end) of the text in the script element with this id."""
    m = re.search(r'<script[^>]*id="' + name + r'"[^>]*>', html)
    assert m, f"no script element {name}"
    return m.end(), html.index("</script>", m.end())


def block(html, name):
    a, z = island(html, name)
    return json.loads(html[a:z])


async def fresh(pw, url, init=None, engine="chromium"):
    """A page of the file at `url` in a new browser with empty storage: (browser, page, page errors)."""
    b = await getattr(pw, engine).launch(headless=True, args=["--mute-audio"] if engine == "chromium" else [])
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
    new, old = edlib.read_block(html), block(old_html, "source-data")
    check("save: the file has no copy of the derived index", "sources" not in new, f"{len(json.dumps(new.get('sources'))) / 1e6:.1f} M characters")
    want = {k: v for k, v in old.items() if k != "sources"}
    check("save: the rest of the data block is what 2.198.1 wrote, in the same order", new == want and list(new) == list(want), [k for k in want if new.get(k) != want[k]][:8] + sorted(set(new) - set(want)))
    # 2.201.1 had 4: the read of the block, the JSON copy of the update merge (2) and the plain text. The pack writes the
    # data with a token at each long string and reads the packed text back for its check: 2 in place of the plain text.
    check("save: 5 passes through the data block (2.198.1: 8)", len(big) <= 5, (len(big), len(old_big)))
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


async def upload(page, name, mime, durl):
    """Give the portrait box a file. Returns (the file's bytes, what the sheet stored)."""
    raw = base64.b64decode(durl[durl.index(",") + 1:])
    await page.evaluate("async () => { portraitData = null; renderPortrait(); await clearStoredPortrait(KEY); }")
    await page.set_input_files("#portrait-input", {"name": name, "mimeType": mime, "buffer": raw})
    try:   # a build with no shrink never sets `fit`: the wait ends and the checks fail
        await page.wait_for_function("(s) => !!portraitData && portraitData.fit === 2048 && String(portraitData.name || '').indexOf(s + '.') === 0 && !!slotThumb(KEY)",
                                     arg=name.rsplit(".", 1)[0], timeout=8000, polling=50)
    except PwTimeout:
        await page.wait_for_timeout(300)
    return raw, await page.evaluate(PIC)


async def t_shrink(pw, build):
    for engine in ("chromium", "webkit"):   # WebKit has no WebP encoder, so it takes the JPEG and PNG path
        b, page, errs = await fresh(pw, build.as_uri(), engine=engine)
        await page.evaluate("dismissIntro()")
        photo = await page.evaluate(NOISE, [2400, 3200, "image/jpeg", False])
        raw, r = await upload(page, "big.jpg", "image/jpeg", photo)
        ok = r["fit"] == 2048 and (r["w"], r["h"]) == (1536, 2048) and r["len"] * 2 < len(photo) and r["stored"] and r["shown"] and r["thumb"]
        check(f"shrink: a 2400 by 3200 photo is stored at 1536 by 2048, less than half of the file ({engine})", ok, {**r, "data": None, "file": len(raw)})
        async with page.expect_download(timeout=20000) as di:
            await page.evaluate("document.getElementById('portrait-dl').click()")
        got = await (await di.value).path()
        check(f"shrink: Download image gives the stored picture ({engine})", read_bytes(got) == base64.b64decode(r["data"][r["data"].index(",") + 1:]), len(read_bytes(got)))

        small = await page.evaluate(NOISE, [240, 320, "image/png", False])
        raw, r = await upload(page, "small.png", "image/png", small)
        check(f"shrink: a small picture keeps its bytes ({engine})", r["data"] == small and r["fit"] == 2048, {**r, "data": None})
        raw, r = await upload(page, "moves.gif", "image/gif", "data:image/gif;base64," + MOVES)
        check(f"shrink: an animated GIF keeps its bytes ({engine})", base64.b64decode(r["data"][r["data"].index(",") + 1:]) == raw and r["fit"] == 2048, {**r, "data": None})
        cut = await page.evaluate(NOISE, [1600, 1600, "image/png", True])
        raw, r = await upload(page, "cut.png", "image/png", cut)
        check(f"shrink: a cut-out picture of 1600 px keeps its size and its clear corner ({engine})", r["fit"] == 2048 and (r["w"], r["h"]) == (1600, 1600) and r["corner"] == 0 and r["mid"] == 255 and r["len"] <= len(cut), {**r, "data": None})

        kept = await page.evaluate("async (d) => { const p = {data: d, name: 'old.png', type: 'image/png', fit: 1024}; return (await shrinkPortrait(p)) === p; }", cut)
        check(f"shrink: a picture that an earlier build fitted to 1024 px is not encoded again ({engine})", kept)

        wide = await page.evaluate(NOISE, [1600, 1200, "image/png", False])
        k2 = await page.evaluate(OLD_PICS, [photo, wide])
        saves, dest = [], OUT / f"shrink-{engine}.html"
        for _ in range(2):
            html = await save_to(page, dest)
            saves.append(await page.evaluate("window.__enc"))
        ps = [c.get("portrait") or {} for c in block(html, "embedded-roster")["chars"]]
        ok = len(ps) == 2 and all(p.get("fit") == 2048 and len(p.get("data") or "") * 2 < len(photo) for p in ps) and (block(html, "embedded-data").get("portrait") or {}).get("data") == ps[0].get("data")
        check(f"shrink: a Save stores the pictures of an older build at 2048 px, the open character and one more ({engine})", ok, [(p.get("fit"), len(p.get("data") or "")) for p in ps])
        check(f"shrink: the second Save does no picture work ({engine})", saves[0] >= 2 and saves[1] == saves[0], saves)
        st = await page.evaluate("""async (k2) => { const a = await idbPortraitGet(KEY), b = await idbPortraitGet(k2); return {open: portraitData.fit, a: !!a && a.fit === 2048 && a.data === portraitData.data, b: !!b && b.fit === 2048 && b.data.length}; }""", k2)
        check(f"shrink: the browser's store holds the smaller pictures after that Save ({engine})", st["open"] == 2048 and st["a"] and st["b"] == len(ps[1]["data"]), st)

        await page.evaluate("() => { companions.push(blankCompanion()); renderCompanions(); applyLayout(); }")
        async with page.expect_file_chooser(timeout=10000) as fc:
            await page.evaluate("compPortraitUpload(companions.length - 1)")
        await (await fc.value).set_files({"name": "pet.jpg", "mimeType": "image/jpeg", "buffer": base64.b64decode(photo[photo.index(",") + 1:])})
        await page.wait_for_function("!!companions[companions.length - 1].portrait", timeout=20000, polling=50)
        pet = await page.evaluate("""async () => { const d = companions[companions.length - 1].portrait, im = new Image(); await new Promise(r => { im.onload = r; im.onerror = r; im.src = d; }); return [im.naturalWidth, im.naturalHeight, d.length]; }""")
        check(f"shrink: a companion's picture is stored at 1536 by 2048 ({engine})", pet[:2] == [1536, 2048] and pet[2] * 2 < len(photo), pet)
        await b.close()

        b2, p2, errs2 = await fresh(pw, dest.as_uri(), engine=engine)
        r = await p2.evaluate(PIC)
        check(f"shrink: the saved file opens with the smaller picture ({engine})", r["fit"] == 2048 and r["data"] == ps[0]["data"] and r["shown"] and (r["w"], r["h"]) == (1536, 2048), {**r, "data": None})
        check(f"shrink: no page error ({engine})", not errs and not errs2, (errs + errs2)[:2])
        await b2.close()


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
    form, units = edlib.block_form(read(dest)), inner_units(read(dest))
    b, page, errs = await fresh(pw, dest.as_uri(), COUNT + GZ_COUNT)
    first, state = await page.evaluate(LOADS), await page.evaluate(STATE)
    gz = [await page.evaluate(GZ_READS, units)]
    await page.reload()
    await ready(page)
    again = await page.evaluate(LOADS)
    gz.append(await page.evaluate(GZ_READS, units))
    check("load: the first open of a saved file parses the data block one time and the roster one time", (first["data"], first["roster"]) == (1, 1), first)
    check("load: each later open does the same", (again["data"], again["roster"]) == (1, 1), again)
    await b.close()
    others = {}
    for engine in ("webkit", "firefox"):
        b, page, errs2 = await fresh(pw, dest.as_uri(), COUNT + GZ_COUNT, engine=engine)
        others[engine] = [await page.evaluate(STATE) == state, await page.evaluate(GZ_READS, units), errs2[:1]]
        await b.close()
    check("load: the saved file holds form G, and each open reads its gzip one time with the reader of the browser, parses the text in it one time and makes no call of fflate (two opens in Chromium, one in WebKit and one in Firefox)",
          form == "G" and gz == [{"ds": 1, "gun": 0, "inner": 1}] * 2 and all(v == [True, {"ds": 1, "gun": 0, "inner": 1}, []] for v in others.values()), (form, gz, others))
    check("load: no page error", not errs, errs[:2])
    # the same file where the browser has no gzip reader, and where that reader fails: fflate reads the gzip, one time
    got = {}
    for name, init in {"no DecompressionStream": OLD_BROWSER, **READ_FAULTS}.items():
        b, page, errs = await fresh(pw, dest.as_uri(), COUNT + GZ_COUNT + init)
        got[name] = [await page.evaluate(STATE) == state, await page.evaluate(GZ_READS, units), errs[:1]]
        await b.close()
    want = {"no DecompressionStream": [True, {"ds": 0, "gun": 1, "inner": 1}, []], **{k: [True, {"ds": 1, "gun": 1, "inner": 1}, []] for k in READ_FAULTS}}
    check("load: with no DecompressionStream (Safari before 16.4, Firefox before 113), and with one that gives no result, a text that is not JSON or an error, the file opens with the same data through one call of fflate",
          form == "G" and got == want, (form, got))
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
        d = edlib.read_block(html)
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
        print(f"     copy: a Save from this build is {s['html'] / 1e6:.1f} MB for {s['chars']} characters, and {(s['html'] - s['source'] + s['plain']) / 1e6:.1f} MB with the plain block: "
              f"source data {s['source'] / 1e6:.1f} MB in form {s['form']} ({s['plain'] / 1e6:.1f} MB plain, index {s['sources'] / 1e6:.1f}), "
              f"roster {s['roster'] / 1e6:.1f} MB (portraits {s['portraits'] / 1e6:.1f}), copies of the open portrait: {s['copies']}")
        check("copy: the Save from the updated copy has no index and 2 copies of the open portrait at most", s["sources"] <= 4 and s["copies"] <= 2, (s["sources"], s["copies"]))
        check("copy: that Save holds the data block in form G", s["form"] == "G", s["form"])
        check("copy: no page error", not page.errs, page.errs[:2])   # pyright: ignore[reportAttributeAccessIssue] - tf.boot puts the list on the page
        await b.close()
    finally:
        shutil.rmtree(work, ignore_errors=True)   # the copies hold a player's characters


PACK_PREV = "7a7ee1f"   # 2.201.0, the last release that reads the plain form only
OLD_COPY = "8a64ff5"    # 2.199.1, an older copy that a player can hold

# What the reader of the page gives for the block of its own file, as the SHA-256 of its JSON text.
BLOCK_SHA = """async () => { const t = JSON.stringify(readBlock(document.getElementById('source-data'))), h = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(t));
  return [...new Uint8Array(h)].map(b => b.toString(16).padStart(2, '0')).join(''); }"""
# The same text as its length and two sums. This form needs no crypto.subtle, which only a secure context has.
BLOCK_SUM = """() => { const t = JSON.stringify(readBlock(document.getElementById('source-data'))); let a = 5381, b = 52711;
  for (let i = 0; i < t.length; i++) { const c = t.charCodeAt(i); a = (Math.imul(a, 33) ^ c) >>> 0; b = (Math.imul(b, 31) + c) >>> 0; }
  return [t.length, a, b]; }"""
# The readers of the open file's own block, each one made to read again.
READERS = """() => { const n = o => Object.keys(o || {}).length, out = {};
  _awBakedText = null; out.aw = n(awBakedText());
  _bakedTextMaps = null; out.cond = n(bakedTextMap('conditionText')); out.tce = n(bakedTextMap('tceText'));
  try { localStorage.removeItem(SOURCES_KEY); localStorage.removeItem(SOURCES_RAW_KEY); } catch (e) {}
  DATA = {}; reloadSourcesFromStorage(); out.reload = [(DATA.spells || []).length, ((DATA._meta || {}).books || []).length];
  DATA = {}; clearLoadedBooks(); out.clear = [(DATA.spells || []).length, ((DATA._meta || {}).books || []).length];
  return out; }"""
SAFE_STATE = "(() => { try { return {spells: (DATA && Array.isArray(DATA.spells)) ? DATA.spells.length : 0, books: ((DATA && DATA._meta && DATA._meta.books) || []).length}; } catch (e) { return {spells: 0, books: 0, err: String(e)}; } })()"
ODD = {"a": "\x01x", "b": "\x01\x01y", "c": ["\x010", "\x01" + "z" * 50, "\x01" + "z" * 50], "d": "q" * 60, "e": "q" * 60, "f": {"\x01key": 1}, "g": None, "h": [1, 2.5, True, {"i": "q" * 60}]}


def form_files(html, tag, change=None):
    """Three copies of the page text `html`, with its data block in the plain form, in form S and in form G. The
    reference writer of tests/edlib.py makes the two smaller forms, so the page's reader has an outside writer."""
    data = edlib.read_block(html)
    if change:
        change(data)
    plain = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    out = {}
    for name, text in (("plain", plain), ("S", edlib.pack_block(data)), ("G", edlib.pack_block(data, gz=True))):
        p = OUT / f"pack-{tag}-{name}.html"
        write(p, edlib.with_block(html, text))
        out[name] = p
    return out, plain


async def site(ctx, body):
    """The two addresses of the published sheet answer with `body` and a build number that is higher than any copy's."""
    async def serve(route):
        u = route.request.url
        if "version.json" in u:
            await route.fulfill(status=200, content_type="application/json", headers={"access-control-allow-origin": "*"}, body=json.dumps({"version": "v9999 (2026-12-14)", "semver": "9.9.9", "size": len(body)}))
        elif u.split("?")[0].endswith("index.html"):
            await route.fulfill(status=200, content_type="text/html; charset=utf-8", headers={"access-control-allow-origin": "*"}, body=body)
        else:
            await route.abort()
    await ctx.route("https://baestheorem.github.io/**", serve)
    await ctx.route("https://raw.githubusercontent.com/**", serve)


async def t_pack(pw, build):
    html = read(build)
    shipped = block(html, "source-data")
    check("pack: the data block of the build is plain, the form that an older copy reads when it updates", isinstance(shipped, dict) and not ({"$t", "$z", "$d"} & set(shipped)) and isinstance(shipped.get("spells"), list), sorted(shipped)[:6])
    files, plain = form_files(html, "a")
    sha = hashlib.sha256(plain.encode("utf-8")).hexdigest()
    sizes = {k: p.stat().st_size for k, p in files.items()}
    print(f"     pack: the block is {len(plain.encode()) / 1e6:.2f} MB plain, and the files are {sizes['plain'] / 1e6:.1f} MB (plain), {sizes['S'] / 1e6:.1f} MB (form S) and {sizes['G'] / 1e6:.1f} MB (form G)")
    for name in ("S", "G"):
        got = edlib.read_block(read(files[name]))
        check(f"pack: the Python reader gives the block back from form {name}, character for character", json.dumps(got, ensure_ascii=False, separators=(",", ":")) == plain)
    codes = {name: guard(p) for name, p in files.items()}
    check("pack: the guard script passes the build and its plain copy, and refuses the copy in form S and the copy in form G", guard(build) == 0 and codes == {"plain": 0, "S": 1, "G": 1} and guard(ROOT / "VERSION") == 2, codes)
    hook = {name: hook_commit(text) for name, text in (("plain", '{"spells":[]}'), ("S", '{"$t":[],"$d":{"spells":[]}}'), ("G", '{"$z":"H4sIAAAA"}'))}
    check("pack: the pre-commit hook makes the commit of a plain block and refuses the commit of form S and of form G", hook["plain"] == (0, 1) and hook["S"][0] != 0 and hook["S"][1] == 0 and hook["G"][0] != 0 and hook["G"][1] == 0, hook)
    check("pack: a string that starts with U+0001 comes back unchanged (the Python reader, both forms)",
          edlib.unpack_block(json.loads(edlib.pack_block(ODD))) == ODD and edlib.unpack_block(json.loads(edlib.pack_block(ODD, gz=True))) == ODD and "\x01" not in edlib.pack_block(ODD))

    states, saves, ref = {}, {}, []
    for name in ("plain", "S", "G"):
        b, page, errs = await fresh(pw, files[name].as_uri())
        page.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
        states[name] = await page.evaluate(STATE)
        got = await page.evaluate(BLOCK_SHA)
        check(f"pack: the page reads its own block from the {name} form, character for character", got == sha, got)
        if name == "plain":
            ref = [await page.evaluate(BLOCK_SUM), states[name]]
            odd = await page.evaluate("([s, g]) => [unpackBlock(JSON.parse(s)), unpackBlock(JSON.parse(g)), unpackBlock(null), unpackBlock({a: 1})]", [edlib.pack_block(ODD), edlib.pack_block(ODD, gz=True)])
            check("pack: a string that starts with U+0001 comes back unchanged (the page's reader, both forms), and a plain value passes through", odd == [ODD, ODD, None, {"a": 1}], odd)
        saves[name] = edlib.read_block(await save_to(page, OUT / f"pack-saved-{name}.html"))
        r = await page.evaluate(READERS)
        want = {"aw": len(shipped["awText"]), "cond": len(shipped["conditionText"]), "tce": len(shipped["tceText"]), "reload": [len(shipped["spells"]), len(shipped["_meta"]["books"])], "clear": [len(shipped["spells"]), len(shipped["_meta"]["books"])]}
        check(f"pack: from the {name} form, the Ancestral Weapons text, the condition text, a reload of the sources and a clear of the loaded books each read the block", r == want and want["aw"] >= 150 and want["cond"] >= 15, (r, want))
        check(f"pack: the {name} form: no page error", not errs, errs[:2])
        await b.close()
    seen = {}
    for engine in ("webkit", "firefox"):
        for name in ("S", "G"):
            b, page, errs = await fresh(pw, files[name].as_uri(), engine=engine)
            seen[f"{engine} {name}"] = [await page.evaluate(BLOCK_SUM), await page.evaluate(STATE), errs[:1]]
            await b.close()
    units = len(plain.encode("utf-16-le")) // 2
    check("pack: WebKit and Firefox read form S and form G to the text that Chromium reads from the plain form (its length and two sums), with the same books and no page error",
          ref[0][0] == units and all(v == [*ref, []] for v in seen.values()), (units, ref, seen))
    check("pack: the S file and the G file open with the same books, spells and homebrew as the plain file", states["S"] == states["plain"] == states["G"] and states["plain"]["spells"] > 400 and states["plain"]["brew"] >= 1, states)
    check("pack: a Save of the S file and of the G file holds the same data block as a Save of the plain file", saves["S"] == saves["plain"] == saves["G"] and len(saves["plain"]["spells"]) == len(shipped["spells"]), {k: len(v.get("spells") or []) for k, v in saves.items()})

    # the three readers of the published file: a missing book, the Ancestral Weapons text, the update
    def starve(d):
        d["awText"] = {}
    thin, _ = form_files(html, "thin", starve)
    body = read_bytes(build)
    b = await pw.chromium.launch(headless=True, args=["--mute-audio"])
    ctx = await b.new_context(viewport={"width": 1300, "height": 900}, accept_downloads=True)
    await site(ctx, body)
    page = await ctx.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)[:300]))
    await page.goto(thin["G"].as_uri(), wait_until="load", timeout=180000)
    await ready(page)
    try:
        await page.wait_for_function("Object.keys(DATA.awText || {}).length >= 150", timeout=90000, polling=250)
    except PwTimeout:
        pass
    aw = await page.evaluate("({n: Object.keys(DATA.awText || {}).length, one: awText(AW_UPGRADES[0].n).length})")
    check("pack: a G file with no Ancestral Weapons text gets the text of the published file at open", aw["n"] >= 150 and aw["one"] > 20, aw)
    full = len(shipped["spells"])
    got = await page.evaluate("async () => { DATA.spells = DATA.spells.slice(0, 60); _spellIndex = null; await loadMissingBook(); return DATA.spells.length; }")
    check(f"pack: \"Load the missing book\" in that file brings the {full} spells of the published file back", got == full, got)
    check("pack: the two repairs give no page error", not errs, errs[:2])
    await ctx.close()
    for name in ("S", "G"):
        dest = OUT / f"pack-updated-{name}.html"
        await TF.press_update(b, files[name], dest, build=body)
        ctx = await b.new_context(viewport={"width": 1300, "height": 900})
        page = await ctx.new_page()
        await page.goto(dest.as_uri(), wait_until="load", timeout=180000)
        await ready(page)
        after = await page.evaluate(STATE)
        check(f"pack: a copy with form {name} updates from a newer build, and the new file opens with each book", after == states["plain"], (after, states["plain"]))
        await ctx.close()
    # an older copy has no reader of the smaller forms: its own merge code reads the block of this build
    dest = OUT / "pack-updated-old.html"
    await TF.press_update(b, git_page(OLD_COPY, "pack-old-copy.html"), dest, build=body)
    made_by = read(dest)
    ctx = await b.new_context(viewport={"width": 1300, "height": 900})
    page = await ctx.new_page()
    await page.goto(dest.as_uri(), wait_until="load", timeout=180000)
    await ready(page)
    after = await page.evaluate(STATE)
    same = await page.evaluate("APP_SEMVER") == re.search(r'const APP_SEMVER = "([^"]*)"', html).group(1)   # pyright: ignore[reportOptionalMemberAccess] - each build has the constant
    check("pack: a 2.199.1 copy updates from this build with its own code: the new file is this build, it holds the plain block, and it opens with each book and spell",
          same and edlib.block_form(made_by) == "plain" and after["books"] == len(shipped["_meta"]["books"]) and after["spells"] == len(shipped["spells"]), (same, edlib.block_form(made_by), after))
    await ctx.close()
    await b.close()

    # control: the release before has no reader, so it opens a smaller form with no books
    old_files, _ = form_files(read(git_page(PACK_PREV, "pack-prev.html")), "prev")
    b = await pw.chromium.launch(headless=True, args=["--mute-audio"])
    seen = {}
    for name in ("plain", "S"):
        ctx = await b.new_context(viewport={"width": 1300, "height": 900})
        page = await ctx.new_page()
        await page.goto(old_files[name].as_uri(), wait_until="load", timeout=180000)
        try:
            await page.wait_for_function(READY, timeout=45000, polling=200)
        except PwTimeout:
            pass
        seen[name] = await page.evaluate(SAFE_STATE)
        await ctx.close()
    await b.close()
    check("pack: control: 2.201.0 opens its plain file with each book, and the same file in form S with no spell", seen["plain"]["spells"] > 400 and seen["S"]["spells"] == 0, seen)


WRITE_PREV = "93e02a8"   # 2.202.0, the last release whose writers write form S
READER_REV = "8082161"   # 2.201.1, the first release with the reader: the site can go back to it and no further
LIVE_FORM = """(() => { const t = document.getElementById('source-data').textContent; return t.startsWith('{"$z":') ? 'G' : t.startsWith('{"$t":') ? 'S' : 'plain'; })()"""
# The page's writer with each part right. Then with a gzip that stops, that gives wrong bytes or that ends early, and with
# a read of the gzip that gives a wrong text or that stops: the file gets form S. Then with a reader of form S or a pack
# that fails: the plain text. Last, with a change of the data while the gzip runs: the file holds the data from before.
# The wrong gzip keeps its last 8 bytes, which hold the length of the data. The gzip that ends early has a wrong length
# there, and the writer must refuse it before a read: fflate makes its buffer of that length.
FAULTS = """async () => { if (typeof gzipBytes !== 'function') return null;
  const form = t => t.startsWith('{"$z":') ? 'G' : t.startsWith('{"$t":') ? 'S' : 'plain', u = unpackBlock, p = packBlock, g = gzipBytes, x = gunzipText, d = readBlock(document.getElementById('source-data')), out = {};
  out.right = form(await blockText(d));
  window.gzipBytes = async () => { throw new Error('a test error'); }; out.gzipStops = form(await blockText(d));
  window.gzipBytes = async v => { const z = (await g(v)).slice(); for (let i = 2000; i < z.length - 2000; i += 97) z[i] ^= 85; return z; }; out.gzipWrong = form(await blockText(d));
  let reads = 0; window.gunzipText = b => { reads++; return x(b); };
  window.gzipBytes = async v => (await g(v)).slice(0, 4000); out.gzipShort = form(await blockText(d)) + ', ' + reads + ' reads of it';
  window.gzipBytes = g; window.gunzipText = x;
  window.gunzipText = b => x(b).replace('a', 'b'); out.gunzipWrong = form(await blockText(d));
  window.gunzipText = () => { throw new Error('a test error'); }; out.gunzipStops = form(await blockText(d));
  window.gunzipText = x;
  window.unpackBlock = o => { const v = u(o); if (v && Array.isArray(v.spells)) v.spells = v.spells.slice(1); return v; }; out.wrong = form(await blockText(d));
  window.unpackBlock = () => { throw new Error('a test error'); }; out.stops = form(await blockText(d));
  window.unpackBlock = u; window.packBlock = () => { throw new Error('a test error'); }; out.pack = form(await blockText(d));
  window.packBlock = p; out.after = form(await blockText(d));
  const before = JSON.stringify(d), n = d.spells.length;
  window.gzipBytes = async v => { const z = await g(v); d.spells.pop(); d.zzLate = 'late '.repeat(20); return z; };
  const t = await blockText(d); window.gzipBytes = g;
  out.late = form(t) + (d.spells.length === n - 1 && JSON.stringify(unpackBlock(JSON.parse(t))) === before ? ', the data from before' : ', NOT the data from before');
  return out; }"""
FAULTS_WANT = {"right": "G", "gzipStops": "S", "gzipWrong": "S", "gzipShort": "S, 0 reads of it", "gunzipWrong": "S", "gunzipStops": "S", "wrong": "plain", "stops": "plain", "pack": "plain", "after": "G", "late": "G, the data from before"}
# The writer with odd data. `hard` has half of a surrogate pair and a NUL character, each in a string that goes into the table.
ODD_WRITE = """async (odd) => { if (typeof gzipBlock !== 'function') return null; const t = await blockText(odd), s = packBlock(odd), one = String.fromCharCode(1);
  const half = 'x'.repeat(40) + String.fromCharCode(0xD83D), nul = 'a' + String.fromCharCode(0) + 'b'.repeat(40), hard = {a: half, b: half, c: [nul, nul], d: 'plain text '.repeat(400)};
  const viaG = unpackBlock(JSON.parse(await gzipBlock(packBlock(hard)))), tHard = await blockText(hard);
  return {small: t.startsWith('{"$'), raw: s.indexOf(one) >= 0, back: unpackBlock(JSON.parse(t)), gzip: unpackBlock(JSON.parse(await gzipBlock(s))), none: await blockText({a: 1, b: ['x', 'y']}), nul: await blockText(null),
    hard: sameJson(hard, viaG) && viaG.a === half && viaG.c[1] === nul && sameJson(hard, unpackBlock(JSON.parse(tHard))), hardForm: tHard.slice(0, 5)}; }"""
# A count of the calls of fflate's gzip in this page.
COUNT_FFLATE = "() => { window.__fg = 0; const g = fflate.gzipSync; fflate.gzipSync = function () { window.__fg++; return g.apply(this, arguments); }; }"
# A count of the reads of a gzip in one load: by the gzip reader of the browser (window.__ds) and by fflate (window.__gun).
# The sheet's own script makes window.fflate, so the count of fflate goes in when that script sets it.
GZ_COUNT = """(() => { window.__ds = 0; window.__gun = 0; const D = window.DecompressionStream;
  if (typeof D === 'function') window.DecompressionStream = function (f) { window.__ds++; return new D(f); };
  Object.defineProperty(window, 'fflate', {configurable: true, get() { return undefined; }, set(v) {
    const g = v.gunzipSync; v.gunzipSync = function () { window.__gun++; return g.apply(this, arguments); };
    Object.defineProperty(window, 'fflate', {configurable: true, writable: true, enumerable: true, value: v}); }});
})();"""
GZ_READS = "(n) => ({ds: window.__ds, gun: window.__gun, inner: window.__parse.filter(x => x === n).length})"
# Stream classes that the page must work with. Each init script changes a class before the sheet's script runs.
OLD_BROWSER = "(() => { for (const k of ['CompressionStream', 'DecompressionStream']) { try { delete window[k]; } catch (e) {} window[k] = undefined; } })();"   # Safari before 16.4, Firefox before 113
NO_END = "new TransformStream({transform() {}, flush() { return new Promise(() => {}); }})"   # takes each chunk and gives no result
HUNG_CS = "window.CompressionStream = function () { return " + NO_END + "; };"
READ_FAULTS = {
    "no result": "window.DecompressionStream = function () { window.__ds++; return " + NO_END + "; };",
    "a text that is not JSON": """window.DecompressionStream = function () { window.__ds++; let sent = false; return new TransformStream({transform(c, ctl) { if (!sent) { sent = true; ctl.enqueue(new TextEncoder().encode('{"$t":["a')); } }}); };""",
    "an error": "window.DecompressionStream = function () { window.__ds++; return new TransformStream({transform() { throw new Error('a test error'); }}); };",
}


# A text that ends a script element early when a file holds it as it is, in a character and in a homebrew source.
TAG_TEXT = 'a note </script><b id="leak">x</b> <!-- <script> end'
TAG_SET = """(t) => { document.getElementById('charname').value = 'Tag Person'; const e = document.getElementById('backstory'); e.value = t; e.dispatchEvent(new Event('input', {bubbles: true}));
  const hb = (DATA && DATA.homebrew) || homebrewSources; if (hb && hb[0]) hb[0].zzNote = t;
  save(); flushSave(); return !!(hb && hb[0]); }"""
TAG_SEEN = """() => { let roster = null, note = null; try { roster = JSON.parse(document.getElementById('embedded-roster').textContent).chars.length; } catch (e) { roster = String(e).slice(0, 60); }
  try { const d = readBlock(document.getElementById('source-data')); note = ((d && d.homebrew) || [{}])[0].zzNote || null; } catch (e) { note = String(e).slice(0, 60); }
  let spells = 0; try { spells = DATA.spells.length; } catch (e) {}
  return {name: document.getElementById('charname').value, text: document.getElementById('backstory').value, roster, note, leak: !!document.getElementById('leak'), spells}; }"""


def block_text(html):
    a, z = island(html, "source-data")
    return html[a:z]


def dump(v):
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))


def inner_units(html):
    """The length, in UTF-16 units, of the text that the gzip of a block in form G holds. 0 for another form."""
    held = json.loads(block_text(html))
    if not isinstance(held, dict) or not isinstance(held.get("$z"), str):
        return 0
    return len(gzip.decompress(base64.b64decode(held["$z"])).decode("utf-8").encode("utf-16-le")) // 2


async def download_of(page, js, dest):
    """Run `js` in the page and keep the file that it downloads. Returns its text."""
    async with page.expect_download(timeout=180000) as di:
        await page.evaluate(js)
    await (await di.value).save_as(str(dest))
    return read(dest)


async def opened(pw, path, init=None):
    """What a file shows when it opens in a new browser: (STATE, page errors)."""
    b, page, errs = await fresh(pw, path.as_uri(), init)
    state = await page.evaluate(STATE)
    await b.close()
    return state, errs


async def tag_seen(pw, path):
    """What the file with the end tag text shows when it opens: (TAG_SEEN, page errors). The file that 2.201.1 wrote
    does not end its load, and it gives a text in place of TAG_SEEN."""
    b = await pw.chromium.launch(headless=True, args=["--mute-audio"])
    page = await (await b.new_context(viewport={"width": 1300, "height": 900})).new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)[:300]))
    await page.goto(path.as_uri(), wait_until="load", timeout=180000)
    try:
        await page.wait_for_function(READY, timeout=90000, polling=200)
        await page.wait_for_timeout(1500)
        seen = await page.evaluate(TAG_SEEN)
    except PwTimeout:
        seen = "the load of the file did not end in 90 s"
    await b.close()
    return seen, errs


async def with_writer(page, name, js, dest):
    """One Save with the page function `name` replaced by the JS function `js`. Returns the text of the file. A build
    that does not have the function saves as it is."""
    await page.evaluate("([n, f]) => { if (typeof window[n] === 'function') { window.__held = window[n]; window[n] = (0, eval)('(' + f + ')'); } }", [name, js])
    html = await save_to(page, dest)
    await page.evaluate("(n) => { if (window.__held) { window[n] = window.__held; window.__held = null; } }", name)
    return html


async def t_write(pw, build):
    b, page, errs = await fresh(pw, build.as_uri())
    page.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
    state = await page.evaluate(STATE)
    await page.evaluate(COUNT_FFLATE)
    saved = await save_to(page, OUT / "write-saved.html")
    form = edlib.block_form(saved)
    live = [await page.evaluate(LIVE_FORM)]
    by_browser = await page.evaluate("window.__fg") == 0 and await page.evaluate("typeof CompressionStream") == "function"
    check("write: a Save holds the data block in form G, and the gzip is the one of the browser", form == "G" and by_browser, (form, by_browser))
    ref = await with_writer(page, "blockText", "d => JSON.stringify(d)", OUT / "write-plain.html")   # the same Save with the plain writer
    size = {"G": len(saved.encode("utf-8")), "plain": len(ref.encode("utf-8")), "block G": len(block_text(saved).encode("utf-8")), "block plain": len(block_text(ref).encode("utf-8"))}
    print(f"     write: the Save of a blank sheet is {size['G'] / 1e6:.1f} MB with form G and {size['plain'] / 1e6:.1f} MB with the plain block (the block: {size['block G'] / 1e6:.2f} MB and {size['block plain'] / 1e6:.2f} MB)")
    check("write: the file with form G is at least 10 MB smaller than the same Save with the plain block", size["plain"] - size["G"] >= 10_000_000, size)
    want, got = json.loads(block_text(ref)), edlib.read_block(saved)
    check("write: the Python reader gives, from the G file, the block of the plain Save: each value, and each key in its place", form == "G" and dump(got) == dump(want) and len(want["spells"]) > 400, [k for k in want if got.get(k) != want[k]][:8])

    # Before the blank sheet download: that download writes the live block again, and a Save after it holds another block
    # (no carrier of the race lists, 174 KB less).
    bad = await with_writer(page, "packBlock", "d => { const o = JSON.parse(window.__held(d)); o.$t.reverse(); return JSON.stringify(o); }", OUT / "write-bad.html")
    check("write: a Save with a pack that puts each string at a wrong place holds the plain block, equal to the block of the plain Save", form == "G" and edlib.block_form(bad) == "plain" and block_text(bad) == block_text(ref), (edlib.block_form(bad), len(block_text(bad)), len(block_text(ref))))
    nogz = await with_writer(page, "gzipBytes", "async () => { throw new Error('a test error'); }", OUT / "write-nogz.html")
    check("write: a Save with a gzip that stops holds form S, and the Python reader gets the same block from it", form == "G" and edlib.block_form(nogz) == "S" and dump(edlib.read_block(nogz)) == dump(want), edlib.block_form(nogz))

    blank = await download_of(page, "shareBlankSheet()", OUT / "write-blank.html")
    live.append(await page.evaluate(LIVE_FORM))
    one = await download_of(page, "exportSlot({slot: SLOT, key: ''})", OUT / "write-one.html")
    live.append(await page.evaluate(LIVE_FORM))
    forms = [edlib.block_form(blank), edlib.block_form(one)]
    check("write: the blank sheet download and the export of one character hold form G, and the live document keeps the plain block after each of the three writes", forms == ["G", "G"] and live == ["plain"] * 3, (forms, live))

    f = await page.evaluate(FAULTS)
    check("write: the writer gives form G with each part right. It gives form S with a gzip that stops, that gives wrong bytes or that ends early, and with a read of the gzip that gives a wrong text or that stops. "
          "It gives the plain text with a reader that gives a wrong block, a reader that stops or a pack that stops. A change of the data while the gzip runs does not go into the text", f == FAULTS_WANT, f)
    odd = await page.evaluate(ODD_WRITE, ODD)
    check("write: the page's writer keeps a string that starts with U+0001, half of a surrogate pair and a NUL character, through the gzip too, and writes no control character, and it gives the plain text when no long string occurs two times",
          odd == {"small": True, "raw": False, "back": ODD, "gzip": ODD, "none": '{"a":1,"b":["x","y"]}', "nul": "null", "hard": True, "hardForm": '{"$z"'}, odd)
    has_brew = await page.evaluate(TAG_SET, TAG_TEXT)
    await save_to(page, OUT / "write-tag.html")
    check("write: no page error in the page that wrote the files", not errs, errs[:2])
    await b.close()
    seen, errs = await tag_seen(pw, OUT / "write-tag.html")
    check("write: a character text and a homebrew text with a script end tag: the saved file opens with the character, both texts and each spell, and no part of the text is an element of the page",
          has_brew and seen == {"name": "Tag Person", "text": TAG_TEXT, "roster": 1, "note": TAG_TEXT, "leak": False, "spells": len(want["spells"])} and not errs, (seen, errs[:1]))

    b, page, errs = await fresh(pw, (OUT / "write-saved.html").as_uri(), COUNT)
    page.on("dialog", lambda d: asyncio.ensure_future(d.accept()))   # "clear the loaded books" asks first
    after = await page.evaluate(STATE)
    reads = await page.evaluate("(n) => window.__parse.filter(x => x === n).length", inner_units(saved))
    sha = await page.evaluate(BLOCK_SHA)
    r = await page.evaluate(READERS)
    await b.close()
    readers = {"aw": len(want["awText"]), "cond": len(want["conditionText"]), "tce": len(want["tceText"]), "reload": [len(want["spells"]), len(want["_meta"]["books"])], "clear": [len(want["spells"]), len(want["_meta"]["books"])]}
    check("write: the G file opens with each book, spell and homebrew source, its load reads the text in the gzip one time, the page reads its block to the text of the plain Save, and each reader of the open file reads it",
          form == "G" and after == state and reads == 1 and sha == hashlib.sha256(block_text(ref).encode("utf-8")).hexdigest() and r == readers and not errs, (after, state, reads, r, errs[:1]))
    for name, text in (("blank", blank), ("one", one)):
        got_state, errs = await opened(pw, OUT / f"write-{name}.html")
        same = all(got_state[k] == state[k] for k in ("books", "spells", "brew"))
        check(f"write: the {'blank sheet' if name == 'blank' else 'file of one character'} opens with each book, spell and homebrew source", edlib.block_form(text) == "G" and same and not errs, (got_state, state, errs[:1]))

    # Quick Print Blank Sheet, Universal: the page loads its own file again in a hidden frame. That copy does not wait
    # for the storage, so the wait for the gzip is the first wait of its init.
    b = await pw.chromium.launch(headless=True, args=["--mute-audio"])
    ctx = await b.new_context(viewport={"width": 1300, "height": 900})
    await ctx.add_init_script(BP.STUB)
    page, errs, prints = await BP.open_sheet(ctx, (OUT / "write-saved.html").as_uri())
    await BP.choose(page, "ucs")
    for _ in range(240):
        if any(p["blank"] for p in prints):
            break
        await page.wait_for_timeout(500)
    await page.wait_for_timeout(1500)
    frame_gone = not await page.evaluate("!!document.getElementById('blank-frame')")
    await b.close()
    fp = [p for p in prints if p["blank"]]
    check("write: from the G file, Quick Print Blank Sheet prints one blank Universal sheet from its hidden frame and removes the frame",
          form == "G" and len(fp) == 1 and fp[0]["theme"] == "ucs" and fp[0]["name"] == "" and len(prints) == 1 and frame_gone and not errs, (prints, frame_gone, errs[:1]))

    # an older browser (no CompressionStream, no DecompressionStream): fflate does the gzip and the read
    b, page, errs = await fresh(pw, build.as_uri(), OLD_BROWSER)
    await page.evaluate(COUNT_FFLATE)
    old = [await save_to(page, OUT / "write-oldbrowser.html"), await save_to(page, OUT / "write-oldbrowser-2.html")]
    calls, has = await page.evaluate("window.__fg"), await page.evaluate("typeof CompressionStream")
    await b.close()
    got_state, errs2 = await opened(pw, OUT / "write-oldbrowser.html")
    old_state, errs3 = await opened(pw, OUT / "write-oldbrowser.html", OLD_BROWSER)
    check("write: a browser with no CompressionStream writes form G through fflate, two Saves of the same data hold the same block, the Python reader gets the block of the plain Save, and the file opens in a new browser and in the old one",
          form == "G" and has == "undefined" and calls == 2 and edlib.block_form(old[0]) == "G" and block_text(old[0]) == block_text(old[1]) and dump(edlib.read_block(old[0])) == dump(want)
          and all(s[k] == state[k] for s in (got_state, old_state) for k in ("books", "spells", "brew")) and not errs and not errs2 and not errs3, (has, calls, edlib.block_form(old[0]), got_state, old_state, (errs + errs2 + errs3)[:1]))

    # a CompressionStream that gives no result: after the limit of 8 seconds fflate does the gzip
    b, page, errs = await fresh(pw, build.as_uri(), HUNG_CS)
    await page.evaluate(COUNT_FFLATE)
    t0 = time.monotonic()
    slow = await save_to(page, OUT / "write-hung.html")
    took, calls = time.monotonic() - t0, await page.evaluate("window.__fg")
    await b.close()
    check("write: with a CompressionStream that gives no result, the Save ends after the limit of 8 seconds with form G from fflate, and the Python reader gets the block of the plain Save",
          form == "G" and calls == 1 and 8 <= took < 60 and edlib.block_form(slow) == "G" and dump(edlib.read_block(slow)) == dump(want) and not errs, (calls, round(took, 1), edlib.block_form(slow), errs[:1]))

    # a Save that WebKit and Firefox made, with the gzip of each browser, opens in Chromium
    made = {}
    for engine in ("webkit", "firefox"):
        b, page, errs = await fresh(pw, build.as_uri(), engine=engine)
        stream = await page.evaluate("typeof CompressionStream")
        html = await save_to(page, OUT / f"write-{engine}.html")
        await b.close()
        got_state, errs2 = await opened(pw, OUT / f"write-{engine}.html")
        made[engine] = [stream, edlib.block_form(html), dump(edlib.read_block(html)) == dump(want), all(got_state[k] == state[k] for k in ("books", "spells", "brew")), (errs + errs2)[:1]]
    check("write: a Save from WebKit and one from Firefox hold form G from the gzip of that browser, the Python reader gets the block that Chromium writes, and each file opens in Chromium",
          all(v == ["function", "G", True, True, []] for v in made.values()), made)

    # "Import files…" takes the data block of another sheet as a JSON file. The two smaller forms come from the outside writer.
    b, page, errs = await fresh(pw, build.as_uri())
    page.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
    took_in = {}
    for name, text in (("S", edlib.pack_block(want)), ("G", edlib.pack_block(want, gz=True))):
        write(OUT / f"write-block-{name}.json", text)
        await page.set_input_files("#file-input", str(OUT / f"write-block-{name}.json"))
        try:
            await page.wait_for_function(f"DATA._meta.books.indexOf('write-block-{name}') >= 0", timeout=45000, polling=200)
            took_in[name] = await page.evaluate("DATA.spells.length")
        except PwTimeout:
            took_in[name] = "not taken"
    await b.close()
    check("write: Import files… takes the data block of another sheet in form S and in form G", all(isinstance(took_in.get(k), int) and took_in[k] >= state["spells"] for k in ("S", "G")) and not errs, (took_in, errs[:1]))

    # the file of an update: from this build, and from the two releases before it (the site goes back)
    b = await pw.chromium.launch(headless=True, args=["--mute-audio"])
    for tag, body, semver in (("new", read_bytes(build), None), ("back", read_bytes(git_page(WRITE_PREV, "write-prev.html")), "2.202.0"), ("far", read_bytes(git_page(READER_REV, "write-reader.html")), "2.201.1")):
        dest = OUT / f"write-updated-{tag}.html"
        await TF.press_update(b, OUT / "write-saved.html", dest, build=body)
        wrote = edlib.block_form(read(dest))
        ctx = await b.new_context(viewport={"width": 1300, "height": 900})
        page = await ctx.new_page()
        await page.goto(dest.as_uri(), wait_until="load", timeout=180000)
        await ready(page)
        after = await page.evaluate(STATE)
        runs = await page.evaluate("APP_SEMVER")
        await ctx.close()
        same = all(after[k] == state[k] for k in ("books", "spells", "brew"))
        if tag == "new":
            check("write: a copy with form G updates from a newer build: the new file holds form G and opens with each book", wrote == "G" and same, (wrote, after, state))
        else:
            check(f"write: the site goes back to {semver}, which has the reader: the same copy updates, the new file is {semver} with the block in form G, and it opens with each book", wrote == "G" and runs == semver and same, (wrote, runs, after, state))
    ctx = await b.new_context(viewport={"width": 1300, "height": 900}, accept_downloads=True)
    page = await ctx.new_page()
    await page.goto(git_page(WRITE_PREV, "write-prev.html").as_uri(), wait_until="load", timeout=180000)
    await ready(page)
    prev = edlib.block_form(await save_to(page, OUT / "write-prev-saved.html"))
    await b.close()
    check("write: control: a Save from 2.202.0 holds form S", prev == "S", prev)


TESTS = {"index": t_index, "save": t_save, "portrait": t_portrait, "shrink": t_shrink, "key": t_key, "memo": t_memo, "load": t_load, "pack": t_pack, "write": t_write}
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
