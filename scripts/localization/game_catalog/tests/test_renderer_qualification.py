"""Focused tests for #375 selected text renderer and locale resource qualification."""

from __future__ import annotations

import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from scripts.generated_data.schema import SchemaInputs
from scripts.localization.game_catalog.build import (
    DEFAULT_EU_AUTHORED_PATHS,
    admit_english_catalog,
    build_game_catalog,
    compose_game_catalog,
    validate_cjk_atlas_report_consistency,
)
from scripts.localization.game_catalog.control_streams import (
    EventContinuationModel,
    EventTextMode,
)
from scripts.localization.game_catalog.model import GameCatalogError
from scripts.localization.game_locales.fixed_width_labels import (
    CANONICAL_ENGLISH_NARROW_LABEL_OVERFLOW_SHA256,
    FixedWidthLabelError,
    build_fixed_width_label_metrics,
)
from scripts.localization.game_locales.width_contract import (
    TextRenderer,
    TextWidthContractError,
    WidthMetrics,
    apply_width_contract,
    classify_targets,
    insert_safe_line_breaks,
    load_width_registry,
)

ROOT = Path(__file__).resolve().parents[4]
REGISTRY_PATH = ROOT / "texts/locales/mapping/text_width_contexts.json"


def _write_minimal_fixture(
    directory: Path,
    *,
    en_texts: list[tuple[str, str]],
    ja_texts: list[str] | None = None,
    fr_texts: list[str] | None = None,
    event_header: str = "",
) -> dict[str, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    defs_path = directory / "textdefs.txt"
    defs_path.write_text(
        "[X] = 0x00\n"
        "[NL] = 0x01\n"
        "[2NL] = 0x02\n"
        "[A] = 0x03\n"
        "[OpenMidLeft] = 0x0A\n"
        "[LoadFace] = 0x10\n"
        "[Tact] = 0x80, 0x20\n",
        encoding="utf-8",
    )
    texts_lines = []
    header_lines = ["#ifndef MSG_H", "#define MSG_H"]
    mapping_rows = []
    eu_rows = []
    ja_lines = []
    fr_lines = []
    for idx, (macro, body) in enumerate(en_texts):
        texts_lines.append(f"## {macro}\n{body}\n")
        header_lines.append(f"#define {macro} 0x{idx:04X}")
        mapping_rows.append({
            "target_id": f"0x{idx:04X}",
            "state": "verified",
            "source": {"kind": "indexed", "layout": "FE8J", "id": f"0x{idx:04X}"},
            "verification": {
                "method": "fixture",
                "evidence": "fixture",
                "evidence_kind": "fixture",
                "source_table": "fixture",
                "source_symbol": "fixture",
                "source_key": "fixture",
                "subsystem": "fixture",
                "rationale": "fixture",
                "confidence": "high",
            },
        })
        eu_rows.append({
            "target_id": f"0x{idx:04X}",
            "fe8eu_id": f"0x{idx:04X}",
            "state": "verified",
            "source": {"kind": "indexed", "layout": "FE8EU", "id": f"0x{idx:04X}"},
        })
        ja_body = ja_texts[idx] if ja_texts is not None else "あ"
        fr_body = fr_texts[idx] if fr_texts is not None else "Ok"
        ja_lines.append(f"#0x{idx:04X}\n{ja_body}\n")
        fr_lines.append(f"#0x{idx:04X}\n{fr_body}\n")
    header_lines.append(f"#define MSG_COUNT 0x{len(en_texts):04X}")
    header_lines.append("#endif\n")

    texts_path = directory / "texts.txt"
    texts_path.write_text("".join(texts_lines), encoding="utf-8")
    msg_h_path = directory / "msg.h"
    msg_h_path.write_text("\n".join(header_lines), encoding="utf-8")
    mapping_path = directory / "mapping.json"
    mapping_path.write_text(
        json.dumps({
            "schema_version": 2,
            "kind": "fe8u-locale-mapping",
            "authority": "verified",
            "authoritative": True,
            "locale_ids": ["ja", "zh-Hans"],
            "note": "fixture",
            "rows": mapping_rows,
        }),
        encoding="utf-8",
    )
    eu_mapping_path = directory / "eu_mapping.json"
    eu_mapping_path.write_text(
        json.dumps({
            "format": 1,
            "kind": "fe8eu-to-fe8u-target-map",
            "authoritative": True,
            "locale_ids": ["fr", "de", "es", "it"],
            "target_count": len(en_texts),
            "source_message_count": len(en_texts),
            "rows": eu_rows,
        }),
        encoding="utf-8",
    )
    ja_indexed_path = directory / "ja_indexed.txt"
    ja_indexed_path.write_text("".join(ja_lines), encoding="utf-8")
    ja_raw_path = ROOT / "texts/locales/ja/raw.json"
    zh_indexed_path = directory / "zh_indexed.txt"
    zh_indexed_path.write_text("".join(ja_lines), encoding="utf-8")
    zh_raw_path = ROOT / "texts/locales/zh-Hans/raw.json"
    fr_indexed_path = directory / "fr_indexed.txt"
    fr_indexed_path.write_text("".join(fr_lines), encoding="utf-8")
    fr_authored_path = ROOT / DEFAULT_EU_AUTHORED_PATHS["fr"]
    aliases_path = directory / "aliases.json"
    aliases_path.write_text(
        json.dumps({
            "schema_version": 1,
            "kind": "fe8u-fixed-width-display-aliases",
            "policy": {
                "aliases_are_surface_specific": True,
                "canonical_catalog_payloads_unchanged": True,
                "every_canonical_overflow_requires_alias": True,
                "non_overflow_aliases_forbidden": True,
            },
            "aliases": {
                "ja": {"character_name_40": {}, "class_name_64": {}, "item_name_56": {}},
                "zh-Hans": {"character_name_40": {}, "class_name_64": {}, "item_name_56": {}},
            },
        }),
        encoding="utf-8",
    )
    events_dir = directory / "events"
    events_dir.mkdir(exist_ok=True)
    if event_header:
        (events_dir / "fixture-eventscript.h").write_text(event_header, encoding="utf-8")
    return {
        "texts": texts_path,
        "defs": defs_path,
        "header": msg_h_path,
        "mapping": mapping_path,
        "eu_mapping": eu_mapping_path,
        "ja_indexed": ja_indexed_path,
        "ja_raw": ja_raw_path,
        "zh_indexed": zh_indexed_path,
        "zh_raw": zh_raw_path,
        "fr_indexed": fr_indexed_path,
        "fr_authored": fr_authored_path,
        "aliases": aliases_path,
        "events": events_dir,
    }


def _synthetic_font_metrics(
    *,
    ascii_system: dict[int, int] | None = None,
    ascii_talk: dict[int, int] | None = None,
    ja_system: dict[int, int] | None = None,
    ja_talk: dict[int, int] | None = None,
    fr_system: dict[int, int] | None = None,
    fr_talk: dict[int, int] | None = None,
) -> dict:
    base_ascii = {code: 6 for code in range(0x20, 0x80)}
    base_ascii[ord(" ")] = 4
    sys_a = dict(base_ascii)
    if ascii_system:
        sys_a.update(ascii_system)
    talk_a = dict(base_ascii)
    if ascii_talk:
        talk_a.update(ascii_talk)
    return {
        "ascii": {"system": sys_a, "talk": talk_a},
        "localized": {
            "ja": {
                "system": {ord("あ"): 10, ord("日"): 10, **(ja_system or {})},
                "talk": {ord("あ"): 10, ord("日"): 10, **(ja_talk or {})},
            },
            "fr": {
                "system": {ord("é"): 6, ord("à"): 6, **(fr_system or {})},
                "talk": {ord("é"): 6, ord("à"): 6, **(fr_talk or {})},
            },
        },
        "inputs": {
            "compiler_context": "fixture",
            "source_root": str(ROOT),
            "renderer_object": "fontgrp.o",
            "font_objects": ("fontgrp-data.o", "localized_font_data.o"),
            "locale_mask": 0x0B,
        },
    }


class RendererQualificationTests(unittest.TestCase):
    def test_non_3414_catalog_qualifies_en_eu_and_cjk_with_wrapping(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            event_src = (
                "CONST_DATA EventListScr EventScr_Fixture[] = {\n"
                "    SOLOTEXTBOXSTART\n"
                "    TEXTSHOW(0x0003)\n"
                "    TEXTEND\n"
                "    EvtTextStartType2\n"
                "    TEXTSHOW(0x0004)\n"
                "    TEXTEND\n"
                "    SetBackground(0)\n"
                "    TEXTSHOW(0x0005)\n"
                "    TEXTEND\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n"
            )
            paths = _write_minimal_fixture(
                root,
                en_texts=[
                    ("MSG_CHAR", "Odo[X]"),
                    ("MSG_CLASS", "Knight[X]"),
                    ("MSG_ITEM", "Iron Sword[X]"),
                    ("MSG_BOX", "Short box line.[A][2NL]Second page.[A][X]"),
                    ("MSG_CG", "Short CG line.[A][X]"),
                    ("MSG_TALK", "Talk line that passes 192px cleanly.[A][X]"),
                ],
                ja_texts=[
                    "あ",
                    "ああ",
                    "あああ",
                    "ああああああああああああああああああああああ",  # 220px -> wraps <= 192px
                    "ああああああああああああああああああ",  # 180px -> wraps <= 160px
                    "ああああああああああああああああああああああああああ",  # 260px -> wraps <= 240px
                ],
                fr_texts=[
                    "Odo",
                    "Chev.",
                    "Epée",
                    "Un très long texte français dans une boîte de dialogue qui doit se couper.",
                    "Texte court sur image.",
                    "Une conversation française avec des mots accentués comme étudiant.",
                ],
                event_header=event_src,
            )
            metrics = _synthetic_font_metrics(
                fr_system={ord("è"): 6, ord("ç"): 6, ord("î"): 4, ord("é"): 6, ord("à"): 6},
                fr_talk={ord("è"): 6, ord("ç"): 6, ord("î"): 4, ord("é"): 6, ord("à"): 6},
            )
            build = build_game_catalog(
                english_texts_path=paths["texts"],
                english_definitions_path=paths["defs"],
                ja_indexed_path=paths["ja_indexed"],
                ja_raw_path=paths["ja_raw"],
                zh_indexed_path=paths["zh_indexed"],
                zh_raw_path=paths["zh_raw"],
                mapping_path=paths["mapping"],
                eu_mapping_path=paths["eu_mapping"],
                eu_indexed_paths={"fr": paths["fr_indexed"]},
                target_header_path=paths["header"],
                fixed_width_aliases_path=paths["aliases"],
                event_root_path=paths["events"],
                font_metrics=metrics,
                enabled_locales=("ja", "fr"),
                ja_raw_expected_repository=None,
                ja_raw_expected_revision=None,
            )
            self.assertEqual(build.target_count, 6)
            self.assertEqual(set(build.report["width_validation"]), {"en", "ja", "fr"})
            self.assertGreater(
                build.report["width_validation"]["ja"]["generated_line_break_count"], 0
            )
            self.assertGreater(
                build.report["width_validation"]["fr"]["generated_line_break_count"], 0
            )
            # Accented French words must never split mid-word after a non-ASCII letter.
            fr_box = build.locale_bundle("fr").entries[3].encoded_bytes.decode("utf-8")
            self.assertNotIn("é\x01", fr_box)
            self.assertNotIn("è\x01", fr_box)
            self.assertNotIn("î\x01", fr_box)
            self.assertNotIn("ç\x01", fr_box)

    def test_overwide_english_narrow_name_fails_even_with_short_translations(self):
        # Negative control 1: English narrow labels bypass neither 40/56/64px limits
        # nor are exempted when JA/ZH translations fit.
        en_payloads = {0x0001: b"TooWideEnglishHeroName\x00"}
        ja_payloads = {0x0001: "オド".encode("utf-8") + b"\x00"}
        metrics = _synthetic_font_metrics(
            ja_system={ord("オ"): 10, ord("ド"): 10},
        )
        for surface, budget in (
            ("character_name_40", 40),
            ("item_name_56", 56),
            ("class_name_64", 64),
        ):
            with self.subTest(surface=surface):
                with self.assertRaisesRegex(FixedWidthLabelError, f"en/{surface}/0x0001"):
                    build_fixed_width_label_metrics(
                        ROOT,
                        localized_payloads={"en": en_payloads, "ja": ja_payloads},
                        compiled_surface_targets={
                            "character_name_40": (0x0001,) if surface == "character_name_40" else (),
                            "item_name_56": (0x0001,) if surface == "item_name_56" else (),
                            "class_name_64": (0x0001,) if surface == "class_name_64" else (),
                        },
                        font_metrics=metrics,
                    )

        # Modifying even a single byte of a canonical vanilla EN overflow (0x0253) fails.
        self.assertIn(0x0253, CANONICAL_ENGLISH_NARROW_LABEL_OVERFLOW_SHA256)
        with self.assertRaisesRegex(FixedWidthLabelError, "en/character_name_40/0x0253"):
            build_fixed_width_label_metrics(
                ROOT,
                localized_payloads={"en": {0x0253: b"Mercenary!\x00"}},
                compiled_surface_targets={
                    "character_name_40": (0x0253,),
                    "item_name_56": (),
                    "class_name_64": (),
                },
                font_metrics=metrics,
            )

    def test_overwide_box_fails_in_ge_3414_custom_catalog(self):
        # Negative control 2: catalog cardinality >= 3414 never disables box-width checks.
        registry = load_width_registry(REGISTRY_PATH)
        target_count = 3420
        payloads = [b"Ok\x00"] * target_count
        payloads[3415] = b"W" * 35 + b"\x00"  # 35 * 6 = 210px > 192px
        model = EventContinuationModel(
            source_path="fixture-eventscript.h",
            target_id=3415,
            start_kind="TEXTSHOW",
            continuation_count=0,
            text_mode=EventTextMode.SOLO_BOX,
        )
        metrics = _synthetic_font_metrics()
        with self.assertRaisesRegex(TextWidthContractError, "0x0D57.*box_dialogue_192.*210px"):
            apply_width_contract(
                repo_root=ROOT,
                locale="en",
                target_payloads=tuple(payloads),
                registry=registry,
                compiled_models=(model,),
                compiled_direct_talk={},
                fixed_label_ids=frozenset(),
                description_target_ids=frozenset(),
                font_metrics=metrics,
                rewrite=False,
            )

    def test_schema_inputs_override_preserves_inherited_description_tables(self):
        # Negative control 3: overriding characters in SchemaInputs must NOT drop
        # inherited classes/items description requirements (system + talk).
        from scripts.localization.game_catalog.build import _resolve_description_target_ids

        real_chars = ROOT / "src/data/characters.json"
        self.assertTrue(real_chars.is_file(), f"missing {real_chars}")
        inputs = SchemaInputs(sources={"characters": str(real_chars)})
        desc_ids = _resolve_description_target_ids(
            ROOT, target_count=3414, schema_inputs=inputs
        )
        assert desc_ids is not None
        # 0x0333 is CLASS_EIRIKA_LORD descTextId in src/data_classes.c (inherited!)
        # 0x0407 is ITEM_SWORD_IRON descTextId in src/data_items.c (inherited!)
        self.assertIn(0x0333, desc_ids)
        self.assertIn(0x0407, desc_ids)

        # Empty compiled_description_targets must NOT fall back to scraping vanilla src/data_*.c!
        self.assertEqual(
            _resolve_description_target_ids(
                ROOT, target_count=3414, compiled_description_targets=frozenset()
            ),
            frozenset(),
        )

        # Verify missing glyph in talk font for an inherited class description fails loudly!
        registry = load_width_registry(REGISTRY_PATH)
        payloads = [b"A\x00"] * 3414
        payloads[0x0333] = "あ".encode("utf-8") + b"\x00"
        metrics_missing_talk = _synthetic_font_metrics(
            ja_system={ord("あ"): 10},
            ja_talk={},
        )
        metrics_missing_talk["localized"]["ja"]["talk"].pop(ord("あ"), None)
        with self.assertRaisesRegex(TextWidthContractError, "0x0333.*U\\+3042"):
            apply_width_contract(
                repo_root=ROOT,
                locale="ja",
                target_payloads=tuple(payloads),
                registry=registry,
                compiled_models=(),
                compiled_direct_talk={},
                compiled_direct_box={},
                compiled_direct_cg={},
                compiled_direct_subtitle={},
                fixed_label_ids=frozenset(),
                description_target_ids=desc_ids,
                font_metrics=metrics_missing_talk,
            )

    def test_missing_glyph_fails_for_box_inherited_system_premeasurement_and_cg(self):
        # Negative control 4: box_dialogue_192 requires BOTH talk draw AND system
        # inherited-font premeasurement; missing glyph in either style fails loudly.
        registry = load_width_registry(REGISTRY_PATH)
        box_model = EventContinuationModel(
            source_path="fixture.h",
            target_id=1,
            start_kind="TEXTSHOW",
            continuation_count=0,
            text_mode=EventTextMode.SOLO_BOX,
        )
        cg_model = EventContinuationModel(
            source_path="fixture.h",
            target_id=2,
            start_kind="TEXTSHOW",
            continuation_count=0,
            text_mode=EventTextMode.CG,
        )
        payloads = (
            b"A\x00",
            "日".encode("utf-8") + b"\x00",
            "日".encode("utf-8") + b"\x00",
        )
        # Missing '日' in system font must fail box_dialogue_192 premeasurement!
        m_no_sys = _synthetic_font_metrics()
        m_no_sys["localized"]["ja"]["system"].pop(ord("日"), None)
        with self.assertRaisesRegex(TextWidthContractError, "0x0001.*box_dialogue_192/system/box_dimensions"):
            apply_width_contract(
                repo_root=ROOT,
                locale="ja",
                target_payloads=payloads,
                registry=registry,
                compiled_models=(box_model,),
                compiled_direct_talk={},
                fixed_label_ids=frozenset(),
                description_target_ids=frozenset(),
                font_metrics=m_no_sys,
            )
        # Missing '日' in talk font must fail cg_dialogue_160!
        m_no_talk = _synthetic_font_metrics()
        m_no_talk["localized"]["ja"]["talk"].pop(ord("日"), None)
        with self.assertRaisesRegex(TextWidthContractError, "0x0002.*cg_dialogue_160"):
            apply_width_contract(
                repo_root=ROOT,
                locale="ja",
                target_payloads=payloads,
                registry=registry,
                compiled_models=(cg_model,),
                compiled_direct_talk={},
                fixed_label_ids=frozenset(),
                description_target_ids=frozenset(),
                font_metrics=m_no_talk,
            )

    def test_stale_cjk_atlas_metrics_and_reports_fail_loudly(self):
        # Negative control 5: committed repo is consistent; any stale atlas hash in
        # manifest, disk binary, fixed_width_label_metrics, ending_layout_metrics, or
        # final_mapping_report fails loudly.
        observed = validate_cjk_atlas_report_consistency(ROOT)
        self.assertEqual(
            set(observed), {"ja.system", "ja.talk", "zh-Hans.system", "zh-Hans.talk"}
        )

        with tempfile.TemporaryDirectory() as tmp:
            copy_root = Path(tmp)
            for rel in (
                "graphics/fonts/cjk",
                "texts/locales/mapping/fixed_width_label_metrics.json",
                "texts/locales/mapping/ending_layout_metrics.json",
                "texts/locales/mapping/final_mapping_report.json",
            ):
                src = ROOT / rel
                dst = copy_root / rel
                if src.is_dir():
                    shutil.copytree(src, dst)
                else:
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dst)
            validate_cjk_atlas_report_consistency(copy_root)

            # Tamper fixed_width_label_metrics.json font_inputs.ja.widths_sha256
            fixed_path = copy_root / "texts/locales/mapping/fixed_width_label_metrics.json"
            original_fixed = fixed_path.read_bytes()
            fixed_doc = json.loads(original_fixed)
            fixed_doc["font_inputs"]["ja"]["widths_sha256"] = "0" * 64
            fixed_path.write_text(json.dumps(fixed_doc), encoding="utf-8")
            with self.assertRaisesRegex(GameCatalogError, "stale ja\\.system atlas identity"):
                validate_cjk_atlas_report_consistency(copy_root)
            fixed_path.write_bytes(original_fixed)

            # Tamper final_mapping_report.json["inputs"] unconditionally (both digests!)
            final_path = copy_root / "texts/locales/mapping/final_mapping_report.json"
            original_final = final_path.read_bytes()
            for digest_key in ("fixed_width_label_metrics_sha256", "ending_layout_metrics_sha256"):
                final_doc = json.loads(original_final)
                self.assertIn("inputs", final_doc)
                self.assertIn(digest_key, final_doc["inputs"])
                final_doc["inputs"][digest_key] = "f" * 64
                final_path.write_text(json.dumps(final_doc), encoding="utf-8")
                with self.assertRaisesRegex(GameCatalogError, digest_key):
                    validate_cjk_atlas_report_consistency(copy_root)
            final_path.write_bytes(original_final)

            # Deleting any dependent report (fixed_width_label_metrics, ending_layout_metrics,
            # or final_mapping_report) must fail loudly (Round-59 findings 4940282899 & 4940282958).
            for rel_missing in (
                "texts/locales/mapping/fixed_width_label_metrics.json",
                "texts/locales/mapping/ending_layout_metrics.json",
                "texts/locales/mapping/final_mapping_report.json",
            ):
                missing_p = copy_root / rel_missing
                saved = missing_p.read_bytes()
                missing_p.unlink()
                try:
                    with self.assertRaisesRegex(
                        GameCatalogError, re.escape(Path(rel_missing).name)
                    ):
                        validate_cjk_atlas_report_consistency(copy_root)
                finally:
                    missing_p.write_bytes(saved)

            # Tamper on-disk atlas binary vs manifest.json
            widths_path = copy_root / "graphics/fonts/cjk/ja.system.widths.u8"
            raw_widths = bytearray(widths_path.read_bytes())
            raw_widths[0] ^= 1
            widths_path.write_bytes(bytes(raw_widths))
            with self.assertRaisesRegex(GameCatalogError, "ja\\.system\\.widths SHA-256"):
                validate_cjk_atlas_report_consistency(copy_root)

    def test_wrapping_induced_final_storage_overflow_fails_before_publication(self):
        # Negative control 6: unwrapped payload fits max_storage_bytes, but generated
        # line-break insertion pushes final payload past max_storage_bytes.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 26 Japanese chars = 78 bytes + 1 NUL = 79 bytes unwrapped.
            # Width = 260px > 240px -> inserts 1 NL byte -> 80 bytes post-wrap!
            ja_26 = "あ" * 26
            paths = _write_minimal_fixture(
                root,
                en_texts=[("MSG_WRAP_OVF", "Short[X]")],
                ja_texts=[ja_26],
            )
            metrics = _synthetic_font_metrics()
            # Fits at 80 bytes:
            ok_build = build_game_catalog(
                english_texts_path=paths["texts"],
                english_definitions_path=paths["defs"],
                ja_indexed_path=paths["ja_indexed"],
                ja_raw_path=paths["ja_raw"],
                zh_indexed_path=paths["zh_indexed"],
                zh_raw_path=paths["zh_raw"],
                mapping_path=paths["mapping"],
                target_header_path=paths["header"],
                fixed_width_aliases_path=paths["aliases"],
                event_root_path=paths["events"],
                font_metrics=metrics,
                max_storage_bytes=80,
                enabled_locales=("ja",),
                ja_raw_expected_repository=None,
                ja_raw_expected_revision=None,
            )
            self.assertEqual(len(ok_build.locale_bundle("ja").entries[0].encoded_bytes), 80)
            # Fails at 79 bytes (fits unwrapped 79B, overflows after 1B wrap insertion!):
            with self.assertRaisesRegex(GameCatalogError, "80 bytes.*exceeds.*0x4F"):
                build_game_catalog(
                    english_texts_path=paths["texts"],
                    english_definitions_path=paths["defs"],
                    ja_indexed_path=paths["ja_indexed"],
                    ja_raw_path=paths["ja_raw"],
                    zh_indexed_path=paths["zh_indexed"],
                    zh_raw_path=paths["zh_raw"],
                    mapping_path=paths["mapping"],
                    target_header_path=paths["header"],
                    fixed_width_aliases_path=paths["aliases"],
                    event_root_path=paths["events"],
                    font_metrics=metrics,
                    max_storage_bytes=79,
                    enabled_locales=("ja",),
                    ja_raw_expected_repository=None,
                    ja_raw_expected_revision=None,
                )

    def test_english_admission_respects_selected_font_metrics(self):
        # Selected font metrics widening ASCII 'W' from 6px to 16px must reject an
        # English box string that would fit under stock widths.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            event_src = (
                "CONST_DATA EventListScr EventScr_Box[] = {\n"
                "    SOLOTEXTBOXSTART\n"
                "    TEXTSHOW(0x0000)\n"
                "    TEXTEND\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n"
            )
            paths = _write_minimal_fixture(
                root,
                en_texts=[("MSG_WBOX", "WWWWWWWWWWWWW[X]")],  # 13 W's
                event_header=event_src,
            )
            narrow_metrics = _synthetic_font_metrics(ascii_talk={ord("W"): 10})  # 130px <= 192px
            report = admit_english_catalog(
                english_texts_path=paths["texts"],
                english_definitions_path=paths["defs"],
                target_header_path=paths["header"],
                fixed_width_aliases_path=paths["aliases"],
                event_root_path=paths["events"],
                font_metrics=narrow_metrics,
            )
            self.assertEqual(report["width_validation"]["en"]["target_count"], 1)

            wide_metrics = _synthetic_font_metrics(ascii_talk={ord("W"): 16})  # 208px > 192px
            with self.assertRaisesRegex(GameCatalogError, "box_dialogue_192.*208px"):
                admit_english_catalog(
                    english_texts_path=paths["texts"],
                    english_definitions_path=paths["defs"],
                    target_header_path=paths["header"],
                    fixed_width_aliases_path=paths["aliases"],
                    event_root_path=paths["events"],
                    font_metrics=wide_metrics,
                )

    def test_accented_latin_safe_break_preserves_words(self):
        metrics = WidthMetrics(
            locale="fr",
            style="talk",
            ascii_widths={code: 6 for code in range(0x20, 0x80)},
            cjk_widths={ord("é"): 6, ord("à"): 6, ord("ç"): 6},
        )
        wrapped, inserted = insert_safe_line_breaks(
            "bonjour étudiant français\x00".encode("utf-8"),
            metrics=metrics,
            max_pixels=72,
            source_name="fr-wrap",
        )
        self.assertGreater(inserted, 0)
        lines = wrapped[:-1].decode("utf-8").split("\x01")
        for line in lines:
            self.assertNotIn("étudi", line if not line.strip().startswith("étudiant") else "")
        self.assertIn("étudiant", wrapped.decode("utf-8"))
        self.assertIn("français", wrapped.decode("utf-8"))

    def test_tutorial_box_non_event_renderers_stale_aliases_and_fallback_baselines(self):
        # 1. Queued tutorial boxes, CH8 route-split boxes, StartBoxDialogue, StartCgText,
        #    and symbolic StartSubtitleHelp(MSG_872) all get their actual renderers!
        registry = load_width_registry(REGISTRY_PATH)
        assignments, _ = classify_targets(ROOT, target_count=3414, registry=registry)
        for tid in (0x091A, 0x091B, 0x091C, 0x093F, 0x0940, 0x0950, 0x0C17, 0x0C18, 0x084B):
            self.assertIn(
                "box_dialogue_192",
                {r.context for r in assignments[tid]},
                f"expected box_dialogue_192 for 0x{tid:04X}",
            )
        for tid in (0x0C44, 0x0C48, 0x0C4D, 0x0C4C, 0x0C51):
            self.assertIn(
                "cg_dialogue_160",
                {r.context for r in assignments[tid]},
                f"expected cg_dialogue_160 for 0x{tid:04X}",
            )
        self.assertIn(
            "subtitle_help_scroll",
            {r.context for r in assignments[0x0872]},
        )

        # 2. Stale / mis-surfaced alias targeting an active non-surface ID fails loudly!
        with tempfile.TemporaryDirectory() as tmp:
            bad_aliases = Path(tmp) / "aliases.json"
            bad_aliases.write_text(
                json.dumps({
                    "schema_version": 1,
                    "kind": "fe8u-fixed-width-display-aliases",
                    "policy": {
                        "aliases_are_surface_specific": True,
                        "canonical_catalog_payloads_unchanged": True,
                        "every_canonical_overflow_requires_alias": True,
                        "non_overflow_aliases_forbidden": True,
                    },
                    "aliases": {
                        "ja": {
                            "character_name_40": {"0x0002": "あ"},  # 0x0002 is NOT in character_name_40!
                            "class_name_64": {},
                            "item_name_56": {},
                        },
                        "zh-Hans": {
                            "character_name_40": {},
                            "class_name_64": {},
                            "item_name_56": {},
                        },
                    },
                }),
                encoding="utf-8",
            )
            metrics = _synthetic_font_metrics()
            with self.assertRaisesRegex(FixedWidthLabelError, "non-character 0x0002"):
                build_fixed_width_label_metrics(
                    ROOT,
                    localized_payloads={
                        "en": {1: b"Odo\x00", 2: b"Knight\x00"},
                        "ja": {1: "あ".encode("utf-8") + b"\x00", 2: "あ".encode("utf-8") + b"\x00"},
                    },
                    fallback_payloads={1: b"Odo\x00", 2: b"Knight\x00"},
                    aliases_path=bad_aliases,
                    compiled_surface_targets={
                        "character_name_40": frozenset((1,)),
                        "class_name_64": frozenset((2,)),
                        "item_name_56": frozenset(),
                    },
                    font_metrics=metrics,
                )

        # 3. Non-en locale falling back to verbatim vanilla English overflow passes canonical baseline!
        from scripts.localization.game_catalog.english_source import load_english_source_entries
        en_entries = load_english_source_entries(
            ROOT / "texts/texts.txt", ROOT / "texts/textdefs.txt", target_count=3414
        )
        en_by_id = {e.target_id: e.encoded_bytes for e in en_entries}
        en_payloads = tuple(e.encoded_bytes for e in en_entries)
        build_fixed_width_label_metrics(
            ROOT,
            localized_payloads={"en": {0x0253: en_by_id[0x0253]}, "ja": {}},
            fallback_payloads={0x0253: en_by_id[0x0253]},
            compiled_surface_targets={
                "character_name_40": frozenset((0x0253,)),
                "class_name_64": frozenset(),
                "item_name_56": frozenset(),
            },
        )
        ja_none = [None] * 3414
        apply_width_contract(
            repo_root=ROOT,
            locale="ja",
            target_payloads=tuple(ja_none),
            fallback_payloads=en_payloads,
            registry=registry,
            compiled_models=(
                EventContinuationModel(
                    target_id=0x08DD,
                    start_kind="TEXTSHOW",
                    continuation_count=0,
                    source_path="ch2-wm.h",
                    text_mode=EventTextMode.BOX_TYPE5,
                ),
            ),
            compiled_direct_talk={},
            compiled_direct_box={},
            compiled_direct_cg={},
            compiled_direct_subtitle={},
            fixed_label_ids=frozenset(),
            description_target_ids=frozenset(),
        )

    def test_standalone_non_3414_catalog_does_not_inherit_stock_fixed_width_ids(self):
        # A non-3414 custom catalog with multi-line dialogue at 0x0025 must not inherit
        # stock 3414-entry FE8U fixed_width_label IDs when no compile_context/schema_inputs exist.
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            en_texts = [(f"MSG_{i:03X}", "Line one[NL]Line two[X]") for i in range(0x30)]
            fixture = _write_minimal_fixture(work, en_texts=en_texts)
            report = admit_english_catalog(
                english_texts_path=fixture["texts"],
                english_definitions_path=fixture["defs"],
                target_header_path=fixture["header"],
                event_root_path=fixture["events"],
                fixed_width_aliases_path=fixture["aliases"],
            )
            self.assertEqual(report["target_count"], 0x30)

    def test_pr531_round2_queue_capacity_helpbox_cg_viewport_and_zero_name_id(self):
        compiler = shutil.which("arm-none-eabi-gcc")
        if compiler is None:
            self.skipTest("arm-none-eabi-gcc is required for compiled renderer observations")
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            src = work / "probe_r2.c"
            obj = work / "probe_r2.o"
            ctx = work / "ctx.json"
            ctx.write_text(
                json.dumps({
                    "schema_version": 1,
                    "kind": "fe8-selected-text-inputs",
                    "source_root": str(ROOT),
                    "linker": shutil.which("arm-none-eabi-ld") or "arm-none-eabi-ld",
                    "units": [{
                        "logical_source": "src/probe_r2.c",
                        "selected_source": str(src),
                        "compiler_input": str(src),
                        "object": str(obj),
                        "compiler_argv": [
                            compiler, "-std=gnu99", "-mcpu=arm7tdmi", "-mthumb",
                            "-mthumb-interwork", "-DMODERN=1", "-Iinclude", "-I.",
                            "-O0", "-g2", "-c", str(src), "-o", str(obj),
                        ],
                        "preprocessor_argv": [],
                    }],
                }),
                encoding="utf-8",
            )

            # 1. Native 30-entry slot queue (9 pushes + 9 dequeues into slot 2 -> TEXTSHOW(-1) catches 99!).
            pushes = "\n".join(f"    SVAL(1, {1 if i < 8 else 99})\n    SAVETOQUEUE" for i in range(9))
            pops = "\n".join("    SDEQUEUE(2)" for _ in range(9))
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "EAstdlib.h"\n'
                "CONST_DATA EventScr EvQueue9[] = {\n"
                "    SVAL(0xD, 0)\n" + pushes + "\n" + pops + "\n"
                "    TEXTSTART\n    TEXTSHOW(-1)\n    TEXTEND\n    REMA\n    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            from scripts.localization.game_catalog.compiled_inputs import (
                CompiledInputError,
                validate_compiled_references,
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=4)

            # 2. Help-box API family (StartHelpBoxExt_Unk) qualifies Talk-font glyphs (fails if missing Talk glyph!).
            src.write_text(
                '#include "global.h"\n#include "helpbox.h"\n'
                "void ShowHb(void) { StartHelpBoxExt_Unk(0, 0, 1); }\n",
                encoding="ascii",
            )
            fixture = _write_minimal_fixture(
                work / "hb",
                en_texts=[("MSG_000", "[X]"), ("MSG_001", "Help[X]"), ("MSG_002", "Ok[X]")],
                ja_texts=["", "あ", "あ"],
            )
            metrics = _synthetic_font_metrics()
            # Keep 'あ' (U+3042) in system font, remove from ja talk font -> MUST FAIL!
            del metrics["localized"]["ja"]["talk"][0x3042]
            with self.assertRaisesRegex(GameCatalogError, r"U\+3042 is absent"):
                build_game_catalog(
                    english_texts_path=fixture["texts"],
                    english_definitions_path=fixture["defs"],
                    target_header_path=fixture["header"],
                    mapping_path=fixture["mapping"],
                    ja_indexed_path=fixture["ja_indexed"],
                    ja_raw_path=fixture["ja_raw"],
                    zh_indexed_path=fixture["zh_indexed"],
                    zh_raw_path=fixture["zh_raw"],
                    compile_context_path=ctx,
                    event_root_path=fixture["events"],
                    fixed_width_aliases_path=fixture["aliases"],
                    font_metrics=metrics,
                    enabled_locales=("ja",),
                )

            # 3. Direct StartCgText carries compiled viewport width (18 tiles = 144px rejects 150px line!).
            src.write_text(
                '#include "global.h"\n#include "cgtext.h"\n'
                "void ShowCg18(void) { StartCgText(0, 0, 18, 4, 1, 0, -1, 0); }\n",
                encoding="ascii",
            )
            # In synthetic font metrics every ASCII char is 6px: 25 chars = 150px (> 144px, <= 160px).
            fixture_cg = _write_minimal_fixture(
                work / "cg18",
                en_texts=[("MSG_000", "[X]"), ("MSG_001", "A" * 25 + "[X]"), ("MSG_002", "Ok[X]")],
            )
            metrics_cg = _synthetic_font_metrics()
            with self.assertRaisesRegex(GameCatalogError, "exceeding 144px"):
                admit_english_catalog(
                    english_texts_path=fixture_cg["texts"],
                    english_definitions_path=fixture_cg["defs"],
                    target_header_path=fixture_cg["header"],
                    compile_context_path=ctx,
                    event_root_path=fixture_cg["events"],
                    fixed_width_aliases_path=fixture_cg["aliases"],
                    font_metrics=metrics_cg,
                )

            # 4. Zero-valued ItemData.nameTextId == 0 with non-empty overwide name (> 56px) MUST FAIL!
            src.write_text(
                '#include "global.h"\n#include "bmitem.h"\n'
                "const struct ItemData gZeroItem[1] = {{ .nameTextId = 0, .number = 1 }};\n",
                encoding="ascii",
            )
            fixture_z = _write_minimal_fixture(
                work / "zero_name",
                en_texts=[("MSG_000", "A" * 12 + "[X]"), ("MSG_001", "Ok[X]")],
            )
            with self.assertRaisesRegex(GameCatalogError, "exceeds 56px"):
                admit_english_catalog(
                    english_texts_path=fixture_z["texts"],
                    english_definitions_path=fixture_z["defs"],
                    target_header_path=fixture_z["header"],
                    compile_context_path=ctx,
                    event_root_path=fixture_z["events"],
                    fixed_width_aliases_path=fixture_z["aliases"],
                    font_metrics=metrics_cg,
                )

    def test_pr531_round3_system_calls_help_fields_empty_zero_substitutions_helpbox_2nl_and_inventory(self):
        compiler = shutil.which("arm-none-eabi-gcc")
        if compiler is None:
            self.skipTest("arm-none-eabi-gcc is required for compiled renderer observations")
        from scripts.localization.game_catalog.compiled_inputs import (
            CALL_ARG_RENDERER_FAMILIES,
            DIRECT_MESSAGE_CALLS,
        )
        from scripts.fonttools.cjk.inventory import _runtime_catalog_usage

        # 0. Complete sibling-family invariant: every (func, arg_index) in DIRECT_MESSAGE_CALLS
        #    is explicitly classified in CALL_ARG_RENDERER_FAMILIES.
        expected_pairs = {
            (fn, idx) for fn, indices in DIRECT_MESSAGE_CALLS.items() for idx in indices
        }
        self.assertEqual(set(CALL_ARG_RENDERER_FAMILIES), expected_pairs)

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            src = work / "probe_r3.c"
            obj = work / "probe_r3.o"
            ctx = work / "ctx.json"
            ctx.write_text(
                json.dumps({
                    "schema_version": 1,
                    "kind": "fe8-selected-text-inputs",
                    "source_root": str(ROOT),
                    "linker": shutil.which("arm-none-eabi-ld") or "arm-none-eabi-ld",
                    "units": [{
                        "logical_source": "src/probe_r3.c",
                        "selected_source": str(src),
                        "compiler_input": str(src),
                        "object": str(obj),
                        "compiler_argv": [
                            compiler, "-std=gnu99", "-mcpu=arm7tdmi", "-mthumb",
                            "-mthumb-interwork", "-DMODERN=1", "-Iinclude", "-I.",
                            "-O0", "-g2", "-c", str(src), "-o", str(obj),
                        ],
                        "preprocessor_argv": [],
                    }],
                }),
                encoding="utf-8",
            )

            # 1. PutSioText preserves explicit System-font requirement even when StartTalkMsg
            #    also uses the same message ID (missing System glyph MUST fail!).
            src.write_text(
                '#include "global.h"\n#include "scene.h"\n#include "sio.h"\n'
                "void Both(void) { StartTalkMsg(0, 0, 1); PutSioText(1, 0); }\n",
                encoding="ascii",
            )
            fixture_sys = _write_minimal_fixture(
                work / "sys_talk",
                en_texts=[("MSG_000", "[X]"), ("MSG_001", "Dual[X]")],
                ja_texts=["", "あ"],
            )
            metrics_no_sys = _synthetic_font_metrics()
            del metrics_no_sys["localized"]["ja"]["system"][0x3042]
            with self.assertRaisesRegex(GameCatalogError, r"U\+3042 is absent"):
                build_game_catalog(
                    english_texts_path=fixture_sys["texts"],
                    english_definitions_path=fixture_sys["defs"],
                    target_header_path=fixture_sys["header"],
                    mapping_path=fixture_sys["mapping"],
                    ja_indexed_path=fixture_sys["ja_indexed"],
                    ja_raw_path=fixture_sys["ja_raw"],
                    zh_indexed_path=fixture_sys["zh_indexed"],
                    zh_raw_path=fixture_sys["zh_raw"],
                    compile_context_path=ctx,
                    event_root_path=fixture_sys["events"],
                    fixed_width_aliases_path=fixture_sys["aliases"],
                    font_metrics=metrics_no_sys,
                    enabled_locales=("ja",),
                )

            # 2. Retained MenuItemDef.helpMsgId & UnitListScreenField.helpTextId qualify as
            #    192px Talk help boxes with [NL]-only line breaks ([2NL] ignored!).
            src.write_text(
                '#include "global.h"\n#include "uimenu.h"\n#include "unitlistscreen.h"\n'
                "const struct MenuItemDef gMenuProbe[1] = {{ .nameMsgId = 1, .helpMsgId = 2 }};\n"
                "const struct UnitListScreenField gListProbe[1] = {{ .helpTextId = 3 }};\n",
                encoding="ascii",
            )
            # In synthetic font metrics (6px/ASCII): 20*6=120px + [2NL] + 20*6=120px = 240px > 192px!
            fixture_hb = _write_minimal_fixture(
                work / "hb_fields",
                en_texts=[
                    ("MSG_000", "[X]"),
                    ("MSG_001", "Menu[X]"),
                    ("MSG_002", "A" * 20 + "[2NL]" + "B" * 20 + "[X]"),
                    ("MSG_003", "Short[X]"),
                ],
                ja_texts=["", "あ", "あ", "あ"],
            )
            metrics_ok = _synthetic_font_metrics()
            with self.assertRaisesRegex(GameCatalogError, "unsupported in non-UTF-8 HelpBox|exceeding 192px"):
                admit_english_catalog(
                    english_texts_path=fixture_hb["texts"],
                    english_definitions_path=fixture_hb["defs"],
                    target_header_path=fixture_hb["header"],
                    compile_context_path=ctx,
                    event_root_path=fixture_hb["events"],
                    fixed_width_aliases_path=fixture_hb["aliases"],
                    font_metrics=metrics_ok,
                )

            # 3. Stock empty 0x0000 sentinel in ItemData.nameTextId (ITEM_NONE) is excluded cleanly
            #    from fixed-width label records, while ItemData.descTextId gets 192px Talk help-box limit.
            src.write_text(
                '#include "global.h"\n#include "bmitem.h"\n'
                "const struct ItemData gDescProbe[2] = {\n"
                "    { .nameTextId = 0, .number = 0 },\n"
                "    { .nameTextId = 1, .descTextId = 2, .number = 1 },\n"
                "};\n",
                encoding="ascii",
            )
            # 35 * 6px = 210px (> 192px help-box, <= 240px system) -> MUST FAIL for descTextId!
            fixture_desc = _write_minimal_fixture(
                work / "desc_192",
                en_texts=[
                    ("MSG_000", "[X]"),
                    ("MSG_001", "Sword[X]"),
                    ("MSG_002", "A" * 35 + "[X]"),
                ],
            )
            with self.assertRaisesRegex(GameCatalogError, "exceeding 192px"):
                admit_english_catalog(
                    english_texts_path=fixture_desc["texts"],
                    english_definitions_path=fixture_desc["defs"],
                    target_header_path=fixture_desc["header"],
                    compile_context_path=ctx,
                    event_root_path=fixture_desc["events"],
                    fixed_width_aliases_path=fixture_desc["aliases"],
                    font_metrics=metrics_ok,
                )
            # With a fitting description (<= 192px), ITEM_NONE nameTextId=0 empty sentinel MUST PASS!
            fixture_ok = _write_minimal_fixture(
                work / "item_none_ok",
                en_texts=[("MSG_000", "[X]"), ("MSG_001", "Sword[X]"), ("MSG_002", "Sharp[X]")],
            )
            ok_rep = admit_english_catalog(
                english_texts_path=fixture_ok["texts"],
                english_definitions_path=fixture_ok["defs"],
                target_header_path=fixture_ok["header"],
                compile_context_path=ctx,
                event_root_path=fixture_ok["events"],
                fixed_width_aliases_path=fixture_ok["aliases"],
                font_metrics=metrics_ok,
            )
            self.assertEqual(ok_rep["target_count"], 3)

            # 4. Substitution width ([Tact]/[Item]) + Talk [A] (+12px) catch overflow!
            src.write_text(
                '#include "global.h"\n#include "scene.h"\n'
                "void ShowTalk(void) { StartTalkMsg(0, 0, 1); }\n",
                encoding="ascii",
            )
            # 39 * 6px = 234px <= 240px alone, but + 12px for Talk [A] = 246px > 240px!
            fixture_a = _write_minimal_fixture(
                work / "talk_a_12px",
                en_texts=[("MSG_000", "[X]"), ("MSG_001", "A" * 39 + "[A][X]")],
            )
            with self.assertRaisesRegex(GameCatalogError, "exceeding 240px"):
                admit_english_catalog(
                    english_texts_path=fixture_a["texts"],
                    english_definitions_path=fixture_a["defs"],
                    target_header_path=fixture_a["header"],
                    compile_context_path=ctx,
                    event_root_path=fixture_a["events"],
                    fixed_width_aliases_path=fixture_a["aliases"],
                    font_metrics=metrics_ok,
                )
            # 34 * 6px = 204px + [Tact] (7 * 6px = 42px) = 246px > 240px!
            fixture_tact = _write_minimal_fixture(
                work / "talk_tact_sub",
                en_texts=[("MSG_000", "[X]"), ("MSG_001", "A" * 34 + "[Tact][X]")],
            )
            with self.assertRaisesRegex(GameCatalogError, "exceeding 240px"):
                admit_english_catalog(
                    english_texts_path=fixture_tact["texts"],
                    english_definitions_path=fixture_tact["defs"],
                    target_header_path=fixture_tact["header"],
                    compile_context_path=ctx,
                    event_root_path=fixture_tact["events"],
                    fixed_width_aliases_path=fixture_tact["aliases"],
                    font_metrics=metrics_ok,
                )

            # 5. CJK inventory threads compiled observations so replacement events contribute Talk glyphs.
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "EAstdlib.h"\n'
                "CONST_DATA EventScr EvTalkInv[] = {\n"
                "    TEXTSTART\n    TEXTSHOW(1)\n    TEXTEND\n    REMA\n    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            fixture_inv = _write_minimal_fixture(
                work / "cjk_inv",
                en_texts=[("MSG_000", "[X]"), ("MSG_001", "Event[X]")],
                ja_texts=["", "算"],
            )
            style_strings, _, _ = _runtime_catalog_usage(
                ROOT,
                "ja",
                compile_context_path=ctx,
                catalog_overrides={
                    "english_texts_path": fixture_inv["texts"],
                    "english_definitions_path": fixture_inv["defs"],
                    "target_header_path": fixture_inv["header"],
                    "mapping_path": fixture_inv["mapping"],
                    "ja_indexed_path": fixture_inv["ja_indexed"],
                    "ja_raw_path": fixture_inv["ja_raw"],
                    "zh_indexed_path": fixture_inv["zh_indexed"],
                    "zh_raw_path": fixture_inv["zh_raw"],
                    "authored_paths": {},
                },
            )
            self.assertTrue(any("算" in s for s in style_strings["talk"]))

    def test_pr531_round4_tact_capacity_spacing_helpbox_rows_ending_range_and_cg_setname(self):
        compiler = shutil.which("arm-none-eabi-gcc")
        if compiler is None:
            self.skipTest("arm-none-eabi-gcc is required for compiled renderer observations")
        from scripts.fonttools.cjk.inventory import _runtime_catalog_usage

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            src = work / "probe_r4.c"
            obj = work / "probe_r4.o"
            ctx = work / "ctx.json"
            ctx.write_text(
                json.dumps({
                    "schema_version": 1,
                    "kind": "fe8-selected-text-inputs",
                    "source_root": str(ROOT),
                    "linker": shutil.which("arm-none-eabi-ld") or "arm-none-eabi-ld",
                    "units": [{
                        "logical_source": "src/probe_r4.c",
                        "selected_source": str(src),
                        "compiler_input": str(src),
                        "object": str(obj),
                        "compiler_argv": [
                            compiler, "-std=gnu99", "-mcpu=arm7tdmi", "-mthumb",
                            "-mthumb-interwork", "-DMODERN=1", "-Iinclude", "-I.",
                            "-O0", "-g2", "-c", str(src), "-o", str(obj),
                        ],
                        "preprocessor_argv": [],
                    }],
                }),
                encoding="utf-8",
            )
            metrics_ok = _synthetic_font_metrics()

            # 1. [Tact] uses native 10-byte capacity (32*6=192px + 10*6=60px = 252px > 240px!).
            src.write_text(
                '#include "global.h"\n#include "scene.h"\n'
                "void ShowTalk(void) { StartTalkMsg(0, 0, 1); }\n",
                encoding="ascii",
            )
            fixture_tact10 = _write_minimal_fixture(
                work / "tact10",
                en_texts=[("MSG_000", "[X]"), ("MSG_001", "A" * 32 + "[Tact][X]")],
            )
            with self.assertRaisesRegex(GameCatalogError, "exceeding 240px"):
                admit_english_catalog(
                    english_texts_path=fixture_tact10["texts"],
                    english_definitions_path=fixture_tact10["defs"],
                    target_header_path=fixture_tact10["header"],
                    compile_context_path=ctx,
                    event_root_path=fixture_tact10["events"],
                    fixed_width_aliases_path=fixture_tact10["aliases"],
                    font_metrics=metrics_ok,
                )

            # 2. Implicit spacing (\u3000 = 16px) in [Item] replacement name counts toward bound!
            from scripts.localization.game_locales.width_contract import (
                WidthMetrics,
                compute_substitution_bounds,
            )
            wm_ja = WidthMetrics(
                locale="ja",
                style="talk",
                ascii_widths={ord("A"): 6},
                cjk_widths={},
            )
            sub_bounds = compute_substitution_bounds(
                ROOT,
                metrics=wm_ja,
                target_payloads=(b"\x00", "\u3000A".encode("utf-8") + b"\x00"),
                item_name_ids=(1,),
            )
            self.assertEqual(sub_bounds.item_px, 22)

            # 3. Help-box enforces 3-row capacity (and 1-row weapon desc capacity)!
            src.write_text(
                '#include "global.h"\n#include "helpbox.h"\n#include "bmitem.h"\n'
                "void ShowHb(void) { StartHelpBox(0, 0, 1); }\n"
                "const struct ItemData gWeapon[1] = {{ .nameTextId = 2, .descTextId = 3, .attributes = IA_WEAPON, .number = 1 }};\n",
                encoding="ascii",
            )
            # 60 * 10px = 600px wraps to 4 lines in 192px -> exceeds 3-row HelpBoxIntroDrawTexts capacity!
            fixture_rows = _write_minimal_fixture(
                work / "hb_rows",
                en_texts=[
                    ("MSG_000", "[X]"),
                    ("MSG_001", "Line1[NL]Line2[NL]Line3[NL]Line4[X]"),
                    ("MSG_002", "Blade[X]"),
                    ("MSG_003", "Sharp[X]"),
                ],
                ja_texts=["", "あ" * 60, "あ", "あ"],
            )
            with self.assertRaisesRegex(GameCatalogError, "exceeding 3-row capacity"):
                admit_english_catalog(
                    english_texts_path=fixture_rows["texts"],
                    english_definitions_path=fixture_rows["defs"],
                    target_header_path=fixture_rows["header"],
                    compile_context_path=ctx,
                    event_root_path=fixture_rows["events"],
                    fixed_width_aliases_path=fixture_rows["aliases"],
                    font_metrics=metrics_ok,
                )
            # Weapon item desc with 2 lines exceeds 1-row weapon helpbox capacity!
            fixture_wrows = _write_minimal_fixture(
                work / "weapon_rows",
                en_texts=[
                    ("MSG_000", "[X]"),
                    ("MSG_001", "Ok[X]"),
                    ("MSG_002", "Blade[X]"),
                    ("MSG_003", "Row1[NL]Row2[X]"),
                ],
            )
            with self.assertRaisesRegex(GameCatalogError, "exceeding 1-row capacity"):
                admit_english_catalog(
                    english_texts_path=fixture_wrows["texts"],
                    english_definitions_path=fixture_wrows["defs"],
                    target_header_path=fixture_wrows["header"],
                    compile_context_path=ctx,
                    event_root_path=fixture_wrows["events"],
                    fixed_width_aliases_path=fixture_wrows["aliases"],
                    font_metrics=metrics_ok,
                )

            # 4. Non-stock catalog does NOT inherit vanilla 0x07D6..0x0838 ending range!
            registry = load_width_registry(REGISTRY_PATH)
            custom_assigns, _ = classify_targets(
                ROOT,
                target_count=0x0800,
                registry=registry,
                compiled_models={},
                compiled_direct_system={},
                compiled_direct_talk={},
                compiled_direct_box={},
                compiled_direct_helpbox={},
                compiled_direct_cg={},
                compiled_direct_subtitle={},
                compiled_ending_targets=frozenset(),
                fixed_label_ids=frozenset(),
                description_target_ids=frozenset(),
            )
            self.assertNotIn("ending_layout", {r.context for r in custom_assigns[0x07D6]})

            # 5. CG [SetName]...[NL] prefix is validated with System font and propagated to System inventory!
            src.write_text(
                '#include "global.h"\n#include "cgtext.h"\n'
                "void ShowCgName(void) { StartCgText(0, 0, 20, 4, 1, 0, -1, 0); }\n",
                encoding="ascii",
            )
            fixture_cgname = _write_minimal_fixture(
                work / "cg_setname",
                en_texts=[("MSG_000", "[X]"), ("MSG_001", "CgBody[X]")],
                ja_texts=["", "[CTRL:0080][CTRL:0023]算[CTRL:0001]あ"],
            )
            # Keep 算 (U+7B97) in Talk font, omit from System font -> MUST FAIL on CG name box!
            metrics_cg_sys = _synthetic_font_metrics()
            metrics_cg_sys["localized"]["ja"]["talk"][0x7B97] = 10
            metrics_cg_sys["localized"]["ja"]["system"].pop(0x7B97, None)
            with self.assertRaisesRegex(GameCatalogError, r"U\+7B97 is absent"):
                build_game_catalog(
                    english_texts_path=fixture_cgname["texts"],
                    english_definitions_path=fixture_cgname["defs"],
                    target_header_path=fixture_cgname["header"],
                    mapping_path=fixture_cgname["mapping"],
                    ja_indexed_path=fixture_cgname["ja_indexed"],
                    ja_raw_path=fixture_cgname["ja_raw"],
                    zh_indexed_path=fixture_cgname["zh_indexed"],
                    zh_raw_path=fixture_cgname["zh_raw"],
                    compile_context_path=ctx,
                    event_root_path=fixture_cgname["events"],
                    fixed_width_aliases_path=fixture_cgname["aliases"],
                    font_metrics=metrics_cg_sys,
                    enabled_locales=("ja",),
                )
            # Inventory also propagates CG [SetName] prefix glyph into System style!
            style_strings, _, _ = _runtime_catalog_usage(
                ROOT,
                "ja",
                compile_context_path=ctx,
                catalog_overrides={
                    "english_texts_path": fixture_cgname["texts"],
                    "english_definitions_path": fixture_cgname["defs"],
                    "target_header_path": fixture_cgname["header"],
                    "mapping_path": fixture_cgname["mapping"],
                    "ja_indexed_path": fixture_cgname["ja_indexed"],
                    "ja_raw_path": fixture_cgname["ja_raw"],
                    "zh_indexed_path": fixture_cgname["zh_indexed"],
                    "zh_raw_path": fixture_cgname["zh_raw"],
                    "authored_paths": {},
                },
            )
            self.assertTrue(any("算" in s for s in style_strings["system"]))

            # 6. Round-5 edge cases:
            # 6a. Leading blank lines ([NL][NL][NL]A[X]) advance physical row past 3-row capacity!
            from scripts.localization.game_locales.width_contract import (
                WidthMetrics,
                _split_cg_name_prefix,
                validate_payload_width,
            )

            metrics_r5 = _synthetic_font_metrics(ascii_system={ord("W"): 8})
            with self.assertRaisesRegex(TextWidthContractError, r"rendered row 4, exceeding 3-row"):
                validate_payload_width(
                    b"\x01\x01\x01A\x00",
                    metrics=WidthMetrics(
                        locale="en",
                        style="talk",
                        ascii_widths=metrics_r5["ascii"]["talk"],
                        cjk_widths={},
                    ),
                    renderer=TextRenderer.TEXT,
                    max_pixels=192,
                    max_lines=3,
                    source_name="blank-row-overflow",
                )
            # 6b. StartHelpBoxTextInit(0xFFFE, msg) (HB_EXTINFO_SAVEINFO) caps to 2 rows!
            src.write_text(
                '#include "global.h"\n#include "helpbox.h"\n'
                "void ShowSaveHelp(void) { StartHelpBoxTextInit(0xFFFE, 1); }\n",
                encoding="ascii",
            )
            fixture_save_hb = _write_minimal_fixture(
                work / "save_helpbox_2rows",
                en_texts=[("MSG_000", "[X]"), ("MSG_001", "L1[NL]L2[NL]L3[X]")],
            )
            with self.assertRaisesRegex(GameCatalogError, r"exceeding 2-row capacity"):
                build_game_catalog(
                    english_texts_path=fixture_save_hb["texts"],
                    english_definitions_path=fixture_save_hb["defs"],
                    target_header_path=fixture_save_hb["header"],
                    mapping_path=fixture_save_hb["mapping"],
                    ja_indexed_path=fixture_save_hb["ja_indexed"],
                    ja_raw_path=fixture_save_hb["ja_raw"],
                    zh_indexed_path=fixture_save_hb["zh_indexed"],
                    zh_raw_path=fixture_save_hb["zh_raw"],
                    compile_context_path=ctx,
                    event_root_path=fixture_save_hb["events"],
                    fixed_width_aliases_path=fixture_save_hb["aliases"],
                    font_metrics=metrics_r5,
                    enabled_locales=("ja",),
                )
            # 6c. CG [SetName] box enforces 48px cap (CgText_DrawNameBox GetStringTextCenteredPos(48)).
            src.write_text(
                '#include "global.h"\n#include "cgtext.h"\n'
                "void ShowCgName(void) { StartCgText(0, 0, 20, 4, 1, 0, -1, 0); }\n",
                encoding="ascii",
            )
            fixture_cg_48 = _write_minimal_fixture(
                work / "cg_name_48px",
                en_texts=[("MSG_000", "[X]"), ("MSG_001", "CgBody[X]")],
                ja_texts=["", "[CTRL:0080][CTRL:0023]WWWWWWW[CTRL:0001]あ"],
            )
            # 'W' is 8px in synthetic metrics -> 7 * 8 = 56px > 48px (previously passed 64px!).
            with self.assertRaisesRegex(GameCatalogError, r"exceeding 48px"):
                build_game_catalog(
                    english_texts_path=fixture_cg_48["texts"],
                    english_definitions_path=fixture_cg_48["defs"],
                    target_header_path=fixture_cg_48["header"],
                    mapping_path=fixture_cg_48["mapping"],
                    ja_indexed_path=fixture_cg_48["ja_indexed"],
                    ja_raw_path=fixture_cg_48["ja_raw"],
                    zh_indexed_path=fixture_cg_48["zh_indexed"],
                    zh_raw_path=fixture_cg_48["zh_raw"],
                    compile_context_path=ctx,
                    event_root_path=fixture_cg_48["events"],
                    fixed_width_aliases_path=fixture_cg_48["aliases"],
                    font_metrics=metrics_r5,
                    enabled_locales=("ja",),
                )
            # 6d. Unterminated [SetName] without [NL] is rejected as corrupt input.
            fixture_cg_unterm = _write_minimal_fixture(
                work / "cg_name_unterminated",
                en_texts=[("MSG_000", "[X]"), ("MSG_001", "CgBody[X]")],
                ja_texts=["", "[CTRL:0080][CTRL:0023]あああ"],
            )
            with self.assertRaisesRegex(GameCatalogError, r"unterminated \[SetName\]"):
                build_game_catalog(
                    english_texts_path=fixture_cg_unterm["texts"],
                    english_definitions_path=fixture_cg_unterm["defs"],
                    target_header_path=fixture_cg_unterm["header"],
                    mapping_path=fixture_cg_unterm["mapping"],
                    ja_indexed_path=fixture_cg_unterm["ja_indexed"],
                    ja_raw_path=fixture_cg_unterm["ja_raw"],
                    zh_indexed_path=fixture_cg_unterm["zh_indexed"],
                    zh_raw_path=fixture_cg_unterm["zh_raw"],
                    compile_context_path=ctx,
                    event_root_path=fixture_cg_unterm["events"],
                    fixed_width_aliases_path=fixture_cg_unterm["aliases"],
                    font_metrics=metrics_r5,
                    enabled_locales=("ja",),
                )
            # 6e. _split_cg_name_prefix rejects unsupported controls inside [SetName] (0x04 / 0x10 / ToggleRed)
            #     and rejects prefixes exceeding CG_TEXT_NAME_BUFFER_CAPACITY - 1 (255 bytes), while accepting
            #     plain names and [Tact] on tokenized boundaries (4913414943 / 4913415020).
            name_part, _, body_part = _split_cg_name_prefix(b"\x80\x23LyonA\x01B\x00", native_english=True)
            self.assertEqual(name_part, b"LyonA\x00")
            self.assertEqual(body_part, b"B\x00")
            with self.assertRaisesRegex(TextWidthContractError, r"unsupported control token inside \[SetName\]"):
                _split_cg_name_prefix(b"\x80\x23A\x04B\x01C\x00", native_english=True)
            with self.assertRaisesRegex(TextWidthContractError, r"unsupported control token inside \[SetName\]"):
                _split_cg_name_prefix(b"\x80\x23A\x10\x01\x02\x01B\x00", native_english=True)
            with self.assertRaisesRegex(TextWidthContractError, r"exceeds 255-byte CG name buffer capacity"):
                _split_cg_name_prefix(b"\x80\x23" + b"A" * 256 + b"\x01B\x00", native_english=True)

            # 6f. Unified TextUtf8_Next-backed CgText_CopyName handles odd-length names, 3-byte extended
            #     controls (0x80 0x00..0x03 arg), zero operands, and unterminated inputs in BOTH
            #     non-UTF-8 MODERN and FE8_TEXT_UTF8_ENABLED builds (PR #531 4912435610/4913161763/4913161919).
            import shutil as _shutil
            import subprocess as _subprocess

            host_cc = _shutil.which("cc") or _shutil.which("gcc")
            if host_cc is not None:
                drv = work / "cgtext_copyname_driver.c"
                cg_src = (ROOT / "src/cgtext.c").read_text(encoding="utf-8")
                m_start = cg_src.index("#if defined(FE8_TEXT_UTF8_ENABLED) || defined(MODERN)")
                m_end = cg_src.index("// clang-format off", m_start)
                copy_block = cg_src[m_start:m_end]
                drv.write_text(
                    '#include <stdio.h>\n#include <string.h>\n#include <stdint.h>\n'
                    '#include "global.h"\n#include "scene.h"\n#include "localized_game_text.h"\n#include "text_utf8.h"\n'
                    + copy_block
                    + "\nint main(void) {\n"
                    "  char buf[64];\n"
                    '  const char *s1 = "LyonA\\x01" "A";\n'
                    "  if (!CgText_TestCopyName(buf, sizeof(buf), &s1)) return 1;\n"
                    '  if (strcmp(buf, "LyonA") != 0 || strcmp(s1, "A") != 0) return 2;\n'
                    '  const char *s2 = "A\\x80\\x01\\x01" "B\\x01" "C";\n'
                    "  if (!CgText_TestCopyName(buf, sizeof(buf), &s2)) return 3;\n"
                    '  if (memcmp(buf, "A\\x80\\x01\\x01" "B\\0", 6) != 0 || strcmp(s2, "C") != 0) return 4;\n'
                    '  const char *s3 = "A\\x80\\x00\\x01" "B\\x01" "D";\n'
                    "  if (!CgText_TestCopyName(buf, sizeof(buf), &s3)) return 5;\n"
                    '  if (memcmp(buf, "A\\x80\\x00\\x01" "B\\0", 6) != 0 || strcmp(s3, "D") != 0) return 6;\n'
                    '  const char *s4 = "NoNewline";\n'
                    "  if (CgText_TestCopyName(buf, sizeof(buf), &s4)) return 7;\n"
                    '  if (strcmp(buf, LOCALIZED_GAME_TEXT_MARKER_CORRUPT) != 0) return 8;\n'
                    "  return 0;\n"
                    "}\n",
                    encoding="ascii",
                )
                for mode_name, extra_defs in (
                    ("modern_en", ["-DMODERN=1", "-DFE8_EXPANSION_ENABLED_LOCALE_MASK=0x01u"]),
                    ("modern_utf8", ["-DMODERN=1", "-DFE8_EXPANSION_ENABLED_LOCALE_MASK=0x07u"]),
                ):
                    drv_bin = work / f"cgtext_copyname_{mode_name}"
                    _subprocess.run(
                        [
                            host_cc, "-std=gnu11", "-Wall", "-Werror", "-I", str(ROOT / "include"),
                            *extra_defs, "-DFE8_TEXT_CONSUMER_HOST_TEST=1",
                            str(drv), str(ROOT / "src/text_utf8.c"), "-o", str(drv_bin),
                        ],
                        check=True,
                    )
                    _subprocess.run([str(drv_bin)], check=True)

            # 6g. Unqualified Talk userString substitution (0x80 0x06) fails closed (4913161849).
            with self.assertRaisesRegex(TextWidthContractError, r"userString.*0x80 0x06"):
                validate_payload_width(
                    b"Hi\x80\x06\x00",
                    metrics=WidthMetrics(
                        locale="en",
                        style="talk",
                        ascii_widths=metrics_r5["ascii"]["talk"],
                        cjk_widths={},
                    ),
                    renderer=TextRenderer.TALK,
                    max_pixels=192,
                    source_name="unqualified-userstring",
                )

    def test_pr531_round9_ia_lock3_fixed_controls_eu_non_ascii_talk_facemove_and_tact_coverage(self):
        from scripts.localization.game_catalog.compiled_inputs import (
            _helpbox_rows_for_item_attributes,
        )
        from scripts.localization.game_locales.fixed_width_labels import (
            FixedWidthLabelError,
            build_fixed_width_label_metrics,
        )
        from scripts.localization.game_locales.width_contract import (
            _scalar_width,
            compute_substitution_bounds,
            validate_payload_width,
        )

        # 1. IA_LOCK_3 is 0x0400 (1 << 10, monster weapon -> 3 rows); 0x4000 is IA_NEGATE_FLYING
        #    so weapon | 0x4000 still leaves only 1 description row!
        self.assertEqual(_helpbox_rows_for_item_attributes(0x0001 | 0x0400), 3)
        self.assertEqual(_helpbox_rows_for_item_attributes(0x0001 | 0x4000), 1)
        self.assertEqual(_helpbox_rows_for_item_attributes(0x0004), 2)

        # 2. Fixed English names reject unsupported control opcodes such as [....] (0x04)
        #    and interior 0x1F, while accepting a single trailing 0x1F stripped by SetMsgTerminator.
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            aliases = work / "aliases.json"
            aliases.write_text(
                json.dumps({
                    "kind": "fe8u-fixed-width-display-aliases",
                    "schema_version": 1,
                    "policy": {
                        "aliases_are_surface_specific": True,
                        "canonical_catalog_payloads_unchanged": True,
                        "every_canonical_overflow_requires_alias": True,
                        "non_overflow_aliases_forbidden": True,
                    },
                    "aliases": {
                        "ja": {"character_name_40": {}, "class_name_64": {}, "item_name_56": {}},
                        "zh-Hans": {"character_name_40": {}, "class_name_64": {}, "item_name_56": {}},
                    },
                }),
                encoding="ascii",
            )
            with self.assertRaisesRegex(FixedWidthLabelError, "control opcode 0x04"):
                build_fixed_width_label_metrics(
                    ROOT,
                    localized_payloads={"en": {1: b"A\x04B\x00"}},
                    aliases_path=aliases,
                    fallback_payloads={1: b"A\x04B\x00"},
                    compiled_surface_targets={
                        "character_name_40": frozenset((1,)),
                        "class_name_64": frozenset(),
                        "item_name_56": frozenset(),
                    },
                )
            with self.assertRaisesRegex(FixedWidthLabelError, "control opcode 0x1F"):
                build_fixed_width_label_metrics(
                    ROOT,
                    localized_payloads={"en": {1: b"A\x1fB\x00"}},
                    aliases_path=aliases,
                    fallback_payloads={1: b"A\x1fB\x00"},
                    compiled_surface_targets={
                        "character_name_40": frozenset((1,)),
                        "class_name_64": frozenset(),
                        "item_name_56": frozenset(),
                    },
                )
            build_fixed_width_label_metrics(
                ROOT,
                localized_payloads={"en": {1: b"AB\x1f\x00"}},
                aliases_path=aliases,
                fallback_payloads={1: b"AB\x1f\x00"},
                compiled_surface_targets={
                    "character_name_40": frozenset((1,)),
                    "class_name_64": frozenset(),
                    "item_name_56": frozenset(),
                },
            )

        # 3. Non-English locales must NOT resolve scalar > 0x7F via ascii_widths (e.g. 0xE9).
        ascii_with_e9 = {c: 6 for c in range(0x20, 0x7F)}
        ascii_with_e9[0xE9] = 6
        fr_missing_e9 = WidthMetrics(locale="fr", style="talk", ascii_widths=ascii_with_e9, cjk_widths={})
        with self.assertRaisesRegex(TextWidthContractError, r"U\+00E9.*absent"):
            _scalar_width(0xE9, fr_missing_e9)
        fr_with_e9 = WidthMetrics(locale="fr", style="talk", ascii_widths=ascii_with_e9, cjk_widths={0xE9: 9})
        self.assertEqual(_scalar_width(0xE9, fr_with_e9), 9)
        en_with_e9 = WidthMetrics(locale="en", style="talk", ascii_widths=ascii_with_e9, cjk_widths={})
        self.assertEqual(_scalar_width(0xE9, en_with_e9), 6)

        # 4. Talk face-move controls (0x80 0x0A..0x11) change active speaker / bubble boundary!
        #    Two 150px runs (25 * 6px) separated by [MoveRight] (0x80 0x0E) fit 192px individually!
        talk_metrics = WidthMetrics(locale="en", style="talk", ascii_widths=ascii_with_e9, cjk_widths={})
        validate_payload_width(
            b"\x08" + b"A" * 25 + b"\x80\x0e" + b"B" * 25 + b"\x00",
            metrics=talk_metrics,
            renderer=TextRenderer.TALK,
            max_pixels=192,
            source_name="talk-facemove-transition",
        )

        # 5. Permitted [Tact] scalars stay independent of font coverage: missing 'W' fails in EN and JA!
        ascii_no_W = {c: 6 for c in range(0x20, 0x7F) if c != ord("W")}
        en_no_W = WidthMetrics(locale="en", style="talk", ascii_widths=ascii_no_W, cjk_widths={})
        en_bounds = compute_substitution_bounds(ROOT, metrics=en_no_W)
        with self.assertRaisesRegex(TextWidthContractError, r"\[Tact\].*U\+0057"):
            validate_payload_width(
                b"\x80\x20\x00",
                metrics=en_no_W,
                renderer=TextRenderer.TALK,
                max_pixels=240,
                source_name="tact-missing-W-en",
                substitution_bounds=en_bounds,
            )
        ja_grid_widths = {s: 10 for s in range(0x3041, 0x30FF)}
        ja_no_W = WidthMetrics(locale="ja", style="talk", ascii_widths=ascii_no_W, cjk_widths=ja_grid_widths)
        ja_bounds = compute_substitution_bounds(ROOT, metrics=ja_no_W)
        with self.assertRaisesRegex(TextWidthContractError, r"\[Tact\].*U\+0057"):
            validate_payload_width(
                b"\x80\x20\x00",
                metrics=ja_no_W,
                renderer=TextRenderer.TALK,
                max_pixels=240,
                source_name="tact-missing-W-ja",
                substitution_bounds=ja_bounds,
            )

        # 6. _collect_renderer_observations tracks UnitListScreenField.labelString,
        #    mutable <global>:: table writes (preserving static isolation), and casts/base_casts!
        from scripts.localization.game_catalog.compiled_inputs import (
            extract_renderer_observations,
        )
        obs_synth = [
            {
                "selected_source": "src/a.c",
                "integer_arrays": {"gTalkIds": [1], "gCastIds": [257]},
                "global_integer_arrays": {"gTalkIds": [1], "gCastIds": [257]},
                "local_integer_arrays": {"<global>::gTalkIds": [2]},
                "retained_fields": [
                    {"struct": "UnitListScreenField", "field": "labelString", "value": 1},
                ],
                "direct_calls": [],
                "array_call_refs": [
                    {"caller": "F", "function": "StartTalkMsg", "arg_index": 2, "symbol": "gTalkIds", "local_key": None, "is_shop": False, "offset_delta": 0},
                    {"caller": "G", "function": "StartTalkMsg", "arg_index": 2, "symbol": "gCastIds", "local_key": None, "is_shop": False, "offset_delta": 0, "base_casts": [[8, False]]},
                ],
                "shop_calls": [],
                "subtitle_help_targets": [],
                "event_messages": [],
                "event_slot_c_targets": [],
            }
        ]
        robs = extract_renderer_observations(obs_synth, target_count=5)
        self.assertIn(1, robs["direct_system"])
        self.assertIn(1, robs["direct_talk"])
        self.assertIn(2, robs["direct_talk"])  # from <global>::gTalkIds write!
        # (u8)257 == 1 also resolved through base_casts!
        self.assertTrue(any("src/a.c" in r for r in robs["direct_talk"][1]))

    def test_pr531_round11_strict_native_glyphs_utf8_english_schema_zero_union_and_helpbox_controls(self):
        """PR #531 Round-11: strict native glyphs, UTF-8 shared EN [TAB], schema ID-0 + compiled union, and non-UTF-8 helpbox controls."""
        from types import SimpleNamespace
        from scripts.localization.game_locales.width_contract import (
            TextRenderer,
            WidthMetrics,
            _scalar_width,
            load_width_registry,
            validate_payload_width,
        )

        # 1. Require exact native glyph entry for English (no silent fallback from 0xE9->'e' or 0x7F->'-').
        ascii_only = {c: 6 for c in range(0x20, 0x7F)}  # excludes 0x7F and 0xE9!
        en_strict = WidthMetrics(
            locale="en", style="talk", ascii_widths=ascii_only, cjk_widths={}, native_english=True
        )
        with self.assertRaisesRegex(TextWidthContractError, r"U\+00E9.*absent"):
            _scalar_width(0xE9, en_strict)
        with self.assertRaisesRegex(TextWidthContractError, r"U\+007F.*absent"):
            _scalar_width(0x7F, en_strict)

        # 2. Shared UTF-8 English bundle decodes [TAB] (U+3000 = E3 80 80) as UTF-8, NOT 80 80 control!
        registry = load_width_registry(ROOT / "texts/locales/mapping/text_width_contexts.json")
        utf8_tab_payload = "A\u3000B\x00".encode("utf-8")
        _, report_utf8 = apply_width_contract(
            repo_root=ROOT,
            locale="en",
            target_payloads=(b"\x00", utf8_tab_payload),
            registry=registry,
            compiled_models={},
            compiled_direct_system={1: ("test",)},
            compiled_direct_talk={},
            compiled_direct_box={},
            compiled_direct_helpbox={},
            compiled_direct_cg={},
            compiled_direct_cg_widths={},
            compiled_direct_subtitle={},
            compiled_ending_targets=(),
            compiled_helpbox_max_lines={},
            fixed_label_ids=(),
            description_target_ids=(),
            character_name_targets=(),
            item_name_targets=(),
            rewrite=False,
            native_english=False,
        )
        self.assertGreaterEqual(report_utf8["max_line_width"], 16)

        # 3 & 4. SchemaInputs retains name_text_id == 0 AND unions with compiled_surface_targets!
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            aliases = tdir / "aliases.json"
            aliases.write_text(
                json.dumps({
                    "schema_version": 1,
                    "kind": "fe8u-fixed-width-display-aliases",
                    "policy": {
                        "aliases_are_surface_specific": True,
                        "canonical_catalog_payloads_unchanged": True,
                        "every_canonical_overflow_requires_alias": True,
                        "non_overflow_aliases_forbidden": True,
                    },
                    "aliases": {
                        "ja": {"character_name_40": {}, "class_name_64": {}, "item_name_56": {}},
                        "zh-Hans": {"character_name_40": {}, "class_name_64": {}, "item_name_56": {}},
                    },
                }),
                encoding="utf-8",
            )
            fake_src = tdir / "fake_items.json"
            fake_src.write_text("[]", encoding="utf-8")

            class _FakeSchema:
                def __init__(self, recs):
                    self._recs = recs
                def load_records(self, _path):
                    return self._recs

            class _FakeInputs:
                def __init__(self, mapping):
                    self.sources = mapping
                def resolve(self, table):
                    return self.sources[table]
                def source(self, _schema):
                    return str(fake_src)

            # 3a. Nonempty overwide payload at item name_text_id == 0 must fail 56px limit!
            zero_item_inputs = _FakeInputs({
                "items": _FakeSchema([SimpleNamespace(name_text_id=0, name_text_loc=None)]),
            })
            with self.assertRaisesRegex(FixedWidthLabelError, r"0x0000.*exceeds 56px"):
                build_fixed_width_label_metrics(
                    ROOT,
                    localized_payloads={"en": {0: b"WWWWWWWWWWWW\x00"}},
                    aliases_path=aliases,
                    fallback_payloads={0: b"WWWWWWWWWWWW\x00"},
                    schema_inputs=zero_item_inputs,
                    compiled_surface_targets={
                        "character_name_40": frozenset(),
                        "class_name_64": frozenset(),
                        "item_name_56": frozenset(),
                    },
                    native_english=True,
                )

            # 3b. Compiler-observed target ID 2 is preserved (unioned) alongside schema target ID 1!
            union_char_inputs = _FakeInputs({
                "characters": _FakeSchema([SimpleNamespace(name_text_id=1, name_text_loc=None)]),
            })
            with self.assertRaisesRegex(FixedWidthLabelError, r"0x0002.*exceeds 40px"):
                build_fixed_width_label_metrics(
                    ROOT,
                    localized_payloads={"en": {1: b"Ada\x00", 2: b"WWWWWWWWWW\x00"}},
                    aliases_path=aliases,
                    fallback_payloads={1: b"Ada\x00", 2: b"WWWWWWWWWW\x00"},
                    schema_inputs=union_char_inputs,
                    compiled_surface_targets={
                        "character_name_40": frozenset((2,)),
                        "class_name_64": frozenset(),
                        "item_name_56": frozenset(),
                    },
                    native_english=True,
                )

        # 5. Non-UTF-8 HelpBox rejects unsupported controls ([2NL] 0x02, [A] 0x03, 0x80 0x01)
        #    at the complete raw byte stream level, while accepting [NL] (0x01), [....] (0x04), and [.] (0x1F).
        ascii_hb = dict(ascii_only)
        ascii_hb[0x1F] = 0
        en_hb = WidthMetrics(
            locale="en", style="talk", ascii_widths=ascii_hb, cjk_widths={}, native_english=True
        )
        for bad_ctrl in (b"AB\x02C\x00", b"A" * 32 + b"\x03\x00", b"B" * 32 + b"\x04\x00", b"\x80\x01\x05\x00"):
            with self.assertRaisesRegex(TextWidthContractError, "unsupported in non-UTF-8 HelpBox"):
                validate_payload_width(
                    bad_ctrl,
                    metrics=en_hb,
                    max_pixels=192,
                    source_name="hb-bad-ctrl",
                    renderer=TextRenderer.HELPBOX,
                )
        validate_payload_width(
            b"A" * 32 + b"\x1f\x01" + b"B" * 32 + b"\x00",
            metrics=en_hb,
            max_pixels=192,
            source_name="hb-good-ctrl",
            renderer=TextRenderer.HELPBOX,
        )

    def test_pr531_round12_all_eight_findings(self):
        """PR #531 Round-12: native TEXT control advance, ending title/body limits, single-line no-wrap, subtitle table, cross-unit SlotC, no stock desc fallback, and inventory CLI threading."""
        from scripts.localization.game_catalog.build import _resolve_description_target_ids
        from scripts.localization.game_catalog.compiled_inputs import (
            _parse_tree_original,
            extract_renderer_observations,
        )
        from scripts.localization.game_locales.width_contract import (
            TextRenderer,
            WidthMetrics,
            compute_substitution_bounds,
            load_width_registry,
            validate_payload_width,
        )
        from scripts.fonttools.cjk.cli import build_parser, _inventory_selected_kwargs

        ascii_6 = {c: 6 for c in range(0x20, 0x7F)}
        ascii_6[0x1F] = 0
        en_sys = WidthMetrics(
            locale="en", style="system", ascii_widths=ascii_6, cjk_widths={}, native_english=True
        )
        # 1. Native TextRenderer.TEXT counts unhandled [A] (0x03) AND [....] (0x04) as fallback '?' (6px):
        #    40*6=240 + 6 = 246 > 240! And unexpanded [Tact] (0x80 0x20) draws '?' + ' ' (6+6=12px),
        #    NOT a 10-char name, so 38*6=228 + 12 = 240px fits!
        for bad_byte in (b"\x03", b"\x04"):
            with self.assertRaisesRegex(TextWidthContractError, "exceeding 240px"):
                validate_payload_width(
                    b"A" * 40 + bad_byte + b"\x00",
                    metrics=en_sys,
                    max_pixels=240,
                    source_name="native-text-ctrl",
                    renderer=TextRenderer.TEXT,
                )
        tact_bounds = compute_substitution_bounds(ROOT, metrics=en_sys)
        validate_payload_width(
            b"A" * 38 + b"\x80\x20\x00",
            metrics=en_sys,
            max_pixels=240,
            source_name="native-text-raw-tact",
            renderer=TextRenderer.TEXT,
            substitution_bounds=tact_bounds,
        )
        # Supported helpbox substitution `Hi [Tact]` is allowed and bounded by replacement width!
        en_hb_tact = WidthMetrics(
            locale="en", style="talk", ascii_widths=ascii_6, cjk_widths={}, native_english=True
        )
        hb_bounds = compute_substitution_bounds(ROOT, metrics=en_hb_tact)
        validate_payload_width(
            b"Hi \x80\x20\x00",
            metrics=en_hb_tact,
            max_pixels=192,
            source_name="native-hb-tact-ok",
            renderer=TextRenderer.HELPBOX,
            substitution_bounds=hb_bounds,
        )

        # 2. Ending title (120px x 2 rows) and body (208px x 5 rows) enforced for selected locales!
        registry = load_width_registry(ROOT / "texts/locales/mapping/text_width_contexts.json")
        synth_metrics = _synthetic_font_metrics()
        with self.assertRaisesRegex(TextWidthContractError, "exceeding 120px"):
            apply_width_contract(
                repo_root=ROOT,
                locale="en",
                target_payloads=(b"\x00", b"A" * 21 + b"\x00"),  # 21 * 6 = 126px > 120px
                registry=registry,
                compiled_models={},
                compiled_direct_system={},
                compiled_direct_talk={},
                compiled_direct_box={},
                compiled_direct_helpbox={},
                compiled_direct_cg={},
                compiled_direct_cg_widths={},
                compiled_direct_subtitle={},
                compiled_ending_targets=(1,),
                compiled_ending_title_targets=(1,),
                compiled_ending_body_targets=(),
                compiled_helpbox_max_lines={},
                fixed_label_ids=(),
                description_target_ids=(),
                character_name_targets=(),
                item_name_targets=(),
                font_metrics=synth_metrics,
                rewrite=False,
                native_english=True,
            )
        with self.assertRaisesRegex(TextWidthContractError, "exceeding 5-row capacity"):
            apply_width_contract(
                repo_root=ROOT,
                locale="en",
                target_payloads=(b"\x00", b"A\x01B\x01C\x01D\x01E\x01F\x00"),  # 6 rows > 5
                registry=registry,
                compiled_models={},
                compiled_direct_system={},
                compiled_direct_talk={},
                compiled_direct_box={},
                compiled_direct_helpbox={},
                compiled_direct_cg={},
                compiled_direct_cg_widths={},
                compiled_direct_subtitle={},
                compiled_ending_targets=(1,),
                compiled_ending_title_targets=(),
                compiled_ending_body_targets=(1,),
                compiled_helpbox_max_lines={},
                fixed_label_ids=(),
                description_target_ids=(),
                character_name_targets=(),
                item_name_targets=(),
                font_metrics=synth_metrics,
                rewrite=False,
                native_english=True,
            )

        # 3. Single-line TEXT consumer (PutSioText) disables generated wrapping and rejects overflow!
        with self.assertRaisesRegex(TextWidthContractError, "exceeding 240px"):
            apply_width_contract(
                repo_root=ROOT,
                locale="fr",
                target_payloads=(b"\x00", ("word " * 15).encode("utf-8") + b"\x00"),
                registry=registry,
                fallback_payloads=(b"\x00", b"ok\x00"),
                compiled_models={},
                compiled_direct_system={1: ("PutSioText system consumer in src/sio.c",)},
                compiled_direct_single_line_system={1: ("PutSioText single-line system consumer in src/sio.c",)},
                compiled_direct_talk={},
                compiled_direct_box={},
                compiled_direct_helpbox={},
                compiled_direct_cg={},
                compiled_direct_cg_widths={},
                compiled_direct_subtitle={},
                compiled_ending_targets=(),
                compiled_ending_title_targets=(),
                compiled_ending_body_targets=(),
                compiled_helpbox_max_lines={},
                fixed_label_ids=(),
                description_target_ids=(),
                character_name_targets=(),
                item_name_targets=(),
                font_metrics=synth_metrics,
                rewrite=True,
                native_english=False,
            )

        # 4. _resolve_description_target_ids skips stock C scraping when compiled observations exist!
        class _EmptyInputs:
            sources = {}
        resolved_descs = _resolve_description_target_ids(
            ROOT,
            target_count=3414,
            schema_inputs=_EmptyInputs(),
            compiled_description_targets=frozenset((1,)),
        )
        self.assertEqual(resolved_descs, frozenset((1,)))

        # 5. StartSubtitleHelp(proc, GetStringFromIndex(ids[i])) propagates is_subtitle on finite table!
        _, _, sub_refs, *_ = _parse_tree_original(
            ";; Function SubTest\n{\n  StartSubtitleHelp (proc, GetStringFromIndex (ids[i]));\n}\n"
        )
        self.assertTrue(any(r.get("symbol") == "ids" and r.get("is_subtitle") for r in sub_refs))
        robs = extract_renderer_observations(
            [
                {
                    "selected_source": "src/sub.c",
                    "integer_arrays": {"ids": [1, 2]},
                    "global_integer_arrays": {},
                    "local_integer_arrays": {},
                    "retained_fields": [],
                    "direct_calls": [],
                    "array_call_refs": sub_refs,
                    "shop_calls": [],
                    "subtitle_help_targets": [],
                    "event_messages": [],
                    "event_slot_c_targets": [3],
                    "event_slot_c_calls": [{"caller": "PickMsg", "value": 3}],
                    "defined_functions": ["PickMsg"],
                },
                {
                    "selected_source": "src/ev_other.c",
                    "integer_arrays": {},
                    "global_integer_arrays": {},
                    "local_integer_arrays": {},
                    "retained_fields": [],
                    "direct_calls": [],
                    "array_call_refs": [],
                    "shop_calls": [],
                    "subtitle_help_targets": [],
                    "event_messages": [{
                        "symbol": "gEv",
                        "kind": "TEXTSHOW",
                        "target_id": 0xFFFF,
                        "dynamic": True,
                        "slot_c_consumer": True,
                        "slot_c_asmc": "PickMsg",
                        "text_mode": 3,
                    }],
                    "event_slot_c_targets": [],
                    "event_slot_c_calls": [],
                    "defined_functions": [],
                },
            ],
            target_count=5,
        )
        self.assertIn(1, robs["direct_subtitle"])
        self.assertIn(2, robs["direct_subtitle"])
        # 6. Cross-unit SetEventSlotC (src/sub.c) + bound dynamic TEXTSHOW (src/ev_other.c) classifies target 3 as direct_box!
        self.assertIn(3, robs["direct_box"])

        # 7. CJK inventory CLI threads selected-input flags cleanly!
        parser = build_parser()
        parsed = parser.parse_args([
            "check",
            "--compile-context", "/tmp/ctx.json",
            "--observations-dir", "/tmp/obs",
            "--mapping", "/tmp/map.json",
            "--authored", "ja=/tmp/ja.json",
        ])
        kwargs = _inventory_selected_kwargs(parsed)
        self.assertEqual(kwargs["compile_context_path"], Path("/tmp/ctx.json"))
        self.assertEqual(kwargs["observations_dir"], Path("/tmp/obs"))
        self.assertEqual(kwargs["catalog_overrides"]["mapping_path"], Path("/tmp/map.json"))
        self.assertEqual(kwargs["catalog_overrides"]["authored_paths"], {"ja": Path("/tmp/ja.json")})

    def test_pr531_round14_enclosing_renderers_helpbox_zero_shop_writes_slotc_admission_and_hb_pause(self):
        """PR #531 Round-14: enclosing GetStringFromIndex renderers, HelpBoxInfo/Proc.mid==0, shop table writes, SetEventSlotC admission, and native HelpBox 0x04 rejection."""
        from scripts.localization.game_catalog.compiled_inputs import (
            CompiledInputError,
            _parse_tree_original,
            extract_renderer_observations,
            validate_compiled_references,
        )
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
        )
        from scripts.localization.game_locales.width_contract import (
            TextRenderer,
            WidthMetrics,
            load_width_registry,
            validate_payload_width,
        )

        # 1. Enclosing Text_DrawString/PutDrawText/Text_InsertDrawString/StartTalkExt propagate
        #    for both literals and finite tables, retaining every renderer when an ID has multiple consumers!
        d_calls, _, a_refs, *_ = _parse_tree_original(
            ";; Function MultiConsumers\n{\n"
            "  Text_DrawString (th, GetStringFromIndex (1));\n"
            "  PutDrawText (th, tm, 0, 0, 0, GetStringFromIndex (ids[i]));\n"
            "  Text_InsertDrawString (th, 0, 0, GetStringFromIndex (2));\n"
            "  StartTalkExt (8, 2, GetStringFromIndex (1), proc);\n"
            "  StartTalkExt (8, 2, GetStringFromIndex (talk_ids[i]), proc);\n"
            "}\n"
        )
        robs = extract_renderer_observations(
            [{
                "selected_source": "src/ui.c",
                "integer_arrays": {"ids": [2, 3], "talk_ids": [3, 4]},
                "global_integer_arrays": {},
                "local_integer_arrays": {},
                "retained_fields": [
                    {"symbol": "gHb0", "struct": "HelpBoxInfo", "field": "mid", "value": 0},
                    {"symbol": "gHbP0", "struct": "HelpBoxProc", "field": "mid", "value": 0},
                ],
                "direct_calls": d_calls,
                "array_call_refs": a_refs,
                "shop_calls": [],
                "subtitle_help_targets": [],
                "event_messages": [],
                "event_slot_c_targets": [],
            }],
            target_count=6,
        )
        # ID 1 has BOTH single-line system AND talk retained!
        self.assertIn(1, robs["direct_system"])
        self.assertIn(1, robs["direct_single_line_system"])
        self.assertIn(1, robs["direct_talk"])
        # IDs 2, 3 get single-line system; IDs 3, 4 get talk!
        self.assertIn(2, robs["direct_single_line_system"])
        self.assertIn(3, robs["direct_single_line_system"])
        self.assertIn(3, robs["direct_talk"])
        self.assertIn(4, robs["direct_talk"])
        # 2. HelpBoxInfo.mid == 0 and HelpBoxProc.mid == 0 BOTH preserve ID 0 in direct_helpbox!
        self.assertIn(0, robs["direct_helpbox"])
        registry = load_width_registry(ROOT / "texts/locales/mapping/text_width_contexts.json")
        synth_metrics = _synthetic_font_metrics()
        with self.assertRaisesRegex(TextWidthContractError, "exceeding 192px"):
            apply_width_contract(
                repo_root=ROOT,
                locale="en",
                target_payloads=(b"A" * 33 + b"\x00", b"ok\x00"),  # ID 0 = 198px > 192px HelpBox!
                registry=registry,
                compiled_models={},
                compiled_direct_system={},
                compiled_direct_single_line_system={},
                compiled_direct_talk={},
                compiled_direct_box={},
                compiled_direct_helpbox=robs["direct_helpbox"],
                compiled_direct_cg={},
                compiled_direct_cg_widths={},
                compiled_direct_subtitle={},
                compiled_ending_targets=(),
                compiled_ending_title_targets=(),
                compiled_ending_body_targets=(),
                compiled_helpbox_max_lines={},
                fixed_label_ids=(),
                description_target_ids=(),
                character_name_targets=(),
                item_name_targets=(),
                font_metrics=synth_metrics,
                rewrite=False,
                native_english=True,
            )

        # 3. Finite-table shop path includes observed writes to gShopDialogueOffsetLut!
        robs_shop = extract_renderer_observations(
            [{
                "selected_source": "src/shop.c",
                "integer_arrays": {"ids": [1], "gShopDialogueOffsetLut": [0, 1, 2]},
                "global_integer_arrays": {"gShopDialogueOffsetLut": [0, 1, 2]},
                "local_integer_arrays": {"<global>::gShopDialogueOffsetLut": [4]},
                "retained_fields": [],
                "direct_calls": [],
                "array_call_refs": [{
                    "caller": "ShopFn",
                    "function": "StartShopDialogue",
                    "arg_index": 0,
                    "symbol": "ids",
                    "local_key": None,
                    "is_shop": True,
                    "offset_delta": 0,
                }],
                "shop_calls": [],
                "subtitle_help_targets": [],
                "event_messages": [],
                "event_slot_c_targets": [],
            }],
            target_count=8,
        )
        self.assertIn(5, robs_shop["direct_talk"])  # base 1 + written offset 4 = 5!

        # 4. Real GCC compile: SetEventSlotC(99) feeding CH8-style SADD + TEXTSHOW(0xFFFF)
        #    FAILS admission for a 3-entry catalog instead of being silently dropped!
        compiler = shutil.which("arm-none-eabi-gcc")
        if compiler is None:
            self.skipTest("arm-none-eabi-gcc is required for compiled renderer observations")
        with tempfile.TemporaryDirectory(prefix="pr531-r14-") as tmp:
            work = Path(tmp)
            src = work / "slotc_probe.c"
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "void PickBadMsg(struct EventEngineProc *proc) { (void)proc; SetEventSlotC(99); }\n"
                "const EventScr gSlotCChain[] = {\n"
                "    ASMC(PickBadMsg)\n"
                "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                "    TUTORIALTEXTBOXSTART\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            ctx = _write_context(
                work / "ctx_slotc.json",
                [_unit_dict(
                    compiler,
                    logical_source="src/slotc_probe.c",
                    source_path=src,
                    object_path=work / "slotc_probe.o",
                    extra_flags=("-O0", "-g2"),
                )],
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # Positive control: SetEventSlotC(2) passes admission and binds to direct_box + special_transform_targets!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "void PickGoodMsg(struct EventEngineProc *proc) { (void)proc; SetEventSlotC(2); }\n"
                "const EventScr gSlotCChainOk[] = {\n"
                "    ASMC(PickGoodMsg)\n"
                "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                "    TUTORIALTEXTBOXSTART\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            _, summary_ok, robs_ok = validate_compiled_references(
                ctx, target_count=3, return_renderer_observations=True
            )
            self.assertIn(2, summary_ok["special_transform_targets"])
            self.assertIn(2, robs_ok["direct_box"])

        # 5. Native English HelpBox premeasurement (GetStringTextBox -> GetStringTextLenASCII)
        #    rejects 0x04 ([....]) both directly and through apply_width_contract!
        ascii_6 = {c: 6 for c in range(0x20, 0x7F)}
        ascii_6[0x1F] = 0
        en_hb = WidthMetrics(
            locale="en", style="talk", ascii_widths=ascii_6, cjk_widths={}, native_english=True
        )
        with self.assertRaisesRegex(TextWidthContractError, "0x04.*unsupported in non-UTF-8 HelpBox"):
            validate_payload_width(
                b"Short\x04\x00",
                metrics=en_hb,
                max_pixels=192,
                source_name="hb-premeasure-04",
                renderer=TextRenderer.HELPBOX,
            )
        with self.assertRaisesRegex(TextWidthContractError, "0x04.*unsupported in non-UTF-8 HelpBox"):
            apply_width_contract(
                repo_root=ROOT,
                locale="en",
                target_payloads=(b"\x00", b"Short\x04\x00"),
                registry=registry,
                compiled_models={},
                compiled_direct_system={},
                compiled_direct_single_line_system={},
                compiled_direct_talk={},
                compiled_direct_box={},
                compiled_direct_helpbox={1: ("HelpBoxInfo.mid help-box consumer in src/hb.c",)},
                compiled_direct_cg={},
                compiled_direct_cg_widths={},
                compiled_direct_subtitle={},
                compiled_ending_targets=(),
                compiled_ending_title_targets=(),
                compiled_ending_body_targets=(),
                compiled_helpbox_max_lines={},
                fixed_label_ids=(),
                description_target_ids=(),
                character_name_targets=(),
                item_name_targets=(),
                font_metrics=synth_metrics,
                rewrite=False,
                native_english=True,
            )

    def test_pr531_round15_slotc_continuations_native_8140_static_asmc_popups_and_trailing_1f(self):
        """PR #531 Round-15: Slot-C continuations, native 0x81 0x40 per-renderer width/premeasurement, static ASMC TU isolation, NOTIFY/BROWNBOXTEXT system requirements, and multi-trailing 0x1F labels."""
        from scripts.localization.game_catalog.compiled_inputs import (
            validate_compiled_references,
        )
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
        )
        from scripts.localization.game_locales.fixed_width_labels import (
            FixedWidthLabelError,
            build_fixed_width_label_metrics,
        )
        from scripts.localization.game_locales.width_contract import (
            TextRenderer,
            WidthMetrics,
            validate_payload_width,
        )

        # 1. Native English 0x81 0x40 ([TAB]): Talk = 6px space; TEXT = '?' + '@' (two glyphs);
        #    HelpBox premeasurement rejects missing 0x81 glyph (NULL deref in GetStringTextLenASCII)!
        ascii_6 = {c: 6 for c in range(0x20, 0x7F)}
        ascii_6[0x1F] = 0
        en_talk = WidthMetrics(
            locale="en", style="talk", ascii_widths=ascii_6, cjk_widths={}, native_english=True
        )
        en_sys = WidthMetrics(
            locale="en", style="system", ascii_widths=ascii_6, cjk_widths={}, native_english=True
        )
        # Talk: 39*6 + 6 = 240px fits!
        validate_payload_width(
            b"A" * 39 + b"\x81\x40\x00",
            metrics=en_talk,
            max_pixels=240,
            source_name="native-talk-8140",
            renderer=TextRenderer.TALK,
        )
        # Text_DrawStringASCII: 39*6 + (6 + 6) = 246px > 240px fails!
        with self.assertRaisesRegex(TextWidthContractError, "exceeding 240px"):
            validate_payload_width(
                b"A" * 39 + b"\x81\x40\x00",
                metrics=en_sys,
                max_pixels=240,
                source_name="native-text-8140",
                renderer=TextRenderer.TEXT,
            )
        # HelpBox premeasurement (GetStringTextLenASCII): missing 0x81 rejected!
        with self.assertRaisesRegex(TextWidthContractError, "U\\+0081.*absent"):
            validate_payload_width(
                b"A\x81\x40\x00",
                metrics=en_talk,
                max_pixels=192,
                source_name="native-hb-8140",
                renderer=TextRenderer.HELPBOX,
            )

        # 2. Fixed-width labels allow an entire trailing run of 0x1F ([.][.]) matching SetMsgTerminator,
        #    while still rejecting interior 0x1F!
        synth_metrics = _synthetic_font_metrics()
        with tempfile.TemporaryDirectory(prefix="pr531-r15-fw-") as fw_tmp:
            alias_path = Path(fw_tmp) / "aliases.json"
            alias_path.write_text(
                json.dumps({
                    "kind": "fe8u-fixed-width-display-aliases",
                    "schema_version": 1,
                    "policy": {
                        "aliases_are_surface_specific": True,
                        "canonical_catalog_payloads_unchanged": True,
                        "every_canonical_overflow_requires_alias": True,
                        "non_overflow_aliases_forbidden": True,
                    },
                    "aliases": {
                        "ja": {"character_name_40": {}, "class_name_64": {}, "item_name_56": {}},
                        "zh-Hans": {"character_name_40": {}, "class_name_64": {}, "item_name_56": {}},
                    },
                }),
                encoding="ascii",
            )
            build_fixed_width_label_metrics(
                ROOT,
                aliases_path=alias_path,
                localized_payloads={"en": {1: b"AB\x1f\x1f\x00"}},
                fallback_payloads={1: b"AB\x1f\x1f\x00"},
                compiled_surface_targets={
                    "character_name_40": frozenset((1,)),
                    "class_name_64": frozenset(),
                    "item_name_56": frozenset(),
                },
                font_metrics=synth_metrics,
                native_english=True,
            )
            with self.assertRaisesRegex(FixedWidthLabelError, "0x1F.*unsupported"):
                build_fixed_width_label_metrics(
                    ROOT,
                    aliases_path=alias_path,
                    localized_payloads={"en": {1: b"A\x1fB\x00"}},
                    fallback_payloads={1: b"A\x1fB\x00"},
                    compiled_surface_targets={
                        "character_name_40": frozenset((1,)),
                        "class_name_64": frozenset(),
                        "item_name_56": frozenset(),
                    },
                    font_metrics=synth_metrics,
                    native_english=True,
                )

        # 3, 4, 5. Real GCC compile:
        #    - Deferred Slot-C TEXTSHOW + TEXTCONT emits EventContinuationModel(continuation_count=1)
        #    - Two distinct `static PickMsg` callbacks in separate TUs do NOT merge (box vs talk!)
        #    - NOTIFY and BROWNBOXTEXT (both direct and Slot-C bound) add direct_system + direct_single_line_system!
        compiler = shutil.which("arm-none-eabi-gcc")
        if compiler is None:
            self.skipTest("arm-none-eabi-gcc is required for compiled renderer observations")
        with tempfile.TemporaryDirectory(prefix="pr531-r15-") as tmp:
            work = Path(tmp)
            src_a = work / "unit_a.c"
            src_b = work / "unit_b.c"
            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "static void PickMsg(struct EventEngineProc *proc) { (void)proc; SetEventSlotC(1); }\n"
                "const EventScr gUnitABox[] = {\n"
                "    ASMC(PickMsg)\n"
                "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                "    TUTORIALTEXTBOXSTART\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    TEXTCONT\n"
                "    REMA\n"
                "    NOTIFY(3, 0)\n"
                "    BROWNBOXTEXT(4, 16, 16)\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            src_b.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "static void PickMsg(struct EventEngineProc *proc) { (void)proc; SetEventSlotC(2); }\n"
                "const EventScr gUnitBTalk[] = {\n"
                "    ASMC(PickMsg)\n"
                "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                "    TEXTSTART\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            ctx = _write_context(
                work / "ctx_r15.json",
                [
                    _unit_dict(
                        compiler,
                        logical_source="src/unit_a.c",
                        source_path=src_a,
                        object_path=work / "unit_a.o",
                        extra_flags=("-O0", "-g2"),
                    ),
                    _unit_dict(
                        compiler,
                        logical_source="src/unit_b.c",
                        source_path=src_b,
                        object_path=work / "unit_b.o",
                        extra_flags=("-O0", "-g2"),
                    ),
                ],
            )
            conts, _, robs = validate_compiled_references(
                ctx, target_count=6, return_renderer_observations=True
            )
            # Slot-C continuation model emitted for ID 1 with continuation_count == 1!
            self.assertIn(1, conts)
            self.assertEqual({m.continuation_count for m in conts[1]}, {1})
            # TU-isolated static PickMsg: ID 1 is box ONLY (not talk), ID 2 is talk ONLY (not box)!
            self.assertIn(1, robs["direct_box"])
            self.assertNotIn(1, robs["direct_talk"])
            self.assertIn(2, robs["direct_talk"])
            self.assertNotIn(2, robs["direct_box"])
            # NOTIFY (3) and BROWNBOXTEXT (4) add single-line system requirements!
            self.assertIn(3, robs["direct_system"])
            self.assertIn(3, robs["direct_single_line_system"])
            self.assertIn(4, robs["direct_system"])
            self.assertIn(4, robs["direct_single_line_system"])

    def test_pr531_round16_selected_tut_ir_ternary_cg_hb_local_var_slotc_table_and_raw_text_bytes(self):
        """PR #531 Round-16: selected EventScr_Tutorial_Exec0 IR, ternary StartCgText/StartHelpBoxTextInit, local var GetStringFromIndex propagation, SetEventSlotC(ids[i]) & unresolved fail-closed, and 3-byte native TEXT tokens."""
        from scripts.localization.game_catalog.compiled_inputs import (
            CompiledInputError,
            validate_compiled_references,
        )
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
        )
        from scripts.localization.game_locales.width_contract import (
            TextRenderer,
            WidthMetrics,
            validate_payload_width,
        )

        # 1. English TextRenderer.TEXT routes through raw-byte Text_DrawStringASCII:
        #    non-newline/non-NUL 3-byte controls (0x80 0x03 0x05, 0x10 0x02 0x02) draw all 3 bytes
        #    (38*6 + 3*6 = 246px > 240px), while 0x10 0x01 0x01 breaks on the first raw 0x01 (234px, 4938239808)!
        ascii_6 = {c: 6 for c in range(0x20, 0x7F)}
        ascii_6[0x1F] = 0
        for is_native_en in (True, False):
            en_sys = WidthMetrics(
                locale="en", style="system", ascii_widths=ascii_6, cjk_widths={}, native_english=is_native_en
            )
            for three_byte_tok in (b"\x80\x03\x05", b"\x10\x02\x02"):
                with self.assertRaisesRegex(TextWidthContractError, "exceeding 240px"):
                    validate_payload_width(
                        b"A" * 38 + three_byte_tok + b"\x00",  # 38*6=228 + 3*6=18 = 246 > 240!
                        metrics=en_sys,
                        max_pixels=240,
                        source_name=f"en-text-3byte-native={is_native_en}",
                        renderer=TextRenderer.TEXT,
                    )
            self.assertEqual(
                validate_payload_width(
                    b"A" * 38 + b"\x10\x01\x01\x00",
                    metrics=en_sys,
                    max_pixels=240,
                    source_name=f"en-text-loadface-raw-01-native={is_native_en}",
                    renderer=TextRenderer.TEXT,
                ),
                {"line_count": 1, "max_line_width": 234},
            )

        compiler = shutil.which("arm-none-eabi-gcc")
        if compiler is None:
            self.skipTest("arm-none-eabi-gcc is required for compiled renderer observations")
        with tempfile.TemporaryDirectory(prefix="pr531-r16-") as tmp:
            work = Path(tmp)
            src_a = work / "r16_a.c"
            src_b = work / "r16_b.c"
            ctx = _write_context(
                work / "ctx_r16.json",
                [
                    _unit_dict(
                        compiler,
                        logical_source="src/r16_a.c",
                        source_path=src_a,
                        object_path=work / "r16_a.o",
                        extra_flags=("-O0", "-g2"),
                    ),
                    _unit_dict(
                        compiler,
                        logical_source="src/r16_b.c",
                        source_path=src_b,
                        object_path=work / "r16_b.o",
                        extra_flags=("-O0", "-g2"),
                    ),
                ],
            )

            # 2. Custom selected EventScr_Tutorial_Exec0 containing TEXTSHOW(-1) executes its real IR
            #    and rejects caller's dangling slot 2 = 99!
            src_b.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr EventScr_Tutorial_Exec0[] = { TEXTSHOW(0xFFFF) REMA ENDA };\n",
                encoding="ascii",
            )
            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern const EventScr EventScr_Tutorial_Exec0[];\n"
                "const EventScr gCallCustomTut[] = {\n"
                "    SVAL(2, 99)\n"
                "    CALL(EventScr_Tutorial_Exec0)\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 3. Ternary StartCgText width (`small ? 10 : 12` -> 80px min), ternary StartHelpBoxTextInit
            #    (`saveInfo ? 0xFFFE : 0` -> 2 rows min), and local-var GetStringFromIndex propagation!
            src_b.write_text('#include "global.h"\n', encoding="ascii")
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n#include "helpbox.h"\n'
                "void StartCgText(int x, int y, int width, int height, int stringId, void *vram, int pal, ProcPtr p);\n"
                "void ProbeRenderers(int small, int saveInfo, struct Text *th) {\n"
                "    const char *str;\n"
                "    StartCgText(0, 0, small ? 10 : 12, 4, 1, 0, -1, 0);\n"
                "    StartHelpBoxTextInit(saveInfo ? 0xFFFE : 0, 2);\n"
                "    str = GetStringFromIndex(3);\n"
                "    Text_InsertDrawString(th, 0, 0, str);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs = validate_compiled_references(
                ctx, target_count=5, return_renderer_observations=True
            )
            self.assertEqual(robs["direct_cg_widths"].get(1), 80)
            self.assertEqual(robs["helpbox_max_lines"].get(2), 2)
            self.assertIn(3, robs["direct_system"])
            self.assertIn(3, robs["direct_single_line_system"])

            # Unresolved non-constant StartCgText width / StartHelpBoxTextInit item fail closed!
            src_a.write_text(
                '#include "global.h"\n'
                "void StartCgText(int x, int y, int width, int height, int stringId, void *vram, int pal, ProcPtr p);\n"
                "void BadCgWidth(int dynW) { StartCgText(0, 0, dynW, 4, 1, 0, -1, 0); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved viewport width"):
                validate_compiled_references(ctx, target_count=5, return_renderer_observations=True)

            src_a.write_text(
                '#include "global.h"\n#include "helpbox.h"\n'
                "void BadHbItem(int dynItem) { StartHelpBoxTextInit(dynItem, 1); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved item capacity"):
                validate_compiled_references(ctx, target_count=5, return_renderer_observations=True)

            # 4. SetEventSlotC(ids[i]) finite table catches dangling 99, and unresolved SetEventSlotC(dyn) fails closed!
            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "static const u16 sPickIds[] = { 1, 99 };\n"
                "static int gPickIdx;\n"
                "static void PickFromTable(struct EventEngineProc *proc) { (void)proc; SetEventSlotC(sPickIds[gPickIdx]); }\n"
                "const EventScr gTableSlotC[] = {\n"
                "    ASMC(PickFromTable)\n"
                "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                "    TUTORIALTEXTBOXSTART\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern int gUnknownSlotCVal;\n"
                "static void PickUnresolved(struct EventEngineProc *proc) { (void)proc; SetEventSlotC(gUnknownSlotCVal); }\n"
                "const EventScr gUnresSlotC[] = {\n"
                "    ASMC(PickUnresolved)\n"
                "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                "    TUTORIALTEXTBOXSTART\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved non-constant operand"):
                validate_compiled_references(ctx, target_count=3)

    def test_pr531_round17_slotc_arith_helper_bfs_high_id_cg_autosize_and_1row_ending_title(self):
        """PR #531 Round-17: non-identity Slot-C arithmetic (and unsupported fail-closed), reachable helper SetEventSlotC producers, resolved 0x8001 compiled event models, StartCgText(-1) auto-size, and 1-row ending titles."""
        from scripts.localization.game_catalog.compiled_inputs import (
            CompiledInputError,
            validate_compiled_references,
        )
        from scripts.localization.game_catalog.control_streams import (
            EventContinuationModel,
            EventTextMode,
        )
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
        )
        from scripts.localization.game_locales.width_contract import (
            TextRenderer,
            TextWidthContractError,
            WidthMetrics,
            apply_width_contract,
            classify_targets,
            load_width_registry,
            validate_payload_width,
        )

        registry = load_width_registry(ROOT / "texts/locales/mapping/text_width_contexts.json")
        synth_metrics = _synthetic_font_metrics()

        # 1. Ending title enforces 1 row (PutDrawText stops at first [NL], matching ending_metrics.py)!
        with self.assertRaisesRegex(TextWidthContractError, r"exceeding 1-row capacity"):
            apply_width_contract(
                repo_root=ROOT,
                locale="en",
                target_payloads=(b"\x00", b"First\x01Second\x00"),
                registry=registry,
                compiled_models={},
                compiled_direct_system={},
                compiled_direct_talk={},
                compiled_direct_box={},
                compiled_direct_helpbox={},
                compiled_direct_cg={},
                compiled_direct_cg_widths={},
                compiled_direct_subtitle={},
                compiled_ending_targets=(),
                compiled_ending_title_targets=(1,),
                compiled_ending_body_targets=(),
                compiled_helpbox_max_lines={},
                fixed_label_ids=(),
                description_target_ids=(),
                character_name_targets=(),
                item_name_targets=(),
                font_metrics=synth_metrics,
                rewrite=False,
                native_english=True,
            )

        # 2. Resolved high event ID 0x8001 in compiled_models retains Box/Talk/192px requirements!
        reqs, _ = classify_targets(
            ROOT,
            target_count=0x8002,
            registry=registry,
            compiled_models={
                0x8001: (
                    EventContinuationModel(
                        target_id=0x8001,
                        start_kind="TEXTSHOW",
                        continuation_count=0,
                        source_path="src/high.c",
                        text_mode=EventTextMode.TUTORIAL_BOX,
                    ),
                ),
            },
            compiled_direct_system={},
            compiled_direct_talk={},
            compiled_direct_box={},
            compiled_direct_helpbox={},
            compiled_direct_cg={},
            compiled_direct_cg_widths={},
            compiled_direct_subtitle={},
            compiled_ending_targets=(),
            compiled_ending_title_targets=(),
            compiled_ending_body_targets=(),
            compiled_helpbox_max_lines={},
            fixed_label_ids=(),
            description_target_ids=(),
        )
        self.assertIn(TextRenderer.BOX, {r.renderer for r in reqs[0x8001]})
        self.assertIn("box_dialogue_192", {r.context for r in reqs[0x8001]})

        compiler = shutil.which("arm-none-eabi-gcc")
        if compiler is None:
            self.skipTest("arm-none-eabi-gcc is required for compiled renderer observations")
        with tempfile.TemporaryDirectory(prefix="pr531-r17-") as tmp:
            work = Path(tmp)
            src_a = work / "r17_a.c"
            src_b = work / "r17_b.c"
            ctx = _write_context(
                work / "ctx_r17.json",
                [
                    _unit_dict(
                        compiler,
                        logical_source="src/r17_a.c",
                        source_path=src_a,
                        object_path=work / "r17_a.o",
                        extra_flags=("-O0", "-g2"),
                    ),
                    _unit_dict(
                        compiler,
                        logical_source="src/r17_b.c",
                        source_path=src_b,
                        object_path=work / "r17_b.o",
                        extra_flags=("-O0", "-g2"),
                    ),
                ],
            )
            src_b.write_text('#include "global.h"\n', encoding="ascii")

            # 3a. Non-identity arithmetic over EVT_SLOT_C: SetEventSlotC(99) + SADD(2, EVT_SLOT_C, 1) -> 100 rejected!
            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "static void PickMsg(struct EventEngineProc *proc) { (void)proc; SetEventSlotC(99); }\n"
                "const EventScr gArithSlotC[] = {\n"
                "    ASMC(PickMsg)\n"
                "    SVAL(EVT_SLOT_1, 1)\n"
                "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_1)\n"
                "    TUTORIALTEXTBOXSTART\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "0x0064.*outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 3b. Valid non-identity Slot-C arithmetic (SetEventSlotC(1) + 1 -> 2) qualifies target 2 as BOX!
            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "static void PickMsg(struct EventEngineProc *proc) { (void)proc; SetEventSlotC(1); }\n"
                "const EventScr gArithSlotCOk[] = {\n"
                "    ASMC(PickMsg)\n"
                "    SVAL(EVT_SLOT_1, 1)\n"
                "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_1)\n"
                "    TUTORIALTEXTBOXSTART\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            conts, _, robs = validate_compiled_references(
                ctx, target_count=4, return_renderer_observations=True
            )
            self.assertIn(2, robs["direct_box"])
            self.assertIn(2, conts)

            # 3c. Unsupported arithmetic over EVT_SLOT_C (unknown slot 4) fails closed!
            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "static void PickMsg(struct EventEngineProc *proc) { (void)proc; SetEventSlotC(1); }\n"
                "const EventScr gBadArithSlotC[] = {\n"
                "    ASMC(PickMsg)\n"
                "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_4)\n"
                "    TUTORIALTEXTBOXSTART\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unsupported arithmetic over EVT_SLOT_C"):
                validate_compiled_references(ctx, target_count=4)

            # 4. Reachable non-inlined helper SetEventSlotC producer (same TU & cross-TU!) is collected and rejected!
            src_b.write_text(
                '#include "global.h"\n#include "event.h"\n'
                "void CrossHelperSetSlotC(void) { SetEventSlotC(99); }\n",
                encoding="ascii",
            )
            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern void CrossHelperSetSlotC(void);\n"
                "static int gBranch;\n"
                "static void PickMsg(struct EventEngineProc *proc) {\n"
                "    (void)proc;\n"
                "    if (gBranch) SetEventSlotC(1);\n"
                "    else CrossHelperSetSlotC();\n"
                "}\n"
                "const EventScr gHelperSlotC[] = {\n"
                "    ASMC(PickMsg)\n"
                "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                "    TUTORIALTEXTBOXSTART\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "0x0063.*outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 5. StartCgText(..., -1, 4, msg, ...) is recognized as automatic sizing,
            #    bounded by CgText_AdjustBoxPosition (x=3 -> adj_x=5 -> 40px origin -> 200px)!
            src_b.write_text('#include "global.h"\n', encoding="ascii")
            src_a.write_text(
                '#include "global.h"\n'
                "void StartCgText(int x, int y, int width, int height, int stringId, void *vram, int pal, ProcPtr p);\n"
                "void AutoSizeCg(void) { StartCgText(3, 18, -1, 4, 1, 0, -1, 0); }\n",
                encoding="ascii",
            )
            _, _, robs_cg = validate_compiled_references(
                ctx, target_count=3, return_renderer_observations=True
            )
            self.assertIn(1, robs_cg["direct_cg"])
            self.assertEqual(robs_cg["direct_cg_widths"].get(1), 200)
            self.assertIn(1, robs_cg["direct_cg_auto_size"])

            # 6 (Round-18). StartCgText(..., 20, -1, msg, ...): all_auto_height ignores supplied width (20 -> 160px)
            #    and uses automatic position-aware bound (x=3 -> 200px) + cg_auto_size height validation!
            src_a.write_text(
                '#include "global.h"\n'
                "void StartCgText(int x, int y, int width, int height, int stringId, void *vram, int pal, ProcPtr p);\n"
                "void AutoHeightCg(void) { StartCgText(3, 18, 20, -1, 1, 0, -1, 0); }\n",
                encoding="ascii",
            )
            _, _, robs_ah = validate_compiled_references(
                ctx, target_count=3, return_renderer_observations=True
            )
            self.assertEqual(robs_ah["direct_cg_widths"].get(1), 200)
            self.assertIn(1, robs_ah["direct_cg_auto_size"])

            # 7 (Round-18). Auto-sized CG enforces 6-slot CgTextSt.texts height capacity (<= 5 lines/page),
            #    rejecting both authored 6-line payloads and wrapping-induced 6-line overflow!
            with self.assertRaisesRegex(TextWidthContractError, r"exceeding 6-slot CgTextSt\.texts"):
                apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=(b"\x00", b"L1\x01L2\x01L3\x01L4\x01L5\x01L6\x00"),
                    registry=registry,
                    compiled_models={},
                    compiled_direct_system={},
                    compiled_direct_talk={},
                    compiled_direct_box={},
                    compiled_direct_helpbox={},
                    compiled_direct_cg={1: ("StartCgText auto-size",)},
                    compiled_direct_cg_widths={1: 224},
                    compiled_direct_cg_auto_size=(1,),
                    compiled_direct_subtitle={},
                    compiled_ending_targets=(),
                    compiled_ending_title_targets=(),
                    compiled_ending_body_targets=(),
                    compiled_helpbox_max_lines={},
                    fixed_label_ids=(),
                    description_target_ids=(),
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=synth_metrics,
                    rewrite=False,
                    native_english=True,
                )
            # Wrapping-induced 6-line overflow on an auto-sized CG box is also rejected after wrapping!
            with self.assertRaisesRegex(TextWidthContractError, r"exceeding 6-slot CgTextSt\.texts"):
                apply_width_contract(
                    repo_root=ROOT,
                    locale="ja",
                    target_payloads=(b"\x00", ("あ" * 160 + "\x00").encode("utf-8")),
                    registry=registry,
                    compiled_models={},
                    compiled_direct_system={},
                    compiled_direct_talk={},
                    compiled_direct_box={},
                    compiled_direct_helpbox={},
                    compiled_direct_cg={1: ("StartCgText auto-size wrap",)},
                    compiled_direct_cg_widths={1: 224},
                    compiled_direct_cg_auto_size=(1,),
                    compiled_direct_subtitle={},
                    compiled_ending_targets=(),
                    compiled_ending_title_targets=(),
                    compiled_ending_body_targets=(),
                    compiled_helpbox_max_lines={},
                    fixed_label_ids=(),
                    description_target_ids=(),
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=synth_metrics,
                    rewrite=True,
                    native_english=False,
                )
            # 5 lines fits CgTextSt.texts[0..5], and multi-page 2+2+2 lines separated by [2NL] fits!
            # (Note: native English GetCgTextBoxDimensions resets height ONLY on [2NL] 0x02,
            # NOT on [A] 0x03 — whereas UTF-8 resets on both [2NL] and [A]!)
            apply_width_contract(
                repo_root=ROOT,
                locale="en",
                target_payloads=(b"\x00", b"L1\x01L2\x01L3\x01L4\x01L5\x00", b"A\x01B\x02C\x01D\x02E\x01F\x00"),
                registry=registry,
                compiled_models={},
                compiled_direct_system={},
                compiled_direct_talk={},
                compiled_direct_box={},
                compiled_direct_helpbox={},
                compiled_direct_cg={1: ("auto5",), 2: ("auto_pages_2nl",)},
                compiled_direct_cg_widths={1: 224, 2: 224},
                compiled_direct_cg_auto_size=(1, 2),
                compiled_direct_subtitle={},
                compiled_ending_targets=(),
                compiled_ending_title_targets=(),
                compiled_ending_body_targets=(),
                compiled_helpbox_max_lines={},
                fixed_label_ids=(),
                description_target_ids=(),
                character_name_targets=(),
                item_name_targets=(),
                font_metrics=synth_metrics,
                rewrite=False,
                native_english=True,
            )
            # Round-19 (4921708403): Native English 4 lines + [A] + 4 lines does NOT reset h -> REJECTED!
            with self.assertRaisesRegex(TextWidthContractError, r"exceeding 6-slot CgTextSt\.texts"):
                apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=(b"\x00", b"A\x01B\x01C\x01D\x03E\x01F\x01G\x01H\x00"),
                    registry=registry,
                    compiled_models={},
                    compiled_direct_system={},
                    compiled_direct_talk={},
                    compiled_direct_box={},
                    compiled_direct_helpbox={},
                    compiled_direct_cg={1: ("native_en_a_no_reset",)},
                    compiled_direct_cg_widths={1: 224},
                    compiled_direct_cg_auto_size=(1,),
                    compiled_direct_subtitle={},
                    compiled_ending_targets=(),
                    compiled_ending_title_targets=(),
                    compiled_ending_body_targets=(),
                    compiled_helpbox_max_lines={},
                    fixed_label_ids=(),
                    description_target_ids=(),
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=synth_metrics,
                    rewrite=False,
                    native_english=True,
                )
            # Same 4 lines + [A] + 4 lines in UTF-8 DOES reset h on [A] -> PASSES!
            apply_width_contract(
                repo_root=ROOT,
                locale="ja",
                target_payloads=(b"\x00", b"A\x01B\x01C\x01D\x03E\x01F\x01G\x01H\x00"),
                registry=registry,
                compiled_models={},
                compiled_direct_system={},
                compiled_direct_talk={},
                compiled_direct_box={},
                compiled_direct_helpbox={},
                compiled_direct_cg={1: ("utf8_a_resets",)},
                compiled_direct_cg_widths={1: 224},
                compiled_direct_cg_auto_size=(1,),
                compiled_direct_subtitle={},
                compiled_ending_targets=(),
                compiled_ending_title_targets=(),
                compiled_ending_body_targets=(),
                compiled_helpbox_max_lines={},
                fixed_label_ids=(),
                description_target_ids=(),
                character_name_targets=(),
                item_name_targets=(),
                font_metrics=synth_metrics,
                rewrite=False,
                native_english=False,
            )

            # Round-19 (4921708352): Native English BOX & BOX_MEASURE count unhandled 0x16 as raw '?' (6px):
            # 32 * 6 = 192px + 6px = 198px > 192px!
            for box_rend in (TextRenderer.BOX, TextRenderer.BOX_MEASURE):
                with self.assertRaisesRegex(TextWidthContractError, r"exceeding 192px"):
                    validate_payload_width(
                        b"A" * 32 + b"\x16\x00",
                        metrics=WidthMetrics(
                            locale="en",
                            style="talk",
                            ascii_widths={c: 6 for c in range(0x20, 0x7F)},
                            cjk_widths={},
                            native_english=True,
                        ),
                        max_pixels=192,
                        source_name="native-box-0x16",
                        renderer=box_rend,
                    )

            # 8 (Round-18). PutSioText carries 192px capacity (gSioTexts 24 tiles) + single-line limit!
            src_a.write_text(
                '#include "global.h"\n'
                "void PutSioText(int msg, int idx);\n"
                "void ShowSio(void) { PutSioText(1, 0); }\n",
                encoding="ascii",
            )
            _, _, robs_sio = validate_compiled_references(
                ctx, target_count=3, return_renderer_observations=True
            )
            self.assertEqual(robs_sio["direct_system_widths"].get(1), 192)
            with self.assertRaisesRegex(TextWidthContractError, r"exceeding 192px"):
                apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=(b"\x00", b"W" * 35 + b"\x00"),  # 35 * 6 = 210px (> 192px, < 240px)!
                    registry=registry,
                    compiled_models={},
                    compiled_direct_system=robs_sio["direct_system"],
                    compiled_direct_system_widths=robs_sio["direct_system_widths"],
                    compiled_direct_single_line_system=robs_sio["direct_single_line_system"],
                    compiled_direct_talk={},
                    compiled_direct_box={},
                    compiled_direct_helpbox={},
                    compiled_direct_cg={},
                    compiled_direct_cg_widths={},
                    compiled_direct_subtitle={},
                    compiled_ending_targets=(),
                    compiled_ending_title_targets=(),
                    compiled_ending_body_targets=(),
                    compiled_helpbox_max_lines={},
                    fixed_label_ids=(),
                    description_target_ids=(),
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=synth_metrics,
                    rewrite=False,
                    native_english=True,
                )

            # 9 (Round-18). Non-mutating ASMC preserves event queue across SDEQUEUE -> TEXTSHOW(-1),
            #    while queue-mutating ASMC fails closed on text-dependent SDEQUEUE!
            src_b.write_text(
                '#include "global.h"\n#include "event.h"\n'
                "static int gTouchCount;\n"
                "void NonMutatingAsmc(struct EventEngineProc *proc) { (void)proc; gTouchCount++; }\n"
                "void MutatingAsmc(struct EventEngineProc *proc) { (void)proc; SlotQueuePush(99); }\n",
                encoding="ascii",
            )
            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern void NonMutatingAsmc(struct EventEngineProc *proc);\n"
                "const EventScr gPreserveQueueBad[] = {\n"
                "    SVAL(EVT_SLOT_1, 99)\n"
                "    SAVETOQUEUE\n"
                "    ASMC(NonMutatingAsmc)\n"
                "    SDEQUEUE(EVT_SLOT_2)\n"
                "    TUTORIALTEXTBOXSTART\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "0x0063.*outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern void NonMutatingAsmc(struct EventEngineProc *proc);\n"
                "const EventScr gPreserveQueueOk[] = {\n"
                "    SVAL(EVT_SLOT_1, 1)\n"
                "    SAVETOQUEUE\n"
                "    ASMC(NonMutatingAsmc)\n"
                "    SDEQUEUE(EVT_SLOT_2)\n"
                "    TUTORIALTEXTBOXSTART\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            conts_q, _ = validate_compiled_references(ctx, target_count=3)
            self.assertIn(1, conts_q)
            self.assertEqual({m.text_mode for m in conts_q[1]}, {EventTextMode.TUTORIAL_BOX})

            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern void MutatingAsmc(struct EventEngineProc *proc);\n"
                "const EventScr gMutateQueueFail[] = {\n"
                "    SVAL(EVT_SLOT_1, 1)\n"
                "    SAVETOQUEUE\n"
                "    ASMC(MutatingAsmc)\n"
                "    SDEQUEUE(EVT_SLOT_2)\n"
                "    TUTORIALTEXTBOXSTART\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unreconstructable queue mutation"):
                validate_compiled_references(ctx, target_count=3)

            # 10 (Round-19). (a) `gEventSlots[13] = 0` (no trailing \b after `]`) is detected as queue-mutating,
            # (b) SVAL(0xD, 1) truncates queue so subsequent enqueue 99 + dequeue twice catches 99,
            # (c) SVAL(0xD, 5) exceeding modeled length fails closed, and
            # (d) parent CALLing local enqueue helper -> ASMC -> local dequeue helper is replayed!
            src_b.write_text(
                '#include "global.h"\n#include "event.h"\n'
                "void SlotDResetAsmc(struct EventEngineProc *proc) { (void)proc; gEventSlots[13] = 0; }\n"
                "void SafeHelperAsmc(struct EventEngineProc *proc) { (void)proc; }\n",
                encoding="ascii",
            )
            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern void SlotDResetAsmc(struct EventEngineProc *proc);\n"
                "const EventScr gSlotDAsmcFail[] = {\n"
                "    SVAL(EVT_SLOT_1, 1)\n"
                "    SAVETOQUEUE\n"
                "    ASMC(SlotDResetAsmc)\n"
                "    SDEQUEUE(EVT_SLOT_2)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unreconstructable queue mutation"):
                validate_compiled_references(ctx, target_count=3)

            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gSlotDTruncateBad[] = {\n"
                "    SVAL(EVT_SLOT_1, 1)\n"
                "    SAVETOQUEUE\n"
                "    SVAL(EVT_SLOT_1, 2)\n"
                "    SAVETOQUEUE\n"
                "    SVAL(EVT_SLOT_D, 1)\n"
                "    SVAL(EVT_SLOT_1, 99)\n"
                "    SAVETOQUEUE\n"
                "    SDEQUEUE(EVT_SLOT_2)\n"
                "    SDEQUEUE(EVT_SLOT_2)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "0x0063.*outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gSlotDUnkFail[] = {\n"
                "    SVAL(EVT_SLOT_1, 1)\n"
                "    SAVETOQUEUE\n"
                "    SVAL(EVT_SLOT_D, 5)\n"
                "    SDEQUEUE(EVT_SLOT_2)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unreconstructable queue mutation"):
                validate_compiled_references(ctx, target_count=3)

            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern void SafeHelperAsmc(struct EventEngineProc *proc);\n"
                "static const EventScr gLocalPush[] = { SVAL(EVT_SLOT_1, 99) SAVETOQUEUE ENDA };\n"
                "static const EventScr gLocalPopShow[] = { SDEQUEUE(EVT_SLOT_2) TEXTSHOW(0xFFFF) REMA ENDA };\n"
                "const EventScr gParentCallsHelpers[] = {\n"
                "    CALL(gLocalPush)\n"
                "    ASMC(SafeHelperAsmc)\n"
                "    CALL(gLocalPopShow)\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "0x0063.*outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 11 (Round-20).
            # (a) SetPrepScreenMenuItem arg3 enforces 56px limit (InitText 7 tiles, src/prep_menuproc.c:599),
            # (b) StartCgText(0, 0, 20, 12, ...) & StartCgText(0, 0, 20, dynH, ...) fail closed on height,
            # (c) StartCgText(0, 0, 255, 4, ...) normalizes width 255 -> s8(-1) auto-size (224px + cg_auto_size),
            # (d) if (flag) str = GetStringFromIndex(1); else str = GetStringFromIndex(2); Text_DrawString(th, str);
            #     propagates single_line_system to BOTH 1 and 2 across the branch join,
            # (e) SetEventSlotC(0x10001) without Slot-C ops still applies native unsigned 16-bit narrowing -> 1,
            # (f) Native English CG & CG_MEASURE count unhandled 0x1C as raw '?' (26*6 + 6 = 162 > 160px)!
            src_b.write_text('#include "global.h"\n', encoding="ascii")
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void SetPrepScreenMenuItem(int idx, const void *fn, int col, int msg, int rtext);\n"
                "void StartCgText(int x, int y, int w, int h, int id, void *v, int p, ProcPtr pr);\n"
                "void ProbeR20(int flag, struct Text *th) {\n"
                "    const char *str;\n"
                "    SetPrepScreenMenuItem(0, 0, 0, 1, 2);\n"
                "    StartCgText(0, 0, 255, 4, 2, 0, -1, 0);\n"
                "    if (flag) { str = GetStringFromIndex(1); }\n"
                "    else { str = GetStringFromIndex(2); }\n"
                "    Text_DrawString(th, str);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r20 = validate_compiled_references(
                ctx, target_count=4, return_renderer_observations=True
            )
            self.assertEqual(robs_r20["direct_system_widths"].get(1), 56)
            self.assertEqual(robs_r20["direct_cg_widths"].get(2), 224)
            self.assertIn(2, robs_r20["direct_cg_auto_size"])
            self.assertIn(1, robs_r20["direct_single_line_system"])
            self.assertIn(2, robs_r20["direct_single_line_system"])

            # Explicit CG height 12 (12 // 2 == 6 >= 6 slots) fails closed!
            src_a.write_text(
                '#include "global.h"\n'
                "void StartCgText(int x, int y, int w, int h, int id, void *v, int p, ProcPtr pr);\n"
                "void BadCgH12(void) { StartCgText(0, 0, 20, 12, 1, 0, -1, 0); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, r"6-slot CgTextSt\.texts"):
                validate_compiled_references(ctx, target_count=3, return_renderer_observations=True)

            # Unresolved CG height with positive fixed width fails closed!
            src_a.write_text(
                '#include "global.h"\n'
                "void StartCgText(int x, int y, int w, int h, int id, void *v, int p, ProcPtr pr);\n"
                "void BadCgDynH(int dynH) { StartCgText(0, 0, 20, dynH, 1, 0, -1, 0); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved viewport width"):
                validate_compiled_references(ctx, target_count=3, return_renderer_observations=True)

            # SetEventSlotC(0x10001) narrows to unsigned 16-bit target 1 in BOTH admission & continuations!
            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "static void PickWide(struct EventEngineProc *proc) { (void)proc; SetEventSlotC(0x10001); }\n"
                "const EventScr gWideSlotC[] = {\n"
                "    ASMC(PickWide)\n"
                "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                "    TUTORIALTEXTBOXSTART\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    TEXTCONT\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            conts_w, _, robs_w = validate_compiled_references(
                ctx, target_count=3, return_renderer_observations=True
            )
            self.assertIn(1, conts_w)
            self.assertEqual({m.continuation_count for m in conts_w[1]}, {1})
            self.assertIn(1, robs_w["direct_box"])

            # Native English CG & CG_MEASURE count unhandled 0x1C as raw '?' (26*6 + 6 = 162 > 160px)!
            for cg_rend in (TextRenderer.CG, TextRenderer.CG_MEASURE):
                with self.assertRaisesRegex(TextWidthContractError, r"exceeding 160px"):
                    validate_payload_width(
                        b"A" * 26 + b"\x1c\x00",
                        metrics=WidthMetrics(
                            locale="en",
                            style="talk",
                            ascii_widths={c: 6 for c in range(0x20, 0x7F)},
                            cjk_widths={},
                            native_english=True,
                        ),
                        max_pixels=160,
                        source_name="native-cg-0x1c",
                        renderer=cg_rend,
                    )

            # 12 (Round-21).
            # (a) Proven non-Slot-C-writing ASMC preserves reaching Slot-C producer (`ASMC(Pick99); ASMC(Noop)`),
            #     and an unresolved Slot-C producer with empty bindings fails closed!
            # (b) ChoiceEntryInfo.msgid emits a single-line Talk-font TEXT requirement (src/scene.c:1573-1588).
            # (c) Shared-catalog English (locale="en", native_english=False) STILL validates System TEXT
            #     byte-wise (src/fontgrp.c:814-850), rejecting 40*'A' + 0x03 (246px > 240px)!
            # (d) Interior 0x1F validates glyph presence in native HelpBox and counts nonzero advance,
            #     while trailing 0x1F runs remain stripped matching SetMsgTerminator!
            src_b.write_text(
                '#include "global.h"\n#include "event.h"\n'
                "void NoopNoSlotC(struct EventEngineProc *proc) { (void)proc; }\n"
                "void DirectRawSlotC(struct EventEngineProc *proc) { (void)proc; gEventSlots[0xC] = 99; }\n",
                encoding="ascii",
            )
            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern void NoopNoSlotC(struct EventEngineProc *proc);\n"
                "static void Pick99(struct EventEngineProc *proc) { (void)proc; SetEventSlotC(99); }\n"
                "const EventScr gPreserveSlotC[] = {\n"
                "    ASMC(Pick99)\n"
                "    ASMC(NoopNoSlotC)\n"
                "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "0x0063.*outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern void DirectRawSlotC(struct EventEngineProc *proc);\n"
                "const EventScr gUnresDirectSlotC[] = {\n"
                "    ASMC(DirectRawSlotC)\n"
                "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, r"writes gEventSlots\[0xC\] directly"):
                validate_compiled_references(ctx, target_count=3)

            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern void UncompiledExtSlotC(struct EventEngineProc *proc);\n"
                "const EventScr gUncompExtSlotC[] = {\n"
                "    ASMC(UncompiledExtSlotC)\n"
                "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "no resolvable SetEventSlotC producer"):
                validate_compiled_references(ctx, target_count=3)

            # (b) ChoiceEntryInfo.msgid -> Talk-font single-line TEXT requirement!
            src_b.write_text('#include "global.h"\n', encoding="ascii")
            src_a.write_text(
                '#include "global.h"\n#include "scene.h"\n'
                "const struct ChoiceEntryInfo gTestChoice[2] = { { 1, 0 }, { 2, 0 } };\n",
                encoding="ascii",
            )
            _, _, robs_ch = validate_compiled_references(
                ctx, target_count=3, return_renderer_observations=True
            )
            self.assertIn(1, robs_ch["direct_talk_single_line"])
            self.assertIn(2, robs_ch["direct_talk_single_line"])
            ch_reqs, _ = classify_targets(
                ROOT,
                target_count=3,
                registry=registry,
                compiled_models={},
                compiled_direct_system={},
                compiled_direct_talk={},
                compiled_direct_talk_single_line=robs_ch["direct_talk_single_line"],
                compiled_direct_box={},
                compiled_direct_helpbox={},
                compiled_direct_cg={},
                compiled_direct_cg_widths={},
                compiled_direct_subtitle={},
                compiled_ending_targets=(),
                compiled_helpbox_max_lines={},
                fixed_label_ids=(),
                description_target_ids=(),
            )
            self.assertTrue(
                any(r.renderer == TextRenderer.TEXT and r.style == "talk" and r.max_lines == 1 for r in ch_reqs[1])
            )

            # (c) Shared-catalog English (native_english=False) STILL validates System TEXT byte-wise!
            shared_en_sys = WidthMetrics(
                locale="en",
                style="system",
                ascii_widths={c: 6 for c in range(0x20, 0x7F)},
                cjk_widths={},
                native_english=False,
            )
            with self.assertRaisesRegex(TextWidthContractError, r"exceeding 240px"):
                validate_payload_width(
                    b"A" * 40 + b"\x03\x00",
                    metrics=shared_en_sys,
                    max_pixels=240,
                    source_name="shared-en-sys-ctrl",
                    renderer=TextRenderer.TEXT,
                )

            # (d) Interior 0x1F checks glyph presence & counts nonzero advance in native HelpBox,
            #     while trailing 0x1F runs are stripped cleanly!
            hb_no_1f = WidthMetrics(
                locale="en",
                style="talk",
                ascii_widths={c: 6 for c in range(0x20, 0x7F)},
                cjk_widths={},
                native_english=True,
            )
            with self.assertRaisesRegex(TextWidthContractError, r"interior 0x1F glyph is missing"):
                validate_payload_width(
                    b"A\x1fB\x00",
                    metrics=hb_no_1f,
                    max_pixels=192,
                    source_name="hb-interior-1f-missing",
                    renderer=TextRenderer.HELPBOX,
                )
            # Trailing 0x1F is stripped by SetMsgTerminator even when glyph 0x1F is absent!
            validate_payload_width(
                b"AB\x1f\x1f\x00",
                metrics=hb_no_1f,
                max_pixels=192,
                source_name="hb-trailing-1f-ok",
                renderer=TextRenderer.HELPBOX,
            )
            hb_wide_1f = WidthMetrics(
                locale="en",
                style="talk",
                ascii_widths={**{c: 6 for c in range(0x20, 0x7F)}, 0x1F: 8},
                cjk_widths={},
                native_english=True,
            )
            with self.assertRaisesRegex(TextWidthContractError, r"exceeding 192px"):
                validate_payload_width(
                    b"A" * 31 + b"\x1fB\x00",  # 31*6=186 + 8 + 6 = 200 > 192px!
                    metrics=hb_wide_1f,
                    max_pixels=192,
                    source_name="hb-interior-1f-width",
                    renderer=TextRenderer.HELPBOX,
                )

            # 13 (Round-22).
            # (a) Callback mixing SetEventSlotC(1) + raw `gEventSlots[12] = 99` fails closed!
            # (b) Uncalled sibling `OtherSetter { SetEventSlotC(1); }` is NOT substituted for
            #     a callback with no reachable SetEventSlotC call (while StartMenu(&MenuDef)
            #     still resolves MenuItemDef callbacks via ELF relocations!).
            # (c) Shared-catalog English fixed-width label `A\u3000B` (E3 80 80) fails byte-wise
            #     GetStringTextLenASCII check when native_english=False!
            # (d) Shared-catalog English System TEXT measures U+3000 as 3 fallback '?' bytes
            #     (44 * 5px + 3 * 8px = 244px > 240px)!
            src_b.write_text(
                '#include "global.h"\n#include "event.h"\n'
                "void UncalledSibling(void) { SetEventSlotC(1); }\n"
                "void MixedRawSlotC(struct EventEngineProc *proc) {\n"
                "    (void)proc;\n"
                "    SetEventSlotC(1);\n"
                "    gEventSlots[12] = 99;\n"
                "}\n"
                "void OnlyRawSlotC(struct EventEngineProc *proc) {\n"
                "    (void)proc;\n"
                "    gEventSlots[12] = 99;\n"
                "}\n",
                encoding="ascii",
            )
            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern void MixedRawSlotC(struct EventEngineProc *proc);\n"
                "const EventScr gMixedRaw[] = {\n"
                "    ASMC(MixedRawSlotC)\n"
                "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, r"writes gEventSlots\[0xC\] directly"):
                validate_compiled_references(ctx, target_count=3)

            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern void OnlyRawSlotC(struct EventEngineProc *proc);\n"
                "const EventScr gOnlyRawWithSibling[] = {\n"
                "    ASMC(OnlyRawSlotC)\n"
                "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, r"writes gEventSlots\[0xC\] directly"):
                validate_compiled_references(ctx, target_count=3)

            # StartMenu(&MenuDef) still resolves MenuItemDef.onSelected -> SetEventSlotC via ELF relocs!
            src_b.write_text('#include "global.h"\n', encoding="ascii")
            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n'
                '#include "EAstdlib.h"\n#include "uimenu.h"\n'
                "static u8 MenuChoiceBad(struct MenuProc *m, struct MenuItemProc *i) {\n"
                "    (void)m; (void)i; SetEventSlotC(99); return 0;\n"
                "}\n"
                "static const struct MenuItemDef sRouteItems[] = {\n"
                "    { .nameMsgId = 1, .onSelected = MenuChoiceBad },\n"
                "    { 0 }\n"
                "};\n"
                "static const struct MenuDef sRouteMenu = { .menuItems = sRouteItems };\n"
                "void CallTestMenu(ProcPtr proc) { StartMenu(&sRouteMenu, proc); }\n"
                "const EventScr gMenuSlotC[] = {\n"
                "    ASMC(CallTestMenu)\n"
                "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "0x0063.*outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # (c) Shared-catalog English fixed-width label `A\u3000B` (E3 80 80) fails byte-wise check!
            with tempfile.TemporaryDirectory(prefix="pr531-r22-fw-") as fw22:
                ap22 = Path(fw22) / "aliases.json"
                ap22.write_text(
                    json.dumps({
                        "kind": "fe8u-fixed-width-display-aliases",
                        "schema_version": 1,
                        "policy": {
                            "aliases_are_surface_specific": True,
                            "canonical_catalog_payloads_unchanged": True,
                            "every_canonical_overflow_requires_alias": True,
                            "non_overflow_aliases_forbidden": True,
                        },
                        "aliases": {
                            "ja": {"character_name_40": {}, "class_name_64": {}, "item_name_56": {}},
                            "zh-Hans": {"character_name_40": {}, "class_name_64": {}, "item_name_56": {}},
                        },
                    }),
                    encoding="ascii",
                )
                # Shared-UTF-8 English consumes U+3000 atomically as a 16px space in GetStringTextLenASCII
                # (src/fontgrp.c:1230-1241 under FE8_TEXT_UTF8_ENABLED), while other non-ASCII bytes still fail!
                fw_u3000 = build_fixed_width_label_metrics(
                    ROOT,
                    aliases_path=ap22,
                    localized_payloads={"en": {1: "A\u3000B\x00".encode("utf-8")}},
                    fallback_payloads={1: "A\u3000B\x00".encode("utf-8")},
                    compiled_surface_targets={
                        "character_name_40": frozenset((1,)),
                        "class_name_64": frozenset(),
                        "item_name_56": frozenset(),
                    },
                    font_metrics=synth_metrics,
                    native_english=False,
                )
                self.assertEqual(
                    fw_u3000["locales"]["en"]["surfaces"]["character_name_40"]["records"][0]["canonical_width"],
                    28,  # A=6 + U+3000=16 + B=6
                )
                with self.assertRaisesRegex(FixedWidthLabelError, r"raw byte 0xC3 has no glyph"):
                    build_fixed_width_label_metrics(
                        ROOT,
                        aliases_path=ap22,
                        localized_payloads={"en": {1: "A\u00e9B\x00".encode("utf-8")}},
                        fallback_payloads={1: "A\u00e9B\x00".encode("utf-8")},
                        compiled_surface_targets={
                            "character_name_40": frozenset((1,)),
                            "class_name_64": frozenset(),
                            "item_name_56": frozenset(),
                        },
                        font_metrics=synth_metrics,
                        native_english=False,
                    )

            # (d) Shared-catalog English System TEXT measures U+3000 (E3 80 80) atomically as 16px!
            # A=5px, '?'=8px -> 44*5 + 16 = 236px <= 240px (PASS), 45*5 + 16 = 241px > 240px (FAIL);
            # strict ASCII check also accepts U+3000 atomically while still rejecting other non-ASCII bytes!
            shared_en_5_8 = WidthMetrics(
                locale="en",
                style="system",
                ascii_widths={**{c: 5 for c in range(0x20, 0x7F)}, 0x3F: 8},
                cjk_widths={},
                native_english=False,
            )
            st_u3000 = validate_payload_width(
                ("A" * 44 + "\u3000\x00").encode("utf-8"),
                metrics=shared_en_5_8,
                max_pixels=240,
                source_name="shared-en-u3000-atomic",
                renderer=TextRenderer.TEXT,
                strict_ascii_glyphs=True,
            )
            self.assertEqual(st_u3000["max_line_width"], 236)
            with self.assertRaisesRegex(TextWidthContractError, r"241px.*exceeding 240px"):
                validate_payload_width(
                    ("A" * 45 + "\u3000\x00").encode("utf-8"),
                    metrics=shared_en_5_8,
                    max_pixels=240,
                    source_name="shared-en-u3000-over",
                    renderer=TextRenderer.TEXT,
                )
            with self.assertRaisesRegex(TextWidthContractError, r"byte 0xC3 has no glyph"):
                validate_payload_width(
                    "A\u00e9B\x00".encode("utf-8"),
                    metrics=shared_en_5_8,
                    max_pixels=240,
                    source_name="shared-en-other-nonascii-strict",
                    renderer=TextRenderer.TEXT,
                    strict_ascii_glyphs=True,
                )

            # 14 (Round-23).
            # (a) Indirect/aliased gEventSlots writes (`gEventSlots[idx] = 99` / `u32 *s = gEventSlots;`)
            #     are detected as both queue-mutating and raw-Slot-C-mutating!
            # (b) Conditional second ASMC (`ASMC(Pick99); ASMC(MaybePick1)`) preserves prior
            #     producer Pick99 alongside MaybePick1 so dangling 99 is caught!
            # (c) Fixed StartCgText(..., 40, 4, ...) exceeding 30-tile/240px viewport fails closed!
            # (d) Active EndingTitleEnt/CharacterEndingEnt rows with message ID 0 (pid/type != 0)
            #     are retained while `{ 0, 0 }` table terminators are excluded!
            # (e) ChoiceEntryInfo.msgid == 0 is retained as a single-line Talk-font label!
            src_b.write_text(
                '#include "global.h"\n#include "event.h"\n'
                "static int gDynSlotIdx;\n"
                "void IndexedSlotWrite(struct EventEngineProc *proc) { (void)proc; gEventSlots[gDynSlotIdx] = 99; }\n"
                "void AliasSlotWrite(struct EventEngineProc *proc) { (void)proc; u32 *s = gEventSlots; s[12] = 99; }\n"
                "void MaybePick1(struct EventEngineProc *proc) { (void)proc; if (gDynSlotIdx) SetEventSlotC(1); }\n",
                encoding="ascii",
            )
            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern void IndexedSlotWrite(struct EventEngineProc *proc);\n"
                "const EventScr gIdxSlotQueue[] = {\n"
                "    SVAL(EVT_SLOT_1, 1)\n"
                "    SAVETOQUEUE\n"
                "    ASMC(IndexedSlotWrite)\n"
                "    SDEQUEUE(EVT_SLOT_2)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unreconstructable queue mutation"):
                validate_compiled_references(ctx, target_count=3)

            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern void AliasSlotWrite(struct EventEngineProc *proc);\n"
                "const EventScr gAliasSlotC[] = {\n"
                "    ASMC(AliasSlotWrite)\n"
                "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, r"writes gEventSlots\[0xC\] directly"):
                validate_compiled_references(ctx, target_count=3)

            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern void MaybePick1(struct EventEngineProc *proc);\n"
                "static void Pick99First(struct EventEngineProc *proc) { (void)proc; SetEventSlotC(99); }\n"
                "const EventScr gCondSecondAsmc[] = {\n"
                "    ASMC(Pick99First)\n"
                "    ASMC(MaybePick1)\n"
                "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "0x0063.*outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # (c) StartCgText(..., 40, 4, ...) fails closed (> 30 tiles / 240px)!
            src_b.write_text('#include "global.h"\n', encoding="ascii")
            src_a.write_text(
                '#include "global.h"\n'
                "void StartCgText(int x, int y, int w, int h, int id, void *v, int p, ProcPtr pr);\n"
                "void OversizedCg(void) { StartCgText(0, 0, 40, 4, 1, 0, -1, 0); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, r"30-tile/240px"):
                validate_compiled_references(ctx, target_count=3, return_renderer_observations=True)

            # (d) & (e) Active EndingTitleEnt/CharacterEndingEnt & ChoiceEntryInfo with ID 0 retained!
            src_a.write_text(
                '#include "global.h"\n#include "ending_details.h"\n#include "scene.h"\n'
                "const struct EndingTitleEnt gEndTitles[] = { { .pid = 1, .titleTextId = 0 }, { 0, 0 } };\n"
                "const struct CharacterEndingEnt gEndBodies[] = { { .type = 1, .pidA = 1, .textId = 0 }, { 0 } };\n"
                "const struct ChoiceEntryInfo gChoiceZero[2] = { { 0, 0 }, { 1, 0 } };\n",
                encoding="ascii",
            )
            _, _, robs_zero = validate_compiled_references(
                ctx, target_count=3, return_renderer_observations=True
            )
            self.assertIn(0, robs_zero["ending_title_targets"])
            self.assertIn(0, robs_zero["ending_body_targets"])
            self.assertIn(0, robs_zero["direct_talk_single_line"])
            # Negative control: terminator-only ending tables do NOT retain ID 0!
            src_a.write_text(
                '#include "global.h"\n#include "ending_details.h"\n'
                "const struct EndingTitleEnt gEndTitleTermOnly[] = { { 0, 0 } };\n"
                "const struct CharacterEndingEnt gEndBodyTermOnly[] = { { 0, 0, 0, 0 } };\n",
                encoding="ascii",
            )
            _, _, robs_term = validate_compiled_references(
                ctx, target_count=3, return_renderer_observations=True
            )
            self.assertNotIn(0, robs_term["ending_title_targets"])
            self.assertNotIn(0, robs_term["ending_body_targets"])

            # 22 (Round-24):
            # (a) Local static conditional ASMC must NOT inherit another unit's global
            #     unconditional setter of the same name (4922643181)!
            src_b.write_text(
                '#include "global.h"\n#include "event.h"\n'
                "void SameNameCb(struct EventEngineProc *proc) { (void)proc; SetEventSlotC(1); }\n",
                encoding="ascii",
            )
            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "static int gCondFlag;\n"
                "static void Pick99First(struct EventEngineProc *proc) { (void)proc; SetEventSlotC(99); }\n"
                "static void SameNameCb(struct EventEngineProc *proc) {\n"
                "    (void)proc;\n"
                "    if (gCondFlag)\n"
                "        SetEventSlotC(1);\n"
                "}\n"
                "const EventScr gLocalStaticShadowsGlobal[] = {\n"
                "    ASMC(Pick99First)\n"
                "    ASMC(SameNameCb)\n"
                "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "0x0063.*outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # (b) Pure rvalue read `unsigned x = gEventSlots[12];` must NOT classify an ASMC
            #     as raw Slot-C mutating (4922643276)!
            src_b.write_text(
                '#include "global.h"\n#include "event.h"\n'
                "unsigned gObservedSlotC;\n"
                "void ReadOnlySlotC(struct EventEngineProc *proc) {\n"
                "    (void)proc;\n"
                "    gObservedSlotC = gEventSlots[12];\n"
                "}\n",
                encoding="ascii",
            )
            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern void ReadOnlySlotC(struct EventEngineProc *proc);\n"
                "static void Set1(struct EventEngineProc *proc) { (void)proc; SetEventSlotC(1); }\n"
                "const EventScr gReadOnlyPreservesProducer[] = {\n"
                "    ASMC(Set1)\n"
                "    ASMC(ReadOnlySlotC)\n"
                "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                "    TUTORIALTEXTBOXSTART\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            conts_ro, _ = validate_compiled_references(ctx, target_count=3)
            self.assertIn(1, conts_ro)
            self.assertEqual({m.text_mode for m in conts_ro[1]}, {EventTextMode.TUTORIAL_BOX})

            # (c) build_event_continuation_models ignores comments containing TEXTSTART / labels (4922643315)!
            from scripts.localization.game_catalog.control_streams import (
                build_event_continuation_models,
            )
            evt_dir = Path(tmp) / "comment_events"
            evt_dir.mkdir(exist_ok=True)
            (evt_dir / "comment_case.h").write_text(
                "CONST_DATA EventListScr EventScr_CommentMode[] = {\n"
                "    TUTORIALTEXTBOXSTART\n"
                "    // TEXTSTART in comment must not reset active_mode to TALK\n"
                "    /* LABEL(9) inside block comment */\n"
                "    TEXTSHOW(0x0001)\n"
                "    TEXTEND\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            comment_models = build_event_continuation_models(evt_dir)
            self.assertIn(1, comment_models)
            self.assertEqual(
                {m.text_mode for m in comment_models[1]},
                {EventTextMode.TUTORIAL_BOX},
            )

            # (d) Centered English CG [SetName] and ending title reject missing System-font bytes
            #     because GetStringTextCenteredPos -> GetStringTextLenASCII has NO '?' fallback (4922643240)!
            sparse_en_metrics = {
                "ascii": {
                    "system": {c: 6 for c in range(0x20, 0x7F) if c != 0x7E},
                    "talk": {c: 6 for c in range(0x20, 0x7F)},
                },
            }
            # CG [SetName] containing missing byte 0x7E ('~') must FAIL even though width <= 48px!
            with self.assertRaisesRegex(TextWidthContractError, r"0x7E.*GetStringTextLenASCII"):
                apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=(b"\x00", b"\x80\x23A~B\x01Hello\x00"),
                    registry=registry,
                    compiled_models={},
                    compiled_direct_system={},
                    compiled_direct_talk={},
                    compiled_direct_box={},
                    compiled_direct_helpbox={},
                    compiled_direct_cg={1: ("direct StartCgText test",)},
                    compiled_direct_cg_widths={1: 192},
                    compiled_direct_subtitle={},
                    compiled_ending_targets=(),
                    compiled_ending_title_targets=(),
                    compiled_ending_body_targets=(),
                    compiled_helpbox_max_lines={},
                    fixed_label_ids=(),
                    description_target_ids=(),
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=sparse_en_metrics,
                    rewrite=False,
                    native_english=True,
                )
            # Ending title containing missing byte 0x7E ('~') must FAIL even though width <= 120px!
            with self.assertRaisesRegex(TextWidthContractError, r"0x7E.*GetStringTextLenASCII"):
                apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=(b"\x00", b"Eirika~Title\x00"),
                    registry=registry,
                    compiled_models={},
                    compiled_direct_system={},
                    compiled_direct_talk={},
                    compiled_direct_box={},
                    compiled_direct_helpbox={},
                    compiled_direct_cg={},
                    compiled_direct_cg_widths={},
                    compiled_direct_subtitle={},
                    compiled_ending_targets=(),
                    compiled_ending_title_targets=(1,),
                    compiled_ending_body_targets=(),
                    compiled_helpbox_max_lines={},
                    fixed_label_ids=(),
                    description_target_ids=(),
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=sparse_en_metrics,
                    rewrite=False,
                    native_english=True,
                )

            # 23 (Round-25):
            # (a) Trailing [.] (0x1F) before [X] (0x00) in an English ending title is trimmed
            #     by SetMsgTerminator before ending_details.c measures it (4922900268) — must PASS!
            apply_width_contract(
                repo_root=ROOT,
                locale="en",
                target_payloads=(b"\x00", b"Hero\x1f\x00"),
                registry=registry,
                compiled_models={},
                compiled_direct_system={},
                compiled_direct_talk={},
                compiled_direct_box={},
                compiled_direct_helpbox={},
                compiled_direct_cg={},
                compiled_direct_cg_widths={},
                compiled_direct_subtitle={},
                compiled_ending_targets=(),
                compiled_ending_title_targets=(1,),
                compiled_ending_body_targets=(),
                compiled_helpbox_max_lines={},
                fixed_label_ids=(),
                description_target_ids=(),
                character_name_targets=(),
                item_name_targets=(),
                font_metrics=sparse_en_metrics,
                rewrite=False,
                native_english=True,
            )

            # (b) Slot-C callback calling an unresolved external function fails closed (4922900229)!
            src_b.write_text('#include "global.h"\n', encoding="ascii")
            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern void UnresolvedSlotCHelper(void);\n"
                "static void PartialSlotCCb(struct EventEngineProc *proc) {\n"
                "    (void)proc;\n"
                "    SetEventSlotC(1);\n"
                "    UnresolvedSlotCHelper();\n"
                "}\n"
                "const EventScr gUnresolvedHelperEvt[] = {\n"
                "    ASMC(PartialSlotCCb)\n"
                "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, r"unresolved external function UnresolvedSlotCHelper"):
                validate_compiled_references(ctx, target_count=3)

            # (c) Slot-C callback performing an indirect call (`(*gSlotCHook)()` or `ops->hook()`)
            #     fails closed (4922900229)!
            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "struct HookOps { void (*hook)(void); };\n"
                "extern struct HookOps *gHookOps;\n"
                "static void IndirectSlotCCb(struct EventEngineProc *proc) {\n"
                "    (void)proc;\n"
                "    SetEventSlotC(1);\n"
                "    gHookOps->hook();\n"
                "}\n"
                "const EventScr gIndirectHookEvt[] = {\n"
                "    ASMC(IndirectSlotCCb)\n"
                "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, r"indirect call.*EVT_SLOT_C"):
                validate_compiled_references(ctx, target_count=3)

            # 24 (Round-26):
            # (a) Cross-unit CALL executes unit B's static PickMsg (99), NOT root unit A's
            #     unrelated static PickMsg (1) (4923079816)!
            src_b.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "static void PickMsg(struct EventEngineProc *proc) { (void)proc; SetEventSlotC(99); }\n"
                "const EventScr gUnitBPickHelper[] = {\n"
                "    ASMC(PickMsg)\n"
                "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern const EventScr gUnitBPickHelper[];\n"
                "static void PickMsg(struct EventEngineProc *proc) { (void)proc; SetEventSlotC(1); }\n"
                "void KeepPickMsgA(struct EventEngineProc *proc) { PickMsg(proc); }\n"
                "const EventScr gRootCallsUnitB[] = {\n"
                "    CALL(gUnitBPickHelper)\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "0x0063.*outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # (b) Binary `&` and logical `&&` reads of gEventSlots[12] are NOT raw Slot-C writes (4923079858)!
            src_b.write_text(
                '#include "global.h"\n#include "event.h"\n'
                "unsigned gAmpFlag, gAmpMask, gAmpOut;\n"
                "void ReadAmpSlotC(struct EventEngineProc *proc) {\n"
                "    (void)proc;\n"
                "    if (gAmpFlag && gEventSlots[12])\n"
                "        gAmpOut = gAmpMask & gEventSlots[12];\n"
                "}\n",
                encoding="ascii",
            )
            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern void ReadAmpSlotC(struct EventEngineProc *proc);\n"
                "static void Set1Amp(struct EventEngineProc *proc) { (void)proc; SetEventSlotC(1); }\n"
                "const EventScr gAmpReadPreserves[] = {\n"
                "    ASMC(Set1Amp)\n"
                "    ASMC(ReadAmpSlotC)\n"
                "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                "    TUTORIALTEXTBOXSTART\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            conts_amp, _ = validate_compiled_references(ctx, target_count=3)
            self.assertIn(1, conts_amp)
            self.assertEqual({m.text_mode for m in conts_amp[1]}, {EventTextMode.TUTORIAL_BOX})

            # (c) Zero Slot-C callback result at TEXTSHOW(0xFFFF) is a no-op preserving active
            #     message 1 and its following TEXTCONT (4923079894)!
            src_b.write_text('#include "global.h"\n', encoding="ascii")
            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "static void PickZeroMsg(struct EventEngineProc *proc) { (void)proc; SetEventSlotC(0); }\n"
                "const EventScr gZeroSlotCNoOp[] = {\n"
                "    TEXTSHOW(1)\n"
                "    ASMC(PickZeroMsg)\n"
                "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    TEXTCONT\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            conts_z, _ = validate_compiled_references(ctx, target_count=3)
            self.assertIn(1, conts_z)
            self.assertEqual({m.continuation_count for m in conts_z[1]}, {1})
            self.assertNotIn(0, conts_z)

            # 25 (Round-28):
            # (a) SubtitleHelpProc bounds: >399px (>13 sprites in PutSubtitleHelpText) and
            #     >416px (3rd text entry in InitSubtitleHelpText) fail closed (4923224443),
            #     while <=399px passes without inserting generated newlines!
            sub_ok_payload = b"W" * 66 + b"\x00"   # 66 * 6 = 396px -> textCount = 13, line = 1 -> OK
            sub_lut_over = b"W" * 67 + b"\x00"     # 67 * 6 = 402px -> textCount = 14 (>13) -> FAIL
            sub_slot_over = b"W" * 70 + b"\x00"    # 70 * 6 = 420px -> line = 2 (>=2) -> FAIL
            en_sub_metrics = WidthMetrics(
                locale="en",
                style="talk",
                ascii_widths={c: 6 for c in range(0x20, 0x7F)},
                cjk_widths={},
                native_english=True,
            )
            validate_payload_width(
                sub_ok_payload,
                metrics=en_sub_metrics,
                max_pixels=None,
                source_name="subtitle-ok-396px",
                renderer=TextRenderer.SUBTITLE,
            )
            with self.assertRaisesRegex(TextWidthContractError, r"13-entry PutSubtitleHelpText lut"):
                validate_payload_width(
                    sub_lut_over,
                    metrics=en_sub_metrics,
                    max_pixels=None,
                    source_name="subtitle-lut-over",
                    renderer=TextRenderer.SUBTITLE,
                )
            with self.assertRaisesRegex(TextWidthContractError, r"2-entry SubtitleHelpProc\.text capacity"):
                validate_payload_width(
                    sub_slot_over,
                    metrics=en_sub_metrics,
                    max_pixels=None,
                    source_name="subtitle-slot-over",
                    renderer=TextRenderer.SUBTITLE,
                )

            # (b) ASMC calling CpuSet on unrelated buffers preserves event queue across SDEQUEUE (4923224493),
            #     while CpuSet touching gEventSlotQueue still fails closed!
            src_b.write_text(
                '#include "global.h"\n#include "event.h"\n'
                "extern void CpuSet(const void *src, void *dst, u32 mode);\n"
                "static u16 gScratchA[4], gScratchB[4];\n"
                "void CopyUnrelatedViaCpuSet(struct EventEngineProc *proc) {\n"
                "    (void)proc;\n"
                "    CpuSet(gScratchA, gScratchB, 4);\n"
                "}\n"
                "void CopyQueueViaCpuSet(struct EventEngineProc *proc) {\n"
                "    (void)proc;\n"
                "    CpuSet(gScratchA, gEventSlotQueue, 4);\n"
                "}\n",
                encoding="ascii",
            )
            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern void CopyUnrelatedViaCpuSet(struct EventEngineProc *proc);\n"
                "const EventScr gCpuSetQueueOk[] = {\n"
                "    SVAL(EVT_SLOT_1, 1)\n"
                "    SAVETOQUEUE\n"
                "    ASMC(CopyUnrelatedViaCpuSet)\n"
                "    SDEQUEUE(EVT_SLOT_2)\n"
                "    TUTORIALTEXTBOXSTART\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            conts_cpu, _ = validate_compiled_references(ctx, target_count=3)
            self.assertIn(1, conts_cpu)
            self.assertEqual({m.text_mode for m in conts_cpu[1]}, {EventTextMode.TUTORIAL_BOX})

            src_a.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern void CopyQueueViaCpuSet(struct EventEngineProc *proc);\n"
                "const EventScr gCpuSetQueueBad[] = {\n"
                "    SVAL(EVT_SLOT_1, 1)\n"
                "    SAVETOQUEUE\n"
                "    ASMC(CopyQueueViaCpuSet)\n"
                "    SDEQUEUE(EVT_SLOT_2)\n"
                "    TUTORIALTEXTBOXSTART\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unreconstructable queue mutation"):
                validate_compiled_references(ctx, target_count=3)

            # (c) Cross-locale [Tact] replacement requires enabled Japanese grid glyphs (e.g. U+3042 'あ')
            #     in Chinese Talk atlas when both ja and zh-Hans are enabled (4923224530)!
            from scripts.localization.game_locales.width_contract import (
                _tactician_grid_scalars,
                compute_substitution_bounds,
            )
            zh_only_grid = _tactician_grid_scalars(ROOT, "zh-Hans", enabled_locales=("zh-Hans",))
            zh_both_grid = _tactician_grid_scalars(ROOT, "zh-Hans", enabled_locales=("ja", "zh-Hans"))
            self.assertNotIn(0x3042, zh_only_grid)
            self.assertIn(0x3042, zh_both_grid)
            # Own-locale tactician glyph absence must fail loudly.
            zh_missing_own_metrics = WidthMetrics(
                locale="zh-Hans",
                style="talk",
                ascii_widths={c: 6 for c in range(0x20, 0x7F)},
                cjk_widths={cp: 12 for cp in zh_both_grid if cp != 0x4E2A},
                native_english=False,
            )
            bounds_missing_own = compute_substitution_bounds(
                ROOT, metrics=zh_missing_own_metrics, enabled_locales=("zh-Hans",)
            )
            with self.assertRaisesRegex(TextWidthContractError, r"\[Tact\] replacement.*U\+4E2A"):
                validate_payload_width(
                    b"\x80\x20\x00",
                    metrics=zh_missing_own_metrics,
                    max_pixels=240,
                    source_name="tact-zh-missing-own",
                    renderer=TextRenderer.TALK,
                    substitution_bounds=bounds_missing_own,
                )
            # Cross-locale CJK glyph present in font widens tact_px; absent cross-locale
            # glyph falls back to '?' width (matching src/fontgrp.c:Text_DrawLocalizedScalar).
            zh_wide_kana_metrics = WidthMetrics(
                locale="zh-Hans",
                style="talk",
                ascii_widths={c: 4 for c in range(0x20, 0x7F)},
                cjk_widths={cp: (16 if cp == 0x3042 else 8) for cp in zh_both_grid},
                native_english=False,
            )
            bounds_zh_only = compute_substitution_bounds(
                ROOT, metrics=zh_wide_kana_metrics, enabled_locales=("zh-Hans",)
            )
            bounds_zh_ja = compute_substitution_bounds(
                ROOT, metrics=zh_wide_kana_metrics, enabled_locales=("ja", "zh-Hans")
            )
            self.assertGreater(bounds_zh_ja.tact_px, bounds_zh_only.tact_px)
            zh_absent_kana_wide_q = WidthMetrics(
                locale="zh-Hans",
                style="talk",
                ascii_widths={c: (15 if c == 0x3F else 4) for c in range(0x20, 0x7F)},
                cjk_widths={cp: 8 for cp in zh_only_grid},
                native_english=False,
            )
            bounds_zh_ja_fallback = compute_substitution_bounds(
                ROOT, metrics=zh_absent_kana_wide_q, enabled_locales=("ja", "zh-Hans")
            )
            # 3-byte absent kana falls back to '?' (15px) vs own 8px -> 3*15 + 1*4 = 49px.
            self.assertGreaterEqual(bounds_zh_ja_fallback.tact_px, 45)
            validate_payload_width(
                b"\x80\x20\x00",
                metrics=zh_absent_kana_wide_q,
                max_pixels=240,
                source_name="tact-zh-ja-fallback",
                renderer=TextRenderer.TALK,
                substitution_bounds=bounds_zh_ja_fallback,
            )

            # 26 (Round-30):
            # (a) ParsePrepMenuDescTexts & StartPrepMenuDesc enforce 112px x 5-row limits (4923457932)!
            src_b.write_text('#include "global.h"\n', encoding="ascii")
            src_a.write_text(
                '#include "global.h"\n'
                "void ParsePrepMenuDescTexts(int msg);\n"
                "void StartPrepMenuDesc(int msg, ProcPtr parent);\n"
                "void CallPrepDesc(void) { ParsePrepMenuDescTexts(1); StartPrepMenuDesc(2, 0); }\n",
                encoding="ascii",
            )
            _, _, robs_prep = validate_compiled_references(
                ctx, target_count=3, return_renderer_observations=True
            )
            self.assertEqual(robs_prep["direct_system_widths"].get(1), 112)
            self.assertEqual(robs_prep["direct_system_widths"].get(2), 112)
            self.assertEqual(robs_prep["direct_system_max_lines"].get(1), 5)
            self.assertEqual(robs_prep["direct_system_max_lines"].get(2), 5)
            with self.assertRaisesRegex(TextWidthContractError, r"exceeding 112px"):
                apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=(b"\x00", b"W" * 20 + b"\x00", b"OK\x00"),  # 120px > 112px
                    registry=registry,
                    compiled_models={},
                    compiled_direct_system=robs_prep["direct_system"],
                    compiled_direct_system_widths=robs_prep["direct_system_widths"],
                    compiled_direct_system_max_lines=robs_prep["direct_system_max_lines"],
                    compiled_direct_single_line_system=robs_prep["direct_single_line_system"],
                    compiled_direct_talk={},
                    compiled_direct_box={},
                    compiled_direct_helpbox={},
                    compiled_direct_cg={},
                    compiled_direct_cg_widths={},
                    compiled_direct_subtitle={},
                    compiled_ending_targets=(),
                    compiled_ending_title_targets=(),
                    compiled_ending_body_targets=(),
                    compiled_helpbox_max_lines={},
                    fixed_label_ids=(),
                    description_target_ids=(),
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=synth_metrics,
                    rewrite=False,
                    native_english=True,
                )
            with self.assertRaisesRegex(TextWidthContractError, r"exceeding 5-row capacity"):
                apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=(b"\x00", b"A\x01B\x01C\x01D\x01E\x01F\x00", b"OK\x00"),  # 6 rows > 5
                    registry=registry,
                    compiled_models={},
                    compiled_direct_system=robs_prep["direct_system"],
                    compiled_direct_system_widths=robs_prep["direct_system_widths"],
                    compiled_direct_system_max_lines=robs_prep["direct_system_max_lines"],
                    compiled_direct_single_line_system=robs_prep["direct_single_line_system"],
                    compiled_direct_talk={},
                    compiled_direct_box={},
                    compiled_direct_helpbox={},
                    compiled_direct_cg={},
                    compiled_direct_cg_widths={},
                    compiled_direct_subtitle={},
                    compiled_ending_targets=(),
                    compiled_ending_title_targets=(),
                    compiled_ending_body_targets=(),
                    compiled_helpbox_max_lines={},
                    fixed_label_ids=(),
                    description_target_ids=(),
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=synth_metrics,
                    rewrite=False,
                    native_english=True,
                )

            # (b) SaveMenuDrawSubSelBoxExt enforces 44px on selection label and 36px on Cancel (4923457968)!
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "extern struct Text gSaveMenuSubBoxText;\n"
                "void SaveMenuDrawSubSelBoxExt(int msgId, bool draw_en) {\n"
                "    (void)draw_en;\n"
                "    Text_DrawString(&gSaveMenuSubBoxText, GetStringFromIndex(msgId));\n"
                "    Text_DrawString(&gSaveMenuSubBoxText, GetStringFromIndex(2));\n"
                "}\n"
                "void CallSaveSubBox(void) { SaveMenuDrawSubSelBoxExt(1, 1); }\n",
                encoding="ascii",
            )
            _, _, robs_save = validate_compiled_references(
                ctx, target_count=3, return_renderer_observations=True
            )
            self.assertEqual(robs_save["direct_system_widths"].get(1), 44)
            self.assertEqual(robs_save["direct_system_widths"].get(2), 36)

            # (c) Multiline SUBTITLE (`A[NL]B[X]`) fails closed while trailing `[NL][X]` passes (4923458077)!
            validate_payload_width(
                b"Hello\x01\x00",
                metrics=en_sub_metrics,
                max_pixels=None,
                source_name="subtitle-trailing-nl-ok",
                renderer=TextRenderer.SUBTITLE,
            )
            with self.assertRaisesRegex(TextWidthContractError, r"visible content after \[NL\]"):
                validate_payload_width(
                    b"A\x01B\x00",
                    metrics=en_sub_metrics,
                    max_pixels=None,
                    source_name="subtitle-multiline-bad",
                    renderer=TextRenderer.SUBTITLE,
                )

            # (d) Paired ChoiceEntryInfo[2] enforces combined GetTalkChoiceLabelLayout width <= 240px (4923458103)!
            src_a.write_text(
                '#include "global.h"\n#include "scene.h"\n'
                "const struct ChoiceEntryInfo gWidePair[2] = { { 1, 0 }, { 2, 0 } };\n",
                encoding="ascii",
            )
            _, _, robs_pair = validate_compiled_references(
                ctx, target_count=3, return_renderer_observations=True
            )
            self.assertIn((1, 2), robs_pair["choice_entry_pairs"])
            with self.assertRaisesRegex(TextWidthContractError, r"combined Talk choice layout right edge"):
                apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=(b"\x00", b"W" * 25 + b"\x00", b"W" * 25 + b"\x00"),  # 150px each -> 158+150=308px > 240px
                    registry=registry,
                    compiled_models={},
                    compiled_direct_system={},
                    compiled_direct_talk={},
                    compiled_direct_talk_single_line=robs_pair["direct_talk_single_line"],
                    compiled_choice_pairs=robs_pair["choice_entry_pairs"],
                    compiled_direct_box={},
                    compiled_direct_helpbox={},
                    compiled_direct_cg={},
                    compiled_direct_cg_widths={},
                    compiled_direct_subtitle={},
                    compiled_ending_targets=(),
                    compiled_ending_title_targets=(),
                    compiled_ending_body_targets=(),
                    compiled_helpbox_max_lines={},
                    fixed_label_ids=(),
                    description_target_ids=(),
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=synth_metrics,
                    rewrite=False,
                    native_english=True,
                )

            # (e) English with CJK enabled checks '?' fallback glyph presence for cross-locale [Tact] (4923458013)!
            en_no_q_metrics = WidthMetrics(
                locale="en",
                style="talk",
                ascii_widths={c: 6 for c in range(0x20, 0x7F) if c != 0x3F},
                cjk_widths={},
                native_english=False,
            )
            bounds_en_cjk = compute_substitution_bounds(
                ROOT, metrics=en_no_q_metrics, enabled_locales=("en", "ja")
            )
            with self.assertRaisesRegex(TextWidthContractError, r"\[Tact\] replacement.*U\+003F"):
                validate_payload_width(
                    b"\x80\x20\x00",
                    metrics=en_no_q_metrics,
                    max_pixels=240,
                    source_name="en-tact-missing-q-fallback",
                    renderer=TextRenderer.TALK,
                    substitution_bounds=bounds_en_cjk,
                )

            # 22 (Round-31). Finite message-ID getter resolution across TUs:
            # (a) Prep_GetActiveMenuItemTextId returning gPrepscreen_6 -> ParsePrepMenuDescTexts / StartPrepMenuDesc
            #     enforces 112px x 5 rows after wrapping (4923457932)!
            # (b) SaveCompatMenu_GetDiagnosticMsgId returning literals -> StartHelpBoxExt_Unk enforces
            #     HelpBox 3-row capacity (4923605447)!
            # (c) SaveMenuDrawSubSelBoxExt array-backed Cancel gets caller 36px cap (4923457968)!
            src_b.write_text(
                '#include "global.h"\n'
                "int CONST_DATA gTestPrepTbl[][2] = { { 1, 2 }, { 0, 2 } };\n"
                "int TestPrepGetDesc(int idx) { return gTestPrepTbl[idx][1]; }\n"
                "static int TestCompatDiag(int s) { if (s == 1) return 3; return 4; }\n"
                "extern void StartHelpBoxExt_Unk(int x, int y, int mid);\n"
                "void TestCompatInit(int s) { StartHelpBoxExt_Unk(0x30, 0x30, TestCompatDiag(s)); }\n",
                encoding="ascii",
            )
            src_a.write_text(
                '#include "global.h"\n'
                "extern int TestPrepGetDesc(int idx);\n"
                "extern void ParsePrepMenuDescTexts(int msg);\n"
                "extern void StartPrepMenuDesc(int msg, void *parent);\n"
                "extern char *GetStringFromIndex(int id);\n"
                "extern void Text_DrawString(void *th, const char *str);\n"
                "static const int sCancelIds[] = { 5 };\n"
                "void SaveMenuDrawSubSelBoxExt(int msgId, int draw_en) {\n"
                "    if (draw_en) Text_DrawString(0, GetStringFromIndex(sCancelIds[0]));\n"
                "}\n"
                "void TestPrepEntry(int idx) {\n"
                "    ParsePrepMenuDescTexts(TestPrepGetDesc(idx));\n"
                "    StartPrepMenuDesc(TestPrepGetDesc(idx), 0);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r31 = validate_compiled_references(
                ctx, target_count=6, return_renderer_observations=True
            )
            self.assertEqual(robs_r31["direct_system_widths"].get(1), 112)
            self.assertEqual(robs_r31["direct_system_widths"].get(2), 112)
            self.assertEqual(robs_r31["direct_system_max_lines"].get(1), 5)
            self.assertEqual(robs_r31["direct_system_max_lines"].get(2), 5)
            self.assertIn(3, robs_r31["direct_helpbox"])
            self.assertIn(4, robs_r31["direct_helpbox"])
            self.assertEqual(robs_r31["direct_system_widths"].get(5), 36)
            # 4-line diagnostic payload on ID 3 must be rejected by HelpBox 3-row capacity!
            with self.assertRaisesRegex(TextWidthContractError, r"rendered row 4, exceeding 3-row capacity"):
                apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=(b"\x00", b"ok\x00", b"ok\x00", b"a\x01b\x01c\x01d\x00", b"ok\x00", b"ok\x00"),
                    registry=registry,
                    compiled_models={},
                    compiled_direct_system=robs_r31["direct_system"],
                    compiled_direct_system_widths=robs_r31["direct_system_widths"],
                    compiled_direct_system_max_lines=robs_r31["direct_system_max_lines"],
                    compiled_direct_single_line_system=robs_r31["direct_single_line_system"],
                    compiled_direct_talk={},
                    compiled_direct_box={},
                    compiled_direct_helpbox=robs_r31["direct_helpbox"],
                    compiled_direct_cg={},
                    compiled_direct_cg_widths={},
                    compiled_direct_subtitle={},
                    compiled_ending_targets=(),
                    compiled_ending_title_targets=(),
                    compiled_ending_body_targets=(),
                    compiled_helpbox_max_lines={},
                    fixed_label_ids=(),
                    description_target_ids=(),
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=synth_metrics,
                    rewrite=True,
                    native_english=True,
                )
            # Wrapping >5 rows on getter-resolved Prep desc ID 1 must be rejected after wrapping!
            with self.assertRaisesRegex(TextWidthContractError, r"exceeding 5-row capacity"):
                apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=(b"\x00", b" ".join([b"word"] * 24) + b"\x00", b"ok\x00", b"ok\x00", b"ok\x00", b"ok\x00"),
                    registry=registry,
                    compiled_models={},
                    compiled_direct_system=robs_r31["direct_system"],
                    compiled_direct_system_widths=robs_r31["direct_system_widths"],
                    compiled_direct_system_max_lines=robs_r31["direct_system_max_lines"],
                    compiled_direct_single_line_system=robs_r31["direct_single_line_system"],
                    compiled_direct_talk={},
                    compiled_direct_box={},
                    compiled_direct_helpbox=robs_r31["direct_helpbox"],
                    compiled_direct_cg={},
                    compiled_direct_cg_widths={},
                    compiled_direct_subtitle={},
                    compiled_ending_targets=(),
                    compiled_ending_title_targets=(),
                    compiled_ending_body_targets=(),
                    compiled_helpbox_max_lines={},
                    fixed_label_ids=(),
                    description_target_ids=(),
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=synth_metrics,
                    rewrite=True,
                    native_english=True,
                )

            # 23 (Round-32).
            # (a) Wrapper-TU shop offsets: caller-local static gShopDialogueOffsetLut={0} MUST NOT
            #     shadow wrapper TU's gShopDialogueOffsetLut={0, 1, 2} in renderer observations (4924056162)!
            src_b.write_text(
                '#include "global.h"\n'
                "static const int gShopDialogueOffsetLut[3] = { 0, 1, 2 };\n"
                "void StartShopDialogue(int baseMsgId, void *parent) {\n"
                "    (void)parent; (void)gShopDialogueOffsetLut[baseMsgId & 1];\n"
                "}\n",
                encoding="ascii",
            )
            src_a.write_text(
                '#include "global.h"\n'
                "extern void StartShopDialogue(int baseMsgId, void *parent);\n"
                "static const int gShopDialogueOffsetLut[1] = { 0 };\n"
                "static int GetShopBase(void) { return 1; }\n"
                "void CallShopShadowed(void) {\n"
                "    (void)gShopDialogueOffsetLut[0];\n"
                "    StartShopDialogue(1, 0);\n"
                "    StartShopDialogue(GetShopBase(), 0);\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_shop32, robs_shop32 = validate_compiled_references(
                ctx, target_count=5, return_renderer_observations=True
            )
            self.assertIn(1, robs_shop32["direct_talk"])
            self.assertIn(2, robs_shop32["direct_talk"])
            self.assertIn(3, robs_shop32["direct_talk"])
            self.assertTrue({1, 2, 3}.issubset(sum_shop32["special_transform_targets"]))

            # (b) ItemData.descTextId == 0 preserves description requirement & IA_WEAPON 1-row cap (4924056198)!
            src_b.write_text('#include "global.h"\n', encoding="ascii")
            src_a.write_text(
                '#include "global.h"\n#include "bmitem.h"\n'
                "const struct ItemData gZeroDescWeapon[1] = {\n"
                "    { .nameTextId = 1, .descTextId = 0, .attributes = IA_WEAPON, .number = 1 }\n"
                "};\n",
                encoding="ascii",
            )
            _, sum_zdesc, robs_zdesc = validate_compiled_references(
                ctx, target_count=3, return_renderer_observations=True
            )
            self.assertIn(0, robs_zdesc["description_targets"])
            self.assertEqual(robs_zdesc["helpbox_max_lines"].get(0), 1)
            self.assertIn(0, sum_zdesc["special_transform_targets"])
            with self.assertRaisesRegex(TextWidthContractError, r"rendered row 2, exceeding 1-row capacity"):
                apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=(b"line1\x01line2\x00", b"Sword\x00", b"ok\x00"),
                    registry=registry,
                    compiled_models={},
                    compiled_direct_system={},
                    compiled_direct_talk={},
                    compiled_direct_box={},
                    compiled_direct_helpbox={},
                    compiled_direct_cg={},
                    compiled_direct_cg_widths={},
                    compiled_direct_subtitle={},
                    compiled_ending_targets=(),
                    compiled_ending_title_targets=(),
                    compiled_ending_body_targets=(),
                    compiled_helpbox_max_lines=robs_zdesc["helpbox_max_lines"],
                    fixed_label_ids=(),
                    description_target_ids=robs_zdesc["description_targets"],
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=synth_metrics,
                    rewrite=False,
                    native_english=True,
                )

            # (c) Getter returning message ID 0 preserves BOX/Talk 192px requirement (4924056240)!
            src_a.write_text(
                '#include "global.h"\n'
                "extern void StartBoxDialogue(int x, int y, int msgId, void *parent);\n"
                "static int GetZeroBoxMsg(void) { return 0; }\n"
                "void CallZeroBoxGetter(void) { StartBoxDialogue(0, 0, GetZeroBoxMsg(), 0); }\n",
                encoding="ascii",
            )
            _, sum_zget, robs_zget = validate_compiled_references(
                ctx, target_count=3, return_renderer_observations=True
            )
            self.assertIn(0, robs_zget["direct_box"])
            self.assertIn(0, sum_zget["special_transform_targets"])
            with self.assertRaisesRegex(TextWidthContractError, r"exceeding 192px"):
                apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=(b"W" * 35 + b"\x00", b"ok\x00", b"ok\x00"),  # 210px > 192px BOX!
                    registry=registry,
                    compiled_models={},
                    compiled_direct_system={},
                    compiled_direct_talk={},
                    compiled_direct_box=robs_zget["direct_box"],
                    compiled_direct_helpbox={},
                    compiled_direct_cg={},
                    compiled_direct_cg_widths={},
                    compiled_direct_subtitle={},
                    compiled_ending_targets=(),
                    compiled_ending_title_targets=(),
                    compiled_ending_body_targets=(),
                    compiled_helpbox_max_lines={},
                    fixed_label_ids=(),
                    description_target_ids=(),
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=synth_metrics,
                    rewrite=False,
                    native_english=True,
                )

            # (d) Getter returning out-of-range ID 99 fails reference admission (4924056274)!
            src_a.write_text(
                '#include "global.h"\n'
                "extern void StartHelpBox(int x, int y, int msgId);\n"
                "static int GetOobHelpMsg(void) { return 99; }\n"
                "void CallOobHelpGetter(void) { StartHelpBox(0, 0, GetOobHelpMsg()); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, r"outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 24 (Round-34 — review 4924237392 / 4924237423 / 4924237487 / 4924237450):
            # (a) Getter with mixed known + unresolved non-constant return fails closed (4924237392)!
            src_a.write_text(
                '#include "global.h"\n'
                "extern void StartHelpBox(int x, int y, int msgId);\n"
                "static int GetPartialMsg(int flag, int runtime_id) {\n"
                "    if (flag) return 1;\n"
                "    return runtime_id;\n"
                "}\n"
                "void CallPartialGetter(int f, int r) { StartHelpBox(0, 0, GetPartialMsg(f, r)); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, r"unresolved non-constant return"):
                validate_compiled_references(ctx, target_count=3)

            # (b) Getter returning mutable table with non-constant write fails closed (4924237423)!
            src_a.write_text(
                '#include "global.h"\n'
                "extern void StartBoxDialogue(int x, int y, int msgId, void *parent);\n"
                "static int sMutGetterIds[1] = { 1 };\n"
                "static int GetMutMsg(int i, int v) { sMutGetterIds[0] = v; return sMutGetterIds[i]; }\n"
                "void CallMutGetter(int i, int v) { StartBoxDialogue(0, 0, GetMutMsg(i, v), 0); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, r"mutable integer table sMutGetterIds"):
                validate_compiled_references(ctx, target_count=3)

            # (c) Caller cast wraps outside getter return cast: (unsigned char)((signed char)255) == 255 (4924237487)!
            src_a.write_text(
                '#include "global.h"\n'
                "extern void StartBoxDialogue(int x, int y, int msgId, void *parent);\n"
                "static const int sCastGetterIds[1] = { 255 };\n"
                "static int GetSignedByte(int i) { return (signed char)sCastGetterIds[i]; }\n"
                "void CallOuterUnsigned(int i) { StartBoxDialogue(0, 0, (unsigned char)GetSignedByte(i), 0); }\n",
                encoding="ascii",
            )
            _, _, robs_cast = validate_compiled_references(
                ctx, target_count=256, return_renderer_observations=True
            )
            self.assertIn(255, robs_cast["direct_box"])

            # (d) CG-name-only System path preserves [SetName][Tact][NL] substitutions in inventory.py (4924237450)!
            from scripts.fonttools.cjk.inventory import _runtime_catalog_usage
            from scripts.localization.game_catalog.build import build_game_catalog
            cg_dir = work / "cg_sub"
            cg_dir.mkdir()
            (cg_dir / "defs.txt").write_text("[X] = 0\n[NL] = 1\n[Tact] = 0x80, 0x20\n[SetName] = 0x80, 0x23\n", encoding="utf-8")
            (cg_dir / "texts.txt").write_text("#0x0\n[SetName][Tact][NL]Body[X]\n", encoding="utf-8")
            (cg_dir / "ja.txt").write_text("#0x0000\n[SetName][Tact][NL]本文[X]\n", encoding="utf-8")
            (cg_dir / "zh.txt").write_text("#0x0000\n[SetName][Tact][NL]正文[X]\n", encoding="utf-8")
            (cg_dir / "map.json").write_text(json.dumps({
                "schema_version": 2, "target_count": 1, "translated_count": 1,
                "fallback_count": 0, "authored_queue_count": 0, "entries": [
                    {"target_id": "0x0000", "status": "translated", "source_kind": "indexed", "ja": "0x0000", "zh-Hans": "0x0000"}
                ]
            }), encoding="utf-8")
            # Verify tokenize_payload detects 0x20 inside [SetName] prefix bytes.
            from scripts.localization.game_catalog.control_streams import tokenize_payload
            from scripts.localization.game_locales.width_contract import _split_cg_name_prefix
            cg_bytes = b"\x80\x23\x80\x20\x01" + "本文".encode("utf-8") + b"\x00"
            cg_name_bytes, _, _ = _split_cg_name_prefix(cg_bytes)
            self.assertIsNotNone(cg_name_bytes)
            name_subs = {
                tok.scalar for tok in tokenize_payload(cg_name_bytes, source_name="cg-name", native_english=False)
                if tok.kind == "extended" and tok.scalar == 0x20
            }
            self.assertIn(0x20, name_subs)

            # 25 (Round-35 — review 6345378775):
            # (a) Getter returning retained struct field (`return ptr[idx].helpTextId;`)
            #     propagates PutSioText's 192px single-line System cap to every retained
            #     LATeamListConfig.helpTextId entry (4924954340)!
            # (b) LATeamListConfig.menuTextId carries a 56px single-line System cap matching
            #     DrawLinkArenaTeamListMenu's PutDrawTextCentered(..., 7) (4924954388)!
            # (c) Fixed-height StartCgText(..., 20, 4, ...) preserves cg_box_height=4 and
            #     rejects [Yes]/[No] choice streams that advance thIndex past boxHeight/2
            #     while allowing ordinary [NL] scrolling and [2NL]-reset pages (4924954429)!
            src_a.write_text(
                '#include "global.h"\n'
                "extern void PutSioText(int msgId, int idx);\n"
                "extern void StartCgText(int x, int y, int w, int h, int id, void *v, int p, ProcPtr pr);\n"
                "struct LATeamListConfig { u16 menuTextId; u16 helpTextId; };\n"
                "static const struct LATeamListConfig sLaCfg[2] = {\n"
                "    { .menuTextId = 1, .helpTextId = 2 },\n"
                "    { .menuTextId = 0, .helpTextId = 0 },\n"
                "};\n"
                "static u16 GetLaHelp(int i) {\n"
                "    const struct LATeamListConfig *ptr = sLaCfg;\n"
                "    return ptr[i].helpTextId;\n"
                "}\n"
                "void CallLaAndCg(int i) {\n"
                "    PutSioText(GetLaHelp(i), 0);\n"
                "    StartCgText(2, 2, 20, 4, 1, 0, -1, 0);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r35 = validate_compiled_references(
                ctx, target_count=3, return_renderer_observations=True
            )
            self.assertEqual(robs_r35["direct_system_widths"].get(1), 56)
            self.assertIn(1, robs_r35["direct_single_line_system"])
            self.assertEqual(robs_r35["direct_system_widths"].get(2), 192)
            self.assertIn(2, robs_r35["direct_single_line_system"])
            self.assertEqual(robs_r35["direct_cg_heights"].get(1), 4)

            # Verify width_contract enforces fixed CG boxHeight=4 [Yes]/[No] slot bounds:
            # boxHeight=4 displays rows 0..1 (`iy < boxHeight / 2`); 6 [NL]s scroll safely,
            # [Yes][2NL][Yes] resets cleanly to displayed row 1, while [NL][Yes] advances
            # thIndex to 2 > 1 (undisplayed slot) and must fail!
            validate_payload_width(
                b"A\x01B\x01C\x01D\x01E\x01F\x01G\x00",
                metrics=shared_en_5_8,
                max_pixels=160,
                source_name="fixed-cg-nl-scroll-ok",
                renderer=TextRenderer.CG,
                cg_box_height=4,
            )
            validate_payload_width(
                b"Q1\x18\x02Q2\x19\x00",
                metrics=shared_en_5_8,
                max_pixels=160,
                source_name="fixed-cg-2nl-reset-ok",
                renderer=TextRenderer.CG,
                cg_box_height=4,
            )
            with self.assertRaisesRegex(TextWidthContractError, r"CG choice opcode 0x18 advances thIndex to 2"):
                validate_payload_width(
                    b"L1\x01L2\x18\x18\x00",
                    metrics=shared_en_5_8,
                    max_pixels=160,
                    source_name="fixed-cg-choice-overflow",
                    renderer=TextRenderer.CG,
                    cg_box_height=4,
                )

            # 26 (Round-36 — review 6346173855):
            # (a) Static struct tables with the same symbol name in separate TUs do NOT merge
            #     into another TU's getter resolution (4925575239)!
            # (b) Message ID 0 in retained fields is preserved through getter resolution (4925575315)!
            # (c) Finite-table field assignments (`ch->nameTextId = ids[i]`) propagate surface
            #     & renderer limits (4925575367)!
            src_a.write_text(
                '#include "global.h"\n#include "bmunit.h"\n'
                "extern void PutSioText(int msgId, int idx);\n"
                "struct StaticCfgA { u16 helpTextId; };\n"
                "static const struct StaticCfgA sStaticCfg[2] = {\n"
                "    { .helpTextId = 0 },\n"
                "    { .helpTextId = 1 },\n"
                "};\n"
                "static const u16 sCharNameIds[1] = { 2 };\n"
                "static u16 GetHelpA(int i) { return sStaticCfg[i].helpTextId; }\n"
                "void UseGetterAndFieldTable(int i, struct CharacterData *ch) {\n"
                "    PutSioText(GetHelpA(i), 0);\n"
                "    ch->nameTextId = sCharNameIds[i];\n"
                "}\n",
                encoding="ascii",
            )
            src_b.write_text(
                '#include "global.h"\n'
                "struct StaticCfgB { u16 helpTextId; };\n"
                "static const struct StaticCfgB sStaticCfg[1] = { { .helpTextId = 2 } };\n"
                "u16 ReadOtherStatic(int i) { return sStaticCfg[i].helpTextId; }\n",
                encoding="ascii",
            )
            _, _, robs_r36 = validate_compiled_references(
                ctx, target_count=3, return_renderer_observations=True
            )
            # Target 0 and 1 get PutSioText 192px; target 2 from src_b's static sStaticCfg does NOT!
            self.assertEqual(robs_r36["direct_system_widths"].get(0), 192)
            self.assertEqual(robs_r36["direct_system_widths"].get(1), 192)
            self.assertNotIn(2, robs_r36["direct_system_widths"])
            # Finite-table field assignment `ch->nameTextId = sCharNameIds[i]` classifies 2 as character_name_40!
            self.assertIn(2, robs_r36["surface_targets"]["character_name_40"])

            # 27 (Round-37 — review 6346394937):
            # (a) Unmodeled local getter rejects instead of falling back to an unrelated global
            #     getter of the same name in another TU (4925751396)!
            src_a.write_text(
                '#include "global.h"\n'
                "extern void StartBoxDialogue(int x, int y, int msgId, void *parent);\n"
                "static int PickMsg(int n) { return n + 99; }\n"
                "void CallLocalPick(int n) { StartBoxDialogue(0, 0, PickMsg(n), 0); }\n",
                encoding="ascii",
            )
            src_b.write_text(
                '#include "global.h"\n'
                "int PickMsg(int n) { (void)n; return 1; }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, r"locally defined getter PickMsg"):
                validate_compiled_references(ctx, target_count=3)

            # (b) Per-call enclosing Text allocation (`InitText(&t[6], 2); Text_DrawString(&t[6], GetStringFromIndex(1))`)
            #     and cursor offset (`InitText(&t[0], 5); Text_InsertDrawString(&t[0], 8, 0, GetStringFromIndex(2))`)
            #     propagate 16px and 32px bounds independently in one function (4925751479)!
            # (c) Zero-valued ClassData.descTextId is preserved in description_targets (4925751527)!
            # (d) Direct EventText_StartCgTextMsg records fixed cg_box_height=4 (4925751650)!
            src_b.write_text('#include "global.h"\n', encoding="ascii")
            src_a.write_text(
                '#include "global.h"\n#include "bmunit.h"\n#include "fontgrp.h"\n'
                "extern void EventText_StartCgTextMsg(void *proc, int msgId);\n"
                "const struct ClassData gClsDescZero[1] = { { .number = 1, .nameTextId = 1, .descTextId = 0 } };\n"
                "void MultiTextAllocs(struct Text *texts, void *proc) {\n"
                "    InitText(&texts[0], 5);\n"
                "    Text_InsertDrawString(&texts[0], 8, 0, GetStringFromIndex(2));\n"
                "    InitText(&texts[6], 2);\n"
                "    Text_DrawString(&texts[6], GetStringFromIndex(1));\n"
                "    EventText_StartCgTextMsg(proc, 2);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r37 = validate_compiled_references(
                ctx, target_count=3, return_renderer_observations=True
            )
            self.assertEqual(robs_r37["direct_system_widths"].get(1), 16)
            self.assertEqual(robs_r37["direct_system_widths"].get(2), 32)
            self.assertIn(0, robs_r37["description_targets"])
            self.assertEqual(robs_r37["direct_cg_heights"].get(2), 4)

            # (e) [G] (0x80 0x22? No, 0x80 0x05) includes '-' in both width bound and required glyph set (4925751604)!
            from scripts.localization.game_locales.width_contract import compute_substitution_bounds
            no_minus_metrics = WidthMetrics(
                locale="en",
                style="talk",
                ascii_widths={c: 6 for c in range(0x20, 0x7F) if c != ord("-")},
                cjk_widths={},
                native_english=False,
            )
            with_minus_metrics = WidthMetrics(
                locale="en",
                style="talk",
                ascii_widths={c: 6 for c in range(0x20, 0x7F)},
                cjk_widths={},
                native_english=False,
            )
            b_with_minus = compute_substitution_bounds(ROOT, metrics=with_minus_metrics)
            self.assertIn(ord("-"), b_with_minus.number_scalars)
            self.assertEqual(b_with_minus.number_px, 6 + 6 * 6)  # '-' + 6 digits
            b_no_minus = compute_substitution_bounds(ROOT, metrics=no_minus_metrics)
            with self.assertRaisesRegex(TextWidthContractError, r"\[G\] replacement"):
                validate_payload_width(
                    b"\x80\x05\x00",
                    metrics=no_minus_metrics,
                    max_pixels=240,
                    source_name="missing-minus-for-g",
                    renderer=TextRenderer.TALK,
                    substitution_bounds=b_no_minus,
                )

            # (f) Event-driven CG (EventTextMode.CG) carries cg_box_height=4 and rejects [NL][Yes][Yes] (4925751650)!
            from scripts.localization.game_catalog.control_streams import EventContinuationModel, EventTextMode
            from scripts.localization.game_locales.width_contract import load_width_registry, apply_width_contract
            reg_r37 = load_width_registry()
            cg_ev_model = EventContinuationModel(
                target_id=1,
                source_path=Path("probe_ev.c"),
                start_kind="TEXTSHOW",
                text_mode=EventTextMode.CG,
                continuation_count=0,
            )
            with self.assertRaisesRegex(TextWidthContractError, r"CG choice opcode 0x18 advances thIndex to 2"):
                apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=(b"\x00", b"A\x01B\x18\x18\x00", b"ok\x00"),
                    registry=reg_r37,
                    compiled_models={1: (cg_ev_model,)},
                    rewrite=False,
                    native_english=True,
                )

            # PR #531 Round-38 regressions:
            # (a) PutDrawText non-NULL handle uses handle allocation + explicit cursor; NULL uses tile_width (4925957192)
            # (b) Conditional InitText allocations are order-independent min across reaching paths (4925957240)
            # (c) Exhausted capacity preserves 0px and rejects visible content; out-of-range cursor fails closed (4925957277)
            # (d) Zero-valued ClassData.descTextId preserved in collect_selected_transform_targets (4925751527)
            src_b.write_text('#include "global.h"\n', encoding="ascii")
            src_a.write_text(
                '#include "global.h"\n#include "bmunit.h"\n#include "fontgrp.h"\n'
                "const struct ClassData gR38Cls[1] = { { .nameTextId = 1, .descTextId = 0, .number = 1 } };\n"
                "static const u16 sClsDescIds[2] = { 0, 2 };\n"
                "void SetDynClsDesc(struct ClassData *c, int i) { c->descTextId = sClsDescIds[i]; }\n"
                "void DrawPutDrawTextNonNull(u16 *tm) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 2);\n"
                "    PutDrawText(&th, tm, 0, 0, 10, GetStringFromIndex(1));\n"
                "    PutDrawText(&th, tm, 0, 8, 10, GetStringFromIndex(2));\n"
                "    PutDrawText((struct Text *)0, tm, 0, 8, 10, GetStringFromIndex(3));\n"
                "}\n"
                "void DrawConditionalOrderA(struct Text *th, int flag) {\n"
                "    if (flag)\n"
                "        InitText(th, 2);\n"
                "    else\n"
                "        InitText(th, 10);\n"
                "    Text_DrawString(th, GetStringFromIndex(4));\n"
                "}\n"
                "void DrawConditionalOrderB(struct Text *th, int flag) {\n"
                "    if (flag)\n"
                "        InitText(th, 10);\n"
                "    else\n"
                "        InitText(th, 2);\n"
                "    Text_DrawString(th, GetStringFromIndex(5));\n"
                "}\n"
                "void DrawExhaustedZero(u16 *tm) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 7);\n"
                "    Text_SetCursor(&th, 56);\n"
                "    Text_DrawString(&th, GetStringFromIndex(6));\n"
                "    PutDrawText((struct Text *)0, tm, 0, 56, 7, GetStringFromIndex(7));\n"
                "}\n",
                encoding="ascii",
            )
            _, t_r38, robs_r38 = validate_compiled_references(
                ctx, target_count=16, return_renderer_observations=True
            )
            self.assertEqual(robs_r38["direct_system_widths"].get(1), 16)
            self.assertEqual(robs_r38["direct_system_widths"].get(2), 8)
            self.assertEqual(robs_r38["direct_system_widths"].get(3), 72)
            self.assertEqual(robs_r38["direct_system_widths"].get(4), 16)
            self.assertEqual(robs_r38["direct_system_widths"].get(5), 16)
            self.assertEqual(robs_r38["direct_system_widths"].get(6), 0)
            self.assertEqual(robs_r38["direct_system_widths"].get(7), 0)
            self.assertIn(0, robs_r38["description_targets"])
            self.assertIn(0, t_r38["special_transform_targets"])

            # Exhausted 0px bound rejects visible content and accepts empty [X].
            with self.assertRaisesRegex(TextWidthContractError, r"exceeding 0px|cannot fit in 0px"):
                apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=(b"\x00",) * 6 + (b"A\x00", b"\x00"),
                    registry=reg_r37,
                    compiled_models={},
                    compiled_direct_system={6: ("Text_DrawString zero cap",)},
                    compiled_direct_single_line_system={6: ("Text_DrawString zero cap",)},
                    compiled_direct_system_widths={6: 0},
                    rewrite=False,
                    native_english=True,
                )
            ok_zero = apply_width_contract(
                repo_root=ROOT,
                locale="en",
                target_payloads=(b"\x00",) * 6 + (b"\x00", b"\x00"),
                registry=reg_r37,
                compiled_models={},
                compiled_direct_system={6: ("Text_DrawString zero cap",)},
                compiled_direct_single_line_system={6: ("Text_DrawString zero cap",)},
                compiled_direct_system_widths={6: 0},
                rewrite=False,
                native_english=True,
            )
            self.assertEqual(ok_zero[0][6], b"\x00")

            # Out-of-range cursors fail closed with CompiledInputError for both Text_DrawString and PutDrawText.
            for bad_body in (
                "void BadCursor(void) { struct Text th; InitText(&th, 7); Text_SetCursor(&th, 64); Text_DrawString(&th, GetStringFromIndex(1)); }\n",
                "void BadPut(u16 *tm) { PutDrawText((struct Text *)0, tm, 0, 64, 7, GetStringFromIndex(1)); }\n",
                "void BadNeg(u16 *tm) { PutDrawText((struct Text *)0, tm, 0, -4, 7, GetStringFromIndex(1)); }\n",
            ):
                src_a.write_text(
                    '#include "global.h"\n#include "fontgrp.h"\n' + bad_body,
                    encoding="ascii",
                )
                with self.assertRaisesRegex(CompiledInputError, "out-of-range Text allocation/cursor"):
                    validate_compiled_references(
                        ctx, target_count=16, return_renderer_observations=True
                    )

            # PR #531 Round-39 regressions:
            # (a) Text_SetParams updates Text.x cursor bound (4926215821)
            # (b) Proven cursor resets (ClearText, literal Text_SetCursor/Text_SetParams, Text_InsertDrawString)
            #     allow subsequent draws after an earlier draw (4926215865)
            # (c) Unresolved cursor/skip or prior draw without reset fails closed (4926215766, 4926215865)
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawSetParamsAndResets(void) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 4);\n"
                "    Text_SetParams(&th, 24, 0);\n"
                "    Text_DrawString(&th, GetStringFromIndex(1));\n"
                "    ClearText(&th);\n"
                "    Text_DrawString(&th, GetStringFromIndex(2));\n"
                "    Text_SetCursor(&th, 8);\n"
                "    Text_DrawString(&th, GetStringFromIndex(3));\n"
                "    Text_InsertDrawString(&th, 12, 0, GetStringFromIndex(4));\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r39 = validate_compiled_references(
                ctx, target_count=16, return_renderer_observations=True
            )
            self.assertEqual(robs_r39["direct_system_widths"].get(1), 8)
            self.assertEqual(robs_r39["direct_system_widths"].get(2), 32)
            self.assertEqual(robs_r39["direct_system_widths"].get(3), 24)
            self.assertEqual(robs_r39["direct_system_widths"].get(4), 20)

            for unproven_body in (
                "void UnkSetCursor(int x) { struct Text th; InitText(&th, 4); Text_SetCursor(&th, x); Text_DrawString(&th, GetStringFromIndex(1)); }\n",
                "void UnkSkip(int x) { struct Text th; InitText(&th, 4); Text_Skip(&th, x); Text_DrawString(&th, GetStringFromIndex(1)); }\n",
                "void UnkSetParams(int x) { struct Text th; InitText(&th, 4); Text_SetParams(&th, x, 0); Text_DrawString(&th, GetStringFromIndex(1)); }\n",
                "void TwoDrawsNoReset(void) { struct Text th; InitText(&th, 4); Text_DrawString(&th, GetStringFromIndex(1)); Text_DrawString(&th, GetStringFromIndex(2)); }\n",
            ):
                src_a.write_text(
                    '#include "global.h"\n#include "fontgrp.h"\n' + unproven_body,
                    encoding="ascii",
                )
                with self.assertRaisesRegex(CompiledInputError, "unproven Text cursor/remaining capacity"):
                    validate_compiled_references(
                        ctx, target_count=16, return_renderer_observations=True
                    )

            # PR #531 Round-40 regressions:
            # (a) Unconditional ClearText in outer scope dominates draw inside nested if-block (4926577821)
            # (b) goto bypassing ClearText to a later label retains unknown cursor and fails closed (4926577756)
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawNestedAfterClear(int flag) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 2);\n"
                "    Text_DrawString(&th, \"A\");\n"
                "    ClearText(&th);\n"
                "    if (flag) {\n"
                "        Text_DrawString(&th, GetStringFromIndex(1));\n"
                "    }\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r40 = validate_compiled_references(
                ctx, target_count=16, return_renderer_observations=True
            )
            self.assertEqual(robs_r40["direct_system_widths"].get(1), 16)

            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawGotoBypassesClear(int flag) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 2);\n"
                "    Text_DrawString(&th, \"A\");\n"
                "    if (flag) goto draw;\n"
                "    ClearText(&th);\n"
                "draw:\n"
                "    Text_DrawString(&th, GetStringFromIndex(1));\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unproven Text cursor/remaining capacity"):
                validate_compiled_references(
                    ctx, target_count=16, return_renderer_observations=True
                )

            # PR #531 Round-41 regressions:
            # (a) Unresolved reaching InitText allocation fails closed instead of falling back to an older wider bound (4926868191)
            # (b) InitSpriteText remains supported without failing unresolved-width check (4926868191)
            # (c) SetTextFontGlyphs(1) (TEXT_GLYPHS_TALK) routes enclosing Text draws to direct_talk_single_line + width bound (4926868268)
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawUnresolvedAlloc(int flag, int width) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 2);\n"
                "    if (flag)\n"
                "        InitText(&th, width);\n"
                "    Text_DrawString(&th, GetStringFromIndex(1));\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved Text allocation width"):
                validate_compiled_references(
                    ctx, target_count=16, return_renderer_observations=True
                )

            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawTalkAndSprite(struct Text *sp) {\n"
                "    struct Text th;\n"
                "    InitSpriteText(sp);\n"
                "    SetTextFontGlyphs(1);\n"
                "    Text_DrawString(sp, GetStringFromIndex(1));\n"
                "    InitText(&th, 6);\n"
                "    Text_DrawString(&th, GetStringFromIndex(2));\n"
                "    SetTextFontGlyphs(0);\n"
                "    ClearText(&th);\n"
                "    Text_DrawString(&th, GetStringFromIndex(3));\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r41 = validate_compiled_references(
                ctx, target_count=16, return_renderer_observations=True
            )
            self.assertIn(1, robs_r41["direct_talk_single_line"])
            self.assertNotIn(1, robs_r41["direct_system"])
            self.assertIn(2, robs_r41["direct_talk_single_line"])
            self.assertEqual(robs_r41["direct_talk_single_line_widths"].get(2), 48)
            self.assertIn(3, robs_r41["direct_system"])
            self.assertNotIn(3, robs_r41["direct_talk_single_line"])
            self.assertEqual(robs_r41["direct_system_widths"].get(3), 48)

            # PR #531 Round-42 regressions (review 6348315121):
            # (a) InitTalkTextFont / InitSystemTextFont / InitTextFont / SetTextFont(unknown) tracking (4927241259)
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawFontInits(struct Font *extFont) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 4);\n"
                "    InitTalkTextFont();\n"
                "    Text_DrawString(&th, GetStringFromIndex(1));\n"
                "    InitTextFont(extFont, 0, 0, 0);\n"
                "    ClearText(&th);\n"
                "    Text_DrawString(&th, GetStringFromIndex(2));\n"
                "}\n"
                "void DrawUnknownFont(struct Font *unknownFont) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 5);\n"
                "    SetTextFont(unknownFont);\n"
                "    Text_DrawString(&th, GetStringFromIndex(3));\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r42a = validate_compiled_references(
                ctx, target_count=16, return_renderer_observations=True
            )
            self.assertIn(1, robs_r42a["direct_talk_single_line"])
            self.assertNotIn(1, robs_r42a["direct_system"])
            self.assertEqual(robs_r42a["direct_talk_single_line_widths"].get(1), 32)
            self.assertIn(2, robs_r42a["direct_system"])
            self.assertNotIn(2, robs_r42a["direct_talk_single_line"])
            self.assertIn(3, robs_r42a["direct_system"])
            self.assertIn(3, robs_r42a["direct_talk_single_line"])
            self.assertEqual(robs_r42a["direct_system_widths"].get(3), 40)
            self.assertEqual(robs_r42a["direct_talk_single_line_widths"].get(3), 40)

            # (b) Pointer alias `struct Text *p = &th;` preserves known allocation & cursor updates (4927241349)
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawViaAlias(void) {\n"
                "    struct Text th;\n"
                "    struct Text *p = &th;\n"
                "    InitText(&th, 1);\n"
                "    Text_DrawString(p, GetStringFromIndex(1));\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r42b = validate_compiled_references(
                ctx, target_count=16, return_renderer_observations=True
            )
            self.assertEqual(robs_r42b["direct_system_widths"].get(1), 8)

            # (c) Cumulative Text_Skip inside a loop fails closed, while single-execution or per-iteration reset passes (4927241408)
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void SkipInLoopBad(void) {\n"
                "    struct Text th;\n"
                "    int i;\n"
                "    InitText(&th, 4);\n"
                "    for (i = 0; i < 4; i++)\n"
                "        Text_Skip(&th, 8);\n"
                "    Text_DrawString(&th, GetStringFromIndex(1));\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unproven Text cursor/remaining capacity"):
                validate_compiled_references(
                    ctx, target_count=16, return_renderer_observations=True
                )

            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void SkipSingleOk(void) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 4);\n"
                "    Text_Skip(&th, 8);\n"
                "    Text_DrawString(&th, GetStringFromIndex(1));\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r42c = validate_compiled_references(
                ctx, target_count=16, return_renderer_observations=True
            )
            self.assertEqual(robs_r42c["direct_system_widths"].get(1), 24)

            # (d) Buffered decoders GetStringFromIndexInBuffer / WithLimit propagate renderer & width
            #     both via direct return value and via destination buffer variable (4927241497)
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawBuffered(void) {\n"
                "    struct Text th1, th2;\n"
                "    char buf1[64], buf2[64];\n"
                "    InitText(&th1, 2);\n"
                "    Text_DrawString(&th1, GetStringFromIndexInBufferWithLimit(1, buf1, 64));\n"
                "    InitText(&th2, 3);\n"
                "    GetStringFromIndexInBuffer(2, buf2);\n"
                "    Text_DrawString(&th2, buf2);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r42d = validate_compiled_references(
                ctx, target_count=16, return_renderer_observations=True
            )
            self.assertIn(1, robs_r42d["direct_system"])
            self.assertEqual(robs_r42d["direct_system_widths"].get(1), 16)
            self.assertIn(2, robs_r42d["direct_system"])
            self.assertEqual(robs_r42d["direct_system_widths"].get(2), 24)

            # PR #531 Round-43 regressions (review 6348731711):
            # (a) PutDrawTextCentered enforces tile_width*8 px and single-line System rules (4927564117)
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void PutDrawTextCentered(struct Text *text, int x, int y, const char *str, int width);\n"
                "void DrawCentered(void) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 8);\n"
                "    PutDrawTextCentered(&th, 1, 1, GetStringFromIndex(1), 7);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r43a = validate_compiled_references(
                ctx, target_count=16, return_renderer_observations=True
            )
            self.assertIn(1, robs_r43a["direct_system"])
            self.assertEqual(robs_r43a["direct_system_widths"].get(1), 56)

            # (b) Copied pointer alias resolves at assignment time, not later rebinding at draw time (4927564291)
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawReboundAlias(void) {\n"
                "    struct Text a, b;\n"
                "    struct Text *p;\n"
                "    struct Text *q;\n"
                "    InitText(&a, 2);\n"
                "    InitText(&b, 10);\n"
                "    q = &a;\n"
                "    p = q;\n"
                "    q = &b;\n"
                "    Text_DrawString(p, GetStringFromIndex(1));\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r43b = validate_compiled_references(
                ctx, target_count=16, return_renderer_observations=True
            )
            self.assertEqual(robs_r43b["direct_system_widths"].get(1), 16)

            # (c) Unproven shrinking auto-sizing `n / 100 + 1` fails closed while ceiling `(n + 7) >> 3` passes (4927564400)
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawShrunkAutoBad(void) {\n"
                "    struct Text th;\n"
                "    const char *s = GetStringFromIndex(1);\n"
                "    int n = GetStringTextLen(s);\n"
                "    InitText(&th, n / 100 + 1);\n"
                "    Text_DrawString(&th, GetStringFromIndex(1));\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved Text allocation width"):
                validate_compiled_references(
                    ctx, target_count=16, return_renderer_observations=True
                )

            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawCeilAutoOk(void) {\n"
                "    struct Text th;\n"
                "    const char *s = GetStringFromIndex(1);\n"
                "    int n = GetStringTextLen(s);\n"
                "    int tw = (n + 7) >> 3;\n"
                "    InitText(&th, tw);\n"
                "    Text_DrawString(&th, s);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r43c = validate_compiled_references(
                ctx, target_count=16, return_renderer_observations=True
            )
            self.assertIn(1, robs_r43c["direct_system"])

            # PR #531 Round-44 regressions (review 6348995148):
            # (a) Unknown ItemData attributes (e.g. dynamic ItemData.descTextId assignment)
            #     conservatively enforce 1 helpbox description row (4927785355).
            src_a.write_text(
                '#include "global.h"\n#include "bmitem.h"\n'
                "static const u16 sDescIds[2] = { 1, 2 };\n"
                "void SetItemDesc(struct ItemData *it, int i) {\n"
                "    it->descTextId = sDescIds[i];\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r44a = validate_compiled_references(
                ctx, target_count=16, return_renderer_observations=True
            )
            self.assertEqual(robs_r44a["helpbox_max_lines"].get(1), 1)
            self.assertEqual(robs_r44a["helpbox_max_lines"].get(2), 1)

            # (b) Reassigned sizing variable `n = GetStringTextLen(s); n = 1;` and
            #     measuring an unrelated string both fail closed (4927785420).
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawReassignedLenBad(void) {\n"
                "    struct Text th;\n"
                "    const char *s = GetStringFromIndex(1);\n"
                "    int n = GetStringTextLen(s);\n"
                "    n = 1;\n"
                "    InitText(&th, (n + 7) >> 3);\n"
                "    Text_DrawString(&th, s);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved Text allocation width"):
                validate_compiled_references(
                    ctx, target_count=16, return_renderer_observations=True
                )

            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawUnrelatedMeasuredBad(void) {\n"
                "    struct Text th;\n"
                "    const char *s = GetStringFromIndex(1);\n"
                "    const char *t = GetStringFromIndex(2);\n"
                "    int n = GetStringTextLen(s);\n"
                "    InitText(&th, (n + 7) >> 3);\n"
                "    Text_DrawString(&th, t);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved Text allocation width"):
                validate_compiled_references(
                    ctx, target_count=16, return_renderer_observations=True
                )

            # PR #531 Round-45 regressions (review 6349392643):
            # (a) Conditional overwrite `if (flag) n = 1;` breaks auto-sizing proof (4928112670):
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawCondOverwriteLenBad(int flag) {\n"
                "    struct Text th;\n"
                "    const char *s = GetStringFromIndex(1);\n"
                "    int n = GetStringTextLen(s);\n"
                "    if (flag)\n"
                "        n = 1;\n"
                "    InitText(&th, (n + 7) >> 3);\n"
                "    Text_DrawString(&th, s);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved Text allocation width"):
                validate_compiled_references(
                    ctx, target_count=16, return_renderer_observations=True
                )

            # (b) Conditional string reassignment `if (flag) s = GetStringFromIndex(2);` fails payload proof (4928112724):
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawCondReassignStrBad(int flag) {\n"
                "    struct Text th;\n"
                "    const char *s = GetStringFromIndex(1);\n"
                "    int n = GetStringTextLen(s);\n"
                "    if (flag)\n"
                "        s = GetStringFromIndex(2);\n"
                "    InitText(&th, (n + 7) >> 3);\n"
                "    Text_DrawString(&th, s);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved Text allocation width"):
                validate_compiled_references(
                    ctx, target_count=16, return_renderer_observations=True
                )

            # (c) Auto-sized handle with cursor=8 fails closed, and InitSpriteText with cursor=248 enforces 8px (4928112773):
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawAutoSizedCursorOverrunBad(void) {\n"
                "    struct Text th;\n"
                "    const char *s = GetStringFromIndex(1);\n"
                "    int n = GetStringTextLen(s);\n"
                "    InitText(&th, (n + 7) >> 3);\n"
                "    Text_SetCursor(&th, 8);\n"
                "    Text_DrawString(&th, s);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unproven Text cursor/remaining capacity"):
                validate_compiled_references(
                    ctx, target_count=16, return_renderer_observations=True
                )

            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawSpriteCursorTight(struct Text *sp) {\n"
                "    InitSpriteText(sp);\n"
                "    Text_SetCursor(sp, 248);\n"
                "    Text_DrawString(sp, GetStringFromIndex(1));\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r45c = validate_compiled_references(
                ctx, target_count=16, return_renderer_observations=True
            )
            # InitSpriteText allocates 32*8=256px, and native u8 Text.x caps at 255 -> 255 - 248 = 7px (4934111963).
            self.assertEqual(robs_r45c["direct_system_widths"].get(1), 7)

            # PR #531 Round-46 regressions (review 6350303451):
            # (a) Alternative sizing path replacing width with another string fails closed (4928851626):
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawAltSizingPathBad(int flag) {\n"
                "    struct Text th;\n"
                "    const char *s1 = GetStringFromIndex(1);\n"
                "    const char *s2 = GetStringFromIndex(2);\n"
                "    int n = GetStringTextLen(s1);\n"
                "    if (flag)\n"
                "        n = GetStringTextLen(s2);\n"
                "    InitText(&th, (n + 7) >> 3);\n"
                "    Text_DrawString(&th, s1);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved Text allocation width"):
                validate_compiled_references(
                    ctx, target_count=16, return_renderer_observations=True
                )

            # (b) InitText(&th, strlen(s)) records direct_system_strlen_ids, admits 6px <= 8px,
            # and rejects 12px > 8px 1-byte glyph (4928851693, 4929330552):
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n#include <string.h>\n'
                "void DrawStrlenSized(void) {\n"
                "    struct Text th;\n"
                "    const char *s = GetStringFromIndex(1);\n"
                "    InitText(&th, strlen(s));\n"
                "    Text_DrawString(&th, s);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r46b = validate_compiled_references(
                ctx, target_count=16, return_renderer_observations=True
            )
            self.assertIn(1, robs_r46b["direct_system_strlen_ids"])
            fit_sys_widths = {c: 6 for c in range(0x20, 0x80)}
            fit_metrics = {
                "ascii": {"system": fit_sys_widths, "talk": fit_sys_widths},
                "cjk": {},
            }
            wide_sys_widths = {c: (12 if c == ord("A") else 6) for c in range(0x20, 0x80)}
            wide_metrics = {
                "ascii": {"system": wide_sys_widths, "talk": wide_sys_widths},
                "cjk": {},
            }
            # Positive control: 6px 'A' fits in strlen("A")*8 == 8px!
            isolated_kwargs = dict(
                repo_root=ROOT,
                locale="en",
                target_payloads=[b"\x00", b"A\x00"],
                registry=registry,
                compiled_models={},
                compiled_direct_system={1: ("DrawStrlenSized",)},
                compiled_direct_single_line_system={1: ("DrawStrlenSized",)},
                compiled_direct_system_strlen_ids=robs_r46b["direct_system_strlen_ids"],
                compiled_direct_talk={},
                compiled_direct_talk_single_line={},
                compiled_direct_box={},
                compiled_direct_helpbox={},
                compiled_direct_cg={},
                compiled_direct_subtitle={},
                compiled_ending_targets=(),
                compiled_choice_pairs=(),
                rewrite=False,
                native_english=False,
            )
            apply_width_contract(**isolated_kwargs, font_metrics=fit_metrics)
            # Negative control: 12px 'A' overflows 8px strlen allocation (assert exact 12px vs 8px)!
            with self.assertRaisesRegex(TextWidthContractError, r"12px.*8px"):
                apply_width_contract(**isolated_kwargs, font_metrics=wide_metrics)

            # PR #531 Round-47 regressions (review 6350974232):
            # (a) Intervening GetStringFromIndex(2) invalidates shared-cache sizing proof for s (4929330306):
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawStaleCacheSizeBad(void) {\n"
                "    struct Text th;\n"
                "    const char *s = GetStringFromIndex(1);\n"
                "    GetStringFromIndex(2);\n"
                "    int n = GetStringTextLen(s);\n"
                "    InitText(&th, (n + 7) >> 3);\n"
                "    Text_DrawString(&th, GetStringFromIndex(1));\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved Text allocation width"):
                validate_compiled_references(
                    ctx, target_count=16, return_renderer_observations=True
                )

            # (b) Copied message pointer `q = s` retains 16px Text_DrawString renderer bound (4929330385):
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawCopiedStrAlias(void) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 2);\n"
                "    const char *s = GetStringFromIndex(1);\n"
                "    const char *q = s;\n"
                "    Text_DrawString(&th, q);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r47b = validate_compiled_references(
                ctx, target_count=16, return_renderer_observations=True
            )
            self.assertEqual(robs_r47b["direct_system_widths"].get(1), 16)

            # (c) Two nested ChoiceEntryInfo[2] members inside one struct produce BOTH choice pairs (4929330461):
            src_a.write_text(
                '#include "global.h"\n#include "scene.h"\n'
                "struct TwoChoices { struct ChoiceEntryInfo a[2]; struct ChoiceEntryInfo b[2]; };\n"
                "const struct TwoChoices gTwoChoices = {\n"
                "    .a = { { .msgid = 1 }, { .msgid = 2 } },\n"
                "    .b = { { .msgid = 3 }, { .msgid = 4 } },\n"
                "};\n",
                encoding="ascii",
            )
            _, _, robs_r47c = validate_compiled_references(
                ctx, target_count=16, return_renderer_observations=True
            )
            self.assertIn((1, 2), robs_r47c["choice_entry_pairs"])
            self.assertIn((3, 4), robs_r47c["choice_entry_pairs"])

            # (c) GetStringTextCenteredPos(8, "") does not match drawn GetStringFromIndex(1) (4928851751):
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawMismatchedCenterBad(void) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 1);\n"
                '    Text_InsertDrawString(&th, GetStringTextCenteredPos(8, ""), 0, GetStringFromIndex(1));\n'
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unproven Text cursor/remaining capacity"):
                validate_compiled_references(
                    ctx, target_count=16, return_renderer_observations=True
                )

            # (d) Repeated Text_DrawString(&th, s) on single-measured auto-sized handle fails closed (4928851793):
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawRepeatedAutoSizedBad(void) {\n"
                "    struct Text th;\n"
                "    const char *s = GetStringFromIndex(1);\n"
                "    int n = GetStringTextLen(s);\n"
                "    InitText(&th, (n + 7) >> 3);\n"
                "    Text_DrawString(&th, s);\n"
                "    Text_DrawString(&th, s);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unproven Text cursor/remaining capacity"):
                validate_compiled_references(
                    ctx, target_count=16, return_renderer_observations=True
                )

            # (e) SUBTITLE width does NOT reset at [2NL] (0x02): 198px + [2NL] + 204px = 402px > 384px fails (4928851905):
            sub_metrics = WidthMetrics(
                locale="en",
                style="system",
                ascii_widths={c: 6 for c in range(0x20, 0x80)},
                cjk_widths={},
                native_english=True,
            )
            # 33 * 6 = 198px, 34 * 6 = 204px -> total 402px > 384px subtitle limit!
            sub_payload = (b"W" * 33) + b"\x02" + (b"W" * 34) + b"\x00"
            with self.assertRaisesRegex(TextWidthContractError, "width|exceed|384"):
                validate_payload_width(
                    sub_payload,
                    metrics=sub_metrics,
                    max_pixels=384,
                    source_name="subtitle_2nl_overflow",
                    renderer=TextRenderer.SUBTITLE,
                )

            # (f) Round-48 (4929607651): GetStringTextLen measured in talk font then drawn in system font fails closed:
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawFontSwapBad(void) {\n"
                "    struct Text th;\n"
                "    const char *s = GetStringFromIndex(1);\n"
                "    SetTextFontGlyphs(1);\n"
                "    int n = GetStringTextLen(s);\n"
                "    SetTextFontGlyphs(0);\n"
                "    InitText(&th, (n + 7) >> 3);\n"
                "    Text_DrawString(&th, s);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved Text allocation width"):
                validate_compiled_references(
                    ctx, target_count=16, return_renderer_observations=True
                )

            # (g) Round-48 (4929607766): InitText / PutDrawText / PutDrawTextCentered reject u8 tile_width > 255:
            for bad_tw_src in (
                'void DrawTwWrapInit(void) { struct Text th; InitText(&th, 256); Text_DrawString(&th, GetStringFromIndex(1)); }\n',
                'void DrawTwWrapPut(u16 *tm) { PutDrawText(NULL, tm, 0, 0, 256, GetStringFromIndex(1)); }\n',
                'void DrawTwWrapCen(void) { struct Text th; PutDrawTextCentered(&th, 0, 0, GetStringFromIndex(1), 256); }\n',
            ):
                src_a.write_text('#include "global.h"\n#include "fontgrp.h"\n#include "bmlib.h"\n' + bad_tw_src, encoding="ascii")
                with self.assertRaisesRegex(CompiledInputError, "out-of-range Text allocation/cursor"):
                    validate_compiled_references(
                        ctx, target_count=16, return_renderer_observations=True
                    )

            # (h) Round-48 (4929607825): ternary assignment propagates renderer/width cap to BOTH arms:
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawTernaryBothArms(int flag) {\n"
                "    struct Text th;\n"
                "    const char *s = flag ? GetStringFromIndex(1) : GetStringFromIndex(2);\n"
                "    InitText(&th, 2);\n"
                "    Text_DrawString(&th, s);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r48h = validate_compiled_references(
                ctx, target_count=16, return_renderer_observations=True
            )
            self.assertEqual(robs_r48h["direct_system_widths"].get(1), 16)
            self.assertEqual(robs_r48h["direct_system_widths"].get(2), 16)
            self.assertIn(1, robs_r48h["direct_single_line_system"])
            self.assertIn(2, robs_r48h["direct_single_line_system"])

            # (i) Round-48 (4929607896): standalone GetStringFromIndex(2) overwriting shared sMsgString
            #     inherits downstream Text_DrawString(&th, s) / alias q constraints:
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawOverwriteCache(void) {\n"
                "    struct Text th;\n"
                "    const char *s = GetStringFromIndex(1);\n"
                "    const char *q = s;\n"
                "    InitText(&th, 1);\n"
                "    GetStringFromIndex(2);\n"
                "    Text_DrawString(&th, q);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r48i = validate_compiled_references(
                ctx, target_count=16, return_renderer_observations=True
            )
            self.assertEqual(robs_r48i["direct_system_widths"].get(2), 8)
            self.assertIn(2, robs_r48i["direct_single_line_system"])

            # (j) Round-49 (4930225460) + Round-50 (4932018013): Text_DrawStringASCII records per-consumer
            #     bytewise-ASCII constraints (style + allocation paired together) and preserves bytewise
            #     rendering semantics on localized UTF-8 profiles (3-byte CJK = 3x'?'):
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawAsciiCap(void) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 2);\n"
                "    Text_DrawStringASCII(&th, GetStringFromIndex(1));\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r49j = validate_compiled_references(
                ctx, target_count=16, return_renderer_observations=True
            )
            self.assertNotIn(1, robs_r49j["direct_system_widths"])
            self.assertNotIn(1, robs_r49j["direct_single_line_system"])
            ascii_r49j = robs_r49j["direct_ascii_constraints"].get(1, ())
            self.assertEqual(len(ascii_r49j), 1)
            self.assertEqual(ascii_r49j[0].style, "system")
            self.assertEqual(ascii_r49j[0].max_pixels, 16)
            self.assertEqual(ascii_r49j[0].max_lines, 1)
            self.assertTrue(ascii_r49j[0].bytewise_ascii)
            # In a UTF-8 localized profile where CJK '古' is 12px but '?' is 6px, Text_DrawStringASCII
            # draws 3 bytes as '???' = 18px > 16px allocation!
            zh_ascii_m = WidthMetrics(
                locale="zh-Hans",
                style="system",
                ascii_widths={c: 6 for c in range(0x20, 0x80)},
                cjk_widths={ord("古"): 12},
                native_english=False,
            )
            with self.assertRaisesRegex(TextWidthContractError, "18px.*16px"):
                validate_payload_width(
                    "古".encode("utf-8") + b"\x00",
                    metrics=zh_ascii_m,
                    max_pixels=16,
                    source_name="ascii_utf8_bytewise",
                    renderer=TextRenderer.TEXT,
                    bytewise_ascii=True,
                )

            # (k) Round-49 (4930225521): helper call that transitively decodes GetStringFromIndex(2)
            #     invalidates auto-sizing proof AND receives fixed-size allocation constraints:
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "static void DecodeOther(void) { (void)GetStringFromIndex(2); }\n"
                "void DrawAutoHelperOverwriteBad(void) {\n"
                "    struct Text th;\n"
                "    const char *s = GetStringFromIndex(1);\n"
                "    int n = GetStringTextLen(s);\n"
                "    InitText(&th, (n + 7) >> 3);\n"
                "    DecodeOther();\n"
                "    Text_DrawString(&th, s);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved Text allocation width"):
                validate_compiled_references(
                    ctx, target_count=16, return_renderer_observations=True
                )
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "static void DecodeOtherFixed(void) { (void)GetStringFromIndex(2); }\n"
                "void DrawFixedHelperOverwrite(void) {\n"
                "    struct Text th;\n"
                "    const char *s = GetStringFromIndex(1);\n"
                "    InitText(&th, 1);\n"
                "    DecodeOtherFixed();\n"
                "    Text_DrawString(&th, s);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r49k = validate_compiled_references(
                ctx, target_count=16, return_renderer_observations=True
            )
            self.assertEqual(robs_r49k["direct_system_widths"].get(2), 8)
            self.assertIn(2, robs_r49k["direct_single_line_system"])

            # (l) Round-49 (4930225571): active Talk font propagates across helper calls (caller->callee AND callee->caller):
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "static void HelperDrawEntry(void) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 2);\n"
                "    Text_DrawString(&th, GetStringFromIndex(1));\n"
                "}\n"
                "static void HelperSwitchTalk(void) { SetTextFontGlyphs(1); }\n"
                "void CallerSetsTalkThenDraws(void) {\n"
                "    SetTextFontGlyphs(1);\n"
                "    HelperDrawEntry();\n"
                "}\n"
                "void CallerUsesTalkHelper(void) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 3);\n"
                "    HelperSwitchTalk();\n"
                "    Text_DrawString(&th, GetStringFromIndex(2));\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r49l = validate_compiled_references(
                ctx, target_count=16, return_renderer_observations=True
            )
            self.assertEqual(robs_r49l["direct_talk_single_line_widths"].get(1), 16)
            self.assertIn(1, robs_r49l["direct_talk_single_line"])
            self.assertEqual(robs_r49l["direct_talk_single_line_widths"].get(2), 24)
            self.assertIn(2, robs_r49l["direct_talk_single_line"])

            # PR #531 Round-50 regressions (4932018013, 4932018109):
            # (m) Shared message ID used by BOTH Text_DrawStringASCII (32px) AND Text_DrawString (16px)
            #     preserves each consumer's (mode, style, allocation) independently: a shared
            #     payload `A[.]A` measuring 18px bytewise (`A`+`?`+`A`) and 12px localized (`A`+`A`)
            #     PASSES when both fit, and FAILS if either allocation is narrowed (ASCII -> 16px
            #     or localized -> 8px), for both System and Talk fonts; meanwhile visible multibyte
            #     CJK (`日`/`古`) is rejected for any bytewise-ASCII consumer even at 32px (4940283006).
            ja_shared_font_metrics = _synthetic_font_metrics(
                ascii_system={c: 6 for c in range(0x20, 0x80)},
                ascii_talk={c: 6 for c in range(0x20, 0x80)},
                ja_system={ord("古"): 12, ord("日"): 12},
                ja_talk={ord("古"): 12, ord("日"): 12},
            )
            ja_shared_payloads = (
                b"\x00",
                b"A\x1fA\x00",
                b"A\x1fA\x00",
            )

            def _apply_from_robs(robs_cur: dict, payloads=ja_shared_payloads) -> None:
                apply_width_contract(
                    repo_root=ROOT,
                    locale="ja",
                    target_payloads=payloads,
                    registry=registry,
                    fallback_payloads=(b"\x00", b"ok\x00", b"ok\x00"),
                    compiled_models={},
                    compiled_direct_system=robs_cur["direct_system"],
                    compiled_direct_system_widths=robs_cur["direct_system_widths"],
                    compiled_direct_system_strlen_ids=robs_cur["direct_system_strlen_ids"],
                    compiled_direct_ascii_constraints=robs_cur["direct_ascii_constraints"],
                    compiled_direct_system_max_lines=robs_cur["direct_system_max_lines"],
                    compiled_direct_single_line_system=robs_cur["direct_single_line_system"],
                    compiled_direct_talk=robs_cur["direct_talk"],
                    compiled_direct_talk_single_line=robs_cur["direct_talk_single_line"],
                    compiled_direct_talk_single_line_widths=robs_cur["direct_talk_single_line_widths"],
                    compiled_choice_pairs=(),
                    compiled_direct_box={},
                    compiled_direct_helpbox={},
                    compiled_direct_cg={},
                    compiled_direct_cg_widths={},
                    compiled_direct_subtitle={},
                    compiled_ending_targets=(),
                    compiled_ending_title_targets=(),
                    compiled_ending_body_targets=(),
                    compiled_helpbox_max_lines={},
                    fixed_label_ids=(),
                    description_target_ids=(),
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=ja_shared_font_metrics,
                    rewrite=False,
                    native_english=False,
                )

            # Both System (ID 1) and Talk (ID 2) shared IDs: ASCII=32px (>=18px) + localized=16px (>=12px) -> PASS!
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawSharedOk(void) {\n"
                "    struct Text th_ascii, th_loc, th_tk_ascii, th_tk_loc;\n"
                "    InitText(&th_ascii, 4);\n"
                "    Text_DrawStringASCII(&th_ascii, GetStringFromIndex(1));\n"
                "    InitText(&th_loc, 2);\n"
                "    Text_DrawString(&th_loc, GetStringFromIndex(1));\n"
                "    SetTextFontGlyphs(1);\n"
                "    InitText(&th_tk_ascii, 4);\n"
                "    Text_DrawStringASCII(&th_tk_ascii, GetStringFromIndex(2));\n"
                "    InitText(&th_tk_loc, 2);\n"
                "    Text_DrawString(&th_tk_loc, GetStringFromIndex(2));\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r50_ok = validate_compiled_references(
                ctx, target_count=16, return_renderer_observations=True
            )
            self.assertEqual(robs_r50_ok["direct_system_widths"].get(1), 16)
            self.assertEqual(robs_r50_ok["direct_talk_single_line_widths"].get(2), 16)
            self.assertEqual(robs_r50_ok["direct_ascii_constraints"][1][0].style, "system")
            self.assertEqual(robs_r50_ok["direct_ascii_constraints"][1][0].max_pixels, 32)
            self.assertEqual(robs_r50_ok["direct_ascii_constraints"][2][0].style, "talk")
            self.assertEqual(robs_r50_ok["direct_ascii_constraints"][2][0].max_pixels, 32)
            _apply_from_robs(robs_r50_ok)
            # Round-59 (4940283006): visible multibyte Japanese '日' MUST fail qualification
            # for a bytewise-ASCII consumer even when ASCII=32px >= 18px!
            with self.assertRaisesRegex(
                TextWidthContractError, r"U\+65E5.*Text_DrawStringASCII"
            ):
                _apply_from_robs(
                    robs_r50_ok,
                    payloads=(
                        b"\x00",
                        "日".encode("utf-8") + b"\x00",
                        b"A\x1fA\x00",
                    ),
                )
            # Also exercise full build_game_catalog -> compiled_inputs -> build -> width_contract wiring!
            shared_fix = _write_minimal_fixture(
                work / "r50_shared_fix",
                en_texts=[
                    ("MSG_000", "[X]"),
                    ("MSG_001", "Ok[X]"),
                    ("MSG_002", "Ok[X]"),
                ],
                ja_texts=["あ", "A[CTRL:001F]A", "A[CTRL:001F]A"],
            )
            r50_build = build_game_catalog(
                english_texts_path=shared_fix["texts"],
                english_definitions_path=shared_fix["defs"],
                ja_indexed_path=shared_fix["ja_indexed"],
                ja_raw_path=shared_fix["ja_raw"],
                zh_indexed_path=shared_fix["zh_indexed"],
                zh_raw_path=shared_fix["zh_raw"],
                mapping_path=shared_fix["mapping"],
                target_header_path=shared_fix["header"],
                fixed_width_aliases_path=shared_fix["aliases"],
                event_root_path=shared_fix["events"],
                font_metrics=ja_shared_font_metrics,
                compile_context_path=ctx,
                enabled_locales=("ja",),
                ja_raw_expected_repository=None,
                ja_raw_expected_revision=None,
            )
            self.assertEqual(r50_build.report["width_validation"]["ja"]["target_count"], 3)

            # Narrow ASCII allocation to 16px (< 18px bytewise) while localized stays 16px -> FAIL!
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawSharedNarrowAscii(void) {\n"
                "    struct Text th_ascii, th_loc;\n"
                "    InitText(&th_ascii, 2);\n"
                "    Text_DrawStringASCII(&th_ascii, GetStringFromIndex(1));\n"
                "    InitText(&th_loc, 2);\n"
                "    Text_DrawString(&th_loc, GetStringFromIndex(1));\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r50_bad_ascii = validate_compiled_references(
                ctx, target_count=16, return_renderer_observations=True
            )
            with self.assertRaisesRegex(TextWidthContractError, r"18px.*16px"):
                _apply_from_robs(robs_r50_bad_ascii)
            with self.assertRaisesRegex(GameCatalogError, r"18px.*16px"):
                build_game_catalog(
                    english_texts_path=shared_fix["texts"],
                    english_definitions_path=shared_fix["defs"],
                    ja_indexed_path=shared_fix["ja_indexed"],
                    ja_raw_path=shared_fix["ja_raw"],
                    zh_indexed_path=shared_fix["zh_indexed"],
                    zh_raw_path=shared_fix["zh_raw"],
                    mapping_path=shared_fix["mapping"],
                    target_header_path=shared_fix["header"],
                    fixed_width_aliases_path=shared_fix["aliases"],
                    event_root_path=shared_fix["events"],
                    font_metrics=ja_shared_font_metrics,
                    compile_context_path=ctx,
                    enabled_locales=("ja",),
                    ja_raw_expected_repository=None,
                    ja_raw_expected_revision=None,
                )

            # Narrow localized allocation to 8px (< 12px localized) while ASCII stays 32px -> FAIL!
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawSharedNarrowLocalized(void) {\n"
                "    struct Text th_ascii, th_loc;\n"
                "    InitText(&th_ascii, 4);\n"
                "    Text_DrawStringASCII(&th_ascii, GetStringFromIndex(1));\n"
                "    InitText(&th_loc, 1);\n"
                "    Text_DrawString(&th_loc, GetStringFromIndex(1));\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r50_bad_loc = validate_compiled_references(
                ctx, target_count=16, return_renderer_observations=True
            )
            with self.assertRaisesRegex(TextWidthContractError, r"12px.*8px"):
                _apply_from_robs(robs_r50_bad_loc)

            # Narrow Talk-font ASCII allocation to 16px while Talk localized stays 16px -> FAIL!
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawSharedNarrowTalkAscii(void) {\n"
                "    struct Text th_tk_ascii, th_tk_loc;\n"
                "    SetTextFontGlyphs(1);\n"
                "    InitText(&th_tk_ascii, 2);\n"
                "    Text_DrawStringASCII(&th_tk_ascii, GetStringFromIndex(2));\n"
                "    InitText(&th_tk_loc, 2);\n"
                "    Text_DrawString(&th_tk_loc, GetStringFromIndex(2));\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r50_bad_tk_ascii = validate_compiled_references(
                ctx, target_count=16, return_renderer_observations=True
            )
            with self.assertRaisesRegex(TextWidthContractError, r"18px.*16px"):
                _apply_from_robs(robs_r50_bad_tk_ascii)

            # (n) Round-50 (4932018109): bytewise_ascii applies consistently to controls,
            #     substitutions, NUL/LF termination, and U+3000 spacing!
            from scripts.localization.game_locales.width_contract import SubstitutionBounds

            zh_r50_ascii = {c: 6 for c in range(0x20, 0x80)}
            zh_r50_ascii[0x20] = 4
            zh_r50_m = WidthMetrics(
                locale="zh-Hans",
                style="system",
                ascii_widths=zh_r50_ascii,
                cjk_widths={ord("古"): 12},
                native_english=False,
            )
            # 20 'A's + interior [.] (0x1F) + 20 'A's = 246px > 240px under bytewise_ascii=True!
            with self.assertRaisesRegex(TextWidthContractError, r"246px.*240px"):
                validate_payload_width(
                    b"A" * 20 + b"\x1f" + b"A" * 20 + b"\x00",
                    metrics=zh_r50_m,
                    max_pixels=240,
                    source_name="ascii_interior_dot",
                    renderer=TextRenderer.TEXT,
                    bytewise_ascii=True,
                )
            self.assertEqual(
                validate_payload_width(
                    b"A" * 20 + b"\x1f" + b"A" * 20 + b"\x00",
                    metrics=zh_r50_m,
                    max_pixels=246,
                    source_name="ascii_interior_dot_exact",
                    renderer=TextRenderer.TEXT,
                    bytewise_ascii=True,
                ),
                {"line_count": 1, "max_line_width": 246},
            )
            # Trailing [.] (0x1F) before [X] is stripped by SetLocalizedMsgTerminator -> 240px fits!
            self.assertEqual(
                validate_payload_width(
                    b"A" * 40 + b"\x1f\x00",
                    metrics=zh_r50_m,
                    max_pixels=240,
                    source_name="ascii_trailing_dot",
                    renderer=TextRenderer.TEXT,
                    bytewise_ascii=True,
                ),
                {"line_count": 1, "max_line_width": 240},
            )
            # Substitutions ([Tact] 0x80 0x20, userString 0x80 0x06) draw raw bytes, NOT expanded!
            sub_bounds = SubstitutionBounds(tact_px=100, tact_scalars=(ord("A"),))
            self.assertEqual(
                validate_payload_width(
                    b"A" * 20 + b"\x80\x20" + b"A" * 20 + b"\x00",
                    metrics=zh_r50_m,
                    max_pixels=250,
                    source_name="ascii_raw_tact",
                    renderer=TextRenderer.TEXT,
                    substitution_bounds=sub_bounds,
                    bytewise_ascii=True,
                ),
                {"line_count": 1, "max_line_width": 250},
            )
            self.assertEqual(
                validate_payload_width(
                    b"A\x80\x06B\x00",
                    metrics=zh_r50_m,
                    max_pixels=24,
                    source_name="ascii_raw_userstring",
                    renderer=TextRenderer.TEXT,
                    substitution_bounds=sub_bounds,
                    bytewise_ascii=True,
                ),
                {"line_count": 1, "max_line_width": 24},
            )
            # LF (0x01) and NUL (0x00) termination (standalone and embedded inside 0x80 0x00/0x01):
            self.assertEqual(
                validate_payload_width(
                    b"A" * 20 + b"\x01" + b"A" * 20 + b"\x00",
                    metrics=zh_r50_m,
                    max_pixels=120,
                    source_name="ascii_lf_split",
                    renderer=TextRenderer.TEXT,
                    bytewise_ascii=True,
                ),
                {"line_count": 2, "max_line_width": 120},
            )
            with self.assertRaisesRegex(TextWidthContractError, r"exceeding 1-row capacity"):
                validate_payload_width(
                    b"A" * 20 + b"\x01" + b"A" * 20 + b"\x00",
                    metrics=zh_r50_m,
                    max_pixels=240,
                    max_lines=1,
                    source_name="ascii_lf_single_line",
                    renderer=TextRenderer.TEXT,
                    bytewise_ascii=True,
                )
            self.assertEqual(
                validate_payload_width(
                    b"A" * 39 + b"\x80\x00\x41" + b"B" * 30 + b"\x00",
                    metrics=zh_r50_m,
                    max_pixels=240,
                    max_lines=1,
                    source_name="ascii_embedded_nul",
                    renderer=TextRenderer.TEXT,
                    bytewise_ascii=True,
                ),
                {"line_count": 1, "max_line_width": 240},
            )
            self.assertEqual(
                validate_payload_width(
                    b"A" * 39 + b"\x80\x01\x41\x00",
                    metrics=zh_r50_m,
                    max_pixels=240,
                    source_name="ascii_embedded_lf",
                    renderer=TextRenderer.TEXT,
                    bytewise_ascii=True,
                ),
                {"line_count": 2, "max_line_width": 240},
            )
            # U+3000 spacing special case (16px atomic under FE8_TEXT_UTF8_ENABLED):
            self.assertEqual(
                validate_payload_width(
                    ("A" * 20 + "\u3000" + "A" * 17).encode("utf-8") + b"\x00",
                    metrics=zh_r50_m,
                    max_pixels=240,
                    source_name="ascii_u3000_fit",
                    renderer=TextRenderer.TEXT,
                    bytewise_ascii=True,
                ),
                {"line_count": 1, "max_line_width": 238},
            )
            with self.assertRaisesRegex(TextWidthContractError, r"244px.*240px"):
                validate_payload_width(
                    ("A" * 20 + "\u3000" + "A" * 18).encode("utf-8") + b"\x00",
                    metrics=zh_r50_m,
                    max_pixels=240,
                    source_name="ascii_u3000_over",
                    renderer=TextRenderer.TEXT,
                    bytewise_ascii=True,
                )

    def test_round51_short_circuit_dynamic_alloc_cross_tu_getter_cg_choice_and_strlen_isolation(
        self,
    ) -> None:
        """PR #531 Round-51 regressions (4932778220, 4932778315, 4932778392, 4932778490, 4932931079, 4932931189)."""
        from scripts.localization.game_catalog.compiled_inputs import (
            CompiledInputError,
            validate_compiled_references,
        )
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
        )
        from scripts.localization.game_locales.width_contract import validate_payload_width

        compiler = shutil.which("arm-none-eabi-gcc")
        if compiler is None:
            self.skipTest("arm-none-eabi-gcc is required for compiled renderer observations")
        registry = load_width_registry(REGISTRY_PATH)

        with tempfile.TemporaryDirectory(prefix="pr531-r51-") as tmp:
            work = Path(tmp)
            src_a = work / "r51_a.c"
            src_b = work / "r51_b.c"
            src_c = work / "r51_c.c"
            u_a = _unit_dict(
                compiler,
                logical_source="src/r51_a.c",
                source_path=src_a,
                object_path=work / "r51_a.o",
                extra_flags=("-O0", "-g2"),
            )
            u_b = _unit_dict(
                compiler,
                logical_source="src/r51_b.c",
                source_path=src_b,
                object_path=work / "r51_b.o",
                extra_flags=("-O0", "-g2"),
            )
            u_c = _unit_dict(
                compiler,
                logical_source="src/r51_c.c",
                source_path=src_c,
                object_path=work / "r51_c.o",
                extra_flags=("-O0", "-g2"),
            )
            ctx_1 = _write_context(work / "ctx1.json", [u_a])
            ctx_2 = _write_context(work / "ctx2.json", [u_a, u_b])
            ctx_3 = _write_context(work / "ctx3.json", [u_a, u_b, u_c])

            # 1. Finding 4932778220: short-circuit `&&` and `||` SetEventSlotC callbacks are conditional,
            #    preserving incoming Slot-C values (rejecting 99) while unconditional SetEventSlotC overwrites!
            ev_hdr = (
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern volatile int gFlag;\n"
                "void SetBad99(struct EventEngineProc *proc) { (void)proc; SetEventSlotC(99); }\n"
            )
            ev_script_body = (
                "CONST_DATA EventScr EventScr_ShortCircuitSlotC[] = {\n"
                "    ASMC(SetBad99)\n"
                "    ASMC(MaybeSet1)\n"
                "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    TEXTEND\n"
                "    ENDA\n"
                "};\n"
            )
            # Adversarial (&&): incoming 99 survives when gFlag == 0 -> REJECTED!
            src_a.write_text(
                ev_hdr
                + "void MaybeSet1(struct EventEngineProc *proc) { (void)proc; gFlag && (SetEventSlotC(1), 1); }\n"
                + ev_script_body,
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, r"99|0x0063"):
                validate_compiled_references(ctx_1, target_count=4, return_renderer_observations=True)

            # Adversarial (||): incoming 99 survives when gFlag != 0 -> REJECTED!
            src_a.write_text(
                ev_hdr
                + "void MaybeSet1(struct EventEngineProc *proc) { (void)proc; gFlag || (SetEventSlotC(1), 1); }\n"
                + ev_script_body,
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, r"99|0x0063"):
                validate_compiled_references(ctx_1, target_count=4, return_renderer_observations=True)

            # Positive control: unconditional SetEventSlotC(1) overwrites prior 99 -> ADMITTED!
            src_a.write_text(
                ev_hdr
                + "void MaybeSet1(struct EventEngineProc *proc) { (void)proc; SetEventSlotC(1); }\n"
                + ev_script_body,
                encoding="ascii",
            )
            _, _, robs_r51_sc_ok = validate_compiled_references(
                ctx_1, target_count=4, return_renderer_observations=True
            )
            self.assertIn(1, robs_r51_sc_ok["direct_talk"])

            # 2. Finding 4932778315: dynamic InitText tile-width expressions enforce 1..255 u8 bounds
            #    against selected payload metrics (both `n / 8 + 255`, `(n + 7) >> 3`, and `strlen(s)`).
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawOverflowAutoTile(void) {\n"
                "    struct Text th;\n"
                "    const char *s = GetStringFromIndex(1);\n"
                "    int n = GetStringTextLen(s);\n"
                "    InitText(&th, n / 8 + 255);\n"
                "    Text_DrawString(&th, s);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r51_dyn = validate_compiled_references(
                ctx_1, target_count=4, return_renderer_observations=True
            )
            self.assertIn(1, robs_r51_dyn["direct_text_constraints"])
            dyn_c = robs_r51_dyn["direct_text_constraints"][1][0]
            self.assertEqual(dyn_c.dynamic_allocs[0].kind, "auto_div8")
            self.assertEqual(dyn_c.dynamic_allocs[0].const_px, 2040)

            def _apply_dyn(robs_cur: dict, payloads: Sequence[bytes], fmetrics: dict) -> None:
                apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=payloads,
                    registry=registry,
                    compiled_models={},
                    compiled_direct_system=robs_cur["direct_system"],
                    compiled_direct_system_widths=robs_cur["direct_system_widths"],
                    compiled_direct_system_strlen_ids=robs_cur["direct_system_strlen_ids"],
                    compiled_direct_ascii_constraints=robs_cur["direct_ascii_constraints"],
                    compiled_direct_text_constraints=robs_cur["direct_text_constraints"],
                    compiled_direct_system_max_lines=robs_cur["direct_system_max_lines"],
                    compiled_direct_single_line_system=robs_cur["direct_single_line_system"],
                    compiled_direct_talk=robs_cur["direct_talk"],
                    compiled_direct_talk_single_line=robs_cur["direct_talk_single_line"],
                    compiled_direct_talk_single_line_widths=robs_cur["direct_talk_single_line_widths"],
                    compiled_choice_pairs=(),
                    compiled_direct_box={},
                    compiled_direct_helpbox={},
                    compiled_direct_cg={},
                    compiled_direct_cg_widths={},
                    compiled_direct_subtitle={},
                    compiled_ending_targets=(),
                    compiled_ending_title_targets=(),
                    compiled_ending_body_targets=(),
                    compiled_helpbox_max_lines={},
                    fixed_label_ids=(),
                    description_target_ids=(),
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=fmetrics,
                    rewrite=False,
                    native_english=False,
                )

            m_7px = _synthetic_font_metrics(
                ascii_system={c: 7 for c in range(0x20, 0x80)},
                ascii_talk={c: 7 for c in range(0x20, 0x80)},
            )
            m_8px = _synthetic_font_metrics(
                ascii_system={c: 8 for c in range(0x20, 0x80)},
                ascii_talk={c: 8 for c in range(0x20, 0x80)},
            )
            # Positive control: n == 7 -> 7 / 8 + 255 == 255 tiles -> PASS!
            _apply_dyn(robs_r51_dyn, (b"\x00", b"A\x00"), m_7px)
            # Adversarial: n == 8 -> 8 / 8 + 255 == 256 tiles (wraps to 0 in u8!) -> FAIL!
            with self.assertRaisesRegex(TextWidthContractError, r"256.*1\.\.255"):
                _apply_dyn(robs_r51_dyn, (b"\x00", b"A\x00"), m_8px)
            # Also exercise full build_game_catalog end-to-end wiring for dynamic 256-tile wrap!
            dyn_fix = _write_minimal_fixture(
                work / "r51_dyn_fix",
                en_texts=[("MSG_000", "[X]"), ("MSG_001", "A[X]"), ("MSG_002", "Ok[X]")],
                ja_texts=["あ", "A", "あ"],
            )
            with self.assertRaisesRegex(GameCatalogError, r"256.*1\.\.255"):
                build_game_catalog(
                    english_texts_path=dyn_fix["texts"],
                    english_definitions_path=dyn_fix["defs"],
                    ja_indexed_path=dyn_fix["ja_indexed"],
                    ja_raw_path=dyn_fix["ja_raw"],
                    zh_indexed_path=dyn_fix["zh_indexed"],
                    zh_raw_path=dyn_fix["zh_raw"],
                    mapping_path=dyn_fix["mapping"],
                    target_header_path=dyn_fix["header"],
                    fixed_width_aliases_path=dyn_fix["aliases"],
                    event_root_path=dyn_fix["events"],
                    font_metrics=m_8px,
                    compile_context_path=ctx_1,
                    enabled_locales=("ja",),
                    ja_raw_expected_repository=None,
                    ja_raw_expected_revision=None,
                )
            # Underflow: (n + 7) >> 3 on empty string (n == 0 -> 0 tiles) -> FAIL!
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawEmptyAutoTile(void) {\n"
                "    struct Text th;\n"
                "    const char *s = GetStringFromIndex(1);\n"
                "    int n = GetStringTextLen(s);\n"
                "    InitText(&th, (n + 7) >> 3);\n"
                "    Text_DrawString(&th, s);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r51_zero = validate_compiled_references(
                ctx_1, target_count=4, return_renderer_observations=True
            )
            with self.assertRaisesRegex(TextWidthContractError, r"0\.\.0.*1\.\.255"):
                _apply_dyn(robs_r51_zero, (b"\x00", b"\x00"), m_7px)
            # strlen(s) bounds: 0 bytes -> FAIL, 256 bytes (even with 0px glyphs!) -> FAIL, 1 byte -> PASS!
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n#include <string.h>\n'
                "void DrawStrlenBounds(void) {\n"
                "    struct Text th;\n"
                "    const char *s = GetStringFromIndex(1);\n"
                "    InitText(&th, strlen(s));\n"
                "    Text_DrawString(&th, s);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r51_sl = validate_compiled_references(
                ctx_1, target_count=4, return_renderer_observations=True
            )
            m_0px = _synthetic_font_metrics(
                ascii_system={c: 0 for c in range(0x20, 0x80)},
                ascii_talk={c: 0 for c in range(0x20, 0x80)},
            )
            _apply_dyn(robs_r51_sl, (b"\x00", b"A\x00"), m_7px)
            with self.assertRaisesRegex(TextWidthContractError, r"0 tiles.*1\.\.255"):
                _apply_dyn(robs_r51_sl, (b"\x00", b"\x00"), m_7px)
            with self.assertRaisesRegex(TextWidthContractError, r"256 tiles.*1\.\.255"):
                _apply_dyn(robs_r51_sl, (b"\x00", b"A" * 256 + b"\x00"), m_0px)

            # 3. Finding 4932778392: short-circuit `&&`/`||` resets and allocations are NOT dominating!
            for op_sym in ("&&", "||"):
                src_a.write_text(
                    '#include "global.h"\n#include "fontgrp.h"\n'
                    "extern volatile int gFlag;\n"
                    "void DrawShortCircuitReset(void) {\n"
                    "    struct Text th;\n"
                    "    InitText(&th, 2);\n"
                    "    Text_SetCursor(&th, 16);\n"
                    f"    gFlag {op_sym} (ClearText(&th), 1);\n"
                    "    Text_DrawString(&th, GetStringFromIndex(1));\n"
                    "}\n"
                    "void DrawShortCircuitAlloc(void) {\n"
                    "    struct Text th;\n"
                    "    InitText(&th, 1);\n"
                    f"    gFlag {op_sym} (InitText(&th, 10), 1);\n"
                    "    Text_DrawString(&th, GetStringFromIndex(2));\n"
                    "}\n",
                    encoding="ascii",
                )
                _, _, robs_r51_dom = validate_compiled_references(
                    ctx_1, target_count=4, return_renderer_observations=True
                )
                self.assertEqual(robs_r51_dom["direct_system_widths"].get(1), 0)
                self.assertEqual(robs_r51_dom["direct_system_widths"].get(2), 8)
                with self.assertRaisesRegex(TextWidthContractError, r"7px.*0px"):
                    _apply_dyn(robs_r51_dom, (b"\x00", b"A\x00", b"A\x00"), m_7px)

            # Adversarial: short-circuit ClearText after prior draw leaves cursor unproven -> FAIL CLOSED!
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "extern volatile int gFlag;\n"
                "void DrawShortCircuitAfterDraw(void) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 4);\n"
                '    Text_DrawString(&th, "x");\n'
                "    gFlag && (ClearText(&th), 1);\n"
                "    Text_DrawString(&th, GetStringFromIndex(1));\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unproven Text cursor/remaining capacity"):
                validate_compiled_references(ctx_1, target_count=4, return_renderer_observations=True)

            # Positive control: unconditional ClearText and InitText DO dominate!
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawUncondResetAndAlloc(void) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 2);\n"
                "    Text_SetCursor(&th, 16);\n"
                "    ClearText(&th);\n"
                "    Text_DrawString(&th, GetStringFromIndex(1));\n"
                "    InitText(&th, 1);\n"
                "    InitText(&th, 10);\n"
                "    Text_DrawString(&th, GetStringFromIndex(2));\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r51_dom_ok = validate_compiled_references(
                ctx_1, target_count=4, return_renderer_observations=True
            )
            self.assertEqual(robs_r51_dom_ok["direct_system_widths"].get(1), 16)
            self.assertEqual(robs_r51_dom_ok["direct_system_widths"].get(2), 80)

            # 4. Finding 4932778490: cross-TU global getter with only unresolved returns fails closed,
            #    while unrelated file-local `static` functions in other TUs are never confused!
            src_a.write_text(
                '#include "global.h"\n#include "helpbox.h"\n'
                "extern int PickMsg(int n);\n"
                "void CallCrossGetter(void) {\n"
                "    StartBoxDialogue(0, 0, PickMsg(0), 0);\n"
                "}\n",
                encoding="ascii",
            )
            src_b.write_text(
                '#include "global.h"\n'
                "int PickMsg(int n) { return n + 99; }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, r"globally defined getter PickMsg"):
                validate_compiled_references(ctx_2, target_count=3, return_renderer_observations=True)

            # Even if a third TU defines a same-named `static` finite getter, TU A's call still
            # resolves to TU B's global unresolved PickMsg and fails closed!
            src_c.write_text(
                '#include "global.h"\n#include "helpbox.h"\n'
                "static int PickMsg(void) { return 1; }\n"
                "void CallLocalStaticGetter(void) { StartBoxDialogue(0, 0, PickMsg(), 0); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, r"globally defined getter PickMsg"):
                validate_compiled_references(ctx_3, target_count=3, return_renderer_observations=True)

            # Positive control: an unrelated file-local `static` unresolved function in TU B
            # does NOT falsely reject an external call in TU A!
            src_a.write_text(
                '#include "global.h"\n#include "helpbox.h"\n'
                "extern int ExternalOnlyMsg(int n);\n"
                "void CallExternal(void) {\n"
                "    StartBoxDialogue(0, 0, ExternalOnlyMsg(0), 0);\n"
                "}\n",
                encoding="ascii",
            )
            src_b.write_text(
                '#include "global.h"\n'
                "static int ExternalOnlyMsg(int n) { return n + 99; }\n"
                "int KeepStaticAlive(int n) { return ExternalOnlyMsg(n); }\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx_2, target_count=3, return_renderer_observations=True)

            # 5. Finding 4932931079: auto-sized UTF-8 CG boxes validate thIndex against measured
            #    auto-size boxHeight (preserving stricter fixed height & keeping [2NL] as reset)!
            utf8_cg_metrics = WidthMetrics(
                locale="ja",
                style="talk",
                ascii_widths={c: 6 for c in range(0x20, 0x80)},
                cjk_widths={},
                native_english=False,
            )
            # Adversarial: "A[Yes][A]" * 6 passes height check (max_h=32px, boxHeight=4, displayed rows 0..1),
            # but [A] does NOT reset thIndex -> 2nd [Yes] reaches undisplayed thIndex=2 (>1)!
            with self.assertRaisesRegex(TextWidthContractError, r"thIndex.*2.*0\.\.1.*boxHeight=4"):
                validate_payload_width(
                    b"A\x18\x03" * 6 + b"\x00",
                    metrics=utf8_cg_metrics,
                    max_pixels=224,
                    source_name="cg_auto_yes_a_overflow",
                    renderer=TextRenderer.CG,
                    cg_auto_size=True,
                )
            # Adversarial: stricter fixed cg_box_height=2 (displayed row 0..0) is preserved alongside auto height=4!
            with self.assertRaisesRegex(TextWidthContractError, r"thIndex.*1.*0\.\.0.*boxHeight=2"):
                validate_payload_width(
                    b"A\x18\x03" * 2 + b"\x00",
                    metrics=utf8_cg_metrics,
                    max_pixels=224,
                    source_name="cg_auto_plus_stricter_fixed",
                    renderer=TextRenderer.CG,
                    cg_auto_size=True,
                    cg_box_height=2,
                )
            # Adversarial: stricter auto height=4 (displayed rows 0..1) is enforced even if fixed cg_box_height=6!
            with self.assertRaisesRegex(TextWidthContractError, r"thIndex.*2.*0\.\.1.*boxHeight=4"):
                validate_payload_width(
                    b"A\x18\x03" * 3 + b"\x00",
                    metrics=utf8_cg_metrics,
                    max_pixels=224,
                    source_name="cg_stricter_auto_plus_fixed6",
                    renderer=TextRenderer.CG,
                    cg_auto_size=True,
                    cg_box_height=6,
                )
            # Positive control: [2NL] DOES reset thIndex, and a 72px prompt sizes the
            # auto-sized box wide enough (>= 56px minimum choice cursor) so 6 pages pass!
            validate_payload_width(
                b"AAAAAAAAAAAA\x18\x02" * 6 + b"\x00",
                metrics=utf8_cg_metrics,
                max_pixels=224,
                source_name="cg_auto_yes_2nl_ok",
                renderer=TextRenderer.CG,
                cg_auto_size=True,
            )

            # 6. Finding 4932931189: strlen_sized is preserved per consumer/style, NEVER leaked across
            #    System and Talk consumers of the same message ID!
            mixed_metrics = _synthetic_font_metrics(
                ascii_system={c: 6 for c in range(0x20, 0x80)},
                ascii_talk={c: 9 for c in range(0x20, 0x80)},
            )
            # Positive mixed-consumer case: System uses strlen(s) (6px <= 8px) and Talk uses InitText(30) (9px <= 240px)!
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n#include <string.h>\n'
                "void DrawMixedSystemStrlenAndTalkFixed(void) {\n"
                "    struct Text th_sys, th_tk;\n"
                "    const char *s = GetStringFromIndex(1);\n"
                "    InitText(&th_sys, strlen(s));\n"
                "    Text_DrawString(&th_sys, s);\n"
                "    SetTextFontGlyphs(1);\n"
                "    InitText(&th_tk, 30);\n"
                "    Text_DrawString(&th_tk, GetStringFromIndex(1));\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r51_mix = validate_compiled_references(
                ctx_1, target_count=4, return_renderer_observations=True
            )
            self.assertEqual(robs_r51_mix["direct_talk_single_line_widths"].get(1), 240)
            self.assertEqual(len(robs_r51_mix["direct_text_constraints"][1]), 1)
            self.assertEqual(robs_r51_mix["direct_text_constraints"][1][0].style, "system")
            self.assertTrue(robs_r51_mix["direct_text_constraints"][1][0].strlen_sized)
            _apply_dyn(robs_r51_mix, (b"\x00", b"A\x00"), mixed_metrics)
            # Full build_game_catalog end-to-end verification for mixed System strlen + Talk fixed!
            mix_fix = _write_minimal_fixture(
                work / "r51_mix_fix",
                en_texts=[("MSG_000", "[X]"), ("MSG_001", "A[X]"), ("MSG_002", "Ok[X]")],
                ja_texts=["あ", "A", "あ"],
            )
            r51_mix_built = build_game_catalog(
                english_texts_path=mix_fix["texts"],
                english_definitions_path=mix_fix["defs"],
                ja_indexed_path=mix_fix["ja_indexed"],
                ja_raw_path=mix_fix["ja_raw"],
                zh_indexed_path=mix_fix["zh_indexed"],
                zh_raw_path=mix_fix["zh_raw"],
                mapping_path=mix_fix["mapping"],
                target_header_path=mix_fix["header"],
                fixed_width_aliases_path=mix_fix["aliases"],
                event_root_path=mix_fix["events"],
                font_metrics=mixed_metrics,
                compile_context_path=ctx_1,
                enabled_locales=("ja",),
                ja_raw_expected_repository=None,
                ja_raw_expected_revision=None,
            )
            self.assertEqual(r51_mix_built.report["width_validation"]["en"]["target_count"], 3)

            # Adversarial: Talk uses strlen(s) (9px > 8px -> FAIL!) while System uses InitText(30)!
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n#include <string.h>\n'
                "void DrawMixedSystemFixedAndTalkStrlen(void) {\n"
                "    struct Text th_sys, th_tk;\n"
                "    InitText(&th_sys, 30);\n"
                "    Text_DrawString(&th_sys, GetStringFromIndex(1));\n"
                "    SetTextFontGlyphs(1);\n"
                "    const char *s = GetStringFromIndex(1);\n"
                "    InitText(&th_tk, strlen(s));\n"
                "    Text_DrawString(&th_tk, s);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r51_mix_bad = validate_compiled_references(
                ctx_1, target_count=4, return_renderer_observations=True
            )
            self.assertEqual(robs_r51_mix_bad["direct_text_constraints"][1][0].style, "talk")
            self.assertNotIn(1, robs_r51_mix_bad["direct_system_strlen_ids"])
            with self.assertRaisesRegex(TextWidthContractError, r"9px.*8px"):
                _apply_dyn(robs_r51_mix_bad, (b"\x00", b"A\x00"), mixed_metrics)

    def test_round53_u8_text_cursor_wrap_elf_renderer_joins_and_helper_decoder_cache_overwrite(
        self,
    ) -> None:
        """PR #531 Review 6356988041 regressions (4934111963, 4934112071, 4934112147)."""
        from scripts.localization.game_catalog.compiled_inputs import (
            CompiledInputError,
            DynamicTileAlloc,
            RendererConstraint,
            extract_renderer_observations,
            validate_compiled_references,
        )
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
        )

        compiler = shutil.which("arm-none-eabi-gcc")
        if compiler is None:
            self.skipTest("arm-none-eabi-gcc is required for compiled renderer observations")
        registry = load_width_registry(REGISTRY_PATH)

        tmp_parent = ROOT / "build" / "test-tmp"
        tmp_parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="pr531-r53-", dir=tmp_parent) as tmp:
            work = Path(tmp)
            src_a = work / "r53_a.c"
            src_b = work / "r53_b.c"
            src_c = work / "r53_c.c"
            u_a = _unit_dict(
                compiler,
                logical_source="src/r53_a.c",
                source_path=src_a,
                object_path=work / "r53_a.o",
                extra_flags=("-O0", "-g2"),
            )
            u_b = _unit_dict(
                compiler,
                logical_source="src/r53_b.c",
                source_path=src_b,
                object_path=work / "r53_b.o",
                extra_flags=("-O0", "-g2"),
            )
            u_c = _unit_dict(
                compiler,
                logical_source="src/r53_c.c",
                source_path=src_c,
                object_path=work / "r53_c.o",
                extra_flags=("-O0", "-g2"),
            )
            ctx_1 = _write_context(work / "ctx1.json", [u_a])
            ctx_ab = _write_context(work / "ctx_ab.json", [u_a, u_b])
            ctx_ba = _write_context(work / "ctx_ba.json", [u_b, u_a])
            ctx_abc = _write_context(work / "ctx_abc.json", [u_a, u_b, u_c])
            ctx_bac = _write_context(work / "ctx_bac.json", [u_b, u_a, u_c])

            def _apply_robs(
                robs_cur: dict, payloads: Sequence[bytes], fmetrics: dict
            ) -> None:
                apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=payloads,
                    registry=registry,
                    compiled_models={},
                    compiled_direct_system=robs_cur["direct_system"],
                    compiled_direct_system_widths=robs_cur["direct_system_widths"],
                    compiled_direct_system_strlen_ids=robs_cur["direct_system_strlen_ids"],
                    compiled_direct_ascii_constraints=robs_cur["direct_ascii_constraints"],
                    compiled_direct_text_constraints=robs_cur["direct_text_constraints"],
                    compiled_direct_system_max_lines=robs_cur["direct_system_max_lines"],
                    compiled_direct_single_line_system=robs_cur["direct_single_line_system"],
                    compiled_direct_talk=robs_cur["direct_talk"],
                    compiled_direct_talk_single_line=robs_cur["direct_talk_single_line"],
                    compiled_direct_talk_single_line_widths=robs_cur["direct_talk_single_line_widths"],
                    compiled_choice_pairs=(),
                    compiled_direct_box=robs_cur["direct_box"],
                    compiled_direct_helpbox=robs_cur["direct_helpbox"],
                    compiled_direct_cg=robs_cur["direct_cg"],
                    compiled_direct_cg_widths=robs_cur["direct_cg_widths"],
                    compiled_direct_subtitle=robs_cur["direct_subtitle"],
                    compiled_ending_targets=(),
                    compiled_ending_title_targets=(),
                    compiled_ending_body_targets=(),
                    compiled_helpbox_max_lines={},
                    fixed_label_ids=(),
                    description_target_ids=(),
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=fmetrics,
                    rewrite=False,
                    native_english=False,
                )

            m_5px = _synthetic_font_metrics(
                ascii_system={c: 5 for c in range(0x20, 0x80)},
                ascii_talk={c: 5 for c in range(0x20, 0x80)},
            )
            m_6px = _synthetic_font_metrics(
                ascii_system={c: 6 for c in range(0x20, 0x80)},
                ascii_talk={c: 6 for c in range(0x20, 0x80)},
            )
            m_8px = _synthetic_font_metrics(
                ascii_system={c: 8 for c in range(0x20, 0x80)},
                ascii_talk={c: 8 for c in range(0x20, 0x80)},
            )

            # === 1. Finding 4934111963: Native u8 Text.x cursor range (0..255) ===
            # (1a) Static/explicit cursor paths on InitText(&th, 40) (320px alloc) with cursor=240
            #      must bound by min(320 - 240, 255 - 240) = 15px, NOT 80px!
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void PutDrawTextCentered(struct Text *text, int x, int y, const char *str, int width);\n"
                "void DrawCursorWrapPaths(u16 *tm) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 40);\n"
                "    Text_SetCursor(&th, 240);\n"
                "    Text_DrawString(&th, GetStringFromIndex(1));\n"
                "    Text_InsertDrawString(&th, 240, 0, GetStringFromIndex(2));\n"
                "    PutDrawText((struct Text *)0, tm, 0, 240, 40, GetStringFromIndex(3));\n"
                "    PutDrawText(&th, tm, 0, 240, 10, GetStringFromIndex(4));\n"
                "    PutDrawTextCentered(&th, 0, 0, GetStringFromIndex(5), 40);\n"
                "    {\n"
                "        const char *s6 = GetStringFromIndex(6);\n"
                "        Text_InsertDrawString(&th, 240 + GetStringTextCenteredPos(20, s6), 0, s6);\n"
                "    }\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_cur = validate_compiled_references(
                ctx_1, target_count=8, return_renderer_observations=True
            )
            for tid in (1, 2, 3, 4):
                self.assertEqual(robs_cur["direct_system_widths"].get(tid), 15)
            # PutDrawTextCentered(..., 40): end_x = (320 + len) // 2 <= 255 => len <= 191
            self.assertEqual(robs_cur["direct_system_widths"].get(5), 191)
            # 240 + GetStringTextCenteredPos(20, s6): end_x = 240 + (20 + len) // 2 <= 255 => len <= 11
            self.assertEqual(robs_cur["direct_system_widths"].get(6), 11)

            # Adversarial: four 6px glyphs (24px) at cursor=240 wraps u8 Text.x after 3rd glyph -> FAIL!
            for tid in (1, 2, 3, 4):
                payloads_bad = [b"\x00"] * 8
                payloads_bad[tid] = b"AAAA\x00"
                with self.assertRaisesRegex(TextWidthContractError, r"24px.*15px"):
                    _apply_robs(robs_cur, payloads_bad, m_6px)
            # Exact wrap boundary: two 8px glyphs (16px) at cursor=240 wraps u8 Text.x to 0 -> FAIL!
            payloads_16 = [b"\x00", b"AA\x00"] + [b"\x00"] * 6
            with self.assertRaisesRegex(TextWidthContractError, r"16px.*15px"):
                _apply_robs(robs_cur, payloads_16, m_8px)
            # Positive control: three 5px glyphs (15px -> x=255) on 1..4, 190px on 5, 10px on 6 -> PASS!
            payloads_ok = [
                b"\x00",
                b"AAA\x00",
                b"AAA\x00",
                b"AAA\x00",
                b"AAA\x00",
                b"A" * 38 + b"\x00",
                b"AA\x00",
                b"\x00",
            ]
            _apply_robs(robs_cur, payloads_ok, m_5px)

            # Out-of-range u8 cursors (>255) fail closed across implicit/explicit/centered paths!
            for bad_cursor_src in (
                "void BadSet256(void) { struct Text th; InitText(&th, 40); Text_SetCursor(&th, 256); Text_DrawString(&th, GetStringFromIndex(1)); }\n",
                "void BadIns256(void) { struct Text th; InitText(&th, 40); Text_InsertDrawString(&th, 256, 0, GetStringFromIndex(1)); }\n",
                "void BadPut256(u16 *tm) { PutDrawText((struct Text *)0, tm, 0, 256, 40, GetStringFromIndex(1)); }\n",
                "void PutDrawTextCentered(struct Text *text, int x, int y, const char *str, int width);\n"
                "void BadCen64(void) { struct Text th; InitText(&th, 64); PutDrawTextCentered(&th, 0, 0, GetStringFromIndex(1), 64); }\n",
            ):
                src_a.write_text(
                    '#include "global.h"\n#include "fontgrp.h"\n' + bad_cursor_src,
                    encoding="ascii",
                )
                with self.assertRaisesRegex(CompiledInputError, "out-of-range Text allocation/cursor"):
                    validate_compiled_references(
                        ctx_1, target_count=4, return_renderer_observations=True
                    )

            # (1b) Dynamic auto_div8 allocation at high cursor (240):
            #      InitText(&th, (n + 240 + 7) >> 3) allocates 33 tiles (264px >= 240 + 24),
            #      yet four 6px glyphs (24px) wrap u8 Text.x and MUST fail in width_contract.py!
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawAutoHighCursor(void) {\n"
                "    struct Text th;\n"
                "    const char *s = GetStringFromIndex(1);\n"
                "    int n = GetStringTextLen(s);\n"
                "    InitText(&th, (n + 240 + 7) >> 3);\n"
                "    Text_SetCursor(&th, 240);\n"
                "    Text_DrawString(&th, s);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_auto_hi = validate_compiled_references(
                ctx_1, target_count=4, return_renderer_observations=True
            )
            with self.assertRaisesRegex(TextWidthContractError, r"24px.*15px"):
                _apply_robs(robs_auto_hi, (b"\x00", b"AAAA\x00"), m_6px)
            # Positive control: two 6px glyphs (12px <= 15px) PASS!
            _apply_robs(robs_auto_hi, (b"\x00", b"AA\x00"), m_6px)

            # (1c) Dynamic auto_div8 allocation with prior draw pushing cursor to 240px:
            #      s1 (240px) + s2 (24px) fits 33 tiles (264px) but wraps u8 Text.x on s2 -> FAIL!
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawAutoPriorDrawWrap(void) {\n"
                "    struct Text th;\n"
                "    const char *s = GetStringFromIndex(1);\n"
                "    int n = GetStringTextLen(s);\n"
                "    s = GetStringFromIndex(2);\n"
                "    n = n + GetStringTextLen(s);\n"
                "    InitText(&th, (n + 7) >> 3);\n"
                "    s = GetStringFromIndex(1);\n"
                "    Text_DrawString(&th, s);\n"
                "    s = GetStringFromIndex(2);\n"
                "    Text_DrawString(&th, s);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_auto_prior = validate_compiled_references(
                ctx_1, target_count=4, return_renderer_observations=True
            )
            with self.assertRaisesRegex(TextWidthContractError, r"24px.*15px"):
                _apply_robs(robs_auto_prior, (b"\x00", b"A" * 40 + b"\x00", b"AAAA\x00"), m_6px)
            _apply_robs(robs_auto_prior, (b"\x00", b"A" * 40 + b"\x00", b"AA\x00"), m_6px)

            # (1d) Dynamic strlen allocation with high cursor_px=240 (extra_tiles=40 -> 320+px allocated):
            #      four 6px glyphs (24px) MUST fail against 255 - 240 = 15px, and cursor_px=256 fails!
            robs_strlen_hi = {
                "direct_system": {1: ("strlen high cursor",)},
                "direct_system_widths": {},
                "direct_system_strlen_ids": (1,),
                "direct_ascii_constraints": {},
                "direct_text_constraints": {
                    1: (
                        RendererConstraint(
                            style="system",
                            max_pixels=None,
                            max_lines=1,
                            strlen_sized=True,
                            bytewise_ascii=False,
                            dynamic_allocs=(
                                DynamicTileAlloc(kind="strlen", cursor_px=240, extra_tiles=40),
                            ),
                            sources=("strlen high cursor",),
                        ),
                    ),
                },
                "direct_system_max_lines": {},
                "direct_single_line_system": {1: ("strlen high cursor",)},
                "direct_talk": {},
                "direct_talk_single_line": {},
                "direct_talk_single_line_widths": {},
                "direct_box": {},
                "direct_helpbox": {},
                "direct_cg": {},
                "direct_cg_widths": {},
                "direct_subtitle": {},
            }
            with self.assertRaisesRegex(TextWidthContractError, r"24px.*15px"):
                _apply_robs(robs_strlen_hi, (b"\x00", b"AAAA\x00"), m_6px)
            _apply_robs(robs_strlen_hi, (b"\x00", b"AA\x00"), m_6px)
            robs_strlen_256 = dict(robs_strlen_hi)
            robs_strlen_256["direct_text_constraints"] = {
                1: (
                    RendererConstraint(
                        style="system",
                        max_pixels=None,
                        max_lines=1,
                        strlen_sized=True,
                        bytewise_ascii=False,
                        dynamic_allocs=(
                            DynamicTileAlloc(kind="strlen", cursor_px=256, extra_tiles=40),
                        ),
                        sources=("strlen cursor 256",),
                    ),
                ),
            }
            with self.assertRaisesRegex(TextWidthContractError, r"256px.*0\.\.255"):
                _apply_robs(robs_strlen_256, (b"\x00", b"A\x00"), m_6px)

            # === 2. Finding 4934112071: ELF strong > weak ownership in renderer observations ===
            # (2a) Strong gIds={1}, weak gIds={2}, separate caller passing gIds[i] to StartCgText(..., 12, ...):
            #      BOTH observation orders MUST apply 96px CG requirement to message 1 (never 2)!
            src_a.write_text('#include "global.h"\nconst u16 gIds[1] = { 1 };\n', encoding="ascii")
            src_b.write_text(
                '#include "global.h"\n__attribute__((weak)) const u16 gIds[1] = { 2 };\n',
                encoding="ascii",
            )
            src_c.write_text(
                '#include "global.h"\n'
                "void StartCgText(int x, int y, int w, int h, int mid, void *vram, int pal, void *parent);\n"
                "extern const u16 gIds[1];\n"
                "void DrawCgFromCaller(int i) {\n"
                "    StartCgText(0, 0, 12, 4, gIds[i], (void *)0, -1, (void *)0);\n"
                "}\n",
                encoding="ascii",
            )
            for label, ctx_cur in (("strong-then-weak", ctx_abc), ("weak-then-strong", ctx_bac)):
                with self.subTest(case="cg-strong1-weak2-caller", order=label):
                    _, _, robs_cg = validate_compiled_references(
                        ctx_cur, target_count=4, return_renderer_observations=True
                    )
                    self.assertIn(1, robs_cg["direct_cg"])
                    self.assertEqual(robs_cg["direct_cg_widths"].get(1), 96)
                    self.assertNotIn(2, robs_cg["direct_cg"])
                    # 120px fits default 240px context, but MUST fail 96px CG width on message 1!
                    with self.assertRaisesRegex(TextWidthContractError, r"120px.*96px"):
                        _apply_robs(robs_cg, (b"\x00", b"A" * 20 + b"\x00", b"A" * 20 + b"\x00"), m_6px)
                    _apply_robs(robs_cg, (b"\x00", b"A" * 16 + b"\x00", b"A" * 20 + b"\x00"), m_6px)

            # (2b) Array read INSIDE the weak definition's OWN source file MUST also resolve to strong gIds={1}!
            src_b.write_text(
                '#include "global.h"\n'
                "void StartCgText(int x, int y, int w, int h, int mid, void *vram, int pal, void *parent);\n"
                "__attribute__((weak)) const u16 gIds[1] = { 2 };\n"
                "void DrawCgInsideWeakTu(int i) {\n"
                "    StartCgText(0, 0, 12, 4, gIds[i], (void *)0, -1, (void *)0);\n"
                "}\n",
                encoding="ascii",
            )
            for label, ctx_cur in (("strong-then-weak", ctx_ab), ("weak-then-strong", ctx_ba)):
                with self.subTest(case="cg-strong1-weak2-in-weak-tu", order=label):
                    _, _, robs_wself = validate_compiled_references(
                        ctx_cur, target_count=4, return_renderer_observations=True
                    )
                    self.assertIn(1, robs_wself["direct_cg"])
                    self.assertEqual(robs_wself["direct_cg_widths"].get(1), 96)
                    self.assertNotIn(2, robs_wself["direct_cg"])
                    with self.assertRaisesRegex(TextWidthContractError, r"120px.*96px"):
                        _apply_robs(robs_wself, (b"\x00", b"A" * 20 + b"\x00", b"A" * 20 + b"\x00"), m_6px)

            # (2c) External strong > weak getter (including call inside weak TU) resolves to strong in both orders!
            src_a.write_text('#include "global.h"\nint PickCgId(void) { return 1; }\n', encoding="ascii")
            src_b.write_text(
                '#include "global.h"\n'
                "void StartCgText(int x, int y, int w, int h, int mid, void *vram, int pal, void *parent);\n"
                "__attribute__((weak)) int PickCgId(void) { return 2; }\n"
                "void CallGetterInWeakTu(void) {\n"
                "    StartCgText(0, 0, 12, 4, PickCgId(), (void *)0, -1, (void *)0);\n"
                "}\n",
                encoding="ascii",
            )
            src_c.write_text(
                '#include "global.h"\n'
                "void StartCgText(int x, int y, int w, int h, int mid, void *vram, int pal, void *parent);\n"
                "extern int PickCgId(void);\n"
                "void CallGetterExternal(void) {\n"
                "    StartCgText(0, 0, 12, 4, PickCgId(), (void *)0, -1, (void *)0);\n"
                "}\n",
                encoding="ascii",
            )
            for label, ctx_cur in (("strong-then-weak", ctx_abc), ("weak-then-strong", ctx_bac)):
                with self.subTest(case="cg-getter-strong1-weak2", order=label):
                    _, _, robs_gsw = validate_compiled_references(
                        ctx_cur, target_count=4, return_renderer_observations=True
                    )
                    self.assertIn(1, robs_gsw["direct_cg"])
                    self.assertEqual(robs_gsw["direct_cg_widths"].get(1), 96)
                    self.assertNotIn(2, robs_gsw["direct_cg"])

            # Direct extract_renderer_observations also fails closed on ambiguous two-weak array!
            with self.assertRaisesRegex(CompiledInputError, r"ambiguous.*gIds"):
                extract_renderer_observations(
                    [
                        {
                            "selected_source": "src/w1.c",
                            "integer_arrays": {"gIds": [1]},
                            "global_integer_arrays": {"gIds": [1]},
                            "global_symbol_bindings": {"gIds": "weak"},
                            "local_integer_arrays": {},
                            "retained_fields": [],
                            "direct_calls": [],
                            "array_call_refs": [
                                {
                                    "caller": "F",
                                    "function": "StartCgText",
                                    "arg_index": 4,
                                    "symbol": "gIds",
                                    "local_key": None,
                                    "is_shop": False,
                                    "offset_delta": 0,
                                    "viewport_px": 96,
                                }
                            ],
                            "shop_calls": [],
                            "subtitle_help_targets": [],
                            "event_messages": [],
                            "event_slot_c_targets": [],
                        },
                        {
                            "selected_source": "src/w2.c",
                            "integer_arrays": {"gIds": [2]},
                            "global_integer_arrays": {"gIds": [2]},
                            "global_symbol_bindings": {"gIds": "weak"},
                            "local_integer_arrays": {},
                            "retained_fields": [],
                            "direct_calls": [],
                            "array_call_refs": [],
                            "shop_calls": [],
                            "subtitle_help_targets": [],
                            "event_messages": [],
                            "event_slot_c_targets": [],
                        },
                    ],
                    target_count=4,
                )

            # === 3. Finding 4934112147: Cache-overwrite index includes ALL resolved decoder targets ===
            # (3a) Helper calling GetStringFromIndex(ids[i]) for {2, 3} before a previously returned
            #      string pointer is drawn into a 1-tile (8px) Text -> messages 2 & 3 MUST inherit 8px!
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "static const u16 sHelperIds[2] = { 2, 3 };\n"
                "static void OverwriteViaArray(int i) { (void)GetStringFromIndex(sHelperIds[i]); }\n"
                "void DrawAfterArrayOverwrite(int i) {\n"
                "    struct Text th;\n"
                "    const char *s = GetStringFromIndex(1);\n"
                "    InitText(&th, 1);\n"
                "    OverwriteViaArray(i);\n"
                "    Text_DrawString(&th, s);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_ov_arr = validate_compiled_references(
                ctx_1, target_count=5, return_renderer_observations=True
            )
            self.assertEqual(robs_ov_arr["direct_system_widths"].get(1), 8)
            self.assertEqual(robs_ov_arr["direct_system_widths"].get(2), 8)
            self.assertEqual(robs_ov_arr["direct_system_widths"].get(3), 8)
            with self.assertRaisesRegex(TextWidthContractError, r"12px.*8px"):
                _apply_robs(robs_ov_arr, (b"\x00", b"A\x00", b"AA\x00", b"A\x00"), m_6px)
            with self.assertRaisesRegex(TextWidthContractError, r"12px.*8px"):
                _apply_robs(robs_ov_arr, (b"\x00", b"A\x00", b"A\x00", b"AA\x00"), m_6px)
            _apply_robs(robs_ov_arr, (b"\x00", b"A\x00", b"A\x00", b"A\x00"), m_6px)

            # (3b) Helper calling GetStringFromIndex(GetMsgId()) (getter -> {2, 3}) AND
            #      scalar global GetStringFromIndex(gScalarMid) ({4}) -> ALL inherit 8px!
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "static const u16 sGetterIds[2] = { 2, 3 };\n"
                "static int GetMsgId(int i) { return sGetterIds[i]; }\n"
                "static const u16 sScalarMid = 4;\n"
                "static void OverwriteViaGetter(int i) { (void)GetStringFromIndex(GetMsgId(i)); }\n"
                "static void OverwriteViaScalar(void) { (void)GetStringFromIndex(sScalarMid); }\n"
                "void DrawAfterGetterAndScalarOverwrite(int i, int flag) {\n"
                "    struct Text th;\n"
                "    const char *s = GetStringFromIndex(1);\n"
                "    InitText(&th, 1);\n"
                "    if (flag)\n"
                "        OverwriteViaGetter(i);\n"
                "    else\n"
                "        OverwriteViaScalar();\n"
                "    Text_DrawString(&th, s);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_ov_gs = validate_compiled_references(
                ctx_1, target_count=6, return_renderer_observations=True
            )
            for tid in (1, 2, 3, 4):
                self.assertEqual(robs_ov_gs["direct_system_widths"].get(tid), 8)
            for bad_tid in (2, 3, 4):
                payloads_gs = [b"\x00", b"A\x00", b"A\x00", b"A\x00", b"A\x00"]
                payloads_gs[bad_tid] = b"AA\x00"
                with self.assertRaisesRegex(TextWidthContractError, r"12px.*8px"):
                    _apply_robs(robs_ov_gs, payloads_gs, m_6px)
            _apply_robs(robs_ov_gs, (b"\x00", b"A\x00", b"A\x00", b"A\x00", b"A\x00"), m_6px)

            # (3c) Cross-TU transitive helper reading strong>weak global array gOvIds ({2, 3} strong vs {4} weak):
            #      BOTH observation orders propagate 8px to {2, 3} and NOT weak {4}!
            src_a.write_text('#include "global.h"\nconst u16 gOvIds[2] = { 2, 3 };\n', encoding="ascii")
            src_b.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "__attribute__((weak)) const u16 gOvIds[1] = { 4 };\n"
                "static void InnerDecode(int i) { (void)GetStringFromIndex(gOvIds[i]); }\n"
                "void OuterOverwrite(int i) { InnerDecode(i); }\n",
                encoding="ascii",
            )
            src_c.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "extern void OuterOverwrite(int i);\n"
                "void DrawCrossTuOverwrite(int i) {\n"
                "    struct Text th;\n"
                "    const char *s = GetStringFromIndex(1);\n"
                "    InitText(&th, 1);\n"
                "    OuterOverwrite(i);\n"
                "    Text_DrawString(&th, s);\n"
                "}\n",
                encoding="ascii",
            )
            for label, ctx_cur in (("strong-then-weak", ctx_abc), ("weak-then-strong", ctx_bac)):
                with self.subTest(case="cache-overwrite-cross-tu-strong-weak", order=label):
                    _, _, robs_xt = validate_compiled_references(
                        ctx_cur, target_count=6, return_renderer_observations=True
                    )
                    self.assertEqual(robs_xt["direct_system_widths"].get(1), 8)
                    self.assertEqual(robs_xt["direct_system_widths"].get(2), 8)
                    self.assertEqual(robs_xt["direct_system_widths"].get(3), 8)
                    self.assertNotIn(4, robs_xt["direct_system_widths"])

            # (3d) Fail-closed when cache-overwriting helper calls GetStringFromIndex with unresolved expr!
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "static const u16 sBadIds[2] = { 2, 3 };\n"
                "static void OverwriteBad(int i) { (void)GetStringFromIndex(sBadIds[i] * 2); }\n"
                "void DrawAfterBadOverwrite(int i) {\n"
                "    struct Text th;\n"
                "    const char *s = GetStringFromIndex(1);\n"
                "    InitText(&th, 1);\n"
                "    OverwriteBad(i);\n"
                "    Text_DrawString(&th, s);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, r"unsupported expression"):
                validate_compiled_references(
                    ctx_1, target_count=6, return_renderer_observations=True
                )

    def test_pr531_review_6357936189_member_aliases_null_putdrawtext_and_compiled_surface_contract(self):
        """PR #531 review 6357936189: member-expression Text* alias resolution (4934909855), PutDrawText(NULL, ...) unresolved tile_width fail-closed (4934909934), and compiler-selected surface admission without _source_contract raw-source anchors (4934910024)."""
        from unittest.mock import patch

        from scripts.localization.game_catalog.build import (
            admit_english_catalog,
            build_game_catalog,
        )
        from scripts.localization.game_catalog.compiled_inputs import (
            CompiledInputError,
            validate_compiled_references,
        )
        from scripts.localization.game_catalog.model import GameCatalogError
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
            _write_minimal_english_set,
        )
        from scripts.localization.game_locales import fixed_width_labels as _fwl
        from scripts.localization.game_locales.width_contract import (
            TextWidthContractError,
            WidthMetrics,
            apply_width_contract,
            load_width_registry,
        )

        compiler = shutil.which("arm-none-eabi-gcc")
        if compiler is None:
            self.skipTest("arm-none-eabi-gcc is required for compiled renderer observations")
        registry = load_width_registry(ROOT / "texts/locales/mapping/text_width_contexts.json")
        m_6px = WidthMetrics(
            locale="en",
            style="system",
            ascii_widths={c: 6 for c in range(0x20, 0x7F)},
            cjk_widths={},
            native_english=True,
        )

        def _apply_robs(robs: dict, payloads: Sequence[bytes]) -> None:
            with patch(
                "scripts.localization.game_locales.width_contract.load_width_metrics",
                return_value=m_6px,
            ):
                apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=tuple(payloads),
                    registry=registry,
                    event_root=None,
                    compiled_models=(),
                    compiled_direct_system=robs["direct_system"],
                    compiled_direct_system_widths=robs["direct_system_widths"],
                    compiled_direct_system_strlen_ids=robs["direct_system_strlen_ids"],
                    compiled_direct_ascii_constraints=robs["direct_ascii_constraints"],
                    compiled_direct_text_constraints=robs["direct_text_constraints"],
                    compiled_direct_system_max_lines=robs["direct_system_max_lines"],
                    compiled_direct_single_line_system=robs["direct_single_line_system"],
                    compiled_direct_talk=robs["direct_talk"],
                    compiled_direct_talk_single_line=robs["direct_talk_single_line"],
                    compiled_direct_talk_single_line_widths=robs["direct_talk_single_line_widths"],
                    compiled_direct_box=robs["direct_box"],
                    compiled_direct_helpbox=robs["direct_helpbox"],
                    compiled_direct_cg=robs["direct_cg"],
                    compiled_direct_cg_widths=robs["direct_cg_widths"],
                    compiled_direct_cg_auto_size=robs["direct_cg_auto_size"],
                    compiled_direct_cg_heights=robs["direct_cg_heights"],
                    compiled_direct_subtitle=robs["direct_subtitle"],
                    compiled_ending_targets=robs["ending_targets"],
                    compiled_ending_title_targets=robs["ending_title_targets"],
                    compiled_ending_body_targets=robs["ending_body_targets"],
                    compiled_helpbox_max_lines=robs["helpbox_max_lines"],
                    fixed_label_ids=frozenset(),
                    description_target_ids=frozenset(),
                    character_name_targets=(),
                    item_name_targets=(),
                    rewrite=False,
                    native_english=True,
                )

        (ROOT / "build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="fe8-r6357936189-", dir=ROOT / "build") as tmp:
            work = Path(tmp)
            src = work / "unit.c"
            ctx = _write_context(
                work / "ctx.json",
                [
                    _unit_dict(
                        compiler,
                        logical_source="src/unit.c",
                        source_path=src,
                        object_path=work / "unit.o",
                        extra_flags=("-O0", "-g2"),
                    ),
                ],
            )
            ev_dir = work / "events"
            ev_dir.mkdir()
            cat_dir = work / "cat"
            cat_dir.mkdir()
            en_files = _write_minimal_english_set(cat_dir, count=4)

            # === 1. Finding 4934909855: Member-expression Text* pointer alias resolution ===
            # (1a) Exact repro vs equivalent direct-spelling control: `&p->text` == `&h.text` (8px)!
            for label, draw_expr in (
                ("member-alias", "&p->text"),
                ("direct-spelling", "&h.text"),
                ("explicit-addr-arrow", "&(&h)->text"),
                ("deref-dot", "&(*p).text"),
                ("zero-sub-dot", "&p[0].text"),
            ):
                with self.subTest(case=f"member-alias-equiv-{label}"):
                    src.write_text(
                        '#include "global.h"\n#include "fontgrp.h"\n'
                        "struct Holder { struct Text text; };\n"
                        "void DrawViaAlias(void) {\n"
                        "    struct Holder h;\n"
                        "    struct Holder *p = &h;\n"
                        "    InitText(&h.text, 1);\n"
                        f"    Text_DrawString({draw_expr}, GetStringFromIndex(1));\n"
                        "}\n",
                        encoding="ascii",
                    )
                    _, _, robs = validate_compiled_references(
                        ctx, target_count=4, return_renderer_observations=True
                    )
                    self.assertEqual(robs["direct_system_widths"].get(1), 8)
                    with self.assertRaisesRegex(TextWidthContractError, r"12px.*8px"):
                        _apply_robs(robs, (b"\x00", b"AA\x00", b"B\x00", b"C\x00"))
                    _apply_robs(robs, (b"\x00", b"A\x00", b"B\x00", b"C\x00"))

            # (1b) Reverse direction: InitText(&p->text, 1); Text_DrawString(&h.text, ...); -> 8px!
            src.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "struct Holder { struct Text text; };\n"
                "void DrawReverse(void) {\n"
                "    struct Holder h;\n"
                "    struct Holder *p = &h;\n"
                "    InitText(&p->text, 1);\n"
                "    Text_DrawString(&h.text, GetStringFromIndex(1));\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_rev = validate_compiled_references(
                ctx, target_count=4, return_renderer_observations=True
            )
            self.assertEqual(robs_rev["direct_system_widths"].get(1), 8)
            with self.assertRaisesRegex(TextWidthContractError, r"12px.*8px"):
                _apply_robs(robs_rev, (b"\x00", b"AA\x00", b"B\x00", b"C\x00"))
            _apply_robs(robs_rev, (b"\x00", b"A\x00", b"B\x00", b"C\x00"))

            # (1c) Member identity preserved: `&p->a` gets 8px while `&p->b` gets 40px!
            src.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "struct PairHolder { struct Text a; struct Text b; };\n"
                "void DrawDistinctMembers(void) {\n"
                "    struct PairHolder h;\n"
                "    struct PairHolder *p = &h;\n"
                "    InitText(&h.a, 1);\n"
                "    InitText(&h.b, 5);\n"
                "    Text_DrawString(&p->a, GetStringFromIndex(1));\n"
                "    Text_DrawString(&p->b, GetStringFromIndex(2));\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_mem = validate_compiled_references(
                ctx, target_count=4, return_renderer_observations=True
            )
            self.assertEqual(robs_mem["direct_system_widths"].get(1), 8)
            self.assertEqual(robs_mem["direct_system_widths"].get(2), 40)
            _apply_robs(robs_mem, (b"\x00", b"A\x00", b"BBBBBB\x00", b"C\x00"))
            with self.assertRaisesRegex(TextWidthContractError, r"12px.*8px"):
                _apply_robs(robs_mem, (b"\x00", b"AA\x00", b"BBBBBB\x00", b"C\x00"))
            with self.assertRaisesRegex(TextWidthContractError, r"42px.*40px"):
                _apply_robs(robs_mem, (b"\x00", b"A\x00", b"BBBBBBB\x00", b"C\x00"))

            # (1d) Reassigned pointer & conditional alias respect reaching definitions!
            src.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "struct Holder { struct Text text; };\n"
                "void DrawReassigned(void) {\n"
                "    struct Holder h1, h2;\n"
                "    struct Holder *p = &h1;\n"
                "    InitText(&h1.text, 1);\n"
                "    InitText(&h2.text, 5);\n"
                "    Text_DrawString(&p->text, GetStringFromIndex(1));\n"
                "    p = &h2;\n"
                "    Text_DrawString(&p->text, GetStringFromIndex(2));\n"
                "}\n"
                "void DrawConditional(int cond) {\n"
                "    struct Holder h1, h2;\n"
                "    struct Holder *p = &h2;\n"
                "    InitText(&h1.text, 1);\n"
                "    InitText(&h2.text, 5);\n"
                "    if (cond)\n"
                "        p = &h1;\n"
                "    Text_DrawString(&p->text, GetStringFromIndex(3));\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_reas = validate_compiled_references(
                ctx, target_count=4, return_renderer_observations=True
            )
            self.assertEqual(robs_reas["direct_system_widths"].get(1), 8)
            self.assertEqual(robs_reas["direct_system_widths"].get(2), 40)
            self.assertEqual(robs_reas["direct_system_widths"].get(3), 8)

            # (1e) Nested member (`&ip->text`), saved pointer (`t = &p->text; p = &h2;`),
            #      struct-array offset (`&p[1].text`), and cursor tracking across `&p->text` & `&h.text`!
            src.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "struct Inner { struct Text text; };\n"
                "struct Outer { struct Inner inner; struct Text t; };\n"
                "void DrawNestedAndArray(void) {\n"
                "    struct Outer arr[2];\n"
                "    struct Outer *p = arr;\n"
                "    struct Inner *ip = &p->inner;\n"
                "    struct Text *saved = &p->t;\n"
                "    InitText(&arr[0].inner.text, 1);\n"
                "    InitText(&arr[0].t, 1);\n"
                "    InitText(&arr[1].inner.text, 2);\n"
                "    InitText(&arr[1].t, 3);\n"
                "    Text_SetCursor(&p->t, 4);\n"
                "    Text_DrawString(&p[1].inner.text, GetStringFromIndex(3));\n"
                "    p = &arr[1];\n"
                "    Text_DrawString(&ip->text, GetStringFromIndex(1));\n"
                "    Text_DrawString(saved, GetStringFromIndex(2));\n"
                "    Text_DrawString(&p->t, GetStringFromIndex(0));\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_nest = validate_compiled_references(
                ctx, target_count=4, return_renderer_observations=True
            )
            self.assertEqual(robs_nest["direct_system_widths"].get(1), 8)
            self.assertEqual(robs_nest["direct_system_widths"].get(2), 4)
            self.assertEqual(robs_nest["direct_system_widths"].get(3), 16)
            self.assertEqual(robs_nest["direct_system_widths"].get(0), 24)

            # (1f) May-alias InitText on ternary pointer MUST NOT kill an earlier smaller allocation,
            #      and adversarial unproven aliases (p++, &p, dynamic &p[idx].text) MUST fail closed!
            src.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "struct Holder { struct Text text; };\n"
                "void DrawMayAliasInit(int cond) {\n"
                "    struct Holder h1, h2;\n"
                "    struct Holder *p = cond ? &h1 : &h2;\n"
                "    InitText(&h1.text, 1);\n"
                "    InitText(&p->text, 5);\n"
                "    Text_DrawString(&h1.text, GetStringFromIndex(1));\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_may = validate_compiled_references(
                ctx, target_count=4, return_renderer_observations=True
            )
            self.assertEqual(robs_may["direct_system_widths"].get(1), 8)

            for label, body in (
                (
                    "mutated-ptr",
                    "    struct Holder arr[2];\n"
                    "    struct Holder *p = arr;\n"
                    "    InitText(&arr[0].text, 1);\n"
                    "    p++;\n"
                    "    Text_DrawString(&p->text, GetStringFromIndex(1));\n",
                ),
                (
                    "addr-taken-ptr",
                    "    struct Holder h;\n"
                    "    struct Holder *p = &h;\n"
                    "    InitText(&h.text, 1);\n"
                    "    MutateHolderPtr(&p);\n"
                    "    Text_DrawString(&p->text, GetStringFromIndex(1));\n",
                ),
                (
                    "dynamic-offset-ptr",
                    "    struct Holder arr[2];\n"
                    "    struct Holder *p = arr;\n"
                    "    InitText(&arr[0].text, 1);\n"
                    "    Text_DrawString(&p[idx].text, GetStringFromIndex(1));\n",
                ),
            ):
                with self.subTest(case=f"unproven-alias-{label}"):
                    src.write_text(
                        '#include "global.h"\n#include "fontgrp.h"\n'
                        "struct Holder { struct Text text; };\n"
                        "void MutateHolderPtr(struct Holder **pp);\n"
                        "void DrawUnproven(int idx) {\n"
                        "    (void)idx;\n"
                        + body
                        + "}\n",
                        encoding="ascii",
                    )
                    with self.assertRaisesRegex(CompiledInputError, r"unresolved Text allocation width"):
                        validate_compiled_references(
                            ctx, target_count=4, return_renderer_observations=True
                        )

            # === 2. Finding 4934909934: PutDrawText(NULL, ...) unresolved tile_width fails closed ===
            # (2a) Unresolved parameter `tiles` in direct PutDrawText(NULL, ...), aliased `p = NULL`,
            #      and inline ternary `cond ? &th : NULL` -> ALL FAIL CLOSED!
            for label, call_block in (
                (
                    "direct-null",
                    "    PutDrawText(NULL, tm, 0, 0, tiles, GetStringFromIndex(1));\n",
                ),
                (
                    "aliased-null",
                    "    struct Text *p = NULL;\n"
                    "    PutDrawText(p, tm, 0, 0, tiles, GetStringFromIndex(1));\n",
                ),
                (
                    "ternary-null-branch",
                    "    struct Text th;\n"
                    "    struct Text *p = tiles ? &th : NULL;\n"
                    "    InitText(&th, 5);\n"
                    "    PutDrawText(p, tm, 0, 0, tiles, GetStringFromIndex(1));\n",
                ),
                (
                    "inline-ternary-null",
                    "    struct Text th;\n"
                    "    InitText(&th, 5);\n"
                    "    PutDrawText(tiles ? &th : NULL, tm, 0, 0, tiles, GetStringFromIndex(1));\n",
                ),
            ):
                with self.subTest(case=f"putdrawtext-null-unresolved-{label}"):
                    src.write_text(
                        '#include "global.h"\n#include "fontgrp.h"\n'
                        "void DrawNullDyn(u16 *tm, int tiles) {\n"
                        + call_block
                        + "}\n",
                        encoding="ascii",
                    )
                    with self.assertRaisesRegex(CompiledInputError, r"unresolved Text allocation width"):
                        validate_compiled_references(
                            ctx, target_count=4, return_renderer_observations=True
                        )

            # (2b) Constant PutDrawText(NULL, ..., 1, ...) and aliased NULL enforce 8px!
            src.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawNullConst(u16 *tm) {\n"
                "    struct Text *p = NULL;\n"
                "    PutDrawText(NULL, tm, 0, 0, 1, GetStringFromIndex(1));\n"
                "    PutDrawText(p, tm, 0, 0, 1, GetStringFromIndex(2));\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_null_c = validate_compiled_references(
                ctx, target_count=4, return_renderer_observations=True
            )
            self.assertEqual(robs_null_c["direct_system_widths"].get(1), 8)
            self.assertEqual(robs_null_c["direct_system_widths"].get(2), 8)
            with self.assertRaisesRegex(TextWidthContractError, r"12px.*8px"):
                _apply_robs(robs_null_c, (b"\x00", b"AA\x00", b"A\x00", b"C\x00"))
            _apply_robs(robs_null_c, (b"\x00", b"A\x00", b"A\x00", b"C\x00"))

            # === 3. Finding 4934910024: Compiler-selected admission skips _source_contract() ===
            # (3a) Formatting-only whitespace change `InitText( &gUnitlistscreen_2[i], 5 );` breaks raw
            #      `_source_contract()`, yet MUST PASS compiler-selected EN/qps admission while STILL
            #      failing when the allocation changes from `5` (40px) to `1` (8px)!
            en_files["texts"].write_text(
                "#0x0\nZero[X]\n"
                "## MSG_ONE\nEirika[X]\n"
                "## MSG_002\nTwo[X]\n"
                "## MSG_003\nThree[X]\n",
                encoding="utf-8",
            )
            # First prove raw `_source_contract` WOULD reject the formatting-only change on a copy of unitlistscreen.c.
            reformatted_ul = (ROOT / "src/unitlistscreen.c").read_text(encoding="utf-8").replace(
                "InitText(&gUnitlistscreen_2[i], 5);",
                "InitText( &gUnitlistscreen_2[i], 5 );",
                1,
            )
            self.assertIn("InitText( &gUnitlistscreen_2[i], 5 );", reformatted_ul)
            fake_root = work / "fake_repo"
            (fake_root / "src").mkdir(parents=True)
            (fake_root / "src/unitlistscreen.c").write_text(reformatted_ul, encoding="utf-8")
            with self.assertRaisesRegex(_fwl.FixedWidthLabelError, r"expected one character_name_40 allocation"):
                _fwl._source_contract(fake_root)

            # Now prove compiler-selected EN admission NEVER invokes `_source_contract()` and validates
            # the real compiled allocations for BOTH `UnitList_SetupDisplay` and direct `InitText( &th, ... )`:
            # - Formatting-only `InitText( &gUnitlistscreen_2[i], 5 );` + `InitText( &th, 5 );` -> PASSES!
            # - Behavior-changing `InitText( &gUnitlistscreen_2[i], 1 );` with "Eirika" (>8px) -> FAILS!
            # - Behavior-changing `InitText( &th, 1 );` with "Eirika" (>8px) -> FAILS!
            surf_hdr = (
                '#include "global.h"\n#include "fontgrp.h"\n#include "bmunit.h"\n'
                "struct Text gUnitlistscreen_2[7];\n"
                "const struct CharacterData gTestChars[1] = { { .nameTextId = 1 } };\n"
            )
            src.write_text(
                surf_hdr
                + "void UnitList_SetupDisplay(void) {\n"
                + "    int i;\n"
                + "    for (i = 0; i < 7; i++)\n"
                + "        InitText( &gUnitlistscreen_2[i], 5 );\n"
                + "}\n"
                + "void DrawFormatted(void) {\n"
                + "    struct Text th;\n"
                + "    InitText( &th, 5 );\n"
                + "    Text_DrawString(&th, GetStringFromIndex(2));\n"
                + "}\n",
                encoding="ascii",
            )
            with patch.object(
                _fwl,
                "_source_contract",
                side_effect=AssertionError("_source_contract must not run with compiled observations"),
            ):
                en_report = admit_english_catalog(
                    english_texts_path=en_files["texts"],
                    english_definitions_path=en_files["defs"],
                    target_header_path=en_files["header"],
                    compile_context_path=ctx,
                    event_root_path=ev_dir,
                )
            self.assertEqual(
                en_report["fixed_width_labels"]["source_contract"]["character_name_40"]["allocation_pixels"],
                40,
            )

            # Behavior-changing reduction of `UnitList_SetupDisplay` from 5 tiles (40px) to 1 tile (8px):
            src.write_text(
                surf_hdr
                + "void UnitList_SetupDisplay(void) {\n"
                + "    int i;\n"
                + "    for (i = 0; i < 7; i++)\n"
                + "        InitText( &gUnitlistscreen_2[i], 1 );\n"
                + "}\n",
                encoding="ascii",
            )
            with patch.object(
                _fwl,
                "_source_contract",
                side_effect=AssertionError("_source_contract must not run with compiled observations"),
            ):
                with self.assertRaisesRegex(GameCatalogError, r"character_name_40/0x0001.*exceeds 8px"):
                    admit_english_catalog(
                        english_texts_path=en_files["texts"],
                        english_definitions_path=en_files["defs"],
                        target_header_path=en_files["header"],
                        compile_context_path=ctx,
                        event_root_path=ev_dir,
                    )

            # Behavior-changing reduction of direct `InitText( &th, 1 );` with >8px string "Eirika":
            src.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawShrunk(void) {\n"
                "    struct Text th;\n"
                "    InitText( &th, 1 );\n"
                "    Text_DrawString(&th, GetStringFromIndex(1));\n"
                "}\n",
                encoding="ascii",
            )
            with patch.object(
                _fwl,
                "_source_contract",
                side_effect=AssertionError("_source_contract must not run with compiled observations"),
            ):
                with self.assertRaisesRegex(GameCatalogError, r"exceeding 8px"):
                    admit_english_catalog(
                        english_texts_path=en_files["texts"],
                        english_definitions_path=en_files["defs"],
                        target_header_path=en_files["header"],
                        compile_context_path=ctx,
                        event_root_path=ev_dir,
                    )

            # Unresolved allocation in `UnitList_SetupDisplay` AND CJK resolver maxPixels > compiled alloc fail closed!
            src.write_text(
                surf_hdr
                + "void UnitList_SetupDisplay(int tiles) {\n"
                + "    int i;\n"
                + "    for (i = 0; i < 7; i++)\n"
                + "        InitText( &gUnitlistscreen_2[i], tiles );\n"
                + "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, r"unresolved.*character_name_40"):
                validate_compiled_references(ctx, target_count=4, return_renderer_observations=True)

            src.write_text(
                surf_hdr
                + "char *GetCharacterDisplayNameForWidth(const struct CharacterData *ch, int maxPixels);\n"
                + "void UnitList_SetupDisplay(void) {\n"
                + "    InitText(&gUnitlistscreen_2[0], 1);\n"
                + "}\n"
                + "void UnitList_PutRow(void) {\n"
                + "    (void)GetCharacterDisplayNameForWidth(&gTestChars[0], 40);\n"
                + "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, r"GetCharacterDisplayNameForWidth.*40.*exceeding compiled character_name_40 allocation \(8px\)"):
                validate_compiled_references(ctx, target_count=4, return_renderer_observations=True)

            # Also verify `build_game_catalog` (localized/qps profile) skips `_source_contract()`
            # when `compile_context_path` is provided and enforces compiled surface allocations!
            fix_dir = work / "fix_qps"
            fix = _write_minimal_fixture(
                fix_dir,
                en_texts=[
                    ("MSG_000", "Zero[X]"),
                    ("MSG_001", "Eirika[X]"),
                    ("MSG_002", "Two[X]"),
                    ("MSG_003", "Three[X]"),
                ],
                ja_texts=["Zero", "Eirika", "Two", "Three"],
            )
            cat_font_metrics = {
                "inputs": {"source": "test"},
                "ascii": {
                    "system": {c: 6 for c in range(0x20, 0x80)},
                    "talk": {c: 6 for c in range(0x20, 0x80)},
                },
                "localized": {"ja": {"system": {}, "talk": {}}},
            }
            src.write_text(
                surf_hdr
                + "void UnitList_SetupDisplay(void) {\n"
                + "    int i;\n"
                + "    for (i = 0; i < 7; i++)\n"
                + "        InitText( &gUnitlistscreen_2[i], 5 );\n"
                + "}\n",
                encoding="ascii",
            )
            with patch.object(
                _fwl,
                "_source_contract",
                side_effect=AssertionError("_source_contract must not run with compiled observations"),
            ):
                built = build_game_catalog(
                    enabled_locales=("ja",),
                    english_texts_path=fix["texts"],
                    english_definitions_path=fix["defs"],
                    ja_indexed_path=fix["ja_indexed"],
                    ja_raw_path=fix["ja_raw"],
                    zh_indexed_path=fix["zh_indexed"],
                    zh_raw_path=fix["zh_raw"],
                    mapping_path=fix["mapping"],
                    target_header_path=fix["header"],
                    fixed_width_aliases_path=fix["aliases"],
                    compile_context_path=ctx,
                    event_root_path=fix["events"],
                    font_metrics=cat_font_metrics,
                    ja_raw_expected_repository=None,
                    ja_raw_expected_revision=None,
                )
            self.assertEqual(
                built.report["fixed_width_labels"]["source_contract"]["character_name_40"]["allocation_pixels"],
                40,
            )
            src.write_text(
                surf_hdr
                + "void UnitList_SetupDisplay(void) {\n"
                + "    int i;\n"
                + "    for (i = 0; i < 7; i++)\n"
                + "        InitText( &gUnitlistscreen_2[i], 1 );\n"
                + "}\n",
                encoding="ascii",
            )
            with patch.object(
                _fwl,
                "_source_contract",
                side_effect=AssertionError("_source_contract must not run with compiled observations"),
            ):
                with self.assertRaisesRegex(GameCatalogError, r"character_name_40/0x0001.*exceeds 8px"):
                    build_game_catalog(
                        enabled_locales=("ja",),
                        english_texts_path=fix["texts"],
                        english_definitions_path=fix["defs"],
                        ja_indexed_path=fix["ja_indexed"],
                        ja_raw_path=fix["ja_raw"],
                        zh_indexed_path=fix["zh_indexed"],
                        zh_raw_path=fix["zh_raw"],
                        mapping_path=fix["mapping"],
                        target_header_path=fix["header"],
                        fixed_width_aliases_path=fix["aliases"],
                        compile_context_path=ctx,
                        event_root_path=fix["events"],
                        font_metrics=cat_font_metrics,
                        ja_raw_expected_repository=None,
                        ja_raw_expected_revision=None,
                    )

    def test_pr531_review_6358995476_direct_text_field_writes_and_shadowed_renderer_calls(self):
        """PR #531 review 6358995476: direct/alias Text.x & Text.tile_width stores (4935805047), shadowed/member text-state helper calls (4935805116), and shadowed/member enclosing renderer callbacks (4935805192)."""
        from unittest.mock import patch

        from scripts.localization.game_catalog.compiled_inputs import (
            CompiledInputError,
            validate_compiled_references,
        )
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
        )
        from scripts.localization.game_locales.width_contract import (
            TextWidthContractError,
            WidthMetrics,
            apply_width_contract,
            load_width_registry,
        )

        compiler = shutil.which("arm-none-eabi-gcc")
        if compiler is None:
            self.skipTest("arm-none-eabi-gcc is required for compiled renderer observations")
        registry = load_width_registry(ROOT / "texts/locales/mapping/text_width_contexts.json")
        m_6px = WidthMetrics(
            locale="en",
            style="system",
            ascii_widths={c: 6 for c in range(0x20, 0x7F)},
            cjk_widths={},
            native_english=True,
        )

        def _apply_robs(robs: dict, payloads: Sequence[bytes]) -> None:
            with patch(
                "scripts.localization.game_locales.width_contract.load_width_metrics",
                return_value=m_6px,
            ):
                apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=tuple(payloads),
                    registry=registry,
                    event_root=None,
                    compiled_models=(),
                    compiled_direct_system=robs["direct_system"],
                    compiled_direct_system_widths=robs["direct_system_widths"],
                    compiled_direct_system_strlen_ids=robs["direct_system_strlen_ids"],
                    compiled_direct_ascii_constraints=robs["direct_ascii_constraints"],
                    compiled_direct_text_constraints=robs["direct_text_constraints"],
                    compiled_direct_system_max_lines=robs["direct_system_max_lines"],
                    compiled_direct_single_line_system=robs["direct_single_line_system"],
                    compiled_direct_talk=robs["direct_talk"],
                    compiled_direct_talk_single_line=robs["direct_talk_single_line"],
                    compiled_direct_talk_single_line_widths=robs["direct_talk_single_line_widths"],
                    compiled_direct_box=robs["direct_box"],
                    compiled_direct_helpbox=robs["direct_helpbox"],
                    compiled_direct_cg=robs["direct_cg"],
                    compiled_direct_cg_widths=robs["direct_cg_widths"],
                    compiled_direct_cg_auto_size=robs["direct_cg_auto_size"],
                    compiled_direct_cg_heights=robs["direct_cg_heights"],
                    compiled_direct_subtitle=robs["direct_subtitle"],
                    compiled_ending_targets=robs["ending_targets"],
                    compiled_ending_title_targets=robs["ending_title_targets"],
                    compiled_ending_body_targets=robs["ending_body_targets"],
                    compiled_helpbox_max_lines=robs["helpbox_max_lines"],
                    fixed_label_ids=frozenset(),
                    description_target_ids=frozenset(),
                    character_name_targets=(),
                    item_name_targets=(),
                    rewrite=False,
                    native_english=True,
                )

        (ROOT / "build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="fe8-r6358995476-", dir=ROOT / "build") as tmp:
            work = Path(tmp)
            src = work / "unit.c"
            ctx = _write_context(
                work / "ctx.json",
                [
                    _unit_dict(
                        compiler,
                        logical_source="src/unit.c",
                        source_path=src,
                        object_path=work / "unit.o",
                        extra_flags=("-O0", "-g2"),
                    ),
                ],
            )

            # === 1. Finding 4935805047: Direct & alias-based Text.x and Text.tile_width stores ===
            # (1a) Exact repro vs equivalent setter call: `th.x = 200` == `Text_SetCursor(&th, 200)` -> 40px!
            #      Also verify alias forms (`p->x = 200`, `(&th)->x = 200`, `(*p).x = 200`, `hp->text.x = 200`,
            #      `p[1].x = 200`, `th.x += 200` == `Text_Skip(&th, 200)`).
            for label, body in (
                (
                    "setter-Text_SetCursor",
                    "    struct Text th;\n"
                    "    InitText(&th, 30);\n"
                    "    Text_SetCursor(&th, 200);\n"
                    "    Text_DrawString(&th, GetStringFromIndex(1));\n",
                ),
                (
                    "direct-th-dot-x",
                    "    struct Text th;\n"
                    "    InitText(&th, 30);\n"
                    "    th.x = 200;\n"
                    "    Text_DrawString(&th, GetStringFromIndex(1));\n",
                ),
                (
                    "alias-p-arrow-x",
                    "    struct Text th;\n"
                    "    struct Text *p = &th;\n"
                    "    InitText(&th, 30);\n"
                    "    p->x = 200;\n"
                    "    Text_DrawString(&th, GetStringFromIndex(1));\n",
                ),
                (
                    "addr-arrow-x",
                    "    struct Text th;\n"
                    "    InitText(&th, 30);\n"
                    "    (&th)->x = 200;\n"
                    "    Text_DrawString(&th, GetStringFromIndex(1));\n",
                ),
                (
                    "deref-dot-x",
                    "    struct Text th;\n"
                    "    struct Text *p = &th;\n"
                    "    InitText(&th, 30);\n"
                    "    (*p).x = 200;\n"
                    "    Text_DrawString(&th, GetStringFromIndex(1));\n",
                ),
                (
                    "member-holder-alias-x",
                    "    struct Holder { struct Text text; } h;\n"
                    "    struct Holder *hp = &h;\n"
                    "    InitText(&h.text, 30);\n"
                    "    hp->text.x = 200;\n"
                    "    Text_DrawString(&h.text, GetStringFromIndex(1));\n",
                ),
                (
                    "indexed-ptr-alias-x",
                    "    struct Text arr[2];\n"
                    "    struct Text *p = arr;\n"
                    "    InitText(&arr[1], 30);\n"
                    "    p[1].x = 200;\n"
                    "    Text_DrawString(&arr[1], GetStringFromIndex(1));\n",
                ),
                (
                    "compound-plus-eq-vs-Text_Skip",
                    "    struct Text th;\n"
                    "    InitText(&th, 30);\n"
                    "    th.x += 200;\n"
                    "    Text_DrawString(&th, GetStringFromIndex(1));\n",
                ),
                (
                    "setter-Text_Skip",
                    "    struct Text th;\n"
                    "    InitText(&th, 30);\n"
                    "    Text_Skip(&th, 200);\n"
                    "    Text_DrawString(&th, GetStringFromIndex(1));\n",
                ),
            ):
                with self.subTest(case=f"text-x-40px-{label}"):
                    src.write_text(
                        '#include "global.h"\n#include "fontgrp.h"\n'
                        "void Draw40(void) {\n"
                        + body
                        + "}\n",
                        encoding="ascii",
                    )
                    _, _, robs = validate_compiled_references(
                        ctx, target_count=4, return_renderer_observations=True
                    )
                    self.assertEqual(robs["direct_system_widths"].get(1), 40)
                    # 60px (10 chars * 6px) MUST be rejected against 40px; 36px (6 chars) PASSES!
                    with self.assertRaisesRegex(TextWidthContractError, r"60px.*40px"):
                        _apply_robs(robs, (b"\x00", b"AAAAAAAAAA\x00", b"B\x00", b"C\x00"))
                    _apply_robs(robs, (b"\x00", b"AAAAAA\x00", b"B\x00", b"C\x00"))

            # (1b) Direct & alias `tile_width` stores vs `InitText(&th, 2)`:
            #      - `InitText(&th, 30); th.tile_width = 2;` -> 16px (NOT 240px!)
            #      - `InitText(&th, 30); p->tile_width = 2;` -> 16px!
            #      - `InitText(&th, 30); th.x = 12; th.tile_width = 2;` -> 4px (tile_width does NOT reset x!)
            #      - `struct Text th = { .tile_width = 2, .x = 4 };` -> 12px!
            #      - `th.x = 300;` (u8 wraps to 44 on 30-tile=240px alloc) -> 196px!
            #      - `++th.x; th.x++;` on 2-tile=16px alloc -> 14px!
            #      - Unrelated `struct Vec2 v; v.x = dyn;` MUST NOT taint `th` (stays 240px)!
            src.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawTileWidthAndU8(int dyn) {\n"
                "    struct Text t0, t1, t2, t3;\n"
                "    struct Text *p1 = &t1;\n"
                "    struct Vec2 v;\n"
                "    v.x = dyn;\n"
                "    InitText(&t0, 30);\n"
                "    t0.tile_width = 2;\n"
                "    Text_DrawString(&t0, GetStringFromIndex(0));\n"
                "    InitText(&t1, 30);\n"
                "    t1.x = 12;\n"
                "    p1->tile_width = 2;\n"
                "    Text_DrawString(&t1, GetStringFromIndex(1));\n"
                "    struct Text t_init = { .tile_width = 2, .x = 4 };\n"
                "    Text_DrawString(&t_init, GetStringFromIndex(2));\n"
                "    InitText(&t2, 30);\n"
                "    t2.x = 300;\n"
                "    Text_DrawString(&t2, GetStringFromIndex(3));\n"
                "    (void)v.x;\n"
                "    InitText(&t3, 2);\n"
                "    ++t3.x;\n"
                "    t3.x++;\n"
                "    Text_DrawString(&t3, GetStringFromIndex(0));\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_tw = validate_compiled_references(
                ctx, target_count=4, return_renderer_observations=True
            )
            # msg 0 gets min(16 from t0, 14 from t3) = 14px
            self.assertEqual(robs_tw["direct_system_widths"].get(0), 14)
            # msg 1 gets 16 - 12 = 4px (tile_width write preserves prior Text.x!)
            self.assertEqual(robs_tw["direct_system_widths"].get(1), 4)
            # msg 2 gets 16 - 4 = 12px (struct Text aggregate initializer)
            self.assertEqual(robs_tw["direct_system_widths"].get(2), 12)
            # msg 3 gets 240 - (300 & 0xFF = 44) = 196px (u8 truncation)
            self.assertEqual(robs_tw["direct_system_widths"].get(3), 196)

            # (1c) Adversarial dynamic / non-constant / wrap / uninitialized / copy writes MUST FAIL CLOSED!
            for label, body, err_re in (
                (
                    "dynamic-th-x",
                    "    struct Text th;\n"
                    "    InitText(&th, 30);\n"
                    "    th.x = dyn;\n"
                    "    Text_DrawString(&th, GetStringFromIndex(1));\n",
                    r"unproven Text cursor",
                ),
                (
                    "dynamic-alias-p-x",
                    "    struct Text th;\n"
                    "    struct Text *p = &th;\n"
                    "    InitText(&th, 30);\n"
                    "    p->x = dyn;\n"
                    "    Text_DrawString(&th, GetStringFromIndex(1));\n",
                    r"unproven Text cursor",
                ),
                (
                    "dynamic-compound-x",
                    "    struct Text th;\n"
                    "    InitText(&th, 30);\n"
                    "    th.x += dyn;\n"
                    "    Text_DrawString(&th, GetStringFromIndex(1));\n",
                    r"unproven Text cursor",
                ),
                (
                    "loop-unreset-inc-x",
                    "    struct Text th;\n"
                    "    int i;\n"
                    "    InitText(&th, 30);\n"
                    "    for (i = 0; i < dyn; i++) { th.x += 8; }\n"
                    "    Text_DrawString(&th, GetStringFromIndex(1));\n",
                    r"unproven Text cursor",
                ),
                (
                    "decrement-x",
                    "    struct Text th;\n"
                    "    InitText(&th, 30);\n"
                    "    th.x = 12;\n"
                    "    th.x--;\n"
                    "    Text_DrawString(&th, GetStringFromIndex(1));\n",
                    r"unproven Text cursor",
                ),
                (
                    "dynamic-index-arr-x",
                    "    struct Text arr[2];\n"
                    "    InitText(&arr[0], 30);\n"
                    "    arr[dyn].x = dyn;\n"
                    "    Text_DrawString(&arr[0], GetStringFromIndex(1));\n",
                    r"unproven Text cursor",
                ),
                (
                    "dynamic-tile-width",
                    "    struct Text th;\n"
                    "    InitText(&th, 30);\n"
                    "    th.tile_width = dyn;\n"
                    "    Text_DrawString(&th, GetStringFromIndex(1));\n",
                    r"unresolved Text allocation width",
                ),
                (
                    "zero-tile-width",
                    "    struct Text th;\n"
                    "    InitText(&th, 30);\n"
                    "    th.tile_width = 0;\n"
                    "    Text_DrawString(&th, GetStringFromIndex(1));\n",
                    r"out-of-range Text allocation/cursor",
                ),
                (
                    "tile-width-without-x-init",
                    "    struct Text th;\n"
                    "    th.tile_width = 2;\n"
                    "    Text_DrawString(&th, GetStringFromIndex(1));\n",
                    r"unproven Text cursor",
                ),
                (
                    "whole-struct-copy-invalidates",
                    "    struct Text th;\n"
                    "    InitText(&th, 30);\n"
                    "    th = *other;\n"
                    "    Text_DrawString(&th, GetStringFromIndex(1));\n",
                    r"unresolved Text allocation width",
                ),
                (
                    "comma-arg-side-effect-x",
                    "    struct Text th;\n"
                    "    InitText(&th, 30);\n"
                    "    Text_DrawString(&th, (th.x = dyn, GetStringFromIndex(1)));\n",
                    r"unproven Text cursor",
                ),
                (
                    "cumulative-u8-wrap-x",
                    "    struct Text th;\n"
                    "    InitText(&th, 30);\n"
                    "    th.x = 200;\n"
                    "    th.x += 100;\n"
                    "    Text_DrawString(&th, GetStringFromIndex(1));\n",
                    r"out-of-range Text allocation/cursor",
                ),
                (
                    "param-ptr-dynamic-index-x",
                    "    InitText(param_p, 30);\n"
                    "    param_p[dyn].x = dyn;\n"
                    "    Text_DrawString(param_p, GetStringFromIndex(1));\n",
                    r"unproven Text cursor",
                ),
                (
                    "addr-taken-text-ptr-x",
                    "    struct Text th;\n"
                    "    struct Text *p = &th;\n"
                    "    InitText(&th, 30);\n"
                    "    TouchTextPtr(&p);\n"
                    "    p->x = dyn;\n"
                    "    Text_DrawString(&th, GetStringFromIndex(1));\n",
                    r"unproven Text cursor",
                ),
                (
                    "mutated-text-ptr-x",
                    "    struct Text arr[2];\n"
                    "    struct Text *p = arr;\n"
                    "    InitText(&arr[0], 30);\n"
                    "    p++;\n"
                    "    p->x = dyn;\n"
                    "    Text_DrawString(&arr[0], GetStringFromIndex(1));\n",
                    r"unproven Text cursor",
                ),
            ):
                with self.subTest(case=f"fail-closed-{label}"):
                    src.write_text(
                        '#include "global.h"\n#include "fontgrp.h"\n'
                        "void TouchTextPtr(struct Text **pp);\n"
                        "void BadDirectWrite(int dyn, const struct Text *other, struct Text *param_p) {\n"
                        "    (void)dyn; (void)other; (void)param_p;\n"
                        + body
                        + "}\n",
                        encoding="ascii",
                    )
                    with self.assertRaisesRegex(CompiledInputError, err_re):
                        validate_compiled_references(
                            ctx, target_count=4, return_renderer_observations=True
                        )

            # (1d) Ternary RHS/LHS, chained stores, PutDrawText with overridden tile_width,
            #      and unrelated struct `.x` (even via address-taken pointer) isolation!
            src.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "struct Pos { int x; int y; };\n"
                "void TouchPosPtr(struct Pos **pp);\n"
                "void AdvancedDirectWrites(int cond, int dyn, u16 *tm) {\n"
                "    struct Pos pos;\n"
                "    struct Pos *pp = &pos;\n"
                "    struct Text t0, t1, t2, t3;\n"
                "    struct Text *p2 = &t2;\n"
                "    InitText(&t0, 30);\n"
                "    t0.x = cond ? 10 : 200;\n"
                "    Text_DrawString(&t0, GetStringFromIndex(0));\n"
                "    InitText(&t1, 30);\n"
                "    InitText(&t2, 30);\n"
                "    (cond ? &t1 : &t2)->x = 200;\n"
                "    Text_DrawString(&t1, GetStringFromIndex(1));\n"
                "    p2->x = t2.x = 220;\n"
                "    Text_DrawString(&t2, GetStringFromIndex(2));\n"
                "    InitText(&t3, 30);\n"
                "    TouchPosPtr(&pp);\n"
                "    pp->x = dyn;\n"
                "    t3.tile_width = 2;\n"
                "    PutDrawText(&t3, tm, 0, 0, 30, GetStringFromIndex(3));\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_pos = validate_compiled_references(
                ctx, target_count=4, return_renderer_observations=True
            )
            self.assertEqual(robs_pos["direct_system_widths"].get(0), 40)
            self.assertEqual(robs_pos["direct_system_widths"].get(1), 40)
            self.assertEqual(robs_pos["direct_system_widths"].get(2), 20)
            self.assertEqual(robs_pos["direct_system_widths"].get(3), 16)

            # === 2. Finding 4935805116: Shadowed / member ClearText and other text-state helpers ===
            # (2a) Exact repro: fnptr param `ClearText`, typedef fnptr param, and member `ops->ClearText` /
            #      `ops.ClearText` MUST NOT reset cursor from 12px to 0px (remaining stays 4px, NOT 16px)!
            for label, decl, call_stmt in (
                (
                    "shadowed-param-ClearText",
                    "void DrawShadowClear(void (*ClearText)(struct Text *))",
                    "    ClearText(&th);\n",
                ),
                (
                    "typedef-param-ClearText",
                    "typedef void (*ClearCb)(struct Text *);\n"
                    "void DrawTypedefClear(ClearCb ClearText)",
                    "    ClearText(&th);\n",
                ),
                (
                    "member-arrow-ClearText",
                    "struct ClearOps { void (*ClearText)(struct Text *); };\n"
                    "void DrawMemberArrowClear(struct ClearOps *ops)",
                    "    ops->ClearText(&th);\n",
                ),
                (
                    "member-dot-ClearText",
                    "struct ClearOps { void (*ClearText)(struct Text *); };\n"
                    "void DrawMemberDotClear(struct ClearOps ops)",
                    "    ops.ClearText(&th);\n",
                ),
                (
                    "member-arrow-Text_SetCursor",
                    "struct CurOps { void (*Text_SetCursor)(struct Text *, int); };\n"
                    "void DrawMemberSetCursor(struct CurOps *ops)",
                    "    ops->Text_SetCursor(&th, 0);\n",
                ),
            ):
                with self.subTest(case=f"shadow-state-{label}"):
                    src.write_text(
                        '#include "global.h"\n#include "fontgrp.h"\n'
                        + decl
                        + " {\n"
                        "    struct Text th;\n"
                        "    InitText(&th, 2);\n"
                        "    Text_SetCursor(&th, 12);\n"
                        + call_stmt
                        + "    Text_DrawString(&th, GetStringFromIndex(1));\n"
                        "}\n",
                        encoding="ascii",
                    )
                    _, _, robs_sc = validate_compiled_references(
                        ctx, target_count=4, return_renderer_observations=True
                    )
                    self.assertEqual(robs_sc["direct_system_widths"].get(1), 4)
                    # A 6px label ("A") MUST be rejected against 4px (would slip through at 16px)!
                    with self.assertRaisesRegex(TextWidthContractError, r"6px.*4px"):
                        _apply_robs(robs_sc, (b"\x00", b"A\x00", b"B\x00", b"C\x00"))

            # (2b) Shadowed/member InitText cannot fabricate a wider 240px allocation, shadowed/member
            #      InitSystemTextFont / SetTextFontGlyphs cannot fabricate talk->system reset,
            #      and inner-block shadowing preserves real engine ClearText after the block!
            src.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "struct FakeOps {\n"
                "    void (*InitText)(struct Text *, int);\n"
                "    void (*InitSystemTextFont)(void);\n"
                "    void (*SetTextFontGlyphs)(int);\n"
                "};\n"
                "void ShadowAllocAndFont(struct FakeOps *ops, void (*cb_init)(struct Text *, int), void (*cb_clear)(struct Text *)) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 1);\n"
                "    ops->InitText(&th, 30);\n"
                "    {\n"
                "        void (*InitText)(struct Text *, int) = cb_init;\n"
                "        InitText(&th, 30);\n"
                "    }\n"
                "    Text_DrawString(&th, GetStringFromIndex(0));\n"
                "    struct Text th2;\n"
                "    InitText(&th2, 2);\n"
                "    Text_SetCursor(&th2, 12);\n"
                "    {\n"
                "        void (*ClearText)(struct Text *) = cb_clear;\n"
                "        ClearText(&th2);\n"
                "        Text_DrawString(&th2, GetStringFromIndex(1));\n"
                "    }\n"
                "    ClearText(&th2);\n"
                "    Text_DrawString(&th2, GetStringFromIndex(2));\n"
                "    InitTalkTextFont();\n"
                "    ops->InitSystemTextFont();\n"
                "    ops->SetTextFontGlyphs(0);\n"
                "    ClearText(&th2);\n"
                "    Text_DrawString(&th2, GetStringFromIndex(3));\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_af = validate_compiled_references(
                ctx, target_count=4, return_renderer_observations=True
            )
            # msg 0 stays 8px (member & inner-block shadowed InitText(&th, 30) ignored)
            self.assertEqual(robs_af["direct_system_widths"].get(0), 8)
            # msg 1 stays 4px (inner-block shadowed ClearText ignored)
            self.assertEqual(robs_af["direct_system_widths"].get(1), 4)
            # msg 2 gets 16px (real engine ClearText after inner block resets cursor!)
            self.assertEqual(robs_af["direct_system_widths"].get(2), 16)
            # msg 3 stays Talk font (member InitSystemTextFont / SetTextFontGlyphs(0) ignored!)
            self.assertIn(3, robs_af["direct_talk_single_line"])
            self.assertEqual(robs_af["direct_talk_single_line_widths"].get(3), 16)

            # (2c) Inner `extern void ClearText(struct Text *);` un-shadows parameter `ClearText` -> 16px!
            src.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void UnshadowClear(void (*ClearText)(struct Text *)) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 2);\n"
                "    Text_SetCursor(&th, 12);\n"
                "    ClearText(&th);\n"
                "    Text_DrawString(&th, GetStringFromIndex(1));\n"
                "    {\n"
                "        extern void ClearText(struct Text *);\n"
                "        ClearText(&th);\n"
                "        Text_DrawString(&th, GetStringFromIndex(2));\n"
                "    }\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_uc = validate_compiled_references(
                ctx, target_count=4, return_renderer_observations=True
            )
            self.assertEqual(robs_uc["direct_system_widths"].get(1), 4)
            self.assertEqual(robs_uc["direct_system_widths"].get(2), 16)

            # === 3. Finding 4935805192: Shadowed / member Text_DrawString & sibling enclosing consumers ===
            # (3a) Exact repro: shadowed fnptr param `Text_DrawString`, member `ops->Text_DrawString`,
            #      `ops.Text_DrawString`, and shadowed/member `PutDrawText` / `StartSubtitleHelp` /
            #      `StartTalkExt` MUST NOT attach 8px / subtitle / talk renderer constraints!
            for label, decl, call_stmt in (
                (
                    "shadowed-param-Text_DrawString",
                    "void DrawShadowCb(void (*Text_DrawString)(struct Text *, const char *))",
                    "    Text_DrawString(&th, GetStringFromIndex(1));\n",
                ),
                (
                    "typedef-param-Text_DrawString",
                    "typedef void (*DrawCb)(struct Text *, const char *);\n"
                    "void DrawTypedefCb(DrawCb Text_DrawString)",
                    "    Text_DrawString(&th, GetStringFromIndex(1));\n",
                ),
                (
                    "member-arrow-Text_DrawString",
                    "struct DrawOps { void (*Text_DrawString)(struct Text *, const char *); };\n"
                    "void DrawMemberArrowCb(struct DrawOps *ops)",
                    "    ops->Text_DrawString(&th, GetStringFromIndex(1));\n",
                ),
                (
                    "member-dot-Text_DrawString",
                    "struct DrawOps { void (*Text_DrawString)(struct Text *, const char *); };\n"
                    "void DrawMemberDotCb(struct DrawOps ops)",
                    "    ops.Text_DrawString(&th, GetStringFromIndex(1));\n",
                ),
                (
                    "member-arrow-PutDrawText",
                    "struct PutOps { void (*PutDrawText)(struct Text *, u16 *, int, int, int, const char *); };\n"
                    "void DrawMemberPut(struct PutOps *ops, u16 *tm)",
                    "    ops->PutDrawText(&th, tm, 0, 0, 1, GetStringFromIndex(1));\n",
                ),
                (
                    "member-arrow-StartSubtitleHelp",
                    "struct SubOps { void (*StartSubtitleHelp)(void *, const char *); };\n"
                    "void DrawMemberSub(struct SubOps *ops)",
                    "    ops->StartSubtitleHelp(0, GetStringFromIndex(1));\n",
                ),
                (
                    "shadowed-param-StartTalkExt",
                    "void DrawShadowTalk(void (*StartTalkExt)(int, int, const char *, void *))",
                    "    StartTalkExt(0, 0, GetStringFromIndex(1), 0);\n",
                ),
            ):
                with self.subTest(case=f"shadow-enclosing-{label}"):
                    src.write_text(
                        '#include "global.h"\n#include "fontgrp.h"\n'
                        + decl
                        + " {\n"
                        "    struct Text th;\n"
                        "    InitText(&th, 1);\n"
                        + call_stmt
                        + "}\n",
                        encoding="ascii",
                    )
                    _, _, robs_enc = validate_compiled_references(
                        ctx, target_count=4, return_renderer_observations=True
                    )
                    self.assertNotIn(1, robs_enc["direct_system_widths"])
                    self.assertNotIn(1, robs_enc["direct_single_line_system"])
                    self.assertNotIn(1, robs_enc["direct_subtitle"])
                    self.assertNotIn(1, robs_enc["direct_talk"])
                    # A 12px message ("AA" at 6px/char) MUST NOT be falsely rejected against 8px!
                    _apply_robs(robs_enc, (b"\x00", b"AA\x00", b"B\x00", b"C\x00"))

            # (3b) Inner-block shadowed `Text_DrawString` followed by real engine `Text_DrawString`,
            #      plus inner `extern` un-shadowing AND TU-wide font-style shadowing isolation!
            src.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "struct FontOps { void (*InitTalkTextFont)(void); };\n"
                "void FakeTalkFont(void (*InitTalkTextFont)(void), struct FontOps *ops) {\n"
                "    InitTalkTextFont();\n"
                "    ops->InitTalkTextFont();\n"
                "}\n"
                "void MixedShadowDraw(void (*cb)(struct Text *, const char *)) {\n"
                "    struct Text th;\n"
                "    InitTextFont(0, 0, 0, 0);\n"
                "    InitText(&th, 1);\n"
                "    {\n"
                "        void (*Text_DrawString)(struct Text *, const char *) = cb;\n"
                "        Text_DrawString(&th, GetStringFromIndex(1));\n"
                "    }\n"
                "    SetTextFont(0);\n"
                "    Text_DrawString(&th, GetStringFromIndex(2));\n"
                "}\n"
                "void ExternUnshadowDraw(void (*Text_DrawString)(struct Text *, const char *)) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 1);\n"
                "    Text_DrawString(&th, GetStringFromIndex(0));\n"
                "    {\n"
                "        extern void Text_DrawString(struct Text *, const char *);\n"
                "        Text_DrawString(&th, GetStringFromIndex(3));\n"
                "    }\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_mix = validate_compiled_references(
                ctx, target_count=4, return_renderer_observations=True
            )
            self.assertNotIn(0, robs_mix["direct_system_widths"])
            self.assertNotIn(1, robs_mix["direct_system_widths"])
            self.assertEqual(robs_mix["direct_system_widths"].get(2), 8)
            self.assertEqual(robs_mix["direct_system_widths"].get(3), 8)
            # Shadowed/member InitTalkTextFont in FakeTalkFont MUST NOT pollute SetTextFont(0) to talk!
            self.assertNotIn(2, robs_mix["direct_talk_single_line"])
            _apply_robs(robs_mix, (b"AA\x00", b"AA\x00", b"A\x00", b"A\x00"))
            with self.assertRaisesRegex(TextWidthContractError, r"12px.*8px"):
                _apply_robs(robs_mix, (b"AA\x00", b"AA\x00", b"AA\x00", b"A\x00"))
            with self.assertRaisesRegex(TextWidthContractError, r"12px.*8px"):
                _apply_robs(robs_mix, (b"AA\x00", b"AA\x00", b"A\x00", b"AA\x00"))

    def test_pr531_review_6359930384_cg_retained_geometry_weak_override_and_dyn_ext_ctrl(self):
        """PR #531 Review 6359930384: CG retained geometry (4936580916), overridden weak renderer callers (4936581010), and localized dynamic extended controls (4936581135)."""
        from unittest.mock import patch
        from scripts.localization.game_catalog.compiled_inputs import (
            CompiledInputError,
            validate_compiled_references,
        )
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
        )
        from scripts.localization.game_locales.width_contract import (
            TextWidthContractError,
            WidthMetrics,
            apply_width_contract,
            load_width_registry,
        )

        compiler = shutil.which("arm-none-eabi-gcc")
        if compiler is None:
            self.skipTest("arm-none-eabi-gcc is required for compiled renderer observations")
        registry = load_width_registry(ROOT / "texts/locales/mapping/text_width_contexts.json")
        ascii_6 = {code: 6 for code in range(0x20, 0x80)}
        en_m = WidthMetrics(
            locale="en", style="system", ascii_widths=ascii_6, cjk_widths={}, native_english=True
        )
        fr_m = WidthMetrics(
            locale="fr", style="system", ascii_widths=ascii_6, cjk_widths={}, native_english=False
        )

        def _apply_robs(
            robs: dict[str, Any],
            payloads: Sequence[bytes],
            *,
            locale: str = "en",
        ):
            m_use = fr_m if locale == "fr" else en_m
            with patch(
                "scripts.localization.game_locales.width_contract.load_width_metrics",
                return_value=m_use,
            ):
                return apply_width_contract(
                    repo_root=ROOT,
                    locale=locale,
                    target_payloads=tuple(payloads),
                    registry=registry,
                    event_root=None,
                    compiled_models=(),
                    compiled_direct_system=robs["direct_system"],
                    compiled_direct_system_widths=robs["direct_system_widths"],
                    compiled_direct_system_strlen_ids=robs["direct_system_strlen_ids"],
                    compiled_direct_ascii_constraints=robs["direct_ascii_constraints"],
                    compiled_direct_text_constraints=robs["direct_text_constraints"],
                    compiled_direct_system_max_lines=robs["direct_system_max_lines"],
                    compiled_direct_single_line_system=robs["direct_single_line_system"],
                    compiled_direct_talk=robs["direct_talk"],
                    compiled_direct_talk_single_line=robs["direct_talk_single_line"],
                    compiled_direct_talk_single_line_widths=robs["direct_talk_single_line_widths"],
                    compiled_direct_box=robs["direct_box"],
                    compiled_direct_helpbox=robs["direct_helpbox"],
                    compiled_direct_cg=robs["direct_cg"],
                    compiled_direct_cg_widths=robs["direct_cg_widths"],
                    compiled_direct_cg_auto_size=robs["direct_cg_auto_size"],
                    compiled_direct_cg_heights=robs["direct_cg_heights"],
                    compiled_direct_subtitle=robs["direct_subtitle"],
                    compiled_ending_targets=robs["ending_targets"],
                    compiled_ending_title_targets=robs["ending_title_targets"],
                    compiled_ending_body_targets=robs["ending_body_targets"],
                    compiled_helpbox_max_lines=robs["helpbox_max_lines"],
                    fixed_label_ids=frozenset(),
                    description_target_ids=frozenset(),
                    character_name_targets=(),
                    item_name_targets=(),
                    rewrite=False,
                    native_english=(locale == "en"),
                )

        tmp_root = ROOT / "build"
        tmp_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="fe8-r6359930384-", dir=tmp_root) as tmp:
            work = Path(tmp)
            src_a = work / "r54_a.c"
            src_b = work / "r54_b.c"
            src_c = work / "r54_c.c"
            u_a = _unit_dict(
                compiler,
                logical_source="src/r54_a.c",
                source_path=src_a,
                object_path=work / "r54_a.o",
                extra_flags=("-O0", "-g2"),
            )
            u_b = _unit_dict(
                compiler,
                logical_source="src/r54_b.c",
                source_path=src_b,
                object_path=work / "r54_b.o",
                extra_flags=("-O0", "-g2"),
            )
            u_c = _unit_dict(
                compiler,
                logical_source="src/r54_c.c",
                source_path=src_c,
                object_path=work / "r54_c.o",
                extra_flags=("-O0", "-g2"),
            )
            ctx_1 = _write_context(work / "ctx_1.json", [u_a])
            ctx_ab = _write_context(work / "ctx_ab.json", [u_a, u_b])
            ctx_ba = _write_context(work / "ctx_ba.json", [u_b, u_a])
            ctx_abc = _write_context(work / "ctx_abc.json", [u_a, u_b, u_c])
            ctx_bac = _write_context(work / "ctx_bac.json", [u_b, u_a, u_c])

            cg_hdr = (
                '#include "global.h"\n#include "proc.h"\n#include "cgtext.h"\n'
                "extern struct ProcCmd gProcScr_CgTextMain[];\n"
            )

            # === 1. Finding 4936580916: Retained CG proc geometry & choice-row capacity ===
            # (1a) Opening an 8x2 CG box then requesting message 2 with 20x4 WITHOUT ending
            #      retains 64px width AND boxHeight=2 choice capacity (slots 0..1)!
            src_a.write_text(
                cg_hdr
                + "void ShowTwoUnended(void) {\n"
                "    StartCgText(0, 0, 8, 2, 1, 0, -1, 0);\n"
                "    StartCgText(0, 0, 20, 4, 2, 0, -1, 0);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_cg_u = validate_compiled_references(
                ctx_1, target_count=4, return_renderer_observations=True
            )
            self.assertEqual(robs_cg_u["direct_cg_widths"].get(2), 64)
            self.assertEqual(robs_cg_u["direct_cg_heights"].get(2), 2)
            # 72px fits 160px (20 tiles) but overflows retained 64px (8 tiles)!
            with self.assertRaisesRegex(TextWidthContractError, r"72px.*64px"):
                _apply_robs(robs_cg_u, (b"\x00", b"Hi\x00", b"A" * 12 + b"\x00", b"\x00"))
            # Choice stream `Q[Yes]` fits boxHeight=4 (displayed rows 0..1), overflows retained boxHeight=2 (displayed row 0..0)!
            with self.assertRaisesRegex(TextWidthContractError, r"boxHeight=2"):
                _apply_robs(robs_cg_u, (b"\x00", b"Hi\x00", b"Q\x18\x00", b"\x00"))
            _apply_robs(robs_cg_u, (b"\x00", b"Hi\x00", b"Hi\x00", b"\x00"))

            # (1b) Establishing previous proc ended (EndCgText, Proc_End(Proc_Find(gProcScr_CgTextMain)),
            #      if (!CgTextExists()), or while (CgTextExists())) allows message 2 to use 160px & boxHeight=4!
            for label, body in (
                (
                    "EndCgText",
                    "StartCgText(0, 0, 8, 2, 1, 0, -1, 0);\n"
                    "    EndCgText();\n"
                    "    StartCgText(0, 0, 20, 4, 2, 0, -1, 0);\n",
                ),
                (
                    "Proc_End_Proc_Find",
                    "StartCgText(0, 0, 8, 2, 1, 0, -1, 0);\n"
                    "    Proc_End(Proc_Find(gProcScr_CgTextMain));\n"
                    "    StartCgText(0, 0, 20, 4, 2, 0, -1, 0);\n",
                ),
                (
                    "guard_not_exists",
                    "StartCgText(0, 0, 8, 2, 1, 0, -1, 0);\n"
                    "    if (!CgTextExists()) {\n"
                    "        StartCgText(0, 0, 20, 4, 2, 0, -1, 0);\n"
                    "    }\n",
                ),
                (
                    "while_exists",
                    "StartCgText(0, 0, 8, 2, 1, 0, -1, 0);\n"
                    "    while (CgTextExists()) {}\n"
                    "    StartCgText(0, 0, 20, 4, 2, 0, -1, 0);\n",
                ),
            ):
                with self.subTest(case=f"cg-ended-{label}"):
                    src_a.write_text(
                        cg_hdr + f"void ShowEnded(void) {{\n    {body}}}\n",
                        encoding="ascii",
                    )
                    _, _, robs_e = validate_compiled_references(
                        ctx_1, target_count=4, return_renderer_observations=True
                    )
                    self.assertEqual(robs_e["direct_cg_widths"].get(2), 160)
                    self.assertEqual(robs_e["direct_cg_heights"].get(2), 4)
                    _apply_robs(robs_e, (b"\x00", b"Hi\x00", b"A" * 20 + b"\x00", b"\x00"))
                    _apply_robs(robs_e, (b"\x00", b"Hi\x00", b"Q\x18\x00", b"\x00"))

            # (1c) FadeOutCgText(), conditional EndCgText(), and shadowed EndCgText() do NOT establish end!
            for label, body in (
                (
                    "FadeOutCgText",
                    "StartCgText(0, 0, 8, 2, 1, 0, -1, 0);\n"
                    "    FadeOutCgText();\n"
                    "    StartCgText(0, 0, 20, 4, 2, 0, -1, 0);\n",
                ),
                (
                    "conditional_EndCgText",
                    "StartCgText(0, 0, 8, 2, 1, 0, -1, 0);\n"
                    "    if (flag) EndCgText();\n"
                    "    StartCgText(0, 0, 20, 4, 2, 0, -1, 0);\n",
                ),
                (
                    "shadowed_EndCgText",
                    "StartCgText(0, 0, 8, 2, 1, 0, -1, 0);\n"
                    "    {\n"
                    "        void (*EndCgText)(void) = DummyNoop;\n"
                    "        EndCgText();\n"
                    "    }\n"
                    "    StartCgText(0, 0, 20, 4, 2, 0, -1, 0);\n",
                ),
            ):
                with self.subTest(case=f"cg-not-ended-{label}"):
                    src_a.write_text(
                        cg_hdr
                        + "static void DummyNoop(void) {}\n"
                        + f"void ShowNotEnded(int flag) {{\n    (void)flag;\n    {body}}}\n",
                        encoding="ascii",
                    )
                    _, _, robs_ne = validate_compiled_references(
                        ctx_1, target_count=4, return_renderer_observations=True
                    )
                    self.assertEqual(robs_ne["direct_cg_widths"].get(2), 64)
                    self.assertEqual(robs_ne["direct_cg_heights"].get(2), 2)

            # Early return before EndCgText() MUST still leak retained (64px, h=2) to other callers!
            src_a.write_text(
                cg_hdr
                + "void OpenWithEarlyReturn(int flag) {\n"
                "    StartCgText(0, 0, 8, 2, 1, 0, -1, 0);\n"
                "    if (flag) return;\n"
                "    EndCgText();\n"
                "}\n"
                "void ShowLater(void) {\n"
                "    StartCgText(0, 0, 20, 4, 2, 0, -1, 0);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_eret = validate_compiled_references(
                ctx_1, target_count=4, return_renderer_observations=True
            )
            self.assertEqual(robs_eret["direct_cg_widths"].get(2), 64)
            self.assertEqual(robs_eret["direct_cg_heights"].get(2), 2)

            # (1d) ProcCmd scripts: PROC_WHILE(CgTextExists) proves previous proc ended (mirroring
            #      src/classchg-event.c), whereas omitting it (or yielding with PROC_SLEEP) retains 64px & h=2!
            src_a.write_text(
                cg_hdr
                + "static void StepSmall(ProcPtr p) { (void)p; StartCgText(0, 0, 8, 2, 1, 0, -1, 0); }\n"
                "static void StepWide(ProcPtr p) { (void)p; StartCgText(0, 0, 20, 4, 2, 0, -1, 0); }\n"
                "const struct ProcCmd gProcSynced[] = {\n"
                "    PROC_CALL(StepSmall),\n"
                "    PROC_WHILE(CgTextExists),\n"
                "    PROC_CALL(StepWide),\n"
                "    PROC_WHILE(CgTextExists),\n"
                "    PROC_END,\n"
                "};\n",
                encoding="ascii",
            )
            _, _, robs_ps_ok = validate_compiled_references(
                ctx_1, target_count=4, return_renderer_observations=True
            )
            self.assertEqual(robs_ps_ok["direct_cg_widths"].get(2), 160)
            self.assertEqual(robs_ps_ok["direct_cg_heights"].get(2), 4)

            src_a.write_text(
                cg_hdr
                + "static void StepSmall(ProcPtr p) { (void)p; StartCgText(0, 0, 8, 2, 1, 0, -1, 0); }\n"
                "static void StepWide(ProcPtr p) { (void)p; StartCgText(0, 0, 20, 4, 2, 0, -1, 0); }\n"
                "const struct ProcCmd gProcUnsynced[] = {\n"
                "    PROC_CALL(StepSmall),\n"
                "    PROC_SLEEP(5),\n"
                "    PROC_CALL(StepWide),\n"
                "    PROC_END,\n"
                "};\n",
                encoding="ascii",
            )
            _, _, robs_ps_bad = validate_compiled_references(
                ctx_1, target_count=4, return_renderer_observations=True
            )
            self.assertEqual(robs_ps_bad["direct_cg_widths"].get(2), 64)
            self.assertEqual(robs_ps_bad["direct_cg_heights"].get(2), 2)

            # (1e) Unended auto-sized CG proc followed by another StartCgText fails closed;
            #      ending the auto-sized proc first succeeds!
            src_a.write_text(
                cg_hdr
                + "void AutoThenFixedBad(void) {\n"
                "    StartCgText(0, 0, -1, 4, 1, 0, -1, 0);\n"
                "    StartCgText(0, 0, 20, 4, 2, 0, -1, 0);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, r"active auto-sized CG proc"):
                validate_compiled_references(
                    ctx_1, target_count=4, return_renderer_observations=True
                )
            src_a.write_text(
                cg_hdr
                + "void AutoThenFixedEnded(void) {\n"
                "    StartCgText(0, 0, -1, 4, 1, 0, -1, 0);\n"
                "    EndCgText();\n"
                "    StartCgText(0, 0, 20, 4, 2, 0, -1, 0);\n"
                "    EndCgText();\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_auto_ok = validate_compiled_references(
                ctx_1, target_count=4, return_renderer_observations=True
            )
            self.assertEqual(robs_auto_ok["direct_cg_widths"].get(1), 224)
            self.assertEqual(robs_auto_ok["direct_cg_widths"].get(2), 160)

            # === 2. Finding 4936581010: Overridden weak caller excluded from renderer registration ===
            # (2a) Weak Draw uses 1-tile Text (8px) & 8x2 CG & small buffer, strong Draw uses 30-tile Text (240px):
            #      BOTH observation orders exclude the discarded weak body!
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void Draw(void) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 30);\n"
                "    Text_DrawString(&th, GetStringFromIndex(1));\n"
                "}\n",
                encoding="ascii",
            )
            src_b.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n#include "cgtext.h"\n'
                "extern void StartSubtitleHelp(void *p, const char *s);\n"
                "static const u16 sWeakIds[1] = { 1 };\n"
                "__attribute__((weak)) void Draw(int i) {\n"
                "    struct Text th;\n"
                "    char tiny[8];\n"
                "    InitText(&th, 1);\n"
                "    Text_DrawString(&th, GetStringFromIndex(1));\n"
                "    Text_DrawString(&th, GetStringFromIndex(sWeakIds[i]));\n"
                "    StartCgText(0, 0, 8, 2, 1, 0, -1, 0);\n"
                "    StartSubtitleHelp(0, GetStringFromIndex(1));\n"
                "    GetStringFromIndexInBuffer(1, tiny);\n"
                "}\n",
                encoding="ascii",
            )
            src_c.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "static void Draw(void) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 2);\n"
                "    Text_DrawString(&th, GetStringFromIndex(2));\n"
                "}\n"
                "void CallStaticDraw(void) { Draw(); }\n",
                encoding="ascii",
            )
            for label, ctx_cur in (("strong-then-weak", ctx_abc), ("weak-then-strong", ctx_bac)):
                with self.subTest(case="weak-override-renderer", order=label):
                    _, ref_rep, robs_wo = validate_compiled_references(
                        ctx_cur, target_count=4, return_renderer_observations=True
                    )
                    self.assertEqual(robs_wo["direct_system_widths"].get(1), 240)
                    self.assertNotIn(1, robs_wo["direct_cg"])
                    self.assertNotIn(1, robs_wo["direct_subtitle"])
                    self.assertNotIn("0x0001", ref_rep["dest_buffer_limits"])
                    # Static `Draw` in src_c MUST still be enforced (16px on message 2)!
                    self.assertEqual(robs_wo["direct_system_widths"].get(2), 16)
                    # 120px message 1 fits linked 30-tile (240px) strong Draw!
                    _apply_robs(robs_wo, (b"\x00", b"A" * 20 + b"\x00", b"AA\x00", b"\x00"))
                    # 18px message 2 still rejected by static Draw's 16px cap!
                    with self.assertRaisesRegex(TextWidthContractError, r"18px.*16px"):
                        _apply_robs(robs_wo, (b"\x00", b"A" * 20 + b"\x00", b"AAA\x00", b"\x00"))

            # (2b) Reverse: strong Draw uses 1-tile Text (8px) overriding weak Draw (30-tile) -> 8px enforced!
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void Draw(void) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 1);\n"
                "    Text_DrawString(&th, GetStringFromIndex(1));\n"
                "}\n",
                encoding="ascii",
            )
            src_b.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "__attribute__((weak)) void Draw(void) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 30);\n"
                "    Text_DrawString(&th, GetStringFromIndex(1));\n"
                "}\n",
                encoding="ascii",
            )
            for label, ctx_cur in (("strong-then-weak", ctx_ab), ("weak-then-strong", ctx_ba)):
                with self.subTest(case="strong-1tile-beats-weak-30tile", order=label):
                    _, _, robs_s1 = validate_compiled_references(
                        ctx_cur, target_count=4, return_renderer_observations=True
                    )
                    self.assertEqual(robs_s1["direct_system_widths"].get(1), 8)
                    with self.assertRaisesRegex(TextWidthContractError, r"12px.*8px"):
                        _apply_robs(robs_s1, (b"\x00", b"AA\x00", b"\x00", b"\x00"))

            # (2c) Unoverridden weak Draw (no strong definition) still enforces its 8px constraint!
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "__attribute__((weak)) void Draw(void) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 1);\n"
                "    Text_DrawString(&th, GetStringFromIndex(1));\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_wu = validate_compiled_references(
                ctx_1, target_count=4, return_renderer_observations=True
            )
            self.assertEqual(robs_wu["direct_system_widths"].get(1), 8)

            # === 3. Finding 4936581135: Compiled InitText(..., (GetStringTextLen(s)+7)/8) + localized 80 00 02 ===
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawDynLocalized(void) {\n"
                "    struct Text th;\n"
                "    const char *s = GetStringFromIndex(1);\n"
                "    int n = GetStringTextLen(s);\n"
                "    InitText(&th, (n + 7) / 8);\n"
                "    Text_DrawString(&th, s);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_dyn = validate_compiled_references(
                ctx_1, target_count=4, return_renderer_observations=True
            )
            # Localized 80 00 02 'A' 00 and 80 01 02 'A' 00 measure visible 'A' (6px -> 1 tile) cleanly,
            # while control-only 80 00 02 00 measures 0px -> 0 tiles and fails cleanly!
            _apply_robs(robs_dyn, (b"\x00", b"\x80\x00\x02A\x00", b"\x00", b"\x00"), locale="fr")
            _apply_robs(robs_dyn, (b"\x00", b"\x80\x01\x02A\x00", b"\x00", b"\x00"), locale="fr")
            with self.assertRaisesRegex(TextWidthContractError, r"outside valid u8 Text\.tile_width"):
                _apply_robs(
                    robs_dyn,
                    (b"\x00", b"\x80\x00\x02\x00", b"\x00", b"\x00"),
                    locale="fr",
                )

    def test_pr531_review_6361052005_talk_to_system_helpers_auto_choices_and_subtitle_controls(self) -> None:
        """PR #531 Review 6361052005: Talk->System helper propagation (4937538235), automatic ChoiceEntryInfo[2] pairing (4937538344), and English bytewise subtitle controls (4937538425)."""
        compiler = shutil.which("arm-none-eabi-gcc")
        if compiler is None:
            self.skipTest("arm-none-eabi-gcc not installed")
        from unittest.mock import patch
        from scripts.localization.game_catalog.compiled_inputs import (
            validate_compiled_references,
        )
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
        )
        from scripts.localization.game_locales.width_contract import (
            validate_payload_width,
        )

        registry = load_width_registry(ROOT / "texts/locales/mapping/text_width_contexts.json")
        # Asymmetric System vs Talk metrics:
        # - 'W' is 8px in System, 4px in Talk -> 3*'W' = 24px System (>16px) vs 12px Talk (<=16px)
        # - 'é' (U+00E9) exists ONLY in localized French Talk font, NOT in French System font!
        sys_widths = {c: 6 for c in range(0x20, 0x80)}
        sys_widths[ord("W")] = 8
        talk_widths = {c: 6 for c in range(0x20, 0x80)}
        talk_widths[ord("W")] = 4
        talk_widths[ord("A")] = 7  # 20 * 7 = 140px (2*140 + 8 = 288px > 240px!)
        talk_widths[ord("B")] = 5  # 20 * 5 = 100px (2*100 + 8 = 208px <= 240px!)
        en_metrics_by_style = {
            "system": WidthMetrics(
                locale="en",
                style="system",
                ascii_widths=dict(sys_widths),
                cjk_widths={},
                native_english=True,
            ),
            "talk": WidthMetrics(
                locale="en",
                style="talk",
                ascii_widths=dict(talk_widths),
                cjk_widths={},
                native_english=True,
            ),
        }
        en_utf8_metrics_by_style = {
            "system": WidthMetrics(
                locale="en",
                style="system",
                ascii_widths=dict(sys_widths),
                cjk_widths={},
                native_english=False,
            ),
            "talk": WidthMetrics(
                locale="en",
                style="talk",
                ascii_widths=dict(talk_widths),
                cjk_widths={},
                native_english=False,
            ),
        }
        fr_sys_only_missing_e = {
            "system": WidthMetrics(
                locale="fr",
                style="system",
                ascii_widths=dict(sys_widths),
                cjk_widths={c: w for c, w in sys_widths.items()},
                native_english=False,
            ),
            "talk": WidthMetrics(
                locale="fr",
                style="talk",
                ascii_widths=dict(talk_widths),
                cjk_widths={**talk_widths, ord("é"): 6},
                native_english=False,
            ),
        }

        def _apply_robs(
            robs: dict[str, Any],
            payloads: Sequence[bytes],
            *,
            locale: str = "en",
            metrics_override: dict[str, WidthMetrics] | None = None,
            native_english: bool | None = None,
        ):
            eff_native = (locale == "en") if native_english is None else native_english
            if metrics_override is not None:
                m_map = metrics_override
            elif locale == "fr":
                m_map = fr_sys_only_missing_e
            elif eff_native:
                m_map = en_metrics_by_style
            else:
                m_map = en_utf8_metrics_by_style

            def _fake_load_metrics(*_args: Any, style: str = "system", **_kw: Any) -> WidthMetrics:
                return m_map[style]

            with patch(
                "scripts.localization.game_locales.width_contract.load_width_metrics",
                side_effect=_fake_load_metrics,
            ):
                return apply_width_contract(
                    repo_root=ROOT,
                    locale=locale,
                    target_payloads=tuple(payloads),
                    registry=registry,
                    event_root=None,
                    compiled_models=(),
                    compiled_direct_system=robs["direct_system"],
                    compiled_direct_system_widths=robs["direct_system_widths"],
                    compiled_direct_system_strlen_ids=robs["direct_system_strlen_ids"],
                    compiled_direct_ascii_constraints=robs["direct_ascii_constraints"],
                    compiled_direct_text_constraints=robs["direct_text_constraints"],
                    compiled_direct_system_max_lines=robs["direct_system_max_lines"],
                    compiled_direct_single_line_system=robs["direct_single_line_system"],
                    compiled_direct_talk=robs["direct_talk"],
                    compiled_direct_talk_single_line=robs["direct_talk_single_line"],
                    compiled_direct_talk_single_line_widths=robs["direct_talk_single_line_widths"],
                    compiled_choice_pairs=robs["choice_entry_pairs"],
                    compiled_direct_box=robs["direct_box"],
                    compiled_direct_helpbox=robs["direct_helpbox"],
                    compiled_direct_cg=robs["direct_cg"],
                    compiled_direct_cg_widths=robs["direct_cg_widths"],
                    compiled_direct_cg_auto_size=robs["direct_cg_auto_size"],
                    compiled_direct_cg_heights=robs["direct_cg_heights"],
                    compiled_direct_subtitle=robs["direct_subtitle"],
                    compiled_ending_targets=robs["ending_targets"],
                    compiled_ending_title_targets=robs["ending_title_targets"],
                    compiled_ending_body_targets=robs["ending_body_targets"],
                    compiled_helpbox_max_lines=robs["helpbox_max_lines"],
                    fixed_label_ids=frozenset(),
                    description_target_ids=frozenset(),
                    character_name_targets=(),
                    item_name_targets=(),
                    rewrite=False,
                    native_english=eff_native,
                )

        tmp_root = ROOT / "build"
        tmp_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="fe8-r6361052005-", dir=tmp_root) as tmp:
            work = Path(tmp)
            src_a = work / "r55_a.c"
            src_b = work / "r55_b.c"
            u_a = _unit_dict(
                compiler,
                logical_source="src/r55_a.c",
                source_path=src_a,
                object_path=work / "r55_a.o",
                extra_flags=("-O0", "-g2"),
            )
            u_b = _unit_dict(
                compiler,
                logical_source="src/r55_b.c",
                source_path=src_b,
                object_path=work / "r55_b.o",
                extra_flags=("-O0", "-g2"),
            )
            ctx_1 = _write_context(work / "ctx_1.json", [u_a])
            ctx_2 = _write_context(work / "ctx_2.json", [u_a, u_b])

            # === 1. Finding 4937538235: Talk -> System helper propagation ===
            # (1a) Same-TU static helper, cross-TU helper, transitive wrapper helper,
            #      conditional restore helper, and early-return conditional helper:
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "extern void CrossTuRestoreSys(void);\n"
                "static void StaticRestoreSys(void) { SetTextFontGlyphs(0); }\n"
                "static void WrapRestoreSys(void) { StaticRestoreSys(); }\n"
                "static void MaybeRestoreSys(int c) { if (c) InitSystemTextFont(); }\n"
                "static void EarlyReturnRestoreSys(int c) {\n"
                "    if (c) return;\n"
                "    ResetText();\n"
                "}\n"
                "static void DownstreamDraw(void) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 2);\n"
                "    Text_DrawString(&th, GetStringFromIndex(6));\n"
                "}\n"
                "void DrawAfterUncondRestore(void) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 2);\n"
                "    SetTextFontGlyphs(1);\n"
                "    WrapRestoreSys();\n"
                "    Text_DrawString(&th, GetStringFromIndex(1));\n"
                "}\n"
                "void DrawAfterCrossTuRestore(void) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 2);\n"
                "    InitTalkTextFont();\n"
                "    CrossTuRestoreSys();\n"
                "    Text_DrawString(&th, GetStringFromIndex(2));\n"
                "}\n"
                "void DrawAfterCondRestore(int c) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 2);\n"
                "    SetTextFontGlyphs(1);\n"
                "    if (c) StaticRestoreSys();\n"
                "    Text_DrawString(&th, GetStringFromIndex(3));\n"
                "}\n"
                "void DrawAfterHelperMaybeRestore(int c) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 2);\n"
                "    SetTextFontGlyphs(1);\n"
                "    MaybeRestoreSys(c);\n"
                "    Text_DrawString(&th, GetStringFromIndex(4));\n"
                "}\n"
                "void DrawAfterEarlyReturnRestore(int c) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 2);\n"
                "    SetTextFontGlyphs(1);\n"
                "    EarlyReturnRestoreSys(c);\n"
                "    Text_DrawString(&th, GetStringFromIndex(5));\n"
                "}\n"
                "void CallDownstreamAfterRestore(void) {\n"
                "    SetTextFontGlyphs(1);\n"
                "    CrossTuRestoreSys();\n"
                "    DownstreamDraw();\n"
                "}\n",
                encoding="ascii",
            )
            src_b.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void CrossTuRestoreSys(void) { SetTextFontGlyphs(0); }\n",
                encoding="ascii",
            )
            _, _, robs_f1 = validate_compiled_references(
                ctx_2, target_count=8, return_renderer_observations=True
            )
            # Msg 1 & 2: unconditionally restored to System (16px System, NOT Talk).
            self.assertEqual(robs_f1["direct_system_widths"].get(1), 16)
            self.assertIn(1, robs_f1["direct_single_line_system"])
            self.assertNotIn(1, robs_f1["direct_talk_single_line"])
            self.assertEqual(robs_f1["direct_system_widths"].get(2), 16)
            self.assertIn(2, robs_f1["direct_single_line_system"])
            self.assertNotIn(2, robs_f1["direct_talk_single_line"])
            # Msg 3, 4, 5: conditionally restored -> BOTH System AND Talk qualified at 16px!
            for mid in (3, 4, 5):
                self.assertEqual(robs_f1["direct_system_widths"].get(mid), 16)
                self.assertIn(mid, robs_f1["direct_single_line_system"])
                self.assertEqual(robs_f1["direct_talk_single_line_widths"].get(mid), 16)
                self.assertIn(mid, robs_f1["direct_talk_single_line"])
            # Msg 6: DownstreamDraw called only after unconditional System restore -> System only!
            self.assertEqual(robs_f1["direct_system_widths"].get(6), 16)
            self.assertNotIn(6, robs_f1["direct_talk_single_line"])

            # End-to-end width + glyph enforcement on msg 1 (unconditional Talk->System restore):
            # "WWW" = 24px in System (>16px!) vs 12px in Talk (<=16px) -> MUST FAIL!
            base_ok = [b"\x00", b"WW\x00", b"WW\x00", b"WW\x00", b"WW\x00", b"WW\x00", b"WW\x00", b"\x00"]
            _apply_robs(robs_f1, base_ok, locale="en")
            bad_sys_width = list(base_ok)
            bad_sys_width[1] = b"WWW\x00"
            with self.assertRaisesRegex(TextWidthContractError, r"24px, exceeding 16px"):
                _apply_robs(robs_f1, bad_sys_width, locale="en")
            # Missing System glyph 'é' (present in Talk font only) -> MUST FAIL under French!
            bad_sys_glyph = list(base_ok)
            bad_sys_glyph[2] = "é".encode("utf-8") + b"\x00"
            with self.assertRaisesRegex(TextWidthContractError, r"missing glyph|U\+00E9"):
                _apply_robs(robs_f1, bad_sys_glyph, locale="fr")

            # === 2. Finding 4937538344: Automatic ChoiceEntryInfo[2] initializers & assignments ===
            # (2a) Automatic brace initializer (two 140px labels: each fits 240px alone, combined 288px > 240px!)
            src_a.write_text(
                '#include "global.h"\n#include "scene.h"\n'
                "extern void StartTalkChoice(const struct ChoiceEntryInfo *, struct Text *, u16 *, int, int, ProcPtr);\n"
                "void AutoChoiceInit(struct Text *th, u16 *tm) {\n"
                "    struct ChoiceEntryInfo choices[2] = { { 1, 0 }, { 2, 0 } };\n"
                "    StartTalkChoice(choices, th, tm, 0, 0, 0);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_ci = validate_compiled_references(
                ctx_1, target_count=8, return_renderer_observations=True
            )
            self.assertIn((1, 2), robs_ci["choice_entry_pairs"])
            # 20 * 'A' = 140px each -> 140 + 8 + 140 = 288px > 240px -> MUST FAIL!
            payloads_140 = (b"\x00", b"A" * 20 + b"\x00", b"A" * 20 + b"\x00", b"\x00", b"\x00", b"\x00", b"\x00", b"\x00")
            with self.assertRaisesRegex(TextWidthContractError, r"combined Talk choice layout right edge"):
                _apply_robs(robs_ci, payloads_140, locale="en")
            # Positive control: 20 * 'B' = 100px each -> 100 + 8 + 100 = 208px <= 240px -> PASSES!
            payloads_100 = (b"\x00", b"B" * 20 + b"\x00", b"B" * 20 + b"\x00", b"\x00", b"\x00", b"\x00", b"\x00", b"\x00")
            _apply_robs(robs_ci, payloads_100, locale="en")

            # (2b) Automatic field assignments, identical labels ({1,0},{1,0}), nested struct members,
            #      pointer arithmetic (p->msgid / p[1].msgid), hybrid init + table RHS, and dynamic index:
            src_a.write_text(
                '#include "global.h"\n#include "scene.h"\n'
                "struct LocalTwoChoices { struct ChoiceEntryInfo a[2]; struct ChoiceEntryInfo b[2]; };\n"
                "static const u16 sAltRight[2] = { 5, 6 };\n"
                "void AutoChoiceAssign(void) {\n"
                "    struct ChoiceEntryInfo choices[2];\n"
                "    choices[0].msgid = 1;\n"
                "    choices[1].msgid = 2;\n"
                "}\n"
                "void AutoChoiceIdentical(void) {\n"
                "    struct ChoiceEntryInfo same[2] = { { 1, 0 }, { 1, 0 } };\n"
                "    (void)same;\n"
                "}\n"
                "void AutoChoiceNestedAndHybrid(int idx) {\n"
                "    struct LocalTwoChoices tc = {\n"
                "        .a = { { 3, 0 }, { 4, 0 } },\n"
                "        .b = { { 1, 0 } },\n"
                "    };\n"
                "    tc.b[1].msgid = sAltRight[idx];\n"
                "}\n"
                "void PtrChoiceAssign(struct ChoiceEntryInfo *p) {\n"
                "    p->msgid = 2;\n"
                "    p[1].msgid = 7;\n"
                "}\n"
                "void DynIdxChoiceAssign(int idx) {\n"
                "    struct ChoiceEntryInfo dyn[2] = { { 1, 0 }, { 2, 0 } };\n"
                "    dyn[idx].msgid = 4;\n"
                "}\n"
                "void AliasedPtrChoiceAssign(void) {\n"
                "    struct ChoiceEntryInfo loc[2] = { { 5, 0 }, { 2, 0 } };\n"
                "    struct ChoiceEntryInfo *ap = loc;\n"
                "    ap[1].msgid = 7;\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_ca = validate_compiled_references(
                ctx_1, target_count=8, return_renderer_observations=True
            )
            self.assertIn((1, 2), robs_ca["choice_entry_pairs"])
            self.assertIn((1, 1), robs_ca["choice_entry_pairs"])
            self.assertIn((3, 4), robs_ca["choice_entry_pairs"])
            # Partial init of tc.b gives implied-zero (1, 0), and tc.b[1].msgid = sAltRight[idx] adds (1, 5), (1, 6).
            self.assertIn((1, 0), robs_ca["choice_entry_pairs"])
            self.assertIn((1, 5), robs_ca["choice_entry_pairs"])
            self.assertIn((1, 6), robs_ca["choice_entry_pairs"])
            # Pointer p->msgid = 2; p[1].msgid = 7 pairs (2, 7)!
            self.assertIn((2, 7), robs_ca["choice_entry_pairs"])
            # Dynamic index dyn[idx].msgid = 4 can hit either slot 0 or slot 1 -> (4, 2), (1, 4), (4, 4)!
            self.assertIn((4, 2), robs_ca["choice_entry_pairs"])
            self.assertIn((1, 4), robs_ca["choice_entry_pairs"])
            self.assertIn((4, 4), robs_ca["choice_entry_pairs"])
            # Local pointer alias ap = loc; ap[1].msgid = 7 pairs (5, 7)!
            self.assertIn((5, 7), robs_ca["choice_entry_pairs"])
            # Distinct nested arrays tc.a and tc.b MUST NOT cross-pair!
            self.assertNotIn((3, 5), robs_ca["choice_entry_pairs"])
            self.assertNotIn((3, 0), robs_ca["choice_entry_pairs"])
            # Field-assignment pair (1, 2) rejects two 140px labels end-to-end!
            with self.assertRaisesRegex(TextWidthContractError, r"combined Talk choice layout right edge"):
                _apply_robs(robs_ca, payloads_140, locale="en")

            # === 3. Finding 4937538425: English bytewise subtitle controls (0x02 [2NL], etc.) ===
            for is_native in (True, False):
                en_sub_m = WidthMetrics(
                    locale="en",
                    style="talk",
                    ascii_widths={c: 6 for c in range(0x20, 0x7F)},
                    cjk_widths={},
                    native_english=is_native,
                )
                # 66 * [2NL] (0x02) -> 66 fallback '?' glyphs = 396px (13 sprites, fits!)
                st_ok = validate_payload_width(
                    b"\x02" * 66 + b"\x00",
                    metrics=en_sub_m,
                    max_pixels=None,
                    source_name=f"sub-2nl-66-native={is_native}",
                    renderer=TextRenderer.SUBTITLE,
                )
                self.assertEqual(st_ok["max_line_width"], 396)
                # 67 * [2NL] -> 402px -> 14 sprites > 13-entry PutSubtitleHelpText lut -> FAILS!
                with self.assertRaisesRegex(TextWidthContractError, r"13-entry PutSubtitleHelpText lut"):
                    validate_payload_width(
                        b"\x02" * 67 + b"\x00",
                        metrics=en_sub_m,
                        max_pixels=None,
                        source_name=f"sub-2nl-67-native={is_native}",
                        renderer=TextRenderer.SUBTITLE,
                    )
                # 70 * [2NL] -> 420px -> overflows 2-entry SubtitleHelpProc.text capacity -> FAILS!
                with self.assertRaisesRegex(TextWidthContractError, r"2-entry SubtitleHelpProc\.text capacity"):
                    validate_payload_width(
                        b"\x02" * 70 + b"\x00",
                        metrics=en_sub_m,
                        max_pixels=None,
                        source_name=f"sub-2nl-70-native={is_native}",
                        renderer=TextRenderer.SUBTITLE,
                    )
                # 35 * 2-byte extended control (0x80 0x04) = 70 raw bytes -> 420px -> FAILS!
                with self.assertRaisesRegex(TextWidthContractError, r"2-entry SubtitleHelpProc\.text capacity"):
                    validate_payload_width(
                        b"\x80\x04" * 35 + b"\x00",
                        metrics=en_sub_m,
                        max_pixels=None,
                        source_name=f"sub-ext-70-native={is_native}",
                        renderer=TextRenderer.SUBTITLE,
                    )
                # Control byte after [NL] (0x01) is truncated by `while (*iter > 1)` -> FAILS!
                with self.assertRaisesRegex(TextWidthContractError, r"visible content after \[NL\]"):
                    validate_payload_width(
                        b"A\x01\x02\x00",
                        metrics=en_sub_m,
                        max_pixels=None,
                        source_name=f"sub-nl-2nl-native={is_native}",
                        renderer=TextRenderer.SUBTITLE,
                    )
            # End-to-end compiled StartSubtitleHelp admission rejects repeated [2NL] controls!
            src_a.write_text(
                '#include "global.h"\n#include "bb.h"\n'
                "void ShowSub(void *proc) {\n"
                "    StartSubtitleHelp(proc, GetStringFromIndex(1));\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_sub = validate_compiled_references(
                ctx_1, target_count=4, return_renderer_observations=True
            )
            self.assertIn(1, robs_sub["direct_subtitle"])
            with self.assertRaisesRegex(TextWidthContractError, r"2-entry SubtitleHelpProc\.text capacity"):
                _apply_robs(
                    robs_sub,
                    (b"\x00", b"\x02" * 70 + b"\x00", b"\x00", b"\x00"),
                    locale="en",
                )
            # Multi-locale English (native_english=False, locale="en") ALSO draws bytewise via Text_DrawCharacterAscii!
            with self.assertRaisesRegex(TextWidthContractError, r"13-entry PutSubtitleHelpText lut"):
                _apply_robs(
                    robs_sub,
                    (b"\x00", b"\x02" * 67 + b"\x00", b"\x00", b"\x00"),
                    locale="en",
                    native_english=False,
                )
            # Localized non-English (e.g. French, Text_UsesLocalizedFont() == TRUE) skips controls via TextUtf8_Next!
            _apply_robs(
                robs_sub,
                (b"\x00", b"\x02" * 70 + b"Bonjour\x00", b"\x00", b"\x00"),
                locale="fr",
                native_english=False,
            )

    def test_pr531_review_6361875154_round56_all_findings(self) -> None:
        """PR #531 Review 6361875154: multiline Talk static width (4938239555), ItemData table ownership (4938239613), missing visible glyph rejection (4938239676), helper entry root seeding + Talk->System (4938239761/4937538235), English raw-byte TEXT (4938239808), and ChoiceEntryInfo compound/copy/alias pairing (4937538344)."""
        from scripts.localization.game_catalog.compiled_inputs import (
            validate_compiled_references,
        )
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
        )
        from scripts.localization.game_locales.width_contract import (
            TextRenderer,
            WidthMetrics,
            _wrap_one_line,
            validate_payload_width,
        )

        # === 1. Findings 4938239676 & 4938239808: missing visible glyph rejection & English raw-byte TEXT ===
        for is_native in (True, False):
            # (1a) Missing visible glyph 'A' (0x41) while '?' (0x3F) is present MUST FAIL across
            #      ordinary English TEXT, direct bytewise_ascii, English SUBTITLE, and _wrap_one_line!
            no_a_widths = {c: 6 for c in range(0x20, 0x7F) if c != 0x41}
            en_no_a = WidthMetrics(
                locale="en",
                style="system",
                ascii_widths=no_a_widths,
                cjk_widths={},
                native_english=is_native,
            )
            with self.assertRaisesRegex(TextWidthContractError, r"U\+0041.*absent"):
                validate_payload_width(
                    b"A\x00",
                    metrics=en_no_a,
                    max_pixels=240,
                    source_name=f"en-text-missing-A-native={is_native}",
                    renderer=TextRenderer.TEXT,
                )
            with self.assertRaisesRegex(TextWidthContractError, r"U\+0041.*absent"):
                validate_payload_width(
                    b"A\x00",
                    metrics=en_no_a,
                    max_pixels=240,
                    source_name=f"en-ascii-missing-A-native={is_native}",
                    renderer=TextRenderer.TEXT,
                    bytewise_ascii=True,
                )
            with self.assertRaisesRegex(TextWidthContractError, r"U\+0041.*absent"):
                validate_payload_width(
                    b"A\x00",
                    metrics=en_no_a,
                    max_pixels=None,
                    source_name=f"en-sub-missing-A-native={is_native}",
                    renderer=TextRenderer.SUBTITLE,
                )
            with self.assertRaisesRegex(TextWidthContractError, r"U\+0041.*absent"):
                _wrap_one_line(
                    b"A\x00",
                    metrics=en_no_a,
                    max_pixels=240,
                    source_name=f"en-wrap-missing-A-native={is_native}",
                    renderer=TextRenderer.TEXT,
                )
            # Intentional raw-control fallback (0x10 absent, '?' present) still succeeds when visible glyphs exist!
            self.assertEqual(
                validate_payload_width(
                    b"B\x10\x01\x01\x00",
                    metrics=en_no_a,
                    max_pixels=240,
                    source_name=f"en-ctrl-fallback-native={is_native}",
                    renderer=TextRenderer.TEXT,
                ),
                {"line_count": 1, "max_line_width": 12},
            )
            # Intentional spacing fallback (U+3000 in UTF-8, 0x81 0x40 in native English) still succeeds!
            spacing_payload = b"B\x81\x40\x00" if is_native else ("B\u3000".encode("utf-8") + b"\x00")
            sp_res = validate_payload_width(
                spacing_payload,
                metrics=en_no_a,
                max_pixels=240,
                source_name=f"en-spacing-fallback-native={is_native}",
                renderer=TextRenderer.TEXT,
            )
            self.assertEqual(sp_res["max_line_width"], 18 if is_native else 22)

            # (1b) Ordinary English TEXT routes through _validate_bytewise_ascii_bytes (including UTF-8 builds):
            #      38 'A's + 10 01 01 00 stops line 1 at the first raw 0x01 -> 234px <= 240px!
            full_6 = {c: 6 for c in range(0x20, 0x7F)}
            en_full = WidthMetrics(
                locale="en",
                style="system",
                ascii_widths=full_6,
                cjk_widths={},
                native_english=is_native,
            )
            self.assertEqual(
                validate_payload_width(
                    b"A" * 38 + b"\x10\x01\x01\x00",
                    metrics=en_full,
                    max_pixels=240,
                    source_name=f"en-text-raw-01-native={is_native}",
                    renderer=TextRenderer.TEXT,
                ),
                {"line_count": 1, "max_line_width": 234},
            )
            # Embedded 0x00 inside a control sequence terminates bytewise rendering cleanly (240px <= 240px)!
            self.assertEqual(
                validate_payload_width(
                    b"A" * 39 + b"\x10\x00\x02" + b"B" * 20 + b"\x00",
                    metrics=en_full,
                    max_pixels=240,
                    max_lines=1,
                    source_name=f"en-text-raw-00-native={is_native}",
                    renderer=TextRenderer.TEXT,
                ),
                {"line_count": 1, "max_line_width": 240},
            )

        compiler = shutil.which("arm-none-eabi-gcc")
        if compiler is None:
            self.skipTest("arm-none-eabi-gcc is required for compiled renderer observations")

        registry = load_width_registry(REGISTRY_PATH)
        scratch_parent = ROOT / "build/test-scratch"
        scratch_parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="pr531-r56-", dir=scratch_parent) as tmp:
            work = Path(tmp)
            src_a = work / "r56_a.c"
            src_b = work / "r56_b.c"
            u_a = _unit_dict(
                compiler,
                logical_source="src/r56_a.c",
                source_path=src_a,
                object_path=work / "r56_a.o",
                extra_flags=("-O0", "-g2"),
            )
            u_b = _unit_dict(
                compiler,
                logical_source="src/r56_b.c",
                source_path=src_b,
                object_path=work / "r56_b.o",
                extra_flags=("-O0", "-g2"),
            )
            ctx_1 = _write_context(work / "ctx_1.json", [u_a])
            ctx_2 = _write_context(work / "ctx_2.json", [u_a, u_b])

            def _apply_with_metrics(
                robs: dict,
                payloads: Sequence[bytes],
                *,
                fm: dict,
                locale: str = "en",
                native_english: bool = True,
            ) -> None:
                apply_width_contract(
                    repo_root=ROOT,
                    locale=locale,
                    target_payloads=payloads,
                    registry=registry,
                    fallback_payloads=tuple(b"\x00" for _ in payloads),
                    compiled_models={},
                    compiled_direct_system=robs["direct_system"],
                    compiled_direct_system_widths=robs["direct_system_widths"],
                    compiled_direct_system_strlen_ids=robs["direct_system_strlen_ids"],
                    compiled_direct_ascii_constraints=robs["direct_ascii_constraints"],
                    compiled_direct_text_constraints=robs["direct_text_constraints"],
                    compiled_direct_system_max_lines=robs["direct_system_max_lines"],
                    compiled_direct_single_line_system=robs["direct_single_line_system"],
                    compiled_direct_talk=robs["direct_talk"],
                    compiled_direct_talk_single_line=robs["direct_talk_single_line"],
                    compiled_direct_talk_single_line_widths=robs["direct_talk_single_line_widths"],
                    compiled_choice_pairs=robs["choice_entry_pairs"],
                    compiled_direct_box=robs["direct_box"],
                    compiled_direct_helpbox=robs["direct_helpbox"],
                    compiled_direct_cg=robs["direct_cg"],
                    compiled_direct_cg_widths=robs["direct_cg_widths"],
                    compiled_direct_cg_auto_size=robs["direct_cg_auto_size"],
                    compiled_direct_cg_heights=robs["direct_cg_heights"],
                    compiled_direct_subtitle=robs["direct_subtitle"],
                    compiled_ending_targets=robs["ending_targets"],
                    compiled_ending_title_targets=robs["ending_title_targets"],
                    compiled_ending_body_targets=robs["ending_body_targets"],
                    compiled_helpbox_max_lines=robs["helpbox_max_lines"],
                    fixed_label_ids=(),
                    description_target_ids=robs["description_targets"],
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=fm,
                    rewrite=False,
                    native_english=native_english,
                )

            # === 2. Finding 4938239555: Multiline Talk-font Text preserves static buffer width ===
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void DrawMultilineTalkStatic(u16 *tm) {\n"
                "    struct Text th;\n"
                "    char *s;\n"
                "    int i;\n"
                "    SetTextFontGlyphs(1);\n"
                "    InitText(&th, 2);\n"
                "    s = GetStringFromIndex(1);\n"
                "    for (i = 0; i < 2; i++) {\n"
                "        Text_InsertDrawString(&th, 0, 0, s);\n"
                "        PutDrawText(0, tm, 0, 0, 2, s);\n"
                "        s = GetStringLineEnd(s);\n"
                "        if (*s == 0) break;\n"
                "        s++;\n"
                "    }\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_ml = validate_compiled_references(
                ctx_1, target_count=4, return_renderer_observations=True
            )
            self.assertNotIn(1, robs_ml["direct_talk"])
            self.assertIn(1, robs_ml["direct_text_constraints"])
            ml_cs = robs_ml["direct_text_constraints"][1]
            self.assertEqual(len(ml_cs), 1)
            self.assertEqual(ml_cs[0].style, "talk")
            self.assertEqual(ml_cs[0].max_pixels, 16)
            self.assertIsNone(ml_cs[0].max_lines)
            fm_6 = _synthetic_font_metrics(
                ascii_system={c: 6 for c in range(0x20, 0x7F)},
                ascii_talk={c: 6 for c in range(0x20, 0x7F)},
            )
            # 18px line ("AAA") in 16px Talk multiline allocation MUST FAIL!
            with self.assertRaisesRegex(TextWidthContractError, r"18px, exceeding 16px"):
                _apply_with_metrics(robs_ml, (b"\x00", b"AAA\x00", b"\x00", b"\x00"), fm=fm_6)
            # 2 lines of 12px each ("AA\x01AA") PASSES (unrestricted row count max_lines=None)!
            _apply_with_metrics(robs_ml, (b"\x00", b"AA\x01AA\x00", b"\x00", b"\x00"), fm=fm_6)

            # === 3. Finding 4938239613: ItemData table ownership consumed by GetItemData ===
            # (3a) Auxiliary global ItemData table in a later TU MUST NOT overwrite gItemData[1] IA_WEAPON!
            src_a.write_text(
                '#include "global.h"\n#include "bmitem.h"\n#include "helpbox.h"\n'
                "struct ItemData gItemData[2] = {\n"
                "    { .number = 0, .nameTextId = 0, .descTextId = 0, .attributes = 0 },\n"
                "    { .number = 1, .nameTextId = 1, .descTextId = 2, .attributes = IA_WEAPON },\n"
                "};\n"
                "const struct ItemData *GetItemData(int itemIndex) {\n"
                "    return gItemData + itemIndex;\n"
                "}\n"
                "void ShowWeaponHelp(void) { StartHelpBoxTextInit(1, 3); }\n",
                encoding="ascii",
            )
            src_b.write_text(
                '#include "global.h"\n#include "bmitem.h"\n'
                "const struct ItemData gAuxItems[2] = {\n"
                "    { .number = 0, .nameTextId = 0, .descTextId = 0, .attributes = 0 },\n"
                "    { .number = 1, .nameTextId = 1, .descTextId = 4, .attributes = 0 },\n"
                "};\n",
                encoding="ascii",
            )
            _, _, robs_item = validate_compiled_references(
                ctx_2, target_count=6, return_renderer_observations=True
            )
            self.assertEqual(robs_item["helpbox_max_lines"].get(3), 1)
            # 2-row description on msg 3 MUST FAIL against the 1-row weapon help box!
            with self.assertRaisesRegex(TextWidthContractError, r"exceeding 1-row capacity"):
                _apply_with_metrics(
                    robs_item,
                    (b"\x00", b"Ok\x00", b"One\x00", b"Row1\x01Row2\x00", b"One\x00", b"\x00"),
                    fm=fm_6,
                )
            _apply_with_metrics(
                robs_item,
                (b"\x00", b"Ok\x00", b"One\x00", b"OneRow\x00", b"One\x00", b"\x00"),
                fm=fm_6,
            )

            # (3b) Custom GetItemData consuming a unit-local static ItemData table ignores same-named
            #      static table in another TU!
            src_a.write_text(
                '#include "global.h"\n#include "bmitem.h"\n#include "helpbox.h"\n'
                "static const struct ItemData sItems[2] = {\n"
                "    { .number = 0, .attributes = 0 },\n"
                "    { .number = 1, .descTextId = 2, .attributes = IA_WEAPON },\n"
                "};\n"
                "const struct ItemData *GetItemData(int itemIndex) {\n"
                "    return &sItems[itemIndex];\n"
                "}\n"
                "void ShowStaticWeaponHelp(void) { StartHelpBoxTextInit(1, 3); }\n",
                encoding="ascii",
            )
            src_b.write_text(
                '#include "global.h"\n#include "bmitem.h"\n'
                "static const struct ItemData sItems[2] = {\n"
                "    { .number = 0, .attributes = 0 },\n"
                "    { .number = 1, .descTextId = 4, .attributes = 0 },\n"
                "};\n"
                "u16 KeepStaticAux(void) { return sItems[1].descTextId; }\n",
                encoding="ascii",
            )
            _, _, robs_sitem = validate_compiled_references(
                ctx_2, target_count=6, return_renderer_observations=True
            )
            self.assertEqual(robs_sitem["helpbox_max_lines"].get(3), 1)

            # === 4. Findings 4938239761 & 4937538235: Root-only System seeding & Talk->System helpers ===
            # Talk glyphs = 4px, System glyphs = 8px, allocation = 16px (2 tiles):
            # 3 glyphs = 12px in Talk (FITS) vs 24px in System (EXCEEDS 16px)!
            fm_4_vs_8 = _synthetic_font_metrics(
                ascii_system={c: 8 for c in range(0x20, 0x7F)},
                ascii_talk={c: 4 for c in range(0x20, 0x7F)},
            )
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "static void RestoreSys(void) { SetTextFontGlyphs(0); }\n"
                "static void TalkInner(void) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 2);\n"
                "    Text_DrawString(&th, GetStringFromIndex(2));\n"
                "}\n"
                "static void TalkOnlyHelper(void) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 2);\n"
                "    Text_DrawString(&th, GetStringFromIndex(1));\n"
                "    TalkInner();\n"
                "}\n"
                "static void EscapingCallback(void) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 2);\n"
                "    Text_DrawString(&th, GetStringFromIndex(3));\n"
                "}\n"
                "const void * const gCbTable[1] = { (const void *)EscapingCallback };\n"
                "void EntryTalkFlow(void) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 2);\n"
                "    SetTextFontGlyphs(1);\n"
                "    TalkOnlyHelper();\n"
                "    EscapingCallback();\n"
                "    RestoreSys();\n"
                "    Text_DrawString(&th, GetStringFromIndex(4));\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_seed = validate_compiled_references(
                ctx_1, target_count=6, return_renderer_observations=True
            )
            # Non-escaping static helpers called ONLY after SetTextFontGlyphs(1): Talk-only (16px)!
            self.assertNotIn(1, robs_seed["direct_system"])
            self.assertNotIn(2, robs_seed["direct_system"])
            self.assertEqual(robs_seed["direct_talk_single_line_widths"].get(1), 16)
            self.assertEqual(robs_seed["direct_talk_single_line_widths"].get(2), 16)
            # Address-taken callback retains System AND Talk!
            self.assertEqual(robs_seed["direct_system_widths"].get(3), 16)
            self.assertEqual(robs_seed["direct_talk_single_line_widths"].get(3), 16)
            # Draw after RestoreSys() helper is restored to System!
            self.assertEqual(robs_seed["direct_system_widths"].get(4), 16)
            self.assertNotIn(4, robs_seed["direct_talk_single_line"])
            # 3 glyphs (12px Talk, 24px System) PASS on msg 1 & 2, FAIL on msg 3 & 4!
            _apply_with_metrics(
                robs_seed,
                (b"\x00", b"AAA\x00", b"AAAA\x00", b"AA\x00", b"AA\x00", b"\x00"),
                fm=fm_4_vs_8,
            )
            # 5 glyphs (20px Talk > 16px) on msg 1 MUST FAIL!
            with self.assertRaisesRegex(TextWidthContractError, r"20px, exceeding 16px"):
                _apply_with_metrics(
                    robs_seed,
                    (b"\x00", b"AAAAA\x00", b"AAA\x00", b"AA\x00", b"AA\x00", b"\x00"),
                    fm=fm_4_vs_8,
                )
            # 3 glyphs (24px System > 16px) on EscapingCallback msg 3 MUST FAIL!
            with self.assertRaisesRegex(TextWidthContractError, r"24px, exceeding 16px"):
                _apply_with_metrics(
                    robs_seed,
                    (b"\x00", b"AAA\x00", b"AAA\x00", b"AAA\x00", b"AA\x00", b"\x00"),
                    fm=fm_4_vs_8,
                )
            # 3 glyphs (24px System > 16px) after RestoreSys() on msg 4 MUST FAIL!
            with self.assertRaisesRegex(TextWidthContractError, r"24px, exceeding 16px"):
                _apply_with_metrics(
                    robs_seed,
                    (b"\x00", b"AAA\x00", b"AAA\x00", b"AA\x00", b"AAA\x00", b"\x00"),
                    fm=fm_4_vs_8,
                )

            # === 5. Finding 4937538344: ChoiceEntryInfo compound-literal, struct-copy, and multi-hop pointer pairs ===
            src_a.write_text(
                '#include "global.h"\n#include "scene.h"\n'
                "extern void StartTalkChoice(const struct ChoiceEntryInfo *, struct Text *, u16 *, int, int, ProcPtr);\n"
                "void CompoundAndCopyChoices(struct Text *th, u16 *tm) {\n"
                "    struct ChoiceEntryInfo c1[2];\n"
                "    struct ChoiceEntryInfo c2[2];\n"
                "    struct ChoiceEntryInfo c3[2] = { { 5, 0 }, { 0, 0 } };\n"
                "    struct ChoiceEntryInfo a = { 3, 0 };\n"
                "    struct ChoiceEntryInfo b = { 4, 0 };\n"
                "    struct ChoiceEntryInfo *p = c3;\n"
                "    struct ChoiceEntryInfo *q = p;\n"
                "    c1[0] = (struct ChoiceEntryInfo){ 1, 0 };\n"
                "    c1[1] = (struct ChoiceEntryInfo){ 2, 0 };\n"
                "    c2[0] = a;\n"
                "    c2[1] = b;\n"
                "    q[1].msgid = 6;\n"
                "    StartTalkChoice(c1, th, tm, 0, 0, 0);\n"
                "    StartTalkChoice(c2, th, tm, 0, 0, 0);\n"
                "    StartTalkChoice(c3, th, tm, 0, 0, 0);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_cc = validate_compiled_references(
                ctx_1, target_count=8, return_renderer_observations=True
            )
            self.assertIn((1, 2), robs_cc["choice_entry_pairs"])
            self.assertIn((3, 4), robs_cc["choice_entry_pairs"])
            self.assertIn((5, 6), robs_cc["choice_entry_pairs"])
            # Combined 140 + 8 + 140 = 288px > 240px on compound-literal pair (1, 2) MUST FAIL!
            fm_7 = _synthetic_font_metrics(
                ascii_system={c: 7 for c in range(0x20, 0x7F)},
                ascii_talk={c: 7 for c in range(0x20, 0x7F)},
            )
            with self.assertRaisesRegex(TextWidthContractError, r"combined Talk choice layout right edge"):
                _apply_with_metrics(
                    robs_cc,
                    (b"\x00", b"A" * 20 + b"\x00", b"A" * 20 + b"\x00", b"Ok\x00", b"Ok\x00", b"Ok\x00", b"Ok\x00", b"\x00"),
                    fm=fm_7,
                )

    def test_pr531_review_round58_qualified_font_object_identity_regressions(self) -> None:
        """PR #531 Review 6363679085 finding 4939788728: linkage/TU-qualified font-object identities."""
        from scripts.localization.game_catalog.compiled_inputs import (
            validate_compiled_references,
        )
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
        )

        compiler = shutil.which("arm-none-eabi-gcc")
        if compiler is None:
            self.skipTest("arm-none-eabi-gcc is required for compiled renderer observations")

        registry = load_width_registry(REGISTRY_PATH)
        scratch_parent = ROOT / "build/test-scratch"
        scratch_parent.mkdir(parents=True, exist_ok=True)
        # Asymmetric metrics: System = 8px/glyph, Talk = 4px/glyph, 2-tile (16px) allocation.
        # 3 glyphs = 24px in System (EXCEEDS 16px) vs 12px in Talk (FITS 16px).
        fm_sys8_talk4 = _synthetic_font_metrics(
            ascii_system={c: 8 for c in range(0x20, 0x7F)},
            ascii_talk={c: 4 for c in range(0x20, 0x7F)},
        )

        with tempfile.TemporaryDirectory(prefix="pr531-r58-", dir=scratch_parent) as tmp:
            work = Path(tmp)
            src_a = work / "r58_a.c"
            src_b = work / "r58_b.c"
            u_a = _unit_dict(
                compiler,
                logical_source="src/r58_a.c",
                source_path=src_a,
                object_path=work / "r58_a.o",
                extra_flags=("-O0", "-g2"),
            )
            u_b = _unit_dict(
                compiler,
                logical_source="src/r58_b.c",
                source_path=src_b,
                object_path=work / "r58_b.o",
                extra_flags=("-O0", "-g2"),
            )
            ctx_2 = _write_context(work / "ctx_2.json", [u_a, u_b])

            def _apply_r58(robs: dict, payloads: Sequence[bytes]) -> None:
                apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=payloads,
                    registry=registry,
                    fallback_payloads=tuple(b"\x00" for _ in payloads),
                    compiled_models={},
                    compiled_direct_system=robs["direct_system"],
                    compiled_direct_system_widths=robs["direct_system_widths"],
                    compiled_direct_system_strlen_ids=robs["direct_system_strlen_ids"],
                    compiled_direct_ascii_constraints=robs["direct_ascii_constraints"],
                    compiled_direct_text_constraints=robs["direct_text_constraints"],
                    compiled_direct_system_max_lines=robs["direct_system_max_lines"],
                    compiled_direct_single_line_system=robs["direct_single_line_system"],
                    compiled_direct_talk=robs["direct_talk"],
                    compiled_direct_talk_single_line=robs["direct_talk_single_line"],
                    compiled_direct_talk_single_line_widths=robs["direct_talk_single_line_widths"],
                    compiled_choice_pairs=robs["choice_entry_pairs"],
                    compiled_direct_box=robs["direct_box"],
                    compiled_direct_helpbox=robs["direct_helpbox"],
                    compiled_direct_cg=robs["direct_cg"],
                    compiled_direct_cg_widths=robs["direct_cg_widths"],
                    compiled_direct_cg_auto_size=robs["direct_cg_auto_size"],
                    compiled_direct_cg_heights=robs["direct_cg_heights"],
                    compiled_direct_subtitle=robs["direct_subtitle"],
                    compiled_ending_targets=robs["ending_targets"],
                    compiled_ending_title_targets=robs["ending_title_targets"],
                    compiled_ending_body_targets=robs["ending_body_targets"],
                    compiled_helpbox_max_lines=robs["helpbox_max_lines"],
                    fixed_label_ids=(),
                    description_target_ids=robs["description_targets"],
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=fm_sys8_talk4,
                    rewrite=False,
                    native_english=True,
                )

            # (1) Distinct `static struct Font sFont` in two separate C files MUST NOT collide
            #     during ProcCmd propagation (InitB=System -> InitA=Talk -> DrawB -> DrawA -> LaterTalkB).
            #     LaterTalkB also forces b.c's TU-wide fallback to "both", proving ProcCmd lookup
            #     actually resolves b.c's qualified key `static:src/r58_b.c:&sFont` to strict System!
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n#include "proc.h"\n'
                "static struct Font sFont;\n"
                "void InitA(ProcPtr proc) {\n"
                "    (void)proc;\n"
                "    InitTextFont(&sFont, (void *)0x06001000, 0x80, 0);\n"
                "    SetTextFontGlyphs(1);\n"
                "    SetTextFont(0);\n"
                "}\n"
                "void DrawA(ProcPtr proc) {\n"
                "    struct Text th;\n"
                "    (void)proc;\n"
                "    InitText(&th, 2);\n"
                "    SetTextFont(&sFont);\n"
                "    Text_DrawString(&th, GetStringFromIndex(2));\n"
                "    SetTextFont(0);\n"
                "}\n",
                encoding="ascii",
            )
            src_b.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n#include "proc.h"\n'
                "extern void InitA(ProcPtr proc);\n"
                "extern void DrawA(ProcPtr proc);\n"
                "static struct Font sFont;\n"
                "static void InitB(ProcPtr proc) {\n"
                "    (void)proc;\n"
                "    InitTextFont(&sFont, (void *)0x06001000, 0x80, 0);\n"
                "    SetTextFontGlyphs(0);\n"
                "    SetTextFont(0);\n"
                "}\n"
                "static void DrawB(ProcPtr proc) {\n"
                "    struct Text th;\n"
                "    (void)proc;\n"
                "    InitText(&th, 2);\n"
                "    SetTextFont(&sFont);\n"
                "    Text_DrawString(&th, GetStringFromIndex(1));\n"
                "    SetTextFont(0);\n"
                "}\n"
                "static void LaterTalkB(ProcPtr proc) {\n"
                "    (void)proc;\n"
                "    SetTextFont(&sFont);\n"
                "    SetTextFontGlyphs(1);\n"
                "    SetTextFont(0);\n"
                "}\n"
                "const struct ProcCmd gProcScr_R58Static[] = {\n"
                "    PROC_CALL(InitB),\n"
                "    PROC_CALL(InitA),\n"
                "    PROC_CALL(DrawB),\n"
                "    PROC_CALL(DrawA),\n"
                "    PROC_CALL(LaterTalkB),\n"
                "    PROC_END,\n"
                "};\n",
                encoding="ascii",
            )
            _, _, robs_static = validate_compiled_references(
                ctx_2, target_count=4, return_renderer_observations=True
            )
            # DrawB draws msg 1 strictly under System (16px), NOT Talk!
            self.assertEqual(robs_static["direct_system_widths"].get(1), 16)
            self.assertNotIn(1, robs_static["direct_talk_single_line"])
            # DrawA draws msg 2 strictly under Talk (16px), NOT System!
            self.assertEqual(robs_static["direct_talk_single_line_widths"].get(2), 16)
            self.assertNotIn(2, robs_static["direct_system"])
            # Verify runtime width enforcement: 2 glyphs System (16px) + 4 glyphs Talk (16px) PASS.
            _apply_r58(robs_static, (b"\x00", b"AA\x00", b"AAAA\x00", b"\x00"))
            # 3 glyphs on msg 1 = 24px System > 16px MUST FAIL (would wrongly pass if classified Talk=12px!).
            with self.assertRaisesRegex(TextWidthContractError, r"24px, exceeding 16px"):
                _apply_r58(robs_static, (b"\x00", b"AAA\x00", b"AAAA\x00", b"\x00"))
            # 5 glyphs on msg 2 = 20px Talk > 16px MUST FAIL.
            with self.assertRaisesRegex(TextWidthContractError, r"20px, exceeding 16px"):
                _apply_r58(robs_static, (b"\x00", b"AA\x00", b"AAAAA\x00", b"\x00"))

            # (2) External `struct Font sFont` in a.c MUST NOT collide with `static struct Font sFont` in b.c!
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n#include "proc.h"\n'
                "struct Font sFont;\n"
                "void InitA(ProcPtr proc) {\n"
                "    (void)proc;\n"
                "    InitTextFont(&sFont, (void *)0x06001000, 0x80, 0);\n"
                "    SetTextFontGlyphs(1);\n"
                "    SetTextFont(0);\n"
                "}\n"
                "void DrawA(ProcPtr proc) {\n"
                "    struct Text th;\n"
                "    (void)proc;\n"
                "    InitText(&th, 2);\n"
                "    SetTextFont(&sFont);\n"
                "    Text_DrawString(&th, GetStringFromIndex(2));\n"
                "    SetTextFont(0);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_mixed = validate_compiled_references(
                ctx_2, target_count=4, return_renderer_observations=True
            )
            self.assertEqual(robs_mixed["direct_system_widths"].get(1), 16)
            self.assertNotIn(1, robs_mixed["direct_talk_single_line"])
            self.assertEqual(robs_mixed["direct_talk_single_line_widths"].get(2), 16)
            self.assertNotIn(2, robs_mixed["direct_system"])
            with self.assertRaisesRegex(TextWidthContractError, r"24px, exceeding 16px"):
                _apply_r58(robs_mixed, (b"\x00", b"AAA\x00", b"AAAA\x00", b"\x00"))

            # (3) Genuine cross-TU `extern struct Font gSharedFont` (including prior extern decl +
            #     definition in the same TU, which produces a DWARF DW_AT_specification DIE!) DOES
            #     still propagate Talk from a.c -> b.c, while function-local `struct Font localFont`
            #     in separate functions stays isolated!
            src_a.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n#include "proc.h"\n'
                "extern struct Font gSharedFont;\n"
                "struct Font gSharedFont = { 0 };\n"
                "void InitSharedA(ProcPtr proc) {\n"
                "    (void)proc;\n"
                "    InitTextFont(&gSharedFont, (void *)0x06001000, 0x80, 0);\n"
                "    SetTextFontGlyphs(1);\n"
                "    SetTextFont(0);\n"
                "}\n"
                "void LocalTalkFontA(void) {\n"
                "    struct Font localFont;\n"
                "    InitTextFont(&localFont, (void *)0x06001000, 0x80, 0);\n"
                "    SetTextFontGlyphs(1);\n"
                "    SetTextFont(0);\n"
                "}\n",
                encoding="ascii",
            )
            src_b.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n#include "proc.h"\n'
                "extern struct Font gSharedFont;\n"
                "extern void InitSharedA(ProcPtr proc);\n"
                "static void InitSharedB(ProcPtr proc) {\n"
                "    (void)proc;\n"
                "    InitTextFont(&gSharedFont, (void *)0x06001000, 0x80, 0);\n"
                "    SetTextFontGlyphs(0);\n"
                "    SetTextFont(0);\n"
                "}\n"
                "static void DrawSharedB(ProcPtr proc) {\n"
                "    struct Text th;\n"
                "    (void)proc;\n"
                "    InitText(&th, 2);\n"
                "    SetTextFont(&gSharedFont);\n"
                "    Text_DrawString(&th, GetStringFromIndex(1));\n"
                "    SetTextFont(0);\n"
                "}\n"
                "void LocalSysFontB(void) {\n"
                "    struct Font localFont;\n"
                "    struct Text th;\n"
                "    InitText(&th, 2);\n"
                "    InitTextFont(&localFont, (void *)0x06001000, 0x80, 0);\n"
                "    SetTextFont(&localFont);\n"
                "    Text_DrawString(&th, GetStringFromIndex(2));\n"
                "    SetTextFont(0);\n"
                "}\n"
                "const struct ProcCmd gProcScr_R58Extern[] = {\n"
                "    PROC_CALL(InitSharedB),\n"
                "    PROC_CALL(InitSharedA),\n"
                "    PROC_CALL(DrawSharedB),\n"
                "    PROC_END,\n"
                "};\n",
                encoding="ascii",
            )
            _, _, robs_ext = validate_compiled_references(
                ctx_2, target_count=4, return_renderer_observations=True
            )
            # Shared extern font propagated Talk from InitSharedA -> DrawSharedB!
            self.assertEqual(robs_ext["direct_talk_single_line_widths"].get(1), 16)
            self.assertNotIn(1, robs_ext["direct_system"])
            # Local `localFont` in LocalSysFontB was NOT polluted by LocalTalkFontA's `localFont`!
            self.assertEqual(robs_ext["direct_system_widths"].get(2), 16)
            self.assertNotIn(2, robs_ext["direct_talk_single_line"])
            # 4 glyphs Talk (16px) on msg 1 + 2 glyphs System (16px) on msg 2 PASS!
            _apply_r58(robs_ext, (b"\x00", b"AAAA\x00", b"AA\x00", b"\x00"))
            # 3 glyphs System (24px > 16px) on msg 2 MUST FAIL!
            with self.assertRaisesRegex(TextWidthContractError, r"24px, exceeding 16px"):
                _apply_r58(robs_ext, (b"\x00", b"AAAA\x00", b"AAA\x00", b"\x00"))

    def test_pr531_review_6366729561_init_sprite_text_font_glyph_preservation(self) -> None:
        """PR #531 Review 6366729561 finding 4942330205: InitSpriteTextFont preserves font->glyphs in native-English/en+qps and resets to System under FE8_LOCALIZED_FONT_ENABLED."""
        from scripts.localization.game_catalog.compiled_inputs import (
            validate_compiled_references,
        )
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
        )

        compiler = shutil.which("arm-none-eabi-gcc")
        if compiler is None:
            self.skipTest("arm-none-eabi-gcc is required for compiled renderer observations")

        registry = load_width_registry(REGISTRY_PATH)
        scratch_parent = ROOT / "build/test-scratch"
        scratch_parent.mkdir(parents=True, exist_ok=True)
        # Asymmetric metrics where Talk is WIDER than System (System=4px, Talk=8px) AND
        # glyph 'Z' exists ONLY in System (missing in Talk). Under a 2-tile (16px) Text:
        # - "AAA" = 12px System (FITS) vs 24px Talk (OVERFLOWS 16px!)
        # - "Z"   = 4px System (VALID) vs missing glyph in Talk (REJECTED!)
        sys_widths = {c: 4 for c in range(0x20, 0x7F)}
        talk_widths = {c: 8 for c in range(0x20, 0x7F)}
        fm_sys4_talk8 = _synthetic_font_metrics(
            ascii_system=sys_widths,
            ascii_talk=talk_widths,
        )
        del fm_sys4_talk8["ascii"]["talk"][ord("Z")]

        with tempfile.TemporaryDirectory(prefix="pr531-r6366729561-f2-", dir=scratch_parent) as tmp:
            work = Path(tmp)
            # Mirrors src/fontgrp.c:363-375 and 1279-1291 using the real include/fontgrp.h ->
            # include/localized_font.h FE8_LOCALIZED_FONT_ENABLED profile condition.
            fontgrp_src = work / "fontgrp_lane.c"
            fontgrp_src.write_text(
                '#include "global.h"\n'
                '#include "fontgrp.h"\n'
                "void InitTextFont(struct Font *font, void *vramDest, int chr, int palid) {\n"
                "    (void)vramDest; (void)chr; (void)palid;\n"
                "    SetTextFont(font);\n"
                "    InitSystemTextFont();\n"
                "}\n"
                "void InitSpriteTextFont(struct Font *font, void *vramDest, int c) {\n"
                "    font->vramDest = vramDest;\n"
                "    font->palid = (c & 0xF) + 16;\n"
                "    font->chr_counter = 0;\n"
                "    font->lang = GetLang();\n"
                "    SetTextFont(font);\n"
                "#ifdef FE8_LOCALIZED_FONT_ENABLED\n"
                "    SetTextFontGlyphs(TEXT_GLYPHS_SYSTEM);\n"
                "#endif\n"
                "}\n",
                encoding="ascii",
            )
            caller_src = work / "sprite_caller.c"
            caller_src.write_text(
                '#include "global.h"\n'
                '#include "fontgrp.h"\n'
                '#include "proc.h"\n'
                "static struct Font sSpriteFont;\n"
                "static struct Font sProcSpriteFont;\n"
                "void UnrelatedSysWriter(void) {\n"
                "    InitTextFont(&sSpriteFont, (void *)0x06001000, 0x80, 0);\n"
                "    SetTextFont(0);\n"
                "}\n"
                "void SameFnTalkThenSpriteReinit(void) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 2);\n"
                "    SetTextFont(&sSpriteFont);\n"
                "    SetTextFontGlyphs(1);\n"
                "    InitSpriteTextFont(&sSpriteFont, (void *)0x06010000, 0);\n"
                "    Text_DrawString(&th, GetStringFromIndex(1));\n"
                "    SetTextFont(0);\n"
                "}\n"
                "static void ProcSetupTalk(ProcPtr proc) {\n"
                "    (void)proc;\n"
                "    InitSpriteTextFont(&sProcSpriteFont, (void *)0x06010000, 0);\n"
                "    SetTextFontGlyphs(1);\n"
                "    SetTextFont(0);\n"
                "}\n"
                "static void ProcSpriteReinitAndDraw(ProcPtr proc) {\n"
                "    struct Text th;\n"
                "    (void)proc;\n"
                "    InitText(&th, 2);\n"
                "    InitSpriteTextFont(&sProcSpriteFont, (void *)0x06010000, 0);\n"
                "    Text_DrawString(&th, GetStringFromIndex(2));\n"
                "    SetTextFont(0);\n"
                "}\n"
                "void SiblingInitTextFontResetsToSystem(void) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 2);\n"
                "    SetTextFont(&sSpriteFont);\n"
                "    SetTextFontGlyphs(1);\n"
                "    InitTextFont(&sSpriteFont, (void *)0x06001000, 0x80, 0);\n"
                "    Text_DrawString(&th, GetStringFromIndex(3));\n"
                "    SetTextFont(0);\n"
                "}\n"
                "const struct ProcCmd gProcScr_SpriteReinit[] = {\n"
                "    PROC_CALL(ProcSetupTalk),\n"
                "    PROC_CALL(ProcSpriteReinitAndDraw),\n"
                "    PROC_END,\n"
                "};\n",
                encoding="ascii",
            )

            def _apply_f2(robs: dict, payloads: Sequence[bytes]) -> None:
                apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=payloads,
                    registry=registry,
                    fallback_payloads=tuple(b"\x00" for _ in payloads),
                    compiled_models={},
                    compiled_direct_system=robs["direct_system"],
                    compiled_direct_system_widths=robs["direct_system_widths"],
                    compiled_direct_system_strlen_ids=robs["direct_system_strlen_ids"],
                    compiled_direct_ascii_constraints=robs["direct_ascii_constraints"],
                    compiled_direct_text_constraints=robs["direct_text_constraints"],
                    compiled_direct_system_max_lines=robs["direct_system_max_lines"],
                    compiled_direct_single_line_system=robs["direct_single_line_system"],
                    compiled_direct_talk=robs["direct_talk"],
                    compiled_direct_talk_single_line=robs["direct_talk_single_line"],
                    compiled_direct_talk_single_line_widths=robs["direct_talk_single_line_widths"],
                    compiled_choice_pairs=robs["choice_entry_pairs"],
                    compiled_direct_box=robs["direct_box"],
                    compiled_direct_helpbox=robs["direct_helpbox"],
                    compiled_direct_cg=robs["direct_cg"],
                    compiled_direct_cg_widths=robs["direct_cg_widths"],
                    compiled_direct_cg_auto_size=robs["direct_cg_auto_size"],
                    compiled_direct_cg_heights=robs["direct_cg_heights"],
                    compiled_direct_subtitle=robs["direct_subtitle"],
                    compiled_ending_targets=robs["ending_targets"],
                    compiled_ending_title_targets=robs["ending_title_targets"],
                    compiled_ending_body_targets=robs["ending_body_targets"],
                    compiled_helpbox_max_lines=robs["helpbox_max_lines"],
                    fixed_label_ids=(),
                    description_target_ids=robs["description_targets"],
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=fm_sys4_talk8,
                    rewrite=False,
                    native_english=True,
                )

            # (1) Native-English + en+qps lane (FE8_EXPANSION_ENABLED_LOCALE_MASK=0x81u ->
            #     FE8_LOCALIZED_FONT_ENABLED is OFF): InitSpriteTextFont preserves Talk on msg 1
            #     and msg 2, while sibling InitTextFont still resets msg 3 to System!
            en_flags = ("-O0", "-g2", "-DFE8_EXPANSION_ENABLED_LOCALE_MASK=0x81u")
            ctx_en = _write_context(
                work / "ctx_en.json",
                [
                    _unit_dict(
                        compiler,
                        logical_source="src/fontgrp.c",
                        source_path=fontgrp_src,
                        object_path=work / "fontgrp_en.o",
                        extra_flags=en_flags,
                    ),
                    _unit_dict(
                        compiler,
                        logical_source="src/sprite_caller.c",
                        source_path=caller_src,
                        object_path=work / "caller_en.o",
                        extra_flags=en_flags,
                    ),
                ],
            )
            _, _, robs_en = validate_compiled_references(
                ctx_en, target_count=4, return_renderer_observations=True
            )
            # msg 1 (same-fn) and msg 2 (ProcCmd) MUST stay Talk (16px) and NOT reset to System!
            self.assertEqual(robs_en["direct_talk_single_line_widths"].get(1), 16)
            self.assertNotIn(1, robs_en["direct_system"])
            self.assertEqual(robs_en["direct_talk_single_line_widths"].get(2), 16)
            self.assertNotIn(2, robs_en["direct_system"])
            # msg 3 (sibling InitTextFont) MUST still reset to System (16px)!
            self.assertEqual(robs_en["direct_system_widths"].get(3), 16)
            self.assertNotIn(3, robs_en["direct_talk_single_line"])
            # 2 Talk glyphs (16px) on msg 1 & 2 + 4 System glyphs / 'Z' (16px) on msg 3 PASS!
            _apply_f2(robs_en, (b"\x00", b"AA\x00", b"AA\x00", b"AAAZ\x00"))
            # 3 glyphs on msg 1 = 24px Talk > 16px MUST FAIL (12px System would have wrongly passed!).
            with self.assertRaisesRegex(TextWidthContractError, r"24px, exceeding 16px"):
                _apply_f2(robs_en, (b"\x00", b"AAA\x00", b"AA\x00", b"AAAZ\x00"))
            # 3 glyphs on msg 2 (ProcCmd) = 24px Talk > 16px MUST FAIL!
            with self.assertRaisesRegex(TextWidthContractError, r"24px, exceeding 16px"):
                _apply_f2(robs_en, (b"\x00", b"AA\x00", b"AAA\x00", b"AAAZ\x00"))
            # Missing Talk glyph 'Z' (U+005A) on msg 1 MUST FAIL!
            with self.assertRaisesRegex(TextWidthContractError, r"U\+005A.*absent"):
                _apply_f2(robs_en, (b"\x00", b"Z\x00", b"AA\x00", b"AAAZ\x00"))

            # (2) Localized lane (FE8_EXPANSION_ENABLED_LOCALE_MASK=0x02u ->
            #     FE8_LOCALIZED_FONT_ENABLED=1): compiled InitSpriteTextFont calls
            #     SetTextFontGlyphs(TEXT_GLYPHS_SYSTEM) and resets msg 1 & msg 2 to System!
            loc_flags = ("-O0", "-g2", "-DFE8_EXPANSION_ENABLED_LOCALE_MASK=0x02u")
            ctx_loc = _write_context(
                work / "ctx_loc.json",
                [
                    _unit_dict(
                        compiler,
                        logical_source="src/fontgrp.c",
                        source_path=fontgrp_src,
                        object_path=work / "fontgrp_loc.o",
                        extra_flags=loc_flags,
                    ),
                    _unit_dict(
                        compiler,
                        logical_source="src/sprite_caller.c",
                        source_path=caller_src,
                        object_path=work / "caller_loc.o",
                        extra_flags=loc_flags,
                    ),
                ],
            )
            _, _, robs_loc = validate_compiled_references(
                ctx_loc, target_count=4, return_renderer_observations=True
            )
            for mid in (1, 2, 3):
                self.assertEqual(robs_loc["direct_system_widths"].get(mid), 16)
                self.assertNotIn(mid, robs_loc["direct_talk_single_line"])
            # Under localized System reset, "AAAZ" (16px System, 'Z' present in System) PASSES on all 3!
            _apply_f2(robs_loc, (b"\x00", b"AAAZ\x00", b"AAAZ\x00", b"AAAZ\x00"))
            # 5 System glyphs = 20px > 16px STILL FAILS!
            with self.assertRaisesRegex(TextWidthContractError, r"20px, exceeding 16px"):
                _apply_f2(robs_loc, (b"\x00", b"AAAAA\x00", b"AAAZ\x00", b"AAAZ\x00"))

            # (3) Single-file fallback (no src/fontgrp.c in context): respects compile profile flags!
            ctx_single_en = _write_context(
                work / "ctx_single_en.json",
                [
                    _unit_dict(
                        compiler,
                        logical_source="src/sprite_caller.c",
                        source_path=caller_src,
                        object_path=work / "caller_single_en.o",
                        extra_flags=("-O0", "-g2"),
                    ),
                ],
            )
            _, _, robs_single_en = validate_compiled_references(
                ctx_single_en, target_count=4, return_renderer_observations=True
            )
            self.assertEqual(robs_single_en["direct_talk_single_line_widths"].get(1), 16)
            self.assertNotIn(1, robs_single_en["direct_system"])
            self.assertEqual(robs_single_en["direct_system_widths"].get(3), 16)

            ctx_single_loc = _write_context(
                work / "ctx_single_loc.json",
                [
                    _unit_dict(
                        compiler,
                        logical_source="src/sprite_caller.c",
                        source_path=caller_src,
                        object_path=work / "caller_single_loc.o",
                        extra_flags=("-O0", "-g2", "-DFE8_LOCALIZED_FONT_ENABLED=1"),
                    ),
                ],
            )
            _, _, robs_single_loc = validate_compiled_references(
                ctx_single_loc, target_count=4, return_renderer_observations=True
            )
            self.assertEqual(robs_single_loc["direct_system_widths"].get(1), 16)
            self.assertNotIn(1, robs_single_loc["direct_talk_single_line"])

    def test_review_6367741677_compiled_box_config_row_capacity(self):
        """PR #531 Review 6367741677 finding 4943151112: compiled BoxDialogue consumers carry
        selected initialized-row capacities from StartBoxDialogue/SetDialogueBoxConfig/
        EventText_StartBoxDialogueMsg and fail closed on invalid/unresolved configs.
        """
        compiler = shutil.which("arm-none-eabi-gcc")
        if compiler is None:
            self.skipTest("arm-none-eabi-gcc is required for compiled BoxDialogue observation")

        from scripts.localization.game_catalog.compiled_inputs import (
            CompiledInputError,
            validate_compiled_references,
        )
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
        )
        from scripts.localization.game_locales.width_contract import (
            TextWidthContractError,
            apply_width_contract,
            load_width_registry,
        )

        ascii_w = {code: 8 for code in range(0x20, 0x7F)}
        synth_fonts = {
            "ascii": {"system": ascii_w, "talk": ascii_w},
            "localized": {"ja": {"system": {ord("あ"): 12}, "talk": {ord("あ"): 12}}},
        }
        registry = load_width_registry()

        with tempfile.TemporaryDirectory(dir=ROOT / "build") as tmp:
            work = Path(tmp)
            src = work / "box_cfg.c"
            src.write_text(
                '#include "global.h"\n#include "helpbox.h"\n'
                "extern void EventText_StartBoxDialogueMsg(void *proc, u16 stringIndex, u32 flags);\n"
                "extern void StartBoxDialogueExt(int x, int y, int msgId, u16 *vram, int pal, ProcPtr p);\n"
                "void Box3Rows(void) {\n"
                "    StartBoxDialogue(0, 0, 1, 0);\n"
                "}\n"
                "void Box5Rows(void) {\n"
                "    StartBoxDialogue(0, 0, 2, 0);\n"
                "    SetDialogueBoxConfig(0x0010);\n"
                "}\n"
                "void Box2Rows(void) {\n"
                "    StartBoxDialogueExt(0, 0, 3, 0, 0, 0);\n"
                "    SetDialogueBoxConfig(0x0201);\n"
                "}\n"
                "void BoxEv5Rows(void *p) {\n"
                "    EventText_StartBoxDialogueMsg(p, 4, 0x0010);\n"
                "}\n"
                "void BoxEv3Rows(void *p) {\n"
                "    EventText_StartBoxDialogueMsg(p, 5, 0x0030);\n"
                "}\n",
                encoding="ascii",
            )
            ctx = _write_context(
                work / "ctx.json",
                [
                    _unit_dict(
                        compiler,
                        logical_source="src/box_cfg.c",
                        source_path=src,
                        object_path=work / "box_cfg.o",
                        extra_flags=("-O0", "-g2"),
                    )
                ],
            )
            _, _, robs = validate_compiled_references(
                ctx, target_count=6, return_renderer_observations=True
            )
            self.assertEqual(
                robs["direct_box_max_rows"],
                {1: 3, 2: 5, 3: 2, 4: 5, 5: 3},
            )

            def _apply_boxes(payloads, *, locale="en", rewrite=False):
                return apply_width_contract(
                    repo_root=ROOT,
                    locale=locale,
                    target_payloads=payloads,
                    fallback_payloads=(b"\x00",) * 6,
                    registry=registry,
                    compiled_models={},
                    compiled_direct_system={},
                    compiled_direct_talk={},
                    compiled_direct_box=robs["direct_box"],
                    compiled_direct_box_max_rows=robs["direct_box_max_rows"],
                    compiled_direct_helpbox={},
                    compiled_direct_cg={},
                    compiled_direct_subtitle={},
                    compiled_ending_targets=(),
                    compiled_ending_title_targets=(),
                    compiled_ending_body_targets=(),
                    compiled_helpbox_max_lines={},
                    fixed_label_ids=(),
                    description_target_ids=(),
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=synth_fonts,
                    rewrite=rewrite,
                    native_english=(locale == "en"),
                )

            ok_payloads = (
                b"\x00",
                b"A\x01B\x01C\x00",           # msg 1: 3 rows <= 3
                b"A\x01B\x01C\x01D\x01E\x00",  # msg 2: 5 rows <= 5
                b"A\x01B\x00",                 # msg 3: 2 rows <= 2
                b"A\x01B\x01C\x01D\x00",       # msg 4: 4 rows <= 5
                b"A\x01B\x01C\x00",           # msg 5: 3 rows <= 3
            )
            _apply_boxes(ok_payloads)

            # msg 1 (ordinary StartBoxDialogue, 3 rows) rejects 4-row payload.
            bad_1 = list(ok_payloads)
            bad_1[1] = b"A\x01A\x01A\x01A\x00"
            with self.assertRaisesRegex(TextWidthContractError, r"0x0001.*exceeding 3-row initialized capacity"):
                _apply_boxes(tuple(bad_1))

            # msg 3 (SetDialogueBoxConfig(0x0201), 2 rows) rejects 3-row payload.
            bad_3 = list(ok_payloads)
            bad_3[3] = b"A\x01B\x01C\x00"
            with self.assertRaisesRegex(TextWidthContractError, r"0x0003.*exceeding 2-row initialized capacity"):
                _apply_boxes(tuple(bad_3))

            # msg 5 (EventText_StartBoxDialogueMsg(..., 0x30), 3 rows) rejects 4-row payload.
            bad_5 = list(ok_payloads)
            bad_5[5] = b"A\x01B\x01C\x01D\x00"
            with self.assertRaisesRegex(TextWidthContractError, r"0x0005.*exceeding 3-row initialized capacity"):
                _apply_boxes(tuple(bad_5))

            # Negative controls: >5 rows (0x0601) and dynamic config fail closed!
            for bad_name, bad_c in (
                (
                    "oob6",
                    "void Bad6(void) { StartBoxDialogue(0, 0, 1, 0); SetDialogueBoxConfig(0x0601); }\n",
                ),
                (
                    "dyn",
                    "void BadDyn(u16 c) { StartBoxDialogue(0, 0, 1, 0); SetDialogueBoxConfig(c); }\n",
                ),
            ):
                with self.subTest(bad_config=bad_name):
                    bsrc = work / f"bad_{bad_name}.c"
                    bsrc.write_text(
                        '#include "global.h"\n#include "helpbox.h"\n' + bad_c,
                        encoding="ascii",
                    )
                    bctx = _write_context(
                        work / f"bad_{bad_name}.json",
                        [
                            _unit_dict(
                                compiler,
                                logical_source=f"src/bad_{bad_name}.c",
                                source_path=bsrc,
                                object_path=work / f"bad_{bad_name}.o",
                                extra_flags=("-O0", "-g2"),
                            )
                        ],
                    )
                    with self.assertRaisesRegex(
                        CompiledInputError, r"unresolved or invalid BoxDialogue config"
                    ):
                        validate_compiled_references(
                            bctx, target_count=3, return_renderer_observations=True
                        )

    def test_review_6369111236_nested_box_setter_and_conditional_return(self):
        """PR #531 Review 6369111236 (4944211088 & 4944211166): suffix-aware nested setters
        and conditional early exits preserve the minimum reachable BoxDialogue row capacity."""
        from scripts.localization.game_catalog.compiled_inputs import (
            validate_compiled_references,
        )
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
        )

        compiler = shutil.which("arm-none-eabi-gcc")
        if not compiler:
            self.skipTest("arm-none-eabi-gcc not available")

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            src = work / "box_cfg_flow.c"
            src.write_text(
                '#include "global.h"\n'
                '#include "helpbox.h"\n'
                "void NestedTwoRow(int flag) {\n"
                "    StartBoxDialogue(0, 0, 1, 0);\n"
                "    if (flag) {\n"
                "        SetDialogueBoxConfig(0x0201);\n"
                "    }\n"
                "}\n"
                "void CondReturnBraced(int stop) {\n"
                "    StartBoxDialogue(0, 0, 2, 0);\n"
                "    if (stop) {\n"
                "        return;\n"
                "    }\n"
                "    SetDialogueBoxConfig(0x0010);\n"
                "}\n"
                "void CondReturnUnbraced(int stop) {\n"
                "    StartBoxDialogue(0, 0, 3, 0);\n"
                "    if (stop) return;\n"
                "    SetDialogueBoxConfig(0x0010);\n"
                "}\n"
                "void CondReturnThenNarrow(int stop) {\n"
                "    StartBoxDialogue(0, 0, 4, 0);\n"
                "    if (stop) {\n"
                "        return;\n"
                "    }\n"
                "    SetDialogueBoxConfig(0x0201);\n"
                "}\n"
                "void CondGotoSkip(int skip) {\n"
                "    StartBoxDialogue(0, 0, 5, 0);\n"
                "    if (skip) goto done;\n"
                "    SetDialogueBoxConfig(0x0010);\n"
                "done:\n"
                "    return;\n"
                "}\n"
                "void DrawTextPriorNested(int flag) {\n"
                "    if (flag) {\n"
                "        SetDialogueBoxConfig(0x0201);\n"
                "    }\n"
                "    StartBoxDialogueDrawText(6, 0, 0);\n"
                "}\n"
                "void UncondFiveRow(void) {\n"
                "    StartBoxDialogue(0, 0, 7, 0);\n"
                "    SetDialogueBoxConfig(0x0010);\n"
                "}\n",
                encoding="ascii",
            )
            ctx = _write_context(
                work / "ctx.json",
                [
                    _unit_dict(
                        compiler,
                        logical_source="src/box_cfg_flow.c",
                        source_path=src,
                        object_path=work / "box_cfg_flow.o",
                        extra_flags=("-O0", "-g2"),
                    )
                ],
            )
            _, _, robs = validate_compiled_references(
                ctx, target_count=8, return_renderer_observations=True
            )
            rows = robs["direct_box_max_rows"]
            self.assertEqual(rows[1], 2)  # nested if { SetDialogueBoxConfig(0x0201) } -> min(3, 2)
            self.assertEqual(rows[2], 3)  # braced if (stop) { return; } before 0x10 -> min(3, 5)
            self.assertEqual(rows[3], 3)  # unbraced if (stop) return; before 0x10 -> min(3, 5)
            self.assertEqual(rows[4], 2)  # conditional return before narrower 0x0201 -> min(3, 2)
            self.assertEqual(rows[5], 3)  # conditional goto skipping 0x10 -> min(3, 5)
            self.assertEqual(rows[6], 2)  # nested prior setter before DrawText -> min(3, 2)
            self.assertEqual(rows[7], 5)  # unconditional 0x10 -> 5 rows

    def test_review_6369484572_interprocedural_box_config_helper_effects(self):
        """PR #531 Review 6369484572 finding 4944497368: propagate same-TU, cross-TU,
        transitive, static-scoped, recursive, direct-field, and caller-continuation
        BoxDialogue config effects before choosing row capacity, and fail closed on
        unresolved/invalid helper effects."""
        from scripts.localization.game_catalog.compiled_inputs import (
            CompiledInputError,
            validate_compiled_references,
        )
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
        )
        from scripts.localization.game_locales.width_contract import (
            TextWidthContractError,
            apply_width_contract,
            load_width_registry,
        )

        compiler = shutil.which("arm-none-eabi-gcc")
        if not compiler:
            self.skipTest("arm-none-eabi-gcc not available")

        ascii_w = {code: 8 for code in range(0x20, 0x7F)}
        synth_fonts = {
            "ascii": {"system": ascii_w, "talk": ascii_w},
            "localized": {},
        }
        registry = load_width_registry()

        with tempfile.TemporaryDirectory(dir=ROOT / "build") as tmp:
            work = Path(tmp)
            tu_b = work / "box_helpers_b.c"
            tu_b.write_text(
                '#include "global.h"\n'
                '#include "helpbox.h"\n'
                "static void InnerTwo(void) { SetDialogueBoxConfig(0x0201); }\n"
                "void OuterTwo(void) { InnerTwo(); }\n"
                "static void SameNameHelper(void) { SetDialogueBoxConfig(0x0201); }\n"
                "void BoxStaticB(void) {\n"
                "    StartBoxDialogue(0, 0, 4, 0);\n"
                "    SameNameHelper();\n"
                "}\n"
                "void MaybeFiveHelper(int flag) {\n"
                "    if (flag) { SetDialogueBoxConfig(0x0010); }\n"
                "}\n"
                "void AlwaysFiveHelper(void) {\n"
                "    SetDialogueBoxConfig(0x0010);\n"
                "}\n"
                "void RecTwoHelper(int n) {\n"
                "    if (n <= 0) return;\n"
                "    SetDialogueBoxConfig(0x0201);\n"
                "    RecTwoHelper(n - 1);\n"
                "}\n"
                "void DirectFieldTwoHelper(void) {\n"
                "    gBoxDialogueConf.unk_42 = 0x0201;\n"
                "}\n"
                "void NoopBoxHelper(void) {\n"
                "    volatile int x = 1;\n"
                "    (void)x;\n"
                "}\n",
                encoding="ascii",
            )
            tu_a = work / "box_helpers_a.c"
            tu_a.write_text(
                '#include "global.h"\n'
                '#include "helpbox.h"\n'
                "extern void OuterTwo(void);\n"
                "extern void MaybeFiveHelper(int flag);\n"
                "extern void AlwaysFiveHelper(void);\n"
                "extern void RecTwoHelper(int n);\n"
                "extern void DirectFieldTwoHelper(void);\n"
                "extern void NoopBoxHelper(void);\n"
                "static void LocalTwo(void) { SetDialogueBoxConfig(0x0201); }\n"
                "static void SameNameHelper(void) { SetDialogueBoxConfig(0x0010); }\n"
                "void BoxSameTuTwo(void) {\n"
                "    StartBoxDialogue(0, 0, 1, 0);\n"
                "    LocalTwo();\n"
                "}\n"
                "void BoxCrossTuTwo(void) {\n"
                "    StartBoxDialogue(0, 0, 2, 0);\n"
                "    OuterTwo();\n"
                "}\n"
                "void BoxStaticA(void) {\n"
                "    StartBoxDialogue(0, 0, 3, 0);\n"
                "    SameNameHelper();\n"
                "}\n"
                "void BoxCondFive(int f) {\n"
                "    StartBoxDialogue(0, 0, 5, 0);\n"
                "    MaybeFiveHelper(f);\n"
                "}\n"
                "void BoxUncondFive(void) {\n"
                "    StartBoxDialogue(0, 0, 6, 0);\n"
                "    AlwaysFiveHelper();\n"
                "}\n"
                "void BoxRecTwo(int n) {\n"
                "    StartBoxDialogue(0, 0, 7, 0);\n"
                "    RecTwoHelper(n);\n"
                "}\n"
                "void BoxDirectFieldTwo(void) {\n"
                "    StartBoxDialogue(0, 0, 8, 0);\n"
                "    DirectFieldTwoHelper();\n"
                "}\n"
                "static void WrappedStartBox(void) {\n"
                "    StartBoxDialogue(0, 0, 9, 0);\n"
                "}\n"
                "void BoxCallerPostConfig(void) {\n"
                "    WrappedStartBox();\n"
                "    OuterTwo();\n"
                "}\n"
                "void BoxDrawTextHelperBefore(void) {\n"
                "    OuterTwo();\n"
                "    StartBoxDialogueDrawText(10, 0, 0);\n"
                "}\n"
                "void BoxHarmlessHelper(void) {\n"
                "    StartBoxDialogue(0, 0, 11, 0);\n"
                "    NoopBoxHelper();\n"
                "}\n"
                "void BoxSwitchBreakIsolation(int k) {\n"
                "    switch (k) {\n"
                "    case 0:\n"
                "        StartBoxDialogue(0, 0, 12, 0);\n"
                "        break;\n"
                "    case 1:\n"
                "        SetDialogueBoxConfig(0x0201);\n"
                "        break;\n"
                "    }\n"
                "}\n"
                "void BoxCondGotoTargetBeforeSkip(int flag) {\n"
                "    StartBoxDialogue(0, 0, 13, 0);\n"
                "    if (flag) {\n"
                "        goto narrow;\n"
                "    }\n"
                "    goto done;\n"
                "narrow:\n"
                "    SetDialogueBoxConfig(0x0201);\n"
                "done:\n"
                "    return;\n"
                "}\n",
                encoding="ascii",
            )
            ctx = _write_context(
                work / "ctx.json",
                [
                    _unit_dict(
                        compiler,
                        logical_source="src/box_helpers_a.c",
                        source_path=tu_a,
                        object_path=work / "box_helpers_a.o",
                        extra_flags=("-O0", "-g2"),
                    ),
                    _unit_dict(
                        compiler,
                        logical_source="src/box_helpers_b.c",
                        source_path=tu_b,
                        object_path=work / "box_helpers_b.o",
                        extra_flags=("-O0", "-g2"),
                    ),
                ],
            )
            _, _, robs = validate_compiled_references(
                ctx, target_count=14, return_renderer_observations=True
            )
            self.assertEqual(
                robs["direct_box_max_rows"],
                {
                    1: 2,   # same-TU helper -> 2 rows
                    2: 2,   # cross-TU transitive helper -> 2 rows
                    3: 5,   # TU-A static SameNameHelper -> 5 rows
                    4: 2,   # TU-B static SameNameHelper -> 2 rows
                    5: 3,   # conditional 5-row helper -> min(3, 5) = 3 rows
                    6: 5,   # unconditional 5-row helper -> 5 rows
                    7: 2,   # recursive 2-row helper -> 2 rows
                    8: 2,   # direct gBoxDialogueConf.unk_42 = 0x0201 -> 2 rows
                    9: 2,   # caller continuation after wrapper -> 2 rows
                    10: 2,  # prior helper before StartBoxDialogueDrawText -> 2 rows
                    11: 3,  # harmless helper -> 3 rows
                    12: 3,  # switch case break isolates sibling case setter -> 3 rows
                    13: 2,  # conditional goto reaches intervening narrow label -> 2 rows
                },
            )

            # End-to-end width contract: 3-row payload rejected for both same-TU (msg 1)
            # and cross-TU (msg 2) 2-row helpers, while 2-row payload passes.
            base_payloads = [b"\x00"] + [b"A\x01B\x00"] * 13

            def _run_contract(payloads):
                return apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=tuple(payloads),
                    fallback_payloads=(b"\x00",) * 14,
                    registry=registry,
                    compiled_models={},
                    compiled_direct_system={},
                    compiled_direct_talk={},
                    compiled_direct_box=robs["direct_box"],
                    compiled_direct_box_max_rows=robs["direct_box_max_rows"],
                    compiled_direct_helpbox={},
                    compiled_direct_cg={},
                    compiled_direct_subtitle={},
                    compiled_ending_targets=(),
                    compiled_ending_title_targets=(),
                    compiled_ending_body_targets=(),
                    compiled_helpbox_max_lines={},
                    fixed_label_ids=(),
                    description_target_ids=(),
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=synth_fonts,
                    rewrite=False,
                    native_english=True,
                )

            _run_contract(base_payloads)
            for msg_id in (1, 2, 4, 7, 8, 9, 10):
                with self.subTest(reject_3row_msg=msg_id):
                    bad = list(base_payloads)
                    bad[msg_id] = b"A\x01B\x01C\x00"
                    with self.assertRaisesRegex(
                        TextWidthContractError,
                        rf"0x{msg_id:04X}.*exceeding 2-row initialized capacity",
                    ):
                        _run_contract(bad)

            # Negative controls: dynamic helper setter, >5-row helper setter, compound
            # direct gBoxDialogueConf.unk_42 write, unproven indirect call, and unresolved
            # external helper all fail closed rather than defaulting to 3 rows.
            for bad_name, helper_c, caller_c in (
                (
                    "helper_dynamic_arg",
                    "void DynCfg(u16 c) { SetDialogueBoxConfig(c); }\n",
                    "extern void DynCfg(u16 c);\n"
                    "void CallDyn(u16 c) { StartBoxDialogue(0, 0, 1, 0); DynCfg(c); }\n",
                ),
                (
                    "helper_oob6",
                    "void SixCfg(void) { SetDialogueBoxConfig(0x0601); }\n",
                    "extern void SixCfg(void);\n"
                    "void CallSix(void) { StartBoxDialogue(0, 0, 1, 0); SixCfg(); }\n",
                ),
                (
                    "helper_direct_field_or",
                    "void MutCfg(u16 c) { gBoxDialogueConf.unk_42 |= c; }\n",
                    "extern void MutCfg(u16 c);\n"
                    "void CallMut(u16 c) { StartBoxDialogue(0, 0, 1, 0); MutCfg(c); }\n",
                ),
                (
                    "indirect_call_after_start",
                    "",
                    "void CallInd(void (*cb)(void)) { StartBoxDialogue(0, 0, 1, 0); cb(); }\n",
                ),
                (
                    "unresolved_external_helper",
                    "",
                    "extern void UnknownBoxHelper(void);\n"
                    "void CallExt(void) { StartBoxDialogue(0, 0, 1, 0); UnknownBoxHelper(); }\n",
                ),
            ):
                with self.subTest(bad_helper=bad_name):
                    units = []
                    if helper_c:
                        hsrc = work / f"bad_h_{bad_name}.c"
                        hsrc.write_text(
                            '#include "global.h"\n#include "helpbox.h"\n' + helper_c,
                            encoding="ascii",
                        )
                        units.append(
                            _unit_dict(
                                compiler,
                                logical_source=f"src/bad_h_{bad_name}.c",
                                source_path=hsrc,
                                object_path=work / f"bad_h_{bad_name}.o",
                                extra_flags=("-O0", "-g2"),
                            )
                        )
                    csrc = work / f"bad_c_{bad_name}.c"
                    csrc.write_text(
                        '#include "global.h"\n#include "helpbox.h"\n' + caller_c,
                        encoding="ascii",
                    )
                    units.append(
                        _unit_dict(
                            compiler,
                            logical_source=f"src/bad_c_{bad_name}.c",
                            source_path=csrc,
                            object_path=work / f"bad_c_{bad_name}.o",
                            extra_flags=("-O0", "-g2"),
                        )
                    )
                    bctx = _write_context(work / f"bad_{bad_name}.json", units)
                    with self.assertRaisesRegex(
                        CompiledInputError, r"unresolved or invalid BoxDialogue config"
                    ):
                        validate_compiled_references(
                            bctx, target_count=3, return_renderer_observations=True
                        )

    def test_review_6370543403_local_shadow_exempt_and_definite_overwrite(self):
        """PR #531 Review 6370543403 (4945359371 & 4945359500): TU-local definitions of
        exempt-named helpers are resolved before primitive exemptions, and definite
        BoxDialogue config overwrites clear prior unresolved state."""
        from scripts.localization.game_catalog.compiled_inputs import (
            CompiledInputError,
            validate_compiled_references,
        )
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
        )

        compiler = shutil.which("arm-none-eabi-gcc")
        if not compiler:
            self.skipTest("arm-none-eabi-gcc not available")

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            src = work / "box_shadow_overwrite.c"
            src.write_text(
                '#include "global.h"\n'
                '#include "helpbox.h"\n'
                "static void BoxDialogueShouldAnimateText(void) {\n"
                "    SetDialogueBoxConfig(0x0201);\n"
                "}\n"
                "static void DefiniteTwoRowHelper(void) {\n"
                "    SetDialogueBoxConfig(0x0201);\n"
                "}\n"
                "void ShadowLocalExempt(void) {\n"
                "    StartBoxDialogue(0, 0, 1, 0);\n"
                "    BoxDialogueShouldAnimateText();\n"
                "}\n"
                "void OverwriteDirect(u16 dyn) {\n"
                "    StartBoxDialogue(0, 0, 2, 0);\n"
                "    SetDialogueBoxConfig(dyn);\n"
                "    SetDialogueBoxConfig(0x0201);\n"
                "}\n"
                "void OverwriteViaHelper(u16 dyn) {\n"
                "    StartBoxDialogue(0, 0, 3, 0);\n"
                "    SetDialogueBoxConfig(dyn);\n"
                "    DefiniteTwoRowHelper();\n"
                "}\n",
                encoding="ascii",
            )
            ctx = _write_context(
                work / "ctx.json",
                [
                    _unit_dict(
                        compiler,
                        logical_source="src/box_shadow_overwrite.c",
                        source_path=src,
                        object_path=work / "box_shadow_overwrite.o",
                        extra_flags=("-O0", "-g2"),
                    )
                ],
            )
            _, _, robs = validate_compiled_references(
                ctx, target_count=4, return_renderer_observations=True
            )
            self.assertEqual(robs["direct_box_max_rows"], {1: 2, 2: 2, 3: 2})

            # Conditional overwrite after dynamic config must STILL fail closed!
            bad = work / "box_cond_after_dyn.c"
            bad.write_text(
                '#include "global.h"\n'
                '#include "helpbox.h"\n'
                "void CondAfterDyn(u16 dyn, int flag) {\n"
                "    StartBoxDialogue(0, 0, 1, 0);\n"
                "    SetDialogueBoxConfig(dyn);\n"
                "    if (flag) { SetDialogueBoxConfig(0x0201); }\n"
                "}\n",
                encoding="ascii",
            )
            bctx = _write_context(
                work / "bad_ctx.json",
                [
                    _unit_dict(
                        compiler,
                        logical_source="src/box_cond_after_dyn.c",
                        source_path=bad,
                        object_path=work / "box_cond_after_dyn.o",
                        extra_flags=("-O0", "-g2"),
                    )
                ],
            )
            with self.assertRaisesRegex(
                CompiledInputError, r"unresolved or invalid BoxDialogue config"
            ):
                validate_compiled_references(
                    bctx, target_count=2, return_renderer_observations=True
                )

    def test_review_6370852425_schema_ia_lock3_and_compiled_tactician_grids(self):
        """PR #531 Review 6370852425 (4945599209 & 4945599297):
        - Schema numeric IA_LOCK_3 (0x0401 -> 3 rows) vs IA_NEGATE_FLYING (0x4001 -> 1 row).
        - Compiled ELF tactician grids handle escaped literals (\\u3042, \\xE3\\x81\\x82, octal,
          adjacent concatenation), replacement providers, weak overrides, and source fallback.
        """
        from types import SimpleNamespace
        from scripts.localization.game_catalog.build import (
            _merge_schema_item_helpbox_max_lines,
        )
        from scripts.localization.game_catalog.compiled_inputs import (
            validate_compiled_references,
        )
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
        )
        from scripts.localization.game_locales.width_contract import (
            _tactician_ascii_scalars,
            _tactician_cjk_grid_scalars,
            compute_substitution_bounds,
            validate_payload_width,
        )

        compiler = shutil.which("arm-none-eabi-gcc")
        if not compiler:
            self.skipTest("arm-none-eabi-gcc not available")

        with tempfile.TemporaryDirectory(dir=ROOT / "build") as tmp:
            work = Path(tmp)

            # --- Finding 1 (4945599209): Numeric IA_LOCK_3 (0x0401) vs IA_NEGATE_FLYING (0x4001) ---
            fake_items_src = work / "items.json"
            fake_items_src.write_text("{}", encoding="ascii")

            class _FakeSchema:
                def __init__(self, recs):
                    self._recs = recs

                def load_records(self, _path):
                    return self._recs

            class _FakeInputs:
                def __init__(self, mapping):
                    self.sources = mapping
                    self.message_header = None

                def resolve(self, table):
                    return self.sources[table]

                def source(self, _schema):
                    return str(fake_items_src)

            numeric_item_inputs = _FakeInputs({
                "items": _FakeSchema([
                    # 0x4001 = IA_WEAPON | IA_NEGATE_FLYING -> 1 HelpBox description row
                    SimpleNamespace(
                        name_text_id=0, name_text_loc=None,
                        desc_text_id=1, use_desc_text_id=0, attributes=0x4001,
                    ),
                    # 0x0401 = IA_WEAPON | IA_LOCK_3 -> 3 HelpBox description rows
                    SimpleNamespace(
                        name_text_id=0, name_text_loc=None,
                        desc_text_id=2, use_desc_text_id=0, attributes=0x0401,
                    ),
                    # 0x0004 = IA_STAFF -> 2 HelpBox description rows
                    SimpleNamespace(
                        name_text_id=0, name_text_loc=None,
                        desc_text_id=3, use_desc_text_id=0, attributes=0x0004,
                    ),
                ]),
            })
            self.assertEqual(
                _merge_schema_item_helpbox_max_lines(
                    ROOT,
                    target_count=4,
                    schema_inputs=numeric_item_inputs,
                    compiled_helpbox_max_lines=None,
                ),
                {1: 1, 2: 3, 3: 2},
            )

            ascii_6 = {c: 6 for c in range(0x20, 0x7F)}
            ja_base = {ord("あ"): 8, ord("い"): 8, ord("う"): 8, ord("漢"): 16}
            schema_fonts = {
                "ascii": {"system": ascii_6, "talk": ascii_6},
                "localized": {"ja": {"system": ja_base, "talk": ja_base}},
                "inputs": {"source": "test"},
            }

            def _run_schema_builds(name: str, desc1: str, desc2: str, desc3: str):
                def _to_ja(s: str) -> str:
                    return s.replace("[NL]", "[CTRL:0001]").replace("[X]", "")

                fix = _write_minimal_fixture(
                    work / f"hb_{name}",
                    en_texts=[
                        ("MSG_000", "[X]"),
                        ("MSG_001", desc1),
                        ("MSG_002", desc2),
                        ("MSG_003", desc3),
                    ],
                    ja_texts=["あ", _to_ja(desc1), _to_ja(desc2), _to_ja(desc3)],
                )
                build_game_catalog(
                    enabled_locales=("ja",),
                    english_texts_path=fix["texts"],
                    english_definitions_path=fix["defs"],
                    ja_indexed_path=fix["ja_indexed"],
                    ja_raw_path=fix["ja_raw"],
                    zh_indexed_path=fix["zh_indexed"],
                    zh_raw_path=fix["zh_raw"],
                    mapping_path=fix["mapping"],
                    eu_mapping_path=fix["eu_mapping"],
                    target_header_path=fix["header"],
                    authored_paths={},
                    fixed_width_aliases_path=fix["aliases"],
                    event_root_path=fix["events"],
                    font_metrics=schema_fonts,
                    schema_inputs=numeric_item_inputs,
                )
                admit_english_catalog(
                    english_texts_path=fix["texts"],
                    english_definitions_path=fix["defs"],
                    target_header_path=fix["header"],
                    fixed_width_aliases_path=fix["aliases"],
                    event_root_path=fix["events"],
                    font_metrics=schema_fonts,
                    schema_inputs=numeric_item_inputs,
                )

            # Valid: 0x4001 gets 1 row, 0x0401 gets 3 rows, 0x0004 gets 2 rows.
            _run_schema_builds(
                "ok",
                "W1[X]",
                "M1[NL]M2[NL]M3[X]",
                "S1[NL]S2[X]",
            )

            # 0x4001 (IA_WEAPON | IA_NEGATE_FLYING) MUST reject 2 rows in both paths!
            fix_bad1 = _write_minimal_fixture(
                work / "hb_bad1",
                en_texts=[
                    ("MSG_000", "[X]"),
                    ("MSG_001", "W1[NL]W2[X]"),
                    ("MSG_002", "M1[NL]M2[NL]M3[X]"),
                    ("MSG_003", "S1[NL]S2[X]"),
                ],
                ja_texts=[
                    "あ",
                    "W1[CTRL:0001]W2",
                    "M1[CTRL:0001]M2[CTRL:0001]M3",
                    "S1[CTRL:0001]S2",
                ],
            )
            with self.assertRaisesRegex(
                GameCatalogError, r"0x0001.*exceeding 1-row capacity"
            ):
                build_game_catalog(
                    enabled_locales=("ja",),
                    english_texts_path=fix_bad1["texts"],
                    english_definitions_path=fix_bad1["defs"],
                    ja_indexed_path=fix_bad1["ja_indexed"],
                    ja_raw_path=fix_bad1["ja_raw"],
                    zh_indexed_path=fix_bad1["zh_indexed"],
                    zh_raw_path=fix_bad1["zh_raw"],
                    mapping_path=fix_bad1["mapping"],
                    eu_mapping_path=fix_bad1["eu_mapping"],
                    target_header_path=fix_bad1["header"],
                    authored_paths={},
                    fixed_width_aliases_path=fix_bad1["aliases"],
                    event_root_path=fix_bad1["events"],
                    font_metrics=schema_fonts,
                    schema_inputs=numeric_item_inputs,
                )
            with self.assertRaisesRegex(
                GameCatalogError, r"0x0001.*exceeding 1-row capacity"
            ):
                admit_english_catalog(
                    english_texts_path=fix_bad1["texts"],
                    english_definitions_path=fix_bad1["defs"],
                    target_header_path=fix_bad1["header"],
                    fixed_width_aliases_path=fix_bad1["aliases"],
                    event_root_path=fix_bad1["events"],
                    font_metrics=schema_fonts,
                    schema_inputs=numeric_item_inputs,
                )

            # 0x0401 (IA_WEAPON | IA_LOCK_3) allows 3 rows and rejects 4 rows!
            fix_bad2 = _write_minimal_fixture(
                work / "hb_bad2",
                en_texts=[
                    ("MSG_000", "[X]"),
                    ("MSG_001", "W1[X]"),
                    ("MSG_002", "M1[NL]M2[NL]M3[NL]M4[X]"),
                    ("MSG_003", "S1[NL]S2[X]"),
                ],
                ja_texts=[
                    "あ",
                    "W1",
                    "M1[CTRL:0001]M2[CTRL:0001]M3[CTRL:0001]M4",
                    "S1[CTRL:0001]S2",
                ],
            )
            with self.assertRaisesRegex(
                GameCatalogError, r"0x0002.*exceeding 3-row capacity"
            ):
                build_game_catalog(
                    enabled_locales=("ja",),
                    english_texts_path=fix_bad2["texts"],
                    english_definitions_path=fix_bad2["defs"],
                    ja_indexed_path=fix_bad2["ja_indexed"],
                    ja_raw_path=fix_bad2["ja_raw"],
                    zh_indexed_path=fix_bad2["zh_indexed"],
                    zh_raw_path=fix_bad2["zh_raw"],
                    mapping_path=fix_bad2["mapping"],
                    eu_mapping_path=fix_bad2["eu_mapping"],
                    target_header_path=fix_bad2["header"],
                    authored_paths={},
                    fixed_width_aliases_path=fix_bad2["aliases"],
                    event_root_path=fix_bad2["events"],
                    font_metrics=schema_fonts,
                    schema_inputs=numeric_item_inputs,
                )

            # --- Finding 2 (4945599297): Compiled ELF tactician grids & escaped equivalence ---
            raw_tact = work / "raw_tact.c"
            raw_tact.write_text(
                '#include "global.h"\n'
                '#include "sio.h"\n'
                'static const char sTacticianGridJaOne[] = "あいう";\n'
                'static const char sTacticianGridZhHansOne[] = "的是";\n'
                "const struct TacticianTextConf gTacticianTextConf[] = {\n"
                '    [0] = { .str = { "A", "B", "!", "", "", "", "", "", "", "", "", "" } },\n'
                "};\n",
                encoding="utf-8",
            )
            esc_tact = work / "esc_tact.c"
            esc_tact.write_text(
                '#include "global.h"\n'
                '#include "sio.h"\n'
                'static const char sTacticianGridJaOne[] = "\\u3042\\xE3\\x81\\x84" "\\343\\201\\206";\n'
                'static const char sTacticianGridZhHansOne[] = "\\U00007684\\xE6\\x98\\xAF";\n'
                "const struct TacticianTextConf gTacticianTextConf[] = {\n"
                '    [0] = { .str = { "\\x41", "\\102", "\\x21", "", "", "", "", "", "", "", "", "" } },\n'
                "};\n",
                encoding="utf-8",
            )
            raw_ctx = _write_context(
                work / "raw_tact.json",
                [
                    _unit_dict(
                        compiler,
                        logical_source="src/sio_tactician.c",
                        source_path=raw_tact,
                        object_path=work / "raw_tact.o",
                        extra_flags=("-O0", "-g2"),
                    )
                ],
            )
            esc_ctx = _write_context(
                work / "esc_tact.json",
                [
                    _unit_dict(
                        compiler,
                        logical_source="src/sio_tactician.c",
                        source_path=esc_tact,
                        object_path=work / "esc_tact.o",
                        extra_flags=("-O0", "-g2"),
                    )
                ],
            )
            _, _, robs_raw = validate_compiled_references(
                raw_ctx, target_count=3, return_renderer_observations=True
            )
            _, _, robs_esc = validate_compiled_references(
                esc_ctx, target_count=3, return_renderer_observations=True
            )
            self.assertEqual(robs_esc["tactician_grids"], robs_raw["tactician_grids"])
            self.assertEqual(
                robs_esc["tactician_grids"]["ja"],
                (("sTacticianGridJaOne", "あいう"),),
            )
            self.assertEqual(
                robs_esc["tactician_grids"]["zh-Hans"],
                (("sTacticianGridZhHansOne", "的是"),),
            )
            self.assertEqual(robs_esc["tactician_grids"]["ascii"], ("!", "A", "B"))

            ja_metrics = WidthMetrics(
                locale="ja",
                style="talk",
                ascii_widths={ord("!"): 4, ord("A"): 6, ord("B"): 6},
                cjk_widths={0x3042: 14, 0x3044: 10, 0x3046: 10},
                native_english=False,
            )
            b_raw = compute_substitution_bounds(
                ROOT,
                metrics=ja_metrics,
                enabled_locales=("ja",),
                compiled_tactician_grids=robs_raw["tactician_grids"],
            )
            b_esc = compute_substitution_bounds(
                ROOT,
                metrics=ja_metrics,
                enabled_locales=("ja",),
                compiled_tactician_grids=robs_esc["tactician_grids"],
            )
            self.assertEqual(b_esc.tact_px, b_raw.tact_px)
            # 10 bytes: 3x 3-byte U+3042 (14px) + 1x 1-byte 'A' (6px) = 48px vs 10x 6px = 60px!
            self.assertEqual(b_esc.tact_px, 60)
            self.assertEqual(b_esc.tact_scalars, b_raw.tact_scalars)
            self.assertEqual(
                b_esc.tact_scalars,
                (0x21, 0x41, 0x42, 0x3042, 0x3044, 0x3046),
            )
            self.assertNotIn(ord("\\"), b_esc.tact_scalars)
            self.assertNotIn(ord("u"), b_esc.tact_scalars)
            # Missing U+3042 fails identically for raw and escaped compiled grids.
            ja_missing_a = WidthMetrics(
                locale="ja",
                style="talk",
                ascii_widths={ord("!"): 4, ord("A"): 6, ord("B"): 6},
                cjk_widths={0x3044: 10, 0x3046: 10},
                native_english=False,
            )
            b_esc_miss = compute_substitution_bounds(
                ROOT,
                metrics=ja_missing_a,
                enabled_locales=("ja",),
                compiled_tactician_grids=robs_esc["tactician_grids"],
            )
            with self.assertRaisesRegex(
                TextWidthContractError, r"\[Tact\] replacement.*U\+3042"
            ):
                validate_payload_width(
                    b"\x80\x20\x00",
                    metrics=ja_missing_a,
                    max_pixels=240,
                    source_name="esc-tact-missing-u3042",
                    renderer=TextRenderer.TALK,
                    substitution_bounds=b_esc_miss,
                )

            # (2b) Replacement provider for src/sio_tactician.c updates [Tact] width & glyphs!
            repl_tact = work / "repl_sio_tactician.c"
            repl_tact.write_text(
                '#include "global.h"\n'
                '#include "sio.h"\n'
                "void StartTalkMsg(int x, int y, int msg);\n"
                'static const char sTacticianGridJaCustom[] = "\\u6F22";\n'
                "const struct TacticianTextConf gTacticianTextConf[] = {\n"
                '    [0] = { .str = { "\\x41", "\\x7E", "", "", "", "", "", "", "", "", "", "" } },\n'
                "};\n"
                "void CallReplTalk(void) { StartTalkMsg(0, 0, 1); }\n",
                encoding="utf-8",
            )
            repl_ctx = _write_context(
                work / "repl_tact.json",
                [
                    _unit_dict(
                        compiler,
                        logical_source="src/sio_tactician.c",
                        source_path=repl_tact,
                        object_path=work / "repl_tact.o",
                        extra_flags=("-O0", "-g2"),
                    )
                ],
            )
            # In JA: 'A' = 4px, '~' = 4px, '漢' (U+6F22) = 16px -> 3*16 + 4 = 52px [Tact].
            # A Talk line of 192px (48 * 4px 'A') + [Tact] (52px) = 244px > 240px MUST FAIL,
            # while 188px (47 * 4px 'A') + [Tact] (52px) = 240px PASSES!
            ja_ascii_4 = {c: 4 for c in range(0x20, 0x7F)}
            ja_fonts_with_han = {
                "ascii": {"system": ja_ascii_4, "talk": ja_ascii_4},
                "localized": {
                    "ja": {
                        "system": {ord("あ"): 8, ord("漢"): 16},
                        "talk": {ord("あ"): 8, ord("漢"): 16},
                    }
                },
                "inputs": {"source": "test"},
            }
            ja_fonts_no_han = {
                "ascii": {"system": ja_ascii_4, "talk": ja_ascii_4},
                "localized": {
                    "ja": {
                        "system": {ord("あ"): 8},
                        "talk": {ord("あ"): 8},
                    }
                },
                "inputs": {"source": "test"},
            }
            fix_repl_ok = _write_minimal_fixture(
                work / "repl_ok",
                en_texts=[("MSG_000", "[X]"), ("MSG_001", "A" * 47 + "[Tact][X]")],
                ja_texts=["あ", "A" * 47 + "[CTRL:0080][CTRL:0020]"],
            )
            build_game_catalog(
                enabled_locales=("ja",),
                english_texts_path=fix_repl_ok["texts"],
                english_definitions_path=fix_repl_ok["defs"],
                ja_indexed_path=fix_repl_ok["ja_indexed"],
                ja_raw_path=fix_repl_ok["ja_raw"],
                zh_indexed_path=fix_repl_ok["zh_indexed"],
                zh_raw_path=fix_repl_ok["zh_raw"],
                mapping_path=fix_repl_ok["mapping"],
                eu_mapping_path=fix_repl_ok["eu_mapping"],
                target_header_path=fix_repl_ok["header"],
                authored_paths={},
                fixed_width_aliases_path=fix_repl_ok["aliases"],
                event_root_path=fix_repl_ok["events"],
                compile_context_path=repl_ctx,
                observations_dir=work / "repl_obs",
                font_metrics=ja_fonts_with_han,
            )
            # Same payload fails when replacement glyph U+6F22 is absent from JA font!
            with self.assertRaisesRegex(
                GameCatalogError, r"\[Tact\] replacement.*U\+6F22"
            ):
                build_game_catalog(
                    enabled_locales=("ja",),
                    english_texts_path=fix_repl_ok["texts"],
                    english_definitions_path=fix_repl_ok["defs"],
                    ja_indexed_path=fix_repl_ok["ja_indexed"],
                    ja_raw_path=fix_repl_ok["ja_raw"],
                    zh_indexed_path=fix_repl_ok["zh_indexed"],
                    zh_raw_path=fix_repl_ok["zh_raw"],
                    mapping_path=fix_repl_ok["mapping"],
                    eu_mapping_path=fix_repl_ok["eu_mapping"],
                    target_header_path=fix_repl_ok["header"],
                    authored_paths={},
                    fixed_width_aliases_path=fix_repl_ok["aliases"],
                    event_root_path=fix_repl_ok["events"],
                    compile_context_path=repl_ctx,
                    observations_dir=work / "repl_obs",
                    font_metrics=ja_fonts_no_han,
                )
            # 192px + 52px = 244px > 240px overflows due to replacement wide glyph U+6F22!
            fix_repl_ovf = _write_minimal_fixture(
                work / "repl_ovf",
                en_texts=[("MSG_000", "[X]"), ("MSG_001", "A" * 48 + "[Tact][X]")],
                ja_texts=["あ", "A" * 48 + "[CTRL:0080][CTRL:0020]"],
            )
            with self.assertRaisesRegex(GameCatalogError, r"0x0001.*244px.*240px"):
                build_game_catalog(
                    enabled_locales=("ja",),
                    english_texts_path=fix_repl_ovf["texts"],
                    english_definitions_path=fix_repl_ovf["defs"],
                    ja_indexed_path=fix_repl_ovf["ja_indexed"],
                    ja_raw_path=fix_repl_ovf["ja_raw"],
                    zh_indexed_path=fix_repl_ovf["zh_indexed"],
                    zh_raw_path=fix_repl_ovf["zh_raw"],
                    mapping_path=fix_repl_ovf["mapping"],
                    eu_mapping_path=fix_repl_ovf["eu_mapping"],
                    target_header_path=fix_repl_ovf["header"],
                    authored_paths={},
                    fixed_width_aliases_path=fix_repl_ovf["aliases"],
                    event_root_path=fix_repl_ovf["events"],
                    compile_context_path=repl_ctx,
                    observations_dir=work / "repl_obs",
                    font_metrics=ja_fonts_with_han,
                )

            # Native English admission also honors replacement gTacticianTextConf ('~' = 14px -> 140px).
            en_wide_tilde = {c: (14 if c == 0x7E else 4) for c in range(0x20, 0x7F)}
            en_no_tilde = {c: 4 for c in range(0x20, 0x7F) if c != 0x7E}
            fix_en_ok = _write_minimal_fixture(
                work / "repl_en_ok",
                en_texts=[("MSG_000", "[X]"), ("MSG_001", "A" * 25 + "[Tact][X]")],
            )
            admit_english_catalog(
                english_texts_path=fix_en_ok["texts"],
                english_definitions_path=fix_en_ok["defs"],
                target_header_path=fix_en_ok["header"],
                fixed_width_aliases_path=fix_en_ok["aliases"],
                event_root_path=fix_en_ok["events"],
                compile_context_path=repl_ctx,
                observations_dir=work / "repl_obs",
                font_metrics={
                    "ascii": {"system": en_wide_tilde, "talk": en_wide_tilde},
                    "localized": {},
                    "inputs": {"source": "test"},
                },
            )
            with self.assertRaisesRegex(GameCatalogError, r"\[Tact\] replacement.*U\+007E"):
                admit_english_catalog(
                    english_texts_path=fix_en_ok["texts"],
                    english_definitions_path=fix_en_ok["defs"],
                    target_header_path=fix_en_ok["header"],
                    fixed_width_aliases_path=fix_en_ok["aliases"],
                    event_root_path=fix_en_ok["events"],
                    compile_context_path=repl_ctx,
                    observations_dir=work / "repl_obs",
                    font_metrics={
                        "ascii": {"system": en_no_tilde, "talk": en_no_tilde},
                        "localized": {},
                        "inputs": {"source": "test"},
                    },
                )
            fix_en_ovf = _write_minimal_fixture(
                work / "repl_en_ovf",
                en_texts=[("MSG_000", "[X]"), ("MSG_001", "A" * 26 + "[Tact][X]")],
            )
            with self.assertRaisesRegex(GameCatalogError, r"0x0001.*244px.*240px"):
                admit_english_catalog(
                    english_texts_path=fix_en_ovf["texts"],
                    english_definitions_path=fix_en_ovf["defs"],
                    target_header_path=fix_en_ovf["header"],
                    fixed_width_aliases_path=fix_en_ovf["aliases"],
                    event_root_path=fix_en_ovf["events"],
                    compile_context_path=repl_ctx,
                    observations_dir=work / "repl_obs",
                    font_metrics={
                        "ascii": {"system": en_wide_tilde, "talk": en_wide_tilde},
                        "localized": {},
                        "inputs": {"source": "test"},
                    },
                )

            # (2c) Strong replacement overrides weak default tactician unit in either TU order.
            weak_tact = work / "weak_tact.c"
            weak_tact.write_text(
                '#include "global.h"\n'
                '#include "sio.h"\n'
                'static const char sTacticianGridJaWeak[] = "あ";\n'
                "__attribute__((weak)) const struct TacticianTextConf gTacticianTextConf[] = {\n"
                '    [0] = { .str = { "A", "", "", "", "", "", "", "", "", "", "", "" } },\n'
                "};\n"
                "__attribute__((weak)) const struct TacticianTextConf *GetTacticianTextConf(s16 i) {\n"
                "    return gTacticianTextConf + i;\n"
                "}\n",
                encoding="utf-8",
            )
            strong_tact = work / "strong_tact.c"
            strong_tact.write_text(
                '#include "global.h"\n'
                '#include "sio.h"\n'
                'static const char sTacticianGridJaStrong[] = "\\u6F22";\n'
                "const struct TacticianTextConf gTacticianTextConf[] = {\n"
                '    [0] = { .str = { "\\x5A", "", "", "", "", "", "", "", "", "", "", "" } },\n'
                "};\n"
                "const struct TacticianTextConf *GetTacticianTextConf(s16 i) {\n"
                "    return gTacticianTextConf + i;\n"
                "}\n",
                encoding="utf-8",
            )
            u_weak = _unit_dict(
                compiler,
                logical_source="src/sio_tactician.c",
                source_path=weak_tact,
                object_path=work / "weak_tact.o",
                extra_flags=("-O0", "-g2"),
            )
            u_strong = _unit_dict(
                compiler,
                logical_source="src/override_tactician.c",
                source_path=strong_tact,
                object_path=work / "strong_tact.o",
                extra_flags=("-O0", "-g2"),
            )
            for label, pair in (("weak_first", [u_weak, u_strong]), ("strong_first", [u_strong, u_weak])):
                with self.subTest(override_order=label):
                    ov_ctx = _write_context(work / f"ov_{label}.json", pair)
                    _, _, robs_ov = validate_compiled_references(
                        ov_ctx, target_count=2, return_renderer_observations=True
                    )
                    self.assertEqual(
                        robs_ov["tactician_grids"]["ja"],
                        (("sTacticianGridJaStrong", "漢"),),
                    )
                    self.assertEqual(robs_ov["tactician_grids"]["ascii"], ("Z",))

            # (2d) Standalone source fallback also unescapes UCN/hex/octal/adjacent literals!
            fake_root = work / "fake_repo"
            (fake_root / "src").mkdir(parents=True)
            (fake_root / "src/sio_tactician.c").write_text(
                'static const char sTacticianGridJaEsc[] =\n'
                '    "\\u3042\\U00003044\\xE3\\x81\\x86\\343\\201\\210"\n'
                '    "\\xE3\\x81" "\\x8A";\n'
                "const struct TacticianTextConf gTacticianTextConf[] = {\n"
                '    [0] = { .str = { "\\x41", "\\102", "\\"", "" } },\n'
                "};\n",
                encoding="utf-8",
            )
            self.assertEqual(
                _tactician_cjk_grid_scalars(fake_root, ("ja",)),
                (0x3042, 0x3044, 0x3046, 0x3048, 0x304A),
            )
            self.assertEqual(
                _tactician_ascii_scalars(fake_root),
                (0x22, 0x41, 0x42),
            )

    def test_review_6371671385_box_clear_rows_config_and_opcodes(self):
        """PR #531 Review 6371671385 finding 4946242477: BoxDialogue_ClearTextLines clears 5
        rows whenever (config & 0x10) && !(config & 0x20) regardless of (config & 1), and
        [2NL] (0x02) calls BoxDialogue_ClearTextLines whenever (config & 0x10) != 0 and the
        next byte is not [X]. Preserve config-dependent clear requirements and reject every
        opcode that clears past initialized rows."""
        from scripts.localization.game_catalog.compiled_inputs import (
            validate_compiled_references,
        )
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
        )
        from scripts.localization.game_locales.width_contract import (
            TextWidthContractError,
            apply_width_contract,
            load_width_registry,
        )

        compiler = shutil.which("arm-none-eabi-gcc")
        if not compiler:
            self.skipTest("arm-none-eabi-gcc not available")

        ascii_w = {code: 8 for code in range(0x20, 0x7F)}
        synth_fonts = {
            "ascii": {"system": ascii_w, "talk": ascii_w},
            "localized": {"ja": {"system": {ord("あ"): 12}, "talk": {ord("あ"): 12}}},
            "inputs": {"source": "test"},
        }
        registry = load_width_registry()

        with tempfile.TemporaryDirectory(dir=ROOT / "build") as tmp:
            work = Path(tmp)
            src = work / "box_clear_cfg.c"
            src.write_text(
                '#include "global.h"\n'
                '#include "helpbox.h"\n'
                "void Box0311(void) { StartBoxDialogue(0, 0, 1, 0); SetDialogueBoxConfig(0x0311); }\n"
                "void Box0511(void) { StartBoxDialogue(0, 0, 2, 0); SetDialogueBoxConfig(0x0511); }\n"
                "void Box0331(void) { StartBoxDialogue(0, 0, 3, 0); SetDialogueBoxConfig(0x0331); }\n"
                "void Box0301(void) { StartBoxDialogue(0, 0, 4, 0); SetDialogueBoxConfig(0x0301); }\n"
                "void Box0231(void) { StartBoxDialogue(0, 0, 5, 0); SetDialogueBoxConfig(0x0231); }\n"
                "void Box0201(void) { StartBoxDialogue(0, 0, 6, 0); SetDialogueBoxConfig(0x0201); }\n"
                "void BoxMulti(int yellow) {\n"
                "    StartBoxDialogue(0, 0, 7, 0);\n"
                "    if (yellow) { SetDialogueBoxConfig(0x0010); }\n"
                "}\n",
                encoding="ascii",
            )
            ctx = _write_context(
                work / "ctx.json",
                [
                    _unit_dict(
                        compiler,
                        logical_source="src/box_clear_cfg.c",
                        source_path=src,
                        object_path=work / "box_clear_cfg.o",
                        extra_flags=("-O0", "-g2"),
                    )
                ],
            )
            _, _, robs = validate_compiled_references(
                ctx, target_count=8, return_renderer_observations=True
            )
            self.assertEqual(
                robs["direct_box_configs"],
                {
                    1: ((3, 5, 5),),
                    2: ((5, 5, 5),),
                    3: ((3, 3, 3),),
                    4: ((3, 3, 0),),
                    5: ((2, 3, 3),),
                    6: ((2, 3, 0),),
                    7: ((3, 3, 0), (5, 5, 5)),
                },
            )
            self.assertEqual(
                robs["direct_box_max_rows"],
                {1: 3, 2: 5, 3: 3, 4: 3, 5: 2, 6: 2, 7: 3},
            )

            def _apply_all(payloads, *, native_english=False):
                return apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=tuple(payloads),
                    fallback_payloads=(b"\x00",) * 8,
                    registry=registry,
                    compiled_models={},
                    compiled_direct_system={},
                    compiled_direct_talk={},
                    compiled_direct_box=robs["direct_box"],
                    compiled_direct_box_max_rows=robs["direct_box_max_rows"],
                    compiled_direct_box_configs=robs["direct_box_configs"],
                    compiled_direct_helpbox={},
                    compiled_direct_cg={},
                    compiled_direct_subtitle={},
                    compiled_ending_targets=(),
                    compiled_ending_title_targets=(),
                    compiled_ending_body_targets=(),
                    compiled_helpbox_max_lines={},
                    fixed_label_ids=(),
                    description_target_ids=(),
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=synth_fonts,
                    rewrite=False,
                    native_english=native_english,
                )

            # Baseline valid payloads:
            # - msg 1 (0x0311: 3 init, 5 clear) allows 3-row plain text and trailing [2NL][X]
            # - msgs 2 (0x0511), 3 (0x0331), 4 (0x0301), 7 ({0x0000, 0x0010}) admit [FastPrint] & [2NL]
            # - msg 6 (0x0201: 2 init, no 0x10) admits [2NL] (scrolls)
            base_fast = [
                b"\x00",
                b"A\x01B\x01C\x00",  # msg 1 (0x0311)
                b"A\x13B\x00",        # msg 2 (0x0511)
                b"A\x13B\x00",        # msg 3 (0x0331)
                b"A\x13B\x00",        # msg 4 (0x0301)
                b"A\x01B\x00",        # msg 5 (0x0231)
                b"A\x02B\x00",        # msg 6 (0x0201: [2NL] scrolls, no ClearTextLines)
                b"A\x13B\x00",        # msg 7 ({0x0000, 0x0010}: no phantom (3,5,5))
            ]
            _apply_all(base_fast)

            base_2nl = list(base_fast)
            base_2nl[1] = b"A\x02\x00"  # trailing [2NL][X] does not call ClearTextLines
            base_2nl[2] = b"A\x02B\x00"
            base_2nl[3] = b"A\x02B\x00"
            base_2nl[4] = b"A\x02B\x00"
            base_2nl[7] = b"A\x02B\x00"
            _apply_all(base_2nl)

            # 0x0311 (msg 1) MUST reject [NormalPrint] (0x12), [FastPrint] (0x13),
            # [CloseSpeechFast] (0x14), and non-trailing [2NL] (0x02)!
            for label, bad_payload in (
                ("0311_NormalPrint", b"A\x12B\x00"),
                ("0311_FastPrint", b"A\x13B\x00"),
                ("0311_CloseSpeechFast", b"A\x14B\x00"),
                ("0311_2NL", b"A\x02B\x00"),
                ("0311_2NL_NL", b"A\x02\x01B\x00"),
            ):
                with self.subTest(reject=label):
                    cand = list(base_fast)
                    cand[1] = bad_payload
                    with self.assertRaisesRegex(
                        TextWidthContractError,
                        r"0x0001.*clears texts\[0\.\.4\], exceeding 3-row initialized capacity",
                    ):
                        _apply_all(cand)

            # 0x0231 (msg 5: 2 init, 3 clear, [2NL] clears) rejects BOTH [FastPrint] and [2NL]!
            for label, bad_payload in (
                ("0231_FastPrint", b"A\x13B\x00"),
                ("0231_2NL", b"A\x02B\x00"),
            ):
                with self.subTest(reject=label):
                    cand = list(base_fast)
                    cand[5] = bad_payload
                    with self.assertRaisesRegex(
                        TextWidthContractError,
                        r"0x0005.*clears texts\[0\.\.2\], exceeding 2-row initialized capacity",
                    ):
                        _apply_all(cand)

            # 0x0201 (msg 6: 2 init, 3 clear, [2NL] scrolls) rejects [FastPrint]!
            cand_0201 = list(base_fast)
            cand_0201[6] = b"A\x13B\x00"
            with self.assertRaisesRegex(
                TextWidthContractError,
                r"0x0006.*clears texts\[0\.\.2\], exceeding 2-row initialized capacity",
            ):
                _apply_all(cand_0201)

            # End-to-end build_game_catalog & admit_english_catalog propagate direct_box_configs!
            fix_bad = _write_minimal_fixture(
                work / "e2e_0311_bad",
                en_texts=[
                    ("MSG_000", "[X]"),
                    ("MSG_001", "A[FastPrint]B[X]"),
                    ("MSG_002", "A[FastPrint]B[X]"),
                    ("MSG_003", "A[FastPrint]B[X]"),
                    ("MSG_004", "A[FastPrint]B[X]"),
                    ("MSG_005", "A[NL]B[X]"),
                    ("MSG_006", "A[2NL]B[X]"),
                    ("MSG_007", "A[2NL]B[X]"),
                ],
                ja_texts=[
                    "あ",
                    "A[CTRL:0013]B",
                    "A[CTRL:0013]B",
                    "A[CTRL:0013]B",
                    "A[CTRL:0013]B",
                    "A[CTRL:0001]B",
                    "A[CTRL:0002]B",
                    "A[CTRL:0002]B",
                ],
            )
            fix_bad["defs"].write_text(
                fix_bad["defs"].read_text(encoding="utf-8") + "[FastPrint] = 0x13\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(
                GameCatalogError,
                r"0x0001.*clears texts\[0\.\.4\], exceeding 3-row initialized capacity",
            ):
                build_game_catalog(
                    enabled_locales=("ja",),
                    english_texts_path=fix_bad["texts"],
                    english_definitions_path=fix_bad["defs"],
                    ja_indexed_path=fix_bad["ja_indexed"],
                    ja_raw_path=fix_bad["ja_raw"],
                    zh_indexed_path=fix_bad["zh_indexed"],
                    zh_raw_path=fix_bad["zh_raw"],
                    mapping_path=fix_bad["mapping"],
                    eu_mapping_path=fix_bad["eu_mapping"],
                    target_header_path=fix_bad["header"],
                    authored_paths={},
                    fixed_width_aliases_path=fix_bad["aliases"],
                    event_root_path=fix_bad["events"],
                    compile_context_path=ctx,
                    observations_dir=work / "obs_0311",
                    font_metrics=synth_fonts,
                )
            with self.assertRaisesRegex(
                GameCatalogError,
                r"0x0001.*clears texts\[0\.\.4\], exceeding 3-row initialized capacity",
            ):
                admit_english_catalog(
                    english_texts_path=fix_bad["texts"],
                    english_definitions_path=fix_bad["defs"],
                    target_header_path=fix_bad["header"],
                    fixed_width_aliases_path=fix_bad["aliases"],
                    event_root_path=fix_bad["events"],
                    compile_context_path=ctx,
                    observations_dir=work / "obs_0311",
                    font_metrics=synth_fonts,
                )
            # Positive e2e control: once MSG_001 avoids ClearTextLines, 0x0511/0x0331/0x0301
            # admit [FastPrint] and [2NL] cleanly in both build_game_catalog and admit_english_catalog!
            fix_ok = _write_minimal_fixture(
                work / "e2e_0311_ok",
                en_texts=[
                    ("MSG_000", "[X]"),
                    ("MSG_001", "A[NL]B[NL]C[X]"),
                    ("MSG_002", "A[FastPrint]B[2NL]C[X]"),
                    ("MSG_003", "A[FastPrint]B[2NL]C[X]"),
                    ("MSG_004", "A[FastPrint]B[2NL]C[X]"),
                    ("MSG_005", "A[NL]B[X]"),
                    ("MSG_006", "A[2NL]B[X]"),
                    ("MSG_007", "A[FastPrint]B[2NL]C[X]"),
                ],
                ja_texts=[
                    "あ",
                    "A[CTRL:0001]B[CTRL:0001]C",
                    "A[CTRL:0013]B[CTRL:0002]C",
                    "A[CTRL:0013]B[CTRL:0002]C",
                    "A[CTRL:0013]B[CTRL:0002]C",
                    "A[CTRL:0001]B",
                    "A[CTRL:0002]B",
                    "A[CTRL:0013]B[CTRL:0002]C",
                ],
            )
            fix_ok["defs"].write_text(
                fix_ok["defs"].read_text(encoding="utf-8") + "[FastPrint] = 0x13\n",
                encoding="utf-8",
            )
            build_game_catalog(
                enabled_locales=("ja",),
                english_texts_path=fix_ok["texts"],
                english_definitions_path=fix_ok["defs"],
                ja_indexed_path=fix_ok["ja_indexed"],
                ja_raw_path=fix_ok["ja_raw"],
                zh_indexed_path=fix_ok["zh_indexed"],
                zh_raw_path=fix_ok["zh_raw"],
                mapping_path=fix_ok["mapping"],
                eu_mapping_path=fix_ok["eu_mapping"],
                target_header_path=fix_ok["header"],
                authored_paths={},
                fixed_width_aliases_path=fix_ok["aliases"],
                event_root_path=fix_ok["events"],
                compile_context_path=ctx,
                observations_dir=work / "obs_0311",
                font_metrics=synth_fonts,
            )
            admit_english_catalog(
                english_texts_path=fix_ok["texts"],
                english_definitions_path=fix_ok["defs"],
                target_header_path=fix_ok["header"],
                fixed_width_aliases_path=fix_ok["aliases"],
                event_root_path=fix_ok["events"],
                compile_context_path=ctx,
                observations_dir=work / "obs_0311",
                font_metrics=synth_fonts,
            )

    def test_review_6371671385_box_before_pass_excludes_terminated_paths(self):
        """PR #531 Review 6371671385 finding 4946242609: reaching BoxDialogue config states
        at StartBoxDialogueDrawText (and wrapper callers) exclude writes from paths that
        return or jump past the draw, while retaining writes from paths that fall through
        or escape back to the draw."""
        from scripts.localization.game_catalog.compiled_inputs import (
            validate_compiled_references,
        )
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
        )
        from scripts.localization.game_locales.width_contract import (
            TextWidthContractError,
            apply_width_contract,
            load_width_registry,
        )

        compiler = shutil.which("arm-none-eabi-gcc")
        if not compiler:
            self.skipTest("arm-none-eabi-gcc not available")

        ascii_w = {code: 8 for code in range(0x20, 0x7F)}
        synth_fonts = {
            "ascii": {"system": ascii_w, "talk": ascii_w},
            "localized": {},
        }
        registry = load_width_registry()

        with tempfile.TemporaryDirectory(dir=ROOT / "build") as tmp:
            work = Path(tmp)
            src = work / "box_term_paths.c"
            src.write_text(
                '#include "global.h"\n'
                '#include "helpbox.h"\n'
                "void DrawEarlyReturn(int flag) {\n"
                "    SetDialogueBoxConfig(0x0301);\n"
                "    if (flag) {\n"
                "        SetDialogueBoxConfig(0x0101);\n"
                "        return;\n"
                "    }\n"
                "    StartBoxDialogueDrawText(1, 0, 0);\n"
                "}\n"
                "void DrawMovedAfterCond(int flag) {\n"
                "    if (flag) {\n"
                "        SetDialogueBoxConfig(0x0101);\n"
                "        return;\n"
                "    }\n"
                "    SetDialogueBoxConfig(0x0301);\n"
                "    StartBoxDialogueDrawText(2, 0, 0);\n"
                "}\n"
                "void DrawNoReturnNegCtrl(int flag) {\n"
                "    SetDialogueBoxConfig(0x0301);\n"
                "    if (flag) {\n"
                "        SetDialogueBoxConfig(0x0101);\n"
                "    }\n"
                "    StartBoxDialogueDrawText(3, 0, 0);\n"
                "}\n"
                "void DrawGotoOut(int flag) {\n"
                "    SetDialogueBoxConfig(0x0301);\n"
                "    if (flag) {\n"
                "        SetDialogueBoxConfig(0x0101);\n"
                "        goto done;\n"
                "    }\n"
                "    StartBoxDialogueDrawText(4, 0, 0);\n"
                "done:\n"
                "    return;\n"
                "}\n"
                "void DrawSwitchReturn(int k) {\n"
                "    SetDialogueBoxConfig(0x0301);\n"
                "    switch (k) {\n"
                "    case 0:\n"
                "        SetDialogueBoxConfig(0x0101);\n"
                "        return;\n"
                "    case 1:\n"
                "        SetDialogueBoxConfig(0x0301);\n"
                "        break;\n"
                "    }\n"
                "    StartBoxDialogueDrawText(5, 0, 0);\n"
                "}\n"
                "void DrawGotoEscapeSound(int flag, int c) {\n"
                "    SetDialogueBoxConfig(0x0301);\n"
                "    if (flag) {\n"
                "        SetDialogueBoxConfig(0x0101);\n"
                "        if (c) goto draw;\n"
                "        return;\n"
                "    }\n"
                "draw:\n"
                "    StartBoxDialogueDrawText(6, 0, 0);\n"
                "}\n"
                "static void DrawWrapper(void) {\n"
                "    StartBoxDialogueDrawText(7, 0, 0);\n"
                "}\n"
                "void CallerEarlyReturnWrapper(int flag) {\n"
                "    SetDialogueBoxConfig(0x0511);\n"
                "    if (flag) {\n"
                "        SetDialogueBoxConfig(0x0101);\n"
                "        return;\n"
                "    }\n"
                "    DrawWrapper();\n"
                "}\n"
                "void DrawIfElseReturn(int flag) {\n"
                "    if (flag) {\n"
                "        SetDialogueBoxConfig(0x0101);\n"
                "        return;\n"
                "    } else {\n"
                "        SetDialogueBoxConfig(0x0301);\n"
                "    }\n"
                "    StartBoxDialogueDrawText(8, 0, 0);\n"
                "}\n"
                "void DrawLoopReturnAfter(int n, int c) {\n"
                "    SetDialogueBoxConfig(0x0301);\n"
                "    while (n-- > 0) {\n"
                "        StartBoxDialogueDrawText(9, 0, 0);\n"
                "        if (c) {\n"
                "            SetDialogueBoxConfig(0x0101);\n"
                "            return;\n"
                "        }\n"
                "    }\n"
                "}\n"
                "void DrawEarlyReturnDynUnreachable(int flag, u16 dyn) {\n"
                "    SetDialogueBoxConfig(0x0301);\n"
                "    if (flag) {\n"
                "        SetDialogueBoxConfig(dyn);\n"
                "        return;\n"
                "    }\n"
                "    StartBoxDialogueDrawText(10, 0, 0);\n"
                "}\n",
                encoding="ascii",
            )
            ctx = _write_context(
                work / "ctx.json",
                [
                    _unit_dict(
                        compiler,
                        logical_source="src/box_term_paths.c",
                        source_path=src,
                        object_path=work / "box_term_paths.o",
                        extra_flags=("-O0", "-g2"),
                    )
                ],
            )
            _, _, robs = validate_compiled_references(
                ctx, target_count=11, return_renderer_observations=True
            )
            # Early return (msg 1) matches moved setter (msg 2) identically!
            self.assertEqual(robs["direct_box_configs"][1], ((3, 3, 0),))
            self.assertEqual(robs["direct_box_configs"][2], robs["direct_box_configs"][1])
            self.assertEqual(
                robs["direct_box_max_rows"],
                {
                    1: 3,   # returning branch excluded -> only 0x0301
                    2: 3,   # setter moved after conditional -> identical
                    3: 1,   # negative control without return -> {0x0101, 0x0301}
                    4: 3,   # goto past draw excluded -> only 0x0301
                    5: 3,   # returning switch case excluded -> only 0x0301
                    6: 1,   # goto escaping returning branch STILL reaches draw!
                    7: 5,   # wrapper caller returning branch excluded -> only 0x0511
                    8: 3,   # if returns, else sets 0x0301 -> only 0x0301
                    9: 3,   # returning branch after draw in loop does not loop back
                    10: 3,  # dynamic config only on returning path excluded
                },
            )
            self.assertEqual(robs["direct_box_configs"][3], ((1, 3, 0), (3, 3, 0)))
            self.assertEqual(robs["direct_box_configs"][7], ((5, 5, 5),))

            def _apply_boxes(payloads):
                return apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=tuple(payloads),
                    fallback_payloads=(b"\x00",) * 11,
                    registry=registry,
                    compiled_models={},
                    compiled_direct_system={},
                    compiled_direct_talk={},
                    compiled_direct_box=robs["direct_box"],
                    compiled_direct_box_max_rows=robs["direct_box_max_rows"],
                    compiled_direct_box_configs=robs["direct_box_configs"],
                    compiled_direct_helpbox={},
                    compiled_direct_cg={},
                    compiled_direct_subtitle={},
                    compiled_ending_targets=(),
                    compiled_ending_title_targets=(),
                    compiled_ending_body_targets=(),
                    compiled_helpbox_max_lines={},
                    fixed_label_ids=(),
                    description_target_ids=(),
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=synth_fonts,
                    rewrite=False,
                    native_english=False,
                )

            three_line = b"A\x01B\x01C\x00"
            five_line = b"A\x01B\x01C\x01D\x01E\x00"
            ok_payloads = [
                b"\x00",
                three_line,  # msg 1: early return -> 3 rows ADMITTED!
                three_line,  # msg 2: moved setter -> 3 rows ADMITTED!
                b"A\x00",    # msg 3: no return -> 1 row only
                three_line,  # msg 4: goto out -> 3 rows ADMITTED!
                three_line,  # msg 5: switch return -> 3 rows ADMITTED!
                b"A\x00",    # msg 6: goto escape -> 1 row only
                five_line,   # msg 7: wrapper caller early return -> 5 rows ADMITTED!
                three_line,  # msg 8: if-return/else-0301 -> 3 rows ADMITTED!
                three_line,  # msg 9: loop return after draw -> 3 rows ADMITTED!
                three_line,  # msg 10: dyn only on return path -> 3 rows ADMITTED!
            ]
            _apply_boxes(ok_payloads)

            # Negative controls: msg 3 (no return) and msg 6 (goto escape) MUST reject 3 lines!
            for neg_id in (3, 6):
                with self.subTest(reject_3line_msg=neg_id):
                    bad = list(ok_payloads)
                    bad[neg_id] = three_line
                    with self.assertRaisesRegex(
                        TextWidthContractError,
                        rf"0x{neg_id:04X}.*exceeding 1-row initialized capacity",
                    ):
                        _apply_boxes(bad)

    def test_review_6372493249_box_unsequenced_sibling_orders(self):
        """PR #531 Review 6372493249 finding 4946905999: model all permitted orderings
        of unsequenced sibling arguments and binary operands while preserving strict
        ordering for comma operators and nested calls."""
        from scripts.localization.game_catalog.compiled_inputs import (
            validate_compiled_references,
        )
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
        )
        from scripts.localization.game_locales.width_contract import (
            TextWidthContractError,
            apply_width_contract,
            load_width_registry,
        )

        compiler = shutil.which("arm-none-eabi-gcc")
        if not compiler:
            self.skipTest("arm-none-eabi-gcc not available")

        ascii_w = {code: 8 for code in range(0x20, 0x7F)}
        synth_fonts = {
            "ascii": {"system": ascii_w, "talk": ascii_w},
            "localized": {"ja": {"system": {ord("あ"): 12}, "talk": {ord("あ"): 12}}},
            "inputs": {"source": "test"},
        }
        registry = load_width_registry()

        with tempfile.TemporaryDirectory(dir=ROOT / "build") as tmp:
            work = Path(tmp)
            src = work / "box_unseq_siblings.c"
            src.write_text(
                '#include "global.h"\n'
                '#include "helpbox.h"\n'
                "static int Ignore(int a, int b) { return a + b; }\n"
                "static int Ignore5(int a, int b, int c, int d, int e) { return a + b + c + d + e; }\n"
                "static int NoopA(void) { return 1; }\n"
                "static int NoopB(void) { return 2; }\n"
                "static int NoopC(void) { return 3; }\n"
                "static int StartMsg6(void) { StartBoxDialogue(0, 0, 6, 0); return 1; }\n"
                "static int StartMsg7(void) { StartBoxDialogue(0, 0, 7, 0); return 1; }\n"
                "static int StartMsg11(void) { StartBoxDialogue(0, 0, 11, 0); return 1; }\n"
                "static int SetYellow5(void) { SetDialogueBoxConfig(0x10); return 2; }\n"
                "void UnseqArgsStartFirst(void) {\n"
                "    Ignore((StartBoxDialogue(0, 0, 1, 0), 0), (SetDialogueBoxConfig(0x10), 0));\n"
                "}\n"
                "void UnseqArgsSetFirst(void) {\n"
                "    Ignore((SetDialogueBoxConfig(0x10), 0), (StartBoxDialogue(0, 0, 2, 0), 0));\n"
                "}\n"
                "void SeqComma(void) {\n"
                "    (StartBoxDialogue(0, 0, 3, 0), SetDialogueBoxConfig(0x10));\n"
                "}\n"
                "void NestedCommaConst(void) {\n"
                "    SetDialogueBoxConfig((StartBoxDialogue(0, 0, 4, 0), 1) ? 0x10 : 0x10);\n"
                "}\n"
                "void NestedCommaCond(int cond) {\n"
                "    SetDialogueBoxConfig((StartBoxDialogue(0, 0, 5, 0), cond) ? 0x10 : 0x0511);\n"
                "}\n"
                "void NestedHelperCall(void) {\n"
                "    SetDialogueBoxConfig(StartMsg6() ? 0x10 : 0x10);\n"
                "}\n"
                "int UnseqBinaryAdd(void) {\n"
                "    return StartMsg7() + SetYellow5();\n"
                "}\n"
                "void UnseqFiveSiblings(void) {\n"
                "    Ignore5(NoopA(), NoopB(), (StartBoxDialogue(0, 0, 8, 0), 0), NoopC(), (SetDialogueBoxConfig(0x10), 0));\n"
                "}\n"
                "void UnseqNoPhantomShortcut(void) {\n"
                "    SetDialogueBoxConfig(0x0101);\n"
                "    Ignore((SetDialogueBoxConfig(0x0511), 0), NoopA());\n"
                "    StartBoxDialogueDrawText(9, 64, 80);\n"
                "}\n"
                "void UnseqInterleaveDraw(void) {\n"
                "    SetDialogueBoxConfig(0x0511);\n"
                "    Ignore((SetDialogueBoxConfig(0x0101), SetDialogueBoxConfig(0x0511), 0), (StartBoxDialogueDrawText(10, 64, 80), 0));\n"
                "}\n"
                "int UnseqBinaryAddSetFirst(void) {\n"
                "    return SetYellow5() + StartMsg11();\n"
                "}\n"
                "void DrawAfterNarrowSibling(void) {\n"
                "    SetDialogueBoxConfig(0x0511);\n"
                "    Ignore((SetDialogueBoxConfig(0x0101), 0), (StartBoxDialogueDrawText(12, 64, 80), 0));\n"
                "}\n",
                encoding="ascii",
            )
            ctx = _write_context(
                work / "ctx.json",
                [
                    _unit_dict(
                        compiler,
                        logical_source="src/box_unseq_siblings.c",
                        source_path=src,
                        object_path=work / "box_unseq_siblings.o",
                        extra_flags=("-O0", "-g2"),
                    )
                ],
            )
            _, _, robs = validate_compiled_references(
                ctx, target_count=13, return_renderer_observations=True
            )
            # Compiler-emitted GCC `-fdump-tree-cfg` lowers arguments/operands in GCC's concrete
            # compiled GIMPLE execution order (matching the target ARM object instruction order).
            self.assertEqual(robs["direct_box_configs"][1], ((5, 5, 5),))
            self.assertEqual(robs["direct_box_configs"][2], ((3, 3, 0),))
            self.assertEqual(robs["direct_box_configs"][3], ((5, 5, 5),))
            self.assertEqual(robs["direct_box_configs"][4], ((5, 5, 5),))
            self.assertEqual(robs["direct_box_configs"][5], ((5, 5, 5),))
            self.assertEqual(robs["direct_box_configs"][6], ((5, 5, 5),))
            self.assertEqual(robs["direct_box_configs"][7], ((5, 5, 5),))
            self.assertEqual(robs["direct_box_configs"][8], ((5, 5, 5),))
            self.assertEqual(robs["direct_box_configs"][9], ((5, 5, 5),))
            self.assertEqual(robs["direct_box_configs"][10], ((5, 5, 5),))
            self.assertEqual(robs["direct_box_configs"][11], ((3, 3, 0),))
            self.assertEqual(robs["direct_box_configs"][12], ((1, 3, 0),))
            self.assertEqual(
                robs["direct_box_max_rows"],
                {1: 5, 2: 3, 3: 5, 4: 5, 5: 5, 6: 5, 7: 5, 8: 5, 9: 5, 10: 5, 11: 3, 12: 1},
            )

            def _apply(payloads):
                return apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=tuple(payloads),
                    fallback_payloads=(b"\x00",) * 13,
                    registry=registry,
                    compiled_models={},
                    compiled_direct_system={},
                    compiled_direct_talk={},
                    compiled_direct_box=robs["direct_box"],
                    compiled_direct_box_max_rows=robs["direct_box_max_rows"],
                    compiled_direct_box_configs=robs["direct_box_configs"],
                    compiled_direct_box_profiles=robs["direct_box_profiles"],
                    compiled_direct_helpbox={},
                    compiled_direct_cg={},
                    compiled_direct_subtitle={},
                    compiled_ending_targets=(),
                    compiled_ending_title_targets=(),
                    compiled_ending_body_targets=(),
                    compiled_helpbox_max_lines={},
                    fixed_label_ids=(),
                    description_target_ids=(),
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=synth_fonts,
                    rewrite=False,
                    native_english=False,
                )

            three_row = b"A\x01B\x01C\x00"
            four_row = b"A\x01B\x01C\x01D\x00"
            five_row = b"A\x01B\x01C\x01D\x01E\x00"
            ok_payloads = [
                b"\x00",
                five_row,   # msg 1: GCC lowers StartBoxDialogue then SetDialogueBoxConfig(0x10)
                three_row,  # msg 2: GCC lowers SetDialogueBoxConfig(0x10) then StartBoxDialogue (resets to 3)
                five_row,   # msg 3: sequenced comma -> 5 rows ADMITTED
                five_row,   # msg 4: nested comma const -> 5 rows ADMITTED
                five_row,   # msg 5: nested comma ternary -> 5 rows ADMITTED
                five_row,   # msg 6: nested helper call -> 5 rows ADMITTED
                five_row,   # msg 7: GCC lowers StartMsg7 then SetYellow5 -> 5 rows
                five_row,   # msg 8: 5 siblings, GCC lowers Start then Set -> 5 rows
                five_row,   # msg 9: Set(0x0511) before DrawText -> 5 rows ADMITTED
                five_row,   # msg 10: Set(0x0101), Set(0x0511) before DrawText -> 5 rows
                three_row,  # msg 11: GCC lowers SetYellow5 then StartMsg11 -> 3 rows only
                b"A\x00",   # msg 12: GCC lowers Set(0x0101) before DrawText -> 1 row only
            ]
            _apply(ok_payloads)

            # Set-before-Start sites MUST reject a 4-row payload (only 3 rows initialized)!
            for narrow_id in (2, 11):
                with self.subTest(reject_4row_msg=narrow_id):
                    bad = list(ok_payloads)
                    bad[narrow_id] = four_row
                    with self.assertRaisesRegex(
                        TextWidthContractError,
                        rf"0x{narrow_id:04X}.*exceeding 3-row initialized capacity",
                    ):
                        _apply(bad)

            # Narrow setter before DrawText (msg 12) MUST reject a 2-row payload!
            bad12 = list(ok_payloads)
            bad12[12] = b"A\x01B\x00"
            with self.assertRaisesRegex(
                TextWidthContractError,
                r"0x000C.*exceeding 1-row initialized capacity",
            ):
                _apply(bad12)

    def test_review_6389165044_compiler_emitted_cfg_and_local_static_primitive_shadow(self):
        """PR #531 Review 6389165044 (4960518850 & 4960518929):
        1. File-local `static` definitions sharing native renderer primitive names are excluded
           from native primitive matching and routed through their TU-local helper summaries:
           - static no-op `SetDialogueBoxConfig(0x0511)` retains 3 rows and rejects 5-line text.
           - static `SetDialogueBoxConfig` performing a direct `gBoxDialogueConf.unk_42` write
             is NOT exempted by direct-write exclusions and propagates its 2-row write.
           - static no-op `SetCgTextFlags` / `EndCgText` do not alter CG flags or end the active
             CG proc, while static `BG_SetPosition` writing `gLCDControlBuffer.bgoffset[BG_1].x`
             is NOT exempted and tightens the active CG viewport.
        2. GCC compiler-emitted `-fdump-tree-cfg` dead-block pruning (`if (0)`) governs Box CFG."""
        from scripts.localization.game_catalog.compiled_inputs import (
            validate_compiled_references,
        )
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
        )
        from scripts.localization.game_locales.width_contract import (
            TextWidthContractError,
            apply_width_contract,
            load_width_registry,
        )

        compiler = shutil.which("arm-none-eabi-gcc")
        if not compiler:
            self.skipTest("arm-none-eabi-gcc not available")

        ascii_w = {code: 8 for code in range(0x20, 0x7F)}
        synth_fonts = {
            "ascii": {"system": ascii_w, "talk": ascii_w},
            "localized": {},
            "inputs": {"source": "test"},
        }
        registry = load_width_registry()

        with tempfile.TemporaryDirectory(dir=ROOT / "build") as tmp:
            work = Path(tmp)
            # (a) TU with static no-op SetDialogueBoxConfig(0x0511):
            src_noop = work / "static_noop_box.c"
            src_noop.write_text(
                '#include "global.h"\n'
                "extern void StartBoxDialogue(int x, int y, int msgId, void *parent);\n"
                "static void SetDialogueBoxConfig(u16 cfg) {\n"
                "    (void)cfg;\n"
                "}\n"
                "void UseShadowNoop(void) {\n"
                "    StartBoxDialogue(0, 0, 1, 0);\n"
                "    SetDialogueBoxConfig(0x0511);\n"
                "}\n",
                encoding="ascii",
            )
            # (b) TU with static SetDialogueBoxConfig that directly writes 2-row gBoxDialogueConf.unk_42:
            src_dw = work / "static_dw_box.c"
            src_dw.write_text(
                '#include "global.h"\n'
                "struct ShadowBoxConf { u8 pad[0x42]; u16 unk_42; };\n"
                "extern struct ShadowBoxConf gBoxDialogueConf;\n"
                "extern void StartBoxDialogue(int x, int y, int msgId, void *parent);\n"
                "static void SetDialogueBoxConfig(u16 cfg) {\n"
                "    (void)cfg;\n"
                "    gBoxDialogueConf.unk_42 = 0x0201;\n"
                "}\n"
                "void UseShadowDirectWrite(void) {\n"
                "    StartBoxDialogue(0, 0, 2, 0);\n"
                "    SetDialogueBoxConfig(0x0511);\n"
                "}\n",
                encoding="ascii",
            )
            # (c) TU with real native SetDialogueBoxConfig inside GCC-pruned `if (0)` dead branch:
            src_dead = work / "dead_branch_box.c"
            src_dead.write_text(
                '#include "global.h"\n'
                '#include "helpbox.h"\n'
                "void DeadBranchConfig(void) {\n"
                "    StartBoxDialogue(0, 0, 3, 0);\n"
                "    if (0) {\n"
                "        SetDialogueBoxConfig(0x0511);\n"
                "    }\n"
                "}\n",
                encoding="ascii",
            )
            # (d) TU with static shadows of CG primitives (no-op SetCgTextFlags & direct-write BG_SetPosition):
            src_cg = work / "static_shadow_cg.c"
            src_cg.write_text(
                '#include "global.h"\n'
                '#include "proc.h"\n'
                "struct ShadowBgOff { u16 x; u16 y; };\n"
                "struct ShadowLcd { struct ShadowBgOff bgoffset[4]; };\n"
                "extern struct ShadowLcd gLCDControlBuffer;\n"
                "extern void StartCgText(int x, int y, int w, int h, int msgId, void *vram, int pal, void *parent);\n"
                "extern s8 CgTextExists(void);\n"
                "static void SetCgTextFlags(u32 flags) { (void)flags; }\n"
                "static void BG_SetPosition(int bg, int x, int y) {\n"
                "    (void)bg; (void)x; (void)y;\n"
                "    gLCDControlBuffer.bgoffset[1].x = 0xFFF0;\n"
                "}\n"
                "static void OpenCgShadow(ProcPtr p) {\n"
                "    (void)p;\n"
                "    StartCgText(0, 7, 30, 4, 4, 0, -1, 0);\n"
                "    SetCgTextFlags(1);\n"
                "}\n"
                "static void ScrollCgShadow(ProcPtr p) {\n"
                "    (void)p;\n"
                "    BG_SetPosition(0, 0, 0);\n"
                "}\n"
                "const struct ProcCmd gProcShadowCg[] = {\n"
                "    PROC_CALL(OpenCgShadow),\n"
                "    PROC_SLEEP(2),\n"
                "    PROC_CALL(ScrollCgShadow),\n"
                "    PROC_WHILE(CgTextExists),\n"
                "    PROC_END,\n"
                "};\n",
                encoding="ascii",
            )
            ctx = _write_context(
                work / "ctx.json",
                [
                    _unit_dict(compiler, logical_source="src/static_noop_box.c", source_path=src_noop, object_path=work / "static_noop_box.o", extra_flags=("-O0", "-g2")),
                    _unit_dict(compiler, logical_source="src/static_dw_box.c", source_path=src_dw, object_path=work / "static_dw_box.o", extra_flags=("-O0", "-g2")),
                    _unit_dict(compiler, logical_source="src/dead_branch_box.c", source_path=src_dead, object_path=work / "dead_branch_box.o", extra_flags=("-O0", "-g2")),
                    _unit_dict(compiler, logical_source="src/static_shadow_cg.c", source_path=src_cg, object_path=work / "static_shadow_cg.o", extra_flags=("-O0", "-g2")),
                ],
            )
            _, _, robs = validate_compiled_references(
                ctx, target_count=6, return_renderer_observations=True
            )
            # Msg 1: static no-op SetDialogueBoxConfig(0x0511) retains 3 rows (NOT 5!)
            self.assertEqual(robs["direct_box_max_rows"].get(1), 3)
            # Msg 2: static SetDialogueBoxConfig with direct write propagates 2 rows (NOT exempted!)
            self.assertEqual(robs["direct_box_max_rows"].get(2), 2)
            # Msg 3: GCC `-fdump-tree-cfg` prunes `if (0)` dead branch -> retains 3 rows (NOT 5!)
            self.assertEqual(robs["direct_box_max_rows"].get(3), 3)
            # Msg 4: static no-op SetCgTextFlags(CG_TEXT_FLAG_0) keeps bubble ON (adj_x=2 -> 224px),
            #        and static BG_SetPosition directly writing BG_1.x=0xFFF0 tightens to 208px!
            self.assertEqual(robs["direct_cg_widths"].get(4), 208)

            def _apply_shadow(payloads):
                return apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=tuple(payloads),
                    fallback_payloads=tuple(payloads),
                    registry=registry,
                    compiled_models={},
                    compiled_direct_system={},
                    compiled_direct_talk={},
                    compiled_direct_box=robs["direct_box"],
                    compiled_direct_box_max_rows=robs["direct_box_max_rows"],
                    compiled_direct_box_configs=robs["direct_box_configs"],
                    compiled_direct_box_profiles=robs["direct_box_profiles"],
                    compiled_direct_helpbox={},
                    compiled_direct_cg=robs["direct_cg"],
                    compiled_direct_cg_widths=robs["direct_cg_widths"],
                    compiled_direct_cg_auto_size=robs["direct_cg_auto_size"],
                    compiled_direct_cg_auto_right_anchors=robs.get("direct_cg_auto_right_anchors"),
                    compiled_direct_cg_heights=robs["direct_cg_heights"],
                    compiled_direct_subtitle={},
                    compiled_ending_targets=(),
                    compiled_ending_title_targets=(),
                    compiled_ending_body_targets=(),
                    compiled_helpbox_max_lines={},
                    fixed_label_ids=(),
                    description_target_ids=(),
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=synth_fonts,
                    rewrite=False,
                    native_english=False,
                )

            ok = [
                b"\x00",
                b"A\x01B\x01C\x00",        # msg 1: 3 rows OK
                b"A\x01B\x00",            # msg 2: 2 rows OK
                b"A\x01B\x01C\x00",        # msg 3: 3 rows OK
                b"A" * 26 + b"\x00",      # msg 4: 208px OK
                b"\x00",
            ]
            _apply_shadow(ok)
            # Msg 1 MUST reject a 5-line payload!
            bad1 = list(ok)
            bad1[1] = b"A\x01B\x01C\x01D\x01E\x00"
            with self.assertRaisesRegex(TextWidthContractError, r"0x0001.*exceeding 3-row"):
                _apply_shadow(bad1)
            # Msg 2 MUST reject a 3-line payload!
            bad2 = list(ok)
            bad2[2] = b"A\x01B\x01C\x00"
            with self.assertRaisesRegex(TextWidthContractError, r"0x0002.*exceeding 2-row"):
                _apply_shadow(bad2)
            # Msg 4 MUST reject a 224px payload (tightened to 208px by static BG_SetPosition direct write)!
            bad4 = list(ok)
            bad4[4] = b"A" * 28 + b"\x00"
            with self.assertRaisesRegex(TextWidthContractError, r"0x0004.*224px.*208px"):
                _apply_shadow(bad4)

    def test_review_6372493249_box_direct_draw_initial_height(self):
        """PR #531 Review 6372493249 finding 4946906069: direct StartBoxDialogueDrawText
        uses caller's y / 16 (clamped to 0..5) as initial unk_55 scrolling height while
        retaining payload-derived height for high-level box creation and resize controls."""
        from scripts.localization.game_catalog.compiled_inputs import (
            validate_compiled_references,
        )
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
        )
        from scripts.localization.game_locales.width_contract import (
            TextWidthContractError,
            apply_width_contract,
            load_width_registry,
        )

        compiler = shutil.which("arm-none-eabi-gcc")
        if not compiler:
            self.skipTest("arm-none-eabi-gcc not available")

        ascii_w = {code: 8 for code in range(0x20, 0x7F)}
        synth_fonts = {
            "ascii": {"system": ascii_w, "talk": ascii_w},
            "localized": {"ja": {"system": {ord("あ"): 12}, "talk": {ord("あ"): 12}}},
            "inputs": {"source": "test"},
        }
        registry = load_width_registry()

        with tempfile.TemporaryDirectory(dir=ROOT / "build") as tmp:
            work = Path(tmp)
            src = work / "box_direct_height.c"
            src.write_text(
                '#include "global.h"\n'
                '#include "helpbox.h"\n'
                "static void DrawHeightWrap(int h) {\n"
                "    StartBoxDialogueDrawText(5, 64, h);\n"
                "}\n"
                "void Direct16(void) { StartBoxDialogueDrawText(1, 64, 16); }\n"
                "void Direct64(void) { StartBoxDialogueDrawText(2, 64, 64); }\n"
                "void DirectZero(void) { StartBoxDialogueDrawText(3, 64, 0); }\n"
                "void DirectDyn(int dyn_y) { StartBoxDialogueDrawText(4, 64, dyn_y); }\n"
                "void CallWrap16(void) { DrawHeightWrap(16); }\n"
                "void Direct16Resize(void) { StartBoxDialogueDrawText(6, 64, 16); }\n"
                "void HighLevelBox(void) { StartBoxDialogue(0, 0, 7, 0); }\n",
                encoding="ascii",
            )
            ctx = _write_context(
                work / "ctx.json",
                [
                    _unit_dict(
                        compiler,
                        logical_source="src/box_direct_height.c",
                        source_path=src,
                        object_path=work / "box_direct_height.o",
                        extra_flags=("-O0", "-g2"),
                    )
                ],
            )
            _, _, robs = validate_compiled_references(
                ctx, target_count=8, return_renderer_observations=True
            )
            self.assertEqual(
                robs["direct_box_profiles"],
                {
                    1: ((3, 3, 0, 1),),
                    2: ((3, 3, 0, 4),),
                    3: ((3, 3, 0, 0),),
                    4: ((3, 3, 0, None),),
                    5: ((3, 3, 0, 1),),
                    6: ((3, 3, 0, 1),),
                    7: ((3, 3, 0, None),),
                },
            )

            def _apply(payloads):
                return apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=tuple(payloads),
                    fallback_payloads=(b"\x00",) * 8,
                    registry=registry,
                    compiled_models={},
                    compiled_direct_system={},
                    compiled_direct_talk={},
                    compiled_direct_box=robs["direct_box"],
                    compiled_direct_box_max_rows=robs["direct_box_max_rows"],
                    compiled_direct_box_configs=robs["direct_box_configs"],
                    compiled_direct_box_profiles=robs["direct_box_profiles"],
                    compiled_direct_helpbox={},
                    compiled_direct_cg={},
                    compiled_direct_subtitle={},
                    compiled_ending_targets=(),
                    compiled_ending_title_targets=(),
                    compiled_ending_body_targets=(),
                    compiled_helpbox_max_lines={},
                    fixed_label_ids=(),
                    description_target_ids=(),
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=synth_fonts,
                    rewrite=False,
                    native_english=False,
                )

            three_row = b"A\x01B\x01C\x00"
            four_row = b"A\x01B\x01C\x01D\x00"
            # Direct y=16 (msg 1) & wrapped y=16 (msg 5) safely scroll 4 rows through row 0!
            ok_payloads = [
                b"\x00",
                four_row,                   # msg 1: StartBoxDialogueDrawText(1, 64, 16) -> ADMITS 4 rows
                three_row,                  # msg 2: StartBoxDialogueDrawText(2, 64, 64) -> max 3 rows
                three_row,                  # msg 3: StartBoxDialogueDrawText(3, 64, 0)  -> max 3 rows
                three_row,                  # msg 4: dynamic y -> fallback payload-derived (3 rows)
                four_row,                   # msg 5: static wrapper passing y=16 -> ADMITS 4 rows
                b"A\x131\x012\x013\x00",    # msg 6: y=16 then [FastPrint] resize to 3 rows -> ADMITS
                three_row,                  # msg 7: high-level StartBoxDialogue -> payload-derived (3 rows)
            ]
            _apply(ok_payloads)

            # Direct y=64 (msg 2), y=0 (msg 3), dynamic y (msg 4), and high-level StartBoxDialogue (msg 7)
            # MUST reject 4-row payloads with 3 initialized rows!
            for rej_id in (2, 3, 4, 7):
                with self.subTest(reject_4row_msg=rej_id):
                    bad = list(ok_payloads)
                    bad[rej_id] = four_row
                    with self.assertRaisesRegex(
                        TextWidthContractError,
                        rf"0x{rej_id:04X}.*exceeding 3-row initialized capacity",
                    ):
                        _apply(bad)

            # Resize control ([FastPrint]) after direct StartBoxDialogueDrawText(6, 64, 16)
            # MUST still validate resized page via payload-derived height!
            bad_resize = list(ok_payloads)
            bad_resize[6] = b"A\x131\x012\x013\x014\x00"
            with self.assertRaisesRegex(
                TextWidthContractError,
                r"0x0006.*exceeding 3-row initialized capacity",
            ):
                _apply(bad_resize)

            # End-to-end build_game_catalog & admit_english_catalog propagate direct_box_profiles!
            fix_ok = _write_minimal_fixture(
                work / "e2e_direct_h_ok",
                en_texts=[
                    ("MSG_000", "[X]"),
                    ("MSG_001", "A[NL]B[NL]C[NL]D[X]"),
                    ("MSG_002", "A[NL]B[NL]C[X]"),
                    ("MSG_003", "A[NL]B[NL]C[X]"),
                    ("MSG_004", "A[NL]B[NL]C[X]"),
                    ("MSG_005", "A[NL]B[NL]C[NL]D[X]"),
                    ("MSG_006", "A[NL]B[NL]C[NL]D[X]"),
                    ("MSG_007", "A[NL]B[NL]C[X]"),
                ],
                ja_texts=[
                    "あ",
                    "A[CTRL:0001]B[CTRL:0001]C[CTRL:0001]D",
                    "A[CTRL:0001]B[CTRL:0001]C",
                    "A[CTRL:0001]B[CTRL:0001]C",
                    "A[CTRL:0001]B[CTRL:0001]C",
                    "A[CTRL:0001]B[CTRL:0001]C[CTRL:0001]D",
                    "A[CTRL:0001]B[CTRL:0001]C[CTRL:0001]D",
                    "A[CTRL:0001]B[CTRL:0001]C",
                ],
            )
            build_game_catalog(
                enabled_locales=("ja",),
                english_texts_path=fix_ok["texts"],
                english_definitions_path=fix_ok["defs"],
                ja_indexed_path=fix_ok["ja_indexed"],
                ja_raw_path=fix_ok["ja_raw"],
                zh_indexed_path=fix_ok["zh_indexed"],
                zh_raw_path=fix_ok["zh_raw"],
                mapping_path=fix_ok["mapping"],
                eu_mapping_path=fix_ok["eu_mapping"],
                target_header_path=fix_ok["header"],
                authored_paths={},
                fixed_width_aliases_path=fix_ok["aliases"],
                event_root_path=fix_ok["events"],
                compile_context_path=ctx,
                observations_dir=work / "obs_dh",
                font_metrics=synth_fonts,
            )
            admit_english_catalog(
                english_texts_path=fix_ok["texts"],
                english_definitions_path=fix_ok["defs"],
                target_header_path=fix_ok["header"],
                fixed_width_aliases_path=fix_ok["aliases"],
                event_root_path=fix_ok["events"],
                compile_context_path=ctx,
                observations_dir=work / "obs_dh",
                font_metrics=synth_fonts,
            )

            fix_bad = _write_minimal_fixture(
                work / "e2e_direct_h_bad",
                en_texts=[
                    ("MSG_000", "[X]"),
                    ("MSG_001", "A[NL]B[NL]C[NL]D[X]"),
                    ("MSG_002", "A[NL]B[NL]C[NL]D[X]"),
                    ("MSG_003", "A[NL]B[NL]C[X]"),
                    ("MSG_004", "A[NL]B[NL]C[X]"),
                    ("MSG_005", "A[NL]B[NL]C[NL]D[X]"),
                    ("MSG_006", "A[NL]B[NL]C[NL]D[X]"),
                    ("MSG_007", "A[NL]B[NL]C[X]"),
                ],
                ja_texts=[
                    "あ",
                    "A[CTRL:0001]B[CTRL:0001]C[CTRL:0001]D",
                    "A[CTRL:0001]B[CTRL:0001]C[CTRL:0001]D",
                    "A[CTRL:0001]B[CTRL:0001]C",
                    "A[CTRL:0001]B[CTRL:0001]C",
                    "A[CTRL:0001]B[CTRL:0001]C[CTRL:0001]D",
                    "A[CTRL:0001]B[CTRL:0001]C[CTRL:0001]D",
                    "A[CTRL:0001]B[CTRL:0001]C",
                ],
            )
            with self.assertRaisesRegex(
                GameCatalogError,
                r"0x0002.*exceeding 3-row initialized capacity",
            ):
                build_game_catalog(
                    enabled_locales=("ja",),
                    english_texts_path=fix_bad["texts"],
                    english_definitions_path=fix_bad["defs"],
                    ja_indexed_path=fix_bad["ja_indexed"],
                    ja_raw_path=fix_bad["ja_raw"],
                    zh_indexed_path=fix_bad["zh_indexed"],
                    zh_raw_path=fix_bad["zh_raw"],
                    mapping_path=fix_bad["mapping"],
                    eu_mapping_path=fix_bad["eu_mapping"],
                    target_header_path=fix_bad["header"],
                    authored_paths={},
                    fixed_width_aliases_path=fix_bad["aliases"],
                    event_root_path=fix_bad["events"],
                    compile_context_path=ctx,
                    observations_dir=work / "obs_dh",
                    font_metrics=synth_fonts,
                )

    def test_review_6373607771_cg_and_box_choice_post_cursor_end_to_end(self):
        """PR #531 Review 6373607771 finding 4947812995: compiled gTextIds_YesNo /
        gTextIds_AskExit / gHelpbox_2 flow through validate_compiled_references ->
        apply_width_contract / build_game_catalog to enforce exact post-choice cursor width."""
        from scripts.localization.game_catalog.compiled_inputs import (
            validate_compiled_references,
        )
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
        )
        from scripts.localization.game_locales.width_contract import (
            TextWidthContractError,
            apply_width_contract,
            load_width_registry,
            yes_no_choice_post_cursor,
        )

        compiler = shutil.which("arm-none-eabi-gcc")
        if not compiler:
            self.skipTest("arm-none-eabi-gcc not available")

        ascii_w = {code: 6 for code in range(0x20, 0x7F)}
        synth_fonts = {
            "ascii": {"system": ascii_w, "talk": ascii_w},
            "localized": {"ja": {"system": {ord("あ"): 12, ord("い"): 12}, "talk": {ord("あ"): 12, ord("い"): 12}}},
            "inputs": {"source": "test"},
        }
        registry = load_width_registry()

        with tempfile.TemporaryDirectory(dir=ROOT / "build") as tmp:
            work = Path(tmp)
            src = work / "cg_choice_layout.c"
            src.write_text(
                '#include "global.h"\n'
                '#include "cgtext.h"\n'
                '#include "helpbox.h"\n'
                "int CONST_DATA gTextIds_YesNo[] = { 1, 2 };\n"
                "int CONST_DATA gTextIds_AskExit[] = { 1, 2 };\n"
                "int CONST_DATA gHelpbox_2[] = { 1, 2 };\n"
                "void ShowCg(void) {\n"
                "    StartCgText(3, 0x12, 0x14, 4, 3, (void *)0x06011000, -1, 0);\n"
                "}\n"
                "void ShowBox(void) {\n"
                "    StartBoxDialogue(0, 0, 4, 0);\n"
                "}\n",
                encoding="ascii",
            )
            ctx = _write_context(
                work / "ctx.json",
                [
                    _unit_dict(
                        compiler,
                        logical_source="src/cg_choice_layout.c",
                        source_path=src,
                        object_path=work / "cg_choice_layout.o",
                        extra_flags=("-O0", "-g2"),
                    )
                ],
            )
            _, _, robs = validate_compiled_references(
                ctx, target_count=5, return_renderer_observations=True
            )
            self.assertEqual(robs["cg_yes_no_choice_pairs"], ((1, 2),))
            self.assertEqual(robs["box_yes_no_choice_pairs"], ((1, 2),))

            # Selected labels: label[0]="Yes" (18px), label[1]="Nope" (24px) ->
            # GetYesNoChoiceLabelLayout: firstX=16, step=max(40, 26)=40, secondX=56, cursor=80px!
            expected_cursor = yes_no_choice_post_cursor(18, 24)
            self.assertEqual(expected_cursor, 80)

            def _apply(cg_msg: bytes, box_msg: bytes, *, locale: str = "en"):
                return apply_width_contract(
                    repo_root=ROOT,
                    locale=locale,
                    target_payloads=(b"\x00", b"Yes\x00", b"Nope\x00", cg_msg, box_msg),
                    fallback_payloads=(b"\x00", b"Yes\x00", b"Nope\x00", cg_msg, box_msg),
                    registry=registry,
                    compiled_models={},
                    compiled_direct_system={},
                    compiled_direct_talk={},
                    compiled_cg_choice_pairs=robs["cg_yes_no_choice_pairs"],
                    compiled_box_choice_pairs=robs["box_yes_no_choice_pairs"],
                    compiled_direct_box=robs["direct_box"],
                    compiled_direct_box_max_rows=robs["direct_box_max_rows"],
                    compiled_direct_box_configs=robs["direct_box_configs"],
                    compiled_direct_box_profiles=robs["direct_box_profiles"],
                    compiled_direct_helpbox={},
                    compiled_direct_cg=robs["direct_cg"],
                    compiled_direct_cg_widths=robs["direct_cg_widths"],
                    compiled_direct_cg_auto_size=robs["direct_cg_auto_size"],
                    compiled_direct_cg_heights=robs["direct_cg_heights"],
                    compiled_direct_subtitle={},
                    compiled_ending_targets=(),
                    compiled_ending_title_targets=(),
                    compiled_ending_body_targets=(),
                    compiled_helpbox_max_lines={},
                    fixed_label_ids=(),
                    description_target_ids=(),
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=synth_fonts,
                    rewrite=False,
                    native_english=False,
                )

            # In 160px CG viewport: 80px cursor + 13*6px(78px) = 158px fits; 80 + 14*6(84) = 164px overflows!
            _apply(b"Q\x18" + b"A" * 13 + b"\x00", b"Q\x01\x18" + b"A" * 18 + b"\x00")
            # [Yes][NL] + 120px fits on next row!
            _apply(b"Q\x18\x01" + b"A" * 20 + b"\x00", b"Q\x01\x18\x01" + b"A" * 25 + b"\x00")
            # [Yes] + 84px (or 120px) suffix overflows 160px CG viewport!
            with self.assertRaisesRegex(TextWidthContractError, r"0x0003.*164px.*160px"):
                _apply(b"Q\x18" + b"A" * 14 + b"\x00", b"Q\x00")
            with self.assertRaisesRegex(TextWidthContractError, r"0x0003.*200px.*160px"):
                _apply(b"Q\x18" + b"A" * 20 + b"\x00", b"Q\x00")
            # In 192px BOX viewport: 80px cursor + 19*6px(114px) = 194px > 192px overflows!
            with self.assertRaisesRegex(TextWidthContractError, r"0x0004.*194px.*192px"):
                _apply(b"Q\x00", b"Q\x01\x18" + b"A" * 19 + b"\x00")

            # Issue #658 / finding 5066192752: real compiled StartCgText extracts
            # logical direct_cg_box_widths separately from visible direct_cg_widths.
            # On-screen fixed 80px box (width=10, x=0) compacts 26px/26px labels to 80px
            # (ADMITTED), whereas screen-clipped 160px box (width=20, x=18 -> 80px viewport)
            # leaves labels unshifted at 86px (REJECTED).
            src_clip = work / "cg_fixed_vs_clipped.c"
            src_clip.write_text(
                '#include "global.h"\n'
                '#include "cgtext.h"\n'
                "int CONST_DATA gTextIds_YesNo[] = { 1, 2 };\n"
                "int CONST_DATA gTextIds_AskExit[] = { 1, 2 };\n"
                "void ShowFixed80(void) {\n"
                "    StartCgText(0, 4, 10, 4, 3, (void *)0x06011000, -1, 0);\n"
                "    EndCgText();\n"
                "}\n"
                "void ShowClipped160(void) {\n"
                "    StartCgText(18, 4, 20, 4, 4, (void *)0x06011000, -1, 0);\n"
                "    EndCgText();\n"
                "}\n",
                encoding="ascii",
            )
            ctx_clip = _write_context(
                work / "ctx_clip.json",
                [
                    _unit_dict(
                        compiler,
                        logical_source="src/cg_fixed_vs_clipped.c",
                        source_path=src_clip,
                        object_path=work / "cg_fixed_vs_clipped.o",
                        extra_flags=("-O0", "-g2"),
                    )
                ],
            )
            _, _, robs_clip = validate_compiled_references(
                ctx_clip, target_count=5, return_renderer_observations=True
            )
            self.assertEqual(robs_clip["direct_cg_widths"].get(3), 80)
            self.assertEqual(robs_clip["direct_cg_box_widths"].get(3), 80)
            self.assertEqual(robs_clip["direct_cg_widths"].get(4), 80)
            self.assertEqual(robs_clip["direct_cg_box_widths"].get(4), 160)

            ascii_26 = dict(ascii_w)
            ascii_26[ord("i")] = 4
            fonts_26 = {
                "ascii": {"system": ascii_26, "talk": ascii_26},
                "localized": {},
                "inputs": {"source": "test"},
            }
            lbl_26 = b"AAAii\x00"  # 26px -> unclamped 86px, compacted at 80px -> 80px

            def _apply_clip(msg3: bytes, msg4: bytes):
                return apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=(b"\x00", lbl_26, lbl_26, msg3, msg4),
                    fallback_payloads=(b"\x00", lbl_26, lbl_26, msg3, msg4),
                    registry=registry,
                    compiled_models={},
                    compiled_direct_system={},
                    compiled_direct_talk={},
                    compiled_cg_choice_pairs=robs_clip["cg_yes_no_choice_pairs"],
                    compiled_box_choice_pairs=(),
                    compiled_direct_box={},
                    compiled_direct_helpbox={},
                    compiled_direct_cg=robs_clip["direct_cg"],
                    compiled_direct_cg_widths=robs_clip["direct_cg_widths"],
                    compiled_direct_cg_box_widths=robs_clip["direct_cg_box_widths"],
                    compiled_direct_cg_auto_size=robs_clip["direct_cg_auto_size"],
                    compiled_direct_cg_heights=robs_clip["direct_cg_heights"],
                    compiled_direct_subtitle={},
                    compiled_ending_targets=(),
                    compiled_ending_title_targets=(),
                    compiled_ending_body_targets=(),
                    compiled_helpbox_max_lines={},
                    fixed_label_ids=(),
                    description_target_ids=(),
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=fonts_26,
                    rewrite=False,
                    native_english=False,
                )

            _apply_clip(b"Q\x18\x00", b"Q\x00")
            with self.assertRaisesRegex(TextWidthContractError, r"0x0004.*86px.*80px"):
                _apply_clip(b"Q\x18\x00", b"Q\x18\x00")

    def test_review_6385186415_cg_viewport_position_flags_bgoffset_and_reuse(self):
        """PR #531 Review 6385186415 finding 4957310385: derive StartCgText /
        EventText_StartCgTextMsg available horizontal viewport from selected x,
        boxWidth, bubble/alignment flags (SetCgTextFlags/SetCgTextFlag/ClearCgTextFlag),
        BG scroll offset (BG_SetPosition / bgoffset), and retained proc geometry on reuse."""
        from scripts.localization.game_catalog.compiled_inputs import (
            CompiledInputError,
            validate_compiled_references,
        )
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
        )
        from scripts.localization.game_locales.width_contract import (
            TextWidthContractError,
            apply_width_contract,
            load_width_registry,
        )

        compiler = shutil.which("arm-none-eabi-gcc")
        if not compiler:
            self.skipTest("arm-none-eabi-gcc not available")

        # 8px per ASCII glyph -> 28*'A'=224px, 30*'A'=240px, 26*'A'=208px, 23*'A'=184px, 21*'A'=168px.
        ascii_w = {code: 8 for code in range(0x20, 0x7F)}
        synth_fonts = {
            "ascii": {"system": ascii_w, "talk": ascii_w},
            "localized": {},
            "inputs": {"source": "test"},
        }
        registry = load_width_registry()
        cg_hdr = (
            '#include "global.h"\n'
            '#include "hardware.h"\n'
            '#include "proc.h"\n'
            '#include "cgtext.h"\n'
        )

        with tempfile.TemporaryDirectory(dir=ROOT / "build") as tmp:
            work = Path(tmp)
            src = work / "cg_vp.c"
            ctx = _write_context(
                work / "ctx.json",
                [
                    _unit_dict(
                        compiler,
                        logical_source="src/cg_vp.c",
                        source_path=src,
                        object_path=work / "cg_vp.o",
                        extra_flags=("-O0", "-g2"),
                    )
                ],
            )

            def _apply_cg(robs: dict, payloads: tuple[bytes, ...]):
                return apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=payloads,
                    fallback_payloads=payloads,
                    registry=registry,
                    compiled_models={},
                    compiled_direct_system={},
                    compiled_direct_talk={},
                    compiled_direct_box={},
                    compiled_direct_helpbox={},
                    compiled_direct_cg=robs["direct_cg"],
                    compiled_direct_cg_widths=robs["direct_cg_widths"],
                    compiled_direct_cg_auto_size=robs["direct_cg_auto_size"],
                    compiled_direct_cg_heights=robs["direct_cg_heights"],
                    compiled_direct_subtitle={},
                    compiled_ending_targets=(),
                    compiled_ending_title_targets=(),
                    compiled_ending_body_targets=(),
                    compiled_helpbox_max_lines={},
                    fixed_label_ids=(),
                    description_target_ids=(),
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=synth_fonts,
                    rewrite=False,
                    native_english=False,
                )

            # 1. Exact finding case: StartCgText(0, 7, 30, 4, id, ...) with initial flags
            #    (bubble ON, BG_1) and zero BG offset -> adj_x=2 (16px) -> 224px viewport.
            #    240px line MUST be rejected; 224px line MUST be admitted!
            src.write_text(
                cg_hdr
                + "void ShowFinding(void) {\n"
                "    StartCgText(0, 7, 30, 4, 1, 0, -1, 0);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_f = validate_compiled_references(
                ctx, target_count=3, return_renderer_observations=True
            )
            self.assertEqual(robs_f["direct_cg_widths"].get(1), 224)
            _apply_cg(robs_f, (b"\x00", b"A" * 28 + b"\x00", b"\x00"))
            with self.assertRaisesRegex(TextWidthContractError, r"240px.*224px"):
                _apply_cg(robs_f, (b"\x00", b"A" * 30 + b"\x00", b"\x00"))

            # 2. Bubble-off via SetCgTextFlags / SetCgTextFlag / helper -> screen_x == 0 -> 240px ADMITTED!
            #    Clearing CG_TEXT_FLAG_0 back restores 224px. Same-frame BG_SetPosition on a fresh
            #    StartCgText is overwritten to 0 by CgText_Init (src/cgtext.c:401) -> still 224px!
            src.write_text(
                cg_hdr
                + "static void HelperNoBubble(void) { SetCgTextFlag(CG_TEXT_FLAG_0); }\n"
                "void ShowVariants(void) {\n"
                "    StartCgText(0, 7, 30, 4, 1, 0, -1, 0);\n"
                "    SetCgTextFlags(CG_TEXT_FLAG_0);\n"
                "    EndCgText();\n"
                "    StartCgText(0, 7, 30, 4, 2, 0, -1, 0);\n"
                "    HelperNoBubble();\n"
                "    EndCgText();\n"
                "    StartCgText(0, 7, 30, 4, 3, 0, -1, 0);\n"
                "    SetCgTextFlag(CG_TEXT_FLAG_0);\n"
                "    ClearCgTextFlag(CG_TEXT_FLAG_0);\n"
                "    EndCgText();\n"
                "    StartCgText(0, 7, 30, 4, 4, 0, -1, 0);\n"
                "    BG_SetPosition(BG_1, 16, 0);\n"
                "    EndCgText();\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_v = validate_compiled_references(
                ctx, target_count=6, return_renderer_observations=True
            )
            self.assertEqual(robs_v["direct_cg_widths"].get(1), 240)
            self.assertEqual(robs_v["direct_cg_widths"].get(2), 240)
            self.assertEqual(robs_v["direct_cg_widths"].get(3), 224)
            self.assertEqual(robs_v["direct_cg_widths"].get(4), 224)
            _apply_cg(
                robs_v,
                (
                    b"\x00",
                    b"A" * 30 + b"\x00",
                    b"A" * 30 + b"\x00",
                    b"A" * 28 + b"\x00",
                    b"A" * 28 + b"\x00",
                    b"\x00",
                ),
            )
            with self.assertRaisesRegex(TextWidthContractError, r"0x0003.*240px.*224px"):
                _apply_cg(
                    robs_v,
                    (b"\x00", b"A" * 30 + b"\x00", b"A" * 30 + b"\x00", b"A" * 30 + b"\x00", b"A\x00", b"\x00"),
                )
            with self.assertRaisesRegex(TextWidthContractError, r"0x0004.*240px.*224px"):
                _apply_cg(
                    robs_v,
                    (b"\x00", b"A" * 30 + b"\x00", b"A" * 30 + b"\x00", b"A\x00", b"A" * 30 + b"\x00", b"\x00"),
                )

            # 3. Right-aligned (CG_TEXT_FLAG_1) and shifted x positions:
            #    - msg 1: StartCgText(5, 7, 25, 4) left bubble -> adj_x=7 (56px), 240-56=184px
            #    - msg 2: StartCgText(0x16, 0x12, 0x12, 4) right bubble (stock classchg) -> adj_x=3 (24px) -> 144px
            #    - msg 3: StartCgText(35, 7, 25, 4) right bubble -> adj_x=9 (72px), 240-72=168px
            #    - msg 4: StartCgText(25, 7, 25, 4) right bubble -> adj_x=255 (-8px left-clipped!) -> 0px
            #    - msg 5: StartCgText(31, 7, 30, 4) right bubble -> adj_x=0 (0px) -> 240px
            src.write_text(
                cg_hdr
                + "void ShowPositions(void) {\n"
                "    StartCgText(5, 7, 25, 4, 1, 0, -1, 0);\n"
                "    EndCgText();\n"
                "    StartCgText(0x16, 0x12, 0x12, 4, 2, 0, -1, 0);\n"
                "    SetCgTextFlags(CG_TEXT_FLAG_1 | CG_TEXT_FLAG_3);\n"
                "    EndCgText();\n"
                "    StartCgText(35, 7, 25, 4, 3, 0, -1, 0);\n"
                "    SetCgTextFlags(CG_TEXT_FLAG_1);\n"
                "    EndCgText();\n"
                "    StartCgText(25, 7, 25, 4, 4, 0, -1, 0);\n"
                "    SetCgTextFlags(CG_TEXT_FLAG_1);\n"
                "    EndCgText();\n"
                "    StartCgText(31, 7, 30, 4, 5, 0, -1, 0);\n"
                "    SetCgTextFlags(CG_TEXT_FLAG_1);\n"
                "    EndCgText();\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_p = validate_compiled_references(
                ctx, target_count=7, return_renderer_observations=True
            )
            self.assertEqual(robs_p["direct_cg_widths"].get(1), 184)
            self.assertEqual(robs_p["direct_cg_widths"].get(2), 144)
            self.assertEqual(robs_p["direct_cg_widths"].get(3), 168)
            self.assertEqual(robs_p["direct_cg_widths"].get(4), 0)
            self.assertEqual(robs_p["direct_cg_widths"].get(5), 240)
            _apply_cg(
                robs_p,
                (
                    b"\x00",
                    b"A" * 23 + b"\x00",
                    b"A" * 18 + b"\x00",
                    b"A" * 21 + b"\x00",
                    b"\x00",
                    b"A" * 30 + b"\x00",
                    b"\x00",
                ),
            )
            with self.assertRaisesRegex(TextWidthContractError, r"0x0001.*192px.*184px"):
                _apply_cg(
                    robs_p,
                    (b"\x00", b"A" * 24 + b"\x00", b"A\x00", b"A\x00", b"\x00", b"A\x00", b"\x00"),
                )
            with self.assertRaisesRegex(TextWidthContractError, r"0x0003.*176px.*168px"):
                _apply_cg(
                    robs_p,
                    (b"\x00", b"A\x00", b"A\x00", b"A" * 22 + b"\x00", b"\x00", b"A\x00", b"\x00"),
                )
            with self.assertRaisesRegex(TextWidthContractError, r"0x0004.*8px.*0px"):
                _apply_cg(
                    robs_p,
                    (b"\x00", b"A\x00", b"A\x00", b"A\x00", b"A\x00", b"A\x00", b"\x00"),
                )

            # 4. Reused existing CgTextMainProc inherits tightened 224px viewport (even if
            #    follow-up tries SetCgTextFlag(CG_TEXT_FLAG_0) without ending the prior proc)!
            src.write_text(
                cg_hdr
                + "void ShowReused(void) {\n"
                "    StartCgText(0, 7, 30, 4, 1, 0, -1, 0);\n"
                "    StartCgText(0, 7, 30, 4, 2, 0, -1, 0);\n"
                "    SetCgTextFlag(CG_TEXT_FLAG_0);\n"
                "}\n",
                encoding="ascii",
            )
            _, _, robs_r = validate_compiled_references(
                ctx, target_count=4, return_renderer_observations=True
            )
            self.assertEqual(robs_r["direct_cg_widths"].get(1), 224)
            self.assertEqual(robs_r["direct_cg_widths"].get(2), 224)
            _apply_cg(robs_r, (b"\x00", b"A" * 28 + b"\x00", b"A" * 28 + b"\x00", b"\x00"))
            with self.assertRaisesRegex(TextWidthContractError, r"0x0002.*240px.*224px"):
                _apply_cg(robs_r, (b"\x00", b"A" * 28 + b"\x00", b"A" * 30 + b"\x00", b"\x00"))

            # 5. Post-init BG scroll offset via ProcCmd script:
            #    (a) Reuse-only under `if (CgTextExists())` after PROC_SLEEP(2) with
            #        BG_SetPosition(BG_1, 16, 0) shifts screen_x from 16 -> 0 -> 240px ADMITTED for msg 2!
            src.write_text(
                cg_hdr
                + "static void OpenFirst(ProcPtr p) {\n"
                "    (void)p;\n"
                "    StartCgText(0, 7, 30, 4, 1, 0, -1, 0);\n"
                "}\n"
                "static void ReuseShiftedZero(ProcPtr p) {\n"
                "    (void)p;\n"
                "    if (CgTextExists()) {\n"
                "        BG_SetPosition(BG_1, 16, 0);\n"
                "        StartCgText(0, 7, 30, 4, 2, 0, -1, 0);\n"
                "    }\n"
                "}\n"
                "const struct ProcCmd gProcReuseBg0[] = {\n"
                "    PROC_CALL(OpenFirst),\n"
                "    PROC_SLEEP(2),\n"
                "    PROC_CALL(ReuseShiftedZero),\n"
                "    PROC_WHILE(CgTextExists),\n"
                "    PROC_END,\n"
                "};\n",
                encoding="ascii",
            )
            _, _, robs_bg0 = validate_compiled_references(
                ctx, target_count=4, return_renderer_observations=True
            )
            self.assertEqual(robs_bg0["direct_cg_widths"].get(1), 224)
            self.assertEqual(robs_bg0["direct_cg_widths"].get(2), 240)
            _apply_cg(robs_bg0, (b"\x00", b"A" * 28 + b"\x00", b"A" * 30 + b"\x00", b"\x00"))
            with self.assertRaisesRegex(TextWidthContractError, r"0x0001.*240px.*224px"):
                _apply_cg(robs_bg0, (b"\x00", b"A" * 30 + b"\x00", b"A" * 30 + b"\x00", b"\x00"))

            #    (b) Post-init BG scroll right (`-16` -> screen_x=32 -> 208px) tightens active msg 1,
            #        and scrolling past left edge (`24` -> screen_x=-8 -> 0px) rejects visible text!
            src.write_text(
                cg_hdr
                + "static void OpenActive(ProcPtr p) {\n"
                "    (void)p;\n"
                "    StartCgText(0, 7, 30, 4, 1, 0, -1, 0);\n"
                "}\n"
                "static void ScrollRight(ProcPtr p) {\n"
                "    (void)p;\n"
                "    BG_SetPosition(BG_1, 0xFFF0, 0);\n"
                "}\n"
                "const struct ProcCmd gProcScrollRight[] = {\n"
                "    PROC_CALL(OpenActive),\n"
                "    PROC_SLEEP(2),\n"
                "    PROC_CALL(ScrollRight),\n"
                "    PROC_WHILE(CgTextExists),\n"
                "    PROC_END,\n"
                "};\n",
                encoding="ascii",
            )
            _, _, robs_sr = validate_compiled_references(
                ctx, target_count=3, return_renderer_observations=True
            )
            self.assertEqual(robs_sr["direct_cg_widths"].get(1), 208)
            _apply_cg(robs_sr, (b"\x00", b"A" * 26 + b"\x00", b"\x00"))
            with self.assertRaisesRegex(TextWidthContractError, r"0x0001.*224px.*208px"):
                _apply_cg(robs_sr, (b"\x00", b"A" * 28 + b"\x00", b"\x00"))

            src.write_text(
                cg_hdr
                + "static void OpenActiveL(ProcPtr p) {\n"
                "    (void)p;\n"
                "    StartCgText(0, 7, 30, 4, 1, 0, -1, 0);\n"
                "}\n"
                "static void ScrollLeftClip(ProcPtr p) {\n"
                "    (void)p;\n"
                "    BG_SetPosition(BG_1, 24, 0);\n"
                "}\n"
                "const struct ProcCmd gProcScrollLeft[] = {\n"
                "    PROC_CALL(OpenActiveL),\n"
                "    PROC_SLEEP(2),\n"
                "    PROC_CALL(ScrollLeftClip),\n"
                "    PROC_WHILE(CgTextExists),\n"
                "    PROC_END,\n"
                "};\n",
                encoding="ascii",
            )
            _, _, robs_sl = validate_compiled_references(
                ctx, target_count=3, return_renderer_observations=True
            )
            self.assertEqual(robs_sl["direct_cg_widths"].get(1), 0)
            with self.assertRaisesRegex(TextWidthContractError, r"0x0001.*8px.*0px"):
                _apply_cg(robs_sl, (b"\x00", b"A\x00", b"\x00"))

            #    (c) Finding 4960207706: right-aligned auto-sized CG box at x=31 with post-init
            #        BG_1.x=0xFFFC (-4 -> right_x=244): 220px line renders at [20, 240) (ADMITTED),
            #        while 224px line renders at [20, 244) (REJECTED) and 216px line renders at
            #        [28, 244) (REJECTED).
            src.write_text(
                cg_hdr
                + "static void OpenRightAuto(ProcPtr p) {\n"
                "    (void)p;\n"
                "    StartCgText(31, 7, -1, 4, 1, 0, -1, 0);\n"
                "    SetCgTextFlags(CG_TEXT_FLAG_1 | (BG_1 << 14));\n"
                "}\n"
                "static void ShiftRightAutoBg(ProcPtr p) {\n"
                "    (void)p;\n"
                "    BG_SetPosition(BG_1, 0xFFFC, 0);\n"
                "}\n"
                "const struct ProcCmd gProcRightAutoShift[] = {\n"
                "    PROC_CALL(OpenRightAuto),\n"
                "    PROC_SLEEP(2),\n"
                "    PROC_CALL(ShiftRightAutoBg),\n"
                "    PROC_WHILE(CgTextExists),\n"
                "    PROC_END,\n"
                "};\n",
                encoding="ascii",
            )
            _, _, robs_ra = validate_compiled_references(
                ctx, target_count=3, return_renderer_observations=True
            )
            self.assertEqual(robs_ra["direct_cg_widths"].get(1), 220)
            self.assertIn((31, 0xFFFC & 0x1FF), robs_ra["direct_cg_auto_right_anchors"].get(1, ()))
            ascii_4px = {c: 4 for c in range(0x20, 0x7F)}
            synth_4px = {
                "ascii": {"system": ascii_4px, "talk": ascii_4px},
                "localized": {},
                "inputs": {"source": "test"},
            }
            def _apply_cg_4px(robs: dict, payloads: tuple[bytes, ...]):
                return apply_width_contract(
                    repo_root=ROOT,
                    locale="en",
                    target_payloads=payloads,
                    fallback_payloads=payloads,
                    registry=registry,
                    compiled_models={},
                    compiled_direct_system={},
                    compiled_direct_talk={},
                    compiled_direct_box={},
                    compiled_direct_helpbox={},
                    compiled_direct_cg=robs["direct_cg"],
                    compiled_direct_cg_widths=robs["direct_cg_widths"],
                    compiled_direct_cg_auto_size=robs["direct_cg_auto_size"],
                    compiled_direct_cg_auto_right_anchors=robs.get(
                        "direct_cg_auto_right_anchors"
                    ),
                    compiled_direct_cg_heights=robs["direct_cg_heights"],
                    compiled_direct_subtitle={},
                    compiled_ending_targets=(),
                    compiled_ending_title_targets=(),
                    compiled_ending_body_targets=(),
                    compiled_helpbox_max_lines={},
                    fixed_label_ids=(),
                    description_target_ids=(),
                    character_name_targets=(),
                    item_name_targets=(),
                    font_metrics=synth_4px,
                    rewrite=False,
                    native_english=False,
                )

            # 220px = 55 * 4px -> ADMITTED ([20, 240))
            _apply_cg_4px(robs_ra, (b"\x00", b"A" * 55 + b"\x00", b"\x00"))
            # 224px = 56 * 4px -> REJECTED ([20, 244))
            with self.assertRaisesRegex(TextWidthContractError, r"0x0001.*224px.*220px"):
                _apply_cg_4px(robs_ra, (b"\x00", b"A" * 56 + b"\x00", b"\x00"))
            # 216px = 54 * 4px -> REJECTED ([28, 244))
            with self.assertRaisesRegex(TextWidthContractError, r"0x0001.*216px.*212px"):
                _apply_cg_4px(robs_ra, (b"\x00", b"A" * 54 + b"\x00", b"\x00"))

            # 6. Negative controls fail closed (dynamic x, dynamic flags, dynamic EventText flags,
            #    dynamic BG scroll while active, and switching BG on reuse without BG_SetPosition).
            for bad_label, bad_code in (
                (
                    "dynamic_x",
                    "void BadDynX(int dx) { StartCgText(dx, 7, 30, 4, 1, 0, -1, 0); }\n",
                ),
                (
                    "dynamic_flags",
                    "void BadDynFlags(int df) {\n"
                    "    StartCgText(0, 7, 30, 4, 1, 0, -1, 0);\n"
                    "    SetCgTextFlags(df);\n"
                    "}\n",
                ),
                (
                    "dynamic_event_cg_flags",
                    "extern void EventText_StartCgTextMsg(void *proc, u16 id, u32 flags);\n"
                    "void BadEvFlags(void *p, u32 df) { EventText_StartCgTextMsg(p, 1, df); }\n",
                ),
                (
                    "dynamic_bg_offset_active",
                    "extern int gDynScroll;\n"
                    "static void OpenDyn(ProcPtr p) { (void)p; StartCgText(0, 7, 30, 4, 1, 0, -1, 0); }\n"
                    "static void ShiftDyn(ProcPtr p) { (void)p; BG_SetPosition(BG_1, gDynScroll, 0); }\n"
                    "const struct ProcCmd gProcDynBg[] = {\n"
                    "    PROC_CALL(OpenDyn),\n"
                    "    PROC_SLEEP(2),\n"
                    "    PROC_CALL(ShiftDyn),\n"
                    "    PROC_WHILE(CgTextExists),\n"
                    "    PROC_END,\n"
                    "};\n",
                ),
                (
                    "reuse_switch_bg_unproven",
                    "void BadBgSwitch(void) {\n"
                    "    StartCgText(0, 7, 30, 4, 1, 0, -1, 0);\n"
                    "    StartCgText(0, 7, 30, 4, 2, 0, -1, 0);\n"
                    "    SetCgTextFlags(CG_TEXT_FLAG_0);\n"
                    "}\n",
                ),
            ):
                with self.subTest(bad=bad_label):
                    src.write_text(cg_hdr + bad_code, encoding="ascii")
                    with self.assertRaises(CompiledInputError):
                        validate_compiled_references(
                            ctx, target_count=4, return_renderer_observations=True
                        )


if __name__ == "__main__":
    unittest.main()
