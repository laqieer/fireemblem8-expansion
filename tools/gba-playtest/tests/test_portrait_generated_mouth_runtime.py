"""Generated portrait mouth data through the ARM face consumer and VRAM."""

import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools" / "gba-playtest"))
sys.path.insert(0, str(ROOT / "tools" / "gba-playtest" / "tests"))

import gba_playtest as gp
import host_mode


@host_mode.live_artifact_testcase("generated portrait ARM runtime")
class GeneratedMouthRuntimeTests(unittest.TestCase):
    def test_existing_eirika_alias_preserves_components_and_face_data(self):
        from scripts.assets.tests.test_manifest import assert_eirika_existing_component_alias

        with tempfile.TemporaryDirectory(prefix="portrait-alias-") as directory:
            assert_eirika_existing_component_alias(self, directory)

    def test_generated_components_link_with_archival_data_selection(self):
        from scripts.assets import manifest
        from scripts.assets.tests.test_manifest import valid_portrait_record

        with tempfile.TemporaryDirectory(prefix="portrait-archival-link-") as directory:
            root = Path(directory)
            raw = valid_portrait_record(root)
            record = SimpleNamespace(
                id=raw["id"], kind=raw["kind"], sources=raw["sources"],
                ownership=raw["ownership"],
            )
            outputs = manifest.portrait_component_outputs([record], root)
            (root / "portrait_components.inc").write_text(
                manifest.render_portrait_components([record], root, outputs), encoding="utf-8"
            )
            (root / "portrait_components.h").write_text(
                manifest.render_portrait_symbols([record]), encoding="utf-8"
            )
            (root / "src/data").mkdir(parents=True)
            (root / "components.c").write_text(
                'typedef unsigned char u8;\ntypedef unsigned short u16;\n'
                '#define CONST_DATA __attribute__((section(".data")))\n'
                '#include "portrait_components.inc"\n', encoding="utf-8"
            )
            (root / "table.c").write_text(
                '#include "portrait_components.h"\n'
                'const void *portrait_table[] = {portrait_Proof_tileset, '
                'portrait_Proof_chibi, portrait_Proof_mouth, portrait_Proof_palette};\n',
                encoding="utf-8",
            )
            for source, output in (
                ("components.c", "src/data/data_portrait.o"),
                ("table.c", "src/portrait_data.o"),
            ):
                subprocess.run(
                    ["arm-none-eabi-gcc", "-mcpu=arm7tdmi", "-mthumb", "-O2",
                     "-fno-data-sections", "-fno-toplevel-reorder", "-I", str(root),
                     "-c", source, "-o", output],
                    cwd=root, check=True,
                )
            script = (ROOT / "ldscript.txt").read_text(encoding="utf-8")
            data_lines = [
                line for line in script.splitlines()
                if "src/data/data_portrait.o(" in line or "src/portrait_data.o(" in line
            ]
            discard = script.split("/DISCARD/ :", 1)[1].split("}", 1)[0] + "}"
            (root / "link.ld").write_text(
                "SECTIONS { .rom 0x08000000 : {\n" + "\n".join(data_lines) +
                "\n} /DISCARD/ : " + discard + "\n}\n", encoding="utf-8"
            )
            subprocess.run(
                ["arm-none-eabi-ld", "-T", "link.ld", "src/data/data_portrait.o",
                 "src/portrait_data.o", "-o", "fixture.elf"],
                cwd=root, check=True,
            )
            nm = subprocess.run(
                ["arm-none-eabi-nm", "-n", "fixture.elf"],
                cwd=root, check=True, capture_output=True, text=True,
            ).stdout
            symbols = {
                parts[2]: int(parts[0], 16)
                for line in nm.splitlines() if len(parts := line.split()) == 3
            }
            for suffix in ("tileset", "chibi", "mouth", "palette"):
                self.assertGreaterEqual(symbols["portrait_Proof_" + suffix], 0x08000000)
                self.assertLess(symbols["portrait_Proof_" + suffix], 0x0A000000)

    def test_generated_components_compile_through_included_source(self):
        from scripts.assets import manifest
        from scripts.assets.tests.test_manifest import valid_portrait_record

        with tempfile.TemporaryDirectory(prefix="portrait-components-compile-") as directory:
            root = Path(directory)
            raw = valid_portrait_record(root)
            record = SimpleNamespace(
                id=raw["id"], kind=raw["kind"], sources=raw["sources"],
                ownership=raw["ownership"],
            )
            outputs = manifest.portrait_component_outputs([record], root)
            for path, data in outputs.items():
                path = Path(path)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            (root / "portrait_components.inc").write_text(
                manifest.render_portrait_components([record], root, outputs), encoding="utf-8"
            )
            source = root / "input.c"
            source.write_text(
                'typedef unsigned char u8;\ntypedef unsigned short u16;\n'
                '#include "portrait_components.inc"\n', encoding="utf-8"
            )
            result = subprocess.run(
                [str(ROOT / "tools/preproc/preproc"), str(source)],
                cwd=ROOT, check=True, capture_output=True,
            )
            preprocessed = root / "input.pre.c"
            preprocessed.write_bytes(result.stdout)
            subprocess.run(
                ["arm-none-eabi-gcc", "-mthumb", "-mcpu=arm7tdmi", "-std=gnu89",
                 "-fdata-sections",
                 "-I", str(root), "-c", str(preprocessed),
                 "-o", str(root / "output.o")],
                cwd=ROOT, check=True,
            )
            files = manifest._portrait_component_files(record)
            self.assertEqual(set(outputs[str(root / files["mouth"])]), {0})
            for suffix, key in (
                ("tileset", "tileset_lz"), ("chibi", "chibi_lz"),
                ("mouth", "mouth"), ("palette", "palette"),
            ):
                dumped = root / (suffix + ".bin")
                subprocess.run(
                    ["arm-none-eabi-objcopy", "--dump-section",
                     f".rodata.portrait_Proof_{suffix}={dumped}", str(root / "output.o")],
                    check=True,
                )
                self.assertEqual(dumped.read_bytes(), outputs[str(root / files[key])])
            production_object = root / "production-layout.o"
            subprocess.run(
                ["arm-none-eabi-gcc", "-mthumb", "-mcpu=arm7tdmi", "-std=gnu11",
                 "-ffreestanding", "-fno-builtin", "-fno-common", "-O2",
                 "-fno-data-sections", "-fno-toplevel-reorder", "-I", str(root),
                 "-c", str(preprocessed), "-o", str(production_object)],
                cwd=ROOT, check=True,
            )
            symbol_table = subprocess.run(
                ["arm-none-eabi-nm", "-S", str(production_object)],
                check=True, capture_output=True, text=True,
            ).stdout
            symbols = {
                parts[3]: parts[2]
                for line in symbol_table.splitlines()
                if len(parts := line.split()) == 4
            }
            for suffix in ("tileset", "chibi", "mouth", "palette"):
                self.assertEqual(symbols["portrait_Proof_" + suffix], "R")

    def test_generated_and_prefix_control_on_arm(self):
        from scripts.assets import manifest
        from scripts.assets.tests.test_manifest import (
            valid_portrait_record, write_indexed_png_stream,
        )

        with tempfile.TemporaryDirectory(prefix="portrait-mouth-runtime-") as directory:
            root = Path(directory)
            raw = valid_portrait_record(root)
            record = SimpleNamespace(
                id=raw["id"], kind=raw["kind"], sources=raw["sources"],
                ownership=raw["ownership"],
            )
            rows = []
            for y in range(112):
                row = bytearray(64)
                if 72 <= y < 88:
                    row[32:48] = b"\x11" * 16
                    row[48:64] = b"\x22" * 16
                rows.append(b"\0" + row)
            write_indexed_png_stream(
                ROOT / raw["sources"][0], idat=zlib.compress(b"".join(rows))
            )

            generated = manifest.portrait_component_outputs([record], root)
            for path, data in generated.items():
                Path(path).parent.mkdir(parents=True, exist_ok=True)
                Path(path).write_bytes(data)
            (root / "portrait_data.inc").write_text(
                manifest.render_portrait_data([record]), encoding="utf-8"
            )
            (root / "portrait_components.h").write_text(
                manifest.render_portrait_symbols([record]), encoding="utf-8"
            )
            files = manifest._portrait_component_files(record)
            mouth = root / files["mouth"]
            fixed = mouth.read_bytes()
            for control in (False, True):
                with self.subTest(prefix_control=control):
                    generated[str(mouth)] = (
                        b"\x11" * 256 + b"\x22" * 256 if control else fixed
                    )
                    (root / "portrait_components.inc").write_text(
                        manifest.render_portrait_components([record], root, generated),
                        encoding="utf-8",
                    )
                    source = root / "components.c"
                    source.write_text(
                        'typedef unsigned char u8;\ntypedef unsigned short u16;\n'
                        '#include "portrait_components.inc"\n'
                        'const unsigned int portrait_Proof_mouth_size = '
                        'sizeof(portrait_Proof_mouth);\n', encoding="utf-8"
                    )
                    result = subprocess.run(
                        [str(ROOT / "tools/preproc/preproc"), str(source)],
                        cwd=ROOT, check=True, capture_output=True,
                    )
                    preprocessed = root / "components.pre.c"
                    preprocessed.write_bytes(result.stdout)
                    elf = root / "fixture.elf"
                    rom = root / "fixture.gba"
                    subprocess.run([
                        "arm-none-eabi-gcc", "-mcpu=arm7tdmi", "-mthumb",
                        "-mthumb-interwork", "-mabi=aapcs", "-std=gnu89",
                        "-ffreestanding", "-fno-builtin", "-nostdlib", "-O2",
                        "-ffunction-sections", "-fdata-sections",
                        "-I", str(ROOT / "include"), "-I", str(root),
                        str(ROOT / "src" / "face.c"),
                        str(ROOT / "src" / "bmlib.c"),
                        str(ROOT / "src" / "portrait_data.c"),
                        str(ROOT / "tools/gba-playtest/tests/c/portrait_mouth_runtime.c"),
                        str(ROOT / "tools/gba-playtest/tests/c/expansion_autoplay_planner_runtime_start.s"),
                        str(preprocessed),
                        "-Wl,-T," + str(ROOT / "tools/gba-playtest/tests/c/expansion_autoplay_planner_runtime.ld"),
                        "-Wl,--gc-sections", "-lgcc", "-o", str(elf),
                    ], cwd=ROOT, check=True)
                    subprocess.run(
                        ["arm-none-eabi-objcopy", "-O", "binary", str(elf), str(rom)],
                        check=True,
                    )
                    image = bytearray(rom.read_bytes())
                    image[0xBD] = (-sum(image[0xA0:0xBD]) - 0x19) & 0xFF
                    rom.write_bytes(image)
                    nm = subprocess.run(
                        ["arm-none-eabi-nm", "-n", str(elf)], check=True,
                        capture_output=True, text=True,
                    )
                    symbols = {
                        parts[2]: int(parts[0], 16)
                        for line in nm.stdout.splitlines()
                        if len(parts := line.split()) == 3
                    }
                    for suffix in ("tileset", "chibi", "mouth", "palette"):
                        self.assertGreaterEqual(symbols["portrait_Proof_" + suffix], 0x08000000)
                        self.assertLess(symbols["portrait_Proof_" + suffix], 0x0A000000)
                    address = next(
                        int(parts[0], 16) for line in nm.stdout.splitlines()
                        if len(parts := line.split()) == 3 and parts[2] == "gMouthRuntimeResults"
                    )
                    scenario = gp.parse_scenario_data({
                        "schema_version": 1,
                        "name": "generated-portrait-mouth",
                        "frames": [],
                        "checkpoints": [{
                            "name": "complete", "frame": 3, "framebuffer": False,
                            "probes": [
                                {"address": f"0x{address + offset:08x}", "size": 4}
                                for offset in range(0, 20, 4)
                            ],
                        }],
                    })
                    actual = gp.capture(rom, scenario)
                    values = [
                        int(probe["value"], 16)
                        for probe in actual["checkpoints"][0]["probes"]
                    ]
                    self.assertEqual(values[0], 24)
                    self.assertEqual(values[3], 1)
                    self.assertEqual(values[4], 2)
                    if control:
                        self.assertGreater(values[1], 0)
                    else:
                        self.assertEqual(values[1:3], [0, 0])

    def test_v2_portrait_ppu_rendering_and_row9_control_on_arm(self):
        """Render a v2 (96x80) dialogue face through real face.c + GBA 2D OBJ PPU.

        Asserts lower row (y=72..79), left/right outer shoulders (y=48..79),
        closed/talking mouth overlays, half/closed blink eye overlays, and
        FACE_DISP_FLIPPED mirroring + H-flip, with removal of row-9 packing as
        a failing negative control (TC-GRADO-PORTRAITS-001).
        """
        import contextlib
        import json
        import struct
        from unittest import mock
        from scripts.assets import manifest
        from scripts.assets.tests.test_manifest import png_chunk, valid_portrait_record

        # 16 distinct 5-bit-aligned GBA palette entries so every region and
        # overlay half has an unambiguous PPU framebuffer RGB value.
        palette_5bit = [
            (2, 4, 6),    # 0: transparent BG backdrop
            (31, 4, 4),   # 1: center rows 0..7
            (4, 31, 4),   # 2: center row 8
            (4, 8, 31),   # 3: center row 9 left half (cols 2..5)
            (31, 31, 4),  # 4: left outer shoulder rows 6..8 (cols 0..1)
            (4, 31, 31),  # 5: right outer shoulder rows 6..8 (cols 10..11)
            (31, 4, 31),  # 6: mouthClosed
            (31, 31, 31), # 7: mouthOpen left half
            (31, 16, 4),  # 8: eyeOpen (half-blink) left half
            (16, 4, 31),  # 9: eyeClosed (full-blink) left half
            (16, 31, 4),  # 10: mouthOpen right half
            (4, 16, 31),  # 11: center row 9 right half (cols 6..9)
            (31, 24, 16), # 12: eyeOpen right half
            (24, 16, 31), # 13: eyeClosed right half
            (31, 24, 4),  # 14: left outer shoulder row 9 (cols 0..1, y=72..79)
            (4, 24, 24),  # 15: right outer shoulder row 9 (cols 10..11, y=72..79)
        ]

        def rgb8(idx):
            r, g, b = palette_5bit[idx]
            return ((r << 3) | (r >> 2), (g << 3) | (g >> 2), (b << 3) | (b >> 2))

        def hex_color(idx):
            r, g, b = rgb8(idx)
            return f"0x{r:02x}{g:02x}{b:02x}"

        with tempfile.TemporaryDirectory(prefix="portrait-v2-ppu-runtime-") as directory:
            root = Path(directory)
            raw = valid_portrait_record(root)
            raw["options"]["adapterVersion"] = 2
            raw["resources"]["mainBytes"] = 3840

            # Build v2 128x112 4bpp sheet matching FormattedPortraitPackageKind
            # adapterVersion=2 frame layout: main=(0,0,96,80),
            # minimug=(96,16,32,32), eyeOpen=(96,48,32,16),
            # eyeClosed=(96,64,32,16), mouthClosed=(0,80,32,16),
            # mouthOpen=(32,80,32,16).
            v2_frames = manifest.FormattedPortraitPackageKind.frame_layout_for_version(2)
            grid = [[0] * 128 for _ in range(112)]
            for y in range(64):
                for x in range(16, 80):
                    grid[y][x] = 1
            for y in range(64, 72):
                for x in range(16, 80):
                    grid[y][x] = 2
            for y in range(72, 80):
                for x in range(16, 48):
                    grid[y][x] = 3
                for x in range(48, 80):
                    grid[y][x] = 11
            for y in range(48, 72):
                for x in range(0, 16):
                    grid[y][x] = 4
                for x in range(80, 96):
                    grid[y][x] = 5
            for y in range(72, 80):
                for x in range(0, 16):
                    grid[y][x] = 14
                for x in range(80, 96):
                    grid[y][x] = 15
            eox, eoy, _, _ = v2_frames["eyeOpen"]
            ecx, ecy, _, _ = v2_frames["eyeClosed"]
            mcx, mcy, _, _ = v2_frames["mouthClosed"]
            mox, moy, _, _ = v2_frames["mouthOpen"]
            mhx, mhy, _, _ = manifest.FormattedPortraitPackageKind.optional_frame_layout_for_version(2)["mouthHalf"]
            for dy in range(16):
                for dx in range(32):
                    grid[eoy + dy][eox + dx] = 8 if dx < 16 else 12
                    grid[ecy + dy][ecx + dx] = 9 if dx < 16 else 13
                    grid[mcy + dy][mcx + dx] = 6
                    grid[moy + dy][mox + dx] = 7 if dx < 16 else 10
                    grid[mhy + dy][mhx + dx] = 8 if dx < 16 else 12

            png_rows = []
            for row in grid:
                packed = bytearray(64)
                for col in range(0, 128, 2):
                    packed[col // 2] = (row[col] << 4) | row[col + 1]
                png_rows.append(b"\x00" + bytes(packed))
            plte = bytes(channel for idx in range(16) for channel in rgb8(idx))
            sheet_path = Path(ROOT) / raw["sources"][0]
            sheet_path.write_bytes(
                b"\x89PNG\r\n\x1a\n"
                + png_chunk(b"IHDR", struct.pack(">IIBBBBB", 128, 112, 4, 3, 0, 0, 0))
                + png_chunk(b"PLTE", plte)
                + png_chunk(b"tRNS", b"\x00" + b"\xff" * 15)
                + png_chunk(b"IDAT", zlib.compress(b"".join(png_rows)))
                + png_chunk(b"IEND", b"")
            )
            sidecar_path = Path(ROOT) / raw["sources"][2]
            sidecar_lines = ["JASC-PAL", "0100", "16"] + [
                f"{r} {g} {b}" for r, g, b in (rgb8(i) for i in range(16))
            ]
            sidecar_path.write_text("\n".join(sidecar_lines) + "\n", encoding="ascii")

            metadata_path = Path(ROOT) / raw["sources"][1]
            meta = json.loads(metadata_path.read_text(encoding="utf-8"))
            # Deliberately asymmetric anchors so FACE_DISP_FLIPPED shifts both.
            meta["anchors"] = {"mouth": [3, 5], "eyes": [2, 3]}
            meta["frames"] = {name: list(rect) for name, rect in v2_frames.items()}
            meta["frames"]["mouthHalf"] = [64, 80, 32, 16]
            metadata_path.write_text(json.dumps(meta), encoding="utf-8")

            record = SimpleNamespace(
                id=raw["id"],
                kind=raw["kind"],
                sources=raw["sources"],
                options=raw["options"],
                ownership=raw["ownership"],
            )
            (root / "portrait_data.inc").write_text(
                manifest.render_portrait_data([record]), encoding="utf-8"
            )
            (root / "portrait_components.h").write_text(
                manifest.render_portrait_symbols([record]), encoding="utf-8"
            )

            (root / "prelude.h").write_text(
                "#ifndef PRELUDE_H\n"
                "#define PRELUDE_H\n"
                "#define ALIGN(m) __attribute__((aligned (m)))\n"
                "#define BITPACKED __attribute__((aligned(4), packed))\n"
                "#define SECTION(name) __attribute__((section(name)))\n"
                "#define CONST_DATA\n"
                "#define EWRAM_OVERLAY(id) SECTION(\"ewram_overlay_\" # id)\n"
                "#define SHOULD_BE_CONST\n"
                "#define NAKEDFUNC __attribute__((naked))\n"
                "#endif\n",
                encoding="ascii",
            )
            linker_script = root / "v2_render.ld"
            linker_script.write_text(
                "ENTRY(_start)\n"
                "SECTIONS {\n"
                "  . = 0x08000000;\n"
                "  .text : {\n"
                "    KEEP(*(.header))\n"
                "    *(.text.startup)\n"
                "    *(.text*)\n"
                "    *(.rodata*)\n"
                "    *(.data*)\n"
                "  }\n"
                "  .ewram 0x02020000 (NOLOAD) : {\n"
                "    __ewram_start = .;\n"
                "    *(ewram_data*)\n"
                "    *(.bss*)\n"
                "    *(COMMON)\n"
                "    . = ALIGN(4);\n"
                "    __ewram_end = .;\n"
                "  }\n"
                "  /DISCARD/ : { *(.comment) *(.note*) }\n"
                "}\n",
                encoding="ascii",
            )

            real_pack = manifest._pack_portrait_tileset_2d

            def pack_without_row9(rows, frames):
                packed = bytearray(real_pack(rows, frames))
                # Negative control: strip v2 row-9 center (0x30..0x33, 0x70..0x73)
                # and row-9 outer shoulder (0x74..0x77) tile packing.
                for tile_idx in (*range(0x30, 0x34), *range(0x70, 0x78)):
                    packed[tile_idx * 32:(tile_idx + 1) * 32] = b"\x00" * 32
                return bytes(packed)

            # Face origin: xPos=120, yPos=40 (covers x=[72..167], y=[40..119]).
            # Center rows 0..7: x=[88..151], y=[40..103]
            # Center row 8:     x=[88..151], y=[104..111]
            # Center row 9:     left x=[88..119], right x=[120..151], y=[112..119]
            # Outer shoulders:  left x=[72..87], right x=[152..167], y=[88..119]
            #   rows 6..8: y=[88..111], row 9: y=[112..119]
            # Unflipped mouth (xMouth=3, yMouth=5): x=[96..127], y=[80..95]
            # Flipped mouth:                        x=[112..143], y=[80..95]
            # Unflipped eyes (xEyes=2, yEyes=3):    x=[88..119], y=[64..79]
            # Flipped eyes:                         x=[120..151], y=[64..79]
            probe_points = {
                "bg": (16, 16),
                "center_top": (120, 50),
                "center_row8": (120, 108),
                "row9_center_l": (100, 116),
                "row9_center_r": (136, 116),
                "sh_l_upper": (80, 96),
                "sh_r_upper": (160, 96),
                "sh_l_row9": (80, 116),
                "sh_r_row9": (160, 116),
                "mouth_unflip_l": (100, 88),
                "mouth_unflip_r": (120, 88),
                "mouth_flip_l": (118, 88),
                "mouth_flip_r": (136, 88),
                "eyes_unflip_l": (96, 72),
                "eyes_unflip_r": (112, 72),
                "eyes_flip_l": (128, 72),
                "eyes_flip_r": (144, 72),
            }

            for strip_row9 in (False, True):
                with self.subTest(strip_row9_control=strip_row9):
                    ctx = (
                        mock.patch.object(
                            manifest, "_pack_portrait_tileset_2d", side_effect=pack_without_row9
                        )
                        if strip_row9
                        else contextlib.nullcontext()
                    )
                    with ctx:
                        generated = manifest.portrait_component_outputs([record], root)
                    for path_str, data in generated.items():
                        Path(path_str).parent.mkdir(parents=True, exist_ok=True)
                        Path(path_str).write_bytes(data)
                    (root / "portrait_components.inc").write_text(
                        manifest.render_portrait_components([record], root, generated),
                        encoding="utf-8",
                    )
                    source = root / "components_v2.c"
                    source.write_text(
                        'typedef unsigned char u8;\ntypedef unsigned short u16;\n'
                        '#include "portrait_components.inc"\n'
                        'const unsigned int portrait_Proof_mouth_size = '
                        'sizeof(portrait_Proof_mouth);\n',
                        encoding="utf-8",
                    )
                    preproc = subprocess.run(
                        [str(ROOT / "tools/preproc/preproc"), str(source)],
                        cwd=ROOT, check=True, capture_output=True,
                    )
                    preprocessed = root / "components_v2.pre.c"
                    preprocessed.write_bytes(preproc.stdout)
                    elf = root / f"v2_render_{int(strip_row9)}.elf"
                    rom = root / f"v2_render_{int(strip_row9)}.gba"
                    subprocess.run(
                        [
                            "arm-none-eabi-gcc", "-mcpu=arm7tdmi", "-mthumb",
                            "-mthumb-interwork", "-mabi=aapcs", "-std=gnu89",
                            "-ffreestanding", "-fno-builtin", "-nostdlib", "-O2",
                            "-ffunction-sections", "-fdata-sections",
                            "-include", str(root / "prelude.h"),
                            "-I", str(root), "-I", str(ROOT / "include"),
                            str(ROOT / "src" / "face.c"),
                            str(ROOT / "src" / "bmlib.c"),
                            str(ROOT / "src" / "ctc.c"),
                            str(ROOT / "src" / "portrait_data.c"),
                            str(ROOT / "src" / "libagbsyscall.s"),
                            str(ROOT / "tools/gba-playtest/tests/c/portrait_v2_render_runtime.c"),
                            str(ROOT / "tools/gba-playtest/tests/c/expansion_autoplay_planner_runtime_start.s"),
                            str(preprocessed),
                            "-Wl,-T," + str(linker_script),
                            "-Wl,--gc-sections", "-lgcc", "-o", str(elf),
                        ],
                        cwd=ROOT, check=True,
                    )
                    subprocess.run(
                        ["arm-none-eabi-objcopy", "-O", "binary", str(elf), str(rom)],
                        check=True,
                    )
                    image = bytearray(rom.read_bytes())
                    image[0xBD] = (-sum(image[0xA0:0xBD]) - 0x19) & 0xFF
                    rom.write_bytes(image)
                    nm = subprocess.run(
                        ["arm-none-eabi-nm", "-n", str(elf)],
                        check=True, capture_output=True, text=True,
                    )
                    results_addr = next(
                        int(parts[0], 16)
                        for line in nm.stdout.splitlines()
                        if len(parts := line.split()) == 3 and parts[2] == "gFaceRenderResults"
                    )
                    raw_pixels = [{"x": x, "y": y} for x, y in probe_points.values()]
                    scenario = gp.parse_scenario_data({
                        "schema_version": 1,
                        "name": f"v2-portrait-ppu-{int(strip_row9)}",
                        "frames": [],
                        "checkpoints": [
                            {
                                "name": name,
                                "frame": frame,
                                "framebuffer": True,
                                "probes": [
                                    {"address": f"0x{results_addr + off:08x}", "size": 4}
                                    for off in range(0, 16, 4)
                                ],
                                "pixel_probes": raw_pixels,
                            }
                            for name, frame in (
                                ("unflipped-idle", 3),
                                ("unflipped-talk-halfblink", 7),
                                ("unflipped-closedblink", 11),
                                ("flipped-talk-closedblink", 15),
                                ("unflipped-talk-halfmouth", 20),
                            )
                        ],
                    })
                    actual = gp.capture(rom, scenario)

                    def read_cp(idx):
                        cp = actual["checkpoints"][idx]
                        vals = [int(p["value"], 16) for p in cp["probes"]]
                        pix = {(p["x"], p["y"]): p["value"] for p in cp["pixel_probes"]}
                        return vals, {k: pix[xy] for k, xy in probe_points.items()}

                    v0, p0 = read_cp(0)
                    v1, p1 = read_cp(1)
                    v2, p2 = read_cp(2)
                    v3, p3 = read_cp(3)
                    v4, p4 = read_cp(4)

                    self.assertEqual([v0[0], v1[0], v2[0], v3[0], v4[0]], [0, 1, 2, 3, 4])
                    self.assertEqual([v0[1], v1[1], v2[1], v3[1], v4[1]], [7, 8, 8, 8, 7])
                    self.assertEqual([v0[2], v1[2], v2[2], v3[2], v4[2]], [0, 0, 0, 0, 0])
                    self.assertEqual(v4[3], 1)

                    # Rows 0..8 and upper shoulders render identically in both runs.
                    for p in (p0, p1, p2):
                        self.assertEqual(p["bg"], hex_color(0))
                        self.assertEqual(p["center_top"], hex_color(1))
                        self.assertEqual(p["center_row8"], hex_color(2))
                        self.assertEqual(p["sh_l_upper"], hex_color(4))
                        self.assertEqual(p["sh_r_upper"], hex_color(5))

                    # Phase 0: unflipped idle closed mouth, open eyes (base center).
                    self.assertEqual(p0["mouth_unflip_l"], hex_color(6))
                    self.assertEqual(p0["mouth_unflip_r"], hex_color(6))
                    self.assertEqual(p0["mouth_flip_r"], hex_color(1))
                    self.assertEqual(p0["eyes_unflip_l"], hex_color(1))

                    # Phase 1: unflipped talking open mouth + half-blink eyeOpen.
                    self.assertEqual(p1["mouth_unflip_l"], hex_color(7))
                    self.assertEqual(p1["mouth_unflip_r"], hex_color(10))
                    self.assertEqual(p1["eyes_unflip_l"], hex_color(8))
                    self.assertEqual(p1["eyes_unflip_r"], hex_color(12))

                    # Phase 2: unflipped closed mouth + closed-blink eyeClosed.
                    self.assertEqual(p2["mouth_unflip_l"], hex_color(6))
                    self.assertEqual(p2["eyes_unflip_l"], hex_color(9))
                    self.assertEqual(p2["eyes_unflip_r"], hex_color(13))

                    # Phase 3: flipped display swaps outer shoulders, mirrors
                    # mouth & eye anchor positions, and H-flips overlay halves.
                    self.assertEqual(p3["sh_l_upper"], hex_color(5))
                    self.assertEqual(p3["sh_r_upper"], hex_color(4))
                    self.assertEqual(p3["mouth_unflip_l"], hex_color(1))
                    self.assertEqual(p3["mouth_flip_l"], hex_color(10))
                    self.assertEqual(p3["mouth_flip_r"], hex_color(7))
                    self.assertEqual(p3["eyes_unflip_l"], hex_color(1))
                    self.assertEqual(p3["eyes_flip_l"], hex_color(13))
                    self.assertEqual(p3["eyes_flip_r"], hex_color(9))

                    # Phase 4: unflipped talking half-open mouth (mouthHalf at offset+8)
                    # renders distinct pixels from both mouthClosed (6) and mouthOpen (7/10).
                    self.assertEqual(p4["mouth_unflip_l"], hex_color(8))
                    self.assertEqual(p4["mouth_unflip_r"], hex_color(12))
                    self.assertEqual(p4["eyes_unflip_l"], hex_color(1))

                    if strip_row9:
                        # Negative control: stripping row-9 packing blanks all
                        # row-9 center and row-9 shoulder pixels to backdrop.
                        for p in (p0, p1, p2, p3):
                            self.assertEqual(p["row9_center_l"], hex_color(0))
                            self.assertEqual(p["row9_center_r"], hex_color(0))
                            self.assertEqual(p["sh_l_row9"], hex_color(0))
                            self.assertEqual(p["sh_r_row9"], hex_color(0))
                    else:
                        # Positive: v2 packs full row-9 center + shoulders and
                        # swaps left/right halves cleanly under FACE_DISP_FLIPPED.
                        for p in (p0, p1, p2):
                            self.assertEqual(p["row9_center_l"], hex_color(3))
                            self.assertEqual(p["row9_center_r"], hex_color(11))
                            self.assertEqual(p["sh_l_row9"], hex_color(14))
                            self.assertEqual(p["sh_r_row9"], hex_color(15))
                        self.assertEqual(p3["row9_center_l"], hex_color(11))
                        self.assertEqual(p3["row9_center_r"], hex_color(3))
                        self.assertEqual(p3["sh_l_row9"], hex_color(15))
                        self.assertEqual(p3["sh_r_row9"], hex_color(14))


if __name__ == "__main__":
    unittest.main()
