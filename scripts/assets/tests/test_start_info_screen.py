"""Focused verification for default & Restoration of Grado start-game 1st info screens (#624 / TC-START-INFO-SCREEN-001)."""

from __future__ import annotations

import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.assets import start_info_screen as sis

ROOT = Path(__file__).resolve().parents[3]
GBAGFX = ROOT / "tools/gbagfx/gbagfx"
PREPROC = ROOT / "tools/preproc/preproc"
SCANINC = ROOT / "tools/scaninc/scaninc"
DEFAULT_RELEASE_ROM = ROOT / "build/expansion-modern/release/aapcs/fireemblem8.gba"
DEFAULT_RELEASE_ELF = ROOT / "build/expansion-modern/release/aapcs/fireemblem8.elf"
GRADO_PRIMARY_ROM = ROOT / "build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.gba"
GRADO_PRIMARY_ELF = ROOT / "build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.elf"

sys.path.insert(0, str(ROOT / "tools/gba-playtest"))
import gba_playtest  # noqa: E402


EXPECTED_BG1_HASHES = {
    "expansion": "fnv1a64-rgb24:7d53a2ed2b18cdc4",
    "grado": "fnv1a64-rgb24:952fa4d5be045d7a",
}

LIBMGBA_START_SCREEN_PROBE_C = r"""
#include <mgba/core/core.h>
#include <mgba/core/interface.h>
#include <mgba/core/log.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

static uint32_t gFB[240 * 160];
static void null_log(struct mLogger *l, int c, enum mLogLevel lv, const char *f, va_list a) {
    (void)l; (void)c; (void)lv; (void)f; (void)a;
}
static struct mLogger gNullLogger = { .log = null_log };

static void dump_rgb(const char *path) {
    FILE *f = fopen(path, "wb");
    if (!f) exit(5);
    for (int i = 0; i < 240 * 160; i++) {
        uint32_t px = gFB[i];
        uint8_t rgb[3] = {
            (uint8_t)(px & 0xFFu),
            (uint8_t)((px >> 8) & 0xFFu),
            (uint8_t)((px >> 16) & 0xFFu),
        };
        fwrite(rgb, 1, 3, f);
    }
    fclose(f);
}

int main(int argc, char **argv) {
    if (argc < 6) return 2;
    int press_a = atoi(argv[5]);
    mLogSetDefaultLogger(&gNullLogger);
    struct mCore *core = mCoreFind(argv[1]);
    if (!core) return 3;
    core->init(core);
    mCoreInitConfig(core, NULL);
    core->setVideoBuffer(core, gFB, 240);
    if (!mCoreLoadFile(core, argv[1])) return 4;
    core->reset(core);

    for (int f = 0; f <= 160; f++) {
        core->runFrame(core);
        if (f == 120) dump_rgb(argv[2]);
        if (f == 154) dump_rgb(argv[3]);
    }
    /* When press_a == 1, tap A to dismiss and confirm fade-out; when press_a == 0,
     * hold no keys so the negative control proves the BG1 notice stays on screen. */
    if (press_a) {
        core->setKeys(core, 1u);
        for (int i = 0; i < 4; i++) core->runFrame(core);
        core->setKeys(core, 0u);
        for (int i = 0; i < 45; i++) core->runFrame(core);
    } else {
        for (int i = 0; i < 49; i++) core->runFrame(core);
    }
    dump_rgb(argv[4]);
    core->deinit(core);
    return 0;
}
"""


def _work_root() -> Path:
    root = ROOT / "build/test-scratch/start-info-screen"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _fnv1a64_rgb24(rgb_bytes: bytes) -> str:
    h = 0xCBF29CE484222325
    prime = 0x100000001B3
    mask = 0xFFFFFFFFFFFFFFFF
    for b in rgb_bytes:
        h ^= b
        h = (h * prime) & mask
    return f"fnv1a64-rgb24:{h:016x}"


def _decode_gbapal(gbapal: bytes) -> list[tuple[int, int, int]]:
    if len(gbapal) != 32:
        raise AssertionError(f"expected 32-byte 16-color gbapal, got {len(gbapal)}")
    colors: list[tuple[int, int, int]] = []
    for i in range(16):
        val = struct.unpack_from("<H", gbapal, i * 2)[0]
        r5 = val & 0x1F
        g5 = (val >> 5) & 0x1F
        b5 = (val >> 10) & 0x1F
        colors.append(((r5 << 3) | (r5 >> 2), (g5 << 3) | (g5 >> 2), (b5 << 3) | (b5 >> 2)))
    return colors


def _decode_4bpp_tiles(raw_4bpp: bytes) -> list[list[list[int]]]:
    if len(raw_4bpp) == 0 or (len(raw_4bpp) % 32) != 0:
        raise AssertionError(f"invalid 4bpp length {len(raw_4bpp)}")
    tiles: list[list[list[int]]] = []
    for tid in range(len(raw_4bpp) // 32):
        base = tid * 32
        grid = [[0] * 8 for _ in range(8)]
        for py in range(8):
            for px in range(8):
                b = raw_4bpp[base + py * 4 + (px // 2)]
                grid[py][px] = ((b >> 4) & 0xF) if (px & 1) else (b & 0xF)
        tiles.append(grid)
    return tiles


def _reconstruct_tsa_layer(tiles: list[list[list[int]]], tsa_raw: bytes) -> list[list[int]]:
    if len(tsa_raw) != 2 + 30 * 20 * 2:
        raise AssertionError(f"expected 1202-byte 30x20 TSA, got {len(tsa_raw)}")
    w = tsa_raw[0] + 1
    h = tsa_raw[1] + 1
    if (w, h) != (30, 20):
        raise AssertionError(f"expected 30x20 TSA header, got {w}x{h}")
    entries = struct.unpack(f"<{w * h}H", tsa_raw[2:])
    layer = [[0] * 240 for _ in range(160)]
    for tsa_row in range(h):
        screen_ty = h - 1 - tsa_row  # CallARM_FillTileRect writes bottom-to-top
        for tx in range(w):
            e = entries[tsa_row * w + tx]
            tid = e & 0x3FF
            hflip = bool((e >> 10) & 1)
            vflip = bool((e >> 11) & 1)
            pal = (e >> 12) & 0xF
            if pal != 0:
                raise AssertionError(f"expected palette bank 0, got {pal} at ({tx},{screen_ty})")
            if tid >= len(tiles):
                raise AssertionError(f"tile index {tid} out of range ({len(tiles)})")
            tile = tiles[tid]
            for py in range(8):
                sy = (7 - py) if vflip else py
                for px in range(8):
                    sx = (7 - px) if hflip else px
                    layer[screen_ty * 8 + py][tx * 8 + px] = tile[sy][sx]
    return layer


def _validate_decoded_screen(
    tiles: list[list[list[int]]],
    bg1_tsa: bytes,
    bg0_tsa: bytes,
    gbapal: bytes,
    label: str,
) -> tuple[bytes, list[list[int]], list[list[int]]]:
    if len(tiles) > sis.MAX_VRAM_TILES:
        raise AssertionError(
            f"{label}: tile count {len(tiles)} exceeds VRAM 0x6000 cap ({sis.MAX_VRAM_TILES})"
        )
    if any(v != 0 for row in tiles[0] for v in row):
        raise AssertionError(f"{label}: tile 0 must be all-transparent")
    pal = _decode_gbapal(gbapal)
    bg1 = _reconstruct_tsa_layer(tiles, bg1_tsa)
    bg0 = _reconstruct_tsa_layer(tiles, bg0_tsa)

    # BG1 must be 100% opaque so backdrop index 0 never bleeds through.
    if any(v == 0 for row in bg1 for v in row):
        raise AssertionError(f"{label}: BG1 contains transparent index 0 pixels")

    # BG0 must stay completely transparent over BG1's main notice region (y < 136).
    if any(bg0[y][x] != 0 for y in range(136) for x in range(240)):
        raise AssertionError(f"{label}: BG0 draws non-transparent pixels inside BG1 notice region (y < 136)")

    # BG0 must draw the bottom pulsing prompt inside y = 136..155 strictly over pure-white BG1 pixels.
    prompt_pixels = [
        (x, y) for y in range(136, 156) for x in range(240) if bg0[y][x] != 0
    ]
    if len(prompt_pixels) < 250:
        raise AssertionError(f"{label}: BG0 prompt has too few opaque pixels ({len(prompt_pixels)})")
    for x, y in prompt_pixels:
        if pal[bg1[y][x]] != (255, 255, 255):
            raise AssertionError(
                f"{label}: BG0 prompt pixel ({x},{y}) does not sit over pure white BG1 backing"
            )

    rgb_bg1 = bytearray()
    for y in range(160):
        for x in range(240):
            rgb_bg1.extend(pal[bg1[y][x]])
    return bytes(rgb_bg1), bg1, bg0


def _gbagfx_convert(src: Path, dst: Path) -> bytes:
    subprocess.run([str(GBAGFX), str(src), str(dst)], check=True, timeout=30)
    return dst.read_bytes()


def _read_elf_symbols(elf: Path) -> dict[str, int]:
    out = subprocess.check_output(["arm-none-eabi-nm", "-n", str(elf)], text=True, timeout=30)
    syms: dict[str, int] = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 3:
            syms[parts[2]] = int(parts[0], 16)
    return syms


def _read_object_symbol_bytes(obj: Path, sym_name: str) -> bytes:
    out = subprocess.check_output(["arm-none-eabi-readelf", "-s", "-W", str(obj)], text=True, timeout=30)
    sec_idx = None
    val = None
    size = None
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 8 and parts[-1] == sym_name:
            val = int(parts[1], 16)
            size = int(parts[2], 0)
            sec_idx = int(parts[6])
            break
    if sec_idx is None or val is None or size is None:
        raise AssertionError(f"symbol {sym_name} not found in {obj}")
    sec_out = subprocess.check_output(["arm-none-eabi-readelf", "-S", "-W", str(obj)], text=True, timeout=30)
    sec_offset = None
    for line in sec_out.splitlines():
        if f"[{sec_idx:2d}]" in line or f"[{sec_idx}]" in line:
            after = line.split("]", 1)[1].split()
            sec_offset = int(after[3], 16)
            break
    if sec_offset is None:
        raise AssertionError(f"section {sec_idx} not found in {obj}")
    raw = obj.read_bytes()
    return raw[sec_offset + val : sec_offset + val + size]


def _compile_data_opanim_gfx(c_path: Path, out_obj: Path, modern_build: int, work: Path) -> None:
    pre_c = work / f"{out_obj.stem}.pre.c"
    with pre_c.open("wb") as fh:
        subprocess.run([str(PREPROC), str(c_path)], stdout=fh, cwd=ROOT, check=True, timeout=60)
    subprocess.run(
        [
            "arm-none-eabi-gcc",
            "-std=gnu11",
            "-O2",
            "-mcpu=arm7tdmi",
            "-mthumb",
            "-mthumb-interwork",
            "-Iinclude",
            f"-DFE8_EXPANSION_MODERN_BUILD={modern_build}",
            "-DMODERN=1" if modern_build else "-DFE8_ARCHIVAL_BUILD=1",
            "-c",
            str(pre_c),
            "-o",
            str(out_obj),
        ],
        cwd=ROOT,
        check=True,
        timeout=60,
    )


class StartInfoScreenTests(unittest.TestCase):
    def test_generator_check_matches_committed_assets_byte_for_byte(self) -> None:
        self.assertEqual(sis.main(["--check"]), 0)

    def test_gbagfx_decoded_ppu_vram_bounds_content_hashes_and_negative_controls(self) -> None:
        self.assertTrue(GBAGFX.is_file(), f"missing {GBAGFX}; run make -C tools/gbagfx")

        decoded_rgb: dict[str, bytes] = {}
        with tempfile.TemporaryDirectory(dir=_work_root(), prefix="gbagfx-") as td:
            work = Path(td)
            for name, variant in sis.VARIANTS.items():
                png = variant.out_dir / "StartInfoScreen.png"
                pal = variant.out_dir / "StartInfoScreen.pal"
                tsa0 = variant.out_dir / "StartInfoScreenBG0.tsa.bin"
                tsa1 = variant.out_dir / "StartInfoScreenBG1.tsa.bin"

                # Confirm JASC .pal uses CRLF line endings required by tools/gbagfx.
                pal_bytes = pal.read_bytes()
                self.assertIn(b"\r\n", pal_bytes, name)
                self.assertNotIn(b"\n", pal_bytes.replace(b"\r\n", b""), name)

                raw_4bpp = _gbagfx_convert(png, work / f"{name}.4bpp")
                lz_4bpp = _gbagfx_convert(work / f"{name}.4bpp", work / f"{name}.4bpp.lz")
                lz_tsa0 = _gbagfx_convert(tsa0, work / f"{name}_bg0.tsa.bin.lz")
                lz_tsa1 = _gbagfx_convert(tsa1, work / f"{name}_bg1.tsa.bin.lz")
                gbapal = _gbagfx_convert(pal, work / f"{name}.gbapal")

                self.assertEqual(lz_4bpp[0], 0x10, name)
                self.assertEqual(int.from_bytes(lz_4bpp[1:4], "little"), len(raw_4bpp), name)
                self.assertEqual(lz_tsa0[0], 0x10, name)
                self.assertEqual(int.from_bytes(lz_tsa0[1:4], "little"), 1202, name)
                self.assertEqual(lz_tsa1[0], 0x10, name)
                self.assertEqual(int.from_bytes(lz_tsa1[1:4], "little"), 1202, name)

                tiles = _decode_4bpp_tiles(raw_4bpp)
                rgb_bg1, _, _ = _validate_decoded_screen(
                    tiles, tsa1.read_bytes(), tsa0.read_bytes(), gbapal, name
                )
                decoded_rgb[name] = rgb_bg1
                self.assertEqual(
                    _fnv1a64_rgb24(rgb_bg1),
                    EXPECTED_BG1_HASHES[name],
                    f"{name}: decoded BG1 PPU image drifted from canonical start-info screen hash",
                )

                # Negative controls:
                # 1) Single-pixel mutation invalidates the canonical hash.
                tampered = bytearray(rgb_bg1)
                tampered[0] ^= 0xFF
                self.assertNotEqual(_fnv1a64_rgb24(bytes(tampered)), EXPECTED_BG1_HASHES[name])

                # 2) Exceeding VRAM 768-tile limit fails loudly.
                with self.assertRaisesRegex(AssertionError, "exceeds VRAM"):
                    _validate_decoded_screen(
                        tiles + [tiles[0]] * (sis.MAX_VRAM_TILES + 1 - len(tiles)),
                        tsa1.read_bytes(),
                        tsa0.read_bytes(),
                        gbapal,
                        f"{name}_vram_overflow",
                    )

                # 3) Non-transparent pixel in BG0 inside notice region (y < 136) fails loudly.
                bad_bg0_tsa = bytearray(tsa0.read_bytes())
                # tsa_row=19 -> screen_ty=0 (top row); point tile (0,0) to opaque tile 1.
                struct.pack_into("<H", bad_bg0_tsa, 2 + 19 * 30 * 2, 1)
                with self.assertRaisesRegex(AssertionError, "y < 136"):
                    _validate_decoded_screen(
                        tiles, tsa1.read_bytes(), bytes(bad_bg0_tsa), gbapal, f"{name}_bg0_leak"
                    )

                # 4) Transparent index 0 pixel on BG1 fails loudly.
                bad_bg1_tsa = bytearray(tsa1.read_bytes())
                struct.pack_into("<H", bad_bg1_tsa, 2, 0)
                with self.assertRaisesRegex(AssertionError, "transparent index 0"):
                    _validate_decoded_screen(
                        tiles, bytes(bad_bg1_tsa), tsa0.read_bytes(), gbapal, f"{name}_bg1_hole"
                    )

            # Default framework and Restoration of Grado start info screens must be distinct,
            # and both must differ from vanilla OpAnimHealthSafetyScreen.
            self.assertNotEqual(decoded_rgb["expansion"], decoded_rgb["grado"])
            stock_4bpp = _gbagfx_convert(ROOT / "graphics/op_anim/OpAnimHealthSafetyScreen.png", work / "stock.4bpp")
            stock_pal = _gbagfx_convert(ROOT / "graphics/op_anim/OpAnimHealthSafetyScreen.pal", work / "stock.gbapal")
            stock_tiles = _decode_4bpp_tiles(stock_4bpp)
            stock_bg1 = _reconstruct_tsa_layer(
                stock_tiles,
                (ROOT / "graphics/op_anim/OpAnimHealthSafetyScreenBG1.tsa.bin").read_bytes(),
            )
            stock_colors = _decode_gbapal(stock_pal)
            stock_rgb = bytes(c for y in range(160) for x in range(240) for c in stock_colors[stock_bg1[y][x]])
            self.assertNotEqual(decoded_rgb["expansion"], stock_rgb)
            self.assertNotEqual(decoded_rgb["grado"], stock_rgb)

    def test_committed_boot_and_title_fingerprints_match_decoded_bg1_and_policy(self) -> None:
        fp_specs = [
            (ROOT / "tools/gba-playtest/fingerprints/boot.json", "expansion", [60, 120]),
            (ROOT / "tools/gba-playtest/fingerprints/title-progression-modern-release.json", "expansion", [120]),
            (ROOT / "tools/gba-playtest/fingerprints/title-progression-modern-debug.json", "expansion", [120]),
            (ROOT / "examples/restoration-of-grado/boot_fingerprint.json", "grado", [60, 120]),
            (ROOT / "examples/restoration-of-grado/title_progression_primary_release.json", "grado", [120]),
            (ROOT / "examples/restoration-of-grado/title_progression_primary_debug.json", "grado", [120]),
        ]
        for path, variant, frames in fp_specs:
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertNotIn("rom", data, str(path))
            self.assertEqual(
                gba_playtest.validate_fingerprint(data, str(path), policy="behavior"),
                data,
            )
            by_frame = {cp["frame"]: cp["framebuffer_hash"] for cp in data["checkpoints"]}
            for frame in frames:
                self.assertEqual(by_frame[frame], EXPECTED_BG1_HASHES[variant], f"{path} frame {frame}")

        # Archival legacy title-progression.json remains untouched on vanilla Health & Safety.
        legacy_fp = json.loads(
            (ROOT / "tools/gba-playtest/fingerprints/title-progression.json").read_text(encoding="utf-8")
        )
        legacy_by_frame = {cp["frame"]: cp["framebuffer_hash"] for cp in legacy_fp["checkpoints"]}
        self.assertEqual(legacy_by_frame[120], "fnv1a64-rgb24:aa44dbf1d49c5808")

    def test_make_boot_fingerprint_selection_across_default_reference_and_grado_profiles(self) -> None:
        def _eval_project_selection(project: str, profile: str | None = None) -> str:
            cmd = [
                "make",
                "-sf",
                "project_selection.mk",
                "--eval=probe:;@printf '%s\\n' '$(FE8_PROJECT_BOOT_FINGERPRINT)'",
                "probe",
                f"FE8_PROJECT={project}",
            ]
            if profile is not None:
                cmd.append(f"FE8_PROJECT_PROFILE={profile}")
            res = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, check=True, timeout=30)
            return res.stdout.strip()

        self.assertEqual(_eval_project_selection("default"), "")
        self.assertEqual(_eval_project_selection("restoration-of-grado", "reference"), "")
        for prof in ("primary", "en-backup", "ja-backup", "zh-Hans-backup"):
            self.assertEqual(
                _eval_project_selection("restoration-of-grado", prof),
                "examples/restoration-of-grado/boot_fingerprint.json",
                prof,
            )

        def _resolve_modern_var(var: str, *args: str) -> str:
            res = subprocess.run(
                [
                    "make",
                    "--no-print-directory",
                    "-sn",
                    "NODEP=1",
                    "MODERN_DRY_RUN=1",
                    f"print-{var}",
                    *args,
                ],
                cwd=ROOT,
                text=True,
                capture_output=True,
                check=True,
                timeout=120,
            )
            for line in res.stdout.splitlines():
                if f"{var} is a " in line and "set to [" in line and line.rstrip().endswith("]"):
                    return line.split("set to [", 1)[1].rstrip()[:-1]
            raise AssertionError(f"could not parse {var} from:\n{res.stdout}")

        self.assertEqual(
            _resolve_modern_var("MODERN_BOOT_FINGERPRINT", "MODERN_CONFIG=release", "FE8_PROJECT=default"),
            "tools/gba-playtest/fingerprints/boot.json",
        )
        self.assertEqual(
            _resolve_modern_var(
                "MODERN_BOOT_FINGERPRINT",
                "MODERN_CONFIG=release",
                "FE8_PROJECT=restoration-of-grado",
                "FE8_PROJECT_PROFILE=primary",
            ),
            "examples/restoration-of-grado/boot_fingerprint.json",
        )
        self.assertEqual(
            _resolve_modern_var(
                "MODERN_TITLE_FINGERPRINT",
                "MODERN_CONFIG=release",
                "FE8_PROJECT=restoration-of-grado",
                "FE8_PROJECT_PROFILE=primary",
            ),
            "examples/restoration-of-grado/title_progression_primary_release.json",
        )
        self.assertEqual(
            _resolve_modern_var(
                "MODERN_TITLE_FINGERPRINT",
                "MODERN_CONFIG=debug",
                "FE8_PROJECT=restoration-of-grado",
                "FE8_PROJECT_PROFILE=primary",
            ),
            "examples/restoration-of-grado/title_progression_primary_debug.json",
        )

    def test_arm_compiled_data_opanim_gfx_separates_modern_grado_and_archival_payloads(self) -> None:
        if shutil.which("arm-none-eabi-gcc") is None:
            self.skipTest("arm-none-eabi-gcc unavailable")
        if not PREPROC.is_file() or not GBAGFX.is_file() or not SCANINC.is_file():
            self.skipTest("tools/preproc, tools/gbagfx, or tools/scaninc unavailable")

        # Build the complete INCBIN derivative closure for both translation units via scaninc
        # so tools/preproc succeeds on clean checkouts without requiring a full ROM build.
        derived_set: set[str] = set()
        for src_path in (
            "src/data/data_opanim_gfx.c",
            "examples/restoration-of-grado/providers/data_opanim_gfx.c",
        ):
            scan_out = subprocess.check_output(
                [str(SCANINC), "-I", "include", "-I", "", src_path],
                cwd=ROOT,
                text=True,
                timeout=30,
            )
            for line in scan_out.splitlines():
                dep = line.strip()
                if dep.startswith("graphics/"):
                    derived_set.add(dep)
        derived_targets = sorted(derived_set)
        self.assertIn("graphics/op_anim/expansion/StartInfoScreen.4bpp.lz", derived_targets)
        self.assertIn("graphics/op_anim/grado/StartInfoScreen.4bpp.lz", derived_targets)
        self.assertIn("graphics/op_anim/OpAnimHealthSafetyScreen.4bpp.lz", derived_targets)
        jobs = str(max(1, os.cpu_count() or 1))
        subprocess.run(
            ["make", "--no-print-directory", f"-j{jobs}", "NODEP=1", *derived_targets],
            cwd=ROOT,
            check=True,
            timeout=180,
        )

        with tempfile.TemporaryDirectory(dir=_work_root(), prefix="arm-obj-") as td:
            work = Path(td)
            modern_obj = work / "modern_opanim.o"
            archival_obj = work / "archival_opanim.o"
            grado_obj = work / "grado_opanim.o"

            _compile_data_opanim_gfx(ROOT / "src/data/data_opanim_gfx.c", modern_obj, 1, work)
            _compile_data_opanim_gfx(ROOT / "src/data/data_opanim_gfx.c", archival_obj, 0, work)
            _compile_data_opanim_gfx(
                ROOT / "examples/restoration-of-grado/providers/data_opanim_gfx.c", grado_obj, 1, work
            )

            symbol_files = {
                "Img_OpAnimHealthSafetyScreen": (
                    "graphics/op_anim/expansion/StartInfoScreen.4bpp.lz",
                    "graphics/op_anim/OpAnimHealthSafetyScreen.4bpp.lz",
                    "graphics/op_anim/grado/StartInfoScreen.4bpp.lz",
                ),
                "Tsa_OpAnimHealthSafetyScreenBG0": (
                    "graphics/op_anim/expansion/StartInfoScreenBG0.tsa.bin.lz",
                    "graphics/op_anim/OpAnimHealthSafetyScreenBG0.tsa.bin.lz",
                    "graphics/op_anim/grado/StartInfoScreenBG0.tsa.bin.lz",
                ),
                "Tsa_OpAnimHealthSafetyScreenBG1": (
                    "graphics/op_anim/expansion/StartInfoScreenBG1.tsa.bin.lz",
                    "graphics/op_anim/OpAnimHealthSafetyScreenBG1.tsa.bin.lz",
                    "graphics/op_anim/grado/StartInfoScreenBG1.tsa.bin.lz",
                ),
                "Pal_OpAnimHealthSafetyScreen": (
                    "graphics/op_anim/expansion/StartInfoScreen.gbapal",
                    "graphics/op_anim/OpAnimHealthSafetyScreen.gbapal",
                    "graphics/op_anim/grado/StartInfoScreen.gbapal",
                ),
            }
            for sym, (mod_path, arch_path, grado_path) in symbol_files.items():
                mod_bytes = _read_object_symbol_bytes(modern_obj, sym)
                arch_bytes = _read_object_symbol_bytes(archival_obj, sym)
                grado_bytes = _read_object_symbol_bytes(grado_obj, sym)
                self.assertEqual(mod_bytes, (ROOT / mod_path).read_bytes(), f"modern {sym}")
                self.assertEqual(arch_bytes, (ROOT / arch_path).read_bytes(), f"archival {sym}")
                self.assertEqual(grado_bytes, (ROOT / grado_path).read_bytes(), f"grado {sym}")
                self.assertNotEqual(mod_bytes, arch_bytes, f"modern leaked archival {sym}")
                self.assertNotEqual(grado_bytes, arch_bytes, f"grado leaked archival {sym}")

    def test_live_libmgba_start_info_screen_rendering_and_dismissal(self) -> None:
        require_live = os.environ.get("START_INFO_REQUIRE_LIVE_ROM") == "1"
        rom_specs = [
            ("expansion", DEFAULT_RELEASE_ROM, DEFAULT_RELEASE_ELF),
            ("grado", GRADO_PRIMARY_ROM, GRADO_PRIMARY_ELF),
        ]
        missing = [str(rom) for _, rom, elf in rom_specs if not (rom.is_file() and elf.is_file())]
        if missing:
            msg = f"built ROM/ELF missing for live check: {', '.join(missing)}"
            if require_live:
                self.fail(msg)
            self.skipTest(msg)

        if shutil.which("cc") is None:
            if require_live:
                self.fail("host C compiler unavailable for live libmGBA check")
            self.skipTest("host C compiler unavailable")

        with tempfile.TemporaryDirectory(dir=_work_root(), prefix="live-mgba-") as td:
            work = Path(td)
            probe_c = work / "probe.c"
            probe_bin = work / "probe"
            probe_c.write_text(LIBMGBA_START_SCREEN_PROBE_C, encoding="utf-8")
            has_pc = subprocess.run(["pkg-config", "--exists", "mgba"], check=False).returncode == 0
            cflags = subprocess.check_output(["pkg-config", "--cflags", "mgba"], text=True).split() if has_pc else []
            libs = subprocess.check_output(["pkg-config", "--libs", "mgba"], text=True).split() if has_pc else ["-lmgba"]
            compile_res = subprocess.run(
                ["cc", "-O2", str(probe_c), "-o", str(probe_bin), *cflags, *libs],
                capture_output=True,
                text=True,
                check=False,
            )
            if compile_res.returncode != 0:
                if require_live:
                    self.fail(f"failed to compile libmGBA probe: {compile_res.stderr}")
                self.skipTest(f"libmGBA headers/libs unavailable: {compile_res.stderr}")

            for name, rom, _elf in rom_specs:
                f120 = work / f"{name}_120.rgb"
                f154 = work / f"{name}_154.rgb"
                f209_after_a = work / f"{name}_209_a.rgb"
                f120_nk = work / f"{name}_120_nk.rgb"
                f154_nk = work / f"{name}_154_nk.rgb"
                f209_nokey = work / f"{name}_209_nk.rgb"
                subprocess.run([str(probe_bin), str(rom), str(f120), str(f154), str(f209_after_a), "1"], check=True, timeout=60)
                subprocess.run([str(probe_bin), str(rom), str(f120_nk), str(f154_nk), str(f209_nokey), "0"], check=True, timeout=60)

                rgb120 = f120.read_bytes()
                rgb154 = f154.read_bytes()
                rgb209_after_a = f209_after_a.read_bytes()
                rgb209_nokey = f209_nokey.read_bytes()
                self.assertEqual(len(rgb120), 240 * 160 * 3)
                self.assertEqual(_fnv1a64_rgb24(rgb120), EXPECTED_BG1_HASHES[name], name)

                # Compare frame 120 byte-for-byte against gbagfx-decoded BG1 PPU model.
                variant = sis.VARIANTS[name]
                raw_4bpp = _gbagfx_convert(variant.out_dir / "StartInfoScreen.png", work / f"{name}_live.4bpp")
                gbapal = _gbagfx_convert(variant.out_dir / "StartInfoScreen.pal", work / f"{name}_live.gbapal")
                expected_bg1_rgb, _, _ = _validate_decoded_screen(
                    _decode_4bpp_tiles(raw_4bpp),
                    (variant.out_dir / "StartInfoScreenBG1.tsa.bin").read_bytes(),
                    (variant.out_dir / "StartInfoScreenBG0.tsa.bin").read_bytes(),
                    gbapal,
                    name,
                )
                self.assertEqual(rgb120, expected_bg1_rgb, f"{name}: live frame 120 PPU mismatch")

                # Frame 154: BG0 pulsing prompt must modify ONLY y >= 136 (zero pixels in y < 136).
                top_bytes = 240 * 136 * 3
                self.assertEqual(rgb154[:top_bytes], rgb120[:top_bytes], f"{name}: BG0 corrupted y < 136")
                bot_changed = sum(
                    1
                    for off in range(top_bytes, len(rgb120), 3)
                    if rgb154[off : off + 3] != rgb120[off : off + 3]
                )
                self.assertGreaterEqual(bot_changed, 250, f"{name}: BG0 prompt did not render at frame 154")

                # Negative control (no key pressed): stable BG1 notice region (y < 136) stays visible
                # identically at frame 209, proving BG0 pulsing alone cannot alter y < 136.
                self.assertEqual(
                    rgb209_nokey[:top_bytes],
                    rgb120[:top_bytes],
                    f"{name}: BG1 notice disappeared without button press",
                )
                # Positive dismissal (A pressed at frames 161..164): GameIntroHealthSafetyFadeOUT
                # fades the entire stable BG1 notice region (y < 136) to black by frame 209.
                self.assertNotEqual(
                    rgb209_after_a[:top_bytes],
                    rgb120[:top_bytes],
                    f"{name}: A press did not dismiss BG1 notice",
                )
                self.assertEqual(
                    rgb209_after_a[:top_bytes],
                    bytes(top_bytes),
                    f"{name}: BG1 notice did not complete fade-out to black after A press",
                )


if __name__ == "__main__":
    unittest.main()
