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
  1. Run `python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-anchors` to audit all 22 chapters' deployment slots & `.mar` map bounds, `chapterdata.c` difficulty tables, all 7 shop inventories against `src/data/items.json`, obtainable free promotion-item quantities across all 7 types (`ITEM_MASTERSEAL >= 3`, 6 dedicated crests `>= 1`, total `>= 9`) plus purchasable Master Seals, all 26 playable join paths, `worldmap_path.c` no-grind policy, and the 9-choice documentation table.
  2. Run `python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-native` to compile and run `m9/test_m9_economy_difficulty.c` linked against all 22 production `ch*_events.c`, `providers/{chapterdata,bmdifficulty,bmmenu,worldmap_path}.c`, real `src/bmunit.c`, real `src/bmbattle.c`, real `src/bmitem.c`, real `src/bmitemuse.c`, real `src/classchg-data.c`, `include/grado_ending_rules.h`, and real `data_{items,classes,characters,weapontriangle}.c`.
  3. Build both `primary` (32 MiB) and `reference` (16 MiB) release ROMs and run `python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-m9-emulator`.
  4. Run `python3 -m unittest scripts.localization.game_catalog.tests.test_grado_m9_economy_difficulty -v`.
- **Observable expected results:**
  - **`TEST-DIFFICULTY-ANCHORS`:** All 8 anchors (`CH-00`, `CH-03`, `CH-05`, `CH-08`, `CH-11`, `CH-14`, `CH-16`, `CH-FINAL`) pass deployment, cumulative gold, and linked production `src/bmbattle.c` battle-stat checks (`InitBattleUnit`, `SetBattleUnitWeapon`, `BattleApplyWeaponTriangleEffect`, `SetBattleUnitTerrainBonusesAuto`, `ComputeBattleUnitStats`, `ComputeBattleUnitEffectiveStats`) over decoded `.mar`/`.tmx` map terrain (`Hit >= 75%`, `Dmg > 0`, doubling on slow foes, and non-legendary Silver/Divine `BOSS-DREAM` clearability on `CHFINAL.mar`'s `(10,2)` `TERRAIN_GATE_CASTLE` with real `+20` Avoid / `+3` Def on Normal & Hard).
  - **`TEST-DIFF-CLEARABLE`:** All 22 chapters × 3 difficulties (66 runs) execute against real compiled `src/bmunit.c` / `src/bmbattle.c` scaling with controlled RNG and produce strictly monotone enemy scaling (`Easy < Normal < Hard`) with zero double-scaling, identical objectives/titles across difficulties, explicit negative/positive controls proving vanilla `UnitAutolevelPenalty` buffs or fails to weaken recurring promoted bosses (`CH-13` Baldric, `CH-16` Weiss, `CH-18` Roderich) while `Grado_ApplyChapterDifficultyBonus` enforces strict `Easy < Normal < Hard` via its unchanged-power fallback, strict `BOSS-DREAM` scaling, and 11/11 finite reinforcement spawners.
  - **`TEST-DIFF-NOGRIND`:** `GetBattleMapKind() == BATTLEMAP_KIND_STORY` for all 22 chapters (`0..21`), exact `MNC2(dest)` operand & `MNC4` validation across all 22 ending scripts including both runtime optional-chapter branches (`CH-05` -> `CH-05X`/`CH-06`, `CH-18` -> `CH-18X`/`CH-FINAL`), and **both** independent mandatory-path qualification passes (both required before `no_grind_sim_passed == true`):
    - **Resource-budget pass (`resource_budget_sim_passed`):** Deterministic 4-phase chronological mandatory-path economy/durability simulation following real `MNC2` transitions (Phase 1 opening/spawns, Prep supply, and legal deployment-bounded party selection `<= chapterDeployCap` with non-deployed allies marked `US_NOT_DEPLOYED` and deployed allies placed on `sGradoCh*DeploySlots` -> Phase 2 in-map recruits/acquisitions, chest opening strictly via real production `ChestCommandUsability`/`PickCommandUsability` + `GetUnitKeyItemSlotForTerrain` on a legal deployed opener with permanent `UnitUpdateUsedItem` Lockpick/Chest Key consumption, shop Chest Key gold deduction, and real `StartAvailableChestTileEvent` preserving `CH-04`'s separate `native_flags.c` route, plus pre-clear shopping -> Phase 3 real linked `src/bmbattle.c` + `src/rng.c` seeded `BattleGenerateReal`/`BattleUnwind` combat on decoded map terrain with `BattleRoll2RN`/`BattleRoll1RN`, real misses/crits/doubles/Nosferatu `BATTLE_HIT_ATTR_HPSTEAL`, real `GetItemAfterUse` durability, strict deployed-only combat & healing, real counterattack HP loss driving `GetUnitItemHealAmount` + `GetBattleUnitStaffExp` healing, real `BattleApplyExpGains` + `UpdateUnitFromBattle`, and real `CanUnitUsePromotionItem` + `ApplyUnitPromotion` -> Phase 4 post-clear stipends/ending items/boss withdrawal including `CH-08` Krahl fought before clear and post-clear `+2,000G`/Master Seal deferred) across all 20 mandatory chapters (`CH-00..CH-FINAL`, skipping optional `CH-05X`/`CH-18X` and legendaries) attaining all 8 anchor level bands (`A..H`).
    - **Bounded legal-turn clearability pass (`legal_turn_clearability_passed`):** Self-contained 20-mandatory-chapter chronological tactical simulation (`RunLegalTurnClearabilitySuite`) executing turn-by-turn on real decoded `.mar`/`.tmx` terrain maps using real class movement cost tables (`data_movecost.c`), real `UNIT_MOV(u)`, exact `sGradoCh*DeploySlots` deployment and chapter enemy spawn coordinates, strict 1-action-per-turn enforcement via `US_UNSELECTABLE` (`double_action_violations == 0`), independent Dijkstra movement verification (`teleport_violations == 0`), exact weapon `[minRange, maxRange]` and staff range enforcement (`range_violations == 0`), alternating Player, Enemy, and NPC Phases with production start-of-phase terrain recovery (`TerrainTable_HealAmount`/`TerrainTable_HealsStatus`) before phase events per `src/bm.c:104-110`, active Enemy Phase movement and combat via linked `src/bmbattle.c` + `src/bmphase.c::AreUnitsAllied` evaluating every usable enemy weapon slot (`EquipUnitItemSlot`) and targeting/pursuing all hostile blue and green units, real `turnBasedEvents` execution (including reinforcements, defense clear timers, mid-chapter choices, omens, and `CH-16` `TILECHANGE(0/1)` fissure terrain mutations via `TileConfiguration1`), legal on-tile chest opening & shopping, real `UnitRescue`/`UnitDrop` escort and Lord-protection maneuvers, Amelia and required-escort (`CH-11` Grain Wagons, `CH-15` Rausten Envoy) survival, and chapter objective completion (`DEFEAT_BOSS`, `DEFEAT_ALL`, `SEIZE`, `DEFENSE`, `ESCAPE`) within bounded turn limits (`<= 30` turns, `<= 45` on `CH-FINAL`) through defeating `BOSS-DREAM`.
  - **`TEST-ECONOMY`:** Full 22-chapter execution produces monotonic non-negative gold with idempotent replay (`CH-18 == 40,800G`, `CH-FINAL == 42,300G`, mandatory-only `39,800G`, bounded choice spread `41,300G..46,300G`, no overflow), and all 9 choice families (including `CH-14` `CHOICE-VILLAGE`) are verified dynamically through real production benefit/cost consumers (`ch*_events.c`, `grado_ending_rules.h`, and `EventScr_GradoChFinal_Ending`) without dominating or locking endings.
  - **`TEST-SHOP`:** All 7 authored shops (52 items) validate via real `ArmoryCommandUsability`/`VendorCommandUsability` and real `GetItemCost`/`GetItemMaxUses` with redundant Door/Chest Keys and Secret Armory Master Seals.
  - **`TEST-PROMOTION`:** Real `CanUnitUsePromotionItem` + `gPromoJidLut` validate all 20 promotable unpromoted characters (including Amelia `CLASS_RECRUIT -> CLASS_ARMOR_KNIGHT_F/CLASS_CAVALIER_F -> Tier 2` and Ewan `CLASS_PUPIL_T1`), all 9 free promotion items are dynamically counted by executing enemy drops, `StartAvailableChestTileEvent` chests (preserving `CH-04`'s separate production route with zero unregistered fallback), and ending `EventScr` `GIVEITEMTO` rewards into unit inventory, and live `ProcScr_PromoMain` activates on the booted ROM.
- **Negative controls:**
  - Direct `UnitAutolevelPenalty` on non-autoleveled recurring promoted bosses (`CH-13` Baldric, `CH-16` Weiss, `CH-18` Roderich) proves the Easy-mode buff/no-op failure prevented by `Grado_ApplyChapterDifficultyBonus`.
  - Wrong-destination, self-loop, and broken-optional-branch `MNC2` scripts fail `ValidateEndingTransition`; benched (`US_NOT_DEPLOYED`) fighters and healers are excluded from combat and staff healing; real seeded `BattleUnwind` unit controls prove both high-RN `BattleRoll2RN` misses (`0` dmg, `0` kill) and `CH-12` Newlyon `ITEM_DARK_NOSFERATU` `BATTLE_HIT_ATTR_HPSTEAL` counterattack healing.
  - Removing `CH-12 (15,2)`'s chest registration (either from `Grado_TryDispatchScriptedChest` while its `LOCA` remains, or from a filtered `locationBasedEvents`) fails to credit `ITEM_MASTERSEAL` in both the no-grind chest collector/simulation and the promotion-supply checker; stripping Lockpicks/Keys, benching the Thief while a non-Thief holds a Lockpick, or having `< 300G` for a shop `ITEM_CHESTKEY` blocks chest opening and prevents crediting chest gold or promotion items (with full-campaign `SIM_FLAG_STRIP_KEYS` blocking all 15 mandatory chests, forfeiting `12,000G` and all 5 chest promotion items, and failing qualification).
  - Stripping healing supplies or chapter gold causes the mandatory-path resource-budget simulation to fail (`healing_supply_exhausted` / `insufficient_gold` / `weapon_supply_exhausted`); hardening an enemy to `def=99, res=99` (`enemy_unkillable`) or stripping all usable weapons (`weapon_supply_exhausted`) fails immediately with `0` combat EXP awarded.
  - **Legal-turn tactical controls (all required before `legal_turn_clearability_passed == true`):**
    - **Secondary-ranged-weapon control (`legal_turn_secondary_weapon_control_verified`):** On `CH-11`, Krahl carrying `ITEM_AXE_STEEL` in slot 0 and `ITEM_BOW_LONGBOW` in slot 1 is verified across both paths: `LegalEstimateEnemyThreatAt` detects range 2 and range 3 Longbow threats (and `0` at range 4) while Steel Axe remains in slot 0, and `LegalActEnemyUnit` selects, equips (`EquipUnitItemSlot`), and fires the Longbow at range 3 and range 2 with real HP damage and durability loss.
    - **Exposed-escort negative control (`legal_turn_exposed_escort_rejected`):** On `CH-15`, placing the required green Rausten Envoy west of the Fighter while Amelia sits east proves enemies pursue toward hostile green units (`!AreUnitsAllied`), and leaving the green Envoy unguarded causes enemies to attack and kill the Envoy (`GradoCh15_IsEnvoyAlive() == FALSE`, `EVFLAG_GAMEOVER`), failing `LegalSimRunChapter` with `ch15_envoy_died` while Amelia remains alive.
    - **Terrain-regeneration negative control (`legal_turn_regen_neg_control_verified`):** On `CH-FINAL` Normal, `BOSS-DREAM` on `(10, 2)` `TERRAIN_GATE_CASTLE` restores `+7 HP` (`floor(72 * 10 / 100)`) at every Enemy Phase start before phase events; a class-cap-legal range-3 Sniper dealing `4 dmg/turn` (`<= 7`, `0` counter, `0` Nosferatu drain) is out-healed (`terrain_hp_restored >= 72`) and fails `LegalSimRunChapter` with `turn_limit_exceeded` and `0` boss defeat.
    - **Blocked-route negative controls (`legal_turn_blocked_route_rejected`):** Sealing `CH-00` vertically at `x=8` (30 turns) and sealing `CH-FINAL` horizontally at `y=7` (45 turns) with solid `TERRAIN_WALL_REGULAR` (impassable to all classes including fliers) causes the exact same `LegalSimRunChapter` simulator to fail with `turn_limit_exceeded`, `0` boss kills, and `0` teleport/action/range violations.
  - Removing a chest Master Seal reward fails both native promotion-supply qualification and static quantity auditing.
  - `CH-02` Armory returns `MENU_NOTSHOWN` before its open turn; `CH-09` Vendor returns `MENU_NOTSHOWN` before Relief Station Visit; `CH-15` Vendor returns `MENU_NOTSHOWN` on `MED=REFUSE` (verified both natively and live on ARM7TDMI across all 64 `sProcArray` proc slots matching `src/proc.c::MAX_PROC_COUNT`, where every closed-shop assertion first confirms the expected `gPlaySt.chapterIndex`, live `sProc_Menu`/`gUnitActionMenuDef` capture, and `Wait == MENU_ENABLED (1)`, with missing-menu and high-index `slot >= 32` enabled-shop negative controls failing closed).
  - `CanUnitUsePromotionItem` rejects level `< 10` (`Lv 9`), all 5 promoted allies (`Duessel`, `Saleh`, `Tana`, `L'Arachel`, `Dozla`), `Tethys` (`CLASS_DANCER` Lv 20), and mismatched class/crest pairings; on live ARM7TDMI, both promotion negative controls (`Lv 9` Recruit and `Lv 20` Dancer) require exact `Use` availability `MENU_DISABLED (2)` and fail closed on `None` or any other code.
  - Missing built ROM/ELF fails closed in `check_m9_emulator`; `FE8_PROJECT=default` and `FE8_PROJECT_PROFILE=reference` exclude all Grado gameplay/economy providers.
- **Dependencies & conflicts:** Stacked on M8 (`#336`). Uses only existing FE8 difficulty, shop, promotion, and world-map mechanics (`PILLAR-VANILLA-FIRST`); preserves Grado schema v1 (`EXPANSION_SAVE_COMPAT_EPOCH=256`) and adds no new core compile flags.
- **Automation mapping:** Automated end-to-end by `examples/restoration-of-grado/m9/verify_m9_slice.py`, `examples/restoration-of-grado/m9/test_m9_economy_difficulty.c`, and `scripts/localization/game_catalog/tests/test_grado_m9_economy_difficulty.py`.
- **Known limitations & subjective-judgment boundary:** Automated M9 qualification proves deterministic economy schedules, anchor combat math, monotone three-difficulty enemy/boss scaling, finite reinforcements, shop gating/pricing, promotion usability, no-grind story progression, and live ARM7TDMI execution. Material subjective player-experience judgment (pacing feel, perceived tension, subjective fairness across a full human playthrough) is distinct from deterministic balance verification and is explicitly not claimed by automated checks. Live `check_m9_emulator` requires the built `primary` release ROM and ELF under `build/projects/restoration-of-grado/primary/release/aapcs/`.
