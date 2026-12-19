# Flashcart-safety feature cases

These procedures cover the permanent, default-off flashcart-safety switches
introduced by issue
[#558](https://github.com/laqieer/fireemblem8-expansion/issues/558) and
documented in [`docs/flashcart.md`](../flashcart.md).

## TC-FLASHCART-001: Disable in-game autosave while preserving manual Suspend and Save

- **Feature / originating issue:** `flashcart-autosave-suppression` /
  [#558](https://github.com/laqieer/fireemblem8-expansion/issues/558).
- **Supported configuration or artifact:** modern AAPCS debug and release
  source profiles with `EXPANSION_DISABLE_AUTOSAVE=1` (or
  `EXPANSION_EZFLASH_OMEGA=1`), compared against `EXPANSION_DISABLE_AUTOSAVE=0`.
- **Prerequisites and clean starting state:** repository root with the modern
  ARM toolchain, host C compiler, and libmGBA backend.

### Actions

1. Run `python3 -m unittest tools.gba-playtest.tests.test_flashcart_safety -v`.
2. Run `make expansion-modern-flashcart-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
   and `make expansion-modern-flashcart-check MODERN_CONFIG=release MODERN_ABI=aapcs`.
3. In the Prologue normal-mode scenario, start a New Game on slot 0, advance
   through Turn 1, End Phase, Enemy AI Phase, Turn 2 Player Phase (after
   Turn 1's one-time `UnlockSoundRoomSong()` unlocks for Enemy/Battle BGM),
   End Phase, Enemy AI Phase, and Turn 3 Player Phase, then open the Map Menu,
   select **Suspend**, confirm **Yes**, soft-reset with `A+B+SELECT+START`,
   and select **Resume Chapter**.

### Expected result

The host `PidStatsRecordLoseData()` test updates `gPidStatsData` in EWRAM
with `0` SRAM writes when `FE8_EXPANSION_DISABLE_AUTOSAVE=1`, and real ARM
objects for `src/bm.c`, `src/playerphase.c`, `src/cp_decide.c`,
`src/bmbattle.c`, `src/bmarena.c`, and `src/bmtrap.c` have no `WriteSuspendSave`
reference while `src/uiarena.c` retains it. In live `libmGBA` execution for
both `debug` and `release`, `SAVE_ID_SUSPEND` (`0x0E00009A`) and
`SAVE_ID_SUSPEND_ALT` (`0x0E0000AA`) remain unwritten (`0xFF`) across Turns 1–3,
and the whole-SRAM hash after Turn 3 Player Phase start matches Turn 2 Player
Phase start byte-for-byte (`0` SRAM writes across phase end, Enemy AI, and
Turn 3 start). Confirming Map Menu **Suspend** writes a valid
`SAVEBLOCK_KIND_SUSPEND` (`0x01`) slot, and soft-reset + **Resume Chapter**
restores Turn 3 cleanly with `gBmSt.just_resumed == 0` and unchanged SRAM.

### Negative control

With `EXPANSION_DISABLE_AUTOSAVE=0`, automatic `WriteSuspendSave` calls fire
and change SRAM (`SAVEBLOCK_KIND_SUSPEND`) before any manual Suspend command,
and `PidStatsRecordLoseData()` performs its direct SRAM and `WriteSaveBlockInfo`
writes.

### Interactions and save compatibility

Independent of gameplay/localization features; `EXPANSION_SAVE_COMPAT_EPOCH`
is unchanged and saves interchange with default builds. Manual `Suspend` and
`WriteGameSave` remain operational.

### Automation

- `python3 -m unittest tools.gba-playtest.tests.test_flashcart_safety -v`
  — `tools/gba-playtest/tests/test_flashcart_safety.py`.
- `make expansion-modern-flashcart-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  — `tools/gba-playtest/run_flashcart_checks.py`.
- `make expansion-modern-flashcart-check MODERN_CONFIG=release MODERN_ABI=aapcs`
  — `tools/gba-playtest/run_flashcart_checks.py`.

### Cleanup and limitations

Use `make clean_fast` only to remove isolated build artifacts. The archival
`make legacy` lane retains vanilla autosaves and rejects
`EXPANSION_DISABLE_AUTOSAVE=1`.

## TC-FLASHCART-002: Mask vanilla GBA ROM header identity against flashcart kernel recognition

- **Feature / originating issue:** `flashcart-safe-rom-header` /
  [#558](https://github.com/laqieer/fireemblem8-expansion/issues/558).
- **Supported configuration or artifact:** modern AAPCS debug and release
  source builds with `EXPANSION_FLASHCART_SAFE_HEADER=1` (default project and
  `FE8_PROJECT=restoration-of-grado`), compared with
  `EXPANSION_FLASHCART_SAFE_HEADER=0`.
- **Prerequisites and clean starting state:** repository root with clean
  temporary Autoconf/metadata directories owned by the test suite.

### Actions

1. Run `python3 -m unittest scripts.modernize.tests.test_expansion_config -v`.
2. Run `python3 -m unittest tools.gba-playtest.tests.test_flashcart_safety -v`.
3. Build with `make expansion-modern-rom MODERN_CONFIG=release EXPANSION_FLASHCART_SAFE_HEADER=1`
   and verify header offsets `0xA0..0xBD` and embedded `ExpansionMetadata`.

### Expected result

Default `BE8E` resolves to `BE8X` at offset `0xAC`, and default
`FIREEMBLEM2E` resolves to `FE8EXPANSION` at `0xA0` while preserving
project-selected titles such as `GRADO RESTOR` (`FE8_PROJECT=restoration-of-grado`)
and valid custom user titles. The recomputed header checksum (`0xBD`) and
embedded `gExpansionMetadata` match `expansion_build_metadata.json`,
`config_fingerprint` changes, and `EXPANSION_SAVE_COMPAT_EPOCH` stays
unchanged. Explicit vanilla Fire Emblem Game Codes (`BE8E`, `BE8J`, `BE8P`,
`AE7E`, `AE7J`, `AE7X`, `AE7Y`, `AFEJ`, `AFEC`) and vanilla FE titles fail
validation before compilation.

### Negative control

With `EXPANSION_FLASHCART_SAFE_HEADER=0`, the built ROM retains `FIREEMBLEM2E`
(`0xA0`) and `BE8E` (`0xAC`), and archival `make legacy` rejects
`EXPANSION_FLASHCART_SAFE_HEADER=1`.

### Interactions and save compatibility

Interacts with `EXPANSION_ROM_TITLE`, `EXPANSION_ROM_GAME_CODE`, and
`FE8_PROJECT`; leaves `EXPANSION_SAVE_COMPAT_EPOCH` and save layouts
unchanged.

### Automation

- `python3 -m unittest scripts.modernize.tests.test_expansion_config -v`
  — `scripts/modernize/tests/test_expansion_config.py`.
- `python3 -m unittest tools.gba-playtest.tests.test_flashcart_safety -v`
  — `tools/gba-playtest/tests/test_flashcart_safety.py`.
- `make expansion-modern-flashcart-check MODERN_CONFIG=release MODERN_ABI=aapcs`
  — `tools/gba-playtest/run_flashcart_checks.py`.

### Cleanup and limitations

Run `make distclean` only if `./configure` was invoked at the root. Archival
`make legacy` keeps `src/rom_header.s` (`BE8E`). `make
expansion-modern-flashcart-check`'s Prologue runtime scenario validates
`FE8_PROJECT=default`; custom projects verify headers via `verify_rom_header.py`
and gameplay via their own project scenarios.

## TC-FLASHCART-003: EZ-FLASH OMEGA composite build gate and hardware check

- **Feature / originating issue:** `ezflash-omega-profile` /
  [#558](https://github.com/laqieer/fireemblem8-expansion/issues/558).
- **Supported configuration or artifact:** modern AAPCS release (and debug)
  ROM configured via `./configure --enable-ezflash-omega` or
  `EXPANSION_EZFLASH_OMEGA=1`, compared with `EXPANSION_EZFLASH_OMEGA=0`.
- **Prerequisites and clean starting state:** clean Autoconf/build state; for
  physical hardware testing, an EZ-FLASH OMEGA cartridge running official
  `omega-kernel` on GBA/GBA SP/NDS hardware with a FAT32 microSD card.

### Actions

1. Run `python3 -m unittest tools.gba-playtest.tests.test_flashcart_safety -v`
   (including `./configure --enable-ezflash-omega` persistence and explicit
   contradiction failures against `EXPANSION_DISABLE_AUTOSAVE=0` /
   `EXPANSION_FLASHCART_SAFE_HEADER=0`).
2. Run `make expansion-modern-flashcart-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
   and `make expansion-modern-flashcart-check MODERN_CONFIG=release MODERN_ABI=aapcs`.
3. On physical EZ-FLASH OMEGA hardware, copy the non-instrumented release ROM
   (`EXPANSION_EZFLASH_OMEGA=1`) to microSD, boot via Clean Boot (`PSRAM`),
   Boot with Addon, and NOR, play turns, and verify manual `Suspend` and
   `Save` persist across a power cycle.

### Expected result

`EXPANSION_EZFLASH_OMEGA=1` resolves both `EXPANSION_DISABLE_AUTOSAVE=1` and
`EXPANSION_FLASHCART_SAFE_HEADER=1`, masks the header (`FE8EXPANSION` / `BE8X`),
and passes all `TC-FLASHCART-001` and `TC-FLASHCART-002` checks. On physical
EZ-FLASH OMEGA hardware, the ROM boots without `Check_Fire_Emblem()` ROM
corruption, avoids per-action SD auto-save stalls, and retains manual
`Suspend` / `Save` data across power cycles.

### Negative control

Contradictory flags (`EXPANSION_EZFLASH_OMEGA=1` with `=0` on either
sub-gate) and archival `make legacy EXPANSION_EZFLASH_OMEGA=1` fail before
compilation. The `EXPANSION_EZFLASH_OMEGA=0` control ROM keeps `BE8E` and
writes automatic suspend blocks during gameplay.

### Interactions and save compatibility

Implies `EXPANSION_DISABLE_AUTOSAVE=1` and `EXPANSION_FLASHCART_SAFE_HEADER=1`.
Under EZ-FLASH OMEGA `< AUTO >` save detection, unknown Game Code `BE8X`
selects `0x10` (64 KiB SRAM fallback) unless `< SRAM >` is chosen manually;
FE8 still uses 32 KiB SRAM at `0x0E000000..0x0E007FFF`.

### Automation

- `python3 -m unittest tools.gba-playtest.tests.test_flashcart_safety -v`
  — `tools/gba-playtest/tests/test_flashcart_safety.py`.
- `make expansion-modern-flashcart-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  — `tools/gba-playtest/run_flashcart_checks.py`.
- `make expansion-modern-flashcart-check MODERN_CONFIG=release MODERN_ABI=aapcs`
  — `tools/gba-playtest/run_flashcart_checks.py`.

Physical EZ-FLASH OMEGA cartridge execution (`Clean Boot`, `Boot with Addon`,
`NOR`, FPGA `Set_AUTO_save`, and microSD persistence across power cycles) is
manual-only hardware verification because no open emulator models the EZ-FLASH
OMEGA FPGA and SD controller pipeline.

### Cleanup and limitations

Delete temporary ROM/`.sav`/`.pat` files from SD/NOR or run `make distclean`
locally. Targets modern AAPCS builds only; archival `make legacy` is excluded.
