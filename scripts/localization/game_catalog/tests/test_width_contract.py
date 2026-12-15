"""Unit tests for the typed rendered-width and generated-wrap contract."""

from __future__ import annotations

import unittest
from pathlib import Path

from scripts.localization.game_locales.width_contract import (
    SubstitutionBounds,
    TextRenderer,
    TextWidthContractError,
    WidthMetrics,
    classify_targets,
    insert_safe_line_breaks,
    load_width_registry,
    validate_payload_width,
)
from scripts.localization.game_catalog.build import build_game_catalog


ROOT = Path(__file__).resolve().parents[4]


class WidthContractTests(unittest.TestCase):
    def setUp(self):
        self.metrics = WidthMetrics(
            locale="ja",
            style="talk",
            ascii_widths={value: 8 for value in range(0x20, 0x7F)},
            cjk_widths={ord(character): 8 for character in "日本語（）"},
        )

    def test_cjk_wrap_inserts_only_runtime_newline(self):
        wrapped, inserted = insert_safe_line_breaks(
            "日本語".encode("utf-8") + b"\0",
            metrics=self.metrics,
            max_pixels=16,
            source_name="fixture",
        )
        self.assertEqual(wrapped, "日本".encode("utf-8") + b"\x01" + "語".encode("utf-8") + b"\0")
        self.assertEqual(inserted, 1)
        self.assertEqual(
            validate_payload_width(
                wrapped,
                metrics=self.metrics,
                max_pixels=16,
                source_name="fixture",
            ),
            {"line_count": 2, "max_line_width": 16},
        )

    def test_preserves_existing_breaks_and_rejects_unbreakable_word(self):
        explicit = b"AA\x01AA\0"
        wrapped, inserted = insert_safe_line_breaks(
            explicit,
            metrics=self.metrics,
            max_pixels=16,
            source_name="explicit",
        )
        self.assertEqual(wrapped, explicit)
        self.assertEqual(inserted, 0)
        with self.assertRaisesRegex(TextWidthContractError, "unbreakable"):
            insert_safe_line_breaks(
                b"ABCDE\0",
                metrics=self.metrics,
                max_pixels=16,
                source_name="word",
            )

    def test_wrap_is_an_insertion_only_transform(self):
        payload = "日 本語".encode("utf-8") + b"\0"
        wrapped, inserted = insert_safe_line_breaks(
            payload,
            metrics=self.metrics,
            max_pixels=16,
            source_name="insertion-only",
        )
        self.assertGreater(inserted, 0)
        self.assertEqual(wrapped.replace(b"\x01", b""), payload)

    def test_kinsoku_boundary_is_never_used(self):
        with self.assertRaisesRegex(TextWidthContractError, "unbreakable"):
            insert_safe_line_breaks(
                "日）".encode("utf-8") + b"\0",
                metrics=self.metrics,
                max_pixels=8,
                source_name="kinsoku",
            )

    def test_registry_classifies_every_catalog_target(self):
        registry = load_width_registry(ROOT / "texts/locales/mapping/text_width_contexts.json")
        assignments, counts = classify_targets(
            ROOT,
            target_count=3414,
            registry=registry,
        )
        self.assertEqual(len(assignments), 3414)
        self.assertGreaterEqual(sum(counts.values()), 3414)
        self.assertGreater(counts["talk_dialogue_240"], 0)
        self.assertGreater(counts["box_dialogue_192"], 0)
        self.assertGreater(counts["cg_dialogue_160"], 0)
        self.assertTrue(
            all(
                req.context in registry.contexts
                for reqs in assignments.values()
                for req in reqs
            )
        )
        for target in (0x0866, 0x0867):
            self.assertIn(
                registry.subtitle_context,
                {req.context for req in assignments[target]},
            )

    def test_subtitle_help_payloads_never_receive_generated_newlines(self):
        build = build_game_catalog(enabled_locales=("ja",))
        for target in (0x0866, 0x0867):
            entry = build.locale_bundle("ja").entries[target]
            self.assertNotIn(b"\x01", entry.encoded_bytes, hex(target))

    def test_bytewise_ascii_handles_controls_substitutions_termination_and_u3000(self):
        ascii_widths = {code: 6 for code in range(0x20, 0x80)}
        ascii_widths[0x20] = 4
        metrics = WidthMetrics(
            locale="ja",
            style="system",
            ascii_widths=ascii_widths,
            cjk_widths={ord("古"): 12},
            native_english=False,
        )
        # 20 'A's + interior [.] (0x1F) + 20 'A's = 246px > 240px under bytewise_ascii=True,
        # whereas localized Text_DrawString ignores interior [.] and measures 240px.
        interior_dot = b"A" * 20 + b"\x1f" + b"A" * 20 + b"\x00"
        self.assertEqual(
            validate_payload_width(
                interior_dot,
                metrics=metrics,
                max_pixels=240,
                source_name="localized-interior-dot",
                renderer=TextRenderer.TEXT,
                bytewise_ascii=False,
            ),
            {"line_count": 1, "max_line_width": 240},
        )
        with self.assertRaisesRegex(TextWidthContractError, r"246px.*240px"):
            validate_payload_width(
                interior_dot,
                metrics=metrics,
                max_pixels=240,
                source_name="ascii-interior-dot",
                renderer=TextRenderer.TEXT,
                bytewise_ascii=True,
            )
        # Other controls ([A] 0x03, [2NL] 0x02) also advance via '?' fallback even on TALK renderer.
        for ctrl_byte in (b"\x02", b"\x03"):
            with self.assertRaisesRegex(TextWidthContractError, r"246px.*240px"):
                validate_payload_width(
                    b"A" * 20 + ctrl_byte + b"A" * 20 + b"\x00",
                    metrics=metrics,
                    max_pixels=240,
                    source_name="ascii-control",
                    renderer=TextRenderer.TALK,
                    bytewise_ascii=True,
                )
        # Substitutions ([Tact] 0x80 0x20, 0x80 0x06) draw raw bytes, never dispatch substitution bounds.
        bounds = SubstitutionBounds(tact_px=120, tact_scalars=(ord("A"),))
        with self.assertRaisesRegex(TextWidthContractError, r"250px.*240px"):
            validate_payload_width(
                b"A" * 20 + b"\x80\x20" + b"A" * 20 + b"\x00",
                metrics=metrics,
                max_pixels=240,
                source_name="ascii-tact-over",
                renderer=TextRenderer.TEXT,
                substitution_bounds=bounds,
                bytewise_ascii=True,
            )
        self.assertEqual(
            validate_payload_width(
                b"A" * 20 + b"\x80\x20" + b"A" * 20 + b"\x00",
                metrics=metrics,
                max_pixels=250,
                source_name="ascii-tact-exact",
                renderer=TextRenderer.TEXT,
                substitution_bounds=bounds,
                bytewise_ascii=True,
            ),
            {"line_count": 1, "max_line_width": 250},
        )
        # NUL (0x00) and LF (0x01) terminate bytewise lines (both standalone and embedded).
        self.assertEqual(
            validate_payload_width(
                b"A" * 20 + b"\x01" + b"A" * 20 + b"\x00",
                metrics=metrics,
                max_pixels=120,
                source_name="ascii-lf-lines",
                renderer=TextRenderer.TEXT,
                bytewise_ascii=True,
            ),
            {"line_count": 2, "max_line_width": 120},
        )
        self.assertEqual(
            validate_payload_width(
                b"A" * 39 + b"\x80\x00\x41" + b"B" * 30 + b"\x00",
                metrics=metrics,
                max_pixels=240,
                max_lines=1,
                source_name="ascii-nul-in-ext",
                renderer=TextRenderer.TEXT,
                bytewise_ascii=True,
            ),
            {"line_count": 1, "max_line_width": 240},
        )
        # U+3000 (E3 80 80) retains its atomic 16px spacing special case under FE8_TEXT_UTF8_ENABLED.
        self.assertEqual(
            validate_payload_width(
                ("A" * 20 + "\u3000" + "A" * 17).encode("utf-8") + b"\x00",
                metrics=metrics,
                max_pixels=240,
                source_name="ascii-u3000-fit",
                renderer=TextRenderer.TEXT,
                bytewise_ascii=True,
            ),
            {"line_count": 1, "max_line_width": 238},
        )
        with self.assertRaisesRegex(TextWidthContractError, r"244px.*240px"):
            validate_payload_width(
                ("A" * 20 + "\u3000" + "A" * 18).encode("utf-8") + b"\x00",
                metrics=metrics,
                max_pixels=240,
                source_name="ascii-u3000-over",
                renderer=TextRenderer.TEXT,
                bytewise_ascii=True,
            )


if __name__ == "__main__":
    unittest.main()
