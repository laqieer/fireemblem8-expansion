"""Pixel-accurate FE8 80x72 portrait PNG and 96x80 animated full-face GIF exporter for Restoration of Grado wiki pages.

Resolves every playable character's live `portraitId` through:
  1. Custom Grado formatted portrait packages in `examples/restoration-of-grado/assets/manifest.json`
     (`graphics/portraits/grado/<name>/<name>.png` + JASC `.pal` sidecar, `alias.mode != "existing-components"`).
  2. Shipped FE8 portrait tilesets in `assets/portrait_registry.json`
     (`graphics/portrait/<img|pal>`), assembled identically to `src/face.c`
     (`PutFace80x72_Core`, `PutFace80x72_Standard`, `PutFace80x72_Raised`,
     `ShouldFaceBeRaised`, `graphics/misc/gBattleForecast_{0,1}.tsa.bin`).

Output status PNGs are 80x72 RGBA (palette index 0 transparent), matching classic FE8 status
portraits and `fireemblem.net/fe/fe8/fe8--data/jiaru.htm`.
Animated full-face GIFs for the 8 new original Grado playable characters are 96x80 transparent
GIFs matching `gSprite_Face96x96`, `FaceBlink_AnimLoop`, and `FaceMouth_Loop` in `src/face.c`.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
import struct
from typing import Any

try:
    import numpy as np
    from PIL import Image
except ImportError:  # pragma: no cover - optional for --validate / --skip-portraits
    np = None  # type: ignore[assignment]
    Image = None  # type: ignore[assignment]

import data_loader

PORTRAIT_W = 80
PORTRAIT_H = 72
FULL_PORTRAIT_W = 96
FULL_PORTRAIT_H = 80

# GBA-accurate FE8 full-face animation loop: (eye_state, mouth_state, duration_ms)
# eye_state:   "open" (base main portrait), "half" (eyeOpen 32x16), "closed" (eyeClosed 32x16)
# mouth_state: "closed" (mouthClosed 32x16), "half" (mouthHalf 32x16), "open" (mouthOpen 32x16)
# FaceBlink_AnimLoop (src/face.c) holds half/closed/half for 3 GBA frames each (~50 ms at 59.73 Hz,
# rounded to GIF's 10 ms tick resolution).
FULL_PORTRAIT_ANIMATION_SCRIPT: tuple[tuple[str, str, int], ...] = (
    ("open", "closed", 550),
    ("half", "closed", 50),
    ("closed", "closed", 50),
    ("half", "closed", 50),
    ("open", "closed", 350),
    ("open", "half", 90),
    ("open", "open", 110),
    ("open", "half", 90),
    ("open", "closed", 100),
    ("open", "half", 90),
    ("open", "open", 110),
    ("half", "half", 50),
    ("closed", "closed", 50),
    ("half", "half", 50),
    ("open", "open", 110),
    ("open", "half", 90),
    ("open", "closed", 120),
    ("open", "half", 90),
    ("open", "open", 110),
    ("open", "half", 90),
    ("open", "closed", 450),
)


@dataclass(frozen=True)
class _CustomPortraitSpec:
    png_path: Path
    pal_path: Path | None
    frames: dict[str, list[int]]
    eye_anchor: tuple[int, int]
    mouth_anchor: tuple[int, int]


def _require_imaging_deps() -> None:
    if np is None or Image is None:
        raise RuntimeError(
            "Rendering character portrait PNGs requires Pillow and NumPy "
            "(install python3-pil and python3-numpy, or pass --skip-portraits)."
        )


def _parse_raised_portrait_ids(repo_root: Path) -> set[int]:
    """Parse ShouldFaceBeRaised() portrait IDs directly from src/face.c and include/constants/faces.h."""
    faces_h = (repo_root / "include/constants/faces.h").read_text(encoding="utf-8")
    fid_vals: dict[str, int] = {}
    for m in re.finditer(r"\b(FID_\w+)\s*=\s*(0x[0-9A-Fa-f]+|\d+)", faces_h):
        fid_vals[m.group(1)] = int(m.group(2), 0)

    face_c = (repo_root / "src/face.c").read_text(encoding="utf-8")
    fn_m = re.search(r"ShouldFaceBeRaised\s*\([^)]*\)\s*\{(.*?)\n\}", face_c, re.DOTALL)
    if not fn_m:
        raise RuntimeError("ShouldFaceBeRaised() not found in src/face.c")
    raised: set[int] = set()
    for cm in re.finditer(r"case\s+(FID_\w+)\s*:", fn_m.group(1)):
        sym = cm.group(1)
        if sym not in fid_vals:
            raise RuntimeError(f"Unresolved portrait symbol {sym} in ShouldFaceBeRaised()")
        raised.add(fid_vals[sym])
    return raised


def _load_tsa_tilemap(path: Path) -> list[list[int]]:
    """Decode an FE8 .tsa.bin headered tilemap (rows stored bottom-to-top) into top-to-bottom tile IDs."""
    raw = path.read_bytes()
    if len(raw) < 2:
        raise RuntimeError(f"Truncated TSA file: {path}")
    w = raw[0] + 1
    h = raw[1] + 1
    entries = struct.unpack_from(f"<{w * h}H", raw, 2)
    rows = [list(entries[r * w : (r + 1) * w]) for r in range(h)]
    rows.reverse()
    return rows


def _load_agbpal_rgba(path: Path) -> Any:
    """Decode a 16-color GBA RGB555 .agbpal into a (16, 4) uint8 RGBA lookup table (index 0 transparent)."""
    _require_imaging_deps()
    raw = path.read_bytes()
    if len(raw) < 32:
        raise RuntimeError(f"Truncated .agbpal palette: {path}")
    pal = np.zeros((16, 4), dtype=np.uint8)
    for i in range(16):
        val = struct.unpack_from("<H", raw, i * 2)[0]
        r = ((val >> 0) & 31) * 255 // 31
        g = ((val >> 5) & 31) * 255 // 31
        b = ((val >> 10) & 31) * 255 // 31
        pal[i] = (r, g, b, 0 if i == 0 else 255)
    return pal


def _rgb555_channel_upconvert(val8: int) -> int:
    """Round-trip an 8-bit RGB channel through GBA RGB555 (c >> 3) and gbagfx full-range upconversion."""
    return ((val8 >> 3) * 255) // 31


def _load_jasc_pal_rgba(path: Path) -> Any:
    """Decode a 16-color JASC-PAL .pal sidecar via GBA RGB555 quantization into (16, 4) uint8 RGBA."""
    _require_imaging_deps()
    lines = [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if len(lines) < 19 or lines[0] != "JASC-PAL":
        raise RuntimeError(f"Invalid JASC-PAL file: {path}")
    pal = np.zeros((16, 4), dtype=np.uint8)
    for i in range(16):
        r, g, b = (int(x) for x in lines[3 + i].split()[:3])
        pal[i] = (
            _rgb555_channel_upconvert(r),
            _rgb555_channel_upconvert(g),
            _rgb555_channel_upconvert(b),
            0 if i == 0 else 255,
        )
    return pal


def _assemble_tileset_portrait_80x72(
    idx_sheet: Any,
    pal_rgba: Any,
    tsa_rows: list[list[int]],
    x_mouth: int,
    y_mouth: int,
    raised: bool,
) -> Any:
    """Assemble an FE8 256x32 portrait tileset into an 80x72 RGBA bust matching PutFace80x72_Core()."""
    _require_imaging_deps()
    tm = [list(r) for r in tsa_rows]
    # Overlay closed-mouth 4x2 tiles (0x1C..0x1F, 0x3C..0x3F) per PutFace80x72_Standard/Raised
    mx = x_mouth - 1
    my = y_mouth - (1 if raised else 0)
    for dy in range(2):
        for dx in range(4):
            ty, tx = my + dy, mx + dx
            if 0 <= ty < 9 and 0 <= tx < 10:
                tm[ty][tx] = dy * 0x20 + 0x1C + dx

    # Clear upper side-margin columns per src/face.c:739-742
    for row in range(5):
        tm[row][0] = -1
        tm[row][9] = -1

    rgba = np.zeros((PORTRAIT_H, PORTRAIT_W, 4), dtype=np.uint8)
    for ty in range(9):
        for tx in range(10):
            tid = tm[ty][tx]
            if tid < 0:
                continue
            tile_num = tid & 0x3FF
            sr = (tile_num // 32) * 8
            sc = (tile_num % 32) * 8
            tile = idx_sheet[sr : sr + 8, sc : sc + 8] & 0xF
            if tid & 0x400:
                tile = tile[:, ::-1]
            if tid & 0x800:
                tile = tile[::-1, :]
            rgba[ty * 8 : (ty + 1) * 8, tx * 8 : (tx + 1) * 8] = pal_rgba[tile]
    return Image.fromarray(rgba, mode="RGBA")


def _pack_formatted_sheet_to_tileset(idx_sheet: Any, frames: dict[str, list[int]]) -> Any:
    """Pack a formatted 128x112 FE7/FE8 portrait sheet into FE8's 32x4 (256x32) VRAM tileset layout.

    Mirrors `scripts/assets/manifest.py::_pack_portrait_tileset_2d` exactly so custom formatted
    portraits flow through the same `_assemble_tileset_portrait_80x72()` pipeline as shipped FE8 portraits.
    """
    _require_imaging_deps()
    mx, my, mw, mh = (int(v) for v in frames["main"])
    is_full_96x80 = (mw == 96 and mh == 80)
    if not is_full_96x80 and not (mw == 80 and mh == 72):
        raise RuntimeError(f"Unsupported formatted portrait main frame size: {(mx, my, mw, mh)}")

    tileset = np.zeros((32, 256), dtype=np.uint8)

    def put_tile(tid: int, src_x: int, src_y: int) -> None:
        dr = (tid // 32) * 8
        dc = (tid % 32) * 8
        tileset[dr : dr + 8, dc : dc + 8] = idx_sheet[src_y : src_y + 8, src_x : src_x + 8] & 0xF

    center_col_offset = 2 if is_full_96x80 else 1
    for ty in range(4):
        for tx in range(8):
            put_tile(ty * 32 + tx, mx + (tx + center_col_offset) * 8, my + ty * 8)
            put_tile(ty * 32 + tx + 8, mx + (tx + center_col_offset) * 8, my + (ty + 4) * 8)
    for tx in range(4):
        put_tile(0x10 + tx, mx + (tx + center_col_offset) * 8, my + 8 * 8)
        put_tile(0x50 + tx, mx + (tx + center_col_offset + 4) * 8, my + 8 * 8)
        if is_full_96x80:
            put_tile(0x30 + tx, mx + (tx + center_col_offset) * 8, my + 9 * 8)
            put_tile(0x70 + tx, mx + (tx + center_col_offset + 4) * 8, my + 9 * 8)
    if is_full_96x80:
        for idx_r, src_row in enumerate((6, 7, 8, 9)):
            put_tile(idx_r * 32 + 0x14, mx + 0 * 8, my + src_row * 8)
            put_tile(idx_r * 32 + 0x15, mx + 1 * 8, my + src_row * 8)
            put_tile(idx_r * 32 + 0x16, mx + 10 * 8, my + src_row * 8)
            put_tile(idx_r * 32 + 0x17, mx + 11 * 8, my + src_row * 8)
    else:
        for idx_r, src_row in enumerate((6, 7, 8)):
            put_tile(idx_r * 32 + 0x15, mx, my + src_row * 8)
            put_tile(idx_r * 32 + 0x16, mx + 9 * 8, my + src_row * 8)

    eox, eoy = int(frames["eyeOpen"][0]), int(frames["eyeOpen"][1])
    ecx, ecy = int(frames["eyeClosed"][0]), int(frames["eyeClosed"][1])
    mcx, mcy = int(frames["mouthClosed"][0]), int(frames["mouthClosed"][1])
    for dy in range(2):
        for dx in range(4):
            put_tile(dy * 32 + 0x18 + dx, eox + dx * 8, eoy + dy * 8)
            put_tile((dy + 2) * 32 + 0x18 + dx, ecx + dx * 8, ecy + dy * 8)
            put_tile(dy * 32 + 0x1C + dx, mcx + dx * 8, mcy + dy * 8)
    return tileset


def _assemble_full_portrait_indices_96x80(
    idx_sheet: Any,
    frames: dict[str, list[int]],
    eye_anchor: tuple[int, int],
    mouth_anchor: tuple[int, int],
    eye_state: str,
    mouth_state: str,
) -> Any:
    """Assemble one 96x80 indexed full-face frame matching gSprite_Face96x96, FaceBlink, and FaceMouth."""
    _require_imaging_deps()
    mx, my, mw, mh = (int(v) for v in frames["main"])
    if mw != FULL_PORTRAIT_W or mh != FULL_PORTRAIT_H:
        raise RuntimeError(
            f"Animated full-face GIF requires a {FULL_PORTRAIT_W}x{FULL_PORTRAIT_H} main frame, got {(mw, mh)}"
        )

    canvas = (idx_sheet[my : my + FULL_PORTRAIT_H, mx : mx + FULL_PORTRAIT_W] & 0xF).copy()
    # gSprite_Face96x96 renders center 64x80 (cols 2..9) plus lower shoulders (cols 0..1, 10..11, rows 6..9).
    # Upper shoulder corners (y < 48, x < 16 or x >= 80) are never drawn by hardware OAM -> transparent index 0.
    canvas[:48, :16] = 0
    canvas[:48, 80:] = 0

    def _overlay_32x16(frame_key: str, anchor: tuple[int, int]) -> None:
        fx, fy, fw, fh = (int(v) for v in frames[frame_key])
        if fw != 32 or fh != 16:
            raise RuntimeError(f"Expected 32x16 overlay for {frame_key}, got {(fw, fh)}")
        patch = idx_sheet[fy : fy + fh, fx : fx + fw] & 0xF
        dx, dy = anchor[0] * 8, anchor[1] * 8
        if dx < 0 or dy < 0 or dx + fw > FULL_PORTRAIT_W or dy + fh > FULL_PORTRAIT_H:
            raise RuntimeError(f"Overlay {frame_key} at {(dx, dy)} exceeds {FULL_PORTRAIT_W}x{FULL_PORTRAIT_H}")
        region = canvas[dy : dy + fh, dx : dx + fw]
        mask = patch != 0
        region[mask] = patch[mask]

    mouth_key_map = {
        "closed": "mouthClosed",
        "half": "mouthHalf" if "mouthHalf" in frames else "mouthOpen",
        "open": "mouthOpen",
    }
    if mouth_state not in mouth_key_map:
        raise RuntimeError(f"Unsupported mouth_state: {mouth_state!r}")
    _overlay_32x16(mouth_key_map[mouth_state], mouth_anchor)

    if eye_state == "half":
        _overlay_32x16("eyeOpen", eye_anchor)
    elif eye_state == "closed":
        _overlay_32x16("eyeClosed", eye_anchor)
    elif eye_state != "open":
        raise RuntimeError(f"Unsupported eye_state: {eye_state!r}")

    return canvas


def _indexed_frame_to_pil_p(indices: Any, pal_rgba: Any) -> Any:
    """Wrap a (H, W) uint8 4bpp index array into a PIL mode-'P' image with exact GBA RGB555 palette."""
    _require_imaging_deps()
    im = Image.fromarray(indices.astype(np.uint8), mode="P")
    flat_pal: list[int] = []
    for i in range(16):
        flat_pal.extend(int(pal_rgba[i, c]) for c in range(3))
    flat_pal.extend([0] * (256 * 3 - len(flat_pal)))
    im.putpalette(flat_pal)
    im.info["transparency"] = 0
    return im


class CharacterPortraitRenderer:
    """Renders 80x72 RGBA portrait PNGs and 96x80 animated full-face GIFs for Restoration of Grado."""

    def __init__(self, g: data_loader.GradoGameData) -> None:
        _require_imaging_deps()
        self.g = g
        self.repo_root = g.repo_root
        self.raised_fids = _parse_raised_portrait_ids(self.repo_root)
        self.tsa_standard = _load_tsa_tilemap(self.repo_root / "graphics/misc/gBattleForecast_0.tsa.bin")
        self.tsa_raised = _load_tsa_tilemap(self.repo_root / "graphics/misc/gBattleForecast_1.tsa.bin")

        # 1. Index shipped FE8 portrait registry entries first
        reg = json.loads((self.repo_root / "assets/portrait_registry.json").read_text(encoding="utf-8"))
        self.registry_by_pid: dict[int, dict[str, Any]] = {
            int(e["id"]): dict(e) for e in reg.get("entries", [])
        }

        # 2. Index custom Grado formatted portrait packages (and apply existing-components alias overrides)
        self.custom_by_pid: dict[int, _CustomPortraitSpec] = {}
        manifest = json.loads(
            (self.repo_root / "examples/restoration-of-grado/assets/manifest.json").read_text(encoding="utf-8")
        )
        for asset in manifest.get("assets", []):
            if asset.get("kind") != "formatted-portrait-package":
                continue
            sources = asset.get("sources", [])
            if len(sources) < 2:
                continue
            meta = json.loads((self.repo_root / sources[1]).read_text(encoding="utf-8"))
            pid = int(asset["ownership"]["portraitId"])
            alias_info = meta.get("alias", {})
            if alias_info.get("mode") == "existing-components":
                # Mirror scripts/assets/manifest.py::render_portrait_data alias overrides
                if pid in self.registry_by_pid:
                    entry = self.registry_by_pid[pid]
                    comps = alias_info.get("components", {})
                    for comp_k in ("img", "pal"):
                        if comps.get(comp_k):
                            entry[comp_k] = comps[comp_k]
                    mouth_anchor = meta.get("anchors", {}).get("mouth")
                    if mouth_anchor and len(mouth_anchor) == 2:
                        entry["xMouth"] = int(mouth_anchor[0])
                        entry["yMouth"] = int(mouth_anchor[1])
                continue
            png_path = self.repo_root / sources[0]
            pal_path = (self.repo_root / sources[2]) if len(sources) >= 3 else None
            frames = dict(meta.get("frames", {}))
            eyes_raw = meta.get("anchors", {}).get("eyes", [2, 2])
            mouth_raw = meta.get("anchors", {}).get("mouth", [2, 5])
            self.custom_by_pid[pid] = _CustomPortraitSpec(
                png_path=png_path,
                pal_path=pal_path,
                frames=frames,
                eye_anchor=(int(eyes_raw[0]), int(eyes_raw[1])),
                mouth_anchor=(int(mouth_raw[0]), int(mouth_raw[1])),
            )

    def _load_custom_sheet_and_palette(self, spec: _CustomPortraitSpec) -> tuple[Any, Any]:
        with Image.open(spec.png_path) as im:
            idx_sheet = np.asarray(im)
            if spec.pal_path is not None and spec.pal_path.is_file():
                pal_rgba = _load_jasc_pal_rgba(spec.pal_path)
            else:
                raw_pal = im.getpalette()
                if not raw_pal:
                    raise RuntimeError(f"Indexed palette missing from portrait PNG: {spec.png_path}")
                pal_rgba = np.zeros((16, 4), dtype=np.uint8)
                color_count = min(16, len(raw_pal) // 3)
                for i in range(color_count):
                    pal_rgba[i] = (
                        _rgb555_channel_upconvert(raw_pal[i * 3]),
                        _rgb555_channel_upconvert(raw_pal[i * 3 + 1]),
                        _rgb555_channel_upconvert(raw_pal[i * 3 + 2]),
                        0 if i == 0 else 255,
                    )
        return idx_sheet, pal_rgba

    def render_portrait_image(self, portrait_id: int) -> Any:
        """Render a single 80x72 RGBA portrait image for the given FE8/Grado portrait ID."""
        raised = portrait_id in self.raised_fids
        tsa_rows = self.tsa_raised if raised else self.tsa_standard
        if portrait_id in self.custom_by_pid:
            spec = self.custom_by_pid[portrait_id]
            idx_sheet, pal_rgba = self._load_custom_sheet_and_palette(spec)
            tileset_2d = _pack_formatted_sheet_to_tileset(idx_sheet, spec.frames)
            return _assemble_tileset_portrait_80x72(
                tileset_2d,
                pal_rgba,
                tsa_rows,
                spec.mouth_anchor[0],
                spec.mouth_anchor[1],
                raised,
            )

        entry = self.registry_by_pid.get(portrait_id)
        img_sym = entry.get("img") if entry is not None else None
        pal_sym = entry.get("pal") if entry is not None else None
        if not img_sym or img_sym == "0" or not pal_sym or pal_sym == "0":
            raise RuntimeError(f"Portrait ID {portrait_id} has no bust tileset in manifest or portrait_registry.json")

        tileset_png = self.repo_root / "graphics/portrait" / f"{img_sym}.png"
        agbpal_path = self.repo_root / "graphics/portrait" / f"{pal_sym}.agbpal"
        with Image.open(tileset_png) as im:
            idx_sheet = np.asarray(im)
        pal_rgba = _load_agbpal_rgba(agbpal_path)
        return _assemble_tileset_portrait_80x72(
            idx_sheet,
            pal_rgba,
            tsa_rows,
            int(entry["xMouth"]),
            int(entry["yMouth"]),
            raised,
        )

    def render_full_portrait_frames(
        self,
        portrait_id: int,
        script: tuple[tuple[str, str, int], ...] = FULL_PORTRAIT_ANIMATION_SCRIPT,
    ) -> tuple[list[Any], list[int]]:
        """Render the 96x80 animated eye+mouth frames and durations for a custom formatted portrait."""
        spec = self.custom_by_pid.get(portrait_id)
        if spec is None:
            raise RuntimeError(
                f"Portrait ID {portrait_id} does not have a custom formatted 96x80 portrait package"
            )
        idx_sheet, pal_rgba = self._load_custom_sheet_and_palette(spec)
        pil_frames: list[Any] = []
        durations: list[int] = []
        for eye_state, mouth_state, dur_ms in script:
            idx_frame = _assemble_full_portrait_indices_96x80(
                idx_sheet,
                spec.frames,
                spec.eye_anchor,
                spec.mouth_anchor,
                eye_state,
                mouth_state,
            )
            pil_frames.append(_indexed_frame_to_pil_p(idx_frame, pal_rgba))
            durations.append(int(dur_ms))
        return pil_frames, durations

    def save_animated_full_portrait_gif(self, portrait_id: int, dest: Path) -> Path:
        """Write a deterministic 96x80 looping animated GIF with eye blink and 3-frame talking mouth."""
        frames, durations = self.render_full_portrait_frames(portrait_id)
        dest.parent.mkdir(parents=True, exist_ok=True)
        frames[0].save(
            dest,
            format="GIF",
            save_all=True,
            append_images=frames[1:],
            duration=durations,
            loop=0,
            disposal=2,
            transparency=0,
            optimize=False,
        )
        return dest

    def render_all_playable(self, out_dir: Path) -> dict[str, Path]:
        """Render all 26 playable character portraits to `out_dir/<slug_lower>.png`."""
        out_dir.mkdir(parents=True, exist_ok=True)
        written: dict[str, Path] = {}
        for pc in self.g.playable:
            img = self.render_portrait_image(pc.portrait_id)
            dest = out_dir / f"{pc.slug.lower()}.png"
            img.save(dest, format="PNG", optimize=True, compress_level=9)
            written[pc.slug] = dest
        return written

    def render_original_animated_full_portraits(self, out_dir: Path) -> dict[str, Path]:
        """Render 96x80 animated full-face GIFs for the 8 new original Grado playable characters."""
        out_dir.mkdir(parents=True, exist_ok=True)
        written: dict[str, Path] = {}
        for pc in self.g.playable:
            if pc.role != "original":
                continue
            dest = out_dir / f"{pc.slug.lower()}_full.gif"
            self.save_animated_full_portrait_gif(pc.portrait_id, dest)
            written[pc.slug] = dest
        return written
