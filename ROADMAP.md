# Roadmap

The forward-looking work list for the sheet. Shipped work lives in the in-app changelog; deep design notes for bigger items live in `plans/`. Items here are roughly ordered by intent, not commitment.

## Planned

### Phone layout for play: release 1 SHIPPED 2.169.0 (2026-10-27)
Direction B from the phone audit. Release 1 shipped Search by box name, play cards that start open and remember their state, unarmored AC with a link when no armor is selected, roomier spell names, and own features above the pickers. Release 2 is a stats bar on every tab, a bottom tab bar, one slim top row, and Core in turn order. Spec, evidence and the player test that judges it: `plans/phone-play-layout.md`. A static mockup comes before any release 2 code.

### Integrations with other tables — SHIPPED 2.153.0 (2026-07-28)
Settings → Integrations: Beyond20 live-roll bridge (Roll20 / Foundry VTT / Discord), Discord webhook, Foundry `dnd5e` actor export, and importers for D&D Beyond and character-sheet PDFs (MPMB + the official fillable sheet, read directly via DecompressionStream). Follow-ups if wanted:
- Beyond20's richer roll types (`attack`, `spell-card`) instead of the universal `chat-message`, so a VTT renders a proper attack card rather than a text line.
- Foundry: match items against the dnd5e compendium so class features and item mechanics come across, not just names and numbers.
- D&D Beyond fetch is paste-only in practice (no CORS on their character service). A proxy would fix it but would route character data through a third party — not worth it unasked. Their PDF export is not an option either: it carries no form fields and draws every value as vector outlines, so nothing is readable without OCR.
- Owlbear Rodeo was built and then **removed in 2.156.0**: an extension has to be reachable over the web, and browser storage is per-origin, so an embedded copy could never see the characters in someone's local file. Don't rebuild it without solving that first.
- Fantasy Grounds XML export, if there's ever a table that needs it. Needs one real exported FG 5E character to derive the node structure.

### 3D dice rolling — SHIPPED 2.138.0–2.140.0 (phases A/B/C, 2026-07-22)
All three phases live: roll engine + click wiring + roll log + plain-dice sidebar (2.138.0), 3D physics overlay with instant fallback under Disable animations / reduced motion / no WebGL (2.139.0), materials + color picker (2.140.0). Plan retained at [`plans/3d-dice-rolling.md`](plans/3d-dice-rolling.md) for the architecture notes. Possible follow-ups if asked: orient face digits upright on settle, d100 as paired d10s in 3D, roll-log entries tap-to-reroll. Ships in three phases (roll engine + log first, 3D second, materials third), each leaving the sheet fully working.

### Per-book source loading pipeline (MPMB-style, no server) — consumer shipped 2.132.0
The stripped-file front door is live: an empty `#source-data` shows the sources flag in `mode="load"`, one click opens the native picker, per-book `source-data.json` files merge additively. **Do NOT strip the real `#source-data` until the owner has tested end-to-end and signed off.** Remaining polish once approved:
- Host the 50 per-book JSON files as GitHub Release assets (the community-index equivalent) so recipients of a stripped file have somewhere to download from.
- Decide whether the empty-state flag should also link that download URL.
- 6 adventures have no per-book raw in the shipped bake (Waterdeep DH/DotMM, ToA, IDRotF, WBtW, Kwalish) — they still need a 5etools-server reload to split out.

### Homebrew Studio: authoring forms for classes + monsters
Import already covers all 8 content types (spells/items/feats/races/backgrounds/subclasses/classes/monsters) and creatures gained an in-Studio form in 2.123.0; classes still lack an authoring form (import-only). Full monster combat automation is out of scope (stat blocks are display + Companions-picker only).

### "Recreate existing character" wizard path
Enter final ability scores + max HP directly (for porting a character built elsewhere), parking the unexplained delta in a misc bucket instead of forcing a level-by-level rebuild. Awaiting owner go-ahead.

## Audit of 2026-12-14 (measured at 2.198.1, not built)

The numbers come from `python3 tests/perf.py`, run on this build and on a saved copy that holds 13 characters. Run it again after each item below. A recompute runs on each keystroke. Thus the time of one recompute is the time before a typed character shows.

The times are from a laptop at a load average of 5. At a load average of 10 they were 1.6 times larger, so compare two runs that you made one after the other. The sizes and the pass counts do not move.

### Saved file and Save

- Save writes the derived `sources` index into `#source-data`: 8.0 MB in each saved file. A blank sheet saves at 27.9 MB from a 19.7 MB build. `bakeSourceData` removes the index and `bakeAllInto` does not.
- A file that carries an index from an earlier build loads it as it is. A full rebuild (`reloadAllBooks`, `deleteBook`) then drops each book that the index does not hold. On the saved copy the rebuild removed the two Griffon's Saddlebag books: 1,751 item names and 110 monsters. Repair: remove `sources` in `bakeAllInto`, and make the index again at each load.
- A portrait keeps all the bytes of the picture file that the player selected. The saved copy held 17.2 MB for 10 portraits, and at 1024 px WebP they come to 1.3 MB. This needs a decision first, because "Download portrait" will then give the smaller picture.
- A Save holds the open character's portrait 5 times: the portrait `<img>`, 2 Mini cut-outs, `#embedded-data` and the roster. The first 3 are built again at load.
- A Save makes 8 full JSON passes of the data block (4 parses and 4 stringifies). With 13 characters the large passes use 492 ms of 796 ms.
- `_meta.raw` holds a second copy of each book: 7.8 MB of the 14.9 MB data block. 4.5 MB of that are long strings that the merged lists hold too. With each long string stored one time, the block is 10.5 MB (2.3 MB gzip against 3.4 MB). This changes the data model and the update merge, so it needs a plan first.

### Load

- `_hashStr` hashes the full roster text for `BASE_KEY`. For the 18.3 M characters of the saved copy, the hash uses 120 ms of a 0.64 s reopen. With the CPU 4 times slower it uses 500 ms of 2.87 s. A loop with `Math.imul(h, 33)` gave the same value in 26 ms and 104 ms. The value must not change, because it names the storage partition of the file.
- `init` parses `#source-data` 2 times. The first one is for `condText`, through `bakedTextMap`, because `buildConditionsPanel` runs before the primary parse. It also parses the roster 2 times. The large JSON passes use 115 ms of that reopen, and one parse of each block is sufficient.
- three.js, cannon.js and the dice module use 28 ms of the 70 ms of script evaluation in a load, and the Classic engine script 6 ms more (one trace of the blank build). The page needs them only for a 3D roll or for the Classic theme.

### Recompute

- `awCharItem` copies an Ancestral Weapon through JSON, picture included, 2 times on each `hbActiveItems()` call. The item of the test character is 126,000 characters, and one pass makes 51 of those calls. A character with an AW override uses 14 ms for one pass, and 59 ms with the CPU 4 times slower. A memo that lasts one pass gave 3.8 ms and 17 ms in a test page, with the same sheet output.
- 48 of the 51 calls come from `attuneSet` (13 calls in a pass), `acItemMap` (18) and `spellBonusItemMap` (17). Each of the three makes its table again on each call. `allItemText` copies the 2,061 entries of `DATA.itemText` one time in each pass.
- The other characters use 5 to 7 ms. `renderDefenseChips` holds a quarter to a third of a pass, and approximately half of that is the forced layout in `fitDefenses`.

### Interface

- The edit and delete buttons of a feature card are 14 x 13 px with 4 px between them. The row delete of the inventory is 15 x 12 px. Each delete acts immediately, and there is no undo.
- Phone, first screen: 269 px of 664 hold the toolbar, the rest bar and the tabs. With the update banner and the install hint the number is 475 px. Attacks start 5.1 screens down. Release 2 of the phone plan covers this.
- Phone: the closed dice rail is on the bottom 49 px of the page, and its button hides text.
- Desktop at 1440 x 900: the identity block is 208 px high, the tab bar starts at 747 px and the Attacks card at 833 px.
- axe-core: 18 inputs with no label (the Attacks rows), 2 controls below the contrast limit, and a `select` with no name on the Race step. The "+2" and "+1" of that step print below their own selects, so each one reads as the label of the next select.

### Code

- In the app scripts, ESLint found no undefined name and 18 names that nothing uses: `NSPELLROWS`, `ensureXeqSlot`, `raceIdx`, `rebuildFromRaw`, `ET_FULL`, `ET_ATK`, `etRaceLangs`, `hbSpellCount`, `hbHasContent`, `hbItemCount`, `advFor`, `optfeatByName`, `renderSessionLog`, `_addMergeStats`, `storagePressureCheck`, `skillKeyFor`, and `settleFrames` and `startT` in the dice module. In the CSS, 18 of 846 selector names do not occur as literal text in the markup or the scripts. Some of the 18 are made from parts (`lp-ios-*`, `def-chip-*`), so examine each one before a removal.
- `init` is 1,140 lines. `applyAll` has a cyclomatic complexity of 271 and `compute` of 200.
- The app's own lines (comments and interface text, not the data) hold 869 em dashes. The update banner and the Race step each show one.
- Each commit adds approximately 5 MB of loose git objects. Run `git gc` after a large number of commits. On 2026-12-14 it decreased `.git` from 1.3 GB to 36 MB.

## Backlog (smaller mechanics)

Empty — file new items here. (The 2026-07-17 audit shipped or retired the prior three: Arcane Archer Arcane Shot + Rune Knight rune pickers with save DCs, subclass limited-use resources, rune passives, and Pact of the Talisman shipped in 2.134.0–2.134.3; the `weaponOptions` item was retired because that field doesn't exist in the 5etools schema and Polearm Master was already handled in `FEATURE_ATTACKS`; the natural-weapons/feature-attack-subclasses item had already shipped — Tabaxi/Lizardfolk/etc. bake with structured `naturalWeapons`, and `FEATURE_ATTACKS` covers Soulknife, Armorer, Path of the Beast and more.)

## Shelved (design done, deliberately not building yet)

### Save-in-place (self-overwriting HTML file)
Feasibility confirmed: the File System Access API (`showSaveFilePicker` + `createWritable()` atomic temp-file swap) works from `file://` in Chrome — the TiddlyWiki saver model. Design when picked up: progressive enhancement (Chromium desktop only; the download flow stays as the fallback), a "Save to this file" item in the ☰ menu, reusing the `btn-savecopy` serializer + `stripTransientChrome`. Constraints: the page cannot auto-obtain a handle to its own file (picker once → cache the handle in the file://-origin IndexedDB; Chrome ~122+ can persist it); sanity-check name/size on `handle.getFile()` before writing; BASE_KEY churn per save is safe (baked roster loads regardless of partition). Playwright can't drive the native picker — verify headed or by mocking the handle. Est. 60–80 lines.
