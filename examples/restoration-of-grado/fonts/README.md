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
  2. `FEBuilderGBA.CLI --build-font-library` schema-v1 batch output using pinned
     upstream Noto CJK OFL-1.1 fonts strictly for scalars absent from FEHRR
     (**15 / 7,244 glyphs, 0.21%**: 1 `ja.system`, 12 `ja.talk`, 0
     `zh-Hans.system`, 2 `zh-Hans.talk`).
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
| `ja.system` | 1,252 | 1,251 (99.9%) | 1 | 86,388 B |
| `ja.talk` | 1,883 | 1,871 (99.4%) | 12 | 129,928 B |
| `zh-Hans.system` | 1,536 | 1,536 (100.0%) | 0 | 105,984 B |
| `zh-Hans.talk` | 2,573 | 2,571 (99.9%) | 2 | 177,540 B |
| **Primary trilingual (`en,ja,zh-Hans`)** | **7,244** | **7,229 (99.79%)** | **15 (0.21%)** | **499,840 B (0.48 MiB / 32 MiB)** |
| `ja-backup` bilingual (`en,ja`) | 3,135 | 3,122 | 13 | 216,316 B (0.21 MiB) |
| `zh-Hans-backup` bilingual (`en,zh-Hans`) | 4,109 | 4,107 | 2 | 283,524 B (0.27 MiB) |
| `en-backup` (`en` only) | 0 CJK | — | — | 0 B CJK (Latin only) |

## Reproducible Commands

```bash
# Offline integrity, FEHRR lock, FEBuilder gate, and ROM-budget verification
python3 examples/restoration-of-grado/fonts/build_grado_fonts.py check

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
