# MuzaiPixel CJK missing-glyph fallback cases

These procedures cover the permanent, default-enabled `EXPANSION_MUZAIPIXEL_FALLBACK`
build gate introduced by issue
[#655](https://github.com/laqieer/fireemblem8-expansion/issues/655) and
documented in [`docs/cjk_fonts.md`](../cjk_fonts.md) and
[`docs/config_identity.md`](../config_identity.md).

## TC-FONTS-MUZAIPIXEL-001: Resolve FEHRR-missing CJK glyphs from MuzaiPixel by default and preserve FEBuilderGBA fallback when disabled

- **Feature / originating issue:** `muzaipixel-missing-glyphs` /
  [#655](https://github.com/laqieer/fireemblem8-expansion/issues/655).
- **Supported configuration or artifact:** modern AAPCS `debug` and `release`
  localized CJK source builds (`EXPANSION_ENABLED_LOCALES=en,ja,zh-Hans
  MODERN_ROM_SIZE=32M` and `FE8_PROJECT=restoration-of-grado
  FE8_PROJECT_PROFILE=primary`) with default `EXPANSION_MUZAIPIXEL_FALLBACK=1`
  (`--enable-muzaipixel-fallback`), compared against matching
  `EXPANSION_MUZAIPIXEL_FALLBACK=0` (`--disable-muzaipixel-fallback`) negative
  controls.
- **Prerequisites and clean starting state:** repository root with Python 3,
  host C compiler, modern `arm-none-eabi` toolchain, and `libmGBA` for live
  emulator verification. Tests build into isolated temporary directories under
  `build/` and leave personal saves and stock assets untouched.

### Actions

1. Run
   `python3 -B -m unittest scripts.fonttools.muzaipixel.tests.test_muzaipixel -v`
   to verify offline `MuzaiPixel` pack integrity, `OFL-1.1` provenance pins,
   `.kbitx` RLE/XML decoding and adversarial rejection, host C
   `LocalizedFont_Lookup()` behavior (`1` vs `0` plus weak-symbol downstream
   provider compatibility), and ARM `localized_font_data.o` +
   `measure_selected_fonts()` width overlays.
2. Run
   `python3 -B -m unittest scripts.modernize.tests.test_expansion_config.MuzaiPixelFallbackFlagTests -v`
   to verify `EXPANSION_MUZAIPIXEL_FALLBACK` default (`1`), strict `0`/`1`
   validation, `config_fingerprint` participation, `./configure` persistence,
   and explicit archival-lane rejection.
3. Run `make -f cjk_fonts.mk cjk-fonts-muzaipixel-check` and
   `python3 examples/restoration-of-grado/fonts/build_grado_fonts.py check`.
4. To inspect visually in an emulator, build a CJK localized ROM with default
   `EXPANSION_MUZAIPIXEL_FALLBACK=1` and a comparison ROM with
   `EXPANSION_MUZAIPIXEL_FALLBACK=0` (for example `make
   FE8_PROJECT=restoration-of-grado`), switch the in-game language to `日本語`
   or `简体中文`, and compare strings containing FEHRR-missing glyphs (`駅站へ到達`,
   `交渉の駅站へ進みましょう。`, `その徽章と`, `厳しい飢饉の冬`, `§`, `％`).

### Expected result

- `EXPANSION_MUZAIPIXEL_FALLBACK` resolves to `1` by default, embedding
  compact `graphics/fonts/muzaipixel/cjk/` (`1` glyph / `69 B`) or
  `graphics/fonts/muzaipixel/grado/` (`23` glyphs / `1,587 B`) override tables
  into `.locale_data.font.*.muzaipixel.*`.
- Every FEHRR-missing scalar resolves to its `MuzaiPixel` 16×16 2bpp tile and
  advance width (`9px` `ja.system` / `ja.talk` kanji, `7px` `zh-Hans.system`
  `§`, `6px` `zh-Hans.talk` `§`, `8px` `zh-Hans.talk` `％`) with complete
  4-connected System dark outlines (`rows 2..14`) and Talk 1px right
  drop-shadows (`rows 4..14` JA, `rows 2..12` ZH), while every FEHRR-backed
  scalar resolves byte-for-byte identically to `0`.
- `measure_selected_fonts()` reflects the active `MuzaiPixel` advance widths at
  `1`, keeping build-time `check-width` line-breaking synchronized with the
  compiled ROM.

### Negative control

With `EXPANSION_MUZAIPIXEL_FALLBACK=0` (`./configure
--disable-muzaipixel-fallback`), `config_fingerprint` changes deterministically,
every `gLocalizedFont*Muzai*` symbol and `.muzaipixel.` section is omitted from
`localized_font_data.o`, and both `LocalizedFont_Lookup()` and
`measure_selected_fonts()` return the committed `FEBuilderGBA` Noto Sans
fallback bitmaps and widths byte-for-byte. Adversarial checks reject malformed
or `<!ENTITY`-bearing `.kbitx` inputs, edge-clipping strokes, tampered `.2bpp`
bytes, stray directory files, modified license text, non-binary flag values, and
explicit `make legacy EXPANSION_MUZAIPIXEL_FALLBACK=1` invocations.

### Interactions and save compatibility

Independent of starter gameplay switches, flashcart safety, debug tools,
autoplay, and European/Latin font tables (`src/fontgrp-data.c`,
`graphics/fonts/eu/`). Custom `FE8_PROJECT_FONT_REPLACEMENTS` providers that
define only base `gLocalizedFont*` tables continue linking cleanly at `1`
through weak zero-count defaults. Save layout and `EXPANSION_SAVE_COMPAT_EPOCH`
are unchanged (`2` default, `256` Grado); saves interchange freely between `1`
and `0`.

### Automation

- `python3 -B -m unittest scripts.fonttools.muzaipixel.tests.test_muzaipixel -v`
  — `scripts/fonttools/muzaipixel/tests/test_muzaipixel.py`.
- `python3 -B -m unittest scripts.modernize.tests.test_expansion_config.MuzaiPixelFallbackFlagTests -v`
  — `scripts/modernize/tests/test_expansion_config.py`.
- `make -f cjk_fonts.mk cjk-fonts-muzaipixel-check` —
  `scripts/fonttools/muzaipixel/cli.py`.

No manual-only criterion blocks delivery; side-by-side `libmGBA` screenshots
provide supplementary visual comparison evidence.

### Cleanup and limitations

Temporary build and fixture directories are removed automatically on test
teardown; `make clean_fast` cleans any manual build roots. Regeneration from
raw `.kbitx` uses `python3 -m scripts.fonttools.muzaipixel bootstrap` followed
by `generate`; normal builds and CI checks run completely offline.
