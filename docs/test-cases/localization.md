# Localization and locale-persistence feature cases

These procedures cover the shipped expansion and full-game localization
framework from [issue #18](https://github.com/laqieer/fireemblem8-expansion/issues/18),
backfilled by [issue #56](https://github.com/laqieer/fireemblem8-expansion/issues/56).
They use only documented modern AAPCS source profiles and existing semantic
probes, fixtures, and libmGBA scenarios. They do not require the optional
all-features artifact from issue #49.

`qps-ploc` is a deterministic test transform, not a translation. Functional
selection and rendering evidence is automated; linguistic quality and
comparison of rendered CJK artwork to authorized regional artwork remain
separate human judgments.

## TC-LOCALIZATION-AUTHORED-SCOPE-001: Scope deterministic authored validation

- **Feature / originating issue:** `full-game-localization` /
  [#344](https://github.com/laqieer/fireemblem8-expansion/issues/344).
- **Supported configuration or artifact:** the repository's CPython 3.12 host
  test profile, explicit JA-only,
  ZH-only, and unchanged default both-locale scope.
- **Prerequisites and clean starting state:** run from the repository root
  with CPython 3.12 and Git available and the existing committed manifest/source
  inputs. Do not edit stock catalogs or the real Git index. The regression
  creates its own ignored source fixture and alternate index.

### Actions

1. Run
   `python3 -m unittest scripts.localization.tests.test_authored_catalogs -v`.
2. Exercise the public read-only interface:

   ```python
   from pathlib import Path
   from scripts.localization.game_locales.authored import check_authored_catalogs

   check_authored_catalogs(Path.cwd(), locales=("ja",))
   check_authored_catalogs(Path.cwd(), locales=("zh-Hans",))
   check_authored_catalogs(Path.cwd())
   ```

3. In the isolated regression, observe each staged catalog's visible payload
   changed in turn. Checking only the other locale succeeds; requesting the
   changed locale, or using the default full scope, raises
   `AuthoredCatalogError`. Empty, repeated, unknown and invalid scope values
   reject before any missing source is read.
4. Run `python3 -m unittest scripts.workflow_pilot.tests.test_review_subjects.AuthoredCaseFamilyTests -v`
   for the separate indexed-procedure source contract.

### Expected result

Scoped generated catalog content equals its committed default counterpart.
The default still checks both JA/ZH catalogs and retains cross-locale key
parity. Only the requested catalogs are returned or checked.

### Negative control

A stale unrequested catalog does not block the selected scope, but a stale
requested catalog and the complete default scope both reject that drift.
Invalid scopes reject before missing inputs are read. The default control
therefore cannot silently suppress either locale's check.

### Interactions and save compatibility

Existing manifest, mapping, terminology, shard and generated-catalog contracts
remain authoritative.
There are no additional feature conflicts, runtime fields or save migrations.
Default CLI/writer behavior is unchanged.

### Automation

`python3 -m unittest scripts.localization.tests.test_authored_catalogs -v`
exercises the real builder/checker, parsed generated content and adversarial
staged files. It does not infer behavior from comments or helper spelling.
There is no subjective manual criterion in this host case.

The procedure-source command checks the canonical case owner, retained nonempty template
sections, the localization consumer's declared case-set equality and the
exact indexed procedure anchor. The existing `ReviewTools` subject
`authored-scope-case` is limited to those parsed public-format predicates.
Its existing heading reader and real locale-case consumer function are fixed
by the selected tool revision. The consumer receives only the captured literal
candidate case-map data; candidate programs are never executed or interpreted
as an assertion/dataflow language. Role-specific semantic
inputs remain distinct from the existing worker staging union. These checks
are not translated-content or native/ROM evidence; Git records source and
history, not behavior. The real builder/checker controls above remain separate.

The unreleased recursive `authored-case-binding` subject was removed rather
than extending a second fixture/program interpreter to prove the first.
Its five generated and five wire selectors now reject as unavailable with
zero checks, before any candidate program can execute. The regression places
an executable marker program at the former capture path and verifies both
nonexecution and closed subject lookup. This is explicit removal evidence,
not semantic repair credit for an unavailable historical origin.
The four remaining canonical metadata roles retain their actual source
inputs and original failing-catalog controls. A backend failure still has zero
semantic credit; no passing current source manufactures a failing origin.

Guide navigation remains ordinary documentation, checked by the existing
repository-wide documentation/link checks, not a second rendering predicate
inside source-family admission. The case registry still binds the canonical
feature, document and procedure anchor. Removing the task-only guide parser
does not remove that indexed contract, the actual guide link or any final
documentation gate; no Markdown package or block interpreter is introduced.
The anchor is checked as catalog content, not baked into member identity:
a stale anchor rejects but can produce real repaired-origin evidence through
the actual catalog's before/after Git trees.
Equivalent consumer `read_text`/`read_bytes` calls and equality operand order
do not change the captured literal case-map contract.
Harmless local-variable renames in the selected trusted consumer remain valid.
Equivalent formatting, local names and operand order are reviewed-program
inputs, not candidate-supplied test code or arbitrary pass labels.

### Cleanup and limitations

Only the regression's owned temporary fixture/index are removed; stock files
and the real index remain unchanged. No emulator, linguistic judgment or
production glyph/resource acceptance is established by this host case.

## TC-CI-POPUP-EVIDENCE-001: Verify localized popup composition

- **Feature / originating issue:** `localized-text-input-ui` /
  [#464](https://github.com/laqieer/fireemblem8-expansion/issues/464).
- **Supported configuration or artifact:** the modern host-native text-consumer
  profile with Japanese and Simplified Chinese message stubs.
- **Prerequisites and clean starting state:** use a clean, isolated source
  checkout with Python 3 and a host C compiler. Do not run another text-consumer
  test in that checkout concurrently: its temporary build directory is shared.

### Actions

1. Run:

   ```sh
   python3 -m unittest scripts.texttools.tests.test_text_consumers_native.TextConsumerNativeTests.test_popup_prefixes_compose_before_actual_item_names -v
   ```

2. In separate disposable copies, change each got/stole prefix to the other
   prefix in `src/popup.c`; change each drop/send wrapper prefix to the other
   in `src/popup2.c`, retaining the original IDs in a comment; and change each
   got/stole/drop/send punctuation ID to the other of `0x011` and `0x022`.
   Run the same command after each single change.
3. In a clean disposable copy, change `POPUP_MSG(0x008)` to `POPUP_MSG(0x8)`
   and the drop wrapper's `0x00F` to `0xF`. Run the same command.

### Expected result

The clean and equivalent-format copies pass. In both languages, actual
got/stole instruction arrays and drop/send wrappers compose the expected
prefix, item and suffix, select the expected message IDs, and forward the
item and parent to the wrapper's consumers.

### Negative control

Every changed prefix or punctuation ID fails the native command, including
wrapper changes hidden by comments. The two punctuation IDs produce the same
stubbed glyph, so the recorded message IDs distinguish them. Before this
change, the source audit and native test both accepted the wrong drop/send
prefixes hidden in comments.

### Interactions and save compatibility

The existing native compiler, popup sources and text-consumer driver are
required. Other localization, generated-data, feature and save contracts are
unchanged; no save migration, ROM/RAM or archival behavior change is involved.
Concurrent changes to the popup sources or localization test recipe must
preserve the same compiled behavior.

### Automation

The command above compiles the real popup sources and asserts their output,
message lookups, item argument and wrapper parent in both stub locales.
The mutation copies exercise the same compiled test; no source spelling is
used as behavior evidence. There is no subjective manual criterion.

### Cleanup and limitations

Remove only the disposable copies created for these controls. The unittest
removes its own build directory. This is host evidence with stubbed messages,
not target-ROM, glyph rendering or linguistic-quality evidence.

## Issue #104 semantic evidence mapping

Issue [#104](https://github.com/laqieer/fireemblem8-expansion/issues/104)
replaced the localization/font/static-graphics audit's source-spelling
assertions with the existing generated-output, compiler/linker, codec, and
native-consumer evidence below. The mapping covers all 53 audit records.
Private helper names, source ordering, literal formatting, and line placement
are not acceptance evidence: a spelling-only refactor remains green, while a
bad catalog payload, malformed asset, missing glyph, disabled locale payload,
or unsafe runtime behavior fails the listed check.

| Audited test surface | Semantic replacement or named static contract |
| --- | --- |
| `scripts/fonttools/cjk/tests/test_cjk_fonts.py` (six records) | `python3 -m scripts.fonttools.cjk check` regenerates inventory and decodes the font/asset binary contracts. Hashes, SFNT metadata, glyph maps, widths, and package signatures are externally consumed artifact contracts. |
| `scripts/localization/game_catalog/tests/runtime/test_localized_game_text_runtime.py` and `test_generate_real.py` (four records) | Generated reports are parsed as structured data; `test_native_compile.py` compiles and links each locale payload, and the runtime driver decodes it through the real C implementation. |
| `scripts/localization/game_catalog/tests/test_modern_integration.py` (three records) | Generated profile metadata is produced by the real configuration target. It proves the effective locale mask, default locale, and configuration fingerprint rather than Make recipe spelling. |
| `scripts/localization/tests/test_authored_event_expansion.py`, `test_authored_help_shop_shards.py`, `test_combined_coverage.py`, `test_febuilder_alignment.py`, `test_game_locale_crosswalk.py`, and `test_structural_completion.py` (eight records) | Catalog, shard, and mapping documents are parsed and validated by their owning builders. Command tests use successful validator execution; they do not pin a status sentence. |
| `scripts/localization/tests/test_debugtools_localization.py` (three records) | Decoded localized strings are measured against the actual allocation geometry for every supported locale. Invalid widths and missing payloads fail without relying on debug-menu declaration spelling. |
| `scripts/localization/tests/test_ja_raw_origin.py`, `test_raw_surface_closure.py`, and `test_schema.py` (eight records) | Provenance is checked through parsed Merkle/object records and catalog resolution; the native resolver exercises locale fallback and runtime selection. |
| `scripts/localization/tests/test_localized_ui_graphics.py` (seven records) | `extract_ui_graphics.check()` regenerates and byte-compares the registry, decodes each indexed PNG/TSA asset, and validates source hashes and surfaces. The named CJK runtime fingerprint is a target-ROM behavioral oracle, including its rejected zh-Hans pre-fix value. |
| `scripts/localization/tests/test_sio_localization.py` (one record) | The host executable compiles the real transfer path and verifies its locale-independent shared-buffer behavior. |
| Retired `scripts/texttools/tests/test_text_consumer_audit.py` and `test_text_consumers_native.py` (twelve records) | `test_text_consumers_native.py` compiles real dialogue, CG, help-box, popup, SIO, class, and tactician consumers and executes valid, malformed, overflow, locale, and guard-byte controls. Its popup test exercises actual wrappers and message IDs, replacing the source-order assertion as well as earlier source walking and fixed-slot spelling checks. |
| `scripts/texttools/tests/test_legacy_text_source.py` (one record) | The `## MSG_*` records are the documented externally consumed legacy text-source grammar. Its parser result is the named static-format exception: the test proves the emitted legacy source excludes only the declared modern suffix. |

## TC-LOCALIZATION-001: Default English and single-locale auto-select

- **Feature / originating issue:** `expansion-locale-selection` /
  [#18](https://github.com/laqieer/fireemblem8-expansion/issues/18) and
  [#56](https://github.com/laqieer/fireemblem8-expansion/issues/56).
- **Supported configuration or artifact:** modern AAPCS debug and release
  default profile, `EXPANSION_ENABLED_LOCALES=en`, 16 MiB.
- **Prerequisites and clean starting state:** start at the repository root
  with libmGBA available. The mapped scenarios create a blank SRAM image and
  the reachable `UNSET` preference fixture under the ignored build root.

### Actions

1. Run
   `make expansion-modern-localization-runtime-debug-check MODERN_CONFIG=debug MODERN_ABI=aapcs`.
2. Run
   `make expansion-modern-localization-runtime-release-check MODERN_CONFIG=release MODERN_ABI=aapcs`.
3. From a clean default ROM, boot past the health/safety sequence and open
   Configuration; attempt Right on the only Language value.

### Expected result

The blank-SRAM and `UNSET` routes never show the first-start selector. The
semantic probe records English as the only enabled locale, no visible prompt,
and no settings submenu; Right is a no-op for the single language row.

### Negative control

This is the default English-only control: no real locale payload is selected
or linked. A multi-locale selector must not appear merely because SRAM is
blank, and a single-locale row must not expose a redundant submenu.

### Interactions and save compatibility

The case is independent of optional gameplay and presentation flags. It uses
the existing preference subrecord only; no save layout, migration, epoch, or
config-default change is made.

### Automation

- `python3 -m unittest tools.gba-playtest.tests.test_locale_tester_cases -v`
  — `tools/gba-playtest/tests/test_locale_tester_cases.py`.
- `make expansion-modern-localization-runtime-debug-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  — `tools/gba-playtest/scenarios/locale-blank-sram-no-selector-default-modern-debug.json`.
- `make expansion-modern-localization-runtime-release-check MODERN_CONFIG=release MODERN_ABI=aapcs`
  — `tools/gba-playtest/scenarios/locale-auto-select-single-locale-modern-release.json`.

### Cleanup and limitations

Use `make clean_fast` only to remove build artifacts. Delete or regenerate
the ignored scenario SRAM before a manual rerun; no committed save or
savestate is used.

## TC-LOCALIZATION-002: Selector, inline configuration, More, and pseudo locale

- **Feature / originating issue:** `expansion-locale-selection` /
  [#18](https://github.com/laqieer/fireemblem8-expansion/issues/18) and
  [#56](https://github.com/laqieer/fireemblem8-expansion/issues/56);
  Configuration ABI layout evidence:
  [#448](https://github.com/laqieer/fireemblem8-expansion/issues/448).
- **Supported configuration or artifact:** `en,qps-ploc` modern debug/release
  16 MiB profile, CJK `en,ja,zh-Hans` 32 MiB profile, and European
  `en,fr,de,es,it` 32 MiB profile.
- **Prerequisites and clean starting state:** use blank SRAM for first start,
  or the generated `valid_explicit_en.sav` fixture to enter Configuration
  without a first-start prompt.

### Actions

1. Run
   `make expansion-modern-localization-runtime-multi-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
   and repeat it with `MODERN_CONFIG=release`.
2. In the two-locale profile, choose **Pseudo (Test)** at first start, then
   navigate Prep Map -> Options -> Configuration -> Language and use
   Right, Left, Right.
3. In an all-language build, verify that the Config row shows its inline
   values first, open **More** only for values beyond the inline slots, and
   exit with Back without choosing a new row.

### Expected result

Multi-locale blank SRAM shows a blocking selector. A real choice updates the
selected/current stable locale ID, cache generation, and stored preference.
The two-locale Config route changes inline and never opens settings; the More
route lists only non-inline values, and Back leaves the selected locale and
preferences unchanged. Pseudo is always labelled **Pseudo (Test)**.

### Negative control

The one-locale profile from `TC-LOCALIZATION-001` remains selector-free and
has no More route. `qps-ploc` is never treated as a production language or a
hand-authored translation.

### Interactions and save compatibility

The selected locale uses the existing preference record and invalidates both
expansion and full-game caches only after an actual change. There are no
feature conflicts and no save migration.

### Automation

- `python3 -m unittest tools.gba-playtest.tests.test_expansion_language_menu.ExpansionLanguageMenuDecisionHostTests tools.gba-playtest.tests.test_locale_tester_cases -v`
  — `tools/gba-playtest/tests/test_expansion_language_menu.py`.
- `python3 -m unittest tools.gba-playtest.tests.test_expansion_language_menu.GameOptionAbiUnchangedTests -v`
  — compiled host and ARM7TDMI AAPCS `Selector`/`GameOption` sizes,
  `offsetof` checks, exact field count/order/types, 4-element `selectors`
  bound, and `MODERN`-guarded `GAME_OPTION_LANGUAGE` enum mapping (the host
  probe distinguishes host function-pointer layout from the exact 8-byte
  `Selector` / 40-byte `GameOption` ARM AAPCS check, which skips cleanly when
  `arm-none-eabi-gcc` is absent).
- `make expansion-modern-localization-runtime-multi-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  — `tools/gba-playtest/scenarios/locale-selector-multi-switch-qps-modern-debug.json`.
- `make expansion-modern-localization-runtime-multi-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  — `tools/gba-playtest/scenarios/locale-settings-real-navigation-multi-modern-debug.json`.

### Cleanup and limitations

Regenerate the named fixture or use clean SRAM before a different
first-start selection. The test verifies state, persistence, and supported
menu routes; it does not evaluate translation quality.

## TC-LOCALIZATION-003: Production expansion and full-game locale catalogs

- **Feature / originating issue:** `full-game-localization` /
  [#18](https://github.com/laqieer/fireemblem8-expansion/issues/18) and
  [#56](https://github.com/laqieer/fireemblem8-expansion/issues/56);
  host test reuse: [#387](https://github.com/laqieer/fireemblem8-expansion/issues/387).
- **Supported configuration or artifact:** named 32 MiB CJK, European, and
  all-locale modern AAPCS profiles.
- **Prerequisites and clean starting state:** repository root, host compiler,
  and libmGBA for the runtime scenarios. Start each selector run with blank
  SRAM.

### Actions

1. Run `make game-localization-check` and `make game-localization-test`.
2. Run
   `python3 -m unittest scripts.localization.game_catalog.tests.test_generate_real.DefaultCatalogFixtureTests -v`
   to check the host fixture's class-run lifetime and failure handling.
3. Run
   `make expansion-modern-localization-runtime-cjk-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
   and
   `make expansion-modern-localization-runtime-eu-check MODERN_CONFIG=debug MODERN_ABI=aapcs`.
4. In the named profile, select English, Japanese, Simplified Chinese, French,
   German, Spanish, and Italian in turn; inspect one expansion UI surface and
   one ordinary full-game message route for the selected profile.

### Expected result

Every real locale has a populated expansion catalog and all 3,414 full-game
entries with zero unresolved or production fallback rows. The CJK scenarios
commit JA (ID 1) and ZH (ID 2); the European selector commits French (ID 3)
from five rows. English remains the explicit fallback locale.

### Negative control

The 16 MiB English-only ROM deliberately contains no real-locale game
payload. A disabled or absent locale is unavailable rather than silently
selecting an unintended catalog. A failed catalog construction is not cached,
and a later class run rebuilds from changed inputs.

### Interactions and save compatibility

The expansion catalog and full-game catalog are separate inputs selected by
the same profile. Locale selection uses the existing preference record; no
message ID, locale ID, save layout, or compatibility epoch changes.

### Automation

- `python3 -m unittest scripts.localization.tests.test_catalog scripts.localization.tests.test_eu_localization tools.gba-playtest.tests.test_locale_tester_cases -v`
  — `scripts/localization/tests/test_eu_localization.py`.
- `python3 -m unittest scripts.localization.game_catalog.tests.test_generate_real.DefaultCatalogFixtureTests -v`
  — immutable projection, class-run reuse, fresh inputs, and failure controls.
- `make expansion-modern-localization-runtime-cjk-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  — `tools/gba-playtest/scenarios/locale-cjk-first-start-ja-modern-debug.json`.
- `make expansion-modern-localization-runtime-eu-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  — `tools/gba-playtest/scenarios/locale-eu-first-start-fr-modern-debug.json`.

### Cleanup and limitations

Use a separate blank SRAM image for each selected locale. The deterministic
checks prove catalog selection and coverage, not linguistic editorial review.
The three read-only default-catalog checks share only immutable projected
entries during one class run; independent generation and profile tests remain
separate. Do not edit catalog inputs concurrently with that class run.

## TC-LOCALIZATION-004: Preference repair, no-wipe behavior, and soft-reset persistence

- **Feature / originating issue:** `locale-preference-persistence` /
  [#18](https://github.com/laqieer/fireemblem8-expansion/issues/18) and
  [#56](https://github.com/laqieer/fireemblem8-expansion/issues/56).
- **Supported configuration or artifact:** default and `en,qps-ploc` modern
  debug/release profiles with generated `UNSET`, `CORRUPT`,
  `UNKNOWN_LOCALE`, and `DISABLED_LOCALE` SRAM fixtures.
- **Prerequisites and clean starting state:** use only the fixture generated
  by the mapped target; do not reuse a manually edited or committed save.

### Actions

1. Run
   `python3 -m unittest scripts.modernize.tests.test_expansion_user_prefs_native tools.gba-playtest.tests.test_locale_tester_cases -v`.
2. Run the multi-locale runtime check in debug and release, then run
   `make expansion-modern-localization-runtime-prefs-check MODERN_CONFIG=debug MODERN_ABI=aapcs`.
3. For each repair fixture, let the selector appear, move Down then Up,
   confirm English, and issue `A+B+SELECT+START` on the same SRAM image.

### Expected result

Each invalid/unset preference reports its own state and requires repair in a
multi-locale selector. Confirming English writes a valid explicit record even
though English was the fallback, leaves every non-excluded SRAM byte
unchanged, and suppresses the selector after the real soft reset.

### Negative control

A valid explicit selection suppresses the first-start prompt. The
single-locale no-wipe scenarios legitimately collapse repair to auto-select,
so they are retained as a separate control and not substituted for the
multi-locale prompt/choose-default matrix.

### Interactions and save compatibility

The only allowed mutation is the existing 12-byte preference record; two
documented vanilla boot-bookkeeping ranges are excluded from the whole-SRAM
hash. Normal save/load and suspend/resume use their established regression
gates, with no format or epoch migration.

### Automation

- `python3 -m unittest scripts.modernize.tests.test_expansion_user_prefs_native tools.gba-playtest.tests.test_locale_tester_cases -v`
  — `scripts/modernize/tests/test_expansion_user_prefs_native.py`.
- `make expansion-modern-localization-runtime-multi-check MODERN_CONFIG=release MODERN_ABI=aapcs`
  — `tools/gba-playtest/scenarios/locale-repair-corrupt-multi-modern-release.json`.
- `make expansion-modern-localization-runtime-prefs-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  — `tools/gba-playtest/scenarios/locale-prefs-corrupt-no-wipe-modern-debug.json`.

### Cleanup and limitations

Fixtures are generated under ignored build paths and may be removed with
`make clean_fast`. Do not commit fixture bytes, save files, or savestates.

## TC-LOCALIZATION-005: UTF-8 controls, bounded consumers, and cache switching

- **Feature / originating issue:** `localized-text-input-ui` /
  [#18](https://github.com/laqieer/fireemblem8-expansion/issues/18) and
  [#56](https://github.com/laqieer/fireemblem8-expansion/issues/56).
- **Supported configuration or artifact:** CJK-enabled modern 32 MiB host and
  ROM profiles; English-only and archival builds are negative controls.
- **Prerequisites and clean starting state:** repository root with a host C
  compiler and the repository preprocessor tool available or buildable.

### Actions

1. Run
   `python3 scripts/texttools/tests/test_text_renderer_native.py` and
   `python3 scripts/texttools/tests/test_text_consumers_native.py`.
2. Run
   `python3 -m unittest scripts.localization.tests.test_resolver_native.ResolverNativeTests -v`.
3. Select a second locale through a documented selector or Config route after
   resolving both an expansion UI message and a full-game message.

### Expected result

The real UTF-8 renderer and text consumers accept valid controls and
substitutions at bounded capacity, reject malformed/truncated input with an
explicit marker, and preserve whole scalar boundaries for layout. A real
locale switch invalidates expansion and full-game caches together.

### Negative control

English-only and archival builds keep their established legacy text paths.
Unknown-size modern buffer calls fail visibly instead of performing an
unbounded write.

### Interactions and save compatibility

This is runtime scratch/cache state only. It does not persist controls,
buffers, pointers, or locale text in saves and it does not change profile
identity beyond the already selected locale profile.

### Automation

- `python3 scripts/texttools/tests/test_text_renderer_native.py`
  — `scripts/texttools/tests/test_text_renderer_native.py`.
- `python3 scripts/texttools/tests/test_text_consumers_native.py`
  — `scripts/texttools/tests/test_text_consumers_native.py`.
- `python3 -m unittest scripts.localization.tests.test_resolver_native.ResolverNativeTests -v`
  — `scripts/localization/tests/test_resolver_native.py`.

### Cleanup and limitations

The host tests remove their generated scratch output. The deterministic suite
does not replace a linguistic review of translated text.

## TC-LOCALIZATION-006: Locale-specific tactician entry remains byte-bounded

- **Feature / originating issue:** `localized-text-input-ui` /
  [#18](https://github.com/laqieer/fireemblem8-expansion/issues/18) and
  [#56](https://github.com/laqieer/fireemblem8-expansion/issues/56).
- **Supported configuration or artifact:** modern JA or ZH 32 MiB profile
  plus the normal ASCII entry page.
- **Prerequisites and clean starting state:** start from a player-name field
  whose prior value is known; no generated fixture or savestate is required.

### Actions

1. Run
   `python3 -m unittest scripts.localization.tests.test_sio_localization scripts.texttools.tests.test_text_consumers_native.TextConsumerNativeTests.test_reviewed_consumer_functions -v`.
2. Select Japanese or Simplified Chinese, visit its tactician pages and then
   the ASCII page, and enter a name of at most ten encoded bytes plus NUL.
3. Attempt an oversized string and one that would split a UTF-8 scalar.

### Expected result

The locale-specific grids and ASCII page are available through the selected
locale route. A valid name occupies at most ten bytes plus its terminator.
Oversize or split-scalar input is rejected atomically and preserves the
previous name.

### Negative control

English, pseudo, and archival builds retain their established grids. The
persistent player-name field never expands and rejected input never leaves a
partial prefix.

### Interactions and save compatibility

This case uses the existing player-name storage field and serialization. It
adds no save field, migration, format version, or compatibility epoch.

### Automation

- `python3 -m unittest scripts.localization.tests.test_sio_localization scripts.texttools.tests.test_text_consumers_native.TextConsumerNativeTests.test_reviewed_consumer_functions -v`
  — `scripts/localization/tests/test_sio_localization.py`.
- `python3 -m unittest tools.gba-playtest.tests.test_locale_tester_cases -v`
  — `tools/gba-playtest/tests/test_locale_tester_cases.py`.

### Cleanup and limitations

Restore or erase only the test player's name before a manual repeat. The
framework does not add a campaign-specific tactician test chapter.

## TC-LOCALIZATION-007: Localized static graphics and CJK menu regressions

- **Feature / originating issue:** `localized-text-input-ui` /
  [#18](https://github.com/laqieer/fireemblem8-expansion/issues/18) and
  [#56](https://github.com/laqieer/fireemblem8-expansion/issues/56).
- **Supported configuration or artifact:** CJK and all-locale 32 MiB modern
  profiles; all-locale release is the Mode Select profile.
- **Prerequisites and clean starting state:** blank SRAM and libmGBA for the
  runtime scenario; do not create a save slot before reaching Mode Select.

### Actions

1. Run `make localized-ui-graphics-check`.
2. Run
   `make expansion-modern-localization-runtime-cjk-check MODERN_CONFIG=debug MODERN_ABI=aapcs`.
3. Select JA or ZH, reach Mode Select before choosing difficulty, then reach
   the Save Menu after the documented persistence route.

### Expected result

The selected CJK locale takes the registered title/menu/chapter and Mode
Select resource route. The zh-Hans persistence fingerprint records the
corrected Save Menu OAM layout while selected locale, persistence, and
selector-suppression probes remain semantic and stable.

### Negative control

English and European locales retain the original FE8U resources. Missing CJK
resource lookup follows the documented English/default fallback; the
pre-fix zh-Hans OAM framebuffer hash remains a rejected regression value.

### Interactions and save compatibility

Static resource selection follows the active locale and changes no preference
semantics, save byte, save format, or configuration identity. It conflicts
with no optional module.

### Automation

- `python3 -m unittest scripts.localization.tests.test_localized_ui_graphics tools.gba-playtest.tests.test_locale_tester_cases -v`
  — `scripts/localization/tests/test_localized_ui_graphics.py`.
- `make localized-ui-graphics-check`
  — `graphics/localized_ui/manifest.json`.
- `make expansion-modern-localization-runtime-cjk-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  — `tools/gba-playtest/scenarios/locale-cjk-softreset-persistence-modern-debug.json`.

The asset check decodes and regenerates the committed registry; the runtime
scenario is the consumer/layout oracle. These are intentional replacements
for C-source selector, OAM, and destination spelling checks.

### Cleanup and limitations

Remove only test SRAM/build output before another locale observation. The
remaining manual-only criterion is visual comparison of the rendered glyph
artwork with authorized regional artwork; semantic asset selection, layout,
and persistence are automated.

## TC-LOCALIZATION-008: Validated localization profiles and resource budgets

- **Feature / originating issue:** `localization-profile-validation` /
  [#18](https://github.com/laqieer/fireemblem8-expansion/issues/18) and
  [#56](https://github.com/laqieer/fireemblem8-expansion/issues/56).
- **Supported configuration or artifact:** clean source checkout; default,
  pseudo, CJK, European, and all-locale named modern AAPCS profiles.
- **Prerequisites and clean starting state:** repository root, ARM toolchain,
  host compiler, and libmGBA for linked runtime targets. Do not hand-edit
  generated build output.

### Actions

1. Run `make localization-validate`, `make localization-generate`,
   `make localization-check`, and `make localization-test`.
2. Run `make game-localization-validate`, `make game-localization-generate`,
   `make game-localization-check`, and `make game-localization-test`.
3. Run
   `make expansion-modern-localization-profile-headroom-check MODERN_CONFIG=release MODERN_ABI=aapcs`
   and
   `make expansion-modern-localization-profile-all MODERN_CONFIG=release MODERN_ABI=aapcs`.
4. Retain the pre-compilation errors from a real locale at 16 MiB, a default
   locale omitted from the enabled list, and a pseudo flag/list mismatch.

### Expected result

Valid profiles generate deterministic, isolated catalog outputs and link with
positive ROM, EWRAM, and IWRAM headroom. The all-locale profile preserves the
same stable ID order and profile identity metadata as the individual profiles.

### Negative control

Invalid size/default/pseudo combinations fail before compilation. Build-local
catalogs cannot be reused across profile roots and no budget threshold,
fingerprint, generated source, or runtime baseline is refreshed.

### Interactions and save compatibility

Locale profile choices are diagnosable through existing configuration metadata
but are not save-compatibility keys. No generated source belongs in commits,
and the archival lane is not built or changed by this case.

### Automation

- `python3 -m unittest scripts.localization.tests.test_catalog scripts.localization.tests.test_generate scripts.localization.tests.test_eu_localization tools.gba-playtest.tests.test_locale_tester_cases -v`
  — `scripts/localization/tests/test_catalog.py`.
- `make expansion-modern-localization-profile-headroom-check MODERN_CONFIG=release MODERN_ABI=aapcs`
  — `scripts/linker_report/localization_budget.py`.
- `make expansion-modern-localization-profile-all MODERN_CONFIG=release MODERN_ABI=aapcs`
  — `modern.mk`.

### Cleanup and limitations

Use `make clean_fast` for ignored artifacts. The final live provenance gate
requires separately authorized local ROM inputs and is not a substitute for,
or required by, these shipped tester procedures.

## TC-CORE-CJK-CLASSREEL-001: Keep CJK Class Reel free of letter-sprite and VRAM flicker

- **Feature / originating issue:** `localized-text-input-ui` /
  [#562](https://github.com/laqieer/fireemblem8-expansion/issues/562).
- **Supported configuration or artifact:** modern host-native text-consumer
  profile (`FE8_EXPANSION_ENABLED_LOCALE_MASK=0x07u` CJK profile and `0x01u`
  English-only negative control); modern AAPCS CJK/multi-locale ROMs (e.g.
  `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary`).
- **Prerequisites and clean starting state:** clean source checkout with Python
  3 and a host C compiler. Do not run concurrent text-consumer host tests in
  the same checkout because they share the transient host build directory.

### Actions

1. Run:

   ```sh
   python3 -m unittest scripts.texttools.tests.test_text_consumers_native.TextConsumerNativeTests.test_cjk_class_reel_avoids_letter_sprites_and_vram_flicker -v
   ```

2. Verify `ClassIntro_Init`, `ClassIntro_LoopIn`, `ClassIntro_LoopOut`,
   `ClassStatsDisplay_Init`, `ClassStatsDisplay_Loop`, and
   `SetClassStatsDisplayNameX` against real compiled `src/opinfo.c` under both
   `FE8_EXPANSION_ENABLED_LOCALE_MASK=0x07u` and `0x01u`.

### Expected result

In the CJK/localized profile, `ClassIntro_Init` draws the centered class name
on BG0 using unused BG palette 6 (preserving BG palettes 0..2 for
`Pal_ChapterIntro_LensFlare`), zeroes BG palette 4 prior to enabling `bg0_on`,
and spawns zero letter-sprite procs. Even under adversarial non-zero
`classNameLength`, `ClassIntro_LoopIn` spawns zero letter-sprite procs and
`ClassIntro_LoopOut` never calls `Proc_Break(NULL)`. On the stats screen,
`ClassStatsDisplay_Loop` renders the class name once on the first tick instead
of clearing live VRAM every frame, and redraws only if
`SetClassStatsDisplayNameX` changes `x`.

### Negative control

In the English-only (`FE8_EXPANSION_ENABLED_LOCALE_MASK=0x01u`) control built
from the same `src/opinfo.c`, vanilla letter-sprite spawning in
`ClassIntro_Init`/`ClassIntro_LoopIn` and per-letter `Proc_Break` fade-out in
`ClassIntro_LoopOut` remain intact.

### Interactions and save compatibility

Uses the existing `FE8_LOCALIZED_GAME_TEXT_CJK_PROFILE_ENABLED` build guard and
`src/opinfo.c` proc lifecycle with no new compile flag, save field, migration,
or archival-lane impact.

### Automation

- `python3 -m unittest scripts.texttools.tests.test_text_consumers_native.TextConsumerNativeTests.test_cjk_class_reel_avoids_letter_sprites_and_vram_flicker -v`
  — `scripts/texttools/tests/classreel_cjk_host_test.c`.

### Cleanup and limitations

The unittest cleans its own transient build directory on teardown. Host tests
verify proc lifecycle, palette preservation, and draw cadence against minimal
stubs; full-frame GBA rendering remains covered by modern ROM builds.

## TC-CORE-CJK-CLASSCHG-001: Keep CJK Class Change screen free of class-name flicker and description-box VRAM corruption

- **Feature / originating issue:** `localized-text-input-ui` /
  [#667](https://github.com/laqieer/fireemblem8-expansion/issues/667).
- **Supported configuration or artifact:** modern host-native text-consumer
  profile (`FE8_EXPANSION_ENABLED_LOCALE_MASK=0x07u` CJK profile and `0x01u`
  English-only negative control); modern AAPCS CJK/multi-locale ROMs (e.g.
  `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary`).
- **Prerequisites and clean starting state:** clean source checkout with Python
  3 and a host C compiler. Do not run concurrent text-consumer host tests in
  the same checkout because they share the transient host build directory.

### Actions

1. **Automated host-native verification (CJK `0x07u` and English-only `0x01u`):**

   ```sh
   python3 -m unittest scripts.texttools.tests.test_text_consumers_native.TextConsumerNativeTests.test_cjk_class_change_avoids_ui_vram_clobber_and_flicker -v
   ```

   Verify `ClassChgSel_InitDescAndBg`, `LoadClassReelFontPalette`, and
   `LoadClassNameInClassReelFont` against real compiled `src/classchg-sel.c`
   with guarded byte-level BG VRAM emulation modeling `DrawGlyph`'s 3-column
   per-glyph writes across normal, boundary (10×12px), and oversized
   (11×12px CJK and 19×7px ASCII) class names.

2. **Live ROM / emulator verification (`zh-Hans`):**
   - Build the multi-locale modern ROM from clean source:

     ```sh
     make expansion-modern-rom FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=release MODERN_ABI=aapcs -j$(nproc)
     ```

   - Boot the built ROM in mGBA (or `libmGBA`), select Simplified Chinese
     (`zh-Hans`), and enter any promotion branch screen (for example, the
     Trainee promotion prompt entering CH-02, or using a Knight Crest / Master
     Seal on a level-10 promotable unit on a chapter map).
   - Observe the screen idle for at least 30 frames: confirm the top class name
     renders steadily in white-with-dark-outline text without flicker or
     clipping, and the bottom class description box renders its full blue fill
     and unbroken top, side, and bottom borders.
   - Press `Down` and `Up` to switch promotion branches: confirm both the top
     class name and bottom description text update cleanly without flicker or
     border corruption.
   - Press `A` to open the `确定` / `取消` confirmation popup, then press `B`
     to cancel it, and press `Up`/`Down` again: confirm the top class name,
     bottom description text, and blue description frame remain intact.

### Expected result

In the CJK/localized profile, `ClassChgSel_InitDescAndBg` and
`LoadClassReelFontPalette` initialize a dedicated `sClassChgNameFont` at
disjoint BG VRAM `BG_VRAM + 0x3400..0x37FF` (tiles `0x1A0..0x1BF`, BG palette
5 `Pal_Text`) without allocating out of `sTalkFont` (`0x2000..0x2EFF`) or
clobbering `Img_ClassChangeSelectUi` (`0x3000..0x337F`). The initial class name
renders once on BG0 at `(14, 1)` before fade-in, subsequent idle frames in
`LoadBattleSpritesForBranchScreen` perform zero VRAM clears/draws, switching
`main_select` redraws once into `0x3400..0x37FF` even after confirm-menu
interactions change `gActiveFont` to `gFontClassChgMenu` or `gFontClassChg`,
oversized class names shift `cursorX` and truncate cleanly on a character
boundary so `DrawGlyph`'s 3-column per-glyph write footprint never escapes
`0x3400..0x37FF`, and `gActiveFont` is always restored. On the live ROM,
`Img_ClassChangeSelectUi` (`0x06003000..0x0600337F`) has `0/896` byte
mismatches, `sTalkFont` (`0x06002000..0x06002EFF`) is unchanged across `A`→`B`,
and the top class name has zero idle-frame VRAM changes or glyph pixel jitter.

### Negative control

- **Pre-fix defect control (`origin/master` @ `abaa83de7`):** entering the CC
  screen in `zh-Hans` flickers the top class name every frame (white pixel
  count oscillating across idle frames), overwrites `Img_ClassChangeSelectUi`
  tiles `0x180..0x197` (erasing the blue box fill and corrupting the top border
  with class-name glyph tiles), and canceling the confirm menu (`A`→`B`)
  redirects writes to `0x06002300` inside `sTalkText[0]`. Compiling
  `classchg_cjk_host_test.c` against pre-fix `src/classchg-sel.c` fails across
  VRAM canary and draw-cadence checks.
- **English-only control (`FE8_EXPANSION_ENABLED_LOCALE_MASK=0x01u`):** built
  from the same `src/classchg-sel.c`, `LoadClassReelFontPalette` preserves
  vanilla `Decompress(&Img_ClassReelFont, OBJ_VRAM0 + 0x1000)` and
  `ApplyPalettes(Pal_ClassReelFont, 0x14, 2)`, and `LoadClassNameInClassReelFont`
  submits per-frame class-reel OBJ sprites via `PutSpriteExt`.

### Interactions and save compatibility

Uses the existing `FE8_LOCALIZED_GAME_TEXT_CJK_PROFILE_ENABLED` build guard and
`src/classchg-sel.c` proc lifecycle with no new compile flag, save field,
migration, or archival-lane impact.

### Automation

- `python3 -m unittest scripts.texttools.tests.test_text_consumers_native.TextConsumerNativeTests.test_cjk_class_change_avoids_ui_vram_clobber_and_flicker -v`
  — `scripts/texttools/tests/classchg_cjk_host_test.c`.

### Cleanup and limitations

The unittest cleans its own transient build directory on teardown. Host tests
verify real compiled VRAM bounds, palette selection, active-font preservation,
and draw cadence against minimal stubs; full-frame GBA rendering and
`Img_ClassChangeSelectUi` tile integrity are additionally verified on live
modern ROMs via `libmGBA`.

## TC-CORE-CJK-SUPPORT-001: Order support remaining count by active runtime locale

- **Feature / originating issue:** `localized-text-input-ui` /
  [#562](https://github.com/laqieer/fireemblem8-expansion/issues/562).
- **Supported configuration or artifact:** modern host-native text-consumer
  profile (`FE8_EXPANSION_ENABLED_LOCALE_MASK=0x07u` multi-locale profile and
  `0x01u` English-only negative control); multi-locale modern AAPCS ROMs.
- **Prerequisites and clean starting state:** clean source checkout with Python
  3 and a host C compiler.

### Actions

1. Run:

   ```sh
   python3 -m unittest scripts.texttools.tests.test_text_consumers_native.TextConsumerNativeTests.test_support_remaining_count_ordering_per_active_locale -v
   ```

2. Inspect `DrawSupportSubScreenRemainingText` draw order and coordinates for
   `remainingSupports` values `5`, `0`, and `12` across `zh-Hans`, `ja`, `en`,
   and `fr` within the same multi-locale binary, plus the English-only build.

### Expected result

When the active runtime locale is `zh-Hans` or `ja`, the count is drawn before
`0x5AC` (`"回"`) with zero overlap inside the 80-pixel sprite window (`x=48..127`),
producing `"剩余对话 5回"` / `"残り会話数 5回"` (and `"0回"` in gray when `0`,
`"12回"` for two digits). When the active runtime locale is `en` or a European
locale inside the same multi-locale ROM, `0x5AC` (`"x"`) is drawn at `x=96`
before the count (`"Remaining x5"`).

### Negative control

The English-only (`FE8_EXPANSION_ENABLED_LOCALE_MASK=0x01u`) build and runtime
`en`/`fr` selections retain exact vanilla FE8U prefix ordering (`"x"` at `x=96`
followed by the right-aligned number at `CountDigits(n) * 8 + 96`).

### Interactions and save compatibility

Queries `ExpansionLocale_GetCurrent()` at runtime under
`FE8_LOCALIZED_GAME_TEXT_CJK_PROFILE_ENABLED` with no new compile flag, save
field, migration, or archival-lane change.

### Automation

- `python3 -m unittest scripts.texttools.tests.test_text_consumers_native.TextConsumerNativeTests.test_support_remaining_count_ordering_per_active_locale -v`
  — `scripts/texttools/tests/support_remaining_host_test.c`.

### Cleanup and limitations

The unittest removes its transient build directory on teardown. Host assertions
verify exact draw ordering, colors, and pixel coordinates on real compiled
`src/uisupport.c` and `src/bonusclaim_helpbox.c`.

## TC-GRADO-GOAL-WIDTH-001: Clamp negative centered text cursor and enforce 64px Grado chapter goal width

- **Feature / originating issue:** `grado-narrative-bindings` /
  [#601](https://github.com/laqieer/fireemblem8-expansion/issues/601).
- **Supported configuration or artifact:** modern host-native `src/player_interface.c`
  check (`-DMODERN=1` plus non-`MODERN` archival control); `FE8_PROJECT=restoration-of-grado`
  `FE8_PROJECT_PROFILE=primary` (`en`, `ja`, `zh-Hans`; default `en`; 32 MiB; epoch 256).
- **Prerequisites and clean starting state:** clean repository checkout with Python 3,
  host C compiler, modern `arm-none-eabi` toolchain, and `libmGBA` for live ROM
  verification.

### Actions

1. Run the host-native `src/player_interface.c` clamp suite:

   ```sh
   python3 -B -m unittest scripts.texttools.tests.test_text_consumers_native.TextConsumerNativeTests.test_goal_display_clamps_negative_centered_x -v
   ```

2. Validate Restoration of Grado bindings, release provider sync, and 64px
   `goal_window_64` / `chapter_objective_text` enforcement across `en`, `ja`,
   and `zh-Hans`:

   ```sh
   python3 examples/restoration-of-grado/text/adapter.py validate
   python3 examples/restoration-of-grado/text/adapter.py check-release
   python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings -v
   ```

3. Build the primary Restoration of Grado 32 MiB release ROM and run the
   headless `libmGBA` CH-00 English Goal Window runtime check:

   ```sh
   make expansion-modern-rom FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=release MODERN_ABI=aapcs -j$(nproc)
   GRADO_REQUIRE_LIVE_ROM=1 python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeLiveGoalWindowTests -v
   ```

### Expected result

Under `-DMODERN=1`, `GoalDisplay_Init` (both `&proc->texts[0]` and
`&proc->texts[1]`), `DrawUnitMapUi`, `DrawUnitBurstMapUi`, and
`DrawTerrainDisplayWindow` preserve exact centered coordinates for fitting
strings (`<= width`, e.g. `52px -> x = 6`, `64px -> x = 0`) and clamp negative
`GetStringTextCenteredPos(...)` results to `0` instead of wrapping `u8 text->x`
into `240..255` and drawing outside the allocated tile strip. All 66
`UI-OBJ-CH-*` entries (22 chapters across `en`, `ja`, and `zh-Hans`) are bound
to `renderer: "goal_window_64"` and `max_width_px: 64`, use only glyphs already
present in `src/data/fonts/glyphs_1.h` and `graphics/fonts/grado/{ja,zh-Hans}.system.*`,
and measure strictly `<= 64px` in both advance width and centered committed-glyph
bitmap ink extent (`x in 0..63`, preventing trailing outlines from spilling into
tile 8). In live headless `libmGBA` on CH-00 Turn 1
Player Phase (English), `gProcScr_GoalDisplay` allocates `texts[0].tile_width == 8`,
ends at `texts[0].x == 58 <= 64` for `"Defeat boss"` (`52px`), and renders
centered BG0 VRAM glyph pixels strictly inside `[6, 58]` (inclusive, including
the trailing `'s'` 1px right outline at `x = 58`) with clean blank left
and right padding columns and zero clipping.

### Negative control

Compiling `src/player_interface.c` without `-DMODERN` retains unclamped
archival `GetStringTextCenteredPos(...)` behavior (`-9` for an `82px` goal);
`validate_grado_bindings` fails closed on oversized (`> 64px`) `UI-OBJ-CH-*`
strings in `en`, `ja`, or `zh-Hans`, on multiline `[NL]` controls inside
`goal_window_64`, and on renderer or `max_width_px` drift in `bindings.json`.

### Interactions and save compatibility

Modern-only clamp is guarded under `#ifdef MODERN` while keeping
`compiled_inputs.py` exact 64px cursor proofs intact; Grado catalog and binding
updates remain project-scoped under `examples/restoration-of-grado/` with no
save-format, compatibility-epoch, font-binary, or default-profile impact.

### Automation

- `python3 -B -m unittest scripts.texttools.tests.test_text_consumers_native.TextConsumerNativeTests.test_goal_display_clamps_negative_centered_x -v`
  — `scripts/texttools/tests/goal_display_clamp_host_test.c`.
- `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings -v`
  — `scripts/localization/game_catalog/tests/test_grado_narrative_bindings.py`.

### Cleanup and limitations

Temporary build and unittest directories are cleaned up automatically on
teardown. Automated checks prove exact C clamping, GBA system-font pixel widths
across all 66 trilingual objectives, ARM GCC selected-text admission, and live
CH-00 BG0 VRAM/EWRAM rendering; subjective prose review remains separate from
automated width compliance.

## TC-GRADO-TEXT-CONSISTENCY-001: Enforce Restoration of Grado boss/goal, roster, item, and trilingual terminology consistency

- **Feature / originating issue:** `grado-narrative-bindings` /
  [#623](https://github.com/laqieer/fireemblem8-expansion/issues/623).
- **Supported configuration or artifact:** `FE8_PROJECT=restoration-of-grado`
  `FE8_PROJECT_PROFILE=primary` (`en`, `ja`, `zh-Hans`; default `en`; 32 MiB;
  epoch 256).
- **Prerequisites and clean starting state:** clean repository checkout with
  Python 3, host C compiler, modern `arm-none-eabi` toolchain, and `libmGBA`
  for live ROM verification.

### Actions

1. Validate Restoration of Grado narrative bindings, release providers, M7
   supports/endings corpus, and trilingual wiki generation:

   ```sh
   python3 examples/restoration-of-grado/text/adapter.py validate
   python3 examples/restoration-of-grado/text/adapter.py check-release
   python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeNativeTests.test_terminology_consistency_and_negative_controls -v
   python3 -B -m unittest examples/restoration-of-grado/wiki/test_generate_wiki.py -v
   ```

2. Build the primary Restoration of Grado 32 MiB release ROM and run the
   headless `libmGBA` CH-00 `zh-Hans` Goal Window verification:

   ```sh
   make expansion-modern-rom FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=release MODERN_ABI=aapcs -j$(nproc)
   GRADO_REQUIRE_LIVE_ROM=1 python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeLiveGoalWindowTests -v
   ```

3. Boot the primary ROM in `zh-Hans`, start CH-00, move the cursor onto the
   boss unit (`CHARACTER_ONEILL`), and inspect both the boss unit card and the
   map Goal Window.

### Expected result

`UI-NAME-BOSS-CH00-RAIDER` (`护旗队长`), `UI-OBJ-CH-00` (`击破护旗队长`), and
`SCN-CH00-OPEN-01.OBJECTIVE_NOTICE` (`目标：击破护旗队长。`) all use the exact
same boss title (`护旗队长`), matching JA (`護旗隊長`) and EN (`Captain`/`captain`).
Every defeat-boss objective (`CH-00`, `CH-07`, `CH-12`, `CH-FINAL`), CH-02 JA
dais objective (`裁決壇を制圧`), CH-04 ZH villager unit/notices (`村民`), CH-05x
unlock notices (no doubled `外传`/`外伝`), CH-09 boss (`暴徒首领`) and JA camp
wording (`救護営`), all 26 playable roster names (`build_grado_supports.py`,
`characters.json`, base FE8 unit cards, `m7_reviewed_corpus.json`, and wiki),
chest/village reward item notices, and hometown/title references are consistent
across `zh-Hans`, `ja`, and `en` with zero new CJK glyphs. On live headless
`libmGBA` CH-00 `zh-Hans`, `GoalDisplay` renders `击破护旗队长` (`58px` advance,
`text->x == 61 <= 64`) with a 100% pixel-for-pixel BG0 VRAM ink-mask match
against committed `zh-Hans.system` bitmaps.

### Negative control

Mutating `UI-OBJ-CH-00` back to pre-fix `击破护旗首领[X]`, mismatching any
boss/objective pair, or introducing any documented drifted character, item,
location, or UI term (`阿米莉亚`, `库格`, `里昂`, `巴尔德里克`, `弗兰兹`,
`大师之证`, `レヴァ`, `ロデリヒ`, `バルドリック`, `サレハ`, etc.) causes
`adapter.py validate` to fail closed; the live `zh-Hans` BG0 VRAM mask also
differs from pre-fix `击破护旗首领`.

### Interactions and save compatibility

Project-scoped under `examples/restoration-of-grado/` with zero new CJK glyphs,
no compile-time flag, and no save-format, compatibility-epoch, default-profile,
or archival-lane changes.

### Automation

- `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeNativeTests.test_terminology_consistency_and_negative_controls -v`
  — `scripts/localization/game_catalog/tests/test_grado_narrative_bindings.py`.
- `GRADO_REQUIRE_LIVE_ROM=1 python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeLiveGoalWindowTests -v`
  — live headless `libmGBA` CH-00 `en` and `zh-Hans` BG0 VRAM proof.

### Cleanup and limitations

Transient unittest sandboxes are deleted on teardown. Automated checks verify
exact boss/goal parity, live `zh-Hans` BG0 VRAM rendering, and regression
blocking of audited drift terms; broader literary/stylistic editorial LQA
remains outside automated consistency enforcement.

## TC-GRADO-NPC-REWARD-TALK-001: Play NPC thank-you and gift-handover conversations before chapter-ending protection rewards

- **Feature / originating issue:** `grado-narrative-bindings` /
  [#643](https://github.com/laqieer/fireemblem8-expansion/issues/643).
- **Supported configuration or artifact:** `FE8_PROJECT=restoration-of-grado`
  `FE8_PROJECT_PROFILE=primary` (`en`, `ja`, `zh-Hans`; default `en`; 32 MiB;
  epoch 256).
- **Prerequisites and clean starting state:** clean repository checkout with
  Python 3, host C compiler, modern `arm-none-eabi` toolchain, and `libmGBA`
  for live ROM scenario verification.

### Actions

1. Validate Restoration of Grado bindings, release providers, and trilingual
   NPC protection reward dialogue coverage (`en`, `ja`, `zh-Hans`, zero new
   CJK glyphs):

   ```sh
   python3 examples/restoration-of-grado/text/adapter.py validate
   python3 examples/restoration-of-grado/text/adapter.py check-release
   python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings scripts.localization.game_catalog.tests.test_grado_m0b_qualification -v
   ```

2. Run the native M1 and M2 compiled `EventScr` verification suites covering
   all CH-00 Funeral Cortege survivor counts (`0..3`, open/full inventory, and
   Duessel retired) and all CH-04 civilian evacuation counts (`0..4`, open/full
   inventory):

   ```sh
   python3 examples/restoration-of-grado/m1/verify_m1_slice.py check-native
   python3 examples/restoration-of-grado/m2/verify_m2_slice.py check-native
   ```

3. Build the primary Restoration of Grado 32 MiB release ROM and replay the
   CH-00 and CH-04 chapter-clearing scenarios under headless `libmGBA`, or
   clear CH-00 (keeping 1–3 Cortege mourners alive) and CH-04 (evacuating 1–4
   civilians) manually and read through the chapter ending scenes without
   pressing `START`.

### Expected result

- In **CH-00**, clearing with all 3 Funeral Cortege NPCs alive plays
  `GRADO_MSG_SCN_CH00_END_01_CORTEGE_INTACT` (`FID_VillagerOldMan` +
  `FID_Amelia`) thanking Amelia and presenting an `Elixir` (`とっこうやく` /
  `特效药`) immediately before `GIVEITEMTO(GRADO_CHAR_AMELIA)` grants
  `ITEM_ELIXIR` (including when Duessel is retired or Amelia's 5-slot
  inventory overflows to the convoy). Clearing with 1–2 Cortege NPCs alive
  plays `GRADO_MSG_SCN_CH00_END_01_CORTEGE_PARTIAL` presenting a `Vulnerary`
  (`きずぐすり` / `伤药`) immediately before `GIVEITEMTO` grants
  `ITEM_VULNERARY`.
- In **CH-04**, clearing with 3–4 civilians evacuated plays
  `GRADO_MSG_SCN_CH04_END_01_HIGH` followed by
  `GRADO_MSG_SCN_CH04_END_01_REWARD_HIGH` (`FID_VillagerWoman` + `FID_Amelia`)
  thanking Amelia and presenting an `Elixir` immediately before `GIVEITEMTO`
  grants `ITEM_ELIXIR`. Clearing with 1–2 civilians evacuated plays
  `GRADO_MSG_SCN_CH04_END_01_MID` followed by
  `GRADO_MSG_SCN_CH04_END_01_REWARD_MID` presenting a `Vulnerary` immediately
  before `GIVEITEMTO` grants `ITEM_VULNERARY`.
- All 4 trilingual segments (`0x03EE`–`0x03F1`, total `1,009` segments /
  `4,423` release message slots) pass portrait-sequence, semantic-control,
  width, and existing-glyph checks across `en`, `ja`, and `zh-Hans` with zero
  new CJK glyphs.

### Negative control

- In CH-00 with `0` surviving Cortege NPCs (both with and without
  `GRADO_FLAG_CH00_CORTEGE_LOST` pre-set), neither `CORTEGE_INTACT` nor
  `CORTEGE_PARTIAL` is displayed and zero items are granted.
- In CH-04 with `0` evacuated civilians, only `GRADO_MSG_SCN_CH04_END_01_ZERO`
  is displayed, neither `REWARD_HIGH` nor `REWARD_MID` is displayed, and zero
  items are granted.
- Stripping the NPC portrait from a reward dialogue fails `adapter.py validate`
  closed on portrait-sequence parity.
- `FE8_PROJECT=default` and archival `fireemblem8.gba` builds are unaffected.

### Interactions and save compatibility

Project-scoped under `examples/restoration-of-grado/` with zero new CJK glyphs,
no compile-time flag, and no save-format, compatibility-epoch, default-profile,
or archival-lane changes.

### Automation

- `python3 examples/restoration-of-grado/m1/verify_m1_slice.py check-native`
  — `examples/restoration-of-grado/m1/test_m1_vertical_slice.c` (`RunTestCh00CortegeRewardsAndCh02Chest`).
- `python3 examples/restoration-of-grado/m2/verify_m2_slice.py check-native`
  — `examples/restoration-of-grado/m2/test_m2_early_campaign.c` (`RunTestCh01HouseJavelinAndCh04EvacRewards`).
- `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings scripts.localization.game_catalog.tests.test_grado_m0b_qualification -v`
  — `scripts/localization/game_catalog/tests/test_grado_narrative_bindings.py`.

### Cleanup and limitations

Transient unittest sandboxes are deleted on teardown. Automated checks verify
compiled `EventScr` dialogue-before-`GIVEITEMTO` ordering, trilingual glyph/width
contracts, 0-survivor negative controls, and live `libmGBA` CH-00/CH-04 ending
transitions; subjective literary polish across human playthroughs remains
separate from deterministic behavioral verification.

## TC-GRADO-BATTLE-FACE-001: Keep in-battle FightEvent conversations single-portrait with matching mouth frames and combatant sides

- **Feature / originating issue:** `grado-narrative-bindings` /
  [#640](https://github.com/laqieer/fireemblem8-expansion/issues/640).
- **Supported configuration or artifact:** modern host-native `src/scene.c` +
  `src/face.c` consumer build (`-DMODERN=1`, with `-DFE8_ARCHIVAL_BUILD=1` and
  map-mode `IsBattleDeamonActive() == 0` negative controls);
  `FE8_PROJECT=restoration-of-grado` `FE8_PROJECT_PROFILE=primary` (`en`, `ja`,
  `zh-Hans`; default `en`; 32 MiB; epoch 256).
- **Prerequisites and clean starting state:** clean repository checkout with
  Python 3, host C compiler, modern `arm-none-eabi` toolchain, and `libmGBA`
  for live ROM verification.

### Actions

1. Run the host-native `src/scene.c` + `src/face.c` `banim` face-eviction,
   evicted-speaker reload, pending-`EndFaceIn8Frames` race, `FaceChange_Finish`
   mouth-counter reset, map-mode coexistence, and archival negative-control
   suite:

   ```sh
   python3 -B -m unittest scripts.texttools.tests.test_text_consumers_native.TextConsumerNativeTests.test_banim_talk_single_face_eviction_and_reload -v
   ```

2. Validate Restoration of Grado bindings, release provider sync, and all 110
   battle/defeat single-slot and combatant-side rules across `en`, `ja`, and
   `zh-Hans`:

   ```sh
   python3 examples/restoration-of-grado/text/adapter.py validate
   python3 examples/restoration-of-grado/text/adapter.py check-release
   python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeHostTests.test_battle_and_defeat_quotes_enforce_single_fight_event_face_slot_and_combatant_sides -v
   ```

3. Build the primary Restoration of Grado 32 MiB release ROM and run the
   headless `libmGBA` CH-00 `zh-Hans` boss battle (`SCN-CH00-BATTLE-RAIDER.AMELIA`)
   and boss defeat (`SCN-CH00-END-01.PART1`) conversation verification:

   ```sh
   make expansion-modern-rom FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=release MODERN_ABI=aapcs -j$(nproc)
   GRADO_REQUIRE_LIVE_ROM=1 python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeLiveBattleFaceTests -v
   ```

### Expected result

When `IsBattleDeamonActive()` is true (`FaceConfig_FightEvent` sharing OBJ VRAM
tile `0x40` and OBJ palette `3`), `src/scene.c` never keeps more than one
`FaceProc` active simultaneously: `EvictOtherBanimTalkFaces` cancels pending
`gProcScr_FaceEndIn8Frames` and evicts both `sTalkState->faces[]` and orphaned
`gFaces[]` entries, `StartTalkExt` preserves inherited speaker IDs across
`TEXTSHOW2`, `EnsureActiveBanimTalkFace` reloads evicted speakers before both
printable text and `0x80` eye/blink/move controls, and CJK `TalkInterpret`
clamps runtime auto-wrap to `banim`'s `144px` (`18`-tile) inner speech-bubble
`Win0` width. All 110 Restoration of Grado `gBattleTalkList` and
`gDefeatTalkList` segments (including transitive `EventScr_*` sub-scripts)
clear faces between speakers (`[ClearFace]`), fit within `144px` per line across
`en`/`ja`/`zh-Hans`, and place enemy/boss combatants and ally-defeat responders
on `[OpenMidLeft]` (`xPos == 32`, `EKR_POS_L`) and player/ally combatants on
`[OpenMidRight]` (`xPos == 208`, `EKR_POS_R`). On live headless `libmGBA` CH-00
`zh-Hans`, `FID_ONeill` (`48`) speaks alone on the left (`xPos == 32`, flipped)
with all 120 non-mouth head/eye tiles (`3,840` bytes) matching `FID_ONeill.img`,
clears cleanly, and `FID_Amelia` (`25`) speaks alone on the right (`xPos == 208`,
unflipped) with all 120 non-mouth head/eye tiles matching `FID_Amelia.img`, OBJ
palette 3 matching `FID_Amelia.pal`, all 24 sampled talking frames matching
`FID_Amelia.imgMouth` (`0` frames contaminated by `FID_ONeill.imgMouth`), a
single `FaceBlinkProc` rendering half-closed (`0x58`) and closed (`0x98`) eye
sprites at `y == 112` (`0` sprites at O'Neill's `y == 104`), and zero BG0 ink
clipped past `Win0`'s `144px` speech bubble across both the battle quote and
both pages of the boss defeat quote.

### Negative control

Map-mode (`IsBattleDeamonActive() == 0`) conversations continue keeping multiple
concurrent portraits loaded in distinct `gDefaultFaceConfig` VRAM/palette slots
and `240px` wrap limits; compiling with `-DFE8_ARCHIVAL_BUILD=1` under
production `RunProcessRecursive` sibling traversal reproduces the pre-fix
dual-`FaceProc`, boss-mouth DMA overwrite, and dual-`FaceBlinkProc` eye-height
collision on un-cleared `banim` scripts; and omitting `[ClearFace]`,
pre-loading two portraits, reversing combatant sides, using map-only
bubble-resize/choice/`[Move*]` controls, or exceeding `144px` line width in any
Grado battle or defeat segment causes `adapter.py validate` to fail closed.

### Interactions and save compatibility

Modern engine protection is guarded under `#ifndef FE8_ARCHIVAL_BUILD` and
mirrors full-width `u16 banimFaceIds[8]` across `gProcScr_Talk`'s `TalkProc`
and `FaceProc` inside `sProcArray`'s existing `0x6C`-byte `struct Proc` body
(`0` bytes added to EWRAM, IWRAM, or any overlay). Grado catalog updates use
zero new CJK glyphs and introduce no compile-time flag, save-format, or
compatibility-epoch changes (Grado remains epoch 256; default remains epoch 2).

### Automation

- `python3 -B -m unittest scripts.texttools.tests.test_text_consumers_native.TextConsumerNativeTests.test_banim_talk_single_face_eviction_and_reload -v`
  — `scripts/texttools/tests/banim_talk_face_host_test.c`.
- `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeHostTests.test_battle_and_defeat_quotes_enforce_single_fight_event_face_slot_and_combatant_sides -v`
  — `scripts/localization/game_catalog/tests/test_grado_narrative_bindings.py`.
- `GRADO_REQUIRE_LIVE_ROM=1 python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeLiveBattleFaceTests -v`
  — live headless `libmGBA` CH-00 `zh-Hans` boss battle & defeat OBJ VRAM/palette/`gFaces` proof.

### Cleanup and limitations

Temporary build and unittest directories are deleted on teardown. Automated
checks verify exact `FaceProc` occupancy, `xPos`/flip flags, OBJ palette 3, and
2D OBJ VRAM mouth tile bytes across live ARM7TDMI emulation.

## TC-GRADO-REWARD-UX-001: Show Got Gold popups, play house/chest scenes before item handovers, and enforce `[A]` waits on all notice/confirm textboxes

- **Feature / originating issue:** `grado-narrative-bindings` /
  [#657](https://github.com/laqieer/fireemblem8-expansion/issues/657).
- **Supported configuration or artifact:** `FE8_PROJECT=restoration-of-grado`
  `FE8_PROJECT_PROFILE=primary` (`en`, `ja`, `zh-Hans`; default `en`; 32 MiB;
  epoch 256).
- **Prerequisites and clean starting state:** clean repository checkout with
  Python 3, host C compiler, modern `arm-none-eabi` toolchain, and `libmGBA`
  for live ROM verification.

### Actions

1. Validate Restoration of Grado bindings, release provider sync, terminal
   `[A]` wait enforcement, and the 22-chapter `GIVEITEMTOMAIN` / `TEXTSHOW`
   structural contract across `en`, `ja`, and `zh-Hans`:

   ```sh
   python3 examples/restoration-of-grado/text/adapter.py validate
   python3 examples/restoration-of-grado/text/adapter.py check-release
   python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeNativeTests.test_reward_popups_house_chest_scenes_and_terminal_a_wait_contract -v
   ```

2. Run the native compiled `EventScr` suites covering M1–M6, M9, and M10
   (including CH-01 Village 1/2 `GIVEITEMTOMAIN` popups, CH-01 Central House
   `SCN-CH01-VISIT-HOUSE` before Javelin `GIVEITEMTO`, and CH-02 Chest
   `SCN-CH02-CHEST` before Angelic Robe `GIVEITEMTO`):

   ```sh
   python3 examples/restoration-of-grado/m1/verify_m1_slice.py check-native
   python3 examples/restoration-of-grado/m2/verify_m2_slice.py check-native
   ```

3. Build the primary Restoration of Grado 32 MiB release ROM and run the
   headless `libmGBA` CH-01 live verification across `en`, `ja`, and `zh-Hans`
   with `gPlaySt.config.textSpeed == 3` (fastest/instant text speed):

   ```sh
   make expansion-modern-rom FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=release MODERN_ABI=aapcs -j$(nproc)
   GRADO_REQUIRE_LIVE_ROM=1 python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeLiveCh01RewardTests -v
   ```

### Expected result

- All 38 non-initial gold rewards across Restoration of Grado chapters
  `CH-01`..`CH-18X` route through FE8's native `GIVEITEMTOMAIN` (`Event37_GiveItem`
  -> `NewPopup_GoldGot` -> `PopupScr_GotGold`), displaying the localized
  `"Got <N> gold."` / `"入手：<N> ゴールド。"` / `"获得：<N> 金币。"` popup and
  crediting gold exactly once (zero double-crediting across replays or
  non-Amelia-first / Amelia-second CH-01 Village 2 visits).
- CH-01 Central House `(8,5)` plays `SCN-CH01-VISIT-HOUSE` (`FID_VillagerOldMan`
  + `FID_Active`) before `GIVEITEMTO(ITEM_LANCE_JAVELIN)`, and CH-02 Council
  Hall Chest `(14,5)` plays `SCN-CH02-CHEST` before `GIVEITEMTO(ITEM_BOOSTER_HP)`,
  using zero new CJK glyphs (`1,011` Grado segments / `4,425` release slots).
- All 6 `ui_notice` segments bind to `box_dialogue_192` and all 12 updated
  `ui_notice` + CH-06/CH-08 `choice_confirm` segments end with `[A][X]` across
  `en`, `ja`, and `zh-Hans`.
- On live headless `libmGBA` across `en`, `ja`, and `zh-Hans` at fastest text
  speed (`textSpeed == 3`), CH-01 Village 1 triggers `PopupScr_GotGold(1000)`
  (`+1,000G`), CH-01 Central House renders `FID_VillagerOldMan` and
  `FID_Amelia` before `PopupScr_GotItem(ITEM_LANCE_JAVELIN)`, and CH-01 Village
  2 keeps `UI-NOTICE-SCN-CH01-TALK-REVA` open in `gProcScr_TalkWaitForInput`
  across 120 idle frames until `A` is pressed, then closes cleanly and triggers
  `PopupScr_GotGold(500)` (`+500G`) while recruiting Reva.

### Negative control

- Omitting `[A]` before `[X]` on any `ui_notice`, `choice_confirm`,
  `box_dialogue_192` (non-`ui_desc`/`ending`), or `talk_dialogue_240` segment
  in any locale, or rebinding `event_popup_notice` back to `system_default_240`,
  fails `adapter.py validate` closed.
- Replaying visited CH-01 Village 1, CH-01 Village 2 (including Amelia visiting
  after another ally already claimed 500G), or CH-01 Central House grants zero
  duplicate gold or items.
- `FE8_PROJECT=default` and archival `fireemblem8.gba` are untouched.

### Interactions and save compatibility

Project-scoped under `examples/restoration-of-grado/` with zero new CJK glyphs,
no compile-time flag, and no save-format or compatibility-epoch change (Grado
remains epoch 256; default remains epoch 2).

### Automation

- `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeNativeTests.test_reward_popups_house_chest_scenes_and_terminal_a_wait_contract -v`
  — `scripts/localization/game_catalog/tests/test_grado_narrative_bindings.py`.
- `python3 examples/restoration-of-grado/m1/verify_m1_slice.py check-native` and
  `python3 examples/restoration-of-grado/m2/verify_m2_slice.py check-native` —
  `examples/restoration-of-grado/m1/test_m1_vertical_slice.c`,
  `examples/restoration-of-grado/m2/test_m2_early_campaign.c`.
- `GRADO_REQUIRE_LIVE_ROM=1 python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeLiveCh01RewardTests -v`
  — live headless `libmGBA` CH-01 `en`/`ja`/`zh-Hans` instant-speed probe.

### Cleanup and limitations

Temporary build and unittest sandboxes are removed automatically on teardown.
Automated checks cover all 38 `GIVEITEMTOMAIN` gold paths, all `ui_notice` and
`choice_confirm` `[A]` waits, CH-01/CH-02 handover scenes, and live ARM7TDMI
CH-01 execution at `textSpeed == 3`; subjective literary polish across human
playthroughs remains separate.

## TC-GRADO-PORTRAIT-FOCUS-001: Use red Grado portrait for CH-01 residue soldier and focus camera/cursor on mid-map enemy speeches

- **Feature / originating issue:** `grado-narrative-bindings` /
  [#663](https://github.com/laqieer/fireemblem8-expansion/issues/663).
- **Supported configuration or artifact:** `FE8_PROJECT=restoration-of-grado`
  `FE8_PROJECT_PROFILE=primary` (`en`, `ja`, `zh-Hans`; default `en`; 32 MiB;
  epoch 256).
- **Prerequisites and clean starting state:** clean repository checkout with
  Python 3, host C compiler, modern `arm-none-eabi` toolchain, and `libmGBA`
  for live ROM verification.

### Actions

1. Validate Restoration of Grado bindings, release provider sync, portrait
   faction guard, and compiled 6-event mid-map enemy camera/cursor focus
   contract:

   ```sh
   python3 examples/restoration-of-grado/text/adapter.py validate
   python3 examples/restoration-of-grado/text/adapter.py check-release
   python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeNativeTests.test_hostile_grado_portrait_and_midmap_enemy_camera_focus_contract scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeNativeTests.test_reward_popups_house_chest_scenes_and_terminal_a_wait_contract -v
   ```

2. Build the primary Restoration of Grado 32 MiB release ROM and run the
   headless `libmGBA` CH-01 live verification across `en`, `ja`, and `zh-Hans`:

   ```sh
   make expansion-modern-rom FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=release MODERN_ABI=aapcs -j$(nproc)
   GRADO_REQUIRE_LIVE_ROM=1 python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeLiveCh01RewardTests -v
   ```

### Expected result

- `NPC-CH01-RESIDUE` binds to `FID_Soldier2` (`0x6B` / portrait `107`, red
  Grado Imperial armor) across `bindings.json`, `catalog.{en,ja,zh-Hans}.json`,
  and generated release providers, instead of `FID_Soldier1` (`0x6A` / `106`,
  blue Renais/Frelia armor).
- All 6 compiled mid-map enemy dialogue `EventScr` scripts (`ch00` Turn2Warn &
  Turn4Aggro, `ch01` PostAction Omen & Turn5BossAggro, `ch03` Turn2Warn, `ch04`
  Turn3BossAndR1) run alive-guarded `CAMERA_CAHR` + `CUMO_CHAR` + `STAL(45)` +
  `CURE` targeting the speaking enemy before `TEXTSHOW`, and skip cleanly (zero
  camera/cursor/text, no `EVC_ERROR`) when that enemy is dead.
- On live headless `libmGBA` across `en`, `ja`, and `zh-Hans`, moving an allied
  unit within Manhattan distance `<= 2` of `X6` (`GRADO_CHAR_CH01_RESIDUE_SOLDIER`)
  in CH-01 activates `ProcScr_EventDisplayCursor` at `X6`'s exact coordinates
  before `SCN-CH01-OMEN-WISPER` opens, and loads `faceId == 107` (`FID_Soldier2`)
  and `faceId == 25` (`FID_Amelia`) with zero `faceId == 106` (`FID_Soldier1`).

### Negative control

- Rebinding `NPC-CH01-RESIDUE` (or any hostile/remnant Grado speaker) to blue
  allied portraits `FID_Soldier1` (`106`) or `FID_FreliaKnight` (`105`) fails
  `adapter.py validate` closed.
- Running any of the 6 mid-map enemy dialogue `EventScr` scripts with the
  speaking enemy dead emits zero camera/cursor commands and zero dialogue.
- `FE8_PROJECT=default` and archival `fireemblem8.gba` are untouched.

### Interactions and save compatibility

Project-scoped under `examples/restoration-of-grado/` with zero new CJK glyphs,
no compile-time flag, and no save-format or compatibility-epoch change (Grado
remains epoch 256; default remains epoch 2).

### Automation

- `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeNativeTests.test_hostile_grado_portrait_and_midmap_enemy_camera_focus_contract -v`
  — `scripts/localization/game_catalog/tests/test_grado_narrative_bindings.py`.
- `python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-native` —
  `examples/restoration-of-grado/m10/test_m10_playable_alpha.c`
  (`RunCompiledMidMapEnemyFocusContract`).
- `GRADO_REQUIRE_LIVE_ROM=1 python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeLiveCh01RewardTests -v`
  — live headless `libmGBA` CH-01 `en`/`ja`/`zh-Hans` probe.

### Cleanup and limitations

Temporary build and unittest sandboxes are deleted automatically on teardown.
Automated checks verify portrait palette color, validator fail-closed rules,
compiled `EventScr` alive/dead camera-cursor sequencing across all 6 mid-map
enemy speeches, and live ARM7TDMI CH-01 cursor coordinates and loaded face IDs.

## TC-TALK-BUBBLE-BOUNDS-001: Keep map Talk speech bubbles inside 28 tiles so WIN0H never inverts or clips BG0 text

- **Feature / originating issue:** `grado-narrative-bindings` /
  [#665](https://github.com/laqieer/fireemblem8-expansion/issues/665).
- **Supported configuration or artifact:** Default modern core ROM and
  `FE8_PROJECT=restoration-of-grado` `FE8_PROJECT_PROFILE=primary` (`en`, `ja`,
  `zh-Hans`; default `en`; 32 MiB; epoch 256).
- **Prerequisites and clean starting state:** clean repository checkout with
  Python 3, host C compiler, modern `arm-none-eabi` toolchain, and `libmGBA`
  for live ROM verification.

### Actions

1. Run the host C `src/scene.c` regression verifying `TalkPrepNextChar` and
   `PutTalkBubble` clamp map speech bubbles to `width <= 28`, `x >= 1`,
   `x + width <= 29`, and `16 <= win0_left < win0_right <= 224`:

   ```sh
   python3 -B -m unittest scripts.texttools.tests.test_text_consumers_native -v
   ```

2. Validate the 208px / 28-tile map speech-bubble contract across all 1,011
   Restoration of Grado segments in `en`, `ja`, and `zh-Hans` (including
   negative controls for oversized lines):

   ```sh
   python3 examples/restoration-of-grado/text/adapter.py check-release
   python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeNativeTests.test_map_talk_bubble_width_limit_enforced_across_all_locales -v
   ```

3. Rebuild the primary Restoration of Grado 32 MiB release ROM and run
   `GradoNarrativeLiveCh01RewardTests` across `en`, `ja`, and `zh-Hans` to
   verify CH-01 Central House renders non-blank `BG0` text tiles inside valid
   on-screen `WIN0H` bounds (`16 <= win0_left < win0_right <= 224`):

   ```sh
   make expansion-modern-rom FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=release MODERN_ABI=aapcs -j$(nproc)
   GRADO_REQUIRE_LIVE_ROM=1 python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeLiveCh01RewardTests -v
   ```

### Expected result

- `PutTalkBubble` and `TalkPrepNextChar` never produce `x < 1`,
  `x + width > 29`, or an inverted `WIN0H` (`win0_left >= win0_right`) for map
  dialogue bubbles on left or right anchors.
- All 1,011 Restoration of Grado segments across `en`, `ja`, and `zh-Hans`
  (including all 19 reflowed segments such as `zh-Hans` `SCN-CH01-VISIT-HOUSE`)
  fit strictly within `<= 208px` (`<= 28` tiles including `[A]`'s `+12px`) with
  zero new CJK glyphs.
- Live headless `libmGBA` across `en`, `ja`, and `zh-Hans` renders non-blank
  `BG0` glyphs inside `16 <= gLCDControlBuffer.win0_left < win0_right <= 224`
  during CH-01 Central House (`SCN-CH01-VISIT-HOUSE`).

### Negative control

- Introducing any line exceeding `208px` / `28` tiles (including `[A]`'s
  `+12px`, such as pre-fix `zh-Hans` `SCN-CH01-VISIT-HOUSE` at `231px` / `31`
  tiles) fails `adapter.py validate` closed.
- Archival `FE8_ARCHIVAL_BUILD` codegen in `src/scene.c` is untouched.

### Interactions and save compatibility

Core safety clamp is guarded by `#ifndef FE8_ARCHIVAL_BUILD`; Grado text reflow
uses zero new CJK glyphs, no compile-time flag, and no save-format or
compatibility-epoch change.

### Automation

- `python3 -B -m unittest scripts.texttools.tests.test_text_consumers_native -v`
  — `scripts/texttools/tests/banim_talk_face_host_test.c`.
- `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeNativeTests.test_map_talk_bubble_width_limit_enforced_across_all_locales -v`
  — `scripts/localization/game_catalog/tests/test_grado_narrative_bindings.py`.
- `GRADO_REQUIRE_LIVE_ROM=1 python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeLiveCh01RewardTests -v`
  — live headless `libmGBA` CH-01 `en`/`ja`/`zh-Hans` probe.

### Cleanup and limitations

Temporary build and unittest sandboxes are deleted automatically on teardown.
Automated checks cover both the core `src/scene.c` clamp for arbitrary widths
and static + live verification of all Restoration of Grado `talk_dialogue_240`
segments across `en`, `ja`, and `zh-Hans`.

## TC-CORE-CHOICE-BOX-FIT-001: Size Yes/No dialogue boxes for localized choices and bound labels within visible box width

- **Feature / originating issue:** `modern-framework-build` /
  [#658](https://github.com/laqieer/fireemblem8-expansion/issues/658).
- **Supported configuration or artifact:** modern host-native text-consumer
  profile (`FE8_EXPANSION_ENABLED_LOCALE_MASK=0x07u`), localization width
  contract tests, and modern multi-locale ROMs (`zh-Hans`, `ja`, `en`, EU).
- **Prerequisites and clean starting state:** clean source checkout with Python
  3 and a host C compiler.

### Actions

1. Run the host-native text-consumer regression covering real `src/helpbox.c`,
   `src/cgtext.c`, and `src/scene.c`:

   ```sh
   python3 -m unittest scripts.texttools.tests.test_text_consumers_native.TextConsumerNativeTests.test_dialogue_cg_and_help_consumers -v
   ```

2. Run the width-contract unit tests verifying the mirrored
   `yes_no_choice_post_cursor` layout model:

   ```sh
   python3 -m unittest scripts.localization.game_catalog.tests.test_width_contract.WidthContractTests.test_review_6373607771_cg_and_box_yes_no_choice_post_cursor -v
   ```

### Expected result

`GetBoxDialogueSize()` (`src/helpbox.c`) and `GetCgTextBoxDimensions()`
(`src/cgtext.c`) account for `GetYesNoChoiceRequiredWidth()` on `[Yes]`/`[No]`
without clobbering `sMsgString`, so Chinese `丢弃「投枪」[NL][No]` (`是的` /
`不要`), Japanese (`はい` / `いいえ`), and short English/EU prompts size the box
wide enough for both labels plus 18px animated pointing-hand clearance
(`secondX - 18 >= firstX + firstWidth`). `StartYesNoChoiceWithLimit()` bounds
`BoxDialogue` and `CgText` choices to the rendered sprite-box width instead of
`th->tile_width * 8` (`256px`), and `StartTalkChoice()` bounds talk-bubble
choices to `(sTalkState->activeWidth - 2) * 8`, keeping `secondX + secondWidth`
strictly within the visible box even inside tight fixed-width boxes.

### Negative control

Pre-fix `GetBoxDialogueSize()` returned only the prompt line's width (`64px` ->
`72px` rendered text width) while `StartYesNoChoice()` passed `limit = 256px`,
placing Chinese `不要` at `x = 56..82` so `要` clipped against the right border
at `x = 72` and the pointing hand at `x = 38` overlapped `的`.

### Interactions and save compatibility

Uses existing `GetStringFromIndexInBufferWithLimit` (`include/functions.h`) and
preserves `StartYesNoChoice()` binary/API compatibility, vanilla English `Yes`/
`No` placement (`firstX = 16`, `step = 40`, `secondX = 56`), archival builds,
and save compatibility.

### Automation

- `python3 -m unittest scripts.texttools.tests.test_text_consumers_native.TextConsumerNativeTests.test_dialogue_cg_and_help_consumers -v`
  — `scripts/texttools/tests/text_consumer_host_test.c`.
- `python3 -m unittest scripts.localization.game_catalog.tests.test_width_contract.WidthContractTests.test_review_6373607771_cg_and_box_yes_no_choice_post_cursor -v`
  — `scripts/localization/game_catalog/tests/test_width_contract.py`.

### Cleanup and limitations

The host unittest deletes its transient build directory automatically. Host
assertions verify exact C box sizing, visible sprite width, label coordinates,
and hand clearance across `BoxDialogue`, `CgText`, and `TalkChoice`.

## TC-GRADO-DEFEAT-QUOTES-001: Ensure all 26 playable Restoration of Grado allies and named portrait-bearing enemy officers have valid defeat quotes

- **Feature / originating issue:** `grado-narrative-bindings` /
  [#687](https://github.com/laqieer/fireemblem8-expansion/issues/687).
- **Supported configuration or artifact:** `FE8_PROJECT=restoration-of-grado`
  `FE8_PROJECT_PROFILE=primary` (plus `en-backup`, `ja-backup`, `zh-Hans-backup`;
  release/debug; standard & EZ-FLASH OMEGA). Negative controls:
  `FE8_PROJECT=default` and `FE8_PROJECT=restoration-of-grado`
  `FE8_PROJECT_PROFILE=reference`.
- **Prerequisites and clean starting state:** clean repository checkout with
  Python 3 and a host C compiler (`cc`/`gcc`). No external ROM or saved state is
  required for the host and compiled C checks.

### Actions

1. Validate Restoration of Grado narrative bindings, trilingual catalogs (`en`,
   `ja`, `zh-Hans`), banim `144px` bubble bounds, CJK glyph coverage, and
   release provider sync:

   ```sh
   python3 examples/restoration-of-grado/text/adapter.py validate
   python3 examples/restoration-of-grado/text/adapter.py check-release
   ```

2. Run the defeat-quote coverage and banim combatant-side regression test:

   ```sh
   python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeHostTests.test_tc_grado_defeat_quotes_001_all_playable_and_named_officers_covered -v
   ```

3. Run the compiled C M10 native campaign suite exercising production
   `providers/data_battlequotes.c:gDefeatTalkList[]`, `CheckBattleDefeatTalk()`,
   `DisplayDefeatTalkForPid()`, and Huffman message decoding across all 26
   playable characters in all 22 chapters plus Kahn (CH-03) and Oran (CH-07):

   ```sh
   python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-native
   python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_m10_playable_alpha.GradoM10PlayableAlphaTests.test_m10_native_continuous_22_chapter_alpha_paths_and_defect_regressions -v
   ```

4. Optionally, in a Chapter 7 playthrough on the rebuilt `primary` ROM, let
   Neimi or Vanessa fall in combat and confirm their trilingual death quote plays
   on the right (`EKR_POS_R`) with `SONG_IN_SORROWS_SHROUD` and without
   triggering Game Over.

### Expected result

All 26 playable Restoration of Grado characters (5 core + 8 original + all 13
returning FE8 allies: Vanessa, Franz, Neimi, Colm, Gerik, Tethys, Marisa, Artur,
Saleh, Ewan, Tana, L'Arachel, and Dozla) have non-duplicate wildcard
`chapter = 0xFF` entries in `gDefeatTalkList[]`, return
`CheckBattleDefeatTalk(pid) == 1` across all 22 chapters (572/572 checks,
including Neimi and Vanessa in CH-07), and dispatch a Huffman-decodable
trilingual single-portrait `<= 144px` defeat quote on `[OpenMidRight]`
(`EKR_POS_R`); `EVFLAG_GAMEOVER` is set strictly for `GRADO_CHAR_AMELIA` only.
Both named persuadable enemy officers with authored talk portraits (`Kahn` in
CH-03 and `Oran` in CH-07) return `CheckBattleDefeatTalk == 1` in their own
chapters, dispatch their `[OpenMidLeft]` (`EKR_POS_L`) defeat quote with
`flag == 0`, and return `0` in unrelated chapters.

### Negative control

Pre-fix `gDefeatTalkList[]` omitted all 13 returning FE8 playable allies and
both Kahn and Oran, causing `CheckBattleDefeatTalk(GRADO_CHAR_NEIMI)` and
`CheckBattleDefeatTalk(GRADO_CHAR_VANESSA)` to return `0` in CH-07 (and every
other chapter) and leaving `DisplayDefeatTalkForPid` silent. Reversing combatant
sides on Neimi/Vanessa (`[OpenMidLeft]`) or Oran (`[OpenMidRight]`) fails
`adapter.py validate` closed, and unlisted PID `0xFE` returns
`CheckBattleDefeatTalk(0xFE) == 0` with zero dispatched quotes.

### Interactions and save compatibility

Project-scoped under `examples/restoration-of-grado/` (`text/`,
`providers/data_battlequotes.c`, `src/grado_narrative_consumers.c`);
dependencies: none; conflicts: none. Uses zero new CJK glyphs, introduces no
compile-time flag, and preserves Grado save schema v1 at
`EXPANSION_SAVE_COMPAT_EPOCH=256` with zero EWRAM/IWRAM or archival-lane delta.
Vanilla `FE8_PROJECT=default` (`src/data_battlequotes.c`) is untouched.

### Automation

- `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeHostTests.test_tc_grado_defeat_quotes_001_all_playable_and_named_officers_covered -v`
  — `scripts/localization/game_catalog/tests/test_grado_narrative_bindings.py`.
- `python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-native`
  — `examples/restoration-of-grado/m10/test_m10_playable_alpha.c`.
- `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_m10_playable_alpha.GradoM10PlayableAlphaTests.test_m10_native_continuous_22_chapter_alpha_paths_and_defect_regressions -v`
  — `scripts/localization/game_catalog/tests/test_grado_m10_playable_alpha.py`.

### Cleanup and limitations

Temporary build and unittest scratch directories are removed automatically on
test exit. The five CH-17 fallen-general phantoms (`GRADO_CHAR_PHANTOM_*`) use
portraitless class cards (`img = 0`, `imgCard != 0`) because their vanilla
portrait slots were reassigned to Grado originals and therefore remain excluded
from `[LoadFace]` defeat dialogue (matching vanilla FE8 portraitless monster
bosses).

## TC-GRADO-RETURNING-JOIN-001: Ensure all 13 returning FE8 allies have pre-prep chapter opening join scenes and conversations

- **Feature / originating issue:** `grado-narrative-bindings` /
  [#691](https://github.com/laqieer/fireemblem8-expansion/issues/691).
- **Supported configuration or artifact:** `FE8_PROJECT=restoration-of-grado`
  `FE8_PROJECT_PROFILE=primary` (plus `en-backup`, `ja-backup`, `zh-Hans-backup`;
  release/debug; standard & EZ-FLASH OMEGA). Negative controls:
  `FE8_PROJECT=default` and `FE8_PROJECT=restoration-of-grado`
  `FE8_PROJECT_PROFILE=reference`.
- **Prerequisites and clean starting state:** clean repository checkout with
  Python 3 and a host C compiler (`cc`/`gcc`); optional live ROM check uses a
  freshly built `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary`
  ROM and `libmGBA`.

### Actions

1. Validate Restoration of Grado narrative bindings, trilingual catalogs (`en`,
   `ja`, `zh-Hans`), map talk-bubble (`<= 208px`) and box-dialogue (`<= 192px`)
   bounds, CJK glyph coverage, and release provider sync:

   ```sh
   python3 examples/restoration-of-grado/text/adapter.py validate
   python3 examples/restoration-of-grado/text/adapter.py check-release
   ```

2. Run the returning-ally join-scene binding and chapter-script contract test
   plus the 22-chapter presentation/BGM EventScr bytecode audit:

   ```sh
   python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeHostTests.test_tc_grado_returning_join_001_all_13_returning_allies_have_pre_prep_join_scenes -v
   python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_presentation_bgm -v
   ```

3. Run the compiled C M10 native campaign suite executing real production
   `beginningSceneEvents` for CH-06, CH-08, CH-09, CH-12, CH-13, and CH-15 plus
   `EventScr_GradoCh09_TalkArtur` (including Prep-reload idempotency, retired
   Knoll/Cormag branches, and dead-unit focus negative controls):

   ```sh
   python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-native
   python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_m10_playable_alpha.GradoM10PlayableAlphaTests.test_m10_native_continuous_22_chapter_alpha_paths_and_defect_regressions -v
   ```

4. Optionally, boot CH-06, CH-08, CH-09, CH-12, CH-13, and CH-15 on the rebuilt
   `primary` ROM and observe the opening event before the Prep Screen (and
   re-test with `START`-skip to verify all joining allies still appear in Pick
   Units).

### Expected result

Across all six join chapters, every one of the 13 returning FE8 playable allies
is explicitly introduced and speaks in trilingual (`en`/`ja`/`zh-Hans`)
pre-prep opening scenes before `CALL(EventScr_CommonPrep)`:

- **CH-06 (`Franz`, `Vanessa`, `Neimi`, `Colm`)**, **CH-08 (`Gerik`, `Marisa`,
  `Tethys`)**, **CH-12 (`Saleh`, `Ewan`)**, **CH-13 (`Tana`)**, and **CH-15
  (`L'Arachel`, `Dozla`)** spawn via `LOAD1(0x0, ...)` + `ENUN` with
  `SONG_COMRADES` recruitment BGM (`MUSS(SONG_COMRADES)`/`MURE(0x2)` on
  `BGM2`-backed CH-08 `SONG_TENSION`; `MUSC(SONG_COMRADES)`/`MUSC(<open_song>)`
  on `BGM1`-backed CH-06/12/13/15), visibility-guarded
  `CAMERA_CAHR`/`CUMO_CHAR`/`STAL(45)`/`CURE`, full-cast portrait conversations
  with Amelia, and centered `UI-NOTICE-*` join boxes (`box_dialogue_192`)
  strictly before `CALL(EventScr_CommonPrep)`, preserving weapon-rank floors
  (Marisa Sword C, Tana Lance A, L'Arachel Staff/Light C), campaign flags
  (`GRADO_FLAG_CH12_EWAN`, `GRADO_FLAG_CH13_TANA_RETURN`), exact
  `gUnitArrayBlue` slot ordering, `START`-skip unit loading, and Prep-reload
  idempotency.
- **CH-09 (`Artur`)** preserves Artur's Green-NPC Turn-1 Talk recruitment
  contract while adding an alive-guarded pre-prep opening spotlight and
  conversation (`SCN-CH09-OPEN-ARTUR`) before `CALL(EventScr_CommonPrep)` plus
  `MUSS(SONG_COMRADES)`/`MURE(0x2)` and `UI-NOTICE-SCN-CH09-TALK-ARTUR` in
  `EventScr_GradoCh09_TalkArtur`.
- Retired-veteran paths (`GRADO_STATE_RETREAT_KNOLL` in CH-12 and
  `GRADO_STATE_RETREAT_CORMAG` in CH-13) omit the retired veteran's dialogue
  while still executing the returning allies' join scene and notice.

### Negative control

Pre-fix CH-06, CH-08, CH-12, CH-13, and CH-15 opening scripts loaded returning
allies inside `InitOpeningState` before `FADU(16)` with no `LOAD1`, no
`MUSS(SONG_COMRADES)`, no camera/cursor spotlight, missing portraits/dialogue
(CH-08 had zero mention of Gerik, Marisa, or Tethys; CH-06 omitted Vanessa,
Neimi, and Colm; CH-12 omitted Ewan), and no `UI-NOTICE-*` join boxes; CH-09
omitted Artur from `EventScr_GradoCh09_Opening` and omitted a Talk join notice.
Removing a joining speaker binding fails `adapter.py validate` closed, and
pre-marked `US_DEAD` leader units (`GRADO_CHAR_FRANZ`, `GRADO_CHAR_ARTUR`)
skip `CAMERA_CAHR`/`CUMO_CHAR` cleanly without `EVC_ERROR` or resurrection.

### Interactions and save compatibility

Project-scoped under `examples/restoration-of-grado/` (`text/`,
`src/ch{06,08,09,12,13,15}_events.c`, `src/grado_narrative_consumers.c`);
dependencies: none; conflicts: none. Uses zero new CJK glyphs, introduces no
compile-time flag, preserves Grado save schema v1 at
`EXPANSION_SAVE_COMPAT_EPOCH=256`, preserves M3/M4/M5 live target-ROM scenario
behavior, and leaves vanilla `FE8_PROJECT=default` untouched.

### Automation

- `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeHostTests.test_tc_grado_returning_join_001_all_13_returning_allies_have_pre_prep_join_scenes -v`
  — `scripts/localization/game_catalog/tests/test_grado_narrative_bindings.py`.
- `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_presentation_bgm -v`
  — `scripts/localization/game_catalog/tests/test_grado_presentation_bgm.py`.
- `python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-native`
  — `examples/restoration-of-grado/m10/test_m10_playable_alpha.c`.
- `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_m10_playable_alpha.GradoM10PlayableAlphaTests.test_m10_native_continuous_22_chapter_alpha_paths_and_defect_regressions -v`
  — `scripts/localization/game_catalog/tests/test_grado_m10_playable_alpha.py`.

### Cleanup and limitations

Temporary build and unittest scratch directories are removed automatically on
test exit. Automated CI deterministically validates all 13 returning allies'
trilingual bindings, widths, CJK glyphs, compiled EventScr bytecode, Prep
reload idempotency, retired-veteran branches, and dead-unit focus guards;
optional subjective pacing inspection on a live ROM remains separate from
deterministic correctness.

## TC-GRADO-CHAR-DESC-001: Ensure all Restoration of Grado character names and descriptions are consistent across all 22 chapters

- **Linked issue:** [#701](https://github.com/laqieer/fireemblem8-expansion/issues/701)
- **Feature:** `grado-narrative-bindings`
- **Supported configurations / profiles:**
  - `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary` (plus `en-backup`, `ja-backup`, `zh-Hans-backup`; release & debug; standard & EZ-FLASH OMEGA).
  - Negative controls: `FE8_PROJECT=default` and `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=reference`.

### Purpose

Verify that every character slot in `examples/restoration-of-grado/include/grado_roster.h`
(all 102 `GRADO_CHAR_*` playable allies, bosses, friendly NPCs, and generic
enemy squads) has a non-empty, role-consistent name and help-box description
across `en`, `ja`, and `zh-Hans`, eliminating CH-04 fleeing-villager placeholder
reuse on CH-09/10/11/13/16/18/FINAL NPCs (including the reported CH-10 Witness
NPC `0x9A`) and stock Carcino bandit text leaks (`0x02AD`) on Grado brigand
slots (`0x86`, `0x88`, `0x96`, `0x99`, `0x9D`).

### Prerequisites and clean state

Clean repository checkout with Python 3 and a host C compiler (`cc`/`gcc`);
optional live ROM verification uses a freshly built `primary` Restoration of
Grado ROM and `libmGBA`.

### Exact actions

1. Validate Grado bindings and release text providers:

   ```sh
   python3 examples/restoration-of-grado/text/adapter.py validate
   python3 examples/restoration-of-grado/text/adapter.py check-release
   ```

2. Run the exhaustive 102-slot character name/description consistency regression
   test and negative controls:

   ```sh
   python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeHostTests.test_tc_grado_char_desc_001_all_character_names_and_descriptions_are_consistent -v
   ```

3. Run the full Grado narrative bindings and M0B qualification suites (verifying
   pixel widths, committed CJK `system`+`talk` glyph coverage, native render
   probes, and deterministic text/character generation):

   ```sh
   python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings scripts.localization.game_catalog.tests.test_grado_m0b_qualification -v
   ```

4. Optionally, boot Chapter 10 (`ch10_whose_guilt.sav`) on the rebuilt `primary`
   ROM in `en`, `ja`, and `zh-Hans`, open the status screen of any Witness NPC
   (`0x9A`), press `R` on the character's name (`Witness` / `証人` / `证人`),
   and confirm the war-trial witness help-box text renders cleanly.

### Expected result

- All 102 `GRADO_CHAR_*` slots resolve to non-empty, role-consistent names and
  descriptions across `en`, `ja`, and `zh-Hans`, and `characters.json` matches
  `build_grado_characters.py` output identically.
- `UI-NAME-NPC-CH04-CIVILIAN` and `UI-DESC-NPC-CH04-CIV` appear exclusively on
  the four CH-04 villager slots (`0xC7`, `0xC9`, `0xCA`, `0xCB`).
- Each of the seven repaired friendly NPC slots binds its own accurate
  trilingual name and description:
  - `0x98` CH-09 Doctor (`UI-NAME-NPC-CH09-DOCTOR` / `UI-DESC-NPC-CH09-DOCTOR`),
  - `0x9A` CH-10 Witness (`UI-NAME-NPC-CH10-WITNESS` / `UI-DESC-NPC-CH10-WITNESS`),
  - `0x9C` CH-11 Grain Wagon (`UI-NAME-NPC-CH11-WAGON` / `UI-DESC-NPC-CH11-WAGON`),
  - `0xA0` CH-13 Refugee (`UI-NAME-NPC-CH13-REFUGEE` / `UI-DESC-NPC-CH13-REFUGEE`),
  - `0xA7` CH-16 Evacuee (`UI-NAME-NPC-CH16-EVACUEE` / `UI-DESC-NPC-CH16-EVACUEE`),
  - `0xA9` CH-18 Delegate (`UI-NAME-NPC-CH18-DELEGATE` / `UI-DESC-NPC-CH18-DELEGATE`, `CLASS_CIVILIAN_M1`),
  - `0xAC` CH-FINAL Medical Bishop (`UI-NAME-NPC-CHFINAL-MEDIC` / `UI-DESC-NPC-CHFINAL-MEDIC`, `CLASS_BISHOP`).
- All five generic Brigand enemy slots (`0x86`, `0x88`, `0x96`, `0x99`, `0x9D`)
  bind `(0x02DE, UI-DESC-ENEMY-BRIGAND)` with zero vanilla Carcino/Binks/Pablo/Bazba
  description leaks (`0x02AB`, `0x02AD`, `0x02AE`, `0x02AF`, `0x02B0`).
- Every `descTextId` shared by multiple `GRADO_CHAR_*` slots maps to one
  consistent `nameTextId`, and all 12 new segments (`0x0417`..`0x0422`) satisfy
  `character_name_40` (`<= 40px`) and `box_dialogue_192` (`<= 192px`/line)
  bounds using only committed Grado CJK glyphs.

### Negative control

Pre-fix `0x9A` (CH-10 Witness), `0x98` (CH-09 Doctor), and `0x9C` (CH-11 Wagon)
reused CH-04 villager description `UI-DESC-NPC-CH04-CIV`; `0xA0`, `0xA7`, `0xA9`,
and `0xAC` reused both `UI-NAME-NPC-CH04-CIVILIAN` (`Villager`/`村人`/`村民`) and
`UI-DESC-NPC-CH04-CIV`; and `0x86`/`0x88`/`0x96`/`0x99`/`0x9D` used stock
`0x02AD` ("Carcino territories"). Mutating `characters.json` in memory to
reintroduce CH-10 Witness or CH-11 Wagon `UI-DESC-NPC-CH04-CIV`, CH-18 Delegate
`Villager` / `CLASS_MERCENARY`, CH-01 Brigand `0x02AD`, cross-role description
sharing between `0x98` and `0x9C`, or swapped `descTextId` pairs across any
roster family (returning allies Neimi/Colm, core allies Amelia/Knoll, authored
characters Odo/Perrin, or enemy factions Soldier/Remnant) fails the regression
test closed.

### Interactions and save compatibility

Project-scoped under `examples/restoration-of-grado/` (`text/`, `data/`,
`src/grado_narrative_consumers.c`); dependencies: none; conflicts: none. Uses
zero new CJK glyphs, adds no compile-time flag, preserves Grado save schema v1
at `EXPANSION_SAVE_COMPAT_EPOCH=256`, and leaves vanilla `FE8_PROJECT=default`
and `src/data/characters.json` untouched.

### Automation

- `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeHostTests.test_tc_grado_char_desc_001_all_character_names_and_descriptions_are_consistent -v`
  — `scripts/localization/game_catalog/tests/test_grado_narrative_bindings.py`.
- `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings scripts.localization.game_catalog.tests.test_grado_m0b_qualification -v`
  — `scripts/localization/game_catalog/tests/test_grado_narrative_bindings.py`, `scripts/localization/game_catalog/tests/test_grado_m0b_qualification.py`.

### Cleanup and limitations

Temporary build and unittest scratch directories are removed automatically on
test exit. Automated CI deterministically validates all 102 `GRADO_CHAR_*`
slots' trilingual names/descriptions, cross-slot consistency invariants, pixel
widths, CJK glyph coverage, and release-provider parity; optional live visual
inspection confirms in-game help-box aesthetics.

## TC-GRADO-ESCORT-SUBSIDY-001: Explain conditional opening/post-prep gold subsidies and move escort NPCs safely toward destinations

- **Feature / originating issue:** `grado-m4-crisis-arc` /
  [#703](https://github.com/laqieer/fireemblem8-expansion/issues/703) (originating
  discussion: `#559` comment `#20948513`).
- **Supported configuration or artifact:** `FE8_PROJECT=restoration-of-grado`
  `FE8_PROJECT_PROFILE=primary` (`en`, `ja`, `zh-Hans`; default `en`; 32 MiB;
  epoch 256; standard & EZ-FLASH OMEGA), plus negative controls
  `FE8_PROJECT=default` and `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=reference`.
- **Prerequisites and clean starting state:** clean repository checkout with
  Python 3 and a host C compiler (`cc`/`gcc`); optional live ARM7TDMI
  verification uses a freshly built `primary` 32 MiB release ROM and `libmGBA`.

### Actions

1. Run the dedicated host C + real-map (`CH11.mar`, `CH15.mar`, `CH16.mar`) +
   compiled `EventScr` bytecode regression suite exercising real
   `providers/cp_script.c`, `providers/cp_perform.c`, `providers/cp_data.c`,
   `src/bmidoten.c`, and `ch{02,11,15,16}_events.c`:

   ```sh
   python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_escort_and_subsidy -v
   ```

2. Validate Restoration of Grado trilingual text bindings, release providers,
   and M1/M2/M4/M5/M10 native suites plus wiki validation:

   ```sh
   python3 examples/restoration-of-grado/text/adapter.py check-release
   python3 examples/restoration-of-grado/m1/verify_m1_slice.py check-native
   python3 examples/restoration-of-grado/m2/verify_m2_slice.py check-native
   python3 examples/restoration-of-grado/m4/verify_m4_slice.py check-native
   python3 examples/restoration-of-grado/m5/verify_m5_slice.py check-native
   python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-native
   python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate
   ```

3. Optionally, boot Chapter 11 on the rebuilt `primary` 32 MiB release ROM
   under `libmGBA` (both with `STATE-RENAIS == FULL` and `LIMITED`): confirm
   post-prep `SCN-CH11-RENAIS-SUBSIDY` plays before `+1,000G` under `FULL` (and
   zero dialogue / `+0G` under `LIMITED`), confirm Grain Wagons advance east
   outside Krahl's Longbow range while enemies live, and confirm both wagons
   autonomously cross bridge `(9, 6)` into depot `(18, 6)` with zero Rescue,
   fire `UI-NOTICE-CH11-GRAIN-DELIVERED` once, keep `EVFLAG_GAMEOVER == 0`, and
   unlock Amelia's Seize at `(18, 6)`.

### Expected result

- In **CH-11**, post-prep `EventScr_GradoCh11_Opening` plays
  `GRADO_MSG_SCN_CH11_RENAIS_SUBSIDY` (`NPC-RENAIS-COURIER` + `FID_Amelia`)
  immediately before `SVAL(EVT_SLOT_3, 1000)` + `GIVEITEMTOMAIN(GRADO_CHAR_AMELIA)`
  strictly inside the `STATE-RENAIS == FULL` guard (paid once after Prep exit).
- Across the full 22-chapter sibling family, **CH-16** plays
  `GRADO_MSG_SCN_CH16_WYVERN_BONUS` before `+500G` when `STATE-WYVERN == SHIELD`,
  and **CH-02** plays `GRADO_MSG_SCN_CH02_OPEN_STIPEND` before `+1,500G` at
  opening. All 4 new trilingual segments (`0x0423`..`0x0426`, `1,062` segments /
  `4,476` release slots) use zero new CJK glyphs.
- All three destination-escort green NPC groups (**CH-11** Grain Wagons,
  **CH-15** Rausten Envoy, **CH-16** Evacuees) bind
  `{ AI_A_06, GRADO_AI_B_ESCORT_DEST, GRADO_AI_C_NO_RECOVERY, 0 }`
  (`GRADO_AI_B_ESCORT_DEST = 0x13`, `GRADO_AI_C_NO_RECOVERY = 0x04`)
  through `providers/cp_script.c::AiTryExecScriptB` -> `GradoAi_DecideEscortMove`
  (preventing `DecideHealOrEscape` from diverting damaged `<50% HP` escorts):
  - **CH-11 Grain Wagons** compute an exact hostile multi-weapon danger map
    (using recovery-aware immobility and clearing all un-acted vacatable green
    escorts during hostile floods), advance safely east without walking into
    lethal range, cross bridge `(9, 6)` via terrain-only chokepoint fallback
    when blocked, escape cleanly into `(18, 6)` (or adjacent `(17..19, 5..7)`
    when Amelia stands on `(18, 6)`), mark `GRADO_FLAG_CH11_GRAIN_SAFE = 1` +
    `EVFLAG_TMP(22)` before clearing `pCharacterData` so
    `GradoCh11_IsConvoyLost()` never fires false Game Over, and trigger
    `UI-NOTICE-CH11-GRAIN-DELIVERED` once via an independent
    `EVT_LIST_CMD_E(EVFLAG_TMP(27))` misc event (including on same-turn Rescue
    delivery after another unit enters the depot area).
  - **CH-15 Rausten Envoy** autonomously walks into `(14..16, 4..6)` avoiding
    enemy range and Seize throne `(15, 5)`, and stays on-map (`AI_ACTION_NONE`)
    so `GradoCh15_IsEnvoyAlive()` remains true.
  - **CH-16 Evacuees** autonomously advance west to `(1, 4..8)`, escape via
    `FACING_LEFT`, increment `GRADO_FLAG_CH16_EVAC`, and trigger
    `SCN-CH16-EVAC-DONE`.

### Negative control

- With `STATE-RENAIS == LIMITED`/`NONE` in CH-11 or `STATE-WYVERN != SHIELD` in
  CH-16, zero subsidy/bonus dialogue plays and zero bonus gold is granted.
- Replacing `GRADO_AI_B_ESCORT_DEST` with pre-fix `AI_B_03` (`0x03`) leaves
  CH-11 Grain Wagons, CH-15 Envoy, and CH-16 Evacuees stationary (`AI_ACTION_NONE`
  at spawn), and clearing `ai_config` (`0` instead of `GRADO_AI_C_NO_RECOVERY`)
  causes `DecideHealOrEscape` to divert damaged `<50% HP` escorts, failing the
  behavioral regression test closed.
- Hoisting `TEXTSHOW` ahead of `BEQ` or replacing `TEXTSHOW` with `EV_CMD_NOP`
  in decoded `EventScr` bytecode for CH-02, CH-11, or CH-16 fails the bytecode
  guard audit closed.
- `FE8_PROJECT=default`, `FE8_PROJECT_PROFILE=reference`, and archival
  `fireemblem8.gba` builds are untouched.

### Interactions and save compatibility

Project-scoped under `examples/restoration-of-grado/` (`providers/cp_script.c`,
`providers/cp_data.c`, `providers/cp_perform.c`, `src/ch{02,11,15,16}_events.c`,
`text/`, `wiki/`); dependencies: none; conflicts: none. Adds no compile-time
flag, zero new CJK glyphs, preserves Grado save schema v1 at
`EXPANSION_SAVE_COMPAT_EPOCH=256`, and preserves Rescue-carry delivery/escort
as an optional player tactic.

### Automation

- `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_escort_and_subsidy -v`
  — `scripts/localization/game_catalog/tests/test_grado_escort_and_subsidy.py`.
- `python3 examples/restoration-of-grado/m4/verify_m4_slice.py check-native` and
  `python3 examples/restoration-of-grado/m5/verify_m5_slice.py check-native` —
  `examples/restoration-of-grado/m4/test_m4_medical_truth_ration.c`,
  `examples/restoration-of-grado/m5/test_m5_late_campaign.c`.
- `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings scripts.localization.game_catalog.tests.test_grado_m0b_qualification -v`
  — `scripts/localization/game_catalog/tests/test_grado_narrative_bindings.py`,
  `scripts/localization/game_catalog/tests/test_grado_m0b_qualification.py`.

### Cleanup and limitations

Temporary build and unittest scratch directories are removed automatically on
test exit. Automated host C real-map tests, compiled `EventScr` audits, and
live ARM7TDMI `libmGBA` CH-11/CH-15 verification deterministically cover
dialogue gating, exact danger avoidance, autonomous bridge/depot delivery,
non-disappearing CH-15 Envoy arrival, CH-16 west escape, and Seize unlock.

## TC-GRADO-TEXT-POLISH-001: Enforce Restoration of Grado natural narrative hygiene and trilingual voice parity

- **Feature / originating issue:** `grado-narrative-bindings` /
  [#712](https://github.com/laqieer/fireemblem8-expansion/issues/712) (originating playtest feedback:
  Discussion [#559](https://github.com/laqieer/fireemblem8-expansion/discussions/559#discussioncomment-20956790);
  authorized for autonomous trilingual LQA delivery under [#534](https://github.com/laqieer/fireemblem8-expansion/issues/534)).
- **Supported configuration or artifact:** `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary`
  (`en`, `ja`, `zh-Hans`; default `en`; 32 MiB modern AAPCS release/debug builds; save epoch `256`),
  plus clean host CPython 3.12 / GCC validation.
- **Prerequisites and clean starting state:** Clean repository checkout with Python 3, host C
  compiler (`cc`/`gcc`), modern `arm-none-eabi` toolchain, and `libmGBA` for live ROM verification.
  No new CJK font binaries or base ROM modifications are required.

### Actions

1. Validate bindings, release providers, and structural narrative hygiene across all `1,062`
   trilingual Grado segments (`en`, `ja`, `zh-Hans`):

   ```bash
   python3 examples/restoration-of-grado/text/adapter.py validate
   python3 examples/restoration-of-grado/text/adapter.py check-release
   ```

2. Run the focused host regression suites covering narrative hygiene positive and negative controls,
   CH-13..CH-18X left-speaker portrait activation, M7 support/ending policy and native C pixel
   rendering, M8 national ending reachability, and trilingual wiki generation:

   ```bash
   python3 -B -m unittest \
     scripts.localization.game_catalog.tests.test_grado_narrative_bindings \
     scripts.localization.game_catalog.tests.test_grado_m7_supports_endings \
     scripts.localization.game_catalog.tests.test_grado_m5_late_campaign \
     scripts.localization.game_catalog.tests.test_grado_balance_supports -v
   python3 -B examples/restoration-of-grado/m7/verify_m7_slice.py check-all
   python3 -B examples/restoration-of-grado/wiki/generate_wiki.py --validate
   ```

3. Build the `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary` modern release ROM and
   boot-verify live trilingual rendering in headless `libmGBA` (`GradoNarrativeLiveGoalWindowTests`
   and clean boot/chapter checks).

### Expected result

- All `918` polished Restoration of Grado narrative segments (`CH-00`–`CH-FINAL`, world-map
  narration, death quotes, unit descriptions, choice confirmations, `161` national ending segments,
  `122` solo/paired ending cards, and `132` support conversations) across `zh-Hans`, `en`, and `ja`
  pass `adapter.py validate`, `adapter.py check-release`, and native C pixel rendering (`<= 144px`
  battle bubbles, `<= 208px` map talk bubbles, `<= 192px` box/ending/description lines) with 100%
  glyph coverage in committed `graphics/fonts/grado/` atlases and zero new CJK font binaries.
- Zero `talk_dialogue_240` speech bubbles contain leaked screenplay speaker-name prefixes
  (`Name: ` / `名称：` / `名前：`).
- `SCN-CH17-OPEN-01-TALK`, `SCN-CH18-OPEN-01-TALK`, and `SCN-CH18X-OPEN-01-TALK` (alongside the
  six existing `CH-13`/`CH-15`/`CH-16` left-first scenes) activate `[OpenMidLeft]` before the left
  speaker's opening line across all three locales.
- All `122` `END-SOLO-*` and `END-PAIR-*` ending cards use consistent third-person chronicle prose
  within FE8's 5-line (2-line for `-DEAD`) limit, and `m7_reviewed_corpus.json` matches
  `catalog.{en,ja,zh-Hans}.json` identically.
- Zero anachronistic modern/software jargon (`这份读数`, `这一版`, `控制厅`, `測定値`, `this version of`)
  or drifted Oathsworn names (`誓言军`, `誓约军`, `誓約軍`) appear anywhere in the catalog (even across
  `[NL]` line breaks).

### Negative control

- Injecting a known-speaker screenplay prefix (`巴德里克：`, `Baldric: `, `バルド：`) into any
  `talk_dialogue_240` segment or injecting anachronistic technical jargon (`这份读数`/`測定値`/
  `this version of`, including `[NL]`-split variants) or drifted Oathsworn faction names (`誓言军`/
  `誓約軍`) fails `adapter.py validate` closed, while ordinary non-speaker dialogue colons
  (`Remember: hold the gate!`, `记住：守住大门！`, `注意：門を守れ！`) and non-jargon Chinese
  verb-quantifier phrases (`克诺鲁解读数百年前的碑文。`, `克诺鲁阅读数本古书。`) pass cleanly.
- Removing `[OpenMidLeft]` before the left speaker's line in `SCN-CH17/18/18X-OPEN-01-TALK` fails
  `test_m5_two_speaker_dialogues_activate_left_portrait_before_left_speaker_text` closed.
- `FE8_PROJECT=default`, `FE8_PROJECT_PROFILE=reference`, and archival `fireemblem8.gba` builds
  are unaffected.

### Interactions and save compatibility

Project-scoped under `examples/restoration-of-grado/` (`text/`, `data/m7_reviewed_corpus.json`);
dependencies: none; conflicts: none. Preserves all `bindings.json` message IDs, retired tombstones,
`#623` canonical terminology, `#326` committed CJK font atlases, platonic support policy
(`SUP-033` romantic-only), and save compatibility (`EXPANSION_SAVE_COMPAT_EPOCH=256`, 32 KiB SRAM,
Schema v1).

### Automation

- `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeNativeTests.test_narrative_hygiene_polish_and_negative_controls -v`
  — `scripts/localization/game_catalog/tests/test_grado_narrative_bindings.py`.
- `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_m5_late_campaign -v`
  — `scripts/localization/game_catalog/tests/test_grado_m5_late_campaign.py`.
- `python3 -B examples/restoration-of-grado/m7/verify_m7_slice.py check-all`
  — `examples/restoration-of-grado/m7/verify_m7_slice.py`.

### Cleanup and limitations

Temporary unittest directories are deleted automatically on teardown. Automated checks enforce
deterministic structural hygiene (zero known-speaker prefix leaks, portrait-slot focus,
`[NL]`-normalized anachronistic jargon and terminology drift blocking, FE8 ending line limits,
width/glyph/control parity, and live ROM rendering); literary naturalness, third-person chronicle
style, and character voice/pronoun consistency were validated through autonomous trilingual
editorial polishing and independent AI review as authorized under `#534` (distinct from human
native-speaker playtesting, which may continue asynchronously on refreshed bundles).

## TC-GRADO-HIDDEN-TREASURE-HINT-001: Remind players of hidden desert treasures and thief search in pre-prep chapter opening dialogue

- **Feature / originating issue:** `grado-m3-mid-campaign` /
  [#729](https://github.com/laqieer/fireemblem8-expansion/issues/729).
- **Supported configuration or artifact:** `FE8_PROJECT=restoration-of-grado`
  `FE8_PROJECT_PROFILE=primary` (`en`, `ja`, `zh-Hans`; default `en`; 32 MiB;
  epoch 256; plus `en-backup`, `ja-backup`, `zh-Hans-backup`), with negative
  controls `FE8_PROJECT=default` and `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=reference`.
- **Prerequisites and clean starting state:** clean repository checkout with
  Python 3 and a host C compiler (`cc`/`gcc`); optional live ARM7TDMI
  verification uses a freshly built `primary` 32 MiB ROM and `libmGBA`.

### Actions

1. Validate Restoration of Grado bindings, trilingual catalogs (`en`, `ja`,
   `zh-Hans`), zero-new-CJK-glyph coverage, release providers, and the
   22-chapter hidden-treasure audit:

   ```sh
   python3 examples/restoration-of-grado/text/adapter.py validate
   python3 examples/restoration-of-grado/text/adapter.py check-release
   python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeHostTests.test_tc_grado_hidden_treasure_opening_hint_001 -v
   ```

2. Run the compiled C M10 22-chapter opening/AREA runtime suite, M3 native
   mid-campaign suite, M0B native render probe, and trilingual Wiki verification:

   ```sh
   python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-native
   python3 examples/restoration-of-grado/m3/verify_m3_slice.py check-native
   python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_m0b_qualification -v
   python3 -B -m unittest examples.restoration-of-grado.wiki.test_generate_wiki -v
   ```

3. Optionally, start **CH-08 (The Salt Road)** on a built `primary` ROM in
   `en`, `ja`, and `zh-Hans` without pressing START: confirm that after Gerik,
   Marisa, and Tethys join and `UI-NOTICE-CH08-JOIN-MERCS` closes, Gerik and
   Amelia exchange `SCN-CH08-OPEN-TREASURE-HINT` warning of buried desert
   treasures and reminding the player to bring a thief before the Preparation
   Screen opens.

### Expected result

- Across all 22 Restoration of Grado chapters, **CH-08** is the sole chapter
  with Thief-guaranteed buried-treasure `AREA` events (5 sand zones: Killing
  Edge, Speedwings, Elfire, Dracoshield, Physic).
- `EventScr_GradoCh08_Opening` displays `GRADO_MSG_SCN_CH08_OPEN_TREASURE_HINT`
  (`0x0427`, `CHAR-AMELIA` + `CHAR-GERIK`, both guaranteed alive at CH-08 start)
  strictly after `GRADO_MSG_UI_NOTICE_CH08_JOIN_MERCS` (preserving the
  `MUSS(SONG_COMRADES)` / `MURE(0x2)` BGM sequence) and strictly before
  `CALL(EventScr_CommonPrep)` so players can deploy Rein or Colm on the
  Preparation Screen.
- All three locales (`en`, `ja`, `zh-Hans`) pass `adapter.py validate`
  (`<= 208px` map talk-bubble width, portrait/control bindings, narrative
  hygiene, zero new CJK glyphs), `check-release` (`1,063` segments / `4,477`
  release target slots), the native C M0B render probe (`3,189` records / `1,128`
  talk records), and trilingual Wiki CH-08 Story page generation.

### Negative control

- Omitting `GRADO_MSG_SCN_CH08_OPEN_TREASURE_HINT` or moving it after
  `CALL(EventScr_CommonPrep)` fails both the compiled C M10 runtime trace and
  the Python 22-chapter audit closed.
- Adding a hidden-treasure `AREA` handler to another chapter without a pre-prep
  trilingual thief-search opening dialogue fails the 22-chapter audit closed.
- Omitting `CHAR-GERIK` from `SCN-CH08-OPEN-TREASURE-HINT` speaker bindings
  fails `adapter.py validate` closed.
- `FE8_PROJECT=default`, `FE8_PROJECT_PROFILE=reference`, and archival
  `fireemblem8.gba` builds are untouched.

### Interactions and save compatibility

Project-scoped under `examples/restoration-of-grado/` (`src/ch08_events.c`,
`text/`, `m10/`, `wiki/`); dependencies: none; conflicts: none. Adds no
compile-time flag, zero new CJK glyphs, zero EWRAM/IWRAM delta, and preserves
Grado save schema v1 at `EXPANSION_SAVE_COMPAT_EPOCH=256`.

### Automation

- `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeHostTests.test_tc_grado_hidden_treasure_opening_hint_001 -v`
  — `scripts/localization/game_catalog/tests/test_grado_narrative_bindings.py`.
- `python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-native`
  — `examples/restoration-of-grado/m10/test_m10_playable_alpha.c`.
- `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_m0b_qualification -v`
  — `scripts/localization/game_catalog/tests/test_grado_m0b_qualification.py`.
- `python3 -B -m unittest examples.restoration-of-grado.wiki.test_generate_wiki -v`
  — `examples/restoration-of-grado/wiki/test_generate_wiki.py`.

### Cleanup and limitations

Temporary build and unittest scratch directories are removed automatically on
test exit. Automated compiled C M10 runtime execution, native M0B text/glyph
render probing, 22-chapter structural auditing, and trilingual Wiki validation
deterministically cover every acceptance criterion.





