# Restoration of Grado M11: Full-Content Beta Qualification (`#339`)

Tracks [issue #339](https://github.com/laqieer/fireemblem8-expansion/issues/339)
(`TC-GRADO-M11-001`, umbrella `#311`), qualifying the complete 22-chapter
Restoration of Grado Beta build across all five tester-facing M11 contracts
(`TEST-I18N-LQA`, `TEST-TEXT-CJK-GLYPHS`, `TEST-REGRESSION-SUITE`, `TEST-PERF`,
`TEST-SAVE-COMPAT`) and all four built 32 MiB release profiles (`primary`,
`en-backup`, `ja-backup`, `zh-Hans-backup`) plus the 16 MiB `reference`
isolation control, reaching **`S1 = 0, S2 = 0`** across actual full-game
artifacts.

> **Honest `#534` Provenance & Manual-Testing Handoff Boundary:**
> - **Linguistic QA (`TEST-I18N-LQA`):** Authorized under
>   [issue #534](https://github.com/laqieer/fireemblem8-expansion/issues/534) as
>   autonomous **`#534`-authorized AI linguistic acceptance** across all
>   `1,003 × 3 = 3,009` localized strings (`en`, `ja`, `zh-Hans`). This is
>   **explicitly distinct from human native-speaker review** — no human native
>   review is claimed.
> - **Emulator Proof vs. Manual Hardware / Visual / Audio / UX Boundary:**
>   Deterministic `libmGBA` ARM7TDMI verification and PNG screenshot capture
>   prove functional boot, locale selection, CJK rendering, dense-scene VBlank
>   stability, observed IWRAM stack watermark headroom, and SRAM compatibility.
>   **Physical GBA hardware / flashcart verification** and **subjective human
>   visual, portrait, audio/BGM mixing, pacing, and UX judgment** cannot be
>   executed by an agent and remain explicitly eligible for the repository's
>   [manual testing handoff](../../../.github/manual-testing-handoff.json)
>   (`waiting-for-manual-testing`) against non-instrumented `primary` (positive)
>   and `reference` (control) artifacts.

## Beta Defect Ledger (`S1 = 0, S2 = 0`)

Auditing all `1,003 × 3 = 3,009` localized strings and exercising all four
built release profiles + native C / live `libmGBA` Beta suites uncovered **11
real S2 trilingual linguistic/terminology/rendering defects** (all fixed
directly in `examples/restoration-of-grado/text/catalog.{en,ja,zh-Hans}.json`,
regenerated via `examples/restoration-of-grado/text/adapter.py emit-release`,
and rebuilt into all 4 release ROMs; `0` open S1/S2 defects remain):

| Defect ID | Severity | Locale(s) | Scope | Defect & Resolution |
| --- | :---: | --- | ---: | --- |
| `M11-LQA-001` | S2 | `zh-Hans` | 4 segs | Cormag inconsistently rendered as `库格` in CH-07 (`UI-DESC-CHAR-FALK`, `SCN-CH07-TALK-ORAN-CORMAG`, `SCN-CH07-TALK-FALK-FAIL`, `SCN-CH07-TALK-FALK-FAIL.CORMAG_RETIRED`) instead of canonical `科玛古` (`UI-NAME-CHAR-CORMAG`). Unified to `科玛古`. |
| `M11-LQA-002` | S2 | `zh-Hans` | 2 segs | Protagonist Amelia misspelled as `阿米莉亚` instead of canonical `阿米莉娅` in `UI-DESC-NPC-ELWIN` and `UI-DESC-NPC-VILLAGE-REP`. Fixed to `阿米莉娅`. |
| `M11-LQA-003` | S2 | `zh-Hans` | 1 seg | Prince Lyon rendered as `里昂` instead of canonical `利昂` in `SCN-CH18X-OPEN-01-TALK`. Fixed to `利昂`. |
| `M11-LQA-004` | S2 | `zh-Hans` | 3 segs | Baldric rendered as `巴尔德里克` in CH-13 battle quotes instead of canonical `巴德里克` (`UI-NAME-CHAR-BALDRIC`, CH-03, `SUP-017-C`). Unified to `巴德里克`. |
| `M11-LQA-005` | S2 | `ja` | 2 segs | Reva rendered as `レヴァ` in CH-01 notice/talk (`UI-NOTICE-SCN-CH01-TALK-REVA`, `SCN-CH01-TALK-REVA`) instead of canonical `レーヴァ` (`UI-NAME-CHAR-REVA`, `SUP-010-C`). Unified to `レーヴァ`. |
| `M11-LQA-006` | S2 | `ja` | 6 segs | Roderich rendered as `ロデリヒ` in CH-17/CH-18/CH-FINAL instead of canonical `ローデリヒ` (`UI-NAME-CHAR-RODERICH`, CH-02, `SUP-012-B`). Unified to `ローデリヒ`. |
| `M11-LQA-007` | S2 | `ja` | 3 segs | Baldric rendered as `バルドリック` in CH-13 battle quotes instead of canonical 40px-bound name bar `バルド` (`UI-NAME-CHAR-BALDRIC`, CH-03, `SUP-017-C`). Unified to `バルド`. |
| `M11-LQA-008` | S2 | `ja` | 12 segs | Chinese calque leakage in Japanese prose/UI: `駅站` → `宿場` (4 CH-06 segs), `災区` → `被災地` (4 CH-11 segs), `旧部` → `旧部下` (`UI-TITLE-CH-07`), `救護営`/`避難営` → `救護所`/`避難所` (3 CH-09 segs). Fixed with natural Japanese terms whose glyphs are already in `graphics/fonts/grado/`. |
| `M11-LQA-009` | S2 | `ja`, `zh-Hans` | 2 segs | Redundant gaiden stutter in `UI-NOTICE-CH05X-UNLOCKED` (`外伝・第5章外伝` → `第5章外伝`; `解锁外传第5章外传` → `已解锁第5章外传`). Fixed. |
| `M11-LQA-010` | S2 | `en` | 26 segs | Zero-width `[....]` mid-line pause lacked trailing word space across 28 support lines (rendering jammed on GBA as e.g. `No.If`), plus 3 trailing spaces before `[NL]`. Fixed and re-verified under 240px width cap. |
| `M11-LQA-011` | S2 | `ja`, `zh-Hans` | 21 segs | Normalized 10 single-char `…` → `……` and fullwidth `第３章` → `第3章` in `ja`; unified 8 Japanese corner brackets `「」`/`『』` → `“”` and CH-00 `护旗首领` → `护旗队长` (matching `UI-NAME-BOSS-CH00-RAIDER`) in `zh-Hans`. |

## `#534`-Authorized `TEST-I18N-LQA` & `TEST-TEXT-CJK-GLYPHS` Measurements

Freshly measured by `verify_m11_slice.py check-lqa` and `check-glyphs`:

- **Corpus audited:** `1,003` segments × `3` locales (`en`, `ja`, `zh-Hans`) = **`3,009` localized strings**.
- **Separated automated regression vs. `#534` review acceptance:** `automated_lqa_checks` reports structural/control-code/glossary/leakage/encoding regression status only (`proves_semantic_or_gameplay_fidelity == false`). Candidate-bound `ai_lqa_acceptance` (`ai-lqa-accepted`, `open_s1_defects == 0`, `open_s2_defects == 0`) is tied strictly to the canonical corpus SHA-256 recorded in `examples/restoration-of-grado/m11/lqa_review_record.json`; mutating even a single gameplay reward digit invalidates `ai_lqa_acceptance` to `stale-review-required` (`open_s1/s2 == null`) even when automated structural checks still pass.
- **Authority:** `ai-lqa-accepted` (`#534`-authorized autonomous AI linguistic acceptance; **not** human native-speaker review).
- **Parity & Glossary:** `35` canonical trilingual glossary entries, `90` exact `UI-NAME-*` bindings, `100%` control-code & speaker-slot parity (`[LoadFace][FID_*]`, `[Open*]`, balanced `[Toggle*]`, single `[X]`, 2-line Talk pagination), `0` placeholders, `0` English/Latin/kana leakage, `0` non-CP932 in `ja`, `0` non-GB2312 in `zh-Hans`.
- **CJK Glyphs (`TEST-TEXT-CJK-GLYPHS`):** `0` missing glyphs, `0` tofu/fallback across all `1,003` control-tagged Grado segments (stripping only known `textdefs.txt` control tokens) and raw dynamic `texts/expansion/catalog.{ja,zh-Hans}.json` UI strings (never stripping literal bracketed visible text such as `[テキストなし]` and `[缺少文本]`; `ja.system`: 1,495 glyphs, `ja.talk`: 1,892 glyphs, `zh-Hans.system`: 1,856 glyphs, `zh-Hans.talk`: 2,586 glyphs), lossless Huffman encode/decode roundtrip across all 3 locales, and **`3,009/3,009` native C render probes** (`1,056` Talk, `1,560` Box, `393` System; max measured width **`231 px <= 240 px`**).

## All-4-Profile Build Parity & Measured Resource Budgets

All four 32 MiB release profiles and the 16 MiB `reference` isolation control
were freshly built with `make expansion-modern-rom MODERN_CONFIG=release MODERN_ABI=aapcs`,
bytewise ELF-to-ROM bound via `arm-none-eabi-objcopy` `PT_LOAD` comparison before
trusting any ELF symbol or budget, verified for exact non-locale gameplay/state/save
ELF symbol size parity (`gPlaySt=76`, `gUnitArrayBlue=4464`, `gUnitArrayRed=3600`,
`gUnitArrayGreen=1440`, `gPermanentFlagBits=32`, `gChapterFlagBits=16`,
`gGradoCompiledSaveCompatEpoch=2`, `gGradoNarrativeCharacters=2600`), and
booted live on `libmGBA`:

| Profile | ROM Size | Locales (Default) | Save Epoch | `MSG_COUNT` | Lower Floating Headroom | Upper `.locale_data` Used / Headroom | EWRAM Used / Headroom | IWRAM Used / Stack Headroom | Live Boot Selector (Unset SRAM) |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `primary` | `32 MiB` | `en,ja,zh-Hans` (`en`) | `256` | `4,417` | `254,116 B` | `2,597,424 B` / `14,179,792 B` | `260,732 B` / `1,412 B` | `27,888 B` / `4,368 B` | Active (`ProcScr_ExpansionLanguageSelector`) |
| `en-backup` | `32 MiB` | `en` (`en`) | `256` | `4,417` | `484,124 B` | `0 B` / `16,777,216 B` | `259,108 B` / `3,036 B` | `26,608 B` / `5,648 B` | Auto-select `en` (0 CJK tables) |
| `ja-backup` | `32 MiB` | `en,ja` (`ja`) | `256` | `4,417` | `254,972 B` | `1,605,036 B` / `15,172,180 B` | `260,696 B` / `1,448 B` | `27,888 B` / `4,368 B` | Active (`ProcScr_ExpansionLanguageSelector`) |
| `zh-Hans-backup` | `32 MiB` | `en,zh-Hans` (`zh-Hans`) | `256` | `4,417` | `254,972 B` | `1,630,744 B` / `15,146,472 B` | `260,696 B` / `1,448 B` | `27,888 B` / `4,368 B` | Active (`ProcScr_ExpansionLanguageSelector`) |
| `reference` (control) | `16 MiB` | `en` (`en`) | `256` | `3,414` | `816,212 B` | `0 B` / `0 B` | `259,088 B` / `3,056 B` | `26,608 B` / `5,648 B` | Auto-select `en` (stock chapters) |

## Native C Beta Regression & Live `libmGBA` `TEST-PERF` / `TEST-SAVE-COMPAT` Measurements

### Native C Regressions (`m11/test_m11_beta_qa.c`)
- **`TEST-SKIP-SAFE`:** Links unmodified production `src/event.c` (`EventEngine_CanStartSkip`, `EventEngine_StartSkip`), `src/eventscr.c` (`Event10_ModifyEvBit`, `Event02_EvBitAndIdMod`, `Event03_CheckEvBitOrId`), `src/hardware.c` (`_UpdateKeyStatus`), `src/proc.c`, and `src/uimenu.c` (`StartMenu`, `Menu_OnIdle`, `ProcessMenuDpadInput`, `ProcessMenuSelectInput`). Verifies `22/22` chapters under active START-skip (`122` non-choice dialogue boxes skipped, `18,500G` mandatory clear total and `MNC2`/`MNC4` transitions intact) and **`10/10` irreversible choice prompts** (`CH-02`, `CH-06`, `CH-08`, `CH-10`, `CH-11`, `CH-13`, `CH-14`, `CH-15` Med & Data, `CH-18`) proving `EVBIT_MODIFY(0x1)` blocks START (`233` blocked skip attempts, `36` START presses blocked during open menus), held `A` never confirms (`36` held-`A` rejections), B is blocked on primary choice and cancels confirmation cleanly, and only fresh `A` confirms (`35` fresh-`A` confirmations).
- **`TEST-SAVE-COMPAT`:** `7/7` native checks passed — compiled epoch `256` / schema v1 / `GradoState_ValidateCampaign() == GRADO_ALLOCATION_VALID`; Normal & Suspend/Resume roundtrips; `GRADO_LOAD_LEGACY` and out-of-epoch (`2`, `255`, `257`) rejected fail-closed with live RAM untouched; corrupt multi-bit `STATE-DIRECTION` and corrupt `SaveBlockInfo` rejected fail-closed; `RODERICH_EXILED` + `LUND_ABANDONED` + `CHOICE` + `GUIDE_TRUTH` recovery without resource replay; missing-direction `GRADO_STATE_LOAD_REOPEN`.
- **`TEST-SOFTLOCK` & 3-Difficulty Scaling:** Combined worst-case adversarial failure run (skip all optional recruits, retire all 4 core axes, 12 ordinary permadeaths, zero optional chests/villages, skip `CH-05X` & `CH-18X`, closed-shop `MED=REFUSE` verified) clears all `20/20` mandatory chapters **exclusively through their real compiled production objective triggers** (`DefeatBoss` / `DefeatAll` / `Seize` / `CH-04` escape `AREA` + `GradoCh04_IsEvacuationComplete` / `CH-11` delivery `AREA` + `Seize` / `CH-15` envoy `AREA` + `DefeatAll` gate / `CH-FINAL` `BOSS-DREAM` -> `EVFLAG_DEFEAT_BOSS` -> `miscBasedEvents` `AFEV`) with **`21` blocked-objective negative controls** (all 20 chapters plus `CH-04` partial-evacuation control) proving unmet objectives never clear, reaching `CH-FINAL -> MNC4 -> StartCharacterEndings` (`18` valid solo/epitaph cards, `0` paired cards, zero softlock); `Easy <= Normal <= Hard` enemy scaling monotonic via `Grado_LoadUnitWithDifficulty`.
- **`TEST-AI` (`FEAT-AI-SWITCH`):** `6/6` production AI/faction transitions verified (`CH-00`, `CH-01`, `CH-02` `LOCAL` aggro & `CENTRAL` green switch, `CH-03` Kahn switch, `CH-04` Hagen aggro & civilian escape AI, `CH-17` 5 phantoms & Roderich withdrawal).
- **`TEST-MAPCHANGE`:** Exhaustive walk across all `22/22` chapters confirmed all `36/36` `MapChange` entries resolve via real `GetChapterMapChangesPointer` + `GetMapChangeIdAt` + `CallTileChangeEvent`, plus `22/22` negative controls (`GetMapChangeIdAt(0,0) == -1`).

### Live ARM7TDMI `libmGBA` Dense-Scene `TEST-PERF`, Target-ROM `TEST-SKIP-SAFE` & Live SRAM `TEST-SAVE-COMPAT`

Every dense scene measures **real completed main-loop iterations & missed frame deadlines** via per-frame `gBmSt.prevVCount` sentinel overwrite (NOT `OnVBlank`'s `gGameClock` alone!) plus **full 4-byte word-by-word IWRAM stack canary (`0xA55AA55A`) across all `1,059` words in `[0x03006CF0, 0x03007D7C)`** combined with per-frame/callback ARM7TDMI User/System `SP` sampling (detecting zero-filled frames; explicitly bounded against unwritten `SP` reservations between samples):

| Dense Scene | Chapter Index | Emulated Frames | Completed Main-Loop Iterations / Window (Missed) | Lowest Canary Word / Min Sampled SP | Peak Observed User Stack Used | Observed Runtime Stack Headroom | Stalls |
| --- | ---: | ---: | ---: | :---: | ---: | ---: | ---: |
| `CH-00` (Prologue New Game) | `0` | `2,790` | `240 / 240` (`0` missed) | `0x03007B10` / `0x03007BD8` | `752 B` | `3,616 B` | `0` |
| `CH-04` (Evacuation + 4 civilians + monsters) | `4` | `1,640` | `240 / 240` (`0` missed) | `0x030079E8` / `0x03007AA0` | `1,048 B` | `3,320 B` | `0` |
| `CH-13` (Pass + refugees + wyvern surge) | `14` | `1,640` | `240 / 240` (`0` missed) | `0x030079E8` / `0x03007AA0` | `1,048 B` | `3,320 B` | `0` |
| `CH-16` (Southern Fissure + evacuees) | `17` | `1,640` | `240 / 240` (`0` missed) | `0x030079E8` / `0x03007AA0` | `1,048 B` | `3,320 B` | `0` |
| `CH-17` (Imperial Tombs + 5 phantoms + Roderich) | `18` | `1,640` | `240 / 240` (`0` missed) | `0x030079E8` / `0x03007AA0` | `1,048 B` | `3,320 B` | `0` |
| `CH-FINAL` (Ending + `MNC4` + `CharacterEndings`) | `21` | `4,700` | `1,592 / 1,600` (`8` transition loads, max `4` consec.) | `0x030079EC` / `0x03007ABC` | `1,044 B` | `3,324 B` | `0` |

- **Live Target-ROM `TEST-SKIP-SAFE` (`CH-02` Turn 2 `CHOICE-LEGITIMACY`):** Real unmodified ARM7TDMI ROM blocked repeated `START` presses while `E_Menu` was open under `EVBIT_MODIFY(0x1)`, rejected `160` continuous frames of held `A` across `StartConfirmMenu` (`legit_bits == 0`), and committed `GRADO_LEGITIMACY_COUNCIL` (`legit_bits == 0b010`, menu closed) only on a fresh `A` press.
- **Live SRAM `TEST-SAVE-COMPAT`:** Valid epoch-256 `CH-16` Suspend/Resume restored exact chapter (`17`) and gold (`32,800G`); out-of-epoch (`2`, `22,222G`) and corrupt multi-bit `STATE-DIRECTION` (`flags 166+167`, `33,333G`) both failed closed (`observed_live_gold = 0`).
- **Live Backup-Profile CH-00 Boot:** `en-backup` (locale `0`, `multi_locale_catalog_compiled=false`), `ja-backup` (locale `1`, `active_msg_locale=1`), and `zh-Hans-backup` (locale `2`, `active_msg_locale=2`) all passed bytewise ELF-to-ROM binding and booted live into `CH-00` Turn 1 (`gGameClock = 1,260`).

## Build, Verification, and Manual Handoff Evidence Capture

```bash
# Build all 4 release profiles (32 MiB) + reference isolation control (16 MiB)
for prof in primary en-backup ja-backup zh-Hans-backup reference; do
  make expansion-modern-rom FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=$prof MODERN_CONFIG=release MODERN_ABI=aapcs -j$(nproc)
done

# Run complete M11 Beta qualification checks
python3 examples/restoration-of-grado/m11/verify_m11_slice.py check-all

# Capture non-instrumented ROM hashes & deterministic PNG screenshots into a scratch dir (NEVER commit PNGs!)
python3 examples/restoration-of-grado/m11/verify_m11_slice.py capture-handoff-evidence --out-dir build/m11-handoff-evidence

# Run M11 unittest suite
python3 -m unittest scripts.localization.game_catalog.tests.test_grado_m11_beta_qa -v
```

## Tester-Facing Case (`TC-GRADO-M11-001`)

- **Case ID:** `TC-GRADO-M11-001` (Issue `#339`, Umbrella `#311`, Authorization `#534`)
- **Tester-facing contract mapping:** `TEST-I18N-LQA`, `TEST-TEXT-CJK-GLYPHS`, `TEST-REGRESSION-SUITE` (`TEST-I18N-BUILD-PARITY`, `TEST-I18N-RUNTIME-SELECT`, `TEST-SKIP-SAFE`, `TEST-SOFTLOCK`, `TEST-AI`, `TEST-MAPCHANGE`), `TEST-PERF`, `TEST-SAVE-COMPAT`.
- **Supported profiles:** All 4 built 32 MiB release profiles (`primary`, `en-backup`, `ja-backup`, `zh-Hans-backup`, schema v1 epoch `256`); negative control `FE8_PROJECT_PROFILE=reference` (16 MiB) and `FE8_PROJECT=default`.
- **Prerequisites & clean state:** Clean checkout with modern `arm-none-eabi` toolchain, initialized `mgfembp` submodule, built host tools (`make -f make_tools.mk`), host `gcc`, and headless `libmGBA`; no persistent user SRAM required.
- **Exact steps:**
  1. Build all 5 release ROMs (`primary`, `en-backup`, `ja-backup`, `zh-Hans-backup`, `reference`) cleanly.
  2. Run `python3 examples/restoration-of-grado/m11/verify_m11_slice.py check-lqa` to execute automated `TEST-I18N-LQA` structural/glossary/control/leakage regressions and candidate-bound `#534` AI linguistic acceptance (`lqa_review_record.json`) over all `1,003 × 3 = 3,009` localized strings plus its 5 injected negative controls (including gameplay reward mutation).
  3. Run `python3 examples/restoration-of-grado/m11/verify_m11_slice.py check-glyphs` to verify `TEST-TEXT-CJK-GLYPHS` (100% System & Talk glyph coverage on all control-tagged Grado segments and raw dynamic expansion UI strings including bracketed `[テキストなし]`/`[缺少文本]`, exact Huffman roundtrip, 3,009 native C render probes, and both unmapped-scalar negative controls).
  4. Run `python3 examples/restoration-of-grado/m11/verify_m11_slice.py check-native` to execute `m11/test_m11_beta_qa.c` linking unmodified `src/event.c`, `src/eventscr.c`, `src/uimenu.c`, `src/proc.c`, and `src/hardware.c` (`TEST-SKIP-SAFE`, `TEST-SAVE-COMPAT`, `TEST-SOFTLOCK` via production victory triggers + blocked-objective negative controls, `TEST-AI`, `TEST-MAPCHANGE`).
  5. Run `python3 examples/restoration-of-grado/m11/verify_m11_slice.py check-profiles` to inspect all 5 built ROMs/ELFs for header/metadata/epoch `256`, bytewise ELF-to-ROM binding, non-locale ELF symbol parity, ROM/EWRAM/IWRAM headroom, and live `libmGBA` boot + runtime locale selector behavior (`TEST-I18N-RUNTIME-SELECT`).
  6. Run `python3 examples/restoration-of-grado/m11/verify_m11_slice.py check-emulator` to execute live ARM7TDMI `libmGBA` dense-scene `TEST-PERF` (`CH-00`, `CH-04`, `CH-13`, `CH-16`, `CH-17`, `CH-FINAL` real completed main-loop iterations & full 4-byte stack canary + sampled SP), live CH-02 Turn 2 `TEST-SKIP-SAFE`, live SRAM `TEST-SAVE-COMPAT`, backup-profile CH-00 boot parity, and emulator negative controls.
  7. Optionally run `python3 examples/restoration-of-grado/m11/verify_m11_slice.py capture-handoff-evidence --out-dir build/m11-handoff-evidence` to produce non-instrumented `primary`/`reference` SHA-256 identities and deterministic 240×160 PNG screenshots for manual hardware/visual/audio/UX handoff, then remove the scratch directory before committing.
  8. Run `python3 -m unittest scripts.localization.game_catalog.tests.test_grado_m11_beta_qa -v`.
- **Observable expected results:**
  - `TEST-I18N-LQA` passes `automated_lqa_checks` and verifies candidate-bound `#534` `ai_lqa_acceptance` (`lqa_review_record.json`) across `3,009/3,009` localized strings with `open_s1_defects == 0`, `open_s2_defects == 0`, transparent `#534` AI provenance (`human_native_review_claimed == false`), and all 5 negative controls failing closed.
  - `TEST-TEXT-CJK-GLYPHS` reports `missing_glyphs == 0`, `tofu_or_fallback_count == 0`, verified non-ASCII scalars inside raw bracketed UI strings (`[テキストなし]`/`[缺少文本]`), exact Huffman roundtrip across `en`/`ja`/`zh-Hans`, `3,009/3,009` native render probes (`max_measured_px <= 240`), and both unmapped `U+9FFF` negative controls rejected.
  - `TEST-REGRESSION-SUITE` confirms `22/22` chapters skip-safe with `10/10` irreversible choices locked by real `Event10_ModifyEvBit` + `EventEngine_CanStartSkip` + `uimenu.c` (`36` held-`A` rejections, `36` START blocks during open menus, `35` fresh-`A` confirmations, B-block/B-cancel), `7/7` native `TEST-SAVE-COMPAT` checks, `20/20` worst-case adversarial mandatory chapters cleared via production victory triggers + `21` blocked-objective negative controls + 3-difficulty monotonicity, `6/6` `FEAT-AI-SWITCH` transitions, and `36/36` `MapChange` entries verified across `22/22` chapters.
  - All 5 built profiles pass bytewise ELF-to-ROM binding, exact ROM/EWRAM/IWRAM budgets, epoch `256`, and non-locale ELF symbol parity; `primary`/`ja-backup`/`zh-Hans-backup` open `ProcScr_ExpansionLanguageSelector` on unset SRAM while `en-backup` and `reference` auto-select English with `0 B` `.locale_data`.
  - Live `libmGBA` `TEST-PERF` passes all 6 dense scenes with `0` stalls (`240/240` completed main-loop iterations across gameplay scenes, `1,592/1,600` with `8` transition-load frames on `CH-FINAL`), `>= 3,320 B` observed full-canary + sampled-SP IWRAM stack headroom, live CH-02 Turn 2 `START`-block and held-`A` vs. fresh-`A` proof, and live SRAM `TEST-SAVE-COMPAT` cleanly loading epoch-256 Suspend while rejecting epoch-2 & corrupt multi-bit `STATE-DIRECTION` saves fail-closed.
- **Negative controls:**
  - Injecting English leakage into `ja`, mismatched `[LoadFace]` ID, or broken terminology (`库格` / `駅站`) fails `automated_lqa_checks` closed; mutating a gameplay reward number (`1000` → `9000`) invalidates `#534` `ai_lqa_acceptance` to `stale-review-required` (`open_s1/s2 == null`) and fails strict `check_m11_i18n_lqa` closed even while automated structural checks remain green.
  - Injecting an unmapped CJK scalar (`U+9FFF`) fails `check_m11_cjk_glyphs` closed in both control-tagged dialogue and raw bracketed UI text (`[缺少\u9FFF文本]`).
  - Blocked objectives across all 20 mandatory chapters plus `CH-04` partial evacuation never set `EVFLAG_WIN` or trigger endings.
  - Mutating 1 non-header code byte in a same-profile ROM (still passing `verify_rom_header`) fails bytewise ELF-to-ROM binding closed in both `check_m11_profile_parity_and_budgets` and `check_m11_emulator_perf_and_save`.
  - Freezing `gMainCallback` while VBlank interrupts continue advancing `gGameClock` (`240/240`) fails `TEST-PERF` closed (`completed_main_loops=0`, `missed_frame_deadlines=240`); writing a non-32-byte-aligned zero word inside the stack canary region fails the 1,024-byte stack headroom gate closed.
  - Legacy saves, out-of-epoch (`2`/`255`/`257`) metadata, corrupt `SaveBlockInfo`, and corrupt multi-bit `STATE-DIRECTION` saves fail closed both natively and live on ARM7TDMI without mutating live RAM.
  - Non-change tiles `(0,0)` return `-1` from `GetMapChangeIdAt` across all 22 chapters; missing built ROM/ELF fails `check_m11_profile_parity_and_budgets` and `check_m11_emulator_perf_and_save` closed.
- **Dependencies & conflicts:** Stacked on M10 (`#338`). Only updates project-scoped Grado text catalogs/providers and M11 verification assets under `examples/restoration-of-grado/`; preserves Grado schema v1 (`EXPANSION_SAVE_COMPAT_EPOCH=256`) and leaves `FE8_PROJECT=default` untouched.
- **Automation mapping:** Automated end-to-end by `examples/restoration-of-grado/m11/verify_m11_slice.py`, `examples/restoration-of-grado/m11/test_m11_beta_qa.c`, and `scripts/localization/game_catalog/tests/test_grado_m11_beta_qa.py`.
- **Known limitations & manual-testing handoff boundary:**
  - `#534`-authorized AI `TEST-I18N-LQA` satisfies linguistic acceptance autonomously, but is transparently recorded as AI acceptance rather than human native-speaker review.
  - Physical GBA hardware / flashcart compatibility and subjective human visual, portrait, audio/BGM mixing, pacing, and UX judgment remain non-agent-verifiable and eligible for `.github/manual-testing-handoff.json` (`waiting-for-manual-testing`) using non-instrumented `primary` and `reference` ROM artifacts and deterministic `capture-handoff-evidence` screenshots.
  - Live profile-parity, `TEST-PERF`, live SRAM, and screenshot checks require built release ROMs/ELFs under `build/projects/restoration-of-grado/`.
