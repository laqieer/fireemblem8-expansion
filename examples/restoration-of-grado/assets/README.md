# Grado native visual inputs

These are unfinished optional project sources for
[#325](https://github.com/laqieer/fireemblem8-expansion/issues/325).
The default asset manifest is unchanged. This package is not a selectable
game, an accepted save profile or whole-game visual qualification.

The CH00 ordered MAR/JSON and CH02 `tmx-safe-v1` input preserve the original
16x12 creator tile layouts without importing external tileset images or
modifying their design masters. They use the existing manifest and conversion
modules, not a second map parser or asset registry.
The binary MAR and its JSON live under `graphics/map/layout/grado`, the
existing permitted source-asset root; the project manifest binds them there.
The tracked-artifact guard remains unchanged and is not waived by a manifest.

The canonical Grado Keep indoor tileset selects native asset slots 121/122/123:
`ObjectType10`, `MapPalette18`, `TileConfiguration10` (with project-scoped
`graphics/map/grado/{ObjectType10.png,TileConfiguration10.S}` extending unused
metatile `1020` as `TERRAIN_ARMORY` for CH02 `(1, 10)`). One creator metatile
occupies four u16 configuration entries. Consequently safe TMX uses
`4 * creator_tile + 1`, MAR uses `32 * creator_tile`, and the existing
`mar_to_map.py` produces `4 * creator_tile`. The native terrain reader shifts
that value right2; copying creator tile numbers directly would select the
wrong configuration/terrain.

Each converted map contains 386 bytes (two dimension bytes plus 192 u16
entries), within the existing 2,048-byte map buffer. This is generated-format
evidence, not proof of correct units, routes, collision, graphics or effects.
CH02 retains the existing `Ch2Map` generated consumer identity. CH00's
`PrologueMap` slot still needs its project consumer selection; selecting this
manifest alone does not replace the stock CH00 incbin or tileset settings.
Neither map should be treated as loaded gameplay content yet.

## TC-GRADO-NATIVE-VISUALS-001

**Issue and scope:** #325, native-map source subcase of `TEST-ASSET-MAP` plus
early CH00/CH02 portrait packages. The remaining later-chapter visual-source/
decreasecolor contracts stay separate work. This slice provides both explicit
`existing-components` alias packages for the four shipped FE8 speakers used by
CH00/CH02 (Amelia, Duessel, Natasha and Knoll) and four generated original
portrait packages (Odo, Perrin, Roderich and Ingrid, authorized by `#534`). For
the four aliased speakers, the live FaceData table, palette, talk mouth, blink
and minimug bytes remain the original validated symbols; their empty 128x112
package sheets are structural migration inputs, not newly authored artwork.

**Prerequisites:** repository root, Python3 and the existing asset sources.
No ROM, alternate project, save or external art installation is required for
this source-only case. Use ordinary generated output under
`build/.../generated/assets`; do not hand-edit it.

1. Run
   `python3 -B -m unittest scripts.assets.tests.test_grado_visuals -v`.
   Authors also stage their inputs and run
   `python3 -B scripts/artifact_guard.py --index`; candidate CI checks the
   immutable committed revision.
2. The test generates the selected manifest through the public asset command
   and converts both MAR inputs with the original `scripts/mar_to_map.py`.
   Inspect native dimensions 16x12, total 386 bytes, four-entry alignment and
   the independently worked source samples, including CH00 altar/stair and CH02
   road/door/dais positions.
3. Generate default then Grado again in that same owned output directory
   without cleaning. The actual default CH02 map is 15x15 with initial native
   value 520; selected Grado is 16x12 with initial native value 444.
   No stale selected geometry may leak into the default or next selection.

**Controls:** absent source input fails explicitly. Omitting the creator
four-entry conversion must fail the native-value/alignment checks rather
than being accepted from dimensions alone. The unselected/default command
uses the original framework assets. Existing adapter malformed XML,
ownership, resource and generated-output controls remain unchanged.

The same command registers the four early portrait packages through
`GetPortraitData`. Their metadata anchors and blink kinds must equal registry
IDs 25, 37, 17 and 41, and the aliased main/minimug/palette/mouth symbols must
be byte-identical to the shipped components.

Under owner authorization (`#534`), the four original early CH00/CH02 portrait
packages use four genuinely 0-use stock clone slots (`CHAR-ODO` `0x6E`/`110`
`GradoOdo`, `CHAR-PERRIN` `0x70`/`112` `GradoPerrin`, `CHAR-RODERICH`
`0x71`/`113` `GradoRoderich`, and `CHAR-INGRID` `0x6C`/`108` `GradoIngrid`)
under `graphics/portraits/grado/{odo,perrin,roderich,ingrid}/` with
`alias.mode = "generated"`. Each package is newly created AI-assisted and
pixel-polished GBA production artwork (explicitly not historical original
artwork): a 128×112 16-color indexed GBA RGB555 PNG (`transparency = 0`) with
matching JASC-PAL `.pal` sidecar, 80×72 main portrait, 32×32 minimug, distinct
half-blink/full-blink 32×16 eye frames, and seamless resting/talking 32×16
mouth frames packed into FE8's native 32×4 (128-tile, 4,096 B) 2D VRAM tileset
and the `#499`-safe 1,536-byte (`0x600`) 6-frame mouth buffer, with non-overlapping
1-based FE8 anchors (`eyes=(3, 1)`, `mouth=(3, 3)` for Odo/Perrin/Roderich;
`eyes=(3, 2)`, `mouth=(3, 4)` for Ingrid). `test_grado_visuals.py` verifies all
four generated packages, 2D tileset round-trip, and default-manifest absence on
host; `test_grado_visuals_native.py` verifies in the full selected
`restoration-of-grado` `primary` ROM that all 16 generated portrait symbols and
`portrait_data[fid - 1]` entries link with exact sizes, anchors, and 4,096 B
2D VRAM streams while remaining absent from the default ROM.

**Interactions and compatibility:** existing asset manifest, chapter asset
table ownership, safe TMX and ordered MAR/JSON only. No new framework flag,
save bytes/epoch, persistent RAM or default C selection. Future selected
code/chapter settings must agree with these exact owners and the Fort tuple.
Conflicting ownership is rejected by the existing validator.

**Cleanup:** the test removes only its owned temporary build directory.
Master sources and default tracked assets are never rewritten.

### Native map/configuration subcase

Run
`env -u GBA_PLAYTEST_HOST_ONLY python3 -B -m unittest tools.gba-playtest.tests.test_grado_visuals_native -v`
with the supported ARM toolchain and libmGBA. Explicit host-only CI skips this
module; a skip is not native evidence. It reuses the existing module-ROM
startup, fixed IWRAM layout, tool selection and semantic capture route.
The existing `tools/gbagfx/gbagfx` compressor is also required; if missing,
build that existing helper with `make -C tools/gbagfx`.
The existing debug ARM-enabled `expansion-modern-linker-check` invocation
also executes it in candidate and master Build CI, with the host-only switch
removed. A parsed Make execution-contract test preserves that binding.

The owned fixture supplies only native chapter/table inputs. Original
`GetChapterMapPointer`, `UnpackChapterMap`, `InitBaseTilesBmMap`,
`GetTrueTerrainAt` and BIOS copy/decode execute against the actual generated
maps and assembled Grado Keep (`TileConfiguration10`) configuration. Both maps must bind their declared
table slots, decode 16x12 and report the worked native values and real
wall/floor/throne/pillar/stair/road/door terrain. The CH00 `(12,1)` sample is
`TERRAIN_STAIRS`, not the adjacent northern door. Unexpected SRAM/extra-map/
audio paths trap with an explicit failing phase, never success stubs.

The unscaled-data control reaches the same consumers and completion but
reports 256/417/34/12/134 (dividing the TC10 native indices by 4) rather than
the correct configuration/terrain; CH02 remains correct. The test captures actual ROM/
EWRAM/IWRAM sizes and retains module resource limits. Repeat both positive
and unscaled inputs as owned type0 and actual gbagfx-produced GBA LZ77
carriers for maps and Grado Keep configuration. The original decode/BIOS consumers
must produce the same native records from both formats.

The source-owner subcase also compiles the original
`src/data/const_data_chapter_maps.c` through its public native Make target,
preprocessor and real `INCBIN_U8` sources, including only that owner's
canonical generated dependency fragment. The fixture's existing `-R`
preprocessor remap selects the owned CH00 carrier and declares it as an
input; CH02 uses the manifest's existing generated path. Native readers
consume the original `PrologueMap`, `Ch2Map` and `TileConfiguration10`
symbols directly. The source-owner and movement objects explicitly use the
default project/profile and debug AAPCS, even if a different project profile,
configuration or ABI is inherited. The same correct/unscaled semantics must
hold. Without the fixture remap, the actual original CH00 owner remains 15x10,
not the selected 16x12 derivative.

This proves actual C/incbin producer integration, not activation of a
supported project: chapter/table inputs and the remap entrypoint remain
owned by the isolated module. The manifest alone still does not select
CH00 or change its native tileset settings.

The display subcase uses the original `ObjectType10` graphics and
`MapPalette18` palette, native decompression, `RenderBmMapOnBg2`, background
and LCD flushes, and real GBA video. Its explicit visible-fog/chapter inputs
remain fixture-owned. At frame 30, libmGBA captures the actual 240x160
framebuffer plus 20 visible-pixel probes for CH00 and 16 for CH02.
Expected colors are independently derived from the worked map indices and
the public 4bpp tile, flip and BGR555 formats, including libmGBA's bit
replication; they are not copied from the captured framebuffer or native
tilemap result.

Both positive maps must match those colors. The unscaled CH00 control must
match its different input-derived pixels and have a different framebuffer;
CH02 remains pixel/framebuffer-identical. These are native emulator pixels,
not a CPU-reconstructed screenshot or a refreshed golden hash. Supplementary
PNGs can be exported through libmGBA's existing screenshot API. They depict
instrumented, isolated native modules, not a selected supported game or
manual artistic acceptance. A game profile, production movement/EVT coordinates,
portrait/static-art consumers and complete visual qualification remain open.

The mobility subcase links the existing generated `movecost` synthetic
object for CommonT2, Civilian and Fly normal profiles. It runs the original
terrain lookup, movement-cost setup and handwritten ARM flood code, loaded
by `StoreRoutinesToIRAM`; the actual dispatch pointer must match that
relocation inside IWRAM. Aligned padded map rows are fixture-owned input,
not a replacement flood routine or exposure of the private map initializer.

For each chapter, inspect all 192 cells for the three real profiles plus
an enemy-collision control. Starts are CH00 `(2,4)` and CH02 `(7,4)`; the
owned enemy `0x81` blocks CH00 `(4,3)` or CH02 `(7,5)` against actor index
`1`. Independent weighted-path expectations use only converted map bytes,
the original Fort terrain lookup and typed movement-cost JSON, never
the native movement result. The ordinary reachable blocker becomes
unreachable with collision; removing the actor collision input must fail.
Unscaled CH00 changes its native costs while every CH02 matrix stays equal.
Existing map records, pixel expectations and frame/resource bounds remain.

**Retained route warning:** in the current terrain state CH02 `(7,10)` is
unreachable from `(7,4)` for the ordinary profile, independently confirmed
by source/native cost matrices. Using adjacent `(7,5)` for an owned
collision control does not fix that source route or qualify actual EVT
coordinates. Real project classes/units, events, door changes and playable
routes remain outside this instrumented module.

**Not yet qualified:** selected-game map/palette/movement/coordinate
consumers and screenshots. `coordinates.json` binds every retained CH00/CH02
unit, reinforcement and event point to its actual Fort terrain byte. The
accepted inputs still place CH00 `(1,4)/(1,3)/(1,7)/(6,1)` and multiple CH02
deployment/unit/event coordinates on walls or a door. The native CommonT2
matrix explicitly retains CH02 `(7,10)` as unreachable from `(7,4)`. These
are visible preflight warnings, not silently repaired coordinates.

### Static BG/title/CG carrier subcase

The project-owned source masters remain in the accepted visual-source
repository. `derive_visuals.py` performs only the derived 240x160 resize and
deterministic tile-row palette partition; it does not overwrite those masters.
Each bank reserves index zero for transparency and uses indices 1-15 for
opaque artwork. The source PNG and referenced native TSA tiles must contain
no transparent pixels.
The committed project PNGs are:

* `grado_imperial_tomb.png`, `grado_council_hall.png`,
  `grado_lyon_library.png`, `grado_white_tents.png`,
  `grado_winter_road.png`, and `grado_phantom_rift.png`: dialogue BG
  carriers, at most six 16-color banks for direct and crossfade loading;
* `grado_funeral_omen.png`, `grado_title.png`,
  `grado_council_decree.png`, `grado_lyon_letters.png`,
  `grado_phantom_city.png`, and `grado_dream_sealed.png`: 10-part event CG
  carriers for six-bank loading and crossfade transitions.

The project header `../include/grado_visuals.h` supplies named designated
entries: `GRADO_BG_IMPERIAL_TOMB` (`0x38`), `GRADO_BG_COUNCIL_HALL` (`0x39`),
`GRADO_BG_LYON_LIBRARY` (`0x3A`), `GRADO_BG_WHITE_TENTS` (`0x3B`),
`GRADO_BG_WINTER_ROAD` (`0x3C`), `GRADO_BG_PHANTOM_RIFT` (`0x3D`),
`GRADO_CG_FUNERAL_OMEN` (`10`), `GRADO_CG_TITLE` (`11`),
`GRADO_CG_COUNCIL_DECREE` (`12`), `GRADO_CG_LYON_LETTERS` (`13`),
`GRADO_CG_PHANTOM_CITY` (`14`), and `GRADO_CG_DREAM_SEALED` (`15`).
The eight `#711` custom BG/CG payloads link in `SECTION(".locale_data.grado_visuals")`
inside the 32 MiB upper ROM bank (`>= 0x09000000`) to preserve lower floating ROM
headroom below `0x08C00000`. Stock BG entries `0x00` through `0x35`, stock CG
entries `0` through `9`, and the `BG_RANDOM` sentinel `0x37` are unchanged. The
unused BG hole `0x36` is not a public project ID. CG IDs retain the original
save-index bookkeeping.

The existing `tsa_generator.py` remains the tile/TSA converter. The selected
carriers declare their paired outputs explicitly so native sibling-ordering
dependencies cannot discard the PNG input of an implicit multi-target rule.
The regression invokes actual GNU Make with that ordering edge and checks
all four converter argument vectors for PNG, converter and converter-module
changes. The modern converter lock checks both outputs against every normal
recipe prerequisite, excluding the paired outputs themselves. The focused
`ModernBuildTests.test_fetsatool_lock_honors_converter_and_module_prerequisites`
regression performs parallel warm builds and requires changed output bytes
after changing only the converter or its module, without touching the source.
The `restoration-of-grado/primary` project replaces only the four existing BG/CG
code/data owners; default consumers and ROM data are unchanged. The data-slot
replacements retain native INCBIN preprocessing and asset dependencies.
Select `primary` explicitly: the project's default `reference` profile selects
the native-state providers instead, and does not select these visual assets.
Additional ordinary C sources do not provide that preprocessing, so these raw
owners cannot be moved to `FE8_PROJECT_C_SOURCES`.

All twelve carriers use at most six banks: direct BG loading copies eight
banks, but both fade loaders and both outgoing palette copies use only six.
There is no project-only rendering path or enlarged palette copy.
Its ordinary
BGs enter `gConvoBackgroundData` with a 1,202-byte TSA and a 512-byte
256-color palette file. The CG/title raw owners are split into ten 2,048-byte
partitions expected by `DisplayCGfx`, then each uses the existing gbagfx LZ
rule and a selected `gCGDataTable` entry. The public focused test regenerates
the tile/TSA bytes, validates bank IDs and partitions, and rejects any of the
four carriers over six banks. Both CG partition
families are ignored build output owned by `clean` and `clean_fast`.
Changing the splitter invalidates both families without changing the source
image. The regression builds real partitions in a temporary directory, checks
their bytes and fresh state, then forces only the splitter prerequisite newer
and requires another actual Make conversion command with the image first.
The source-only suite checks actual Make cleanup commands without deleting
the current workspace. The coordinate/configuration subcase runs in the
existing ARM-enabled native suite, which assembles the tracked tileset
source in its temporary directory; it does not require a prior ROM build.
A screenshot is supplementary only.

Run the focused asset suite and native case documented above. A derivation
using all 16 visible indices must fail the generated opaque-pixel checks for
both bank limits and all four carriers. Removing either partition family's
ignore or cleanup entry must fail its corresponding output-ownership check.
Restore those mutations before normal builds.

For the selected compile proof, run:

```sh
make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary \
  MODERN_CONFIG=release \
  build/projects/restoration-of-grado/primary/release/aapcs/src/cg.o \
  build/projects/restoration-of-grado/primary/release/aapcs/src/eventscr2.o \
  build/projects/restoration-of-grado/primary/release/aapcs/src/data/data_bg.o \
  build/projects/restoration-of-grado/primary/release/aapcs/src/data/ending/ending_cg.o
```

The negative controls are the default project (none of these project owners or
data symbols is linked) and a carrier whose TSA requests a seventh palette
bank. Restoring either former eight-bank BG must fail the carrier regression.

The native suite runs both `test_selected_static_consumers` and
`test_default_static_consumers`. Each explicitly selects its project/profile,
the `build` output root and debug/AAPCS through Make, regardless of inherited
settings. They use the existing ARM GDB and mGBA SDL frontend, including the
distribution's `/usr/games/mgba` location. These are supported quickstart tools;
the modern CI job installs them for this case. Using the full compiled ROMs
avoids source extraction, replacement event functions or a parallel renderer
fixture. The original engine initializes SRAM, RAM routines and game state
before the `StartGame` breakpoint.

Each of the four carriers, stock BGs `0`/`0x35`, stock CGs `0`/`9`, and
the minimum/maximum RNG inputs runs through direct loading, both fade loaders,
literal `Event21_TextBg` dispatch and slot-2 dispatch. The real RNG selects
BG `0` or `52` for its two endpoint inputs; no RNG stub replaces it.
A fresh temporary ROM copy, emulator configuration and SRAM file isolate each
of these fifty executions. GDB runs without user initialization files and supplies typed
event/proc inputs and checks actual VRAM, complete background tilemap/palette
buffers and persisted CG bookkeeping, including its checksum. Expected pixels'
encoded tile bytes, bottom-to-top TSA rows and palette bytes come from the real
asset producers, not captured output. Guarded unused RAM stays unchanged;
unused VRAM is compared with its captured pre-call state.

The default ROM independently executes the same five routes for the six stock
and RNG-endpoint inputs, for 30 executions. Its linked ELF must contain none of
the four project carrier symbol families; the selected ELF must contain all
of them. Feeding the selected ELF to the default-symbol check is a required
failing control. Both ELFs' native BG/CG table sizes, ROM size and static
EWRAM/IWRAM bounds are checked and reported, together with the linked project
carrier bytes. These measurements describe the built debug profiles, not an
unbuilt release or complete playable campaign.

For each project carrier, the same case also executes the original BG2 and BG3
loaders followed by their corresponding outgoing copy. It compares all
20,480 destination and source graphics bytes, both complete tilemaps with the
actual palette-bank translation, all palette-buffer bytes, and CG save
bookkeeping. The loader runs as normal target execution before the one
debugger inferior call to the copy; source pixels are not injected through the
debugger's byte writes to VRAM.

The stock CG palette files contain six banks, but their inherited direct
loader copies eight. Those two cases compare against the immutable linked-ROM
input span captured before execution, first checking its declared six-bank
prefix against the generated palette. This records the actual inherited
transfer without inventing padding or using its destination as the oracle;
it does not repair or endorse the extra-bank read.

Swap the two project BG table entries: all ten BG cases must fail their native
graphics comparison. Swap the title CG's first two partitions: all five title
cases must fail while the funeral carrier remains correct. Restore both
mutations before normal builds. Change either outgoing copy from six palette
banks to five: its four carrier cases must fail the full palette comparison;
restore the original copy sizes afterward. The test removes its own emulator
processes and temporary files; an occupied GDB port fails without stopping another user.
Only one inferior call is made per boot because repeated inferior calls are
unreliable with the supported mGBA 0.10 frontend.

This is instrumented selected/default-ROM memory, save and static-resource
evidence, not non-instrumented artistic acceptance, framebuffer evidence or
qualification of the unfinished playable project.

The conversion evidence and compile/link binding do not establish subjective
art acceptance. The four original CH00/CH02 portrait packages (Odo, Perrin,
Roderich, Ingrid) are supplied as newly created `#534`-authorized GBA artwork;
final title/BG/CG artistic composition, palette quality, and transition
appearance still benefit from selected-profile emulator capture. Preserve the
original masters and authored effects until those exact criteria are accepted.
