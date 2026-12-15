"""Speed and size numbers of a build or of a saved copy, for a comparison before and after a change. It asserts nothing.

It loads the page headless in a scratch browser profile and prints:
  load     seconds to the end of init (first open, reopen, reopen with the CPU 4 times slower), the large JSON passes,
           and the functions that hold the most time in a reopen
  compute  milliseconds for one recompute of each character, and the functions that hold the most time
  save     milliseconds for the Save file, its size, and what the megabytes are (sources, portraits, per-book copies)
  block    the data block as a file gets it (plans/save-file-one-copy.md): its size in the plain form and in the two
           smaller forms, and milliseconds for the write (JSON text, pack, gzip, the writer with its check) and for the
           read (form G two times: with the gzip reader of the browser, as a load reads it, and with fflate)
A saved copy is copied to a temporary folder first, so the original file gets no write. A recompute runs on each
keystroke in each field, so the compute line is the typing delay.

The times move with the load of the machine (a run at a load average of 10 was 1.6 times slower than a run at 3), so
the first line prints the load average. Compare two runs that you made one after the other. The sizes do not move.

Usage: python3 tests/perf.py [--copy "/path/to/a saved sheet.html"] [--all] [--no-save]
       (SHEET_COPY in the environment works as --copy; --all measures each character of the roster, not only the open one;
       --no-save skips the save line and the block line)"""
import argparse
import asyncio
import os
import shutil
import statistics
import tempfile
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
READY = "(() => { try { return _initDone === true } catch (e) { return false } })()"
BIG = 400000   # a JSON pass over more characters than this is a "large" pass

INIT = r"""(() => { window.__big = []; const P = JSON.parse, S = JSON.stringify;
  JSON.parse = function (t, r) { if (typeof t !== 'string' || t.length < %d) return P.call(JSON, t, r);
    const a = performance.now(), v = P.call(JSON, t, r); window.__big.push([t.length, performance.now() - a]); return v; };
  JSON.stringify = function (v, r, s) { const a = performance.now(), o = S.call(JSON, v, r, s);
    if (typeof o === 'string' && o.length >= %d) window.__big.push([o.length, performance.now() - a]); return o; };
  const iv = setInterval(() => { try { if (_initDone === true) { window.__tInit = performance.now(); clearInterval(iv); } } catch (e) {} }, 1);
})();""" % (BIG, BIG)

COMPUTE = """() => { const ts = []; for (let i = 0; i < 40; i++) { const a = performance.now(); compute(); ts.push(performance.now() - a); }
  ts.sort((a, b) => a - b); return ts[20]; }"""

SAVE = """async () => { window.__big.length = 0; const a = performance.now(), b = await buildSheetHtml(), ms = performance.now() - a, doc = b.html;
  const passes = window.__big.slice();
  const isl = id => { const i = doc.indexOf('id="' + id + '"'), s = doc.indexOf('>', i) + 1; return i < 0 ? '' : doc.slice(s, doc.indexOf('</scr' + 'ipt>', s)); };
  const held = JSON.parse(isl('source-data') || 'null'), form = held && typeof held.$z === 'string' ? 'G' : held && Array.isArray(held.$t) ? 'S' : 'plain';
  const sd = (typeof unpackBlock === 'function' ? unpackBlock(held) : held) || {}, ros = JSON.parse(isl('embedded-roster') || 'null') || {chars: []};
  const size = v => v == null ? 0 : JSON.stringify(v).length;
  let portraits = 0; (ros.chars || []).forEach(c => { if (c.portrait && c.portrait.data) portraits += c.portrait.data.length; });
  const open = (typeof portraitData !== 'undefined' && portraitData && portraitData.data) ? portraitData.data : null;
  let copies = 0; if (open) { const n = open.slice(open.indexOf(',') + 1, open.indexOf(',') + 400); for (let i = doc.indexOf(n); i >= 0; i = doc.indexOf(n, i + 1)) copies++; }
  return {ms, html: doc.length, source: isl('source-data').length, form, plain: size(sd), roster: isl('embedded-roster').length, sources: size(sd.sources),
    raw: size((sd._meta || {}).raw), portraits, copies, chars: b.count, passes}; }"""

# The write and the read of the data block, each as the median of five runs. null for a build with no writer of the smaller form.
BLOCK = """async () => { if (typeof packBlock !== 'function' || typeof blockText !== 'function') return null;
  const data = readBlock(document.getElementById('source-data')), gz = typeof gzipBlock === 'function';
  const med = async f => { const ts = []; let out; for (let i = 0; i < 5; i++) { const a = performance.now(); out = await f(); ts.push(performance.now() - a); } ts.sort((x, y) => x - y); return [ts[2], out]; };
  const [tPlain, plain] = await med(() => JSON.stringify(data)), [tPack, packed] = await med(() => packBlock(data)), [tText, text] = await med(() => blockText(data));
  const [tGzip, zipped] = gz && packed ? await med(() => gzipBlock(packed)) : [0, ''];
  const [tRead] = await med(() => JSON.parse(plain)), [tSmall] = await med(() => unpackBlock(JSON.parse(packed || plain))), [tZipped] = zipped ? await med(() => unpackBlock(JSON.parse(zipped))) : [0];
  const [tLoad] = zipped && typeof gunzipBlock === 'function' ? await med(async () => unpackBlock(await gunzipBlock(JSON.parse(zipped)))) : [0];
  return {plain: plain.length, small: (packed || '').length, zipped: zipped.length, wrote: text === plain ? 'plain' : text === packed ? 'S' : text.startsWith('{"$z":') ? 'G' : 'other',
    tPlain, tPack, tGzip, tText, tRead, tSmall, tZipped, tLoad}; }"""


def top_self(profile, n=3, as_ms=False):
    """The n functions with the most self time in a CPU profile, as 'name percent' or as 'name ms'."""
    nodes = {x["id"]: x["callFrame"]["functionName"] or "(anonymous)" for x in profile["nodes"]}
    t = {}
    for sid, d in zip(profile["samples"], profile["timeDeltas"], strict=False):
        t[nodes[sid]] = t.get(nodes[sid], 0) + d
    skip = {"(idle)", "(program)", "(garbage collector)", "evaluate", "(anonymous)"}
    total = sum(t.values()) or 1
    rows = sorted(((v, k) for k, v in t.items() if k not in skip), reverse=True)[:n]
    return ", ".join(f"{k} {v / 1000:.0f} ms" if as_ms else f"{k} {100 * v / total:.0f}%" for v, k in rows)


async def start_profile(cdp):
    await cdp.send("Profiler.enable")
    await cdp.send("Profiler.setSamplingInterval", {"interval": 100})
    await cdp.send("Profiler.start")


async def open_page(pw, profile, url, rate=1, profiled=False):
    ctx = await pw.chromium.launch_persistent_context(profile, headless=True, args=["--mute-audio"], viewport={"width": 1300, "height": 900})
    page = ctx.pages[0] if ctx.pages else await ctx.new_page()
    await page.add_init_script(INIT)
    cdp = await ctx.new_cdp_session(page)
    if rate > 1:
        await cdp.send("Emulation.setCPUThrottlingRate", {"rate": rate})
    if profiled:
        await start_profile(cdp)
    await page.goto(url, wait_until="commit", timeout=240000)
    await page.wait_for_function("window.__tInit > 0", timeout=240000, polling=50)
    return ctx, page, cdp


async def load_seconds(pw, profile, url, rate=1):
    ctx, page, _ = await open_page(pw, profile, url, rate)
    t = await page.evaluate("window.__tInit") / 1000
    await page.wait_for_timeout(1500)
    passes = await page.evaluate("window.__big.slice()")
    await ctx.close()
    return t, passes


def block_text(r):
    gzip, zipped = (f", gzip {r['tGzip']:.0f} ms", f", form G {r['tLoad']:.0f} ms at a load and {r['tZipped']:.0f} ms with fflate") if r["zipped"] else ("", "")
    return (f"write: JSON text {r['tPlain']:.0f} ms, pack {r['tPack']:.0f} ms{gzip}, the writer with its check {r['tText']:.0f} ms | "
            f"read: plain {r['tRead']:.0f} ms, form S {r['tSmall']:.0f} ms{zipped}")


def pass_text(passes):
    return f"{len(passes)} large JSON passes, {sum(p[0] for p in passes) / 1e6:.1f} M characters, {sum(p[1] for p in passes):.0f} ms"


async def run(args):
    src = Path(args.copy).expanduser() if args.copy else ROOT / "index.html"
    with tempfile.TemporaryDirectory() as tmp:
        page_file = Path(tmp) / "sheet.html"
        shutil.copy(src, page_file)
        profile, url = str(Path(tmp) / "profile"), page_file.as_uri()
        print(f"file     {src.stat().st_size / 1e6:.1f} MB ({'saved copy' if args.copy else 'this build, blank sheet'}) | machine load average {os.getloadavg()[0]:.1f}")
        async with async_playwright() as pw:
            first, _ = await load_seconds(pw, profile, url)
            again = [await load_seconds(pw, profile, url) for _ in range(3)]
            slow, _ = await load_seconds(pw, profile, url, 4)
            print(f"load     first open {first:.2f} s | reopen {statistics.median(t for t, _ in again):.2f} s | reopen, CPU 4 times slower {slow:.2f} s | {pass_text(again[0][1])}")
            ctx, page, cdp = await open_page(pw, profile, url, profiled=True)
            print(f"         most self time in a profiled reopen: {top_self((await cdp.send('Profiler.stop'))['profile'], 5, as_ms=True)}")
            await ctx.close()

            ctx, page, cdp = await open_page(pw, profile, url)
            slots = await page.evaluate("characterSlots().map(s => s.slot)") if args.all else [""]
            await ctx.close()
            for n, slot in enumerate(slots):
                ctx, page, cdp = await open_page(pw, profile, url + ("#slot=" + slot if slot else ""))
                await page.wait_for_timeout(800)
                await page.evaluate("_suppressSave = true")   # a measurement must not write the character
                who = await page.evaluate("document.getElementById('classlevel').value || '(blank)'")
                await start_profile(cdp)
                ms = await page.evaluate(COMPUTE)
                prof = (await cdp.send("Profiler.stop"))["profile"]
                await cdp.send("Emulation.setCPUThrottlingRate", {"rate": 4})
                ms4 = await page.evaluate(COMPUTE)
                print(f"compute  {n:2} {who[:36]:36} {ms:5.1f} ms | CPU 4 times slower {ms4:5.1f} ms | most self time: {top_self(prof)}")
                await ctx.close()

            if not args.no_save:
                ctx, page, _ = await open_page(pw, profile, url)
                await page.wait_for_timeout(1500)
                r = await page.evaluate(SAVE)
                await ctx.close()
                mb = lambda v: f"{v / 1e6:.1f} MB"   # noqa: E731 - a one-line formatter for the two prints below
                print(f"save     {r['ms']:.0f} ms | file {mb(r['html'])} for {r['chars']} characters | {pass_text(r['passes'])}")
                print(f"         source data {mb(r['source'])} in form {r['form']} ({mb(r['plain'])} as plain text: derived sources index {mb(r['sources'])}, per-book copies {mb(r['raw'])}) | "
                      f"roster {mb(r['roster'])} (portraits {mb(r['portraits'])}) | copies of the open portrait in the file: {r['copies']}")
                ctx, page, cdp = await open_page(pw, profile, url)
                await page.wait_for_timeout(1500)
                r = await page.evaluate(BLOCK)
                if r is None:
                    print("block    this build has no writer of the smaller form")
                else:
                    await cdp.send("Emulation.setCPUThrottlingRate", {"rate": 4})
                    r4 = await page.evaluate(BLOCK)
                    zipped = f", form G {r['zipped'] / 1e6:.2f} MB" if r["zipped"] else ""
                    print(f"block    plain {r['plain'] / 1e6:.2f} MB, form S {r['small'] / 1e6:.2f} MB{zipped}, and a file gets form {r['wrote']} | {block_text(r)}")
                    print(f"         CPU 4 times slower | {block_text(r4)}")
                await ctx.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Speed and size numbers of a build or of a saved copy.")
    ap.add_argument("--copy", default=os.environ.get("SHEET_COPY"), help="a saved sheet to measure in place of this build")
    ap.add_argument("--all", action="store_true", help="measure each character of the roster")
    ap.add_argument("--no-save", action="store_true", help="skip the Save file measurement")
    asyncio.run(run(ap.parse_args()))
