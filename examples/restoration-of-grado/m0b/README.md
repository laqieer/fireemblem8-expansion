# Restoration of Grado — M0B Qualification (`#328`)

End-to-end M0B engine, content, four-profile, CJK glyph, resource-budget, and
save-compatibility qualification for **Restoration of Grado** (`#328`, umbrella
`#311`, authorized under `#534`).

## M0B Stop/Go Decision

- **Decision:** **`go_decision = conditional-primary`** (`deterministic_checks_passed = true`, `contingency_required = false`).
- Normal single trilingual 32 MiB release patch (`primary`: `en,ja,zh-Hans`,
  default `en`, `EXPANSION_ROM_TITLE=GRADO RESTOR`,
  `EXPANSION_SAVE_COMPAT_EPOCH=256`, with wired Grado release text providers
  supplying all **3,535** message slots = 3,414 stock + 121 CH00/CH02 Grado
  narrative segments) compiles, passes `#374` compiled-reference admission,
  `#375` renderer width/glyph qualification, and leakage checks, links with
  **13.78 MiB** free ROM headroom (>2.2× the explicit 6 MiB M1–M8 reserve),
  passes headless libmGBA boot + trilingual selector (`en`/`ja`/`zh-Hans`) +
  CJK soft-reset SRAM persistence, and preserves 100% non-locale
  gameplay/state/unit/world-map/flag/compiled-epoch parity with all three §2.3
  backup profiles (`en-backup`, `ja-backup`, `zh-Hans-backup`).
- All three backup profiles also build, link, pass headless libmGBA boot, and
  satisfy `TEST-I18N-BUILD-PARITY` as qualified fallbacks without being needed.
- **Pending manual criterion (`conditional-primary`):** physical GBA /
  flashcart hardware boot and visual legibility verification remains unexecuted
  on the headless Linux host and is tracked explicitly as a release-candidate
  check in M12/M13 (`#340`/`#341`).

## Unified Four-Profile Contract (`examples/restoration-of-grado/project.mk`)

All four release profiles combine `#325` visual assets/providers, `#326`
full-corpus FEHRR-first + FEBuilderGBA fallback CJK fonts (`en-backup` inherits
the untouched Latin font path with zero CJK tables), `#327` 243-symbol campaign
state/save/guide/choice providers, and `#316` wired release text providers
(`examples/restoration-of-grado/text/release_*`, 3,535 slots via `FE8_PROJECT_TEXT_BUILD_FILE`,
`FE8_PROJECT_ENGLISH_DEFINITIONS`, and `FE8_PROJECT_AUTHORED_LOCALES`;
`reference` is preserved for existing `#327` tests):

| Profile | Locales | Default | Lower Floating (`<= 0x08C00000`) Free | Native EN (`textprocess.py`) | Lower Free After EN | Upper 32 MiB Bank (`0x09000000+`) Free | Upper Localized Catalogs | Upper Free After Catalogs | EWRAM Used / 256 KiB | IWRAM Stack Headroom (`__sp_usr=0x03007E00`) | `gMsgTable` Slots | Compiled Epoch | Config Fingerprint |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `primary` | `en,ja,zh-Hans` | `en` | 490,900 B (`0x08B8826C`) | 314,711 B | 176,189 B (172.1 KiB) | 14,445,292 B (13.78 MiB) | 2,205,723 B | 12,239,569 B (11.67 MiB) | 260,712 B (1,432 B free) | 4,368 B | 3,535 | 256 | `d970d17368ff5385` |
| `en-backup` | `en` | `en` | 721,068 B (`0x08B4FF54`) | 277,419 B | 443,649 B (433.3 KiB) | 16,777,216 B (16.00 MiB) | 0 B | 16,777,216 B (16.00 MiB) | 259,088 B (3,056 B free) | 5,648 B | 3,535 | 256 | `b4760e1431bbc8de` |
| `ja-backup` | `en,ja` | `ja` | 491,756 B (`0x08B87F14`) | 277,419 B | 214,337 B (209.3 KiB) | 15,355,744 B (14.64 MiB) | 740,311 B | 14,615,433 B (13.94 MiB) | 260,676 B (1,468 B free) | 4,368 B | 3,535 | 256 | `5e9607f78504b689` |
| `zh-Hans-backup` | `en,zh-Hans` | `zh-Hans` | 491,756 B (`0x08B87F14`) | 314,711 B | 177,045 B (172.9 KiB) | 15,311,524 B (14.60 MiB) | 1,631,567 B | 13,679,957 B (13.05 MiB) | 260,676 B (1,468 B free) | 4,368 B | 3,535 | 256 | `3c7551a73a6fc67f` |

Full-corpus storage is validated strictly against the complete accepted manuscript set in `laqieer/Restoration_of_Grado-Design@7dbecc6c` (all 22 chapters + 44 supports + locale endings + trilingual `EARLY_UI_TEXT.md`: 70 files / 4,737 entries for `en`, 70 files / 4,728 entries for `ja`, 68 files / 14,060 entries for `zh-Hans`; missing roots or any missing individual manuscript fail closed) and qualified separately against **each destination ROM region** in `linker/expansion.ld`:
- **Lower floating region (`0x08000000..0x08C00000`, capped by `ASSERT(__floating_end <= 0x08C00000)`):** charged with native `scripts/texttools/textprocess.py` English `gMsgTable` / `gMsgHuffmanTable` / per-message `CompressedText_*` blobs (control-aware symbol packing, no suffix sharing: 239,671 B compressed + 18,796 B tree + 4 B root + 4 B × shared slots = 277,419 B on `en-backup`/`ja-backup`, 314,711 B on `primary`/`zh-Hans-backup`), enforcing a `>= 128 KiB` post-corpus floor for remaining C code/events (`primary` retains 172.1 KiB). Large net-new M1–M8 visual assets (maps/BGs/CGs) must either replace stock lower-ROM assets in place or target an upper-ROM section (`0x09000000+`) if net lower-region additions would exceed that floor.
- **Upper 32 MiB locale bank (`0x09000000..0x0A000000`, `.locale_data`):** charged with localized production catalogs (`c_emitter.py`: `gGameLocalizationEnglishCatalog` + enabled `gGameLocalizationCatalog<Loc>` with 44 B `GameLocalizationLocaleCatalog` descriptors + 20 B `GameLocalizationCatalogEntry` × shared slots + tree + blob + 24 B `gGameLocalizationCatalogs`; 0 B on `en-backup`), enforcing the `>= 6 MiB` M1–M8 reserve (`primary` retains 11.67 MiB).
- When `--design-repo` is omitted or `check-render` has not passed, `qualify_m0b.py` explicitly lists those deterministic criteria in `pending_deterministic_criteria` (`deterministic_checks_passed = false`).

Real-content System/Talk rendering is verified by the bounded native probe (`examples/restoration-of-grado/m0b/grado_render_probe_host.c`, invoked via `qualify_m0b.py check-render` and `check-all`), compiling and linking real engine `src/scene.c` (`GetStrTalkLen`), `src/helpbox.c` (`GetBoxDialogueSize`, `DialogBoxGetGlyphLen`), `src/cgtext.c` (`GetCgTextBoxDimensions`), `src/text_utf8.c` (`TextUtf8_Next`), `src/localized_font.c` (`LocalizedFont_Lookup`), and `examples/restoration-of-grado/providers/localized_font_data.c` (`graphics/fonts/grado/*`) across all **363** post-Huffman Grado segments (121 segments × `en`/`ja`/`zh-Hans`: 216 Talk, 75 Box, 72 System), decoding **303** `[LoadFace]` portrait payloads (all four `#325` authored-original portraits `108` Ingrid, `110` Odo, `112` Perrin, `113` Roderich verified, mask `0xF`), **2,177** dialogue controls, and **19,742** non-ASCII CJK glyphs with non-zero widths and visible 2bpp bitmaps (`max_measured_px = 221 <= 240`). Headless libmGBA scenarios separately verify ROM boot, 3-locale (`primary`) and 2-locale (`ja-backup`, `zh-Hans-backup`) language selector UI, and CJK soft-reset SRAM persistence.

Non-locale ELF symbol parity and compiled ROM bindings verified identically across all four linked ELFs/ROMs:
- Live vs saved unit capacities (`include/bmsave.h:13-15`, `GameSaveBlock`, `SuspendSaveBlock`, qualified by `qualify_m0b.py check-capacities` against `Restoration_of_Grado-Design@7dbecc6c`):
  - Blue: `gUnitArrayBlue = 4464 B` (62 live) / `UNIT_SAVE_AMOUNT_BLUE = 51` saved vs **26** Grado playable characters (+25 saved headroom; `BWL_ARRAY_NUM = 70 >= 26`)
  - Red: `gUnitArrayRed = 3600 B` (50 live) / `UNIT_SAVE_AMOUNT_RED = 50` saved vs **27** worst-case cumulative chapter enemy peak (`CH12.md`: 11 initial + 16 reinforcements; +23 saved headroom)
  - Green: `gUnitArrayGreen = 1440 B` (20 live) / `UNIT_SAVE_AMOUNT_GREEN = 10` saved vs **6** worst-case simultaneous green NPC peak (`CH18X` 5; `CH02` 3 + up to 2 flipped X3/X4; +4 saved headroom)
- Live vs saved world-map capacities (`include/worldmap.h`, `include/bmsave.h`, `src/bmsave-gmap.c`, `gGMData = 208 B` / `sizeof(struct GMapData)`):
  - World-map nodes: `29` live (`nodes[0x1D]`) / `29` saved (`GMapSaveInfo.nodes[8]` + `WriteWorldMapNodes`/`ReadWorldMapNodes` loop `0x1d`) vs **22** Grado chapters (+7 headroom; `WIN_ARRAY_NUM = 48 >= 22`)
  - World-map paths: `32` live (`openPaths[0x20]`) / `32` saved (`GMapSaveInfo.paths[4]` + `ReadWorldMapPaths` loop `0x20`) vs **21** campaign path edges (+11 headroom)
  - World-map units: `8` live (`units[8]`) / `7` saved (`GMapSaveInfo.units[7]` + `WriteWorldMapUnits`/`ReadWorldMapUnits` loop `7`) vs **1** active party (`FEAT-NO-GRIND`; +6 headroom)
- `gPlaySt = 76 B`, `gBattleActor = 128 B`, `gBattleTarget = 128 B`
- `gPermanentFlagBits = 32 B` (25-byte / 200-bit saved `GameSaveBlock`/`SuspendSaveBlock.permanentFlags[0x19]`),
  `gChapterFlagBits = 16 B` (7-byte `SuspendSaveBlock.chapterFlags[7]` covering the 5-byte / 40-bit `#327` saved chapter slice)
- `gGradoNarrativeCharacters = 624 B`, `gGradoCompiledSaveCompatEpoch = 2 B` (ROM u16 value `256`),
  `gMsgTable = 3,535` entries (`3,414` stock + `121` wired Grado narrative slots)
- `GradoState_ValidateCampaign`, `GradoState_PreflightNativeSave`,
  `GradoState_ApplyLoadRecovery`, `GradoState_ResolveEnding`, and
  `GradoNarrative_ReferenceConsumers` present in all four ELFs, with every
  `.gba` ROM verified by `verify_rom_header` and byte-matched to its exact
  `.elf` via `arm-none-eabi-objcopy`.

## Real M0B Findings Caught and Resolved

1. **System-font premeasurement glyphs:** Replacing synthetic test widths in
   `test_grado_narrative_bindings.py` with the real committed `#326`
   `graphics/fonts/grado/*` atlas surfaced missing inherited System-font
   premeasurement glyphs (starting at `U+7B46` `筆` on `ja` target `0x002C`
   under `box_dialogue_192/system/box_dimensions`). Extending
   `examples/restoration-of-grado/fonts/build_grado_fonts.py` to populate both
   `system` and `talk` for box-narration, choice-preview, and ending surfaces
   expanded `graphics/fonts/grado/*` to **7,829 glyphs** (`ja.system = 1,495`,
   `ja.talk = 1,892`, `zh-Hans.system = 1,856`, `zh-Hans.talk = 2,586`; 99.71%
   FEHRR-first, 0.29% FEBuilderGBA fallback; **540,204 B** aligned) and
   achieved zero missing glyphs across every Grado `en`/`ja`/`zh-Hans` binding.
2. **Project control-token leakage boundary and `zh-Hans` chapter label:**
   Wiring the 121 Grado narrative segments into real `FE8_PROJECT=restoration-of-grado`
   release builds via `FE8_PROJECT_TEXT_BUILD_FILE` surfaced that
   `scripts/localization/game_catalog/leakage.py` previously read named control
   tokens only from the root `texts/textdefs.txt`, flagging project-defined
   portrait aliases such as `[FID_GradoIngrid]`, and flagged English `CH-03`
   inside a `zh-Hans` guide entry. Threading `english_definitions` into
   `leakage.py` (`control_tokens`), adding `"extends"` support for project
   authored-locale overlays in `scripts/localization/game_catalog/build.py`,
   and translating `CH-03` to `第3章` resolved all 101 findings across all four
   real 32 MiB release ROMs.
3. **Unwrapped Japanese and Simplified Chinese choice-confirmation boxes:**
   Running the bounded native `src/helpbox.c` `GetBoxDialogueSize` probe against
   all 363 real Grado segments caught six unwrapped `box_dialogue_192` strings
   (`CHOICE-CH02-LEGITIMACY.{CENTRAL,COUNCIL,LOCAL}.CONFIRM` in `ja` and
   `zh-Hans`, up to 410 px raw width without explicit `[NL]`/`[A][NL2]` page
   breaks). Adding natural clause-boundary `[NL]`/`[A][NL2]` breaks matching
   `en` and regenerating `release_authored_{ja,zh_hans}.json` brought all 363
   records within their exact engine box bounds.

## Provenance and Acceptance Boundaries

- **Original portraits (`#325` / `#534`):** Ingrid (`108`, `FID_GradoIngrid`),
  Odo (`110`, `FID_GradoOdo`), Perrin (`112`, `FID_GradoPerrin`), and Roderich
  (`113`, `FID_GradoRoderich`) are bound as `authored-original` in
  `examples/restoration-of-grado/text/bindings.json` and `textdefs.txt`.
- **Linguistic QA (`#534`):** `design_source.lqa_status` records
  `ai-lqa-accepted` against `laqieer/Restoration_of_Grado-Design` `main`
  (`7dbecc6c13b4f74a3753f6138827e6b77edaeecd`), explicitly distinguishing
  owner-authorized AI `TEST-I18N-LQA` from human native-speaker review.
- **Hardware visual criteria:** Deterministic headless libmGBA boot, selector,
  CJK font rendering, and SRAM persistence are verified automatically; real
  GBA hardware / flashcart visual spot-checks remain non-automated until M12/M13.

## Reproducible Commands

```bash
# Offline profile, negative-override, full-corpus glyph, portrait, Huffman, and native System/Talk render checks
python3 examples/restoration-of-grado/m0b/qualify_m0b.py check-profiles
python3 examples/restoration-of-grado/m0b/qualify_m0b.py check-corpus
python3 examples/restoration-of-grado/m0b/qualify_m0b.py check-render

# Unit suite covering all five M0B contracts and negative controls
python3 -m unittest scripts.localization.game_catalog.tests.test_grado_m0b_qualification -v

# Build and boot-verify all four §2.3 32 MiB release profiles and verify linked ELFs
# (pass --design-repo <path-to-Restoration_of_Grado-Design> to include full-corpus manuscript storage)
for prof in primary en-backup ja-backup zh-Hans-backup; do
  make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE="$prof" MODERN_BUILD_ROOT=build/m0b -j$(nproc)
done
python3 examples/restoration-of-grado/m0b/qualify_m0b.py check-all --build-root build/m0b --design-repo /path/to/Restoration_of_Grado-Design

# Headless libmGBA trilingual primary (3-locale) selector + JA/zh-Hans commitment + soft-reset persistence
python3 tools/gba-playtest/gba_playtest.py capture \
  --rom build/m0b/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.gba \
  --elf build/m0b/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.elf \
  --scenario tools/gba-playtest/scenarios/locale-cjk-first-start-ja-modern-debug.json \
  --output /tmp/grado-m0b-ja.json
python3 tools/gba-playtest/gba_playtest.py capture \
  --rom build/m0b/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.gba \
  --elf build/m0b/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.elf \
  --scenario tools/gba-playtest/scenarios/locale-cjk-first-start-zh-hans-modern-debug.json \
  --output /tmp/grado-m0b-zh.json
python3 tools/gba-playtest/gba_playtest.py capture \
  --rom build/m0b/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.gba \
  --elf build/m0b/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.elf \
  --scenario tools/gba-playtest/scenarios/locale-cjk-softreset-persistence-modern-debug.json \
  --output /tmp/grado-m0b-sr.json

# Profile-specific 2-locale backup scenarios (enabled_count == 2; DOWN+A commits ja or zh-Hans)
python3 tools/gba-playtest/gba_playtest.py capture \
  --rom build/m0b/projects/restoration-of-grado/ja-backup/release/aapcs/fireemblem8.gba \
  --elf build/m0b/projects/restoration-of-grado/ja-backup/release/aapcs/fireemblem8.elf \
  --scenario examples/restoration-of-grado/m0b/scenarios/grado-ja-backup-first-start.json \
  --output /tmp/grado-m0b-ja-backup.json
python3 tools/gba-playtest/gba_playtest.py capture \
  --rom build/m0b/projects/restoration-of-grado/zh-Hans-backup/release/aapcs/fireemblem8.gba \
  --elf build/m0b/projects/restoration-of-grado/zh-Hans-backup/release/aapcs/fireemblem8.elf \
  --scenario examples/restoration-of-grado/m0b/scenarios/grado-zh-hans-backup-first-start.json \
  --output /tmp/grado-m0b-zh-backup.json
```

## Dependencies and Conflicts

- **Dependencies:** `#316` (typed narrative bindings), `#325` (visual assets and
  authored original portraits), `#326` (full-corpus CJK fonts), `#327`
  (243-symbol state/save/guide/choice adapters), `#374` (compiled-reference
  admission), and `#375` (renderer width/glyph qualification).
- **Conflicts:** None with default framework builds (`FE8_PROJECT=default`) or
  the archival `fireemblem8.gba` lane (`FE8_PROJECT` is rejected on archival
  goals).

## Tester-Facing Case

### `TC-GRADO-M0B-001`

**Qualify Restoration of Grado M0B content, four §2.3 release profiles, CJK glyphs, resource budgets, and save compatibility**

- **Linked issue:** `#328` (umbrella `#311`; maps `TEST-TEXT-CJK-PREFLIGHT`,
  `TEST-I18N-BUILD-PARITY`, `TEST-TEXT-CJK-GLYPHS`, `TEST-ROM-SPACE`, and
  `TEST-SAVE-COMPAT`).
- **Supported configuration / profile:** `FE8_PROJECT=restoration-of-grado` with
  `FE8_PROJECT_PROFILE` in `{primary, en-backup, ja-backup, zh-Hans-backup}`
  (`MODERN_CONFIG=release`, `MODERN_ABI=aapcs`, `32M`, epoch `256`), plus
  default unselected negative control `FE8_PROJECT=default`.
- **Prerequisites and clean state:** Clean repository checkout with modern
  `arm-none-eabi` toolchain, host tools, and headless `libmGBA` from
  `./scripts/quickstart.sh`. No external ROM or prior SRAM is required.
- **Actions:**
  1. Run `python3 examples/restoration-of-grado/m0b/qualify_m0b.py check-profiles`,
     `check-corpus`, and `check-render`.
  2. Run `python3 -m unittest scripts.localization.game_catalog.tests.test_grado_m0b_qualification scripts.localization.game_catalog.tests.test_grado_narrative_bindings scripts.fonttools.cjk.tests.test_grado_fonts -v`.
  3. Build and boot-verify all four §2.3 profiles (`primary`, `en-backup`,
     `ja-backup`, `zh-Hans-backup`) under a fresh `MODERN_BUILD_ROOT` and run
     `qualify_m0b.py check-all --build-root <dir> --design-repo <design-repo-path>`.
  4. Run the 3-locale headless libmGBA selector/persistence scenarios against
     the linked `primary` ROM/ELF pair, and the 2-locale profile-specific
     scenarios (`examples/restoration-of-grado/m0b/scenarios/grado-ja-backup-first-start.json`
     and `grado-zh-hans-backup-first-start.json`) against the linked `ja-backup`
     and `zh-Hans-backup` ROM/ELF pairs.
- **Expected result:** All four 32 MiB ROMs link, boot-verify, pass
  `verify_rom_header` and bytewise ELF-to-ROM binding, link all 3,535 wired
  message slots (`3,414` stock + `121` Grado narrative segments), satisfy
  ROM/EWRAM/IWRAM/stack (`__sp_usr=0x03007E00`) budgets with
  `go_decision = conditional-primary` (`deterministic_checks_passed = true`,
  `>= 6 MiB` free ROM headroom), maintain identical non-locale
  gameplay/state/save/unit/flag symbol sizes and compiled ROM epoch `256`,
  cover 100% of Grado CJK glyphs with lossless Huffman round-trip, and commit
  Japanese and Simplified Chinese with soft-reset SRAM persistence in headless
  libmGBA.
- **Negative controls:** Contradicting `MODERN_ROM_SIZE=16M` or
  `EXPANSION_SAVE_COMPAT_EPOCH=2` overrides on `primary` fail closed; unselected
  default builds retain epoch `2` and stock CJK fonts; `test_grado_m0b_qualification.py`
  verifies that ROM reserve overflow, EWRAM/IWRAM stack overflow, ELF/ROM
  mismatch, compiled epoch drift, missing wired Grado `gMsgTable` slots, parity
  symbol drift, or leaked CJK tables on `en-backup` fail loudly.
- **Dependencies, conflicts, and save expectations:** Requires `#316`, `#325`,
  `#326`, `#327`, `#374`, and `#375`; no conflicts with default or archival
  builds; save format remains Grado schema v1 at `EXPANSION_SAVE_COMPAT_EPOCH=256`.
- **Automation mapping / limitations:** All deterministic profile, glyph,
  Huffman, ELF budget/parity, and headless libmGBA checks are automated by
  `qualify_m0b.py`, `test_grado_m0b_qualification.py`, and `gba_playtest.py`.
  Physical GBA hardware visual inspection remains a separate release-candidate
  check in M12/M13 (`#340`/`#341`).
