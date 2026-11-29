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


if __name__ == "__main__":
    unittest.main()
