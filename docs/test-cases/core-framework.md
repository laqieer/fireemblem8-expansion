# Core framework and authoring cases

These procedures cover the shipped core framework and contributor-facing
authoring capabilities listed by issue [#57](https://github.com/laqieer/fireemblem8-expansion/issues/57).
They reuse existing commands and semantic scenarios. They do not introduce a
second registry, harness, generated-data schema, or project ruleset.

## TC-TEXT-NATIVE-METRICS-001: Capture selected native fonts without a payload cycle

- **Feature / issue:** `modern-framework-build` /
  [#365](https://github.com/laqieer/fireemblem8-expansion/issues/365), extracted
  from [#314](https://github.com/laqieer/fireemblem8-expansion/issues/314), and
  [#411](https://github.com/laqieer/fireemblem8-expansion/issues/411).
- **Profiles and prerequisites:** supported ARM GCC/AAPCS source build, Python
  and existing repository build helpers. Run at the repository root. No ROM,
  save, external asset, libmGBA session or manual judgment is needed for this
  compile/measurement contract. A skipped ARM test is not completed evidence.
- **Starting state:** the automation owns fresh project/build directories.
  Preserve user work; no global clean is needed.

### Actions

1. Run `make expansion-modern-text-inputs expansion-modern-game-localization-declarations MODERN_CONFIG=debug MODERN_ABI=aapcs`.
   Inspect the selected output directory's single context and declaration
   header; neither command needs a compiled payload or measured font.
2. Run the native Make/font scenarios:

   ```bash
   python3 -m unittest scripts.modernize.tests.test_expansion_config.ProjectSelectionIdentityTests -k native -v
   ```

3. Run the source-only declaration and measured-storage scenarios:

   ```bash
   python3 -m unittest scripts.localization.game_catalog.tests.test_cli.CliTests.test_declarations_require_only_the_actual_message_header scripts.localization.game_catalog.tests.test_cli.CliTests.test_native_context_replays_macos_invoker_without_procfs scripts.localization.game_catalog.tests.test_cli.CliTests.test_native_context_selects_and_validates_actual_linker_scopes scripts.localization.game_catalog.tests.test_cli.CliTests.test_native_context_refuses_ambiguous_source_paths_before_replay scripts.localization.game_catalog.tests.test_cli.CliTests.test_native_font_dependency_migration_preserves_real_make_edges scripts.localization.game_catalog.tests.test_build_fixture.FixtureBuildTests.test_generated_cjk_storage_has_one_measured_native_owner scripts.localization.game_catalog.tests.test_build_fixture.FixtureBuildTests.test_build_uses_supplied_talk_widths -v
   ```

4. Run `python3 -m unittest scripts.modernize.tests.test_save_compat_epoch_modern_build -v`.
   An inherited identity-stamp parent resolves configuration exactly once per
   invocation for each BGM continuation policy. Its actual stamp retains the
   requested policy and default save epoch; changed epochs still invalidate the
   stamp without changing the configuration fingerprint.

### Expected result and controls

The actual native object inventory appears exactly once after a late dependency
file. Warm input dependency bytes remain unchanged during pure capture.
An implicit main Makefile still loads with preloaded `MAKEFILES`, and an actual
preloaded target-private compiler flag (`src/fontgrp-data.o`) appears only in
that target's captured native compiler recipe while keeping missing tools
unexecuted and emitting no `.o` or leftover `.makefiles` files. Dropping
inherited `MAKEFILES` during inner Make replay fails the check; an equivalent
Make spelling for the same preloaded target setting stays green.
direct/inherited and recursive callers at levels 0/1/2 retain the original
level and ordinary environment origin, not the recipe child's incremented
level. Top-level-conditioned native font flags, real objects and measured
widths must agree before and after a selected-width change. A negative
explicit invocation level refuses before replay, preserving prior context.
The existing standalone CLI behavior remains when original-level metadata
is absent; no context JSON schema or save/profile setting changes.
Actual spaced, repeated-space and quoted explicit entrypoint or nested included
source files must retain bytes, inode and modification time: replay must not
run their otherwise valid regeneration recipes under `-n`/`-B`.
Plain/spaced authored `.d` settings inside native output use the
same literal protection; suffix or output location cannot authorize a remake.
Ambiguous source names refuse before replay and preserve a previous valid context.
The temporary included-name transport is removed on success/failure and is
not written by ordinary `-n`. Normal output-sync and include-directory options
whose values contain `n` must still capture the complete native context and
reload changed raw font inputs. Repeat with short/long spellings and with
actual `-n`/`--just-print` controls: a flag value is not a dry-run flag.
The native raw-font scenario retains parallel direct/inherited controls and
also checks an actual serial `--output-sync=line` header request.
Populate the actual canonical object, header
and asset dependency-file inventories in a valid longer native root, then
repeat capture with `.ONESHELL` and real build-goal classification. Cold and
warm C inputs agree, every dependency input remains byte/inode/time-identical,
and no single-shell argument overflow or object compilation occurs.
These are real owned include fixtures, not a compiled full-source ROM.
Run actual ordinary C, preprocessed-data C and assembler producers alongside
capture under `-j2`, synchronizing their real dependency output between
flushes. Replay must succeed using complete dependencies and every selected
C compiler command must stage its dependency output. A refused compiler
remains an explicit error and preserves the previous good dependency.
Exercise ordinary C, preprocessed C, GAS and filtered SIO with both absolute
and relative build roots, standard recipes and `.ONESHELL`, and compiler
success/refusal. All32 combinations preserve the old complete dependency
until successful publication; successful rename must never mask refusal.
The SIO compiler's directory change must not escape into filtering or
publication, including the default relative filter-helper command.
Generated/reinstated/synthetic/locale/catalog C owners use the same publisher;
assembler and filtered SIO outputs publish only after their successful
producer/filter. No dependency edge is removed or whole build serialized.
The SIO fixture supplies an already-ready owned opaque payload and executes
the actual native assembler/filter; it does not qualify multiboot runtime or
an archival ROM build.
The existing debug ARM-enabled linker invocation runs this complete matrix in
Build CI with the host-only switch removed. Explicit host-only requests skip
before native tool discovery, even when an ARM compiler is installed.
Actual target-private compiler/preprocessor paths are recorded without executing
their sentinels, for both ordinary and spaced filenames. Also request capture
with missing spaced private compiler/preprocessor/scanner paths: the context
must preserve the requested tools without requiring their files or execution.
Changing a selected tool file at an unchanged path rebuilds
its native data product: the ARM version symbol changes14-to-15, and the
generated scanner dependency changes to the corresponding real input.
Repeat both real preprocessor and scanner transitions with spaced paths; each
is one literal prerequisite, not a split implicit target.
Private and spaced flags, physical source selection, ordinary/data/
reinstated/synthetic slots, and data preprocessing are retained. Capturing it
executes one native Make plan, no compiler/preprocessor/catalog and no hundreds
of sidecars. Ambiguous objects, wrong outputs and relative roots are refused.
Inherited compiler/preprocessor settings follow the original goal traversal;
warm width transitions and their captured native inputs agree.
Actual all/ELF/ROM and linker-check entrypoints still yield exactly the selected C inventory
and one plan. Compiler/preprocessor sentinels must not execute even for
library discovery; assembly and unrelated non-C preparation remain outside
the context. An ordinary dry profile request still invokes its recursive
Make command with the real profile arguments.
Private ELF and inherited ROM/link-check linker choices match the actual link
scope. Repeated identical choices are valid; conflicting choices refuse
without replacing a previous context. Non-linking plans retain their default
linker. A real no-goal CJK parent retains empty `MAKECMDGOALS`, inherits
changed widths 14/15 and rebuilds the measured native font data accordingly.

Cold English/pseudo and CJK font/message consumers compile before a payload
exists. Actual ARM objects show one generated CJK storage owner at the `0x1600`
floor and at a real 6,001-byte decoded maximum. Public CJK storage is incomplete;
the exported capacity equals the actual ARM storage symbol size even when
private C-layout inputs change the floor.
English remains exactly 4 KiB. An isolated declaration command needs only its
message header, and a changed count changes the compiled declaration contract.
A late fallback-header producer runs for cold and changed input counts.
Request a payload after compiling its declaration consumer with a fallback
header one entry larger than the unchanged stock English source. The actual
source/header range mismatch must fail explicitly, preserve every declaration
byte and keep its compiled count, without generating stock-bound fallback
output. Valid selected-project message/header pairs still generate normally.
An actual warm pre-split `.d`/`.headers.d` build consumes rebuilt font metrics
for both full and bare old header edges, including an inherited parent with
changed native compiler arguments. Only those obsolete edges disappear;
escaped real prerequisites still cause the next changed-header rebuild.
Cleanup of an owned build tree succeeds even when the catalog migrator refuses.
Populate an old warm native dependency, make its migrator unavailable and query
the complete canonical archival goal and object inventories. Both remain
queryable with the native input's bytes/inode/mtime unchanged and no migrator
invocation. Add an actual modern font object to that request: migration must
run and its failure remain explicit. This does not execute or qualify an
archival ROM build; real archival integration stays in complete CI.
English/pseudo object compile and unchanged rebuild do not invoke the unused
declaration generator; explicit declaration requests still work.
With an owned selected binary font width input, direct catalog/header and
custom-parent generation consume the original width and both decremented native values,
not the stale initial object. Only selected font-data dependency owners enter
this bootstrap; pure capture/declaration and cleanup remain independent.
Both public catalog/header aliases and an inherited catalog parent also work
for the default project with `en,ja` or `en,zh-Hans` in a 32 MiB debug build.
Their compiled System/Talk maps match the selected binary codepoint/width inputs
instead of using an English-only configuration fallback.

Private System/Talk Latin widths are 9/11 pixels, including a real cross-slot
ARM glyph relocation. Private Japanese System/Talk widths are 13/7; selected
European styles and counts are measured too. Existing width, Talk and fixed-name
consumers accept fitting data and refuse the next overflowing glyph using those
native maps. English/pseudo keeps the same selected Latin data. Bad native
counts, scalar/width bounds, bitmap lengths, missing symbols and wrong-machine
objects fail. Fake compiler/linker success cannot reuse stale measurement
objects or pass without emitting fresh native facts.
Also change only inherited/private System width flags in English and pseudo
default parents, sole named parents and direct font-object requests without
an explicit capture goal. The captured measurement AND original ARM font
object must reflect both changed values. Repeat an unchanged parent request:
the original object's modification time stays unchanged. Native ownership,
not top-level goal spelling or CJK selection, supplies the context dependency.

### Interactions, cleanup and limitations

This reuses project code/font/message selection and existing localization
interfaces. Conflicts are actual edits to those interfaces; there is no new
feature flag, locale, save field/epoch or archival prerequisite. The test removes
only its owned temporary directories. Production debug/release/default/
localized/archival ROM and RAM integration stays in complete Build CI.

This is native input/layout/measurement coverage, not retained-reference,
event/liveness/control, English-buffer-safety, corpus/glyph completeness or
whole-game qualification. It does not fix or close those dependent contracts.

## TC-TEXT-INITIAL-CACHE-001: Decode the first modern English message-zero lookup

- **Feature / originating issue:** `modern-framework-build` /
  [#363](https://github.com/laqieer/fireemblem8-expansion/issues/363),
  extracted from [#314](https://github.com/laqieer/fireemblem8-expansion/issues/314);
  #374 also covers generated termination, control operands, a singleton tree,
  bounded modern English lookups, compiler-selected reference admission,
  EN/qps-only admission, reusable final-payload storage validation, and bounded
  localized control streams.
- **Profile and prerequisites:** modern ARM7TDMI Thumb/AAPCS English-only
  and en/ja localized module ROMs; existing ARM GCC/binutils, libmGBA and
  Python. Preserve work; no base ROM, external asset, save fixture, GUI or new
  package.
- **Starting state:** the test owns a fresh temporary directory and boots
  with cleared EWRAM/IWRAM. Message0 is the first lookup.

### Actions

```bash
env -u GBA_PLAYTEST_HOST_ONLY python3 -m unittest scripts.localization.game_catalog.tests.runtime.initial_cache_native -v
python3 -m unittest scripts.localization.game_catalog.tests.test_selected_admission scripts.localization.game_catalog.tests.test_encode scripts.localization.game_catalog.tests.test_build_fixture.FixtureBuildTests.test_control_zeros_survive_generated_arm_catalog scripts.localization.game_catalog.tests.runtime.test_localized_game_text_runtime.LocalizedGameTextRuntimeTests.test_runtime_driver -v
```

The existing English text generator emits four fixture messages and
their header. The test compiles the real message consumer, RAM-copy helper
and ARM decoder, then links and boots its owned module ROM in libmGBA.
It captures the real 0,0,1,0,2,3 lookup records after 60 frames. Message 2
ends with an odd-length literal immediately followed by `[X]`; message 3
places a face-control operand with low byte zero after an odd-length literal.
Two further module ROMs exercise six control-bearing messages and four empty
messages. The latter positions a known byte after the compressed arrays and a
known leaf at the old singleton tree's out-of-range child, making a missing
compressed bit visible without altering the real decoder.
The en/ja module additionally boots a 28-entry generated test catalog and
captures bounded localized, fallback and malformed-control lookups.
One closed selector serves both the direct case and its compiler,
symbol-reader and objcopy facades. Explicit `MODERN_CC`/`MODERN_NM`/
`MODERN_OBJCOPY` win; otherwise use `MODERN_TOOLCHAIN_ROOT/bin` plus `PREFIX`,
or the prefixed tool on `PATH`. The facades exercise both root/custom-prefix
and prefix/PATH forms. Entrypoints are kept rather than dereferenced,
matching basename-sensitive drivers such as ccache. Partial explicit overrides
retain the other selected tools; empty/missing explicit tools fail.
Existing `MODERN_BINUTILS_DIR`, `MODERN_NEWLIB_INCLUDE` and
`MODERN_NEWLIB_LIB` overrides reach C compilation, assembly and linking;
the fixture checks actual forwarded argv, including paths with spaces.
The shared strict host-only parser recognizes all supported true values and
refuses invalid values without starting native work.

### Expected result

The first five records contain `Cache zero`10, `Cache zero`10, `Cache one`9,
`Cache zero`10 and `Odd`3. The sixth contains the five raw bytes
`41 10 00 01 00`, including the operand and terminator. The probe completes,
its active message count is 4, the message buffer remains 4096 bytes, and the
copied decoder address is in IWRAM below the stack. A valid message ID alone is
not a cache-validity bit.

The control fixture's six raw records are `e4 b8 80 10 00 01 00`,
`41 10 10 00 42 00`, `41 80 10 42 00`, `e4 b8 80 80 10 42 00`,
`80 00 01 00` and `80 01 00 42 00`. They cover a UTF-8 continuation,
including a glyph split across named definitions, both face-operand byte
positions and extended-control zero operands. Every singleton record is empty
and the probe completes.
The localized module uses a 5632-byte message buffer. It preserves low-zero,
high-zero and consecutive-zero face operands and a zero extended-control
argument, including English fallback. A premature terminator and an understated
decoded-size bound each produce the visible corrupt marker. Host tests also
exercise English, qps, absent and unpopulated fallback, transformed text, and
compiled generated catalog bytes.

The English bounded-lookup module checks an eight-byte destination at its
exact limit and one byte over, a six-byte message containing a zero face
operand, zero capacity, and an out-of-range message ID (`MSG_COUNT`). It also
checks the 4096-byte cache at its exact limit and one byte over, plus cache
invalidation after `StrInsertTact`, `StringInsertSpecialPrefixByCtrl`, and
`InsertPrefix`. The exact-limit payloads and adjacent guards remain intact;
overflow writes `<!LOC_OVF!>` and an out-of-range ID writes `<!LOC_INV!>`
truncated to the available destination. Zero capacity leaves the destination
unchanged.

`test_selected_admission.py` exercises compiler-selected per-unit native
observations (DWARF + ELF section bytes, `-fdump-tree-original`, and compiled
`EventScr`/`EventListScr` bytecode) through `observe-unit` and `admit-english`,
verifying direct text calls, finite ID tables, nested and positional retained
struct fields, mixed inherited/replacement tables, `StartShopDialogue` offset
boundaries (`gShopDialogueOffsetLut`), active included versus `#if 0` excluded
events, speaker/portrait/continuation operands, allocation header ownership,
and the reusable `validate_final_payload_storage` validator on raw,
substitution, and post-transform payloads.

### Negative control

Before the fix, the same native ROM completes with empty first and second0
records, then correctly decodes1 and returns to0. This distinguishes the
cache defect from missing message data or an uninitialized decoder. A
compiler failure, host stub or completion marker alone is not this evidence.
Before the bounded-lookup fix, the one-byte-over destination and cache writes
overwrite their adjacent guards, zero capacity still writes the message, and
out-of-range IDs read past `gMsgTable`.
Before #374's reference and storage admission, EN/qps-only builds skipped
source/reference/control/storage admission, dangling or retired IDs and
shop-offset overflows passed without failure, and wrapping-induced or
substitution-induced buffer overflows were not rejected before publication.
Per-unit `.textobs.d` dependencies ensure an unchanged build runs zero unit
re-observations and preserves prior per-file publications on rejection.
Before #374's terminator fix, the odd-length message lacked a standalone
terminator and the native case returned `Odd` followed by unrelated bytes.
With the exact pre-fix generator, the controlled singleton ROM returns `A`
instead of the empty string, and the low-zero face and both zero-extended
records differ from their expected bytes.
Before the localized framing correction, the real C consumer treats the
first operand zero as a terminator and returns a corrupt marker for valid
streams; an understated decoded-size bound is not enforced.

### Interactions and save compatibility

The validity marker exists only in the modern non-CJK consumer; it does not
change the public lookup interface, valid cache transitions, 4KiB buffer or
archival code/data path. The localized consumer uses the existing bit and
storage bounds plus semantic control validation. Both are transient,
not a save/config/epoch field. Its alignment and total ROM/RAM impact remain
subject to existing linked budgets and complete candidate/master profiles.
When regenerating the default linked reports, also regenerate their existing
`make expansion-modern-autoplay-strategy-budget` consumer from coherent
baseline/router/reference ELFs. Its host structured-budget case checks both
debug/release baseline addresses and derived deltas; a report matching only its
own ELF does not establish that cross-report contract.
Regenerate the existing `expansion-modern-localization-budget` rollups for both
configurations too. Their parsed regional headroom must match the corresponding
default linked report, including the validity marker's aligned RAM allocation.
No new flag, resolver, locale, registry or feature conflict is introduced.

### Automation and cleanup

`initial_cache_native.py` supplies generated-data, native compile/link/layout
and actual target-RAM byte observations. The existing modern debug linker
gate invokes it explicitly with the real selected tools and host-only mode
unset. Complete Build retains release, localized and archival integration.
The test removes only its owned temporary source/object/ELF/ROM/capture tree.

### Limitations

This is module-native cache and byte-decoder coverage, not a complete
game/locale profile or selected project. It does not qualify every localized
consumer or fix invalid-ID handling, English control/width safety, Huffman corpus
coverage, production translations, glyphs or Grado gameplay.
There is no material manual-only criterion.

## TC-TEXT-NATIVE-TRANSFORM-001: Preserve native control operands and substitutions

- **Bug / issue:** [#377](https://github.com/laqieer/fireemblem8-expansion/issues/377),
  part of [#314](https://github.com/laqieer/fireemblem8-expansion/issues/314).
- **Profiles and prerequisites:** modern ARM7TDMI Thumb/AAPCS English and
  English/qps module ROMs, existing ARM GCC/binutils, Python and libmGBA; a
  host C compiler for the localized-profile comparison. No base ROM, save,
  GUI or new package is needed.
- **Starting state:** preserve user work. The native harness generates its own
  text and boots with cleared RAM; its temporary inputs and artifacts are
  removed after each scenario.

### Actions and expected result

1. Run the native cases with host-only mode unset:

   ```bash
   env -u GBA_PLAYTEST_HOST_ONLY python3 -m unittest scripts.localization.game_catalog.tests.runtime.initial_cache_native.InitialMessageCacheNativeTests.test_native_transforms_preserve_control_operands_and_boundaries scripts.localization.game_catalog.tests.runtime.initial_cache_native.InitialMessageCacheNativeTests.test_native_transform_capacity_and_guard -v
   ```

   The actual generated ARM decoder yields `41 10 10 00 42 80 20 00`.
   With tactician name `T`, both transforms yield
   `41 10 10 00 42 54 00`; prefixing `P` to the corresponding face-containing
   text yields `50 41 10 10 00 42 00`. Check the captured bytes and lengths
   for face and color payloads, a trailing `0x1f` operand, ordinary text,
   legacy glyph/spacing tokens, all four character slots, item and nested
   substitutions, and controls whose operands resemble `[Tact]`.
   Prefixes `50 80 01 00 51` and `50 10 10 00 51` retain the bytes
   after their zero-valued operands as well as the following text. Both
   transforms preserve ASCII boundary bytes `20` and `7f` alongside a
   `1f` control, a zero-valued operand and a tactician substitution.
   Terminator stripping retains an internal `1f` when followed by ASCII
   `20` or `7f`, while terminating the string at a trailing run of `1f`
   controls.
2. The same native cases use glyph/control collisions, such as
   `c2 80 20` and `e9 93 80 20`: preserve the legacy glyph bytes and
   expand the actual `[Tact]`. Check both transforms, prefix insertion and
   terminator stripping when a zero-valued color argument follows a glyph.
3. Check exact-fit and overflowing scratch/output cases. Overflow produces
   `<!LOC_OVF!>`; a bounded unterminated control produces `<!LOC_BAD!>`.
   The adjacent native output and linker-defined end-of-buffer guards remain
   unchanged. A contiguous ASCII special-transform output also succeeds at
   the exact output capacity and reports overflow one byte beyond it; an
   unterminated all-ASCII cache reports corruption without changing the guard.
4. Compare the localized profile:

   ```bash
   python3 -m unittest scripts.localization.game_catalog.tests.runtime.test_localized_game_text_runtime.LocalizedGameTextRuntimeTests.test_runtime_driver scripts.localization.game_catalog.tests.runtime.test_localized_game_text_runtime.LocalizedGameTextRuntimeTests.test_profile_compiles_and_layout_probes -v
   ```

   The same leading bytes `e9 93 80 20` are a UTF-8 scalar and a space
   there; both transforms retain them and expand only the following actual
   `[Tact]`. A prefix containing a zero-valued color argument and text
   containing a zero-valued face byte are preserved together. All four
   character IDs are read in order under bounds sanitization. The existing
   CJK runtime/layout assertions continue to pass.
5. Run `make expansion-modern-debugtools-phase-control-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
   and `make expansion-modern-autoplay-accelerated-fidelity-check MODERN_CONFIG=debug MODERN_ABI=aapcs`.
   The unchanged phase-control SRAM fingerprints and autoplay frame and
   semantic controls pass with the native bounded scan.
6. Run `make expansion-modern-starter-qol-check MODERN_CONFIG=debug MODERN_ABI=aapcs`.
   The unchanged clean-boot danger-overlay scenario reaches the normal
   difficulty map and shows 39 danger tiles; its default-profile negative
   control remains inactive. Before the terminator scan optimization, the
   normal-mode selection and subsequent map and overlay checkpoints fail.
7. Run the expanded item runtime gate with bundled content:

   ```sh
   FE8_ITEM_ID_CAP=0xCE FE8_EXPANSION_ITEMTEST=1 make expansion-modern-itemexpansion-check MODERN_CONFIG=debug MODERN_ABI=aapcs EXPANSION_STARTER_CONTENT=1 EXPANSION_MECHANICS_HOOKS=1 EXPANSION_MECHANICS_SAMPLE=1
   ```

   The production item, event, UI, link and save paths and the content
   mechanic all pass. Before removing the premature A input, this native
   transform candidate opened the world-map menu before the L jump and
   failed to reach player phase. The gate's assertions remain unchanged.

### Negative control and interactions

Before the fix, the real native decoder emits the complete face-containing
stream but both transforms stop at the zero operand; prefix insertion loses
the tail. A UTF-8-only iterator also mistakes native high-byte glyph/control
combinations for Unicode scalars and misses substitutions. These are byte
observations from the actual transform functions, not a phase marker. Before
the review correction, a zero-valued operand in a native prefix truncated that
prefix, and indexing the two-byte character array for slots 2 or 3 triggered
the bounds sanitizer.
Before the native ASCII length-scan optimization, the real debug
phase-control progression saved both suspend timestamps two frames later
and failed the unchanged normalized SRAM fingerprints.

No save field, configuration flag, locale, registry, generated-content format
or archival behavior changes. English/qps uses native single-byte glyphs;
localized profiles retain strict UTF-8. #374 owns input/reference and final
storage admission, while #375 owns renderer/resource qualification. There
is no additional feature conflict. The existing native decoder and the
capacity-free public `InsertPrefix` caller ABI remain unbounded; this case
does not qualify arbitrary inputs or a complete game. There is no
material manual-only criterion.

## TC-TEXT-NATIVE-TERMINATOR-001: Preserve native Huffman terminators

- **Issue:** [#512](https://github.com/laqieer/fireemblem8-expansion/issues/512).
- **Profiles and prerequisites:** modern debug/AAPCS English source build,
  ARM GCC/binutils, Python and libmGBA. No base ROM or GUI is required.
- **Starting state:** use owned temporary test outputs and the existing
  generated save-format fixtures; preserve unrelated builds and save data.

### Actions

1. Run the real generator and compressed-data decoder control:

   ```bash
   python3 -m unittest scripts.texttools.tests.test_textprocess_publication.TextPublicationTests.test_terminal_zero_after_unpaired_literal_is_encoded scripts.texttools.tests.test_textprocess_publication.TextPublicationTests.test_make_regenerates_default_text_when_generator_changes -v
   ```

2. Run the actual ARM decoder and consumer:

   ```bash
   env -u GBA_PLAYTEST_HOST_ONLY python3 -m unittest scripts.localization.game_catalog.tests.runtime.initial_cache_native.InitialMessageCacheNativeTests.test_odd_and_even_literals_terminate_on_native_arm -v
   ```

3. Run `make expansion-modern-savefmt-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
   for the actual game ROM and existing save diagnostics. The helper owns its
   fixture outputs and checks complete SRAM hashes through display and Back.

### Expected result and negative control

Odd- and even-length literals, a multibyte literal and a control-prefixed
message decode to their authored bytes followed by a zero. A changed generator
causes the default Make target to run it again, even with a configured-wrapper
and configuration fragment present in the disposable fixture, without touching
their source sentinel. Before the fixture isolation fix, the wrapper redirected
Make and overwrote that sentinel. The ARM module reports `END`
with length3 and `PAIR` with length4; its existing cache records stay unchanged.
Before the fix the same generator omitted the final symbol and the ARM module
returned `ENDchchchchchch` with length15. Save diagnostics show their authored
text and leave SRAM unchanged through Back.

### Interactions and limits

This fixes terminal pairing only; #374 retains general source/control and
post-transform storage admission. The archival filter excludes the five
affected modern-only diagnostics. Huffman frequencies and compressed bytes
can change; unaffected decoded symbols, message IDs, save formats and
per-file publication remain unchanged. The four corrupt, older and newer
save-diagnostic framebuffer fingerprints change because the text now ends at
its authored terminator; Back and erase SRAM checks remain unchanged. No flag,
persistent RAM or manual-only criterion is added. The automation removes only
its owned temporary fixtures. The shared-output stamps avoid repeated generator
invocations when regenerated outputs are unchanged.

## TC-CORE-001: Modern default build and archival split

- **Feature / originating issue:** `modern-framework-build` /
  [#3](https://github.com/laqieer/fireemblem8-expansion/issues/3),
  [#4](https://github.com/laqieer/fireemblem8-expansion/issues/4), and
  [#28](https://github.com/laqieer/fireemblem8-expansion/issues/28);
  [#102](https://github.com/laqieer/fireemblem8-expansion/issues/102)
  preserves these checks through resolved Make data, compiler diagnostics,
  generated linker inputs, and linked artifacts rather than source spelling.
- **Supported configuration or artifact:** clean supported-host source checkout;
  the default modern release AAPCS build.
- **Prerequisites and clean starting state:** run at the repository root with
  the modern compiler and libmGBA installed by `./scripts/quickstart.sh`.

### Actions

1. Run `make expansion-modern-toolchain-check`, then bare `make`.
2. Run `make expansion-modern-linker-check MODERN_CONFIG=release MODERN_ABI=aapcs`.
3. Run `make -n fireemblem8.gba` only when intentionally investigating the
   separately named archival lane; never use it as a substitute for step 2.

### Expected result

The bare target produces and boot-verifies the modern release ROM. The linker
gate verifies the release layout, header, budget, shifted run, and runtime
fingerprints through the supported modern path.

### Negative control

The default-lane and quickstart checks reject a missing or invalid modern
toolchain clearly. Bare `make` never resolves `tools/agbcc`; the legacy target
is reached only by its explicit name.

### Interactions and save compatibility

The default profile is independent of optional feature profiles. This build
selection changes no save bytes, save layout, migration, or compatibility
epoch; the archival lane retains its default-cap-only boundary.

### Automation

- `python3 -m unittest discover -s scripts/modernize/tests -p "test_build_default_lane.py" -v`
  — `scripts/modernize/tests/test_build_default_lane.py`.
- `python3 -m unittest discover -s scripts/modernize/tests -p "test_quickstart.py" -v`
  — `scripts/modernize/tests/test_quickstart.py`.
- `python3 -m unittest discover -s scripts/modernize/tests -p "test_modern_elf.py" -v`
  and
  `python3 -m unittest discover -s scripts/modernize/tests -p "test_build_mgfembp.py" -v`
  — resolved Make graph, generated linker input, and payload-artifact checks.
- `python3 -m unittest discover -s scripts/modernize/tests -p "test_expansion_config.py" -v`
  — parsed configuration and real preprocessor dependency controls.
- `make expansion-modern-linker-check MODERN_CONFIG=release MODERN_ABI=aapcs`
  — `tools/gba-playtest/scenarios/boot.json`.

### Cleanup and limitations

Use `make clean_fast` only to remove build artifacts. This proves the modern
release framework boundary; it does not claim byte identity with the original
ROM or make the archival lane a release requirement.

## TC-BUILD-HOST-DEPENDENCIES-001: Pure host Make goals skip unrelated archival dependencies

- **Feature / originating issue:** `modern-framework-build` /
  [#236](https://github.com/laqieer/fireemblem8-expansion/issues/236).
- **Supported configuration or artifact:** owned clean native-Make fixture
  that includes the repository's `archival_dependencies.mk` fragment and uses
  `/usr/bin/make`, `/usr/bin/cpp`, `/usr/bin/cc`, `/usr/bin/as`, and
  `/usr/bin/g++`. The ordinary-Make scan-demand control reuses the root
  `.SECONDEXPANSION`/`data_dep` rule shape with a logging scaninc stand-in,
  and the recursive assembly case builds the real repository scaninc
  tool in its owned fixture.
- **Prerequisites and clean starting state:** repository root on a host with
  the native build tools above installed; the test suite owns and cleans its
  temporary directories under `build/test-tmp/`.

### Actions

1. Run
   `python3 -m unittest scripts.modernize.tests.test_archival_dependencies -v`.
2. Run
   `python3 -m unittest discover -s scripts/modernize/tests -p "test_build_default_lane.py" -v`.
3. Run
   `python3 -m unittest scripts.localization.game_catalog.tests.test_final_delivery_gate -v`.

### Expected result

Bare `make`, explicit `make all`, and the inspected pure host
asset/generated-data/localization goals execute without creating or refreshing
unrelated archival `.d` files or preprocessing legacy C, including when legacy
sources change after a prior archival build. Explicit archival/C-object goals,
custom aliases, and `generated-data-link-check` still generate and include the
needed dependency makefiles, build the generated header before compiling the
native object, and rebuild after header or depfile churn. Mixed safe/unsafe
goal lists retain the dependency behavior in either order.
The same pure host/default requests also avoid the ordinary GNU Make eager
scaninc demand that the explicit archival asm/data object rules would
otherwise trigger before the host recipe starts.
The existing game-localization final targets also skip archival remakes.
Clearing only their suppression policy, without changing target names,
reintroduces real preprocessing in the negative control.
The real localization-test recipe's recursive width/text-edit children also
avoid C dependency remakes. Its unrelated Python catalog commands are replaced
only inside this dependency fixture; their correctness is not claimed by it.

The fixture executes the actual GNU-Make-resolved `all` and
`expansion-modern-legacy-ready` recipes, with a reduced intermediate boot target
and native assembly inputs. A bare/default recursion with outer `NODEP=1`
retains the real inner `NODEP=0` scaninc behavior: changing an included assembly
file rebuilds native object bytes, without preprocessing unrelated C. Known
MIDI/banim inventory goals exercise only dependency selection in this fixture,
not real asset conversion or compression. The actual root Make database must
admit the complete non-C inventory and exclude all C/data-C objects. Mixed
assembly/C goals still load C dependency files and generated headers, while a
mixed modern plus direct legacy assembly request keeps scaninc active and
rebuilds the native object after an included file changes.
The actual recursive
`expansion-modern-localization-profile-headroom-check` helper chain must also
remain closed over the same safe goal registry: its profile sub-makes execute
without unrelated archival scaninc, while an override that removes those helper
targets from the safe registry reproduces the pre-fix scan demand.

### Negative control

Before the fix, bare/default and pure host goals eagerly remade archival `.d`
files, and a mixed invocation containing a safe modern goal plus `legacy.o`
tried to compile before the generated header existed.
Before the mixed-goal follow-up, an explicit `NODEP=` plus
`ARCHIVAL_SCANINC_NODEP=` user override made those same host/default requests
execute the unrelated ordinary-Make scaninc probes again.
Before the mixed-goal follow-up, any `MODERN_GOALS` member implicitly forced
`NODEP=1`, so a request such as `make expansion-modern-clean asm/native.o`
left the explicitly requested object stale after an included assembly edit.
Before the recursive correction, both actual recipe chains caused native CPP
to generate the unrelated legacy dependency file.

### Interactions and save compatibility

The supported default lane remains the modern release build, and the archival
lane remains reachable only by its explicit target names. This Make dependency
selection changes no save bytes, save layout, migration, generated data, ROM,
or RAM behavior.

### Automation

- `python3 -m unittest scripts.modernize.tests.test_archival_dependencies -v`
  — `scripts/modernize/tests/test_archival_dependencies.py`.
- Build CI `build` job step
  `Check default build lane and quickstart legacy glue (issue #15)`
  includes
  `python3 -m unittest scripts.modernize.tests.test_archival_dependencies -v`
  before the linker gates.
- `python3 -m unittest discover -s scripts/modernize/tests -p "test_build_default_lane.py" -v`
  — `scripts/modernize/tests/test_build_default_lane.py`.
- `python3 -m unittest scripts.localization.game_catalog.tests.test_final_delivery_gate -v`
  — `scripts/localization/game_catalog/tests/test_final_delivery_gate.py`.

### Cleanup and limitations

The fixture cleans its owned directories automatically. If a failed local run
leaves one behind, remove only that run's identified fixture directory under
`build/test-tmp/`. This case proves host-side Make dependency behavior only; it
does not replace the separate modern ROM/link/runtime gates.

## TC-BUILD-GCC14-MENU-RETURN-001: GCC 14 menu callback return compatibility

- **Feature / originating issue:** `modern-framework-build` /
  [#197](https://github.com/laqieer/fireemblem8-expansion/issues/197).
- **Supported configuration or artifact:** modern release AAPCS
  `build/expansion-modern/release/aapcs/fireemblem8.gba`; explicit archival
  `fireemblem8.gba` control build.
- **Prerequisites and clean starting state:** repository root with
  `arm-none-eabi-gcc` 14.2.1, the remaining modern quickstart dependencies,
  and the archival toolchain installed. Record
  `arm-none-eabi-gcc --version | head -1` with the test result.

### Actions

1. Run `arm-none-eabi-gcc --version | head -1` and confirm GCC 14.2.1.
2. Run `make expansion-modern-boot-check MODERN_CONFIG=release MODERN_ABI=aapcs`.
3. Run `make fireemblem8.gba`.

### Expected result

GCC compiles each integer-returning menu callback without a return-mismatch
diagnostic, and the modern ROM links and passes boot verification. The
archival ROM also builds without changing its callback source behavior.

### Negative control

Before the fix, GCC 14 rejects the modern build because
`StealItemMenuCommand_Draw` and `ItemMenu_SwitchOut_DoNothing` use valueless
returns in integer-returning callbacks. Applying `return 0` to the shared
archival path is also invalid because it changes agbcc code generation.

### Interactions and save compatibility

The callbacks depend only on the existing `MenuItemDef` signatures. There are
no feature conflicts, generated-data or localization effects, or save-format
changes.

### Automation

- `make expansion-modern-boot-check MODERN_CONFIG=release MODERN_ABI=aapcs`
  — compiles, links, and boot-verifies the supported modern release ROM.
- `make fireemblem8.gba`
  — proves the guarded source preserves the explicit archival build lane.

### Cleanup and limitations

Use `make clean_fast` only when generated outputs must be removed. This case
proves build compatibility and the archival lane boundary; it does not claim
that modern ROM output is byte-identical to the original game.

## TC-CORE-002: Configuration identity rejects invalid values

- **Feature / originating issue:** `configuration-identity` /
  [#8](https://github.com/laqieer/fireemblem8-expansion/issues/8).
- **Supported configuration or artifact:** modern AAPCS `debug` and `release`
  source profiles, configured either through `./configure` or a one-off Make
  override.
- **Prerequisites and clean starting state:** repository root; remove an
  unwanted `config.autotools.mk` or use explicit command-line values.

### Actions

1. Run `./configure --help`, configure a supported profile, then run `make`.
2. Run `make expansion-modern-rom MODERN_CONFIG=debug MODERN_ABI=aapcs` and
   the matching release command.
3. Run `python3 -m unittest scripts.modernize.tests.test_expansion_config -v`.

### Expected result

Each ROM has a valid header and embedded metadata record. Debug and release
produce distinct deterministic configuration fingerprints, while direct
one-off overrides retain the documented precedence.

### Negative control

The configuration suite and Make resolver reject malformed fields,
non-binary flags, incompatible locales, and `MODERN_ABI=apcs-gnu` for linked
targets before compilation or linking starts.

### Interactions and save compatibility

Configuration identity is diagnostic unless a documented save-compatible
setting says otherwise. These profiles preserve the existing save format and
epoch; optional feature dependencies remain validated by their own resolver.

### Automation

- `python3 -m unittest scripts.modernize.tests.test_expansion_config -v`
  — `scripts/modernize/tests/test_expansion_config.py`.
- `make expansion-modern-rom MODERN_CONFIG=debug MODERN_ABI=aapcs`
  — `scripts/modernize/verify_rom_header.py`.
- `make expansion-modern-rom MODERN_CONFIG=release MODERN_ABI=aapcs`
  — `scripts/modernize/verify_rom_header.py`.

### Cleanup and limitations

Run `make distclean` only to remove Autoconf output and `make clean_fast` for
build artifacts. This case does not add a runtime kill switch or a new
configuration registry.

## TC-CORE-003: Save compatibility preserves data

- **Feature / originating issue:** `save-compatibility` /
  [#2](https://github.com/laqieer/fireemblem8-expansion/issues/2).
- **Supported configuration or artifact:** modern AAPCS debug and release
  source builds with synthetic test SRAM only.
- **Prerequisites and clean starting state:** start from the repository root;
  do not use a committed save, savestate, or ROM fixture.

### Actions

1. Run `python3 -m unittest scripts.modernize.tests.test_save_format_tool -v`.
2. Run
   `GBA_PLAYTEST_HOST_ONLY=1 python3 -m unittest discover -s tools/gba-playtest/tests -p "test_save_compat_scenarios.py" -v`.
3. Run `make expansion-modern-savefmt-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
   and repeat for release.
4. In the debug clean-boot route, observe CURRENT, choose Back for an
   incompatible fixture, then confirm Erase only in its separate fixture.

### Expected result

Host migration performs a non-destructive out-of-place conversion. The live
scenarios cover CURRENT, every classifier state, Back preservation, confirmed
Erase, ordinary save/load, and Suspend/Resume through real engine paths.

### Negative control

Back leaves synthetic SRAM unchanged. Corrupt, older, newer, and
configuration-incompatible inputs are diagnosed rather than silently wiped;
Erase occurs only after its confirmation action.
For the debug Suspend/Resume route, adding an A pulse at frames 1590-1594
in a disposable copy of the scenario reproduces the missing suspend and
resumed-state probes on the #377 native-transform candidate. Earlier ROMs
may ignore that pulse during the preceding transition.

### Interactions and save compatibility

This is the save contract itself. It remains compatible with existing
debug/release profiles and optional framework flags unless a future change
documents and bumps the format or epoch.

### Automation

- `python3 -m unittest scripts.modernize.tests.test_save_format_tool -v`
  — `scripts/modernize/tests/test_save_format_tool.py`.
- `GBA_PLAYTEST_HOST_ONLY=1 python3 -m unittest discover -s tools/gba-playtest/tests -p "test_save_compat_scenarios.py" -v`
  — `tools/gba-playtest/tests/test_save_compat_scenarios.py`.
- `make expansion-modern-savefmt-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  — `tools/gba-playtest/run_save_compat_checks.py`; its suspend scenario
  checks both saved slots, restored state, framebuffer and normalized SRAM.

### Cleanup and limitations

Generated SRAM belongs under ignored build output and may be removed with
`make clean_fast`. In-console structural migration remains intentionally
unsupported; the documented host migration tool owns it.

## TC-PLAYTEST-ERASE-WARNING-001: Verify save-erase warning lifecycle

- **Feature / originating issue:** `save-compatibility` /
  [#453](https://github.com/laqieer/fireemblem8-expansion/issues/453), part of
  [#400](https://github.com/laqieer/fireemblem8-expansion/issues/400) and
  [#391](https://github.com/laqieer/fireemblem8-expansion/issues/391).
- **Supported configuration or artifact:** clean source checkout with Python
  3 and a host C compiler (`gcc`/`cc` with `-std=gnu11`) for host-only
  behavioral checks of `src/save_compat_menu.c` (`default` and `-DMODERN=1`);
  modern AAPCS `debug` and `release` ROM builds via
  `expansion-modern-savefmt-check` for target-ROM rendering and live SRAM
  wipes.
- **Prerequisites and clean starting state:** run from the repository root.
  Host behavioral checks run under `GBA_PLAYTEST_HOST_ONLY=1` without any
  built ROM, save fixture, or `arm-none-eabi-gcc`. Perform mutation controls
  only on disposable copies of `src/save_compat_menu.c` and leave tracked
  sources clean.

### Actions

1. Run the host behavioral erase-warning suite:

   ```sh
   GBA_PLAYTEST_HOST_ONLY=1 PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests python3 -m unittest -v test_save_compat_gate_safety.EraseConfirmWarningActiveTests
   ```

   Also run the complete `test_save_compat_gate_safety` module under
   `GBA_PLAYTEST_HOST_ONLY=1` to confirm all other save safety checks remain
   green.
2. In separate disposable copies of `src/save_compat_menu.c`, execute the
   compiled host driver against six controls:
   - comment out `PROC_CALL(SaveCompatMenu_ShowEraseConfirm)` while retaining
     its text in a comment;
   - pass a wrong message ID instead of `MSG_SAVE_COMPAT_ERASE_CONFIRM`;
   - replace the `StartHelpBoxExt_Unk` warning call with call-like text inside
     a C string literal;
   - duplicate the `StartHelpBoxExt_Unk(..., MSG_SAVE_COMPAT_ERASE_CONFIRM)`
     call;
   - make `CloseHelpBox()` in `SaveCompatMenu_RouteEraseChoice()` conditional
     on `SAVE_COMPAT_CHOICE_ERASE_CONFIRMED` (Yes only);
   - add a harmless comment / equivalent formatting.
3. For target-ROM rendering and live SRAM wipe verification (distinct from
   host stubs), run the existing modern debug and release ROM gates:

   ```sh
   make expansion-modern-savefmt-check MODERN_CONFIG=debug MODERN_ABI=aapcs
   make expansion-modern-savefmt-check MODERN_CONFIG=release MODERN_ABI=aapcs
   ```

### Expected result

The clean source and harmless-comment/formatting control pass in both
`default` and `-DMODERN=1` host builds. Executing the real
`gProcScr_SaveCompatMenu` table and callbacks observes:

- selecting **Erase All Save Data** loads HelpBox graphics and displays
  `MSG_SAVE_COMPAT_ERASE_CONFIRM` (`0x0D55`) via `StartHelpBoxExt_Unk`
  **exactly once** before destructive confirmation or
  `InitGlobalSaveInfodata()`;
- choosing **Yes** (`MSG_843`) calls `CloseHelpBox()` strictly before
  `InitGlobalSaveInfodata()`, wipes SRAM once, updates
  `gSaveCompatMenuLastState` to `SAVE_COMPAT_CURRENT`, clears
  `gSaveCompatMenuActive`, and re-enters `StartSaveMenu()` under the original
  parent;
- choosing **No** (`MSG_844`) or pressing **B** (`onBPress`) still calls
  `CloseHelpBox()` (zero open HelpBoxes remaining), invokes
  `InitGlobalSaveInfodata()` zero times, returns to the Back/Erase menu, and
  exits via `GAME_ACTION_5` when Back is chosen.

The separate `expansion-modern-savefmt-check` ROM gates verify
`savecompat-erase.json` against the committed
`savecompat-erase-modern-debug.json` and
`savecompat-erase-modern-release.json` framebuffer (`confirm-shown`) and
normalized-SRAM (`erased`) fingerprints.

### Negative control

All five behavioral mutations fail the compiled host driver: removing
`PROC_CALL(SaveCompatMenu_ShowEraseConfirm)` (even when kept in a comment)
never opens the confirmation submenu or warning; a wrong message ID fails the
exact `MSG_SAVE_COMPAT_ERASE_CONFIRM` assertion; a C string containing
call-like text produces zero `StartHelpBoxExt_Unk` calls; duplicating the
warning call fails the exact-once and open-HelpBox cardinality checks; and
guarding `CloseHelpBox()` behind Yes fails both the **No** and **B**-cancel
cleanup scenarios. Before issue #453, the source-spelling tests accepted those
fragile bypasses.

### Interactions and save compatibility

Host execution compiles `src/save_compat_menu.c` and generated expansion
message IDs without touching any repository ROM/ELF or altering production
save bytes, format version, compatibility epoch, `savecompat-erase`
fingerprints, or `SaveCompatCompiledBoundaryTests`.

### Automation

- Host behavioral proof (compiled `src/save_compat_menu.c` + minimal host
  stubs, `default` and `-DMODERN=1`):
  `GBA_PLAYTEST_HOST_ONLY=1 PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests python3 -m unittest -v test_save_compat_gate_safety.EraseConfirmWarningActiveTests`
  — `tools/gba-playtest/tests/test_save_compat_gate_safety.py` and
  `tools/gba-playtest/tests/c/save_compat_erase_warning_driver.c`.
- Target-ROM visual and live SRAM wipe proof (modern debug and release ROMs
  in libmGBA):
  `make expansion-modern-savefmt-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  and
  `make expansion-modern-savefmt-check MODERN_CONFIG=release MODERN_ABI=aapcs`
  — `tools/gba-playtest/run_save_compat_checks.py` with
  `tools/gba-playtest/scenarios/savecompat-erase.json` and
  `tools/gba-playtest/fingerprints/savecompat-erase-modern-debug.json` /
  `savecompat-erase-modern-release.json`.

### Cleanup and limitations

The host unittest removes its own temporary directory under `build/`; remove
only manual disposable mutation copies. The host driver proves real compiled
proc-script routing, exact warning message ID/cardinality, and unconditional
`CloseHelpBox()` cleanup against minimal host stubs; it does **not** prove
GBA OBJ VRAM layout, glyph rendering, on-screen positioning, or physical
cartridge SRAM mutation, all of which remain owned by the modern debug and
release `expansion-modern-savefmt-check` ROM gates.

## TC-PLAYTEST-SAVE-CENSUS-001: Verify save-reference census completeness

- **Feature / originating issue:** `save-compatibility` /
  [#455](https://github.com/laqieer/fireemblem8-expansion/issues/455), part of
  [#400](https://github.com/laqieer/fireemblem8-expansion/issues/400) and
  [#391](https://github.com/laqieer/fireemblem8-expansion/issues/391).
- **Supported configuration or artifact:** clean source checkout with Python
  3, `arm-none-eabi-gcc`, `arm-none-eabi-nm`, and `arm-none-eabi-objdump`
  for the compiled reverse-reference census (`default` and `-DMODERN=1`);
  host-only CI (`host-tests`, `GBA_PLAYTEST_HOST_ONLY=1`, no ARM toolchain)
  for clean-skip verification; modern AAPCS `debug` and `release` ROMs via
  `expansion-modern-savefmt-check` in the `build` CI job for target-ROM
  runtime save scenarios.
- **Prerequisites and clean starting state:** run from the repository root
  with no prebuilt ROM or `.o` files required. The census generates its
  required localization and asset headers into an owned temporary directory
  under `build/` and cleans them up on exit. Keep all fixture mutations
  temporary and leave tracked sources clean.

### Actions

1. With `arm-none-eabi-gcc`, `arm-none-eabi-nm`, and
   `arm-none-eabi-objdump` on `PATH`, run the compiled save-boundary suite
   for both supported modes (`default` and `-DMODERN=1`):

   ```sh
   PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests python3 -m unittest -v test_save_compat_gate_safety
   ```

   This executes both `test_complete_production_reverse_reference_census`
   (preprocessing all tracked `src/*.c` units with `arm-none-eabi-gcc -E`,
   folding adjacent C string literals and selecting `asm`/`weakref` units,
   compiling every matched translation unit, and inspecting `.text` plus
   section-scoped non-code `.data`/`.rodata`/`ewram_data`/`iwram_data`
   relocations for both `_SAVE_INTERNAL_APIS` and `_MENU_ENTRY_SYMBOLS` via
   `arm-none-eabi-objdump`) and
   `test_census_catches_direct_quoted_angle_and_token_paste_callers`
   (temporary fixture controls for direct `WriteGameSave(0)`, quoted
   `#include "save_macro.h"`, angle-bracket `#include <save_macro.h>`,
   in-place `"..."` -> `<...>` include-form swap, `AUDIT_JOIN(WriteGame,
   Save)(0)` `##` token concatenation, split-string `__asm__` / `weakref`
   references, non-code `.data`/`.rodata`/`ewram_data`/`iwram_data`/static/
   multi-section save-API and menu-entry relocations, angle/token-paste
   `ProcScr_SaveMenu` bypasses, and comment-only / declaration-only
   non-callers).
2. Simulate the `host-tests` CI environment (no `arm-none-eabi-*` binaries
   on `PATH`, with `GBA_PLAYTEST_HOST_ONLY=1`). On a workstation where
   `arm-none-eabi-*` shares `/usr/bin` with `python3` and `gcc`, construct a
   disposable ARM-free `PATH` directory under `build/` containing only the
   host Python/C tools:

   ```sh
   (
     set -e
     bin="$PWD/build/.arm-free-bin-$$"
     mkdir -p "$bin"
     trap 'rm -rf "$bin"' EXIT
     for cmd in python3 gcc cc as ld; do
       p="$(command -v "$cmd" 2>/dev/null || true)"
       [ -n "$p" ] && ln -s "$p" "$bin/$cmd"
     done
     PATH="$bin" GBA_PLAYTEST_HOST_ONLY=1 PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests python3 -m unittest -v test_save_compat_gate_safety
     PATH="$bin" GBA_PLAYTEST_HOST_ONLY=1 PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests python3 -m unittest -v test_host_only_mode
   )
   ```

3. For target-ROM runtime save-format verification (separate from the
   source-corpus census), run the existing modern debug and release ROM
   gates executed by the `build` CI job:

   ```sh
   make expansion-modern-savefmt-check MODERN_CONFIG=debug MODERN_ABI=aapcs
   make expansion-modern-savefmt-check MODERN_CONFIG=release MODERN_ABI=aapcs
   ```

### Expected result

- **With the ARM cross-toolchain present:** all 11 tests in
  `test_save_compat_gate_safety` pass across both `default` and `-DMODERN=1`
  modes. Every tracked `src/*.c` file preprocesses cleanly with
  `arm-none-eabi-gcc -E`, the unmodified corpus matches
  `_SAVE_API_MULTIPLICITY`, `_EXPECTED_MENU_EDGES`, and the sole
  `gProcScr_GameControl -> StartSaveMenu` non-code relocation (with zero
  non-code `_SAVE_INTERNAL_APIS` relocations), and temporary direct,
  quoted-include macro, angle-bracket-include macro, `##` token-paste, and
  split-string `__asm__`/`weakref` fixtures all yield the identical
  `AuditSaveCaller -> WriteGameSave` relocation and are rejected when added
  to `_SAVE_API_MULTIPLICITY`. Replacing `#include "save_macro.h"` with
  `#include <save_macro.h>` produces identical relocations and does not hide
  the caller. Non-code `.data`/`.rodata`/`ewram_data`/`iwram_data`, static,
  anonymous, and multi-section fixtures are detected and attributed to their
  exact owning symbol (or `<section>+0x<offset>`). Comment-only and
  declaration-only fixtures emit zero edges.
- **In `host-tests` CI or the Action 2 ARM-free `PATH` subshell
  (`GBA_PLAYTEST_HOST_ONLY=1`):** `test_save_compat_gate_safety` reports
  `Ran 11 tests ... OK (skipped=6)` — all six methods of
  `SaveCompatCompiledBoundaryTests` skip cleanly with
  `"no arm-none-eabi compiler/binutils"`, while
  `SaveCompatDialogBackSemanticTests`, `EraseConfirmWarningActiveTests`, and
  `DiagnosticProbeGlobalsTests` pass, followed by `test_host_only_mode`
  passing.
- **In the `build` CI job (`expansion-modern-savefmt-check`):** proves live
  target-ROM `SaveCompatState` classification, Back SRAM preservation,
  confirmed Erase, migrated-v1 load, and debug Suspend/Resume in libmGBA; it
  does **not** run `SaveCompatCompiledBoundaryTests` or substitute for the
  source-corpus reverse-reference census. Neither `extended-host-tests` nor
  `legacy` runs `test_save_compat_gate_safety.py`.

### Negative control

Adding any unexpected direct, quoted-macro, angle-macro, token-pasted,
split-string `__asm__`/`weakref`, or non-code `.data`/`.rodata`/`iwram_data`
`WriteGameSave` reference to the expected-edge comparison fails
`Counter(...) == _SAVE_API_MULTIPLICITY`, adding an angle-bracket or
token-pasted `ProcScr_SaveMenu` bypass fails `_EXPECTED_MENU_EDGES`, and
adding `.rodata`/`ewram_data`/static/multi-section menu relocations fails
the sole `gProcScr_GameControl -> StartSaveMenu` non-code relocation check
without misattributing them to `gInnocent` or `gEwramProc`. Before
issue #455, the regex-based `_candidate_sources` prefilter omitted
angle-bracket macro callers (`#include <save_macro.h>`), `-I` quoted header
macro callers, and `AUDIT_JOIN(WriteGame, Save)(0)` token-pasted callers
even though their compiled ARM objects emitted real `WriteGameSave`
relocations.

### Interactions and save compatibility

Test-evidence repair only; no production C source, save-format layout,
`SAVE_FORMAT_VERSION_CURRENT`, `EXPANSION_SAVE_COMPAT_EPOCH`, ROM/RAM
layout, archival lane, or CI workflow topology changes. Preserves
`EraseConfirmWarningActiveTests`, `SaveCompatDialogBackSemanticTests`,
`DiagnosticProbeGlobalsTests`, and `expansion-modern-savefmt-check`.

### Automation

- Compiled ARM reverse-reference census and fixture controls (requires
  `arm-none-eabi-gcc`, `arm-none-eabi-nm`, `arm-none-eabi-objdump`; skips in
  `host-tests` CI):
  `PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests python3 -m unittest -v test_save_compat_gate_safety.SaveCompatCompiledBoundaryTests`
  — `tools/gba-playtest/tests/test_save_compat_gate_safety.py`.
- Host-only skip and non-ARM safety suite (`host-tests` CI lane):
  `GBA_PLAYTEST_HOST_ONLY=1 PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests python3 -m unittest -v test_save_compat_gate_safety`
  and
  `GBA_PLAYTEST_HOST_ONLY=1 PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests python3 -m unittest -v test_host_only_mode`
  — `tools/gba-playtest/tests/test_save_compat_gate_safety.py` and
  `tools/gba-playtest/tests/test_host_only_mode.py`.
- Separate target-ROM runtime save-compatibility scenarios (`build` CI lane):
  `make expansion-modern-savefmt-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  and
  `make expansion-modern-savefmt-check MODERN_CONFIG=release MODERN_ABI=aapcs`
  — `tools/gba-playtest/run_save_compat_checks.py`.

### Cleanup and limitations

Each test method deletes its owned temporary directory under `build/` on
exit (including generated headers and object files); remove only manual
disposable fixtures. `SaveCompatCompiledBoundaryTests` intentionally skips
in the `host-tests` CI job so host-only validation stays free of the ARM
cross-toolchain; full enforcement of the compiled census therefore requires
an environment with `arm-none-eabi-gcc`/`nm`/`objdump` installed, while
`expansion-modern-savefmt-check` independently proves target-ROM runtime
save behavior in the `build` CI job.

## TC-CORE-004: Generated data loop reports diagnostics

- **Feature / originating issue:** `generated-data-platform` /
  [#5](https://github.com/laqieer/fireemblem8-expansion/issues/5), with primary
  source discovery from [#234](https://github.com/laqieer/fireemblem8-expansion/issues/234).
- **Supported configuration or artifact:** clean source checkout with Python
  3; generated output is build-local.
- **Prerequisites and clean starting state:** use a disposable worktree for
  an authored edit; do not hand-edit `build/generated/data/`.

### Actions

1. Edit one supported JSON input in the disposable worktree.
2. Run `make generated-data-validate`, `make generated-data-generate`,
   `make generated-data-check`, and `make generated-data-test`.
3. Deliberately use an invalid or dangling reference in the disposable copy
   and retain its file, line, column, and breadcrumb diagnostic before reset.
4. Exercise the primary-source discovery control below for bundles, objectives
   and strategies. In an owned directory, create two matching filenames with invalid JSON and a nonmatching
   neighbor. The schema selector must return only the two matching paths in
   deterministic order without parsing their contents; ordinary loading must
   still fail on that invalid JSON. The base schema's single-file selector
   returns its supplied path without reading it.

### Expected result

Valid authored input generates deterministic C89 output and passes the drift
gate. A bad cross-table, range, duplicate, or reference value reports an
actionable source diagnostic instead of generating a partial success.
Primary input discovery and ordinary loading share the same filename selector.
Discovery never converts invalid source data into generated success or grants
filesystem access to a returned path.

### Negative control

The invalid disposable input fails validation and the check gate reports
drift. Generated output is never accepted as a new hand-authored source of
truth.

### Interactions and save compatibility

Tables resolve through the existing schema/dependency graph. A data-only
authoring round trip does not alter save layout or epoch; a future authored
ID expansion must use the separate typed-ID contract.

### Automation

- `make generated-data-validate && make generated-data-generate && make generated-data-check`
  — `scripts/generated_data/tests/test_cli.py`.
- `make generated-data-test`
  — `scripts/generated_data/tests/test_validators.py`.
- `python3 -m unittest scripts.generated_data.tests.test_cli scripts.generated_data.tests.test_cli_new_tables scripts.generated_data.tests.test_validators -v`
  — `scripts/generated_data/tests/test_cli_new_tables.py`.
- `python3 -m unittest scripts.generated_data.tests.test_chapterbundle_schema.ChapterBundleValidFixtureTests.test_source_path_discovery_does_not_parse_members_or_change_load_errors -v`
  — `scripts/generated_data/tests/test_chapterbundle_schema.py`.

### Cleanup and limitations

Reset the disposable source edit and run `make clean_fast` if needed. This
does not create a content pack, alter default Chapter 2, or replace a
hand-written callback with a second event router.

## TC-GENERATED-LAZY-REGISTRY-001: Construct generated-data schemas lazily

- **Feature / originating issue:** `generated-data-platform` /
  [#248](https://github.com/laqieer/fireemblem8-expansion/issues/248).
- **Supported configuration or artifact:** clean source checkout with Python
  3 and the existing validation-ownership host helpers; generated output and
  temporary repositories remain owned build-local artifacts.
- **Prerequisites and clean starting state:** start from the repository root,
  use only owned scratch directories, and compare results against direct eager
  schema construction inside the same checkout instead of inventing a new
  importer or registry.

### Actions

1. Create a `SchemaRegistry`, register mixed eager and lazy schemas, and
   resolve an exact version and the latest version while observing which
   factories actually run.
2. Attempt duplicate eager/lazy keys, noncallable factories, wrong returned
   identities, a raising factory, and recursive same-key resolution. Confirm
   failures are explicit and that a later valid resolve still succeeds.
3. Import the real generated-data registry in isolated commands and resolve a
   simple table (`shops`) and a transitive one (`autoplaystrategies`).
   Compare actual code and source receipts against an eager baseline command
   that imports every schema module. Static source admission must still cover
   all 16 factory-local schema imports while runtime imports remain limited to
   the selected schema and its genuine transitive dependencies.
4. Run `python3 -m scripts.generated_data validate --table shops`,
   `python3 -m scripts.generated_data generate --table shops`, and
   `python3 -m scripts.generated_data check --table shops` in owned output
   paths and compare the generated C and inventory text to direct eager
   `ShopsTableSchema()` output.

### Expected result

`all_names()` and latest-version selection inspect declared keys without
constructing unrelated schemas. `resolve()` invokes only the selected factory,
returns the same cached object on repeated success, and leaves failures
uncached. The real registry still declares the same 16 table names. Isolated
registry commands preserve complete static code admission while actual runtime
imports and source receipts stay bound to the selected schema. The chosen
`shops` validate/generate/check commands produce the same records, generated
bytes, and inventory text as direct eager schema construction.

### Negative control

Duplicate eager/lazy keys, noncallable factories, wrong returned identities,
recursive same-key resolution, and raising factories all fail explicitly.
Failed lazy construction must not poison later valid resolution. Lazy registry
construction does not bypass `load_records()`, input validation, generated
output checks, or source/receipt accounting.

### Interactions and save compatibility

This is an internal generated-data construction policy only. The public table
names, versions, source selection, validation, generated output, inventories,
ownership receipts, gameplay data, save format, localization, and ROM/RAM
behavior remain unchanged. Runtime import reduction is a construction effect,
not proof that broader ownership graphs fit their budgets.

### Automation

- `python3 -m unittest scripts.generated_data.tests.test_schema.SchemaRegistryTests -v`
  — `scripts/generated_data/tests/test_schema.py`.
- `python3 -m unittest scripts.generated_data.tests.test_cli_new_tables.CliShopsTests.test_lazy_registry_shops_cli_matches_direct_eager_schema_outputs -v`
  — `scripts/generated_data/tests/test_cli_new_tables.py`.
- `python3 -m unittest scripts.validation_ownership.tests.test_foundation.FoundationTests.test_real_generated_registry_commands_keep_lazy_runtime_imports_and_complete_static_code_admission scripts.validation_ownership.tests.test_foundation.FoundationTests.test_lazy_generated_registry_shops_generation_publishes_expected_outputs_through_make -v`
  — `scripts/validation_ownership/tests/test_foundation.py`.
- `python3 -m unittest scripts.docs_check_tests.test_check_docs.TesterCaseRegistryTests.test_generated_data_platform_cases_are_indexed_with_complete_procedures -v`
  — `scripts/docs_check_tests/test_check_docs.py`.

### Cleanup and limitations

Remove only the owned scratch directories each test creates. This proves lazy
schema construction through the existing registry seam; it does not add a new
registry protocol, weaken malformed-input rejection, or claim whole-report
resource fit.

## TC-GENERATED-MAP-PARSER-001: Initialize the map parser only for TMX validation

- **Feature / originating issue:** `generated-data-platform` /
  [#250](https://github.com/laqieer/fireemblem8-expansion/issues/250).
- **Supported configuration or artifact:** clean source checkout with Python
  3 and the existing native ownership-probe host environment; no ROM needed.
- **Prerequisites and clean starting state:** start at the repository root.
  Fresh isolated interpreters ensure a prior import cannot hide initialization.
  Use only the test-owned scratch directories.

### Actions

1. Run the isolated registry regression below. It makes TMX initialization
   unavailable, resolves all 16 real schema declarations, selects the
   chapter-bundle, chapter-objective and autoplay file/directory inputs, and
   actually loads them. Inspect unchanged versions, source paths, record
   counts and equal file/directory inventories.
2. Give each selected loader malformed JSON under the same guard. Each must
   raise its generated-data parse error naming the input, not skip the load.
3. With TMX parsing available, read Chapter 2's actual authored map dimensions.
   Change the manifest width, remove the TMX source, and supply malformed XML;
   each invalid input must retain the generated-data diagnostic.
4. Under the initialization guard, read a valid JSON fallback layout and
   observe its dimensions. Run the existing malformed/nonpositive fallback
   controls to retain their owner-facing rejection.
5. Run the real native registry control below. Ordinary local imports must
   remain statically admitted; actual selected code/source receipts and
   loaders remain independently observed.
6. Execute both objective and autoplay dependency-discovery CLIs. Compare
   their sorted inputs with their emitted depfiles, including the TMX
   implementation. Malformed primary JSON must fail without replacing a
   previously complete depfile.

### Expected result

Discovery/loading and JSON fallback maps work without initializing the TMX
parser. All declarations retain version 1; the committed bundle, objective
and autoplay inputs retain 1, 0 and 2 records respectively. File and directory
loads produce equal inventories. Actual TMX parsing still returns authored
dimensions and rejects invalid sources or inconsistent manifest dimensions.
Explicit dependency collection still discovers the parser's source without
depending on the removed transitive module attribute.

### Negative control

The pre-fix eager import fails the isolated initialization guard before
primary-source loading. Restoring it makes the regression fail. Malformed
primary JSON and malformed/missing/inconsistent maps remain rejected after
deferral; the optimization must not replace their validation.
The initial import-only correction fails actual dependency discovery with an
`AttributeError`; the direct collector binding and CLI regression cover that
coupled negative control.

### Interactions and save compatibility

Reuses the delivered lazy registry, TMX parser and native producer seams.
There are no new dependencies or conflicting profiles. All loaders, static
admission, source receipts and byte accounting remain required. There is no
gameplay, generated-content, localization, save/config, ROM/RAM, modern or
archival behavior change.

### Automation

- `python3 -m unittest scripts.generated_data.tests.test_schema.SchemaRegistryTests.test_registry_discovery_and_primary_loads_do_not_initialize_map_parser -v`
  — `scripts/generated_data/tests/test_schema.py`.
- `python3 -m unittest scripts.generated_data.tests.test_chapterbundle_schema.ChapterBundleValidFixtureTests.test_map_dimensions_keep_actual_tmx_validation_and_errors -v`
  — `scripts/generated_data/tests/test_chapterbundle_schema.py`.
- `python3 -m unittest scripts.generated_data.tests.test_chapterobjectives_schema.ChapterObjectivesSchemaTests.test_fallback_layout_metadata_fails_closed_with_owner_diagnostic -v`
  — `scripts/generated_data/tests/test_chapterobjectives_schema.py`.
- `python3 -m unittest scripts.generated_data.tests.test_autoplaystrategies_deps.AutoplayStrategiesDependencyTests -v`
  — `scripts/generated_data/tests/test_autoplaystrategies_deps.py`.
- `python3 -m unittest scripts.validation_ownership.tests.test_foundation.FoundationTests.test_real_generated_registry_commands_keep_lazy_runtime_imports_and_complete_static_code_admission -v`
  — `scripts/validation_ownership/tests/test_foundation.py`.

### Cleanup and limitations

Each test removes only its owned scratch directories. This proves deferred
initialization and preserved parsing/receipt behavior, not complete ownership
graph resource fit or an end-to-end performance percentage. No manual-only
criterion applies.

## TC-GENERATED-MANIFEST-INPUTS-001: Declare real manifest count support inputs

- **Feature / originating issue:** `generated-data-platform` /
  [#254](https://github.com/laqieer/fireemblem8-expansion/issues/254).
- **Supported configuration or artifact:** clean source checkout with Python
  3 and the existing Linux native ownership-probe environment; no ROM needed.
- **Prerequisites and clean starting state:** run from the repository root
  with only test-owned scratch directories. The confined registry keeps its
  fixed default environment; ordinary item-count controls also use cap `0xCE`.

### Actions

1. Run the real items registry regression below. It captures the actual
   schema, loader, primary JSON and item enum header, invokes the shared
   command factory and inspects native consumption and the parsed result.
2. Run file-backed and directory-backed structured fixtures whose count
   depends on an actual support-file value. Change that value at the same
   path in another immutable view and switch CURRENT/BASE/CURRENT.
3. Omit the support declaration, add an unread file, omit a consumed path
   from the final report, or provide duplicate, overlapping, absent,
   nonregular, escaping or noncanonical declarations. Also attempt a real
   source read during declaration, and a stateful selector that would read
   an otherwise unused extra support file after the count runs.
4. Run the existing ordinary file/directory/no-support registry and schema
   count controls. Inspect the actual item counts at default cap and `0xCE`.

### Expected result

The real default items result reports 206 records and exactly
`src/data/items.json` plus `include/constants/items.h` as consumed sources.
The header is not code. File/directory fixtures retain their actual selected
JSON paths; their counts follow the selected immutable header bytes without
stale reuse. All invalid declarations and incomplete consumption/reporting
reject. Ordinary items retain 206 committed records at both caps and 206/207
active records. The selector itself performs no content reads.

### Negative control

On pre-fix master the single real items command rejects an undeclared header
read. The real-schema regression removes only the new support declaration
inside its captured candidate and requires that original denial again.
The unchanged count method still reads the actual enum. Extra unread support
fails declared/consumed equality; omitted final paths fail
declared/reported/consumed equality. The original final-capsule selector call
let a stateful selector consume an otherwise unread extra file; the native
regression reproduces that incorrect acceptance and now rejects it. A guarded
selector proves it is invoked only in the read-free declaration capsule.
Changing implementation spelling without
changing these behaviors does not alter the expected result.

### Interactions and save compatibility

Reuses the delivered schema registry, immutable views and source-only command
adapters. Primary source selection and symbolic dependency names retain their
separate contracts. There are no new feature dependencies or profile
conflicts. No loader, observation, accounting or cleanup step is skipped.
No gameplay, generated-content, localization, save/config identity, ROM/RAM,
modern debug/release or archival output changes.

### Automation

- `python3 -m unittest scripts.validation_ownership.tests.test_foundation.FoundationTests.test_real_items_registry_declares_and_consumes_the_count_header scripts.validation_ownership.tests.test_foundation.FoundationTests.test_manifest_support_inputs_match_actual_file_and_directory_receipts scripts.validation_ownership.tests.test_foundation.FoundationTests.test_manifest_support_inputs_reject_invalid_declarations_and_receipts scripts.validation_ownership.tests.test_foundation.FoundationTests.test_manifest_support_inputs_follow_selected_immutable_view -v`
  -- `scripts/validation_ownership/tests/test_foundation.py`.
- `python3 -m unittest scripts.validation_ownership.tests.test_foundation.FoundationTests.test_manifest_support_selector_cannot_consume_an_unread_extra_input scripts.validation_ownership.tests.test_foundation.FoundationTests.test_manifest_support_selector_runs_only_in_the_read_free_capsule scripts.validation_ownership.tests.test_foundation.FoundationTests.test_manifest_support_report_cannot_omit_validated_inputs -v`
  -- `scripts/validation_ownership/tests/test_foundation.py`.
- `python3 -m unittest scripts.validation_ownership.tests.test_foundation.FoundationTests.test_generated_registry_uses_actual_structured_and_sequence_schema_counts scripts.validation_ownership.tests.test_foundation.FoundationTests.test_generated_registry_source_paths_uses_schema_selector_without_loading_records scripts.validation_ownership.tests.test_foundation.FoundationTests.test_generated_registry_requires_the_existing_schema_count_contract -v`
  -- `scripts/validation_ownership/tests/test_foundation.py`.
- `python3 -m unittest scripts.generated_data.tests.test_manifest.CollectEntriesTests.test_count_support_selection_is_metadata_only scripts.generated_data.tests.test_manifest.CollectEntriesTests.test_items_count_support_preserves_committed_and_active_counts -v`
  -- `scripts/generated_data/tests/test_manifest.py`.

### Cleanup and limitations

Each test removes only its owned scratch directories and checks native
session cleanup. This proves a host-only count-support declaration contract,
not complete graph resource fit or native AI-review qualification. No new
confined environment/profile surface or manual-only criterion is introduced.

## TC-CORE-005: Typed ID cap preserves default boundary

- **Feature / originating issue:** `typed-id-item-cap` /
  [#10](https://github.com/laqieer/fireemblem8-expansion/issues/10).
- **Supported configuration or artifact:** modern AAPCS default cap and
  expanded `FE8_ITEM_ID_CAP=0xCE` debug/release profiles.
- **Prerequisites and clean starting state:** repository root with a clean
  build directory; inspect DEFAULT and build-local ACTIVE contracts separately.

### Actions

1. Run `make expansion-modern-idspace-active-check` and
   `FE8_ITEM_ID_CAP=0xCE make expansion-modern-idspace-active-check`.
2. Run both expanded-cap runtime gates:

   ```sh
   FE8_ITEM_ID_CAP=0xCE FE8_EXPANSION_ITEMTEST=1 \
     make expansion-modern-itemexpansion-check MODERN_CONFIG=debug MODERN_ABI=aapcs
   FE8_ITEM_ID_CAP=0xCE FE8_EXPANSION_ITEMTEST=1 \
     make expansion-modern-itemexpansion-check MODERN_CONFIG=release MODERN_ABI=aapcs
   ```

3. Compare the DEFAULT committed header with the ACTIVE generated header.

### Expected result

The expanded record round-trips through item, UI, event, link, game-save, and
suspend routes while the active cap/table agree. The committed DEFAULT
contract remains vanilla-cap and unchanged.

### Negative control

The default cap refuses the expansion record, stale ACTIVE output self-heals
or fails clearly, and the archival lane fast-fails any widened-cap request.

### Interactions and save compatibility

Starter content may use the cap only with its documented dependencies. Item
encoding, packed save layout, checksum domain, and compatibility epoch remain
unchanged; class/chapter/unit widening is outside this pilot.

### Automation

- `python3 -m unittest scripts.generated_data.tests.test_idspace scripts.generated_data.tests.test_idspace_active -v`
  — `scripts/generated_data/tests/test_idspace_active.py`.
- `make expansion-modern-idspace-active-check`
  — `scripts/modernize/tests/test_idspace_active_check_gate_hermetic.py`.
- `FE8_ITEM_ID_CAP=0xCE FE8_EXPANSION_ITEMTEST=1 make expansion-modern-itemexpansion-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  — `tools/gba-playtest/run_item_expansion_checks.py`.

### Cleanup and limitations

Use `make clean_fast` to remove active generated artifacts. This case is the
item-cap pilot only, not a claim that every ID domain is widened or archival
compatible.

## TC-CORE-006: Debug tools are debug only

- **Feature / originating issue:** `debug-tools` /
  [#11](https://github.com/laqieer/fireemblem8-expansion/issues/11).
- **Supported configuration or artifact:** modern AAPCS debug ROM for the
  positive route and matching release ROM for the compiled-out control.
- **Prerequisites and clean starting state:** clean boot with no savestate;
  libmGBA is required by the mapped runtime scenarios.

### Actions

1. Run
   `python3 -m unittest discover -s tools/gba-playtest/tests -p "test_debugtools_registry.py" -v`.
2. Run `make expansion-modern-debugtools-tools-check MODERN_CONFIG=debug MODERN_ABI=aapcs`.
3. Repeat the gate for release and use the same clean input sequence.

### Expected result

The debug route opens the bounded hub, invokes each shipped tool with its
documented semantic effect, returns to an interactive map, and reports
diagnostics without persisting debug state.

### Negative control

Release compiles out the launcher and tool symbols; its runtime probe remains
all-zero over the same route rather than exposing an unreachable menu.

### Interactions and save compatibility

The subsystem uses the existing menu/proc seams and is independent of
generated data and optional gameplay. It changes neither save bytes, layout,
migration, nor compatibility epoch.

### Automation

- `python3 -m unittest discover -s tools/gba-playtest/tests -p "test_debugtools_registry.py" -v`
  — `tools/gba-playtest/tests/test_debugtools_registry.py`.
- `make expansion-modern-debugtools-tools-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  — `tools/gba-playtest/tests/test_tools_scenario.py`.
- `make expansion-modern-debugtools-tools-check MODERN_CONFIG=release MODERN_ABI=aapcs`
  — `tools/gba-playtest/scenarios/debugtools-tools-modern-release.json`.

### Cleanup and limitations

Exit the hub before stopping the scenario and use `make clean_fast` for
artifacts. The bounded tools are not an arbitrary memory editor, interactive
debugger, or release feature.

## TC-CORE-007: Runtime harness detects mismatch

- **Feature / originating issue:** `runtime-playtest-harness` /
  [#13](https://github.com/laqieer/fireemblem8-expansion/issues/13),
  [#401](https://github.com/laqieer/fireemblem8-expansion/issues/401), and
  [#444](https://github.com/laqieer/fireemblem8-expansion/issues/444).
- **Supported configuration or artifact:** Python 3 host-only suite and modern
  AAPCS debug/release ROMs built from the documented source commands.
- **Prerequisites and clean starting state:** clean boot with no save,
  savestate, or externally supplied ROM baseline. The backend probe and
  generated-homebrew integration checks require a host C compiler and libmGBA
  development headers and library.

### Actions

1. Run `GBA_PLAYTEST_HOST_ONLY=1 python3 -m unittest discover -s tools/gba-playtest/tests -v`.
   The host-only regression exercises registered ROM and debug ELF users,
   file-relative repository-root aliases, and owned temporary paths. For a
   focused check, run the `test_host_only_mode.py` or `test_retry_policy.py`
   command under Automation instead of the full host suite.

   To run the focused retry-default and timeout-loop bounds check in the
   host-only profile without an emulator, ROM, or save data, run:

   ```sh
   GBA_PLAYTEST_HOST_ONLY=1 python3 -m unittest discover -s tools/gba-playtest/tests -p "test_retry_policy.py" -v
   ```

   To run the region/pixel checks separately, run:

   ```sh
   python3 -m unittest discover -s tools/gba-playtest/tests -p "test_region_pixel_schema.py" -v
   python3 -m unittest discover -s tools/gba-playtest/tests -p "test_backend_probes.py" -v
   PYTHONPATH=tools/gba-playtest/tests python3 -m unittest -v \
     test_backend_integration.BackendIntegrationTests.test_generated_homebrew_full_lifecycle_and_policies
   ```

2. Build and capture a fresh debug ROM, then verify the capture under the
   behavior policy:

   ```sh
   make expansion-modern-rom MODERN_CONFIG=debug MODERN_ABI=aapcs
   python3 tools/gba-playtest/gba_playtest.py capture \
     --rom build/expansion-modern/debug/aapcs/fireemblem8.gba \
     --scenario tools/gba-playtest/scenarios/boot.json \
     --output build/tc-core-007-boot.json
   python3 tools/gba-playtest/gba_playtest.py verify \
     --policy behavior \
     --rom build/expansion-modern/debug/aapcs/fireemblem8.gba \
     --scenario tools/gba-playtest/scenarios/boot.json \
     --expected build/tc-core-007-boot.json
   ```

3. Create a build-local deliberately mismatched copy and verify that it fails
   without changing the matching capture:

   ```sh
   cp build/tc-core-007-boot.json build/tc-core-007-boot-mismatch.json
   python3 -c 'import json; from pathlib import Path; path = Path("build/tc-core-007-boot-mismatch.json"); expected = json.loads(path.read_text()); expected["checkpoints"][0]["framebuffer_hash"] = "fnv1a64-rgb24:0000000000000000"; path.write_text(json.dumps(expected, indent=2, sort_keys=True) + "\n")'
   if python3 tools/gba-playtest/gba_playtest.py verify \
     --policy behavior \
     --rom build/expansion-modern/debug/aapcs/fireemblem8.gba \
     --scenario tools/gba-playtest/scenarios/boot.json \
     --expected build/tc-core-007-boot-mismatch.json; then
     echo "expected mismatch unexpectedly passed"
     exit 1
   fi
   python3 -m unittest discover -s tools/gba-playtest/tests \
     -p "test_baseline_no_autorefresh.py" -v
   ```

   The fixture checks the matching capture's bytes and modification time after
   each `verify`; do not capture over an expected fingerprint.

### Expected result

The harness records provenance and semantic probes deterministically. Valid
behavior-policy verification succeeds while a changed checkpoint reports the
JSON path, expected value, and observed value. The compiled backend matches
the region RGB/FNV vector and ignores padding; the generated homebrew capture
shows blue, red, blue at the probed pixel and only the affected region changes.
Registered live classes skip
before a host-only artifact probe; the debug ELF test reaches its layout check
in normal mode. All three CLI subcommands (`capture`, `verify`, and
`backend-check`) default to zero retries, and the timeout retry loop enforces
zero-retry single-attempt execution and the bounded `MAX_RETRIES_CAP` ceiling
(including over-cap requests) without retrying non-zero exits.

### Negative control

`verify` cannot write or refresh a baseline. Host-only mode skips live tests
by its explicit switch, not artifact timing; malformed scenarios and mismatch
are failures, never retries or success-shaped fallbacks. Region/pixel coordinates
outside the framebuffer are rejected, and an inside pixel change alters its
region hash while an outside pixel change does not. Removing the debug
ELF owner's registration or guard is rejected; bypassing its guard reaches
the poisoned file probe. Renaming a supported root alias and using an owned
temporary path do not change their classifications. In a disposable checkout,
changing any one of `capture`, `verify`, or `backend-check`'s parser default
`--retries` value to `1` fails that subcommand's default assertion, and
breaking zero-retry handling or over-cap clamping in the retry helper fails
the retained retry-loop tests.

### Interactions and save compatibility

Runtime scenarios start clean and may observe save semantics without committing
save data. The harness is shared by debug/release target gates and changes no
ROM, save layout, or configuration identity itself.

### Automation

- `python3 -m unittest discover -s tools/gba-playtest/tests -p "test_baseline_no_autorefresh.py" -v`
  — `tools/gba-playtest/tests/test_baseline_no_autorefresh.py`.
- `python3 -m unittest discover -s tools/gba-playtest/tests -p "test_host_only_mode.py" -v`
  — `tools/gba-playtest/tests/test_host_only_mode.py`.
- `GBA_PLAYTEST_HOST_ONLY=1 python3 -m unittest discover -s tools/gba-playtest/tests -p "test_retry_policy.py" -v`
  — `tools/gba-playtest/tests/test_retry_policy.py`.
- `python3 -m unittest discover -s tools/gba-playtest/tests -p "test_region_pixel_schema.py" -v`
  — `tools/gba-playtest/tests/test_region_pixel_schema.py`.
- `python3 -m unittest discover -s tools/gba-playtest/tests -p "test_backend_probes.py" -v`
  — `tools/gba-playtest/tests/test_backend_probes.py`.
- `PYTHONPATH=tools/gba-playtest/tests python3 -m unittest -v test_backend_integration.BackendIntegrationTests.test_generated_homebrew_full_lifecycle_and_policies`
  — `tools/gba-playtest/tests/test_backend_integration.py`.
- `make expansion-modern-linker-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  — `tools/gba-playtest/gba_playtest.py`.

### Cleanup and limitations

Keep captures under ignored build output and remove them with `make clean_fast`
when finished. Screenshots are supplementary only; semantic probes, not
pointer/timing/source-text coincidences, are the behavioral oracle. The
generated-homebrew capture validates the harness, not a production game ROM.
The focused retry-policy check runs host-only without a ROM, emulator, save
data, or manual visual judgment and remains independent of the ROM and mismatch
controls.

## TC-PLAYTEST-STUB-AUDIT-001: Dedicated former-stub scenario checks and retained stub guards

- **Feature / originating issue:** `runtime-playtest-harness` /
  [#13](https://github.com/laqieer/fireemblem8-expansion/issues/13),
  [#391](https://github.com/laqieer/fireemblem8-expansion/issues/391),
  [#400](https://github.com/laqieer/fireemblem8-expansion/issues/400),
  [#451](https://github.com/laqieer/fireemblem8-expansion/issues/451).
- **Supported configuration or artifact:** Python 3 host-only playtest suite
  (`GBA_PLAYTEST_HOST_ONLY=1`) from a clean source checkout; no ROM, save, or
  toolchain is required for these host-fixture checks.
- **Prerequisites and clean starting state:** clean source checkout with
  committed `tools/gba-playtest/scenarios/combat.json`,
  `tools/gba-playtest/scenarios/save-load.json`,
  `tools/gba-playtest/fingerprints/combat-modern-debug.json`, and
  `tools/gba-playtest/fingerprints/save-load-modern-debug.json`. Keep mutation
  controls strictly in disposable temporary copies and delete only those copies
  afterward.

### Actions

1. Run the focused host-only selection covering the retained stub guards and
   the dedicated combat and save/load file tests:

   ```sh
   GBA_PLAYTEST_HOST_ONLY=1 PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests \
     python3 -m unittest -v test_stub_scenarios \
     test_combat_scenario.CombatScenarioFilesTests \
     test_save_load_scenario.SaveLoadScenarioFilesTests
   ```

2. In disposable temporary copies, repeat the scenario and fingerprint mutation
   controls for both `combat` and `save-load`:
   - missing, disabled, wrong-name, and empty-checkpoint scenarios against
     `CombatScenarioFilesTests` and `SaveLoadScenarioFilesTests`;
   - missing, malformed, and wrong-name fingerprints against
     `CombatScenarioFilesTests.test_committed_fingerprint_matches` and
     `SaveLoadScenarioFilesTests.test_committed_fingerprint_matches`;
   - a formatting-only rewrite (re-indented / re-ordered JSON keys) of the
     scenarios and fingerprints;
   - a framebuffer-only checkpoint mutation against
     `FormerlyStubbedScenariosAreEnabledTests.test_each_proves_semantic_state_not_framebuffer_only`.
3. In disposable temporary scenario-directory copies, verify that both an
   ordinary `stubs/combat.stub.json` directory and a symlinked `stubs`
   directory containing `combat.stub.json` are rejected by
   `NoStubsRemainTests`.
4. Run the normal complete host discovery
   `GBA_PLAYTEST_HOST_ONLY=1 python3 -m unittest discover -s tools/gba-playtest/tests -v`
   (and Build CI's host lane) and verify that the dedicated methods and all
   four retained `test_stub_scenarios` guards are selected together.

### Expected result

The focused host-only command passes all 16 retained tests (4 in
`test_stub_scenarios`, 5 in `CombatScenarioFilesTests`, and 7 in
`SaveLoadScenarioFilesTests`) for the committed scenarios. A formatting-only
rewrite continues to pass. Complete host discovery selects both dedicated file
test classes alongside the surviving stub guards.

### Negative control

Each missing, disabled, wrong-name, and empty-checkpoint scenario fails its
dedicated `CombatScenarioFilesTests` or `SaveLoadScenarioFilesTests` check;
each missing, malformed, and wrong-name fingerprint fails its dedicated
`test_committed_fingerprint_matches`. A framebuffer-only checkpoint fails the
retained `test_each_proves_semantic_state_not_framebuffer_only` guard. Both an
ordinary `stubs/combat.stub.json` directory and a symlinked `stubs` directory
containing `combat.stub.json` fail the retained
`NoStubsRemainTests.test_the_former_combat_and_save_stubs_are_gone`
specific-path guard (even though `Path.rglob("*.stub.json")` does not traverse
a symlinked directory).

### Interactions and save compatibility

Removes only the two grouped methods in `test_stub_scenarios.py` that
duplicated stronger checks in `CombatScenarioFilesTests` and
`SaveLoadScenarioFilesTests`. Preserves all three `NoStubsRemainTests` checks,
the semantic checkpoint guard, the live combat/save/load runtime gates, and
every candidate/master Build, security, review, and remote-completion gate.
No gameplay, configuration, save, locale, generated-data, ROM/RAM, or archival
behavior changes.

### Automation

- `GBA_PLAYTEST_HOST_ONLY=1 PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests python3 -m unittest -v test_stub_scenarios test_combat_scenario.CombatScenarioFilesTests test_save_load_scenario.SaveLoadScenarioFilesTests`
  — `tools/gba-playtest/tests/test_stub_scenarios.py`.
- `GBA_PLAYTEST_HOST_ONLY=1 python3 -m unittest discover -s tools/gba-playtest/tests -p "test_combat_scenario.py" -v`
  — `tools/gba-playtest/tests/test_combat_scenario.py`.
- `GBA_PLAYTEST_HOST_ONLY=1 python3 -m unittest discover -s tools/gba-playtest/tests -p "test_save_load_scenario.py" -v`
  — `tools/gba-playtest/tests/test_save_load_scenario.py`.
- `GBA_PLAYTEST_HOST_ONLY=1 python3 -m unittest discover -s tools/gba-playtest/tests -v`
  — `tools/gba-playtest/tests/host_mode.py`.

### Cleanup and limitations

Delete only the disposable temporary copies used for mutation controls; do not
mutate committed scenarios or fingerprints. These are host-fixture checks only:
do not infer live-ROM execution from host-only tests, and do not claim a
material CI speedup from test-count reduction alone.

## TC-PLAYTEST-STARTER-HOST-001: Honor host-only mode in starter ELF binding tests

- **Feature / originating issue:** `runtime-playtest-harness` /
  [#452](https://github.com/laqieer/fireemblem8-expansion/issues/452).
- **Supported configuration or artifact:** clean source checkout with Python 3
  running the host-only playtest lane (`GBA_PLAYTEST_HOST_ONLY=1`) and normal
  mode with disposable synthetic ELF paths and a test-owned `MODERN_NM` script;
  live ELF binding remains covered by `expansion-modern-starter-hook-check` and
  `expansion-modern-starter-qol-check`.
- **Prerequisites and clean starting state:** clean repository checkout with no
  required pre-built ROM or ELF; each test creates and cleans up only its own
  disposable files under ignored `build/`.

### Actions

1. Run the starter scenario and host-only regression modules in explicit
   host-only mode:

   ```sh
   GBA_PLAYTEST_HOST_ONLY=1 PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests \
     python3 -m unittest -v test_starter_features_scenarios test_host_only_mode
   ```

2. Run the focused starter host-only and normal-mode controls in
   `test_host_only_mode.py`:
   - Under `GBA_PLAYTEST_HOST_ONLY=1`, execute both methods on
     `StarterProbeBindingTests` across absent, partially built, and fully
     staged synthetic starter/default debug/release ELF sets with
     `host_mode.modern_elf`, `Path.is_file`, `Path.stat`, `Path.open`,
     `os.stat`, `builtins.open`, and
     `check_starter_probe_addresses.check_bindings` poisoned, while also
     running `StarterHookScenarioSchemaTests`.
   - With `GBA_PLAYTEST_HOST_ONLY` unset, execute both methods across absent
     (0/4), partially built (2/4), and fully present (4/4) synthetic ELF sets
     using a disposable `MODERN_NM` script so the real
     `check_starter_probe_addresses.check_bindings` validates all four committed
     debug/release enabled/default scenario and fingerprint pairs per method.
3. Run the existing focused probe-binding tool suite to retain real symbol
   resolution, configured `nm`, and Make-threading evidence:

   ```sh
   PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests \
     python3 -m unittest -v test_probe_bindings
   ```

### Expected result

In host-only mode, `StarterProbeBindingTests` skips before any path lookup,
stat, open, or checker invocation across absent, partial, and full artifact
states (and leaves every staged ELF byte-, size-, and mtime-identical), while
all four host-safe tests in `StarterHookScenarioSchemaTests` still run and pass.
In normal mode, absent and partial ELF sets skip explicitly without invoking
`check_bindings`, and all four supplied ELFs per method reach the real
`check_starter_probe_addresses.check_bindings` checker and validate all eight
committed scenario/fingerprint pairs.

### Negative control

On pre-fix `StarterHookScenarioSchemaTests` (and when bypassing
`StarterProbeBindingTests.setUpClass`), both binding methods probe
`Path.is_file` under `GBA_PLAYTEST_HOST_ONLY=1` and fail against the poisoned
probe. Removing `StarterProbeBindingTests` from `host_mode.LIVE_TEST_CLASSES`
or removing its `@host_mode.live_artifact_testcase` guard fails
`test_host_only_mode.py`. Supplying a mismatched symbol size through
`MODERN_NM` in normal mode raises `ProbeBindingError` from the real binding
checker. Owned temporary and generated-homebrew paths remain classified as
host-safe without claiming arbitrary Python origin analysis (`#405` is
separate).

### Interactions and save compatibility

Reuses the existing `host_mode.py` central guard, registry, and `modern_elf`
path seam with no new service, feature flag, or final gate. No gameplay, save
layout or epoch, localization, configuration identity, generated game data,
ROM/RAM, or archival build behavior changes.

### Automation

- `GBA_PLAYTEST_HOST_ONLY=1 PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests python3 -m unittest -v test_starter_features_scenarios test_host_only_mode`
  — `tools/gba-playtest/tests/test_starter_features_scenarios.py`.
- `PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests python3 -m unittest -v test_host_only_mode.HostOnlyClassificationTests.test_starter_elf_binding_owner_requires_registration_and_guard test_host_only_mode.HostOnlyLiveClassArtifactTimingTests.test_starter_probe_binding_skips_before_access_in_host_only_mode test_host_only_mode.HostOnlyLiveClassArtifactTimingTests.test_starter_probe_binding_normal_mode_missing_partial_and_present_paths`
  — `tools/gba-playtest/tests/test_host_only_mode.py`.
- `PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests python3 -m unittest -v test_probe_bindings`
  — `tools/gba-playtest/tests/test_probe_bindings.py`.

### Cleanup and limitations

Each test automatically deletes only its own disposable `TemporaryDirectory`
fixtures under ignored `build/`. This host regression proves pre-access
host-only isolation, guard/registration enforcement, and normal-mode real
binding-checker dispatch against synthetic ELFs; live linked ARM ELF
verification remains owned by `expansion-modern-starter-hook-check` and
`expansion-modern-starter-qol-check`.

## TC-PLAYTEST-SRAM-EXCLUSION-001: Reject null SRAM hash exclusion ranges

- **Feature / originating issue:** `runtime-playtest-harness` /
  [#450](https://github.com/laqieer/fireemblem8-expansion/issues/450)
  (part of [#400](https://github.com/laqieer/fireemblem8-expansion/issues/400),
  [#391](https://github.com/laqieer/fireemblem8-expansion/issues/391), and
  [#386](https://github.com/laqieer/fireemblem8-expansion/issues/386)).
- **Supported configuration or artifact:** clean source checkout with Python 3
  (`GBA_PLAYTEST_HOST_ONLY=1` host-only suite; no built ROM, ELF, libmGBA
  library, or external artifact is required).
- **Prerequisites and clean starting state:** start from a clean repository
  root checkout with no committed save, savestate, or built ROM required; any
  temporary JSON fixture files are created only under ignored `build/` output
  and removed automatically on test exit.

### Actions

1. Run the focused host-only scenario parser and SRAM-hash normalization suite:

   ```sh
   GBA_PLAYTEST_HOST_ONLY=1 PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests \
     python3 -m unittest -v test_scenario test_sram_hash_normalization
   ```

2. Using copies of the existing valid scenario fixtures — fixed schema v1
   (`test_scenario.valid_scenario`), bounded schema v2
   (`test_run_until.run_until_data`), and both schema v3 execution profiles
   (`test_accelerated_fidelity.profile_data` for `normal-fidelity` and
   `accelerated-fidelity`) — serialize JSON files with:
   - `"sram_hash_exclude_ranges": null` (with `sram_hash` omitted, `false`,
     and `true`), plus `[]`, `{}`, and `{"offset": 0, "length": 1}` controls;
   - `sram_hash_exclude_ranges` omitted (with `sram_hash` `false` and `true`);
   - `"sram_hash": true` with a valid ordered non-empty array such as
     `[{"offset": 0, "length": 1}, {"offset": 8, "length": 4}]` (and the same
     array with `"sram_hash": false`).
   Load each file through `gba_playtest.load_scenario` (and
   `gba_playtest.parse_scenario_data`).

### Expected result

Every present `null`, empty `[]`, or non-array (`{}`, range object, or scalar)
`sram_hash_exclude_ranges` declaration is rejected with an actionable
`PlaytestError` identifying `sram_hash_exclude_ranges` regardless of whether
`sram_hash` is omitted, `false`, or `true`, across schema v1, schema v2, and
both schema v3 profiles (`normal-fidelity` and `accelerated-fidelity`).
Omitting `sram_hash_exclude_ranges` remains accepted and parses to an empty
tuple `()` (exact whole-SRAM hash when `sram_hash` is enabled). Supplying a
valid ordered non-empty array with `sram_hash: true` preserves the declared
ranges, while supplying it with `sram_hash: false` is rejected. All existing
maximum-count (64), bounds, ordering, and normalized-hash tests remain green.

### Negative control

Against the pre-fix parser (`item.get("sram_hash_exclude_ranges")` checked via
`is not None`), `gba_playtest.load_scenario` silently accepted JSON
`"sram_hash_exclude_ranges": null` and returned `()` across v1, v2, and both
v3 profiles (including when `sram_hash` was `false`), causing all twelve
null-rejection subtests in `test_scenario.py` to fail with
`PlaytestError not raised`.

### Interactions and save compatibility

Depends only on the existing fixed/run-until/profile scenario parser
(`tools/gba-playtest/gba_playtest.py`) and the documented SRAM-hash policy
([`docs/save_format.md`](../save_format.md#sram-hash-policy-exact-vs-normalized)).
Conflicts: none (other than concurrent edits to those parser or test files).
Adds no compile-time flag, build gate, service, ROM change, save-format change,
locale change, configuration-identity change, generated-data change, or
archival-lane impact. Deliberate compatibility boundary: formerly accepted
malformed JSON `"sram_hash_exclude_ranges": null` is now rejected; authors
should omit the field for exact whole-SRAM hashing or supply a valid non-empty
array with `sram_hash: true`. Roll back by reverting the focused parser, test,
and documentation commit if a supported input regresses.

### Automation

- `GBA_PLAYTEST_HOST_ONLY=1 PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests python3 -m unittest -v test_scenario test_sram_hash_normalization`
  — `tools/gba-playtest/tests/test_scenario.py`.
- `GBA_PLAYTEST_HOST_ONLY=1 PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests python3 -m unittest -v test_sram_hash_normalization`
  — `tools/gba-playtest/tests/test_sram_hash_normalization.py`.

Deterministic host automation covers every assertion; no manual visual, audio,
or UX judgment and no target ROM are required to validate scenario-schema
rejection.

### Cleanup and limitations

Temporary JSON files created under ignored `build/` directories are removed
automatically when each test exits (or with `make clean_fast`). This case
validates host-side scenario loading and SRAM-hash normalization; live target
ROM capture/verify coverage remains owned by `TC-CORE-003` and `TC-CORE-007`.

## TC-CORE-008: Upstream scan records a human decision

- **Feature / originating issue:** `upstream-port-tooling` /
  [#12](https://github.com/laqieer/fireemblem8-expansion/issues/12),
  [#402](https://github.com/laqieer/fireemblem8-expansion/issues/402),
  [#415](https://github.com/laqieer/fireemblem8-expansion/issues/415),
  [#416](https://github.com/laqieer/fireemblem8-expansion/issues/416), and
  [#419](https://github.com/laqieer/fireemblem8-expansion/issues/419).
- **Supported configuration or artifact:** a local source checkout with a
  verified canonical `decomp` remote and ignored `build/upstream-port/` output;
  the state tests also run in a disposable Linux/Python fixture without a remote.
- **Prerequisites and clean starting state:** no unreviewed local state update;
  use a locally available canonical ref or explicitly fetch it first. The
  state-test fixture starts empty and needs no ROM or network.

### Actions

1. Run `python3 -m scripts.upstream_port scan --ref decomp/master --format text`
   and `drift` without an output path.
2. Generate a report only for explicitly selected non-merge SHAs under an
   ignored `build/upstream-port/` directory.
3. Review the report and manually record each port/skip/supersede/conflict
   decision with rationale and validation evidence, then run `verify`.
4. Run `python3 -m unittest tests.upstream_port.test_state -v` to exercise
   loaded and upserted decision statuses with and without evidence, including
   an existing pending record transitioning to pending and ported.
5. From the source repository root, run
   `python3 -m scripts.upstream_port verify --dry-run` and
   `python3 -m scripts.upstream_port --repo "$PWD" verify --dry-run`.
6. Run `python3 -m unittest discover -s tests/upstream_port -p test_classify.py -v`.

### Expected result

Scan and drift are read-only and deterministic. Report output contains only
the explicitly selected local commits; an accepted human decision is recorded
with its rationale/evidence before the port boundary can advance.
An existing pending record can remain pending or become ported; the ported
record retains the decision rationale and validation evidence.
Both dry runs list every gate as skipped without launching any gate command;
Git may run to discover the repository root. Normal `verify` executes
repository-relative gates at the resolved target Git top level. That same
root supplies `$GITHUB_WORKSPACE` expansion and workflow-pilot repository
authority, and no gate has a separate working directory. The source-tree
module is launched from its source repository root; it is not an installed
nested/external entrypoint.
The overlapping `linker/example.mk` path is classified as linker, not build.

### Negative control

The tool rejects a wrong remote, stale/diverged ref, merge report request,
unsafe/tracked/outside/symlink output path, missing decision evidence, or
attempt to mutate upstream source. A non-root target cannot become gate
authority or execution cwd. Both loaded records and upserts reject missing
rationale or validation evidence for every non-pending status; pending
records may leave those fields empty.

The following in-memory reversal of linker/build priority must report one
failure in the focused priority test without changing source files. Reordering
patterns within the linker family must still pass because precedence is unchanged:

```sh
python3 - <<'PY'
import sys, unittest
from unittest.mock import patch
from scripts.upstream_port import classify
sys.path.insert(0, "tests/upstream_port")
from test_classify import ClassifyPathTests

rules = classify._RULES
with patch.object(classify, "_RULES", (rules[1], rules[0], *rules[2:])):
    result = unittest.TextTestRunner().run(
        ClassifyPathTests("test_priority_linker_before_build"))
if len(result.failures) != 1 or result.errors:
    raise SystemExit("priority mutation was not rejected as expected")

reordered = ((rules[0][0], tuple(reversed(rules[0][1]))), *rules[1:])
with patch.object(classify, "_RULES", reordered):
    result = unittest.TextTestRunner().run(
        ClassifyPathTests("test_priority_linker_before_build"))
if not result.wasSuccessful():
    raise SystemExit("semantics-preserving pattern reorder was rejected")
PY
```

In a disposable Python process, replace the permitted pending transitions
with an empty set; both existing-pending transition tests must fail:

```sh
python3 -c 'import unittest; from scripts.upstream_port import constants; constants.ALLOWED_TRANSITIONS["pending"] = set(); unittest.main(module="tests.upstream_port.test_state", defaultTest="UpsertCommitStatusTests", verbosity=2)'
```

In a disposable Python process, weaken the evidence-required status set.
The loader and upsert missing-evidence controls must fail for skipped,
superseded, and conflict:

```sh
python3 -c 'import unittest; from scripts.upstream_port import constants; constants.STATUSES_REQUIRING_EVIDENCE = {"ported"}; unittest.main(module="tests.upstream_port.test_state", verbosity=2)'
```

### Interactions and save compatibility

This tool never builds, checks out, applies, merges, or executes upstream
source. It has no runtime, generated-data, configuration, ROM, RAM, or save
compatibility impact.

### Automation

- `python3 -m unittest discover -s tests/upstream_port -v`
  — `tests/upstream_port/test_cli_readonly.py`.
- `python3 -m unittest discover -s tests/upstream_port -p test_classify.py -v`
  — `tests/upstream_port/test_classify.py`.
- `python3 -m unittest tests.upstream_port.test_verify.VerifyGatesMirrorWorkflowTests.test_dry_run_never_executes_gate_commands`
  — observes API and both CLI paths with Git root discovery stubbed.
- `python3 -m unittest tests.upstream_port.test_verify.VerifyCliCwdTests.test_documented_source_root_module_dry_run_is_real`
  — checks both real module invocations and their skipped-gate output.
- `python3 -m unittest tests.upstream_port.test_state -v`
  — `tests/upstream_port/test_state.py`.
- `python3 -m scripts.upstream_port verify --dry-run`
  — `scripts/upstream_port/verify.py`.

### Cleanup and limitations

Remove only the named ignored report directory if it was created; state-test
fixtures clean themselves. Choosing whether an actual reviewed upstream commit
belongs in this project is the precise human decision; automation validates
the recorded decision contract but never infers acceptance.

## TC-CORE-009: Reproduce default release from a successful Build CI run

- **Feature / originating issue:** `build-ci-default-release-reproduction` /
  [#20](https://github.com/laqieer/fireemblem8-expansion/issues/20).
- **Supported configuration or artifact:** successful Build CI run URL and head
  SHA, plus a clean checkout at that exact SHA for a local modern AAPCS
  release reproduction.
- **Prerequisites and clean starting state:** record the successful Build CI
  run URL and head SHA; use a clean source checkout at that head with the
  modern toolchain installed.

### Actions

1. Run `gh run view <run-id> --json url,headSha,conclusion,workflowName`.
2. Confirm `workflowName` is `Build CI`, `conclusion` is `success`, and
   `headSha` equals `git rev-parse HEAD` in the clean local checkout.
3. Reproduce and verify the default release locally:

   ```sh
   make assets-clean
   make assets-generate
   make expansion-modern-rom MODERN_CONFIG=release MODERN_ABI=aapcs
   python3 scripts/modernize/verify_rom_header.py \
     build/expansion-modern/release/aapcs/fireemblem8.gba
   ```

### Expected result

The Build CI URL and head SHA identify the source that passed CI. The local
default AAPCS release rebuild passes the same header/checksum verification at
`build/expansion-modern/release/aapcs/fireemblem8.gba`.

### Negative control

A failed, stale, wrong-workflow, or wrong-SHA run is rejected before local
reproduction; a malformed local ROM fails header verification. This procedure
does not claim the default Build workflow publishes an artifact, and it is not
issue #49's maximal BPS artifact.

### Interactions and save compatibility

The locally reproduced default release introduces no new feature flags, save
migration, generated-data output, or archival-lane claim. Issue #49's
separate BPS artifact contract remains the only published artifact path.

### Automation

- `python3 -m unittest discover -s tests/workflows -p "test_*.py" -v`
  — `.github/workflows/build.yml`.
- `make assets-clean && make assets-generate && make expansion-modern-rom MODERN_CONFIG=release MODERN_ABI=aapcs && python3 scripts/modernize/verify_rom_header.py build/expansion-modern/release/aapcs/fireemblem8.gba`
  — `scripts/modernize/verify_rom_header.py`.

### Cleanup and limitations

Use `make clean_fast` to remove locally reproduced build artifacts. Build CI
does not publish a default modern ROM/map artifact; the run URL/head SHA and
local source build are the supported reproducibility boundary.

## TC-CORE-010: Typed authoring lowers through existing routes

- **Feature / originating issue:** `typed-authoring-conveniences` /
  [#45](https://github.com/laqieer/fireemblem8-expansion/issues/45) and
  [#46](https://github.com/laqieer/fireemblem8-expansion/issues/46).
- **Supported configuration or artifact:** disposable source worktree with
  Python 3 and the default Chapter 2 generated-data bundle.
- **Prerequisites and clean starting state:** copy the intended JSON source to
  a disposable worktree; never edit build-local generated C directly.

### Actions

1. Add or modify a typed class/unit/event-list helper record in the disposable
   source and run `make generated-data-ch2-check`.
2. Run the class, unit, event-list, and chapter-bundle semantic/round-trip
   suites.
3. Introduce one unknown helper/reference or invalid range/arity in the
   disposable source, retain the diagnostic, then reset the source.

### Expected result

Valid records lower through the existing event macros and cross-table
references. The chapter bundle remains coherent, and the default Chapter 2
source with no helper scripts retains its unchanged generated behavior.

### Negative control

Unknown families, operations, symbols, argument counts, types, and ranges
fail with source location and breadcrumb context; no helper creates another
event router or silently substitutes a default.

### Interactions and save compatibility

Typed helpers compose with the existing eventscripts/eventlists/unit/class
schemas. The authoring convenience changes no save representation, migration,
compatibility epoch, optional gameplay profile, or archival contract.

### Automation

- `make generated-data-ch2-check`
  — `scripts/generated_data/tests/test_chapterbundle_schema.py`.
- `python3 -m unittest scripts.generated_data.tests.test_classes_schema scripts.generated_data.tests.test_units_schema scripts.generated_data.tests.test_eventlists_schema -v`
  — `scripts/generated_data/tests/test_eventlists_schema.py`.
- `python3 -m unittest scripts.generated_data.tests.test_classes_roundtrip scripts.generated_data.tests.test_units_roundtrip scripts.generated_data.tests.test_eventlists_roundtrip -v`
  — `scripts/generated_data/tests/test_eventlists_roundtrip.py`.

### Cleanup and limitations

Reset the disposable worktree edits and use `make clean_fast` only for build
artifacts. This is a typed lowering convenience, not a new event language,
campaign, class pack, or unit ruleset.

## TC-CORE-UDF-001: Battle Forecast B-cancel does not trap or freeze modern release builds

- **Feature / originating issue:** `modern-framework-build` /
  [#561](https://github.com/laqieer/fireemblem8-expansion/issues/561).
- **Supported configuration or artifact:** modern AAPCS `release` (`-O2`) and
  `debug` (`-Og`) ROMs (`build/expansion-modern/<config>/aapcs/fireemblem8.gba`
  with matching `.elf`).
- **Prerequisites and clean starting state:** repository root with
  `arm-none-eabi` toolchain and headless `libmGBA` backend; clean boot with
  blank SRAM.

### Actions

1. Build the modern release (and debug) ROM and run
   `make expansion-modern-udf-check MODERN_CONFIG=release MODERN_ABI=aapcs`
   (and `MODERN_CONFIG=debug`).
2. Or play manually from a clean boot: start a New Game on Normal mode, skip
   to Prologue Turn 1, select Seth at `(4, 4)`, move to `(8, 5)` adjacent to
   the enemy Fighter at `(8, 6)`, choose `Attack`, select a weapon to open the
   Battle Forecast / target-selection screen, and press `B`.
3. Press `B` three more times to unwind Weapon Select, Unit Action Menu, and
   unit selection, then press `LEFT` on the map cursor.

### Expected result

Pressing `B` on the Battle Forecast executes `AttackMapSelect_Cancel()` ->
`gProcScr_Bmmenu_0` -> `BackToAttackMenu_RestartMenu()` ->
`UnitActionMenu_Attack(NULL, NULL)` without executing an undefined-instruction
trap. `gProcScr_Bmmenu_0` exits cleanly, Weapon Select Menu (`sProc_Menu` +
`gProcCmd_MenuItemPanel`) reopens, further `B` presses unwind to map control
with `gBmSt.lock == 0`, the map cursor moves from `(4, 4)` to `(3, 4)`, and
`gGameClock` advances continuously.

### Negative control

Before the fix, `arm-none-eabi-gcc -O2` proves `menuItem` is unconditionally
`NULL` inside `BackToAttackMenu_RestartMenu()` (`UnitActionMenu_Attack(NULL, NULL)`)
and compiles the entire function to `ldrb r3, [61]; udf #255` (`0xdeff`) with
no return epilogue. Pressing `B` on Battle Forecast in the pre-fix release ROM
traps and hangs inside `gProcScr_Bmmenu_0`, Weapon Select never reopens, and
map inputs become permanently unresponsive.

### Interactions and save compatibility

Core undefined-behavior fix with no feature flag or configuration change.
Preserves default save layout, `EXPANSION_SAVE_COMPAT_EPOCH`, generated data,
localization, and archival `agbcc` C89 compatibility.

### Automation

- `make expansion-modern-udf-check MODERN_CONFIG=release MODERN_ABI=aapcs`
  — `tools/gba-playtest/run_udf_checks.py`.
- `make expansion-modern-udf-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  — `tools/gba-playtest/run_udf_checks.py`.
- `python3 -m unittest discover -s tools/gba-playtest/tests -p test_udf_traps.py -v`
  — `tools/gba-playtest/tests/test_udf_traps.py`.

### Cleanup and limitations

Use `make clean_fast` only when build artifacts must be removed. The runtime
Prologue navigation script targets `FE8_PROJECT=default`; custom projects still
run the ELF `udf` structural audit via `--skip-runtime`.

## TC-CORE-UDF-002: Modern ELF contains zero compiler-emitted udf trap instructions

- **Feature / originating issue:** `modern-framework-build` /
  [#561](https://github.com/laqieer/fireemblem8-expansion/issues/561).
- **Supported configuration or artifact:** modern AAPCS `release` (`-O2`) and
  `debug` (`-Og`) linked ELFs (`build/expansion-modern/<config>/aapcs/fireemblem8.elf`)
  and compiled `-O2` object files of the seven remediated C translation units.
- **Prerequisites and clean starting state:** repository root with
  `arm-none-eabi-gcc`, `arm-none-eabi-objdump`, and Python 3.

### Actions

1. Run `python3 -m unittest discover -s tools/gba-playtest/tests -p test_udf_traps.py -v` (or
   `GBA_PLAYTEST_HOST_ONLY=1 python3 -m unittest discover -s tools/gba-playtest/tests -p test_udf_traps.py -v`
   in the host-only lane).
2. Run `make expansion-modern-udf-check MODERN_CONFIG=release MODERN_ABI=aapcs`
   and `make expansion-modern-udf-check MODERN_CONFIG=debug MODERN_ABI=aapcs`.

### Expected result

`arm-none-eabi-objdump -d` disassembly of the modern `release` and `debug` ELFs
reports zero `udf` trap instructions across all executable functions, and all
seven fixed C translation units (`src/bmarena.c`, `src/bmmenu.c`,
`src/bmunit.c`, `src/cp_0803E2F4.c`, `src/mu.c`, `src/playerphase.c`,
`src/sysutil.c`) compile cleanly at `-O2` with `-std=gnu89` C89 declaration
ordering and zero `udf` traps.

### Negative control

Pre-fix modern release ELFs emit 13 `udf #255` (`0xdeff`) traps across 12
functions (`ArenaGenerateOpposingClassId`, `BackToAttackMenu_RestartMenu`,
`CanClassWieldWeaponType`, `LoadUnit` ×2, `GetClassSMSId`,
`GetEscapePointStructThingMaybe`, `GetUnitMu`, `DisplayMoveRangeGraphics`,
`BgAffinScaling`, `BgAffinAnchoring`, `BgAffinScalingHighPrecision`,
`BgAffinAnchoringHighPrecision`). `test_udf_traps.py` compiles real unfixed
Thumb NULL-dereference and ARM `__builtin_trap()` fixtures with
`arm-none-eabi-gcc -O2` and proves `verify_elf_no_udf()` rejects both.

### Interactions and save compatibility

Applies to every modern AAPCS build configuration and project without altering
save formats, configuration fingerprints, or archival `agbcc` compatibility.

### Automation

- `GBA_PLAYTEST_HOST_ONLY=1 python3 -m unittest discover -s tools/gba-playtest/tests -p test_udf_traps.py -v`
  — `tools/gba-playtest/tests/test_udf_traps.py`.
- `make expansion-modern-udf-check MODERN_CONFIG=release MODERN_ABI=aapcs`
  — `tools/gba-playtest/run_udf_checks.py`.
- `make expansion-modern-udf-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  — `tools/gba-playtest/run_udf_checks.py`.

### Cleanup and limitations

Temporary host-test object files are written and cleaned inside
`build/test-tmp/`. The audit scans executable disassembly produced by
`arm-none-eabi-objdump -d` and does not match non-code data blobs or symbol
names.

## TC-CORE-CH5X-ISOLATION-001: Restrict vanilla Ch5x slot-5 isolation to vanilla Ch5x metadata

- **Feature / originating issue:** `project-input-selection` /
  [#562](https://github.com/laqieer/fireemblem8-expansion/issues/562).
- **Supported configuration or artifact:** modern host-native build (`-DMODERN=1`)
  and C89 archival negative control (without `-DMODERN`) compiling real
  `src/bmgold.c`, `src/bmcontainer.c`, `src/prep_sallycursor.c`, and
  `src/bmdifficulty.c`; modern AAPCS builds for both default FE8 and
  `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary`.
- **Prerequisites and clean starting state:** clean source checkout with Python
  3 and a host C compiler.

### Actions

1. Run:

   ```sh
   python3 -m unittest scripts.modernize.tests.test_ch5x_isolation_native -v
   ```

2. Run the Restoration of Grado M3 native campaign verification that exercises
   remapped slot-5 (`GRADO_CHAPTER_CH05`) convoy access through real linked
   `src/bmcontainer.c` and `providers/chapterdata.c`:

   ```sh
   python3 -m unittest scripts.localization.game_catalog.tests.test_grado_m3_mid_campaign.GradoM3MidCampaignTests.test_m3_native_c_suite_proves_all_six_contracts -v
   ```

### Expected result

In modern builds, `IsVanillaCh5xIsolatedChapter(CHAPTER_L_5X)` returns `FALSE`
for non-vanilla chapters occupying slot 5 (such as `"GRADO_CH05"` with
`hasPrepScreen=TRUE`, custom slot-5 chapters with non-`"I05"` internal names,
or slot-5 chapters with `hasPrepScreen=TRUE`), so `GetPartyGoldAmount()`
returns `gPlaySt.partyGoldAmount`, `HasConvoyAccess()` returns `TRUE`,
`GetPlayerLeaderPid()` uses normal mode/unit leader resolution, and
`CanUnitSeize()` does not force `CHARACTER_EPHRAIM`.

### Negative control

For vanilla FE8 `CHAPTER_L_5X` (`internalName="I05"`, `hasPrepScreen=FALSE`),
zeroed/NULL stub chapter entries, and archival non-`MODERN` C89 builds,
`IsVanillaCh5xIsolatedChapter(CHAPTER_L_5X)` returns `TRUE`, preserving exact
vanilla behavior: `GetPartyGoldAmount() == 0`, `HasConvoyAccess() == FALSE`,
`GetPlayerLeaderPid() == CHARACTER_EPHRAIM`, and `CanUnitSeize()` targeting
`CHARACTER_EPHRAIM`. Non-5x chapters keep unchanged Prologue/Ch1/Frelia convoy
exclusions and normal gold/leader behavior.

### Interactions and save compatibility

Uses the existing `GetROMChapterStruct()` chapter-metadata seam in
`include/chapterdata.h` without project-name hardcoding or new compile flags.
Save layout, compatibility epoch, and archival builds are unchanged.

### Automation

- `python3 -m unittest scripts.modernize.tests.test_ch5x_isolation_native -v`
  — `scripts/modernize/tests/ch5x_isolation_host_test.c`.
- `python3 -m unittest scripts.localization.game_catalog.tests.test_grado_m3_mid_campaign.GradoM3MidCampaignTests.test_m3_native_c_suite_proves_all_six_contracts -v`
  — `examples/restoration-of-grado/m3/test_m3_mid_campaign.c`.

### Cleanup and limitations

The unittest cleans its transient build directory automatically. No ROM or
external asset is needed for the host checks; full ROM integration is covered
by modern default and Restoration of Grado builds.

## TC-CORE-CONVOY-CHAPTER-001: Restrict vanilla convoyless slot checks to vanilla chapter metadata and route full-hand map drops to Supply

- **Feature / originating issue:** `project-input-selection` /
  [#659](https://github.com/laqieer/fireemblem8-expansion/issues/659).
- **Supported configuration or artifact:** modern host-native build (`-DMODERN=1`)
  and C89 archival negative control (without `-DMODERN`) compiling real
  `src/bmcontainer.c`, `src/convoymenu.c`, `src/bmgold.c`,
  `src/prep_sallycursor.c`, and `src/bmdifficulty.c`; Restoration of Grado M3
  native campaign suite.
- **Prerequisites and clean starting state:** clean source checkout with Python
  3 and a host C compiler.

### Actions

1. Run:

   ```sh
   python3 -m unittest scripts.modernize.tests.test_ch5x_isolation_native -v
   ```

2. Run the Restoration of Grado M3 native campaign verification that exercises
   `CH-00` (`CHAPTER_L_PROLOGUE`), `CH-01` (`CHAPTER_L_1`), `CH-05`
   (`GRADO_CHAPTER_CH05`), and unmapped `CHAPTER_CASTLE_FRELIA` through real
   linked `examples/restoration-of-grado/providers/bmcontainer.c`,
   `providers/bmmenu.c`, and `providers/chapterdata.c`:

   ```sh
   python3 -m unittest scripts.localization.game_catalog.tests.test_grado_m3_mid_campaign.GradoM3MidCampaignTests.test_m3_native_c_suite_proves_all_six_contracts -v
   ```

### Expected result

In modern builds, `IsVanillaConvoylessChapter()` returns `FALSE` for custom
non-vanilla chapters occupying slots `0` (`GRADO_CH00`), `1` (`GRADO_CH01`),
`5` (`GRADO_CH05`), or `0x38` on both map and world-map paths, so
`HasConvoyAccess()` returns `TRUE`, `SupplyUsability()` enables Supply for
Amelia on `CH-00`/`CH-01`, and `HandleNewItemGetFromDrop()` +
`ConvoyMenuProc_StarMenu()` open `&gSendToConvoyMenuDef` (`0x867`) and deliver
either the newly obtained item (`MenuCommand_SendItemToConvoy`) or a swapped
held item (`SendToConvoyMenu_NormalEffect`) into `gConvoyItemArray` with
`NewPopup2_SendItem()`.

### Negative control

Vanilla FE8 chapters (`"L00"`, `"L01"`, `"I05"`, `"C00"` with
`hasPrepScreen=FALSE`), zeroed/NULL chapter pointers, archival non-`MODERN`
builds, and full 100-item convoys (`GetConvoyItemCount() == CONVOY_ITEM_COUNT`)
continue returning `HasConvoyAccess() == FALSE` or falling back to discard
(`0x866` / `&gConvoyMenuDef` / `NewPopup2_DropItem()`).

### Interactions and save compatibility

Extends the existing `GetROMChapterStruct()` metadata seam in
`include/chapterdata.h` without project-name hardcoding or new compile flags.
Save layout, compatibility epoch, and archival builds are unchanged.

### Automation

- `python3 -m unittest scripts.modernize.tests.test_ch5x_isolation_native -v`
  — `scripts/modernize/tests/ch5x_isolation_host_test.c`.
- `python3 -m unittest scripts.localization.game_catalog.tests.test_grado_m3_mid_campaign.GradoM3MidCampaignTests.test_m3_native_c_suite_proves_all_six_contracts -v`
  — `examples/restoration-of-grado/m3/test_m3_mid_campaign.c`.

### Cleanup and limitations

The unittest cleans its transient build directory automatically. Host checks
prove real `src/bmcontainer.c` and `src/convoymenu.c` state transitions; live
ROM verification confirms full-hand item pickup on Restoration of Grado CH-01.


## TC-MODERN-VILLAGE-CLOSE-001: Verify visited villages close via MapChange under modern GCC -O2

- **Feature / originating issue:** `modern-framework-build` /
  [issue #685](https://github.com/laqieer/fireemblem8-expansion/issues/685)
  (reported in Discussion #559 comment `#20865772`).
- **Supported configuration or artifact:** All modern `arm-none-eabi-gcc -O2`
  builds (`FE8_PROJECT=default` and `FE8_PROJECT=restoration-of-grado`,
  `MODERN_CONFIG=release` and `debug`, standard & EZ-FLASH OMEGA); archival
  `agbcc` lane (`#ifndef MODERN`) preserved unchanged.
- **Prerequisites and clean starting state:** clean repository checkout with
  Python 3, host C compiler (`gcc`/`cc`), and modern `arm-none-eabi-gcc`.

### Actions

1. Run
   `python3 -B -m unittest tools.gba-playtest.tests.test_village_visit_closure -v`.
2. Run `python3 scripts/check_docs.py --check --check-examples`.
3. Optionally verify village gate closure on `CH-06` (`(5, 2)` and `(13, 10)`)
   on a freshly built modern ROM.

### Expected result

Compiled with `-O2 -DMODERN=1`, `src/eventinfo.c:EvCheck06_VILL()` explicitly
returns `1` (setting `info->givenMoney = 3`) on coordinate match and `0` on
mismatch with zero ARM `-Wreturn-type` warnings. `SearchAvailableEvent()` stops
at the matching `VILL(...)` entry without falling through into the trailing
`LOCA(..., y - 1, TILE_COMMAND_20)` whose `EvCheck05_LOCA()` resets
`givenMoney = 0`, so `StartAvailableTileEvent()` invokes both
`StartEventFromInfo()` and `CallTileChangeEvent(GetMapChangeIdAt(x, y))` for
every visited village (`CH-05`, `CH-06`, `CH-08`, `CH-09`, `CH-13`, `CH-14`,
`CH-17`, `CH-18`, and vanilla FE8 chapters). Pillage (`TILE_COMMAND_20` at
`(x, y - 1)`) triggers the ruins `MapChange`, while `House(...)` (`LOCA`)
continues leaving `givenMoney == 0` and does not trigger `CallTileChangeEvent`.

### Negative control

Reverting `EvCheck06_VILL` to the pre-fix missing-return body causes the `-O2`
host regression test to fail closed (`EvCheck06_VILL(&info) == 1` fails), and
re-visiting an already-flagged village triggers `0` events and `0` tile changes.
Archival `#ifndef MODERN` code remains byte-identical.

### Interactions and save compatibility

Fixes undefined behavior in `src/eventinfo.c:EvCheck06_VILL` under `#ifdef MODERN`.
Dependencies: `none`. Conflicts: `none`. Zero RAM, save-format/epoch, config-
identity, or archival-lane impact.

### Automation

- `python3 -B -m unittest tools.gba-playtest.tests.test_village_visit_closure -v`
  — `tools/gba-playtest/tests/c/village_visit_closure_host_test.c`.

### Cleanup and limitations

Temporary compile directories are deleted automatically on test exit. Automated
CI checks deterministically verify `EvCheck06_VILL`, `SearchAvailableEvent`,
`StartAvailableTileEvent`, and ARM `-Wreturn-type` cleanliness in host C and
`arm-none-eabi-gcc`; optional live target-ROM inspection on `CH-06` is a
separate post-build / manual check.

---

## TC-CLASS-TRANSPORTER-001: Port FE7/FE6 Transporter Tent and Wagon classes with full assets and Grado convoy/grain wagon NPCs

- **Feature / originating issue:** `transporter-tent-wagon-classes` /
  [issue #716](https://github.com/laqieer/fireemblem8-expansion/issues/716).
- **Supported configuration or artifact:** All modern `arm-none-eabi-gcc`
  profiles (`FE8_PROJECT=default` and `FE8_PROJECT=restoration-of-grado`,
  `MODERN_CONFIG=release` and `debug`, all localization profiles, standard &
  EZ-FLASH OMEGA) and archival `make legacy`.
- **Prerequisites and clean starting state:** clean repository checkout with
  Python 3, host C compiler (`cc`/`gcc`), `arm-none-eabi` toolchain, and
  optional headless `libmGBA` for live animated battle verification.

### Actions

1. Run `python3 -m unittest scripts/assets/tests/test_transporter_classes.py -v`.
2. Run `make generated-data-check` and `python3 -m unittest scripts/generated_data/tests/test_classes_roundtrip.py scripts/assets/tests/test_manifest.py scripts/modernize/tests/test_issue34_35_resolvers.py -v`.
3. Run `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_escort_and_subsidy scripts.localization.game_catalog.tests.test_grado_narrative_bindings -v` and `python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate`.
4. Run `make expansion-modern-banim-package-runtime-check` (which executes `tools/gba-playtest/run_transporter_runtime_checks.py` in headless `libmGBA` for `CLASS_TENT` `0xC9`, `CLASS_TRANSPORTER_WAGON` `0xCA`, and the map-combat negative control).

### Expected result

- `CLASS_TENT` (`0x79`, alias `CLASS_TRANSPORTER_TENT`) and
  `CLASS_TRANSPORTER_WAGON` (`0x77`, alias `CLASS_UNK77`) both reside within
  the 7-bit `GameSavePackedUnit.jid` cap (`0x01..0x7F`), preserving save/load
  round-trips without save-format migration.
- Both classes bind localized FE8U text IDs `0x0308` (`Supply` / `輸送隊` /
  `运输队` / EU equivalents) and `0x06D5`, leaving the 3,414-message base
  catalog and Huffman tree untouched.
- Standing/moving map sprites (`SMSId=104/107`, `unit_icon_move_table[120/118]`),
  80x72 4bpp class cards (`portrait_Tent_card` ID `173`, `portrait_Wagon_card`
  ID `174`), promotion link (`gPromoJidLut[CLASS_TENT] = {CLASS_TRANSPORTER_WAGON}`),
  and FE7 `yuso_no1` battle animations (`AnimConf_101` -> `0xC9`, `AnimConf_102`
  -> `0xCA`, 4-faction palettes, C01 blocking) all validate and execute cleanly.
- Restoration of Grado CH-08 `GRADO_CHAR_CH08_CONVOY_WAGON` (`0x97`) and
  CH-11 `GRADO_CHAR_CH11_GRAIN_WAGON` (`0x9C`, `UNIT_CON = 10` via personal
  `base.con = -15`) spawn as `CLASS_TRANSPORTER_WAGON` while preserving CH-11
  high-Aid rescueability and autonomous escort AI; CH-09 Doctors (`0x98`)
  remain `CLASS_CIVILIAN_M1`/`F1`.

### Negative control

- Storing `0x80` in `GameSavePackedUnit.jid` truncates to `0x00` (proving why
  `CLASS_TRANSPORTER_WAGON` uses slot `0x77` within `0x01..0x7F`).
- Passing a non-unarmed weapon type (`ITYPE_SWORD`) to `AnimConf_101` /
  `AnimConf_102` returns `-1`; stock `CLASS_TRANSPORTER_WAGON` (`baseCon=25`)
  is unrescuable while low-Aid allies (`Aid < 10`) cannot rescue CH-11's
  `GRADO_CHAR_CH11_GRAIN_WAGON`.

### Interactions and save compatibility

Dependencies: `none`. Conflicts: `none`. Zero save-format/epoch changes
(`0x77` and `0x79` fit existing 7-bit `GameSavePackedUnit.jid`). Keeps all
127 contiguous `gClassData[]` records and all 3,414 FE8U base messages intact.

### Automation

- `python3 -m unittest scripts/assets/tests/test_transporter_classes.py -v` —
  `scripts/assets/tests/test_transporter_classes.py`.
- `make generated-data-check` — `src/data/classes.json`, `src/data_classes.c`.
- `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_escort_and_subsidy -v` —
  `scripts/localization/game_catalog/tests/test_grado_escort_and_subsidy.py`.
- `make expansion-modern-banim-package-runtime-check` (also invoked from debug
  `expansion-modern-linker-check` in Build CI) —
  `tools/gba-playtest/run_transporter_runtime_checks.py`.

### Cleanup and limitations

Temporary compile and scratch directories are removed automatically on test
exit. CI-automated host C production-function tests (`GetBattleAnimationId`,
`GetUnitAid`, `CanUnitRescue`, `GetMuImg`, `GetMuAnimForJid`, and `AP_*`
four-direction movement frame stepping with `Unk77` negative control, plus
`unit_icon_wait_table`, `banim_data`, `portrait_data`, and Grado
`gPromoJidLut`), decoded PNG/palette asset checks, ARM per-mode bytecode
verification, Grado escort/narrative suites, and the debug-CI headless `libmGBA`
target-ROM gate (`expansion-modern-linker-check` ->
`expansion-modern-banim-package-runtime-check` ->
`run_transporter_runtime_checks.py`) verify full-screen animation entry
(`gAnims[0] != 0`, `gEkrGaugeHp[0] == 15`), in-battle HP depletion
(`gEkrGaugeHp[0] == 0`), clean exit (`gEkrBattleEndFlag == 1`), and a map-combat
negative control; dodge-miss animation frames remain verified structurally by
the ARM per-mode bytecode check.



