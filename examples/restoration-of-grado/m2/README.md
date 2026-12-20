# Restoration of Grado — M2 Early Campaign (`#330`)

Early-campaign milestone extending the playable M1 vertical slice (`CH-00`, `CH-02`)
into the complete sequential **CH-00 → CH-01 → CH-02 → CH-03 → CH-04 → CH-05**
early campaign under `FE8_PROJECT=restoration-of-grado` without affecting default
framework builds or archival `fireemblem8.gba` lanes.

## Delivered Scope

- **Three playable early-campaign chapters (`CH-01`, `CH-03`, `CH-04`):**
  - **CH-01 (`CHAPTER_L_1`, `graphics/map/layout/grado/CH01.mar`, 17×12):**
    Defeat-All valley defense against `BOSS-CH01-GARR`; Village 1 `(5,4)` grants
    `1,000G` (`GRADO_FLAG_CH01_V1`), Village 2 `(11,7)` grants `500G`
    (`GRADO_FLAG_CH01_V2`) and performs Amelia's unique recruitment of `CHAR-REVA`
    (`GRADO_FLAG_CH01_REVA`, leaving Village 2 open for Amelia if another ally
    visits first); Turn-3 residue whisper omen (`GRADO_FLAG_CH01_OMEN`); finite
    difficulty-scaled reinforcements; CH-01 clear (`GRADO_FLAG_CH01_CLEAR`) advances
    `gGMData` to `NODE_IDE` (`CHAPTER_L_2`) and gates CH-02 Reva carryover.
  - **CH-03 (`CHAPTER_L_3`, `graphics/map/layout/grado/CH03.mar`, 17×13):**
    Defeat-All wyvern-corps reconciliation with Cormag forced deployment
    (`IsCharacterForceDeployed_` when Cormag is not retired), Cormag–Kahn talk
    standing down wavering wyverns (`GRADO_FLAG_CH03_FACTION`,
    `GRADO_FLAG_CH03_WYVERN_KEPT`), Turn-3 Banner Omen (`GRADO_FLAG_CH03_OMEN`),
    Baldric non-lethal withdrawal (`GRADO_FLAG_CH03_BALDRIC_GONE`), finite holdout
    wyvern waves, `1,500G` reorganization stipend, `HIGH`/`LOW` endings, and
    handoff to `NODE_ZAHA_WOODS` (`CHAPTER_L_4`).
  - **CH-04 (`CHAPTER_L_4`, `graphics/map/layout/grado/CH04.mar`, 18×13):**
    Special Escape & Civilian Evacuation (`GOAL_TYPE_SPECIAL`) along escape zone
    `(0,3..5)` supporting direct green-civilian evacuation and Rescue-carried
    civilian evacuation (`GRADO_RESCUE_CIV_01..04` -> monotonic derived
    `GRADO_FLAG_CH04_EVAC_COUNT`), Rein Thief recruitment (`CA_THIEF`, `CA_STEAL`),
    Village `1,000G` / House `200G` / Chest `800G` + Lockpick (`2,000G` economy),
    Turn-3 tainted cellar omen (`GRADO_FLAG_CH04_OMEN`), all three rescue-tier
    endings (`HIGH >= 3`, `MID 1..2`, `ZERO 0`), and handoff to `NODE_SERAFEW`
    (`CHAPTER_L_5`).
- **Six new authored original GBA portrait packages (`#534`-authorized):**
  - `graphics/portraits/grado/{reva,rein,garr,hagen,kahn,baldric}/` (IDs `9`,
    `15`, `50`, `51`, `52`, `56`), validated as 128×112 4-bit indexed PNGs with
    exact 16-color `PLTE == .pal` and `tRNS` index-0 transparency, registered in
    `examples/restoration-of-grado/assets/manifest.json` (`19` total asset
    records).
- **Complete 4-axis core retirement matrix & trilingual localization:**
  - Duessel, Natasha, Knoll, and Cormag all retire without Game Over across
    `CH-00..CH-04`, persisting `GRADO_STATE_RETREAT_*` across real SRAM save/load;
    only Amelia triggers `EVFLAG_GAMEOVER`.
  - Trilingual (`en`, `ja`, `zh-Hans`) catalog expanded to **214** segments
    (`target_count=215`, `release_target_count=3628`), including localized
    chapter titles (`titleId 0..4`), the CH-02 Duessel Ingrid-absent retreat
    branch, and project-authored character descriptions (`descTextId >= 3414`)
    for all remapped M1+M2 characters, zero missing glyphs, and zero pixel-width
    overflows (`642/642` native render probes green).

## Dependencies and Conflicts

- **Dependencies:** M1 vertical slice (`#329` / `#541`), M0B qualification (`#328`
  / `#540`), narrative bindings (`#316` / `#533`), selected-text admission &
  renderer qualification (`#374` / `#530`, `#375` / `#531`), and `#327` native
  save/campaign-state contract.
- **Conflicts:** None with default `FE8_PROJECT=default` builds or archival
  `fireemblem8.gba` lanes.

## TC-GRADO-M2-001

### Verify Restoration of Grado M2 early campaign (`CH-01`, `CH-03`, `CH-04`), 4-axis retirement, and soft-lock safety across `en`, `ja`, and `zh-Hans`

- **Case ID:** `TC-GRADO-M2-001`
- **Issue:** `#330` (umbrella `#311`)
- **Supported profiles:** `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary`
  (`en,ja,zh-Hans`, 32 MiB, epoch `256`), plus `en-backup`, `ja-backup`,
  `zh-Hans-backup`; negative control `FE8_PROJECT=default`.
- **Prerequisites & clean start:** Clean checkout with modern `arm-none-eabi`
  toolchain, host tools (`./build_tools.sh`), and headless `libmGBA` from
  `./scripts/quickstart.sh`; blank `0xFF`-filled 32 KiB SRAM.
- **Exact actions:**
  1. Run `python3 examples/restoration-of-grado/m2/verify_m2_slice.py check-all`.
  2. Run `python3 -m unittest scripts.localization.game_catalog.tests.test_grado_m2_early_campaign -v`.
  3. Build the M2 `primary` 32 MiB release ROM:
     `make expansion-modern-rom MODERN_CONFIG=release FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_BUILD_ROOT=build/m2 -j$(nproc)`.
  4. Run live zero-SRAM-patch ARM7TDMI progression:
     `python3 examples/restoration-of-grado/m2/verify_m2_slice.py check-m2-emulator --rom build/m2/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.gba --elf build/m2/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.elf`.
- **Observable expected results:**
  - All three M2 maps (`CH01` 17×12, `CH03` 17×13, `CH04` 18×13) validate with
    walkable spawns/villages/banner/escape tiles and zero tracked `.bin` files.
  - All six M2 portraits pass 4-bit indexed PNG / `tRNS` / `PLTE == .pal` /
    manifest checks; all remapped M2 characters carry project-authored
    `descTextId >= 3414`.
  - Native C suite passes all five contracts (`TEST-CH01-MAIN`, `TEST-CH03-MAIN`,
    `TEST-CH04-MAIN`, `TEST-RETREAT-ALL`, `TEST-SOFTLOCK`) including real
    `bmsave.c` SRAM persistence of 4-axis retirements and `GRADO_FLAG_CH04_EVAC_COUNT`.
  - Release ROM links 3,628 admitted trilingual targets (`fallback=0`,
    `unresolved=0`) into a valid 32 MiB GBA ROM (`GRADO RESTOR`).
  - Live `libmGBA` run clears CH-00 organically from blank SRAM into `CHAPTER_L_1`
    with non-blank localized Grado CH-01 title pixels in BG0 VRAM (`0x06005000 == 0`,
    `0x06005110 != 0`, `0x0600519C != 0`) and live `17×12` CH-01 map.
- **Negative controls:** Impassable wall spawn fails map check; corrupted/missing
  `tRNS` fails portrait check; off-escape-tile civilian returns `0` (not evacuated);
  `titleId == 5` falls back (`FALSE`); `FE8_PROJECT=default` remains isolated.
- **Save compatibility & cleanup:** Schema v1 (`epoch 256`); all unit/host tests
  execute in temporary directories leaving the checkout clean.
- **Known limitations:** Live `libmGBA` scenario exercises organic `CH-00 -> CH-01`
  transition end-to-end while `CH-03`/`CH-04` gameplay rules and SRAM persistence
  are proven by compiled native C execution against real `ch03_events.c`,
  `ch04_events.c`, `native_flags.c`, and `bmsave.c`.
