# Optional gameplay feature cases

These procedures cover the shipped, default-off gameplay modules from issues
[#6](https://github.com/laqieer/fireemblem8-expansion/issues/6),
[#34](https://github.com/laqieer/fireemblem8-expansion/issues/34), and
[#42](https://github.com/laqieer/fireemblem8-expansion/issues/42). They use
the supported modern AAPCS source builds only. A case that uses a host driver
does so because the framework deliberately ships no campaign-specific event,
unit, spell, or test chapter to expose that public seam.

## TC-GAMEPLAY-001: Mechanics registry applies ordered, bounded hooks

- **Feature / originating issue:** `mechanics-hook-registry` /
  [#6](https://github.com/laqieer/fireemblem8-expansion/issues/6).
- **Supported configuration or artifact:** modern AAPCS release starter profile:
  `EXPANSION_MECHANICS_HOOKS=1`, `EXPANSION_MECHANICS_SAMPLE=1`; the mapped
  gate also compares it with the flags-off default ROM.
- **Prerequisites and clean starting state:** start at the repository root.
  Remove any generated `config.autotools.mk` overrides or use only the
  command-line profile below.

### Actions

1. Run
   `python3 -m unittest discover -s tools/gba-playtest/tests -p "test_expansion_mechanics.py" -v`.
2. Run `make expansion-modern-starter-hook-check MODERN_CONFIG=release MODERN_ABI=aapcs`.
3. For the dependency negative, run
   `make -n expansion-modern-rom EXPANSION_MECHANICS_HOOKS=0 EXPANSION_MECHANICS_SAMPLE=1`
   and retain the nonzero configuration error.

### Expected result

The host test registers callbacks in append order, reports the distinct
duplicate/length/capacity/reentrancy errors without changing the table, accepts
exactly eight entries, and refuses the ninth. The release gate records one
successful built-in registration, two applies, and a bounded `+1` defence delta in the real
Prologue bout. The invalid sample-without-hooks profile fails before compiling.

### Negative control

The same host suite compiles the flags-off implementation: every public API is
disabled or inert and its diagnostic probe stays all-zero. The release gate
replays the same bout on the default ROM with all hook counters zero and the
same HP transition, so no default battle-stat behavior changes.

### Interactions and save compatibility

The sample and starter content both require this registry; the danger overlay,
casual mode, and AoE reference do not. Registration order is the only hook
ordering contract. This flag changes the diagnostic config fingerprint only:
it adds no save field, layout change, or compatibility-epoch change.

### Automation

- `python3 -m unittest discover -s tools/gba-playtest/tests -p "test_expansion_mechanics.py" -v`
  — `tools/gba-playtest/tests/test_expansion_mechanics.py`.
- `make expansion-modern-starter-hook-check MODERN_CONFIG=release MODERN_ABI=aapcs`
  — `tools/gba-playtest/scenarios/starter-hook-clean-modern-release.json`.
- `python3 -m unittest scripts.modernize.tests.test_expansion_config -v`
  — `scripts/modernize/tests/test_expansion_config.py`.

### Cleanup and limitations

Use `make clean_fast` only if build artifacts must be removed. This is a
battle-stat seam, not a skill/content catalog; it creates no menu, save option,
or campaign mechanic beyond the selected callbacks.

## TC-GAMEPLAY-002: Full-HP Guard grants exactly one bounded defence

- **Feature / originating issue:** `full-hp-guard-sample` /
  [#6](https://github.com/laqieer/fireemblem8-expansion/issues/6).
- **Supported configuration or artifact:** modern AAPCS release starter profile:
  `EXPANSION_MECHANICS_HOOKS=1` and `EXPANSION_MECHANICS_SAMPLE=1`.
- **Prerequisites and clean starting state:** repository root; no save or
  savestate is used by the host check or clean-boot ROM scenario.

### Actions

1. Run
   `python3 -m unittest discover -s tools/gba-playtest/tests -p "test_expansion_mechanics.py" -v`.
   This single discovery run executes both
   `MechanicsRegistryHostTests.test_sample_exact_effect_and_clamp` for the
   enabled sample and
   `MechanicsRegistryHostTests.test_disabled_path_is_inert_and_probe_stays_zero`
   for the disabled path; retain both named assertions in its output.
2. Run `make expansion-modern-starter-hook-check MODERN_CONFIG=release MODERN_ABI=aapcs`.
3. Confirm the step 1 invocation also passes its disabled-registry assertions; it
   builds the disabled driver with no mechanics defines and verifies the probe is inert.

### Expected result

At full HP the sample adds exactly `+1` to `battleDefense`; below full HP it
adds `+0`; its `99` defence cap prevents an unbounded result. The real Prologue scenario
observes the same `+1` delta during a computed battle, so forecast and combat
share the single `ComputeBattleUnitStats()` seam.

### Negative control

With hooks/sample disabled, the sample is not registered, no defence changes,
and every hook-probe field remains zero. `EXPANSION_MECHANICS_SAMPLE=1` without
hooks is a configuration and C preprocessor error, never an implicit enable.

### Interactions and save compatibility

Starter content may register a separate `+5` avoid callback through the same
registry; it does not alter this sample's defence semantics. No save state,
save layout, migration, or `EXPANSION_SAVE_COMPAT_EPOCH` changes.

### Automation

- `python3 -m unittest discover -s tools/gba-playtest/tests -p "test_expansion_mechanics.py" -v`
  — `tools/gba-playtest/tests/test_expansion_mechanics.py`.
- `make expansion-modern-starter-hook-check MODERN_CONFIG=release MODERN_ABI=aapcs`
  — `tools/gba-playtest/fingerprints/starter-hook-clean-modern-release.json`.

### Cleanup and limitations

The optional sample is intentionally content-free and has no player-facing
toggle. Resetting means rebuilding without the two flags; it is not a
replacement for a downstream ruleset's mechanics.

## TC-GAMEPLAY-003: Danger menu toggles and safely returns to the map

- **Feature / originating issue:** `danger-overlay-menu` /
  [#6](https://github.com/laqieer/fireemblem8-expansion/issues/6).
- **Supported configuration or artifact:** modern AAPCS debug or release
  starter QoL profile, `EXPANSION_DANGER_OVERLAY_MENU=1`; the gate compares
  the matching default-disabled ROM.
- **Prerequisites and clean starting state:** repository root with libmGBA
  available for the runtime gate. The scenario starts a new Normal game from a
  clean boot and reaches Prologue player phase without a save fixture.

### Actions

1. Run
   `python3 -m unittest discover -s tools/gba-playtest/tests -p "test_expansion_danger_overlay.py" -v`.
2. Run `make expansion-modern-starter-qol-check MODERN_CONFIG=debug MODERN_ABI=aapcs`.
3. On the enabled ROM, open the map menu at Prologue player phase, select
   **Danger**, press `B` to return, and repeat once; move the cursor
   after each return.

### Expected result

The enabled menu has exactly one additional **Danger** command. Each
selection displays exactly `39` nonzero danger-range tiles, sets the active
range display, and each `B` cancel clears it and returns control to the
interactive map. The scenario records menu/display and cancel counters
`0 -> 1 -> 2`, range-active `1 -> 0` twice, and successful cursor movement.

### Negative control

The default ROM has no added menu item; its compiled table remains vanilla and
the same clean route leaves every danger-overlay probe field zero. No saved
option bit or automatic fallback enables the command.

### Interactions and save compatibility

The overlay is independent of mechanics, starter content, casual mode, and
AoE. It reuses the vanilla danger-zone path rather than range math or a second
router. It changes only config identity; it writes no save bytes.

### Automation

- `python3 -m unittest discover -s tools/gba-playtest/tests -p "test_expansion_danger_overlay.py" -v`
  — `tools/gba-playtest/tests/test_expansion_danger_overlay.py`.
- `make expansion-modern-starter-qol-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  — `tools/gba-playtest/scenarios/starter-danger-overlay-modern-debug.json`.
- `make expansion-modern-starter-qol-check MODERN_CONFIG=release MODERN_ABI=aapcs`
  — `tools/gba-playtest/scenarios/starter-danger-overlay-modern-release.json`.

### Cleanup and limitations

Exit the map menu with `B`; no scenario save is created. The visual tile
overlay is automated through semantic range counters, not screenshots; no
additional threat UI, persisted preference, or AI behavior is shipped.

## TC-MAP-MENU-168: Optional map-menu presentation and help regression

- **Feature / originating issue:** `optional-gameplay-combinations` /
  [#168](https://github.com/laqieer/fireemblem8-expansion/issues/168), covering
  the optional commands from [#6](https://github.com/laqieer/fireemblem8-expansion/issues/6)
  and [#87](https://github.com/laqieer/fireemblem8-expansion/issues/87).
- **Classification:** confirmed medium-severity UI regression. The commands
  remain selectable and the table remains within capacity, but the reported
  all-locales/all-features release visibly truncates the literal Threat Range,
  clips Charge
  help, omits Danger help/localization, misaligns both optional rows, and puts
  End before optional commands. A subsequent review found that the supported
  nine-row skirmish/dungeon combinations also placed End's second text tile
  on off-screen row 20 and extended the frame below the 160-pixel display.
- **Supported configuration or artifact:** modern release AAPCS
  `expansion-modern-all-locales-all-features` with
  `EXPANSION_DANGER_OVERLAY_MENU=1`,
  `EXPANSION_BLUE_PHASE_DELEGATE=1`, and all seven production locales
  (`en`, `ja`, `zh-Hans`, `fr`, `de`, `es`, `it`). Host controls also cover
  neither feature, Danger only, Charge only, and the nine-row
  skirmish/dungeon availability combinations.
- **Prerequisites and clean starting state:** repository root with the modern
  toolchain and libmGBA; no pre-existing or manually supplied save or savestate
  is required. The named release starts from blank SRAM and selects English;
  the Charge debug fixture reaches an interactive blue phase with at least one
  eligible unmoved blue unit. The nine-row target generates its disposable,
  ignored `debugtools-current.sav` fixture and uses the debug chapter/skirmish
  selector to reach an unlocked-Guide skirmish.

### Actions

1. Run the focused optional-map-menu host test.
2. Build and run the named all-locales/all-features release Danger menu/help
   scenario, the nine-row skirmish presentation scenario, and the existing
   enabled Charge debug scenario.
3. Open the map menu on an empty tile, inspect the first two rows and final
   row, press `R` on localized Danger and Charge in their respective runtime
   fixtures, then close help.
4. Make all blue units ineligible or finish their actions and reopen the map
   menu.

### Expected result

Danger and Charge occupy the first two visible rows in that stable order;
End is the final visible command. Every production locale resolves a short,
nonempty label and complete help text through stable expansion message IDs.
Both labels begin at the same one-tile text inset as vanilla rows, remain
inside the six-tile text allocation, and occupy independent two-tile-high
rows. Helpbox sizing uses the resolved string rather than stale vanilla
message-buffer state, so every authored help line and box stays on-screen.
The named release checkpoints record the corrected Danger menu/help
framebuffers and leave the map interactive. In the unlocked-Guide skirmish,
all nine rows are present; the frame spans visible tile rows 0 through 19 and
End's two text tiles occupy rows 17 and 18. Native coverage applies the same
availability and geometry contract to a dungeon with Records. A whole-frame
hash and an independent bottom-band region hash pin the rendered skirmish
state. The Charge debug checkpoint records its complete help before delegating
five eligible actors and restoring `PLAYER` on the next blue phase.

Charge remains intentionally conditional: it is shown only while the ordinary
map menu owns the sole game lock in a live blue `PLAYER` phase, with no event,
fade, camera move, blocking player action, computer/berserk phase, prior
delegation, controller failure, or pending delegate marker, and while at least
one blue unit passes the shared AI eligibility predicate. When that exact
predicate fails, Charge is absent while Danger may remain; restoring it makes
Charge reappear without rebuilding or changing locale.

### Negative controls

With both options disabled, the compiled table has the original eight row
definitions and no expansion label/help references. Danger-only and
Charge-only profiles each add exactly one first row while keeping End last.
Locked-Guide skirmishes and story maps stay at eight or fewer visible rows and
retain vanilla top tile 2 rather than being shifted unnecessarily. Invalid
Charge states return the documented typed availability reason and cannot
start delegation; disabled builds retain the existing configuration identity
and save behavior.

### Dependencies, conflicts, and compatibility

Danger depends only on the existing vanilla danger-zone path. Charge depends
on issue #85's transient controller and shared eligibility predicate.
Localization uses the existing expansion registry/resolver; the shared map
menu has 10 definitions and at most nine simultaneously visible rows with
both options enabled. There are no known feature conflicts; a downstream
additional row must still make an explicit capacity, geometry, and scrolling
choice. No save field, preference layout, epoch, migration, generated game
data, EWRAM/IWRAM allocation, or archival-lane behavior changes.

### Automation

- `python3 -m unittest tools.gba-playtest.tests.test_map_menu_presentation -v`
  — semantic compiled-table order/composition, all-locale resolver and pixel
  bounds, help IDs/content/sizing, nine-row skirmish/dungeon availability and
  bounded frame/text geometry, shorter/story negative controls, and the
  documented fixture's non-executing Make cleanup plan. The cleanup check
  recognizes literal `rm` commands and fails closed on unsupported shell
  syntax; it does not run cleanup recipes or prove actual deletion. Make still
  evaluates configuration while parsing, including its existing shell commands;
  this probe does not isolate untrusted Makefiles.
- `python3 -m unittest tools.gba-playtest.tests.test_expansion_blue_phase_delegate -v`
  — the exact typed Charge visibility predicate, eligible/ineligible unit
  matrix, menu capacity, and enabled/disabled linkage.
- `make expansion-modern-map-menu-presentation-check`
  — named all-locales/all-features release build plus deterministic libmGBA
  Danger menu/help framebuffer and interactive-state scenario, with a focused
  debug skirmish profile proving the nine-row frame and End row stay on-screen.
- `make expansion-modern-blue-phase-delegate-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  — eligible-unit Charge menu/help framebuffer, one-phase delegation, and
  restored-player runtime scenario.

### Cleanup and limitations

The nine-row runtime creates
`build/expansion-modern-map-menu-nine-row/debug/aapcs/map-menu-presentation-check/debugtools-current.sav`
as disposable, ignored build output. It is neither persistent input nor
committed evidence; `make clean_fast` removes it with the registered
`build/expansion-modern-map-menu-nine-row` target directory. The harness does
not emit screenshot files, so its deterministic whole-frame and bottom-band
hashes supplement the semantic assertions. The case does not change Charge
into an always-visible or persistent army-control setting.

## TC-GAMEPLAY-004: Starter Sample Charm composes generated data and hooks

- **Feature / originating issue:** `starter-generated-content` /
  [#6](https://github.com/laqieer/fireemblem8-expansion/issues/6).
- **Supported configuration or artifact:** modern AAPCS debug content profile:
  `FE8_ITEM_ID_CAP=0xCE`, `EXPANSION_STARTER_CONTENT=1`, and
  `EXPANSION_MECHANICS_HOOKS=1`; the mapped item gate additionally enables the
  sample for its independent control.
- **Prerequisites and clean starting state:** repository root; generated
  content remains under ignored `build/generated/`, never in committed source.

### Actions

1. Run
   `FE8_ITEM_ID_CAP=0xCE EXPANSION_STARTER_CONTENT=1 make generated-data-content-text`,
   then run
   `FE8_ITEM_ID_CAP=0xCE FE8_EXPANSION_ITEMTEST=1 make VPATH=build/generated/data expansion-modern-itemexpansion-check MODERN_CONFIG=debug MODERN_ABI=aapcs EXPANSION_STARTER_CONTENT=1 EXPANSION_MECHANICS_HOOKS=1 EXPANSION_MECHANICS_SAMPLE=1`.
2. Run
   `python3 -m unittest discover -s tools/gba-playtest/tests -p "test_expansion_starter_content.py" -v`.
3. Run each dependency negative and retain its failure:
   `make -n expansion-modern-rom EXPANSION_STARTER_CONTENT=1` and
   `make -n expansion-modern-rom EXPANSION_STARTER_CONTENT=1 EXPANSION_MECHANICS_HOOKS=1 FE8_ITEM_ID_CAP=0xCD`.

### Expected result

The generated record is `ITEM_EXPANSION_CE`, named **Sample Charm**, with icon
`222`, `3` uses, and runtime item halfword `0x03CE`. The debug gate verifies
the inventory/event/UI/name path plus game-save and suspend round trips. Its
bearer gets exactly `+5` avoid, while a deployed control unit with no charm
gets `+0`; Full-HP Guard remains a separate `+1` defence effect.

### Negative control

The content-disabled starter artifact has only the sample registration; it
contains no content callback, name accessor, authored name, or expanded item
table. Missing hooks and a cap below `0xCE` both fail explicitly before a
success-shaped build; an expanded cap without content remains valid.

### Interactions and save compatibility

Content requires mechanics hooks and the active item cap; it does not require
the sample, danger overlay, casual mode, AoE, localization, or debug tools.
The item uses existing item fields and the existing game/suspend serializers:
there is no save layout or epoch change. The feature flag changes only the
diagnostic config fingerprint.

### Automation

- `python3 -m unittest discover -s tools/gba-playtest/tests -p "test_expansion_starter_content.py" -v`
  — `tools/gba-playtest/tests/test_expansion_starter_content.py`.
- `FE8_ITEM_ID_CAP=0xCE EXPANSION_STARTER_CONTENT=1 make generated-data-content-text`
  followed by
  `FE8_ITEM_ID_CAP=0xCE FE8_EXPANSION_ITEMTEST=1 make VPATH=build/generated/data expansion-modern-itemexpansion-check MODERN_CONFIG=debug MODERN_ABI=aapcs EXPANSION_STARTER_CONTENT=1 EXPANSION_MECHANICS_HOOKS=1 EXPANSION_MECHANICS_SAMPLE=1`
  — `tools/gba-playtest/run_item_expansion_checks.py`.
- `make expansion-modern-starter-hook-check MODERN_CONFIG=release MODERN_ABI=aapcs`
  — `tools/gba-playtest/scenarios/starter-hook-clean-modern-release.json` and
  `tools/gba-playtest/fingerprints/starter-hook-clean-modern-release.json`.

### Cleanup and limitations

Run `make clean_fast` if generated build output must be removed. The content
text header is build-local; the explicit generation and `VPATH` above make the
bare generated-header dependency resolvable from a clean checkout. The name is
shown through the typed production name path; description/help text remains
intentionally unset, and this single example is not a content pack.

## TC-PLAYTEST-CAP-DIAGNOSTIC-001: Starter content invalid-cap diagnostic remains actionable

- **Feature / originating issue:** `starter-generated-content` /
  [#454](https://github.com/laqieer/fireemblem8-expansion/issues/454) (part of
  [#400](https://github.com/laqieer/fireemblem8-expansion/issues/400) and
  [#391](https://github.com/laqieer/fireemblem8-expansion/issues/391); preserves
  [#6](https://github.com/laqieer/fireemblem8-expansion/issues/6) and
  [#158](https://github.com/laqieer/fireemblem8-expansion/issues/158) /
  [`TC-TEST-QUALITY-001`](foundation.md#tc-test-quality-001-meaningful-test-evidence-policy-rejects-semantic-mutations)).
- **Supported configuration or artifact:** clean source checkout with Python 3,
  `arm-none-eabi-gcc`, and the repository's generated-data dependencies; also
  host-only discovery (`GBA_PLAYTEST_HOST_ONLY=1`).
- **Prerequisites and clean starting state:** repository root with no modified
  source files; no ROM, emulator, save, or savestate is required.

### Actions

1. Run the focused compile-time dependency suite with a real ARM compiler:
   `PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests python3 -m unittest -v test_expansion_starter_content.CompileTimeDependencyTests`.
2. Repeat the same command with `GBA_PLAYTEST_HOST_ONLY=1`.
3. Verify the `#158` / `TC-TEST-QUALITY-001` evidence mapping stays intact:
   `PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests python3 -m unittest -v test_expansion_starter_content.TestQualityAuditMappingTests`.
4. Reproduce the disposable mocked-`_compile` diagnostic controls directly
   against the retained `test_content_at_default_cap_fails` method without
   reintroducing a committed mock-only helper test:

   ```sh
   PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests python3 -c '
   import unittest
   from unittest import mock
   import test_expansion_starter_content as m

   def run_with(rc, out):
       with mock.patch.object(m.CompileTimeDependencyTests, "_compile", return_value=(rc, out)):
           res = unittest.TestResult()
           m.CompileTimeDependencyTests("test_content_at_default_cap_fails").run(res)
           return res.wasSuccessful()

   assert not run_with(1, "error: expanded item cap")
   assert not run_with(1, "error: FE8_ITEM_ID_CAP=0xCE")
   assert not run_with(0, "error: expanded item cap FE8_ITEM_ID_CAP=0xCE")
   assert run_with(1, "error:  expanded item cap\n  FE8_ITEM_ID_CAP=0xCE ")
   print("OK: all 4 diagnostic controls verified")
   '
   ```

### Expected result

When `arm-none-eabi-gcc` (`ARM_CC`) is available on `PATH`,
`CompileTimeDependencyTests` runs four real ARM-compiler tests and passes both
normally and under `GBA_PLAYTEST_HOST_ONLY=1`: `test_content_at_default_cap_fails`
compiles `src/expansion_starter_content.c` at the default item cap and confirms
a nonzero exit whose diagnostic names both `expanded item cap` and
`FE8_ITEM_ID_CAP=0xCE`; `test_content_without_hooks_fails` fails with
`FE8_EXPANSION_MECHANICS_HOOKS=1`; and both `test_full_content_profile_compiles`
and `test_default_build_compiles` compile cleanly. When `ARM_CC` is unavailable
(including the Build host-only job), `CompileTimeDependencyTests` skips cleanly
without claiming compile coverage. `TestQualityAuditMappingTests`
verifies all 18 `#158` audit records map to executable evidence, including
`SourceHygieneTests.test_cap_dependency_error_stays_actionable` ->
`CompileTimeDependencyTests.test_content_at_default_cap_fails`. Step 4 exits 0
and confirms the extra-whitespace diagnostic control passes while all three
invalid-diagnostic controls fail the retained method.

### Negative control

The committed automated negative control is `test_content_at_default_cap_fails`,
which compiles `src/expansion_starter_content.c` at the default item cap
(`0xCD`) and asserts a failing compiler exit with both required phrases. The
step 4 command additionally verifies on demand that the retained method rejects:
- a generic-only diagnostic (`error: expanded item cap`),
- a diagnostic naming only `FE8_ITEM_ID_CAP=0xCE` without `expanded item cap`,
  and
- a successful exit (`returncode == 0`) even when both required phrases appear.

### Interactions and save compatibility

Preserves `starter-generated-content` (`TC-GAMEPLAY-004`), `typed-id-item-cap`
(`TC-CORE-005`), and the `#158` / `TC-TEST-QUALITY-001` audit mapping without
altering starter hooks, generated data, localization, Build host discovery, or
save layout/epoch. No gameplay, config, save, locale, generated-data, ROM/RAM,
or archival behavior changes are intended.

### Automation

- `PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests python3 -m unittest -v test_expansion_starter_content.CompileTimeDependencyTests`
  — `tools/gba-playtest/tests/test_expansion_starter_content.py`.
- `GBA_PLAYTEST_HOST_ONLY=1 PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests python3 -m unittest -v test_expansion_starter_content.CompileTimeDependencyTests`
  — `tools/gba-playtest/tests/test_expansion_starter_content.py`.
- `PYTHONPATH=tools/gba-playtest:tools/gba-playtest/tests python3 -m unittest -v test_expansion_starter_content.TestQualityAuditMappingTests`
  — `tools/gba-playtest/tests/test_expansion_starter_content.py`.

### Cleanup and limitations

Remove only temporary test artifacts after running disposable controls; the
focused unittest commands clean up their own temporary directories. When
`arm-none-eabi-gcc` is absent (for example in the Build host-only job),
`CompileTimeDependencyTests` skips via its `ARM_CC` guard, so removing the
helper-only method claims no CI speedup and real compile verification requires
an ARM compiler. Build host discovery and all normal candidate/master gates
remain required.

## TC-GAMEPLAY-005: Casual defeat restores ordinary player defeats only

- **Feature / originating issue:** `casual-defeat-policy` /
  [#34](https://github.com/laqieer/fireemblem8-expansion/issues/34).
- **Supported configuration or artifact:** modern AAPCS profile
  `EXPANSION_CASUAL_MODE=1`, configured with
  `./configure --enable-casual-mode && make`; the default profile is
  `EXPANSION_CASUAL_MODE=0`.
- **Prerequisites and clean starting state:** repository root and a host C
  compiler. The executable host driver constructs only ordinary unit state; no
  campaign-specific death event, save file, or savestate is added.

### Actions

1. Run
   `python3 -m unittest discover -s tools/gba-playtest/tests -p "test_expansion_casual_mode.py" -v`.
2. Run `python3 -m unittest scripts.modernize.tests.test_issue34_35_resolvers.CasualModeContractTests -v`.
3. Run
   `python3 scripts/modernize/expansion_config.py resolve --config debug --abi aapcs --rom-size 16M --casual-mode 0`
   and repeat with `--casual-mode 1`; then run it with `--casual-mode 2` and
   retain the failure.

### Expected result

With casual mode enabled, ordinary blue-unit combat and arena defeats set the
existing marker; chapter-boundary restoration clears that marker and
`US_DEAD` while preserving unrelated state. Unknown defeat kinds, non-player
units, and explicitly unavailable units are not marked. The source contract
also proves scripted-death and hazard paths never call the marker seam, so
their direct `UnitKill` behavior remains permanent.

### Negative control

With the default flag, marking and restoration are no-ops: ordinary permadeath
and an already serialized marker remain unchanged. Both casual profiles
serialize the marker through normal game and suspend paths; a disabled profile
does not activate an existing marker.

### Interactions and save compatibility

Casual mode is independent of the starter, danger, and AoE flags. Alternate
restoration policies do not stack with it. It uses existing packed unit state
and suspend state; there is no new field, layout migration, or compatibility
epoch bump, although the flag changes the diagnostic fingerprint.

### Automation

- `python3 -m unittest discover -s tools/gba-playtest/tests -p "test_expansion_casual_mode.py" -v`
  — `tools/gba-playtest/tests/test_expansion_casual_mode.py`.
- `python3 -m unittest scripts.modernize.tests.test_issue34_35_resolvers.CasualModeContractTests -v`
  — `scripts/modernize/tests/test_issue34_35_resolvers.py`.
- `python3 scripts/modernize/expansion_config.py resolve --config debug --abi aapcs --rom-size 16M --casual-mode 1`
  — `scripts/modernize/expansion_config.py`.

### Cleanup and limitations

Delete generated Autoconf state with `make distclean` only if it was created
for this case. The public policy has no campaign UI or runtime switch; the
host driver is the supported deterministic surface because the framework does
not ship a project-specific scripted-death chapter.

## TC-GAMEPLAY-006: Typed AoE reference heals bounded allied targets

- **Feature / originating issue:** `aoe-reference-module` /
  [#42](https://github.com/laqieer/fireemblem8-expansion/issues/42).
- **Supported configuration or artifact:** modern AAPCS debug or release
  profile `EXPANSION_AOE_REFERENCE=1`, built by the isolated
  `expansion-modern-aoe-check` target; the same target builds a forced
  `EXPANSION_AOE_REFERENCE=0` negative ROM.
- **Prerequisites and clean starting state:** repository root with libmGBA for
  the live gate. The reference probe starts at blue phase, restores its
  temporary HP/range/target-list state, and adds no item, AI route, or save.

### Actions

1. Run
   `python3 -m unittest discover -s tools/gba-playtest/tests -p "test_expansion_aoe.py" -v`.
2. Run `make expansion-modern-aoe-check MODERN_CONFIG=debug MODERN_ABI=aapcs`.
3. Repeat step 2 with `MODERN_CONFIG=release`.

### Expected result

The core uses a validated radius-2 diamond and deterministic target order,
healing damaged allies by exactly `3` HP. The target-capacity path refuses
execution when more than `16` targets match. The enabled ROM probe heals and
then restores two temporary units; it awards no EXP, starts no animation or
event, registers no item, and is never selected by AI.

### Negative control

The forced disabled ROM has no reference probe symbol or heal callback and the
public reference API is inert. Invalid reference values fail configuration;
the typed core and empty item-route seam remain independently available.

### Interactions and save compatibility

AoE is independent of every starter and casual flag and intentionally does not
reuse the battle-stat registry. Selection/execution is synchronous atomic
rebuild; no target, callback, pointer, or proc state is serialized, so there
is no save layout or epoch change.

### Automation

- `python3 -m unittest discover -s tools/gba-playtest/tests -p "test_expansion_aoe.py" -v`
  — `tools/gba-playtest/tests/test_expansion_aoe.py`.
- `make expansion-modern-aoe-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  — `tools/gba-playtest/run_aoe_checks.py`.
- `make expansion-modern-aoe-check MODERN_CONFIG=release MODERN_ABI=aapcs`
  — `tools/gba-playtest/run_aoe_checks.py`.

### Cleanup and limitations

The gate owns isolated enabled/disabled build roots; remove them with
`make clean_fast` if necessary. This is a reference module, not a spell or
item pack, and downstream routes must supply their own authored items and UI.

## TC-GAMEPLAY-007: Optional gameplay profiles compose without changing saves

- **Feature / originating issue:** `optional-gameplay-combinations` /
  [#55](https://github.com/laqieer/fireemblem8-expansion/issues/55).
- **Supported configuration or artifact:** modern AAPCS debug 16 MiB combined
  source profile: mechanics hooks/sample, danger overlay, starter content at
  item cap `0xCE`, casual mode, and AoE reference all enabled.
- **Prerequisites and clean starting state:** repository root; use a clean
  configuration or explicit command-line values so a prior Autoconf profile
  cannot obscure a dependency failure.

### Actions

1. Run
   `python3 scripts/modernize/expansion_config.py resolve --config debug --abi aapcs --rom-size 16M --mechanics-hooks 1 --mechanics-sample 1 --danger-overlay-menu 1 --starter-content 1 --item-id-cap 0xCE --casual-mode 1 --aoe-reference 1`.
2. Run `python3 -m unittest scripts.modernize.tests.test_expansion_config scripts.modernize.tests.test_issue34_35_resolvers -v`.
3. Run the individual starter runtime and AoE gates from cases
   `TC-GAMEPLAY-003` and `TC-GAMEPLAY-006`; rerun either with its feature
   disabled to exercise its independent negative ROM.

### Expected result

The resolver accepts the combined profile and produces a distinct diagnostic
fingerprint. Starter content and its sample coexist through the one registry;
danger, casual, and AoE remain independently selectable. Each mapped gate
retains its own enabled behavior and disabled/default negative rather than
normalizing a flag or requiring an unrelated feature.

### Negative control

The all-default `make expansion-modern-rom MODERN_CONFIG=debug MODERN_ABI=aapcs`
profile leaves every optional gameplay feature off. A sample without hooks,
content without hooks, content below cap `0xCE`, or any non-binary flag fails
before compilation; no combination silently enables a dependency.

### Interactions and save compatibility

The only dependencies are sample -> hooks and content -> hooks plus item cap.
All other pairs are explicitly independent; there are no feature conflicts.
Every flag changes the config fingerprint but none changes save structure,
`ExpansionSaveMeta`, packed-unit layout, or `EXPANSION_SAVE_COMPAT_EPOCH`.

### Automation

- `python3 -m unittest scripts.modernize.tests.test_expansion_config scripts.modernize.tests.test_issue34_35_resolvers -v`
  — `scripts/modernize/tests/test_expansion_config.py`.
- `make expansion-modern-starter-runtime-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  — `tools/gba-playtest/tests/test_starter_features_scenarios.py`.
- `make expansion-modern-aoe-check MODERN_CONFIG=debug MODERN_ABI=aapcs`
  — `tools/gba-playtest/run_aoe_checks.py`.

### Cleanup and limitations

Use `make clean_fast` to remove profile artifacts; use `make distclean` only
to remove generated Autoconf state. This case proves supported composition,
not an all-feature release artifact or a new complete-coverage catalog mode.

## TC-GRADO-BALANCE-001: Restoration of Grado Amelia viability, Duessel Jagen tuning, early funds, recruitment clarity, Support roster alignment, and 22-chapter difficulty balance

- **Feature / originating issue:** `grado-m9-economy-difficulty` /
  [#568](https://github.com/laqieer/fireemblem8-expansion/issues/568).
- **Supported configuration or artifact:** `FE8_PROJECT=restoration-of-grado`
  `FE8_PROJECT_PROFILE=primary` (en, ja, zh-Hans; default en; 32M; epoch 256);
  negative control `FE8_PROJECT=default`.
- **Prerequisites and clean starting state:** Repository root with Python 3,
  modern `arm-none-eabi` toolchain, and `libmGBA` for live ROM verification.

### Actions

1. Run
   `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_balance_supports -v`.
2. Run `examples/restoration-of-grado/m1/verify_m1_slice.py check-all`,
   `m2/verify_m2_slice.py check-all`, `m7/verify_m7_slice.py check-all`,
   `m9/verify_m9_slice.py check-anchors`, `m9/verify_m9_slice.py check-native`,
   `m9/verify_m9_slice.py check-m9-emulator`, and
   `m10/verify_m10_slice.py check-assets` / `check-native`.
3. Build and boot-verify the 32 MiB primary release ROM via
   `make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary -j$(nproc)`.

### Expected result

Amelia starts as a capable Lord (`HP=20, Str=7, Skl=7, Spd=8, Lck=8, Def=5,
Res=4, Con=7`, Lance rank `D`, growths `70/45/50/55/35/25/55`, carrying
`Slim Lance` + `Javelin` + `Vulnerary`), incurring 0 AS penalty with
`Slim Lance` and doubling and surviving CH-00 Easy enemies across 64 seeded
`Grado_LoadUnitWithDifficulty` runs in the native `src/bmbattle.c` evaluator
(with stale vanilla `+2` Chapter 5 bandit stats cleared from
`CHARACTER_BANDIT_CH5`). Against CH-02 Normal Throne Boss Drus (`HP=34`, Throne
`Def +3`, `+3 HP/turn` recovery), level-1 Amelia with `Heavy Spear` deals
`17 dmg` per hit (`AS 1` vs Drus `AS 5`) — so she cannot solo Drus unassisted
across enemy phases (Drus doubles and kills her on counter, and his `+3 HP`
throne recovery raises him to `20 HP > 17 dmg`), and instead executes a clean
0-damage lethal `Heavy Spear` finisher on CH-02's sole walkable range-1 throne
attack tile `(14,2)` in real assisted team sequences (such as Odo `Heavy Spear`
`18 dmg` at `(14,2)` -> Perrin at `(13,2)` legal adjacent `Trade` + mounted
`Rescue` (`Aid 15 >= Con 15`) vacating `(14,2)` -> Amelia steps onto `(14,2)`,
adjacent `Trade`s `Heavy Spear`, and finishes Drus same-phase; or 2 full PP+EP
cycles of Duessel `Steel Axe` chip at `(14,2)` executing `+6 HP` enemy-phase
throne recovery and 2 Drus `AI_A_03` stationary enemy-phase attacks/counters to
`12 HP` -> Turn-3 Duessel step-aside to `(13,2)` -> Amelia finishes on `(14,2)`).
Duessel functions as a true FE Jagen
(`HP=40, Str=12, Skl=12, Spd=7, Lck=8, Def=17, Res=10, Con=15`, slot 0
`Steel Sword` + `Steel Axe` + `Silver Lance` + `Vulnerary`), chipping standard
CH-00/CH-01 soldiers into `1..7 HP` kill range across 64 seeded `InitRN`
autolevel rolls (observing real FE8 `GetStatIncrease` randomized rounding, e.g.
`21..22 HP` on CH-00 Normal Lv3 Fighter) while taking `0` damage from early
soldiers and retaining emergency boss-killer weapons. CH-00 starts with
`1,500G` (`5,000G` available by CH-02 Armory). CH-02 supports dual-recruiter
Talk triggers (`Amelia` or `Duessel` -> `Odo`/`Perrin`) and CH-03 supports
recruiter-specific Talk branches (`Cormag` -> `SCN-CH03-TALK-KAHN` and `Amelia`
-> `SCN-CH03-TALK-KAHN.AMELIA` with `[FID_GradoKahn]`/`[FID_Amelia]`, never
`[FID_Cormag]`, even when Cormag is retired), accompanied by trilingual
in-chapter recruitment hints. All 26 playable `SupportData_*` tables in
`supports.json`, `characters.json`, `grado_support_tables.inc`, and the linked
32 MiB ROM ELF align field-for-field (`pSupportData` pointer, decoded partner
IDs, `supportExpBase`, `supportExpGrowth`, `supportCount`, zero-padding) to
Restoration of Grado's 26 playable characters with 44 reciprocal pairs and zero
vanilla non-Grado leaks. All 22 chapters scale monotonically
(`Easy < Normal < Hard`, Easy `-2` on bespoke Easy chapters `CH-00..CH-04` and
`-3` on `CH-05..CH-FINAL`) and pass all 20/20 M9 legal-turn clears.

### Negative control

Default vanilla FE8 (`src/data/characters.json`, `src/data/supports.json`)
remains untouched (vanilla Amelia keeps `HP=16, Str=4` and vanilla
`SupportData_Amelia` still lists `Franz`/`Neimi`/`Ewan`); unassisted level-1
Amelia vs full-HP Throne Drus fails in `BattleGenerateReal` (killed by Drus's
2 counters, and Drus's `+3 HP` throne heal survives a second 17-dmg hit); and
non-Amelia binary corruption negative controls (mutating `CHARACTER_DUESSEL`'s
`pSupportData` pointer, `SupportData_Cormag`'s partner byte, `SupportData_Knoll`
EXP/count fields, or a non-playable row's `pSupportData`) fail closed in the
full 26-owner linked-ROM audit.

### Interactions and save compatibility

Project-scoped under `examples/restoration-of-grado/`; preserves Grado schema
v1 at `EXPANSION_SAVE_COMPAT_EPOCH=256` with no save-format change and zero
vanilla FE8 modifications.

### Automation

- `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_balance_supports -v`
  — `scripts/localization/game_catalog/tests/test_grado_balance_supports.py`.
- `python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-native`
  — `examples/restoration-of-grado/m9/verify_m9_slice.py`.

### Cleanup and limitations

Disposable build artifacts stay under gitignored `build/`. Automated checks
establish exact combat math, binary ROM/ELF table integrity, 66-run difficulty
monotonicity, 20/20 legal-turn clearability, and live `libmGBA` execution;
subjective pacing feel remains supplementary human playtesting.

## TC-GRADO-ROSTER-BALANCE-001: Restoration of Grado 8 original characters stat, growth, rank, and role redesign

- **Feature / originating issue:** `grado-m9-economy-difficulty` /
  [#706](https://github.com/laqieer/fireemblem8-expansion/issues/706).
- **Supported configuration or artifact:**
  `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary` (`en`, `ja`,
  `zh-Hans`; default `en`; 32 MiB; save epoch `256`), plus negative control
  `FE8_PROJECT=default`.
- **Prerequisites and clean starting state:** repository root with Python 3,
  host C compiler, modern `arm-none-eabi` toolchain, and clean build output.

### Actions

1. Run
   `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_balance_supports -v`.
2. Run
   `python3 examples/restoration-of-grado/m1/verify_m1_slice.py check-roster`,
   `python3 examples/restoration-of-grado/m2/verify_m2_slice.py check-roster`,
   `python3 examples/restoration-of-grado/m3/verify_m3_slice.py check-roster`,
   `python3 examples/restoration-of-grado/m4/verify_m4_slice.py check-roster`,
   and `python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-native`.
3. Run `python3 -B -m unittest examples.restoration-of-grado.wiki.test_generate_wiki -v`
   and `python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate`.

### Expected result

All 8 original playable Grado characters (`Reva`, `Odo`, `Perrin`, `Rein`,
`Vera`, `Falk`, `Halric`, `Elna`) match their redesigned base stats, weapon
ranks, growth totals (`310%`–`330%`), join levels (`Halric` Lv 8, `Elna` Lv 8),
and join loadouts across `build_grado_characters.py`, `characters.json`,
`ch*_events.c`, compiled `gCharacterData[]`, and trilingual Wiki Expected
Average Stats pages (`en`, `ja`, `zh-Hans`):

- **Vera** (`CH-05` Lv 3 Mage F, `20/8/7/9/6/4/7` Con 6, Anima `C`, `Fire` +
  `Thunder`) incurs zero AS penalty with `Thunder`, doubles `CH-05` Arsonist
  Soldiers through real compiled `src/bmbattle.c`, deals `>= 11` single-hit
  `Fire` and `>= 14` single-hit `Thunder` damage, and caps Mag/Spd/Res at 20/20
  Sage F.
- **Halric** (`CH-08` Lv 8 Fighter, `34/14/9/10/6/8/2` Con 14, Axe `C`,
  `Iron Axe` + `Steel Axe` + `Hand Axe`) deals `>= 16` single-hit damage at
  `>= 75%` Hit against open-ground CH-08 foes, is never doubled by `CH-08` Salt
  Rebels, survives `>= 2` counter hits, and caps HP/Str at 20/20 Warrior.
- **Odo** (`CH-02` Lv 4 Armor Knight, `26/9/6/4/5/12/3` Con 15, Lance `C`,
  `55%` Def growth) and **Perrin** (`CH-02` Lv 3 Cavalier, `23/8/7/9/5/7/2`
  Con 10, Sword `D` / Lance `D`) preserve the legal CH-02 Heavy Spear + Rescue
  relay (`Perrin Aid 15 >= Odo Con 15`, Drus `34 -> 15 -> 0` same-phase KO with
  Odo surviving at `16 HP`).
- **Reva** (`21/7/8/8/5/5/2`), **Rein** (`21/7/7/12/6/5/2`, Aid `6 >= 5` for
  CH-04 civilians), **Falk** (`30/13/9/9/5/15/3`, higher base Def and Def
  growth than Cormag, `Steel Lance` + `Javelin`), and **Elna** (Lv 8,
  `24/10/9/11/10/5/13`, Staff `B` for immediate `Physic`/`Restore` utility)
  each hold a distinct, immediately viable battlefield role.

### Negative control

Default vanilla FE8 (`src/data/characters.json`) remains untouched (`Syrene`
stays `CLASS_FALCON_KNIGHT` with `12 Str`; `Garcia` stays Lv 4 with `8 Str`);
pre-redesign Vera (`3 Mag / 4 Skl / 5 Spd`, `Fire`) fails to double CH-05
Arsonists and deals `<= 8` single-hit damage in compiled `src/bmbattle.c`.

### Interactions and save compatibility

Project-scoped under `examples/restoration-of-grado/`; preserves Grado schema
v1 at `EXPANSION_SAVE_COMPAT_EPOCH=256`, zero EWRAM/IWRAM delta, zero new text
segments or CJK glyphs, and zero changes to `FE8_PROJECT=default`,
`FE8_PROJECT_PROFILE=reference`, or archival `fireemblem8.gba`.

### Automation

- `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_balance_supports -v`
  — `scripts/localization/game_catalog/tests/test_grado_balance_supports.py`.
- `python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-native`
  — `examples/restoration-of-grado/m9/test_m9_economy_difficulty.c`.
- `python3 -B -m unittest examples.restoration-of-grado.wiki.test_generate_wiki -v`
  — `examples/restoration-of-grado/wiki/test_generate_wiki.py`.

### Cleanup and limitations

Disposable build artifacts stay under gitignored `build/`. Automated host C
combat checks, roster checks, and trilingual Wiki validation cover all numeric
contracts; subjective playtest feel remains supplementary human playtesting.

---

## TC-GRADO-ENEMY-AI-RANGE-001: Separate range-guard enemy AI from stationary no-move guards

- **Feature ID:** `grado-m9-economy-difficulty`
- **Issue:** [#724](https://github.com/laqieer/fireemblem8-expansion/issues/724)
- **Profiles:**
  - `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary` (plus `en-backup`, `ja-backup`, `zh-Hans-backup`; `release`/`debug`; standard & EZ-FLASH OMEGA)
  - Negative controls: `FE8_PROJECT=default` and `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=reference`

### Purpose

Verify that open-field range-guard enemies in *Restoration of Grado* use FE8's
true range-guard AI `{ AI_A_00, AI_B_03, 0, 0 }` (`gAiScript_ActionInRange` +
`AiScr_AiB_NeverMove` — moving up to `mov + weapon range` to attack when a
target enters range and holding tile otherwise), while bosses, throne/gate/door/
altar/depot guards, ballista archers, Shadowshot Gorgons, wavering squads, and
NPC-protection guards strictly preserve stationary `{ AI_A_03, AI_B_03, 0, 0 }`
(`gAiScript_ActionStanding` + `AiScr_AiB_NeverMove`), with synchronized Wiki
trilingual AI labels and M9/M10 immobility checks.

### Prerequisites

Clean repository checkout with Python 3, host C compiler (`gcc`/`cc`), modern
`arm-none-eabi` toolchain, and headless `libmGBA` for optional target-ROM runs.

### Actions

1. Run
   `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_escort_and_subsidy -v`.
2. Run `python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-native`.
3. Run
   `python3 -B -m unittest examples.restoration-of-grado.wiki.test_generate_wiki -v`
   and `python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate`.
4. Optionally boot CH-00/CH-01/CH-14 on the rebuilt `primary` ROM and step a
   player unit into a range-guard's `mov + weapon range` (not adjacent) to
   observe the enemy move and attack, then test a throne/gate boss (e.g. CH-02
   Drus or CH-04 Hagen) and verify it holds its tile until a player unit enters
   standing weapon range.

### Expected result

- In compiled real FE8 `cp_script.c` + `cp_data.c` + `cp_decide.c` + `cp_battle.c` + `bmidoten.c`,
  `{ AI_A_00, AI_B_03 }` holds its tile when targets are beyond `mov + range`,
  moves and attacks when a target enters `mov + range` (not adjacent), and is
  treated as mobile by `providers/cp_script.c::GradoAi_IsEnemyStrictlyImmobile`,
  M9's `LegalEstimateEnemyThreatAt`/`LegalActEnemyUnit`, and M10's danger map.
- All 11 verified open-field range-guards across `CH-00`, `CH-01`, `CH-03`,
  `CH-05`, `CH-08`, and `CH-14` use `{ AI_A_00, AI_B_03, 0, 0 }`.
- All 60 stationary bosses/commanders, gate/door/dais/altar/depot/ballista/
  Shadowshot/wavering/NPC-protection guards across all 22 chapters strictly
  preserve `{ AI_A_03, AI_B_03, 0, 0 }`.
- Wiki `fmt_ai()` and all 178 generated trilingual Wiki pages render distinct
  labels for `{ AI_A_00, AI_B_03 }` (`范围迎击` / `Attack in Range` / `範囲内迎撃`)
  versus `{ AI_A_03, AI_B_03 }` (`原地待机（不移动）` / `Stationary (No Move)` /
  `その場待機（移動しない）`).
- M9 clears all 20/20 mandatory chapters legally with 0 violations.

### Negative control

In compiled real FE8 AI (`gAiScript_ActionStanding`), pre-fix `{ AI_A_03, AI_B_03 }`
sets `AI_FLAG_STAY` and refuses to move or attack when a target stands inside
`mov + range` (dist 4, not adjacent), attacking only at standing range (dist 1)
without leaving its tile. `fmt_ai(["AI_A_03", "AI_B_03", "0", "0"], locale)`
never renders the range-guard label. `FE8_PROJECT=default` and `reference` remain
untouched.

### Interactions and save compatibility

Project-scoped under `examples/restoration-of-grado/`. Preserves Grado save
schema v1 (`EXPANSION_SAVE_COMPAT_EPOCH=256`), zero EWRAM/IWRAM delta, zero ROM
format or archival-lane impact. Dependencies: stacked on #707 map coordinates.
Conflicts: none.

### Automation

- `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_escort_and_subsidy -v`
  — `scripts/localization/game_catalog/tests/test_grado_escort_and_subsidy.py`.
- `python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-native`
  — `examples/restoration-of-grado/m9/test_m9_economy_difficulty.c`.
- `python3 -B -m unittest examples.restoration-of-grado.wiki.test_generate_wiki -v`
  — `examples/restoration-of-grado/wiki/test_generate_wiki.py`.

### Cleanup and limitations

Temporary compile and wiki directories are removed automatically on test exit.
Automated host C execution against real FE8 AI scripts, 22-chapter source audits,
M9 legal-turn verification, and trilingual Wiki checks prove every deterministic
contract.

## `TC-GRADO-ENEMY-PACING-001`: Scale chapter enemy density, reinforcements, and EXP pacing across all 22 chapters

- **Linked issue:** [#705](https://github.com/laqieer/fireemblem8-expansion/issues/705)
- **Feature:** `grado-m9-economy-difficulty`
- **Supported profiles:** `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary`
  (plus `en-backup`, `ja-backup`, `zh-Hans-backup`; release/debug; standard and
  EZ-FLASH OMEGA); negative controls `FE8_PROJECT=default` and
  `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=reference`.

### Prerequisites and starting state

Clean checkout with Python 3, host C compiler (`gcc`/`cc`), modern
`arm-none-eabi` toolchain, and optional `libmGBA`.

### Procedure

1. Run `python3 -B -m unittest scripts/assets/tests/test_grado_maps_overhaul.py -v`
   to execute `test_tc_grado_enemy_pacing_001_scaled_enemy_density_variety_and_exp_pacing`
   together with walkability, species/weapon legality, and Turn-1 NPC/Blue
   feasibility across all 22 chapters.
2. Run `python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-native`
   to verify strict Easy < Normal < Hard scaling across all 66 chapter runs,
   finite reinforcement spawners, no-grind EXP/resource budgets, and 20/20
   legal-turn clearability.
3. Run `python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-native`,
   `python3 -B -m unittest examples/restoration-of-grado/wiki/test_generate_wiki.py -v`,
   and `python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate`.
4. Build the `primary` Grado release ROM (`make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary`)
   and run live headless `libmGBA` verification (`m6` / `m10`) to confirm clean
   live ROM boot, scaled enemy loading, and clearability with `ram_mutations=0`.

### Expected result

- Opening chapters (`CH-00`..`CH-04`) preserve their 8–9 initial enemies
  (12–17 total on Normal, 14–21 worst-case total on Hard including repeating
  reinforcements); `CH-05`..`CH-05X` scale to 10–11 initial enemies; mid-game
  `CH-06`..`CH-12` scale to 12–13 initial enemies (+ expanded reinforcement
  waves & `+2` Hard opening extras); late-game `CH-13`..`CH-FINAL` scale to
  13–14 initial enemies (+ `+2` Hard opening extras and consequence waves), all
  strictly `Hard > Normal` with worst-case Hard totals `<= 21` (within the
  <= 30 active red unit cap) and >= 4–5 distinct enemy classes per chapter.
- All 66 Easy/Normal/Hard chapter runs in M9 maintain strict monotone stat and
  enemy-count scaling (`Easy <= Normal <= Hard`, with runtime
  `cntRed[Hard] >= cntRed[Normal] + 2` across all 16 `HardExtra` chapters
  `CH-05X`..`CH-FINAL` and zero double-scaling), raising the mandatory no-grind
  EXP budget from `8,269` to `12,510` (+51%) across 280 mandatory enemies while
  reaching all 8 anchor level bands and clearing all 20/20 mandatory chapters
  legally with 0 violations.
- All 22 chapters pass walkability, species/weapon legality, Turn-1 Green NPC
  and Normal/Hard Blue deploy-slot safety (`0` new/worsened Turn-1 traps),
  `#724` range-guard/stationary AI preservation, and 178-page trilingual Wiki
  regeneration/validation.

### Negative control

Mutating mid/late chapters (`CH-05X`, `CH-10`, `CH-15`, `CH-FINAL`) back to
pre-#705 3–4 enemy counts, dropping `HardExtra` on `CH-10`, exceeding the
30-unit worst-case active red cap, or placing Turn-1 overlapping pinch enemies
around `CH-16` Amelia each fail `TC-GRADO-ENEMY-PACING-001` closed; stripping
healing, gold, weapons, or keys in M9 fails closed; `FE8_PROJECT=default` and
`reference` remain completely untouched.

### Interactions and save compatibility

Project-scoped under `examples/restoration-of-grado/`. Depends on `#706`
(original-8 stat/growth curve), `#707` (expanded mid-to-late maps), and `#724`
(range-guard `{AI_A_00, AI_B_03}` vs stationary `{AI_A_03, AI_B_03}` AI).
Preserves Grado save schema v1 (`EXPANSION_SAVE_COMPAT_EPOCH=256`), zero core
engine/archival/default-project impact. Conflicts: none.

### Automation

- `python3 -B -m unittest scripts/assets/tests/test_grado_maps_overhaul.py -v`
  — `scripts/assets/tests/test_grado_maps_overhaul.py`.
- `python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-native`
  — `examples/restoration-of-grado/m9/test_m9_economy_difficulty.c`.
- `python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-native`
  — `examples/restoration-of-grado/m10/test_m10_playable_alpha.c`.

### Cleanup and limitations

Temporary compile and wiki directories are removed automatically on test exit.
Automated host structural audits, M3–M10 native harnesses, M9 20/20 legal-turn
simulation, trilingual Wiki generation, and live ARM7TDMI libmGBA ROM checks
verify every deterministic contract.


