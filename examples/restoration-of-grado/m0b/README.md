# Restoration of Grado — M0B Qualification (`#328`)

End-to-end M0B engine, content, four-profile, CJK glyph, resource-budget, and
save-compatibility qualification for **Restoration of Grado** (`#328`, umbrella
`#311`, authorized under `#534`).

## M0B Stop/Go Decision

- **Decision:** **`go_decision = primary`** (`contingency_required = false`).
- Normal single trilingual 32 MiB release patch (`primary`: `en,ja,zh-Hans`,
  default `en`, `EXPANSION_ROM_TITLE=GRADO RESTOR`,
  `EXPANSION_SAVE_COMPAT_EPOCH=256`) compiles, passes `#374` compiled-reference
  admission and `#375` renderer width/glyph qualification, links with **13.80 MiB**
  free ROM headroom (>2.3× the explicit 6 MiB M1–M8 reserve), passes headless
  libmGBA boot + trilingual selector (`en`/`ja`/`zh-Hans`) + CJK soft-reset
  SRAM persistence, and preserves 100% non-locale gameplay/state/unit/world-map/flag
  parity with all three §2.3 backup profiles (`en-backup`, `ja-backup`,
  `zh-Hans-backup`).
- All three backup profiles also build, link, pass headless libmGBA boot, and
  satisfy `TEST-I18N-BUILD-PARITY` as qualified fallbacks without being needed.

## Unified Four-Profile Contract (`examples/restoration-of-grado/project.mk`)

All four release profiles combine `#325` visual assets/providers, `#326`
full-corpus FEHRR-first + FEBuilderGBA fallback CJK fonts (`en-backup` inherits
the untouched Latin font path with zero CJK tables), and `#327` 243-symbol
campaign state/save/guide/choice providers (`reference` is preserved for
existing `#327` tests):

| Profile | Locales | Default | ROM Used / 32 MiB | ROM Free | EWRAM Used / 256 KiB | IWRAM Stack Headroom | Epoch | Config Fingerprint |
|---|---|---|---:|---:|---:|---:|---:|---|
| `primary` | `en,ja,zh-Hans` | `en` | 19,079,240 B (56.86%) | 14,475,192 B (13.80 MiB) | 260,712 B (1,432 B free) | 4,624 B | 256 | `d970d17368ff5385` |
| `en-backup` | `en` | `en` | 16,776,960 B (50.00%) | 16,777,472 B (16.00 MiB) | 259,088 B (3,056 B free) | 5,904 B | 256 | `b4760e1431bbc8de` |
| `ja-backup` | `en,ja` | `ja` | 18,178,128 B (54.18%) | 15,376,304 B (14.66 MiB) | 260,676 B (1,468 B free) | 4,624 B | 256 | `5e9607f78504b689` |
| `zh-Hans-backup` | `en,zh-Hans` | `zh-Hans` | 18,224,280 B (54.31%) | 15,330,152 B (14.62 MiB) | 260,676 B (1,468 B free) | 4,624 B | 256 | `3c7551a73a6fc67f` |

Non-locale ELF symbol parity verified identically across all four linked ELFs:
- `gUnitArrayBlue = 4464 B` (62 × 72 B), `gUnitArrayRed = 3600 B` (50 × 72 B),
  `gUnitArrayGreen = 1440 B` (20 × 72 B)
- `gPlaySt = 76 B`, `gBattleActor = 128 B`, `gBattleTarget = 128 B`, `gGMData = 164 B`
- `gPermanentFlagBits = 32 B` (backing 25-byte / 200-bit saved permanent slice),
  `gChapterFlagBits = 16 B` (backing 5-byte / 40-bit saved chapter slice)
- `GradoState_ValidateCampaign`, `GradoState_PreflightNativeSave`,
  `GradoState_ApplyLoadRecovery`, `GradoState_ResolveEnding` present in all four ELFs.

## Real M0B Finding Caught and Resolved

Replacing synthetic test widths in `test_grado_narrative_bindings.py` with the
real committed `#326` `graphics/fonts/grado/*` atlas surfaced missing inherited
System-font premeasurement glyphs (starting at `U+7B46` `筆` on `ja` target
`0x002C` under `box_dialogue_192/system/box_dimensions`). Extending
`examples/restoration-of-grado/fonts/build_grado_fonts.py` to populate both
`system` and `talk` for box-narration, choice-preview, and ending surfaces
expanded `graphics/fonts/grado/*` to **7,828 glyphs** (`ja.system = 1,497`,
`ja.talk = 1,889`, `zh-Hans.system = 1,857`, `zh-Hans.talk = 2,585`; 99.71%
FEHRR-first, 0.29% FEBuilderGBA fallback; **540,144 B** aligned) and achieved
zero missing glyphs across every Grado `en`/`ja`/`zh-Hans` binding.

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
# Offline profile, negative-override, full-corpus glyph, portrait, and Huffman checks
python3 examples/restoration-of-grado/m0b/qualify_m0b.py check-profiles
python3 examples/restoration-of-grado/m0b/qualify_m0b.py check-corpus

# Unit suite covering all five M0B contracts and negative controls
python3 -m unittest scripts.localization.game_catalog.tests.test_grado_m0b_qualification -v

# Build and boot-verify all four §2.3 32 MiB release profiles and verify linked ELFs
for prof in primary en-backup ja-backup zh-Hans-backup; do
  make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE="$prof" MODERN_BUILD_ROOT=build/m0b -j$(nproc)
done
python3 examples/restoration-of-grado/m0b/qualify_m0b.py check-all --build-root build/m0b

# Headless libmGBA trilingual selector + JA/zh-Hans commitment + soft-reset persistence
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
  1. Run `python3 examples/restoration-of-grado/m0b/qualify_m0b.py check-profiles`
     and `check-corpus`.
  2. Run `python3 -m unittest scripts.localization.game_catalog.tests.test_grado_m0b_qualification scripts.localization.game_catalog.tests.test_grado_narrative_bindings scripts.fonttools.cjk.tests.test_grado_fonts -v`.
  3. Build and boot-verify all four §2.3 profiles (`primary`, `en-backup`,
     `ja-backup`, `zh-Hans-backup`) under a fresh `MODERN_BUILD_ROOT` and run
     `qualify_m0b.py check-all --build-root <dir>`.
  4. Run the headless libmGBA selector/persistence scenarios against the linked
     `primary`, `ja-backup`, and `zh-Hans-backup` ROM/ELF pairs.
- **Expected result:** All four 32 MiB ROMs link, boot-verify, satisfy
  ROM/EWRAM/IWRAM/stack budgets with `go_decision = primary` (`>= 6 MiB` free
  ROM headroom), maintain identical non-locale gameplay/state/save/unit/flag
  symbol sizes and epoch `256`, cover 100% of Grado CJK glyphs with lossless
  Huffman round-trip, and commit Japanese and Simplified Chinese with soft-reset
  SRAM persistence in headless libmGBA.
- **Negative controls:** Contradicting `MODERN_ROM_SIZE=16M` or
  `EXPANSION_SAVE_COMPAT_EPOCH=2` overrides on `primary` fail closed; unselected
  default builds retain epoch `2` and stock CJK fonts; `test_grado_m0b_qualification.py`
  verifies that ROM reserve overflow, EWRAM/IWRAM stack overflow, missing CJK
  glyphs, parity symbol drift, or leaked CJK tables on `en-backup` fail loudly.
- **Dependencies, conflicts, and save expectations:** Requires `#316`, `#325`,
  `#326`, `#327`, `#374`, and `#375`; no conflicts with default or archival
  builds; save format remains Grado schema v1 at `EXPANSION_SAVE_COMPAT_EPOCH=256`.
- **Automation mapping / limitations:** All deterministic profile, glyph,
  Huffman, ELF budget/parity, and headless libmGBA checks are automated by
  `qualify_m0b.py`, `test_grado_m0b_qualification.py`, and `gba_playtest.py`.
  Physical GBA hardware visual inspection remains a separate release-candidate
  check in M12/M13 (`#340`/`#341`).
