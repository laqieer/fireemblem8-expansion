# Restoration of Grado — M3 Mid-Campaign (`#331`)

Mid-campaign milestone delivering **CH-05 (Lyon's Library)**, optional gaiden
**CH-05X (Unsent Letters)**, **CH-06 (The Renais Envoys)**, **CH-07 (Glen's Old
Guard)**, and **CH-08 (Revolt on the Salt Road)** under
`FE8_PROJECT=restoration-of-grado`, extending the playable campaign cleanly from
`CH-00` through `CH-08` (`10` chapters) without affecting default framework or
archival builds.

## Delivered Scope

- **Five playable mid-campaign chapters (`CH-05`, `CH-05X`, `CH-06`, `CH-07`, `CH-08`):**
  - **CH-05 (`GRADO_CHAPTER_CH05 = 5`, `CH05.mar`, 17×12):** Seize `(15,5)` vs
    `BOSS-CH05-CORBIN`; recruit `CHAR-VERA` (`(5,2)`, auto-joins at chapter end
    if uncontacted and alive); scripted chests `(8,2)` Lyon's lockbox
    (`GRADO_FLAG_CH05X_OPEN`), `(13,1)` Elfire (`GIVEITEMTO`), `(13,10)` `1,500G`,
    and Steward Village `(3,2)` `1,000G` driving `GRADO_FLAG_CH05_ARCHIVE_COUNT`
    (`0..4`); branches dynamically to `GRADO_CHAPTER_CH05X` if unlocked or skips
    directly to `GRADO_CHAPTER_CH06` if locked.
  - **CH-05X (`GRADO_CHAPTER_CH05X = 6`, `CH05X.mar`, 15×11):** Optional Gaiden
    Defeat-All vs `BOSS-CH05X-ECHO`; letter reads `(3,2)`, `(7,8)`, blue-only
    inner desk `(11,2)` (`GRADO_FLAG_CH05X_LETTERS_ALL` + Energy Ring via
    `GIVEITEMTO`), `1,000G` chest `(10,9)`, `GRADO_FLAG_CH05X_WISH` persistence.
  - **CH-06 (`GRADO_CHAPTER_CH06 = 7`, `CH06.mar`, 19×12):** Returning Renais
    escort wave (`Franz`, `Vanessa`, `Neimi`, `Colm`); Villages `(5,2)` `1,000G`
    and `(13,10)` Mend (`GIVEITEMTO`); Vendor `(2,2)`; Seize `(17,6)` triggers
    three-way `CHOICE-RENAIS` (`FULL` +`2,000G`, `LIMITED` +`1,000G`, `DECLINE`
    `0G`) committed idempotently to `GRADO_STATE_RENAIS`.
  - **CH-07 (`GRADO_CHAPTER_CH07 = 8`, `CH07.mar`, 17×13):** Defeat-Boss
    `BOSS-CH07-DELVIN` `(8,3)` (ordered first in `sGradoCh07Enemies` so
    `GetEnemyBossUnit()` targets Delvin ahead of Oran/Baldric); two
    `ITEM_BALLISTA_REGULAR` trap emplacements at `(5,2)` and `(11,2)` for the
    two `CLASS_ARCHER` emplacements (with empty `extraTrapsInHard` so Hard mode
    never duplicates traps); Cormag-only recruitment of `CHAR-FALK` `(10,8)`
    (neutral wrong-speaker refusal when Cormag is active, retired-Cormag refusal
    when `GRADO_STATE_RETREAT_CORMAG != 0`); Cormag–Oran `(6,8)` talk stands
    down the wavering wyvern squadron (`GRADO_FLAG_CH07_GUARD_KEPT`); non-lethal
    `EventScr_GradoCh07_BaldricWithdraw` bound in `gDefeatTalkList` preserves
    Baldric even on lethal combat hits.
  - **CH-08 (`GRADO_CHAPTER_CH08 = 9`, `CH08.mar`, 19×14):** Three-stronghold
    Salt Road revolt; `CHAR-HALRIC` recruitment `(8,10)`; project-localized
    friendly supply convoy wagon (`0x97`, `UI-NAME-NPC-CH08-CONVOY` /
    `UI-DESC-NPC-CH08-CONVOY`); Village `800G`, Chest `(16,3)` `1,000G`,
    Customs Treasury `2,000G` + Master Seal; non-lethal
    `EventScr_GradoCh08_KrahlWithdraw` bound in `gDefeatTalkList` preserves Krahl
    for `CH-11`; three-way `CHOICE-SALTROAD` (`SUPPRESS` / `CONCEDE` / `AUTONOMY`)
    committed idempotently to `GRADO_STATE_SALTROAD`.
- **Nine new authored original GBA portrait packages (`#534`-authorized):**
  `vera=53`, `corbin=54`, `echo=55`, `selas=57`, `falk=58`, `oran=59`,
  `delvin=60`, `halric=61`, `krahl=62` — strict 128×112 4-bit indexed PNG with
  `tRNS` index-0 transparency and `PLTE == .pal` (`33` total manifest records).
- **Trilingual localization (`en`/`ja`/`zh-Hans`):** Expanded to **332**
  AI-LQA-accepted segments (`target_count=333`, `release_target_count=3746`, `0`
  fallbacks, `0` unresolved, `996/996` native C render probes passing), localized
  Grado titles for all 10 chapters (`titleId 0..9`), project-authored
  `descTextId >= 3414` on all remapped M3 characters and localized CH-08 convoy
  name/description (`0x97`, `>= 3414`), and zero inherited stock
  `supportData` across all 256 character rows (until M7 `#335` authors
  reciprocal Grado support tables).

## Dependencies and Conflicts

- **Dependencies:** M2 (`#330` / `#542`), M1 (`#329` / `#541`), M0B (`#328` /
  `#540`), `#316`/`#533`, `#325`, `#326`, `#327`, `#374`/`#530`, `#375`/`#531`.
- **Conflicts:** None with `FE8_PROJECT=default` or archival `fireemblem8.gba`.

## TC-GRADO-M3-001

### Verify Restoration of Grado M3 mid-campaign (`CH-05`/`CH-05X`/`CH-06`/`CH-07`/`CH-08`), Gaiden gating, Renais & Saltroad choices, and non-lethal antagonist withdrawals

- **Case ID:** `TC-GRADO-M3-001`
- **Issue:** `#331` (umbrella `#311`)
- **Supported profiles:** `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary`
  (`en,ja,zh-Hans`, 32 MiB, epoch `256`), plus backup profiles; negative control
  `FE8_PROJECT=default`.
- **Prerequisites & clean start:** Clean checkout with modern `arm-none-eabi`
  toolchain, host tools (`./build_tools.sh`), and headless `libmGBA`; blank SRAM.
- **Exact actions:**
  1. Run `python3 examples/restoration-of-grado/m3/verify_m3_slice.py check-all`.
  2. Run `python3 -m unittest scripts.localization.game_catalog.tests.test_grado_m3_mid_campaign -v`.
  3. Build the M3 `primary` 32 MiB release ROM:
     `make expansion-modern-rom MODERN_CONFIG=release FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary -j$(nproc)`.
  4. Verify live ARM7TDMI boot & progression on the built M3 ROM via
     `verify_m2_slice.py check-m2-emulator` and live CH-06 `CHOICE-RENAIS` +
     CH-08 `CHOICE-SALTROAD` target-ROM scenarios (START skip protection, held
     advance rejection, visible BG0/BG1 menus, B-cancel, fresh A confirmation)
     via `verify_m3_slice.py check-m3-emulator`.
- **Observable expected results:**
  - All 5 M3 maps and all 96 parsed production `UnitDefinition` spawns (full
    9–10 slot walkable deployment tables + fallbacks + NPCs + enemies +
    reinforcements) + 24 landmarks validate on walkable `TileConfiguration1`
    terrain with zero tracked `.bin`.
  - All 9 M3 authored portraits pass 4-bit indexed PNG/`tRNS`/`PLTE == .pal`/manifest checks.
  - Strict-linked native C suite passes all 6 contracts (`TEST-CH05-MAIN`,
    `TEST-CH05X-LOCKED/UNLOCKED`, `TEST-CH05X-MAIN`, `TEST-CH06-MAIN`,
    `TEST-CH07-MAIN`, `TEST-CH08-MAIN`) executing real `EventScr` bytecode
    (`ASMC`, `SVAL`, `GIVEITEMTO`, `MNC2`, `BEQ`/`BNE`), real `StartAvailableChestTileEvent`
    and `StartAvailableTileEvent` scripted chests, casualty/retirement dialogue
    branches (Franz dead, all envoys lost `ENVOY_SAFE == 0`, Cormag retired
    CH-07 opening, Halric dead as NPC or after recruitment, CH-08 ending replay
    one-shot gold + Master Seal), deferred post-combat Baldric/Krahl
    withdrawals, and `bmsave.c` Normal + Suspend SRAM persistence.
  - Live headless `libmGBA` execution on the exact 32 MiB `primary` release ROM
    (`verify_m3_slice.py check-m3-emulator`) proves real ARM7TDMI `Proc`
    scheduling, key scanning, `StartMenu`/`RedrawMenu`/`Menu_OnIdle`, and
    `Event10_ModifyEvBit(0x1)` for both CH-06 `CHOICE-RENAIS` and CH-08
    `CHOICE-SALTROAD`: `START` skip protection, held `A` rejection across both
    3-way and Yes/No confirm menus, visible non-black BG0/BG1 menus, `B`
    blocked on 3-way menus, `B` cancel on confirm menus leaving state/gold
    unset, and fresh `A` confirmation transitioning to CH-07 / CH-09.
  - Both `FE8_PROJECT_PROFILE=primary` (32 MiB, all 3,746 trilingual targets,
    `fallback=0`, `unresolved=0`) and `FE8_PROJECT_PROFILE=reference` build and
    link cleanly with M3 scripted-chest dispatch isolated from `reference`.
- **Negative controls:** Non-Cormag fails Falk recruitment; all-envoys-lost
  leaves `GRADO_FLAG_CH06_ENVOY_SAFE == 0` across Normal SRAM save/reload while
  CH-06 clear succeeds; CH-08 full ending replay grants no duplicate gold or
  Master Seal; CH-05 clear without Lyon's lockbox skips CH-05X (`EVT_SLOT_C == 0`);
  second Renais/Saltroad choice call preserves first choice idempotently;
  unauthored `titleId == 10` returns `FALSE`; `FE8_PROJECT=default` excludes all
  Grado M3 files.
- **Save compatibility & cleanup:** Grado schema v1 (`epoch 256`); all tests run
  in temporary directories leaving the checkout clean.
- **Known limitations:** Live `libmGBA` verifies boot, organic early-campaign
  progression, and both CH-06 `CHOICE-RENAIS` & CH-08 `CHOICE-SALTROAD`
  ending-menu interaction paths on the exact 32 MiB `primary` release ROM;
  the host native C suite provides event/state coverage using stubbed unit
  services and a test event interpreter against real `ch05..ch08_events.c`,
  `native_flags.c`, `chapter_title.c`, and `bmsave.c`, while full multi-turn
  target-ROM combat playthroughs across CH-05..CH-08 remain outside these host
  checks.
