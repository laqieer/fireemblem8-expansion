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
vanilla Eirika/Ephraim Lord entries; Grado uses stock `src/opanim-main.c`
paired with `examples/restoration-of-grado/providers/data_opanim_gfx.c` so all
12 Face Montage segments render with Grado's cast (`TC-GRADO-OP-MOVIE-SYNC-001`). The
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
exclude Grado's visual/opening providers (`data_titlescreen.c`,
`localized_ui_graphics.c`, `data_opanim_gfx.c`, `gamecontrol.c`, `opinfo.c`), keeping stock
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
`2,432`-frame sequence synchronized with `SONG_THE_VALIANT` and replaces all
eight first-half hero cut-ins (`Core 5 + Vera, Perrin, Reva`), Lord names, and
all eleven non-returning second-half Face Montage portraits under
`TC-GRADO-OP-MOVIE-SYNC-001` and `TC-OPANIM-OBJWIN-001`
([#600](https://github.com/laqieer/fireemblem8-expansion/issues/600),
[#609](https://github.com/laqieer/fireemblem8-expansion/issues/609)).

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
and stock `src/opanim-main.c` paired with
`examples/restoration-of-grado/providers/data_opanim_gfx.c` (`TC-GRADO-OP-MOVIE-SYNC-001`),
preserving `PROC_LABEL(99)` for button skip.
In headless libmGBA on the built `primary` ROM, starting New Game across EN,
JA, and ZH-Hans never spawns `gProcScr_OpSubtitle` (`saw_opsubtitle == false`)
while flowing directly into `EventScrWM_Prologue_Beginning` -> CH-00
(`gProc_BMapMain`, `gPlaySt.chapterIndex == 0`).

### Negative control

`FE8_PROJECT=default` and
`FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=reference` omit
`providers/gamecontrol.c` and `providers/data_opanim_gfx.c`, and stock
`src/gamecontrol.c` / `src/data/data_opanim_gfx.c` retain `StartIntroMonologue`
and all vanilla FE8 hero cut-ins untouched.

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

## TC-OPANIM-OBJWIN-001: Modern GCC OpAnim Face Montage OAM window table preservation

- **Feature / originating issue:** `grado-title-opening-op` /
  [issue #609](https://github.com/laqieer/fireemblem8-expansion/issues/609).
- **Supported configuration or artifact:** modern `arm-none-eabi` AAPCS builds
  across `FE8_PROJECT=default` and `FE8_PROJECT=restoration-of-grado` (`primary`,
  `reference`, `en-backup`, `ja-backup`, `zh-Hans-backup`) plus archival
  `make legacy`.
- **Prerequisites and clean starting state:** run from the repository root with
  Python 3, the supported `arm-none-eabi` toolchain, and headless `libmGBA`.

### Actions

1. Run
   `python3 -B -m unittest scripts.assets.tests.test_grado_title_opening_op.GradoTitleOpeningOpTests.test_data_aa6bfa_obj_window_tables_preserve_full_oam_entries -v`.
2. Build both `make MODERN_CONFIG=release MODERN_ABI=aapcs -j$(nproc)` (`FE8_PROJECT=default`)
   and `make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=release MODERN_ABI=aapcs -j$(nproc)`,
   then run `GRADO_REQUIRE_LIVE_ROM=1 python3 -B -m unittest scripts.assets.tests.test_grado_title_opening_op -v`.

### Expected result

Compiling `src/data/data_AA6BFA.c` with modern `arm-none-eabi-gcc` (`-std=gnu11 -O2`)
emits complete packed `u16 count` + `struct OamObject objects[N]` symbols for
all six Opening Face Montage OAM window tables:
`Obj_OpanimTitleFlyInSeg2ObjWindow` (`count=2`, `14` B),
`Obj_OpanimTitleFlyInSeg3ObjWindow` (`count=7`, `44` B),
`Obj_OpanimTitleFlyInSeg4ObjWindow` (`count=3`, `20` B),
`Obj_OpanimTitleFlyInSeg10ObjWindow` (`count=8`, `50` B),
`Obj_OpanimTitleFlyInSeg9ObjWindow` (`count=9`, `56` B), and
`Obj_OpanimTitleFlyInSeg12ObjWindow` (`count=8`, `52` B), with every OAM entry
preserving exact `(shape | y, size | x, 0x03C0)` words (ORed with `OAM0_WINDOW`
at runtime by `PutSpriteExt`). In live `libmGBA` on **both** the stock
`FE8_PROJECT=default` (or `reference`) ROM and the Restoration of Grado
`primary` ROM, all twelve `OpAnimTitleFlyInSeg1..12` segments render non-black
face window pixels (`>= 5,500` pixels per segment), Marisa's bottom-right
quadrant in `Seg 2` is unclipped (`>= 3,500` non-black pixels), and all four
vertical column windows in `Seg 10` render completely (`>= 4,000` non-black
pixels per column), with replaced segments (`Seg 1, 3, 4, 5, 8, 10`) rendering
distinctly on Grado while 100%-returning segments (`Seg 2, 6, 7, 9, 11, 12`)
match stock byte-for-byte.

### Negative control

Compiling the pre-fix GNU zero-length array definition
(`struct OamObjectList { u16 count; struct OamObject objects[0]; } __attribute__((packed));`)
under `arm-none-eabi-gcc -std=gnu11 -O2` discards all brace-initialized OAM
entries down to `2` bytes (`len(raw) == 2 < 2 + count * 6`) and fails
`_validate_oam_window_symbol`; pre-fix builds rendered `0` non-black pixels
across `Seg 2, 3, 6, 7, 8, 9, 11` and sliced black cutouts in `Seg 10`.

### Interactions and save compatibility

Fixes `src/data/data_AA6BFA.c` across both `FE8_PROJECT=default` and
`FE8_PROJECT=restoration-of-grado` while preserving exact archival 2-byte symbol
sizes (`14, 44, 20, 50, 56, 52` B). Zero RAM or save-compatibility impact
(`EXPANSION_SAVE_COMPAT_EPOCH=256` unchanged).

### Automation

- `GRADO_REQUIRE_LIVE_ROM=1 python3 -B -m unittest scripts.assets.tests.test_grado_title_opening_op -v`
  verifies ARM `.rodata` symbol sizes/words, the `objects[0]` negative control,
  and live `libmGBA` PPU window rendering across all 12 Face Montage segments.

### Cleanup and limitations

Temporary build-local test directories under `build/` are removed automatically
on test exit.

## TC-GRADO-OP-MOVIE-SYNC-001: Uncut 2,432-frame OP movie BGM synchronization and Restoration of Grado core-cast cut-ins and Lord name sprites

- **Feature / originating issue:** `grado-title-opening-op` /
  [issue #600](https://github.com/laqieer/fireemblem8-expansion/issues/600),
  [issue #609](https://github.com/laqieer/fireemblem8-expansion/issues/609).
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

`examples/restoration-of-grado/project.mk` omits custom `providers/data_opanim.c`
and `providers/opanim-main.c` overrides (running stock uncut `src/data/opanim.c`
and stock `src/opanim-main.c`) and wires
`src/data/data_opanim_gfx.c=examples/restoration-of-grado/providers/data_opanim_gfx.c`
across all four non-reference Grado profiles (`primary`, `en-backup`,
`ja-backup`, `zh-Hans-backup`). Under `graphics/op_anim/grado/`, all eight
first-half character 11-bank (`176`-color = `352`-byte) `.pal` files (`Duessel`,
`Amelia`, `Cormag`, `Vera`, `Knoll`, `Natasha`, `Perrin`, `Reva` — Core 5 +
Original 3) convert via `gbagfx` with index `0` (`0x7C1F`) reserved per bank;
all eight `256x160` Lord canvases (`OpAnimDuessel`, `Blur1..3`, `OpAnimAmelia`,
`Blur1..3`) convert to `8,192`-byte `.4bpp` streams with tile `0` all-zero
transparent (`bytes(32)`), `.map.bin` tile indices strictly `<= 255`
(preventing `Blur2` `dst[i] += 0x100` from carrying into `HFLIP` bit 10),
palette banks `<= 10`, and widening horizontal motion-blur spans; all eight
`512x160` dual-sheet close-up and scroll-in sets (`OpAnimDuesselClose1/2`,
`OpAnimAmeliaClose1/2`, `OpAnimCormag/2`, `OpAnimVera/2`, `OpAnimKnoll/2`,
`OpAnimNatasha/2`, `OpAnimPerrin/2`, `OpAnimReva/2`) stay within `<= 511` tiles
and populate their active `BG_HOFS` screen columns; all eleven second-half
`OpAnimFace<Name>.png` + `.pal` + `Shadow.png` sets (`Ingrid`, `Halric`, `Reva`,
`Vera`, `Odo`, `Rein`, `Elna`, `Weiss`, `Falk`, `Perrin`, `Roderich`) fit
strictly inside their target segment `OAM0_WINDOW` bounds both for portraits
(`dx=0`) and under `PutSpriteExt`'s `+4px` shadow translation (`dx=4, dy=0`);
and `duessel_amelia_name.png` (`32x136`, `68` tiles = `2,176` B) encodes blurred and
sharp 1D OAM italic serif `"Duessel"` (`80x16`) and `"Amelia"` (`56x16`)
sprites. In the built `primary` ROM and live headless `libmGBA`, all `90`
replaced `data_opanim_gfx` symbols (`57` first-half + `33` second-half) and all
`72` preserved returning `OpAnimFace*` symbols (`Marisa`, `Ewan`, `Tethys`,
`Gerik`, `LArachel`, `Dozla`, `Vanessa`, `Tana`, `Colm`, `Neimi`, `Artur`,
`Franz`, `Duessel`, `Selena`, `Glen`, `Knoll`, `Cormag`, `Amelia`, `Natasha`,
`Valter`, `Riev`, `Caellach`, `Lyon`, `Vigarde`) link byte-for-byte;
`OBJ_VRAM0 + 0x08C0` (`0x060108C0`) matches `duessel_amelia_name.4bpp` across
`en`, `ja`, and `zh-Hans`; unskipped `ProcScr_OpAnim` executes all eight
character cut-in slots (`cutin_hit_mask == 0x7FF`), renders non-black visible
portraits across all twelve `OpAnimTitleFlyInSeg1..12` segments, hits
`OpAnimGatherUnitsMain` within frames `1,752..1,764` and `OpAnimFaceMontageBegin`
within frames `1,965..1,976`, and completes within frames `2,428..2,440` with
`gMPlayInfo_BGM1` status `0x000000DB` (matching stock uncut FE8); and the live
GBA PPU renders pixel-exact `"Duessel"`, `"Amelia"`, six distinct non-zero
scroll-in framebuffers, and twelve distinct non-black Face Montage segments.

### Negative control

`FE8_PROJECT=default` and `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=reference`
omit `providers/data_opanim_gfx.c` and keep stock `src/data/data_opanim_gfx.c`
(`Ephraim`, `Eirika`, `Joshua`, `L'Arachel`, `Seth`, `Myrrh`, `Saleh`, `Tethys`,
vanilla `OpAnimFace*`, and `eph_eirika_name.png`) untouched; the pre-fix
`1,040`-frame cut sequence fails `op_frames`, `gather_frame`, `montage_frame`,
`end_bgm_status == 0x000000DB`, and `cutin_hit_mask`; and non-zero tile `0`,
`Blur2` `tid > 255`, out-of-window `OpAnimFace*` pixels, miswired ROM symbols,
or vertically flipped PPU name strips fail their respective assertions.

### Interactions and save compatibility

Project-scoped under `examples/restoration-of-grado/project.mk`,
`examples/restoration-of-grado/providers/data_opanim_gfx.c`, and
`graphics/op_anim/grado/`, paired with the `src/data/data_AA6BFA.c` OAM window
fix (`TC-OPANIM-OBJWIN-001`). Dependencies: `TC-OPANIM-OBJWIN-001`. Conflicts:
none (`none`). Zero EWRAM/IWRAM delta, and preserves Grado schema v1
(`EXPANSION_SAVE_COMPAT_EPOCH=256`).

### Automation

- `GRADO_REQUIRE_LIVE_ROM=1 python3 -B -m unittest scripts.assets.tests.test_grado_title_opening_op -v`
  verifies 8-hero 11-bank palettes, `256x160` / `512x160` tile/TSA/BG_HOFS
  invariants, 11 `OpAnimFace*` window-fit bounds, 1D OAM name sprites, 90+72 ROM
  symbol payloads, live `OBJ_VRAM0 + 0x08C0` across `en`/`ja`/`zh-Hans`, exact
  `2,432`-frame BGM synchronization, and live PPU rendering of `"Duessel"`,
  `"Amelia"`, all 8 cut-ins, and all 12 Face Montage segments.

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


## TC-GRADO-PORTRAIT-MOUTH-001: Verify 3-frame aligned FE8-style talking mouths for all 27 new Grado portraits

- **Feature / originating issue:** `formatted-portrait-package` /
  [#612](https://github.com/laqieer/fireemblem8-expansion/issues/612)
- **Supported profile / artifact:** `FE8_PROJECT=restoration-of-grado`
  `FE8_PROJECT_PROFILE=primary` (`en`, `ja`, `zh-Hans`; 32 MiB; epoch 256),
  plus `adapterVersion: 1` and 6-frame `adapterVersion: 2` compatibility
  controls in `scripts/assets/tests/test_manifest.py`

### Prerequisites

Clean repository checkout with Python 3, Pillow, host C compiler, modern
`arm-none-eabi` toolchain, and `libmGBA`.

### Actions

1. Run `python3 -B -m unittest scripts.assets.tests.test_manifest scripts.assets.tests.test_grado_visuals -v`.
2. Run `python3 -B -m unittest tools.gba-playtest.tests.test_portrait_generated_mouth_runtime -v`.
3. Build `make expansion-modern-rom FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=release MODERN_ABI=aapcs -j$(nproc)`
   and visually verify CH-02 Ingrid dialogue talking animation alongside all 27
   original Grado portrait sheets.

### Expected result

All 27 original Grado portraits (`graphics/portraits/grado/*`) declare
`"mouthHalf": [64, 80, 32, 16]` alongside `mouthClosed` and `mouthOpen`, pack
1,536-byte `mouth.4bpp == (open + half + closed) * 2` with zero ROM/RAM growth,
keep `mouthClosed == main_mouth` with 3 distinct speaking states, align
`mouthHalf` and `mouthOpen` compactly over each character's drawn resting
mouth (`4 <= diff_px <= 24`, bounding box `<= 8x4` with `mouthHalf` nested
inside `mouthOpen`), clip zero `32x16` tile border pixels (`border_diff == 0`),
and introduce zero harsh outline-black (`palette idx 1`, luminance `< 25`)
rectangles. Both host `portrait_mouth_driver.c` (`three-state`) and target-ROM
ARM7TDMI `libmGBA` PPU (`portrait_v2_render_runtime.c`) prove `src/face.c::FaceMouth_Loop`
cycles all 3 distinct mouth frames cleanly.

### Negative control

`adapterVersion: 1` rejects `mouthHalf` and retains 2-state `(open, open, closed)`
compatibility; omitting `mouthHalf` on `adapterVersion: 2` preserves 2-state
fallback; invalid `mouthHalf` coordinates fail manifest validation; shifting any
Grado mouth anchor horizontally by 1 tile fails alignment (`diff > 48`); and
introducing outline-black (`idx 1`) or border-clipping mouth pixels fails
`test_grado_visuals.py`.

### Interactions and save compatibility

Additive optional `mouthHalf` on `adapterVersion: 2` preserves `adapterVersion: 1`,
existing aliases, `1536`-byte `mouth.4bpp` size, and save compatibility (epoch
256 / schema v1, no save format changes).

### Automation

- `python3 -B -m unittest scripts.assets.tests.test_manifest scripts.assets.tests.test_grado_visuals -v`
  — `scripts/assets/tests/test_manifest.py`, `scripts/assets/tests/portrait_mouth_driver.c`,
  `scripts/assets/tests/test_grado_visuals.py`.
- `python3 -B -m unittest tools.gba-playtest.tests.test_portrait_generated_mouth_runtime -v`
  — `tools/gba-playtest/tests/test_portrait_generated_mouth_runtime.py`,
  `tools/gba-playtest/tests/c/portrait_v2_render_runtime.c`.

### Cleanup and limitations

Temporary build and unittest directories are cleaned up automatically on
teardown. Subjective pixel-art polish is verified visually across resting,
half-open, and wide-open composites in addition to automated structural,
palette, border, alignment, and live GBA PPU assertions.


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
`CH08` (`TC6`) connects its northeast ruins tuft `(14..15, 1..2)` via
`(295, 232 / 264)`, frames the East Oasis `((660, 597), (692, 629))` bottom
shoreline `(14..16, 8..9)` with `(66, 66, 198)` over `(273, 273, 433)`, uses
inner corner `235` at `(1, 7)`, and has zero per-8px half-edge green-to-sand
cuts across all natural, oasis, palm, and ruins-south boundaries; `CH17 (10, 3)`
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
`CH16 (18..19, 10)`, or disallowed `593`/`624`), non-plains seam (`CH03`
forest `816 -> 99`, `CH00` `TC5` floor `814 -> 821`, `CH05X` `TC3` wall `985`,
or `CHFINAL` `TC8` truncated floor stain `884 -> 946`), or `CH08` `TC6`
green-to-sand / oasis-shoreline cut (`(15, 1) -> 433` or `(15..16, 8) -> (813, 433)`)
is reintroduced, or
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

## TC-GRADO-CHAPTER-FEASIBILITY-001: 22-chapter mission feasibility, multi-turn village counterplay, and Turn-1 NPC survival

- **Feature / originating issue:** `grado-native-visuals` /
  [issue #647](https://github.com/laqieer/fireemblem8-expansion/issues/647).
- **Supported configuration or artifact:** Restoration of Grado primary release
  profile (`FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary`)
  across Easy, Normal, and Hard difficulties, plus default vanilla negative
  control (`FE8_PROJECT=default`).
- **Prerequisites and clean starting state:** repository root with Python 3,
  Pillow, host GCC, modern `arm-none-eabi` toolchain, and `libmGBA`.

### Actions

1. Run `python3 -B -m unittest scripts.assets.tests.test_grado_maps_overhaul -v`.
2. Run native Grado slice checks covering modified chapters (`m1`, `m2`, `m4`,
   `m5`, `m6`, `m9`).
3. Build `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=release MODERN_ABI=aapcs`
   and run live headless `libmGBA` verification on CH-01 (confirming Village 1
   `(5,4)` and Village 2 `(11,7)` survive through Turn 3 / Turn 4 Player Phase
   so Amelia can visit `(11,7)` and recruit Reva), CH-04 (`grado-m2-ch04-play-suspend`
   and `resume-to-ch05`), and CH-13 (`grado-m5-ch13-baldric-equipable-live`).

### Expected result

Across all 22 Restoration of Grado chapters (`CH00`–`CHFINAL`):
every `AI_B_04`/`AI_B_05`/`AI_B_11` village/chest pillager allows the chapter's
actual starting player squad to reach or intercept every village before pillage
(in CH-01, X1 at `(11,2)` and X2 at `(15,1)` with `AI_A_00, AI_B_11` wait Turn 1
so Village 1 `(5,4)` cannot be pillaged before Turn 3 EP and Village 2 `(11,7)`
cannot be pillaged before Turn 4 EP, allowing Amelia at 4 Mov to recruit Reva
even if Duessel retired in CH-00); zero Green NPCs face a Turn-1 lethal (`>= HP`)
attack on Easy, Normal, or Hard (and unreachable Turn-1 Green NPCs such as CH-04
`CIV-02`/`CIV-03`/`Rein` take `< HP` combined Turn-1 damage); red persuadable
`CHAR` targets on Green-NPC maps (`CH-13` Old-Guard Wyverns) hold defensive AI
(`AI_A_03, AI_B_03`) rather than killing refugees on Turn 1; and all timed
chapter objectives (`CH-09`, `CH-10`, `CH-15`, `CH-18`, `CH-18X`) and escort
Rescue `Con <= Aid` constraints (`CH-11`, `CH-15`, `CH-16`) fit within chapter
turn budgets.

### Negative control

`FE8_PROJECT=default` leaves vanilla FE8 chapters untouched. In
`test_grado_maps_overhaul.py`, reverting any fixed chapter defect — CH-01 X2 to
`(15,7)`/`AI_B_04` or X1 to `(7,4)`/`AI_B_04`, CH-02 `CENTRAL` Oathsworn Fighter
`(10,3)`/`AI_A_00, AI_B_00` or Thief `(10,6)`, CH-04 Bael `(16,8)` or Mercenary
`AI_A_00, AI_B_00` / `AI_A_00, AI_B_03`, CH-09 Brigand `(4,3)`, CH-10 Assassins
`(2,6)`/`(14,6)`, CH-11 Brigand `(8,4)`, CH-13 Old-Guard Wyverns `AI_A_00, AI_B_00`
/ `AI_A_00, AI_B_03` or Gargoyle `(12,4)`, CH-14 Cavalier `(11,5)` or Myrmidon
`(14,7)`, CH-16 Gorgon `AI_A_00, AI_B_00`, CH-18 Paladin/Hero `(6,10)`/`(13,10)`,
or CH-FINAL Draco Zombie `(6,5)` / Gorgon `(5,5)`/`AI_A_00, AI_B_00` (on Normal
and Hard) / Paladin `(14,9)` — as well as Brave, crit-only, autolevel-roll,
chest-theft, ending-turn, and CH-15 pickup-budget boundary mutations fail closed
deterministically.

### Interactions and save compatibility

Project-scoped under `examples/restoration-of-grado/src/ch*_events.c`.
Dependencies and conflicts: none (`none`). Preserves Grado schema v1
(`EXPANSION_SAVE_COMPAT_EPOCH=256`), zero ROM/RAM expansion, and default
vanilla FE8 builds.

### Automation

- `python3 -B -m unittest scripts.assets.tests.test_grado_maps_overhaul.GradoMapsOverhaulTests.test_tc_grado_chapter_feasibility_001_all_22_chapters_missions_and_npc_survival -v`
  verifies all 22 chapters' multi-turn village and eligible chest pillage
  counterplay (matching `AiGetChestUnlockItemSlot`), Turn-1 Green NPC survival
  across Easy/Normal/Hard and opening-event faction transitions (`CH-02`
  `CENTRAL`/`COUNCIL`/`LOCAL`) under FE8's complete `bmbattle.c` combat upper
  bound (per-stage `GetAutoleveledStatIncrease` variance/rounding, promoted &
  Hard bonuses, stat caps, WTA/Reaver, effectiveness, `IA_BRAVE`, 3x crits &
  `IA_NEGATE_CRIT`, and `AI_A_03..05`/stay-flag semantics), persuadable-squad
  safety, Blue-Phase ending-turn timed/two-leg escort budgets, and 32 pre-fix /
  boundary failure-injection negative controls.
- Grado M1/M2/M4/M5/M6/M9/M10 native harnesses and live `libmGBA` scenarios
  (including M10's zero-cheat 22-chapter `legal_full` and 20-chapter
  `legal_main` campaigns) prove compiled event and runtime behavior on the
  built 32 MiB release ROM.

### Cleanup and limitations

Temporary build directories under `build/` are excluded from version control
and removed cleanly. Deterministic tactical feasibility checks complement live
`libmGBA` playthrough verification.

## TC-START-INFO-SCREEN-001: Modern start-game 1st info screen for default framework and Restoration of Grado

- **Feature / originating issue:** `grado-title-opening-op` /
  [issue #624](https://github.com/laqieer/fireemblem8-expansion/issues/624).
- **Supported configuration or artifact:** modern AAPCS builds for
  `FE8_PROJECT=default` (`debug` and `release`),
  `FE8_PROJECT=restoration-of-grado` (`primary`, `en-backup`, `ja-backup`,
  `zh-Hans-backup`), and `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=reference`;
  archival lane (`FE8_EXPANSION_MODERN_BUILD=0` / `make legacy`) negative control.
- **Prerequisites and clean starting state:** repository root with Python 3,
  Pillow, `tools/gbagfx/gbagfx`, `tools/preproc/preproc`, the modern
  `arm-none-eabi` toolchain, and headless `libmGBA`. Build the default modern
  release ROM (`make expansion-modern-rom MODERN_CONFIG=release MODERN_ABI=aapcs`)
  and Restoration of Grado primary ROM
  (`make expansion-modern-rom FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=release MODERN_ABI=aapcs`)
  before running live assertions with `START_INFO_REQUIRE_LIVE_ROM=1`.

### Actions

1. Run `python3 scripts/assets/start_info_screen.py --check`.
2. Run
   `START_INFO_REQUIRE_LIVE_ROM=1 python3 -B -m unittest scripts.assets.tests.test_start_info_screen -v`
   (omit `START_INFO_REQUIRE_LIVE_ROM=1` for host + `gbagfx` + ARM-object
   checks without built ROMs).
3. Run
   `python3 -B -m unittest scripts.modernize.tests.test_expansion_config.ProjectBootFingerprintSelectionTests -v`.
4. Run `make expansion-modern-boot-check expansion-modern-title-check MODERN_CONFIG=release MODERN_ABI=aapcs`,
   `make expansion-modern-boot-check expansion-modern-title-check MODERN_CONFIG=debug MODERN_ABI=aapcs`,
   `make expansion-modern-boot-check expansion-modern-title-check FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=release MODERN_ABI=aapcs`,
   and `make expansion-modern-boot-check expansion-modern-title-check FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=debug MODERN_ABI=aapcs`.

### Expected result

Committed assets under `graphics/op_anim/expansion/StartInfoScreen.{png,pal}`,
`StartInfoScreenBG{0,1}.tsa.bin` (default modern framework) and
`graphics/op_anim/grado/StartInfoScreen.{png,pal}`,
`StartInfoScreenBG{0,1}.tsa.bin` (Restoration of Grado) match
`scripts/assets/start_info_screen.py --check` byte-for-byte, use CRLF JASC
`.pal` files converting to 32-byte `.gbapal` palettes, stay strictly under the
`768`-tile (`0x6000`-byte) BG0-screenbase VRAM cap (`212` and `299` tiles),
reserve tile `0` as all-transparent, render 100%-opaque BG1 notices with zero
transparent bleed, and place BG0's pulsing `"Press any button to continue."`
prompt strictly inside `y = 136..155` over BG1's pure-white backing. The default
screen states that this is a fan project built on the
`laqieer/fireemblem8-expansion` framework and displays
`github.com/laqieer/fireemblem8-expansion`; the Restoration of Grado screen
states that Restoration of Grado is a bundled example project of the
`laqieer/fireemblem8-expansion` framework, reminds players of the trilingual
(`EN / JA / ZH-Hans`) player walkthrough and game-data wiki and bug reports /
feedback via GitHub Issues & Discussions, and displays
`github.com/laqieer/fireemblem8-expansion`. ARM-compiled objects (building the complete `scaninc` INCBIN derivative closure
before preprocessing) embed `expansion/StartInfoScreen*` for
`src/data/data_opanim_gfx.c` with `FE8_EXPANSION_MODERN_BUILD=1` and
`grado/StartInfoScreen*` for `examples/restoration-of-grado/providers/data_opanim_gfx.c`.
`MODERN_BOOT_FINGERPRINT` resolves to `tools/gba-playtest/fingerprints/boot.json`
for `default` and `reference`, and to `examples/restoration-of-grado/boot_fingerprint.json`
for all four non-`reference` Grado profiles; `MODERN_TITLE_FINGERPRINT` resolves
to `examples/restoration-of-grado/title_progression_primary_{debug,release}.json`
for Grado `primary`, and both propagate into `expansion-modern-shifted-check`.
In live headless `libmGBA`, both ROMs match their decoded BG1 PPU models
byte-for-byte at frame 120 (`fnv1a64-rgb24:7d53a2ed2b18cdc4` default;
`fnv1a64-rgb24:952fa4d5be045d7a` Grado), pulse BG0 strictly in `y >= 136` at
frame 154 with zero top-region corruption, retain the unchanged BG1 notice
(`y < 136`) at frame 209 when no button is pressed, fade the entire `y < 136`
notice region to black by frame 209 when `A` is pressed, and pass
`expansion-modern-boot-check` and `expansion-modern-title-check` (with default
frames 300/600/900 unchanged).

### Negative control

Compiling `src/data/data_opanim_gfx.c` with `FE8_EXPANSION_MODERN_BUILD=0`
(archival lane) keeps vanilla `graphics/op_anim/OpAnimHealthSafetyScreen*`
byte-for-byte and legacy `tools/gba-playtest/fingerprints/title-progression.json`
remains untouched (`fnv1a64-rgb24:aa44dbf1d49c5808` at frame 120).
`test_start_info_screen.py` fails loudly on single-pixel hash tampering,
`> 768`-tile VRAM overflow, BG0 pixels leaking into `y < 136`, or BG1
transparent index `0` holes, and verifies the no-key control keeps `y < 136`
unchanged at frame 209; `ProjectBootFingerprintSelectionTests` fails closed when
`FE8_PROJECT_{BOOT,TITLE}_FINGERPRINT*` is supplied for `FE8_PROJECT=default`,
points outside `$(FE8_PROJECT_DIR)`, uses `..` parent traversal or an escaping
symlink, references a missing file, or contains multiple paths.

### Interactions and save compatibility

Modern-only default asset switch (`#if FE8_EXPANSION_MODERN_BUILD` in
`src/data/data_opanim_gfx.c`), project-scoped Grado override in
`examples/restoration-of-grado/providers/data_opanim_gfx.c`, and optional
`FE8_PROJECT_BOOT_FINGERPRINT` in `project_selection.mk` / `modern.mk`.
Dependencies: `ProcScr_GameEarlyStartUI`, `tools/gbagfx/gbagfx`,
`project_selection.mk`, `modern.mk`. Conflicts: none (`none`). Zero EWRAM/IWRAM
or save-layout impact (`EXPANSION_SAVE_COMPAT_EPOCH` unchanged).

### Automation

- `START_INFO_REQUIRE_LIVE_ROM=1 python3 -B -m unittest scripts.assets.tests.test_start_info_screen -v`
  verifies generator determinism, `gbagfx` conversion, decoded BG0/BG1 PPU
  bounds/hashes, negative controls, ARM-compiled modern/archival/Grado object
  payloads, Make fingerprint selection, and live `libmGBA` PPU rendering and
  button dismissal.
- `python3 -B -m unittest scripts.modernize.tests.test_expansion_config.ProjectBootFingerprintSelectionTests -v`
  verifies `FE8_PROJECT_BOOT_FINGERPRINT` resolution and fail-closed guards.

### Cleanup and limitations

Temporary build-local test directories under `build/` are removed automatically
on test exit. Subjective pixel-font legibility and visual polish are
supplemented by 1x and 3x live `libmGBA` screenshot inspection.

## TC-GRADO-ODO-SKIN-001: Keep Odo's portrait and OP Face Montage on a natural warm FE8 peach skin ramp separate from gold armor trim

- **Linked issue:** [#649](https://github.com/laqieer/fireemblem8-expansion/issues/649)
- **Profiles / artifacts:** `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary` (`MODERN_CONFIG=release` and unified `MODERN_CONFIG=debug`), plus Wiki `odo_full.gif` generated by `examples/restoration-of-grado/wiki/generate_wiki.py`.

### Prerequisites and starting state

Clean checkout with `graphics/portraits/grado/odo/odo.{png,pal}` and
`graphics/op_anim/grado/OpAnimFaceOdo.{png,pal}`, Python 3 with Pillow, and
`tools/gbagfx/gbagfx`.

### Actions

1. Run `python3 -B -m unittest scripts.assets.tests.test_grado_visuals.GradoVisualAssetTests.test_odo_skin_palette_is_warm_peach_and_synced_with_opanim -v`.
2. Run `python3 -B -m unittest scripts.assets.tests.test_grado_visuals.GradoVisualAssetTests.test_original_early_portrait_packages_generate_complete_valid_components -v` and `python3 -B -m unittest scripts.assets.tests.test_grado_title_opening_op -v`.
3. Optionally open Restoration of Grado `primary` unified `debug` ROM → `SELECT + R` → Page 2 → `Face Viewer` (`#12`) → step to Odo (FID 110), or inspect `odo_full.gif` on the Wiki.

### Expected result

- Palette entries `13` (`(248, 208, 152)`), `10` (`(232, 168, 112)`), and `9` (`(192, 120, 72)`) provide a warm 8-aligned GBA RGB555 FE8 peach skin ramp for Odo's face, ear, neck, minimug, eye-blink frames, 3-frame talking mouth frames, and coupled `OpAnimFaceOdo` portrait, strictly disjoint from his metallic gold armor trim (`14` = `(248, 224, 96)`, `12` = `(200, 176, 88)`).
- `OpAnimFaceOdo.pal` entries `1..15` and top 64×64 non-zero pixels match `odo.pal` and `odo.png` 100%, while preserving OAM window bounds and 3-frame talking-mouth / blink alignment.

### Negative control

Pre-fix `odo.{png,pal}` merged face skin pixels into armor gold indices `14` (`(248, 224, 96)`) and `12` (`(200, 176, 88)`) (`R - G == 24`, `B <= 96`), which fails the warm-skin separation assertions in `test_odo_skin_palette_is_warm_peach_and_synced_with_opanim`.

### Interactions and save compatibility

Project-scoped Restoration of Grado graphic assets only (`0`-byte impact on default core framework modern/release/archival builds, `0`-byte RAM/ROM growth, no save-format or compatibility epoch change). Dependencies: `examples/restoration-of-grado/assets/manifest.json`, `examples/restoration-of-grado/providers/data_opanim_gfx.c`, `examples/restoration-of-grado/wiki/render_portraits.py`. Conflicts: `none`.

### Automation

- `python3 -B -m unittest scripts.assets.tests.test_grado_visuals.GradoVisualAssetTests.test_odo_skin_palette_is_warm_peach_and_synced_with_opanim -v`
- `python3 -B -m unittest scripts.assets.tests.test_grado_visuals.GradoVisualAssetTests.test_original_early_portrait_packages_generate_complete_valid_components -v`
- `python3 -B -m unittest scripts.assets.tests.test_grado_title_opening_op.GradoTitleOpeningOpTests.test_grado_uncut_op_movie_graphics_and_lord_names_invariants -v`
- `python3 -B -m unittest examples/restoration-of-grado/wiki/test_generate_wiki.py -v`

### Cleanup and limitations

Temporary scratch directories are removed automatically by unittest. Subjective visual color harmony is supplemented by 6× magnified side-by-side palette inspection against vanilla FE8 Grado knights and fellow Restoration of Grado portraits.

## TC-GRADO-CH02-EVENTS-001: Verify CH-02 Capital Armory visuals/help/notice, Civic Hall blue-only one-shot area, Roderich Turn-2 withdrawal, Thief chest-loot/escape AI, and 22-chapter sibling fixes

- **Linked issue:** [#669](https://github.com/laqieer/fireemblem8-expansion/issues/669)
- **Profiles / artifacts:** `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary` (`en`, `ja`, `zh-Hans`; `32M`; `EXPANSION_SAVE_COMPAT_EPOCH=256`); negative control `FE8_PROJECT=default`.

### Prerequisites and starting state

Clean checkout with Python 3, Pillow, host GCC, modern `arm-none-eabi` toolchain, and `libmGBA`.

### Actions

1. Run `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_ch02_events -v` (with `GRADO_REQUIRE_LIVE_ROM=1` after building `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=release expansion-modern-rom`).
2. Run `python3 -B -m unittest scripts.assets.tests.test_grado_maps_overhaul -v`, `python3 examples/restoration-of-grado/m1/verify_m1_slice.py check-all`, `python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-native`, `python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-m9-emulator`, and `python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate`.
3. Optionally play CH-02 on hardware/mGBA: inspect the Armory at `(1, 10)` on Turn 1 (disabled `Armory` command displays closed-shop help info), observe Roderich and his two Honor Guards at `(12..14, 2)` withdraw up the northern staircase during Turn 2's scene alongside the Armory-open notice, wait with a blue unit inside Civic Hall `(9, 5)–(15, 8)` (triggers once for `+500G`), and observe enemy Thief `X7` dashing toward `(14, 5)` on Turn 1 EP, looting the Angelic Robe on Turn 2 EP, and escaping north at `(8, 0)` on Turn 5 EP.

### Expected result

- Project-scoped `graphics/map/grado/{ObjectType5.png,TileConfiguration5.S}` renders a genuine FE8 `TERRAIN_ARMORY` tile at CH-02 `(1, 10)` while leaving vanilla `graphics/map/{ObjectType5.png,TileConfiguration5.S}` untouched.
- Closed gated shops (CH-02 Armory before Turn 2/4/5 unlock, CH-09 Vendor before Visit, CH-15 Vendor after `REFUSE`) return `MENU_DISABLED (2)` and show trilingual `MenuFrozenHelpBox` help info (`UI-DESC-CH02-ARMORY-CLOSED-T{1,4,5}`, `UI-DESC-CH09-VENDOR-CLOSED`, `UI-DESC-CH15-VENDOR-CLOSED`), flipping to `MENU_ENABLED (1)` when open; CH-02's unlock scene focuses `(1, 10)` and shows `UI-NOTICE-CH02-ARMORY-OPEN` (`[A][X]`).
- CH-02 Civic Hall `AREA(EVFLAG_TMP(20), 9, 5, 15, 8)` (and CH-00 Omen Altar `AREA(EVFLAG_TMP(13), 3, 3, 5, 4)`) ignore non-blue units without burning their temporary flags, trigger once for blue units, and never duplicate rewards; CH-09 North Supply Depot covers the 5×2 plaza `(7, 1)–(11, 2)`.
- Roderich `(13, 2)` and his two Honor Guards `(12, 2)`, `(14, 2)` spawn on Turn 1 alongside Boss Drus `(14, 1)` and march north off-map during Turn 2's legitimacy scene (`pCharacterData == NULL` while Drus remains); CH-03 Baldric and CH-18 Lund withdrawals focus their units with `CAMERA_CAHR`/`CUMO_CHAR`/`DISA`.
- Enemy Thief `X7` spawns at `(9, 7)` with `{ AI_A_06, AI_B_05 }` and a 1-use Chest Key, advances to `(13, 5)` on EP1 without burning Civic Hall `EVFLAG_TMP(20)`, loots `(14, 5)` on EP2 (`ITEM_BOOSTER_HP` + `US_DROP_ITEM`), switches to `AI_B_0C` escape, and exits at `gRedAiEscapePoints[CHAPTER_L_2] = (8, 0)` on EP5.

### Negative control

- `FE8_PROJECT=default` keeps vanilla `ObjectType5.png`, `TileConfiguration5.S`, `src/bmmenu.c`, and `src/cp_data.c` unchanged (`TileConfiguration5.S` metatile `1020` stays `TERRAIN_NONE`).
- Non-blue actions inside CH-02 Civic Hall `(9, 5)–(15, 8)` or CH-00 Omen Altar `(3, 3)–(5, 4)` grant `0` gold and re-arm their temporary event flags; a second blue unit waiting inside Civic Hall grants `0` duplicate gold; CH-02 Armory / CH-09 Vendor / CH-15 Vendor return `MENU_DISABLED (2)` when closed and `MENU_NOTSHOWN (3)` on non-shop tiles.

### Interactions and save compatibility

Project-scoped under `examples/restoration-of-grado/` and `graphics/map/grado/` with zero impact on vanilla default or archival builds, zero new CJK glyphs (`1,017` segments / `4,431` release slots), and no save-format or compatibility epoch change (`EXPANSION_SAVE_COMPAT_EPOCH=256`). Dependencies: `examples/restoration-of-grado/providers/{bmmenu.c,cp_data.c,const_data_chapter_maps.c}`, `examples/restoration-of-grado/src/ch{00,02,03,09,18}_events.c`, `examples/restoration-of-grado/assets/maps/CH02.tmx`, `examples/restoration-of-grado/wiki/`. Conflicts: `none`.

### Automation

- `GRADO_REQUIRE_LIVE_ROM=1 python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_ch02_events -v`
- `python3 -B -m unittest scripts.assets.tests.test_grado_maps_overhaul -v`
- `python3 examples/restoration-of-grado/m1/verify_m1_slice.py check-all`
- `python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-native`
- `python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-m9-emulator`
- `python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate`

### Cleanup and limitations

Temporary build and emulator scratch directories are removed automatically on test exit. All gameplay, terrain, menu, help-box, withdrawal, area-event, and Thief loot/escape behaviors are deterministically verified in host C suites and live ARM7TDMI `libmGBA`.


## TC-GRADO-BANIM-PALETTES-001: Verify character battle animation palettes for the 8 new original Grado characters across all base and promoted classes

- **Feature / originating issue:** `grado-native-visuals` /
  [issue #679](https://github.com/laqieer/fireemblem8-expansion/issues/679).
- **Supported configuration or artifact:** Restoration of Grado playable release
  profiles (`FE8_PROJECT=restoration-of-grado`, `FE8_PROJECT_PROFILE=primary`,
  `en-backup`, `ja-backup`, `zh-Hans-backup`; `MODERN_CONFIG=release` and
  `MODERN_CONFIG=debug`); negative controls `FE8_PROJECT=default` and
  `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=reference`.
- **Prerequisites and clean starting state:** clean repository checkout with
  Python 3, `tools/gbagfx/gbagfx`, the supported modern `arm-none-eabi`
  toolchain, and headless `libmGBA` (for live ROM verification).

### Actions

1. Run
   `python3 examples/restoration-of-grado/assets/static/build_grado_banim_palettes.py --check`.
2. Build
   `make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=release MODERN_ABI=aapcs expansion-modern-rom -j$(nproc)`.
3. Run
   `GRADO_REQUIRE_LIVE_ROM=1 python3 -B -m unittest scripts.assets.tests.test_grado_banim_palettes -v`
   (omit `GRADO_REQUIRE_LIVE_ROM=1` for host-only palette/provider/ARM checks
   without a built ROM).

### Expected result

All 24 uncompressed 5-bank (`160`-byte) GBA BGR555 `.agbpal` sources under
`graphics/banim/character_palette/grado/` match
`examples/restoration-of-grado/assets/static/build_grado_banim_palettes.py`
byte-for-byte, cover all 8 new original Grado playable characters (`Odo`,
`Perrin`, `Reva`, `Rein`, `Vera`, `Falk`, `Halric`, `Elna`) across their
complete Tier-1 and dual Tier-2 promotion trees (`[1]=base`, `[3]=promo1`,
`[4]=promo2`), carry zero high-bit colors, preserve `Bank 4 == Bank 0` and dark
index-15 outlines, swap only class faction-colored indices across Banks `1..3`
(Enemy red, NPC green, Link Arena P4 slate) while retaining each character's
portrait/OP-art hair, skin, and secondary colors, differ from both generic
class Bank 0 and inherited vanilla character palettes, and round-trip cleanly
through `gbagfx` LZ77 compression. In the built `primary` ELF/ROM,
`banim_pal_head` sits at pinned `0x08EF8000` with `number == 132` and
`size == (_banim_pal_end - _banim_pal_start)`,
`character_battle_animation_palette_table` sits at `0x08EF8008` preserving all
108 stock entries (`0..107`) intact and appending Grado indices `108..131`
(`1`-based `0x6D..0x84`), all 24 `(character, class)` pairs resolve to exact
LZ77-compressed ROM payloads, and all returning FE8 allies retain identical
vanilla palette mappings. In live headless `libmGBA`, real Player-Phase battle
(`Odo` Armor Knight and `Vera` Mage F), real Enemy-Phase Green NPC battle
(`Rein` Thief Bank 2), and real `ClassChgSel` Master Seal promotion previews
(`Perrin` Paladin and Great Knight) write the exact Grado custom palettes into
GBA hardware OBJ Palette RAM (`0x050002E0`/`0x05000320`/`0x05000340`).

### Negative control

`FE8_PROJECT=default` and `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=reference`
exclude `providers/banim_pal_chara.c`, `providers/classchg-data.c`, and
`providers/data_banim_pal.c`, keeping stock `src/` 108-entry tables untouched;
stock `src/classchg-data.c` fails the 24-entry Grado palette mapping check
(Odo/Perrin/Halric point to vanilla indices `< 108`, while Reva/Rein/Vera/Falk/Elna
miss their Grado classes).

### Interactions and save compatibility

Project-scoped under `examples/restoration-of-grado/` and
`graphics/banim/character_palette/grado/` via `_GRADO_VISUAL_CODE_REPLACEMENTS`
in `examples/restoration-of-grado/project.mk`. Dependencies: `none`. Conflicts:
`none`. Zero EWRAM/IWRAM delta, zero floating ROM delta, zero save-format or
compatibility-epoch change (`EXPANSION_SAVE_COMPAT_EPOCH=256`), and zero
archival-lane impact.

### Automation

- `python3 examples/restoration-of-grado/assets/static/build_grado_banim_palettes.py --check`
- `GRADO_REQUIRE_LIVE_ROM=1 python3 -B -m unittest scripts.assets.tests.test_grado_banim_palettes -v`

### Cleanup and limitations

Temporary build and emulator scratch directories under `build/` are deleted
automatically on test exit. Subjective pixel-art harmony of the 24 sprites
against shipped portraits and OP character illustrations is additionally
verified via composite sprite-sheet visual inspection alongside automated
BGR555 hue-family, ROM-layout, and live GBA hardware OBJ Palette RAM checks.


## TC-GRADO-CHAPTER-DESTPOS-001: Verify all 22 Restoration of Grado chapters set accurate goal tile markers without stray (0,0) icons

- **Feature / originating issue:** `grado-native-visuals` /
  [issue #681](https://github.com/laqieer/fireemblem8-expansion/issues/681)
  (reported in Discussion #559 comment `#20864015`).
- **Supported configuration or artifact:** Restoration of Grado playable release
  and debug profiles (`FE8_PROJECT=restoration-of-grado`,
  `FE8_PROJECT_PROFILE=primary`, `en-backup`, `ja-backup`, `zh-Hans-backup`;
  standard & EZ-FLASH OMEGA); negative controls `FE8_PROJECT=default` and
  `FE8_PROJECT_PROFILE=reference`.
- **Prerequisites and clean starting state:** clean repository checkout with
  Python 3, host C compiler (`gcc`/`cc`), modern `arm-none-eabi` toolchain, and
  headless `libmGBA` (for live ROM verification).

### Actions

1. Run
   `python3 -B -m unittest scripts.assets.tests.test_grado_maps_overhaul.GradoMapsOverhaulTests.test_tc_grado_chapter_destpos_001_all_22_chapters_goal_tile_markers -v`.
2. Run `python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-native`.
3. Run `python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate`.
4. Build the `primary` release ROM and verify live map rendering on `CH-05X`
   (`saves/ch05x_unsent_letters.sav`) and `CH-15` (`saves/ch15_raustens_terms.sav`)
   in headless `libmGBA` or manual playtest.

### Expected result

All 12 non-destination chapters (`CH-00`, `CH-01`, `CH-05X`, `CH-07`, `CH-09`,
`CH-10`, `CH-12`, `CH-13`, `CH-17`, `CH-18`, `CH-18X`, `CH-FINAL`) explicitly
declare `.destPosX = 0xFF, .destPosY = 0` in
`examples/restoration-of-grado/providers/chapterdata.c`, and real
`src/bmudisp.c:PutChapterMarkedTileIconOam()` pushes `0` OAM icons (no stray
blinking mark on tile `(0, 0)`). All 10 destination chapters (`CH-02 (14,1)`,
`CH-03 (8,2)`, `CH-04 (0,4)`, `CH-05 (15,5)`, `CH-06 (17,6)`, `CH-08 (13,4)`,
`CH-11 (18,6)`, `CH-14 (16,2)`, `CH-15 (15,5)`, `CH-16 (1,6)`) declare
in-bounds, walkable coordinates matching their scripted `Seize(...)` or
escape/temple/banner `AREA(...)` events, and `PutChapterMarkedTileIconOam()`
pushes exactly `1` OAM icon (`0xC51`) at the exact destination pixel offset.
`examples/restoration-of-grado/wiki/data_loader.py` honors C zero-init semantics
(`0` default for omitted `destPosX`) and agrees with all 22 chapters.

### Negative control

Pre-fix `master @ f410312d7` `restoration-of-grado-primary.gba` held
`destPos=(0x00, 0)` on all 11 chapters omitting `.destPosX` (`CH-05X`, `CH-07`,
`CH-09`, `CH-10`, `CH-12`, `CH-13`, `CH-15`, `CH-17`, `CH-18`, `CH-18X`,
`CH-FINAL`); in `test_m10_playable_alpha.c`, zero-initialized `ROMChapterData`
slot `0x30` calls `PutChapterMarkedTileIconOam()` and pushes `0xC51` at `(0, 0)`,
and mutating `CH-05X` or `CH-15` to omit `.destPosX` fails
`test_grado_maps_overhaul.py`. `FE8_PROJECT=default` and
`FE8_PROJECT_PROFILE=reference` retain stock `src/data/chapter_settings.json`
(`destPosX: 255` on all 79 vanilla chapters).

### Interactions and save compatibility

Project-scoped under `examples/restoration-of-grado/providers/chapterdata.c`
and `examples/restoration-of-grado/wiki/data_loader.py`. Dependencies: `none`.
Conflicts: `none`. Zero EWRAM/IWRAM/ROM-size delta, zero save-format or
compatibility-epoch change (`EXPANSION_SAVE_COMPAT_EPOCH=256`), and zero
archival-lane impact.

### Automation

- `python3 -B -m unittest scripts.assets.tests.test_grado_maps_overhaul.GradoMapsOverhaulTests.test_tc_grado_chapter_destpos_001_all_22_chapters_goal_tile_markers -v`
- `python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-native`
- `python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_m10_playable_alpha.GradoM10PlayableAlphaTests.test_m10_native_continuous_22_chapter_alpha_paths_and_defect_regressions -v`
- `python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate`

### Cleanup and limitations

Temporary build and compilation scratch directories are removed automatically on
test exit. Automated CI checks deterministically verify all 22 chapters'
compiled `ROMChapterData.destPosX/Y` and `PutChapterMarkedTileIconOam()` OAM
behavior in host C and Python map/event audits; optional live target-ROM /
`libmGBA` map inspection on `CH-05X` and `CH-15` is a separate post-build /
manual verification step.


## TC-GRADO-CHAR-CLASS-SPECIES-001: Verify monster/human character-class and faction minimug consistency across all 22 Restoration of Grado chapters

- **Feature / originating issue:** `grado-native-visuals` /
  [issue #683](https://github.com/laqieer/fireemblem8-expansion/issues/683)
  (reported in Discussion #559 comment `#20864508`).
- **Supported configuration or artifact:** Restoration of Grado playable release
  and debug profiles (`FE8_PROJECT=restoration-of-grado`,
  `FE8_PROJECT_PROFILE=primary`, `en-backup`, `ja-backup`, `zh-Hans-backup`;
  standard & EZ-FLASH OMEGA); negative controls `FE8_PROJECT=default` and
  `FE8_PROJECT_PROFILE=reference`.
- **Prerequisites and clean starting state:** clean repository checkout with
  Python 3, host C compiler (`gcc`/`cc`), and modern `arm-none-eabi` toolchain.

### Actions

1. Run
   `python3 -B -m unittest scripts.assets.tests.test_grado_maps_overhaul.GradoMapsOverhaulTests.test_tc_grado_char_class_species_001_monster_and_human_consistency -v`.
2. Run
   `python3 -B -m unittest scripts.assets.tests.test_grado_maps_overhaul.GradoMapsOverhaulTests.test_tc_grado_chapter_feasibility_001_all_22_chapters_missions_and_npc_survival -v`.
3. Run `python3 examples/restoration-of-grado/m3/verify_m3_slice.py check-native`,
   `python3 examples/restoration-of-grado/m6/verify_m6_slice.py check-native`,
   and `python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate`.
4. Optionally inspect `CH-05X` (`saves/ch05x_unsent_letters.sav`) and
   `CH-FINAL` live on the rebuilt `primary` ROM.

### Expected result

Every generic monster character slot (`nameTextId == 0x0255` / `descTextId == 0x02B1`:
`0x8B`, `0x90`, `0x92`, `0x9E`, `0xA1`, `0xA8`, `0xAB`, `0xAD`) carries a monster
`defaultClass`, uses `miniPortrait == 4` (vanilla FE8 monster eye vortex), and
spawns exclusively with monster classes across all 22 chapters — specifically,
`CH-05X` `sGradoCh05xEnemies[0]` (`GRADO_CHAR_CH05X_PHANTOM` at `(5, 4)`) spawns
as `CLASS_MOGALL` with `ITEM_MONSTER_EVILEYE` (using authentic FE8 `CLASS_MOGALL`
class base/growth stats while keeping the 1–2 range magic tactical role instead of
human `CLASS_SHAMAN`), and `CH-FINAL` `sGradoChFinalMartyrWave[0]`
(`GRADO_CHAR_CHFINAL_ECHO_FOE` at `(15, 5)`) spawns as `CLASS_DEATHGOYLE` with
`ITEM_LANCE_SPEAR` (using authentic FE8 `CLASS_DEATHGOYLE` class base/growth stats
instead of human `CLASS_PALADIN`).
Every human character carries a human `defaultClass`, spawns exclusively with
human classes, never equips `ITYPE_MONSTER` weapons, and all 9 generic human
Grado enemy soldier/remnant slots (`0x89`, `0x8A`, `0x8E`, `0x94`, `0x95`,
`0x9F`, `0xA2`, `0xA6`, `0xAA`) use `miniPortrait == 3` (enemy soldier helmet)
rather than `miniPortrait == 4` (monster eye). `build_grado_characters.py`
regenerates `examples/restoration-of-grado/data/characters.json` identically.

### Negative control

Pre-fix `master @ f410312d7` spawned `GRADO_CHAR_CH05X_PHANTOM` as human
`CLASS_SHAMAN` in `CH-05X` and `GRADO_CHAR_CHFINAL_ECHO_FOE` as human
`CLASS_PALADIN` in `CH-FINAL`, assigned `miniPortrait == 4` to 9 human enemy
soldier slots, and assigned `miniPortrait == 1` (dragon head) to 6 non-dragon
monster slots. Mutating `CH-05X` back to `CLASS_SHAMAN`, `CH-FINAL` back to
`CLASS_PALADIN`, a human enemy to `CLASS_REVENANT`, a human soldier to
`miniPortrait == 4`, or a non-dragon monster to `miniPortrait == 1` fails
`test_grado_maps_overhaul.py`. `FE8_PROJECT=default` and
`FE8_PROJECT_PROFILE=reference` retain stock `src/data/characters.json`
untouched.

### Interactions and save compatibility

Project-scoped under `examples/restoration-of-grado/` (`src/ch05x_events.c`,
`src/chfinal_events.c`, `data/build_grado_characters.py`, `data/characters.json`).
Dependencies: `none`. Conflicts: `none`. Zero EWRAM/IWRAM/ROM-size delta, zero
save-format or compatibility-epoch change (`EXPANSION_SAVE_COMPAT_EPOCH=256`),
and zero archival-lane impact.

### Automation

- `python3 -B -m unittest scripts.assets.tests.test_grado_maps_overhaul.GradoMapsOverhaulTests.test_tc_grado_char_class_species_001_monster_and_human_consistency -v`
- `python3 -B -m unittest scripts.assets.tests.test_grado_maps_overhaul.GradoMapsOverhaulTests.test_tc_grado_chapter_feasibility_001_all_22_chapters_missions_and_npc_survival -v`
- `python3 examples/restoration-of-grado/m3/verify_m3_slice.py check-native`
- `python3 examples/restoration-of-grado/m6/verify_m6_slice.py check-native`
- `python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate`

### Cleanup and limitations

Temporary compile scratch directories are removed automatically on test exit.
Automated CI checks deterministically verify all 22 chapters' monster/human
character-class, weapon-species, minimug, and tactical feasibility invariants
in Python and host C; optional live target-ROM inspection on `CH-05X` and
`CH-FINAL` is a separate post-build / manual check.


## TC-GRADO-SHOP-TYPE-001: Verify all Restoration of Grado chapter shop map tiles, event types, and inventories match FE8 Armory/Vendor rules

- **Feature / originating issue:** `grado-native-visuals` /
  [issue #694](https://github.com/laqieer/fireemblem8-expansion/issues/694)
  (reported in Discussion #559 comment `#20911587`).
- **Supported configuration or artifact:** Restoration of Grado playable release
  and debug profiles (`FE8_PROJECT=restoration-of-grado`,
  `FE8_PROJECT_PROFILE=primary`, `en-backup`, `ja-backup`, `zh-Hans-backup`;
  standard & EZ-FLASH OMEGA); negative controls `FE8_PROJECT=default` and
  `FE8_PROJECT_PROFILE=reference`.
- **Prerequisites and clean starting state:** clean repository checkout with
  Python 3, host C compiler (`gcc`/`cc`), modern `arm-none-eabi` toolchain, and
  `libmGBA` for optional target-ROM runs.

### Actions

1. Run
   `python3 -B -m unittest scripts.assets.tests.test_grado_maps_overhaul.GradoMapsOverhaulTests.test_tc_grado_shop_type_001_all_chapter_shops_consistent -v`.
2. Run `python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-all`.
3. Run `python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-native`
   and `python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate`.
4. Optionally boot the rebuilt `primary` ROM and inspect `CH-02 (1,10)`,
   `CH-06 (2,2)`, `CH-08 (5,13)`, `CH-09 (19,3)`, `CH-14 (5,15)`,
   `CH-15 (4,2)`, `CH-16 (22,3)`, and `CH-16 (23,3)`.

### Expected result

All 8 authored Restoration of Grado chapter shops (4 Armories + 4 Vendors) have
exact 1:1 agreement across map terrain, location-event macro, action menu
command, and item `weaponType`:
- Every Armory (`CH-02 (1,10)`, `CH-08 (5,13)` TC6 `872`, `CH-14 (5,15)`,
  `CH-16 (22,3)` TC1 `900`) sits on `TERRAIN_ARMORY`, uses `Armory(...)` /
  `TILE_COMMAND_ARMORY`, exposes `Armory` (and not `Vendor`) in the action menu,
  and sells exclusively physical weapons (`ITYPE_SWORD`, `ITYPE_LANCE`,
  `ITYPE_AXE`, `ITYPE_BOW`).
- Every Vendor (`CH-06 (2,2)`, `CH-09 (19,3)`, `CH-15 (4,2)`, `CH-16 (23,3)`
  TC1 `836`) sits on `TERRAIN_VENDOR`, uses `Vendor(...)` /
  `TILE_COMMAND_VENDOR`, exposes `Vendor` (and not `Armory`) in the action menu,
  and sells exclusively magic tomes (`ITYPE_ANIMA`, `ITYPE_LIGHT`,
  `ITYPE_DARK`), staves (`ITYPE_STAFF`), and items (`ITYPE_ITEM`, including
  Door/Chest Keys, Vulneraries/Elixirs, and CH-16 Master Seal).
- `SCN-CH02-SHOP-OPEN.PART1` matches the pure-weapon CH-02 Armory stock across
  `en`, `ja`, and `zh-Hans` with zero missing CJK glyphs.

### Negative control

Pre-fix `master @ c9ca8c010` placed `CH-08 (3,11)` on `TERRAIN_VENDOR` (TC6
`871`) with `Vendor(...)` while selling physical weapons, and stocked
`ITYPE_ITEM` entries (`ITEM_VULNERARY`, `ITEM_DOORKEY`, `ITEM_CHESTKEY`,
`ITEM_ELIXIR`, `ITEM_MASTERSEAL`) inside `CH-02`, `CH-14`, and `CH-16`
Armories. Automated negative controls inject a Vendor tile (`871`) under an
Armory event, a physical weapon inside a Vendor list, non-weapon `ITYPE_ITEM` /
tome entries inside Armory lists, and an unpaired shop tile without an event,
verifying every case fails closed in both Python and host C. `FE8_PROJECT=default`
and `FE8_PROJECT_PROFILE=reference` retain stock FE8 shop lists untouched.

### Interactions and save compatibility

Project-scoped under `examples/restoration-of-grado/` and
`graphics/map/layout/grado/{CH08,CH16}.mar`. Dependencies: `none`. Conflicts:
`none`. Negligible `.rodata` delta, zero EWRAM/IWRAM delta, zero save-format or
compatibility-epoch change (`EXPANSION_SAVE_COMPAT_EPOCH=256`), and zero
archival-lane impact.

### Automation

- `python3 -B -m unittest scripts.assets.tests.test_grado_maps_overhaul.GradoMapsOverhaulTests.test_tc_grado_shop_type_001_all_chapter_shops_consistent -v`
- `python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-all`
- `python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-native`
- `python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate`

### Cleanup and limitations

Temporary compile scratch directories are removed automatically on test exit.
Automated checks deterministically verify all 22 chapters' shop map tiles,
event types, item `weaponType` categories, live ARM7TDMI CH-08 Armory / CH-16
Armory & Vendor menu execution, and trilingual wiki/text parity.

---

## TC-GRADO-STORY-BGCG-001: Story dialogue backgrounds (BG) and key event CGs across all 22 Restoration of Grado chapters

- **Feature / originating issue:** `grado-native-visuals` /
  [issue #711](https://github.com/laqieer/fireemblem8-expansion/issues/711).
- **Supported configuration or artifact:** Restoration of Grado primary release
  and debug profiles (`FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary`,
  plus `en-backup`, `ja-backup`, `zh-Hans-backup`); negative controls use
  `FE8_PROJECT=default` and `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=reference`.
- **Prerequisites and clean starting state:** clean repository checkout with
  Python 3, Pillow, NumPy, host GCC (`gcc -E`), `tools/gbagfx/gbagfx`, modern
  `arm-none-eabi` toolchain, and headless `libmGBA` (plus `mGBA` SDL + ARM GDB
  for `test_grado_visuals_native.py`).

### Actions

1. Run
   `python3 -B -m unittest scripts.assets.tests.test_grado_visuals scripts.assets.tests.test_grado_story_bg_cg scripts.localization.game_catalog.tests.test_grado_presentation_bgm -v`.
2. Build
   `make expansion-modern-rom FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=release MODERN_ABI=aapcs -j$(nproc)`
   and re-run with `GRADO_REQUIRE_LIVE_ROM=1 python3 -B -m unittest scripts.assets.tests.test_grado_story_bg_cg -v`.
3. Run
   `env -u GBA_PLAYTEST_HOST_ONLY python3 -B -m unittest tools.gba-playtest.tests.test_grado_visuals_native -v`.
4. Launch the built `primary` ROM in mGBA across CH-00 through CH-FINAL and
   visually inspect dialogue BGs, key Event CGs (`GRADO_CG_FUNERAL_OMEN`,
   `GRADO_CG_COUNCIL_DECREE`, `GRADO_CG_LYON_LETTERS`, `GRADO_CG_PHANTOM_CITY`,
   `GRADO_CG_DREAM_SEALED`, `GRADO_CG_TITLE`), and clean fade transitions back
   to the tactical map.

### Expected result

All 12 Restoration of Grado static carriers — 6 custom dialogue BGs
(`GRADO_BG_IMPERIAL_TOMB` `0x38`, `GRADO_BG_COUNCIL_HALL` `0x39`,
`GRADO_BG_LYON_LIBRARY` `0x3A`, `GRADO_BG_WHITE_TENTS` `0x3B`,
`GRADO_BG_WINTER_ROAD` `0x3C`, `GRADO_BG_PHANTOM_RIFT` `0x3D`) and 6 custom
10-part Event CGs (`GRADO_CG_FUNERAL_OMEN` `10`, `GRADO_CG_TITLE` `11`,
`GRADO_CG_COUNCIL_DECREE` `12`, `GRADO_CG_LYON_LETTERS` `13`,
`GRADO_CG_PHANTOM_CITY` `14`, `GRADO_CG_DREAM_SEALED` `15`) — are 240×160
indexed 6-bank opaque PNGs (`(pixel & 15) != 0`), with the 8 new `image_generation`
assets quantized via `--mode tile-cluster` to exact 5-bit GBA RGB555 colors and
strictly 1 palette bank per 8×8 tile, converting cleanly through
`scripts/gfxtools/tsa_generator.py` (`<= 640` tiles, 1,202 B TSA, banks `0..5`)
and `derive_visuals.py split-cg` (10 × `0x800` B partitions). All 8 new custom
binary payloads link in `.locale_data.grado_visuals` (`>= 0x09000000`) while
retaining `>= 128 KiB` lower floating ROM headroom below `0x08C00000` and
`gConvoBackgroundData` (`62 × 12` B) / `gCGDataTable` (`16 × 12` B) table sizes.
Preprocessed 32-bit `EventScr` CFG bytecode verification across all 22 chapters
proves every chapter invokes at least one valid BG or Event CG, all 6 custom BGs
and all 6 custom CGs are actively wired, every `BACG` uses valid `REMOVEPORTRAITS`
(`1`) or `EvtTextStartType2` (`2`) mode and valid IDs, every active BG/CG clears
with `CLEAN` before any `CUMO_CHAR`/`CUMO_AT`, `LOAD1`, `GIVEITEMTO`/`GIVEITEMTOMAIN`,
`CALL(EventScr_CommonPrep)`, `MNC2`/`MNC4`, or `ENDA`, and all existing
`TC-GRADO-PRESENTATION-001`, `TC-GRADO-RECRUIT-BGM-001`, and
`TC-GRADO-CURSOR-VISIBLE-001` invariants hold. Live ARM7TDMI `libmGBA` proves
CH-00 Opening decompresses `GRADO_CG_FUNERAL_OMEN` into BG3 VRAM (`0x06008000`)
and BG palettes `8..13` (`0x05000100..0x050001BF`) byte-for-byte and restores the
CH-00 tactical map cleanly via `CLEAN`.

### Negative control

`FE8_PROJECT=default` and `FE8_PROJECT_PROFILE=reference` omit all 12 Grado
BG/CG symbol families and preserve 54 stock BGs and 10 stock CGs untouched.
Synthetic EventScr bytecode mutations that omit `REMOVEPORTRAITS`/`EvtTextStartType2`,
reference unused hole `0x36` or out-of-range CG `16`, emit `CUMO_CHAR` while a BG
is active, or exit via `MNC2` without `CLEAN` fail `test_grado_story_bg_cg.py`
closed.

### Interactions and save compatibility

Project-scoped under `examples/restoration-of-grado/`, `graphics/bg/grado_*.png`,
`graphics/cg/grado_*.png`, `graphics_file_rules.mk`, and `.gitignore`.
Dependencies: `none`. Conflicts: `none`. Preserves Grado save schema v1
(`EXPANSION_SAVE_COMPAT_EPOCH=256`), trilingual (`en`/`ja`/`zh-Hans`) text
catalogs, lower-floating ROM headroom (`>= 128 KiB`), and archival lane builds.

### Automation

- `GRADO_REQUIRE_LIVE_ROM=1 python3 -B -m unittest scripts.assets.tests.test_grado_story_bg_cg -v`
- `python3 -B -m unittest scripts.assets.tests.test_grado_visuals -v`
- `env -u GBA_PLAYTEST_HOST_ONLY python3 -B -m unittest tools.gba-playtest.tests.test_grado_visuals_native -v`

### Cleanup and limitations

Temporary scratch build directories are removed automatically on test exit.
Subjective artistic quality and framing of custom BGs and Event CGs are
supplemented by live emulator visual captures alongside deterministic pixel,
VRAM, palette, and EventScr CFG assertions.

---

## TC-GRADO-MAP-EXPANSION-001: Expand mid-to-late Restoration of Grado maps while preserving landmarks, coordinates, and visual polish

- **Feature ID:** `grado-native-visuals`
- **Issue:** [#707](https://github.com/laqieer/fireemblem8-expansion/issues/707)
- **Profiles:**
  - `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary` (plus `en-backup`, `ja-backup`, `zh-Hans-backup`; `release`/`debug`; standard & EZ-FLASH OMEGA)
  - Negative controls: `FE8_PROJECT=default` and `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=reference`

### Purpose

Verify all 15 mid-to-late Restoration of Grado chapter maps (`CH06`–`CHFINAL`)
are expanded from `16x12`–`20x15` (`192`–`300` tiles) to `22x16`–`26x20`
(`352`–`520` tiles, with `CHFINAL` at `26x20 = 520` tiles) while keeping early
chapters (`CH00`–`CH05X`) compact, passing `map_lint --grado-all --check --fail-on-warning`
with 0 errors and 0 warnings, synchronizing all unit spawns, events, MapChanges,
escort goals, `destPos`, shops, and trilingual Wiki maps, and clearing all 20
mandatory chapters through M9 legal-turn and M10 continuous playthrough suites.

### Prerequisites

Clean repository checkout with Python 3, Pillow, a host C compiler (`gcc`/`cc`),
the modern `arm-none-eabi` toolchain, and `libmGBA` for live ROM scenario checks.

### Actions

1. Run `python3 -B -m unittest scripts.assets.tests.test_grado_maps_overhaul -v`.
2. Run `python3 -m scripts.assets.map_lint --grado-all --check --fail-on-warning`.
3. Run `python3 examples/restoration-of-grado/m3/verify_m3_slice.py check-maps`,
   `m4`, `m5`, `m6`, and `m1..m10` `check-native` suites plus
   `scripts.localization.game_catalog.tests.test_grado_escort_and_subsidy`.
4. Run `python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate`
   and visually inspect rendered expanded map PNGs.
5. Build `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=release`
   and execute M3/M5 headless `libmGBA` emulator scenarios to confirm `gBmMapSize`
   matches expanded dimensions at runtime.

### Expected result

All 15 mid-to-late maps (`CH06` `24x16`, `CH07` `22x17`, `CH08` `24x18`,
`CH09` `22x16`, `CH10` `22x16`, `CH11` `26x17`, `CH12` `24x17`, `CH13` `24x18`,
`CH14` `25x18`, `CH15` `24x16`, `CH16` `26x18`, `CH17` `26x18`, `CH18` `26x18`,
`CH18X` `24x17`, `CHFINAL` `26x20`) have matching `.mar`/`.json`/`manifest.json`
dimensions, zero `map_lint` errors or warnings, zero TC1/TC2/TC3/TC4/TC5/TC6/TC8
subtile/shadow/fringe seams, 100% reachable ground objectives and synchronized
MapChanges/chests/villages/shops/escort AI/destPos markers, 20/20 M9 legal-turn
clears, 22/22 M10 playthrough clears, and valid 178-page trilingual Wiki output.
Early maps `CH00`–`CH05X` remain `<= 234` tiles.

### Negative control

Pre-#707 cramped mid-to-late dimensions (`CH09 16x12`, `CHFINAL 20x15`) fail
`test_tc_grado_map_expansion_001_mid_to_late_maps_expanded_and_early_vanilla_preserved`
closed. Vanilla FE8 stock maps (`graphics/map/layout/PrologueMap.{mar,json}` at
`15x10`) and `FE8_PROJECT=default` remain untouched.

### Interactions and save compatibility

Project-scoped under `graphics/map/layout/grado/` and
`examples/restoration-of-grado/`. Dependencies: `none`. Conflicts: `none`.
Modest `.rodata` compressed map-data delta within the 32 MiB ROM budget; zero
EWRAM/IWRAM static-layout delta, zero save-format or compatibility-epoch change
(`EXPANSION_SAVE_COMPAT_EPOCH=256`), and zero archival-lane impact.

### Automation

- `python3 -B -m unittest scripts.assets.tests.test_grado_maps_overhaul.GradoMapsOverhaulTests.test_tc_grado_map_expansion_001_mid_to_late_maps_expanded_and_early_vanilla_preserved -v`
- `python3 -m scripts.assets.map_lint --grado-all --check --fail-on-warning`
- `python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-native`
- `python3 examples/restoration-of-grado/m10/verify_m10_slice.py check-native`
- `python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate`

### Cleanup and limitations

Temporary rendered map PNGs and scratch compile directories are removed
automatically or before commit. Automated checks prove exact dimensions, tile
adjacency, reachability, timed turn budgets, MapChanges, escort AI, 20/20
legal-turn clearability, and live `libmGBA` runtime map loading; subjective
tactical pacing feel on larger maps remains supplementary human playtesting.

## TC-GRADO-MAP-LORE-001: Align all 9 Grado indoor palace/sanctum/crypt chapters onto canonical Grado Keep / Dark Shrine TC10 tilesets

- **Feature ID:** `grado-native-visuals`
- **Issue:** [#722](https://github.com/laqieer/fireemblem8-expansion/issues/722)
- **Profiles:**
  - `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary` (plus `en-backup`, `ja-backup`, `zh-Hans-backup`; `release`/`debug`; standard & EZ-FLASH OMEGA)
  - Negative controls: `FE8_PROJECT=default` and `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=reference`

### Purpose

Verify that every *Restoration of Grado* chapter uses a vanilla FE8 tileset
authentic to its Magvel nation and narrative setting—specifically moving all 9
Grado Capital / Keep / Palace / Sanctum / Crypt indoor chapters (`CH00`, `CH02`,
`CH05`, `CH05X`, `CH10`, `CH12`, `CH17`, `CH18`, `CH18X`) off foreign-nation
tilesets (`Castle Renais`, `Rausten Court`, `Jehanna Hall`, `Renvall`,
`Lagdou Ruins`) onto canonical FE8 Grado Keep (`ObjectType10 = 121`,
`MapPalette18 = 122`, `TileConfiguration10 = 123`) for palace/hall/vault
chapters (`CH00`, `CH02`, `CH05`, `CH10`, `CH18`) and canonical Grado Dark
Shrine (`ObjectType10 = 121`, `AnotherShrinePalette = 230`,
`TileConfiguration10 = 123`) for underground sanctum/crypt chapters (`CH05X`,
`CH12`, `CH17`, `CH18X`), unifying `CH02` and `CH18` on the shared Grado Keep
hallway architecture, preserving the project-scoped TC10 Armory tile (`1020`)
at `CH02 (1, 10)`, and enforcing 0-seam directional TC10 transitions across all
22 chapters.

### Prerequisites

Clean repository checkout with Python 3, Pillow, a host C compiler (`gcc`/`cc`),
the modern `arm-none-eabi` toolchain, and `libmGBA` for live ROM scenario checks.

### Actions

1. Run `python3 -B -m unittest scripts.assets.tests.test_grado_maps_overhaul scripts.assets.tests.test_map_lint -v`.
2. Run `python3 -m scripts.assets.map_lint --grado-all --check --fail-on-warning`.
3. Run `python3 examples/restoration-of-grado/m1/verify_m1_slice.py check-maps`,
   `check-native`, `m3/verify_m3_slice.py check-native`,
   `m9/verify_m9_slice.py check-native`, and `m10/verify_m10_slice.py check-native`.
4. Run `python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate`
   and `python3 -B -m unittest examples/restoration-of-grado/wiki/test_generate_wiki.py -v`.
5. Build `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=release`
   and run `test_grado_visuals_native` plus live `libmGBA` M1/M3/M4/M5/M9/M10
   scenarios.

### Expected result

All 5 Grado Keep palace chapters (`CH00`, `CH02`, `CH05`, `CH10`, `CH18`) use
`121/122/123` (`ObjectType10 / MapPalette18 / TileConfiguration10`), all 4
Grado Crypt/Sanctum chapters (`CH05X`, `CH12`, `CH17`, `CH18X`) use
`121/230/123` (`ObjectType10 / AnotherShrinePalette / TileConfiguration10`),
zero Grado-location chapters use foreign-nation tilesets (Jehanna Hall
`60/61/62`, Castle Renais `24/72/26`, Rausten Court `24/87/26`, Renvall
`24/25/26`, Lagdou Ruins `24/185/26`), `CH02` and `CH18` share the Grado Keep
palette and tileset (`121/122/123`) with a valid TC10 Armory tile (`1020`,
`TERRAIN_ARMORY`) at `CH02 (1, 10)`, all 22 chapters pass `map_lint --grado-all`
with 0 errors and 0 warnings, all TC10 MapChange tiles (`0x0004`, `0x080C`,
`0x012C`) resolve to valid chest/floor/magic-seal terrains, all 22 chapters pass
feasibility, M9/M10 clearability, trilingual Wiki generation, and live
`libmGBA` checks, and vanilla `graphics/map/{ObjectType10.png,TileConfiguration10.S}`
remain byte-identical.

### Negative control

Pre-#722 foreign-nation indoor assignments (`CH00`/`CH02` using Jehanna Hall
`60/61/62`, `CH05` using Renvall `24/25/26`, `CH05X` using Rausten Court
`24/87/26`, `CH12`/`CH18` using Castle Renais `24/72/26`, `CH17`/`CH18X` using
Lagdou Ruins `24/185/26`), `CH02 != CH18` palette divergence, and vanilla TC10
metatile `1020 == TERRAIN_NONE` all fail
`test_tc_grado_map_lore_001_nation_palace_tilesets_and_canonical_grado_keep_alignment`
closed via explicit mutated negative controls. `FE8_PROJECT=default` and
`FE8_PROJECT_PROFILE=reference` never link
`graphics/map/grado/{ObjectType10.png,TileConfiguration10.S}` and remain
untouched.

### Interactions and save compatibility

Project-scoped under `graphics/map/grado/`, `graphics/map/layout/grado/`, and
`examples/restoration-of-grado/` (with generic `TC10` rules added to
`scripts/assets/{fe8_map_rules.json,map_lint.py}`). Dependencies: `none`.
Conflicts: `none`. Reuses existing `ObjectType10` and `TileConfiguration10`
chapter-map asset override symbols in `providers/const_data_chapter_maps.c`
within the 32 MiB ROM budget; zero EWRAM/IWRAM static-layout delta, zero
save-format or compatibility-epoch change (`EXPANSION_SAVE_COMPAT_EPOCH=256`),
and zero archival-lane impact.

### Automation

- `python3 -B -m unittest scripts.assets.tests.test_grado_maps_overhaul.GradoMapsOverhaulTests.test_tc_grado_map_lore_001_nation_palace_tilesets_and_canonical_grado_keep_alignment -v`
- `python3 -m scripts.assets.map_lint --grado-all --check --fail-on-warning`
- `python3 examples/restoration-of-grado/m1/verify_m1_slice.py check-maps`
- `python3 examples/restoration-of-grado/m3/verify_m3_slice.py check-native`
- `python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-native`
- `python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate`

### Cleanup and limitations

Temporary rendered PNGs and scratch build directories are removed automatically
on test exit. Automated checks verify tileset/palette/tile-configuration IDs,
subtile adjacency seams, Armory metatile palette remapping, terrain lookup,
MapChanges, Wiki rendering, M9/M10 clearability, and live `libmGBA` rendering;
subjective aesthetic taste across the 9 Grado indoor halls remains supplementary
visual inspection.

## TC-MAPS-CUSTOM-TILESET-001: Author, validate, and render a brand-new custom map tileset

- **Feature / originating issue:** `custom-map-tileset-pipeline` /
  [#709](https://github.com/laqieer/fireemblem8-expansion/issues/709)
- **Supported profile / artifact:** Modern `arm-none-eabi` build with
  `scripts/assets/custom_tileset.py` (`fe8.custom-tileset.v1`) and prototype
  `graphics/map/custom_tilesets/astral_sanctum/`, plus default control `FE8_PROJECT=default`

### Prerequisites

Clean repository checkout with Python 3, Pillow, host C compiler (`gcc`/`cc`),
`tools/gbagfx/gbagfx`, modern `arm-none-eabi` toolchain, and `libmGBA`.

### Actions

1. Run `python3 -m scripts.assets.custom_tileset check --spec graphics/map/custom_tilesets/astral_sanctum/tileset_spec.json`.
2. Run `python3 -B -m unittest scripts.assets.tests.test_custom_tileset -v`.
3. Run `python3 -m scripts.assets.map_lint graphics/map/custom_tilesets/astral_sanctum/sample_sanctum.mar --width 15 --height 12 --tileset 100 --rules graphics/map/custom_tilesets/astral_sanctum/astral_sanctum_rules.json --check --fail-on-warning`
   and the matching check on `sample_sanctum.tmx`.
4. Run `env -u GBA_PLAYTEST_HOST_ONLY python3 -B -m unittest discover -s tools/gba-playtest/tests -p test_custom_tileset_native.py -v`.

### Expected result

`graphics/map/custom_tilesets/astral_sanctum/` compiles deterministically into a
256px-wide 4bpp `ObjectTypeAstralSanctum.png`, 160-color CRLF RGB555
`MapPaletteAstralSanctum.pal` (5 daylight + 5 darkened fog banks), 1024-entry
`TileConfigurationAstralSanctum.S`, `astral_sanctum_rules.json`, Tiled
`astral_sanctum.tsx` + preview atlas, and 15×12 `sample_sanctum.{mar,json,tmx}`
conforming to `tmx-safe-v1` and passing `map_lint` with 0 errors and 0 warnings.
Real `tools/gbagfx/gbagfx`, `arm-none-eabi-gcc`, and headless `libmGBA` prove
`ExpansionChapterAsset_Get` resolves custom slots `236..239`, `UnpackChapterMap`
and `UnpackChapterMapGraphics` decompress tiles/config into VRAM/EWRAM and load
all 10 palette banks (`6..15`), `GetTrueTerrainAt` resolves all 13 terrains, and
all 30 daylight + 30 fog-of-war GBA PPU framebuffer pixels match expected RGB555
output with distinct daylight vs fog framebuffer hashes.

### Negative control

`custom_tileset` rejects fog-reserved palette banks (`>= 5`), `max_tiles`
overflow, reserved metatile `0`, unknown terrain symbols, duplicate chapter
asset slots, and undeclared sample-map metatiles fail-closed. Injecting
`TERRAIN_NONE` into `sample_sanctum.mar` fails `map_lint` closed. Under
`FE8_PROJECT=default` (`src/data/expansion_custom_tileset_data.c`), both host
and live ARM7TDMI `libmGBA` prove extension slots `236..255` remain `NULL` and
vanilla chapter slots `0..235` remain completely untouched.

### Interactions and save compatibility

Generic `#ifdef MODERN` seam under `include/expansion_custom_tileset.h`,
`src/expansion_custom_tileset.c`, and `src/data/expansion_custom_tileset_data.c`
(`src/data/data_8B363C.c`, `struct ChapterMap`, and archival `make legacy`
untouched). Dependencies: `none`. Conflicts: `none`. Zero IWRAM/EWRAM static
shift and zero save-format or `EXPANSION_SAVE_COMPAT_EPOCH` change.

### Automation

- `python3 -m scripts.assets.custom_tileset check --spec graphics/map/custom_tilesets/astral_sanctum/tileset_spec.json`
- `python3 -B -m unittest scripts.assets.tests.test_custom_tileset -v`
- `env -u GBA_PLAYTEST_HOST_ONLY python3 -B -m unittest discover -s tools/gba-playtest/tests -p test_custom_tileset_native.py -v`

### Cleanup and limitations

Temporary build, preview, and emulator capture directories are removed
automatically on test exit. Automated checks prove GBA hardware binary specs,
quantization determinism, Tiled/TMX/MAR compatibility, map linting, and live
ARM7TDMI `libmGBA` PPU rendering; subjective artistic direction remains
supplementary visual inspection.

## TC-MAPS-CUSTOM-TERRAIN-001: Insert custom map tiles and execute custom terrain semantics

- **Feature / originating issue:** `custom-map-tiles-and-terrains` /
  [#708](https://github.com/laqieer/fireemblem8-expansion/issues/708)
- **Supported profile / artifact:** Modern `arm-none-eabi` build with
  `FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary` (`en`, `ja`,
  `zh-Hans`; 32 MiB; epoch 256) and default control `FE8_PROJECT=default`

### Prerequisites

Clean repository checkout with Python 3, Pillow, host C compiler (`gcc`/`cc`),
modern `arm-none-eabi` toolchain, and `libmGBA`.

### Actions

1. Run `python3 -m scripts.assets.custom_tiles check --spec examples/restoration-of-grado/assets/tiles/grado_tc10_custom_tiles.json`.
2. Run `python3 -B -m unittest scripts.assets.tests.test_custom_tiles_and_terrains -v`.
3. Run `python3 -m scripts.assets.map_lint --grado-all --check --fail-on-warning`.
4. Run `env -u GBA_PLAYTEST_HOST_ONLY python3 -B -m unittest discover -s tools/gba-playtest/tests -p test_custom_terrain_native.py -v`.
5. Run `python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate`
   and `python3 examples/restoration-of-grado/m9/verify_m9_slice.py check-native`.

### Expected result

`graphics/map/grado/{ObjectType10.png,TileConfiguration10.S}` match
`grado_tc10_custom_tiles.json` deterministically (`1016`/`1017` Bookshelves on
`TERRAIN_CUSTOM_0 = 0x41`, `1018`/`1019` Study Desk & Archive Lectern on
`TERRAIN_CUSTOM_1 = 0x42`, Armory `1020` preserved). `CH05.mar` and `CH05X.mar`
place both custom terrains and pass `map_lint --grado-all` with 0 errors and 0
warnings. Trilingual names (`Shelf`/`本棚`/`书架` and `Desk`/`書机`/`书桌`) fit
within 40px HUD width and propagate into Wiki data, tables, and rendered map
PNGs. Both host C and live ARM7TDMI `libmGBA` (`asm/arm.s::MapFloodCoreStep` +
`linker/iwram.ld`) prove `TERRAIN_CUSTOM_0` blocks all 17 classes,
`TERRAIN_CUSTOM_1` charges `1` (Common/Magic/Thief/Fly) vs `2` (Horse/Armor)
movement, grants `+10 Avo / +1 Def / +2 Res` to Common and `0/0/0` to Fly,
resolves localized message IDs, falls back safely for battle animations, and
leaves `gStatGainSimUnit` (`0x03004C00`) intact.

### Negative control

Vanilla `graphics/map/{ObjectType10.png,TileConfiguration10.S}` remain
byte-identical (`1016..1020 == TERRAIN_NONE`). `custom_tiles` rejects fog
palette banks (`>= 5`), out-of-range tiles (`>= max_tiles`), clobbered base
tiles, and unknown terrain symbols. Linting `CH05.mar` without declaring
`custom_terrains` in `map_rules.json` fails closed. Under `FE8_PROJECT=default`,
both host and live ARM7TDMI `libmGBA` prove slots `0x41..0x4F` are inactive
(`-1` impassable, `0/0/0` bonuses, `0x01C4` `"--"`) while vanilla `0x00..0x40`
behavior is unchanged.

### Interactions and save compatibility

Generic seam under `include/expansion_custom_terrain.h`,
`src/expansion_custom_terrain.c`, `src/data/expansion_custom_terrain_data.c`,
and `graphics/map/terrains.inc` (`#ifdef MODERN` only; archival `make legacy`
untouched). Dependencies: `none`. Conflicts: `none`. Fits inside existing
80-byte `gWorkingTerrainMoveCosts` IWRAM allocation (`0x004BB0..0x004BFF`) with
zero IWRAM/EWRAM shift and zero save-format or compatibility-epoch change.

### Automation

- `python3 -m scripts.assets.custom_tiles check --spec examples/restoration-of-grado/assets/tiles/grado_tc10_custom_tiles.json`
- `python3 -B -m unittest scripts.assets.tests.test_custom_tiles_and_terrains -v`
- `python3 -m scripts.assets.map_lint --grado-all --check --fail-on-warning`
- `env -u GBA_PLAYTEST_HOST_ONLY python3 -B -m unittest discover -s tools/gba-playtest/tests -p test_custom_terrain_native.py -v`
- `python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate`

### Cleanup and limitations

Temporary build, preview, and emulator capture directories are removed
automatically on test exit. Automated host and live ARM7TDMI `libmGBA` checks
cover all deterministic quantization, movement, combat, localization, lint, and
rendering contracts; subjective pixel-art taste remains supplementary visual
inspection.











