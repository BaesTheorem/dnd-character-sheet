# A smaller data block in a saved file

Row 7 of the 2026-12-14 audit. This is a plan with measurements, and the record of what is built. It changes the form of the data block in the files that the sheet writes. The decision for all three releases came on 2026-12-14. Releases A (2.201.1), B (2.202.0) and C (2.203.0) are built.

## Why

The data block (`#source-data`) holds each book two times. The top-level lists are the merged data that the sheet uses. `_meta.raw` holds the lists of each book again, so that a player can disable or remove one book and the sheet can merge the rest again.

Sizes at 2.199.1:

| File | Size | The block in it |
|---|---|---|
| Published `index.html` | 19.7 MB | 14.89 MB, of which `_meta.raw` is 7.80 MB (52 books) |
| Save of a blank sheet | 20.0 MB | 14.89 MB |
| Save of a library with 13 characters | 23.4 MB | 15.56 MB, of which 0.66 MB is homebrew |

The download from the site is small already: the site sends gzip, and the block is 3.4 MB in that form. The cost is in each saved file: its size on the disk and in a synced folder.

## What the two copies share

One of the two copies cannot go, because they are not equal:

| Entries of the books | Count | Size |
|---|---|---|
| Equal to the merged entry of the same name | 4,914 | 4.29 MB |
| Same name, other content (the merge changed the entry) | 860 | 1.55 MB |
| No merged entry of that name (the merge builds the list in another shape) | 9,384 | 1.93 MB |

The long text is what they share. 10,124 strings of 40 characters or more occur more than one time, at 29,997 places.

## Options

Each row is measured on the published block and on a Save of the 13-character library. Times are medians of five runs in headless Chromium on the development laptop, and in parentheses with the CPU 4 times slower. The laptop did other work during the runs (load average 3 to 4), so compare the rows with each other and do not read one number alone.

| Option | Published block | Library Save | Read | Write |
|---|---|---|---|---|
| Plain (today) | 14.89 MB | 23.4 MB | parse 35 ms (127 ms) | stringify 28 ms (126 ms) |
| S: a table of the long strings | 9.79 MB | 18.1 MB | parse 21 ms, unpack 6 ms (87 ms, 24 ms) | pack 63 ms (264 ms) |
| E: a reference in place of an equal entry | 10.66 MB | not measured | not measured | not measured |
| G: gzip and base64 of the plain block | 4.53 MB | 12.9 MB | gunzip 123 ms (483 ms), then the parse | stringify, then gzip 263 ms (1,025 ms) |
| S, then G | 2.86 MB | 11.0 MB | gunzip 61 ms (230 ms), then the read of S | pack, then gzip 161 ms (656 ms) |

A blank sheet goes from 20.0 MB to approximately 14.9 MB with S and to approximately 8.0 MB with S, then G.

- S stores each string of 40 characters or more that occurs more than one time in a table, one time, and puts a short token at each of its places. The reader puts the strings back. The result is equal to the plain block, character for character (checked in Python and in the page, for the published block and for the library with homebrew). The read is faster than today, because the parser has less text. After the read, the two copies share one string in memory, where today they are two.
- E must know the shape of each list, and a reference from a book entry to a merged entry can point at nothing after a merge that an older build did (a homebrew entry with the name of a book entry). S needs no knowledge of the lists.
- G is the smallest. The gunzip times in the table are for a synchronous reader in JavaScript ([fflate](https://github.com/101arrowz/fflate), MIT, newest release 0.8.4 of 2026-12-07, measured with 0.8.2, 33 kB for the full build). The browser's own `DecompressionStream` is two times faster (31 ms against 61 ms for S, then G), but it is asynchronous, four readers of the block are synchronous today, and it is absent before Safari 16.4 (2023-03-27) and Firefox 113 (2023-05-09), by MDN's compatibility data. With fflate as the reader, no reader changes to asynchronous and no browser is shut out. The write uses the browser's `CompressionStream` where it exists (the Save is asynchronous already) and `fflate.gzipSync` where it does not (356 ms, 1,424 ms slowed).

## The constraint that decides where a smaller form can go

An older copy updates itself with its own code. `updateApp` gets the published `index.html`, and `mergeUpdatedSources(shipped, user)` of the OLD build reads `shipped._meta.dataVersion` and the top-level lists of the published block.

Checked in the page of two old builds, 2.171.0 and 2.198.2. Each one's own `mergeUpdatedSources` got its own data and a published block that was one data version newer and held one more spell. From the plain form it took the spell and the new data version. From the form `{"$t": …, "$d": …}` it read no data version, kept its own 510 spells, and gave no error. An old copy would thus stay on its old books at each update, with no message.

Thus:

1. The block in the published `index.html` keeps its plain form in each release, with no end date. A test must hold that.
2. A smaller form can exist only in a file that a build with the reader wrote: a Save, the file that an update writes, the export of one character, a blank sheet download.
3. The copy in localStorage (`SOURCES_KEY`) stays plain.
4. The reader ships before the writer. If the writer release is taken back, the release before it still opens the files that the writer made.

## Design

- Form S: `{"$t": [strings], "$d": the block}`. In `$d` a token is a string that starts with U+0001, followed by the index into `$t` in base 36. JSON writes that character as `\u0001`, so the file holds no control character. A real string that starts with U+0001 gets one more U+0001 in front. No string of the block starts with that character today. Keys are never tokens.
- Form G: `{"$z": "base64 of the gzip of the text of form S"}`.
- A plain block has no `$t` and no `$z`, so the reader can tell the three forms apart.
- `unpackBlock(obj)` returns `obj` when it is plain. For form G it reads the text back first. For form S it replaces the tokens in `$d` in place and returns `$d`. `readBlock(el)` is `unpackBlock(JSON.parse(el.textContent))`.
- Nine places parse the block today, and each one calls `readBlock`: `init`, `reloadSourcesFromStorage`, `clearLoadedBooks`, `awBakedText`, `bakedTextMap`, `bakeAllInto` (the homebrew of the file), `loadMissingBook`, the repair of the Ancestral Weapons text, and the hosted update. The last three read the published file, which is plain. They go through the same function so that one form of call exists.
- `awBakedText` and `bakedTextMap` read one small map of the block. With form G each call costs a gunzip, so they keep the map after the first read.
- Two places write the block: `bakeSourceData` (the export of one character and the blank sheet) and `bakeAllInto` (Save and Update). Each one writes `packBlock(data)`.
- `tests/edlib.py` gets `read_block(html)` for the Python tools and tests that read a saved file. The tools that write the published block (`build-data.py`, the Ancestral Weapons extractors) do not change.
- fflate goes into the page as vendored code, with its license in the credits and the README.

## Releases

1. Release A, no visible change: the reader of the three forms at the nine places, `edlib.read_block`, and the tests of the reader. Nothing writes a new form.
2. Release B: the two writers write form S. The release note gives the measured sizes.
3. Release C: the two writers write form G. Against today, the write of the block takes 0.2 s more on the laptop and approximately 0.8 s more with the CPU 4 times slower.

B and C are separate so that a fault of the string table shows before gzip makes the block unreadable to the eye. Each of the two can be the last one.

## Tests

A new part `pack` in `tests/test_savefile.py`. Each check of a writer release must fail on release A.

- The pack and the unpack give the published block back, character for character. The same for a library with homebrew, and the same through gzip.
- A string that starts with U+0001 comes back unchanged.
- A Save holds the new form. The file opens with the same books, and each list is equal to the list before the Save.
- Each of the nine readers works on a saved file: the Ancestral Weapons text, the condition text, a book that is removed and loaded again, a missing book.
- A copy with the new form updates from a newer build, and the result opens.
- A 2.171.0 copy and a 2.199.1 copy update from the working tree (the seam of `tests/test_textfix.py`). The published block is plain, so this is the check that older copies see no change.
- Guard: the block of `index.html` in the repository has no `$t` and no `$z`. The pre-commit hook refuses a commit that fails this.
- Rollback: a file that release B or C wrote opens in release A.
- A browser without `CompressionStream` (the function removed in an init script) writes form G through fflate, and the file opens.
- `tests/perf.py` prints the size of the block and the time of the pack, of the gzip and of the read.

## What does not change

The published file and its size, the copy in localStorage, the book files of "Export books as JSON", the characters, and the update of an older copy.

## Rejected

- `_meta.raw` as the only copy: the two copies differ in 860 entries, and the merged `itemText` holds more than the books.
- E, for the two reasons above.
- A smaller form in the published file, because of the constraint above.
- `DecompressionStream` as the only reader of form G: four readers would change to asynchronous, and a file from a new browser would not open on an iPad from before 2023.

## Risk

- A rollback to a release before A, after B shipped, leaves saved files that open with no books. The rule is: no rollback past A.
- The pack and the gzip run on each Save. The table gives their time.
- Form G is not text. A search in a saved file with a text tool finds no spell name, and a look at the file shows base64.
- A tool outside this repository that reads the block of a saved file would need the reader. None is known. The integrations read characters only.

## Release A as built (2.201.1, 2026-12-15)

- The reader is `unpackBlock` and `readBlock`, before `bakeSourceData` in the page. Ten places call `readBlock`, not nine: `bakeAllInto` reads the block of its document at two places.
- `awBakedText` and `bakedTextMap` kept their map before this release, and `init` fills both maps from its one read of the block. That part of the design needed no change.
- fflate 0.8.4 is in the page as vendored code: the UMD build of the npm package, 34,293 bytes, with the MIT license text in a comment. A function around it hides `module`, `exports` and `define`, so the build sets `window.fflate` in each context. The package file had the checksum that the npm registry gives. A search of the file found no `fetch`, `XMLHttpRequest`, `WebSocket`, `eval` or `Function(`. Its asynchronous functions start a `Worker`, and the sheet calls none of them.
- `tests/edlib.py` has `read_block`, `unpack_block`, `block_form`, `pack_block` and `with_block`. `pack_block` writes the two smaller forms in Python. The tests give its files to the reader of the page, so the reader has a writer that is not the page's own.
- `tests/plain_block.sh` is the guard. `.githooks/pre-commit` calls it before the stamps, and it is the one check of the hook that stops a commit.
- The part `pack` of `tests/test_savefile.py` has 26 checks. The page reads each form to the text of the plain block (SHA-256 in Chromium, the length and two sums in WebKit and Firefox). Each reader of the open file works from each form. A file in form G with no Ancestral Weapons text gets the text of the published file, and "Load the missing book" works in it. A copy in each smaller form updates from a newer build. A 2.199.1 copy updates from this build with its own code, and its new file holds the plain block. The part fails on 2.201.0, and one of its checks shows the cause: 2.201.0 opens a file in form S with no spell.
- Sizes in that test: the block is 14.89 MB. A copy of the build is 19.8 MB with the plain block, 14.7 MB with form S and 7.8 MB with form G.
- Nothing writes a smaller form in this release.

## Release B as built (2.202.0, 2026-12-15)

- Each writer of a file writes form S: `bakeAllInto` (a Save, and the file of an update), the blank sheet download and the export of one character. `packBlock(data)` is the pack, and `blockText(data)` gives the text for a file.
- A change from the design: the block of the open page keeps the plain form. `bakeSourceData` writes it as before and returns its object, and `packFileBlock` puts the smaller form into the clone that becomes a file. Each reader of the open page thus reads what it read before.
- A second change: a writer checks the pack. `blockText` reads the packed text back with `unpackBlock`, which is the reader of a load, and `sameJson` compares the result with the data, value for value. A difference gives the plain text, and so does an error in the pack or in the reader. The block holds the player's homebrew, so a form that does not read back must not be in a file.
- A fault from before this work, found by a probe and fixed here. A file held the JSON text of each data element as it was, and a browser reads a script element as raw text up to the first end tag. A text with `</script>` thus cut the element short. In a character it gave a file with no characters, and in a homebrew source a file with no books. With `<!--` and `<script` in the text too, the load did not end. `scriptSafe` now writes each `<` of the data as its JSON escape, in the data block and in the three character elements of a file. The published block holds no `<`.
- "Import files…" reads its JSON through `unpackBlock`. The data block of another sheet is one of the files that it takes, and from this release on that block can hold a smaller form.
- An older copy writes the file of its update with its own code, so that file holds the plain block. The first Save from the new version writes form S.
- Sizes: a Save of a blank sheet is 15.0 MB, from 20.1 MB (the block: 9.96 MB, from 15.07 MB). A Save of the library with 13 characters is 17.6 MB, from 23.0 MB.
- Times from `tests/perf.py` on the published block: medians of five runs at a load average of 2.6, and in parentheses with the CPU 4 times slower. Write: the JSON text 32 ms (124 ms), the pack 43 ms (188 ms), the pack with its check 93 ms (397 ms). Read: plain 29 ms (113 ms), form S 28 ms (111 ms). A Save of a blank sheet took 354 ms, and 300 ms at 2.201.1 in the next run.
- A Save has 5 passes through the block, and 2.201.1 had 4. The pack writes the data with its tokens and reads the packed text back, and 2.201.1 wrote the plain text one time. The string table is one more text of 3.4 M characters.
- The part `write` of `tests/test_savefile.py` has 16 checks, and 2.201.1 fails each one but "no page error" and "control". A Save, the blank sheet and the export hold form S, and the block of the open page stays plain after each. The Python reader gets the block of the same Save with the plain writer. A pack that puts each string at a wrong place gives a file with the plain block. So does a reader that gives a wrong block or stops, and a pack that stops. A file with the end tag text opens with its character and both texts. A copy with form S updates from a newer build. The same copy also goes back to 2.201.1: the new file holds 2.201.1 with the block in form S, and it opens with each book.
- Not verified: the time and the memory of the pack on a phone. The CPU that is 4 times slower is the only stand-in.

## Release C as built (2.203.0, 2026-12-15)

- Each writer of a file writes form G. `gzipBlock(s)` gives the text of form G for a text of form S. `blockText(data)` is asynchronous now, and `packFileBlock`, the blank sheet download, the export of one character and `bakeAllInto` wait for it.
- The gzip comes from the browser's `CompressionStream`: 150 ms in Chromium, 166 ms in WebKit and 225 ms in Firefox for the published block, where fflate at level 6 took 268, 252 and 352 ms. fflate makes it in a browser with no such class, after an error, and after 8 seconds with no result. Its time stamp is 0, so equal data gives equal bytes.
- A change from the design, after a measurement. The plan measured the gunzip of fflate in Chromium only (61 ms). In WebKit the read of form G with fflate took 176 ms, against 33 ms for form S, and a load of the build in form G took 297 and 292 ms, against 205 and 202 ms in form S. So `init` reads form G with the browser's `DecompressionStream` (`gunzipBlock`), which gives the text of the gzip in 18 ms in WebKit, 32 ms in Chromium and 40 ms in Firefox. That reader is asynchronous. Thus only `init` uses it, and each other reader of the block keeps `unpackBlock` with fflate. A browser with no such class, an error, and 3 seconds with no result give the read to fflate. The plan rejected this class as the only reader, and its two reasons still hold: the synchronous readers, and a browser with no such class (Safari before 16.4, Firefox before 113).
- A second change: the check of the writer has two steps. Before the first wait, `unpackBlock` reads the text of form S back and `sameJson` compares the result with the data, as in 2.202.0. After the gzip, `gunzipText` reads it back with fflate, and the result must be the text of form S, character for character. A difference or an error gives form S. No step after the first wait reads the data. A test changes the data while the gzip runs: the file gets form G with the data from before, and a build whose check reads the data after the wait gives form S there.
- The writer refuses a gzip whose last 4 bytes do not hold the length of its data, before a read: fflate makes its buffer of that length.
- Load, from its start to the end of init, medians of six reopens in two rounds at a load average of 2.7. Chromium: plain 256 and 244 ms, form S 176 and 176 ms, form G 174 and 167 ms. WebKit: 222 and 226 ms, 200 and 199 ms, 168 and 172 ms. Firefox: 232 and 232 ms, 212 and 213 ms, 277 and 285 ms. Firefox is the one engine where form G loads slower than form S, with each of the two readers (286 and 288 ms with fflate).
- Sizes: a Save of a blank sheet is 7.9 MB, from 15.0 MB (the block: 2.86 MB, from 9.96 MB). A Save of the library with 13 characters is 10.5 MB, from 17.6 MB.
- Times from `tests/perf.py` on the published block, at a load average of 4.6, and in parentheses with the CPU 4 times slower. Write: the gzip 168 ms (684 ms), the writer with its two checks 342 ms (1,362 ms). Read of form G: 57 ms (242 ms) at a load, 91 ms (343 ms) with fflate. A Save of a blank sheet took 634 ms, and 379 ms at 2.202.0 in the next run. The writer alone took 336 ms in Chromium, 418 ms in WebKit and 408 ms in Firefox, where the writer of form S took 89, 82 and 108 ms.
- The part `write` of `tests/test_savefile.py` has 22 checks and the part `load` has 6. 2.202.0 fails 18 of the 22 and the 2 new checks of `load`. A Save, the blank sheet and the export hold form G. A gzip that stops, that gives wrong bytes or that ends early gives form S, and so does a read of the gzip that gives a wrong text or that stops. A browser with no stream classes writes form G through fflate and opens the file. A `CompressionStream` that gives no result gives a Save with form G from fflate after 8 seconds. A Save from WebKit and one from Firefox open in Chromium. One load reads the gzip one time with the browser's reader in each of the three engines, and with fflate when that reader is absent, gives no result, gives a text that is not JSON or gives an error. Quick Print Blank Sheet prints from a file in form G. A copy with form G updates from a newer build, and from 2.202.0 and 2.201.1 when the site goes back.
- Five builds with one planted fault each fail their part: no time limit of the read, no fall back of the read, no time limit of the gzip, no check of the gzip, and no check of the length together with a check that reads the data after the wait. Without the check of the gzip, the writer gave a gzip with wrong bytes as the text for a file.
- The full suite found four checks in three other test files that used a file size of more than 10 MB as the sign of a full sheet. They now count the spells in the block of the file with the reader of `tests/edlib.py`. A Save that writes no source data fails each of the four.
- Two ideas gave no gain in a measurement. A start of the gzip read before the storage opens: Chromium and Firefox gained 3 to 15 ms and WebKit lost 4 to 8 ms, which is inside the spread of the runs. `Response.json()` in place of the text and its parse: no difference in the three engines.
- Not verified: Safari itself, and a phone. The WebKit of the tests is the Playwright build on macOS, and the CPU that is 4 times slower is the only stand-in for a phone.
