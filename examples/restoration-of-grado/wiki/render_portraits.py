"""Pixel-accurate FE8 80x72 character portrait PNG exporter for Restoration of Grado wiki pages.

Resolves every playable character's live `portraitId` through:
  1. Custom Grado formatted portrait packages in `examples/restoration-of-grado/assets/manifest.json`
     (`graphics/portraits/grado/<name>/<name>.png` + JASC `.pal` sidecar, `alias.mode != "existing-components"`).
  2. Shipped FE8 portrait tilesets in `assets/portrait_registry.json`
     (`graphics/portrait/<img|pal>`), assembled identically to `src/face.c`
     (`PutFace80x72_Core`, `PutFace80x72_Standard`, `PutFace80x72_Raised`,
     `ShouldFaceBeRaised`, `graphics/misc/gBattleForecast_{0,1}.tsa.bin`).

Output PNGs are 80x72 RGBA (palette index 0 transparent), matching classic FE8 status
portraits and `fireemblem.net/fe/fe8/fe8--data/jiaru.htm`.
"""

from __future__ import annotations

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


def _load_jasc_pal_rgba(path: Path) -> Any:
    """Decode a 16-color JASC-PAL .pal sidecar into a (16, 4) uint8 RGBA lookup table (index 0 transparent)."""
    _require_imaging_deps()
    lines = [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if len(lines) < 19 or lines[0] != "JASC-PAL":
        raise RuntimeError(f"Invalid JASC-PAL file: {path}")
    pal = np.zeros((16, 4), dtype=np.uint8)
    for i in range(16):
        r, g, b = (int(x) for x in lines[3 + i].split()[:3])
        pal[i] = (r, g, b, 0 if i == 0 else 255)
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


def _crop_formatted_sheet_80x72(
    idx_sheet: Any,
    pal_rgba: Any,
    main_rect: tuple[int, int, int, int],
    raised: bool,
) -> Any:
    """Crop the exact 80x72 PutFace80x72 bust region from a formatted 128x112 FE7/FE8 portrait sheet."""
    _require_imaging_deps()
    mx, my, mw, mh = main_rect
    if mw == 96 and mh == 80:
        x0 = mx + 8
        y0 = my + (8 if raised else 0)
    elif mw == 80 and mh == 72:
        x0 = mx
        y0 = my
    else:
        raise RuntimeError(f"Unsupported formatted portrait main frame size: {main_rect}")
    crop = idx_sheet[y0 : y0 + PORTRAIT_H, x0 : x0 + PORTRAIT_W] & 0xF
    rgba = pal_rgba[crop]
    return Image.fromarray(rgba, mode="RGBA")


class CharacterPortraitRenderer:
    """Renders 80x72 RGBA portrait PNGs for Restoration of Grado characters."""

    def __init__(self, g: data_loader.GradoGameData) -> None:
        _require_imaging_deps()
        self.g = g
        self.repo_root = g.repo_root
        self.raised_fids = _parse_raised_portrait_ids(self.repo_root)
        self.tsa_standard = _load_tsa_tilemap(self.repo_root / "graphics/misc/gBattleForecast_0.tsa.bin")
        self.tsa_raised = _load_tsa_tilemap(self.repo_root / "graphics/misc/gBattleForecast_1.tsa.bin")

        # 1. Index custom Grado formatted portrait packages (excluding existing-components aliases)
        self.custom_by_pid: dict[int, tuple[Path, Path | None, tuple[int, int, int, int]]] = {}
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
            if meta.get("alias", {}).get("mode") == "existing-components":
                continue
            pid = int(asset["ownership"]["portraitId"])
            png_path = self.repo_root / sources[0]
            pal_path = (self.repo_root / sources[2]) if len(sources) >= 3 else None
            main_rect_raw = meta.get("frames", {}).get("main", [0, 0, 96, 80])
            main_rect = (
                int(main_rect_raw[0]),
                int(main_rect_raw[1]),
                int(main_rect_raw[2]),
                int(main_rect_raw[3]),
            )
            self.custom_by_pid[pid] = (png_path, pal_path, main_rect)

        # 2. Index shipped FE8 portrait registry entries
        reg = json.loads((self.repo_root / "assets/portrait_registry.json").read_text(encoding="utf-8"))
        self.registry_by_pid: dict[int, dict[str, Any]] = {int(e["id"]): e for e in reg.get("entries", [])}

    def render_portrait_image(self, portrait_id: int) -> Any:
        """Render a single 80x72 RGBA portrait image for the given FE8/Grado portrait ID."""
        raised = portrait_id in self.raised_fids
        if portrait_id in self.custom_by_pid:
            png_path, pal_path, main_rect = self.custom_by_pid[portrait_id]
            with Image.open(png_path) as im:
                idx_sheet = np.asarray(im)
                if pal_path is not None and pal_path.is_file():
                    pal_rgba = _load_jasc_pal_rgba(pal_path)
                else:
                    raw_pal = im.getpalette() or []
                    pal_rgba = np.zeros((16, 4), dtype=np.uint8)
                    for i in range(16):
                        pal_rgba[i] = (
                            raw_pal[i * 3],
                            raw_pal[i * 3 + 1],
                            raw_pal[i * 3 + 2],
                            0 if i == 0 else 255,
                        )
            return _crop_formatted_sheet_80x72(idx_sheet, pal_rgba, main_rect, raised)

        entry = self.registry_by_pid.get(portrait_id)
        if entry is None or not entry.get("img") or not entry.get("pal"):
            raise RuntimeError(f"Portrait ID {portrait_id} not found in manifest or portrait_registry.json")

        tileset_png = self.repo_root / "graphics/portrait" / f"{entry['img']}.png"
        agbpal_path = self.repo_root / "graphics/portrait" / f"{entry['pal']}.agbpal"
        with Image.open(tileset_png) as im:
            idx_sheet = np.asarray(im)
        pal_rgba = _load_agbpal_rgba(agbpal_path)
        tsa_rows = self.tsa_raised if raised else self.tsa_standard
        return _assemble_tileset_portrait_80x72(
            idx_sheet,
            pal_rgba,
            tsa_rows,
            int(entry["xMouth"]),
            int(entry["yMouth"]),
            raised,
        )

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
