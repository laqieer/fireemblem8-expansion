# Debug-tools tester cases

## TC-DEBUGTOOLS-PROTOTYPE-001: Bounded chapter and skirmish selector

- **Feature / originating issue:** `debugtools-chapter-skirmish-selector` /
  [issue #123](https://github.com/laqieer/fireemblem8-expansion/issues/123),
  decomposed from
  [Discussion #122](https://github.com/laqieer/fireemblem8-expansion/discussions/122).
- **Supported configuration or artifact:** source-built modern AAPCS debug
  ROM (`MODERN_CONFIG=debug MODERN_ABI=aapcs`) for positive routes; the
  matching modern AAPCS release ROM is the disabled negative control. No
  downloadable artifact is required.
- **Prerequisites and clean starting state:** build from a clean checkout with
  the modern toolchain and libmGBA available. For the deterministic procedure,
  use the generated `debugtools-current.sav` fixture or erase emulator SRAM
  before starting, and make a separate copy of any personal save before manual
  testing.

### Actions

1. Run
   `make expansion-modern-debugtools-selector-check MODERN_CONFIG=debug MODERN_ABI=aapcs`.
2. Start the debug ROM at the title screen. Press Select+R, move down three
   rows to **Chapter/Skirmish**, and press A.
3. Confirm the selector opens on **Chapter 4 (Common route)**. Press Left/Right
   and observe only bounded metadata-backed chapter/skirmish targets, then
   return to Chapter 4 and press A.
4. Observe the selector and hub close before the existing GameControl enters
   Chapter 4. Advance the real beginning event until the prep screen is
   interactive.
5. Return to the deterministic Chapter 2 live-map fixture through **Fast
   Boot: Chapter 2**. At stable Player Phase press Select+R, move down three
   rows, press A, press Right once to the adjacent Chapter 4 skirmish, and
   press A.
6. Observe one deferred BMap-to-GameControl handoff, reach skirmish prep, press
   Start, and wait for the blue Player Phase. Press Select+R once more; the hub
   must reopen from the skirmish map, proving the destination remains
   interactive. Press B to close it.
7. Repeat the title procedure but press B in the selector, repeat the entry
   hotkey while a hub/submenu is active, and then run the release command from
   the Automation section.

### Expected result

The hub retains nine built-in rows and contributor capacity. ID 4 opens one
bounded selector; Left/Right wraps through 45 targets for the stock metadata.
The default Chapter 4 identity is `0x1104`; its adjacent supported skirmish is
`0x2104`. A selection queues one typed request, all debug MenuProcs and their
Text allocations end, and only then does the title owner or yielded live-map
handoff route the existing GameControl through `GameControl_PostIntro`.

The chapter reaches live prep. The skirmish reaches live prep and then a blue
Player Phase from which the map hotkey opens a third hub session. Host
instrumentation observes exactly one request, consume, map handoff, and
GameControl route; ROM probes show the stable target ID, pending transition,
bootstrap arm, and destination state. The 32 KiB SRAM hash remains
`fnv1a64-sram:1fb2612031f74d22` at every pre-launch, prep, Player Phase, and
post-hub checkpoint.

### Negative control

B or forced submenu teardown before selection returns to the hub and queues
nothing. Malformed and unavailable target IDs reject explicitly; a second arm
while one request is pending reports busy; a second consume or handoff schedule
is a no-op. Repeated hotkeys cannot create a second hub. The release object has
no selector/action/request/handoff bodies, private selector state, or
debug-only generated count, and the exact chapter-selector input leaves the
unchanged release debugtools probe zero.

### Interactions and save compatibility

This depends on the issue #11 registry, deferred menu ownership,
title/map/prep hotkeys, GameControl PostIntro handoff, bootstrap write
suppression, generated chapter metadata, typed world-map node/spawn metadata,
and chapter event groups. It has no dependent feature. It does not depend on
starter gameplay features, custom spells, localization selection, or autoplay.

It conflicts with raw prototype/debug patches, direct edits to engine-owned
menu tables, save-writing launchers, a parallel chapter catalog or action
registry, and restart/BMap teardown from a menu callback. It changes no save
field, layout, epoch, migration, completion state, tactician data, or ordinary
slot. All launch state is transient EWRAM.

### Automation

- `TMPDIR="$PWD/build/test-tmp" python3 -m unittest
  tools.gba-playtest.tests.test_debugtools_registry.DebugToolsChapterSelectorHostTests
  -v` executes authoritative enumeration, stable IDs, invalid/unavailable,
  duplicate, cancel/forced teardown, exact-once consume, deferred map handoff,
  source-boundary, generated-count, scenario-schema, no-save, and release
  omission checks.
- `make expansion-modern-debugtools-selector-check MODERN_CONFIG=debug
  MODERN_ABI=aapcs` verifies
  `debugtools-selector-chapter-modern-debug.json` and
  `debugtools-selector-skirmish-modern-debug.json` with exact-ELF symbolic
  probes and libmGBA.
- `make expansion-modern-debugtools-selector-check MODERN_CONFIG=release
  MODERN_ABI=aapcs` verifies the exact-input release negative.
- `python3 -m unittest scripts.localization.tests.test_debugtools_localization
  -v` and `python3 scripts/check_docs.py --check` cover localized geometry and
  the canonical catalog/procedure.

No manual-only visual, audio, or UX criterion is material.

### Cleanup and limitations

Close the hub, stop the emulator, and discard the deterministic SRAM fixture;
do not copy it over a personal save. The selector exposes only valid
world-map-node-backed chapter targets and encounter variant 0 at typed spawn
nodes with complete encounter data. It does not expose placeholder rows,
arbitrary project maps or memory, encounter variants 1/2, prior World Map
cinematics/progression, save initialization, completion mutation, or the
dormant prototype menu.
## TC-DEBUGTOOLS-PROTOTYPE-003: Cursor-selected bounded unit inspector/editor

- **Feature / originating issue:** `cursor-unit-debug-editor` /
  [issue #125](https://github.com/laqieer/fireemblem8-expansion/issues/125).
- **Supported configuration or artifact:** modern AAPCS debug source build
  (`MODERN_CONFIG=debug`, `MODERN_ABI=aapcs`) with the default
  `FE8_EXPANSION_DEBUGTOOLS_ENABLED=1`; the modern release build is the
  compiled-out negative.
- **Prerequisites and clean starting state:** start from a clean Chapter 2
  PlayerPhase map produced by the debugtools Fast Boot launcher with blank
  SRAM. Do not begin during an event, battle, prep screen, or with a selected
  moving unit. Reset the fixture before repeating.

### Actions

1. At the title screen, press `SELECT+R`, choose **Fast Boot: Chapter 2**, and
   wait for the stable live map. The scenario cursor begins at `(6,3)` over
   canonical slot 1 (character 6, class `0x48`) with `17/17` HP.
2. Press `SELECT+R`, move down four hub rows, and choose **Unit Inspect**.
   Read the disabled Unit/Class and State rows plus the HP/status/AI summary;
   press no edit confirmation yet.
3. Choose **Edit HP**, press Left once so Current HP previews `16`, then press
   A once to confirm. Return to the map hub.
4. Reopen **Unit Inspect** on the same tile and choose
   **Confirm Heal to Full**. Return to the hub, then close it with B.
5. Move Right to the empty `(7,3)` tile, reopen the hub, and choose
   **Unit Inspect** again. Close the still-live hub with B, then move Left.
6. Reset the fixture. For focused field coverage, run the host commands below:
   they preview/confirm every visible stat, both documented AI enum families,
   and every supported temporary status, then exercise all negative controls.

### Expected result

- Step 2 records slot/character/class/state/HP/status/AI without changing the
  unit, transaction counters, map, or SRAM.
- Step 3 leaves HP at `17` while previewing, then changes only current HP
  `17 -> 16` after A. Telemetry records Current HP, old `17`, new `16`,
  `APPLIED`, and exactly one map refresh.
- Step 4 changes only current HP `16 -> 17`; the legacy heal counter and new
  transaction/refresh counters advance once.
- Step 5 opens no unit submenu. It records `REJECTED_EMPTY`, preserves HP
  `17`, preserves two successful unit transactions, writes no save data, and
  leaves map input responsive.
- The normalized SRAM hash immediately before the issue #125 tail equals the
  final hash. It excludes only the build-variable `ExpansionSaveMeta` config
  fingerprint, build commit, and dependent checksum; every save-state byte
  and compatibility field remains covered.

### Negative control

The identical frame script on a modern release ROM leaves
`gDebugToolsProbe` all zero, physically omits the issue #125 editor
code/menu/state/probe symbols, and preserves its whole-SRAM hash. Host
negatives reject empty, invalid, dead, purple/link-arena,
noncanonical class, stale/moved/replaced and value-drift targets; active
standard/battle events and battle daemon ownership; out-of-range values;
cancel/no-change; `UNIT_STATUS_RECOVER`, `UNIT_STATUS_12`, and
`UNIT_STATUS_13`; and forced menu teardown. None advances the mutation or
refresh counter.

### Interactions and save compatibility

This depends only on issue #11's fixed registry/action/deferred-submenu seam,
live-map cursor/unit helpers, authoritative unit/stat/status/AI helpers, and
the expansion localization catalog. It has no dependency on gameplay flags,
generated-data ownership, #85/#87 faction control, or locale selection. It
conflicts with active event/battle ownership, external raw unit editors,
prototype debug patches, and duplicate mutation routers.

The capability changes active in-memory unit state only after confirmation.
It calls no save writer, performs no implicit save, and changes no save field,
layout, compatibility epoch, schema, or migration. Debug menus/probes use
fixed storage, share one value-menu array, stay below `MENU_ITEM_MAX`, and
allocate no heap memory. The reviewed debug delta is +8,256 linked ROM bytes
and +672 EWRAM bytes with 1,032 EWRAM bytes free; IWRAM and the modern release
budget are unchanged. Editor behavior/data are omitted from release. The
archival lane gains no runtime behavior.

### Automation

```bash
TMPDIR="$PWD/.test-tmp" python3 -m unittest \
  tools.gba-playtest.tests.test_debugtools_registry.DebugToolsExtendedToolsHostTests \
  tools.gba-playtest.tests.test_tools_scenario -v

make expansion-modern-debugtools-tools-check \
  MODERN_CONFIG=debug MODERN_ABI=aapcs

make expansion-modern-debugtools-tools-check \
  MODERN_CONFIG=release MODERN_ABI=aapcs

python3 -m unittest scripts.localization.tests.test_debugtools_localization -v
python3 scripts/check_docs.py --check
```

The first command executes the real editor callbacks and separately links and
executes the production `bmunit.c`/`eventscr3.c` helpers. The paired libmGBA
gate proves the live positive/negative semantics, metadata-normalized SRAM
equality, and map interactivity. All deterministic criteria are automated; there is no
manual-only visual or UX judgment.

### Cleanup and limitations

Close the hub with B and reset or discard the live debug fixture; the tool
does not save it. Remove only ignored build output with `make clean_fast`.
Class, items/inventory, level/EXP, ranks, supports, faction, rescue, movement,
AI config/AI3/AI4, Recovery/Condition guesses, raw structures, and arbitrary
addresses are deliberately unsupported.

## TC-DEBUGTOOLS-PROTOTYPE-004: Preview bounded music and restore its owner

- **Feature / originating issue:** `debugtools-music-preview` /
  [issue #126](https://github.com/laqieer/fireemblem8-expansion/issues/126),
  following [Discussion #122](https://github.com/laqieer/fireemblem8-expansion/discussions/122).
- **Supported configuration or artifact:** modern AAPCS debug source build for
  the positive title/live-map procedure; matching modern AAPCS release build
  for omission. The procedure does not require a distributed artifact.
- **Prerequisites and clean starting state:** use an unchanged authoritative
  `gSoundRoomTable`, a clean deterministic SRAM fixture, and the default
  debugtools hotkeys. Record the current BGM song/playing state and the SRAM
  hash before opening the action. Reset the emulator between title and
  live-map runs.

### Actions

1. In a modern debug build at the title screen, press `SELECT+R`, then `R`
   once to reach hub page two. Select **Music Preview**.
2. Press `A` on the first song. Press `LEFT` once to wrap to the last valid
   authoritative entry and press `A` again; press `RIGHT`, then `A`, without
   leaving the submenu to exercise rapid replacement.
3. Press `B` to return to the hub, then `B` to close the debug session.
   Confirm ordinary title input remains responsive.
4. Reset, use the Chapter 2 debug fixture to reach an interactive player
   phase, and open the hub with `SELECT+R`. Repeat steps 1-3, then move the map
   cursor once after the hub closes.
5. Run the same input fixtures against a modern release build.

### Expected result

Every displayed row comes from a valid in-range `gSoundRoomTable` entry and
uses its localized game-message name. The first and last valid rows preview;
rapid selection keeps one owner and increments
`gDebugToolsMusicProbe.previewCount` once per accepted `A`. While open,
`gDebugToolsMusicProbe.ownerActive` is `1`. Back restores the exact prior
typed context, song/override state, playing or silent state, and channel mode;
it increments `gDebugToolsMusicProbe.restoreCount` once and clears owner state.
The title/map remains interactive, and the pre/post SRAM hashes are identical.
The title fixture hashes the complete deterministic image; the blank-SRAM map
fixture normalizes only established build-commit/checksum diagnostic bytes.

Locked or secret sound-room rows are intentionally previewable when their
catalog entry is otherwise valid. Preview never reads or changes unlock bits,
so this policy cannot reveal itself through an ordinary sound-room save.

### Negative control

Host fixtures reject `SONG_NONE`, the excluded `bgmId = -1` sentinel, song ID
`256`, zero/`MSG_COUNT` name IDs, a nested owner, and invalid catalog rows
without starting audio. Cancel before the first preview releases the owner
without restarting BGM. A no-prior-BGM fixture returns to exact silence.
Explicit forced cleanup and the chapter/title teardown hooks restore once and
are idempotent. In release, the action, submenu, and preview-owner symbols are
absent and every new probe field remains zero under identical input.

### Interactions and save compatibility

The action depends on the existing debugtools submenu lifecycle, the
authoritative sound-room catalog, and issue #37's typed BGM seam. It conflicts
with dormant BGM handlers, raw numeric song input, a second gameplay
router/preview owner, and external patches that bypass the typed seam. It does
not change BGM policy, sound-room unlock state, save layout, compatibility
epoch, generated content, or configuration identity. Built-in ID 10 is
reserved; contributor IDs are 11-65535, with all nine contributor slots
retained.

### Automation

- `python3 -m unittest tools.gba-playtest.tests.test_debugtools_music -v`
  executes the real action, typed owner, and transient sound helper on the
  host. It covers first/boundary entries, invalid/sentinel/unsafe-name rows,
  rapid replacement, nested ownership, exact playing and silent restoration,
  cancel-before-preview, forced teardown, no unlock calls, telemetry, and
  disabled symbol omission.
- `python3 -m unittest tools.gba-playtest.tests.test_debugtools_registry.DebugToolsRegistryHostTests.test_builtin_identity_and_text_allocator_lifecycle -v`
  executes the real shared registry transition/session code and proves forced
  cleanup releases the guard, cancels reopen behavior, and is idempotent.
- `make expansion-modern-debugtools-music-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  runs the title and live-map libmGBA semantic fixtures and compares owner,
  selected-song, restore, BGM state, SRAM, and interactivity evidence.
- `make expansion-modern-debugtools-music-check MODERN_CONFIG=release MODERN_ABI=aapcs`
  runs the identical release inputs and requires all-zero omission probes.

No manual-only criterion remains. Listening may supplement the result, but
recognizing or preferring a song is not evidence for bounds, ownership,
restoration, or save neutrality.

### Cleanup and limitations

Reset the emulator between title and map fixtures. Host artifacts stay under
`build/test-artifacts/` and are removed by the tests. The action enumerates
only songs with authoritative sound-room names; unnamed custom song-table
slots are unsupported until a project adds a valid sound-room catalog row.
The archival lane has no action or runtime behavior.

## TC-DEBUGTOOLS-DIAGNOSTICS-001: Typed State and Engine diagnostics

- **Feature / originating issue:** `debugtools-visual-status-diagnostics` /
  [issue #127](https://github.com/laqieer/fireemblem8-expansion/issues/127).
- **Supported configuration or artifact:** modern AAPCS debug source build
  with the existing debugtools gate; the identical release profile is the
  disabled control.
- **Prerequisites and clean starting state:** start from a clean title boot
  with the deterministic debugtools SRAM fixture and reset it between title,
  Chapter 2 map, and Chapter 4 prep legs.

### Actions

1. At title idle, press SELECT+R. Press R past the action pages to State and
   Engine, Refresh once, then Back.
2. On the Chapter 2 map and Chapter 4 prep routes, enter State on a valid
   cursor unit and on an empty in-bounds tile.
3. Force-end one map diagnostics session and move the cursor after teardown.
4. Compare the final whole-SRAM hash with the initial hash.

### Expected result

Title exposes only common scalars. Map and prep expose validated context,
cursor, unit, weather/fog, and RNG data; an empty tile keeps cursor validity
while clearing unit fields. Refresh captures once. Explicit teardown restores
the owned display/font/lock state with a zero mismatch mask, leaves the map
interactive, and preserves SRAM.

### Negative control

NULL output, stale/empty/out-of-range units, active event/fade, battle
ownership, repeated input, and forced teardown fail closed. The release build
exposes only the disabled provider stub and keeps all diagnostics probes zero.

### Automation

```sh
python3 -m unittest tools.gba-playtest.tests.test_debugtools_diagnostics -v
make expansion-modern-debugtools-diagnostics-check MODERN_CONFIG=debug MODERN_ABI=aapcs
make expansion-modern-debugtools-diagnostics-check MODERN_CONFIG=release MODERN_ABI=aapcs
```

The host driver reuses poisoned Proc payloads, checks scratch clearing and
preserves a preexisting foreign lock during map and prep teardown. It also
ends the distinct title, map and prep context parents to verify restoration,
and verifies child teardown with and without an owner callback. These host
checks do not replace the target-ROM checks.

No framebuffer, screenshot, pointer, or subjective visual criterion is an
acceptance oracle. Close or force-end the session and reset the disposable
fixture after testing.

## TC-DEBUGTOOLS-DEFAULT-DEDUP-001: Deduplicated default debug-hotkey compile

- **Feature / originating issue:** `debug-tools` /
  [issue #456](https://github.com/laqieer/fireemblem8-expansion/issues/456)
  (part of [issue #400](https://github.com/laqieer/fireemblem8-expansion/issues/400)
  and [issue #391](https://github.com/laqieer/fireemblem8-expansion/issues/391),
  preserving [issue #11](https://github.com/laqieer/fireemblem8-expansion/issues/11)'s
  title, map, and prep hotkey contracts).
- **Supported configuration or artifact:** Build host-only Python 3 suite with
  a host C compiler supporting GNU C11 (`-std=gnu11`, matching `modern.mk`).
  No ROM, emulator, or downloadable artifact is required.
- **Prerequisites and clean starting state:** clean source checkout with
  Python 3 and a host C compiler (`gcc`/`cc`). Do not leave modified copies of
  `include/expansion_debugtools.h` in the checkout.

### Actions

1. Run both hotkey-collision host test classes in the Build host-only
   configuration:

   ```sh
   GBA_PLAYTEST_HOST_ONLY=1 PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests \
     python3 -m unittest -v \
     test_debugtools_registry.DebugToolsHotkeyCollisionHostTests \
     test_debugtools_registry.DebugToolsMapPrepHotkeyCollisionHostTests
   ```

2. Verify that complete Build host-test discovery
   (`GBA_PLAYTEST_HOST_ONLY=1 python3 -m unittest discover -s tools/gba-playtest/tests -v`)
   still selects `DebugToolsHotkeyCollisionHostTests.test_default_mask_compiles`
   and every retained map/prep invalid-mask and custom-mask case, and no longer
   defines `test_default_map_and_prep_masks_compile`.
3. In a disposable temporary checkout/worktree of the repository (leaving the
   main checkout's tracked `include/expansion_debugtools.h` untouched, since
   `_compile_snippet` reads `INCLUDE_DIRS` under `REPO_ROOT/include`):
   - Independently change each of the three default definitions in the
     disposable checkout's `include/expansion_debugtools.h`
     (`FE8_EXPANSION_DEBUGTOOLS_HOTKEY_MASK`,
     `FE8_EXPANSION_DEBUGTOOLS_MAP_HOTKEY_MASK`,
     `FE8_EXPANSION_DEBUGTOOLS_PREP_HOTKEY_MASK`) to `(0)` and run
     `DebugToolsHotkeyCollisionHostTests.test_default_mask_compiles` from that
     disposable checkout.
   - Restore the disposable checkout's `include/expansion_debugtools.h`, add a
     harmless C comment to it, and run
     `DebugToolsHotkeyCollisionHostTests.test_default_mask_compiles` from that
     disposable checkout.

### Expected result

- Step 1 runs 20 host tests (5 in `DebugToolsHotkeyCollisionHostTests` and 15
  in `DebugToolsMapPrepHotkeyCollisionHostTests`), all passing in GNU C11 mode:
  the retained `test_default_mask_compiles` compiles the untouched header with
  all three default-mask guard sets active, and every separate title, map, and
  prep invalid-mask (`0`, soft-reset combos, bare `R`/`L`/`START`), unified
  cross-context mask, and custom-mask test passes.
- Step 2 discovers the retained default compile and all separate invalid/custom
  mask cases under the Build host-only configuration.
- Step 3 passes on the comment-only header inside the disposable checkout.

### Negative control

In the disposable checkout from step 3, changing any one of the three default
masks (title, map, or prep) to `(0)` in its `include/expansion_debugtools.h`
independently causes the retained
`DebugToolsHotkeyCollisionHostTests.test_default_mask_compiles` to fail with
the corresponding `must not be 0` `#error` diagnostic.

### Interactions and save compatibility

This deduplication preserves issue #11's compile-time title, map, and prep
hotkey guardrails and depends only on `include/expansion_debugtools.h` and
`tools/gba-playtest/tests/test_debugtools_registry.py`. It does not alter
gameplay, profile configuration, saves, localization, generated data, ROM/RAM
layout, or archival-lane behavior.

### Automation

- `GBA_PLAYTEST_HOST_ONLY=1 PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests python3 -m unittest -v test_debugtools_registry.DebugToolsHotkeyCollisionHostTests test_debugtools_registry.DebugToolsMapPrepHotkeyCollisionHostTests`
  — `tools/gba-playtest/tests/test_debugtools_registry.py` (compiles real
  snippets against `include/expansion_debugtools.h` with `-std=gnu11` for the
  single retained default check and all 19 separate invalid/custom mask cases).
- `GBA_PLAYTEST_HOST_ONLY=1 python3 -m unittest discover -s tools/gba-playtest/tests -v`
  — `.github/workflows/build.yml` (Build host-test discovery selects the
  retained default compile and every separate invalid/custom mask case).
- `python3 scripts/check_docs.py --check` — `scripts/check_docs.py` (verifies
  catalog indexing, anchor integrity, and reference links).

No manual-only visual, audio, or UX criterion applies.

### Cleanup and limitations

Remove only the disposable temporary checkout used for step 3; leave the tracked
`include/expansion_debugtools.h` untouched. This host compile check verifies
preprocessor `#error` guardrails only; it does not claim target-ROM execution
or a material CI speedup from removing one small duplicate compile.

## TC-DEBUGTOOLS-DORMANT-DEDUP-001: Consolidated dormant-menu debug symbol boundary

- **Feature / originating issue:** `debug-tools` /
  [issue #457](https://github.com/laqieer/fireemblem8-expansion/issues/457)
  (part of [issue #400](https://github.com/laqieer/fireemblem8-expansion/issues/400)
  and [issue #391](https://github.com/laqieer/fireemblem8-expansion/issues/391),
  preserving [issue #11](https://github.com/laqieer/fireemblem8-expansion/issues/11)'s
  boundary between the new debug-tools entry points and the dormant
  engine-owned menus).
- **Supported configuration or artifact:** Build host-only Python 3 suite with
  a host C compiler (`gcc`/`cc`) and POSIX `nm` (`nm -P`), compiling the three
  dormant translation units (`src/bmdebug.c`, `src/uidebug.c`, `src/menu_def.c`)
  across four supported preprocessor configurations:
  - `archival`: `-std=gnu89 -O0` with `FE8_ARCHIVAL_BUILD=1` (no `MODERN`).
  - `modern-release`: `-std=gnu11 -fgnu89-inline -O0` with `MODERN=1`,
    `NONMATCHING=1`, `BUGFIX=1`, `FE8_EXPANSION_MODERN_BUILD=1`, `NDEBUG=1`,
    `FE8_EXPANSION_DEBUG=0`, `FE8_EXPANSION_DEBUGTOOLS_ENABLED=0`,
    `FE8_EXPANSION_DANGER_OVERLAY_MENU=0`,
    `FE8_EXPANSION_BLUE_PHASE_DELEGATE=0`.
  - `modern-debug`: `-std=gnu11 -fgnu89-inline -O0` with `MODERN=1`,
    `NONMATCHING=1`, `BUGFIX=1`, `FE8_EXPANSION_MODERN_BUILD=1`,
    `FE8_EXPANSION_DEBUG=1`, `FE8_EXPANSION_DEBUGTOOLS_ENABLED=1`,
    `FE8_EXPANSION_DANGER_OVERLAY_MENU=0`,
    `FE8_EXPANSION_BLUE_PHASE_DELEGATE=0`.
  - `modern-debug-mapmenu-optins`: same as `modern-debug` with
    `FE8_EXPANSION_DANGER_OVERLAY_MENU=1` and
    `FE8_EXPANSION_BLUE_PHASE_DELEGATE=1` so the opt-in map-menu `#if`
    branches in `src/menu_def.c` are also compiled and inspected.
  No ROM, emulator, or downloadable artifact is required for this host check.
- **Prerequisites and clean starting state:** clean source checkout with
  Python 3, a host C compiler, and `nm`. Do not leave mutated copies of
  `src/bmdebug.c`, `src/uidebug.c`, or `src/menu_def.c` in the checkout.

### Actions

1. Run both entry-path host test classes in the Build host-only configuration:

   ```sh
   GBA_PLAYTEST_HOST_ONLY=1 PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests \
     python3 -m unittest -v \
     test_debugtools_registry.DebugToolsOneEntryPathTests \
     test_debugtools_registry.DebugToolsMapPrepOneEntryPathTests
   ```

2. Confirm `DebugToolsOneEntryPathTests.test_dormant_tools_untouched` and every
   independent title, map, and prep entry-path check are selected under Build
   host-test discovery, while `test_dormant_tools_still_untouched` is removed.
3. On disposable temporary copies of each real source file (`src/bmdebug.c`,
   `src/uidebug.c`, `src/menu_def.c`), invoke
   `DebugToolsOneEntryPathTests._assert_dormant_source_has_no_debugtools_symbols`
   across all four build modes for four controlled mutations:
   - Appended compiled call to `DebugTools_Probe()` (undefined `U` symbol).
   - Appended compiled `static` and global definitions
     (`static void DebugTools_StaticProbe(void) {}` and
     `void DebugTools_LocalProbe(void) {}`, defined `t`/`T` symbols).
   - Preprocessor-guarded call hidden behind `#if FE8_EXPANSION_DEBUGTOOLS_ENABLED`
     (plus mode-specific `#ifdef FE8_ARCHIVAL_BUILD`, `#ifdef NDEBUG`, and
     `#if FE8_EXPANSION_DANGER_OVERLAY_MENU` / `#if FE8_EXPANSION_BLUE_PHASE_DELEGATE`
     checks).
   - Harmless comment `/* DebugTools_ note */` (semantics-preserving refactor
     control).

### Expected result

- Step 1 runs 10 host tests (3 in `DebugToolsOneEntryPathTests` and 7 in
  `DebugToolsMapPrepOneEntryPathTests`), all passing: `test_dormant_tools_untouched`
  compiles all 3 real sources across all 4 build modes (12 object compiles),
  verifies expected baseline and mode-specific symbols are emitted, and proves
  none defines or references any `DebugTools` symbol.
- Step 2 discovers `test_dormant_tools_untouched` and all 9 title/map/prep
  entry-path tests without `test_dormant_tools_still_untouched`.
- Step 3 passes on the comment-only copy (`/* DebugTools_ note */`) for all 3
  files and all 4 build modes.

### Negative control

In step 3, for every one of `src/bmdebug.c`, `src/uidebug.c`, and
`src/menu_def.c`:
- Appending a compiled call to `DebugTools_Probe()` fails with an undefined
  `U DebugTools_Probe` symbol in all 4 build modes.
- Appending a `static` or global `DebugTools_*` definition fails with a
  defined `t`/`T` symbol in all 4 build modes.
- Guarding a `DebugTools_` call behind `#if FE8_EXPANSION_DEBUGTOOLS_ENABLED`
  fails in `modern-debug` and `modern-debug-mapmenu-optins` (and mode-specific
  `#ifdef FE8_ARCHIVAL_BUILD`, `#ifdef NDEBUG`, and map-menu opt-in `#if`
  guards fail in their matching modes).

### Interactions and save compatibility

Preserves issue #11's isolation boundary between `DebugTools` and the dormant
engine-owned menus (`src/bmdebug.c`, `src/uidebug.c`, `src/menu_def.c`) and
depends only on `tools/gba-playtest/tests/test_debugtools_registry.py` and the
existing `texts/expansion/registry.json` message-ID fixture helper. No
gameplay, profile, save, locale, generated-data, ROM/RAM, or archival-lane
behavior change is introduced.

### Automation

- `GBA_PLAYTEST_HOST_ONLY=1 PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests python3 -m unittest -v test_debugtools_registry.DebugToolsOneEntryPathTests test_debugtools_registry.DebugToolsMapPrepOneEntryPathTests`
  — `tools/gba-playtest/tests/test_debugtools_registry.py` (host-compiled
  `nm -P` symbol boundary across all 3 dormant files and 4 preprocessor modes,
  plus all 8 independent title/map/prep entry-path checks).
- `GBA_PLAYTEST_HOST_ONLY=1 python3 -m unittest discover -s tools/gba-playtest/tests -v`
  — `.github/workflows/build.yml` (Build host-test discovery selects the
  consolidated boundary check and all independent entry-path checks).
- `python3 scripts/check_docs.py --check` — `scripts/check_docs.py` (verifies
  catalog indexing, anchor integrity, and reference links).

No manual-only visual, audio, or UX criterion applies.

### Cleanup and limitations

Remove all disposable temporary copies used for step 3; leave tracked
`src/bmdebug.c`, `src/uidebug.c`, and `src/menu_def.c` untouched. This check
provides host-compiled object symbol-table evidence only; it does not claim
whole-file immutability, target-ROM execution (which remains separately
covered by the existing debug and release ROM playtest gates), or a material
end-to-end CI speedup from removing one duplicate source scan.

## TC-DEBUGTOOLS-OVERRIDE-DEDUP-001: Real-guard debug override-ID registry and negative controls

- **Feature / originating issue:** `debug-tools` /
  [issue #458](https://github.com/laqieer/fireemblem8-expansion/issues/458)
  (part of [issue #400](https://github.com/laqieer/fireemblem8-expansion/issues/400)
  and [issue #391](https://github.com/laqieer/fireemblem8-expansion/issues/391),
  preserving [issue #11](https://github.com/laqieer/fireemblem8-expansion/issues/11)
  and [issue #124](https://github.com/laqieer/fireemblem8-expansion/issues/124)
  debug-tools override-ID uniqueness and reserved phase-ID contracts).
- **Supported configuration or artifact:** Build host-only Python 3 suite with
  a host C compiler supporting GNU C11 (`-std=gnu11`, matching `modern.mk`).
  No ROM, emulator, or downloadable artifact is required.
- **Prerequisites and clean starting state:** clean source checkout with
  Python 3 and a host C compiler (`gcc`/`cc`). Do not leave modified copies of
  `src/debugtools_actions.c`, `src/debugtools_tools.c`,
  `src/debugtools_music.c`, or `src/menu_def.c` in the checkout.

### Actions

1. Run the focused override-ID registry host test class in the Build host-only
   configuration:

   ```sh
   GBA_PLAYTEST_HOST_ONLY=1 PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests \
     python3 -m unittest -v \
     test_debugtools_registry.DebugToolsOverrideIdRegistryTests
   ```

2. Verify that complete Build host-test discovery
   (`GBA_PLAYTEST_HOST_ONLY=1 python3 -m unittest discover -s tools/gba-playtest/tests -v`)
   selects
   `DebugToolsOverrideIdRegistryTests.test_complete_override_registry_is_unique_and_compilable`
   and
   `DebugToolsOverrideIdRegistryTests.test_override_registry_guard_rejects_collisions_and_accepts_equivalent_whitespace`,
   and no longer defines the standalone imitation
   `test_override_registry_rejects_parsed_phase_constant_collision`.
3. Optionally verify directly against temporary copies of `src/debugtools_tools.c`
   (without editing tracked repository files): supply a temporary copy whose
   `DEBUGTOOLS_TURN_DECREMENT_OVERRIDE_ID` is mutated to `0xF6` and a second
   temporary copy with semantically equivalent whitespace around that assignment
   to `test_complete_override_registry_is_unique_and_compilable`, then remove
   both temporary fixtures.

### Expected result

- Step 1 runs both host tests in `DebugToolsOverrideIdRegistryTests` and passes
  in GNU C11 (`-std=gnu11`) mode:
  - `test_complete_override_registry_is_unique_and_compilable` invokes the
    shared real guard (`_assert_override_registry_valid`) on the unmodified
    sources (`src/debugtools_actions.c`, `src/debugtools_tools.c`,
    `src/debugtools_music.c`, and `src/menu_def.c`), confirming unique constant
    names, defined `.overrideId` references, `DEBUGTOOLS_MUSIC_OVERRIDE_ID == 0xFB`,
    issue #124's exact reserved phase-control block (`0xF6`--`0xFA`, `0xFC`),
    uniqueness across all parsed override constants and live `menu_def.c`
    dispatch IDs (`0x57`), and clean GNU C11 compilation of the generated C
    `switch`.
  - `test_override_registry_guard_rejects_collisions_and_accepts_equivalent_whitespace`
    validates the live baseline first and then invokes that same shared guard on
    temporary copies of `src/debugtools_tools.c` cleaned up via
    `tempfile.TemporaryDirectory`, passing on semantically equivalent
    multiline/spaced formatting around `DEBUGTOOLS_TURN_DECREMENT_OVERRIDE_ID`
    and confirming every collision subtest is rejected.
- Step 2 discovers both retained tests under the Build host-only configuration.
- Step 3 passes on the whitespace-only temporary copy and leaves `git status`
  clean after fixture removal.

### Negative control

Through the shared production guard (`_assert_override_registry_valid`),
mutating temporary copies of `src/debugtools_tools.c` produces three explicit
failures:

- Changing `DEBUGTOOLS_TURN_DECREMENT_OVERRIDE_ID` from its parsed current
  value (`0xFC`) to the already reserved phase ID `0xF6` fails at the exact
  reserved phase-ID assertion (`exact reserved IDs`), including when applied to
  a whitespace-reformatted source copy.
- Changing non-reserved `DEBUGTOOLS_CONVOY_OVERRIDE_ID` to collide with
  `DEBUGTOOLS_UNIT_OVERRIDE_ID` (`0xE2`) fails at the cross-source uniqueness
  assertion (`shared by`).
- Changing non-reserved `DEBUGTOOLS_CONVOY_OVERRIDE_ID` to collide with
  `src/menu_def.c`'s live dispatch ID (`0x57`) fails at the menu-dispatch
  uniqueness assertion (`shared by` with `MENU_DEF_DISPATCH_0x57`).

If the live `src/debugtools_tools.c` already contains a `0xF6` collision, both
`test_complete_override_registry_is_unique_and_compilable` and
`test_override_registry_guard_rejects_collisions_and_accepts_equivalent_whitespace`
fail rather than passing falsely.

### Interactions and save compatibility

This refactoring preserves issue #11's and issue #124's override-ID uniqueness,
`src/menu_def.c` dispatch separation, reserved phase-ID ownership, and
generated C `switch` compilation contracts, and touches only
`tools/gba-playtest/tests/test_debugtools_registry.py`, tester-case/reference
docs, and regenerated `reports/id_space_audit.{json,md}` line indices. It does
not alter gameplay, profile configuration, saves, localization, generated data,
ROM/RAM layout, or archival-lane behavior.

### Automation

- `GBA_PLAYTEST_HOST_ONLY=1 PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests python3 -m unittest -v test_debugtools_registry.DebugToolsOverrideIdRegistryTests`
  — `tools/gba-playtest/tests/test_debugtools_registry.py` (exercises the
  shared production registry guard on unmodified sources and temporary mutated
  and whitespace-reformatted copies of `src/debugtools_tools.c` with
  `-std=gnu11`).
- `GBA_PLAYTEST_HOST_ONLY=1 python3 -m unittest discover -s tools/gba-playtest/tests -v`
  — `.github/workflows/build.yml` (Build host-test discovery selects the
  retained production guard and maintained negative-control test).
- `python3 scripts/check_docs.py --check` — `scripts/check_docs.py` (verifies
  catalog indexing, anchor integrity, and reference links).
- `python3 -m scripts.generated_data.idspace check` —
  `scripts/generated_data/idspace.py` (verifies `reports/id_space_audit.{json,md}`
  line indices stay synchronized with `test_debugtools_registry.py`).

No manual-only visual, audio, or UX criterion applies.

### Cleanup and limitations

Temporary mutated copies created by the test live inside
`tempfile.TemporaryDirectory()` and are removed automatically; remove any
manual disposable fixture created in step 3 and leave tracked source files
untouched. This is host source-parsing and GNU C11 generated-`switch` compile
evidence only: regex parsing covers the explicit
`DEBUGTOOLS_*_OVERRIDE_ID = <int>`, `.overrideId = ...`, and
`overrideId == <int>` patterns in these four sources and does not claim to
parse arbitrary C syntax or preprocessor expressions. Host evidence is reported
separately from target-ROM execution and does not claim a measured CI
performance win.

## TC-DEBUGTOOLS-HOTKEY-001: Unified SELECT+R Debug-Tools hotkey across Title, Prep, and Map screens

- **Feature / originating issue:** `debug-tools` /
  [issue #583](https://github.com/laqieer/fireemblem8-expansion/issues/583)
  (unifying [issue #11](https://github.com/laqieer/fireemblem8-expansion/issues/11)'s
  Title, Prep, and Map hub hotkeys and hooking the main Prep menu).
- **Supported configuration or artifact:** source-built modern AAPCS debug
  ROM (`MODERN_CONFIG=debug MODERN_ABI=aapcs`) for positive routes; matching
  modern AAPCS release ROM (`MODERN_CONFIG=release MODERN_ABI=aapcs`) for the
  compiled-out negative control. No downloadable artifact is required.
- **Prerequisites and clean starting state:** clean source checkout with the
  modern `arm-none-eabi` toolchain, host C compiler, and libmGBA available.
  Start from blank SRAM (or the generated `debugtools-current.sav` fixture for
  the title/selector targets) and reset between runs.

### Actions

1. Start the modern debug ROM at the **Title Screen** (`Title_IDLE`), press
   `SELECT+R`, confirm the Debug-Tools hub opens, press `SELECT+R` again to
   verify reentrancy, then choose **Chapter/Skirmish** (default Chapter 4) and
   advance the beginning event to the **main Prep menu** (`Preparations`:
   Pick Units / Items / Support / Check Map / Save).
2. On the **main Prep menu** (`AtMenu` / `PrepMenu_CtrlLoop`), press
   `SELECT+R`. Confirm Debug-Tools opens without exiting Prep or opening a
   help box / stat screen, press `SELECT+R` a second time (reentrancy no-op),
   then press `B` to close Debug-Tools and verify the main Prep menu redraws
   cleanly and stays live.
3. Press ordinary `B` on the main Prep menu to reach the Prep Map menu and
   press `A` on **View Map** (`PrepScreenProc_MapIdle`). Press `SELECT+R`,
   confirm Debug-Tools opens without opening a unit stat screen, press
   `SELECT+R` again (reentrancy no-op), then press `B` to return to live Prep.
4. Boot to an interactive **Map Phase** (`PlayerPhase_MainIdle`, e.g. Chapter 2
   via **Fast Boot: Chapter 2**), press `SELECT+R`, confirm Debug-Tools opens
   without opening a unit stat screen, press `SELECT+R` again (reentrancy
   no-op), press `B` to close, and move the map cursor to confirm map input
   remains responsive.
5. Run the matching modern release ROM checks (`MODERN_CONFIG=release`) with
   identical `SELECT+R` input scripts on Title, Map, and Prep mirrors.

### Expected result

- All three default hotkey macros (`FE8_EXPANSION_DEBUGTOOLS_HOTKEY_MASK`,
  `FE8_EXPANSION_DEBUGTOOLS_MAP_HOTKEY_MASK`,
  `FE8_EXPANSION_DEBUGTOOLS_PREP_HOTKEY_MASK`) equal `(SELECT_BUTTON | R_BUTTON)`
  while remaining independently overridable.
- `SELECT+R` opens Debug-Tools on Title, main Prep menu (`gBmSt.lock`
  preserved at `2` by the owned blocking display session,
  `prepScreenObservedCount` `0 -> 1 -> 2`), Prep View-Map
  (`gBmSt.lock == 1`, `prepScreenObservedCount` `2 -> 3 -> 4`), and Map Phase,
  consuming `newKeys` so bare `R` (stat screen / help box / unintended page
  flip) and `B` (cancel / exit Prep) never fire alongside the entry chord.
- Closing Debug-Tools on the main Prep menu clears `BG0`/`BG1` and redraws the
  `AtMenu` panels and labels cleanly; ordinary `B` still exits `AtMenu` to
  View Map afterward.
- Bare `R` without `SELECT` continues to open vanilla Prep help boxes, unit
  stat screens, and hub page cycling (`DebugToolsHub_NextPage`).

### Negative control

- Legacy `SELECT+L` and `SELECT+B` no longer open Debug-Tools under the
  unified default; `SELECT+R` does not open Debug-Tools when a Prep help box
  is modal (`proc->do_help != 0`), in Link Arena (`CheckInLinkArena() != 0`),
  when `PLAY_FLAG_PREPSCREEN` is unset, or while the optional Unit Stat Debug
  Menu (`SELECT+A`, issue #578) is active.
- Compile-time `#error` guards continue to reject `0`, soft-reset combos
  (`L+R+A+B`, `A+B+SELECT+START`), and bare `R`/`L`/`START` on Map and Prep.
- In modern `release` (`FE8_EXPANSION_DEBUGTOOLS_ENABLED=0`), `SELECT+R`
  leaves `gDebugToolsProbe` all-zero across Title, Map, and Prep release
  scenarios and physically omits `PrepMenu_RedrawAfterDebugTools` and
  `DebugTools_*PrepMenuRedrawPending`.

### Interactions and save compatibility

Depends on issue #11's Debug-Tools registry, `PrepMenu_CtrlLoop`
(`src/prep_menuproc.c`), `PrepScreenProc_MapIdle` (`src/prep_sallycursor.c`),
`PlayerPhase_MainIdle` (`src/playerphase.c`), and `Title_IDLE`
(`src/titlescreen.c`). Compatible with issue #578's opt-in Unit Stat Debug
Menu (`SELECT+A`, disjoint from `SELECT+R`) and issue #123's Chapter/Skirmish
selector (pending launches from `AtMenu` exit `AtMenu` via label 6 before
queuing `DebugTools_QueueMapLaunchHandoff()`). Adds zero persistent EWRAM
bytes (reuses one unused bit in `sDebugMenuState`), zero release overhead,
zero archival-lane impact (`FE8_ARCHIVAL_BUILD`), and zero save-format,
epoch, or SRAM changes.

### Automation

- `GBA_PLAYTEST_HOST_ONLY=1 PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests python3 -m unittest -v test_debugtools_registry.DebugToolsUnifiedHotkeyHostTests test_debugtools_registry.DebugToolsMapPrepHotkeyCollisionHostTests test_debugtools_registry.DebugToolsMapPrepOneEntryPathTests test_prep_positive_scenario`
  — compiles and executes real `src/debugtools_registry.c` and
  `src/prep_menuproc.c` for enabled/disabled unified `SELECT+R` behavior,
  compile-time safety guards, call-site ordering, and scenario schema checks.
- `make expansion-modern-debugtools-prep-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  and `make expansion-modern-debugtools-prep-check MODERN_CONFIG=release MODERN_ABI=aapcs`
  — live libmGBA proof of unified `SELECT+R` on both main Prep menu (`AtMenu`)
  and Prep View-Map (`PrepScreenProc_MapIdle`) in debug, plus all-zero
  compiled-out negative in release.
- `make expansion-modern-debugtools-map-check MODERN_CONFIG=debug MODERN_ABI=aapcs`,
  `make expansion-modern-debugtools-map-check MODERN_CONFIG=release MODERN_ABI=aapcs`,
  `make expansion-modern-debugtools-tools-check MODERN_CONFIG=debug MODERN_ABI=aapcs`,
  `make expansion-modern-debugtools-selector-check MODERN_CONFIG=debug MODERN_ABI=aapcs`,
  and `make expansion-modern-debugtools-phase-control-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  — live libmGBA proof of unified `SELECT+R` on Map Phase across Weather/Fog,
  Music Preview, bounded tools/unit editor, Chapter/Skirmish selector, and
  phase-control routes.
- `python3 scripts/check_docs.py --check` — verifies catalog indexing,
  anchors, and cross-references.

No manual-only visual, audio, or UX criterion remains unresolved.

## TC-DEBUGTOOLS-UI-CLEAN-001: Debug-Tools UI cleanliness across Title, Prep, and Map (English and CJK)

- **Feature / originating issue:** `debug-tools` /
  [issue #584](https://github.com/laqieer/fireemblem8-expansion/issues/584)
  (fixing header overlap, 20-tile screen overflow, Title Screen missing frame
  and BG/VRAM corruption, Map/submenu `BG0`/`BG1`/side-window corruption, and
  Weather submenu idle flicker).
- **Supported configuration or artifact:** source-built default modern AAPCS
  debug ROM (`MODERN_CONFIG=debug MODERN_ABI=aapcs`, English), default modern
  release ROM (`MODERN_CONFIG=release MODERN_ABI=aapcs`, compiled-out negative
  control), and Restoration of Grado `primary` debug ROM
  (`FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=debug MODERN_ABI=aapcs`,
  `zh-Hans` CJK). No downloadable artifact is required.
- **Prerequisites and clean starting state:** clean source checkout with the
  modern `arm-none-eabi` toolchain, host C compiler, and libmGBA available.
  Start from blank SRAM and reset between runs.

### Actions

1. Run the host-only UI cleanliness regression suite:

   ```sh
   GBA_PLAYTEST_HOST_ONLY=1 PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests \
     python3 -m unittest -v test_debugtools_ui_clean.DebugToolsUiCleanHostTests
   ```

2. Run the live libmGBA PPU verification suite against both the default modern
   debug ROM (`en`) and the Restoration of Grado `primary` debug ROM
   (`zh-Hans` CJK):

   ```sh
   PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests \
     python3 -m unittest -v test_debugtools_ui_clean
   ```

3. On **Title Screen** (both English and `zh-Hans`), open the Debug-Tools hub
   with `SELECT+R`, verify an opaque UI window frame renders over the intact
   Title backdrop/logo with the status banner at rows `0..1` cleanly above
   Item 0 at rows `3..4`, press `R` to Page 2 (`2/2`), press `L` back to Page 1
   (`1/2`), and press `B` to close.
4. On **Chapter Prep Menu (`AtMenu` and `PrepMapMenu`)**, open the Debug-Tools
   hub with `SELECT+R`, confirm `BG2` description text, duplicate Prep hand
   cursor/shadow bar, `Preparations`/`Information`/`START: Fight!`/`B: Menu`
   sprites, and half-chopped Prep panels never overlap the Hub across Page 1
   and Page 2 (`R`), press `B` to close, and confirm full Prep panels, sprites,
   cursor, and descriptions restore cleanly.
5. On **Map Phase** (both English Chapter 2 and `zh-Hans` Grado Chapter 0),
   open the Debug-Tools hub with `SELECT+R`, enter **Weather** (`天气`) and
   observe 6+ consecutive idle frames, press `B` back to the Hub, press `R` to
   Page 2, enter **Music Preview** (`音乐预览`), press `B` back to Page 2,
   press `L` back to Page 1, enter **Unit Inspect** (`单位查看`), press `B`
   back to Page 1, press `B` to close the Hub, and move the map cursor.
6. Re-run the modern `release` debugtools gates (`MODERN_CONFIG=release`) and
   confirm every new Title/Prep overlay and Debug-Tools symbol remains omitted
   and `gDebugToolsProbe` stays all-zero.

### Expected result

- Every one of the 16 `gDebugTools*MenuDef` windows starts at `rect.y == 2`
  with its status header drawn in a dedicated opaque top banner at rows `0..1`
  (`header_bottom_tile == 1 < item0_top_tile == 3`, zero overlap).
- With `DEBUGTOOLS_HUB_PAGE_ACTION_MAX == 7` and compact 6-row State/Engine
  diagnostics pages (plus `Refresh` and `Back`), every Hub page and submenu
  satisfies `rect.y + rect.h <= 20` (strict 20-tile GBA screen fit, zero
  clipping or vertical overflow), and all 10 built-in actions (`1..10`) are
  reachable via bidirectional `R`/`L` pagination.
- State and Engine diagnostics resolve each localized token independently with
  zero `ExpansionLocale_ResolveCurrent` static-buffer aliasing.
- On Title Screen (`en` and `zh-Hans`, including unskipped `mode == 1`
  `StartTitleScreen_FlagTrue` and prior `0xAA` `ewram_overlay_banim` clobber of
  `sDebugToolsTitleOverlay`), `DebugToolsTitle_SyncLiveTilemaps()` +
  `DebugToolsTitle_EnterOverlay()` (gated strictly by
  `DebugToolsDisplayOwnerProc::titleOverlayActive`) preserve live
  `VRAM + 0x6800` Dragon Foreground untouched, host the UI frame and isolated
  text font in unused upper VRAM (`0x06008000..0x0600F7FF`) while displaying
  untouched Title layers on `BG2`/`BG3` and lowering Title sprites to priority
  2, keep `Menu_OnIdle` `MENU_STATE_FROZEN` free of `oam2 == 0` logo-tile hand
  sprites across `R`/`L` page transitions, and restore `VRAM + 0x6800` plus the
  static Title region `(0,0)-(240,115)` byte-for-byte identically on close.
- On Chapter Prep screens (`AtMenu` and sibling `PrepMapMenu`, `en` and
  `zh-Hans`), `DebugToolsPrep_EnterAtMenuOverlay()` raises `BG0`/`BG1` above
  `BG2` (priorities `0, 1, 2`), hides `BG2` description text without modifying
  `BG2` tilemap RAM, hides `ProcScr_SysHandCtrl` via `HideSysHandCursor()`,
  suppresses `PrepSpriteDraw_Loop` (`Preparations`, `Information`,
  `START: Fight!`, `B: Menu`, `Chapter`, `Goal` — leaving exactly 1 visible
  hardware OAM sprite: the Debug-Tools hand cursor), and clears `BG0`/`BG1`
  across Page 1 -> Page 2 transitions; sibling `PrepMapMenu` clears centered
  `BG0`/`BG1` panels while keeping map `BG2` visible and suppresses
  `PrepHelpPrompt_Loop` (`START: Fight!` / `B: Exit` at `y = 140`). Closing
  restores exact `AtMenu` BG priorities (`0, 2, 1`), `BG2` visibility,
  `gDefaultFont.chr_counter`, `BG0`/`BG1` panels, Prep sprites, and hand cursor
  via `DebugToolsPrep_ExitAtMenuOverlay()` and `DebugTools_RestorePrepMenuScreen()`.
- On Map Phase (`en` and `zh-Hans`), `DebugToolsDiagnostics_BeginSession()`
  owns every Hub open, tears down and restarts `PlayerPhaseSideWindows` cleanly,
  and `gProcScr_DebugToolsMenuTransition` separates
  `DebugTools_ClearMenuTransitionSurface()` from `DebugTools_RunMenuTransition()`
  across VBlank (`PROC_CALL_2` yield) on initial Map/View-Map entry (flushing
  cleared side-window tilemaps before resetting `chr_counter` and calling
  `InitText()`), on inter-menu `SUBMENU`/`HUB` transitions, and on final
  Map/View-Map close (flushing cleared Hub tilemaps before
  `StartPlayerPhaseSideWindows()` overwrites tiles at `0x100`): smaller
  submenus (`Weather`, `Music Preview`) leave zero stale Hub tiles
  (`gBG0TilemapBuffer`/`gBG1TilemapBuffer` row 10 == `0x0000`), owned
  `Flag/Chapter` (reopened via `SELECT+R` after `Apply R Block` completes its
  `CLEANUP`) visibly displays both `redMode` and `greenMode` in the `y=0..1`
  banner and green active-mode rows without touching `BG2`, closing restores
  the map and side windows cleanly with zero stuck blue boxes or `花屏`, and
  `Weather` produces 1 unique text-region hash across 6 consecutive idle frames
  (zero flicker).

### Negative control

- Idle ticks (`newKeys == 0`) inside `Weather` invoke `DebugMenu_WeatherIdle`
  zero times (proving zero idle `ClearText` VRAM redraws), while `DPAD_LEFT`
  and `DPAD_RIGHT` still delegate directly to dormant `DebugMenu_WeatherIdle`
  without editing `src/bmdebug.c`.
- A synthetic 9-row menu (`y=2`, `real_h=20`, `bottom=22 > 20`) fails the same
  compiled `CheckMenuFitsScreen()` guard used across all 16 real `MenuDef`s;
  held `SELECT` + new `L` never paginates (under both default `SELECT+R` and
  `SELECT+L` Map/Prep hotkey overrides).
- In modern `release` (`FE8_EXPANSION_DEBUGTOOLS_ENABLED=0`),
  `DebugToolsTitle_SyncLiveTilemaps`, `DebugToolsTitle_EnterOverlay`,
  `DebugToolsTitle_ExitOverlay`, `sDebugToolsTitleOverlay`,
  `sDebugToolsDisplayBackup`, `DebugTools_ClearMenuTransitionSurface`,
  `DebugToolsDiagnostics_NeedsSideWindowVBlankBarrier`,
  `DebugToolsFlag_ModeMenuItemDraw`, and `DebugToolsWeather_OnIdle` are
  physically omitted from the linked ELF and all release playtest checks remain
  all-zero.

### Interactions and save compatibility

Depends on `src/debugtools_registry.c`, `src/debugtools_diagnostics.c`,
`src/debugtools_actions.c`, `src/debugtools_tools.c`, `src/debugtools_music.c`,
`src/debugtools_selector.c`, `src/titlescreen.c`, and `src/uimenu.c`
(`#ifndef FE8_ARCHIVAL_BUILD`). Preserves `DEBUGTOOLS_HUB_MENU_SLOTS == 11`,
exact `gDebugToolsProbe` EWRAM address (`0x02031818`),
`ewram_overlay_debugtools <= 0x630` (`0x5A0` display backup + `0x7C` Title
overlay = `0x61C`), `debugtools_diagnostics_data <= 0x70`, `FE8_ARCHIVAL_BUILD`
exclusion, and zero save-format, compatibility-epoch, or SRAM impact.

### Automation

- `GBA_PLAYTEST_HOST_ONLY=1 PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests python3 -m unittest -v test_debugtools_ui_clean.DebugToolsUiCleanHostTests`
  — `tools/gba-playtest/tests/test_debugtools_ui_clean.py` +
  `tools/gba-playtest/tests/c/debugtools_ui_clean_driver.c` (compiles and
  executes real `src/debugtools_registry.c`, `src/debugtools_diagnostics.c`,
  and `src/debugtools_actions.c` to prove header/Item-0 non-overlap, `<=20`-row
  height across every page and all 16 `MenuDef`s, `L`/`R` pagination,
  diagnostics token formatting, surface clearing, and Weather zero-idle-redraw).
- `PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests python3 -m unittest -v test_debugtools_ui_clean`
  — `tools/gba-playtest/tests/test_debugtools_ui_clean.py` (live libmGBA PPU
  region-hash and tilemap-probe verification on both English modern debug ROM
  and Restoration of Grado `zh-Hans` CJK debug ROM).
- `make expansion-modern-debugtools-check expansion-modern-debugtools-map-check expansion-modern-debugtools-music-check expansion-modern-debugtools-tools-check expansion-modern-debugtools-selector-check expansion-modern-debugtools-prep-check expansion-modern-debugtools-diagnostics-check expansion-modern-debugtools-phase-control-check expansion-modern-debug-save-fixture-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  and matching `MODERN_CONFIG=release` checks.
- `python3 scripts/check_docs.py --check`,
  `python3 -m scripts.generated_data.idspace check`, and
  `python3 scripts/artifact_guard.py --index`.

### Cleanup and limitations

Temporary host-compile artifacts live under gitignored `build/` and are removed
automatically by `tempfile.TemporaryDirectory`. Close the hub with `B` after
manual testing. Dormant `ProcScr_DebugMonitor` in unmodified `src/bmdebug.c`
remains untouched per repository policy.


### Cleanup and limitations

Close the hub with `B` and discard generated test fixtures under `build/`.
Custom downstream projects overriding `FE8_EXPANSION_DEBUGTOOLS_*_HOTKEY_MASK`
remain responsible for keeping their chosen overrides disjoint from any
custom map/prep hotkeys they introduce.

## TC-DEBUGTOOLS-USABILITY-001: Functional Weather/Fog, Title/Prep context gating, direct Fast Boot, Unit/Convoy/Flag usability, and R-HelpBox

- **Feature / originating issue:** `debug-tools` /
  [issue #599](https://github.com/laqieer/fireemblem8-expansion/issues/599)
  (fixing all seven defects reported from manual testing recording
  `2026-12-22 16-16-57.mp4`).
- **Supported configuration or artifact:** source-built default modern AAPCS
  debug ROM (`MODERN_CONFIG=debug MODERN_ABI=aapcs`, English), Restoration of
  Grado `primary` debug ROM (`FE8_PROJECT=restoration-of-grado
  FE8_PROJECT_PROFILE=primary MODERN_CONFIG=debug MODERN_ABI=aapcs`, `zh-Hans`
  CJK), and modern AAPCS release ROM (`MODERN_CONFIG=release MODERN_ABI=aapcs`)
  as the compiled-out negative control. No downloadable artifact is required.
- **Prerequisites and clean starting state:** clean checkout with the modern
  `arm-none-eabi` toolchain, host C compiler, and libmGBA available. Start from
  blank SRAM (or the generated `debugtools-current.sav` fixture) and reset
  between runs.

### Actions

1. On **Title Screen** (`en` and `zh-Hans`), press `SELECT+R`. Confirm
   `Weather`, `Fog`, `Unit Inspect`, `Convoy Inspect`, and `Flag/Chapter`
   render disabled (gray), press `A` on `Fog`, and confirm it rejects cleanly
   without modifying Title Screen graphics.
2. Select **Fast Boot: Chapter 2** (`快速启动: 第2章`) from the Title hub and
   confirm Chapter 2 enters directly via `LGAMECTRL_EXEC_BM_EXT` without
   playing the World Map tutorial or pre-chapter World Map cutscenes.
3. On interactive **Map Phase**, open the hub with `SELECT+R`:
   - Open **Weather** (`天气`), verify it displays the active weather name
     (`Clear` / `晴朗`, never `"被盗走了"`), and press `RIGHT` twice to cycle
     live to `Sand` (`沙暴`) and `Snow` (`雪`). Press `B` back to the hub.
   - Open **Fog** (`迷雾`), verify it displays `OFF` / `关` on non-fog Chapter
     2 (never inverted `ON` / `开`), press `RIGHT` to enable default fog
     (`ON 3` / `开 3`) and `RIGHT` again (`ON 4` / `开 4`), and verify `A`
     toggles fog cleanly. Press `B` back to the hub.
   - Open **Unit Inspect** (`单位查看`) on a unit, verify rows 0–1 show the
     unit's actual localized Character name and Class name with initial cursor
     on row 2 (`Confirm Heal to Full` / `完全恢复`), banner shows `<Name> cur/max`,
     status row displays readable status instead of raw hex, and **Edit AI**
     (`编辑AI`) displays concise preset descriptions beside AI1/AI2 values.
   - Open **Convoy Inspect** (`运输队查看`), press `RIGHT` on row 0 to select
     Elixir (`+6D`), press `A` to add a full-durability item (`0x036D`), then
     reopen Convoy Inspect and verify row 1 displays `1/1 Elixir(3)` /
     `1/1 特效药(3)`.
   - Open **Flag/Chapter** (`标记/章节`), verify the clearer `C<ch> T<turn>`
     banner and `zh-Hans` labels (`禁止行动`), press `LEFT` on row 0 to select
     Flag 38 (`FLAG 38:OFF` / `标记 38:关`), press `R` to open the native Help
     Box, press `B` to close it, and press `A` to toggle Flag 38 to `ON`.
4. Run the matching `MODERN_CONFIG=release` negative controls and host unit
   suites.

### Expected result

- Title Screen marks `Weather`, `Fog`, `Unit Inspect`, `Convoy Inspect`, and
  `Flag/Chapter` `MENU_DISABLED` (preserving row indices) and rejects `A` with
  zero Title background corruption; Prep `AtMenu` marks `Weather`, `Fog`, and
  `Unit Inspect` `MENU_DISABLED`.
- `Fast Boot: Chapter 2` enters Chapter 2 directly via `LGAMECTRL_EXEC_BM_EXT`
  (cutting ~3,300 World Map frames in both vanilla FE8 and Restoration of Grado).
- Weather cycles live `gPlaySt.chapterWeatherId` (`0x00 -> 0x06 -> 0x01`) via
  `SetWeather()` without `ProcScr_DebugMonitor` `NULL` dereference; Fog
  displays accurate `OFF`/`ON <N>` and activates live `gPlaySt.chapterVisionRange`
  (`0x00 -> 0x03 -> 0x04`) via `UpdateMapViewWithFog()` on non-fog chapters.
- Unit Inspect renders localized Character/Class names on rows 0–1, places
  initial hover on row 2, formats readable status/AI labels, and preserves
  `sizeof(sUnitEditor) == 0x48`.
- Convoy Inspect picks valid items across `1..ITEM_ID_CONFIGURED_CAP` (`LEFT`/
  `RIGHT`, `L` +10), stores full-durability items via `MakeNewItem()`, and
  browses occupied convoy slots with item names and uses.
- Flag/Chapter steps valid chapter flags `1..GetChapterFlagBitsSize()*8 - 1`,
  toggles the selected flag, renders clear status/labels, and displays native
  `R`-button Help Boxes on map/prep submenus.

### Negative control

- `MODERN_CONFIG=release` (`FE8_EXPANSION_DEBUGTOOLS_ENABLED=0`) physically
  omits all Debug-Tools actions, helpers, and `debug_only` localization strings
  (`0` byte EWRAM/IWRAM/ROM/emitted-message delta) and keeps `gDebugToolsProbe`
  all-zero across every release scenario.
- Direct callback invocation on Title Screen or Prep `AtMenu` fails closed with
  `MENU_ACT_SND6B`; `R` help box stays disabled on Title Screen; forced session
  cleanup closes any active HelpBox via `CloseHelpBox()`.

### Interactions and save compatibility

Depends on `src/debugtools_registry.c`, `src/debugtools_actions.c`,
`src/debugtools_tools.c`, `src/debugtools_diagnostics.c`, `src/gamecontrol.c`,
`texts/expansion/{registry,catalog.*}.json` (`emission: debug_only`), and
`MenuAutoHelpBoxSelect`/`StartHelpBoxString`. Conflicts: none. Preserves
`gDebugToolsProbe` (`0x02031818`), `sHubActive` (`0x02031614`),
`sizeof(sUnitEditor) == 0x48`, `FE8_ARCHIVAL_BUILD` exclusion, and zero
save-format or SRAM impact (`+8 B` in debug `debugtools_contributor_data`,
`0 B` in release).

### Automation

- `GBA_PLAYTEST_HOST_ONLY=1 python3 -m unittest tools.gba-playtest.tests.test_debugtools_registry tools.gba-playtest.tests.test_debugtools_unit_editor tools.gba-playtest.tests.test_debugtools_ui_clean tools.gba-playtest.tests.test_debugtools_diagnostics tools.gba-playtest.tests.test_debugtools_phase_control scripts.localization.tests.test_debugtools_localization -v`
- `python3 -m unittest tools.gba-playtest.tests.test_debugtools_ui_clean.DebugToolsUiCleanRuntimeTests.test_issue599_usability_weather_fog_title_gating_convoy_unit_flag_live -v`
- `make expansion-modern-debugtools-check expansion-modern-debugtools-map-check expansion-modern-debugtools-music-check expansion-modern-debugtools-tools-check expansion-modern-debugtools-selector-check expansion-modern-saveload-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
- `make expansion-modern-budget-check expansion-modern-localization-budget-check MODERN_CONFIG=release MODERN_ABI=aapcs`
- `python3 scripts/check_docs.py --check`

No manual-only visual, audio, or UX criterion remains unresolved.

### Cleanup and limitations

Close the hub with `B` and discard temporary fixtures under `build/`. Dormant
`src/bmdebug.c` remains unmodified per repository policy.

## TC-DEBUGTOOLS-DIAGNOSTICS-REFRESH-001: Diagnostics Refresh VRAM safety, consistent Engine PROC count, Flag Prep gating/pending Turn banner, and Save/BGM polish

- **Feature / originating issue:** `debug-tools` /
  [issue #610](https://github.com/laqieer/fireemblem8-expansion/issues/610)
  (fixing all six defects observed in manual playtesting recording
  `2026-12-23 15-44-15.mp4`).
- **Supported configuration or artifact:** source-built default modern AAPCS
  debug ROM (`MODERN_CONFIG=debug MODERN_ABI=aapcs`, English), Restoration of
  Grado `primary` debug ROM (`FE8_PROJECT=restoration-of-grado
  FE8_PROJECT_PROFILE=primary MODERN_CONFIG=debug MODERN_ABI=aapcs`, `zh-Hans`
  CJK), and modern AAPCS release ROM (`MODERN_CONFIG=release MODERN_ABI=aapcs`)
  as the compiled-out negative control.
- **Prerequisites and clean starting state:** clean checkout with the modern
  `arm-none-eabi` toolchain, host C compiler, and libmGBA available. Start from
  blank SRAM (or the generated `debugtools-current.sav` fixture) and reset
  between runs.

### Actions

1. On **Map Phase** (`en` and `zh-Hans`), open the Debug Hub (`SELECT+R`) and
   press `L` to reach **Engine** (`系统`). Record the initial `PROC` (`进程`)
   count, then press `A` on **Refresh** (`更新`) 8 consecutive times.
2. Press `L` to reach **State** (`状态`). Inspect rows 3 and 4 when the map
   cursor is on an empty tile, then press `A` on **Refresh** (`更新`) 8
   consecutive times.
3. On **Prep Screen** (`AtMenu`), open **Flag/Chapter** (`标记/章节`) and verify
   rows 1–6 (`Apply Turn +1/-1`, `Apply R/G CPU/Block`) are disabled (gray)
   while row 0 (`Flag`) and `Back` stay enabled.
4. On **Map Phase**, open **Flag/Chapter** (`标记/章节`), select `Apply Turn +1`,
   reopen **Flag/Chapter**, confirm the header shows `C2 T1>2`, row 1
   highlights green, and pressing `R` displays the updated next-phase HelpBox.
5. On **Map Phase** Page 2 (`2/2`), open **RNG Inspect**, **Save State**, and
   **BGM Preview**: verify `Save State` displays `(S:<state>)`, `BGM Preview`
   renders and updates its `BGM <idx>/<total> (#<id>)` banner on `LEFT`/`RIGHT`,
   and pressing `R` opens a localized HelpBox in each submenu.
6. Run the matching `MODERN_CONFIG=release` budget/runtime negative controls.

### Expected result

- Pressing `Refresh` (`更新`) 8 consecutive times on both `State` and `Engine`
  never duplicates `Refresh`/`Back` text or corrupts the top banner (`header`
  and `bottom-rows` region hashes stay identical across refreshes).
- `Engine` row 0 (`PROC` / `进程`) shows the exact same count on initial open
  and after `Refresh` (no `8 -> 17` jump).
- `State` unavailable rows prefix their localized field labels (`U N/A`,
  `HP N/A` / `单位 不可用`, `生命 不可用`) instead of bare `N/A`/`不可用`.
- `Flag/Chapter` disables phase-control rows 1–6 on Prep Screen, renders
  `C<ch> T<cur>><target>` with green active highlight when a Turn override is
  pending on Map, and displays accurate next-phase HelpBox guidance.
- Non-Title `Save State` preserves `(S:<state>)`, `BGM Preview` renders/updates
  `BGM <idx>/<total> (#<id>)` in its header banner, and `RNG`/`Save`/`BGM` all
  open Talk-font-clean `R`-button HelpBoxes.

### Negative control

- `MODERN_CONFIG=release` (`FE8_EXPANSION_DEBUGTOOLS_ENABLED=0`) physically
  omits all Debug-Tools actions and `debug_only` keys (`170..172`), preserving
  `0` byte release ROM/RAM/emitted-message delta.
- Phase-control rows remain `MENU_DISABLED` outside safe player-phase
  boundaries and preserve `TC-DEBUGTOOLS-PROTOTYPE-002` `ERR_PENDING` safety.

### Interactions and save compatibility

Depends on `src/debugtools_registry.c`, `src/debugtools_registry_legacy.inc`,
`src/debugtools_tools.c`, `src/debugtools_music.c`, and
`texts/expansion/{registry,catalog.*}.json` (`emission: debug_only`).
Conflicts: none. Preserves `captureCount == 6`, `gDebugToolsProbe`
(`0x02031818`), `sizeof(sUnitEditor) == 0x48`, `FE8_ARCHIVAL_BUILD` exclusion,
and zero save-format or SRAM impact.

### Automation

- `GBA_PLAYTEST_HOST_ONLY=1 python3 -m unittest tools.gba-playtest.tests.test_debugtools_ui_clean.DebugToolsUiCleanHostTests tools.gba-playtest.tests.test_debugtools_music tools.gba-playtest.tests.test_debugtools_registry tools.gba-playtest.tests.test_debugtools_phase_control -v`
- `python3 -m unittest tools.gba-playtest.tests.test_debugtools_ui_clean.DebugToolsUiCleanRuntimeTests.test_issue610_diagnostics_refresh_no_corruption_proc_consistent_flag_save_bgm_live tools.gba-playtest.tests.test_debugtools_ui_clean.DebugToolsUiCleanRuntimeTests.test_issue610_grado_zh_hans_diagnostics_refresh_and_helpboxes_live -v`
- `make expansion-modern-debugtools-diagnostics-check expansion-modern-debugtools-music-check expansion-modern-debugtools-tools-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
- `make expansion-modern-budget-check expansion-modern-localization-budget-check MODERN_CONFIG=release MODERN_ABI=aapcs`
- `python3 scripts/check_docs.py --check`

No manual-only visual, audio, or UX criterion remains unresolved.

### Cleanup and limitations

Close the hub with `B` and discard temporary fixtures under `build/`. Dormant
`src/bmdebug.c` remains unmodified per repository policy.

## TC-DEBUGTOOLS-FACE-VIEWER-001: Browse full 96x80 portraits with live eye blink and talking mouth animation

- **Feature / originating issue:** `debug-tools` /
  [issue #635](https://github.com/laqieer/fireemblem8-expansion/issues/635).
- **Supported configuration or artifact:** source-built modern AAPCS debug ROM
  (`MODERN_CONFIG=debug MODERN_ABI=aapcs`, including Restoration of Grado
  `primary` unified debug) for positive routes; matching modern AAPCS release
  ROM (`MODERN_CONFIG=release MODERN_ABI=aapcs`) as the compiled-out negative
  control.
- **Prerequisites and clean starting state:** clean checkout with the modern
  `arm-none-eabi` toolchain, host C compiler, and libmGBA available. Start from
  blank SRAM and reset between runs.

### Actions

1. Boot the modern debug ROM to the **Title Screen** (or enter **Prep Screen**
   or **Map Player Phase**), press `SELECT+R` to open the Debug-Tools hub,
   press `R` to switch to Page 2, highlight **Face Viewer** (Built-in Action
   #12), and press `A`.
2. Observe the 96×80 portrait open with **Mouth: Talk** and **Eyes: Auto**
   animating live through the engine's real `StartFace` / `FaceMouth` /
   `FaceBlink` procs.
3. Press **`START`** to trigger an immediate blink cycle (`half -> closed ->
   half -> open`), then press **`DOWN`** repeatedly to cycle all five eye
   modes (`Open`, `Half`, `Closed`, `Wink`, `Auto`) and confirm each renders
   the matching eye overlay.
4. Press **`A`** repeatedly to cycle all four mouth modes (`Smile+T`,
   `Closed`, `Smile`, `Talk`), verifying talking stops in `Closed` and resumes
   in `Talk`.
5. Press **`SELECT`** twice to toggle horizontal flip (`Flipped` / `Normal`),
   press **`RIGHT`** (`+1`), **`R`** (`+10`), **`LEFT`** (`-1`), **`L`**
   (`-10`), and wrap backward past the first portrait to confirm only valid
   full portraits are listed (class cards skipped).
6. Press **`B`** to exit Face Viewer back to Hub Page 2, then press **`B`**
   again to close the hub and confirm clean screen restoration and zero SRAM
   writes.
7. Run the matching `MODERN_CONFIG=release` check to confirm all Face Viewer
   helpers and `gDebugToolsFaceViewerProbe` are omitted.

### Expected result

- `Face Viewer` opens cleanly with all 115 valid full portraits discoverable
  from `portrait_data[]` (`gPortraitDataCount`), defaulting to Portrait ID 2
  (`FID_EIRIKA`).
- `Talk` updates GBA OBJ VRAM mouth tiles (`0x060163A0` / `0x060167A0`) live
  across frames; `Closed` freezes mouth VRAM completely.
- `Open`, `Half`, `Closed`, and `Wink` produce four distinct rendered 96×80
  portrait regions; `START` triggers a live blink cycle; `SELECT` flips the
  rendered portrait horizontally; `LEFT`/`RIGHT` and `L`/`R` switch portraits
  with modulo wraparound.
- Closing with `B` destroys `FaceProc`, restores `PAL_OBJ(8)` byte-for-byte
  and `dispcnt.obj_on`/`obj1dMap`, reopens Hub Page 2 cleanly, and leaves
  SRAM 100% unchanged.

### Negative control

- Class cards (`img == NULL`) and incomplete portrait rows (`pal == NULL` or
  `imgMouth == NULL`) are excluded from enumeration; an empty portrait table
  fails closed with `MENU_ACT_SND6B`.
- `MODERN_CONFIG=release` (`FE8_EXPANSION_DEBUGTOOLS_ENABLED=0`) physically
  omits `gDebugToolsFaceViewerProbe` and all `DebugToolsFace_*` helpers;
  `FE8_ARCHIVAL_BUILD` emits zero symbols from `src/debugtools_face.c`.

### Interactions and save compatibility

Depends on `src/debugtools_registry.c`, `src/portrait_data.c`
(`gPortraitDataCount`), `src/face.c` (`StartFace`/`FaceMouth`/`FaceBlink`),
and `#634`'s unified debug EWRAM reclamation. Modal state fits inside
`struct DebugToolsFaceViewerProc` (`<= sizeof(struct Proc)`), keeping
Restoration of Grado `primary` unified debug within EWRAM (+284 B free).
Conflicts: none. Zero save-format, compatibility-epoch, or SRAM impact.

### Automation

- `python3 -m unittest tools/gba-playtest/tests/test_debugtools_face.py -v` —
  host C execution of real `src/debugtools_face.c` (filtering, stepping,
  display bits, modal controls, `PAL_OBJ(8)`/`dispcnt` restore, forced cleanup,
  empty-table fail-closed, release/archival omission).
- `make expansion-modern-debugtools-face-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  — live headless libmGBA target-ROM proof of OBJ VRAM mouth animation,
  distinct eye-mode regions, `START` blink, flip, stepping, `PAL_OBJ(8)`
  restore, and unchanged SRAM.
- `make expansion-modern-debugtools-face-check MODERN_CONFIG=release MODERN_ABI=aapcs`
  — compiled-out release negative control.

No manual-only visual, audio, or UX criterion remains unresolved.

### Cleanup and limitations

Close Face Viewer and the Debug-Tools hub with `B`; discard temporary check
artifacts under `build/`. Class cards without full 96×80 portrait sheets are
intentionally skipped.

## TC-DEBUGTOOLS-WIN-CHAPTER-001: One-click chapter victory from Map Menu and Debug Tools Hub

- **Feature / originating issue:** `debug-tools` /
  [issue #714](https://github.com/laqieer/fireemblem8-expansion/issues/714).
- **Supported configuration or artifact:** modern AAPCS debug source build
  (`MODERN_CONFIG=debug`, `MODERN_ABI=aapcs`, both default and project builds
  such as Restoration of Grado `primary` unified debug); matching modern AAPCS
  release build (`MODERN_CONFIG=release`) is the compiled-out negative control.
- **Prerequisites and clean starting state:** clean checkout with the modern
  `arm-none-eabi` toolchain, host C compiler, and libmGBA; start from blank or
  deterministic SRAM and reset between runs.

### Actions

1. Boot the modern debug ROM into an active battle map Player Phase (e.g.,
   Chapter 2 via Fast Boot).
2. Move the cursor to an empty tile, press **`A`** to open the Map Menu, step
   down past `Suspend` to highlight **`Clear`** (`过关` / `クリア`, directly
   above `End`), press **`R`** to open its localized Help Box, press **`B`**
   to close the Help Box, then press **`A`** on `Clear`.
3. Observe the Map Menu close cleanly, `EVFLAG_WIN` become set, and the
   chapter's real `endingSceneEvents` play out through `CallEndEvent()` into
   the post-chapter transition.
4. From a fresh battle map Player Phase, press **`SELECT + R`** to open the
   Debug Tools Hub, press **`R`** to switch to Page 2, highlight Built-in
   Action #13 (**`Clear Chapter`** / `直接过关` / `章クリア`), and press **`A`**
   to close the hub cleanly and trigger the same real ending event.
5. On Title Screen and Prep Screen (`AtMenu` and View-Map), open the Debug
   Tools Hub Page 2 and confirm Action #13 is grayed out (`MENU_DISABLED`) and
   rejects **`A`** without setting `EVFLAG_WIN` or calling `CallEndEvent()`.
6. Run the matching `MODERN_CONFIG=release` check to confirm zero
   `WinChapter` / `ChapterVictory` / `gDebugToolsWinChapterProbe` symbols and
   vanilla 324-byte `gMapMenuItems`.

### Expected result

- Both the Map Menu `Clear` entry and Debug Hub Action #13 set `EVFLAG_WIN`
  and `EVFLAG_HIDE_BLINKING_ICON`, invoke optional weak project hook
  `DebugTools_PrepareChapterVictory(chapterIndex)` (which prepares Restoration
  of Grado CH-11/CH-15 escort preconditions), call `CallEndEvent()`, and
  transition cleanly out of the battle map through the chapter's real ending
  cutscene.
- `gDebugToolsWinChapterProbe` records exact `triggerCount`,
  `lastChapterIndex`, `lastBattleMapKind`, and `lastTriggerOrigin`
  (`MAP_MENU=1`, `HUB=2`).
- Map Menu `Clear` automatically yields (`MENU_NOTSHOWN`) when other visible
  Map Menu rows already fill the 9-row / 20-tile GBA vertical cap (e.g.,
  Skirmish or Dungeon with Danger + Charge + Guide all visible), preserving
  `TC-MAP-MENU-168` vertical bounds while leaving Hub Action #13 accessible.

### Negative control

- Disabled/rejected on Title Screen, Prep Screen (`BM_FLAG_PREPSCREEN`), Link
  Arena (`BM_FLAG_LINKARENA`), non-blue phases, active events
  (`EventEngineExists()`), missing `gProc_BMapMain`/`gProcScr_PlayerPhase`, or
  non-skirmish chapters lacking `endingSceneEvents`.
- `MODERN_CONFIG=release` (`FE8_EXPANSION_DEBUGTOOLS_ENABLED=0`) and
  `FE8_ARCHIVAL_BUILD` physically omit `src/debugtools_win.c`, Map Menu debug
  callbacks, and `debug_only` message IDs 175–177 with zero release/archival
  byte impact.

### Interactions and save compatibility

Depends on `src/debugtools_registry.c`, `src/debugtools_diagnostics.c`,
`src/bmmenu.c`, `src/menu_def.c`, `src/eventinfo.c` (`CallEndEvent`), and
`#634`'s unified debug build. Compatible with `EXPANSION_DANGER_OVERLAY_MENU`,
`EXPANSION_BLUE_PHASE_DELEGATE`, and Restoration of Grado `primary` 3-locale
unified debug (+220 B free EWRAM). Conflicts: none. Zero save-format,
compatibility-epoch, or release-ROM impact.

### Automation

- `python3 -m unittest tools.gba-playtest.tests.test_debugtools_win -v` — host
  C verification of eligibility/rejection guards, `EVFLAG_WIN` +
  `CallEndEvent()`, strong `DebugTools_PrepareChapterVictory` override,
  9-row Map Menu cap yield, Hub Action #13 registration, and release omission.
- `make expansion-modern-debugtools-win-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  — live headless libmGBA target-ROM proof of Map Menu `Clear` (with `R` Help
  Box), Title Screen and Prep Screen (`AtMenu` + View-Map) disabled controls,
  and Hub Action #13 clearing Chapter 2 through its real `EventScr_Ch2_EndingScene`.
- `make expansion-modern-debugtools-win-check MODERN_CONFIG=release MODERN_ABI=aapcs`
  — compiled-out release negative control.

No manual-only visual, audio, or UX criterion remains unresolved.

### Cleanup and limitations

Reset or close the emulator after verifying the ending sequence and discard
temporary artifacts under `build/`. On 9-row Skirmish/Dungeon Map Menus with
both Danger and Charge active, use Debug Hub Page 2 Action #13 (`SELECT+R`).
