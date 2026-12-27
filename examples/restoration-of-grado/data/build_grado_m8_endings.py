#!/usr/bin/env python3
"""Authoritative M8 (#336 / TC-GRADO-M8-001) National Endings trilingual importer.

Imports ALL 4 parallel National Ending scenes (`SCN-ENDING-CENTRAL`,
`SCN-ENDING-AUTONOMY`, `SCN-ENDING-FOREIGN`, `SCN-ENDING-RECKONING`) and ALL 14
independent conditional overlay domains across `en`, `ja`, and `zh-Hans` from
`laqieer/Restoration_of_Grado-Design@7dbecc6c13` into:
  - examples/restoration-of-grado/text/bindings.json
  - examples/restoration-of-grado/text/catalog.{en,ja,zh-Hans}.json

Verifies 100% #326 CJK glyph coverage, exact pixel width bounds (`<= 192px` for
`box_dialogue_192`, `<= 240px` for `talk_dialogue_240`) with zero word loss,
retired-identity non-reuse, and target_count high-water-mark preservation, then
regenerates the committed release text providers via `text/adapter.py`.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import pathlib
import re
import struct
import sys
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.localization.game_locales.width_contract import load_width_metrics

DESIGN_REV = "7dbecc6c13"
SOURCE_DOC = f"laqieer/Restoration_of_Grado-Design@{DESIGN_REV}:docs/05_scripts/ENDING_SCRIPTS.md"

DIRECTIONS: tuple[tuple[str, str, int], ...] = (
    ("CENTRAL",   "GRADO_FLAG_CH18_DIR_CENTRAL",   1),
    ("AUTONOMY",  "GRADO_FLAG_CH18_DIR_AUTONOMY",  2),
    ("FOREIGN",   "GRADO_FLAG_CH18_DIR_FOREIGN",   3),
    ("RECKONING", "GRADO_FLAG_CH18_DIR_RECKONING", 4),
)

# 10 three-way direction-specific overlay domains at manuscript indices [7..36]
THREE_WAY_DOMAINS: tuple[tuple[int, str, str | None, tuple[tuple[str, str | None, int], ...]], ...] = (
    (7,  "TRANSITION",   None, (
        ("SMOOTH",      None, 1),
        ("MIXED",       None, 2),
        ("CONFLICT",    None, 3),
    )),
    (10, "LEGITIMACY",   "GRADO_STATE_LEGITIMACY", (
        ("CENTRAL",     "GRADO_FLAG_CH02_CENTRAL", 1),
        ("COUNCIL",     "GRADO_FLAG_CH02_COUNCIL", 2),
        ("LOCAL",       "GRADO_FLAG_CH02_LOCAL",   3),
    )),
    (13, "RENAIS",       "GRADO_STATE_RENAIS", (
        ("FULL",        "GRADO_FLAG_CH06_FULL",    1),
        ("LIMITED",     "GRADO_FLAG_CH06_LIMITED", 2),
        ("DECLINE",     "GRADO_FLAG_CH06_DECLINE", 3),
    )),
    (16, "WYVERN",       "GRADO_STATE_WYVERN", (
        ("SHIELD",      "GRADO_FLAG_CH13_SHIELD",  1),
        ("STATE-ARMY",  "GRADO_FLAG_CH13_ARMY",    2),
        ("DISBAND-MIN", "GRADO_FLAG_CH13_DISBAND", 3),
    )),
    (19, "SALTROAD",     "GRADO_STATE_SALTROAD", (
        ("SUPPRESS",    "GRADO_FLAG_CH08_SUPPRESS", 1),
        ("CONCEDE",     "GRADO_FLAG_CH08_CONCEDE",  2),
        ("AUTONOMY",    "GRADO_FLAG_CH08_AUTONOMY", 3),
    )),
    (22, "TRUTH",        "GRADO_STATE_TRUTH", (
        ("FULL",        "GRADO_FLAG_CH10_FULL",    1),
        ("LIMITED",     "GRADO_FLAG_CH10_LIMITED", 2),
        ("SEALED",      "GRADO_FLAG_CH10_SEALED",  3),
    )),
    (25, "RATION",       "GRADO_STATE_RATION", (
        ("CAPITAL",     "GRADO_FLAG_CH11_CAPITAL",  1),
        ("FRONTIER",    "GRADO_FLAG_CH11_FRONTIER", 2),
        ("EVEN",        "GRADO_FLAG_CH11_EVEN",     3),
    )),
    (28, "VILLAGE",      "GRADO_STATE_VILLAGE", (
        ("SELF-RULE",   "GRADO_FLAG_CH14_SELF",     1),
        ("GARRISON",    "GRADO_FLAG_CH14_GARRISON", 2),
        ("MEDIATE",     "GRADO_FLAG_CH14_MEDIATE",  3),
    )),
    (31, "RAUSTEN-MED",  "GRADO_STATE_RAUSTEN_MED", (
        ("FULL",        "GRADO_FLAG_CH15_MED_FULL",    1),
        ("LIMITED",     "GRADO_FLAG_CH15_MED_LIMITED", 2),
        ("REFUSE",      "GRADO_FLAG_CH15_MED_REFUSE",  3),
    )),
    (34, "RAUSTEN-DATA", "GRADO_STATE_RAUSTEN_DATA", (
        ("SURRENDER",   "GRADO_FLAG_CH15_DATA_SURRENDER", 1),
        ("JOINT",       "GRADO_FLAG_CH15_DATA_JOINT",     2),
        ("RETAIN",      "GRADO_FLAG_CH15_DATA_RETAIN",    3),
    )),
)


def _load_width_tables(repo_root: pathlib.Path) -> tuple[dict[int, int], dict[str, dict[int, int]]]:
    from scripts.fonttools.muzaipixel import (
        default_muzaipixel_fallback_enabled,
        load_muzaipixel_override_blobs,
    )
    en_talk = dict(load_width_metrics(repo_root, locale="en", style="talk").ascii_widths)
    muzai_blobs = (
        load_muzaipixel_override_blobs(repo_root, target="grado")
        if default_muzaipixel_fallback_enabled(repo_root)
        else {}
    )
    cjk_talk: dict[str, dict[int, int]] = {}
    for loc in ("ja", "zh-Hans"):
        cp_raw = (repo_root / f"graphics/fonts/grado/{loc}.talk.codepoints.u32le").read_bytes()
        w_raw = (repo_root / f"graphics/fonts/grado/{loc}.talk.widths.u8").read_bytes()
        cps = struct.unpack(f"<{len(cp_raw) // 4}I", cp_raw)
        w_map = {cp: int(w) for cp, w in zip(cps, w_raw)}
        override = muzai_blobs.get(f"{loc}.talk")
        if override is not None:
            m_cp, m_w, _m_bm = override
            m_scalars = struct.unpack(f"<{len(m_w)}I", m_cp)
            w_map.update({cp: int(w) for cp, w in zip(m_scalars, m_w)})
        cjk_talk[loc] = w_map
    return en_talk, cjk_talk


def _measure_px(text: str, loc: str, en_w: dict[int, int], cjk_w: dict[str, dict[int, int]]) -> int:
    total = 0
    for ch in text:
        cp = ord(ch)
        if cp < 128:
            total += en_w.get(cp, 6)
        else:
            w = cjk_w[loc].get(cp)
            if w is None:
                raise RuntimeError(f"missing {loc} talk glyph {ch!r} (U+{cp:04X})")
            total += w
    return total


def _parse_national_md(path: pathlib.Path) -> dict[str, list[str]]:
    txt = path.read_text(encoding="utf-8")
    out: dict[str, list[str]] = {}
    pat = re.compile(
        r"### `?(SCN-ENDING-(?:CENTRAL|AUTONOMY|FOREIGN|RECKONING))`?.*?```text\n(.*?)\n```",
        re.S,
    )
    for m in pat.finditer(txt):
        scn = m.group(1)
        lines: list[str] = []
        for raw in m.group(2).splitlines():
            s = raw.strip()
            if not s:
                continue
            if (
                s.startswith("（旁白）")
                or s.startswith("〔条件:")
                or s.startswith("英格丽")
                or s.startswith("阿米莉娅")
            ):
                lines.append(s)
        if len(lines) != 51:
            raise RuntimeError(f"{path}: {scn} expected 51 lines, got {len(lines)}")
        out[scn] = lines
    expected = {f"SCN-ENDING-{d}" for d, _, _ in DIRECTIONS}
    if set(out.keys()) != expected:
        raise RuntimeError(f"{path}: missing directions {expected - set(out.keys())}")
    return out


def _strip_manuscript_prefix(line: str) -> str:
    body = re.sub(r"^〔条件:[^〕]+〕", "", line)
    body = re.sub(r"^(?:（旁白）|英格丽\[肖像:[^\]]+\]：|阿米莉娅\[肖像:[^\]]+\]：)", "", body)
    return body.strip()


def _wrap_en_page_lines(raw_lines: list[str], max_px: int, en_w: dict[int, int], cjk_w: dict[str, dict[int, int]]) -> list[list[str]]:
    """Wrap English lines cleanly onto 2-line pages <= max_px preserving 100% verbatim words."""
    if all(_measure_px(ln, "en", en_w, cjk_w) <= max_px for ln in raw_lines):
        # Preserve manuscript's exact line breaks when already within max_px.
        return [raw_lines]
    # Re-wrap the page's text at word boundaries without dropping a single word.
    joined = " ".join(ln.strip() for ln in raw_lines if ln.strip())
    words = joined.split(" ")
    wrapped: list[str] = []
    cur = ""
    for w in words:
        if _measure_px(w, "en", en_w, cjk_w) > max_px:
            raise RuntimeError(f"single English word exceeds {max_px}px: {w!r}")
        cand = f"{cur} {w}" if cur else w
        if _measure_px(cand, "en", en_w, cjk_w) <= max_px:
            cur = cand
        else:
            wrapped.append(cur)
            cur = w
    if cur:
        wrapped.append(cur)
    # Verify exact word preservation!
    if " ".join(wrapped).split() != words:
        raise RuntimeError(f"English word-preservation invariant violated for {joined!r}")
    return [wrapped[i : i + 2] for i in range(0, len(wrapped), 2)]


def _format_narration_pages(
    manuscript_lines: list[str],
    loc: str,
    en_w: dict[int, int],
    cjk_w: dict[str, dict[int, int]],
    max_px: int = 180,
) -> str:
    pages: list[list[str]] = []
    for raw in manuscript_lines:
        body = _strip_manuscript_prefix(raw)
        for p in body.split("<分页>"):
            p = p.strip()
            if not p:
                continue
            sublines = [s.strip() for s in p.split("<换行>") if s.strip()]
            if loc == "en":
                pages.extend(_wrap_en_page_lines(sublines, max_px, en_w, cjk_w))
            else:
                for sl in sublines:
                    px = _measure_px(sl, loc, en_w, cjk_w)
                    if px > max_px:
                        raise RuntimeError(f"{loc}: narration line exceeds {max_px}px ({px}px): {sl!r}")
                pages.append(sublines)
    if not pages:
        raise RuntimeError(f"{loc}: empty narration segment from {manuscript_lines!r}")
    page_strs = ["[NL]".join(p) for p in pages]
    return "[A][NL2]".join(page_strs) + "[A][X]"


def _format_talk_segment(
    lines_3: list[str],
    loc: str,
    en_w: dict[int, int],
    cjk_w: dict[str, dict[int, int]],
    max_px: int = 240,
) -> str:
    """Format Ingrid (line 0) + Amelia (lines 1..2) talk_dialogue_240 segment."""
    if len(lines_3) != 3:
        raise RuntimeError(f"expected 3 talk lines, got {len(lines_3)}")
    parts: list[str] = []
    for idx, raw in enumerate(lines_3):
        body = _strip_manuscript_prefix(raw)
        raw_pages = [p.strip() for p in body.split("<分页>") if p.strip()]
        if len(raw_pages) != 1:
            raise RuntimeError(f"{loc}: expected single page per talk line, got {raw_pages!r}")
        sublines = [s.strip() for s in raw_pages[0].split("<换行>") if s.strip()]
        for sl in sublines:
            px = _measure_px(sl, loc, en_w, cjk_w)
            if px > max_px:
                raise RuntimeError(f"{loc}: talk line exceeds {max_px}px ({px}px): {sl!r}")
        parts.append("[NL]".join(sublines))
    return (
        f"[OpenMidLeft][LoadFace][FID_GradoIngrid]{parts[0]}[A]"
        f"[OpenMidRight][LoadFace][FID_Amelia]{parts[1]}[A][NL2]{parts[2]}[A][X]"
    )


def build_m8_segments(
    en_md: pathlib.Path,
    ja_md: pathlib.Path,
    zh_md: pathlib.Path,
    repo_root: pathlib.Path = REPO_ROOT,
) -> list[dict[str, Any]]:
    en_d = _parse_national_md(en_md)
    ja_d = _parse_national_md(ja_md)
    zh_d = _parse_national_md(zh_md)
    en_w, cjk_w = _load_width_tables(repo_root)

    def _make_narr(
        seg_id: str,
        idxs: list[int],
        scn_key: str,
        condition: dict[str, Any] | None,
        source_anchor: str,
    ) -> dict[str, Any]:
        return {
            "segment_id": seg_id,
            "kind": "ending",
            "chapter": "CH-FINAL",
            "renderer": "box_dialogue_192",
            "condition": condition,
            "speakers": ["NARRATION"],
            "source_ref": f"{SOURCE_DOC}#{source_anchor}",
            "lqa_status": "ai-lqa-accepted",
            "en": _format_narration_pages([en_d[scn_key][i] for i in idxs], "en", en_w, cjk_w),
            "ja": _format_narration_pages([ja_d[scn_key][i] for i in idxs], "ja", en_w, cjk_w),
            "zh-Hans": _format_narration_pages([zh_d[scn_key][i] for i in idxs], "zh-Hans", en_w, cjk_w),
        }

    # Verify the 9 shared indices really are verbatim identical across all 4 directions in all 3 locales!
    all_scns = [f"SCN-ENDING-{d}" for d, _, _ in DIRECTIONS]
    for shared_idx in (37, 40, 41, 42, 43, 44, 45, 47, 48):
        for loc_name, dmap in (("en", en_d), ("ja", ja_d), ("zh-Hans", zh_d)):
            vals = {dmap[s][shared_idx] for s in all_scns}
            if len(vals) != 1:
                raise RuntimeError(
                    f"expected shared line [{shared_idx}] identical across directions in {loc_name}, got {vals}"
                )

    segments: list[dict[str, Any]] = []

    # 1. Per-direction national ending segments (38 x 4 = 152 segments)
    for dslug, dalias, dval in DIRECTIONS:
        scn = f"SCN-ENDING-{dslug}"
        dir_cond = {
            "kind": "state_equals",
            "field": "GRADO_STATE_DIRECTION",
            "alias": dalias,
            "value": dval,
        }
        # Opening narration (pages 1-2)
        segments.append(_make_narr(f"{scn}-OPEN", [0, 1], scn, dir_cond, scn))
        # Opening Ingrid + Amelia dialogue (pages 3-5)
        segments.append({
            "segment_id": f"{scn}-TALK",
            "kind": "ending",
            "chapter": "CH-FINAL",
            "renderer": "talk_dialogue_240",
            "condition": dir_cond,
            "speakers": ["NPC-CH02-INGRID", "CHAR-AMELIA"],
            "source_ref": f"{SOURCE_DOC}#{scn}",
            "lqa_status": "ai-lqa-accepted",
            "en": _format_talk_segment([en_d[scn][2], en_d[scn][3], en_d[scn][4]], "en", en_w, cjk_w),
            "ja": _format_talk_segment([ja_d[scn][2], ja_d[scn][3], ja_d[scn][4]], "ja", en_w, cjk_w),
            "zh-Hans": _format_talk_segment([zh_d[scn][2], zh_d[scn][3], zh_d[scn][4]], "zh-Hans", en_w, cjk_w),
        })
        # Transition intro narration (pages 6-7)
        segments.append(_make_narr(f"{scn}-INTRO", [5, 6], scn, dir_cond, scn))

        # 10 three-way direction-specific domains (30 segments)
        for base_idx, dom_slug, field_name, branches in THREE_WAY_DOMAINS:
            for offset, (br_slug, br_alias, br_val) in enumerate(branches):
                if field_name is not None and br_alias is not None:
                    cond: dict[str, Any] = {
                        "kind": "all_of",
                        "predicates": [
                            dir_cond,
                            {
                                "kind": "state_equals",
                                "field": field_name,
                                "alias": br_alias,
                                "value": br_val,
                            },
                        ],
                    }
                else:
                    cond = dir_cond
                segments.append(
                    _make_narr(f"{scn}-{dom_slug}-{br_slug}", [base_idx + offset], scn, cond, scn)
                )

        # Direction-specific Roderich CAPTURED / EXILED (2 segments)
        segments.append(_make_narr(f"{scn}-RODERICH-CAPTURED", [38], scn, dir_cond, scn))
        segments.append(_make_narr(f"{scn}-RODERICH-EXILED", [39], scn, dir_cond, scn))

        # Direction-specific Duessel / Natasha retreat echoes (2 segments)
        segments.append(_make_narr(
            f"{scn}-RETREAT-DUESSEL",
            [46],
            scn,
            {"kind": "all_of", "predicates": [dir_cond, {"kind": "flag_set", "field": "GRADO_STATE_RETREAT_DUESSEL"}]},
            scn,
        ))
        segments.append(_make_narr(
            f"{scn}-RETREAT-NATASHA",
            [49],
            scn,
            {"kind": "all_of", "predicates": [dir_cond, {"kind": "flag_set", "field": "GRADO_STATE_RETREAT_NATASHA"}]},
            scn,
        ))

        # Closing narration (1 segment)
        segments.append(_make_narr(f"{scn}-CLOSE", [50], scn, dir_cond, scn))

    # 2. Direction-shared verbatim-identical overlays (9 segments)
    ref_scn = "SCN-ENDING-CENTRAL"
    segments.append(_make_narr("SCN-ENDING-RODERICH-KILLED", [37], ref_scn, None, ref_scn))
    segments.append(_make_narr("SCN-ENDING-RODERICH-SHARED", [40], ref_scn, None, ref_scn))
    segments.append(_make_narr("SCN-ENDING-LUND-EXPOSED", [41], ref_scn, None, ref_scn))
    segments.append(_make_narr("SCN-ENDING-LUND-RESCUED", [42], ref_scn, None, ref_scn))
    segments.append(_make_narr("SCN-ENDING-LUND-ABANDONED", [43], ref_scn, None, ref_scn))
    segments.append(_make_narr(
        "SCN-ENDING-CH18X-OPEN", [44], ref_scn, {"kind": "flag_set", "field": "GRADO_FLAG_CH18X_OPEN"}, ref_scn
    ))
    segments.append(_make_narr(
        "SCN-ENDING-CH18X-ABSENT", [45], ref_scn, {"kind": "flag_clear", "field": "GRADO_FLAG_CH18X_OPEN"}, ref_scn
    ))
    segments.append(_make_narr(
        "SCN-ENDING-RETREAT-KNOLL", [47], ref_scn, {"kind": "flag_set", "field": "GRADO_STATE_RETREAT_KNOLL"}, ref_scn
    ))
    segments.append(_make_narr(
        "SCN-ENDING-RETREAT-CORMAG", [48], ref_scn, {"kind": "flag_set", "field": "GRADO_STATE_RETREAT_CORMAG"}, ref_scn
    ))

    if len(segments) != 161:
        raise RuntimeError(f"expected 161 M8 segments, built {len(segments)}")
    return segments


def emit_m8_catalog_segments(
    segments: list[dict[str, Any]],
    repo_root: pathlib.Path = REPO_ROOT,
) -> dict[str, int]:
    tdir = repo_root / "examples/restoration-of-grado/text"

    def load_cps(loc: str, style: str) -> set[int]:
        raw = (repo_root / f"graphics/fonts/grado/{loc}.{style}.codepoints.u32le").read_bytes()
        return set(struct.unpack(f"<{len(raw) // 4}I", raw))

    cps = {(l, st): load_cps(l, st) for l in ("ja", "zh-Hans") for st in ("system", "talk")}
    missing = []
    for seg in segments:
        styles = ("system", "talk") if seg["renderer"] == "box_dialogue_192" else ("talk",)
        for loc in ("ja", "zh-Hans"):
            for ch in re.sub(r"\[[^\]]+\]", "", seg[loc]):
                if ord(ch) >= 0x80:
                    for st in styles:
                        if ord(ch) not in cps[(loc, st)]:
                            missing.append((seg["segment_id"], loc, st, ch, f"U+{ord(ch):04X}"))
    if missing:
        raise RuntimeError(f"M8 missing CJK glyphs ({len(missing)}): {missing[:15]}")

    bpath = tdir / "bindings.json"
    bdoc = json.loads(bpath.read_text(encoding="utf-8"))
    cats = {
        loc: json.loads((tdir / f"catalog.{loc}.json").read_text(encoding="utf-8"))
        for loc in ("en", "ja", "zh-Hans")
    }

    retired_entries = bdoc.get("retired_identities", [])
    retired_seg_ids = {r["segment_id"] for r in retired_entries}
    retired_ids = {int(r["msg_id"], 16) for r in retired_entries}
    retired_conflicts = sorted({s["segment_id"] for s in segments if s["segment_id"] in retired_seg_ids})
    if retired_conflicts:
        raise ValueError(f"refusing to regenerate retired M8 segment(s): {', '.join(retired_conflicts)}")

    existing_by_id = {s["segment_id"]: s for s in bdoc["segments"]}
    used_ids = {int(k, 16) for k in bdoc.get("required_slots", {})} | {
        int(s["msg_id"], 16) for s in bdoc["segments"]
    }
    max_used = max(used_ids, default=0)
    next_id = max(int(bdoc.get("target_count", 1)), max_used + 1)
    added = 0

    for seg in segments:
        seg_id = seg["segment_id"]
        for loc in ("en", "ja", "zh-Hans"):
            cats[loc]["strings"][seg_id] = seg[loc]
        if seg_id in existing_by_id:
            cur = existing_by_id[seg_id]
            cur["kind"] = seg["kind"]
            cur["chapter"] = seg["chapter"]
            cur["renderer"] = seg["renderer"]
            cur["continuations"] = 0
            cur["condition"] = seg["condition"]
            cur["speakers"] = list(seg["speakers"])
            cur["source_ref"] = seg["source_ref"]
            cur["lqa_status"] = seg["lqa_status"]
            continue
        while next_id in used_ids or next_id in retired_ids:
            next_id += 1
        mid = f"0x{next_id:04X}"
        used_ids.add(next_id)
        next_id += 1
        bdoc["segments"].append({
            "segment_id": seg_id,
            "kind": seg["kind"],
            "chapter": seg["chapter"],
            "msg_id": mid,
            "macro": "GRADO_MSG_" + seg_id.replace("-", "_"),
            "renderer": seg["renderer"],
            "continuations": 0,
            "condition": seg["condition"],
            "speakers": list(seg["speakers"]),
            "source_ref": seg["source_ref"],
            "lqa_status": seg["lqa_status"],
        })
        added += 1

    bdoc["target_count"] = next_id
    bpath.write_text(json.dumps(bdoc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for loc, cdoc in cats.items():
        cdoc["segment_count"] = len(cdoc["strings"])
        (tdir / f"catalog.{loc}.json").write_text(
            json.dumps(cdoc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    # Regenerate release text providers deterministically via text/adapter.py
    spec = importlib.util.spec_from_file_location("grado_text_adapter", tdir / "adapter.py")
    assert spec is not None and spec.loader is not None
    adapter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(adapter)
    adapter.emit_grado_release_providers(tdir, repo_root=repo_root)

    return {"added": added, "total_segments": len(bdoc["segments"]), "target_count": next_id}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Import Restoration of Grado M8 trilingual National Endings.")
    ap.add_argument("--en-md", type=pathlib.Path, required=True)
    ap.add_argument("--ja-md", type=pathlib.Path, required=True)
    ap.add_argument("--zh-md", type=pathlib.Path, required=True)
    args = ap.parse_args(argv)
    segs = build_m8_segments(args.en_md, args.ja_md, args.zh_md, REPO_ROOT)
    res = emit_m8_catalog_segments(segs, REPO_ROOT)
    print(f"OK: emitted M8 national endings ({len(segs)} segments): {res}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
