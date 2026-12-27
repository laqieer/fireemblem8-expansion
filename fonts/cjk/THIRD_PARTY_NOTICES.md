# CJK font third-party notices

## Noto Sans JP and Noto Sans SC

The vendored files `upstream/NotoSansJP-Regular.otf` and
`upstream/NotoSansSC-Regular.otf` are Noto CJK font software:

- upstream: <https://github.com/googlefonts/noto-cjk>
- pinned upstream commit: `f8d157532fbfaeda587e826d4cd5b21a49186f7c`
- license: SIL Open Font License 1.1 (`OFL-1.1`)
- license text: `licenses/Noto-CJK-OFL-1.1.txt`
- embedded copyright notice (verbatim in both fonts):
  © 2014-2021 Adobe (http://www.adobe.com/).
- contextual upstream project: <https://github.com/adobe-fonts/source-han-sans>

The exact font, license, family, version, byte-length, source URL, and SHA-256
pins are machine-readable in `font-sources.json` and
`febuilder-manifest.json`. These are unmodified upstream font binaries; no
reserved font name is claimed for repository-generated bitmap subsets.

## MuzaiPixel missing-glyph fallback subsets (`EXPANSION_MUZAIPIXEL_FALLBACK`)

When `EXPANSION_MUZAIPIXEL_FALLBACK=1` (modern default; issue `#655`), CJK
scalars absent from `FEHRR` resolve to compact 2bpp pixel subsets derived from
`DWNfonts/MuzaiPixel` (`OFL-1.1`) instead of the `FEBuilderGBA` Noto Sans
subsets above (`EXPANSION_MUZAIPIXEL_FALLBACK=0`). Full copyright notices,
pinned upstream commit/SHA-256 metadata, and the verbatim `OFL-1.1` license
text live in [`../muzaipixel/THIRD_PARTY_NOTICES.md`](../muzaipixel/THIRD_PARTY_NOTICES.md),
`../muzaipixel/font-source.json`, and
`../muzaipixel/licenses/MuzaiPixel-OFL-1.1.txt`.
