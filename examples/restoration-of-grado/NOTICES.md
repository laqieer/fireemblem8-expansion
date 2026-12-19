# Restoration of Grado — Third-Party Notices & Provenance (`#340`)

This notice file accompanies **Restoration of Grado** (`FE8_PROJECT=restoration-of-grado`,
`primary` single trilingual 32 MiB release-candidate package) and states the
exact distribution, font, asset, toolchain, and qualification provenance
boundaries for this package.

## 1. Patch-Only Distribution & No-Raw-ROM Boundary (`TEST-COPYRIGHT-PACKAGING`)

- This release-candidate package distributes **only** a deterministic binary
  patch (`.bps`), canonical metadata (`manifest.json`), player/builder
  instructions (`README.md`), these notices (`NOTICES.md`), and checksums
  (`SHA256SUMS.txt`).
- **No commercial ROM image (`.gba`), GBA BIOS, SRAM save (`.sav`/`.srm`),
  savestate, extracted commercial ROM dump, private download URL, or
  credential is included in this package or committed to Git.**
- To reconstruct a playable ROM locally from the `.bps` patch, players must
  independently supply a legally obtained clean **Fire Emblem: The Sacred
  Stones (USA), revision 0** (`FE8U`) base image matching the immutable
  contract validated by `scripts/modernize/patch_release.py`:
  - Size: `16,777,216` bytes (`16 MiB`)
  - SHA-256: `638cda9d9b72657220fbf7e7a500cd3b64d9686c36e8a56fca69d26d13886f2f`
  - SHA-1: `c25b145e37456171ada4b0d440bf88a19f4d509f`
  - GBA Header: title `FIREEMBLEM2E`, game code `BE8E`, maker `01`, fixed byte
    `0x96`, revision `0`, header checksum `0x9D`.
- Alternatively, users can compile the byte-identical 32 MiB `primary` ROM
  directly from source using the modern `arm-none-eabi` GCC framework
  documented in `README.md`.

## 2. Engine, Decompilation & Build Toolchain Attribution

- Built on the **`fireemblem8-expansion`** modern `arm-none-eabi` GCC/AAPCS
  release framework (`laqieer/fireemblem8-expansion`), derived from the
  **`FireEmblemUniverse/fireemblem8u`** GBA decompilation base.
- Binary patching uses the repository's audited stdlib-only BPS producer and
  verifier (`scripts/modernize/bps_patch.py`, identity
  `stdlib-bps-source-target-read-v1`) and base/metadata contract validator
  (`scripts/modernize/patch_release.py`).
- Build and verification helpers (`gbagfx`, `mid2agb`, `aif2pcm`, `preproc`,
  `scaninc`, `mgfembp`, and headless `libmGBA` testing) remain governed by
  their respective upstream notices and licenses.

## 3. CJK Font Chain Provenance (`#326` / `DEC-028`)

- English and European Latin text rendering uses the untouched framework
  `src/fontgrp-data.c` glyph path.
- Full-corpus Japanese (`ja`) and Simplified Chinese (`zh-Hans`) System and
  Talk glyph atlases (`graphics/fonts/grado/`, `7,828` aligned glyphs /
  `540,144` bytes in `primary`) are assembled under the repository's strict
  FEHRR-first priority policy (`#326` / `DEC-028`):
  1. **Primary source — `laqieer/FEHRR` (`7,805 / 7,828` aligned slots,
     `99.71%`):** same-game FE8 glyphs plus FEHRR supplemental tiers.
  2. **Fallback supplement — `laqieer/FEBuilderGBA`
     (`FEBuilderGBA.CLI --build-font-library`, `23 / 7,828` aligned slots,
     `0.29%`):** `8` `ja.system`, `12` `ja.talk`, `1` `zh-Hans.system`, and
     `2` `zh-Hans.talk` glyphs rasterized strictly for scalars absent from
     FEHRR using pinned upstream **Noto CJK** fonts (distributed upstream
     under the **SIL Open Font License 1.1**).
- **Honest licensing disclaimer:** This notice explicitly does **not** claim
  full open-source licensing over the entire font or derived game-asset chain,
  does **not** grant redistribution rights beyond each upstream source's own
  terms, and does **not** fabricate independent human legal or rights-clearance
  sign-off.

## 4. Portraits, Map Layouts & Trilingual Script Provenance (`#325`, `#534`)

- **Original character portraits (`graphics/portraits/grado/`, 27 packages):**
  Newly created **AI-assisted and pixel-polished** 16-color GBA RGB555
  production artwork authorized under repository-owner decision
  [issue #534](https://github.com/laqieer/fireemblem8-expansion/issues/534)
  (explicitly not historical original artwork). The four returning FE8
  characters (`Amelia`, `Duessel`, `Natasha`, `Knoll`) use
  `existing-components` aliases referencing shipped FE8 portrait symbols.
- **Chapter map layouts (22 chapters):** Authored in
  `graphics/map/layout/grado/` (MAR/JSON) and
  `examples/restoration-of-grado/assets/maps/CH02.tmx` using native FE8
  tileset/configuration slots without importing external tileset images.
- **Trilingual narrative & UI corpus (`en`, `ja`, `zh-Hans`):** `1,003`
  authored segments (`3,009` localized strings; `4,417` total `gMsgTable`
  entries in `primary`) authored for Restoration of Grado
  (`laqieer/Restoration_of_Grado-Design`) and verified via
  **`#534`-authorized autonomous AI linguistic acceptance** (`TEST-I18N-LQA`,
  `S1 = 0, S2 = 0`). This AI linguistic acceptance is **explicitly distinct
  from human native-speaker review** — no human native-speaker LQA is claimed.

## 5. Automated RC Verification vs. Open Beta Manual-Testing Boundary

- Automated Milestone M12 qualification verifies byte-for-byte reproducible
  source builds, ELF-to-ROM `PT_LOAD` binding, BPS patch creation/application
  roundtrips, strict package allowlist and copyright/secret guards,
  `TEST-ROM-SPACE`, `TEST-SAVE-COMPAT` (schema v1, epoch `256`), and live
  ARM7TDMI `libmGBA` gameplay/endgame/SRAM regressions on the roundtripped
  patched ROM.
- **Unresolved Beta manual criteria are preserved honestly and not bypassed:**
  physical GBA hardware / flashcart boot & SRAM battery persistence and
  subjective human visual, portrait, audio/BGM mixing, pacing, and UX judgment
  remain open manual criteria tracked under `.github/manual-testing-handoff.json`
  (`waiting-for-manual-testing`) unless explicitly recorded by `@laqieer`.
