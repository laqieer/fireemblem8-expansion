#!/usr/bin/env python3
"""Rule-driven GBA Fire Emblem map quality linter and terrain-preserving auto-fixer.

Supports user-configurable JSON rule files (`--rules`), `error`/`warning` rule
severities, concrete replacement suggestions, and three execution modes:
- `check`   : inspect `.mar` / `.tmx` maps and report rule violations
- `dry-run` : preview deterministic auto-fixes and residual diagnostics without writing
- `autofix` : apply deterministic auto-fixes and write repaired `.mar` / `.tmx` maps
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
import re
import struct
import sys
from typing import Any

from PIL import Image

from scripts.assets import tmx as tmx_adapter


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RULES_PATH = Path(__file__).resolve().with_name("fe8_map_rules.json")
GRADO_RULES_PATH = ROOT / "examples/restoration-of-grado/assets/map_rules.json"

TILE_CONFIG_ID_TO_NUM = {
    3: 1,
    16: 2,
    26: 3,
    48: 4,
    62: 5,
    68: 6,
    97: 8,
    123: 10,
}

STAMP_LANDMARK_TERRAINS = frozenset({
    "TERRAIN_HOUSE",
    "TERRAIN_CHEST_FULL",
    "TERRAIN_CHEST_EMPTY",
    "TERRAIN_FORT",
    "TERRAIN_THRONE",
    "TERRAIN_PILLAR",
    "TERRAIN_GATE_CASTLE",
    "TERRAIN_TILE_2C",
    "TERRAIN_TILE_2E",
    "TERRAIN_VILLAGE_REGULAR",
    "TERRAIN_VENDOR",
    "TERRAIN_ARMORY",
    "TERRAIN_ARENA_REGULAR",
    "TERRAIN_STAIRS",
    "TERRAIN_BRACE",
})

DEFAULT_TC6_NATURAL_TERRAINS = (
    "TERRAIN_PLAINS",
    "TERRAIN_SAND",
    "TERRAIN_DESERT",
    "TERRAIN_FOREST",
    "TERRAIN_LAKE",
)
DEFAULT_TC6_RUINS_SOUTH_MTS = (781, 782, 783)


@dataclass(frozen=True)
class LintFinding:
    map_path: str
    x: int
    y: int
    metatile: int
    terrain: str
    rule_id: str
    severity: str
    message: str
    suggested_replacements: list[int] = field(default_factory=list)


@dataclass(frozen=True)
class FixEdit:
    x: int
    y: int
    old_metatile: int
    new_metatile: int
    old_terrain: str
    new_terrain: str
    rule_id: str
    terrain_preserved: bool


@dataclass
class MapLintReport:
    map_path: str
    format: str
    width: int
    height: int
    tileset: int
    mode: str
    initial_findings: list[LintFinding]
    applied_fixes: list[FixEdit]
    final_findings: list[LintFinding]
    output_path: str | None = None

    @property
    def initial_error_count(self) -> int:
        return sum(1 for f in self.initial_findings if f.severity == "error")

    @property
    def initial_warning_count(self) -> int:
        return sum(1 for f in self.initial_findings if f.severity == "warning")

    @property
    def final_error_count(self) -> int:
        return sum(1 for f in self.final_findings if f.severity == "error")

    @property
    def final_warning_count(self) -> int:
        return sum(1 for f in self.final_findings if f.severity == "warning")


class RulesetError(ValueError):
    """Invalid map-lint ruleset configuration."""


def load_object_type_4bpp_from_png(png_path: Path) -> bytes:
    with Image.open(png_path) as im:
        if im.mode not in ("L", "P"):
            raise ValueError(f"{png_path} expected grayscale L or indexed P PNG, got {im.mode}")
        w, h = im.size
        if w <= 0 or h <= 0 or (w % 8) != 0 or (h % 8) != 0:
            raise ValueError(f"{png_path}: PNG dimensions {w}x{h} must be positive multiples of 8")
        mode = im.mode
        px = im.tobytes()
    out = bytearray()
    for ty in range(0, h, 8):
        for tx in range(0, w, 8):
            for row in range(8):
                base = (ty + row) * w + tx
                for col in range(0, 8, 2):
                    if mode == "P":
                        lo = px[base + col] & 0x0F
                        hi = px[base + col + 1] & 0x0F
                    else:
                        lo = 15 - (px[base + col] >> 4)
                        hi = 15 - (px[base + col + 1] >> 4)
                    out.append(lo | (hi << 4))
    return bytes(out)


def _parse_tile_config_asm(tc_path: Path) -> tuple[list[str], list[tuple[int, int, int, int]], list[tuple[int, int, int, int]]]:
    txt = tc_path.read_text(encoding="utf-8")
    full_quads = [
        tuple(int(tok.strip(), 0) for tok in m.group(1).split(",") if tok.strip())
        for m in re.finditer(r"\bmetatile\s+([^\n]+)", txt)
    ]
    if len(full_quads) != 1024 or any(len(q) != 4 for q in full_quads):
        raise ValueError(f"{tc_path}: expected 1024 4-subtile metatile entries")
    masked_quads = [tuple(q & 0x0FFF for q in quad) for quad in full_quads]
    terrains = [
        tok.strip()
        for m in re.finditer(r"\.byte\s+([^\n]+)", txt)
        for tok in m.group(1).split(",")
        if tok.strip()
    ]
    if len(terrains) != 1024:
        raise ValueError(f"{tc_path}: expected 1024 terrain entries, got {len(terrains)}")
    return terrains, masked_quads, full_quads


def _check_mt_id(val: object, ctx_label: str) -> int:
    if isinstance(val, bool) or not isinstance(val, int) or not (0 <= val < 1024):
        raise RulesetError(f"{ctx_label}: metatile id must be an integer in 0..1023, got {val!r}")
    return val


def _check_mt_key(key: object, ctx_label: str) -> int:
    if not isinstance(key, str):
        raise RulesetError(f"{ctx_label}: key must be an integer string, got {key!r}")
    try:
        parsed = int(key)
    except ValueError as exc:
        raise RulesetError(f"{ctx_label}: key '{key}' must be an integer in 0..1023") from exc
    return _check_mt_id(parsed, ctx_label)


def _require_dict_strict(val: object, ctx_label: str) -> dict[str, Any]:
    if not isinstance(val, dict):
        raise RulesetError(f"{ctx_label} must be an object")
    return val


def _opt_dict(parent: dict[str, Any], key: str, ctx_label: str) -> dict[str, Any]:
    if key not in parent:
        return {}
    val = parent[key]
    if not isinstance(val, dict):
        raise RulesetError(f"{ctx_label} must be an object")
    return val


def _require_mt_list_strict(val: object, ctx_label: str) -> list[int]:
    if not isinstance(val, list):
        raise RulesetError(f"{ctx_label} must be a list")
    return [_check_mt_id(v, ctx_label) for v in val]


def _opt_mt_list(parent: dict[str, Any], key: str, ctx_label: str) -> list[int]:
    if key not in parent:
        return []
    return _require_mt_list_strict(parent[key], ctx_label)


def _require_str_list_strict(val: object, ctx_label: str) -> list[str]:
    if not isinstance(val, list) or any(not isinstance(v, str) or not v.strip() for v in val):
        raise RulesetError(f"{ctx_label} must be a list of non-empty strings")
    return val


def _opt_str_list(parent: dict[str, Any], key: str, ctx_label: str) -> list[str]:
    if key not in parent:
        return []
    return _require_str_list_strict(parent[key], ctx_label)


def _safe_tr(tcs: list[str], mt: int) -> str:
    return tcs[mt] if 0 <= mt < 1024 else "OUT_OF_RANGE"


def _half_edge_has_cut(
    pair_a: tuple[float, float],
    pair_b: tuple[float, float],
    hi_thresh: float = 0.5,
    lo_thresh: float = 0.125,
) -> bool:
    return any(
        (a >= hi_thresh and b <= lo_thresh) or (b >= hi_thresh and a <= lo_thresh)
        for a, b in zip(pair_a, pair_b)
    )


def _tc6_halves_phase_match(
    pair_a: tuple[float, float],
    pair_b: tuple[float, float],
) -> bool:
    return all(
        (a >= 0.50 and b >= 0.50) or (a <= 0.125 and b <= 0.125)
        for a, b in zip(pair_a, pair_b)
    )


def _unpack_4bpp_subtiles(raw_4bpp: bytes) -> list[list[list[int]]]:
    tiles: list[list[list[int]]] = []
    for base in range(0, len(raw_4bpp), 32):
        chunk = raw_4bpp[base : base + 32].ljust(32, b"\x00")
        sub: list[list[int]] = []
        for r in range(8):
            row: list[int] = []
            for c_byte in chunk[r * 4 : (r + 1) * 4]:
                row.append(c_byte & 0x0F)
                row.append((c_byte >> 4) & 0x0F)
            sub.append(row)
        tiles.append(sub)
    return tiles


def validate_and_load_rules(rules_path: Path) -> dict[str, Any]:
    try:
        raw = json.loads(rules_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RulesetError(f"failed to load ruleset {rules_path}: {exc}") from exc
    if not isinstance(raw, dict) or raw.get("version") != 1:
        raise RulesetError(f"{rules_path}: ruleset 'version' must be 1")
    if "description" in raw and not isinstance(raw["description"], str):
        raise RulesetError(f"{rules_path}: 'description' must be a string")
    if "custom_terrains" in raw:
        custom_terrains = raw["custom_terrains"]
        if not isinstance(custom_terrains, dict):
            raise RulesetError(f"{rules_path}: 'custom_terrains' must be an object")
        for tr_sym, tr_meta in custom_terrains.items():
            if not isinstance(tr_sym, str) or not re.fullmatch(r"TERRAIN_CUSTOM_(?:[0-9]|1[0-4])", tr_sym):
                raise RulesetError(
                    f"{rules_path}: custom_terrains key '{tr_sym}' must match TERRAIN_CUSTOM_0..14"
                )
            if not isinstance(tr_meta, dict):
                raise RulesetError(f"{rules_path}: custom_terrains['{tr_sym}'] must be an object")
            if "name" in tr_meta and (not isinstance(tr_meta["name"], str) or not tr_meta["name"].strip()):
                raise RulesetError(f"{rules_path}: custom_terrains['{tr_sym}'].name must be a non-empty string")
            for bfield in ("landmark", "impassable_foot", "casts_shadow"):
                if bfield in tr_meta and not isinstance(tr_meta[bfield], bool):
                    raise RulesetError(f"{rules_path}: custom_terrains['{tr_sym}'].{bfield} must be a boolean")
    if "tilesets" in raw:
        tilesets = raw["tilesets"]
        if not isinstance(tilesets, dict):
            raise RulesetError(f"{rules_path}: 'tilesets' must be an object")
        for tc_k, tc_info in tilesets.items():
            try:
                tc_int = int(tc_k)
            except (TypeError, ValueError) as exc:
                raise RulesetError(f"{rules_path}: tilesets key '{tc_k}' must be an integer string") from exc
            if tc_int <= 0 or not isinstance(tc_info, dict):
                raise RulesetError(f"{rules_path}: tilesets['{tc_k}'] must be an object with positive id")
            if "name" in tc_info and not isinstance(tc_info["name"], str):
                raise RulesetError(f"{rules_path}: tilesets['{tc_k}'].name must be a string")
            if not isinstance(tc_info.get("tile_config_asm"), str) or not tc_info["tile_config_asm"].strip():
                raise RulesetError(f"{rules_path}: tilesets['{tc_k}'].tile_config_asm must be a non-empty string")
            if not isinstance(tc_info.get("object_type_png"), str) or not tc_info["object_type_png"].strip():
                raise RulesetError(f"{rules_path}: tilesets['{tc_k}'].object_type_png must be a non-empty string")
            if "palette_pal" in tc_info:
                if not isinstance(tc_info["palette_pal"], str) or not tc_info["palette_pal"].strip():
                    raise RulesetError(f"{rules_path}: tilesets['{tc_k}'].palette_pal must be a non-empty string")
            if "anim_png" in tc_info and tc_info["anim_png"] is not None:
                if not isinstance(tc_info["anim_png"], str) or not tc_info["anim_png"].strip():
                    raise RulesetError(f"{rules_path}: tilesets['{tc_k}'].anim_png must be null or a non-empty string")
            for tr_k, def_mt in _opt_dict(tc_info, "default_by_terrain", f"{rules_path}: tilesets['{tc_k}'].default_by_terrain").items():
                _check_mt_id(def_mt, f"{rules_path}: tilesets['{tc_k}'].default_by_terrain['{tr_k}']")
            for grp_k, grp_mts in _opt_dict(tc_info, "open_ground_groups", f"{rules_path}: tilesets['{tc_k}'].open_ground_groups").items():
                _require_mt_list_strict(grp_mts, f"{rules_path}: tilesets['{tc_k}'].open_ground_groups['{grp_k}']")
            for sgrp_k, stids in _opt_dict(tc_info, "solid_ground_subtiles", f"{rules_path}: tilesets['{tc_k}'].solid_ground_subtiles").items():
                _require_mt_list_strict(stids, f"{rules_path}: tilesets['{tc_k}'].solid_ground_subtiles['{sgrp_k}']")
    rules = raw.get("rules")
    if not isinstance(rules, list) or not rules:
        raise RulesetError(f"{rules_path}: 'rules' must be a non-empty list")
    seen_ids: set[str] = set()
    valid_kinds = {
        "allowed_metatiles",
        "forbid_terrain",
        "directional_shadows",
        "tc2_grass_halo",
        "closed_stamps",
        "subtile_edges",
        "tc6_green_sand_cut",
    }
    for idx, rule in enumerate(rules):
        if not isinstance(rule, dict):
            raise RulesetError(f"{rules_path}: rules[{idx}] must be an object")
        rid = rule.get("id")
        if not isinstance(rid, str) or not rid.strip():
            raise RulesetError(f"{rules_path}: rules[{idx}].id must be a non-empty string")
        if rid in seen_ids:
            raise RulesetError(f"{rules_path}: duplicate rule id '{rid}'")
        seen_ids.add(rid)
        kind = rule.get("kind")
        if not isinstance(kind, str) or kind not in valid_kinds:
            raise RulesetError(f"{rules_path}: rule '{rid}' has unsupported kind {kind!r}")
        sev = rule.get("severity")
        if not isinstance(sev, str) or sev not in ("error", "warning"):
            raise RulesetError(f"{rules_path}: rule '{rid}' severity must be 'error' or 'warning', got {sev!r}")
        if "enabled" in rule and not isinstance(rule["enabled"], bool):
            raise RulesetError(f"{rules_path}: rule '{rid}' enabled must be boolean")
        if "autofix" in rule and not isinstance(rule["autofix"], bool):
            raise RulesetError(f"{rules_path}: rule '{rid}' autofix must be boolean")
        if "description" in rule and not isinstance(rule["description"], str):
            raise RulesetError(f"{rules_path}: rule '{rid}' description must be a string")
        if "tilesets" in rule:
            rtcs = rule["tilesets"]
            if not isinstance(rtcs, list) or any(isinstance(v, bool) or not isinstance(v, int) for v in rtcs):
                raise RulesetError(f"{rules_path}: rule '{rid}' tilesets must be a list of integers")
        pfx = f"{rules_path}: rule '{rid}'"
        if kind == "allowed_metatiles":
            for tc_s, vals in _opt_dict(rule, "disallowed_by_tileset", f"{pfx}.disallowed_by_tileset").items():
                _require_mt_list_strict(vals, f"{pfx}.disallowed_by_tileset['{tc_s}']")
            for tc_s, tr_map in _opt_dict(rule, "allowed_terrain_whitelist_by_tileset", f"{pfx}.allowed_terrain_whitelist_by_tileset").items():
                for tr_k, vals in _require_dict_strict(tr_map, f"{pfx}.whitelist['{tc_s}']").items():
                    _require_mt_list_strict(vals, f"{pfx}.whitelist['{tc_s}']['{tr_k}']")
            for tc_s, ov_map in _opt_dict(rule, "replacement_overrides", f"{pfx}.replacement_overrides").items():
                for ok_k, ov_v in _require_dict_strict(ov_map, f"{pfx}.replacement_overrides['{tc_s}']").items():
                    _check_mt_key(ok_k, f"{pfx}.replacement_overrides['{tc_s}']")
                    _check_mt_id(ov_v, f"{pfx}.replacement_overrides['{tc_s}']['{ok_k}']")
        elif kind == "forbid_terrain":
            _opt_str_list(rule, "forbidden_terrains", f"{pfx}.forbidden_terrains")
            if "replace_with_terrain" in rule and (not isinstance(rule["replace_with_terrain"], str) or not rule["replace_with_terrain"].strip()):
                raise RulesetError(f"{pfx}.replace_with_terrain must be a non-empty string")
        elif kind == "directional_shadows":
            for tc_s, scfg in _opt_dict(rule, "by_tileset", f"{pfx}.by_tileset").items():
                scfg_d = _require_dict_strict(scfg, f"{pfx}.by_tileset['{tc_s}']")
                for mt_field in ("west_shadow_mts", "north_shadow_mts", "north_casters_mts", "south_shadow_mts"):
                    _opt_mt_list(scfg_d, mt_field, f"{pfx}.by_tileset['{tc_s}'].{mt_field}")
                for tr_field in ("west_casters_terrains", "north_casters_terrains", "south_casters_terrains"):
                    _opt_str_list(scfg_d, tr_field, f"{pfx}.by_tileset['{tc_s}'].{tr_field}")
                for tr_k, fb_v in _opt_dict(scfg_d, "clean_fallback_by_terrain", f"{pfx}.by_tileset['{tc_s}'].clean_fallback_by_terrain").items():
                    _check_mt_id(fb_v, f"{pfx}.fallback['{tr_k}']")
        elif kind == "tc2_grass_halo":
            _opt_mt_list(rule, "grass_lawn_mts", f"{pfx}.grass_lawn_mts")
            for d_k, fm_v in _opt_dict(rule, "fringe_by_dirs", f"{pfx}.fringe_by_dirs").items():
                _check_mt_id(fm_v, f"{pfx}.fringe_by_dirs['{d_k}']")
            for alt_k, alt_v in _opt_dict(rule, "alternate_fringe_dirs", f"{pfx}.alternate_fringe_dirs").items():
                _check_mt_key(alt_k, f"{pfx}.alternate_fringe_dirs")
                _require_str_list_strict(alt_v, f"{pfx}.alternate_fringe_dirs['{alt_k}']")
        elif kind == "closed_stamps":
            _opt_mt_list(rule, "stamp_member_mts", f"{pfx}.stamp_member_mts")
            if "orphan_replacement_mt" in rule:
                _check_mt_id(rule["orphan_replacement_mt"], f"{pfx}.orphan_replacement_mt")
            if "valid_stamps" in rule:
                stamps = rule["valid_stamps"]
                if not isinstance(stamps, list):
                    raise RulesetError(f"{pfx}.valid_stamps must be a list")
                for s_idx, st in enumerate(stamps):
                    if not isinstance(st, list) or not st or not isinstance(st[0], list) or not st[0]:
                        raise RulesetError(f"{pfx}.valid_stamps[{s_idx}] must be a non-empty 2D list")
                    row_w = len(st[0])
                    for r_idx, row in enumerate(st):
                        if not isinstance(row, list) or len(row) != row_w:
                            raise RulesetError(f"{pfx}.valid_stamps[{s_idx}] must be rectangular (row {r_idx} width != {row_w})")
                        for cell_v in row:
                            _check_mt_id(cell_v, f"{pfx}.valid_stamps[{s_idx}]")
        elif kind == "tc6_green_sand_cut":
            for thr_field in ("green_share_cut_threshold", "sand_share_max_threshold"):
                if thr_field in rule:
                    thr = rule[thr_field]
                    if isinstance(thr, bool) or not isinstance(thr, (int, float)) or not (0.0 <= float(thr) <= 1.0):
                        raise RulesetError(f"{pfx}.{thr_field} must be a number in 0.0..1.0")
            _opt_str_list(rule, "natural_terrains", f"{pfx}.natural_terrains")
            _opt_mt_list(rule, "candidate_plains_mts", f"{pfx}.candidate_plains_mts")
            _opt_mt_list(rule, "ruins_south_sand_override_mts", f"{pfx}.ruins_south_sand_override_mts")
            for single_mt_field in ("palm_forest_mt", "floating_strip_mt", "companion_oasis_sand_default_mt"):
                if single_mt_field in rule:
                    _check_mt_id(rule[single_mt_field], f"{pfx}.{single_mt_field}")
            for comp_field in ("companion_oasis_sand_by_lake_mt", "companion_sand_below_269_for_mt"):
                for ck, cv in _opt_dict(rule, comp_field, f"{pfx}.{comp_field}").items():
                    _check_mt_key(ck, f"{pfx}.{comp_field}")
                    _check_mt_id(cv, f"{pfx}.{comp_field}['{ck}']")
            for fb_k, fb_list in _opt_dict(rule, "fallbacks", f"{pfx}.fallbacks").items():
                _require_mt_list_strict(fb_list, f"{pfx}.fallbacks['{fb_k}']")
        elif kind == "subtile_edges":
            for pair_field in ("allowed_h_pairs_by_tileset", "allowed_v_pairs_by_tileset"):
                for tc_s, pairs in _opt_dict(rule, pair_field, f"{pfx}.{pair_field}").items():
                    if not isinstance(pairs, list):
                        raise RulesetError(f"{pfx}.{pair_field}['{tc_s}'] must be a list of [m1, m2] pairs")
                    for p in pairs:
                        if not isinstance(p, list) or len(p) != 2:
                            raise RulesetError(f"{pfx}.{pair_field}['{tc_s}'] entries must be [m1, m2] pairs")
                        _check_mt_id(p[0], f"{pfx}.{pair_field}")
                        _check_mt_id(p[1], f"{pfx}.{pair_field}")
    return raw


class Fe8CorpusContext:
    """Lazily builds and caches tileset metadata, 4bpp subtile graphs, and pixel edge shares."""

    def __init__(self, repo_root: Path, rules_doc: dict[str, Any]) -> None:
        self.repo_root = repo_root
        self.rules_doc = rules_doc
        self.terrains: dict[int, list[str]] = {}
        self.masked_quads: dict[int, list[tuple[int, int, int, int]]] = {}
        self.full_quads: dict[int, list[tuple[int, int, int, int]]] = {}
        self.ot_bytes: dict[int, bytes] = {}
        self.default_by_terrain: dict[int, dict[str, int]] = {}
        custom_terrains_cfg = rules_doc.get("custom_terrains", {})
        self.declared_custom_terrains: frozenset[str] = frozenset(custom_terrains_cfg.keys())
        self.custom_landmark_terrains: frozenset[str] = frozenset(
            k for k, v in custom_terrains_cfg.items() if isinstance(v, dict) and v.get("landmark", False)
        )

        effective_tilesets = (
            rules_doc["tilesets"]
            if "tilesets" in rules_doc
            else json.loads(DEFAULT_RULES_PATH.read_text(encoding="utf-8"))["tilesets"]
        )
        self._effective_tilesets = effective_tilesets

        for tc_str, info in effective_tilesets.items():
            tc_num = int(tc_str)
            tr, mq, fq = _parse_tile_config_asm(repo_root / info["tile_config_asm"])
            self.terrains[tc_num] = tr
            self.masked_quads[tc_num] = mq
            self.full_quads[tc_num] = fq
            self.ot_bytes[tc_num] = load_object_type_4bpp_from_png(repo_root / info["object_type_png"])
            self.default_by_terrain[tc_num] = {
                k: int(v) for k, v in info.get("default_by_terrain", {}).items()
            }

        self.canon_by_4bpp: dict[tuple[bytes, int], str] = {}
        for tc_str, info in effective_tilesets.items():
            tc_num = int(tc_str)
            ot_b = self.ot_bytes[tc_num]
            mq = self.masked_quads[tc_num]
            for tag, mts in info.get("open_ground_groups", {}).items():
                for mt_idx in mts:
                    for q in mq[int(mt_idx)]:
                        tid, fl = q & 0x3FF, q & 0xC00
                        self.canon_by_4bpp[(ot_b[tid * 32 : (tid + 1) * 32].ljust(32, b"\x00"), fl)] = tag
            for tag, tids in info.get("solid_ground_subtiles", {}).items():
                for tid in tids:
                    sl = ot_b[int(tid) * 32 : (int(tid) + 1) * 32].ljust(32, b"\x00")
                    for fl in (0x000, 0x400, 0x800, 0xC00):
                        self.canon_by_4bpp[(sl, fl)] = tag

        self.base_metatile_h: set[tuple[object, object]] = set()
        self.base_metatile_v: set[tuple[object, object]] = set()
        self.corpus_sources: list[
            tuple[
                Path,
                set[tuple[object, object]],
                set[tuple[object, object]],
                set[tuple[tuple[int, int], tuple[int, int]]],
                set[tuple[tuple[int, int], tuple[int, int]]],
            ]
        ] = []
        self.univ_h: set[tuple[object, object]] = set()
        self.univ_v: set[tuple[object, object]] = set()
        self.van_qh_1: set[tuple[tuple[int, int], tuple[int, int]]] = set()
        self.van_qv_1: set[tuple[tuple[int, int], tuple[int, int]]] = set()
        self._active_excluded_source: Path | None = None
        self._build_vanilla_corpus()
        self._activate_corpus_excluding(None)
        self._tc6_green_cache: dict[int, tuple[float, float, float, float]] | None = None
        self._tc6_half_green_cache: dict[
            int,
            tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]],
        ] | None = None
        self._allowed_pairs_cache: dict[tuple[str, int, str], set[tuple[int, int]]] = {}

    def q_key(self, ot_b: bytes, q: int) -> str | tuple[bytes, int]:
        tid, fl = q & 0x3FF, q & 0xC00
        sl = ot_b[tid * 32 : (tid + 1) * 32].ljust(32, b"\x00")
        return self.canon_by_4bpp.get((sl, fl), (sl, fl))

    def _activate_corpus_excluding(self, exclude_path: Path | None) -> None:
        resolved_ex = exclude_path.resolve() if exclude_path is not None else None
        if resolved_ex == self._active_excluded_source and self.univ_h:
            return
        self._active_excluded_source = resolved_ex
        self.univ_h = set(self.base_metatile_h)
        self.univ_v = set(self.base_metatile_v)
        self.van_qh_1 = set()
        self.van_qv_1 = set()
        for src_p, sh, sv, sqh1, sqv1 in self.corpus_sources:
            if resolved_ex is not None and src_p == resolved_ex:
                continue
            self.univ_h.update(sh)
            self.univ_v.update(sv)
            self.van_qh_1.update(sqh1)
            self.van_qv_1.update(sqv1)

    def _ingest_4bpp_grid_into(
        self,
        vg: list[list[int]],
        ot_b: bytes,
        qs: list[tuple[int, int, int, int]],
        dst_h: set[tuple[object, object]],
        dst_v: set[tuple[object, object]],
    ) -> None:
        gh, gw = len(vg), len(vg[0])
        for gy in range(gh):
            for gx in range(gw):
                cell_mt = vg[gy][gx]
                if not (0 <= cell_mt < 1024):
                    continue
                tl, tr, bl, br = [self.q_key(ot_b, q) for q in qs[cell_mt]]
                dst_h.add((tl, tr))
                dst_h.add((bl, br))
                dst_v.add((tl, bl))
                dst_v.add((tr, br))
                if gx + 1 < gw and 0 <= vg[gy][gx + 1] < 1024:
                    tl2, _, bl2, _ = [self.q_key(ot_b, q) for q in qs[vg[gy][gx + 1]]]
                    dst_h.add((tr, tl2))
                    dst_h.add((br, bl2))
                if gy + 1 < gh and 0 <= vg[gy + 1][gx] < 1024:
                    tl2, tr2, _, _ = [self.q_key(ot_b, q) for q in qs[vg[gy + 1][gx]]]
                    dst_v.add((bl, tl2))
                    dst_v.add((br, tr2))

    def _build_vanilla_corpus(self) -> None:
        c8b = (self.repo_root / "src/data/data_8B363C.c").read_text(encoding="utf-8")
        arr_m = re.search(r"gChapterDataAssetTable\[\]\s*=\s*\{(.*?)\n\};", c8b, re.DOTALL)
        if arr_m is None:
            return
        asset_syms = [
            re.sub(r"/\*.*?\*/", "", tok).strip()
            for tok in arr_m.group(1).split(",")
            if re.sub(r"/\*.*?\*/", "", tok).strip()
        ]
        ch_settings = json.loads((self.repo_root / "src/data/chapter_settings.json").read_text(encoding="utf-8"))["chapters"]
        mc_asm = (self.repo_root / "src/data/map/data_map_change.s").read_text(encoding="utf-8")
        mc_arrays: dict[str, list[int]] = {}
        cur_lbl: str | None = None
        for ln in mc_asm.splitlines():
            lm = re.match(r"^([A-Za-z0-9_]+):", ln)
            if lm:
                cur_lbl = lm.group(1)
                mc_arrays.setdefault(cur_lbl, [])
            elif cur_lbl and (".2byte" in ln or ".short" in ln):
                sep = ".2byte" if ".2byte" in ln else ".short"
                mc_arrays[cur_lbl].extend(
                    int(tok.strip(), 0)
                    for tok in ln.split(sep, 1)[1].split("@")[0].split(",")
                    if tok.strip()
                )

        fq1 = self.full_quads.get(1)
        if fq1 is None:
            tc1_asm = self.repo_root / "graphics/map/TileConfiguration1.S"
            if tc1_asm.exists():
                _, _, fq1 = _parse_tile_config_asm(tc1_asm)
        self._ref_fq1: list[tuple[int, int, int, int]] | None = fq1
        seen_vanilla: set[tuple[str, str]] = set()
        for ch in ch_settings:
            mp = ch["map"]
            ot_sym = asset_syms[mp["obj1Id"]]
            tc_sym = asset_syms[mp["tileConfigId"]]
            main_sym = asset_syms[mp["mainLayerId"]]
            chg_id = mp.get("changeLayerId", 0)
            chg_sym = asset_syms[chg_id] if 0 < chg_id < len(asset_syms) else ""
            if (main_sym, chg_sym) in seen_vanilla:
                continue
            seen_vanilla.add((main_sym, chg_sym))
            ot_cands = sorted((self.repo_root / "graphics/map").rglob(f"{ot_sym}.png"))
            tc_cands = sorted((self.repo_root / "graphics/map").rglob(f"{tc_sym}.S"))
            if not ot_cands or not tc_cands:
                continue
            ot_b = load_object_type_4bpp_from_png(ot_cands[0])
            trs, qs, _ = _parse_tile_config_asm(tc_cands[0])
            for mt_idx, (tl, tr, bl, br) in enumerate(qs):
                if trs[mt_idx] != "TERRAIN_NONE":
                    ktl, ktr, kbl, kbr = [self.q_key(ot_b, q) for q in (tl, tr, bl, br)]
                    self.base_metatile_h.add((ktl, ktr))
                    self.base_metatile_h.add((kbl, kbr))
                    self.base_metatile_v.add((ktl, kbl))
                    self.base_metatile_v.add((ktr, kbr))
            mar_p = self.repo_root / f"graphics/map/layout/{main_sym}.mar"
            json_p = self.repo_root / f"graphics/map/layout/{main_sym}.json"
            tmx_p = self.repo_root / f"assets/tmx/{main_sym}.tmx"
            if mar_p.exists() and json_p.exists():
                src_resolved = mar_p.resolve()
                try:
                    meta = json.loads(json_p.read_text(encoding="utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    continue
                if not isinstance(meta, dict):
                    continue
                mw, mh = meta.get("width"), meta.get("height")
                if isinstance(mw, bool) or not isinstance(mw, int) or isinstance(mh, bool) or not isinstance(mh, int):
                    continue
                vw, vh = mw, mh
                vraw = mar_p.read_bytes()
                if vw <= 0 or vh <= 0 or len(vraw) != 2 * vw * vh:
                    continue
                vbase = [[struct.unpack_from("<H", vraw, 2 * (y * vw + x))[0] >> 5 for x in range(vw)] for y in range(vh)]
            elif tmx_p.exists():
                src_resolved = tmx_p.resolve()
                try:
                    vw, vh, vraw_ids = tmx_adapter.parse_tmx(tmx_p)
                except tmx_adapter.TmxError:
                    continue
                vbase = [[vraw_ids[y * vw + x] >> 2 for x in range(vw)] for y in range(vh)]
            else:
                continue
            sh: set[tuple[object, object]] = set()
            sv: set[tuple[object, object]] = set()
            sqh1: set[tuple[tuple[int, int], tuple[int, int]]] = set()
            sqv1: set[tuple[tuple[int, int], tuple[int, int]]] = set()
            self._ingest_4bpp_grid_into(vbase, ot_b, qs, sh, sv)
            if mp["tileConfigId"] == 3 and fq1 is not None:
                for y in range(vh):
                    for x in range(vw):
                        c_mt = vbase[y][x]
                        if not (0 <= c_mt < 1024):
                            continue
                        tl1, tr1, bl1, br1 = fq1[c_mt]
                        if x + 1 < vw and 0 <= vbase[y][x + 1] < 1024:
                            tl2, _, bl2, _ = fq1[vbase[y][x + 1]]
                            sqh1.add(((tr1, br1), (tl2, bl2)))
                        if y + 1 < vh and 0 <= vbase[y + 1][x] < 1024:
                            tl2, tr2, _, _ = fq1[vbase[y + 1][x]]
                            sqv1.add(((bl1, br1), (tl2, tr2)))
            if chg_sym:
                chg_json = self.repo_root / f"src/data/map/change/{chg_sym}.json"
                if chg_json.exists():
                    for mc in json.loads(chg_json.read_text(encoding="utf-8")).get("changes", []):
                        vals = mc_arrays.get(mc["tiles"], []) if isinstance(mc["tiles"], str) else mc["tiles"]
                        if not vals:
                            continue
                        vg2 = [r[:] for r in vbase]
                        ox, oy, xs, ys = mc["x"], mc["y"], mc["w"], mc["h"]
                        for idx, val in enumerate(vals):
                            if val != 0 and 0 <= ox + idx % xs < vw and 0 <= oy + idx // xs < vh:
                                vg2[oy + idx // xs][ox + idx % xs] = val >> 2
                        self._ingest_4bpp_grid_into(vg2, ot_b, qs, sh, sv)
                        if mp["tileConfigId"] == 3 and fq1 is not None:
                            for y in range(vh):
                                for x in range(vw):
                                    c_mt = vg2[y][x]
                                    if not (0 <= c_mt < 1024):
                                        continue
                                    tl1, tr1, bl1, br1 = fq1[c_mt]
                                    if x + 1 < vw and 0 <= vg2[y][x + 1] < 1024:
                                        tl2, _, bl2, _ = fq1[vg2[y][x + 1]]
                                        sqh1.add(((tr1, br1), (tl2, bl2)))
                                    if y + 1 < vh and 0 <= vg2[y + 1][x] < 1024:
                                        tl2, tr2, _, _ = fq1[vg2[y + 1][x]]
                                        sqv1.add(((bl1, br1), (tl2, tr2)))
            self.corpus_sources.append((src_resolved, sh, sv, sqh1, sqv1))

    def tc6_edges_green_share(self, mt_id: int) -> tuple[float, float, float, float]:
        if self._tc6_green_cache is None:
            self._tc6_green_cache = {}
            tc6_cfg = self._effective_tilesets.get("6", {})
            pal_rel = tc6_cfg.get("palette_pal") or "graphics/map/MapPalette8.pal"
            anim_rel = (
                tc6_cfg["anim_png"]
                if "anim_png" in tc6_cfg
                else "graphics/map/TileAnimations1_frame_0.png"
            )
            pal_lines = [
                ln.strip()
                for ln in (self.repo_root / pal_rel).read_text(encoding="utf-8").splitlines()
                if ln.strip()
            ]
            if len(pal_lines) < 3:
                raise ValueError(f"{pal_rel}: expected JASC-PAL header with colour count")
            pal_count = int(pal_lines[2])
            pal_rgb = [tuple(int(v) for v in ln.split()) for ln in pal_lines[3 : 3 + min(pal_count, 160)]]
            if any(len(rgb) != 3 for rgb in pal_rgb):
                raise ValueError(f"{pal_rel}: each JASC-PAL entry must contain 3 RGB integers")
            while len(pal_rgb) < 160:
                pal_rgb.append((0, 0, 0))
            ot6_raw = (
                self.ot_bytes[6]
                if 6 in self.ot_bytes
                else load_object_type_4bpp_from_png(
                    self.repo_root / (tc6_cfg.get("object_type_png") or "graphics/map/ObjectType6.png")
                )
            )
            tiles = _unpack_4bpp_subtiles(ot6_raw)
            while len(tiles) < 1024:
                tiles.append([[0] * 8 for _ in range(8)])
            if anim_rel is not None:
                anim_subs = _unpack_4bpp_subtiles(load_object_type_4bpp_from_png(self.repo_root / anim_rel))
                for idx_a, sub_a in enumerate(anim_subs):
                    if 0x100 + idx_a < 1024:
                        tiles[0x100 + idx_a] = sub_a
            fq6 = self.full_quads.get(6)
            if fq6 is None:
                _, _, fq6 = _parse_tile_config_asm(
                    self.repo_root / (tc6_cfg.get("tile_config_asm") or "graphics/map/TileConfiguration6.S")
                )
            for mid in range(1024):
                pix = [[(0, 0, 0)] * 16 for _ in range(16)]
                for ci, entry in enumerate(fq6[mid]):
                    tid = entry & 0x3FF
                    hf = (entry >> 10) & 1
                    vf = (entry >> 11) & 1
                    pidx = (entry >> 12) & 0xF
                    if pidx >= 10:
                        pidx = 0
                    ox = 8 if (ci & 1) else 0
                    oy = 8 if (ci & 2) else 0
                    sub = tiles[tid]
                    for r in range(8):
                        sr = 7 - r if vf else r
                        for c in range(8):
                            sc = 7 - c if hf else c
                            pix[oy + r][ox + c] = pal_rgb[pidx * 16 + sub[sr][sc]]
                n_l = sum(1 for c in range(0, 8) if pix[0][c][1] - pix[0][c][0] > 15) / 8.0
                n_r = sum(1 for c in range(8, 16) if pix[0][c][1] - pix[0][c][0] > 15) / 8.0
                s_l = sum(1 for c in range(0, 8) if pix[15][c][1] - pix[15][c][0] > 15) / 8.0
                s_r = sum(1 for c in range(8, 16) if pix[15][c][1] - pix[15][c][0] > 15) / 8.0
                w_t = sum(1 for r in range(0, 8) if pix[r][0][1] - pix[r][0][0] > 15) / 8.0
                w_b = sum(1 for r in range(8, 16) if pix[r][0][1] - pix[r][0][0] > 15) / 8.0
                e_t = sum(1 for r in range(0, 8) if pix[r][15][1] - pix[r][15][0] > 15) / 8.0
                e_b = sum(1 for r in range(8, 16) if pix[r][15][1] - pix[r][15][0] > 15) / 8.0
                if self._tc6_half_green_cache is None:
                    self._tc6_half_green_cache = {}
                self._tc6_half_green_cache[mid] = ((n_l, n_r), (s_l, s_r), (w_t, w_b), (e_t, e_b))
                self._tc6_green_cache[mid] = (
                    0.5 * (n_l + n_r),
                    0.5 * (s_l + s_r),
                    0.5 * (w_t + w_b),
                    0.5 * (e_t + e_b),
                )
        return self._tc6_green_cache[mt_id]

    def tc6_half_edges_green_share(
        self,
        mt_id: int,
        ruins_south_sand_mts: set[int] | None = None,
    ) -> tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]]:
        if self._tc6_half_green_cache is None:
            _ = self.tc6_edges_green_share(0)
        assert self._tc6_half_green_cache is not None
        nh, sh, wh, eh = self._tc6_half_green_cache[mt_id]
        if ruins_south_sand_mts and mt_id in ruins_south_sand_mts:
            sh = (0.0, 0.0)
        return nh, sh, wh, eh

    def _allowed_edge_pairs_for_rule(
        self,
        rule: dict[str, Any],
        tc_num: int,
        field_name: str,
    ) -> set[tuple[int, int]]:
        cache_key = (str(rule.get("id", id(rule))), tc_num, field_name)
        cached = self._allowed_pairs_cache.get(cache_key)
        if cached is not None:
            return cached
        pairs = {
            (int(p[0]), int(p[1]))
            for p in rule.get(field_name, {}).get(str(tc_num), [])
        }
        self._allowed_pairs_cache[cache_key] = pairs
        return pairs

    def edge_ok_h(
        self,
        tc_num: int,
        m1: int,
        m2: int,
        east_next_mt: int = -1,
        rule: dict[str, Any] | None = None,
    ) -> bool:
        if rule is not None and (m1, m2) in self._allowed_edge_pairs_for_rule(rule, tc_num, "allowed_h_pairs_by_tileset"):
            return True
        tcs = self.terrains[tc_num]
        qs = self.masked_quads[tc_num]
        ot_b = self.ot_bytes[tc_num]
        _, tr1, _, br1 = [self.q_key(ot_b, q) for q in qs[m1]]
        tl2, _, bl2, _ = [self.q_key(ot_b, q) for q in qs[m2]]
        if (tr1, tl2) in self.univ_h and (br1, bl2) in self.univ_h:
            return True
        if tc_num == 2 and m1 == 578 and m2 in {521, 553, 585, 519, 458, 490, 426}:
            return True
        if tc_num == 2 and m1 == 489 and m2 == 484 and east_next_mt == 977:
            return True
        if tc_num == 6:
            if m1 == 192 and tcs[m2] in {"TERRAIN_PLAINS", "TERRAIN_SAND", "TERRAIN_DESERT"}:
                return True
            if m1 == 264 and tcs[m2] in {"TERRAIN_SAND", "TERRAIN_DESERT"}:
                return True
            if m1 == 273 and tcs[m2] == "TERRAIN_SAND":
                return True
            if (
                tcs[m1] == "TERRAIN_PLAINS"
                and tcs[m2] == "TERRAIN_PLAINS"
                and _tc6_halves_phase_match(
                    self.tc6_half_edges_green_share(m1)[3],
                    self.tc6_half_edges_green_share(m2)[2],
                )
            ):
                return True
        return False

    def edge_ok_v(
        self,
        tc_num: int,
        m1: int,
        m2: int,
        rule: dict[str, Any] | None = None,
    ) -> bool:
        if rule is not None and (m1, m2) in self._allowed_edge_pairs_for_rule(rule, tc_num, "allowed_v_pairs_by_tileset"):
            return True
        tcs = self.terrains[tc_num]
        qs = self.masked_quads[tc_num]
        ot_b = self.ot_bytes[tc_num]
        _, _, bl1, br1 = [self.q_key(ot_b, q) for q in qs[m1]]
        tl2, tr2, _, _ = [self.q_key(ot_b, q) for q in qs[m2]]
        if (bl1, tl2) in self.univ_v and (br1, tr2) in self.univ_v:
            return True
        if tc_num == 2 and m1 == 578 and m2 in {457, 555, 553, 554, 488, 458, 426, 427}:
            return True
        if tc_num == 2 and m1 in (422, 484) and m2 in (521, 522):
            return True
        if tc_num == 6:
            if 192 in (m1, m2) and {tcs[m1], tcs[m2]} <= {"TERRAIN_FOREST", "TERRAIN_PLAINS", "TERRAIN_SAND", "TERRAIN_DESERT"}:
                return True
            if m1 == 236 and m2 == 198:
                return True
            if (
                tcs[m1] == "TERRAIN_PLAINS"
                and tcs[m2] == "TERRAIN_PLAINS"
                and _tc6_halves_phase_match(
                    self.tc6_half_edges_green_share(m1)[1],
                    self.tc6_half_edges_green_share(m2)[0],
                )
            ):
                return True
        return False

    def meadow_16bit_ok_h(
        self,
        tc_num: int,
        m1: int,
        m2: int,
        rule: dict[str, Any] | None = None,
    ) -> bool:
        if tc_num not in (1, 4):
            return True
        tcs = self.terrains[tc_num]
        if not (0 <= m1 < 192 and 0 <= m2 < 192 and tcs[m1] == "TERRAIN_PLAINS" and tcs[m2] == "TERRAIN_PLAINS"):
            return True
        if rule is not None and (m1, m2) in self._allowed_edge_pairs_for_rule(rule, tc_num, "allowed_h_pairs_by_tileset"):
            return True
        fq1 = self.full_quads.get(tc_num) or self._ref_fq1
        if fq1 is None:
            return True
        _, ftr1, _, fbr1 = fq1[m1]
        ftl2, _, fbl2, _ = fq1[m2]
        return ((ftr1, fbr1), (ftl2, fbl2)) in self.van_qh_1

    def meadow_16bit_ok_v(
        self,
        tc_num: int,
        m1: int,
        m2: int,
        rule: dict[str, Any] | None = None,
    ) -> bool:
        if tc_num not in (1, 4):
            return True
        tcs = self.terrains[tc_num]
        if not (0 <= m1 < 192 and 0 <= m2 < 192 and tcs[m1] == "TERRAIN_PLAINS" and tcs[m2] == "TERRAIN_PLAINS"):
            return True
        if rule is not None and (m1, m2) in self._allowed_edge_pairs_for_rule(rule, tc_num, "allowed_v_pairs_by_tileset"):
            return True
        fq1 = self.full_quads.get(tc_num) or self._ref_fq1
        if fq1 is None:
            return True
        _, _, fbl1, fbr1 = fq1[m1]
        ftl2, ftr2, _, _ = fq1[m2]
        return ((fbl1, fbr1), (ftl2, ftr2)) in self.van_qv_1

    def is_mt_permitted(self, tc_num: int, mt: int) -> bool:
        if tc_num not in self.terrains or not (0 <= mt < 1024):
            return False
        tr = self.terrains[tc_num][mt]
        if tr == "TERRAIN_NONE":
            return False
        if tr.startswith("TERRAIN_CUSTOM_") and tr not in self.declared_custom_terrains:
            return False
        for rule in self.rules_doc.get("rules", []):
            if not rule.get("enabled", True) or rule.get("kind") != "allowed_metatiles":
                continue
            rtcs = rule.get("tilesets")
            if rtcs is not None and tc_num not in rtcs:
                continue
            if mt in {int(v) for v in rule.get("disallowed_by_tileset", {}).get(str(tc_num), [])}:
                return False
            rule_wl = rule.get("allowed_terrain_whitelist_by_tileset", {}).get(str(tc_num), {}).get(tr)
            if rule_wl is not None and mt not in {int(v) for v in rule_wl}:
                return False
        return True

    def filter_permitted_mts(self, tc_num: int, candidates: list[int]) -> list[int]:
        return [c for c in candidates if self.is_mt_permitted(tc_num, c)]

    @staticmethod
    def _completes_tc6_lake_stamp(grid: list[list[int]], x: int, y: int, cand: int) -> bool:
        h, w = len(grid), len(grid[0])
        stamp = ((660, 597), (692, 629))
        for sy in range(max(0, y - 1), min(y + 1, h - 1)):
            for sx in range(max(0, x - 1), min(x + 1, w - 1)):
                if all(
                    (cand if (sx + dx == x and sy + dy == y) else grid[sy + dy][sx + dx]) == stamp[dy][dx]
                    for dy in (0, 1)
                    for dx in (0, 1)
                ):
                    return True
        return False

    def _subtile_exempt_cells(
        self,
        tc_num: int,
        grid: list[list[int]],
        ignore_xy: tuple[int, int] | None = None,
    ) -> set[tuple[int, int]]:
        tcs = self.terrains[tc_num]
        h, w = len(grid), len(grid[0])
        cells: set[tuple[int, int]] = set()
        if tc_num == 6:
            for ly in range(h - 1):
                for lx in range(w - 1):
                    if ignore_xy is not None and ignore_xy in {
                        (lx, ly), (lx + 1, ly), (lx, ly + 1), (lx + 1, ly + 1)
                    }:
                        continue
                    if ((grid[ly][lx], grid[ly][lx + 1]), (grid[ly + 1][lx], grid[ly + 1][lx + 1])) == ((660, 597), (692, 629)):
                        for dy in (0, 1):
                            for dx in (0, 1):
                                cells.add((lx + dx, ly + dy))
        for cy in range(h):
            for cx in range(w):
                if ignore_xy == (cx, cy):
                    continue
                mt = grid[cy][cx]
                if not (0 <= mt < 1024):
                    cells.add((cx, cy))
                    continue
                tr = tcs[mt]
                if tr in STAMP_LANDMARK_TERRAINS or tr in self.custom_landmark_terrains:
                    cells.add((cx, cy))
                if tr == "TERRAIN_THRONE" and tc_num in (2, 3):
                    for dy in range(-2, 1):
                        for dx in range(-1, 2):
                            cells.add((cx + dx, cy + dy))
        return cells

    def _active_rules(self, tc_num: int, kind: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for rule in self.rules_doc.get("rules", []):
            if not rule.get("enabled", True) or rule.get("kind") != kind:
                continue
            rtcs = rule.get("tilesets")
            if rtcs is not None and tc_num not in rtcs:
                continue
            out.append(rule)
        return out

    def suggest_candidates(
        self,
        tc_num: int,
        grid: list[list[int]],
        x: int,
        y: int,
        want_terrain: str,
        disallowed: set[int] | None = None,
        allowed_whitelist: set[int] | None = None,
        limit: int = 5,
    ) -> list[int]:
        if tc_num not in self.terrains:
            return []
        tcs = self.terrains[tc_num]
        h, w = len(grid), len(grid[0])
        cur_mt = grid[y][x]
        forbid = set(disallowed or set())
        forbid.add(cur_mt)
        subtile_rules = self._active_rules(tc_num, "subtile_edges")
        tc6_rules = self._active_rules(tc_num, "tc6_green_sand_cut") if tc_num == 6 else []
        shadow_rules = self._active_rules(tc_num, "directional_shadows")
        halo_rules = self._active_rules(tc_num, "tc2_grass_halo") if tc_num == 2 else []
        stamp_rules = self._active_rules(tc_num, "closed_stamps")
        forbid_tr_rules = self._active_rules(tc_num, "forbid_terrain")
        for ftr_rule in forbid_tr_rules:
            if want_terrain in set(ftr_rule.get("forbidden_terrains", [])):
                return []

        unbacked_shadow_forbid: set[int] = set()
        for s_rule in shadow_rules:
            scfg = s_rule.get("by_tileset", {}).get(str(tc_num))
            if not scfg:
                continue
            if not (x > 0 and _safe_tr(tcs, grid[y][x - 1]) in set(scfg.get("west_casters_terrains", []))):
                unbacked_shadow_forbid.update(int(v) for v in scfg.get("west_shadow_mts", []))
            n_trs = set(scfg.get("north_casters_terrains", []))
            n_extra = {int(v) for v in scfg.get("north_casters_mts", [])}
            if not (y > 0 and (_safe_tr(tcs, grid[y - 1][x]) in n_trs or grid[y - 1][x] in n_extra)):
                unbacked_shadow_forbid.update(int(v) for v in scfg.get("north_shadow_mts", []))
            if not (y + 1 < h and _safe_tr(tcs, grid[y + 1][x]) in set(scfg.get("south_casters_terrains", []))):
                unbacked_shadow_forbid.update(int(v) for v in scfg.get("south_shadow_mts", []))
        forbid.update(unbacked_shadow_forbid)

        base_lm = self._subtile_exempt_cells(tc_num, grid, ignore_xy=(x, y)) if subtile_rules else set()
        matches: list[int] = []
        for cand in range(1024):
            if tcs[cand] != want_terrain or cand in forbid or not self.is_mt_permitted(tc_num, cand):
                continue
            if allowed_whitelist is not None and cand not in allowed_whitelist:
                continue
            ok = True
            if halo_rules and want_terrain == "TERRAIN_ROAD":
                n_mt = grid[y - 1][x] if y > 0 else -1
                s_mt = grid[y + 1][x] if y + 1 < h else -1
                w_mt = grid[y][x - 1] if x > 0 else -1
                e_mt = grid[y][x + 1] if x + 1 < w else -1
                for h_rule in halo_rules:
                    grass_lawn = {int(v) for v in h_rule.get("grass_lawn_mts", [])}
                    fringe_by_dirs = {
                        frozenset(d for d in k.split(",") if d): int(v)
                        for k, v in h_rule.get("fringe_by_dirs", {}).items()
                    }
                    dirs_by_mt = {mt_v: dset for dset, mt_v in fringe_by_dirs.items() if dset}
                    for alt_mt, alt_dirs in h_rule.get("alternate_fringe_dirs", {}).items():
                        dirs_by_mt[int(alt_mt)] = frozenset(alt_dirs)
                    want_dirs: set[str] = set()
                    if 0 <= n_mt < 1024 and _tc2_emits_grass(n_mt, "S", grass_lawn):
                        want_dirs.add("N")
                    if 0 <= s_mt < 1024 and _tc2_emits_grass(s_mt, "N", grass_lawn):
                        want_dirs.add("S")
                    if 0 <= w_mt < 1024 and _tc2_emits_grass(w_mt, "E", grass_lawn):
                        want_dirs.add("W")
                    if 0 <= e_mt < 1024 and _tc2_emits_grass(e_mt, "W", grass_lawn):
                        want_dirs.add("E")
                    if cand == 484 and e_mt == 977:
                        want_dirs.discard("S")
                    if set(dirs_by_mt.get(cand, frozenset())) != want_dirs:
                        ok = False
                        break
            if ok and stamp_rules:
                for st_rule in stamp_rules:
                    member_mts = {int(v) for v in st_rule.get("stamp_member_mts", [])}
                    if cand not in member_mts:
                        continue
                    stamps = [[[int(c) for c in r] for r in st] for st in st_rule.get("valid_stamps", [])]
                    completes_stamp = False
                    for st in stamps:
                        sh, sw = len(st), len(st[0])
                        for sy in range(max(0, y - sh + 1), min(y + 1, h - sh + 1)):
                            for sx in range(max(0, x - sw + 1), min(x + 1, w - sw + 1)):
                                if all(
                                    (cand if (sx + dx == x and sy + dy == y) else grid[sy + dy][sx + dx]) == st[dy][dx]
                                    for dy in range(sh)
                                    for dx in range(sw)
                                ):
                                    completes_stamp = True
                                    break
                            if completes_stamp:
                                break
                        if completes_stamp:
                            break
                    if not completes_stamp:
                        ok = False
                        break
            if not ok:
                continue
            cand_exempt = (
                want_terrain in STAMP_LANDMARK_TERRAINS
                or (x, y) in base_lm
                or (tc_num == 6 and self._completes_tc6_lake_stamp(grid, x, y, cand))
            )
            for sub_rule in subtile_rules:
                if y > 0 and not cand_exempt and (x, y - 1) not in base_lm:
                    nb_n = grid[y - 1][x]
                    if 0 <= nb_n < 1024 and not self.edge_ok_v(tc_num, nb_n, cand, sub_rule):
                        ok = False
                        break
                if y + 1 < h and not cand_exempt and (x, y + 1) not in base_lm:
                    nb_s = grid[y + 1][x]
                    if 0 <= nb_s < 1024 and not self.edge_ok_v(tc_num, cand, nb_s, sub_rule):
                        ok = False
                        break
                if x > 0:
                    nb_w = grid[y][x - 1]
                    if 0 <= nb_w < 1024 and (
                        (not cand_exempt and (x - 1, y) not in base_lm)
                        or (tc_num == 3 and nb_w == 985 and cand == 985)
                    ):
                        east_n = grid[y][x + 1] if x + 1 < w and 0 <= grid[y][x + 1] < 1024 else -1
                        if not self.edge_ok_h(tc_num, nb_w, cand, east_n, sub_rule):
                            ok = False
                            break
                if x + 1 < w:
                    nb_e = grid[y][x + 1]
                    if 0 <= nb_e < 1024 and (
                        (not cand_exempt and (x + 1, y) not in base_lm)
                        or (tc_num == 3 and cand == 985 and nb_e == 985)
                    ):
                        east2 = grid[y][x + 2] if x + 2 < w and 0 <= grid[y][x + 2] < 1024 else -1
                        if not self.edge_ok_h(tc_num, cand, nb_e, east2, sub_rule):
                            ok = False
                            break
                if tc_num in (1, 4) and want_terrain == "TERRAIN_PLAINS" and cand < 192:
                    if x > 0 and not self.meadow_16bit_ok_h(tc_num, grid[y][x - 1], cand, sub_rule):
                        ok = False
                        break
                    if x + 1 < w and not self.meadow_16bit_ok_h(tc_num, cand, grid[y][x + 1], sub_rule):
                        ok = False
                        break
                    if y > 0 and not self.meadow_16bit_ok_v(tc_num, grid[y - 1][x], cand, sub_rule):
                        ok = False
                        break
                    if y + 1 < h and not self.meadow_16bit_ok_v(tc_num, cand, grid[y + 1][x], sub_rule):
                        ok = False
                        break
            if ok and tc6_rules:
                for c_rule in tc6_rules:
                    c_nat = set(c_rule.get("natural_terrains", DEFAULT_TC6_NATURAL_TERRAINS))
                    if want_terrain not in c_nat:
                        continue
                    c_hi = float(c_rule.get("green_share_cut_threshold", 0.5))
                    c_lo = float(c_rule.get("sand_share_max_threshold", 0.125))
                    c_ruins = {int(v) for v in c_rule.get("ruins_south_sand_override_mts", DEFAULT_TC6_RUINS_SOUTH_MTS)}
                    cn, cs, cw, ce = self.tc6_half_edges_green_share(cand, c_ruins)
                    if y > 0 and 0 <= grid[y - 1][x] < 1024 and (tcs[grid[y - 1][x]] in c_nat or grid[y - 1][x] in c_ruins):
                        ns = self.tc6_half_edges_green_share(grid[y - 1][x], c_ruins)[1]
                        if _half_edge_has_cut(ns, cn, c_hi, c_lo):
                            ok = False
                            break
                    if y + 1 < h and 0 <= grid[y + 1][x] < 1024 and tcs[grid[y + 1][x]] in c_nat:
                        nn = self.tc6_half_edges_green_share(grid[y + 1][x], c_ruins)[0]
                        if _half_edge_has_cut(cs, nn, c_hi, c_lo):
                            ok = False
                            break
                    if x > 0 and 0 <= grid[y][x - 1] < 1024 and tcs[grid[y][x - 1]] in c_nat:
                        ne = self.tc6_half_edges_green_share(grid[y][x - 1], c_ruins)[3]
                        if _half_edge_has_cut(ne, cw, c_hi, c_lo):
                            ok = False
                            break
                    if x + 1 < w and 0 <= grid[y][x + 1] < 1024 and tcs[grid[y][x + 1]] in c_nat:
                        nw = self.tc6_half_edges_green_share(grid[y][x + 1], c_ruins)[2]
                        if _half_edge_has_cut(ce, nw, c_hi, c_lo):
                            ok = False
                            break
            if ok:
                matches.append(cand)
        def_mt = self.default_by_terrain.get(tc_num, {}).get(want_terrain)
        if def_mt is not None and def_mt in matches:
            matches.remove(def_mt)
            matches.insert(0, def_mt)
        return matches[:limit]


def _tc2_emits_grass(mt: int, side: str, grass_lawn_mts: set[int]) -> bool:
    if mt in grass_lawn_mts:
        return True
    if mt == 908:
        return side == "S"
    if mt in (672, 704, 675, 707, 808, 840):
        return side in ("W", "N" if mt in (672, 675, 808) else "S")
    if mt in (609, 612, 806):
        return side == "N"
    if mt in (674, 706, 677, 709, 807, 839):
        return side in ("E", "N" if mt in (674, 677, 807) else "S")
    if mt in (678, 710):
        return side in ("W", "S" if mt == 710 else "")
    if mt in (680, 712):
        return side in ("E", "S" if mt == 712 else "")
    return False


def evaluate_and_optionally_fix(
    ctx: Fe8CorpusContext,
    map_label: str,
    tc_num: int,
    grid: list[list[int]],
    apply_fixes: bool,
) -> tuple[list[LintFinding], list[FixEdit], list[list[int]]]:
    if tc_num not in ctx.terrains:
        raise ValueError(f"unsupported FE8 TileConfiguration '{tc_num}' (expected one of {sorted(ctx.terrains)})")
    if not grid or not grid[0]:
        raise ValueError("map grid must have positive width and height")
    work = [row[:] for row in grid]
    tcs = ctx.terrains[tc_num]
    h, w = len(work), len(work[0])
    findings: list[LintFinding] = []
    edits: list[FixEdit] = []

    def _apply_companion_edit(
        cx: int,
        cy: int,
        chosen: int,
        rule: dict[str, Any],
    ) -> None:
        if not (apply_fixes and rule.get("autofix", False)) or not ctx.is_mt_permitted(tc_num, chosen):
            return
        cur_mt = work[cy][cx]
        if cur_mt == chosen:
            return
        cur_tr = _safe_tr(tcs, cur_mt)
        new_tr = tcs[chosen]
        work[cy][cx] = chosen
        edits.append(
            FixEdit(
                x=cx,
                y=cy,
                old_metatile=cur_mt,
                new_metatile=chosen,
                old_terrain=cur_tr,
                new_terrain=new_tr,
                rule_id=rule["id"],
                terrain_preserved=(new_tr == cur_tr),
            )
        )

    def _record_or_fix(
        x: int,
        y: int,
        rule: dict[str, Any],
        message: str,
        suggestions: list[int],
        allow_terrain_change: bool = False,
    ) -> bool:
        cur_mt = work[y][x]
        cur_tr = _safe_tr(tcs, cur_mt)
        clean_sugs = [s for s in suggestions if 0 <= s < 1024 and s != cur_mt]
        findings.append(
            LintFinding(
                map_path=map_label,
                x=x,
                y=y,
                metatile=cur_mt,
                terrain=cur_tr,
                rule_id=rule["id"],
                severity=rule["severity"],
                message=message,
                suggested_replacements=list(clean_sugs),
            )
        )
        if apply_fixes and rule.get("autofix", False) and clean_sugs:
            for chosen in clean_sugs:
                new_tr = tcs[chosen]
                if allow_terrain_change or new_tr == cur_tr or cur_tr in ("TERRAIN_NONE", "OUT_OF_RANGE"):
                    work[y][x] = chosen
                    edits.append(
                        FixEdit(
                            x=x,
                            y=y,
                            old_metatile=cur_mt,
                            new_metatile=chosen,
                            old_terrain=cur_tr,
                            new_terrain=new_tr,
                            rule_id=rule["id"],
                            terrain_preserved=(new_tr == cur_tr),
                        )
                    )
                    return True
        return False

    # Unconditionally enforce custom-terrain registration regardless of optional rule toggles.
    custom_decl_rule = {
        "id": "declared-custom-terrains",
        "severity": "error",
        "autofix": False,
    }
    for y in range(h):
        for x in range(w):
            mt = work[y][x]
            if 0 <= mt < 1024:
                tr = tcs[mt]
                if tr.startswith("TERRAIN_CUSTOM_") and tr not in ctx.declared_custom_terrains:
                    _record_or_fix(
                        x,
                        y,
                        custom_decl_rule,
                        f"undeclared custom terrain {tr} on metatile {mt} (register in ruleset custom_terrains)",
                        [],
                        False,
                    )

    for rule in ctx.rules_doc["rules"]:
        if not rule.get("enabled", True):
            continue
        rule_tcs = rule.get("tilesets")
        if rule_tcs is not None and tc_num not in rule_tcs:
            continue
        kind = rule["kind"]

        if kind == "allowed_metatiles":
            disallowed = {int(v) for v in rule.get("disallowed_by_tileset", {}).get(str(tc_num), [])}
            whitelists = {
                tr_k: {int(v) for v in vals}
                for tr_k, vals in rule.get("allowed_terrain_whitelist_by_tileset", {}).get(str(tc_num), {}).items()
            }
            overrides = {
                int(k): int(v)
                for k, v in rule.get("replacement_overrides", {}).get(str(tc_num), {}).items()
            }
            for y in range(h):
                for x in range(w):
                    mt = work[y][x]
                    if mt < 0 or mt >= 1024 or tcs[mt] == "TERRAIN_NONE":
                        fallback_tr = next(iter(ctx.default_by_terrain.get(tc_num, {})), "TERRAIN_PLAINS")
                        sugs = ctx.suggest_candidates(
                            tc_num, work, x, y, fallback_tr, disallowed, whitelists.get(fallback_tr)
                        )
                        _record_or_fix(x, y, rule, f"invalid or TERRAIN_NONE metatile {mt}", sugs, True)
                        continue
                    tr = tcs[mt]
                    if tr.startswith("TERRAIN_CUSTOM_") and tr not in ctx.declared_custom_terrains:
                        continue
                    wl = whitelists.get(tr)
                    if mt in disallowed or (wl is not None and mt not in wl):
                        sugs_all = ctx.suggest_candidates(tc_num, work, x, y, tr, disallowed, wl, limit=1024)
                        ov_mt = overrides.get(mt)
                        if ov_mt is not None and ov_mt != mt and ctx.is_mt_permitted(tc_num, ov_mt):
                            if ov_mt in sugs_all:
                                sugs_all.remove(ov_mt)
                                sugs = [ov_mt, *sugs_all[:4]]
                            elif not sugs_all:
                                sugs = [ov_mt]
                            else:
                                sugs = sugs_all[:5]
                        else:
                            sugs = sugs_all[:5]
                        _record_or_fix(
                            x,
                            y,
                            rule,
                            f"disallowed metatile {mt} ({tr}) for TC{tc_num}",
                            sugs,
                        )

        elif kind == "forbid_terrain":
            forbid_trs = set(rule.get("forbidden_terrains", []))
            rep_tr = rule.get("replace_with_terrain", "TERRAIN_WALL_REGULAR")
            for y in range(h):
                for x in range(w):
                    mt = work[y][x]
                    if 0 <= mt < 1024 and tcs[mt] in forbid_trs:
                        sugs = ctx.suggest_candidates(tc_num, work, x, y, rep_tr)
                        _record_or_fix(
                            x,
                            y,
                            rule,
                            f"forbidden terrain {tcs[mt]} at metatile {mt} (requires MapChange/HP)",
                            sugs,
                            allow_terrain_change=True,
                        )

        elif kind == "directional_shadows":
            cfg = rule.get("by_tileset", {}).get(str(tc_num))
            if not cfg:
                continue
            w_mts = {int(v) for v in cfg.get("west_shadow_mts", [])}
            w_trs = set(cfg.get("west_casters_terrains", []))
            n_mts = {int(v) for v in cfg.get("north_shadow_mts", [])}
            n_trs = set(cfg.get("north_casters_terrains", []))
            n_extra = {int(v) for v in cfg.get("north_casters_mts", [])}
            s_mts = {int(v) for v in cfg.get("south_shadow_mts", [])}
            s_trs = set(cfg.get("south_casters_terrains", []))
            fallbacks = {k: int(v) for k, v in cfg.get("clean_fallback_by_terrain", {}).items()}
            all_shadow_mts = w_mts | n_mts | s_mts
            for y in range(h):
                for x in range(w):
                    mt = work[y][x]
                    if not (0 <= mt < 1024):
                        continue
                    tr = tcs[mt]
                    bad_dirs: list[str] = []
                    if mt in w_mts and not (x > 0 and _safe_tr(tcs, work[y][x - 1]) in w_trs):
                        bad_dirs.append("west")
                    if mt in n_mts and not (
                        y > 0 and (_safe_tr(tcs, work[y - 1][x]) in n_trs or work[y - 1][x] in n_extra)
                    ):
                        bad_dirs.append("north")
                    if mt in s_mts and not (y + 1 < h and _safe_tr(tcs, work[y + 1][x]) in s_trs):
                        bad_dirs.append("south")
                    if bad_dirs:
                        sugs_all = ctx.suggest_candidates(
                            tc_num, work, x, y, tr, disallowed=all_shadow_mts, limit=1024
                        )
                        fb = fallbacks.get(tr)
                        if fb is not None and fb in sugs_all:
                            sugs_all.remove(fb)
                            sugs = [fb, *sugs_all[:4]]
                        elif not sugs_all and fb is not None and ctx.is_mt_permitted(tc_num, fb):
                            sugs = [fb]
                        else:
                            sugs = sugs_all[:5]
                        _record_or_fix(
                            x,
                            y,
                            rule,
                            f"unbacked {'/'.join(bad_dirs)}-shadow metatile {mt} ({tr})",
                            sugs,
                        )

        elif kind == "tc2_grass_halo":
            if tc_num != 2:
                continue
            grass_lawn = {int(v) for v in rule.get("grass_lawn_mts", [])}
            fringe_by_dirs = {
                frozenset(d for d in k.split(",") if d): int(v)
                for k, v in rule.get("fringe_by_dirs", {}).items()
            }
            dirs_by_mt: dict[int, frozenset[str]] = {
                mt_v: dset for dset, mt_v in fringe_by_dirs.items() if dset
            }
            for alt_mt, alt_dirs in rule.get("alternate_fringe_dirs", {}).items():
                dirs_by_mt[int(alt_mt)] = frozenset(alt_dirs)
            for y in range(h):
                for x in range(w):
                    mt = work[y][x]
                    if not (0 <= mt < 1024) or tcs[mt] != "TERRAIN_ROAD":
                        continue
                    n_mt = work[y - 1][x] if y > 0 else -1
                    s_mt = work[y + 1][x] if y + 1 < h else -1
                    w_mt = work[y][x - 1] if x > 0 else -1
                    e_mt = work[y][x + 1] if x + 1 < w else -1
                    want_dirs: set[str] = set()
                    if 0 <= n_mt < 1024 and _tc2_emits_grass(n_mt, "S", grass_lawn):
                        want_dirs.add("N")
                    if 0 <= s_mt < 1024 and _tc2_emits_grass(s_mt, "N", grass_lawn):
                        want_dirs.add("S")
                    if 0 <= w_mt < 1024 and _tc2_emits_grass(w_mt, "E", grass_lawn):
                        want_dirs.add("W")
                    if 0 <= e_mt < 1024 and _tc2_emits_grass(e_mt, "W", grass_lawn):
                        want_dirs.add("E")
                    if mt == 484 and e_mt == 977:
                        want_dirs.discard("S")
                    got_dirs = set(dirs_by_mt.get(mt, frozenset()))
                    if want_dirs != got_dirs:
                        want_key = frozenset(want_dirs)
                        sugs = ctx.filter_permitted_mts(
                            tc_num, [fringe_by_dirs[want_key]] if want_key in fringe_by_dirs else []
                        )
                        _record_or_fix(
                            x,
                            y,
                            rule,
                            f"road {mt} grass-fringe dirs {sorted(got_dirs)} != required {sorted(want_dirs)}",
                            sugs,
                        )

        elif kind == "closed_stamps":
            member_mts = {int(v) for v in rule.get("stamp_member_mts", [])}
            stamps = [[[int(c) for c in r] for r in st] for st in rule.get("valid_stamps", [])]
            orphan_rep = int(rule.get("orphan_replacement_mt", 99))
            covered: set[tuple[int, int]] = set()
            for st in stamps:
                sh, sw = len(st), len(st[0])
                for y in range(h - sh + 1):
                    for x in range(w - sw + 1):
                        if all(work[y + dy][x + dx] == st[dy][dx] for dy in range(sh) for dx in range(sw)):
                            covered.update({(x + dx, y + dy) for dy in range(sh) for dx in range(sw)})
            for y in range(h):
                for x in range(w):
                    mt = work[y][x]
                    if 0 <= mt < 1024 and mt in member_mts and (x, y) not in covered:
                        sugs = ctx.suggest_candidates(
                            tc_num, work, x, y, tcs[mt], disallowed=member_mts
                        ) or ctx.filter_permitted_mts(tc_num, [orphan_rep])
                        _record_or_fix(
                            x,
                            y,
                            rule,
                            f"unclosed multi-tile clearing/stamp fragment metatile {mt}",
                            sugs,
                        )

        elif kind == "subtile_edges":
            lm_cells = ctx._subtile_exempt_cells(tc_num, work)

            for y in range(h):
                for x in range(w):
                    m1 = work[y][x]
                    if not (0 <= m1 < 1024):
                        continue
                    if x + 1 < w and 0 <= work[y][x + 1] < 1024 and (
                        ((x, y) not in lm_cells and (x + 1, y) not in lm_cells)
                        or (tc_num == 3 and m1 == 985 and work[y][x + 1] == 985)
                    ):
                        m2 = work[y][x + 1]
                        east_next = work[y][x + 2] if x + 2 < w and 0 <= work[y][x + 2] < 1024 else -1
                        if not ctx.edge_ok_h(tc_num, m1, m2, east_next, rule):
                            sugs_l = ctx.suggest_candidates(tc_num, work, x, y, tcs[m1])
                            sugs_r = ctx.suggest_candidates(tc_num, work, x + 1, y, tcs[m2])
                            if sugs_l:
                                _record_or_fix(
                                    x,
                                    y,
                                    rule,
                                    f"horizontal subtile seam ({x},{y})->({x+1},{y}): {m1} ({tcs[m1]}) -> {m2} ({tcs[m2]})",
                                    sugs_l,
                                )
                            else:
                                _record_or_fix(
                                    x + 1,
                                    y,
                                    rule,
                                    f"horizontal subtile seam ({x},{y})->({x+1},{y}): {m1} ({tcs[m1]}) -> {m2} ({tcs[m2]})",
                                    sugs_r,
                                )
                    m1 = work[y][x]
                    if not (0 <= m1 < 1024):
                        continue
                    if y + 1 < h and 0 <= work[y + 1][x] < 1024 and (x, y) not in lm_cells and (x, y + 1) not in lm_cells:
                        m2 = work[y + 1][x]
                        if not ctx.edge_ok_v(tc_num, m1, m2, rule):
                            sugs_t = ctx.suggest_candidates(tc_num, work, x, y, tcs[m1])
                            sugs_b = ctx.suggest_candidates(tc_num, work, x, y + 1, tcs[m2])
                            if sugs_b:
                                _record_or_fix(
                                    x,
                                    y + 1,
                                    rule,
                                    f"vertical subtile seam ({x},{y})->({x},{y+1}): {m1} ({tcs[m1]}) -> {m2} ({tcs[m2]})",
                                    sugs_b,
                                )
                            else:
                                _record_or_fix(
                                    x,
                                    y,
                                    rule,
                                    f"vertical subtile seam ({x},{y})->({x},{y+1}): {m1} ({tcs[m1]}) -> {m2} ({tcs[m2]})",
                                    sugs_t,
                                )

            if tc_num in (1, 4):
                for y in range(h):
                    for x in range(w):
                        m1 = work[y][x]
                        if not (0 <= m1 < 192) or tcs[m1] != "TERRAIN_PLAINS":
                            continue
                        if x + 1 < w and 0 <= work[y][x + 1] < 192 and tcs[work[y][x + 1]] == "TERRAIN_PLAINS":
                            m2 = work[y][x + 1]
                            if not ctx.meadow_16bit_ok_h(tc_num, m1, m2, rule):
                                sugs = ctx.suggest_candidates(tc_num, work, x, y, "TERRAIN_PLAINS")
                                _record_or_fix(
                                    x,
                                    y,
                                    rule,
                                    f"meadow 16-bit subtile/palette seam ({x},{y})->({x+1},{y}): {m1}->{m2}",
                                    sugs,
                                )
                        m1 = work[y][x]
                        if not (0 <= m1 < 192):
                            continue
                        if y + 1 < h and 0 <= work[y + 1][x] < 192 and tcs[work[y + 1][x]] == "TERRAIN_PLAINS":
                            m2 = work[y + 1][x]
                            if not ctx.meadow_16bit_ok_v(tc_num, m1, m2, rule):
                                sugs = ctx.suggest_candidates(tc_num, work, x, y, "TERRAIN_PLAINS")
                                _record_or_fix(
                                    x,
                                    y,
                                    rule,
                                    f"meadow 16-bit subtile/palette seam ({x},{y})->({x},{y+1}): {m1}->{m2}",
                                    sugs,
                                )

        elif kind == "tc6_green_sand_cut":
            if tc_num != 6:
                continue
            thresh = float(rule.get("green_share_cut_threshold", 0.5))
            lo_thresh = float(rule.get("sand_share_max_threshold", 0.125))
            nat = set(rule.get("natural_terrains", DEFAULT_TC6_NATURAL_TERRAINS))
            ruins_south_mts = {int(v) for v in rule.get("ruins_south_sand_override_mts", DEFAULT_TC6_RUINS_SOUTH_MTS)}
            palm_mt = int(rule.get("palm_forest_mt", 192))
            strip_mt = int(rule.get("floating_strip_mt", 305))
            comp_oasis_by_lake = {
                int(k): int(v)
                for k, v in rule.get("companion_oasis_sand_by_lake_mt", {"692": 273}).items()
            }
            comp_oasis_default = int(rule.get("companion_oasis_sand_default_mt", 433))
            comp_below_269 = {
                int(k): int(v)
                for k, v in rule.get("companion_sand_below_269_for_mt", {"66": 434}).items()
            }
            fb_cfg = rule.get("fallbacks", {})
            cfg_pool = rule.get("candidate_plains_mts")
            raw_pool = (
                [int(v) for v in cfg_pool]
                if cfg_pool is not None
                else [cand for cand in range(1024) if tcs[cand] == "TERRAIN_PLAINS"]
            )
            pl6_mts = ctx.filter_permitted_mts(
                tc_num,
                [cand for cand in raw_pool if 0 <= cand < 1024 and tcs[cand] == "TERRAIN_PLAINS"],
            )

            def _half_shares(mid: int) -> tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]]:
                return ctx.tc6_half_edges_green_share(mid, ruins_south_mts)

            def _pick_tc6_plains(cx: int, cy: int) -> list[int]:
                scored: list[tuple[int, int]] = []
                sub_valid = set(ctx.suggest_candidates(tc_num, work, cx, cy, "TERRAIN_PLAINS", limit=1024))
                for cand in pl6_mts:
                    if cand == work[cy][cx]:
                        continue
                    cn, cs, cw, ce = _half_shares(cand)
                    cuts = 0
                    if cy > 0 and 0 <= work[cy - 1][cx] < 1024 and (tcs[work[cy - 1][cx]] in nat or work[cy - 1][cx] in ruins_south_mts):
                        ns = _half_shares(work[cy - 1][cx])[1]
                        if _half_edge_has_cut(ns, cn, thresh, lo_thresh):
                            cuts += 1
                    if cy + 1 < h and 0 <= work[cy + 1][cx] < 1024 and tcs[work[cy + 1][cx]] in nat:
                        nn = _half_shares(work[cy + 1][cx])[0]
                        if _half_edge_has_cut(cs, nn, thresh, lo_thresh):
                            cuts += 1
                    if cx > 0 and 0 <= work[cy][cx - 1] < 1024 and tcs[work[cy][cx - 1]] in nat:
                        ne = _half_shares(work[cy][cx - 1])[3]
                        if _half_edge_has_cut(ne, cw, thresh, lo_thresh):
                            cuts += 1
                    if cx + 1 < w and 0 <= work[cy][cx + 1] < 1024 and tcs[work[cy][cx + 1]] in nat:
                        nw = _half_shares(work[cy][cx + 1])[2]
                        if _half_edge_has_cut(ce, nw, thresh, lo_thresh):
                            cuts += 1
                    if cuts == 0:
                        scored.append((0 if cand in sub_valid else 1, cand))
                scored.sort()
                sub_only = [c for s, c in scored if s == 0]
                return (sub_only or [c for _, c in scored])[:5]

            def _fb6(key: str, default_cands: list[int]) -> list[int]:
                vals = [int(v) for v in fb_cfg.get(key, default_cands)]
                return ctx.filter_permitted_mts(tc_num, vals)

            for y in range(h):
                for x in range(w):
                    m1 = work[y][x]
                    if not (0 <= m1 < 1024) or (tcs[m1] not in nat and m1 not in ruins_south_mts):
                        continue
                    _n1, s1, _w1, e1 = _half_shares(m1)
                    if x + 1 < w and 0 <= work[y][x + 1] < 1024 and tcs[m1] in nat and tcs[work[y][x + 1]] in nat:
                        m2 = work[y][x + 1]
                        _n2, _s2, w2, _e2 = _half_shares(m2)
                        if _half_edge_has_cut(e1, w2, thresh, lo_thresh):
                            if m1 == palm_mt and tcs[m2] == "TERRAIN_PLAINS":
                                _record_or_fix(
                                    x + 1,
                                    y,
                                    rule,
                                    f"sharp palm-to-meadow horizontal cut ({x},{y})->({x+1},{y}): {m1}->{m2}",
                                    _pick_tc6_plains(x + 1, y) or _fb6("palm_east", [303]),
                                )
                            elif (
                                any(v >= thresh for v in e1)
                                and tcs[m2] in {"TERRAIN_SAND", "TERRAIN_DESERT"}
                                and y + 1 < h
                                and 0 <= work[y + 1][x + 1] < 1024
                                and tcs[work[y + 1][x + 1]] in nat
                                and any(v >= thresh for v in _half_shares(work[y + 1][x + 1])[0])
                            ):
                                _record_or_fix(
                                    x + 1,
                                    y,
                                    rule,
                                    f"missing L-corner meadow transition at ({x+1},{y}) between ({x},{y})={m1} and ({x+1},{y+1})={work[y+1][x+1]}",
                                    _pick_tc6_plains(x + 1, y) or _fb6("l_corner", [232]),
                                    allow_terrain_change=True,
                                )
                            elif tcs[m1] == "TERRAIN_PLAINS":
                                _record_or_fix(
                                    x,
                                    y,
                                    rule,
                                    f"sharp green-to-sand horizontal cut ({x},{y})->({x+1},{y}): {m1}->{m2}",
                                    _pick_tc6_plains(x, y) or _fb6("plains_east", [236, 198, 232]),
                                )
                            elif tcs[m2] == "TERRAIN_PLAINS":
                                _record_or_fix(
                                    x + 1,
                                    y,
                                    rule,
                                    f"sharp green-to-sand horizontal cut ({x},{y})->({x+1},{y}): {m1}->{m2}",
                                    _pick_tc6_plains(x + 1, y) or _fb6("plains_west", [303, 231]),
                                )
                            else:
                                _record_or_fix(
                                    x,
                                    y,
                                    rule,
                                    f"sharp green-to-sand horizontal cut ({x},{y})->({x+1},{y}): {m1} ({tcs[m1]}) -> {m2} ({tcs[m2]})",
                                    [],
                                )
                    m1 = work[y][x]
                    if not (0 <= m1 < 1024):
                        continue
                    _n1, s1, _w1, _e1 = _half_shares(m1)
                    if y + 1 < h and 0 <= work[y + 1][x] < 1024 and tcs[work[y + 1][x]] in nat:
                        m2 = work[y + 1][x]
                        n2, _s2, _w2, _e2 = _half_shares(m2)
                        if _half_edge_has_cut(s1, n2, thresh, lo_thresh):
                            if tcs[m1] == "TERRAIN_LAKE":
                                fb_key = "oasis_south_692" if m1 in comp_oasis_by_lake else "oasis_south_other"
                                fb_def = [66, 269] if m1 in comp_oasis_by_lake else [198]
                                sugs = _pick_tc6_plains(x, y + 1) or _fb6(fb_key, fb_def)
                                if _record_or_fix(
                                    x,
                                    y + 1,
                                    rule,
                                    f"sliced oasis bottom shoreline ({x},{y})->({x},{y+1}): {m1}->{m2}",
                                    sugs,
                                    allow_terrain_change=True,
                                ):
                                    if y + 2 < h and 0 <= work[y + 2][x] < 1024 and tcs[work[y + 2][x]] == "TERRAIN_SAND":
                                        _apply_companion_edit(
                                            x,
                                            y + 2,
                                            comp_oasis_by_lake.get(m1, comp_oasis_default),
                                            rule,
                                        )
                            elif m1 == palm_mt and tcs[m2] == "TERRAIN_PLAINS":
                                _record_or_fix(
                                    x,
                                    y + 1,
                                    rule,
                                    f"sharp palm-to-meadow vertical cut ({x},{y})->({x},{y+1}): {m1}->{m2}",
                                    _pick_tc6_plains(x, y + 1) or _fb6("palm_south", [304]),
                                )
                            elif m1 == strip_mt and tcs[m2] in {"TERRAIN_SAND", "TERRAIN_PLAINS"}:
                                _record_or_fix(
                                    x,
                                    y,
                                    rule,
                                    f"floating green strip on sand ({x},{y})->({x},{y+1}): {m1}->{m2}",
                                    _fb6("floating_strip", [433]),
                                )
                            elif tcs[m1] == "TERRAIN_PLAINS":
                                if _record_or_fix(
                                    x,
                                    y,
                                    rule,
                                    f"sharp green-to-sand vertical cut ({x},{y})->({x},{y+1}): {m1}->{m2}",
                                    _pick_tc6_plains(x, y) or _fb6("plains_south", [269, 198]),
                                ):
                                    if m1 in comp_below_269 and tcs[m2] == "TERRAIN_SAND" and work[y][x] == 269:
                                        _apply_companion_edit(x, y + 1, comp_below_269[m1], rule)
                            elif tcs[m2] == "TERRAIN_PLAINS":
                                _record_or_fix(
                                    x,
                                    y + 1,
                                    rule,
                                    f"sharp green-to-sand vertical cut ({x},{y})->({x},{y+1}): {m1}->{m2}",
                                    _pick_tc6_plains(x, y + 1) or _fb6("plains_north", [304, 232]),
                                )
                            else:
                                _record_or_fix(
                                    x,
                                    y,
                                    rule,
                                    f"sharp green-to-sand vertical cut ({x},{y})->({x},{y+1}): {m1} ({tcs[m1]}) -> {m2} ({tcs[m2]})",
                                    [],
                                )

    return findings, edits, work


def _discover_grado_metadata(repo_root: Path) -> dict[str, tuple[int, int, int]]:
    """Return {CH_KEY: (width, height, tc_num)} for Restoration of Grado maps when present."""
    dims = {
        "CH00": (16, 12), "CH01": (17, 12), "CH02": (16, 12), "CH03": (17, 13),
        "CH04": (18, 13), "CH05": (17, 12), "CH05X": (15, 11), "CH06": (19, 12),
        "CH07": (17, 13), "CH08": (19, 14), "CH09": (16, 12), "CH10": (17, 12),
        "CH11": (20, 13), "CH12": (18, 13), "CH13": (18, 13), "CH14": (19, 13),
        "CH15": (18, 12), "CH16": (20, 14), "CH17": (20, 14), "CH18": (20, 14),
        "CH18X": (18, 13), "CHFINAL": (20, 15),
    }
    chdata = repo_root / "examples/restoration-of-grado/providers/chapterdata.c"
    out: dict[str, tuple[int, int, int]] = {}
    if not chdata.exists():
        return out
    txt = chdata.read_text(encoding="utf-8")
    for m in re.finditer(
        r"static\s+const\s+struct\s+ROMChapterData\s+sGradoCh([A-Za-z0-9]+)ChapterData\s*=\s*\{(.*?)\n\};",
        txt,
        re.DOTALL,
    ):
        key = "CH" + m.group(1).upper()
        fm = re.search(r"\.tileConfigId\s*=\s*(\d+)", m.group(2))
        if fm and key in dims:
            tc_id = int(fm.group(1))
            if tc_id in TILE_CONFIG_ID_TO_NUM:
                w, h = dims[key]
                out[key] = (w, h, TILE_CONFIG_ID_TO_NUM[tc_id])
    return out


def _is_grado_map_path(path: Path, repo_root: Path) -> bool:
    resolved = path.resolve()
    for rel_dir in ("graphics/map/layout/grado", "examples/restoration-of-grado/assets/maps"):
        try:
            resolved.relative_to((repo_root / rel_dir).resolve())
            return True
        except ValueError:
            continue
    return False


def load_map_file(
    path: Path,
    width: int | None,
    height: int | None,
    tileset: int | None,
    grado_meta: dict[str, tuple[int, int, int]],
    repo_root: Path = ROOT,
) -> tuple[str, int, int, int, list[list[int]]]:
    if width is not None and width <= 0:
        raise ValueError(f"{path}: --width must be a positive integer, got {width}")
    if height is not None and height <= 0:
        raise ValueError(f"{path}: --height must be a positive integer, got {height}")
    if tileset is not None and tileset <= 0:
        raise ValueError(f"{path}: --tileset must be a positive integer, got {tileset}")

    suffix = path.suffix.lower()
    stem_upper = path.stem.upper()
    in_grado = _is_grado_map_path(path, repo_root)

    if suffix == ".tmx":
        w, h, raw_ids = tmx_adapter.parse_tmx(path)
        if width is not None and width != w:
            raise ValueError(f"{path}: --width {width} does not match TMX width {w}")
        if height is not None and height != h:
            raise ValueError(f"{path}: --height {height} does not match TMX height {h}")
        for idx, raw_id in enumerate(raw_ids):
            if (raw_id & 0x3) != 0:
                rx, ry = idx % w, idx // w
                raise ValueError(
                    f"{path}: cell ({rx},{ry}) raw tile id {raw_id} (gid={raw_id + 1}) has non-zero sub-metatile bits"
                )
        tc_num = tileset if tileset is not None else (grado_meta[stem_upper][2] if in_grado and stem_upper in grado_meta else None)
        if tc_num is None:
            raise ValueError(f"{path}: --tileset is required for non-Grado TMX maps")
        grid = [[raw_ids[y * w + x] >> 2 for x in range(w)] for y in range(h)]
        return "tmx", w, h, tc_num, grid

    if suffix == ".mar":
        w, h = width, height
        tc_num = tileset
        adj_json = path.with_suffix(".json")
        if (w is None or h is None) and adj_json.exists():
            try:
                meta = json.loads(adj_json.read_text(encoding="utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError(f"{adj_json}: invalid JSON metadata: {exc}") from exc
            if not isinstance(meta, dict):
                raise ValueError(f"{adj_json}: metadata root must be a JSON object")
            if w is None:
                mw = meta.get("width")
                if isinstance(mw, bool) or not isinstance(mw, int) or mw <= 0:
                    raise ValueError(f"{adj_json}: 'width' must be a positive integer")
                w = mw
            if h is None:
                mh = meta.get("height")
                if isinstance(mh, bool) or not isinstance(mh, int) or mh <= 0:
                    raise ValueError(f"{adj_json}: 'height' must be a positive integer")
                h = mh
        if in_grado and stem_upper in grado_meta:
            gw, gh, gtc = grado_meta[stem_upper]
            w = w if w is not None else gw
            h = h if h is not None else gh
            tc_num = tc_num if tc_num is not None else gtc
        if w is None or h is None or tc_num is None:
            raise ValueError(f"{path}: specify --width, --height, and --tileset for standalone .mar maps")
        if w <= 0 or h <= 0:
            raise ValueError(f"{path}: map dimensions must be positive, got {w}x{h}")
        raw = path.read_bytes()
        if len(raw) != 2 * w * h:
            raise ValueError(f"{path}: expected {2 * w * h} bytes for {w}x{h}, got {len(raw)}")
        grid: list[list[int]] = []
        for y in range(h):
            row: list[int] = []
            for x in range(w):
                u16 = struct.unpack_from("<H", raw, 2 * (y * w + x))[0]
                if (u16 & 0x1F) != 0:
                    raise ValueError(
                        f"{path}: cell ({x},{y}) halfword 0x{u16:04X} has non-zero low alignment bits"
                    )
                row.append(u16 >> 5)
            grid.append(row)
        return "mar", w, h, tc_num, grid

    raise ValueError(f"{path}: unsupported map extension '{path.suffix}' (expected .mar or .tmx)")


def _map_format_from_path(path: Path) -> str:
    suf = path.suffix.lower()
    if suf == ".mar":
        return "mar"
    if suf == ".tmx":
        return "tmx"
    raise ValueError(f"{path}: unsupported map extension '{path.suffix}' (expected .mar or .tmx)")


def write_map_file(path: Path, fmt: str, grid: list[list[int]], template_tmx: Path | None = None) -> None:
    if fmt not in ("mar", "tmx"):
        raise ValueError(f"{path}: unsupported output format {fmt!r}")
    h, w = len(grid), len(grid[0])
    for y in range(h):
        for x in range(w):
            mt = grid[y][x]
            if not (0 <= mt < 1024):
                raise ValueError(f"{path}: cell ({x},{y}) metatile {mt} is outside 0..1023; cannot serialize {fmt}")
    path.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "mar":
        buf = bytearray(2 * w * h)
        for y in range(h):
            for x in range(w):
                struct.pack_into("<H", buf, 2 * (y * w + x), grid[y][x] << 5)
        path.write_bytes(bytes(buf))
        return

    if not (1 <= w <= 255 and 1 <= h <= 255):
        raise ValueError(f"{path}: TMX map dimensions {w}x{h} exceed tmx-safe-v1 1..255 limit")

    tiled_ver = "1.10.2"
    if template_tmx is not None and template_tmx.exists():
        try:
            m = re.search(r'tiledversion="([^"]+)"', template_tmx.read_text(encoding="utf-8"))
        except UnicodeDecodeError:
            m = None
        if m and tmx_adapter.TILED_VERSION_RE.fullmatch(m.group(1)):
            tiled_ver = m.group(1)
    rows_csv: list[str] = []
    for y, row in enumerate(grid):
        suffix = "," if y + 1 < h else ""
        rows_csv.append(",".join(str((mt << 2) + 1) for mt in row) + suffix)
    xml_out = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<map version="1.10" tiledversion="{tiled_ver}" orientation="orthogonal" '
        f'renderorder="right-down" width="{w}" height="{h}" tilewidth="16" tileheight="16" infinite="0">\n'
        ' <tileset firstgid="1" name="fe8-metatiles-16px-4096" tilewidth="16" tileheight="16" tilecount="4096" columns="64"/>\n'
        f' <layer id="1" name="Main" width="{w}" height="{h}">\n'
        '  <data encoding="csv">\n'
        + "\n".join(rows_csv)
        + "\n</data>\n </layer>\n</map>\n"
    )
    xml_bytes = xml_out.encode("utf-8")
    if len(xml_bytes) > tmx_adapter.MAX_TMX_BYTES:
        raise ValueError(
            f"{path}: generated TMX ({len(xml_bytes)} bytes) exceeds {tmx_adapter.MAX_TMX_BYTES}-byte limit"
        )
    path.write_bytes(xml_bytes)


def lint_map(
    ctx: Fe8CorpusContext,
    map_path: Path,
    mode: str,
    width: int | None = None,
    height: int | None = None,
    tileset: int | None = None,
    output_path: Path | None = None,
    grado_meta: dict[str, tuple[int, int, int]] | None = None,
    max_passes: int = 3,
) -> MapLintReport:
    gmeta = grado_meta if grado_meta is not None else _discover_grado_metadata(ctx.repo_root)
    fmt, w, h, tc_num, grid = load_map_file(map_path, width, height, tileset, gmeta, ctx.repo_root)
    ctx._activate_corpus_excluding(map_path)
    label = str(map_path)

    if mode == "check":
        initial_findings, _, _ = evaluate_and_optionally_fix(ctx, label, tc_num, grid, apply_fixes=False)
        return MapLintReport(
            map_path=label,
            format=fmt,
            width=w,
            height=h,
            tileset=tc_num,
            mode=mode,
            initial_findings=initial_findings,
            applied_fixes=[],
            final_findings=initial_findings,
            output_path=None,
        )

    initial_findings, _, _ = evaluate_and_optionally_fix(ctx, label, tc_num, grid, apply_fixes=False)
    cur_grid = [r[:] for r in grid]
    all_edits: list[FixEdit] = []
    for _ in range(max_passes):
        _f, step_edits, next_grid = evaluate_and_optionally_fix(ctx, label, tc_num, cur_grid, apply_fixes=True)
        if not step_edits:
            break
        all_edits.extend(step_edits)
        cur_grid = next_grid
    final_findings, _, _ = evaluate_and_optionally_fix(ctx, label, tc_num, cur_grid, apply_fixes=False)

    written: str | None = None
    if mode == "autofix":
        if output_path is None:
            raise ValueError("autofix mode requires --output, --output-dir, or --in-place")
        out_fmt = _map_format_from_path(output_path)
        if output_path.resolve() == map_path.resolve() and not all_edits:
            written = str(output_path)
        else:
            write_map_file(
                output_path,
                out_fmt,
                cur_grid,
                template_tmx=map_path if fmt == "tmx" and out_fmt == "tmx" else None,
            )
            written = str(output_path)

    return MapLintReport(
        map_path=label,
        format=fmt,
        width=w,
        height=h,
        tileset=tc_num,
        mode=mode,
        initial_findings=initial_findings,
        applied_fixes=all_edits,
        final_findings=final_findings,
        output_path=written,
    )


def _format_human_report(reports: list[MapLintReport]) -> str:
    lines: list[str] = []
    for rep in reports:
        lines.append(
            f"=== {rep.map_path} ({rep.format.upper()} {rep.width}x{rep.height}, TC{rep.tileset}, mode={rep.mode}) ==="
        )
        if rep.mode == "check":
            if not rep.final_findings:
                lines.append("  OK: 0 errors, 0 warnings")
            else:
                for f in rep.final_findings:
                    sug_txt = f" | suggest={f.suggested_replacements}" if f.suggested_replacements else ""
                    lines.append(
                        f"  [{f.severity.upper()}] ({f.x},{f.y}) mt={f.metatile} ({f.terrain}) "
                        f"rule={f.rule_id}: {f.message}{sug_txt}"
                    )
        else:
            lines.append(
                f"  Initial: {rep.initial_error_count} error(s), {rep.initial_warning_count} warning(s)"
            )
            if rep.applied_fixes:
                for ed in rep.applied_fixes:
                    t_note = "terrain-preserved" if ed.terrain_preserved else f"{ed.old_terrain}->{ed.new_terrain}"
                    lines.append(
                        f"  [FIX] ({ed.x},{ed.y}) {ed.old_metatile} -> {ed.new_metatile} "
                        f"({t_note}) [rule={ed.rule_id}]"
                    )
            else:
                lines.append("  [FIX] no auto-fixes needed")
            lines.append(
                f"  Final:   {rep.final_error_count} error(s), {rep.final_warning_count} warning(s)"
                + (f" | wrote {rep.output_path}" if rep.output_path else " (dry-run; no files written)")
            )
            for f in rep.final_findings:
                sug_txt = f" | suggest={f.suggested_replacements}" if f.suggested_replacements else ""
                lines.append(
                    f"  [RESIDUAL {f.severity.upper()}] ({f.x},{f.y}) mt={f.metatile} ({f.terrain}) "
                    f"rule={f.rule_id}: {f.message}{sug_txt}"
                )
    return "\n".join(lines)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Rule-driven Fire Emblem map quality linter and auto-fixer (check / dry-run / autofix)."
    )
    parser.add_argument("maps", nargs="*", help="Map file(s) (.mar or .tmx) to inspect or repair.")
    parser.add_argument(
        "--grado-all",
        action="store_true",
        help="Check or repair all 22 Restoration of Grado maps (CH00..CHFINAL).",
    )
    parser.add_argument(
        "--rules",
        type=Path,
        default=None,
        help=(
            "Path to declarative JSON rule configuration file "
            "(default: examples/restoration-of-grado/assets/map_rules.json with --grado-all, "
            "otherwise scripts/assets/fe8_map_rules.json)."
        ),
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--mode",
        choices=("check", "dry-run", "autofix"),
        default=None,
        help="Execution mode: check (default), dry-run, or autofix.",
    )
    mode_group.add_argument("--check", action="store_const", const="check", dest="flag_mode", help="Alias for --mode check.")
    mode_group.add_argument("--dry-run", action="store_const", const="dry-run", dest="flag_mode", help="Alias for --mode dry-run.")
    mode_group.add_argument("--autofix", action="store_const", const="autofix", dest="flag_mode", help="Alias for --mode autofix.")
    parser.add_argument("--width", type=int, default=None, help="Map width in tiles (for standalone .mar files).")
    parser.add_argument("--height", type=int, default=None, help="Map height in tiles (for standalone .mar files).")
    parser.add_argument("--tileset", type=int, default=None, help="FE8 TileConfiguration number (1, 2, 3, 4, 5, 6, or 8).")
    parser.add_argument("--output", "-o", type=Path, default=None, help="Output map path for single-map autofix.")
    parser.add_argument("--output-dir", type=Path, default=None, help="Output directory for multi-map autofix.")
    parser.add_argument("--in-place", action="store_true", help="Modify input map(s) in place during autofix.")
    parser.add_argument("--fail-on-warning", action="store_true", help="Return exit code 1 when warnings remain.")
    parser.add_argument("--json", action="store_true", dest="json_output", help="Emit structured JSON report.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    mode = args.mode or args.flag_mode or "check"

    rules_path = (
        args.rules
        if args.rules is not None
        else (GRADO_RULES_PATH if args.grado_all and GRADO_RULES_PATH.is_file() else DEFAULT_RULES_PATH)
    )
    try:
        rules_doc = validate_and_load_rules(rules_path)
    except RulesetError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    map_paths: list[Path] = [Path(p) for p in args.maps]
    if args.grado_all:
        tmx_ch02 = ROOT / "examples/restoration-of-grado/assets/maps/CH02.tmx"
        grado_dir = ROOT / "graphics/map/layout/grado"
        for ch_key in (
            "CH00", "CH01", "CH02", "CH03", "CH04", "CH05", "CH05X", "CH06",
            "CH07", "CH08", "CH09", "CH10", "CH11", "CH12", "CH13", "CH14",
            "CH15", "CH16", "CH17", "CH18", "CH18X", "CHFINAL",
        ):
            map_paths.append(tmx_ch02 if ch_key == "CH02" else (grado_dir / f"{ch_key}.mar"))

    if not map_paths:
        parser.error("provide at least one map path or --grado-all")

    if mode == "autofix":
        selected_outputs = sum(bool(x) for x in (args.output, args.output_dir, args.in_place))
        if selected_outputs != 1:
            parser.error("autofix mode requires exactly one of --output, --output-dir, or --in-place")
        if args.output is not None and len(map_paths) != 1:
            parser.error("--output can only be used with a single input map (use --output-dir for multiple maps)")

    planned_io: list[tuple[Path, Path | None]] = []
    if mode == "autofix":
        all_inputs_resolved = {mp.resolve() for mp in map_paths}
        seen_outputs: dict[Path, Path] = {}
        for mp in map_paths:
            if args.in_place:
                out_p = mp
            elif args.output is not None:
                out_p = args.output
            else:
                out_p = args.output_dir / mp.name
            out_resolved = out_p.resolve()
            if out_resolved in seen_outputs:
                print(
                    f"error: duplicate autofix output destination '{out_p}' for inputs "
                    f"'{seen_outputs[out_resolved]}' and '{mp}'",
                    file=sys.stderr,
                )
                return 2
            if not args.in_place and out_resolved in all_inputs_resolved:
                print(
                    f"error: autofix output destination '{out_p}' overlaps input map "
                    f"(use --in-place to modify inputs directly)",
                    file=sys.stderr,
                )
                return 2
            seen_outputs[out_resolved] = mp
            planned_io.append((mp, out_p))
    else:
        planned_io = [(mp, None) for mp in map_paths]

    try:
        ctx = Fe8CorpusContext(ROOT, rules_doc)
    except (OSError, ValueError, KeyError, RulesetError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    grado_meta = _discover_grado_metadata(ROOT)
    reports: list[MapLintReport] = []
    for mp, out_p in planned_io:
        try:
            rep = lint_map(
                ctx=ctx,
                map_path=mp,
                mode=mode,
                width=args.width,
                height=args.height,
                tileset=args.tileset,
                output_path=out_p,
                grado_meta=grado_meta,
            )
        except (OSError, ValueError, tmx_adapter.TmxError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        reports.append(rep)

    if args.json_output:
        payload = {
            "mode": mode,
            "rules_path": str(rules_path),
            "summary": {
                "maps_checked": len(reports),
                "initial_errors": sum(r.initial_error_count for r in reports),
                "initial_warnings": sum(r.initial_warning_count for r in reports),
                "applied_fixes": sum(len(r.applied_fixes) for r in reports),
                "final_errors": sum(r.final_error_count for r in reports),
                "final_warnings": sum(r.final_warning_count for r in reports),
            },
            "reports": [
                {
                    "map_path": r.map_path,
                    "format": r.format,
                    "width": r.width,
                    "height": r.height,
                    "tileset": r.tileset,
                    "mode": r.mode,
                    "output_path": r.output_path,
                    "initial_findings": [asdict(f) for f in r.initial_findings],
                    "applied_fixes": [asdict(e) for e in r.applied_fixes],
                    "final_findings": [asdict(f) for f in r.final_findings],
                }
                for r in reports
            ],
        }
        print(json.dumps(payload, indent=2))
    else:
        print(_format_human_report(reports))

    total_errors = sum(r.final_error_count for r in reports)
    total_warnings = sum(r.final_warning_count for r in reports)
    if total_errors > 0 or (args.fail_on_warning and total_warnings > 0):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
