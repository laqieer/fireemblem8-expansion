#!/usr/bin/env python3
"""Deterministic FEHRR-first + FEBuilderGBA CJK font builder & verifier for Restoration of Grado (#326).

Reuses scripts.fonttools.cjk's existing FEHRR source priority, FEBuilderGBA
schema-v1 batch CLI protocol, 2bpp engine tile packing, and packed resource
index without introducing any second source-priority policy or mutating the
unselected framework default fonts under graphics/fonts/cjk/.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Sequence, Set, Tuple

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.fonttools.cjk.inventory import (
    CjkFontError,
    FONT_SOURCES,
    LICENSE_SOURCE,
    LOCALES,
    STYLES,
    scalar_text,
    sha256_bytes,
)
from scripts.fonttools.cjk.package import (
    FEHRR_LOCALES,
    FEHRR_PRIORITY_POLICY,
    FEHRR_REPOSITORY,
    FEHRR_SOURCE_STYLES,
    PackageReader,
    _collect_fehrr_sources,
    _job_contract,
    _pack_engine_tile,
    _parse_slots,
    _read_png_indices,
    _tree_sha256,
    _validate_fehrr_lock_provenance,
    compact_asset_filenames,
    is_inverted_system_in_talk_tile,
    is_inverted_talk_in_system_tile,
    is_misaligned_cjk_dash_tile,
    unpack_engine_tile,
)
from scripts.fonttools.cjk.resource_index import (
    ResourceIndexError,
    decode_index,
    encode_like_index,
    json_bytes,
    read_index_bytes,
)

GRADO_FONT_META_ROOT = Path("examples/restoration-of-grado/fonts")
GRADO_FONT_ASSET_ROOT = Path("graphics/fonts/grado")
DESIGN_REPOSITORY = "https://github.com/laqieer/Restoration_of_Grado-Design"
FEBUILDER_REPOSITORY = "https://github.com/laqieer/FEBuilderGBA"

_EDITORIAL_CUE_RE = re.compile(r"<(?:换行|分页|停顿)>")
_EDITORIAL_TAG_RE = re.compile(r"＜[^＞\r\n]+＞|〔[^〕\r\n]+〕|（旁白）")
_LEADING_NARRATION_RE = re.compile(r"^(?:〔[^〕\r\n]+〕\s*)*（旁白）")
_CONTROL_TOKEN_RE = re.compile(r"\[[^\[\]\r\n]+\]")
_STYLE_FONT_SIZE: Mapping[str, int] = {"system": 12, "talk": 11}
_STYLE_FEBUILDER: Mapping[str, str] = {"system": "item", "talk": "text"}
_ROM_BUDGET_BYTES = 32 * 1024 * 1024
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
# Player-visible terminology sections in TERMINOLOGY_AND_NAMING.md (excludes §7/§8 internal/tech tables).
_PLAYER_TERMINOLOGY_SECTIONS = frozenset((2, 3, 4, 5, 6, 9))
# ZH scene-block field prefixes that delimit sections inside fenced script blocks.
_ZH_METADATA_PREFIXES = (
    "场景 ID：",
    "触发条件：",
    "前置旗标：",
    "参与角色：",
    "镜头／单位动作：",
    "BGM／音效：",
    "事件效果：",
    "设置／清除旗标：",
    "剧情跳过时必须执行：",
    "后续引用：",
)


def _verify_clean_git_checkout(repo_dir: Path, label: str) -> str:
    """Return HEAD SHA of repo_dir and fail closed if not a clean git checkout."""
    try:
        commit = subprocess.check_output(
            ["git", "-C", str(repo_dir), "rev-parse", "HEAD"],
            text=True,
            stderr=subprocess.PIPE,
        ).strip()
        status = subprocess.check_output(
            ["git", "-C", str(repo_dir), "status", "--porcelain"],
            text=True,
            stderr=subprocess.PIPE,
        ).strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise CjkFontError(f"{label} ({repo_dir}): failed to inspect git checkout: {exc}") from exc
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise CjkFontError(f"{label} ({repo_dir}): unexpected HEAD SHA {commit!r}")
    if status:
        raise CjkFontError(f"{label} ({repo_dir}): git checkout has uncommitted changes")
    return commit


def _non_ascii_glyphs(text: str) -> Set[int]:
    """Extract preserved, non-whitespace, rendering non-ASCII Unicode scalars without NFC folding."""
    text = _CONTROL_TOKEN_RE.sub("", _EDITORIAL_TAG_RE.sub("", _EDITORIAL_CUE_RE.sub("", text)))
    scalars: Set[int] = set()
    for ch in text:
        cp = ord(ch)
        if cp <= 0x7F:
            continue
        if ch.isspace():
            continue
        if unicodedata.category(ch) in {"Cc", "Cf", "Cs"}:
            continue
        scalars.add(cp)
    return scalars


def _extract_chapter_title_from_heading(line: str) -> str:
    """Extract player-visible chapter title text from '# CH-xx ...' / '# 終章 - ...' headings."""
    m = re.match(r"^#\s+(?:CH-?\d+X?|終章|终章)\s*(?:[-—–:：]\s*|\s+)(.+?)\s*$", line)
    return m.group(1) if m else ""


def _extract_design_corpus(
    design_root: Path,
    *,
    bindings_root: Path | None = None,
) -> Tuple[Dict[str, Dict[str, Set[int]]], Dict[str, Any]]:
    """Extract player-visible JA and ZH-Hans glyphs from all 594 merged Grado manuscripts."""
    design_root = design_root.resolve()
    scripts_dir = design_root / "docs/05_scripts"
    ja_dir = scripts_dir / "locales/ja"
    zh_chapters_dir = scripts_dir / "chapters"
    zh_supports_dir = scripts_dir / "supports"
    zh_endings_path = scripts_dir / "ENDING_SCRIPTS.md"
    ui_path = scripts_dir / "locales/EARLY_UI_TEXT.md"
    term_path = design_root / "docs/01_reference/TERMINOLOGY_AND_NAMING.md"
    for req_dir in (scripts_dir, ja_dir, zh_chapters_dir, zh_supports_dir):
        if not req_dir.is_dir():
            raise CjkFontError(f"{design_root}: missing required directory {req_dir.relative_to(design_root)}")
    for req_file in (zh_endings_path, ui_path, term_path):
        if not req_file.is_file():
            raise CjkFontError(f"{design_root}: missing required file {req_file.relative_to(design_root)}")

    commit = _verify_clean_git_checkout(design_root, "Restoration_of_Grado-Design")

    sets: Dict[str, Dict[str, Set[int]]] = {
        loc: {style: set() for style in STYLES} for loc in LOCALES
    }
    file_counts = {"ja_files": 0, "zh_files": 0, "ui_rows": 0}

    # 1. All localized Japanese manuscripts (chapters, supports, endings).
    ja_paths = sorted(ja_dir.rglob("*.md"))
    if not ja_paths:
        raise CjkFontError(f"{ja_dir}: found zero Japanese manuscript files")
    for path in ja_paths:
        file_counts["ja_files"] += 1
        is_ending_doc = path.name.startswith("ENDING_")
        in_code_block = False
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped.startswith("```"):
                in_code_block = not in_code_block
                continue
            if in_code_block:
                if stripped.startswith("＜系统＞") or stripped.startswith("＜システム＞"):
                    body = _EDITORIAL_TAG_RE.sub("", stripped)
                    g = _non_ascii_glyphs(body)
                    sets["ja"]["talk"].update(g)
                    sets["ja"]["system"].update(g)
                elif _LEADING_NARRATION_RE.match(stripped):
                    # Box/narration lines premeasure in inherited System font (box_dialogue_192).
                    body = _LEADING_NARRATION_RE.sub("", stripped, count=1)
                    ng = _non_ascii_glyphs(body)
                    sets["ja"]["talk"].update(ng)
                    sets["ja"]["system"].update(ng)
                elif "：" in stripped:
                    body = stripped.split("：", 1)[1]
                    dg = _non_ascii_glyphs(body)
                    sets["ja"]["talk"].update(dg)
                    if is_ending_doc:
                        sets["ja"]["system"].update(dg)
                elif "（旁白）" in stripped:
                    body = stripped.split("（旁白）", 1)[1]
                    ng = _non_ascii_glyphs(body)
                    sets["ja"]["talk"].update(ng)
                    sets["ja"]["system"].update(ng)
                elif is_ending_doc and stripped and not stripped.startswith(("〔", "[", "#")):
                    eg = _non_ascii_glyphs(stripped)
                    sets["ja"]["system"].update(eg)
                    sets["ja"]["talk"].update(eg)
                continue

            # Outside code blocks: chapter title headings, choice/preview tables, common closing lines.
            title_text = _extract_chapter_title_from_heading(stripped)
            if title_text:
                tg = _non_ascii_glyphs(title_text)
                sets["ja"]["system"].update(tg)
                sets["ja"]["talk"].update(tg)
                continue
            if stripped.startswith("Common closing text:"):
                body = stripped.split(":", 1)[1]
                cg = _non_ascii_glyphs(body)
                sets["ja"]["talk"].update(cg)
                sets["ja"]["system"].update(cg)
                continue
            if stripped.startswith("Confirmation buttons:"):
                body = stripped.split(":", 1)[1]
                cg = _non_ascii_glyphs(body)
                sets["ja"]["system"].update(cg)
                sets["ja"]["talk"].update(cg)
                continue
            if stripped.startswith("|") and not stripped.startswith("|---") and "SCN-" not in stripped:
                cols = [c.strip() for c in stripped.strip("|").split("|")]
                if len(cols) >= 3 and (
                    any(c.startswith("`") for c in cols[:2])
                    or re.fullmatch(r"`?(?:CENTRAL|AUTONOMY|FOREIGN|RECKONING|[A-Z0-9_-]{3,})`?", cols[0])
                ):
                    for col in cols[1:]:
                        cg = _non_ascii_glyphs(col)
                        sets["ja"]["system"].update(cg)
                        sets["ja"]["talk"].update(cg)

    # 2. All authoritative Simplified Chinese manuscripts (chapters, supports, endings).
    zh_chapter_paths = sorted(zh_chapters_dir.glob("*.md"))
    zh_support_paths = sorted(zh_supports_dir.glob("SUPPORT_*.md"))
    if not zh_chapter_paths or not zh_support_paths:
        raise CjkFontError(f"{scripts_dir}: missing Chinese chapter or support scripts")
    zh_paths = zh_chapter_paths + zh_support_paths + [zh_endings_path]
    for path in zh_paths:
        file_counts["zh_files"] += 1
        is_ending_doc = path == zh_endings_path
        in_code_block = False
        section = ""  # "", "dialogue", "choice"
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped.startswith("```"):
                in_code_block = not in_code_block
                section = ""
                continue
            if not in_code_block:
                title_text = _extract_chapter_title_from_heading(stripped)
                if title_text:
                    tg = _non_ascii_glyphs(title_text)
                    sets["zh-Hans"]["system"].update(tg)
                    sets["zh-Hans"]["talk"].update(tg)
                    continue
                if stripped.startswith("|") and not stripped.startswith("|---"):
                    cols = [c.strip() for c in stripped.strip("|").split("|")]
                    if len(cols) >= 3 and re.match(r"^`?(?:CHOICE|OPT|STATE|DIR)-", cols[0]):
                        for col in cols[1:]:
                            cg = _non_ascii_glyphs(col)
                            sets["zh-Hans"]["system"].update(cg)
                            sets["zh-Hans"]["talk"].update(cg)
                continue

            # Track exact section inside ZH fenced blocks so scene metadata never leaks into fonts.
            if stripped.startswith("对白："):
                section = "dialogue"
                rest = stripped.split("：", 1)[1].strip()
                if rest and rest != "无":
                    rg = _non_ascii_glyphs(rest)
                    sets["zh-Hans"]["talk"].update(rg)
                    if is_ending_doc:
                        sets["zh-Hans"]["system"].update(rg)
                continue
            if stripped.startswith("选项与分支："):
                section = "choice"
                continue
            if any(stripped.startswith(pref) for pref in _ZH_METADATA_PREFIXES):
                section = ""
                continue

            if section == "dialogue":
                if stripped.startswith("＜系统＞"):
                    body = _EDITORIAL_TAG_RE.sub("", stripped)
                    g = _non_ascii_glyphs(body)
                    sets["zh-Hans"]["talk"].update(g)
                    sets["zh-Hans"]["system"].update(g)
                elif stripped.startswith("·"):
                    # In-dialogue ＜选择＞ bullet ('· 生擒 → 设:...') — capture player-visible label before '→'.
                    label = stripped[1:].strip().split("→", 1)[0].strip()
                    label = re.sub(r"（默认）", "", label)
                    lg = _non_ascii_glyphs(label)
                    sets["zh-Hans"]["system"].update(lg)
                    sets["zh-Hans"]["talk"].update(lg)
                elif stripped.startswith("＜确认前"):
                    # e.g. ＜确认前＞·全面接受：「...」 or ＜确认前·label＞...
                    if "：「" in stripped:
                        head, body = stripped.split("：「", 1)
                        label = re.sub(r"^＜确认前[^＞]*＞[·\s]*", "", head)
                        lg = _non_ascii_glyphs(label)
                        bg = _non_ascii_glyphs(body)
                        sets["zh-Hans"]["system"].update(lg | bg)
                        sets["zh-Hans"]["talk"].update(lg | bg)
                    else:
                        sg = _non_ascii_glyphs(stripped)
                        sets["zh-Hans"]["system"].update(sg)
                        sets["zh-Hans"]["talk"].update(sg)
                elif _LEADING_NARRATION_RE.match(stripped):
                    body = _LEADING_NARRATION_RE.sub("", stripped, count=1)
                    ng = _non_ascii_glyphs(body)
                    sets["zh-Hans"]["talk"].update(ng)
                    sets["zh-Hans"]["system"].update(ng)
                elif "：" in stripped:
                    body = stripped.split("：", 1)[1]
                    dg = _non_ascii_glyphs(body)
                    sets["zh-Hans"]["talk"].update(dg)
                    if is_ending_doc:
                        sets["zh-Hans"]["system"].update(dg)
                elif "（旁白）" in stripped:
                    body = stripped.split("（旁白）", 1)[1]
                    ng = _non_ascii_glyphs(body)
                    sets["zh-Hans"]["talk"].update(ng)
                    sets["zh-Hans"]["system"].update(ng)
            elif section == "choice":
                if stripped.startswith("·"):
                    # '· <choice label> → 设:...' — only the player-visible label before '→'!
                    label = stripped[1:].strip().split("→", 1)[0].strip()
                    label = re.sub(r"（默认）", "", label)
                    lg = _non_ascii_glyphs(label)
                    sets["zh-Hans"]["system"].update(lg)
                    sets["zh-Hans"]["talk"].update(lg)
                elif stripped.startswith("＜复确认"):
                    # '＜复确认＞是/否（...）'
                    body = _EDITORIAL_TAG_RE.sub("", stripped).split("（", 1)[0]
                    cg = _non_ascii_glyphs(body)
                    sets["zh-Hans"]["system"].update(cg)
                    sets["zh-Hans"]["talk"].update(cg)
                elif "「" in stripped:
                    # ＜确认前＞·<label>：「<preview>」 or 〔逆档预告:...〕「<warning>」 or ＜通用尾句＞「...」
                    if stripped.startswith("＜确认前"):
                        head = stripped.split("：「", 1)[0]
                        label = re.sub(r"^＜确认前[^＞]*＞[·\s]*", "", head)
                        lg = _non_ascii_glyphs(label)
                        sets["zh-Hans"]["system"].update(lg)
                        sets["zh-Hans"]["talk"].update(lg)
                    for quoted in re.findall(r"「([^」]+)」", stripped):
                        qg = _non_ascii_glyphs(quoted)
                        sets["zh-Hans"]["system"].update(qg)
                        sets["zh-Hans"]["talk"].update(qg)

    # 3. Short UI table (EARLY_UI_TEXT.md: titles, character names, objectives, notices).
    for line in ui_path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|") or line.startswith("|---"):
            continue
        cols = [c.strip() for c in line.strip("|").split("|")]
        if len(cols) >= 5 and cols[0].startswith("`"):
            file_counts["ui_rows"] += 1
            zh_g = _non_ascii_glyphs(cols[2])
            ja_g = _non_ascii_glyphs(cols[4])
            sets["zh-Hans"]["system"].update(zh_g)
            sets["zh-Hans"]["talk"].update(zh_g)
            sets["ja"]["system"].update(ja_g)
            sets["ja"]["talk"].update(ja_g)
    if file_counts["ui_rows"] == 0:
        raise CjkFontError(f"{ui_path}: parsed zero short-UI rows")

    # 4. Player-facing terminology from TERMINOLOGY_AND_NAMING.md (§2–§6, §9; zh-Hans only).
    cur_section = 0
    for line in term_path.read_text(encoding="utf-8").splitlines():
        sec_m = re.match(r"^##\s+(\d+)\.", line)
        if sec_m:
            cur_section = int(sec_m.group(1))
            continue
        if cur_section not in _PLAYER_TERMINOLOGY_SECTIONS:
            continue
        if not line.startswith("|") or line.startswith("|---"):
            continue
        cols = [c.strip() for c in line.strip("|").split("|")]
        if len(cols) < 2:
            continue
        # Skip markdown table header rows.
        if cols[0] in ("ID", "术语", "名称", "中文", "标准中文", "章节 ID", "类别", "角色 ID"):
            continue
        # Tables with ID column put zh-Hans in col 1; un-ID'd tables (§2, §5, §6) put zh-Hans in col 0.
        zh_cell = cols[1] if re.search(r"[A-Z]+-[A-Z0-9-]+", cols[0]) else cols[0]
        zh_g = _non_ascii_glyphs(zh_cell)
        sets["zh-Hans"]["system"].update(zh_g)
        sets["zh-Hans"]["talk"].update(zh_g)

    # 5. Selected project narrative bindings (examples/restoration-of-grado/text/) by exact #375 renderer role.
    if bindings_root is not None:
        text_dir = bindings_root / "examples/restoration-of-grado/text"
        bindings_path = text_dir / "bindings.json"
        if bindings_path.is_file():
            b_doc = json.loads(bindings_path.read_text(encoding="utf-8"))
            rend_by_seg = {
                seg["segment_id"]: seg["renderer"]
                for seg in b_doc.get("segments", ())
                if isinstance(seg, dict) and "segment_id" in seg and "renderer" in seg
            }
            for loc in LOCALES:
                cat_path = text_dir / f"catalog.{loc}.json"
                if not cat_path.is_file():
                    continue
                c_doc = json.loads(cat_path.read_text(encoding="utf-8"))
                for seg_id, payload in c_doc.get("strings", {}).items():
                    if not isinstance(payload, str):
                        continue
                    stripped_ctrl = re.sub(r"\[[^\[\]\r\n]+\]", "", payload)
                    glyphs = _non_ascii_glyphs(stripped_ctrl)
                    rend = rend_by_seg.get(seg_id, "talk_dialogue_240")
                    if rend == "box_dialogue_192":
                        sets[loc]["system"].update(glyphs)
                        sets[loc]["talk"].update(glyphs)
                    elif rend in ("character_name_40", "goal_window_64", "system_default_240"):
                        sets[loc]["system"].update(glyphs)
                    else:
                        sets[loc]["talk"].update(glyphs)

    meta = {
        "repository": DESIGN_REPOSITORY,
        "commit": commit,
        **file_counts,
    }
    return sets, meta


def _extract_extra_catalogs(catalog_dir: Path | None) -> Dict[str, Dict[str, Set[int]]]:
    sets: Dict[str, Dict[str, Set[int]]] = {
        loc: {style: set() for style in STYLES} for loc in LOCALES
    }
    if catalog_dir is None:
        return sets
    if not catalog_dir.is_dir():
        raise CjkFontError(f"--extra-catalog-dir does not exist: {catalog_dir}")
    bindings_path = catalog_dir / "bindings.json"
    if not bindings_path.is_file():
        raise CjkFontError(f"--extra-catalog-dir missing bindings.json: {bindings_path}")
    seg_styles: Dict[str, str] = {}
    bindings = json.loads(bindings_path.read_text(encoding="utf-8"))
    for seg in bindings.get("segments", ()):
        r = seg.get("renderer", "")
        seg_styles[seg["segment_id"]] = (
            "system" if r in ("system_default_240", "goal_window_64", "character_name_40") else "talk"
        )
    for loc in LOCALES:
        cpath = catalog_dir / f"catalog.{loc}.json"
        if not cpath.is_file():
            raise CjkFontError(f"--extra-catalog-dir missing {cpath.name}")
        doc = json.loads(cpath.read_text(encoding="utf-8"))
        for seg_id, text in doc.get("strings", {}).items():
            g = _non_ascii_glyphs(text)
            st = seg_styles.get(seg_id, "talk")
            sets[loc][st].update(g)
            if st == "system":
                sets[loc]["talk"].update(g)
    return sets


def _load_framework_baseline_corpora(repo_root: Path) -> Dict[str, Dict[str, Set[int]]]:
    sets: Dict[str, Dict[str, Set[int]]] = {
        loc: {style: set() for style in STYLES} for loc in LOCALES
    }
    for loc in LOCALES:
        for style in STYLES:
            cpath = repo_root / f"fonts/cjk/corpora/{loc}.{style}.txt"
            raw = cpath.read_text(encoding="utf-8")
            sets[loc][style] = {ord(ch) for ch in raw if ord(ch) > 0x7F}
    return sets


def _build_febuilder_manifest(
    repo_root: Path,
    fallback_corpora_bytes: Mapping[str, bytes],
) -> Dict[str, Any]:
    """Emit a FEBuilderGBA schema-v1 manifest strictly for FEHRR-missing fallback glyphs."""
    jobs = []
    for loc in LOCALES:
        font_src = FONT_SOURCES[loc]
        # Verify pinned upstream Noto OTF and license file hashes before referencing.
        font_path = repo_root / font_src["path"]
        if not font_path.is_file() or sha256_bytes(font_path.read_bytes()) != font_src["sha256"]:
            raise CjkFontError(f"{font_path}: pinned upstream Noto font missing or modified")
        lic_path = repo_root / LICENSE_SOURCE["path"]
        if not lic_path.is_file() or sha256_bytes(lic_path.read_bytes()) != LICENSE_SOURCE["sha256"]:
            raise CjkFontError(f"{lic_path}: pinned OFL-1.1 license missing or modified")
        for style in STYLES:
            job_id = f"{loc}-{style}"
            cdata = fallback_corpora_bytes.get(job_id, b"")
            if not cdata:
                continue
            jobs.append({
                "corpus": {
                    "path": f"fallback-corpora/{loc}.{style}.txt",
                    "sha256": sha256_bytes(cdata),
                },
                "font": {
                    "byteLength": font_src["byte_length"],
                    "family": font_src["family"],
                    "path": f"upstream/{Path(font_src['path']).name}",
                    "sha256": font_src["sha256"],
                    "size": _STYLE_FONT_SIZE[style],
                    "sourceUrl": font_src["source_url"],
                    "version": font_src["version"],
                },
                "format": "main-16x16",
                "id": job_id,
                "license": {
                    "licenseFile": f"licenses/{Path(LICENSE_SOURCE['path']).name}",
                    "licenseId": LICENSE_SOURCE["license_id"],
                    "sha256": LICENSE_SOURCE["sha256"],
                    "sourceUrl": LICENSE_SOURCE["source_url"],
                },
                "locale": loc,
                "mapping": {
                    "mode": "range",
                    "mojiEnd": 65535,
                    "mojiStart": 32768,
                    "unicodeEnd": "U+10FFFF",
                    "unicodeStart": "U+0080",
                },
                "scalarRanges": [],
                "styles": [_STYLE_FEBUILDER[style]],
                "verticalOffset": 0,
            })
    return {
        "jobs": jobs,
        "schemaVersion": 1,
    }


def _run_febuilder_gates(
    *,
    repo_root: Path,
    manifest_bytes: bytes,
    fallback_corpora_bytes: Mapping[str, bytes],
    dotnet_bin: Path,
    febuilder_dll: Path,
    febuilder_repo_dir: Path,
) -> Tuple[Dict[str, Dict[int, Tuple[int, bytes]]], Dict[str, Any], Dict[str, Any]]:
    """Run all 4 real FEBuilderGBA.CLI schema-v1 gates (dry-run, generate, validate, roundtrip)."""
    env = dict(os.environ, DOTNET_SYSTEM_GLOBALIZATION_INVARIANT="1")
    dotnet_version = subprocess.check_output(
        [str(dotnet_bin), "--version"], env=env, text=True
    ).strip()
    febuilder_commit = _verify_clean_git_checkout(febuilder_repo_dir, "FEBuilderGBA")

    with tempfile.TemporaryDirectory(prefix="grado-febuilder-") as tmp:
        stage = Path(tmp)
        work = stage / "manifest_root"
        (work / "fallback-corpora").mkdir(parents=True)
        (work / "upstream").mkdir(parents=True)
        (work / "licenses").mkdir(parents=True)
        for loc in LOCALES:
            src_f = repo_root / FONT_SOURCES[loc]["path"]
            shutil.copy2(src_f, work / "upstream" / src_f.name)
        src_l = repo_root / LICENSE_SOURCE["path"]
        shutil.copy2(src_l, work / "licenses" / src_l.name)
        for job_id, data in fallback_corpora_bytes.items():
            if not data:
                continue
            loc, style = job_id.rsplit("-", 1)
            (work / "fallback-corpora" / f"{loc}.{style}.txt").write_bytes(data)
        manifest_path = work / "febuilder-manifest.json"
        manifest_path.write_bytes(manifest_bytes)

        out_dir = stage / "pkg"
        gate_reports: Dict[str, Dict[str, Any]] = {}
        gen_report_path = stage / "report-generate.json"
        gen_report_bytes = b""
        for mode in ("dry-run", "generate", "validate", "roundtrip"):
            rep_path = (
                gen_report_path
                if mode in ("generate", "validate", "roundtrip")
                else stage / f"report-{mode}.json"
            )
            proc = subprocess.run(
                [
                    str(dotnet_bin), str(febuilder_dll),
                    "--build-font-library",
                    "--manifest", str(manifest_path),
                    "--out", str(out_dir),
                    "--mode", mode,
                    "--report", str(rep_path),
                ],
                env=env, capture_output=True, text=True, timeout=300,
            )
            if proc.returncode != 0:
                raise CjkFontError(
                    f"FEBuilderGBA.CLI --mode {mode} failed (rc={proc.returncode}):\n"
                    + proc.stdout + proc.stderr
                )
            if mode in ("dry-run", "generate"):
                rdata = rep_path.read_bytes()
                if mode == "generate":
                    gen_report_bytes = rdata
                doc = json.loads(rdata.decode("utf-8"))
            else:
                # validate/roundtrip read --report (generate report) as input and emit JSON report on stdout.
                json_line = next(
                    (ln for ln in proc.stdout.splitlines() if ln.strip().startswith("{")),
                    "",
                )
                if not json_line:
                    raise CjkFontError(f"FEBuilderGBA.CLI --mode {mode} emitted no JSON report")
                doc = json.loads(json_line)
            if doc.get("schemaVersion") != 1 or doc.get("mode") != mode or doc.get("outcomes"):
                raise CjkFontError(f"FEBuilderGBA.CLI --mode {mode} report invalid: {doc}")
            row_count = sum(int(j.get("scalarCount", 0)) for j in doc.get("jobs", ()))
            gate_reports[mode.replace("-", "_")] = {
                "full_tree_sha256": doc.get("fullTreeSha256", ""),
                "job_count": len(doc.get("jobs", ())),
                "manifest_sha256": doc.get("manifestSha256", ""),
                "mode": mode,
                "oracle": doc.get("oracle", ""),
                "outcomes": list(doc.get("outcomes", ())),
                "payload_tree_sha256": doc.get("payloadTreeSha256", ""),
                "row_count": row_count,
            }

        # Decode verified FEBuilder fallback glyph payloads using existing PackageReader & 2bpp packer.
        febuilder_payloads: Dict[str, Dict[int, Tuple[int, bytes]]] = {}
        gen_doc = json.loads(gen_report_bytes.decode("utf-8"))
        with PackageReader(out_dir) as pkg:
            pkg_names = set(pkg.names())
            if _tree_sha256(pkg, pkg_names) != gen_doc.get("fullTreeSha256"):
                raise CjkFontError("FEBuilder package fullTreeSha256 mismatch")
            if _tree_sha256(pkg, pkg_names - {"package-report.json"}) != gen_doc.get("payloadTreeSha256"):
                raise CjkFontError("FEBuilder package payloadTreeSha256 mismatch")
            for job in json.loads(manifest_bytes.decode("utf-8"))["jobs"]:
                job_id = job["id"]
                locale, runtime_style, package_style = _job_contract(job)
                rows = _parse_slots(pkg.read(f"{job_id}/slots.tsv"), job_id)
                prefix = f"{locale}.{runtime_style}"
                per_scalar: Dict[int, Tuple[int, bytes]] = {}
                for row in rows:
                    if row["style"] != package_style:
                        raise CjkFontError(f"{job_id}: unexpected style {row['style']!r}")
                    png = pkg.read(f"{job_id}/{row['filename']}")
                    if sha256_bytes(png) != row["png_sha256"]:
                        raise CjkFontError(f"{job_id}/{row['filename']}: PNG SHA-256 mismatch")
                    packed = _pack_engine_tile(_read_png_indices(png))
                    if sha256_bytes(packed) != row["packed_sha256"]:
                        raise CjkFontError(f"{job_id}/{row['filename']}: packed SHA-256 mismatch")
                    if not any(packed):
                        raise CjkFontError(f"{job_id}/{row['filename']}: blank FEBuilder glyph")
                    per_scalar[int(row["scalar"])] = (int(row["width"]), packed)
                febuilder_payloads[prefix] = per_scalar

        gates_doc = {
            "febuilder": {
                "cli_command": "FEBuilderGBA.CLI --build-font-library",
                "commit": febuilder_commit,
                "dotnet_sdk": dotnet_version,
                "repository": FEBUILDER_REPOSITORY,
            },
            "files": {
                "generation_report_sha256": sha256_bytes(gen_report_bytes),
                "manifest_sha256": sha256_bytes(manifest_bytes),
            },
            "gates": gate_reports,
            "result": "all FEBuilder schema-v1 gates exited 0",
            "schema_version": 1,
        }
        return febuilder_payloads, gates_doc, gen_report_bytes


def _verify_independent_febuilder_determinism(
    first_payloads: Mapping[str, Mapping[int, Tuple[int, bytes]]],
    first_gates: Mapping[str, Any],
    first_report_bytes: bytes,
    second_payloads: Mapping[str, Mapping[int, Tuple[int, bytes]]],
    second_gates: Mapping[str, Any],
    second_report_bytes: bytes,
) -> None:
    """Reject any divergence in decoded glyph widths/bitmaps or gate reports across independent generations."""
    if set(first_payloads) != set(second_payloads):
        raise CjkFontError("FEBuilder independent generations produced different job sets")
    for prefix in sorted(first_payloads):
        p1 = first_payloads[prefix]
        p2 = second_payloads[prefix]
        if set(p1) != set(p2):
            raise CjkFontError(
                f"FEBuilder independent generations produced different scalar sets for {prefix}"
            )
        for sc in sorted(p1):
            w1, b1 = p1[sc]
            w2, b2 = p2[sc]
            if w1 != w2 or b1 != b2:
                raise CjkFontError(
                    f"FEBuilder independent generation non-determinism for {prefix} "
                    f"{scalar_text(sc)}: width {w1} vs {w2}"
                )
    if first_report_bytes != second_report_bytes or first_gates != second_gates:
        raise CjkFontError("FEBuilder independent generation reports diverged")


def _assemble_fehrr_first_outputs(
    *,
    repo_root: Path,
    fehrr_lock: Mapping[str, Any],
    fehrr_glyphs: Mapping[str, Mapping[int, Tuple[int, bytes]]],
    manifest_doc: Mapping[str, Any],
    corpora_bytes: Mapping[str, bytes],
    fallback_corpora_bytes: Mapping[str, bytes],
    febuilder_payloads: Mapping[str, Mapping[int, Tuple[int, bytes]]],
    gates_doc: Mapping[str, Any],
    gen_report_bytes: bytes,
    inventory_doc: Mapping[str, Any],
) -> Dict[str, bytes]:
    """Combine FEHRR (priority 1) + FEBuilderGBA (fallback-only) into compact Grado font binaries."""
    fehrr_lock_bytes = encode_like_index(
        dict(fehrr_lock),
        repo_root / GRADO_FONT_META_ROOT / "fehrr-sources.json",
        packed=True,
    )

    outputs: Dict[str, bytes] = {}
    manifest_bytes = json_bytes(manifest_doc)
    gates_bytes = json_bytes(gates_doc)
    inventory_bytes = json_bytes(inventory_doc)

    outputs[(GRADO_FONT_META_ROOT / "febuilder-manifest.json").as_posix()] = manifest_bytes
    outputs[(GRADO_FONT_META_ROOT / "febuilder-gates.json").as_posix()] = gates_bytes
    outputs[(GRADO_FONT_META_ROOT / "febuilder-generation-report.json").as_posix()] = gen_report_bytes
    outputs[(GRADO_FONT_META_ROOT / "inventory.json").as_posix()] = inventory_bytes
    outputs[(GRADO_FONT_META_ROOT / "fehrr-sources.json").as_posix()] = fehrr_lock_bytes
    for job_id, cdata in corpora_bytes.items():
        loc, style = job_id.rsplit("-", 1)
        outputs[(GRADO_FONT_META_ROOT / "corpora" / f"{loc}.{style}.txt").as_posix()] = cdata
    for job_id, fdata in fallback_corpora_bytes.items():
        if not fdata:
            continue
        loc, style = job_id.rsplit("-", 1)
        outputs[(GRADO_FONT_META_ROOT / "fallback-corpora" / f"{loc}.{style}.txt").as_posix()] = fdata

    asset_records: Dict[str, Any] = {}
    profile_bytes = {"ja": 0, "zh-Hans": 0}
    total_payload_bytes = 0
    total_aligned_bytes = 0

    for loc in LOCALES:
        for runtime_style in STYLES:
            job_id = f"{loc}-{runtime_style}"
            package_style = _STYLE_FEBUILDER[runtime_style]
            prefix = f"{loc}.{runtime_style}"
            expected_scalars = tuple(ord(ch) for ch in corpora_bytes[job_id].decode("utf-8"))
            if expected_scalars != tuple(sorted(set(expected_scalars))):
                raise CjkFontError(f"{job_id}: corpus scalars must be sorted and unique")
            fehrr_for_prefix = fehrr_glyphs.get(prefix, {})
            fb_for_prefix = febuilder_payloads.get(prefix, {})

            codepoints = bytearray()
            widths = bytearray()
            bitmaps = bytearray()
            fehrr_count = 0
            fb_count = 0

            for sc in expected_scalars:
                if sc in fehrr_for_prefix:
                    width, packed = fehrr_for_prefix[sc]
                    fehrr_count += 1
                elif sc in fb_for_prefix:
                    width, packed = fb_for_prefix[sc]
                    fb_count += 1
                else:
                    raise CjkFontError(
                        f"{prefix}: missing glyph for {scalar_text(sc)} in both FEHRR and FEBuilder"
                    )
                if not 1 <= width <= 16 or len(packed) != 64:
                    raise CjkFontError(f"{prefix}: invalid metrics for {scalar_text(sc)}")
                codepoints.extend(struct.pack("<I", sc))
                widths.append(width)
                bitmaps.extend(packed)

            fnames = compact_asset_filenames(prefix)
            cp_bytes = bytes(codepoints)
            w_bytes = bytes(widths)
            bm_bytes = bytes(bitmaps)
            for data in (cp_bytes, w_bytes, bm_bytes):
                total_payload_bytes += len(data)
                total_aligned_bytes += (len(data) + 3) & ~3
                profile_bytes[loc] += (len(data) + 3) & ~3

            outputs[(GRADO_FONT_ASSET_ROOT / fnames["codepoints"]).as_posix()] = cp_bytes
            outputs[(GRADO_FONT_ASSET_ROOT / fnames["widths"]).as_posix()] = w_bytes
            outputs[(GRADO_FONT_ASSET_ROOT / fnames["bitmap"]).as_posix()] = bm_bytes

            asset_records[prefix] = {
                "locale": loc,
                "runtime_style": runtime_style,
                "febuilder_job": job_id if fb_count > 0 else None,
                "febuilder_style": package_style,
                "glyph_count": len(expected_scalars),
                "source_priority": {
                    "fehrr_glyph_count": fehrr_count,
                    "febuilder_fallback_glyph_count": fb_count,
                    "source_locale": FEHRR_LOCALES[loc],
                    "source_style": FEHRR_SOURCE_STYLES[runtime_style],
                },
                "bitmap": {
                    "format": "16x16 row-major 2bpp, four pixels per byte, low-bit-first",
                    "stride_bytes": 64,
                    "path": (GRADO_FONT_ASSET_ROOT / fnames["bitmap"]).as_posix(),
                    "byte_count": len(bm_bytes),
                    "sha256": sha256_bytes(bm_bytes),
                },
                "widths": {
                    "format": "uint8 pixel advance array parallel to codepoints",
                    "path": (GRADO_FONT_ASSET_ROOT / fnames["widths"]).as_posix(),
                    "byte_count": len(w_bytes),
                    "sha256": sha256_bytes(w_bytes),
                },
                "codepoints": {
                    "format": "sorted unique uint32le Unicode scalar values",
                    "path": (GRADO_FONT_ASSET_ROOT / fnames["codepoints"]).as_posix(),
                    "byte_count": len(cp_bytes),
                    "sha256": sha256_bytes(cp_bytes),
                },
            }

    tier_counts: Dict[str, int] = {}
    for lock_asset in fehrr_lock.get("assets", {}).values():
        for row in lock_asset.get("glyphs", ()):
            tier = row.get("source_tier", "unknown")
            tier_counts[tier] = tier_counts.get(tier, 0) + 1

    asset_manifest = {
        "schema_version": 2,
        "kind": "grado-project-cjk-font-assets",
        "project": "restoration-of-grado",
        "provider_seam": "FE8_PROJECT_FONT_REPLACEMENTS (src/data/localized_font_data.c -> examples/restoration-of-grado/providers/localized_font_data.c)",
        "latin_path": "inherited unchanged (src/fontgrp-data.c)",
        "sources": {
            "inventory": {
                "path": (GRADO_FONT_META_ROOT / "inventory.json").as_posix(),
                "sha256": sha256_bytes(inventory_bytes),
            },
            "febuilder_manifest": {
                "path": (GRADO_FONT_META_ROOT / "febuilder-manifest.json").as_posix(),
                "sha256": sha256_bytes(manifest_bytes),
            },
            "febuilder_gates": {
                "path": (GRADO_FONT_META_ROOT / "febuilder-gates.json").as_posix(),
                "sha256": sha256_bytes(gates_bytes),
            },
            "febuilder_generation_report": {
                "path": (GRADO_FONT_META_ROOT / "febuilder-generation-report.json").as_posix(),
                "sha256": sha256_bytes(gen_report_bytes),
            },
            "fehrr_priority": {
                "path": (GRADO_FONT_META_ROOT / "fehrr-sources.json").as_posix(),
                "sha256": sha256_bytes(fehrr_lock_bytes),
                "policy": FEHRR_PRIORITY_POLICY,
                "selection_counts": dict(sorted(tier_counts.items())),
            },
        },
        "assets": asset_records,
        "rom_budget": {
            "bytes_per_glyph": 69,
            "rom_limit_bytes": _ROM_BUDGET_BYTES,
            "primary_trilingual_en_ja_zh_bytes": total_aligned_bytes,
            "backup_bilingual_en_ja_bytes": profile_bytes["ja"],
            "backup_bilingual_en_zh_hans_bytes": profile_bytes["zh-Hans"],
            "total_payload_bytes": total_payload_bytes,
            "total_aligned_bytes": total_aligned_bytes,
        },
    }
    outputs[(GRADO_FONT_ASSET_ROOT / "manifest.json").as_posix()] = json_bytes(asset_manifest)
    return outputs


def generate_grado_fonts(
    *,
    repo_root: Path,
    design_root: Path,
    fehrr_root: Path,
    dotnet_bin: Path,
    febuilder_dll: Path,
    febuilder_repo_dir: Path,
    extra_catalog_dir: Path | None = None,
) -> Dict[str, bytes]:
    design_sets, design_meta = _extract_design_corpus(design_root, bindings_root=repo_root)
    extra_sets = _extract_extra_catalogs(extra_catalog_dir)
    base_sets = _load_framework_baseline_corpora(repo_root)

    corpora_bytes: Dict[str, bytes] = {}
    inventory_locales: Dict[str, Any] = {}
    union_all: Set[int] = set()

    for loc in LOCALES:
        style_info: Dict[str, Any] = {}
        loc_union: Set[int] = set()
        for style in STYLES:
            grado_only = design_sets[loc][style] | extra_sets[loc][style]
            combined = sorted(base_sets[loc][style] | grado_only)
            added_beyond_base = sorted(grado_only - base_sets[loc][style])
            text = "".join(chr(cp) for cp in combined)
            cdata = text.encode("utf-8")
            job_id = f"{loc}-{style}"
            corpora_bytes[job_id] = cdata
            loc_union.update(combined)
            union_all.update(combined)
            style_info[style] = {
                "corpus_path": (GRADO_FONT_META_ROOT / "corpora" / f"{loc}.{style}.txt").as_posix(),
                "corpus_sha256": sha256_bytes(cdata),
                "total_glyph_count": len(combined),
                "framework_baseline_count": len(base_sets[loc][style]),
                "grado_corpus_count": len(grado_only),
                "added_beyond_framework_count": len(added_beyond_base),
            }
        inventory_locales[loc] = {
            "union_glyph_count": len(loc_union),
            "styles": style_info,
        }

    # 1. Load FEHRR glyphs FIRST across all 4 (locale, style) slots.
    full_jobs_meta = {
        f"{loc.lower()}-{style}": {
            "id": f"{loc.lower()}-{style}",
            "locale": loc,
            "styles": [_STYLE_FEBUILDER[style]],
            "corpus": {"path": f"corpora/{loc}.{style}.txt"},
        }
        for loc in LOCALES
        for style in STYLES
    }
    full_corpora_parsed = {
        f"{loc.lower()}-{style}": (
            GRADO_FONT_META_ROOT / f"corpora/{loc}.{style}.txt",
            corpora_bytes[f"{loc}-{style}"],
            tuple(ord(ch) for ch in corpora_bytes[f"{loc}-{style}"].decode("utf-8")),
        )
        for loc in LOCALES
        for style in STYLES
    }
    fehrr_lock, fehrr_glyphs = _collect_fehrr_sources(
        repo_root, fehrr_root, full_jobs_meta, full_corpora_parsed
    )

    # 2. Build FEBuilderGBA fallback corpora strictly for glyphs missing from FEHRR.
    fallback_corpora_bytes: Dict[str, bytes] = {}
    for loc in LOCALES:
        for style in STYLES:
            job_id = f"{loc}-{style}"
            lower_id = f"{loc.lower()}-{style}"
            prefix = f"{loc}.{style}"
            full_scalars = full_corpora_parsed[lower_id][2]
            fehrr_for_prefix = fehrr_glyphs.get(prefix, {})
            missing = sorted(sc for sc in full_scalars if sc not in fehrr_for_prefix)
            fallback_corpora_bytes[job_id] = "".join(chr(sc) for sc in missing).encode("utf-8")
            inventory_locales[loc]["styles"][style]["fehrr_glyph_count"] = len(full_scalars) - len(missing)
            inventory_locales[loc]["styles"][style]["febuilder_fallback_count"] = len(missing)

    inventory_doc = {
        "schema_version": 1,
        "kind": "grado-cjk-font-inventory",
        "project": "restoration-of-grado",
        "design_source": design_meta,
        "union_glyph_count": len(union_all),
        "locales": inventory_locales,
    }
    manifest_doc = _build_febuilder_manifest(repo_root, fallback_corpora_bytes)
    manifest_bytes = json_bytes(manifest_doc)

    febuilder_payloads, gates_doc, gen_report_bytes = _run_febuilder_gates(
        repo_root=repo_root,
        manifest_bytes=manifest_bytes,
        fallback_corpora_bytes=fallback_corpora_bytes,
        dotnet_bin=dotnet_bin,
        febuilder_dll=febuilder_dll,
        febuilder_repo_dir=febuilder_repo_dir,
    )

    outputs = _assemble_fehrr_first_outputs(
        repo_root=repo_root,
        fehrr_lock=fehrr_lock,
        fehrr_glyphs=fehrr_glyphs,
        manifest_doc=manifest_doc,
        corpora_bytes=corpora_bytes,
        fallback_corpora_bytes=fallback_corpora_bytes,
        febuilder_payloads=febuilder_payloads,
        gates_doc=gates_doc,
        gen_report_bytes=gen_report_bytes,
        inventory_doc=inventory_doc,
    )
    # Determinism check: re-extract corpus, run a second independent FEBuilder generation,
    # compare decoded fallback payloads, and re-assemble to verify byte-identical outputs.
    repeated_design, _ = _extract_design_corpus(design_root, bindings_root=repo_root)
    repeated_extra = _extract_extra_catalogs(extra_catalog_dir)
    if repeated_design != design_sets or repeated_extra != extra_sets:
        raise CjkFontError("Grado corpus extraction is not deterministic")
    febuilder_payloads_2, gates_doc_2, gen_report_bytes_2 = _run_febuilder_gates(
        repo_root=repo_root,
        manifest_bytes=manifest_bytes,
        fallback_corpora_bytes=fallback_corpora_bytes,
        dotnet_bin=dotnet_bin,
        febuilder_dll=febuilder_dll,
        febuilder_repo_dir=febuilder_repo_dir,
    )
    _verify_independent_febuilder_determinism(
        febuilder_payloads,
        gates_doc,
        gen_report_bytes,
        febuilder_payloads_2,
        gates_doc_2,
        gen_report_bytes_2,
    )
    repeated = _assemble_fehrr_first_outputs(
        repo_root=repo_root,
        fehrr_lock=fehrr_lock,
        fehrr_glyphs=fehrr_glyphs,
        manifest_doc=manifest_doc,
        corpora_bytes=corpora_bytes,
        fallback_corpora_bytes=fallback_corpora_bytes,
        febuilder_payloads=febuilder_payloads_2,
        gates_doc=gates_doc_2,
        gen_report_bytes=gen_report_bytes_2,
        inventory_doc=inventory_doc,
    )
    if outputs != repeated:
        raise CjkFontError("Grado FEHRR-first font build is not deterministic")

    # Remove stale fallback-corpora files for slots that now have 0 FEBuilder fallbacks.
    fb_dir = repo_root / GRADO_FONT_META_ROOT / "fallback-corpora"
    if fb_dir.is_dir():
        for existing in sorted(fb_dir.glob("*.txt")):
            rel_existing = existing.relative_to(repo_root).as_posix()
            if rel_existing not in outputs:
                existing.unlink()

    for rel, data in outputs.items():
        p = repo_root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    return outputs


def check_grado_fonts(repo_root: Path) -> Dict[str, Any]:
    """Offline verification of committed Grado CJK font binaries, manifests, and provenance."""
    repo_root = repo_root.resolve()
    manifest_path = repo_root / GRADO_FONT_ASSET_ROOT / "manifest.json"
    if not manifest_path.is_file():
        raise CjkFontError(f"{manifest_path}: missing Grado font asset manifest")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("kind") != "grado-project-cjk-font-assets" or manifest.get("schema_version") != 2:
        raise CjkFontError(f"{manifest_path}: unsupported schema or kind")

    # 1. Verify all five source metadata files match recorded SHA-256 digests.
    sources = manifest.get("sources")
    if not isinstance(sources, dict):
        raise CjkFontError(f"{manifest_path}: missing sources")
    for key in ("inventory", "febuilder_manifest", "febuilder_gates", "febuilder_generation_report", "fehrr_priority"):
        rec = sources.get(key)
        if not isinstance(rec, dict) or not isinstance(rec.get("path"), str):
            raise CjkFontError(f"{manifest_path}: missing source record {key!r}")
        p = repo_root / rec["path"]
        if not p.is_file():
            raise CjkFontError(f"{p}: referenced metadata file is missing")
        raw = p.read_bytes()
        if sha256_bytes(raw) != rec.get("sha256"):
            raise CjkFontError(f"{p}: SHA-256 drift vs {manifest_path}")

    inventory = json.loads((repo_root / sources["inventory"]["path"]).read_text(encoding="utf-8"))
    fb_manifest = json.loads((repo_root / sources["febuilder_manifest"]["path"]).read_text(encoding="utf-8"))
    gates = json.loads((repo_root / sources["febuilder_gates"]["path"]).read_text(encoding="utf-8"))
    gen_report = json.loads((repo_root / sources["febuilder_generation_report"]["path"]).read_text(encoding="utf-8"))
    try:
        fehrr_lock = decode_index(read_index_bytes(repo_root / sources["fehrr_priority"]["path"]))
    except ResourceIndexError as exc:
        raise CjkFontError(f"packed fehrr-sources.json invalid: {exc}") from exc
    _validate_fehrr_lock_provenance(fehrr_lock)
    if sources["fehrr_priority"].get("policy") != FEHRR_PRIORITY_POLICY:
        raise CjkFontError("manifest fehrr_priority.policy does not match FEHRR_PRIORITY_POLICY")
    if fehrr_lock.get("selection_policy") != FEHRR_PRIORITY_POLICY:
        raise CjkFontError("fehrr-sources.json selection_policy does not match FEHRR_PRIORITY_POLICY")

    # Verify febuilder-generation-report.json matches febuilder-gates.json and index per-scalar fallback rows.
    gen_report_sha = sources["febuilder_generation_report"]["sha256"]
    if gates.get("files", {}).get("generation_report_sha256") != gen_report_sha:
        raise CjkFontError("febuilder-gates.json generation_report_sha256 mismatch")
    if (
        gen_report.get("schemaVersion") != 1
        or gen_report.get("mode") != "generate"
        or gen_report.get("outcomes") != []
        or gen_report.get("manifestSha256") != sources["febuilder_manifest"]["sha256"]
    ):
        raise CjkFontError("febuilder-generation-report.json header/manifest/outcomes invalid")
    gen_rows_by_prefix: Dict[str, Dict[int, Tuple[int, str]]] = {}
    for rep_job in gen_report.get("jobs", ()):
        jid = rep_job.get("id", "")
        loc, style = jid.rsplit("-", 1)
        prefix = f"{loc}.{style}"
        per_sc: Dict[int, Tuple[int, str]] = {}
        for row in rep_job.get("rows", rep_job.get("glyphs", ())):
            sc = int(row["unicodeScalar"]) if "unicodeScalar" in row else int(str(row["scalar"])[2:], 16)
            w = int(row["width"])
            h = str(row["packedSha256"] if "packedSha256" in row else row["packed_sha256"])
            if not _HEX64_RE.fullmatch(h):
                raise CjkFontError(f"febuilder-generation-report.json {prefix}: invalid packed hash for U+{sc:04X}")
            per_sc[sc] = (w, h)
        gen_rows_by_prefix[prefix] = per_sc

    # 2. Verify fb_manifest schema, pinned Noto/OFL hashes, and fallback-corpora files.
    if fb_manifest.get("schemaVersion") != 1 or not isinstance(fb_manifest.get("jobs"), list):
        raise CjkFontError("febuilder-manifest.json schemaVersion or jobs invalid")
    fb_jobs_by_prefix: Dict[str, Dict[str, Any]] = {}
    fb_fallback_scalars: Dict[str, Tuple[int, ...]] = {}
    expected_fb_files: Set[str] = set()
    for job in fb_manifest["jobs"]:
        loc, runtime_style, pkg_style = _job_contract(job)
        prefix = f"{loc}.{runtime_style}"
        if prefix in fb_jobs_by_prefix:
            raise CjkFontError(f"febuilder-manifest.json duplicate job for {prefix}")
        fb_jobs_by_prefix[prefix] = job
        font_src = FONT_SOURCES[loc]
        if job.get("font", {}).get("sha256") != font_src["sha256"]:
            raise CjkFontError(f"febuilder-manifest.json {prefix}: unpinned font sha256")
        if job.get("license", {}).get("sha256") != LICENSE_SOURCE["sha256"]:
            raise CjkFontError(f"febuilder-manifest.json {prefix}: unpinned license sha256")
        fb_rel = (GRADO_FONT_META_ROOT / job["corpus"]["path"]).as_posix()
        fb_path = repo_root / fb_rel
        if not fb_path.is_file():
            raise CjkFontError(f"{fb_path}: referenced fallback corpus is missing")
        fb_raw = fb_path.read_bytes()
        if sha256_bytes(fb_raw) != job["corpus"].get("sha256"):
            raise CjkFontError(f"{fb_path}: fallback corpus SHA-256 drift vs febuilder-manifest.json")
        fb_scalars = tuple(ord(ch) for ch in fb_raw.decode("utf-8"))
        if not fb_scalars or fb_scalars != tuple(sorted(set(fb_scalars))):
            raise CjkFontError(f"{fb_path}: fallback corpus must be non-empty, sorted, and unique")
        fb_fallback_scalars[prefix] = fb_scalars
        expected_fb_files.add(fb_rel)

    fb_dir = repo_root / GRADO_FONT_META_ROOT / "fallback-corpora"
    if fb_dir.is_dir():
        actual_fb_files = {p.relative_to(repo_root).as_posix() for p in fb_dir.glob("*.txt")}
        if actual_fb_files != expected_fb_files:
            raise CjkFontError(
                f"fallback-corpora files {sorted(actual_fb_files)} != manifest {sorted(expected_fb_files)}"
            )

    # 3. Verify all 4 FEBuilder schema-v1 gates passed and match manifest SHA-256,
    #    generation-report tree hashes, job/row counts, and 64-hex digests.
    fb_manifest_sha = sources["febuilder_manifest"]["sha256"]
    fb_gen_report_sha = sources["febuilder_generation_report"]["sha256"]
    expected_total_fb_rows = sum(len(s) for s in fb_fallback_scalars.values())
    if gates.get("schema_version") != 1 or gates.get("result") != "all FEBuilder schema-v1 gates exited 0":
        raise CjkFontError("febuilder-gates.json schema_version or result invalid")
    if gates.get("files", {}).get("manifest_sha256") != fb_manifest_sha:
        raise CjkFontError("febuilder-gates.json manifest_sha256 mismatch")
    if gates.get("files", {}).get("generation_report_sha256") != fb_gen_report_sha:
        raise CjkFontError("febuilder-gates.json generation_report_sha256 mismatch")
    gen_gate = gates.get("gates", {}).get("generate")
    if not isinstance(gen_gate, dict):
        raise CjkFontError("febuilder-gates.json missing generate gate")
    gen_full_sha = gen_gate.get("full_tree_sha256", "")
    gen_payload_sha = gen_gate.get("payload_tree_sha256", "")
    if not _HEX64_RE.fullmatch(gen_full_sha) or not _HEX64_RE.fullmatch(gen_payload_sha):
        raise CjkFontError("febuilder-gates.json generate tree SHA-256 must be valid 64-hex digest")
    if (
        gen_report.get("fullTreeSha256") != gen_full_sha
        or gen_report.get("payloadTreeSha256") != gen_payload_sha
    ):
        raise CjkFontError("febuilder-gates.json generate tree SHA-256 diverged from generation report")
    for rep_job in gen_report.get("jobs", ()):
        jid = rep_job.get("id", "")
        loc, style = jid.rsplit("-", 1)
        prefix = f"{loc}.{style}"
        if prefix not in fb_jobs_by_prefix or rep_job.get("corpusSha256") != fb_jobs_by_prefix[prefix]["corpus"].get("sha256"):
            raise CjkFontError(f"febuilder-generation-report.json {prefix}: corpusSha256 diverged from manifest")
    for mode_key, mode_name in (
        ("dry_run", "dry-run"),
        ("generate", "generate"),
        ("validate", "validate"),
        ("roundtrip", "roundtrip"),
    ):
        g = gates.get("gates", {}).get(mode_key)
        if (
            not isinstance(g, dict)
            or g.get("mode") != mode_name
            or g.get("outcomes") != []
            or g.get("manifest_sha256") != fb_manifest_sha
            or g.get("job_count") != len(fb_manifest["jobs"])
            or g.get("row_count") != expected_total_fb_rows
        ):
            raise CjkFontError(f"febuilder-gates.json gate {mode_key!r} failed or drifted")
        if mode_key != "dry_run" and (
            g.get("full_tree_sha256") != gen_full_sha
            or g.get("payload_tree_sha256") != gen_payload_sha
        ):
            raise CjkFontError(f"febuilder-gates.json {mode_key!r} tree hash diverged from generate")

    # 4. Verify every asset binary, stride, sorted unique valid scalars, widths, non-blank tiles, and FEHRR/FEBuilder partition.
    expected_prefixes = {"ja.system", "ja.talk", "zh-Hans.system", "zh-Hans.talk"}
    assets = manifest.get("assets", {})
    if set(assets) != expected_prefixes:
        raise CjkFontError(f"{manifest_path}: expected assets {sorted(expected_prefixes)}")

    total_payload = 0
    total_aligned = 0
    per_locale_aligned = {"ja": 0, "zh-Hans": 0}
    union_scalars: Set[int] = set()
    for prefix in sorted(expected_prefixes):
        asset = assets[prefix]
        loc, style = prefix.split(".")
        corpus_rec = inventory["locales"][loc]["styles"][style]
        corpus_path = repo_root / corpus_rec["corpus_path"]
        corpus_raw = corpus_path.read_bytes()
        if sha256_bytes(corpus_raw) != corpus_rec["corpus_sha256"]:
            raise CjkFontError(f"{corpus_path}: corpus SHA-256 drift")
        expected_scalars = tuple(ord(ch) for ch in corpus_raw.decode("utf-8"))
        if expected_scalars != tuple(sorted(set(expected_scalars))):
            raise CjkFontError(f"{corpus_path}: corpus scalars must be sorted and unique")
        for sc in expected_scalars:
            if not (0x80 <= sc <= 0x10FFFF) or (0xD800 <= sc <= 0xDFFF) or chr(sc).isspace():
                raise CjkFontError(f"{corpus_path}: invalid scalar {scalar_text(sc)}")
        union_scalars.update(expected_scalars)

        expected_fnames = compact_asset_filenames(prefix)
        for kind_name in ("codepoints", "widths", "bitmap"):
            expected_rel = (GRADO_FONT_ASSET_ROOT / expected_fnames[kind_name]).as_posix()
            if asset[kind_name]["path"] != expected_rel:
                raise CjkFontError(f"{prefix}/{kind_name}: unexpected path {asset[kind_name]['path']!r}")

        cp_bytes = (repo_root / asset["codepoints"]["path"]).read_bytes()
        w_bytes = (repo_root / asset["widths"]["path"]).read_bytes()
        bm_bytes = (repo_root / asset["bitmap"]["path"]).read_bytes()
        for kind_name, data in (("codepoints", cp_bytes), ("widths", w_bytes), ("bitmap", bm_bytes)):
            if len(data) != asset[kind_name]["byte_count"] or sha256_bytes(data) != asset[kind_name]["sha256"]:
                raise CjkFontError(f"{prefix}/{kind_name}: binary size or SHA-256 drift")
            total_payload += len(data)
            aligned = (len(data) + 3) & ~3
            total_aligned += aligned
            per_locale_aligned[loc] += aligned

        n = len(expected_scalars)
        if (
            asset["glyph_count"] != n
            or corpus_rec.get("total_glyph_count") != n
            or len(cp_bytes) != n * 4
            or len(w_bytes) != n
            or len(bm_bytes) != n * 64
        ):
            raise CjkFontError(f"{prefix}: binary lengths or inventory count inconsistent with glyph_count {n}")
        actual_scalars = struct.unpack(f"<{n}I", cp_bytes)
        if actual_scalars != expected_scalars:
            raise CjkFontError(f"{prefix}: codepoints binary differs from corpus")
        if any(not (1 <= w <= 16) for w in w_bytes):
            raise CjkFontError(f"{prefix}: invalid width outside 1..16")
        for i in range(n):
            if not any(bm_bytes[i * 64:(i + 1) * 64]):
                raise CjkFontError(f"{prefix}: glyph index {i} ({scalar_text(actual_scalars[i])}) is blank")

        # Verify FEHRR-first lock + FEBuilder fallback partition exactly cover actual_scalars.
        lock_asset = fehrr_lock["assets"][prefix]
        lock_rows = lock_asset["glyphs"]
        if len(lock_rows) != lock_asset["glyph_count"]:
            raise CjkFontError(f"{prefix}: FEHRR lock glyph_count mismatch")
        sp = asset["source_priority"]
        if (
            sp["fehrr_glyph_count"] != lock_asset["glyph_count"]
            or sp["febuilder_fallback_glyph_count"] != n - lock_asset["glyph_count"]
            or corpus_rec.get("fehrr_glyph_count") != sp["fehrr_glyph_count"]
            or corpus_rec.get("febuilder_fallback_count") != sp["febuilder_fallback_glyph_count"]
        ):
            raise CjkFontError(f"{prefix}: FEHRR/FEBuilder source counts drifted")

        idx_map = {sc: i for i, sc in enumerate(actual_scalars)}
        lock_scalar_set: Set[int] = set()
        for row in lock_rows:
            sc = int(row["scalar"][2:], 16)
            if sc in lock_scalar_set:
                raise CjkFontError(f"{prefix}: duplicate FEHRR lock scalar {row['scalar']}")
            if sc not in idx_map:
                raise CjkFontError(f"{prefix}: FEHRR lock scalar {row['scalar']} absent from asset")
            lock_scalar_set.add(sc)
            i = idx_map[sc]
            if w_bytes[i] != row["width"] or sha256_bytes(bm_bytes[i * 64:(i + 1) * 64]) != row["packed_sha256"]:
                raise CjkFontError(f"{prefix}: FEHRR glyph {row['scalar']} drifted from lock")

        expected_fallbacks = tuple(sorted(set(actual_scalars) - lock_scalar_set))
        lock_fallbacks = tuple(
            sorted(
                int((row["scalar"] if isinstance(row, dict) else row)[2:], 16)
                for row in lock_asset.get("febuilder_fallbacks", ())
            )
        )
        if lock_fallbacks != expected_fallbacks:
            raise CjkFontError(f"{prefix}: FEHRR lock febuilder_fallbacks drifted")
        manifest_fallbacks = fb_fallback_scalars.get(prefix, ())
        if manifest_fallbacks != expected_fallbacks:
            raise CjkFontError(f"{prefix}: fallback-corpora scalars do not match FEHRR-missing partition")
        # Verify EVERY FEBuilder fallback glyph's width and 64-byte packed_sha256 against the qualified generation report.
        rep_rows = gen_rows_by_prefix.get(prefix, {})
        if tuple(sorted(rep_rows)) != expected_fallbacks:
            raise CjkFontError(f"{prefix}: febuilder-generation-report scalars do not match fallback partition")
        for sc in expected_fallbacks:
            i = idx_map[sc]
            exp_w, exp_hash = rep_rows[sc]
            if w_bytes[i] != exp_w or sha256_bytes(bm_bytes[i * 64:(i + 1) * 64]) != exp_hash:
                raise CjkFontError(
                    f"{prefix}: FEBuilder fallback glyph {scalar_text(sc)} drifted from generation report"
                )

        # Verify every glyph obeys its target runtime style's 2bpp GBA palette semantics
        # (System: 2=foreground, 3=dark outline; Talk: 3=dark foreground, 2=right drop-shadow)
        # and CJK horizontal midline dashes stay centered in the midline band.
        for i, sc in enumerate(actual_scalars):
            packed_tile = bm_bytes[i * 64:(i + 1) * 64]
            tile_indices = unpack_engine_tile(packed_tile)
            if style == "system" and is_inverted_talk_in_system_tile(tile_indices):
                raise CjkFontError(
                    f"{prefix}: glyph {scalar_text(sc)} has inverted Talk-style 2bpp palette indices in System font"
                )
            if style == "talk" and is_inverted_system_in_talk_tile(tile_indices):
                raise CjkFontError(
                    f"{prefix}: glyph {scalar_text(sc)} has inverted System-style or missing foreground 2bpp palette indices in Talk font"
                )
            if is_misaligned_cjk_dash_tile(sc, packed_tile, family=style):
                raise CjkFontError(
                    f"{prefix}: dash glyph {scalar_text(sc)} is vertically misaligned outside the CJK midline band"
                )

        # Verify Grado corpus is a strict superset of framework baseline corpus for this locale/style.
        fw_base = (repo_root / f"fonts/cjk/corpora/{loc}.{style}.txt").read_text(encoding="utf-8")
        fw_scalars = {ord(ch) for ch in fw_base if ord(ch) > 0x7F}
        missing_base = fw_scalars - set(actual_scalars)
        if missing_base:
            raise CjkFontError(f"{prefix}: missing {len(missing_base)} framework baseline scalar(s)")

    if inventory.get("union_glyph_count") != len(union_scalars):
        raise CjkFontError("inventory.json union_glyph_count drift")

    budget = manifest.get("rom_budget", {})
    if (
        budget.get("total_payload_bytes") != total_payload
        or budget.get("total_aligned_bytes") != total_aligned
        or budget.get("primary_trilingual_en_ja_zh_bytes") != total_aligned
        or budget.get("backup_bilingual_en_ja_bytes") != per_locale_aligned["ja"]
        or budget.get("backup_bilingual_en_zh_hans_bytes") != per_locale_aligned["zh-Hans"]
    ):
        raise CjkFontError("rom_budget fields drifted from verified asset binaries")
    if total_aligned >= _ROM_BUDGET_BYTES:
        raise CjkFontError("Grado CJK font assets exceed 32 MiB ROM budget")

    return manifest


def refresh_grado_fehrr_fonts(
    *,
    repo_root: Path,
    fehrr_root: Path,
) -> Dict[str, bytes]:
    """Re-pack FEHRR glyphs from a pinned FEHRR checkout while keeping verified FEBuilder fallbacks."""
    repo_root = repo_root.resolve()
    meta_root = repo_root / GRADO_FONT_META_ROOT
    asset_root = repo_root / GRADO_FONT_ASSET_ROOT

    inventory_doc = json.loads((meta_root / "inventory.json").read_text(encoding="utf-8"))
    manifest_doc = json.loads((meta_root / "febuilder-manifest.json").read_text(encoding="utf-8"))
    gates_doc = json.loads((meta_root / "febuilder-gates.json").read_text(encoding="utf-8"))
    gen_report_bytes = (meta_root / "febuilder-generation-report.json").read_bytes()
    gen_report = json.loads(gen_report_bytes.decode("utf-8"))
    if (
        gen_report.get("schemaVersion") != 1
        or gen_report.get("mode") != "generate"
        or gen_report.get("outcomes") != []
    ):
        raise CjkFontError("febuilder-generation-report.json is invalid")

    corpora_bytes: Dict[str, bytes] = {}
    full_jobs_meta: Dict[str, Dict[str, Any]] = {}
    full_corpora_parsed: Dict[str, Tuple[Path, bytes, Tuple[int, ...]]] = {}
    for loc in LOCALES:
        for style in STYLES:
            job_id = f"{loc}-{style}"
            lower_id = f"{loc.lower()}-{style}"
            cpath = meta_root / "corpora" / f"{loc}.{style}.txt"
            cdata = cpath.read_bytes()
            scalars = tuple(ord(ch) for ch in cdata.decode("utf-8"))
            if scalars != tuple(sorted(set(scalars))):
                raise CjkFontError(f"{cpath}: corpus scalars must be sorted and unique")
            corpora_bytes[job_id] = cdata
            full_jobs_meta[lower_id] = {
                "id": lower_id,
                "locale": loc,
                "styles": [_STYLE_FEBUILDER[style]],
                "corpus": {"path": f"corpora/{loc}.{style}.txt"},
            }
            full_corpora_parsed[lower_id] = (
                GRADO_FONT_META_ROOT / f"corpora/{loc}.{style}.txt",
                cdata,
                scalars,
            )

    fehrr_lock, fehrr_glyphs = _collect_fehrr_sources(
        repo_root, fehrr_root, full_jobs_meta, full_corpora_parsed
    )

    gen_rows_by_prefix: Dict[str, Dict[int, Tuple[int, str]]] = {}
    for rep_job in gen_report.get("jobs", ()):
        jid = rep_job.get("id", "")
        loc, style = jid.rsplit("-", 1)
        prefix = f"{loc}.{style}"
        per_sc: Dict[int, Tuple[int, str]] = {}
        for row in rep_job.get("rows", rep_job.get("glyphs", ())):
            sc = int(row["unicodeScalar"]) if "unicodeScalar" in row else int(str(row["scalar"])[2:], 16)
            per_sc[sc] = (
                int(row["width"]),
                str(row["packedSha256"] if "packedSha256" in row else row["packed_sha256"]),
            )
        gen_rows_by_prefix[prefix] = per_sc

    fallback_corpora_bytes: Dict[str, bytes] = {}
    febuilder_payloads: Dict[str, Dict[int, Tuple[int, bytes]]] = {}
    for loc in LOCALES:
        for style in STYLES:
            job_id = f"{loc}-{style}"
            lower_id = f"{loc.lower()}-{style}"
            prefix = f"{loc}.{style}"
            full_scalars = full_corpora_parsed[lower_id][2]
            fehrr_for_prefix = fehrr_glyphs.get(prefix, {})
            missing = tuple(sorted(sc for sc in full_scalars if sc not in fehrr_for_prefix))
            fb_bytes = "".join(chr(sc) for sc in missing).encode("utf-8")
            fallback_corpora_bytes[job_id] = fb_bytes

            fb_path = meta_root / "fallback-corpora" / f"{loc}.{style}.txt"
            expected_fb = fb_path.read_bytes() if fb_path.is_file() else b""
            if fb_bytes != expected_fb:
                raise CjkFontError(
                    f"{prefix}: FEHRR fallback partition changed; run full 'generate' with FEBuilderGBA.CLI"
                )
            fnames = compact_asset_filenames(prefix)
            cp_raw = (asset_root / fnames["codepoints"]).read_bytes()
            w_raw = (asset_root / fnames["widths"]).read_bytes()
            bm_raw = (asset_root / fnames["bitmap"]).read_bytes()
            actual_scalars = struct.unpack(f"<{len(w_raw)}I", cp_raw)
            idx_map = {sc: i for i, sc in enumerate(actual_scalars)}
            rep_rows = gen_rows_by_prefix.get(prefix, {})
            per_scalar: Dict[int, Tuple[int, bytes]] = {}
            for sc in missing:
                if sc not in idx_map or sc not in rep_rows:
                    raise CjkFontError(
                        f"{prefix}: missing verified FEBuilder fallback glyph for {scalar_text(sc)}"
                    )
                i = idx_map[sc]
                width = w_raw[i]
                packed = bm_raw[i * 64 : (i + 1) * 64]
                exp_w, exp_hash = rep_rows[sc]
                if width != exp_w or sha256_bytes(packed) != exp_hash:
                    raise CjkFontError(
                        f"{prefix}: existing FEBuilder fallback glyph {scalar_text(sc)} failed generation-report verification"
                    )
                per_scalar[sc] = (width, packed)
            febuilder_payloads[prefix] = per_scalar

    outputs = _assemble_fehrr_first_outputs(
        repo_root=repo_root,
        fehrr_lock=fehrr_lock,
        fehrr_glyphs=fehrr_glyphs,
        manifest_doc=manifest_doc,
        corpora_bytes=corpora_bytes,
        fallback_corpora_bytes=fallback_corpora_bytes,
        febuilder_payloads=febuilder_payloads,
        gates_doc=gates_doc,
        gen_report_bytes=gen_report_bytes,
        inventory_doc=inventory_doc,
    )
    repeated = _assemble_fehrr_first_outputs(
        repo_root=repo_root,
        fehrr_lock=fehrr_lock,
        fehrr_glyphs=fehrr_glyphs,
        manifest_doc=manifest_doc,
        corpora_bytes=corpora_bytes,
        fallback_corpora_bytes=fallback_corpora_bytes,
        febuilder_payloads=febuilder_payloads,
        gates_doc=gates_doc,
        gen_report_bytes=gen_report_bytes,
        inventory_doc=inventory_doc,
    )
    if outputs != repeated:
        raise CjkFontError("Grado FEHRR refresh is not deterministic")
    for rel, data in outputs.items():
        path = repo_root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    check_grado_fonts(repo_root)
    return outputs


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build or check Restoration of Grado CJK font assets (#326).")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_gen = sub.add_parser("generate", help="Generate FEHRR-first + FEBuilderGBA Grado CJK font assets.")
    p_gen.add_argument("--root", type=Path, default=REPO_ROOT)
    p_gen.add_argument("--design-root", type=Path, required=True)
    p_gen.add_argument("--fehrr-root", type=Path, required=True)
    p_gen.add_argument("--dotnet", type=Path, required=True)
    p_gen.add_argument("--febuilder-dll", type=Path, required=True)
    p_gen.add_argument("--febuilder-repo", type=Path, required=True)
    p_gen.add_argument("--extra-catalog-dir", type=Path, default=None)

    p_ref = sub.add_parser(
        "refresh-fehrr",
        help="Re-pack FEHRR glyphs from a clean pinned FEHRR checkout while retaining verified FEBuilder fallbacks.",
    )
    p_ref.add_argument("--root", type=Path, default=REPO_ROOT)
    p_ref.add_argument("--fehrr-root", type=Path, required=True)

    p_chk = sub.add_parser("check", help="Verify committed Grado CJK font assets offline.")
    p_chk.add_argument("--root", type=Path, default=REPO_ROOT)

    args = parser.parse_args(argv)
    try:
        if args.cmd == "generate":
            outs = generate_grado_fonts(
                repo_root=args.root,
                design_root=args.design_root,
                fehrr_root=args.fehrr_root,
                dotnet_bin=args.dotnet,
                febuilder_dll=args.febuilder_dll,
                febuilder_repo_dir=args.febuilder_repo,
                extra_catalog_dir=args.extra_catalog_dir,
            )
            m = json.loads(outs[(GRADO_FONT_ASSET_ROOT / "manifest.json").as_posix()].decode("utf-8"))
            summary = ", ".join(
                f"{k}={v['glyph_count']}(fehrr={v['source_priority']['fehrr_glyph_count']},fb={v['source_priority']['febuilder_fallback_glyph_count']})"
                for k, v in sorted(m["assets"].items())
            )
            print(f"OK: generated {len(outs)} files: {summary}; total_aligned={m['rom_budget']['total_aligned_bytes']}B")
        elif args.cmd == "refresh-fehrr":
            outs = refresh_grado_fehrr_fonts(
                repo_root=args.root,
                fehrr_root=args.fehrr_root,
            )
            m = json.loads(outs[(GRADO_FONT_ASSET_ROOT / "manifest.json").as_posix()].decode("utf-8"))
            summary = ", ".join(
                f"{k}={v['glyph_count']}(fehrr={v['source_priority']['fehrr_glyph_count']},fb={v['source_priority']['febuilder_fallback_glyph_count']})"
                for k, v in sorted(m["assets"].items())
            )
            print(f"OK: refreshed {len(outs)} files from FEHRR: {summary}; total_aligned={m['rom_budget']['total_aligned_bytes']}B")
        else:
            m = check_grado_fonts(args.root)
            if (args.root / "graphics/fonts/muzaipixel/grado/manifest.json").is_file():
                from scripts.fonttools.muzaipixel import MuzaiPixelError, check_muzaipixel_assets
                try:
                    check_muzaipixel_assets(args.root, targets=("grado",))
                except MuzaiPixelError as exc:
                    raise CjkFontError(str(exc)) from exc
            summary = ", ".join(
                f"{k}={v['glyph_count']}(fehrr={v['source_priority']['fehrr_glyph_count']},fb={v['source_priority']['febuilder_fallback_glyph_count']})"
                for k, v in sorted(m["assets"].items())
            )
            print(f"OK: verified Grado CJK fonts: {summary}; total_aligned={m['rom_budget']['total_aligned_bytes']}B")
    except CjkFontError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
