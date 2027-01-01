# Restoration of Grado M10: Complete Playable Alpha Qualification (`#338`)

Tracks [issue #338](https://github.com/laqieer/fireemblem8-expansion/issues/338)
(`TC-GRADO-M10-001`, umbrella `#311`), qualifying the complete 22-chapter
Restoration of Grado playable Alpha build with integrated main/optional campaign
paths, three-language content (`en`, `ja`, `zh-Hans`), full 26-character roster,
44 reciprocal support chains (132 conversations), 74 ending scenes (`4 + 26 + 44`),
economy/shops/chests, SRAM save/reload continuity, measured ELF/ROM budgets, and
live ARM7TDMI `libmGBA` execution.

> **Honest Alpha Boundary (`alpha-only-not-distributable`):**
> Milestone M10 qualifies a **complete playable Alpha** — it is **NOT** a
> distributable qualified release. Full Beta QA regression, human native-speaker
> LQA/translation review (`TEST-I18N-LQA`), subjective visual/audio/UX/pacing
> judgment, multi-profile RC freeze, real GBA hardware/flashcart checks, and
> clean-room UPS/BPS release patch packaging remain explicitly open for Beta
> (`#339`), RC (`#340`), and Release (`#341`).

## Cross-Chapter Integration Defects Found & Resolved in M10

Running the continuous 22-chapter integrated qualification (including live
ARM7TDMI target-ROM execution with true cold-reboot SRAM reloads) exposed five
real cross-chapter production integration defects (all fixed in production code):

1. **`M10-DEFECT-001` — Late-Campaign Chapter Title Misclassification (`providers/chapter_title.c`):**
   - **Defect:** `GetChapterTitleWM` retained a stale M4 chapter cap (`<= GRADO_CHAPTER_CH12`),
     leaving `CH-13..CH-FINAL` (`indices 14..21`) falling through to vanilla
     `GradoNative_GetChapterTitleWM`. On `CH-16` (`17 == CHAPTER_E_17`, vanilla
     `NODE_NARUBE_RIVER` = `WM_MON_LOC_6`) and `CH-17` (`18 == CHAPTER_E_18`, vanilla
     `NODE_NELERAS_PEAK` = `WM_MON_LOC_7`), linear Grado chapters were misclassified
     as vanilla World Map monster skirmishes, returning vanilla title IDs `0x4C`
     ("Narube River") and `0x4D` ("Neleras Peak") on Chapter Intro & Chapter Status screens.
   - **Fix:** Extended `GetChapterTitleWM` to `chapterData->chapterIndex <= GRADO_CHAPTER_CHFINAL`.
     Verified both natively (all 22 chapters return exact `title_wm_id == chapterIndex`)
     and live on ARM7TDMI (`CH-16` renders `"Ch.16: The Southern Fissure"`).
2. **`M10-DEFECT-002` — Missing M5/M6 Scripted Chest & M3–M6 Village `MapChange` Entries (`providers/chapterdata.c`):**
   - **Defect:** All 7 M5/M6 scripted chests dispatched by `grado_chest_dispatch.c`
     (`CH-14 (15,2)`, `CH-15 (14,2)`, `CH-16 (16,10)`, `CH-17 (3,2)/(16,2)/(16,11)`,
     `CH-18X (9,10)`) and 9 M3–M6 visited villages returned `-1` from `GetMapChangeIdAt(x,y)`,
     leaving looted chests/villages visually and terrain-wise unclosed.
   - **Fix:** Added `TileConfiguration1` empty-chest (`0x0004`) and closed-village
     (`0x0080`) `MapChange` tables for `CH-05..CH-18X` (preserving `CH-16` fissure
     IDs `0` and `1` and adding chest ID `2` at `(16,10)`) and wired them into
     `GetChapterMapChangesPointer`.
3. **`M10-DEFECT-003` — Missing Late-Campaign `ROMChapterData` Metadata (`providers/chapterdata.c`):**
   - **Defect:** `sGradoCh13ChapterData..sGradoChFinalChapterData` omitted
     `.internalName`, `.mapEventDataId`, and `.gmapEventId` (`NULL`/`0`), breaking
     `DebugToolsSelector_IsChapterAvailable()` and `ROMChapterData` inspection across
     all 8 late-campaign chapters.
   - **Fix:** Populated `.internalName` (`"GRADO_CH13".."GRADO_CHFINAL"`),
     `.mapEventDataId`, and `.gmapEventId` matching `src/data/chapter_settings.json`.
4. **`M10-DEFECT-004` — Missing `return` in `Make6C_PromotionMain` Corrupting `gPlaySt` on Live Promotion (`src/classchg-main.c`):**
   - **Defect:** Exposed directly by continuous live-ARM7TDMI execution when Lv.10
     `CLASS_RECRUIT` Amelia triggered automatic trainee promotion on `CH-18X` Prep Screen.
     `Make6C_PromotionMain` called `Proc_StartBlocking(ProcScr_PromoMain, proc)` without
     `return`; under modern `arm-none-eabi-gcc -O2`, `MakePromotionScreen` inlined the
     undefined return value as `NULL`, dropping `child->pid` and `child->terrain`, causing
     `InitMainMiniAnim` to decompress `banim_data[-1].script` (`0xFFFFFFFF`) into
     `gBanimScrLeft` and overwrite `gPlaySt` across EWRAM.
   - **Fix:** Added explicit `return Proc_StartBlocking(ProcScr_PromoMain, proc);`
     in `src/classchg-main.c`.
5. **`M10-DEFECT-005` — Modern GCC `-O2` NULL-Check Elimination Corrupting Empty Saved Unit Slots (`src/bmsave.c`):**
   - **Defect:** Exposed directly by M10's true cold-reboot SRAM reload verification on
     `CH-00 -> CH-01`. `WriteGameSavePackedUnit` dereferenced `unit->pCharacterData` and
     `unit->pClassData` before checking `if (NULL == unit->pCharacterData)` and declared
     its fallback `struct Unit tmp_unit` inside the inner block. Under modern
     `arm-none-eabi-gcc -O2` (`-fdelete-null-pointer-checks`), GCC eliminated the NULL
     guard completely, reading non-zero bytes from GBA BIOS `0x00000004` for all 48 empty
     blue unit slots and filling `GameSaveBlock.units[3..50]` with phantom units on reload.
   - **Fix:** Under `#ifdef MODERN` (preserving archival `agbcc` matching), check
     `NULL == unit->pCharacterData` before dereferencing, hoist `tmp_unit` to function
     scope, and guard `SGM_SetCharacterKnown` in `WriteGameSave`. Verified across all
     21/21 + 19/19 (transition smoke) and 21/21 + 19/19 (zero-cheat legal) cold-reboot
     SRAM reloads.

## Live ARM7TDMI Target-ROM Qualification (`libmGBA`) — Legal Gameplay vs. Transition Smoke

Live ARM7TDMI execution on the built 32 MiB `primary` ROM (`m10_live_campaign_driver.c`
via `verify_m10_slice.py check-m10-emulator` / `check-m10-continuous`) strictly separates
**zero-cheat legal GBA-keypad gameplay** from **RAM-assisted branch-transition smoke**,
and performs a **true cold-reboot SRAM reload** between EVERY consecutive chapter
(destroying `mCore`, cold-booting a fresh `mCore` from persisted SRAM bytes only with zero
carried live EWRAM/IWRAM, navigating Title -> SaveMenu -> Restart Chapter -> Slot 0 via
real GBA keypad inputs so the ROM executes its production `ReadGameSave(0)` path, and
verifying bit-exact equality of `chapterIndex`, `partyGoldAmount`, all 25
`gPermanentFlagBits` bytes, and all 51 `gUnitArrayBlue` slots including PIDs, classes,
levels, EXP, stats, items, weapon ranks, supports, and serialized state flags):

| Live Target-ROM Run | Run Kind | RAM Writes (`ram_mutations`) | `chapterIndex` Overwrites | Observed Chapter Sequence | True Cold SRAM Reloads | Proves Legal End-to-End Playability? | Elapsed Frames / Wall |
| --- | --- | ---: | ---: | --- | --- | --- | --- |
| **`legal_full_22ch` (Zero-Cheat Keypad, Optional-Included)** | `legal_gameplay_campaign` | **`0`** (hard-aborted if attempted) | `0` | `0 -> 1 -> 2 -> ... -> 21` (**all 22 chapters**, legally recruiting Rein in `CH-04` -> `ACT_CHEST (8,2)` for `CH-05X`, Armory shopping + Prep `Pick Units` + `CH-17` Chest `(3,2)` Sacred Twin Garm + `ACT_VISIT (10,2)` for `CH-18X` -> `CENTRAL` -> `MNC4` -> Credits -> `StartCharacterEndings` solo `idx=44`) | **`21 / 21` PASS** (cold reboot + `ReadGameSave(0)` full equality) | **Yes (`legal_playable_alpha_verified = true`):** exact 22-chapter sequence (`ch05x_open=1`, `ch05x_clear=1`, `ch18x_open=1`, `ch18x_clear=1`, `final_sealed=1`, `direction=CENTRAL`), `23,437` keypad presses | `228,178` frames (~95s) |
| **`legal_main_20ch` (Zero-Cheat Keypad, Main-Only)** | `legal_gameplay_campaign` | **`0`** (hard-aborted if attempted) | `0` | `0 -> 1 -> ... -> 5 -> 7 -> ... -> 19 -> 21` (**all 20 main chapters**, skipping `CH-05X` & `CH-18X`, Armory shopping + Prep `Pick Units` + `CH-17` Chest `(3,2)` Sacred Twin Garm -> `RECKONING` -> `MNC4` -> Credits -> `StartCharacterEndings` solo `idx=44`) | **`19 / 19` PASS** (cold reboot + `ReadGameSave(0)` full equality) | **Yes (`legal_playable_alpha_verified = true`):** exact 20-chapter sequence (`ch05x_open=0`, `ch05x_clear=0`, `ch18x_open=0`, `ch18x_clear=0`, `final_sealed=1`, `direction=RECKONING`), `21,405` keypad presses | `205,380` frames (~84s) |
| **`smoke_path_a_22ch` (Full Branch)** | `transition_smoke` (RAM-assisted) | `> 0` (`ram_assisted_transition_smoke = true`) | `0` | `0 -> 1 -> 2 -> ... -> 21` (22 chapters; `CH-05X` & `CH-18X` unlocked; `CENTRAL` -> `MNC4` -> Credits -> `StartCharacterEndings` solo `idx=44`) | **`21 / 21` PASS** (cold reboot + `ReadGameSave(0)` full equality) | **No (`proves_legal_playability = false`):** branch/trigger/event/SRAM transition smoke only | `~44,000` frames (~19s) |
| **`smoke_path_b_20ch` (Main-Only)** | `transition_smoke` (RAM-assisted) | `> 0` (`ram_assisted_transition_smoke = true`) | `0` | `0 -> 1 -> ... -> 5 -> 7 -> ... -> 19 -> 21` (20 chapters; `CH-05X` & `CH-18X` skipped; `RECKONING` -> `MNC4` -> Credits -> `StartCharacterEndings` solo `idx=44`) | **`19 / 19` PASS** (cold reboot + `ReadGameSave(0)` full equality) | **No (`proves_legal_playability = false`):** branch/trigger/event/SRAM transition smoke only | `~40,000` frames (~19s) |

> **Zero-Cheat Playability Gate (`legal_playable_alpha_verified = true`):**
> The RAM-assisted 22-ch and 20-ch sweeps are explicitly retained as
> `transition_smoke` only (`proves_legal_playability = false`) and do **not**
> substitute for zero-cheat playability. M10 qualification (`verify_m10_slice.py`)
> executes **BOTH** zero-cheat `legal_full` (22-chapter optional-included) and
> `legal_main` (20-chapter main-only) campaigns live on the built 32 MiB `primary`
> ROM (`ram_mutations == 0`, Options & Prep-Screen squad selection configured
> legally via keypad, legal Armory shopping, legal `Rescue`-carry escorts on
> `CH-11` and `CH-15`, legal `ACT_TALK`/`ACT_CHEST`/`ACT_VISIT` unlocks, and
> `21/21` + `19/19` cold-reboot SRAM reloads) and fails closed (non-zero exit)
> if either path is incomplete or diverges from its exact expected chapter
> sequence and optional-chapter flags.

## Complementary Host-Linked Native C Matrix (All 22 Chapters)

Complementary deep state, economy, BWL SRAM (`src/bmsave-bwl.c`), registered
village tile-closure (`TileConfiguration1`), defeat-talk (`DisplayDefeatTalkForPid`),
4-axis retreat matrix, 44-support, and 74-ending-table verification is executed
by `examples/restoration-of-grado/m10/test_m10_playable_alpha.c` linked against
all 22 production `ch*_events.c`, state/lifecycle/save (`src/bmsave.c`,
`src/bmsave-bwl.c`), flags, chest dispatch, providers (`chapterdata`,
`chapter_title`, `bmdifficulty`, `bmmenu`, `worldmap_path`, `data_battlequotes`,
`data_event_trigger`, `ending_details`), `src/bmreliance.c`, `src/bmitem.c`,
`src/bmtrick.c`, and generated tables (this host-linked C harness complements
the continuous live-ARM7TDMI target-ROM chains above and is not the sole
campaign proof):

| Chapter | Index | `internalName` | Main | Retreat | State | `MNC2` Next | Cumulative Gold (Path A) | Blue Roster | SRAM Save/Load | `GetChapterTitleWM` | MapChanges |
| --- | ---: | --- | --- | --- | --- | ---: | ---: | ---: | --- | ---: | --- |
| `CH-00` | 0 | `GRADO_CH00` | PASS | PASS | PASS | 1 | `0G` | 3 | `VALID` | 0 | PASS |
| `CH-01` | 1 | `GRADO_CH01` | PASS | PASS | PASS | 2 | `1,500G` | 4 | `VALID` | 1 | PASS |
| `CH-02` | 2 | `GRADO_CH02` | PASS | PASS | PASS | 3 | `3,500G` | 7 | `VALID` | 2 | PASS |
| `CH-03` | 3 | `GRADO_CH03` | PASS | PASS | PASS | 4 | `5,000G` | 8 | `VALID` | 3 | PASS |
| `CH-04` | 4 | `GRADO_CH04` | PASS | PASS | PASS | 5 | `7,000G` | 9 | `VALID` | 4 | PASS |
| `CH-05` | 5 | `GRADO_CH05` | PASS | PASS | PASS | 6 | `9,500G` | 10 | `VALID` | 5 | PASS |
| `CH-05X` | 6 | `GRADO_CH05X` | PASS | PASS (skip) | PASS | 7 | `10,500G` | 10 | `VALID` | 6 | PASS |
| `CH-06` | 7 | `GRADO_CH06` | PASS | PASS | PASS | 8 | `12,500G` | 14 | `VALID` | 7 | PASS |
| `CH-07` | 8 | `GRADO_CH07` | PASS | PASS | PASS | 9 | `14,500G` | 15 | `VALID` | 8 | PASS |
| `CH-08` | 9 | `GRADO_CH08` | PASS | PASS | PASS | 10 | `18,300G` | 19 | `VALID` | 9 | PASS |
| `CH-09` | 10 | `GRADO_CH09` | PASS | PASS | PASS | 11 | `19,800G` | 21 | `VALID` | 10 | PASS |
| `CH-10` | 11 | `GRADO_CH10` | PASS | PASS | PASS | 12 | `21,800G` | 21 | `VALID` | 11 | PASS |
| `CH-11` | 12 | `GRADO_CH11` | PASS | PASS | PASS | 13 | `23,800G` | 21 | `VALID` | 12 | PASS |
| `CH-12` | 13 | `GRADO_CH12` | PASS | PASS | PASS | 14 | `26,300G` | 23 | `VALID` | 13 | PASS |
| `CH-13` | 14 | `GRADO_CH13` | PASS | PASS | PASS | 15 | `28,300G` | 24 | `VALID` | 14 | PASS |
| `CH-14` | 15 | `GRADO_CH14` | PASS | PASS | PASS | 16 | `30,800G` | 24 | `VALID` | 15 | PASS |
| `CH-15` | 16 | `GRADO_CH15` | PASS | PASS | PASS | 17 | `32,800G` | 26 | `VALID` | 16 | PASS |
| `CH-16` | 17 | `GRADO_CH16` | PASS | PASS | PASS | 18 | `35,800G` | 26 | `VALID` | 17 | PASS |
| `CH-17` | 18 | `GRADO_CH17` | PASS | PASS | PASS | 19 | `38,800G` | 26 | `VALID` | 18 | PASS |
| `CH-18` | 19 | `GRADO_CH18` | PASS | PASS | PASS | 20 | `40,800G` | 26 | `VALID` | 19 | PASS |
| `CH-18X` | 20 | `GRADO_CH18X` | PASS | PASS (skip) | PASS | 21 | `42,300G` | 26 | `VALID` | 20 | PASS |
| `CH-FINAL` | 21 | `GRADO_CHFINAL` | PASS | PASS | PASS | `MNC4` | `42,300G` | 26 | `VALID` | 21 | PASS |

## Measured Resource Budgets (Integrated Release Builds)

Freshly measured by `verify_m10_slice.py check-budgets` on linked AAPCS release ELFs/ROMs:

| Metric | `primary` (32 MiB Trilingual Alpha) | `reference` (16 MiB Isolation Control) |
| --- | --- | --- |
| ROM size | `33,554,432 B` (`32 MiB`) | `16,777,216 B` (`16 MiB`) |
| Embedded save compat epoch | `256` (Grado schema v1) | `256` |
| `MSG_COUNT` (`gMsgTable`) | `4,417` | `3,414` |
| Lower floating ROM end / headroom | `0x08BC1F7C` / `254,084 B` | `0x08B38BAC` / `816,212 B` |
| Upper 32 MiB `.locale_data` used / headroom | `2,597,428 B` / `14,179,788 B` (`13.52 MiB`) | `0 B` / `0 B` |
| EWRAM used / headroom (`256 KiB` limit) | `260,732 B` / `1,412 B` | `259,088 B` / `3,056 B` |
| IWRAM used / stack headroom (`__sp_usr = 0x03007E00`) | `27,888 B` / `4,368 B` (`>= 4,096 B`) | `26,608 B` / `5,648 B` |
| Permanent / chapter flag bytes | `32 B` (`>= 25 B`) / `16 B` (`>= 5 B`) | `32 B` / `16 B` |
| Blue unit slots (`gUnitArrayBlue`) | `62` (`>= 26`) | `62` |

Backup release profiles (`en-backup`, `ja-backup`, `zh-Hans-backup`) all evaluate
cleanly via Make (`32M`, epoch `256`, 22 chapter sources, exact locale defaults).

## Build and Verification

```bash
# Build primary (32 MiB trilingual) and reference (16 MiB isolation control) release ROMs
make expansion-modern-rom FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=release MODERN_ABI=aapcs -j$(nproc)
make expansion-modern-rom FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=reference MODERN_CONFIG=release MODERN_ABI=aapcs -j$(nproc)

# Run complete integrated assets/catalog, 22-chapter native C, and profile/budget checks
python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-all

# Run live ARM7TDMI libmGBA target-ROM Alpha qualification (continuous 22-ch & 20-ch chains + checkpoints)
python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-m10-emulator

# Run standalone continuous 22-ch Path A & 20-ch Path B live ARM7TDMI target-ROM chains
python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-m10-continuous

# Run M10 unittest suite
python3 -m unittest scripts.localization.game_catalog.tests.test_grado_m10_playable_alpha -v
```

## Tester-Facing Case (`TC-GRADO-M10-001`)

- **Case ID:** `TC-GRADO-M10-001` (Issue `#338`, Umbrella `#311`)
- **Tester-facing contract mapping:** `TEST-CH00-MAIN`, `TEST-CHFINAL-MAIN`, `TEST-SUPPORT-ALL`, `TEST-END-ALL`, `TEST-ECONOMY`.
- **Supported profiles:** `FE8_PROJECT=restoration-of-grado` `FE8_PROJECT_PROFILE=primary` (`en,ja,zh-Hans`, 32 MiB, schema v1 epoch `256`); Make-evaluated backup profiles `en-backup`, `ja-backup`, `zh-Hans-backup`; negative controls `FE8_PROJECT=default` and `FE8_PROJECT_PROFILE=reference` (16 MiB).
- **Prerequisites & clean state:** Clean checkout with modern `arm-none-eabi` toolchain, host tools (`make -f make_tools.mk`), host `gcc`, and headless `libmGBA`; no persistent user SRAM required.
- **Exact steps:**
  1. Build both `primary` (32 MiB) and `reference` (16 MiB) release ROMs.
  2. Run `python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-assets` to validate all 22 chapter maps & 204 class-aware terrain-walkable deploy coordinates (including the `CH02.tmx` tile layer via `tmx-safe-v1`, per-chapter `TileConfiguration*.S`, and `src/data/movecost.json`), 27 authored portrait packages, 1,003 trilingual segments (`en`, `ja`, `zh-Hans`) with 0 English leakage and 0 missing CJK glyphs, 44 reciprocal support pairs (132 scenes), 74 ending scenes (`4 + 26 + 44`), 7 reserved support IDs absent, and 3,009 native C render probes.
  3. Run `python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-native` to compile and run the complementary host-linked C qualification (`Path A` 22-chapter full run with all 12 registered village closures validated against `TileConfiguration1` + `.mar` open-village tiles and wrong/null/unchanged-tile negative controls, `Path B` 20-chapter optional-skipped + 4-axis retreat + production `src/bmsave-bwl.c` SRAM BWL roundtrip/RAM-wipe/corruption negative control + `DisplayDefeatTalkForPid(GRADO_CHAR_AMELIA)` Game Over routing, `Path C` all 4 parallel directions + full support/ending tables).
  4. Run `python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-budgets` to verify Make configuration across all 5 Grado profiles + `default`, embedded `ExpansionMetadata` profile/locale/ABI/config binding via `verify_rom_header(..., expected_metadata=...)` (rejecting mutually matching `en-backup`, ABI, and default-locale mismatches), byte-for-byte ELF-to-ROM `PT_LOAD` binding, strict `gGradoCompiledSaveCompatEpoch` ROM reads, and exact linked ELF/ROM budgets on built `primary` and `reference` artifacts.
  5. Run `python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-m10-emulator` to execute: (a) the live ARM7TDMI `pClassData->pMovCostTable[0]` terrain passability self-test (`27`/`30`/`34` impassable, `32`/`36`/`62` passable, `ram_mutations=0`), (b) BOTH RAM-assisted `transition_smoke` sweeps (22-ch Path A and 20-ch Path B from clean blank SRAM with 0 `chapterIndex` overwrites and 21/19 true cold-reboot `ReadGameSave(0)` SRAM reloads verifying full unit/support/flag/gold equality), (c) BOTH zero-cheat `legal_gameplay_campaigns` (`legal_full` 22-chapter optional-included `[0..21]` with `21/21` cold SRAM reloads AND `legal_main` 20-chapter main-only `[0..5, 7..19, 21]` with `19/19` cold SRAM reloads, both with `ram_mutations=0`, Options & Prep-Screen squad selection via keypad, and ending at `MNC4` -> Credits -> `StartCharacterEndings`, failing closed if either path is incomplete or diverges), PLUS all 16 focused live ARM7TDMI `libmGBA` scenarios on the built 32 MiB `primary` ROM.
  6. Run `python3 -m unittest scripts.localization.game_catalog.tests.test_grado_m10_playable_alpha -v`.
- **Observable expected results:**
  - **`TEST-CH00-MAIN`:** Live New Game boot enters `CH-00` Turn 1 (`0G`, `16x12` map, Amelia/Duessel/Natasha loaded) in `en`, `ja`, and `zh-Hans`; continuous native Path A starts cleanly at `CH-00` and transitions via `MNC2` across all 22 chapters.
  - **`TEST-ECONOMY`:** Continuous Path A reaches `40,800G` at `CH-18` and `42,300G` at `CH-FINAL` across all 8 shops (4 Armories + 4 Vendors) & 19 scripted chests; Path B (skipping `CH-05X`/`CH-18X`) clears `CH-FINAL` at `39,800G` with zero softlock; live ARM7TDMI confirms `CH-05 -> CH-05X` gold persistence (`9,500G`), `CH-08` Armory availability (`Vendor` absent), and `CH-15` Chest `+1,200G` (`30,800G -> 32,000G`).
  - **`TEST-SUPPORT-ALL`:** All 26 playable owners, 44 reciprocal pairs (132 non-empty Huffman-decoded C/B/A conversations), 7 reserved support IDs absent, and A-rank support carryover through 9 inter-chapter SRAM roundtrips into paired ending cards (`Amelia x Duessel` and `Rein x Reva`) are verified in the host-linked C harness (`check-native`), while live ARM7TDMI `check-m10-emulator` specifically verifies the seeded `Amelia x Duessel` A-rank paired ending card (`CENTRAL`, `idx=0`) and Duessel-retired solo fallback (`RECKONING`, `idx=44`).
  - **`TEST-END-ALL` & `TEST-CHFINAL-MAIN`:** All 4 parallel directions (`CENTRAL`, `AUTONOMY`, `FOREIGN`, `RECKONING`) complete `CH-18 -> CH-FINAL -> MNC4 -> StartCharacterEndings` (bypassing `CH-18X`) in the host-linked C harness (`RunPathC_FourDirectionsAndFullTables`, covering all 14 overlay domains and all 74 ending scenes `4 + 26 + 44`); live ARM7TDMI `check-m10-emulator` verifies `CENTRAL` (22-chapter optional-included `CH-18 -> CH-18X -> CH-FINAL -> MNC4 -> StartCharacterEndings` in `transition_smoke` and zero-cheat `legal_full`, plus live trilingual `en`/`ja`/`zh-Hans` CH-FINAL ending rendering) and `RECKONING` (20-chapter optional-skipped `CH-18 -> CH-FINAL -> MNC4 -> StartCharacterEndings` in `transition_smoke` and zero-cheat `legal_main`, plus Duessel-retired solo fallback; live ARM7TDMI `AUTONOMY`/`FOREIGN` ending checks are covered in M8/M12), with `GRADO_FLAG_FINAL_ENDING == STATE-DIRECTION` and distinct national + direction-sensitive character/paired epilogues.
  - **Alpha boundary declaration:** Every verifier JSON output explicitly reports `"release_qualification_status": "alpha-only-not-distributable"` and enumerates remaining Beta (`#339`), RC (`#340`), and Release (`#341`) criteria.
- **Negative controls:**
  - Invalid 5th national direction (`5`) is rejected by `GradoCh18_ApplyDirectionChoice(5)` (no 5th/true ending).
  - Amelia defeat routed through production `DisplayDefeatTalkForPid(GRADO_CHAR_AMELIA)` (with event execution enabled across `gDefeatTalkList` wildcard `0xFF`, `CH-00`, and `CH-01`) sets `EVFLAG_GAMEOVER` and triggers Game Over, whereas non-lord (`GRADO_CHAR_ODO`), unlisted PID (`0xFE`), all 4 core retreats (`Duessel`, `Natasha`, `Knoll`, `Cormag`), and ordinary ally permadeaths (`Odo`, `Rein`, `L'Arachel`) never trigger Game Over or softlock.
  - Production `src/bmsave-bwl.c` SRAM BWL zeroing negative control proves that wiping SRAM `pidStats` and reloading via `ReadPidStats` loses Odo/Rein/L'Arachel death locations and death-chapter titles.
  - Village-closure `MapChange` validator negative controls prove that `NULL` `.data`, unchanged open-village tiles (`0x0DA0`), zero no-op tiles (`0x0000`), and wrong terrain tiles (`0x0004` chest / `0x0050` cliff) are all rejected.
  - Character-ending pointer validation (`validate_character_ending_pointer`) rejects `NULL`, misaligned pointers, paired indices (`0..43`) when expecting solo, the `CHARACTER_ENDING_NONE` sentinel at index `70`, and out-of-table pointers, requiring exact aligned entries in `44..69` for solo fallbacks.
  - Retired Cormag blocks Falk recruitment in `CH-07`; dead Rein disqualifies the `Rein x Reva` A-rank paired card; retired Duessel disqualifies `Amelia x Duessel` live on ARM7TDMI (`RECKONING` solo fallback `idx=44`).
  - Mutually matching `en-backup` (English-only) ROM/ELF pairs, ABI (`apcs-gnu`), and default-locale (`ja`) mismatches are rejected by `verify_rom_header(..., expected_metadata=...)` when inspecting for `primary`.
  - Cold-reboot SRAM reload corruption negative controls (`unit_support`, `perm_flag`, `unit_pid`, `gold` — all preserving `chapterIndex` and recomputed `SaveBlockInfo.checksum32` — plus `raw_checksum`) are all rejected by the live cold-reload verifier.
  - Incomplete/wrong-mode legal campaign negative controls prove that a partial 17-chapter defeated run (`game_over_lord_defeated`), a 20-chapter main-only sequence submitted as `legal_full`, a 22-chapter full sequence submitted as `legal_main`, non-zero `ram_mutations`, and a live truncated `--mode legal_full --max-chapters 1` driver run all fail M10 qualification closed.
  - Missing built `primary`/`reference` ROM or ELF, mismatched ROM/ELF `PT_LOAD` pairs, missing/wrong-size/out-of-bounds/mismatched `gGradoCompiledSaveCompatEpoch`, unmet chapter victory conditions, and impassable deploy tiles (e.g. foot unit on `TileConfiguration1` cliff `0x0050` or `CH02.tmx` `TileConfiguration10` wall) all fail closed; `FE8_PROJECT=default` and `FE8_PROJECT_PROFILE=reference` exclude all Grado gameplay chapters and providers.
- **Dependencies & conflicts:** Stacked on M9 (`#337`). Uses only project-scoped Grado providers under `examples/restoration-of-grado/`; preserves Grado schema v1 (`EXPANSION_SAVE_COMPAT_EPOCH=256`) and leaves `FE8_PROJECT=default` untouched.
- **Automation mapping:** Automated end-to-end by `examples/restoration-of-grado/m10/verify_m10_slice.py`, `examples/restoration-of-grado/m10/m10_live_campaign_driver.c`, `examples/restoration-of-grado/m10/test_m10_playable_alpha.c`, and `scripts/localization/game_catalog/tests/test_grado_m10_playable_alpha.py`.
- **Known limitations & open Beta / RC / Release exclusions:**
  - **M11 Beta (`#339`):** Full Beta QA regression across all 3 difficulties and edge-case combat/AI/UI paths, human native-speaker LQA across `en`/`ja`/`zh-Hans` (`TEST-I18N-LQA`), and human subjective visual, portrait, audio, UX, and pacing review remain open.
  - **M12 Release Candidate (`#340`):** Full 4-profile built-ROM RC freeze (`primary`, `en-backup`, `ja-backup`, `zh-Hans-backup`) and real GBA hardware / flashcart / multi-emulator soak testing remain open.
  - **M13 Release & Packaging (`#341`):** Clean-room UPS/BPS release patch generation against legally owned `baserom.gba`, checksums, legal/provenance clearance, and public distribution packaging remain open.
  - Live `check_m10_profiles_and_budgets` and `check_m10_emulator` require freshly built `primary` and `reference` release ROMs/ELFs under `build/projects/restoration-of-grado/`.

## Tester-Facing Case (`TC-GRADO-PRESENTATION-001`)

- **Case ID:** `TC-GRADO-PRESENTATION-001` (Issue `#564`, Umbrella `#311`)
- **Supported profiles:** `FE8_PROJECT=restoration-of-grado` `FE8_PROJECT_PROFILE=primary` (`en,ja,zh-Hans`, 32 MiB, schema v1 epoch `256`), plus unselected `FE8_PROJECT=default` negative control.
- **Prerequisites & clean state:** Clean checkout with Python 3, host `gcc`, and (for live ARM7TDMI verification) a built `primary` release ROM/ELF and headless `libmGBA`.
- **Exact steps:**
  1. Run `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_presentation_bgm -v`.
  2. Verify `python3 examples/restoration-of-grado/text/adapter.py check-release`.
- **Observable expected results:**
  - All 22 chapters' compiled `.prepScreenNumber` fields in `providers/chapterdata.c` decode via FE8's `(n >> 1, bool(n & 1))` rule (`src/prep_menuproc.c:PutPrepChapterSprite_Default`) to exact chapter numbers (`CH-00 -> (0, False)`, `CH-03 -> (3, False)`, `CH-05X -> (5, True)`, `CH-18X -> (18, True)`, `CH-FINAL -> (19, False)` at `CHAPTER_E_21` / `PREP_KIND_FINAL_MAP`).
  - All 22 `UI-TITLE-CH-*` entries in `en`, `ja`, and `zh-Hans` include consistent trilingual chapter numbering (`Prologue:` / `序章 `, `Ch.1:`..`Ch.18:` / `第1章 `..`第18章 `, `Ch.5x:` / `Ch.18x:` / `第*章外伝 ` / `第*章外传 `, `Final:` / `終章 ` / `终章 `), have zero missing CJK glyphs, and measure `<= 192 px` (`GRADO_TITLE_TEXT_TILES = 24`) under real FE8 Latin + Grado CJK system glyph metrics.
  - Preprocessed FE8 `EventScr` bytecode across all 22 `ch*_events.c` files (including expanded `GRADO_END_BOX` national ending macros) contains zero bare uncentered `TUTORIALTEXTBOXSTART` boxes (`EVT_SLOT_B == 0xFFFFFFFF`), zero unframed speakerless `TEXTSTART` narrations, and zero portrait dialogues misrouted to `TUTORIALTEXTBOXSTART`.
  - `CH-00` opening plays `SONG_SORROW` (`0x29`) for Vigarde & Lyon's funeral, switches to `SONG_TENSION` (`0x25`) between `TEXTEND` and `TEXTCONT` on the raider ambush, uses solemn `SONG_CONFRONT_THE_PAST` (`0x12`) on Turn 1 Player Phase (never `SONG_DISTANT_ROADS`), all 22 chapters have valid non-zero map/opening/ending BGM IDs, and real `GetBanimBossBGM()` in `providers/banim-efxsound.c` resolves valid boss battle BGM for all 23 Grado bosses (including CH-17 Glen & Valter phantoms).
  - Live ARM7TDMI `libmGBA` execution on the built `primary` ROM observes `SONG_SORROW (0x29) -> SONG_TENSION (0x25) -> centered scroll box (0x0110) -> SONG_CONFRONT_THE_PAST (0x12)` in exact causal order.
- **Negative controls:** Uncentered `TUTORIALTEXTBOXSTART` and bare `TEXTSTART` on speakerless narration are rejected by the bytecode auditor; non-boss ally `GRADO_CHAR_AMELIA` returns `-1` from `GetBanimBossBGM()`; default framework `src/chapterdata.c` and `src/banim-efxsound.c` remain untouched.
- **Dependencies & conflicts:** Project-scoped behind `FE8_PROJECT=restoration-of-grado`; preserves Grado schema v1 (`EXPANSION_SAVE_COMPAT_EPOCH=256`) and default vanilla FE8 behavior.
- **Automation mapping:** Automated end-to-end by `scripts/localization/game_catalog/tests/test_grado_presentation_bgm.py`.
- **Known limitations:** Live ARM7TDMI RAM probe test skips cleanly when the `primary` release ROM/ELF is not built; subjective musical/aesthetic evaluation remains human playtesting.

## Tester-Facing Case (`TC-GRADO-REINFORCE-WARN-001`)

- **Case ID:** `TC-GRADO-REINFORCE-WARN-001` (Issue `#693`, Discussion `#559`)
- **Supported profiles:** `FE8_PROJECT=restoration-of-grado` (`primary`, `en-backup`, `ja-backup`, `zh-Hans-backup`; `release`/`debug`; standard & EZ-FLASH OMEGA), plus negative controls `FE8_PROJECT=default` and `FE8_PROJECT_PROFILE=reference`.
- **Prerequisites & clean state:** Clean repository checkout with Python 3 and host `gcc`/`cc`; optional freshly built `primary` 32 MiB release ROM for manual emulator inspection on Chapter 8 (Salt Road Rebellion) Easy vs Normal.
- **Exact steps:**
  1. Run the compiled all-chapters reinforcement-warning contract in the M10 native C suite:
     ```bash
     python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-native
     python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_m10_playable_alpha.GradoM10PlayableAlphaTests.test_m10_native_continuous_22_chapter_alpha_paths_and_defect_regressions -v
     ```
  2. Run the milestone native C suites covering `CH-00`..`CH-12`:
     ```bash
     python3 examples/restoration-of-grado/m1/verify_m1_slice.py check-native
     python3 examples/restoration-of-grado/m2/verify_m2_slice.py check-native
     python3 examples/restoration-of-grado/m3/verify_m3_slice.py check-native
     python3 examples/restoration-of-grado/m4/verify_m4_slice.py check-native
     ```
  3. Validate the synchronized trilingual Wiki chapter guides:
     ```bash
     python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate
     ```
  4. Optionally, boot Chapter 8 (Salt Road Rebellion) on **Easy** mode in an emulator, advance through Turn 3 Blue and Turn 4 Red, and verify that Turn 3 plays only the forged-seal resonance omen (`SCN-CH08-OMEN-LEDGER`) without the rebel reinforcement warning (`SCN-CH08-REINFORCE-WARN`), and Turn 4 Red spawns no reinforcements. Repeat on **Normal** with Krahl active and verify Turn 3 plays both the omen and warning before Turn 4 spawns the northern Salt Rebel.
- **Observable expected results:**
  - Across all 8 chapters with 1-turn-ahead reinforcement warnings (`CH-00`, `CH-01`, `CH-03`, `CH-04`, `CH-05`, `CH-06`, `CH-07`, `CH-08`) × 4 difficulty flag combinations (Easy, Easy+Tutorial, Normal, Hard) plus `CH-00`/`CH-01` unconsumed Normal Turn 4 shared-eligibility checks (`34` warning checks), every warning fires **if and only if** the corresponding wave satisfies its exact spawn condition on the immediately following wave turn (`firstSpawnTurn == warnTurn + 1`). In `CH-12` (`1` same-turn summon check, `35/35` total), Turn 3 Red summons and announces within the same event, showing `GRADO_MSG_SCN_CH12_SUMMON_WAVE` iff `Grado_LoadUnitsSafe` actually loads `> 0` phantoms.
  - `CH-06`, `CH-07`, and `CH-08` suppress `GRADO_MSG_SCN_CH0{6,7,8}_REINFORCE_WARN` and keep `GRADO_FLAG_CH0{6,7,8}_WARN == 0` on Easy mode (and in `CH-07`/`CH-08` whenever Baldric/Krahl already withdrew or fell before Turn 3), while preserving their Turn 3 narrative chapter omens (`OMEN_ECHO`, `OMEN_GLORY`, `OMEN_LEDGER`).
  - Easy-delayed chapters warn exactly one turn before their Easy first wave: `CH-00`, `CH-01`, and `CH-04` warn on Turn 2 Blue on Normal/Hard (before Turn 3 Red) and Turn 3 Blue on Easy (before Turn 4 Red); `CH-05` warns on Turn 3 Blue on Normal/Hard (before Turn 4 Red) and Turn 4 Blue on Easy (before Turn 5 Red).
  - `CH-00` leaves `GRADO_FLAG_CH00_WARN == 0` when Boss Raider is inactive; `CH-12` derives `EVT_SLOT_C`, `GRADO_FLAG_CH12_WARN`, and `GRADO_MSG_SCN_CH12_SUMMON_WAVE` from `Grado_LoadUnitsSafe() > 0` so zero-load terrain-blocked summons never emit a false announcement.
- **Negative controls:**
  - Pre-fix `ch06_events.c`, `ch07_events.c`, and `ch08_events.c` showed `REINFORCE_WARN` on Easy Turn 3 (and `ch07`/`ch08` showed it after Baldric/Krahl withdrew) despite zero Turn 4 spawns; pre-fix `ch00`/`ch01`/`ch04` (Turn 2) and `ch05` (Turn 3) warned one turn early on Easy before a zero-spawn turn; pre-fix `ch00` set `GRADO_FLAG_CH00_WARN` even with Raider dead; pre-fix `ch12` displayed `SUMMON_WAVE` even when boss NewLyon was dead, Turn 3 was replayed, or `Grado_LoadUnitsSafe` loaded zero phantoms due to blocked tiles.
  - All 12 negative controls (`reinforce_warn_neg_controls_verified == 12`) confirm zero false warnings, zero false warning flags, and zero-load suppression across dead/withdrawn commanders, early turns, blocked spawn tiles, and already-spawned waves.
- **Interactions & save compatibility:** Project-scoped under `examples/restoration-of-grado/`; dependencies: none; conflicts: none. Uses existing chapter-scoped `GRADO_FLAG_CH*_WARN` / `RWARN` bits with zero new flags, zero EWRAM/IWRAM/save/epoch (`256`) change, zero text/font change, and untouched vanilla `FE8_PROJECT=default` and archival lane.
- **Automation mapping:**
  - `python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-native` — `examples/restoration-of-grado/m10/test_m10_playable_alpha.c`
  - `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_m10_playable_alpha.GradoM10PlayableAlphaTests.test_m10_native_continuous_22_chapter_alpha_paths_and_defect_regressions -v` — `scripts/localization/game_catalog/tests/test_grado_m10_playable_alpha.py`
  - `python3 examples/restoration-of-grado/m2/verify_m2_slice.py check-native` — `examples/restoration-of-grado/m2/test_m2_early_campaign.c`
  - `python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate` — `examples/restoration-of-grado/wiki/chapters_i18n.py`
- **Cleanup & limitations:** Temporary build directories are cleaned up automatically on test exit. Automated native C tests exhaustively verify compiled `turnBasedEvents` and `EventScr` bytecode across all 9 warning/summon chapters and all difficulty/commander states; optional manual playtest on Chapter 8 Easy confirms live emulator presentation.

## Tester-Facing Case (`TC-GRADO-CURSOR-VISIBLE-001`)

- **Case ID:** `TC-GRADO-CURSOR-VISIBLE-001` (Issue `#697`, Discussion `#559`)
- **Supported profiles:** `FE8_PROJECT=restoration-of-grado` (`primary`, `en-backup`, `ja-backup`, `zh-Hans-backup`; `release`/`debug`; standard & EZ-FLASH OMEGA), plus negative controls `FE8_PROJECT=default` and `FE8_PROJECT_PROFILE=reference`.
- **Prerequisites & clean state:** Clean repository checkout with Python 3 and host `gcc`/`cc`; optional freshly built `primary` 32 MiB release ROM + `ch09_the_white_tents.sav` for live emulator verification on Chapter 9 (*The White Tents*).
- **Exact steps:**
  1. Run the compiled 22-chapter opening-sprite and 16-site visible-cursor contract in the M10 native C suite (linked against real `src/bmudisp.c` and all 22 `ch*_events.c`):
     ```bash
     python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-native
     python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_m10_playable_alpha.GradoM10PlayableAlphaTests.test_m10_native_continuous_22_chapter_alpha_paths_and_defect_regressions -v
     ```
  2. Run the preprocessed 32-bit `EventScr` bytecode audit across all 22 chapters' `CUMO_CHAR` sites and returning-ally join/spotlight scenes:
     ```bash
     python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeHostTests.test_tc_grado_returning_join_001_all_13_returning_allies_have_pre_prep_join_scenes -v
     ```
  3. Optionally, boot Chapter 9 (*The White Tents*) on the rebuilt `primary` ROM and advance through the pre-prep opening cutscene: observe Elna, Artur `(10, 8)`, both doctors, and all 4 enemies visibly rendered on the map when `FADU(16)` fades in, and observe the cursor highlighting Artur's visible Green Monk sprite at `(10, 8)` before `SCN-CH09-OPEN-ARTUR`.
- **Observable expected results:**
  - Across all 22 Restoration of Grado chapters (`opening_map_sprites_chapters_verified == 22`), `ASMC(GradoChXX_InitOpening*)` calls `Grado_RefreshMapUnits()` (`RefreshEntityBmMaps()` + `RefreshUnitSprites()`) before the first `FADU(16)`, so `gSMSHandleArray[0].pNext != NULL` and every unhidden loaded unit is present in `gBmMapUnit[y][x]` with an active unhidden `pMapSpriteHandle` at `(x * 16, y * 16)` from the first visible frame (eliminating both CH-09's empty-map cursor and CH-06/08/12/13/15's pre-`LOAD1` empty-map pop-in).
  - Across all 16 `CUMO_CHAR` sites campaign-wide (`visible_cursor_sites_verified == 16`: 6 pre-prep opening scenes in CH-06/08/09/12/13/15 + 10 mid-chapter scenes in CH-00 ×2, CH-01 ×2, CH-02 ×2, CH-03 ×2, CH-04 ×1, CH-18 ×1), every site is gated by `SVAL(EVT_SLOT_2, pid)` -> `ASMC(Grado_SlotCIsUnitVisibleOnMap)` -> `BEQ(lbl, EVT_SLOT_C, EVT_SLOT_0)` and executes cleanly with the target unit visibly rendered at its exact tile.
  - On live ARM7TDMI `libmGBA` execution of CH-09 (`ch09_the_white_tents.sav`), `gSMSHandleArray[0].pNext != 0` and `Artur->pMapSpriteHandle != 0` at `(10, 8)` before `FADU(16)` and throughout `CAMERA_CAHR(ARTUR)` + `CUMO_CHAR(ARTUR)`.
- **Negative controls:**
  - Pre-fix `master @ 44b4f62c0` left `gSMSHandleArray[0].pNext == 0x00000000` and `Artur->pMapSpriteHandle == 0x00000000` while `CUMO_CHAR(GRADO_CHAR_ARTUR)` placed the cursor on empty tile `(10, 8)` during CH-09's opening cutscene, and left all 22 chapters' pre-prep openings with zero sprites at `FADU(16)`.
  - All 8 automated C negative controls (`visible_cursor_neg_controls_verified == 8`) confirm that unrefreshed `LoadUnits()` (exact pre-fix defect), `US_HIDDEN`, `US_DEAD` (including CH-18 Lund), `US_NOT_DEPLOYED`, `US_RESCUED`, `US_BIT9`, `HideUnitSprite()` (`config & 0x80`), and stale sprite-display coordinates / cleared `gBmMapUnit` all return `FALSE` from `Grado_IsUnitVisibleOnMap()` and skip `CAMERA_CAHR`/`CUMO_CHAR` cleanly without selecting an empty tile or raising `EVC_ERROR`.
  - Bytecode negative controls confirm dropping `BEQ` or weakening `SVAL`/`ASMC(Grado_SlotCIsUnitVisibleOnMap)` back to `CHECK_ALIVE` fails `test_grado_narrative_bindings.py`.
- **Interactions & save compatibility:** Project-scoped under `examples/restoration-of-grado/`; dependencies: none; conflicts: none. Preserves carried-over Blue roster `US_HIDDEN` state before `EventScr_CommonPrep`, CH-02's 3 valid Armory landmark `CUMO_AT(1, 10)` highlights, Grado save schema v1 (`EXPANSION_SAVE_COMPAT_EPOCH=256`), zero EWRAM/IWRAM/text/font/archival impact, and untouched vanilla `FE8_PROJECT=default`.
- **Automation mapping:**
  - `python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-native` — `examples/restoration-of-grado/m10/test_m10_playable_alpha.c`
  - `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_m10_playable_alpha.GradoM10PlayableAlphaTests.test_m10_native_continuous_22_chapter_alpha_paths_and_defect_regressions -v` — `scripts/localization/game_catalog/tests/test_grado_m10_playable_alpha.py`
  - `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeHostTests.test_tc_grado_returning_join_001_all_13_returning_allies_have_pre_prep_join_scenes -v` — `scripts/localization/game_catalog/tests/test_grado_narrative_bindings.py`
- **Cleanup & limitations:** Temporary build and unittest scratch directories are removed automatically on test exit. Automated host C (linked against real `src/bmudisp.c`), 22-chapter `EventScr` bytecode auditing, and live ARM7TDMI `libmGBA` verification deterministically cover every opening map refresh and every `CUMO_CHAR` site.

## Tester-Facing Case (`TC-GRADO-RECRUIT-BGM-001`)

- **Case ID:** `TC-GRADO-RECRUIT-BGM-001` (Issue `#699`, Discussion `#559`)
- **Supported profiles:** `FE8_PROJECT=restoration-of-grado` (`primary`, `en-backup`, `ja-backup`, `zh-Hans-backup`; `release`/`debug`; standard & EZ-FLASH OMEGA), plus negative controls `FE8_PROJECT=default` and `FE8_PROJECT_PROFILE=reference`.
- **Prerequisites & clean state:** Clean repository checkout with Python 3 and host `gcc`/`cc`; optional freshly built `primary` 32 MiB release ROM + `libmGBA` for live ARM7TDMI verification of Chapter 9 (`ch09_the_white_tents.sav`) and BGM1/BGM2 openings (`ch03_wyverns_return.sav`, `ch06_renais_envoys.sav`).
- **Exact steps:**
  1. Run the compiled all-chapters character join/recruitment BGM contract in the M10 native C suite:
     ```bash
     python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-native
     python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_m10_playable_alpha.GradoM10PlayableAlphaTests.test_m10_native_continuous_22_chapter_alpha_paths_and_defect_regressions -v
     ```
  2. Run the preprocessed 32-bit FE8 `EventScr` BGM bytecode + `sound/song_table.s` player-slot audit and returning-join verification:
     ```bash
     python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_presentation_bgm scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeHostTests.test_tc_grado_returning_join_001_all_13_returning_allies_have_pre_prep_join_scenes -v
     ```
  3. Optionally, load Chapter 9 (`ch09_the_white_tents.sav`) on the rebuilt `primary` release ROM, enter Turn 1 Player Phase, move Amelia from `(7, 8)` to `(6, 8)`, and select Talk -> Elna `(5, 8)`, confirming `gSoundSt.songId` transitions `0x0011` (`SONG_SHADOWS_APPROACH`) -> `0x0030` (`SONG_COMRADES`) during recruitment dialogue -> `0x0011` (`SONG_SHADOWS_APPROACH`) on completion with `gMPlayInfo_BGM2` actively resuming.
- **Observable expected results:**
  - All 18 character join/recruitment event scripts across CH-01, CH-02, CH-03, CH-04, CH-05, CH-06, CH-07, CH-08, CH-09, CH-12, CH-13, and CH-15 covering all 23 post-prologue joining playable characters (`recruit_join_bgm_scripts_verified == 18`, `recruit_join_bgm_allies_verified == 23`; plus 3 CH-00 starters = all 26 playable characters) play `SONG_COMRADES` (`0x30`) during recruitment dialogue and restore or transition BGM with active m4a playback.
  - All 12 `BGM2` (`ms=1`)-backed override join scripts (`CH-01 VisitV2` Amelia branch, `CH-02 TalkOdoByDuessel/Amelia`, `CH-02 TalkPerrinByAmelia/Duessel`, `CH-04 TalkRein`, `CH-05 TalkVera`, `CH-07 TalkFalk` Cormag branch, `CH-08 Opening` over `SONG_TENSION`, `CH-08 TalkHalric`, `CH-09 TalkElna`, `CH-09 TalkArtur`) emit balanced `MUSS(SONG_COMRADES)` -> `STAL(33)` -> join `TEXTSHOW` -> `MURE(0x2)` interrupting an `ms=1` (`gMPlayInfo_BGM2`) track.
  - All 6 `BGM1` (`ms=0`) / cutscene `MUSC`-transition join scripts (`CH-02 Ending` Knoll, `CH-03 Opening` Cormag [both default & `LOCAL` legitimacy paths], `CH-06 Opening`, `CH-12 Opening`, `CH-13 Opening`, `CH-15 Opening`) transition cleanly via `MUSC(SONG_COMRADES)` -> `MUSC(<restored/epilogue song>)` with zero `MUSS`/`MURE`, avoiding `MURE` silencing `gMPlayInfo_BGM1`.
  - Across all 22 chapters, zero `EventScr` arrays call `MUSS` while active BGM plays on `gMPlayInfo_BGM1` (`ms=0`).
- **Negative controls:**
  - Pre-fix `EventScr_GradoCh09_TalkElna` (and 11 other join/recruit scripts) left map/scene BGM unchanged (`0x0011` in live CH-09) without playing `SONG_COMRADES`; pre-fix `CH-06`/`CH-12`/`CH-13`/`CH-15` openings called `MUSS`/`MURE` over `ms=0` (`BGM1`) tracks, dropping post-`MURE` audio to dead silence (`gMPlayInfo_BGM1` & `gMPlayInfo_BGM2` both inactive).
  - All 15 native C negative controls (`recruit_join_bgm_neg_controls_verified == 15`) confirm non-recruiting branches (CH-01 non-Amelia V2, CH-07 Amelia -> Falk with Cormag active or retired) and non-recruit enemy persuasion talks (CH-03 TalkKahn, CH-07 TalkOran, CH-13 TalkOldGuard) emit zero `MUSS`/`MURE`, and synthetic missing-BGM, unbalanced-`MUSS`, missing-`STAL`, `MUSS`-over-`BGM1` (`MUSC` and `EV_CMD_BGMCHANGE_13` `MUSCFAST`), and `EV_CMD_BGMCHANGE_13` fade-out (`0x7FFF` / `SONG_SILENT`) fixtures (before `MUSS`, inside `MUSS..MURE`, in BGM1 openings, and in Knoll's ending) all fail closed in both native C and Python bytecode audits.
- **Interactions & save compatibility:** Project-scoped under `examples/restoration-of-grado/`; dependencies: none; conflicts: none; preserves Grado schema v1 (`EXPANSION_SAVE_COMPAT_EPOCH=256`), zero EWRAM/IWRAM/save/text/font/archival impact, and untouched vanilla `FE8_PROJECT=default`.
- **Automation mapping:**
  - `python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-native` — `examples/restoration-of-grado/m10/test_m10_playable_alpha.c`
  - `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_m10_playable_alpha.GradoM10PlayableAlphaTests.test_m10_native_continuous_22_chapter_alpha_paths_and_defect_regressions -v` — `scripts/localization/game_catalog/tests/test_grado_m10_playable_alpha.py`
  - `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_presentation_bgm -v` — `scripts/localization/game_catalog/tests/test_grado_presentation_bgm.py`
  - `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeHostTests.test_tc_grado_returning_join_001_all_13_returning_allies_have_pre_prep_join_scenes -v` — `scripts/localization/game_catalog/tests/test_grado_narrative_bindings.py`
- **Cleanup & limitations:** Temporary build and unittest scratch directories are removed automatically on test exit. Automated native C execution, preprocessed EventScr + `sound/song_table.s` audits, and live ARM7TDMI `gSoundSt` / `gMPlayInfo_BGM{1,2}` probes deterministically cover all 18 join scripts; subjective acoustic mix balance remains part of human playtesting under Discussion `#559`.



