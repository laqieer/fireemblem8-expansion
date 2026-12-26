# Map unit stat debug menu cases

These procedures cover the permanent, default-off map unit stat balance debug
menu introduced by issue
[#578](https://github.com/laqieer/fireemblem8-expansion/issues/578) and
documented in [`docs/unit_stat_debug_menu.md`](../unit_stat_debug_menu.md).

## TC-UNITSTAT-001: Tweak Blue, Red, Green, and 4P unit stats in RAM on the live map

- **Feature / originating issue:** `map-unit-stat-debug-menu` /
  [#578](https://github.com/laqieer/fireemblem8-expansion/issues/578) and
  [#634](https://github.com/laqieer/fireemblem8-expansion/issues/634).
- **Supported configuration or artifact:** unified modern AAPCS `debug`
  source builds (`MODERN_CONFIG=debug`, `-debug.bps`, where
  `EXPANSION_UNIT_STAT_DEBUG_MENU` defaults to `1` alongside the Debug Tools
  hub) and modern AAPCS `release` source builds configured with
  `--enable-unit-stat-debug-menu` / `EXPANSION_UNIT_STAT_DEBUG_MENU=1`,
  compared against matching `EXPANSION_UNIT_STAT_DEBUG_MENU=0` negative
  controls.
- **Prerequisites and clean starting state:** repository root with the modern
  ARM toolchain, host C compiler, and libmGBA backend. Use a clean temporary
  SRAM fixture when testing manually; do not overwrite personal saves.

### Actions

1. Run `python3 -m unittest tools.gba-playtest.tests.test_unit_stat_debug_menu -v`
   to verify Autoconf/config-identity validation, archival rejection, hotkey
   collision guards, disabled-build symbol omission, and real-source host
   execution linked with production `src/bmunit.c` across all four factions
   (`FACTION_BLUE`, `FACTION_RED`, `FACTION_GREEN`, `FACTION_PURPLE`/4P) and
   all 12 stats (`LV`, `EXP`, `HP`, `MHP`, `STR`, `SKL`, `SPD`, `LCK`, `DEF`,
   `RES`, `CON`, `MOV`).
2. Run
   `make expansion-modern-unit-stat-debug-menu-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
   and
   `make expansion-modern-unit-stat-debug-menu-check MODERN_CONFIG=release MODERN_ABI=aapcs`.
3. To exercise interactively in an emulator, boot an enabled ROM into a live
   battle map Player Phase, move the cursor onto any live Blue, Red, Green, or
   4P/Purple unit (or an empty tile), and press **`SELECT + A`**.
4. Use `UP`/`DOWN` to choose stats, `LEFT`/`RIGHT` to adjust by `-1`/`+1`,
   `A` to fast-step `+5`, `START` to full-heal, `SELECT` to reset the unit to
   its session snapshot, `L`/`R` to cycle across all live Blue, Red, Green, and
   4P/Purple units on the map, and `B` to exit back to live map control.

### Expected result

- Configuration resolves `unit_stat_debug_menu=1` with a distinct
  `config_fingerprint` and unchanged `EXPANSION_SAVE_COMPAT_EPOCH`.
- Host C execution linked against production `src/bmunit.c` confirms cursor
  selection, empty-tile fallback, `L`/`R` cycling, and in-RAM editing across
  all four factions (`editedFactionMask == 0x0F`) and all 12 stats, enforcing
  `UNIT_MHP_MAX` (`120` Red, `60` Blue/Green/4P), `curHP <= GetUnitMaxHp(unit)`,
  `UnitCheckStatCaps()`, and save-pack bitfield limits, plus clean display
  restoration and map refresh on `B` exit.
- In headless libmGBA target-ROM execution for both `debug` and `release`,
  `SELECT+A` opens the menu once (ignoring a reentrant `SELECT+A`), tweaks Blue
  Eirika (`LV +1`, `STR +5`) and switches via `R` onto Red O'Neill (`STR +5`,
  `MHP +5`, `START` full heal) in EWRAM, exits cleanly on `B` with map refresh,
  preserves the whole-SRAM hash byte-for-byte (zero save writes), and leaves
  map cursor movement responsive (`RIGHT` advances `gBmSt.playerCursor.x`).

### Negative control

With `EXPANSION_UNIT_STAT_DEBUG_MENU=0`, every `ExpansionUnitStatDebugMenu*`
symbol is physically omitted from the linked ELF (`nm`), and replaying the
identical Prologue `SELECT+A` and stat-edit inputs leaves Blue and Red unit RAM
stats completely unchanged. Host negatives reject invalid flag values, archival
`make legacy EXPANSION_UNIT_STAT_DEBUG_MENU=1`, colliding hotkey masks, soft-reset
chords, empty maps, dead/hidden/rescued/out-of-bounds units, reentrant opens,
active debugtools/event/battle conflicts, and stale mid-session targets.

### Interactions and save compatibility

Independent of `FE8_EXPANSION_DEBUGTOOLS_ENABLED`, starter gameplay switches,
localization profiles, autoplay, HQ mixer, and flashcart gates; may be enabled
in either `MODERN_CONFIG=debug` or `MODERN_CONFIG=release`. Changes
`config_fingerprint` only when enabled (`1`); never modifies SRAM, save layout,
or `EXPANSION_SAVE_COMPAT_EPOCH`.

### Automation

- `python3 -m unittest tools.gba-playtest.tests.test_unit_stat_debug_menu -v`
  — `tools/gba-playtest/tests/test_unit_stat_debug_menu.py` and
  `tools/gba-playtest/tests/c/unit_stat_debug_menu_driver.c`.
- `make expansion-modern-unit-stat-debug-menu-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  — `tools/gba-playtest/run_unit_stat_debug_menu_checks.py`.
- `make expansion-modern-unit-stat-debug-menu-check MODERN_CONFIG=release MODERN_ABI=aapcs`
  — `tools/gba-playtest/run_unit_stat_debug_menu_checks.py`.

No manual-only visual, audio, or UX criterion is material.

### Cleanup and limitations

Use `make clean_fast` to clear isolated build outputs. Class/character
reassignment, inventory/weapon-rank editing, AI script editing, unit spawning,
and archival agbcc builds are intentionally unsupported.
