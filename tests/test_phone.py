"""The phone play layout (2.201.0): release 2 of plans/phone-play-layout.md.
On a phone, under the Universal theme, the sheet has a frame for play: a top row, a stats bar and a badge strip that
stay on screen, a tab bar at the bottom, and a Core page in turn order. The same release records concentration and
puts the character's spells in the Bonus actions and Reactions lists of the phone.
    python3 tests/test_phone.py [frame] [reach] [taps] [conc] [spells] [jump] [sheets] [print] [text] [desk] [webkit] [firefox] [control]
frame    the frame is on for a phone (upright, on its side, a small tablet) and off at a desk and under Classic. The
         stats bar and the badges show the sheet's own fields, the six cards are in order, nothing overflows sideways,
         and each tap target takes the tap in 44 px (three kinds are smaller, and the test names them)
reach    the code check of the plan: each of the six table tasks is at most 1 tap and 1 screen from the opening view
taps     a tap rolls through the sheet's own dice (seen as the dnd-sheet:roll event) and writes the sheet's own field
conc     concentration starts at a cast, a second such spell asks and then replaces it, 0 hit points and a condition that incapacitates end it, damage names the save and its DC, the badge
         ends it with an Undo, and the character file holds it
spells   the spells with a casting time of 1 bonus action or 1 reaction are in those two lists, and Cast opens the
         level choice beside the button
jump     Search lands on the play card that shows the field, and on the Core fields when no card shows it
sheets   More, Menu, the Core fields view and its card headings, the dice tray above the tab bar, Escape and focus
print    the print invariant (nothing changes while print media matches), the PDF, and a Save with no frame in it
text     a spell text names "At Higher Levels." one time
desk     at 1300 px the layout and the character are the same as in the release before
webkit   the frame in WebKit with the iPhone 13 descriptor (the engine of Safari, not Safari on a phone)
firefox  the same checks in Firefox at 390 px (Firefox has no phone mode in Playwright: the width alone makes the phone)
control  the release before (PREV, 2.200.0) must FAIL: no frame, the tasks are 2 or more screens down, no concentration
         record, the label two times, and "Saved" over the damage line
The sample character is a level 5 Lore bard that the sheet's own builder makes. It is synthetic.
The oracle for a rule is the data: the 5etools files (FIVETOOLS_DATA, default ~/My Drive/5etools/data) give the
concentration flag and the casting time of each spell and the sentences of the Player's Handbook on concentration.
A check that needs those files prints SKIP when the folder is not there.
Needs `pip install playwright` and `playwright install chromium webkit firefox`."""
import asyncio
import json
import os
import re
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path
from typing import Any

from playwright.async_api import async_playwright

from edlib import spells_in

ROOT = Path(__file__).resolve().parents[1]
PREV = "09bda8f"   # 2.200.0, the last build with no play frame
DATA_DIR = Path(os.environ.get("FIVETOOLS_DATA", Path.home() / "My Drive" / "5etools" / "data"))
RULES_2024 = {"XPHB", "XDMG", "XMM"}
PHONE = {"width": 390, "height": 664}   # an iPhone 13 with the browser bars, the size of the plan's measurements
SIDE = {"width": 844, "height": 390}
TABLET = {"width": 768, "height": 1024}
DESK = {"width": 1300, "height": 900}
READY = "(() => { try { return _initDone === true } catch (e) { return false } })()"
ERR = "String((window.__mplayTest && window.__mplayTest.err()) || '')"
FRAME_IDS = ["m-top", "m-nav", "m-play", "m-fullbar", "m-dim", "m-more", "m-menu", "m-hp", "m-toast", "m-vars"]
fails: list[str] = []

# The sample character, made with the sheet's own builder: Half-Elf, Bard 5 (College of Lore), Entertainer.
BUILD = r"""() => { const setSel = (s, v) => { s.value = v; s.dispatchEvent(new Event("change", {bubbles: true})); return s.value === v; };
  characterCreated = false; charClasses = []; charRaceChoices = null; charBgChoices = null; charCustomBg = null; charLangDue = null; asiChoices = []; optFeats = [];
  $("features").value = ""; $("proficiencies").value = ""; $("classlevel").value = ""; $("race").value = ""; $("background").value = ""; genProf = []; genFeatures = [];
  openWizard();
  const rs = $("wiz-race"); rs.value = "Half-Elf"; rs.dataset.src = ""; renderRaceList(); raceHint(); wizStep = 0; renderWizStep();
  [...document.querySelectorAll("#wizard .rc-abil")].filter(s => s.dataset.amt === "2").forEach(s => setSel(s, "cha"));
  [...document.querySelectorAll("#wizard .rc-abil")].filter(s => s.dataset.amt === "1").forEach((s, i) => setSel(s, ["dex", "con"][i]));
  wizStep = 0; renderWizStep();
  ["deception", "insight"].forEach(v => { const c = [...document.querySelectorAll("#wizard .rc-skill-cb")].find(x => x.value.toLowerCase() === v); if (c) { c.checked = true; c.dispatchEvent(new Event("change", {bubbles: true})); } });
  [...document.querySelectorAll("#wizard .rc-lang")].forEach((s, i) => setSel(s, ["Sylvan", "Dwarvish"][i]));
  genMode = "manual"; manualScores = {str: "8", dex: "14", con: "13", int: "10", wis: "12", cha: "15"};
  wizStep = 2; renderWizStep(); wizClasses.length = 0; addClassToBuild("Bard"); wizClasses[0].level = 5; wizClasses[0].sub = "College of Lore"; syncBuildToSheet(); renderBuilder();
  wizClasses[0].classChoices = {"fc:c:exp3:0": "Persuasion", "fc:c:exp3:1": "Perception", "fc:s:skill:0": "Arcana", "fc:s:skill:1": "History", "fc:s:skill:2": "Investigation", "tool:0:0:0": "Lute", "tool:0:0:1": "Flute", "tool:0:0:2": "Drum"};
  const want = {cantrips: ["Vicious Mockery", "Mage Hand", "Dancing Lights"], spells: ["Healing Word", "Feather Fall", "Dissonant Whispers", "Faerie Fire", "Shatter", "Invisibility", "Hypnotic Pattern", "Dispel Magic"]};
  const idx = spellIndex(), missing = [...want.cantrips, ...want.spells].filter(n => !idx[n.toLowerCase()] && !idx[n]);
  wizSpells = {Bard: want}; renderBuilder();
  wizStep = 3; renderWizStep();
  ["perception", "persuasion", "stealth"].forEach(v => { const c = [...document.querySelectorAll(".wiz-skill-cb")].find(x => x.value === v); if (c && !c.disabled) { c.checked = true; c.dispatchEvent(new Event("change", {bubbles: true})); } });
  snapSkillsDraft();
  wizStep = 5; renderWizStep(); const bg = $("wiz-bg"); bg.value = "Entertainer"; bg.dispatchEvent(new Event("change", {bubbles: true})); renderWizStep();
  { const bt = document.querySelector("#wizard .bg-tool"); if (bt) { const o = [...bt.options].find(o => /viol/i.test(o.value)); if (o) setSel(bt, o.value); } }
  wizStep = 6; renderWizStep(); wizStep = 0; renderWizStep(); applyRaceAbilityOnly("Half-Elf");
  createCharacter();
  document.querySelectorAll(".modal.open").forEach(m => m.classList.remove("open")); toolPickMatches = [];
  const slot = asiChoices.find(s => s.source !== "race"); if (slot) { slot.type = "asi"; slot.ab1 = "cha"; slot.ab2 = "dex"; } applyAsiBonuses(); updateAsiFlag();
  const nm = $("charname"); nm.value = "Sable Venn"; nm.dispatchEvent(new Event("input", {bubbles: true})); compute();
  const inv = () => [...Array(NINV).keys()].map(i => [i, $("invname-" + i).value]).filter(r => r[1]);
  addInvItem("Shortbow"); addInvItem("Arrows", 20);
  const equip = n => { const r = inv().find(x => x[1].toLowerCase() === n.toLowerCase()); if (!r) return false; const c = $("invequip-" + r[0]); if (!c.checked) { c.checked = true; c.dispatchEvent(new Event("input", {bubbles: true})); c.dispatchEvent(new Event("change", {bubbles: true})); } return true; };
  const notWorn = ["Rapier", "Dagger", "Shortbow", "Leather Armor"].filter(n => !equip(n)); compute();
  const as = $("armorsel"), lo = [...as.options].find(o => /leather/i.test(o.value)); if (lo && as.value !== lo.value) { as.value = lo.value; as.dispatchEvent(new Event("change", {bubbles: true})); }
  compute(); save();
  return {created: characterCreated, cls: $("classlevel").value, pending: pendingFor(charClasses).map(p => p.label), origin: originDue(), missing, notWorn}; }"""
# The state in the middle of a session: hit points down, temporary hit points, slots and one Bardic Inspiration used.
PLAY = r"""() => { const set = (id, v) => { const e = $(id); e.value = v; e.dispatchEvent(new Event("input", {bubbles: true})); e.dispatchEvent(new Event("change", {bubbles: true})); };
  set("hpcur", "31"); set("hptmp", "5"); set("slot1u", "2"); set("slot2u", "1");
  const lf = [...Array(NLIMITED).keys()].find(i => /Bardic Inspiration/.test($("lfname-" + i).value)); if (lf != null) set("lfused-" + lf, "1");
  set("alignment", "Chaotic Good"); set("gp", "42"); compute(); save(); window.scrollTo(0, 0); return true; }"""

# What the frame shows, and the fields of the sheet that it reads.
FRAME = r"""() => { const q = s => document.querySelector(s), t = e => e ? e.textContent.replace(/\s+/g, ' ').trim() : null;
  const vt = e => { if (!e) return null; const c = e.cloneNode(true); c.querySelectorAll('.m-sr').forEach(x => x.remove()); return t(c); };
  const plain = id => { const e = $(id); if (!e) return null; const c = e.cloneNode(true); c.querySelectorAll('.advmark').forEach(x => x.remove()); return t(c); };
  const disp = s => { const e = q(s); return e ? getComputedStyle(e).display : 'absent'; }, stats = {}, slots = [], lim = [];
  document.querySelectorAll('#m-stats .m-stat').forEach(b => { stats[b.dataset.m] = t(b.querySelector('.m-v')); });
  for (let L = 1; L <= 9; L++) { const mx = +($('slot' + L) || {}).value || 0; if (mx > 0) slots.push([L, mx, +$('slot' + L + 'u').value || 0]); }
  for (let i = 0; i < NLIMITED; i++) { const n = $('lfname-' + i).value.trim(), mx = $('lfmax-' + i).value.trim(); if (n && /^\d+$/.test(mx)) lim.push([n, +mx, +$('lfused-' + i).value || 0]); }
  const top = q('#m-top'), nav = q('#m-nav'), first = q('#m-play .m-card'), ab = [...document.querySelectorAll('#m-play .m-ab')], sk = [...document.querySelectorAll('#m-play .m-sk')];
  return {on: document.body.classList.contains('mplay'), active: !!(window.__mplayTest && window.__mplayTest.active()), mobile: document.documentElement.classList.contains('mobile'),
    ucs: document.body.classList.contains('ucs-layout'), stats, who: vt(q('#m-who')), badges: [...document.querySelectorAll('#m-badges .m-badge')].map(vt), slots, lim,
    sheet: {cur: $('hpcur').value, max: $('hpmax').value, tmp: $('hptmp').value, ac: plain('ac-calc'), init: plain('init'), speed: $('speed').value, dc: plain('spelldc'), pb: plain('pb')},
    cards: [...document.querySelectorAll('#m-play .m-card')].map(c => [c.id, c.querySelector('.m-tog').getAttribute('aria-expanded')]),
    over: document.documentElement.scrollWidth - innerWidth, chrome: [disp('.toolbar'), disp('#rest-bar'), disp('#pagetabs')], frame: [disp('#m-top'), disp('#m-nav'), disp('#m-play')],
    topH: top ? top.offsetHeight : 0, navH: nav ? nav.offsetHeight : 0, navBottom: nav ? Math.round(innerHeight - nav.getBoundingClientRect().bottom) : null, firstTop: first ? Math.round(first.getBoundingClientRect().top) : null,
    statsTop: q('#m-stats') && q('#m-top .m-row') ? Math.round(q('#m-stats').getBoundingClientRect().top - q('#m-top .m-row').getBoundingClientRect().top) : null,
    abilRows: new Set(ab.map(e => Math.round(e.getBoundingClientRect().top))).size, skillCols: new Set(sk.map(e => Math.round(e.getBoundingClientRect().left))).size, roles: document.querySelectorAll('#page-core [role="button"]').length}; }"""

# Each button under `sel`: its box as drawn, and the box that takes the tap (the ::after of a small target is a part of it,
# placed from the padding edge of the button, or of the heading for a Core card). `ok` says that a tap at the middle of each
# edge of that box reaches the button, so a neighbor's pad that lies over it shows as a miss.
TARGETS = r"""(sel) => { const out = [], n = v => parseFloat(v) || 0;
  for (const e of document.querySelectorAll(sel)) { let r = e.getBoundingClientRect(); if (!(r.width > 0 && r.height > 0) || e.disabled) continue;
    e.scrollIntoView({block: 'center'}); r = e.getBoundingClientRect();
    const a = getComputedStyle(e, '::after'), pad = a.content !== 'none' && a.position === 'absolute', own = getComputedStyle(e).position !== 'static', hostEl = own ? e : e.offsetParent, host = hostEl.getBoundingClientRect(), hs = getComputedStyle(hostEl);
    const pl = host.left + n(hs.borderLeftWidth) + n(a.left) + n(a.marginLeft), pt = host.top + n(hs.borderTopWidth) + n(a.top) + n(a.marginTop), p = pad ? {l: pl, t: pt, r: pl + n(a.width), b: pt + n(a.height)} : null;
    const box = {l: Math.min(r.left, pad ? p.l : r.left), t: Math.min(r.top, pad ? p.t : r.top), r: Math.max(r.right, pad ? p.r : r.right), b: Math.max(r.bottom, pad ? p.b : r.bottom)};
    const cx = (box.l + box.r) / 2, cy = (box.t + box.b) / 2, at = (x, y) => { const h = document.elementFromPoint(x, y); return !!h && (h === e || e.contains(h)); };
    const ok = at(cx, box.t + 1.5) && at(cx, box.b - 1.5) && at(box.l + 1.5, cy) && at(box.r - 1.5, cy);
    const kind = e.classList.contains('m-sk') ? 'skill' : e.classList.contains('m-badge') ? 'badge' : e.classList.contains('m-pip') ? 'pip' : e.classList.contains('csec-tog') ? 'heading' : 'other';
    out.push({kind, id: (e.dataset.k || e.dataset.m || e.id || e.className || '').slice(0, 24), w: Math.round(r.width * 10) / 10, h: Math.round(r.height * 10) / 10, hw: Math.round((box.r - box.l) * 10) / 10, hh: Math.round((box.b - box.t) * 10) / 10, ok}); }
  window.scrollTo(0, 0); return out; }"""
FRAME_BUTTONS = "#m-top button, #m-play button, #m-nav button, #m-fullbar button, .m-sheet button, #m-hp button"

# Where the answer to a table task is: the taps to get there, and the px from the top of the page. One measure for both layouts.
REACH = r"""() => { const frame = document.body.classList.contains('mplay'), q = s => document.querySelector(s), vh = innerHeight, N = n => [...Array(n).keys()];
  const row = N(NATTACKS).find(i => /Shortbow/.test($('atkname-' + i).value)), lf = N(NLIMITED).find(i => /^Bardic Inspiration/.test($('lfname-' + i).value));
  const badge = [...document.querySelectorAll('#m-badges .m-badge')].find(b => /^Bardic Inspiration/.test(b.textContent));
  const el = frame ? {ac: q('#m-stats [data-m="ac"] .m-v'), save: q('#m-play [data-t="savetot-dex"] .m-v'), dc: q('#m-stats [data-m="dc"] .m-v'), hit: q('#m-play [data-m="atk"][data-i="' + row + '"]'),
      dmg: q('#m-play [data-m="dmg"][data-i="' + row + '"]'), uses: badge}
    : {ac: $('ac-calc'), save: $('savetot-dex'), dc: $('spelldc'), hit: $('atkbonus-' + row), dmg: $('atkdmg-' + row), uses: $('lfused-' + lf), hp: $('hp-delta')};
  const val = e => { if ('value' in e && e.tagName !== 'BUTTON') return e.value; const c = e.cloneNode(true); c.querySelectorAll('.m-sr, .advmark, small').forEach(x => x.remove()); return c.textContent.replace(/\s+/g, ' ').trim(); };
  const plain = id => { const c = $(id).cloneNode(true); c.querySelectorAll('.advmark').forEach(x => x.remove()); return c.textContent.trim(); };
  const out = {frame, vh, where: {}, sheet: {ac: plain('ac-calc'), save: plain('savetot-dex'), dc: plain('spelldc'), hit: $('atkbonus-' + row).value, dmg: $('atkdmg-' + row).value, uses: (+$('lfmax-' + lf).value - (+$('lfused-' + lf).value || 0)) + '/' + $('lfmax-' + lf).value}};
  for (const k in el) { const e = el[k]; if (!e) { out.where[k] = null; continue; }
    let taps = 0; const pg = e.closest('.page');
    if (pg && !pg.classList.contains('active')) { showPage(pg.dataset.page); taps++; }
    const card = e.closest('.card.collapsible.collapsed'); if (card) { setCoreCardOpen(card, true); taps++; }
    window.scrollTo(0, 0); const r = e.getBoundingClientRect();
    out.where[k] = {taps, px: Math.round(r.top), screens: Math.round(r.top / vh * 100) / 100, shown: r.width > 0 && r.height > 0, val: val(e)};
    if (pg && pg.dataset.page !== 'core') showPage('core'); }
  window.scrollTo(0, 0); return out; }"""
FEATURE = r"""() => { const b = document.querySelector('#feat-cards .feat-card-body, #feat-cards .feat-card-title'); if (!b) return null; const r = b.getBoundingClientRect();
  return {px: Math.round(r.top), screens: Math.round(r.top / innerHeight * 100) / 100, text: b.textContent.trim().slice(0, 40), page: (document.querySelector('.sheet > .page.active') || {dataset: {}}).dataset.page}; }"""

ROLLS = r"""() => { window.__rolls = []; document.addEventListener('dnd-sheet:roll', e => { const r = (e.detail && e.detail.res) || {};
  window.__rolls.push({label: r.label, rt: r.rt, mod: r.mod, kind: r.kind, note: r.note, sub: r.sub, damage: r.damage ? (r.damage.label || true) : null, adv: r.adv ? r.adv.kind : null, d20: (r.dice || []).filter(d => d.d === 20).length}); }); }"""
# A condition from the sheet's own panel, and what the frame then shows.
COND = r"""(on) => { const c = $('cond-poisoned'); c.checked = on; c.dispatchEvent(new Event('input', {bubbles: true})); c.dispatchEvent(new Event('change', {bubbles: true})); }"""
MARKS = r"""() => { const vt = e => { const c = e.cloneNode(true); c.querySelectorAll('.m-sr').forEach(x => x.remove()); return c.textContent.replace(/\s+/g, ' ').trim(); }, mk = e => { const m = e && e.querySelector('.m-adv'); return m ? (m.classList.contains('m-dis') ? 'D' : 'A') : ''; };
  return {badges: [...document.querySelectorAll('#m-badges .m-badge')].map(vt), init: mk(document.querySelector('#m-stats [data-m="init"]')), hit: [...document.querySelectorAll('#m-play [data-m="atk"]')].map(mk).join(''),
    skills: [...document.querySelectorAll('#m-play .m-sk')].map(mk).join(''), saves: [...document.querySelectorAll('#m-play [data-t^="savetot-"]')].map(mk).join(''),
    sheet: [...document.querySelectorAll('.advmark')].map(m => /^Dis/.test(m.title) ? 'D' : 'A').join(''), name: document.querySelector('#m-play [data-m="atk"]').textContent.replace(/\s+/g, ' ').trim()}; }"""
NUMS = r"""() => { const N = n => [...Array(n).keys()], row = N(NATTACKS).find(i => /Shortbow/.test($('atkname-' + i).value)), lf = N(NLIMITED).find(i => /^Bardic Inspiration/.test($('lfname-' + i).value));
  const plain = id => { const c = $(id).cloneNode(true); c.querySelectorAll('.advmark').forEach(x => x.remove()); return c.textContent.trim(); }, arrows = N(NINV).find(i => /^Arrows$/i.test($('invname-' + i).value));
  const toast = $('m-toast');
  return {row, lf, init: plain('init'), dexsave: plain('savetot-dex'), stealth: plain('sktot-stealth'), atk: $('atkbonus-' + row).value, dmg: $('atkdmg-' + row).value, dc: plain('spelldc'),
    arrows: +$('invqty-' + arrows).value, cur: $('hpcur').value, tmp: $('hptmp').value, max: $('hpmax').value, slot1u: +$('slot1u').value || 0, slot3u: +$('slot3u').value || 0, lfused: +$('lfused-' + lf).value || 0, hd: +$('hd-used').value || 0,
    insp: $('inspiration').classList.contains('on'), status: $('status').textContent, toast: toast && !toast.hidden ? toast.textContent : '', conc: typeof concentrationOn === 'function' ? concentrationOn() : null,
    focus: document.activeElement ? (document.activeElement.id || document.activeElement.getAttribute('data-k') || document.activeElement.getAttribute('data-m') || document.activeElement.tagName) : null}; }"""
# The dialog that asks before a cast ends a concentration, or null.
ASK = r"""(() => { const m = document.getElementById('concswap-modal'); if (!m) return null; const p = m.querySelector('.modal-panel');
  return {text: m.querySelector('.modal-body').textContent.trim(), yes: document.getElementById('concswap-yes').textContent, role: p.getAttribute('role'),
    high: ['concswap-no', 'concswap-yes'].map(i => Math.round(document.getElementById(i).getBoundingClientRect().height))}; })()"""
UNDO_BAR = "(() => { const u = document.getElementById('undo-bar'); return u ? {text: u.querySelector('.undo-msg').textContent} : null; })()"
SET_HP = "(v) => { const e = document.getElementById('hpcur'); e.value = v; e.dispatchEvent(new Event('input', {bubbles: true})); }"
SET_COND = "([k, on]) => { const e = document.getElementById('cond-' + k); e.checked = on; e.dispatchEvent(new Event('change', {bubbles: true})); }"
# The Cast button of a spell row on the Spells page gets the id t-cast. Returns the words on the button.
MARK_CAST = r"""(name) => { document.querySelectorAll('#t-cast').forEach(e => e.removeAttribute('id'));
  for (const r of document.querySelectorAll('#spells tr')) { const i = r.querySelector('input.sp-name'), s = r.querySelector('td.col-name span[data-card]');
    const n = i ? i.value.trim() : s ? (s.getAttribute('data-card') || '').trim() : '';
    if (n === name && !r.classList.contains('sp-unprep')) { const b = r.querySelector('.sp-cast'); if (!b) return 'no button'; b.id = 't-cast'; return b.textContent.trim(); } }
  return 'no row'; }"""
ACTIONS = r"""() => { const out = {}, t = e => e ? e.textContent.replace(/\s+/g, ' ').trim() : ''; let cur = null;
  const vt = e => { const c = e.cloneNode(true); c.querySelectorAll('.m-sr').forEach(x => x.remove()); return t(c); };
  for (const e of document.querySelectorAll('#m-b-act > *')) {
    if (e.classList.contains('m-sub')) { cur = e.firstChild.textContent.trim(); out[cur] = []; }
    else if (cur && e.classList.contains('m-act')) out[cur].push([t(e.querySelector('.m-nm')), t(e.querySelector('.m-cost'))]);
    else if (cur && e.classList.contains('m-atk')) out[cur].push([t(e.querySelector('.m-nm > span')), [...e.querySelectorAll('.m-roll')].map(vt).join(' | '), t(e.querySelector('.m-note'))]); }
  return out; }"""
# Is the element in the part of the screen between the top bar and the tab bar?
SEEN = r"""(sel) => { const e = document.querySelector(sel), top = $('m-top').getBoundingClientRect().bottom, nav = $('m-nav').getBoundingClientRect().top, pg = document.querySelector('.sheet > .page.active');
  const base = {mfull: document.body.classList.contains('mfull'), page: pg ? pg.dataset.page : null, modal: [...document.querySelectorAll('.modal.open')].map(m => m.id)};
  if (!e) return Object.assign(base, {found: false}); const r = e.getBoundingClientRect();
  return Object.assign(base, {found: true, shown: r.height > 0, inBand: r.height > 0 && r.top >= top - 1 && r.bottom <= nav + 1, inTop: r.height > 0 && r.bottom <= top + 1, top: Math.round(r.top), bottom: Math.round(r.bottom), band: [Math.round(top), Math.round(nav)]}); }"""
STATE = r"""() => { const d = id => { const e = $(id); return e ? getComputedStyle(e).display : 'absent'; };
  return {body: document.body.className.split(/\s+/).filter(Boolean).sort().join(' '), html: document.documentElement.className, frame: ['m-top', 'm-nav', 'm-play', 'm-fullbar', 'm-hp', 'm-toast'].map(d).join(','), vars: ($('m-vars') || {}).textContent || '',
    core: [...document.querySelectorAll('#page-core > *')].map(e => e.tagName + '.' + String(e.className).split(' ')[0] + ':' + getComputedStyle(e).display).join(','), pad: getComputedStyle(document.body).paddingBottom, h: document.documentElement.scrollHeight}; }"""
SAVE_MOCK = """() => { window.__pick = {written: null};
  window.showSaveFilePicker = async (opts) => ({name: opts.suggestedName, kind: 'file', createWritable: async () => { const buf = [];
    return {write: async (b) => { buf.push(await (b.text ? b.text() : String(b))); }, close: async () => { window.__pick.written = buf.join(''); }}; }}); }"""
SAVED = r"""(ids) => { const w = window.__pick.written, d = new DOMParser().parseFromString(w, 'text/html');
  return {len: w.length, ids: ids.filter(i => d.getElementById(i)), transient: d.querySelectorAll('[data-transient]').length, body: d.body.className, html: d.documentElement.className, tog: d.querySelectorAll('.csec-tog').length,
    open: d.querySelectorAll('.update-banner.m-open').length, roles: d.querySelectorAll('#page-core [role="button"]').length, script: /PHONE PLAY LAYOUT/.test(w), name: (d.getElementById('embedded-roster') || {textContent: ''}).textContent.indexOf('Sable Venn') >= 0,
    live: ids.filter(i => document.getElementById(i)).length, mplay: document.body.classList.contains('mplay')}; }"""
HIGHER = r"""() => { const seen = new Set(), bad = []; let higher = 0;
  for (const d of Object.values(spellIndex())) { if (!d || seen.has(d.name)) continue; seen.add(d.name); if (!d.higher) continue; higher++;
    const c = (spellTitle(d).match(/At Higher Levels\./g) || []).length; if (c !== 1) bad.push(d.name + ' ' + c); }
  return {spells: seen.size, higher, bad: bad.length, first: bad.slice(0, 4), own: typeof higherLine === 'function' ? higherLine('The damage increases by 1d6.') : null}; }"""
DESK_SNAP = r"""() => { const d = collect(); ['savedAt', 'createdAt', 'verId'].forEach(k => delete d[k]); const rects = {};   // the three stamps of time and build
  document.querySelectorAll('body [id]').forEach(e => { if (/^(SCRIPT|STYLE|TEMPLATE)$/.test(e.tagName)) return; const r = e.getBoundingClientRect(); if (r.width > 0 && r.height > 0) rects[e.id] = [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)]; });
  const top = $('m-top');
  return {data: d, rects, econ: $('action-econ').textContent.replace(/\s+/g, ' ').trim(), mplay: document.body.classList.contains('mplay'), top: top ? getComputedStyle(top).display : 'absent', ucs: document.body.classList.contains('ucs-layout'), h: document.documentElement.scrollHeight}; }"""
CLASSIC = "(id) => { if (typeof renderThemeOptions === 'function') renderThemeOptions(); const s = document.getElementById('set-theme'); s.value = id; s.dispatchEvent(new Event('change', {bubbles: true})); }"


def check(label, cond, extra: object = ""):
    print(("PASS " if cond else "FAIL ") + label + ((" :: " + str(extra)[:700]) if extra != "" and not cond else ""))
    if not cond:
        fails.append(label)


def skip(label):
    print("SKIP " + label + " (the 5etools folder is not there)")


def prev_file() -> Path:
    out = Path(tempfile.gettempdir()) / f"sheet-{PREV}.html"
    if not out.exists():
        out.write_bytes(subprocess.run(["git", "show", f"{PREV}:index.html"], cwd=ROOT, capture_output=True, check=True).stdout)
    return out


def spells_5e() -> dict[str, list[dict[str, Any]]]:
    """Each spell of the 2014 rules in the 5etools files, by lower-case name."""
    out: dict[str, list[dict[str, Any]]] = {}
    for f in sorted((DATA_DIR / "spells").glob("spells-*.json")):
        for s in json.loads(f.read_text(encoding="utf-8")).get("spell", []):
            if s.get("source") not in RULES_2024:
                out.setdefault(s["name"].lower(), []).append(s)
    return out


def page_spells() -> list[dict[str, Any]]:
    src = (ROOT / "index.html").read_text(encoding="utf-8")
    m = re.search(r'<script id="source-data" type="application/json">(.*?)</script>', src, re.S)
    assert m, "no source-data block"
    return json.loads(m.group(1))["spells"]


SITE = re.compile(r"^https://(baestheorem\.github\.io|raw\.githubusercontent\.com)/")


async def no_update(route):
    """The answer of the published site in these tests: a build that is older than each build under test. A page of an
    older build shows the update banner (53 px) when the real site serves a newer build, and each layout check that
    compares two builds then fails after the next release."""
    if "version.json" in route.request.url:
        await route.fulfill(status=200, content_type="application/json", headers={"access-control-allow-origin": "*"}, body='{"version":"v1 (2000-01-01)","semver":"0.0.1","size":1}')
    else:
        await route.abort()


async def open_char(pw, build: Path | None = None, vp=None, mobile=True, play=True, engine="chromium", device=None, make=True) -> tuple[Any, Any, list[str]]:
    """A page of `build` (default: the working tree) with the sample character: (browser, page, page errors)."""
    if engine == "webkit":
        b = await pw.webkit.launch(headless=True)
    elif engine == "firefox":
        b = await pw.firefox.launch(headless=True, firefox_user_prefs={"media.volume_scale": "0.0"})
    else:
        b = await pw.chromium.launch(headless=True, args=["--mute-audio"])
    opts = dict(pw.devices[device]) if device else {"viewport": vp or PHONE, "device_scale_factor": 2, "is_mobile": mobile, "has_touch": mobile}
    if engine == "firefox":
        opts.pop("is_mobile", None)   # Firefox refuses the option, and the sheet's phone test reads the width
    ctx = await b.new_context(accept_downloads=True, **opts)
    await ctx.route(SITE, no_update)
    page = await ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)[:300]))
    page.on("console", lambda m: errs.append("console: " + m.text[:200]) if m.type == "error" else None)

    async def yes(d):
        await d.accept()
    page.on("dialog", yes)
    await page.goto((build or ROOT / "index.html").as_uri(), wait_until="load", timeout=180000)
    await page.wait_for_function(READY, timeout=180000, polling=100)
    await page.wait_for_timeout(1000)   # the portrait and the roster repair come after init
    await page.evaluate("dismissIntro()")
    if make:
        made = await page.evaluate(BUILD)
        if not (made["created"] and made["cls"].startswith("Bard 5") and not made["pending"] and not made["origin"] and not made["missing"] and not made["notWorn"]):
            raise RuntimeError(f"the sample character did not build: {made}")
        if play:
            await page.evaluate(PLAY)
    await page.wait_for_timeout(600)
    await page.evaluate("window.scrollTo(0, 0)")
    return b, page, errs


async def tap(page, sel, wait=220):
    await page.locator(sel).first.tap()
    await page.wait_for_timeout(wait)


async def clean(page, errs, where):
    check(f"{where}: no page error and no error in the frame", not errs and await page.evaluate(ERR) == "", (errs[:2], await page.evaluate(ERR)))


def small_targets(rows) -> dict[str, list]:
    """The targets that break the 44 px rule of DESIGN.md, the three permitted kinds with their own floor."""
    floor = {"skill": (44, 34), "badge": (44, 34), "pip": (32, 44), "heading": (44, 44), "other": (44, 44)}
    bad: dict[str, list] = {"drawn below 24 px": [], "takes the tap in less than its floor": [], "a tap at the edge misses": []}
    for r in rows:
        if r["kind"] != "heading" and (r["w"] < 23.9 or r["h"] < 23.9):
            bad["drawn below 24 px"].append((r["id"], r["w"], r["h"]))
        w, h = floor[r["kind"]]
        if r["hw"] < w - 0.6 or r["hh"] < h - 0.6:
            bad["takes the tap in less than its floor"].append((r["kind"], r["id"], r["hw"], r["hh"]))
        if not r["ok"]:
            bad["a tap at the edge misses"].append((r["kind"], r["id"]))
    return {k: v[:6] for k, v in bad.items() if v}


async def t_frame(pw):
    b, page, errs = await open_char(pw)
    s = await page.evaluate(FRAME)
    f = s["sheet"]
    check("frame: on for a phone, and the toolbar, the rest bar and the tab row give way to it", s["on"] and s["active"] and s["mobile"] and s["chrome"] == ["none", "none", "none"] and "none" not in s["frame"], s)
    want = {"hp": f"{f['cur']}/{f['max']} +{f['tmp']}", "ac": f["ac"], "init": f["init"], "speed": re.sub(r"^(\d+).*$", r"\1 ft", f["speed"]), "dc": f["dc"]}
    check("frame: the stats bar shows the sheet's own hit points, Armor Class, initiative, speed and spell save DC", s["stats"] == want, (s["stats"], want))
    check("frame: the sample bard reads 31/38 +5, AC 14, initiative +4, 30 ft, DC 15", s["stats"] == {"hp": "31/38 +5", "ac": "14", "init": "+4", "speed": "30 ft", "dc": "15"}, s["stats"])
    tail = re.compile(r" *\([^)]*\) *$")   # the frame drops a note in parentheses at the end of a feature's name
    badges = [f"L{lv} {mx - used}/{mx}" for lv, mx, used in s["slots"]] + [tail.sub("", n) + f" {max(0, mx - used)}/{mx}" for n, mx, used in s["lim"]]
    check(f"frame: one badge for each slot level and each limited feature, with what is left ({len(badges)})", len(badges) >= 4 and s["badges"] == badges, (s["badges"], badges))
    check("frame: six cards in turn order, Identity closed", s["cards"] == [["m-c-abil", "true"], ["m-c-act", "true"], ["m-c-res", "true"], ["m-c-skill", "true"], ["m-c-prof", "true"], ["m-c-id", "false"]], s["cards"])
    check(f"frame: no sideways overflow, the top is {s['topH']} px with the badge strip and the tab bar {s['navH']} px at the bottom edge",
          s["over"] <= 0 and s["topH"] <= 134 and 56 <= s["navH"] <= 58 and s["navBottom"] == 0 and s["firstTop"] <= s["topH"] + 12, s)
    check("frame: the name and the class are in the top row", "Sable Venn" in (s["who"] or "") and "Bard 5" in (s["who"] or ""), s["who"])
    rows = await page.evaluate(TARGETS, FRAME_BUTTONS)
    kinds = {k: sum(1 for r in rows if r["kind"] == k) for k in ("skill", "badge", "pip", "other")}
    check(f"frame: each of the {len(rows)} targets of the play view takes the tap in 44 px (skill rows 34 px high, badges 34 px high, resource boxes 32 px wide)",
          len(rows) > 80 and kinds["skill"] == 18 and kinds["badge"] >= 4 and kinds["pip"] >= 10 and not small_targets(rows), (kinds, small_targets(rows)))
    for what, opener in (("More", '#m-nav [data-m="more"]'), ("Menu", '#m-top [data-m="menu"]'), ("the hit point panel", '#m-stats [data-m="hp"]')):
        await tap(page, opener)
        rows = await page.evaluate(TARGETS, ".m-sheet button, #m-hp button")
        check(f"frame: each target of {what} takes the tap in 44 px ({len(rows)})", len(rows) >= 4 and not small_targets(rows), small_targets(rows))
        await page.keyboard.press("Escape")
        await page.wait_for_timeout(150)
    await tap(page, '#m-play [data-m="full"]')
    rows = await page.evaluate(TARGETS, "#m-fullbar button, #page-core .csec-tog")
    check(f"frame: the Core fields view: Back to Play and each of the {len(rows) - 1} card headings take the tap in 44 px", len(rows) >= 9 and not small_targets(rows), small_targets(rows))
    await tap(page, '#m-fullbar [data-m="play"]')

    await page.evaluate(CLASSIC, "classic")
    await page.wait_for_timeout(500)
    c = await page.evaluate(FRAME)
    check("frame: off under the Classic theme, and the toolbar is back", not c["on"] and not c["active"] and c["chrome"][0] != "none" and c["frame"] == ["none", "none", "none"], c)
    await page.evaluate(CLASSIC, "ucs")
    await page.wait_for_timeout(500)
    c = await page.evaluate(FRAME)
    check("frame: on again under the Universal theme", c["on"] and c["active"] and c["stats"] == s["stats"], c)
    await clean(page, errs, "frame")
    await b.close()

    for name, vp, mob in (("a phone on its side (844 by 390)", SIDE, True), ("a small tablet (768 by 1024)", TABLET, True)):
        b, page, errs = await open_char(pw, vp=vp, mobile=mob)
        s = await page.evaluate(FRAME)
        check(f"frame: on for {name}, with no sideways overflow", s["on"] and s["active"] and s["over"] <= 0 and s["stats"]["ac"] == "14", s)
        if vp is SIDE:
            check(f"frame: on its side the name and the stats share one row ({s['topH']} px with the badges) and the tab bar is {s['navH']} px", s["statsTop"] == 0 and s["topH"] <= 92 and 44 <= s["navH"] <= 46 and s["abilRows"] == 1, s)
            rows = await page.evaluate(TARGETS, "#m-top button, #m-nav button")
            check("frame: on its side each target of the top and the tab bar takes the tap in 44 px", len(rows) >= 12 and not small_targets(rows), small_targets(rows))
        else:
            check("frame: on a tablet the six abilities are one row and the skills three columns", s["abilRows"] == 1 and s["skillCols"] == 3, (s["abilRows"], s["skillCols"]))
        await clean(page, errs, f"frame, {name}")
        await b.close()

    for name, vp in (("a phone of 360 px", {"width": 360, "height": 640}), ("a phone of 320 px", {"width": 320, "height": 568})):
        b, page, errs = await open_char(pw, vp=vp)
        s = await page.evaluate(FRAME)
        rows = await page.evaluate(TARGETS, FRAME_BUTTONS)
        check(f"frame: {name}: on, no sideways overflow, and each of the {len(rows)} targets keeps its size", s["on"] and s["over"] <= 0 and s["stats"]["hp"] == "31/38 +5" and len(rows) > 80 and not small_targets(rows), (s["over"], small_targets(rows)))
        if vp["width"] == 320:
            await tap(page, '#m-stats [data-m="hp"]')
            await page.fill("#m-hp-amt", "60")
            await tap(page, '#m-hp [data-m="hpdmg"]')
            await tap(page, '#m-stats [data-m="hp"]')
            rows = await page.evaluate(TARGETS, "#m-hp button")
            lines = await page.evaluate("new Set([...document.querySelectorAll('#m-hp .m-ds .m-pip')].map(e => Math.round(e.getBoundingClientRect().top))).size")
            check("frame: a phone of 320 px: at 0 hit points the death save boxes take two lines, and each of the six keeps its 44 px of height", len(rows) == 11 and lines == 2 and not small_targets(rows), (len(rows), lines, small_targets(rows)))
        await clean(page, errs, f"frame, {name}")
        await b.close()

    b, page, errs = await open_char(pw, vp=DESK, mobile=False)
    s = await page.evaluate(FRAME)
    check("frame: off at a desk (1300 px): the Universal dashboard, and no element of the frame shows", not s["on"] and not s["active"] and not s["mobile"] and s["ucs"] and all(d in ("none", "absent") for d in s["frame"]), s)
    await b.close()

    b, page, errs = await open_char(pw, make=False)
    s = await page.evaluate(FRAME)
    check("frame: a sheet with no character: the frame is on, each stat is a dash (the fifth is the proficiency bonus, in the place of the spell save DC), and nothing overflows",
          s["on"] and s["active"] and s["over"] <= 0 and s["stats"] == {"hp": "--", "ac": "--", "init": "--", "speed": "--", "pb": "--"} and not any(s["sheet"].values()) and not s["badges"], s)
    await clean(page, errs, "frame, no character")
    await b.close()


async def t_reach(pw):
    b, page, errs = await open_char(pw)
    r = await page.evaluate(REACH)
    w, sh = r["where"], r["sheet"]
    names = {"ac": "Armor Class", "save": "the Dexterity save", "dc": "the spell save DC", "hit": "the attack bonus of the Shortbow", "dmg": "the damage of the Shortbow", "uses": "the uses of Bardic Inspiration"}
    for k, name in names.items():
        x = w[k]
        check(f"reach: {name}: {x and x['taps']} taps, {x and x['px']} px ({x and x['screens']} screens of {r['vh']} px)", bool(x) and x["shown"] and x["taps"] <= 1 and x["screens"] <= 1.0, x)
    check("reach: each of those is the sheet's own value", bool(w["ac"]) and w["ac"]["val"] == sh["ac"] and w["save"]["val"] == sh["save"] and w["dc"]["val"] == sh["dc"] and w["hit"]["val"] == sh["hit"]
          and sh["dmg"].startswith(w["dmg"]["val"]) and w["uses"]["val"] == sh["uses"], (w, sh))
    await tap(page, '#m-stats [data-m="hp"]')
    n = await page.evaluate(NUMS)
    amt = await page.evaluate("(() => { const r = document.getElementById('m-hp-amt').getBoundingClientRect(); return r.height > 0 && r.top > 0 && r.bottom < innerHeight; })()")
    check("reach: 7 damage: 1 tap on Hit points opens the panel with the cursor in the amount field", n["focus"] == "m-hp-amt" and amt, (n["focus"], amt))
    await page.fill("#m-hp-amt", "7")
    await tap(page, '#m-hp [data-m="hpdmg"]')
    n2 = await page.evaluate(NUMS)
    check("reach: 7 damage: the 5 temporary hit points go first, then 2 hit points (31 to 29)", n["cur"] == "31" and n["tmp"] == "5" and n2["cur"] == "29" and n2["tmp"] == "", (n["cur"], n["tmp"], n2["cur"], n2["tmp"]))
    await tap(page, '#m-nav [data-p="feat"]')
    ft = await page.evaluate(FEATURE)
    check(f"reach: the text of a feature: 1 tap on Features, {ft and ft['px']} px ({ft and ft['screens']} screens)", bool(ft) and ft["page"] == "feat" and bool(ft["text"]) and ft["screens"] <= 1.0, ft)
    await clean(page, errs, "reach")
    await b.close()


async def t_taps(pw):
    b, page, errs = await open_char(pw)
    await page.evaluate(ROLLS)
    n = await page.evaluate(NUMS)
    row = n["row"]
    for sel in ('#m-stats [data-m="init"]', '#m-play [data-t="savetot-dex"]', '#m-play [data-t="sktot-stealth"]', '#m-play [data-t="mod-str"]', f'#m-play [data-m="atk"][data-i="{row}"]', f'#m-play [data-m="dmg"][data-i="{row}"]',
                f'#m-play [data-m="fire"][data-i="{row}"]', '#m-play [data-m="cast0"]'):
        await tap(page, sel, 260)
    rolls = await page.evaluate("window.__rolls")
    n2 = await page.evaluate(NUMS)
    got = [(r["label"], r["rt"], r["mod"]) for r in rolls]
    want = [("Initiative", "Initiative", int(n["init"])), ("Dexterity save", "Save", int(n["dexsave"])), ("Stealth", "Skill check", int(n["stealth"])), ("Strength check", "Check", 0),
            ("Shortbow", "Attack", int(n["atk"])), ("Shortbow damage", "Damage", None), ("Shortbow", "Attack", int(n["atk"])), ("Vicious Mockery", "Spell", None)]
    check("taps: initiative, a save, a skill, a check, an attack, its damage, Fire and a cantrip each roll once, with the sheet's own modifier", got == want, (got, want))
    check("taps: the Strength check names Jack of All Trades, the attack carries its damage, and the cantrip names the save DC",
          len(rolls) == 8 and "Jack of All Trades" in (rolls[3]["sub"] or "") and rolls[4]["damage"] == "Shortbow damage" and rolls[7]["sub"] == f"Save DC {n['dc']}", rolls)
    check("taps: Fire uses one arrow (20 to 19) and the roll says how many are left", n["arrows"] == 20 and n2["arrows"] == 19 and len(rolls) == 8 and rolls[6]["note"] == "19 remaining", (n["arrows"], n2["arrows"], rolls[6:7]))

    await tap(page, '#m-play .m-pip[data-t="slot1u"]:not(.m-used)')
    a = await page.evaluate(NUMS)
    badge = await page.evaluate("document.querySelector('#m-badges .m-badge').textContent")
    await tap(page, '#m-play .m-pip[data-t="slot1u"].m-used')
    c = await page.evaluate(NUMS)
    check("taps: a box of the 1st-level slots uses one (2 to 3), the badge follows, and a used box gives it back", n["slot1u"] == 2 and a["slot1u"] == 3 and badge.startswith("L1 1/4") and c["slot1u"] == 2, (a["slot1u"], badge, c["slot1u"]))
    await tap(page, f'#m-play .m-pip[data-t="lfused-{n["lf"]}"]:not(.m-used)')
    await tap(page, '#m-play .m-pip[data-t="hd-used"]:not(.m-used)')
    a = await page.evaluate(NUMS)
    check("taps: Bardic Inspiration (1 to 2 used) and a Hit Die (0 to 1 used) write their own fields, and the focus stays on a box", n["lfused"] == 1 and a["lfused"] == 2 and n["hd"] == 0 and a["hd"] == 1 and str(a["focus"]).startswith("phd-used"), a)
    await tap(page, '#m-play [data-m="insp"]')
    a = await page.evaluate(NUMS)
    word = await page.evaluate("document.querySelector('#m-play [data-m=\"insp\"]').firstChild.textContent")
    check("taps: Inspiration: Gain sets it, and the button then says Spend", not n["insp"] and a["insp"] and word == "Spend", (a["insp"], word))

    await page.evaluate(COND, True)
    await page.wait_for_timeout(250)
    m = await page.evaluate(MARKS)
    await page.evaluate("window.__rolls.length = 0")
    await tap(page, f'#m-play [data-m="atk"][data-i="{row}"]', 260)
    await tap(page, '#m-play [data-t="savetot-dex"]', 260)
    rolls = await page.evaluate("window.__rolls")
    check("taps: Poisoned (set in the sheet's Conditions panel) shows as the first badge, and the Hit button of each attack, Initiative and each skill get the sheet's own mark of disadvantage, the saves none",
          m["badges"][0] == "Condition Poisoned" and m["init"] == "D" and m["hit"] == "D" * 4 and m["skills"] == "D" * 18 and m["saves"] == "" and m["sheet"] == "D" * 23 and m["name"] == "Rapier: Hit +6 D , disadvantage. Roll", m)
    check("taps: the attack then rolls two d20 with disadvantage, and the Dexterity save one", [(r["label"], r["adv"], r["d20"]) for r in rolls] == [("Shortbow", "disadv", 2), ("Dexterity save", None, 1)], rolls)
    await tap(page, '#m-badges [data-m="cond"]')
    modal = await page.evaluate("[...document.querySelectorAll('.modal.open')].map(m => m.id)")
    await page.evaluate("document.querySelectorAll('.modal.open').forEach(m => m.classList.remove('open'))")
    await page.evaluate(COND, False)
    await page.wait_for_timeout(250)
    m = await page.evaluate(MARKS)
    check("taps: a tap on that badge opens the Conditions panel, and with the condition off the badge and each mark are gone", modal == ["cond-modal"] and m["badges"][0].startswith("L1 ") and (m["init"], m["hit"], m["skills"], m["sheet"]) == ("", "", "", ""), (modal, m))

    pool = await page.evaluate("""(() => { const set = (id, v) => { const e = $(id); e.value = v; e.dispatchEvent(new Event('input', {bubbles: true})); e.dispatchEvent(new Event('change', {bubbles: true})); };
      const free = [NLIMITED, NLIMITED + 1]; growLimTo(NLIMITED + 2);   // what "+ Add row" does, two times
      set('lfname-' + free[0], 'Sample Pool'); set('lfmax-' + free[0], '12'); set('lfused-' + free[0], '2'); set('lfname-' + free[1], 'Sample Count'); set('lfmax-' + free[1], 'varies'); compute(); return free; })()""")
    await page.wait_for_timeout(200)
    step = "(i) => { const s = document.querySelector('#m-play .m-step [data-t=\"lfused-' + i + '\"]').parentNode; return [s.querySelector('span').textContent.trim(), document.getElementById('lfused-' + i).value, [...document.querySelectorAll('#m-badges .m-badge')].map(b => b.textContent).filter(t => /^Sample/.test(t)).map(t => t.split(':')[0])]; }"
    seen = [await page.evaluate(step, pool[0])]
    for d in ("1", "-1"):
        await tap(page, f'#m-play .m-step [data-t="lfused-{pool[0]}"][data-d="{d}"]')
        seen.append(await page.evaluate(step, pool[0]))
    check("taps: a feature with more than 6 uses has a stepper in the place of boxes: one tap uses one (10 of 12 to 9), the other gives it back, and its badge follows",
          seen == [["10 / 12", "2", ["Sample Pool 10/12"]], ["9 / 12", "3", ["Sample Pool 9/12"]], ["10 / 12", "2", ["Sample Pool 10/12"]]], seen)
    seen = [await page.evaluate(step, pool[1])]
    for d in ("1", "-1"):
        await tap(page, f'#m-play .m-step [data-t="lfused-{pool[1]}"][data-d="{d}"]')
        seen.append(await page.evaluate(step, pool[1]))
    check("taps: a feature with no number for its uses counts the uses (0 used, 1 used, 0 used) and has no badge", [x[:2] for x in seen] == [["0 used", ""], ["1 used", "1"], ["0 used", ""]] and all(x[2] == ["Sample Pool 10/12"] for x in seen), seen)
    rows = await page.evaluate(TARGETS, "#m-play .m-step button")
    check("taps: each of the four stepper buttons takes the tap in 44 px", len(rows) == 4 and not small_targets(rows), (rows, small_targets(rows)))

    await tap(page, '#m-play .m-tog[data-c="skill"]')
    shut = await page.evaluate("({hidden: document.getElementById('m-b-skill').hidden, exp: document.querySelector('.m-tog[data-c=\"skill\"]').getAttribute('aria-expanded'), kept: JSON.parse(localStorage.getItem('dnd-sheet-mplay') || '{}').skill})")
    await tap(page, '#m-play .m-tog[data-c="skill"]')
    check("taps: a card heading shuts its card, and this device keeps that", shut == {"hidden": True, "exp": "false", "kept": False} and not await page.evaluate("document.getElementById('m-b-skill').hidden"), shut)

    await tap(page, '#m-stats [data-m="hp"]')
    await page.fill("#m-hp-amt", "7")
    await tap(page, '#m-hp [data-m="hpdmg"]')
    a = await page.evaluate(NUMS)
    check("taps: damage: the line \"Took 7 damage\" stays on the status line and shows under the top bar", a["status"].startswith("Took 7 damage") and a["toast"] == a["status"] and "Temp absorbed 5" in a["status"], (a["status"], a["toast"]))
    await tap(page, '#m-stats [data-m="hp"]')
    await page.fill("#m-hp-amt", "3")
    await tap(page, '#m-hp [data-m="hpheal"]')
    h = await page.evaluate(NUMS)
    await tap(page, '#m-stats [data-m="hp"]')
    await page.fill("#m-hp-tmp", "4")
    await page.locator("#m-hp-tmp").blur()
    await page.wait_for_timeout(150)
    t = await page.evaluate("({tmp: document.getElementById('hptmp').value, keys: Object.keys(collect()).filter(k => /^m-/.test(k)), bar: document.querySelector('#m-stats .m-tmp').textContent})")
    check("taps: Heal adds 3 (29 to 32), and the Temp HP field of the panel writes the sheet's field and no field of its own", a["cur"] == "29" and h["cur"] == "32" and t == {"tmp": "4", "keys": [], "bar": "+4"}, (a["cur"], h["cur"], t))
    await page.fill("#m-hp-amt", "60")
    await tap(page, '#m-hp [data-m="hpdmg"]')
    await tap(page, '#m-stats [data-m="hp"]')
    await tap(page, '#m-hp [data-t="dss-0"]')
    d = await page.evaluate("({cur: document.getElementById('hpcur').value, s0: document.getElementById('dss-0').checked, pressed: document.querySelector('#m-hp [data-t=\"dss-0\"]').getAttribute('aria-pressed'), focus: document.activeElement.getAttribute('data-t'), pips: document.querySelectorAll('#m-hp .m-ds .m-pip').length})")
    check("taps: at 0 hit points the panel shows the six death save boxes, and a tap marks the sheet's own box and keeps the focus", d == {"cur": "0", "s0": True, "pressed": "true", "focus": "dss-0", "pips": 6}, d)
    await page.keyboard.press("Escape")
    await clean(page, errs, "taps")
    await b.close()


async def t_conc(pw):
    have = (DATA_DIR / "spells").is_dir()
    if have:
        five, baked = spells_5e(), page_spells()
        bad = [x["name"] for x in baked if x["name"].lower() in five and not any(bool(x.get("conc")) == any(d.get("concentration") for d in s.get("duration", [])) for s in five[x["name"].lower()])]
        known = sum(1 for x in baked if x["name"].lower() in five)
        check(f"conc: the concentration flag of each spell of the page is the flag of its 5etools entry ({known} of {len(baked)} spells, {sum(1 for x in baked if x.get('conc'))} with concentration)", known > 450 and not bad, bad[:8])
        phb = re.sub(r"\{@\w+ ([^}|]*)[^}]*\}", r"\1", (DATA_DIR / "book" / "book-phb.json").read_text(encoding="utf-8"))   # {@condition incapacitated} reads "incapacitated"
        lines = ["You lose concentration on a spell if you cast another spell that requires concentration", "The DC equals 10 or half the damage you take, whichever number is higher",
                 "You lose concentration on a spell if you are incapacitated or if you die", "round down if you end up with a fraction"]
        check("conc: the Player's Handbook holds the four sentences that this part encodes", all(x in phb for x in lines), [x for x in lines if x not in phb])
    else:
        skip("conc: the concentration flags and the four sentences of the Player's Handbook")

    b, page, errs = await open_char(pw)
    flags = await page.evaluate("['Faerie Fire', 'Hypnotic Pattern', 'Dancing Lights', 'Healing Word', 'Vicious Mockery'].map(n => !!spellData(n).conc)")
    check("conc: the sample bard knows three concentration spells, and Healing Word and Vicious Mockery are not", flags == [True, True, True, False, False], flags)
    dcs = await page.evaluate("[1, 9, 19, 20, 21, 22, 23, 31, 50, 99].map(d => concentrationSaveDc(d))")
    check("conc: the save DC is 10 or half the damage, rounded down, the higher of the two", dcs == [max(10, d // 2) for d in (1, 9, 19, 20, 21, 22, 23, 31, 50, 99)], dcs)

    await tap(page, '#m-nav [data-p="spells"]')
    word = await page.evaluate(MARK_CAST, "Faerie Fire")
    await tap(page, "#t-cast")
    pop = await page.evaluate("[...document.querySelectorAll('#cast-pop .cast-pop-lvl')].map(b => b.dataset.lvl)")
    await tap(page, '#cast-pop .cast-pop-lvl[data-lvl="1"]')
    a = await page.evaluate(NUMS)
    badge = await page.evaluate("(() => { const b = document.querySelector('#m-badges [data-concoff]'); if (!b) return null; const c = b.cloneNode(true); c.querySelectorAll('.m-sr, .m-x').forEach(x => x.remove()); return c.textContent.replace(/\\s+/g, ' ').trim(); })()")
    chip = await page.evaluate("(document.querySelector('#cond-active .conc-chip') || {textContent: ''}).textContent")
    check("conc: a cast of Faerie Fire at level 1 uses the slot and starts the record: the status line, the badge and the chip of the Conditions box name it",
          word == "Cast" and pop == ["1", "2", "3"] and a["slot1u"] == 3 and a["conc"] == "Faerie Fire" and a["status"] == "Cast at level 1 — 1 slot left. Concentrating on Faerie Fire" and a["toast"] == a["status"]
          and badge == "Concentration Faerie Fire" and chip.startswith("Concentrating: Faerie Fire"), (word, pop, a, badge, chip))
    await page.evaluate(MARK_CAST, "Hypnotic Pattern")
    await tap(page, "#t-cast")
    ask = await page.evaluate(ASK)
    a = await page.evaluate(NUMS)
    if ask:
        await tap(page, "#concswap-no")
    kept = await page.evaluate(NUMS)
    check("conc: a cast of a second concentration spell asks first: the dialog names both spells, each button is 44 px high or more, and Cancel keeps the first spell and uses no slot",
          bool(ask) and ask["text"] == "You concentrate on Faerie Fire. A cast of Hypnotic Pattern ends it." and ask["yes"] == "Cast Hypnotic Pattern" and ask["role"] == "dialog" and min(ask["high"]) >= 44
          and a["slot3u"] == 0 and a["conc"] == "Faerie Fire" and kept["slot3u"] == 0 and kept["conc"] == "Faerie Fire" and await page.evaluate(ASK) is None, (ask, a["slot3u"], kept["conc"], kept["slot3u"]))
    shut = []
    for how in ("Escape", "second"):
        await page.evaluate("document.getElementById('t-cast').click()")
        await page.wait_for_timeout(150)
        opened = await page.evaluate(ASK) is not None
        if how == "Escape":
            await page.keyboard.press("Escape")
        else:
            await page.evaluate("document.getElementById('t-cast').click()")   # a second ask answers the first with Cancel: one dialog stays
            n = await page.evaluate("document.querySelectorAll('#concswap-modal').length")
            await page.keyboard.press("Escape")
            opened = opened and n == 1
        await page.wait_for_timeout(150)
        now = await page.evaluate(NUMS)
        shut.append([how, opened, await page.evaluate(ASK) is None, now["conc"], now["slot3u"]])
    check("conc: Escape answers Cancel, and a second ask leaves one dialog", all(x[1:] == [True, True, "Faerie Fire", 0] for x in shut), shut)
    await page.evaluate(MARK_CAST, "Hypnotic Pattern")
    await tap(page, "#t-cast")
    if await page.evaluate(ASK):
        await tap(page, "#concswap-yes")
    a = await page.evaluate(NUMS)
    check("conc: after the answer Cast, the second concentration spell replaces the first, and the line says that it ended", a["conc"] == "Hypnotic Pattern" and a["slot3u"] == 1 and a["status"].endswith("Concentrating on Hypnotic Pattern. Concentration on Faerie Fire ended"), a)
    await page.evaluate(MARK_CAST, "Healing Word")
    await tap(page, "#t-cast")
    if await page.evaluate("!!document.getElementById('cast-pop')"):
        await tap(page, "#cast-pop .cast-pop-lvl")
    a = await page.evaluate(NUMS)
    check("conc: a spell with no concentration leaves the record as it is", a["conc"] == "Hypnotic Pattern" and "Concentrat" not in a["status"], a)

    async def damage(amount):
        await tap(page, '#m-stats [data-m="hp"]')
        await page.fill("#m-hp-amt", str(amount))
        await tap(page, '#m-hp [data-m="hpdmg"]')
        return await page.evaluate(NUMS)
    a = await damage(25)
    check("conc: 25 damage names the Constitution save and DC 12, and the record stays", a["cur"] == "11" and a["status"].endswith("Concentration on Hypnotic Pattern: Constitution save, DC 12") and a["toast"] == a["status"] and a["conc"] == "Hypnotic Pattern", a)
    a = await damage(3)
    check("conc: 3 damage names DC 10", a["cur"] == "8" and a["status"].endswith("Constitution save, DC 10"), a["status"])
    a = await damage(40)
    bar = await page.evaluate(UNDO_BAR)
    check("conc: damage to 0 hit points ends the concentration: the line and the Undo bar say so", a["cur"] == "0" and a["status"].endswith("Concentration on Hypnotic Pattern ended at 0 hit points") and a["conc"] == ""
          and bool(bar) and bar["text"].endswith("(0 hit points)") and "Hypnotic Pattern" in bar["text"], (a, bar))
    await tap(page, "#undo-btn", 500)
    back = await page.evaluate(NUMS)
    await page.evaluate("compute()")
    check("conc: Undo brings the concentration back at 0 hit points, and it stays through the next compute", back["conc"] == "Hypnotic Pattern" and back["cur"] == "0" and await page.evaluate("concentrationOn()") == "Hypnotic Pattern", back)
    conds = (("unconscious", "Unconscious"), ("stunned", "Stunned"), ("incapacitated", "Incapacitated"), ("paralyzed", "Paralyzed"), ("petrified", "Petrified"), ("poisoned", ""), ("prone", ""))
    down = {}
    for key, _ in conds:
        await page.evaluate(SET_HP, "8")
        await page.evaluate("setConcentration('Hypnotic Pattern')")
        await page.evaluate(SET_COND, [key, True])
        await page.wait_for_timeout(150)
        bar = await page.evaluate(UNDO_BAR)
        down[key] = [await page.evaluate("concentrationOn()"), bar["text"] if bar else ""]
        if bar:
            await tap(page, "#undo-btn", 400)
            down[key].append(await page.evaluate("concentrationOn()"))
        await page.evaluate(SET_COND, [key, False])
    check("conc: each condition that incapacitates ends the concentration with its name in the Undo bar, Undo brings it back, and Poisoned and Prone leave it",
          all(v == (["", "Ended concentration on “Hypnotic Pattern” (" + n + ")", "Hypnotic Pattern"] if n else ["Hypnotic Pattern", ""])
              for v, n in ((down[k], n) for k, n in conds)), down)
    await page.evaluate(SET_HP, "8")
    await page.evaluate("setConcentration('Hypnotic Pattern')")
    await page.evaluate(SET_HP, "0")
    await page.wait_for_timeout(150)
    typed = [await page.evaluate("concentrationOn()"), (await page.evaluate(UNDO_BAR) or {"text": ""})["text"]]
    await tap(page, "#undo-btn", 400)
    loaded = await page.evaluate("(() => { const d = JSON.parse(JSON.stringify(collect())); applyAll(d); compute(); return [d.hpcur, concentrationOn()]; })()")
    check("conc: 0 typed into the hit points field ends it too, and a character that loads at 0 hit points with a concentration keeps it",
          typed[0] == "" and typed[1].endswith("(0 hit points)") and loaded == ["0", "Hypnotic Pattern"], (typed, loaded))

    await tap(page, "#m-badges [data-concoff]")
    bar = await page.evaluate("(() => { const u = document.getElementById('undo-bar'); if (!u) return null; const r = u.getBoundingClientRect(); return {text: u.querySelector('.undo-msg').textContent, above: r.bottom <= document.getElementById('m-nav').getBoundingClientRect().top + 1 && r.height > 0}; })()")
    a = await page.evaluate(NUMS)
    await tap(page, "#undo-btn", 500)
    back = await page.evaluate(NUMS)
    check("conc: a tap on the badge ends it, the Undo bar sits above the tab bar, and Undo brings it back", a["conc"] == "" and bool(bar) and "Ended concentration on" in bar["text"] and "Hypnotic Pattern" in bar["text"] and bar["above"] and back["conc"] == "Hypnotic Pattern", (a["conc"], bar, back["conc"]))

    await tap(page, '#m-nav [data-p="spells"]')
    word = await page.evaluate(MARK_CAST, "Dancing Lights")
    await tap(page, "#t-cast")
    asked = await page.evaluate(ASK)
    if asked:
        await tap(page, "#concswap-yes")
    a = await page.evaluate(NUMS)
    check("conc: the Concentrate button of a cantrip asks too", bool(asked) and asked["yes"] == "Cast Dancing Lights", asked)
    check("conc: a cantrip with concentration has a Concentrate button, which starts the record and uses no slot",
          word == "Concentrate" and a["conc"] == "Dancing Lights" and a["slot1u"] == back["slot1u"] and a["slot3u"] == back["slot3u"] and a["status"] == "Concentrating on Dancing Lights. Concentration on Hypnotic Pattern ended", (word, a))
    kept = await page.evaluate("""(() => { const d = JSON.parse(JSON.stringify(collect())); endConcentration(); const off = collect(), none = concentrationOn(); applyAll(d); compute();
      return {saved: d.concentration, off: 'concentration' in off, none, back: concentrationOn()}; })()""")
    check("conc: the character file holds the spell, holds no entry when there is none, and a load brings it back", kept == {"saved": "Dancing Lights", "off": False, "none": "", "back": "Dancing Lights"}, kept)
    await clean(page, errs, "conc")
    await b.close()


async def t_spells(pw):
    b, page, errs = await open_char(pw)
    await page.evaluate(ROLLS)
    acts = await page.evaluate(ACTIONS)
    known = ["Vicious Mockery", "Mage Hand", "Dancing Lights", "Healing Word", "Feather Fall", "Dissonant Whispers", "Faerie Fire", "Shatter", "Invisibility", "Hypnotic Pattern", "Dispel Magic"]
    bonus, react = [x[0] for x in acts.get("Bonus actions", [])], [x[0] for x in acts.get("Reactions", [])]
    if (DATA_DIR / "spells").is_dir():
        five = spells_5e()
        unit = {n: next(s for s in five[n.lower()] if s.get("source") == "PHB")["time"][0] for n in known}
        want_b, want_r = [n for n in known if unit[n] == {"number": 1, "unit": "bonus"}], [n for n in known if unit[n]["number"] == 1 and unit[n]["unit"] == "reaction"]
        check(f"spells: the lists hold each known spell that 5etools gives 1 bonus action ({want_b}) or 1 reaction ({want_r}), and no other spell",
              want_b == ["Healing Word"] and want_r == ["Feather Fall"] and [n for n in bonus if n in known] == want_b and [n for n in react if n in known] == want_r, (bonus, react))
        baked = page_spells()
        wrong = [x["name"] for x in baked if x["name"].lower() in five and not any(
            (bool(re.match(r"1 bonus", x["time"], re.I)), bool(re.match(r"1 reaction", x["time"], re.I))) == (s["time"][0] == {"number": 1, "unit": "bonus"}, s["time"][0]["number"] == 1 and s["time"][0]["unit"] == "reaction")
            for s in five[x["name"].lower()])]
        check("spells: the casting time of each spell of the page sorts as its 5etools entry does (1 bonus action, 1 reaction, or neither)", not wrong, wrong[:8])
    else:
        skip("spells: the casting times against 5etools")
    check("spells: Bonus actions: Bardic Inspiration with its uses, then Healing Word with its slot level. Reactions: Cutting Words, then Feather Fall",
          acts.get("Bonus actions") == [["Bardic Inspiration", "3 of 4 left"], ["Healing Word", "1st-level slot"]] and react == ["Cutting Words", "Feather Fall"] and acts["Reactions"][1][1] == "1st-level slot", acts)
    atk = acts.get("Attacks", [])
    check("spells: Attacks: the three weapons with their range, then the damage cantrip with its save, then Unarmed Strike",
          [x[0] for x in atk] == ["Rapier", "Dagger", "Shortbow", "Vicious Mockery", "Unarmed Strike"] and atk[2][1:] == ["Hit +6 | Dmg 1d6+3 piercing | Fire 20", "80/320 ft"] and atk[3][1:] == ["Save WIS 15 | Dmg 2d4 psychic", "60 ft"], atk)

    n = await page.evaluate(NUMS)
    await tap(page, '#m-play .m-act-h:has-text("Healing Word")')
    body = await page.evaluate("""(() => { const r = [...document.querySelectorAll('#m-play .m-act')].find(a => a.querySelector('.m-nm').textContent === 'Healing Word'), t = r.querySelector('.m-text'), c = r.querySelector('[data-m="cast"]');
      return {meta: (r.querySelector('.m-meta') || {}).textContent, starts: !!t && t.textContent.indexOf(spellData('Healing Word').text.slice(0, 60)) >= 0, higher: ((t || {}).textContent || '').split('At Higher Levels.').length - 1, cast: c ? c.lastChild.textContent : null}; })()""")
    check("spells: a tap on Healing Word opens its text in place, with the label of the higher levels one time and a Cast button", bool(body["meta"]) and body["starts"] and body["higher"] == 1 and body["cast"] == "Cast", body)
    await tap(page, '#m-play [data-m="cast"]')
    pop = await page.evaluate("""(() => { const p = document.getElementById('cast-pop'), c = document.querySelector('#m-play [data-m="cast"]'); if (!p || !c) return null; const a = p.getBoundingClientRect(), r = c.getBoundingClientRect(), nav = document.getElementById('m-nav').getBoundingClientRect().top;
      return {under: Math.abs(a.top - (r.bottom + 4)) <= 1 || Math.abs(a.bottom - (r.top - 4)) <= 1, left: Math.abs(a.left - Math.max(6, r.left)) <= 1, onScreen: a.top >= 0 && a.bottom <= nav + 1 && a.right <= innerWidth, lv: [...p.querySelectorAll('.cast-pop-lvl')].map(x => x.dataset.lvl)}; })()""")
    check("spells: Cast opens the level choice beside the button that took the tap, above the tab bar", pop == {"under": True, "left": True, "onScreen": True, "lv": ["1", "2", "3"]}, pop)
    await tap(page, '#cast-pop .cast-pop-lvl[data-lvl="2"]')
    a = await page.evaluate(NUMS)
    used2 = await page.evaluate("+document.getElementById('slot2u').value")
    rolls = await page.evaluate("window.__rolls")
    check("spells: the choice of level 2 uses a 2nd-level slot (1 to 2) and says so. A spell with no damage rolls no dice, as on the Spells page", used2 == 2 and a["slot1u"] == n["slot1u"] and a["status"] == "Cast at level 2 — 1 slot left" and a["toast"] == a["status"]
          and not await page.evaluate("!!document.getElementById('cast-pop')") and rolls == [], (used2, a, rolls))
    await tap(page, '#m-nav [data-p="spells"]')
    await page.evaluate(MARK_CAST, "Shatter")
    await tap(page, "#t-cast")
    pop = await page.evaluate("""(() => { const p = document.getElementById('cast-pop'); if (!p) return null; const a = p.getBoundingClientRect(), nav = document.getElementById('m-nav').getBoundingClientRect().top, top = document.getElementById('m-top').getBoundingClientRect().bottom;
      return {onScreen: a.top >= top && a.bottom <= nav + 1 && a.left >= 0 && a.right <= innerWidth, lv: [...p.querySelectorAll('.cast-pop-lvl')].map(x => x.dataset.lvl)}; })()""")
    await tap(page, '#cast-pop .cast-pop-lvl[data-lvl="3"]')
    rolls = await page.evaluate("window.__rolls")
    used3 = await page.evaluate("+document.getElementById('slot3u').value")
    check("spells: on the Spells page a damage spell (Shatter) opens the level choice between the top bar and the tab bar, and level 3 uses that slot and rolls its damage with the save DC",
          pop == {"onScreen": True, "lv": ["2", "3"]} and used3 == 1 and [(r["label"], r["rt"], r["sub"]) for r in rolls] == [("Shatter (Lv 3)", "Spell", "Save DC 15")], (pop, used3, rolls))
    await clean(page, errs, "spells")
    await b.close()


async def t_jump(pw):
    b, page, errs = await open_char(pw)

    async def find(text):
        await tap(page, '#m-top [data-m="search"]')
        await page.fill("#search-input", text)
        await page.wait_for_timeout(200)
        await page.keyboard.press("Enter")
        await page.wait_for_timeout(1100)   # the jump waits 70 ms, then scrolls with a smooth motion
    row = (await page.evaluate(NUMS))["row"]
    for text, sel, where in (("stealth", '#m-play [data-for~="sktot-stealth"]', "inBand"), ("dex save", '#m-play [data-for~="savetot-dex"]', "inBand"), ("shortbow", f'#m-play [data-for~="atkname-{row}"]', "inBand"),
                             ("hit dice", '#m-play [data-for~="hd-used"]', "inBand"), ("darkvision", '#m-play [data-for~="sense-chips"]', "inBand"), ("armor class", '#m-stats [data-for~="ac-calc"]', "inTop")):
        await find(text)
        s = await page.evaluate(SEEN, sel)
        check(f"jump: Search for \"{text}\" lands on the play element that shows it", s["found"] and s[where] and not s["mfull"] and s["page"] == "core" and not s["modal"], s)
    shut = await page.evaluate("document.getElementById('m-b-id').hidden")
    await find("experience")
    s = await page.evaluate(SEEN, '#m-play [data-for~="xp"]')
    check("jump: a field of a closed card (Experience, in Identity) opens that card", shut and s["found"] and s["inBand"] and not s["mfull"], (shut, s))
    await find("conditions")
    s = await page.evaluate(SEEN, "#cond-active")
    bar = await page.evaluate(SEEN, "#m-fullbar")
    check("jump: a field that no play card shows (the Conditions box) brings the Core fields back, at that field, with a way back to Play", s["found"] and s["mfull"] and s["inBand"] and bar["shown"] and not s["modal"], (s, bar))
    await find("stealth")
    s = await page.evaluate(SEEN, "#sktot-stealth")
    check("jump: in the Core fields view Search lands on the field itself", s["found"] and s["mfull"] and s["inBand"], s)
    await tap(page, '#m-fullbar [data-m="play"]')
    await tap(page, '#m-nav [data-p="spells"]')
    await find("stealth")
    s = await page.evaluate(SEEN, '#m-play [data-for~="sktot-stealth"]')
    check("jump: from the Spells page Search goes to the Play page and its card", s["found"] and s["inBand"] and s["page"] == "core" and not s["mfull"], s)
    await tap(page, '#m-badges .m-badge[data-m="res"]')
    await page.wait_for_timeout(300)
    s = await page.evaluate(SEEN, "#m-c-res .m-tog")
    check("jump: a tap on a resource badge shows the Resources card at the top of the page", s["found"] and s["inBand"] and s["top"] - s["band"][0] <= 16, s)
    await clean(page, errs, "jump")
    await b.close()


async def t_sheets(pw):
    b, page, errs = await open_char(pw)
    await tap(page, '#m-nav [data-m="more"]')
    m = await page.evaluate("""(() => { const s = document.getElementById('m-more'), nav = ['core', 'spells', 'feat', 'inv'];
      return {shown: !s.hidden && getComputedStyle(s).display !== 'none', pages: [...s.querySelectorAll('[data-m="page"]')].map(x => x.dataset.p),
        tabs: [...document.querySelectorAll('#pagetabs .ptab')].filter(t => t.dataset.page && t.style.display !== 'none' && nav.indexOf(t.dataset.page) < 0).map(t => t.dataset.page),
        acts: [...s.querySelectorAll('[data-m="click"]')].map(x => x.dataset.t), focus: s.contains(document.activeElement), exp: document.querySelector('#m-nav [data-m="more"]').getAttribute('aria-expanded'), dim: !document.getElementById('m-dim').hidden}; })()""")
    check(f"sheets: More holds each page that the tab bar does not ({len(m['pages'])}), the two rests, Save, Edit Character, Print and Settings",
          m["shown"] and len(m["pages"]) >= 5 and m["pages"] == m["tabs"] and m["acts"] == ["btn-shortrest", "btn-longrest", "btn-savecopy", "btn-create", "btn-print", "btn-settings"] and m["focus"] and m["exp"] == "true" and m["dim"], m)
    for _ in range(25):
        await page.keyboard.press("Tab")
    inside = await page.evaluate("document.getElementById('m-more').contains(document.activeElement)")
    await page.keyboard.press("Escape")
    await page.wait_for_timeout(150)
    after = await page.evaluate("({hidden: document.getElementById('m-more').hidden, focus: document.activeElement.getAttribute('data-m'), dim: document.getElementById('m-dim').hidden, body: document.body.classList.contains('msheet')})")
    check("sheets: Tab stays in the open panel, Escape shuts it, and the focus goes back to the More button", inside and after == {"hidden": True, "focus": "more", "dim": True, "body": False}, (inside, after))
    await tap(page, '#m-nav [data-m="more"]')
    await tap(page, '#m-more [data-p="notes"]')
    s = await page.evaluate("({page: document.querySelector('.sheet > .page.active').dataset.page, more: document.querySelector('#m-nav [data-m=\"more\"]').classList.contains('m-on'), play: document.querySelector('#m-nav [data-p=\"core\"]').classList.contains('m-on'), top: getComputedStyle(document.getElementById('m-top')).display, shut: document.getElementById('m-more').hidden})")
    check("sheets: a page from More opens under the same top bar, and the More tab is lit", s == {"page": "notes", "more": True, "play": False, "top": "block", "shut": True}, s)
    await tap(page, '#m-nav [data-m="more"]')
    await tap(page, '#m-more [data-t="btn-longrest"]')
    rest = await page.evaluate("[...document.querySelectorAll('.modal.open')].map(m => m.id)")
    check("sheets: Long rest from More opens the sheet's own rest dialog", len(rest) == 1, rest)
    await page.evaluate("document.querySelectorAll('.modal.open').forEach(m => m.classList.remove('open'))")
    await tap(page, '#m-nav [data-p="core"]')

    await tap(page, '#m-top [data-m="menu"]')
    items = await page.evaluate("[...document.querySelectorAll('#m-menu .m-grid button')].map(x => x.textContent.trim())")
    check("sheets: Menu holds the Core fields, dark mode and the entries of the toolbar's menu", items[:2] == ["Edit the Core fields", "Dark mode"] and "Manage Characters" in items and "Roll Log" in items and "Print / PDF" not in items, items)
    await tap(page, '#m-menu [data-m="full"]')
    v = await page.evaluate("""({mfull: document.body.classList.contains('mfull'), play: getComputedStyle(document.getElementById('m-play')).display, cols: getComputedStyle(document.querySelector('#page-core > .columns')).display,
      bar: getComputedStyle(document.getElementById('m-fullbar')).display, roles: document.querySelectorAll('#page-core [role="button"]').length, togs: document.querySelectorAll('#page-core h2 > button.csec-tog').length})""")
    check("sheets: Edit the Core fields shows the Core cards with a bar that leads back, and each card heading holds a button of its own", v["mfull"] and v["play"] == "none" and v["cols"] != "none" and v["bar"] == "flex" and v["roles"] == 0 and v["togs"] >= 9, v)
    card = """(() => { const c = document.querySelector('#page-core .card[data-csec="skills"]'), t = c.querySelector('.csec-tog'); return {shut: c.classList.contains('collapsed'), exp: t.getAttribute('aria-expanded'), name: t.getAttribute('aria-label')}; })()"""
    await page.evaluate("document.querySelector('#page-core .card[data-csec=\"skills\"]').scrollIntoView({block: 'center'})")
    await page.locator('#page-core .card[data-csec="skills"] h2').tap(position={"x": 60, "y": 8})
    await page.wait_for_timeout(200)
    c1 = await page.evaluate(card)
    await page.locator('#page-core .card[data-csec="skills"] .csec-tog').focus()
    await page.keyboard.press("Enter")
    await page.wait_for_timeout(200)
    c2 = await page.evaluate(card)
    await page.locator("#sk-sort").tap()
    await page.wait_for_timeout(200)
    c3 = await page.evaluate(card)
    check("sheets: a tap on the words of a heading shuts its card, Enter on its button opens it, and the sort button of that heading leaves it open",
          c1 == {"shut": True, "exp": "false", "name": "Skills"} and c2 == {"shut": False, "exp": "true", "name": "Skills"} and c3["shut"] is False, (c1, c2, c3))
    await tap(page, '#m-fullbar [data-m="play"]')
    v = await page.evaluate("({mfull: document.body.classList.contains('mfull'), play: getComputedStyle(document.getElementById('m-play')).display})")
    check("sheets: Back to Play shows the play cards again", v == {"mfull": False, "play": "block"}, v)

    await tap(page, "#m-nav .m-dice", 500)
    d = await page.evaluate("""(() => { const r = document.getElementById('dice-rail'), a = r.getBoundingClientRect(), n = document.getElementById('m-nav').getBoundingClientRect();
      return {open: r.classList.contains('open'), shown: a.height > 0, onNav: Math.abs(a.bottom - n.top) <= 1, pressed: document.querySelector('#m-nav .m-dice').getAttribute('aria-pressed'), pad: parseFloat(getComputedStyle(document.body).paddingBottom) >= a.height + n.height, handle: getComputedStyle(r.querySelector('.dr-toggle')).display}; })()""")
    await tap(page, "#m-nav .m-dice", 500)
    d2 = await page.evaluate("({shown: getComputedStyle(document.getElementById('dice-rail')).display, pressed: document.querySelector('#m-nav .m-dice').getAttribute('aria-pressed')})")
    check("sheets: Dice opens the tray on top of the tab bar, the page ends above both, and a second tap puts it away",
          d == {"open": True, "shown": True, "onNav": True, "pressed": "true", "pad": True, "handle": "none"} and d2 == {"shown": "none", "pressed": "false"}, (d, d2))
    await tap(page, '#m-top [data-m="menu"]')
    await tap(page, '#m-menu [data-t="dark-toggle"]')
    dark = await page.evaluate("({dark: document.body.classList.contains('dark'), on: document.body.classList.contains('mplay'), ink: getComputedStyle(document.getElementById('m-top')).backgroundColor})")
    check("sheets: Dark mode from Menu turns the frame dark", dark["dark"] and dark["on"] and dark["ink"] != "rgb(255, 255, 255)", dark)
    await clean(page, errs, "sheets")
    await b.close()


def pdf_facts(pdf: bytes) -> tuple[int, list[bytes]]:
    return len(re.findall(rb"/Type\s*/Page[^s]", pdf)), sorted(set(re.findall(rb"/MediaBox\s*\[([^\]]*)\]", pdf)))


async def t_print(pw):
    counts = {}
    for name, build in (("this build", None), ("2.200.0", prev_file())):
        b, page, errs = await open_char(pw, build=build)
        counts[name] = pdf_facts(await page.pdf(format="Letter", prefer_css_page_size=True))
        if build is None:
            await page.wait_for_timeout(400)
            back = await page.evaluate("({on: document.body.classList.contains('mplay'), mobile: document.documentElement.classList.contains('mobile'), paper: !!window.__ucsPaper})")
            check("print: after the PDF of a phone the frame is back", back == {"on": True, "mobile": True, "paper": False}, back)
            await clean(page, errs, "print, the PDF")
        await b.close()
    check(f"print: the PDF of the sample bard from a phone has the pages of 2.200.0 ({counts['2.200.0'][0]}), on letter landscape", counts["this build"] == counts["2.200.0"] and counts["this build"][0] >= 8
          and [m.split() for m in counts["this build"][1]] == [[b"0", b"0", b"792", b"612"]], counts)

    b, page, errs = await open_char(pw)
    await page.evaluate("window.dispatchEvent(new Event('beforeprint'))")
    await page.emulate_media(media="print")
    s0 = await page.evaluate(STATE)
    for _ in range(5):
        await page.evaluate("(() => { window.dispatchEvent(new Event('focus')); window.dispatchEvent(new Event('resize')); compute(); })()")
        await page.wait_for_timeout(120)
    s1 = await page.evaluate(STATE)
    check("print: beforeprint takes the frame off, and focus, resize and compute change nothing while print media matches",
          s0 == s1 and "mplay" not in s0["body"].split() and "ucs-print" in s0["body"].split() and s0["frame"] == "none,none,none,none,none,none" and s0["vars"] == "" and "mobile" not in s0["html"].split(), (s0, s1))
    await page.emulate_media(media="screen")
    await page.evaluate("(() => { window.dispatchEvent(new Event('afterprint')); window.dispatchEvent(new Event('focus')); })()")
    await page.wait_for_timeout(400)
    s2 = await page.evaluate(STATE)
    check("print: after the print the frame is back", "mplay" in s2["body"].split() and "ucs-print" not in s2["body"].split() and "mobile" in s2["html"].split() and s2["frame"].startswith("block,grid,block"), s2)

    await page.evaluate(SAVE_MOCK)
    await tap(page, '#m-top [data-m="menu"]')
    await tap(page, '#m-menu [data-m="full"]')        # the Save must drop this view too
    await tap(page, '#m-nav [data-m="more"]')
    await tap(page, '#m-more [data-t="btn-savecopy"]')
    await page.wait_for_function("window.__pick.written !== null", timeout=90000)
    w = await page.evaluate(SAVED, FRAME_IDS)
    in_file, in_page = spells_in(await page.evaluate("window.__pick.written")), await page.evaluate("DATA.spells.length")
    check("print: a Save from the phone holds the character, the script and the source data, and no element, class or heading button of the frame",
          in_file == in_page > 0 and w["script"] and w["name"] and not w["ids"] and w["transient"] == 0 and w["tog"] == 0 and w["open"] == 0 and w["roles"] == 0
          and not {"mplay", "mfull", "msheet"} & set(w["body"].split()) and w["live"] == len(FRAME_IDS) and w["mplay"], (w, in_file, in_page))
    await clean(page, errs, "print")
    await b.close()


async def t_text(pw):
    b, page, errs = await open_char(pw, vp=DESK, mobile=False, make=False)
    h = await page.evaluate(HIGHER)
    check(f"text: each of the {h['higher']} spells with a text for higher levels names \"At Higher Levels.\" one time", h["spells"] > 450 and h["higher"] > 150 and h["bad"] == 0, h)
    check("text: a spell text with no label (a homebrew spell) gets the label", h["own"] == "At Higher Levels. The damage increases by 1d6.", h["own"])
    check("text: no page error", not errs, errs[:2])
    await b.close()


async def t_desk(pw):
    snaps = {}
    for name, build in (("new", None), ("old", prev_file())):
        b, page, errs = await open_char(pw, build=build, vp=DESK, mobile=False)
        snaps[name] = await page.evaluate(DESK_SNAP)
        if build is None:
            await page.evaluate("document.getElementById('hp-delta').value = '7'")
            await page.locator("#hp-damage").click()
            await page.wait_for_timeout(150)
            line = await page.evaluate("document.getElementById('status').textContent")
            check("desk: the damage line stays on the status line at a desk too", line.startswith("Took 7 damage"), line)
            chip = await page.evaluate("""(() => { setConcentration('Faerie Fire'); const c = document.querySelector('#cond-active .conc-chip'); return c ? {text: c.textContent, noprint: c.classList.contains('noprint'), shown: c.getBoundingClientRect().height > 0} : null; })()""")
            await page.locator("#cond-active .conc-chip [data-concoff]").click()
            await page.wait_for_timeout(200)
            off = await page.evaluate("({conc: concentrationOn(), chip: !!document.querySelector('#cond-active .conc-chip'), bar: !!document.getElementById('undo-bar')})")
            check("desk: concentration shows as a chip in the Conditions box, which stays off paper, and its ✕ ends it with an Undo",
                  bool(chip) and chip["text"].startswith("Concentrating: Faerie Fire") and chip["noprint"] and chip["shown"] and off == {"conc": "", "chip": False, "bar": True}, (chip, off))
            check("desk: no page error", not errs, errs[:2])
        await b.close()
    new, old = snaps["new"], snaps["old"]
    keys = sorted(k for k in set(new["data"]) | set(old["data"]) if new["data"].get(k) != old["data"].get(k))
    # 2.214.0 gives the items of a pack the names of the item list ("backpack" is "Backpack" now). That is the one permitted difference.
    packed = [k for k in keys if k.startswith("invname-") and str(new["data"].get(k, "")).lower() == str(old["data"].get(k, "")).lower() and str(new["data"][k])[:1].isupper()]
    keys = [k for k in keys if k not in packed]
    # 2.218.0: the builder disables Strixhaven for a new character and records that it applied the defaults. Those are the other permitted differences.
    strix = "srcDefRev" in keys and sorted(new["data"].get("disabledSources") or []) == sorted((old["data"].get("disabledSources") or []) + ["Strixhaven: A Curriculum of Chaos"])
    check("desk: the builder disables Strixhaven for the new character, and no other book differs from 2.200.0", strix, [new["data"].get("srcDefRev"), len(new["data"].get("disabledSources") or []), len(old["data"].get("disabledSources") or [])])
    keys = [k for k in keys if k not in ("srcDefRev", "disabledSources")]
    check("desk: the character that the builder makes is the same as in 2.200.0, field for field (pack items differ only in capital letters)", len(new["data"]) > 100 and not keys and len(packed) >= 8, [keys[:12], [(old["data"].get(k), new["data"].get(k)) for k in keys[:4]], len(packed)])
    moved = sorted(k for k in set(new["rects"]) | set(old["rects"]) if new["rects"].get(k) != old["rects"].get(k))
    check(f"desk: each of the {len(new['rects'])} elements with an id on the Core tab is where 2.200.0 has it, and the page is as high ({new['h']} px)", len(new["rects"]) > 100 and not moved and new["h"] == old["h"],
          [(k, old["rects"].get(k), new["rects"].get(k)) for k in moved[:6]] + [old["h"], new["h"]])
    check("desk: the Action Economy box is the same, with no spell in it, and the frame is off", new["econ"] == old["econ"] and "Healing Word" not in new["econ"] and bool(new["econ"]) and not new["mplay"] and new["top"] in ("none", "absent") and new["ucs"],
          (new["econ"][:200], old["econ"][:200], new["mplay"], new["top"]))


async def other_engine(pw, name, **how):
    """The frame, the targets, two rolls, the hit point panel, a cast and the tabs in one more browser engine."""
    b, page, errs = await open_char(pw, engine=name, **how)
    await page.evaluate(ROLLS)
    s = await page.evaluate(FRAME)
    check(f"{name}: the frame is on, the stats are the sheet's own, and nothing overflows sideways", s["on"] and s["active"] and s["over"] <= 0 and s["stats"] == {"hp": "31/38 +5", "ac": "14", "init": "+4", "speed": "30 ft", "dc": "15"} and s["navBottom"] == 0, s)
    rows = await page.evaluate(TARGETS, FRAME_BUTTONS)
    check(f"{name}: each of the {len(rows)} targets takes the tap in 44 px", len(rows) > 80 and not small_targets(rows), small_targets(rows))
    await tap(page, '#m-stats [data-m="init"]', 300)
    await tap(page, '#m-play [data-t="savetot-dex"]', 300)
    rolls = await page.evaluate("window.__rolls.map(r => [r.label, r.mod])")
    check(f"{name}: a tap on Initiative and on the Dexterity save rolls each", rolls == [["Initiative", 4], ["Dexterity save", 6]], rolls)
    await tap(page, '#m-stats [data-m="hp"]')
    focus = await page.evaluate("document.activeElement.id")
    await page.fill("#m-hp-amt", "7")
    await tap(page, '#m-hp [data-m="hpdmg"]')
    n = await page.evaluate(NUMS)
    check(f"{name}: the hit point panel takes the cursor, and 7 damage leaves 29 with the line under the top bar", focus == "m-hp-amt" and n["cur"] == "29" and n["tmp"] == "" and n["toast"].startswith("Took 7 damage"), (focus, n))
    await tap(page, '#m-play .m-act-h:has-text("Healing Word")')
    await tap(page, '#m-play [data-m="cast"]')
    pop = await page.evaluate("(() => { const p = document.getElementById('cast-pop'); if (!p) return null; const a = p.getBoundingClientRect(); return a.top >= 0 && a.bottom <= document.getElementById('m-nav').getBoundingClientRect().top + 1; })()")
    await tap(page, '#cast-pop .cast-pop-lvl[data-lvl="1"]')
    n2 = await page.evaluate(NUMS)
    check(f"{name}: Cast opens the level choice on screen, and level 1 uses the slot (2 to 3)", pop is True and n["slot1u"] == 2 and n2["slot1u"] == 3, (pop, n2["slot1u"]))
    await tap(page, '#m-nav [data-p="spells"]')
    await tap(page, '#m-nav [data-m="more"]')
    more = await page.evaluate("!document.getElementById('m-more').hidden")
    await page.keyboard.press("Escape")
    check(f"{name}: the Spells tab and More open", more and await page.evaluate("document.querySelector('.sheet > .page.active').dataset.page") == "spells", more)
    await clean(page, errs, name)
    await b.close()


async def t_webkit(pw):
    await other_engine(pw, "webkit", device="iPhone 13")


async def t_firefox(pw):
    await other_engine(pw, "firefox")


async def t_control(pw):
    """2.200.0 on the same phone. Each line says that a check of this file can fail."""
    b, page, errs = await open_char(pw, build=prev_file())
    await page.evaluate(ROLLS)
    s = await page.evaluate("({top: !!document.getElementById('m-top'), mplay: document.body.classList.contains('mplay'), bar: getComputedStyle(document.querySelector('.toolbar')).display, conc: typeof concentrationOn, roles: document.querySelectorAll('#page-core [role=\"button\"]').length})")
    check("control: 2.200.0 has no frame and no record of concentration, and its card headings have the role of a button", s["top"] is False and not s["mplay"] and s["bar"] != "none" and s["conc"] == "undefined" and s["roles"] >= 9, s)
    r = await page.evaluate(REACH)
    w = r["where"]
    far = {k: (v["taps"], v["screens"]) for k, v in w.items() if v and (v["taps"] > 1 or v["screens"] > 1.0)}
    check(f"control: in 2.200.0 Armor Class, the Dexterity save, the attack, the uses and the damage field are each more than 1 screen down ({ {k: v[1] for k, v in far.items()} })",
          not r["frame"] and {"ac", "save", "hit", "dmg", "uses", "hp"} <= set(far) and min(v[1] for v in far.values()) >= 2.0, w)
    await page.evaluate("document.getElementById('hp-delta').value = '7'")
    await page.evaluate("document.getElementById('hp-damage').click()")
    await page.wait_for_timeout(150)
    line = await page.evaluate("document.getElementById('status').textContent")
    check("control: in 2.200.0 \"Saved\" replaces the damage line at once", line == "Saved", line)
    await page.evaluate("showPage('spells')")
    word = await page.evaluate(MARK_CAST, "Dancing Lights")
    check("control: in 2.200.0 a cantrip with concentration has no button", word == "no button", word)
    h = await page.evaluate(HIGHER)
    check(f"control: in 2.200.0 each of the {h['higher']} spell texts for higher levels has the label two times", h["higher"] > 150 and h["bad"] == h["higher"] and h["own"] is None, h)
    econ = await page.evaluate("document.getElementById('action-econ').textContent")
    check("control: 2.200.0 lists no spell under Bonus Action", "Bardic Inspiration" in econ and "Healing Word" not in econ, econ[:200])
    await b.close()


TESTS = {"frame": t_frame, "reach": t_reach, "taps": t_taps, "conc": t_conc, "spells": t_spells, "jump": t_jump, "sheets": t_sheets, "print": t_print, "text": t_text, "desk": t_desk, "webkit": t_webkit, "firefox": t_firefox, "control": t_control}


async def main():
    names = [a for a in sys.argv[1:] if a in TESTS] or list(TESTS)
    async with async_playwright() as pw:
        for n in names:
            print(f"--- {n}")
            try:
                await TESTS[n](pw)
            except Exception as e:   # noqa: BLE001 - one part that stops must not hide the result of the others
                traceback.print_exc(limit=4)
                check(f"{n}: ran to completion", False, repr(e)[:300])
    print("FAILED: " + str(len(fails)) if fails else "all passed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    asyncio.run(main())
