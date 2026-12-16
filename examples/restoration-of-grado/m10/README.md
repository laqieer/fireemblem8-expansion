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

Running the continuous 22-chapter integrated qualification exposed three real
cross-chapter production integration defects (all fixed in production code; `0`
open Alpha blockers remain):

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
     and live on ARM7TDMI (`CH-16` renders `"The Southern Fissure"`).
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

## Integrated Alpha Qualification Matrix (All 22 Chapters)

Freshly produced by executing the single continuous 22-chapter C state machine
(`examples/restoration-of-grado/m10/test_m10_playable_alpha.c`) linked against
all 22 production `ch*_events.c`, state/lifecycle/save (`src/bmsave.c`), flags,
chest dispatch, providers (`chapterdata`, `chapter_title`, `bmdifficulty`,
`bmmenu`, `worldmap_path`, `data_battlequotes`, `data_event_trigger`,
`ending_details`), `src/bmreliance.c`, `src/bmitem.c`, `src/bmtrick.c`, and
generated tables:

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

# Run live ARM7TDMI libmGBA target-ROM Alpha qualification (16 live scenarios incl. carried-forward SRAM chains)
python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-m10-emulator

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
  3. Run `python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-native` to compile and run the continuous 22-chapter native C qualification (`Path A` full 22-chapter run, `Path B` 20-chapter optional-skipped + 4-axis retreat + ordinary permadeath matrix, `Path C` all 4 parallel directions + full support/ending tables), dispatching all 50 chapter clears strictly through registered production event triggers (`AFEV` defeat-boss/rout/phantom, `Seize`, `AREA` escape/memories, `TURN` survival) with engine-driven `MNC2`/`MNC4` transitions and unmet-condition negative controls.
  4. Run `python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-budgets` to verify Make configuration across all 5 Grado profiles + `default`, byte-for-byte ELF-to-ROM `PT_LOAD` binding, strict `gGradoCompiledSaveCompatEpoch` ROM reads, and exact linked ELF/ROM budgets on built `primary` and `reference` artifacts.
  5. Run `python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-m10-emulator` to execute all 16 live ARM7TDMI `libmGBA` Alpha scenarios on the built 32 MiB `primary` ROM, including unmodified carried-forward Post-Chapter SRAM chains (`CH-05 -> CH-05X -> CH-06`, `CH-18 -> CH-18X -> CH-FINAL -> MNC4 -> paired CharacterEndings`, and optional-skipped `CH-18 -> CH-FINAL -> MNC4 -> solo CharacterEndings`).
  6. Run `python3 -m unittest scripts.localization.game_catalog.tests.test_grado_m10_playable_alpha -v`.
- **Observable expected results:**
  - **`TEST-CH00-MAIN`:** Live New Game boot enters `CH-00` Turn 1 (`0G`, `16x12` map, Amelia/Duessel/Natasha loaded) in `en`, `ja`, and `zh-Hans`; continuous native Path A starts cleanly at `CH-00` and transitions via `MNC2` across all 22 chapters.
  - **`TEST-ECONOMY`:** Continuous Path A reaches `40,800G` at `CH-18` and `42,300G` at `CH-FINAL` across all 7 shops & 19 scripted chests; Path B (skipping `CH-05X`/`CH-18X`) clears `CH-FINAL` at `39,800G` with zero softlock; live ARM7TDMI confirms `CH-05 -> CH-05X` gold persistence (`9,500G`), `CH-08` Vendor availability, and `CH-15` Chest `+1,200G` (`30,800G -> 32,000G`).
  - **`TEST-SUPPORT-ALL`:** All 26 playable owners, 44 reciprocal pairs (132 non-empty Huffman-decoded C/B/A conversations), 7 reserved support IDs absent, and A-rank support carryover through 9 inter-chapter SRAM roundtrips into paired ending cards (`Amelia x Duessel` and `Rein x Reva`), verified both natively and live on ARM7TDMI (`CENTRAL` paired card `idx=0`).
  - **`TEST-END-ALL` & `TEST-CHFINAL-MAIN`:** All 4 parallel directions (`CENTRAL`, `AUTONOMY`, `FOREIGN`, `RECKONING`) complete `CH-18 -> CH-18X -> CH-FINAL -> MNC4 -> StartCharacterEndings` with `GRADO_FLAG_FINAL_ENDING == STATE-DIRECTION`, distinct national + direction-sensitive character/paired epilogues, all 14 overlay domains, 74 ending scenes (`4 + 26 + 44`), and live trilingual (`en`/`ja`/`zh-Hans`) CH-FINAL ending rendering.
  - **Alpha boundary declaration:** Every verifier JSON output explicitly reports `"release_qualification_status": "alpha-only-not-distributable"` and enumerates remaining Beta (`#339`), RC (`#340`), and Release (`#341`) criteria.
- **Negative controls:**
  - Invalid 5th national direction (`5`) is rejected by `GradoCh18_ApplyDirectionChoice(5)` (no 5th/true ending).
  - Amelia defeat triggers Game Over (`EventScr_GradoCh00_GameOverAmelia`), whereas all 4 core retreats (`Duessel`, `Natasha`, `Knoll`, `Cormag`) and ordinary ally permadeaths (`Odo`, `Rein`, `L'Arachel`) never trigger Game Over or softlock.
  - Retired Cormag blocks Falk recruitment in `CH-07`; dead Rein disqualifies the `Rein x Reva` A-rank paired card; retired Duessel disqualifies `Amelia x Duessel` live on ARM7TDMI (`RECKONING` solo fallback `idx=44`).
  - Missing built `primary`/`reference` ROM or ELF, mismatched ROM/ELF `PT_LOAD` pairs, missing/wrong-size/out-of-bounds/mismatched `gGradoCompiledSaveCompatEpoch`, unmet chapter victory conditions, and impassable deploy tiles (e.g. foot unit on `TileConfiguration1` cliff `0x0050` or `CH02.tmx` `TileConfiguration5` wall) all fail closed; `FE8_PROJECT=default` and `FE8_PROJECT_PROFILE=reference` exclude all Grado gameplay chapters and providers.
- **Dependencies & conflicts:** Stacked on M9 (`#337`). Uses only project-scoped Grado providers under `examples/restoration-of-grado/`; preserves Grado schema v1 (`EXPANSION_SAVE_COMPAT_EPOCH=256`) and leaves `FE8_PROJECT=default` untouched.
- **Automation mapping:** Automated end-to-end by `examples/restoration-of-grado/m10/verify_m10_slice.py`, `examples/restoration-of-grado/m10/test_m10_playable_alpha.c`, and `scripts/localization/game_catalog/tests/test_grado_m10_playable_alpha.py`.
- **Known limitations & open Beta / RC / Release exclusions:**
  - **M11 Beta (`#339`):** Full Beta QA regression across all 3 difficulties and edge-case combat/AI/UI paths, human native-speaker LQA across `en`/`ja`/`zh-Hans` (`TEST-I18N-LQA`), and human subjective visual, portrait, audio, UX, and pacing review remain open.
  - **M12 Release Candidate (`#340`):** Full 4-profile built-ROM RC freeze (`primary`, `en-backup`, `ja-backup`, `zh-Hans-backup`) and real GBA hardware / flashcart / multi-emulator soak testing remain open.
  - **M13 Release & Packaging (`#341`):** Clean-room UPS/BPS release patch generation against legally owned `baserom.gba`, checksums, legal/provenance clearance, and public distribution packaging remain open.
  - Live `check_m10_profiles_and_budgets` and `check_m10_emulator` require freshly built `primary` and `reference` release ROMs/ELFs under `build/projects/restoration-of-grado/`.
