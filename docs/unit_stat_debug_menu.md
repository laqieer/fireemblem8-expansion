# Map unit stat debug menu (issue #578 / unified debug build #634)

`EXPANSION_UNIT_STAT_DEBUG_MENU` adds a live game-map debug menu for tweaking
unit stats directly in RAM across **all four factions** (**Blue** / 1P,
**Red** / 2P, **Green** / 3P, and **4P / Purple**) during game balance
testing.

Starting with issue #634, it is **enabled by default in the single unified
`MODERN_CONFIG=debug` build** (alongside the Debug Tools hub, Diagnostics
views, Save Fixtures, and packaged as `-debug.bps` instead of a separate
`-unitstat.bps`) and **default-off (`0`) in `MODERN_CONFIG=release`**. Both
explicit `EXPANSION_UNIT_STAT_DEBUG_MENU=0` (debug negative control) and
explicit `EXPANSION_UNIT_STAT_DEBUG_MENU=1` (opt-in release balance build)
remain strictly validated and supported. On a live map in unified debug builds,
it can be opened either directly via **`SELECT + A`** or through the Debug
Tools hub (`SELECT + R` → Page 2 → **`Unit Stat Editor`**).

The indexed tester procedure is
[`TC-UNITSTAT-001`](test-cases/unit-stat-debug-menu.md#tc-unitstat-001-tweak-blue-red-green-and-4p-unit-stats-in-ram-on-the-live-map).

## Build flag

| Autoconf option | Make setting | C macro (`include/expansion_config.h`) | Default | Effect |
| --- | --- | --- | --- | --- |
| `--enable-unit-stat-debug-menu` | `EXPANSION_UNIT_STAT_DEBUG_MENU` | `FE8_EXPANSION_UNIT_STAT_DEBUG_MENU` | `1` in `MODERN_CONFIG=debug`, `0` in `MODERN_CONFIG=release` | Link and enable the map-phase in-RAM unit stat debug menu for Blue, Red, Green, and 4P/Purple units (automatically part of the unified `-debug.bps` build). |

Persist via GNU Autoconf or pass as a one-off Make override:

```bash
# Release balance-testing build (default MODERN_CONFIG=release)
./configure --enable-unit-stat-debug-menu
make

# One-off Make override (debug or release)
make expansion-modern-rom MODERN_CONFIG=release MODERN_ABI=aapcs EXPANSION_UNIT_STAT_DEBUG_MENU=1
make expansion-modern-rom MODERN_CONFIG=debug   MODERN_ABI=aapcs EXPANSION_UNIT_STAT_DEBUG_MENU=1
```

### Validation, identity, and archival behavior

- `scripts/modernize/expansion_config.py` and `include/expansion_config.h`
  enforce strict `0` or `1` values (`-1`, `2`, and non-numeric text fail fast).
- Enabling the flag folds `features.unit_stat_debug_menu = 1` into
  `FE8_EXPANSION_CONFIG_FINGERPRINT` and emits `"unit_stat_debug_menu": 1` in
  `expansion_build_metadata.json`. Leaving it at its default `0` preserves
  existing default fingerprints byte-for-byte.
- **Zero disabled footprint:** when `EXPANSION_UNIT_STAT_DEBUG_MENU=0`,
  `src/expansion_unit_stat_debug_menu.c` emits zero symbols and `src/playerphase.c`
  compiles out its hotkey call site completely (zero ROM, EWRAM, or IWRAM impact).
- **Archival lane:** `src/expansion_unit_stat_debug_menu.c` is excluded from
  `CFILES`, and `make legacy EXPANSION_UNIT_STAT_DEBUG_MENU=1` fails fast.
- **Save compatibility:** no save struct, migration, or
  `EXPANSION_SAVE_COMPAT_EPOCH` change. The menu performs zero SRAM writes, and
  every editable stat bound respects both `UnitCheckStatCaps()` and packed
  save/suspend bitfields (`GameSavePackedUnit` / `SuspendSavePackedUnit`).

## Opening the menu and controls

During interactive `PlayerPhase_MainIdle` on a live game map, press the map
entry hotkey (default **`SELECT + A`**, overridable via
`FE8_EXPANSION_UNIT_STAT_DEBUG_MENU_HOTKEY_MASK` with unconditional compile-time
collision `#error` guards against `0`, soft-reset combos, bare map keys, and
`FE8_EXPANSION_DEBUGTOOLS_MAP_HOTKEY_MASK`):

- **Cursor-first targeting:** if the map cursor is over a live unit of **any**
  faction (`FACTION_BLUE` `0x01..0x3E`, `FACTION_RED` `0x81..0xB2`,
  `FACTION_GREEN` `0x41..0x54`, or `FACTION_PURPLE` / 4P `0xC1..0xC5`), the
  menu opens directly on that unit. If the cursor is on an empty tile, it opens
  on the first live on-map unit across the four faction pools.
- **Safety boundaries:** opening is rejected cleanly (no state change) when no
  live unit exists on the map, when the menu or `DebugTools` hub is already
  active, or when an event engine, battle event, battle daemon, map fade, or
  camera move is active. Soft-reset key chords are ignored by the hotkey check.

| Input | Action |
| --- | --- |
| `UP` / `DOWN` | Select one of the 12 stat rows (wraps around) |
| `LEFT` / `RIGHT` | Decrease / increase selected stat by `1` immediately in RAM |
| `A` | Fast-increment selected stat by `+5` (clamped to valid cap) |
| `L` / `R` | Switch to previous / next live on-map unit across Blue, Red, Green, and 4P/Purple |
| `START` | Full-heal current unit (`SetUnitHp(unit, GetUnitMaxHp(unit))`) |
| `SELECT` | Reset current unit's 12 stats back to its session-entry snapshot |
| `B` | Close menu, restore BG/palette/side windows, refresh map & unit sprites |

## Editable RAM stats and bounds

Every mutation revalidates target identity (slot, character ID, class ID,
alive/on-map status) and runs authoritative engine helpers (`SetUnitHp`,
`UnitCheckStatCaps`).

| Row | `struct Unit` field | Bounds | Notes |
| --- | --- | --- | --- |
| `LV` | `level` | `1..20` (`UNIT_LEVEL_MAX`) | Direct level adjustment |
| `EXP` | `exp` | `0..99`, `--` (`UNIT_EXP_DISABLED`) | `LEFT` from `0` toggles `--`; `RIGHT`/`A` from `--` enters `0`/`5` |
| `HP` | `curHP` | `1..GetUnitMaxHp(unit)` | Applied via `SetUnitHp()` |
| `MHP` | `maxHP` | `1..120` (Red), `1..60` (Blue/Green/4P) | Matches `UNIT_MHP_MAX`; lowering below `curHP` clamps `curHP` via `SetUnitHp()` |
| `STR` | `pow` | `0..min(UNIT_POW_MAX(unit), 31)` | Verified with `UnitCheckStatCaps()` |
| `SKL` | `skl` | `0..min(UNIT_SKL_MAX(unit), 31)` | Verified with `UnitCheckStatCaps()` |
| `SPD` | `spd` | `0..min(UNIT_SPD_MAX(unit), 31)` | Verified with `UnitCheckStatCaps()` |
| `LCK` | `lck` | `0..min(UNIT_LCK_MAX(unit), 31)` | Verified with `UnitCheckStatCaps()` |
| `DEF` | `def` | `0..min(UNIT_DEF_MAX(unit), 31)` | Verified with `UnitCheckStatCaps()` |
| `RES` | `res` | `0..min(UNIT_RES_MAX(unit), 31)` | Verified with `UnitCheckStatCaps()` |
| `CON` | `conBonus` | `0..min(31, max(0, UNIT_CON_MAX - UNIT_CON_BASE))` | Displayed as effective `UNIT_CON(unit)` plus bonus |
| `MOV` | `movBonus` | `0..min(15, max(0, UNIT_MOV_MAX - UNIT_MOV_BASE))` | Displayed as effective `UNIT_MOV(unit)` plus bonus |

The panel renders using the GBA 8x8 debug font (`SetupDebugFontForBG(0, 0)`) on
BG0 over a `DrawUiFrame2(1, 1, 28, 18, 0)` box on BG1, avoiding Text allocator
usage and remaining compatible with every enabled locale (`en`, `ja`,
`zh-Hans`, EU, `qps-ploc`).

## Dependencies and conflicts

- **Depends on:** modern GCC/AAPCS build (`FE8_EXPANSION_MODERN_BUILD`),
  `PlayerPhase_MainIdle` (`src/playerphase.c`), authoritative unit/map/UI
  helpers (`GetUnit`, `GetUnitMaxHp`, `SetUnitHp`, `UnitCheckStatCaps`,
  `RefreshEntityBmMaps`, `RenderBmMap`, `RefreshUnitSprites`, `DrawUiFrame2`,
  `SetupDebugFontForBG`, `PrintDebugStringToBG`,
  `EndPlayerPhaseSideWindows`/`StartPlayerPhaseSideWindows`).
- **Dependents:** none.
- **Conflicts:** active `DebugTools` hub, active event/battle/fade/camera
  procs, archival `make legacy` lane (`EXPANSION_UNIT_STAT_DEBUG_MENU=1` fails
  fast), and hotkey overrides colliding with soft-reset combos, bare map keys,
  or `FE8_EXPANSION_DEBUGTOOLS_MAP_HOTKEY_MASK`.
- **Explicit none:** no dependency on `FE8_EXPANSION_DEBUGTOOLS_ENABLED`,
  starter gameplay flags, localization selection, autoplay, custom spells, HQ
  mixer, flashcart flags, or save migration.

## Validation

```bash
python3 -m unittest tools.gba-playtest.tests.test_unit_stat_debug_menu -v
make expansion-modern-unit-stat-debug-menu-check MODERN_CONFIG=debug MODERN_ABI=aapcs
make expansion-modern-unit-stat-debug-menu-check MODERN_CONFIG=release MODERN_ABI=aapcs
```
