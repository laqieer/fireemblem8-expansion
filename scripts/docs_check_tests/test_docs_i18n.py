"""Behavioral and structural mutation tests for multilingual README, docs, and Wiki sync (TC-DOCS-I18N-001)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REAL_REPO_ROOT = os.path.dirname(SCRIPTS_DIR)
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import check_docs  # noqa: E402
import docs_i18n  # noqa: E402


def _git(cwd: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )


def _write(root: str, rel_path: str, content: str) -> str:
    full = os.path.join(root, rel_path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as fh:
        fh.write(content)
    return full


def _read(root: str, rel_path: str) -> str:
    with open(os.path.join(root, rel_path), "r", encoding="utf-8") as fh:
        return fh.read()


def _read_json(root: str, rel_path: str):
    return json.loads(_read(root, rel_path))


def _build_valid_fixture_repo(root: str) -> None:
    """Populate a minimal self-consistent trilingual fixture Git repository."""
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "test@example.com")
    _git(root, "config", "user.name", "Test")

    _write(root, "Makefile", ".PHONY: all clean\nall:\n\t@true\nclean:\n\t@true\n")
    os.makedirs(os.path.join(root, "preview"), exist_ok=True)
    with open(os.path.join(root, "preview/social-preview.png"), "wb") as img_fh:
        img_fh.write(
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
            b"\x00\x00\x03\x01\x01\x00\xc9\xfe\x92\xef\x00\x00\x00\x00IEND\xaeB`\x82"
        )

    manifest = {
        "schema_version": 1,
        "canonical_locale": "en",
        "locales": ["en", "ja", "zh-Hans"],
        "locale_labels": {"en": "English", "ja": "日本語", "zh-Hans": "简体中文"},
        "required_canonical_paths": ["README.md", "docs/README.md"],
        "localized_roots": ["docs/ja", "docs/zh-Hans"],
        "documents": [
            {
                "id": "readme",
                "locales": {
                    "en": "README.md",
                    "ja": "README.ja.md",
                    "zh-Hans": "README.zh-Hans.md",
                },
            },
            {
                "id": "docs-index",
                "locales": {
                    "en": "docs/README.md",
                    "ja": "docs/ja/README.md",
                    "zh-Hans": "docs/zh-Hans/README.md",
                },
            },
            {
                "id": "guide",
                "locales": {
                    "en": "docs/guide.md",
                    "ja": "docs/ja/guide.md",
                    "zh-Hans": "docs/zh-Hans/guide.md",
                },
            },
        ],
    }
    _write(root, docs_i18n.MANIFEST_PATH, json.dumps(manifest, indent=2) + "\n")

    portal = {
        "schema_version": 1,
        "repo_url": "https://github.com/laqieer/fireemblem8-expansion",
        "branch": "master",
        "home_pages": {"en": "Home", "ja": "Home-JA", "zh-Hans": "Home-ZH"},
        "projects_pages": {
            "en": "Projects-Built-on-FE8-Expansion",
            "ja": "Projects-Built-on-FE8-Expansion-JA",
            "zh-Hans": "Projects-Built-on-FE8-Expansion-ZH",
        },
        "projects_list": [
            {
                "id": "restoration-of-grado",
                "name": {"en": "Restoration of Grado", "ja": "『グラド復興記』", "zh-Hans": "《古拉德复兴录》"},
                "kind": {"en": "Example campaign", "ja": "サンプル作品", "zh-Hans": "示例战役"},
                "languages": "`en`, `ja`, `zh-Hans`",
                "summary": {"en": "Playable campaign.", "ja": "プレイアブル作品。", "zh-Hans": "可游玩战役。"},
                "source_doc": "docs/guide.md",
                "wiki_slugs": {
                    "en": "Restoration-of-Grado-EN",
                    "ja": "Restoration-of-Grado-JA",
                    "zh-Hans": "Restoration-of-Grado-ZH",
                },
            }
        ],
        "projects_copy": {
            "en": {
                "title": "Projects Built on FE8",
                "back_to_home": "Back to Home",
                "intro": "Projects built on [`repo`]({repo_url}).",
                "list_heading": "Projects",
                "table_headers": ["Project", "Type", "Langs", "Summary", "Links"],
                "source_label": "Source",
                "wiki_label": "Wiki",
                "submit_heading": "Add yours",
                "submit_intro": "Add via `docs/i18n/wiki_portal.json`:",
                "submit_steps": ["Open a [GitHub Issue]({issues_url})."],
                "legal_note": "No ROMs.",
            },
            "ja": {
                "title": "FE8 製プロジェクト一覧",
                "back_to_home": "ホームへ戻る",
                "intro": "[`repo`]({repo_url}) で作られた作品一覧です。",
                "list_heading": "登録プロジェクト",
                "table_headers": ["作品", "種別", "言語", "概要", "リンク"],
                "source_label": "ソース",
                "wiki_label": "Wiki",
                "submit_heading": "追加方法",
                "submit_intro": "`docs/i18n/wiki_portal.json` へ追記してください。",
                "submit_steps": ["[GitHub Issue]({issues_url}) を起票します。"],
                "legal_note": "ROM 配布禁止。",
            },
            "zh-Hans": {
                "title": "基于 FE8 构建的项目",
                "back_to_home": "返回首页",
                "intro": "汇总基于 [`repo`]({repo_url}) 构建的作品。",
                "list_heading": "收录项目",
                "table_headers": ["项目", "类型", "语言", "简介", "链接"],
                "source_label": "源码",
                "wiki_label": "Wiki",
                "submit_heading": "提交项目",
                "submit_intro": "通过 `docs/i18n/wiki_portal.json` 提交：",
                "submit_steps": ["创建 [GitHub Issue]({issues_url})。"],
                "legal_note": "禁止分发 ROM。",
            },
        },
        "english_only_suffix": {"en": "", "ja": "（英語）", "zh-Hans": "（英文）"},
        "social_preview_image": "preview/social-preview.png",
        "template_doc": "docs/guide.md",
        "template_command": "gh repo create my-fe8-project --template laqieer/fireemblem8-expansion --public --clone",
        "quickstart_command": "./scripts/quickstart.sh",
        "grado_portals": [
            {
                "locale": "en",
                "lang_label": "**English**",
                "portal_slug": "Restoration-of-Grado-EN",
                "portal_title": "Grado EN",
                "highlights": [["Items", "Restoration-of-Grado-EN-Items"]],
            }
        ],
        "quickstart_links": [
            {
                "doc": "docs/guide.md",
                "label": {"en": "Guide", "ja": "ガイド", "zh-Hans": "指南"},
            }
        ],
        "contributor_paths": [
            {
                "goal": {"en": "Read guide", "ja": "ガイドを読む", "zh-Hans": "阅读指南"},
                "links": [
                    {
                        "doc": "docs/guide.md",
                        "label": {"en": "Guide", "ja": "ガイド", "zh-Hans": "指南"},
                    }
                ],
            }
        ],
        "governance_links": [
            {
                "doc": "docs/README.md",
                "label": {"en": "Index", "ja": "目次", "zh-Hans": "索引"},
            }
        ],
        "sidebar_docs": [
            {"doc": "README.md", "label": "README"},
            {"doc": "docs/guide.md", "label": "Guide"},
        ],
        "home_copy": {
            "en": {
                "title": "FE8",
                "banner_alt": "FE8 Expansion Banner",
                "welcome": "Welcome to [`repo`]({repo_url}).",
                "policy": "Policy text.",
                "grado_heading": "Grado",
                "grado_intro": "Grado intro.",
                "grado_table_headers": ["Lang", "Portal", "Links"],
                "template_heading": "Template",
                "template_intro": "Use [template]({template_url}) on [`repo`]({repo_url}):",
                "template_body": "Read [guide]({template_doc_url}) and [projects]({projects_page_slug}).",
                "quickstart_heading": "Quick start",
                "quickstart_intro": "Run:",
                "quickstart_body": "Done.",
                "contributor_heading": "Paths",
                "contributor_headers": ["Goal", "Guide"],
                "joiner": " and ",
                "lanes_heading": "Lanes",
                "lane_supported": "Use `make all`.",
                "lane_archival": "Use `make clean`.",
                "index_note": "See [index]({docs_index_url}).",
                "projects_link_note": "See [projects]({projects_page_slug}).",
                "legal_heading": "Legal",
                "legal_p1": "No ROM required.",
                "legal_p2": "Source only.",
            },
            "ja": {
                "title": "FE8",
                "banner_alt": "FE8 拡張バナー",
                "welcome": "[`repo`]({repo_url}) へようこそ。",
                "policy": "方針テキスト。",
                "grado_heading": "グラド",
                "grado_intro": "紹介文。",
                "grado_table_headers": ["言語", "ポータル", "リンク"],
                "template_heading": "テンプレート",
                "template_intro": "[`repo`]({repo_url}) で [template]({template_url}) を使用します。",
                "template_body": "[ガイド]({template_doc_url}) と [プロジェクト]({projects_page_slug}) を参照。",
                "quickstart_heading": "クイックスタート",
                "quickstart_intro": "実行:",
                "quickstart_body": "完了。",
                "contributor_heading": "ガイド",
                "contributor_headers": ["目的", "ガイド"],
                "joiner": "・",
                "lanes_heading": "経路",
                "lane_supported": "`make all` を使用します。",
                "lane_archival": "`make clean` を使用します。",
                "index_note": "[目次]({docs_index_url})を参照。",
                "projects_link_note": "[プロジェクト]({projects_page_slug})を参照。",
                "legal_heading": "法的境界",
                "legal_p1": "ROM 不要。",
                "legal_p2": "ソースのみ。",
            },
            "zh-Hans": {
                "title": "FE8",
                "banner_alt": "FE8 扩展横幅",
                "welcome": "欢迎访问 [`repo`]({repo_url})。",
                "policy": "策略说明。",
                "grado_heading": "古拉德",
                "grado_intro": "简介文本。",
                "grado_table_headers": ["语言", "入口", "链接"],
                "template_heading": "模板使用",
                "template_intro": "在 [`repo`]({repo_url}) 使用 [template]({template_url})：",
                "template_body": "参见[指南]({template_doc_url})与[项目列表]({projects_page_slug})。",
                "quickstart_heading": "快速开始",
                "quickstart_intro": "运行：",
                "quickstart_body": "完成。",
                "contributor_heading": "路径",
                "contributor_headers": ["目标", "指南"],
                "joiner": " 与 ",
                "lanes_heading": "构建路径",
                "lane_supported": "使用 `make all`。",
                "lane_archival": "使用 `make clean`。",
                "index_note": "参见[索引]({docs_index_url})。",
                "projects_link_note": "参见[项目列表]({projects_page_slug})。",
                "legal_heading": "法律边界",
                "legal_p1": "无需原版 ROM。",
                "legal_p2": "仅发布源码。",
            },
        },
    }
    _write(root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(portal, indent=2) + "\n")

    _write(
        root,
        "README.md",
        "# Project\n\n"
        "🌐 **English** | [日本語](README.ja.md) | [简体中文](README.zh-Hans.md)\n\n"
        "See [docs](docs/README.md) and [wiki](https://github.com/laqieer/fireemblem8-expansion/wiki) (issue #627, `TC-DOCS-I18N-001`).\n\n"
        "## Usage\n\n"
        "```bash\nmake all\n```\n\n"
        "| Goal | Doc |\n| --- | --- |\n| Guide | [`docs/guide.md`](docs/guide.md) |\n",
    )
    _write(
        root,
        "README.ja.md",
        "# プロジェクト\n\n"
        "🌐 [English](README.md) | **日本語** | [简体中文](README.zh-Hans.md)\n\n"
        "[ドキュメント](docs/ja/README.md) と [Wiki](https://github.com/laqieer/fireemblem8-expansion/wiki/Home-JA) を参照 (issue #627, `TC-DOCS-I18N-001`)。\n\n"
        "## 使い方\n\n"
        "```bash\nmake all\n```\n\n"
        "| 目的 | 文書 |\n| --- | --- |\n| ガイド | [`docs/ja/guide.md`](docs/ja/guide.md) |\n",
    )
    _write(
        root,
        "README.zh-Hans.md",
        "# 项目\n\n"
        "🌐 [English](README.md) | [日本語](README.ja.md) | **简体中文**\n\n"
        "参见 [文档](docs/zh-Hans/README.md) 与 [Wiki](https://github.com/laqieer/fireemblem8-expansion/wiki/Home-ZH)（issue #627，`TC-DOCS-I18N-001`）。\n\n"
        "## 用法\n\n"
        "```bash\nmake all\n```\n\n"
        "| 目标 | 文档 |\n| --- | --- |\n| 指南 | [`docs/zh-Hans/guide.md`](docs/zh-Hans/guide.md) |\n",
    )

    _write(
        root,
        "docs/README.md",
        "# Index\n\n"
        "🌐 **English** | [日本語](ja/README.md) | [简体中文](zh-Hans/README.md)\n\n"
        "Read [guide](guide.md) and [`../README.md`](../README.md).\n",
    )
    _write(
        root,
        "docs/ja/README.md",
        "# 目次\n\n"
        "🌐 [English](../README.md) | **日本語** | [简体中文](../zh-Hans/README.md)\n\n"
        "[ガイド](guide.md) と [`../../README.ja.md`](../../README.ja.md) を参照してください。\n",
    )
    _write(
        root,
        "docs/zh-Hans/README.md",
        "# 索引\n\n"
        "🌐 [English](../README.md) | [日本語](../ja/README.md) | **简体中文**\n\n"
        "请阅读 [指南](guide.md) 与 [`../../README.zh-Hans.md`](../../README.zh-Hans.md)。\n",
    )

    _write(
        root,
        "docs/guide.md",
        "# Guide\n\n"
        "🌐 **English** | [日本語](ja/guide.md) | [简体中文](zh-Hans/guide.md)\n\n"
        "Run `make clean` for issue #10.\n",
    )
    _write(
        root,
        "docs/ja/guide.md",
        "# ガイド\n\n"
        "🌐 [English](../guide.md) | **日本語** | [简体中文](../zh-Hans/guide.md)\n\n"
        "issue #10 向けに `make clean` を実行します。\n",
    )
    _write(
        root,
        "docs/zh-Hans/guide.md",
        "# 指南\n\n"
        "🌐 [English](../guide.md) | [日本語](../ja/guide.md) | **简体中文**\n\n"
        "针对 issue #10 运行 `make clean`。\n",
    )

    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "initial trilingual fixture")


class MultilingualDocsRealRepoTests(unittest.TestCase):
    def test_real_repository_trilingual_docs_and_wiki_portal_pass(self) -> None:
        literal_targets, pattern_targets = check_docs.parse_make_targets(REAL_REPO_ROOT)
        findings = docs_i18n.check_multilingual_docs(
            REAL_REPO_ROOT,
            literal_targets=literal_targets,
            pattern_targets=pattern_targets,
        )
        self.assertEqual(findings, [])

    def test_real_repository_renders_all_seven_wiki_framework_pages(self) -> None:
        pages = docs_i18n.render_wiki_framework_pages(REAL_REPO_ROOT)
        self.assertEqual(
            set(pages.keys()),
            {
                "Home.md",
                "Home-JA.md",
                "Home-ZH.md",
                "Projects-Built-on-FE8-Expansion.md",
                "Projects-Built-on-FE8-Expansion-JA.md",
                "Projects-Built-on-FE8-Expansion-ZH.md",
                "_Sidebar.md",
            },
        )
        self.assertIn("[日本語](Home-JA)", pages["Home.md"])
        self.assertIn("[简体中文](Home-ZH)", pages["Home.md"])
        self.assertIn("Projects-Built-on-FE8-Expansion", pages["Home.md"])
        self.assertIn("Projects-Built-on-FE8-Expansion-JA", pages["Home-JA.md"])
        self.assertIn("Projects-Built-on-FE8-Expansion-ZH", pages["Home-ZH.md"])
        self.assertIn("Restoration of Grado", pages["Projects-Built-on-FE8-Expansion.md"])
        self.assertIn("『グラド復興記』", pages["Projects-Built-on-FE8-Expansion-JA.md"])
        self.assertIn("《古拉德复兴录》", pages["Projects-Built-on-FE8-Expansion-ZH.md"])
        self.assertIn("blob/master/docs/ja/quickstart.md", pages["Home-JA.md"])
        self.assertIn("blob/master/docs/zh-Hans/quickstart.md", pages["Home-ZH.md"])
        self.assertIn("blob/master/README.ja.md", pages["_Sidebar.md"])
        self.assertIn("blob/master/README.zh-Hans.md", pages["_Sidebar.md"])
        self.assertIn("Projects-Built-on-FE8-Expansion", pages["_Sidebar.md"])
        self.assertIn("https://github.com/laqieer/fireemblem8-expansion/generate", pages["_Sidebar.md"])
        self.assertIn("https://github.com/laqieer/fireemblem8-expansion/generate", pages["Home.md"])
        self.assertIn("https://github.com/laqieer/fireemblem8-expansion/generate", pages["Home-JA.md"])
        self.assertIn("https://github.com/laqieer/fireemblem8-expansion/generate", pages["Home-ZH.md"])
        expected_banner_url = "https://github.com/laqieer/fireemblem8-expansion/raw/master/preview/social-preview.png"
        for home_fn in ("Home.md", "Home-JA.md", "Home-ZH.md"):
            self.assertIn(f"]({expected_banner_url})", pages[home_fn])
        for readme_fn in ("README.md", "README.ja.md", "README.zh-Hans.md"):
            self.assertIn("](preview/social-preview.png)", _read(REAL_REPO_ROOT, readme_fn))
        self.assertIn("blob/master/docs/quickstart.md", pages["Home.md"])
        self.assertIn("gh repo create my-fe8-project --template laqieer/fireemblem8-expansion", pages["Home.md"])
        self.assertIn("gh repo create my-fe8-project --template laqieer/fireemblem8-expansion", pages["Home-JA.md"])
        self.assertIn("gh repo create my-fe8-project --template laqieer/fireemblem8-expansion", pages["Home-ZH.md"])
        # Every sidebar doc must expose both 日本語 and 简体中文 links (100% Wiki portal coverage).
        sidebar_doc_lines = [
            ln for ln in pages["_Sidebar.md"].splitlines()
            if "blob/master/" in ln
        ]
        self.assertEqual(len(sidebar_doc_lines), 12)
        for ln in sidebar_doc_lines:
            self.assertIn("[日本語](", ln, f"missing Japanese link on sidebar entry: {ln}")
            self.assertIn("[简体中文](", ln, f"missing Simplified Chinese link on sidebar entry: {ln}")
        # Zero English-only fallback labels on localized Home pages.
        self.assertNotIn("（英語）", pages["Home-JA.md"])
        self.assertNotIn("（英文）", pages["Home-ZH.md"])


class MultilingualDocsMutationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = tempfile.mkdtemp(prefix="docs-i18n-test-")
        self.addCleanup(shutil.rmtree, self.root, True)
        _build_valid_fixture_repo(self.root)

    def _run_check(self) -> list:
        literal_targets, pattern_targets = check_docs.parse_make_targets(self.root)
        return docs_i18n.check_multilingual_docs(
            self.root,
            literal_targets=literal_targets,
            pattern_targets=pattern_targets,
        )

    def test_clean_fixture_passes(self) -> None:
        self.assertEqual(self._run_check(), [])

    def test_unregistered_orphan_translation_under_localized_root_fails(self) -> None:
        _write(self.root, "docs/ja/orphan.md", "# 孤立ファイル\n\n未登録です。\n")
        findings = self._run_check()
        self.assertTrue(
            any("unregistered localized Markdown file" in f.message for f in findings),
            findings,
        )

    def test_unregistered_root_translated_readme_fails(self) -> None:
        _write(self.root, "README.fr.md", "# Projet\n")
        findings = self._run_check()
        self.assertTrue(
            any("unregistered localized root README" in f.message for f in findings),
            findings,
        )

    def test_missing_or_asymmetric_language_switcher_fails(self) -> None:
        text = _read(self.root, "README.ja.md").replace(
            "🌐 [English](README.md) | **日本語** | [简体中文](README.zh-Hans.md)",
            "🌐 [English](README.md) | **日本語**",
        )
        _write(self.root, "README.ja.md", text)
        findings = self._run_check()
        self.assertTrue(
            any("language switcher bar out of sync" in f.message for f in findings),
            findings,
        )

    def test_heading_hierarchy_drift_fails(self) -> None:
        _write(
            self.root,
            "docs/ja/guide.md",
            _read(self.root, "docs/ja/guide.md")
            + "\n## 追加セクション\n\n余分な節です。\n",
        )
        findings = self._run_check()
        self.assertTrue(
            any("heading hierarchy mismatch" in f.message for f in findings),
            findings,
        )

    def test_fenced_code_command_drift_fails(self) -> None:
        text = _read(self.root, "README.zh-Hans.md").replace("make all", "make legacy")
        _write(self.root, "README.zh-Hans.md", text)
        findings = self._run_check()
        self.assertTrue(
            any("fenced code blocks" in f.message for f in findings),
            findings,
        )

    def test_inline_technical_token_drift_fails(self) -> None:
        text = _read(self.root, "docs/ja/guide.md").replace("`make clean`", "`make clean_fast`")
        _write(self.root, "docs/ja/guide.md", text)
        findings = self._run_check()
        self.assertTrue(
            any("inline technical tokens" in f.message for f in findings),
            findings,
        )

    def test_table_row_count_drift_fails(self) -> None:
        text = _read(self.root, "README.zh-Hans.md") + "| 额外 | 无 |\n"
        _write(self.root, "README.zh-Hans.md", text)
        findings = self._run_check()
        self.assertTrue(
            any("table geometry" in f.message for f in findings),
            findings,
        )

    def test_translated_doc_falling_back_to_english_link_fails(self) -> None:
        text = _read(self.root, "docs/ja/README.md").replace("(guide.md)", "(../guide.md)")
        _write(self.root, "docs/ja/README.md", text)
        findings = self._run_check()
        self.assertTrue(
            any("instead of localized counterpart" in f.message for f in findings),
            findings,
        )

    def test_translated_doc_using_english_wiki_root_fails(self) -> None:
        text = _read(self.root, "README.ja.md").replace("/wiki/Home-JA", "/wiki")
        _write(self.root, "README.ja.md", text)
        findings = self._run_check()
        self.assertTrue(
            any("should target localized wiki home" in f.message for f in findings),
            findings,
        )

    def test_issue_reference_drift_fails(self) -> None:
        text = _read(self.root, "docs/zh-Hans/guide.md").replace("#10", "#11")
        _write(self.root, "docs/zh-Hans/guide.md", text)
        findings = self._run_check()
        self.assertTrue(
            any("issue/case references" in f.message for f in findings),
            findings,
        )

    def test_untranslated_or_cross_script_leakage_and_placeholder_fail(self) -> None:
        # Untranslated Japanese (no kana)
        _write(
            self.root,
            "docs/ja/guide.md",
            "# Guide\n\n"
            "🌐 [English](../guide.md) | **日本語** | [简体中文](../zh-Hans/guide.md)\n\n"
            "Run `make clean` for issue #10.\n",
        )
        findings = self._run_check()
        self.assertTrue(
            any("no Hiragana/Katakana prose" in f.message for f in findings),
            findings,
        )

        # Japanese kana leaked into zh-Hans + placeholder token
        _write(
            self.root,
            "docs/zh-Hans/guide.md",
            "# 指南\n\n"
            "🌐 [English](../guide.md) | [日本語](../ja/guide.md) | **简体中文**\n\n"
            "针对 issue #10 运行 `make clean` です TODO。\n",
        )
        findings = self._run_check()
        self.assertTrue(
            any("leaks Japanese kana" in f.message for f in findings),
            findings,
        )
        self.assertTrue(
            any("placeholder token 'TODO'" in f.message for f in findings),
            findings,
        )

    def test_wiki_portal_broken_repo_blob_link_and_unknown_make_target_fail(self) -> None:
        portal = _read_json(self.root, docs_i18n.WIKI_PORTAL_PATH)
        portal["quickstart_links"].append(
            {
                "doc": "docs/does-not-exist.md",
                "label": {"en": "Missing", "ja": "欠落", "zh-Hans": "缺失"},
            }
        )
        portal["home_copy"]["en"]["lane_supported"] = "Use `make no-such-target`."
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(portal, indent=2) + "\n")
        findings = self._run_check()
        self.assertTrue(
            any("links to missing repo file 'docs/does-not-exist.md'" in f.message for f in findings),
            findings,
        )
        self.assertTrue(
            any("unknown `make no-such-target`" in f.message for f in findings),
            findings,
        )

    def test_git_diff_sync_catches_pure_prose_english_only_edit(self) -> None:
        base_sha = _git(self.root, "rev-parse", "HEAD").stdout.strip()
        _write(
            self.root,
            "docs/guide.md",
            _read(self.root, "docs/guide.md").replace("Run ", "Always run "),
        )
        _git(self.root, "add", "docs/guide.md")
        _git(self.root, "commit", "-q", "-m", "english prose edit only")

        # Structural check alone would still see matching tokens, while --check-diff catches it.
        diff_findings = docs_i18n.check_git_diff_sync(self.root, base_sha)
        self.assertEqual(len(diff_findings), 1)
        self.assertIn("ja (docs/ja/guide.md)", diff_findings[0].message)
        self.assertIn("zh-Hans (docs/zh-Hans/guide.md)", diff_findings[0].message)

        # Updating both ja and zh-Hans clears the diff sync finding.
        for rel, note in (("docs/ja/guide.md", "常に"), ("docs/zh-Hans/guide.md", "始终")):
            cur = _read(self.root, rel)
            _write(self.root, rel, cur + f"\n{note}\n")
        _git(self.root, "add", "docs/ja/guide.md", "docs/zh-Hans/guide.md")
        _git(self.root, "commit", "-q", "-m", "sync ja and zh-Hans prose")
        self.assertEqual(docs_i18n.check_git_diff_sync(self.root, base_sha), [])

    def test_check_wiki_checkout_sync_detects_drift_and_passes_after_write(self) -> None:
        wiki_dir = tempfile.mkdtemp(prefix="wiki-checkout-test-")
        self.addCleanup(shutil.rmtree, wiki_dir, True)
        # Missing files fail closed.
        missing = docs_i18n.check_wiki_checkout_sync(self.root, wiki_dir)
        self.assertEqual(len(missing), 7)

        # Writing generated pages passes cleanly.
        rc = docs_i18n.main(["--root", self.root, "--write-wiki-portal", wiki_dir])
        self.assertEqual(rc, 0)
        self.assertEqual(docs_i18n.check_wiki_checkout_sync(self.root, wiki_dir), [])

        # Mutating one Wiki page is detected immediately.
        _write(wiki_dir, "Home-JA.md", "# drifted\n")
        drifted = docs_i18n.check_wiki_checkout_sync(self.root, wiki_dir)
        self.assertEqual(len(drifted), 1)
        self.assertEqual(drifted[0].file, "Home-JA.md")

    def test_unterminated_fence_in_multilingual_doc_reports_finding_without_crashing(self) -> None:
        _write(
            self.root,
            "docs/ja/guide.md",
            _read(self.root, "docs/ja/guide.md") + "\n```bash\nunterminated\n",
        )
        findings = self._run_check()
        self.assertTrue(
            any(f.file == "docs/ja/guide.md" and "unterminated fenced code block" in f.message for f in findings),
            findings,
        )
        # Standalone CLI exits cleanly with code 1 (no traceback).
        rc = docs_i18n.main(["--root", self.root, "--check"])
        self.assertEqual(rc, 1)

    def test_wiki_portal_rejects_traversal_and_duplicate_home_slugs(self) -> None:
        orig = _read_json(self.root, docs_i18n.WIKI_PORTAL_PATH)

        # Path traversal slug fails both check and --write-wiki-portal.
        mut_escape = json.loads(json.dumps(orig))
        mut_escape["home_pages"]["ja"] = "../escaped-home"
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_escape, indent=2) + "\n")
        findings = self._run_check()
        self.assertTrue(any("safe single-segment wiki slug" in f.message for f in findings), findings)
        wiki_dir = tempfile.mkdtemp(prefix="wiki-escape-test-")
        self.addCleanup(shutil.rmtree, wiki_dir, True)
        self.assertEqual(docs_i18n.main(["--root", self.root, "--write-wiki-portal", wiki_dir]), 1)

        # Duplicate slug fails closed.
        mut_dup = json.loads(json.dumps(orig))
        mut_dup["home_pages"]["ja"] = "Home"
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_dup, indent=2) + "\n")
        findings = self._run_check()
        self.assertTrue(any("duplicates" in f.message for f in findings), findings)

    def test_unvalidated_localized_roots_and_malformed_json_report_findings_without_crashing(self) -> None:
        orig_manifest = _read_json(self.root, docs_i18n.MANIFEST_PATH)

        # Deleting localized_roots fails closed instead of silently disabling orphan checks.
        no_roots = json.loads(json.dumps(orig_manifest))
        del no_roots["localized_roots"]
        _write(self.root, docs_i18n.MANIFEST_PATH, json.dumps(no_roots, indent=2) + "\n")
        findings = self._run_check()
        self.assertTrue(any("localized_roots" in f.message for f in findings), findings)

        # Malformed non-dict entry in documents reports finding without AttributeError.
        bad_docs = json.loads(json.dumps(orig_manifest))
        bad_docs["documents"].append("not-a-dict")
        _write(self.root, docs_i18n.MANIFEST_PATH, json.dumps(bad_docs, indent=2) + "\n")
        findings = self._run_check()
        self.assertTrue(any("must be an object" in f.message for f in findings), findings)

        # Malformed portal home_pages type reports finding without AttributeError.
        _write(self.root, docs_i18n.MANIFEST_PATH, json.dumps(orig_manifest, indent=2) + "\n")
        bad_portal = _read_json(self.root, docs_i18n.WIKI_PORTAL_PATH)
        bad_portal["home_pages"] = ["Home", "Home-JA", "Home-ZH"]
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(bad_portal, indent=2) + "\n")
        findings = self._run_check()
        self.assertTrue(any("home_pages must map exactly" in f.message for f in findings), findings)

    def test_reference_style_links_checked_for_parity_and_locale_mirror(self) -> None:
        _write(
            self.root,
            "docs/guide.md",
            _read(self.root, "docs/guide.md") + "\nSee [ref][r].\n\n[r]: README.md\n",
        )
        _write(
            self.root,
            "docs/ja/guide.md",
            _read(self.root, "docs/ja/guide.md") + "\n[ref][r] を参照。\n\n[r]: ../README.md\n",
        )
        # zh-Hans omits the reference link entirely, while ja falls back to English ../README.md.
        findings = self._run_check()
        self.assertTrue(
            any(f.file == "docs/ja/guide.md" and "instead of localized counterpart" in f.message for f in findings),
            findings,
        )
        self.assertTrue(
            any(f.file == "docs/zh-Hans/guide.md" and "internal link targets" in f.message for f in findings),
            findings,
        )

    def test_cross_locale_wiki_home_link_rejected(self) -> None:
        text = _read(self.root, "README.ja.md").replace("/wiki/Home-JA", "/wiki/Home-ZH")
        _write(self.root, "README.ja.md", text)
        findings = self._run_check()
        self.assertTrue(
            any("should target localized wiki home" in f.message for f in findings),
            findings,
        )

    def test_globe_prefixed_line_in_later_section_cannot_bypass_checks(self) -> None:
        text = (
            _read(self.root, "README.ja.md")
            + "\n🌐 TODO `make fake_target` [bad](README.md) https://evil.example/x #999 TC-FAKE-001\n"
        )
        _write(self.root, "README.ja.md", text)
        findings = self._run_check()
        msgs = "\n".join(f.message for f in findings)
        self.assertIn("placeholder token 'TODO'", msgs)
        self.assertIn("inline technical tokens", msgs)
        self.assertIn("internal link targets", msgs)
        self.assertIn("external URLs", msgs)
        self.assertIn("issue/case references", msgs)

    def test_cjk_adjacent_placeholders_and_tc_ids_detected(self) -> None:
        _write(
            self.root,
            "docs/ja/guide.md",
            _read(self.root, "docs/ja/guide.md") + "\nこれはTODOです。TC-FAKE-001を参照。\n",
        )
        findings = self._run_check()
        msgs = "\n".join(f.message for f in findings)
        self.assertIn("placeholder token 'TODO'", msgs)
        self.assertIn("issue/case references", msgs)

    def test_drifted_inline_code_link_label_rejected(self) -> None:
        text = _read(self.root, "README.ja.md").replace(
            "[`docs/ja/guide.md`](docs/ja/guide.md)",
            "[`scripts/wrong_command.sh`](docs/ja/guide.md)",
        )
        _write(self.root, "README.ja.md", text)
        findings = self._run_check()
        self.assertTrue(
            any("inline technical tokens" in f.message for f in findings),
            findings,
        )

    def test_short_hyphen_gfm_tables_checked_and_hr_not_misparsed(self) -> None:
        # 1-hyphen GFM table with extra row in ja must fail.
        table_en = "\n| A | B |\n| - | - |\n| 1 | 2 |\n"
        table_ja = "\n| A | B |\n| - | - |\n| 1 | 2 |\n| 3 | 4 |\n"
        for rel, tbl in (("docs/guide.md", table_en), ("docs/ja/guide.md", table_ja), ("docs/zh-Hans/guide.md", table_en)):
            _write(self.root, rel, _read(self.root, rel) + tbl)
        findings = self._run_check()
        self.assertTrue(any("table geometry" in f.message for f in findings), findings)

        # Bare `---` rule after a line with `|` must NOT be parsed as a table.
        self.assertEqual(docs_i18n._extract_tables("Foo | Bar\n---\nNext | line\n"), [])

    def test_verbatim_english_copy_with_language_names_fails_zh_hans_hygiene(self) -> None:
        # Even if an English README mentions 简体中文 and Restoration-of-Grado-ZH, copying it
        # untranslated into README.zh-Hans.md must still fail HAN_RE hygiene.
        fake_zh = (
            "# Fire Emblem 8 Expansion\n\n"
            "🌐 [English](README.md) | [日本語](README.ja.md) | **简体中文**\n\n"
            "English-only body linking [简体中文](https://github.com/laqieer/fireemblem8-expansion/wiki/Restoration-of-Grado-ZH).\n"
        )
        stripped = check_docs.strip_fenced_blocks(fake_zh)
        findings = docs_i18n._check_locale_hygiene("README.zh-Hans.md", "zh-Hans", stripped, switcher_line=3)
        self.assertTrue(any("contains no Han prose" in f.message for f in findings), findings)

    def test_fenced_code_preserves_trailing_whitespace_on_line_continuation(self) -> None:
        # Trailing space after backslash breaks shell continuation and must fail parity.
        en_block = "\n```bash\n./configure \\\n  --help\n```\n"
        ja_broken = "\n```bash\n./configure \\ \n  --help\n```\n"
        _write(self.root, "docs/guide.md", _read(self.root, "docs/guide.md") + en_block)
        _write(self.root, "docs/ja/guide.md", _read(self.root, "docs/ja/guide.md") + ja_broken)
        _write(self.root, "docs/zh-Hans/guide.md", _read(self.root, "docs/zh-Hans/guide.md") + en_block)
        findings = self._run_check()
        self.assertTrue(
            any(f.file == "docs/ja/guide.md" and "fenced code blocks" in f.message for f in findings),
            findings,
        )

    def test_table_body_row_extra_cell_fails_geometry_check(self) -> None:
        en_tbl = "\n| A | B |\n| --- | --- |\n| 1 | 2 |\n"
        ja_bad_row = "\n| A | B |\n| --- | --- |\n| 1 | 2 | extra |\n"
        _write(self.root, "docs/guide.md", _read(self.root, "docs/guide.md") + en_tbl)
        _write(self.root, "docs/ja/guide.md", _read(self.root, "docs/ja/guide.md") + ja_bad_row)
        _write(self.root, "docs/zh-Hans/guide.md", _read(self.root, "docs/zh-Hans/guide.md") + en_tbl)
        findings = self._run_check()
        self.assertTrue(
            any(f.file == "docs/ja/guide.md" and "table geometry" in f.message for f in findings),
            findings,
        )

    def test_internal_link_fragment_drift_and_dropped_fragment_fail(self) -> None:
        # Add two headings to docs/guide.md across all 3 locales and link to #sec-two from docs/README.md.
        _write(self.root, "docs/guide.md", _read(self.root, "docs/guide.md") + "\n## Sec One\n\nOne.\n\n## Sec Two\n\nTwo.\n")
        _write(self.root, "docs/ja/guide.md", _read(self.root, "docs/ja/guide.md") + "\n## 第1節\n\n一。\n\n## 第2節\n\n二。\n")
        _write(self.root, "docs/zh-Hans/guide.md", _read(self.root, "docs/zh-Hans/guide.md") + "\n## 第一节\n\n一。\n\n## 第二节\n\n二。\n")

        _write(self.root, "docs/README.md", _read(self.root, "docs/README.md") + "\nSee [two](guide.md#sec-two).\n")
        # JA links to wrong heading (#第1節 instead of #第2節); ZH drops fragment altogether.
        _write(self.root, "docs/ja/README.md", _read(self.root, "docs/ja/README.md") + "\n[二](guide.md#第1節) を参照。\n")
        _write(self.root, "docs/zh-Hans/README.md", _read(self.root, "docs/zh-Hans/README.md") + "\n见 [二](guide.md)。\n")

        findings = self._run_check()
        self.assertTrue(
            any(f.file == "docs/ja/README.md" and "internal link targets" in f.message for f in findings),
            findings,
        )
        self.assertTrue(
            any(f.file == "docs/zh-Hans/README.md" and "internal link targets" in f.message for f in findings),
            findings,
        )

        # Fixing both to point to heading index #2 (Sec Two / 第2節 / 第二节) passes cleanly.
        _write(self.root, "docs/ja/README.md", _read(self.root, "docs/ja/README.md").replace("#第1節", "#第2節"))
        _write(self.root, "docs/zh-Hans/README.md", _read(self.root, "docs/zh-Hans/README.md").replace("[二](guide.md)", "[二](guide.md#第二节)"))
        self.assertEqual(self._run_check(), [])

    def test_wiki_portal_rejects_unknown_internal_grado_wiki_slug(self) -> None:
        portal = _read_json(self.root, docs_i18n.WIKI_PORTAL_PATH)
        portal["grado_portals"][0]["highlights"].append(["Typo", "Restoration-of-Grado-EN-NoSuchPage"])
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(portal, indent=2) + "\n")
        findings = self._run_check()
        self.assertTrue(
            any("unknown Wiki slug 'Restoration-of-Grado-EN-NoSuchPage'" in f.message for f in findings),
            findings,
        )

    def test_ci_diff_base_detection_and_check_docs_integration(self) -> None:
        base_sha = _git(self.root, "rev-parse", "HEAD").stdout.strip()
        _write(self.root, "docs/guide.md", _read(self.root, "docs/guide.md").replace("Run ", "Always run "))
        _git(self.root, "add", "docs/guide.md")
        _git(self.root, "commit", "-q", "-m", "english-only prose edit")

        event_file = os.path.join(self.root, ".tmp-event.json")
        with open(event_file, "w", encoding="utf-8") as fh:
            json.dump({"pull_request": {"base": {"sha": base_sha}}}, fh)
        self.addCleanup(lambda: os.path.exists(event_file) and os.remove(event_file))

        # Matching GITHUB_WORKSPACE resolves base_sha and detects stale ja/zh-Hans.
        ci_env = {
            "GITHUB_ACTIONS": "true",
            "GITHUB_WORKSPACE": self.root,
            "GITHUB_EVENT_NAME": "pull_request",
            "GITHUB_EVENT_PATH": event_file,
        }
        detected, det_findings = docs_i18n.detect_ci_diff_base(self.root, environ=ci_env)
        self.assertEqual(det_findings, [])
        self.assertEqual(detected, base_sha)

        # check_docs.run_checks with diff_base catches the English-only prose edit directly.
        cd_findings, _, _ = check_docs.run_checks(self.root, diff_base=detected)
        self.assertTrue(
            any(f.file == "docs/guide.md" and "without updating synchronized translations" in f.message for f in cd_findings),
            cd_findings,
        )

        # Different GITHUB_WORKSPACE (unit-test TempRepo running inside CI) does not misbind.
        other_env = dict(ci_env, GITHUB_WORKSPACE="/nonexistent/outer/workspace")
        self.assertEqual(docs_i18n.detect_ci_diff_base(self.root, environ=other_env), (None, []))

        # Missing/unresolvable base commit on matching CI PR fails closed.
        bad_env = dict(ci_env, GITHUB_EVENT_PATH="/nonexistent/event.json")
        bad_base, bad_findings = docs_i18n.detect_ci_diff_base(self.root, environ=bad_env)
        self.assertIsNone(bad_base)
        self.assertTrue(any("cannot resolve authoritative pull_request diff base" in f.message for f in bad_findings))

    def test_pipeless_gfm_table_body_rows_are_counted_until_interruption(self) -> None:
        # 1-column GFM table whose body row omits pipes; deleting that row in ja must fail.
        tbl_en = "\n| Item |\n| --- |\nfirst row\nsecond row\n\nParagraph after table.\n"
        tbl_ja = "\n| 項目 |\n| --- |\n最初の行\n\n表の後の段落。\n"
        _write(self.root, "docs/guide.md", _read(self.root, "docs/guide.md") + tbl_en)
        _write(self.root, "docs/ja/guide.md", _read(self.root, "docs/ja/guide.md") + tbl_ja)
        _write(self.root, "docs/zh-Hans/guide.md", _read(self.root, "docs/zh-Hans/guide.md") + tbl_en)
        findings = self._run_check()
        self.assertTrue(
            any(f.file == "docs/ja/guide.md" and "table geometry" in f.message for f in findings),
            findings,
        )

    def test_inline_code_preserves_internal_spaces_and_tabs(self) -> None:
        _write(self.root, "docs/guide.md", _read(self.root, "docs/guide.md") + "\nRun `printf '%s' 'a  b'`.\n")
        _write(self.root, "docs/ja/guide.md", _read(self.root, "docs/ja/guide.md") + "\n`printf '%s' 'a b'` を実行します。\n")
        _write(self.root, "docs/zh-Hans/guide.md", _read(self.root, "docs/zh-Hans/guide.md") + "\n运行 `printf '%s' 'a  b'`。\n")
        findings = self._run_check()
        self.assertTrue(
            any(f.file == "docs/ja/guide.md" and "inline technical tokens" in f.message for f in findings),
            findings,
        )

    def test_heading_links_checked_for_parity_and_locale_mirror(self) -> None:
        _write(self.root, "docs/guide.md", _read(self.root, "docs/guide.md") + "\n## See [index](README.md)\n\nBody.\n")
        # JA heading falls back to English ../README.md; ZH heading drops the link.
        _write(self.root, "docs/ja/guide.md", _read(self.root, "docs/ja/guide.md") + "\n## [目次](../README.md) を参照\n\n本文。\n")
        _write(self.root, "docs/zh-Hans/guide.md", _read(self.root, "docs/zh-Hans/guide.md") + "\n## 参见索引\n\n正文。\n")
        findings = self._run_check()
        self.assertTrue(
            any(f.file == "docs/ja/guide.md" and "instead of localized counterpart" in f.message for f in findings),
            findings,
        )
        self.assertTrue(
            any(f.file == "docs/zh-Hans/guide.md" and "internal link targets" in f.message for f in findings),
            findings,
        )

    def test_wiki_portal_validates_repo_blob_fragments_and_home_inline_tokens(self) -> None:
        orig = _read_json(self.root, docs_i18n.WIKI_PORTAL_PATH)

        # 1. Nonexistent fragment on a repository blob link fails closed.
        mut_frag = json.loads(json.dumps(orig))
        mut_frag["home_copy"]["en"]["index_note"] = "See [index]({docs_index_url}#does-not-exist)."
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_frag, indent=2) + "\n")
        findings = self._run_check()
        self.assertTrue(
            any("missing anchor #does-not-exist" in f.message for f in findings),
            findings,
        )

        # 2. Diverged inline command token (`make clean` vs `make all`) in Home-JA fails parity.
        mut_tok = json.loads(json.dumps(orig))
        mut_tok["home_copy"]["ja"]["lane_supported"] = "`make clean` を使用します。"
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_tok, indent=2) + "\n")
        findings = self._run_check()
        self.assertTrue(
            any("inline technical tokens diverge" in f.message for f in findings),
            findings,
        )

        # 3. English Home page locale contamination (Japanese prose in home_copy.en) fails hygiene.
        mut_en = json.loads(json.dumps(orig))
        mut_en["home_copy"]["en"]["quickstart_body"] = "完了しました。"
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_en, indent=2) + "\n")
        findings = self._run_check()
        self.assertTrue(
            any("English document leaks unexpected CJK" in f.message for f in findings),
            findings,
        )

        # 4. Home slug colliding case-insensitively with a Restoration of Grado Wiki slug fails closed.
        mut_collide = json.loads(json.dumps(orig))
        mut_collide["home_pages"]["en"] = "Restoration-of-Grado-EN"
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_collide, indent=2) + "\n")
        findings = self._run_check()
        self.assertTrue(
            any("collides with Restoration of Grado Wiki slug" in f.message for f in findings),
            findings,
        )

        # 5. Projects showcase slug colliding with Home slug or empty projects_list fails closed.
        mut_pcol = json.loads(json.dumps(orig))
        mut_pcol["projects_pages"]["en"] = "Home"
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_pcol, indent=2) + "\n")
        findings = self._run_check()
        self.assertTrue(any("duplicates" in f.message for f in findings), findings)

        mut_empty = json.loads(json.dumps(orig))
        mut_empty["projects_list"] = []
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_empty, indent=2) + "\n")
        findings = self._run_check()
        self.assertTrue(any("projects_list must be a non-empty list" in f.message for f in findings), findings)

        # 6. Referencing an untranslated repo doc in wiki_portal.json fails closed (100% Wiki portal coverage).
        _write(self.root, "docs/untranslated.md", "# Untranslated\n\nEnglish only.\n")
        mut_untr = json.loads(json.dumps(orig))
        mut_untr["sidebar_docs"].append({"doc": "docs/untranslated.md", "label": "Untranslated"})
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_untr, indent=2) + "\n")
        findings = self._run_check()
        self.assertTrue(
            any("wiki portal references untranslated doc 'docs/untranslated.md'" in f.message for f in findings),
            findings,
        )

    def test_cross_locale_wiki_projects_link_in_readme_fails(self) -> None:
        _write(
            self.root,
            "README.md",
            _read(self.root, "README.md")
            + "\nSee [projects](https://github.com/laqieer/fireemblem8-expansion/wiki/Projects-Built-on-FE8-Expansion).\n",
        )
        # JA mistakenly links to ZH Projects page instead of JA Projects page.
        _write(
            self.root,
            "README.ja.md",
            _read(self.root, "README.ja.md")
            + "\n[一覧](https://github.com/laqieer/fireemblem8-expansion/wiki/Projects-Built-on-FE8-Expansion-ZH) を参照。\n",
        )
        _write(
            self.root,
            "README.zh-Hans.md",
            _read(self.root, "README.zh-Hans.md")
            + "\n参见 [列表](https://github.com/laqieer/fireemblem8-expansion/wiki/Projects-Built-on-FE8-Expansion-ZH)。\n",
        )
        findings = self._run_check()
        self.assertTrue(
            any("should target localized wiki projects page" in f.message for f in findings),
            findings,
        )

    def test_rendered_showcase_table_escapes_pipes_and_rejects_wrong_locale_home_link(self) -> None:
        orig = _read_json(self.root, docs_i18n.WIKI_PORTAL_PATH)

        # 1. Pipe character and newline inside a project name are escaped so table stays 5 columns wide.
        mut_pipe = json.loads(json.dumps(orig))
        mut_pipe["projects_list"][0]["name"] = {
            "en": "Foo | Bar\nEdition",
            "ja": "Foo | Bar\n日本語版",
            "zh-Hans": "Foo | Bar\n中文版",
        }
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_pipe, indent=2) + "\n")
        self.assertEqual(self._run_check(), [])
        rendered = docs_i18n.render_wiki_framework_pages(self.root)["Projects-Built-on-FE8-Expansion.md"]
        self.assertIn("**Foo \\| Bar Edition**", rendered)
        self.assertEqual(docs_i18n._extract_tables(rendered), [(5, (5,))])

        # 2. Home-JA linking to English Projects slug outside the switcher fails closed.
        mut_loc = json.loads(json.dumps(orig))
        mut_loc["home_copy"]["ja"]["projects_link_note"] = "[プロジェクト](Projects-Built-on-FE8-Expansion)を参照。"
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_loc, indent=2) + "\n")
        findings = self._run_check()
        self.assertTrue(
            any("instead of localized projects page 'Projects-Built-on-FE8-Expansion-JA'" in f.message for f in findings),
            findings,
        )

    def test_table_headers_escape_pipes_and_downstream_project_wiki_slugs_validate(self) -> None:
        orig = _read_json(self.root, docs_i18n.WIKI_PORTAL_PATH)

        # 1. Pipe and newline inside configurable table headers and link labels stay escaped.
        mut_hdr = json.loads(json.dumps(orig))
        mut_hdr["projects_copy"]["en"]["table_headers"][0] = "Project | Name\nTitle"
        mut_hdr["projects_copy"]["ja"]["table_headers"][0] = "プロジェクト | 名前\n見出し"
        mut_hdr["projects_copy"]["zh-Hans"]["table_headers"][0] = "项目 | 名称\n标题"
        mut_hdr["projects_copy"]["en"]["source_label"] = "Repo | Src"
        mut_hdr["projects_copy"]["ja"]["source_label"] = "リポジトリ | ソース"
        mut_hdr["projects_copy"]["zh-Hans"]["source_label"] = "仓库 | 源码"
        mut_hdr["home_copy"]["en"]["grado_table_headers"][0] = "Lang | Edition"
        mut_hdr["home_copy"]["ja"]["grado_table_headers"][0] = "言語 | 版"
        mut_hdr["home_copy"]["zh-Hans"]["grado_table_headers"][0] = "语言 | 版本"
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_hdr, indent=2) + "\n")
        self.assertEqual(self._run_check(), [])
        rendered = docs_i18n.render_wiki_framework_pages(self.root)
        self.assertIn("| Project \\| Name Title |", rendered["Projects-Built-on-FE8-Expansion.md"])
        self.assertIn("[Repo \\| Src](", rendered["Projects-Built-on-FE8-Expansion.md"])
        self.assertEqual(docs_i18n._extract_tables(rendered["Projects-Built-on-FE8-Expansion.md"]), [(5, (5,))])
        self.assertIn("| Lang \\| Edition |", rendered["Home.md"])

        # 2. Downstream project supplying distinct trilingual wiki_slugs validates cleanly.
        mut_ds = json.loads(json.dumps(orig))
        mut_ds["projects_list"].append({
            "id": "custom-campaign",
            "name": {"en": "Custom Campaign", "ja": "カスタムキャンペーン", "zh-Hans": "自定义战役"},
            "kind": {"en": "Community project", "ja": "コミュニティ作品", "zh-Hans": "社区项目"},
            "languages": "EN · JA · ZH",
            "summary": {
                "en": "Community campaign built on the framework.",
                "ja": "フレームワーク上に構築されたコミュニティ作品です。",
                "zh-Hans": "基于本框架构建的社区战役作品。",
            },
            "url": "https://github.com/example/custom-campaign?a=1|2(v1)",
            "wiki_slugs": {
                "en": "Custom-Campaign-EN",
                "ja": "Custom-Campaign-JA",
                "zh-Hans": "Custom-Campaign-ZH",
            },
        })
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_ds, indent=2) + "\n")
        self.assertEqual(self._run_check(), [])
        self.assertIn("Custom-Campaign-JA", docs_i18n.get_wiki_declared_project_slugs(self.root))
        rendered_ds = docs_i18n.render_wiki_framework_pages(self.root)["Projects-Built-on-FE8-Expansion.md"]
        self.assertIn("https://github.com/example/custom-campaign?a=1%7C2%28v1%29", rendered_ds)
        self.assertEqual(docs_i18n._extract_tables(rendered_ds), [(5, (5, 5))])

        # 2b. Whitespace in project URL fails closed.
        mut_ws = json.loads(json.dumps(mut_ds))
        mut_ws["projects_list"][1]["url"] = "https://github.com/example/custom campaign"
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_ws, indent=2) + "\n")
        ws_findings = self._run_check()
        self.assertTrue(any("whitespace-free http/https URL" in f.message for f in ws_findings), ws_findings)

        # 3. Duplicate project wiki_slugs across locales fail closed.
        mut_dup = json.loads(json.dumps(mut_ds))
        mut_dup["projects_list"][1]["wiki_slugs"]["ja"] = "Custom-Campaign-EN"
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_dup, indent=2) + "\n")
        dup_findings = self._run_check()
        self.assertTrue(
            any("duplicates \"projects_list[2].wiki_slugs['en']\"" in f.message for f in dup_findings),
            dup_findings,
        )

        # 4. Unsafe traversal and trailing-newline project wiki_slugs fail closed.
        for bad_slug in ("../escape", "Custom-Campaign-ZH\n"):
            mut_bad = json.loads(json.dumps(mut_ds))
            mut_bad["projects_list"][1]["wiki_slugs"]["zh-Hans"] = bad_slug
            _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_bad, indent=2) + "\n")
            bad_findings = self._run_check()
            self.assertTrue(
                any("must be a safe single-segment wiki slug" in f.message for f in bad_findings),
                (bad_slug, bad_findings),
            )

        # 5. Wrong-locale English Wiki Home link and English README projects link fail closed.
        mut_en_home = json.loads(json.dumps(orig))
        mut_en_home["home_copy"]["en"]["projects_link_note"] = (
            "Browse [Projects](Projects-Built-on-FE8-Expansion-JA) for community hacks."
        )
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_en_home, indent=2) + "\n")
        en_home_findings = self._run_check()
        self.assertTrue(
            any("generated wiki Home.md links to 'Projects-Built-on-FE8-Expansion-JA'" in f.message for f in en_home_findings),
            en_home_findings,
        )

        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(orig, indent=2) + "\n")
        _write(
            self.root,
            "README.md",
            _read(self.root, "README.md")
            + "\nSee [projects](https://github.com/laqieer/fireemblem8-expansion/wiki/Projects-Built-on-FE8-Expansion-JA).\n",
        )
        _write(
            self.root,
            "README.ja.md",
            _read(self.root, "README.ja.md")
            + "\n[一覧](https://github.com/laqieer/fireemblem8-expansion/wiki/Projects-Built-on-FE8-Expansion-JA) を参照。\n",
        )
        _write(
            self.root,
            "README.zh-Hans.md",
            _read(self.root, "README.zh-Hans.md")
            + "\n参见 [列表](https://github.com/laqieer/fireemblem8-expansion/wiki/Projects-Built-on-FE8-Expansion-ZH)。\n",
        )
        en_readme_findings = self._run_check()
        self.assertTrue(
            any(
                f.file == "README.md" and "should target localized wiki projects page" in f.message
                for f in en_readme_findings
            ),
            en_readme_findings,
        )

    def test_workflow_dispatch_ci_diff_base_propagates_and_fails_closed(self) -> None:
        base_sha = _git(self.root, "rev-parse", "HEAD").stdout.strip()
        # 1. Explicit CLASSIFIED_BASE_SHA succeeds.
        dispatch_env = {
            "GITHUB_ACTIONS": "true",
            "GITHUB_WORKSPACE": self.root,
            "GITHUB_EVENT_NAME": "workflow_dispatch",
            "CLASSIFIED_BASE_SHA": base_sha,
        }
        detected, findings = docs_i18n.detect_ci_diff_base(self.root, environ=dispatch_env)
        self.assertEqual(findings, [])
        self.assertEqual(detected, base_sha)

        # 2. Without CLASSIFIED_BASE_SHA and without origin/<default_branch>, fails closed.
        missing_env = {
            "GITHUB_ACTIONS": "true",
            "GITHUB_WORKSPACE": self.root,
            "GITHUB_EVENT_NAME": "workflow_dispatch",
            "CLASSIFIED_BASE_SHA": "",
        }
        bad_base, bad_findings = docs_i18n.detect_ci_diff_base(self.root, environ=missing_env)
        self.assertIsNone(bad_base)
        self.assertTrue(
            any("cannot resolve authoritative workflow_dispatch diff base" in f.message for f in bad_findings),
            bad_findings,
        )

        # 3. With origin/<default_branch> present (standard fetch-depth: 0 CI checkout), resolves from GITHUB_EVENT_PATH.
        _git(self.root, "update-ref", "refs/remotes/origin/main", base_sha)
        event_file = os.path.join(self.root, ".tmp-dispatch-event.json")
        with open(event_file, "w", encoding="utf-8") as fh:
            json.dump({"repository": {"default_branch": "main"}}, fh)
        self.addCleanup(lambda: os.path.exists(event_file) and os.remove(event_file))
        default_env = {
            "GITHUB_ACTIONS": "true",
            "GITHUB_WORKSPACE": self.root,
            "GITHUB_EVENT_NAME": "workflow_dispatch",
            "GITHUB_EVENT_PATH": event_file,
        }
        ref_detected, ref_findings = docs_i18n.detect_ci_diff_base(self.root, environ=default_env)
        self.assertEqual(ref_findings, [])
        self.assertEqual(ref_detected, "origin/main")

    def test_wiki_portal_template_section_enforces_schema_and_parity(self) -> None:
        orig = _read_json(self.root, docs_i18n.WIKI_PORTAL_PATH)

        # 1. Missing template_doc or referencing an untranslated template_doc fails closed.
        mut_missing = json.loads(json.dumps(orig))
        del mut_missing["template_doc"]
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_missing, indent=2) + "\n")
        self.assertTrue(
            any("template_doc" in f.message for f in self._run_check()),
        )

        _write(self.root, "docs/untranslated_template.md", "# Untranslated\n\nEnglish only.\n")
        mut_untr = json.loads(json.dumps(orig))
        mut_untr["template_doc"] = "docs/untranslated_template.md"
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_untr, indent=2) + "\n")
        self.assertTrue(
            any("untranslated doc 'docs/untranslated_template.md'" in f.message for f in self._run_check()),
        )

        # 2. Drifted inline token or English CJK leakage in template_body fails closed.
        mut_tok = json.loads(json.dumps(orig))
        mut_tok["home_copy"]["ja"]["template_body"] += " `extra_token`"
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_tok, indent=2) + "\n")
        self.assertTrue(
            any("inline technical tokens diverge" in f.message for f in self._run_check()),
        )

        mut_cjk = json.loads(json.dumps(orig))
        mut_cjk["home_copy"]["en"]["template_body"] += " 中文泄露"
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_cjk, indent=2) + "\n")
        self.assertTrue(
            any("English document leaks unexpected CJK" in f.message for f in self._run_check()),
        )

    def test_social_preview_banner_enforces_readme_and_wiki_portal_contracts(self) -> None:
        orig = _read_json(self.root, docs_i18n.WIKI_PORTAL_PATH)

        # 1. Missing social_preview_image key or missing target file on disk fails closed.
        mut_missing_key = json.loads(json.dumps(orig))
        del mut_missing_key["social_preview_image"]
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_missing_key, indent=2) + "\n")
        self.assertTrue(
            any("social_preview_image" in f.message for f in self._run_check()),
        )

        mut_missing_file = json.loads(json.dumps(orig))
        mut_missing_file["social_preview_image"] = "preview/does-not-exist.png"
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_missing_file, indent=2) + "\n")
        self.assertTrue(
            any("links to missing repo file 'preview/does-not-exist.png'" in f.message for f in self._run_check()),
        )

        # 1b. Parentheses in banner or doc filenames are percent-encoded so missing
        #     `README.md)banner.png` cannot truncate to `README.md`, while an existing
        #     `preview/social-preview(large).png` resolves and validates cleanly.
        mut_paren_missing = json.loads(json.dumps(orig))
        mut_paren_missing["social_preview_image"] = "README.md)banner.png"
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_paren_missing, indent=2) + "\n")
        paren_missing_findings = self._run_check()
        self.assertTrue(
            any("links to missing repo file 'README.md)banner.png'" in f.message for f in paren_missing_findings),
            paren_missing_findings,
        )

        mut_doc_paren_missing = json.loads(json.dumps(orig))
        mut_doc_paren_missing["quickstart_links"].append(
            {
                "doc": "README.md)missing.md",
                "label": {"en": "Paren", "ja": "括弧", "zh-Hans": "括号"},
            }
        )
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_doc_paren_missing, indent=2) + "\n")
        doc_paren_findings = self._run_check()
        self.assertTrue(
            any("links to missing repo file 'README.md)missing.md'" in f.message for f in doc_paren_findings),
            doc_paren_findings,
        )

        paren_img_rel = "preview/social-preview(large).png"
        with open(os.path.join(self.root, "preview/social-preview.png"), "rb") as src_fh:
            png_bytes = src_fh.read()
        with open(os.path.join(self.root, paren_img_rel), "wb") as dst_fh:
            dst_fh.write(png_bytes)
        self.addCleanup(
            lambda: os.path.exists(os.path.join(self.root, paren_img_rel))
            and os.remove(os.path.join(self.root, paren_img_rel))
        )
        mut_paren_ok = json.loads(json.dumps(orig))
        mut_paren_ok["social_preview_image"] = paren_img_rel
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_paren_ok, indent=2) + "\n")
        self.assertEqual(self._run_check(), [])
        rendered_paren = docs_i18n.render_wiki_framework_pages(self.root)["Home.md"]
        self.assertIn("/raw/master/preview/social-preview%28large%29.png)", rendered_paren)

        # 2. Traversal, non-image extension, or query/fragment in social_preview_image fails closed.
        for bad_img in ("../escape.png", "/abs/banner.png", "docs/guide.md", "preview/social-preview.png?raw=1"):
            mut_bad = json.loads(json.dumps(orig))
            mut_bad["social_preview_image"] = bad_img
            _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_bad, indent=2) + "\n")
            self.assertTrue(
                any("must be a normalized repo-relative image path" in f.message for f in self._run_check()),
                bad_img,
            )

        # 3. Bracket/newline injection or English CJK leakage in banner_alt fails closed,
        #    while literal/trailing backslashes in banner_alt are escaped so `]` stays intact.
        for bad_alt in ("Broken [alt]", "Line1\nLine2"):
            mut_alt = json.loads(json.dumps(orig))
            mut_alt["home_copy"]["en"]["banner_alt"] = bad_alt
            _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_alt, indent=2) + "\n")
            self.assertTrue(
                any("banner_alt must be a single-line non-empty string" in f.message for f in self._run_check()),
                bad_alt,
            )

        mut_backslash = json.loads(json.dumps(orig))
        mut_backslash["home_copy"]["en"]["banner_alt"] = "FE8 Banner\\"
        mut_backslash["home_copy"]["ja"]["banner_alt"] = "FE8 バナー\\"
        mut_backslash["home_copy"]["zh-Hans"]["banner_alt"] = "FE8 横幅\\"
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_backslash, indent=2) + "\n")
        self.assertEqual(self._run_check(), [])
        rendered_bs = docs_i18n.render_wiki_framework_pages(self.root)["Home.md"]
        expected_bs_url = "https://github.com/laqieer/fireemblem8-expansion/raw/master/preview/social-preview.png"
        self.assertIn(f"![FE8 Banner\\\\]({expected_bs_url})", rendered_bs)
        bs_link_errors: list = []
        bs_targets = list(check_docs.extract_internal_link_targets(rendered_bs, errors=bs_link_errors))
        self.assertEqual(bs_link_errors, [])
        self.assertIn((5, expected_bs_url), bs_targets)

        mut_alt_cjk = json.loads(json.dumps(orig))
        mut_alt_cjk["home_copy"]["en"]["banner_alt"] = "FE8 バナー"
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(mut_alt_cjk, indent=2) + "\n")
        self.assertTrue(
            any("English document leaks unexpected CJK" in f.message for f in self._run_check()),
        )

        # Restore valid portal and verify README image-link trilingual parity fails if one locale omits banner.
        _write(self.root, docs_i18n.WIKI_PORTAL_PATH, json.dumps(orig, indent=2) + "\n")
        _write(
            self.root,
            "README.md",
            _read(self.root, "README.md").replace(
                "🌐 **English** | [日本語](README.ja.md) | [简体中文](README.zh-Hans.md)\n\n",
                "🌐 **English** | [日本語](README.ja.md) | [简体中文](README.zh-Hans.md)\n\n"
                "![Banner](preview/social-preview.png)\n\n",
            ),
        )
        _write(
            self.root,
            "README.zh-Hans.md",
            _read(self.root, "README.zh-Hans.md").replace(
                "🌐 [English](README.md) | [日本語](README.ja.md) | **简体中文**\n\n",
                "🌐 [English](README.md) | [日本語](README.ja.md) | **简体中文**\n\n"
                "![横幅](preview/social-preview.png)\n\n",
            ),
        )
        readme_findings = self._run_check()
        self.assertTrue(
            any(f.file == "README.ja.md" and "internal link targets" in f.message for f in readme_findings),
            readme_findings,
        )
        _write(
            self.root,
            "README.ja.md",
            _read(self.root, "README.ja.md").replace(
                "🌐 [English](README.md) | **日本語** | [简体中文](README.zh-Hans.md)\n\n",
                "🌐 [English](README.md) | **日本語** | [简体中文](README.zh-Hans.md)\n\n"
                "![バナー](preview/social-preview.png)\n\n",
            ),
        )
        self.assertEqual(self._run_check(), [])


if __name__ == "__main__":
    unittest.main()
