# Custom map tiles and custom terrain extension seam (Issue #708)

`include/expansion_custom_terrain.h`, `src/expansion_custom_terrain.c`, and
`scripts/assets/custom_tiles.py` provide a reusable modern-framework workflow
for adding custom GBA 16×16 map metatiles (such as library bookshelves and
study desks) to existing FE8 tilesets and binding them to new custom terrain
types with localized names, per-class movement costs, combat bonuses, healing,
battle-animation fallbacks, map linting, and Wiki rendering.

## Custom terrain extension seam (`TERRAIN_CUSTOM_0..14`)

Vanilla FE8 defines terrain IDs `0x00..0x40` (`TERRAIN_COUNT = 0x41 = 65`) in
`include/constants/terrains.h`. In `linker/iwram.ld`,
`gWorkingTerrainMoveCosts` occupies `0x004BB0..0x004BFF` (`0x50 = 80` bytes),
leaving 15 unused slots (`0x41..0x4F`) directly inside the existing IWRAM
buffer before `gStatGainSimUnit` at `0x004C00`.

- **Generic slots:** `TERRAIN_CUSTOM_0` (`0x41`) through `TERRAIN_CUSTOM_14`
  (`0x4F`) are declared in `include/expansion_custom_terrain.h` and mirrored in
  `graphics/map/terrains.inc` (`TERRAIN_MAX = 0x50`).
- **Zero vanilla/archival breakage:** `include/constants/terrains.h`,
  `src/data_terrains.c`, `src/data/{terrainstats,movecost}.json`,
  `scripts/localization/game_locales/crosswalk.py`, `asm/arm.s`, and the
  archival `agbcc` lane (`make legacy`) remain completely untouched. All engine
  call sites are guarded with `#ifdef MODERN` and fast-path vanilla IDs
  `0..0x40` directly.
- **Project provider seam:** Default `FE8_PROJECT=default` links
  `src/data/expansion_custom_terrain_data.c` with all 15 slots inactive (`0`
  custom terrains; impassable `-1`, `0` bonuses, `0x01C4` `"--"`). Downstream
  projects supply custom terrain descriptors by overriding
  `src/data/expansion_custom_terrain_data.c` through
  `FE8_PROJECT_CODE_REPLACEMENTS` in `project.mk`.
- **Covered engine surfaces:** movement flood (`SetWorkingMoveCosts`,
  `asm/arm.s::MapFloodCoreStep`, `AiSetMovCostTableWith*`), unit passability
  (`CanUnitCrossTerrain`, `GetUnitMovementCost` callers, `bmtarget.c`,
  `action_semantics.c`, `cp_staff.c`), combat stats (`SetBattleUnitTerrainBonuses`,
  `SetBattleUnitTerrainBonusesAuto`, `AiGetTerrainCombatPositionScoreComponent`),
  turn healing (`GetTerrainHealAmount`, `GetTerrainHealsStatus`), HUD display
  (`GetTerrainName`, `DrawTerrainDisplayWindow`), and battle-animation ground/BG
  fallbacks (`GetBanimTerrainGround`, `GetBanimBackgroundIndex`).

## Deterministic custom-tile quantization CLI (`scripts/assets/custom_tiles.py`)

Author custom 16×16 prop artwork (including pixel-art concepts produced via
Copilot CLI `image_generation`) and declare tile slots, daylight palette bank
(`0..4`), and target terrain symbol in a `fe8.custom-tiles.v1` JSON spec:

```sh
# Quantize and insert custom metatiles into target ObjectType*.png & TileConfiguration*.S
python3 -m scripts.assets.custom_tiles apply \
  --spec examples/restoration-of-grado/assets/tiles/grado_tc10_custom_tiles.json

# Verify committed tileset files match the spec deterministically
python3 -m scripts.assets.custom_tiles check \
  --spec examples/restoration-of-grado/assets/tiles/grado_tc10_custom_tiles.json

# Render zoomed daylight & fog comparison strips across palettes
python3 -m scripts.assets.custom_tiles render-preview \
  --spec examples/restoration-of-grado/assets/tiles/grado_tc10_custom_tiles.json \
  --extra-palette graphics/map/AnotherShrinePalette.pal \
  --output build/grado_custom_tiles_preview.png
```

The tool rejects fog-reserved palette banks (`>= 5`), out-of-range 8×8 tile
slots (`>= max_tiles`), unintended overwrites of active vanilla tiles, and
unknown terrain symbols fail-closed.

## Restoration of Grado reference usage (Lyon's Library)

Restoration of Grado binds two custom terrains in
`examples/restoration-of-grado/data/custom_terrains.json` and
`examples/restoration-of-grado/providers/expansion_custom_terrain_data.c`,
inserting 4 custom metatiles (`1016..1019`, 8×8 tile slots `0x160..0x16F`) into
`graphics/map/grado/{ObjectType10.png,TileConfiguration10.S}` and placing them
in `CH05.mar` (Lyon's Library) and `CH05X.mar` (Lyon's Study):

| Slot | Metatiles | Localized HUD (`en` / `ja` / `zh-Hans`) | Movement costs | Combat bonuses (Common / Fly) |
| --- | --- | --- | --- | --- |
| `TERRAIN_CUSTOM_0` (`0x41`) | `1016` (Bookshelf A), `1017` (Bookshelf B) | `Shelf` / `本棚` / `书架` | `-1` (impassable to all 17 profiles indoors) | `0 / 0 / 0` · `0 / 0 / 0` |
| `TERRAIN_CUSTOM_1` (`0x42`) | `1018` (Study Desk), `1019` (Archive Lectern) | `Desk` / `書机` / `书桌` | `1` (infantry/magic/thief/civilian/flier/DemonKing), `2` (armor/cavalry/animal/heavy/ballista) | `+10 Avo, +1 Def, +2 Res` · `0 / 0 / 0` |

`examples/restoration-of-grado/assets/map_rules.json` declares `custom_terrains`
and shadow-casting rules for `scripts/assets/map_lint.py` (undeclared
`TERRAIN_CUSTOM_*` symbols fail closed during linting), and
`examples/restoration-of-grado/wiki/{data_loader.py,i18n.py,generate_wiki.py,render_maps.py}`
propagate localized names, stats, ASCII glyphs, and pixel-accurate GBA map PNGs.

## Dependencies, conflicts, and compatibility

- **Dependencies:** `none`.
- **Conflicts:** `none`.
- **ROM / RAM / save / archival impact:** Zero IWRAM/EWRAM static shift
  (uses existing 15 spare bytes `0x41..0x4F` inside `gWorkingTerrainMoveCosts`),
  zero save-format or `EXPANSION_SAVE_COMPAT_EPOCH` change, zero vanilla
  `FE8_PROJECT=default` behavior change, and zero archival (`make legacy`)
  impact.
- **Tester-facing procedure:**
  [`TC-MAPS-CUSTOM-TERRAIN-001`](test-cases/asset-authoring.md#tc-maps-custom-terrain-001-insert-custom-map-tiles-and-execute-custom-terrain-semantics).
