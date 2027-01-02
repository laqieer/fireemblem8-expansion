# Brand-new custom 2D map tileset hardware spec & authoring pipeline (Issue #709)

This guide specifies the exact GBA Fire Emblem: The Sacred Stones (`FE8`) map
tileset hardware contract verified from engine source (`src/bmmap.c`,
`src/bmio.c`, `src/chapterdata.c`, `graphics/map/tile_config.inc`,
`graphics_file_rules.mk`, `src/data/data_8B363C.c`, and
`src/data/map/data_map_anim.s`) and documents the deterministic
`scripts/assets/custom_tileset.py` pipeline and `gChapterDataAssetTable`
extension seam (`include/expansion_custom_tileset.h`) for authoring and
registering brand-new custom tilesets from scratch.

## 1. Vanilla FE8 GBA map tileset hardware specification

Every chapter selects its map tileset through `struct ChapterMap`
(`include/chapterdata.h`), whose eight `u8` fields (`0..255`) index chapter
assets:

| Field | Engine consumer | Hardware / binary format | Constraints |
| --- | --- | --- | --- |
| `obj1Id` | `UnpackChapterMapGraphics` (`src/bmmap.c`) | LZ77-compressed 4bpp `ObjectType*.4bpp.lz` -> `BG_VRAM + 0x8000` (`BG_VRAM + 0x20 * 0x400`) | 256px-wide (`32` tiles/row) `gbagfx` grayscale L-mode (`gray = (15 - idx) * 17`) or 4bpp indexed PNG; up to `1024` 8×8 tiles (`32 KiB` max uncompressed), typically `512`–`1024` tiles (`graphics_file_rules.mk` `-num_tiles`). |
| `obj2Id` | `UnpackChapterMapGraphics` (`src/bmmap.c`) | Optional second LZ77 4bpp tile sheet -> `BG_VRAM + 0xC000` (`BG_VRAM + 0x20 * 0x600`) | `0` when unused; overlays tiles `512..1023` when splitting an `obj1` (`<= 512` tiles) + `obj2` (`<= 512` tiles) pair. |
| `paletteId` | `UnpackChapterMapGraphics` / `UnpackChapterMapPalette` (`src/bmmap.c`) | Uncompressed 320-byte `MapPalette*.gbapal` (`ApplyPalettes(pal, 6, 10)`) from 160-color `JASC-PAL` `.pal` | **Exact 10 banks × 16 RGB555 colors = 160 colors.** `tools/gbagfx` strictly requires **CRLF (`\r\n`)** line endings for `.pal`. Banks `0..4` load into hardware BG palettes `6..10` (daylight); banks `5..9` load into hardware BG palettes `11..15` (fog-of-war). `DisplayBmTile` adds `(gBmMapFog[y][x] ? 6 : 11) << 12` to each metatile TSA entry, so metatile palette nibbles MUST stay in `0..4`. Index `0` of each bank is transparent/backdrop. |
| `tileConfigId` | `UnpackChapterMap` (`src/bmmap.c`) | LZ77-compressed 9,216-byte `TileConfiguration*.bin.lz` -> `sTilesetConfig[0x1000 + 0x200]` | First `8,192` bytes (`0x1000` `u16`): `1024` metatiles × 4 `u16` TSA entries (`TL, TR, BL, BR`), bit layout `[palette:4 (0..4) \| vflip:1 (0x800) \| hflip:1 (0x400) \| tile:10 (0..1023)]`. Last `1,024` bytes (`gTilesetTerrainLookup[1024]`): 1 `u8` terrain ID (`TERRAIN_*`) per metatile. |
| `objAnimId` | `BMapVSync_InitMapAnimations` (`src/bmio.c`) | Null-terminated `struct TileGfxAnim[]` (`src/data/map/data_map_anim.s`, `obj_anim/*.json`) | `0` when static; each frame copies `size` uncompressed 4bpp bytes (`2048` or `4096` B) directly into VRAM starting at BG3 tile `0x100` (`BG_TILE_ADDR(0x140)` relative to charbase `BG_VRAM + 0x8000`) every `duration` frames. Static subtiles must not collide with the animated range when `objAnimId != 0`. |
| `paletteAnimId` | `BMapVSync_InitMapAnimations` / `ResetMapPaletteAnimations` (`src/bmio.c`) | Null-terminated `struct TilePalAnim[]` (`src/data/map/pal_anim/*.json`) | `0` when static; cycles `colorCount` RGB555 colors into `gPaletteBuffer` every `time` frames. |
| `mainLayerId` | `GetChapterMapPointer` (`src/chapterdata.c`) | LZ77-compressed map layout `.bin.lz`: 2-byte `[width, height]` + `W * H` `u16` cells (`metatile << 2`) | Source `.mar` stores `u16` `metatile << 5` alongside a sibling `.json` (`{"width": W, "height": H}`) converted by `scripts/mar_to_map.py`; `tmx-safe-v1` `.tmx` stores `GID = (metatile << 2) + 1` (see [`tmx_map_layouts.md`](tmx_map_layouts.md)). Dimensions must satisfy GBA `>= 15×10` viewport, `BmMapInit` pool `(H + 4) * (W + 6) <= 0x7B8` (`1976` B), and `InitBaseTilesBmMap`'s source read `2 + 2*W*(H + 1) <= 2048` B (`W * (H + 1) <= 1023`) inside `gBmMapBuffer`. |
| `changeLayerId` | `GetChapterMapChangesPointer` (`src/chapterdata.c`) | `struct MapChange[]` (`src/data/map/data_map_change.s`) | `0` when unused; tile override arrays store raw `gBmMapBaseTiles` values (`metatile << 2`, `0` = no-op). |

## 2. Chapter asset registration seam (`slots 236..255`)

Vanilla `gChapterDataAssetTable[]` (`src/data/data_8B363C.c`) occupies indices
`0..235` (`236` entries). Under `#ifdef MODERN`,
`include/expansion_custom_tileset.h` and `src/expansion_custom_tileset.c` route
indices `236..255` (`EXPANSION_CHAPTER_ASSET_CUSTOM_BASE = 236`, 20 slots) to
`gExpansionCustomChapterAssetTable[20]` (`src/data/expansion_custom_tileset_data.c`)
without mutating `src/data/data_8B363C.c`, changing `struct ChapterMap`, or
affecting archival `make legacy` (`agbcc`).

- **Default build (`FE8_PROJECT=default`):** all 20 extension slots are `NULL`;
  slots `0..235` fast-path straight to `gChapterDataAssetTable` identically to
  vanilla.
- **Downstream projects:** override `src/data/expansion_custom_tileset_data.c`
  via `FE8_PROJECT_CODE_REPLACEMENTS` in `project.mk` to bind up to 20 brand-new
  `ObjectType*`, `MapPalette*`, `TileConfiguration*`, `TileAnimations*`, and
  `Map*` symbols (e.g., slots `236..239` for a complete custom tileset + map),
  then reference those IDs from `struct ROMChapterData.map` in the project's
  `providers/chapterdata.c`.

## 3. End-to-end custom tileset authoring pipeline (`scripts/assets/custom_tileset.py`)

Author a declarative `fe8.custom-tileset.v1` JSON specification pairing source
artwork (such as a cohesive 4×4 pixel-art atlas generated with Copilot CLI
`image_generation` and refined per Discussion #620 visual principles: directional
lighting, closed multi-tile stamps, clean borders) with per-metatile terrain
tags and daylight palette banks (`0..4`):

```sh
# 1. Compile ObjectType PNG, 160-color CRLF JASC-PAL, 1024-entry TileConfiguration .S,
#    map_rules.json, Tiled .tsx + atlas preview, and sample .mar/.json/.tmx maps
python3 -m scripts.assets.custom_tileset build \
  --spec graphics/map/custom_tilesets/astral_sanctum/tileset_spec.json

# 2. Verify committed outputs match the declarative spec deterministically
python3 -m scripts.assets.custom_tileset check \
  --spec graphics/map/custom_tilesets/astral_sanctum/tileset_spec.json

# 3. Lint custom-tileset .mar and tmx-safe-v1 .tmx maps via scripts/assets/map_lint.py
python3 -m scripts.assets.map_lint \
  graphics/map/custom_tilesets/astral_sanctum/sample_sanctum.tmx \
  --tileset 100 \
  --rules graphics/map/custom_tilesets/astral_sanctum/astral_sanctum_rules.json \
  --check --fail-on-warning

# 4. Render Wiki-compatible daylight and fog-of-war GBA map previews
python3 -m scripts.assets.custom_tileset render-map \
  --spec graphics/map/custom_tilesets/astral_sanctum/tileset_spec.json \
  --map graphics/map/custom_tilesets/astral_sanctum/sample_sanctum.tmx \
  --scale 3 --output build/sanctum_day.png
python3 -m scripts.assets.custom_tileset render-map \
  --spec graphics/map/custom_tilesets/astral_sanctum/tileset_spec.json \
  --map graphics/map/custom_tilesets/astral_sanctum/sample_sanctum.tmx \
  --fog --scale 3 --output build/sanctum_fog.png
```

### Tiled & FEMapCreator interoperability

- `astral_sanctum.tsx` and `astral_sanctum_atlas_preview.png` let map authors
  inspect metatile IDs, `tmx-safe-v1` GIDs (`(metatile << 2) + 1`), and terrain
  tags directly in Tiled while keeping the built `.tmx` strictly compliant with
  [`tmx-safe-v1`](tmx_map_layouts.md). When painting a new map in Tiled against
  the generated `.tsx` palette (which writes compact local GIDs `firstgid +
  tile.id`), run `python3 -m scripts.assets.custom_tileset import-tmx --tsx
  <tileset.tsx> --input <authored.tmx> --tmx-out <safe.tmx> --mar-out
  <out.mar>` to remap local tile IDs via `fe8_metatile_id` into canonical
  `tmx-safe-v1` and `.mar` + `.json`.
- `sample_sanctum.mar` + `sample_sanctum.json` are directly consumable by
  `scripts/mar_to_map.py`, `Makefile` `.bin.lz` rules, and FEMapCreator.

## 4. Reference prototype: Astral Sanctum (`graphics/map/custom_tilesets/astral_sanctum/`)

`graphics/map/custom_tilesets/astral_sanctum/` demonstrates a complete 16-metatile,
4-daylight-bank + 5-fog-bank custom sanctuary tileset (`ObjectTypeAstralSanctum.png`,
`MapPaletteAstralSanctum.pal`, `TileConfigurationAstralSanctum.S`,
`astral_sanctum_rules.json`, `astral_sanctum.tsx`, and 15×12
`sample_sanctum.{mar,json,tmx}`). It is validated end-to-end through real
`tools/gbagfx/gbagfx`, `arm-none-eabi-gcc`, `scripts/mar_to_map.py`,
`scripts/assets/map_lint.py`, and headless `libmGBA` PPU rendering across both
daylight and fog-of-war views (`tools/gba-playtest/tests/test_custom_tileset_native.py`).

## 5. Dependencies, conflicts, and compatibility

- **Dependencies:** `none`.
- **Conflicts:** `none`.
- **ROM / RAM / save / archival impact:** Zero EWRAM/IWRAM static-layout shift,
  zero save-format or `EXPANSION_SAVE_COMPAT_EPOCH` change, zero vanilla
  `FE8_PROJECT=default` chapter modification (slots `236..255` default to `NULL`),
  and zero archival (`make legacy`) impact.
- **Tester-facing procedure:**
  [`TC-MAPS-CUSTOM-TILESET-001`](test-cases/asset-authoring.md#tc-maps-custom-tileset-001-author-validate-and-render-a-brand-new-custom-map-tileset).
