# Restoration of Grado M9: Economy, Difficulty & No-Grind Qualification (`#337`)

Tracks [issue #337](https://github.com/laqieer/fireemblem8-expansion/issues/337)
(`TC-GRADO-M9-001`), auditing and qualifying all 22 Restoration of Grado chapters
against `PROGRESSION_ECONOMY_AND_DIFFICULTY.md` (`laqieer/Restoration_of_Grado-Design@7dbecc6c13`)
and `TEST_AND_ACCEPTANCE_PLAN.md` across all six M9 acceptance groups:
`TEST-DIFFICULTY-ANCHORS`, `TEST-DIFF-CLEARABLE`, `TEST-DIFF-NOGRIND`,
`TEST-ECONOMY`, `TEST-SHOP`, and `TEST-PROMOTION`.

## Scope & Fixes Landed in M9

- **Cumulative Economy & Anchor Alignment (`src/ch07_events.c`, `ch11..ch16_events.c`, `ch18_events.c`):**
  - Added one-shot, clear-flag-guarded chapter war-chest stipends where mid/late chapters
    previously lacked their §4 baseline clear gold (`CH-07 +2,000G`, `CH-11 +2,000G`,
    `CH-12 +1,000G`, `CH-13 +1,000G`, `CH-14 +1,700G`, `CH-15 +800G`, `CH-16 +1,500G`,
    `CH-18 +2,000G`). Neutral full-clear cumulative gold aligns with all 8 anchors
    (`CH-00: 0G`, `CH-03: 5,000G`, `CH-05: 9,500G`, `CH-08: 18,300G`, `CH-11: 23,800G`,
    `CH-14: 30,800G`, `CH-16: 35,800G`, `CH-18: 40,800G`, `CH-FINAL: 42,300G`; skipping
    optional `CH-05X`/`CH-18X` yields `39,800G` with zero soft-lock).
- **Monotonic Deployment Growth (`src/ch09_events.c..chfinal_events.c`):**
  - Expanded late-campaign deployment tables on verified walkable `.mar` tiles from the
    8-slot cap to the accepted §2 schedule (`CH-09/10: 9`, `CH-11..14/18X: 10`,
    `CH-15..17: 11`, `CH-18/CH-FINAL: 12`).
- **Complete 26-Unit Roster Join, Shop Inventories & Promotion Supply (`src/ch06/08/09/14/15/16_events.c`, `include/grado_roster.h`):**
  - Wired `CH-08` mercenary recruitment (`Gerik`, `Marisa` with C-rank `ITEM_SWORD_KILLER`,
    and `Tethys`) so all 26 playable characters have real in-engine join paths.
  - Added `CH-16` Cyclops `ITEM_HEROCREST` enemy drop so all 7 promotion item types are
    obtainable across the 22-chapter supply (9 free items + purchasable `CH-16` Secret
    Armory `ITEM_MASTERSEAL`).
  - Completed shop supplies across all 7 authored shops with redundant `ITEM_DOORKEY`
    (`CH-02`, `CH-06`, `CH-09`), `ITEM_CHESTKEY` (`CH-08`, `CH-14`, `CH-16`), Hand Axe,
    Silver weapons, Light magic, Heal/Mend/Physic/Restore, Vulneraries, and Elixirs.
- **Three-Difficulty Monotonicity (`src/ch00_events.c`, `src/chfinal_events.c`, `providers/chapterdata.c`):**
  - Fixed a real ARM7TDMI Easy-mode bug in `Grado_ApplyChapterDifficultyBonus` where
    calling vanilla `UnitAutolevelPenalty` on non-autoleveled recurring promoted bosses
    (`level > baseLevel`, e.g. `CH-13` Baldric) invoked `UnitAutolevel()` and buffed
    them on Easy mode above Normal mode.
  - Unified `CH-05X` `easyModeLevelMalus = 2` (all 22 chapters now use Easy `-2`, Normal
    `0`, Hard `+2..+3`), and added bounded Easy/Hard stat scaling for `BOSS-DREAM`
    while preserving exact Normal baseline (`HP 72, Pow 24, Skl 20, Spd 18, Def 22, Res 22`).

## Build and Verification

```bash
# Build primary (32 MiB, trilingual) and reference (16 MiB, negative control) release ROMs
make expansion-modern-rom FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=release MODERN_ABI=aapcs -j$(nproc)
make expansion-modern-rom FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=reference MODERN_CONFIG=release MODERN_ABI=aapcs -j$(nproc)

# Run static/data audit + native C M9 qualification suite against real FE8 & Grado C sources
python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-all

# Run live ARM7TDMI libmGBA target-ROM verification (difficulty, shops, no-grind gold/MNC2, promotion)
python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-m9-emulator

# Run M9 unittest suite
python3 -m unittest scripts.localization.game_catalog.tests.test_grado_m9_economy_difficulty -v
```

## Tester-Facing Case (`TC-GRADO-M9-001`)

- **Case ID:** `TC-GRADO-M9-001` (Issue `#337`, Umbrella `#311`)
- **Supported profiles:** `FE8_PROJECT=restoration-of-grado` `FE8_PROJECT_PROFILE=primary` (`en,ja,zh-Hans`, 32 MiB, schema v1 epoch `256`) and negative controls `FE8_PROJECT=default` / `FE8_PROJECT_PROFILE=reference` (16 MiB).
- **Prerequisites & clean state:** Clean modern `arm-none-eabi` build of `primary` and `reference` profiles, host `gcc`, and headless `libmGBA`; no persistent SRAM required.
- **Exact steps:**
  1. Run `python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-anchors` to audit all 22 chapters' deployment slots & `.mar` map bounds, `chapterdata.c` difficulty tables, all 7 shop inventories against `src/data/items.json`, all 7 promotion item types, all 26 playable join paths, `worldmap_path.c` no-grind policy, and 9-choice tradeoff non-dominance.
  2. Run `python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-native` to compile and run `m9/test_m9_economy_difficulty.c` linked against all 22 production `ch*_events.c`, `providers/{chapterdata,bmdifficulty,bmmenu,worldmap_path}.c`, real `src/bmitem.c`, real `src/bmitemuse.c`, real `src/classchg-data.c`, and real `data_{items,classes,characters}.c`.
  3. Build both `primary` (32 MiB) and `reference` (16 MiB) release ROMs and run `python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-m9-emulator`.
  4. Run `python3 -m unittest scripts.localization.game_catalog.tests.test_grado_m9_economy_difficulty -v`.
- **Observable expected results:**
  - **`TEST-DIFFICULTY-ANCHORS`:** All 8 anchors (`CH-00`, `CH-03`, `CH-05`, `CH-08`, `CH-11`, `CH-14`, `CH-16`, `CH-FINAL`) pass deployment, cumulative gold, and deterministic FE8 battle-formula checks (`Hit >= 75%`, `Dmg > 0`, doubling on slow foes, and non-legendary Silver/Elfire `BOSS-DREAM` clearability on Normal & Hard).
  - **`TEST-DIFF-CLEARABLE`:** All 22 chapters × 3 difficulties (66 runs) produce strictly monotone enemy scaling (`Easy < Normal < Hard`) with zero double-scaling, identical objectives/titles across difficulties, strict `BOSS-DREAM` Easy < Normal < Hard scaling, and 11/11 finite reinforcement spawners (zero infinite waves).
  - **`TEST-DIFF-NOGRIND`:** `GetBattleMapKind() == BATTLEMAP_KIND_STORY` for all 22 chapters (`0..21`), direct linear `MNC2 -> MNC4` progression with zero random skirmishes, deterministic mandatory EXP budget (`>= 9,000` EXP across 20 mandatory chapters), and full clearability skipping optional `CH-05X`/`CH-18X` and legendaries.
  - **`TEST-ECONOMY`:** Full 22-chapter execution produces monotonic non-negative gold with idempotent replay (`CH-18 == 40,800G`, `CH-FINAL == 42,300G`, mandatory-only `39,800G`, bounded choice spread `41,300G..46,300G`, no overflow), and all 9 choice families exhibit real counter-tradeoffs without dominating or locking endings.
  - **`TEST-SHOP`:** All 7 authored shops (52 items) validate via real `ArmoryCommandUsability`/`VendorCommandUsability` and real `GetItemCost`/`GetItemMaxUses` with redundant Door/Chest Keys and Secret Armory Master Seals.
  - **`TEST-PROMOTION`:** Real `CanUnitUsePromotionItem` + `gPromoJidLut` validate all 20 promotable unpromoted characters (including Amelia `CLASS_RECRUIT -> CLASS_ARMOR_KNIGHT_F/CLASS_CAVALIER_F -> Tier 2` and Ewan `CLASS_PUPIL_T1`), 9 free promotion items across all 7 types, and live `ProcScr_PromoMain` activation on booted ROM.
- **Negative controls:**
  - `CH-02` Armory returns `MENU_NOTSHOWN` before its open turn; `CH-09` Vendor returns `MENU_NOTSHOWN` before Relief Station Visit; `CH-15` Vendor returns `MENU_NOTSHOWN` on `MED=REFUSE` (verified both natively and live on ARM7TDMI).
  - `CanUnitUsePromotionItem` rejects level `< 10` (`Lv 9`), all 5 promoted allies (`Duessel`, `Saleh`, `Tana`, `L'Arachel`, `Dozla`), `Tethys` (`CLASS_DANCER` Lv 20), and mismatched class/crest pairings (verified both natively and live on ARM7TDMI).
  - Missing built ROM/ELF fails closed in `check_m9_emulator`; `FE8_PROJECT=default` and `FE8_PROJECT_PROFILE=reference` exclude all Grado gameplay/economy providers.
- **Dependencies & conflicts:** Stacked on M8 (`#336`). Uses only existing FE8 difficulty, shop, promotion, and world-map mechanics (`PILLAR-VANILLA-FIRST`); preserves Grado schema v1 (`EXPANSION_SAVE_COMPAT_EPOCH=256`) and adds no new core compile flags.
- **Automation mapping:** Automated end-to-end by `examples/restoration-of-grado/m9/verify_m9_slice.py`, `examples/restoration-of-grado/m9/test_m9_economy_difficulty.c`, and `scripts/localization/game_catalog/tests/test_grado_m9_economy_difficulty.py`.
- **Known limitations & subjective-judgment boundary:** Automated M9 qualification proves deterministic economy schedules, anchor combat math, monotone three-difficulty enemy/boss scaling, finite reinforcements, shop gating/pricing, promotion usability, no-grind story progression, and live ARM7TDMI execution. Material subjective player-experience judgment (pacing feel, perceived tension, subjective fairness across a full human playthrough) is distinct from deterministic balance verification and is explicitly not claimed by automated checks. Live `check_m9_emulator` requires the built `primary` release ROM and ELF under `build/projects/restoration-of-grado/primary/release/aapcs/`.
