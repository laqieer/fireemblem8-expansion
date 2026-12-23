# Asset-authoring cases

These procedures cover shipped source-asset adapters that generate through
the existing manifest and runtime ownership seams. They require no additional
downstream or project content and use the already committed project-owned
`LORM_SP1_PROOF` fixture rather than introducing a second asset registry.

## TC-BANIM-PACKAGE-062: Generate and exercise a community battle-animation package

- **Feature / originating issue:** `battle-animation-package` /
  [issue #62](https://github.com/laqieer/fireemblem8-expansion/issues/62).
- **Supported configuration or artifact:** clean modern source checkout with
  Python 3, the supported ARM toolchain, libmGBA, and the committed
  project-owned `LORM_SP1_PROOF` package; the runtime proof uses an isolated
  modern AAPCS debug ROM with `FE8_BANIM_PACKAGE_RUNTIME_TEST=1`.
- **Prerequisites and clean starting state:** start at the repository root
  with no hand-edited generated output. Ordinary debug/release builds must not
  define the test-only runtime macro.

### Actions

1. Run `make assets-validate assets-generate assets-check`.
2. Run `python3 -m unittest scripts.assets.tests.test_manifest -v`.
3. Run
   `python3 -m unittest tools.gba-playtest.tests.test_banim_package_runtime -v`.
4. Run `make expansion-modern-banim-package-runtime-check`.
5. As a supplementary visual check only, enter an Ephraim Lord lance battle
   in an ordinary modern debug ROM and compare standing, attack, critical,
   ranged, and dodge presentation with the default build.

### Expected result

The host checks validate the versioned text/PNG package, class/linker binding,
and generated 4bpp, palette, left/right OAM, mode, motion, sound-opcode, and
compressor-linker payloads. The isolated libmGBA route enters Chapter 4's real
scripted `FIGHT`, selects `LORM_SP1_PROOF` once after ordinary resolution,
asserts the actual `CLASS_MOGALL` ID `0x5F`, five modes, normal and total
timing, the generated sound opcode, and decompressed OAM/palette payloads,
then records one selection, generated-data consumption, battle entry, and
completion.

### Negative control

Before `FIGHT`, every test-only runtime probe is zero. Ordinary builds omit
the macro and retain `CLASS_MOGALL -> AnimConf_90` and
`CLASS_EPHRAIM_LORD -> AnimConf_0`. Host fixtures reject unsupported commands
or sounds, malformed modes or PNGs, invalid resources, duplicate ownership,
unsafe paths, and missing, stale, orphaned, or non-atomic output.

### Interactions and save compatibility

The adapter depends on the sole asset manifest, existing `BattleAnimDef`,
`banim_data[]`, class generator, compressor linker, issue #67 publication
lock, and libmGBA harness. It conflicts with manual ownership of those
generated seams and with custom spell/runtime formats. It changes no save
bytes, configuration identity, localization data, default class mapping, or
engine ABI. Modern debug/release are supported; archival remains only a
compile/link boundary.

### Automation

- `make assets-validate assets-generate assets-check` validates and
  round-trips the committed package through `scripts/assets/manifest.py`.
- `python3 -m unittest scripts.assets.tests.test_manifest -v` exercises the
  positive package and fail-closed host fixtures.
- `python3 -m unittest tools.gba-playtest.tests.test_banim_package_runtime -v`
  checks that the runtime probe is confined to the scripted lifecycle and
  behaviorally exercises `tools/gba-playtest/run_banim_package_runtime_check.py`'s
  default-control and scripted-battle validation against controlled synthetic
  captures in host-only mode (stubbing only external `arm-none-eabi-nm` and
  `gba_playtest.capture` inputs; no ARM compiler, built ROM, saved game, or
  live emulator is required).
- `make expansion-modern-banim-package-runtime-check` builds and executes the
  standalone isolated libmGBA positive/default-control route through
  `tools/gba-playtest/run_banim_package_runtime_check.py`; it is separate
  from the host-only synthetic-capture test and is not selected by the Build
  workflow's host test job.

The local visual comparison is supplementary composition/palette evidence
only. Screenshots and subjective appearance never replace the host and
libmGBA assertions.

### Cleanup and limitations

Run `make assets-clean` to remove generated asset products and
`make clean_fast` to remove modern runtime outputs if desired. The runtime
target recreates only its named `build/banim-package-runtime/` root. Rolling
back a downstream package removes its manifest/package sources and disposable
outputs together. V1 does not support custom spells, unknown commands,
runtime switching, or opaque editor binaries.

## TC-PORTRAIT-GENERATED-MOUTH-001: Exercise generated mouth slots

- **Feature / originating issue:** `formatted-portrait-package` /
  [issue #499](https://github.com/laqieer/fireemblem8-expansion/issues/499).
- **Supported configuration or artifact:** modern source checkout with Python 3
  and a host GCC-compatible C compiler; the ARM fixture additionally needs the
  supported ARM toolchain, built `tools/preproc/preproc`, and libmGBA. No saved
  state is needed.
- **Prerequisites and clean starting state:** run from an isolated checkout
  with no other test using `build/generated/assets/test-work`.

### Actions

1. Run `python3 -m unittest scripts.assets.tests.test_manifest.AssetManifestTests.test_generated_portrait_mouth_frames_follow_native_consumer`.
2. Run `python3 -m unittest scripts.assets.tests.test_manifest.AssetManifestTests.test_portrait_mouth_oracle_rejects_bad_transfers_before_arithmetic`.
3. Observe the generated synthetic mouth and the real face consumer invoked by
   the host driver for stopped and talking states, both smile modes and all
   animation phases.
4. Run `GBA_PLAYTEST_HOST_ONLY=0 python3 -m unittest tools.gba-playtest.tests.test_portrait_generated_mouth_runtime`
   to compile the generated component include and build and boot the disposable
   ARM fixture in libmGBA.

### Expected result

Each 4x2 tile transfer is within the generated component and contains the
authored closed frame when stopped or closed, and the authored open frame
otherwise. The existing Eirika component alias generates no replacement data.
On ARM, the generated `FaceData` table selects the generated component via
`GetPortraitData`; the real face consumer and `Register2dChrMove` copy both
tile rows to VRAM in every state without bounds or content errors.
The generated include compiles after the production preprocessor and its ARM
object sections match the generated component bytes, including the palette.
With production data-layout flags, all components, including an all-zero
mouth, occupy read-only data; the linked ARM fixture places them in ROM.
The same generated components also link using the archival linker's actual
portrait-section selection and discard rule.
The host oracle rejects foreign or out-of-range sources and invalid transfer
dimensions without undefined arithmetic. The ARM transfer stub rejects
negative sizes and out-of-range sources while accepting an empty end range.

### Negative control

At the pre-fix generator, the stopped non-smiling transfer attempts bytes
1280 through 1535 of a 512-byte component and the host driver fails.
The ARM fixture also runs that exact 512-byte frame layout and observes
out-of-bounds transfers rather than accepting stale VRAM.
Without read-only generated components, an all-zero mouth is placed in BSS
instead of ROM by the modern compiler.
Without the archival linker's portrait read-only section, its discard rule
rejects the component references in the generated table.

### Interactions and save compatibility

The package depends on the existing asset manifest and native face renderer.
It has no known profile conflicts and changes no save, configuration identity,
localization IDs or legacy aliases. The generated component grows by 1024
bytes per generated portrait; no persistent RAM is allocated.

### Automation

The named unittest generates distinct synthetic frames and links the actual
`FaceMouth_Loop` into a host driver that checks each transfer's bounds and
bytes. The ARM unittest links the generated table and component with the real
consumer and tile-move function, boots a disposable libmGBA ROM and checks
the VRAM bytes and both positive and negative controls. It also checks that
the existing Eirika alias emits no generated replacements and retains its
face-data row. Its transfer-queue
stub copies immediately, so it does not replace a full-game dialogue scenario
or visual acceptance of a project's artwork. The archival section fixture
uses the modern ARM compiler and selected archival linker rules; it is not a
full archival-toolchain build.

### Cleanup and limitations

The host unittest removes its disposable test-work directory; the ARM unittest
removes its temporary ROM and build files. Neither fixture proves full-game
dialogue scheduling, on-screen rendering, or expression quality. Archival
byte identity is not claimed.

## TC-GRADO-TITLE-OP-001: Restoration of Grado trilingual title banners, opening showcase, and sequel World Map OP

- **Feature / originating issue:** `grado-title-opening-op` /
  [issue #565](https://github.com/laqieer/fireemblem8-expansion/issues/565).
- **Supported configuration or artifact:** modern AAPCS source checkout with
  `FE8_PROJECT=restoration-of-grado` (`primary`, `en-backup`, `ja-backup`,
  `zh-Hans-backup`), Python 3, Pillow, `tools/gbagfx/gbagfx`, the supported
  ARM toolchain, and headless libmGBA; negative controls use
  `FE8_PROJECT=default` and `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=reference`.
- **Prerequisites and clean starting state:** run from the repository root
  with `tools/gbagfx/gbagfx` built. Build the Restoration of Grado `primary`
  ROM (`make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary`)
  before running the full embedded-ROM and live libmGBA assertions.

### Actions

1. Run
   `GRADO_REQUIRE_LIVE_ROM=1 python3 -B -m unittest scripts.assets.tests.test_grado_title_opening_op -v`
   (after building the `primary` ROM; omit `GRADO_REQUIRE_LIVE_ROM=1` for
   host-only source/ARM checks without a built ROM).
2. Run
   `python3 examples/restoration-of-grado/text/adapter.py validate && python3 examples/restoration-of-grado/text/adapter.py check-release`.
3. Optionally run `make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary`
   and visually inspect the EN (`RESTORATION OF GRADO`), JA (`グラド復興`), and
   ZH-Hans (`古拉德复兴`) title ribbons, the Opening Class Reel, and the
   unskipped Prologue World Map OP narration.

### Expected result

All three Grado title banner PNGs (`graphics/titlescreen/grado/title_logos.png`,
`graphics/localized_ui/ja/title/grado_labels.png`, and
`graphics/localized_ui/zh-Hans/title/grado_labels.png`) preserve exact
non-ribbon, non-credit regions (CJK logo shadow, `FIREEMBLEM`, `Press Start` /
`Press start`, and ribbon silhouette), replace the bottom credit line per
`TC-GRADO-TITLE-CREDIT-001`, compress cleanly via `gbagfx` to valid `.4bpp.lz`
streams, and link byte-for-byte into the Restoration of Grado `primary` ROM at
`gGfx_SubtitlePressStart`, `sLocalizedUiJaTitleLabelsPng`, and
`sLocalizedUiZhHansTitleLabelsPng`. Grado's `opinfo.c` Class Reel leads Class
Set 0 with `CLASS_RECRUIT` (Amelia), `CLASS_GREAT_KNIGHT` (Duessel),
`CLASS_CLERIC` (Natasha), `CLASS_SHAMAN` (Knoll), `CLASS_WYVERN_RIDER`
(Cormag), `CLASS_PALADIN`, `CLASS_GENERAL`, `CLASS_SOLDIER`,
`CLASS_MAGE_KNIGHT_F`, `CLASS_SUMMONER`, and `CLASS_WYVERN_LORD`, omitting
vanilla Eirika/Ephraim Lord entries; Grado's `opanim-main.c` Face Montage opens
with Amelia, Duessel, and Natasha and closes with Amelia and Duessel. The
authored trilingual sequel narration (`SCN-WM-PROLOGUE-OP` /
`GRADO_MSG_SCN_WM_PROLOGUE_OP`) has zero missing Grado talk-font glyphs, lines
`<= 212px`, exact `4` `[BreakTalk]` tokens paired with `4` `TEXTCONT` / `5`
`TEXTEND` opcodes, `STAL(32)` staggering between every paired
`WM_SHOWPORTRAIT` / `WM_CLEARPORTRAIT`, and
`WM_SPAWNLORD(WM_MU_0, CHARACTER_AMELIA, WM_NODE_BorderMulan)`.
In headless libmGBA across EN, JA, and ZH-Hans, the built `primary` ROM
renders three distinct locale title-banner ribbons, launches `gProcScr_opinfo`
with `CLASS_RECRUIT`, and completes an unskipped A-button-only playthrough of
`EventScrWM_Prologue_Beginning` cleanly into CH-00 (`gProc_BMapMain` with
`gPlaySt.chapterIndex == 0`). Setting `GRADO_REQUIRE_LIVE_ROM=1` fails closed
when the built ROM/ELF or libmGBA is absent.

### Negative control

`FE8_PROJECT=default` and `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=reference`
exclude all four new visual/opening providers (`data_titlescreen.c`,
`localized_ui_graphics.c`, `opanim-main.c`, `opinfo.c`), keeping stock
`"THE SACRED STONES"` / `"聖魔の光石"` / `"圣魔之光石"` title graphics, stock
`CLASS_EIRIKA_LORD` Class Set 0, stock Rennac/L'Arachel/Dozla face montage,
and stock `CHARACTER_EIRIKA` + `0x08DB` `EventScrWM_Prologue_Beginning`
completely untouched.

### Interactions and save compatibility

Strictly project-scoped under `examples/restoration-of-grado/project.mk`,
`examples/restoration-of-grado/providers/`, and
`examples/restoration-of-grado/text/`. Preserves Grado schema v1 at
`EXPANSION_SAVE_COMPAT_EPOCH=256`, existing `static_guide_worldmap.c`
native-length contracts under stock `include/constants/msg.h`, and all default
vanilla FE8 build outputs.

### Automation

- `python3 -B -m unittest scripts.assets.tests.test_grado_title_opening_op -v`
  verifies PNG geometry/preservation, `gbagfx` `.4bpp.lz` compression,
  Make profile isolation, ARM-compiled Class Reel & Face Montage symbols,
  sequel World Map OP narration glyph/width/bytecode parity, embedded ROM
  payloads, and live trilingual libmGBA execution.
- `python3 examples/restoration-of-grado/text/adapter.py validate && python3 examples/restoration-of-grado/text/adapter.py check-release`
  verifies typed narrative bindings and zero provider drift.

### Cleanup and limitations

Temporary build-local test directories under `build/` are removed automatically
on test exit. The redundant post-New-Game vanilla `gProcScr_OpSubtitle`
ancient-legend monologue is bypassed under `TC-GRADO-OPENING-CLEAN-001`
([#585](https://github.com/laqieer/fireemblem8-expansion/issues/585)), while
the pre-Title-Screen OP movie (`ProcScr_OpAnim`) runs the full uncut
`2,432`-frame sequence synchronized with `SONG_THE_VALIANT` and replaces the
five non-returning FE8 cut-in heroes and Lord names with Restoration of Grado's
Core 5 (`Duessel`, `Amelia`, `Cormag`, `Knoll`, `Natasha`) under
`TC-GRADO-OP-MOVIE-SYNC-001`
([#600](https://github.com/laqieer/fireemblem8-expansion/issues/600)).

## TC-GRADO-OPENING-CLEAN-001: Restoration of Grado opening skips redundant post-New-Game OpSubtitle legend monologue

- **Feature / originating issue:** `grado-title-opening-op` /
  [issue #585](https://github.com/laqieer/fireemblem8-expansion/issues/585),
  [issue #600](https://github.com/laqieer/fireemblem8-expansion/issues/600).
- **Supported configuration or artifact:** modern AAPCS source checkout with
  `FE8_PROJECT=restoration-of-grado` (`primary`, `en-backup`, `ja-backup`,
  `zh-Hans-backup`), Python 3, the supported ARM toolchain, and headless
  libmGBA; negative controls use `FE8_PROJECT=default` and
  `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=reference`.
- **Prerequisites and clean starting state:** run from the repository root.
  Build the Restoration of Grado `primary` ROM
  (`make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=release MODERN_ABI=aapcs`)
  before running live libmGBA assertions with `GRADO_REQUIRE_LIVE_ROM=1`.

### Actions

1. Build `make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=release MODERN_ABI=aapcs -j$(nproc)`.
2. Run
   `GRADO_REQUIRE_LIVE_ROM=1 python3 -B -m unittest scripts.assets.tests.test_grado_title_opening_op -v`
   (omit `GRADO_REQUIRE_LIVE_ROM=1` for host-only Make/ARM-object checks
   without a built ROM).

### Expected result

In `examples/restoration-of-grado/providers/gamecontrol.c`,
`GameCtrlStartIntroMonologue` omits any relocation to `StartIntroMonologue`
while `gProcScr_GameControl` remains bound to `GameCtrlStartIntroMonologue`.
Restoration of Grado uses stock uncut `src/data/opanim.c` (`ProcScr_OpAnim`)
paired with `examples/restoration-of-grado/providers/data_opanim_gfx.c` and
`examples/restoration-of-grado/providers/opanim-main.c` (`TC-GRADO-OP-MOVIE-SYNC-001`),
preserving `PROC_LABEL(99)` for button skip.
In headless libmGBA on the built `primary` ROM, starting New Game across EN,
JA, and ZH-Hans never spawns `gProcScr_OpSubtitle` (`saw_opsubtitle == false`)
while flowing directly into `EventScrWM_Prologue_Beginning` -> CH-00
(`gProc_BMapMain`, `gPlaySt.chapterIndex == 0`).

### Negative control

`FE8_PROJECT=default` and
`FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=reference` omit
`providers/gamecontrol.c`, `providers/data_opanim_gfx.c`, and
`providers/opanim-main.c`, and stock `src/gamecontrol.c` /
`src/data/data_opanim_gfx.c` retain `StartIntroMonologue` and all vanilla FE8
hero cut-ins untouched.

### Interactions and save compatibility

Strictly project-scoped under `examples/restoration-of-grado/project.mk` and
`examples/restoration-of-grado/providers/`. Makes zero changes to `src/`,
preserves Grado schema v1 (`EXPANSION_SAVE_COMPAT_EPOCH=256`), and preserves
button-skip (`PROC_LABEL(99)`) and attract-mode looping between `ProcScr_OpAnim`,
`gProcScr_TitleScreen`, and `gProcScr_opinfo`.

### Automation

- `GRADO_REQUIRE_LIVE_ROM=1 python3 -B -m unittest scripts.assets.tests.test_grado_title_opening_op -v`
  verifies Make profile isolation, ARM ELF relocations and binary `ProcCmd`
  layout for both Grado and stock negative controls, and live headless libmGBA
  execution of trilingual New Game -> World Map OP -> CH-00 with zero
  `gProcScr_OpSubtitle` execution.

### Cleanup and limitations

Temporary build-local test directories under `build/` are removed automatically
on test exit. Subjective pacing and audio mix aesthetics remain supplementary
manual review; live libmGBA verification enforces proc-level execution,
frame-bounded completion, and framebuffer transitions deterministically.

## TC-GRADO-TITLE-CREDIT-001: Restoration of Grado trilingual title screen bottom credit line

- **Feature / originating issue:** `grado-title-opening-op` /
  [issue #586](https://github.com/laqieer/fireemblem8-expansion/issues/586).
- **Supported configuration or artifact:** modern AAPCS source checkout with
  `FE8_PROJECT=restoration-of-grado` (`primary`, `en-backup`, `ja-backup`,
  `zh-Hans-backup`), Python 3, Pillow, `tools/gbagfx/gbagfx`, the supported
  ARM toolchain, and headless libmGBA; negative controls use
  `FE8_PROJECT=default` and `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=reference`.
- **Prerequisites and clean starting state:** run from the repository root
  with `tools/gbagfx/gbagfx` built. Build the Restoration of Grado `primary`
  ROM (`make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary`)
  before running the embedded-ROM and live libmGBA assertions.

### Actions

1. Run
   `GRADO_REQUIRE_LIVE_ROM=1 python3 -B -m unittest scripts.assets.tests.test_grado_title_opening_op -v`
   (after building the `primary` ROM; omit `GRADO_REQUIRE_LIVE_ROM=1` for
   host-only PNG/gbagfx/profile checks without a built ROM).
2. Boot the built `primary` ROM in mGBA/libmGBA across `en`, `ja`, and
   `zh-Hans`, advance to the Title Screen, and visually inspect the bottom
   credit strip at `y=148..155` alongside `FIREEMBLEM`, the Grado ribbon
   banner, and `Press Start` / `Press start`.

### Expected result

All three Grado title PNGs (`graphics/titlescreen/grado/title_logos.png`,
`graphics/localized_ui/ja/title/grado_labels.png`, and
`graphics/localized_ui/zh-Hans/title/grado_labels.png`) replace the vanilla
2004 Nintendo / Intelligent Systems bottom credit row (`y=0..7` in EN,
`y=16..23` in JA/ZH-Hans) with the centered outlined pixel-font credit
`© 2026 laqieer / fireemblem8-expansion` (`176x8`, `screen_x=32..207`,
EN `png_x=28..203`, JA/ZH-Hans `png_x=16..191`). Every credit pixel uses only
the four `title_copyright.pal` 4bpp indices (`0` transparent, `11` anti-alias
gray, `14` pure white fill, `15` dark outline), stays strictly inside the EN
(`0..231`) and CJK (`0..199`) OAM copyright sprite bounds with zero clipping,
and decodes via `gbagfx` to the exact same screen-aligned 4bpp strip across
all three locales. All non-ribbon, non-credit pixels (`FIREEMBLEM`,
`Press Start` / `Press start`, CJK logo shadow `y=0..15`, and ribbon
silhouette) remain 100% pixel-identical to stock. The `gbagfx`-compressed
`.4bpp.lz` payloads link byte-for-byte into the built `primary` ROM at
`gGfx_SubtitlePressStart`, `sLocalizedUiJaTitleLabelsPng`, and
`sLocalizedUiZhHansTitleLabelsPng`. In live `libmGBA` across `en`, `ja`, and
`zh-Hans`, OBJ VRAM tile `0x180` (`0x06013000..0x060133FF`) matches the exact
Grado 4bpp credit strip (never the vanilla 2004 strip) and the PPU framebuffer
renders crisp centered credit pixels across `screen_x=32..207, y=148..155`.

### Negative control

`FE8_PROJECT=default` and `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=reference`
omit the Grado title graphics providers and keep vanilla
`graphics/titlescreen/title_logos.png`, `graphics/localized_ui/ja/title/labels.png`,
and `graphics/localized_ui/zh-Hans/title/labels.png` (and their original
2004 Nintendo / Intelligent Systems credit rows) completely untouched.

### Interactions and save compatibility

Strictly project-scoped to the three Restoration of Grado title PNGs wired via
`examples/restoration-of-grado/project.mk`. No C provider changes, no save
layout or compatibility-epoch change (`EXPANSION_SAVE_COMPAT_EPOCH=256`), and
zero impact on `FE8_PROJECT=default` or `FE8_PROJECT_PROFILE=reference`.

### Automation

- `GRADO_REQUIRE_LIVE_ROM=1 python3 -B -m unittest scripts.assets.tests.test_grado_title_opening_op -v`
  verifies PNG dimensions/modes/palettes, credit-row 4bpp palette indices and
  OAM centering/non-clipping, exact cross-locale 4bpp parity, non-credit pixel
  preservation, `gbagfx` `.4bpp.lz` compression, default/reference profile
  isolation, exact ROM symbol payload embedding, live `libmGBA` OBJ VRAM
  `0x06013000` verification, and rendered PPU credit-strip checks across EN,
  JA, and ZH-Hans.

### Cleanup and limitations

Temporary build-local test directories under `build/` are removed automatically
on test exit. Subjective typography/legibility aesthetics on the live GBA
title background are additionally verified by visual screenshot inspection.

## TC-GRADO-OP-MOVIE-SYNC-001: Uncut 2,432-frame OP movie BGM synchronization and Restoration of Grado core-cast cut-ins and Lord name sprites

- **Feature / originating issue:** `grado-title-opening-op` /
  [issue #600](https://github.com/laqieer/fireemblem8-expansion/issues/600).
- **Supported configuration or artifact:** modern AAPCS source checkout with
  `FE8_PROJECT=restoration-of-grado` (`primary`, `en-backup`, `ja-backup`,
  `zh-Hans-backup`), Python 3, Pillow, `tools/gbagfx/gbagfx`, the supported
  ARM toolchain, and headless libmGBA; negative controls use
  `FE8_PROJECT=default` and `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=reference`.
- **Prerequisites and clean starting state:** run from the repository root
  with `tools/gbagfx/gbagfx` built. Build the Restoration of Grado `primary`
  ROM (`make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=release MODERN_ABI=aapcs`)
  before running embedded-ROM and live libmGBA assertions with
  `GRADO_REQUIRE_LIVE_ROM=1`.

### Actions

1. Build `make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=release MODERN_ABI=aapcs -j$(nproc)`.
2. Run
   `GRADO_REQUIRE_LIVE_ROM=1 python3 -B -m unittest scripts.assets.tests.test_grado_title_opening_op -v`
   (omit `GRADO_REQUIRE_LIVE_ROM=1` for host-only PNG/TSA/palette/OAM/ARM
   verification without a built ROM).

### Expected result

`examples/restoration-of-grado/project.mk` omits the truncated
`providers/data_opanim.c` override (which previously cut `ProcScr_OpAnim` from
`2,432` frames to `1,040` frames and broke `SONG_THE_VALIANT` synchronization)
and wires `src/data/data_opanim_gfx.c=examples/restoration-of-grado/providers/data_opanim_gfx.c`
across all four non-reference Grado profiles (`primary`, `en-backup`,
`ja-backup`, `zh-Hans-backup`). Under `graphics/op_anim/grado/`, all five
character 11-bank (`176`-color = `352`-byte) `.pal` files convert via `gbagfx`
with index `0` (`0x7C1F`) reserved per bank; all eight `256x160` Lord canvases
(`OpAnimDuessel`, `Blur1..3`, `OpAnimAmelia`, `Blur1..3`) convert to `8,192`-byte
`.4bpp` streams with tile `0` all-zero transparent (`bytes(32)`), `.map.bin`
tile indices strictly `<= 255` (preventing `Blur2` `dst[i] += 0x100` from
carrying into `HFLIP` bit 10), palette banks `<= 10`, and widening horizontal
motion-blur spans; all five `512x160` dual-sheet close-up and scroll-in sets
(`OpAnimDuesselClose1/2`, `OpAnimAmeliaClose1/2`, `OpAnimCormag/2`,
`OpAnimKnoll/2`, `OpAnimNatasha/2`) stay within `<= 511` tiles and populate
their active `BG_HOFS` screen columns; and `duessel_amelia_name.png` (`32x136`,
`68` tiles = `2,176` B) encodes blurred and sharp 1D OAM italic serif
`"Duessel"` (`80x16`, right-aligned near `x=80`) and `"Amelia"` (`56x16`,
left-aligned near `x=0`) sprites. In the built `primary` ROM and live headless
`libmGBA`, all replaced `data_opanim_gfx` payloads link byte-for-byte while
returning Grado allies (`L'Arachel`, `Saleh`, `Tethys`) remain preserved;
`OBJ_VRAM0 + 0x08C0` (`0x060108C0`) matches `duessel_amelia_name.4bpp` across
`en`, `ja`, and `zh-Hans`; unskipped `ProcScr_OpAnim` executes all eight
character cut-in slots (`cutin_hit_mask == 0x7FF`), hits `OpAnimGatherUnitsMain`
within frames `1,752..1,764` and `OpAnimFaceMontageBegin` within frames
`1,965..1,976`, and completes within frames `2,428..2,440` with
`gMPlayInfo_BGM1` status `0x000000DB` (matching stock uncut FE8); and the live
GBA PPU renders pixel-exact `"Duessel"` (`x=152..231, y=136..151`), `"Amelia"`
(`x=8..63, y=136..151`), and six distinct non-zero scroll-in framebuffers.

### Negative control

`FE8_PROJECT=default` and `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=reference`
omit `providers/data_opanim_gfx.c` and keep stock `src/data/data_opanim_gfx.c`
(`Ephraim`, `Eirika`, `Joshua`, `Seth`, `Myrrh`, and `eph_eirika_name.png`)
untouched; the pre-fix `1,040`-frame cut sequence (`gather_frame=365`,
`montage_frame=577`, `end_bgm_status=0xFF`) fails `op_frames`, `gather_frame`,
`montage_frame`, `end_bgm_status == 0x000000DB`,
and `cutin_hit_mask`; and non-zero tile `0`, `Blur2` `tid > 255`, or vertically
flipped PPU name strips fail their respective assertions.

### Interactions and save compatibility

Project-scoped under `examples/restoration-of-grado/project.mk`,
`examples/restoration-of-grado/providers/`, and `graphics/op_anim/grado/`.
Dependencies and conflicts: none (`none`). Zero changes to `src/`, zero
EWRAM/IWRAM delta, and preserves Grado schema v1
(`EXPANSION_SAVE_COMPAT_EPOCH=256`).

### Automation

- `GRADO_REQUIRE_LIVE_ROM=1 python3 -B -m unittest scripts.assets.tests.test_grado_title_opening_op -v`
  verifies 11-bank palettes, `256x160` / `512x160` tile/TSA/BG_HOFS invariants,
  1D OAM name sprites, ROM payload embedding, live `OBJ_VRAM0 + 0x08C0` across
  `en`/`ja`/`zh-Hans`, exact `2,432`-frame BGM synchronization, and live PPU
  rendering of `"Duessel"` and `"Amelia"`.

### Cleanup and limitations

Temporary build-local test directories under `build/` are removed automatically
on test exit. Subjective character-illustration aesthetics remain supplementary
visual inspection alongside the deterministic format, VRAM, frame-timing, BGM,
and pixel-exact PPU checks.

## TC-GRADO-MAPS-001: Restoration of Grado 22-chapter maps, tilesets, interactive landmarks, and enemy faction names

- **Feature / originating issue:** `grado-native-visuals` /
  [issue #567](https://github.com/laqieer/fireemblem8-expansion/issues/567).
- **Supported configuration or artifact:** Restoration of Grado primary release
  profile (`FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary`) and
  default vanilla negative control (`FE8_PROJECT=default`).
- **Prerequisites and clean starting state:** repository root with Python 3,
  the modern `arm-none-eabi` toolchain, and libmGBA for native visual checks.

### Actions

1. Run
   `python3 -m unittest scripts/assets/tests/test_grado_maps_overhaul.py scripts/assets/tests/test_grado_visuals.py -v`.
2. Run the Restoration of Grado slice verifiers (`m1`–`m6`, `m9`, `m10`) across
   `check-maps`, `check-roster`, `check-anchors`, `check-assets`, and
   `check-native`.
3. Build the primary ROM with
   `make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary -j$(nproc)`.
4. Run `python3 -m unittest tools.gba-playtest.tests.test_grado_visuals_native -v`.

### Expected result

All 22 chapters (`CH-00`..`CH-FINAL`) use setting-matched vanilla FE8 tileset
tuples (`obj1Id, obj2Id, paletteId, tileConfigId, objAnimId`): indoor chapters
(`CH-05` Lyon's Library, `CH-05X`, `CH-10`, `CH-12`, `CH-17`, `CH-18`, `CH-18X`)
use Castle Interior (`TC3`, `obj1Id=24, tileConfigId=26`), `CH-08` uses Desert
(`TC6`), `CH-07` uses Mountain Fortress (`TC4`), town chapters (`CH-06`, `CH-09`,
`CH-14`, `CH-15`) use Town (`TC2`), `CH-00`/`CH-02` use Mausoleum/Fort (`TC5`),
`CH-FINAL` uses Dark Sanctuary (`TC8`), and outdoor chapters use Plains (`TC1`)
with time-of-day palettes (`2`/`56`/`76`/`91`). Every metatile in all 21 `.mar`
maps, `CH02.tmx`, and every chapter `MapChange` replacement table resolves to a
valid non-`TERRAIN_NONE` terrain in that chapter's own `TileConfiguration`, with
zero legacy broken `TC1` metatiles (`3`, `20`, `21`). Every placed
`TERRAIN_HOUSE`, `TERRAIN_VILLAGE_REGULAR`, and `TERRAIN_CHEST_FULL` across all
22 maps has a matching interactive location event. `CH-00` has zero dead-end
cracked walls and awards tiered Cortege survivor items; `CH-01` `(8,5)` House
awards `ITEM_LANCE_JAVELIN`; `CH-02` `(14,5)` is a full treasure chest awarding
`ITEM_BOOSTER_HP` with `ITEM_CHESTKEY` availability and `sGradoCh02MapChanges`;
`CH-04` has paved West-escape road markers at `(0,3..5)`, trilingual guidance,
and civilian evacuation rewards. Across all 205 red `UnitDefinition` entries,
every generic monster uses `0x0255` (`Monster`/`魔物`), every generic brigand
uses `0x02DE` (`Brigand`/`山贼`), and zero generic enemy slots carry Link-Arena
`0x0267` or mislabeled human/monster names.

### Negative control

`FE8_PROJECT=default` keeps vanilla FE8 chapter data, stock `characters.json`,
and vanilla maps completely untouched; `test_grado_maps_overhaul.py` fails if
any chapter reverts to broken `TC1` metatiles (`3`/`20`/`21`), drops an
interactive House/Village/Chest location event, or assigns Soldier/Link-Arena
names to monster or brigand slots.

### Interactions and save compatibility

Project-scoped under `examples/restoration-of-grado/` and
`graphics/map/layout/grado/`. Preserves Grado schema v1
(`EXPANSION_SAVE_COMPAT_EPOCH=256`), existing `CH-00`/`CH-02` native visual
probe coordinates and movement distances, cumulative campaign gold anchors, and
all default vanilla FE8 build outputs.

### Automation

- `python3 -m unittest scripts/assets/tests/test_grado_maps_overhaul.py scripts/assets/tests/test_grado_visuals.py -v`
  verifies all 22 tileset tuples, metatile/MapChange terrain validity,
  interactive House/Village/Chest bindings, chapter-specific map/event fixes,
  and enemy faction class-to-name alignment across all 205 red units.
- `python3 -m unittest tools.gba-playtest.tests.test_grado_visuals_native -v`
  verifies live ARM7TDMI map rendering, terrain probes, and movement behavior.

### Cleanup and limitations

Temporary build-local outputs live under `build/` and are excluded from version
control. Automated tests verify structural metatile validity, walkability,
location-event parity, economy/clearability invariants, and live ROM rendering;
subjective map aesthetics remain supplementary visual review.


## TC-GRADO-PORTRAITS-001: Verify adapterVersion 2 (96x80) Grado portraits and NPC/enemy portrait bindings

- **Feature / originating issue:** Restoration of Grado portrait overhaul /
  [#566](https://github.com/laqieer/fireemblem8-expansion/issues/566)
- **Supported profile / artifact:** `FE8_PROJECT=restoration-of-grado`
  (`primary`, `en-backup`, `ja-backup`, `zh-Hans-backup`) and default
  `assets/manifest.json` negative control

### Prerequisites

Clean repository checkout with `Pillow` available for PNG inspection and the
standard Python test environment.

### Actions

1. Run `python3 -m unittest scripts/assets/tests/test_grado_visuals.py`.
2. Run `python3 examples/restoration-of-grado/m1/verify_m1_slice.py check-roster`
   and `python3 examples/restoration-of-grado/m2/verify_m2_slice.py check-portraits`
   through `m6/verify_m6_slice.py check-portraits`.
3. Build `make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary`
   and visually verify dialogue scenes (`Odo`, `Perrin`, `Reva`, `Rein`,
   `Ingrid`, `Vera`, generic enemies, and `CH-04` civilians).

### Expected result

All 27 original Grado portraits use `adapterVersion: 2` (`96x80` full dialogue
bust, `mainBytes: 3840`), pack row 9 (`y=72..79`) and outer `16x32` shoulders
so busts sit flush on dialogue boxes with zero floating gap, match `mouthClosed`
pixel-for-pixel at `(mx * 8, my * 8)`, keep unstored top margins and TSA tile
`(9, 0)` transparent, assign `portrait = 0` (native Class Cards) to generic
`CH-00` enemies (`0x66`, `0x67`), assign vanilla villager portraits (`96`/`90`/
`97`/`93`) to `CH-04` civilians, and remove `[FID_Vendor]` from dialogue
catalogs.

### Negative control

Default `assets/manifest.json` emits zero `portrait_Grado*` symbols and retains
all `adapterVersion: 1` portrait packages untouched; shifting an anchor by 1
tile fails `verify_m2_slice.py check-portraits`.

### Interactions and save compatibility

Extends `FormattedPortraitPackageKind` additively with `adapterVersion: 2`
while preserving `adapterVersion: 1`; no save layout, compatibility epoch, or
default-project ROM changes.

### Automation

`scripts/assets/tests/test_grado_visuals.py`,
`examples/restoration-of-grado/m2/verify_m2_slice.py`, and
`tools/gba-playtest/tests/test_portrait_generated_mouth_runtime.py`
(`test_v2_portrait_ppu_rendering_and_row9_control_on_arm`) assert every PNG,
palette, anchor, 2D VRAM tileset tile, baseline row, generic Class Card,
civilian portrait, catalog binding, and live `libmGBA` GBA 2D OBJ PPU
rendering (row 9, outer shoulders, closed/talking mouth, half/closed blink,
`FACE_DISP_FLIPPED`, and a row-9 packing removal negative control)
deterministically. Aesthetic pixel-art quality remains verified by manual
visual inspection.

### Cleanup and limitations

Temporary generation directories under `build/` are removed automatically by
`test_grado_visuals.py`. Aesthetic art judgment is verified visually rather
than by pixel hash.


## TC-GRADO-MAPS-002: Coherent multi-tile map arrangement, landmark integrity, and 22-chapter ground walkability

- **Feature / originating issue:** `grado-native-visuals` /
  [issue #593](https://github.com/laqieer/fireemblem8-expansion/issues/593).
- **Supported configuration or artifact:** Restoration of Grado primary release
  profile (`FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary`) and
  default vanilla negative control (`FE8_PROJECT=default`).
- **Prerequisites and clean starting state:** repository root with Python 3,
  Pillow, NumPy, the modern `arm-none-eabi` toolchain, and libmGBA for native
  runtime checks.

### Actions

1. Run
   `python3 -B -m unittest scripts.assets.tests.test_grado_maps_overhaul scripts.assets.tests.test_grado_visuals -v`.
2. Run the Restoration of Grado slice verifiers (`m1`–`m6`, `m9`, `m10`) across
   `check-maps`, `check-anchors`, `check-assets`, and `check-native`.
3. Run `python3 -B -m unittest discover -s examples/restoration-of-grado/wiki -p 'test_*.py' -v`
   and `python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate`.
4. Build `make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary -j$(nproc)`
   and run `python3 -B -m unittest tools.gba-playtest.tests.test_grado_visuals_native -v`.

### Expected result

All 22 Restoration of Grado maps (`CH00`–`CHFINAL`, 21 `.mar` layouts plus
`CH02.tmx`) use coherent learned-adjacency metatile arrangements (`>= 15`
distinct metatiles per map and `0` broken directional 8x8 border-edge
transitions across all 21 `.mar` maps against the vanilla FE8 tileset corpus)
rather than single-tile terrain stamping: every outdoor
`TERRAIN_VILLAGE_REGULAR` gate sits at the bottom-center `(gx, gy)` of its
ordered FE8 multi-tile gated village structure (`3x3` in `TC1`/`TC6`, `3x2` in
`TC2`) with `TERRAIN_TILE_2E` non-gate roof/wall tiles and a matching
full-footprint `3x3`/`3x2` `TERRAIN_RUINS_REGULAR` pillage `MapChange`, `CH08`
uses ordered `2x2` desert oasis pools (`((660, 597), (692, 629))`), every
indoor `TC3` castle map omits leftover outdoor mini-fort sprite `128`
(`TERRAIN_FORT`), `CH17` features an authentic `Ch8Map`-derived southwest
sunken water basin (`TERRAIN_WATER`) and `CH10` places Boss Weiss on an indoor
tribunal throne (`624`) so Enemy Phase `Sleep` and Player Phase `Restore`
execute cleanly, and every `Vendor`/`Armory` event resolves to
`TERRAIN_VENDOR`/`TERRAIN_ARMORY` (base or 2D `MapChange`). Across all 22
chapters and all brace-parsed `UnitDefinition` entries, every unit stands on
passable terrain under its own class's `movCostTable[0]`, every interactive
`Village`, `House`, `Chest`, `Vendor`, `Armory`, and `Seize` target is
reachable on starting terrain by ground infantry from the chapter's initial
player deployment slots (`*DeploySlots` / `sGradoCh00PlayerUnits`), zero
`AI_B_04`/`AI_B_05` pillagers can destroy a village on Turn 1 Enemy Phase, all
20 mandatory chapters pass `M9` chronological no-grind economy and legal-turn
clearability (`staff_casts >= 1`, `restores >= 1`), and all 107 trilingual wiki
pages (`zh-Hans`, `en`, `ja`, with 100% `TERRAIN_CHAR` coverage) and 22
annotated Live Game Map PNGs validate cleanly.

### Negative control

`FE8_PROJECT=default` keeps all stock FE8 maps and chapter data untouched;
`test_grado_maps_overhaul.py` fails closed when two roof tiles inside a
`3x3`/`3x2` village block are swapped, when terrain-preserving river, mountain,
or indoor-wall metatiles are swapped into a broken directional transition, when
a village pillage `MapChange` is truncated to `1x2`, when indoor `TC3` metatile
`128` is reintroduced, when a non-first flat `DeploySlots` unit is placed on
impassable terrain, when an `AI_B_04` brigand can reach a village in `<= MOV`
on Turn 1, or when impassable walls isolate a chapter objective from initial
ground deployment.

### Interactions and save compatibility

Project-scoped under `examples/restoration-of-grado/` and
`graphics/map/layout/grado/`. Dependencies and conflicts: none (`none`).
Preserves Grado schema v1 (`EXPANSION_SAVE_COMPAT_EPOCH=256`), `CH-00`/`CH-02`
native visual sample points and `coordinates.json` contracts, and all default
vanilla FE8 builds.

### Automation

- `python3 -B -m unittest scripts.assets.tests.test_grado_maps_overhaul -v`
  verifies ordered `3x3`/`3x2` multi-tile village templates and full-footprint
  ruins `MapChange` blocks, indoor `TC3` tile cleanliness, metatile diversity,
  2D `MapChange` shop terrain parity, per-class `movCostTable[0]` spawn
  validity across all `UnitDefinition` arrays, initial-deployment ground BFS
  reachability, Turn-1 `AI_B_04` pillager counterplay, and failure-injection
  negative controls.
- `python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-native` and
  `python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-native`
  verify 22-chapter tactical clearability, economy/chest/shop invariants, and
  playable alpha campaign execution.
- `python3 -B -m unittest discover -s examples/restoration-of-grado/wiki -p 'test_*.py' -v`
  verifies trilingual (`zh-Hans`, `en`, `ja`) wiki parity and GBA pixel-level
  map rendering.

### Cleanup and limitations

Temporary build and wiki-validation directories are removed automatically on
test exit. Subjective map composition aesthetics remain supplementary visual
inspection alongside the deterministic structural, walkability, combat-balance,
and pixel-decoding checks.


## TC-GRADO-MAPS-003: Indoor/outdoor landmark polish, shadow and carpet invariants, CH08 desert treasures, and CH09 playable Arena

- **Feature / originating issue:** `grado-native-visuals` /
  [issue #597](https://github.com/laqieer/fireemblem8-expansion/issues/597).
- **Supported configuration or artifact:** Restoration of Grado primary release
  profile (`FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary`) and
  default vanilla negative control (`FE8_PROJECT=default`).
- **Prerequisites and clean starting state:** repository root with Python 3,
  Pillow, NumPy, the modern `arm-none-eabi` toolchain, and libmGBA for native
  runtime checks.

### Actions

1. Run `python3 -B -m unittest scripts.assets.tests.test_grado_maps_overhaul -v`.
2. Run `python3 examples/restoration-of-grado/m3/verify_m3_slice.py check-native`,
   `python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-native`,
   and `python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-native`.
3. Run `python3 -B -m unittest discover -s examples/restoration-of-grado/wiki -p 'test_*.py' -v`
   and `python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate`.
4. Build `make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary -j$(nproc)`
   and run `python3 -B -m unittest tools.gba-playtest.tests.test_grado_visuals_native -v`
   plus `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_m10_playable_alpha -v`.

### Expected result

All 22 Restoration of Grado maps (`CH00`–`CHFINAL`) contain zero
`TERRAIN_WALL_DAMAGED` (`754`) obstacles; `CH02.tmx` centers its `3x2` yellow
Throne Dais at `x = 13..15` without unbacked left-shadow tiles at `(12, 2..3)`;
`TC1` outdoor maps exclude crater/ring (`196`, `197`, `228`, `229`) and unclosed
brown-dirt blemish metatiles, while `CH07` (`TC4`) uses continuous subpalette-2
green meadow without straight-cut subpalette-4 dirt seams; indoor `TC3` maps
contain zero `TERRAIN_HOUSE` tiles, use framed `TERRAIN_STAIRS` (`419`) on
`CH05 (3, 2)` / `CH05X (7, 8)` / `CH18 (16, 10)` and `TERRAIN_PILLAR` (`719`) on
`CH17 (10, 2)` with `VisitCommandUsability` enabled when a `TILE_COMMAND_VISIT`
event is registered, confine carpets to complete single-layer gold-bordered
rectangles, and contain zero orphaned `547` brace pedestals or unbacked
directional floor shadows; `TC2` maps (`CH06`, `CH09`, `CH14`, `CH15`) enclose
all indoor thrones, pillars, and chests inside intact `TERRAIN_WALL_REGULAR`
rooms with `389` (`TERRAIN_STAIRS`) entrances and zero indoor-floor-to-outdoor
leaks, and `CH09` stamps the complete `3x3` `Ch5Map` Colosseum at
`(12..14, 8..10)` with playable `TERRAIN_ARENA_REGULAR` (`647`) at `(13, 10)`;
`CH08` uses closed `2x2` diamond desert oases (`((660, 597), (692, 629))`) and
implements 5 `AREA` Desert Hidden Treasures (`EVFLAG_TMP(26..30)`: `100%` for
`CA_THIEF`/`CLASS_THIEF`/`CLASS_ROGUE`, `NextRN_100() < GetUnitLuck(gActiveUnit)`
for living blue non-Phantom units, and `ClearFlag` retry on miss or ineligible
unit); all 107 trilingual wiki pages (`zh-Hans`, `en`, `ja`) and 22 map PNGs
validate cleanly; and live `libmGBA` `legal_full_22ch` (`22/22`) and
`legal_main_20ch` (`20/20`) complete through `MNC4` and `CharacterEndings`.

### Negative control

`FE8_PROJECT=default` and `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=reference`
leave stock FE8 maps and menus untouched; `M3` rejects enemy, Phantom, dead /
`0`-HP, and `RN >= GetUnitLuck` desert discovery while resetting `EVFLAG_TMP`;
and `test_grado_maps_overhaul.py` fails closed when `TERRAIN_WALL_DAMAGED`,
`TC1` crater blemishes, `CH07` subpalette-4 dirt cuts, indoor `TC3`
`TERRAIN_HOUSE` / stray rugs / orphaned `547` pedestals / unbacked shadows,
`TC2` indoor-floor-to-outdoor leaks, or clipped `CH09` Arena tiles are
injected.

### Interactions and save compatibility

Project-scoped under `examples/restoration-of-grado/` and
`graphics/map/layout/grado/`. Dependencies and conflicts: none (`none`).
Preserves Grado schema v1 (`EXPANSION_SAVE_COMPAT_EPOCH=256`), `M9` economy and
clearability, `M10` 22-chapter and 20-chapter live campaign clearability, and
default vanilla FE8 builds.

### Automation

- `python3 -B -m unittest scripts.assets.tests.test_grado_maps_overhaul -v`
  verifies all 22 maps across all landmark, seam, shadow, pedestal, carpet,
  `TC2` hall enclosure, `CH07` palette, `CH08` oasis/treasure, and `CH09` Arena
  invariants plus failure-injection negative controls.
- `python3 examples/restoration-of-grado/m3/verify_m3_slice.py check-native`,
  `python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-native`,
  and `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_m10_playable_alpha -v`
  verify runtime `GradoCh08_TryFindDesertTreasure`, indoor `VisitCommandUsability`,
  22-chapter economy, and live `libmGBA` `legal_full_22ch` + `legal_main_20ch`
  campaign completion.
- `python3 -B -m unittest discover -s examples/restoration-of-grado/wiki -p 'test_*.py' -v`
  verifies all 107 trilingual (`zh-Hans`, `en`, `ja`) wiki pages and 22 map PNGs.

### Cleanup and limitations

Temporary build and wiki-validation directories are removed automatically on
test exit. Subjective map aesthetics remain supplementary visual inspection
alongside deterministic pixel/seam, runtime, and wiki parity checks.

## TC-GRADO-MAPS-004: Harmonized tile edge transitions, grass halos, closed clearings, and directional shadow backing

- **Feature / originating issue:** `grado-native-visuals` /
  [issue #608](https://github.com/laqieer/fireemblem8-expansion/issues/608).
- **Supported configuration or artifact:** Restoration of Grado primary release
  profile (`FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary`) and
  default vanilla negative control (`FE8_PROJECT=default`).
- **Prerequisites and clean starting state:** repository root with Python 3,
  Pillow, NumPy, the modern `arm-none-eabi` toolchain, and libmGBA for native
  runtime checks.

### Actions

1. Run `python3 -B -m unittest scripts.assets.tests.test_grado_maps_overhaul -v`.
2. Run `python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-native`
   and `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_m10_playable_alpha -v`.
3. Run `python3 -B -m unittest discover -s examples/restoration-of-grado/wiki -p 'test_*.py' -v`
   and `python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate`.
4. Run `python3 scripts/check_docs.py --check` and `python3 scripts/artifact_guard.py --index`.

### Expected result

Across all 22 Restoration of Grado maps (`CH00`–`CHFINAL`):
all continuous terrains (`TERRAIN_PLAINS` including `>= 192` mountain foothills,
`TERRAIN_ROAD`, `TERRAIN_FOREST`, `TERRAIN_SAND`, `TERRAIN_DESERT`,
`TERRAIN_FLOOR_REGULAR`, `TERRAIN_WALL_REGULAR`, `TERRAIN_FENCE_REGULAR`,
`TERRAIN_PEAK`, `TERRAIN_MOUNTAIN`, `TERRAIN_CLIFF`, `TERRAIN_RIVER`,
`TERRAIN_WATER`, `TERRAIN_SEA`, and `TERRAIN_BRIDGE_REGULAR`) satisfy observed
vanilla FE8 directional 8x8 4bpp subtile compatibility (decoded in memory from
committed `ObjectType*.png` sources) across all 22 maps with no `< 192` cutoff;
`TC2` town maps (`CH06`, `CH09`, `CH14`, `CH15`) wrap every grass-emitting cell
(`TERRAIN_PLAINS` lawn `128`, `TERRAIN_FOREST`, and grass-backed `Vendor`,
`Armory`, `Village`, and `Colosseum/Arena` borders) in matching directional
grass-to-stone `TERRAIN_ROAD` fringes (`457`, `489`, `521`, `522`, `553`,
`554`, `555`, `585`, `586`, `488`, `519`, `458`, `490`, `426`, `427`) with zero
chopped grass-to-bare-stone cutoffs, zero orphan grass fringes without an
adjacent grass-emitting tile, zero non-lawn dirt/cliff-scrap `TERRAIN_PLAINS`
metatiles (`45`, `132`, `133`, `209`, `302`), and zero unbacked directional
road shadows (`422`, `454`, `461`, `486` require a west wall/fence; `548`,
`549`, `520`, `580` require a north/south wall, fence, stairs, or shop/arena
doorway); `TC1` outdoor maps (`CH01`, `CH03`, `CH04`, `CH11`, `CH13`, `CH16`)
and `CH07` (`TC4`) exclude unbacked canopy-corner shadow, orphan half-arc, and
unused high-ID plains metatiles (`161`, `170`, `171`, `174`, `175`, `593`,
`624`), satisfy observed vanilla FE8 16-bit subtile border continuity across all
interior `TERRAIN_PLAINS` pairs and closed `2x2`/`3x2` light-green clearings,
and frame `CH04 (0, 3..5)` with the `3`-tile west-edge road curb (`760`, `790`,
`792`); `CH02.tmx` uses clean stone wall caps and south-wall shadows
`756`/`664`/`824` without grass-tuft `665`/`762` leaks or legacy wall seams;
`CH08 (15..16, 1)` maintains `TERRAIN_SAND` continuity (`433`); `CH17 (10, 3)`
uses pillar base shadow `815` below Prayer Stele `719`; all 107 trilingual wiki
pages (`zh-Hans`, `en`, `ja`) and 22 map PNGs validate cleanly; and `M9` (`22/22`)
plus `M10` live `libmGBA` (`22/22` + `20/20`) campaigns pass uninterrupted.

### Negative control

`FE8_PROJECT=default` leaves stock FE8 maps untouched, and
`test_grado_maps_overhaul.py` fails closed when a `TC2` grass-to-stone fringe
is chopped (`CH06 (14, 0) -> 516` or `CH09 (0, 4) -> 516`), an unbacked `422`
left-shadow road is placed (`CH15 (12, 0)` or `CH14 (13, 4)`), an orphan grass
fringe appears without a grass body (`CH06 (17, 10) -> 522`, `CH09 (1, 0) -> 521`,
or `CH09 (13, 4) -> 521`), an unbacked canopy-corner shadow (`170` on
`CH07 (2, 3)` or `171` on `CH07 (11, 7)`), mismatched grass cap / forest shadow
(`82` on `CH11 (3, 2)` or `161` on `CH11 (7, 0)`), unclosed clearing (`70` on
`CH11 (8, 0)`), high-ID `TC1` plains seam (`742 -> 745` on `CH11 (0..1, 10)` or
`CH16 (18..19, 10)`, or disallowed `593`/`624`), or non-plains seam (`CH03`
forest `816 -> 99`, `CH00` `TC5` floor `814 -> 821`, `CH05X` `TC3` wall `985`,
or `CHFINAL` `TC8` truncated floor stain `884 -> 946`) is reintroduced, or
grass-tuft road shadows (`665`, `762`) are restored under `CH02` castle walls.

### Interactions and save compatibility

Project-scoped under `examples/restoration-of-grado/` and
`graphics/map/layout/grado/`. Dependencies and conflicts: none (`none`).
Preserves Grado schema v1 (`EXPANSION_SAVE_COMPAT_EPOCH=256`), `M9` economy and
clearability, `M10` 22-chapter and 20-chapter live campaign clearability, and
default vanilla FE8 builds.

### Automation

- `python3 -B -m unittest scripts.assets.tests.test_grado_maps_overhaul -v`
  verifies all `TC-GRADO-MAPS-001` through `TC-GRADO-MAPS-004` positive
  invariants and failure-injection negative controls.
- `python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-native`
  and `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_m10_playable_alpha -v`
  verify 22-chapter economy/turn clearability and live `libmGBA` campaign clears.
- `python3 -B -m unittest discover -s examples/restoration-of-grado/wiki -p 'test_*.py' -v`
  verifies all 107 trilingual (`zh-Hans`, `en`, `ja`) wiki pages and 22 map PNGs.

### Cleanup and limitations

Temporary build and wiki-validation directories are removed automatically on
test exit. Subjective map aesthetics remain supplementary visual inspection
alongside deterministic subtile-seam, shadow-backing, runtime, and wiki checks.



