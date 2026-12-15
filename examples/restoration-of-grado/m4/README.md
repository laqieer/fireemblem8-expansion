# Restoration of Grado — M4 Crisis Arc (CH-09 / CH-10 / CH-11 / CH-12)

Tracks [issue #332](https://github.com/laqieer/fireemblem8-expansion/issues/332)
(`TC-GRADO-M4-001`), extending the M3 mid-campaign (`#331`) through the
four-chapter crisis arc:

- **CH-09 (`GRADO_CHAPTER_CH09 = 10`, `Ch9EirikaMap`, 16×12):** Elna (`63`) and
  Artur recruitments, Relief Station House visit at `(13, 3)` (`+500G` once and
  unlocks the conditional CH-09 Vendor on `(13, 3)` via `VendorCommandUsability`),
  non-infinite `AREA(EVFLAG_TMP(22))` depot recapture at `(8, 2)` (re-armed on
  Blue turn start if unretaken) with Restore Staff (`GIVEITEMTO`), and the
  4-condition `GRADO_FLAG_CH09_MEDNET` (`STRONG` / `BASE` / `WEAK`) medical
  network evaluator persisted across SRAM.
- **CH-10 (`GRADO_CHAPTER_CH10 = 11`, `Ch10EirikaMap`, 17×12):** Public trial
  with 3 localized Witnesses (`0x9A`), scripted chests via
  `StartAvailableTileEvent` / `StartAvailableChestTileEvent` applying open-chest
  `struct MapChange` tile changes (`0x0004`, `TERRAIN_CHEST_EMPTY`) via
  `CallTileChangeEvent`, non-lethal Weiss (`67`) withdrawal via
  `gDefeatTalkList` event override, idempotent `+500G` clear reward, and 3-way
  `CHOICE-TRUTH` (`FULL` / `LIMITED` / `SEALED`) with `EVBIT_MODIFY(0x1)`
  no-skip lock across selection, `TRUTH_*_CONFIRM` prompts, and Yes/No loops,
  plus explicit witness-loss collapse directly to `SEALED` (skipping the choice
  menu) without Game Over or soft-lock.
- **CH-11 (`GRADO_CHAPTER_CH11 = 12`, `Ch12EirikaMap`, 20×13):** Cross-chapter
  `GRADO_FLAG_CH09_MEDNET` grain-wagon HP (`25 / 20 / 15`) on localized Grain
  Wagons (`0x9C`), `STATE-RENAIS == FULL` `+1,000G` famine relief subsidy paid
  strictly post-Prep (`GradoCh11_PayPostPrepSubsidy` after
  `CALL(EventScr_CommonPrep)` so Prep save/reload cannot double-pay), escort
  grain-delivery gate on `Seize(18, 6)` and depot zone `(17, 5)..(19, 7)`
  (walking/dropped or rescued/carried by a Blue unit) plus post-action total
  convoy-loss `EVFLAG_GAMEOVER` check, Krahl's final lethal defeat
  (`GRADO_FLAG_CH11_KRAHL_DEAD`), and 3-way `CHOICE-RATION` (`CAPITAL` /
  `FRONTIER` / `EVEN`) with `EVBIT_MODIFY(0x1)` and `RATION_*_CONFIRM` prompts
  before Yes/No confirmation.
- **CH-12 (`GRADO_CHAPTER_CH12 = 13`, `Ch13EirikaMap`, 18×13):** Saleh and Ewan
  arrival, `BOSS-NEWLYON` (`72`) finite phantom-summon waves (Turn 6 suppressed
  when `STATE-TRUTH == FULL`), scripted chests with open-chest `struct MapChange`
  entries (`0x0004`), 4-axis active core denial count (`GRADO_FLAG_CH12_CORES`),
  and handoff to `CHAPTER_E_14` (CH-13).

## Build and Verification

```bash
# Build 14-chapter M4 release ROM (32 MiB, trilingual zh-Hans / en / ja)
make expansion-modern-rom MODERN_CONFIG=release \
  FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary

# Run M4 maps, portraits, roster, and strict-linked native C bytecode suite
python3 examples/restoration-of-grado/m4/verify_m4_slice.py check-all

# Run live ARM7TDMI libmGBA boot + progression + M4 ELF/ROM symbol check
python3 examples/restoration-of-grado/m4/verify_m4_slice.py check-m4-emulator \
  --rom build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.gba \
  --elf build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.elf

# Run M4 unittest suite
python3 -m unittest scripts/localization/game_catalog/tests/test_grado_m4_medical_truth_ration.py -v
```

## Tester-Facing Case (`TC-GRADO-M4-001`)

- **Linked Issue:** `#332`
- **Supported Profile / Artifact:** `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=release` (32 MiB ARM7TDMI ROM, trilingual `zh-Hans` / `en` / `ja`).
- **Prerequisites & Clean Start:** Clean modern build and freshly initialized SRAM save slot.
- **Steps:**
  1. Run `python3 examples/restoration-of-grado/m4/verify_m4_slice.py check-all` to verify all 4 M4 maps (`CH09..CH12`) + unit spawns, all 4 original 4-bit indexed PNG portraits (`elna=63`, `agitator=66`, `weiss=67`, `newlyon=72`), deterministic `characters.json`, and the strict-linked native C suite (`TEST-CH09-MAIN`, `TEST-CH10-MAIN`, `TEST-CH11-MAIN`, `TEST-CH12-MAIN`, `TEST-CH-TITLES-0..13`).
  2. Run `python3 examples/restoration-of-grado/text/adapter.py check-release` to prove all 402 trilingual segments (`3,816` release slots) pass 1,206/1,206 native C pixel render probes across `en`, `ja`, and `zh-Hans`.
  3. Build `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary` and run `verify_m4_slice.py check-m4-emulator` to confirm end-to-end live ARM7TDMI outcomes across CH-09..CH-12: localized chapter-title VRAM, CH-09 depot recapture + clear into CH-10 (plus Natasha combat-retreat negative control weakening persisted MEDNET), CH-10 Weiss combat withdrawal + `CHOICE-TRUTH` skip/cancel/confirm + witness-loss collapse control into CH-11, CH-11 Prep save/reload single-payout subsidy + Suspend/Resume + blocked-Seize control + grain delivery + `CHOICE-RATION` skip/cancel/confirm into CH-12, and CH-12 Turn-3/Turn-6 phantom summons + boss clear into `CHAPTER_E_14` (plus Knoll combat-retreat + Turn-6 suppression control reducing persisted denial total `CORES` 4 -> 3).
- **Expected Result:** Every map spawn and landmark sits on passable terrain; all 4 M4 portrait packages match `.pal` and `manifest.json`; CH-09 computes exact `STRONG`/`BASE`/`WEAK` medical network tiers; CH-10 persists all 3 `STATE-TRUTH` branches, collapses cleanly to `SEALED` on total witness loss without soft-lock, and withdraws Weiss non-lethally; CH-11 applies `25/20/15` wagon HP, pays `+1,000G` once under `STATE-RENAIS==FULL`, records Krahl's final defeat, and persists all 3 `STATE-RATION` branches; CH-12 suppresses Turn-6 summons under `STATE-TRUTH==FULL` and records 4-axis denial count across SRAM.
- **Negative Control:** Omitting the depot recapture or retiring Natasha yields `GRADO_MEDNET_WEAK`; killing all 3 CH-10 witnesses overrides an attempted `FULL` choice to `SEALED` without setting `EVFLAG_GAMEOVER`; `STATE-RENAIS != FULL` pays `0G`; `GradoChapterTitle_RenderToBuffer(..., 14)` returns `FALSE`.
- **Dependencies / Conflicts / Save Compatibility:** Depends on `#331` (M3), `#330` (M2), `#329` (M1), `#328` (M0B), `#327` (state schema), and `#316` (project overlay). No save-format bump beyond `FE8_EXPANSION_SAVE_COMPAT_EPOCH=256`.
- **Automation Mapping:** Automated by `examples/restoration-of-grado/m4/verify_m4_slice.py` and `scripts/localization/game_catalog/tests/test_grado_m4_medical_truth_ration.py`. Original GBA artwork and `TEST-I18N-LQA` acceptance are authorized autonomously under `#534`.
- **Known Limitations:** `CH-13`..`CH-FINAL` are delivered by M5 (`#333`) and M6 (`#334`).
