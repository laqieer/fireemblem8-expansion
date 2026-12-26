#!/usr/bin/env python3
"""Live libmGBA target-ROM verification for the DebugTools Full Face Viewer (issue #635).

Proves on real ARM7TDMI GBA execution:
1. Title Screen Debug Tools Hub -> Page 2 -> Built-in Action #12 ("Face Viewer") opens
   the full 96x80 portrait viewer using real StartFace / FaceMouth / FaceBlink procs.
2. Live talking mouth animation: FaceMouth_Loop actively writes >= 2 distinct non-zero
   32x16 mouth tile bitmaps into GBA OBJ VRAM (0x06016380) and mutates the rendered
   96x80 portrait framebuffer region across Talk frames, then freezes when set to Closed.
3. Live eye blink animation: Open, Half, Closed, Wink, Auto, and START-triggered blink
   visibly change the rendered 96x80 portrait region through FaceBlink_PutEyeSprite.
4. Horizontal flip (SELECT), portrait stepping (RIGHT +1, R +10, LEFT -1, L -10, wrap),
   clean B exit restoring PAL_OBJ(8) byte-for-byte, reopening Hub Page 2, and leaving
   SRAM 100% untouched.
5. Negative control: MODERN_CONFIG=release ELF contains zero DebugToolsFace* or
   gDebugToolsFaceViewerProbe symbols.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

PLAYTEST_DIR = Path(__file__).resolve().parent
ROOT = PLAYTEST_DIR.parents[1]
sys.path.insert(0, str(PLAYTEST_DIR))

import gba_playtest  # noqa: E402
from probe_bindings import ElfSymbolResolver  # noqa: E402


class FaceViewerCheckError(RuntimeError):
    """Raised when live Face Viewer runtime or symbol checks fail."""


def _nm_symbols(elf_path: Path, nm_path: str) -> set[str]:
    proc = subprocess.run(
        [nm_path, "-P", str(elf_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise FaceViewerCheckError(f"nm failed on {elf_path}: {proc.stderr}")
    syms: set[str] = set()
    for line in proc.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1].upper() != "U":
            syms.add(parts[0])
    return syms


def _verify_symbols(elf_path: Path, config: str, nm_path: str) -> None:
    syms = _nm_symbols(elf_path, nm_path)
    forbidden_release = {
        "gDebugToolsFaceViewerProbe",
        "DebugTools_RegisterFaceViewerAction",
        "DebugTools_CleanupFaceViewer",
        "DebugToolsPrep_RestoreFaceViewerObjGfx",
        "gPortraitDataCount",
    }
    face_syms = sorted(
        s for s in syms
        if s.startswith("DebugToolsFace_") or s in forbidden_release
    )
    if config == "debug":
        required = {
            "gDebugToolsFaceViewerProbe",
            "DebugToolsFace_IsValidPortraitId",
            "DebugToolsFace_StepPortrait",
            "DebugToolsFace_BuildDisplayBits",
            "DebugTools_RegisterFaceViewerAction",
            "DebugTools_CleanupFaceViewer",
            "DebugToolsPrep_RestoreFaceViewerObjGfx",
            "gPortraitDataCount",
        }
        missing = sorted(required - syms)
        if missing:
            raise FaceViewerCheckError(
                f"debug ELF {elf_path} missing Face Viewer symbols: {missing}"
            )
    else:
        if face_syms:
            raise FaceViewerCheckError(
                f"release ELF {elf_path} must omit all Face Viewer symbols, found: {face_syms}"
            )


def _probe_map(checkpoint: dict[str, Any]) -> dict[str, int]:
    return {
        probe["address"]: int(probe["value"], 16)
        for probe in checkpoint["probes"]
    }


def _region_hash(checkpoint: dict[str, Any], name: str) -> str:
    for region in checkpoint.get("regions", ()):
        if region["name"] == name:
            return region["hash"]
    raise FaceViewerCheckError(f"missing region {name!r} in checkpoint {checkpoint['name']!r}")


def _build_title_face_viewer_scenario(
    expected_portrait_count: int,
    title_open_frame: int = 600,
) -> dict[str, Any]:
    shift = title_open_frame - 600
    # Frame timeline on Title Screen (shifted by `shift` for multi-locale ROMs
    # whose first-boot language selector precedes Title Screen):
    frames: list[dict[str, Any]] = [
        # Skip intro logos / confirm default first-boot locale / skip opening
        # cutscene to the live Title Screen.
        {"start": 90, "end": 95, "keys": ["A"]},
        {"start": 150, "end": 155, "keys": ["START"]},
        {"start": 210, "end": 215, "keys": ["A"]},
        {"start": 270, "end": 275, "keys": ["START"]},
        {"start": 330, "end": 335, "keys": ["A"]},
        {"start": 390, "end": 395, "keys": ["START"]},
        {"start": 450, "end": 455, "keys": ["A"]},
    ]
    if shift > 0:
        frames.extend(
            [
                {"start": 540, "end": 545, "keys": ["START"]},
                {"start": 630, "end": 635, "keys": ["A"]},
                {"start": 720, "end": 725, "keys": ["START"]},
                {"start": 800, "end": 805, "keys": ["A"]},
            ]
        )
    frames.extend(
        [
            # Open Hub -> Page 2 -> Face Viewer.
            {"start": 600 + shift, "end": 606 + shift, "keys": ["SELECT", "R"]},
            {"start": 640 + shift, "end": 644 + shift, "keys": ["R"]},
            {"start": 670 + shift, "end": 673 + shift, "keys": ["DOWN"]},
            {"start": 690 + shift, "end": 693 + shift, "keys": ["DOWN"]},
            {"start": 710 + shift, "end": 713 + shift, "keys": ["DOWN"]},
            {"start": 730 + shift, "end": 733 + shift, "keys": ["DOWN"]},
            {"start": 750 + shift, "end": 754 + shift, "keys": ["A"]},
            # After sampling Talk mouth VRAM (775..810), freeze mouth to Closed
            # via A x2 (Talk -> Smile+T -> Closed) BEFORE testing eye modes and
            # START blink pulses so mouth animation can never confound eye regions.
            {"start": 825 + shift, "end": 828 + shift, "keys": ["A"]},
            {"start": 845 + shift, "end": 848 + shift, "keys": ["A"]},
            # Eye mode Open (1), then START instant blink pulse (before/mid/after).
            {"start": 880 + shift, "end": 883 + shift, "keys": ["DOWN"]},
            {"start": 910 + shift, "end": 913 + shift, "keys": ["START"]},
            # With Mouth=Closed and Eyes=Open (both animations completely frozen!),
            # verify SELECT flip changes rendered portrait_box and restores exact baseline.
            {"start": 940 + shift, "end": 943 + shift, "keys": ["SELECT"]},
            {"start": 960 + shift, "end": 963 + shift, "keys": ["SELECT"]},
            # Still with Mouth=Closed and Eyes=Open, step RIGHT onto FID 3 (FACE_BLINK_CLOSED)
            # and verify 30 consecutive frames stay wide open with zero blink looping,
            # then step LEFT back to FID 2 for Half/Closed/Wink checks.
            {"start": 980 + shift, "end": 983 + shift, "keys": ["RIGHT"]},
            {"start": 1030 + shift, "end": 1033 + shift, "keys": ["LEFT"]},
            # Eye mode Half (2).
            {"start": 1055 + shift, "end": 1058 + shift, "keys": ["DOWN"]},
            # Eye mode Closed (3), then START blink pulse verifying Closed restores.
            {"start": 1080 + shift, "end": 1083 + shift, "keys": ["DOWN"]},
            {"start": 1105 + shift, "end": 1108 + shift, "keys": ["START"]},
            # Eye mode Wink (4), then Auto (0) while Mouth is still Closed so we
            # can verify real unprompted automatic blinking (no START press!) on
            # both FID 2 (ordinary blinkKind==1) and FID 3 (blinkKind==6).
            {"start": 1140 + shift, "end": 1143 + shift, "keys": ["DOWN"]},
            {"start": 1170 + shift, "end": 1173 + shift, "keys": ["DOWN"]},
            # Sample FID 2 Auto blink across frames 1185..1245 (no keys pressed),
            # then step RIGHT to FID 3 and sample FID 3 Auto blink across 1270..1337,
            # switch UP to Wink (4) on FID 3 to verify wink pulse + Open inter-wink rest,
            # switch DOWN back to Auto (0), then LEFT back to FID 2.
            {"start": 1255 + shift, "end": 1258 + shift, "keys": ["RIGHT"]},
            {"start": 1342 + shift, "end": 1345 + shift, "keys": ["UP"]},
            {"start": 1375 + shift, "end": 1378 + shift, "keys": ["DOWN"]},
            {"start": 1390 + shift, "end": 1393 + shift, "keys": ["LEFT"]},
            # Mouth Smile (3) -> Talk (0).
            {"start": 1415 + shift, "end": 1418 + shift, "keys": ["A"]},
            {"start": 1440 + shift, "end": 1443 + shift, "keys": ["A"]},
            # Step portraits: +1, +10, -1, -10, -1 (to ord 1), -1 (wrap to end).
            {"start": 1465 + shift, "end": 1468 + shift, "keys": ["RIGHT"]},
            {"start": 1490 + shift, "end": 1493 + shift, "keys": ["R"]},
            {"start": 1515 + shift, "end": 1518 + shift, "keys": ["LEFT"]},
            {"start": 1540 + shift, "end": 1543 + shift, "keys": ["L"]},
            {"start": 1565 + shift, "end": 1568 + shift, "keys": ["LEFT"]},
            {"start": 1590 + shift, "end": 1593 + shift, "keys": ["LEFT"]},
            # Close Face Viewer (returns to Hub) then close Hub.
            {"start": 1615 + shift, "end": 1619 + shift, "keys": ["B"]},
            {"start": 1660 + shift, "end": 1664 + shift, "keys": ["B"]},
        ]
    )

    # gDebugToolsFaceViewerProbe offsets (12 x u32):
    #   +0x00 openCount, +0x04 closeCount, +0x08 active, +0x0c portraitCount,
    #   +0x10 currentFaceId, +0x14 currentOrdinal, +0x18 mouthMode, +0x1c eyeMode,
    #   +0x20 flipped, +0x24 blinkTriggerCount, +0x28 stepCount, +0x2c displayBits
    probe_defs: list[dict[str, Any]] = [
        {"address": f"gDebugToolsFaceViewerProbe+0x{off:02x}", "size": 4}
        for off in range(0, 0x30, 4)
    ]
    probe_defs.append({"address": "sRegistryState+0x00", "size": 4})  # sHubActive
    probe_defs.append({"address": "gLCGRNValue", "size": 4})          # shared LCG RN state
    # Live GBA OBJ VRAM mouth tiles at 0x06016380 (center tiles 1 & 2 = 0x3A0..0x3DF
    # for top half and 0x7A0..0x7DF for bottom half where lips are drawn).
    for vram_addr in (0x060163A0, 0x060163B0, 0x060163C0, 0x060167A0, 0x060167B0, 0x060167C0):
        probe_defs.append({"address": f"0x{vram_addr:08x}", "size": 4})
    # PAL_OBJ(8) inside gPaletteBuffer (offset 0x100 + 8*16 = 0x180 u16 = byte offset 0x300..0x31F).
    for pal_off in range(0x300, 0x320, 4):
        probe_defs.append({"address": f"gPaletteBuffer+0x{pal_off:03x}", "size": 4})

    portrait_region = [
        {"name": "portrait_box", "x": 128, "y": 32, "width": 96, "height": 80},
    ]
    # Eye-only strip strictly covering Eirika's eye rows (y=32+32=64..79) and
    # strictly above her mouth rows (y=32+48=80..95).
    eye_only_region = [
        {"name": "eye_only", "x": 144, "y": 56, "width": 64, "height": 24},
    ]

    checkpoints: list[dict[str, Any]] = [
        {"name": "before-open", "frame": 580 + shift, "framebuffer": False, "sram_hash": True, "probes": probe_defs},
        {"name": "opened-initial", "frame": 770 + shift, "framebuffer": True, "sram_hash": False, "probes": probe_defs, "regions": portrait_region},
    ]
    # 8 talking-mouth VRAM samples spaced 5 frames apart.
    for idx in range(8):
        checkpoints.append(
            {
                "name": f"talk-sample-{idx}",
                "frame": 775 + idx * 5 + shift,
                "framebuffer": False,
                "sram_hash": False,
                "probes": probe_defs,
            }
        )

    checkpoints.extend(
        [
            {"name": "mouth-smile-talk", "frame": 838 + shift, "framebuffer": False, "sram_hash": False, "probes": probe_defs},
            {"name": "mouth-closed-a", "frame": 858 + shift, "framebuffer": False, "sram_hash": False, "probes": probe_defs},
            {"name": "mouth-closed-b", "frame": 872 + shift, "framebuffer": False, "sram_hash": False, "probes": probe_defs},
            # Mouth is now frozen (Closed) through frame 1194: inspect eye_only
            # and static portrait_box exclusively.
            {"name": "eye-open", "frame": 906 + shift, "framebuffer": True, "sram_hash": False, "probes": probe_defs, "regions": eye_only_region + portrait_region},
            {"name": "blink-open-mid", "frame": 914 + shift, "framebuffer": True, "sram_hash": False, "probes": probe_defs, "regions": eye_only_region},
            {"name": "blink-open-after", "frame": 932 + shift, "framebuffer": True, "sram_hash": False, "probes": probe_defs, "regions": eye_only_region + portrait_region},
            # Mouth=Closed & Eyes=Open frozen flip checks!
            {"name": "flipped-on", "frame": 952 + shift, "framebuffer": True, "sram_hash": False, "probes": probe_defs, "regions": portrait_region},
            {"name": "flipped-off", "frame": 972 + shift, "framebuffer": True, "sram_hash": False, "probes": probe_defs, "regions": portrait_region},
            # FID 3 (FACE_BLINK_CLOSED) in Open mode across 30 consecutive frames!
            {"name": "fid3-open-a", "frame": 995 + shift, "framebuffer": True, "sram_hash": False, "probes": probe_defs, "regions": eye_only_region},
            {"name": "fid3-open-b", "frame": 1010 + shift, "framebuffer": True, "sram_hash": False, "probes": probe_defs, "regions": eye_only_region},
            {"name": "fid3-open-c", "frame": 1025 + shift, "framebuffer": True, "sram_hash": False, "probes": probe_defs, "regions": eye_only_region},
            {"name": "eye-half", "frame": 1072 + shift, "framebuffer": True, "sram_hash": False, "probes": probe_defs, "regions": eye_only_region},
            {"name": "eye-closed", "frame": 1100 + shift, "framebuffer": True, "sram_hash": False, "probes": probe_defs, "regions": eye_only_region},
            {"name": "blink-closed-mid", "frame": 1106 + shift, "framebuffer": True, "sram_hash": False, "probes": probe_defs, "regions": eye_only_region},
            {"name": "blink-closed-restored", "frame": 1130 + shift, "framebuffer": True, "sram_hash": False, "probes": probe_defs, "regions": eye_only_region},
            {"name": "eye-wink", "frame": 1144 + shift, "framebuffer": True, "sram_hash": False, "probes": probe_defs, "regions": eye_only_region},
            {"name": "eye-auto-restored", "frame": 1185 + shift, "framebuffer": True, "sram_hash": False, "probes": probe_defs, "regions": eye_only_region},
            # Mouth-frozen Auto blink samples (no START press) on FID 2 (ordinary)
            # and FID 3 (blinkKind == 6) proving real unprompted blink -> open return.
            *[
                {"name": f"auto-fid2-{i}", "frame": 1188 + i * 3 + shift, "framebuffer": True, "sram_hash": False, "probes": probe_defs, "regions": eye_only_region}
                for i in range(20)
            ],
            *[
                {"name": f"auto-fid3-{i}", "frame": 1268 + i * 3 + shift, "framebuffer": True, "sram_hash": False, "probes": probe_defs, "regions": eye_only_region}
                for i in range(24)
            ],
            {"name": "fid3-wink-mid", "frame": 1346 + shift, "framebuffer": True, "sram_hash": False, "probes": probe_defs, "regions": eye_only_region},
            {"name": "fid3-wink-rest", "frame": 1365 + shift, "framebuffer": True, "sram_hash": False, "probes": probe_defs, "regions": eye_only_region},
            {"name": "mouth-smile", "frame": 1430 + shift, "framebuffer": False, "sram_hash": False, "probes": probe_defs},
            {"name": "mouth-talk-restored", "frame": 1455 + shift, "framebuffer": True, "sram_hash": False, "probes": probe_defs, "regions": portrait_region},
            {"name": "step-plus-1", "frame": 1480 + shift, "framebuffer": False, "sram_hash": False, "probes": probe_defs},
            {"name": "step-plus-10", "frame": 1505 + shift, "framebuffer": True, "sram_hash": False, "probes": probe_defs, "regions": portrait_region},
            {"name": "step-minus-1", "frame": 1530 + shift, "framebuffer": False, "sram_hash": False, "probes": probe_defs},
            {"name": "step-minus-10", "frame": 1555 + shift, "framebuffer": False, "sram_hash": False, "probes": probe_defs},
            {"name": "step-wrap-last", "frame": 1605 + shift, "framebuffer": False, "sram_hash": False, "probes": probe_defs},
            {"name": "after-viewer-close", "frame": 1645 + shift, "framebuffer": False, "sram_hash": True, "probes": probe_defs},
            {"name": "after-hub-close", "frame": 1695 + shift, "framebuffer": False, "sram_hash": True, "probes": probe_defs},
        ]
    )

    return {
        "schema_version": 1,
        "name": f"debugtools-face-viewer-title-count{expected_portrait_count}",
        "description": "Issue #635 live Full Face Viewer eye blink & talking mouth verification.",
        "frames": frames,
        "checkpoints": checkpoints,
    }


def _vram_mouth_tuple(probes: dict[str, int]) -> tuple[int, ...]:
    return tuple(
        probes[f"0x{addr:08x}"]
        for addr in (0x060163A0, 0x060163B0, 0x060163C0, 0x060167A0, 0x060167B0, 0x060167C0)
    )


def _pal_obj8_tuple(probes: dict[str, int]) -> tuple[int, ...]:
    return tuple(probes[f"gPaletteBuffer+0x{off:03x}"] for off in range(0x300, 0x320, 4))


def _verify_debug_runtime(
    rom_path: Path,
    elf_path: Path,
    out_dir: Path,
    expected_portrait_count: int | None = None,
    title_open_frame: int = 600,
) -> dict[str, Any]:
    backend = out_dir / "gba-playtest-backend"
    gba_playtest.build_backend(backend)
    scenario_data = _build_title_face_viewer_scenario(
        expected_portrait_count or 0,
        title_open_frame=title_open_frame,
    )
    scenario = gba_playtest.parse_scenario_data(
        scenario_data,
        source=f"debugtools-face-viewer:{rom_path.name}",
        symbol_resolver=ElfSymbolResolver(elf_path),
    )
    capture = gba_playtest.capture(
        rom_path,
        scenario,
        backend_path=backend,
        work_dir=out_dir,
    )
    (out_dir / f"{rom_path.stem}-face-viewer.captured.json").write_text(
        gba_playtest.serialize_fingerprint(capture),
        encoding="utf-8",
    )

    cps = {cp["name"]: cp for cp in capture["checkpoints"]}
    p = {name: _probe_map(cp) for name, cp in cps.items()}

    opened = p["opened-initial"]
    portrait_count = opened["gDebugToolsFaceViewerProbe+0x0c"]
    first_fid = opened["gDebugToolsFaceViewerProbe+0x10"]
    initial_ord = opened["gDebugToolsFaceViewerProbe+0x14"]
    if expected_portrait_count is not None and portrait_count != expected_portrait_count:
        raise FaceViewerCheckError(
            f"portraitCount={portrait_count}, expected {expected_portrait_count}"
        )
    if (
        opened["gDebugToolsFaceViewerProbe+0x00"] != 1
        or opened["gDebugToolsFaceViewerProbe+0x08"] != 1
        or portrait_count < 1
        or first_fid != 2
        or initial_ord < 1
        or initial_ord > portrait_count
        or opened["gDebugToolsFaceViewerProbe+0x18"] != 0
        or opened["gDebugToolsFaceViewerProbe+0x1c"] != 0
        or opened["gDebugToolsFaceViewerProbe+0x20"] != 0
    ):
        raise FaceViewerCheckError(f"initial Face Viewer probe unexpected: {opened}")

    # 1. Prove live talking mouth animation in GBA OBJ VRAM (0x06016380).
    talk_vrams = {_vram_mouth_tuple(p[f"talk-sample-{i}"]) for i in range(8)}
    nonzero_talk = {v for v in talk_vrams if any(word != 0 for word in v)}
    if len(nonzero_talk) < 2:
        raise FaceViewerCheckError(
            f"FaceMouth_Loop did not produce >= 2 distinct non-zero OBJ VRAM mouth frames "
            f"during Talk mode: observed {len(nonzero_talk)} unique samples"
        )

    # 2. Prove mouth mode cycling and that Closed freezes mouth VRAM BEFORE eye checks.
    if (
        p["mouth-smile-talk"]["gDebugToolsFaceViewerProbe+0x18"] != 1
        or p["mouth-closed-a"]["gDebugToolsFaceViewerProbe+0x18"] != 2
        or p["mouth-smile"]["gDebugToolsFaceViewerProbe+0x18"] != 3
        or p["mouth-talk-restored"]["gDebugToolsFaceViewerProbe+0x18"] != 0
    ):
        raise FaceViewerCheckError("mouthMode cycle via A failed")
    frozen_mouth_vram = _vram_mouth_tuple(p["mouth-closed-a"])
    if frozen_mouth_vram != _vram_mouth_tuple(p["mouth-closed-b"]):
        raise FaceViewerCheckError(
            "mouth VRAM unexpectedly changed while mouthMode == Closed"
        )
    for eye_cp in (
        "eye-open",
        "blink-open-mid",
        "blink-open-after",
        "eye-half",
        "eye-closed",
        "blink-closed-mid",
        "blink-closed-restored",
        "eye-wink",
    ):
        if _vram_mouth_tuple(p[eye_cp]) != frozen_mouth_vram:
            raise FaceViewerCheckError(
                f"mouth VRAM unexpectedly changed during mouth-frozen eye check {eye_cp!r}"
            )

    # 3. With mouth completely frozen, prove all 4 static/animated eye modes
    #    and START blink pulses visibly change the eye-only strip (y=56..79).
    if (
        p["eye-open"]["gDebugToolsFaceViewerProbe+0x1c"] != 1
        or p["eye-half"]["gDebugToolsFaceViewerProbe+0x1c"] != 2
        or p["eye-closed"]["gDebugToolsFaceViewerProbe+0x1c"] != 3
        or p["eye-wink"]["gDebugToolsFaceViewerProbe+0x1c"] != 4
        or p["eye-auto-restored"]["gDebugToolsFaceViewerProbe+0x1c"] != 0
    ):
        raise FaceViewerCheckError("eyeMode cycle via DOWN failed")

    h_open = _region_hash(cps["eye-open"], "eye_only")
    h_blink_open_mid = _region_hash(cps["blink-open-mid"], "eye_only")
    h_blink_open_after = _region_hash(cps["blink-open-after"], "eye_only")
    h_half = _region_hash(cps["eye-half"], "eye_only")
    h_closed = _region_hash(cps["eye-closed"], "eye_only")
    h_blink_closed_mid = _region_hash(cps["blink-closed-mid"], "eye_only")
    h_blink_closed_restored = _region_hash(cps["blink-closed-restored"], "eye_only")
    h_wink = _region_hash(cps["eye-wink"], "eye_only")

    if p["blink-open-mid"]["gDebugToolsFaceViewerProbe+0x24"] != 1:
        raise FaceViewerCheckError("START #1 in Open mode did not increment blinkTriggerCount")
    if h_blink_open_mid == h_open:
        raise FaceViewerCheckError("START blink pulse in Open mode did not visually change eye_only region")
    if h_blink_open_after != h_open:
        raise FaceViewerCheckError("START blink pulse in Open mode did not return to Open eye_only region")

    if p["blink-closed-mid"]["gDebugToolsFaceViewerProbe+0x24"] != 2:
        raise FaceViewerCheckError("START #2 in Closed mode did not increment blinkTriggerCount")
    if h_blink_closed_mid == h_closed:
        raise FaceViewerCheckError("START blink pulse in Closed mode did not visibly animate eye_only region")
    if h_blink_closed_restored != h_closed:
        raise FaceViewerCheckError("START blink pulse in Closed mode failed to restore Closed eye state")

    distinct_eye_regions = len({h_open, h_half, h_closed, h_wink})
    if distinct_eye_regions != 4:
        raise FaceViewerCheckError(
            f"mouth-frozen eye_only region did not distinguish all 4 eye modes: "
            f"open={h_open[:10]} half={h_half[:10]} closed={h_closed[:10]} wink={h_wink[:10]}"
        )

    # 3b. Prove genuine unprompted automatic blinking (no START press!) in Auto
    #     mode with mouth frozen: both FID 2 (ordinary blinkKind==1) and FID 3
    #     (FACE_BLINK_CLOSED, blinkKind==6) must transition Open -> blink -> Open,
    #     contrasting with Open mode's 30-frame static suppression control above.
    def _assert_auto_blink_cycle(prefix: str, count: int, open_hash: str, label: str) -> None:
        hashes = [_region_hash(cps[f"{prefix}-{i}"], "eye_only") for i in range(count)]
        # Verify mouth remained frozen during the entire automatic blink window.
        for i in range(count):
            if _vram_mouth_tuple(p[f"{prefix}-{i}"]) != frozen_mouth_vram:
                raise FaceViewerCheckError(f"mouth VRAM changed during {label} auto-blink sample {i}")
            if p[f"{prefix}-{i}"]["gDebugToolsFaceViewerProbe+0x24"] != 2:
                raise FaceViewerCheckError(f"unexpected START trigger during {label} auto-blink window")
        non_open_indices = [i for i, h in enumerate(hashes) if h != open_hash]
        if not non_open_indices:
            raise FaceViewerCheckError(f"{label} did not perform an automatic blink in Auto mode")
        first_blink = non_open_indices[0]
        returned_open = any(hashes[i] == open_hash for i in range(first_blink + 1, count))
        if not returned_open:
            raise FaceViewerCheckError(f"{label} did not return to Open after automatic blink")

    _assert_auto_blink_cycle("auto-fid2", 20, h_open, "FID 2 (ordinary)")
    _assert_auto_blink_cycle("auto-fid3", 24, _region_hash(cps["fid3-open-a"], "eye_only"), "FID 3 (blinkKind==6)")

    # 4. Prove horizontal flip via SELECT with BOTH Mouth=Closed AND Eyes=Open
    #    completely frozen: flipped hash differs AND unflipped restores exact baseline!
    if (
        p["flipped-on"]["gDebugToolsFaceViewerProbe+0x20"] != 1
        or p["flipped-off"]["gDebugToolsFaceViewerProbe+0x20"] != 0
    ):
        raise FaceViewerCheckError("SELECT flip toggle failed")
    h_static_normal = _region_hash(cps["blink-open-after"], "portrait_box")
    h_static_flipped = _region_hash(cps["flipped-on"], "portrait_box")
    h_static_unflipped = _region_hash(cps["flipped-off"], "portrait_box")
    if h_static_flipped == h_static_normal:
        raise FaceViewerCheckError("SELECT flip did not change rendered 96x80 portrait pixels (animations frozen)")
    if h_static_unflipped != h_static_normal:
        raise FaceViewerCheckError("SELECT unflip did not restore exact frozen baseline portrait pixels")

    # 4b. Prove FID 3 (FACE_BLINK_CLOSED) stays wide open in Open mode across 30 frames,
    #     and also winks then rests Open (not both eyes closed) in Wink mode.
    if (
        p["fid3-open-a"]["gDebugToolsFaceViewerProbe+0x10"] != 3
        or p["fid3-open-a"]["gDebugToolsFaceViewerProbe+0x1c"] != 1
    ):
        raise FaceViewerCheckError(f"expected FID 3 in Open mode: {p['fid3-open-a']}")
    h_fid3_a = _region_hash(cps["fid3-open-a"], "eye_only")
    h_fid3_b = _region_hash(cps["fid3-open-b"], "eye_only")
    h_fid3_c = _region_hash(cps["fid3-open-c"], "eye_only")
    if not (h_fid3_a == h_fid3_b == h_fid3_c):
        raise FaceViewerCheckError(
            f"FACE_BLINK_CLOSED portrait (FID 3) spontaneously changed eyes in Open mode: "
            f"{h_fid3_a[:10]}, {h_fid3_b[:10]}, {h_fid3_c[:10]}"
        )
    if (
        p["fid3-wink-mid"]["gDebugToolsFaceViewerProbe+0x10"] != 3
        or p["fid3-wink-mid"]["gDebugToolsFaceViewerProbe+0x1c"] != 4
        or p["fid3-wink-rest"]["gDebugToolsFaceViewerProbe+0x10"] != 3
        or p["fid3-wink-rest"]["gDebugToolsFaceViewerProbe+0x1c"] != 4
    ):
        raise FaceViewerCheckError(
            f"expected FID 3 in Wink mode: mid={p['fid3-wink-mid']} rest={p['fid3-wink-rest']}"
        )
    h_fid3_wink_mid = _region_hash(cps["fid3-wink-mid"], "eye_only")
    h_fid3_wink_rest = _region_hash(cps["fid3-wink-rest"], "eye_only")
    if h_fid3_wink_mid == h_fid3_a:
        raise FaceViewerCheckError("FID 3 Wink pulse did not visually animate eye_only pixels")
    if h_fid3_wink_rest != h_fid3_a:
        raise FaceViewerCheckError(
            f"FID 3 Wink mode did not return to Open between pulses: "
            f"rest={h_fid3_wink_rest[:10]} open={h_fid3_a[:10]}"
        )

    # 5. Prove portrait stepping (+1, +10, -1, -10, -2 wrap to last) and pixel change.
    def _wrap_ord(delta: int) -> int:
        return ((initial_ord - 1 + delta) % portrait_count) + 1

    exp_plus_1 = _wrap_ord(1)
    exp_plus_11 = _wrap_ord(11)
    exp_plus_10 = _wrap_ord(10)
    exp_wrap_last = _wrap_ord(-2)

    if (
        p["step-plus-1"]["gDebugToolsFaceViewerProbe+0x14"] != exp_plus_1
        or (exp_plus_1 != initial_ord
            and p["step-plus-1"]["gDebugToolsFaceViewerProbe+0x10"] == first_fid)
        or p["step-plus-10"]["gDebugToolsFaceViewerProbe+0x14"] != exp_plus_11
        or p["step-minus-1"]["gDebugToolsFaceViewerProbe+0x14"] != exp_plus_10
        or p["step-minus-10"]["gDebugToolsFaceViewerProbe+0x14"] != initial_ord
        or p["step-minus-10"]["gDebugToolsFaceViewerProbe+0x10"] != first_fid
        or p["step-wrap-last"]["gDebugToolsFaceViewerProbe+0x14"] != exp_wrap_last
    ):
        raise FaceViewerCheckError(
            f"portrait stepping/wraparound failed: "
            f"+1={p['step-plus-1']['gDebugToolsFaceViewerProbe+0x14']} "
            f"+10={p['step-plus-10']['gDebugToolsFaceViewerProbe+0x14']} "
            f"-1={p['step-minus-1']['gDebugToolsFaceViewerProbe+0x14']} "
            f"-10={p['step-minus-10']['gDebugToolsFaceViewerProbe+0x14']} "
            f"wrap={p['step-wrap-last']['gDebugToolsFaceViewerProbe+0x14']}"
        )
    if (
        exp_plus_11 != initial_ord
        and _region_hash(cps["mouth-talk-restored"], "portrait_box")
        == _region_hash(cps["step-plus-10"], "portrait_box")
    ):
        raise FaceViewerCheckError("R (+10) step did not render a different character portrait")

    # 6. Prove clean close via B: PAL_OBJ(8) and shared gLCGRNValue restored byte-for-byte,
    #    Hub reopens, SRAM unchanged.
    after_viewer = p["after-viewer-close"]
    after_hub = p["after-hub-close"]
    if (
        after_viewer["gDebugToolsFaceViewerProbe+0x04"] != 1
        or after_viewer["gDebugToolsFaceViewerProbe+0x08"] != 0
        or after_viewer["sRegistryState+0x00"] != 1
    ):
        raise FaceViewerCheckError(f"after-viewer-close state unexpected: {after_viewer}")
    if after_hub["sRegistryState+0x00"] != 0:
        raise FaceViewerCheckError(f"Hub did not close cleanly on second B: {after_hub}")
    if _pal_obj8_tuple(p["before-open"]) != _pal_obj8_tuple(after_viewer):
        raise FaceViewerCheckError(
            "PAL_OBJ(8) was not restored byte-for-byte after closing Face Viewer"
        )
    if p["before-open"]["gLCGRNValue"] != after_viewer["gLCGRNValue"]:
        raise FaceViewerCheckError(
            f"gLCGRNValue was not restored after Face Viewer exit: "
            f"before=0x{p['before-open']['gLCGRNValue']:08x} "
            f"after=0x{after_viewer['gLCGRNValue']:08x}"
        )
    if (
        cps["before-open"]["sram_hash"] != cps["after-viewer-close"]["sram_hash"]
        or cps["before-open"]["sram_hash"] != cps["after-hub-close"]["sram_hash"]
    ):
        raise FaceViewerCheckError(
            "Face Viewer mutated SRAM: "
            f"{cps['before-open']['sram_hash']} -> {cps['after-hub-close']['sram_hash']}"
        )

    return {
        "rom": str(rom_path),
        "portrait_count": portrait_count,
        "first_face_id": first_fid,
        "distinct_talk_mouth_vram_frames": len(nonzero_talk),
        "distinct_eye_only_mode_hashes": distinct_eye_regions,
        "start_blink_open_restored": True,
        "start_blink_closed_restored": True,
        "frozen_flip_changed_and_restored": True,
        "fid3_blink_closed_open_stable": True,
        "fid3_wink_rests_open": True,
        "auto_blink_fid2_cycled_and_returned_open": True,
        "auto_blink_fid3_cycled_and_returned_open": True,
        "lcg_rn_restored_exact": True,
        "blink_trigger_count": p["blink-closed-mid"]["gDebugToolsFaceViewerProbe+0x24"],
        "step_count": p["step-wrap-last"]["gDebugToolsFaceViewerProbe+0x28"],
        "pal_obj8_restored_exact": True,
        "sram_hash_unchanged": cps["after-hub-close"]["sram_hash"],
    }


def _verify_prep_atmenu_restore(
    rom_path: Path,
    elf_path: Path,
    out_dir: Path,
) -> dict[str, Any]:
    """Prove Face Viewer on both Prep AtMenu AND standalone PrepMapMenu restores OBJ VRAM."""
    prep_base_path = PLAYTEST_DIR / "scenarios" / "debugtools-ch4-prep-positive-modern-debug.json"
    prep_base = json.loads(prep_base_path.read_text(encoding="utf-8"))
    frames = [f for f in prep_base["frames"] if f["start"] < 3520]
    frames.extend(
        [
            # Part A: Prep AtMenu -> Hub -> Page 2 -> Face Viewer -> B -> B.
            {"start": 3560, "end": 3566, "keys": ["SELECT", "R"]},
            {"start": 3600, "end": 3604, "keys": ["R"]},
            {"start": 3630, "end": 3633, "keys": ["DOWN"]},
            {"start": 3650, "end": 3653, "keys": ["DOWN"]},
            {"start": 3670, "end": 3673, "keys": ["DOWN"]},
            {"start": 3690, "end": 3693, "keys": ["DOWN"]},
            {"start": 3710, "end": 3714, "keys": ["A"]},
            {"start": 3760, "end": 3764, "keys": ["B"]},
            {"start": 3805, "end": 3809, "keys": ["B"]},
            # Part B: Exit AtMenu via ordinary B into standalone PrepMapMenu
            # (which owns help-button graphics at 0x06017000 via PrepHelpPrompt),
            # open Hub -> Page 2 -> Face Viewer -> B -> B, verify 0x06017000 intact!
            {"start": 3870, "end": 3875, "keys": ["B"]},
            {"start": 4050, "end": 4056, "keys": ["SELECT", "R"]},
            {"start": 4090, "end": 4094, "keys": ["R"]},
            {"start": 4120, "end": 4123, "keys": ["DOWN"]},
            {"start": 4140, "end": 4143, "keys": ["DOWN"]},
            {"start": 4160, "end": 4163, "keys": ["DOWN"]},
            {"start": 4180, "end": 4183, "keys": ["DOWN"]},
            {"start": 4200, "end": 4204, "keys": ["A"]},
            {"start": 4250, "end": 4254, "keys": ["B"]},
            {"start": 4295, "end": 4299, "keys": ["B"]},
        ]
    )
    probes = [
        {"address": "gDebugToolsFaceViewerProbe+0x00", "size": 4},
        {"address": "gDebugToolsFaceViewerProbe+0x04", "size": 4},
        {"address": "gDebugToolsFaceViewerProbe+0x08", "size": 4},
        {"address": "sRegistryState+0x00", "size": 4},
    ]
    # Sample Prep Start/B button OBJ VRAM at 0x06016000..0x06016014, active portrait face/hair tiles at 0x06016100/0x060163A0, and banner/help-buttons at 0x06017000..0x0601700F + 0x06017160 (OAM2_CHR(0x38B)).
    for addr in (
        0x06016000, 0x06016004, 0x06016008, 0x0601600C, 0x06016010, 0x06016014,
        0x06016100, 0x060163A0,
        0x06017000, 0x06017004, 0x06017008, 0x0601700C, 0x06017160,
    ):
        probes.append({"address": f"0x{addr:08x}", "size": 4})
    for pal_off in range(0x300, 0x320, 4):
        probes.append({"address": f"gPaletteBuffer+0x{pal_off:03x}", "size": 4})

    scenario_data = {
        "schema_version": 1,
        "name": "debugtools-face-viewer-prep-atmenu-and-mapmenu-restore",
        "description": "Issue #635 Prep AtMenu and standalone PrepMapMenu Face Viewer OBJ VRAM restoration check.",
        "frames": frames,
        "checkpoints": [
            {"name": "prep-before", "frame": 3520, "framebuffer": False, "sram_hash": True, "probes": probes},
            {"name": "prep-viewer-open", "frame": 3740, "framebuffer": False, "sram_hash": False, "probes": probes},
            {"name": "prep-after-close", "frame": 3840, "framebuffer": False, "sram_hash": True, "probes": probes},
            {"name": "mapmenu-before", "frame": 4010, "framebuffer": False, "sram_hash": True, "probes": probes},
            {"name": "mapmenu-viewer-open", "frame": 4230, "framebuffer": False, "sram_hash": False, "probes": probes},
            {"name": "mapmenu-after-close", "frame": 4330, "framebuffer": False, "sram_hash": True, "probes": probes},
        ],
    }
    backend = out_dir / "gba-playtest-backend"
    gba_playtest.build_backend(backend)
    scenario = gba_playtest.parse_scenario_data(
        scenario_data,
        source=f"debugtools-face-viewer-prep:{rom_path.name}",
        symbol_resolver=ElfSymbolResolver(elf_path),
    )
    capture = gba_playtest.capture(
        rom_path,
        scenario,
        backend_path=backend,
        work_dir=out_dir,
    )
    cps = {cp["name"]: cp for cp in capture["checkpoints"]}
    p = {name: _probe_map(cp) for name, cp in cps.items()}
    atmenu_addrs = [f"0x{a:08x}" for a in (0x06016000, 0x06016004, 0x06016008, 0x0601600C, 0x06016010, 0x06016014, 0x06017000, 0x06017004)]
    face_slot_addrs = [f"0x{a:08x}" for a in (0x06016100, 0x060163A0)]
    mapmenu_help_addrs = [f"0x{a:08x}" for a in (0x06017000, 0x06017004, 0x06017008, 0x0601700C, 0x06017160)]

    before_vram = tuple(p["prep-before"][a] for a in atmenu_addrs)
    open_vram = tuple(p["prep-viewer-open"][a] for a in atmenu_addrs)
    after_vram = tuple(p["prep-after-close"][a] for a in atmenu_addrs)

    if p["prep-viewer-open"]["gDebugToolsFaceViewerProbe+0x08"] != 1:
        raise FaceViewerCheckError("Face Viewer did not open on Prep AtMenu")
    if open_vram == before_vram:
        raise FaceViewerCheckError("Face Viewer did not write portrait into Prep OBJ VRAM as expected")
    if (
        p["prep-after-close"]["gDebugToolsFaceViewerProbe+0x08"] != 0
        or p["prep-after-close"]["gDebugToolsFaceViewerProbe+0x04"] != 1
        or p["prep-after-close"]["sRegistryState+0x00"] != 0
    ):
        raise FaceViewerCheckError(f"Prep AtMenu Face Viewer close state unexpected: {p['prep-after-close']}")
    if after_vram != before_vram:
        raise FaceViewerCheckError(
            f"Prep AtMenu OBJ VRAM (0x06016000/0x06017000) not restored after Face Viewer exit: "
            f"before={before_vram} after={after_vram}"
        )
    if _pal_obj8_tuple(p["prep-before"]) != _pal_obj8_tuple(p["prep-after-close"]):
        raise FaceViewerCheckError("Prep AtMenu PAL_OBJ(8) not restored after Face Viewer exit")

    # Standalone PrepMapMenu check: Face Viewer renders its 0x1000-byte sheet
    # into 0x06016000..0x06016FFF while 0x06017000.. (Img_PrepHelpButtonSprites)
    # stays non-zero, distinct from AtMenu's banner, and byte-identical on exit!
    mm_before = tuple(p["mapmenu-before"][a] for a in mapmenu_help_addrs)
    mm_after = tuple(p["mapmenu-after-close"][a] for a in mapmenu_help_addrs)
    mm_face_open = tuple(p["mapmenu-viewer-open"][a] for a in face_slot_addrs)
    atmenu_banner = tuple(p["prep-before"][a] for a in mapmenu_help_addrs)
    if p["mapmenu-viewer-open"]["gDebugToolsFaceViewerProbe+0x08"] != 1:
        raise FaceViewerCheckError("Face Viewer did not open on standalone PrepMapMenu")
    if mm_face_open == (0,) * len(face_slot_addrs):
        raise FaceViewerCheckError("Face Viewer did not render portrait tiles at 0x06016000 on PrepMapMenu")
    if mm_before == (0,) * len(mapmenu_help_addrs) or mm_before == atmenu_banner:
        raise FaceViewerCheckError(
            f"Standalone PrepMapMenu 0x06017000 did not hold distinct non-zero help-button tiles: "
            f"mapmenu={mm_before} atmenu_banner={atmenu_banner}"
        )
    if (
        p["mapmenu-after-close"]["gDebugToolsFaceViewerProbe+0x08"] != 0
        or p["mapmenu-after-close"]["gDebugToolsFaceViewerProbe+0x04"] != 2
        or p["mapmenu-after-close"]["sRegistryState+0x00"] != 0
    ):
        raise FaceViewerCheckError(f"PrepMapMenu Face Viewer close state unexpected: {p['mapmenu-after-close']}")
    if mm_after != mm_before:
        raise FaceViewerCheckError(
            f"Standalone PrepMapMenu help-button OBJ VRAM (0x06017000) was corrupted on Face Viewer exit: "
            f"before={mm_before} after={mm_after}"
        )
    if _pal_obj8_tuple(p["mapmenu-before"]) != _pal_obj8_tuple(p["mapmenu-after-close"]):
        raise FaceViewerCheckError("PrepMapMenu PAL_OBJ(8) not restored after Face Viewer exit")
    if (
        cps["prep-before"]["sram_hash"] != cps["prep-after-close"]["sram_hash"]
        or cps["prep-before"]["sram_hash"] != cps["mapmenu-after-close"]["sram_hash"]
    ):
        raise FaceViewerCheckError("Prep AtMenu/PrepMapMenu Face Viewer mutated SRAM")

    return {
        "prep_atmenu_obj_vram_restored_exact": True,
        "prep_mapmenu_help_obj_vram_restored_exact": True,
        "prep_pal_obj8_restored_exact": True,
        "prep_sram_unchanged": cps["mapmenu-after-close"]["sram_hash"],
    }


def _verify_map_player_phase_restore(
    rom_path: Path,
    elf_path: Path,
    out_dir: Path,
) -> dict[str, Any]:
    """Prove Face Viewer on live Map Player Phase animates, restores sprites/lock/RNG, and resumes map input."""
    map_base_path = PLAYTEST_DIR / "scenarios" / "debugtools-map-hub-modern-debug.json"
    map_base = json.loads(map_base_path.read_text(encoding="utf-8"))
    frames = [f for f in map_base["frames"] if f["start"] < 10896]
    frames.extend(
        [
            {"start": 10920, "end": 10926, "keys": ["SELECT", "R"]},
            {"start": 10960, "end": 10964, "keys": ["R"]},
            {"start": 10990, "end": 10993, "keys": ["DOWN"]},
            {"start": 11010, "end": 11013, "keys": ["DOWN"]},
            {"start": 11030, "end": 11033, "keys": ["DOWN"]},
            {"start": 11050, "end": 11053, "keys": ["DOWN"]},
            {"start": 11070, "end": 11074, "keys": ["A"]},
            # Sample live talking mouth across frames 11095..11130, then exit B -> B.
            {"start": 11145, "end": 11149, "keys": ["B"]},
            {"start": 11190, "end": 11194, "keys": ["B"]},
            # Move map cursor RIGHT to prove live player interaction restored.
            {"start": 11245, "end": 11251, "keys": ["RIGHT"]},
        ]
    )
    probes: list[dict[str, Any]] = [
        {"address": "gDebugToolsFaceViewerProbe+0x00", "size": 4},
        {"address": "gDebugToolsFaceViewerProbe+0x04", "size": 4},
        {"address": "gDebugToolsFaceViewerProbe+0x08", "size": 4},
        {"address": "sRegistryState+0x00", "size": 4},
        {"address": "gBmSt+0x01", "size": 1},   # gBmSt.lock
        {"address": "gBmSt+0x14", "size": 2},   # gBmSt.playerCursor.x
        {"address": "gLCGRNValue", "size": 4},
    ]
    for vram_addr in (0x060163A0, 0x060163B0, 0x060163C0, 0x060167A0, 0x060167B0, 0x060167C0):
        probes.append({"address": f"0x{vram_addr:08x}", "size": 4})
    for pal_off in range(0x300, 0x320, 4):
        probes.append({"address": f"gPaletteBuffer+0x{pal_off:03x}", "size": 4})

    checkpoints: list[dict[str, Any]] = [
        {"name": "map-before", "frame": 10896, "framebuffer": False, "sram_hash": True, "probes": probes},
    ]
    for idx in range(8):
        checkpoints.append(
            {
                "name": f"map-talk-{idx}",
                "frame": 11095 + idx * 5,
                "framebuffer": False,
                "sram_hash": False,
                "probes": probes,
            }
        )
    checkpoints.extend(
        [
            {"name": "map-viewer-closed", "frame": 11170, "framebuffer": False, "sram_hash": True, "probes": probes},
            {"name": "map-after-close", "frame": 11230, "framebuffer": False, "sram_hash": True, "probes": probes},
            {"name": "map-after-cursor", "frame": 11270, "framebuffer": False, "sram_hash": True, "probes": probes},
        ]
    )

    scenario_data = {
        "schema_version": 1,
        "name": "debugtools-face-viewer-map-player-phase-restore",
        "description": "Issue #635 live Map Player Phase Face Viewer animation and restoration check.",
        "frames": frames,
        "checkpoints": checkpoints,
    }
    backend = out_dir / "gba-playtest-backend"
    gba_playtest.build_backend(backend)
    scenario = gba_playtest.parse_scenario_data(
        scenario_data,
        source=f"debugtools-face-viewer-map:{rom_path.name}",
        symbol_resolver=ElfSymbolResolver(elf_path),
    )
    capture = gba_playtest.capture(
        rom_path,
        scenario,
        backend_path=backend,
        work_dir=out_dir,
    )
    cps = {cp["name"]: cp for cp in capture["checkpoints"]}
    p = {name: _probe_map(cp) for name, cp in cps.items()}

    if p["map-talk-0"]["gDebugToolsFaceViewerProbe+0x08"] != 1:
        raise FaceViewerCheckError("Face Viewer did not open on Map Player Phase")
    map_talk_vrams = {_vram_mouth_tuple(p[f"map-talk-{i}"]) for i in range(8)}
    nonzero_map_talk = {v for v in map_talk_vrams if any(w != 0 for w in v)}
    if len(nonzero_map_talk) < 2:
        raise FaceViewerCheckError(
            f"Map Player Phase Face Viewer did not animate >= 2 distinct Talk mouth VRAM frames: {len(nonzero_map_talk)}"
        )

    before = p["map-before"]
    viewer_closed = p["map-viewer-closed"]
    after_close = p["map-after-close"]
    after_cursor = p["map-after-cursor"]
    if (
        viewer_closed["gDebugToolsFaceViewerProbe+0x08"] != 0
        or viewer_closed["gDebugToolsFaceViewerProbe+0x04"] != 1
        or viewer_closed["sRegistryState+0x00"] != 1
    ):
        raise FaceViewerCheckError(f"Map Player Phase Face Viewer close->hub state unexpected: {viewer_closed}")
    if _pal_obj8_tuple(before) != _pal_obj8_tuple(viewer_closed):
        raise FaceViewerCheckError("Map Player Phase PAL_OBJ(8) not restored byte-for-byte on Face Viewer exit")
    if (
        after_close["gDebugToolsFaceViewerProbe+0x08"] != 0
        or after_close["gDebugToolsFaceViewerProbe+0x04"] != 1
        or after_close["sRegistryState+0x00"] != 0
    ):
        raise FaceViewerCheckError(f"Map Player Phase Hub close state unexpected: {after_close}")
    if after_close["gBmSt+0x01"] != before["gBmSt+0x01"]:
        raise FaceViewerCheckError(
            f"Map Player Phase gBmSt.lock not restored: before={before['gBmSt+0x01']} after={after_close['gBmSt+0x01']}"
        )
    if before["gLCGRNValue"] != viewer_closed["gLCGRNValue"]:
        raise FaceViewerCheckError(
            f"Map Player Phase gLCGRNValue not restored: before=0x{before['gLCGRNValue']:08x} after=0x{viewer_closed['gLCGRNValue']:08x}"
        )
    if after_cursor["gBmSt+0x14"] != after_close["gBmSt+0x14"] + 1:
        raise FaceViewerCheckError(
            f"Map Player Phase cursor did not respond to RIGHT after Face Viewer exit: "
            f"close_x={after_close['gBmSt+0x14']} after_x={after_cursor['gBmSt+0x14']}"
        )
    if (
        cps["map-before"]["sram_hash"] != cps["map-after-close"]["sram_hash"]
        or cps["map-before"]["sram_hash"] != cps["map-after-cursor"]["sram_hash"]
    ):
        raise FaceViewerCheckError("Map Player Phase Face Viewer mutated SRAM")

    return {
        "map_distinct_talk_mouth_vram_frames": len(nonzero_map_talk),
        "map_lock_restored": after_close["gBmSt+0x01"],
        "map_cursor_moved_right": [after_close["gBmSt+0x14"], after_cursor["gBmSt+0x14"]],
        "map_pal_obj8_restored_exact": True,
        "map_lcg_rn_restored_exact": True,
        "map_sram_unchanged": cps["map-after-cursor"]["sram_hash"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", required=True, type=Path)
    parser.add_argument("--elf", required=True, type=Path)
    parser.add_argument("--config", required=True, choices=("debug", "release"))
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--nm", default=shutil.which("arm-none-eabi-nm") or "arm-none-eabi-nm")
    parser.add_argument("--expected-portrait-count", type=int, default=None)
    parser.add_argument("--title-open-frame", type=int, default=600)
    args = parser.parse_args(argv)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    try:
        _verify_symbols(args.elf, args.config, args.nm)
        summary: dict[str, Any] = {"config": args.config, "symbols_verified": True}
        if args.config == "debug":
            summary["runtime"] = _verify_debug_runtime(
                args.rom,
                args.elf,
                args.out_dir,
                expected_portrait_count=args.expected_portrait_count,
                title_open_frame=args.title_open_frame,
            )
            if args.title_open_frame == 600:
                summary["prep_atmenu_restore"] = _verify_prep_atmenu_restore(
                    args.rom,
                    args.elf,
                    args.out_dir,
                )
                summary["map_player_phase_restore"] = _verify_map_player_phase_restore(
                    args.rom,
                    args.elf,
                    args.out_dir,
                )
    except (FaceViewerCheckError, gba_playtest.PlaytestError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
