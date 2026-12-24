# Rule-driven map quality linter and auto-fixer (Issue #617)

`scripts/assets/map_lint.py` provides a reusable, declarative rule-driven CLI
for auditing and auto-repairing Fire Emblem (GBA FE8) `.mar` and `tmx-safe-v1`
`.tmx` chapter maps against tile-transition, directional-shadow, halo-fringe,
multi-tile stamp, and palette-border rules.

It runs entirely on the host from committed repository sources
(`graphics/map/*ObjectType*.png`, `graphics/map/TileConfiguration*.S`,
`graphics/map/MapPalette*.pal`, `graphics/map/layout/*.mar`, and
`src/data/map/data_map_change.s`), requiring zero pre-built `.4bpp` or
`.gbapal` artifacts on a clean checkout.

## CLI modes and usage

```sh
# 1. Check mode (default): report errors/warnings and concrete replacement suggestions
python3 -m scripts.assets.map_lint graphics/map/layout/grado/CH06.mar --mode check
python3 -m scripts.assets.map_lint --grado-all --check

# 2. Dry-run mode: preview deterministic auto-fix edits and residual diagnostics without writing
python3 -m scripts.assets.map_lint path/to/custom.mar --width 19 --height 14 --tileset 6 --dry-run

# 3. Autofix mode: apply enabled rule auto-fixes and write valid .mar or .tmx output
python3 -m scripts.assets.map_lint path/to/custom.mar --width 19 --height 14 --tileset 6 \
  --autofix --output build/repaired_custom.mar

# 4. Structured JSON output and custom rule configuration
python3 -m scripts.assets.map_lint examples/restoration-of-grado/assets/maps/CH02.tmx \
  --tileset 5 --rules my_rules.json --dry-run --json
```

### Modes and exit codes

| Mode | Flag(s) | Writes files? | Behavior and exit status |
| --- | --- | --- | --- |
| `check` | `--mode check` / `--check` (default) | No | Evaluates all enabled rules, prints each violation (`(x, y)`, `metatile`, `terrain`, `rule_id`, `severity`, `message`, `suggested_replacements`), exits `1` if any `error` violation exists (`0` if clean or `warning`-only, unless `--fail-on-warning` is passed). |
| `dry-run` | `--mode dry-run` / `--dry-run` | No | Runs up to 3 deterministic repair passes in memory for rules with `"autofix": true`, prints planned `[FIX]` cell diffs (`old_mt -> new_mt` and terrain preservation) plus any residual findings, exits `1` only if post-fix `error`s remain (or `--fail-on-warning` with residual warnings). |
| `autofix` | `--mode autofix` / `--autofix` | Yes (`--output`, `--output-dir`, or `--in-place`) | Applies the deterministic repair plan, writes valid `.mar` (`u16` `metatile << 5`) or `tmx-safe-v1` `.tmx` (`GID = (metatile << 2) + 1`), re-evaluates all enabled rules, and exits `0` when all `error`s are resolved. |

Invalid CLI arguments or malformed rule JSON files fail closed with exit status `2`.

## Declarative rule configuration (`fe8_map_rules.json`)

The default ruleset lives at
[`../scripts/assets/fe8_map_rules.json`](../scripts/assets/fe8_map_rules.json).
Pass `--rules <path.json>` to customize rule severities, toggle individual
rules or auto-fixes, or supply project-specific whitelists and overrides.

Top-level schema (`"version": 1`):

- `tilesets`: per-`TileConfiguration` (`"1"`, `"2"`, `"3"`, `"4"`, `"5"`, `"6"`,
  `"8"`) source paths, `open_ground_groups` for 4bpp subtile canonicalization,
  optional `solid_ground_subtiles`, and `default_by_terrain` fallback metatiles.
- `rules`: ordered array of rule objects. Every rule supports:
  - `id` (unique non-empty string),
  - `kind` (`allowed_metatiles`, `forbid_terrain`, `directional_shadows`,
    `tc2_grass_halo`, `closed_stamps`, `subtile_edges`, or `tc6_green_sand_cut`),
  - `enabled` (`true` / `false`),
  - `severity` (`"error"` or `"warning"`),
  - `autofix` (`true` / `false`),
  - optional `tilesets` (`[int, ...]`) restricting the rule to specific
    `TileConfiguration` IDs, plus rule-kind parameters:

| Rule `id` (default) | `kind` | Default `severity` | What it checks and how `autofix` repairs it |
| --- | --- | --- | --- |
| `valid-metatile-and-allowed-palette` | `allowed_metatiles` | `error` | Rejects out-of-range / `TERRAIN_NONE` metatiles, `disallowed_by_tileset` (e.g. legacy broken `TC1` `3, 20, 21`, `TC3` `128`, `TC5` grass-tuft road shadows), and metatiles outside `allowed_terrain_whitelist_by_tileset`. Auto-fixes via `replacement_overrides` or neighbor-compatible terrain-preserving candidates. |
| `no-unscripted-damaged-walls` | `forbid_terrain` | `warning` | Flags `TERRAIN_WALL_DAMAGED` cells as a review warning (`"autofix": false` by default because `InitMapObstacles` assigns chapter `mapCrackedWallHeath` to intentional breakable walls). When `autofix` is opted into, replaces them with neighbor-compatible `TERRAIN_WALL_REGULAR` metatiles. |
| `directional-shadow-backing` | `directional_shadows` | `error` | Verifies `west_shadow_mts`, `north_shadow_mts`, and `south_shadow_mts` across `TC2`, `TC3`, and `TC5` have an adjacent wall/fence/door/stairs/pillar shadow caster in that direction; auto-fixes unbacked shadows to clean unshadowed road/floor metatiles of identical terrain. |
| `tc2-bidirectional-grass-halo` | `tc2_grass_halo` | `error` | Computes exact `(N, S, W, E)` grass-emitter adjacency for every `TC2` `TERRAIN_ROAD` tile and repairs missing or orphaned grass-fringe road metatiles via `fringe_by_dirs` (`100%` terrain-preserving). |
| `closed-meadow-clearings` | `closed_stamps` | `error` | Verifies `TC1`/`TC4` light-green clearing metatiles (`70, 71, 79, 102, 103, 111`) belong to complete `2x2` or `3x2` stamps; replaces orphaned fragments with open meadow `99`. |
| `tc6-desert-green-sand-continuity` | `tc6_green_sand_cut` | `error` | Checks rendered 16-pixel / 8-pixel green-to-sand borders across `TC6` plains, sand, desert, palm forest, and `2x2` oasis shorelines; repairs missing L-corners, oasis bottom shorelines, and palm borders. |
| `subtile-edge-compatibility` | `subtile_edges` | `error` | Checks observed vanilla FE8 directional 8x8 4bpp subtile compatibility (and 16-bit meadow flip/palette continuity on `TC1`/`TC4`) across all continuous terrains; suggests and applies terrain-preserving neighbor-compatible replacements. |

## Dependencies, conflicts, and compatibility

- **Dependencies and conflicts:** `none`. Uses Python 3 standard library plus
  `Pillow` (`PIL.Image`) already used by repository asset/wiki tooling.
- **ROM, RAM, save, localization, and archival impact:** `0` bytes across all
  debug, release, and archival profiles (`make legacy`). The tool never
  modifies repository files unless explicitly invoked with `--autofix`.
- **Tester-facing procedure:**
  [`TC-ASSETS-MAP-LINT-001`](test-cases/map-lint.md#tc-assets-map-lint-001-audit-and-auto-repair-map-edge-halo-and-shadow-defects-via-declarative-rules).
