# Restoration of Grado — M5 Late Campaign (CH-13 / CH-14 / CH-15 / CH-16)

Tracks [issue #333](https://github.com/laqieer/fireemblem8-expansion/issues/333)
(`TC-GRADO-M5-001`), extending M4 (`#332`) through the four-chapter late campaign:

- **CH-13 (`GRADO_CHAPTER_CH13 = 14`, `Ch14EirikaMap`, 18×13):** Tana auto-joins
  once, `STATE-RATION` refugee vitality callback, Cormag old-guard persuasion,
  blue-only ruin sealing halting finite monster surges, final lethal Baldric
  defeat (`GRADO_FLAG_CH13_BALDRIC_DEAD`), and 3-way `CHOICE-WYVERN`
  (`SHIELD` / `STATE_ARMY` / `DISBAND_MIN`) with `EVBIT_MODIFY(0x1)` confirm/cancel
  loop and at-event Cormag absence substitution.
- **CH-14 (`GRADO_CHAPTER_CH14 = 15`, `Ch15Map`, 19×13):** Amelia's home village
  seize, `STATE-SALTROAD` hostility callback, Count Lund (`74`) forgery exposure,
  Vosk (`73`) boss defeat, Ocean Seal scripted chest via
  `StartAvailableChestTileEvent`, and 3-way `CHOICE-VILLAGE`
  (`SELF_RULE` / `GARRISON` / `MEDIATE`) with visible confirm/cancel loop.
- **CH-15 (`GRADO_CHAPTER_CH15 = 16`, `Ch16Map`, 18×12):** L'Arachel & Dozla
  arrival, Rausten envoy escort, Holk (`75`) boss defeat, Physic scripted chest,
  and **`TEST-CHOICE-DUAL`** — two strictly sequential, independent confirm/cancel
  sub-choices (`STATE-RAUSTEN-MED` led by Natasha and `STATE-RAUSTEN-DATA` led by
  Knoll) with independent at-event absence substitution and post-choice
  immutability.
- **CH-16 (`GRADO_CHAPTER_CH16 = 17`, `Ch17Map`, 20×14):** Strong aftershock
  disaster with forecasted quake warning, non-lethal rockfall, Phantom City
  silhouette reveal (`GRADO_FLAG_CH16_CITY_REVEALED`), prior `WYVERN`/`MED`/`DATA`
  callbacks, 3-squad western evacuation (`GRADO_FLAG_CH16_EVAC`), final lethal
  Weiss defeat (`GRADO_FLAG_CH16_WEISS_DOWN`), and handoff to `CHAPTER_E_18`
  (CH-17).

## Build and Verification

```bash
# Build 18-chapter M5 release ROM (32 MiB, trilingual zh-Hans / en / ja)
make expansion-modern-rom MODERN_CONFIG=release \
  FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary

# Run M5 maps, portraits, roster, and strict-linked native C suite (incl. 3x3 TEST-CHOICE-DUAL)
python3 examples/restoration-of-grado/m5/verify_m5_slice.py check-all

# Run live target-ROM libmGBA CH-13 native-loader equipability & CH-15 dual-choice skip/held-A/cancel/confirm scenarios
python3 examples/restoration-of-grado/m5/verify_m5_slice.py check-m5-emulator \
  --rom build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.gba \
  --elf build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.elf

# Run M5 unittest suite
python3 -m unittest scripts/localization/game_catalog/tests/test_grado_m5_late_campaign.py -v
```

## Tester-Facing Case (`TC-GRADO-M5-001`)

- **Linked Issue:** `#333`
- **Supported Profile / Artifact:** `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=release` (32 MiB ARM7TDMI ROM, trilingual `zh-Hans` / `en` / `ja`); negative controls `FE8_PROJECT=default` and `FE8_PROJECT_PROFILE=reference`.
- **Prerequisites & Clean Start:** Clean modern build and freshly initialized SRAM save slot.
- **Steps:**
  1. Run `python3 examples/restoration-of-grado/m5/verify_m5_slice.py check-all` to verify all 4 M5 maps (`CH13..CH16`) + spawns, all 3 original 4-bit indexed PNG portraits (`vosk=73`, `lund=74`, `holk=75`), deterministic `characters.json`, and the strict-linked native C suite (`TEST-CH13-MAIN`, `TEST-CH14-MAIN`, `TEST-CH15-MAIN`, `TEST-CH16-MAIN`, `TEST-CHOICE-DUAL`, `TEST-CH-TITLES-0..17`).
  2. Run `python3 examples/restoration-of-grado/text/adapter.py check-release` and the native C render probe to prove all 497 trilingual segments (`3,911` release slots) pass 1,491/1,491 native pixel render probes with zero locale leakage.
  3. Build both `primary` (32 MiB) and `reference` (16 MiB) release ROMs, verify evaluated Make provider isolation, and run `python3 examples/restoration-of-grado/m5/verify_m5_slice.py check-m5-emulator` on the built `primary` ROM and ELF in headless `libmGBA` to verify live CH-13 Baldric/Tana native-loader equipability and CH-15 dual-choice START-skip/held-A/B-block/cancel/confirm through real `src/event.c` and `src/uimenu.c`.
- **Expected Result:** Every spawn/landmark sits on passable terrain; all 44 manifest assets validate; all 9 `MED x DATA` combinations, alive-but-unescorted CH-15 Turn-9 (8-turn)/DefeatAll arrival gates, occupied CH-13 surge placement, and CH-16 `ITEM_LANCE_BRIGHTLANCE` reward pass without cross-contamination or post-choice rewrite; aftershock rockfall floors at 1 HP and reveals the Phantom City; live `libmGBA` target-ROM scenarios match behavior fingerprints; both `primary` and `reference` ROMs link cleanly.
- **Negative Control:** Non-Cormag fails old-guard persuasion without consuming Cormag's talk flag; non-blue units cannot seal CH-13 ruin or claim CH-16 armory; cancelling confirm menus leaves state untouched; later core-axis retirement never rewrites committed choices; `titleId 18` returns `FALSE`; evaluated `default` and `reference` Make profiles exclude all M5 sources.
- **Dependencies / Conflicts / Save Compatibility:** Depends on `#332` (M4) through `#316`/`#374`/`#375`. No save-format bump beyond `EXPANSION_SAVE_COMPAT_EPOCH=256`.
- **Automation Mapping:** Automated by `examples/restoration-of-grado/m5/verify_m5_slice.py` and `scripts/localization/game_catalog/tests/test_grado_m5_late_campaign.py`. Original GBA artwork and `TEST-I18N-LQA` acceptance are authorized autonomously under `#534`.
- **Known Limitations:** `CH-17`..`CH-FINAL` are delivered by M6 (`#334`).
