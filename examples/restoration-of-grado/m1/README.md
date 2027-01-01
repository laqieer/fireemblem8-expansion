# Restoration of Grado — M1 Playable Vertical Slice (`#329`)

Playable vertical slice delivering **CH-00 ("Funeral of an Empire" / 帝国的葬礼 / 帝国の葬儀)**
and **CH-02 ("The Three Houses of Grado" / 古拉德的三重权柄 / グラドの三つの権柄)** for
**Restoration of Grado** (`#329`, umbrella `#311`, authorized under `#534`).

## Implemented Scope

- **Roster & portraits (`examples/restoration-of-grado/include/grado_roster.h`, `data/build_grado_characters.py`, `data/characters.json`):**
  Collision-free FE8 `CHARACTER_*` slot allocation across all 5 core returning
  allies (`Amelia`, `Duessel`, `Natasha`, `Knoll`, `Cormag`), 8 original Grado
  allies (`Odo`, `Perrin`, `Reva`, `Rein`, `Elna`, `Falk`, `Vera`, `Halric`),
  named NPCs/bosses (`Ingrid = 108`, `Odo = 110`, `Perrin = 112`,
  `Roderich = 113` bound to `#325` authored-original portraits; `Cortege`,
  `CH00 Raider Captain`, `Drus`), and dedicated generic enemy squad PIDs.
- **CH-00 Prologue (`examples/restoration-of-grado/src/ch00_events.c`):**
  - 16×12 `graphics/map/layout/grado/CH00.mar` (`TileConfiguration10` Grado Keep with altar
    `TERRAIN_THRONE` at `(4, 3)`), Amelia (`(2, 5)`), Duessel (`(2, 4)`),
    Natasha (`(2, 6)`), neutral Funeral Cortege (`(1, 5)`), and Raider Captain
    + garrison.
  - Opening ceremony, Turn 1 & Turn 2/3 reinforcement waves across
    Easy/Normal/Hard, boss damaged/Turn-4 aggro switch, Cortege protection &
    retreat handling, Duessel defeat -> non-fatal retreat
    (`GRADO_STATE_RETREAT_DUESSEL=1`), Natasha defeat -> retreat
    (`GRADO_STATE_RETREAT_NATASHA=1`), Amelia defeat -> Game Over
    (`EVFLAG_GAMEOVER`), and boss-defeat clear writing persistent
    `GRADO_FLAG_CH00_CLEAR=1` and `GRADO_FLAG_CH00_OMEN=1` (surviving Normal
    save/reload), while Cortege loss is recorded in CH-00 chapter-scoped
    `GRADO_FLAG_CH00_CORTEGE_LOST` (consumed by `SCN-CH00-END-01` before
    leaving CH-00).
- **CH-02 Opening Politics & Choice (`examples/restoration-of-grado/src/ch02_events.c`):**
  - 16×12 `examples/restoration-of-grado/assets/maps/CH02.tmx` (`TileConfiguration10` Grado Keep
    with Assembly Hall dais `TERRAIN_THRONE` at `(14, 1)`), Prep screen
    enabled, Amelia/Duessel/Natasha deployment + pre-retreat enforcement when
    Duessel/Natasha already withdrew in CH-00.
  - Interactive 3-way legitimacy choice (`CHOICE-CH02-LEGITIMACY`: Central /
    Council / Local) backed by `TUTORIALTEXTBOXSTART` confirmation dialogues,
    single-commit idempotency, immediate `GRADO_STATE_LEGITIMACY` +
    faction/meter updates, and Roderich + Honor Guard withdrawal.
  - Dynamic Turn-3 shop activation, civic funds grant, Odo & Perrin
    recruitments, Ingrid alive vs. fallen ending branches (across all 3
    legitimacy paths), Turn-4/5 reinforcement waves, Dais seize victory (by
    Amelia or active Duessel; Amelia alone after Duessel retreats without
    softlock), and Knoll end-of-chapter recruitment.
- **Project-isolated runtime providers (`examples/restoration-of-grado/project.mk`):**
  - `providers/chapterdata.c`: CH-00 & CH-02 `ROMChapterData`, maps, BGMs,
    localized titles/objectives, and event groups.
  - `providers/chapter_title.c`: localized Grado chapter-title renderer for
    save, status, and chapter-intro VRAM strips across `en`/`ja`/`zh-Hans`.
  - `providers/bmdifficulty.c`: `CanUnitSeize()` permitting Amelia or active
    Duessel on CH-02 (eliminating softlock after Duessel retreats).
  - `providers/bmmenu.c`: `SupplyUsability()` binding convoy access to Amelia.
  - `providers/prep_sallycursor.c`: `GetPlayerLeaderPid()` returning
    `GRADO_CHAR_AMELIA` so Turn-1 camera/cursor focus, status screens, and
    chapter transitions target Amelia instead of vanilla Eirika (caught during
    live headless `libmGBA` Turn-1 verification!).
  - `providers/data_event_trigger.c` & `providers/data_battlequotes.c`: CH-00
    & CH-02 boss battle quotes, death quotes, and retreat hooks.

## Verification & Reproducible Commands

```bash
# 1. Offline map walkability, roster/portrait parity, and strict zero-unresolved native C suite
python3 examples/restoration-of-grado/m1/verify_m1_slice.py check-all

# 2. Host unit suite covering positive contracts and negative controls
python3 -m unittest scripts.localization.game_catalog.tests.test_grado_m1_vertical_slice -v

# 3. Build and boot-verify all four §2.3 32 MiB release profiles
for prof in primary en-backup ja-backup zh-Hans-backup; do
  make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE="$prof" MODERN_BUILD_ROOT=build/m1 -j$(nproc)
done

# 4. Headless libmGBA live CH-00 Turn-1 verification across en / ja / zh-Hans
for loc in en ja zh-hans; do
  python3 tools/gba-playtest/gba_playtest.py verify \
    --rom build/m1/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.gba \
    --elf build/m1/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.elf \
    --scenario "examples/restoration-of-grado/m1/scenarios/grado-m1-ch00-turn1-${loc}.json" \
    --expected "examples/restoration-of-grado/m1/fingerprints/grado-m1-ch00-turn1-${loc}.json" \
    --policy behavior
done

# 5. Headless libmGBA live CH-02 Prep cursor + START-skip / held-A / cancel / 3-way choice verification
python3 examples/restoration-of-grado/m1/verify_m1_slice.py check-ch02-emulator \
  --rom build/m1/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.gba \
  --elf build/m1/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.elf
```

## Dependencies and Conflicts

- **Dependencies:** `#328` (M0B four-profile qualification, PR `#540`), `#316`
  (typed narrative bindings, PR `#533`), `#325` (visual assets & original
  portraits), `#326` (full-corpus CJK fonts), `#327` (243-symbol state/save
  runtime), `#374` (compiled-reference admission, PR `#530`), and `#375`
  (renderer width/glyph qualification, PR `#531`).
- **Conflicts:** None with default framework builds (`FE8_PROJECT=default`) or
  the archival `fireemblem8.gba` lane.

## Tester-Facing Case

### `TC-GRADO-M1-001`

**Play and verify the Restoration of Grado M1 vertical slice (CH-00 Prologue and CH-02 Opening Politics & Choice) across `en`, `ja`, and `zh-Hans`**

- **Linked issue:** `#329` (umbrella `#311`; maps `TEST-CH00-MAIN`,
  `TEST-CH00-RETREAT`, `TEST-CH00-STATE`, `TEST-CH02-MAIN`,
  `TEST-CH02-RETREAT`, `TEST-CH02-STATE`).
- **Supported configuration / profile:** `FE8_PROJECT=restoration-of-grado` with
  `FE8_PROJECT_PROFILE=primary` (`en,ja,zh-Hans`, default `en`, 32 MiB, epoch
  `256`) plus §2.3 backup profiles (`en-backup`, `ja-backup`,
  `zh-Hans-backup`); default `FE8_PROJECT=default` negative control.
- **Prerequisites and clean state:** Clean repository checkout with modern
  `arm-none-eabi` toolchain, host tools, and headless `libmGBA` from
  `./scripts/quickstart.sh`. Start from clean SRAM (no pre-existing save).
- **Actions:**
  1. Run `python3 examples/restoration-of-grado/m1/verify_m1_slice.py check-all`
     and `python3 -m unittest scripts.localization.game_catalog.tests.test_grado_m1_vertical_slice -v`.
  2. Build all four §2.3 release profiles (`primary`, `en-backup`, `ja-backup`,
     `zh-Hans-backup`).
  3. Run the three deterministic headless `libmGBA` scenarios
     `examples/restoration-of-grado/m1/scenarios/grado-m1-ch00-turn1-{en,ja,zh-hans}.json`
     against the `primary` ROM/ELF pair via `gba_playtest.py verify --policy behavior`.
  4. Optionally load the `primary` ROM in mGBA, choose `en`/`ja`/`zh-Hans`,
     start New Game into CH-00, move cursor across Amelia `(2, 5)`, Duessel
     `(2, 4)`, Natasha `(2, 6)`, and Cortege `(1, 5)`, and verify localized
     opening dialogue, objectives, unit names, and Turn-1 map UI.
- **Expected result:** All 66 CH-00/CH-02 `UnitDefinition` coordinates land on
  walkable `TileConfiguration10` tiles with Throne landmarks at CH-00 `(4, 3)`
  and CH-02 `(14, 1)`; all 4 `#325` original portraits match `characters.json`;
  the strict-linked native C harness passes all 6 contracts across all 3
  difficulties and all 3 CH-02 legitimacy branches (including Duessel/Natasha
  retreat without seize softlock and Ingrid alive/fallen variants); all 4 32 MiB
  release ROMs compile, pass `#374`/`#375`/CJK/leakage gates, link, and boot;
  and headless `libmGBA` reaches CH-00 Turn 1 (`16x12`, Amelia at `(2, 5)`,
  cursor moving `(2, 5) -> (3, 5) -> (3, 6)`) with distinct rendered
  framebuffers across `en`, `ja`, and `zh-Hans` and zero crashes.
- **Negative controls:** Moving a CH-00 `UnitDefinition` onto an impassable wall
  tile fails `check_maps()`; default `FE8_PROJECT=default` builds do not include
  Grado M1 providers or event sources; non-leader or retired-Duessel units fail
  `CanUnitSeize()` while Amelia continues to seize cleanly; attempting a second
  CH-02 legitimacy commit preserves the first choice idempotently.
- **Dependencies, conflicts, and save expectations:** Requires `#328` (and its
  stack `#316`/`#374`/`#375`), `#325`, `#326`, and `#327`; no conflicts with
  default or archival builds; persists all CH-00/CH-02 state symbols inside
  Grado schema v1 (`EXPANSION_SAVE_COMPAT_EPOCH=256`).
- **Automation mapping / limitations:**
  - *Automated host/native C evidence (`verify_m1_slice.py`, `test_m1_vertical_slice.c`, `test_grado_m1_vertical_slice.py`):* clean-checkout `TileConfiguration10.S` terrain decoding, field-order/radix-independent `UnitDefinition` walkability across all spawns, BFS infantry traversal reachability from Amelia to CH-00 Altar/Boss and CH-02 Seize Dais `(14,1)`/Civic Hall `(13,5)`/Armory `(1,10)`/Odo/Perrin (with Duessel retired), `#325` original portrait & `characters.json` parity, strict-linked native C execution of CH-00/CH-02 hooks + real `lifecycle.c` Normal/Suspend save-slice persistence round-trips across all 3 difficulties and all 3 legitimacy branches (confirm/back cancel safety, occupancy-safe reinforcement shifts, bidirectional Drus battle quotes, `VisitCommandUsability`/`ArmoryCommandUsability`).
  - *Automated target-ROM `libmGBA` evidence:* four-profile 32 MiB compilation/boot verification (`primary`, `en-backup`, `ja-backup`, `zh-Hans-backup`) and live trilingual (`en`/`ja`/`zh-Hans`) CH-00 Turn-1 boot-to-gameplay scenarios (`grado-m1-ch00-turn1-{en,ja,zh-hans}.json`).
  - *Manual / deferred criteria:* interactive end-to-end target-ROM CH-00 clear -> CH-02 Prep -> Turn-2 legitimacy menu -> Seize playthrough pacing/balance and physical GBA flashcart spot-checks remain tracked for M10–M13 (`#338`–`#341`).
