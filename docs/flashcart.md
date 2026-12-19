# Flashcart-safety build gates (issue #558)

Three permanent, default-off GNU Autoconf/Make/C switches let rebuilt
modern `arm-none-eabi` ROMs run safely on flashcarts and repro cartridges,
including **EZ-FLASH OMEGA**.

## Build flags

| Autoconf option | Make variable | C macro (`include/expansion_config.h`) | Default | Effect |
| --- | --- | --- | --- | --- |
| `--enable-disable-autosave` | `EXPANSION_DISABLE_AUTOSAVE` | `FE8_EXPANSION_DISABLE_AUTOSAVE` | `0` | Suppress high-frequency automatic in-game suspend/SRAM writes while keeping manual `Suspend` and `Save`. |
| `--enable-flashcart-safe-header` | `EXPANSION_FLASHCART_SAFE_HEADER` | `FE8_EXPANSION_FLASHCART_SAFE_HEADER` | `0` | Mask vanilla Fire Emblem GBA header identity (`BE8E` -> `BE8X`, default `FIREEMBLEM2E` -> `FE8EXPANSION`). |
| `--enable-ezflash-omega` | `EXPANSION_EZFLASH_OMEGA` | `FE8_EXPANSION_EZFLASH_OMEGA` | `0` | Composite EZ-FLASH OMEGA profile enabling both `EXPANSION_DISABLE_AUTOSAVE=1` and `EXPANSION_FLASHCART_SAFE_HEADER=1`. |

Persist via `./configure` or supply directly on `make`:

```bash
./configure --enable-ezflash-omega
make

make expansion-modern-rom EXPANSION_EZFLASH_OMEGA=1
make expansion-modern-rom EXPANSION_DISABLE_AUTOSAVE=1
make expansion-modern-rom EXPANSION_FLASHCART_SAFE_HEADER=1
```

## Why EZ-FLASH OMEGA needs both gates

Inspection of the upstream
[`ez-flash/omega-kernel`](https://github.com/ez-flash/omega-kernel/blob/master/source/GBApatch.c)
source (`source/ezkernel.c`, `source/NORflash_OP.c`, `source/GBApatch.c`,
`source/Fire_Emblem_1692_patch.s`, `source/Fire_Emblem_B_patch.s`,
`source/saveMODE.h`, `source/reset_table.h`) shows:

1. **Kernel game recognition uses Game Code (`0xAC`), not Title (`0xA0`)**:
   - `Check_Fire_Emblem()` runs unconditionally across **all four** boot/NOR
     paths (`GBApatch_Cleanrom`, `GBApatch_PSRAM`, `GBApatch_Cleanrom_NOR`,
     `GBApatch_NOR`), including Clean Boot.
   - When `*(u32*)GAMECODE` at ROM offset `0xAC` matches `"BE8E"`
     (`0x45384542`, this framework's default `EXPANSION_ROM_GAME_CODE`),
     `Check_Fire_Emblem()` overwrites five hardcoded vanilla FE8U offsets
     (`0xA4E00`, `0xA4E58`, `0xA4FDC`, `0xA50FC`, `0xA5BB8`) with Thumb
     long-branch stubs (`0x47004800`), writes `Fire_Emblem_B_patch` at
     `0xFFF900`, and sets `Modify_address_B = 0x80B5D6B` (the Japanese
     `"BE8J"` path uses `Fire_Emblem_1692_patch.s` at `0xA9844..0xAA5D0` /
     `0xF00000`, and European `"BE8P"` patches `0xA5738..0xA64F0` /
     `0x1FFDD00`).
   - Rebuilt modern ROMs shift function addresses (and 32 MiB profiles place
     data across `0xFFF900` / `0x1FFDD00`), so this unconditional patch
     corrupts code and data.
   - Under Boot with Addon + internal reset engine, `use_internal_engine()`
     also reads hardcoded `reset_table.h` offsets for `"BE8E"`; an
     unrecognized Game Code falls back cleanly to `PatchInternal()` scanning.
2. **Unrecognized Game Codes trigger `Set_AUTO_save(0x01)`**:
   - When `Check_Fire_Emblem()` does not match a Fire Emblem Game Code, its
     `else` branch calls `Set_AUTO_save(0x01)`, enabling hardware SRAM-to-SD
     auto-save on every SRAM write.
   - Because vanilla FE8 calls `WriteSuspendSave()` on every phase change,
     player action, AI decision, arena round, and trap trigger, leaving
     in-game autosaves active under `Set_AUTO_save(0x01)` (or on flash-save
     cartridges) causes severe flash wear and SD-flush stalls.
3. **Save-type lookup fallback (`Check_saveMODE`)**:
   - Because `"BE8X"` is absent from `omega-kernel`'s `saveMODE.h`, `< AUTO >`
     falls back from `0x11` (32 KiB `SRAM_TYPE`) to `0x10` (`EMU 64k` /
     64 KiB homebrew `SRAM_TYPE`). FE8 reads and writes only the first 32 KiB
     at `0x0E000000..0x0E007FFF`, and `< SRAM >` may also be selected
     explicitly in the kernel menu. Note that `"BE8X"` deliberately keeps the
     `'B'` normal-GBA Game Code prefix instead of `'F'` (Classic NES / Famicom
     Mini series), which triggers forced EEPROM overrides in emulators such as
     mGBA.

## Autosave suppression contract (`EXPANSION_DISABLE_AUTOSAVE`)

When `FE8_EXPANSION_DISABLE_AUTOSAVE=1`:

- **Suppressed automatic writes**:
  - `WriteAutoSuspendSave()` (declared in `include/bmsave.h`) replaces
    `WriteSuspendSave()` at the automatic gameplay call sites in
    `BmMain_SuspendBeforePhase()` (`src/bm.c`), `PlayerPhase_Suspend()` and
    `PlayerPhase_FinishAction()` (`src/playerphase.c`), `CpDecide_Suspend()`
    (`src/cp_decide.c`), `BattleGenerateArena()` (`src/bmbattle.c`),
    `ArenaContinueBattle()` (`src/bmarena.c`), and
    `HandlePostActionTraps()` (`src/bmtrap.c`). It clears
    `gBmSt.just_resumed = false` without writing SRAM so post-resume arena
    and BWL state stay consistent.
  - `PidStatsRecordLoseData()` (`src/bmsave-bwl.c`) updates `gPidStatsData`
    in EWRAM as normal while omitting its unsolicited mid-chapter SRAM writes
    (`ssb->pidStats`, `gsb->pidStats`, and `WriteSaveBlockInfo`).
- **Preserved manual & one-time writes**:
  - Explicit Map Menu `Suspend` (`MapMenu_SuspendCommand` ->
    `StartSuspendPrompt()` -> `EventScr_SuspendPrompt` ->
    `WriteSuspendPlayerIdle()` -> `WriteSuspendSave(SAVE_ID_SUSPEND)`).
  - Explicit `WriteGameSave()` / `WriteNewGameSave()` /
    `GameCtrl_SavePlayThroughData()` / `BonusClaim` saves.
  - Debug menu manual suspend (`DebugChuudanMenu_ManualSave()`, debug only).
  - Boot-time `SramInit()` 4-byte SRAM detection probe and one-time
    `UnlockSoundRoomSong()` unlocks (which already skip SRAM writes once a
    song bit is set).
  - Resuming a manual Suspend (`ReadSuspendSave()`) leaves that manual
    Suspend slot intact in SRAM without extra writes until the next manual
    Suspend, Save, Load, or Game Over.

## Header masking contract (`EXPANSION_FLASHCART_SAFE_HEADER`)

When `FE8_EXPANSION_FLASHCART_SAFE_HEADER=1`:

- Default `EXPANSION_ROM_GAME_CODE` (`BE8E`) resolves to `BE8X` (verified
  absent from `Check_Fire_Emblem()`, `saveMODE.h`, and `reset_table.h` in
  both `omega-kernel` and `omega-de-kernel`).
- Default `EXPANSION_ROM_TITLE` (`FIREEMBLEM2E`) resolves to `FE8EXPANSION`
  unless overridden by a selected project (for example `FE8_PROJECT=restoration-of-grado`'s
  `GRADO RESTOR`) or explicit user setting.
- Explicit vanilla Fire Emblem Game Codes (`AFEJ`, `AFEC`, `AE7J`, `AE7E`,
  `AE7X`, `AE7Y`, `BE8J`, `BE8E`, `BE8P`), `'F'`-prefixed Game Codes (which
  trigger Classic NES / Famicom Mini EEPROM overrides in emulators such as
  mGBA), and vanilla FE titles (`FIREEMBLEM6`, `FIREEMBLEM7`, `FIREEMBLEME`,
  `FIREEMBLEM2J`, `FIREEMBLEM2E`, `FIREEMBLEM2P`) fail validation before
  compilation.
- Resolved values flow identically into `expansion_build_metadata.json`,
  `MODERN_EXPANSION_CPPFLAGS` (`gExpansionMetadata`), `compile_settings.txt`,
  `finalize_rom_header.py`, and `verify_rom_header.py`.

## Dependencies, conflicts, and compatibility

- **Dependencies:** `EXPANSION_EZFLASH_OMEGA=1` requires and automatically
  enables `EXPANSION_DISABLE_AUTOSAVE=1` and
  `EXPANSION_FLASHCART_SAFE_HEADER=1`.
- **Conflicts:** Explicit contradiction (`EXPANSION_EZFLASH_OMEGA=1` with
  `EXPANSION_DISABLE_AUTOSAVE=0` or `EXPANSION_FLASHCART_SAFE_HEADER=0`,
  or `EXPANSION_FLASHCART_SAFE_HEADER=1` with a vanilla FE Game Code/Title)
  is rejected by `expansion_config.py`, `./configure`, and
  `include/expansion_config.h` (`#error`). All three flags are unsupported by
  the archival `make legacy` / `make fireemblem8.gba` lane and fail fast
  before compilation.
- **Save compatibility & resources:** All three flags participate in
  `config_fingerprint` only when non-zero (preserving the pre-feature default
  fingerprint when `0`) without changing `EXPANSION_SAVE_COMPAT_EPOCH`,
  `struct SaveBlocks`, `struct ExpansionSaveMeta`, generated data, or
  localization. Zero EWRAM/IWRAM headroom is consumed. `make
  expansion-modern-flashcart-check` verifies `FE8_PROJECT=default` end-to-end
  in `libmGBA`; custom projects such as `FE8_PROJECT=restoration-of-grado`
  build with `EXPANSION_EZFLASH_OMEGA=1` via `expansion-modern-rom` /
  `expansion-modern-flashcart-enabled-rom` and run their own project scenarios.
- **Tester-facing cases:** [`TC-FLASHCART-001`](test-cases/flashcart.md#tc-flashcart-001-disable-in-game-autosave-while-preserving-manual-suspend-and-save),
  [`TC-FLASHCART-002`](test-cases/flashcart.md#tc-flashcart-002-mask-vanilla-gba-rom-header-identity-against-flashcart-kernel-recognition), and
  [`TC-FLASHCART-003`](test-cases/flashcart.md#tc-flashcart-003-ez-flash-omega-composite-build-gate-and-hardware-check).
