"""Undo for a delete, larger delete targets, names for the controls, the Race step and the dice strip (2.199.0).
    python3 tests/test_ux.py [undo] [flows] [targets] [labels] [dialogs] [race] [rail] [--build old.html]
undo      each one-click delete offers Undo, and Undo gives the same character back: 13 kinds of row, and the portrait
flows     three deletes stack and come back in turn, an edit ends the offer and stays, Ctrl+Z, the 12 seconds, the Save
          holds no bar, and Undo refuses when the sheet changed behind the offer
targets   each delete and edit button of a row is 24 by 24 CSS px at least (desktop and phone), and no row is taller
          than in 2.198.2
labels    each control of the sheet has a name: every tab, in the Universal, phone and Classic layouts
dialogs   each control of the builder (6 builds, each step, 10 races), ASI and feats, conditions, settings, rest,
          search, the character manager, homebrew, the weapon builder and the prepare overlay has a name
race      a race's ability picks show the amount before its select, on one line at desktop width
rail      on a phone the closed dice strip lets a tap through to the page, and the page ends above the strip. With the
          play frame (2.201.0) the tray is shut until the Dice button of the tab bar opens it on top of that bar
`--build` runs another build. 2.198.2 (git show adfa1a4:index.html) must FAIL each part.
One more part runs only by name, because it needs axe-core (npm install axe-core in a scratch folder):
  axe     AXE_JS=/path/to/axe.min.js: the name and role rules of axe-core on the same pages and dialogs
`labels` and `dialogs` use a name check written here. `axe` is the outside judge of that check.
On a phone the Core tab has two views since 2.201.0: the play cards, and the Core fields behind "Edit the Core
fields". `targets`, `labels` and `axe` look at both. tests/test_phone.py holds the checks of the play frame itself.
Needs `pip install playwright` and `playwright install chromium`."""
import asyncio
import os
import shutil
import subprocess
import sys
import traceback
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tmp" / "test-out" / "ux"   # tmp/ is gitignored
PREV = "adfa1a4"   # 2.198.2, the last release before this work
READY = "(() => { try { return _initDone === true } catch (e) { return false } })()"
DESK = {"width": 1300, "height": 900}
PHONE = {"width": 390, "height": 760}
fails = []

# One character with a row in each list that has a delete button.
SETUP = """async () => { const set = (id, v) => { const e = document.getElementById(id); e.value = v; e.dispatchEvent(new Event('input', {bubbles: true})); e.dispatchEvent(new Event('change', {bubbles: true})); };
  set('charname', 'UX Test'); set('classlevel', 'Artificer 6');
  ['Longsword', 'Cloak of Protection', 'Backpack', 'Torch'].forEach(n => addInvItem(n));
  for (let i = 0; i < NINV; i++) { const n = document.getElementById('invname-' + i); n.dispatchEvent(new Event('input', {bubbles: true})); n.dispatchEvent(new Event('change', {bubbles: true})); }
  compute(); const row = nm => [...Array(NINV).keys()].find(i => document.getElementById('invname-' + i).value === nm);
  for (const nm of ['Longsword', 'Cloak of Protection']) { const cb = document.getElementById('invequip-' + row(nm)); cb.checked = true; cb.dispatchEvent(new Event('change', {bubbles: true})); }
  compute(); const at = document.getElementById('attune-0'), o = [...at.options].find(o => /Cloak of Protection/.test(o.value)); if (o) { at.value = o.value; at.dispatchEvent(new Event('change', {bubbles: true})); }
  const a = ensureAtkSlot(); set('atkname-' + a, 'Test Club'); set('atkbonus-' + a, '+5'); set('atkdmg-' + a, '1d4+3 bludgeoning');
  const l = ensureLimSlot(); set('lfname-' + l, 'Lucky Coin'); set('lfmax-' + l, '1'); set('lfrec-' + l, 'SR'); set('lfused-' + l, '1');
  set('xeqname-0', 'Tent'); set('xeqqty-0', '1'); set('xeqloc-0', 'mount');
  spellEntriesOf(0)[1][0] = {name: 'Magic Missile', prep: false}; spellEntriesOf(0)[1][1] = {name: 'Shield', prep: false}; renderSpellTable(0);
  setFeatBlocks(['Keen Mind. You always know which way is north.', 'Tough Hide. A thick skin.']); renderFeatureCards();
  companions.push(Object.assign(blankCompanion(), {name: 'Wolf', ac: '13', hp: '11'})); renderCompanions(); applyLayout();
  addSession(); const s = sessionLog[0]; s.title = 'The Heist'; lgAddEntry(s, 'note').text = 'We met the fence at the docks.'; const loot = lgAddEntry(s, 'loot'); loot.items = 'Silver key'; loot.coins = '12 gp';
  addSession(); const s2 = sessionLog[0]; s2.title = 'Second night'; lgAddEntry(s2, 'note').text = 'A short rest in the cellar.';
  lgAddTracker('quest'); questLog[questLog.length - 1].name = 'Find the vault'; lgAddTracker('person'); peopleLog[peopleLog.length - 1].name = 'Mara the fence';
  lgCommit(true); renderLogTrackers(); renderLogDatalists();
  infusions.push({known: 'Enhanced Defense', replicate: '', resist: '', target: '', infused: false, attuned: false}); renderInfusions();
  document.getElementById('defmanual').value = 'Resistance to fire';
  const c = document.createElement('canvas'); c.width = 240; c.height = 320; const g = c.getContext('2d');
  for (let y = 0; y < 320; y += 8) for (let x = 0; x < 240; x += 8) { g.fillStyle = 'hsl(' + ((x * 7 + y * 13) % 360) + ',70%,' + (30 + (x + y) % 40) + '%)'; g.fillRect(x, y, 8, 8); }
  portraitData = {data: c.toDataURL('image/png'), name: 'test.png', type: 'image/png'}; renderPortrait(); await persistPortrait(portraitData);
  compute(); save(); flushSave(); if (document.activeElement) document.activeElement.blur();
  applyAll(JSON.parse(JSON.stringify(collect()))); compute(); save(); flushSave();   // one load of its own data: a load fills empty defaults, and a restore is a load
  return {inv: getInvData().filter(r => r.name).length, sessions: sessionLog.length, trackers: questLog.length + peopleLog.length, infusions: infusions.length, chips: document.querySelectorAll('.def-chip-rm').length}; }"""

# The character as the sheet holds it and as the page shows it.
SIG = r"""() => { const d = collect(); delete d.savedAt; const p = d.portrait; d.portrait = p && p.data ? p.data.length : 0;
  const dom = sel => [...document.querySelectorAll(sel)].map(e => /^(INPUT|TEXTAREA|SELECT)$/.test(e.tagName) ? (e.type === 'checkbox' ? e.checked : e.value) : e.textContent.replace(/\s+/g, ' ').trim()).join('|');
  return [JSON.stringify(d), dom('#feat-cards .feat-card-title, #feat-cards h2'), dom('#companion-list input'), dom('#attacks input'), dom('#limited input'), dom('#inv input'), dom('#xeq input'), dom('.sp-name'),
    dom('#page-log input, #page-log textarea, #page-log select'), dom('#infusions-inner tr'), dom('#def-chips > *'), (document.getElementById('portrait-img').getAttribute('src') || '').length].join('\n'); }"""

FIND = """() => { const row = (pre, n, re) => [...Array(n).keys()].find(i => re.test(document.getElementById(pre + i).value));
  return {inv: '.inv-del[data-r="' + row('invname-', NINV, /^Longsword$/) + '"]', cloak: '.inv-del[data-r="' + row('invname-', NINV, /^Cloak of Protection$/) + '"]', xeq: '.xeq-del[data-x="0"]',
    atk: '.atk-del[data-a="' + row('atkname-', NATTACKS, /^Test Club$/) + '"]', lim: '.lf-del[data-l="' + row('lfname-', NLIMITED, /^Lucky Coin/) + '"]', spell: '.sp-del[data-inst="0"][data-l="1"][data-i="0"]',
    feat: '.feat-del[data-bi="0"]', comp: '.comp-rm[data-ci="0"]', entry: "#session-list .lg-entry [data-act='del-entry']", session: "#session-list [data-act='del-session']",
    tracker: "#lg-trackers [data-act='del-tracker']", inf: '.inf-rm', chip: '.def-chip-rm', portrait: '#portrait-rm'}; }"""
NAMES = {"inv": "Longsword", "cloak": "Cloak of Protection", "xeq": "Tent", "atk": "Test Club", "lim": "Lucky Coin", "spell": "Magic Missile", "feat": "Keen Mind", "comp": "Wolf", "entry": "cellar",
         "session": "Second night", "tracker": "Find the vault", "inf": "Enhanced Defense", "chip": "fire", "portrait": "portrait"}
BAR = "(() => { const b = document.getElementById('undo-bar'); return b ? b.querySelector('.undo-msg').textContent : null; })()"
CLICK = "(sel) => { const e = document.querySelector(sel); if (e) e.click(); return !!e; }"
UNDO = "(() => { const b = document.getElementById('undo-btn'); if (b) b.click(); return !!b; })()"

SIZES = """() => { const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; }, out = {size: {}, row: {}}, r1 = n => Math.round(n * 10) / 10;
  for (const sel of ['.inv-del', '.xeq-del', '.atk-del', '.lf-del', '.sp-del', '.sp-edit', '.feat-edit', '.feat-del']) { const els = [...document.querySelectorAll(sel)].filter(vis); if (!els.length) continue;
    out.size[sel] = [r1(Math.min(...els.map(e => e.getBoundingClientRect().width))), r1(Math.min(...els.map(e => e.getBoundingClientRect().height)))];
    const box = els[0].closest('tr, .feat-card'); if (box) out.row[sel] = r1(box.getBoundingClientRect().height); }
  return out; }"""

# The name of a control as a screen reader gets it: aria-label, aria-labelledby, a label element, a button's text or
# title, a placeholder. A title alone does not count for a field (the axe rule `label-title-only`).
NAMED = r"""(sel) => { const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; };
  const txt = e => (e.textContent || '').replace(/\s+/g, ' ').trim(), attr = (e, a) => (e.getAttribute(a) || '').trim();
  const name = e => attr(e, 'aria-label') || attr(e, 'aria-labelledby').split(/\s+/).map(id => id && document.getElementById(id)).filter(Boolean).map(txt).join(' ').trim()
    || (e.labels ? [...e.labels].map(txt).join(' ').trim() : '') || (e.tagName === 'BUTTON' ? txt(e) || attr(e, 'title') : '')
    || (e.tagName === 'INPUT' && /^(button|submit|reset)$/.test(e.type) ? e.value.trim() : '') || (/^(INPUT|TEXTAREA)$/.test(e.tagName) ? attr(e, 'placeholder') : '');
  const tag = e => e.tagName.toLowerCase() + (e.id ? '#' + e.id.replace(/\d+/g, 'N') : '.' + String(e.getAttribute('class') || '').split(' ')[0]);
  const roots = sel ? [...document.querySelectorAll(sel)].filter(vis) : [document], out = {n: 0, none: [], title: [], th: []};
  for (const root of roots) { root.querySelectorAll('input:not([type=hidden]), select, textarea, button').forEach(e => { if (!vis(e) || e.disabled || e.closest('[aria-hidden="true"]')) return; out.n++;
      if (!name(e)) (attr(e, 'title') ? out.title : out.none).push(tag(e)); });
    root.querySelectorAll('th').forEach(e => { if (vis(e) && !txt(e) && e.getAttribute('aria-hidden') !== 'true') out.th.push(tag(e)); }); }
  return out; }"""

AXE_RULES = ["label", "select-name", "label-title-only", "label-content-name-mismatch", "button-name", "input-button-name", "link-name", "aria-input-field-name", "aria-toggle-field-name", "aria-command-name",
             "nested-interactive", "aria-allowed-role", "empty-table-header", "aria-valid-attr-value", "duplicate-id-aria"]
AXE_RUN = r"""async ([rules, sel]) => { const vis = e => e.getBoundingClientRect().width > 0, roots = sel ? [...document.querySelectorAll(sel)].filter(vis) : [document], out = {n: 0, none: [], title: [], th: []};
  for (const root of roots) { const r = await axe.run(root, {runOnly: rules, resultTypes: ['violations']}); out.n += root.querySelectorAll('input, select, textarea, button').length;
    r.violations.forEach(v => v.nodes.forEach(n => out.none.push(v.id + ' ' + n.target.join(' ').replace(/\d+/g, 'N')))); }
  return out; }"""

# The play frame of a phone hides the row of tabs and opens each page from its own tab bar and from More. A tab that
# the sheet took away has display:none of its own, and that is what the frame reads too.
TABS = """(mobile) => { const frame = document.body.classList.contains('mplay'), sel = (!mobile && document.body.classList.contains('ucs-layout')) ? '#ucs-tabbar .ucs-tab' : '.ptab[data-page]';
  return [...document.querySelectorAll(sel)].filter(t => frame ? t.style.display !== 'none' : getComputedStyle(t).display !== 'none' && t.getBoundingClientRect().width > 0).map(t => [sel, t.dataset.tab || t.dataset.page]); }"""
FULL = """() => { const b = document.body.classList.contains('mplay') && document.querySelector('#m-play [data-m="full"]'); if (b) b.click(); return !!b; }"""   # "Edit the Core fields"
GO = "([sel, t]) => { const el = [...document.querySelectorAll(sel)].find(e => (e.dataset.tab || e.dataset.page) === t); if (el) el.click(); }"
CLASSIC = "() => { if (typeof renderThemeOptions === 'function') renderThemeOptions(); const s = document.getElementById('set-theme'); s.value = 'classic'; s.dispatchEvent(new Event('change', {bubbles: true})); }"
PICK_RACE = "(re) => { const s = document.getElementById('wiz-race'), o = [...s.options].find(o => new RegExp(re).test(o.value)); if (!o) return null; s.value = o.value; s.dispatchEvent(new Event('change', {bubbles: true})); return o.value; }"
TICK = "(sel) => { const r = document.querySelector(sel); if (!r) return false; r.checked = true; r.dispatchEvent(new Event('change', {bubbles: true})); return true; }"
CLOSE = "() => document.querySelectorAll('.modal.open').forEach(m => m.classList.remove('open'))"
SET = "([id, v]) => { const e = document.getElementById(id); e.value = v; e.dispatchEvent(new Event('input', {bubbles: true})); e.dispatchEvent(new Event('change', {bubbles: true})); compute(); }"
BUILDS = [("Fighter", 5), ("Warlock", 5), ("Wizard", 3), ("Cleric", 1), ("Artificer", 6), ("Bard", 10)]
RACES = [r"^Half-Elf", r"^Human \(Variant", r"^Custom Lineage", r"^Dragonborn", r"^Bugbear", r"^Dwarf", r"^Githyanki", r"^Elf \(High", r"^Changeling", r"^Aasimar"]
OPEN = ".modal.open, #prep-overlay"
DIALOGS = [   # (name, what opens it, where its controls are)
    ("conditions", "document.getElementById('cond-modal').classList.add('open')", OPEN),
    ("settings", "(() => { document.getElementById('btn-settings').click(); document.querySelectorAll('#settings details').forEach(d => { d.open = true; }); })()", OPEN),
    ("search", "openSearch()", OPEN),
    ("character manager", "openCharMgr()", OPEN),
    ("book export", "openBookExport()", OPEN),
    ("version history", "openVersionHistory()", OPEN),
    ("import", "document.getElementById('charimport').classList.add('open')", OPEN),
    ("short rest", "document.getElementById('btn-shortrest').click()", OPEN),
    ("long rest", "document.getElementById('btn-longrest').click()", OPEN),
    ("prepare overlay", "(() => { _prepQueue = [0]; openNextPrep(); })()", OPEN),
    ("homebrew", "(() => { if (typeof closePrepOverlay === 'function') closePrepOverlay(); openHbStudio(); })()", OPEN),
]
HB_TABS = "[...document.querySelectorAll('.modal.open .hb-tab')].map(t => t.dataset.hbtype)"
HB_TAB = "(t) => document.querySelector('.modal.open .hb-tab[data-hbtype=\"' + t + '\"]').click()"
HB_NEW = r"""() => { const vis = e => e.getBoundingClientRect().width > 0, b = [...document.querySelectorAll('.modal.open #hb-new-spell, .modal.open #hb-new-item, .modal.open #hb-new-creature, .modal.open #hb-pane-gen button')].filter(vis).find(b => /new|add|\+/i.test(b.textContent)); if (b) b.click(); return !!b; }"""
HB_AW = "() => { document.querySelector('.modal.open .hb-tab[data-hbtype=\"items\"]').click(); const b = document.getElementById('hb-new-aw'); if (b) b.click(); const x = document.getElementById('aw-expand-all'); if (x) x.click(); return !!b; }"

RACE = r"""() => [...document.querySelectorAll('#wizard .rc-abil')].map(s => { const lab = s.closest('label.rc-abil-pick'), a = s.getBoundingClientRect(), first = lab && lab.firstChild, rg = document.createRange();
  if (first) rg.selectNodeContents(first); const t = first ? rg.getBoundingClientRect() : null;
  return {amt: s.dataset.amt, text: first && first.nodeType === 3 ? first.textContent.trim() : null, before: !!t && t.right <= a.left + 1, top: Math.round(a.top), wide: a.width, name: s.getAttribute('aria-label')}; })"""
RAIL = """() => { const r = document.getElementById('dice-rail'), t = r.querySelector('.dr-toggle');
  const at = (x, y) => { const e = document.elementFromPoint(x, y); return !e ? null : e.closest('#dice-rail') ? (e.closest('.dr-toggle') ? 'toggle' : 'rail') : 'page'; };
  window.scrollTo(0, document.documentElement.scrollHeight);
  const b = r.getBoundingClientRect(), tb = t.getBoundingClientRect(), last = [...document.querySelectorAll('.sheet .card')].filter(e => e.getBoundingClientRect().height > 0).pop();
  return {open: r.classList.contains('open'), left: at(20, innerHeight - 12), mid: at(innerWidth / 2 - 60, innerHeight - 12), toggle: at(tb.x + tb.width / 2, tb.y + tb.height / 2), inside: at(b.x + 24, b.y + b.height / 2),
    railTop: Math.round(b.y), lastBottom: last ? Math.round(last.getBoundingClientRect().bottom) : null}; }"""
# The same questions with the play frame: the tab bar is at the bottom edge, and the tray is not drawn while it is shut.
NAV = """() => { const r = document.getElementById('dice-rail'), n = document.getElementById('m-nav'), d = n.querySelector('.m-dice');
  const at = (x, y) => { const e = document.elementFromPoint(x, y); return !e ? null : e.closest('#dice-rail') ? 'rail' : e.closest('.m-dice') ? 'dice' : e.closest('#m-nav') ? 'nav' : 'page'; };
  window.scrollTo(0, document.documentElement.scrollHeight);
  const b = r.getBoundingClientRect(), nb = n.getBoundingClientRect(), db = d.getBoundingClientRect(), last = [...document.querySelectorAll('.sheet .card, .sheet .m-card, .sheet .m-editrow')].filter(e => e.getBoundingClientRect().height > 0).pop();
  return {open: r.classList.contains('open'), shown: b.height > 0, left: at(20, innerHeight - 12), dice: at(db.x + db.width / 2, db.y + db.height / 2), inside: b.height > 0 ? at(b.x + 24, b.y + b.height / 2) : null,
    navTop: Math.round(nb.y), navBottom: Math.round(innerHeight - nb.bottom), railTop: Math.round(b.y), railBottom: Math.round(b.bottom), lastBottom: last ? Math.round(last.getBoundingClientRect().bottom) : null}; }"""


def check(label, ok, got=None):
    print(("PASS " if ok else "FAIL  ") + label + ("" if ok or got is None else " :: " + str(got)[:600]))
    if not ok:
        fails.append(label)


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def prev_file():
    """2.198.2 from git, as a file."""
    p = OUT / f"ux-prev-{PREV}.html"   # its own name: test_savefile keeps another release
    if not p.exists():
        p.write_bytes(subprocess.run(["git", "show", f"{PREV}:index.html"], cwd=ROOT, capture_output=True, check=True).stdout)
    return p


async def fresh(pw, build, mobile=False):
    """A page of `build` in a new browser with empty storage: (browser, page, page errors). A confirm dialog gets a yes."""
    b = await pw.chromium.launch(headless=True, args=["--mute-audio"])
    ctx = await b.new_context(viewport=PHONE if mobile else DESK, has_touch=mobile, is_mobile=mobile, accept_downloads=True)
    page = await ctx.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)[:300]))

    async def yes(d):
        await d.accept()
    page.on("dialog", yes)
    await page.goto(Path(build).as_uri(), wait_until="load", timeout=180000)
    await ready(page)
    await page.evaluate("dismissIntro()")
    return b, page, errs


async def ready(page):
    await page.wait_for_function(READY, timeout=180000, polling=100)
    await page.wait_for_timeout(1200)   # the portrait and the roster repair come after init


async def t_undo(pw, build):
    b, page, errs = await fresh(pw, build)
    made = await page.evaluate(SETUP)
    check("undo: the test character has a row in each list", made["inv"] >= 4 and made["sessions"] == 2 and made["trackers"] == 2 and made["infusions"] == 1 and made["chips"] == 1, made)
    await page.wait_for_timeout(400)
    for kind, want in NAMES.items():
        sel = (await page.evaluate(FIND))[kind]
        s0 = await page.evaluate(SIG)
        found = await page.evaluate(CLICK, sel)
        await page.wait_for_timeout(200)
        s1, bar = await page.evaluate(SIG), await page.evaluate(BAR)
        await page.wait_for_timeout(2700)   # the watch that logs an XP change runs 2.5 s after a save: it must not end the offer
        late = await page.evaluate(BAR)
        had = await page.evaluate(UNDO)
        await page.wait_for_timeout(700 if kind == "portrait" else 300)
        s2 = await page.evaluate(SIG)
        ok = found and s1 != s0 and bool(bar) and want.lower() in (bar or "").lower() and late == bar and had and s2 == s0
        check(f"undo: a deleted {kind} is named in the bar and comes back as it was", ok, {"button": found, "deleted": s1 != s0, "bar": bar, "bar after 3 s": late, "same": s2 == s0})
        await page.evaluate("typeof clearUndo === 'function' && clearUndo()")
    blank = await page.evaluate("""() => { const SE = spellEntriesOf(0), i = SE[1].findIndex(e => !(e && e.name)); if (i < 0) return null;
      renderSpellTable(0); const b = document.querySelector('.sp-del[data-inst="0"][data-l="1"][data-i="' + i + '"]'); if (!b) return null; b.click(); return !!document.getElementById('undo-bar'); }""")
    check("undo: an empty spell row goes with no offer, because it holds nothing", blank is False, blank)
    check("undo: no page error", not errs, errs[:2])
    await b.close()


async def t_flows(pw, build):
    b, page, errs = await fresh(pw, build)
    await page.evaluate(SETUP)
    await page.wait_for_timeout(400)
    sel = await page.evaluate(FIND)
    s0 = await page.evaluate(SIG)
    bars = []
    for k in ("inv", "atk", "spell"):
        await page.evaluate(CLICK, sel[k])
        await page.wait_for_timeout(150)
        bars.append(await page.evaluate(BAR) or "")
    check("flows: three deletes stack, and the bar counts them", "(2 to undo)" in bars[1] and "(3 to undo)" in bars[2] and "Magic Missile" in bars[2], bars)
    for _ in range(3):
        await page.evaluate(UNDO)
        await page.wait_for_timeout(250)
    check("flows: three Undo clicks give the same character back", await page.evaluate(SIG) == s0 and await page.evaluate(BAR) is None)

    await page.evaluate(CLICK, sel["xeq"])
    await page.wait_for_timeout(150)
    await page.evaluate("document.querySelector('#ucs-tabbar .ucs-tab[data-tab=\"inv\"]').click()")
    await page.wait_for_timeout(200)
    kept = await page.evaluate(BAR)
    await page.fill("#player", "Someone")
    await page.wait_for_timeout(300)
    gone = await page.evaluate(BAR)
    now = await page.evaluate("({player: document.getElementById('player').value, tent: document.getElementById('xeqname-0').value})")
    check("flows: a tab switch keeps the offer, an edit ends it, and the edit stays", bool(kept) and gone is None and now == {"player": "Someone", "tent": ""}, {"kept": kept, "gone": gone, **now})

    lim = "[...Array(NLIMITED).keys()].map(i => document.getElementById('lfname-' + i).value).filter(Boolean)"
    await page.evaluate(CLICK, sel["lim"])
    await page.wait_for_timeout(150)
    await page.evaluate("document.activeElement && document.activeElement.blur()")
    await page.keyboard.press("Control+z")
    await page.wait_for_timeout(300)
    back = await page.evaluate(lim)
    check("flows: Ctrl+Z restores when no field has the focus", any(n.startswith("Lucky Coin") for n in back) and await page.evaluate(BAR) is None, back)
    await page.evaluate(CLICK, (await page.evaluate(FIND))["lim"])
    await page.wait_for_timeout(150)
    await page.focus("#campaign")
    await page.keyboard.press("Control+z")
    await page.wait_for_timeout(300)
    check("flows: Ctrl+Z in a field belongs to the field, and the offer stays", bool(await page.evaluate(BAR)) and not await page.evaluate(lim), await page.evaluate(lim))

    saved = await page.evaluate("buildSheetHtml().then(b => b.html.indexOf('id=\"undo-bar\"') >= 0)")
    await page.emulate_media(media="print")
    shown = await page.evaluate("getComputedStyle(document.getElementById('undo-bar')).display")
    await page.emulate_media(media="screen")
    check("flows: the Save holds no bar, print hides it, and the offer is still there after the Save", saved is False and shown == "none" and bool(await page.evaluate(BAR)), {"in the Save": saved, "print": shown})

    await page.evaluate("document.getElementById('campaign').value = 'Changed with no event'")   # the sheet moved, and no listener saw it
    await page.evaluate(UNDO)
    await page.wait_for_timeout(300)
    said = await page.evaluate("document.getElementById('status').textContent")
    check("flows: Undo refuses when the sheet changed behind the offer, and loses nothing", "cannot bring it back" in said and not await page.evaluate(lim) and await page.evaluate("document.getElementById('campaign').value") == "Changed with no event", said)

    await page.evaluate(CLICK, sel["feat"])
    await page.wait_for_timeout(11000)
    at11 = await page.evaluate(BAR)
    await page.wait_for_timeout(1700)
    check("flows: the offer stays for 12 seconds, then goes", bool(at11) and await page.evaluate(BAR) is None, at11)

    await page.evaluate(CLICK, "#portrait-rm")
    await page.wait_for_timeout(500)
    stored = await page.evaluate("idbPortraitGet(KEY).then(p => !!p)")
    await page.evaluate(UNDO)
    await page.wait_for_timeout(900)
    size = await page.evaluate("idbPortraitGet(KEY).then(p => p ? p.data.length : 0)")
    await page.evaluate("flushSave()")
    await page.reload()
    await ready(page)
    after = await page.evaluate("({len: portraitData ? portraitData.data.length : 0, thumb: !!csGet(KEY + '_thumb')})")
    check("flows: a removed portrait leaves the store, and Undo puts it back for the next load", stored is False and size > 1000 and after == {"len": size, "thumb": True}, {"stored": stored, "size": size, **after})
    check("flows: no page error", not errs, errs[:2])
    await b.close()


async def sizes(pw, build, mobile):
    b, page, _ = await fresh(pw, build, mobile)
    await page.evaluate(SETUP)
    await page.wait_for_timeout(400)
    out = {"size": {}, "row": {}}
    for tab in await page.evaluate(TABS, mobile):
        await page.evaluate(GO, tab)
        await page.wait_for_timeout(200)
        views = [await page.evaluate(SIZES)]
        if tab[1] == "core" and await page.evaluate(FULL):   # the rows of the Attacks and Limited Features tables are in the Core fields
            await page.wait_for_timeout(200)
            views.append(await page.evaluate(SIZES))
        for m in views:
            for k in ("size", "row"):
                for sel, v in m[k].items():
                    out[k].setdefault(sel, v)
    await b.close()
    return out


async def t_targets(pw, build):
    for mobile in (False, True):
        where = "phone" if mobile else "desktop"
        new, old = await sizes(pw, build, mobile), await sizes(pw, prev_file(), mobile)
        small = {s: v for s, v in new["size"].items() if min(v) < 23.9}
        check(f"targets: each of the 8 delete and edit buttons is 24 by 24 px at least ({where})", len(new["size"]) == 8 and not small, {"seen": len(new["size"]), "small": small})
        taller = {s: (old["row"].get(s), h) for s, h in new["row"].items() if old["row"].get(s) is None or h > old["row"][s] + 0.6}
        check(f"targets: no row is taller than in 2.198.2 ({where})", len(new["row"]) == 8 and not taller, taller)


class Names:
    """Collects the controls with no name over many pages. `axe` gives the same shape from axe-core."""

    def __init__(self, axe=None, skip=()):
        self.n, self.none, self.title, self.th, self.axe, self.rules = 0, {}, {}, {}, axe, [r for r in AXE_RULES if r not in skip]

    async def scan(self, page, where, sel=None):
        if self.axe:
            if not await page.evaluate("typeof axe === 'object'"):
                await page.add_script_tag(content=self.axe)
            r = await page.evaluate(AXE_RUN, [self.rules, sel])
        else:
            r = await page.evaluate(NAMED, sel)
        self.n += r["n"]
        for k in ("none", "title", "th"):
            for x in r[k]:
                getattr(self, k).setdefault(x, where)
        return r["n"]

    def bad(self):
        return {k: v for k, v in (("no name", self.none), ("a title only", self.title), ("an empty table heading", self.th)) if v}


async def walk_sheet(pw, build, names, layout):
    """Each tab of the test character in one layout."""
    mobile = layout == "phone"
    b, page, errs = await fresh(pw, build, mobile)
    await page.evaluate(SETUP)
    await page.evaluate("document.querySelector('[data-addspellsheet]').click()")
    if layout == "Classic":
        await page.evaluate(CLASSIC)
    await page.wait_for_timeout(600)
    tabs = await page.evaluate(TABS, mobile)
    for tab in tabs:
        await page.evaluate(GO, tab)
        await page.wait_for_timeout(200)
        await names.scan(page, f"{layout} {tab[1]}")
        if tab[1] == "core" and await page.evaluate(FULL):
            await page.wait_for_timeout(200)
            await names.scan(page, f"{layout} core fields")
    await b.close()
    return len(tabs), errs


async def walk_dialogs(pw, build, names):
    """The builder, the Race step and each dialog. Returns the dialogs that showed no control, and the page errors."""
    b, page, errs = await fresh(pw, build)
    empty = []

    async def scan(where, sel=OPEN):
        if not await names.scan(page, where, sel):
            empty.append(where)
    for cls, lvl in BUILDS:
        await page.evaluate("openWizard()")
        await page.wait_for_timeout(250)
        await page.evaluate(PICK_RACE, RACES[1])
        await page.evaluate("([c, l]) => { wizClasses = [{name: c, level: l, sub: '', subOpts: {}, fightingStyles: [], classChoices: {}}]; wizFocus = c; }", [cls, lvl])
        for st in range(8):
            if await page.evaluate("(st) => { try { wizStep = st; renderWizStep(); return true; } catch (e) { return false; } }", st) is not True:
                break
            await page.wait_for_timeout(200)
            await names.scan(page, f"builder {cls} {lvl} step {st}", "#wizard")
        await page.evaluate(CLOSE)
    await page.evaluate("openWizard()")
    await page.wait_for_timeout(250)
    for re_ in RACES:
        if await page.evaluate(PICK_RACE, re_) is None:
            empty.append("race " + re_)
            continue
        await page.wait_for_timeout(120)
        await scan("race " + re_, "#wizard")
        for feat in ("Fey Touched", "Resilient"):
            if await page.evaluate(TICK, f'.rc-feat-radio[value="{feat}"]'):
                await page.wait_for_timeout(150)
                await scan(f"race {re_} with {feat}", "#wizard")
    await page.evaluate(CLOSE)

    await page.evaluate(SET, ["classlevel", "Fighter 8"])
    await page.evaluate("openAsiModal()")
    await scan("ASI and feats")
    for where, js in (("an ASI slot", "document.querySelector('.asi-type-r[value=asi]')"), ("a feat slot", "[...document.querySelectorAll('.asi-type-r[value=feat]')][1]")):
        await page.evaluate("(() => { const r = " + js + "; if (r) { r.checked = true; r.dispatchEvent(new Event('change', {bubbles: true})); } })()")
        await page.wait_for_timeout(250)
        await scan("ASI and feats: " + where)
    for feat in ("Fey Touched", "Resilient", "Magic Initiate"):
        if await page.evaluate(TICK, f'.asi-feat-radio[value="{feat}"]'):
            await page.wait_for_timeout(250)
            await scan("ASI and feats: " + feat)
    await page.evaluate(CLOSE)

    await page.evaluate(SET, ["classlevel", "Cleric 5"])
    await page.evaluate(SET, ["hpmax", "38"])
    await page.evaluate(SET, ["hpcur", "12"])
    for where, js, sel in DIALOGS:
        await page.evaluate(js)
        await page.wait_for_timeout(400)
        await scan(where, sel)
        if where != "homebrew":
            await page.evaluate(CLOSE)
    for t in await page.evaluate(HB_TABS):
        await page.evaluate(HB_TAB, t)
        await page.wait_for_timeout(200)
        await scan("homebrew " + t)
        if await page.evaluate(HB_NEW):
            await page.wait_for_timeout(250)
            await scan(f"homebrew {t}: the form")
    if await page.evaluate(HB_AW):
        await page.wait_for_timeout(400)
        await scan("weapon builder")
    await b.close()
    return empty, errs


async def t_labels(pw, build):
    for layout in ("Universal", "phone", "Classic"):
        names = Names()
        tabs, errs = await walk_sheet(pw, build, names, layout)
        few = layout == "Classic"   # Classic has the 3 official pages and the minis
        check(f"labels: each control and table heading of the {layout} sheet has a name ({tabs} tabs)", tabs >= (4 if few else 8) and names.n > (300 if few else 600) and not names.bad(), {"controls": names.n, **{k: len(v) for k, v in names.bad().items()}, "first": [list(v.items())[:6] for v in names.bad().values()]})
        check(f"labels: no page error ({layout})", not errs, errs[:2])


async def t_dialogs(pw, build):
    names = Names()
    empty, errs = await walk_dialogs(pw, build, names)
    check("dialogs: each one opened and showed controls", not empty and names.n > 3000, {"empty": empty, "controls": names.n})
    check("dialogs: each control of the builder and the dialogs has a name", not names.bad(), {**{k: len(v) for k, v in names.bad().items()}, "first": [list(v.items())[:8] for v in names.bad().values()]})
    check("dialogs: no page error", not errs, errs[:2])


async def t_race(pw, build):
    for mobile in (False, True):
        where = "phone" if mobile else "desktop"
        b, page, errs = await fresh(pw, build, mobile)
        await page.evaluate("() => { openWizard(); wizStep = 0; renderWizStep(); }")   # 2.218.0: a new character opens at step 0 Sources; the layout check needs the Race step on the screen
        await page.wait_for_timeout(300)
        await page.evaluate(PICK_RACE, RACES[0])
        await page.wait_for_timeout(300)
        picks = await page.evaluate(RACE)
        ok = [p["text"] for p in picks] == ["+2", "+1", "+1"] and all(p["before"] and p["name"] and p["wide"] < 240 for p in picks)
        check(f"race: each Half-Elf ability pick shows its amount before its select ({where})", ok, picks)
        tops = {p["top"] for p in picks}
        check(f"race: the three picks are on {'three lines' if mobile else 'one line'} ({where})", len(picks) == 3 and len(tops) == (3 if mobile else 1), sorted(tops))
        check(f"race: no page error ({where})", not errs, errs[:2])
        await b.close()


async def t_rail(pw, build):
    b, page, errs = await fresh(pw, build, True)
    await page.wait_for_timeout(400)
    if await page.evaluate("document.body.classList.contains('mplay')"):
        r = await page.evaluate(NAV)
        check("rail: with the play frame the shut tray is not drawn, a tap at the bottom of a phone screen reaches the tab bar, and its Dice button takes a tap",
              r["open"] is False and r["shown"] is False and r["left"] == "nav" and r["dice"] == "dice" and r["navBottom"] == 0, r)
        check("rail: shut, the last element of the page ends above the tab bar", r["lastBottom"] is not None and r["lastBottom"] <= r["navTop"] + 1, r)
        await page.evaluate("document.querySelector('#m-nav .m-dice').click()")
        await page.wait_for_timeout(500)
        r = await page.evaluate(NAV)
        check("rail: open, the tray sits on top of the tab bar, takes its own taps, and the last element of the page ends above it",
              r["open"] is True and r["shown"] is True and r["inside"] == "rail" and abs(r["railBottom"] - r["navTop"]) <= 1 and r["lastBottom"] <= r["railTop"] + 1, r)
        check("rail: no page error", not errs, errs[:2])
        await b.close()
        return
    r = await page.evaluate(RAIL)
    check("rail: closed, a tap at the bottom of a phone screen reaches the page, and the button still takes a tap", r["open"] is False and r["left"] == "page" and r["mid"] == "page" and r["toggle"] == "toggle", r)
    check("rail: closed, the last card ends above the strip", r["lastBottom"] is not None and r["lastBottom"] <= r["railTop"] + 1, r)
    await page.evaluate("document.querySelector('#dice-rail .dr-toggle').click()")
    await page.wait_for_timeout(500)
    r = await page.evaluate(RAIL)
    check("rail: open, the strip takes its own taps and the last card ends above it", r["open"] is True and r["inside"] in ("rail", "toggle") and r["lastBottom"] <= r["railTop"] + 1, r)
    check("rail: no page error", not errs, errs[:2])
    await b.close()


async def t_axe(pw, build):
    src = os.environ.get("AXE_JS")
    if not src or not Path(src).is_file():
        check("axe: AXE_JS names axe.min.js", False, src)
        return
    axe = read(src)
    for layout in ("Universal", "phone", "Classic"):
        names = Names(axe)
        tabs, errs = await walk_sheet(pw, build, names, layout)
        check(f"axe: no finding on the {layout} sheet ({tabs} tabs, {len(names.rules)} rules)", tabs >= (4 if layout == "Classic" else 8) and not names.none, {"findings": len(names.none), "first": list(names.none.items())[:8]})
        check(f"axe: no page error ({layout})", not errs, errs[:2])
    names = Names(axe)
    empty, errs = await walk_dialogs(pw, build, names)
    check("axe: no finding in the builder and the dialogs", not empty and not names.none, {"empty": empty, "findings": len(names.none), "first": list(names.none.items())[:8]})
    check("axe: no page error (dialogs)", not errs, errs[:2])


TESTS = {"undo": t_undo, "flows": t_flows, "targets": t_targets, "labels": t_labels, "dialogs": t_dialogs, "race": t_race, "rail": t_rail}
BY_NAME = {"axe": t_axe}   # needs axe-core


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
        shutil.rmtree(OUT, ignore_errors=True)
    print("\nFAILED:" if fails else "\nALL PASS", fails if fails else "")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    asyncio.run(main())
