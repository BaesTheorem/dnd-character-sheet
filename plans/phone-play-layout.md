# Phone layout for play

Direction B from the 2026-10-27 phone audit, picked the same day. The phone view becomes a play surface: the numbers a player gets asked for at the table are on screen, or one tap away, on every tab.

## Why

Players at a real table could not find things on their phones. In four recorded sessions, the DM had to give spoken directions to attacks and damage (5 times), the spell save DC (3), spell slots (2), ability checks and skills (2), hit points (1), darkvision (1) and a spell's rules text (1).

The audit rendered two real characters at iPhone 13 size (390 × 664 visible) and measured how far each of those values sat from the opening view, in screens of 664 px:

| Value | Where it was | Distance |
|---|---|---|
| Attacks | Core, Attacks card, collapsed | 3.9 screens + 1 tap |
| Hit points | Core, Combat card | 2.6 screens |
| Armor Class | Core, Combat card (blank when no armor was selected) | 2.7 screens |
| Saving throws, skills | Core, collapsed | 3.7 to 3.8 screens + 1 tap |
| Senses, passive Perception | Core, collapsed | 4.1 screens + 1 tap |
| Spell save DC | Spells tab | 1 tap |
| Feature text | Features tab, after a 2,160 px invocation picker | 1 tap + up to 11 screens |

Other findings: app chrome filled 35 to 66 percent of the first screen, followed by 553 px of identity fields. Search matched text inside fields but never the name of a box. Only 4 of 9 tabs fit on screen.

## Release 1 (shipped 2.169.0)

- Search knows box names and synonyms, shows the live value, and opens a collapsed card when it jumps.
- Phone play cards start open, and each card remembers its open or closed state on the device.
- No armor selected computes as unarmored AC, with a link to the armor picker.
- Spell names get the first line with Cast only. Edit and delete move to the second line.
- On phones, the character's own features come before the pickers.
- The cluster layout no longer opens collapsed on phones.

## Release 2 (shipped 2.201.0)

1. A stats bar on every tab, phones only: HP with temp HP, AC, Initiative, Speed, Spell DC, and a badge for active conditions or concentration. A tap on HP opens heal and damage. A tap on any value goes to its card.
2. A bottom tab bar in thumb reach: Play, Spells, Features, Gear, More. Background, Backstory, Notes, Companions, Mini, Settings, Save and Print go under More. The dice button moves into this bar, because the dice rail owns the bottom edge on phones.
3. One slim top row: name, class and level, Search, Menu. Edit Character, Save and the rest buttons move to More. Each banner becomes one line.
4. Core in turn order: abilities and saves as one 3 × 2 grid (tap to roll), then Actions (attacks, damage cantrips, bonus actions, reactions), Resources (slots, limited uses, hit dice), Skills in two columns with passive scores and senses on one line, then Proficiencies, then identity, collapsed.
5. Attack and Limited Features names are cut off at phone width today. The Actions rework gives each name the full row.

Constraints: element ids, compute and print do not change. Relocation follows the cluster-layout pattern (move by id, send home on deactivate, print-guarded). The visual language stays: system fonts, the UCS gold tokens, square corners, no shadows. A static mockup of the phone Core page comes before any release 2 code.

## Release 2 mockup (2026-12-14)

`plans/mockups/phone-core-r2.html` is a static page. It is not app code. It draws a level 5 Lore bard that the sheet's own builder made in 2.199.1, so each number is what the sheet computes. Open it in a browser at phone width. Add `#more` (the More sheet), `#hp` (a tap on Hit points), `#dark` or `#y=<px>` to the address for the other states.

It draws the slim top row, the stats bar, the badge strip, the six cards of Core in turn order, the bottom tab bar with the dice button, the More sheet and the Hit points panel. Each card heading holds a real `button`, which clears the two axe-core findings that the phone has today (`aria-allowed-role`, `nested-interactive`).

Measured at 390 × 664 with the same character in 2.199.1 and in the mockup. A distance is the px from the top of the page to the value, and that number in screens of 664 px.

| Value | 2.199.1 | Mockup |
|---|---|---|
| Hit points | Core, 1,463 px (2.2 screens) | stats bar, on each tab |
| Armor Class | Core, 1,583 px (2.4) | stats bar |
| Spell save DC | Spells tab, 1 tap | stats bar |
| Dexterity save | Core, 2,139 px (3.2) | 205 px, on the opening view |
| Shortbow, the third attack | Core, 3,700 px (5.6) | 575 px. The opening view shows the name, and the buttons need a scroll of 49 px |
| Uses of Bardic Inspiration | Core, 4,024 px (6.1), the start of Limited Features | 1,237 px (1.9) |
| Darkvision | Core, 4,292 px (6.5) | 1,728 px (2.6) |
| Gold | Inventory tab, 1 tap | Gear tab, 1 tap (not drawn) |
| Tabs | 10 in a row that scrolls sideways | 5 and the dice button, 6 pages under More |
| Height of Core | more than 4,292 px | 2,075 px |

What the layout costs: the header (130 px with a badge, 98 px with none) and the tab bar (57 px) stay on screen on each tab, so 477 to 509 of the 664 px show content. Today the first field starts at 286 px, below the toolbar, the rest bar and the tabs. On a scroll only the tab row (52 px) and the dice strip (49 px) stay, which leaves 563 px. The mockup's first card starts at 138 px.

Sizes of the tap targets: tab bar 56 px, stats bar 52 px, top row 44 to 52 px, ability and save buttons 46 px, bonus action and reaction rows 40 px, attack and damage buttons 36 px, card headings 36 px, skill rows 34 px, resource boxes 26 px. Nothing is below 24 px, and nothing overflows sideways.

Decisions in the mockup that are open to change:

- A filled box of a resource is a used one, and the line below the name gives the count ("2 of 4 left").
- More holds the pages (Background, Backstory, Notes, Companions, Mini, Session Log), the two rests, and Save, Edit Character, Print and Settings.
- The gold text and borders use the existing `--accent` token.

Two parts are new behavior, and each needs a yes before it is built:

1. The Concentration badge. The sheet has no record of concentration today. It would start on the cast of a concentration spell and end on a tap on the badge.
2. Spells in Bonus actions and Reactions. Today those two lists read features and items only. The mockup adds the character's spells with a casting time of 1 bonus action or 1 reaction.

One weak point, found by measurement: Resources start at 1,053 px (1.6 screens), behind an Actions card of 697 px. That is better than the 6.1 screens of today, but the code check below permits 1 tap and 1 screen. Three ways to close it: a tap on a count in the stats bar or the badge strip that goes to the card, a "More attacks" line after the third attack, or no change and the answer of the six-task test.

Not drawn: the Spells, Features and Gear pages, the dice tray, the one-line banners, and landscape. Classic and windows wider than 820 px do not change.

## Release 2 as built (2.201.0, 2026-12-14)

Both new behaviors got a yes on 2026-12-14. The answer to the weak point is the badge strip: one badge for each spell slot level and for each limited feature that has a number of uses. A badge shows what is left ("L1 2/4"), and a tap on it goes to the Resources card. The "More attacks" line is not built.

One constraint changed. The plan named the relocation pattern of the cluster layout (move by id, send home on deactivate). The frame leaves each sheet element in its place: it reads the sheet's fields, draws its own bars and cards from them at run time, and a tap calls the handler of the sheet's own control. Element ids, compute and print are as they were, and a print has nothing to send home. The frame is on when the sheet is in its phone layout (a phone, or a window 820 px wide or less), the theme is Universal, the download page is not in front and no print is in progress. The Classic theme and a wider window show the layout of 2.200.0.

Measured at 390 × 664 with the sample bard of the mockup, in 2.200.0 and in 2.201.0. A distance is the px from the top of the opening view to the value.

| Value | 2.200.0 | 2.201.0 |
|---|---|---|
| Hit points (the Damage field) | Core, 1,499 px (2.3 screens) | stats bar, on each tab. One tap opens Damage and Heal |
| Armor Class | Core, 1,583 px (2.4) | stats bar, 67 px |
| Spell save DC | Spells tab, 1 tap | stats bar, 67 px |
| Dexterity save | Core, 2,139 px (3.2) | 215 px, on the opening view |
| Shortbow, the third attack | Core, 3,700 px (5.6) | 614 px (0.9). The opening view shows the name, and the two buttons need a scroll of 43 px |
| Uses of Bardic Inspiration | Core, 4,027 px (6.1) | a badge at 103 px, on each tab. The row with the boxes is at 1,262 px, one tap on the badge away |
| Darkvision | Core, 4,292 px (6.5) | 1,807 px (2.7) |
| Tabs | 10 in a row that scrolls sideways | Play, Spells, Features, Gear, More and the dice button. More holds 6 pages |
| Height of the opening page | 4,737 px | 2,269 px |

What the layout costs: the header (133 px with badges, 98 px with none) and the tab bar (57 px) stay on screen on each tab. Thus 474 to 509 of the 664 px show content. On a phone on its side, the name and the stats share one row and the tab bar is lower.

The badge strip is one line. When the badges are wider than the screen (a caster of a high level, or an active condition), the strip scrolls sideways and the last badge shows cut at the edge. Concentration and conditions come first, then the slot levels, then the limited features.

Tap targets. The rule of `DESIGN.md` is 44 × 44 px. A target that is drawn smaller takes the tap in a pad of 44 px around its middle: the attack and damage buttons and the card headings are 36 px high on screen. Three kinds stay below 44 px in one direction, because their neighbors leave no room: a skill row (34 px high), a resource box (a pad of 32 × 44 px around a box of 26 px) and a badge (a pad 34 px high around 24 px). `tests/test_phone.py` measures each target with its pad at 390, 360 and 320 px wide and in WebKit and Firefox, and it requires that a tap at each edge of a pad reaches its own target. For a phone on its side (844 × 390) it measures the top row, the stats and the tab bar.

The frame also has parts that the mockup did not draw:

- Actions: the range of an attack is on its name line. A weapon with ammunition has a Fire button, which rolls the attack and uses one piece, and a thrown weapon has Throw. "Other actions (N)" at the end of the card opens the features that cost an action.
- The marks of advantage and disadvantage that the sheet computes show on skills, saves, initiative and the Hit buttons. An active condition and a level of exhaustion are badges, and a tap on one opens the Conditions panel.
- The status line of the sheet shows under the top bar, because the toolbar that holds it is not on screen.
- Concentration: after damage, the status line names the Constitution save and its DC. A cantrip with concentration has a Concentrate button. The Conditions box shows concentration in the Universal theme, at a desk too. The Classic theme shows no Conditions box, no Cast button and no Damage button, so concentration has no part there.
- "Edit the Core fields" shows the fields of the Core tab with a "Back to Play" bar. Each card heading of that view holds a real `button`, which clears the two axe-core findings of the phone.
- The proficiency bonus is in the Proficiencies card. It is the fifth stat of a character with no spell save DC.
- A feature with more than 6 uses has a stepper in place of boxes, and a feature whose maximum is not a number has a counter.
- Layouts for a phone on its side and for a width of 600 px or more, and less space between the ability boxes below 340 px.
- Padding for the notch of a phone (`env(safe-area-inset-*)`) on the fixed bars.

Built later, in 2.204.0: concentration ends by itself at 0 hit points and on a condition that incapacitates, with an Undo. A cast of a second concentration spell asks first.

Not built:

- The "More attacks" line.
- A healing spell rolls no dice. The spell data of the sheet holds damage dice only.

Not verified: Safari on an iPhone, which includes the notch padding (0 in each test here) and the on-screen keyboard over the Hit points panel. The tests run in headless Chromium, WebKit and Firefox. The six-task player test below is still to run.

## How to judge it

The judge is the players, not the people who built it.

- A six-task test on each player's own phone, from a freshly opened sheet. Record found or not, seconds, and help needed. Run it once on 2.169.0 (the baseline) and again after release 2.
  1. What is your Armor Class?
  2. Make a Dexterity saving throw.
  3. What is your spell save DC? (Non-casters: how many uses of your main limited feature are left?)
  4. Attack with your best ranged weapon or cantrip. What do you add to the d20, and what damage do you roll?
  5. You take 7 damage. Update your sheet.
  6. Read me what one of your features does.
- Two held-out tasks for the re-test only, so the design cannot be tuned to them: "Do you have darkvision, and how far?" and "How much gold do you have?"
- Over time, the number of spoken DM directions to the sheet per recorded session.
- In code, a phone-emulation check that fails when a top-task value sits more than 1 tap and 1 screen from the opening view. Since 2.201.0 that check is the `reach` part of `tests/test_phone.py`. It does not hold the two held-out tasks.
