#!/usr/bin/env python3
"""Deterministic multilingual documentation & GitHub Wiki synchronization tool.

Single authoritative engine for keeping English (canonical), Japanese (`ja`),
and Simplified Chinese (`zh-Hans`) documentation and GitHub Wiki portals in
sync without committed per-file content-hash ledgers.

Enforces fail-closed invariants consumed by ``scripts/check_docs.py`` in CI:
  1. Manifest schema & exact coverage: every registered document set covers
     ``en``, ``ja``, and ``zh-Hans``; zero orphan translated Markdown files
     exist under ``docs/ja/``, ``docs/zh-Hans/``, or root ``README.<loc>.md``;
     ``README.md`` and ``docs/README.md`` are always registered.
  2. Reciprocal language-switcher bars at the top of every multilingual doc.
  3. Per-section structural & technical-fact parity across ``en``, ``ja``, and
     ``zh-Hans``:
       - identical ATX heading-level hierarchy;
       - verbatim fenced code block language tag and command/code lines;
       - canonicalized inline technical code-span multisets;
       - identical GFM Markdown table geometry (column & row counts);
       - canonical internal link target multisets, plus locale-preferred
         internal linking (translated docs must link to sibling translations
         whenever available);
       - canonical external URL multisets (mapping locale-specific Wiki Home
         URLs cleanly);
       - issue/PR (``#NNN``) and tester-case (``TC-...``) reference multisets;
       - locale script hygiene (kana presence in ``ja``, Han presence and no
         leaked kana in ``zh-Hans``, no stray CJK in ``en`` outside switchers
         and language names) and no translation placeholder tokens.
  4. Single-source deterministic Wiki framework portal generation
     (``Home.md``, ``Home-JA.md``, ``Home-ZH.md``, ``_Sidebar.md``) shared
     with ``examples/restoration-of-grado/wiki/generate_wiki.py`` and verified
     against live repository paths and Makefile targets.
  5. Optional Git diff sync guard (``--check-diff <base>``) catching pure-prose
     edits to canonical ``en`` files that omit ``ja``/``zh-Hans`` updates, and
     local Wiki checkout verification (``--check-wiki <wiki_dir>``).
"""

from __future__ import annotations

import argparse
from collections import Counter, namedtuple
import importlib.util
import json
import os
import posixpath
import re
import subprocess
import sys
import urllib.parse

MANIFEST_PATH = "docs/i18n/manifest.json"
WIKI_PORTAL_PATH = "docs/i18n/wiki_portal.json"
SCHEMA_VERSION = 1

SUPPORTED_LOCALES = ("en", "ja", "zh-Hans")
CANONICAL_LOCALE = "en"
TRANSLATED_LOCALES = ("ja", "zh-Hans")

DEFAULT_LOCALE_LABELS = {
    "en": "English",
    "ja": "日本語",
    "zh-Hans": "简体中文",
}

DOC_ID_RE = re.compile(r"\A[a-z][a-z0-9]*(?:-[a-z0-9]+)*\Z")
SAFE_WIKI_SLUG_RE = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9._-]*\Z")
SAFE_WIKI_IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg")
ROOT_TRANSLATED_README_RE = re.compile(r"^README\.([A-Za-z0-9-]+)\.md$")
TABLE_DELIM_RE = re.compile(
    r"^\s*\|?\s*:-*:?\s*(?:\|\s*:-*:?\s*)*\|?\s*$"
)
TABLE_CELL_DELIM_RE = re.compile(r"^:?-+:?$")
ISSUE_REF_RE = re.compile(r"(?<![A-Za-z0-9_/&\]])#([1-9]\d*)(?!\d)")
TEST_CASE_REF_RE = re.compile(
    r"(?<![A-Za-z0-9_-])TC-[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*-\d{3}(?![A-Za-z0-9_-])"
)
PLACEHOLDER_RE = re.compile(
    r"(?<![A-Za-z0-9_])(?:TODO|TBD|FIXME|UNTRANSLATED|MISSING_TEXT)(?![A-Za-z0-9_])"
)
REQUIRED_HOME_COPY_KEYS = (
    "title",
    "banner_alt",
    "welcome",
    "policy",
    "grado_heading",
    "grado_intro",
    "grado_table_headers",
    "template_heading",
    "template_intro",
    "template_body",
    "quickstart_heading",
    "quickstart_intro",
    "quickstart_body",
    "contributor_heading",
    "contributor_headers",
    "joiner",
    "lanes_heading",
    "lane_supported",
    "lane_archival",
    "index_note",
    "projects_link_note",
    "legal_heading",
    "legal_p1",
    "legal_p2",
)
REQUIRED_PROJECTS_COPY_KEYS = (
    "title",
    "back_to_home",
    "intro",
    "list_heading",
    "table_headers",
    "source_label",
    "wiki_label",
    "submit_heading",
    "submit_intro",
    "submit_steps",
    "legal_note",
)
KANA_RE = re.compile(r"[\u3040-\u30ff]")
HAN_RE = re.compile(r"[\u4e00-\u9fff]")
CJK_RE = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")
ALLOWED_CROSS_LOCALE_NAMES = (
    "日本語",
    "简体中文",
    "簡体字中国語",
    "中文",
)

Finding = namedtuple("Finding", "file line message")
Section = namedtuple("Section", "index level heading line body")


# ---------------------------------------------------------------------------
# Lazy import of scripts/check_docs.py helpers (single source of Markdown rules)
# ---------------------------------------------------------------------------

def _load_check_docs():
    main_mod = sys.modules.get("__main__")
    if main_mod is not None and getattr(main_mod, "__file__", None):
        if os.path.basename(main_mod.__file__) == "check_docs.py" and hasattr(main_mod, "DocsCheckError"):
            return main_mod
    scripts_dir = os.path.dirname(os.path.abspath(__file__))
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import check_docs  # noqa: PLC0415
    return check_docs


def _normalize_repo_rel(path: str) -> str:
    return path.replace("\\", "/")


def _safe_resolve_under_root(root: str, rel_path: str) -> str | None:
    if not isinstance(rel_path, str) or not rel_path or os.path.isabs(rel_path):
        return None
    norm = os.path.normpath(rel_path)
    if norm == ".." or norm.startswith(".." + os.sep):
        return None
    abs_root = os.path.realpath(root)
    abs_path = os.path.realpath(os.path.join(abs_root, norm))
    if os.path.commonpath([abs_root, abs_path]) != abs_root:
        return None
    return abs_path


# ---------------------------------------------------------------------------
# Manifest & Wiki portal loading
# ---------------------------------------------------------------------------

def load_manifest(root: str):
    """Load and validate ``docs/i18n/manifest.json``."""
    full_path = _safe_resolve_under_root(root, MANIFEST_PATH)
    if full_path is None or not os.path.isfile(full_path):
        return None, [Finding(MANIFEST_PATH, 0, "multilingual manifest does not exist")]
    try:
        with open(full_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        return None, [Finding(MANIFEST_PATH, 0, f"invalid multilingual manifest JSON: {exc}")]

    findings: list[Finding] = []
    if not isinstance(data, dict):
        return None, [Finding(MANIFEST_PATH, 0, "multilingual manifest must be a JSON object")]
    if data.get("schema_version") != SCHEMA_VERSION:
        findings.append(Finding(
            MANIFEST_PATH, 0,
            f"multilingual manifest schema_version must be {SCHEMA_VERSION}",
        ))
    if data.get("canonical_locale") != CANONICAL_LOCALE:
        findings.append(Finding(
            MANIFEST_PATH, 0,
            f"canonical_locale must be {CANONICAL_LOCALE!r}",
        ))
    locales = data.get("locales")
    if locales != list(SUPPORTED_LOCALES):
        findings.append(Finding(
            MANIFEST_PATH, 0,
            f"locales must be exactly {list(SUPPORTED_LOCALES)!r}",
        ))
    labels = data.get("locale_labels")
    if not isinstance(labels, dict) or set(labels) != set(SUPPORTED_LOCALES) or any(
        not isinstance(v, str) or not v.strip() for v in labels.values()
    ):
        findings.append(Finding(
            MANIFEST_PATH, 0,
            "locale_labels must map en, ja, and zh-Hans to non-empty strings",
        ))
    documents = data.get("documents")
    if not isinstance(documents, list) or not documents:
        findings.append(Finding(
            MANIFEST_PATH, 0,
            "documents must be a non-empty list",
        ))
        return data, findings

    cd = _load_check_docs()
    seen_ids: set[str] = set()
    seen_paths: dict[str, str] = {}
    canonical_paths: set[str] = set()

    for idx, doc in enumerate(documents, start=1):
        label = f"document entry #{idx}"
        if not isinstance(doc, dict):
            findings.append(Finding(MANIFEST_PATH, 0, f"{label} must be an object"))
            continue
        doc_id = doc.get("id")
        if not isinstance(doc_id, str) or not DOC_ID_RE.match(doc_id):
            findings.append(Finding(MANIFEST_PATH, 0, f"{label} has invalid id {doc_id!r}"))
            continue
        if doc_id in seen_ids:
            findings.append(Finding(MANIFEST_PATH, 0, f"duplicate document id {doc_id!r}"))
            continue
        seen_ids.add(doc_id)

        loc_map = doc.get("locales")
        if not isinstance(loc_map, dict) or set(loc_map) != set(SUPPORTED_LOCALES):
            findings.append(Finding(
                MANIFEST_PATH, 0,
                f"document {doc_id!r} must map exactly {list(SUPPORTED_LOCALES)!r}",
            ))
            continue

        for loc in SUPPORTED_LOCALES:
            rel = loc_map.get(loc)
            if not isinstance(rel, str) or not rel.strip():
                findings.append(Finding(
                    MANIFEST_PATH, 0,
                    f"document {doc_id!r} locale {loc!r} has empty path",
                ))
                continue
            norm_rel = _normalize_repo_rel(posixpath.normpath(rel))
            if norm_rel != rel or norm_rel.startswith("../") or norm_rel.startswith("/"):
                findings.append(Finding(
                    MANIFEST_PATH, 0,
                    f"document {doc_id!r} locale {loc!r} path {rel!r} must be normalized repo-relative",
                ))
                continue
            if not cd.is_recognized_markdown_path(norm_rel):
                findings.append(Finding(
                    MANIFEST_PATH, 0,
                    f"document {doc_id!r} locale {loc!r} path {norm_rel!r} is not a recognized Markdown file",
                ))
                continue
            if norm_rel in seen_paths:
                findings.append(Finding(
                    MANIFEST_PATH, 0,
                    f"path {norm_rel!r} is registered by both {seen_paths[norm_rel]!r} and {doc_id!r}",
                ))
                continue
            seen_paths[norm_rel] = doc_id
            abs_p = _safe_resolve_under_root(root, norm_rel)
            if abs_p is None or not os.path.isfile(abs_p):
                findings.append(Finding(
                    MANIFEST_PATH, 0,
                    f"document {doc_id!r} locale {loc!r} references missing file {norm_rel!r}",
                ))
            if loc == CANONICAL_LOCALE:
                canonical_paths.add(norm_rel)

    localized_roots = data.get("localized_roots")
    normalized_localized_roots: list[str] = []
    if not isinstance(localized_roots, list) or not localized_roots:
        findings.append(Finding(
            MANIFEST_PATH, 0,
            "localized_roots must be a non-empty list of repo-relative directories",
        ))
    else:
        seen_roots: set[str] = set()
        for entry in localized_roots:
            if not isinstance(entry, str) or not entry.strip():
                findings.append(Finding(
                    MANIFEST_PATH, 0,
                    f"localized_roots entry {entry!r} must be a non-empty string",
                ))
                continue
            norm_r = _normalize_repo_rel(posixpath.normpath(entry.rstrip("/")))
            if (
                norm_r != entry.rstrip("/")
                or norm_r in ("", ".")
                or norm_r.startswith("../")
                or norm_r.startswith("/")
            ):
                findings.append(Finding(
                    MANIFEST_PATH, 0,
                    f"localized_roots entry {entry!r} must be a normalized repo-relative directory",
                ))
                continue
            if norm_r in seen_roots:
                findings.append(Finding(
                    MANIFEST_PATH, 0,
                    f"duplicate localized_roots entry {norm_r!r}",
                ))
                continue
            seen_roots.add(norm_r)
            normalized_localized_roots.append(norm_r)

    required = data.get("required_canonical_paths", [])
    if not isinstance(required, list) or "README.md" not in required or "docs/README.md" not in required:
        findings.append(Finding(
            MANIFEST_PATH, 0,
            "required_canonical_paths must include 'README.md' and 'docs/README.md'",
        ))
    else:
        for req in required:
            if req not in canonical_paths:
                findings.append(Finding(
                    MANIFEST_PATH, 0,
                    f"required canonical path {req!r} is not registered in documents",
                ))

    # Ensure every translated subdirectory path is covered by localized_roots
    # so orphan detection cannot be silently disabled by omitting a root.
    if normalized_localized_roots:
        root_prefixes = tuple(r + "/" for r in normalized_localized_roots)
        for doc in documents:
            if not isinstance(doc, dict) or not isinstance(doc.get("locales"), dict):
                continue
            for loc in TRANSLATED_LOCALES:
                p = doc["locales"].get(loc)
                if not isinstance(p, str) or "/" not in p:
                    continue
                norm_p = _normalize_repo_rel(posixpath.normpath(p))
                if not any(norm_p.startswith(prefix) for prefix in root_prefixes):
                    findings.append(Finding(
                        MANIFEST_PATH, 0,
                        f"translated path {norm_p!r} is not covered by localized_roots",
                    ))

    return data, findings


def build_locale_maps(manifest: dict):
    """Build canonical<->localized path lookup tables from a loaded manifest."""
    canonical_to_locales: dict[str, dict[str, str]] = {}
    path_to_canonical: dict[str, str] = {}
    path_to_locale: dict[str, str] = {}
    documents = manifest.get("documents", [])
    if not isinstance(documents, list):
        return canonical_to_locales, path_to_canonical, path_to_locale
    for doc in documents:
        if not isinstance(doc, dict):
            continue
        loc_map = doc.get("locales")
        if not isinstance(loc_map, dict):
            continue
        en_path = loc_map.get(CANONICAL_LOCALE)
        if not isinstance(en_path, str) or not en_path:
            continue
        valid_map = {k: v for k, v in loc_map.items() if isinstance(k, str) and isinstance(v, str)}
        canonical_to_locales[en_path] = valid_map
        for loc, p in valid_map.items():
            path_to_canonical[p] = en_path
            path_to_locale[p] = loc
    return canonical_to_locales, path_to_canonical, path_to_locale


def _validate_localized_label_map(obj, label: str, findings: list[Finding]) -> None:
    if not isinstance(obj, dict) or set(obj) != set(SUPPORTED_LOCALES) or any(
        not isinstance(v, str) or not v.strip() for v in obj.values()
    ):
        findings.append(Finding(
            WIKI_PORTAL_PATH, 0,
            f"{label} must map en, ja, and zh-Hans to non-empty strings",
        ))


def load_wiki_portal(root: str):
    """Load and structurally validate ``docs/i18n/wiki_portal.json``."""
    full_path = _safe_resolve_under_root(root, WIKI_PORTAL_PATH)
    if full_path is None or not os.path.isfile(full_path):
        return None, [Finding(WIKI_PORTAL_PATH, 0, "wiki portal specification does not exist")]
    try:
        with open(full_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        return None, [Finding(WIKI_PORTAL_PATH, 0, f"invalid wiki portal JSON: {exc}")]

    findings: list[Finding] = []
    if not isinstance(data, dict):
        return None, [Finding(WIKI_PORTAL_PATH, 0, "wiki portal specification must be a JSON object")]
    if data.get("schema_version") != SCHEMA_VERSION:
        findings.append(Finding(
            WIKI_PORTAL_PATH, 0,
            f"wiki portal schema_version must be {SCHEMA_VERSION}",
        ))
    for field in ("repo_url", "branch", "social_preview_image", "template_doc", "template_command", "quickstart_command"):
        val = data.get(field)
        if not isinstance(val, str) or not val.strip():
            findings.append(Finding(
                WIKI_PORTAL_PATH, 0,
                f"wiki portal field {field!r} must be a non-empty string",
            ))

    sp_img = data.get("social_preview_image")
    if isinstance(sp_img, str) and sp_img.strip():
        norm_sp = _normalize_repo_rel(posixpath.normpath(sp_img))
        if (
            norm_sp != sp_img
            or norm_sp.startswith("../")
            or norm_sp.startswith("/")
            or any(ord(ch) < 32 or ch.isspace() for ch in sp_img)
            or "#" in sp_img
            or "?" in sp_img
            or os.path.splitext(norm_sp)[1].casefold() not in SAFE_WIKI_IMAGE_EXTS
        ):
            findings.append(Finding(
                WIKI_PORTAL_PATH, 0,
                f"wiki portal social_preview_image {sp_img!r} must be a normalized repo-relative image path",
            ))

    grado_slugs_cf = {s.casefold() for s in _load_grado_wiki_slugs(root)}
    seen_slugs: dict[str, str] = {}

    def _validate_wiki_page_map(field_name: str) -> None:
        page_map = data.get(field_name)
        if not isinstance(page_map, dict) or set(page_map) != set(SUPPORTED_LOCALES):
            findings.append(Finding(
                WIKI_PORTAL_PATH, 0,
                f"{field_name} must map exactly {list(SUPPORTED_LOCALES)!r}",
            ))
            return
        for loc in SUPPORTED_LOCALES:
            slug = page_map.get(loc)
            if not isinstance(slug, str) or not SAFE_WIKI_SLUG_RE.match(slug):
                findings.append(Finding(
                    WIKI_PORTAL_PATH, 0,
                    f"{field_name}[{loc!r}] slug {slug!r} must be a safe single-segment wiki slug",
                ))
                continue
            cf = slug.casefold()
            if cf == "_sidebar":
                findings.append(Finding(
                    WIKI_PORTAL_PATH, 0,
                    f"{field_name}[{loc!r}] slug {slug!r} collides with reserved _Sidebar",
                ))
                continue
            if cf in grado_slugs_cf:
                findings.append(Finding(
                    WIKI_PORTAL_PATH, 0,
                    f"{field_name}[{loc!r}] slug {slug!r} collides with Restoration of Grado Wiki slug",
                ))
                continue
            if cf in seen_slugs:
                findings.append(Finding(
                    WIKI_PORTAL_PATH, 0,
                    f"{field_name}[{loc!r}] slug {slug!r} duplicates {seen_slugs[cf]!r}",
                ))
                continue
            seen_slugs[cf] = f"{field_name}[{loc!r}]"

    _validate_wiki_page_map("home_pages")
    _validate_wiki_page_map("projects_pages")

    projects_list = data.get("projects_list")
    if not isinstance(projects_list, list) or not projects_list:
        findings.append(Finding(WIKI_PORTAL_PATH, 0, "projects_list must be a non-empty list"))
    else:
        seen_proj_ids: set[str] = set()
        for i, proj in enumerate(projects_list, start=1):
            if not isinstance(proj, dict):
                findings.append(Finding(WIKI_PORTAL_PATH, 0, f"projects_list[{i}] must be an object"))
                continue
            pid = proj.get("id")
            if not isinstance(pid, str) or not DOC_ID_RE.match(pid):
                findings.append(Finding(WIKI_PORTAL_PATH, 0, f"projects_list[{i}].id {pid!r} is invalid"))
            elif pid in seen_proj_ids:
                findings.append(Finding(WIKI_PORTAL_PATH, 0, f"duplicate projects_list id {pid!r}"))
            else:
                seen_proj_ids.add(pid)
            for field_k in ("name", "kind", "summary"):
                _validate_localized_label_map(proj.get(field_k), f"projects_list[{i}].{field_k}", findings)
            if not isinstance(proj.get("languages"), str) or not proj["languages"].strip():
                findings.append(Finding(WIKI_PORTAL_PATH, 0, f"projects_list[{i}].languages must be a non-empty string"))
            src_doc = proj.get("source_doc")
            ext_url = proj.get("url")
            if src_doc is not None and (not isinstance(src_doc, str) or not src_doc.strip()):
                findings.append(Finding(WIKI_PORTAL_PATH, 0, f"projects_list[{i}].source_doc must be a non-empty string"))
            if ext_url is not None and (
                not isinstance(ext_url, str)
                or not ext_url.startswith(("https://", "http://"))
                or any(ch.isspace() for ch in ext_url)
            ):
                findings.append(Finding(WIKI_PORTAL_PATH, 0, f"projects_list[{i}].url must be a whitespace-free http/https URL"))
            if src_doc is None and ext_url is None:
                findings.append(Finding(WIKI_PORTAL_PATH, 0, f"projects_list[{i}] must specify source_doc or url"))
            wslugs = proj.get("wiki_slugs")
            if wslugs is not None:
                before = len(findings)
                _validate_localized_label_map(wslugs, f"projects_list[{i}].wiki_slugs", findings)
                if len(findings) == before:
                    proj_seen_cf: dict[str, str] = {}
                    for loc in SUPPORTED_LOCALES:
                        slug = wslugs[loc]
                        if not SAFE_WIKI_SLUG_RE.match(slug):
                            findings.append(Finding(
                                WIKI_PORTAL_PATH, 0,
                                f"projects_list[{i}].wiki_slugs[{loc!r}] slug {slug!r} must be a safe single-segment wiki slug",
                            ))
                            continue
                        cf = slug.casefold()
                        if cf == "_sidebar":
                            findings.append(Finding(
                                WIKI_PORTAL_PATH, 0,
                                f"projects_list[{i}].wiki_slugs[{loc!r}] slug {slug!r} collides with reserved _Sidebar",
                            ))
                            continue
                        if cf in seen_slugs:
                            findings.append(Finding(
                                WIKI_PORTAL_PATH, 0,
                                f"projects_list[{i}].wiki_slugs[{loc!r}] slug {slug!r} collides with {seen_slugs[cf]!r}",
                            ))
                            continue
                        if cf in proj_seen_cf:
                            findings.append(Finding(
                                WIKI_PORTAL_PATH, 0,
                                f"projects_list[{i}].wiki_slugs[{loc!r}] slug {slug!r} duplicates {proj_seen_cf[cf]!r}",
                            ))
                            continue
                        proj_seen_cf[cf] = f"projects_list[{i}].wiki_slugs[{loc!r}]"
                    for cf, owner in proj_seen_cf.items():
                        seen_slugs[cf] = owner

    projects_copy = data.get("projects_copy")
    if not isinstance(projects_copy, dict) or set(projects_copy) != set(SUPPORTED_LOCALES):
        findings.append(Finding(
            WIKI_PORTAL_PATH, 0,
            f"projects_copy must map exactly {list(SUPPORTED_LOCALES)!r}",
        ))
    else:
        for loc in SUPPORTED_LOCALES:
            entry = projects_copy.get(loc)
            if not isinstance(entry, dict):
                findings.append(Finding(WIKI_PORTAL_PATH, 0, f"projects_copy[{loc!r}] must be an object"))
                continue
            for key in REQUIRED_PROJECTS_COPY_KEYS:
                val = entry.get(key)
                if key == "table_headers":
                    if not isinstance(val, list) or len(val) != 5 or not all(isinstance(x, str) and x.strip() for x in val):
                        findings.append(Finding(WIKI_PORTAL_PATH, 0, f"projects_copy[{loc!r}].table_headers must be 5 non-empty strings"))
                elif key == "submit_steps":
                    if not isinstance(val, list) or not val or not all(isinstance(x, str) and x.strip() for x in val):
                        findings.append(Finding(WIKI_PORTAL_PATH, 0, f"projects_copy[{loc!r}].submit_steps must be a non-empty list of strings"))
                else:
                    if not isinstance(val, str) or not val.strip():
                        findings.append(Finding(WIKI_PORTAL_PATH, 0, f"projects_copy[{loc!r}].{key} must be a non-empty string"))

    suffix_map = data.get("english_only_suffix")
    if suffix_map is not None:
        if not isinstance(suffix_map, dict) or set(suffix_map) != set(SUPPORTED_LOCALES) or any(
            not isinstance(v, str) for v in suffix_map.values()
        ):
            findings.append(Finding(
                WIKI_PORTAL_PATH, 0,
                "english_only_suffix must map en, ja, and zh-Hans to strings",
            ))

    grado_portals = data.get("grado_portals")
    if not isinstance(grado_portals, list) or not grado_portals:
        findings.append(Finding(WIKI_PORTAL_PATH, 0, "grado_portals must be a non-empty list"))
    else:
        for i, gp in enumerate(grado_portals, start=1):
            if not isinstance(gp, dict):
                findings.append(Finding(WIKI_PORTAL_PATH, 0, f"grado_portals[{i}] must be an object"))
                continue
            for k in ("lang_label", "portal_slug", "portal_title"):
                if not isinstance(gp.get(k), str) or not gp[k].strip():
                    findings.append(Finding(WIKI_PORTAL_PATH, 0, f"grado_portals[{i}].{k} must be a non-empty string"))
            hl = gp.get("highlights")
            if not isinstance(hl, list) or any(
                not isinstance(pair, list) or len(pair) != 2 or not all(isinstance(x, str) and x.strip() for x in pair)
                for pair in hl
            ):
                findings.append(Finding(WIKI_PORTAL_PATH, 0, f"grado_portals[{i}].highlights must be a list of [label, slug] pairs"))

    for list_field in ("quickstart_links", "governance_links"):
        items = data.get(list_field)
        if not isinstance(items, list) or not items:
            findings.append(Finding(WIKI_PORTAL_PATH, 0, f"{list_field} must be a non-empty list"))
        else:
            for i, item in enumerate(items, start=1):
                if not isinstance(item, dict) or not isinstance(item.get("doc"), str) or not item["doc"].strip():
                    findings.append(Finding(WIKI_PORTAL_PATH, 0, f"{list_field}[{i}].doc must be a non-empty string"))
                    continue
                _validate_localized_label_map(item.get("label"), f"{list_field}[{i}].label", findings)

    cpaths = data.get("contributor_paths")
    if not isinstance(cpaths, list) or not cpaths:
        findings.append(Finding(WIKI_PORTAL_PATH, 0, "contributor_paths must be a non-empty list"))
    else:
        for i, row in enumerate(cpaths, start=1):
            if not isinstance(row, dict):
                findings.append(Finding(WIKI_PORTAL_PATH, 0, f"contributor_paths[{i}] must be an object"))
                continue
            _validate_localized_label_map(row.get("goal"), f"contributor_paths[{i}].goal", findings)
            links = row.get("links")
            if not isinstance(links, list) or not links:
                findings.append(Finding(WIKI_PORTAL_PATH, 0, f"contributor_paths[{i}].links must be a non-empty list"))
            else:
                for j, lk in enumerate(links, start=1):
                    if not isinstance(lk, dict) or not isinstance(lk.get("doc"), str) or not lk["doc"].strip():
                        findings.append(Finding(WIKI_PORTAL_PATH, 0, f"contributor_paths[{i}].links[{j}].doc must be a non-empty string"))
                        continue
                    _validate_localized_label_map(lk.get("label"), f"contributor_paths[{i}].links[{j}].label", findings)

    sidebar_docs = data.get("sidebar_docs")
    if not isinstance(sidebar_docs, list) or not sidebar_docs:
        findings.append(Finding(WIKI_PORTAL_PATH, 0, "sidebar_docs must be a non-empty list"))
    else:
        for i, item in enumerate(sidebar_docs, start=1):
            if (
                not isinstance(item, dict)
                or not isinstance(item.get("doc"), str)
                or not item["doc"].strip()
                or not isinstance(item.get("label"), str)
                or not item["label"].strip()
            ):
                findings.append(Finding(WIKI_PORTAL_PATH, 0, f"sidebar_docs[{i}] must specify non-empty doc and label"))

    home_copy = data.get("home_copy")
    if not isinstance(home_copy, dict) or set(home_copy) != set(SUPPORTED_LOCALES):
        findings.append(Finding(
            WIKI_PORTAL_PATH, 0,
            f"home_copy must map exactly {list(SUPPORTED_LOCALES)!r}",
        ))
    else:
        for loc in SUPPORTED_LOCALES:
            entry = home_copy.get(loc)
            if not isinstance(entry, dict):
                findings.append(Finding(WIKI_PORTAL_PATH, 0, f"home_copy[{loc!r}] must be an object"))
                continue
            for key in REQUIRED_HOME_COPY_KEYS:
                val = entry.get(key)
                if key == "grado_table_headers":
                    if not isinstance(val, list) or len(val) != 3 or not all(isinstance(x, str) and x.strip() for x in val):
                        findings.append(Finding(WIKI_PORTAL_PATH, 0, f"home_copy[{loc!r}].grado_table_headers must be 3 non-empty strings"))
                elif key == "contributor_headers":
                    if not isinstance(val, list) or len(val) != 2 or not all(isinstance(x, str) and x.strip() for x in val):
                        findings.append(Finding(WIKI_PORTAL_PATH, 0, f"home_copy[{loc!r}].contributor_headers must be 2 non-empty strings"))
                elif key == "banner_alt":
                    if (
                        not isinstance(val, str)
                        or not val.strip()
                        or any(ord(ch) < 32 or ch in ("[", "]") for ch in val)
                    ):
                        findings.append(Finding(
                            WIKI_PORTAL_PATH, 0,
                            f"home_copy[{loc!r}].banner_alt must be a single-line non-empty string without '[' or ']'",
                        ))
                else:
                    if not isinstance(val, str) or not val.strip():
                        findings.append(Finding(WIKI_PORTAL_PATH, 0, f"home_copy[{loc!r}].{key} must be a non-empty string"))

    return data, findings


# ---------------------------------------------------------------------------
# Markdown structural parsing helpers
# ---------------------------------------------------------------------------

def _split_sections(text: str) -> list[Section]:
    """Split raw Markdown into ordered sections respecting fenced code blocks."""
    cd = _load_check_docs()
    lines = text.split("\n")
    sections: list[Section] = []
    cur_level = 0
    cur_heading = ""
    cur_line = 1
    cur_body: list[str] = []

    in_fence = False
    fence_char = None
    fence_len = 0

    for lineno, line in enumerate(lines, start=1):
        if in_fence:
            cur_body.append(line)
            if cd.is_fence_closing(line, fence_char, fence_len):
                in_fence = False
            continue
        opening = cd.parse_fence_opening(line, lineno)
        if opening is not None:
            in_fence = True
            fence_char, fence_len = opening
            cur_body.append(line)
            continue
        heading = cd.parse_atx_heading(line)
        if heading is not None:
            if cur_level > 0 or any(ln.strip() for ln in cur_body):
                sections.append(Section(
                    len(sections), cur_level, cur_heading, cur_line, "\n".join(cur_body)
                ))
            cur_level, cur_heading = heading
            cur_line = lineno
            cur_body = []
            continue
        cur_body.append(line)

    sections.append(Section(
        len(sections), cur_level, cur_heading, cur_line, "\n".join(cur_body)
    ))
    return sections


def _extract_fenced_blocks(section_body: str) -> list[tuple[str, tuple[str, ...]]]:
    """Return ordered list of ``(lang, verbatim_lines)`` for fenced blocks.

    Trailing spaces are intentionally preserved (only trailing ``\\r`` is
    normalized) so meaningful syntax drift such as a trailing space after a
    shell line-continuation backslash fails parity checking.
    """
    cd = _load_check_docs()
    lines = section_body.split("\n")
    blocks: list[tuple[str, tuple[str, ...]]] = []
    in_fence = False
    fence_char = None
    fence_len = 0
    cur_lang = ""
    cur_lines: list[str] = []

    for lineno, line in enumerate(lines, start=1):
        if in_fence:
            if cd.is_fence_closing(line, fence_char, fence_len):
                in_fence = False
                blocks.append((cur_lang, tuple(ln.rstrip("\r") for ln in cur_lines)))
            else:
                cur_lines.append(line)
            continue
        opening = cd.parse_fence_opening(line, lineno)
        if opening is not None:
            in_fence = True
            fence_char, fence_len = opening
            stripped = line.lstrip(" ")
            info = stripped[fence_len:].strip()
            cur_lang = info.split()[0].lower() if info else ""
            cur_lines = []
            continue
    return blocks


def _extract_inline_code_spans(text: str) -> list[str]:
    """Extract CommonMark inline code spans (single or multi-backtick)."""
    spans: list[str] = []
    n = len(text)
    i = 0
    while i < n:
        if text[i] != "`":
            i += 1
            continue
        tick_start = i
        while i < n and text[i] == "`":
            i += 1
        tick_len = i - tick_start
        # Find matching closing backtick sequence of exact length tick_len.
        j = i
        found = -1
        while j < n:
            if text[j] != "`":
                j += 1
                continue
            close_start = j
            while j < n and text[j] == "`":
                j += 1
            if j - close_start == tick_len:
                found = close_start
                break
        if found == -1:
            continue
        content = text[i:found]
        if (
            len(content) >= 2
            and content.startswith(" ")
            and content.endswith(" ")
            and content.strip(" ")
        ):
            content = content[1:-1]
        spans.append(content)
        i = found + tick_len
    return spans


def _strip_inline_code_spans(text: str) -> str:
    """Replace inline code spans with spaces while preserving line structure."""
    out: list[str] = []
    n = len(text)
    i = 0
    while i < n:
        if text[i] != "`":
            out.append(text[i])
            i += 1
            continue
        tick_start = i
        while i < n and text[i] == "`":
            i += 1
        tick_len = i - tick_start
        j = i
        found = -1
        while j < n:
            if text[j] != "`":
                j += 1
                continue
            close_start = j
            while j < n and text[j] == "`":
                j += 1
            if j - close_start == tick_len:
                found = close_start
                break
        if found == -1:
            out.append("`" * tick_len)
            continue
        out.append(" ")
        i = found + tick_len
    return "".join(out)


def _split_table_cells(row_line: str) -> list[str]:
    s = row_line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", s)]


def _is_table_delim_row(row_line: str) -> int | None:
    """Return column count if ``row_line`` is a valid GFM table delimiter row, else None.

    Requires at least one ``|`` so a bare ``---`` horizontal rule or Setext
    underline can never match as a 1-column table, while supporting 1- and
    2-hyphen GFM delimiter cells (e.g. ``| - | - |`` or ``| -- | -- |``).
    """
    if "|" not in row_line:
        return None
    cells = _split_table_cells(row_line)
    if not cells or not all(TABLE_CELL_DELIM_RE.match(c) for c in cells):
        return None
    return len(cells)


THEMATIC_BREAK_RE = re.compile(r"^[ ]{0,3}(?:(\*[ \t]*){3,}|(-[ \t]*){3,}|(_[ \t]*){3,})$")
BLOCK_LIST_ITEM_RE = re.compile(r"^[ ]{0,3}(?:[-+*]|\d{1,9}[.)])(?:[ \t]+|$)")


def _is_gfm_table_interruption(line: str) -> bool:
    """Return True when ``line`` interrupts a GFM table body per the GFM Tables spec."""
    cd = _load_check_docs()
    if not line.strip():
        return True
    if cd.parse_atx_heading(line) is not None:
        return True
    if cd.parse_fence_opening(line, 1) is not None:
        return True
    if THEMATIC_BREAK_RE.match(line):
        return True
    if re.match(r"^[ ]{0,3}>", line):
        return True
    if BLOCK_LIST_ITEM_RE.match(line):
        return True
    return False


def _extract_tables(stripped_body: str) -> list[tuple[int, tuple[int, ...]]]:
    """Return ordered list of ``(col_count, per_row_cell_counts)`` for GFM tables.

    Continues reading body rows (including pipeless rows in 1-column tables)
    until a blank line or block-level interruption per the GFM Tables spec.
    """
    lines = stripped_body.split("\n")
    tables: list[tuple[int, tuple[int, ...]]] = []
    i = 0
    n = len(lines)
    while i + 1 < n:
        if "|" in lines[i]:
            delim_cols = _is_table_delim_row(lines[i + 1])
            if delim_cols is not None and len(_split_table_cells(lines[i])) == delim_cols:
                j = i + 2
                row_widths: list[int] = []
                while j < n and not _is_gfm_table_interruption(lines[j]):
                    row_widths.append(len(_split_table_cells(lines[j])))
                    j += 1
                tables.append((delim_cols, tuple(row_widths)))
                i = j
                continue
        i += 1
    return tables


def _is_switcher_line(line: str) -> bool:
    return line.lstrip().startswith("🌐 ")


def _blank_line_number(text: str, line_no: int | None, start_line: int = 1) -> str:
    """Blank only the single 1-based ``line_no`` within ``text`` (starting at ``start_line``)."""
    if line_no is None:
        return text
    rel_idx = line_no - start_line
    lines = text.split("\n")
    if 0 <= rel_idx < len(lines):
        lines[rel_idx] = ""
    return "\n".join(lines)


PATH_LIKE_CODE_RE = re.compile(
    r"(?:/|\\|\.(?:md|markdown|mdown|mkd|mkdn|c|h|s|S|py|mk|json|ld|sh|txt|png|pal|agbpal|mar|tmx|tsa|bin|lz|4bpp|8bpp|gbapal|gba|elf|map|o|d|a|lua|yml|yaml|in|ac)$)"
)
INLINE_CODE_LINK_RE = re.compile(r"\[`([^`\n]+)`\]\(([^)\s]+)\)")


def _normalize_inline_code_text(token: str) -> str:
    """Normalize Markdown code-span line endings while preserving internal spaces/tabs verbatim."""
    return re.sub(r"\r?\n[ \t]*|\r", " ", token)


def _canonicalize_code_token(
    token: str,
    rel_path: str,
    root: str,
    path_to_canonical: dict[str, str],
) -> str:
    """Normalize repo-relative file paths inside inline code spans to canonical paths."""
    norm_tok = _normalize_inline_code_text(token)
    if not norm_tok or any(ch.isspace() for ch in norm_tok):
        return norm_tok
    if not PATH_LIKE_CODE_RE.search(norm_tok):
        return norm_tok
    path_part, has_hash, _frag = norm_tok.partition("#")
    if not path_part:
        return norm_tok
    # First check relative to the document's directory.
    source_dir = posixpath.dirname(rel_path)
    rel_candidate = _normalize_repo_rel(posixpath.normpath(posixpath.join(source_dir, path_part)))
    if not rel_candidate.startswith("../") and not rel_candidate.startswith("/"):
        abs_p = _safe_resolve_under_root(root, rel_candidate)
        if abs_p is not None and os.path.exists(abs_p):
            canonical = path_to_canonical.get(rel_candidate, rel_candidate)
            return f"path:{canonical}" if not has_hash else f"path:{canonical}#anchor"
    # Second check relative to repository root.
    root_candidate = _normalize_repo_rel(posixpath.normpath(path_part))
    if not root_candidate.startswith("../") and not root_candidate.startswith("/"):
        abs_p = _safe_resolve_under_root(root, root_candidate)
        if abs_p is not None and os.path.exists(abs_p):
            canonical = path_to_canonical.get(root_candidate, root_candidate)
            return f"path:{canonical}" if not has_hash else f"path:{canonical}#anchor"
    return norm_tok


def _code_label_matches_target(
    code_text: str,
    rel_path: str,
    resolved_target: str,
    canonical_target: str,
    root: str,
    path_to_canonical: dict[str, str],
) -> bool:
    """Return True only when backticked link text genuinely names the link's target path."""
    if not code_text or any(ch.isspace() for ch in code_text):
        return False
    if not PATH_LIKE_CODE_RE.search(code_text):
        return False
    label_path = code_text.partition("#")[0]
    if not label_path:
        return False
    # 1. Exact resolution relative to rel_path or repo root.
    source_dir = posixpath.dirname(rel_path)
    rel_candidate = _normalize_repo_rel(posixpath.normpath(posixpath.join(source_dir, label_path)))
    if path_to_canonical.get(rel_candidate, rel_candidate) == canonical_target:
        return True
    root_candidate = _normalize_repo_rel(posixpath.normpath(label_path))
    if path_to_canonical.get(root_candidate, root_candidate) == canonical_target:
        return True
    # 2. Bare filename label (e.g. [`README.md`](../README.md), [`workflow-pilot.md`](../workflow-pilot.md))
    # matching the exact basename of the target or its canonical counterpart.
    if "/" not in label_path and "\\" not in label_path:
        if label_path in (posixpath.basename(resolved_target), posixpath.basename(canonical_target)):
            return True
    return False


def _extract_canonical_inline_tokens(
    text: str,
    rel_path: str,
    root: str,
    path_to_canonical: dict[str, str],
) -> Counter:
    """Extract canonicalized inline code tokens, verifying path-labeled links against targets."""
    cd = _load_check_docs()
    tokens = Counter()

    def _replace_code_link(match: re.Match) -> str:
        code_text = _normalize_inline_code_text(match.group(1))
        target = match.group(2)
        if not cd._is_external(target):
            resolved = _resolve_internal_target_path(rel_path, target)
            canonical = path_to_canonical.get(resolved, resolved)
            if _code_label_matches_target(
                code_text, rel_path, resolved, canonical, root, path_to_canonical
            ):
                tokens[f"path:{canonical}"] += 1
                return f"[]({target})"
        return match.group(0)

    remaining = INLINE_CODE_LINK_RE.sub(_replace_code_link, text)
    for tok in _extract_inline_code_spans(remaining):
        tokens[_canonicalize_code_token(tok, rel_path, root, path_to_canonical)] += 1
    return tokens


def _canonicalize_external_url(
    url: str,
    wiki_home_urls: dict[str, str],
    repo_url: str,
    wiki_projects_urls: dict[str, str] | None = None,
) -> str:
    """Normalize locale-paired GitHub Wiki Home and Projects URLs to shared canonical keys."""
    cleaned = url.rstrip("/")
    wiki_root = f"{repo_url.rstrip('/')}/wiki"
    if cleaned == wiki_root or cleaned in wiki_home_urls.values():
        return "wiki:home"
    if wiki_projects_urls and cleaned in wiki_projects_urls.values():
        return "wiki:projects"
    return url


def _resolve_internal_target_path(rel_path: str, target: str) -> str:
    if target.startswith("#"):
        return rel_path
    path_part = target.split("#", 1)[0]
    path_part = urllib.parse.unquote(path_part)
    source_dir = posixpath.dirname(rel_path)
    return _normalize_repo_rel(posixpath.normpath(posixpath.join(source_dir, path_part)))


def _extract_issue_and_tc_refs(stripped_text: str) -> Counter:
    """Extract issue/PR (#NNN) and tester-case (TC-...) references from prose."""
    cd = _load_check_docs()
    text = _strip_inline_code_spans(stripped_text)
    # Remove URLs and inline link destinations so URL fragments or PR numbers in URLs
    # are checked via the link/URL parity check instead of double-counted here.
    text = cd.URL_RE.sub(" ", text)
    text = re.sub(r"\]\([^)]*\)", "]", text)
    refs = Counter()
    for m in ISSUE_REF_RE.finditer(text):
        refs[f"#{m.group(1)}"] += 1
    for m in TEST_CASE_REF_RE.finditer(text):
        refs[m.group(0)] += 1
    return refs


# ---------------------------------------------------------------------------
# Language switcher verification
# ---------------------------------------------------------------------------

def expected_switcher_line(
    rel_path: str,
    locale: str,
    loc_map: dict[str, str],
    locale_labels: dict[str, str],
) -> str:
    """Build the canonical reciprocal language-switcher line for ``rel_path``."""
    cur_dir = posixpath.dirname(rel_path) or "."
    parts = []
    for loc in SUPPORTED_LOCALES:
        label = locale_labels.get(loc, DEFAULT_LOCALE_LABELS[loc])
        if loc == locale:
            parts.append(f"**{label}**")
        else:
            rel_target = posixpath.relpath(loc_map[loc], cur_dir)
            parts.append(f"[{label}]({rel_target})")
    return "🌐 " + " | ".join(parts)


def _check_language_switcher(
    rel_path: str,
    locale: str,
    stripped_text: str,
    loc_map: dict[str, str],
    locale_labels: dict[str, str],
) -> tuple[list[Finding], int | None]:
    """Verify reciprocal top language-switcher bar before the first ``##`` heading.

    ``stripped_text`` must already have fenced code blocks blanked (preserving
    1-based line numbers). Returns ``(findings, switcher_lineno_or_None)`` so
    callers blank only the single validated switcher line, never lines in later
    sections.
    """
    findings: list[Finding] = []
    cd = _load_check_docs()
    lines = stripped_text.split("\n")
    switcher_lines: list[tuple[int, str]] = []
    for lineno, line in enumerate(lines, start=1):
        heading = cd.parse_atx_heading(line)
        if heading is not None and heading[0] >= 2:
            break
        if _is_switcher_line(line):
            switcher_lines.append((lineno, line.strip()))
    expected = expected_switcher_line(rel_path, locale, loc_map, locale_labels)
    if not switcher_lines:
        findings.append(Finding(
            rel_path, 1,
            f"missing top language switcher bar before first section; expected: {expected}",
        ))
        return findings, None
    if len(switcher_lines) > 1:
        findings.append(Finding(
            rel_path, switcher_lines[1][0],
            "duplicate top language switcher bar",
        ))
    lineno, actual = switcher_lines[0]
    if actual != expected:
        findings.append(Finding(
            rel_path, lineno,
            f"language switcher bar out of sync; expected {expected!r}, got {actual!r}",
        ))
        return findings, None
    return findings, lineno


# ---------------------------------------------------------------------------
# Locale script & placeholder hygiene
# ---------------------------------------------------------------------------

_GRADO_PORTAL_LINK_RE = re.compile(
    r"\[[^\]]*\]\((?:https://github\.com/laqieer/fireemblem8-expansion/wiki/)?Restoration-of-Grado-[^)]+\)"
)
_GRADO_JA_PORTAL_LINK_RE = re.compile(
    r"\[[^\]]*\]\((?:https://github\.com/laqieer/fireemblem8-expansion/wiki/)?Restoration-of-Grado-JA[^)]*\)"
)


def _strip_allowlisted_cross_locale_tokens(text: str, strip_all_grado: bool = True) -> str:
    cleaned = _GRADO_PORTAL_LINK_RE.sub("", text) if strip_all_grado else _GRADO_JA_PORTAL_LINK_RE.sub("", text)
    for allowed in ALLOWED_CROSS_LOCALE_NAMES:
        cleaned = cleaned.replace(allowed, "")
    return cleaned


def _check_locale_hygiene(
    rel_path: str,
    locale: str,
    stripped_text: str,
    switcher_line: int | None = None,
) -> list[Finding]:
    """Check script authenticity and placeholder absence on fence-stripped ``stripped_text``."""
    findings: list[Finding] = []
    no_switcher = _blank_line_number(stripped_text, switcher_line, start_line=1)
    prose_no_code = _strip_inline_code_spans(no_switcher)

    # Strip allowlisted cross-locale names and Grado portal links BEFORE testing
    # script presence so a verbatim English README/Home copy cannot satisfy HAN_RE/KANA_RE.
    effective_prose = _strip_allowlisted_cross_locale_tokens(prose_no_code, strip_all_grado=True)
    zh_leak_prose = _strip_allowlisted_cross_locale_tokens(prose_no_code, strip_all_grado=False)

    if locale == "ja":
        if not KANA_RE.search(effective_prose):
            findings.append(Finding(
                rel_path, 0,
                "Japanese document contains no Hiragana/Katakana prose (appears untranslated)",
            ))
    elif locale == "zh-Hans":
        if not HAN_RE.search(effective_prose):
            findings.append(Finding(
                rel_path, 0,
                "Simplified Chinese document contains no Han prose (appears untranslated)",
            ))
        for lineno, line in enumerate(zh_leak_prose.split("\n"), start=1):
            if KANA_RE.search(line):
                findings.append(Finding(
                    rel_path, lineno,
                    "Simplified Chinese document leaks Japanese kana outside language names",
                ))
    elif locale == "en":
        for lineno, line in enumerate(effective_prose.split("\n"), start=1):
            if CJK_RE.search(line):
                findings.append(Finding(
                    rel_path, lineno,
                    "English document leaks unexpected CJK characters outside language switcher/names",
                ))

    if locale in TRANSLATED_LOCALES:
        for lineno, line in enumerate(prose_no_code.split("\n"), start=1):
            m = PLACEHOLDER_RE.search(line)
            if m:
                findings.append(Finding(
                    rel_path, lineno,
                    f"translated document contains placeholder token {m.group(0)!r}",
                ))
    return findings


def _extract_reference_link_targets_in_section(
    section_stripped: str,
    ref_defs: dict,
    ref_def_lines: set[int],
    section_body_start_line: int,
) -> list[tuple[int, str]]:
    """Resolve reference-style Markdown link/image usages in one section against document defs."""
    cd = _load_check_docs()
    results: list[tuple[int, str]] = []
    if not ref_defs:
        return results
    lines = section_stripped.split("\n")
    for rel_ln, raw_line in enumerate(lines, start=1):
        abs_ln = section_body_start_line + rel_ln - 1
        if abs_ln in ref_def_lines:
            continue
        blanked = cd.blank_inline_code_spans(raw_line)
        for m in cd.REF_USE_RE.finditer(blanked):
            raw_label = m.group(2) if m.group(2).strip() else m.group(1)
            norm = cd.normalize_reference_label(raw_label)
            defn = ref_defs.get(norm)
            if defn is not None and defn[0]:
                results.append((rel_ln, defn[0]))
    return results


# ---------------------------------------------------------------------------
# Per-document structural & technical-fact parity check
# ---------------------------------------------------------------------------

def _extract_section_internal_and_external_links(
    sec: Section,
    stripped_body: str,
    body_start_line: int,
    ref_defs: dict,
    ref_def_lines: set[int],
) -> tuple[list[tuple[int, str]], list[tuple[int, str]]]:
    """Extract inline/reference internal links and external URLs from BOTH heading and body.

    Returns ``(internal_targets, external_urls)`` where every entry carries its
    exact 1-based source line number in the file.
    """
    cd = _load_check_docs()
    internal: list[tuple[int, str]] = []
    external: list[tuple[int, str]] = []

    sources: list[tuple[int, str]] = []
    if sec.heading:
        sources.append((sec.line, sec.heading))
    sources.append((body_start_line, stripped_body))

    for start_ln, text in sources:
        for rel_ln, target in cd.extract_internal_link_targets(text):
            abs_ln = start_ln + rel_ln - 1
            if not cd._is_external(target):
                internal.append((abs_ln, target))
        for rel_ln, url in cd.extract_external_urls(text):
            external.append((start_ln + rel_ln - 1, url))
        for rel_ln, target in _extract_reference_link_targets_in_section(
            text, ref_defs, ref_def_lines, start_ln
        ):
            abs_ln = start_ln + rel_ln - 1
            if cd._is_external(target):
                external.append((abs_ln, target))
            else:
                internal.append((abs_ln, target))
    return internal, external


def _heading_index_by_slug(
    root: str,
    rel_path: str,
    cache: dict[str, dict[str, int]],
) -> dict[str, int]:
    """Return ``{heading_slug: 0-based heading ordinal}`` for a Markdown file."""
    if rel_path in cache:
        return cache[rel_path]
    cd = _load_check_docs()
    mapping: dict[str, int] = {}
    abs_p = _safe_resolve_under_root(root, rel_path)
    if abs_p is not None and os.path.isfile(abs_p) and cd.is_recognized_markdown_path(rel_path):
        try:
            slugs = cd.compute_heading_slugs(cd.strip_fenced_blocks(cd.read_text(abs_p)))
            for idx, slug in enumerate(slugs):
                mapping[slug] = idx
        except cd.DocsCheckError:
            mapping = {}
    cache[rel_path] = mapping
    return mapping


def _canonicalize_internal_link_key(
    root: str,
    source_path: str,
    target: str,
    canonical_to_locales: dict[str, dict[str, str]],
    path_to_canonical: dict[str, str],
    heading_index_cache: dict[str, dict[str, int]],
) -> tuple[str, str, str]:
    """Return ``(resolved_path, canonical_path, canonical_link_key_with_fragment)``.

    Fragments pointing into registered trilingual documents are mapped to their
    0-based heading ordinal so localized heading anchors compare semantically
    across ``en``/``ja``/``zh-Hans``; fragments pointing into English-only
    targets are preserved verbatim.
    """
    resolved = _resolve_internal_target_path(source_path, target)
    canonical = path_to_canonical.get(resolved, resolved)
    if "#" not in target:
        return resolved, canonical, canonical
    frag = target.split("#", 1)[1]
    if not frag:
        return resolved, canonical, canonical
    if canonical in canonical_to_locales:
        idx = _heading_index_by_slug(root, resolved, heading_index_cache).get(frag)
        if idx is not None:
            return resolved, canonical, f"{canonical}#heading:{idx}"
        return resolved, canonical, f"{canonical}#missing:{frag}"
    return resolved, canonical, f"{canonical}#{frag}"


def _check_document_parity(
    root: str,
    doc: dict,
    canonical_to_locales: dict[str, dict[str, str]],
    path_to_canonical: dict[str, str],
    locale_labels: dict[str, str],
    wiki_home_urls: dict[str, str],
    repo_url: str,
    heading_index_cache: dict[str, dict[str, int]] | None = None,
    wiki_projects_urls: dict[str, str] | None = None,
) -> list[Finding]:
    cd = _load_check_docs()
    findings: list[Finding] = []
    if heading_index_cache is None:
        heading_index_cache = {}
    loc_map: dict[str, str] = doc["locales"]
    sections_by_loc: dict[str, list[Section]] = {}
    switcher_line_by_loc: dict[str, int | None] = {}
    ref_defs_by_loc: dict[str, dict] = {}
    ref_def_lines_by_loc: dict[str, set[int]] = {}
    fence_broken = False

    for loc in SUPPORTED_LOCALES:
        rel = loc_map[loc]
        abs_p = _safe_resolve_under_root(root, rel)
        if abs_p is None or not os.path.isfile(abs_p):
            return findings  # Already reported by manifest validation.
        text = cd.read_text(abs_p)
        try:
            stripped_doc = cd.strip_fenced_blocks(text)
        except cd.DocsCheckError as exc:
            findings.append(Finding(rel, 0, str(exc)))
            fence_broken = True
            continue
        sw_findings, sw_lineno = _check_language_switcher(rel, loc, stripped_doc, loc_map, locale_labels)
        findings.extend(sw_findings)
        switcher_line_by_loc[loc] = sw_lineno
        findings.extend(_check_locale_hygiene(rel, loc, stripped_doc, switcher_line=sw_lineno))
        blanked_lines = [cd.blank_inline_code_spans(ln) for ln in stripped_doc.split("\n")]
        ref_defs, _ref_issues, def_lines = cd.extract_reference_definitions(blanked_lines)
        ref_defs_by_loc[loc] = ref_defs
        ref_def_lines_by_loc[loc] = def_lines
        sections_by_loc[loc] = _split_sections(text)

    if fence_broken or CANONICAL_LOCALE not in sections_by_loc:
        return findings

    en_path = loc_map[CANONICAL_LOCALE]
    en_sections = sections_by_loc[CANONICAL_LOCALE]
    en_levels = [s.level for s in en_sections]
    en_sw_line = switcher_line_by_loc.get(CANONICAL_LOCALE)
    en_ref_defs = ref_defs_by_loc.get(CANONICAL_LOCALE, {})
    en_ref_def_lines = ref_def_lines_by_loc.get(CANONICAL_LOCALE, set())

    # Check canonical English external Wiki Home/Projects links once per section so wrong-locale links fail closed.
    en_wiki_root = f"{repo_url.rstrip('/')}/wiki"
    en_allowed_wiki_homes = {en_wiki_root}
    if CANONICAL_LOCALE in wiki_home_urls:
        en_allowed_wiki_homes.add(wiki_home_urls[CANONICAL_LOCALE])
    en_expected_wiki_home = wiki_home_urls.get(CANONICAL_LOCALE, en_wiki_root)
    en_expected_projects = wiki_projects_urls.get(CANONICAL_LOCALE) if wiki_projects_urls else None
    for en_sec in en_sections:
        en_body_start = en_sec.line + (1 if en_sec.level > 0 else 0)
        en_stripped = _blank_line_number(
            cd.strip_fenced_blocks(en_sec.body), en_sw_line, start_line=en_body_start
        )
        _en_int_e, en_ext_e = _extract_section_internal_and_external_links(
            en_sec, en_stripped, en_body_start, en_ref_defs, en_ref_def_lines
        )
        en_urls = [u for _ln, u in en_ext_e]
        en_dist_homes = {
            u.rstrip("/")
            for u in en_urls
            if _canonicalize_external_url(u, wiki_home_urls, repo_url, wiki_projects_urls) == "wiki:home"
        }
        en_dist_projects = {
            u.rstrip("/")
            for u in en_urls
            if _canonicalize_external_url(u, wiki_home_urls, repo_url, wiki_projects_urls) == "wiki:projects"
        }
        for abs_ln, url in en_ext_e:
            canon_url = _canonicalize_external_url(url, wiki_home_urls, repo_url, wiki_projects_urls)
            if (
                canon_url == "wiki:home"
                and len(en_dist_homes) <= 1
                and url.rstrip("/") not in en_allowed_wiki_homes
            ):
                findings.append(Finding(
                    en_path, abs_ln,
                    f"wiki portal link {url!r} should target English wiki home "
                    f"{en_expected_wiki_home!r}",
                ))
            elif (
                canon_url == "wiki:projects"
                and en_expected_projects
                and len(en_dist_projects) <= 1
                and url.rstrip("/") != en_expected_projects
            ):
                findings.append(Finding(
                    en_path, abs_ln,
                    f"wiki projects link {url!r} should target localized wiki projects page "
                    f"{en_expected_projects!r}",
                ))

    for loc in TRANSLATED_LOCALES:
        if loc not in sections_by_loc:
            continue
        tr_path = loc_map[loc]
        tr_sections = sections_by_loc[loc]
        tr_levels = [s.level for s in tr_sections]
        tr_sw_line = switcher_line_by_loc.get(loc)
        tr_ref_defs = ref_defs_by_loc.get(loc, {})
        tr_ref_def_lines = ref_def_lines_by_loc.get(loc, set())
        if tr_levels != en_levels:
            findings.append(Finding(
                tr_path, 0,
                f"heading hierarchy mismatch against {en_path}: "
                f"expected levels {en_levels}, got {tr_levels}",
            ))
            continue

        for en_sec, tr_sec in zip(en_sections, tr_sections):
            sec_tag = (
                f"section #{en_sec.index} ({en_sec.heading!r})"
                if en_sec.heading
                else f"section #{en_sec.index} (preamble)"
            )

            # 1. Fenced code block parity (language + exact code lines).
            en_fences = _extract_fenced_blocks(en_sec.body)
            tr_fences = _extract_fenced_blocks(tr_sec.body)
            if tr_fences != en_fences:
                findings.append(Finding(
                    tr_path, tr_sec.line,
                    f"fenced code blocks in {sec_tag} differ from {en_path} "
                    f"(expected {len(en_fences)} matching block(s), got {len(tr_fences)})",
                ))

            # Prepare fence-stripped bodies, blanking ONLY the single validated top switcher line.
            en_body_start = en_sec.line + (1 if en_sec.level > 0 else 0)
            tr_body_start = tr_sec.line + (1 if tr_sec.level > 0 else 0)
            en_stripped = _blank_line_number(
                cd.strip_fenced_blocks(en_sec.body), en_sw_line, start_line=en_body_start
            )
            tr_stripped = _blank_line_number(
                cd.strip_fenced_blocks(tr_sec.body), tr_sw_line, start_line=tr_body_start
            )

            # 2. Inline technical code-span parity (including heading inline code).
            en_tokens = _extract_canonical_inline_tokens(
                en_sec.heading + "\n" + en_stripped, en_path, root, path_to_canonical
            )
            tr_tokens = _extract_canonical_inline_tokens(
                tr_sec.heading + "\n" + tr_stripped, tr_path, root, path_to_canonical
            )
            if tr_tokens != en_tokens:
                missing = list((en_tokens - tr_tokens).elements())
                extra = list((tr_tokens - en_tokens).elements())
                findings.append(Finding(
                    tr_path, tr_sec.line,
                    f"inline technical tokens in {sec_tag} out of sync with {en_path}: "
                    f"missing={missing[:8]}, extra={extra[:8]}",
                ))

            # 3. Markdown table geometry parity (columns & data rows).
            en_tables = _extract_tables(en_stripped)
            tr_tables = _extract_tables(tr_stripped)
            if tr_tables != en_tables:
                findings.append(Finding(
                    tr_path, tr_sec.line,
                    f"Markdown table geometry in {sec_tag} differs from {en_path}: "
                    f"expected {en_tables}, got {tr_tables}",
                ))

            # 4 & 5. Canonical internal link + fragment parity AND external URL parity (heading + body, inline + reference-style).
            en_int_entries, en_ext_entries = _extract_section_internal_and_external_links(
                en_sec, en_stripped, en_body_start, en_ref_defs, en_ref_def_lines
            )
            tr_int_entries, tr_ext_entries = _extract_section_internal_and_external_links(
                tr_sec, tr_stripped, tr_body_start, tr_ref_defs, tr_ref_def_lines
            )

            en_internal = Counter()
            for _abs_ln, target in en_int_entries:
                _resolved, _canonical, link_key = _canonicalize_internal_link_key(
                    root, en_path, target, canonical_to_locales, path_to_canonical, heading_index_cache
                )
                en_internal[link_key] += 1

            tr_internal = Counter()
            for abs_ln, target in tr_int_entries:
                resolved, canonical, link_key = _canonicalize_internal_link_key(
                    root, tr_path, target, canonical_to_locales, path_to_canonical, heading_index_cache
                )
                tr_internal[link_key] += 1
                # Enforce locale-preferred internal linking when a mirror exists.
                mirror = canonical_to_locales.get(canonical, {}).get(loc)
                if mirror and resolved != mirror:
                    findings.append(Finding(
                        tr_path, abs_ln,
                        f"internal link {target!r} points to {resolved!r} instead of "
                        f"localized counterpart {mirror!r}",
                    ))

            if tr_internal != en_internal:
                missing = list((en_internal - tr_internal).elements())
                extra = list((tr_internal - en_internal).elements())
                findings.append(Finding(
                    tr_path, tr_sec.line,
                    f"internal link targets in {sec_tag} out of sync with {en_path}: "
                    f"missing={missing[:8]}, extra={extra[:8]}",
                ))

            en_raw_urls = [url for _abs_ln, url in en_ext_entries]
            en_distinct_wiki_homes = {
                url.rstrip("/")
                for url in en_raw_urls
                if _canonicalize_external_url(url, wiki_home_urls, repo_url, wiki_projects_urls) == "wiki:home"
            }
            en_distinct_wiki_projects = {
                url.rstrip("/")
                for url in en_raw_urls
                if _canonicalize_external_url(url, wiki_home_urls, repo_url, wiki_projects_urls) == "wiki:projects"
            }
            en_ext = Counter(
                _canonicalize_external_url(url, wiki_home_urls, repo_url, wiki_projects_urls)
                for url in en_raw_urls
            )

            tr_ext = Counter()
            expected_loc_wiki = wiki_home_urls.get(loc)
            expected_loc_projects = wiki_projects_urls.get(loc) if wiki_projects_urls else None
            for abs_ln, url in tr_ext_entries:
                canon_url = _canonicalize_external_url(url, wiki_home_urls, repo_url, wiki_projects_urls)
                tr_ext[canon_url] += 1
                if (
                    canon_url == "wiki:home"
                    and expected_loc_wiki
                    and len(en_distinct_wiki_homes) <= 1
                    and url.rstrip("/") != expected_loc_wiki
                ):
                    findings.append(Finding(
                        tr_path, abs_ln,
                        f"wiki portal link {url!r} should target localized wiki home "
                        f"{expected_loc_wiki!r}",
                    ))
                elif (
                    canon_url == "wiki:projects"
                    and expected_loc_projects
                    and len(en_distinct_wiki_projects) <= 1
                    and url.rstrip("/") != expected_loc_projects
                ):
                    findings.append(Finding(
                        tr_path, abs_ln,
                        f"wiki projects link {url!r} should target localized wiki projects page "
                        f"{expected_loc_projects!r}",
                    ))

            if tr_ext != en_ext:
                missing = list((en_ext - tr_ext).elements())
                extra = list((tr_ext - en_ext).elements())
                findings.append(Finding(
                    tr_path, tr_sec.line,
                    f"external URLs in {sec_tag} out of sync with {en_path}: "
                    f"missing={missing[:8]}, extra={extra[:8]}",
                ))

            # 6. Issue/PR & tester-case reference parity.
            en_refs = _extract_issue_and_tc_refs(en_sec.heading + "\n" + en_stripped)
            tr_refs = _extract_issue_and_tc_refs(tr_sec.heading + "\n" + tr_stripped)
            if tr_refs != en_refs:
                missing = list((en_refs - tr_refs).elements())
                extra = list((tr_refs - en_refs).elements())
                findings.append(Finding(
                    tr_path, tr_sec.line,
                    f"issue/case references in {sec_tag} out of sync with {en_path}: "
                    f"missing={missing[:8]}, extra={extra[:8]}",
                ))

    return findings


# ---------------------------------------------------------------------------
# Orphan translated file detection
# ---------------------------------------------------------------------------

def _check_orphan_translations(
    manifest: dict,
    markdown_files: list[str],
) -> list[Finding]:
    findings: list[Finding] = []
    registered_paths: set[str] = set()
    documents = manifest.get("documents", [])
    if isinstance(documents, list):
        for doc in documents:
            if not isinstance(doc, dict):
                continue
            loc_map = doc.get("locales")
            if isinstance(loc_map, dict):
                for val in loc_map.values():
                    if isinstance(val, str):
                        registered_paths.add(val)

    raw_roots = manifest.get("localized_roots", [])
    localized_roots = tuple(
        r.rstrip("/") + "/"
        for r in (raw_roots if isinstance(raw_roots, list) else [])
        if isinstance(r, str) and r.strip()
    )
    for path in markdown_files:
        norm = _normalize_repo_rel(path)
        if any(norm.startswith(prefix) for prefix in localized_roots):
            if norm not in registered_paths:
                findings.append(Finding(
                    norm, 0,
                    f"unregistered localized Markdown file under localized_roots; "
                    f"register it in {MANIFEST_PATH}",
                ))
        elif ROOT_TRANSLATED_README_RE.match(norm):
            if norm not in registered_paths:
                findings.append(Finding(
                    norm, 0,
                    f"unregistered localized root README {norm!r}; "
                    f"register it in {MANIFEST_PATH}",
                ))
    return findings


# ---------------------------------------------------------------------------
# Single-source Trilingual Wiki Framework Portal Generator & Validator
# ---------------------------------------------------------------------------

def _quote_repo_url_path(rel_path: str) -> str:
    """Percent-encode a repo-relative path or ref for safe Markdown/URL embedding while preserving '/'."""
    return urllib.parse.quote(rel_path, safe="/")


def _wiki_doc_url(
    canonical_doc: str,
    locale: str,
    canonical_to_locales: dict[str, dict[str, str]],
    repo_url: str,
    branch: str,
) -> tuple[str, bool]:
    """Return ``(blob_url, is_translated_in_locale)`` for a repository doc."""
    encoded_branch = _quote_repo_url_path(branch)
    loc_map = canonical_to_locales.get(canonical_doc)
    if loc_map and locale in loc_map:
        return (
            f"{repo_url.rstrip('/')}/blob/{encoded_branch}/{_quote_repo_url_path(loc_map[locale])}",
            True,
        )
    return (
        f"{repo_url.rstrip('/')}/blob/{encoded_branch}/{_quote_repo_url_path(canonical_doc)}",
        locale == CANONICAL_LOCALE,
    )


def _esc_md_alt(text: str) -> str:
    """Escape literal backslashes in validated single-line image alt text so trailing '\\' cannot escape ']'."""
    return text.replace("\\", "\\\\")


def _esc_md_cell(text: str) -> str:
    """Escape pipes and collapse embedded line breaks for safe GFM table cells."""
    return re.sub(r"\s*\r?\n\s*", " ", text).replace("|", "\\|").strip()


def _esc_md_table_url(url: str) -> str:
    """Percent-encode characters that break Markdown link destinations or GFM table cells."""
    return url.replace("|", "%7C").replace("(", "%28").replace(")", "%29")


def _render_wiki_home_switcher(locale: str, home_pages: dict[str, str], locale_labels: dict[str, str]) -> str:
    parts = []
    for loc in SUPPORTED_LOCALES:
        label = locale_labels.get(loc, DEFAULT_LOCALE_LABELS[loc])
        if loc == locale:
            parts.append(f"**{label}**")
        else:
            parts.append(f"[{label}]({home_pages[loc]})")
    return "🌐 " + " | ".join(parts)


def render_wiki_framework_pages(root: str) -> dict[str, str]:
    """Deterministically render ``Home.md``, ``Home-JA.md``, ``Home-ZH.md``, and ``_Sidebar.md``."""
    manifest, m_findings = load_manifest(root)
    portal, p_findings = load_wiki_portal(root)
    if m_findings or p_findings or manifest is None or portal is None:
        msgs = [f"{f.file}: {f.message}" for f in (m_findings + p_findings)]
        raise ValueError("Cannot render wiki framework pages: " + "; ".join(msgs))

    canonical_to_locales, _p2c, _p2l = build_locale_maps(manifest)
    locale_labels = manifest.get("locale_labels", DEFAULT_LOCALE_LABELS)
    repo_url = portal["repo_url"].rstrip("/")
    branch = portal["branch"]
    home_pages = portal["home_pages"]
    projects_pages = portal["projects_pages"]
    en_suffix = portal.get("english_only_suffix", {"en": "", "ja": "（英語）", "zh-Hans": "（英文）"})
    issues_url = f"{repo_url}/issues/new/choose"
    template_url = f"{repo_url}/generate"
    banner_url = (
        f"{repo_url}/raw/{_quote_repo_url_path(branch)}/"
        f"{_quote_repo_url_path(portal['social_preview_image'])}"
    )

    pages: dict[str, str] = {}

    for loc in SUPPORTED_LOCALES:
        c = portal["home_copy"][loc]
        docs_index_url, _ = _wiki_doc_url("docs/README.md", loc, canonical_to_locales, repo_url, branch)
        template_doc_url, _ = _wiki_doc_url(portal["template_doc"], loc, canonical_to_locales, repo_url, branch)
        switcher = _render_wiki_home_switcher(loc, home_pages, locale_labels)

        lines: list[str] = [
            f"# {c['title']}",
            "",
            switcher,
            "",
            f"![{_esc_md_alt(c['banner_alt'])}]({banner_url})",
            "",
            c["welcome"].format(repo_url=repo_url, template_url=template_url),
            "",
            f"> {c['policy']}",
            "",
            f"## {c['grado_heading']}",
            "",
            c["grado_intro"],
            "",
            f"| {' | '.join(_esc_md_cell(h) for h in c['grado_table_headers'])} |",
            "| --- | --- | --- |",
        ]
        for gp in portal["grado_portals"]:
            hl = " · ".join(f"[{_esc_md_cell(lbl)}]({slug})" for lbl, slug in gp["highlights"])
            lines.append(
                f"| {_esc_md_cell(gp['lang_label'])} | [{_esc_md_cell(gp['portal_title'])}]({gp['portal_slug']}) | {hl} |"
            )

        lines.extend([
            "",
            f"## {c['template_heading']}",
            "",
            c["template_intro"].format(repo_url=repo_url, template_url=template_url),
            "",
            "```bash",
            *portal["template_command"].splitlines(),
            "```",
            "",
            c["template_body"].format(
                repo_url=repo_url,
                template_url=template_url,
                template_doc_url=template_doc_url,
                projects_page_slug=projects_pages[loc],
            ),
            "",
            f"## {c['quickstart_heading']}",
            "",
            c["quickstart_intro"],
            "",
            "```bash",
            portal["quickstart_command"],
            "```",
            "",
            c["quickstart_body"],
            "",
        ])
        for item in portal["quickstart_links"]:
            url, is_tr = _wiki_doc_url(item["doc"], loc, canonical_to_locales, repo_url, branch)
            suffix = "" if is_tr else en_suffix.get(loc, "")
            lines.append(f"- [{item['label'][loc]}{suffix}]({url})")

        lines.extend([
            "",
            f"## {c['contributor_heading']}",
            "",
            f"| {' | '.join(_esc_md_cell(h) for h in c['contributor_headers'])} |",
            "| --- | --- |",
        ])
        joiner = re.sub(r"\r?\n", " ", c["joiner"]).replace("|", "\\|")
        for row in portal["contributor_paths"]:
            rendered_links = []
            for lk in row["links"]:
                url, is_tr = _wiki_doc_url(lk["doc"], loc, canonical_to_locales, repo_url, branch)
                suffix = "" if is_tr else en_suffix.get(loc, "")
                rendered_links.append(f"[{_esc_md_cell(lk['label'][loc] + suffix)}]({_esc_md_table_url(url)})")
            lines.append(f"| {_esc_md_cell(row['goal'][loc])} | {joiner.join(rendered_links)} |")

        lines.extend([
            "",
            f"## {c['lanes_heading']}",
            "",
            f"- {c['lane_supported']}",
            f"- {c['lane_archival']}",
            "",
            c["index_note"].format(docs_index_url=docs_index_url),
            "",
            c["projects_link_note"].format(projects_page_slug=projects_pages[loc]),
            "",
            f"## {c['legal_heading']}",
            "",
            c["legal_p1"],
            "",
            c["legal_p2"],
            "",
        ])
        for item in portal["governance_links"]:
            url, is_tr = _wiki_doc_url(item["doc"], loc, canonical_to_locales, repo_url, branch)
            suffix = "" if is_tr else en_suffix.get(loc, "")
            lines.append(f"- [{item['label'][loc]}{suffix}]({url})")

        pages[f"{home_pages[loc]}.md"] = "\n".join(lines) + "\n"

    # Render trilingual Projects Built on Fire Emblem 8 Expansion pages
    for loc in SUPPORTED_LOCALES:
        pc = portal["projects_copy"][loc]
        p_switcher = (
            f"{_render_wiki_home_switcher(loc, projects_pages, locale_labels)} · "
            f"[{pc['back_to_home']}]({home_pages[loc]})"
        )
        plines: list[str] = [
            f"# {pc['title']}",
            "",
            p_switcher,
            "",
            pc["intro"].format(repo_url=repo_url),
            "",
            f"## {pc['list_heading']}",
            "",
            f"| {' | '.join(_esc_md_cell(h) for h in pc['table_headers'])} |",
            "| --- | --- | --- | --- | --- |",
        ]
        src_label = _esc_md_cell(pc["source_label"])
        wiki_label = _esc_md_cell(pc["wiki_label"])
        for proj in portal["projects_list"]:
            link_parts: list[str] = []
            if proj.get("source_doc"):
                src_url, _ = _wiki_doc_url(proj["source_doc"], loc, canonical_to_locales, repo_url, branch)
                link_parts.append(f"[{src_label}]({_esc_md_table_url(src_url)})")
            if proj.get("url"):
                link_parts.append(f"[{src_label}]({_esc_md_table_url(proj['url'])})")
            if proj.get("wiki_slugs"):
                link_parts.append(f"[{wiki_label}]({proj['wiki_slugs'][loc]})")
            plines.append(
                f"| **{_esc_md_cell(proj['name'][loc])}** | {_esc_md_cell(proj['kind'][loc])} | "
                f"{_esc_md_cell(proj['languages'])} | {_esc_md_cell(proj['summary'][loc])} | {' · '.join(link_parts)} |"
            )

        plines.extend([
            "",
            f"## {pc['submit_heading']}",
            "",
            pc["submit_intro"],
            "",
        ])
        for idx, step in enumerate(pc["submit_steps"], start=1):
            plines.append(f"{idx}. {step.format(issues_url=issues_url)}")
        plines.extend([
            "",
            f"> {pc['legal_note']}",
        ])
        pages[f"{projects_pages[loc]}.md"] = "\n".join(plines) + "\n"

    # Render trilingual _Sidebar.md
    sidebar: list[str] = [
        "**Fire Emblem 8 Expansion**",
        "",
        f"- [Home (English)]({home_pages['en']})",
        f"- [日本語ホーム]({home_pages['ja']})",
        f"- [简体中文首页]({home_pages['zh-Hans']})",
        f"- [Use this template]({template_url})",
        f"- [Projects built on this framework]({projects_pages['en']}) ([日本語]({projects_pages['ja']}) · [简体中文]({projects_pages['zh-Hans']}))",
        "",
        "**Restoration of Grado Wiki**",
        "",
        "- 🇨🇳 [简体中文首页](Restoration-of-Grado-ZH)",
        "  - [与原版区别](Restoration-of-Grado-ZH-Differences) · [人物加入](Restoration-of-Grado-ZH-Characters-Recruitment) · [能力](Restoration-of-Grado-ZH-Characters-Stats) · [成长](Restoration-of-Grado-ZH-Characters-Growths)",
        "  - [职业](Restoration-of-Grado-ZH-Classes) · [道具](Restoration-of-Grado-ZH-Items) · [商店宝箱](Restoration-of-Grado-ZH-Shops-Chests)",
        "  - [支援](Restoration-of-Grado-ZH-Supports) · [公式](Restoration-of-Grado-ZH-Mechanics) · [结局](Restoration-of-Grado-ZH-Choices-Endings)",
        "- 🇬🇧 [English Home](Restoration-of-Grado-EN)",
        "  - [Diffs vs FE8](Restoration-of-Grado-EN-Differences) · [Recruits](Restoration-of-Grado-EN-Characters-Recruitment) · [Stats](Restoration-of-Grado-EN-Characters-Stats) · [Growths](Restoration-of-Grado-EN-Characters-Growths)",
        "  - [Classes](Restoration-of-Grado-EN-Classes) · [Items](Restoration-of-Grado-EN-Items) · [Shops/Chests](Restoration-of-Grado-EN-Shops-Chests)",
        "  - [Supports](Restoration-of-Grado-EN-Supports) · [Formulas](Restoration-of-Grado-EN-Mechanics) · [Endings](Restoration-of-Grado-EN-Choices-Endings)",
        "- 🇯🇵 [日本語トップ](Restoration-of-Grado-JA)",
        "  - [原作との違い](Restoration-of-Grado-JA-Differences) · [加入表](Restoration-of-Grado-JA-Characters-Recruitment) · [初期値](Restoration-of-Grado-JA-Characters-Stats) · [成長率](Restoration-of-Grado-JA-Characters-Growths)",
        "  - [クラス](Restoration-of-Grado-JA-Classes) · [武器道具](Restoration-of-Grado-JA-Items) · [店・宝箱](Restoration-of-Grado-JA-Shops-Chests)",
        "  - [支援](Restoration-of-Grado-JA-Supports) · [計算式](Restoration-of-Grado-JA-Mechanics) · [分岐・ED](Restoration-of-Grado-JA-Choices-Endings)",
        "",
        "**Authoritative repository docs / 公式ドキュメント / 权威仓库文档**",
        "",
    ]
    for item in portal["sidebar_docs"]:
        doc_path = item["doc"]
        en_url, _ = _wiki_doc_url(doc_path, "en", canonical_to_locales, repo_url, branch)
        entry = f"- [{item['label']}]({en_url})"
        loc_map = canonical_to_locales.get(doc_path)
        if loc_map:
            ja_url, _ = _wiki_doc_url(doc_path, "ja", canonical_to_locales, repo_url, branch)
            zh_url, _ = _wiki_doc_url(doc_path, "zh-Hans", canonical_to_locales, repo_url, branch)
            entry += f" ([日本語]({ja_url}) · [简体中文]({zh_url}))"
        sidebar.append(entry)

    pages["_Sidebar.md"] = "\n".join(sidebar) + "\n"
    return pages


WIKI_SLUGS_REL_PATH = "examples/restoration-of-grado/wiki/wiki_slugs.py"
HEX40_RE = re.compile(r"\A[0-9a-f]{40}\Z")
ZERO_SHA = "0" * 40


def get_wiki_home_pages(root: str) -> dict[str, str]:
    """Return the validated ``home_pages`` slug mapping from ``docs/i18n/wiki_portal.json``."""
    portal, p_findings = load_wiki_portal(root)
    if p_findings or portal is None:
        msgs = [f"{f.file}: {f.message}" for f in p_findings]
        raise ValueError("Invalid wiki portal configuration: " + "; ".join(msgs))
    return dict(portal["home_pages"])


def get_wiki_projects_pages(root: str) -> dict[str, str]:
    """Return the validated ``projects_pages`` slug mapping from ``docs/i18n/wiki_portal.json``."""
    portal, p_findings = load_wiki_portal(root)
    if p_findings or portal is None:
        msgs = [f"{f.file}: {f.message}" for f in p_findings]
        raise ValueError("Invalid wiki portal configuration: " + "; ".join(msgs))
    return dict(portal["projects_pages"])


def get_wiki_declared_project_slugs(root: str) -> frozenset[str]:
    """Return all validated ``projects_list[*].wiki_slugs`` values from ``docs/i18n/wiki_portal.json``."""
    portal, p_findings = load_wiki_portal(root)
    if p_findings or portal is None:
        msgs = [f"{f.file}: {f.message}" for f in p_findings]
        raise ValueError("Invalid wiki portal configuration: " + "; ".join(msgs))
    declared: set[str] = set()
    for proj in portal.get("projects_list", []):
        if isinstance(proj, dict) and isinstance(proj.get("wiki_slugs"), dict):
            for slug in proj["wiki_slugs"].values():
                if isinstance(slug, str):
                    declared.add(slug)
    return frozenset(declared)


def _load_grado_wiki_slugs(root: str) -> frozenset[str]:
    """Load the pure-stdlib Restoration of Grado Wiki slug set without optional rendering deps."""
    for base in (root, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))):
        candidate = _safe_resolve_under_root(base, WIKI_SLUGS_REL_PATH)
        if candidate is not None and os.path.isfile(candidate):
            spec = importlib.util.spec_from_file_location("_fe8_wiki_slugs", candidate)
            if spec is not None and spec.loader is not None:
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                return frozenset(mod.all_grado_wiki_slugs())
    return frozenset()


def _check_wiki_portal(
    root: str,
    manifest: dict,
    portal: dict,
    literal_targets=None,
    pattern_targets=None,
) -> list[Finding]:
    """Validate rendered trilingual Wiki portal pages against live repository files and Wiki slugs."""
    cd = _load_check_docs()
    findings: list[Finding] = []
    canonical_to_locales, path_to_canonical, _ = build_locale_maps(manifest)
    repo_url = portal["repo_url"].rstrip("/")
    encoded_branch = _quote_repo_url_path(portal["branch"])
    blob_prefix = f"{repo_url}/blob/{encoded_branch}/"
    raw_prefix = f"{repo_url}/raw/{encoded_branch}/"
    home_pages = portal["home_pages"]
    projects_pages = portal["projects_pages"]

    try:
        pages = render_wiki_framework_pages(root)
    except ValueError as exc:
        return [Finding(WIKI_PORTAL_PATH, 0, str(exc))]

    declared_project_slugs: set[str] = set()
    project_wiki_slug_groups: dict[str, str] = {}
    project_wiki_slug_to_proj: dict[str, dict] = {}
    for proj in portal.get("projects_list", []):
        if isinstance(proj, dict) and isinstance(proj.get("wiki_slugs"), dict):
            pid = proj.get("id", "project")
            for slug in proj["wiki_slugs"].values():
                if isinstance(slug, str):
                    declared_project_slugs.add(slug)
                    project_wiki_slug_groups[slug] = f"wiki:project:{pid}"
                    project_wiki_slug_to_proj[slug] = proj

    base_valid_wiki_slugs = (
        set(home_pages.values())
        | set(projects_pages.values())
        | {"_Sidebar"}
        | set(_load_grado_wiki_slugs(root))
    )
    showcase_valid_wiki_slugs = base_valid_wiki_slugs | declared_project_slugs
    projects_slug_set = set(projects_pages.values())
    heading_index_cache: dict[str, dict[str, int]] = {}

    def _canonicalize_wiki_blob_url(url: str) -> str:
        if url.startswith(raw_prefix):
            raw_path, has_hash, frag_part = url[len(raw_prefix):].partition("#")
            rel = _normalize_repo_rel(posixpath.normpath(urllib.parse.unquote(raw_path)))
            canonical = path_to_canonical.get(rel, rel)
            if not has_hash or not frag_part:
                return f"raw:{canonical}"
            return f"raw:{canonical}#{frag_part}"
        if not url.startswith(blob_prefix):
            return url
        raw_path, has_hash, frag_part = url[len(blob_prefix):].partition("#")
        rel = _normalize_repo_rel(posixpath.normpath(urllib.parse.unquote(raw_path)))
        canonical = path_to_canonical.get(rel, rel)
        if not has_hash or not frag_part:
            return f"blob:{canonical}"
        if canonical in canonical_to_locales:
            idx = _heading_index_by_slug(root, rel, heading_index_cache).get(frag_part)
            if idx is not None:
                return f"blob:{canonical}#heading:{idx}"
            return f"blob:{canonical}#missing:{frag_part}"
        return f"blob:{canonical}#{frag_part}"

    # 0. Enforce 100% Wiki-portal translation coverage: every document linked in
    #    wiki_portal.json (`quickstart_links`, `contributor_paths`, `governance_links`,
    #    `sidebar_docs`) MUST be registered in docs/i18n/manifest.json so no untranslated
    #    English-only document can appear in the trilingual Wiki Home or _Sidebar.
    referenced_portal_docs: set[str] = set()
    if isinstance(portal.get("template_doc"), str):
        referenced_portal_docs.add(portal["template_doc"])
    for list_field in ("quickstart_links", "governance_links", "sidebar_docs"):
        for item in portal.get(list_field, []):
            if isinstance(item, dict) and isinstance(item.get("doc"), str):
                referenced_portal_docs.add(item["doc"])
    for row in portal.get("contributor_paths", []):
        if isinstance(row, dict):
            for lk in row.get("links", []):
                if isinstance(lk, dict) and isinstance(lk.get("doc"), str):
                    referenced_portal_docs.add(lk["doc"])
    for doc_path in sorted(referenced_portal_docs):
        if doc_path not in canonical_to_locales:
            findings.append(Finding(
                WIKI_PORTAL_PATH, 0,
                f"wiki portal references untranslated doc {doc_path!r}; register en/ja/zh-Hans mirrors in {MANIFEST_PATH}",
            ))

    # 1. Verify every repo blob URL (+ fragment), internal Wiki link, and Make target in all 4 Wiki framework pages.
    stripped_pages: dict[str, str] = {}
    rendered_anchors: dict[str, set[str]] = {}
    for page_fn, content in sorted(pages.items()):
        try:
            stripped = cd.strip_fenced_blocks(content)
        except cd.DocsCheckError as exc:
            findings.append(Finding(
                WIKI_PORTAL_PATH, 0,
                f"generated wiki page {page_fn} has malformed fenced code block: {exc}",
            ))
            continue
        stripped_pages[page_fn] = stripped
        page_slug = page_fn[:-3] if page_fn.endswith(".md") else page_fn
        rendered_anchors[page_slug] = set(cd.compute_heading_slugs(stripped))

    for page_fn, stripped in sorted(stripped_pages.items()):
        content = pages[page_fn]
        cur_slug = page_fn[:-3] if page_fn.endswith(".md") else page_fn
        for lineno, url in cd.extract_external_urls(stripped):
            if url.startswith(blob_prefix) or url.startswith(raw_prefix):
                is_blob = url.startswith(blob_prefix)
                prefix = blob_prefix if is_blob else raw_prefix
                raw_path, has_hash, frag_part = url[len(prefix):].partition("#")
                rel = _normalize_repo_rel(posixpath.normpath(urllib.parse.unquote(raw_path)))
                abs_p = _safe_resolve_under_root(root, rel)
                if abs_p is None or not os.path.isfile(abs_p):
                    findings.append(Finding(
                        WIKI_PORTAL_PATH, 0,
                        f"generated wiki page {page_fn}:{lineno} links to missing repo file {rel!r}",
                    ))
                elif has_hash:
                    if not frag_part.strip():
                        findings.append(Finding(
                            WIKI_PORTAL_PATH, 0,
                            f"generated wiki page {page_fn}:{lineno} has empty fragment on repo {'blob' if is_blob else 'raw'} link {url!r}",
                        ))
                    elif is_blob and cd.is_recognized_markdown_path(rel):
                        if frag_part not in _heading_index_by_slug(root, rel, heading_index_cache):
                            findings.append(Finding(
                                WIKI_PORTAL_PATH, 0,
                                f"generated wiki page {page_fn}:{lineno} links to missing anchor #{frag_part} in {rel!r}",
                            ))
        # Validate every internal Wiki link target (and fragment when targeting a rendered framework page).
        blanked_lines = [cd.blank_inline_code_spans(ln) for ln in stripped.split("\n")]
        ref_defs, _ref_issues, ref_def_lines = cd.extract_reference_definitions(blanked_lines)
        ref_targets = _extract_reference_link_targets_in_section(stripped, ref_defs, ref_def_lines, 1)
        for lineno, target in list(cd.extract_internal_link_targets(stripped)) + ref_targets:
            if cd._is_external(target):
                continue
            if target.startswith("#"):
                frag = target[1:].strip()
                if not frag or frag not in rendered_anchors.get(cur_slug, set()):
                    findings.append(Finding(
                        WIKI_PORTAL_PATH, 0,
                        f"generated wiki page {page_fn}:{lineno} has broken internal fragment {target!r}",
                    ))
                continue
            page_part, has_hash, frag_part = target.partition("#")
            slug = page_part[:-3] if page_part.endswith(".md") else page_part
            allowed_slugs = showcase_valid_wiki_slugs if cur_slug in projects_slug_set else base_valid_wiki_slugs
            if slug not in allowed_slugs:
                findings.append(Finding(
                    WIKI_PORTAL_PATH, 0,
                    f"generated wiki page {page_fn}:{lineno} links to unknown Wiki slug {target!r}",
                ))
            elif has_hash and slug in rendered_anchors:
                frag = frag_part.strip()
                if not frag or frag not in rendered_anchors[slug]:
                    findings.append(Finding(
                        WIKI_PORTAL_PATH, 0,
                        f"generated wiki page {page_fn}:{lineno} has broken fragment {target!r}",
                    ))
        # Also validate every `make TARGET` mentioned in generated wiki pages.
        if literal_targets is not None and pattern_targets is not None:
            for is_bare, target in cd.extract_make_invocations(content):
                if is_bare or target is None:
                    continue
                if not cd.make_target_exists(target, literal_targets, pattern_targets):
                    findings.append(Finding(
                        WIKI_PORTAL_PATH, 0,
                        f"generated wiki page {page_fn} references unknown `make {target}`",
                    ))

    # 2. Verify complete structural, hygiene & technical-fact parity across BOTH Home* and Projects* trilingual sets.
    home_slug_set = set(home_pages.values())

    def _canonicalize_internal_wiki_target(target: str, *, collapse_projects: bool) -> str:
        slug = target.split("#", 1)[0]
        if slug in home_slug_set:
            return "wiki:home"
        if slug in projects_slug_set:
            return "wiki:projects"
        if collapse_projects and slug in project_wiki_slug_groups:
            return project_wiki_slug_groups[slug]
        return target

    for page_map in (home_pages, projects_pages):
        is_projects_group = page_map is projects_pages
        en_fn = f"{page_map['en']}.md"
        if en_fn not in stripped_pages:
            continue
        # Check English page for locale contamination too (exact symmetry with _check_document_parity).
        findings.extend(_check_locale_hygiene(f"wiki/{en_fn}", CANONICAL_LOCALE, stripped_pages[en_fn], switcher_line=3))
        en_doc = pages[en_fn]
        en_secs = _split_sections(en_doc)
        en_levels = [s.level for s in en_secs]
        en_ref_defs, _, en_ref_def_lines = cd.extract_reference_definitions(
            [cd.blank_inline_code_spans(ln) for ln in stripped_pages[en_fn].split("\n")]
        )

        # Verify canonical English Wiki page internal links outside the switcher target English slugs.
        for en_s in en_secs:
            en_start = en_s.line + (1 if en_s.level > 0 else 0)
            en_strip = _blank_line_number(cd.strip_fenced_blocks(en_s.body), 3, start_line=en_start)
            en_wint_check, _ = _extract_section_internal_and_external_links(
                en_s, en_strip, en_start, en_ref_defs, en_ref_def_lines
            )
            for _ln, t in en_wint_check:
                slug = t.split("#", 1)[0]
                if slug in projects_slug_set and slug != projects_pages[CANONICAL_LOCALE]:
                    findings.append(Finding(
                        WIKI_PORTAL_PATH, 0,
                        f"generated wiki {en_fn} links to {slug!r} instead of localized projects page {projects_pages[CANONICAL_LOCALE]!r}",
                    ))
                elif slug in home_slug_set and slug != home_pages[CANONICAL_LOCALE]:
                    findings.append(Finding(
                        WIKI_PORTAL_PATH, 0,
                        f"generated wiki {en_fn} links to {slug!r} instead of localized home page {home_pages[CANONICAL_LOCALE]!r}",
                    ))
                elif is_projects_group and slug in project_wiki_slug_to_proj:
                    expected_pslug = project_wiki_slug_to_proj[slug]["wiki_slugs"][CANONICAL_LOCALE]
                    if slug != expected_pslug:
                        findings.append(Finding(
                            WIKI_PORTAL_PATH, 0,
                            f"generated wiki {en_fn} links to {slug!r} instead of localized project wiki page {expected_pslug!r}",
                        ))

        for loc in TRANSLATED_LOCALES:
            tr_fn = f"{page_map[loc]}.md"
            if tr_fn not in stripped_pages:
                continue
            tr_doc = pages[tr_fn]
            tr_secs = _split_sections(tr_doc)
            if [s.level for s in tr_secs] != en_levels:
                findings.append(Finding(
                    WIKI_PORTAL_PATH, 0,
                    f"generated wiki {tr_fn} heading hierarchy diverges from {en_fn}",
                ))
                continue
            # Line 3 in generated framework pages is the rendered switcher bar.
            findings.extend(_check_locale_hygiene(f"wiki/{tr_fn}", loc, stripped_pages[tr_fn], switcher_line=3))
            tr_ref_defs, _, tr_ref_def_lines = cd.extract_reference_definitions(
                [cd.blank_inline_code_spans(ln) for ln in stripped_pages[tr_fn].split("\n")]
            )
            for en_s, tr_s in zip(en_secs, tr_secs):
                if _extract_fenced_blocks(en_s.body) != _extract_fenced_blocks(tr_s.body):
                    findings.append(Finding(
                        WIKI_PORTAL_PATH, 0,
                        f"generated wiki {tr_fn} fenced code blocks diverge from {en_fn}",
                    ))
                en_start = en_s.line + (1 if en_s.level > 0 else 0)
                tr_start = tr_s.line + (1 if tr_s.level > 0 else 0)
                en_strip = _blank_line_number(cd.strip_fenced_blocks(en_s.body), 3, start_line=en_start)
                tr_strip = _blank_line_number(cd.strip_fenced_blocks(tr_s.body), 3, start_line=tr_start)
                if _extract_tables(en_strip) != _extract_tables(tr_strip):
                    findings.append(Finding(
                        WIKI_PORTAL_PATH, 0,
                        f"generated wiki {tr_fn} table geometry diverges from {en_fn}",
                    ))
                en_tokens = _extract_canonical_inline_tokens(
                    en_s.heading + "\n" + en_strip, WIKI_PORTAL_PATH, root, path_to_canonical
                )
                tr_tokens = _extract_canonical_inline_tokens(
                    tr_s.heading + "\n" + tr_strip, WIKI_PORTAL_PATH, root, path_to_canonical
                )
                if tr_tokens != en_tokens:
                    missing = list((en_tokens - tr_tokens).elements())
                    extra = list((tr_tokens - en_tokens).elements())
                    findings.append(Finding(
                        WIKI_PORTAL_PATH, 0,
                        f"generated wiki {tr_fn} section #{en_s.index} inline technical tokens diverge "
                        f"from {en_fn}: missing={missing[:8]}, extra={extra[:8]}",
                    ))
                if _extract_issue_and_tc_refs(en_s.heading + "\n" + en_strip) != _extract_issue_and_tc_refs(
                    tr_s.heading + "\n" + tr_strip
                ):
                    findings.append(Finding(
                        WIKI_PORTAL_PATH, 0,
                        f"generated wiki {tr_fn} section #{en_s.index} issue/case references diverge from {en_fn}",
                    ))
                en_wint, en_wext = _extract_section_internal_and_external_links(
                    en_s, en_strip, en_start, en_ref_defs, en_ref_def_lines
                )
                tr_wint, tr_wext = _extract_section_internal_and_external_links(
                    tr_s, tr_strip, tr_start, tr_ref_defs, tr_ref_def_lines
                )
                en_int_set = Counter(
                    _canonicalize_internal_wiki_target(t, collapse_projects=is_projects_group)
                    for _ln, t in en_wint
                )
                tr_int_set = Counter(
                    _canonicalize_internal_wiki_target(t, collapse_projects=is_projects_group)
                    for _ln, t in tr_wint
                )
                if tr_int_set != en_int_set:
                    findings.append(Finding(
                        WIKI_PORTAL_PATH, 0,
                        f"generated wiki {tr_fn} section #{en_s.index} internal Wiki links diverge from {en_fn}",
                    ))
                # Outside the reciprocal switcher, Home/Projects/project-wiki links must target locale `loc`.
                for _ln, t in tr_wint:
                    slug = t.split("#", 1)[0]
                    if slug in projects_slug_set and slug != projects_pages[loc]:
                        findings.append(Finding(
                            WIKI_PORTAL_PATH, 0,
                            f"generated wiki {tr_fn} links to {slug!r} instead of localized projects page {projects_pages[loc]!r}",
                        ))
                    elif slug in home_slug_set and slug != home_pages[loc]:
                        findings.append(Finding(
                            WIKI_PORTAL_PATH, 0,
                            f"generated wiki {tr_fn} links to {slug!r} instead of localized home page {home_pages[loc]!r}",
                        ))
                    elif is_projects_group and slug in project_wiki_slug_to_proj:
                        expected_pslug = project_wiki_slug_to_proj[slug]["wiki_slugs"][loc]
                        if slug != expected_pslug:
                            findings.append(Finding(
                                WIKI_PORTAL_PATH, 0,
                                f"generated wiki {tr_fn} links to {slug!r} instead of localized project wiki page {expected_pslug!r}",
                            ))
                en_ext_set = Counter(_canonicalize_wiki_blob_url(u) for _ln, u in en_wext)
                tr_ext_set = Counter(_canonicalize_wiki_blob_url(u) for _ln, u in tr_wext)
                if tr_ext_set != en_ext_set:
                    findings.append(Finding(
                        WIKI_PORTAL_PATH, 0,
                        f"generated wiki {tr_fn} section #{en_s.index} external/repo URLs diverge from {en_fn}",
                    ))
                for _ln, url in tr_wext:
                    if url.startswith(blob_prefix) or url.startswith(raw_prefix):
                        prefix = blob_prefix if url.startswith(blob_prefix) else raw_prefix
                        rel = _normalize_repo_rel(posixpath.normpath(urllib.parse.unquote(url[len(prefix):].split("#", 1)[0])))
                        canonical = path_to_canonical.get(rel, rel)
                        expected_mirror = canonical_to_locales.get(canonical, {}).get(loc)
                        if expected_mirror and rel != expected_mirror:
                            findings.append(Finding(
                                WIKI_PORTAL_PATH, 0,
                                f"generated wiki {tr_fn} links to {rel!r} instead of {expected_mirror!r}",
                            ))

    return findings


# ---------------------------------------------------------------------------
# Top-level entry point called by scripts/check_docs.py
# ---------------------------------------------------------------------------

def check_multilingual_docs(
    root: str,
    markdown_files: list[str] | None = None,
    literal_targets=None,
    pattern_targets=None,
) -> list[Finding]:
    """Run all multilingual documentation and Wiki portal synchronization checks."""
    cd = _load_check_docs()
    findings: list[Finding] = []
    manifest, m_findings = load_manifest(root)
    findings.extend(m_findings)
    portal, p_findings = load_wiki_portal(root)
    findings.extend(p_findings)
    if manifest is None:
        return findings

    if markdown_files is None:
        markdown_files = cd.discover_markdown_files(root)

    findings.extend(_check_orphan_translations(manifest, markdown_files))

    canonical_to_locales, path_to_canonical, _ = build_locale_maps(manifest)
    raw_labels = manifest.get("locale_labels")
    locale_labels = (
        raw_labels
        if isinstance(raw_labels, dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in raw_labels.items())
        else DEFAULT_LOCALE_LABELS
    )
    repo_url = (
        portal["repo_url"].rstrip("/")
        if isinstance(portal, dict) and isinstance(portal.get("repo_url"), str) and portal["repo_url"].strip()
        else "https://github.com/laqieer/fireemblem8-expansion"
    )
    raw_home_pages = portal.get("home_pages") if isinstance(portal, dict) else None
    home_pages = (
        raw_home_pages
        if isinstance(raw_home_pages, dict)
        and set(raw_home_pages) == set(SUPPORTED_LOCALES)
        and all(isinstance(v, str) and SAFE_WIKI_SLUG_RE.match(v) for v in raw_home_pages.values())
        else {"en": "Home", "ja": "Home-JA", "zh-Hans": "Home-ZH"}
    )
    wiki_home_urls = {
        loc: f"{repo_url}/wiki/{slug}"
        for loc, slug in home_pages.items()
    }
    raw_projects_pages = portal.get("projects_pages") if isinstance(portal, dict) else None
    projects_pages = (
        raw_projects_pages
        if isinstance(raw_projects_pages, dict)
        and set(raw_projects_pages) == set(SUPPORTED_LOCALES)
        and all(isinstance(v, str) and SAFE_WIKI_SLUG_RE.match(v) for v in raw_projects_pages.values())
        else {
            "en": "Projects-Built-on-FE8-Expansion",
            "ja": "Projects-Built-on-FE8-Expansion-JA",
            "zh-Hans": "Projects-Built-on-FE8-Expansion-ZH",
        }
    )
    wiki_projects_urls = {
        loc: f"{repo_url}/wiki/{slug}"
        for loc, slug in projects_pages.items()
    }

    heading_index_cache: dict[str, dict[str, int]] = {}
    documents = manifest.get("documents", [])
    if isinstance(documents, list):
        for doc in documents:
            if not isinstance(doc, dict) or not isinstance(doc.get("locales"), dict):
                continue
            if set(doc["locales"]) != set(SUPPORTED_LOCALES):
                continue
            if not all(isinstance(v, str) and v for v in doc["locales"].values()):
                continue
            findings.extend(_check_document_parity(
                root=root,
                doc=doc,
                canonical_to_locales=canonical_to_locales,
                path_to_canonical=path_to_canonical,
                locale_labels=locale_labels,
                wiki_home_urls=wiki_home_urls,
                repo_url=repo_url,
                heading_index_cache=heading_index_cache,
                wiki_projects_urls=wiki_projects_urls,
            ))

    if portal is not None and not p_findings and not m_findings:
        findings.extend(_check_wiki_portal(
            root=root,
            manifest=manifest,
            portal=portal,
            literal_targets=literal_targets,
            pattern_targets=pattern_targets,
        ))

    findings.sort(key=lambda f: (f.file, f.line, f.message))
    return findings


# ---------------------------------------------------------------------------
# Git diff sync guard & local Wiki checkout verification
# ---------------------------------------------------------------------------

def _git_commit_exists(root: str, rev: str) -> bool:
    try:
        proc = subprocess.run(
            ["git", "cat-file", "-e", f"{rev}^{{commit}}"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        return proc.returncode == 0
    except OSError:
        return False


def validate_wiki_framework_portal(root: str) -> list[Finding]:
    """Single shared entry point validating wiki_portal.json, live repo links/anchors, and Home parity.

    Used by both ``check_multilingual_docs()`` and
    ``examples/restoration-of-grado/wiki/generate_wiki.py:validate_pages()`` so
    publishing validation and CI documentation validation share one authority.
    """
    cd = _load_check_docs()
    manifest, m_findings = load_manifest(root)
    portal, p_findings = load_wiki_portal(root)
    findings = list(m_findings) + list(p_findings)
    if findings or manifest is None or portal is None:
        return findings
    literal_targets, pattern_targets = None, None
    makefile_path = _safe_resolve_under_root(root, "Makefile")
    if makefile_path is not None and os.path.isfile(makefile_path):
        literal_targets, pattern_targets = cd.parse_make_targets(root)
    return _check_wiki_portal(
        root=root,
        manifest=manifest,
        portal=portal,
        literal_targets=literal_targets,
        pattern_targets=pattern_targets,
    )


def detect_ci_diff_base(root: str, environ: dict[str, str] | None = None) -> tuple[str | None, list[Finding]]:
    """Detect the authoritative diff base ref when running inside GitHub Actions CI.

    Applies ONLY when ``GITHUB_ACTIONS=true`` and ``root`` matches the active
    ``GITHUB_WORKSPACE`` checkout so synthetic unit-test ``TempRepo`` fixtures
    running inside CI are never misbound to the outer repository's event.
    Supports ``pull_request``, ``workflow_dispatch`` (review-first full Build),
    and ``push`` events, failing closed when a PR or dispatch candidate lacks a
    resolvable base commit.
    """
    env = os.environ if environ is None else environ
    if env.get("GITHUB_ACTIONS") != "true":
        return None, []
    workspace = env.get("GITHUB_WORKSPACE")
    if not workspace or os.path.realpath(root) != os.path.realpath(workspace):
        return None, []

    event_name = env.get("GITHUB_EVENT_NAME", "")
    event_path = env.get("GITHUB_EVENT_PATH", "")
    classified_base = env.get("CLASSIFIED_BASE_SHA", "").strip()
    payload = None
    if event_path and os.path.isfile(event_path):
        try:
            with open(event_path, "r", encoding="utf-8") as fh:
                payload = json.load(fh)
        except (OSError, ValueError) as exc:
            if event_name == "pull_request":
                return None, [Finding(MANIFEST_PATH, 0, f"cannot parse CI GITHUB_EVENT_PATH: {exc}")]

    if event_name == "pull_request":
        if HEX40_RE.match(classified_base) and _git_commit_exists(root, classified_base):
            return classified_base, []
        base_sha = None
        if isinstance(payload, dict):
            pr_obj = payload.get("pull_request")
            if isinstance(pr_obj, dict) and isinstance(pr_obj.get("base"), dict):
                cand = pr_obj["base"].get("sha")
                if isinstance(cand, str) and HEX40_RE.match(cand):
                    base_sha = cand
        if base_sha and _git_commit_exists(root, base_sha):
            return base_sha, []
        base_ref = env.get("GITHUB_BASE_REF", "").strip()
        if base_ref:
            origin_ref = f"origin/{base_ref}"
            if _git_commit_exists(root, origin_ref):
                return origin_ref, []
        return None, [Finding(
            MANIFEST_PATH, 0,
            "cannot resolve authoritative pull_request diff base commit in CI for translation sync check",
        )]

    if event_name == "workflow_dispatch":
        if HEX40_RE.match(classified_base) and _git_commit_exists(root, classified_base):
            return classified_base, []
        default_branch = None
        if isinstance(payload, dict) and isinstance(payload.get("repository"), dict):
            cand = payload["repository"].get("default_branch")
            if isinstance(cand, str) and cand.strip():
                default_branch = cand.strip()
        for candidate_ref in (
            f"origin/{default_branch}" if default_branch else None,
            "origin/master",
        ):
            if candidate_ref and _git_commit_exists(root, candidate_ref):
                return candidate_ref, []
        return None, [Finding(
            MANIFEST_PATH, 0,
            "cannot resolve authoritative workflow_dispatch diff base commit in CI for translation sync check",
        )]

    if event_name == "push":
        if isinstance(payload, dict):
            before = payload.get("before")
            if isinstance(before, str) and HEX40_RE.match(before) and before != ZERO_SHA:
                if _git_commit_exists(root, before):
                    return before, []
    return None, []


def check_git_diff_sync(root: str, base_ref: str, head_ref: str = "HEAD") -> list[Finding]:
    """Fail if a Git diff modifies a canonical ``en`` doc without updating ``ja``/``zh-Hans``."""
    manifest, m_findings = load_manifest(root)
    if m_findings or manifest is None:
        return m_findings
    try:
        proc = subprocess.run(
            ["git", "diff", "--name-only", f"{base_ref}...{head_ref}"],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        return [Finding(MANIFEST_PATH, 0, f"git diff failed for {base_ref}...{head_ref}: {exc}")]

    changed = {_normalize_repo_rel(ln.strip()) for ln in proc.stdout.splitlines() if ln.strip()}
    findings: list[Finding] = []
    for doc in manifest.get("documents", []):
        loc_map = doc.get("locales", {})
        en_path = loc_map.get(CANONICAL_LOCALE)
        if en_path not in changed:
            continue
        missing_locales = [
            f"{loc} ({loc_map[loc]})"
            for loc in TRANSLATED_LOCALES
            if loc_map.get(loc) not in changed
        ]
        if missing_locales:
            findings.append(Finding(
                en_path, 0,
                f"canonical doc {en_path!r} changed in {base_ref}...{head_ref} without updating "
                f"synchronized translations: {', '.join(missing_locales)}",
            ))
    return findings


def check_wiki_checkout_sync(root: str, wiki_dir: str) -> list[Finding]:
    """Verify that a local GitHub Wiki checkout matches generated framework portal pages."""
    try:
        expected_pages = render_wiki_framework_pages(root)
    except ValueError as exc:
        return [Finding(WIKI_PORTAL_PATH, 0, str(exc))]

    findings: list[Finding] = []
    for page_fn, expected_text in sorted(expected_pages.items()):
        target = _safe_resolve_under_root(wiki_dir, page_fn)
        if target is None:
            findings.append(Finding(page_fn, 0, f"wiki portal page path {page_fn!r} escapes {wiki_dir}"))
            continue
        if not os.path.isfile(target):
            findings.append(Finding(page_fn, 0, f"missing wiki portal page in {wiki_dir}"))
            continue
        with open(target, "r", encoding="utf-8") as fh:
            actual_text = fh.read()
        if actual_text != expected_text:
            findings.append(Finding(
                page_fn, 0,
                f"wiki portal page {page_fn} in {wiki_dir} is out of sync with {WIKI_PORTAL_PATH}",
            ))
    return findings


def main(argv: list[str] | None = None) -> int:
    cd = _load_check_docs()
    parser = argparse.ArgumentParser(
        description="Multilingual README, documentation, and GitHub Wiki sync checker/generator.",
    )
    parser.add_argument(
        "--root", default=None,
        help="Repository root (default: auto-detect via git).",
    )
    parser.add_argument(
        "--check", action="store_true",
        help="Run all multilingual documentation & wiki portal parity checks (default).",
    )
    parser.add_argument(
        "--check-diff", metavar="BASE_REF", default=None,
        help="Also verify that any canonical English doc modified since BASE_REF updates ja and zh-Hans.",
    )
    parser.add_argument(
        "--check-wiki", metavar="WIKI_DIR", default=None,
        help="Also verify that Home.md, Home-JA.md, Home-ZH.md, and _Sidebar.md in WIKI_DIR match generated output.",
    )
    parser.add_argument(
        "--write-wiki-portal", metavar="WIKI_DIR", default=None,
        help="Write generated Home.md, Home-JA.md, Home-ZH.md, and _Sidebar.md into WIKI_DIR.",
    )
    parser.add_argument(
        "--status", action="store_true",
        help="Print registered multilingual document sets and wiki portal pages.",
    )
    args = parser.parse_args(argv)

    try:
        root = args.root or cd.get_repo_root()
    except cd.DocsCheckError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.status:
        manifest, m_findings = load_manifest(root)
        if m_findings or manifest is None:
            for f in m_findings:
                print(f"{f.file}: {f.message}", file=sys.stderr)
            return 1
        for doc in manifest["documents"]:
            lm = doc["locales"]
            print(f"{doc['id']:25s} en={lm['en']} | ja={lm['ja']} | zh-Hans={lm['zh-Hans']}")
        return 0

    if args.write_wiki_portal:
        try:
            pages = render_wiki_framework_pages(root)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        os.makedirs(args.write_wiki_portal, exist_ok=True)
        for fn, content in sorted(pages.items()):
            dest = _safe_resolve_under_root(args.write_wiki_portal, fn)
            if dest is None:
                print(f"error: wiki page path {fn!r} escapes {args.write_wiki_portal}", file=sys.stderr)
                return 1
            with open(dest, "w", encoding="utf-8") as fh:
                fh.write(content)
        print(f"docs_i18n: wrote {len(pages)} wiki framework portal page(s) to {args.write_wiki_portal}")
        return 0

    literal_targets, pattern_targets = cd.parse_make_targets(root)
    findings = check_multilingual_docs(
        root,
        literal_targets=literal_targets,
        pattern_targets=pattern_targets,
    )
    if args.check_diff:
        findings.extend(check_git_diff_sync(root, args.check_diff))
    if args.check_wiki:
        findings.extend(check_wiki_checkout_sync(root, args.check_wiki))

    if findings:
        for f in findings:
            loc = f"{f.file}:{f.line}" if f.line else f.file
            print(f"{loc}: {f.message}")
        print(f"\n{len(findings)} multilingual sync finding(s).")
        return 1

    print("docs_i18n: OK -- multilingual README, docs, and Wiki portal are in sync.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
