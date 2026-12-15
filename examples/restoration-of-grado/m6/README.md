# Restoration of Grado — M6 Final Campaign (CH-17 / CH-18 / CH-18X / CH-FINAL)

Tracks [issue #334](https://github.com/laqieer/fireemblem8-expansion/issues/334)
(`TC-GRADO-M6-001`), completing all **22 playable chapters** (`CH-00` through
`CH-FINAL`) of *Restoration of Grado* across four parallel national endings:

- **CH-17 (`GRADO_CHAPTER_CH17 = 18`, `Ch18Map`, 20×14):** Five fallen-general
  phantoms (Valter, Selena, Caellach, Riev, Glen), living Duessel's stand,
  deferred post-combat wounded Roderich retreat, optional sacred twin chests
  (`Garm`, `Gleipnir`, `Master Seal` + `3,000G`), and the Relic Prayer Stele
  visibly unlocking optional gaiden `CH-18X` (`GRADO_FLAG_CH18X_OPEN`).
- **CH-18 (`GRADO_CHAPTER_CH18 = 19`, `Ch19Map`, 20×14):** Constitutional
  Assembly coup defense, delegate survival (`GRADO_FLAG_CH18_DELEGATES`), Elwin
  rescue, Duessel voluntary abdication vs forced transition, complete human
  antagonist resolutions (`STATE-RODERICH`, `STATE-LUND`), and
  **`TEST-CHOICE-FOURWAY`** (`CHOICE-CONSTITUTION` -> `GRADO_STATE_DIRECTION`
  across `CENTRAL`, `AUTONOMY`, `FOREIGN`, `RECKONING`, with `EVBIT_MODIFY(0x1)`
  confirm/cancel loop and NO "true ending"), branching to `CH-18X` when unlocked
  or straight to `CH-FINAL`.
- **CH-18X (`GRADO_CHAPTER_CH18X = 20`, `Ch20Map`, 18×13):** Optional five-axis
  memory convergence gaiden (`AMELIA`, `DUESSEL`, `KNOLL`, `CORMAG`, `NATASHA`
  — retired axes participate via echo/letter; never blocks any ending).
- **CH-FINAL (`GRADO_CHAPTER_CHFINAL = 21`, `FinalChapterMap1`, 20×15):**
  Authorized `BOSS-DREAM` baseline (portrait `76`, HP 72, Pow 24, Skl 20,
  Spd 18, Lck 0, Def 22, Res 22, Con 20), individual named-flag reads
  (`FEAT-DREAM-READ`: `TRUTH=SEALED`, `RATION=CAPITAL`, `RAUSTEN_DATA=RETAIN`,
  `RAUSTEN_MED=REFUSE`, `RODERICH=KILLED`), `REQ-STATE-SAFE` unset-direction
  4-way fallback prompt, seal/close semantics (`NAR-NO-ABSOLVE`), and all four
  parallel endings advancing cleanly to credits (`MNC4`).

## Build and Verification

```bash
# Build complete 22-chapter M6 release ROM (32 MiB, trilingual zh-Hans / en / ja)
make expansion-modern-rom MODERN_CONFIG=release \
  FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary

# Run M6 maps, portrait, roster, and strict-linked native C bytecode suite
python3 examples/restoration-of-grado/m6/verify_m6_slice.py check-all

# Run deterministic ARM7TDMI libmGBA target-ROM endgame & credits verification
python3 examples/restoration-of-grado/m6/verify_m6_slice.py check-m6-emulator

# Run M6 unittest suite
python3 -m unittest scripts/localization/game_catalog/tests/test_grado_m6_endgame.py -v
```

## Tester-Facing Case (`TC-GRADO-M6-001`)

- **Linked Issue:** `#334`
- **Supported Profile / Artifact:** `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=release` (32 MiB ARM7TDMI ROM, trilingual `zh-Hans` / `en` / `ja`, all 22 chapters `0..21`); negative controls `FE8_PROJECT=default` and `FE8_PROJECT_PROFILE=reference`.
- **Prerequisites & Clean Start:** Clean modern build and freshly initialized SRAM save slot.
- **Steps:**
  1. Run `python3 examples/restoration-of-grado/m6/verify_m6_slice.py check-all` to verify all 4 M6 maps (`CH17..CHFINAL`) + spawns, `BOSS-DREAM` portrait (`76`, 45 manifest assets), deterministic `characters.json`, and the strict-linked native C bytecode suite (`TEST-CH17-MAIN`, `TEST-CH18-MAIN`, `TEST-CH18X-MAIN`, `TEST-CHFINAL-MAIN`, `TEST-CHOICE-FOURWAY`, `TEST-CH-TITLES-0..21`).
  2. Run `python3 examples/restoration-of-grado/text/adapter.py check-release` and the native C render probe to prove all 572 trilingual segments (`3,986` release slots) pass 1,716/1,716 native pixel render probes with zero locale leakage.
  3. Build both `primary` (32 MiB) and `reference` (16 MiB) release ROMs, run `python3 examples/restoration-of-grado/m6/verify_m6_slice.py check-m6-emulator` against the real built ARM7TDMI `primary` ROM, and verify evaluated Make provider isolation.
- **Expected Result:** All 4 endgame maps validate; `EventScr` bytecode execution proves `EVBIT_MODIFY(0x1)/(0x0)`, cancel/B retry, exact confirmation & ending messages, all 3 playable `STATE-RODERICH` and `STATE-LUND` outcomes, present & absent companion `CH-18X` responses, `CH-18X` lock/unlock routing, all 5 individual `FEAT-DREAM-READ` flags independently, `BOSS-DREAM` baseline stats, `REQ-STATE-SAFE` fallback, and all 4 parallel endings reaching `MNC4` across SRAM; target-ROM `libmGBA` proves real ARM event engine execution across `CH-17..CH-FINAL`, `CHOICE-CONSTITUTION` START-skip/held-A/B-cancel/fresh-A protection, target Suspend/Resume preservation, and real `MNC4` -> `ProcScr_EndingCredits` scrolling; both `primary` and `reference` ROMs link cleanly.
- **Negative Control:** Clean earlier flags spawn zero consequence waves and keep allied medical NPCs; `CH-18X` locked skips straight to `CH-FINAL`; cancelling confirm menus leaves `STATE-DIRECTION` unset; `titleId 22` returns `FALSE`; evaluated `default` and `reference` Make profiles exclude all M6 sources.
- **Dependencies / Conflicts / Save Compatibility:** Depends on `#333` (M5) through `#316`/`#374`/`#375`. No save-format bump beyond `EXPANSION_SAVE_COMPAT_EPOCH=256`.
- **Automation Mapping:** Automated by `examples/restoration-of-grado/m6/verify_m6_slice.py` and `scripts/localization/game_catalog/tests/test_grado_m6_endgame.py`. Original GBA artwork and `TEST-I18N-LQA` acceptance are authorized autonomously under `#534`.
- **Known Limitations:** Support conversations, paired endings, and release polish are delivered by M7 (`#335`).
