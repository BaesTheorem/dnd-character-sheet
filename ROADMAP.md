# Roadmap

The forward-looking work list for the sheet. Shipped work lives in the in-app changelog; deep design notes for bigger items live in `plans/`. Items here are roughly ordered by intent, not commitment.

## Planned

### Phone layout for play: release 2 SHIPPED 2.201.0 (2026-12-14)
Direction B from the phone audit. Release 1 (2.169.0, 2026-10-27) shipped Search by box name, play cards that start open and remember their state, unarmored AC with a link when no armor is selected, roomier spell names, and own features above the pickers. Release 2 (2.201.0) shipped the play frame for phones: a stats bar and a badge strip on every tab, a bottom tab bar, one slim top row, and a Play page in turn order. Spec, evidence, the as-built notes and the player test that judges it: `plans/phone-play-layout.md`. The static mockup of release 2 is `plans/mockups/phone-core-r2.html`. Still open: the six-task player test on the players' own phones.

### Integrations with other tables: SHIPPED 2.153.0 (2026-07-28)
Settings → Integrations: Beyond20 live-roll bridge (Roll20 / Foundry VTT / Discord), Discord webhook, Foundry `dnd5e` actor export, and importers for D&D Beyond and character-sheet PDFs (MPMB + the official fillable sheet, read directly via DecompressionStream). Follow-ups if wanted:
- Beyond20's richer roll types (`attack`, `spell-card`) instead of the universal `chat-message`, so a VTT renders a proper attack card rather than a text line.
- Foundry: match items against the dnd5e compendium so class features and item mechanics come across, not just names and numbers.
- D&D Beyond fetch is paste-only in practice (no CORS on their character service). A proxy would fix it but would route character data through a third party, which is not worth it unasked. Their PDF export is not an option either: it carries no form fields and draws every value as vector outlines, so nothing is readable without OCR.
- Owlbear Rodeo was built and then **removed in 2.156.0**: an extension has to be reachable over the web, and browser storage is per-origin, so an embedded copy could never see the characters in someone's local file. Don't rebuild it without solving that first.
- Fantasy Grounds XML export, if there's ever a table that needs it. Needs one real exported FG 5E character to derive the node structure.

### 3D dice rolling: SHIPPED 2.138.0 to 2.140.0 (phases A/B/C, 2026-07-22)
All three phases live: roll engine + click wiring + roll log + plain-dice sidebar (2.138.0), 3D physics overlay with instant fallback under Disable animations / reduced motion / no WebGL (2.139.0), materials + color picker (2.140.0). Plan retained at [`plans/3d-dice-rolling.md`](plans/3d-dice-rolling.md) for the architecture notes. Possible follow-ups if asked: orient face digits upright on settle, d100 as paired d10s in 3D, roll-log entries tap-to-reroll. Ships in three phases (roll engine + log first, 3D second, materials third), each leaving the sheet fully working.

### Per-book source loading pipeline (MPMB-style, no server): consumer shipped 2.132.0
The stripped-file front door is live: an empty `#source-data` shows the sources flag in `mode="load"`, one click opens the native picker, per-book `source-data.json` files merge additively. **Do NOT strip the real `#source-data` until the owner has tested end-to-end and signed off.** Remaining polish once approved:
- Host the 50 per-book JSON files as GitHub Release assets (the community-index equivalent) so recipients of a stripped file have somewhere to download from.
- Decide whether the empty-state flag should also link that download URL.
- 6 adventures have no per-book raw in the shipped bake (Waterdeep DH/DotMM, ToA, IDRotF, WBtW, Kwalish). They still need a 5etools-server reload to split out.

### Homebrew Studio: authoring forms for classes + monsters
Import already covers all 8 content types (spells/items/feats/races/backgrounds/subclasses/classes/monsters) and creatures gained an in-Studio form in 2.123.0; classes still lack an authoring form (import-only). Full monster combat automation is out of scope (stat blocks are display + Companions-picker only).

### "Recreate existing character" wizard path
Enter final ability scores + max HP directly (for porting a character built elsewhere), parking the unexplained delta in a misc bucket instead of forcing a level-by-level rebuild. Awaiting owner go-ahead.

## Audit of 2026-12-14 (measured at 2.198.1)

The numbers come from `python3 tests/perf.py`, run on this build and on a saved copy that holds 13 characters. Run it again after each item below. A recompute runs on each keystroke. Thus the time of one recompute is the time before a typed character shows.

The times are from a laptop at a load average of 5. At a load average of 10 they were 1.6 times larger, so compare two runs that you made one after the other. The sizes and the pass counts do not move.

### Built in 2.198.2 (no visible change)

`tests/test_savefile.py` holds a check for each line, and 2.198.1 fails each one. The two columns are 2.198.1 and 2.198.2, measured one after the other on the saved copy of 13 characters after its own Update.

| | 2.198.1 | 2.198.2 |
| --- | --- | --- |
| Save file, blank sheet | 27.9 MB | 20.0 MB |
| Save file, 13 characters | 51.6 MB | 40.6 MB |
| Save, 13 characters | 806 ms, 13 large JSON passes | 429 ms, 9 passes |
| Copies of the open portrait in a Save | 5 | 2 |
| Reopen | 0.73 s (2.98 s with the CPU 4 times slower) | 0.55 s (2.31 s) |
| `_hashStr` in a reopen | 123 ms | 27 ms |
| Parses in a load | data block 2, roster 3 | 1 and 1 |
| Recompute, character with a tuned Ancestral Weapon | 14.5 ms (57.5 ms) | 4.6 ms (18.2 ms) |
| Builds of the homebrew item table in one recompute | 19 to 94 | 1 |

- The Save file has no `sources` index. `migrateToSources` makes the index again at each load and at each rebuild, so a file with an old index keeps its books. On the saved copy the old rebuild lost 868 item names and 110 monsters of books that were on.
- `passMemo` keeps `hbActiveItems`, `attuneSet`, `acItemMap` and `spellBonusItemMap` for one `compute()`. `awCharItem` copies an item with `plainClone`, which shares the strings.
- 17 of the 18 names that nothing used are removed. `_addMergeStats` stays, because the update merge counts into it.
- Not built: `allItemText` copies the 2,061 entries of `DATA.itemText` one time in each recompute (6% of its time). Two characters with the same picture each hold a copy of it in a library file.

### Built in 2.199.0

`tests/test_ux.py` and the `shrink` part of `tests/test_savefile.py` hold a check for each line, and 2.198.2 fails each part. The name checks have an outside judge: `AXE_JS=/path/to/axe.min.js python3 tests/test_ux.py axe` runs axe-core on the same pages and dialogs.

| | 2.198.2 | 2.199.0 |
| --- | --- | --- |
| Save file, 13 characters | 40.6 MB | 23.4 MB |
| The 10 portraits in that file | 17.2 MB | 1.3 MB |
| Delete and edit buttons of a row | 14 x 13 px and 15 x 12 px | 24 x 24 px |
| One-click deletes that offer Undo | none | 13 kinds of row and the portrait |
| axe-core name findings, Classic layout, 13 characters | 3,732 | 0 |
| axe-core name findings, Race step, 133 races | 607 | 0 |
| axe-core name findings, builder and other dialogs | 972 | 0 |

- A portrait is stored at 1024 px on its long side (`shrinkPortrait`, with the flag `fit` on the record). The copy is WebP where the browser can encode it, and JPEG or PNG in Safari. A picture keeps its bytes when it is small, when it is animated, or when the copy is not smaller. A Save, an Update and a character export shrink the pictures that an older build stored. The first Save of the 13 characters took 1.1 s for that, and the second took 0.28 s.
- Undo: `undoPoint` before a delete, `offerUndo` after it. The offer holds the character from before the delete, and `runUndo` loads it only while the sheet is as the delete left it. On the 13 characters, 73 of 76 deletes came back exactly. The other 3 were blank spell rows, which get no offer. The slowest delete took 53 ms and the slowest Undo 122 ms.
- The 24 px buttons of a spell row make the phone Spells page of a caster 0 to 2.2% longer.
- On a phone, the page ends above the dice strip (`--rail-bottom` in the body padding), and a closed strip takes a tap only on its button.

### Built in 2.199.1

Found through the phone mockup, whose sample bard showed advantage on two skills. Three rules looked for the name of a feature as a word in the Features text, and the text of another feature can hold that word.

| Rule | Text that set it off | Wrong result |
| --- | --- | --- |
| Tough | "tough, scaly skin" (Lizardfolk), "tough enough" (Bear totem) | 2 hit points too many for each level |
| Actor | the routine table of the Entertainer background | advantage on Deception and Performance, also in the dice roller |
| Potent Spellcasting | Blessed Strikes names the feature that it replaces | the Wisdom modifier on cantrip damage |

`hasFeatureNamed(name)` now decides: a feat in a slot, a Features block of that name, or a block that gives the feat outright. A character from 2.199.0 gets the correct hit point maximum on load, because the base is computed each pass. `tests/test_named.py` finds each such text in every book (9 today) and puts it on a plain character.

### Built in 2.200.0

Half of the proficiency bonus, and the features that add to initiative. The sheet applied none of these before.

| Rule | Source | What the sheet adds |
| --- | --- | --- |
| Jack of All Trades | Bard 2 | half the bonus, rounded down, to each check with no proficiency (skills, initiative, a plain ability check) |
| Remarkable Athlete | Champion 7 | the same for Strength, Dexterity and Constitution checks, rounded up |
| Kefnet's Blessing | a race trait of Plane Shift: Amonkhet, by a Features card of that name | the same for Intelligence checks |
| Hare-Trigger | Harengon | the proficiency bonus to initiative, and then no half |
| Groupthink | The Many 10, a warlock patron of The Griffon's Saddlebag, Book 2 (a third-party book) | half the bonus to Intelligence checks, Perception and Intelligence saves, with proficiency too |
| Rakish Audacity, Tactical Wit, Temporal Awareness, Dread Ambusher | Swashbuckler 3, War Magic 2, Chronurgy Magic 2, Gloom Stalker 3 | the Charisma, Intelligence, Intelligence or Wisdom modifier to initiative, when it is above 0 |
| Aura of the Sentinel | Oath of the Watchers 7 | the proficiency bonus to initiative |

- The first three rules say "that doesn't already include your proficiency bonus", and the Player's Handbook halves the bonus one time for one roll. Thus the largest of them applies to a check and they never add up.
- A judgment call that no book settles: Groupthink and Aura of the Sentinel give "a bonus equal to" the bonus or half of it and have no such clause. The sheet adds them on top of proficiency, of Hare-Trigger and of Jack of All Trades. A player whose table rules this in a different way pins the number (double-click).
- The box of a skill with half proficiency is half filled. The hover text of the number, of initiative and of the Intelligence save names each part.
- A click on an ability modifier rolls the plain check with these bonuses and with an item bonus to ability checks. Before, that roll used the modifier alone.
- Each rule is found by name (`hasFeatureNamed`), with the class text as the fallback for a hand-typed sheet. `tests/test_halfprof.py` reads the level, the rounding and the checks of each rule from the data, makes 44 characters, and requires that 2.199.1 is wrong for the 30 that a rule changes. Its guard reads every book for a text that halves the proficiency bonus or gives a bonus to initiative. Today 5 features of the 5etools files halve the bonus (4 of them in the shipped data) and 9 give a bonus to initiative (8 in the shipped data), each one in the code or with a reason.
- Not done: the Foundry export writes a skill as 0, 1 or 2, so a half is not in it. Initiative is, as a number.

### Built in 2.201.0

Release 2 of the phone plan, a record of concentration, and spells in the two action lists of the phone. The as-built notes are in `plans/phone-play-layout.md`.

Measured at 390 × 664 with a level 5 Lore bard from the sheet's own builder, as px from the top of the opening view:

| Value | 2.200.0 | 2.201.0 |
| --- | --- | --- |
| Armor Class | 1,583 px (2.4 screens) | 67 px, on each tab |
| Dexterity save | 2,139 px (3.2) | 215 px |
| The third attack and its damage | 3,700 px (5.6) | 614 px (0.9) |
| Uses of Bardic Inspiration | 4,027 px (6.1) | a badge at 103 px, on each tab |
| The Damage field | 1,499 px (2.3) | one tap on Hit points, on each tab |

- The frame is on for a phone under the Universal theme. It draws its bars and cards from the sheet's fields at run time and moves no sheet element, so ids, compute and print are as they were. The header is 133 px with badges (98 px with none) and the tab bar 57 px, which leaves 474 to 509 of 664 px for content.
- Concentration is a record of the character, and the character file holds it. A cast starts it, a second such spell replaces it, and damage puts the Constitution save and its DC in the status line. Since 2.204.0 it ends by itself at 0 hit points.
- On a phone, Bonus actions and Reactions hold the spells with that casting time. The test compares both lists with the casting times of the 5etools files.
- Tap targets follow the 44 px rule of `DESIGN.md` through a pad around each small target, with three stated exceptions (a skill row, a resource box, a badge). On a phone, each card heading of the Core tab holds a real `button`. `tests/test_ux.py axe` now runs all 15 rules on the phone and has no finding.
- Two fixes: "Saved" replaced the result line of Damage or Heal at once, and each of the 168 spell texts for higher levels showed its label two times.
- `tests/test_phone.py` has 13 parts. `reach` is the code check of the plan (each of the six tasks at most 1 tap and 1 screen from the opening view), and `control` requires that 2.200.0 fails.
- Not verified: Safari on an iPhone (the notch padding, the on-screen keyboard). The tests run in headless Chromium, WebKit and Firefox.
- Open: the six-task player test of the plan. A healing spell rolls no dice, because the spell data holds damage dice only.

### Built in 2.201.1, 2.202.0 and 2.203.0

The three releases of `plans/save-file-one-copy.md`, which holds the as-built notes. 2.201.1 reads the smaller forms of the data block. 2.202.0 writes form S: a table holds each string of 40 characters or more that the block has more than one time. 2.203.0 writes form G: the gzip of the text of form S, as base64.

The first two columns are measured one after the other on a laptop at a load average of 2 to 3. The third is from a later run at a load average of 4.6. 2.202.0 in the run after that one gave a Save of 379 ms, a write of 97 ms (386 ms) and a read of 27 ms (108 ms). The 13 characters are the saved copy of the audit after its own Update.

| | 2.201.1 | 2.202.0 | 2.203.0 |
| --- | --- | --- | --- |
| Save file, blank sheet | 20.1 MB | 15.0 MB | 7.9 MB |
| Save file, 13 characters | 23.0 MB | 17.6 MB | 10.5 MB |
| The data block in the blank Save | 15.07 MB | 9.96 MB | 2.86 MB |
| Save, blank sheet | 300 ms, 4 passes through the block | 354 ms, 5 passes | 634 ms, 5 passes |
| Write of the block | 32 ms (124 ms with the CPU 4 times slower) | 93 ms (397 ms) | 342 ms (1,362 ms) |
| Read of the block | 29 ms (113 ms) | 28 ms (111 ms) | 57 ms (242 ms) at a load, 91 ms (343 ms) at each other reader |

The time from the start of a load to the end of init, for the 2.203.0 build with its block in each form: medians of six reopens, two rounds, at a load average of 2.7. The column for fflate is from the run before, at a load average of 3.8, in which `init` read the gzip with fflate.

| | Plain | Form S | Form G | Form G, read with fflate |
| --- | --- | --- | --- | --- |
| Chromium | 256 and 244 ms | 176 and 176 ms | 174 and 167 ms | 217 and 210 ms |
| WebKit | 222 and 226 ms | 200 and 199 ms | 168 and 172 ms | 297 and 292 ms |
| Firefox | 232 and 232 ms | 212 and 213 ms | 277 and 285 ms | 286 and 288 ms |

- The write packs the block, reads the packed text back with the reader of a load, and compares the result with the data. A difference gives the plain block, and so does an error in the pack or in the reader.
- The block of the open page keeps the plain form, and so does the copy in localStorage. A file gets the smaller form: a Save, the blank sheet, the export of one character, and the file of an update that a copy from 2.202.0 or later starts. An older copy writes the file of its update with its own code, so that file holds the plain block until the next Save.
- Fixed: a text with the end tag of a script element, in a field of a character or in a homebrew source, cut the data of a saved file short. A character text gave a file with no characters, and a homebrew text a file with no books. With `<!--` and `<script` in the text too, the load did not end. Each writer now puts `<` into the data of a file as its JSON escape. The published block holds no `<`, so its size is the same.
- "Import files…" takes the data block of another sheet in each form.
- 2.203.0: the browser's `CompressionStream` makes the gzip of the text of form S (150 to 225 ms in the three engines, and 252 to 352 ms with fflate). fflate makes it in a browser with no such class (Safari before 16.4, Firefox before 113), after an error, and after 8 seconds with no result. The writer then reads the gzip back with fflate, and the result must be the text of form S, character for character. A difference or an error gives form S. No step after the first wait reads the data: a test changes the data while the gzip runs, and the file gets form G with the data from before.
- 2.203.0: `init` reads form G with the browser's `DecompressionStream` (18 to 40 ms for the gzip, where fflate takes 59 to 133 ms). That reader is asynchronous, so each other reader of the block keeps fflate. A browser with no such class, an error, and 3 seconds with no result give the read to fflate.
- `tests/test_savefile.py` has the part `pack` (26 checks, 2.201.0 fails), the part `write` (22 checks) and the part `load` (6 checks). 2.202.0 fails 18 checks of `write` and the 2 new checks of `load`. It passes "no page error", "control", the script end tag and "Import files…". Five builds with one planted fault each fail their part: no time limit of the read, no fall back of the read, no time limit of the gzip, no check of the gzip, and no check of the length together with a check that reads the data after the wait. Without the check of the gzip, the writer gave a gzip with wrong bytes as the text for a file. `tests/plain_block.sh` and the pre-commit hook keep the published block in the plain form.
- A release before 2.201.1 opens a file in a smaller form with no books. Thus the site must not go back to a release before 2.201.1.
- The full suite found four checks in `test_saveas.py`, `test_landing.py` and `test_phone.py` that used a file size of more than 10 MB as the sign of a full sheet. Each failed on a file of 7.9 to 8.1 MB. They now compare the number of spells in the block of the file (`spells_in` of `tests/edlib.py`, the outside reader) with the number in the open sheet. A Save that writes no source data is 5.07 MB, and it fails each of the four.
- Not verified: Safari itself, and a phone. The WebKit of the tests is the Playwright build on macOS, and the CPU that is 4 times slower is the only stand-in for a phone.

### Built in 2.204.0
- Concentration ends by itself. `concentrationWatch()` runs at the end of each outer `compute()` and compares two states: "0 hit points or a condition with `incap`" now, and the same at the last compute (`_concDown`). Only the step from false to true ends the spell. Thus Undo can bring the spell back while the character stays at 0 hit points, and a character that loads in that state keeps its record (`applyFields` sets `_concDown` to null).
- The rule source is the Player's Handbook: "You lose concentration on a spell if you are incapacitated or if you die", and the Paralyzed, Petrified, Stunned and Unconscious conditions each include Incapacitated. The sheet reads 0 hit points as unconscious. A table ruling or a Wild Shape form that goes to 0 is the reason for the Undo bar, which names the spell and the cause.
- The sheet asks before a cast ends a concentration (`concGate`, `askConcSwap`). The question comes before the slot, the level menu and the scroll, so Cancel uses nothing. All five cast paths go through it: the Cast button with one slot level, the level menu, a scroll, the Concentrate button of a cantrip, and the buttons of the phone layout.
- The phone layout sets `window._castAnchor` only for the time of one click. `onCastClick` reads it before the question and sets it again around `openCastPop`, or the level menu opens at the hidden button of the sheet.
- `tests/test_phone.py conc` has 20 checks. On 2.203.0 three checks fail (no dialog, a slot used at the first tap, no end at 0 hit points), and the run then stops at an Undo bar that is not there.
- Not verified: Safari itself, and a phone. Classic shows no part of the concentration record.

### Saved file and Save (open)

- A companion's picture from an older build keeps its size (209 KB in the saved copy, on one character). The picture is in the character data and thus in the hash that an import uses to find a copy. If a Save changed its bytes, an old export of that character would import as a second character.
- A file in form G loads approximately 70 ms slower than a file in form S in Firefox (277 and 285 ms against 212 and 213 ms), with each of the two readers. The gzip read is 40 ms there, and the parse of the text in it is 37 ms.
- `Uint8Array.fromBase64` reads the base64 of form G in 0 to 2 ms, where the loop of `bytesOfB64` takes 4 to 8 ms (three engines). The page does not use it: a second path, for 2 to 4 percent of a load.
- The check of the gzip at a Save reads it with fflate: 62 ms in Chromium, 140 ms in WebKit and 72 ms in Firefox. The browser's reader takes 18 to 40 ms. But then no check covers fflate, which reads the block of the open file at each Save and at each synchronous reader.
- A Save makes a JSON copy of the loaded data inside the update merge (`additiveMergeSources`). That copy is 2 of the 5 passes through the block, 29.8 M of their 61.2 M characters.
- A Save holds the race lists of each book a second time (`bookRaces`, 172 KB) when the block of the open file holds that key, as the published file does (measured: two Saves from it, 15,062,079 characters each, and 14,890,029 after a blank sheet download). Only the file of an update needs the key.

### Load (open)

- three.js, cannon.js and the dice module use 28 ms of the 70 ms of script evaluation in a load, and the Classic engine script 6 ms more (one trace of the blank build). The page needs them only for a 3D roll or for the Classic theme.

### Recompute (open)

- A recompute uses 4 to 6 ms on the other characters. `renderDefenseChips` holds a quarter to a third of a pass, and approximately half of that is the forced layout in `fitDefenses`.

### Interface (open)

- Desktop at 1440 x 900: the identity block is 208 px high, the tab bar starts at 747 px and the Attacks card at 833 px.
- Contrast, which needs a palette decision. WCAG AA asks for 4.5:1 and these texts are below it: the card headings (`#a07d22` on white, 3.85), the Create button (white on `#9a7c33`, 3.95), the rest bar label (`#8a6d22` on `#e9eaec`, 4.06), the Heal button (`#2e9e4f` on white, 3.43), the active tab (`#a07d22` on `#e9eaec`, 3.2), the other tabs (`#6a6f78` on `#e9eaec`, 4.19) and the tabs with no content (`#b0b3b8` on `#e9eaec`, 1.74). In dark mode the Damage button of the Core fields (`#c0392b` on `#1c1f25`) is 3.03. The elements of the phone play frame have no contrast finding in light or dark. On white, the gold text reaches 4.5 at `#92721f` (4.52) and the button gold at `#8f732f` (4.51).
- axe-core best practice: the page has no `h1`, and the brand line and the dice button are outside a landmark (`page-has-heading-one`, `region`).

### Code

- In the CSS, 18 of 846 selector names do not occur as literal text in the markup or the scripts. Some of the 18 are made from parts (`lp-ios-*`, `def-chip-*`), so examine each one before a removal.
- `init` is 1,140 lines. `applyAll` has a cyclomatic complexity of 271 and `compute` of 200.
- The app's own lines (comments and interface text, not the data) hold 869 em dashes. The update banner and the Race step each show one.
- Each commit adds approximately 5 MB of loose git objects. Run `git gc` after a large number of commits. On 2026-12-14 it decreased `.git` from 1.3 GB to 36 MB.

## Backlog (smaller mechanics)

Found on 2026-12-14, with the sample character of the phone mockup (a Lore bard at level 5):

- A feat from a background is not applied. 13 backgrounds give a feat through the text of their feature, and the builder has no slot for it: Wildspacer (Tough), Astral Drifter (Magic Initiate), Giant Foundling (Strike of the Giants), Rune Carver (Rune Shaper), Gate Warden and Planar Philosopher (Scion of the Outer Planes), the five Strixhaven students (Strixhaven Initiate), and with a choice Ruined (Alert, Skilled or Tough) and Rewarded (Lucky, Magic Initiate or Skilled). Only the hit points of Wildspacer's Tough apply (`hasFeatureNamed` reads "You gain the Tough feat"). A player with Ruined who chose Tough adds a Features card named Tough.
- Rules that read the Features text for a phrase: `tests/test_named.py` holds the list (13 phrases, for example "dual wielder" and "agonizing blast"). No other feature of a book holds one of them today. A name that is also an ordinary word must go through `hasFeatureNamed`.

Before that list the section was empty. (The 2026-07-17 audit shipped or retired the prior three: Arcane Archer Arcane Shot + Rune Knight rune pickers with save DCs, subclass limited-use resources, rune passives, and Pact of the Talisman shipped in 2.134.0 to 2.134.3; the `weaponOptions` item was retired because that field doesn't exist in the 5etools schema and Polearm Master was already handled in `FEATURE_ATTACKS`; the natural-weapons/feature-attack-subclasses item had already shipped: Tabaxi/Lizardfolk/etc. bake with structured `naturalWeapons`, and `FEATURE_ATTACKS` covers Soulknife, Armorer, Path of the Beast and more.)

## Shelved (design done, deliberately not building yet)

### Save-in-place (self-overwriting HTML file)
Feasibility confirmed: the File System Access API (`showSaveFilePicker` + `createWritable()` atomic temp-file swap) works from `file://` in Chrome (the TiddlyWiki saver model). Design when picked up: progressive enhancement (Chromium desktop only; the download flow stays as the fallback), a "Save to this file" item in the ☰ menu, reusing the `btn-savecopy` serializer + `stripTransientChrome`. Constraints: the page cannot auto-obtain a handle to its own file (picker once → cache the handle in the file://-origin IndexedDB; Chrome ~122+ can persist it); sanity-check name/size on `handle.getFile()` before writing; BASE_KEY churn per save is safe (baked roster loads regardless of partition). Playwright can't drive the native picker: verify headed or by mocking the handle. Est. 60 to 80 lines.
