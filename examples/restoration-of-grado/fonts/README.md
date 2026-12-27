# Restoration of Grado Project CJK Fonts (`#326`)

Project-scoped full-corpus Japanese (`ja`) and Simplified Chinese (`zh-Hans`)
CJK font assets for **Restoration of Grado** (`FE8_PROJECT=restoration-of-grado`).

## Contract and Boundaries

- **Latin unchanged:** English and European Latin rendering continues to use the
  framework's untouched `src/fontgrp-data.c` glyph path.
- **FEHRR-first priority with FEBuilderGBA fallback only:** Every non-ASCII
  Unicode scalar across all 594 campaign/support/ending manuscripts (dialogue,
  narration, system notices, chapter titles, and choice labels), 43 early short
  UI strings, player-facing terminology tables, and the framework baseline
  corpus is resolved using the framework's 4-tier `FEHRR_PRIORITY_POLICY`:
  1. `laqieer/FEHRR` (**7,229 / 7,244 glyphs, 99.79%**): **6,891** same-game
     FE8 glyphs plus **338** FEHRR supplemental-tier glyphs (`179 gba-tier1`,
     `67 common-japanese`, `45 punctuation`, `29 gba-tier2`, `11 missing-glyph`,
     `7 fe8j`).
  2. For the **23 / 7,829** scalars absent from FEHRR (`8 ja.system`,
     `12 ja.talk`, `1 zh-Hans.system`, `2 zh-Hans.talk`), default builds
     (`EXPANSION_MUZAIPIXEL_FALLBACK=1`, issue `#655`) resolve sparse 2bpp
     override tables from [`DWNfonts/MuzaiPixel`](https://github.com/DWNfonts/MuzaiPixel)
     (`OFL-1.1`, `graphics/fonts/muzaipixel/grado/`, `1,587 B` total), while
     `EXPANSION_MUZAIPIXEL_FALLBACK=0` (`--disable-muzaipixel-fallback`) falls
     back to `FEBuilderGBA.CLI --build-font-library` schema-v1 batch output
     using pinned upstream Noto CJK OFL-1.1 fonts.
- **Source & license honesty:** Reusing FEHRR-first plus FEBuilderGBA fallback
  follows `#326` / `DEC-028`. This does **not** claim all upstream glyph sources
  are open-licensed or grant additional redistribution rights beyond upstream
  terms.
- **Existing framework seam:** Selected Grado builds swap only the CJK font
  provider object via `FE8_PROJECT_FONT_REPLACEMENTS`
  (`src/data/localized_font_data.c` →
  `examples/restoration-of-grado/providers/localized_font_data.c`, which embeds
  `graphics/fonts/grado/*`). Unselected framework builds keep
  `graphics/fonts/cjk/*` byte-unchanged.

## Measured Coverage and ROM Budget

| Asset Slot | Total Glyphs | FEHRR | FEBuilderGBA Fallback | Aligned Bytes |
|---|---:|---:|---:|---:|
| `ja.system` | 1,497 | 1,489 (99.5%) | 8 | 103,296 B |
| `ja.talk` | 1,889 | 1,877 (99.4%) | 12 | 130,344 B |
| `zh-Hans.system` | 1,857 | 1,856 (99.9%) | 1 | 128,136 B |
| `zh-Hans.talk` | 2,585 | 2,583 (99.9%) | 2 | 178,368 B |
| **Primary trilingual (`en,ja,zh-Hans`)** | **7,828** | **7,805 (99.71%)** | **23 (0.29%)** | **540,144 B (0.52 MiB / 32 MiB)** |
| `ja-backup` bilingual (`en,ja`) | 3,386 | 3,366 | 20 | 233,640 B (0.22 MiB) |
| `zh-Hans-backup` bilingual (`en,zh-Hans`) | 4,442 | 4,439 | 3 | 306,504 B (0.29 MiB) |
| `en-backup` (`en` only) | 0 CJK | — | — | 0 B CJK (Latin only) |

## Reproducible Commands

```bash
# Offline integrity, FEHRR lock, FEBuilder gate, and ROM-budget verification
python3 examples/restoration-of-grado/fonts/build_grado_fonts.py check

# Refresh FEHRR-backed glyphs from a clean pinned FEHRR checkout while keeping
# verified FEBuilderGBA fallback glyphs intact
python3 examples/restoration-of-grado/fonts/build_grado_fonts.py refresh-fehrr \
  --fehrr-root <path-to-FEHRR>

# Unit + native ARM selected-vs-default font object verification
python3 -m unittest scripts.fonttools.cjk.tests.test_grado_fonts -v
```

Full regeneration requires clean local Git checkouts of
`laqieer/Restoration_of_Grado-Design`, `laqieer/FEHRR`, and a built
`laqieer/FEBuilderGBA` (`FEBuilderGBA.CLI.dll` with .NET SDK):

```bash
DOTNET_SYSTEM_GLOBALIZATION_INVARIANT=1 \
python3 examples/restoration-of-grado/fonts/build_grado_fonts.py generate \
  --design-root <path-to-Restoration_of_Grado-Design> \
  --fehrr-root <path-to-FEHRR> \
  --dotnet <path-to-dotnet> \
  --febuilder-dll <path-to-FEBuilderGBA.CLI.dll> \
  --febuilder-repo <path-to-FEBuilderGBA>
```

## Dependencies and Conflicts

- **Dependencies:** Existing framework CJK font lookup/metrics infrastructure
  (`src/fontgrp.c`, `src/data/localized_font_data.c`, `scripts/fonttools/cjk/`)
  and `FE8_PROJECT_FONT_REPLACEMENTS` (`modern.mk`).
- **Conflicts:** None with default framework builds or archival `fireemblem8.gba`
  builds (`FE8_PROJECT` is opt-in and rejected on archival lanes).

## Tester-Facing Case

### `TC-GRADO-CJK-FONTS-001`

**Verify Restoration of Grado full-corpus FEHRR-first + FEBuilderGBA fallback CJK fonts and opt-in provider isolation**

- **Linked issue:** `#326` (umbrella `#311`)
- **Supported configuration / profile:** `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary` (plus `ja-backup` and `zh-Hans-backup` bilingual backup subsets; `en-backup` uses Latin only)
- **Prerequisites and clean state:** Clean repository checkout with Python 3 and `arm-none-eabi-gcc` (for the native ARM selected-vs-default object check). Native tests build into isolated temporary `MODERN_BUILD_ROOT` directories and leave shared `build/` untouched.
- **Exact steps:**
  1. Run `python3 examples/restoration-of-grado/fonts/build_grado_fonts.py check`.
  2. Run `python3 -m unittest scripts.fonttools.cjk.tests.test_grado_fonts -v`.
  3. Inspect `graphics/fonts/grado/manifest.json` and `examples/restoration-of-grado/fonts/febuilder-gates.json` to confirm all four `FEBuilderGBA.CLI` schema-v1 gates (`dry-run`, `generate`, `validate`, `roundtrip`) exited with empty `outcomes`, identical 64-hex `payload_tree_sha256`/`full_tree_sha256`, and total aligned font payload `499,840` bytes (well under 32 MiB).
- **Observable expected result:**
  - All 4 Grado CJK font slots (`ja.system`, `ja.talk`, `zh-Hans.system`, `zh-Hans.talk`) pass sorted unique codepoints, 1..16 px advance widths, non-blank 64-byte 2bpp bitmaps, FEHRR lock SHA-256 verification, fallback-corpus partition equality, and framework-baseline superset checks.
  - Native ARM compilation of `examples/restoration-of-grado/providers/localized_font_data.c` embeds the exact Grado glyph counts (`1252/1883/1536/2573`), widths, bitmaps, and `.locale_data.font.*` sections, strictly greater than default `src/data/localized_font_data.c` (`1177/1731/1460/2382`), while leaving `src/fontgrp-data.c` unchanged and honoring `en,ja`, `en,zh-Hans`, `en`, and `en,fr` locale masks.
- **Negative controls:**
  - Default unselected framework build (`FE8_PROJECT` unset) compiles `src/data/localized_font_data.c` pointing at `graphics/fonts/cjk/*`, completely unaffected by Grado font assets.
  - Mutating any Grado `.2bpp` byte (both outer SHA-256 and FEHRR-lock mismatch), `.widths.u8` byte (outer SHA-256, `1..16` range, and FEHRR-lock width), Grado corpus scalar, `fallback-corpora/*.txt`, `febuilder-gates.json` gate outcome, or framework baseline superset causes `check_grado_fonts()` to fail loudly.
- **Dependencies, conflicts, and save expectations:** No save-format changes; no new runtime flags; no impact on default framework or archival builds.
- **Automation mapping:** Automated end-to-end by `scripts/fonttools/cjk/tests/test_grado_fonts.py` (`GradoCjkFontTests` + `GradoCjkFontNativeTests`).
- **Known limitations:** Offline `check` validates committed binaries and locked provenance; regenerating bitmaps from scratch requires clean local Git checkouts of `laqieer/FEHRR`, `laqieer/Restoration_of_Grado-Design`, and `FEBuilderGBA.CLI`.

### `TC-GRADO-FONT-PALETTE-001`

**Verify GBA 2bpp foreground/outline palette invariants across cross-style CJK font borrowing (`#563`)**

- **Linked issue:** `#563` (umbrella `#311`)
- **Supported configuration / profile:** `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary` (plus `ja-backup` and `zh-Hans-backup` bilingual subsets, and default framework `graphics/fonts/cjk/*`)
- **Prerequisites and clean state:** Clean repository checkout with Python 3. Unit tests operate in isolated temporary directories and leave tracked assets unchanged.
- **Exact steps:**
  1. Run `python3 examples/restoration-of-grado/fonts/build_grado_fonts.py check`.
  2. Run `python3 -m unittest scripts.fonttools.cjk.tests.test_grado_fonts.GradoCjkFontTests.test_cross_style_palette_remapping_and_committed_pack_invariants -v`.
  3. Inspect `zh-Hans.system` (`葬`, `旗`, `歼`, `厅`, `裁`, `佩`, `回`) and `ja.system` (`×`, `乏`, `塩`, `医`, `葬`) plus `ja.talk` (`・`, `停`) and `zh-Hans.talk` (`＋`) to confirm every System glyph encodes foreground strokes in 2bpp index `2` surrounded by 4-connected dark outline index `3`, and every Talk glyph encodes foreground strokes in 2bpp index `3` with light drop-shadow index `2`.
  4. Build `make FE8_PROJECT=restoration-of-grado` and capture live `libmGBA` screenshots in `zh-Hans` locale confirming reported System UI glyphs (`葬`, `旗`, `歼`, `厅`, `裁`, `佩`) render cleanly in white-with-dark-outline on dark UI banners/menus/boxes.
- **Observable expected result:**
  - `remap_cross_style_indices()` converts `text` (`talk`) glyphs borrowed into `system` (`item`) from `(3=stroke, 2=right-shadow)` to `(2=foreground stroke, 3=4-connected dark outline)` with clean horizontal outline margin and System baseline alignment, and converts `item` (`system`) glyphs borrowed into `talk` (`text`) from `(2=foreground, 1=anti-alias, 3=outline)` to `(3=dark foreground, 2=right drop-shadow/anti-alias)`.
  - `_read_fehrr_png_indices()` maps 2-total-color RGB (`color_type=2`) FEHRR PNGs to the style's foreground index (`3` for Talk, `2` for System) and multi-color RGB FEHRR PNGs using standard FEHRR luminance order (`darkest -> 3`, `brightest -> 2`, `midtone -> 1`) instead of dropping strokes into index `1`.
  - `_collect_fehrr_sources()` produces remapped cross-style tiles and accurate `source_style` metadata for `fehrr_supplemental` rows.
  - All committed Restoration of Grado (`graphics/fonts/grado/*`) and default framework (`graphics/fonts/cjk/*`) System and Talk font packs pass with **0** inverted Talk-in-System or System-in-Talk glyphs.
  - Live `libmGBA` `zh-Hans` screenshots of the built Grado primary ROM display crisp white (`RGB(255,255,255)`) foreground strokes with dark (`RGB(57,49,41)`) outlines on dark UI banners/boxes for reported System glyphs (`葬`, `旗`, `歼`, `厅`, `裁`, `佩`).
- **Negative controls:**
  - Feeding raw un-remapped Talk tiles (including right-edge col-14 stroke / col-15 shadow tiles) into `is_inverted_talk_in_system_tile()` or injecting one into a Grado `system` pack with updated outer manifest and FEHRR lock hashes causes `check_grado_fonts()` to fail loudly.
  - Feeding raw System outlined tiles (including committed `人` and `入`) or a zero-value-3 RGB tile into `is_inverted_system_in_talk_tile()` or a Grado `talk` pack causes `check_grado_fonts()` to fail loudly.
- **Dependencies, conflicts, and save expectations:** Reuses `scripts/fonttools/cjk/package.py` and `examples/restoration-of-grado/fonts/build_grado_fonts.py`; preserves all glyph widths, codepoints, line-wrapping contracts, save formats, and Latin rendering unchanged.
- **Automation mapping:** Automated structurally by `scripts/fonttools/cjk/tests/test_grado_fonts.py` (`test_cross_style_palette_remapping_and_committed_pack_invariants`) and `build_grado_fonts.py check`, plus required live `libmGBA` dark-UI screenshot verification against the built `FE8_PROJECT=restoration-of-grado` (`zh-Hans`) ROM.
- **Known limitations:** Live `libmGBA` dark-UI screenshot verification requires building the modern `FE8_PROJECT=restoration-of-grado` ROM with `libmGBA` available; subjective display legibility on physical GBA/flashcart hardware remains a separate hardware check.

### `TC-GRADO-CJK-DASH-001`

**Verify CJK horizontal midline dash (`U+2014`/`U+2015`/`U+2500`) vertical alignment normalization and offline gate (`#602`)**

- **Linked issue:** `#602` (umbrella `#326`)
- **Supported configuration / profile:** `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary` (plus `ja-backup` and `zh-Hans-backup` bilingual subsets, and default framework `graphics/fonts/cjk/*`)
- **Prerequisites and clean state:** Clean repository checkout with Python 3. Unit tests operate in isolated temporary directories and leave tracked assets unchanged.
- **Exact steps:**
  1. Run `python3 examples/restoration-of-grado/fonts/build_grado_fonts.py check`.
  2. Run `python3 -m unittest scripts.fonttools.cjk.tests.test_grado_fonts.GradoCjkFontTests.test_cjk_midline_dash_normalization_and_committed_alignment_invariants scripts.fonttools.cjk.tests.test_cjk_fonts.CjkFontTests.test_compact_asset_check_rejects_misaligned_cjk_midline_dash -v`.
  3. Inspect committed Grado `ja.talk` and `ja.system` `U+2015` (`―`) tiles to confirm `ja.talk` (`w=6`) occupies rows `y=7..8` (1px dark charcoal ink `3` at `y=7` + 1px soft Talk shadow `2` at `y=8`) and `ja.system` (`w=7`) occupies rows `y=8..10` (white interior `2` at `y=9` surrounded by dark outline `3` at `y=8,10`), with zero pixels in `y=0..4`.
  4. Build `make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary` and run headless `libmGBA` in Japanese (`ja`) locale to reach `SCN-CH00-OPEN-01` (`誰が許した――`) and verify the rendered `――` bar aligns cleanly at character midline.
- **Observable expected result:**
  - `is_misaligned_cjk_dash_tile()` flags non-empty `U+2014`, `U+2015`, and `U+2500` tiles whose vertical center `(min_y + max_y) / 2` falls outside `[6.0, 10.5]`, while returning `False` for centered dashes and non-dash scalars.
  - `normalize_cjk_midline_dash()` deterministically shifts misaligned FEHRR midline dashes to `y=7..8` (`talk`, softening identical 2-row solid-`3` strokes to `3` on `y=7` + `2` shadow on `y=8` to match FE8J Talk stroke weight) and `y=8..10` (`system`, matching `U+30FC`/`U+FF0D`) while keeping advance widths unchanged (`w=6` talk, `w=7` system).
  - All committed Restoration of Grado (`graphics/fonts/grado/*`) and default framework (`graphics/fonts/cjk/*`) packs pass with **0** misaligned horizontal dashes; only `ja.{talk,system} U+2015` tiles change when regenerated via `refresh-fehrr`.
  - Live `libmGBA` Japanese playback renders `誰が許した――`, `グラドの名において――`, and `終戦から半年後――。` with `――` cleanly centered at glyph rows `7..8` and zero top-edge pixels.
- **Negative controls:**
  - Feeding pre-fix top-pinned `U+2015` (`y=1..2` talk or `y=2..4` system) or bottom-pinned `U+2014` tiles into `is_misaligned_cjk_dash_tile()` returns `True`.
  - Injecting top-pinned `U+2015` into Grado `ja.{talk,system}` or top-pinned `U+2014` into framework `zh-Hans.{talk,system}` with refreshed manifest and FEHRR lock SHA-256 digests causes `check_grado_fonts()` and `check_compact_assets()` to fail loudly.
- **Dependencies, conflicts, and save expectations:** Reuses `scripts/fonttools/cjk/package.py` and `examples/restoration-of-grado/fonts/build_grado_fonts.py`; preserves all glyph widths, codepoints, line-wrapping contracts, save formats, and Latin rendering unchanged.
- **Automation mapping:** Automated structurally by `scripts/fonttools/cjk/tests/test_grado_fonts.py` (`test_cjk_midline_dash_normalization_and_committed_alignment_invariants`), `scripts/fonttools/cjk/tests/test_cjk_fonts.py` (`test_compact_asset_check_rejects_misaligned_cjk_midline_dash`), and `build_grado_fonts.py check`, plus live `libmGBA` Japanese dialogue verification on `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary`.
- **Known limitations:** Live `libmGBA` Japanese dialogue screenshot verification requires building the modern `FE8_PROJECT=restoration-of-grado` ROM with `libmGBA` available; subjective display legibility on physical GBA hardware remains a separate hardware check.
