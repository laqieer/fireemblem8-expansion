# Restoration of Grado M12: Release-Candidate Packaging & Regression (`#340`)

Tracks [issue #340](https://github.com/laqieer/fireemblem8-expansion/issues/340)
(`TC-GRADO-M12-001`, umbrella `#311`), qualifying the **Restoration of Grado**
release-candidate patch-only package (`FE8_PROJECT=restoration-of-grado`,
`FE8_PROJECT_PROFILE=primary`, single trilingual 32 MiB release ROM) and its
final automated regression suite across all four tester-facing M12 contracts:
**`TEST-COPYRIGHT-PACKAGING`**, **`TEST-REGRESSION-SUITE`**,
**`TEST-ROM-SPACE`**, and **`TEST-SAVE-COMPAT`**.

> **Honest Real-FE8U Qualification & Beta Manual-Testing Boundaries (Not Bypassed):**
> - **Automated RC Checks vs Manual Hold (`automated_rc_checks_passed` vs `rc_qualified`):**
>   `verify_m12_slice.py check-all` sets `"automated_rc_checks_passed": true`
>   (`release_qualification_status: rc-automated-qualified-pending-beta-manual-hardware-av-ux`)
>   **only** after an actual clean 16 MiB FE8U rev-0 base ROM roundtrip
>   succeeds (`real_fe8u_base_package.tested == true` and
>   `real_fe8u_base_package.status == "ok"`). Because physical GBA/flashcart
>   and subjective human visual/audio/UX criteria remain open until accepted
>   owner-recorded evidence exists for the exact artifact, `check-all` preserves
>   `"rc_qualified": false`, `"manual_criteria_verified": false`,
>   `"status": "pending_manual_hardware_av_ux"`,
>   `"hold_reasons": ["open_manual_hardware_and_av_ux_criteria"]`, and CLI exit
>   code `2` (unless `--allow-pending-holds` is passed solely for automated
>   inspection). When no clean FE8U rev-0 base ROM is available locally or in CI,
>   `check-all` still executes the deterministic synthetic 16 MiB base control
>   (`synthetic_ci_control.passed == true`) for host/CI coverage, while reporting
>   `"automated_rc_checks_passed": false`, `"rc_qualified": false`,
>   `"status": "pending_real_fe8u_base"`, and
>   `"hold_reasons": ["missing_clean_fe8u_base_rom", "open_manual_hardware_and_av_ux_criteria"]`.
>   An explicitly supplied `--base-rom` is validated fail-closed with a
>   sanitized error (never falling back to automatic discovery or synthetic
>   `status: ok`).
> - **Automated Coverage:**
>   Proves byte-for-byte deterministic builds across independent
>   `MODERN_BUILD_ROOT` directories, ELF-to-ROM `PT_LOAD` binding, independent
>   release/AAPCS `ExpansionMetadata` identity verification (`config_preset == "release"`,
>   `abi == "aapcs"`, authoritative `config_fingerprint`), BPS patch creation
>   and exact roundtrip via `scripts/modernize/bps_patch.py` and
>   `scripts/modernize/patch_release.py`, strict 5-file package allowlist,
>   deterministic `README.md` rendering parity, copyright/secret/artifact
>   guards, `TEST-ROM-SPACE`, `TEST-SAVE-COMPAT` (epoch `256`), and full live
>   ARM7TDMI `libmGBA` gameplay, 4-direction ending, and SRAM regressions
>   directly on the roundtripped patched ROM (wired into the artifact-producing
>   `build` CI job with `GRADO_M12_REQUIRE_ARTIFACTS=1`).
> - **Unresolved Beta Manual Criteria Explicitly Preserved:**
>   1. **Physical GBA hardware / flashcart verification** (real-hardware boot,
>      SRAM battery persistence, and real-hardware timing).
>   2. **Subjective human visual, portrait, audio/BGM mixing, pacing, and UX
>      judgment** (`visual`/`audio`/`ux` manual eligibility).
>   Both remain explicitly open (`bypassed: false`, `recorded_by_owner: false`)
>   under [`.github/manual-testing-handoff.json`](../../../.github/manual-testing-handoff.json)
>   (`waiting-for-manual-testing`) unless recorded by `@laqieer`.
> - **Linguistic QA Provenance (`#534`):** Full-corpus `TEST-I18N-LQA`
>   (`1,003 × 3 = 3,009` strings, `S1 = 0, S2 = 0`) remains
>   `#534`-authorized autonomous AI linguistic acceptance and is explicitly
>   distinct from human native-speaker review (`human_native_lqa_claimed: false`).

## Release Profile Decision (`contingency_required: false`)

M11 (`#339`) and M12 ELF/ROM measurements prove the single trilingual 32 MiB
**`primary`** profile (`en,ja,zh-Hans`; default `en`; title `GRADO RESTOR`;
schema v1 `EXPANSION_SAVE_COMPAT_EPOCH=256`; `4,417` `gMsgTable` entries)
retains **`14,179,792` bytes (`13.52 MiB`)** free in the upper `.locale_data`
bank and **`254,116` bytes (`248.16 KiB`)** free in lower floating ROM.
Therefore **`contingency_required: false`**: one single trilingual `primary`
BPS patch is qualified as the RC distribution artifact (the three bilingual/EN
backup profiles remain verified in M11 as retained fallback insurance).

## Packaging Architecture & Copyright Controls (`TEST-COPYRIGHT-PACKAGING`)

M12 reuses the repository's existing packaging and governance engines with zero
duplicate patching engines:

- **BPS producer/applier:** `scripts/modernize/bps_patch.py`
  (`stdlib-bps-source-target-read-v1`)
- **Base-ROM & canonical JSON validator:** `scripts/modernize/patch_release.py`
  (`FE8U_REV0` contract: `16,777,216` B, SHA-256
  `638cda9d9b72657220fbf7e7a500cd3b64d9686c36e8a56fca69d26d13886f2f`, SHA-1
  `c25b145e37456171ada4b0d440bf88a19f4d509f`, header `FIREEMBLEM2E` / `BE8E` /
  maker `01` / fixed `0x96` / rev `0` / checksum `0x9D`)
- **ROM header & embedded metadata validator:** `scripts/modernize/verify_rom_header.py`
- **Tracked Git & binary-magic guards:** `scripts/artifact_guard.py` and
  `scripts/release_rehearsal/source_guard.py`

### Allowed RC Package Contents (Exact 5-File Allowlist)

No `.gba` ROM, GBA BIOS, `.elf`, `.sav`/`.srm`, savestate, private base URL,
private workstation path, or credential may ever enter the package or Git.
Every staged RC package directory contains **strictly** these five regular
files:

| File | Purpose & Verification |
| --- | --- |
| `restoration-of-grado-primary-trilingual-aapcs.bps` | Deterministic `BPS1` patch (`stdlib-bps-source-target-read-v1`); verified byte-for-byte via `bps_patch.apply_patch(...)` |
| `manifest.json` | Canonical JSON binding `profile`, `locales`, `default_locale`, `rom_size_bytes`, `save_compat_epoch`, `msg_count`, `contingency_required`, `patch_sha256`, `target_rom_sha256`, `base_rom_sha256`, `git_commit`, `embedded_metadata`, `allowed_files`, and `beta_manual_criteria_status` |
| `README.md` | Player patch-application guide and byte-identical build-from-source instructions |
| `NOTICES.md` | Verbatim copy of [`../NOTICES.md`](../NOTICES.md) covering FEHRR-first + FEBuilderGBA/Noto CJK font provenance (`#326`), `#534`-authorized AI-assisted portraits & AI LQA, and explicit non-claims |
| `SHA256SUMS.txt` | Sorted SHA-256 checksums covering the other four package files |

### Reproducible Source Build & Local Patch Application

```bash
# 1. Build host tools and the byte-identical primary 32 MiB release ROM from source
make -f make_tools.mk -j$(nproc)
make expansion-modern-rom \
  FE8_PROJECT=restoration-of-grado \
  FE8_PROJECT_PROFILE=primary \
  MODERN_CONFIG=release \
  MODERN_ABI=aapcs -j$(nproc)

# 2. Build the 16 MiB reference isolation control
make expansion-modern-rom \
  FE8_PROJECT=restoration-of-grado \
  FE8_PROJECT_PROFILE=reference \
  MODERN_CONFIG=release \
  MODERN_ABI=aapcs -j$(nproc)

# 3. Locally apply a staged .bps patch against an independently obtained legal FE8U rev-0 image
sha256sum -c SHA256SUMS.txt
python3 -m scripts.modernize.bps_patch apply \
  --source /path/to/legal-fe8u-rev0.gba \
  --patch restoration-of-grado-primary-trilingual-aapcs.bps \
  --output /path/to/restoration-of-grado-primary.gba
```

When a legal local FE8U rev-0 base ROM is supplied explicitly via
`--base-rom`, `verify_m12_slice.py` validates that exact file fail-closed
(exists, regular non-symlink file, exact 16 MiB size, exact FE8U rev-0
SHA-256/header contract) and immediately raises a sanitized error if invalid,
never falling back to automatic discovery or synthetic-only success. Silent
fallback applies strictly to automatic discovery (`PATCH_BASE_ROM` /
`baserom.gba`) when `--base-rom` is omitted. Automated unit tests and CI
without `baserom.gba` always execute the exact same `bps_patch` /
`patch_release` staging and byte-exact roundtrip deterministically against a
synthetic 16 MiB FE8U-header base image (`synthetic_ci_control.passed == true`,
yielding a `33,680,537`-byte synthetic-control `.bps` that reconstructs the
`33,554,432`-byte `primary` ROM bit-for-bit), while `check-all` honestly
holds `"rc_qualified": false` (`"status": "pending_real_fe8u_base"`,
`"hold_reasons": ["missing_clean_fe8u_base_rom", "open_manual_hardware_and_av_ux_criteria"]`)
until a real FE8U rev-0 roundtrip succeeds (`"automated_rc_checks_passed": true`,
`"status": "pending_manual_hardware_av_ux"`, `"rc_qualified": false`) and
accepted owner-recorded manual hardware/AV/UX evidence exists for the exact
artifact.

## Measured Reproducibility, `TEST-ROM-SPACE` & `TEST-SAVE-COMPAT` Evidence

### Byte-Exact Reproducibility (`check-repro --two-fresh-roots`)

Building `primary` cleanly into two independent fresh `MODERN_BUILD_ROOT`
directories produced byte-identical 32 MiB ROMs with independently verified
ELF `PT_LOAD` `PROGBITS` section binding (each paired ELF's loadable bytes
match its ROM verbatim; full ELF files are not compared byte-for-byte because
non-loadable debug/path metadata encodes each independent `MODERN_BUILD_ROOT`):

- **ROM A == ROM B (`33,554,432` B):** byte-identical (`byte_identical: true`,
  both matching the default `primary` build)
- **ELF `PT_LOAD` binding:** `1` ROM `PT_LOAD` segment, `2` `PROGBITS`
  sections (`ROM` + `.locale_data`), `19,374,384` `PROGBITS` bytes bound
  verbatim plus `256` B `--gap-fill=0xff` inter-section gap (`19,374,640` B
  total ELF binary span), exempting **only** the exact post-`objcopy` bytes
  rewritten by `scripts/modernize/finalize_rom_header.py` (`[0xA0, 0xB2)`
  title/game/maker and `[0xBC, 0xBE)` revision/checksum) so unchanged header
  bytes `[0xB2, 0xBC)` are compared byte-for-byte against the ELF, and
  `verify_rom_header` binds `expected_revision` to `ident.rom_revision` /
  `auth_meta["rom_revision"]`.
- **Compiled Save Epoch:** `gGradoCompiledSaveCompatEpoch == 256` read
  directly from ROM bytes in both builds.

### Measured `TEST-ROM-SPACE` & Capacity Budgets (`primary` vs `reference`)

| Metric | `primary` (32 MiB RC) | `reference` (16 MiB Control) | Floor / Requirement |
| --- | ---: | ---: | ---: |
| ROM Size | `33,554,432 B` (`32 MiB`) | `16,777,216 B` (`16 MiB`) | Exact profile contract |
| Compiled `gGradoCompiledSaveCompatEpoch` | `256` | `256` | `== 256` (fail-closed) |
| `MSG_COUNT` (`gMsgTable` entries) | `4,417` | `3,414` | `>= 4,417` (`primary`) |
| Lower Floating End / Headroom | `0x08BC1F5C` / `254,116 B` | `0x08B38BAC` / `816,212 B` | `>= 131,072 B` (`128 KiB`) |
| Upper `.locale_data` Used / Headroom | `2,597,424 B` / `14,179,792 B` | `0 B` / `0 B` | `>= 6 MiB` free (`primary`) |
| EWRAM Used / Headroom | `260,732 B` / `1,412 B` | `259,088 B` / `3,056 B` | `> 0 B` |
| IWRAM Used / Static Stack Headroom | `27,888 B` / `4,368 B` | `26,608 B` / `5,648 B` | `>= 4,096 B` |
| Saved Units (Blue / Red / Green) | `51` / `50` / `10` | `51` / `50` / `10` | Peaks `26` / `27` / `6` |
| Saved World-Map (Nodes / Paths / Units) | `29` / `32` / `7` | `29` / `32` / `7` | Peaks `22` / `21` / `1` |
| Saved Flags (Permanent / Chapter) | `25 B` / `7 B` | `25 B` / `7 B` | Peaks `25 B` / `5 B` |

### Integrated Patched-ROM `TEST-REGRESSION-SUITE` & Live SRAM `TEST-SAVE-COMPAT`

Executed directly on the **BPS-roundtripped patched `primary` ROM** in live
ARM7TDMI `libmGBA`:

- **Live Boot (`TEST-COPYRIGHT-PACKAGING`):** Patched ROM boots cleanly with
  monotonic `gGameClock` (`+240` ticks / 240 frames) and activates
  `ProcScr_ExpansionLanguageSelector` on unset SRAM.
- **`CH-00` Trilingual New Game (`en` / `ja` / `zh-Hans`):** All 3 locales
  boot live into `CH-00` Turn 1 (`16×12` map, 3 active blue squad units,
  `sCurrentLocale == sActiveMsgLocale == loc_id`, valid decoded `sMsgString`).
- **Mid-Campaign Checkpoints:** `CH-08` Vendor enabled (`14,500G`), `CH-15`
  Chest `(14,2)` dispatch (`30,800G → 32,000G`), and `CH-16` localized title
  banner (`"The Sout"` / `"The Southern Fissure"`, locking out the vanilla
  `0x4C` Narube River regression).
- **Endgame & All 4 Parallel Directions:** `CH-18` Turn 9 → Turn 10 →
  `FourWayPrompt` (`CENTRAL`) → `MNC2` → `CH-18X` (`40,800G`), plus
  `CH-FINAL → MNC4 → StartCharacterEndings` across all four directions:
  - `CENTRAL` (`0x02`, paired `Amelia × Duessel` A-rank card `idx=0`)
  - `AUTONOMY` (`0x04`, Duessel retired → solo card fallback `idx=44`)
  - `FOREIGN` (`0x08`, Knoll retired → solo card `idx=44`)
  - `RECKONING` (`0x10`, Cormag + Natasha retired → solo card `idx=44`)
- **Live Patched-ROM SRAM (`TEST-SAVE-COMPAT`):** Valid epoch-256 `CH-16`
  Suspend/Resume restores exact chapter (`17`), turn (`3`), and gold
  (`32,800G`); out-of-epoch (`compat_epoch = 2`, `22,222G`) and corrupt
  multi-bit `STATE-DIRECTION` (`flags 166 + 167`, `33,333G`) both fail closed
  with `observed_live_gold == 0`.
- **Live Patched-ROM `TEST-PERF` (M11 Dense-Scene VBlank & Stack Watermark):**
  Reuses M11's live ARM7TDMI `libmGBA` `TEST-PERF` verifier directly against the
  BPS-roundtripped `primary` ROM and ELF (`CH-00`, `CH-04`, `CH-13`, `CH-16`,
  `CH-17`, and `CH-FINAL` idle + heavy reinforcement/AI/evacuation/quake
  workloads), verifying `completed_main_loops`, zero VBlank stalls, and live
  4-byte `0xA55AA55A` IWRAM stack canary + SP headroom (`>= 1,024 B`) bound to
  the exact roundtripped primary ROM SHA-256 before `check-regression` or
  `check-all` succeeds.
- **Executed Retained Milestone Regressions (Zero File-Existence Proxies):**
  Every retained artifact-dependent milestone regression that skips on the
  artifact-less localization worker is executed directly against the
  BPS-roundtripped `primary` RC ROM and its `PT_LOAD`-bound ELF and recorded
  in `executed_retained_regressions` (bound to `patched_rom_sha256`,
  `passed: true`, exact function identifier, elapsed time, and assertions):
  - **M1:** Live `m1.check_ch02_emulator` (blank-SRAM `CH-00 → CH-01 → CH-02
    Prep` + cold-boot Prep reload idempotency + localized Intro/SaveMenu title
    VRAM + all 3 `CH-02` legitimacy choice branches `central`/`council`/`local`
    with `START`-skip/held-`A`/cancel-back + live Natasha retirement with target
    Suspend/Resume + Drus defeat & Seize `(14,1)` → `CH-03`) and linked ROM
    `gProcScr_SALLYCURSOR` → `InitPrepScreenCursorPosition` binding.
  - **M2:** Live `m2.check_m2_emulator` (zero-SRAM-patch `CH-00 → CH-01 → CH-02
    → CH-03 → CH-04 → CH-05`, localized `CH-01`/`CH-03`/`CH-04` title VRAM,
    `CH-03` Banner capture / Faction Switch `WYVERN_KEPT=3` / Baldric withdrawal
    / Suspend-Resume, `CH-04` autonomous Green `AI_B_0C` civilian escape via
    `AiEscapeAction` / Suspend-Resume → `GRADO_CHAPTER_CH05`) and linked ROM
    `CpPerform_PerformAction` → `AiEscapeAction` binding.
  - **M3:** Live `m3.check_m3_emulator` (`CH-06` `CHOICE-RENAIS` → `CH-07` and
    `CH-08` `CHOICE-SALTROAD` → `CH-09` `16×12`, proving `START`-skip blocking,
    held-`A` rejection on 3-way & confirm menus, `B`-blocked on 3-way menu,
    `B`-cancel leaving state unset, visible menu tilemap/framebuffer checks, and
    fresh-`A` confirmation + `MNC2` transition).
  - **M4:** Live `m4.check_m4_emulator` (blank-SRAM `CH-00 → CH-01` progression
    + ROM `gCharacterData` NPC names + all 7 crisis-arc live scenarios: `CH-09`
    depot recapture & Natasha combat-retirement negative control, `CH-10` Weiss
    withdrawal / `CHOICE-TRUTH` & all-witnesses-lost collapse control, `CH-11`
    Prep reload / post-Prep Renais subsidy / Suspend-Resume / grain wagon Rescue
    + Canto / blocked-Seize control / `CHOICE-RATION` → `CH-12` with `5,000G`
    persisted, and `CH-12` Saleh+Ewan join / Turn-3 & Turn-6 phantom summons /
    Knoll combat-retirement control).
  - **M5:** Live `m5.check_m5_emulator` (`CH-13` Baldric Spear B-rank equipability
    with ROM C-rank preserved; `CH-15` dual-choice skip/held-A/B-cancel/confirm &
    `MED=REFUSE` shop close).
  - **M6:** Live `m6.check_m6_emulator` (`CH-17` live boot; target-written `CH-18`
    Suspend → cold-boot Resume → `CHOICE-CONSTITUTION` skip/held-A/B-cancel/
    `RECKONING` → `CH-18X`; `CH-FINAL` `BOSS-DREAM` / `FEAT-DREAM-READ` / `MNC4`
    → `ProcScr_EndingCredits`).
  - **M7:** Live `m7.check_rom_symbols` (29 ELF symbols, disassembly bindings,
    zero `GradoNative_*` aliases, 26-entry `gCharacterEndingDefeatLut`).
  - **M8:** Live `m8.check_m8_emulator` (4 national endings, missing-direction
    `FourWayPrompt` reopening to `FOREIGN`, `EXILED` recovery with zero Silver
    Lance replay, trilingual `en`/`ja`/`zh-Hans` `CH-FINAL` endings).
  - **M9:** Live `m9.check_m9_emulator` (Easy/Normal/Hard enemy scaling on
    `CH-00`/`CH-13`, `CH-02`/`CH-09`/`CH-15` shop gating, no-grind `CH-07` clear
    → `MNC2` → `CH-08`, Master Seal / Knight Crest promotions + negative controls).
  - **M10:** Live `CH-05 → CH-05X` Seize `MNC2` and `CH-18X → CH-FINAL` `MNC2`
    transitions, `m10.check_m10_profiles_and_budgets`, and explicit 1-to-1
    mapping of remaining Alpha emulator stages to M12 Stages 1–3 + M8.
  - **M11:** Live `m11.check_m11_emulator_perf_and_save` (`TEST-PERF` dense
    scenes + live target-ROM `CH-02` `TEST-SKIP-SAFE` + live SRAM
    `TEST-SAVE-COMPAT`, `include_backup_profiles=False`).
  - **Host M8–M11 Chain:** M11 `TEST-I18N-LQA` (`3,009` strings, `S1=0/S2=0`),
    M11 `TEST-TEXT-CJK-GLYPHS` (`0` missing glyphs, `3,009` native C render
    probes, `max 231 px <= 240 px`), M11 native Beta QA (`22/22` skip-safe
    chapters, `10/10` choice locks, `7/7` save checks, `20/20` adversarial
    mandatory chapters, `6/6` AI transitions, `36/36` `MapChange` entries), M10
    integrated assets (`22` maps, `27` portraits, `44` reciprocal supports, `74`
    endings), M9 economy (`22` chapters, `7` shops, `26` roster, `9` tradeoff
    families), and M8 exhaustive state-space (`78,732` combinations, `14`
    overlay domains).

## Negative Controls Verified

| Control | Contract | Expected Fail-Closed Outcome |
| --- | --- | --- |
| 1-byte `.bps` flip | `TEST-COPYRIGHT-PACKAGING` | `bps_patch.BpsError: BPS patch checksum mismatch` |
| Wrong base ROM (1-byte flip) | `TEST-COPYRIGHT-PACKAGING` | `bps_patch.BpsError: BPS source checksum mismatch` |
| Inject `.gba` file into staged package | `TEST-COPYRIGHT-PACKAGING` | Rejected (`forbidden artifact extension`) |
| Inject `.bios` file into staged package | `TEST-COPYRIGHT-PACKAGING` | Rejected (`forbidden artifact extension`) |
| Inject secret token into `README.md` (with updated `SHA256SUMS.txt`) | `TEST-COPYRIGHT-PACKAGING` | Rejected (`forbidden content (github_pat_classic)`) |
| Embed nonempty BPS metadata (`create_patch(..., metadata=...)`) with refreshed `manifest.json`, `README.md`, and `SHA256SUMS.txt` | `TEST-COPYRIGHT-PACKAGING` | Rejected immediately during BPS1 header parse (`nonempty BPS metadata rejected`) |
| Tiny valid-CRC32 BPS patch declaring oversized `target_size = 1 GiB` (`TargetCopy` expansion bomb) or wrong `source_size` | `TEST-COPYRIGHT-PACKAGING` | Rejected instantaneously in `_verify_bps_header` BEFORE `bps_patch.apply_patch` runs (zero expansion / zero OOM) |
| Checksum-valid ROM header with `revision = 1` while embedded `ExpansionMetadata` declares `rom_revision = 0` | `TEST-COPYRIGHT-PACKAGING` / Reproducible Build / `TEST-ROM-SPACE` | Rejected by `stage_m12_rc_package`, `verify_m12_rc_package`, `check_m12_reproducible_build`, and `check_m12_rom_space_and_save_compat` |
| Flip unchanged GBA header byte `0xB3` and recompute header checksum `0xBD` (`verify_rom_header` passes) | Reproducible Build (`PT_LOAD` binding) | Rejected by `_verify_elf_pt_load_rom_binding` because `[0xB2, 0xBC)` is compared verbatim against ELF |
| Missing, failed, or stale-SHA entry in `executed_retained_regressions` | `TEST-REGRESSION-SUITE` | Rejected (`_validate_executed_retained_regressions` binds every required retained milestone execution to exact primary ROM SHA-256) |
| Character-ending pointer is `NULL`, misaligned, `CHARACTER_ENDING_NONE` sentinel (`70`), or wrong card index | `TEST-REGRESSION-SUITE` | Rejected (`_verify_character_ending_card_pointer` enforces exact index `0` paired / `44` solo) |
| Missing, failed, or stale-SHA `test_perf` evidence in `check-all` | `TEST-PERF` / `TEST-REGRESSION-SUITE` | Rejected (`verify_m12_cross_check_rom_hashes` requires live `TEST-PERF` bound to exact primary ROM SHA-256) |
| Replace `README.md` with empty or unrelated text (with updated `SHA256SUMS.txt`) | `TEST-COPYRIGHT-PACKAGING` | Rejected (`staged README.md does not match deterministic RC package README renderer`) |
| Debug ROM or wrong `config_fingerprint` ROM whose metadata is copied verbatim into `manifest.embedded_metadata` (with matching `README.md` & `SHA256SUMS.txt`) | `TEST-COPYRIGHT-PACKAGING` | Rejected independently of manifest by both `stage_m12_rc_package` (even with `expected_metadata=None`) and standalone `verify_m12_rc_package` |
| Explicit `--base-rom` pointing to missing, unreadable, wrong-size/corrupted, or wrong-revision 16 MiB image | `TEST-COPYRIGHT-PACKAGING` | Immediately raises unchained sanitized `M12VerificationError` (`from None`) and CLI exits `1` with `ERROR: ...` only on stderr (no traceback, no path/byte leak, no fallback) |
| `check-all` without a real clean FE8U rev-0 base ROM | `TEST-COPYRIGHT-PACKAGING` | Synthetic CI control passes (`synthetic_ci_control.passed == true`), while automated RC qualification and manual holds stay blocked (`automated_rc_checks_passed: false`, `rc_qualified: false`, `status: "pending_real_fe8u_base"`, `hold_reasons: ["missing_clean_fe8u_base_rom", "open_manual_hardware_and_av_ux_criteria"]`, CLI exit `2`) |
| `check-all` with a real clean FE8U rev-0 base ROM while manual hardware/AV/UX criteria remain open | `TEST-COPYRIGHT-PACKAGING` / `TEST-REGRESSION-SUITE` | Automated RC checks pass (`automated_rc_checks_passed: true`), while manual hold remains active (`manual_criteria_verified: false`, `rc_qualified: false`, `status: "pending_manual_hardware_av_ux"`, `hold_reasons: ["open_manual_hardware_and_av_ux_criteria"]`, CLI exit `2`) |
| Older or mismatched embedded `build_commit` in target ROM | `TEST-COPYRIGHT-PACKAGING` | Rejected before BPS creation (`embedded build_commit=... does not match package git_commit`) |
| Cleared `manifest.embedded_metadata` (`{}`) or unrelated `manifest.git_commit` (with updated `SHA256SUMS.txt`) | `TEST-COPYRIGHT-PACKAGING` | Rejected during package audit (`manifest.embedded_metadata` / `build_commit` mismatch vs reconstructed ROM) |
| Tampered `manifest.beta_manual_criteria_status` (`recorded_by_owner: true`, non-bool `0`, `open_manual_criteria: []` or omitted criterion, with updated `SHA256SUMS.txt`) | `TEST-COPYRIGHT-PACKAGING` | Rejected during package audit (`verify_m12_rc_package` enforces exact declared manual-testing boundary) |
| Missing primary ELF when live boot verification is enabled (`check-packaging` default) | `TEST-COPYRIGHT-PACKAGING` | Fails closed (`missing primary ELF required for patched ROM live boot verification`) |
| Stage `.gba` (GBA header magic) & `.bps` in disposable Git repo | `TEST-COPYRIGHT-PACKAGING` | `scripts/artifact_guard.py --index` exits `1` with extension + magic findings |
| 1-byte ROM drift across builds / `PT_LOAD` ROM tamper / stale default build vs `--two-fresh-roots` in `check-all` | Reproducible Build | Rejected (`reproducible build mismatch` / `PT_LOAD section ... disagrees with ELF` / `check-all ROM hash mismatch`) |
| Mutated `gGradoCompiledSaveCompatEpoch` in ROM bytes | `TEST-SAVE-COMPAT` | Rejected (`gGradoCompiledSaveCompatEpoch=2 != expected 256`) |
| Out-of-epoch (`2`) & corrupt multi-bit (`166+167`) SRAM on patched ROM | `TEST-SAVE-COMPAT` | Rejected live on ARM7TDMI (`observed_live_gold == 0`) |
| Missing primary/reference ROM or ELF (including default paths in standalone `check-regression`) | All contracts | Fails closed (`M12VerificationError`; `check-regression` unconditionally requires both reference artifacts and runs `check_m10_profiles_and_budgets`) |

## Verification Commands

```bash
# Run complete M12 RC qualification checks (including two fresh MODERN_BUILD_ROOT builds;
# supply --base-rom /path/to/legal-fe8u-rev0.gba for automated_rc_checks_passed=true,
# or pass --allow-pending-holds for automated inspection while manual holds remain open)
python3 examples/restoration-of-grado/m12/verify_m12_slice.py check-all --two-fresh-roots --base-rom /path/to/legal-fe8u-rev0.gba

# Run M12 unittest suite (GRADO_M12_REQUIRE_ARTIFACTS=1 fails closed if ROM/ELF/libmGBA are missing;
# executed in the artifact-producing `build` CI job)
GRADO_M12_REQUIRE_ARTIFACTS=1 python3 -m unittest scripts.localization.game_catalog.tests.test_grado_m12_rc_packaging -v

# Run all Grado suites, patch-release workflow tests, doc checker, and tracked-artifact guard
python3 -m unittest discover -s scripts/localization/game_catalog/tests -p 'test_grado_*.py' -v
python3 -m unittest tests.workflows.test_patch_release_workflow -v
python3 scripts/check_docs.py --check
python3 -m unittest discover -s scripts/artifact_guard_tests -p 'test_*.py' -v
```

## Tester-Facing Case (`TC-GRADO-M12-001`)

- **Case ID:** `TC-GRADO-M12-001` (Issue `#340`, Umbrella `#311`, Authorization `#534`)
- **Tester-facing contract mapping:** `TEST-COPYRIGHT-PACKAGING`, `TEST-REGRESSION-SUITE`, `TEST-ROM-SPACE`, `TEST-SAVE-COMPAT`.
- **Supported profiles:** `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary` (single trilingual 32 MiB RC, `en,ja,zh-Hans`, default `en`, schema v1 epoch `256`, `contingency_required=false`); negative controls `FE8_PROJECT_PROFILE=reference` (16 MiB) and `FE8_PROJECT=default`.
- **Prerequisites & clean state:** Clean checkout with modern `arm-none-eabi` toolchain, initialized `mgfembp` submodule, built host tools (`make -f make_tools.mk`), host `gcc`, and headless `libmGBA`; optional local legal FE8U rev-0 base ROM (never committed or logged); CI runs deterministically with a synthetic 16 MiB base image.
- **Exact steps:**
  1. Build `primary` (32 MiB) and `reference` (16 MiB) release ROMs cleanly.
  2. Run `python3 examples/restoration-of-grado/m12/verify_m12_slice.py check-repro --two-fresh-roots` to build `primary` into two independent fresh `MODERN_BUILD_ROOT` directories and verify byte-exact SHA-256 equality, ELF `PT_LOAD` binding, embedded metadata, epoch `256`, and 1-byte drift/tamper negative controls.
  3. Run `python3 examples/restoration-of-grado/m12/verify_m12_slice.py check-packaging` to stage and audit the 5-file RC package via `scripts/modernize/bps_patch.py` and `scripts/modernize/patch_release.py`, boot the roundtripped patched ROM live on `libmGBA`, verify `NOTICES.md`, and run all four fail-closed packaging/copyright/`artifact_guard` negative controls.
  4. Run `python3 examples/restoration-of-grado/m12/verify_m12_slice.py check-space-save` to inspect real `primary` & `reference` ELF/ROM symbols, `PT_LOAD` binding, direct ROM epoch `256`, saved-unit/world-map capacities, mutated-epoch negative control, and live patched-ROM SRAM `TEST-SAVE-COMPAT`.
  5. Run `python3 examples/restoration-of-grado/m12/verify_m12_slice.py check-regression` to run the full live ARM7TDMI patched-ROM regression (`CH-00` trilingual, mid-campaign shop/chest/`CH-16` title, `CH-18` choice, all 4 parallel `CH-FINAL` endings, live SRAM) and M0B–M11 zero-regression cross-validation.
  6. Run `python3 -m unittest scripts.localization.game_catalog.tests.test_grado_m12_rc_packaging -v`, all `test_grado_*.py` suites, `tests.workflows.test_patch_release_workflow`, `scripts/check_docs.py --check`, and `scripts/artifact_guard_tests`.
- **Observable expected results:**
  - Independent `MODERN_BUILD_ROOT` builds match byte-for-byte with verified ELF `PT_LOAD` `PROGBITS` binding and `gGradoCompiledSaveCompatEpoch == 256`.
  - RC package contains strictly the 5 allowlisted files, reconstructs `primary` byte-for-byte via `bps_patch.apply_patch`, boots cleanly on `libmGBA`, and rejects all corrupted/wrong-base/forbidden-file/secret/git-artifact negative controls.
  - `TEST-ROM-SPACE` confirms `254,116 B` lower floating headroom, `14,179,792 B` upper `.locale_data` headroom (`contingency_required=false`), `1,412 B` EWRAM headroom, `4,368 B` IWRAM stack headroom, and full unit/world-map/flag capacities.
  - `TEST-SAVE-COMPAT` and `TEST-REGRESSION-SUITE` pass 100% live on the roundtripped patched ROM across all 3 locales, mid-campaign checkpoints, all 4 parallel endings, live SRAM roundtrip & fail-closed rejection, and M0B–M11 checks, while honestly preserving `beta_manual_criteria_status` (`bypassed: false`).
- **Negative controls:** Every row in the Negative Controls Verified table above fails closed without silently passing or mutating live state.
- **Dependencies & conflicts:** Stacked on M11 (`#339`), isolated under `examples/restoration-of-grado/`, reuses existing `scripts/modernize/bps_patch.py`, `scripts/modernize/patch_release.py`, `scripts/artifact_guard.py`, and `scripts/release_rehearsal/source_guard.py` with zero changes to `FE8_PROJECT=default` or CI patch-release workflows.
- **Automation mapping:** Automated end-to-end by `examples/restoration-of-grado/m12/verify_m12_slice.py` and `scripts/localization/game_catalog/tests/test_grado_m12_rc_packaging.py`.
- **Known limitations & manual-testing boundary:**
  - Unresolved Beta manual criteria — physical GBA hardware / flashcart boot & SRAM battery persistence and subjective human visual, portrait, audio/BGM mixing, pacing, and UX judgment — remain open under `.github/manual-testing-handoff.json` (`waiting-for-manual-testing`) unless recorded by `@laqieer`.
  - `#534`-authorized AI linguistic acceptance remains explicitly distinct from human native-speaker review.
  - Real FE8U rev-0 base-ROM patch sizing requires an independently obtained local legal base image; CI exercises the exact same BPS producer/applier deterministically against a synthetic 16 MiB base image.
