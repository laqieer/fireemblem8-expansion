# Restoration of Grado M8: Native Endings & State-Space Qualification (`#336`)

Tracks [issue #336](https://github.com/laqieer/fireemblem8-expansion/issues/336)
(`TC-GRADO-M8-001`), binding all **74 ending scenes** (**4** parallel national endings
with all **14** independent conditional overlay domains + **26** character solo endings
+ **44** paired endings) to real native FE8 consumers across `en`, `ja`, and `zh-Hans`,
and qualifying the entire `3^9 × 4 = 78,732` campaign state space without a second
persistent ending selector.

## Scope & Architecture

- **Four Parallel National Ending Scenes & 14 Independent Overlay Domains (`text/bindings.json`, `text/catalog.{en,ja,zh-Hans}.json`, `src/chfinal_events.c`):**
  - Imports all **161** reviewed trilingual national ending segments (`0x034B..0x03EB`) from
    `laqieer/Restoration_of_Grado-Design@7dbecc6c13` (`SCN-ENDING-CENTRAL`,
    `SCN-ENDING-AUTONOMY`, `SCN-ENDING-FOREIGN`, `SCN-ENDING-RECKONING`) while keeping
    existing M6 summary IDs (`0x0236..0x0239`) intact and unretired.
  - Spoken Ingrid (`FID_GradoIngrid`, `OpenMidLeft`) + Amelia (`FID_Amelia`, `OpenMidRight`)
    exchanges use `talk_dialogue_240` (`<= 240px`); narration and all 14 overlay domains use
    `box_dialogue_192` (`<= 192px`) with 100% `#326` CJK glyph coverage and zero English
    fallback leakage.
  - Every `TEXTSHOW(GRADO_MSG_SCN_ENDING_*)` in `EventScr_GradoChFinal_End{Central,Autonomy,Foreign,Reckoning}`
    and shared sub-scripts (`EventScr_GradoChFinal_SharedPostRoderich`,
    `EventScr_GradoChFinal_SharedMidRetreats`) is statically visible to `#374`/`#375`
    compiled text admission (`compiled_inputs.py`), driven by 17 typed `GradoChFinal_Read*`
    ASMCs reading real `GradoState_ReadSymbol` state.
- **Single Persistent Ending Selector & Fail-Safe Recovery (`src/chfinal_events.c`, `src/ch18_events.c`, `src/lifecycle.c`):**
  - `GRADO_FLAG_FINAL_ENDING` remains strictly derived 1:1 from `GRADO_STATE_DIRECTION`
    (`GRADO_ENDING(GRADO_FLAG_FINAL_ENDING, GRADO_STATE_DIRECTION)`). No second persistent
    selector and no hidden 5th/true ending exist.
  - **Missing-direction reopening (`GRADO_STATE_RECOVERY_REOPEN_DIRECTION`):**
    `GradoChFinal_RecordSealAndEnding` refuses to silently default unset/invalid
    `GRADO_STATE_DIRECTION` to `AUTONOMY`, returning `EVT_SLOT_C = 0`; `EventScr_GradoChFinal_Ending`
    loops back to `EventScr_GradoCh18_FourWayPrompt` until an explicit valid direction
    (`1..4`) is confirmed. `GradoCh18_ApplyDirectionChoice` rejects out-of-range values
    (`0`, `5`).
  - **Roderich & Lund missing recovery (`GRADO_STATE_RECOVERY_RODERICH_EXILED`, `GRADO_STATE_RECOVERY_LUND_ABANDONED`):**
    Post-resolve unset `GRADO_STATE_RODERICH` recovers strictly to `EXILED` with zero
    Silver Lance replay, zero inventory confiscation, and zero gold mutation; post-resolve
    unset `GRADO_STATE_LUND` recovers strictly to `ABANDONED`. Pre-resolve unset stays unset,
    valid states are never overwritten, and corrupt multi-bit or unsupported-epoch saves fail
    closed.
- **Unified Epilogue Pipeline (`providers/gamecontrol.c`, `providers/ending_details.c`):**
  - `EventScr_GradoChFinal_Ending` -> `MNC4` -> `CallGameEndingEvent` ->
    `StartEndingCredits` -> `StartEndingTurnRecordScreen` -> **`StartCharacterEndings`**
    (`gProcScr_CharacterEndings`) -> `MNTS(0x0)`, seamlessly presenting all 26 character
    and 44 paired ending cards after the national ending.

## Build and Verification

```bash
# Build primary (32 MiB, trilingual) and reference (16 MiB, negative control) release ROMs
make expansion-modern-rom FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=release MODERN_ABI=aapcs -j$(nproc)
make expansion-modern-rom FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=reference MODERN_CONFIG=release MODERN_ABI=aapcs -j$(nproc)

# Verify all 74 ending scenes, 161 national segments, 3,009 native render probes, and native C state-space suite
python3 examples/restoration-of-grado/m8/verify_m8_slice.py check-all

# Verify live ARM7TDMI libmGBA target-ROM execution across all 4 directions, reopen, EXILED no-replay, and trilingual rendering
python3 examples/restoration-of-grado/m8/verify_m8_slice.py check-m8-emulator

# Run M8 unittest suite
python3 -m unittest scripts.localization.game_catalog.tests.test_grado_m8_endings_statespace -v
```

## Tester-Facing Case (`TC-GRADO-M8-001`)

- **Case ID:** `TC-GRADO-M8-001` (Issue `#336`, Umbrella `#311`)
- **Supported profiles:** `FE8_PROJECT=restoration-of-grado` `FE8_PROJECT_PROFILE=primary` (`en,ja,zh-Hans`, 32 MiB, schema v1 epoch `256`) and negative controls `FE8_PROJECT=default` / `FE8_PROJECT_PROFILE=reference` (16 MiB).
- **Prerequisites & clean state:** Clean modern `arm-none-eabi` build of `primary` and `reference` profiles, host `gcc`, and headless `libmGBA`; no persistent SRAM required.
- **Exact steps:**
  1. Run `python3 examples/restoration-of-grado/m8/verify_m8_slice.py check-catalog` to verify all 74 ending scenes (`4 + 26 + 44`), 161 M8 national ending segments across `en`/`ja`/`zh-Hans`, zero English leakage, `text/adapter.py` binding validation, and 3,009/3,009 native C pixel render probes.
  2. Run `python3 examples/restoration-of-grado/m8/verify_m8_slice.py check-native` to compile and execute `m8/test_m8_endings_statespace.c` against real production Grado C sources (`TEST-END-ALL`, `TEST-STATE-REACHABILITY`, `TEST-STATE-OVERLAY`, `TEST-END-OVERLAY`, `TEST-END-COUNTRY`, `TEST-END-CHAR`, `TEST-END-PAIR`, `TEST-STATE-PAIRWISE`).
  3. Build both `primary` (32 MiB) and `reference` (16 MiB) release ROMs and run `python3 examples/restoration-of-grado/m8/verify_m8_slice.py check-m8-emulator` (`TEST-END-INENGINE`).
  4. Run `python3 -m unittest scripts.localization.game_catalog.tests.test_grado_m8_endings_statespace -v`.
- **Observable expected results:**
  - **`TEST-END-ALL`:** All `3^9 × 4 = 78,732` prior-choice × direction combinations reach exactly one national ending strictly equal to `STATE-DIRECTION` (`GRADO_FLAG_FINAL_ENDING == STATE-DIRECTION`), with zero direction lockouts and zero 5th/true ending.
  - **`TEST-STATE-REACHABILITY`:** All `4,608` boundary-prior × direction × 16 retreat × 3 Roderich × 3 Lund × 2 `CH-18X` vectors validate (`GRADO_STATE_LOAD_VALID`) and resolve cleanly; missing direction triggers `GRADO_STATE_RECOVERY_REOPEN_DIRECTION` and reopens `EventScr_GradoCh18_FourWayPrompt` across all 4 directions; post-resolve unset Roderich recovers to `EXILED` with byte-identical party gold, unit inventory, and convoy (zero Silver Lance replay or confiscation); post-resolve unset Lund recovers to `ABANDONED`.
  - **`TEST-STATE-OVERLAY` / `TEST-END-OVERLAY`:** All 14 independent overlay domains emit their exact `GRADO_MSG_SCN_ENDING_*` text IDs across all 4 directions (`220` bytecode runs) without inactive leaks and without altering `GRADO_FLAG_FINAL_ENDING`.
  - **`TEST-END-COUNTRY` / `TEST-END-CHAR` / `TEST-END-PAIR`:** All 4 national, 26 solo (Amelia lord/game-over, 4 cores wounded/retired, 21 others permadeath epitaph), and 44 paired endings resolve cleanly via real `providers/ending_details.c`, with every character appearing on exactly one card.
  - **`TEST-STATE-PAIRWISE`:** Complete 2-way covering array covers all `324/324` choice-pair interactions across real `CH-03`..`CH-FINAL` production C callbacks.
  - **`TEST-END-INENGINE`:** Real ARM7TDMI `libmGBA` execution proves all 4 national ending directions -> `MNC4` -> `gProcScr_CharacterEndings`, live missing-direction reopening (`EventScr_GradoCh18_FourWayPrompt` -> `FOREIGN`), live SRAM `EXILED` recovery with unchanged gold/inventory (`4321G`, Iron Lance + Vulnerary, zero Silver Lance), and live `ja` + `zh-Hans` trilingual `CH-FINAL` ending rendering.
- **Negative controls:**
  - Invalid direction values (`0`, `5`) are rejected without defaulting to `AUTONOMY`; unset direction never silently sets `GRADO_FLAG_FINAL_SEALED`.
  - Pre-resolve unset `STATE-RODERICH` / `STATE-LUND` remain unset; valid outcomes are never overwritten; corrupt multi-hot bits fail closed (`GRADO_STATE_LOAD_CONFLICT`); unsupported save epoch `2` fails closed (`GRADO_STATE_LOAD_INCOMPATIBLE`).
  - `FE8_PROJECT=default` and `FE8_PROJECT_PROFILE=reference` exclude all M8 narrative/event/ending providers.
  - Regenerating a retired M8 segment ID fails closed before modifying any catalog file.
- **Dependencies & conflicts:** Depends on M6 (`#334`) and M7 (`#335`). Preserves Grado schema v1 (`EXPANSION_SAVE_COMPAT_EPOCH=256`) and adds no second persistent ending selector or core compile flag.
- **Automation mapping:** Automated end-to-end by `examples/restoration-of-grado/m8/verify_m8_slice.py`, `examples/restoration-of-grado/m8/test_m8_endings_statespace.c`, and `scripts/localization/game_catalog/tests/test_grado_m8_endings_statespace.py`.
- **Known limitations:** Live target-ROM `check_m8_emulator` requires the built `primary` release ROM and ELF under `build/projects/restoration-of-grado/primary/release/aapcs/`; unit tests run it live whenever present and skip only the emulator sub-test when the ROM has not yet been built.
