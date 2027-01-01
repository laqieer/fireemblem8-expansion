"""Issue #710 Story Auto-Play host behavioral, ABI, icon, and config tests.

Executes the real src/expansion_story_autoplay.c implementation on host under
both FE8_EXPANSION_STORY_AUTOPLAY=1 (enabled) and FE8_EXPANSION_STORY_AUTOPLAY=0
(compile-time disabled negative control), verifies ARM7TDMI AAPCS and host
struct PlaySt / struct PlaySt_OptionBits / struct GameOption / struct Selector
ABI invariants, verifies the dedicated 0x24 Config icon asset without disturbing
the archival legacy icon sheet, and verifies 7-locale expansion catalog presence.
"""

from __future__ import annotations

import json
import shutil
import struct
import subprocess
import tempfile
import unittest
import zlib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
INCLUDE_DIRS = [REPO_ROOT / "include", REPO_ROOT / "include" / "generated"]
C_DRIVER = Path(__file__).resolve().parent / "c" / "story_autoplay_driver.c"
C_INTEGRATIONS_DRIVER = (
    Path(__file__).resolve().parent / "c" / "story_autoplay_integrations_driver.c"
)
IMPL_SRC = REPO_ROOT / "src" / "expansion_story_autoplay.c"
ICON_PNG = REPO_ROOT / "graphics" / "misc" / "Img_ConfigUiIcons.png"
LEGACY_ICON_PNG = REPO_ROOT / "graphics" / "misc" / "Img_ConfigUiIcons.legacy.png"

CC = shutil.which("gcc") or shutil.which("cc")
ARM_CC = shutil.which("arm-none-eabi-gcc")

ARM_AAPCS_CFLAGS = (
    "-mcpu=arm7tdmi",
    "-mthumb",
    "-mthumb-interwork",
    "-mabi=aapcs",
    "-std=gnu11",
    "-fgnu89-inline",
    "-ffreestanding",
)


def _include_flags() -> list[str]:
    flags: list[str] = []
    for d in INCLUDE_DIRS:
        flags += ["-I", str(d)]
    return flags


class StoryAutoPlayHostRuntimeTests(unittest.TestCase):
    """Compile and execute src/expansion_story_autoplay.c on host in both gate modes."""

    @unittest.skipIf(CC is None, "no host C compiler available")
    def test_enabled_and_disabled_runtime_behavior(self):
        for flag_val, expected_banner in (
            (1, "story_autoplay_driver: enabled OK"),
            (0, "story_autoplay_driver: disabled OK"),
        ):
            with self.subTest(FE8_EXPANSION_STORY_AUTOPLAY=flag_val):
                with tempfile.TemporaryDirectory() as tmp:
                    work = Path(tmp)
                    exe = work / f"story_autoplay_driver_{flag_val}"
                    cmd = [
                        CC,
                        "-std=gnu11",
                        "-Wall",
                        "-Wextra",
                        "-Werror",
                        "-Wno-unused-parameter",
                        *_include_flags(),
                        "-DMODERN=1",
                        "-DFE8_EXPANSION_MODERN_BUILD=1",
                        f"-DFE8_EXPANSION_STORY_AUTOPLAY={flag_val}",
                        str(IMPL_SRC),
                        str(C_DRIVER),
                        "-o",
                        str(exe),
                    ]
                    comp = subprocess.run(
                        cmd, cwd=str(REPO_ROOT), capture_output=True, text=True
                    )
                    self.assertEqual(
                        comp.returncode,
                        0,
                        f"compile failed for flag={flag_val}:\n{comp.stdout}{comp.stderr}",
                    )
                    run = subprocess.run(
                        [str(exe)], cwd=str(REPO_ROOT), capture_output=True, text=True
                    )
                    self.assertEqual(
                        run.returncode,
                        0,
                        f"driver failed for flag={flag_val}:\n{run.stdout}{run.stderr}",
                    )
                    self.assertIn(expected_banner, run.stdout)

    @unittest.skipIf(CC is None, "no host C compiler available")
    def test_scene_cgtext_helpbox_real_integrations_enabled_and_disabled(self):
        """Compile and execute real scene.c, cgtext.c, and helpbox.c callbacks."""
        for flag_val, expected_banner in (
            (1, "story_autoplay_integrations_driver: enabled OK"),
            (0, "story_autoplay_integrations_driver: disabled OK"),
        ):
            with self.subTest(FE8_EXPANSION_STORY_AUTOPLAY=flag_val):
                with tempfile.TemporaryDirectory() as tmp:
                    work = Path(tmp)
                    common = [
                        CC,
                        "-std=gnu89",
                        "-Wall",
                        "-Wextra",
                        "-Werror=implicit-function-declaration",
                        "-Wno-unused-parameter",
                        "-Wno-int-to-pointer-cast",
                        "-Wno-pointer-to-int-cast",
                        "-Wno-address-of-packed-member",
                        "-no-pie",
                        "-funsigned-char",
                        "-ffunction-sections",
                        "-fdata-sections",
                        *_include_flags(),
                        "-DMODERN=1",
                        "-DNONMATCHING=1",
                        "-DFE8_EXPANSION_MODERN_BUILD=1",
                        f"-DFE8_EXPANSION_STORY_AUTOPLAY={flag_val}",
                        "-DFE8_TEXT_CONSUMER_HOST_TEST=1",
                    ]
                    objects = []
                    for rel_src in (
                        "src/expansion_story_autoplay.c",
                        "src/scene.c",
                        "src/cgtext.c",
                        "src/helpbox.c",
                    ):
                        obj = work / f"{Path(rel_src).stem}.o"
                        comp = subprocess.run(
                            [*common, "-c", str(REPO_ROOT / rel_src), "-o", str(obj)],
                            cwd=str(REPO_ROOT),
                            capture_output=True,
                            text=True,
                        )
                        self.assertEqual(
                            comp.returncode,
                            0,
                            f"compile {rel_src} (flag={flag_val}) failed:\n{comp.stdout}{comp.stderr}",
                        )
                        objects.append(obj)

                    exe = work / f"story_autoplay_integrations_{flag_val}"
                    link = subprocess.run(
                        [
                            *common,
                            str(C_INTEGRATIONS_DRIVER),
                            *[str(o) for o in objects],
                            "-Wl,--gc-sections",
                            "-Wl,--unresolved-symbols=ignore-all",
                            "-o",
                            str(exe),
                        ],
                        cwd=str(REPO_ROOT),
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(
                        link.returncode,
                        0,
                        f"link integrations driver (flag={flag_val}) failed:\n{link.stdout}{link.stderr}",
                    )
                    run = subprocess.run(
                        [str(exe)], cwd=str(REPO_ROOT), capture_output=True, text=True
                    )
                    self.assertEqual(
                        run.returncode,
                        0,
                        f"integrations driver failed (flag={flag_val}):\n{run.stdout}{run.stderr}",
                    )
                    self.assertIn(expected_banner, run.stdout)


class StoryAutoPlayAbiAndEnumTests(unittest.TestCase):
    """Prove PlaySt_OptionBits, PlaySt, Selector, GameOption, and enum contracts."""

    @unittest.skipIf(ARM_CC is None, "arm-none-eabi-gcc not available")
    def test_arm_aapcs_playst_and_uiconfig_enum_contracts(self):
        probe_enabled = """\
#include "global.h"
#include <stddef.h>
#include "fontgrp.h"
#include "uiconfig.h"
#include "expansion_story_autoplay.h"

_Static_assert(sizeof(struct PlaySt_OptionBits) == 0x8, "PlaySt_OptionBits must remain 8 bytes");
_Static_assert(sizeof(struct PlaySt) == 0x4C, "PlaySt must remain 0x4C bytes");
_Static_assert(sizeof(struct Selector) == 8, "Selector must remain 8 bytes");
_Static_assert(sizeof(struct GameOption) == 40, "GameOption must remain 40 bytes");
_Static_assert(GAME_OPTION_LANGUAGE == 17, "GAME_OPTION_LANGUAGE stays 17");
_Static_assert(GAME_OPTION_STORY_AUTOPLAY == 18, "GAME_OPTION_STORY_AUTOPLAY appended at 18");
_Static_assert(sizeof(struct ExpansionStoryAutoPlayProbe) == 16, "probe size");
int arm_enabled_ok;
"""
        probe_disabled_guard = """\
#include "global.h"
#include "fontgrp.h"
#include "uiconfig.h"

int must_not_exist = GAME_OPTION_STORY_AUTOPLAY;
"""
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            p_en = work / "probe_en.c"
            p_en.write_text(probe_enabled, encoding="ascii")
            res = subprocess.run(
                [
                    ARM_CC,
                    *ARM_AAPCS_CFLAGS,
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-c",
                    *_include_flags(),
                    "-DMODERN=1",
                    "-DFE8_EXPANSION_MODERN_BUILD=1",
                    "-DFE8_EXPANSION_STORY_AUTOPLAY=1",
                    str(p_en),
                    "-o",
                    str(work / "probe_en.o"),
                ],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

            p_dis = work / "probe_dis.c"
            p_dis.write_text(probe_disabled_guard, encoding="ascii")
            for label, defines in (
                ("modern_disabled", ("-DMODERN=1", "-DFE8_EXPANSION_MODERN_BUILD=1", "-DFE8_EXPANSION_STORY_AUTOPLAY=0")),
                ("archival", ("-DFE8_ARCHIVAL_BUILD=1",)),
            ):
                with self.subTest(mode=label):
                    res_dis = subprocess.run(
                        [
                            ARM_CC,
                            *ARM_AAPCS_CFLAGS,
                            "-c",
                            *_include_flags(),
                            *defines,
                            str(p_dis),
                            "-o",
                            str(work / f"probe_dis_{label}.o"),
                        ],
                        cwd=str(REPO_ROOT),
                        capture_output=True,
                        text=True,
                    )
                    self.assertNotEqual(
                        res_dis.returncode,
                        0,
                        f"GAME_OPTION_STORY_AUTOPLAY must be undeclared for {label}",
                    )
                    self.assertIn("GAME_OPTION_STORY_AUTOPLAY", res_dis.stderr + res_dis.stdout)

    @unittest.skipIf(CC is None, "no host C compiler available")
    def test_invalid_story_autoplay_macro_rejected_at_compile_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            probe = work / "bad_flag.c"
            probe.write_text('#include "expansion_config.h"\nint x;\n', encoding="ascii")
            for defines in (
                ("-DFE8_EXPANSION_MODERN_BUILD=1", "-DFE8_EXPANSION_STORY_AUTOPLAY=2"),
                ("-DFE8_EXPANSION_MODERN_BUILD=0", "-DFE8_EXPANSION_STORY_AUTOPLAY=1"),
            ):
                with self.subTest(defines=defines):
                    res = subprocess.run(
                        [CC, "-std=gnu11", "-c", *_include_flags(), *defines, str(probe), "-o", str(work / "bad.o")],
                        cwd=str(REPO_ROOT),
                        capture_output=True,
                        text=True,
                    )
                    self.assertNotEqual(res.returncode, 0)
                    self.assertIn("FE8_EXPANSION_STORY_AUTOPLAY", res.stderr + res.stdout)


def _read_grayscale_png(path: Path) -> tuple[int, int, list[bytes]]:
    """Minimal stdlib PNG reader for 8-bit grayscale (color type 0) icon sheets."""
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise AssertionError(f"{path} is not a valid PNG")
    pos = 8
    width = height = bit_depth = color_type = 0
    idat = bytearray()
    while pos < len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        chunk_type = data[pos + 4 : pos + 8]
        payload = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if chunk_type == b"IHDR":
            width, height, bit_depth, color_type = struct.unpack(">IIBB", payload[:10])
        elif chunk_type == b"IDAT":
            idat.extend(payload)
        elif chunk_type == b"IEND":
            break
    if bit_depth != 8 or color_type != 0:
        raise AssertionError(f"expected 8-bit grayscale PNG, got depth={bit_depth} type={color_type}")
    raw = zlib.decompress(bytes(idat))
    stride = width + 1
    rows: list[bytes] = []
    prev = bytearray(width)
    for y in range(height):
        filt = raw[y * stride]
        src = raw[y * stride + 1 : (y + 1) * stride]
        row = bytearray(width)
        for x in range(width):
            a = row[x - 1] if x > 0 else 0
            b = prev[x]
            c = prev[x - 1] if x > 0 else 0
            if filt == 0:
                val = src[x]
            elif filt == 1:
                val = (src[x] + a) & 0xFF
            elif filt == 2:
                val = (src[x] + b) & 0xFF
            elif filt == 3:
                val = (src[x] + ((a + b) >> 1)) & 0xFF
            elif filt == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if pa <= pb and pa <= pc else (b if pb <= pc else c)
                val = (src[x] + pr) & 0xFF
            else:
                raise AssertionError(f"unsupported PNG filter {filt}")
            row[x] = val
        rows.append(bytes(row))
        prev = row
    return width, height, rows


def _read_png_dimensions(path: Path) -> tuple[int, int]:
    """Read (width, height) from PNG IHDR using stdlib only."""
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        raise AssertionError(f"{path} is not a valid PNG")
    width, height = struct.unpack(">II", data[16:24])
    return width, height


class StoryAutoPlayAssetsAndCatalogTests(unittest.TestCase):
    """Verify dedicated 0x24 icon sheet and 7-locale expansion catalog entries."""

    def test_dedicated_icon_slot_0x24_present_and_legacy_sheet_untouched(self):
        width, height, rows = _read_grayscale_png(ICON_PNG)
        self.assertEqual((width, height), (16, 408))
        top_vals = set(b"".join(rows[272:280]))
        bot_vals = set(b"".join(rows[400:408]))
        self.assertGreater(len(top_vals), 3, "icon 0x24 top tiles (0x44/0x45) must contain artwork")
        self.assertGreater(len(bot_vals), 3, "icon 0x24 bottom tiles (0x64/0x65) must contain artwork")

        self.assertEqual(_read_png_dimensions(LEGACY_ICON_PNG), (16, 392))

    def test_all_seven_authored_expansion_catalogs_define_story_autoplay_strings(self):
        registry = json.loads(
            (REPO_ROOT / "texts" / "expansion" / "registry.json").read_text(encoding="utf-8")
        )
        by_key = {entry["key"]: entry for entry in registry["messages"]}
        self.assertEqual(by_key["story_autoplay.settings_label"]["id"], 178)
        self.assertEqual(by_key["story_autoplay.settings_help"]["id"], 179)

        for loc in ("en", "ja", "zh-Hans", "fr", "de", "es", "it"):
            with self.subTest(locale=loc):
                cat = json.loads(
                    (REPO_ROOT / "texts" / "expansion" / f"catalog.{loc}.json").read_text(
                        encoding="utf-8"
                    )
                )
                label = cat["strings"]["story_autoplay.settings_label"]
                help_text = cat["strings"]["story_autoplay.settings_help"]
                self.assertTrue(label.strip())
                self.assertTrue(help_text.strip())
                self.assertIn("L", help_text)


if __name__ == "__main__":
    unittest.main()
