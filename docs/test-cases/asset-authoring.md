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
non-ribbon regions (copyright, `FIREEMBLEM`, `Press Start` / `Press start`,
and ribbon silhouette), compress cleanly via `gbagfx` to valid `.4bpp.lz`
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
on test exit. Full-screen hand-drawn anime cut-ins in `ProcScr_OpAnim`
(Ephraim/Eirika/Joshua/L'Arachel/Seth/Myrrh/Saleh/Tethys) are retained to
preserve visual polish and BGM timing; portrait cameos in all 12 Face Montage
segments and the Opening Class Reel are replaced with Restoration of Grado's
cast using authentic FE8 assets.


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

