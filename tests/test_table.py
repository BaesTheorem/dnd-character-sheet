"""Play at the table, areas with no test before the audit of 2026-12-28: the session log, the dice roller and its
log, rolls sent to Beyond20 and to a Discord webhook, and spell scrolls. No request leaves the page: the test
answers each request to discord.com itself.
Usage: python3 tests/test_table.py"""
import asyncio
import json
import sys

import test_choices as tc
from playwright.async_api import async_playwright

HOOK = "https://discord.com/api/webhooks/123456/abc-DEF_token"
ENT = "() => sessionLog.map(s => ({n: s.n, auto: !!s.auto, e: s.entries.map(e => ({...e}))}))"
STATUS = "() => $('status').textContent"

async def main():
    check = tc.check
    async with async_playwright() as pw:
        b = await pw.chromium.launch(); page = await tc.boot(b, tc.ROOT / "index.html"); ev = page.evaluate
        posts = []; codes = [204]
        async def hook(route):
            posts.append(json.loads(route.request.post_data or "{}")); await route.fulfill(status=codes.pop(0) if len(codes) > 1 else codes[0], body="")
        await page.route("https://discord.com/**", hook)
        outside = []; page.on("request", lambda r: outside.append(r.url) if r.url.startswith("http") and "discord.com" not in r.url else None)

        # ---- session log
        await ev("""() => { sessionLog = []; questLog = []; peopleLog = []; $("classlevel").value = "Wizard 5"; $("xp").value = "100"; $("gp").value = "10"; levelMethod = "xp"; compute(); lgRenderNow(); }""")
        await ev("""() => { $("xp-add").value = "250"; addXp(); }"""); s = await ev(ENT)
        check("log: the first award makes a session for today, with one XP entry from 100 to 350", len(s) == 1 and s[0]["auto"] and s[0]["n"] == "1" and [(e["type"], e["from"], e["to"]) for e in s[0]["e"]] == [("xp", 100, 350)], s)
        await ev("""() => { const s = lgCurrentSession(), e = lgAddEntry(s, "combat"); e.enemies = "3 goblins"; e.xp = "150"; lgCommit(true); }""")
        c = await ev("() => { const c = lgOpenCombat(); return c && {open: c.e.open, rounds: c.e.rounds}; }"); check("log: a combat entry in today's session is a live combat in round 1", c == {"open": True, "rounds": "1"}, c)
        await ev("""() => { lgNextRound(); lgNextRound(); lgCombatHp(7, 0); lgCombatHp(5, 3);
          document.dispatchEvent(new CustomEvent("dnd-sheet:roll", {detail:{res:{rt:"Attack", label:"Longsword", total:17, nat:20}}}));
          document.dispatchEvent(new CustomEvent("dnd-sheet:roll", {detail:{res:{rt:"Save", label:"Dex", total:9, nat:null}}})); }""")
        c = await ev("() => { const e = lgOpenCombat().e; return [e.rounds, e.dmg, e.heal, e.rolls.map(r => [r.k, r.label, r.total, r.nat])]; }")
        check("log: the live combat counts rounds, damage and healing, and keeps each roll", c == ["3", "12", "3", [["Attack", "Longsword", 17, 20], ["Save", "Dex", 9, None]]], c)
        second = await ev("""() => { const e = lgAddEntry(lgCurrentSession(), "combat"); return e.open; }"""); check("log: a second combat does not open while one is live", second is False)
        cid = await ev("() => lgOpenCombat().e.id"); await ev("() => lgEndCombat()")
        await ev("""() => document.dispatchEvent(new CustomEvent("dnd-sheet:roll", {detail:{res:{rt:"Attack", label:"Late", total:3}}}))""")
        c = await ev("(id) => { const e = lgFind(id).e; return [e.open, e.tEnd > 0, e.rolls.length, !!lgOpenCombat()]; }", cid); check("log: End closes the combat, and a later roll does not go into it", c == [False, True, 2, False], c)
        await ev("(id) => lgCombatXp(id)", cid); r = await ev("(id) => [$('xp').value, lgFind(id).e.xpAdded, sessionLog[0].entries.filter(e => e.type === 'xp').length]", cid)
        check("log: the XP of a combat goes on the total one time, with no second XP entry", r == ["500", True, 1], r)
        await ev("""() => { const e = lgAddEntry(lgCurrentSession(), "loot"); window.__comma = DATA.itemNames.find(k => /^[A-Z][a-z]+, [A-Z]/.test(k)); e.items = "Dagger ×2, " + window.__comma; e.coins = "30 gp, 5 sp"; lgLootAdd(e.id); window.__loot = e.id; }""")
        inv = await ev("() => [getInvData().filter(r => r.name).map(r => [r.name === window.__comma ? 'COMMA' : r.name, String(r.qty || 1)]), $('gp').value, $('sp').value, lgFind(window.__loot).e.added, window.__comma]")
        check("log: loot goes to the inventory (an item name with a comma stays one item) and the coins to the purse", sorted(inv[0]) == [["COMMA", "1"], ["Dagger", "2"]] and inv[1:4] == ["40", "5", True], inv)
        await ev("""() => { const e = lgAddEntry(lgCurrentSession(), "loot"); e.items = ""; e.coins = "a handful"; lgLootAdd(e.id); window.__none = e.id; }""")
        check("log: loot with no item and no coin amount adds nothing and says so", "Nothing to add" in await ev(STATUS) and not await ev("() => lgFind(window.__none).e.added"), await ev(STATUS))
        await ev("""() => { const s = lgCurrentSession(); let e = lgAddEntry(s, "quest"); e.name = "Find the Crown"; e.status = "new"; lgApplyEntryToTracker(e, s.id);
          e = lgAddEntry(s, "quest"); e.name = "find the crown"; e.status = "done"; lgApplyEntryToTracker(e, s.id);
          e = lgAddEntry(s, "person"); e.name = "Mirelle"; e.attitude = "friendly"; lgApplyEntryToTracker(e, s.id); lgCommit(true); }""")
        t = await ev("() => [questLog.map(q => [q.name, q.status]), peopleLog.map(p => [p.name, p.attitude]), lgMentions(questLog[0].id)]")
        check("log: quest and character entries keep one tracker for each name, with the last status", t == [[["Find the Crown", "done"]], [["Mirelle", "friendly"]], ["1"]], t)
        await ev("""() => { $("hpmax").value = "30"; $("hpcur").value = "12"; $("hd-total").value = "5"; $("hd-used").value = "2"; $("btn-longrest").click(); $("rest-primary").click(); $("rest-primary").click(); if(typeof closePrepOverlay === "function") closePrepOverlay(); }""")
        r = await ev("() => sessionLog[0].entries.filter(e => e.type === 'rest').map(e => [e.kind, e.hpFrom, e.hpTo, e.hdBack])"); check("log: a long rest makes a rest entry with the HP and the Hit Dice", r == [["long", 12, 30, 2]], r)
        d = await ev("() => collect()"); await ev("(d) => { sessionLog = []; questLog = []; peopleLog = []; applyAll(d); }", d); s2 = await ev(ENT)
        check("log: save and load keep the sessions, the entries and the trackers", len(s2) == 1 and len(s2[0]["e"]) == len(await ev("(d) => d.sessionLog[0].entries", d)) >= 8 and await ev("() => questLog.length + peopleLog.length") == 2, [len(s2), len(s2[0]["e"])])
        await ev("() => { showPage('log'); lgRenderNow(); }"); txt = await ev("() => $('page-log').innerText + ' ' + [...$('page-log').querySelectorAll('input, textarea')].map(e => e.value).join(' ')")
        check("log: the page shows the combat, the loot, the quest and the character", all(w in txt for w in ("3 goblins", "Dagger", "Find the Crown", "Mirelle")), txt[:300])
        await ev("() => addSession()"); n = await ev("() => sessionLog.map(s => s.n)"); check("log: a new session gets the next number and goes first", n == ["2", "1"], n)

        # ---- dice
        await ev("""() => { window.__seq = [4, 6, 2, 20, 1, 3, 5]; __diceTest.setRoller(d => { const v = window.__seq.shift(); return Math.min(d, v == null ? 1 : v); });
          window.__rolls = []; document.addEventListener("dnd-sheet:roll", e => window.__rolls.push(e.detail)); const p = DiceRoller.prefs(); p.threeD = false; }""")
        await ev("() => DiceRoller.roll(3, 6)"); r = await ev("() => { const l = __diceTest.last(); return [l.kind, l.rt, l.label, l.total, l.parts[0].rolls.map(x => x.v)]; }")
        check("dice: 3d6 adds the three dice", r == ["dmg", "Manual", "3d6", 12, [4, 6, 2]], r)
        await ev("() => DiceRoller.d20({label:'Longsword', rollType:'Attack', mod:5, advKeys:['attack']})"); r = await ev("() => { const l = __diceTest.last(); return [l.total, l.nat, l.dice.length]; }")
        check("dice: an attack roll adds the modifier and marks a natural 20", r[0] == 25 and r[1] == 20, r)
        await ev("() => DiceRoller.d20({label:'Dex', rollType:'Save', mod:2})"); r = await ev("() => { const l = __diceTest.last(); return [l.total, l.nat]; }"); check("dice: a natural 1 on a save is not marked (only attacks have one)", r == [3, None], r)
        await ev("() => DiceRoller.damage({label:'Longsword', crit:true, parts:[{label:'slashing', type:'slashing', dice:[{n:1, d:8}], mod:3}]})"); r = await ev("() => { const l = __diceTest.last(); return [l.total, l.parts[0].rolls.map(x => x.v), l.label]; }")
        check("dice: a critical hit rolls each damage die two times and adds the modifier one time", r[0] == 3 + 5 + 3 and r[1] == [3, 5] and "critical" in r[2], r)
        ps = await ev("""() => [DiceRoller.parseDamage("1d8+3 slashing, range 30/120; Sneak Attack +2d6"), DiceRoller.parseDamage("1d8 slashing (1d10 versatile)"), DiceRoller.parseDamage("3 bludgeoning"), DiceRoller.parseDamage("reach 10 ft.")]""")
        check("dice: a damage text gives its parts, with no part for a range and no dice for the versatile form",
              [(p["dice"], p["mod"], p["type"]) for p in ps[0]] == [([{"n": 1, "d": 8}], 3, "slashing"), ([{"n": 2, "d": 6}], 0, "")] and ps[0][1]["label"] == "Sneak Attack"
              and [p["dice"] for p in ps[1]] == [[{"n": 1, "d": 8}]] and [(p["dice"], p["mod"]) for p in ps[2]] == [([], 3)] and ps[3] == [], ps)
        lg = await ev("() => DiceRoller.charLog().map(x => [x.k, x.label, x.total])")
        check("dice: the roll log holds each roll, newest first", lg[:4] == [["Damage", "Longsword — critical hit!", 11], ["Save", "Dex", 3], ["Attack", "Longsword", 25], ["Manual", "3d6", 12]], lg[:5])
        d = await ev("() => collect()"); check("dice: the log is saved with the character", [x["total"] for x in d["rollLog"][:4]] == [11, 3, 25, 12], d.get("rollLog", [])[:4])
        await ev("() => DiceRoller.openLog()"); txt = await ev("() => { const m = [...document.querySelectorAll('.modal.open')].pop(); return m ? m.innerText : ''; }")
        check("dice: the log window shows the rolls", "Longsword" in txt and "25" in txt and "3d6" in txt, txt[:200]); await ev("() => document.querySelectorAll('.modal.open').forEach(m => m.classList.remove('open'))")
        check("dice: each roll made one announcement for the integrations", await ev("() => window.__rolls.length") == 4 and await ev("() => window.__rolls[1].res.total") == 25)

        # ---- Beyond20
        await ev("""() => { window.__b20 = []; document.addEventListener("Beyond20_SendMessage", e => window.__b20.push(e.detail[0])); $("charname").value = "Vex"; }""")
        setp = """([id, v]) => { const e = document.getElementById(id); if(e.type === "checkbox") e.checked = v; else e.value = v; e.dispatchEvent(new Event("change", {bubbles:true})); }"""
        await ev(setp, ["intg-b20-on", True]); await ev("() => { window.__seq = [15]; DiceRoller.d20({label:'Stealth', rollType:'Skill', mod:4}); }")
        check("Beyond20: nothing is sent while the extension is absent", await ev("() => window.__b20.length") == 0 and "not detected" in await ev("() => $('intg-b20-status').textContent"))
        await ev("""() => { document.dispatchEvent(new CustomEvent("Beyond20_Loaded")); window.__seq = [15]; DiceRoller.d20({label:'Stealth', rollType:'Skill', mod:4}); }"""); m = await ev("() => window.__b20")
        check("Beyond20: with the extension, a roll goes out as a chat message with the result", len(m) == 1 and m[0]["type"] == "chat-message" and m[0]["character"]["name"] == "Vex" and "Stealth" in m[0]["message"] and "19" in m[0]["message"], m)
        await ev(setp, ["intg-b20-mode", "formula"]); await ev("() => { window.__seq = [15, 2, 3]; DiceRoller.d20({label:'Stealth', rollType:'Skill', mod:-1}); DiceRoller.damage({label:'Fire Bolt', parts:[{label:'fire', type:'fire', dice:[{n:2, d:10}], mod:0}]}); }"); m = await ev("() => window.__b20.slice(1)")
        check("Beyond20: in formula mode, the dice formula goes out and the VTT makes the roll", [(x["type"], x["roll"]) for x in m] == [("custom", "1d20-1"), ("custom", "2d10")], m)
        await ev(setp, ["intg-b20-on", False]); await ev("() => { window.__seq = [9]; DiceRoller.d20({label:'x', mod:0}); }"); check("Beyond20: the switch set to off sends nothing", await ev("() => window.__b20.length") == 3)

        # ---- Discord
        await ev(setp, ["intg-webhook", "https://example.com/hook"]); await ev(setp, ["intg-discord-on", True]); await ev("() => { window.__seq = [9]; DiceRoller.d20({label:'x', mod:0}); }"); await page.wait_for_timeout(300)
        check("Discord: an address that is not a Discord webhook gets no request", posts == [] and outside == [], [posts, outside])
        await ev(setp, ["intg-webhook", HOOK]); await ev(setp, ["intg-discord-name", "Table Bot"])
        await ev("() => { window.__seq = [20]; DiceRoller.d20({label:'Longsword', rollType:'Attack', mod:5, advKeys:['attack']}); }"); await page.wait_for_timeout(400)
        e = posts[0]["embeds"][0] if posts else {}
        check("Discord: a roll is posted with the name, the title, the total and the natural 20", len(posts) == 1 and posts[0]["username"] == "Table Bot" and e.get("title") == "Attack · Longsword" and "**25**" in e.get("description", "") and "Natural 20" in e["description"], posts)
        codes[:] = [429, 204]; await ev("() => { window.__seq = [3]; DiceRoller.d20({label:'Retry', mod:0}); }"); await page.wait_for_timeout(3200)
        check("Discord: a rate-limit answer puts the roll back in the queue, and it goes out again", [p["embeds"][0]["title"] for p in posts[1:]] == ["Roll · Retry", "Roll · Retry"], [p["embeds"][0]["title"] for p in posts])
        await page.wait_for_timeout(1200); n = len(posts); await ev("() => $('intg-discord-test').click()"); await page.wait_for_timeout(400)
        check("Discord: the test button posts one Connected message", len(posts) == n + 1 and posts[-1]["embeds"][0]["title"] == "Connected", posts[-1] if posts else None)
        await page.wait_for_timeout(1200); await ev(setp, ["intg-discord-on", False]); n = len(posts); await ev("() => { window.__seq = [9]; DiceRoller.d20({label:'x', mod:0}); }"); await page.wait_for_timeout(300)
        d = await ev("() => JSON.stringify(collect())"); check("Discord: the switch set to off posts nothing, and the webhook address is not in the character data", len(posts) == n and "abc-DEF_token" not in d)
        check("no request went to a host other than the stand-in", outside == [], outside)

        # ---- spell scrolls
        await ev("""() => { for(let i=0;i<NINV;i++){ $("invname-"+i).value = ""; $("invqty-"+i).value = ""; } charClasses = []; $("classlevel").value = "Fighter 3"; for(let i=0;i<spellSheets;i++) sEl(i, "spellclass").value = ""; compute(); }""")
        name = await ev("""() => { const n = (DATA.itemNames || []).find(k => /^spell scroll/i.test(k) && /magic missile/i.test(k)) || "Spell Scroll (Magic Missile)"; addInvItem(n, 2); compute(); return n; }""")
        sp = await ev("(n) => scrollSpellName(n)", name); q = "(n) => { const r = getInvData().find(r => r.name === n); return r ? String(r.qty) : null; }"
        await ev("(n) => castScroll(n)", name); t = await ev("() => { const m = $('notice-modal'); return m ? m.innerText : ''; }")
        check("scroll: a character with no spellcasting class cannot cast it, and the scroll stays", sp == "Magic Missile" and "no spellcasting class" in t and await ev(q, name) == "2", [sp, t[:120]]); await ev("() => closeNotice()")
        await ev("""() => { sEl(0, "spellclass").value = "Cleric"; }"""); await ev("(n) => castScroll(n)", name); t = await ev("() => { const m = $('notice-modal'); return m ? m.innerText : ''; }")
        check("scroll: a spell that is not on the class list cannot be cast", "spell list" in t and await ev(q, name) == "2", t[:160]); await ev("() => closeNotice()")
        await ev("""() => { sEl(0, "spellclass").value = "Wizard"; window.__seq = [2, 3, 4]; }"""); await ev("(n) => castScroll(n)", name); l = await ev("() => { const l = __diceTest.last(); return [l.label, l.total]; }")
        check("scroll: a wizard casts it, one scroll is used, and the damage is rolled", await ev(q, name) == "1" and not await ev("() => !!$('notice-modal')") and "Magic Missile" in l[0], [await ev(q, name), l])
        st = await ev("(n) => { castScroll(n); castScroll(n); return $('status').textContent; }", name); check("scroll: with none left, a cast says so", await ev(q, name) == "0" and st.startswith("No ") and "left to cast" in st, [await ev(q, name), st])
        check("no page error", page.errs == [], page.errs)
        await b.close()
    print("\n" + ("ALL PASS" if not tc.fails else f"{len(tc.fails)} FAILED"))
    return 1 if tc.fails else 0

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
