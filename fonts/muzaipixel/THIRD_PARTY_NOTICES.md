# MuzaiPixel third-party notices

## MuzaiPixel (`k8x12` Simplified Chinese & Japanese pixel font)

The compact 2bpp missing-glyph fallback subsets under
`graphics/fonts/muzaipixel/cjk/` and `graphics/fonts/muzaipixel/grado/` are
derived strictly for FEHRR-missing CJK scalars from **MuzaiPixel** when
`EXPANSION_MUZAIPIXEL_FALLBACK=1` (the modern build default; issue `#655`):

- upstream: <https://github.com/DWNfonts/MuzaiPixel>
- upstream base font: `k8x12` by Num Kadoma (<https://littlelimit.net>)
- pinned upstream commit: `59e79de047d344c7675944424e56bb9a1ab5503c`
  (`Lifelong Term Support (2.0.20241013)`)
- pinned bitmap source: `MuzaiPixel.kbitx` (`1,620,798` bytes, SHA-256
  `a0c3e472657c7c987475a70476b3a169cdc427894196bc18598bba3e91bb5b55`)
- license: SIL Open Font License 1.1 (`OFL-1.1`)
- license text: `licenses/MuzaiPixel-OFL-1.1.txt` (SHA-256
  `cc482aac0176398913f63f115e296db6535a75cb467db3972fde3a7b8f5d192a`)
- upstream license copyright notice (verbatim):
  `Copyright (c) 2022-2023, DWNfonts (https://github.com/DWNfonts), with Reserved Font Name MuzaiPixel.`
  `Copyright (c) 2014-2021, Num Kadoma (https://littlelimit.net).`
- embedded `.kbitx` copyright notice (`name id="0"`, verbatim):
  `Copyright (C) 2015-2021 Num Kadoma, 2022-2024 diaowinner, 2024 farter, ChenhaoNeko, ItMarki`

Machine-readable provenance and hash pins are recorded in `font-source.json`,
`graphics/fonts/muzaipixel/cjk/manifest.json`, and
`graphics/fonts/muzaipixel/grado/manifest.json`. Per SIL Open Font License 1.1
condition 3, no Reserved Font Name (`MuzaiPixel`) is used as the primary font
name of any modified or repository-generated GBA 2bpp bitmap subset.
