# Restoration of Grado M7: Supports, Paired Endings & Release Polish (`#335`)

This milestone completes **Restoration of Grado** (`#311`, GitHub Project #4) by implementing all **44 reciprocal C/B/A support chains** (**132 trilingual conversations**), all **44 paired-ending overlays** + **26 solo endings**, strict §1 canon-compatibility & reserved-slot enforcement, and full trilingual pixel-probe qualification across `en`, `ja`, and `zh-Hans`.

## Scope & Architecture

- **Generated Support Graph (`data/supports.json`, `fe8.supports.v1`):**
  - Replaces stock FE8 support tables via `FE8_PROJECT_REPLACE += supports chapterbundle` (`project.mk`).
  - Covers all **26** playable Grado characters: Core 5 (`Amelia`, `Duessel`, `Knoll`, `Cormag`, `Natasha`) with exact degree **5**, and Original 8 + Returning 13 with exact degree **3** -> **88 directed edges = 44 exact reciprocal pairs**.
  - `data/build_grado_characters.py` binds `supportData` strictly to those 26 playable characters and strips stale vanilla `supportData` from all other 230 character rows.
- **Support Talk List (`providers/data_event_trigger.c`):**
  - Replaces `gSupportTalkList[]` with all **44** adopted `SUP-001`..`SUP-051` entries (132 C/B/A message IDs).
- **Paired & Solo Ending Overlay (`providers/ending_details.c`, `include/grado_ending_rules.h`):**
  - Replaces `gCharacterEndings_Eirika[]`, `gCharacterEndings_Ephraim[]`, `gCharacterEndingTitleLut[]`, `gCharacterEndingDefeatLut[]`, `GetPidTitleTextId`, `GetPidDefeatType`, `GetPidDefeatedEndingString`, `EndingBattleInitText`, `DoesUnitHavePairedEnding`, and `LoadNextCharacterEnding`.
  - Overlays all **44** paired endings (+ **7** state-dependent variants) and **26** solo endings (+ **24** state-dependent/retirement variants + **21** permanent-death epitaphs) from the reviewed `#324` corpus cleanly on top of all **4** parallel national endings without introducing any hidden true ending.
  - Binds Grado's defeat/retirement resolver so all 4 retired core characters (`Duessel`, `Natasha`, `Knoll`, `Cormag`) always receive wounded-retirement survivor text while permanently dead non-core units (including `Rein` and `L'Arachel`) receive permanent-death text plus their `#324` epitaphs.
  - Disqualifies paired endings whenever either partner died (`US_DEAD`) or retired under the 4-axis core retirement state (`GRADO_STATE_RETREAT_DUESSEL/NATASHA/KNOLL/CORMAG != 0`), falling back cleanly to the surviving partner's solo ending.
- **Canon & Reserved-ID Policy (`data/support_policy.json`):**
  - Returning-character pairs remain strictly platonic/professional; restrained romantic ambiguity is scoped exclusively to original×original **`SUP-033`** (`Rein` × `Reva`).
  - Reserved IDs (`SUP-004`, `SUP-005`, `SUP-018`, `SUP-021`, `SUP-022`, `SUP-035`, `SUP-045`) remain unassigned and excluded.

## Tester-Facing Case (`TC-GRADO-M7-001`)

Validate M7 44-Pair Supports, Paired-Ending Overlays & Trilingual Textbox Fit:

- **Case ID:** `TC-GRADO-M7-001` (Issue `#335`, Umbrella `#311`)
- **Supported profiles:** `FE8_PROJECT=restoration-of-grado` `FE8_PROJECT_PROFILE=primary` (`en,ja,zh-Hans`, 32 MiB) and `FE8_PROJECT_PROFILE=reference` (16 MiB negative control).
- **Prerequisites & clean state:** Clean repository build of `primary` and `reference` profiles; no persistent SRAM required.
- **Exact steps:**
  1. Run `python3 examples/restoration-of-grado/m7/verify_m7_slice.py check-all`.
  2. Run `python3 -m unittest scripts.localization.game_catalog.tests.test_grado_m7_supports_endings -v`.
  3. Build both `primary` (32 MiB) and `reference` (16 MiB) release ROMs via `make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=<profile>` and verify headless `libmGBA` boot.
- **Observable expected results:**
  - **`TEST-SUPPORT-ALL`:** All 26 playable owners have exact degree (Core 5: 5; others: 3), 44 reciprocal pairs (88 edges), 132 distinct C/B/A conversations, 44 paired + 26 solo endings, and 0 stale support links on all 230 non-playable rows.
  - **`TEST-SUPPORT-POLICY`:** Active A-rank alive pairs resolve paired endings across all 4 parallel national endings; only `SUP-033` carries romantic ambiguity; zero romantic phrasing appears in the other 43 pairs.
  - **`TEST-SUPPORT-RESERVED`:** All 7 reserved `SUP-*` IDs and forbidden canon-overwriting pairs are absent from `supports.json`, `gSupportTalkList`, and `gCharacterEndings_*`.
  - **`TEST-SUPPORT-TEXTBOX`:** All 807 trilingual segments (2,421 records) pass native C pixel render probes (`max_measured_px <= 240`) with 100% `#326` CJK glyph coverage and zero locale leakage.
- **Negative controls:**
  - `reference` profile inherits stock FE8 supports and endings (`FE8_PROJECT_REPLACE := code` only) and boots cleanly as 16 MiB.
  - Partner `US_DEAD`, B-rank-only support, and each of the 4 core retirement states (`GRADO_STATE_RETREAT_* != 0` without `US_DEAD`) all disqualify paired endings and fall back to solo endings.
- **Dependencies & conflicts:** Depends on M6 (`#334`) and framework modules `supports` + `chapterbundle`; no new core compile flags or save-format changes (keeps schema v1, epoch `256`).
- **Automation mapping:** Automated end-to-end by `examples/restoration-of-grado/m7/verify_m7_slice.py`, `examples/restoration-of-grado/m7/test_m7_supports_endings.c`, and `scripts/localization/game_catalog/tests/test_grado_m7_supports_endings.py`.
- **Known limitations:** Covers the 26-character adopted M7 support graph; reserved `SUP-*` slots remain intentionally empty unless an explicit future design decision activates them.
