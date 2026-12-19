# Restoration of Grado M13: Release Publication & Completion Evidence (`#341`)

Tracks [issue #341](https://github.com/laqieer/fireemblem8-expansion/issues/341)
(`TC-GRADO-M13-001`, umbrella `#311`, owner authorization `#534`), serving as
the player, contributor, and release-maintainer guide for **Restoration of
Grado** (`FE8_PROJECT=restoration-of-grado`) together with its executable
release-publication, read-only completed-worktree-planning, and
completion-evidence verifier (`verify_m13_slice.py`) across
**`TEST-COPYRIGHT-PACKAGING`** and **`TEST-REGRESSION-SUITE`**.

> **Honest Publication State & Strict Closure Gates (Not Bypassed):**
> - **Pre-Merge Candidate State (`status: pending_master_merge`):** This
>   milestone branch records **no** fabricated future `master` commit SHA,
>   **no** fabricated future post-merge Build CI run ID, and **no** invented
>   freed-byte total. Final default-branch completion evidence is bound only
>   after merge to `master`, automatic exact-`master` consolidated Build CI,
>   and `make remote-completion-check`.
> - **Authoritative Delivery Separation (`schema_valid_only`,
>   `authoritative_evidence_only`, vs `check-all --verify-authoritative`):**
>   Offline completion-evidence checking validates schema only and reports
>   `status: "schema_valid_only"`, `publish_ready_for_closure: false`,
>   `authoritatively_verified: false`, `published_artifact_verified: false`,
>   `release_qualified: false`, `manual_handoff_verified: false`, and
>   `worktree_cleanup_complete: false`. Standalone
>   `check-completion --verify-authoritative` (which takes no audited
>   production package or qualified target ROM) is strictly **evidence-only**
>   and non-closure-ready: even when delivery, manual handoff, and worktree
>   reconciliation pass, it reports `status: "authoritative_evidence_only"`,
>   `publish_ready_for_closure: false`, `release_qualified: false`, and
>   `published_artifact_verified: false`. Closure readiness (`status: "complete"`,
>   `publish_ready_for_closure: true`) strictly requires `check-all` with
>   audited `--package-dir`, production FE8U rev-0 `--base-rom`, qualified
>   exact-`master` `--expected-target-rom`, and `--verify-authoritative`
>   observing live `origin/master` + GitHub `refs/heads/master`, the exact
>   successful automatic `push` `Build CI` run (`.github/workflows/build.yml`),
>   passing `make remote-completion-check` (bound strictly to `master_commit`,
>   from which `remote_completion_check_passed` is derived — never copied from
>   submitted claims), all 32 closed/completed dependent issues (`#312`–`#340`,
>   `#369`, `#374`, `#375`) with verified issue-specific delivery evidence
>   (merged `laqieer/Restoration_of_Grado-Design` PR for the 10 Design-repo
>   issues `#312`, `#317`–`#324`, and `#369`; merged implementation PR,
>   `git merge-base --is-ancestor` master ancestry, and green exact-master
>   automatic `push` Build CI run for the 22 implementation issues, holding at
>   `pending_dependent_delivery_evidence` whenever missing or failed), complete
>   GitHub manual-handoff activation and owner-authored (`laqieer`) accepted
>   completion comments reconciled across the full chronological timeline, live
>   all-registered Git worktree reconciliation, and an observed non-draft
>   published Grado GitHub Release whose resolved tag commit
>   (`resolved_tag_commit`) and uploaded assets match the audited production
>   package's manifest and patch SHA-256 identities.
> - **Published Grado Release Binding (`pending_release_publication`):**
>   The existing master CI patch publisher (`scripts/modernize/package_ci_patch.sh`)
>   targets the framework ROM (`build/expansion-modern-all-locales-all-features/release/aapcs/fireemblem8.gba`),
>   not Restoration of Grado. A local staged package alone never grants closure
>   readiness: `--verify-authoritative` queries GitHub Releases
>   (`repos/.../releases`), resolves each release's `tag_name` via
>   `repos/.../git/ref/tags/{tag_name}` (peeling annotated `tag` objects via
>   `git/tags/{sha}` until a `commit` object is reached), and holds at
>   `status: "pending_release_publication"` (`published_artifact_verified: false`,
>   `publish_ready_for_closure: false`) until a non-draft, non-prerelease
>   GitHub Release with `resolved_tag_commit == master_commit` (not merely
>   `target_commitish == master_commit`) contains the exact 5 uploaded Grado
>   assets (`.bps`, `manifest.json`, `SHA256SUMS.txt`, `NOTICES.md`,
>   `README.md`) whose sizes and SHA-256 digests match the audited production
>   local M12 package.
> - **Production Package & Independently Qualified Target Binding
>   (`--expected-target-rom`, `pending_qualified_target_binding`):** Verifying
>   `--package-dir` requires `--base-rom` and delegates directly to M12's
>   `verify_m12_rc_package` (exact 5-file allowlist, `NOTICES.md`, `README.md`,
>   `SHA256SUMS.txt`, binary-magic/secret scans, BPS roundtrip, authoritative
>   primary/release/AAPCS `ExpansionMetadata`, `build_commit == git_commit`,
>   and exact bytewise comparison against `--expected-target-rom`). Supplying
>   a valid production base ROM without `--expected-target-rom` never proves
>   the reconstructed ROM is the qualified game and stays explicitly held
>   (`expected_target_bound: false`, `release_qualified: false`,
>   `publish_ready_for_closure: false`,
>   `status: "pending_qualified_target_binding"`). Synthetic fixtures
>   (`synthetic_fixture`), synthetic base ROMs, metadata-only `--manifest`
>   checks (`metadata_only`), unstaged/missing `--package-dir` runs (`none`),
>   or packages/targets whose embedded `build_commit` differs from
>   `master_commit` stay explicitly non-release (`release_qualified: false`,
>   `publish_ready_for_closure: false`, `status: "pending_production_package"`).
> - **All-Registered Worktree Reconciliation (`pending_worktree_cleanup`):**
>   Pre-merge checks use the bounded current-checkout (+ `master`) read-only
>   `worktree_cleanup` planner (`status: "pending_master_merge"`). For
>   authoritative post-merge completion (`--verify-authoritative`), the
>   verifier enumerates **all** currently registered Git worktrees via
>   `git worktree list --porcelain`, runs the read-only `worktree_cleanup`
>   planner across every registered worktree with active/assigned paths
>   preserved (`--preserve`), and reconciles every registered worktree against
>   the submitted `worktree_cleanup` report — blocking completion
>   (`status: "pending_worktree_cleanup"`, `publish_ready_for_closure: false`)
>   if any registered worktree is omitted from the report, contradicts a
>   claimed `removed` status, or is still freshly assessed as `eligible`. Any
>   caller-supplied `"removed"` row not bound to an actual live
>   `worktree_cleanup.py --apply` execution observed in the same verification
>   session is classified as `unverified_historical_removal` and blocks
>   authoritative completion (absence from current inventory proves neither
>   removal nor `allocated_bytes`); default `check-all --verify-authoritative`
>   remains 100% read-only (passing cleanly when every registered worktree is
>   freshly confirmed `"retained"` with zero `"removed"` claims and zero
>   `"eligible"` leftovers), while coordinators can opt into live helper-driven
>   removal via repeatable `--apply-worktree-cleanup-target <path>` paired with
>   `--preserve <path>` and `--verify-authoritative`, which invokes
>   `scripts/workflow_pilot/worktree_cleanup.py --apply` directly, binds its
>   live `observed_worktree_apply_report` into reconciliation, verifies
>   pre-removal `allocated_bytes` and post-removal absence from
>   `git worktree list`, and still rejects any extra caller-authored `"removed"`
>   row not in that live apply observation as `unverified_historical_removal`.
> - **Authoritatively Observed Owner Manual Handoff (`pending_manual_handoff`,
>   `bypassed: false`, `recorded_by_owner: false`):**
>   1. **Physical GBA hardware / flashcart verification** (`physical_gba_hardware`:
>      real-hardware boot, 32 MiB cartridge address-space execution, SRAM
>      battery persistence, and real-hardware timing).
>   2. **Subjective human visual, portrait, audio/BGM mixing, pacing, and UX
>      judgment** (`human_visual_audio_ux`: `visual`/`audio`/`ux` eligibility).
>   Both are enforced directly against
>   [`.github/manual-testing-handoff.json`](../../../.github/manual-testing-handoff.json)
>   (`waiting-for-manual-testing`). Caller-supplied JSON acceptance fields and
>   syntactically valid URLs alone never clear the manual hold; clearing it
>   requires `--verify-authoritative` observing ALL of: (a) an existing GitHub
>   completion comment authored by repository owner `laqieer` containing parsed
>   `case_id` (`TC-GRADO-M13-001`), `commit == master_commit`, explicit covered
>   manual criterion binding (`manual_criterion` or `manual_criteria` covering
>   the evaluated criterion — or explicitly listing both
>   `[physical_gba_hardware, human_visual_audio_ux]` when a single comment
>   covers both), `outcome: "accepted"`, nonblank `actual_result`, and a valid
>   same-repo/attachment `evidence_url` directly inside the completion comment
>   body; (b) a distinct preceding activation comment on the same issue/PR
>   satisfying the **complete** `.github/manual-testing-handoff.json` activation
>   schema (`@laqieer`, `case_id`, `commit == master_commit`, explicit
>   `manual_criterion` or `manual_criteria` covering the evaluated criterion,
>   distinct normalized `positive_artifact_path`/`control_artifact_path` and
>   distinct `positive_artifact_sha256`/`control_artifact_sha256` with
>   `positive_artifact_sha256 == target_rom_sha256`, `environment`,
>   `clean_state`, numbered `steps`, `expected`, `requested_judgment`,
>   `merge_hold: true`, `closure_hold: true`); AND (c) chronological
>   reconciliation across all timeline comments on that issue/PR (preserving
>   `updated_at` alongside `created_at` in both direct comment fetches and
>   timeline scans, including when an explicit activation URL is supplied —
>   identifying PR targets regardless of comment kind or `/issues/` vs `/pull/`
>   URL alias and ALWAYS fetching and merging both `issues/{num}/comments` and
>   `pulls/{num}/comments`) proving that (i) acceptance (`created_at`) strictly
>   follows a **unique, unambiguous latest** matching activation comment's
>   effective timestamp `max(created_at, updated_at)` on the full timeline
>   (rejecting `activation_edited_after_completion` whenever an activation is
>   edited at or after acceptance until a fresh owner acceptance follows the
>   edit, rejecting `superseded_activation` in both auto-discovery and
>   explicit-URL paths whenever a renewed activation post-dates acceptance or
>   supersedes an older explicit activation, and rejecting
>   `ambiguous_same_second_latest_activation` whenever incomparable same-second
>   activations exist across comment streams or involving a post-creation edit),
>   (ii) no subsequent owner `outcome: "rejected"` comment — evaluated by its
>   effective timestamp `max(created_at, updated_at)` (including a later or
>   post-acceptance edited rejection, a `#discussion_r...` PR review comment
>   after an earlier `#issuecomment-...` acceptance, or an unscoped owner
>   rejection omitting `manual_criterion`) for `(case_id, commit)` overrode an
>   earlier acceptance, (iii) live PR metadata
>   (`repos/.../pulls/{num}`) for both direct `/pull/` URLs and `/issues/` PR
>   aliases satisfies `completion.open_pr_head_validation` (rejecting stale
>   `open_pr_head_changed` evidence whenever an open PR's current
>   `head.sha != commit`), AND (iv) complete `.github/manual-testing-handoff.json`
>   target-set discovery and reconciliation for originating issue `#341`
>   (originating issue `#341` and every linked open implementation PR with live
>   `head.sha == commit` each requiring BOTH mandatory criteria
>   `physical_gba_hardware` and `human_visual_audio_ux` bound to
>   `(TC-GRADO-M13-001, master_commit, target_rom_sha256)` with valid activations,
>   owner-authored accepted completion comments, and zero unaddressed rejections;
>   and every closed or superseded cleanup target currently OR previously labeled
>   `waiting-for-manual-testing` or activated for manual testing — discovered
>   from comment history and `issues/{num}/timeline` `labeled`/`unlabeled` events
>   even after label and temporary-assignee removal, while still excluding
>   unrelated historical PRs — carrying its required typed owner-authored
>   accepted completion comment reconciled against its own latest activation's
>   `(case_id, commit)` per `completion.comment.required_per_cleanup_target`,
>   while permitting issue-only completion when no linked open implementation PR
>   exists per `queue.issue_only_when_no_open_implementation_pr`), AND (v)
>   completed `.github/manual-testing-handoff.json` label and temporary-assignee
>   cleanup across EVERY reconciled target (`waiting-for-manual-testing` removed
>   from labels, holding with `manual_handoff_label_not_removed` while present;
>   temporary `laqieer` assignee removed unless explicit `other_ownership: true`
>   with nonblank `ownership_reason` is declared, rejecting `ownership_reason`
>   when `other_ownership` is `false` per `ownership_exception.forbidden_when_false`
>   and holding with `temporary_assignee_not_removed` otherwise). Comments and PR
>   bodies are parsed from GitHub's authoritative server-side `cmark-gfm`
>   rendered `body_html` (`Accept: application/vnd.github.full+json`, failing
>   closed with `missing_rendered_body_html` if absent on a non-empty non-JSON
>   body): blockquotes (`<blockquote>`), non-JSON `<pre>`/`<code>` blocks
>   (including indented code blocks and list- or blockquote-nested fences),
>   inline code spans, HTML comments/processing instructions/CDATA/declarations,
>   raw-text tags (`<script>`, `<style>`, `<textarea>`), and HTML tag/image
>   attributes are excluded from prose and closing-keyword matching. **Authoritative
>   structured JSON exception:** a top-level raw JSON object (`{...}` at column 0)
>   or a top-level ```` ```json ```` code fence (rendered outside blockquotes and
>   lists as `<div class="highlight highlight-source-json"><pre>`,
>   `<pre lang="json">`, or `<pre><code class="language-json">`) IS ingested as
>   an authoritative typed handoff payload; to include a non-authoritative
>   illustrative example without altering handoff state, place it inside a
>   blockquote (`>`), a non-JSON fence (e.g., ```` ```text ````), an indented
>   code block, or a list-nested code fence. Non-owner comments, 404/nonexistent URLs, omitted
>   observed `evidence_url`, missing/mismatched `manual_criterion` /
>   `manual_criteria` (`cross_criterion_replay`), incomplete activations or
>   identical positive/control artifact identities, activation `case_id`/`commit`
>   mismatches, incomparable same-second cross-stream latest activations,
>   renewed activations after acceptance, stale open-PR heads, missing/rejected
>   linked open-PR or labeled-cleanup-target handoff comments, and later owner
>   rejections all keep the hold active.
> - **Linguistic QA Provenance (`#534`):** Full-corpus `TEST-I18N-LQA`
>   (`1,003 × 3 = 3,009` localized strings across `en`, `ja`, `zh-Hans`;
>   `S1 = 0, S2 = 0`) is **`#534`-authorized independent AI linguistic
>   acceptance** and is **explicitly distinct from human native-speaker
>   review** (`human_native_lqa_claimed: false`).

## Player Guide: Applying the Published `.bps` Patch (`TEST-COPYRIGHT-PACKAGING`)

Restoration of Grado is published strictly as a **patch-only** package — no
commercial `.gba` ROM, GBA BIOS, `.elf`, `.sav`/`.srm`, savestate, private
download URL, or credential is distributed or committed to Git. Every release
package staged by `examples/restoration-of-grado/m12/verify_m12_slice.py`
contains strictly five regular files:

1. `restoration-of-grado-primary-trilingual-aapcs.bps` — deterministic `BPS1`
   patch (`stdlib-bps-source-target-read-v1`)
2. `manifest.json` — canonical JSON binding profile, locales, ROM/patch/base
   SHA-256 identities, `save_compat_epoch == 256`, `contingency_required == false`,
   embedded `ExpansionMetadata`, and `beta_manual_criteria_status`
3. `README.md` — packaged player/source-build quick instructions
4. `NOTICES.md` — verbatim copy of [`../NOTICES.md`](../NOTICES.md)
5. `SHA256SUMS.txt` — sorted SHA-256 checksums for the other four files

### Base ROM Contract (`FE8U_REV0`)

To reconstruct the playable 32 MiB `primary` ROM locally, players must
independently supply a legally obtained clean **Fire Emblem: The Sacred Stones
(USA), revision 0** (`FE8U`) image validated by
`scripts/modernize/patch_release.py`:

- **Size:** `16,777,216` bytes (`16 MiB`)
- **SHA-256:** `638cda9d9b72657220fbf7e7a500cd3b64d9686c36e8a56fca69d26d13886f2f`
- **SHA-1:** `c25b145e37456171ada4b0d440bf88a19f4d509f`
- **GBA Header:** title `FIREEMBLEM2E`, game code `BE8E`, maker `01`, fixed
  byte `0x96`, revision `0`, header checksum `0x9D`

### Verify Checksums & Apply Locally

First verify the five-file release package checksums inside the extracted
package directory. Never overwrite your clean base ROM; write the patched
output to a separate path and verify its SHA-256 against `target_rom_sha256`
in `manifest.json`.

**Option A — Download-only players (standalone `BPS1` patcher, no source
checkout required):**

The five-file release package contains no `scripts/` directory. After verifying
`SHA256SUMS.txt`, apply `restoration-of-grado-primary-trilingual-aapcs.bps` to
your clean `FE8U` rev-0 base ROM using any standard `BPS1` patcher (such as
**Floating IPS / Flips** or **RomPatcher.js**), write the patched ROM to a new
file, and verify its SHA-256 against `manifest.json`:

```bash
sha256sum -c SHA256SUMS.txt
# Example with Flips CLI (or apply via the Flips GUI / RomPatcher.js):
flips --apply restoration-of-grado-primary-trilingual-aapcs.bps \
  /path/to/legal-fe8u-rev0.gba \
  /path/to/restoration-of-grado-primary.gba
sha256sum /path/to/restoration-of-grado-primary.gba
```

**Option B — From a `fireemblem8-expansion` source checkout (stdlib-only Python
applier):**

Prerequisite: a local clone/checkout of `laqieer/fireemblem8-expansion` (which
provides `scripts/modernize/bps_patch.py`; running
`python3 -m scripts.modernize.bps_patch` from a download-only package directory
fails with `ModuleNotFoundError: No module named 'scripts'`). Either invoke the
stdlib-only script directly by explicit path from the extracted package
directory, or run from the repository root with explicit paths to the extracted
`.bps` patch and clean base ROM:

```bash
# From the extracted release-package directory (explicit path to repo script):
sha256sum -c SHA256SUMS.txt
python3 /path/to/fireemblem8-expansion/scripts/modernize/bps_patch.py apply \
  --source /path/to/legal-fe8u-rev0.gba \
  --patch restoration-of-grado-primary-trilingual-aapcs.bps \
  --output /path/to/restoration-of-grado-primary.gba
sha256sum /path/to/restoration-of-grado-primary.gba

# Or from the root of a fireemblem8-expansion source checkout:
cd /path/to/fireemblem8-expansion && python3 -m scripts.modernize.bps_patch apply \
  --source /path/to/legal-fe8u-rev0.gba \
  --patch /path/to/package/restoration-of-grado-primary-trilingual-aapcs.bps \
  --output /path/to/restoration-of-grado-primary.gba
```

## Reproducible Source-Build Guide & Supported Profiles

Anyone can reproduce the byte-identical 32 MiB `primary` ROM (or any retained
backup/control profile) directly from a clean checkout using the modern
`arm-none-eabi` GCC/AAPCS framework (no `tools/agbcc` required; see
[`../../../docs/quickstart.md`](../../../docs/quickstart.md)).

**Check Out the Published Revision First (`manifest.json` `git_commit`):**
`scripts/modernize/expansion_config.py`'s `resolve_build_commit` embeds the
checkout's current `HEAD` SHA into `ExpansionMetadata`, so a fresh clone after
`master` advances (even by a documentation-only commit) produces a different
ROM SHA-256. To reproduce the published artifact byte-for-byte, check out the
package manifest's exact `git_commit` (or the verified release tag resolving to
that `git_commit`) **before** running the build commands below.

### One-Off Make Invocation (Matching M12 Verification)

```bash
# 0. Check out the published package manifest's exact git_commit
#    (or the verified release tag pointing to that exact commit)
git checkout <manifest.git_commit>

# 1. Build host asset/text tools once
make -f make_tools.mk -j$(nproc)

# 2. Build the published 32 MiB trilingual primary release ROM
make expansion-modern-rom \
  FE8_PROJECT=restoration-of-grado \
  FE8_PROJECT_PROFILE=primary \
  MODERN_CONFIG=release \
  MODERN_ABI=aapcs -j$(nproc)

# Output: build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.gba
# Confirm SHA-256 matches target_rom_sha256 in manifest.json:
sha256sum build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.gba
```

### Independent Reproducibility Check (`MODERN_BUILD_ROOT`)

At that exact checked-out revision (`git checkout <manifest.git_commit>`), the
modern release build is deterministic across independent build directories
without requiring `SOURCE_DATE_EPOCH` (verified byte-for-byte with ELF
`PT_LOAD` `PROGBITS` binding in M12 `check-repro --two-fresh-roots`):

```bash
git checkout <manifest.git_commit>
make expansion-modern-rom \
  FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary \
  MODERN_CONFIG=release MODERN_ABI=aapcs MODERN_BUILD_ROOT=build/repro-a -j$(nproc)
make expansion-modern-rom \
  FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary \
  MODERN_CONFIG=release MODERN_ABI=aapcs MODERN_BUILD_ROOT=build/repro-b -j$(nproc)
cmp build/repro-a/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.gba \
    build/repro-b/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.gba
```

### Persistent GNU Autoconf Front End (`./configure`)

```bash
git checkout <manifest.git_commit>
./configure --with-project=restoration-of-grado --with-project-profile=primary
make expansion-modern-rom MODERN_CONFIG=release MODERN_ABI=aapcs -j$(nproc)
# Or run `make -j$(nproc)` to build and run the default boot check.
```

To return to the untouched framework default build (`16 MiB`, English, epoch
`2`), pass `FE8_PROJECT=default` or run `./configure --with-project=default`.

### Supported Profiles (`examples/restoration-of-grado/project.mk`)

All five profiles are declared in `examples/restoration-of-grado/project.mk`
and share `gGradoCompiledSaveCompatEpoch == 256` (Grado schema v1). Because
`primary` retains **`14,179,792` bytes (`13.52 MiB` / `14.18 MB`)** free in the
upper `.locale_data` bank and **`254,116` bytes (`248.16 KiB`)** free in lower
floating ROM, **`contingency_required == false`**: the single trilingual
`primary` patch is the published release artifact, and the backup profiles are
retained as qualified fallbacks.

| Profile | ROM Size | Locales (Default) | Save Epoch | `gMsgTable` | Upper `.locale_data` Used / Headroom | Role |
| --- | ---: | --- | ---: | ---: | ---: | --- |
| `primary` | `32 MiB` | `en,ja,zh-Hans` (`en`) | `256` | `4,417` | `2,597,424 B` / `14,179,792 B` (`13.52 MiB` / `14.18 MB`) | **Published release profile** (`contingency_required: false`) |
| `en-backup` | `32 MiB` | `en` (`en`) | `256` | `4,417` | `0 B` / `16,777,216 B` (0 CJK; payload fits in lower 16 MiB) | Single-locale English Latin fallback |
| `ja-backup` | `32 MiB` | `en,ja` (`ja`) | `256` | `4,417` | `1,605,036 B` / `15,172,180 B` | Language-targeted Japanese contingency fallback |
| `zh-Hans-backup` | `32 MiB` | `en,zh-Hans` (`zh-Hans`) | `256` | `4,417` | `1,630,744 B` / `15,146,472 B` | Language-targeted Simplified Chinese contingency fallback |
| `reference` | `16 MiB` | `en` (`en`) | `256` | `3,414` | `0 B` / `0 B` | 16 MiB native-state/guide/save isolation control (stock chapters) |

## Language, Profile & Save-Compatibility Limitations

- **Compiled Save Epoch (`gGradoCompiledSaveCompatEpoch == 256`):** Grado uses
  schema v1 at `EXPANSION_SAVE_COMPAT_EPOCH=256` on the existing expansion save
  envelope v2 with zero additional SRAM bytes.
- **No Cross-Save Compatibility:** Saves from vanilla FE8U, the default
  `fireemblem8-expansion` framework (`epoch 2`), or any foreign epoch are
  **strictly incompatible** and fail closed without migration or live-RAM
  mutation. Corrupt multi-bit `STATE-DIRECTION` saves likewise fail closed.
  Always start on blank or epoch-256 Grado SRAM.
- **32 MiB Address Space Requirement:** `primary` (and the `ja-backup` /
  `zh-Hans-backup` CJK builds) require a GBA emulator or flashcart supporting
  the full 32 MiB cartridge ROM address space (`0x08000000..0x0A000000`).
  `en-backup` embeds `0 B` in `.locale_data` (English Latin path only), and
  `reference` is the 16 MiB native-state isolation control.
- **Runtime Language Selection:** Multi-locale profiles (`primary`,
  `ja-backup`, `zh-Hans-backup`) open `ProcScr_ExpansionLanguageSelector` on
  unset SRAM and persist the player's language preference in SRAM; single-locale
  profiles (`en-backup`, `reference`) auto-select English.
- **Manual Hardware & Human UX Boundary:** Automated emulator verification on
  headless `libmGBA` proves deterministic ARM7TDMI boot, gameplay, CJK
  rendering, VBlank stability, and SRAM behavior, but does **not** claim
  physical GBA flashcart/hardware validation or subjective human visual,
  portrait, audio/BGM, pacing, or UX approval.

## Credits, License & Provenance Summary

Full notices ship verbatim in [`../NOTICES.md`](../NOTICES.md):

- **Decompilation & Framework:** Derived from `FireEmblemUniverse/fireemblem8u`
  ([`laqieer/fireemblem8u`](https://github.com/laqieer/fireemblem8u)) and built
  on [`laqieer/fireemblem8-expansion`](https://github.com/laqieer/fireemblem8-expansion)'s
  modern `arm-none-eabi` GCC/AAPCS release framework, audited stdlib BPS tools
  (`scripts/modernize/bps_patch.py`, `scripts/modernize/patch_release.py`), and
  existing asset/build tools.
- **CJK Glyph Sources (`#326` / `DEC-028` / `graphics/fonts/grado/manifest.json`):**
  `7,829` total aligned glyphs (`540,204` aligned bytes across `ja.system`
  `1,495`, `ja.talk` `1,892`, `zh-Hans.system` `1,856`, `zh-Hans.talk`
  `2,586`): **`7,806 / 7,829` (`99.71%`)** from `laqieer/FEHRR` and
  **`23 / 7,829` (`0.29%`)** fallback glyphs (`8` `ja.system`, `12` `ja.talk`,
  `1` `zh-Hans.system`, `2` `zh-Hans.talk`) rasterized via `laqieer/FEBuilderGBA`
  (`FEBuilderGBA.CLI --build-font-library`) using pinned upstream **Noto CJK**
  (SIL Open Font License 1.1) strictly for scalars absent from FEHRR. Does not
  claim full open-source licensing or human legal sign-off over derived game
  assets.
- **Original Portraits (`#325`, `#534`):** `31` portrait packages in
  `examples/restoration-of-grado/assets/manifest.json` — `4` `existing-components`
  FE8 aliases (`Amelia`, `Duessel`, `Natasha`, `Knoll`) and `27` newly created
  **`#534`-authorized AI-assisted and pixel-polished 16-color GBA RGB555
  production artworks** (explicitly **not** historical original artwork),
  including the four `#325` early CH00/CH02 portraits **`CHAR-ODO`**
  (`0x6E`/`110`, `GradoOdo`), **`CHAR-PERRIN`** (`0x70`/`112`, `GradoPerrin`),
  **`CHAR-RODERICH`** (`0x71`/`113`, `GradoRoderich`), and **`CHAR-INGRID`**
  (`0x6C`/`108`, `GradoIngrid`).
- **Trilingual Script & AI Linguistic Acceptance (`#534`):** `1,003` authored
  segments (`3,009` localized strings; `4,417` `gMsgTable` entries) verified
  under `#534`-authorized independent AI `TEST-I18N-LQA` (`S1 = 0, S2 = 0`),
  honestly distinguished from human native-speaker review.

## Complete Delivery Milestone Map (`M0A` through `M13`)

Umbrella specification:
[issue #311](https://github.com/laqieer/fireemblem8-expansion/issues/311);
owner autonomous-blocker authorization:
[issue #534](https://github.com/laqieer/fireemblem8-expansion/issues/534).

| Stage | Issue(s) | Tester-Facing Case(s) | Scope & Evidence Doc |
| --- | --- | --- | --- |
| Foundation / M0A | `#312`, `#313`, `#314`, `#315`, `#316`, `#317`, `#318`, `#319`, `#320`, `#321`, `#322`, `#323`, `#324`, `#325`, `#326`, `#327`, `#369`, `#374`, `#375` | `TC-GRADO-ALLOCATION-001`, `TC-GRADO-GUIDE-001`, `TC-GRADO-STATE-VALUES-001`, `TC-GRADO-SAVE-COMPAT-001`, `TC-GRADO-SAVE-FLAGS-001`, `TC-GRADO-SAVE-PATHS-001`, `TC-GRADO-CHOICE-CHECKPOINTS-001`, `TC-GRADO-NARRATIVE-001`, `TC-GRADO-NATIVE-VISUALS-001`, `TC-GRADO-CJK-FONTS-001` | Reconciled contracts, framework project/message/renderer prerequisites (`#313`, `#314`, `#374`, `#375`), 243-symbol native state/guide/save epoch `256` (`#315`, `#327`, `#369`), trilingual source & bindings (`#316`, `#317`–`#324`), `#325` native visuals & early portraits, `#326` FEHRR-first CJK fonts ([`../README.md`](../README.md), [`../assets/README.md`](../assets/README.md), [`../fonts/README.md`](../fonts/README.md), [`../text/README.md`](../text/README.md)) |
| M0B | `#328` | `TC-GRADO-M0B-001` | 4-profile builds, CJK render probe, resource budgets & save capacity ([`../m0b/README.md`](../m0b/README.md)) |
| M1 | `#329` | `TC-GRADO-M1-001` | `CH-00` Prologue + `CH-02` Opening Politics & Choice vertical slice ([`../m1/README.md`](../m1/README.md)) |
| M2 | `#330` | `TC-GRADO-M2-001` | Early campaign (`CH-01`, `CH-03`, `CH-04`), 4-axis retirement & soft-lock safety ([`../m2/README.md`](../m2/README.md)) |
| M3 | `#331` | `TC-GRADO-M3-001` | Mid-campaign (`CH-05`, `CH-05X`, `CH-06`, `CH-07`, `CH-08`), Renais & Saltroad choices ([`../m3/README.md`](../m3/README.md)) |
| M4 | `#332` | `TC-GRADO-M4-001` | Crisis arc (`CH-09`–`CH-12`), medical network, truth & ration choices ([`../m4/README.md`](../m4/README.md)) |
| M5 | `#333` | `TC-GRADO-M5-001` | Late campaign (`CH-13`–`CH-16`), Wyvern/Village/dual Rausten choices ([`../m5/README.md`](../m5/README.md)) |
| M6 | `#334` | `TC-GRADO-M6-001` | Final campaign (`CH-17`, `CH-18`, `CH-18X`, `CH-FINAL`), 4 parallel endings & `BOSS-DREAM` ([`../m6/README.md`](../m6/README.md)) |
| M7 | `#335` | `TC-GRADO-M7-001` | 44 reciprocal C/B/A support chains (`132` conversations) & paired-ending overlays ([`../m7/README.md`](../m7/README.md)) |
| M8 | `#336` | `TC-GRADO-M8-001` | Native endings (4 national + 14 overlay domains, 26 solo, 44 paired) & `78,732`-state verification ([`../m8/README.md`](../m8/README.md)) |
| M9 | `#337` | `TC-GRADO-M9-001` | 22-chapter economy, 8 progress anchors, 3-difficulty monotonicity, no-grind progression ([`../m9/README.md`](../m9/README.md)) |
| M10 | `#338` | `TC-GRADO-M10-001` | Complete playable Alpha qualification & cross-chapter integration fixes ([`../m10/README.md`](../m10/README.md)) |
| M11 | `#339` | `TC-GRADO-M11-001` | Full-content Beta QA (`#534` AI `TEST-I18N-LQA` `S1=0/S2=0`, 11 S2 fixes, `TEST-PERF`, 4-profile parity) ([`../m11/README.md`](../m11/README.md)) |
| M12 | `#340` | `TC-GRADO-M12-001` | Byte-exact reproducible RC builds, BPS patch packaging, `TEST-ROM-SPACE`, patched-ROM regressions ([`../m12/README.md`](../m12/README.md)) |
| M13 | `#341` | `TC-GRADO-M13-001` | Release publication guide, notices sync, read-only worktree cleanup planning, completion-evidence & retrospective verifier (this document) |

## Completion-Gate Checklist & Post-Merge Coordinator Procedure

Completion of `#341` requires every gate below to be observed on the real
remote repository — never assumed from local checks:

- [ ] **Candidate Build CI & Copilot Review:** Exact candidate head SHA passes
  full Build CI and resolves every actionable Copilot review thread cleanly.
- [ ] **Merge to `master`:** Candidate PR merges into `master` with exact head
  provenance.
- [ ] **Exact-`master` Automatic Consolidated Build CI:** Automatic `push` run
  of `.github/workflows/build.yml` succeeds on the exact post-merge `master`
  commit SHA (yielding a real positive integer `master_build_run_id`).
- [ ] **Remote Completion Gate:** `make remote-completion-check` exits `0` on
  clean, pushed `master`.
- [ ] **Dependent Issue Closure:** Verify terminal completion evidence across
  all 32 dependent issues (`#312`–`#340`, `#369`, `#374`, `#375`) before
  closing `#341` (and honor open manual-testing handoff status on `#311`/`#534`
  unless explicitly recorded by `@laqieer`).
- [ ] **Published Grado GitHub Release:** Publish a non-draft, non-prerelease
  GitHub Release whose resolved Git tag commit (`resolved_tag_commit`, peeling
  annotated tags) equals the exact `master_commit` (branch-valued
  `target_commitish` such as `"master"` is accepted on existing-tag releases
  when `resolved_tag_commit == master_commit`),
  containing the 5 Grado package assets (`.bps`, `manifest.json`,
  `SHA256SUMS.txt`, `NOTICES.md`, `README.md`) matching the audited production
  local M12 package manifest and patch SHA-256
  (`scripts/modernize/package_ci_patch.sh` targets the framework ROM, not
  Restoration of Grado).
- [ ] **Completed-Worktree Planning & Cleanup:** Follow
  [`docs/workflow-pilot.md#completed-worktree-cleanup`](../../../docs/workflow-pilot.md#completed-worktree-cleanup)
  strictly through `python3 -m scripts.workflow_pilot.worktree_cleanup` — run
  the read-only dry-run planner first, explicitly `--preserve` the coordinator
  and every active/assigned workspace, record exact observed `allocated_bytes`
  and `reasons` without inventing freed-byte totals, and apply only to
  explicitly selected quiescent completed worktrees after exact-`master` CI and
  `make remote-completion-check` pass.

```bash
# Read-only completed-worktree planning (never deletes anything)
python3 -m scripts.workflow_pilot.worktree_cleanup --repository-root . \
  --preserve /absolute/coordinator-worktree \
  --preserve /absolute/active-agent-worktree

# Final post-merge completion check (run only on clean pushed master)
make remote-completion-check
```

## Delivery Retrospective (`M0A`–`M13`)

### What Went Well
- **Strict opt-in `FE8_PROJECT` isolation:** Every Grado code, data, asset,
  text, and font override stayed isolated under `examples/restoration-of-grado/`
  and `graphics/{fonts,map/layout,portraits}/grado/`, keeping `FE8_PROJECT=default`
  and archival builds untouched across 14 milestones.
- **Single-source state & fail-closed save epoch:** Driving all 243 campaign
  symbols from `include/grado_campaign_state.def` and locking schema v1 at
  `EXPANSION_SAVE_COMPAT_EPOCH=256` prevented silent save corruption and enabled
  exhaustive `78,732`-state ending qualification.
- **Reuse of audited release/governance machinery:** M12 and M13 reused
  `scripts/modernize/bps_patch.py`, `scripts/modernize/patch_release.py`,
  `scripts/artifact_guard.py`, `scripts/check_docs.py`, and
  `scripts/workflow_pilot/worktree_cleanup.py` without building duplicate
  patching or cleanup infrastructure.
- **Healthy 32 MiB capacity headroom:** FEHRR-first CJK fonts (`99.71%` reuse,
  `0` missing glyphs) and upper `.locale_data` banking kept `14,179,792 B`
  (`13.52 MiB`) free on `primary`, avoiding a contingency split.

### What Caused Friction
- **Late compiled-catalog rendering & typography findings:** System-font
  premeasurement gaps (`U+7B46`) and unwrapped Japanese/Chinese choice
  confirmation boxes surfaced only when real compiled catalogs met the native
  `src/helpbox.c` / `src/scene.c` render probe.
- **Full-corpus trilingual consistency cleanup:** Integrating all 22 chapters,
  44 supports, and 74 endings before M11 surfaced 11 S2 glossary, calque, and
  pause-spacing defects (`M11-LQA-001`..`M11-LQA-011`) requiring a coordinated
  catalog pass across all three locales.
- **Stacked multi-milestone branch & worktree accumulation:** Stacking M0B–M13
  produced many historical linked worktrees that must be conservatively audited
  with `worktree_cleanup.py` rather than ad-hoc deletion.

### Lessons & Follow-Ups
- Run native C render/width probes and glossary parity checks continuously on
  each newly authored text slice rather than waiting for Beta aggregation.
- Keep machine-readable asset/font manifests (`graphics/fonts/grado/manifest.json`,
  `examples/restoration-of-grado/assets/manifest.json`) cross-checked by
  automated release verifiers so `NOTICES.md` and release docs never drift from
  actual compiled counts.
- Preserve explicit, machine-checked non-bypass fields (`bypassed: false`,
  `recorded_by_owner: false`, `status: pending_master_merge`) whenever
  post-merge CI or physical hardware / human AV/UX judgment remains open.

## Verification Commands

```bash
# Run M13 pre-merge / non-release checks (manifest fixture, registry, read-only worktree plan, honest pre-merge status)
python3 examples/restoration-of-grado/m13/verify_m13_slice.py check-all

# Verify a staged production RC package directory against legal FE8U rev-0 base ROM, exact-master qualified primary ROM, and live M12 qualification execution (--run-m12-qualification; imported --m12-qualification JSON reports are schema-only and cannot grant authoritative qualification)
python3 examples/restoration-of-grado/m13/verify_m13_slice.py check-manifest \
  --package-dir /path/to/staged-rc-package \
  --base-rom /path/to/legal-fe8u-rev0.gba \
  --expected-target-rom /path/to/exact-master-primary.gba \
  --run-m12-qualification

# Generate a post-merge --evidence JSON template populated with all 32 dependent_issues, retrospective, manual_testing_boundary criterion slots, and the live read-only worktree_cleanup plan; then fill in observed master_build_run_id, remote_completion_check_passed, and owner-recorded manual-testing comment evidence_url / actual_result / outcome fields
python3 examples/restoration-of-grado/m13/verify_m13_slice.py emit-evidence-template \
  --master-commit "$(git rev-parse origin/master)" \
  --master-build-run-id 123456789 \
  --preserve /absolute/active-agent-worktree \
  --output build/m13-post-merge-evidence.json

# Inspect authoritative delivery/manual/worktree evidence standalone (strictly evidence-only: returns authoritative_evidence_only with publish_ready_for_closure=false, release_qualified=false, published_artifact_verified=false)
python3 examples/restoration-of-grado/m13/verify_m13_slice.py check-completion \
  --evidence build/m13-post-merge-evidence.json \
  --preserve /absolute/active-agent-worktree \
  --verify-authoritative

# Run full authoritative post-merge release verification (100% read-only by default; pass opt-in --apply-worktree-cleanup-target <path> paired with --preserve <path> to execute scripts/workflow_pilot/worktree_cleanup.py --apply live and bind observed removals)
python3 examples/restoration-of-grado/m13/verify_m13_slice.py check-all \
  --package-dir /path/to/staged-rc-package \
  --base-rom /path/to/legal-fe8u-rev0.gba \
  --expected-target-rom /path/to/exact-master-primary.gba \
  --run-m12-qualification \
  --evidence build/m13-post-merge-evidence.json \
  --preserve /absolute/active-agent-worktree \
  --verify-authoritative

# Run M13 focused behavioral unit tests (positive + all fail-closed negative controls)
python3 -m unittest scripts.localization.game_catalog.tests.test_grado_m13_publish -v

# Run doc governance, tracked-artifact guard, and full Grado regression suites
python3 scripts/check_docs.py --check
python3 scripts/artifact_guard.py --revision HEAD
python3 -m unittest discover -s scripts/localization/game_catalog/tests -p 'test_grado_*.py' -v
```

## Tester-Facing Case (`TC-GRADO-M13-001`)

- **Case ID:** `TC-GRADO-M13-001` (Issue `#341`, Umbrella `#311`, Authorization `#534`)
- **Tester-facing contract mapping:** `TEST-COPYRIGHT-PACKAGING`, `TEST-REGRESSION-SUITE`.
- **Supported profiles:** `FE8_PROJECT=restoration-of-grado` across all 5 declared profiles — `primary` (published 32 MiB trilingual `en`/`ja`/`zh-Hans`, default `en`, epoch `256`, `contingency_required=false`), `en-backup`, `ja-backup`, `zh-Hans-backup`, and `reference` (16 MiB isolation control); unselected default control `FE8_PROJECT=default`.
- **Prerequisites & clean state:** Clean repository checkout with Python 3 and Git (Linux `/proc` for live `worktree_cleanup.py` mount/process inspection); for full production `--package-dir` qualification with `--run-m12-qualification`, build both `FE8_PROJECT_PROFILE=primary` and `FE8_PROJECT_PROFILE=reference` (`MODERN_CONFIG=release MODERN_ABI=aapcs`) so primary ROM/ELF (`build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.{gba,elf}`) and reference ROM/ELF (`build/projects/restoration-of-grado/reference/release/aapcs/fireemblem8.{gba,elf}`) exist at M12's default build paths alongside a locally obtained legal FE8U rev-0 `--base-rom` (deterministic synthetic 16 MiB → 32 MiB `bps_patch` roundtrip executes automatically in host-only CI as an explicitly non-release `synthetic_fixture` check without commercial ROM files).
- **Exact steps:**
  1. Run `python3 examples/restoration-of-grado/m13/verify_m13_slice.py check-manifest` (or `--package-dir <dir> --base-rom <fe8u.gba> --expected-target-rom <primary.gba> --run-m12-qualification` for full M12 `verify_m12_rc_package` package-directory auditing, live M12 qualification against the built primary/reference ROMs and ELFs, and exact bytewise target ROM binding) to validate all 5 package members, `NOTICES.md`, `README.md`, `SHA256SUMS.txt`, canonical `manifest.json`, bit-for-bit `bps_patch.apply_patch` roundtrip, authoritative primary/release/AAPCS `ExpansionMetadata` + `build_commit == git_commit` binding, `save_compat_epoch == 256`, `contingency_required == false`, honest `beta_manual_criteria_status`, and zero restricted raw content via `scripts/artifact_guard.py --revision HEAD`.
  2. Run `python3 examples/restoration-of-grado/m13/verify_m13_slice.py check-docs` to validate parsed `docs/test-cases/registry.json` (`M0A`..`M13` complete Grado sequence), parsed `docs/documentation-inventory.md`, all 5 profiles via `scripts/modernize/expansion_config.py`, real font/portrait provenance manifests (`graphics/fonts/grado/manifest.json` & `examples/restoration-of-grado/assets/manifest.json`), and `NOTICES.md` + `m13/README.md` structure without fabricated master SHAs or CI run IDs.
  3. Run `python3 examples/restoration-of-grado/m13/verify_m13_slice.py check-worktree` to invoke `scripts/workflow_pilot/worktree_cleanup.py` strictly in read-only planning mode (`apply=False`) and validate `allocated_bytes`, retained `reasons`, active-workspace preservation, and absence of fabricated freed-byte totals (bounded current-checkout/+`master` for pre-merge checks; all registered worktrees via `git worktree list --porcelain` during authoritative post-merge completion).
  4. Run `python3 examples/restoration-of-grado/m13/verify_m13_slice.py check-completion` (evidence-only: reports `pending_master_merge` pre-merge, `schema_valid_only` offline, or `authoritative_evidence_only` with `publish_ready_for_closure: false`, `release_qualified: false`, `published_artifact_verified: false` under `--verify-authoritative`) and `check-all` with `--package-dir <dir> --base-rom <fe8u.gba> --expected-target-rom <primary.gba> --run-m12-qualification --evidence <path> --preserve <active-path> --verify-authoritative` for full authoritative release qualification and closure readiness.
  5. Run `python3 -m unittest scripts.localization.game_catalog.tests.test_grado_m13_publish -v`, `python3 scripts/check_docs.py --check`, `python3 scripts/artifact_guard.py --revision HEAD`, and `python3 -m unittest discover -s scripts/localization/game_catalog/tests -p 'test_grado_*.py' -v`.
- **Observable expected results:**
  - `check-manifest` passes with exact 64-hex SHA-256 identities, bit-for-bit BPS roundtrip, authoritative primary/release/AAPCS embedded metadata + `build_commit == git_commit` binding, `save_compat_epoch == 256`, `contingency_required == false`, explicit `package_qualification_mode` / `expected_target_bound` / `package_audit_eligible` (`true` with `qualification_status: "package_audit_passed_pending_release_gates"` on a target-bound production package when `--run-m12-qualification` passes live against the built primary/reference ROMs and ELFs, `false` otherwise) while ALWAYS keeping `release_qualified: false` in standalone `check-manifest` (reserving `release_qualified: true` strictly for completed `check-all` gates), and `0` `artifact_guard.py` findings on `HEAD`.
  - `check-docs` confirms every Grado case from `M0A` through `TC-GRADO-M13-001` is registered and resolves cleanly, all 5 profiles resolve to epoch `256`, and `NOTICES.md` / `m13/README.md` match actual font (`7,829` glyphs: `7,806` FEHRR + `23` FEBuilderGBA fallback) and portrait (`31` packages: `4` aliases + `27` generated including `CHAR-ODO`, `CHAR-PERRIN`, `CHAR-RODERICH`, `CHAR-INGRID`) manifests.
  - `check-worktree` executes `worktree_cleanup.py` in `dry-run` mode only, retains active/coordinator workspaces with explicit reasons, and emits zero fabricated freed-byte totals.
  - `check-completion` / `check-all` returns explicit `"status": "pending_master_merge"` pre-merge, `"schema_valid_only"` (`publish_ready_for_closure: false`, `remote_completion_check_passed: false`, `published_artifact_verified: false`, `release_qualified: false`, `manual_handoff_verified: false`, `worktree_cleanup_complete: false`) for offline caller JSON without authoritative observation, `"authoritative_evidence_only"` (`publish_ready_for_closure: false`, `release_qualified: false`, `published_artifact_verified: false`, `manual_handoff_verified: false`) for standalone `check-completion --verify-authoritative` without an audited production package and qualified target ROM, `"pending_worktree_cleanup"` when any registered worktree is omitted from the report, freshly assessed as `eligible`, or claims an unobserved `"removed"` row (`unverified_historical_removal`; default `--verify-authoritative` stays read-only while opt-in `--apply-worktree-cleanup-target <path>` paired with `--preserve <path>` executes `worktree_cleanup.py --apply` live ONLY AFTER `origin/master`, GitHub `refs/heads/master`, exact-`master` Build CI, and `make remote-completion-check` all pass, skipping apply and recording `apply_skipped_due_to_completion_gate_failure: true` on any completion-gate failure), `"pending_manual_handoff"` until both `physical_gba_hardware` and `human_visual_audio_ux` are bound strictly to registered case `TC-GRADO-M13-001` with authoritatively observed `laqieer`-authored accepted completion comments (declaring `manual_criterion` / `manual_criteria` covering the evaluated criterion and valid `evidence_url` inside the comment itself) strictly following a unique, unambiguous **latest** matching `.github/manual-testing-handoff.json` activation comment (declaring matching `manual_criterion` / `manual_criteria` and `positive_artifact_sha256` equal to the audited production `target_rom_sha256`, rejecting unrelated cases, `cross_criterion_replay`, `positive_artifact_sha256_mismatch`, `ambiguous_same_second_latest_activation` across incomparable comment streams, and `superseded_activation` in both auto-discovery and explicit-URL paths), reconciled chronologically across both issue comments and PR review comments for every PR target (including `/issues/` URL aliases) with zero later owner rejections, passing `open_pr_head_validation` (`open_pr_head_changed` rejected on open PRs whose live `head.sha != commit`), and completing `.github/manual-testing-handoff.json` label and temporary-assignee cleanup on every reconciled target (`manual_handoff_label_not_removed` while `waiting-for-manual-testing` remains; `temporary_assignee_not_removed` while `laqieer` remains assigned without `other_ownership: true` + nonblank `ownership_reason`, and `forbidden_ownership_reason` if `ownership_reason` is supplied with `other_ownership: false`), `"pending_authoritative_delivery"` when `origin/master`, Build CI, `remote-completion-check` (`remote_completion_check_passed` derived strictly from the observed commit-bound gate result), or any of the 32 dependent issues (`#312`–`#340`, `#369`, `#374`, `#375`) is not green/closed/completed, `"pending_dependent_delivery_evidence"` when any closed dependency lacks its verified issue-specific merged delivery PR (GraphQL `closedByPullRequestsReferences`, closing keyword parsed after stripping CommonMark blockquotes, ```` ``` ````/`~~~` fences, indented code blocks, and inline backtick spans of any length in both discovery and live-body recheck, or owner Design closing comment for the 10 Design-repo issues `#312`, `#317`–`#324`, and `#369` — rejecting mere `Depends on #N`/`Part of #N` cross-references and restricting caller hints strictly to verified candidates — plus `git merge-base --is-ancestor` and green exact-master automatic `push` Build CI run for the 22 implementation issues), `"pending_qualified_target_binding"` (`expected_target_bound: false`, `release_qualified: false`) when `--expected-target-rom` is omitted on a production package, `"pending_production_package"` (`release_qualified: false`) for synthetic/metadata-only/unstaged/wrong-commit packages, `"pending_release_publication"` (`published_artifact_verified: false`, `publish_ready_for_closure: false`) when no non-draft published Grado GitHub Release with `resolved_tag_commit == master_commit` (peeling annotated tags via `git/ref/tags/{tag}` and `git/tags/{sha}`; allowing branch-valued `target_commitish` on existing-tag releases while still rejecting a conflicting 40-hex `target_commitish`) matches the audited production package's 5 assets and SHA-256 digests, and `"status": "complete"` (`publish_ready_for_closure: true`, `published_artifact_verified: true`, `release_qualified: true`, `expected_target_bound: true`, `authoritatively_verified: true`) **only** via `check-all` when every gate passes.
- **Negative controls:**
  - `--package-dir` fails closed when `--base-rom` is missing, when a required file (`.bps`, `NOTICES.md`) is missing, when an extra/restricted file (`extra.gba`) is present, or when `--expected-target-rom` bytes differ from the BPS-reconstructed ROM; a self-consistent production package with an unverified/invalid target ROM and omitted `--expected-target-rom` stays `release_qualified: false` (`pending_qualified_target_binding`).
  - Committing a restricted `.gba`/`.bps`/`.elf` binary in a temporary Git repo fails `check_m13_artifact_guard` (`M13VerificationError` via `scripts/artifact_guard.py`).
  - Corrupted BPS bytes, mismatched ROM/patch SHA-256, `save_compat_epoch != 256`, or `contingency_required == true` fails `verify_m13_release_manifest` loudly.
  - Omitted or `null` `worktree_cleanup` fails loudly; in authoritative mode, evidence JSON listing only the coordinator while another registered worktree exists is rejected (`pending_worktree_cleanup`), any live registered worktree freshly assessed as `eligible` blocks completion even if omitted from the evidence JSON, and any caller-supplied `"removed"` row not bound to a live `worktree_cleanup.py --apply` observation (including extra fabricated `"removed"` rows alongside real `--apply-worktree-cleanup-target` removals) is rejected as `unverified_historical_removal`; `--apply-worktree-cleanup-target` without `--verify-authoritative` or `--preserve` fails loudly without mutating, and if `make remote-completion-check` or exact-`master` Build CI fails, apply is never invoked (`apply_skipped_due_to_completion_gate_failure: true`) and eligible worktrees remain intact; active, dirty, or ambiguous worktrees marked `eligible`/`removed` fail `validate_worktree_cleanup_plan` loudly.
  - Caller-supplied post-merge JSON alone never returns `complete`, `publish_ready_for_closure: true`, `remote_completion_check_passed: true`, `published_artifact_verified: true`, `manual_handoff_verified: true`, or `worktree_cleanup_complete: true` (returns `schema_valid_only`); standalone `check-completion --verify-authoritative` (without audited production package and qualified target ROM) NEVER returns `complete`, `manual_handoff_verified: true`, or `publish_ready_for_closure: true` (returns `authoritative_evidence_only`, `release_qualified: false`, `published_artifact_verified: false`); mismatched authoritative `origin/master` SHA, non-green `Build CI` run, failed `make remote-completion-check` (explicitly reporting `remote_completion_check_passed: false`), or any still-open foundational or milestone dependent issue (e.g. `#317`, `#325`, `#340`, `#375`) blocks completion (`pending_authoritative_delivery`), and any closed dependency missing a verified issue-specific merged delivery PR (rejecting `"Depends on #340"` PRs, closing keywords wrapped in `~~~` / ```` ``` ```` fences, inline backticks of any length, or 4-space/tab indented code blocks in both discovery and live-body recheck, and unrelated cross-referenced Design PRs even when passed as caller `pr_number` hints), master ancestry, or green exact-master Build CI (`#340`) blocks completion (`pending_dependent_delivery_evidence`).
  - Unrecorded (`recorded_by_owner: false`), rejected (`outcome: "rejected"`), unrelated-case (`case_id != "TC-GRADO-M13-001"`), commit-mismatched, blank-result, or bare issue-URL `evidence_url` manual-handoff evidence holds completion (`pending_manual_handoff`, `publish_ready_for_closure: false`); in authoritative mode, incomplete activation comments (missing artifact identities, `environment`, `clean_state`, numbered `steps`, `expected`, or `requested_judgment`, or sharing identical positive/control artifact SHA-256/path), missing/unknown/mismatched `manual_criterion` / `manual_criteria` declarations (including replaying a `physical_gba_hardware`-only activation + owner acceptance under `human_visual_audio_ux`, rejected as `cross_criterion_replay`), same-commit activations whose `positive_artifact_sha256` belongs to a different profile instead of the audited production `target_rom_sha256` (`positive_artifact_sha256_mismatch`), owner completion comments omitting `evidence_url`, non-owner (`author != "laqieer"`) completion comments, nonexistent/404 comment URLs, activation `case_id`/`commit` mismatches, malformed `updated_at` timestamps, activation comments edited at or after owner acceptance (`activation_edited_after_completion`, requiring a fresh owner acceptance after the edit), incomparable same-second latest activations across `issue_comment` and `pull_review_comment` streams or involving post-creation edits (`ambiguous_same_second_latest_activation`), renewed activations posted after an earlier acceptance (`activation A -> acceptance B -> renewed activation C`, both auto-discovery and explicit `activation_comment_url=A`, rejected as `superseded_activation`), open PRs (both direct `/pull/<num>` URLs and `/issues/<num>` PR aliases) whose live `head.sha` advanced beyond the handoff commit (`open_pr_head_changed`), closed/superseded linked PRs with prior `waiting-for-manual-testing` label history or handoff activation/rejection comments even after label and temporary-assignee removal, and any later or post-acceptance edited owner `"rejected"` comment on the same timeline — including a later `#discussion_r...` PR review rejection following either a `/pull/<num>#issuecomment-...` or `/issues/<num>#issuecomment-...` acceptance (both automatic activation discovery and explicit activation URL) — all keep the manual hold active; `bypassed: true` or agent hardware claims fail loudly.
  - Synthetic base ROMs, synthetic fixtures, metadata-only `--manifest` checks, missing `--package-dir`, missing `--expected-target-rom`, and packages/targets with `git_commit != master_commit` or `build_commit != master_commit` keep `release_qualified: false` and `publish_ready_for_closure: false`; a locally staged target-bound production package with no observed published Grado GitHub Release, a draft release, a conflicting 40-hex `target_commitish` SHA, a release whose `target_commitish == master_commit` while its resolved tag commit (`resolved_tag_commit`, after peeling annotated tags) differs from `master_commit`, or a release whose `.bps` patch or `manifest.json` SHA-256 differs from the audited package stays `published_artifact_verified: false` and `status: "pending_release_publication"`.
  - Missing/empty/placeholder retrospective sections or fabricated freed-byte fields (`freed_bytes` / `total_freed_bytes`) fail loudly.
- **Dependencies & conflicts:** Stacked on M12 (`#340`), isolated under `examples/restoration-of-grado/` and tests/docs registries; reuses existing `examples/restoration-of-grado/m12/verify_m12_slice.py`, `scripts/modernize/bps_patch.py`, `scripts/modernize/patch_release.py`, `scripts/artifact_guard.py`, `scripts/check_docs.py`, and `scripts/workflow_pilot/worktree_cleanup.py` without altering `FE8_PROJECT=default` or CI workflows.
- **Automation mapping:** Automated end-to-end by `examples/restoration-of-grado/m13/verify_m13_slice.py` and `scripts/localization/game_catalog/tests/test_grado_m13_publish.py`.
- **Known limitations & manual-testing boundary:**
  - Pre-merge evaluation cannot prove post-merge `master` commit SHA, automatic exact-`master` consolidated Build CI run ID, or `make remote-completion-check`; those are observed authoritatively via `--verify-authoritative` by the delivery coordinator after merge.
  - Physical GBA hardware / flashcart boot & SRAM battery persistence (`physical_gba_hardware`) and subjective human visual, portrait, audio/BGM mixing, pacing, and UX judgment (`human_visual_audio_ux`) remain explicitly held under `.github/manual-testing-handoff.json` (`waiting-for-manual-testing`, `bypassed: false`, `recorded_by_owner: false`, `status: pending_manual_handoff`) until `@laqieer` records accepted exact-commit GitHub evidence.
  - `#534`-authorized independent AI `TEST-I18N-LQA` remains explicitly distinct from human native-speaker review.
